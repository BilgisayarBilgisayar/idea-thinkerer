"""The gates: engine\\decide.py (G3 brief, steps 17 and 18). v1's DecideTests cases for the gates rebuilt on the new
functions (one test per gate, named by its Q line), plus the brief's extra cases: Run now's two bypasses, the gates'
boundaries ("less than" or "at most"), the order of the gates, a window idle runs started, and the saved decision's
shape with every kind of bad file."""
import support  # noqa: F401

import copy
import json
import unittest
from dataclasses import replace

from thinkerer import config
from thinkerer.engine import decide
from thinkerer.engine.usage import Reading, Window

NOW = support.NOW
MIN = 60
WINDOW_S = 5 * 3600
NO_WINDOW = "no active 5-hour window (idle runs never start one)"
ACTIVE = ("you used Claude Code after the last known reset, so a window is active; "
          "probing for its reset time")
WEEK_RESET = NOW + 3.5 * 24 * 3600        # half way through the week: the pace line is at 49%


def cfg() -> config.Config:
    return config.load(None, support.CODE)


def reading(five=10.0, left=30 * MIN, seven=10.0, status="", age=0.0, week_reset=WEEK_RESET):
    week = None if seven is None else Window(seven, week_reset)
    return Reading(Window(five, NOW + left, status), week, NOW - age)


def task(title="Step", cost=5.0, **kw):
    return decide.Task("execute", title, cost, **kw)


def snap(r=None, tasks=None, heartbeat=None, **kw):
    return decide.Snapshot(NOW, reading() if r is None else r, heartbeat, [task()] if tasks is None else tasks, **kw)


def bare(tasks, heartbeat=None, **kw):
    """A snapshot with no usage reading at all."""
    return decide.Snapshot(NOW, None, heartbeat, tasks, **kw)


class Base(unittest.TestCase):
    def go(self, s):
        return decide.decide(s, cfg())

    def skips(self, s, reason):
        d = self.go(s)
        self.assertEqual((d.action, d.reasons), ("skip", [reason]))
        return d


