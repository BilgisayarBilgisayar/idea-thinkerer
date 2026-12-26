"""Proposals (SPEC 3.3, 7; G5 brief, step 35): an idea line of the inbox becomes a written proposal that waits for the
user. v1's `plan_tasks` (its propose part), `run_proposal_task` and `decisions_block`, as a flow and one phase.

A proposal for a new app is written into `ideas\\proposals\\`; a line marked (project `name`) gives one in that app's own
`proposals\\`. An app named in the text is read through its records and its copy, never the user's folder. Asking for the
tasks writes nothing (a dry run and the page's queue ask too); the upkeep links a proposal whose run ended before its
link, and then notices the user's decisions. A run never decides: only a change seen to begin at a proposal that waited
for the user, or that they had decided, is theirs. While `inbox.json` can't be read, nothing is proposed or linked: every idea
would be written up again.
"""
from __future__ import annotations

import math
import re
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import Config
from ..engine import claude, phases, queue
from ..engine.decide import Task
from ..engine.phases import RunResult, RunSetup, Settled
from ..store import apps, attachments, files, history, ideas, runs
from . import pictures, registry, rules
from .registry import Stage, StageKind, Thing

if TYPE_CHECKING:
    from ..context import Context

TOOLS = ("Read", "Glob", "Grep", "Write", "Edit")
ORIGIN = "Your ideas"
NO_FILE = "the run didn't write the proposal"
ATTACH_USE = ("Build the proposal on them: where one shapes it (their code to start from, a screen "
              "to match), say so in the section it shapes and name the file.")
WRAP_UP = ("Quota wrap-up: finish {name} as it stands (mark unfinished sections 'TODO: unfinished, quota ran out') "
           "and stop. Write nothing else.")
ASK = "\"{title}\" is written up: approve it, ask for changes, or say no."
STAGES: Mapping[str, StageKind] = {
    "proposal": StageKind("user", ASK, "/idea/{idea}#decide"),
    "app_proposal": StageKind("user", ASK, "/app/{app}?tab=work#decide"),
    "alert": StageKind("user", "{text}", "/ideas"),
    "app": StageKind("app"),
    "done": StageKind("done"),
}
DECIDED_FROM = ("PROPOSED", "REJECTED", "APPROVED")     # not a first sight (I008), not from REVISE (a run writes it)
_MARK = re.compile(r"\(project `([^`]+)`\)", re.IGNORECASE)


def apps_named(ctx: Context, text: str) -> list[str]:
    """The apps a text names in `backticks`, any case. Backticks only, so an idea that merely uses a common word doesn't
    pull in an app of that name. An app with a folder of records is found even while projects.toml is broken."""
    low = text.lower()
    return [app.name for app in apps.apps(ctx, sync=False) if f"`{app.name.lower()}`" in low]


def app_of(ctx: Context, line: str) -> str | None:
    """The app of a line marked (project `name`), in the app's own spelling: the last mark that names one counts."""
    known = {app.name.lower(): app.name for app in apps.apps(ctx, sync=False)}
    marked = [known[m.lower()] for m in _MARK.findall(line) if m.lower() in known]
    return marked[-1] if marked else None


def note_decisions(ctx: Context) -> int:
    """Upkeep: each change of a proposal's status by the user is one entry in state\\decisions.json; how many are new.
    Every status is noted as seen; only a change from one of `DECIDED_FROM` is a decision."""
    seen = ideas.load_seen(ctx)
    now_seen, new = ideas.detect_decisions(ideas.load_proposals(ctx), seen, ctx.clock())
    new = [d for d in new if d["from"] in DECIDED_FROM]
    ideas.add_decisions(ctx, new)                   # first: a crash between the two repeats one, and loses none
    if now_seen != seen:
        ideas.save_seen(ctx, now_seen)
    return len(new)


def _line_of(line: str) -> str:
    """A line as a proposal's `Inbox line` field gives it back (its quotes stripped)."""
    return line.strip('"')


