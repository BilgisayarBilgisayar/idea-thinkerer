"""Claude's limits and other players' limits: engine\\quota.py (G3 brief, steps 15 and 16). v1's pace, cap, night and Right now cases rebuilt on the
new functions, plus the brief's extra cases: bad settings of any type, bad numbers in Right now, the week card's
rows as data, Run now's end. Local times are built with time.mktime so the tests pass in any time zone."""
import support  # noqa: F401

import copy
import json
import math
import threading
import time
import unittest
from datetime import datetime, timezone

from thinkerer import config
from thinkerer.engine import quota
from thinkerer.engine.usage import Reading, Window
from thinkerer.store import files
from thinkerer.store.runs import LATEST

NOW = support.NOW
DAY = 24 * 3600
WEEK = 7 * DAY


def at(hour: int, minute: int = 0, day: int = 13) -> float:
    """Local time on 2027-01-<day>."""
    return time.mktime((2027, 1, day, hour, minute, 0, 0, 0, -1))


def cfg() -> config.Config:
    return config.load(None, support.CODE)


class Settings(unittest.TestCase):
    def test_applying_settings_leaves_the_config_alone_and_keeps_its_problems(self) -> None:
        """F003, Q023: a new config comes back; the one given is equal to its copy from before, problems and all."""
        c = cfg()
        c.problems.append("something")
        before, problems = copy.deepcopy(dict(c)), list(c.problems)
        out = quota.apply_settings(c, {"own_window_cap": 80, "weekly_ceiling": 90, "right_now": {
            "own_window_cap": 50, "weekly_ceiling": 60}}, NOW)
        self.assertEqual((dict(c), c.problems), (before, problems))
        self.assertIsNot(out, c)
        self.assertIsNot(out["quota"], c["quota"])
        self.assertIsInstance(out, config.Config)
        self.assertEqual(out.problems, problems)
        self.assertNotIn("night", c["quota"])

    def test_settings_of_any_type_are_no_settings(self) -> None:
        """F003, Q052: settings that are not a dict change nothing but the period and the night hours."""
        for odd in (None, [], "text", 5, True, [("own_window_cap", 80)]):
            q = quota.apply_settings(cfg(), odd, NOW)["quota"]
            self.assertEqual((q["own_window_cap"], q["weekly_ceiling"], q["weekly_pace"]), (30, 98, True), odd)
            self.assertEqual(tuple(q["night"]), ("23:00", "08:00"))

    def test_the_cap_is_any_whole_number_10_to_100_and_100_applies_as_97(self) -> None:
        """Q052, Q025, Q084: 55 applies; 100 is 97; 5, 101, text, true and 55.5 fall back to 30; so do NaN and None."""
        def cap(value: object) -> object:
            return quota.apply_settings(cfg(), {"own_window_cap": value}, NOW)["quota"]["own_window_cap"]
        self.assertEqual([cap(v) for v in (10, 55, 80, 96, 97, 98, 100)], [10, 55, 80, 96, 97, 97, 97])
        self.assertEqual([cap(v) for v in ("80", "80%", 80.0)], [80, 80, 80])       # v1's whole-number parser
        for bad in (5, 9, 101, "text", True, False, 55.5, float("nan"), float("inf"), None, [80], {"a": 1}, ""):
            self.assertEqual(cap(bad), 30, bad)
        self.assertEqual(cap(100), 97)

    def test_the_weekly_ceiling_is_10_to_98(self) -> None:
        """Q023, Q093: 98 by default; 90 and 10 apply; 99, 100, 9, text and true fall back to the config's."""
        def week(value: object) -> object:
            return quota.apply_settings(cfg(), {"weekly_ceiling": value}, NOW)["quota"]["weekly_ceiling"]
        self.assertEqual([week(v) for v in (10, 75, 90, 98)], [10, 75, 90, 98])
        for bad in (99, 100, 9, "lots", True, 90.5, None, float("nan")):
            self.assertEqual(week(bad), 98, bad)

    def test_a_night_choice_follows_the_day_until_there_is_one(self) -> None:
        """Q055: the night uses its own cap once it exists; before that the day's; a bad night choice is the default."""
        night, day = at(2), at(14)
        only_day = {"own_window_cap": 80}
        self.assertEqual(quota.apply_settings(cfg(), only_day, night)["quota"]["own_window_cap"], 80)
        both = {"own_window_cap": 80, "night_own_window_cap": 100}
        q = quota.apply_settings(cfg(), both, night)["quota"]
        self.assertEqual((q["own_window_cap"], q["period"]), (97, "night"))
        q = quota.apply_settings(cfg(), both, day)["quota"]
        self.assertEqual((q["own_window_cap"], q["period"]), (80, "day"))
        broken = {"own_window_cap": 80, "night_own_window_cap": "lots"}
        self.assertEqual(quota.apply_settings(cfg(), broken, night)["quota"]["own_window_cap"], 30)
        self.assertEqual(quota.period_settings(both, "night"), {"own_window_cap": 100})
        self.assertEqual(quota.period_settings(both, "day"), {"own_window_cap": 80})
        self.assertEqual(quota.period_settings(only_day, "night"), {"own_window_cap": 80})
        self.assertEqual(quota.period_settings(None, "night"), {"own_window_cap": None})

    def test_right_now_applies_over_day_and_night_until_its_end(self) -> None:
        """Q024: the cap, ceiling and pace line of Right now win over the choices, by day and at night."""
        s = {"own_window_cap": 30, "night_own_window_cap": 80, "weekly_ceiling": 70,
             "right_now": {"own_window_cap": 100, "weekly_ceiling": 98, "weekly_pace": False, "until": NOW + 60}}
        for t in (at(2), at(14)):
            s["right_now"]["until"] = t + 60
            q = quota.apply_settings(cfg(), s, t)["quota"]
            self.assertEqual((q["own_window_cap"], q["weekly_ceiling"], q["weekly_pace"], q["right_now"]),
                             (97, 98, False, True))
            q = quota.apply_settings(cfg(), s, t + 61)["quota"]                      # its end has passed
            self.assertEqual((q["weekly_ceiling"], q["weekly_pace"], q.get("right_now")), (70, True, None))
        s["right_now"] = {"own_window_cap": 50, "weekly_ceiling": 60}                # until you go back
        q = quota.apply_settings(cfg(), s, NOW + 10 ** 6)["quota"]
        self.assertEqual((q["own_window_cap"], q["weekly_ceiling"], q["weekly_pace"]), (50, 60, True))

    def test_right_now_checks_its_numbers(self) -> None:
        """Q024, Q092: a cap or ceiling that is not acceptable, or a Right now that is not a dict, is off."""
        good = {"own_window_cap": 100, "weekly_ceiling": 95}
        self.assertEqual(quota.right_now({"right_now": good}, NOW),
                         {"own_window_cap": 100, "weekly_ceiling": 95, "weekly_pace": True, "until": None})
        for bad in ({"own_window_cap": 50, "weekly_ceiling": 99}, {"own_window_cap": 5, "weekly_ceiling": 90},
                    {"own_window_cap": "lots", "weekly_ceiling": 95}, {"own_window_cap": True, "weekly_ceiling": 95},
                    {"own_window_cap": 50}, {"weekly_ceiling": 90}, {}, [], "on", 5, True, None):
            self.assertIsNone(quota.right_now({"right_now": bad}, NOW), bad)
            self.assertIsNone(quota.apply_settings(cfg(), {"right_now": bad}, NOW)["quota"].get("right_now"), bad)
        for not_settings in (None, [], "x", 3):
            self.assertIsNone(quota.right_now(not_settings, NOW))
        self.assertIs(quota.right_now({"right_now": {**good, "weekly_pace": "no"}}, NOW)["weekly_pace"], True)
        self.assertIs(quota.right_now({"right_now": {**good, "weekly_pace": False}}, NOW)["weekly_pace"], False)

    def test_right_nows_end_time(self) -> None:
        """Q024, brief silent question 1: a number ends it (at that moment); text, true, NaN and infinity mean no end."""
        good = {"own_window_cap": 50, "weekly_ceiling": 60}
        r = quota.right_now({"right_now": {**good, "until": NOW + 5}}, NOW)
        self.assertIsNotNone(r)
        assert r is not None
        self.assertEqual(r["until"], NOW + 5)
        self.assertIsNone(quota.right_now({"right_now": {**good, "until": NOW + 5}}, NOW + 5))       # at its end: off
        self.assertIsNone(quota.right_now({"right_now": {**good, "until": NOW - 1}}, NOW))
        self.assertIsNone(quota.right_now({"right_now": {**good, "until": 0}}, NOW))
        for odd in ("tomorrow", True, False, float("nan"), float("inf"), float("-inf"), [1], {}):
            r = quota.right_now({"right_now": {**good, "until": odd}}, NOW + 10 ** 7)
            self.assertIsNotNone(r, odd)
            assert r is not None
            self.assertIsNone(r["until"], odd)
        r = quota.right_now({"right_now": {**good, "until": LATEST * 2}}, NOW)                       # beyond any time
        assert r is not None
        self.assertIsNone(r["until"])