class Gates(Base):
    def test_with_everything_in_order_the_first_task_runs(self):
        """Q012: the first task runs, with v1's two reasons and nothing bypassed."""
        d = self.go(snap(tasks=[task("first"), task("second", 1.0)]))
        self.assertEqual((d.action, d.task.title, d.bypassed, d.starts_window), ("run", "first", [], False))
        self.assertEqual(d.reasons, ["5-hour usage 10% (resets in 30 min), 7-day 10% (pace line 49%), headroom 75%",
                                     "execute: first (about 5%)"])

    def test_pause_and_lock(self):
        """Q013: another run in progress, or the PAUSE file, skips; the lock is named first."""
        self.skips(snap(locked=True), "another idle run is in progress")
        self.skips(snap(paused=True), "the PAUSE file exists")
        self.skips(snap(paused=True, locked=True), "another idle run is in progress")
        self.skips(snap(paused=True, force=True), "the PAUSE file exists")
        self.skips(snap(locked=True, run_now=True), "another idle run is in progress")

    def test_no_window_is_never_started(self):
        """Q012: no active 5-hour window skips, forced or not, with a reset that has passed too."""
        why = "no active 5-hour window (idle runs never start one)"
        self.skips(decide.Snapshot(NOW, None, None, [task()]), why)
        self.skips(decide.Snapshot(NOW, None, None, [task()], force=True), why)
        self.skips(decide.Snapshot(NOW, Reading(None, Window(10, WEEK_RESET), NOW), None, [task()]), why)
        self.skips(snap(reading(left=-10 * MIN)), why)
        self.skips(snap(reading(left=0)), why)

    def test_spend_zone(self):
        """Q014: runs start only in the last 60 minutes; a forced run skips this gate."""
        self.skips(snap(reading(left=2 * 3600)), "the 5-hour window resets in 2 h 0 min; runs start 60 min before the reset")
        d = self.go(snap(reading(left=2 * 3600), force=True))
        self.assertEqual((d.action, d.bypassed), ("run", ["spend zone"]))
        self.assertEqual(self.go(snap(reading(left=60 * MIN))).action, "run")          # exactly 60 min: inside
        self.assertEqual(self.go(snap(reading(left=60 * MIN + 1))).action, "skip")

    def test_too_close_to_the_reset_even_when_forced(self):
        """Q015: no run within 12 minutes of the reset, forced or not; exactly 12 minutes is enough."""
        for force in (False, True):
            self.skips(snap(reading(left=10 * MIN), force=force),
                       "the 5-hour window resets in 10 min, too close to start a run")
        self.skips(snap(reading(left=12 * MIN - 1)), "the 5-hour window resets in 12 min, too close to start a run")
        self.assertEqual(self.go(snap(reading(left=12 * MIN))).action, "run")

    def test_user_activity(self):
        """Q016: no run while the user used Claude Code in the last 20 minutes; forced skips this gate."""
        self.skips(snap(heartbeat=NOW - 5 * MIN), "you used Claude Code 5 min ago")
        d = self.go(snap(heartbeat=NOW - 5 * MIN, force=True))
        self.assertEqual((d.action, d.bypassed), ("run", ["you are active"]))
        self.assertEqual(self.go(snap(heartbeat=NOW - 21 * MIN)).action, "run")
        self.assertEqual(self.go(snap(heartbeat=NOW - 20 * MIN)).action, "run")        # exactly 20 min: away
        self.skips(snap(heartbeat=NOW - 20 * MIN + 1), "you used Claude Code 20 min ago")
        self.assertEqual(self.go(snap(heartbeat=None)).action, "run")

    def test_a_stale_reading_probes_once(self):
        """Q017: a reading over 15 minutes old probes once; one already too high skips without a probe."""
        d = self.go(snap(reading(age=20 * MIN)))
        self.assertEqual((d.action, d.reasons, d.task), ("probe", ["the usage reading is 20 min old"], None))
        self.assertEqual(self.go(snap(reading(age=20 * MIN), probed=True)).action, "run")
        self.skips(snap(reading(five=85.0, age=20 * MIN)), "5-hour usage is 85%, at or above the wrap-up point (85%)")
        self.assertEqual(self.go(snap(reading(age=15 * MIN))).action, "run")           # exactly 15 min: not stale
        self.assertEqual(self.go(snap(reading(age=15 * MIN + 1))).action, "probe")

    def test_the_wrap_up_point(self):
        """Q017: usage at the wrap-up point (85%) skips, below it runs; a rejected 5-hour status comes next."""
        self.skips(snap(reading(five=85.0)), "5-hour usage is 85%, at or above the wrap-up point (85%)")
        self.skips(snap(reading(five=99.5)), "5-hour usage is 99.5%, at or above the wrap-up point (85%)")
        self.assertEqual(self.go(snap(reading(five=84.9), tasks=[task(cost=0.05)])).action, "run")

    def test_rejected_status(self):
        """Q018: a "rejected" 5-hour status skips; any other status is fine."""
        self.skips(snap(reading(status="rejected")), "the 5-hour limit is reached")
        self.assertEqual(self.go(snap(reading(status="allowed"))).action, "run")

    def test_headroom_picks_the_first_task_that_fits(self):
        """Q019: the first task under the wrap-up point runs; none fitting names the cheapest; cost equal to the headroom fits."""
        d = self.go(snap(tasks=[task("big", 90.0), task("mid", 50.0), task("small", 10.0)]))
        self.assertEqual(d.task.title, "mid")
        self.skips(snap(tasks=[task("big", 90.0), task("large", 80.0)]),
                   "headroom 75% is less than the cheapest task (80%)")
        self.assertEqual(self.go(snap(tasks=[task("exact", 75.0)])).task.title, "exact")
        self.skips(snap(tasks=[task("over", 75.1)]), "headroom 75% is less than the cheapest task (75.1%)")

    def test_weekly_pace_line(self):
        """Q020: at or above the pace line skips; a forced run skips this gate and says so."""
        self.skips(snap(reading(seven=60.0)),
                   "7-day usage is 60%, above the pace line (49% at this point in the week)")
        self.skips(snap(reading(seven=49.0)), "7-day usage is 49%, above the pace line (49% at this point in the week)")
        self.assertEqual(self.go(snap(reading(seven=48.9))).action, "run")
        d = self.go(snap(reading(seven=60.0), force=True))
        self.assertEqual((d.action, d.bypassed), ("run", ["weekly pace"]))

    def test_the_pace_line_is_the_ceiling_while_the_whole_week_is_on(self):
        """Q020: with the pace line off (Right now) the line is the weekly ceiling, and its name says so."""
        c = cfg()
        c["quota"]["weekly_pace"] = False
        d = decide.decide(snap(reading(seven=60.0)), c)
        self.assertEqual(d.action, "run")
        self.assertIn("weekly ceiling (Right now, no pace line) 98%", d.reasons[0])

    def test_weekly_ceiling_even_when_forced(self):
        """Q021: the ceiling (98%) holds for forced runs too, and comes before the pace line."""
        self.skips(snap(reading(seven=98.0), force=True), "7-day usage is 98%, at or above the ceiling (98%)")
        self.skips(snap(reading(seven=98.0)), "7-day usage is 98%, at or above the ceiling (98%)")
        d = self.go(snap(reading(seven=97.9), force=True))
        self.assertEqual((d.action, d.bypassed), ("run", ["weekly pace"]))

    def test_missing_seven_day(self):
        """Q027: no 7-day reading skips (after the 5-hour gates)."""
        self.skips(snap(reading(seven=None)), "no 7-day reading, so weekly pacing can't be checked")
        self.skips(snap(reading(seven=None), force=True), "no 7-day reading, so weekly pacing can't be checked")

    def test_nothing_to_do(self):
        """Q028: no tasks skips with "nothing to do"."""
        self.skips(snap(tasks=[]), "nothing to do")

    def test_the_gates_come_in_v1s_order(self):
        """Q012-Q028: the lock, PAUSE, no window, too close, the spend zone, activity, the wrap-up point, rejected, the
        stale probe, no 7-day, the ceiling, the pace line, no tasks."""
        bad = dict(five=90.0, seven=99.0, status="rejected", age=20 * MIN)
        self.skips(snap(reading(left=2 * 3600, **bad), locked=True, paused=True), "another idle run is in progress")
        self.skips(snap(reading(left=2 * 3600, **bad), paused=True), "the PAUSE file exists")
        self.skips(snap(reading(left=-MIN, **bad), heartbeat=NOW - MIN),
                   "no active 5-hour window (idle runs never start one)")
        self.skips(snap(reading(left=10 * MIN, **bad), heartbeat=NOW - MIN),
                   "the 5-hour window resets in 10 min, too close to start a run")
        self.skips(snap(reading(left=2 * 3600, **bad), heartbeat=NOW - MIN),
                    "the 5-hour window resets in 2 h 0 min; runs start 60 min before the reset")
        self.skips(snap(reading(**bad), heartbeat=NOW - 5 * MIN), "you used Claude Code 5 min ago")
        self.skips(snap(reading(**bad)), "5-hour usage is 90%, at or above the wrap-up point (85%)")
        self.skips(snap(reading(**{**bad, "five": 10.0})), "the 5-hour limit is reached")
        d = self.go(snap(reading(seven=99.0, age=20 * MIN)))
        self.assertEqual((d.action, d.reasons), ("probe", ["the usage reading is 20 min old"]))   # before the 7-day gates
        self.skips(snap(reading(seven=99.0), tasks=[]), "7-day usage is 99%, at or above the ceiling (98%)")
        self.skips(snap(reading(seven=60.0), tasks=[]), "7-day usage is 60%, above the pace line (49% at this point in the week)")

    def test_a_decision_changes_nothing_it_was_given(self):
        """Q012: the snapshot, its tasks and the config are the same after deciding."""
        s, c = snap(heartbeat=NOW - 5 * MIN, force=True), cfg()
        before, cbefore = copy.deepcopy(s), copy.deepcopy(dict(c))
        decide.decide(s, c)
        self.assertEqual(s, before)
        self.assertEqual(dict(c), cbefore)


