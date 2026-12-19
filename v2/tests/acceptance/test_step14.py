"""Acceptance tests of step 14 (G3 brief, recipe 1.1): usage readings.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import json
import unittest

if not (support.CODE / "steps" / "14-report.md").exists():
    raise unittest.SkipTest("step 14 isn't built yet (no v2\\steps\\14-report.md)")

from thinkerer.engine import usage  # noqa: E402

NOW = support.NOW
W = usage.Window


def event(five=None, seven=None, kind="rate_limit_event"):
    windows = {}
    if five is not None:
        windows["five_hour"] = five
    if seven is not None:
        windows["seven_day"] = seven
    return {"type": kind, "rate_limit_info": {"unifiedWindows": windows}}


def reading(five=None, seven=None, at=NOW, source="x"):
    return usage.Reading(five, seven, at, source)


class ParseEvent(unittest.TestCase):
    def test_an_event_becomes_a_reading(self):
        """Q035: a rate_limit_event gives both windows in percent, with their reset times."""
        r = usage.parse_event(event({"utilization": 0.42, "resetsAt": NOW + 3600, "status": "allowed"},
                                    {"utilization": 0.125, "resetsAt": NOW + 86400}), NOW, "probe")
        self.assertEqual(r.five_hour, W(42.0, NOW + 3600, "allowed"))
        self.assertEqual((r.seven_day.util, r.seven_day.resets_at), (12.5, NOW + 86400))
        self.assertEqual((r.at, r.source), (NOW, "probe"))

    def test_other_events_and_empty_ones_give_none(self):
        """Q035: another event, or one without windows, gives no reading."""
        self.assertIsNone(usage.parse_event(event({"utilization": 0.4, "resetsAt": NOW + 60}, kind="assistant"),
                                            NOW, "x"))
        self.assertIsNone(usage.parse_event(event(), NOW, "x"))
        self.assertIsNone(usage.parse_event("not a dict", NOW, "x"))

    def test_a_use_that_is_not_a_number_gives_no_window(self):
        """Q035 (RECIPE 8.1): NaN, infinity, a bool or text as the use gives no window."""
        for bad in (float("nan"), float("inf"), True, "0.5"):
            r = usage.parse_event(event({"utilization": bad, "resetsAt": NOW + 60},
                                        {"utilization": 0.1, "resetsAt": NOW + 86400}), NOW, "x")
            self.assertIsNone(r.five_hour, bad)
            self.assertEqual(r.seven_day.util, 10.0)


class Merge(unittest.TestCase):
    def test_within_one_window_the_higher_use_wins(self):
        """Q037: resets within SAME seconds are one window: the higher use wins, with the newer reset and source."""
        old = reading(W(50.0, NOW + 3600, "allowed"))
        new = reading(W(40.0, NOW + 3660, ""), at=NOW + 10, source="chat")
        got = usage.merge(old, new)
        self.assertEqual((got.five_hour.util, got.five_hour.resets_at, got.five_hour.status), (50.0, NOW + 3660, "allowed"))
        self.assertEqual((got.at, got.source), (NOW + 10, "chat"))

    def test_a_later_window_wins_even_when_lower(self):
        """Q037: a later window wins even with a lower use."""
        got = usage.merge(reading(W(80.0, NOW + 600)), reading(W(5.0, NOW + 600 + 5 * 3600), at=NOW + 700))
        self.assertEqual(got.five_hour.util, 5.0)

    def test_a_reading_of_an_earlier_window_never_lowers_the_current_one(self):
        """Q037: a reading of a window already over never lowers the current one."""
        got = usage.merge(reading(W(30.0, NOW + 5 * 3600)), reading(W(90.0, NOW + 60), at=NOW + 1))
        self.assertEqual((got.five_hour.util, got.five_hour.resets_at), (30.0, NOW + 5 * 3600))

    def test_a_window_the_new_reading_lacks_is_kept_while_current(self):
        """Q036: a window the new reading lacks is kept while current, and dropped once its reset has passed."""
        old = reading(W(30.0, NOW + 3600), W(10.0, NOW + 86400))
        self.assertEqual(usage.merge(old, reading(None, W(11.0, NOW + 86400), at=NOW + 60)).five_hour,
                         W(30.0, NOW + 3600))
        self.assertIsNone(usage.merge(old, reading(None, W(11.0, NOW + 86400), at=NOW + 3600)).five_hour)

    def test_a_window_that_has_reset_is_not_fresh(self):
        """Q063: a reading from a 5-hour window that has since reset is ignored."""
        w = W(95.0, NOW + 10)
        self.assertEqual(usage.fresh(w, NOW), w)
        self.assertIsNone(usage.fresh(w, NOW + 10))
        self.assertIsNone(usage.fresh(None, NOW))


class Saved(unittest.TestCase):
    def test_saving_merges_with_what_is_saved(self):
        """Q037: the saved reading keeps the higher use of one window, whoever saved last."""
        with support.temp_root() as root:
            state = root / "state"
            state.mkdir()
            usage.save(state, reading(W(60.0, NOW + 3600)))
            got = usage.save(state, reading(W(20.0, NOW + 3600), at=NOW + 5, source="chat"))
            self.assertEqual(got.five_hour.util, 60.0)
            self.assertEqual(usage.load(state).five_hour.util, 60.0)

    def test_a_broken_file_reads_as_none_and_is_overwritten(self):
        """Q036: a broken usage.json is no reading (a cache: call 2), and the next save replaces it."""
        with support.temp_root() as root:
            state = root / "state"
            state.mkdir()
            usage.path(state).write_text("{broken", encoding="utf-8")
            self.assertIsNone(usage.load(state))
            usage.save(state, reading(W(1.0, NOW + 3600)))
            self.assertEqual(usage.load(state).five_hour.util, 1.0)

    def test_a_saved_nan_is_no_window(self):
        """Q036 (RECIPE 8.1): a saved window whose use is NaN is read as no window."""
        with support.temp_root() as root:
            state = root / "state"
            state.mkdir()
            usage.path(state).write_text(json.dumps({
                "five_hour": {"util": float("nan"), "resets_at": NOW + 60, "status": ""},
                "seven_day": {"util": 5.0, "resets_at": NOW + 86400, "status": ""},
                "at": NOW, "source": "x"}), encoding="utf-8")
            r = usage.load(state)
            self.assertIsNone(r.five_hour)
            self.assertEqual(r.seven_day.util, 5.0)


class StatusLine(unittest.TestCase):
    TEXT = json.dumps({"cwd": "C:\\a-secret-folder", "session_id": "s", "model": {"id": "m"},
                       "rate_limits": {"five_hour": {"used_percentage": 42, "resets_at": NOW + 3600},
                                       "seven_day": {"used_percentage": 12.5, "resets_at": NOW + 86400}}})

    def test_your_chats_use_is_saved_with_nothing_else(self):
        """Q038: the status line saves the chats' use (source "chat") and nothing else, and shows both."""
        with support.temp_root() as root:
            state = root / "state"
            state.mkdir()
            line = usage.status_line(self.TEXT, state, NOW, {})
            self.assertIn("5-hour 42%", line)
            self.assertIn("week 12.5%", line)
            self.assertNotIn("secret", usage.path(state).read_text(encoding="utf-8"))
            r = usage.load(state)
            self.assertEqual((r.five_hour.util, r.seven_day.util, r.source), (42.0, 12.5, "chat"))

    def test_no_limits_no_line_and_no_file(self):
        """Q038: no limits given (or broken input): nothing is shown and nothing saved."""
        with support.temp_root() as root:
            state = root / "state"
            state.mkdir()
            self.assertEqual(usage.status_line(json.dumps({"cwd": "x"}), state, NOW, {}), "")
            self.assertEqual(usage.status_line("{broken", state, NOW, {}), "")
            self.assertFalse(usage.path(state).exists())

    def test_inside_a_run_the_line_is_shown_but_not_saved(self):
        """Q038: with IDLE_RUNNER set the line is shown and nothing is saved."""
        with support.temp_root() as root:
            state = root / "state"
            state.mkdir()
            self.assertIn("5-hour 42%", usage.status_line(self.TEXT, state, NOW, {"IDLE_RUNNER": "1"}))
            self.assertFalse(usage.path(state).exists())


if __name__ == "__main__":
    unittest.main()