class Nights(unittest.TestCase):
    def test_night_is_23_to_8_local_time(self) -> None:
        """Q054: 22:59 is day, 23:00 night, 07:59 night, 08:00 day."""
        got = [quota.period_at({}, at(h, m)) for h, m in ((22, 59), (23, 0), (3, 0), (7, 59), (8, 0), (12, 0))]
        self.assertEqual(got, ["day", "night", "night", "night", "day", "day"])

    def test_the_user_can_set_other_hours_that_may_span_midnight_or_not(self) -> None:
        """Q054: hours within one day, and hours across midnight."""
        within = {"night_start": "01:00", "night_end": "06:30"}
        self.assertEqual([quota.period_at(within, at(h, m)) for h, m in ((0, 59), (1, 0), (6, 29), (6, 30), (23, 30))],
                         ["day", "night", "night", "day", "day"])
        across = {"night_start": "22:00", "night_end": "02:00"}
        self.assertEqual([quota.period_at(across, at(h, m)) for h, m in ((21, 59), (22, 0), (0, 0), (1, 59), (2, 0))],
                         ["day", "night", "night", "night", "day"])
        self.assertEqual(quota.night_hours(within), ("01:00", "06:30"))

    def test_unreadable_hours_are_the_defaults(self) -> None:
        """Q054: bad, missing, equal or non-text hours fall back to 23:00-08:00."""
        default = ("23:00", "08:00")
        for s in ({"night_start": "25:00", "night_end": "08:00"}, {"night_start": "x", "night_end": "y"},
                  {"night_start": "23:00"}, {"night_end": "08:00"}, {"night_start": "07:00", "night_end": "07:00"},
                  {"night_start": 23, "night_end": 8}, {"night_start": "7:00", "night_end": "08:00"},
                  {"night_start": "23:00\n", "night_end": "08:00"}, {"night_start": "23:60", "night_end": "08:00"},
                  None, [], "x", 4):
            self.assertEqual(quota.night_hours(s), default, s)
        self.assertEqual(quota.period_at({"night_start": "25:00", "night_end": "x"}, at(23)), "night")
        self.assertEqual(quota.NIGHT_HOURS, default)

    def test_the_hours_given_to_apply_settings_are_kept_in_the_config(self) -> None:
        """Q054: quota["night"] carries the hours (the pace line needs them), as a pair."""
        q = quota.apply_settings(cfg(), {"night_start": "22:00", "night_end": "06:00"}, NOW)["quota"]
        self.assertEqual(tuple(q["night"]), ("22:00", "06:00"))


class PaceLine(unittest.TestCase):
    def setUp(self) -> None:
        self.reset = at(1)                                                # Wednesday-style 01:00 reset
        self.q = quota.apply_settings(cfg(), {}, self.reset - 3 * DAY)["quota"]

    def test_the_line_ends_as_the_night_of_the_reset_begins(self) -> None:
        """Q022: 98 by default; a 01:00 reset with nights from 23:00 ends the line at 23:00 and it stays there."""
        q, reset = self.q, self.reset
        end = reset - 2 * 3600
        self.assertEqual((tuple(q["night"]), q["weekly_ceiling"]), (("23:00", "08:00"), 98))
        self.assertEqual(quota.line_end(q, reset), end)
        self.assertEqual(quota.pace_line(q, reset, end), 98)
        self.assertEqual(quota.pace_line(q, reset, end + 3600), 98)
        self.assertEqual(quota.pace_line(q, reset, reset - WEEK), 0)
        self.assertEqual(quota.pace_line(q, reset, reset - WEEK - 99), 0)
        self.assertAlmostEqual(quota.pace_line(q, reset, reset - WEEK + (WEEK - 7200) / 2), 49)
        self.assertAlmostEqual(quota.pace_reaches(q, reset, 49), reset - WEEK + (WEEK - 7200) / 2)
        self.assertAlmostEqual(quota.pace_rate(q, reset), 98 / 166)

    def test_a_reset_outside_the_night_or_no_night_ends_at_the_reset(self) -> None:
        """Q022: noon, a bare config and a bad night pair all end the line at the reset."""
        noon = at(12)
        self.assertEqual(quota.line_end(self.q, noon), noon)
        self.assertEqual(quota.line_end(cfg()["quota"], self.reset), self.reset)
        for odd in (None, (), ("23:00",), ("x", "y"), ("25:00", "08:00"), "2300", 5):
            self.assertEqual(quota.line_end({**self.q, "night": odd}, self.reset), self.reset, odd)

    def test_the_line_is_never_more_than_12_hours_early(self) -> None:
        """Q022: other night hours, a night inside one day, and a very long night."""
        q, reset = self.q, self.reset
        self.assertEqual(quota.line_end({**q, "night": ("00:30", "06:00")}, reset), reset - 1800)
        self.assertEqual(quota.line_end({**q, "night": ("12:00", "11:00")}, reset), reset - 12 * 3600)
        self.assertEqual(quota.line_end({**q, "night": ("01:00", "06:00")}, reset), reset)        # begins at the reset
        self.assertEqual(quota.line_end({**q, "night": ("00:00", "06:00")}, at(0, 0)), at(0, 0))

    def test_the_choice_of_90_and_right_now_change_the_ceiling(self) -> None:
        """Q022, Q023: 90 is the line's top; Right now can raise it to 98 without the line."""
        reset = self.reset
        q90 = quota.apply_settings(cfg(), {"weekly_ceiling": 90}, reset)["quota"]
        self.assertEqual(quota.pace_line(q90, reset, quota.line_end(q90, reset)), 90)
        s = {"weekly_ceiling": 90, "right_now": {"own_window_cap": 100, "weekly_ceiling": 98, "weekly_pace": False,
                                                 "until": reset}}
        week = quota.apply_settings(cfg(), s, reset - 3600)["quota"]
        self.assertEqual(week["weekly_ceiling"], 98)
        self.assertEqual(quota.apply_settings(cfg(), {"weekly_ceiling": 100}, reset)["quota"]["weekly_ceiling"], 98)

    def test_the_line_rises_evenly(self) -> None:
        """Q022, Q026: half way through a week that ends at its reset, a line of 98 is at 49."""
        q, reset = {"weekly_ceiling": 98, "weekly_pace": True}, NOW + 3.5 * DAY
        self.assertAlmostEqual(quota.pace_line(q, reset, NOW), 49.0)
        self.assertAlmostEqual(quota.pace_line(q, reset, reset + 10), 98.0)
        self.assertAlmostEqual(quota.pace_reaches(q, reset, 49.0), NOW)
        self.assertEqual(quota.pace_reaches(q, reset, 500), reset)           # never past the end
        self.assertEqual(quota.pace_reaches(q, reset, -5), reset - WEEK)     # never before the start
        self.assertAlmostEqual(quota.pace_rate(q, reset), 98 / 168)

    def test_without_the_pace_line_the_ceiling_is_the_line(self) -> None:
        """Q026: Right now without the pace line: the ceiling at every moment, and the reason's words."""
        reset = NOW + 3.5 * DAY
        off = {"weekly_ceiling": 98, "weekly_pace": False}
        self.assertEqual([quota.pace_line(off, reset, t) for t in (reset - WEEK, NOW, reset + 5)], [98, 98, 98])
        self.assertEqual(quota.pace_name(off), "weekly ceiling (Right now, no pace line)")
        self.assertEqual(quota.pace_name({"weekly_ceiling": 98}), "pace line")
        self.assertEqual(quota.pace_name({"weekly_ceiling": 98, "weekly_pace": True}), "pace line")


