"""Acceptance tests of step 22 (G3 brief, recipe 1.1): the run watcher.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
Every stop is v1's sentence (runner\\claude_run.py, run's loop), word for word.
"""
import support  # noqa: F401

import unittest

if not (support.CODE / "steps" / "22-report.md").exists():
    raise unittest.SkipTest("step 22 isn't built yet (no v2\\steps\\22-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.engine import watch  # noqa: E402
from thinkerer.engine.usage import Reading, Window  # noqa: E402

NOW = support.NOW
LATER = NOW + 3 * 3600
WEEK_LATER = NOW + 3 * 24 * 3600


def lim():
    return watch.limits(config.load(None, support.CODE))


def seen(five=10.0, left=3600.0, seven=10.0, started=NOW - 60, **kw):
    r = Reading(Window(five, NOW + left), Window(seven, WEEK_LATER), NOW)
    return watch.Watch(started=started, reading=r, **kw)


class Kills(unittest.TestCase):
    def kills(self, w, reason, **kw):
        self.assertEqual(watch.tick(lim(), w, NOW, user_active=False, paused=False, **kw), "kill")
        self.assertEqual(w.stop, "killed: " + reason)

    def test_the_limits_come_from_the_config(self):
        """The watcher's numbers are the config's (v2's defaults: v1's)."""
        got = lim()
        self.assertEqual((got.wrap_up_at, got.hard_stop_at, got.weekly_ceiling, got.max_run_minutes,
                          got.max_thinking_tokens), (85, 88, 98, 45, 60000))

    def test_no_sandbox(self):
        """A step in Ubuntu whose sandbox didn't start is stopped before it uses commands."""
        self.kills(seen(no_sandbox=True), watch.NO_SANDBOX)
        self.assertEqual(watch.NO_SANDBOX, "the sandbox didn't start, so the run was stopped before it could use commands")

    def test_a_long_silent_think_is_a_runaway(self):
        """S029: thinking up to the cap without doing anything kills the run, and counts as a failed try."""
        w = seen(thinking=60000)
        self.kills(w, "runaway: thought about 60,000 tokens in one go without doing anything")
        self.assertTrue(watch.is_runaway(w.stop))
        self.assertFalse(watch.is_runaway("killed: 5-hour usage reached 88%"))

    def test_the_windows_end(self):
        """3 minutes before the reset kills; a run that slept past the reset is killed too."""
        self.kills(seen(left=120), "the 5-hour window resets in 2 min")
        self.kills(watch.Watch(started=NOW - 60, window_end=NOW - 10), "the 5-hour window reset while the PC slept")

    def test_the_usage_limits(self):
        """The 5-hour hard stop and the week's ceiling kill."""
        self.kills(seen(five=88.0), "5-hour usage reached 88%")
        self.kills(seen(seven=98.0), "7-day usage reached 98%")

    def test_a_wrap_up_that_takes_too_long(self):
        """The grace after a wrap-up is 5 minutes."""
        self.kills(seen(wrap_started=NOW - 300), "the wrap-up took too long")

    def test_the_kill_test_timer(self):
        """--test-kill-after."""
        self.kills(seen(), "test: forced kill after 30 s", test_kill_after=30)


class WrapUps(unittest.TestCase):
    def wraps(self, w, reason, user_active=False, paused=False, **kw):
        self.assertEqual(watch.tick(lim(), w, NOW, user_active=user_active, paused=paused, **kw), "wrap")
        self.assertEqual((w.stop, w.wrap_started), ("wrap-up: " + reason, NOW))

    def test_each_reason(self):
        """The wrap-up point, the window's end, the run's length, the user, PAUSE and the test timer."""
        self.wraps(seen(five=85.0), "5-hour usage reached 85%")
        self.wraps(seen(left=600), "the 5-hour window resets in 10 min")
        self.wraps(seen(started=NOW - 45 * 60), "the run reached 45 minutes")
        self.wraps(seen(), "you started using Claude Code", user_active=True)
        self.wraps(seen(), "you paused idle runs", paused=True)
        self.wraps(seen(), "test: forced wrap-up after 30 s", test_wrap_after=30)

    def test_nothing_to_do_and_no_second_wrap_up(self):
        """A quiet run goes on; a run already wrapping up isn't wrapped up again; a kill comes before a wrap-up."""
        w = seen()
        self.assertIsNone(watch.tick(lim(), w, NOW, user_active=False, paused=False))
        self.assertEqual(w.stop, "finished")
        w = seen(five=85.0)
        watch.tick(lim(), w, NOW, user_active=False, paused=False)
        self.assertIsNone(watch.tick(lim(), w, NOW + 2, user_active=True, paused=True))
        self.assertEqual(w.stop, "wrap-up: 5-hour usage reached 85%")
        w = seen(five=88.0)
        self.assertEqual(watch.tick(lim(), w, NOW, user_active=True, paused=False), "kill")

    def test_the_window_is_remembered(self):
        """Once the run watched a window, its end stays known though the reading goes stale."""
        w = seen(left=3600)
        watch.tick(lim(), w, NOW, user_active=False, paused=False)
        self.assertEqual(w.window_end, NOW + 3600)


class Stream(unittest.TestCase):
    def test_thinking_tokens(self):
        """S029: the running estimate; any assistant message ends the silence; bad estimates change nothing."""
        think = {"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 500}
        self.assertEqual(watch.thinking_after(10, think), 500)
        self.assertEqual(watch.thinking_after(500, {"type": "assistant"}), 0)
        self.assertEqual(watch.thinking_after(500, {"type": "user"}), 500)
        for bad in (float("nan"), True, -5, "many"):
            self.assertEqual(watch.thinking_after(7, {**think, "estimated_tokens": bad}), 7, bad)
        self.assertEqual(watch.thinking_after(7, "not a dict"), 7)

    def test_a_run_without_internet_is_not_a_failed_try(self):
        """S025: never reached, or the connection lost, are error stops; anything else is kept."""
        self.assertEqual(watch.net_stop("finished", False, 1, {}, "starting\nfetch failed\n"),
                         "error: the run never reached Claude (no internet, or the CLI couldn't start): fetch failed")
        self.assertEqual(watch.net_stop("finished", True, 1, {"is_error": True, "result": "API Error: Connection error."}, ""),
                         "error: the connection to Claude was lost: API Error: Connection error.")
        self.assertEqual(watch.net_stop("finished", True, 1, {"is_error": True, "result": "bad step"}, ""), "finished")
        self.assertEqual(watch.net_stop("finished", True, 0, {}, ""), "finished")
        self.assertEqual(watch.net_stop("killed: x", False, 1, {}, ""), "killed: x")


if __name__ == "__main__":
    unittest.main()
