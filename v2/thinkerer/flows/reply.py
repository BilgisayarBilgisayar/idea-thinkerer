"""Replies (SPEC 5.6; G4 brief, steps 32 and 33): the message the user writes (`send`), the reply run (`run`), what it
wrote (`parse`, `settle`), Do it now (`do_now`) and the flow "reply", whose one stage is a question Claude asked back. v1
has no replies.

A reply reads and writes one file, `reply.md`, in a temporary folder; `flows.rules.reply_reads` says what else it may
read. `engine.lanes` holds the guard, the lane and the gates. The message is saved before anything runs, and a message is
answered at most once: a reply that fails says so in the conversation, and the work goes on in the next idle session. A
reply whose process died before it was settled is tried once more (`_left_by_a_death`). A message may ask for another way
of answering (`WAYS`: playing an idea's app in words, G5 step 110), with its own spec, reading and settling.
"""
from __future__ import annotations

import contextlib
import copy
import os
import re
import secrets
import shutil
import stat
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import Config
from ..engine import api, lanes, phases, queue, quota, trigger, usage
from ..engine.decide import TASK_KINDS, Task
from ..engine.phases import RunResult, RunSpec
from ..engine.usage import Reading
from ..store import apps, files, ideas, journal, runs, state, timeline
from ..store import work as work_store
from ..store.files import Locked
from . import needs, registry, rules
from .registry import Stage, StageKind, Thing

if TYPE_CHECKING:
    from ..context import Context

ASK = "Claude asks about your message on {title}: {question}"
APP_STAGE = StageKind("user", ASK, "/app/{app}?tab=conversation#m{seq}")
IDEA_STAGE = StageKind("user", ASK, "/idea/{idea}#m{seq}")
FAILED = "I couldn't answer just now. Your message is saved, and the next idle session works on it."
REPLY_FILE = "reply.md"
OUTCOMES = ("confirm", "question", "answer")
MAX_BYTES = 100 * 1024              # a reply.md over this isn't read
MAX_REPLY = 20_000                  # characters
MAX_RULE = 300
HISTORY, HISTORY_CHARS = 20, 1500   # timeline entries the prompt gets, each cut to this
PROPOSAL_CHARS = 20_000
GRACE_MINUTES = 5
RECORD_WIDTH = 500                  # characters of a run's reply and stderr a record keeps
TOOLS = ("Read", "Glob", "Grep", "Write")
WRAP_UP = "Quota wrap-up: stop reading, write reply.md now as well as you can, then stop."
PAUSED = "Idle runs are paused. Resume first."
ANSWERING = "Claude is still answering your message; try again after that."
ASKING = "Claude waits for your answer in the conversation."
NOTHING = "Nothing is queued for this."
GOING = "Another run is going now; this one comes in the next idle session."
NOT_STARTED = "It couldn't be started; it comes in the next idle session."
NOT_YET = "It can't start now: {why}. It stays queued."
OFFLINE = "there is no internet connection"
NO_ROOM = "it takes about {cost:g}% of a 5-hour window, and less than that is left before runs stop"
DOING = "Doing it now, as you asked."
LABELS = re.compile(r"(what i understood|answer|what will happen|outcome|do it now|rule)[ \t]*:(.*)", re.IGNORECASE)


@dataclass(frozen=True)
class Reply:
    understood: str
    answer: str | None
    will: str | None
    outcome: str                  # "confirm", "question" or "answer"
    do_now: bool
    rule: str | None


class BadReply(ValueError):
    """A reply.md that can't be used."""


def parse(text: str) -> Reply:
    """The six labelled fields of a reply.md; BadReply when the understanding or the outcome is missing, a label comes
    twice, an `answer` has no answer, or the text is too long."""
    if len(text) > MAX_REPLY:
        raise BadReply("the reply is too long")
    fields: dict[str, list[str]] = {}
    current = None
    for line in text.removeprefix("\ufeff").replace("\r\n", "\n").split("\n"):
        found = LABELS.match(line)
        if found:
            current = found[1].casefold()
            if current in fields:
                raise BadReply(f"the label {found[1]} comes twice")
            fields[current] = [found[2]]
        elif current is not None:
            fields[current].append(line)
    values = {name: "\n".join(lines).strip() for name, lines in fields.items()}

    def given(name: str) -> str | None:
        value = values.get(name, "")
        return None if value.casefold().rstrip(".") in ("", "none", "nothing") else value

    understood, answer, rule = given("what i understood"), given("answer"), given("rule")
    outcome = values.get("outcome", "").casefold().rstrip(".")
    if understood is None:
        raise BadReply("no What I understood")
    if outcome not in OUTCOMES:
        raise BadReply("no Outcome of confirm, question or answer")
    if outcome == "answer" and answer is None:
        raise BadReply("an answer without its text")
    do_now = outcome == "confirm" and values.get("do it now", "").casefold().rstrip(".") == "yes"
    return Reply(understood, answer, given("what will happen"), outcome, do_now,
                 rule.split("\n")[0].strip()[:MAX_RULE] if rule else None)


