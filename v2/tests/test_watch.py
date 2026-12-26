"""The run watcher: engine\\watch.py (G3 brief, step 22). v1's two tests (a long silent think is a runaway; a run without
internet is not a failed try) rebuilt on the new functions, every wrap-up and kill reason on a fake clock with v1's
sentences, their order, and the brief's extra cases: bad numbers in the stream and in the config, a stale reading, a
run already wrapping up. Nothing here starts a process or reads a clock."""
import support  # noqa: F401

import math
import unittest

from thinkerer import config
from thinkerer.engine import watch
from thinkerer.engine.usage import Reading, Window

NOW = support.NOW
WEEK_LATER = NOW + 3 * 24 * 3600


def lim(**changes: float) -> watch.Limits:
    base = watch.limits(config.load(None, support.CODE))
    return watch.Limits(**{**base.__dict__, **changes})


def seen(five: float | None = 10.0, left: float = 3600.0, seven: float | None = 10.0, started: float = NOW - 60,
         **kw: object) -> watch.Watch:
    reading = Reading(None if five is None else Window(five, NOW + left),
                      None if seven is None else Window(seven, WEEK_LATER), NOW)
    return watch.Watch(started=started, reading=reading, **kw)  # type: ignore[arg-type]


def tick(w: watch.Watch, now: float = NOW, limits: watch.Limits | None = None, **kw: object) -> str | None:
    kw.setdefault("user_active", False)
    kw.setdefault("paused", False)
    return watch.tick(limits or lim(), w, now, **kw)  # type: ignore[arg-type]


class Limits(unittest.TestCase):
    def test_the_defaults_are_v1s(self) -> None:
        """The numbers of [quota] and [runs] are the watcher's."""
        self.assertEqual(lim(), watch.Limits(85, 88, 98, 10, 3, 45, 5, 60000))

    def test_the_config_decides(self) -> None:
        got = watch.limits({"quota": {"wrap_up_at": 70, "hard_stop_at": 75.5, "weekly_ceiling": 90,
                                      "wrap_up_minutes_before_reset": 20, "kill_minutes_before_reset": 5},
                            "runs": {"max_run_minutes": 30, "wrap_up_grace_minutes": 2, "max_thinking_tokens": 1000}})
        self.assertEqual(got, watch.Limits(70, 75.5, 90, 20, 5, 30, 2, 1000))
        self.assertIsInstance(got.max_thinking_tokens, int)

    def test_a_missing_or_broken_value_is_v1s_default(self) -> None:
        """Bools, text, NaN, infinity, negative numbers and sections that aren't tables never crash."""
        for bad in (True, "85", float("nan"), float("inf"), -1, None, [85], 10 ** 400):
            got = watch.limits({"quota": {"wrap_up_at": bad, "kill_minutes_before_reset": bad},
                                "runs": {"max_thinking_tokens": bad, "max_run_minutes": bad}})
            self.assertEqual(got, watch.Limits(85, 88, 98, 10, 3, 45, 5, 60000), bad)
        self.assertEqual(watch.limits({}), watch.Limits(85, 88, 98, 10, 3, 45, 5, 60000))
        self.assertEqual(watch.limits({"quota": "x", "runs": 5}), watch.Limits(85, 88, 98, 10, 3, 45, 5, 60000))


