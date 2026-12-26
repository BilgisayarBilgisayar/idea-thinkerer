"""Acceptance tests of step 42 (G6 brief, recipe 1.6): form and plan.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import unittest

if not (support.CODE / "steps" / "42-report.md").exists():
    raise unittest.SkipTest("step 42 isn't built yet (no v2\\steps\\42-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import phases  # noqa: E402
from thinkerer.engine.decide import Task  # noqa: E402
from thinkerer.engine.phases import RunResult  # noqa: E402
from thinkerer.flows import plan, work_runs  # noqa: E402
from thinkerer.store import files, ideas, plans  # noqa: E402
from thinkerer.store import work as work_store  # noqa: E402

NOW = support.NOW
PROGRESS = """# Progress: Tuner
State: ACTIVE

## Steps
- [ ] 01 The store: store.py (about 5% of a window)
- [ ] 02 The page: page.py (about 6% of a window)
- [ ] 03 Look: the shared styles (about 4% of a window)

## Needs from you

## Notes for the next run
"""
PLAN = """# Plan: Tuner

## Language
Python: a small tool that reads files.

## Build facts
- Test command: `python3 -m pytest -q`
- Checker: `python3 -m mypy --strict src`
- Start (page): `python3 -m app --port 8123` at http://127.0.0.1:8123/
- Packages: `flask` (the server)
- Internet: packages
- Reach: its own folder; no network
- Keys: none
- Use log: use.jsonl

## Promises
- P1: It shows the note you play.
- P2: It keeps a log of its own use.
- P3: It looks calm. (judged by the user)

## Conventions
Plain.

## Shared design
A store and a page.

## Step 01: The store: store.py
- **Goal:** notes are kept.
- **Files:** `store.py`
- **Makes:** `store.py`, `Store`
- **Needs:** none
- **Promises:** P2
- **Done when:** its tests pass.

## Step 02: The page: page.py
- **Goal:** the page shows them.
- **Files:** `page.py`
- **Makes:** `page.py`
- **Needs:** `store.py` (01), `P2` (01)
- **Promises:** P1
- **Done when:** it answers.

## Step 03: Look: the shared styles
- **Goal:** one look.
- **Files:** `style.css`
- **Makes:** `style.css`
- **Needs:** `page.py` (02)
- **Promises:** P3
- **Done when:** the user likes it.

## Brief groups
- Steps 01–02: one small area
- Step 03: the look
"""


def found(text=PLAN, progress=PROGRESS, *, forms=("page",), strict=False, exists=lambda name: False):
    return plans.problems(text, work_store.parse_progress(progress), forms=forms, strict=strict, exists=exists)


class Checking(unittest.TestCase):
    def test_a_whole_plan_passes(self):
        """E37, E44, E81, E88: nothing is missing."""
        self.assertEqual(found(), [])

    def test_what_is_missing_is_named(self):
        """E37, E44, E81: each part a plan must have, taken out alone, is one that is sent back for."""
        for gone, word in (("Python: a small tool that reads files.\n", "anguage"), ("- Test command: `python3 -m pytest -q`\n", "est command"),
                           ("- Checker: `python3 -m mypy --strict src`\n", "hecker"), ("- Internet: packages\n", "nternet"),
                           ("- Reach: its own folder; no network\n", "each"),
                           ("- Start (page): `python3 -m app --port 8123` at http://127.0.0.1:8123/\n", "tart"),
                           ("- P1: It shows the note you play.\n", "P1"), ("- P2: It keeps a log of its own use.\n", "log"),
                           ("- Step 03: the look\n", "03")):
            got = found(PLAN.replace(gone, ""))
            self.assertTrue(got, gone)
            self.assertTrue(any(word in line for line in got), (gone, got))
        self.assertTrue(found(PLAN.split("## Promises")[0] + "## Conventions" + PLAN.split("## Conventions")[1]))

    def test_a_step_needs_only_what_an_earlier_one_makes(self):
        """E88: a later step, itself, a step that isn't there, a thing nobody makes, and words without backticks."""
        for bad in ("`page.py` (03)", "`page.py` (02)", "`x.py` (09)", "`other.py` (01)", "the store"):
            got = found(PLAN.replace("`store.py` (01), `P2` (01)", bad))
            self.assertTrue(any("02" in line for line in got), (bad, got))
        self.assertTrue(found(PLAN.replace("- **Needs:** `page.py` (02)\n", "")))

    def test_there_already_is_for_an_app_that_exists(self):
        """E88: only in a work on an app that is there, and only for a file that is."""
        text = PLAN.replace("`store.py` (01), `P2` (01)", "`old.py` (there already)")
        self.assertTrue(found(text))
        self.assertEqual(found(text, exists=lambda name: name == "old.py"), [])

    def test_the_groups(self):
        """Every step once, and never a function step together with a Look step."""
        self.assertTrue(found(PLAN.replace("- Steps 01–02: one small area\n- Step 03: the look", "- Steps 01–03: all")))
        self.assertTrue(found(PLAN.replace("- Steps 01–02: one small area", "- Step 01: a")))

    def test_a_strict_app_never_gets_the_open_internet(self):
        """Safety: the plan of a strict app that asks for it goes back."""
        self.assertTrue(found(PLAN.replace("- Internet: packages", "- Internet: open"), strict=True))


