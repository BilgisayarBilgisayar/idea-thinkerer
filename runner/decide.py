"""The scheduler's decision: skip, probe for a fresh usage reading, or run a task.

Pure function of a Snapshot and the config, so every rule in SPEC.md section 4 is unit-tested.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field, replace

from common import minutes
from usage import Reading

WEEK = 7 * 24 * 3600
DAY = 24 * 3600
MAX_EARLY_END = 12 * 3600       # the pace line never ends more than this before the weekly reset


def line_end(q: dict, resets_at: float) -> float:
    """When the weekly pace line reaches the ceiling: as the night begins if the weekly reset falls in
    the night hours (quota["night"], local time), otherwise at the reset. The user's request of
    2026-12-07: they're often offline late at night, so the last points must open while they're still
    online (a Wednesday 01:00 reset with nights from 23:00: Tuesday 23:00). config.apply_settings
    always sets quota["night"]; a bare config without it ends the line at the reset."""
    if not q.get("night"):
        return resets_at
    start, end = q["night"]
    s, e = (int(x[:2]) * 3600 + int(x[3:]) * 60 for x in (start, end))
    t = time.localtime(resets_at)
    r = t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec
    inside = (r >= s or r < e) if s > e else (s <= r < e)
    return resets_at - min((r - s) % DAY, MAX_EARLY_END) if inside else resets_at


def pace_line(q: dict, resets_at: float, now: float) -> float:
    """Where weekly usage may be by now: it rises evenly from 0 when the week starts to weekly_ceiling at
    line_end, so the week isn't spent early. With weekly_pace off ("use the whole week") it is the
    ceiling itself."""
    if not q.get("weekly_pace", True):
        return q["weekly_ceiling"]
    start, end = resets_at - WEEK, line_end(q, resets_at)
    return q["weekly_ceiling"] * min(1.0, max(0.0, (now - start) / (end - start)))


def pace_reaches(q: dict, resets_at: float, p: float) -> float:
    """When the pace line reaches p% (the inverse of pace_line)."""
    start, end = resets_at - WEEK, line_end(q, resets_at)
    return start + (end - start) * min(1.0, max(0.0, p / q["weekly_ceiling"]))


def pace_rate(q: dict, resets_at: float) -> float:
    """How many points an hour the pace line rises."""
    return q["weekly_ceiling"] / ((line_end(q, resets_at) - (resets_at - WEEK)) / 3600)


def pace_name(q: dict) -> str:
    return "pace line" if q.get("weekly_pace", True) else "weekly ceiling (Right now, no pace line)"


def quota_gate(group: dict | None, lim: dict, now: float, name: str, force: bool = False) -> str | None:
    """Why a job on another quota (Gemini's, or agy's Claude group) must wait, or None if it may start
    (NEXT-PLAN 6.4: the same rules as Claude's runs). `group` is gemini.parse_group's reading, `lim`
    config.player_limits'. A run by hand (force) skips only the pace line, as Claude's does.

    Unlike Claude's runs, a job may start a 5-hour window of these quotas: you rarely use them
    yourself, so a window started at night takes nothing from you."""
    if not group:
        return f"no {name} quota reading (agy usage didn't answer)"
    five = group.get("five_hour") or {}
    if five.get("started") and float(five.get("resets_at") or 0) > now:
        left = float(five["resets_at"]) - now
        if float(five.get("used", 0)) >= lim["five_hour_cap"]:
            return f"{name}'s 5-hour usage is {five['used']:g}%, at or above its limit ({lim['five_hour_cap']}%)"
        if left < lim["min_minutes_left"] * 60:
            return f"{name}'s 5-hour window resets in {minutes(left)}, too close to start a job"
    week = group.get("weekly") or {}
    if week.get("started") and float(week.get("resets_at") or 0) > now:
        used = float(week.get("used", 0))
        if used >= lim["weekly_ceiling"]:
            return f"{name}'s weekly usage is {used:g}%, at or above its ceiling ({lim['weekly_ceiling']}%)"
        if not force:
            pace = pace_line(lim, float(week["resets_at"]), now)
            if used >= pace:
                return f"{name}'s weekly usage is {used:g}%, above its pace line ({pace:.0f}% at this point in its week)"
    return None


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
    starts_window: bool = False      # this probe starts a new 5-hour window (whole-project builds only)


WINDOW = 5 * 3600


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
    may_start_window: bool = False   # your switch: whole-project builds may start a 5-hour window
    own_window: bool = False         # the active window was started by idle runs: cap at own_window_cap


def decide_all(s: Snapshot, cfg: dict) -> Decision:
    """decide(), and if that skips, a second chance for "build the whole project" tasks alone.

    You asked for those to continue step after step until they're finished, blocked or stopped, so
    they don't wait for the last hour before the reset or for you to be away. They stop at the
    wrap-up point and stay under the weekly pace line. They start a 5-hour window only when your
    switch allows it, and in a window idle runs started they stop at own_window_cap (30%)."""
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


def is_other_player(task: Task) -> bool:
    """Whether a task runs on another quota (Gemini or agy's Claude group), not Claude's."""
    player = task.data.get("player")
    return bool(player and player != "claude")


def decide_with_players(s: Snapshot, cfg: dict) -> Decision:
    """decide_all() for Claude tasks, while Gemini tasks bypass Claude's gates (NEXT-PLAN 6.5).

    Gemini tasks have already passed their own quota_gate in hold_player_tasks, so they must not
    need an active Claude 5-hour window, Claude's spend zone, or Claude's weekly pace line. They
    still respect locked, paused, and chat_probe (refreshing the user's Claude bar while chatting).
    """
    other = [t for t in s.tasks if is_other_player(t)]
    if not other:
        return decide_all(s, cfg)
    claude_tasks = [t for t in s.tasks if not is_other_player(t)]
    claude_dec = decide_all(replace(s, tasks=claude_tasks), cfg)
    if s.locked or s.paused:
        return claude_dec
    if claude_dec.action == "probe" and chat_probe(s, cfg["quota"]):
        return claude_dec
    if claude_dec.action == "run" and claude_dec.task is not None:
        if s.tasks.index(claude_dec.task) < s.tasks.index(other[0]):
            return claude_dec
    task = other[0]
    why = task.data.get("player_why") or f"{task.data.get('player', 'gemini')} job (no Claude window needed)"
    return Decision("run", [why, f"{task.kind}: {task.title}"], task)


CHAT_PROBE_SLACK = 120   # checks come every 15 minutes, so a reading 2 minutes short of due counts as due
                         # (else a 30-minute check would land every 45 minutes)


def chat_probe(s: Snapshot, q: dict) -> Decision | None:
    """A usage check every chat_probe_minutes while you use Claude Code (the user's choice of 2026-12-10).

    Your chats in the VS Code extension report no usage, so without this the bars stood still while
    you chatted. It runs while idle runs are paused too: it reads usage and does no work. It only
    probes inside a window your own activity has opened, so it never starts one."""
    every = q.get("chat_probe_minutes", 0)
    if not every or s.probed or not s.heartbeat or s.now - s.heartbeat >= q["user_idle_minutes"] * 60:
        return None
    five = s.reading.five_hour if s.reading else None
    if five and five.resets_at > s.now:
        age = s.now - s.reading.at
        if age < every * 60 - CHAT_PROBE_SLACK:
            return None
        return Decision("probe", [f"you're using Claude Code and the usage reading is {minutes(age)} old "
                                  f"(checked every {every} min while you chat)"])
    if five and s.heartbeat <= five.resets_at:
        return None                      # your last activity came before the reset: a probe would start a window
    return Decision("probe", ["you used Claude Code after the last known reset, so a window is active; "
                              "probing for its reset time"])


def decide(s: Snapshot, cfg: dict) -> Decision:
    q = cfg["quota"]
    bypassed: list[str] = []
    relaxed = s.force or s.keep_going                  # spend-zone and idle gates don't apply
    why = "whole project: " if s.keep_going and not s.force else ""

    def skip(reason: str) -> Decision:
        return Decision("skip", [reason], bypassed=bypassed)

    if s.locked:
        return skip("another idle run is in progress")
    chat = chat_probe(s, q)
    if chat:
        return chat
    if s.paused:
        return skip("the PAUSE file exists")

    # 1. Is a 5-hour window active? Idle runs don't start one (decision D2), except whole-project
    #    builds when your switch allows it (your decision of 2026-12-03).
    five = s.reading.five_hour if s.reading else None
    if five and five.resets_at > s.now:
        reset = five.resets_at
    else:
        last_reset = five.resets_at if five else None
        # Activity after the last known reset means your window is active, unless that activity is
        # more than 5 hours old: its window has ended too, and a probe would start a new one.
        if s.heartbeat and (last_reset is None or s.heartbeat > last_reset) and s.now - s.heartbeat < WINDOW:
            if s.probed:
                return skip("a probe gave no 5-hour reading")
            # Even while you're active (the user's request of 2026-12-07: the side panel showed no
            # window while they chatted): your activity has opened the window, so one tiny probe
            # can't start one, and it shows the window's usage and reset. Runs still wait (rule 3).
            return Decision("probe", ["you used Claude Code after the last known reset, so a "
                                      "window is active; probing for its reset time"], bypassed=bypassed)
        if s.keep_going and s.may_start_window:
            if s.probed:
                return skip("a probe gave no 5-hour reading")
            seven = s.reading.seven_day if s.reading else None
            if seven and seven.resets_at > s.now:          # weekly usage only grows: an old reading that
                pace = pace_line(q, seven.resets_at, s.now)  # is already too high is enough
                if seven.util >= pace:
                    return skip(f"7-day usage is {seven.util:g}%, above the {pace_name(q)} ({pace:.0f}%), so no "
                                "new window is started")
            return Decision("probe", [f"no 5-hour window is active; starting one for a whole-project build "
                                      f"(idle runs stop at {q['own_window_cap']}% of it)"],
                            bypassed=bypassed + ["starts a window (your switch is on)"], starts_window=True)
        if s.keep_going:
            return skip("no active 5-hour window, and starting one is switched off")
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
    #    In a window idle runs started themselves, they stop at own_window_cap to leave the rest to you
    #    (a "Do it now" click is you asking, so it keeps the usual wrap-up point).
    limit, limit_name = q["wrap_up_at"], "wrap-up point"
    if s.own_window and not s.force:
        limit, limit_name = q["own_window_cap"], "cap for a window idle runs started"
    if five.util >= limit:
        return skip(f"5-hour usage is {five.util:g}%, at or above the {limit_name} ({limit}%)")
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
    pace = pace_line(q, seven.resets_at, s.now)          # the ceiling itself while "the whole week" is on
    if seven.util >= pace:
        if not s.force:
            return skip(f"7-day usage is {seven.util:g}%, above the pace line ({pace:.0f}% at this "
                        "point in the week)")
        bypassed.append("weekly pace")

    # 5. Pick the first task that fits before the wrap-up point (or the cap).
    headroom = limit - five.util
    if not s.tasks:
        return skip("nothing to do")
    for task in s.tasks:
        if task.cost <= headroom:
            reasons = [f"5-hour usage {five.util:g}% (resets in {minutes(left)}), 7-day "
                       f"{seven.util:g}% ({pace_name(q)} {pace:.0f}%), headroom {headroom:g}%",
                       f"{task.kind}: {task.title} (about {task.cost:g}%)"]
            return Decision("run", reasons, task, bypassed)
    cheapest = min(t.cost for t in s.tasks)
    return skip(f"headroom {headroom:g}% is less than the cheapest task ({cheapest:g}%)")
