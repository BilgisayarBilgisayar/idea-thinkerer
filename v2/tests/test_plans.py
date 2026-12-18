"""Plans and briefs: store\\work.py, second part (G2 brief, step 09). v1's test_parse_groups, group_effort,
test_briefs_on_disk_are_found, test_settle_brief and test_calls' parse cases, rebuilt on temporary folders."""
import support  # noqa: F401
from support import temp_root

import unittest
from pathlib import Path
from unittest import mock

from thinkerer.store import work

PLAN = ("# Plan\n\n## Step 05: x\n- Goal: y\n\n## Brief groups\n"
        "- Steps 02–04: same module\n- **Step 05**: the core algorithm\n* steps 6-7: pages\n"
        "- Steps 07 to 08: overlaps the one before, dropped\n- Steps 10–09: backwards, dropped\n"
        "Some prose.\n\n## After\n- Step 11: not in the section\n")

REPORT = """# Step 05 report

Changed app/library.py.

## Calls I made
- Used SQLite instead of a JSON file: the library grows past 10,000 films.
- Kept the old list screen instead of the new layout the brief drew: the new one broke two tests,
  which I noted for the next step.
- Retried three times before giving up

## Next
Nothing.
"""


class GroupTests(unittest.TestCase):
    def test_parse_groups(self):
        """F014: every line shape of "## Brief groups"; overlaps and backwards ranges dropped."""
        self.assertEqual(work.parse_groups(PLAN), ((2, 4), (5, 5), (6, 7)))
        self.assertEqual(work.parse_groups("## Brief groups\n"), ())
        self.assertIsNone(work.parse_groups("# Plan\n## Step 02: x\n"))

    def test_parse_groups_crlf_and_bom(self):
        """F014: a CRLF plan, or one with a BOM, parses the same."""
        self.assertEqual(work.parse_groups(PLAN.replace("\n", "\r\n")), ((2, 4), (5, 5), (6, 7)))
        self.assertEqual(work.parse_groups("﻿" + PLAN), ((2, 4), (5, 5), (6, 7)))

    def test_group_effort(self):
        """F014: a group line can name its own brief effort."""
        plan = ("# Plan\n\n## Brief groups\n- Steps 24–25: the threading core.\n"
                "- Steps 26–32 (effort: medium): one pattern over built code.\n\n## Notes\nx\n")
        self.assertEqual(work.parse_groups(plan), ((24, 25), (26, 32)))
        self.assertEqual(work.group_effort(plan, 28), "medium")
        self.assertIsNone(work.group_effort(plan, 24))
        self.assertIsNone(work.group_effort(plan, 40))
        self.assertIsNone(work.group_effort("# Plan\n", 26))
        self.assertEqual(work.group_effort("## Brief groups\n- Step 3 (Effort: HIGH)\n", 3), "high")

    def test_group_of_and_brief_cost(self):
        """F014: a step's group, or just itself; a brief's cost grows with its size."""
        groups = ((2, 4), (5, 5))
        self.assertEqual([work.group_of(groups, n) for n in (2, 3, 5, 9)], [(2, 4), (2, 4), (5, 5), (9, 9)])
        costs = {"brief": 5, "brief_per_extra_step": 1.5}
        self.assertEqual(work.brief_cost(costs, 1), 5)
        self.assertEqual(work.brief_cost(costs, 3), 8)


