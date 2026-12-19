"""Acceptance tests of step 16 (G3 brief, recipe 1.1): other players' limits.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import json
import unittest
from datetime import datetime, timezone

if not (support.CODE / "steps" / "16-report.md").exists():
    raise unittest.SkipTest("step 16 isn't built yet (no v2\\steps\\16-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.engine import quota, usage  # noqa: E402

NOW = support.NOW
WEEK = 7 * 24 * 3600
RESET = "2027-01-20T12:00:00Z"
RESET_AT = datetime(2027, 1, 20, 12, 0, tzinfo=timezone.utc).timestamp()


def cfg():
    return config.load(None, support.CODE)


def agy_usage(gemini_buckets, claude_buckets=None):
    groups = [{"name": "Gemini models", "description": "Models within this group: gemini-4-neon, gemini-4-hydrogen",
               "buckets": gemini_buckets}]
    if claude_buckets is not None:
        groups.append({"name": "Claude and GPT models", "description": "Models within this group: x",
                       "buckets": claude_buckets})
    return json.dumps({"command": {"data": {"groups": groups}}})


class Limits(unittest.TestCase):
    def test_gemini_limits_like_claudes(self):
        """G001, G002: Claude's limits until set; the same gates (cap, too close, ceiling, pace line)."""
        c = cfg()
        lim = quota.player_limits(c, {}, "gemini", NOW)
        q = c["quota"]
        self.assertEqual((lim["five_hour_cap"], lim["weekly_ceiling"], lim["weekly_pace"]),
                         (q["wrap_up_at"], q["weekly_ceiling"], True))
        mid = NOW + WEEK / 2

        def group(five=0.0, five_left=3 * 3600, week=10.0, started=True):
            return {"five_hour": {"used": five, "resets_at": NOW + five_left, "started": five > 0},
                    "weekly": {"used": week, "resets_at": mid, "started": started}}

        self.assertIsNone(quota.quota_gate(group(), lim, NOW, "Gemini"))
        self.assertEqual(quota.quota_gate(None, lim, NOW, "Gemini"),
                         "no Gemini quota reading (agy usage didn't answer)")
        self.assertEqual(quota.quota_gate(group(five=90), lim, NOW, "Gemini"),
                         "Gemini's 5-hour usage is 90%, at or above its limit (85%)")
        self.assertIn("too close", quota.quota_gate(group(five=5, five_left=60), lim, NOW, "Gemini"))
        self.assertIsNone(quota.quota_gate(group(five_left=60), lim, NOW, "Gemini"))
        self.assertIn("above its pace line", quota.quota_gate(group(week=60), lim, NOW, "Gemini"))
        self.assertIsNone(quota.quota_gate(group(week=60), lim, NOW, "Gemini", force=True))
        self.assertIn("at or above its ceiling",
                      quota.quota_gate(group(week=lim["weekly_ceiling"]), lim, NOW, "Gemini", force=True))
        self.assertIsNone(quota.quota_gate(group(week=0, started=False), lim, NOW, "Gemini"))

    def test_your_numbers_and_right_now(self):
        """G001: a player's own cap (100 is 97), ceiling and Right now until its end; bad values fall back."""
        c = cfg()
        s = {"players": {"gemini": {"five_hour_cap": 100, "weekly_ceiling": 50,
                                    "right_now": {"five_hour_cap": 100, "weekly_ceiling": 98,
                                                  "weekly_pace": False, "until": NOW + 60}}}}
        lim = quota.player_limits(c, s, "gemini", NOW)
        self.assertEqual((lim["five_hour_cap"], lim["weekly_ceiling"], lim["weekly_pace"], lim["right_now"]),
                         (97, 98, False, True))
        lim = quota.player_limits(c, s, "gemini", NOW + 61)
        self.assertEqual((lim["five_hour_cap"], lim["weekly_ceiling"], lim["right_now"]), (97, 50, False))
        self.assertEqual(quota.player_limits(c, s, "agy_claude", NOW)["weekly_ceiling"],
                         c["quota"]["weekly_ceiling"])
        bad = {"players": {"gemini": {"five_hour_cap": 5, "weekly_ceiling": "x", "right_now": "on"}}}
        lim = quota.player_limits(c, bad, "gemini", NOW)
        self.assertEqual((lim["five_hour_cap"], lim["weekly_ceiling"], lim["right_now"]),
                         (c["quota"]["wrap_up_at"], c["quota"]["weekly_ceiling"], False))

    def test_claude_is_low(self):
        """G007: low means a Claude run would wait: at the ceiling, above the pace line, or past the wrap-up point."""
        c = cfg()
        self.assertIsNone(quota.claude_low(None, c, NOW))
        r = usage.Reading(None, usage.Window(98.0, NOW + WEEK / 2), NOW)
        self.assertEqual(quota.claude_low(r, c, NOW), "Claude's week is at 98%, its ceiling")
        r = usage.Reading(usage.Window(90.0, NOW + 3600), usage.Window(1.0, NOW + WEEK / 2), NOW)
        self.assertEqual(quota.claude_low(r, c, NOW), "Claude's 5-hour window is at 90%")
        r = usage.Reading(usage.Window(10.0, NOW + 3600), usage.Window(1.0, NOW + WEEK / 2), NOW)
        self.assertIsNone(quota.claude_low(r, c, NOW))


