"""The gates: should an idle run start now, and which task (SPEC 4.3, 5.2, 5.3; G3 brief, step 17). Model: v1's
`decide.py` (`Task`, `Decision`, `Snapshot`, `decide`) and `idle_runner.decision_to_dict` / `decision_from_dict`.

`decide` is pure: it takes the snapshot (which carries `now`) and the config, and reads no file, clock or
environment. The sentences of every reason are v1's, word for word, since the shadow comparison of SPEC 10 compares
them; the only new ones are Run now's two bypasses. This is the first part of the module: the lock, PAUSE, the
5-hour window, the time gates, the user's activity, the wrap-up point, the stale reading's probe, the 7-day gates and
the task that fits. Step 18 adds what happens with no active window, the chat probe and the rest.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from . import quota
from .quota import minutes as minutes
from .usage import Reading

WINDOW = 5 * 3600
ACTIONS = ("skip", "probe", "run")


@dataclass
class Task:
    kind: str                     # v1's task kinds (__main__.TASK_KINDS), or "reply"
    title: str
    cost: float                   # % of a 5-hour window
    band: int = 0                 # SPEC 5.3's band, 1-12
    target: str = ""              # what --target names
    app: str | None = None
    work: str | None = None
    phase: str | None = None      # the Phase's name (step 20)
    step: int = 0
    privacy: str = "normal"       # "normal" or "strict": from the flow's rules
    keep_going: bool = False      # a "build the whole project" item
    last_at: float = 0.0          # its work's last run, for taking turns
    player: str = "claude"        # "claude", "gemini", "agy_claude" or "skip" (step 21)
    player_why: str = ""
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class Decision:
    action: str                   # "skip", "probe" or "run"
    reasons: list[str]
    task: Task | None = None
    bypassed: list[str] = field(default_factory=list)
    starts_window: bool = False


@dataclass
class Snapshot:
    now: float
    reading: Reading | None
    heartbeat: float | None       # the user's last Claude Code activity
    tasks: list[Task]
    paused: bool = False
    locked: bool = False
    probed: bool = False
    force: bool = False
    keep_going: bool = False
    may_start_window: bool = False
    own_window: bool = False
    run_now: bool = False


def _prefix(s: Snapshot) -> str:
    """What a bypassed gate's name starts with: v1's "whole project: " for a keep-going build, "Run now: " for Run
    now; neither when the run is forced (a forced run bypasses the gate under its own name)."""
    if s.force:
        return ""
    if s.keep_going:
        return "whole project: "
    return "Run now: " if s.run_now else ""


def decide(s: Snapshot, cfg: Mapping[str, Any]) -> Decision:
    """The gates, in v1's order. A skip names the gate that stopped it; a run names the first task that fits under the
    headroom and every gate a forced, keep-going or Run now pass went through."""
    q = cfg["quota"]
    bypassed: list[str] = []
    relaxed = s.force or s.keep_going or s.run_now     # the spend-zone and user-active gates don't apply
    why = _prefix(s)

    def skip(reason: str) -> Decision:
        return Decision("skip", [reason], bypassed=bypassed)

    if s.locked:                                                                         # Q013
        return skip("another idle run is in progress")
    if s.paused:
        return skip("the PAUSE file exists")

    # 1. Is a 5-hour window active? Idle runs never start one (step 18 adds the probes and the switch).
    five = s.reading.five_hour if s.reading else None
    if s.reading is None or five is None or five.resets_at <= s.now:
        return skip("no active 5-hour window (idle runs never start one)")

    # 2. Time gates.
    left = five.resets_at - s.now
    if left < q["min_minutes_left"] * 60:                                                # Q015
        return skip(f"the 5-hour window resets in {minutes(left)}, too close to start a run")
    if left > q["spend_zone_minutes"] * 60:                                              # Q014
        if not relaxed:
            return skip(f"the 5-hour window resets in {minutes(left)}; runs start "
                        f"{q['spend_zone_minutes']} min before the reset")
        bypassed.append(why + "spend zone")

    # 3. Stay out of the user's way.
    if s.heartbeat and s.now - s.heartbeat < q["user_idle_minutes"] * 60:                # Q016
        if not relaxed:
            return skip(f"you used Claude Code {minutes(s.now - s.heartbeat)} ago")
        bypassed.append(why + "you are active")

    # 4. Usage. Within a window usage only grows, so an old reading that is already too high is enough. In a window
    #    idle runs started themselves, they stop at own_window_cap (a forced run is the user asking, so it keeps the
    #    usual wrap-up point).
    limit, limit_name = q["wrap_up_at"], "wrap-up point"
    if s.own_window and not s.force:
        limit, limit_name = q["own_window_cap"], "cap for a window idle runs started"
    if five.util >= limit:
        return skip(f"5-hour usage is {five.util:g}%, at or above the {limit_name} ({limit}%)")
    if five.status == "rejected":                                                        # Q018
        return skip("the 5-hour limit is reached")
    if s.reading.at < s.now - q["probe_max_age_minutes"] * 60 and not s.probed:          # Q017
        return Decision("probe", [f"the usage reading is {minutes(s.now - s.reading.at)} old"], bypassed=bypassed)

    seven = s.reading.seven_day
    if seven is None:                                                                    # Q027
        return skip("no 7-day reading, so weekly pacing can't be checked")
    if seven.util >= q["weekly_ceiling"]:                                                # Q021
        return skip(f"7-day usage is {seven.util:g}%, at or above the ceiling ({q['weekly_ceiling']}%)")
    pace = quota.pace_line(q, seven.resets_at, s.now)       # the ceiling itself while "the whole week" is on
    if seven.util >= pace:                                                               # Q020
        if not s.force:
            return skip(f"7-day usage is {seven.util:g}%, above the pace line ({pace:.0f}% at this "
                        "point in the week)")
        bypassed.append("weekly pace")

    # 5. Pick the first task that fits before the wrap-up point (or the cap).
    headroom = limit - five.util
    if not s.tasks:                                                                      # Q028
        return skip("nothing to do")
    for task in s.tasks:                                                                 # Q019
        if task.cost <= headroom:
            reasons = [f"5-hour usage {five.util:g}% (resets in {minutes(left)}), 7-day "
                       f"{seven.util:g}% ({quota.pace_name(q)} {pace:.0f}%), headroom {headroom:g}%",
                       f"{task.kind}: {task.title} (about {task.cost:g}%)"]            # Q012
            return Decision("run", reasons, task, bypassed)
    cheapest = min(t.cost for t in s.tasks)
    return skip(f"headroom {headroom:g}% is less than the cheapest task ({cheapest:g}%)")


# ---- state\last_decision.json ------------------------------------------------------------------

def to_dict(d: Decision) -> dict[str, Any]:
    """v1's shape (action, reasons, task, bypassed, starts_window) with the task's kind, title, cost, target, app, work
    and phase."""
    task = None
    if d.task is not None:
        t = d.task
        task = {"kind": t.kind, "title": t.title, "cost": t.cost, "target": t.target, "app": t.app, "work": t.work,
                "phase": t.phase}
    return {"action": d.action, "reasons": list(d.reasons), "task": task, "bypassed": list(d.bypassed),
            "starts_window": d.starts_window}


def _texts(value: Any) -> list[str] | None:
    return list(value) if isinstance(value, list) and all(isinstance(x, str) for x in value) else None


def _optional_text(value: Any) -> tuple[bool, str | None]:
    """(is it acceptable, the text or None)."""
    return (value is None or isinstance(value, str)), value


def _task_from_dict(d: Any) -> Task | None:
    if not isinstance(d, dict):
        return None
    kind, title, cost = d.get("kind"), d.get("title"), d.get("cost")
    if not isinstance(kind, str) or not isinstance(title, str):
        return None
    if isinstance(cost, bool) or not isinstance(cost, (int, float)) or not math.isfinite(cost):
        return None
    target = d.get("target", "")
    parts = [_optional_text(d.get(k)) for k in ("app", "work", "phase")]
    if not isinstance(target, str) or not all(ok for ok, _ in parts):
        return None
    return Task(kind, title, float(cost), target=target, app=parts[0][1], work=parts[1][1], phase=parts[2][1])


def from_dict(d: Any) -> Decision | None:
    """A decision from `last_decision.json`, or None for anything it can't read: not a dict, an unknown action, reasons
    that aren't a list of texts, a task with a missing kind or title or a cost that isn't a finite non-bool number, or
    bypassed or starts_window of the wrong type. A task that v1 saved as its title only reads as no task."""
    if not isinstance(d, dict) or d.get("action") not in ACTIONS:
        return None
    reasons, bypassed = _texts(d.get("reasons")), _texts(d.get("bypassed", []))
    starts = d.get("starts_window", False)
    if reasons is None or bypassed is None or not isinstance(starts, bool):
        return None
    raw = d.get("task")
    task = None
    if isinstance(raw, dict):
        task = _task_from_dict(raw)
        if task is None:
            return None
    elif raw is not None and not isinstance(raw, str):
        return None
    return Decision(d["action"], reasons, task, bypassed, starts)