def _see_waiting(ctx: Context, name: str) -> None:
    """Note the proposal as seen waiting, so an answer given before the next pass is still a change from PROPOSED."""
    seen = ideas.load_seen(ctx)
    entry = seen.get(name)
    if not (isinstance(entry, dict) and entry.get("status") == "PROPOSED"):
        seen[name] = {"status": "PROPOSED", "since": ctx.clock()}
        ideas.save_seen(ctx, seen)


def _rewrite(ctx: Context, path: Path, change: Callable[[str], str]) -> None:
    """`change` the proposal's text in the file's own style, under its lock; nothing is written when it is the same."""
    with ctx.lock(f"proposal-{path.stem}"):
        text, newline = files.read_doc(path)
        changed = change(text)
        if changed != text:
            files.write_doc(path, changed, newline)


def _move_attachments(ctx: Context, line: str, stem: str) -> None:
    """The idea's attachments become its proposal's (I002). One that can't be moved stays where it is."""
    try:
        attachments.merge(ctx, attachments.folder(ctx, idea=ideas.idea_key(line)),
                          attachments.folder(ctx, idea=stem), move=True)
    except (OSError, ValueError, files.Locked) as err:
        ctx.log.warning("the attachments of an idea were not moved (%s: %s)", type(err).__name__, err)


def _save_history(ctx: Context, message: str, written: Sequence[tuple[str | None, Path]]) -> None:
    """One commit per repository touched: `written` is (app or None, proposal file), and inbox.json and learned.md."""
    own: list[Path | str] = [path for path in (ctx.ideas / "inbox.json", ideas.learned_path(ctx)) if path.exists()]
    own += [path for app, path in written if app is None]
    history.commit(ctx, "ideas", message, own)
    if theirs := [path for app, path in written if app is not None]:
        history.commit(ctx, "projects", message, list(theirs))


def link_found(ctx: Context) -> int:
    """Upkeep: link each proposal whose `Inbox line` is in the inbox without a link (a run ended between the file and
    the link); how many. One that was never noted as seen is a lost run's: the user hasn't seen it, so whatever status
    the run left, it is set to PROPOSED. Any other is linked as it is: its status may be the user's answer."""
    if ideas.links_problem(ctx):
        return 0
    linked = ideas.links(ctx)
    free = {_line_of(line): line for line in reversed(ideas.load_inbox(ctx)) if line not in linked}
    written: list[tuple[str | None, Path]] = []
    for p in ideas.load_proposals(ctx):
        line = free.pop(p.inbox_line, None) if p.inbox_line else None
        if line is None:
            continue
        path = ideas.proposal_path(ctx, p.stem, p.app)
        if p.name not in ideas.load_seen(ctx):
            if p.status != "PROPOSED":
                ctx.log.warning("the proposal %s was left with status %s; set to PROPOSED", p.name, p.status)
                try:
                    _rewrite(ctx, path, lambda text: ideas.set_field(text, "Status", "PROPOSED"))
                except (OSError, ValueError, files.Locked) as err:      # unlinked, so the next pass tries again
                    ctx.log.warning("%s could not be rewritten (%s)", p.name, type(err).__name__)
                    continue
            _see_waiting(ctx, p.name)
        _move_attachments(ctx, line, p.stem)            # before the link: a crash between leaves it to be done again
        ideas.link(ctx, line, proposal=p.name, app=p.app)
        written.append((p.app, path))
    if written:
        _save_history(ctx, "Link proposals to their ideas", written)
    return len(written)


def open_count(proposals: Sequence[ideas.Proposal]) -> int:
    """How many wait for the user."""
    return sum(1 for p in proposals if p.status == "PROPOSED")


def waits_for_answers(ctx: Context, key: str) -> bool:
    """Whether the idea `key` isn't ready to be written up: a guess or the line-up is still to run, or the user is still
    to be asked (step 109)."""
    from . import wishes                # wishes imports this module
    return wishes.waits(ctx, key)


