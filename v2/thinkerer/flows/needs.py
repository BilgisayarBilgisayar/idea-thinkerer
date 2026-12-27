"""Needs you (SPEC 7; G4 brief, step 31): every stage that waits for the user, from every flow, and the flow "needs",
which makes the PC's and the app's own problems into stages. Model: v1's `webui.needs_list` and
`idle_runner.status_problems`.

Nothing here writes, and nothing starts Ubuntu: a problem that has gone is no stage any more, so it leaves the list by
itself.
"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine import activity, notify, status, wsl
from ..store import apps, ideas, runs, state
from ..store import work as work_store
from . import reads, registry, rules
from .registry import Stage, StageKind, Thing

if TYPE_CHECKING:
    from ..config import Config
    from ..context import Context
    from ..engine.decide import Task

SHOWN_FILES = 5                 # data files named in one line (v1)
SHOWN_WHAT = 80                 # characters of a failed task's name (v1)
BROKEN_TOML = "projects-toml"   # the thing that is a projects.toml nobody can read
WAITS_FOR_TOML = "Until it is fixed, no new app is made and nothing runs on your apps."
BROKEN_RULES = "rules"          # the things "rules-<digest>": an app whose own rules nobody can read
WAITS_FOR_RULES = "Nothing runs on it until this is fixed."
STRICT_TEXT = "asks you something"      # all a notification says about a strict app
PRIVATE_TITLE = "An idea"               # the title of a private stage that has no app
# What a notification says for a problem whose text comes from elsewhere (an error, an alert, a task's name) and names no
# app: it could hold a file name of a strict one. The page behind Open says it all.
NOTICE_TITLE = "Idea thinkerer"
NOTICES: Mapping[str, str] = {
    "alert": "Something needs a look.",
    "start_failed": "The last run failed to start.",
    "failed_twice": "A task keeps failing and waits for you to look at it.",
}
_MARKDOWN_LINK = re.compile(r"!?\[([^\]]*)\]\([^()]*(?:\([^()]*\)[^()]*)*\)")      # an address may hold a pair of brackets

STAGES: Mapping[str, StageKind] = {
    "alert": StageKind("user", "**Alert:** {text}", "/activity"),
    "ubuntu": StageKind("user", "{text}", "/settings"),
    "hook_broken": StageKind("user", "{text}", "/activity"),
    "no_claude": StageKind("user", "{text}", "/activity"),
    "start_failed": StageKind("user", "The last run failed to start: {stop}", "/activity"),
    "data_in_copy": StageKind("user", "No run starts on `{where}`: it holds files that {app}'s rules mark as data "
                              "({files}). Move them out of there, or take them out of the rules if they aren't data.",
                              "/app/{app}?tab=about"),
    "failed_twice": StageKind("user", "{said} skipped until someone looks at it (logs in `logs\\`).", "/activity"),
}


def _copy_data(ctx: Context) -> Iterable[CopyData]:
    """S033, N008: the data files, by name, in the folder of each strict app's approved work that isn't done, and in the
    app's copy. No run starts on those (`reads.guard`)."""
    said = {(p.app, p.stem): p.status for p in ideas.load_proposals(ctx)}
    found: dict[str, CopyData] = {}
    for work in work_store.all_work(ctx):
        if said.get((work.app, work.id)) != "APPROVED" or (work.progress and work.progress.state == "DONE"):
            continue
        for folder, where in ((work.dir, f"projects\\{work.app}\\work\\{work.id}"),
                              (ctx.copies / work.app, f"copies\\{work.app}")):
            if where in found or not folder.is_dir():
                continue
            try:
                names = reads.data_in(ctx, work.app, folder)        # [] for an app that isn't strict
            except (reads.RulesUnreadable, apps.AppError, OSError):
                continue                                            # Needs you says that itself
            if names:
                found[where] = CopyData(work.app, where, tuple(names))
    return list(found.values())


@dataclass(frozen=True)
class Need:
    key: str                      # "<flow>:<thing key>:<stage name>"
    flow: str
    title: str
    stage: Stage


@dataclass(frozen=True)
class CopyData:                   # N008: a strict app's folder that holds data files
    app: str
    where: str                    # the copy, as the user knows it ("copies\\demo")
    files: tuple[str, ...]


