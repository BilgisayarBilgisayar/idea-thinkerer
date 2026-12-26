"""The program for trial X3 (`v2\\checks\\reading.py`): what there is to read, and what a builder read."""

from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "checks" / "reading.py"
spec = importlib.util.spec_from_file_location("reading_for_test", HERE)
assert spec is not None and spec.loader is not None
reading = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = reading
spec.loader.exec_module(reading)

RULES = '''"""The rules. More."""

LIMIT = 3


def first(a: int) -> int:
    """Adds one: that is all."""
    return a + 1  # the only line of it


@final
class Box:
    """A box."""

    def open(self) -> None:
        print("the box is open now")


def second() -> None:
    print("the second one, never needed")
'''
PAGE = '''/** What a page is. Really. */
export interface Page {
  name: string;
}

export function draw(page: Page): void {
  function inside(): void {
    show(page.name);
  }
  inside();
}

const LAST = 1;
'''
DOC = "# Top\nwords\n## 5.1 One\na line of the first part here\n```\n# no heading\n```\n## 5.10 Ten\nmore\n"


def line(content: object, ident: str = "", **usage: int) -> str:
    return json.dumps({"message": {"id": ident, "usage": usage, "content": content} if ident else {"content": content}})


def use(ident: str, **given: str) -> dict[str, object]:
    return {"type": "tool_use", "id": ident, "name": "Bash", "input": given}


def result(ident: str, text: object) -> dict[str, object]:
    return {"type": "tool_result", "tool_use_id": ident, "content": text}


class Map(unittest.TestCase):
    def test_python(self) -> None:
        found = [(u.name, u.first, u.last, u.says) for u in reading.units("a/rules.py", RULES)]
        self.assertEqual(found, [("LIMIT", 3, 3, ""), ("first", 6, 8, "Adds one"), ("Box", 11, 16, "A box"),
                                 ("Box.open", 15, 16, ""), ("second", 19, 20, "")])
        self.assertTrue(reading.map_of("a/rules.py", RULES).startswith("a/rules.py (20 lines): The rules\n"))

    def test_typescript(self) -> None:
        found = [(u.name, u.first, u.last, u.says) for u in reading.units("a/page.ts", PAGE)]
        self.assertEqual(found, [("Page", 2, 4, "What a page is"), ("draw", 6, 11, ""), ("inside", 7, 11, ""),
                                 ("LAST", 13, 13, "")])

    def test_a_document(self) -> None:
        found = [(u.name, u.first, u.last) for u in reading.units("a/SPEC.md", DOC)]
        self.assertEqual(found, [("Top", 1, 9), ("5.1 One", 3, 7), ("5.10 Ten", 8, 9)])

    def test_a_file_that_cannot_be_parsed_has_no_parts(self) -> None:
        self.assertEqual(reading.units("a/x.py", "def ("), [])
        self.assertIn("can't be parsed", reading.map_of("a/x.py", "def ("))

    def test_names_are_found_in_the_real_folder(self) -> None:
        for name in ("rules.effective", "flows/rules.effective", "SPEC.md#5.1 "):
            with self.subTest(name):
                self.assertEqual(len(reading.find(reading.ROOT, name)), 1)
        self.assertEqual(reading.find(reading.ROOT, "rules.no_such_thing"), [])


class Opened(unittest.TestCase):
    def opened(self, asked: str, shown: str, **more: str) -> list[tuple[str, int]]:
        return list(reading.Places({"v2/rules.py": RULES, "v2/page.ts": PAGE, **more}).opened(asked, shown))

    def test_however_it_was_shown(self) -> None:
        plain = RULES.splitlines()[5:8]
        ways = {"cat": plain, "Read": [f"{n}\t{x}" for n, x in enumerate(plain, 6)],
                "grep -n": [f"{n}:{x}" for n, x in enumerate(plain, 6)],
                "grep in files": [f"v2/rules.py:{n}:{x}" for n, x in enumerate(plain, 6)]}
        for name, shown in ways.items():
            with self.subTest(name):
                self.assertEqual(self.opened("", "\n".join(shown)), [("v2/rules.py", n) for n in (6, 7, 8)])

    def test_other_text_is_no_file(self) -> None:
        self.assertEqual(self.opened("", "Ran 10 tests\n\nOK\n}\n"), [])

    def test_the_same_text_in_two_files_goes_to_the_one_asked_for(self) -> None:
        shown = "\n".join(RULES.splitlines()[5:8])
        self.assertEqual(self.opened("", shown, **{"v2/other.py": RULES}), [])
        self.assertEqual({p for p, _ in self.opened("sed v2/other.py", shown, **{"v2/other.py": RULES})}, {"v2/other.py"})


class Compared(unittest.TestCase):
    DIFF = ("diff --git a/v2/rules.py b/v2/rules.py\n--- a/v2/rules.py\n+++ b/v2/rules.py\n@@ -8 +8 @@\n-    return a + 1\n"
            "+    return a + 2\n"
            "diff --git a/v2/new.py b/v2/new.py\n--- /dev/null\n+++ b/v2/new.py\n@@ -0,0 +1,2 @@\n+from page import draw\n+draw(1)\n")

    def report(self, named: str | None = None) -> object:
        shown = "\n".join(RULES.splitlines())
        said = reading.talk([line([use("1", command="cat v2/rules.py")], "m1", input_tokens=5, output_tokens=2),
                             line([use("1", command="cat v2/rules.py")], "m1", input_tokens=5, output_tokens=3),
                             line([result("1", shown)]), line([result("1", shown)]), "no json", "3",
                             line([use("2", command="sed")], "m2", cache_read_input_tokens=7, cache_creation_input_tokens=1),
                             line([result("2", [{"type": "text", "text": shown.splitlines()[7]}])])])
        return reading.compare({"v2/rules.py": RULES, "v2/page.ts": PAGE}, self.DIFF, said, named)

    def test_what_was_changed_counts_as_useful(self) -> None:
        found = self.report().files["v2/rules.py"]
        self.assertEqual((found.lines, found.again), (20, 1))
        self.assertIn("second", found.idle)
        self.assertNotIn("first", found.idle)
        self.assertEqual(found.useful, 3 + 8)          # `first`, and the lines outside every part of a changed file

    def test_a_message_written_twice_counts_once(self) -> None:
        said = self.report().talk
        self.assertEqual((said.read, said.again, said.written, said.longest), (6, 7, 3, 8))
        self.assertEqual(sum(said.calls.values()), 2)

    def test_against_the_brief(self) -> None:
        found = self.report("Read rules.second and page.draw.")
        self.assertEqual(found.unnamed, ["rules.first"])
        self.assertEqual(found.unopened, ["page.draw"])

    def test_a_name_is_used_by_its_module_its_import_or_in_its_own_file(self) -> None:
        for path, new, wanted in (("v2/rules.py", {"v2/a.py": ["x = rules.first(1)"]}, True),
                                  ("v2/rules.py", {"v2/a.py": ["x = other.first(1)"]}, False),
                                  ("v2/rules.py", {"v2/rules.py": ["x = first(1)"]}, True),
                                  ("v2/rules.py", {"v2/a.py": ["from .rules import first"]}, True),
                                  ("v2/rules.py", {"v2/a.py": ["the first one"]}, False)):
            with self.subTest(new=new):
                self.assertEqual(reading.uses(path, "first", new), wanted)

    def test_what_is_printed_never_quotes_the_transcript(self) -> None:
        said = reading.printed(self.report())
        self.assertIn("v2/rules.py", said)
        self.assertNotIn("the second one", said)


if __name__ == "__main__":
    unittest.main()