class WindowsIdleRunsStarted(Base):
    def test_own_window_cap(self):
        """Q012: in a window idle runs started, runs stop at the cap (30%); a forced run keeps the usual wrap-up point."""
        step = task("s", 10.0)
        self.assertEqual(self.go(snap(reading(five=10.0), tasks=[step], own_window=True)).action, "run")
        self.skips(snap(reading(five=25.0), tasks=[step], own_window=True), "headroom 5% is less than the cheapest task (10%)")
        self.skips(snap(reading(five=30.0), tasks=[step], own_window=True),
                   "5-hour usage is 30%, at or above the cap for a window idle runs started (30%)")
        self.assertEqual(self.go(snap(reading(five=30.0), tasks=[step], own_window=True, force=True)).action, "run")


class KeepGoing(Base):
    def test_a_whole_project_build_skips_the_spend_zone_and_activity_under_its_own_names(self):
        """Q014, Q016: keep_going bypasses both gates, named "whole project: ..." (v1); every other gate holds."""
        d = self.go(snap(reading(left=2 * 3600), heartbeat=NOW - 5 * MIN, keep_going=True))
        self.assertEqual((d.action, d.bypassed), ("run", ["whole project: spend zone", "whole project: you are active"]))
        d = self.go(snap(reading(left=2 * 3600), heartbeat=NOW - 5 * MIN, keep_going=True, force=True))
        self.assertEqual(d.bypassed, ["spend zone", "you are active"])
        self.skips(snap(reading(left=10 * MIN), keep_going=True),
                   "the 5-hour window resets in 10 min, too close to start a run")
        self.skips(snap(reading(five=86.0, left=2 * 3600), keep_going=True),
                   "5-hour usage is 86%, at or above the wrap-up point (85%)")
        self.skips(snap(reading(seven=60.0, left=2 * 3600), keep_going=True),
                   "7-day usage is 60%, above the pace line (49% at this point in the week)")


