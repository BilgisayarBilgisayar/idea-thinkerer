"""The engine's face for the web (G3 brief, step 30; SPEC 4.3, 5.3, 5.7): the queue a pass would see, when the spend zone
opens, the runs that are alive, "Do it now" and a started pass (each a detached `pass` process), pause and resume.

Nothing here decides: the queue is `trigger.plan`'s, called the way a dry pass calls it, so a page offers exactly what a pass
would run. `start_task` and `start_pass` take the command line as a list (never through a shell) and start it through
`spawn`, which the tests replace.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING, Any

from ..store import files, runs, state
from . import schedule, trigger, usage
from .queue import Queue
from .usage import Reading

if TYPE_CHECKING:
    from ..context import Context

MAX_TARGET = 400
PAUSE = "PAUSE"
Popen = Callable[..., Any]


# ---- what a page shows ---------------------------------------------------------------------------------

def queue(ctx: Context, hooks: trigger.Hooks, world: trigger.World, *, now: float) -> Queue:
    """The pass's queue (SPEC 5.3, finding 10): the same config (the user's settings applied for `now`), the saved reading and
    the options of a dry pass (no `--only`, no `--target`, PAUSE read now), so "Do it now" offers what a pass would run.
    Nothing is written except that `ctx.settings` is read again, as a pass does."""
    cfg = trigger.load_config(ctx, now)
    args = argparse.Namespace(dry_run=True, force=False, only=None, target=None)
    return trigger.plan(ctx, args, hooks, world, cfg, usage.load(ctx.state), now)


def next_chance(cfg: Mapping[str, Any], reading: Reading | None, now: float) -> float | None:
    """When the spend zone opens: the 5-hour window's reset less `spend_zone_minutes`, or `now` once inside it; None with no
    live window (none known, or its reset has passed)."""
    five = reading.five_hour if reading is not None else None
    if five is None or five.resets_at <= now:
        return None
    return max(now, five.resets_at - cfg["quota"]["spend_zone_minutes"] * 60)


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
    from .. import __main__ as cli
    if not isinstance(kind, str) or kind not in cli.TASK_KINDS:
        raise ValueError(f"not a kind of task: {kind!r}")
    if not isinstance(target, str) or not target.strip():
        raise ValueError("the target is empty")
    if len(target) > MAX_TARGET:
        raise ValueError(f"the target is longer than {MAX_TARGET} characters")
    if any(ch in target for ch in "\r\n\0"):
        raise ValueError("the target is more than one line")
    _start(ctx, _pass_command(ctx, "--soon", "ui", "--force", "--only", kind, "--target", target), spawn)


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
