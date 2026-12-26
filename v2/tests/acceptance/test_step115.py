"""Acceptance tests of step 115 (G6 brief, recipe 1.6): who checks, and the plan check.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import unittest

if not (support.CODE / "steps" / "115-report.md").exists():
    raise unittest.SkipTest("step 115 isn't built yet (no v2\\steps\\115-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import phases, queue  # noqa: E402
from thinkerer.engine.phases import RunResult  # noqa: E402
from thinkerer.flows import checks, plan, work_runs  # noqa: E402
from thinkerer.store import files, ideas, journal, timeline  # noqa: E402
from thinkerer.store import work as work_store  # noqa: E402

NOW = support.NOW
PROGRESS = "# Progress\nState: ACTIVE\n\n## Steps\n- [ ] 01 x: x.py (about 5% of a window)\n\n## Notes for the next run\n"
CHECKED = "\n## Checked by Gemini (2026-12-27)\n- Nothing to change.\n"
ASKS = "\n## Questions for the user\n- [money] May it use a paid map? I'd say: no, the free one is enough.\n"


class Reading(unittest.TestCase):
    def test_a_check_counts_only_with_its_own_section(self):
        """G035: one "## Checked by" more than before, and not one in a code fence."""
        self.assertTrue(checks.finished("# Plan\n", "# Plan\n" + CHECKED))
        self.assertFalse(checks.finished("# Plan\n" + CHECKED, "# Plan!\n" + CHECKED))
        self.assertFalse(checks.finished("# Plan\n", "# Plan\n```\n## Checked by Gemini (2026-12-27)\n```\n"))

    def test_its_questions(self):
        """E87: the last section counts; none is an empty list; a missing one is None."""
        got = checks.asked("# Plan\n" + CHECKED + ASKS)
        self.assertEqual([(q.kind, q.text, q.advice) for q in got],
                         [("money", "May it use a paid map?", "no, the free one is enough.")])
        self.assertEqual(checks.asked("x\n## Questions for the user\nnone\n"), [])
        self.assertIsNone(checks.asked("# Plan\n" + CHECKED))
        many = "\n## Questions for the user\n" + "- [privacy] Is it so? I'd say: yes.\n" * 9
        self.assertEqual(len(checks.asked(many)), 7)
        self.assertEqual(checks.asked("\n## Questions for the user\n- [colour] Red? I'd say: yes.\n"), [])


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
        files.write_text(self.records / "proposals" / "a-tuner.md", "# Tuner\nStatus: APPROVED\nPriority:\n\n## What it is\nx\n")
        files.write_text(self.folder / "PROPOSAL.md", "# Tuner\n\n## What it is\nx\n")
        files.write_json(self.folder / "item.json", {"id": "a-tuner", "app": "tuner", "kind": "app", "created": NOW, "last_run": None})
        files.write_text(self.folder / "PLAN.md", "# Plan\n")
        files.write_text(self.folder / "PROGRESS.md", PROGRESS)
        (self.root / "ideas").mkdir()
        ideas.add_decisions(self.ctx, [{"proposal": "a-tuner.md", "title": "Tuner", "from": "PROPOSED", "to": "APPROVED", "at": NOW,
                                        "learned": False}])
        work_runs.written(self.ctx, self.work(), "plan", "claude")
        whole = support.mock.patch.object(plan, "problems", return_value=[])
        whole.start()
        self.addCleanup(whole.stop)

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def next(self):
        return checks.plan_check_part(self.ctx, self.ctx.config, self.work())

    def settle(self, text):
        task = self.next()
        task.player = "gemini"
        phase = phases.REGISTRY.get("plan_check")
        phase.setup(self.ctx, task)
        phase.prompt(self.ctx, task)
        files.write_text(self.folder / "PLAN.md", text)
        return phase.settle(self.ctx, task, RunResult(run_id="r1", stop="finished", started=NOW, ended=NOW + 9, player="gemini"))


class Who(Base):
    def test_a_plan_is_checked_once_before_anything_is_built(self):
        """G030, G031, G036: due once it is written; a new one needs a new check; not once a step is done."""
        self.assertEqual(checks.due(self.work()), ("plan",))
        self.assertEqual((self.next().phase, self.next().cost), ("plan_check", self.ctx.config["costs"]["check"]))
        checks.checked(self.ctx, self.work(), "plan", "gemini", "r0")
        self.assertEqual((checks.due(self.work()), self.next()), ((), None))
        work_runs.written(self.ctx, self.work(), "plan", "gemini")
        self.assertEqual(checks.due(self.work()), ("plan",))
        files.write_text(self.folder / "PROGRESS.md", PROGRESS.replace("[ ]", "[x]"))
        self.assertEqual(checks.due(self.work()), ())

    def test_the_other_family_or_nobody(self):
        """E19, G033: Gemini checks Claude's plan; a strict app's is skipped, and the build goes on."""
        task = self.next()
        queue.assign_players(self.ctx, [task], self.ctx.config, None, NOW, lambda: None)
        self.assertEqual(task.player, "gemini")
        files.write_json(self.records / "rules.json", {"rules": {"privacy": "strict"}, "history": []})
        task = self.next()
        queue.assign_players(self.ctx, [task], self.ctx.config, None, NOW, lambda: None)
        self.assertEqual(task.player, "skip")
        queue.skip_checks(self.ctx, [task], False)
        self.assertEqual(work_runs.table(self.work().item, "checks")["plan"]["by"], "skipped")
        self.assertIsNone(self.next())

    def test_a_spent_week_leaves_it_owed(self):
        """RECIPE 7.5: the build goes on from the plan as written, and the check is made up for later (and cleared once done)."""
        task = self.next()
        task.player = "gemini"
        with support.mock.patch.object(queue.quota, "quota_gate", return_value="weekly usage 99% (limit 98%)"):
            tasks, _held = queue.hold_player_tasks(self.ctx, [task], self.ctx.config, NOW, False, lambda: None)
        queue.skip_checks(self.ctx, tasks, False)
        item = self.work().item
        self.assertEqual(work_runs.table(item, "checks")["plan"]["by"], "owed")
        self.assertEqual([row["key"] for row in work_runs.rows(item, "owed")], ["plan"])
        self.assertIsNone(self.next())
        checks.checked(self.ctx, self.work(), "plan", "gemini", "r2")
        self.assertEqual(work_runs.rows(self.work().item, "owed"), [])


class Asking(Base):
    def test_a_finished_check(self):
        """G035: recorded with who made it; one without its section isn't finished."""
        self.assertFalse(self.settle("# Plan, changed\n").ok)
        self.assertTrue(self.settle("# Plan\n" + CHECKED + "\n## Questions for the user\nnone\n").ok)
        self.assertEqual(work_runs.table(self.work().item, "checks")["plan"]["by"], "gemini")
        self.assertEqual(work_runs.rows(self.work().item, "gaps"), [])

    def test_no_section_for_questions_is_a_gap(self):
        """E87: the check counts, and what it left out is named later."""
        self.assertTrue(self.settle("# Plan\n" + CHECKED).ok)
        self.assertEqual(len(work_runs.rows(self.work().item, "gaps")), 1)

    def test_a_question_waits_for_the_user(self):
        """E87: it holds the build, its answer reaches the notes and the conversation, and can be taken back."""
        self.settle("# Plan\n" + CHECKED + ASKS)
        waits = checks.questions_part(self.ctx, self.ctx.config, self.work())
        self.assertEqual(waits.stage, "asks")
        asked = checks.open_questions(self.work())
        self.assertEqual([q["kind"] for q in asked], ["money"])
        with self.assertRaises(work_store.WorkError):
            checks.answer(self.ctx, "tuner", "a-tuner", asked[0]["id"], "  ")
        checks.answer(self.ctx, "tuner", "a-tuner", asked[0]["id"], "Only the free one.")
        self.assertIsNone(checks.questions_part(self.ctx, self.ctx.config, self.work()))
        self.assertIn("Only the free one.", files.read_text(self.folder / "PROGRESS.md"))
        self.assertTrue(any("Only the free one." in str(e.get("text")) for e in timeline.read(self.ctx, app="tuner")))
        with self.assertRaises(work_store.WorkError):
            checks.answer(self.ctx, "tuner", "a-tuner", asked[0]["id"], "Again.")
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.assertEqual(len(checks.open_questions(self.work())), 1)


if __name__ == "__main__":
    unittest.main()