class WeekRows(unittest.TestCase):
    def setUp(self) -> None:
        self.reset = at(12)                                          # noon: the line ends at the reset
        self.now = self.reset - 3 * DAY                              # 4/7 through the week: the line is at 56%
        self.q = quota.apply_settings(cfg(), {}, self.now)["quota"]

    def rows(self, used: float, q: dict[str, object] | None = None, resets: float | None = None) -> list[dict[str, object]]:
        seven = Window(used, self.reset if resets is None else resets)
        return quota.week_rows(q if q is not None else self.q, seven, self.now)

    @staticmethod
    def texts(rows: list[dict[str, object]]) -> list[str]:
        return [str(r["text"]) for r in rows]

    def test_no_reading_or_an_ended_week_gives_no_rows(self) -> None:
        """Q067: with no week reading, or a week that has reset, there is nothing to draw."""
        self.assertEqual(quota.week_rows(self.q, None, self.now), [])
        self.assertEqual(self.rows(40, resets=self.now), [])
        self.assertEqual(self.rows(40, resets=self.now - 10), [])

    def test_above_the_pace_line(self) -> None:
        """Q067: you are here, each further percent with its opening time, the resume time in bold, the kept top,
        the used rows below collapsed, the pace line's row, and the line's end."""
        rows = self.rows(62)
        text = self.texts(rows)
        self.assertEqual(text[0], "99–100%: idle runs never use this; it is yours")
        self.assertEqual([r["at"] for r in rows][0], None)
        here = [r for r in rows if r["text"] == "you are here: 62% used"]
        self.assertEqual(len(here), 1)
        resume = quota.pace_reaches(self.q, self.reset, 62)
        self.assertEqual((here[0]["at"], here[0]["bold"]), (resume, True))
        self.assertEqual([r["bold"] for r in rows].count(True), 1)
        opens = f"63% opens {time.strftime('%a %H:%M', time.localtime(quota.pace_reaches(self.q, self.reset, 63)))}"
        self.assertIn(opens, text)
        row63 = rows[text.index(opens)]
        self.assertEqual(row63["at"], quota.pace_reaches(self.q, self.reset, 63))
        self.assertTrue(any(t == "0–52%: used" for t in text))                      # the bar starts below the line
        self.assertEqual(sum(1 for t in text if "pace line now (56.0%)" in t), 1)
        self.assertFalse(any("open now" in t and not t.startswith("5") for t in text))
        self.assertEqual(text[-2], "0–52%: used")
        self.assertEqual(text[-1], "the pace line reaches 98% at the reset")
        self.assertEqual(rows[-1]["at"], self.reset)
        used = [t for t in text if " used" in t and not t.startswith("0–") and "never use" not in t]
        self.assertEqual(len(used), 62 - 52)                                        # 53 to 62

    def test_under_the_pace_line(self) -> None:
        """Q067: rows up to the line are open now, the ones above it open later, nothing is bold."""
        rows = self.rows(40)
        text = self.texts(rows)
        self.assertIn("41% open now", text)
        self.assertIn("56% open now ← pace line now (56.0%)", text)
        self.assertFalse(any(t.startswith("57% open now") for t in text))
        self.assertTrue(any(t.startswith("57% opens ") for t in text))
        self.assertEqual([r["bold"] for r in rows].count(True), 0)
        self.assertEqual([r["at"] for r in rows if str(r["text"]).startswith("41%")], [None])

    def test_the_line_ends_as_the_night_begins(self) -> None:
        """Q068: a reset at 01:00 ends the line at 23:00 before; the last row says so; the ceiling of 90 moves the kept top."""
        reset = at(1)
        now = reset - 13 * 3600 - 0                                   # Tuesday-style noon, 13 hours before
        q = quota.apply_settings(cfg(), {}, now)["quota"]
        rows = quota.week_rows(q, Window(80, reset), now)
        last = rows[-1]
        self.assertEqual(last["at"], reset - 2 * 3600)
        shown = time.strftime("%a %H:%M", time.localtime(reset - 2 * 3600))
        self.assertEqual(last["text"], f"the pace line reaches 98% at {shown}, as your night begins")
        self.assertTrue(any(str(r["text"]) == "98% opens " + shown for r in rows) or
                        any(str(r["text"]).startswith("98% open") for r in rows))
        self.assertIn(f"you are here: 80% used", self.texts(rows))
        q90 = quota.apply_settings(cfg(), {"weekly_ceiling": 90}, now)["quota"]
        rows90 = quota.week_rows(q90, Window(80, reset), now)
        self.assertEqual(rows90[0]["text"], "91–100%: idle runs never use this; it is yours")
        self.assertTrue(str(rows90[-1]["text"]).startswith("the pace line reaches 90% at "))

    def test_right_now_without_the_pace_line_opens_everything(self) -> None:
        """Q067: with no pace line every percent up to the ceiling is open now, and the last row says why."""
        q = quota.apply_settings(cfg(), {"right_now": {"own_window_cap": 100, "weekly_ceiling": 98,
                                                      "weekly_pace": False}}, self.now)["quota"]
        rows = self.rows(40, q)
        text = self.texts(rows)
        self.assertIn("98% open now", text)
        self.assertIn("41% open now", text)
        self.assertFalse(any("pace line now" in t for t in text))
        self.assertTrue(text[-1].startswith("no pace line (Right now is on)"))
        self.assertEqual(rows[-1]["at"], None)
        self.assertEqual([r["bold"] for r in rows].count(True), 0)

    def test_a_new_week_has_all_98_rows_and_says_it_has_just_begun(self) -> None:
        """Q067: used under 1%: every percent is a row, and the base row says the week has just begun."""
        now = self.reset - WEEK + 3600
        q = quota.apply_settings(cfg(), {}, now)["quota"]
        rows = quota.week_rows(q, Window(0.4, self.reset), now)
        text = self.texts(rows)
        self.assertEqual(len(rows), 1 + 98 + 1 + 1)                    # the kept top, 98 rows, the base, the line's end
        self.assertIn("you are here: 0.4% used, the week has just begun", text)
        self.assertTrue(any(t.startswith("1% opens ") for t in text))
        self.assertFalse(any(t.startswith("0–0%") for t in text))
        self.assertTrue(any("pace line now (0.6%)" in t for t in text))

    def test_over_the_ceiling_and_at_the_top(self) -> None:
        """Q067: usage above the ceiling shows used rows only; a ceiling that is the whole bar has no kept top."""
        text = self.texts(self.rows(99.5))
        self.assertFalse(any("open" in t for t in text))
        self.assertTrue(any(t.startswith("0–") and t.endswith("%: used") for t in text))
        text = self.texts(self.rows(30, {**self.q, "weekly_ceiling": 100}))
        self.assertFalse(any("never use this" in t for t in text))

    def test_every_row_has_text_at_and_bold(self) -> None:
        """Q067: a row is {"text": str, "at": float | None, "bold": bool}, nothing else."""
        for used in (0.2, 40, 62, 120):
            for row in self.rows(used):
                self.assertEqual(set(row), {"text", "at", "bold"})
                self.assertIsInstance(row["text"], str)
                self.assertTrue(row["at"] is None or isinstance(row["at"], float))
                self.assertIsInstance(row["bold"], bool)


