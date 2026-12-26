"""Acceptance tests of step 41 (G6 brief, recipe 1.6): what it becomes, and the emulator.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import argparse
import contextlib
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace

if not (support.CODE / "steps" / "41-report.md").exists():
    raise unittest.SkipTest("step 41 isn't built yet (no v2\\steps\\41-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import emulator, phases, trigger  # noqa: E402
from thinkerer.engine.decide import Task  # noqa: E402
from thinkerer.flows import form, registry, rules  # noqa: E402
from thinkerer.store import files, journal, runs  # noqa: E402
from thinkerer.store import work as work_store  # noqa: E402


class Ubuntu:
    """In place of `wsl.bash`: keeps each script and answers with `out`."""

    def __init__(self, out="started=1\nstopped=1\n", raises=None):
        self.scripts, self.out, self.raises = [], out, raises

    def __call__(self, script, cfg, **_kw):
        self.scripts.append(script)
        if self.raises:
            raise self.raises
        return subprocess.CompletedProcess([], 0, self.out.encode(), b"")


class Base(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.work = self.root / "projects" / "tuner" / "work" / "a-tuner"
        self.work.mkdir(parents=True)
        files.write_json(self.work.parent.parent / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here"})
        files.write_json(self.work / "item.json", {"id": "a-tuner", "app": "tuner", "kind": "app"})


class Forms(Base):
    def test_the_chosen_forms(self):
        """B001, B002: the forms of form.json in its order, unknown names and repeats dropped; anything unusable is a page."""
        self.assertEqual(form.chosen(self.work), ["page"])
        for bad in ("{not json", "[]", '{"chosen": "android"}', '{"chosen": []}', '{"chosen": ["ios", 3, null]}'):
            files.write_text(self.work / "form.json", bad)
            self.assertEqual(form.chosen(self.work), ["page"], bad)
        files.write_json(self.work / "form.json", {"chosen": ["windows", "ios", "page", "windows", "android"]})
        self.assertEqual(form.chosen(self.work), ["windows", "page", "android"])
        self.assertEqual(form.builds(["page", "windows", "android"]), ["android", "windows"])

    def test_the_hosts_are_the_rules_own(self):
        """R002, R003: both lists together are `rules.BUILD_HOSTS`; they come with the package downloads only."""
        self.assertEqual([*form.HOSTS["android"], *form.HOSTS["windows"]], rules.BUILD_HOSTS)
        eff = rules.effective(self.ctx, "tuner", "a-tuner")
        eff.values.update(internet="packages")
        got = form.network(eff, ["android"])["allowedDomains"]
        self.assertTrue({"maven.google.com", "localhost"} <= set(got))
        self.assertNotIn("api.nuget.org", got)
        self.assertNotIn("localhost", form.network(eff, ["windows"])["allowedDomains"])
        eff.values.update(internet="none")
        self.assertEqual(form.network(eff, ["android", "windows"]), {"allowedDomains": ["localhost"], "strictAllowlist": True})

    def test_a_page_gets_nothing_and_a_build_its_scripts(self):
        """B003, B004: no folder for a page; for a build files that bash reads, with LF line ends."""
        code = self.work / "app"
        code.mkdir()
        self.assertEqual(form.prepare(self.work, code, ["page"]), "")
        self.assertFalse((self.work / ".build-env").exists())
        path = form.prepare(self.work, code, ["android"])
        self.assertTrue(path.startswith("/mnt/") and path.endswith("/env.sh"), path)
        for name in ("env.sh", "bin/adb", "bin/emulator-ready"):
            self.assertNotIn(b"\r", (self.work / ".build-env" / name).read_bytes(), name)

    def test_the_pick_is_the_users_and_can_be_taken_back(self):
        """B041, B070: kept in a fixed order beside Claude's own pick; nothing known writes nothing; after the plan it is refused."""
        files.write_text(self.work / "FORM.md", "# What you get: Tuner\n\nPick: page\n")
        files.write_json(self.work / "form.json", {"chosen": ["page"]})
        self.assertEqual(form.choose(self.ctx, "tuner", "a-tuner", ["ios"]), [])
        self.assertEqual(form.choose(self.ctx, "tuner", "a-tuner", ["android", "page"]), ["page", "android"])
        self.assertEqual(files.read_json(self.work / "form.json", {})["claude_picked"], ["page"])
        self.assertEqual(form.text(["page", "android"]), "A page on this PC, An Android app (.apk)")
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.assertEqual(form.chosen(self.work), ["page"])
        files.write_text(self.work / "PLAN.md", "# Plan\n")
        with self.assertRaises(work_store.WorkError):
            form.choose(self.ctx, "tuner", "a-tuner", ["android"])

    def test_a_form_run_without_a_pick_is_put_back(self):
        """S031: the file must have changed, name a pick, and come from a run that wasn't cut short."""
        path = self.work / "FORM.md"
        before = "# What you get\n\nPick: page\n"
        for text, ok, want in (("Pick: android\n", True, True), ("Pick: android\n", False, False), ("no pick", True, False),
                               (before, True, False)):
            files.write_text(path, text)
            self.assertIs(form.settle(self.work, before, ok), want, text)
            self.assertEqual(files.read_text(path), text if want else before)
        files.write_text(path, "no pick")
        self.assertFalse(form.settle(self.work, None, True))
        self.assertFalse(path.exists())