class RunNow(Base):
    def test_run_now_passes_the_spend_zone_and_your_activity(self):
        """Q014, Q016, SPEC 5.2's Run now: both gates are bypassed, under the two new sentences."""
        d = self.go(snap(reading(left=2 * 3600), heartbeat=NOW - 5 * MIN, run_now=True))
        self.assertEqual((d.action, d.bypassed), ("run", ["Run now: spend zone", "Run now: you are active"]))
        d = self.go(snap(reading(left=2 * 3600), run_now=True))
        self.assertEqual(d.bypassed, ["Run now: spend zone"])
        d = self.go(snap(heartbeat=NOW - 5 * MIN, run_now=True))
        self.assertEqual(d.bypassed, ["Run now: you are active"])
        self.assertEqual(self.go(snap(run_now=True)).bypassed, [])                     # nothing to bypass: nothing said

    def test_force_wins_over_run_now_in_the_words(self):
        """Q014, Q016: a forced Run now pass names its bypasses as a forced run does."""
        d = self.go(snap(reading(left=2 * 3600), heartbeat=NOW - 5 * MIN, run_now=True, force=True))
        self.assertEqual(d.bypassed, ["spend zone", "you are active"])

    def test_run_now_keeps_every_other_gate(self):
        """Q015, Q017, Q021, Q020: Run now still stops at the wrap-up point, the ceiling, the pace line and too close."""
        for r, reason in ((reading(five=85.0, left=2 * 3600), "5-hour usage is 85%, at or above the wrap-up point (85%)"),
                          (reading(seven=98.0), "7-day usage is 98%, at or above the ceiling (98%)"),
                          (reading(seven=60.0), "7-day usage is 60%, above the pace line (49% at this point in the week)"),
                          (reading(left=10 * MIN), "the 5-hour window resets in 10 min, too close to start a run"),
                          (reading(status="rejected", left=2 * 3600), "the 5-hour limit is reached")):
            self.skips(snap(r, run_now=True), reason)
        self.skips(decide.Snapshot(NOW, None, None, [task()], run_now=True),
                   "no active 5-hour window (idle runs never start one)")
        self.skips(snap(run_now=True, locked=True), "another idle run is in progress")
        self.skips(snap(run_now=True, paused=True), "the PAUSE file exists")
        self.assertEqual(self.go(snap(reading(age=20 * MIN), run_now=True)).action, "probe")

    def test_a_whole_project_build_in_a_run_now_pass_keeps_its_own_name(self):
        """Q014, Q016: with keep_going and run_now both set, v1's "whole project: " words are the ones used (call)."""
        d = self.go(snap(reading(left=2 * 3600), heartbeat=NOW - 5 * MIN, run_now=True, keep_going=True))
        self.assertEqual(d.bypassed, ["whole project: spend zone", "whole project: you are active"])