class OwnWindows(unittest.TestCase):
    def test_limits_in_a_window_idle_runs_started(self) -> None:
        """Q053: wrap up at the cap and stop 3 points above it (never above 99); your windows keep the config."""
        c = cfg()
        for choice, wrap, hard in ((30, 30, 33), (80, 80, 83), (100, 97, 99), (96, 96, 99)):
            applied = quota.apply_settings(c, {"own_window_cap": choice}, NOW)
            q = quota.run_config(applied, True)["quota"]
            self.assertEqual((q["wrap_up_at"], q["hard_stop_at"]), (wrap, hard), choice)
            self.assertIs(quota.run_config(applied, False), applied)
            self.assertEqual(applied["quota"]["wrap_up_at"], 85)                 # not changed by run_config
        self.assertEqual(c["quota"]["own_window_cap"], 30)

    def test_run_config_is_a_copy_that_keeps_the_problems(self) -> None:
        """Q053: the config of an own window is a Config of its own; the original is untouched."""
        c = cfg()
        c.problems.append("p")
        out = quota.run_config(c, True)
        self.assertIsInstance(out, config.Config)
        self.assertEqual(out.problems, ["p"])
        self.assertIsNot(out, c)
        self.assertEqual((c["quota"]["wrap_up_at"], c["quota"]["hard_stop_at"]), (85, 88))
        self.assertEqual(out["models"], c["models"])

    def test_a_window_is_ours_only_near_a_remembered_reset(self) -> None:
        """Q060: active, and within 10 minutes of a remembered reset; ended, far, none or no reading is not ours."""
        r = Reading(Window(10.0, NOW + 3600), None, NOW)
        self.assertTrue(quota.is_own_window(r, [NOW + 3600 + 300], NOW))
        self.assertTrue(quota.is_own_window(r, [NOW + 3600 - 599], NOW))
        self.assertFalse(quota.is_own_window(r, [NOW + 3600 + 600], NOW))
        self.assertFalse(quota.is_own_window(r, [NOW + 3600 + 700], NOW))
        self.assertFalse(quota.is_own_window(r, [NOW + 3600], NOW + 3600))          # ended
        self.assertFalse(quota.is_own_window(r, [], NOW))
        self.assertFalse(quota.is_own_window(None, [NOW + 3600], NOW))
        self.assertFalse(quota.is_own_window(Reading(None, Window(1, NOW + 3600), NOW), [NOW + 3600], NOW))
        self.assertTrue(quota.is_own_window(r, [NOW - DAY, NOW + 3600], NOW))
        junk = [None, "x", True, float("nan"), float("inf"), [1]]
        self.assertFalse(quota.is_own_window(r, junk, NOW))                          # type: ignore[arg-type]
        self.assertTrue(quota.is_own_window(r, [*junk, NOW + 3600], NOW))            # type: ignore[list-item]

    def test_a_whole_number_too_big_for_a_float_is_ignored(self) -> None:
        """Q060 (G3 check S10, RECIPE 8.1): a remembered reset of 10**400 in meta.json is ignored like NaN, never an
        OverflowError."""
        r = Reading(Window(10.0, NOW + 3600), None, NOW)
        self.assertFalse(quota.is_own_window(r, [10 ** 400], NOW))
        self.assertTrue(quota.is_own_window(r, [10 ** 400, NOW + 3600], NOW))


class Pages(unittest.TestCase):
    def test_the_pages_limit_values(self) -> None:
        """Q083, Q092, Q093: caps 10 to 100 (100 stays 100 when saved), the week's end 10 to 98."""
        self.assertEqual([quota.limit_value("window_cap", v) for v in (9, 10, 55, 100, 101)], [None, 10, 55, 100, None])
        self.assertEqual([quota.limit_value("week_ceiling", v) for v in (9, 10, 90, 98, 99, 100)],
                         [None, 10, 90, 98, None, None])
        for bad in ("lots", True, 55.5, None, float("nan"), [], ""):
            self.assertIsNone(quota.limit_value("window_cap", bad), bad)
            self.assertIsNone(quota.limit_value("week_ceiling", bad), bad)
        self.assertEqual(quota.limit_value("window_cap", "80"), 80)
        self.assertEqual(quota.limit_value("week_ceiling", "75%"), 75)
        self.assertIsNone(quota.limit_value("nothing", 50))

    def test_the_suggestions_and_their_words(self) -> None:
        """Q083, Q093: the buttons' values and words are v1's."""
        self.assertEqual(quota.CAP_CHOICES, ((30, "30%: leaves 70% for you"), (80, "80%: leaves 20%"), (100, "All of it")))
        self.assertEqual(quota.WEEK_CHOICES, ((98, "98%: nearly all of it"), (90, "90%: keeps the last 10% for you")))
        self.assertEqual((quota.WEEK, quota.DAY, quota.MAX_EARLY_END), (WEEK, DAY, 12 * 3600))

    def test_a_saved_choice_always_applies_to_something_the_page_accepts(self) -> None:
        """Q083, Q084: whatever the page saves, applying it gives a number from 10 to 97 (a cap) or 10 to 98."""
        for v in range(0, 130):
            cap, week = quota.limit_value("window_cap", v), quota.limit_value("week_ceiling", v)
            q = quota.apply_settings(cfg(), {"own_window_cap": cap, "weekly_ceiling": week}, NOW)["quota"]
            self.assertTrue(10 <= q["own_window_cap"] <= 97 and 10 <= q["weekly_ceiling"] <= 98, v)
            if cap is not None:
                self.assertEqual(q["own_window_cap"], min(cap, 97))


