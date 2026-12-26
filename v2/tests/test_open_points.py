"""The program of RECIPE 21.1 (`v2\\checks\\open_points.py`): what no one has answered."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "checks" / "open_points.py"
spec = importlib.util.spec_from_file_location("open_points_for_test", HERE)
assert spec is not None and spec.loader is not None
points = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = points
spec.loader.exec_module(points)

CHECK = """# Group check G9

## Answers to the two questions asked of Part A

- **S1** is only named here.

## Must findings

### M1. A file is written over
- *Case:* two at once.

- **M2 (`safety`) (Step 9):** a name leaves.

## Should findings
### S1. No test
### S2. Another

## Nit findings
### N1. A name

## Questions for the user

none
"""
ANSWERS = """
## Claude's answers (2026-12-26)

### M1: fixed
### M2, the first half: not a problem
### S1 and S2: fixed
"""
FIX_CHECK = """# Fix check G9

## Accept or insist (M1-M2, S1)

| Item | Verdict | Notes |
|---|---|---|
| **M1** (`safety`, `reads.py`) | **Accept** | It holds. |
| **M2** | must (`safety`) | **insist** | Still fails. |
| **S1** (a note) | **Accept (with notes)** | See NF2. |

## New findings

### NF1 [must, `safety`] \u2014 A name leaves
### Should
- **NF2 \u2014 `a.py:3`:** no test.
### Nit
- **NF3 \u2014 `a.py:4`:** a name.

## Questions for the user