class Readings(unittest.TestCase):
    def test_agy_usage_is_parsed(self):
        """G023, G024: the Gemini group at the top, agy's Claude group as claude_group; a NaN bucket is skipped."""
        text = agy_usage([{"window": "5h", "remaining_fraction": 0.75, "reset_time": RESET},
                          {"window": "weekly", "remaining_fraction": float("nan"), "reset_time": RESET}],
                         [{"window": "weekly", "remaining_fraction": 0.5, "reset_time": RESET}])
        r = quota.parse_quota(text, NOW)
        self.assertEqual(r["at"], NOW)
        self.assertEqual(r["five_hour"], {"used": 25.0, "resets_at": RESET_AT, "started": True})
        self.assertNotIn("weekly", r)
        self.assertEqual(r["models"], "gemini-4-neon, gemini-4-hydrogen")
        self.assertEqual(r["claude_group"]["weekly"]["used"], 50.0)
        self.assertIs(quota.group_of(r, "gemini"), r)
        self.assertIs(quota.group_of(r, "agy_claude"), r["claude_group"])
        self.assertIsNone(quota.group_of(None, "gemini"))

    def test_text_that_is_not_a_reading(self):
        """G023: broken text, no Gemini group, or a group with no usable bucket gives None."""
        self.assertIsNone(quota.parse_quota("not json", NOW))
        self.assertIsNone(quota.parse_quota(json.dumps({"command": {}}), NOW))
        self.assertIsNone(quota.parse_quota(agy_usage([{"window": "5h", "remaining_fraction": "x",
                                                        "reset_time": RESET}]), NOW))

    def test_readings_are_kept_ten_minutes(self):
        """G025: agy is asked when the saved reading is 600 seconds old, not before."""
        text = agy_usage([{"window": "5h", "remaining_fraction": 0.75, "reset_time": RESET}])
        asked = []

        def read():
            asked.append(1)
            return text

        with support.temp_root() as state:
            self.assertEqual(quota.fresh_quota(state, NOW, read)["at"], NOW)
            self.assertEqual(quota.fresh_quota(state, NOW + 599, read)["at"], NOW)
            self.assertEqual(len(asked), 1)
            self.assertEqual(quota.fresh_quota(state, NOW + 600, read)["at"], NOW + 600)
            self.assertEqual(len(asked), 2)
            self.assertTrue((state / "gemini_usage.json").exists())

    def test_an_old_reading_when_agy_cant_answer(self):
        """G025, call 4: the saved reading when agy gives nothing, but never one over a week old."""
        text = agy_usage([{"window": "5h", "remaining_fraction": 0.75, "reset_time": RESET}])
        with support.temp_root() as state:
            self.assertIsNone(quota.fresh_quota(state, NOW, lambda: None))
            quota.fresh_quota(state, NOW, lambda: text)
            self.assertEqual(quota.fresh_quota(state, NOW + 3600, lambda: None)["at"], NOW)
            self.assertEqual(quota.fresh_quota(state, NOW + 3600, lambda: "broken")["at"], NOW)
            self.assertIsNone(quota.fresh_quota(state, NOW + 8 * 24 * 3600, lambda: None))
            (state / "gemini_usage.json").write_text("{broken", encoding="utf-8")
            self.assertIsNone(quota.fresh_quota(state, NOW + 3600, lambda: None))


if __name__ == "__main__":
    unittest.main()
