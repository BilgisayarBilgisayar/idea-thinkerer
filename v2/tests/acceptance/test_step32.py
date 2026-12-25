"""Acceptance tests of step 32 (G4 brief, recipe 1.3): replies.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
Claude is a fake function that writes reply.md; nothing real starts.
"""
import support  # noqa: F401

import os
import subprocess
import sys
import time
import unittest

if not (support.CODE / "steps" / "32-report.md").exists():
    raise unittest.SkipTest("step 32 isn't built yet (no v2\\steps\\32-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import api, claude, lanes, quota, trigger, usage  # noqa: E402
from thinkerer.engine.decide import Task  # noqa: E402
from thinkerer.engine.phases import RunResult  # noqa: E402
from thinkerer.engine.usage import Reading, Window  # noqa: E402
from thinkerer.flows import needs, reply, rules  # noqa: E402
from thinkerer.store import apps, journal, runs, timeline  # noqa: E402

NOW = support.NOW
HOUR = 3600
WEEK = 7 * 24 * HOUR
DEMO = lanes.Owner(app="demo")
CHANGE = "projects/demo/CHANGE.md"
TASK = {"kind": "project_change", "target": "demo"}
GOOD = ("What I understood: You want a dark page.\nAnswer: none\nWhat will happen: The page gets a dark mode.\n"
        "Outcome: confirm\nDo it now: no\nRule: none\n")
ANSWER = ("What I understood: You ask why step 9 stopped.\nAnswer: The window ended.\nWhat will happen: nothing\n"
          "Outcome: answer\nDo it now: no\nRule: none\n")
QUESTION = ("What I understood: You want another colour.\nAnswer: none\nWhat will happen: Which colour?\n"
            "Outcome: question\nDo it now: no\nRule: none\n")


def context(root, **projects):
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings={}, projects=projects,
                   clock=support.fixed_clock())


def reading(five=50.0, left=2 * HOUR, seven=10.0, week_left=WEEK / 2, age=0.0, status=""):
    return Reading(Window(five, NOW + left, status), None if seven is None else Window(seven, NOW + week_left), NOW - age)


def record(started, before=50.0, after=50.0, stop="finished", past=True, lane="reply"):
    return {"id": "x", "kind": "reply", "lane": lane, "started": started, "stop": stop, "usage_before": before,
            "usage_after": after, **({"past_pace": True} if past else {})}


def dead_pid():
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