@dataclass(frozen=True)
class _Problem(Thing):
    """A thing of the flow "needs": what `things` found, so `stage` doesn't look again."""
    name: str = "alert"
    since: float = 0.0
    values: Mapping[str, str] = field(default_factory=dict)


def _since(stamp: Any) -> float:
    """A time read from a file; anything that isn't a good one is 0."""
    if isinstance(stamp, bool) or not isinstance(stamp, (int, float)) or not 0 < stamp <= runs.LATEST:
        return 0.0
    return float(stamp)


@dataclass
class Problems:
    """The flow "needs": what is wrong with the PC or the app itself."""
    name: str = "needs"
    stages: Mapping[str, StageKind] = field(default_factory=lambda: STAGES)
    ubuntu: Callable[[Context], dict[str, Any]] = wsl.cached
    find_claude: Callable[[], Path | None] = activity.find_claude
    heartbeat: Callable[[Context], str | None] = activity.heartbeat_problem
    copy_data: Callable[[Context], Iterable[CopyData]] = _copy_data

    def things(self, ctx: Context) -> Iterable[Thing]:
        found: dict[str, _Problem] = {}

        def add(key: str, name: str, title: str, since: float = 0.0, app: str | None = None,
                **values: str) -> None:
            found[key] = _Problem(key, title, app, private=False, name=name, since=since, values=values)     # see NOTICES

        if broken_toml := apps.projects_problem(ctx):
            add(BROKEN_TOML, "alert", "Alert", text=f"{broken_toml} {WAITS_FOR_TOML}")
        else:
            # no app on the stage: an app whose rules can't be read counts as strict, so a notification names none
            for app, why in rules.unreadable(ctx):
                digest = hashlib.sha256(app.casefold().encode("utf-8", "replace")).hexdigest()[:10]
                add(f"{BROKEN_RULES}-{digest}", "alert", "Alert",
                    text=f"The rules of {app} can't be read: {why}. {WAITS_FOR_RULES}")
        for text in state.alerts(ctx):
            digest = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:10]
            add(f"alert-{digest}", "alert", "Alert", text=text)
        last_check = self.ubuntu(ctx)
        line = status.ubuntu_problem(ctx.config, last_check)                                   # N006
        if line:
            add("ubuntu", "ubuntu", "Ubuntu isn't ready", _since(last_check.get("checked")), text=line)
        broken = self.heartbeat(ctx)
        if broken:
            add("hook_broken", "hook_broken", "The activity hook", text=broken)
        if self.find_claude() is None:
            add("no_claude", "no_claude", "Claude Code", text=status.NO_CLAUDE)
        for last in runs.load(ctx)[-1:]:
            stop = last.get("stop")
            if isinstance(stop, str) and stop.startswith("error"):
                add("start_failed", "start_failed", "The last run", _since(last.get("ended")), stop=stop)
        for copy in self.copy_data(ctx):                                                       # N008
            files = ", ".join(copy.files[:SHOWN_FILES])
            if len(copy.files) > SHOWN_FILES:
                files += f" and {len(copy.files) - SHOWN_FILES} more"
            add(f"data-{copy.app}-{copy.where}", "data_in_copy", copy.app, app=copy.app, where=copy.where,
                files=files)
        for key, n in runs.attempts(ctx).items():                                              # E16
            if n >= ctx.config["runs"]["max_attempts"] and runs.holds_up(key):
                kind, _, what = key.partition(":")
                what = what[:SHOWN_WHAT]
                if said := runs.failed_words(key, n):
                    said += ". It is"
                else:
                    said = f"The {kind} task for \u201c{what}\u201d failed {n} times and is"
                add(f"failed-{key}", "failed_twice", runs.FAILED_WORDS.get(key, what), said=said)
        return list(found.values())

    def stage(self, ctx: Context, thing: Thing) -> Stage:
        if not isinstance(thing, _Problem):
            raise ValueError(f"not a problem: {thing.key}")
        return registry.make(self, thing, thing.name, since=thing.since, **thing.values)

    def tasks(self, ctx: Context, cfg: Config, now: float) -> list[Task]:
        return []


FLOW = Problems()


