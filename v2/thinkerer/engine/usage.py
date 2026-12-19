"""Usage readings: the 5-hour and 7-day windows, parsed from Claude Code's events, merged and kept in
`<state>\\usage.json` (SPEC 3.4, 5.2; G3 brief, step 14). Model: v1's `usage.py`, `hooks\\statusline.py` and
`claude_run.fresh`.

The functions take the state folder, not a `Context`, so the status line hook (step 29) can call them without
loading the config. `usage.json` is a cache (brief, call 2): a broken one reads as no reading and the next
save overwrites it. Every number read from a file or a stream must be finite, not a bool and in range
(RECIPE 8.1); anything else is a missing window.
"""
from __future__ import annotations

import json
import math
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..store import files
from ..store.runs import LATEST

SAME = 120          # seconds: two readings of one window may differ this much in their reset times
THROTTLE = 30       # seconds: an unchanged chat reading is saved again at most this often
MAX_UTIL = 1000.0   # percent: over 100 means over the limit
LOCK_STALE = 60     # seconds: the usage lock is taken over after this
STATUS_LOCK_WAIT = 1.0   # the status bar never waits longer than this for the lock


@dataclass(frozen=True)
class Window:
    util: float          # percent used, 0-1000 (over 100: over the limit)
    resets_at: float     # epoch seconds
    status: str = ""


@dataclass(frozen=True)
class Reading:
    five_hour: Window | None
    seven_day: Window | None
    at: float            # when it was taken
    source: str = ""     # "probe", "run:<id>" or "chat"


