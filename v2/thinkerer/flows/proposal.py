"""Proposals (SPEC 3.3, 7; G5 brief, steps 35 and 36): an idea line of the inbox becomes a written proposal that waits for
the user, and one they send back is revised. v1's `plan_tasks` (its propose and revise part), `run_proposal_task` and
`decisions_block`, as a flow and two phases. What the user decides is `approval`, offered here under the same names.

A proposal for a new app is written into `ideas\\proposals\\`; a line marked (project `name`) gives one in that app's own
`proposals\\`. An app named in the text is read through its records and its copy, never the user's folder. Asking for the
tasks writes nothing (a dry run and the page's queue ask too); the upkeep links a proposal whose run ended before its
link, and then notices the user's decisions. A run never decides: only a change seen to begin at a proposal that waited
for the user, or that they had decided, is theirs, and what stands after a REVISE is only when a button of theirs wrote
it since a run last had the file (`_by_a_button`); anything else is set back to PROPOSED. While `inbox.json` can't be
read, nothing is proposed or linked: every idea would be written up again.

Whether an idea or a proposal is private is one question, `names_private`: it looks at all a run would be told of it.

What the journal follows (a proposal, inbox.json, the attachments) is written under the journal's lock, taken first, so
Take it back on a button never undoes a run's part. A run that couldn't have it in time has written its proposal all the
same: the next upkeep links it.

A revision keeps the user's notes by the program's hand: what was under "Your notes" when the task was made is put back
where a run dropped it.
"""
from __future__ import annotations

import hashlib
import math
import os
import re
import time
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import Config
from ..engine import claude, phases, queue
from ..engine.decide import Task
from ..engine.phases import RunResult, RunSetup, Settled
from ..store import apps, attachments, files, history, ideas, journal, runs
from ..store import work as work_store
from . import learn, pictures, registry, rules
from .approval import BECOMES as BECOMES
from .approval import HALF, STEM, _attached, _idea_of, _sources, rewrite, see_waiting
from .approval import approve as approve, ask_changes as ask_changes, becomes as becomes, code_folder as code_folder
from .approval import finish as finish, reject as reject
from .registry import BUSY, Stage, StageKind, Thing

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
RUN = "run"                     # in a proposal's entry of state\proposals.json: when its last revision began
CHANGED = "the proposal changed since its revision was planned; the next pass looks at it again"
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


def _at(value: Any) -> float | None:
    """A time that one of our files holds; None for anything else."""
    good = isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < value <= runs.LATEST
    return float(value) if good else None


def _same(value: Any, name: str | None) -> bool:
    return isinstance(value, str) and name is not None and value.casefold() == name.casefold()


def _cut_short(ctx: Context, p: ideas.Proposal) -> bool:
    """Whether an approval of `p` has begun and not ended: the mark in its app, or the one in `state\\`, names it."""
    if p.app is None:
        return False
    app, half = apps.load_app(ctx, p.app), files.read_json(ctx.state / HALF, {})
    return (app is not None and app.approving is not None and _same(app.approving.get("proposal"), p.stem)) \
        or (_same(half.get("app"), p.app) and _same(half.get("stem"), p.stem))


def _by_a_button(ctx: Context, p: ideas.Proposal, after: float) -> bool:
    """Whether the word in the proposal's file is the user's: their approve or reject left the file so, byte for byte, no
    earlier than `after`, when a run last began that may write there (it can put an old text back). An approval that ended
    in a power cut wrote no action, but its mark is there (no run begins while it is: `_revisions`), or the work it made.
    No run writes in `state\\`, in `app.json` or in a work's `item.json`."""
    if p.status == "APPROVED" and p.app is not None:
        made = work_store.load_item(work_store.work_dir(ctx, p.app, p.stem)) or {}
        if _cut_short(ctx, p) or (_at(made.get("created")) or -math.inf) >= after:
            return True
    rel = f"projects/{p.app}/proposals/{p.name}" if p.app else f"ideas/proposals/{p.name}"
    mark = hashlib.sha256(files.read_bytes(ideas.proposal_path(ctx, p.stem, p.app))).hexdigest()
    return any(act.kind in ("approve", "reject") and act.at >= after and any(
        digest == mark and os.path.normcase(name) == os.path.normcase(rel) for name, digest in act.after.items())
        for act in journal.actions(ctx))


