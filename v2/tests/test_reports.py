"""The gate on step reports (RECIPE 19.2): from step 31 on, a report has seven sections, in order, and each says
something, or `none`. A section left out looks the same as one with nothing to say, so a program looks for it.

The builder runs this file with the other gates and completes its own report. A section that is still missing isn't a
failed try: the conductor writes "not said by the builder" there, never `none` or a guess.
"""
import support  # noqa: F401

import re
import unittest
from pathlib import Path

FIRST_STEP = 31                     # reports before this one were written under earlier recipes
SECTIONS = ("Built", "Calls I made", "Doubts", "Caught before green", "Not tested", "Left undone", "Tools")
NAME = re.compile(r"^(\d+)-report\.md$")
HEADING = re.compile(r"^## +(.+?) *$")
NOT_YET = "(not written yet)"       # what the stub of a report holds under each heading


def report_problems(text: str) -> list[str]:
    """What is wrong with a report's sections, one line each; [] when all seven are there, in order, and filled in.
    Other sections may stand between them. A heading inside a code block isn't one."""
    found: dict[str, list[str]] = {}
    order: list[str] = []
    problems: list[str] = []
    current: str | None = None
    fenced = False
    for line in text.lstrip("\ufeff").splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        m = None if fenced else HEADING.match(line)
        if m is None:
            if current is not None:
                found[current].append(line)
            continue
        current = m.group(1)
        if current in found:
            if current in SECTIONS:
                problems.append(f"`## {current}` is there twice")
            continue
        found[current] = []
        order.append(current)
    for name in SECTIONS:
        if name not in found:
            problems.append(f"`## {name}` is missing")
            continue
        said = [line for line in found[name] if line.strip() and not line.lstrip().startswith("```")]
        if not said:
            problems.append(f"`## {name}` is empty (write `none` when there is nothing to say)")
        elif any(NOT_YET in line for line in said):
            problems.append(f"`## {name}` isn't written yet")
    there = [name for name in order if name in SECTIONS]
    if there != [name for name in SECTIONS if name in found]:
        problems.append("the sections are not in the recipe's order: " + ", ".join(SECTIONS))
    return problems


def reports(folder: Path) -> list[Path]:
    """The step reports the gate reads: `NN-report.md` from FIRST_STEP on."""
    return sorted(p for p in folder.glob("*-report.md") if (m := NAME.match(p.name)) and int(m.group(1)) >= FIRST_STEP)


def good(**changes: str) -> str:
    return "# Step 31\n\n" + "\n".join(f"## {n}\n\n{changes.get(n.split()[0], 'none')}\n" for n in SECTIONS)


class Checker(unittest.TestCase):
    """The checker itself, on made-up reports."""

    def test_a_whole_report_passes(self):
        """RECIPE 19.2: seven sections in order, each with a line or `none`; an extra section does no harm."""
        self.assertEqual(report_problems(good()), [])
        self.assertEqual(report_problems(good(Tools="- python\n\n## More\n\nmore")), [])

    def test_a_missing_or_empty_section_is_named(self):
        """RECIPE 19.2: a section left out, or left empty, is named."""
        self.assertEqual(report_problems(good().replace("## Doubts\n\nnone\n", "")), ["`## Doubts` is missing"])
        self.assertEqual(report_problems(good(Doubts="")),
                         ["`## Doubts` is empty (write `none` when there is nothing to say)"])
        self.assertEqual(len(report_problems("")), len(SECTIONS))

    def test_the_stub_does_not_pass(self):
        """The stub that switches the acceptance tests on isn't a report."""
        self.assertEqual(report_problems(good(Built=NOT_YET)), ["`## Built` isn't written yet"])

    def test_order_and_doubles(self):
        """RECIPE 19.2: in this order, each once."""
        parts = good().split("## ")
        swapped = "## ".join([parts[0], parts[2], parts[1], *parts[3:]])
        self.assertEqual(len(report_problems(swapped)), 1)
        self.assertIn("order", report_problems(swapped)[0])
        self.assertIn("`## Tools` is there twice", report_problems(good() + "## Tools\n\nmore\n"))

    def test_a_heading_in_a_code_block_is_not_a_section(self):
        """A quoted example of a report doesn't fill in for the section itself."""
        text = good(Built="```\n## Doubts\n```").replace("\n## Doubts\n\nnone\n", "\n", 1)
        self.assertIn("`## Doubts` is missing", report_problems(text))

    def test_only_reports_from_step_31_on(self):
        """In effect from G4: earlier reports keep the form they were written in."""
        with support.temp_root() as root:
            for name in ("30-report.md", "31-report.md", "100-report.md", "31-notes.md", "G4-report.md"):
                (root / name).write_text("x", encoding="utf-8")
            self.assertEqual({p.name for p in reports(root)}, {"31-report.md", "100-report.md"})


class Reports(unittest.TestCase):
    def test_every_report_has_its_sections(self):
        """RECIPE 19.2, E68: every step report from step 31 on."""
        problems = [f"{p.name}: {line}" for p in reports(support.CODE / "steps")
                    for line in report_problems(p.read_text(encoding="utf-8", errors="replace"))]
        self.assertEqual(problems, [], "\n" + "\n".join(problems))


if __name__ == "__main__":
    unittest.main()
