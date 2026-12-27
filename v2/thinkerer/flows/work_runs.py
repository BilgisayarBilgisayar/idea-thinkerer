"""What the parts of a build share (G6 brief, step 125; SPEC 5.3, 5.5): which approved works are built and in what
order, what a part answers, and how every build run begins (`task`, `setup`, `values`) and ends (`settle`). The flow
itself is `build`. v1's `tasks.execute_tasks` (who and in what order) and the run values and notes of its `run_item`.

A part (`Part`) only reads: the page and STATUS.md ask it too.
"""
from __future__ import annotations

import math
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine import phases, queue
from ..engine.decide import Task
from ..engine.phases import RunResult, RunSetup, Settled
from ..store import apps, attachments, files, history, ideas, journal, runs, state, timeline
from ..store import work as work_store
from ..store.work import Work
from . import approval, form, learn, reads, registry, rules

if TYPE_CHECKING:
    from ..config import Config
    from ..context import Context

TOOLS = ("Read", "Glob", "Grep", "Write", "Edit")
HIDDEN = "- Files this app's rules keep from you were left out of the folder. That isn't a fault to fix."
NO_CODE = ("{app} has no folder and no copy yet, so there is nothing to build on; put it in a folder first (its About "
           "page)")
NO_RULES = "The rules of {app} can't all be read, so its build waits."
GONE = "That piece of work isn't there any more."
LOST_WORK = "its work folder is gone"


class NotNow(phases.CantStart):
    """A work that can't be built now, in the user's words: no run and no try."""


@dataclass(frozen=True)
class Wait:
    """A part's answer when someone has to do something first."""
    stage: str                          # a stage of build.FLOW
    values: Mapping[str, str] = field(default_factory=dict)     # what its question and link need
    since: float = 0.0


# What a part says of a work: a run that is due, a wait, or nothing of its own left (the next part is asked).
Part = Callable[["Context", "Config", Work], "Task | Wait | None"]


@dataclass(frozen=True)
class Build:
    work: Work
    title: str
    priority: int | None
    approved: float                     # when the user said yes


# ---- which works, in what order ------------------------------------------------------------------------------

def _time(value: Any) -> float:
    """A time from a file; 0 for anything that isn't one."""
    good = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return float(value) if good else 0.0


def unfinished(ctx: Context, app: str, stem: str) -> bool:
    """Whether an approval that isn't finished is about this work: the app's `approving`, or the mark in `state\\`."""
    found = apps.load_app(ctx, app)
    if found is not None and found.approving is not None:
        return True
    half = files.read_json(ctx.state / approval.HALF, {})
    return str(half.get("app")).casefold() == app.casefold() and str(half.get("stem")).casefold() == stem.casefold()


def _yes(work: Work, decisions: Sequence[Any], talk: Sequence[Mapping[str, Any]]) -> float | None:
    """When the user said yes to this work; None when nothing of theirs says so (a run could have written the word).
    The newest decision noted for the proposal, or the approval in the app's conversation with no later decision
    against it (a click before the next pass noted it, or a test item, which is never noted)."""
    said = [d for d in decisions if isinstance(d, dict) and d.get("proposal") == f"{work.id}.md"]
    last = said[-1] if said else None
    if last is not None and last.get("to") == "APPROVED":
        return _time(last.get("at"))
    for entry in reversed(talk):
        if entry.get("who") == "you" and entry.get("kind") == "decision" and entry.get("approves") == work.id:
            if last is None or _time(last.get("at")) <= _time(entry.get("at")):
                return _time(entry.get("at")) or _time(work.item.get("created"))
    return None


def split(ctx: Context) -> tuple[list[Build], list[Build]]:
    """(the works that are built, in Q051's order; approved ones whose id another app's work has too, which aren't,
    since they would share their tries). Nothing while projects.toml can't be read."""
    if apps.projects_problem(ctx):
        return [], []
    decisions = ideas.load_decisions(ctx)
    found: list[Build] = []
    for work in work_store.all_work(ctx):
        text = files.read_text(ctx.projects_dir / work.app / "proposals" / f"{work.id}.md")
        if text is None:
            continue
        proposal = ideas.parse_proposal(f"{work.id}.md", text, work.app)
        if proposal.status != "APPROVED" or proposal.kind == ideas.SETUP_KIND or unfinished(ctx, work.app, work.id):
            continue
        at = _yes(work, decisions, timeline.read(ctx, app=work.app))
        if at is not None:
            found.append(Build(work, proposal.title, proposal.priority, at if 0 < at <= ctx.clock() else 0.0))
    found.sort(key=lambda b: (b.priority is None, b.priority or 0, b.approved, b.work.id, b.work.app))
    count = Counter(b.work.id.casefold() for b in found)
    return ([b for b in found if count[b.work.id.casefold()] == 1],
            [b for b in found if count[b.work.id.casefold()] > 1])


def builds(ctx: Context) -> list[Build]:
    """Q051: the works that are built, the finished ones too."""
    return split(ctx)[0]


