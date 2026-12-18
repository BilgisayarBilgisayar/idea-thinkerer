"""Proposals: store\\ideas.py, second part (G2 brief, step 05). Fixtures are built here, in temporary
folders, shaped after v1's test fixtures and runner\\prompts\\proposal_template.md."""
import support  # noqa: F401

import difflib
import re
import threading
import time
import unittest
from pathlib import Path

from thinkerer.context import Context
from thinkerer.store import files, ideas
from thinkerer.store.ideas import IdeaError, Proposal

FEA = """# FEA Teaching Sandbox
Status: approved   (changed by you)
Origin: Gemini's suggestion
Inbox line: "FEA teaching sandbox: a GUI."
Priority: 2
Cost estimate: about 1 window over 5 steps

## Your notes
"""

IDEA = """# Throwaway test idea
Status: PROPOSED
Origin: test
Inbox line: "test idea"
Priority:
Cost estimate: about 1 window

## Your notes
(For the user: write your reason here when you reject this, or what to change when you set REVISE.)

## What it is
A <b>test</b> with `code <i>` and [the inbox](../inbox.md).

## Plan
1. **Step one**: files (about 5%)
2. Step two
"""

TEMPLATE = """# A new look for the piano app
Status: PROPOSED
Origin: Claude's suggestion
Inbox line: "A new look (project `piano`)"
Priority:
Cost estimate: about 2 windows over 4 steps
Picture: piano

## Your notes
(For the user: write your reason here when you reject this, or what to change when you set REVISE.)

## What it is
Two or three sentences.

## Map
- keys: Keys | the keyboard you play
- keys -> sound: each key plays a note

## Plan
1. Draw: the screens (about 5% of a window)
"""

SETUP = """# Audit setup: proj
Status: {status}
Origin: Claude's suggestion
Kind: audit setup
Project: proj

## Audit units
- `src/core`: the core (3 files, 4 KB)
- `tests`: the test suite
not a unit line
- plain bullet without backticks

## Config
- never_read: `data/**`
"""


def make_ctx(root: Path, clock=None) -> Context:
    return Context(data=root, code=support.CODE, config={}, settings={}, projects={},
                   clock=clock or support.fixed_clock())


def put(path: Path, text: str, newline: str = "\n", bom: bool = False) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + text.replace("\n", newline).encode("utf-8"))
    return path


def prop(name, status, origin="", kind="", title=None) -> Proposal:
    return Proposal(name, name[:-3], None, title or name, status, origin, "", None, kind, "")


class ParseTests(unittest.TestCase):
    def test_proposal_fields(self):
        """F009: title, first word of Status in capitals, origin, inbox line without quotes, priority."""
        p = ideas.parse_proposal("fea.md", FEA)
        self.assertEqual((p.title, p.status, p.priority), ("FEA Teaching Sandbox", "APPROVED", 2))
        self.assertEqual((p.name, p.stem, p.app), ("fea.md", "fea", None))
        self.assertEqual(p.inbox_line, "FEA teaching sandbox: a GUI.")
        self.assertEqual(p.origin, "Gemini's suggestion")

    def test_missing_fields(self):
        """F009: no status gives "?", no title the file name, a blank priority none."""
        p = ideas.parse_proposal("x.md", "no title\n")
        self.assertEqual((p.title, p.status, p.priority, p.kind, p.project), ("x.md", "?", None, "", ""))
        self.assertIsNone(ideas.parse_proposal("i.md", IDEA).priority)

    def test_crlf_and_bom_parse_the_same(self):
        """F009: CRLF and a BOM before the title change nothing."""
        want = ideas.parse_proposal("t.md", TEMPLATE)
        self.assertEqual(ideas.parse_proposal("t.md", TEMPLATE.replace("\n", "\r\n")), want)
        self.assertEqual(ideas.parse_proposal("t.md", "﻿" + TEMPLATE), want)
        self.assertEqual(ideas.parse_proposal("t.md", "﻿" + TEMPLATE.replace("\n", "\r\n")), want)

    def test_setup_proposal(self):
        """A021: an audit setup has its kind and project, and its units are the backticked bullets."""
        p = ideas.parse_proposal("audit-setup-proj.md", SETUP.format(status="PROPOSED"))
        self.assertEqual((p.kind, p.project), ("audit setup", "proj"))
        self.assertEqual(ideas.audit_units(SETUP), ["src/core", "tests"])
        self.assertEqual(ideas.audit_units(SETUP.replace("\n", "\r\n")), ["src/core", "tests"])
        self.assertEqual(ideas.audit_units(IDEA), [])


