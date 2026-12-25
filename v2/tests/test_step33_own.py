"""The builder's tests of step 33: the corners the acceptance file leaves (G4 brief): odd values in records, streams and
ubuntu.json, Do it now's refusals, and what a reply may start. Nothing real starts."""
import support  # noqa: F401

import argparse
import contextlib
import io
import json
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import agy, api, claude, lanes, phases, trigger, usage, watch, wsl
from thinkerer.engine.decide import Task
from thinkerer.engine.phases import Phase, RunResult, RunSetup, RunSpec, Settled
from thinkerer.engine.queue import Queue
from thinkerer.engine.usage import Reading, Window
from thinkerer.flows import reply
from thinkerer.store import apps, runs, state, timeline

import test_agy  # noqa: E402  (its fake agy and its way into "Ubuntu")

NOW = support.NOW
HOUR = 3600
DEMO = lanes.Owner(app="demo")


def reading(five=50.0, left=3 * HOUR, seven=10.0, age=0.0):
    return Reading(Window(five, NOW + left), Window(seven, NOW + 84 * HOUR), NOW - age)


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

    def test_the_latest_id_of_one_side(self):
        """E67: Windows and Ubuntu have a Claude Code each; a record that doesn't say ran on Windows."""
        rows = [{"model": "sonnet", "model_id": "claude-u", "ubuntu": True}, {"model": "sonnet", "model_id": "claude-w"},
                {"model": "sonnet", "model_id": "claude-w2", "ubuntu": False}, {"model": "sonnet", "ubuntu": True}]
        self.ctx.state.mkdir(parents=True, exist_ok=True)
        for kept, wanted in ((rows, ("claude-u", "claude-w2", "claude-w2")), (rows[:2], ("claude-u", "claude-w", "claude-w")),
                             (rows[:1], ("claude-u", None, "claude-u")), (rows[1:], (None, "claude-w2", "claude-w2"))):
            (self.ctx.state / "runs.json").write_text(json.dumps(kept), encoding="utf-8")
            self.assertEqual(tuple(runs.latest_model_id(self.ctx, "sonnet", ubuntu=side) for side in (True, False, None)),
                             wanted)

    def test_a_program_with_a_long_version_is_kept(self):
        """E67: "agy" or "claude" and the version, cut to 100 characters, not dropped for the few too many; the name isn't
        said twice."""
        for length in (93, 94, 96, 97, 100):
            for name in ("agy", "claude"):
                found = runs.program(name, "9" * length)
                self.assertEqual(found, f"{name} {'9' * length}"[:100])
                self.assertEqual(runs.label(found), found)
        self.assertEqual(self.stream({"type": "system", "subtype": "init", "claude_code_version": "9" * 98}).program_name(),
                         "claude " + "9" * 93)
        self.assertEqual([runs.program("agy", v) for v in ("agy 1.6.4", "Agy 1.6.4", "agy-1.6.4", "agy", "1.6.4")],
                         ["agy 1.6.4", "Agy 1.6.4", "agy agy-1.6.4", "agy agy", "agy 1.6.4"])
        for bad in (None, "", 5, "a\nb", "9" * 101):
            self.assertIsNone(runs.program("agy", bad))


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

    def test_no_answer_is_asked_again(self):
        """E67: an agy that didn't answer once (busy, updating) isn't without a version for as long as the process lives."""
        answers = [subprocess.TimeoutExpired("agy", 20), OSError("busy"), subprocess.CompletedProcess([], 1, "1.6.4", ""),
                   subprocess.CompletedProcess([], 0, "", ""), subprocess.CompletedProcess([], 0, "1.6.4\n", "")]

        def run(cmd, **kw):
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        self.assertEqual([agy.version(exe=["own-c"], run=run) for _ in range(6)], [None] * 4 + ["1.6.4"] * 2)
        self.assertEqual(answers, [])

    def test_an_answer_is_of_the_way_it_was_asked(self):
        """E67: another `run` for the same program never gets the first one's answer."""
        for said in ("1.0", "2.0"):
            self.assertEqual(agy.version(exe=["own-d"], run=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, said, "")),
                             said)

    def test_agys_stream_may_name_the_model_beside_the_init(self):
        """E67: `init.model`, else the event's own `model`; a later init without one keeps it."""
        def named(*messages):
            spec = RunSpec(kind="execute", prompt="p", cwd=self.root, tools=["Read"], model="m", effort=None, writable=[],
                           wrap_up_writable=[], wrap_up_message="w")
            got = agy.AgyStream(self.ctx, spec, "20270115-000000-execute", NOW, io.StringIO(), watch.Watch(started=NOW),
                                threading.Lock())
            for message in messages:
                got.note({"event": "init", **message}, NOW)
            return got.model

        self.assertEqual(named({"model": "gemini-a"}), "gemini-a")
        self.assertEqual(named({"model": "gemini-a", "init": {"model": "gemini-b"}}), "gemini-b")
        self.assertEqual(named({"model": "gemini-a", "init": {}}, {}), "gemini-a")
        self.assertIsNone(named({"model": 5}))

    def test_the_check_script_cannot_eat_itself_or_hang(self):
        """E67: the script comes on stdin, so agy gets none of it, and it has a time limit."""
        line = next(x for x in wsl.CHECK_SCRIPT.splitlines() if "agy_version=" in x)
        self.assertIn("</dev/null", line)
        self.assertIn("timeout 20", line)


