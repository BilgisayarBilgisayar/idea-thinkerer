"""The reply lane (SPEC 5.6; G4 brief, step 32): whose conversation a message is in, the pending-reply guard in
`state\\replies.json`, the lane's own lock, the gates of a reply and the app's sentence when one holds. v1 has no
replies.

An entry of `replies.json` is pending (the main pass leaves what its messages queued), waiting (a gate held it, no
process took it over, or the one that did died: nothing is held back and a later pass starts it), asking (Claude asked
back: the work waits for the user's answer) or gone (it counts for nothing and is dropped at the next write). `lost` names
the message each dead process had taken: a message has `TRIES` of them, and then the conversation says that it wasn't
answered. Reading writes nothing; every write holds `ctx.lock("replies")`.
The gates are pure: they take `now`, the reading, the records and the config.
"""
from __future__ import annotations

import contextlib
import math
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..store import apps, files, runs, timeline
from . import queue, quota, usage
from .decide import WINDOW, Task
from .usage import Reading, Window

if TYPE_CHECKING:
    from ..context import Context

LANE_STALE = 20 * 60              # seconds: reply.lock is taken over after this, or when its process is dead
LANE_WAIT = 10 * 60               # a second reply waits this long for the first
PENDING_STALE = LANE_WAIT + LANE_STALE   # a pending entry with a live PID still expires (guards PID reuse)
GUARD_GRACE = 30                  # a message no process took over within this counts for nothing
REPLY_MINUTES = 10                # a reply run's longest time: with the 5 minutes of grace it ends before LANE_STALE
AHEAD = 60                        # an entry's `at` may be this far after the `now` of a pass that started before it
TRIES = 2                         # a message whose reply process died is tried once more, never twice


@dataclass(frozen=True)
class Owner:                      # whose conversation it is: exactly one of the two
    app: str | None = None
    idea: str | None = None

    def __post_init__(self) -> None:
        if bool(self.app) == bool(self.idea):
            raise ValueError("give exactly one of app and idea")

    @property
    def key(self) -> str:
        return f"app:{self.app}" if self.app else f"idea:{self.idea}"

    @property
    def name(self) -> str:        # the name alone, as --target gives it
        return self.app or self.idea or ""


@dataclass(frozen=True)
class Hold:
    gate: str                     # "paused", "offline", "no_window", "reset", "wrap_up", "count", "ceiling", "pace", ...
    why: str
    until: float | None = None


@dataclass(frozen=True)
class Gate:                       # what the gates say: hold it, look at the usage first, or go
    hold: Hold | None = None
    probe: bool = False
    starts_window: bool = False   # that probe starts a 5-hour window (the switch is on)
    past_pace: bool = False       # E66: it goes on the week's small allowance


# ---- whose ----------------------------------------------------------------------------------------------

def owner_from_key(key: str) -> Owner | None:
    """The owner an entry's key names ("app:<name>" or "idea:<key>"), else None."""
    kind, _, name = key.partition(":")
    if not name or kind not in ("app", "idea"):
        return None
    return Owner(app=name) if kind == "app" else Owner(idea=name)


def owner_of(ctx: Context, target: str) -> Owner | None:
    """The app `target` names (any case, in the app's own spelling), else the idea whose timeline exists, else None."""
    if not target:
        return None
    for app in apps.apps(ctx, sync=False):
        if app.name.casefold() == target.casefold():
            return Owner(app=app.name)
    try:
        found = timeline.path(ctx, idea=target)
    except ValueError:                                  # files.UnsafePath is one
        return None
    return Owner(idea=target) if found.is_file() else None


# ---- state\replies.json ---------------------------------------------------------------------------------