def _last_run(entry: Mapping[str, Any]) -> float:
    """From when on a word in a proposal seen as REVISE can't be a run's: that was seen then, or its last revision began.
    Never, when the entry doesn't say."""
    since, run = _at(entry.get("since")), _at(entry.get(RUN, entry.get("since")))
    return math.inf if since is None or run is None else max(since, run)


def _ask_again(ctx: Context, p: ideas.Proposal, after: float) -> ideas.Proposal | None:
    """`p` was seen as REVISE and says another word than PROPOSED now. Unless a button of the user's wrote that since
    `after`, it is the run's: it becomes PROPOSED. None when that couldn't be written now."""
    path = ideas.proposal_path(ctx, p.stem, p.app)
    try:
        with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
            now = ideas.parse_proposal(p.name, files.read_text(path) or "", p.app)
            if now.status in ("REVISE", "PROPOSED") or _by_a_button(ctx, now, after):
                return now
            rewrite(ctx, path, lambda text: ideas.set_field(text, "Status", "PROPOSED"))
    except (OSError, ValueError, files.Locked) as err:
        ctx.log.warning("%s could not be set back to PROPOSED (%s)", p.name, type(err).__name__)
        return None
    ctx.log.warning("the proposal %s was sent back and says %s, but not by the user; set to PROPOSED", p.name, now.status)
    _save_history(ctx, f"Not decided by you: {now.title}", [(p.app, path)])
    return replace(now, status="PROPOSED")


def note_decisions(ctx: Context) -> int:
    """Upkeep: each change of a proposal's status by the user is one entry in state\\decisions.json; how many are new.
    Every status is noted as seen; only a change from one of `DECIDED_FROM` is a decision. A yes or a no taken back is one
    too, so an old approval is never the newest word on a proposal that waits again. What a revision's run wrote over the
    user's REVISE before it died is set back to PROPOSED here (`_ask_again`), so the user is asked."""
    at = ctx.clock()                    # before anything is read: what a button writes over it is later
    seen = ideas.load_seen(ctx)
    # one per name: while an approval is half done the proposal is in two places, and the app's copy (the later) counts
    proposals = {p.name: p for p in ideas.load_proposals(ctx)}
    held = {}
    for p in list(proposals.values()):
        entry = seen.get(p.name)
        # an audit setup is the audits', but not one that says so only since a revision's run had it
        if isinstance(entry, dict) and entry.get("status") == "REVISE" and p.status not in ("REVISE", "PROPOSED") \
                and (p.kind != ideas.SETUP_KIND or RUN in entry):
            if (now := _ask_again(ctx, p, _last_run(entry))) is None:
                held[p.name] = entry                    # still to be set back: the next pass tries again
                del proposals[p.name]
            else:
                proposals[p.name] = now
    now_seen, new = ideas.detect_decisions(proposals.values(), seen, at)
    for name, entry in now_seen.items():
        if entry["status"] == "REVISE" and RUN in seen.get(name, {}):
            entry[RUN] = seen[name][RUN]
    now_seen.update(held)
    new = [d for d in new if d["from"] in DECIDED_FROM]
    ideas.add_decisions(ctx, new)                   # first: a crash between the two repeats one, and loses none
    if now_seen != seen:
        ideas.save_seen(ctx, now_seen)
    return len(new)


# ---- what is private ------------------------------------------------------------------------------------

