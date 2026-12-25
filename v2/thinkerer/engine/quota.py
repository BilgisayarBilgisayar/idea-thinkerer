"""Claude's limits: the settings on top of the config, night hours, the weekly pace line, Right now, Run now, the
windows idle runs started themselves, and the week card's rows (SPEC 4.3, 5.2; G3 brief, step 15). Model: v1's
`config.apply_settings`, `decide.line_end` to `pace_name`, `idle_runner.run_config` and `webui.week_bar_html`.

The second part (step 16) is the other players' limits: Gemini's and agy's Claude group's limits, the gate on
their quota, `agy usage --json` read into a quota, and the saved reading (v1's `config.player_limits`,
`decide.quota_gate`, `gemini.parse_quota` and `gemini.fresh_quota`, `players.claude_low`).

Every function here is pure: it takes `now` and its inputs and reads no file, clock or environment. Settings
come from `state\\settings.json`, so any value can be of any type; a bad one falls back to the config's (RECIPE
8.1). The one place a limit's value is judged is `config.clamp` (finding 12). The one exception is `fresh_quota`,
which keeps `state\\gemini_usage.json` (a cache: a broken one reads as missing, call 2) and is given `now` too.
"""
from __future__ import annotations

import copy
import json
import math
import re
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .. import config
from ..config import Config
from ..store import files
from ..store.runs import LATEST
from . import usage
from .usage import Reading, Window

WEEK = 7 * 24 * 3600
DAY = 24 * 3600
MAX_EARLY_END = 12 * 3600       # the pace line never ends more than this before the weekly reset
NIGHT_HOURS = ("23:00", "08:00")  # when the night choice applies, unless the user set other hours
OWN_WINDOW_NEAR = 600           # a window is the runs' own when its reset is this close to a remembered one
CAP_CHOICES = ((30, "30%: leaves 70% for you"), (80, "80%: leaves 20%"), (100, "All of it"))
WEEK_CHOICES = ((98, "98%: nearly all of it"), (90, "90%: keeps the last 10% for you"))

PLAYER_NAMES = {"gemini": "Gemini", "agy_claude": "Claude in Antigravity"}
QUOTA_EVERY = 600               # seconds: a saved reading of agy's usage is used while it is younger than this
QUOTA_KEEP = WEEK               # a saved reading older than this is never used, even when agy can't answer (call 4)
QUOTA_LOCK_STALE = 60           # seconds: the gemini-usage lock is taken over after this
WINDOWS = {"5h": "five_hour", "weekly": "weekly"}

HHMM = re.compile(r"([01]\d|2[0-3]):[0-5]\d")


def _number(value: Any) -> float | None:
    """`value` as a float when it is a real, finite number (not a bool, text, NaN or infinity), else None. A whole number
    too big for a float (10**400 in a file) is none too, never an OverflowError (G3 check S10)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _seconds(hhmm: Any) -> int | None:
    """Seconds after midnight of an "HH:MM" text, or None."""
    if not isinstance(hhmm, str) or not HHMM.fullmatch(hhmm):
        return None
    return int(hhmm[:2]) * 3600 + int(hhmm[3:]) * 60


def _inside(t: float, start: int, end: int) -> tuple[bool, int]:
    """(is the local time `t` inside the night [start, end), its second of the day)."""
    local = time.localtime(t)
    second = local.tm_hour * 3600 + local.tm_min * 60 + local.tm_sec
    inside = (second >= start or second < end) if start > end else (start <= second < end)
    return inside, second


# ---- limits the page accepts -------------------------------------------------------------------

def limit_value(kind: str, value: Any) -> int | None:
    """What the page saves for a window cap (10-100, 100 stays 100) or a weekly ceiling (10-98); None if it
    isn't acceptable (the page answers err=budget)."""
    if kind == "window_cap":
        return config.whole(value, config.CAP_MIN, 100)
    if kind == "week_ceiling":
        got = config.clamp("week_ceiling", value)
        return got if isinstance(got, int) else None
    return None


# ---- night and day -----------------------------------------------------------------------------