class Running(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.records = self.root / "projects" / "tuner"
        self.folder = self.records / "work" / "a-tuner"
        files.write_json(self.records / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here"})
        files.write_text(self.records / "proposals" / "a-tuner.md", "# Tuner\nStatus: APPROVED\nPriority:\n\n## What it is\nx\n")
        files.write_text(self.folder / "PROPOSAL.md", "# Tuner\nStatus: APPROVED\n\n## What it is\nx\n")
        files.write_json(self.folder / "item.json", {"id": "a-tuner", "app": "tuner", "kind": "app", "created": NOW, "last_run": None})
        files.write_json(self.folder / "form.json", {"chosen": ["page"]})
        (self.root / "ideas").mkdir()
        ideas.add_decisions(self.ctx, [{"proposal": "a-tuner.md", "title": "Tuner", "from": "PROPOSED", "to": "APPROVED", "at": NOW,
                                        "learned": False}])

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def next(self, part=None):
        return (part or plan.plan_part)(self.ctx, self.ctx.config, self.work())

    def write(self, text, progress=PROGRESS):
        files.write_text(self.folder / "PLAN.md", text)
        files.write_text(self.folder / "PROGRESS.md", progress)

    def settle(self, task, stop="finished"):
        return phases.REGISTRY.get("plan").settle(self.ctx, task, RunResult(run_id="r1", stop=stop, started=NOW, ended=NOW + 9))

    def test_first_what_it_becomes_then_the_plan(self):
        """B033, B034, B040: no pick yet gives the form run, Claude's pick waits for the user, a chosen form gives the plan."""
        self.assertIsNone(self.next(plan.form_part))
        (self.folder / "form.json").unlink()
        self.assertEqual(self.next(plan.form_part).phase, "form")
        files.write_text(self.folder / "FORM.md", "# What you get\n\nPick: page\n")
        self.assertEqual(self.next(plan.form_part).stage, "form_unchosen")
        files.write_json(self.folder / "form.json", {"chosen": ["page"]})
        task = self.next()
        self.assertIsInstance(task, Task)
        self.assertEqual((task.phase, task.cost), ("plan", self.ctx.config["costs"]["plan"]))

    def test_what_the_run_may_write_and_what_it_is_told(self):
        """B042, B043, E85: the plan's own files alone; its prompt names the form, the format and the rule on quotes."""
        task, phase = self.next(), phases.REGISTRY.get("plan")
        self.assertEqual({p.rsplit("\\", 1)[-1] for p in phase.writable(self.ctx, task)}, {"PLAN.md", "PROGRESS.md", "MAP.md"})
        text = phase.prompt(self.ctx, task)
        for want in ("A page on this PC", "Makes", "Needs", "Test command", "not known: take the safer reading"):
            self.assertIn(want, text)
        self.assertNotIn("lab\\", text)
        self.assertNotIn("{{", text)

    def test_a_plan_that_lacks_something_goes_back_with_the_list(self):
        """RECIPE 4.1: the files stay, the next run gets what is wrong, and a good one ends it with its writer noted."""
        with support.mock.patch.object(plan, "problems", lambda ctx, work: plans.problems(
                files.read_text(work.dir / "PLAN.md") or "", work.progress, forms=["page"], strict=False, exists=lambda n: False)):
            task = self.next()
            self.write(PLAN.replace("- Test command: `python3 -m pytest -q`\n", ""))
            self.assertFalse(self.settle(task).ok)
            self.assertTrue((self.folder / "PLAN.md").exists())
            again = self.next()
            self.assertEqual(again.phase, "plan")
            self.assertIn("est command", phases.REGISTRY.get("plan").prompt(self.ctx, again))
            self.write(PLAN)
            self.assertTrue(self.settle(again).ok)
            self.assertIsNone(self.next())
            self.assertEqual(self.work().item["written_by"], {"plan": "claude"})
            self.assertNotIn("plan", work_runs.table(self.work().item, "problems"))

    def test_a_plan_from_v1_is_left_alone(self):
        """A plan nobody of this phase wrote isn't sent back for what it couldn't know."""
        self.write("# Plan\n\n## Step 01: x\n- **Goal:** x\n\n## Brief groups\n- Step 01: x\n",
                   "# Progress\nState: ACTIVE\n\n## Steps\n- [ ] 01 x: x.py (about 5% of a window)\n")
        self.assertIsNone(self.next())


if __name__ == "__main__":
    unittest.main()
