"""Acceptance tests of step 33 (G4 brief, recipe 1.3): Do it now, Resume, per-app activity, the model that answered.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
A fake `claude` is a small Python script run with sys.executable: nothing real starts.
"""
import support  # noqa: F401

import argparse
import contextlib
import io
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

if not (support.CODE / "steps" / "33-report.md").exists():
    raise unittest.SkipTest("step 33 isn't built yet (no v2\\steps\\33-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import agy, api, bases, calibrate, claude, lanes, phases, trigger, usage, wsl  # noqa: E402
from thinkerer.engine.decide import Task  # noqa: E402
from thinkerer.engine.phases import Phase, RunResult, RunSetup, RunSpec, Settled  # noqa: E402
from thinkerer.engine.usage import Reading, Window  # noqa: E402
from thinkerer.flows import reply  # noqa: E402
from thinkerer.store import apps, runs, state, timeline  # noqa: E402

NOW = support.NOW
HOUR = 3600
DEMO = lanes.Owner(app="demo")
STREAM = '''
import json, sys
sys.stdin.read()
def say(msg):
    print(json.dumps(msg), flush=True)
say({"type": "system", "subtype": "init", "session_id": "0123abcd-0000", "model": "claude-sonnet-9-1",
     "claude_code_version": "9.8.7"})
for model in %r:
    say({"type": "assistant", "message": {"model": model, "content": [{"type": "text", "text": "x"}]}})
say({"type": "result", "subtype": "success", "is_error": False, "result": "done", "session_id": "0123abcd-0000"})
'''


def context(root):
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings={}, projects={},
                   clock=support.fixed_clock())


def reading(five=50.0, left=3 * HOUR, seven=10.0):
    return Reading(Window(five, NOW + left), Window(seven, NOW + 84 * HOUR), NOW)


def record(ident, **kw):
    base = dict(id=ident, kind="execute", title="t", target="demo", app="demo", cost_key="step", lane="main", ok=True,
                stop="finished", started=NOW - 100, ended=NOW - 50, usage_before=10.0, usage_after=15.0, model="sonnet")
    return runs.record(**{**base, **kw})


def hm(t):
    return time.strftime("%H:%M", time.localtime(t))


class Source:
    name = "fake"

    def __init__(self, *tasks):
        self.given = tasks

    def tasks(self, ctx, cfg, now):
        return [Task(kind, kind, 5, band=2, target=target, app=target, phase="fake") for kind, target in self.given]


class Passes(unittest.TestCase):
    def setUp(self):
        folder = support.temp_root()
        self.root = folder.__enter__()
        self.addCleanup(folder.__exit__, None, None, None)
        self.ctx = context(self.root)
        apps.save_app(self.ctx, {"name": "demo", "title": "Demo", "kind": "built_here"})
        self.ran, self.started = [], []

    def hooks(self, *tasks):
        reg = phases.Registry()
        reg.register(Phase("fake", "fake", None, "change", "change", setup=lambda c, t: RunSetup(cwd=self.root, tools=["Read"]),
                           prompt=lambda c, t: "p", writable=lambda c, t: [], wrap_up_writable=lambda c, t: [],
                           settle=lambda c, t, r: Settled(True), tries_key=lambda t: f"change:{t.target}"))
        return trigger.Hooks(sources=[Source(*tasks)], registry=reg)

    def world(self):
        def run(ctx, spec, cfg, **kw):
            self.ran.append((spec, kw))
            return RunResult(f"20270115-08000{len(self.ran)}-change", "finished", NOW, NOW + 9, exit_code=0,
                             usage_before=50.0, usage_after=51.0, session_id="s", model_id="claude-other-1",
                             program="claude 9.8.7")

        return trigger.World(online=lambda: True, last_activity=lambda ctx: NOW - 5, probe=lambda ctx: (None, "no"),
                             claude_run=run, gemini_read=lambda: None, ubuntu=lambda ctx, now: {"ready": True},
                             find_claude=lambda: Path(sys.executable), heartbeat_problem=lambda ctx: None,
                             find_agy=lambda: None, ubuntu_cached=lambda ctx: {}, spawn=lambda ctx: None,
                             start_reply=lambda ctx, target: None)

    def go(self, *tasks):
        args = argparse.Namespace(dry_run=False, force=False, only=None, target=None, soon="ui")
        with contextlib.redirect_stdout(io.StringIO()):
            trigger.run(self.ctx, args, self.hooks(*(tasks or [("project_change", "demo")])), self.world())
        return len(self.ran)