def _number(value: Any) -> float | None:
    """`value` as a float when it is a real, finite number (not a bool, text, NaN or infinity), else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:               # an integer too big for a float
        return None
    return number if math.isfinite(number) else None


def _reset(value: Any) -> float | None:
    """A reset time: a number in (0, LATEST], else None."""
    number = _number(value)
    return number if number is not None and 0 < number <= LATEST else None


def _percent(value: Any, top: float) -> float | None:
    """A use between 0 and `top`, else None."""
    number = _number(value)
    return number if number is not None and 0 <= number <= top else None


def _window(util: float | None, resets_at: float | None, status: Any) -> Window | None:
    if util is None or resets_at is None:
        return None
    return Window(util, resets_at, status if isinstance(status, str) else "")


# ---- parsing -----------------------------------------------------------------------------------

def parse_event(msg: Any, at: float, source: str) -> Reading | None:
    """One stream-json `rate_limit_event` as a Reading; None for any other message or one without a window.

    A window's `utilization` (a fraction, 0-10) becomes percent, rounded to a tenth; one whose use or
    reset time is not an acceptable number is no window."""
    if not isinstance(msg, dict) or msg.get("type") != "rate_limit_event":
        return None
    info = msg.get("rate_limit_info")
    windows = info.get("unifiedWindows") if isinstance(info, dict) else None
    if not isinstance(windows, dict):
        return None

    def window(key: str) -> Window | None:
        w = windows.get(key)
        if not isinstance(w, dict):
            return None
        fraction = _percent(w.get("utilization"), 10)
        return _window(None if fraction is None else round(fraction * 100, 1), _reset(w.get("resetsAt")),
                       w.get("status"))

    five, seven = window("five_hour"), window("seven_day")
    if five is None and seven is None:
        return None
    return Reading(five, seven, at, source)


# ---- merging -----------------------------------------------------------------------------------

def _merge_window(old: Window | None, new: Window | None, at: float) -> Window | None:
    if new is None:
        return old if old and old.resets_at > at else None
    if old is None or new.resets_at > old.resets_at + SAME:
        return new                                          # a later window
    if old.resets_at > new.resets_at + SAME:
        return old                                          # the new reading is of an earlier window
    if new.util >= old.util:                                # one window: its use only grows, so an
        return new                                          # older chat's lower number never wins
    return Window(old.util, new.resets_at, new.status or old.status)


def merge(old: Reading | None, new: Reading) -> Reading:
    """Two readings combined, per window: a later window wins, and within one window the higher use wins
    (readings come from idle runs, probes and the user's chats, in any order). A window the new reading
    lacks is kept while it is still current."""
    if old is None:
        return new
    at = max(old.at, new.at)
    return Reading(_merge_window(old.five_hour, new.five_hour, at),
                   _merge_window(old.seven_day, new.seven_day, at), at, new.source)


def fresh(window: Window | None, now: float) -> Window | None:
    """The window, or None if it has already reset: a reading taken before the PC slept through a reset says
    nothing about the new window, so it mustn't stop a run."""
    return window if window is not None and window.resets_at > now else None


def age(reading: Reading | None, now: float) -> float | None:
    """Seconds since the reading was taken; None without one."""
    return None if reading is None else now - reading.at


# ---- the saved file ----------------------------------------------------------------------------

def _window_dict(w: Window | None) -> dict[str, Any] | None:
    return None if w is None else {"util": w.util, "resets_at": w.resets_at, "status": w.status}


def to_dict(r: Reading) -> dict[str, Any]:
    """v1's `usage.json` shape (SPEC 3.4)."""
    return {"five_hour": _window_dict(r.five_hour), "seven_day": _window_dict(r.seven_day),
            "at": r.at, "source": r.source}


def _saved_window(d: Any) -> Window | None:
    if not isinstance(d, dict):
        return None
    return _window(_percent(d.get("util"), MAX_UTIL), _reset(d.get("resets_at")), d.get("status"))


def from_dict(d: Any) -> Reading | None:
    """A Reading from what `to_dict` made; None for any other shape. A window whose numbers aren't
    acceptable is read as no window."""
    if not isinstance(d, dict):
        return None
    at = _reset(d.get("at"))
    if at is None:
        return None
    source = d.get("source")
    return Reading(_saved_window(d.get("five_hour")), _saved_window(d.get("seven_day")), at,
                   source if isinstance(source, str) else "")


def path(state: Path) -> Path:
    return state / "usage.json"


def load(state: Path) -> Reading | None:
    """The saved reading; None when the file is missing or broken (it is a cache: call 2)."""
    return from_dict(files.read_json(path(state), None))


def save(state: Path, r: Reading, *, timeout: float = 10.0) -> Reading:
    """Save `r` merged with the saved reading, under the usage lock (the same file as `ctx.lock("usage")`), so
    a run, a probe and the status line never lose each other's readings. Returns what was saved.

    Raises `files.Locked` when the lock can't be had within `timeout` seconds."""
    with files.lock(state / "locks" / "usage.lock", stale_after=LOCK_STALE, timeout=timeout):
        merged = merge(load(state), r)
        files.write_json(path(state), to_dict(merged))
    return merged


# ---- the status line ---------------------------------------------------------------------------

def _line_window(w: Any) -> Window | None:
    """A window from the status line's `{"used_percentage", "resets_at"}` (already in percent)."""
    if not isinstance(w, dict):
        return None
    util = _percent(w.get("used_percentage"), MAX_UTIL)
    return _window(None if util is None else round(util, 1), _reset(w.get("resets_at")), "")


def _same(saved: Window | None, new: Window | None) -> bool:
    if saved is None or new is None:
        return saved is new
    return (saved.util, round(saved.resets_at)) == (new.util, round(new.resets_at))


def status_line(text: str, state: Path, now: float, env: Mapping[str, str]) -> str:
    """The status line hook's body: `text` is Claude Code's status line JSON. Saves the chats' use
    (`Reading(five, seven, now, "chat")`) and returns the short line to show, or "" with no limits.

    Reads only `rate_limits.five_hour` and `rate_limits.seven_day`, never the folder, session or model. Saves
    nothing when the same numbers were saved less than THROTTLE seconds ago, or when `env` says a run is
    in progress (IDLE_RUNNER). Never raises, and never waits more than a second for the lock."""
    try:
        data = json.loads(text or "{}")
        limits = data.get("rate_limits") if isinstance(data, dict) else None
        if not isinstance(limits, dict):
            return ""
        five, seven = _line_window(limits.get("five_hour")), _line_window(limits.get("seven_day"))
        if five is None and seven is None:
            return ""
        _remember(state, Reading(five, seven, now, "chat"), now, env)
        parts = ([f"5-hour {five.util:g}% (resets {time.strftime('%H:%M', time.localtime(five.resets_at))})"]
                 if five else []) + ([f"week {seven.util:g}%"] if seven else [])
        return " · ".join(parts)
    except Exception:           # the status bar must never fail
        return ""


def _remember(state: Path, reading: Reading, now: float, env: Mapping[str, str]) -> None:
    if env.get("IDLE_RUNNER"):
        return
    try:
        saved = load(state)
        if saved is not None and now - saved.at < THROTTLE and _same(saved.five_hour, reading.five_hour) \
                and _same(saved.seven_day, reading.seven_day):
            return
        save(state, reading, timeout=STATUS_LOCK_WAIT)
    except Exception:           # a lock we can't get, or a disk that fails: skip the save, show the line
        return
