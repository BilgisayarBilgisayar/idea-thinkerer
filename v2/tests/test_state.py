"""Runtime state: store\\state.py (G2 brief, step 11). v1's test_lab cases for checks, keep_going and
own windows, rebuilt on the new functions."""
import support  # noqa: F401

import json
import os
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path

from thinkerer.context import Context
from thinkerer.store import files, state

NOW = support.NOW


def make_ctx(base: Path, clock=None) -> Context:
    data = base / "data"
    (data / "state").mkdir(parents=True, exist_ok=True)
    return Context(data=data, code=base / "code" / "v2", config={}, settings={}, projects={},
                   clock=clock or support.fixed_clock())


def jread(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


class Base(unittest.TestCase):
    def setUp(self) -> None:
        cm = support.temp_root()
        self.base = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.ctx = make_ctx(self.base)
        self.st = self.ctx.state


def dead_pid() -> int:
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


class ChecksTests(Base):
    def test_checks_are_recorded_and_only_the_15_minute_ones_count_as_scheduled(self):
        """Q056, Q057: v1's test, with the message pass added to those that don't hold the task."""
        path = self.st / "checks.json"
        state.record_check(self.ctx, None, 1000.0)
        state.record_check(self.ctx, "ui", 1300.0)
        self.assertEqual(jread(path), {"last": 1300.0, "last_by": "ui", "scheduled": 1000.0})
        state.record_check(self.ctx, "wake", 1400.0)
        self.assertEqual(jread(path)["last_by"], "wake")
        state.record_check(self.ctx, "message", 1500.0)
        self.assertEqual(jread(path)["last_by"], "message")
        state.record_check(self.ctx, None, 1900.0)
        self.assertEqual(jread(path), {"last": 1900.0, "last_by": "scheduled", "scheduled": 1900.0})
        state.record_end(self.ctx, None, 2500.0)
        self.assertEqual(jread(path)["busy_until"], 2500.0)
        state.record_end(self.ctx, "chain", 2600.0)
        for by in ("ui", "wake", "message", "manual"):
            state.record_end(self.ctx, by, 2700.0)
        self.assertEqual(jread(path)["busy_until"], 2600.0)
        self.assertEqual(state.checks(self.ctx)["busy_until"], 2600.0)

    def test_a_broken_checks_file_starts_again(self):
        """Q056: a file that isn't a dict is replaced, never an error."""
        (self.st / "checks.json").write_text("[1]", encoding="utf-8")
        state.record_check(self.ctx, "ui", 5.0)
        self.assertEqual(jread(self.st / "checks.json"), {"last": 5.0, "last_by": "ui"})
        self.assertEqual(state.checks(make_ctx(self.base / "x")), {})

    def test_two_lanes_writing_checks_keep_both_fields(self):
        """Q056, Q057: record_check and record_end from two threads lose nothing."""
        self.ctx.clock = time.time  # a real clock: locks read file times (G2 check S13)
        def a():
            for i in range(30):
                state.record_check(self.ctx, "ui", float(i))

        def b():
            for i in range(30):
                state.record_end(self.ctx, None, 100.0 + i)
        t1, t2 = threading.Thread(target=a), threading.Thread(target=b)
        t1.start(); t2.start(); t1.join(); t2.join()
        data = jread(self.st / "checks.json")
        self.assertEqual((data["last"], data["busy_until"]), (29.0, 129.0))


class KeepGoingTests(Base):
    def test_keep_going_file_drops_finished_and_unapproved_items(self):
        """Q059: v1's test."""
        path = self.st / "keep_going.json"
        path.write_text('{"a": {}, "b": {}, "c": {}}', encoding="utf-8")
        self.assertEqual(state.keep_going(self.ctx, {"a", "b"}, {"b"}), {"a"})
        self.assertEqual(jread(path), {"a": {}})

    def test_an_unchanged_file_is_not_rewritten(self):
        """Q059: the file's mtime stays when nothing is dropped (real clock, as the file's own)."""
        path = self.st / "keep_going.json"
        path.write_text('{"a": {"since": 1}}', encoding="utf-8")
        os.utime(path, (1_000_000, 1_000_000))
        self.assertEqual(state.keep_going(self.ctx, {"a"}, set()), {"a"})
        self.assertEqual(path.stat().st_mtime, 1_000_000)

    def test_missing_or_broken_file_gives_nothing(self):
        """Q059: no file, or one that isn't a dict, keeps nothing and writes nothing."""
        self.assertEqual(state.keep_going(self.ctx, {"a"}, set()), set())
        path = self.st / "keep_going.json"
        path.write_text("[1]", encoding="utf-8")
        self.assertEqual(state.keep_going(self.ctx, {"a"}, set()), set())
        self.assertEqual(path.read_text(encoding="utf-8"), "[1]")

    def test_want_keep_going_adds_and_removes(self):
        """Q059: pressing the button adds the item with its time; pressing again keeps the first time."""
        state.want_keep_going(self.ctx, "a", True, 10.0)
        state.want_keep_going(self.ctx, "a", True, 20.0)
        state.want_keep_going(self.ctx, "b", True, 30.0)
        self.assertEqual(jread(self.st / "keep_going.json"), {"a": {"since": 10.0}, "b": {"since": 30.0}})
        state.want_keep_going(self.ctx, "a", False, 40.0)
        state.want_keep_going(self.ctx, "zz", False, 40.0)
        self.assertEqual(jread(self.st / "keep_going.json"), {"b": {"since": 30.0}})


class SettingsTests(Base):
    def test_start_windows_is_off_by_default(self):
        """Q061: off without the setting, on with it, off for a broken file."""
        path = self.st / "settings.json"
        self.assertFalse(state.may_start_windows(state.settings(self.ctx)))
        path.write_text('{"start_windows": true}', encoding="utf-8")
        self.assertTrue(state.may_start_windows(state.settings(self.ctx)))
        self.assertTrue(state.may_start_windows(state.settings(path)))
        path.write_text('{"start_windows": false}', encoding="utf-8")
        self.assertFalse(state.may_start_windows(state.settings(path)))
        path.write_text("{broken", encoding="utf-8")
        self.assertFalse(state.may_start_windows(state.settings(path)))
        path.write_text("[true]", encoding="utf-8")
        self.assertEqual(state.settings(path), {})
        self.assertFalse(state.may_start_windows({}))

    def test_update_settings_keeps_a_broken_file_aside(self):
        """No pinned line (review of step 11): a broken settings.json is renamed, never overwritten."""
        path = self.ctx.state / "settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"{not json")
        state.update_settings(self.ctx, {"a": 1})
        kept = list(path.parent.glob("settings.json.broken-*"))
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].read_bytes(), b"{not json")

    def test_update_settings_merges_removes_and_refreshes(self):
        """No pinned line (step 11): keys merge, None removes one, and ctx.settings follows."""
        state.update_settings(self.ctx, {"start_windows": True, "own_window_cap": 40})
        out = state.update_settings(self.ctx, {"own_window_cap": None, "right_now": {"a": 1}})
        self.assertEqual(out, {"start_windows": True, "right_now": {"a": 1}})
        self.assertEqual(jread(self.st / "settings.json"), out)
        self.assertEqual(self.ctx.settings, out)

    def test_update_settings_from_two_threads_keeps_both_keys(self):
        """No pinned line (step 11): two writers at once lose no key."""
        self.ctx.clock = time.time  # a real clock: locks read file times (G2 check S13)
        def put(key):
            for i in range(25):
                state.update_settings(self.ctx, {key: i})
        ts = [threading.Thread(target=put, args=(k,)) for k in ("a", "b")]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(jread(self.st / "settings.json"), {"a": 24, "b": 24})

    def test_context_load_reads_settings_through_state(self):
        """No pinned line (step 11): Context.load calls store.state.settings; the old private reader is gone."""
        from thinkerer import context
        self.assertFalse(hasattr(context, "_read_json_dict"))
        (self.st / "settings.json").write_text('{"start_windows": true}', encoding="utf-8")
        ctx = Context.load(str(self.ctx.data), env={}, code=support.CODE)
        self.assertEqual(ctx.settings, {"start_windows": True})


