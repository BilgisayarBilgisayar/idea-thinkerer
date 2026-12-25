"""The reply lane: engine\\lanes.py, and the engine's small changes for it (G4 brief, step 32). Temporary roots only;
the processes a test starts are waited for."""
import support  # noqa: F401

import argparse
import dataclasses
import json
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import api, lanes, quota, trigger, usage
from thinkerer.engine.decide import TASK_KINDS, Task
from thinkerer.engine.usage import Reading, Window
from thinkerer.store import files, runs, state

NOW = support.NOW
HOUR = 3600
WEEK = 7 * 24 * HOUR
DEMO = lanes.Owner(app="demo")
TASK = {"kind": "project_change", "target": "demo"}


def context(root):
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings={}, projects={},
                   clock=support.fixed_clock())


def reading(five=50.0, left=2 * HOUR, seven=10.0, week_left=WEEK / 2, age=0.0, status=""):
    return Reading(Window(five, NOW + left, status), None if seven is None else Window(seven, NOW + week_left), NOW - age)


def dead_pid():
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


class Base(unittest.TestCase):
    def setUp(self):
        folder = support.temp_root()
        self.root = folder.__enter__()
        self.addCleanup(folder.__exit__, None, None, None)
        self.ctx = context(self.root)

    def live_process(self):
        p = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE)
        self.addCleanup(p.wait, 30)
        self.addCleanup(p.stdin.close)
        return p.pid

    def raw(self, value):
        self.ctx.state.mkdir(parents=True, exist_ok=True)
        (self.ctx.state / "replies.json").write_text(value if isinstance(value, str) else json.dumps(value),
                                                     encoding="utf-8")


