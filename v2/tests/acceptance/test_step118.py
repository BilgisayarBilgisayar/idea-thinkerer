"""Acceptance tests of step 118 (G6 brief, recipe 1.6): the group check and its fix.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import unittest

if not (support.CODE / "steps" / "118-report.md").exists():
    raise unittest.SkipTest("step 118 isn't built yet (no v2\\steps\\118-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import queue  # noqa: E402
from thinkerer.flows import group_checks  # noqa: E402
from thinkerer.store import files  # noqa: E402
from thinkerer.store import work as work_store  # noqa: E402

NOW = support.NOW
CHECK = """# Group check: steps 01 to 02

### M1 (must, safety): store.py:12: it writes outside its folder
With `..` in a name the file lands beside it.

### S1 (should): page.py:3: no test for an empty list

### N1 (nit): page.py:9: a name

## What I didn't read
nothing

## Questions for the user
none
"""
FIXED = """
## Answers (Claude, 2026-12-27)
- M1: fixed: a name with `..` is refused, test_a_name_outside
- S1: not a problem, because the list is never empty: `load` puts one in.
"""


class Reading(unittest.TestCase):
    def test_the_findings(self):
        """RECIPE 7.1: id, weight, safety and place; a file that isn't a check is None."""
        got = group_checks.findings(CHECK)
        self.assertEqual([(f.id, f.weight, f.safety, f.where) for f in got],
                         [("M1", "must", True, "store.py:12"), ("S1", "should", False, "page.py:3"), ("N1", "nit", False, "page.py:9")])
        self.assertIsNone(group_checks.findings("I looked at it all and it is fine."))
        self.assertEqual(group_checks.findings("# Group check\n\nNothing found.\n\n## What I didn't read\nnothing\n"), [])

    def test_the_answers(self):
        """E51: fixed with its test, or not a problem with its reason."""
        self.assertEqual([(a.id, a.how) for a in group_checks.answers(CHECK + FIXED)], [("M1", "fixed"), ("S1", "not_a_problem")])

    def test_what_the_fix_check_insists_on(self):
        """E51, RECIPE 7.4: what it still asks for, and what it found in the fix."""
        said = ("\n## Fix check by Gemini (2026-12-27)\n- M1: insisted, because a drive letter gets through\n- S1: accepted\n\n"
                "### NF1 (must, safety): store.py:14: a link gets through\n")
        got = group_checks.insisted(CHECK + FIXED + said)
        self.assertEqual([(f.id, f.safety) for f in got], [("M1", True), ("NF1", True)])
        self.assertEqual(group_checks.insisted(CHECK + FIXED + "\n## Fix check by Gemini (2026-12-27)\n- M1: accepted\n"), [])