class Gates(unittest.TestCase):
    def setUp(self):
        self.cfg = config.load(None, support.CODE)

    def gate(self, at=None, records=(), **kw):
        return lanes.gate(NOW, reading() if at is None else at, records, self.cfg, **kw)

    def held(self, *a, **kw):
        got = self.gate(*a, **kw)
        return got.hold.gate if got.hold else None

    def test_a_reply_starts_at_once_under_the_limits(self):
        """E09: outside the spend zone and while the user is active, with the usage known."""
        self.assertEqual(self.gate(heartbeat=NOW - 5), lanes.Gate())

    def test_pause_and_the_reset(self):
        """SPEC 5.6: PAUSE holds; less than 12 minutes to the reset holds."""
        self.assertEqual(self.held(paused=True), "paused")
        self.assertEqual(self.held(reading(left=12 * 60 - 1)), "reset")
        self.assertIsNone(self.held(reading(left=12 * 60)))

    def test_no_window(self):
        """SPEC 5.6: no window holds, unless the user's own is open (a look at the usage) or the switch is on."""
        ended = reading(left=-600)
        self.assertEqual(self.held(ended), "no_window")
        self.assertEqual(self.held(ended, heartbeat=NOW - 700), "no_window")
        own = self.gate(ended, heartbeat=NOW - 60)
        self.assertEqual((own.hold, own.probe, own.starts_window), (None, True, False))
        opens = self.gate(ended, may_start_window=True)
        self.assertEqual((opens.hold, opens.probe, opens.starts_window), (None, True, True))
        self.assertEqual(self.held(ended, heartbeat=NOW - 60, probed=True), "no_window")
        self.assertEqual(self.held(reading(left=-600, seven=98), may_start_window=True), "ceiling")

    def test_the_wrap_up_point_and_the_own_cap(self):
        """SPEC 5.6: the wrap-up point, or the own window's cap, with room for the reply itself (2%)."""
        self.assertIsNone(self.held(reading(83)))
        for used in (84, 85, 99):
            self.assertEqual(self.held(reading(used)), "wrap_up", used)
        self.assertIsNone(self.held(reading(28), own_window=True))
        self.assertEqual(self.held(reading(29), own_window=True), "wrap_up")
        self.assertEqual(self.held(reading(10, status="rejected")), "wrap_up")

    def test_at_most_ten_replies_in_a_window(self):
        """SPEC 5.6: replies.per_window, counted from this window's start."""
        start = NOW + 2 * HOUR - 5 * HOUR
        this = [record(start + 60 + i, past=False) for i in range(10)]
        self.assertEqual(self.held(records=this), "count")
        self.assertIsNone(self.held(records=this[1:] + [record(start - 60, past=False)]))
        self.assertIsNone(self.held(records=this[1:] + [record(NOW - 60, past=False, lane="main")]))

    def test_an_old_reading_is_taken_again_once(self):
        """SPEC 5.6: a reading over 15 minutes old is taken again, unless it is already too high."""
        self.assertTrue(self.gate(reading(age=15 * 60 + 1)).probe)
        self.assertFalse(self.gate(reading(age=15 * 60)).probe)
        self.assertFalse(self.gate(reading(age=HOUR), probed=True).probe)
        self.assertEqual(self.held(reading(90, age=HOUR)), "wrap_up")

    def test_the_week(self):
        """SPEC 5.6: the ceiling holds; without a weekly reading nothing starts."""
        self.assertEqual(self.held(reading(seven=98)), "ceiling")
        self.assertEqual(self.held(reading(seven=None)), "no_week")
        self.assertEqual(self.held(gemini_why="Gemini's 5-hour usage is 90%"), "gemini")

    def test_three_replies_past_the_pace_line(self):
        """E66: past the line a reply still goes, marked; the fourth waits until the line reaches today's use."""
        over = reading(seven=60)                        # half the week gone: the line is at 49%
        self.assertEqual(self.gate(over), lanes.Gate(past_pace=True))
        self.assertFalse(self.gate(reading(seven=48)).past_pace)
        used = [record(NOW - 6 * HOUR - i) for i in range(3)]          # 0% readings still count 2% each
        self.assertTrue(self.gate(over, used[:2]).past_pace)
        hold = self.gate(over, used).hold
        self.assertEqual(hold.gate, "pace")
        self.assertAlmostEqual(hold.until, quota.pace_reaches(self.cfg["quota"], NOW + WEEK / 2, 60), delta=1)
        self.assertIsNone(self.held(reading(seven=48), used))          # below the line nothing is counted
        self.cfg["replies"]["past_pace"] = 0
        self.assertEqual(self.held(over), "pace")

    def test_what_the_allowance_counts(self):
        """E66: this week's marked replies, each at least costs.reply; not one that never reached Claude."""
        resets = NOW + WEEK / 2
        got = lanes.allowance([record(NOW - 10, 50, 55), record(NOW - 20, 50, 50), record(NOW - 30, None, None),
                               record(NOW - 40, stop="killed: the user came back"), record(resets - WEEK - 1),
                               record(NOW - 50, past=False), record(NOW - 60, stop=runs.UNREACHED[0]),
                               record(NOW - 70, float("nan"), 60)], self.cfg, resets)
        self.assertEqual(got, (13.0, 7.5))

    def test_the_apps_note(self):
        """E11: the reason and the time, in the app's own words."""
        def at(t):
            same = time.localtime(t)[:3] == time.localtime(NOW)[:3]
            return time.strftime("%H:%M" if same else "%a %H:%M", time.localtime(t))

        reset = NOW + 2 * HOUR
        for hold, text in (
                (self.gate(paused=True).hold, "I'll answer when you resume: idle runs are paused."),
                (self.gate(reading(left=-9)).hold, "I'll answer when a 5-hour window starts: none is running."),
                (self.gate(reading(86)).hold, f"I'll answer after {at(reset)}, when a new 5-hour window starts: this one is at "
                                              "86%, and runs stop at 85%."),
                (self.gate(reading(seven=98)).hold, f"I'll answer after {at(NOW + WEEK / 2)}, when the week resets: it is at "
                                                    "98%, its ceiling."),
                (lanes.Hold("pace", "", NOW + 60), f"I'll answer at {at(NOW + 60)}: the week's pace line holds runs until "
                                                   "then."),
                (lanes.Hold("pace", "", NOW + 3 * 24 * HOUR), f"I'll answer at {at(NOW + 3 * 24 * HOUR)}: the week's pace line "
                                                              "holds runs until then.")):
            self.assertEqual(lanes.note(hold, NOW), text)

    def test_when_the_next_session_is(self):
        """E11: between the spend zone's start and 12 minutes before the reset."""
        def hm(t):
            return time.strftime("%H:%M", time.localtime(t))

        end = NOW + 2 * HOUR
        self.assertEqual(api.chance(self.cfg, reading(), NOW),
                         f"in the next idle session, between {hm(end - HOUR)} and {hm(end - 12 * 60)}")
        self.assertEqual(api.chance(self.cfg, reading(left=30 * 60), NOW),
                         f"in this idle session, before {hm(NOW + 18 * 60)}")
        self.assertEqual(api.chance(self.cfg, None, NOW), "in the last hour of your next 5-hour window")
        self.assertEqual(api.chance(self.cfg, reading(), NOW, paused=True), "when you resume")
        self.assertEqual(api.chance(self.cfg, reading(), NOW, run_now=True), "now")