def names_private(ctx: Context, line: str, text: str = "", *, stem: str = "", app: str | None = None,
                  says: Callable[[str], bool] | None = None) -> bool:
    """E32: whether anything a run is told of an idea or its proposal names a strict app, or is a strict app's: its line,
    the proposal's `text`, each attached file's name, note and source, and all that is kept in its wishes. The one question
    every task and prompt made from an idea or a proposal asks. Yes, when a part of it can't be read. `says`: a
    `learn.strict_said` to ask more than once."""
    from . import wishes                # wishes imports this module
    says = says or learn.strict_said(ctx)
    key = ideas.idea_key(line) if line else stem
    said = [line, text]
    try:
        if app is not None and rules.strict_app(ctx, app):
            return True
        sources = _sources(ctx, stem or key, key)
        for folder in sources:
            listed = files.read_json(folder / attachments.INDEX, None)
            if not isinstance(listed, list) and os.path.lexists(folder / attachments.INDEX):
                return True
        said += _attached(sources)
        kept = wishes.load(ctx, key) if line else None
        if kept is not None:
            said += wishes.words(kept)
        elif line and os.path.lexists(wishes.path(ctx, key)):
            return True
    except (OSError, ValueError, RecursionError):
        return True
    return says("\n".join(said))


def _private(ctx: Context, p: ideas.Proposal, text: str, says: Callable[[str], bool]) -> bool:
    """`names_private` of a proposal whose words are `text`."""
    return names_private(ctx, _idea_of(ctx, p)[0], text, stem=p.stem, app=p.app, says=says)


def _line_of(line: str) -> str:
    """A line as a proposal's `Inbox line` field gives it back (its quotes stripped)."""
    return line.strip('"')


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


def _unlinked(ctx: Context) -> list[tuple[str, ideas.Proposal]]:
    """(inbox line, proposal) of each proposal whose line has no link."""
    linked = ideas.links(ctx)
    free = {_line_of(line): line for line in reversed(ideas.load_inbox(ctx)) if line not in linked}
    found = ((free.pop(p.inbox_line, None) if p.inbox_line else None, p) for p in ideas.load_proposals(ctx))
    return [(line, p) for line, p in found if line is not None]


def link_found(ctx: Context) -> int:
    """Upkeep: link each proposal whose `Inbox line` is in the inbox without a link (a run ended between the file and
    the link); how many. One that was never noted as seen is a lost run's, so whatever status the run left, it is set to
    PROPOSED, unless the user has pressed a button on it already. Any other is linked as it is: its status may be the
    user's answer."""
    if ideas.links_problem(ctx) or not _unlinked(ctx):
        return 0
    try:
        with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
            written = _link_them(ctx)
    except files.Locked:
        ctx.log.warning("the proposals without a link are linked at the next pass (a lock)")
        return 0
    if written:
        _save_history(ctx, "Link proposals to their ideas", written)
    return len(written)


def _link_them(ctx: Context) -> list[tuple[str | None, Path]]:
    """`link_found`'s part under the journal's lock: (app or None, file) of each proposal it linked."""
    written: list[tuple[str | None, Path]] = []
    for line, p in _unlinked(ctx):
        path = ideas.proposal_path(ctx, p.stem, p.app)
        if p.name not in ideas.load_seen(ctx):
            if p.status != "PROPOSED" and not _by_a_button(ctx, p, 0.0):        # its name was free: no older button
                ctx.log.warning("the proposal %s was left with status %s; set to PROPOSED", p.name, p.status)
                try:
                    rewrite(ctx, path, lambda text: ideas.set_field(text, "Status", "PROPOSED"))
                except (OSError, ValueError, files.Locked) as err:      # unlinked, so the next pass tries again
                    ctx.log.warning("%s could not be rewritten (%s)", p.name, type(err).__name__)
                    continue
            see_waiting(ctx, p.name)
        _move_attachments(ctx, line, p.stem)            # before the link: a crash between leaves it to be done again
        ideas.link(ctx, line, proposal=p.name, app=p.app)
        written.append((p.app, path))
    return written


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


def _named(ctx: Context, task: Task) -> list[str]:
    """The apps a run reads: those its idea's line names, or for a revision those the proposal names and its own."""
    names = apps_named(ctx, str(task.data.get("before") or task.data["line"]))
    if task.app and task.app.lower() not in {name.lower() for name in names}:
        names.append(task.app)
    return names