def build_of(ctx: Context, work: Work) -> Build:
    """The `Build` of a work that a part is asked about."""
    return next((b for b in builds(ctx) if (b.work.app, b.work.id) == (work.app, work.id)),
                Build(work, work.id, None, 0.0))


def finished(work: Work) -> bool:
    return work.progress is not None and work.progress.state == "DONE"


# ---- what a part asks ------------------------------------------------------------------------------------------

def table(item: Mapping[str, Any], key: str) -> dict[str, Any]:
    """A table of `item.json`; a value of another shape counts as missing."""
    value = item.get(key)
    return value if isinstance(value, dict) else {}


def rows(item: Mapping[str, Any], key: str) -> list[dict[str, Any]]:
    """A list of tables of `item.json`; anything else in it, or in its place, counts as missing."""
    value = item.get(key)
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def private(ctx: Context, work: Work) -> bool:
    """Whether the work's runs stay on Claude: its app is strict or its rules can't be read, or what was approved
    (PROPOSAL.md; the names, notes and sources of its attachments) names a strict app. Yes, when that can't be told."""
    if rules.strict_app(ctx, work.app):
        return True
    try:
        proposal = work.dir / phases.PROPOSAL
        said = [files.read_bytes(proposal).decode("utf-8-sig", "replace")] if proposal.exists() else []
        said += approval._attached([work.dir / attachments.ATTACH])
    except (OSError, ValueError, RecursionError):
        return True
    return learn.strict_said(ctx)("\n".join(said))


def task(ctx: Context, cfg: Config, build: Build, phase: str, label: str, *, step: int = 0, cost: float | None = None,
         **data: Any) -> Task:
    """The task of one build run. Its cost is the phase's `[costs]` entry unless given; `data` goes to the phase."""
    work = build.work
    if cost is None:
        key = phases.REGISTRY.get(phase).cost_key if phase in phases.REGISTRY.names() else phase
        cost = float(cfg["costs"][key])
    approved = builds(ctx)
    keep = state.keep_going(ctx, {b.work.id for b in approved}, {b.work.id for b in approved if finished(b.work)})
    return Task("execute", f"{build.title}: {label}", cost, band=queue.BANDS["builds"], target=work.id, app=work.app,
                work=work.id, phase=phase, step=step, privacy="strict" if private(ctx, work) else "normal",
                keep_going=work.id in keep, last_at=work.last_at, data=data)


def _tries(work: str, phase: str, step: int) -> str:
    return runs.tries_key("execute", work=work, phase=phase, step=step)


def tries_key(task: Task) -> str:
    """The `tries_key` of every phase of a build."""
    return _tries(task.work or "", task.phase or "", task.step)


def used_up(ctx: Context, cfg: Config, work: Work, phase: str, step: int = 0) -> bool:
    """Whether this phase of the work has had its tries, so it isn't planned again."""
    return runs.exhausted(ctx, _tries(work.id, phase, step), cfg["runs"]["max_attempts"])


def last_try(ctx: Context, cfg: Config, task: Task) -> bool:
    """In a settle, where this try isn't counted yet: whether it was the last one."""
    done = runs.attempts(ctx).get(_tries(task.work or "", task.phase or "", task.step), 0)
    return bool(done + 1 >= cfg["runs"]["max_attempts"])


# ---- the files of a work ---------------------------------------------------------------------------------------

def code_of(work: Work) -> Path:
    return work_store.workdir(work.dir, work.item)


def bytes_of(path: Path) -> bytes | None:
    return files.read_bytes(path) if path.is_file() else None


def text_of(data: bytes | None) -> str:
    return (data or b"").decode("utf-8-sig", "replace")


# ---- how a run begins ------------------------------------------------------------------------------------------

def now(ctx: Context, task: Task) -> Work:
    """The task's work as it is now; NotNow when it is gone."""
    work = work_store.load_work(ctx, task.app or "", task.work or "")
    if work is None:
        raise NotNow(GONE)
    return work


def setup(ctx: Context, task: Task, *, commands: bool = False, may_write: Sequence[str] = (), map_ok: bool = False,
          design: bool = False, read: Sequence[Path] = ()) -> RunSetup:
    """Every build run's setup: it works in the work's folder, and gets no other work's and not the app's records. The
    code folder is made when it isn't there. `commands` gives a shell only in Ubuntu's sandbox (`task.data["ubuntu"]`)
    and while the rules give commands; what it got is kept in `task.data["commands"]` for `values`. NotNow when the work
    can't be built now."""
    work = now(ctx, task)
    app = work.app
    try:
        code = approval.code_folder(ctx, app, work.id)
        eff = rules.effective(ctx, app, work.id)
        if commands and reads.data_in(ctx, app, work.dir):      # the guard says it too, but only after a copy was made
            raise NotNow(reads.HOLDS_DATA.format(app=app))
        ubuntu = bool(task.data.get("ubuntu"))
        commands = commands and ubuntu and bool(eff.values["commands"])
        add_dirs = [Path(folder) for folder in read]
        deny = reads.run_deny(ctx, app, work.id, commands=commands, folders=[work.dir, *add_dirs])
    except rules.RulesUnreadable as err:
        raise NotNow(NO_RULES.format(app=app)) from err
    except (approval.SettingUp, ValueError) as err:
        raise NotNow(str(err)) from err
    task.data["commands"] = commands
    forms = form.of(work)
    network: dict[str, Any] = {}
    env_file = ""
    if commands:
        network = form.network(eff, forms)
        env_file = form.prepare(work.dir, code, forms)
    return RunSetup(cwd=work.dir, tools=[*TOOLS, *(["Bash"] if commands else [])], deny=deny, add_dirs=add_dirs,
                    shell=commands, ubuntu=commands, network=network, env_file=env_file, work_dir=work.dir,
                    workdir=code, may_write=tuple(may_write), map_ok=map_ok, design=design,
                    emulator=commands and "android" in forms)


