"""The builder's tests of step 33: the corners the acceptance file leaves (G4 brief): odd values in records, streams and
ubuntu.json, Do it now's refusals, and what a reply may start. Nothing real starts."""
import support  # noqa: F401

import io
import json
import subprocess
import sys
import threading
import unittest
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import agy, api, claude, lanes, phases, trigger, usage, watch, wsl
from thinkerer.engine.decide import Task
from thinkerer.engine.phases import RunResult, RunSpec
from thinkerer.engine.usage import Reading, Window
from thinkerer.flows import reply
from thinkerer.store import apps, runs, timeline

import test_agy  # noqa: E402  (its fake agy and its way into "Ubuntu")

NOW = support.NOW
DEMO = lanes.Owner(app="demo")


class Base(unittest.TestCase):
    def setUp(self):
        folder = support.temp_root()
        self.root = folder.__enter__()
        self.addCleanup(folder.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        apps.save_app(self.ctx, {"name": "demo", "title": "Demo", "kind": "built_here"})
        self.started = []

    def stream(self, *messages):
        spec = RunSpec(kind="execute", prompt="p", cwd=self.root, tools=["Read"], model="sonnet", effort=None,
                       writable=[], wrap_up_writable=[], wrap_up_message="w")
        got = claude.Stream(self.ctx, spec, "20270115-000000-execute", NOW, io.StringIO(), watch.Watch(started=NOW),
                            threading.Lock())
        for message in messages:
            got.note(message, NOW)
        return got


class Records(Base):
    def test_a_bad_value_reads_as_none(self):
        """E67: a model id or program that isn't short text without control characters is None, and never stops a
        record."""
        for bad in (5, "", "a\nb", "x" * 101, ["claude-x"], True):
            rec = runs.record(id="20270115-000000-execute", kind="execute", title="t", cost_key="step", lane="main",
                              ok=True, stop="finished", started=NOW, ended=NOW, model_id=bad, program=bad)
            self.assertEqual((rec.model_id, rec.program), (None, None), bad)
            self.assertEqual(runs.model_name({"model": "sonnet", "model_id": bad}), "sonnet")

    def test_the_latest_id_is_of_the_newest_record_that_has_one(self):
        """E67: a record without an id, or of another name, is passed over."""
        def one(n, model, model_id):
            return runs.record(id=f"20270115-00000{n}-execute", kind="execute", title="t", cost_key="step", lane="main",
                               ok=True, stop="finished", started=NOW, ended=NOW, model=model, model_id=model_id)

        runs.append(self.ctx, one(1, "sonnet", "claude-a"), one(2, "opus", "claude-b"), one(3, "sonnet", None))
        self.assertEqual(runs.latest_model_id(self.ctx, "sonnet"), "claude-a")


class Streams(Base):
    def test_no_answer_no_model(self):
        """E67: a run that never answered names no model; one that only reported an error doesn't either."""
        init = {"type": "system", "subtype": "init", "model": "claude-sonnet-9-1", "claude_code_version": "9.8.7"}
        self.assertEqual(self.stream(init).answered(), None)
        error = {"type": "assistant", "message": {"model": "<synthetic>"}}
        failed = self.stream(init, error, {"type": "result", "is_error": True})
        self.assertEqual(failed.answered(), None)
        self.assertEqual(failed.program_name(), "claude 9.8.7")

    def test_the_first_answer_counts(self):
        """E67: the first claude- model, not a later one (a helper's)."""
        got = self.stream({"type": "assistant", "message": {"model": "claude-a"}},
                          {"type": "assistant", "message": {"model": "claude-b"}})
        self.assertEqual((got.answered(), got.program_name()), ("claude-a", None))


class Versions(Base):
    def test_agys_version_is_one_short_line_asked_once(self):
        """E67: the first line, cut to 100 characters; a failure is None; a program is asked once."""
        asked = []

        def run(cmd, **kw):
            asked.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, "v" * 150 + "\nmore\n", "")

        self.assertEqual(agy.version(exe=["own-a"], run=run), "v" * 100)
        self.assertEqual(agy.version(exe=["own-a"], run=run), "v" * 100)
        self.assertEqual(len(asked), 1)
        self.assertIsNone(agy.version(exe=["own-b"], run=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "9", "")))

    def test_the_check_script_cannot_eat_itself_or_hang(self):
        """E67: the script comes on stdin, so agy gets none of it, and it has a time limit."""
        line = next(x for x in wsl.CHECK_SCRIPT.splitlines() if "agy_version=" in x)
        self.assertIn("</dev/null", line)
        self.assertIn("timeout 20", line)