class Kills(unittest.TestCase):
    def kills(self, w: watch.Watch, reason: str, **kw: object) -> None:
        self.assertEqual(tick(w, **kw), "kill")
        self.assertEqual(w.stop, "killed: " + reason)

    def test_no_sandbox(self) -> None:
        self.kills(seen(no_sandbox=True), watch.NO_SANDBOX)

    def test_a_runaway_think(self) -> None:
        """S029: thinking up to the cap, `>=`, kills; one token short doesn't."""
        self.assertIsNone(tick(seen(thinking=59999)))
        w = seen(thinking=61234)
        self.kills(w, "runaway: thought about 61,234 tokens in one go without doing anything")
        self.assertTrue(watch.is_runaway(w.stop))

    def test_the_windows_end_is_less_than_or_equal(self) -> None:
        """3 minutes before the reset kills (`<=`), 181 seconds before doesn't; a minute and a half says 2 min."""
        self.kills(seen(left=180), "the 5-hour window resets in 3 min")
        self.assertNotEqual(tick(seen(left=181)), "kill")
        self.kills(seen(left=90), "the 5-hour window resets in 2 min")
        self.kills(seen(left=3600), "the 5-hour window resets in 1 h 0 min", limits=lim(kill_minutes_before_reset=60))

    def test_a_run_past_the_reset_is_killed(self) -> None:
        """The reset came while the PC slept: the window's end was remembered, the reading is stale."""
        self.kills(watch.Watch(started=NOW - 60, window_end=NOW - 10), "the 5-hour window reset while the PC slept")
        self.kills(watch.Watch(started=NOW - 60, window_end=NOW), "the 5-hour window reset while the PC slept")

    def test_a_stale_reading_says_nothing_but_the_remembered_window_does(self) -> None:
        """A reading of a window that has reset is ignored (95% of the old window), yet the end seen earlier kills."""
        w = seen(five=95.0, left=-5)          # the reading's window reset 5 s ago
        self.assertIsNone(w.window_end)
        self.assertIsNone(tick(w))            # nothing known of a window the run was in
        w = seen(five=10.0, left=1000)
        self.assertIsNone(tick(w))
        self.assertEqual(w.window_end, NOW + 1000)
        self.assertEqual(tick(w, NOW + 1001), "kill")      # the reading is stale now; the window's end is remembered
        self.assertEqual(w.stop, "killed: the 5-hour window reset while the PC slept")

    def test_the_usage_limits_are_greater_than_or_equal(self) -> None:
        """The 5-hour hard stop and the week's ceiling, `>=`, with v1's `:g` percentages."""
        self.kills(seen(five=88.0), "5-hour usage reached 88%")
        self.kills(seen(five=92.5), "5-hour usage reached 92.5%")
        self.kills(seen(seven=98.0), "7-day usage reached 98%")
        self.assertNotEqual(tick(seen(five=87.9)), "kill")
        self.assertNotEqual(tick(seen(seven=97.9)), "kill")

    def test_a_window_that_reset_is_not_over_the_limit(self) -> None:
        """A stale 7-day reading doesn't stop the run either."""
        r = Reading(None, Window(99.0, NOW - 1), NOW)
        self.assertIsNone(tick(watch.Watch(started=NOW - 60, reading=r)))

    def test_a_wrap_up_that_takes_too_long(self) -> None:
        """The grace, `>=`: 5 minutes after the wrap-up began."""
        self.kills(seen(wrap_started=NOW - 300), "the wrap-up took too long")
        self.assertIsNone(tick(seen(wrap_started=NOW - 299)))

    def test_the_kill_test_timer(self) -> None:
        self.kills(seen(), "test: forced kill after 30 s", test_kill_after=30)
        self.kills(seen(), "test: forced kill after 0.5 s", test_kill_after=0.5)
        self.assertIsNone(tick(seen(), test_kill_after=61))

    def test_the_order_of_the_reasons(self) -> None:
        """No sandbox, a runaway, the window's end, the hard stop, the week, the wrap-up, the test timer."""
        everything = dict(no_sandbox=True, thinking=70000, wrap_started=NOW - 999)
        w = seen(five=99.0, left=60, seven=99.0, **everything)
        self.kills(w, watch.NO_SANDBOX, test_kill_after=1)
        w = seen(five=99.0, left=60, seven=99.0, thinking=70000, wrap_started=NOW - 999)
        self.kills(w, "runaway: thought about 70,000 tokens in one go without doing anything", test_kill_after=1)
        w = seen(five=99.0, left=60, seven=99.0, wrap_started=NOW - 999)
        self.kills(w, "the 5-hour window resets in 1 min", test_kill_after=1)
        w = seen(five=99.0, seven=99.0, wrap_started=NOW - 999)
        self.kills(w, "5-hour usage reached 99%", test_kill_after=1)
        w = seen(five=10.0, seven=99.0, wrap_started=NOW - 999)
        self.kills(w, "7-day usage reached 99%", test_kill_after=1)
        w = seen(wrap_started=NOW - 999)
        self.kills(w, "the wrap-up took too long", test_kill_after=1)
        w = seen()
        self.kills(w, "test: forced kill after 1 s", test_kill_after=1)

    def test_a_kill_comes_before_a_wrap_up_and_before_the_user(self) -> None:
        w = seen(five=88.0)
        self.assertEqual(tick(w, user_active=True), "kill")
        self.assertIsNone(w.wrap_started)

    def test_a_run_that_was_killed_is_not_checked_again(self) -> None:
        w = seen(five=88.0)
        self.assertEqual(tick(w), "kill")
        self.assertIsNone(tick(w, NOW + 2, user_active=True, paused=True))
        self.assertEqual(w.stop, "killed: 5-hour usage reached 88%")
        self.assertIsNone(w.wrap_started)

    def test_kill_reason_alone_knows_the_remembered_window(self) -> None:
        self.assertEqual(watch.kill_reason(lim(), watch.Watch(started=NOW, window_end=NOW + 60), NOW),
                         "the 5-hour window resets in 1 min")
        self.assertIsNone(watch.kill_reason(lim(), watch.Watch(started=NOW), NOW))

    def test_no_reading_no_window_nothing_to_stop(self) -> None:
        self.assertIsNone(tick(watch.Watch(started=NOW - 60)))