# ---- the conversation ----------------------------------------------------------------------------------

def _talk(ctx: Context, owner: lanes.Owner) -> list[dict[str, Any]]:
    return timeline.read(ctx, app=owner.app, idea=owner.idea)


def _append(ctx: Context, owner: lanes.Owner, entry: dict[str, Any], at: float | None = None) -> int:
    return timeline.append(ctx, entry, app=owner.app, idea=owner.idea, at=at)


def _gave_up(entry: Mapping[str, Any]) -> bool:
    """Whether it is the note of a reply that failed (one written before the mark was there has the same text)."""
    return entry.get("who") == "app" and (entry.get("failed_reply") is True or entry.get("text") == FAILED)


def unanswered(talk: Sequence[Mapping[str, Any]]) -> list[int]:
    """The user's messages that still have their reply to come: those after the newest message the last reply answered or
    failed on (a message sent while a reply was being written comes before that reply in the file) with no entry of Claude
    or Gemini naming them."""
    answered: set[int] = set()
    last = 0
    for entry in talk:
        to = entry.get("in_reply_to")
        if entry.get("who") in ("claude", "gemini") and isinstance(to, int):
            answered.add(to)
        if entry.get("kind") == "reply":
            last = max(last, to if isinstance(to, int) else int(entry["seq"]))
        elif _gave_up(entry) and isinstance(to, int):
            last = max(last, to)
    return [int(e["seq"]) for e in talk
            if e.get("who") == "you" and e.get("kind") == "message" and e["seq"] > last and e["seq"] not in answered]


@dataclass(frozen=True)
class Way:
    """Another kind of answer to a message sent with its name (`send(..., way=)`): the run's spec (as `spec`), what reads
    its reply.md (BadReply), what settles that (the reply's seq) and whether the owner can be answered so now."""
    spec: Callable[..., RunSpec]
    read: Callable[[str], Any]
    settle: Callable[..., int]
    applies: Callable[[Context, lanes.Owner], bool] = lambda ctx, owner: True


WAYS: dict[str, Way] = {}                # "play" is put in by `wishes`


def _way(ctx: Context, owner: lanes.Owner, asked: Sequence[int]) -> Way | None:
    """The way every message to be answered has; None, an ordinary reply, when they differ: a wish is never lost."""
    names = {str(e.get("way") or "") for e in _talk(ctx, owner) if e["seq"] in asked}
    name = names.pop() if len(names) == 1 else ""
    if not name:
        return None
    from . import wishes  # noqa: F401 -- it imports this module, and puts its way in
    way = WAYS.get(name)
    return way if way is not None and way.applies(ctx, owner) else None


def send(ctx: Context, owner: lanes.Owner, text: str, *, wish: Callable[[journal.Action], None] | None = None,
         paths: Sequence[str] = (), task: dict[str, str] | None = None, files: Sequence[str] = (),
         kind: str = "message", spawn: Callable[[list[str]], None] | None = None, way: str | None = None) -> int:
    """E09: the web action's one way in. In one journal action: the message in the timeline, the guard, then `wish`,
    which records it where its flow expects it (the files it may change are `paths`; `task` is what it queues). Then a
    reply is started. The message's `seq`. ValueError, with nothing written, for an empty or too long text or a task of
    no kind; anything that fails takes the message and the guard out again."""
    body = text.strip()
    if not body:
        raise ValueError("the message is empty")
    if len(body) > ideas.MAX_TEXT:
        raise ValueError(f"the message is longer than {ideas.MAX_TEXT} characters")
    if task is not None and not (task.get("kind") in TASK_KINDS and isinstance(task.get("target"), str)
                                 and task["target"]):
        raise ValueError(f"not a task: {task!r}")          # a made-up kind would switch the guard off without a sign
    entry: dict[str, Any] = {"who": "you", "kind": "message", "text": body}
    if files:
        entry["files"] = list(files)
    if way:
        entry["way"] = way
    seq: int | None = None
    before: dict[str, Any] | None = None
    try:
        with journal.action(ctx, kind, body[:60], list(paths), app=owner.app, idea=owner.idea, task=task) as act:
            seq = _append(ctx, owner, entry)
            act.appended(seq, app=owner.app, idea=owner.idea)
            before = lanes.mark(ctx, owner, seq, ctx.clock(), task=task)
            if wish is not None:
                wish(act)
    except BaseException:
        if seq is not None:
            try:
                timeline.remove(ctx, {seq}, app=owner.app, idea=owner.idea)
                lanes.put_back(ctx, owner, seq, before)
            except (OSError, ValueError, Locked) as err:           # not files.Locked: send's `files` hides the module
                ctx.log.warning("a message that failed to be sent was left (%s: %s)", type(err).__name__, err)
        raise
    try:
        api.start_reply(ctx, owner.name, spawn=spawn)
    except Exception:
        ctx.log.exception("the reply couldn't be started; a later pass starts it")
        lanes.release(ctx, owner, seq, waits="start", now=ctx.clock())
    return seq


