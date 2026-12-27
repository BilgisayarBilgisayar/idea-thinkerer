"""The config: defaults, the user's config.toml merged over them, and one rule per kind of limit.

`clamp` is the only code in v2 that decides whether a limit's value is acceptable (finding 12): the
file's values go through it here, and the settings overlay (step 15) goes through it too.
The cap and ceiling rules are v1's (runner\\config.py: whole, cap_value, week_value, CAP_TOP).
"""
from __future__ import annotations

import copy
import math
import tomllib
from collections.abc import Container
from pathlib import Path
from typing import Any

CAP_MIN = 10        # a window cap or weekly ceiling is any whole number from here (v1)
CAP_TOP = 97        # "100%": runs still wrap up here, so they end cleanly before the limit
WEEK_TOP = 98       # the highest weekly ceiling: runs stop here, before the limit

MODELS = ("haiku", "sonnet", "opus")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
PLAYERS = ("claude", "gemini", "low", "balanced", "agy_claude", "agy_claude_low")   # the last two hidden (D17)
PERIODS = ("day", "night")
DROPPED = {("costs", "outline"), ("costs", "group"), ("costs", "council_revise")}   # D1, D6


def _limits() -> dict[tuple[str, str], str]:
    table: dict[tuple[str, str], str] = {}

    def add(section: str, kind: str, keys: str) -> None:
        for key in keys.split():
            table[section, key] = kind

    add("quota", "minutes", "spend_zone_minutes min_minutes_left wrap_up_minutes_before_reset "
        "kill_minutes_before_reset user_idle_minutes probe_max_age_minutes chat_probe_minutes")
    add("quota", "percent", "wrap_up_at hard_stop_at")
    add("quota", "week_ceiling", "weekly_ceiling")
    add("quota", "window_cap", "own_window_cap")
    add("quota", "switch", "weekly_pace")
    add("quota", "period", "period")
    add("runs", "minutes", "max_run_minutes wrap_up_grace_minutes base_idle_minutes")
    add("runs", "positive_count", "max_runs_per_trigger max_active_items max_attempts")
    add("runs", "count", "max_open_proposals claude_suggestions_per_week max_alternatives_per_step "
        "max_thinking_tokens")
    add("runs", "switch", "run_on_battery base_conversation")
    add("runs", "days", "keep_logs_days")
    add("runs", "hours", "base_keep_warm_hours")
    add("runs", "text", "apps_home")
    add("runs", "minutes", "gate_minutes")
    add("privacy", "texts", "names")
    add("wishes", "count_to_9", "guesses")
    add("models", "model", "proposal plan brief guide execute execute_retry audit map change manual form trial "
        "probe check taste looks reply guess lineup pretend learn")
    add("effort", "effort", "proposal plan brief guide execute audit map change manual form check taste trial "
        "looks reply guess lineup pretend learn")
    add("costs", "cost", "propose revise suggest plan brief brief_per_extra_step check taste guide change "
        "step report final_fix unstuck audit audit_setup audit_verify map manual form looks design reply "
        "guess lineup pretend learn trial group_check group_fix fix_check")
    add("change", "window_percent", "ask_above")
    add("requests", "cost", "small_up_to max_cost")
    add("requests", "positive_count", "per_run")
    add("audits", "days", "verify_days")
    add("audits", "positive_count", "verify_units_per_run")
    add("ubuntu", "text", "distro")
    add("ubuntu", "switch", "build_steps")
    add("players", "player", "plan brief guide change map form step report")
    add("gemini_models", "gemini_model", "thinking steps check")
    add("gemini_effort", "effort", "plan brief guide change map form step report final_check_full "
        "final_check_light unstuck check")
    add("replies", "positive_count", "per_window")
    add("replies", "week_percent", "past_pace")
    add("replies", "positive_number", "window_per_week_percent")
    add("learn", "switch", "chats use")
    add("learn", "texts", "never")
    return table


LIMITS: dict[tuple[str, str], str] = _limits()


class Config(dict[str, Any]):
    """The merged config. `.problems` lists what was wrong with the user's file, one line each."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.problems: list[str] = []


def whole(value: Any, low: int, high: int) -> int | None:
    """value as a whole number in [low, high], or None (bools and fractions are refused).
    v1's parser: 80, "80", "80%" and 80.0 are all 80."""
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.strip().rstrip("%").strip()
        if not value.isdigit():
            return None
        value = int(value)
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        value = int(value)
    return value if isinstance(value, int) and low <= value <= high else None


