"""Usage readings: engine\\usage.py (G3 brief, step 14). v1's UsageTests, rebuilt on the new functions, plus
the brief's extra cases: bad numbers, a broken usage.json, threads saving at once, the status line's rules."""
import support  # noqa: F401

import json
import threading
import time
import unittest
from pathlib import Path

from thinkerer.engine import usage
from thinkerer.engine.usage import Reading, Window
from thinkerer.store import files
from thinkerer.store.runs import LATEST

NOW = support.NOW

EVENT = {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "unifiedWindows": {
    "five_hour": {"utilization": 0.42, "resetsAt": 1796150400, "status": "allowed"},
    "seven_day": {"utilization": 0.38, "resetsAt": 1796162400, "status": "allowed"}}}}


def event(five=None, seven=None):
    windows = {}
    if five is not None:
        windows["five_hour"] = five
    if seven is not None:
        windows["seven_day"] = seven
    return {"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": windows}}


class Base(unittest.TestCase):
    def setUp(self) -> None:
        cm = support.temp_root()
        self.base = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.state = self.base / "state"
        self.state.mkdir()


class ParseTests(unittest.TestCase):
    def test_parse_event(self):
        """Q035: v1's case."""
        r = usage.parse_event(EVENT, 100.0, "probe")
        self.assertEqual((r.five_hour.util, r.five_hour.resets_at, r.seven_day.util), (42.0, 1796150400, 38.0))
        self.assertEqual((r.at, r.source), (100.0, "probe"))
        self.assertIsNone(usage.parse_event({"type": "assistant"}, 1, ""))
        self.assertIsNone(usage.parse_event({"type": "rate_limit_event", "rate_limit_info": {}}, 1, ""))

    def test_odd_shapes_give_none(self):
        """Q035: a message or window of the wrong shape gives no reading, and never raises."""
        for msg in (None, 5, [], "x", {"type": "rate_limit_event"}, {"type": "rate_limit_event", "rate_limit_info": 3},
                    {"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": []}},
                    event("text"), event([1]), event(None, 7)):
            self.assertIsNone(usage.parse_event(msg, NOW, "x"), msg)

    def test_bad_numbers_give_no_window(self):
        """Q035 (RECIPE 8.1): NaN, infinity, a bool, text, a negative or a huge use, and a bad reset, are no window."""
        good = {"utilization": 0.5, "resetsAt": NOW + 60}
        seven = {"utilization": 0.1, "resetsAt": NOW + 86400}
        bad_values = (float("nan"), float("inf"), float("-inf"), True, False, "0.5", None, -0.1, 10.5, 10**400, [0.5])
        for bad in bad_values:
            r = usage.parse_event(event({**good, "utilization": bad}, seven), NOW, "x")
            self.assertIsNone(r.five_hour, bad)
            self.assertEqual(r.seven_day.util, 10.0)
        for bad in (float("nan"), float("inf"), True, "5", None, 0, -5, LATEST + 1, 10**400):
            r = usage.parse_event(event({**good, "resetsAt": bad}, seven), NOW, "x")
            self.assertIsNone(r.five_hour, bad)
        self.assertIsNone(usage.parse_event(event({**good, "utilization": float("nan")}), NOW, "x"))

    def test_the_limits_of_the_numbers(self):
        """Q035: a use of 0 and of 10 (1000%) is a window; a reset of LATEST too; status stays text."""
        r = usage.parse_event(event({"utilization": 0, "resetsAt": LATEST, "status": 5},
                                    {"utilization": 10, "resetsAt": 1}), NOW, "x")
        self.assertEqual(r.five_hour, Window(0.0, LATEST, ""))
        self.assertEqual(r.seven_day, Window(1000.0, 1.0, ""))


