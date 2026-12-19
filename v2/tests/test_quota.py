"""Claude's limits: engine\\quota.py (G3 brief, step 15). v1's pace, cap, night and Right now cases rebuilt on the
new functions, plus the brief's extra cases: bad settings of any type, bad numbers in Right now, the week card's
rows as data, Run now's end. Local times are built with time.mktime so the tests pass in any time zone."""
import support  # noqa: F401

import copy
import math
import time
import unittest

from thinkerer import config
from thinkerer.engine import quota
from thinkerer.engine.usage import Reading, Window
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


if __name__ == "__main__":
    unittest.main()