def night_hours(settings: Any) -> tuple[str, str]:
    s = settings if isinstance(settings, dict) else {}
    start, end = s.get("night_start"), s.get("night_end")
    if isinstance(start, str) and isinstance(end, str) and start != end \
            and _seconds(start) is not None and _seconds(end) is not None:
        return start, end
    return NIGHT_HOURS


def period_at(settings: Any, now: float) -> str:
    """"night" between the night hours (local time; they may span midnight), otherwise "day"."""
    start, end = (_seconds(x) for x in night_hours(settings))
    assert start is not None and end is not None
    local = time.localtime(now)
    minute = local.tm_hour * 60 + local.tm_min
    start, end = start // 60, end // 60
    night = (start <= minute or minute < end) if start > end else (start <= minute < end)
    return "night" if night else "day"


def period_settings(settings: Any, period: str) -> dict[str, Any]:
    """The day's or the night's choice: {"own_window_cap"}. The day's is stored as own_window_cap, the night's as
    night_own_window_cap. Until the user picks something for the night, the night follows the day."""
    s = settings if isinstance(settings, dict) else {}
    if period == "night" and "night_own_window_cap" in s:
        return {"own_window_cap": s.get("night_own_window_cap")}
    return {"own_window_cap": s.get("own_window_cap")}


# ---- Right now and the settings on top of the config -------------------------------------------

def right_now(settings: Any, now: float) -> dict[str, Any] | None:
    """The "Right now" setting: {"own_window_cap", "weekly_ceiling", "weekly_pace", "until"}, which applies, day and
    night, over the user's defaults until they go back to them or until `until`. None if it is off, over or broken.

    `until` that is not a finite number (text, a bool, NaN, infinity) or beyond any time is "no end"."""
    r = settings.get("right_now") if isinstance(settings, dict) else None
    if not isinstance(r, dict):
        return None
    until = _number(r.get("until"))
    if until is not None and now >= until:
        return None
    cap, week = limit_value("window_cap", r.get("own_window_cap")), limit_value("week_ceiling", r.get("weekly_ceiling"))
    if cap is None or week is None:
        return None
    return {"own_window_cap": cap, "weekly_ceiling": week, "weekly_pace": r.get("weekly_pace") is not False,
            "until": until if until is not None and until <= LATEST else None}


def apply_settings(cfg: Config, settings: Any, now: float) -> Config:
    """The settings on top of the config, as a new config (the one given never changes: F003).

    `own_window_cap` is how much of a window idle runs started they may use (any whole number 10-100; 100 applies as
    97); `weekly_ceiling` (10-98) is where the pace line ends. The day and the night have a choice each; the one in
    effect at `now` applies and quota["period"] says which. quota["night"] carries the night hours, because the line
    reaches its top as the night the weekly reset falls in begins (`line_end`). "Right now" applies over all of this,
    and sets quota["right_now"] while it does. A bad value falls back to the config's."""
    settings = settings if isinstance(settings, dict) else {}
    period = period_at(settings, now)
    out = copy.deepcopy(cfg)
    q = out["quota"]
    q["period"] = period
    q["night"] = night_hours(settings)
    week = config.clamp("week_ceiling", settings.get("weekly_ceiling"))
    if week is not None:
        q["weekly_ceiling"] = week
    cap = config.clamp("window_cap", period_settings(settings, period)["own_window_cap"])
    if cap is not None:
        q["own_window_cap"] = cap
    chosen = right_now(settings, now)
    if chosen is not None:
        q["own_window_cap"] = config.clamp("window_cap", chosen["own_window_cap"])
        q["weekly_ceiling"] = config.clamp("week_ceiling", chosen["weekly_ceiling"])
        q["weekly_pace"] = chosen["weekly_pace"]
        q["right_now"] = True
    return out


# ---- the weekly pace line ----------------------------------------------------------------------

def line_end(q: Mapping[str, Any], resets_at: float) -> float:
    """When the weekly pace line reaches the ceiling: as the night begins if the weekly reset falls in the night hours
    (quota["night"], local time), otherwise at the reset. The user's request of 2026-12-07: they are often offline
    late at night, so the last points must open while they are still online (a Wednesday 01:00 reset with nights from
    23:00: Tuesday 23:00). Never more than 12 hours early. A config without night hours ends the line at the reset."""
    night = q.get("night")
    if not isinstance(night, (tuple, list)) or len(night) != 2:
        return resets_at
    start, end = _seconds(night[0]), _seconds(night[1])
    if start is None or end is None:
        return resets_at
    inside, second = _inside(resets_at, start, end)
    return resets_at - min((second - start) % DAY, MAX_EARLY_END) if inside else resets_at