def values(ctx: Context, task: Task, work: Work, *, attached: str = "") -> dict[str, str]:
    """What a build run's template is filled with: date, slug, workdir, workdir_note, rules, attachments. `attached`: how
    this phase uses the user's attachments; "" leaves them out. Asked after `setup`."""
    eff = rules.effective(ctx, work.app, work.id)
    folder = work_store.workdir(work.dir, work.item).name
    commands = None
    if task.data.get("commands"):
        built = form.rule(form.of(work), eff.values["internet"], folder)
        commands = rules.commands_rule(ctx, eff, folder, build="\n".join(filter(None, (built, HIDDEN))))
    note = " (a new app)"
    if work.item.get("kind") == "repo":
        commit = work.item.get("base_commit")
        at = f" at commit {commit[:10]}" if isinstance(commit, str) else ""
        note = f" (a copy of {work.app}{at}, tracked files only)"
    said = attachments.prompt_note(work.dir / attachments.ATTACH, attachments.ATTACH, attached) if attached else ""
    return {"date": time.strftime("%Y-%m-%d", time.localtime(ctx.clock())), "slug": work.id, "workdir": folder,
            "workdir_note": note, "rules": rules.exec_rules(ctx, eff, commands), "attachments": said}


# ---- how a run ends --------------------------------------------------------------------------------------------

def written(ctx: Context, work: Work, key: str, player: str) -> None:
    """Who wrote a plan or a brief (`written_by`), so the other family checks it; a new one needs a new check. The
    caller holds the journal's lock and the work's."""
    item = work_store.load_item(work.dir)
    if item is None:
        raise FileNotFoundError(f"no work item {work.app}/{work.id}")
    item["written_by"] = {**table(item, "written_by"), key: player}
    item["checks"] = {k: v for k, v in table(item, "checks").items() if k != key}
    work_store.save_item(work.dir, item)


def note_problems(work: Work, key: str, found: list[str]) -> None:
    """Keep what `key`'s file lacks (`item.json`'s `problems`) for the next run's prompt, and nothing when it lacks
    nothing. The caller holds the journal's lock and the work's."""
    item = work_store.load_item(work.dir)
    if item is None:
        raise FileNotFoundError(f"no work item {work.app}/{work.id}")
    listed = {name: value for name, value in table(item, "problems").items() if name != key}
    if found:
        listed[key] = found
    if listed:
        item["problems"] = listed
    else:
        item.pop("problems", None)
    work_store.save_item(work.dir, item)


def settle(ctx: Context, task: Task, result: RunResult, label: str, take: Callable[[Work], Settled], *,
           written: Sequence[str] = ()) -> Settled:
    """Every build run's end, under the journal's lock and then the work's: `take` says what came of it, and a run that
    was cut short leaves v1's note in PROGRESS.md (B045). Then the files named in `written` (below the work's folder) and
    those `take` kept are committed in `projects`."""
    app, slug = task.app or "", task.work or ""
    try:
        with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT), \
                ctx.lock(work_store.lock_key(app, slug), timeout=journal.LOCK_TIMEOUT):
            work = work_store.load_work(ctx, app, slug)
            if work is None:
                return Settled(False, LOST_WORK)
            done = take(work)
            paths = [work.dir / name for name in written]
            paths += [work.dir / name for name in done.kept]          # a full path stays as it is
            stop = result.stop
            progress = work.dir / work_store.PROGRESS
            if not stop.startswith("finished") and not stop.startswith(runs.UNREACHED) and progress.exists():
                stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(ctx.clock()))
                work_store.append_note(progress, f"{stamp}: run {result.run_id} was stopped ({stop}) during {label}. "
                                                 "Check the files before continuing.")
                paths.append(progress)
    except files.Locked:
        return Settled(False, registry.BUSY)
    if paths:
        text = files.read_text(ctx.projects_dir / app / "proposals" / f"{slug}.md")
        title = ideas.parse_proposal(f"{slug}.md", text, app).title if text is not None else slug
        history.commit(ctx, "projects", f"{label}: {title}", list(paths))
    return done