class Resume(Passes):
    def test_run_now_skips_only_the_spend_zone_and_the_idle_wait(self):
        """E12, PLAN 33: three hours before the reset and while the user is active a task runs; no other gate gives way."""
        usage.save(self.ctx.state, reading())
        api.pause(self.ctx)
        self.assertEqual(self.go(), 0)
        said = api.resume_now(self.ctx, reading(), NOW, spawn=self.started.append)
        self.assertEqual(said, f"Runs start now, until this window resets at {hm(NOW + 3 * HOUR)}.")
        self.assertFalse((self.root / "PAUSE").exists())
        self.assertEqual(self.started[0][1:], ["-m", "thinkerer", "pass", "--data", str(self.root), "--soon", "ui"])
        self.assertEqual(state.run_now(self.ctx)["until"], NOW + 3 * HOUR)
        self.assertGreater(self.go(), 0)
        for held in (reading(five=85), reading(seven=60), reading(seven=98), reading(left=11 * 60)):
            self.ran.clear()
            (self.ctx.state / "usage.json").unlink()
            usage.save(self.ctx.state, held)
            self.assertEqual(self.go(), 0, held)

    def test_run_now_without_a_window(self):
        """E12: it waits for the first window, and says so; a pause ends it."""
        self.assertEqual(api.resume_now(self.ctx, None, NOW, spawn=self.started.append), "Runs start when a window starts.")
        self.assertIsNone(state.run_now(self.ctx)["until"])
        self.assertEqual(len(self.started), 1)
        api.pause(self.ctx)
        self.assertIsNone(state.run_now(self.ctx))

    def test_wait_for_the_usual_time(self):
        """E12: PAUSE and Run now go, and it says when the next chance is."""
        api.pause(self.ctx)
        state.set_run_now(self.ctx, NOW + HOUR, NOW)
        said = api.resume_wait(self.ctx, self.ctx.config, reading(), NOW)
        end = NOW + 3 * HOUR
        self.assertEqual(said, f"Runs go on in the next idle session, between {hm(end - HOUR)} and {hm(end - 12 * 60)}.")
        self.assertFalse((self.root / "PAUSE").exists())
        self.assertIsNone(state.run_now(self.ctx))


class DoItNow(Passes):
    def test_it_starts_what_is_queued(self):
        """E10: the queue's own task, forced, and a note in the conversation."""
        task = reply.do_now(self.ctx, DEMO, self.hooks(("project_change", "other"), ("project_change", "demo")), self.world(), now=NOW,
                            spawn=self.started.append)
        self.assertEqual((task.kind, task.target), ("project_change", "demo"))
        self.assertEqual(self.started[0][-7:], ["--soon", "ui", "--force", "--only", "project_change", "--target", "demo"])
        last = timeline.read(self.ctx, app="demo")[-1]
        self.assertEqual((last["who"], last["kind"], last["text"]), ("app", "note", "Doing it now, as you asked."))

    def test_it_starts_what_the_message_queued(self):
        """E10: the newest message's own task, also when the queue calls it by another name or has older work first."""
        idea = lanes.Owner(idea="idea-1")
        for owner, task, queued in (
                (idea, {"kind": "revise", "target": "lamp.md"}, [("revise", "other.md"), ("revise", "lamp.md")]),
                (DEMO, {"kind": "project_change", "target": "demo"}, [("execute", "demo"), ("project_change", "demo")])):
            seq = reply.send(self.ctx, owner, "make it blue, right away", task=task, spawn=lambda command: None)
            for asks, why in ((None, "Claude is still answering your message; try again after that."),
                              ("Which blue?", "Claude waits for your answer in the conversation.")):
                if asks:
                    lanes.release(self.ctx, owner, seq, asks=asks, now=NOW)
                with self.assertRaises(reply.NotNow) as caught:
                    reply.do_now(self.ctx, owner, self.hooks(*queued), self.world(), now=NOW, spawn=self.started.append)
                self.assertEqual(str(caught.exception), why)
            lanes.release(self.ctx, owner, seq, now=NOW)
            got = reply.do_now(self.ctx, owner, self.hooks(*queued), self.world(), now=NOW, spawn=self.started.append)
            self.assertEqual({"kind": got.kind, "target": got.target}, task)
        got = reply.do_now(self.ctx, DEMO, self.hooks(("requests", "demo")), self.world(), now=NOW, spawn=self.started.append)
        self.assertEqual(got.kind, "requests")

    def test_it_says_why_it_cannot(self):
        """E10: nothing queued, paused, or another pass going; nothing is started and nothing is noted."""
        def refused(*tasks):
            with self.assertRaises(reply.NotNow) as caught:
                reply.do_now(self.ctx, DEMO, self.hooks(*tasks), self.world(), now=NOW, spawn=self.started.append)
            return str(caught.exception)

        self.assertEqual(refused(("project_change", "other")), "Nothing is queued for this.")
        with state.pass_lock(self.ctx):
            self.assertEqual(refused(("project_change", "demo")), "Another run is going now; this one comes in the next idle session.")
        api.pause(self.ctx)
        self.assertEqual(refused(("project_change", "demo")), "Idle runs are paused. Resume first.")
        self.assertEqual((self.started, timeline.read(self.ctx, app="demo")), ([], []))