class Windows(Base):
    """Step 18: what happens with no active window (v1's DecideTests window and probe cases)."""

    def test_activity_after_the_reset_probes_once(self):
        """Q007, Q009: activity after the last known reset probes; a probe that gave nothing isn't repeated."""
        ended = reading(left=-3600)
        d = self.go(snap(ended, heartbeat=NOW - 30 * MIN))
        self.assertEqual((d.action, d.reasons, d.starts_window), ("probe", [ACTIVE], False))
        self.skips(snap(ended, heartbeat=NOW - 30 * MIN, probed=True), "a probe gave no 5-hour reading")
        d = self.go(decide.Snapshot(NOW, None, NOW - 30 * MIN, [task()]))      # no reading at all
        self.assertEqual((d.action, d.reasons), ("probe", [ACTIVE]))
        d = self.go(decide.Snapshot(NOW, Reading(None, Window(10, WEEK_RESET), NOW), NOW - 30 * MIN, [task()]))
        self.assertEqual(d.action, "probe")

    def test_activity_that_is_old_or_from_before_the_reset_does_not_probe(self):
        """Q007, Q008: over 5 hours old (a probe would start a window), or before the reset, or none: a skip."""
        ended = reading(left=-3600)
        self.skips(snap(ended, heartbeat=NOW - 6 * 3600), NO_WINDOW)
        self.skips(snap(ended, heartbeat=NOW - 2 * 3600), NO_WINDOW)
        self.skips(snap(ended, heartbeat=NOW - 3600), NO_WINDOW)                 # exactly at the reset: not after it
        self.skips(snap(ended), NO_WINDOW)
        old = reading(left=-WINDOW_S - 60)
        self.skips(snap(old, heartbeat=NOW - WINDOW_S), NO_WINDOW)                # exactly 5 hours old
        self.assertEqual(self.go(snap(old, heartbeat=NOW - WINDOW_S + 1)).action, "probe")

    def test_no_window_never_starts_one_even_forced(self):
        """Q008: no reading, or an ended window with no activity since, skips, forced or not."""
        self.skips(decide.Snapshot(NOW, None, None, [task()], force=True), NO_WINDOW)
        self.skips(snap(reading(left=-3600), force=True), NO_WINDOW)
        self.skips(snap(reading(left=-3600), run_now=True), NO_WINDOW)
        self.skips(snap(reading(left=-3600), may_start_window=True), NO_WINDOW)    # the switch is for whole-project builds

    def test_while_you_are_active_only_a_probe(self):
        """Q010: the window their activity opened is read by a probe, but no run starts while a window is known."""
        d = self.go(decide.Snapshot(NOW, None, NOW - 5 * MIN, [task()]))
        self.assertEqual((d.action, d.reasons), ("probe", [ACTIVE]))
        self.skips(snap(heartbeat=NOW - 5 * MIN), "you used Claude Code 5 min ago")

    def test_a_whole_project_build_may_start_a_window(self):
        """Q005: with the switch on, once, and never with the week at its pace line."""
        ended = reading(left=-3600)
        s = snap(ended, [task("w", keep_going=True)], keep_going=True, may_start_window=True)
        d = self.go(s)
        self.assertEqual((d.action, d.starts_window, d.bypassed), ("probe", True, ["starts a window (your switch is on)"]))
        self.assertEqual(d.reasons, ["no 5-hour window is active; starting one for a whole-project build "
                                     "(idle runs stop at 30% of it)"])
        self.skips(replace(s, probed=True), "a probe gave no 5-hour reading")
        self.skips(replace(s, reading=reading(left=-3600, seven=60.0)),
                   "7-day usage is 60%, above the pace line (49%), so no new window is started")
        self.skips(replace(s, may_start_window=False), "no active 5-hour window, and starting one is switched off")
        self.assertEqual(self.go(replace(s, reading=reading(left=-3600, seven=10.0))).action, "probe")
        self.assertEqual(self.go(replace(s, reading=None)).starts_window, True)    # no reading at all

    def test_a_week_that_is_over_does_not_stop_a_new_window(self):
        """Q005: the pace check reads only a 7-day window that hasn't reset; the pace line is the ceiling when pace is off."""
        s = snap(reading(left=-3600, seven=90.0, week_reset=NOW - 60), [task("w", keep_going=True)],
                 keep_going=True, may_start_window=True)
        self.assertEqual(self.go(s).action, "probe")
        c = cfg()
        off = {**c, "quota": {**c["quota"], "weekly_pace": False}}
        d = decide.decide(snap(reading(left=-3600, seven=99.0), [task("w", keep_going=True)], keep_going=True,
                               may_start_window=True), off)
        self.assertEqual(d.action, "skip")
        self.assertEqual(d.reasons, ["7-day usage is 99%, above the weekly ceiling (Right now, no pace line) (98%), "
                                     "so no new window is started"])


