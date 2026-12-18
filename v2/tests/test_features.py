"""Every line of FEATURES.md is owned by one step and, at the end, named by a test.

Report mode until step 101 (FAIL_MODE below): it prints how many lines tests name, and which they
don't, and passes. Always failing: an ID a test names that FEATURES.md doesn't have, a duplicate ID,
and a keep, change, E or Z line that PLAN.md's appendix doesn't give to exactly one step.
"""
import support  # noqa: F401

import ast
import re
import textwrap
import unittest
from pathlib import Path

FAIL_MODE = False       # step 101 sets this to True: then every line that isn't a drop must be named

FEATURES = support.CODE / "FEATURES.md"
PLAN = support.CODE / "PLAN.md"
TEST_FOLDERS = (support.CODE / "tests", support.CODE / "checks")

ID = re.compile(r"^(?:[A-Z]\d{3}|E\d\d|Z\d\d)$")
ID_IN_TEXT = re.compile(r"\b(?:[A-Z]\d{3}|E\d\d|Z\d\d)\b")
DROPPED_MARK = "Dropped with the user's yes"


def parse_features(text: str) -> tuple[dict[str, str], list[str]]:
    """({id: status word}, [duplicate ids]) from the table rows whose first cell is a line ID.
    The status is the last cell's first word (keep, change, drop); E lines have none: change."""
    status: dict[str, str] = {}
    duplicates: list[str] = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not cells or not ID.match(cells[0]):
            continue
        line_id = cells[0]
        if line_id.startswith("E"):
            word = "change"
        else:
            words = cells[-1].split()
            word = words[0].lower() if words else ""
        if line_id in status:
            duplicates.append(line_id)
        status[line_id] = word
    return status, duplicates


def expand(text: str) -> list[str]:
    """The IDs in a step's line list, ranges such as Q012–Q021 expanded."""
    out = []
    for m in re.finditer(r"\b([A-Z])(\d{2,3})(?:\s*[–-]\s*([A-Z])?(\d{2,3}))?\b", text):
        letter, first, letter2, last = m.groups()
        width = len(first)
        if last is None:
            out.append(f"{letter}{first}")
        elif letter2 in (None, letter) and int(last) >= int(first):
            out.extend(f"{letter}{n:0{width}d}" for n in range(int(first), int(last) + 1))
        else:
            out.append(f"{letter}{first}")
    return out


def parse_appendix(text: str) -> dict[str, list[str]]:
    """{step number: ids} from PLAN.md's appendix, before "Dropped with the user's yes"."""
    start = text.find("## Appendix: which lines each step pins")
    if start < 0:
        return {}
    rest = text[start + 1:]
    end = rest.find("\n## ")
    section = rest if end < 0 else rest[:end]
    steps: dict[str, list[str]] = {}
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else []
        if len(cells) < 2:
            continue
        m = re.match(r"^(\d{2,3})\b", cells[0])
        if m:
            steps[m.group(1)] = expand(cells[1].split(DROPPED_MARK)[0])
    return steps


