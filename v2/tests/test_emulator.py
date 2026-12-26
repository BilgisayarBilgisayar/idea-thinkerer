"""The Android emulator (`engine\\emulator.py`) and what is set up around a run (`Hooks.around`; G6 brief, step 41).
v1's `EmulatorTests` of `test_buildenv.py` and the cases of the step run, ported. A fake `bash`: nothing starts Ubuntu."""
import support  # noqa: F401

import argparse
import contextlib
import subprocess
import unittest
from pathlib import Path

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import emulator, phases, trigger
from thinkerer.engine.decide import Task
from thinkerer.flows import form, registry
from thinkerer.store import files, runs


class Ubuntu:
    """In place of `wsl.bash`: keeps each script and answers with `out`."""

    def __init__(self, out="started=1\nstopped=1\n", raises=None):
        self.scripts, self.out, self.raises = [], out, raises

    def __call__(self, script, cfg, **_kw):
        self.scripts.append(script)
        if self.raises:
            raise self.raises
        return subprocess.CompletedProcess([], 0, self.out.encode(), b"")


class Scripts(unittest.TestCase):
    def test_the_scripts(self):
        """B009, Z26: the AVD is made when missing, the emulator starts under `timeout` without waiting for the boot, its log
        is in ~/.cache/idea-thinkerer; the stop script kills the emulator, adb's server and the forwarder."""
        start = emulator.start_script(40)
        for part in ("-avd thinkerer", "avdmanager -s create avd -n thinkerer", emulator.IMAGE, 'adb" start-server',
                     "setsid nohup timeout 2400 ", "-no-window", "/dev/kvm", "</dev/null &",
                     "$HOME/.cache/idea-thinkerer/emulator.log"):
            self.assertIn(part, start)
        self.assertNotIn("{", start.replace("${", "").replace("{ ", ""))
        self.assertNotIn("adb wait-for-device", start)
        for part in ("emu kill", "kill-server", "adbfwd.py", "-avd thinkerer"):
            self.assertIn(part, emulator.stop_script())
        self.assertIn("timeout 60 ", emulator.start_script(0))           # never no limit

    def test_start_and_stop(self):
        """B010: Ubuntu's answer says whether it started, why not and whether the AVD was made; no answer is "not started"."""
        self.assertEqual(emulator.start({}, 30, bash=Ubuntu("created=1\nstarted=1\n")), emulator.Started(True, "", True))
        self.assertEqual(emulator.start({}, 30, bash=Ubuntu("error=/dev/kvm can't be used\n")),
                         emulator.Started(False, "/dev/kvm can't be used", False))
        self.assertEqual(emulator.start({}, 30, bash=Ubuntu("")).why, "no answer from Ubuntu")
        for broken in (subprocess.TimeoutExpired("wsl", 180), OSError("gone")):
            got = emulator.start({}, 30, bash=Ubuntu(raises=broken))
            self.assertFalse(got.ok)
            self.assertTrue(got.why.startswith("Ubuntu didn't answer: "), got.why)
            self.assertFalse(emulator.stop({}, bash=Ubuntu(raises=broken)))
        self.assertTrue(emulator.stop({}, bash=Ubuntu("stopped=1\n")))
        self.assertFalse(emulator.stop({}, bash=Ubuntu("")))

    def test_it_is_stopped_after_the_run_even_when_it_fails(self):
        """S003: stopped after the run, also when the run raises; when not wanted nothing is started or stopped."""
        ubuntu = Ubuntu()
        with self.assertRaises(RuntimeError):
            with emulator.running({}, True, 30, bash=ubuntu) as got:
                self.assertTrue(got.ok)
                raise RuntimeError("the run broke")
        self.assertEqual(len(ubuntu.scripts), 2)
        self.assertIn("emu kill", ubuntu.scripts[1])
        ubuntu.scripts.clear()
        with emulator.running({}, False, 30, bash=ubuntu) as got:
            self.assertIsNone(got)
        self.assertEqual(ubuntu.scripts, [])

    def test_a_stop_that_fails_is_logged(self):
        """S003: what couldn't be stopped is said in the log; `timeout` ends it anyway."""
        with self.assertLogs("thinkerer", "WARNING"):
            with emulator.running({}, True, 30, bash=Ubuntu("started=1\n")):
                pass