class WholeProject(Base):
    def test_the_second_chance_for_whole_project_builds(self):
        """Q004: a keep-going build runs outside the last hour; other tasks wait; every limit holds."""
        tasks = [task("other"), task("whole", keep_going=True)]
        d = decide.decide_all(snap(reading(left=2 * 3600), tasks, heartbeat=NOW - 5 * MIN), cfg())
        self.assertEqual((d.action, d.task.title, d.bypassed), ("run", "whole", ["whole project: spend zone",
                                                                                  "whole project: you are active"]))
        d = decide.decide_all(snap(reading(left=2 * 3600), [task("other")]), cfg())
        self.assertEqual(d.action, "skip")
        d = decide.decide_all(snap(reading(five=85.0, left=2 * 3600), tasks), cfg())
        self.assertEqual(d.reasons[-1], "whole project: 5-hour usage is 85%, at or above the wrap-up point (85%)")
        self.assertEqual(len(d.reasons), 2)
        for bad in (dict(left=10 * MIN), dict(left=-3600), dict(seven=99.0), dict(seven=60.0)):
            self.assertEqual(decide.decide_all(snap(reading(**bad), tasks), cfg()).action, "skip", bad)
        self.assertEqual(decide.decide_all(snap(reading(left=2 * 3600), tasks, paused=True), cfg()).reasons,
                         ["the PAUSE file exists", "whole project: the PAUSE file exists"])

    def test_a_forced_pass_has_no_second_chance_and_a_first_run_stands(self):
        """Q004: force returns the first answer; a first decision that runs or probes is returned as it is."""
        tasks = [task("whole", keep_going=True)]
        d = decide.decide_all(snap(reading(left=2 * 3600), tasks, force=True), cfg())
        self.assertEqual((d.action, d.bypassed), ("run", ["spend zone"]))
        d = decide.decide_all(snap(reading(left=30 * MIN), tasks), cfg())
        self.assertEqual((d.action, d.bypassed), ("run", []))
        d = decide.decide_all(snap(reading(age=20 * MIN), tasks), cfg())
        self.assertEqual(d.action, "probe")

    def test_decide_all_changes_nothing_it_was_given(self):
        """Q004: the snapshot and its tasks are the same after the second chance."""
        s = snap(reading(left=2 * 3600), [task("a"), task("w", keep_going=True)])
        before = copy.deepcopy(s)
        decide.decide_all(s, cfg())
        self.assertEqual(s, before)


class ChatProbe(Base):
    def test_usage_is_read_every_30_minutes_while_you_chat(self):
        """Q011: due at 28 minutes (2 minutes' slack), even paused; the words are v1's."""
        q = cfg()["quota"]
        words = "you're using Claude Code and the usage reading is {} min old (checked every 30 min while you chat)"
        d = self.go(snap(reading(age=29 * MIN), heartbeat=NOW - 5 * MIN, paused=True))
        self.assertEqual((d.action, d.reasons), ("probe", [words.format(29)]))
        self.assertEqual(decide.chat_probe(snap(reading(age=28 * MIN), heartbeat=NOW - 5 * MIN), q).reasons,
                         [words.format(28)])
        self.assertIsNone(decide.chat_probe(snap(reading(age=28 * MIN - 1), heartbeat=NOW - 5 * MIN), q))
        self.assertIsNone(decide.chat_probe(snap(reading(age=27 * MIN), heartbeat=NOW - 5 * MIN), q))

    def test_not_when_away_off_or_already_probed(self):
        """Q011: not after 20 minutes away, not when 0, not when a probe ran, not with no activity."""
        q, due = cfg()["quota"], reading(age=29 * MIN)
        self.assertIsNone(decide.chat_probe(snap(due, heartbeat=NOW - 20 * MIN), q))
        self.assertIsNotNone(decide.chat_probe(snap(due, heartbeat=NOW - 20 * MIN + 1), q))
        self.assertIsNone(decide.chat_probe(snap(due, heartbeat=NOW - 5 * MIN, probed=True), q))
        self.assertIsNone(decide.chat_probe(snap(due, heartbeat=NOW - 5 * MIN), {**q, "chat_probe_minutes": 0}))
        self.assertIsNone(decide.chat_probe(snap(due, heartbeat=NOW - 5 * MIN), {k: v for k, v in q.items()
                                                                                  if k != "chat_probe_minutes"}))
        self.assertIsNone(decide.chat_probe(snap(due), q))
        self.assertIsNone(decide.chat_probe(snap(due, heartbeat=0.0), q))

    def test_the_lock_comes_first_and_it_never_starts_a_window(self):
        """Q011: another run holding the lock skips; with the window ended, only activity after the reset probes."""
        q = cfg()["quota"]
        self.skips(snap(reading(age=29 * MIN), heartbeat=NOW - 5 * MIN, locked=True), "another idle run is in progress")
        self.assertIsNone(decide.chat_probe(snap(reading(left=-60), heartbeat=NOW - 5 * MIN), q))
        d = decide.chat_probe(snap(reading(left=-3600), heartbeat=NOW - 5 * MIN), q)
        self.assertEqual(d.reasons, [ACTIVE])
        d = decide.chat_probe(decide.Snapshot(NOW, None, NOW - 5 * MIN, [task()]), q)
        self.assertEqual(d.reasons, [ACTIVE])

    def test_a_probe_with_a_fresh_reading_lets_the_gates_decide(self):
        """Q011: a reading under the interval old doesn't probe, so the user-active gate speaks."""
        self.skips(snap(reading(age=10 * MIN), heartbeat=NOW - 5 * MIN), "you used Claude Code 5 min ago")


