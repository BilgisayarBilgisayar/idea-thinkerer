"""Acceptance tests of step 117 (G6 brief, recipe 1.6): an app's acceptance tests.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import unittest

if not (support.CODE / "steps" / "117-report.md").exists():
    raise unittest.SkipTest("step 117 isn't built yet (no v2\\steps\\117-report.md)")

from acceptance.test_step42 import PLAN, PROGRESS  # noqa: E402

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import phases  # noqa: E402
from thinkerer.flows import acceptance, briefs, gates  # noqa: E402
from thinkerer.store import files, plans  # noqa: E402
from thinkerer.store import work as work_store  # noqa: E402

NOW = support.NOW
RUN = "python3 -m pytest -q {files}"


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
        files.write_json(self.records / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here"})
        files.write_json(self.folder / "item.json", {"id": "a-tuner", "app": "tuner", "kind": "app", "created": NOW, "last_run": None})
        files.write_json(self.folder / "form.json", {"chosen": ["page"]})
        files.write_text(self.folder / "PLAN.md", PLAN)
        files.write_text(self.folder / "PROGRESS.md", PROGRESS)
        files.write_text(work_store.brief_path(self.folder, 1, 2), "# Brief\nRecipe 1.6\n")
        self.fill()

    def fill(self, *changes):
        """Two tests, one for each step; `changes` are put over them, one each."""
        listed = [{"file": "one.py", "step": 1, "promises": ["P2"], "target": "tests/acceptance/test_one.py"},
                  {"file": "two.py", "step": 2, "promises": ["P1"], "target": "tests/acceptance/test_two.py"}]
        for entry, change in zip(listed, changes):
            entry.update(change)
        for entry in listed:
            files.write_text(self.tests / str(entry["file"]).split("/")[-1], f"# {entry['step']}\n")
        files.write_json(self.tests / "MANIFEST.json", {"tests": listed, "run": RUN})

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def group(self):
        return briefs.Group(1, 2, False, tuple(self.work().progress.steps[:2]))

    def seal(self):
        """As a pass does it: the part only waits, the upkeep seals, then the part has nothing left."""
        with support.mock.patch.object(acceptance.checks, "due", return_value=()):
            before = (self.tests / "MANIFEST.json").read_bytes()
            waits = acceptance.seal_part(self.ctx, self.ctx.config, self.work())
            self.assertEqual((waits.stage, (self.tests / "MANIFEST.json").read_bytes()), ("building", before))
            self.assertEqual(acceptance.seal(self.ctx, self.work()), "")
            return acceptance.seal_part(self.ctx, self.ctx.config, self.work())


class Writing(Base):
    def test_what_a_brief_must_bring(self):
        """E45: a test for each step, promises that are in the plan, plain paths, no two with one place."""
        self.assertEqual(acceptance.problems(self.ctx, self.work(), self.group()), [])
        for changes in (({"step": 2}, {}), ({"promises": ["P9"]}, {}), ({"target": "../out.py"}, {}), ({"target": "C:/x.py"}, {}),
                        ({}, {"target": "tests/acceptance/test_one.py"}), ({"file": "gone/../../one.py"}, {})):
            self.fill(*changes)
            self.assertTrue(acceptance.problems(self.ctx, self.work(), self.group()), changes)
        (self.tests / "MANIFEST.json").unlink()
        self.assertTrue(acceptance.problems(self.ctx, self.work(), self.group()))


class Trying(Base):
    def test_the_throwaway_version(self):
        """E86: the fast model, no internet, one folder outside the code, and it never sees the tests."""
        task = acceptance.trial_part(self.ctx, self.ctx.config, self.work())
        self.assertEqual(task.phase, "trial")
        task.data["ubuntu"] = True
        phase = phases.REGISTRY.get("trial")
        got = phase.setup(self.ctx, task)
        self.assertEqual(got.network.get("allowedDomains"), [])
        self.assertIn(".trial", got.cwd.parts)
        self.assertNotIn("acceptance", str(got.cwd))
        self.assertTrue(all(".trial" in path for path in phase.writable(self.ctx, task)))
        self.assertNotIn("one.py", phase.prompt(self.ctx, task))

    def test_sealed_only_without_it(self):
        """E45, E86: after the check the hashes are set and the throwaway folder is gone, before any step starts."""
        files.write_text(self.folder / ".trial" / "code" / "store.py", "x\n")
        files.write_json(self.folder / ".trial" / "result.json", {"first": 1})
        self.assertIsNone(self.seal())
        self.assertFalse((self.folder / ".trial").exists())
        data = acceptance.listed(self.folder)
        self.assertTrue(data["sealed"])
        self.assertTrue(all(len(t["sha256"]) == 64 for t in data["tests"]))
        kept = phases.protected(self.folder, self.code)
        self.assertTrue(any("acceptance" in path for path in kept))


class Sealed(Base):
    def setUp(self):
        super().setUp()
        self.seal()

    def gate(self, code=0, out="1 passed in 0.1s"):
        return acceptance.gate(self.ctx, self.work(), plans.facts(PLAN), lambda command: gates.Ran(code, out))

    def test_a_step_gets_its_own_tests(self):
        """E45: switched on as the step starts, the later ones not yet."""
        acceptance.activate(self.ctx, self.work(), 1)
        self.assertTrue((self.code / "tests" / "acceptance" / "test_one.py").exists())
        self.assertFalse((self.code / "tests" / "acceptance" / "test_two.py").exists())
        self.assertEqual(self.gate().state, "passed")

    def test_none_may_skip_and_each_is_counted(self):
        """E45, E64: a skip fails, and so do fewer passed than there are."""
        acceptance.activate(self.ctx, self.work(), 1)
        self.assertEqual(self.gate(out="1 passed, 1 skipped in 0.1s").state, "failed")
        self.assertEqual(self.gate(out="0 passed").state, "failed")
        self.assertEqual(self.gate(code=1).state, "failed")

    def test_a_changed_one_refuses(self):
        """E45, RECIPE 5.3: one byte in the sealed file or in the copy the builder has, and it isn't green."""
        self.assertEqual(acceptance.broken(self.folder), "")
        acceptance.activate(self.ctx, self.work(), 1)
        files.write_text(self.code / "tests" / "acceptance" / "test_one.py", "assert True\n")
        self.assertEqual(self.gate().state, "failed")
        files.write_text(self.tests / "two.py", "# nothing\n")
        self.assertIn("two.py", acceptance.broken(self.folder))

    def test_one_that_is_wrong_is_checked_again(self):
        """RECIPE 6: the seal comes off that step's tests alone, once for a step."""
        acceptance.reopen(self.ctx, self.work(), 1, "it asks for a thing the brief doesn't have")
        files.write_text(self.tests / "one.py", "# better\n")
        self.assertEqual(acceptance.broken(self.folder), "")
        with self.assertRaises(work_store.WorkError):
            acceptance.reopen(self.ctx, self.work(), 1, "again")

    def test_a_promise_nobody_tested(self):
        """RECIPE 6.4: named before the final check; one the user judges isn't."""
        self.assertEqual(acceptance.promises_left(self.ctx, self.work()), ["P1", "P2"])


if __name__ == "__main__":
    unittest.main()