class BriefFileTests(unittest.TestCase):
    def test_briefs_on_disk_are_found(self):
        """F012: names, groups, empty files; drafts and reports don't count; no steps folder."""
        with temp_root() as item_dir:
            self.assertEqual(work.briefs_written(item_dir), {})              # no steps\ folder
            (item_dir / "steps").mkdir()
            self.assertEqual(work.brief_path(item_dir, 3), item_dir / "steps" / "03-brief.md")
            self.assertEqual(work.brief_path(item_dir, 3, 3).name, "03-brief.md")
            self.assertEqual(work.brief_path(item_dir, 5, 7).name, "05-07-brief.md")
            self.assertEqual(work.draft_path(work.brief_path(item_dir, 5, 7)).name, "05-07-brief.draft.md")
            work.brief_path(item_dir, 3).write_text("# Brief\n", encoding="utf-8")
            work.brief_path(item_dir, 4).write_text("", encoding="utf-8")        # empty: not a brief
            work.brief_path(item_dir, 5, 7).write_text("# Brief\n", encoding="utf-8")
            work.draft_path(work.brief_path(item_dir, 8)).write_text("half", encoding="utf-8")
            (item_dir / "steps" / "02-report.md").write_text("r", encoding="utf-8")
            self.assertEqual(work.briefs_written(item_dir), {3: "03-brief.md", 5: "05-07-brief.md",
                                                             6: "05-07-brief.md", 7: "05-07-brief.md"})
            self.assertEqual(work.briefs_written(item_dir / "missing"), {})

    def test_brief_first_and_report_path(self):
        """F012: the first step of a brief's name; a report's place."""
        self.assertEqual([work.brief_first(n) for n in ("03-brief.md", "05-07-brief.md", "03-report.md", "", "x")],
                         [3, 5, 0, 0, 0])
        self.assertEqual(work.report_path(Path("w"), 4), Path("w") / "steps" / "04-report.md")

    def test_steps_of_brief(self):
        """F012: the unticked steps a brief covers."""
        with temp_root() as item_dir:
            (item_dir / "steps").mkdir()
            work.brief_path(item_dir, 2, 3).write_text("# Brief\n", encoding="utf-8")
            self.assertEqual(work.steps_of_brief(item_dir, "02-03-brief.md"), [])      # no PROGRESS.md
            (item_dir / work.PROGRESS).write_text("State: ACTIVE\n- [x] 02 a\n- [ ] 03 b\n- [ ] 04 c\n",
                                                  encoding="utf-8")
            self.assertEqual(work.steps_of_brief(item_dir, "02-03-brief.md"), [3])

    def test_settle_brief(self):
        """F012: a finished brief drops its draft; one cut short after writing becomes the draft;
        a failed one that wrote nothing is removed."""
        with temp_root() as tmp:
            brief = tmp / "03-04-brief.md"
            draft = work.draft_path(brief)
            brief.write_text("half", encoding="utf-8")
            work.settle_brief(brief, draft, ok=False, written=True)
            self.assertEqual((brief.exists(), draft.read_text(encoding="utf-8")), (False, "half"))
            brief.write_text("whole", encoding="utf-8")
            work.settle_brief(brief, draft, ok=True, written=True)
            self.assertEqual((brief.exists(), draft.exists()), (True, False))
            work.settle_brief(brief, draft, ok=False, written=False)
            self.assertEqual((brief.exists(), draft.exists()), (False, False))
            work.settle_brief(brief, draft, ok=False, written=False)                  # nothing there: no error

    def test_settle_brief_replaces_an_older_draft_and_retries(self):
        """F012: the new draft replaces an old one, through files.rename's retry."""
        import os
        real = os.replace
        seen = []

        def flaky(src, dst):
            seen.append(1)
            if len(seen) == 1:
                raise PermissionError("busy")
            return real(src, dst)

        with temp_root() as tmp:
            brief = tmp / "03-brief.md"
            draft = work.draft_path(brief)
            draft.write_text("old", encoding="utf-8")
            brief.write_text("new", encoding="utf-8")
            with mock.patch("os.replace", side_effect=flaky), mock.patch("time.sleep"):
                work.settle_brief(brief, draft, ok=False, written=True)
            self.assertEqual(draft.read_text(encoding="utf-8"), "new")
            self.assertEqual(len(seen), 2)

    def test_md_sections(self):
        """F012: (heading, body) of each "## " section, in order."""
        text = "# T\nintro\n\n## One\na\nb\n\n## Two  \nc\n\n### sub\nd\n"
        self.assertEqual(work.md_sections(text), [("One", "a\nb"), ("Two", "c\n\n### sub\nd")])
        self.assertEqual(work.md_sections(text.replace("\n", "\r\n")), work.md_sections(text))
        self.assertEqual(work.md_sections("no sections"), [])


class CallsTests(unittest.TestCase):
    def test_a_reports_calls(self):
        """v1's test_a_reports_calls: bullets, "instead of" split, a line that goes on, no "instead of"."""
        found = work.calls(REPORT, 5)
        self.assertEqual([c.key for c in found], ["05.1", "05.2", "05.3"])
        self.assertEqual((found[0].chose, found[0].other, found[0].why),
                         ("Used SQLite", "a JSON file", "the library grows past 10,000 films."))
        self.assertTrue(found[1].why.endswith("which I noted for the next step."))
        self.assertEqual((found[2].chose, found[2].other), ("Retried three times before giving up", ""))

    def test_none_forms_and_headings(self):
        """"None" in its forms and an empty or missing section give []; headings ## to ####."""
        for none in ("## Calls I made\n- None\n", "## Calls I made\n- None.\n\n## x\n",
                     "### Calls I made:\n- none made\n", "# Report\nno section\n", "## Calls I made\n\n",
                     "## Calls I made\n- No calls\n", "## Calls I made\n- Nothing\n"):
            self.assertEqual(work.calls(none, 1), [], none)
        for level in ("##", "###", "####"):
            self.assertEqual(len(work.calls(f"{level} Calls I made\n- A instead of B: c\n", 1)), 1, level)
        self.assertEqual(work.calls("# Calls I made\n- A\n", 1), [])             # a single # is not one

    def test_a_long_none_like_line_is_a_call(self):
        """A line that starts like "none" but is long is a real call."""
        text = "## Calls I made\n- Nothing fancy: I used the plain list instead of a grid because it is simpler\n"
        self.assertEqual(len(work.calls(text, 2)), 1)

    def test_at_most_twelve(self):
        """MAX_CALLS: a report with more lists the first twelve."""
        text = "## Calls I made\n" + "".join(f"- Call {i} instead of other\n" for i in range(20))
        found = work.calls(text, 1)
        self.assertEqual(len(found), work.MAX_CALLS)
        self.assertEqual(found[-1].key, "01.12")

    def test_crlf_report(self):
        """A CRLF report reads the same."""
        self.assertEqual([c.text for c in work.calls(REPORT.replace("\n", "\r\n"), 5)],
                         [c.text for c in work.calls(REPORT, 5)])

    def test_an_items_calls(self):
        """calls_of: every step report's calls, by step; briefs aren't read; no folder gives []."""
        with temp_root() as item:
            (item / "steps").mkdir()
            (item / "steps" / "12-report.md").write_text("## Calls I made\n- A instead of B: c\n", encoding="utf-8")
            (item / "steps" / "05-report.md").write_text(REPORT, encoding="utf-8")
            (item / "steps" / "05-brief.md").write_text("## Calls I made\n- X instead of Y: z\n", encoding="utf-8")
            (item / "steps" / "x-report.md").write_text("## Calls I made\n- X instead of Y: z\n", encoding="utf-8")
            (item / "steps" / "07-report.md").write_bytes(b"## Calls I made\n- Q \xff instead of R: s\n")
            self.assertEqual([c.key for c in work.calls_of(item)], ["05.1", "05.2", "05.3", "07.1", "12.1"])
            self.assertEqual(work.calls_of(item / "nowhere"), [])


if __name__ == "__main__":
    unittest.main()
