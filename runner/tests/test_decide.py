"""Every gate in SPEC.md section 4.3, plus probing and task choice."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import DEFAULTS, apply_settings, player_limits     # noqa: E402
from decide import (WEEK, Snapshot, Task, decide, decide_all, line_end, pace_line,  # noqa: E402
                    pace_rate, pace_reaches, quota_gate)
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
                        (reading(seven=97, week_left=3 * 3600, five_left=3 * 3600), "pace line"),  # 96.3%
                        (reading(five_left=5 * MIN), "too close"),
                        (None, "never start")):
            d = decide_all(snap(r=r, tasks=[step]), self.cfg)
            self.assertEqual(d.action, "skip", text)
            self.assertIn(text, " ".join(d.reasons))
        self.assertEqual(decide_all(snap(r=early, tasks=[step], paused=True), self.cfg).action, "skip")
        expired = reading(five_left=-10 * MIN)                                # you used Claude since: probe
        self.assertEqual(decide_all(snap(r=expired, heartbeat=NOW - MIN, tasks=[step]), self.cfg).action, "probe")

    def test_whole_project_may_start_a_window_only_with_the_switch(self):
        """The user's decision of 2026-12-03: whole-project builds may start a window (e.g. at night)
        when their switch is on; nothing else ever does."""
        step = Task("execute", "FEA: step 03", 10, {"keep_going": True})
        night = reading(five_left=-3 * 3600)                                  # last window ended at 23:00
        asleep = NOW - 6 * 3600                                               # before that reset
        d = decide_all(snap(r=night, heartbeat=asleep, tasks=[step], may_start_window=True), self.cfg)
        self.assertEqual(d.action, "probe")
        self.assertTrue(d.starts_window)
        d = decide_all(snap(r=night, heartbeat=asleep, tasks=[step]), self.cfg)
        self.assertEqual(d.action, "skip")
        self.assertIn("switched off", " ".join(d.reasons))
        d = decide_all(snap(r=night, heartbeat=asleep, tasks=[Task("propose", "i", 4)], may_start_window=True),
                       self.cfg)
        self.assertEqual(d.action, "skip")                                    # only whole-project builds
        d = decide_all(snap(r=night, heartbeat=asleep, tasks=[step], may_start_window=True, probed=True), self.cfg)
        self.assertEqual(d.action, "skip")
        over = reading(five_left=-3 * 3600, seven=60, week_left=3 * 24 * 3600)   # pace line 56%
        d = decide_all(snap(r=over, heartbeat=asleep, tasks=[step], may_start_window=True), self.cfg)
        self.assertEqual(d.action, "skip")
        self.assertIn("no new window", " ".join(d.reasons))

    def test_own_window_cap(self):
        step = Task("execute", "s", 10, {"keep_going": True})
        self.check(snap(r=reading(five=10, five_left=3 * 3600), tasks=[step], keep_going=True, own_window=True), "run")
        self.check(snap(r=reading(five=25, five_left=3 * 3600), tasks=[step], keep_going=True, own_window=True),
                   "skip", "headroom 5%")
        self.check(snap(r=reading(five=30), tasks=[step], own_window=True), "skip", "cap for a window idle runs")
        self.check(snap(r=reading(five=30), tasks=[step], own_window=True, force=True), "run")   # you clicked

    def test_old_activity_does_not_start_a_window_through_a_probe(self):
        """Activity after the last known reset but over 5 hours ago: that window has ended too, so a
        probe would start a new one (D2). Found on 2026-12-03."""
        expired = reading(five_left=-8 * 3600)
        self.check(snap(r=expired, heartbeat=NOW - 6 * 3600), "skip", "never start")
        self.check(snap(r=expired, heartbeat=NOW - 4 * 3600), "probe")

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

    def test_while_you_are_active_only_a_probe_for_the_new_window(self):
        """2026-12-07: the side panel showed no window while the user chatted. Their activity has
        opened one, so a probe can't start one; it reads the window, and runs still wait."""
        self.check(snap(r=None, heartbeat=NOW - 5 * MIN), "probe", "after the last known reset")
        expired = reading(five_left=-60 * MIN)
        self.check(snap(r=expired, heartbeat=NOW - 5 * MIN), "probe")
        self.check(snap(r=expired, heartbeat=NOW - 5 * MIN, probed=True), "skip", "no 5-hour reading")
        self.check(snap(heartbeat=NOW - 5 * MIN), "skip", "you used Claude Code")     # window known: wait

    def test_usage_is_checked_every_30_minutes_while_you_chat(self):
        """The user's choice of 2026-12-10: the VS Code extension reports no usage, so while they chat
        the runner reads it every 30 minutes, even while paused, and never starts a window doing so."""
        old = reading(age=29 * MIN)                                              # due (2 minutes' slack)
        self.check(snap(r=old, heartbeat=NOW - 5 * MIN), "probe", "every 30 min")
        self.check(snap(r=old, heartbeat=NOW - 5 * MIN, paused=True), "probe", "every 30 min")
        self.check(snap(r=old, heartbeat=NOW - 5 * MIN, probed=True, paused=True), "skip", "PAUSE")
        self.check(snap(r=reading(age=25 * MIN), heartbeat=NOW - 5 * MIN, paused=True), "skip", "PAUSE")
        self.check(snap(r=old, heartbeat=NOW - 25 * MIN, paused=True), "skip", "PAUSE")   # you're away
        self.check(snap(r=old, heartbeat=NOW - 5 * MIN, locked=True), "skip", "in progress")
        ended = reading(five_left=-10 * MIN)
        self.check(snap(r=ended, heartbeat=NOW - 5 * MIN, paused=True), "probe", "after the last known reset")
        self.check(snap(r=None, heartbeat=NOW - 5 * MIN, paused=True), "probe")
        self.check(snap(r=reading(five_left=-2 * MIN), heartbeat=NOW - 5 * MIN, paused=True),
                   "skip", "PAUSE")                                              # active only before the reset
        off = {**self.cfg, "quota": {**self.cfg["quota"], "chat_probe_minutes": 0}}
        self.assertEqual(decide(snap(r=old, heartbeat=NOW - 5 * MIN, paused=True), off).action, "skip")
        d = self.check(snap(r=old, heartbeat=NOW - 5 * MIN, probed=True), "skip", "you used Claude Code")
        self.assertFalse(d.starts_window)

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
        # 3 days left of 7: fraction 4/7, pace = 98 * 4/7 = 56%
        self.check(snap(r=reading(seven=57)), "skip", "pace line")
        self.check(snap(r=reading(seven=55)), "run")
        d = self.check(snap(r=reading(seven=57), force=True), "run")
        self.assertIn("weekly pace", d.bypassed)

    def test_weekly_ceiling_even_when_forced(self):
        self.check(snap(r=reading(seven=98, week_left=60), force=True), "skip", "ceiling")

    def test_the_pace_line_ends_as_the_night_of_the_reset_begins(self):
        """The user's request of 2026-12-07: the line rises to 98% (not 90%) and gets there as the night
        the weekly reset falls in begins, while they're usually still online (Wed 01:00 -> Tue 23:00)."""
        import time as _time
        from config import apply_settings
        reset = _time.mktime((2026, 12, 9, 1, 0, 0, 0, 0, -1))              # Wednesday 01:00, local time
        q = apply_settings(self.cfg, {}, reset - 3 * 24 * 3600)["quota"]
        self.assertEqual((q["night"], q["weekly_ceiling"]), (("23:00", "08:00"), 98))
        end = reset - 2 * 3600                                               # Tuesday 23:00
        self.assertEqual(line_end(q, reset), end)
        self.assertEqual(pace_line(q, reset, end), 98)
        self.assertEqual(pace_line(q, reset, end + 3600), 98)                # stays there until the reset
        self.assertEqual(pace_line(q, reset, reset - WEEK), 0)
        self.assertAlmostEqual(pace_line(q, reset, reset - WEEK + (WEEK - 7200) / 2), 49)
        self.assertAlmostEqual(pace_reaches(q, reset, 49), reset - WEEK + (WEEK - 7200) / 2)
        self.assertAlmostEqual(pace_rate(q, reset), 98 / 166)
        # a reset outside the night hours, or no night hours (a bare config): the line ends at the reset
        noon = reset + 11 * 3600
        self.assertEqual(line_end(q, noon), noon)
        self.assertEqual(line_end(self.cfg["quota"], reset), reset)
        # night hours within one day, and a very long night: never more than 12 hours early
        self.assertEqual(line_end({**q, "night": ("00:30", "06:00")}, reset), reset - 1800)
        self.assertEqual(line_end({**q, "night": ("12:00", "11:00")}, reset), reset - 12 * 3600)
        # your choice of 90% on the Home page, and Right now can raise it to 98%
        q90 = apply_settings(self.cfg, {"weekly_ceiling": 90}, reset)["quota"]
        self.assertEqual(q90["weekly_ceiling"], 90)
        self.assertEqual(pace_line(q90, reset, end), 90)
        week = apply_settings(self.cfg, {"weekly_ceiling": 90, "right_now": {"own_window_cap": 100, "weekly_ceiling": 98, "weekly_pace": False, "until": reset}}, reset - 3600)
        self.assertEqual(week["quota"]["weekly_ceiling"], 98)
        self.assertEqual(apply_settings(self.cfg, {"weekly_ceiling": 100}, reset)["quota"]["weekly_ceiling"], 98)

    def test_right_now_over_the_defaults(self):
        """The user's request of 2026-12-14: any numbers, and a "right now" setting over the defaults."""
        s = {"own_window_cap": 30, "night_own_window_cap": 80, "weekly_ceiling": 70,
             "right_now": {"own_window_cap": 100, "weekly_ceiling": 98, "weekly_pace": False, "until": NOW + 60}}
        q = apply_settings(self.cfg, s, NOW)["quota"]
        self.assertEqual((q["own_window_cap"], q["weekly_ceiling"], q["weekly_pace"], q.get("right_now")),
                         (97, 98, False, True))
        q = apply_settings(self.cfg, s, NOW + 61)["quota"]                    # the reset ended it
        self.assertEqual((q["weekly_ceiling"], q["weekly_pace"], q.get("right_now")), (70, True, None))
        s["right_now"] = {"own_window_cap": 50, "weekly_ceiling": 60}           # until you go back
        q = apply_settings(self.cfg, s, NOW + 10 ** 6)["quota"]
        self.assertEqual((q["own_window_cap"], q["weekly_ceiling"], q["weekly_pace"]), (50, 60, True))
        s["right_now"] = {"own_window_cap": 50, "weekly_ceiling": 99}           # broken: ignored
        self.assertIsNone(apply_settings(self.cfg, s, NOW)["quota"].get("right_now"))

    def test_gemini_limits_like_claudes(self):
        """NEXT-PLAN 6.4 (the user's wish of 2026-12-14): Gemini's quota gets the same controls."""
        lim = player_limits(self.cfg, {}, "gemini", NOW)
        q = self.cfg["quota"]
        self.assertEqual((lim["five_hour_cap"], lim["weekly_ceiling"], lim["weekly_pace"]),
                         (q["wrap_up_at"], q["weekly_ceiling"], True))       # Claude's until you set them
        mid = NOW + WEEK / 2                                                  # half way: pace line near half
        group = lambda five=0.0, five_left=3 * 3600, week=10.0, started=True: {   # noqa: E731
            "five_hour": {"used": five, "resets_at": NOW + five_left, "started": five > 0},
            "weekly": {"used": week, "resets_at": mid, "started": started}}
        self.assertIsNone(quota_gate(group(), lim, NOW, "Gemini"))
        self.assertIn("no Gemini quota reading", quota_gate(None, lim, NOW, "Gemini"))
        self.assertIn("5-hour usage is 90%", quota_gate(group(five=90), lim, NOW, "Gemini"))
        self.assertIn("too close", quota_gate(group(five=5, five_left=60), lim, NOW, "Gemini"))
        self.assertIsNone(quota_gate(group(five_left=60), lim, NOW, "Gemini"))   # not started: may start one
        self.assertIn("pace line", quota_gate(group(week=60), lim, NOW, "Gemini"))
        self.assertIsNone(quota_gate(group(week=60), lim, NOW, "Gemini", force=True))  # by hand: no pace line
        self.assertIn("ceiling", quota_gate(group(week=lim["weekly_ceiling"]), lim, NOW, "Gemini", force=True))
        self.assertIsNone(quota_gate(group(week=0, started=False), lim, NOW, "Gemini"))
        # your numbers, and Right now until its reset; agy's Claude group has its own
        s = {"players": {"gemini": {"five_hour_cap": 100, "weekly_ceiling": 50,
                                    "right_now": {"five_hour_cap": 100, "weekly_ceiling": 98,
                                                  "weekly_pace": False, "until": NOW + 60}}}}
        lim = player_limits(self.cfg, s, "gemini", NOW)
        self.assertEqual((lim["five_hour_cap"], lim["weekly_ceiling"], lim["weekly_pace"], lim["right_now"]),
                         (97, 98, False, True))
        self.assertIsNone(quota_gate(group(week=80), lim, NOW, "Gemini"))
        lim = player_limits(self.cfg, s, "gemini", NOW + 61)
        self.assertEqual((lim["five_hour_cap"], lim["weekly_ceiling"], lim["right_now"]), (97, 50, False))
        self.assertEqual(player_limits(self.cfg, s, "agy_claude", NOW)["weekly_ceiling"], q["weekly_ceiling"])
        s = {"players": {"gemini": {"five_hour_cap": 5, "weekly_ceiling": "x", "right_now": "on"}}}
        lim = player_limits(self.cfg, s, "gemini", NOW)                       # broken: the defaults
        self.assertEqual((lim["five_hour_cap"], lim["weekly_ceiling"]), (q["wrap_up_at"], q["weekly_ceiling"]))

    def test_no_pace_line_still_keeps_a_ceiling(self):
        """The user's request of 2026-12-05 (now Right now without the pace line): use what's left of the week."""
        week = apply_settings(self.cfg, {"right_now": {"own_window_cap": 100, "weekly_ceiling": 98, "weekly_pace": False, "until": NOW + 3 * 24 * 3600}}, NOW)
        self.assertEqual((week["quota"]["weekly_pace"], week["quota"]["weekly_ceiling"]), (False, 98))
        d = decide(snap(r=reading(seven=80)), week)                          # far above the 56% pace line
        self.assertEqual(d.action, "run", d.reasons)
        self.assertIn("weekly ceiling (Right now, no pace line) 98%", d.reasons[0])
        d = decide(snap(r=reading(seven=98)), week)
        self.assertEqual(d.action, "skip")
        self.assertIn("ceiling (98%)", d.reasons[0])
        # a whole-project build may start a window above the pace line too, but not at the ceiling
        step = Task("execute", "X: step 03", 10, {"keep_going": True})
        ended = reading(five_left=-6 * 3600, seven=80)
        self.assertEqual(decide_all(snap(r=ended, tasks=[step], may_start_window=True), week).action, "probe")
        self.assertEqual(decide_all(snap(r=ended, tasks=[step], may_start_window=True), self.cfg).action, "skip")
        ended = reading(five_left=-6 * 3600, seven=98)
        self.assertEqual(decide_all(snap(r=ended, tasks=[step], may_start_window=True), week).action, "skip")
        # it ends at the weekly reset, if you ticked that
        after = apply_settings(self.cfg, {"right_now": {"own_window_cap": 100, "weekly_ceiling": 98, "weekly_pace": False, "until": NOW - 1}, "own_window_cap": 80}, NOW)
        self.assertEqual((after["quota"]["weekly_pace"], after["quota"]["weekly_ceiling"],
                          after["quota"]["own_window_cap"]), (True, 98, 80))
        self.assertEqual(week["quota"]["own_window_cap"], 97)                  # and it means max windows too
        self.assertNotIn("night", self.cfg["quota"])                           # the defaults are untouched

    def test_missing_seven_day(self):
        r = reading()
        r.seven_day = None
        self.check(snap(r=r), "skip", "no 7-day reading")

    def test_nothing_to_do(self):
        self.check(snap(tasks=[]), "skip", "nothing to do")


if __name__ == "__main__":
    unittest.main()