class RunNow(unittest.TestCase):
    def test_run_now_ends_at_the_reset_or_at_its_own_end(self) -> None:
        """SPEC 5.2: with no end, while a 5-hour window is active; with one, until then."""
        r = Reading(Window(10.0, NOW + 600), None, NOW)
        self.assertTrue(quota.run_now_on({"until": None, "at": NOW}, r, NOW))
        self.assertTrue(quota.run_now_on({"until": None, "at": NOW}, r, NOW + 599))
        self.assertFalse(quota.run_now_on({"until": None, "at": NOW}, r, NOW + 600))
        self.assertTrue(quota.run_now_on({"until": NOW + 600, "at": NOW}, None, NOW + 599))
        self.assertFalse(quota.run_now_on({"until": NOW + 600, "at": NOW}, None, NOW + 600))
        self.assertFalse(quota.run_now_on(None, r, NOW))

    def test_no_window_and_no_end_is_not_running(self) -> None:
        """SPEC 5.7: before a window runs, the pass pins the end; until then nothing starts the queue by itself."""
        self.assertFalse(quota.run_now_on({"until": None, "at": NOW}, None, NOW))
        self.assertFalse(quota.run_now_on({"until": None, "at": NOW}, Reading(None, Window(1, NOW + 5), NOW), NOW))
        self.assertFalse(quota.run_now_on({"until": None, "at": NOW}, Reading(Window(1, NOW - 5), None, NOW), NOW))
        self.assertTrue(quota.run_now_on({"at": NOW}, Reading(Window(1, NOW + 5), None, NOW), NOW))   # a missing end

    def test_a_pinned_end_ignores_the_reading(self) -> None:
        """SPEC 5.2: once `until` is set, the reading does not matter."""
        later = Reading(Window(10.0, NOW + 5 * 3600), None, NOW)
        self.assertFalse(quota.run_now_on({"until": NOW + 60}, later, NOW + 60))
        self.assertTrue(quota.run_now_on({"until": NOW + 60}, later, NOW + 59))
        self.assertTrue(quota.run_now_on({"until": NOW + 60}, None, NOW))

    def test_a_broken_end_is_off(self) -> None:
        """Silent question 1: text, true, NaN, infinity and times outside (0, LATEST] switch it off."""
        r = Reading(Window(10.0, NOW + 600), None, NOW)
        for odd in ("soon", True, False, float("nan"), float("inf"), 0, -5, LATEST * 2, [1], {}):
            self.assertFalse(quota.run_now_on({"until": odd, "at": NOW}, r, NOW), odd)
        for odd in ("x", 5, [], True):
            self.assertFalse(quota.run_now_on(odd, r, NOW))                          # type: ignore[arg-type]
        self.assertTrue(math.isfinite(NOW))


# ---- step 16: other players' limits ------------------------------------------------------------

RESET = "2027-01-20T12:00:00Z"
RESET_AT = datetime(2027, 1, 20, 12, 0, tzinfo=timezone.utc).timestamp()


def agy_text(gemini: list[dict[str, object]] | None, claude: list[dict[str, object]] | None = None,
             description: str = "Models within this group: Gemini 4 Neon, Gemini 4 Carbon") -> str:
    groups: list[object] = []
    if gemini is not None:
        groups.append({"name": "Gemini models", "description": description, "buckets": gemini})
    if claude is not None:
        groups.append({"name": "Claude and GPT models", "description": "Models within this group: x", "buckets": claude})
    return json.dumps({"command": {"data": {"groups": groups}}})


def bucket(window: str, left: object, reset: object = RESET) -> dict[str, object]:
    return {"window": window, "remaining_fraction": left, "reset_time": reset}


def group(five: float = 0.0, five_left: float = 3 * 3600, week: float = 10.0, started: bool = True) -> dict[str, object]:
    return {"five_hour": {"used": five, "resets_at": NOW + five_left, "started": five > 0},
            "weekly": {"used": week, "resets_at": NOW + WEEK / 2, "started": started}}


class PlayerLimits(unittest.TestCase):
    def test_claudes_limits_until_the_user_sets_their_own(self) -> None:
        """G001: with nothing set a player has Claude's wrap-up point and ceiling, the pace line, the night hours."""
        c = cfg()
        for settings in ({}, None, [], "x", {"players": "x"}, {"players": {"gemini": 5}}):
            lim = quota.player_limits(c, settings, "gemini", NOW)
            q = c["quota"]
            self.assertEqual((lim["five_hour_cap"], lim["weekly_ceiling"], lim["weekly_pace"], lim["right_now"],
                              lim["min_minutes_left"]), (q["wrap_up_at"], q["weekly_ceiling"], True, False,
                                                         q["min_minutes_left"]), settings)
            self.assertEqual(lim["night"], ("23:00", "08:00"))
            self.assertNotIn("until", lim)

    def test_their_own_numbers_and_right_now_until_its_end(self) -> None:
        """G001: a cap of 100 applies as 97; Right now applies until its end, then the player's own numbers; another
        player has its own."""
        s = {"players": {"gemini": {"five_hour_cap": 100, "weekly_ceiling": 50,
                                    "right_now": {"five_hour_cap": 100, "weekly_ceiling": 98,
                                                  "weekly_pace": False, "until": NOW + 60}}}}
        lim = quota.player_limits(cfg(), s, "gemini", NOW)
        self.assertEqual((lim["five_hour_cap"], lim["weekly_ceiling"], lim["weekly_pace"], lim["right_now"],
                          lim["until"]), (97, 98, False, True, NOW + 60))
        lim = quota.player_limits(cfg(), s, "gemini", NOW + 60)
        self.assertEqual((lim["five_hour_cap"], lim["weekly_ceiling"], lim["right_now"]), (97, 50, False))
        self.assertEqual(quota.player_limits(cfg(), s, "agy_claude", NOW)["weekly_ceiling"], 98)
        s["players"]["gemini"]["five_hour_cap"] = 55
        self.assertEqual(quota.player_limits(cfg(), s, "gemini", NOW + 60)["five_hour_cap"], 55)

    def test_bad_values_fall_back(self) -> None:
        """G001, RECIPE 8.1: a cap of 5, 101, 55.5, true, NaN or text, a ceiling of 99 or text, and a Right now that is
        not a dict or has bad numbers fall back to Claude's."""
        c = cfg()
        q = c["quota"]
        for cap in (5, 101, 55.5, True, float("nan"), float("inf"), "x", None, [50]):
            lim = quota.player_limits(c, {"players": {"gemini": {"five_hour_cap": cap}}}, "gemini", NOW)
            self.assertEqual(lim["five_hour_cap"], q["wrap_up_at"], cap)
        for week in (99, 100, 9, "x", True, float("nan"), None):
            lim = quota.player_limits(c, {"players": {"gemini": {"weekly_ceiling": week}}}, "gemini", NOW)
            self.assertEqual(lim["weekly_ceiling"], q["weekly_ceiling"], week)
        for rn in ("on", 5, [], {"weekly_ceiling": 98}, {"five_hour_cap": 100}, {"five_hour_cap": 100,
                                                                                 "weekly_ceiling": "x"}):
            lim = quota.player_limits(c, {"players": {"gemini": {"right_now": rn}}}, "gemini", NOW)
            self.assertFalse(lim["right_now"], rn)
        lim = quota.player_limits(c, {"players": {"gemini": {"right_now": {
            "five_hour_cap": 80, "weekly_ceiling": 90, "until": float("nan")}}}}, "gemini", NOW)
        self.assertEqual((lim["right_now"], lim["until"], lim["weekly_pace"]), (True, None, True))

    def test_the_config_is_not_changed(self) -> None:
        """G001: the limits are a new dict; the config given stays what it was."""
        c = cfg()
        before = copy.deepcopy(dict(c))
        lim = quota.player_limits(c, {"players": {"gemini": {"weekly_ceiling": 40}}}, "gemini", NOW)
        lim["weekly_ceiling"] = 1
        self.assertEqual(dict(c), before)

    def test_night_hours_are_the_settings(self) -> None:
        """G001: the night hours come from the settings, as for Claude."""
        lim = quota.player_limits(cfg(), {"night_start": "22:00", "night_end": "07:00"}, "gemini", NOW)
        self.assertEqual(lim["night"], ("22:00", "07:00"))