def _reading(ctx: Context, task: Task) -> RunSetup:
    """The run works in ideas\\. Each named app gives its records and its copy to read, with its rules; rules that can't
    all be known raise, and the run doesn't start."""
    ctx.ideas.mkdir(parents=True, exist_ok=True)
    _target(ctx, task).parent.mkdir(parents=True, exist_ok=True)        # before reply_reads: it gives what exists
    if task.privacy != "strict" and _pending(ctx):
        ideas.ensure_learned(ctx)
    add_dirs: list[Path] = []
    deny = [f"Edit({claude.rule_path(ctx.ideas / name)})" for name in ("inbox.md", "about-me.md")]
    for name in _named(ctx, task):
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


def _setup(ctx: Context, task: Task) -> RunSetup:
    """A new proposal's run. Its file's name is free, so anything noted as seen under it is a deleted one's: forgotten,
    or a run that ended before its settle could pass for the user's answer."""
    seen = ideas.load_seen(ctx)
    if seen.pop(str(task.data["file"]), None) is not None:
        ideas.save_seen(ctx, seen)
    if names_private(ctx, str(task.data["line"]), app=task.app):        # again: a file may be attached since
        task.privacy = "strict"
    return _reading(ctx, task)


def _revise_setup(ctx: Context, task: Task) -> RunSetup:
    """A revision's run. The user's REVISE is noted first, and when the run began: whatever word it writes then follows a
    REVISE, which is never taken for the user's, and nor is an old answer of theirs that it puts back. One that isn't as it
    was planned (they took their REVISE back) gets no run. The proposal is committed as it is: a run that dies before its
    settle may have dropped a note, and one written by hand is in no commit yet."""
    note_decisions(ctx)
    path = _target(ctx, task)
    seen = ideas.load_seen(ctx)
    entry = seen.get(path.name)
    if files.read_text(path) != task.data["before"] or not isinstance(entry, dict):
        raise ValueError(CHANGED)
    ideas.save_seen(ctx, {**seen, path.name: {**entry, RUN: ctx.clock()}})
    _save_history(ctx, f"Before the revision: {task.title}", [(task.app, path)])
    before = str(task.data["before"])
    if _private(ctx, ideas.parse_proposal(path.name, before, task.app), before, learn.strict_said(ctx)):
        task.privacy = "strict"
    return _reading(ctx, task)


def _pending(ctx: Context) -> list[tuple[dict[str, Any], ideas.Proposal, str]]:
    """The decisions not yet in learned.md that this run is asked to record, each with its proposal and that one's text.
    Those of a strict app, and of any proposal that is private (`names_private`), are left out: the user's notes on it don't
    go into learned.md, which other runs read. So are all of them while which apps are strict isn't known, and one whose proposal
    is gone: nothing says whose it was, and there is nothing left to read. No run is asked for that one, now or later."""
    by_name = {p.name: p for p in ideas.load_proposals(ctx)}
    private = learn.strict_said(ctx)
    out = []
    for d in ideas.load_decisions(ctx):
        if not isinstance(d, dict) or d.get("learned") or not isinstance(d.get("proposal"), str):
            continue
        found = by_name.get(d["proposal"])
        if found is None:
            continue
        text = files.read_text(ideas.proposal_path(ctx, found.stem, found.app))
        if text is not None and not _private(ctx, found, f"{found.name}\n{d.get('title')}\n{text}", private):
            out.append((d, found, text))
    return out


def _when(value: Any) -> str:
    at = _at(value)
    return "at a time not known" if at is None else time.strftime("%Y-%m-%d %H:%M", time.localtime(at))


