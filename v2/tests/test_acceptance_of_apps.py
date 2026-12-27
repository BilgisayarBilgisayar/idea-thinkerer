"""Step 117: an app's acceptance tests (`flows\\acceptance.py`), their trial, seal and check. Made-up files only;
nothing starts Ubuntu: a fake `bash` answers behind the mark the gate asks for.
"""
import support  # noqa: F401

import argparse
import os
import re
import subprocess
import unittest
from dataclasses import replace
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import agy, phases, queue, trigger
from thinkerer.engine.decide import Task
from thinkerer.engine.phases import RunResult
from thinkerer.flows import acceptance, briefs, build, checks, gates, reads, work_runs
from thinkerer.store import files, ideas, plans, runs
from thinkerer.store import work as work_store

NOW = support.NOW
CUT = "wrap-up: quota"
RUN = "python3 -m pytest -q {files}"
PLAN = """# Plan: Tuner

## Language
Python: a small tool.

## Build facts
- Test command: `python3 -m pytest -q`
- Checker: `python3 -m mypy --strict src`
- Start: none: a library

## Promises
- P1: It shows the note.
- P2: It keeps a log.
- P3: It looks calm. (judged by the user)

## Conventions
Plain.

## Step 01: The store
- **Makes:** `store.py`
- **Needs:** none

## Step 02: The page
- **Makes:** `page.py`
- **Needs:** none

## Brief groups
- Steps 01-02: one area
"""
PROGRESS = """# Progress: Tuner
State: ACTIVE

## Steps
- [ ] 01 The store: store.py (about 5% of a window)
- [ ] 02 The page: page.py (about 5% of a window)
"""
SECTION = ("\n## Step {n:02d}: x\n### Goal\nx\n### Files\nx\n### Interfaces\nx\n### Behaviour\nx\n### Tests\nx\n"
           "### Silent questions\n" + "".join(f"- {q}: n/a\n" for q in briefs.QUESTIONS) + "### Not in this step\nx\n")
BRIEF_TEXT = "# Brief\nRecipe 1.6\n" + SECTION.format(n=1) + SECTION.format(n=2)
BRIEF = "steps/01-02-brief.md"
CHECKED = "\n## Checked by Gemini (2026-12-27)\n- Nothing to change.\n\n## Questions for the user\nnone\n"


class Sandbox:
    """In place of `wsl.bash`: `answer(script)` gives the exit code and the output."""

    def __init__(self, answer=lambda script: (0, "1 passed in 0.1s")):
        self.answer, self.scripts = answer, []

    def __call__(self, script, cfg, *, timeout=120, **_kw):
        self.scripts.append(script)
        code, out = self.answer(script)
        marker = re.search(r"printf '\\n%s %s\\n' ([0-9a-f]{32})", script)[1]
        return subprocess.CompletedProcess([], 0, f"{out}\n{marker} {code}\n".encode(), b"")


def good_and_new(script):
    """Fails on the untouched copy, passes on the throwaway version."""
    return (1, "1 failed in 0.1s") if "/.trial/before" in script else (0, "1 passed in 0.1s")