def pace_line(q: Mapping[str, Any], resets_at: float, now: float) -> float:
    """Where weekly usage may be by now: it rises evenly from 0 when the week starts to weekly_ceiling at `line_end`,
    so the week is not spent early. With weekly_pace off ("use the whole week") it is the ceiling itself."""
    if not q.get("weekly_pace", True):
        return q["weekly_ceiling"]  # type: ignore[no-any-return]
    start, end = resets_at - WEEK, line_end(q, resets_at)
    return q["weekly_ceiling"] * min(1.0, max(0.0, (now - start) / (end - start)))  # type: ignore[no-any-return]


def pace_reaches(q: Mapping[str, Any], resets_at: float, p: float) -> float:
    """When the pace line reaches p% (the inverse of pace_line)."""
    start, end = resets_at - WEEK, line_end(q, resets_at)
    return start + (end - start) * min(1.0, max(0.0, p / q["weekly_ceiling"]))


def pace_rate(q: Mapping[str, Any], resets_at: float) -> float:
    """How many points an hour the pace line rises."""
    return float(q["weekly_ceiling"] / ((line_end(q, resets_at) - (resets_at - WEEK)) / 3600))


def pace_name(q: Mapping[str, Any]) -> str:
    return "pace line" if q.get("weekly_pace", True) else "weekly ceiling (Right now, no pace line)"


# ---- windows idle runs started -----------------------------------------------------------------

def run_config(cfg: Config, own: bool) -> Config:
    """In a window idle runs started, runs wrap up at own_window_cap (the hard stop the same distance above it as
    usual, never above 99) instead of wrap_up_at. In the user's own windows: `cfg` itself."""
    if not own:
        return cfg
    out = copy.copy(cfg)
    out.problems = list(cfg.problems)
    q = dict(cfg["quota"])
    q["hard_stop_at"] = min(q["own_window_cap"] + (q["hard_stop_at"] - q["wrap_up_at"]), 99)
    q["wrap_up_at"] = q["own_window_cap"]
    out["quota"] = q
    return out


def is_own_window(reading: Reading | None, own: Sequence[float], now: float) -> bool:
    """Is the active 5-hour window one that idle runs started themselves: its reset within 10 minutes of a remembered
    one? Entries that are not finite numbers are ignored."""
    five = reading.five_hour if reading else None
    if five is None or five.resets_at <= now:
        return False
    return any(r is not None and abs(five.resets_at - r) < OWN_WINDOW_NEAR for r in map(_number, own))


# ---- Run now -----------------------------------------------------------------------------------

def run_now_on(run_now: dict[str, Any] | None, reading: Reading | None, now: float) -> bool:
    """Is Run now in force? While `state\\run_now.json` exists and either its `until` is None (or missing) and the
    reading shows an active 5-hour window, or `now < until`. So it ends at the window's reset. An `until` that is not
    a finite time in (0, LATEST] switches it off."""
    if not isinstance(run_now, dict):
        return False
    if run_now.get("until") is None:
        return usage.fresh(reading.five_hour if reading else None, now) is not None
    until = _number(run_now["until"])
    return until is not None and 0 < until <= LATEST and now < until


# ---- the week card's rows ----------------------------------------------------------------------

def _local(t: float) -> str:
    return time.strftime("%a %H:%M", time.localtime(t))


