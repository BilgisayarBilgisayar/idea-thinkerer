"""The phone-sync block (steps 81 and 82): copied to another folder, as an app copies it, its tests pass and its
types hold; its three texts name files that are there, give the reference's own numbers and date every page they quote."""
import support  # noqa: F401

import importlib
import importlib.util
import os
import re
import subprocess
import sys
import unittest

BLOCK = support.CODE / "blocks" / "phone-sync"
TEXTS = ("README.md", "prompt.md", "kotlin-notes.md")


class PhoneSync(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.copy = root / "an app" / "sync"
        support.shutil.copytree(BLOCK, self.copy, ignore=support.shutil.ignore_patterns("__pycache__"))

    def run_there(self, *args):
        """Python in the copy, with nothing of this repository on its path."""
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "MYPYPATH")}
        return subprocess.run([sys.executable, "-m", *args], cwd=self.copy, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=240)

    def test_its_own_tests_pass_where_it_is_copied_to(self):
        """E08: the block stands alone: its own tests run in the copy, more than ten of them, and pass."""
        out = self.run_there("unittest", "discover", "-s", "tests")
        self.assertEqual(out.returncode, 0, out.stderr[-6000:])
        ran = re.search(r"^Ran (\d+) tests", out.stderr, re.M)
        self.assertIsNotNone(ran, out.stderr[-2000:])
        self.assertGreater(int(ran[1]), 10)

    @unittest.skipUnless(importlib.util.find_spec("mypy"), "mypy isn't installed (python -m pip install --user mypy)")
    def test_the_reference_passes_mypy_strict(self):
        """E08: the reference passes `mypy --strict` as an app gets it."""
        out = self.run_there("mypy", "--strict", "reference")
        self.assertEqual(out.returncode, 0, out.stdout[-6000:] + out.stderr[-2000:])


def text(name):
    return (BLOCK / name).read_text(encoding="utf-8")


def named_files(doc):
    """What a text names as a file or folder of the block: link targets, `...\\` folders and *.md, *.py, *.json."""
    doc = re.sub(r"https?://[^\s)>]+", " ", doc)
    links = re.findall(r"\]\(([^)#]+)[^)]*\)", doc)
    folders = re.findall(r"`([A-Za-z0-9_-]+)[\\/]`", doc)
    files = re.findall(r"(?<![\w>.\\/-])((?:[\w-]+[\\/])*[\w-]+\.(?:md|py|json))(?![\w])", doc)
    return {name.replace("\\", "/") for name in links + folders + files}


class Texts(unittest.TestCase):
    def test_they_name_files_that_are_there(self):
        """A file a text names is in the block, by its path there or by its name alone."""
        there = [p for p in BLOCK.rglob("*") if "__pycache__" not in p.parts]
        known = {p.relative_to(BLOCK).as_posix() for p in there} | {p.name for p in there}
        for name in TEXTS:
            with self.subTest(name):
                found = named_files(text(name))
                self.assertTrue(found, "the text names no file")
                self.assertEqual(sorted(found - known), [])

    def test_the_notes_numbers_are_the_references(self):
        """The seven rows of kotlin-notes.md equal journal.py's patterns and limits."""
        package = "phone_sync_reference_own"
        spec = importlib.util.spec_from_file_location(package, BLOCK / "reference" / "__init__.py",
                                                      submodule_search_locations=[str(BLOCK / "reference")])
        sys.modules[package] = importlib.util.module_from_spec(spec)
        self.addCleanup(lambda: [sys.modules.pop(m, None) for m in (package, package + ".journal")])
        spec.loader.exec_module(sys.modules[package])
        journal = importlib.import_module(package + ".journal")
        part = re.search(r"^## The same on both sides\n(.*?)(?=^## )", text("kotlin-notes.md"), re.M | re.S)
        self.assertIsNotNone(part)
        rows = re.findall(r"^\| ([^|`]+?) \| `([^`]+)` \|", part[1], re.M)
        self.assertEqual(rows, [
            ("Device name", journal.DEVICE.pattern), ("Event id", journal.ID.pattern), ("Time", journal.AT.pattern),
            ("Longest line (bytes)", str(journal.MAX_LINE)), ("Largest file (bytes)", str(journal.MAX_FILE)),
            ("Largest seq", str(journal.MAX_SEQ)), ("Deepest nesting", str(journal.MAX_DEPTH))])

    def test_every_quoted_page_has_a_day(self):
        """RECIPE 20.4: a paragraph or bullet with a web page also says the day it was read."""
        for name in TEXTS:
            for part in re.split(r"\n\s*\n|\n(?=\s*- )", text(name)):
                if "http" in part:
                    with self.subTest(name, part=part[:80]):
                        self.assertRegex(part, r"read 2026-\d\d-\d\d")


if __name__ == "__main__":
    unittest.main()