def next_idea(ctx: Context, cfg: Config, proposals: Sequence[ideas.Proposal]) -> str | None:
    """I009, I010: the first inbox line not written up, with tries left and not waiting for answers; None while
    `max_open_proposals` are open or inbox.json can't be read. It writes nothing."""
    if ideas.links_problem(ctx) or open_count(proposals) >= cfg["runs"]["max_open_proposals"]:
        return None
    linked = ideas.links(ctx)
    written = {p.inbox_line for p in proposals if p.inbox_line}
    for line in ideas.load_inbox(ctx):
        if line in linked or _line_of(line) in written:
            continue
        if runs.exhausted(ctx, runs.tries_key("propose", line=line), cfg["runs"]["max_attempts"]):
            continue
        if not waits_for_answers(ctx, ideas.idea_key(line)):
            return line
    return None


# ---- the run -------------------------------------------------------------------------------------------

def _target(ctx: Context, task: Task) -> Path:
    return ideas.proposal_path(ctx, str(task.data["file"]).removesuffix(".md"), task.app)


def _setup(ctx: Context, task: Task) -> RunSetup:
    """The run works in ideas\\. Each named app gives its records and its copy to read, with its rules; rules that can't
    all be known raise, and the run doesn't start."""
    ctx.ideas.mkdir(parents=True, exist_ok=True)
    _target(ctx, task).parent.mkdir(parents=True, exist_ok=True)        # before reply_reads: it gives what exists
    if _pending(ctx):
        ideas.ensure_learned(ctx)
    add_dirs: list[Path] = []
    deny = [f"Edit({claude.rule_path(ctx.ideas / name)})" for name in ("inbox.md", "about-me.md")]
    for name in apps_named(ctx, str(task.data["line"])):
        try:
            given, rules_of = rules.reply_reads(ctx, name)
        except rules.RulesUnreadable as err:
            raise rules.RulesUnreadable(f"the rules of {name} can't be read: {err}") from err
        add_dirs += given
        deny += rules_of
    if task.app and ctx.projects_dir / task.app not in add_dirs:
        add_dirs.append(ctx.projects_dir / task.app)
    return RunSetup(cwd=ctx.ideas, tools=list(TOOLS), deny=deny, add_dirs=add_dirs,
                    wrap_up_message=WRAP_UP.format(name=task.data["file"]))


def _pending(ctx: Context) -> list[tuple[dict[str, Any], ideas.Proposal | None]]:
    """The decisions not yet in learned.md that this run is asked to record, each with its proposal (None when it is
    gone). A strict app's are left out: the user's notes on it don't go into learned.md, which other runs read."""
    by_name = {p.name: p for p in ideas.load_proposals(ctx)}
    out = []
    for d in ideas.load_decisions(ctx):
        if not isinstance(d, dict) or d.get("learned") or not isinstance(d.get("proposal"), str):
            continue
        found = by_name.get(d["proposal"])
        if found is None or found.app is None or not rules.strict_app(ctx, found.app):
            out.append((d, found))
    return out


def _when(at: Any) -> str:
    if isinstance(at, bool) or not isinstance(at, (int, float)) or not math.isfinite(at) or not 0 < at <= runs.LATEST:
        return "at a time not known"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(at))


def _decisions_block(ctx: Context) -> tuple[str, str]:
    """v1's section asking the run to record the user's recent decisions, and its clause; ("", "") when there are none.
    An app's proposal isn't in the run's folder, so the user's notes on it are quoted here."""
    lines = []
    for d, found in _pending(ctx):
        name = d["proposal"]
        line = (f"- `{name if found is not None and found.app else 'proposals/' + name}` ({d.get('title')}): "
                f"{d.get('from') or 'new'} -> {d.get('to')}, {_when(d.get('at'))}")
        if found is not None and found.app:
            text = files.read_text(ideas.proposal_path(ctx, found.stem, found.app)) or ""
            bounds = ideas.section_bounds(text, "Your notes")
            notes = text[bounds[0]:bounds[1]].strip().splitlines()[1:] if bounds else []
            line += f" (about the app `{found.app}`; its \"Your notes\":)" + "".join(f"\n  > {x}" for x in notes)
        lines.append(line)
    if not lines:
        return "", ""
    block = ("\n## Also: record the user's recent decisions\n\n"
             "The user changed these proposals since the last run:\n\n" + "\n".join(lines) + "\n\n"
             "Read each one, especially \"Your notes\". Then append one dated line per decision to "
             "`learned.md`, naming the proposal's file: what the user decided, their reason if they gave one, and any "
             "pattern worth remembering for future proposals. Keep the existing lines.\n")
    return block, " Also append to `learned.md` as described below."