def _decisions_block(ctx: Context, task: Task | None = None) -> tuple[str, str]:
    """v1's section asking the run to record the user's recent decisions, and its clause; ("", "") when there are none.
    An app's proposal isn't in the run's folder, so the user's notes on it are quoted here. A strict `task` isn't asked:
    it reads what no line of learned.md may tell, and the decisions wait for the next run that may."""
    if task is not None and task.privacy == "strict":
        return "", ""
    lines = []
    for d, found, text in _pending(ctx):
        name = d["proposal"]
        line = (f"- `{name if found.app else 'proposals/' + name}` ({d.get('title')}): "
                f"{d.get('from') or 'new'} -> {d.get('to')}, {_when(d.get('at'))}")
        if found.app:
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
    for name in _named(ctx, task):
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
    block, clause = _decisions_block(ctx, task)
    path = str(_target(ctx, task)) if task.app else f"proposals/{task.data['file']}"
    note = attachments.prompt_note(attachments.folder(ctx, idea=key), f"{attachments.ATTACH}\\{key}", ATTACH_USE)
    return phases.render_prompt(
        ctx, "propose.md", date=time.strftime("%Y-%m-%d", time.localtime(ctx.clock())), line=line, origin=ORIGIN,
        path=path, decisions=block, learn_clause=clause, project_note=_project_note(ctx, task), attachments=note,
        pictures=pictures.text(), points=wishes.points_text(wishes.load(ctx, key)))


def _revise_prompt(ctx: Context, task: Task) -> str:
    block, clause = _decisions_block(ctx, task)
    stem = str(task.data["file"]).removesuffix(".md")
    note = attachments.prompt_note(attachments.folder(ctx, idea=stem), f"{attachments.ATTACH}\\{stem}", ATTACH_USE)
    return phases.render_prompt(
        ctx, "revise.md", date=time.strftime("%Y-%m-%d", time.localtime(ctx.clock())),
        path=str(_target(ctx, task)) if task.app else f"proposals/{task.data['file']}", decisions=block,
        learn_clause=clause, project_note=_project_note(ctx, task), attachments=note, pictures=pictures.text())


def _writable(ctx: Context, task: Task) -> list[str]:
    """The proposal, and learned.md for the user's decisions. Not for a strict task: it reads a strict app's things, and
    every later run is told what learned.md says."""
    return [str(_target(ctx, task))] + ([str(ideas.learned_path(ctx))] if task.privacy != "strict" else [])


def _wrap_up_writable(ctx: Context, task: Task) -> list[str]:
    return [str(_target(ctx, task))]


def _mark_learned(ctx: Context) -> None:
    """A decision is learned once learned.md names its proposal's file."""
    learned = files.read_text(ideas.learned_path(ctx)) or ""
    ideas.mark_learned(ctx, [
        d["proposal"] for d, _found, _text in _pending(ctx)
        if re.search(rf"(?<![A-Za-z0-9_-]){re.escape(d['proposal'])}(?![A-Za-z0-9_-])", learned, re.IGNORECASE)])


def _settle(ctx: Context, task: Task, result: RunResult) -> Settled:
    """The job is done when the file is there with status PROPOSED (its name was free when the task was made). A file
    that is there is made a waiting proposal of the task's line either way, since a run never decides: status PROPOSED, the
    task's `Inbox line`, noted as seen. Only an answer the user gave on the page while the run was ending stays. When the
    run had written another status, the job isn't done and the upkeep links the file. Otherwise the attachments, the link,
    what was learned and the history follow; a broken inbox.json is left alone, and the upkeep links later."""
    return _under_the_journal(ctx, task, "Propose", _put_in_place)


def _under_the_journal(ctx: Context, task: Task, what: str,
                       settle: Callable[[Context, Task, Path], tuple[Settled, str]]) -> Settled:
    """`settle`'s part under the journal's lock, then the history of what it wrote (its title; "" when nothing)."""
    path = _target(ctx, task)
    try:
        with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
            done, title = settle(ctx, task, path)
    except files.Locked:
        return Settled(False, BUSY)
    if title:
        _save_history(ctx, f"{what}: {title}", [(task.app, path)])
    return done