class Base(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        (self.root / "state").mkdir()
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.work = self.root / "projects" / "tuner" / "work" / "a-tuner"
        self.work.mkdir(parents=True)
        files.write_json(self.work.parent.parent / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here"})
        files.write_json(self.work / "item.json", {"id": "a-tuner", "app": "tuner", "kind": "app"})


class ForARun(Base):
    def spec(self, wanted=True):
        return phases.RunSpec("execute", "p", self.work, ["Read"], "sonnet", None, [], [], "w", emulator=wanted)

    def test_an_emulator_that_does_not_start_stops_the_run(self):
        """S003: not started is a CantStart with the reason, and the emulator is stopped all the same."""
        ubuntu = Ubuntu("error=/dev/kvm can't be used\nstopped=1\n")
        with self.assertRaises(phases.CantStart) as raised:
            with form.emulator_for(self.ctx, self.spec(), bash=ubuntu):
                self.fail("the run started")
        self.assertEqual(str(raised.exception), "the Android emulator didn't start: /dev/kvm can't be used")
        self.assertIn("emu kill", ubuntu.scripts[1])

    def test_it_outlives_the_run_and_no_more(self):
        """B009: its minutes are the run's, the wrap-up's grace and five."""
        ubuntu = Ubuntu()
        with form.emulator_for(self.ctx, self.spec(), bash=ubuntu) as got:
            self.assertTrue(got.ok)
        self.assertIn(f"timeout {(45 + 5 + 5) * 60} ", ubuntu.scripts[0])
        self.assertEqual(len(ubuntu.scripts), 2)

    def test_a_run_that_does_not_want_it(self):
        """S003: nothing is started for a run whose spec doesn't ask."""
        ubuntu = Ubuntu()
        with form.emulator_for(self.ctx, self.spec(False), bash=ubuntu) as got:
            self.assertIsNone(got)
        self.assertEqual(ubuntu.scripts, [])
        self.assertIn(form.emulator_for, registry.hooks([]).around)


class Around(Base):
    def setUp(self):
        super().setUp()
        self.log = []

    @contextlib.contextmanager
    def wrap(self, tag, fail=False, leaving=False):
        self.log.append(("enter", tag))
        if fail:
            raise phases.CantStart(f"no {tag}")
        try:
            yield
        finally:
            self.log.append(("exit", tag))
            if leaving:
                raise OSError("could not stop")

    def phase(self, *, setup_fail=False, emulator_wanted=False):
        def setup(ctx, task):
            if setup_fail:
                raise phases.CantStart("no code")
            return phases.RunSetup(cwd=self.work, tools=["Read"], emulator=emulator_wanted)
        return phases.Phase(name="demo", flow="test", job=None, role="plan", cost_key="plan", setup=setup,
                            prompt=lambda ctx, t: "go", writable=lambda ctx, t: [], wrap_up_writable=lambda ctx, t: [],
                            settle=lambda ctx, t, r: phases.Settled(True), tries_key=lambda t: "demo:1")

    def run_one(self, around, *, run_fail=False, **more):
        reg = phases.Registry()
        reg.register(self.phase(**more))
        called = []

        def claude_run(ctx, spec, cfg, **_kw):
            called.append(spec)
            self.log.append("run")
            if run_fail:
                raise RuntimeError("boom")
            return phases.RunResult(run_id="20261227-000001-execute", stop="finished", started=support.NOW, ended=support.NOW + 1)

        task = Task("execute", "Tuner: demo", 1.0, band=9, app="tuner", work="a-tuner", phase="demo")
        world = trigger.World(find_claude=lambda: Path("claude.exe"), claude_run=claude_run, online=lambda: True,
                              last_activity=lambda ctx: None)
        waits = []
        records = trigger.run_task(self.ctx, task, argparse.Namespace(), trigger.Hooks(registry=reg, around=around), world,
                                   self.ctx.config, None, support.NOW, waits=waits)
        return called, waits, records

    def test_a_run_has_what_it_wants_around_it(self):
        """S003: entered in order right before the run and left in the other order, also when the run raises; the spec says
        whether it wants the emulator."""
        called, waits, records = self.run_one([lambda c, s: self.wrap(1), lambda c, s: self.wrap(2)], emulator_wanted=True)
        self.assertEqual(self.log, [("enter", 1), ("enter", 2), "run", ("exit", 2), ("exit", 1)])
        self.assertEqual((called[0].emulator, waits, records[0].ok), (True, [], True))
        self.log.clear()
        called, waits, records = self.run_one([lambda c, s: self.wrap(1)], run_fail=True)
        self.assertEqual(self.log, [("enter", 1), "run", ("exit", 1)])
        self.assertEqual((records[0].ok, runs.attempts(self.ctx)), (False, {"demo:1": 1}))

    def test_what_cannot_be_set_up_is_no_try(self):
        """S003: a CantStart from around or from the setup starts no run, leaves what was entered, counts no try and is shown
        for this task alone; the next run that starts clears it."""
        called, waits, records = self.run_one([lambda c, s: self.wrap(1), lambda c, s: self.wrap(2, fail=True)])
        self.assertEqual(self.log, [("enter", 1), ("enter", 2), ("exit", 1)])
        self.assertEqual((called, records, runs.attempts(self.ctx)), ([], [], {}))
        (wait,) = waits
        self.assertEqual((wait.one_task, wait.reasons[-1]), (True, "Tuner: demo: waits, no 2"))
        self.assertEqual(files.read_json(self.ctx.state / "env_checks.json", {})["no 2"]["check"], "around")
        self.log.clear()
        called, waits, _ = self.run_one([lambda c, s: self.wrap(1)], setup_fail=True)
        self.assertEqual((self.log, called, waits[0].one_task), ([], [], True))
        self.assertEqual(files.read_json(self.ctx.state / "env_checks.json", {})["no code"]["check"], "setup")
        self.run_one([lambda c, s: self.wrap(1)])
        self.assertFalse((self.ctx.state / "env_checks.json").exists())

    def test_an_agy_run_has_it_around_too(self):
        """S003: a Gemini run is set up the same way, and one that can't be starts none."""
        reg = phases.Registry()
        reg.register(self.phase())

        def agy_run(ctx, spec, cfg, **_kw):
            self.log.append("run")
            return phases.RunResult("20261227-000002-execute", "finished", support.NOW, support.NOW + 1, player="gemini")

        task = Task("execute", "Tuner: demo", 1.0, band=9, app="tuner", work="a-tuner", phase="demo", player="gemini")
        world = trigger.World(find_agy=lambda: "agy.exe", agy_run=agy_run, gemini_read=lambda: None, online=lambda: True,
                              last_activity=lambda ctx: None)
        for fail, want in ((False, [("enter", 1), "run", ("exit", 1)]), (True, [("enter", 1)])):
            self.log.clear()
            trigger.run_task(self.ctx, task, argparse.Namespace(),
                             trigger.Hooks(registry=reg, around=[lambda c, s, fail=fail: self.wrap(1, fail=fail)]), world,
                             self.ctx.config, None, support.NOW)
            self.assertEqual(self.log, want)

    def test_what_leaving_raises_does_not_change_the_result(self):
        """S003: a stop that raises is logged, the others are still left, and the run counts as it went."""
        with self.assertLogs("thinkerer", "ERROR"):
            _, waits, records = self.run_one([lambda c, s: self.wrap(1), lambda c, s: self.wrap(2, leaving=True)])
        self.assertEqual(self.log, [("enter", 1), ("enter", 2), "run", ("exit", 2), ("exit", 1)])
        self.assertEqual((waits, records[0].ok), ([], True))


if __name__ == "__main__":
    unittest.main()