def _project_note(ctx: Context, task: Task) -> str:
    """Where to read each named app: its copy and its records, never the user's folder."""
    out = ""
    for name in apps_named(ctx, str(task.data["line"])):
        copy, records = ctx.copies / name, ctx.projects_dir / name
        places = [f"its code is at `{copy}`"] if copy.is_dir() else []
        places += [f"its records (plans, reports, maps) are at `{records}`"] if records.is_dir() else []
        out += (f"\n**Your code for this idea:** the registered project `{name}`"
                + (": " + " and ".join(places) if places else "") + ". Read "
                "it before proposing (you can read it but not change it), so the plan builds on what exists. "
                "Approved work runs in the app's own copy of it, and the user puts the result in their folder "
                "from the project's page, so say that under \"Where it lives\".\n")
    if task.app:
        out += f"\nThe idea is for the app `{task.app}`: propose a change to it, not a new app.\n"
    return out


def _prompt(ctx: Context, task: Task) -> str:
    from . import wishes                # wishes imports this module
    line = str(task.data["line"])
    key = ideas.idea_key(line)
    block, clause = _decisions_block(ctx)
    path = str(_target(ctx, task)) if task.app else f"proposals/{task.data['file']}"
    note = attachments.prompt_note(attachments.folder(ctx, idea=key), f"{attachments.ATTACH}\\{key}", ATTACH_USE)
    return phases.render_prompt(
        ctx, "propose.md", date=time.strftime("%Y-%m-%d", time.localtime(ctx.clock())), line=line, origin=ORIGIN,
        path=path, decisions=block, learn_clause=clause, project_note=_project_note(ctx, task), attachments=note,
        pictures=pictures.text(), points=wishes.points_text(wishes.load(ctx, key)))


def _writable(ctx: Context, task: Task) -> list[str]:
    return [str(_target(ctx, task)), str(ideas.learned_path(ctx))]


def _wrap_up_writable(ctx: Context, task: Task) -> list[str]:
    return [str(_target(ctx, task))]


def _mark_learned(ctx: Context) -> None:
    """A decision is learned once learned.md names its proposal's file."""
    learned = files.read_text(ideas.learned_path(ctx)) or ""
    ideas.mark_learned(ctx, [
        d["proposal"] for d, _found in _pending(ctx)
        if re.search(rf"(?<![A-Za-z0-9_-]){re.escape(d['proposal'])}", learned, re.IGNORECASE)])


def _settle(ctx: Context, task: Task, result: RunResult) -> Settled:
    """The job is done when the file is there with status PROPOSED (its name was free when the task was made). A file
    that is there is made a waiting proposal of the task's line either way, since a run never decides and the user can't
    have seen it: status PROPOSED, the task's `Inbox line`, noted as seen. When the run had written another status, the
    job isn't done and the upkeep links the file. Otherwise the attachments, the link, what was learned and the history
    follow; a broken inbox.json is left alone, and the upkeep links later."""
    path = _target(ctx, task)
    text = files.read_text(path)
    if text is None:
        return Settled(False, NO_FILE)
    found = ideas.parse_proposal(path.name, text, task.app)
    line = str(task.data["line"])

    def waiting(text: str) -> str:
        if found.status != "PROPOSED":
            text = ideas.set_field(text, "Status", "PROPOSED")
        if found.inbox_line != _line_of(line):              # step 36 finds the idea by it
            text = ideas.set_field(text, "Inbox line", f'"{line}"')
        return text

    _rewrite(ctx, path, waiting)
    _see_waiting(ctx, path.name)
    if found.status != "PROPOSED":
        ctx.log.warning("the proposal %s was written with status %s; set to PROPOSED", path.name, found.status)
        _save_history(ctx, f"Propose: {found.title}", [(task.app, path)])
        return Settled(False, f"the proposal's status is {found.status}, not PROPOSED")
    if ideas.links_problem(ctx) is None:
        _move_attachments(ctx, line, found.stem)
        ideas.link(ctx, line, proposal=path.name, app=task.app)
    _mark_learned(ctx)
    _save_history(ctx, f"Propose: {found.title}", [(task.app, path)])
    return Settled(True, kept=(str(path),))