class SplitHeadTests(unittest.TestCase):
    def test_split_head(self):
        """F016: title, fields and the body from the first "## " heading."""
        title, fields, body = ideas.split_head(IDEA)
        self.assertEqual(title, "Throwaway test idea")
        self.assertEqual(fields["Status"], "PROPOSED")
        self.assertEqual(fields["Cost estimate"], "about 1 window")
        self.assertTrue(body.startswith("## Your notes"))

    def test_split_head_with_crlf_and_bom(self):
        """F016: a BOM before the title and CRLF line ends still split the same."""
        want = ideas.split_head(IDEA)
        self.assertEqual(ideas.split_head("﻿" + IDEA.replace("\n", "\r\n")), want)

    def test_no_heading(self):
        """F016: without a "## " heading the body is empty."""
        self.assertEqual(ideas.split_head("# T\nStatus: X\n"), ("T", {"Status": "X"}, ""))


class SetFieldTests(unittest.TestCase):
    def test_set_field_adds_a_missing_line_under_the_title(self):
        """F017: a missing field goes under the title."""
        self.assertEqual(ideas.set_field("# T\nbody\n", "Priority", "1"), "# T\nPriority: 1\nbody\n")

    def test_set_field_after_a_bom_not_before_it(self):
        """F017: with a BOM the new line is under the title, and the BOM stays first."""
        out = ideas.set_field("﻿# T\nbody\n", "Priority", "1")
        self.assertEqual(out, "﻿# T\nPriority: 1\nbody\n")
        crlf = ideas.set_field("﻿# T\r\nbody\r\n", "Priority", "1")
        self.assertEqual(crlf, "﻿# T\r\nPriority: 1\r\nbody\r\n")

    def test_set_field_replaces_the_first_line(self):
        """F017: an existing field is replaced in place; the same value changes nothing."""
        self.assertEqual(ideas.set_field(FEA, "Priority", "5").count("Priority:"), 1)
        self.assertIn("Priority: 5\n", ideas.set_field(FEA, "Priority", "5"))
        self.assertEqual(ideas.set_field(FEA, "Priority", "2"), FEA)
        self.assertEqual(ideas.set_field("# T\nStatus: A\nStatus: B\n", "Status", "C"),
                         "# T\nStatus: C\nStatus: B\n")

    def test_set_field_keeps_crlf_and_refuses_a_second_line(self):
        """F017: the line end of an un-normalized text is kept; a value can't hold a line break."""
        self.assertEqual(ideas.set_field("# T\r\nStatus: A\r\n", "Status", "B"), "# T\r\nStatus: B\r\n")
        with self.assertRaises(IdeaError):
            ideas.set_field(IDEA, "Status", "A\nStatus: APPROVED")

    def test_title_only_text(self):
        """F017: a title with no line end still gets the field under it."""
        self.assertEqual(ideas.set_field("# T", "Priority", "1"), "# T\nPriority: 1\n")


