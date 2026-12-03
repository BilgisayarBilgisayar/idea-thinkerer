"""Every gate in SPEC.md section 4.3, plus probing and task choice."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import DEFAULTS                     # noqa: E402
from decide import WEEK, Snapshot, Task, decide, decide_all  # noqa: E402
from usage import Reading, Window               # noqa: E402

NOW = 1_800_000_000.0
MIN = 60


def reading(five=40.0, five_left=30 * MIN, seven=20.0, week_left=3 * 24 * 3600, age=0, status="allowed"):
    return Reading(Window(five, NOW + five_left, status), Window(seven, NOW + week_left, "allowed"),
                   NOW - age, "test")


def snap(r="default", heartbeat=None, tasks=None, **kw):
    r = reading() if r == "default" else r
    tasks = [Task("propose", "idea", 4)] if tasks is None else tasks
    return Snapshot(NOW, r, heartbeat, tasks, **kw)


class DecideTests(unittest.TestCase):
    cfg = DEFAULTS

    def check(self, s, action, text=None):
        d = decide(s, self.cfg)
        self.assertEqual(d.action, action, d.reasons)
        if text:
            self.assertIn(text, " ".join(d.reasons))
        return d

    def test_whole_project_ignores_time_of_day_and_activity_only(self):
        """The user's "build the whole project" (2026-12-03): no waiting for the last hour or for them
        to be away, but every limit stays, and a window is never started."""
        step = Task("execute", "FEA: step 03", 10, {"keep_going": True})
        idea = Task("propose", "idea", 4)
        early = reading(five_left=3 * 3600)
        d = decide_all(snap(r=early, heartbeat=NOW - MIN, tasks=[idea, step]), self.cfg)
        self.assertEqual((d.action, d.task), ("run", step))                  # only the whole-project task
        self.assertIn("whole project: spend zone", d.bypassed)
        self.assertIn("whole project: you are active", d.bypassed)
        self.assertEqual(decide_all(snap(r=early, tasks=[idea]), self.cfg).action, "skip")
        for r, text in ((reading(five=80, five_left=3 * 3600), "headroom"),
                        (reading(five=86, five_left=3 * 3600), "wrap-up"),
                        (reading(seven=89, week_left=3 * 3600, five_left=3 * 3600), "pace line"),
                        (reading(five_left=5 * MIN), "too close"),
                        (None, "never start")):
            d = decide_all(snap(r=r, tasks=[step]), self.cfg)
            self.assertEqual(d.action, "skip", text)
            self.assertIn(text, " ".join(d.reasons))
        self.assertEqual(decide_all(snap(r=early, tasks=[step], paused=True), self.cfg).action, "skip")
        expired = reading(five_left=-10 * MIN)                                # you used Claude since: probe
        self.assertEqual(decide_all(snap(r=expired, heartbeat=NOW - MIN, tasks=[step]), self.cfg).action, "probe")

    def test_happy_path_runs_first_task(self):
        d = self.check(snap(), "run")
        self.assertEqual(d.task.title, "idea")

    def test_pause_and_lock(self):
        self.check(snap(paused=True), "skip", "PAUSE")
        self.check(snap(locked=True), "skip", "in progress")

    def test_no_window_never_starts_one(self):
        self.check(snap(r=None), "skip", "never start")
        self.check(snap(r=None, force=True), "skip", "never start")
        expired = reading(five_left=-10 * MIN)
        self.check(snap(r=expired, heartbeat=NOW - 60 * MIN), "skip", "never start")

    def test_activity_after_reset_means_probe(self):
        self.check(snap(r=None, heartbeat=NOW - 30 * MIN), "probe")
        expired = reading(five_left=-60 * MIN)
        self.check(snap(r=expired, heartbeat=NOW - 30 * MIN), "probe")
        self.check(snap(r=expired, heartbeat=NOW - 30 * MIN, probed=True), "skip", "no 5-hour reading")

    def test_no_probe_while_you_are_active_unless_forced(self):
        self.check(snap(r=None, heartbeat=NOW - 5 * MIN), "skip", "you used Claude Code")
        self.check(snap(r=None, heartbeat=NOW - 5 * MIN, force=True), "probe")

    def test_spend_zone(self):
        self.check(snap(r=reading(five_left=2 * 3600)), "skip", "runs start 60 min")
        d = self.check(snap(r=reading(five_left=2 * 3600), force=True), "run")
        self.assertIn("spend zone", d.bypassed)

    def test_too_close_to_reset_even_when_forced(self):
        self.check(snap(r=reading(five_left=10 * MIN)), "skip", "too close")
        self.check(snap(r=reading(five_left=10 * MIN), force=True), "skip", "too close")

    def test_user_activity(self):
        self.check(snap(heartbeat=NOW - 5 * MIN), "skip", "you used Claude Code")
        self.check(snap(heartbeat=NOW - 25 * MIN), "run")
        d = self.check(snap(heartbeat=NOW - 5 * MIN, force=True), "run")
        self.assertIn("you are active", d.bypassed)

    def test_stale_reading_probes_once(self):
        self.check(snap(r=reading(age=20 * MIN)), "probe", "old")
        self.check(snap(r=reading(age=20 * MIN), probed=True), "run")

    def test_stale_but_already_too_high_skips_without_probe(self):
        self.check(snap(r=reading(five=86, age=20 * MIN)), "skip", "wrap-up point")

    def test_rejected_status(self):
        self.check(snap(r=reading(status="rejected")), "skip", "limit is reached")

    def test_headroom_uses_wrap_up_point_and_picks_cheaper_task(self):
        tasks = [Task("propose", "big", 4), Task("revise", "small", 2)]
        d = self.check(snap(r=reading(five=82), tasks=tasks), "run")
        self.assertEqual(d.task.title, "small")
        self.check(snap(r=reading(five=84), tasks=tasks), "skip", "cheapest task")

    def test_weekly_pace_line(self):
        # 3 days left of 7: fraction 4/7, pace = 90 * 4/7 = 51.4%
        self.check(snap(r=reading(seven=52)), "skip", "pace line")
        self.check(snap(r=reading(seven=50)), "run")
        d = self.check(snap(r=reading(seven=52), force=True), "run")
        self.assertIn("weekly pace", d.bypassed)

    def test_weekly_ceiling_even_when_forced(self):
        self.check(snap(r=reading(seven=90, week_left=60), force=True), "skip", "ceiling")

    def test_missing_seven_day(self):
        r = reading()
        r.seven_day = None
        self.check(snap(r=r), "skip", "no 7-day reading")

    def test_nothing_to_do(self):
        self.check(snap(tasks=[]), "skip", "nothing to do")

    def test_week_constant(self):
        self.assertEqual(WEEK, 604800)


if __name__ == "__main__":
    unittest.main()