# ---- the run's spec ------------------------------------------------------------------------------------

def _idea_line(ctx: Context, key: str) -> tuple[str | None, ideas.Proposal | None]:
    """(the idea's line, its proposal), each None when there is none."""
    line = next((x for x in ideas.load_inbox(ctx) if ideas.idea_key(x) == key), None)
    bare = line.strip('"') if line is not None else ""      # as the proposal's field gives a line in quotes back
    proposal = next((p for p in ideas.load_proposals(ctx)
                     if p.inbox_line and (ideas.idea_key(p.inbox_line) == key or p.inbox_line == bare)), None)
    return line or (proposal.inbox_line if proposal is not None else None), proposal


def _title(ctx: Context, owner: lanes.Owner) -> str:
    if owner.app is not None:
        app = apps.load_app(ctx, owner.app)
        return app.title if app is not None else owner.app
    line, proposal = _idea_line(ctx, owner.name)
    return (proposal.title if proposal is not None and proposal.title else line or owner.name)[:80]


def _about(ctx: Context, owner: lanes.Owner) -> tuple[str, str]:
    """(whose conversation it is, what an idea's prompt gets instead of folders: its line and its proposal)."""
    if owner.app is not None:
        return f"the user's app \"{_title(ctx, owner)}\" (`{owner.app}`)", ""
    line, proposal = _idea_line(ctx, owner.name)
    about = f"## The idea\n\nAs the user wrote it: {line or 'not found in the inbox'}"
    if proposal is not None:
        path = ideas.proposal_path(ctx, proposal.stem, proposal.app)
        about += f"\n\nIts proposal:\n\n{(files.read_text(path) or '')[:PROPOSAL_CHARS]}"
    return "an idea of the user's", about


def _quoted(entry: Mapping[str, Any]) -> str:
    text = "\n".join("> " + line for line in str(entry.get("text", "")).splitlines())
    names = entry.get("files")
    attached = f"\nAttached: {', '.join(str(n) for n in names)}" if isinstance(names, list) and names else ""
    return f"Message {entry['seq']}:\n{text}{attached}"


def _history(entry: Mapping[str, Any]) -> str:
    text = str(entry.get("text", ""))[:HISTORY_CHARS].replace("\n", "\n  ")
    return f"- [{entry['seq']}] {entry.get('who')}, {entry.get('kind')}: {text}"


def _standing(ctx: Context, owner: lanes.Owner) -> str:
    """What waits for the user on this app or idea, and its work's state, one line each."""
    # the flow "needs" looks at the PC itself (Ubuntu, claude.exe, the hook): none of that is one app's
    quiet = [replace(needs.FLOW, ubuntu=lambda c: {}, find_claude=lambda: Path(), heartbeat=lambda c: None)
             if flow is needs.FLOW else flow for flow in registry.flows()]
    lines = ["- waits for the user: " + " ".join((n.stage.ask or "").split()) for n in needs.waiting(ctx, quiet)
             if (owner.app is not None and (n.stage.app or "").casefold() == owner.app.casefold())
             or (owner.idea is not None and owner.idea in re.split("[:/]", n.key))]
    if owner.app is not None:
        for item in work_store.all_work(ctx):
            if (item.app or "").casefold() != owner.app.casefold():
                continue
            progress = item.progress
            if progress is None:
                lines.append(f"- work {item.id}: not planned yet")
            else:
                done = sum(step.done for step in progress.steps)
                lines.append(f"- work {item.id}: {progress.state}, {done} of {len(progress.steps)} steps done")
    else:
        _line, proposal = _idea_line(ctx, owner.name)
        if proposal is not None:
            lines.append(f"- its proposal {proposal.name}: {proposal.status}")
    return "\n".join(lines) or "Nothing is under way."


def _folders(ctx: Context, owner: lanes.Owner, given: Sequence[Path]) -> str:
    if not given:
        return "No folder: answer from what is above."
    records = ctx.projects_dir / (owner.app or "")
    return "\n".join(f"- `{folder}`: " + ("the app's records (plans, step reports, maps, the conversation)"
                                          if folder == records else "the app's code") for folder in given)


