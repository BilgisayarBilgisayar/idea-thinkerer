"""Who does each job: Claude or Gemini (NEXT-PLAN 6, item 5; the user's wish of 2026-12-14).

The user wants Gemini (agy) able to do the jobs Claude does, switchable per job: Claude, Gemini, or
"Gemini when Claude's quota is low". Claude's thinking jobs (Opus: plan, outline, brief, change,
guide, map, form) map to Gemini 4 Neon; its Sonnet jobs (steps, shared starts, the report) map to
Gemini 4 Hydrogen. The effort Claude's job has picks the Gemini model's level (agy names them
gemini-4-neon-high and so on).

Where a choice comes from, first match wins:
  1. the idea's page: lab\\<slug>\\players.json {job: choice}
  2. Settings: state\\settings.json "job_players" {job: choice}
  3. config.toml [players] {job: choice}
  4. Claude

Privacy (item 6): never Gemini for a strict-privacy idea or project, unless the user allows it for
that project in projects.toml (`allow_gemini = true`). Such a job then runs on Claude.

Pure functions, so every rule is unit-tested.
"""
from __future__ import annotations

import time
from pathlib import Path

from common import read_json, write_json
from config import player_limits
from decide import pace_line

CHOICES = {
    "claude": "Claude",
    "gemini": "Gemini",
    "low": "Gemini when Claude's quota is low",
    "balanced": "Whichever of Claude and Gemini is further behind its pace",
    "agy_claude": "Claude in Antigravity",
    "agy_claude_low": "Claude in Antigravity when Claude's quota is low",
}
# job -> (what the user sees, the lab phases it covers, "thinking" (Neon) or "steps" (Hydrogen)).
# Steps mirror Claude's: the hard thinking is done in the plan and the brief, so the code runs on the
# lighter model at high effort, and a step that failed once is retried on the strong one (Claude:
# Sonnet then Opus, the user's choice of 2026-12-03; Gemini: Hydrogen then Neon).
JOBS = {
    "plan": ("Planning (plan, outline, Gemini's review revised, brief groups)",
             ("plan", "outline", "council_revise", "group"), "thinking"),
    "brief": ("Briefs for each group of steps", ("brief",), "thinking"),
    "guide": ("The guide book and the looks", ("guide", "looks", "design"), "thinking"),
    "change": ("Answering your changes", ("change",), "thinking"),
    "map": ("Drawing a build's map", ("map",), "thinking"),
    "form": ("What a new app becomes", ("form",), "thinking"),
    "step": ("Build steps and their shared starts", ("step",), "steps"),
    "report": ("The final report", ("report",), "steps"),
}
PHASE_JOB = {phase: job for job, (_, phases, _) in JOBS.items() for phase in phases}
GEMINI_MODELS = {"thinking": "gemini-4-neon", "steps": "gemini-4-hydrogen", "check": "gemini-4-neon"}
# agy's Claude models (NEXT-PLAN 6.2): same model family, paid from agy's "Claude and GPT models" quota.
AGY_CLAUDE_MODELS = {"thinking": "claude-opus-5-5", "steps": "claude-sonnet-5-5"}
# agy's models come in these levels; Claude's "max" has no twin, so it gets the highest
LEVELS = {"low": "low", "medium": "medium", "high": "high", "xhigh": "xhigh", "max": "xhigh"}
AGY_CLAUDE_LEVELS = {"low": "low", "medium": "medium", "high": "high", "xhigh": "high", "max": "high"}
FILE = "players.json"          # an idea's own choices, written by its page


def job_of(phase: str) -> str | None:
    """The job a lab phase belongs to, or None for work that always stays on Claude for now
    (audits, verify) or is always Gemini's (the plan review, the final check)."""
    return PHASE_JOB.get(phase)


def valid(choice) -> str | None:
    return choice if choice in CHOICES else None


def idea_choices(item_dir: Path | None) -> dict:
    data = read_json(item_dir / FILE, {}) if item_dir else {}
    return {j: c for j, c in data.items() if j in JOBS and valid(c)} if isinstance(data, dict) else {}


def set_idea_choice(item_dir: Path, job: str, choice: str | None) -> None:
    """The idea page's switch. None (or "") goes back to Settings' choice."""
    if job not in JOBS:
        raise ValueError(f"unknown job {job!r}")
    data = idea_choices(item_dir)
    if valid(choice):
        data[job] = choice
    else:
        data.pop(job, None)
    write_json(item_dir / FILE, data)


def settings_choices(settings: dict | None) -> dict:
    data = settings.get("job_players") if isinstance(settings, dict) else None
    return {j: c for j, c in data.items() if j in JOBS and valid(c)} if isinstance(data, dict) else {}


def config_choices(cfg: dict) -> dict:
    data = cfg.get("players") if isinstance(cfg.get("players"), dict) else {}
    return {j: c for j, c in data.items() if j in JOBS and valid(c)}


def choice(job: str, cfg: dict, settings: dict | None = None, item_dir: Path | None = None) -> tuple[str, str]:
    """(choice, where it came from: "idea", "settings", "config" or "default")."""
    for where, found in (("idea", idea_choices(item_dir)), ("settings", settings_choices(settings)),
                         ("config", config_choices(cfg))):
        if job in found:
            return found[job], where
    return "claude", "default"


