"""The scheduler's decision: skip, probe for a fresh usage reading, or run a task.

Pure function of a Snapshot and the config, so every rule in SPEC.md section 4 is unit-tested.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from common import minutes
from usage import Reading

WEEK = 7 * 24 * 3600


@dataclass
class Task:
    kind: str            # "revise", "propose", "suggest" (Phase 2/3 add "execute", "audit")
    title: str
    cost: float          # estimated % of a 5-hour window
    data: dict = field(default_factory=dict)


@dataclass
class Decision:
    action: str          # "skip", "probe" or "run"
    reasons: list[str]
    task: Task | None = None
    bypassed: list[str] = field(default_factory=list)


@dataclass
class Snapshot:
    now: float
    reading: Reading | None
    heartbeat: float | None          # your last Claude Code activity (epoch seconds)
    tasks: list[Task]
    paused: bool = False
    locked: bool = False             # another idle run holds the lock
    probed: bool = False             # a probe already ran during this trigger
    force: bool = False              # manual run: skip the spend-zone, idle and pace gates
    keep_going: bool = False         # "build the whole project" tasks only: skip the spend-zone and
                                     # idle gates, but keep the weekly pace and every limit


def decide_all(s: Snapshot, cfg: dict) -> Decision:
    """decide(), and if that skips, a second chance for "build the whole project" tasks alone.

    You asked for those to continue step after step until they're finished, blocked or stopped, so
    they don't wait for the last hour before the reset or for you to be away. They still never start
    a 5-hour window, stop at the wrap-up point and stay under the weekly pace line."""
    first = decide(s, cfg)
    if first.action != "skip" or s.force:
        return first
    urgent = [t for t in s.tasks if t.data.get("keep_going")]
    if not urgent:
        return first
    second = decide(replace(s, tasks=urgent, keep_going=True), cfg)
    if second.action != "skip":
        return second
    return Decision("skip", first.reasons + [f"whole project: {r}" for r in second.reasons], bypassed=first.bypassed)


def decide(s: Snapshot, cfg: dict) -> Decision:
    q = cfg["quota"]
    bypassed: list[str] = []
    relaxed = s.force or s.keep_going                  # spend-zone and idle gates don't apply
    why = "whole project: " if s.keep_going and not s.force else ""

    def skip(reason: str) -> Decision:
        return Decision("skip", [reason], bypassed=bypassed)

    if s.paused:
        return skip("the PAUSE file exists")
    if s.locked:
        return skip("another idle run is in progress")

    # 1. Is a 5-hour window active? Idle runs never start one (decision D2).
    five = s.reading.five_hour if s.reading else None
    if five and five.resets_at > s.now:
        reset = five.resets_at
    else:
        last_reset = five.resets_at if five else None
        if s.heartbeat and (last_reset is None or s.heartbeat > last_reset):
            if s.probed:
                return skip("a probe gave no 5-hour reading")
            if not relaxed and s.now - s.heartbeat < q["user_idle_minutes"] * 60:
                return skip(f"you used Claude Code {minutes(s.now - s.heartbeat)} ago")
            return Decision("probe", ["you used Claude Code after the last known reset, so a "
                                      "window is active; probing for its reset time"], bypassed=bypassed)
        return skip("no active 5-hour window (idle runs never start one)")

    # 2. Time gates.
    left = reset - s.now
    if left < q["min_minutes_left"] * 60:
        return skip(f"the 5-hour window resets in {minutes(left)}, too close to start a run")
    if left > q["spend_zone_minutes"] * 60:
        if not relaxed:
            return skip(f"the 5-hour window resets in {minutes(left)}; runs start "
                        f"{q['spend_zone_minutes']} min before the reset")
        bypassed.append(why + "spend zone")

    # 3. Stay out of your way.
    if s.heartbeat and s.now - s.heartbeat < q["user_idle_minutes"] * 60:
        if not relaxed:
            return skip(f"you used Claude Code {minutes(s.now - s.heartbeat)} ago")
        bypassed.append(why + "you are active")

    # 4. Usage. Within a window usage only grows, so an old reading that is already too high is enough.
    if five.util >= q["wrap_up_at"]:
        return skip(f"5-hour usage is {five.util:g}%, at or above the wrap-up point ({q['wrap_up_at']}%)")
    if five.status == "rejected":
        return skip("the 5-hour limit is reached")
    if s.reading.at < s.now - q["probe_max_age_minutes"] * 60 and not s.probed:
        return Decision("probe", [f"the usage reading is {minutes(s.now - s.reading.at)} old"],
                        bypassed=bypassed)

    seven = s.reading.seven_day
    if seven is None:
        return skip("no 7-day reading, so weekly pacing can't be checked")
    if seven.util >= q["weekly_ceiling"]:
        return skip(f"7-day usage is {seven.util:g}%, at or above the ceiling ({q['weekly_ceiling']}%)")
    fraction = min(1.0, max(0.0, 1 - (seven.resets_at - s.now) / WEEK))
    pace = q["weekly_ceiling"] * fraction
    if seven.util >= pace:
        if not s.force:
            return skip(f"7-day usage is {seven.util:g}%, above the pace line ({pace:.0f}% at this "
                        "point in the week)")
        bypassed.append("weekly pace")

    # 5. Pick the first task that fits before the wrap-up point.
    headroom = q["wrap_up_at"] - five.util
    if not s.tasks:
        return skip("nothing to do")
    for task in s.tasks:
        if task.cost <= headroom:
            reasons = [f"5-hour usage {five.util:g}% (resets in {minutes(left)}), 7-day "
                       f"{seven.util:g}% (pace line {pace:.0f}%), headroom {headroom:g}%",
                       f"{task.kind}: {task.title} (about {task.cost:g}%)"]
            return Decision("run", reasons, task, bypassed)
    cheapest = min(t.cost for t in s.tasks)
    return skip(f"headroom {headroom:g}% is less than the cheapest task ({cheapest:g}%)")