class QuotaGate(unittest.TestCase):
    def setUp(self) -> None:
        self.lim = quota.player_limits(cfg(), {}, "gemini", NOW)

    def gate(self, g: dict[str, object] | None, force: bool = False, lim: dict[str, object] | None = None) -> str | None:
        return quota.quota_gate(g, lim or self.lim, NOW, "Gemini", force=force)

    def test_each_reason_in_v1s_words(self) -> None:
        """G002: no reading, the 5-hour cap, too close to the reset, the pace line and the ceiling."""
        self.assertIsNone(self.gate(group()))
        self.assertEqual(self.gate(None), "no Gemini quota reading (agy usage didn't answer)")
        self.assertEqual(self.gate({}), "no Gemini quota reading (agy usage didn't answer)")
        self.assertEqual(self.gate(group(five=90)), "Gemini's 5-hour usage is 90%, at or above its limit (85%)")
        self.assertEqual(self.gate(group(five=5, five_left=60)),
                         "Gemini's 5-hour window resets in 1 min, too close to start a job")
        self.assertEqual(self.gate(group(five=5, five_left=7 * 60)),
                         "Gemini's 5-hour window resets in 7 min, too close to start a job")
        got = self.gate(group(week=60))
        assert got is not None
        self.assertRegex(got, r"^Gemini's weekly usage is 60%, above its pace line \(\d+% at this point in its week\)$")
        self.assertEqual(self.gate(group(week=98), force=True),
                         "Gemini's weekly usage is 98%, at or above its ceiling (98%)")

    def test_by_hand_skips_only_the_pace_line(self) -> None:
        """G002: force skips the pace line, never the ceiling or the 5-hour limit."""
        self.assertIsNone(self.gate(group(week=60), force=True))
        self.assertIsNotNone(self.gate(group(week=98), force=True))
        self.assertIsNotNone(self.gate(group(five=90), force=True))

    def test_a_window_not_started_says_nothing(self) -> None:
        """G002: it may start a new 5-hour window; a week not started is fine; one past its reset says nothing."""
        self.assertIsNone(self.gate(group(five_left=60)))
        self.assertIsNone(self.gate(group(week=0, started=False)))
        self.assertIsNone(self.gate(group(week=99, started=False), force=True))
        old = group(five=99, week=99)
        old["five_hour"]["resets_at"] = NOW - 1                    # type: ignore[index]
        old["weekly"]["resets_at"] = NOW                           # type: ignore[index]
        self.assertIsNone(self.gate(old))

    def test_right_now_has_no_pace_line(self) -> None:
        """G001, G002: while Right now applies without a pace line the ceiling alone holds."""
        s = {"players": {"gemini": {"right_now": {"five_hour_cap": 100, "weekly_ceiling": 98,
                                                  "weekly_pace": False, "until": NOW + 60}}}}
        lim = quota.player_limits(cfg(), s, "gemini", NOW)
        self.assertIsNone(self.gate(group(week=80), lim=lim))
        self.assertIsNotNone(self.gate(group(week=80)))

    def test_a_saved_reading_with_bad_numbers_is_not_trusted_blindly(self) -> None:
        """G002, RECIPE 8.1: the reading comes from a file; text, bool and NaN numbers don't make a window."""
        for bad in ("90", True, float("nan"), None, [1]):
            g = group()
            g["five_hour"] = {"used": bad, "resets_at": NOW + 3600, "started": True}
            self.assertIsNone(self.gate(g), bad)
            g["five_hour"] = {"used": 90, "resets_at": bad, "started": True}
            self.assertIsNone(self.gate(g), bad)
        self.assertIsNone(self.gate({"five_hour": "x", "weekly": 5}))

    def test_a_whole_number_too_big_for_a_float_makes_no_window(self) -> None:
        """G002 (G3 check S10, RECIPE 8.1): a `used` or `resets_at` of 10**400 in gemini_usage.json is no window, as NaN
        is, never an OverflowError."""
        for window in ({"used": 10 ** 400, "resets_at": NOW + 3600, "started": True},
                       {"used": 90, "resets_at": 10 ** 400, "started": True}):
            self.assertIsNone(self.gate({"five_hour": window}), window)
            self.assertIsNone(self.gate({"weekly": window}, force=True), window)

    def test_minutes_is_v1s(self) -> None:
        """G002: the time sentence's words (v1's common.minutes)."""
        self.assertEqual([quota.minutes(s) for s in (0, 29, 31, 600, 3599, 3600, 125 * 60)],
                         ["0 min", "0 min", "1 min", "10 min", "1 h 0 min", "1 h 0 min", "2 h 5 min"])