def _put_in_place(ctx: Context, task: Task, path: Path) -> tuple[Settled, str]:
    text = files.read_text(path)
    if text is None:
        return Settled(False, NO_FILE), ""
    found = ideas.parse_proposal(path.name, text, task.app)
    line = str(task.data["line"])
    waits = found.status == "PROPOSED" or _by_a_button(ctx, found, 0.0)         # as in `_link_them`

    def waiting(text: str) -> str:
        if not waits:
            text = ideas.set_field(text, "Status", "PROPOSED")
        if found.inbox_line != _line_of(line):              # step 36 finds the idea by it
            text = ideas.set_field(text, "Inbox line", f'"{line}"')
        return text

    rewrite(ctx, path, waiting)
    see_waiting(ctx, path.name)
    if not waits:
        ctx.log.warning("the proposal %s was written with status %s; set to PROPOSED", path.name, found.status)
        return Settled(False, f"the proposal's status is {found.status}, not PROPOSED"), found.title
    if ideas.links_problem(ctx) is None:
        _move_attachments(ctx, line, found.stem)
        ideas.link(ctx, line, proposal=path.name, app=task.app)
    _mark_learned(ctx)
    return Settled(True, kept=(str(path),)), found.title


def _notes(text: str) -> list[str]:
    """The lines under "Your notes"."""
    bounds = ideas.section_bounds(text, "Your notes")
    if bounds is None:
        return []
    return [line.rstrip() for line in text[bounds[0]:bounds[1]].split("\n")[1:] if line.strip()]


def _keep_notes(text: str, notes: Sequence[str]) -> str:
    """`text` with each of `notes` that is gone from "Your notes" put back at the end of the section."""
    have = Counter(_notes(text))
    gone = []
    for line in notes:
        if have[line]:
            have[line] -= 1
        else:
            gone.append(line)
    return ideas.append_to_section(text, "Your notes", "\n".join(gone)) if gone else text


def _revise_settle(ctx: Context, task: Task, result: RunResult) -> Settled:
    """The job is done when the run changed the file and left it PROPOSED. The user's notes and the `Inbox line` are put
    back, and since a run never decides, any status but REVISE and PROPOSED becomes PROPOSED, unless the user answered on
    the page while the run was ending. Still REVISE: not done."""
    return _under_the_journal(ctx, task, "Revise", _put_back_in_place)


def _put_back_in_place(ctx: Context, task: Task, path: Path) -> tuple[Settled, str]:
    text = files.read_text(path)
    if text is None or text == task.data["before"]:
        return Settled(False, NO_FILE), ""
    found = ideas.parse_proposal(path.name, text, task.app)
    line = str(task.data["line"])
    entry = ideas.load_seen(ctx).get(path.name)
    waits = found.status == "PROPOSED" or (found.status != "REVISE" and isinstance(entry, dict)
                                           and _by_a_button(ctx, found, _last_run(entry)))

    def kept(text: str) -> str:
        text = _keep_notes(text, task.data["notes"])
        if line and ideas.parse_proposal(path.name, text).inbox_line != line:
            text = ideas.set_field(text, "Inbox line", f'"{line}"')
        if not waits and found.status != "REVISE":
            text = ideas.set_field(text, "Status", "PROPOSED")
        return text

    rewrite(ctx, path, kept)
    if found.status != "REVISE":
        see_waiting(ctx, path.name)
    _mark_learned(ctx)
    if not waits:
        return Settled(False, f"the proposal's status is {found.status}, not PROPOSED"), found.title
    return Settled(True, kept=(str(path),)), found.title


PROPOSE = phases.Phase(
    name="propose", flow="proposal", job=None, role="proposal", cost_key="propose", setup=_setup, prompt=_prompt,
    writable=_writable, wrap_up_writable=_wrap_up_writable, settle=_settle,
    tries_key=lambda task: runs.tries_key("propose", line=str(task.data["line"])))
phases.REGISTRY.register(PROPOSE)

REVISE = phases.Phase(
    name="revise", flow="proposal", job=None, role="proposal", cost_key="revise", setup=_revise_setup,
    prompt=_revise_prompt, writable=_writable, wrap_up_writable=_wrap_up_writable, settle=_revise_settle,
    tries_key=lambda task: runs.tries_key("revise", proposal=f"{task.target}.md"))
phases.REGISTRY.register(REVISE)