def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _whole(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def _entry(key: str, raw: Any) -> dict[str, Any] | None:
    """One entry as this module keeps it, or None for one with a bad key, `seq`, `at` or `pid`."""
    if owner_from_key(key) is None or not isinstance(raw, dict):
        return None
    seq, at, pid = _whole(raw.get("seq")), _number(raw.get("at")), raw.get("pid")
    if seq is None or at is None or not 0 <= at <= runs.LATEST or (pid is not None and _whole(pid) is None):
        return None
    tasks = raw.get("tasks")
    good = [{"kind": t["kind"], "target": t["target"]} for t in (tasks if isinstance(tasks, list) else [])
            if isinstance(t, dict) and isinstance(t.get("kind"), str) and isinstance(t.get("target"), str)]
    waits, asks, lost = raw.get("waits"), raw.get("asks"), raw.get("lost")
    return {"seq": seq, "at": at, "tasks": good, "pid": pid, "waits": waits if isinstance(waits, str) else None,
            "asks": asks if isinstance(asks, str) else None,
            "lost": [n for n in (lost if isinstance(lost, list) else []) if _whole(n) is not None][-10:]}


def _died(entry: Mapping[str, Any], now: float) -> bool:
    """Whether the process that took the entry is gone (dead, or past its cap: the PID is another's by now)."""
    pid = entry["pid"]
    return pid is not None and not (-AHEAD <= now - entry["at"] < PENDING_STALE and files.pid_alive(pid))


def _state(entry: Mapping[str, Any], now: float) -> str | None:
    """"asking", "waiting", "pending", or None for an entry that is gone."""
    if entry["asks"] is not None:
        return "asking"
    if entry["waits"] is not None:
        return "waiting"
    if entry["pid"] is None:                            # a reply that never started still has its try
        return "pending" if -AHEAD <= now - entry["at"] < GUARD_GRACE else "waiting"
    if not _died(entry, now):
        return "pending"
    # one more start than there are tries: it writes the note that says so. If that dies too, no other is started
    return "waiting" if entry["lost"].count(entry["seq"]) <= TRIES else None


def waiting(entry: Mapping[str, Any], now: float) -> bool:
    """Whether a later pass starts this entry's reply."""
    return _state(entry, now) == "waiting"


def _found(stored: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    return {key: entry for key, raw in stored.items() if (entry := _entry(key, raw)) is not None}


def entries(ctx: Context) -> dict[str, dict[str, Any]]:
    """`state\\replies.json`; {} when it is missing or broken. A bad entry is left out. Nothing is written."""
    return _found(files.read_json(ctx.state / "replies.json", {}))


@contextlib.contextmanager
def _writing(ctx: Context, owner: Owner, now: float) -> Any:
    """The entries, to change the owner's one, under the lock; what is gone among the others is dropped. A file that can't
    be read is set aside first, never overwritten."""
    path = ctx.state / "replies.json"
    with ctx.lock("replies"):
        stored = files.read_json(path, None) if path.exists() else {}
        if not isinstance(stored, dict):
            aside = files.set_aside(path, ctx.clock)
            ctx.log.warning("replies.json could not be read; kept as %s", aside.name)
            stored = {}
        found = _found(stored)
        yield found
        files.write_json(path, {k: v for k, v in found.items() if k == owner.key or _state(v, now) is not None})


def reply_to(ctx: Context, owner: Owner, seq: int) -> dict[str, Any] | None:
    """The reply in the conversation whose newest message is `seq`, if there is one."""
    talk = timeline.read(ctx, app=owner.app, idea=owner.idea)
    return next((e for e in reversed(talk) if e.get("kind") == "reply" and e.get("in_reply_to") == seq), None)


def asks_back(reply: Mapping[str, Any]) -> str | None:
    """The question a reply in the conversation asked back, else None."""
    return str(reply.get("will") or reply.get("understood")) if reply.get("outcome") == "question" else None


def mark(ctx: Context, owner: Owner, seq: int, now: float, *,
         task: Mapping[str, str] | None = None) -> dict[str, Any] | None:
    """A new message: the owner's entry is pending for it. It keeps the tasks of the entry it replaces while that one's
    message still waits for its reply or its answer, since one reply may answer both. Gives the entry it replaced, for
    `put_back`."""
    with _writing(ctx, owner, now) as found:
        before: dict[str, Any] | None = found.get(owner.key)
        tasks: list[dict[str, str]] = []
        lost: list[int] = []
        if before is not None:
            died = _died(before, now)
            lost = [*before["lost"], *([before["seq"]] if died else [])]
            if not died or (lost.count(before["seq"]) < TRIES and reply_to(ctx, owner, before["seq"]) is None):
                tasks = list(before["tasks"])
        if task is not None:
            new = {"kind": task["kind"], "target": task["target"]}
            if new not in tasks:
                tasks.append(new)
        found[owner.key] = {"seq": seq, "at": now, "tasks": tasks, "pid": None, "waits": None, "asks": None, "lost": lost}
    return before


def unmark(ctx: Context, owner: Owner, seq: int) -> None:
    """The message was taken back: its entry goes, while it still names that message."""
    with _writing(ctx, owner, ctx.clock()) as found:
        if owner.key in found and found[owner.key]["seq"] == seq:
            del found[owner.key]


def put_back(ctx: Context, owner: Owner, seq: int, before: Mapping[str, Any] | None) -> None:
    """A message that failed to be sent: the entry is what it was before `mark`, so the message before it stays
    guarded. A reply that was settled in between couldn't let go of its message: that is done here."""
    now = ctx.clock()
    with _writing(ctx, owner, now) as found:
        if owner.key not in found or found[owner.key]["seq"] != seq:
            return
        settled = None if before is None or before["asks"] is not None else reply_to(ctx, owner, before["seq"])
        asks = asks_back(settled) if settled is not None else None
        if before is None or (settled is not None and asks is None):
            del found[owner.key]
        else:
            found[owner.key] = {**before, "pid": None, "waits": None, "asks": asks, "at": now} if asks else dict(before)


def take(ctx: Context, owner: Owner, pid: int, now: float | None = None) -> int | None:
    """Put the process's PID in the owner's entry and give its message's `seq`; None when there is no entry, when it
    asks, or when another live process has it. One that died with the entry is noted in `lost`."""
    stamp = ctx.clock() if now is None else now
    with _writing(ctx, owner, stamp) as found:
        entry = found.get(owner.key)
        if entry is None or entry["asks"] is not None:
            return None
        if entry["pid"] not in (None, pid):
            if not _died(entry, stamp):
                return None
            entry["lost"].append(entry["seq"])
        entry.update(pid=pid, waits=None, at=stamp)
        return int(entry["seq"])


def release(ctx: Context, owner: Owner, seq: int, *, waits: str | None = None, asks: str | None = None,
            now: float) -> None:
    """Let go of the message `seq`, never of a newer one: the entry goes, or stays waiting (`waits`, the gate) or asking
    (`asks`, the question), as of now."""
    with _writing(ctx, owner, now) as found:
        entry = found.get(owner.key)
        if entry is None or entry["seq"] != seq:
            return
        if waits is None and asks is None:
            del found[owner.key]
        else:
            entry.update(pid=None, at=now, waits=waits, asks=asks)


# ---- the guard ------------------------------------------------------------------------------------------

def busy(ctx: Context, now: float) -> dict[str, str]:
    """owner key -> "answering" (a pending message, or a live reply run) or "asks"."""
    out: dict[str, str] = {}
    for key, entry in entries(ctx).items():
        state = _state(entry, now)
        if state in ("pending", "asking"):
            out[key] = "answering" if state == "pending" else "asks"
    current = runs.read_current(ctx, "reply")
    pid = _whole(current.get("pid")) if current is not None else None
    if current is not None and pid is not None and files.pid_alive(pid):
        app, idea = current.get("app"), current.get("idea") or current.get("target")
        if isinstance(app, str) and app:
            out[f"app:{app}"] = "answering"
        elif isinstance(idea, str) and idea:
            out[f"idea:{idea}"] = "answering"
    return out


WHY_LEFT = {"answering": "left for the next pass, a reply is being written",
            "asks": "waits for your answer in the conversation"}


def leave_for_next(ctx: Context, tasks: list[Task], now: float) -> tuple[list[Task], list[str]]:
    """The tasks without those a message still being answered (or asked about) queued, and one line for each left."""
    held = busy(ctx, now)
    if not held:
        return list(tasks), []
    found = entries(ctx)
    kept: list[Task] = []
    lines: list[str] = []
    for task in tasks:
        targets = queue.task_targets(task)
        why = next((how for key, how in held.items() if key in found and any(
            t["kind"] == task.kind and t["target"] in targets for t in found[key]["tasks"])), None)
        if why is None:
            kept.append(task)
        else:
            lines.append(f"{task.title[:queue.TITLE_WIDTH]}: {WHY_LEFT[why]}")
    return kept, lines


def next_waiting(ctx: Context, now: float) -> Owner | None:
    """The reply that has waited longest, if none is under way."""
    if "answering" in busy(ctx, now).values():
        return None
    held = [(entry["at"], key) for key, entry in entries(ctx).items() if waiting(entry, now)]
    return owner_from_key(min(held)[1]) if held else None


def lane(ctx: Context, *, wait: float = LANE_WAIT) -> contextlib.AbstractContextManager[str]:
    """One reply at a time (`state\\reply.lock`, beside the pass's lock); files.Locked when it stays busy for `wait`
    seconds. It goes by the real clock: it is about a process's life."""
    return files.lock(ctx.state / "reply.lock", stale_after=LANE_STALE, timeout=wait)


# ---- the gates ------------------------------------------------------------------------------------------

def _reply_run(record: Mapping[str, Any], since: float) -> bool:
    """A reply that started at or after `since` and reached Claude."""
    started = _number(record.get("started"))
    return (record.get("lane") == "reply" and started is not None and started >= since
            and not str(record.get("stop")).startswith(runs.UNREACHED))


def _percent(value: Any) -> float | None:
    number = _number(value)
    return number if number is not None and 0 <= number <= usage.MAX_UTIL else None


def allowance(records: Sequence[Mapping[str, Any]], cfg: Mapping[str, Any], resets_at: float) -> tuple[float, float]:
    """E66: (used, budget) past the week's pace line, both in % of a 5-hour window. Used: this week's replies marked
    `past_pace`, each what it measured and at least `costs.reply`."""
    budget = float(cfg["replies"]["past_pace"] * cfg["replies"]["window_per_week_percent"])
    cost = float(cfg["costs"]["reply"])
    used = 0.0
    for record in records:
        if record.get("past_pace") is not True or not _reply_run(record, resets_at - quota.WEEK):
            continue
        before, after = _percent(record.get("usage_before")), _percent(record.get("usage_after"))
        used += cost if before is None or after is None else max(after - before, cost)
    return used, budget


def _held(gate: str, why: str = "", until: float | None = None) -> Gate:
    return Gate(Hold(gate, why, until))


def _week(now: float, seven: Window | None, records: Sequence[Mapping[str, Any]], cfg: Mapping[str, Any]) -> Gate:
    """The ceiling and the pace line, on a live 7-day reading (nothing to judge without one)."""
    if seven is None:
        return Gate()
    q = cfg["quota"]
    if seven.util >= q["weekly_ceiling"]:
        return _held("ceiling", f"it is at {seven.util:g}%, its ceiling", seven.resets_at)
    if seven.util >= quota.pace_line(q, seven.resets_at, now):
        used, budget = allowance(records, cfg, seven.resets_at)
        if budget > 0 and used + cfg["costs"]["reply"] <= budget:
            return Gate(past_pace=True)
        return _held("pace", "", quota.pace_reaches(q, seven.resets_at, seven.util))
    return Gate()


def gate(now: float, reading: Reading | None, records: Sequence[Mapping[str, Any]], cfg: Mapping[str, Any], *,
         paused: bool = False, own_window: bool = False, may_start_window: bool = False, heartbeat: float | None = None,
         probed: bool = False, gemini_why: str | None = None) -> Gate:
    """SPEC 5.6's gates for a reply, the first that holds in the brief's order. `probe`: look at the usage first (once:
    `probed` says it was done)."""
    q = cfg["quota"]
    if paused:
        return _held("paused")
    five = reading.five_hour if reading is not None else None
    seven = usage.fresh(reading.seven_day if reading is not None else None, now)
    live = usage.fresh(five, now)
    if reading is None or live is None:
        if probed:
            return _held("no_window")
        # decide._no_window's rule: activity after the last known reset, under 5 hours old, means their window is open
        if heartbeat and (five is None or heartbeat > five.resets_at) and now - heartbeat < WINDOW:
            return Gate(probe=True)
        if not may_start_window:
            return _held("no_window")
        week = _week(now, seven, records, cfg)          # no window is opened for a reply that can't run
        return week if week.hold else Gate(probe=True, starts_window=True)
    if live.resets_at - now < q["min_minutes_left"] * 60:
        return _held("reset", "", live.resets_at)
    limit, cost = q["own_window_cap"] if own_window else q["wrap_up_at"], cfg["costs"]["reply"]
    if live.status == "rejected":
        return _held("wrap_up", "the 5-hour limit is reached", live.resets_at)
    if live.util >= limit or live.util + cost > limit:
        room = "" if live.util >= limit else f" a reply takes about {cost:g}%,"
        return _held("wrap_up", f"this one is at {live.util:g}%,{room} and runs stop at {limit}%", live.resets_at)
    started = sum(_reply_run(r, live.resets_at - WINDOW) for r in records)
    if started >= cfg["replies"]["per_window"]:
        return _held("count", f"{started} {'reply' if started == 1 else 'replies'} ran in this one already",
                     live.resets_at)
    if not probed and reading.at < now - q["probe_max_age_minutes"] * 60:
        return Gate(probe=True)
    if seven is None:
        return _held("no_week")
    week = _week(now, seven, records, cfg)
    if week.hold is None and gemini_why is not None:
        return _held("gemini", gemini_why)
    return week


def _at(when: float | None, now: float) -> str:
    """The time as HH:MM, with the day when it isn't today; "a while" for none, or one the PC can't show."""
    try:
        if when is not None:
            same = time.localtime(when)[:3] == time.localtime(now)[:3]
            return time.strftime("%H:%M" if same else "%a %H:%M", time.localtime(when))
    except (OverflowError, OSError, ValueError):
        pass
    return "a while"


NOTES: Mapping[str, Callable[[Hold, str], str]] = {
    "paused": lambda h, at: "I'll answer when you resume: idle runs are paused.",
    "offline": lambda h, at: "I'll answer when the internet is back: there is no connection.",
    "busy": lambda h, at: "I'll answer in the next idle session: another reply is still being written.",
    "no_window": lambda h, at: "I'll answer when a 5-hour window starts: none is running.",
    "reset": lambda h, at: f"I'll answer after {at}, when a new 5-hour window starts: this one is about to end.",
    "wrap_up": lambda h, at: f"I'll answer after {at}, when a new 5-hour window starts: {h.why}.",
    "count": lambda h, at: f"I'll answer after {at}, when a new 5-hour window starts: {h.why}.",
    "no_week": lambda h, at: "I'll answer in the next idle session: this week's use isn't known.",
    "ceiling": lambda h, at: f"I'll answer after {at}, when the week resets: {h.why}.",
    "pace": lambda h, at: f"I'll answer {'after' if at == 'a while' else 'at'} {at}: the week's pace line holds runs until "
                          "then.",
    "gemini": lambda h, at: f"I'll answer when Gemini's limits allow it: {h.why}."}


def note(hold: Hold, now: float) -> str:
    """E11: the app's sentence in the timeline, with the time as HH:MM (and the day when it isn't today)."""
    return NOTES[hold.gate](hold, _at(hold.until, now))
