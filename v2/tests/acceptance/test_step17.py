"""Acceptance tests of step 17 (G3 brief, recipe 1.1): the gates.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
Each gate's sentence is v1's (runner\\decide.py), word for word: the shadow comparison reads them.
"""
import support  # noqa: F401

import unittest

if not (support.CODE / "steps" / "17-report.md").exists():
    raise unittest.SkipTest("step 17 isn't built yet (no v2\\steps\\17-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.engine import decide  # noqa: E402
from thinkerer.engine.usage import Reading, Window  # noqa: E402

NOW = support.NOW
MIN = 60
WEEK_RESET = NOW + 3.5 * 24 * 3600        # half way through the week: the pace line is at 49%


def cfg():
    return config.load(None, support.CODE)


def reading(five=10.0, left=30 * MIN, seven=10.0, status="", age=0.0):
    week = None if seven is None else Window(seven, WEEK_RESET)
    return Reading(Window(five, NOW + left, status), week, NOW - age)


def task(title="Step", cost=5.0, **kw):
    return decide.Task("execute", title, cost, **kw)


def snap(r=None, tasks=None, heartbeat=None, **kw):
    return decide.Snapshot(NOW, reading() if r is None else r, heartbeat,
                           [task()] if tasks is None else tasks, **kw)


class Gates(unittest.TestCase):
    def go(self, s):
        return decide.decide(s, cfg())

    def skips(self, s, reason):
        d = self.go(s)
        self.assertEqual((d.action, d.reasons), ("skip", [reason]))
        return d

    def test_with_everything_in_order_the_first_task_runs(self):
        """Q012: the first task runs, with v1's two reasons."""
        d = self.go(snap())
        self.assertEqual(d.action, "run")
        self.assertEqual(d.task.title, "Step")
        self.assertEqual(d.reasons, ["5-hour usage 10% (resets in 30 min), 7-day 10% (pace line 49%), headroom 75%",
                                     "execute: Step (about 5%)"])
        self.assertEqual(d.bypassed, [])

    def test_pause_and_lock(self):
        """Q013: another run in progress, or the PAUSE file, skips."""
        self.skips(snap(locked=True), "another idle run is in progress")
        self.skips(snap(paused=True), "the PAUSE file exists")

    def test_no_window_is_never_started(self):
        """No active 5-hour window skips, even forced (the window rules are step 18's)."""
        self.skips(decide.Snapshot(NOW, None, None, [task()]), "no active 5-hour window (idle runs never start one)")
        self.skips(decide.Snapshot(NOW, None, None, [task()], force=True),
                   "no active 5-hour window (idle runs never start one)")

    def test_spend_zone(self):
        """Q014: runs start only in the last 60 minutes; a forced run skips this gate."""
        self.skips(snap(reading(left=2 * 3600)),
                   "the 5-hour window resets in 2 h 0 min; runs start 60 min before the reset")
        d = self.go(snap(reading(left=2 * 3600), force=True))
        self.assertEqual((d.action, d.bypassed), ("run", ["spend zone"]))

    def test_too_close_to_the_reset_even_when_forced(self):
        """Q015: no run within 12 minutes of the reset, forced or not."""
        for force in (False, True):
            self.skips(snap(reading(left=10 * MIN), force=force),
                       "the 5-hour window resets in 10 min, too close to start a run")

    def test_user_activity(self):
        """Q016: no run while the user used Claude Code in the last 20 minutes; forced skips this gate."""
        self.skips(snap(heartbeat=NOW - 5 * MIN), "you used Claude Code 5 min ago")
        d = self.go(snap(heartbeat=NOW - 5 * MIN, force=True))
        self.assertEqual((d.action, d.bypassed), ("run", ["you are active"]))
        self.assertEqual(self.go(snap(heartbeat=NOW - 21 * MIN)).action, "run")

    def test_a_stale_reading_probes_once(self):
        """Q017: a reading over 15 minutes old probes once; one already too high skips without a probe."""
        d = self.go(snap(reading(age=20 * MIN)))
        self.assertEqual((d.action, d.reasons), ("probe", ["the usage reading is 20 min old"]))
        self.assertEqual(self.go(snap(reading(age=20 * MIN), probed=True)).action, "run")
        self.skips(snap(reading(five=85.0, age=20 * MIN)),
                   "5-hour usage is 85%, at or above the wrap-up point (85%)")

    def test_rejected_status(self):
        """Q018: a "rejected" 5-hour status skips."""
        self.skips(snap(reading(status="rejected")), "the 5-hour limit is reached")

    def test_headroom_picks_the_first_task_that_fits(self):
        """Q019: the first task under the wrap-up point runs; none fitting names the cheapest."""
        d = self.go(snap(tasks=[task("big", 90.0), task("mid", 50.0), task("small", 10.0)]))
        self.assertEqual(d.task.title, "mid")
        self.skips(snap(tasks=[task("big", 90.0), task("large", 80.0)]),
                   "headroom 75% is less than the cheapest task (80%)")

    def test_weekly_pace_line(self):
        """Q020: at or above the pace line skips; a forced run skips this gate."""
        self.skips(snap(reading(seven=60.0)),
                   "7-day usage is 60%, above the pace line (49% at this point in the week)")
        d = self.go(snap(reading(seven=60.0), force=True))
        self.assertEqual((d.action, d.bypassed), ("run", ["weekly pace"]))

    def test_weekly_ceiling_even_when_forced(self):
        """Q021: the ceiling (98%) holds for forced runs too."""
        self.skips(snap(reading(seven=98.0), force=True), "7-day usage is 98%, at or above the ceiling (98%)")

    def test_missing_seven_day(self):
        """Q027: no 7-day reading skips."""
        self.skips(snap(reading(seven=None)), "no 7-day reading, so weekly pacing can't be checked")

    def test_nothing_to_do(self):
        """Q028: no tasks skips with "nothing to do"."""
        self.skips(snap(tasks=[]), "nothing to do")


class RunNow(unittest.TestCase):
    def test_run_now_passes_the_spend_zone_and_your_activity(self):
        """SPEC 5.2's Run now: the spend zone and the user-active gates are bypassed, with the new sentences."""
        d = decide.decide(snap(reading(left=2 * 3600), heartbeat=NOW - 5 * MIN, run_now=True), cfg())
        self.assertEqual(d.action, "run")
        self.assertEqual(d.bypassed, ["Run now: spend zone", "Run now: you are active"])

    def test_run_now_keeps_every_other_gate(self):
        """Run now still stops at the wrap-up point, the ceiling and too close to the reset."""
        c = cfg()
        for r, reason in ((reading(five=85.0, left=2 * 3600), "5-hour usage is 85%, at or above the wrap-up point (85%)"),
                          (reading(seven=98.0), "7-day usage is 98%, at or above the ceiling (98%)"),
                          (reading(left=10 * MIN), "the 5-hour window resets in 10 min, too close to start a run")):
            d = decide.decide(snap(r, run_now=True), c)
            self.assertEqual((d.action, d.reasons), ("skip", [reason]))


class Saved(unittest.TestCase):
    def test_a_decision_round_trips(self):
        """state\\last_decision.json keeps v1's shape plus the task's target, app, work and phase."""
        t = task(target="demo", app="demo", work="w1", phase="execute_step")
        d = decide.Decision("run", ["a", "b"], t, ["spend zone"], True)
        back = decide.from_dict(decide.to_dict(d))
        self.assertEqual((back.action, back.reasons, back.bypassed, back.starts_window),
                         ("run", ["a", "b"], ["spend zone"], True))
        self.assertEqual((back.task.kind, back.task.title, back.task.cost, back.task.target, back.task.app,
                          back.task.work, back.task.phase), ("execute", "Step", 5.0, "demo", "demo", "w1", "execute_step"))
        for bad in (None, "x", [], {"reasons": "no action"}):
            self.assertIsNone(decide.from_dict(bad))

    def test_minutes_is_v1s(self):
        """common.minutes, word for word."""
        self.assertEqual(decide.minutes(10 * 60), "10 min")
        self.assertEqual(decide.minutes(125 * 60), "2 h 5 min")


if __name__ == "__main__":
    unittest.main()