class AgyInUbuntu(unittest.TestCase):
    def test_the_checks_version_names_the_program(self):
        """E67: an agy run in Ubuntu takes the version the readiness check saw, not agy.exe's."""
        state = {"ready": True, "distro": "Ubuntu-24.04", "home": "/home/u", "agy_version": "7.7.7"}
        runner = test_agy.Go("go")
        with support.temp_root() as root:
            _, result = runner.go(root, ctx=test_agy.context(root), spec_kw={"ubuntu": True}, ubuntu=state, exe=None,
                                  popen=test_agy.via_ubuntu(test_agy.fake_exe(root, "ok"), []))
        self.assertEqual((result.program, result.model_id), ("agy 7.7.7", None))


class DoNow(Base):
    def hooks(self, *tasks):
        class Source:
            name = "fake"

            def tasks(_self, ctx, cfg, now):
                return [Task(kind, kind, 5, band=2, target=target, app=target, phase="fake") for kind, target in tasks]

        return trigger.Hooks(sources=[Source()], registry=phases.Registry())

    def world(self, **kw):
        base = dict(online=lambda: True, last_activity=lambda ctx: None, gemini_read=lambda: None)
        base.update(kw)
        return trigger.World(**base)

    def test_a_start_that_fails_says_so_and_leaves_no_note(self):
        """E10: an OSError of the start is NotNow."""
        def broken(command):
            raise OSError("no")

        with self.assertRaises(reply.NotNow):
            reply.do_now(self.ctx, DEMO, self.hooks(("requests", "demo")), self.world(), now=NOW, spawn=broken)
        self.assertEqual(timeline.read(self.ctx, app="demo"), [])

    def test_a_lost_note_does_not_undo_the_start(self):
        """E10: once started it has started, whether or not the note could be written."""
        with mock.patch.object(reply, "_append", side_effect=OSError("full")):
            task = reply.do_now(self.ctx, DEMO, self.hooks(("requests", "demo")), self.world(), now=NOW,
                                spawn=self.started.append)
        self.assertEqual((task.kind, len(self.started)), ("requests", 1))

    def test_a_reply_starts_only_what_its_messages_queued(self):
        """E10: the user's answer of 2026-12-25: "it can only be that task", so no other task of the app is forced."""
        usage.save(self.ctx.state, Reading(Window(50.0, NOW + 7200), Window(10.0, NOW + 300000), NOW))
        reply.send(self.ctx, DEMO, "make it dark, right away", task={"kind": "project_change", "target": "demo"},
                   spawn=lambda command: None)

        def answer(ctx, spec, cfg, **kw):
            (spec.cwd / "reply.md").write_text("What I understood: x\nAnswer: none\nWhat will happen: y\n"
                                               "Outcome: confirm\nDo it now: yes\nRule: none\n", encoding="utf-8")
            return RunResult("20270115-080001-reply", "finished", NOW, NOW + 9, session_id="s")

        with mock.patch.object(api, "start_task") as start:
            reply.run(self.ctx, "demo", self.hooks(("execute", "demo")), self.world(claude_run=answer), lane_wait=0.0)
        start.assert_not_called()
        self.assertEqual(timeline.read(self.ctx, app="demo")[-1]["text"], "Nothing is queued for this.")


class ActivityOf(Base):
    def test_bad_times_are_left_out(self):
        """E13: a record that ended in the future or at no real time is not Last done."""
        rows = [{"app": "demo", "kind": "execute", "title": "x", "ended": bad} for bad in ("1", True, NOW + 60, None)]
        (self.ctx.state).mkdir(parents=True, exist_ok=True)
        (self.ctx.state / "runs.json").write_text(json.dumps(rows), encoding="utf-8")
        self.assertIsNone(api.activity(self.ctx, NOW, app="demo").last)


if __name__ == "__main__":
    unittest.main()