class MergeTests(unittest.TestCase):
    def test_merge_keeps_current_window_the_new_reading_lacks(self):
        """Q036: v1's case."""
        old = Reading(Window(40, 5000), Window(30, 9000), 100, "old")
        new = Reading(Window(45, 5000), None, 200, "new")
        m = usage.merge(old, new)
        self.assertEqual((m.five_hour.util, m.seven_day.util, m.at), (45, 30, 200))

    def test_merge_drops_expired_window(self):
        """Q036: v1's case."""
        old = Reading(Window(40, 150), Window(30, 150), 100, "old")
        new = Reading(None, Window(31, 9000), 200, "new")
        self.assertIsNone(usage.merge(old, new).five_hour)

    def test_within_one_window_the_higher_usage_wins(self):
        """Q037: v1's case: readings come in any order, an idle chat's old, lower number never wins."""
        run = Reading(Window(60, 5000), Window(80, 90000), 300, "run:1")
        chat = Reading(Window(34, 5030), Window(79, 90000), 400, "chat")
        m = usage.merge(run, chat)
        self.assertEqual((m.five_hour.util, m.seven_day.util, m.at, m.source), (60, 80, 400, "chat"))
        later = Reading(Window(2, 23000), None, 500, "chat")
        self.assertEqual(usage.merge(m, later).five_hour.util, 2)
        earlier = Reading(Window(90, 1000), None, 600, "chat")
        self.assertEqual(usage.merge(m, earlier).five_hour.util, 60)

    def test_the_edge_of_one_window(self):
        """Q037: resets SAME seconds apart are one window; one second more and the later one is a new window."""
        old = Reading(Window(50, 5000), None, 100)
        self.assertEqual(usage.merge(old, Reading(Window(10, 5000 + usage.SAME), None, 200)).five_hour.util, 50)
        self.assertEqual(usage.merge(old, Reading(Window(10, 5000 + usage.SAME + 1), None, 200)).five_hour.util, 10)
        self.assertEqual(usage.merge(old, Reading(Window(99, 5000 - usage.SAME), None, 200)).five_hour.util, 99)
        self.assertEqual(usage.merge(old, Reading(Window(99, 5000 - usage.SAME - 1), None, 200)).five_hour.util, 50)

    def test_without_an_old_reading_the_new_one_stands(self):
        """Q036: nothing to merge with."""
        new = Reading(Window(1, 5000), None, 5)
        self.assertIs(usage.merge(None, new), new)

    def test_fresh_and_age(self):
        """Q063: a window that has reset is not fresh; `age` is the seconds since the reading."""
        w = Window(95, NOW + 10)
        self.assertEqual(usage.fresh(w, NOW), w)
        self.assertIsNone(usage.fresh(w, NOW + 10))
        self.assertIsNone(usage.fresh(w, NOW + 11))
        self.assertIsNone(usage.fresh(None, NOW))
        self.assertEqual(usage.age(Reading(None, None, NOW - 90), NOW), 90)
        self.assertIsNone(usage.age(None, NOW))


class DictTests(unittest.TestCase):
    def test_the_shape_is_v1s(self):
        """Q036 (SPEC 3.4): usage.json keeps v1's keys, and a reading survives the round trip."""
        r = Reading(Window(42.5, NOW + 60, "allowed"), None, NOW, "probe")
        d = usage.to_dict(r)
        self.assertEqual(d, {"five_hour": {"util": 42.5, "resets_at": NOW + 60, "status": "allowed"},
                             "seven_day": None, "at": NOW, "source": "probe"})
        self.assertEqual(usage.from_dict(json.loads(json.dumps(d))), r)

    def test_a_v1_file_is_read(self):
        """Q036: what v1 wrote (integers, no status) still reads."""
        r = usage.from_dict({"five_hour": {"util": 40, "resets_at": 5000}, "seven_day": None, "at": 100})
        self.assertEqual(r, Reading(Window(40, 5000, ""), None, 100, ""))

    def test_other_shapes_are_none(self):
        """Q036: anything but a dict with a good time gives None."""
        for bad in (None, [], "x", 5, {}, {"at": None}, {"at": "5"}, {"at": float("nan")}, {"at": True},
                    {"at": float("inf")}, {"at": 0}, {"at": LATEST + 1}):
            self.assertIsNone(usage.from_dict(bad), bad)

    def test_a_bad_window_is_no_window(self):
        """Q036 (RECIPE 8.1): NaN, bool, text, out of range: that window is none, the other stays."""
        seven = {"util": 5.0, "resets_at": NOW + 86400}
        for bad in ({"util": float("nan"), "resets_at": NOW}, {"util": True, "resets_at": NOW},
                    {"util": "5", "resets_at": NOW}, {"util": -1, "resets_at": NOW},
                    {"util": 1001, "resets_at": NOW}, {"util": 5, "resets_at": 0}, {"util": 5},
                    {"util": 5, "resets_at": float("inf")}, {"util": 10**400, "resets_at": NOW}, "x", [], 7):
            r = usage.from_dict({"five_hour": bad, "seven_day": seven, "at": NOW})
            self.assertIsNone(r.five_hour, bad)
            self.assertEqual(r.seven_day.util, 5.0)
        r = usage.from_dict({"five_hour": {"util": 1000, "resets_at": NOW, "status": 3}, "at": NOW, "source": 9})
        self.assertEqual((r.five_hour, r.source), (Window(1000, NOW, ""), ""))