class State(Base):
    def test_an_owner_is_one_of_the_two(self):
        """E09: a conversation is an app's or an idea's, never both."""
        self.assertEqual((DEMO.key, DEMO.name, lanes.Owner(idea="idea-1").key), ("app:demo", "demo", "idea:idea-1"))
        for bad in ({}, {"app": "a", "idea": "b"}):
            with self.assertRaises(ValueError):
                lanes.Owner(**bad)

    def test_bad_entries_count_for_nothing_and_a_read_writes_nothing(self):
        """E65: a broken file or a bad entry never holds work, and only a write sets a broken file aside."""
        self.raw("{broken")
        self.assertEqual(lanes.entries(self.ctx), {})
        self.assertEqual((self.ctx.state / "replies.json").read_text(encoding="utf-8"), "{broken")
        lanes.mark(self.ctx, DEMO, 1, NOW)
        self.assertEqual(len(list(self.ctx.state.glob("replies.json.broken-*"))), 1)
        good = {"seq": 1, "at": NOW, "tasks": [TASK], "pid": None, "waits": None, "asks": None}
        self.raw({"app:ok": good, "app:seq": {**good, "seq": 0}, "app:bool": {**good, "seq": True},
                  "app:at": {**good, "at": float("nan")}, "app:pid": {**good, "pid": "7"}, "other": good,
                  "app:tasks": {**good, "tasks": [1, {"kind": "x"}, TASK]}})
        got = lanes.entries(self.ctx)
        self.assertEqual(sorted(got), ["app:ok", "app:tasks"])
        self.assertEqual(got["app:tasks"]["tasks"], [TASK])

    def test_a_new_message_keeps_the_tasks_of_the_one_it_replaces(self):
        """E65: one reply may answer both messages, so the guard holds what both queued, each once."""
        lanes.mark(self.ctx, DEMO, 1, NOW, task=TASK)
        lanes.mark(self.ctx, DEMO, 2, NOW, task={"kind": "requests", "target": "demo"})
        lanes.mark(self.ctx, DEMO, 3, NOW, task=TASK)
        entry = lanes.entries(self.ctx)["app:demo"]
        self.assertEqual((entry["seq"], entry["tasks"]), (3, [TASK, {"kind": "requests", "target": "demo"}]))

    def test_who_may_take_a_message(self):
        """E65: not one that asks, not one a live process has; a dead one's and a waiting one may be taken."""
        self.assertIsNone(lanes.take(self.ctx, DEMO, os.getpid(), NOW))
        lanes.mark(self.ctx, DEMO, 1, NOW)
        other = self.live_process()
        self.assertEqual(lanes.take(self.ctx, DEMO, other, NOW), 1)
        self.assertIsNone(lanes.take(self.ctx, DEMO, os.getpid(), NOW))
        self.assertEqual(lanes.take(self.ctx, DEMO, other, NOW), 1)
        self.assertEqual(lanes.take(self.ctx, DEMO, os.getpid(), NOW + lanes.PENDING_STALE), 1)     # past its cap
        lanes.release(self.ctx, DEMO, 1, asks="which?", now=NOW)
        self.assertIsNone(lanes.take(self.ctx, DEMO, os.getpid(), NOW))
        lanes.mark(self.ctx, DEMO, 2, NOW)
        lanes.take(self.ctx, DEMO, dead_pid(), NOW)
        self.assertEqual(lanes.take(self.ctx, DEMO, os.getpid(), NOW), 2)

    def test_unmark_release_and_put_back(self):
        """E65: each changes the entry only while it still names that message."""
        lanes.mark(self.ctx, DEMO, 2, NOW, task=TASK)
        lanes.unmark(self.ctx, DEMO, 1)
        self.assertIn("app:demo", lanes.entries(self.ctx))
        before = lanes.entries(self.ctx)["app:demo"]
        lanes.mark(self.ctx, DEMO, 3, NOW)
        lanes.put_back(self.ctx, DEMO, 3, before)
        self.assertEqual(lanes.entries(self.ctx)["app:demo"], before)
        lanes.unmark(self.ctx, DEMO, 2)
        self.assertEqual(lanes.entries(self.ctx), {})

    def test_a_reply_that_never_started_waits(self):
        """E11: a message no process took over holds nothing back, stays, and a later pass starts it."""
        for at in (NOW - lanes.GUARD_GRACE, NOW + 5):
            with self.subTest(at - NOW):
                lanes.mark(self.ctx, DEMO, 1, at, task=TASK)
                self.assertEqual(lanes.busy(self.ctx, NOW), {})
                lanes.mark(self.ctx, lanes.Owner(app="other"), 1, NOW)          # another write keeps it
                lanes.unmark(self.ctx, lanes.Owner(app="other"), 1)
                self.assertIn("app:demo", lanes.entries(self.ctx))
                self.assertEqual(lanes.next_waiting(self.ctx, NOW), DEMO)
                self.assertEqual(lanes.take(self.ctx, DEMO, os.getpid(), NOW), 1)
                self.assertEqual(lanes.busy(self.ctx, NOW), {"app:demo": "answering"})

    def test_entries_that_are_gone_go_at_the_next_write(self):
        """E65: a message whose reply process died is dropped."""
        lanes.mark(self.ctx, lanes.Owner(app="lost"), 1, NOW)
        lanes.take(self.ctx, lanes.Owner(app="lost"), dead_pid(), NOW)
        lanes.mark(self.ctx, DEMO, 1, NOW)
        self.assertEqual(sorted(lanes.entries(self.ctx)), ["app:demo"])

    def test_a_live_reply_run_counts_as_answering(self):
        """E65: current_reply.json with a live process keeps its owner's queued work, and a dead one doesn't."""
        idea = lanes.Owner(idea="idea-1")
        lanes.mark(self.ctx, idea, 1, NOW - HOUR, task={"kind": "execute", "target": "lamp"})
        self.ctx.state.mkdir(parents=True, exist_ok=True)
        runs.write_current(self.ctx, "reply", {"pid": os.getpid(), "target": "idea-1", "idea": "idea-1", "app": None})
        self.assertEqual(lanes.busy(self.ctx, NOW), {"idea:idea-1": "answering"})
        kept, _ = lanes.leave_for_next(self.ctx, [Task("execute", "build", 5, target="lamp")], NOW)
        self.assertEqual(kept, [])
        runs.write_current(self.ctx, "reply", {"pid": dead_pid(), "target": "idea-1", "idea": "idea-1", "app": None})
        self.assertEqual(lanes.busy(self.ctx, NOW), {})

    def test_nothing_waiting_is_started_while_a_reply_is_under_way(self):
        """E11: the oldest waiting reply, and none while one is being written."""
        for name, at in (("new", NOW), ("old", NOW - HOUR)):
            lanes.mark(self.ctx, lanes.Owner(app=name), 1, at)
            lanes.release(self.ctx, lanes.Owner(app=name), 1, waits="pace", now=at)
        self.assertEqual(lanes.next_waiting(self.ctx, NOW), lanes.Owner(app="old"))
        lanes.mark(self.ctx, DEMO, 1, NOW)
        self.assertIsNone(lanes.next_waiting(self.ctx, NOW))