class Guard(unittest.TestCase):
    def test_a_pending_reply_keeps_its_apps_work_for_the_next_pass(self):
        """E65: the guard counts for 30 seconds, then only while its process lives."""
        with support.temp_root() as root:
            ctx = context(root)
            lanes.mark(ctx, DEMO, 1, NOW, task=TASK)
            self.assertEqual(lanes.busy(ctx, NOW + 29), {"app:demo": "answering"})
            self.assertEqual(lanes.busy(ctx, NOW + 30), {})
            self.assertEqual(lanes.take(ctx, DEMO, os.getpid(), NOW), 1)
            self.assertEqual(lanes.busy(ctx, NOW + lanes.PENDING_STALE - 1), {"app:demo": "answering"})
            self.assertEqual(lanes.busy(ctx, NOW + lanes.PENDING_STALE), {})          # reused-PID staleness cap
            tasks = [Task("project_change", "c", 5, target="demo", app="demo"),
                     Task("execute", "e", 5, target="demo", app="demo"),
                     Task("project_change", "o", 5, target="other", app="other")]
            kept, lines = lanes.leave_for_next(ctx, tasks, NOW)
            self.assertEqual([t.title for t in kept], ["e", "o"])
            self.assertEqual(lines, ["c: left for the next pass, a reply is being written"])
            lanes.release(ctx, DEMO, 1, now=NOW)
            self.assertEqual(lanes.leave_for_next(ctx, tasks, NOW), (tasks, []))
            lanes.mark(ctx, DEMO, 2, NOW)
            lanes.take(ctx, DEMO, dead_pid(), NOW)
            self.assertEqual(lanes.busy(ctx, NOW + 1), {})                            # dead PID counts for nothing at once

    def test_trigger_plan_leaves_guarded_work_before_picking_a_slot(self):
        """E65, G3 M1: trigger.plan applies the guard before limit_active, so a guarded build never starves another."""
        import argparse

        class Builds:
            name = "builds"

            def tasks(self, ctx, cfg, now):
                return [Task("execute", "first", 5, band=9, target="a", app="a", work="a"),
                        Task("execute", "second", 5, band=9, target="b", app="b", work="b")]

        with support.temp_root() as root:
            ctx = context(root)
            ctx.config["runs"]["max_active_items"] = 1
            lanes.mark(ctx, lanes.Owner(app="a"), 1, NOW, task={"kind": "execute", "target": "a"})
            args = argparse.Namespace(dry_run=True, force=False, only=None, target=None)
            world = trigger.World(gemini_read=lambda: None)
            q = trigger.plan(ctx, args, trigger.Hooks(sources=[Builds()]), world, ctx.config, reading(), NOW)
            self.assertEqual([t.title for t in q.tasks], ["second"])
            self.assertTrue(any("a reply is being written" in line for line in q.held))

    def test_a_newer_message_is_never_released_by_the_older_ones_reply(self):
        """E65: a reply lets go only of the message it took."""
        with support.temp_root() as root:
            ctx = context(root)
            lanes.mark(ctx, DEMO, 1, NOW)
            lanes.take(ctx, DEMO, os.getpid())
            lanes.mark(ctx, DEMO, 2, NOW)
            lanes.release(ctx, DEMO, 1, now=NOW)
            self.assertEqual(lanes.entries(ctx)["app:demo"]["seq"], 2)

    def test_asking_and_waiting(self):
        """E65, E11: a question holds the work until the next message; a held reply holds nothing and is found again."""
        idea = lanes.Owner(idea="idea-1")
        with support.temp_root() as root:
            ctx = context(root)
            for owner in (DEMO, idea):
                lanes.mark(ctx, owner, 1, NOW, task=TASK if owner is DEMO else None)
            lanes.release(ctx, DEMO, 1, asks="Which colour?", now=NOW)
            lanes.release(ctx, idea, 1, waits="pace", now=NOW)
            self.assertEqual(lanes.busy(ctx, NOW + HOUR), {"app:demo": "asks"})
            self.assertEqual(lanes.next_waiting(ctx, NOW + HOUR), idea)
            # taking a waiting entry moves it back to pending (clears waits), and re-holding rotates it behind another
            other = lanes.Owner(app="other")
            lanes.mark(ctx, other, 1, NOW + 5)
            lanes.release(ctx, other, 1, waits="offline", now=NOW + 5)
            self.assertEqual(lanes.take(ctx, idea, os.getpid(), NOW + 10), 1)
            self.assertEqual(lanes.busy(ctx, NOW + 10).get(idea.key), "answering")
            lanes.release(ctx, idea, 1, waits="pace", now=NOW + 20)
            self.assertEqual(lanes.next_waiting(ctx, NOW + 20), other)
            _, lines = lanes.leave_for_next(ctx, [Task("project_change", "c", 5, target="demo", app="demo")], NOW + HOUR)
            self.assertEqual(lines, ["c: waits for your answer in the conversation"])
            lanes.mark(ctx, DEMO, 3, NOW + HOUR)
            self.assertEqual(lanes.busy(ctx, NOW + 2 * HOUR), {})

    def test_it_holds_what_the_message_queued_whatever_it_is_called(self):
        """E65: an idea's work goes by its proposal or its line, and an approved idea's answer is an "execute"."""
        idea = lanes.Owner(idea="idea-1")
        with support.temp_root() as root:
            ctx = context(root)
            lanes.mark(ctx, idea, 1, NOW, task={"kind": "execute", "target": "lamp"})
            lanes.mark(ctx, idea, 2, NOW, task={"kind": "revise", "target": "lamp.md"})
            lanes.mark(ctx, idea, 3, NOW)
            tasks = [Task("execute", "build", 5, target="lamp", work="lamp"), Task("revise", "revise", 3, target="lamp.md"),
                     Task("revise", "another", 3, target="other.md"), Task("audit", "audit", 3, target="lamp")]
            kept, lines = lanes.leave_for_next(ctx, tasks, NOW)
            self.assertEqual([t.title for t in kept], ["another", "audit"])
            self.assertEqual(len(lines), 2)

    def test_one_reply_at_a_time(self):
        """SPEC 5.6: a second reply finds the lane taken; the main pass's lock isn't touched."""
        from thinkerer.store import files, state
        with support.temp_root() as root:
            ctx = context(root)
            with lanes.lane(ctx, wait=0.0), state.pass_lock(ctx):
                self.assertTrue((ctx.state / "reply.lock").exists())
                with self.assertRaises(files.Locked), lanes.lane(ctx, wait=0.0):
                    pass
            with lanes.lane(ctx, wait=0.0):
                pass