class PassLockTests(Base):
    def lock_file(self, **record):
        (self.st / "lock.json").write_text(json.dumps(record), encoding="utf-8")

    def test_a_dead_pids_lock_is_taken_over(self):
        """No pinned line (step 11): a lock whose process is gone is taken over (v1's rule)."""
        self.lock_file(pid=dead_pid(), started=NOW)
        self.assertIsNone(state.lock_holder(self.ctx))
        with state.pass_lock(self.ctx):
            self.assertEqual(jread(self.st / "lock.json")["pid"], os.getpid())

    def test_a_three_hour_old_lock_is_taken_over(self):
        """No pinned line (step 11): older than 3 hours is stale even with a live pid; exactly 3 hours is not."""
        self.lock_file(pid=os.getpid(), started=NOW - state.PASS_STALE)
        self.assertEqual(state.lock_holder(self.ctx)["pid"], os.getpid())
        self.lock_file(pid=os.getpid(), started=NOW - state.PASS_STALE - 1)
        self.assertIsNone(state.lock_holder(self.ctx))
        with state.pass_lock(self.ctx):
            pass
        self.assertFalse((self.st / "lock.json").exists())

    def test_a_live_lock_stops_a_second_pass_at_once(self):
        """No pinned line (step 11): the second pass_lock raises Locked without waiting."""
        with state.pass_lock(self.ctx):
            self.assertEqual(state.lock_holder(self.ctx)["pid"], os.getpid())
            began = time.monotonic()
            with self.assertRaises(files.Locked):
                with state.pass_lock(self.ctx):
                    self.fail("got the lock twice")
            self.assertLess(time.monotonic() - began, 2.0)

    def test_note_task_keeps_the_token_so_release_removes_the_file(self):
        """No pinned line (step 11): the task joins the lock; pid, started and token stay."""
        with state.pass_lock(self.ctx):
            before = jread(self.st / "lock.json")
            state.note_task(self.ctx, "Propose X", app="demo", work="w1")
            after = jread(self.st / "lock.json")
            for k in ("pid", "started", "token"):
                self.assertEqual(after[k], before[k])
            self.assertEqual((after["task"], after["task_started"], after["app"], after["work"]),
                             ("Propose X", NOW, "demo", "w1"))
            state.note_task(self.ctx, "Next")
            again = jread(self.st / "lock.json")
            self.assertEqual((again["task"], "app" in again, "work" in again), ("Next", False, False))
        self.assertFalse((self.st / "lock.json").exists())
        self.assertIsNone(state.lock_holder(self.ctx))

    def test_note_task_leaves_another_processs_lock_alone(self):
        """No pinned line (step 11): only this process's lock is rewritten; no lock means nothing is made."""
        state.note_task(self.ctx, "T")
        self.assertFalse((self.st / "lock.json").exists())
        self.lock_file(pid=os.getpid() + 1, started=NOW, token="t")
        state.note_task(self.ctx, "T")
        self.assertEqual(jread(self.st / "lock.json"), {"pid": os.getpid() + 1, "started": NOW, "token": "t"})

    def test_holder_needs_real_numbers(self):
        """No pinned line (step 11): bool or text pid/started, or a non-dict file, is no holder."""
        for rec in ({"pid": True, "started": NOW}, {"pid": os.getpid(), "started": True},
                    {"pid": str(os.getpid()), "started": NOW}, {"pid": os.getpid()}):
            self.lock_file(**rec)
            self.assertIsNone(state.lock_holder(self.ctx))
        (self.st / "lock.json").write_text("[1]", encoding="utf-8")
        self.assertIsNone(state.lock_holder(self.ctx))


