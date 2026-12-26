"""Acceptance tests of step 43 (G6 brief, recipe 1.6): the guide book.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import unittest

if not (support.CODE / "steps" / "43-report.md").exists():
    raise unittest.SkipTest("step 43 isn't built yet (no v2\\steps\\43-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import phases  # noqa: E402
from thinkerer.engine.phases import RunResult  # noqa: E402
from thinkerer.flows import guide, maps, privacy, rules  # noqa: E402
from thinkerer.store import apps, files, ideas, journal, timeline  # noqa: E402
from thinkerer.store import work as work_store  # noqa: E402

NOW = support.NOW
PROGRESS = "# Progress\nState: ACTIVE\n\n## Steps\n- [ ] 01 x: x.py (part: ear) (about 5% of a window)\n- [ ] 02 y: y.py (part: ear) (about 5% of a window)\n"
GUIDE = """# Guide: Tuner

## Before you approve
- There is no phone app.

## In short
It hears the note you play.

## Part: ear
You play, it shows the note.
"""


class Reading(unittest.TestCase):
    def test_the_hash_is_v1s(self):
        """Approved stays approved: line ends and trailing spaces don't count, and the digits are v1's."""
        for text in ("# Guide\n\nHello\n", "# Guide  \r\n\r\nHello\r\n\r\n"):
            self.assertEqual(guide.text_hash(text), "ea28a100d56e3eca")          # v1's guide_hash of it
        self.assertNotEqual(guide.text_hash("# Guide\n\nHello\n"), guide.text_hash("# Guide\n\nHello!\n"))

    def test_its_parts(self):
        """W010, W011: the general page, a section for each part, and what names none is loose."""
        m = maps.Map(title="Tuner")
        maps.add_part(m, "Ear")
        got = guide.split(GUIDE + "\n## Part: ear\nAgain.\n\n## Part: nose\nNo such part.\n", m)
        self.assertIn("There is no phone app.", got.general)
        self.assertEqual(got.parts, {"ear": "You play, it shows the note."})
        self.assertEqual(len(got.loose), 2)
        self.assertEqual(guide.step_numbers([3, 4, 5, 9]), "steps 03–05, 09")
        self.assertEqual(guide.step_numbers([3]), "step 03")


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
        if hasattr(guide, "missing"):               # step 116's
            whole = support.mock.patch.object(guide, "missing", return_value=[])
            whole.start()
            self.addCleanup(whole.stop)

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def next(self):
        return guide.guide_part(self.ctx, self.ctx.config, self.work())

    def run_it(self, text, stop="finished"):
        task = self.next()
        phase = phases.REGISTRY.get("guide")
        phase.setup(self.ctx, task)
        phase.prompt(self.ctx, task)
        if text is not None:
            files.write_text(self.folder / "GUIDE.md", text)
        return phase.settle(self.ctx, task, RunResult(run_id="r1", stop=stop, started=NOW, ended=NOW + 9))

    def shown(self):
        return guide.text_hash(files.read_text(self.folder / "GUIDE.md"))

    def approve(self, **more):
        guide.approve(self.ctx, "tuner", "a-tuner", shown=self.shown(), **more)


class Writing(Base):
    def test_nothing_goes_on_before_the_user_approves(self):
        """W012, W013: the run, then the user, then the briefs."""
        self.assertEqual(self.next().phase, "guide")
        self.assertTrue(self.run_it(GUIDE).ok)
        self.assertEqual(guide.state(self.folder), "unapproved")
        self.assertEqual(self.next().stage, "guide_unapproved")
        self.approve()
        self.assertEqual((guide.state(self.folder), self.next()), ("ok", None))

    def test_a_cut_run_leaves_a_draft(self):
        """S036: never a guide to approve; the next run is told to finish it."""
        self.assertFalse(self.run_it(GUIDE, stop="wrap-up: the quota").ok)
        self.assertEqual(guide.state(self.folder), "missing")
        self.assertEqual(files.read_text(self.folder / ".guide" / "draft.md"), GUIDE)
        task = self.next()
        self.assertIn("draft.md", phases.REGISTRY.get("guide").prompt(self.ctx, task))
        self.assertTrue(self.run_it(GUIDE).ok)
        self.assertFalse((self.folder / ".guide" / "draft.md").exists())

    def test_a_run_that_wrote_nothing(self):
        """What stood there before isn't this run's."""
        self.assertFalse(self.run_it(None).ok)

    def test_a_guide_from_v1_stays_approved(self):
        """A migrated record is enough, byte for byte, whatever it says besides."""
        files.write_text(self.folder / "GUIDE.md", GUIDE)
        files.write_json(self.folder / ".guide" / "state.json", {"approved": True, "agreed": "0" * 16, "map": "", "approved_at": 1})
        before = (self.folder / ".guide" / "state.json").read_bytes()
        self.assertEqual((guide.state(self.folder), self.next()), ("ok", None))
        self.assertEqual((self.folder / ".guide" / "state.json").read_bytes(), before)


class Approving(Base):
    def setUp(self):
        super().setUp()
        self.run_it(GUIDE)

    def test_it_is_one_action_that_can_be_taken_back(self):
        """W029: with a line in the conversation; Take it back asks again."""
        self.approve()
        self.assertTrue(any("guide" in str(e.get("text")).lower() for e in timeline.read(self.ctx, app="tuner")))
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.assertEqual(guide.state(self.folder), "unapproved")

    def test_only_what_the_user_read(self):
        """Another text than the one the page showed is refused."""
        old = self.shown()
        files.write_text(self.folder / "GUIDE.md", GUIDE + "\nAnd it costs money.\n")
        with self.assertRaises(work_store.WorkError):
            guide.approve(self.ctx, "tuner", "a-tuner", shown=old)
        self.assertEqual(guide.state(self.folder), "unapproved")

    def test_it_waits_for_an_open_question(self):
        """W031, E87: what the user hasn't answered may change the guide."""
        work_store.update_item(self.ctx, "tuner", "a-tuner", {"questions": [
            {"id": "q1", "check": "plan", "kind": "money", "text": "Paid?", "advice": "no", "at": NOW, "answer": None, "answered": None}]})
        self.assertTrue(guide.waits(self.ctx, "tuner", "a-tuner"))
        with self.assertRaises(work_store.WorkError):
            self.approve()

    def test_who_may_check_a_strict_app_is_asked(self):
        """Safety: an app that is strict because of another one's data is approved only with a choice, and gets that one."""
        files.write_json(self.records / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here", "strict_from": ["quiet"]})
        files.write_json(self.records / "rules.json", {"rules": {"privacy": "strict"}, "history": []})
        with self.assertRaises(work_store.WorkError):
            self.approve()
        self.approve(checks=False)
        self.assertEqual(guide.state(self.folder), "ok")
        self.assertIsNot(apps.settings_of(self.ctx, "tuner").get("gemini_checks"), True)

    def test_a_yes_to_the_other_family_needs_what_the_page_showed(self):
        """Safety: `checks=True` sends plans to Google, so it is taken only with the hash of what the user read."""
        files.write_json(self.records / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here", "strict_from": ["quiet"]})
        files.write_json(self.records / "rules.json", {"rules": {"privacy": "strict"}, "history": []})
        with self.assertRaises((rules.RuleError, work_store.WorkError)):
            self.approve(checks=True)
        self.assertEqual(guide.state(self.folder), "unapproved")
        self.approve(checks=True, h=privacy.asked(self.ctx, "tuner", "gemini_checks", True).h)
        self.assertEqual(guide.state(self.folder), "ok")
        self.assertIs(apps.settings_of(self.ctx, "tuner").get("gemini_checks"), True)


if __name__ == "__main__":
    unittest.main()