class SaveTests(Base):
    def test_save_merges_and_returns_what_is_saved(self):
        """Q037: the saved reading keeps the higher use of one window, whoever saved last."""
        usage.save(self.state, Reading(Window(60.0, NOW + 3600), None, NOW, "run:1"))
        got = usage.save(self.state, Reading(Window(20.0, NOW + 3600), Window(3.0, NOW + 86400), NOW + 5, "chat"))
        self.assertEqual((got.five_hour.util, got.seven_day.util, got.source), (60.0, 3.0, "chat"))
        self.assertEqual(usage.load(self.state), got)

    def test_a_missing_or_broken_file_is_no_reading_and_is_overwritten(self):
        """Q036: a cache (call 2): nothing set aside, the next save replaces it."""
        self.assertIsNone(usage.load(self.state))
        for text in ("{broken", "", "[]", "NaN", '{"at": NaN}', "\xff\xfe"):
            files.write_bytes(usage.path(self.state), text.encode("latin-1"))
            self.assertIsNone(usage.load(self.state), text)
            usage.save(self.state, Reading(Window(1.0, NOW + 3600), None, NOW))
            self.assertEqual(usage.load(self.state).five_hour.util, 1.0)
        self.assertEqual([p.name for p in self.state.iterdir() if "broken" in p.name], [])

    def test_a_saved_nan_is_no_window(self):
        """Q036 (RECIPE 8.1): a saved NaN use reads as no window; the other window stays."""
        usage.path(self.state).write_text(json.dumps({
            "five_hour": {"util": float("nan"), "resets_at": NOW + 60, "status": ""},
            "seven_day": {"util": 5.0, "resets_at": NOW + 86400, "status": ""}, "at": NOW, "source": "x"}),
            encoding="utf-8")
        r = usage.load(self.state)
        self.assertIsNone(r.five_hour)
        self.assertEqual(r.seven_day.util, 5.0)

    def test_a_failed_write_leaves_the_old_file(self):
        """Q036: a save that fails keeps what was saved, and frees the lock."""
        usage.save(self.state, Reading(Window(7.0, NOW + 3600), None, NOW))
        before = usage.path(self.state).read_bytes()
        bad = Reading(Window(8.0, NOW + 3600), None, NOW + 1, object())      # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            usage.save(self.state, bad)
        self.assertEqual(usage.path(self.state).read_bytes(), before)
        usage.save(self.state, Reading(Window(9.0, NOW + 3600), None, NOW + 2))
        self.assertEqual(usage.load(self.state).five_hour.util, 9.0)

    def test_the_lock_is_the_usage_lock(self):
        """Q037: save holds <state>\\locks\\usage.lock, the file `ctx.lock("usage")` takes."""
        with files.lock(self.state / "locks" / "usage.lock", stale_after=60):
            with self.assertRaises(files.Locked):
                usage.save(self.state, Reading(Window(1.0, NOW + 3600), None, NOW), timeout=0.2)
        self.assertFalse(usage.path(self.state).exists())

    def test_two_threads_saving_one_window_keep_the_higher(self):
        """Q037: real clock and real locks, repeated 20 times: whoever is last, the higher use stays."""
        for n in range(20):
            state = self.base / f"state{n}"
            state.mkdir()
            start = threading.Barrier(2)
            errors: list[BaseException] = []

            def saver(util: float, source: str) -> None:
                try:
                    start.wait(5)
                    for i in range(5):
                        usage.save(state, Reading(Window(util, NOW + 3600), None, time.time() + i, source))
                except BaseException as err:         # reported below
                    errors.append(err)

            threads = [threading.Thread(target=saver, args=(70.0, "run:1")),
                       threading.Thread(target=saver, args=(30.0, "chat"))]
            for t in threads:
                t.start()
            for t in threads:
                t.join(30)
            self.assertEqual(errors, [])
            self.assertEqual(usage.load(state).five_hour.util, 70.0, n)