class RunNowTests(Base):
    def test_null_until_is_pinned_once(self):
        """No pinned line (step 11): a null until takes the first window's reset and is never changed after."""
        path = self.st / "run_now.json"
        state.pin_run_now(self.ctx, 500.0)                    # no file: nothing is made
        self.assertFalse(path.exists())
        self.assertIsNone(state.run_now(self.ctx))
        state.set_run_now(self.ctx, None, 100.0)
        self.assertEqual(state.run_now(self.ctx), {"until": None, "at": 100.0})
        state.pin_run_now(self.ctx, 500.0)
        state.pin_run_now(self.ctx, 900.0)
        self.assertEqual(jread(path), {"until": 500.0, "at": 100.0})
        state.set_run_now(self.ctx, 700.0, 200.0)
        state.pin_run_now(self.ctx, 900.0)
        self.assertEqual(jread(path), {"until": 700.0, "at": 200.0})

    def test_clear_deletes_the_file(self):
        """No pinned line (step 11): clear_run_now deletes it, and is fine when it is already gone."""
        state.set_run_now(self.ctx, 1.0, 0.0)
        state.clear_run_now(self.ctx)
        self.assertFalse((self.st / "run_now.json").exists())
        state.clear_run_now(self.ctx)

    def test_a_broken_file_is_no_run_now(self):
        """No pinned line (step 11): text that isn't a dict reads as None."""
        (self.st / "run_now.json").write_text("nope", encoding="utf-8")
        self.assertIsNone(state.run_now(self.ctx))
        state.pin_run_now(self.ctx, 5.0)


