"""Acceptance tests of step 44 (G6 brief, recipe 1.6): briefs.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import re
import unittest

if not (support.CODE / "steps" / "44-report.md").exists():
    raise unittest.SkipTest("step 44 isn't built yet (no v2\\steps\\44-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import queue  # noqa: E402
from thinkerer.engine.decide import Task  # noqa: E402
from thinkerer.flows import briefs  # noqa: E402
from thinkerer.store import files  # noqa: E402
from thinkerer.store import work as work_store  # noqa: E402

NOW = support.NOW
QUESTIONS = ("broken input", "outside input", "limits", "repeated calls", "at the same time", "time", "windows", "text and language",
             "stored formats", "offline", "failure", "packages", "keys and passwords", "privacy and reach")
PLAN = """# Plan

## Step 01: a
## Step 02: b
## Step 03: c
## Step 04: Look: the styles

## Brief groups
- Steps 01–02 (effort: xhigh): one area
- Steps 03–04: a v1 plan mixed them
"""


def progress(done=0):
    names = ("a: a.py", "b: b.py", "c: c.py", "Look: the styles")
    return "# Progress\nState: ACTIVE\n\n## Steps\n" + "".join(
        f"- [{'x' if n <= done else ' '}] {n:02d} {name} (about 5% of a window)\n" for n, name in enumerate(names, 1))


def step(n, silent=QUESTIONS):
    return (f"\n## Step {n:02d}: x\n### Goal\nx\n### Files\nx\n### Interfaces\nx\n### Behaviour\nx\n### Tests\nx\n"
            "### Silent questions\n" + "".join(f"- {q.capitalize()}: n/a\n" for q in silent) + "### Not in this step\nx\n")


class Base(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.records = self.root / "projects" / "tuner"
        self.folder = self.records / "work" / "a-tuner"
        files.write_json(self.records / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here"})
        files.write_json(self.folder / "item.json", {"id": "a-tuner", "app": "tuner", "kind": "app", "created": NOW, "last_run": None})
        files.write_text(self.folder / "PLAN.md", PLAN)
        self.at(0)

    def at(self, done):
        files.write_text(self.folder / "PROGRESS.md", progress(done))
        return self.work()

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")


class Groups(Base):
    def test_the_next_group(self):
        """B047, B050: from the first step that isn't done to the last of its group; a brief on disk ends its turn."""
        got = briefs.next_group(self.work())
        self.assertEqual((got.first, got.last, got.look), (1, 2, False))
        got = briefs.next_group(self.at(1))
        self.assertEqual((got.first, got.last), (2, 2))

    def test_a_brief_never_spans_functions_and_look(self):
        """A mixed group of a v1 plan ends before its Look steps."""
        got = briefs.next_group(self.at(2))
        self.assertEqual((got.first, got.last, got.look), (3, 3, False))
        got = briefs.next_group(self.at(3))
        self.assertEqual((got.first, got.last, got.look), (4, 4, True))
        self.assertIsNone(briefs.next_group(self.at(4)))


class Checking(Base):
    def test_every_step_answers_the_silent_questions(self):
        """E56: each of the 14 for each step, or once for the group; one left out is named with its step."""
        group = briefs.next_group(self.work())
        good = "# Brief: steps 01 to 02\nRecipe 1.6\n" + step(1) + step(2)
        self.assertEqual(briefs.silent(good, group), [])
        got = briefs.silent("# Brief\nRecipe 1.6\n" + step(1) + step(2, QUESTIONS[:-1]), group)
        self.assertEqual(len(got), 1)
        self.assertIn("02", got[0])
        shared = "# Brief\nRecipe 1.6\n\n## Shared by these steps\n### Silent questions\n" + "".join(
            f"- {q}: n/a\n" for q in QUESTIONS) + step(1, ()) + step(2, ())
        self.assertEqual(briefs.silent(shared, group), [])

    def test_the_questions_and_the_version_are_the_recipes(self):
        """E56: the 14 names and the version are read against RECIPE.md itself."""
        recipe = files.read_text(support.CODE / "RECIPE.md")
        section = recipe.split("## 8. The silent questions")[1].split("\n## ")[0]
        names = [m.lower() for m in re.findall(r"(?m)^\d+\. \*\*(.+?):\*\*", section)]
        self.assertEqual(names, list(QUESTIONS))
        self.assertIn(f"ersion {briefs.RECIPE_VERSION}", recipe)

    def test_what_a_brief_must_have(self):
        """E56, B052: its version and a section for each step."""
        group = briefs.next_group(self.work())
        path = work_store.brief_path(self.folder, 1, 2)
        for text, word in (("# Brief\n" + step(1) + step(2), "ecipe"), ("# Brief\nRecipe 1.6\n" + step(1), "02")):
            files.write_text(path, text)
            got = briefs.problems(self.ctx, self.work(), group)
            self.assertTrue(any(word in line for line in got), (word, got))


class Family(Base):
    def test_one_family_builds_a_group(self):
        """E40: chosen once, kept in item.json, and kept when the pick would be another one later."""
        group = briefs.next_group(self.work())
        with support.mock.patch.object(queue, "pick", return_value=("gemini", "")):
            self.assertEqual(briefs.family(self.ctx, self.ctx.config, self.work(), group), "gemini")
        with support.mock.patch.object(queue, "pick", return_value=("claude", "")):
            self.assertEqual(briefs.family(self.ctx, self.ctx.config, self.work(), group), "gemini")
        self.assertEqual(self.work().item["family"], {"01": "gemini"})

    def test_a_step_goes_to_its_groups_family(self):
        """E40: also when the user's choice is another one by now; a strict app without the switch stays on Claude."""
        work_store.update_item(self.ctx, "tuner", "a-tuner", {"family": {"01": "gemini"}})
        files.write_text(work_store.brief_path(self.folder, 1, 2), "x")

        def who():
            task = Task("execute", "step 02", 5.0, band=9, app="tuner", work="a-tuner", phase="step", step=2)
            queue.assign_players(self.ctx, [task], self.ctx.config, None, NOW, lambda: None)
            return task.player

        self.ctx.settings = {"players": {"step": "claude"}}
        self.assertEqual(who(), "gemini")
        files.write_json(self.records / "rules.json", {"rules": {"privacy": "strict"}, "history": []})
        task = Task("execute", "step 02", 5.0, band=9, app="tuner", work="a-tuner", phase="step", step=2, privacy="strict")
        queue.assign_players(self.ctx, [task], self.ctx.config, None, NOW, lambda: None)
        self.assertEqual(task.player, "claude")


if __name__ == "__main__":
    unittest.main()