class Emulator(Base):
    def test_it_is_started_and_always_stopped(self):
        """B009, B010, S003: started for a run that wants it, stopped after it, also when the run raises."""
        ubuntu = Ubuntu()
        with contextlib.suppress(RuntimeError), emulator.running({}, True, 50, bash=ubuntu) as got:
            self.assertTrue(got.ok)
            raise RuntimeError
        self.assertEqual(len(ubuntu.scripts), 2)
        with emulator.running({}, False, 50, bash=ubuntu) as got:
            self.assertIsNone(got)
        self.assertEqual(len(ubuntu.scripts), 2)

    def test_it_says_why_not(self):
        """B010: an error line, or an Ubuntu that doesn't answer, means not started."""
        got = emulator.start({}, 50, bash=Ubuntu("error=/dev/kvm can't be used\n"))
        self.assertEqual((got.ok, got.why), (False, "/dev/kvm can't be used"))
        self.assertFalse(emulator.start({}, 50, bash=Ubuntu(raises=OSError("gone"))).ok)
        self.assertFalse(emulator.stop({}, bash=Ubuntu(raises=OSError("gone"))))

    def test_it_ends_by_itself(self):
        """B009: `timeout` holds the emulator to the run's minutes, so a killed pass leaves none behind for good."""
        self.assertIn("timeout", emulator.start_script(50))
        self.assertIn("-avd", emulator.start_script(50))


class Around(Base):
    def test_what_is_set_up_is_taken_down_in_the_other_order(self):
        """`Hooks.around`: entered in order, left in reverse, also when the run raises; a CantStart from around or setup starts no run and is no try."""
        self.assertTrue(issubclass(phases.CantStart, Exception))
        self.assertEqual(list(trigger.Hooks().around), [])
        self.assertIn("emulator_for", [getattr(fn, "__name__", "") for fn in registry.hooks([]).around])
        log = []

        @contextlib.contextmanager
        def wrap(tag, fail=False):
            log.append(("enter", tag))
            if fail:
                raise phases.CantStart(f"no {tag}")
            try:
                yield
            finally:
                log.append(("exit", tag))

        def run_with(around, *, setup_fail=False, run_fail=False):
            reg = phases.Registry()
            reg.register(phases.Phase(
                name="demo", flow="test", job=None, role="plan", cost_key="plan",
                setup=lambda ctx, t: (_ for _ in ()).throw(phases.CantStart("no code")) if setup_fail
                else phases.RunSetup(cwd=self.work, tools=["Read"]),
                prompt=lambda ctx, t: "go", writable=lambda ctx, t: [], wrap_up_writable=lambda ctx, t: [],
                settle=lambda ctx, t, r: phases.Settled(True), tries_key=lambda t: "demo:1"))
            called = []

            def claude_run(ctx, spec, cfg, **_kw):
                called.append(1)
                log.append("run")
                if run_fail:
                    raise RuntimeError("boom")
                return phases.RunResult(run_id="20261227-000001-execute", stop="finished",
                                        started=support.NOW, ended=support.NOW + 1)

            waits = []
            task = Task("execute", "Tuner: demo", 1.0, band=9, app="tuner", work="a-tuner", phase="demo")
            world = trigger.World(find_claude=lambda: Path("claude.exe"), claude_run=claude_run,
                                  online=lambda: True, last_activity=lambda ctx: None)
            trigger.run_task(self.ctx, task, argparse.Namespace(), trigger.Hooks(registry=reg, around=around),
                             world, self.ctx.config, None, support.NOW, waits=waits)
            return called, waits

        log.clear()
        called, waits = run_with([lambda c, s: wrap(1), lambda c, s: wrap(2)])
        self.assertEqual((log, called, waits), ([("enter", 1), ("enter", 2), "run", ("exit", 2), ("exit", 1)], [1], []))
        log.clear()
        run_with([lambda c, s: wrap(1), lambda c, s: wrap(2)], run_fail=True)
        self.assertEqual(log, [("enter", 1), ("enter", 2), "run", ("exit", 2), ("exit", 1)])
        runs.set_tries(self.ctx, "demo:1", 0)
        log.clear()
        called, waits = run_with([lambda c, s: wrap(1), lambda c, s: wrap(2, fail=True)])
        self.assertEqual((log, called), ([("enter", 1), ("enter", 2), ("exit", 1)], []))
        self.assertEqual((len(waits), waits[0].one_task, runs.attempts(self.ctx)), (1, True, {}))
        log.clear()
        called, waits = run_with([lambda c, s: wrap(1)], setup_fail=True)
        self.assertEqual((log, called), ([], []))
        self.assertEqual((len(waits), waits[0].one_task, runs.attempts(self.ctx)), (1, True, {}))

    def test_only_a_run_that_wants_it_gets_it(self):
        """`RunSpec.emulator`: false unless a phase's setup says so."""
        fields = {name: spec.default for name, spec in phases.RunSpec.__dataclass_fields__.items()}
        self.assertIs(fields["emulator"], False)
        self.assertIs(phases.RunSetup.__dataclass_fields__["emulator"].default, False)
        with form.emulator_for(self.ctx, SimpleNamespace(emulator=False, meta={})) as got:
            self.assertIsNone(got)


if __name__ == "__main__":
    unittest.main()