class AgyInUbuntu(unittest.TestCase):
    def test_the_checks_version_names_the_program(self):
        """E67: an agy run in Ubuntu takes the version the readiness check saw, not agy.exe's; one that says "agy" itself
        doesn't get it twice, and one of the 100 characters the check keeps isn't dropped."""
        runner = test_agy.Go("go")
        for said, program in (("7.7.7", "agy 7.7.7"), ("agy 7.7.7", "agy 7.7.7"), ("7" * 100, "agy " + "7" * 96)):
            state = {"ready": True, "distro": "Ubuntu-24.04", "home": "/home/u", "agy_version": said}
            with self.subTest(said), support.temp_root() as root:
                _, result = runner.go(root, ctx=test_agy.context(root), spec_kw={"ubuntu": True}, ubuntu=state, exe=None,
                                      popen=test_agy.via_ubuntu(test_agy.fake_exe(root, "ok"), []))
                self.assertEqual((result.program, result.model_id), (program, None))


class DoNow(Base):
    def setUp(self):
        super().setUp()
        usage.save(self.ctx.state, reading())

    def hooks(self, *tasks):
        class Source:
            name = "fake"

            def tasks(_self, ctx, cfg, now):
                return [Task(kind, kind, 5, band=2, target=target, app=target, phase="fake") for kind, target in tasks]

        reg = phases.Registry()
        reg.register(Phase("fake", "fake", None, "change", "change", setup=lambda c, t: RunSetup(cwd=self.root, tools=["Read"]),
                           prompt=lambda c, t: "p", writable=lambda c, t: [], wrap_up_writable=lambda c, t: [],
                           settle=lambda c, t, r: Settled(True), tries_key=lambda t: f"change:{t.target}"))
        return trigger.Hooks(sources=[Source()], registry=reg)

    def world(self, **kw):
        base = dict(online=lambda: True, last_activity=lambda ctx: None, gemini_read=lambda: None)
        base.update(kw)
        return trigger.World(**base)

    def test_a_start_that_fails_says_so_and_leaves_no_note(self):
        """E10: an OSError of the start is NotNow, with its own sentence."""
        def broken(command):
            self.started.append(command)
            raise OSError("no")

        with self.assertRaises(reply.NotNow) as caught, self.assertLogs("thinkerer", "WARNING"):
            reply.do_now(self.ctx, DEMO, self.hooks(("requests", "demo")), self.world(), now=NOW, spawn=broken)
        self.assertEqual(str(caught.exception), "It couldn't be started; it comes in the next idle session.")
        self.assertEqual(len(self.started), 1)
        self.assertEqual(timeline.read(self.ctx, app="demo"), [])

    def test_a_lost_note_does_not_undo_the_start(self):
        """E10: once started it has started, whether or not the note could be written."""
        with mock.patch.object(reply, "_append", side_effect=OSError("full")):
            task = reply.do_now(self.ctx, DEMO, self.hooks(("requests", "demo")), self.world(), now=NOW,
                                spawn=self.started.append)
        self.assertEqual((task.kind, len(self.started)), ("requests", 1))

    def press(self, saved=None, **world):
        """Do it now with this usage reading saved (None: none at all): NotNow's sentence, None when it started."""
        (self.ctx.state / "usage.json").unlink(missing_ok=True)
        if saved is not None:
            usage.save(self.ctx.state, saved)
        self.started.clear()
        try:
            reply.do_now(self.ctx, DEMO, self.hooks(("requests", "demo")), self.world(**world), now=NOW,
                         spawn=self.started.append)
        except reply.NotNow as err:
            self.assertEqual(self.started, [])
            return str(err)
        self.assertEqual(len(self.started), 1)
        return None

    def forced_pass(self, **world):
        """How many runs the pass that Do it now starts makes, with nothing real in it."""
        ran = []

        def run(ctx, spec, cfg, **kw):
            ran.append(spec)
            return RunResult(f"20270115-08000{len(ran)}-change", "finished", NOW, NOW + 9, usage_before=50.0,
                             usage_after=51.0, session_id="s")

        quiet = dict(claude_run=run, ubuntu=lambda ctx, now: {"ready": True}, find_claude=lambda: Path(sys.executable),
                     heartbeat_problem=lambda ctx: None, find_agy=lambda: None, ubuntu_cached=lambda ctx: {},
                     spawn=lambda ctx: None, start_reply=lambda ctx, target: None)
        args = argparse.Namespace(dry_run=False, force=True, only="requests", target="demo", soon="ui")
        with contextlib.redirect_stdout(io.StringIO()):
            trigger.run(self.ctx, args, self.hooks(("requests", "demo")), self.world(**{**quiet, **world}))
        return len(ran)

    def test_it_agrees_with_the_pass_it_starts(self):
        """E10: what a forced pass would skip is refused with the reason, and what it gives way on (the spend zone, your
        activity, the weekly pace, the cap of a window of its own) is started."""
        active = dict(last_activity=lambda ctx: NOW - 5)
        fresh = dict(probe=lambda ctx: (reading(), ""))
        for name, saved, world, why in (
                ("hours before the spend zone", reading(), {}, None),
                ("you are active", reading(), active, None),
                ("above the weekly pace", reading(seven=60.0), {}, None),
                ("an old reading is looked at again", reading(age=2 * HOUR), fresh, None),
                ("your new window is looked at", reading(left=-HOUR), {**active, **fresh}, None),
                ("offline", reading(), dict(online=lambda: False), "there is no internet connection"),
                ("the wrap-up point", reading(five=85.0), {},
                 "5-hour usage is 85%, at or above the wrap-up point (85%)"),
                ("no room for it", reading(five=82.0), {},
                 "it takes about 5% of a 5-hour window, and less than that is left before runs stop"),
                ("the weekly ceiling", reading(seven=98.0), {}, "7-day usage is 98%, at or above the ceiling (98%)"),
                ("the window ends", reading(left=11 * 60), {},
                 "the 5-hour window resets in 11 min, too close to start a run"),
                ("no window", reading(left=-HOUR), {}, "no active 5-hour window (idle runs never start one)"),
                ("no reading", None, {}, "no active 5-hour window (idle runs never start one)")):
            with self.subTest(name):
                before = len(timeline.read(self.ctx, app="demo"))
                got = self.press(saved, **world)
                self.assertEqual(got, None if why is None else f"It can't start now: {why}. It stays queued.")
                notes = [e["text"] for e in timeline.read(self.ctx, app="demo")[before:]]
                self.assertEqual(notes, ["Doing it now, as you asked."] if why is None else [])
                self.assertEqual(self.forced_pass(**world) > 0, why is None)

    def test_run_now_and_a_window_of_its_own(self):
        """E10: neither changes what a forced pass does: Run now never lifts the wrap-up point, and the lower cap of a
        window idle runs started doesn't hold it."""
        state.remember_own_window(self.ctx, NOW + 3 * HOUR, NOW)
        self.assertIsNone(self.press(reading(five=70.0)))
        state.set_run_now(self.ctx, NOW + 3 * HOUR, NOW)
        self.assertIsNone(self.press(reading()))
        self.assertIn("wrap-up point", self.press(reading(five=85.0)) or "")

    def test_a_job_of_gemini_needs_no_window_of_claude(self):
        """E10: it left Claude's gates when it was given to its player; it still needs the internet."""
        job = Task("requests", "requests", 5, band=2, target="demo", app="demo", phase="fake", player="gemini")
        with mock.patch.object(api, "queue", return_value=Queue([job], [], [])):
            self.assertIsNone(self.press(None))
            self.assertIsNone(self.press(reading(five=95.0, seven=99.0)))
            self.assertIn("no internet", self.press(None, online=lambda: False) or "")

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
