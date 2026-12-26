"""Acceptance tests of step 116 (G6 brief, recipe 1.6): what the guide book asks.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import unittest

if not (support.CODE / "steps" / "116-report.md").exists():
    raise unittest.SkipTest("step 116 isn't built yet (no v2\\steps\\116-report.md)")

from acceptance.test_step42 import PLAN as WHOLE, PROGRESS  # noqa: E402

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.flows import guide  # noqa: E402
from thinkerer.store import files, journal, plans  # noqa: E402
from thinkerer.store import work as work_store  # noqa: E402

NOW = support.NOW
SOURCES = """
## Where each promise comes from
- P1, you said: "show me the note I play"
- P2, I decided: every app of yours keeps one.
- P3, I knew from your page about you: calm pages.
"""


class Base(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.records = self.root / "projects" / "tuner"
        self.folder = self.records / "work" / "a-tuner"
        (self.root / "ideas").mkdir()
        files.write_json(self.records / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here"})
        said = "# Tuner\nStatus: APPROVED\nPriority:\n\n## Your notes\n- show me the note I play\n\n## What it is\nx\n"
        files.write_text(self.records / "proposals" / "a-tuner.md", said)
        files.write_text(self.folder / "PROPOSAL.md", said)
        files.write_json(self.folder / "item.json", {"id": "a-tuner", "app": "tuner", "kind": "app", "created": NOW, "last_run": None})
        files.write_json(self.folder / "form.json", {"chosen": ["page"]})
        files.write_text(self.folder / "PLAN.md", WHOLE)
        files.write_text(self.folder / "PROGRESS.md", PROGRESS)

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def lines(self):
        return dict(guide.asks(self.ctx, self.ctx.config, self.work()))

    def whole(self):
        """A guide with every line of the program's, as the run is told to put them."""
        asked = "\n".join(f"- {line}" for line in self.lines().values())
        return f"# Guide: Tuner\n\n## Before you approve\n- One.\n\n### What you agree to\n{asked}\n\n## In short\nx\n{SOURCES}"


class Asking(Base):
    def test_everything_is_asked_at_once(self):
        """E43: the language, the packages, the internet, the reach, the checks, the estimate and the use log."""
        text = "\n".join(self.lines().values())
        for want in ("Python", "mypy", "flask", "package", "its own folder", "%", "log"):
            self.assertIn(want, text)
        self.assertNotIn("isn't checked yet", text)
        work_store.update_item(self.ctx, "tuner", "a-tuner", {"owed": [{"key": "plan", "at": NOW, "why": "weekly usage"}]})
        self.assertGreater(len("\n".join(self.lines().values())), len(text))

    def test_a_guide_that_leaves_one_out(self):
        """E43: it is sent back with what is missing; with everything there nothing is."""
        whole = self.whole()
        self.assertEqual(guide.missing(self.ctx, self.work(), whole), [])
        for line in self.lines().values():
            got = guide.missing(self.ctx, self.work(), whole.replace(f"- {line}\n", ""))
            self.assertEqual(len(got), 1, line)

    def test_where_each_promise_comes_from(self):
        """E79: every promise has its source, and "you said" only what the user said."""
        got = guide.sources(SOURCES)
        self.assertEqual([(s.promise, s.how) for s in got], [("P1", "said"), ("P2", "decided"), ("P3", "knew")])
        whole = self.whole()
        self.assertTrue(guide.missing(self.ctx, self.work(), whole.replace("- P2, I decided: every app of yours keeps one.\n", "")))
        self.assertTrue(guide.missing(self.ctx, self.work(), whole.replace("show me the note I play", "make it purple")))

    def test_the_estimate_counts_the_fixes(self):
        """RECIPE 19.3: the steps, the briefs, the checks and a third of the steps for the fixes; a Look group has no trial; approving saves estimate and stop_at."""
        cost = self.ctx.config["costs"]
        work = self.work()
        got = guide.estimate(self.ctx.config, work.progress, work_store.parse_groups(WHOLE), forms=["page"])
        steps = 5 + 6 + 4
        least = steps + steps / 3 + work_store.brief_cost(cost, 2) + work_store.brief_cost(cost, 1)
        self.assertGreater(got, least)
        self.assertLess(got, least + 6 * cost["check"] + 2 * cost["trial"])
        whole = self.whole()
        files.write_text(self.folder / "GUIDE.md", whole)
        files.write_json(self.folder / ".guide" / "state.json", {"approved": False, "agreed": guide.text_hash(whole)})
        guide.approve(self.ctx, "tuner", "a-tuner", shown=guide.text_hash(whole))
        item = self.work().item
        self.assertAlmostEqual(item["estimate"]["approved"], got, places=2)
        self.assertAlmostEqual(item["stop_at"], 2 * item["estimate"]["approved"], places=2)
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.assertNotIn("stop_at", self.work().item)


class Phone(Base):
    def test_a_phone_app_works_with_the_pc_off(self):
        """E70: an Android plan without that promise is sent back, and one that leaves it to the user's eye too."""
        plan = WHOLE.replace("- Start (page): `python3 -m app --port 8123` at http://127.0.0.1:8123/",
                             "- Start (android): `gradle --offline assembleDebug` makes dist/app.apk\n- Permissions: none")
        progress = work_store.parse_progress(PROGRESS)

        def found(text):
            return plans.problems(text, progress, forms=["android"], strict=False, exists=lambda n: False)

        self.assertTrue(any("PC off" in line for line in found(plan)), found(plan))
        good = plan.replace("- P1: It shows the note you play.", "- P1: It works with the PC off.")
        self.assertEqual([line for line in found(good) if "PC off" in line], [])
        self.assertTrue(any("PC off" in line for line in found(good.replace("with the PC off.", "with the PC off. (judged by the user)"))))


if __name__ == "__main__":
    unittest.main()
