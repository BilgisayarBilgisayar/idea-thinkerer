"""The run watcher: when a run is told to wrap up and when it is killed (SPEC 4.3, 5.2; G3 brief, step 22).
Model: the loop in v1's `claude_run.run`, as pure functions.

`claude.run` and `agy.run` call `tick` every poll with the real time (a run lives in real time). `tick` does one
check of v1's loop: it updates what the watcher knows of the run's window, then says "kill", "wrap" or nothing, and
sets the run's stop to the reason. The reasons, their order and their sentences are v1's word for word, since the
shadow comparison of SPEC 10 compares them. Nothing here reads a file, a clock or the environment.

The limits come from the config the pass gives the run (settings already applied, so the window cap and the weekly
ceiling of the moment are in it). A limit that is missing or broken is v1's default, never a crash (RECIPE 8.1).
"""
from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from . import usage
from .quota import minutes
from .usage import Reading

RUNAWAY = "runaway:"       # in a stop after "killed: "; such a stop counts as a failed try
KILLED = "killed: "
WRAP_UP = "wrap-up: "

NO_SANDBOX = "the sandbox didn't start, so the run was stopped before it could use commands"

# Without internet (the user's nights, 2026-12-06) a run ends on its own with an error. That is never the task's
# fault: it must not count as a failed try, which would retry the step on Opus and stop the item after two. Such
# runs get an "error:" stop instead of "finished".
UNREACHED = "error: the run never reached Claude"
DISCONNECTED = "error: the connection to Claude was lost"
NET_ERROR = re.compile(r"(?i)connection error|connection refused|network error|ENOTFOUND|ECONNRESET|"
                       r"ETIMEDOUT|EAI_AGAIN|fetch failed|socket hang up|getaddrinfo")

DETAIL_CUT = 150           # characters of the error a stop quotes
STDERR_TAIL = 2000         # characters of stderr searched for a connection error
MAX_MINUTES = 7 * 24 * 60.0   # a limit in minutes is at most a week


@dataclass(frozen=True)
class Limits:
    wrap_up_at: float                       # 5-hour used %: the run wraps up
    hard_stop_at: float                     # 5-hour used %: the run is killed
    weekly_ceiling: float                   # 7-day used %: the run is killed
    wrap_up_minutes_before_reset: float
    kill_minutes_before_reset: float
    max_run_minutes: float
    wrap_up_grace_minutes: float
    max_thinking_tokens: int


@dataclass
class Watch:
    """What the watcher has seen of one run."""
    started: float
    reading: Reading | None = None          # the latest usage reading (the stream's, merged over the one before)
    window_end: float | None = None         # the end of the 5-hour window the run was seen working in
    thinking: int = 0                       # tokens of the current silent think
    no_sandbox: bool = False
    wrap_started: float | None = None
    stop: str = "finished"


# ---- the limits --------------------------------------------------------------------------------

def _number(section: Any, key: str, low: float, high: float, default: float) -> float:
    """`section[key]` when it is a finite number (not a bool) in [low, high], else `default`."""
    value = section.get(key) if isinstance(section, Mapping) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    try:
        number = float(value)
    except OverflowError:
        return default
    return number if math.isfinite(number) and low <= number <= high else default


def limits(cfg: Mapping[str, Any]) -> Limits:
    """The watcher's numbers from the config's `[quota]` and `[runs]` (v1's defaults for anything missing or broken)."""
    quota, runs = cfg.get("quota"), cfg.get("runs")
    tokens = _number(runs, "max_thinking_tokens", 1, 1e12, 60000)
    return Limits(
        wrap_up_at=_number(quota, "wrap_up_at", 0, usage.MAX_UTIL, 85),
        hard_stop_at=_number(quota, "hard_stop_at", 0, usage.MAX_UTIL, 88),
        weekly_ceiling=_number(quota, "weekly_ceiling", 0, usage.MAX_UTIL, 98),
        wrap_up_minutes_before_reset=_number(quota, "wrap_up_minutes_before_reset", 0, MAX_MINUTES, 10),
        kill_minutes_before_reset=_number(quota, "kill_minutes_before_reset", 0, MAX_MINUTES, 3),
        max_run_minutes=_number(runs, "max_run_minutes", 0, MAX_MINUTES, 45),
        wrap_up_grace_minutes=_number(runs, "wrap_up_grace_minutes", 0, MAX_MINUTES, 5),
        max_thinking_tokens=int(tokens))


# ---- the checks --------------------------------------------------------------------------------

def _windows(w: Watch, now: float) -> tuple[usage.Window | None, usage.Window | None]:
    """The 5-hour and 7-day windows of the latest reading, each only while it hasn't reset: a reading taken before
    the PC slept through a reset says nothing about the new window (usage.fresh)."""
    if w.reading is None:
        return None, None
    return usage.fresh(w.reading.five_hour, now), usage.fresh(w.reading.seven_day, now)


def _window_end(w: Watch, five: usage.Window | None) -> float | None:
    """The end of the window this run was working in. A reading that went stale at the start says nothing (fresh),
    but once the run watched a window, sleeping past its reset must not let the run go on into a new one."""
    return five.resets_at if five is not None else w.window_end