def _number(value: Any, low: float, high: float | None = None) -> int | float | None:
    """value if it is a finite number (not a bool) in [low, high]."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value < low or (high is not None and value > high):
        return None
    return value


def _count(value: Any, low: int) -> int | None:
    """value as a whole number >= low (an integral float becomes an int); strings are refused."""
    if isinstance(value, str):
        return None
    got = _number(value, low)
    if got is None or int(got) != got:
        return None
    return int(got)


def _choice(value: Any, options: Container[str]) -> str | None:
    return value if isinstance(value, str) and value in options else None


def clamp(kind: str, value: Any) -> Any:
    """What `value` becomes under the rule `kind`, or None when it isn't acceptable (the caller then
    uses the default). Numeric kinds refuse bools and non-finite numbers."""
    if kind == "window_cap":
        got = whole(value, CAP_MIN, 100)
        return None if got is None else min(got, CAP_TOP)
    if kind == "week_ceiling":
        return whole(value, CAP_MIN, WEEK_TOP)
    if kind == "percent":
        return _number(value, 0, 99)
    if kind == "window_percent":
        return _number(value, 0, 1000)
    if kind == "week_percent":
        return _number(value, 0, 100)
    if kind == "positive_number":
        number = _number(value, 0, 100)
        return None if number == 0 else number
    if kind in ("minutes", "hours", "days", "cost"):
        return _number(value, 0)
    if kind == "count":
        return _count(value, 0)
    if kind == "positive_count":
        return _count(value, 1)
    if kind == "count_to_9":
        got = _count(value, 0)
        return got if got is not None and got <= 9 else None
    if kind == "period":
        return _choice(value, PERIODS)
    if kind == "model":
        if isinstance(value, str) and (value in MODELS or value.startswith("claude-")):
            return value
        return None
    if kind == "effort":
        return _choice(value, EFFORTS)
    if kind == "player":
        return _choice(value, PLAYERS)
    if kind == "gemini_model":
        return value if isinstance(value, str) and value.startswith("gemini-") else None
    if kind == "switch":
        return value if isinstance(value, bool) else None
    if kind == "text":
        return value if isinstance(value, str) else None
    if kind == "texts":
        return list(value) if isinstance(value, list) and all(isinstance(x, str) for x in value) else None
    return None


def _read_toml(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    """(dict, None) from a TOML file, (None, None) if it isn't there, (None, reason) if it is broken."""
    try:
        with open(path, "rb") as f:
            return tomllib.load(f), None
    except FileNotFoundError:
        return None, None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError, OSError) as err:
        return None, f"{type(err).__name__}: {err}"


def _show(value: Any) -> str:
    return repr(value) if isinstance(value, str) else str(value)


def load(data: Path | None, code: Path) -> Config:
    """<code>\\config.default.toml with <data>\\config.toml merged over it, section by section and key by
    key. Never raises for a bad user file: each bad thing is a line in .problems and the default holds."""
    defaults, _ = _read_toml(Path(code) / "config.default.toml")
    if defaults is None:
        raise FileNotFoundError("config.default.toml is missing or broken")
    cfg = Config(copy.deepcopy(defaults))
    user, why = _read_toml(Path(data) / "config.toml") if data is not None else (None, None)
    if why:
        cfg.problems.append(f"config.toml is not valid TOML ({why}); using the defaults")
    for section, table in (user or {}).items():
        if section not in defaults:
            cfg[section] = copy.deepcopy(table)
            cfg.problems.append(f"`[{section}]` is not a known section; kept as it is")
        elif not isinstance(table, dict):
            cfg.problems.append(f"`{section} = {_show(table)}` should be a table [{section}]; "
                                f"using the default section")
        else:
            _merge_section(cfg, section, table)
    _fix_stops(cfg)
    return cfg


def _merge_section(cfg: Config, section: str, table: dict[str, Any]) -> None:
    for key, value in table.items():
        if (section, key) in DROPPED:
            cfg.problems.append(f"`[{section}] {key}` is no longer used (D1, D6)")
        elif (section, key) not in LIMITS:
            cfg[section][key] = copy.deepcopy(value)
            cfg.problems.append(f"`[{section}] {key}` is not a known setting; kept as it is")
        else:
            got = clamp(LIMITS[section, key], value)
            if got is None:
                cfg.problems.append(f"`[{section}] {key} = {_show(value)}` is out of range; "
                                    f"using {_show(cfg[section][key])}")
            else:
                cfg[section][key] = got


def _fix_stops(cfg: Config) -> None:
    quota = cfg["quota"]
    if quota["hard_stop_at"] < quota["wrap_up_at"]:
        quota["hard_stop_at"] = min(quota["wrap_up_at"] + 3, 99)
        cfg.problems.append(f"`[quota] hard_stop_at` is below wrap_up_at; using {quota['hard_stop_at']}")
