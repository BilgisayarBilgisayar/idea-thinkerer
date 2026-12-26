"""STATUS.md: what needs the user, usage, the last decision and the recent runs (SPEC 5.1 part 6, 7; G3 brief, step 28).
Model: v1's `status.render` and `idle_runner.status_problems`, `write_status` and the crash notice of `main`.

The engine writes the parts it knows (the reading, the decision with its reasons and bypasses, the last runs, the problems of
the pass); the flows' parts (approved work, projects, proposals, inbox) come in as `sections`, already made. `render` reads
`runs.json` and `attempts.json` and nothing else; every fact about the PC (Ubuntu, `claude.exe`) comes in as a parameter, so
a page and a test can give their own. No prompt text goes into the file: a run's title is cut at 60 characters as v1 cuts it,
with line breaks and table bars made harmless.
"""
from __future__ import annotations

import math
import re
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import Config
from ..store import files, runs, state
from . import quota, wsl
from .decide import Decision
from .usage import Reading

if TYPE_CHECKING:
    from ..context import Context

STATUS = "STATUS.md"
TITLE_WIDTH = 60                    # a run's title in the table (v1)
RECENT = 10                         # runs in the table (v1)
NO_CLAUDE = "No `claude.exe` found under `.vscode\\extensions`. Is the VS Code extension installed?"   # v1's


def _local(stamp: Any, fmt: str = "%Y-%m-%d %H:%M") -> str:
    """v1's `local`: "-" for no time, else the local time; a time that can't be shown is "-" too."""
    if isinstance(stamp, bool) or not isinstance(stamp, (int, float)) or not stamp or not math.isfinite(stamp):
        return "-"
    try:
        return time.strftime(fmt, time.localtime(stamp))
    except (OverflowError, OSError, ValueError):
        return "-"


def _cell(text: Any) -> str:
    """One table cell: a single line, with the bar that would end the cell escaped."""
    return re.sub(r"\s+", " ", str(text)).replace("|", "\\|")


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


# ---- what needs the user -------------------------------------------------------------------------------

def ubuntu_problem(cfg: Mapping[str, Any], ubuntu: Mapping[str, Any] | None) -> str | None:
    """While build steps are meant to run in Ubuntu (SPEC 6) but it isn't ready, they wait (E48): say why and what to do.
    `ubuntu` is the last check (`wsl.cached`); nothing is started here. A new sentence: v1's said the steps ran without
    commands, which v2 no longer does."""
    table = cfg.get("ubuntu")
    if not isinstance(table, Mapping) or table.get("build_steps") is not True:
        return None
    if not ubuntu or ubuntu.get("ready") is True:
        return None
    raw = ubuntu.get("why")
    why = raw if isinstance(raw, str) and raw else "it hasn't been checked yet"
    fix = wsl.LOGIN_HELP if "log" in why else "Tell Claude in a chat session what this says."
    return f"Build steps wait because Ubuntu isn't ready: {why}. {fix}"


def problems(ctx: Context, cfg: Config, found: Sequence[str], *, ubuntu: Mapping[str, Any] | None,
             claude_found: bool, heartbeat: str | None = None) -> list[str]:
    """The alerts and health problems for "Needs you", alerts first (v1's `status_problems`): the alerts of `meta.json`, the
    pass's own `found` (a failed probe, an upkeep that raised), Ubuntu, a broken activity hook (`heartbeat`: the sentence of
    `activity.heartbeat_problem`, Z18), a missing `claude.exe`, and a last run that failed to start."""
    out = [f"**Alert:** {a}" for a in state.alerts(ctx)] + list(found)
    ubuntu_line = ubuntu_problem(cfg, ubuntu)
    if ubuntu_line:
        out.append(ubuntu_line)
    if heartbeat:
        out.append(heartbeat)
    if not claude_found:
        out.append(NO_CLAUDE)
    last = runs.load(ctx)[-1:]
    stop = last[0].get("stop") if last else None
    if isinstance(stop, str) and stop.startswith("error"):
        out.append(f"The last run failed to start: {stop}")
    return out


def _attempt_lines(ctx: Context, cfg: Config) -> list[str]:
    limit = cfg["runs"]["max_attempts"]
    lines = []
    for key, n in runs.attempts(ctx).items():
        if n >= limit and runs.holds_up(key):
            kind, _, what = key.partition(":")
            if said := runs.failed_words(key, n):
                said += ". It is"
            else:
                said = f"The {kind} task for \"{what[:80]}\" failed {n} times and is"
            lines.append(f"{said} skipped until you look at it (see the latest log in `logs\\`).")
    return lines


