"""Acceptance tests of step 15 (G3 brief, recipe 1.1): Claude's limits.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import copy
import time
import unittest

if not (support.CODE / "steps" / "15-report.md").exists():
    raise unittest.SkipTest("step 15 isn't built yet (no v2\\steps\\15-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.engine import quota, usage  # noqa: E402

NOW = support.NOW
DAY = 24 * 3600


def cfg():
    return config.load(None, support.CODE)


class Settings(unittest.TestCase):
    def test_applying_settings_never_changes_the_config(self):
        """F003, Q023, Q054: the settings give a new config with the period and night hours; the config stays."""
        c = cfg()
        before = copy.deepcopy(dict(c))
        out = quota.apply_settings(c, {"own_window_cap": 80, "weekly_ceiling": 90}, NOW)
        self.assertEqual(dict(c), before)
        q = out["quota"]
        self.assertEqual((q["own_window_cap"], q["weekly_ceiling"]), (80, 90))
        self.assertIn(q["period"], ("day", "night"))
        self.assertEqual(tuple(q["night"]), ("23:00", "08:00"))

    def test_a_cap_of_100_is_97_and_bad_caps_fall_back(self):
        """Q025, Q052, Q084: 100 applies as 97; 5, 101, text, true and 55.5 fall back to 30."""
        self.assertEqual(quota.apply_settings(cfg(), {"own_window_cap": 100}, NOW)["quota"]["own_window_cap"], 97)
        for bad in (5, 101, "text", True, 55.5):
            self.assertEqual(quota.apply_settings(cfg(), {"own_window_cap": bad}, NOW)["quota"]["own_window_cap"],
                             30, bad)
        self.assertEqual(quota.apply_settings(cfg(), None, NOW)["quota"]["own_window_cap"], 30)

    def test_right_now_applies_until_its_end(self):
        """Q024: Right now sets the cap, ceiling and pace line until its end time; a broken one is off."""
        s = {"right_now": {"own_window_cap": 100, "weekly_ceiling": 95, "weekly_pace": False, "until": NOW + 3600}}
        q = quota.apply_settings(cfg(), s, NOW)["quota"]
        self.assertEqual((q["own_window_cap"], q["weekly_ceiling"], q["weekly_pace"], q.get("right_now")),
                         (97, 95, False, True))
        q = quota.apply_settings(cfg(), s, NOW + 3600)["quota"]
        self.assertFalse(q.get("right_now", False))
        self.assertEqual((q["own_window_cap"], q["weekly_pace"]), (30, True))
        self.assertIsNone(quota.right_now({"right_now": {"own_window_cap": "lots", "weekly_ceiling": 95}}, NOW))

    def test_a_night_choice_applies_only_at_night(self):
        """Q054, Q055: night is 23:00 to 08:00 local time; the night's cap applies then, the day's otherwise."""
        s = {"own_window_cap": 30, "night_own_window_cap": 100}
        night = time.mktime((2027, 1, 13, 2, 0, 0, 0, 0, -1))
        day = time.mktime((2027, 1, 13, 14, 0, 0, 0, 0, -1))
        self.assertEqual(quota.period_at(s, night), "night")
        self.assertEqual(quota.period_at(s, day), "day")
        self.assertEqual(quota.apply_settings(cfg(), s, night)["quota"]["own_window_cap"], 97)
        self.assertEqual(quota.apply_settings(cfg(), s, day)["quota"]["own_window_cap"], 30)
        self.assertEqual(quota.night_hours({"night_start": "25:00", "night_end": "08:00"}), ("23:00", "08:00"))


class PaceLine(unittest.TestCase):
    def test_the_line_rises_evenly_to_the_ceiling(self):
        """Q022, Q026: from 0 at the week's start to the ceiling at its end; without the pace line, the ceiling."""
        q = {"weekly_ceiling": 98, "weekly_pace": True}
        reset = NOW + 3.5 * DAY
        self.assertAlmostEqual(quota.pace_line(q, reset, NOW), 49.0)
        self.assertAlmostEqual(quota.pace_line(q, reset, reset + 10), 98.0)
        self.assertAlmostEqual(quota.pace_reaches(q, reset, 49.0), NOW)
        off = {"weekly_ceiling": 98, "weekly_pace": False}
        self.assertEqual(quota.pace_line(off, reset, NOW), 98)
        self.assertEqual(quota.pace_name(q), "pace line")
        self.assertEqual(quota.pace_name(off), "weekly ceiling (Right now, no pace line)")

    def test_the_line_ends_as_the_night_of_the_reset_begins(self):
        """Q022, Q068: a reset at 01:00 with nights from 23:00 ends the line at 23:00; a noon reset at the reset."""
        q = {"weekly_ceiling": 98, "weekly_pace": True, "night": ("23:00", "08:00")}
        reset = time.mktime((2027, 1, 13, 1, 0, 0, 0, 0, -1))
        noon = time.mktime((2027, 1, 13, 12, 0, 0, 0, 0, -1))
        self.assertEqual(quota.line_end(q, reset), reset - 2 * 3600)
        self.assertEqual(quota.line_end(q, noon), noon)