def spec(ctx: Context, owner: lanes.Owner, seqs: Sequence[int], cfg: Config, folder: Path) -> RunSpec:
    """The reply's run (SPEC 5.6): no shell, no network, read only, and one file it may write in `folder`.
    rules.RulesUnreadable when what it may not read can't all be known."""
    problem = apps.projects_problem(ctx)
    if problem:
        raise rules.RulesUnreadable(problem)
    add_dirs, deny = rules.reply_reads(ctx, owner.app) if owner.app is not None else ([], [])
    talk = _talk(ctx, owner)
    whose, about = _about(ctx, owner)
    target = folder / REPLY_FILE
    prompt = phases.render_prompt(
        ctx, "reply.md", date=time.strftime("%Y-%m-%d %H:%M", time.localtime(ctx.clock())), whose=whose, about=about,
        messages="\n\n".join(_quoted(e) for e in talk if e["seq"] in seqs),
        history="\n".join(_history(e) for e in [e for e in talk if e["seq"] not in seqs][-HISTORY:])
        or "Nothing before this.",
        standing=_standing(ctx, owner), folders=_folders(ctx, owner, add_dirs), reply_file=str(target))
    return lane_spec(ctx, owner, cfg, folder, prompt, tools=TOOLS, add_dirs=add_dirs, deny=deny)


def lane_spec(ctx: Context, owner: lanes.Owner, cfg: Config, folder: Path, prompt: str, *, tools: Sequence[str],
             add_dirs: Sequence[Path] = (), deny: Sequence[str] = ()) -> RunSpec:
    """A run of the reply lane, whichever way it answers: one file it may write, `reply.md` in `folder`."""
    target = folder / REPLY_FILE
    meta = {"title": f"answer your message on {owner.name}", "app": owner.app, "idea": owner.idea, "target": owner.name,
            "work": None, "phase": "reply", "cost_key": "reply", "player": "claude"}
    return RunSpec(kind="reply", prompt=prompt, cwd=folder, tools=list(tools), model=phases.model_for(cfg, "reply", 0),
                   effort=phases.effort_for(cfg, "reply"), writable=[str(target)], wrap_up_writable=[str(target)],
                   wrap_up_message=WRAP_UP, deny=list(deny), add_dirs=list(add_dirs), meta=meta, lane="reply")


# ---- what a reply does ---------------------------------------------------------------------------------

def settle(ctx: Context, owner: lanes.Owner, seqs: Sequence[int], reply: Reply, *, run_id: str, when: str,
           now: float) -> int:
    """Put the reply in the timeline (its `seq`) and, for a plain question (E65), take out again what the messages
    queued, newest first: what the journal refuses stays."""
    acts = [journal.action_of(ctx, seq, app=owner.app, idea=owner.idea) for seq in seqs]
    entry: dict[str, Any] = {
        "who": "claude", "kind": "reply", "in_reply_to": max(seqs), "answers": list(seqs), "outcome": reply.outcome,
        "understood": reply.understood, "run": run_id,
        "text": "\n\n".join(x for x in (reply.answer, reply.will) if x) or reply.understood}
    for name, value in (("answer", reply.answer), ("will", reply.will), ("rule", reply.rule)):
        if value is not None:
            entry[name] = value
    if reply.outcome == "confirm" and any(act is not None and act.task for act in acts):
        entry["when"] = when
    seq = _append(ctx, owner, entry, now)
    if reply.outcome == "answer":
        _take_out(ctx, owner, seqs)
    return seq


def _take_out(ctx: Context, owner: lanes.Owner, seqs: Iterable[int]) -> None:
    """Take out again what plain questions queued, newest first (E65). A second time finds nothing left to do."""
    for message in sorted(seqs, reverse=True):
        try:
            act = journal.action_of(ctx, message, app=owner.app, idea=owner.idea)
            if act is not None:
                journal.take_out(ctx, act.id)
        except (OSError, ValueError, files.Locked) as err:
            ctx.log.warning("what a question queued was left (%s: %s)", type(err).__name__, err)


class NotNow(Exception):
    """Why Do it now can't start it, as the page says it."""


def _queued_by(ctx: Context, owner: lanes.Owner) -> list[Mapping[str, Any]]:
    """The task of the newest journal action of this owner that has one ([] when none has)."""
    for act in journal.actions(ctx):
        mine = (act.app is not None and act.app.casefold() == owner.app.casefold() if owner.app is not None
                else act.idea == owner.idea)
        if mine and act.task:
            return [act.task]
    return []


