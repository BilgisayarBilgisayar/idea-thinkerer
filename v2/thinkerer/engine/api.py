"""The engine's face for the web (G3 brief, step 30; G4 step 33; SPEC 4.3, 5.3, 5.7, 8.2): the queue a pass would see, when
the spend zone opens, the runs that are alive, "Do it now" and a started pass (each a detached `pass` process), pause, the
two ways to resume, and what runs and ran last on an app or idea.

Nothing here decides: the queue is `trigger.plan`'s, called the way a dry pass calls it, so a page offers exactly what a pass
would run, and whether a forced pass would run a task is `decide`'s answer (`forced`). `start_task` and `start_pass` take the
command line as a list (never through a shell) and start it through `spawn`, which the tests replace.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..store import files, runs, state
from . import decide, schedule, trigger, usage
from .decide import TASK_KINDS
from .queue import Queue
from .usage import Reading

if TYPE_CHECKING:
    from ..context import Context

MAX_TARGET = 400
PAUSE = "PAUSE"
ACTIVITY_FOR = 6 * 3600           # Last done is shown for this long after a run's end (SPEC 8.2)
NOT_WORK = ("probe", "base", "warm")      # runs that are nothing "on" an app or idea
Spawn = Callable[[list[str]], None]
Popen = Callable[..., Any]


# ---- what a page shows ---------------------------------------------------------------------------------

def queue(ctx: Context, hooks: trigger.Hooks, world: trigger.World, *, now: float) -> Queue:
    """The pass's queue (SPEC 5.3, finding 10): the same config (the user's settings applied for `now`), the saved reading and
    the options of a dry pass (no `--only`, no `--target`, PAUSE read now), so "Do it now" offers what a pass would run.
    Nothing is written except that `ctx.settings` is read again, as a pass does."""
    cfg = trigger.load_config(ctx, now)
    args = argparse.Namespace(dry_run=True, force=False, only=None, target=None)
    return trigger.plan(ctx, args, hooks, world, cfg, usage.load(ctx.state), now)


def forced(ctx: Context, task: decide.Task, hooks: trigger.Hooks, world: trigger.World, *, now: float) -> decide.Decision:
    """What the pass of `start_task` decides first with this task alone, asked of the pass's own functions, so the two
    can't disagree on PAUSE, Run now, the user's activity or an own window. "probe": it looks at the usage and decides
    again. Whether there is internet is asked apart from it, as a pass does. Nothing is written."""
    p = trigger.Pass(ctx, argparse.Namespace(force=True), hooks, world, False, cfg=trigger.load_config(ctx, now),
                     paused=trigger.is_paused(ctx), reading=usage.load(ctx.state))
    return decide.decide_with_players(trigger.snapshot(p, Queue([task], [], []), now), p.cfg)


def next_chance(cfg: Mapping[str, Any], reading: Reading | None, now: float) -> float | None:
    """When the spend zone opens: the 5-hour window's reset less `spend_zone_minutes`, or `now` once inside it; None with no
    live window (none known, or its reset has passed)."""
    five = reading.five_hour if reading is not None else None
    if five is None or five.resets_at <= now:
        return None
    return max(now, five.resets_at - cfg["quota"]["spend_zone_minutes"] * 60)


def chance(cfg: Mapping[str, Any], reading: Reading | None, now: float, *, paused: bool = False,
           run_now: bool = False) -> str:
    """E11: when the next idle session is, as a reply says it: the spend zone, up to the last moment a run starts."""
    if paused:
        return "when you resume"
    five = usage.fresh(reading.five_hour if reading is not None else None, now)
    if five is not None:
        start = five.resets_at - cfg["quota"]["spend_zone_minutes"] * 60
        end = five.resets_at - cfg["quota"]["min_minutes_left"] * 60
        first, last = (time.strftime("%H:%M", time.localtime(t)) for t in (start, end))
        if run_now and now < end:                       # Run now doesn't start a run this close to the reset either
            return "now"
        if now < start:
            return f"in the next idle session, between {first} and {last}"
        if now < end:
            return f"in this idle session, before {last}"
    return "in the last hour of your next 5-hour window"


def now_running(ctx: Context) -> dict[str, dict[str, Any]]:
    """lane -> its current-run file, for each lane whose run's process is alive."""
    live: dict[str, dict[str, Any]] = {}
    for lane in runs.LANES:
        current = runs.read_current(ctx, lane)
        pid = current.get("pid") if current is not None else None
        if current is not None and isinstance(pid, int) and not isinstance(pid, bool) and pid > 0 and files.pid_alive(pid):
            live[lane] = current
    return live


# ---- starting a pass -----------------------------------------------------------------------------------

def detach(ctx: Context, command: Sequence[str], *, popen: Popen = subprocess.Popen) -> None:
    """Start `command` in v2's folder as its own process: no window, no console streams, outside the caller's job when
    Windows allows (v1's flags, as `trigger.spawn_pass`). Raises the OSError of the last try when it can't start."""
    last: Exception | None = None
    for extra in (trigger.BREAKAWAY, 0):
        try:
            popen(list(command), cwd=str(ctx.code), close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                  stderr=subprocess.DEVNULL, creationflags=trigger.DETACHED | trigger.NEW_GROUP | trigger.NO_WINDOW | extra)
            return
        except (OSError, ValueError) as err:
            last = err
    raise OSError(f"could not start the pass: {last}")


def _pass_command(ctx: Context, *options: str) -> list[str]:
    """`pythonw -m thinkerer pass --data <root>` and `options`, as one list (pythonw.exe beside Python when it is there)."""
    pythonw = schedule.default_pythonw()
    program = str(pythonw) if pythonw.exists() else sys.executable
    return [program, "-m", "thinkerer", "pass", "--data", str(ctx.data), *options]