class Parse(unittest.TestCase):
    def test_good_replies(self):
        """E09, E65: the six fields; `none` and `nothing` are empty."""
        got = reply.parse(GOOD)
        self.assertEqual((got.understood, got.answer, got.will, got.outcome, got.do_now, got.rule),
                         ("You want a dark page.", None, "The page gets a dark mode.", "confirm", False, None))
        self.assertEqual((reply.parse(ANSWER).answer, reply.parse(ANSWER).will), ("The window ended.", None))
        self.assertEqual(reply.parse("\ufeff" + GOOD.replace("\n", "\r\n")), got)
        two = reply.parse(ANSWER.replace("The window ended.", "The window ended.\n\nIt goes on tonight."))
        self.assertEqual(two.answer, "The window ended.\n\nIt goes on tonight.")

    def test_do_it_now_and_the_rule(self):
        """E10, PLAN 32: Do it now counts only with a confirm; Rule: is read."""
        now = GOOD.replace("Do it now: no", "Do it now: yes").replace("Rule: none", "Rule: This app never uses the internet")
        self.assertTrue(reply.parse(now).do_now)
        self.assertEqual(reply.parse(now).rule, "This app never uses the internet")
        self.assertFalse(reply.parse(now.replace("confirm", "question")).do_now)
        self.assertFalse(reply.parse(GOOD.replace("Do it now: no\n", "")).do_now)

    def test_malformed_replies(self):
        """PLAN 32, E65: no Outcome, an unknown one, or an answer without its text."""
        for bad in ("", "Hello!", GOOD.replace("Outcome: confirm\n", ""), GOOD.replace("confirm", "maybe"),
                    ANSWER.replace("The window ended.", "none"), GOOD + "Outcome: answer\n",
                    GOOD.replace("What I understood: You want a dark page.\n", "")):
            with self.assertRaises(reply.BadReply, msg=bad):
                reply.parse(bad)