class OwnWindows(unittest.TestCase):
    def test_limits_in_a_window_idle_runs_started(self):
        """Q053: wrap up at the cap and stop 3 points above it (never above 99); otherwise the same config."""
        c = cfg()
        self.assertIs(quota.run_config(c, False), c)
        q = quota.run_config(c, True)["quota"]
        self.assertEqual((q["wrap_up_at"], q["hard_stop_at"]), (30, 33))
        q = quota.run_config(quota.apply_settings(c, {"own_window_cap": 100}, NOW), True)["quota"]
        self.assertEqual((q["wrap_up_at"], q["hard_stop_at"]), (97, 99))
        self.assertEqual(c["quota"]["wrap_up_at"], 85)

    def test_a_window_is_ours_only_near_a_remembered_reset(self):
        """Q060: a window counts as the runs' own while active and within 10 minutes of a remembered reset."""
        r = usage.Reading(usage.Window(10.0, NOW + 3600), None, NOW)
        self.assertTrue(quota.is_own_window(r, [NOW + 3600 + 300], NOW))
        self.assertFalse(quota.is_own_window(r, [NOW + 3600 + 700], NOW))
        self.assertFalse(quota.is_own_window(r, [NOW + 3600], NOW + 3600))

    def test_the_pages_limit_values(self):
        """Q083, Q092, Q093: caps are whole numbers 10 to 100, the week's end 10 to 98 (99 is refused)."""
        self.assertIsNone(quota.limit_value("week_ceiling", 99))
        self.assertEqual(quota.limit_value("week_ceiling", 90), 90)
        self.assertIsNone(quota.limit_value("window_cap", 9))
        self.assertEqual(quota.limit_value("window_cap", 55), 55)
        self.assertEqual(quota.limit_value("window_cap", 100), 100)
        self.assertEqual([v for v, _ in quota.CAP_CHOICES], [30, 80, 100])
        self.assertEqual([v for v, _ in quota.WEEK_CHOICES], [98, 90])

    def test_run_now_ends_at_the_reset(self):
        """Run now (SPEC 5.2) lasts until the window's reset, or until its own end."""
        r = usage.Reading(usage.Window(10.0, NOW + 600), None, NOW)
        self.assertTrue(quota.run_now_on({"until": None, "at": NOW}, r, NOW))
        self.assertFalse(quota.run_now_on({"until": None, "at": NOW}, r, NOW + 600))
        self.assertTrue(quota.run_now_on({"until": NOW + 600, "at": NOW}, None, NOW + 599))
        self.assertFalse(quota.run_now_on({"until": NOW + 600, "at": NOW}, None, NOW + 600))
        self.assertFalse(quota.run_now_on(None, r, NOW))


if __name__ == "__main__":
    unittest.main()
