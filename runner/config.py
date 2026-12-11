"""Load config.toml and projects.toml on top of built-in defaults."""
from __future__ import annotations

import copy
import re
import time
import tomllib
from pathlib import Path

from common import ROOT

DEFAULTS = {
    "quota": {
        "spend_zone_minutes": 60, "min_minutes_left": 12, "wrap_up_minutes_before_reset": 10,
        "kill_minutes_before_reset": 3, "wrap_up_at": 85, "hard_stop_at": 88,
        "weekly_ceiling": 98, "user_idle_minutes": 20, "probe_max_age_minutes": 15,
        "chat_probe_minutes": 30,  # while you use Claude Code, check usage this often, also when paused (0 = off)
        "own_window_cap": 30,      # % of a 5-hour window idle runs may use in a window they started
        "weekly_pace": True,       # keep weekly usage under the pace line (off while "the whole week" is on)
        "period": "day",           # set by apply_settings: whose choice applies now, the day's or the night's
    },
    "runs": {
        "max_run_minutes": 45, "wrap_up_grace_minutes": 5, "max_runs_per_trigger": 3,
        "max_active_items": 1, "max_open_proposals": 5, "claude_suggestions_per_week": 1,
        "max_alternatives_per_step": 2, "max_attempts": 2, "run_on_battery": True,
        "keep_logs_days": 30,
        "max_thinking_tokens": 60000,   # one silent think longer than this stops the run (a runaway)
        "base_conversation": True,      # steps of a group start as copies of one run that read their brief
        "base_idle_minutes": 55,        # build a new base after this long unused (the cache keeps it 60)
        "base_keep_warm_hours": 4,      # keep a waiting base's cache alive this long after its last step
        "apps_home": "C:\\Projects",    # a finished new app is copied to <this>\<its folder name> ("" = don't)
    },
    "models": {"proposal": "opus", "plan": "opus", "brief": "opus", "guide": "opus", "execute": "sonnet",
               "execute_retry": "opus", "audit": "sonnet", "map": "opus", "change": "opus", "probe": "haiku"},
    "effort": {"proposal": "high", "plan": "xhigh", "brief": "high", "guide": "high", "execute": "high",
               "audit": "medium", "map": "high", "change": "high"},
    "costs": {"propose": 4, "revise": 3, "suggest": 4, "plan": 8, "outline": 8, "group": 3, "brief": 6,
              "brief_per_extra_step": 1.0, "council_revise": 6, "guide": 6, "change": 6,
              "looks": 6, "design": 4, "step": 5, "report": 3, "audit": 3, "audit_setup": 10,
              "audit_verify": 3, "map": 5},
    # The change run asks you first above this cost, in % of a 5-hour window (about 10% of a week).
    "change": {"ask_above": 75},
    # What you ask for on a project's page (SPEC.md 5.8, part 5): done by itself up to this size; one
    # request run takes at most per_run of them, and at most max_cost of work.
    "requests": {"small_up_to": 6, "per_run": 4, "max_cost": 12},
    # Audits during builds and the second check (SPEC.md 5.8, the user's decisions of 2026-12-11).
    "audits": {"verify_days": 30,          # your projects: check an audit against changed code at most this often
               "verify_units_per_run": 4},  # audits one lab run writes or checks, at most
    # Build steps inside Ubuntu's sandbox, with commands (SPEC.md section 6). Off by default; config.toml
    # turns it on (since 2026-12-10). A manual run can try it with --force --ubuntu.
    "ubuntu": {"distro": "Ubuntu-24.04", "build_steps": False},
}


CAP_CHOICES = (30, 80, 100)     # the UI's choice for windows idle runs started (state\settings.json)
CAP_TOP = 97                     # "100%": runs still wrap up here, so they end cleanly before the limit
WHOLE_WEEK_CEILING = 98          # "the whole week": runs stop here, so they end cleanly before the weekly limit
WEEK_CHOICES = (90, 98)          # the UI's choice of where the weekly pace line ends (state\settings.json
                                 # "weekly_ceiling"); 98 by default since 2026-12-07