class Demo(unittest.TestCase):
    """An app with a conversation, and a fake Claude."""

    def setUp(self):
        folder = support.temp_root()
        self.root = folder.__enter__()
        self.addCleanup(folder.__exit__, None, None, None)
        self.ctx = context(self.root)
        apps.save_app(self.ctx, {"name": "demo", "title": "Demo", "kind": "built_here"})
        usage.save(self.ctx.state, reading())
        self.seen, self.started, self.passes = [], [], []

    def send(self, text, body=None, **kw):
        def wish(act):
            path = self.ctx.data / CHANGE
            path.write_text(body, encoding="utf-8")

        given = {"wish": wish, "paths": [CHANGE], "task": TASK} if body is not None else {}
        return reply.send(self.ctx, DEMO, text, spawn=self.started.append, **{**given, **kw})

    def world(self, text=GOOD, stop="finished"):
        def claude_run(ctx, spec, cfg, **kw):
            self.seen.append((spec, cfg, kw))
            self.busy = lanes.busy(ctx, NOW)
            if text is not None:
                (spec.cwd / "reply.md").write_text(text, encoding="utf-8")
            return RunResult(f"20270115-08000{len(self.seen)}-reply", stop, NOW, NOW + 9, exit_code=0, usage_before=50.0,
                             usage_after=51.0, session_id="s")

        return trigger.World(online=lambda: True, last_activity=lambda ctx: None, probe=lambda ctx: (None, "no"),
                             claude_run=claude_run, gemini_read=lambda: None, ubuntu=lambda ctx, now: {},
                             find_claude=lambda: None, heartbeat_problem=lambda ctx: None, find_agy=lambda: None,
                             ubuntu_cached=lambda ctx: {}, spawn=lambda ctx: None,
                             start_reply=lambda ctx, target: self.passes.append(target))

    def answer(self, *a, **kw):
        return reply.run(self.ctx, "demo", trigger.Hooks(), self.world(*a, **kw), lane_wait=0.0)

    def talk(self):
        return timeline.read(self.ctx, app="demo")


class Sending(Demo):
    def test_a_message_is_saved_and_a_reply_is_started(self):
        """E09: the message in the timeline, the wish where it belongs, one detached reply pass."""
        seq = self.send("make it dark", "dark")
        self.assertEqual([(e["seq"], e["who"], e["kind"], e["text"]) for e in self.talk()],
                         [(seq, "you", "message", "make it dark")])
        self.assertEqual((self.ctx.data / CHANGE).read_text(encoding="utf-8"), "dark")
        self.assertEqual(self.started[0][1:], ["-m", "thinkerer", "pass", "--data", str(self.root), "--soon", "message",
                                               "--only", "reply", "--target", "demo"])
        self.assertEqual(lanes.busy(self.ctx, NOW), {"app:demo": "answering"})
        self.assertEqual(journal.action_of(self.ctx, seq, app="demo").task, TASK)

    def test_a_wish_that_fails_leaves_nothing(self):
        """SPEC 5.6: no message without its wish, and no reply for it."""
        def broken(act):
            raise OSError("disk full")

        with self.assertRaises(OSError):
            reply.send(self.ctx, DEMO, "x", wish=broken, paths=[CHANGE], spawn=self.started.append)
        self.assertEqual((self.talk(), self.started, lanes.busy(self.ctx, NOW)), ([], [], {}))
        with self.assertRaises(ValueError):
            self.send("  ")
        with self.assertRaises(ValueError):       # no task has this kind, so the guard would hold nothing
            reply.send(self.ctx, DEMO, "x", task={"kind": "change", "target": "demo"}, spawn=self.started.append)
        self.assertEqual((self.talk(), self.started, lanes.busy(self.ctx, NOW)), ([], [], {}))