class ParseQuota(unittest.TestCase):
    def test_the_gemini_group_and_the_claude_group(self) -> None:
        """G023, G024: used is 100 x (1 - remaining), started only when something is used, the model names."""
        text = agy_text([bucket("5h", 1.0), bucket("weekly", 0.62)], [bucket("weekly", 1.0)])
        r = quota.parse_quota(text, NOW)
        assert r is not None
        self.assertEqual(r["at"], NOW)
        self.assertEqual(r["weekly"], {"used": 38.0, "resets_at": RESET_AT, "started": True})
        self.assertEqual(r["five_hour"], {"used": 0.0, "resets_at": RESET_AT, "started": False})
        self.assertEqual(r["models"], "Gemini 4 Neon, Gemini 4 Carbon")
        self.assertEqual(r["claude_group"]["weekly"], {"used": 0.0, "resets_at": RESET_AT, "started": False})
        self.assertIs(quota.group_of(r, "gemini"), r)
        self.assertIs(quota.group_of(r, "agy_claude"), r["claude_group"])
        self.assertIsNone(quota.group_of(None, "gemini"))

    def test_no_claude_group_gives_no_group(self) -> None:
        """G024: a reading without agy's Claude group, or with a broken one, gives agy_claude no group."""
        r = quota.parse_quota(agy_text([bucket("weekly", 0.5)]), NOW)
        assert r is not None
        self.assertNotIn("claude_group", r)
        self.assertIsNone(quota.group_of(r, "agy_claude"))
        r["claude_group"] = "x"
        self.assertIsNone(quota.group_of(r, "agy_claude"))
        self.assertIsNone(quota.group_of("x", "gemini"))                           # type: ignore[arg-type]

    def test_text_that_is_not_a_reading(self) -> None:
        """G023: empty, broken or group-less output gives none."""
        for bad in ("", "not json", "[]", "5", "null", '"x"', json.dumps({"command": {"data": {"groups": []}}}),
                    json.dumps({"command": {"data": {"groups": [1, "x", None]}}}), json.dumps({"command": {}}),
                    json.dumps({"command": {"data": {"groups": 5}}}), "[" * 100000):
            self.assertIsNone(quota.parse_quota(bad, NOW), bad[:20])
        self.assertIsNone(quota.parse_quota(agy_text(None, [bucket("weekly", 0.5)]), NOW))   # no Gemini group
        self.assertIsNone(quota.parse_quota(agy_text([]), NOW))
        self.assertIsNone(quota.parse_quota(agy_text([{"window": "daily", "remaining_fraction": 0.5,
                                                       "reset_time": RESET}]), NOW))

    def test_a_bad_bucket_is_skipped(self) -> None:
        """G023, RECIPE 8.1: NaN, Infinity, a bool, text, a fraction outside [0, 1], a missing one and a bad reset time
        skip the bucket; a good one beside it stays."""
        for left in (float("nan"), float("inf"), float("-inf"), True, False, "0.5", None, -0.1, 1.5, [0.5]):
            r = quota.parse_quota(agy_text([bucket("5h", 0.5), bucket("weekly", left)]), NOW)
            assert r is not None
            self.assertNotIn("weekly", r, left)
            self.assertEqual(r["five_hour"]["used"], 50.0)
        for reset in ("soon", "", None, 5, "2027-13-45T00:00:00Z", "0001-01-01T00:00:00Z", "9999-12-31T00:00:00Z"):
            r = quota.parse_quota(agy_text([bucket("5h", 0.5), bucket("weekly", 0.5, reset)]), NOW)
            assert r is not None
            self.assertNotIn("weekly", r, reset)
        self.assertEqual(quota.parse_quota(agy_text([bucket("weekly", 0.25)]), NOW)["weekly"]["used"], 75.0)  # type: ignore[index]
        self.assertIsNone(quota.parse_quota(agy_text([bucket("weekly", float("nan"))]), NOW))

    def test_the_edges_of_a_fraction_and_the_times(self) -> None:
        """G023: 0 and 1 are good (0 is all used, 1 none); `Z` and an offset are the same moment; a time with no zone
        is UTC whatever the PC's zone."""
        r = quota.parse_quota(agy_text([bucket("5h", 0), bucket("weekly", 1)]), NOW)
        assert r is not None
        self.assertEqual((r["five_hour"]["used"], r["five_hour"]["started"]), (100.0, True))
        self.assertEqual((r["weekly"]["used"], r["weekly"]["started"]), (0.0, False))
        for stamp in (RESET, "2027-01-20T12:00:00+00:00", "2027-01-20T14:00:00+02:00", "2027-01-20T12:00:00"):
            got = quota.parse_quota(agy_text([bucket("5h", 0.5, stamp)]), NOW)
            assert got is not None
            self.assertEqual(got["five_hour"]["resets_at"], RESET_AT, stamp)

    def test_buckets_that_are_not_a_list_or_dicts(self) -> None:
        """G023: a group whose buckets are broken has no usable bucket."""
        for buckets in (None, "x", 5, {"window": "5h"}, [1, "x", None]):
            self.assertIsNone(quota.parse_quota(agy_text(buckets), NOW), buckets)          # type: ignore[arg-type]
        self.assertEqual(quota.parse_group({"buckets": [bucket("5h", 0.5)]})["models"], "")

    def test_only_the_numbers_and_model_names_are_kept(self) -> None:
        """G023, silent question 14: nothing else of agy's text is stored."""
        text = json.dumps({"command": {"data": {"groups": [{"name": "Gemini x", "description": "d", "secret": "s",
                                                           "buckets": [{**bucket("5h", 0.5), "note": "n"}]}]}}})
        r = quota.parse_quota(text, NOW)
        self.assertEqual(r, {"at": NOW, "models": "d", "five_hour": {"used": 50.0, "resets_at": RESET_AT,
                                                                     "started": True}})


