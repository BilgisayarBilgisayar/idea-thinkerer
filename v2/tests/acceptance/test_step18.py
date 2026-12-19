"""Acceptance tests of step 18 (G3 brief, recipe 1.1): windows and probes.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
Sentences are v1's (runner\\decide.py), word for word.
"""
import support  # noqa: F401

import unittest

if not (support.CODE / "steps" / "18-report.md").exists():
    raise unittest.SkipTest("step 18 isn't built yet (no v2\\steps\\18-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.engine import decide  # noqa: E402
from thinkerer.engine.usage import Reading, Window  # noqa: E402

NOW = support.NOW
MIN = 60
WEEK_RESET = NOW + 3.5 * 24 * 3600
NO_WINDOW = "no active 5-hour window (idle runs never start one)"
ACTIVE = "you used Claude Code after the last known reset, so a window is active; probing for its reset time"


def cfg():
    return config.load(None, support.CODE)


def active(five=10.0, left=30 * MIN, seven=10.0, age=0.0):
    return Reading(Window(five, NOW + left), Window(seven, WEEK_RESET), NOW - age)


def ended(seven=10.0, reset=NOW - 3600):
    return Reading(Window(10.0, reset), Window(seven, WEEK_RESET), NOW - 2 * 3600)


def task(title="Step", cost=5.0, **kw):
    return decide.Task("execute", title, cost, **kw)


def snap(r, tasks=None, heartbeat=None, **kw):
    return decide.Snapshot(NOW, r, heartbeat, [task()] if tasks is None else tasks, **kw)


class Windows(unittest.TestCase):
    def test_activity_after_the_reset_probes_once(self):
        """Q007, Q009: activity after the last known reset probes; a probe that gave nothing isn't repeated."""
        d = decide.decide(snap(ended(), heartbeat=NOW - 30 * MIN), cfg())
        self.assertEqual((d.action, d.reasons), ("probe", [ACTIVE]))
        d = decide.decide(snap(ended(), heartbeat=NOW - 30 * MIN, probed=True), cfg())
        self.assertEqual((d.action, d.reasons), ("skip", ["a probe gave no 5-hour reading"]))

    def test_old_activity_does_not_start_a_window(self):
        """Q007, Q008: activity over 5 hours old, or from before the reset, skips; so does no reading, forced."""
        for s in (snap(None, heartbeat=NOW - 6 * 3600), snap(ended(), heartbeat=NOW - 2 * 3600),
                  snap(None, force=True), snap(ended(), force=True)):
            d = decide.decide(s, cfg())
            self.assertEqual((d.action, d.reasons), ("skip", [NO_WINDOW]))

    def test_while_you_are_active_only_a_probe(self):
        """Q010: a window the user's activity opened is read by a probe, but no run starts while they're active."""
        d = decide.decide(snap(None, heartbeat=NOW - 5 * MIN), cfg())
        self.assertEqual((d.action, d.reasons), ("probe", [ACTIVE]))
        d = decide.decide(snap(active(), heartbeat=NOW - 5 * MIN), cfg())
        self.assertEqual((d.action, d.reasons), ("skip", ["you used Claude Code 5 min ago"]))

    def test_own_window_cap(self):
        """Q006: in a window idle runs started they stop at own_window_cap; a forced run keeps the wrap-up point."""
        d = decide.decide(snap(active(five=35.0), own_window=True), cfg())
        self.assertEqual(d.reasons, ["5-hour usage is 35%, at or above the cap for a window idle runs started (30%)"])
        self.assertEqual(decide.decide(snap(active(five=35.0), own_window=True, force=True), cfg()).action, "run")


class WholeProject(unittest.TestCase):
    def test_keep_going_builds_run_outside_the_last_hour(self):
        """Q004: the second chance runs a keep-going build; other tasks still wait; every limit holds."""
        tasks = [task("other"), task("whole", keep_going=True)]
        d = decide.decide_all(snap(active(left=2 * 3600), tasks), cfg())
        self.assertEqual((d.action, d.task.title, d.bypassed), ("run", "whole", ["whole project: spend zone"]))
        d = decide.decide_all(snap(active(five=85.0, left=2 * 3600), tasks), cfg())
        self.assertEqual((d.action, d.reasons), ("skip", [
            "the 5-hour window resets in 2 h 0 min; runs start 60 min before the reset",
            "whole project: 5-hour usage is 85%, at or above the wrap-up point (85%)"]))
        d = decide.decide_all(snap(active(left=2 * 3600), [task("other")]), cfg())
        self.assertEqual(d.action, "skip")

    def test_only_whole_project_builds_start_a_window(self):
        """Q005: with the switch on, once, and not at the pace line."""
        tasks = [task("whole", keep_going=True)]
        d = decide.decide_all(snap(ended(), tasks, may_start_window=True), cfg())
        self.assertEqual((d.action, d.starts_window, d.bypassed), ("probe", True, ["starts a window (your switch is on)"]))
        self.assertEqual(d.reasons, ["no 5-hour window is active; starting one for a whole-project build "
                                     "(idle runs stop at 30% of it)"])
        d = decide.decide_all(snap(ended(), tasks), cfg())
        self.assertEqual(d.reasons, [NO_WINDOW, "whole project: no active 5-hour window, and starting one is switched off"])
        d = decide.decide_all(snap(ended(seven=60.0), tasks, may_start_window=True), cfg())
        self.assertEqual(d.reasons, [NO_WINDOW, "whole project: 7-day usage is 60%, above the pace line (49%), "
                                                "so no new window is started"])
        d = decide.decide_all(snap(ended(), tasks, may_start_window=True, probed=True), cfg())
        self.assertEqual(d.reasons, [NO_WINDOW, "whole project: a probe gave no 5-hour reading"])


class ChatProbe(unittest.TestCase):
    def test_usage_is_read_while_you_chat(self):
        """Q011: every 30 minutes with 2 minutes' slack, even paused; not when locked, away or switched off."""
        due = active(age=29 * MIN)
        d = decide.decide(snap(due, heartbeat=NOW - 5 * MIN, paused=True), cfg())
        self.assertEqual((d.action, d.reasons), ("probe", [
            "you're using Claude Code and the usage reading is 29 min old (checked every 30 min while you chat)"]))
        q = cfg()["quota"]
        self.assertIsNone(decide.chat_probe(snap(active(age=27 * MIN), heartbeat=NOW - 5 * MIN), q))
        self.assertIsNone(decide.chat_probe(snap(due, heartbeat=NOW - 25 * MIN), q))
        self.assertIsNone(decide.chat_probe(snap(due, heartbeat=NOW - 5 * MIN, probed=True), q))
        self.assertIsNone(decide.chat_probe(snap(due, heartbeat=NOW - 5 * MIN), {**q, "chat_probe_minutes": 0}))
        self.assertIsNone(decide.chat_probe(snap(ended(reset=NOW - 60), heartbeat=NOW - 5 * MIN), q))
        d = decide.decide(snap(due, heartbeat=NOW - 5 * MIN, locked=True), cfg())
        self.assertEqual(d.reasons, ["another idle run is in progress"])


class OtherPlayers(unittest.TestCase):
    def test_gemini_job_leaves_claudes_gates(self):
        """G013: a Gemini job needs no Claude window or spend zone, but PAUSE and the lock stop it."""
        gem = task("G", player="gemini")
        self.assertTrue(decide.is_other_player(gem))
        self.assertFalse(decide.is_other_player(task()))
        self.assertFalse(decide.is_other_player(task(player="skip")))
        d = decide.decide_with_players(snap(None, [task("C"), gem]), cfg())
        self.assertEqual((d.action, d.task.title, d.reasons),
                         ("run", "G", ["gemini job (no Claude window needed)", "execute: G"]))
        why = task("G", player="gemini", player_why="Gemini: you chose it for steps")
        d = decide.decide_with_players(snap(None, [why]), cfg())
        self.assertEqual(d.reasons[0], "Gemini: you chose it for steps")
        self.assertEqual(decide.decide_with_players(snap(None, [gem], paused=True), cfg()).reasons,
                         ["the PAUSE file exists"])
        self.assertEqual(decide.decide_with_players(snap(None, [gem], locked=True), cfg()).reasons,
                         ["another idle run is in progress"])

    def test_claude_first_when_it_comes_first_and_may_run(self):
        """G013: a Claude task ahead of the Gemini one in the queue runs when its gates allow."""
        d = decide.decide_with_players(snap(active(), [task("C"), task("G", player="gemini")]), cfg())
        self.assertEqual(d.task.title, "C")


if __name__ == "__main__":
    unittest.main()