class WrapUps(unittest.TestCase):
    def wraps(self, w: watch.Watch, reason: str, **kw: object) -> None:
        self.assertEqual(tick(w, **kw), "wrap")
        self.assertEqual((w.stop, w.wrap_started), ("wrap-up: " + reason, NOW))

    def test_the_wrap_up_point_is_greater_than_or_equal(self) -> None:
        self.wraps(seen(five=85.0), "5-hour usage reached 85%")
        self.wraps(seen(five=86.5), "5-hour usage reached 86.5%")
        self.assertIsNone(tick(seen(five=84.9)))

    def test_the_windows_end_is_less_than_or_equal(self) -> None:
        self.wraps(seen(left=600), "the 5-hour window resets in 10 min")
        self.wraps(seen(left=200), "the 5-hour window resets in 3 min")
        self.assertIsNone(tick(seen(left=601)))

    def test_the_runs_length_is_greater_than_or_equal(self) -> None:
        self.wraps(seen(started=NOW - 45 * 60), "the run reached 45 minutes")
        self.assertIsNone(tick(seen(started=NOW - 45 * 60 + 1)))

    def test_a_limit_in_minutes_prints_as_a_whole_number(self) -> None:
        """`:g`, never "45.0 minutes"; a half minute stays a half."""
        self.assertEqual(watch.wrap_reason(lim(max_run_minutes=45.0), seen(started=NOW - 3000), NOW,
                                           user_active=False, paused=False), "the run reached 45 minutes")
        self.assertEqual(watch.wrap_reason(lim(max_run_minutes=0.5), seen(started=NOW - 60), NOW,
                                           user_active=False, paused=False), "the run reached 0.5 minutes")

    def test_the_user_pause_and_the_test_timer(self) -> None:
        self.wraps(seen(), "you started using Claude Code", user_active=True)
        self.wraps(seen(), "you paused idle runs", paused=True)
        self.wraps(seen(), "test: forced wrap-up after 30 s", test_wrap_after=30)
        self.assertIsNone(tick(seen(), test_wrap_after=61))

    def test_the_order_of_the_reasons(self) -> None:
        w = seen(five=85.0, left=500, started=NOW - 3000)
        self.wraps(w, "5-hour usage reached 85%", user_active=True, paused=True, test_wrap_after=1)
        w = seen(left=500, started=NOW - 3000)
        self.wraps(w, "the 5-hour window resets in 8 min", user_active=True, paused=True, test_wrap_after=1)
        self.wraps(seen(started=NOW - 3000), "the run reached 45 minutes", user_active=True, paused=True,
                   test_wrap_after=1)
        self.wraps(seen(), "you started using Claude Code", user_active=True, paused=True, test_wrap_after=1)
        self.wraps(seen(), "you paused idle runs", paused=True, test_wrap_after=1)

    def test_a_quiet_run_goes_on(self) -> None:
        w = seen()
        self.assertIsNone(tick(w))
        self.assertEqual((w.stop, w.wrap_started), ("finished", None))

    def test_no_second_wrap_up(self) -> None:
        w = seen(five=85.0)
        self.assertEqual(tick(w), "wrap")
        self.assertIsNone(tick(w, NOW + 2, user_active=True, paused=True))
        self.assertEqual((w.stop, w.wrap_started), ("wrap-up: 5-hour usage reached 85%", NOW))
        self.assertIsNone(watch.wrap_reason(lim(), w, NOW + 2, user_active=True, paused=True))

    def test_the_window_is_remembered(self) -> None:
        w = seen(left=3600)
        self.assertIsNone(w.window_end)
        tick(w)
        self.assertEqual(w.window_end, NOW + 3600)

    def test_a_wrap_up_ends_in_a_kill_after_the_grace(self) -> None:
        w = seen(five=86.0)
        self.assertEqual(tick(w), "wrap")
        self.assertIsNone(tick(w, NOW + 299))
        self.assertEqual(tick(w, NOW + 300), "kill")
        self.assertEqual(w.stop, "killed: the wrap-up took too long")

    def test_nan_in_a_reading_never_trips_a_limit(self) -> None:
        r = Reading(Window(float("nan"), NOW + 3600), Window(float("nan"), WEEK_LATER), NOW)
        self.assertIsNone(tick(watch.Watch(started=NOW - 60, reading=r)))