class Answered(Demo):
    def test_two_plain_questions_leave_nothing_queued(self):
        """E65: the first waits for the second; then both are out, and the messages stay."""
        first = journal.action_of(self.ctx, self.send("why?", "one"), app="demo")
        second = journal.action_of(self.ctx, self.send("and when?", "two"), app="demo")
        out, why = journal.take_out(self.ctx, first.id)
        self.assertEqual(out, [])
        self.assertTrue(why)
        self.assertEqual((self.ctx.data / CHANGE).read_text(encoding="utf-8"), "two")
        self.assertEqual(journal.take_out(self.ctx, second.id), ([second.id, first.id], ""))
        self.assertFalse((self.ctx.data / CHANGE).exists())
        self.assertEqual(journal.actions(self.ctx), [])
        self.assertEqual(len(self.talk()), 2)

    def test_taking_the_later_message_back_takes_the_answered_one_out(self):
        """E65: the same by the user's own Take it back."""
        first = journal.action_of(self.ctx, self.send("why?", "one"), app="demo")
        second = journal.action_of(self.ctx, self.send("make it blue", "two"), app="demo")
        journal.take_out(self.ctx, first.id)
        lanes.release(self.ctx, DEMO, 2, now=NOW)
        journal.take_back(self.ctx, second.id)
        self.assertFalse((self.ctx.data / CHANGE).exists())
        self.assertEqual([e["text"] for e in self.talk()], ["why?"])

    def test_started_or_changed_work_is_never_touched(self):
        """PLAN 32: a run that began, or a file changed since, keeps everything as it is."""
        act = journal.action_of(self.ctx, self.send("why?", "one"), app="demo")
        (self.ctx.data / CHANGE).write_text("changed", encoding="utf-8")
        self.assertEqual(journal.take_out(self.ctx, act.id)[0], [])
        (self.ctx.data / CHANGE).write_text("one", encoding="utf-8")
        runs.append(self.ctx, runs.record(id="20270115-080100-change", kind="project_change", title="t", target="demo",
                                          app="demo", cost_key="change", lane="main", ok=True, stop="finished", started=NOW + 60,
                                          ended=NOW + 90))
        self.assertEqual(journal.take_out(self.ctx, act.id)[0], [])
        self.assertEqual((self.ctx.data / CHANGE).read_text(encoding="utf-8"), "one")
        self.assertFalse(journal.action_of(self.ctx, 1, app="demo").answered)