def _revisions(ctx: Context, cfg: Config, proposals: Sequence[ideas.Proposal]) -> list[Task]:
    """Each proposal the user sent back, with tries left (Q045: before any new one)."""
    tasks = []
    private = learn.strict_said(ctx)
    for p in proposals:
        if p.status != "REVISE" or p.kind == ideas.SETUP_KIND or not STEM.fullmatch(p.stem) \
                or runs.exhausted(ctx, runs.tries_key("revise", proposal=p.name), cfg["runs"]["max_attempts"]):
            continue
        before = files.read_text(ideas.proposal_path(ctx, p.stem, p.app))
        if before is None or _cut_short(ctx, p):            # a mark names it: the next pass takes that away first
            continue
        strict = _private(ctx, p, before, private)
        tasks.append(Task("revise", p.title, float(cfg["costs"]["revise"]), band=queue.BANDS["revise"],
                          target=p.stem, app=p.app, phase=REVISE.name, privacy="strict" if strict else "normal",
                          data={"file": p.name, "line": p.inbox_line, "before": before,
                                "notes": _notes(before.replace("\r\n", "\n"))}))
    return tasks


def _after_noting(ctx: Context) -> None:
    """The half-done approvals a pass finishes before anything else: the user's decisions are noted first, or one made
    by hand since the last pass would be taken for a run's word."""
    link_found(ctx)
    note_decisions(ctx)
    finish(ctx)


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
    upkeep: Sequence[Callable[[Context], object]] = (link_found, note_decisions, finish)       # in this order
    finish_approvals: Callable[[Context], None] = _after_noting

    def things(self, ctx: Context) -> Iterable[Thing]:
        if problem := ideas.links_problem(ctx):
            yield _Written("inbox-links", "Ideas", name="alert", text=problem, private=False)
        seen = ideas.load_seen(ctx)
        private = learn.strict_said(ctx)
        whole = {_line_of(line): line for line in reversed(ideas.load_inbox(ctx))}
        for p in ideas.load_proposals(ctx):
            if p.kind == ideas.SETUP_KIND:                  # an audit setup is the audits' (step 49 on)
                continue
            entry = seen.get(p.name)
            since = _at(entry.get("since")) if isinstance(entry, dict) else None
            yield _Written(f"{p.app}/{p.stem}" if p.app else p.stem, p.title, p.app,
                           idea=ideas.idea_key(whole.get(p.inbox_line, p.inbox_line)) if p.inbox_line else p.stem,
                           name=_stage_name(p),
                           since=since or 0.0,
                           private=private(f"{p.title}\n{p.inbox_line}"))

    def stage(self, ctx: Context, thing: Thing) -> Stage:
        if not isinstance(thing, _Written):
            raise ValueError(f"not a proposal: {thing.key}")
        values = {"text": thing.text} if thing.name == "alert" else {}
        return registry.make(self, thing, thing.name, since=thing.since, **values)

    def tasks(self, ctx: Context, cfg: Config, now: float) -> list[Task]:
        """Every revision asked for, and at most one new proposal a pass: the next idea (I009). A name the user has ever
        decided on isn't used again: the old decision would speak for the new one. Nor is one Windows keeps for a device
        (`con`), which no file can have."""
        proposals = ideas.load_proposals(ctx)
        revisions = _revisions(ctx, cfg, proposals)
        if ideas.links_problem(ctx):
            return revisions
        line = next_idea(ctx, cfg, proposals)
        if line is None:
            return revisions
        decided = {str(d.get("proposal")) for d in ideas.load_decisions(ctx) if isinstance(d, dict)}
        devices = {f"{name}.md" for name in attachments.DEVICES}
        stem = ideas.unique_slug(ideas.slugify(line), ideas.taken_stems(ctx) | decided | devices)
        app = app_of(ctx, line)
        strict = names_private(ctx, line, app=app)
        return [*revisions, Task("propose", line, float(cfg["costs"]["propose"]), band=queue.BANDS["propose"],
                     target=ideas.idea_key(line), app=app, phase=PROPOSE.name,
                     privacy="strict" if strict else "normal", data={"line": line, "file": f"{stem}.md"})]


FLOW = Proposals()