def do_now(ctx: Context, owner: lanes.Owner, hooks: trigger.Hooks, world: trigger.World, *, now: float,
           spawn: Callable[[list[str]], None] | None = None,
           only: Sequence[Mapping[str, Any]] | None = None) -> Task:
    """E10: start the owner's queued work at once, and say so in the conversation: what a pass would run and nothing else
    (E29). NotNow with the page's sentence when it can't, or when the forced pass would skip it at once (`api.forced`); a
    pass that has to look at the usage first is started.

    The button gives no `only`: it takes what the newest message queued, else the first task of the owner's name. A reply
    gives the tasks its messages queued, newest first, and nothing but those is started (the user's answer of
    2026-12-25: "it can only be that task")."""
    if trigger.is_paused(ctx):
        raise NotNow(PAUSED)
    held = lanes.busy(ctx, now).get(owner.key)
    if held is not None:
        raise NotNow(ASKING if held == "asks" else ANSWERING)
    tasks = api.queue(ctx, hooks, world, now=now).tasks
    wanted = _queued_by(ctx, owner) if only is None else only
    found = next((t for w in wanted for t in tasks
                  if t.kind == w.get("kind") and w.get("target") in queue.task_targets(t)), None)
    if found is None and only is None:                  # it ran and left a request behind, say
        found = next((t for t in tasks if owner.name in queue.task_targets(t)), None)
    if found is None:
        raise NotNow(NOTHING)
    if state.lock_holder(ctx) is not None:
        raise NotNow(GOING)
    if not world.online():
        raise NotNow(NOT_YET.format(why=OFFLINE))
    first = api.forced(ctx, found, hooks, world, now=now)
    if first.action == "skip":
        why = first.reasons[0]                          # decide's own words; only what it says of the headroom isn't plain
        raise NotNow(NOT_YET.format(why=NO_ROOM.format(cost=found.cost) if why.startswith("headroom") else why))
    try:
        api.start_task(ctx, found.kind, found.target, spawn=spawn)
    except (OSError, ValueError) as err:                # ValueError: a target no command line can name
        ctx.log.warning("Do it now couldn't start (%s: %s)", type(err).__name__, err)
        raise NotNow(NOT_STARTED) from err
    try:
        _append(ctx, owner, {"who": "app", "kind": "note", "text": DOING}, now)
    except (OSError, ValueError, Locked) as err:        # it has started: a lost note must not say it hasn't
        ctx.log.warning("Do it now started, but its note couldn't be written (%s)", type(err).__name__)
    return found


def _note(ctx: Context, owner: lanes.Owner, seq: int, text: str, **marks: bool) -> None:
    """The app's note under a message, once, and only while the message is there."""
    talk = _talk(ctx, owner)
    about = [e for e in talk if e.get("in_reply_to") == seq]
    if not any(e["seq"] == seq for e in talk) or (about and about[-1].get("text") == text):
        return
    _append(ctx, owner, {"who": "app", "kind": "note", "text": text, "in_reply_to": seq, **marks})


def _hold(ctx: Context, owner: lanes.Owner, seq: int, hold: lanes.Hold) -> None:
    now = ctx.clock()
    lanes.release(ctx, owner, seq, waits=hold.gate, now=now)
    _note(ctx, owner, seq, lanes.note(hold, now))


def _fail(ctx: Context, owner: lanes.Owner, seq: int) -> None:
    """One try for a message: the conversation says so (first, so a crash in between leaves no message without a word),
    and the guard lets go."""
    _note(ctx, owner, seq, FAILED, failed_reply=True)
    lanes.release(ctx, owner, seq, now=ctx.clock())


def _left_by_a_death(ctx: Context, owner: lanes.Owner, seq: int) -> bool:
    """What replies on this conversation left whose process died (a power cut, a crash, Order 66): True when the message
    has nothing more to come. A reply that is in the conversation already is finished, never written twice: what a
    question queued is taken out, and what it asked back waits for the user. A message that `lanes.TRIES` processes died
    on is told so and never tried again; the newer ones still get their reply."""
    entry = lanes.entries(ctx).get(owner.key)
    if entry is None or entry["seq"] != seq or not entry["lost"]:
        return False
    for taken in dict.fromkeys(entry["lost"]):
        got = lanes.reply_to(ctx, owner, taken)
        if got is None:
            continue
        answers = got.get("answers")
        if got.get("outcome") == "answer" and isinstance(answers, list):
            _take_out(ctx, owner, [n for n in answers if isinstance(n, int)])
        if taken == seq:
            lanes.release(ctx, owner, seq, asks=lanes.asks_back(got), now=ctx.clock())
            return True
    left = unanswered(_talk(ctx, owner))
    if seq not in left:                                 # it was told so already, or the work answered it
        lanes.release(ctx, owner, seq, now=ctx.clock())
        return True
    # a process that took a message was to answer every one before it too
    tired = [n for n in left if sum(taken >= n for taken in entry["lost"]) >= lanes.TRIES]
    if seq in tired:
        _fail(ctx, owner, seq)
        return True
    if tired:
        _note(ctx, owner, max(tired), FAILED, failed_reply=True)
    return False