def _broken(name: str) -> Need:
    """The one need that stands for a flow that couldn't be read (E14: nothing goes missing silently)."""
    stage = Stage("alert", "user", f"The {name} part of this list couldn't be read.", "/activity",
                  registry.URGENCY["alert"])
    return Need(f"needs:broken-{name}:alert", "needs", stage.ask or "", stage)


def _of(ctx: Context, flow: registry.Flow) -> list[Need]:
    """One flow's needs. A flow that raises, or gives a stage it doesn't list or one that asks nothing, is broken."""
    try:
        out = []
        for thing in flow.things(ctx):
            stage = flow.stage(ctx, thing)
            if stage.name not in flow.stages or (stage.waits_for == "user" and not (stage.ask and stage.link)):
                ctx.log.error("the flow %s gave a bad stage: %r", flow.name, stage)
                return [_broken(flow.name)]
            if stage.waits_for == "user":
                out.append(Need(f"{flow.name}:{thing.key}:{stage.name}", flow.name, thing.title, stage))
        return out
    except Exception:
        ctx.log.exception("the flow %s couldn't be read", flow.name)
        return [_broken(flow.name)]


def waiting(ctx: Context, flows: Sequence[registry.Flow] | None = None) -> list[Need]:
    """Needs you (E15): the most urgent first, then the oldest, then by key."""
    found = registry.flows() if flows is None else flows
    needs = [need for flow in found for need in _of(ctx, flow)]
    return sorted(needs, key=lambda n: (n.stage.urgency, n.stage.since, n.key))


def status_lines(ctx: Context, flows: Sequence[registry.Flow] | None = None) -> list[str]:
    """STATUS.md's section for what waits, or []. The problems of the flow "needs" are left out, since
    `status.problems` lists them already; a broken flow, a broken projects.toml, rules that can't be read, data in a
    strict app's copy and files that couldn't go back are not among those, so they stay."""
    own = ("needs:broken-", f"needs:{BROKEN_TOML}:", f"needs:{BROKEN_RULES}-", "needs:data-")
    lines = ["- " + re.sub(r"\s+", " ", n.stage.ask or "").strip() for n in waiting(ctx, flows)
             if n.flow != "needs" or n.key.startswith(own)]
    return ["## Waiting for you\n\n" + "\n".join(lines)] if lines else []


def _line(text: str, width: int) -> str:
    """`text` on one line, cut to `width` characters with an ellipsis."""
    line = " ".join(text.split())
    return line if len(line) <= width else line[:width - 1] + "\u2026"


def _plain(ask: str) -> str:
    """A question without its Markdown marks: bold, code and links (a link's words stay, its address goes)."""
    return _MARKDOWN_LINK.sub(r"\1", ask).replace("**", "").replace("`", "")


def _strict(ctx: Context, app: str) -> bool:
    try:
        return rules.strict_app(ctx, app)
    except Exception:                               # what can't be told is kept out
        ctx.log.exception("couldn't tell whether %s is strict", app)
        return True


def for_notify(ctx: Context, flows: Sequence[registry.Flow] | None = None) -> list[notify.Waiting]:
    """What a notification says for each need (SPEC 5.9), in the list's order. A strict app's, and a private stage's
    (an idea that names a strict app), says only that it asks
    something, whatever the stage: Windows keeps old notifications, and a question or a file name may be private. A
    problem that names no app, but whose text comes from elsewhere, gets a sentence of its own (`NOTICES`)."""
    out = []
    strict: dict[str, bool] = {}
    for need in waiting(ctx, flows):
        app = need.stage.app or None                # "" names no app either
        if app and app not in strict:
            strict[app] = _strict(ctx, app)
        title, text = app or need.title, _plain(need.stage.ask or "")
        if need.stage.private:
            title, text = app or PRIVATE_TITLE, STRICT_TEXT
        elif app and strict[app]:
            text = STRICT_TEXT
        elif app is None and need.flow == FLOW.name and need.stage.name in NOTICES:
            title, text = NOTICE_TITLE, NOTICES[need.stage.name]
        out.append(notify.Waiting(need.key, _line(title, notify.MAX_TITLE), _line(text, notify.MAX_TEXT),
                                  need.stage.link or "", stuck=need.stage.name == "blocked"))
    return out