1. May it be deleted?
2. Which colour?
"""


def open_in(text: str, name: str = "G9-check.md") -> list[str]:
    found: list[str] = points.open_in(name, text)
    return found


class Checks(unittest.TestCase):
    """RECIPE 21.1."""

    def test_a_check_without_answers(self) -> None:
        found = open_in(CHECK)
        self.assertEqual([line.split(": ", 1)[1] for line in found],
                         [f"{x} has no answer" for x in ("M1 (must)", "M2 (must)", "S1 (should)", "S2 (should)")])
        self.assertTrue(found[0].startswith("G9-check.md:9:"), found[0])

    def test_every_answer_counts_and_only_an_answer(self) -> None:
        self.assertEqual(open_in(CHECK + ANSWERS), [])
        self.assertEqual(len(open_in(CHECK + ANSWERS.replace("### M1: fixed", "M1 is fixed"))), 1)       # no name at the start
        other = open_in(CHECK + ANSWERS.replace("Claude's answers", "Rulings on doubts"))
        self.assertEqual(len([line for line in other if line.endswith("has no answer")]), 4)

    def test_a_must_that_is_insisted_on_is_open_again(self) -> None:
        self.assertEqual([line.split(": ", 1)[1] for line in open_in(CHECK + ANSWERS + "\n## Fix check\n- **M1: insist.** Still.\n")],
                         ["M1 (must, insisted on) has no answer"])
        self.assertEqual(open_in(CHECK + ANSWERS + "\n## Fix check\n- **M1: insist.** Still.\n"
                                 "### The fixer's answer to the fix check\n- **M1 \u2014 fixed.** Now it is.\n"), [])

    def test_a_fix_check(self) -> None:
        found = [line.split(": ", 1)[1] for line in open_in(FIX_CHECK, "G9-fix-check-1.md")]
        self.assertEqual(found[:3], ["M2 (must, insisted on) has no answer", "NF1 (must) has no answer", "NF2 (should) has no answer"])
        self.assertEqual([line.split(" has")[0] for line in found[3:]], ["a question for the user"] * 2)

    def test_a_question_needs_the_users_words(self) -> None:
        done = FIX_CHECK + "\n## Claude's answers\n### M2: fixed\n### NF1: fixed\n### NF2: fixed\n"
        self.assertEqual(len(open_in(done)), 2)
        self.assertEqual(len(open_in(done + "\nThe questions go to the user.\n")), 2)
        self.assertEqual(open_in(done + "\n**The user's answers (2026-12-26):** no, and blue.\n"), [])
        one = done.replace("deleted?", "deleted? **The user (2026-12-26):** no.")
        self.assertEqual(len(open_in(one)), 1)

    def test_other_ways_to_write_a_must(self) -> None:
        """Gemini's check of recipe 1.6, M1: each of these was passed over in silence."""
        section = "\n## Findings\n\n"
        for line, names in (("* **M4** (must): a file is lost", ["M4"]), ("1. M4 (must) a file is lost", ["M4"]), ("**M4 [must]:** it is lost", ["M4"]),
                            ("  - M4 (must): it is lost", ["M4"]), ("| **M4** | must | it is lost |", ["M4"]), ("|M4|must|it is lost|", ["M4"]),
                            ("- **M4 and M5** (must): lost", ["M4", "M5"]), ("| **M4** | bar.py:20 | **insist** | why |", ["M4"]),
                            ("| **M4** | bar.py:20 | insisted, since it fails |", ["M4"])):
            found = open_in(CHECK + ANSWERS + section + line + "\n")
            self.assertEqual([x.split(": ", 1)[1].split(" (")[0] for x in found], names, line)
        self.assertIn("M4 has no weight", open_in(CHECK + ANSWERS + section + "- M4: a file is lost\n")[0])
        self.assertIn("M4 has no weight", open_in(CHECK + ANSWERS + section + "| M4 | a file is lost |\n")[0])
        self.assertEqual(open_in(CHECK + ANSWERS + section + "M4 of the older check stands in a sentence.\n- **S055** is a line of FEATURES.\n"), [])

    def test_an_example_and_a_check_without_findings(self) -> None:
        self.assertEqual(open_in(CHECK + ANSWERS + "\n## Must\n```\n### M7. An example\n```\n"), [])
        clean = "# A check\n\n- Nothing to change.\n\n## Questions for the user\n\nnone\n"
        self.assertEqual(open_in(clean), [])
        self.assertEqual(open_in(clean.replace("Nothing to change", "No findings")), [])

    def test_each_question_by_itself(self) -> None:
        ask = CHECK.replace("none\n", "1. May it go, as the user (2026-12-26) said of the other?\n2. Which colour?\n3. When?\n") + ANSWERS
        self.assertEqual(len(open_in(ask)), 3)
        left = open_in(ask + "\n**The user (2026-12-27) on 1 and 3:** yes, today.\n")
        self.assertEqual([line.rsplit(": ", 1)[1] for line in left], ["2. Which colour?"])
        self.assertEqual(open_in(ask + "\n**The user (2026-12-27):** yes to all.\n"), [])

    def test_what_it_cannot_read_is_said(self) -> None:
        self.assertIn("no finding and no ruling", open_in("# A check\n\nAll is well.\n\n## Questions for the user\n\nnone\n")[0])
        self.assertIn("has no section", open_in(CHECK.replace("## Questions for the user", "## Other") + ANSWERS)[0])
        self.assertIn("NF4 has no weight", open_in(CHECK + ANSWERS + "\n## Later\n### NF4. Something\n")[0])

    def test_a_brief_is_asked_for_its_questions_only(self) -> None:
        self.assertEqual(open_in(CHECK, "G9-brief.md"), [])
        self.assertEqual(len(open_in(CHECK.replace("none\n", "- Which one?\n"), "G9-brief.md")), 1)

    def test_the_folder(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            for name in ("G9-check-A.md", "G9-fix-check-prompts.md", "G9-brief.md", "09-report.md"):
                (Path(folder) / name).write_text(CHECK, encoding="utf-8")
            (Path(folder) / "G8-check.md").write_bytes(b"\xff\xfe\x00")
            self.assertEqual([p.name for p in points.checks(Path(folder))], ["G8-check.md", "G9-brief.md", "G9-check-A.md"])
            self.assertIn("G8-check.md: can't be read (UnicodeDecodeError)", points.look(points.checks(Path(folder))))

    def test_the_groups_that_are_closed(self) -> None:
        """Their own summaries say how many there were, so a form it doesn't know would show here."""
        for name, must, should in (("G2-check.md", 11, 13), ("G3-check.md", 7, 11), ("G4-check.md", 8, 10),
                                   ("G5-check-A.md", 8, 8), ("G5-check-B.md", 8, 7), ("G5-check-C.md", 3, 4)):
            text = (points.STEPS / name).read_text(encoding="utf-8")
            count = Counter(p.what for p in points.read(text).points)
            self.assertEqual((name, count["must"], count["should"]), (name, must, should))
            self.assertEqual(points.open_in(name, text), [])


if __name__ == "__main__":
    unittest.main()