NIGHT_HOURS = ("23:00", "08:00")  # when the night choice applies, unless you set other hours in the UI
HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def whole_week_until(settings: dict | None, now: float | None = None) -> float | None:
    """The weekly reset that "use the whole week" lasts until, or None if it's off or has expired.
    settings: the whole settings (the day's choice) or period_settings() of the day or the night."""
    until = settings.get("whole_week_until") if isinstance(settings, dict) else None
    if not isinstance(until, (int, float)) or isinstance(until, bool):
        return None
    return until if (time.time() if now is None else now) < until else None


def night_hours(settings: dict | None) -> tuple[str, str]:
    s = settings if isinstance(settings, dict) else {}
    start, end = s.get("night_start"), s.get("night_end")
    if all(isinstance(x, str) and HHMM.match(x) for x in (start, end)) and start != end:
        return start, end
    return NIGHT_HOURS


def period_at(settings: dict | None, now: float | None = None) -> str:
    """"night" between the night hours (local time; they may span midnight), otherwise "day"."""
    start, end = (int(x[:2]) * 60 + int(x[3:]) for x in night_hours(settings))
    t = time.localtime(time.time() if now is None else now)
    m = t.tm_hour * 60 + t.tm_min
    night = (start <= m or m < end) if start > end else (start <= m < end)
    return "night" if night else "day"


def period_settings(settings: dict | None, period: str) -> dict:
    """The day's or the night's choice: {"own_window_cap", "whole_week_until"}. The day's is stored as
    own_window_cap / whole_week_until, the night's with a "night_" prefix. Until you pick something
    for the night, the night follows the day."""
    s = settings if isinstance(settings, dict) else {}
    if period == "night" and ("night_own_window_cap" in s or "night_whole_week_until" in s):
        return {"own_window_cap": s.get("night_own_window_cap"), "whole_week_until": s.get("night_whole_week_until")}
    return {"own_window_cap": s.get("own_window_cap"), "whole_week_until": s.get("whole_week_until")}


def apply_settings(cfg: dict, settings: dict | None, now: float | None = None) -> dict:
    """The web UI's switches on top of config.toml: own_window_cap is your choice of 30% (normal),
    80% (turbo) or 100% (as far as the limit allows) of a 5-hour window idle runs started.

    "Use the whole week" (whole_week_until, the user's request of 2026-12-05, for the days before the
    weekly reset) adds to max: no weekly pace line and a 98% weekly ceiling, until the weekly reset it
    was turned on in. Then it switches itself off and the cap goes back to the choice above.

    The day and the night have a choice each (the user's request of 2026-12-05: 30 or 80% by day,
    max at night). The one in effect at `now` applies; quota["period"] says which.

    "weekly_ceiling" (90 or 98) is where the weekly pace line ends, and quota["night"] carries the
    night hours, because the line reaches it as the night the weekly reset falls in begins
    (decide.line_end)."""
    settings = settings if isinstance(settings, dict) else {}
    period = period_at(settings, now)
    chosen = period_settings(settings, period)
    choice, week = chosen["own_window_cap"], whole_week_until(chosen, now)
    out = copy.deepcopy(cfg)
    q = out["quota"]
    q["period"] = period
    q["night"] = night_hours(settings)
    if settings.get("weekly_ceiling") in WEEK_CHOICES:
        q["weekly_ceiling"] = int(settings["weekly_ceiling"])
    if choice in CAP_CHOICES:
        q["own_window_cap"] = min(int(choice), CAP_TOP)
    if week is not None:
        q["own_window_cap"] = CAP_TOP
        q["weekly_pace"] = False
        q["weekly_ceiling"] = max(q["weekly_ceiling"], WHOLE_WEEK_CEILING)
    return out


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config(path: Path = ROOT / "config.toml") -> dict:
    try:
        with open(path, "rb") as f:
            return _merge(DEFAULTS, tomllib.load(f))
    except FileNotFoundError:
        return copy.deepcopy(DEFAULTS)


def load_projects(path: Path = ROOT / "projects.toml") -> dict:
    try:
        with open(path, "rb") as f:
            return tomllib.load(f).get("projects", {})
    except FileNotFoundError:
        return {}