class Stream(unittest.TestCase):
    THINK = {"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 500}

    def test_a_long_silent_think_is_a_runaway(self) -> None:
        """S029: v1's test. One Opus think ran to ~128k tokens without writing anything; the usage readings, which
        only come when a request starts, never showed it."""
        t = 0
        for msg in ({"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 5000},
                    {"type": "rate_limit_event"},
                    {"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 61000}):
            t = watch.thinking_after(t, msg)
        self.assertEqual(t, 61000)
        self.assertGreaterEqual(t, lim().max_thinking_tokens)
        self.assertEqual(watch.thinking_after(t, {"type": "assistant", "message": {}}), 0)
        self.assertTrue(watch.is_runaway("killed: runaway: thought about 61,000 tokens"))
        self.assertFalse(watch.is_runaway("killed: 5-hour usage reached 88%"))
        self.assertFalse(watch.is_runaway("wrap-up: you paused idle runs"))
        self.assertFalse(watch.is_runaway("runaway: not killed"))

    def test_the_estimate_starts_again_and_other_messages_change_nothing(self) -> None:
        """S029: the estimate replaces the count (a new request starts again); other messages keep it."""
        self.assertEqual(watch.thinking_after(9000, {**self.THINK, "estimated_tokens": 20}), 20)
        self.assertEqual(watch.thinking_after(9000, {**self.THINK, "estimated_tokens": 0}), 0)
        self.assertEqual(watch.thinking_after(500, {"type": "user"}), 500)
        self.assertEqual(watch.thinking_after(500, {"type": "system", "subtype": "init"}), 500)
        self.assertEqual(watch.thinking_after(500, {"raw": "not json"}), 500)

    def test_a_float_estimate_is_cut_to_a_whole_number(self) -> None:
        self.assertEqual(watch.thinking_after(0, {**self.THINK, "estimated_tokens": 1234.9}), 1234)

    def test_bad_estimates_and_bad_messages_change_nothing(self) -> None:
        """S029: a NaN, an infinity, a bool, a negative number, text, nothing; a message that isn't a dict."""
        for bad in (float("nan"), float("inf"), -float("inf"), True, False, -5, -0.5, "many", None, [5], 10 ** 400):
            self.assertEqual(watch.thinking_after(7, {**self.THINK, "estimated_tokens": bad}), 7, bad)
        self.assertEqual(watch.thinking_after(7, {"type": "system", "subtype": "thinking_tokens"}), 7)
        for msg in ("not a dict", None, 5, ["assistant"], math.nan):
            self.assertEqual(watch.thinking_after(7, msg), 7, msg)


class NoInternet(unittest.TestCase):
    OFFLINE = {"is_error": True, "result": "API Error: Connection error."}

    def test_a_run_without_internet_is_not_a_failed_try(self) -> None:
        """S025: v1's test. The user's nights without internet (2026-12-06): such a run must not count against the
        step."""
        self.assertTrue(watch.net_stop("finished", False, 1, self.OFFLINE, "").startswith(watch.UNREACHED))
        self.assertTrue(watch.net_stop("finished", False, 1, {}, "spawn failed\n").endswith("spawn failed"))
        self.assertTrue(watch.net_stop("finished", True, 1, self.OFFLINE, "").startswith(watch.DISCONNECTED))
        self.assertEqual(watch.net_stop("finished", True, 1, {"is_error": True, "result": "max turns"}, ""),
                         "finished")
        self.assertEqual(watch.net_stop("finished", True, 0, {"result": "done"}, ""), "finished")
        self.assertEqual(watch.net_stop("wrap-up: quota", False, 1, self.OFFLINE, ""), "wrap-up: quota")

    def test_v1s_sentences(self) -> None:
        """S025: the words of both stops."""
        self.assertEqual(watch.net_stop("finished", False, 1, {}, "starting\nfetch failed\n"),
                         "error: the run never reached Claude (no internet, or the CLI couldn't start): fetch failed")
        self.assertEqual(watch.net_stop("finished", True, 1, self.OFFLINE, ""),
                         "error: the connection to Claude was lost: API Error: Connection error.")

    def test_an_error_without_a_word_to_quote_has_no_dangling_colon(self) -> None:
        self.assertEqual(watch.net_stop("finished", False, 1, {}, ""),
                         "error: the run never reached Claude (no internet, or the CLI couldn't start)")
        self.assertEqual(watch.net_stop("finished", True, 1, {"is_error": True}, "ECONNRESET"),
                         "error: the connection to Claude was lost: ECONNRESET")

    def test_a_crash_with_a_return_code_counts_even_without_an_error_result(self) -> None:
        self.assertTrue(watch.net_stop("finished", False, -1, {}, "boom").startswith(watch.UNREACHED))
        self.assertEqual(watch.net_stop("finished", False, None, {}, "boom"), "finished")

    def test_the_connection_error_may_be_only_in_stderr(self) -> None:
        got = watch.net_stop("finished", True, 1, {"is_error": True, "result": "failed"}, "x\ngetaddrinfo ENOTFOUND\n")
        self.assertEqual(got, "error: the connection to Claude was lost: failed")
        late = "ECONNRESET" + "x" * 2500
        self.assertEqual(watch.net_stop("finished", True, 1, {"is_error": True, "result": "failed"}, late), "finished")

    def test_the_quoted_error_is_one_line_cut_at_150_characters(self) -> None:
        got = watch.net_stop("finished", False, 1, {"is_error": True, "result": "a\nb " + "c" * 400}, "")
        self.assertTrue(got.endswith(": a b " + "c" * 146), got)
        self.assertNotIn("\n", got)

    def test_every_connection_word_counts(self) -> None:
        for word in ("connection error", "Connection refused", "network error", "ENOTFOUND", "ECONNRESET", "ETIMEDOUT",
                     "EAI_AGAIN", "fetch failed", "socket hang up", "getaddrinfo"):
            got = watch.net_stop("finished", True, 1, {"is_error": True, "result": word}, "")
            self.assertTrue(got.startswith(watch.DISCONNECTED), word)


class Asked(unittest.TestCase):
    """G5 step 40: a run the user's switch stops."""

    def test_a_reason_kills_the_run_even_while_it_wraps_up(self) -> None:
        """E36: "killed: <reason>", which costs no try; nothing without a reason."""
        w = seen()
        self.assertIsNone(tick(w, stop_reason=None))
        self.assertEqual(tick(w, stop_reason="you made its app more private"), "kill")
        self.assertEqual(w.stop, "killed: you made its app more private")
        self.assertFalse(watch.is_runaway(w.stop))
        wrapping = seen(five=86.0)
        self.assertEqual(tick(wrapping), "wrap")
        self.assertEqual(tick(wrapping, stop_reason="x"), "kill")
        self.assertEqual(watch.kill_reason(lim(), seen(), NOW, stop_reason="x"), "x")


if __name__ == "__main__":
    unittest.main()
