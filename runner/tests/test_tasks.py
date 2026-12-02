"""Inbox and proposal parsing, decision detection and task planning (SPEC.md section 5)."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import DEFAULTS                          # noqa: E402
from tasks import (Proposal, detect_decisions, parse_inbox, parse_proposal,  # noqa: E402
                   plan_tasks, slugify, unique_slug)

INBOX = """# Inbox
Intro text with - a dash.

## Your ideas

- My own idea: do a thing
-
-

## Gemini's suggestions
From Gemini.

- FEA teaching sandbox: a GUI. (Gemini suggested pure MATLAB.)
- Second Gemini idea

## Other
- ignored bullet
"""

PROPOSAL = """# FEA Teaching Sandbox
Status: approved   (changed by you)
Origin: Gemini's suggestion
Inbox line: "FEA teaching sandbox: a GUI."
Priority: 2
Cost estimate: about 1 window over 5 steps

## Your notes
"""


def prop(name, status, title=None):
    return Proposal(name, title or name, status, "", "", None)


class ParsingTests(unittest.TestCase):
    def test_inbox_sections_and_order(self):
        self.assertEqual(parse_inbox(INBOX), [
            ("your idea", "My own idea: do a thing"),
            ("Gemini's suggestion", "FEA teaching sandbox: a GUI. (Gemini suggested pure MATLAB.)"),
            ("Gemini's suggestion", "Second Gemini idea"),
        ])

    def test_proposal_fields(self):
        p = parse_proposal("fea.md", PROPOSAL)
        self.assertEqual((p.title, p.status, p.priority), ("FEA Teaching Sandbox", "APPROVED", 2))
        self.assertEqual(p.inbox_line, "FEA teaching sandbox: a GUI.")

    def test_slugify(self):
        self.assertEqual(slugify("FEA teaching sandbox: a zero-dependency GUI"), "fea-teaching-sandbox")
        self.assertEqual(slugify("Raw-telemetry endurance analytics dashboard (Python): grade"),
                         "raw-telemetry-endurance-analytics-dashboard")
        self.assertEqual(slugify("bir fikir olmadan çok uzun bir satır yazmak gerekir mi"),
                         "bir-fikir-olmadan-cok-uzun-bir")
        self.assertEqual(slugify("Işık ölçer: güneş"), "isik-olcer")
        self.assertEqual(slugify("!!!"), "idea")
        self.assertEqual(unique_slug("a", {"a.md", "a-2.md"}), "a-3")


class DecisionTests(unittest.TestCase):
    def test_first_sight_of_claudes_proposal_is_not_a_decision(self):
        seen, decisions = detect_decisions([prop("a.md", "PROPOSED")], {}, 100)
        self.assertEqual(decisions, [])
        self.assertEqual(seen["a.md"]["status"], "PROPOSED")

    def test_user_status_change_is_recorded_once(self):
        seen, _ = detect_decisions([prop("a.md", "PROPOSED")], {}, 100)
        seen, decisions = detect_decisions([prop("a.md", "REJECTED")], seen, 200)
        self.assertEqual([(d["from"], d["to"], d["learned"]) for d in decisions],
                         [("PROPOSED", "REJECTED", False)])
        _, again = detect_decisions([prop("a.md", "REJECTED")], seen, 300)
        self.assertEqual(again, [])

    def test_claude_setting_proposed_after_revise_is_not_a_decision(self):
        seen = {"a.md": {"status": "REVISE", "since": 1}}
        _, decisions = detect_decisions([prop("a.md", "PROPOSED")], seen, 2)
        self.assertEqual(decisions, [])


class PlanTests(unittest.TestCase):
    cfg = DEFAULTS
    inbox = [("your idea", "Mine: x"), ("Gemini's suggestion", "Theirs: y")]

    def plan(self, proposals=(), inbox_map=None, attempts=None, last=None, cfg=None):
        return plan_tasks(self.inbox, list(proposals), inbox_map or {}, attempts or {}, last,
                          cfg or self.cfg, 10_000_000)

    def test_revise_comes_before_propose(self):
        tasks = self.plan([prop("r.md", "REVISE")])
        self.assertEqual([t.kind for t in tasks], ["revise", "propose"])

    def test_propose_takes_first_unprocessed_line(self):
        tasks = self.plan(inbox_map={"Mine: x": {}})
        self.assertEqual(tasks[0].data["line"], "Theirs: y")
        self.assertEqual(tasks[0].data["origin"], "Gemini's suggestion")
        self.assertEqual(tasks[0].data["file"], "theirs.md")

    def test_file_name_avoids_existing_proposal(self):
        tasks = self.plan([prop("mine.md", "REJECTED")])
        self.assertEqual(tasks[0].data["file"], "mine-2.md")

    def test_open_proposal_cap(self):
        five = [prop(f"p{i}.md", "PROPOSED") for i in range(5)]
        self.assertEqual(self.plan(five), [])
        self.assertEqual(len(self.plan(five[:4])), 1)

    def test_failed_attempts_skip_a_line(self):
        tasks = self.plan(attempts={"propose:Mine: x": 2})
        self.assertEqual(tasks[0].data["line"], "Theirs: y")

    def test_suggestion_only_when_inbox_is_done_and_once_a_week(self):
        done = {"Mine: x": {}, "Theirs: y": {}}
        self.assertEqual([t.kind for t in self.plan(inbox_map=done)], ["suggest"])
        self.assertEqual(self.plan(inbox_map=done, last=10_000_000 - 3600), [])
        self.assertEqual(self.plan(inbox_map=done, attempts={"suggest:": 2}), [])
        cfg = copy.deepcopy(self.cfg)
        cfg["runs"]["claude_suggestions_per_week"] = 0
        self.assertEqual(self.plan(inbox_map=done, cfg=cfg), [])


if __name__ == "__main__":
    unittest.main()
