"""Gemini review of a plan (council.py): the brief, the outcomes, and where it sits in the build.

A fake council script stands in for ~/.council/scripts/ask_gemini.py, so nothing is ever sent.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import council                                                 # noqa: E402
import lab                                                     # noqa: E402
from config import DEFAULTS                                    # noqa: E402
from tasks import Item, Proposal, parse_progress, plan_execute  # noqa: E402

PROPOSAL = """# Test app
Status: APPROVED

## Your notes
- my private note about my life

## What it is
An app that does a thing.

## Why it fits you
Personal reasons.

## Definition of done
- [ ] it works
"""
PROGRESS = "# Progress: Test app\nState: ACTIVE\n## Steps\n- [x] 01 a\n- [ ] 02 b\n"

FAKE = r'''
import json, sys
from pathlib import Path
args = sys.argv[1:]
session = Path(args[args.index("--session") + 1])
mode = Path("fake_mode.txt").read_text().strip()
session.mkdir(parents=True, exist_ok=True)
if mode == "warn" and "--accept-warnings" not in args:
    (session / "gate-01-gemini.json").write_text(json.dumps({"verdict": "WARN", "findings": [
        {"line": 3, "category": "place_name", "excerpt": "Ankara", "reason": "may name a real site",
         "severity": "WARN"}]}))
    print("privacy gate WARN", file=sys.stderr)
    sys.exit(2)
if mode == "fail":
    print("agy crashed", file=sys.stderr)
    sys.exit(1)
(session / "01-gemini.md").write_text("Verdict: mostly fine. Step 02 is too big.", encoding="utf-8")
(session / "meta.json").write_text(json.dumps({"model": "gemini-test"}))
'''


def prop(name, status="APPROVED"):
    return Proposal(name, name, status, "your idea", "", None)


class CouncilTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.lab, self.item_dir = root / "lab", root / "lab" / "x"
        self.item_dir.mkdir(parents=True)
        for name, text in (("PROPOSAL.md", PROPOSAL), ("PROGRESS.md", PROGRESS), ("PLAN.md", "# Plan\nSteps.\n")):
            (self.item_dir / name).write_text(text, encoding="utf-8")
        self.item = {"slug": "x", "proposal": "x.md", "kind": "app", "step_bases": {}}
        (self.item_dir / "item.json").write_text(json.dumps(self.item), encoding="utf-8")
        fake = root / "fake_ask.py"
        fake.write_text(FAKE, encoding="utf-8")
        self.real_script, council.SCRIPT = council.SCRIPT, fake

    def tearDown(self):
        council.SCRIPT = self.real_script
        self.tmp.cleanup()

    def mode(self, m):
        (self.item_dir / "fake_mode.txt").write_text(m, encoding="utf-8")

    def state(self):
        return json.loads((self.item_dir / "item.json").read_text(encoding="utf-8"))["council"]

    def test_brief_has_the_design_but_not_your_notes_or_reasons(self):
        brief = council.make_brief(self.item_dir)
        self.assertIn("An app that does a thing.", brief)
        self.assertIn("- [ ] 02 b", brief)
        self.assertIn("# Plan", brief)
        self.assertNotIn("private note", brief)
        self.assertNotIn("Personal reasons", brief)
        self.assertIn("Do not create, modify or delete files", brief)

    def test_review_arrives(self):
        self.mode("ok")
        ok, _ = council.run_review(self.item_dir, self.item, False, "", 2)
        self.assertTrue(ok)
        self.assertEqual((self.state()["state"], self.state()["model"]), ("reviewed", "gemini-test"))
        self.assertIn("too big", (self.item_dir / council.REVIEW).read_text(encoding="utf-8"))
        self.assertEqual((self.item_dir / ".council" / ".gitignore").read_text(), "*\n")   # never committed

    def test_privacy_warning_waits_for_you_and_never_sends_by_itself(self):
        self.mode("warn")
        ok, _ = council.run_review(self.item_dir, self.item, False, "", 2)
        self.assertFalse(ok)
        self.assertEqual(self.state()["state"], "warn")
        self.assertEqual(self.state()["findings"][0]["excerpt"], "Ankara")
        self.assertFalse((self.item_dir / council.REVIEW).exists())
        ok, _ = council.run_review(self.item_dir, self.item, True, "", 2)      # after you checked them
        self.assertTrue(ok)
        self.assertEqual(self.state()["state"], "reviewed")

    def test_failures_retry_then_give_up_and_build_on(self):
        self.mode("fail")
        self.assertFalse(council.run_review(self.item_dir, self.item, False, "", 2)[0])
        self.assertEqual(self.state()["state"], "failed")
        self.assertTrue(council.run_review(self.item_dir, self.item, False, "", 1)[0])
        self.assertEqual(self.state()["state"], "skipped")

    def test_strict_projects_are_never_sent(self):
        self.mode("ok")
        self.assertTrue(council.run_review(self.item_dir, self.item, False, "strict", 2)[0])
        self.assertEqual(self.state()["state"], "skipped")
        self.assertFalse((self.item_dir / ".council").exists())

    def test_phase(self):
        self.assertEqual(council.phase({}, True, True, True), "ask")
        self.assertEqual(council.phase({}, False, True, True), "")             # not ticked
        self.assertEqual(council.phase({}, True, False, True), "")             # no PLAN.md yet
        self.assertEqual(council.phase({}, True, True, False), "")             # nothing left to build
        for state, want in (("warn", "wait"), ("blocked", "wait"), ("accepted", "ask_accept"),
                            ("reviewed", "revise"), ("done", ""), ("skipped", ""), ("failed", "ask")):
            self.assertEqual(council.phase({"council": {"state": state}}, True, True, True), want, state)

    def test_load_items_reads_the_ticked_set(self):
        self.assertEqual(lab.load_items(self.lab)["x"].council, "")
        council.set_wanted(self.lab, "x", True)
        self.assertEqual(lab.load_items(self.lab)["x"].council, "ask")
        council.record(self.item_dir, self.item, state="warn")
        self.assertEqual(lab.load_items(self.lab)["x"].council, "wait")
        council.set_wanted(self.lab, "x", False)
        self.assertEqual(lab.load_items(self.lab)["x"].council, "")


class PlanExecuteTests(unittest.TestCase):
    """The review sits between planning and building: plan, (outline), council, revise, briefs and steps."""
    cfg = DEFAULTS
    progress = parse_progress(PROGRESS)

    def task(self, review):
        return plan_execute([prop("x.md")], {"x": Item("x", self.progress, council=review)}, {}, {}, self.cfg)

    def test_order(self):
        t = self.task("ask")
        self.assertEqual((t.data["phase"], t.cost, t.data["accept_warnings"]), ("council", 0, False))
        self.assertTrue(self.task("ask_accept").data["accept_warnings"])
        t = self.task("revise")
        self.assertEqual((t.data["phase"], t.cost), ("council_revise", self.cfg["costs"]["council_revise"]))
        self.assertIsNone(self.task("wait"))                                   # waiting for you
        self.assertEqual(self.task("").data["phase"], "brief")
        t = plan_execute([prop("x.md")], {"x": Item("x", self.progress, needs_outline=True, council="ask")},
                         {}, {}, self.cfg)
        self.assertEqual(t.data["phase"], "outline")                           # the outline comes first


if __name__ == "__main__":
    unittest.main()