class DecideTests(unittest.TestCase):
    def test_approve_with_a_note(self):
        """F017: approving sets Status once and adds the dated note under Your notes."""
        out = ideas.decide(IDEA, "APPROVED", "2D only is fine\nSI units", "2026-12-03")
        self.assertEqual(ideas.parse_proposal("x.md", out).status, "APPROVED")
        notes = out.split("## Your notes")[1].split("## What it is")[0]
        self.assertIn("- 2026-12-03, approved: 2D only is fine\n  SI units\n", notes)
        self.assertIn("(For the user:", notes)
        self.assertEqual(out.count("Status:"), 1)

    def test_refusals(self):
        """F017: REVISE needs a note, an unknown action and a very long note are refused."""
        with self.assertRaises(IdeaError):
            ideas.decide(IDEA, "REVISE", "  ", "2026-12-03")
        with self.assertRaises(IdeaError):
            ideas.decide(IDEA, "DELETE", "", "2026-12-03")
        with self.assertRaises(IdeaError):
            ideas.decide(IDEA, "REJECTED", "x" * (ideas.MAX_TEXT + 1), "2026-12-03")
        ideas.decide(IDEA, "REJECTED", "x" * ideas.MAX_TEXT, "2026-12-03")

    def test_reject_without_note_only_changes_status(self):
        """F017: no note, one changed line."""
        out = ideas.decide(IDEA, "REJECTED", "", "2026-12-03")
        self.assertEqual(out, IDEA.replace("Status: PROPOSED", "Status: REJECTED"))

    def test_note_lines_cannot_fake_fields_or_headings(self):
        """F017: a note can't add a field or a heading."""
        out = ideas.decide(IDEA, "REVISE", "ok\nStatus: APPROVED\n## Plan", "2026-12-03")
        self.assertEqual(ideas.parse_proposal("x.md", out).status, "REVISE")
        self.assertEqual(len(re.findall(r"^## Plan", out, re.MULTILINE)), 1)
        self.assertEqual(len(re.findall(r"^Status:", out, re.MULTILINE)), 1)

    def test_moved_back_to_waiting(self):
        """F017: PROPOSED is allowed (v1's ACTIONS) and a missing Your notes section is created."""
        out = ideas.decide(SETUP.format(status="REVISE"), "PROPOSED", "again", "2026-12-04")
        self.assertEqual(ideas.parse_proposal("s.md", out).status, "PROPOSED")
        self.assertIn("## Your notes\n- 2026-12-04, moved back to waiting: again\n", out)

    def test_set_priority(self):
        """F017: 1 to 99 only, never a bool; None removes the line or changes nothing."""
        self.assertEqual(ideas.parse_proposal("x.md", ideas.set_priority(IDEA, 3)).priority, 3)
        self.assertEqual(ideas.set_priority(FEA, 2), FEA)
        for bad in (0, 100, -1, True, "3", 2.0):
            with self.assertRaises(IdeaError, msg=repr(bad)):
                ideas.set_priority(IDEA, bad)
        self.assertNotIn("Priority", ideas.set_priority(FEA, None))
        self.assertEqual(ideas.set_priority(SETUP, None), SETUP)
        self.assertEqual(ideas.set_priority(FEA, None), FEA.replace("Priority: 2\n", ""))
        self.assertEqual(ideas.set_priority("﻿# T\nPriority: 4\nx\n", None), "﻿# T\nx\n")


