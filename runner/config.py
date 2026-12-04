"""Load config.toml and projects.toml on top of built-in defaults."""
from __future__ import annotations

import copy
import tomllib
from pathlib import Path

from common import ROOT

DEFAULTS = {
    "quota": {
        "spend_zone_minutes": 60, "min_minutes_left": 12, "wrap_up_minutes_before_reset": 10,
        "kill_minutes_before_reset": 3, "wrap_up_at": 85, "hard_stop_at": 88,
        "weekly_ceiling": 90, "user_idle_minutes": 20, "probe_max_age_minutes": 15,
        "own_window_cap": 30,      # % of a 5-hour window idle runs may use in a window they started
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
    "costs": {"propose": 4, "revise": 3, "suggest": 4, "plan": 6, "outline": 5, "brief": 4,
              "council_revise": 6, "step": 10, "report": 3, "audit": 3, "audit_setup": 10},
}


CAP_CHOICES = (30, 80, 100)     # the UI's choice for windows idle runs started (state\settings.json)
CAP_TOP = 97                     # "100%": runs still wrap up here, so they end cleanly before the limit


def apply_settings(cfg: dict, settings: dict | None) -> dict:
    """The web UI's switches on top of config.toml: own_window_cap is your choice of 30% (normal),
    80% (turbo) or 100% (as far as the limit allows) of a 5-hour window idle runs started."""
    choice = (settings or {}).get("own_window_cap") if isinstance(settings, dict) else None
    if choice not in CAP_CHOICES:
        return cfg
    out = copy.deepcopy(cfg)
    out["quota"]["own_window_cap"] = min(int(choice), CAP_TOP)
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