class Gates(unittest.TestCase):
    def setUp(self):
        self.cfg = config.load(None, support.CODE)

    def gate(self, at, records=(), **kw):
        return lanes.gate(NOW, at, records, self.cfg, **kw)

    def test_no_reading_at_all(self):
        """E11: without a reading there is no window: only the user's activity or the switch looks."""
        self.assertEqual(self.gate(None).hold.gate, "no_window")
        self.assertTrue(self.gate(None, heartbeat=NOW - 4 * HOUR).probe)
        self.assertEqual(self.gate(None, heartbeat=NOW - 6 * HOUR).hold.gate, "no_window")
        self.assertTrue(self.gate(None, may_start_window=True).starts_window)
        self.assertEqual(self.gate(None, may_start_window=True, probed=True).hold.gate, "no_window")

    def test_a_window_is_not_opened_past_the_pace_line(self):
        """E66: with no allowance left, no window is opened for a reply that can't run."""
        ended = reading(left=-600, seven=60)
        self.assertTrue(self.gate(ended, may_start_window=True).starts_window)
        self.cfg["replies"]["past_pace"] = 0
        self.assertEqual(self.gate(ended, may_start_window=True).hold.gate, "pace")

    def test_no_allowance_means_none_even_for_a_free_reply(self):
        """E66: past_pace = 0 holds at the line, whatever a reply costs."""
        self.cfg["replies"]["past_pace"] = 0
        self.cfg["costs"]["reply"] = 0
        self.assertEqual(self.gate(reading(seven=60)).hold.gate, "pace")

    def test_the_allowance_needs_room_for_one_more(self):
        """E66: the reply goes while what was used and one more reply fit in the budget, exactly included."""
        self.cfg["replies"]["past_pace"] = 1
        self.cfg["replies"]["window_per_week_percent"] = 4
        record = {"lane": "reply", "past_pace": True, "started": NOW - HOUR, "stop": "finished"}
        self.assertTrue(self.gate(reading(seven=60), [record]).past_pace)
        self.assertEqual(self.gate(reading(seven=60), [record, record]).hold.gate, "pace")

    def test_bad_numbers_count_as_one_reply(self):
        """E66: a reading that is out of range, a bool or text is costs.reply."""
        base = {"lane": "reply", "past_pace": True, "started": NOW, "stop": "finished"}
        records = [{**base, "usage_before": True, "usage_after": 90}, {**base, "usage_before": "1", "usage_after": 9},
                   {**base, "usage_before": 1, "usage_after": 10 ** 400}, {**base, "started": "x"}]
        self.assertEqual(lanes.allowance(records, self.cfg, NOW + HOUR), (6.0, 7.5))

    def test_every_note_has_its_sentence(self):
        """E11: the gates without a time in their test, and the two of the run."""
        def at(t):
            same = time.localtime(t)[:3] == time.localtime(NOW)[:3]
            return time.strftime("%H:%M" if same else "%a %H:%M", time.localtime(t))

        reset = NOW + 600
        after = f"I'll answer after {at(reset)}, when a new 5-hour window starts: "
        records = [{"lane": "reply", "started": NOW + 2 * HOUR - 5 * HOUR + i, "stop": "finished"} for i in range(10)]
        for hold, text in (
                (self.gate(reading(left=600)).hold, after + "this one is about to end."),
                (self.gate(reading(), records).hold, f"I'll answer after {at(NOW + 2 * HOUR)}, when a new 5-hour window "
                                                     "starts: 10 replies ran in this one already."),
                (self.gate(reading(10, status="rejected")).hold,
                 f"I'll answer after {at(NOW + 2 * HOUR)}, when a new 5-hour window starts: the 5-hour limit is reached."),
                (self.gate(reading(seven=None)).hold, "I'll answer in the next idle session: this week's use isn't known."),
                (self.gate(reading(), gemini_why="its 5-hour usage is 90%").hold,
                 "I'll answer when Gemini's limits allow it: its 5-hour usage is 90%."),
                (lanes.Hold("offline", ""), "I'll answer when the internet is back: there is no connection."),
                (lanes.Hold("busy", ""), "I'll answer in the next idle session: another reply is still being written.")):
            self.assertEqual(lanes.note(hold, NOW), text)

    def test_the_next_session_at_its_edges(self):
        """E11: the spend zone's start counts as inside it; too close to the reset is the next window."""
        def hm(t):
            return time.strftime("%H:%M", time.localtime(t))

        self.assertEqual(api.chance(self.cfg, reading(left=HOUR), NOW), f"in this idle session, before {hm(NOW + 48 * 60)}")
        for left in (12 * 60, -60):
            self.assertEqual(api.chance(self.cfg, reading(left=left), NOW),
                             "in the last hour of your next 5-hour window", left)
        self.assertEqual(api.chance(self.cfg, reading(left=-60), NOW, run_now=True),
                         "in the last hour of your next 5-hour window")