class OtherPlayers(Base):
    def test_who_is_another_player(self):
        """G013: only a task whose player is gemini or agy_claude is another player's."""
        flags = {p: decide.is_other_player(task(player=p)) for p in ("claude", "gemini", "agy_claude", "skip", "")}
        self.assertEqual(flags, {"claude": False, "gemini": True, "agy_claude": True, "skip": False, "": False})

    def test_a_job_of_another_player_leaves_claudes_gates(self):
        """G013: no window, no spend zone; PAUSE and the lock stop it; its own words come first."""
        gem, c = task("G", player="gemini"), cfg()
        d = decide.decide_with_players(bare([task("C"), gem]), c)
        self.assertEqual((d.action, d.task.title, d.reasons), ("run", "G", ["gemini job (no Claude window needed)",
                                                                             "execute: G"]))
        d = decide.decide_with_players(snap(reading(left=2 * 3600), [task("C"), task("A", player="agy_claude")]), c)
        self.assertEqual(d.reasons[0], "agy_claude job (no Claude window needed)")
        why = task("G", player="gemini", player_why="Gemini: you chose it for steps")
        self.assertEqual(decide.decide_with_players(bare([why]), c).reasons[0], "Gemini: you chose it for steps")
        self.assertEqual(decide.decide_with_players(bare([gem], paused=True), c).reasons, ["the PAUSE file exists"])
        self.assertEqual(decide.decide_with_players(bare([gem], locked=True), c).reasons,
                         ["another idle run is in progress"])

    def test_a_claude_task_ahead_runs_first_when_it_may(self):
        """G013: the queue's order holds between players; a Claude task that may not run lets the job through."""
        c, gem = cfg(), task("G", player="gemini")
        self.assertEqual(decide.decide_with_players(snap(reading(), [task("C"), gem]), c).task.title, "C")
        self.assertEqual(decide.decide_with_players(snap(reading(), [gem, task("C")]), c).task.title, "G")
        self.assertEqual(decide.decide_with_players(snap(reading(left=2 * 3600), [task("C"), gem]), c).task.title, "G")

    def test_a_chat_probe_comes_before_a_job_of_another_player(self):
        """G013: while the user chats and the reading is due, the probe goes first (the job waits a pass)."""
        gem = task("G", player="gemini")
        d = decide.decide_with_players(snap(reading(age=29 * MIN), [gem], heartbeat=NOW - 5 * MIN), cfg())
        self.assertEqual(d.action, "probe")
        d = decide.decide_with_players(snap(reading(age=29 * MIN), [gem], heartbeat=NOW - 5 * MIN, probed=True), cfg())
        self.assertEqual(d.action, "run")

    def test_only_claude_tasks_take_the_plain_route(self):
        """G013: with no other player's job the answer is decide_all's, and equal-looking tasks keep their places."""
        c = cfg()
        s = snap(reading(), [task("C")])
        self.assertEqual(decide.decide_with_players(s, c), decide.decide_all(s, c))
        twin = [task("C", player="gemini"), task("C", player="gemini")]
        self.assertIs(decide.decide_with_players(bare(twin), c).task, twin[0])