def claude_low(reading, cfg: dict, now: float | None = None) -> str | None:
    """Why Claude's quota counts as low right now, or None. Low means a run of Claude's would wait for
    quota: the week at or above its pace line (or ceiling), or the 5-hour window at or above the
    wrap-up point. No reading: not low (Claude's own gates decide then)."""
    now = time.time() if now is None else now
    q = cfg["quota"]
    seven = getattr(reading, "seven_day", None)
    if seven and seven.resets_at > now:
        if seven.util >= q["weekly_ceiling"]:
            return f"Claude's week is at {seven.util:g}%, its ceiling"
        pace = pace_line(q, seven.resets_at, now)
        if seven.util >= pace:
            return f"Claude's week is at {seven.util:g}%, above its pace line ({pace:.0f}%)"
    five = getattr(reading, "five_hour", None)
    if five and five.resets_at > now and five.util >= q["wrap_up_at"]:
        return f"Claude's 5-hour window is at {five.util:g}%"
    return None


def _behind(used: float, resets_at: float, lim: dict, now: float) -> float | None:
    """How many points a week's usage is below its pace line (negative: ahead of it)."""
    if not resets_at or resets_at <= now:
        return None
    return pace_line(lim, resets_at, now) - used


def balanced_pick(reading, gemini_reading: dict | None, cfg: dict, settings: dict | None,
                  now: float) -> tuple[str, str]:
    """NEXT-PLAN 6.10: the job goes to whichever of Claude and Gemini is further below its own pace
    line, so both weeks end near their ceilings together. Gemini only with a reading that shows room
    (its 5-hour limit not reached); without Claude's reading, Claude's own gates decide."""
    seven = getattr(reading, "seven_day", None)
    c = _behind(seven.util, seven.resets_at, cfg["quota"], now) if seven else None
    if not isinstance(gemini_reading, dict):
        return "claude", ""
    g_lim = player_limits(cfg, settings, "gemini", now)
    five = gemini_reading.get("five_hour") or {}
    if five.get("started") and float(five.get("resets_at") or 0) > now and float(five.get("used", 0)) >= g_lim["five_hour_cap"]:
        return "claude", ""
    week = gemini_reading.get("weekly") or {}
    if week.get("started"):
        g = _behind(float(week.get("used", 0)), float(week.get("resets_at") or 0), g_lim, now)
    else:
        g = float(g_lim["weekly_ceiling"])            # a week not started yet: all of it is left
    if g is None or g <= 0:
        return "claude", ""
    if c is None or g > c:
        return "gemini", (f"Gemini's week is {g:.0f} points behind its pace line"
                          + (f", Claude's {c:.0f}" if c is not None else ""))
    return "claude", ""


def gemini_allowed(privacy: str, project: dict | None) -> bool:
    """Item 6: strict privacy keeps a job on Claude, unless projects.toml allows Gemini for it."""
    return privacy != "strict" or bool(project and project.get("allow_gemini") is True)


def pick(job: str | None, cfg: dict, settings: dict | None, item_dir: Path | None, reading,
         privacy: str = "normal", project: dict | None = None, now: float | None = None,
         gemini_reading: dict | None = None) -> tuple[str, str]:
    """("claude", "gemini", or "agy_claude", why) for one job."""
    if job is None:
        return "claude", ""
    c, where = choice(job, cfg, settings, item_dir)
    if c == "claude":
        return "claude", ""
    if not gemini_allowed(privacy, project):
        return "claude", "strict privacy keeps it on Claude"
    if c == "balanced":
        return balanced_pick(reading, gemini_reading, cfg, settings, time.time() if now is None else now)
    if c == "gemini":
        return "gemini", f"Gemini does {job} ({where}'s choice)"
    if c == "agy_claude":
        return "agy_claude", f"Claude in Antigravity does {job} ({where}'s choice)"
    low = claude_low(reading, cfg, now)
    if not low:
        return "claude", ""
    if c == "agy_claude_low":
        return "agy_claude", f"Claude in Antigravity does {job}: {low}"
    return "gemini", f"Gemini does {job}: {low}"


DEFAULT_GEMINI_EFFORT = {
    "plan": "high", "brief": "high", "guide": "medium", "change": "medium",
    "map": "medium", "form": "medium", "step": "high", "report": "low",    # step: high since 2026-12-16
    "final_check_full": "high", "final_check_light": "medium", "unstuck": "medium", "check": "high",
}


def gemini_effort(cfg: dict, job: str | None, fallback: str | None = None, key: str | None = None) -> str:
    """Default effort level for a Gemini job (2026-12-15: avoid xhigh so Gemini's week lasts)."""
    table = {**DEFAULT_GEMINI_EFFORT, **(cfg.get("gemini_effort") or {})}
    if key and key in table:
        return table[key]
    if job and job in table:
        return table[job]
    return "medium" if (fallback or "") in ("", "xhigh", "max") else str(fallback)


def gemini_model(cfg: dict, job: str | None, effort: str | None, kind: str | None = None) -> str:
    """agy's Gemini model for a job: Neon for thinking jobs, Hydrogen for steps, at the effort's level."""
    models = {**GEMINI_MODELS, **(cfg.get("gemini_models") or {})}
    kind = kind or (JOBS[job][2] if job in JOBS else "thinking")
    return f"{models.get(kind, GEMINI_MODELS['thinking'])}-{LEVELS.get(effort or 'high', 'high')}"


def agy_model(cfg: dict, player: str, job: str | None, effort: str | None, kind: str | None = None,
              retry: bool = False) -> str:
    """The agy model for either Gemini or Claude-in-Antigravity (NEXT-PLAN 6.2/6.5). retry: a step
    that already failed once moves up to the strong model, as Claude's steps go from Sonnet to Opus."""
    if retry and job == "step" and not kind:
        kind = "thinking"
    if player == "agy_claude":
        kind = kind or (JOBS[job][2] if job in JOBS else "thinking")
        base = AGY_CLAUDE_MODELS.get(kind, AGY_CLAUDE_MODELS["thinking"])
        return f"{base}-{AGY_CLAUDE_LEVELS.get(effort or 'high', 'high')}"
    return gemini_model(cfg, job, effort, kind=kind)
