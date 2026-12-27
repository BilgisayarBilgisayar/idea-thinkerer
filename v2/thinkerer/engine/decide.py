"""The gates: should an idle run start now, and which task (SPEC 4.3, 5.2, 5.3; G3 brief, step 17). Model: v1's
`decide.py` (`Task`, `Decision`, `Snapshot`, `decide`) and `idle_runner.decision_to_dict` / `decision_from_dict`.

`decide` is pure: it takes the snapshot (which carries `now`) and the config, and reads no file, clock or
environment. The sentences of every reason are v1's, word for word, since the shadow comparison of SPEC 10 compares
them; the only new ones are Run now's two bypasses. First part (step 17): the lock, PAUSE, the 5-hour window, the
time gates, the user's activity, the wrap-up point, the stale reading's probe, the 7-day gates and the task that fits.
Second part (step 18): what happens with no active window (the probe that reads a window the user's activity opened, the
probe that starts one for a whole-project build), the chat probe, `decide_all`'s second chance for whole-project builds,
and the jobs of other players (Gemini, agy's Claude group), which leave Claude's gates.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from . import quota
from .quota import minutes as minutes
from .usage import Reading, Window

# v1's 14 main-queue kinds, names unchanged, so "Do it now" and the side-by-side comparison keep matching; then v2's
# `wishes`.
TASK_KINDS = ("revise", "execute", "project_change", "project_looks", "requests", "manual", "taste",
              "propose", "audit", "audit_propose", "audit_setup", "map", "audit_verify", "suggest",
              "wishes", "learn")
WINDOW = 5 * 3600
ACTIONS = ("skip", "probe", "run")
CHAT_PROBE_SLACK = 120        # checks come every 15 minutes, so a reading 2 minutes short of due counts as due
OTHER_PLAYERS = ("gemini", "agy_claude")
NO_WINDOW = "no active 5-hour window (idle runs never start one)"
ACTIVE_PROBE = ("you used Claude Code after the last known reset, so a window is active; "
                "probing for its reset time")


@dataclass
class Task:
    kind: str                     # v1's task kinds (TASK_KINDS), or "reply"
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
    player: str = "claude"        # "claude", "gemini", "agy_claude", or "skip" or "owe" for a check not made now
    player_why: str = ""
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class Decision:
    action: str                   # "skip", "probe" or "run"
    reasons: list[str]
    task: Task | None = None
    bypassed: list[str] = field(default_factory=list)
    starts_window: bool = False
    one_task: bool = False         # a skip about this one task: the pass goes on with the others (E48)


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


def _no_window(s: Snapshot, q: Mapping[str, Any], five: Window | None, bypassed: list[str]) -> Decision:
    """No active 5-hour window: the probe that reads a window the user's activity opened (Q007, Q009, Q010), the probe
    that starts one for a whole-project build (Q005), or a skip (Q008). Never a run."""
    last_reset = five.resets_at if five else None
    # Activity after the last known reset means the user's window is active, unless that activity is more than 5 hours
    # old: its window has ended too, and a probe would start a new one.
    if s.heartbeat and (last_reset is None or s.heartbeat > last_reset) and s.now - s.heartbeat < WINDOW:
        if s.probed:
            return Decision("skip", ["a probe gave no 5-hour reading"], bypassed=bypassed)
        return Decision("probe", [ACTIVE_PROBE], bypassed=bypassed)                      # Q007, Q010
    if s.keep_going and s.may_start_window:
        if s.probed:
            return Decision("skip", ["a probe gave no 5-hour reading"], bypassed=bypassed)
        seven = s.reading.seven_day if s.reading else None
        if seven and seven.resets_at > s.now:        # weekly usage only grows: an old reading already too high is enough
            pace = quota.pace_line(q, seven.resets_at, s.now)
            if seven.util >= pace:
                return Decision("skip", [f"7-day usage is {seven.util:g}%, above the {quota.pace_name(q)} "
                                         f"({pace:.0f}%), so no new window is started"], bypassed=bypassed)
        return Decision("probe", [f"no 5-hour window is active; starting one for a whole-project build "
                                  f"(idle runs stop at {q['own_window_cap']}% of it)"],
                        bypassed=bypassed + ["starts a window (your switch is on)"], starts_window=True)
    if s.keep_going:
        return Decision("skip", ["no active 5-hour window, and starting one is switched off"], bypassed=bypassed)
    return Decision("skip", [NO_WINDOW], bypassed=bypassed)


def chat_probe(s: Snapshot, q: Mapping[str, Any]) -> Decision | None:
    """A usage check every `chat_probe_minutes` while the user uses Claude Code (Q011). It runs while idle runs are paused
    too: it reads usage and does no work. It only probes inside a window the user's own activity has opened, so it never
    starts one. None when it is off (0), a probe already ran, the user has been away `user_idle_minutes`, the reading is
    less than the interval (minus the slack) old, or their last activity came before the last known reset."""
    every = q.get("chat_probe_minutes", 0)
    if not every or s.probed or not s.heartbeat or s.now - s.heartbeat >= q["user_idle_minutes"] * 60:
        return None
    five = s.reading.five_hour if s.reading else None
    if s.reading is not None and five is not None and five.resets_at > s.now:
        age = s.now - s.reading.at
        if age < every * 60 - CHAT_PROBE_SLACK:
            return None
        return Decision("probe", [f"you're using Claude Code and the usage reading is {minutes(age)} old "
                                  f"(checked every {every} min while you chat)"])
    if five is not None and s.heartbeat <= five.resets_at:
        return None                      # their last activity came before the reset: a probe would start a window
    return Decision("probe", [ACTIVE_PROBE])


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
    chat = chat_probe(s, q)                                                              # Q011: even while paused
    if chat is not None:
        return chat
    if s.paused:
        return skip("the PAUSE file exists")

    # 1. Is a 5-hour window active? Idle runs don't start one, except whole-project builds when the user's switch
    #    allows it (Q005, Q008).
    five = s.reading.five_hour if s.reading else None
    if s.reading is None or five is None or five.resets_at <= s.now:
        return _no_window(s, q, five, bypassed)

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


def decide_all(s: Snapshot, cfg: Mapping[str, Any]) -> Decision:
    """`decide`, and if that skips, a second chance for "build the whole project" tasks alone (Q004, Q005). The user asked
    for those to continue step after step until they're finished, blocked or stopped, so they don't wait for the last
    hour before the reset or for the user to be away. They stop at the wrap-up point and stay under the weekly pace line.
    They start a 5-hour window only when the user's switch allows it, and in a window idle runs started they stop at
    `own_window_cap`. A forced pass has no second chance."""
    first = decide(s, cfg)
    if first.action != "skip" or s.force:
        return first
    urgent = [t for t in s.tasks if t.keep_going]
    if not urgent:
        return first
    second = decide(replace(s, tasks=urgent, keep_going=True), cfg)
    if second.action != "skip":
        return second
    return Decision("skip", first.reasons + [f"whole project: {r}" for r in second.reasons], bypassed=first.bypassed)


def is_other_player(task: Task) -> bool:
    """Whether a task runs on another quota (Gemini's, or agy's Claude group), not Claude's. "skip" and "claude" are not."""
    return task.player in OTHER_PLAYERS