def week_rows(q: Mapping[str, Any], seven: Window | None, now: float) -> list[dict[str, Any]]:
    """The week card as plain data, top to bottom, for the page to draw: one row per percent from just below the use
    up to the ceiling, each `{"text", "at", "bold"}` (`at`: when the row opens, or the resume time, else None).
    The words are v1's. No week reading, or one whose week has reset, gives []."""
    week = usage.fresh(seven, now)
    if week is None:
        return []
    used, resets_at = week.util, week.resets_at
    ceiling, whole = int(q["weekly_ceiling"]), not q.get("weekly_pace", True)
    pace = pace_line(q, resets_at, now)
    waiting = not whole and used > pace
    low = max(1, int(min(used, ceiling if whole else pace)) - 3)       # the pace line's row is always shown
    rows: list[dict[str, Any]] = []

    def add(text: str, at: float | None = None, bold: bool = False) -> None:
        rows.append({"text": text, "at": at, "bold": bold})

    if ceiling < 100:
        add(f"{ceiling + 1}–100%: idle runs never use this; it is yours")
    for p in range(ceiling, low - 1, -1):
        at: float | None = None
        bold = False
        if p <= used:
            text = f"{p}% used"
            if p == int(used):
                text = f"you are here: {used:g}% used"
                if waiting:
                    at, bold = pace_reaches(q, resets_at, used), True
        elif whole or p <= pace:
            text = f"{p}% open now"
        else:
            at = pace_reaches(q, resets_at, p)
            text = f"{p}% opens {_local(at)}"
        if not whole and p - 1 < pace <= p:
            text += f" ← pace line now ({pace:.1f}%)"
        add(text, at, bold)
    if low > 1:
        add(f"0–{low - 1}%: used")
    elif used < 1:
        add(f"you are here: {used:g}% used, the week has just begun")
    if whole:
        add(f"no pace line (Right now is on): idle runs may use the week up to {ceiling}% now")
    else:
        end = line_end(q, resets_at)
        when = "at the reset" if end >= resets_at else f"at {_local(end)}, as your night begins"
        add(f"the pace line reaches {ceiling}% {when}", end)
    return rows


# ---- other players' limits (step 16) -----------------------------------------------------------

def minutes(seconds: float) -> str:
    """v1's `common.minutes`, word for word: "10 min", "2 h 5 min"."""
    m = int(round(seconds / 60))
    return f"{m // 60} h {m % 60} min" if m >= 60 else f"{m} min"


def player_limits(cfg: Config, settings: Any, player: str, now: float) -> dict[str, Any]:
    """The limits for a quota other than the user's Claude plan: Gemini's, and agy's own Claude and GPT group (the
    user's wish of 2026-12-14: "the same controls as Claude's").

    `{"five_hour_cap", "weekly_ceiling", "weekly_pace", "right_now", "min_minutes_left", "night"}` (and "until" while
    Right now applies), from `settings["players"][player]`: `{"five_hour_cap", "weekly_ceiling", "right_now":
    {"five_hour_cap", "weekly_ceiling", "weekly_pace", "until"}}`. Until the user sets them they are Claude's: the
    wrap-up point and the weekly ceiling, with the pace line. A cap of 100 applies as 97, as Claude's does; a value
    that is not acceptable falls back (RECIPE 8.1)."""
    s = settings if isinstance(settings, dict) else {}
    players = s.get("players")
    own = players.get(player) if isinstance(players, dict) else None
    own = own if isinstance(own, dict) else {}
    q = cfg["quota"]
    cap = config.clamp("window_cap", own.get("five_hour_cap"))
    week = config.clamp("week_ceiling", own.get("weekly_ceiling"))
    out: dict[str, Any] = {
        "five_hour_cap": cap if cap is not None else q["wrap_up_at"],
        "weekly_ceiling": week if week is not None else q["weekly_ceiling"],
        "weekly_pace": True, "right_now": False,
        "min_minutes_left": q["min_minutes_left"], "night": night_hours(s)}
    rn = own.get("right_now")
    chosen = right_now({"right_now": {**rn, "own_window_cap": rn.get("five_hour_cap")}}, now) \
        if isinstance(rn, dict) else None
    if chosen is not None:
        out.update(five_hour_cap=config.clamp("window_cap", chosen["own_window_cap"]),
                   weekly_ceiling=chosen["weekly_ceiling"], weekly_pace=chosen["weekly_pace"],
                   right_now=True, until=chosen["until"])
    return out


