"""Acceptance tests of step 82 (S1 brief, recipe 1.4): the phone block's README, prompt text and Kotlin notes.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import importlib
import importlib.util
import json
import re
import sys
import unittest

if not (support.CODE / "steps" / "82-report.md").exists():
    raise unittest.SkipTest("step 82 isn't built yet (no v2\\steps\\82-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import phases  # noqa: E402

BLOCK = support.CODE / "blocks" / "phone-sync"


def text(name: str) -> str:
    return (BLOCK / name).read_text(encoding="utf-8")


def headings(doc: str) -> list[str]:
    return re.findall(r"^## (.+?)\s*$", doc, re.MULTILINE)


def section(doc: str, heading: str) -> str:
    found = re.search(rf"^## {re.escape(heading)}\s*\n(.*?)(?=^## |\Z)", doc, re.MULTILINE | re.DOTALL)
    return found.group(1) if found else ""


def table(doc: str) -> dict[str, str]:
    """`| name | `value` | why |` rows: the name and the value without its backticks."""
    return {m[0].strip(): m[1] for m in re.findall(r"^\|([^|]+)\| *`([^`]+)` *\|", doc, re.MULTILINE)}


def reference():
    name = "phone_sync_reference_82"
    spec = importlib.util.spec_from_file_location(name, BLOCK / "reference" / "__init__.py",
                                                  submodule_search_locations=[str(BLOCK / "reference")])
    sys.modules[name] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sys.modules[name])
    return importlib.import_module(name + ".journal")


class PromptTests(unittest.TestCase):
    def test_a_plan_prompt_includes_it_by_name(self):
        """The block's text goes into a prompt as a value: by the block's name, whole, and never rendered again."""
        with support.temp_root() as root:
            (root / "prompts").mkdir()
            (root / "prompts" / "plan_x.md").write_text("Plan it.\n\n{{blocks}}\n\nThat's all.\n", encoding="utf-8")
            ctx = Context(data=root, code=root, config=config.load(None, support.CODE), settings={}, projects={},
                          clock=support.fixed_clock())
            name = "phone-sync"
            block = (support.CODE / "blocks" / name / "prompt.md").read_text(encoding="utf-8")
            done = phases.render_prompt(ctx, "plan_x.md", blocks=block.strip())
        self.assertEqual(done, f"Plan it.\n\n{block.strip()}\n\nThat's all.\n")
        self.assertNotIn("{{", block)
        self.assertTrue(block.startswith("# The phone-sync block\n"))

    def test_it_is_short(self):
        """A plan, a guide, a brief and a step each carry it, so it is at most 8,000 characters."""
        self.assertLessEqual(len(text("prompt.md")), 8000)

    def test_it_speaks_to_each_run(self):
        """What the plan, the guide book, the briefs and the build steps each do with the block."""
        doc = text("prompt.md")
        wanted = ["What it is", "For the plan", "For the guide book", "For the briefs", "For each build step"]
        self.assertEqual(headings(doc), wanted)
        plan, guide = section(doc, "For the plan"), section(doc, "For the guide book")
        for words in ("works with the PC off", "waits for the PC", "meeting place"):
            self.assertIn(words, plan)
        for words in ("Syncthing-Fork", "cloud folder", "works with the PC off", "waiting"):
            self.assertIn(words, guide)
        briefs = section(doc, "For the briefs")
        for words in ("cases.json", "acceptance test", "out of reach", "emulator", "kotlin-notes.md"):
            self.assertIn(words, briefs)
        step = section(doc, "For each build step")
        for words in ("reference", "kotlin-notes.md", "cases.json", "password"):
            self.assertIn(words, step)


class NotesTests(unittest.TestCase):
    def test_the_same_numbers_on_both_sides(self):
        """The Kotlin notes' table has the reference's own names, patterns and limits."""
        journal = reference()
        rows = table(section(text("kotlin-notes.md"), "The same on both sides"))
        self.assertEqual(rows, {
            "Device name": journal.DEVICE.pattern, "Event id": journal.ID.pattern, "Time": journal.AT.pattern,
            "Longest line (bytes)": str(journal.MAX_LINE), "Largest file (bytes)": str(journal.MAX_FILE),
            "Largest seq": str(journal.MAX_SEQ), "Deepest nesting": str(journal.MAX_DEPTH)})

    def test_the_notes_cover_what_must_match(self):
        """File names, ids, order, times, line ends, writing, reading and the shared cases each have a section."""
        found = headings(text("kotlin-notes.md"))
        for wanted in ("The same on both sides", "Files", "Ids", "Times and order", "Writing", "Reading", "Folding",
                       "The shared cases", "On Android"):
            self.assertIn(wanted, found)
        case = json.loads((BLOCK / "tests" / "cases.json").read_text(encoding="utf-8"))
        shared = section(text("kotlin-notes.md"), "The shared cases")
        for key in {k for c in case["cases"] + case["writes"] for k in c}:
            self.assertIn(f"`{key}`", shared)

    def test_android_facts_have_their_page(self):
        """Each fact about Android stands with the page it is from and the day it was read (RECIPE 20.4)."""
        android = section(text("kotlin-notes.md"), "On Android")
        for page in ("https://developer.android.com/training/data-storage/shared/documents-files",
                     "https://developer.android.com/reference/androidx/work/PeriodicWorkRequest",
                     "https://github.com/syncthing/syncthing-android",
                     "https://github.com/researchxxl/syncthing-android"):
            self.assertIn(page, android)
        self.assertRegex(android, r"2026-\d\d-\d\d")
        self.assertIn("takePersistableUriPermission", android)
        self.assertIn("15 minutes", android)


class ReadmeTests(unittest.TestCase):
    def test_it_names_every_file(self):
        """README says what each file of the block is, and names no file that isn't there."""
        doc = text("README.md")
        there = sorted(p.relative_to(BLOCK).as_posix() for p in BLOCK.rglob("*") if p.is_file()
                       and "__pycache__" not in p.parts and p.name not in ("README.md", "__init__.py"))
        named = re.findall(r"^\| `([^`]+)` \|", section(doc, "What is here"), re.MULTILINE)
        self.assertEqual(sorted(n.replace("\\", "/") for n in named), there)

    def test_it_has_the_design(self):
        """The layout, an event, the order, conflicts, the meeting places and snapshots."""
        doc = text("README.md")
        for wanted in ("How it works", "An event", "Order", "When two devices change the same thing", "The meeting place",
                       "Snapshots", "What it can't do", "What is here"):
            self.assertIn(wanted, headings(doc))
        shown = re.search(r"^\{.*\}$", section(doc, "An event"), re.MULTILINE)
        self.assertIsNotNone(shown)
        journal = reference()
        event = json.loads(shown.group())
        self.assertEqual(journal.parse(shown.group(), event["device"]).seq, event["seq"])     # the example is a real event


if __name__ == "__main__":
    unittest.main()