PROPOSE = phases.Phase(
    name="propose", flow="proposal", job=None, role="proposal", cost_key="propose", setup=_setup, prompt=_prompt,
    writable=_writable, wrap_up_writable=_wrap_up_writable, settle=_settle,
    tries_key=lambda task: runs.tries_key("propose", line=str(task.data["line"])))
phases.REGISTRY.register(PROPOSE)


# ---- the flow "proposal" -------------------------------------------------------------------------------

@dataclass(frozen=True)
class _Written(Thing):
    """A proposal (or the broken link file), with what `things` found, so `stage` doesn't look again."""
    name: str = "done"
    since: float = 0.0
    text: str = ""


def _stage_name(p: ideas.Proposal) -> str:
    if p.status == "PROPOSED":
        return "app_proposal" if p.app else "proposal"
    return "app" if p.status in ("APPROVED", "REVISE") else "done"          # step 36 says more


@dataclass
class Proposals:
    name: str = "proposal"
    stages: Mapping[str, StageKind] = field(default_factory=lambda: STAGES)
    upkeep: Sequence[Callable[[Context], object]] = (link_found, note_decisions)       # in this order

    def things(self, ctx: Context) -> Iterable[Thing]:
        if problem := ideas.links_problem(ctx):
            yield _Written("inbox-links", "Ideas", name="alert", text=problem)
        seen = ideas.load_seen(ctx)
        for p in ideas.load_proposals(ctx):
            if p.kind == ideas.SETUP_KIND:                  # an audit setup is the audits' (step 49 on)
                continue
            entry = seen.get(p.name)
            since = entry.get("since") if isinstance(entry, dict) else None
            good = (isinstance(since, (int, float)) and not isinstance(since, bool) and math.isfinite(since)
                    and 0 < since <= runs.LATEST)
            yield _Written(f"{p.app}/{p.stem}" if p.app else p.stem, p.title, p.app,
                           idea=ideas.idea_key(p.inbox_line) if p.inbox_line else p.stem, name=_stage_name(p),
                           since=float(since) if good and since is not None else 0.0,
                           private=p.app is None and any(rules.strict_app(ctx, name) for name in
                                                         apps_named(ctx, f"{p.title}\n{p.inbox_line}")))

    def stage(self, ctx: Context, thing: Thing) -> Stage:
        if not isinstance(thing, _Written):
            raise ValueError(f"not a proposal: {thing.key}")
        values = {"text": thing.text} if thing.name == "alert" else {}
        return registry.make(self, thing, thing.name, since=thing.since, **values)

    def tasks(self, ctx: Context, cfg: Config, now: float) -> list[Task]:
        """At most one a pass: the next idea (I009)."""
        if ideas.links_problem(ctx):
            return []
        line = next_idea(ctx, cfg, ideas.load_proposals(ctx))
        if line is None:
            return []
        stem = ideas.unique_slug(ideas.slugify(line), ideas.taken_stems(ctx))
        strict = any(rules.strict_app(ctx, name) for name in apps_named(ctx, line))
        return [Task("propose", line, float(cfg["costs"]["propose"]), band=queue.BANDS["propose"],
                     target=ideas.idea_key(line), app=app_of(ctx, line), phase=PROPOSE.name,
                     privacy="strict" if strict else "normal", data={"line": line, "file": f"{stem}.md"})]


FLOW = Proposals()