class HoldTests(Base):
    def test_hold_patterns_match_as_v1(self):
        """No pinned line (step 11): v1's patterns (execute:*, *:watch*, suggest:), first match wins."""
        hold = {"execute:*": "testing", "*:watch*": "later", "suggest:": "paused", "execute:a": "never"}
        self.assertEqual(state.hold_reason(hold, "execute", ["a"]), "testing")
        self.assertEqual(state.hold_reason(hold, "propose", ["watch-this"]), "later")
        self.assertEqual(state.hold_reason(hold, "suggest", []), "paused")
        self.assertIsNone(state.hold_reason(hold, "suggest", ["x"]))
        self.assertIsNone(state.hold_reason(hold, "propose", ["a"]))
        self.assertIsNone(state.hold_reason({}, "execute", ["a"]))
        self.assertEqual(state.hold_reason({"EXECUTE:*": "x"}, "execute", ["a"]), None)   # case matters

    def test_holds_reads_the_file(self):
        """No pinned line (step 11): holds() is the file as a dict; {} when missing or broken; reasons become text."""
        self.assertEqual(state.holds(self.ctx), {})
        (self.st / "hold.json").write_text('{"execute:*": "why", "x:y": 3}', encoding="utf-8")
        self.assertEqual(state.holds(self.ctx), {"execute:*": "why", "x:y": "3"})
        (self.st / "hold.json").write_text("[]", encoding="utf-8")
        self.assertEqual(state.holds(self.ctx), {})