class RightNow(Passes):
    def test_what_runs_and_what_ran_last(self):
        """E13: this app's live runs in both lanes, and its newest real run of the last 6 hours."""
        for lane, app in (("main", "demo"), ("reply", "other")):
            runs.write_current(self.ctx, lane, {"run_id": "r", "pid": os.getpid(), "app": app, "title": f"on {app}", "kind": "x",
                                                "target": app, "started": NOW})
        runs.append(self.ctx, record("20270115-010000-execute", title="old", ended=NOW - 6 * HOUR),
                    record("20270115-020000-execute", title="new", ended=NOW - 6 * HOUR + 1),
                    record("20270115-030000-warm", title="ping", kind="warm", cost_key="warm", ended=NOW - 5),
                    record("20270115-040000-execute", title="theirs", app="other", target="other", ended=NOW - 5))
        got = api.activity(self.ctx, NOW, app="demo")
        self.assertEqual([r["title"] for r in got.now], ["on demo"])
        self.assertEqual(got.last["title"], "new")
        self.assertEqual(api.activity(self.ctx, NOW + 1, app="demo").last, None)
        self.assertEqual(api.activity(self.ctx, NOW, app="nobody"), api.Activity([], None))


class WhoAnswered(Passes):
    def claude(self, *models):
        script = self.root / "fake.py"
        script.write_text(STREAM % (list(models),), encoding="utf-8")
        spec = RunSpec(kind="execute", prompt="p", cwd=self.root, tools=["Read"], model="sonnet", effort=None, writable=[],
                       wrap_up_writable=[], wrap_up_message="w")
        return claude.run(self.ctx, spec, self.ctx.config, before=None, exe=[sys.executable, str(script)], watch_user=False,
                          poll=0.05, last_activity=lambda: None)

    def test_the_stream_names_the_model_and_the_version(self):
        """E67, PLAN 33: asked for sonnet, another model answered: the answer counts, not the start."""
        got = self.claude("<synthetic>", "claude-opus-9-9")
        self.assertEqual((got.model_id, got.program), ("claude-opus-9-9", "claude 9.8.7"))
        self.assertEqual(self.claude("<synthetic>").model_id, "claude-sonnet-9-1")

    def test_a_passs_record_names_it(self):
        """E67: beside the name that was asked for."""
        usage.save(self.ctx.state, reading())
        state.set_run_now(self.ctx, NOW + 3 * HOUR, NOW)
        self.go()
        rec = runs.load(self.ctx)[0]
        self.assertEqual((rec["model"], rec["model_id"], rec["program"]), ("opus", "claude-other-1", "claude 9.8.7"))
        self.assertIsNone(record("20270115-010000-execute").model_id)

    def test_agys_version(self):
        """E67: one line of `agy --version`; none when it doesn't answer."""
        def run(cmd, **kw):
            self.assertEqual(cmd[-1], "--version")
            return subprocess.CompletedProcess(cmd, 0, "1.6.4\n", "")

        def broken(cmd, **kw):
            raise OSError("no")

        self.assertEqual(agy.version(exe=["C:\\a\\agy.exe"], run=run), "1.6.4")
        self.assertIsNone(agy.version(exe=["C:\\b\\agy.exe"], run=broken))
        self.assertIn("agy_version=", wsl.CHECK_SCRIPT)

    def test_a_home_that_is_not_text_refuses_the_run(self):
        """G3-check's note: a rule that can't be kept is the same refusal as before, not a crash."""
        for home in (None, 5, ["/home/x"], ""):
            with self.assertRaises(ValueError, msg=home):
                agy.translate_deny(["Read(~/secret)"], self.root, True, ubuntu_home=home)

    def test_calibrate_groups_by_the_model_that_answered(self):
        """E67: two versions of one name are two rows; an old record keeps the name it has."""
        runs.append(self.ctx, record("20270115-010000-execute", model_id="claude-sonnet-9-1"),
                    record("20270115-020000-execute", model_id="claude-sonnet-9-2"), record("20270115-030000-execute"))
        self.assertEqual([r["model"] for r in calibrate.rows(self.ctx, self.ctx.config)],
                         ["claude-sonnet-9-1", "claude-sonnet-9-2", "sonnet"])
        self.assertEqual(runs.latest_model_id(self.ctx, "sonnet"), "claude-sonnet-9-2")
        self.assertIsNone(runs.latest_model_id(self.ctx, "opus"))

    def test_a_shared_start_of_another_version_is_not_used(self):
        """E67, RECIPE 19.4: a cache belongs to one model version."""
        base = {"id": "0123abcd-0000", "brief": "01-03-brief.md", "model": "sonnet", "effort": "high", "created": NOW - 600,
                "used": NOW - 60, "model_id": "claude-sonnet-9-1"}

        def usable(b, model="sonnet", **kw):
            return bases.base_usable(b, "01-03-brief.md", model, "high", NOW, 55, **kw)

        old = {k: v for k, v in base.items() if k != "model_id"}
        self.assertTrue(usable(base, model_id="claude-sonnet-9-1"))
        self.assertTrue(usable(base))
        self.assertFalse(usable(base, model_id="claude-sonnet-9-2"))
        self.assertFalse(usable(old, model_id="claude-sonnet-9-2"))
        self.assertTrue(usable(old))
        full = {**base, "model": "claude-sonnet-9-2"}
        self.assertFalse(usable(full, model="claude-sonnet-9-2"))