def _start(ctx: Context, command: list[str], spawn: Callable[[list[str]], None] | None) -> None:
    if spawn is None:
        detach(ctx, command)
    else:
        spawn(command)


def start_task(ctx: Context, kind: str, target: str, *, spawn: Callable[[list[str]], None] | None = None) -> None:
    """SPEC 5.7's "Do it now": `pass --data <root> --soon ui --force --only <kind> --target <target>`. `kind` is one of the
    14 task kinds; `target` is one non-empty line of at most 400 characters (no CR, LF or NUL), passed as one list item. Raises
    ValueError for anything else, and starts nothing."""
    if not isinstance(kind, str) or kind not in TASK_KINDS:
        raise ValueError(f"not a kind of task: {kind!r}")
    _check_target(target)
    _start(ctx, _pass_command(ctx, "--soon", "ui", "--force", "--only", kind, "--target", target), spawn)


def start_reply(ctx: Context, target: str, *, spawn: Callable[[list[str]], None] | None = None) -> None:
    """SPEC 5.6: the reply lane's pass for an app or idea, `pass --data <root> --soon message --only reply --target
    <name>`. The target is checked as `start_task`'s is."""
    _check_target(target)
    _start(ctx, _pass_command(ctx, "--soon", "message", "--only", "reply", "--target", target), spawn)


def _check_target(target: str) -> None:
    """One non-empty line of at most 400 characters (no CR, LF or NUL), or ValueError."""
    if not isinstance(target, str) or not target.strip():
        raise ValueError("the target is empty")
    if len(target) > MAX_TARGET:
        raise ValueError(f"the target is longer than {MAX_TARGET} characters")
    if any(ch in target for ch in "\r\n\0"):
        raise ValueError("the target is more than one line")


def start_pass(ctx: Context, why: str = "ui", *, spawn: Callable[[list[str]], None] | None = None) -> None:
    """A pass started at once, `pass --data <root> --soon <why>` (why: now, ui, chain, wake or message). ValueError for another
    reason."""
    from .. import __main__ as cli
    if not isinstance(why, str) or why not in cli.SOON_WHY:
        raise ValueError(f"not a reason for a pass: {why!r}")
    _start(ctx, _pass_command(ctx, "--soon", why), spawn)


# ---- pause and resume ----------------------------------------------------------------------------------

def pause(ctx: Context) -> None:
    """Write `<data>\\PAUSE` and end Run now. The file's content doesn't matter: it is a pause because it exists."""
    files.write_text(ctx.data / PAUSE, "paused\n")
    state.clear_run_now(ctx)


def resume(ctx: Context) -> None:
    """Remove `<data>\\PAUSE`; nothing to remove is fine."""
    files.unlink(ctx.data / PAUSE)


def paused(ctx: Context) -> bool:
    return trigger.is_paused(ctx)


def resume_now(ctx: Context, reading: Reading | None, now: float, *, spawn: Spawn | None = None) -> str:
    """E12's "Run now": until this window resets (or, with none, the first one's) runs skip the spend zone and the idle
    wait; a pass starts at once. Run now is written before PAUSE goes, so no pass sees neither."""
    five = usage.fresh(reading.five_hour if reading is not None else None, now)
    state.set_run_now(ctx, None if five is None else five.resets_at, now)
    resume(ctx)
    start_pass(ctx, "ui", spawn=spawn)
    if five is None:
        return "Runs start when a window starts."
    return f"Runs start now, until this window resets at {time.strftime('%H:%M', time.localtime(five.resets_at))}."


def resume_wait(ctx: Context, cfg: Mapping[str, Any], reading: Reading | None, now: float) -> str:
    """E12's "Wait for the usual time": no PAUSE and no Run now, and when the next chance is."""
    state.clear_run_now(ctx)
    resume(ctx)
    return f"Runs go on {chance(cfg, reading, now)}."


# ---- right now and last done (E13) ---------------------------------------------------------------------

@dataclass(frozen=True)
class Activity:
    now: list[dict[str, Any]]     # the live runs on it, main lane first: title, kind, lane, started, model
    last: dict[str, Any] | None   # the newest record that ended under ACTIVITY_FOR ago: title, kind, ok, note, stop, ended, model


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _moment(value: Any) -> float | None:
    """A time from a file: a number (not a bool) in (0, LATEST], else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value <= runs.LATEST:
        return None
    return float(value)


def activity(ctx: Context, now: float, *, app: str | None = None, idea: str | None = None) -> Activity:
    """What runs on an app (by the runs' `app`) or an idea (by their `target`) and what ran last, replies included.
    ValueError unless exactly one of the two is given."""
    if (app is None) == (idea is None):
        raise ValueError("give exactly one of app and idea")

    def its(run: Mapping[str, Any]) -> bool:
        if run.get("kind") in NOT_WORK:
            return False
        if app is not None:
            return _text(run.get("app")).casefold() == app.casefold()
        return run.get("target") == idea

    live = [{"title": _text(current.get("title")), "kind": _text(current.get("kind")), "lane": lane,
             "started": _moment(current.get("started")), "model": runs.model_name(current)}
            for lane, current in now_running(ctx).items() if its(current)]
    last: dict[str, Any] | None = None
    for record in runs.load(ctx):
        ended = _moment(record.get("ended"))
        if ended is None or not 0 <= now - ended < ACTIVITY_FOR or not its(record):
            continue
        if last is None or ended >= last["ended"]:
            last = {"title": _text(record.get("title")), "kind": _text(record.get("kind")),
                    "ok": record.get("ok") is True, "note": _text(record.get("note")),
                    "stop": _text(record.get("stop")), "ended": ended, "model": runs.model_name(record)}
    return Activity(live, last)