# ---- the page ------------------------------------------------------------------------------------------

def _usage(cfg: Config, reading: Reading | None, now: float) -> list[str]:
    if reading is None:
        return ["No reading yet."]
    q = cfg["quota"]
    out: list[str] = []
    five, seven = reading.five_hour, reading.seven_day
    if five:
        when = (f"resets {_local(five.resets_at, '%H:%M')}, in {quota.minutes(five.resets_at - now)}"
                if five.resets_at > now else f"window ended {_local(five.resets_at, '%H:%M')}")
        out.append(f"- 5-hour window: **{five.util:g}%** used ({when})")
    if seven:
        out.append(f"- 7-day window: **{seven.util:g}%** used (resets {_local(seven.resets_at, '%a %H:%M')}; "
                   f"{quota.pace_name(q)} now {quota.pace_line(q, seven.resets_at, now):.0f}%)")
    out.append(f"- Reading taken {_local(reading.at, '%H:%M')} ({reading.source}).")
    return out


def _runs_table(ctx: Context, recent: list[dict[str, Any]]) -> list[str]:
    if not recent:
        return ["None yet."]
    out = ["| Started | Task | Result | 5-hour usage | Log |", "|---|---|---|---|---|"]
    root = str(ctx.data) + "\\"
    for r in reversed(recent):
        before, after = _number(r.get("usage_before")), _number(r.get("usage_after"))
        used = f"{before:g}% → {after:g}%" if before is not None and after is not None else "-"
        result = ("ok" if r.get("ok") is True else "FAILED") + f" ({r.get('stop', '')})"
        log = str(r.get("log") or "").replace(root, "")
        out.append(f"| {_local(r.get('started'))} | {_cell(r.get('kind', ''))}: {_cell(str(r.get('title', ''))[:TITLE_WIDTH])} "
                   f"| {_cell(result)} | {used} | `{_cell(log)}` |")
    return out


def render(ctx: Context, cfg: Config, reading: Reading | None, decision: Decision | None, problems: list[str],
           paused: bool, sections: list[str]) -> str:
    """Z06: v1's STATUS.md for what the engine knows, then the flows' `sections` as they are given. Needs you comes first:
    the problems, then each task that failed its tries. The time is `ctx.clock()`."""
    now = ctx.clock()
    recent = runs.load(ctx)[-RECENT:]
    out = ["# Idle scheduler status", "",
           f"Updated {_local(now)}." + (" **Paused:** delete the `PAUSE` file to resume." if paused else ""),
           "", "## Needs you", ""]
    needs = list(problems) + _attempt_lines(ctx, cfg)
    ubuntu_on = isinstance(cfg.get("ubuntu"), Mapping) and cfg["ubuntu"].get("build_steps") is True
    if not ubuntu_on and any(r.get("sandbox_enabled") is True for r in recent[-5:]):
        needs.append("Claude Code now reports a working sandbox. Allowing a shell in idle runs is "
                     "your decision (SPEC.md section 6).")
    out += [f"- {n}" for n in needs] or ["Nothing."]
    out += ["", "## Usage", ""] + _usage(cfg, reading, now)
    out += ["", "## Last decision", ""]
    if decision:
        line = f"**{decision.action}**: " + "; ".join(decision.reasons)
        if decision.bypassed:
            line += f" (manual run, bypassed: {', '.join(decision.bypassed)})"
        out.append(line)
    else:
        out.append("None yet.")
    out += ["", "## Recent runs", ""] + _runs_table(ctx, recent)
    for section in sections:
        out += ["", section.strip("\n")]
    return "\n".join(out) + "\n"


def write(ctx: Context, text: str) -> None:
    """`<data>\\STATUS.md`, UTF-8, as it is given (an atomic write)."""
    files.write_text(ctx.data / STATUS, text)


def crash_notice(ctx: Context, trace: Path | str, now: float) -> None:
    """Z16: v1's notice above what STATUS.md held (the notice alone when there was none)."""
    path = ctx.data / STATUS
    old = files.read_text(path, "") or ""
    notice = f"> **The scheduler crashed at {_local(now)}.** Traceback: `{trace}`\n\n"
    files.write_text(path, notice + old)
