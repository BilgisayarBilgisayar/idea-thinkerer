"""Load config.toml and projects.toml on top of built-in defaults."""
from __future__ import annotations

import copy
import time
import tomllib
from pathlib import Path

from common import ROOT

DEFAULTS = {
    "quota": {
        "spend_zone_minutes": 60, "min_minutes_left": 12, "wrap_up_minutes_before_reset": 10,
        "kill_minutes_before_reset": 3, "wrap_up_at": 85, "hard_stop_at": 88,
        "weekly_ceiling": 90, "user_idle_minutes": 20, "probe_max_age_minutes": 15,
        "own_window_cap": 30,      # % of a 5-hour window idle runs may use in a window they started
        "weekly_pace": True,       # keep weekly usage under the pace line (off while "the whole week" is on)
    },
    "runs": {
        "max_run_minutes": 45, "wrap_up_grace_minutes": 5, "max_runs_per_trigger": 3,
        "max_active_items": 1, "max_open_proposals": 5, "claude_suggestions_per_week": 1,
        "max_alternatives_per_step": 2, "max_attempts": 2, "run_on_battery": True,
        "keep_logs_days": 30,
        "max_thinking_tokens": 60000,   # one silent think longer than this stops the run (a runaway)
    },
    "models": {"proposal": "opus", "plan": "opus", "brief": "opus", "execute": "sonnet",
               "execute_retry": "opus", "audit": "sonnet", "probe": "haiku"},
    "effort": {"proposal": "high", "plan": "xhigh", "brief": "high", "execute": "high", "audit": "medium"},
    "costs": {"propose": 4, "revise": 3, "suggest": 4, "plan": 8, "outline": 8, "group": 3, "brief": 6,
              "brief_per_extra_step": 1.5, "council_revise": 6, "step": 5, "report": 3, "audit": 3,
              "audit_setup": 10},
}


CAP_CHOICES = (30, 80, 100)     # the UI's choice for windows idle runs started (state\settings.json)
CAP_TOP = 97                     # "100%": runs still wrap up here, so they end cleanly before the limit
WHOLE_WEEK_CEILING = 98          # "the whole week": runs stop here, so they end cleanly before the weekly limit


def whole_week_until(settings: dict | None, now: float | None = None) -> float | None:
    """The weekly reset that "use the whole week" lasts until, or None if it's off or has expired."""
    until = settings.get("whole_week_until") if isinstance(settings, dict) else None
    if not isinstance(until, (int, float)) or isinstance(until, bool):
        return None
    return until if (time.time() if now is None else now) < until else None


def apply_settings(cfg: dict, settings: dict | None, now: float | None = None) -> dict:
    """The web UI's switches on top of config.toml: own_window_cap is your choice of 30% (normal),
    80% (turbo) or 100% (as far as the limit allows) of a 5-hour window idle runs started.

    "Use the whole week" (whole_week_until, the user's request of 2026-12-05, for the days before the
    weekly reset) adds to max: no weekly pace line and a 98% weekly ceiling, until the weekly reset it
    was turned on in. Then it switches itself off and the cap goes back to the choice above."""
    settings = settings if isinstance(settings, dict) else {}
    choice, week = settings.get("own_window_cap"), whole_week_until(settings, now)
    if choice not in CAP_CHOICES and week is None:
        return cfg
    out = copy.deepcopy(cfg)
    q = out["quota"]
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