class Engine(Base):
    def test_starting_a_reply(self):
        """E09: one detached pass for the reply lane; a target that isn't one line is refused."""
        got = []
        api.start_reply(self.ctx, "demo", spawn=got.append)
        self.assertEqual(got[0][1:], ["-m", "thinkerer", "pass", "--data", str(self.root), "--soon", "message", "--only",
                                      "reply", "--target", "demo"])
        for bad in ("", "a\nb", "x" * 401):
            with self.assertRaises(ValueError):
                api.start_reply(self.ctx, bad, spawn=got.append)
        self.assertEqual(len(got), 1)

    def test_the_kinds_of_tasks_live_in_one_place(self):
        """E65: __main__ and the guard name the same 14 kinds."""
        from thinkerer import __main__ as cli
        self.assertIs(cli.TASK_KINDS, TASK_KINDS)

    def test_one_lane_of_lost_runs(self):
        """E65: a reply recovers the reply lane only."""
        self.ctx.state.mkdir(parents=True, exist_ok=True)
        for lane in runs.LANES:
            runs.write_current(self.ctx, lane, {"pid": dead_pid(), "kind": "reply" if lane == "reply" else "audit"})
        self.assertEqual([r.lane for r in trigger.recover_lost_runs(self.ctx, NOW, lanes=("reply",))], ["reply"])
        self.assertTrue(runs.current_path(self.ctx, "main").exists())

    def test_a_pass_leaves_a_reply_that_is_being_settled(self):
        """E65: between a reply run's end and its settle the process is dead but the reply holds its lane."""
        self.ctx.state.mkdir(parents=True, exist_ok=True)
        runs.write_current(self.ctx, "reply", {"pid": dead_pid(), "kind": "reply"})
        args = argparse.Namespace(dry_run=False, force=False, only=None, target=None)
        p = trigger.Pass(self.ctx, args, trigger.Hooks(), trigger.World(), False, cfg=self.ctx.config)
        with lanes.lane(self.ctx, wait=0.0):
            trigger.begin(p, NOW)
        self.assertTrue(runs.current_path(self.ctx, "reply").exists())
        trigger.begin(p, NOW)
        self.assertFalse(runs.current_path(self.ctx, "reply").exists())
        self.assertEqual(p.problems, [])

    def test_a_reply_that_cannot_start_never_ends_the_pass(self):
        """E11: the pass starts the waiting reply, and an error from that is only logged; a paused pass starts none."""
        lanes.mark(self.ctx, DEMO, 1, NOW)
        lanes.release(self.ctx, DEMO, 1, waits="pace", now=NOW)
        tried = []

        def start(ctx, target):
            tried.append(target)
            raise OSError("no")

        world = trigger.World(online=lambda: True, last_activity=lambda ctx: None, gemini_read=lambda: None,
                              find_claude=lambda: None, heartbeat_problem=lambda ctx: None,
                              ubuntu_cached=lambda ctx: {}, start_reply=start)
        args = argparse.Namespace(dry_run=False, force=False, only=None, target=None)
        with self.assertLogs("thinkerer", "ERROR"):
            self.assertEqual(trigger.run(self.ctx, args, trigger.Hooks(), world), 0)
        self.assertEqual(tried, ["demo"])
        (self.root / "PAUSE").write_text("", encoding="utf-8")
        trigger.run(self.ctx, args, trigger.Hooks(), world)
        self.assertEqual(tried, ["demo"])

    def test_a_task_named_by_hand_is_left_too(self):
        """E65: --target doesn't get past the guard."""
        class Changes:
            name = "changes"

            def tasks(self, ctx, cfg, now):
                return [Task("project_change", "c", 5, band=3, target="demo", app="demo")]

        lanes.mark(self.ctx, DEMO, 1, NOW, task=TASK)
        args = argparse.Namespace(dry_run=True, force=True, only=None, target="demo")
        q = trigger.plan(self.ctx, args, trigger.Hooks(sources=[Changes()]),
                         trigger.World(gemini_read=lambda: None), self.ctx.config, reading(), NOW)
        self.assertEqual((q.tasks, q.held), ([], ["c: left for the next pass, a reply is being written"]))

    def test_a_message_sent_during_the_upkeep_is_held_by_that_pass(self):
        """E65: the pass judges the guard at the time after its upkeep, not at its start."""
        class Changes:
            name = "changes"

            def tasks(self, ctx, cfg, now):
                return [Task("project_change", "c", 5, band=3, target="demo", app="demo")]

        clock, queues = [NOW], []
        ctx = dataclasses.replace(self.ctx, clock=lambda: clock[0])

        def upkeep(c):
            lanes.mark(c, DEMO, 1, NOW + 20, task=TASK)
            clock[0] = NOW + 40

        def plan(*args, real=trigger.plan):
            queues.append(real(*args))
            return queues[-1]

        world = trigger.World(online=lambda: True, last_activity=lambda ctx: None, gemini_read=lambda: None,
                              find_claude=lambda: None, heartbeat_problem=lambda ctx: None,
                              ubuntu_cached=lambda ctx: {}, probe=lambda ctx: (None, "no"),
                              start_reply=lambda ctx, target: None)
        args = argparse.Namespace(dry_run=False, force=False, only=None, target=None)
        with mock.patch.object(trigger, "plan", plan):
            trigger.run(ctx, args, trigger.Hooks(sources=[Changes()], upkeep=[upkeep]), world)
        self.assertEqual((queues[0].tasks, queues[0].held),
                         ([], ["c: left for the next pass, a reply is being written"]))


if __name__ == "__main__":
    unittest.main()