def _own_window(ctx: Context, reading: Reading | None, now: float) -> bool:
    own = state.meta(ctx).get("own_windows")
    return quota.is_own_window(reading, own if isinstance(own, list) else [], now)


def _gates(ctx: Context, cfg: Config, world: trigger.World, now: float) -> tuple[lanes.Gate, Reading | None]:
    """`lanes.gate` on what is known now, with one look at the usage when it asks for it."""
    reading = usage.load(ctx.state)
    paused, heartbeat = trigger.is_paused(ctx), world.last_activity(ctx)
    may = state.may_start_windows(ctx.settings)

    def judge(probed: bool) -> lanes.Gate:
        return lanes.gate(now, reading, runs.load(ctx), cfg, paused=paused, own_window=_own_window(ctx, reading, now),
                          may_start_window=may, heartbeat=heartbeat, probed=probed)

    got = judge(False)
    if not got.probe:
        return got, reading
    new, problem = world.probe(ctx)
    if new is None:
        ctx.log.warning("the usage probe of a reply failed: %s", problem)
    else:
        reading = usage.merge(reading, new)
        try:
            reading = usage.save(ctx.state, reading)
        except files.Locked:
            ctx.log.warning("usage.json is locked; this reply keeps the reading in memory")
        if got.starts_window and reading.five_hour is not None:
            state.remember_own_window(ctx, reading.five_hour.resets_at, now)
    return judge(True), reading


def _run_config(cfg: Config, own: bool) -> Config:
    """The reply's copy of the config: the own window's cap, and a run that ends before its lane's lock is stale."""
    out = copy.deepcopy(quota.run_config(cfg, own))
    out["runs"]["max_run_minutes"] = min(out["runs"]["max_run_minutes"], lanes.REPLY_MINUTES)
    out["runs"]["wrap_up_grace_minutes"] = min(out["runs"]["wrap_up_grace_minutes"], GRACE_MINUTES)
    return out


def _read_reply(folder: Path) -> str:
    path = folder / REPLY_FILE
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES:
            raise BadReply("there is no reply.md to read, or it is too big")
        return path.read_bytes().decode("utf-8-sig")
    except (OSError, UnicodeDecodeError) as err:
        raise BadReply(f"reply.md can't be read ({type(err).__name__})") from err


def _remove(ctx: Context, folder: Path) -> None:
    """The run's temporary folder, with Windows' brief retries; `rmtree` never follows a link."""
    def writable(func: Callable[..., Any], name: str, _exc: BaseException) -> None:
        os.chmod(name, stat.S_IWRITE)
        func(name)

    for _ in range(5):
        try:
            shutil.rmtree(folder, onexc=writable)
            return
        except FileNotFoundError:
            return
        except OSError:
            time.sleep(0.05)
    ctx.log.warning("a reply's temporary folder could not be removed: %s", folder.name)


def _record(owner: lanes.Owner, run_spec: RunSpec, result: RunResult, ok: bool, note: str,
            past_pace: bool) -> runs.RunRecord:
    mark = {"past_pace": True} if past_pace else {}
    return runs.record(
        id=result.run_id, kind="reply", title=run_spec.meta["title"], target=owner.name, app=owner.app, phase="reply",
        cost_key="reply", lane="reply", ok=ok, note=note, stop=result.stop, started=result.started, ended=result.ended,
        usage_before=result.usage_before, usage_after=result.usage_after, cost_usd=result.cost_usd,
        model=run_spec.model, model_id=result.model_id, program=result.program, effort=run_spec.effort,
        player="claude", log=result.log or None,
        sandbox_enabled=result.sandbox_enabled, denials=len(result.denials), ubuntu=result.ubuntu,
        exit_code=result.exit_code, reply=result.reply[:RECORD_WIDTH], stderr=result.stderr[-RECORD_WIDTH:], **mark)