class Saved(unittest.TestCase):
    def full(self):
        t = task(target="demo", app="demo", work="w1", phase="execute_step")
        return decide.Decision("run", ["a", "b"], t, ["spend zone"], True)

    def test_a_decision_round_trips_through_json(self):
        """Q012: last_decision.json keeps v1's keys plus the task's target, app, work and phase."""
        d = self.full()
        out = decide.to_dict(d)
        self.assertEqual(sorted(out), ["action", "bypassed", "reasons", "starts_window", "task"])
        self.assertEqual(out["task"], {"kind": "execute", "title": "Step", "cost": 5.0, "target": "demo", "app": "demo",
                                       "work": "w1", "phase": "execute_step"})
        back = decide.from_dict(json.loads(json.dumps(out)))
        self.assertEqual((back.action, back.reasons, back.bypassed, back.starts_window),
                         ("run", ["a", "b"], ["spend zone"], True))
        self.assertEqual((back.task.kind, back.task.title, back.task.cost, back.task.target, back.task.app,
                          back.task.work, back.task.phase), ("execute", "Step", 5.0, "demo", "demo", "w1", "execute_step"))

    def test_a_skip_without_a_task_round_trips(self):
        """Q028: a decision with no task and nothing bypassed."""
        back = decide.from_dict(decide.to_dict(decide.Decision("skip", ["nothing to do"])))
        self.assertEqual((back.action, back.reasons, back.task, back.bypassed, back.starts_window),
                         ("skip", ["nothing to do"], None, [], False))
        probe = decide.from_dict(decide.to_dict(decide.Decision("probe", ["x"], starts_window=True)))
        self.assertTrue(probe.starts_window)

    def test_the_saved_lists_are_copies(self):
        """Q012: changing the dict that to_dict gave doesn't change the decision."""
        d = self.full()
        decide.to_dict(d)["reasons"].append("x")
        self.assertEqual(d.reasons, ["a", "b"])

    def test_anything_it_cannot_read_is_no_decision(self):
        """Q012: a broken last_decision.json reads as none: other shapes, an unknown action, bad reasons, bad costs."""
        good = decide.to_dict(self.full())
        self.assertIsNotNone(decide.from_dict(good))
        for bad in (None, "x", [], 5, True, {}, {"reasons": "no action"}, {"action": "skip"},
                    {"action": "stop", "reasons": []}, {"action": "skip", "reasons": "text"},
                    {"action": "skip", "reasons": [1]}, {"action": "skip", "reasons": [], "bypassed": "x"},
                    {"action": "skip", "reasons": [], "bypassed": [None]},
                    {"action": "skip", "reasons": [], "starts_window": "yes"},
                    {"action": "run", "reasons": [], "task": 5}, {"action": "run", "reasons": [], "task": []}):
            self.assertIsNone(decide.from_dict(bad), bad)
        for patch in ({"cost": float("nan")}, {"cost": float("inf")}, {"cost": True}, {"cost": "5"}, {"cost": None},
                      {"kind": 1}, {"title": None}, {"target": 5}, {"app": 5}, {"work": []}, {"phase": 1}):
            changed = copy.deepcopy(good)
            changed["task"].update(patch)
            self.assertIsNone(decide.from_dict(changed), patch)
        gone = copy.deepcopy(good)
        del gone["task"]["kind"]
        self.assertIsNone(decide.from_dict(gone))

    def test_a_file_with_nan_costs_is_refused_by_json_too(self):
        """Q012: Python's json reads NaN and Infinity, so the check is on the value."""
        text = json.dumps(decide.to_dict(self.full())).replace('"cost": 5.0', '"cost": NaN')
        self.assertIsNone(decide.from_dict(json.loads(text)))

    def test_a_task_v1_saved_as_its_title_reads_as_no_task(self):
        """Q012: v1's file had the task's title only, and no starts_window: the decision still reads."""
        old = {"action": "run", "reasons": ["a"], "bypassed": [], "at": NOW, "task": "Step"}
        back = decide.from_dict(old)
        self.assertEqual((back.action, back.reasons, back.task), ("run", ["a"], None))

    def test_a_missing_optional_field_takes_its_default(self):
        """Q012: only the action and the reasons are required; the task's target, app, work and phase are optional."""
        back = decide.from_dict({"action": "run", "reasons": [], "task": {"kind": "propose", "title": "t", "cost": 4}})
        self.assertEqual((back.task.cost, back.task.target, back.task.app, back.task.work, back.task.phase, back.bypassed),
                         (4.0, "", None, None, None, []))


class Words(unittest.TestCase):
    def test_minutes_is_v1s(self):
        """Q015: common.minutes, word for word."""
        self.assertEqual([decide.minutes(s) for s in (0, 29, 31, 600, 3599, 3600, 7500, 2 * 3600)],
                         ["0 min", "0 min", "1 min", "10 min", "1 h 0 min", "1 h 0 min",
                          "2 h 5 min", "2 h 0 min"])

    def test_the_window_and_the_task_defaults(self):
        """Q012: the task's defaults are what a flow's plain task means."""
        self.assertEqual(decide.WINDOW, 5 * 3600)
        t = decide.Task("reply", "r", 1.0)
        self.assertEqual((t.band, t.target, t.app, t.work, t.phase, t.step, t.privacy, t.keep_going, t.last_at,
                          t.player, t.player_why, t.data), (0, "", None, None, None, 0, "normal", False, 0.0, "claude", "", {}))
        self.assertIsNot(decide.Task("a", "b", 1.0).data, decide.Task("a", "b", 1.0).data)


if __name__ == "__main__":
    unittest.main()