def owners(steps: dict[str, list[str]]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for step, ids in steps.items():
        for line_id in set(ids):
            out.setdefault(line_id, []).append(step)
    return out


def named_ids(folders) -> dict[str, list[str]]:
    """{id: [where]} for the IDs in the docstrings of test classes and functions (parsed with ast)."""
    out: dict[str, list[str]] = {}
    for folder in folders:
        for path in sorted(Path(folder).rglob("*.py")):
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (OSError, SyntaxError, UnicodeDecodeError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    for line_id in ID_IN_TEXT.findall(ast.get_docstring(node) or ""):
                        out.setdefault(line_id, []).append(f"{path.name}:{node.name}")
    return out


def compress(ids) -> str:
    """Sorted IDs with runs written as Q012–Q021."""
    ordered = sorted(ids)
    parts, i = [], 0
    while i < len(ordered):
        j = i
        while j + 1 < len(ordered) and ordered[j + 1][0] == ordered[j][0] and len(ordered[j + 1]) == len(ordered[j]) \
                and int(ordered[j + 1][1:]) == int(ordered[j][1:]) + 1:
            j += 1
        parts.append(ordered[i] if i == j else f"{ordered[i]}–{ordered[j]}")
        i = j + 1
    return ", ".join(parts)


def required(status: dict[str, str]) -> list[str]:
    """Lines that must be built and named: everything but a drop."""
    return [i for i, s in status.items() if s != "drop"]


class ParserTests(unittest.TestCase):
    """The parsers, on small synthetic tables."""

    def test_features_rows(self):
        """The line table is read: status words, E lines count as change, other tables are ignored."""
        text = textwrap.dedent("""\
            | D1 | not a line | Yes | 0 |
            | Q001 | a thing | f | t | | keep |
            | Q002 | b thing | f | t | | change (D2) |
            | Q003 | c thing | f | t | | drop (D6) |
            | Q002 | again | f | t | | keep |
            | E01 | new thing | §4.1 |
            | Z01 | no test | f | code | keep (plus more) |
            """)
        status, duplicates = parse_features(text)
        self.assertEqual(status, {"Q001": "keep", "Q002": "keep", "Q003": "drop", "E01": "change", "Z01": "keep"})
        self.assertEqual(duplicates, ["Q002"])
        self.assertEqual(required(status), ["Q001", "Q002", "E01", "Z01"])

    def test_appendix_rows(self):
        """The appendix is read: ranges expand, text after the drop mark is ignored, other tables are not."""
        text = textwrap.dedent("""\
            | 99 Before | Q001 |

            ## Appendix: which lines each step pins

            | Step | Lines |
            |---|---|
            | 01 One | Q001–Q003, E05, Z10. Dropped with the user's yes, not built: Z10 |
            | 02 Two | Z25–Z26, Q010, B005–B005 |
            | 103 Many | — (no v1 line; see the step) |

            ## Later

            | 04 Four | Q004 |
            """)
        steps = parse_appendix(text)
        self.assertEqual(steps, {"01": ["Q001", "Q002", "Q003", "E05", "Z10"],
                                 "02": ["Z25", "Z26", "Q010", "B005"], "103": []})
        self.assertEqual(owners({"01": ["Q001"], "02": ["Q001", "Q002"]})["Q001"], ["01", "02"])

    def test_named_ids_come_from_docstrings_only(self):
        """A docstring names a line; a comment or an ordinary string does not."""
        with support.temp_root() as root:
            (root / "test_x.py").write_text(
                'import unittest\n'
                'class A(unittest.TestCase):\n'
                '    """Q001: a class."""\n'
                '    def test_a(self):\n'
                '        """Q002, Z03: a method."""\n'
                '        # Q004 in a comment\n'
                '        x = "Q005 in a string"\n', encoding="utf-8")
            self.assertEqual(sorted(named_ids([root])), ["Q001", "Q002", "Z03"])

    def test_compress(self):
        """Runs of IDs are written as ranges."""
        self.assertEqual(compress(["Q003", "Q001", "Q002", "Q005", "E01"]), "E01, Q001–Q003, Q005")


class FeatureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.status, cls.duplicates = parse_features(FEATURES.read_text(encoding="utf-8"))
        cls.steps = parse_appendix(PLAN.read_text(encoding="utf-8"))
        cls.named = named_ids(TEST_FOLDERS)

    def test_the_tables_were_read(self):
        """FEATURES.md and PLAN.md's appendix both give lines (a parser that finds nothing would pass)."""
        self.assertGreater(len(self.status), 800)
        self.assertGreater(len(self.steps), 100)

    def test_every_status_is_known(self):
        """Every line is keep, change or drop."""
        odd = sorted(i for i, s in self.status.items() if s not in ("keep", "change", "drop"))
        self.assertEqual(odd, [], "lines with an unknown status: " + ", ".join(odd))

    def test_ids_are_unique(self):
        """No line ID appears twice in FEATURES.md."""
        self.assertEqual(self.duplicates, [], "duplicate IDs: " + ", ".join(self.duplicates))

    def test_every_named_id_exists(self):
        """A test that names an ID FEATURES.md doesn't have is a typo (always failing)."""
        unknown = {i: w for i, w in self.named.items() if i not in self.status}
        self.assertEqual(unknown, {}, "unknown IDs named: " + "; ".join(f"{i} in {w[0]}" for i, w in unknown.items()))

    def test_every_line_belongs_to_one_step(self):
        """Every keep, change, E or Z line is given to exactly one step by PLAN.md's appendix."""
        own = owners(self.steps)
        problems = []
        for line_id in required(self.status):
            steps = own.get(line_id, [])
            if len(steps) != 1:
                problems.append(f"{line_id}: " + ("no step" if not steps else "steps " + ", ".join(steps)))
        self.assertEqual(problems, [], "lines not given to exactly one step:\n" + "\n".join(problems))

    def test_named_lines(self):
        """Report mode prints how many lines tests name and which not; fail mode requires every one."""
        need = required(self.status)
        missing = [i for i in need if i not in self.named]
        kept = [i for i in need if self.status[i] == "keep"]
        changed = [i for i in need if self.status[i] == "change"]
        print("\nfeatures: %d of %d keep lines and %d of %d change lines are named (E and Z lines count by "
              "their status); %d not yet named" % (
                  sum(i in self.named for i in kept), len(kept),
                  sum(i in self.named for i in changed), len(changed), len(missing)))
        if missing and not FAIL_MODE:
            print(textwrap.fill("not yet named: " + compress(missing), 110, subsequent_indent="  "))
        if FAIL_MODE:
            self.assertEqual(missing, [], "lines no test names: " + compress(missing))


if __name__ == "__main__":
    unittest.main()