def decide_with_players(s: Snapshot, cfg: Mapping[str, Any]) -> Decision:
    """`decide_all` for Claude's tasks, while the jobs of other players leave Claude's gates (G013): they need no active
    Claude window, spend zone or pace line (they passed their own quota gate before reaching the snapshot). PAUSE and the
    lock still stop them, and so does a probe the chat check wants first. A Claude task ahead of the first other-player
    job in the queue runs first when its own gates allow."""
    other = [t for t in s.tasks if is_other_player(t)]
    if not other:
        return decide_all(s, cfg)
    claude_tasks = [t for t in s.tasks if not is_other_player(t)]
    claude_dec = decide_all(replace(s, tasks=claude_tasks), cfg)
    if s.locked or s.paused:
        return claude_dec
    if claude_dec.action == "probe" and chat_probe(s, cfg["quota"]) is not None:
        return claude_dec
    if claude_dec.action == "run" and claude_dec.task is not None:
        first_claude = next(i for i, t in enumerate(s.tasks) if t is claude_dec.task)
        first_other = next(i for i, t in enumerate(s.tasks) if t is other[0])
        if first_claude < first_other:
            return claude_dec
    job = other[0]
    why = job.player_why or f"{job.player} job (no Claude window needed)"
    return Decision("run", [why, f"{job.kind}: {job.title}"], job)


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