def _started(window: Any, now: float) -> tuple[float, float] | None:
    """(used, resets_at) of a quota window that has started and not yet reset, else None. A saved reading is a
    file, so a number that is not finite or is a bool or text means "no such window" (RECIPE 8.1)."""
    if not isinstance(window, dict) or not window.get("started"):
        return None
    used, resets_at = _number(window.get("used", 0)), _number(window.get("resets_at"))
    if used is None or resets_at is None or resets_at <= now:
        return None
    return float(used), float(resets_at)


def quota_gate(group: dict[str, Any] | None, lim: Mapping[str, Any], now: float, name: str,
               force: bool = False) -> str | None:
    """Why a job on another quota (Gemini's, or agy's Claude group) must wait, or None if it may start (the same
    rules as Claude's runs). `group` is `parse_group`'s reading, `lim` is `player_limits`'. A run by hand (`force`)
    skips only the pace line, as Claude's does.

    Unlike Claude's runs, a job may start a 5-hour window of these quotas: the user rarely uses them themselves,
    so a window started at night takes nothing from them. A window that has not started, or whose reset has
    passed, says nothing."""
    if not group:
        return f"no {name} quota reading (agy usage didn't answer)"
    five = _started(group.get("five_hour"), now)
    if five is not None:
        used, resets_at = five
        left = resets_at - now
        if used >= lim["five_hour_cap"]:
            return f"{name}'s 5-hour usage is {used:g}%, at or above its limit ({lim['five_hour_cap']}%)"
        if left < lim["min_minutes_left"] * 60:
            return f"{name}'s 5-hour window resets in {minutes(left)}, too close to start a job"
    week = _started(group.get("weekly"), now)
    if week is not None:
        used, resets_at = week
        if used >= lim["weekly_ceiling"]:
            return f"{name}'s weekly usage is {used:g}%, at or above its ceiling ({lim['weekly_ceiling']}%)"
        if not force:
            pace = pace_line(lim, resets_at, now)
            if used >= pace:
                return f"{name}'s weekly usage is {used:g}%, above its pace line ({pace:.0f}% at this point in its week)"
    return None


def _epoch(stamp: Any) -> float | None:
    """An ISO time ("2027-01-20T12:00:00Z") as epoch seconds in (0, LATEST], else None. `Z` is UTC, and so is a time
    with no zone (so the answer never depends on the PC's zone)."""
    if not isinstance(stamp, str):
        return None
    try:
        when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        got = when.timestamp()
    except (ValueError, OverflowError, OSError):
        return None
    return got if math.isfinite(got) and 0 < got <= LATEST else None


def parse_group(group: dict[str, Any]) -> dict[str, Any]:
    """One quota group of `agy usage`: `{"models", "five_hour"?, "weekly"?}`, each window `{"used", "resets_at",
    "started"}`. `used` is 100 x (1 - remaining) in percent; a window with nothing used has a reset time that only
    moves along with the clock, so it hasn't started. A bucket whose `remaining_fraction` is not a finite number in
    [0, 1] (a bool, NaN, text) or whose `reset_time` is not a good ISO time is skipped."""
    out: dict[str, Any] = {
        "models": str(group.get("description", "")).removeprefix("Models within this group: ")}
    buckets = group.get("buckets")
    for b in buckets if isinstance(buckets, list) else []:
        if not isinstance(b, dict):
            continue
        window = b.get("window")
        key, left = WINDOWS.get(window) if isinstance(window, str) else None, _number(b.get("remaining_fraction"))
        resets_at = _epoch(b.get("reset_time"))
        if key is None or left is None or not 0 <= left <= 1 or resets_at is None:
            continue
        out[key] = {"used": round(100 * (1 - left), 1), "resets_at": resets_at, "started": left < 1}
    return out


def parse_quota(text: str, now: float) -> dict[str, Any] | None:
    """`agy usage --json` as a quota: the Gemini group at the top (`{"at", "models", "five_hour", "weekly"}`), and
    agy's own "Claude and GPT models" group, a quota of its own, as `"claude_group"`. None for text that is not
    JSON of that shape, for no Gemini group, or a Gemini group with no usable bucket. The text is only read as
    data, never run."""
    try:
        data = json.loads(text)
        groups = [g for g in data["command"]["data"]["groups"] if isinstance(g, dict)]
    except (ValueError, KeyError, TypeError, RecursionError):
        return None
    group = next((g for g in groups if str(g.get("name", "")).startswith("Gemini")), None)
    if not group:
        return None
    out = {"at": now, **parse_group(group)}
    if "weekly" not in out and "five_hour" not in out:
        return None
    other = next((g for g in groups if str(g.get("name", "")).startswith("Claude")), None)
    if other:
        claude = parse_group(other)
        if "weekly" in claude or "five_hour" in claude:
            out["claude_group"] = claude
    return out