class Base(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.records = self.root / "projects" / "tuner"
        self.folder = self.records / "work" / "a-tuner"
        self.tests = self.folder / "steps" / "acceptance"
        self.code = self.folder / "app"
        self.code.mkdir(parents=True)
        (self.root / "state").mkdir()
        files.write_json(self.records / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here"})
        files.write_text(self.records / "proposals" / "a-tuner.md", "# Tuner\nStatus: APPROVED\nPriority:\n\nx\n")
        files.write_json(self.folder / "item.json",
                         {"id": "a-tuner", "app": "tuner", "kind": "app", "created": NOW, "last_run": None})
        files.write_json(self.folder / "form.json", {"chosen": ["page"]})
        files.write_text(self.folder / "PLAN.md", PLAN)
        files.write_text(self.folder / "PROGRESS.md", PROGRESS)
        files.write_text(self.folder / BRIEF, BRIEF_TEXT)
        (self.root / "ideas").mkdir()
        ideas.add_decisions(self.ctx, [{"proposal": "a-tuner.md", "title": "Tuner", "from": "PROPOSED",
                                        "to": "APPROVED", "at": NOW, "learned": False}])

    def manifest(self, *entries, run=RUN, write=True):
        listed = list(entries) or [self.entry("one.py", 1), self.entry("two.py", 2)]
        for entry in listed:
            if write:
                files.write_text(self.tests / entry["file"], f"# {entry['file']}\n")
        files.write_json(self.tests / "MANIFEST.json", {"tests": listed, "run": run})

    def entry(self, name, step, **more):
        return {"file": name, "step": step, "promises": [], "target": f"tests/acceptance/test_{name}", **more}

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def item(self):
        return self.work().item

    def set_item(self, **changes):
        work_store.update_item(self.ctx, "tuner", "a-tuner", changes)

    def data(self):
        return acceptance.listed(self.folder)

    def group(self):
        return briefs.next_group(self.work())

    def start(self, part, player="claude"):
        task = part(self.ctx, self.ctx.config, self.work())
        self.assertIsInstance(task, Task)
        task.player = player
        task.data["ubuntu"] = True
        phase = phases.REGISTRY.get(task.phase)
        spec = phases.build_spec(self.ctx, phase, task, failures=0)
        return task, phase, spec

    def result(self, stop="finished", player="claude"):
        return RunResult(run_id="r1", stop=stop, started=NOW, ended=NOW + 9, player=player)

    def trial(self, answer=good_and_new, stop="finished"):
        task, _phase, _spec = self.start(acceptance.trial_part)
        files.write_text(self.folder / ".trial" / "code" / "store.py", "x\n")
        box = Sandbox(answer)
        return acceptance._settle(self.ctx, task, self.result(stop), bash=box), box

    def seal(self):
        return acceptance.seal(self.ctx, self.work())


class Listed(Base):
    def test_a_list_of_the_wrong_shape_is_none(self):
        """E45: a step that is a bool, a target that is no text, no run command."""
        self.manifest()
        self.assertEqual(len(self.data()["tests"]), 2)
        for data in ([1], {"tests": [self.entry("one.py", True)], "run": RUN}, {"tests": [], "run": 3},
                     {"tests": [self.entry("one.py", 1, target=None)], "run": RUN}):
            files.write_json(self.tests / "MANIFEST.json", data)
            self.assertEqual(self.data(), {}, data)
            self.assertTrue(acceptance.problems(self.ctx, self.work(), self.group()))


class Problems(Base):
    def found(self):
        return acceptance.problems(self.ctx, self.work(), self.group())

    def test_the_run_begins_with_the_plans_runner(self):
        for run, good in ((RUN, True), ("python3 -m pytest {files}", True), ("python3 run.py {files}", False),
                          ("python3 -m unittest {files}", False), ("python3 -m pytest -q", False)):
            self.manifest(run=run)
            self.assertEqual(not self.found(), good, run)

    def test_the_apps_own_file_and_a_git_folder(self):
        """E45: a test is never written over a file that was there, nor into git's folder."""
        files.write_text(self.code / "tests" / "acceptance" / "test_one.py", "mine\n")
        self.manifest()
        self.assertIn("is there already", " ".join(self.found()))
        for target in (".git/hooks/pre-commit", "a/.GIT./config"):
            self.manifest(self.entry("one.py", 1, target=target), self.entry("two.py", 2))
            self.assertTrue(self.found(), target)

    def test_nothing_to_try(self):
        """E45: a step the brief marks needs no test; without any test left, no list either."""
        self.manifest(self.entry("one.py", 1))
        self.assertIn("step 02", " ".join(self.found()))
        files.write_text(self.folder / BRIEF, BRIEF_TEXT + "nothing to try: only words\n")
        self.assertEqual(self.found(), [])
        files.unlink(self.tests / "MANIFEST.json")
        files.write_text(self.folder / BRIEF, "# Brief\n## Step 01: a\nNothing to try: x\n## Step 02: b\n"
                                              "- **Nothing to try:** y\n")
        self.assertEqual(self.found(), [])

    def test_a_brief_without_its_tests_is_sent_back(self):
        """E45: the brief's own list holds it, and only for a plan that names a test command."""
        self.assertIn("MANIFEST.json", " ".join(briefs.problems(self.ctx, self.work(), self.group())))
        files.write_text(self.folder / "PLAN.md", PLAN.replace("- Test command: `python3 -m pytest -q`\n", ""))
        self.assertEqual(briefs.problems(self.ctx, self.work(), self.group()), [])


class BriefRun(Base):
    def setUp(self):
        super().setUp()
        files.unlink(self.folder / BRIEF)

    def run_brief(self, write=None, stop="finished"):
        task, phase, spec = self.start(briefs.brief_part)
        files.write_text(self.folder / "steps" / str(task.data["brief"]), BRIEF_TEXT)
        if write:
            write()
        return phase.settle(self.ctx, task, self.result(stop)), spec

    def test_it_writes_the_tests_beside_the_brief(self):
        """E45: the prompt asks for them, the run may write them, and they are no protected file for it."""
        got, spec = self.run_brief(self.manifest)
        self.assertTrue(got.ok, got.note)
        folder = str(self.tests / "*")
        self.assertIn(folder, spec.writable)
        self.assertNotIn(folder, spec.protected)
        for word in ("MANIFEST.json", "python3 -m pytest -q", "nothing to try:"):
            self.assertIn(word, spec.prompt)

    def test_a_list_that_was_broken_before_the_run(self):
        files.write_text(self.tests / "MANIFEST.json", '["x"]')
        got, _spec = self.run_brief(self.manifest)
        self.assertTrue(got.ok, got.note)

    def test_without_them_it_goes_back(self):
        got, _spec = self.run_brief()
        self.assertFalse(got.ok)
        self.assertIn("MANIFEST.json", self.item()["problems"]["brief-01"][0])

    def test_the_hashes_are_the_programs(self):
        """E45: a hash or a mark the run writes into the list is dropped."""
        self.run_brief(lambda: self.manifest(self.entry("one.py", 1, sha256="0" * 64, activated="x"),
                                             self.entry("two.py", 2)))
        self.assertNotIn("sha256", self.data()["tests"][0])
        self.assertNotIn("activated", self.data()["tests"][0])

    def test_an_earlier_groups_sealed_test_stays(self):
        """E45: changed or taken out of the list by a later brief, it is put back as it was."""
        files.write_text(self.folder / "PROGRESS.md", PROGRESS.replace("[ ] 01", "[x] 01"))
        self.manifest(self.entry("one.py", 1))
        data = self.data()
        data["tests"][0]["sha256"] = acceptance.digest(self.tests / "one.py")
        files.write_json(self.tests / "MANIFEST.json", data)

        def rewrite():
            files.write_text(self.tests / "one.py", "assert True\n")
            files.write_text(self.tests / "two.py", "# two\n")
            files.write_json(self.tests / "MANIFEST.json", {"tests": [self.entry("two.py", 2)], "run": RUN})

        got, _spec = self.run_brief(rewrite)
        self.assertTrue(got.ok, got.note)
        self.assertIn("put back", got.note)
        self.assertEqual(files.read_text(self.tests / "one.py"), "# one.py\n")
        self.assertEqual([t["file"] for t in self.data()["tests"]], ["one.py", "two.py"])
        self.assertTrue(self.data()["tests"][0]["sha256"])


class Trial(Base):
    def setUp(self):
        super().setUp()
        self.manifest()

    def test_its_spec(self):
        """E86: the fast model, no network, one folder, a copy without git and caches, and the tests closed."""
        files.write_text(self.code / "store.py", "x\n")
        files.write_text(self.code / ".git" / "HEAD", "ref\n")
        files.write_text(self.code / "__pycache__" / "a.pyc", "x")
        files.write_text(self.folder / ".trial" / "code" / "left.py", "from a crash\n")
        task, phase, spec = self.start(acceptance.trial_part)
        copy = self.folder / ".trial" / "code"
        self.assertEqual(spec.cwd, copy)
        self.assertEqual(sorted(p.name for p in copy.iterdir()), ["store.py"])
        self.assertEqual((spec.model, spec.effort, spec.network["allowedDomains"]), ("sonnet", "medium", []))
        self.assertEqual(spec.writable, [str(copy / "*")])
        self.assertIn(str(self.tests / "*"), spec.protected)
        self.assertTrue(any("steps/acceptance" in rule for rule in spec.deny), spec.deny)
        self.assertIn("Recipe 1.6", spec.prompt)
        self.assertNotIn("one.py", spec.prompt)
        self.assertNotIn("{{", spec.prompt)
        self.assertIsNone(reads.guard(self.ctx, spec))
        self.assertEqual(task.cost, self.ctx.config["costs"]["trial"])

    def test_a_strict_apps_data_never_gets_there(self):
        """RECIPE 21.4: no run starts on the work while its code folder holds a file of the user's, the throwaway copy of it
        included; for the runs that are given the work's folder a rule names the copy too."""
        files.write_json(self.records / "rules.json", {"rules": {"privacy": "strict", "never_read": ["raw/one.mat"]}})
        files.write_text(self.code / "store.py", "x\n")
        task, _phase, spec = self.start(acceptance.trial_part)
        self.assertIsNone(reads.guard(self.ctx, spec))
        files.write_text(self.code / "raw" / "one.mat", "made up\n")
        with self.assertRaisesRegex(work_runs.NotNow, "is strict"):       # before anything of it is copied
            self.start(acceptance.trial_part)
        self.assertFalse((self.folder / ".trial" / "code" / "raw").exists())
        rules = reads.run_deny(self.ctx, "tuner", "a-tuner", commands=False, folders=[self.folder])
        self.assertTrue(any(".trial/code/raw/one.mat" in rule for rule in rules), rules)

    def test_an_app_that_needs_the_internet_to_be_built(self):
        """RECIPE 20.5: the throwaway version has none, so there is no trial, and the check of the brief says why."""
        for form in ("android", "windows"):
            files.write_json(self.folder / "form.json", {"chosen": [form]})
            self.assertIsNone(acceptance.trial_part(self.ctx, self.ctx.config, self.work()))
            self.assertIn("without the internet", acceptance.check_note(self.ctx, self.work(), 1, False))

    def test_the_copys_links_and_its_tests_place(self):
        """What Ubuntu copies fails when either `tar` does, and the tests run where the original lies: its installed programs
        name that place."""
        link = self.code / ".venv" / "bin" / "python3"
        support.ubuntu_link(link, "/usr/bin/python3")
        box = Sandbox(lambda script: (0, ""))
        acceptance._copy(self.ctx, self.code, self.folder / ".trial" / "x", bash=box)
        self.assertRegex(box.scripts[0], r"(?s)^\(set -o pipefail; .*\| tar -xf - .*\) </dev/null 2>&1 \| tail")
        with self.assertRaises(OSError):
            acceptance._copy(self.ctx, self.code, self.folder / ".trial" / "y", bash=Sandbox(lambda script: (2, "")))
        link.unlink()
        _done, box = self.trial()
        at = gates.wsl.to_linux(self.code)
        self.assertTrue(box.scripts)
        for script in box.scripts:
            self.assertRegex(script, rf"--bind \S+/\.trial/\w+ {re.escape(at)} ")

    @unittest.skipUnless(os.name == "nt", "Windows' marks")
    def test_an_app_with_a_python_environment(self):
        """The user on 2026-12-27: no guard may stop ordinary work. Every Python and web app has links and odd files in its
        installed packages; its build runs, Gemini's too, and the talk about it go on, strict or not."""
        self.manifest()
        files.write_text(self.code / "store.py", "x\n")
        support.python_environment(self.code)
        for strict in (False, True):
            told = {"privacy": "strict", "allow_gemini": True, "gemini_checks": True, "never_read": ["*.mat"]} if strict else {}
            files.write_json(self.records / "rules.json", {"rules": told})
            for player in ("claude", "gemini"):
                with self.subTest(strict=strict, player=player), \
                        mock.patch.object(gates, "marked", return_value=gates.Ran(0, "")) as ubuntu:
                    _task, _phase, trial = self.start(acceptance.trial_part, player)
                    links = ubuntu.call_args[0][1]
                    ready = work_runs.setup(self.ctx, _task, commands=True)
                    step = replace(trial, cwd=ready.cwd, add_dirs=ready.add_dirs, deny=ready.deny, writable=[str(self.code / "*")])
                    for spec in (trial, step):
                        spec = replace(spec, meta={**spec.meta, "player": player})
                        self.assertIsNone(reads.guard(self.ctx, spec))
                        agy.run_settings(replace(spec, ubuntu=False))       # raises when a folder can't be looked through
                for name in (".venv/bin/python3", ".venv/bin/python", ".venv/lib64", "node_modules/.bin/tool"):
                    self.assertIn(name, links)
                self.assertTrue((self.folder / ".trial/code/.venv/pyvenv.cfg").is_file())
            self.assertTrue(reads.reply_reads(self.ctx, "tuner")[0])

    def test_no_sandbox_waits(self):
        task = acceptance.trial_part(self.ctx, self.ctx.config, self.work())
        task.data["ubuntu"] = False
        with self.assertRaises(phases.CantStart):
            phases.REGISTRY.get("trial").setup(self.ctx, task)

    def test_the_queue_picks_it_like_a_step_and_pins_no_family(self):
        """E86: the step job's choice, not the group's family; on agy the fast model, also after a failed try."""
        self.set_item(family={"01": "gemini"})
        task = acceptance.trial_part(self.ctx, self.ctx.config, self.work())
        queue.assign_players(self.ctx, [task], self.ctx.config, None, NOW, lambda: None)
        self.assertEqual(task.player, "claude")
        task.player = "gemini"
        args = argparse.Namespace(model=None, effort=None)
        model, effort = trigger._model_and_effort(task, phases.REGISTRY.get("trial"), self.ctx.config, args, 1)
        self.assertEqual((model, effort), ("gemini-4-hydrogen-medium", "medium"))

    def test_both_sides_as_they_should_be(self):
        """E86: each fails with nothing built and passes on the throwaway version; the copy of the code goes."""
        got, box = self.trial()
        self.assertTrue(got.ok, got.note)
        self.assertEqual(files.read_json(self.folder / ".trial" / "result.json", {}),
                         {"step": 1, "round": 0, "recheck": "", "failed": []})
        self.assertFalse((self.folder / ".trial" / "before").exists())
        self.assertEqual(len(box.scripts), 4)
        self.assertIsNone(acceptance.trial_part(self.ctx, self.ctx.config, self.work()))

    def test_one_fix_and_one_more_then_the_check_is_told(self):
        """E86: failures go to the planner once; what still isn't right goes into the check's prompt."""
        got, _box = self.trial(lambda script: (0, "1 passed in 0.1s"))
        self.assertIn("2 didn't", got.note)
        listed = self.item()["problems"]["brief-01"]
        self.assertIn("nothing built", " ".join(listed))
        self.assertIsNone(acceptance.trial_part(self.ctx, self.ctx.config, self.work()))
        self.set_item(problems={})
        self.trial(lambda script: (0, "1 passed in 0.1s"))
        self.assertEqual(files.read_json(self.folder / ".trial" / "result.json", {})["round"], 2)
        self.assertNotIn("brief-01", self.item().get("problems", {}))
        self.assertIsNone(acceptance.trial_part(self.ctx, self.ctx.config, self.work()))
        work_runs.written(self.ctx, self.work(), "brief-01", "claude")
        task, _phase, spec = self.start(checks.brief_check_part, "gemini")
        for word in ("one.py", "nothing built", "MANIFEST.json"):
            self.assertIn(word, spec.prompt)

    def test_the_tests_cannot_be_run(self):
        """A missing tool is the environment: no verdict, a try, and after the last the check is told nobody ran them."""
        got, _box = self.trial(lambda script: (127, "python3: not found"))
        self.assertFalse(got.ok)
        self.assertFalse((self.folder / ".trial" / "result.json").exists())
        runs.set_tries(self.ctx, "execute:a-tuner:trial:1", self.ctx.config["runs"]["max_attempts"])
        self.assertIsNone(acceptance.trial_part(self.ctx, self.ctx.config, self.work()))
        self.assertIn("Nobody ran", acceptance.check_note(self.ctx, self.work(), 1, False))

    def test_a_cut_one_says_nothing(self):
        got, box = self.trial(stop=CUT)
        self.assertEqual((got.ok, box.scripts), (False, []))

    def test_no_commands_no_trial(self):
        files.write_json(self.records / "rules.json", {"rules": {"commands": False}, "history": []})
        self.assertIsNone(acceptance.trial_part(self.ctx, self.ctx.config, self.work()))
        self.assertIn("no commands", acceptance.check_note(self.ctx, self.work(), 1, False))

    def test_a_big_app_has_none(self):
        with mock.patch.object(acceptance, "MOST_COPIED", 3):
            files.write_text(self.code / "big.bin", "xxxx")
            self.assertIsNone(acceptance.trial_part(self.ctx, self.ctx.config, self.work()))
            self.assertIn("2 GB", acceptance.check_note(self.ctx, self.work(), 1, False))


class Check(Base):
    def setUp(self):
        super().setUp()
        self.manifest()
        work_runs.written(self.ctx, self.work(), "brief-01", "claude")

    def check(self, change=lambda: None, stop="finished", box=None):
        task, _phase, spec = self.start(checks.brief_check_part, "gemini")
        change()
        files.write_text(self.folder / BRIEF, BRIEF_TEXT + CHECKED)
        return checks._settle(self.ctx, task, self.result(stop, "gemini"), bash=box or Sandbox()), spec

    def test_it_may_change_the_tests(self):
        got, spec = self.check()
        self.assertTrue(got.ok, got.note)
        self.assertIn(str(self.tests / "*"), spec.writable)
        self.assertNotIn(str(self.tests / "*"), spec.protected)

    def test_a_changed_test_runs_on_the_throwaway_version(self):
        """E86: without a run; one that fails there gets one more trial, once."""
        self.trial()
        box = Sandbox()
        got, _spec = self.check(lambda: files.write_text(self.tests / "one.py", "# new\n"), box=box)
        self.assertTrue(got.ok, got.note)
        self.assertEqual(len(box.scripts), 1)
        self.assertIn("test_one.py", box.scripts[0])
        self.assertEqual(files.read_json(self.folder / ".trial" / "result.json", {})["recheck"], "")

    def test_one_that_fails_there_gets_one_more_trial(self):
        self.trial()
        self.check(lambda: files.write_text(self.tests / "one.py", "# new\n"), box=Sandbox(lambda s: (1, "1 failed")))
        result = self.folder / ".trial" / "result.json"
        self.assertEqual(files.read_json(result, {})["recheck"], "needed")
        self.assertNotEqual(self.seal(), "")
        self.assertIsNotNone(acceptance.trial_part(self.ctx, self.ctx.config, self.work()))
        self.trial()
        self.assertEqual(files.read_json(result, {})["recheck"], "done")
        self.assertIsNone(acceptance.trial_part(self.ctx, self.ctx.config, self.work()))
        self.assertEqual(self.seal(), "")
        self.assertFalse((self.folder / ".trial").exists())

    def test_an_unfinished_check_puts_the_tests_back(self):
        def change():
            files.write_text(self.tests / "one.py", "# half\n")
            files.write_text(self.tests / "new.py", "# half\n")

        got, _spec = self.check(change, stop=CUT)
        self.assertFalse(got.ok)
        self.assertEqual(files.read_text(self.tests / "one.py"), "# one.py\n")
        self.assertFalse((self.tests / "new.py").exists())

    def test_a_check_that_breaks_the_list_is_not_one(self):
        got, _spec = self.check(lambda: files.write_text(self.tests / "MANIFEST.json", "{"))
        self.assertFalse(got.ok)
        self.assertIn("tests", got.note)
        self.assertEqual(len(self.data()["tests"]), 2)


class Seal(Base):
    def setUp(self):
        super().setUp()
        self.manifest()

    def test_it_waits_for_the_check(self):
        """E45: not while the check is due, a fix is listed or the brief isn't written; then CRLF is LF."""
        work_runs.written(self.ctx, self.work(), "brief-01", "claude")
        self.assertIn("check", self.seal())
        self.set_item(written_by={}, problems={"brief-01": ["x"]})
        self.assertNotEqual(self.seal(), "")
        self.set_item(problems={})
        files.write_bytes(self.tests / "one.py", b"a\r\nb\r\n")
        self.assertEqual(self.seal(), "")
        self.assertEqual(files.read_bytes(self.tests / "one.py"), b"a\nb\n")
        self.assertIsNone(acceptance.seal_part(self.ctx, self.ctx.config, self.work()))

    def test_a_check_that_had_its_tries_holds_nothing(self):
        work_runs.written(self.ctx, self.work(), "brief-01", "claude")
        runs.set_tries(self.ctx, "execute:a-tuner:brief_check:1", self.ctx.config["runs"]["max_attempts"])
        self.assertEqual(self.seal(), "")

    def test_a_throwaway_left_after_a_crash_goes(self):
        self.seal()
        files.write_text(self.folder / ".trial" / "code" / "x.py", "x")
        self.assertEqual(acceptance.seal_part(self.ctx, self.ctx.config, self.work()).stage, "building")
        self.assertEqual(self.seal(), "")
        self.assertFalse((self.folder / ".trial").exists())

    def test_a_file_that_cannot_go_holds_the_step(self):
        files.write_text(self.folder / ".trial" / "code" / "x.py", "x")
        with mock.patch.object(acceptance.approval, "_rmtree", side_effect=PermissionError):
            with mock.patch.object(acceptance.history, "commit") as commit:
                self.assertIn("deleted", self.seal())
        self.assertIn(self.tests / "MANIFEST.json", commit.call_args.args[3])         # the seal is on, so it is committed
        self.assertEqual(acceptance.seal_part(self.ctx, self.ctx.config, self.work()).stage, "building")

    def test_work_from_before_has_none_and_is_never_held(self):
        """E45: a v1 brief without a list: nothing to try, seal, switch on or run."""
        files.unlink(self.tests / "MANIFEST.json")
        for part in (acceptance.trial_part, acceptance.seal_part):
            self.assertIsNone(part(self.ctx, self.ctx.config, self.work()))
        self.assertEqual((self.seal(), acceptance.activate(self.ctx, self.work(), 1)), ("", []))
        self.assertIsNone(acceptance.gate(self.ctx, self.work(), plans.facts(PLAN), lambda c: gates.Ran(0, "")))

    def test_a_list_broken_after_the_seal_is_an_alert(self):
        self.seal()
        files.write_text(self.tests / "MANIFEST.json", "{")
        self.assertEqual(acceptance.seal_part(self.ctx, self.ctx.config, self.work()).stage, "alert")
        self.assertTrue(acceptance.activate(self.ctx, self.work(), 1))

    def test_the_upkeep_and_the_parts_are_in_the_build(self):
        names = [part.__name__ for part in build.PARTS]
        self.assertEqual(names[names.index("brief_part"):], ["brief_part", "trial_part", "brief_check_part", "seal_part", "step_part",
                                                             "report_part"])
        for upkeep in build.FLOW.upkeep:
            upkeep(self.ctx)
        self.assertTrue(self.data()["tests"][0]["sha256"])


@unittest.skipUnless(os.name == "nt", "junctions are Windows'")
class Junctions(Base):
    def setUp(self):
        super().setUp()
        self.manifest()
        self.outside = self.root / "somewhere"
        files.write_text(self.outside / "mine.txt", "mine\n")

    def junction(self, at):
        import _winapi
        at.parent.mkdir(parents=True, exist_ok=True)
        _winapi.CreateJunction(str(self.outside), str(at))

    def test_a_link_in_the_code_is_not_copied_and_one_in_the_trial_is_not_followed(self):
        """The copy takes nothing from outside the code, and deleting it touches nothing outside `.trial`."""
        self.junction(self.code / "out")
        self.start(acceptance.trial_part)
        self.assertFalse((self.folder / ".trial" / "code" / "out").exists())
        self.junction(self.folder / ".trial" / "code" / "out")           # as a run could leave one
        self.assertEqual(self.seal(), "")
        self.assertFalse((self.folder / ".trial").exists())
        self.assertEqual(files.read_text(self.outside / "mine.txt"), "mine\n")

    def test_a_link_that_looks_like_a_folder_goes_alone(self):
        """A link to a folder made in Ubuntu (a venv's `lib64`) can't be opened from Windows; tried on real ones, 2026-12-27."""
        self.junction(self.folder / "lib64")
        files.unstick(os.scandir, str(self.folder / "lib64"), OSError(1920, "can't be accessed"))
        self.assertFalse(os.path.lexists(self.folder / "lib64"))
        self.assertEqual(files.read_text(self.outside / "mine.txt"), "mine\n")

    def test_a_trial_folder_that_is_a_link_is_not_deleted(self):
        self.junction(self.folder / ".trial")
        self.assertIn("deleted", self.seal())
        self.assertEqual(files.read_text(self.outside / "mine.txt"), "mine\n")

    def test_no_test_is_written_through_a_link(self):
        self.seal()
        self.junction(self.code / "tests" / "acceptance")
        self.assertIn("plain path", acceptance.activate(self.ctx, self.work(), 1)[0])
        self.assertEqual(sorted(p.name for p in self.outside.iterdir()), ["mine.txt"])


class Activating(Base):
    def setUp(self):
        super().setUp()
        self.manifest()
        self.seal()
        self.target = self.code / "tests" / "acceptance" / "test_one.py"

    def on(self, step=1):
        return acceptance.activate(self.ctx, self.work(), step)

    def test_a_file_that_was_there_is_never_written_over(self):
        files.write_text(self.target, "the app's\n")
        self.assertIn("test_one.py", self.on()[0])
        self.assertEqual(files.read_text(self.target), "the app's\n")

    def test_one_that_isnt_sealed_stops_its_step(self):
        data = self.data()
        del data["tests"][0]["sha256"]
        files.write_json(self.tests / "MANIFEST.json", data)
        self.assertIn("isn't sealed yet", self.on()[0])
        self.assertFalse(self.target.exists())

    def test_each_file_passes_by_itself(self):
        """E45: a file with two tests doesn't hide one without any."""
        self.on(1)
        self.on(2)
        facts = plans.facts(PLAN)
        for second, state in (("1 passed in 0.1s", "passed"), ("no tests ran in 0.01s", "failed"), ("0 passed in 0.1s", "failed")):
            ran = iter((gates.Ran(0, "2 passed in 0.1s"), gates.Ran(0, second)))
            self.assertEqual(acceptance.gate(self.ctx, self.work(), facts, lambda c: next(ran)).state, state, second)

    def test_a_missing_program_of_the_app_itself(self):
        """RECIPE 4.4: only what Ubuntu lacks is the environment's fault."""
        self.on(1)
        for last, state in ((".venv/bin/pytest: No such file or directory", "failed"), ("pytest: command not found", "broken")):
            ran = gates.Ran(127, f"bash: line 1: {last}\n")
            self.assertEqual(acceptance.gate(self.ctx, self.work(), plans.facts(PLAN), lambda c: ran).state, state, last)

    def test_the_check_of_a_fixed_test_names_its_writer(self):
        """E19: Gemini's fix is called Gemini's, not "another Claude run"."""
        acceptance.reopen(self.ctx, self.work(), 1, "x")
        data = self.data()
        del data["tests"][0]["reopened"]
        files.write_json(self.tests / "MANIFEST.json", data)
        self.set_item(problems={}, written_by={"brief-01": "claude", "acceptance-01": "gemini"},
                      checks={"brief-01": {"by": "gemini"}})
        _task, _phase, spec = self.start(checks.brief_check_part, "claude")
        self.assertNotIn("another Claude run", spec.prompt)
        self.assertIn("Gemini", spec.prompt)

    def test_the_next_try_puts_the_copies_back(self):
        """RECIPE 5.3: also the earlier steps' copies, when a later step starts."""
        self.assertEqual(self.on(), [])
        files.write_text(self.target, "assert True\n")
        self.assertIn("test_one.py", acceptance.broken(self.folder))
        self.assertEqual((self.on(2), acceptance.broken(self.folder)), ([], ""))
        self.assertEqual(files.read_text(self.target), "# one.py\n")

    def test_a_reopened_one_moves_to_its_new_place(self):
        """RECIPE 6: the old copy the program made goes; sealed again only after the fix and its check."""
        self.on()
        work_runs.written(self.ctx, self.work(), "brief-01", "claude")
        self.set_item(checks={"brief-01": {"by": "gemini"}})
        acceptance.reopen(self.ctx, self.work(), 1, "wrong\nname")
        self.assertEqual(self.item()["problems"]["brief-01"][0].count("\n"), 0)
        self.assertNotEqual(self.seal(), "")
        self.assertIsNone(acceptance.trial_part(self.ctx, self.ctx.config, self.work()))
        task, phase, spec = self.start(briefs.brief_part)
        self.assertNotIn(str(self.tests / "*"), spec.protected)
        data = self.data()
        data["tests"][0] = self.entry("one.py", 1, target="tests/acceptance/test_new.py")
        files.write_json(self.tests / "MANIFEST.json", data)
        self.assertTrue(phase.settle(self.ctx, task, self.result()).ok)
        self.assertEqual(self.item()["written_by"], {"brief-01": "claude", "acceptance-01": "claude"})
        self.assertNotIn("reopened", self.data()["tests"][0])
        self.assertIn("wrong name", self.data()["tests"][0]["reason"])

        task, phase, spec = self.start(checks.brief_check_part, "gemini")
        self.assertEqual(spec.writable, [str(self.tests / "01-check.md"), str(self.tests / "one.py")])
        for name in (self.tests / "two.py", self.folder / BRIEF, self.tests / "MANIFEST.json"):
            self.assertNotIn(str(name), spec.writable)
        files.write_text(self.tests / "01-check.md", CHECKED)
        self.assertTrue(checks._settle(self.ctx, task, self.result(player="gemini"), bash=Sandbox()).ok)
        self.assertIn("acceptance-01", self.item()["checks"])
        self.assertEqual(self.seal(), "")
        self.assertEqual(self.on(), [])
        self.assertFalse(self.target.exists())
        self.assertTrue((self.code / "tests" / "acceptance" / "test_new.py").exists())

    def test_an_owed_check_of_it_lets_the_seal_go_on(self):
        acceptance.reopen(self.ctx, self.work(), 1, "x")
        data = self.data()
        del data["tests"][0]["reopened"]
        files.write_json(self.tests / "MANIFEST.json", data)
        work_runs.written(self.ctx, self.work(), "acceptance-01", "claude")
        self.set_item(problems={})
        task = checks.brief_check_part(self.ctx, self.ctx.config, self.work())
        task.player = "owe"
        queue.skip_checks(self.ctx, [task], False)
        self.assertEqual([row["key"] for row in self.item()["owed"]], ["acceptance-01"])
        self.assertEqual(self.seal(), "")

    def test_promises_of_the_ticked_steps_are_covered(self):
        """RECIPE 6.4."""
        data = self.data()
        data["tests"][0]["promises"], data["tests"][1]["promises"] = ["P1"], ["P2"]
        files.write_json(self.tests / "MANIFEST.json", data)
        files.write_text(self.folder / "PROGRESS.md", PROGRESS.replace("[ ] 01", "[x] 01"))
        self.assertEqual(acceptance.promises_left(self.ctx, self.work()), ["P2"])

    def test_the_gates_run_them(self):
        """E45: with the other gates, after the tests and the checker; not after a broken one."""
        self.on()
        box = Sandbox()
        with mock.patch.object(gates, "silenced", return_value=gates.Gate("s", "passed")), \
                mock.patch.object(gates, "privacy", return_value=gates.Gate("p", "passed")):
            got = gates.run_all(self.ctx, self.work(), before=None, bash=box)
        self.assertIn(acceptance.ACCEPTANCE, [g.name for g in got.gates])
        self.assertIn("test_one.py", box.scripts[2])


if __name__ == "__main__":
    unittest.main()