def _run_claude(ctx: Context, owner: lanes.Owner, seq: int, asked: list[int], cfg: Config, reading: Reading | None,
                past_pace: bool, world: trigger.World, hooks: trigger.Hooks) -> list[Mapping[str, Any]]:
    """The run, its record, and what came of it; `release` comes last (SPEC 5.6: the guard stays until it is settled).
    The tasks Do it now may start: those the answered messages queued, newest first, when the reply said yes."""
    folder = files.safe(ctx.state, f"reply/{secrets.token_hex(4)}")
    run_cfg = _run_config(cfg, _own_window(ctx, reading, ctx.clock()))
    got: Any = None
    why = ""
    way = _way(ctx, owner, asked)
    try:
        folder.mkdir(parents=True)
        run_spec = (spec if way is None else way.spec)(ctx, owner, asked, cfg, folder)
        still = trigger.last_look(ctx, run_spec, hooks)
        if refused := still():
            ctx.log.warning("no reply on %s: %s", owner.key, refused)
            _fail(ctx, owner, seq)                      # before Claude is started
            return []
        try:
            result = world.claude_run(ctx, run_spec, run_cfg, before=reading, watch_user=False, still=still)
        except Exception as err:
            crash = runs.crash_record(kind="reply", title=run_spec.meta["title"], target=owner.name, app=owner.app,
                                      work=None, phase="reply", cost_key="reply", lane="reply", error=err,
                                      trace_path=None, now=ctx.clock())
            if past_pace:
                crash = replace(crash, extra={**crash.extra, "past_pace": True})
            runs.append(ctx, crash)
            raise
        if not result.stop.startswith("finished"):
            why = "the run didn't finish"
        else:
            try:
                got = (parse if way is None else way.read)(_read_reply(folder))
            except BadReply as err:
                why = str(err)
    finally:
        _remove(ctx, folder)
    runs.append(ctx, _record(owner, run_spec, result, got is not None, why, past_pace))
    if result.stop.startswith(runs.UNREACHED):          # nothing was spent: it waits, as when there is no connection
        _hold(ctx, owner, seq, lanes.Hold("offline", ""))
        return []
    if got is None:
        ctx.log.warning("a reply gave no answer: %s (%s)", why, result.stop)
        _fail(ctx, owner, seq)
        return []
    now = ctx.clock()
    there = {e["seq"] for e in _talk(ctx, owner)}
    kept = [s for s in asked if s in there]             # taken back meanwhile: nothing to answer
    asks = None
    queued: list[Mapping[str, Any]] = []
    if kept and way is not None:
        way.settle(ctx, owner, kept, got, run_id=result.run_id, now=now)      # no outcome, When or Do it now
    elif kept:
        latest = usage.load(ctx.state) or reading
        when = api.chance(cfg, latest, now, paused=trigger.is_paused(ctx),
                          run_now=quota.run_now_on(state.run_now(ctx), latest, now))
        settle(ctx, owner, kept, got, run_id=result.run_id, when=when, now=now)
        if got.outcome == "question" and seq in kept:
            asks = got.will or got.understood
        if got.do_now:
            for message in sorted(kept, reverse=True):
                try:
                    act = journal.action_of(ctx, message, app=owner.app, idea=owner.idea)
                except (OSError, ValueError, Locked) as err:
                    ctx.log.warning("what a message queued can't be read (%s)", type(err).__name__)
                    continue
                if act is not None and act.task:
                    queued.append(act.task)
    lanes.release(ctx, owner, seq, asks=asks, now=now)
    return queued


def _in_lane(ctx: Context, owner: lanes.Owner, seq: int, world: trigger.World,
             hooks: trigger.Hooks) -> list[Mapping[str, Any]]:
    now = ctx.clock()
    trigger.recover_lost_runs(ctx, now, lanes=("reply",))
    entry = lanes.entries(ctx).get(owner.key)
    if entry is None or entry["seq"] != seq:            # taken back, or a newer message: its own reply answers
        return []
    asked = unanswered(_talk(ctx, owner))
    if not asked:                                       # the work answered first, or it was taken back
        lanes.release(ctx, owner, seq, now=now)
        return []
    cfg = trigger.load_config(ctx, now)
    got, reading = _gates(ctx, cfg, world, now)
    if got.hold is not None:
        _hold(ctx, owner, seq, got.hold)
        return []
    return _run_claude(ctx, owner, seq, asked, cfg, reading, got.past_pace, world, hooks)


def _answer(ctx: Context, owner: lanes.Owner, seq: int, world: trigger.World, hooks: trigger.Hooks,
            lane_wait: float) -> list[Mapping[str, Any]]:
    if not world.online():
        _hold(ctx, owner, seq, lanes.Hold("offline", ""))
        return []
    with contextlib.ExitStack() as held:
        try:
            held.enter_context(lanes.lane(ctx, wait=lane_wait))
        except files.Locked:
            _hold(ctx, owner, seq, lanes.Hold("busy", ""))
            return []
        return _in_lane(ctx, owner, seq, world, hooks)