def group_of(reading: dict[str, Any] | None, player: str) -> dict[str, Any] | None:
    """The quota group a player spends: "gemini" the Gemini group (the reading itself), "agy_claude" agy's Claude
    group."""
    if not isinstance(reading, dict):
        return None
    if player != "agy_claude":
        return reading
    claude = reading.get("claude_group")
    return claude if isinstance(claude, dict) else None


def _saved_quota(state: Path, now: float) -> tuple[dict[str, Any], float] | None:
    """(the saved reading, its age) from `state\\gemini_usage.json`, or None when it is missing, broken, has an
    `at` that is not a finite number in (0, LATEST] (so Infinity can never look forever fresh), is from further
    ahead than `QUOTA_EVERY` (the clock went back) or is over `QUOTA_KEEP` old."""
    saved = files.read_json(state / "gemini_usage.json", None)
    if not isinstance(saved, dict):
        return None
    at = _number(saved.get("at"))
    if at is None or not 0 < at <= LATEST:
        return None
    age = now - at
    return (saved, age) if -QUOTA_EVERY < age <= QUOTA_KEEP else None


def fresh_quota(state: Path, now: float, read: Callable[[], str | None], *,
                timeout: float = 10.0) -> dict[str, Any] | None:
    """Gemini's quota before a Gemini job: the saved reading while it is younger than `QUOTA_EVERY`; otherwise agy
    is asked (`read()` gives the text of `agy usage --json`, or None when it can't answer, offline too), the answer
    parsed and saved under the gemini-usage lock. When agy can't answer or its text doesn't parse, the saved
    reading, however old up to a week (call 4: v1 gave none, so a job waited with a known reading; the windows
    carry their reset times, and `quota_gate` ignores one that has reset); never one over a week old: then None.
    A save that fails (a lock not had within `timeout` seconds, a full disk) still returns the new reading and
    leaves the old file. agy is asked without the lock, so another lane may have saved a newer reading meanwhile: that
    one stays in the file (`agy._save_reading`'s rule; G3 fix check)."""
    saved = _saved_quota(state, now)
    if saved is not None and abs(saved[1]) < QUOTA_EVERY:
        return saved[0]
    text = read()
    new = parse_quota(text, now) if isinstance(text, str) else None
    if new is None:
        return saved[0] if saved is not None else None
    try:
        with files.lock(state / "locks" / "gemini-usage.lock", stale_after=QUOTA_LOCK_STALE, timeout=timeout):
            held = files.read_json(state / "gemini_usage.json", None)
            held_at = _number(held.get("at")) if isinstance(held, dict) else None
            if held_at is None or not now < held_at <= now + QUOTA_EVERY:
                files.write_json(state / "gemini_usage.json", new)
    except (files.Locked, OSError):
        pass
    return new


def claude_low(reading: Reading | None, cfg: Config, now: float) -> str | None:
    """Why Claude's quota counts as low right now, or None. Low means a run of Claude's would wait for quota: the week
    at or above its pace line (or ceiling), or the 5-hour window at or above the wrap-up point. No reading: not low
    (Claude's own gates decide then). `cfg` is the config with the settings applied."""
    q = cfg["quota"]
    seven = usage.fresh(reading.seven_day, now) if reading else None
    if seven is not None:
        if seven.util >= q["weekly_ceiling"]:
            return f"Claude's week is at {seven.util:g}%, its ceiling"
        pace = pace_line(q, seven.resets_at, now)
        if seven.util >= pace:
            return f"Claude's week is at {seven.util:g}%, above its pace line ({pace:.0f}%)"
    five = usage.fresh(reading.five_hour, now) if reading else None
    if five is not None and five.util >= q["wrap_up_at"]:
        return f"Claude's 5-hour window is at {five.util:g}%"
    return None