class SavedQuota(unittest.TestCase):
    text = agy_text([bucket("5h", 0.75)])

    def test_asked_only_when_the_saved_reading_is_old(self) -> None:
        """G025: a reading younger than 600 seconds is used; at 600 agy is asked again."""
        asked: list[int] = []

        def read() -> str:
            asked.append(1)
            return self.text

        with support.temp_root() as state:
            self.assertEqual(quota.QUOTA_EVERY, 600)
            first = quota.fresh_quota(state, NOW, read)
            assert first is not None
            self.assertEqual(first["five_hour"]["used"], 25.0)
            self.assertEqual(quota.fresh_quota(state, NOW + 599, read), first)
            self.assertEqual(len(asked), 1)
            second = quota.fresh_quota(state, NOW + 600, read)
            assert second is not None
            self.assertEqual((second["at"], len(asked)), (NOW + 600, 2))
            self.assertEqual(json.loads((state / "gemini_usage.json").read_text(encoding="utf-8"))["at"], NOW + 600)
            self.assertTrue((state / "locks").is_dir())

    def test_nothing_saved_and_agy_cant_answer_is_none(self) -> None:
        """G025: a job that needs the reading waits; nothing is written."""
        with support.temp_root() as state:
            self.assertIsNone(quota.fresh_quota(state, NOW, lambda: None))
            self.assertIsNone(quota.fresh_quota(state, NOW, lambda: "broken"))
            self.assertFalse((state / "gemini_usage.json").exists())

    def test_the_saved_reading_when_agy_cant_answer(self) -> None:
        """G025, call 4: an old reading is used when agy gives nothing or broken text; one over a week old is not."""
        with support.temp_root() as state:
            quota.fresh_quota(state, NOW, lambda: self.text)
            for answer in (None, "broken", "{}"):
                got = quota.fresh_quota(state, NOW + 3600, lambda a=answer: a)           # type: ignore[misc]
                assert got is not None
                self.assertEqual(got["at"], NOW)
            self.assertIsNotNone(quota.fresh_quota(state, NOW + quota.WEEK, lambda: None))
            self.assertIsNone(quota.fresh_quota(state, NOW + quota.WEEK + 1, lambda: None))
            self.assertEqual(json.loads((state / "gemini_usage.json").read_text(encoding="utf-8"))["at"], NOW)

    def test_a_failed_read_leaves_the_old_file(self) -> None:
        """G025, silent question 11: broken text from agy changes nothing on disk."""
        with support.temp_root() as state:
            quota.fresh_quota(state, NOW, lambda: self.text)
            before = (state / "gemini_usage.json").read_bytes()
            quota.fresh_quota(state, NOW + 700, lambda: "broken")
            self.assertEqual((state / "gemini_usage.json").read_bytes(), before)

    def test_a_broken_file_reads_as_none_and_is_remade(self) -> None:
        """G025, call 2: broken, not a dict, or `at` that is not a good number counts as no reading; the next good
        answer overwrites it."""
        with support.temp_root() as state:
            path = state / "gemini_usage.json"
            for content in ("{broken", "[]", "5", "", '{"at": "x"}', '{"at": true}', '{"at": 0}', '{"at": -5}',
                            '{"at": Infinity}', '{"at": NaN}', '{"at": 1e300}', '{}'):
                path.write_text(content, encoding="utf-8")
                self.assertIsNone(quota.fresh_quota(state, NOW, lambda: None), content)
            got = quota.fresh_quota(state, NOW, lambda: self.text)
            assert got is not None
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["at"], NOW)

    def test_a_reading_from_far_ahead_is_not_fresh_forever(self) -> None:
        """G025: a saved `at` that is far in the future (the clock went back, or a bad file) is asked for again, and is
        not used when agy can't answer."""
        with support.temp_root() as state:
            files.write_json(state / "gemini_usage.json", {"at": NOW + 10 * 24 * 3600, "five_hour": {}})
            self.assertEqual(quota.fresh_quota(state, NOW, lambda: self.text)["at"], NOW)     # type: ignore[index]
            files.write_json(state / "gemini_usage.json", {"at": NOW + 10 * 24 * 3600, "five_hour": {}})
            self.assertIsNone(quota.fresh_quota(state, NOW, lambda: None))

    def test_a_newer_reading_saved_meanwhile_is_kept(self) -> None:
        """G025 (G3 fix check): agy is asked without the lock, so another lane can save a newer reading while this one
        waits for its answer. That one stays in the file; this lane still gets its own. One from further ahead than
        `QUOTA_EVERY` is from a clock that went back, and is replaced; so is an older one."""
        for ahead, kept in ((5, True), (quota.QUOTA_EVERY, True), (quota.QUOTA_EVERY + 1, False), (-5, False)):
            with self.subTest(ahead=ahead), support.temp_root() as state:
                path = state / "gemini_usage.json"

                def read() -> str:
                    files.write_json(path, {"at": NOW + ahead, "five_hour": {"used": 80.0}})
                    return self.text

                got = quota.fresh_quota(state, NOW, read)
                assert got is not None
                self.assertEqual(got["at"], NOW)
                self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["at"], NOW + ahead if kept else NOW)

    def test_a_save_that_fails_still_gives_the_new_reading(self) -> None:
        """G025: a lock that can't be had, or a state folder that can't be written, leaves the old file and the
        reading is still returned (it is a cache)."""
        with support.temp_root() as state:
            quota.fresh_quota(state, NOW, lambda: self.text)
            before = (state / "gemini_usage.json").read_bytes()
            lock = state / "locks" / "gemini-usage.lock"
            with files.lock(lock, stale_after=60):
                result: list[object] = []
                worker = threading.Thread(target=lambda: result.append(
                    quota.fresh_quota(state, NOW + 700, lambda: self.text, timeout=0.2)))
                worker.start()
                worker.join(30)
            self.assertFalse(worker.is_alive())
            self.assertEqual(result[0]["at"], NOW + 700)                                    # type: ignore[index]
            self.assertEqual((state / "gemini_usage.json").read_bytes(), before)
        with support.temp_root() as root:
            blocker = root / "not-a-folder"
            blocker.write_text("x", encoding="utf-8")
            got = quota.fresh_quota(blocker, NOW, lambda: self.text)
            assert got is not None
            self.assertEqual(got["at"], NOW)


def reading(week: float | None = None, five: float | None = None, week_left: float = WEEK / 2,
            five_left: float = 3600) -> Reading:
    return Reading(None if five is None else Window(five, NOW + five_left),
                   None if week is None else Window(week, NOW + week_left), NOW)


class ClaudeIsLow(unittest.TestCase):
    def test_low_means_a_claude_run_would_wait(self) -> None:
        """G007: the week at its ceiling or above its pace line, or the 5-hour window at the wrap-up point."""
        c = cfg()
        # a week just started (6.9 days left): the pace line is near 0, so 50% is above it
        low = quota.claude_low(reading(50, 10, week_left=6.9 * DAY), c, NOW)
        assert low is not None
        self.assertRegex(low, r"^Claude's week is at 50%, above its pace line \(\d+%\)$")
        # an hour before the reset the pace line is near the ceiling: 50% is under it
        self.assertIsNone(quota.claude_low(reading(50, 10, week_left=3600), c, NOW))
        self.assertEqual(quota.claude_low(reading(1, 90), c, NOW), "Claude's 5-hour window is at 90%")
        self.assertEqual(quota.claude_low(reading(98, 10), c, NOW), "Claude's week is at 98%, its ceiling")
        self.assertIsNone(quota.claude_low(None, c, NOW))
        self.assertIsNone(quota.claude_low(Reading(None, None, NOW), c, NOW))

    def test_a_window_that_has_reset_says_nothing(self) -> None:
        """G007: a reading from before a reset is not low (Claude's own gates decide)."""
        c = cfg()
        self.assertIsNone(quota.claude_low(reading(99, 99, week_left=-1, five_left=-1), c, NOW))
        self.assertIsNone(quota.claude_low(reading(99, 99, week_left=0, five_left=0), c, NOW))

    def test_the_applied_settings_count(self) -> None:
        """G007: with Right now's ceiling and no pace line the week isn't low at 60% a day in; the wrap-up point is the
        config's given."""
        c = quota.apply_settings(cfg(), {"right_now": {"own_window_cap": 100, "weekly_ceiling": 98,
                                                       "weekly_pace": False}}, NOW)
        self.assertIsNone(quota.claude_low(reading(60, 10, week_left=6 * DAY), c, NOW))
        self.assertIsNotNone(quota.claude_low(reading(60, 10, week_left=6 * DAY), cfg(), NOW))
        wrapped = quota.apply_settings(cfg(), {}, NOW)
        wrapped["quota"]["wrap_up_at"] = 50
        self.assertEqual(quota.claude_low(reading(1, 50), wrapped, NOW), "Claude's 5-hour window is at 50%")


if __name__ == "__main__":
    unittest.main()