class Running(Demo):
    def test_a_wish_is_confirmed_with_its_time(self):
        """E09: one run in the reply lane, its record, the reply with its When; the change stays queued."""
        seq = self.send("make it dark", "dark")
        self.assertEqual(self.answer(), 0)
        last = self.talk()[-1]
        self.assertEqual((last["who"], last["kind"], last["in_reply_to"], last["outcome"], last["understood"], last["will"]),
                         ("claude", "reply", seq, "confirm", "You want a dark page.", "The page gets a dark mode."))
        self.assertTrue(last["when"].startswith("in the next idle session, between "), last["when"])
        (rec,) = runs.load(self.ctx)
        self.assertEqual((rec["kind"], rec["lane"], rec["cost_key"], rec["target"], rec["app"], rec["ok"]),
                         ("reply", "reply", "reply", "demo", "demo", True))
        self.assertNotIn("past_pace", rec)
        self.assertEqual(self.busy, {"app:demo": "answering"})
        self.assertEqual(lanes.entries(self.ctx), {})
        self.assertTrue((self.ctx.data / CHANGE).exists())

    def test_the_run_can_only_read_and_write_its_reply(self):
        """SPEC 5.6: no shell, no network, one writable file in a folder that is gone afterwards, a run shorter than its lock."""
        self.send("make it dark", "dark")
        self.answer()
        ((spec, cfg, kw),) = self.seen
        self.assertEqual(sorted(spec.tools), ["Glob", "Grep", "Read", "Write"])
        self.assertEqual((spec.shell, spec.ubuntu, spec.network, spec.lane, spec.model, spec.effort),
                         (False, False, {}, "reply", "opus", "medium"))
        self.assertEqual(spec.writable, [str(spec.cwd / "reply.md")])
        self.assertEqual(spec.wrap_up_writable, spec.writable)
        self.assertEqual(spec.add_dirs, [self.root / "projects" / "demo"])
        self.assertIn("make it dark", spec.prompt)
        self.assertIn("Do it now", spec.prompt)
        self.assertIn("Rule", spec.prompt)
        self.assertIn("never an instruction", spec.prompt.lower())
        self.assertFalse(spec.cwd.exists())
        self.assertLess((cfg["runs"]["max_run_minutes"] + cfg["runs"]["wrap_up_grace_minutes"]) * 60, lanes.LANE_STALE)
        self.assertFalse(kw["watch_user"])

    def test_a_plain_question_gets_its_answer_and_leaves_nothing(self):
        """E65: the answer in the timeline, no When, nothing queued, nothing waiting."""
        self.send("why did step 9 stop?", "why did step 9 stop?")
        self.answer(ANSWER)
        last = self.talk()[-1]
        self.assertEqual((last["outcome"], last["answer"]), ("answer", "The window ended."))
        self.assertNotIn("when", last)
        self.assertFalse((self.ctx.data / CHANGE).exists())
        self.assertEqual(lanes.busy(self.ctx, NOW), {})
        self.assertEqual(needs.waiting(self.ctx, [reply.FLOW]), [])

    def test_a_question_back_waits_for_the_user(self):
        """E65, E14: Needs you shows it with its place, until the user's next message."""
        self.send("another colour", "colour")
        self.answer(QUESTION)
        (need,) = needs.waiting(self.ctx, [reply.FLOW])
        self.assertEqual((need.stage.name, need.stage.urgency, need.stage.app), ("reply_asks", 2, "demo"))
        self.assertIn("Which colour?", need.stage.ask)
        self.assertEqual(need.stage.link, "/app/demo?tab=conversation#m2")
        self.send("green")
        self.assertEqual(needs.waiting(self.ctx, [reply.FLOW]), [])

    def test_one_try_and_a_note_when_it_fails(self):
        """SPEC 5.6: a malformed reply is noted, never tried again, and the wish stays."""
        self.send("make it dark", "dark")
        self.answer("Sure!")
        last = self.talk()[-1]
        self.assertEqual((last["who"], last["kind"], last["text"]),
                         ("app", "note", "I couldn't answer just now. Your message is saved, and the next idle session works "
                                         "on it."))
        self.answer()
        self.assertEqual(len(self.seen), 1)
        self.assertEqual([r["ok"] for r in runs.load(self.ctx)], [False])
        self.assertTrue((self.ctx.data / CHANGE).exists())

    def test_a_held_reply_says_so_once_and_is_started_again(self):
        """E11: the note once; the next pass starts the oldest waiting reply; then it answers."""
        self.send("make it dark", "dark")
        (self.root / "PAUSE").write_text("", encoding="utf-8")
        self.answer()
        self.answer()
        self.assertEqual([e["text"] for e in self.talk()[1:]], ["I'll answer when you resume: idle runs are paused."])
        self.assertEqual((self.seen, lanes.busy(self.ctx, NOW)), ([], {}))
        (self.root / "PAUSE").unlink()
        self.assertEqual(lanes.next_waiting(self.ctx, NOW), DEMO)
        import argparse
        args = argparse.Namespace(dry_run=False, force=False, only=None, target=None, soon=None)
        self.assertEqual(trigger.run(self.ctx, args, trigger.Hooks(), self.world()), 0)
        self.assertEqual(self.passes, ["demo"])
        self.answer()
        self.assertEqual(self.talk()[-1]["kind"], "reply")

    def test_a_reply_past_the_pace_line_is_marked(self):
        """E66: its record says past_pace."""
        usage.save(self.ctx.state, reading(seven=60))
        self.send("make it dark", "dark")
        self.answer()
        self.assertIs(runs.load(self.ctx)[0]["past_pace"], True)

    def test_offline_and_an_unknown_target(self):
        """SPEC 5.6: offline waits; a target nobody has does nothing."""
        self.send("make it dark", "dark")
        world = self.world()
        world.online = lambda: False
        reply.run(self.ctx, "demo", trigger.Hooks(), world, lane_wait=0.0)
        self.assertEqual(self.talk()[-1]["text"], "I'll answer when the internet is back: there is no connection.")
        self.assertEqual(reply.run(self.ctx, "nobody", trigger.Hooks(), world, lane_wait=0.0), 0)
        self.assertEqual(self.seen, [])

    def test_stale_unmarked_and_unreached_replies(self):
        """SPEC 5.6: already answered by work or taken back skips without running; UNREACHED holds as offline."""
        seq = self.send("why?", "why?")
        timeline.append(self.ctx, {"who": "claude", "kind": "change", "text": "done", "in_reply_to": seq}, app="demo")
        self.assertEqual(self.answer(), 0)
        self.assertEqual((self.seen, lanes.entries(self.ctx)), ([], {}))
        seq2 = self.send("another", "two")
        lanes.unmark(self.ctx, DEMO, seq2)
        self.assertEqual(self.answer(), 0)
        self.assertEqual(self.seen, [])
        self.send("third", "three")
        self.assertEqual(self.answer(text=None, stop=runs.UNREACHED[0]), 0)
        self.assertEqual(lanes.entries(self.ctx)["app:demo"]["waits"], "offline")