class MetaTests(Base):
    def test_own_window_bookkeeping(self):
        """Q061: v1's test: a month-old reset is dropped, the new one kept; keeps at most 50."""
        meta = self.st / "meta.json"
        meta.write_text(json.dumps({"own_windows": [NOW - 30 * 24 * 3600], "other": 1}), encoding="utf-8")
        state.remember_own_window(self.ctx, NOW + 4 * 3600, NOW)
        self.assertEqual(jread(meta), {"own_windows": [NOW + 4 * 3600], "other": 1})
        state.remember_own_window(self.ctx, NOW - 5, NOW)               # already over: not noted
        self.assertEqual(state.meta(self.ctx)["own_windows"], [NOW + 4 * 3600])
        for i in range(60):
            state.remember_own_window(self.ctx, NOW + 100 + i, NOW)
        owns = state.meta(self.ctx)["own_windows"]
        self.assertEqual((len(owns), owns[-1]), (50, NOW + 159))

    def test_alerts_are_stamped_and_the_last_50_kept(self):
        """No pinned line (step 11): each alert starts with the local date and time; older than 50 fall away."""
        state.add_alert(self.ctx, "X: broke", NOW)
        stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(NOW))
        self.assertEqual(state.alerts(self.ctx), [f"{stamp}: X: broke"])
        for i in range(60):
            state.add_alert(self.ctx, f"a{i}", NOW)
        got = state.alerts(self.ctx)
        self.assertEqual((len(got), got[0], got[-1]), (50, f"{stamp}: a10", f"{stamp}: a59"))

    def test_alerts_from_two_threads_all_land(self):
        """No pinned line (step 11): two writers of meta.json lose nothing."""
        self.ctx.clock = time.time  # a real clock: locks read file times (G2 check S13)
        def put(tag):
            for i in range(10):
                state.add_alert(self.ctx, f"{tag}{i}", NOW)
        ts = [threading.Thread(target=put, args=(k,)) for k in "ab"]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(len(state.alerts(self.ctx)), 20)

    def test_meta_without_a_file_is_empty(self):
        """No pinned line (step 11): missing or broken meta.json reads as {} and alerts as []."""
        self.assertEqual((state.meta(self.ctx), state.alerts(self.ctx)), ({}, []))
        (self.st / "meta.json").write_text('{"alerts": [1, "x"]}', encoding="utf-8")
        self.assertEqual(state.alerts(self.ctx), ["x"])


class DecisionTests(Base):
    def test_the_last_decision_round_trips(self):
        """No pinned line (step 11): save_decision and last_decision; none before one is saved."""
        self.assertIsNone(state.last_decision(self.ctx))
        state.save_decision(self.ctx, {"action": "wait", "reasons": ["a"], "bypassed": [], "task": None})
        got = state.last_decision(self.ctx)
        self.assertEqual((got["action"], got["reasons"], got["at"]), ("wait", ["a"], NOW))
        state.save_decision(self.ctx, {"action": "go", "reasons": [], "at": 7.0})
        self.assertEqual(state.last_decision(self.ctx)["at"], 7.0)
        (self.st / "last_decision.json").write_text("[]", encoding="utf-8")
        self.assertIsNone(state.last_decision(self.ctx))


class G2Fixes(Base):
    """The G2 group check's findings on store\\state.py and files.lock (v2\\steps\\G2-check.md)."""

    def test_s9_note_task_does_not_overwrite_a_lock_taken_over_from_it(self):
        """S9, S034: the same pid but another token means the lock changed hands: the record is left alone."""
        with state.pass_lock(self.ctx):
            other = {"pid": os.getpid(), "started": NOW, "token": "someone-elses"}
            (self.st / "lock.json").write_text(json.dumps(other), encoding="utf-8")
            state.note_task(self.ctx, "Mine", app="a")
            self.assertEqual(jread(self.st / "lock.json"), other)

    def test_s9_a_started_that_is_not_finite_is_not_a_live_holder_and_not_forever_fresh(self):
        """S9, S034: Infinity or NaN as `started` is no holder, and the lock is taken over once its file is old."""
        for odd in (float("inf"), float("nan")):
            with self.subTest(repr(odd)):
                (self.st / "lock.json").write_text(json.dumps({"pid": os.getpid(), "started": odd}),
                                                   encoding="utf-8")
                self.assertIsNone(state.lock_holder(self.ctx))
                old = time.time() - 4 * 3600
                os.utime(self.st / "lock.json", (old, old))
                with state.pass_lock(self.ctx):
                    self.assertEqual(jread(self.st / "lock.json")["pid"], os.getpid())

    def test_s10_one_string_is_not_a_collection_of_targets(self):
        """S10, Q053: hold_reason refuses a bare string instead of reading its letters as targets."""
        with self.assertRaises(TypeError):
            state.hold_reason({"execute:watch-companion": "wait"}, "execute", "watch-companion")   # type: ignore[arg-type]
        self.assertEqual(state.hold_reason({"execute:watch-companion": "wait"}, "execute", ["watch-companion"]),
                         "wait")


if __name__ == "__main__":
    unittest.main()