class Turns(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.records = self.root / "projects" / "tuner"
        self.folder = self.records / "work" / "a-tuner"
        self.code = self.folder / "app"
        files.write_json(self.records / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here"})
        files.write_text(self.records / "proposals" / "a-tuner.md", "# Tuner\nStatus: APPROVED\nPriority:\n\n## What it is\nx\n")
        files.write_json(self.folder / "item.json", {"id": "a-tuner", "app": "tuner", "kind": "app", "created": NOW, "last_run": None,
                                                     "family": {"01": "claude"}})
        files.write_text(self.code / "test_store.py", "def test_a_name_outside():\n    pass\n")
        self.plan("- Steps 01–02: a\n- Step 03: b\n")
        files.write_text(work_store.brief_path(self.folder, 1, 2), "# Brief\nRecipe 1.6\n")
        for n in (1, 2):
            files.write_text(work_store.report_path(self.folder, n), "# Report\n\n## Calls I made\n- None\n")

    def plan(self, groups):
        files.write_text(self.folder / "PLAN.md", f"# Plan\n\n## Step 01: a\n## Step 02: b\n## Step 03: c\n\n## Brief groups\n{groups}")
        files.write_text(self.folder / "PROGRESS.md", "# Progress\nState: ACTIVE\n\n## Steps\n- [x] 01 a: a.py (about 5% of a window)\n"
                         "- [x] 02 b: b.py (about 5% of a window)\n- [ ] 03 c: c.py (about 5% of a window)\n")

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def next(self):
        got = group_checks.group_part(self.ctx, self.ctx.config, self.work())
        return getattr(got, "phase", getattr(got, "stage", None))

    def write(self, text):
        files.write_text(self.folder / "steps" / "01-02-check.md", text)

    def test_the_second_groups_brief_waits(self):
        """E38, E51: the check, then a fix for a must or a should, then one fix check after a must."""
        self.assertEqual(self.next(), "group_check")
        work_store.update_item(self.ctx, "tuner", "a-tuner", {"checks": {"group-01": {"at": NOW, "by": "gemini", "run": "r1"}}})
        self.write(CHECK)
        self.assertEqual(self.next(), "group_fix")
        self.write(CHECK + FIXED)
        self.assertEqual(self.next(), "fix_check")
        self.write(CHECK + FIXED + "\n## Fix check by Gemini (2026-12-27)\n- M1: accepted\n")
        self.assertIsNone(self.next())

    def test_a_must_it_insists_on(self):
        """RECIPE 7.4: about safety, one more fix run takes the safer side; there is no round after it."""
        work_store.update_item(self.ctx, "tuner", "a-tuner", {"checks": {"group-01": {"at": NOW, "by": "gemini", "run": "r1"}}})
        said = CHECK + FIXED + "\n## Fix check by Gemini (2026-12-27)\n- M1: insisted, because a drive letter gets through\n"
        self.write(said)
        self.assertEqual(self.next(), "safety_fix")
        self.write(said + "\n## Answers (Claude, 2026-12-28)\n- M1: fixed: it is refused too, test_a_name_outside\n")
        self.assertIsNone(self.next())
        self.write(said.replace("(must, safety)", "(must)"))
        self.assertEqual(self.next(), "settle_calls")

    def test_nits_start_nothing(self):
        """RECIPE 7.1: they are listed, and never fixed in a run of their own."""
        work_store.update_item(self.ctx, "tuner", "a-tuner", {"checks": {"group-01": {"at": NOW, "by": "gemini", "run": "r1"}}})
        self.write("# Group check\n\n### N1 (nit): a.py:1: a name\n\n## What I didn't read\nnothing\n\n## Questions for the user\nnone\n")
        self.assertIsNone(self.next())

    def test_a_work_with_one_group_has_none(self):
        """E38: the final check covers it."""
        self.plan("- Steps 01–03: all\n")
        self.assertIsNone(self.next())

    def test_an_answer_without_its_test_isnt_one(self):
        """E51: "fixed" names a test that is there, "not a problem" gives a reason."""
        self.write(CHECK + FIXED)
        self.assertEqual(group_checks.unanswered(self.folder, 1), [])
        for bad in (FIXED.replace(", test_a_name_outside", ""), FIXED.replace("test_a_name_outside", "test_of_nothing"),
                    FIXED.replace("not a problem, because the list is never empty: `load` puts one in.", "not a problem")):
            self.write(CHECK + bad)
            self.assertEqual(len(group_checks.unanswered(self.folder, 1)), 1, bad)

    def test_who_checks_and_who_fixes(self):
        """E40: the other family from the group's builder checks, and the builder's own fixes."""
        task = group_checks.group_part(self.ctx, self.ctx.config, self.work())
        queue.assign_players(self.ctx, [task], self.ctx.config, None, NOW, lambda: None)
        self.assertEqual(task.player, "gemini")
        work_store.update_item(self.ctx, "tuner", "a-tuner", {"checks": {"group-01": {"at": NOW, "by": "gemini", "run": "r1"}}})
        self.write(CHECK)
        task = group_checks.group_part(self.ctx, self.ctx.config, self.work())
        queue.assign_players(self.ctx, [task], self.ctx.config, None, NOW, lambda: None)
        self.assertEqual(task.player, "claude")

    def test_an_owed_check_is_made_up_for(self):
        """E52, RECIPE 7.5: as soon as its family can."""
        work_store.update_item(self.ctx, "tuner", "a-tuner", {"owed": [{"key": "group-01", "at": NOW, "why": "weekly usage"}],
                                                              "checks": {"group-01": {"at": NOW, "by": "owed", "run": "weekly usage"}}})
        self.assertIsNone(self.next())
        with support.mock.patch.object(queue.quota, "quota_gate", return_value=None):
            got = group_checks.owed_part(self.ctx, self.ctx.config, self.work())
        self.assertEqual(getattr(got, "phase", None), "group_check")


if __name__ == "__main__":
    unittest.main()