class StatusLineTests(Base):
    TEXT = json.dumps({"cwd": "C:/a-secret-folder", "session_id": "s", "rate_limits": {
        "five_hour": {"used_percentage": 34.5, "resets_at": 5000},
        "seven_day": {"used_percentage": 79, "resets_at": 90000}}})

    def test_status_line_saves_your_chats_usage(self):
        """Q038: v1's case: the numbers are saved with source "chat", and nothing else."""
        line = usage.status_line(self.TEXT, self.state, 1000, {})
        self.assertIn("5-hour 34.5%", line)
        self.assertIn("week 79%", line)
        self.assertEqual(line.count(" · "), 1)
        saved = json.loads(usage.path(self.state).read_text(encoding="utf-8"))
        self.assertEqual((saved["five_hour"]["util"], saved["seven_day"]["util"], saved["source"]),
                         (34.5, 79, "chat"))
        self.assertNotIn("secret", usage.path(self.state).read_text(encoding="utf-8"))
        self.assertEqual(sorted(saved), ["at", "five_hour", "seven_day", "source"])

    def test_the_line_shows_the_reset_in_local_time(self):
        """Q038: "5-hour 42% (resets HH:MM)" in local time, then "week 12.5%"."""
        text = json.dumps({"rate_limits": {"five_hour": {"used_percentage": 42, "resets_at": NOW + 3600},
                                           "seven_day": {"used_percentage": 12.5, "resets_at": NOW + 86400}}})
        want = time.strftime("%H:%M", time.localtime(NOW + 3600))
        self.assertEqual(usage.status_line(text, self.state, NOW, {}), f"5-hour 42% (resets {want}) · week 12.5%")

    def test_one_window_alone(self):
        """Q038: only the windows given are shown and saved."""
        text = json.dumps({"rate_limits": {"seven_day": {"used_percentage": 3, "resets_at": NOW + 86400}}})
        self.assertEqual(usage.status_line(text, self.state, NOW, {}), "week 3%")
        r = usage.load(self.state)
        self.assertIsNone(r.five_hour)
        self.assertEqual(r.seven_day.util, 3.0)

    def test_no_limits_no_line_and_no_file(self):
        """Q038: v1's case: no limits (or broken input) shows nothing and saves nothing."""
        for text in (json.dumps({"model": {}}), "{}", "", "{broken", "[]", "null", "5", '{"rate_limits": 3}',
                     '{"rate_limits": {"five_hour": {"used_percentage": NaN, "resets_at": 5000}}}',
                     '{"rate_limits": {"five_hour": {"used_percentage": true, "resets_at": 5000}}}',
                     '{"rate_limits": {"five_hour": {"used_percentage": 5, "resets_at": 0}}}',
                     '{"rate_limits": {"five_hour": {"used_percentage": 1001, "resets_at": 5000}}}',
                     '{"rate_limits": {"five_hour": {"used_percentage": "5", "resets_at": 5000}}}',
                     '{"rate_limits": {"five_hour": {"used_percentage": 5}}}'):
            self.assertEqual(usage.status_line(text, self.state, 1100, {}), "", text)
        self.assertFalse(usage.path(self.state).exists())

    def test_inside_a_run_the_line_is_shown_but_not_saved(self):
        """Q038: with IDLE_RUNNER set the line is shown and nothing is saved."""
        self.assertIn("5-hour 34.5%", usage.status_line(self.TEXT, self.state, 1000, {"IDLE_RUNNER": "1"}))
        self.assertFalse(usage.path(self.state).exists())
        self.assertFalse((self.state / "locks").exists())

    def test_the_same_numbers_are_not_saved_again_within_the_throttle(self):
        """Q038: the same numbers within THROTTLE seconds are not saved again; changed numbers or later are."""
        usage.status_line(self.TEXT, self.state, 1000, {})
        stamp = usage.path(self.state).read_bytes()
        usage.status_line(self.TEXT, self.state, 1000 + usage.THROTTLE - 1, {})
        self.assertEqual(usage.path(self.state).read_bytes(), stamp)
        usage.status_line(self.TEXT, self.state, 1000 + usage.THROTTLE, {})
        self.assertEqual(usage.load(self.state).at, 1000 + usage.THROTTLE)
        more = self.TEXT.replace("34.5", "35")
        usage.status_line(more, self.state, 1000 + usage.THROTTLE + 1, {})
        self.assertEqual(usage.load(self.state).five_hour.util, 35.0)

    def test_a_lock_it_cannot_get_skips_the_save_and_still_shows_the_line(self):
        """Q038: the status bar never waits: a held lock gives the line within about a second, saving nothing."""
        with files.lock(self.state / "locks" / "usage.lock", stale_after=60):
            began = time.monotonic()
            line = usage.status_line(self.TEXT, self.state, 1000, {})
            took = time.monotonic() - began
        self.assertIn("5-hour 34.5%", line)
        self.assertLess(took, 5)
        self.assertFalse(usage.path(self.state).exists())

    def test_a_broken_saved_file_does_not_stop_it(self):
        """Q038: a broken usage.json is overwritten by the next chat reading."""
        usage.path(self.state).write_text("{broken", encoding="utf-8")
        self.assertIn("week 79%", usage.status_line(self.TEXT, self.state, 1000, {}))
        self.assertEqual(usage.load(self.state).seven_day.util, 79.0)

    def test_it_never_raises(self):
        """Q038: whatever the folder is, the line comes back."""
        gone = Path(self.base) / "no" / "such" / "state"
        self.assertIn("week 79%", usage.status_line(self.TEXT, gone, 1000, {}))
        blocker = self.base / "file"
        blocker.write_text("x", encoding="utf-8")
        self.assertIn("week 79%", usage.status_line(self.TEXT, blocker / "state", 1000, {}))


if __name__ == "__main__":
    unittest.main()