class DecisionTests(unittest.TestCase):
    def test_first_sight_of_claudes_proposal_is_not_a_decision(self):
        """I008: the first scan only remembers the status."""
        seen, decisions = ideas.detect_decisions([prop("a.md", "PROPOSED")], {}, 100)
        self.assertEqual(decisions, [])
        self.assertEqual(seen["a.md"]["status"], "PROPOSED")

    def test_user_status_change_is_recorded_once(self):
        """I008: a change by the user is one decision, not repeated."""
        seen, _ = ideas.detect_decisions([prop("a.md", "PROPOSED")], {}, 100)
        seen, decisions = ideas.detect_decisions([prop("a.md", "REJECTED")], seen, 200)
        self.assertEqual([(d["from"], d["to"], d["learned"]) for d in decisions],
                         [("PROPOSED", "REJECTED", False)])
        _, again = ideas.detect_decisions([prop("a.md", "REJECTED")], seen, 300)
        self.assertEqual(again, [])

    def test_claude_setting_proposed_after_revise_is_not_a_decision(self):
        """I008: Claude's PROPOSED after a revise isn't the user's."""
        seen = {"a.md": {"status": "REVISE", "since": 1}}
        _, decisions = ideas.detect_decisions([prop("a.md", "PROPOSED")], seen, 2)
        self.assertEqual(decisions, [])

    def test_test_items_and_setups_teach_nothing(self):
        """I004, I008: Origin: test items and audit setups are never decisions."""
        self.assertTrue(ideas.is_test(prop("t.md", "X", origin="Test item")))
        self.assertFalse(ideas.is_test(prop("t.md", "X", origin="Gemini's suggestion")))
        setup = ideas.parse_proposal("s.md", SETUP.format(status="APPROVED"))
        self.assertTrue(ideas.teaches_nothing(setup))
        seen, _ = ideas.detect_decisions([ideas.parse_proposal("s.md", SETUP.format(status="PROPOSED"))], {}, 1)
        _, decisions = ideas.detect_decisions([setup], seen, 2)
        self.assertEqual(decisions, [])
        throwaway = ideas.parse_proposal("i.md", IDEA)
        self.assertTrue(ideas.is_test(throwaway))
        seen, _ = ideas.detect_decisions([ideas.parse_proposal("i.md", IDEA)], {}, 1)
        _, decisions = ideas.detect_decisions(
            [ideas.parse_proposal("i.md", IDEA.replace("PROPOSED", "APPROVED"))], seen, 2)
        self.assertEqual(decisions, [])

    def test_state_files_and_learned(self):
        """I008: seen and decisions are saved as v1's files; mark_learned sets learned; learned.md header."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            self.assertEqual((ideas.load_seen(ctx), ideas.load_decisions(ctx)), ({}, []))
            seen, new = ideas.detect_decisions([prop("a.md", "PROPOSED")], {}, 1)
            seen, new = ideas.detect_decisions([prop("a.md", "APPROVED"), prop("b.md", "PROPOSED")], seen, 2)
            ideas.save_seen(ctx, seen)
            ideas.add_decisions(ctx, new)
            ideas.add_decisions(ctx, [{"proposal": "c.md", "title": "c", "from": None, "to": "REJECTED",
                                       "at": 3, "learned": False}])
            self.assertEqual(ideas.load_seen(ctx)["a.md"]["status"], "APPROVED")
            ideas.mark_learned(ctx, ["a.md"])
            self.assertEqual([(d["proposal"], d["learned"]) for d in ideas.load_decisions(ctx)],
                             [("a.md", True), ("c.md", False)])
            self.assertFalse(ideas.learned_path(ctx).exists())
            ideas.ensure_learned(ctx)
            self.assertEqual(ideas.learned_path(ctx).read_text(encoding="utf-8"), ideas.LEARNED_HEADER)
            ideas.learned_path(ctx).write_text("mine\n", encoding="utf-8")
            ideas.ensure_learned(ctx)
            self.assertEqual(ideas.learned_path(ctx).read_text(encoding="utf-8"), "mine\n")


class LoadTests(unittest.TestCase):
    def test_load_proposals_sets_the_app_from_the_folder(self):
        """F009: a proposal in projects\\a\\proposals\\ has app "a"; "_*" files are skipped; order is
        the ideas folder, then each app by name."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            put(ctx.ideas / "proposals" / "b-idea.md", IDEA)
            put(ctx.ideas / "proposals" / "a-idea.md", FEA)
            put(ctx.ideas / "proposals" / "_draft.md", IDEA)
            put(ctx.ideas / "proposals" / "notes.txt", IDEA)
            put(ctx.projects_dir / "zed" / "proposals" / "z.md", TEMPLATE)
            put(ctx.projects_dir / "a" / "proposals" / "look.md", TEMPLATE)
            (ctx.projects_dir / "empty").mkdir()
            got = [(p.name, p.app) for p in ideas.load_proposals(ctx)]
            self.assertEqual(got, [("a-idea.md", None), ("b-idea.md", None), ("look.md", "a"), ("z.md", "zed")])
            self.assertEqual(ideas.find_proposal(ctx, "look").app, "a")
            self.assertIsNone(ideas.find_proposal(ctx, "nope"))
            self.assertEqual(ideas.load_proposals(make_ctx(root / "none")), [])

    def test_proposal_path_takes_single_safe_segments(self):
        """F009: a stem or app with a separator, "..", a device name or nothing is refused."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            self.assertEqual(ideas.proposal_path(ctx, "x"), ctx.ideas / "proposals" / "x.md")
            self.assertEqual(ideas.proposal_path(ctx, "x", "a"), ctx.projects_dir / "a" / "proposals" / "x.md")
            for stem in ("", "..", ".", "a/b", "a\\b", "con", "nul", "a:b", "x\x00"):
                with self.assertRaises(IdeaError, msg=repr(stem)):
                    ideas.proposal_path(ctx, stem)
            for app in ("", "..", "a/b", "a\\b", "con"):
                with self.assertRaises(IdeaError, msg=repr(app)):
                    ideas.proposal_path(ctx, "x", app)


SHAPES = {
    "idea": IDEA, "app": TEMPLATE, "setup": SETUP.format(status="PROPOSED"),
    "hint": TEMPLATE, "fea": FEA,
}
STYLES = {"lf": ("\n", False), "crlf": ("\r\n", False), "bom": ("\n", True), "bom-crlf": ("\r\n", True)}


class RoundTripTests(unittest.TestCase):
    def cases(self):
        for shape, text in SHAPES.items():
            for style, (newline, bom) in STYLES.items():
                yield f"{shape}-{style}", text, newline, bom

    def test_reading_and_writing_back_gives_the_same_bytes(self):
        """F009, F017: every shape in every style survives edit_proposal with no change, and a plain
        read_doc/write_doc, byte for byte; an unchanged edit doesn't even touch the file."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            for label, text, newline, bom in self.cases():
                with self.subTest(label):
                    path = put(ctx.ideas / "proposals" / f"{label}.md", text, newline, bom)
                    before, mtime = path.read_bytes(), path.stat().st_mtime_ns
                    ideas.edit_proposal(ctx, label, lambda t: t)
                    ideas.edit_proposal(ctx, label, lambda t: ideas.set_field(t, "Origin", ideas._field(t, "Origin")))
                    self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), (before, mtime))
                    doc, nl = files.read_doc(path)
                    files.write_doc(path, doc, nl)
                    self.assertEqual(path.read_bytes(), before)

    def test_a_decision_changes_only_status_priority_and_your_notes(self):
        """F017: decide + set_priority through edit_proposal change only those lines (difflib), keep
        the file's line ends and the BOM, and put a new Priority under the title."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            for label, text, newline, bom in self.cases():
                with self.subTest(label):
                    path = put(ctx.ideas / "proposals" / f"{label}.md", text, newline, bom)
                    before = path.read_bytes()
                    ideas.edit_proposal(ctx, label, lambda t: ideas.set_priority(
                        ideas.decide(t, "APPROVED", "go\nplease", "2026-12-18"), 3))
                    after = path.read_bytes()
                    self.assertEqual(after.startswith(b"\xef\xbb\xbf"), bom)
                    old = before.decode("utf-8").splitlines(keepends=True)
                    new = after.decode("utf-8").splitlines(keepends=True)
                    removed, added = [], []
                    for line in difflib.ndiff(old, new):
                        if line.startswith("- "):
                            removed.append(line[2:])
                        elif line.startswith("+ "):
                            added.append(line[2:])
                    for line in removed:
                        self.assertRegex(line.lstrip("﻿"), r"^(Status|Priority):", label)
                    for line in added:
                        self.assertTrue(line.endswith(newline), (label, line))
                        self.assertRegex(line.strip("\r\n"),
                                         r"^(Status: APPROVED|Priority: 3|- 2026-12-18, approved: go|  please"
                                         r"|## Your notes|)$", label)
                    got = ideas.parse_proposal(label + ".md", after.decode("utf-8"))
                    self.assertEqual((got.status, got.priority), ("APPROVED", 3))

    def test_edit_proposal_in_an_app_folder_and_refusals(self):
        """F009: an app's proposal is found by its stem; a missing one or an unsafe stem is refused."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            path = put(ctx.projects_dir / "piano" / "proposals" / "look.md", TEMPLATE, "\r\n")
            ideas.edit_proposal(ctx, "look", lambda t: ideas.decide(t, "REJECTED", "", "2026-12-18"))
            self.assertIn(b"Status: REJECTED\r\n", path.read_bytes())
            for stem in ("nope", "..", "a/b", ""):
                with self.assertRaises(IdeaError, msg=repr(stem)):
                    ideas.edit_proposal(ctx, stem, lambda t: t)

    def test_two_edits_at_once_both_land(self):
        """F017: edit_proposal holds the proposal's lock for its whole read-modify-write."""
        with support.temp_root() as root:
            ctx = make_ctx(root, clock=time.time)             # a real clock: the lock reads file times
            path = put(ctx.ideas / "proposals" / "x.md", IDEA)
            errors = []

            def work(name):
                try:
                    for n in range(10):
                        ideas.edit_proposal(ctx, "x", lambda t: ideas.set_field(t, f"Field {name}", str(n)))
                except Exception as err:                       # noqa: BLE001
                    errors.append(err)

            threads = [threading.Thread(target=work, args=(c,)) for c in "AB"]
            [t.start() for t in threads]
            [t.join() for t in threads]
            self.assertEqual(errors, [])
            text = path.read_text(encoding="utf-8")
            self.assertIn("Field A: 9", text)
            self.assertIn("Field B: 9", text)
            self.assertFalse(list((ctx.state / "locks").glob("proposal-x.lock")))


if __name__ == "__main__":
    unittest.main()