def _set_back(ctx: Context, target: str) -> None:
    """A waiting reply whose app or idea isn't found moves to the back, so it never starves the others."""
    for key, entry in lanes.entries(ctx).items():
        owner = lanes.owner_from_key(key)
        now = ctx.clock()
        if owner is not None and owner.name.casefold() == target.casefold() and lanes.waiting(entry, now):
            lanes.release(ctx, owner, entry["seq"], waits=entry["waits"] or "start", now=now)


def _do_it_now(ctx: Context, owner: lanes.Owner, seq: int, queued: list[Mapping[str, Any]], hooks: trigger.Hooks,
               world: trigger.World) -> None:
    """A reply said yes (E10): after the guard and the lane are let go, or the new pass would leave the task."""
    try:
        try:
            do_now(ctx, owner, hooks, world, now=ctx.clock(), only=queued)
        except NotNow as why:
            _note(ctx, owner, seq, str(why))
        except Exception:                               # the message is answered: only the early start is lost
            ctx.log.exception("Do it now after the reply on %s failed", owner.key)
            _note(ctx, owner, seq, NOT_STARTED)
    except Exception:
        ctx.log.exception("the note under the message on %s failed", owner.key)


def run(ctx: Context, target: str, hooks: trigger.Hooks | None = None, world: trigger.World | None = None, *,
        lane_wait: float = lanes.LANE_WAIT) -> int:
    """The reply lane's pass for one app or idea (`pass --only reply --target <name>`): 0. `hooks` gives the checks before
    the run (without any, the registry's: no reply starts without them), the queue a Do it now of the reply looks in, and
    what waits for a notification once the reply is over (a question it asked, say)."""
    world = trigger.World() if world is None else world
    hooks = registry.hooks() if hooks is None else hooks
    owner = lanes.owner_of(ctx, target)
    if owner is None:
        ctx.log.warning("no app or idea %r to reply to", target)
        _set_back(ctx, target)
        return 0
    seq = lanes.take(ctx, owner, os.getpid(), ctx.clock())
    if seq is None:
        ctx.log.info("no message of %s to answer", owner.key)
        return 0
    try:
        queued = [] if _left_by_a_death(ctx, owner, seq) else _answer(ctx, owner, seq, world, hooks, lane_wait)
    except rules.RulesUnreadable as err:
        ctx.log.warning("no reply on %s: %s", owner.key, err)
        _fail(ctx, owner, seq)
    except Exception:
        ctx.log.exception("the reply on %s failed", owner.key)
        _fail(ctx, owner, seq)
    else:
        if queued:
            _do_it_now(ctx, owner, seq, queued, hooks, world)
    trigger.check_notifications(ctx, hooks, world)
    return 0


# ---- the flow "reply" ----------------------------------------------------------------------------------

@dataclass(frozen=True)
class _Asking(Thing):
    """A question Claude asked back: the reply that asks it."""
    seq: int = 0
    since: float = 0.0
    question: str = ""


@dataclass
class Replies:
    name: str = "reply"
    stages: Mapping[str, StageKind] = field(default_factory=lambda: {"reply_asks": APP_STAGE})

    def things(self, ctx: Context) -> Iterable[Thing]:
        from . import learn                 # it imports suggestions, which imports this module
        private = learn.strict_said(ctx)
        for key, entry in lanes.entries(ctx).items():
            owner = lanes.owner_from_key(key)
            if owner is None or entry["asks"] is None:
                continue
            asked = next((e for e in reversed(_talk(ctx, owner))
                          if e.get("kind") == "reply" and e.get("in_reply_to") == entry["seq"]), None)
            at = None if asked is None else asked.get("at")
            title = _title(ctx, owner)
            line = _idea_line(ctx, owner.idea)[0] if owner.idea is not None else None
            yield _Asking(key, title, owner.app, idea=owner.idea,
                          private=private(f"{title}\n{line or ''}\n{entry['asks']}"),
                          seq=entry["seq"] if asked is None else asked["seq"],
                          since=float(at) if isinstance(at, (int, float)) and 0 < at <= runs.LATEST else entry["at"],
                          question=" ".join(entry["asks"].split()))

    def stage(self, ctx: Context, thing: Thing) -> Stage:
        if not isinstance(thing, _Asking):
            raise ValueError(f"not a question: {thing.key}")
        flow = self if thing.app is not None else replace(self, stages={"reply_asks": IDEA_STAGE})
        return registry.make(flow, thing, "reply_asks", since=thing.since, seq=str(thing.seq), question=thing.question)

    def tasks(self, ctx: Context, cfg: Config, now: float) -> list[Task]:
        return []


FLOW = Replies()