class FromAReply(Passes):
    def test_yes_starts_it_after_the_guard_is_gone(self):
        """E10: a reply that says yes starts the queued work; the new pass must not find the guard."""
        usage.save(self.ctx.state, reading())
        reply.send(self.ctx, DEMO, "make it dark, right away", task={"kind": "project_change", "target": "demo"},
                   spawn=lambda cmd: None)
        world, seen = self.world(), []

        def answer(ctx, spec, cfg, **kw):
            (spec.cwd / "reply.md").write_text("What I understood: x\nAnswer: none\nWhat will happen: y\nOutcome: confirm\n"
                                               "Do it now: yes\nRule: none\n", encoding="utf-8")
            return RunResult("20270115-080001-reply", "finished", NOW, NOW + 9, exit_code=0, session_id="s")

        def start(ctx, kind, target, **kw):
            seen.append((kind, target, lanes.busy(ctx, NOW), (ctx.state / "reply.lock").exists()))

        world.claude_run = answer
        with mock.patch.object(api, "start_task", start):
            reply.run(self.ctx, "demo", self.hooks(("project_change", "demo")), world, lane_wait=0.0)
        self.assertEqual(seen, [("project_change", "demo", {}, False)])
        self.assertEqual(timeline.read(self.ctx, app="demo")[-1]["text"], "Doing it now, as you asked.")


if __name__ == "__main__":
    unittest.main()