def kill_reason(lim: Limits, w: Watch, now: float, *, test_kill_after: float | None = None,
                stop_reason: str | None = None) -> str | None:
    """Why the run must be killed now (the sentence after "killed: "), or None. A `stop_reason` first: what the user
    just pressed (a switch). Else the first that holds, in v1's order: no sandbox, a runaway think, the window's end,
    the 5-hour hard stop, the week's ceiling, a wrap-up that took too long, the kill test timer."""
    if stop_reason is not None:
        return stop_reason
    five, seven = _windows(w, now)
    end = _window_end(w, five)
    left = None if end is None else end - now
    if w.no_sandbox:
        return NO_SANDBOX
    if w.thinking >= lim.max_thinking_tokens:
        return f"{RUNAWAY} thought about {w.thinking:,} tokens in one go without doing anything"
    if left is not None and left <= lim.kill_minutes_before_reset * 60:
        return f"the 5-hour window resets in {minutes(left)}" if left > 0 else "the 5-hour window reset while the PC slept"
    if five is not None and five.util >= lim.hard_stop_at:
        return f"5-hour usage reached {five.util:g}%"
    if seven is not None and seven.util >= lim.weekly_ceiling:
        return f"7-day usage reached {seven.util:g}%"
    if w.wrap_started is not None and now - w.wrap_started >= lim.wrap_up_grace_minutes * 60:
        return "the wrap-up took too long"
    if test_kill_after is not None and now - w.started >= test_kill_after:
        return f"test: forced kill after {test_kill_after:g} s"
    return None


def wrap_reason(lim: Limits, w: Watch, now: float, *, user_active: bool, paused: bool,
                test_wrap_after: float | None = None) -> str | None:
    """Why the run must wrap up now (the sentence after "wrap-up: "), or None. None too once it is wrapping up. The
    first that holds, in v1's order: the wrap-up point, the window's end, the run's length, the user, PAUSE, the
    wrap-up test timer. `user_active`: the user used Claude Code after the run started."""
    if w.wrap_started is not None:
        return None
    five, _seven = _windows(w, now)
    end = _window_end(w, five)
    left = None if end is None else end - now
    if five is not None and five.util >= lim.wrap_up_at:
        return f"5-hour usage reached {five.util:g}%"
    if left is not None and left <= lim.wrap_up_minutes_before_reset * 60:
        return f"the 5-hour window resets in {minutes(max(0, left))}"
    if now - w.started >= lim.max_run_minutes * 60:
        return f"the run reached {lim.max_run_minutes:g} minutes"
    if user_active:
        return "you started using Claude Code"
    if paused:
        return "you paused idle runs"
    if test_wrap_after is not None and now - w.started >= test_wrap_after:
        return f"test: forced wrap-up after {test_wrap_after:g} s"
    return None


def tick(lim: Limits, w: Watch, now: float, *, user_active: bool, paused: bool,
         test_wrap_after: float | None = None, test_kill_after: float | None = None,
         stop_reason: str | None = None) -> str | None:
    """One check of the run: "kill" (and `w.stop` is "killed: <why>"), "wrap" (the first time only: `w.wrap_started` is
    `now` and `w.stop` is "wrap-up: <why>"), or None. A run that was killed is not checked again."""
    five, _seven = _windows(w, now)
    if five is not None:
        w.window_end = five.resets_at
    if w.stop.startswith(KILLED):
        return None
    why = kill_reason(lim, w, now, test_kill_after=test_kill_after, stop_reason=stop_reason)
    if why is not None:
        w.stop = KILLED + why
        return "kill"
    why = wrap_reason(lim, w, now, user_active=user_active, paused=paused, test_wrap_after=test_wrap_after)
    if why is not None:
        w.wrap_started, w.stop = now, WRAP_UP + why
        return "wrap"
    return None


# ---- what the stream says ----------------------------------------------------------------------

def thinking_after(tokens: int, msg: Any) -> int:
    """Tokens of the current silent think after one stream event. The CLI reports a running estimate
    ("thinking_tokens" events, starting again with each request); any message from the model, such as a tool call or
    text, ends the silence. A message that isn't a dict, or an estimate that isn't a finite number of at least 0
    (not a bool), changes nothing."""
    if not isinstance(msg, dict):
        return tokens
    if msg.get("type") == "system" and msg.get("subtype") == "thinking_tokens":
        estimate = msg.get("estimated_tokens")
        if isinstance(estimate, bool) or not isinstance(estimate, (int, float)):
            return tokens
        try:
            ok = math.isfinite(estimate) and estimate >= 0
            return int(estimate) if ok else tokens
        except OverflowError:
            return tokens
    if msg.get("type") == "assistant":
        return 0
    return tokens


def is_runaway(stop: str) -> bool:
    """A kill for thinking too long: it counts as a failed try (quota kills and wrap-ups don't)."""
    return stop.startswith(KILLED + RUNAWAY)


def net_stop(stop: str, reached: bool, returncode: int | None, result: Mapping[str, Any], stderr: str) -> str:
    """The stop of a run that ended on its own with an error: UNREACHED if not one answer came from Claude (no
    internet, or the CLI couldn't start), DISCONNECTED if the error was the connection. Any other stop is kept."""
    if stop != "finished" or (returncode in (0, None) and not result.get("is_error")):
        return stop
    lines = stderr.strip().splitlines()
    detail = (str(result.get("result") or "").strip() or (lines[-1] if lines else "")).replace("\n", " ")
    if not reached:
        return f"{UNREACHED} (no internet, or the CLI couldn't start): {detail[:DETAIL_CUT]}".rstrip(": ")
    if NET_ERROR.search(detail) or NET_ERROR.search(stderr[-STDERR_TAIL:]):
        return f"{DISCONNECTED}: {detail[:DETAIL_CUT]}".rstrip(": ")
    return stop