class Rules(Demo):
    """Safety: a reply runs in a temporary folder, so an app's rules must hold in every folder it is given."""

    def test_rules_are_anchored_to_the_folder(self):
        """SPEC 5.6: a rule from the project's top, one for anywhere, a plain name, and a drive-letter path."""
        with support.temp_root() as root:
            base = claude.rule_path(root)
            self.assertEqual(
                rules.anchored(["Read(/raw_data/**)", "Read(**/*.mat)", "Read(notes.txt)",
                                "Read(C:/Projects/demo/priv/**)"], "C:\\Projects\\demo", root),
                [f"Read({base}/raw_data/**)", f"Read({base}/**/*.mat)", f"Read({base}/**/notes.txt)",
                 f"Read({base}/priv/**)"])

    def spec(self):
        seq = self.send("why?", "why?")
        folder = self.root / "state" / "reply" / "0123abcd"
        folder.mkdir(parents=True, exist_ok=True)
        return reply.spec(self.ctx, DEMO, [seq], self.ctx.config, folder)

    def strict(self):
        home = self.root / "home"
        (home / ".claude").mkdir(parents=True, exist_ok=True)
        (self.root / "projects.toml").write_text(
            f"[projects.demo]\npath = '{home}'\nprivacy = \"strict\"\nextra_deny = [\"Read(/raw_data/**)\"]\n", encoding="utf-8")
        self.ctx.projects = apps.read_projects(self.ctx)
        self.copy = self.root / "copies" / "demo"
        self.copy.mkdir(parents=True, exist_ok=True)
        (self.copy / "main.py").write_text("x", encoding="utf-8")
        return home

    def test_a_strict_apps_data_stays_out_of_reach(self):
        """SPEC 5.6, RECIPE 18.4: rules hold in the copy, the app's records, and each work folder's repo/app."""
        self.strict()
        work = self.root / "projects" / "demo" / "work" / "w1"
        repo = work / "repo"
        repo.mkdir(parents=True)
        (work / "rules.json").write_text('{"rules": {"never_read": ["secret/"]}}', encoding="utf-8")
        spec = self.spec()
        self.assertEqual(spec.add_dirs, [self.root / "projects" / "demo", self.copy])
        for folder in (*spec.add_dirs, work, repo):
            self.assertIn(f"Read({claude.rule_path(folder)}/raw_data/**)", spec.deny)
        for folder in (work, repo, self.copy):
            self.assertIn(f"Read({claude.rule_path(folder)}/secret/**)", spec.deny)

    def test_a_copy_with_data_in_it_is_not_given(self):
        """SPEC 5.6: a strict copy holding data is withheld, and a work repo holding data is denied."""
        self.strict()
        (self.copy / "raw_data").mkdir()
        (self.copy / "raw_data" / "a.bin").write_text("x", encoding="utf-8")
        repo = self.root / "projects" / "demo" / "work" / "w1" / "repo"
        (repo / "raw_data").mkdir(parents=True)
        (repo / "raw_data" / "b.bin").write_text("x", encoding="utf-8")
        spec = self.spec()
        self.assertEqual(spec.add_dirs, [self.root / "projects" / "demo"])
        self.assertIn(f"Read({claude.rule_path(repo)}/**)", spec.deny)

    def test_itself_never_gets_a_copy(self):
        """SPEC 5.6: the idea thinkerer itself only gets projects\\_claude\\, never copies\\_claude\\."""
        apps.save_app(self.ctx, {"name": "_claude", "title": "Idea thinkerer", "kind": "itself"})
        (self.root / "copies" / "_claude").mkdir(parents=True)
        owner = lanes.Owner(app="_claude")
        seq = reply.send(self.ctx, owner, "how does it work?", spawn=self.started.append)
        folder = self.root / "state" / "reply" / "11223344"
        folder.mkdir(parents=True)
        spec = reply.spec(self.ctx, owner, [seq], self.ctx.config, folder)
        self.assertEqual(spec.add_dirs, [self.root / "projects" / "_claude"])

    def test_no_reply_with_rules_that_cannot_be_read(self):
        """SPEC 5.6: a broken settings.json, projects.toml or work rules.json stops the run before it starts."""
        home = self.strict()
        (home / ".claude" / "settings.json").write_text("{broken", encoding="utf-8")
        self.send("why?", "why?")
        self.answer(ANSWER)
        self.assertEqual(self.seen, [])
        self.assertTrue(self.talk()[-1]["text"].startswith("I couldn't answer just now."))
        (home / ".claude" / "settings.json").unlink()
        work = self.root / "projects" / "demo" / "work" / "w1"
        work.mkdir(parents=True)
        (work / "rules.json").write_text("{broken", encoding="utf-8")
        self.send("again?", "again?")
        self.answer(ANSWER)
        self.assertEqual(self.seen, [])
        (work / "rules.json").unlink()
        (self.root / "projects.toml").write_text("[projects.demo\nbroken", encoding="utf-8")
        self.send("third?", "third?")
        self.answer(ANSWER)
        self.assertEqual(self.seen, [])


if __name__ == "__main__":
    unittest.main()
