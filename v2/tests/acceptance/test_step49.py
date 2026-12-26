"""Acceptance tests of step 49 (S1 brief, recipe 1.4): the map of an app, as data.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import copy
import importlib.util
import sys
import types
import unittest
from unittest import mock

if not (support.CODE / "steps" / "49-report.md").exists():
    raise unittest.SkipTest("step 49 isn't built yet (no v2\\steps\\49-report.md)")

from thinkerer.flows import maps, registry  # noqa: E402
from thinkerer.store import work  # noqa: E402

V1_TESTS = support.REPO / "runner" / "tests" / "test_maps.py"
MAP = ("# Map: Shop\n\n## Parts\n- core: Core | the heart of it\n  code: core/\n- ui: Screens | what you see\n  code: ui/\n\n"
       "## Connections\n- ui -> core: asks\n")
THREE = "# Map: T\n\n## Parts\n- a: A | one\n- b: B | two\n- c: C | three\n\n## Connections\n- a -> b: reads\n- b -> c: feeds\n"
PUT_BACK = "the brief changed more than code: lines in MAP.md, so the map was put back"


def chain(n: int) -> str:
    return "# Map: Deep\n\n## Parts\n" + "".join(f"{'  ' * k}- p{k}: P{k}\n" for k in range(n))


class V1Cases(unittest.TestCase):
    def test_v1s_own_tests_pass(self):
        """F006, M007, M008, M009, M010, M011, M012, M013, M014, M015, M016, M017, A027, W009: v1's tests of its map module,
        run on this one."""
        if not V1_TESTS.exists():
            self.skipTest("v1 isn't in this folder any more")
        tasks = types.ModuleType("tasks")
        tasks.parse_progress = work.parse_progress
        spec = importlib.util.spec_from_file_location("v1_test_maps", V1_TESTS)
        module = importlib.util.module_from_spec(spec)
        with mock.patch.dict(sys.modules, {"maps": maps, "tasks": tasks}), mock.patch.object(sys, "path", list(sys.path)):
            spec.loader.exec_module(module)
        result = unittest.TestResult()
        unittest.defaultTestLoader.loadTestsFromModule(module).run(result)
        self.assertEqual([text for _, text in result.failures + result.errors], [])
        self.assertGreaterEqual(result.testsRun, 14)


class Reading(unittest.TestCase):
    def test_the_rest_of_the_file_stays(self):
        """F006, M007: text under the title and sections of the user's own are kept when the map is written back."""
        text = ("\ufeff# Map: Films\r\n\r\nMy own words.\r\n\r\n- and a list\r\n\r\n## Parts\r\n- a: A | one\r\n\r\n"
                "## Later\r\n- not a part\r\n\r\n### Deeper\r\nx\r\n\r\n## Connections\r\n\r\n## Ideas\r\nmore\r\n")
        m = maps.parse(text)
        self.assertEqual((m.title, m.intro), ("Films", "My own words.\n\n- and a list"))
        self.assertEqual(m.other, "## Later\n- not a part\n\n### Deeper\nx\n\n## Ideas\nmore")
        self.assertEqual(maps.render(m), "# Map: Films\n\nMy own words.\n\n- and a list\n\n## Parts\n- a: A | one\n\n"
                                         "## Later\n- not a part\n\n### Deeper\nx\n\n## Ideas\nmore\n")
        self.assertEqual(maps.parse(maps.render(m)), m)
        plain = maps.parse("# Map\n\n## Parts\n- a: A\n")
        self.assertEqual((plain.title, maps.render(plain)), ("", "# Map\n\n## Parts\n- a: A\n"))
        plain_intro = maps.parse("# Map\n\n# Note heading\n\n## Parts\n- a: A\n")
        self.assertEqual((plain_intro.title, plain_intro.intro), ("", "# Note heading"))
        self.assertEqual(maps.parse(maps.render(plain_intro)), plain_intro)
        self.assertEqual(maps.parse("# Map of things\n## Parts\n- a: A\n").title, "Map of things")

    def test_line_ends(self):
        """F006, M008: only a line end ends a line, so the numbers in a problem are the editor's."""
        self.assertEqual(maps.parse("# Map: X\r## Parts\r- a: A\r").index["a"].name, "A")
        m = maps.parse("# Map: X\n## Parts\n- a: A\u2028B | x\x0cy\n")
        self.assertEqual(m.index["a"].name, "A\u2028B")
        self.assertIn("line 4: not a part", maps.problems("# Map: X\r\n## Parts\r\n- a: A\x0b\r\nprose\r\n")[0])

    def test_limits(self):
        """M008: a map that is too deep or too long is a problem said once, never a crash."""
        self.assertEqual(maps.problems(chain(maps.MAX_DEPTH)), [])
        for n in (maps.MAX_DEPTH + 1, 900):
            found = maps.problems(chain(n))
            self.assertEqual(len([p for p in found if "deeper than 20 levels" in p]), 1)
        self.assertEqual(len(maps.problems("x" * (maps.MAX_TEXT + 1))), 1)
        with self.assertRaises(maps.MapError) as err:
            maps.parse("")
        self.assertEqual(len(err.exception.problems), 1)

    def test_ids_from_names_in_turkish(self):
        """M009: letters with marks keep their letter."""
        self.assertEqual(maps.make_id("Çalışma Işığı"), "calisma-isigi")
        self.assertEqual(maps.make_id("İndirilenler ve öğeler"), "indirilenler-ve-ogeler")
        self.assertEqual(maps.make_id("日本"), "part")

    def test_a_rough_map_has_a_clean_title(self):
        """M016: the idea's title is one line of the map, whatever it holds."""
        m = maps.parse(maps.rough_text("- a: A | one\n", "Films\n## Parts | x"))
        self.assertEqual((m.title, list(m.index)), ("Films ## Parts / x", ["a"]))


class Editing(unittest.TestCase):
    def test_a_refused_change_changes_nothing(self):
        """M010: every operation that is refused says why and leaves the map as it was."""
        m = maps.parse(THREE)
        before = copy.deepcopy(m)
        for change in (lambda: maps.edit_part(m, "zz", "N", "", ""), lambda: maps.edit_part(m, "a", " ", "x", ""),
                       lambda: maps.move_part(m, "zz", ""), lambda: maps.move_part(m, "a", "zz"),
                       lambda: maps.move_part(m, "a", "a"), lambda: maps.remove_part(m, "zz"),
                       lambda: maps.add_part(m, "\n"), lambda: maps.add_part(m, "N", inside="zz"),
                       lambda: maps.connect(m, "a", "zz"), lambda: maps.connect(m, "a", "a"),
                       lambda: maps.edit_connection(m, 2, "x", "", False), lambda: maps.edit_connection(m, -1, "x", "", False),
                       lambda: maps.disconnect(m, 9), lambda: maps.disconnect(m, -1),
                       lambda: maps.steps_of(m, "zz", [])):
            with self.assertRaises(maps.MapError) as err:
                change()
            self.assertEqual(len(err.exception.problems), 1)
            self.assertEqual(m, before)
        one = maps.parse("# Map: X\n## Parts\n- a: A\n  - b: B\n")
        with self.assertRaises(maps.MapError):
            maps.remove_part(one, "a")
        self.assertEqual(maps.problems(maps.render(one)), [])
        self.assertEqual(maps.remove_part(one, "b"), ["b"])

    def test_what_is_typed_stays_on_its_line(self):
        """M010: control characters and line ends can't break the file, and what was cut has no space at its end."""
        m = maps.parse(THREE)
        pid = maps.add_part(m, "Tab\tand\x00zero\x1b", "a\r\n## Parts\n- z: Z", note="n" * 399 + " tail")
        self.assertEqual((m.index[pid].name, m.index[pid].line), ("Tab and zero", "a ## Parts - z: Z"))
        self.assertEqual(m.index[pid].note, "n" * 399)
        maps.connect(m, pid, "a", "x|y", "p|q")
        self.assertEqual(maps.parse(maps.render(m)), m)

    def test_depth(self):
        """M010: an operation never makes a map that can't be read back."""
        m = maps.parse(chain(maps.MAX_DEPTH))
        maps.add_part(m, "Side")
        maps.add_part(m, "Inner", inside="side")
        for change in (lambda: maps.add_part(m, "More", inside=f"p{maps.MAX_DEPTH - 1}"),
                       lambda: maps.move_part(m, "side", f"p{maps.MAX_DEPTH - 2}")):
            with self.assertRaises(maps.MapError):
                change()
        maps.move_part(m, "side", f"p{maps.MAX_DEPTH - 3}")
        self.assertEqual(maps.problems(maps.render(m)), [])

    def test_two_connections_between_the_same_parts(self):
        """M011: both are kept apart by their label, and one that goes or comes is said."""
        old = maps.parse(THREE.replace("- a -> b: reads\n", "- a -> b: reads\n- a -> b: writes\n"))
        new = maps.parse(THREE)
        self.assertEqual([c["text"] for c in maps.compare(old, new)], ["removed the connection \"A\" -> \"B\" (writes)"])
        self.assertEqual([c["text"] for c in maps.compare(new, old)], ["connected \"A\" -> \"B\": writes"])
        self.assertEqual(maps.compare(old, copy.deepcopy(old)), [])
        relabelled = maps.parse(THREE.replace("reads", "copies"))
        self.assertEqual([c["text"] for c in maps.compare(new, relabelled)],
                         ["changed the connection \"A\" -> \"B\": label \"reads\" -> \"copies\""])

    def test_the_text_around_counts(self):
        """M011, M012: a change outside the parts and connections is said, and is more than code: lines."""
        old, new = maps.parse(THREE), maps.parse(THREE + "\n## Notes\nmine\n")
        self.assertEqual(maps.compare(old, new), [{"text": "changed the text around the parts and connections", "parts": []}])
        self.assertFalse(maps.only_code_changed(old, new))


class BriefTests(unittest.TestCase):
    def test_only_code_lines_stay(self):
        """M037: a brief's code: lines stay; anything more, a broken map or a deleted one is put back, with a note."""
        coded = MAP.replace("code: ui/", "code: ui/, web/")
        self.assertEqual(maps.settle_code_lines(MAP, coded), (coded, ""))
        self.assertEqual(maps.settle_code_lines(MAP, MAP), (MAP, ""))
        crlf = coded.replace("\n", "\r\n")
        self.assertEqual(maps.settle_code_lines(MAP, crlf), (crlf, ""))
        for after in (coded.replace("Screens", "Pages"), coded.replace("asks", "tells"), coded + "\n## More\nx\n", "gone",
                      "", None):
            self.assertEqual(maps.settle_code_lines(MAP, after), (MAP, PUT_BACK), after)
        self.assertEqual(maps.settle_code_lines(None, "a new map"), ("a new map", ""))       # there was none before
        self.assertEqual(maps.settle_code_lines(None, None), (None, ""))
        self.assertEqual(maps.settle_code_lines("broken", "broken"), ("broken", ""))
        self.assertEqual(maps.settle_code_lines("broken", MAP), ("broken", PUT_BACK))


class Merging(unittest.TestCase):
    def merge(self, base, ours, theirs):
        kept = [maps.parse(x) for x in (base, ours, theirs)]
        given = copy.deepcopy(kept)
        m, conflicts = maps.merge(*given)
        self.assertEqual(given, kept)                                   # what was given is never changed
        self.assertEqual(maps.problems(maps.render(m)), [])
        self.assertEqual(maps.parse(maps.render(m)).index.keys(), m.index.keys())
        return m, conflicts

    def test_v1s_cases(self):
        """M001, M002, M003, M004: v1's MergeTests."""
        m, conflicts = self.merge(MAP, MAP.replace("the heart of it", "the heart"),
                                  MAP.replace("what you see", "every screen")
                                  .replace("  code: ui/\n", "  code: ui/\n- report: Report | totals by month\n")
                                  .replace("- ui -> core: asks\n", "- ui -> core: asks\n- report -> core: reads\n"))
        self.assertEqual((conflicts, m.index["core"].line, m.index["ui"].line), ([], "the heart", "every screen"))
        self.assertEqual([(c.a, c.b) for c in m.connections], [("ui", "core"), ("report", "core")])
        mine = MAP.replace("what you see", "mine")
        m, conflicts = self.merge(MAP, mine, MAP.replace("what you see", "theirs"))
        self.assertEqual((m.index["ui"].line, conflicts),
                         ("mine", ["\"Screens\" (ui): its line changed on both sides; the project's stays"]))
        no_ui = MAP.replace("- ui: Screens | what you see\n  code: ui/\n", "").replace("\n## Connections\n- ui -> core: asks\n", "")
        m, conflicts = self.merge(MAP, mine, no_ui)
        self.assertEqual((sorted(m.index), conflicts),
                         (["core", "ui"], ["the idea removed \"Screens\" (ui), but it changed on the project's map meanwhile, "
                                           "so it stays"]))
        m, conflicts = self.merge(MAP, MAP, no_ui)
        self.assertEqual((list(m.index), m.connections, conflicts), (["core"], [], []))
        m, conflicts = self.merge("# Map\n\n## Parts\n- a: A\n- b: B\n", "# Map\n\n## Parts\n- a: A\n  - b: B\n",
                                  "# Map\n\n## Parts\n- b: B\n  - a: A\n")
        self.assertEqual(([p.id for p in m.parts], m.index["b"].parent), (["a"], "a"))        # the project's own move stays
        self.assertEqual(conflicts, ["\"A\" (a) would be inside itself, so it is at the top"])
        m, conflicts = self.merge("# Map\n\n## Parts\n- c: C\n- a: A\n- b: B\n",
                                  "# Map\n\n## Parts\n- c: C\n- a: A\n  - b: B\n",
                                  "# Map\n\n## Parts\n- b: B\n  - a: A\n  - c: C\n")
        self.assertEqual((m.index["a"].parent, m.index["b"].parent, m.index["c"].parent), ("", "a", "b"))
        self.assertEqual(conflicts, ["\"A\" (a) would be inside itself, so it is at the top"])

    def test_a_part_whose_holder_is_gone(self):
        """M003: a part the project put into a part the idea removed isn't lost: it goes to the top, and that is said."""
        base = "# Map\n\n## Parts\n- a: A\n- b: B\n"
        m, conflicts = self.merge(base, base + "  - new: New | mine\n", "# Map\n\n## Parts\n- a: A\n")
        self.assertEqual([p.id for p in m.parts], ["a", "new"])
        self.assertEqual(conflicts, ["\"New\" (new) is at the top now, since the part that held it is gone"])

    def test_added_on_both_sides(self):
        """M002: the same id added twice: the same is no conflict, another keeps the project's."""
        new = MAP.replace("\n## Conn", "- log: Log | {}\n\n## Conn")
        m, conflicts = self.merge(MAP, new.format("mine"), new.format("mine"))
        self.assertEqual((m.index["log"].line, conflicts), ("mine", []))
        m, conflicts = self.merge(MAP, new.format("mine"), new.format("theirs"))
        self.assertEqual((m.index["log"].line, conflicts),
                         ("mine", ["\"Log\" (log) was added on both sides; the project's version stays"]))

    def test_connections_that_clash_are_said(self):
        """M002: a connection both sides touched keeps the project's, and is listed once."""
        def with_label(label):
            return THREE.replace("- a -> b: reads\n", f"- a -> b: {label}\n" if label else "")
        both = "the connection \"A\" -> \"B\""
        for ours, theirs, label, said in (
                ("mine", "theirs", "mine", [f"{both} changed on both sides; the project's stays"]),
                ("same", "same", "same", []), ("reads", "theirs", "theirs", []), ("mine", "reads", "mine", []),
                ("", "theirs", None, [f"{both} was removed from the project's map, so the idea's changes to it were left out"]),
                ("mine", "", "mine", [f"the idea removed {both}, but it changed on the project's map meanwhile, so it stays"]),
                ("reads", "", None, []), ("", "reads", None, []), ("", "", None, [])):
            with self.subTest(ours=ours, theirs=theirs):
                m, conflicts = self.merge(THREE, with_label(ours), with_label(theirs))
                self.assertEqual(conflicts, said)
                self.assertEqual([c.label for c in m.connections if (c.a, c.b) == ("a", "b")], [label] if label else [])
        m, conflicts = self.merge(THREE, THREE + "- a -> c: mine\n", THREE + "- a -> c: theirs\n")
        self.assertEqual(conflicts, ["the connection \"A\" -> \"C\" was added on both sides; the project's version stays"])

    def test_a_connection_whose_part_is_gone(self):
        """M003: it goes with the part; when a side had just made or changed it, that is said, once."""
        no_c = THREE.replace("- c: C | three\n", "").replace("- b -> c: feeds\n", "")
        m, conflicts = self.merge(THREE, THREE, no_c)
        self.assertEqual((len(m.connections), conflicts), (1, []))
        left = "the connection \"B\" -> \"C\" was left out, since one of its parts is gone"
        _, conflicts = self.merge(THREE, THREE.replace("feeds", "fills"), no_c)
        self.assertEqual(conflicts, [left])
        _, conflicts = self.merge(THREE, no_c, THREE.replace("feeds", "fills"))
        self.assertEqual(conflicts, [left])
        _, conflicts = self.merge(THREE, no_c, THREE + "- a -> c: asks\n")
        self.assertEqual(conflicts, ["the connection \"A\" -> \"C\" was left out, since one of its parts is gone"])

    def test_two_connections_between_the_same_parts(self):
        """M001: neither side's second connection is lost."""
        two = THREE.replace("- a -> b: reads\n", "- a -> b: reads\n- a -> b: writes\n")
        m, conflicts = self.merge(THREE, THREE, two)
        self.assertEqual((sorted(c.label for c in m.connections), conflicts), (["feeds", "reads", "writes"], []))
        m, conflicts = self.merge(two, two, THREE)
        self.assertEqual((sorted(c.label for c in m.connections), conflicts), (["feeds", "reads"], []))

    def test_the_text_around(self):
        """M001: the user's own text in the map survives an idea's merge."""
        mine, theirs = THREE + "\n## Notes\nmine\n", THREE + "\n## Notes\ntheirs\n"
        self.assertEqual(self.merge(THREE, mine, THREE)[0].other, "## Notes\nmine")
        self.assertEqual(self.merge(THREE, THREE, theirs)[0].other, "## Notes\ntheirs")
        m, conflicts = self.merge(THREE, mine, theirs)
        clash = "the text around the parts and connections changed on both sides; the project's stays"
        self.assertEqual((m.other, conflicts), ("## Notes\nmine", [clash]))
        intro_mine = mine.replace("## Parts", "mine intro\n\n## Parts")
        intro_theirs = theirs.replace("## Parts", "their intro\n\n## Parts")
        m, conflicts = self.merge(THREE, intro_mine, intro_theirs)
        self.assertEqual((m.intro, m.other, conflicts), ("mine intro", "## Notes\nmine", [clash]))

    def test_nothing_left(self):
        """M004: two maps that take out each other's last parts are refused, not made empty."""
        two = "# Map: X\n\n## Parts\n- a: A\n- b: B\n"
        with self.assertRaises(maps.MapError):
            maps.merge(maps.parse(two), maps.parse(two.replace("- b: B\n", "")), maps.parse(two.replace("- a: A\n", "")))

    def test_too_deep_after_a_merge(self):
        """M001: two moves that together go deeper than a map may still give a map that can be read."""
        base = chain(12) + "- x: X\n"
        ours = chain(12) + "- x: X\n" + "".join(f"{'  ' * k}- q{k}: Q{k}\n" for k in range(1, 12))
        m, conflicts = self.merge(base, ours, chain(12) + "  " * 12 + "- x: X\n")
        self.assertIn("q11", m.index)
        self.assertEqual(conflicts, ["\"Q8\" (q8) is at the top now, since it was more than 20 levels deep"])


class Others(unittest.TestCase):
    def test_the_audits_of_a_part(self):
        """A027: Windows spelling, capitals and "./" find the same unit; the units come back as they were given."""
        scopes = ["App/Library", "app/downloads", "Piano Edu.py"]
        self.assertEqual(maps.code_units([".\\app\\library\\files.py"], scopes), ["App/Library"])
        self.assertEqual(maps.code_units(["APP/"], scopes), ["App/Library", "app/downloads"])
        self.assertEqual(maps.code_units(["app/lib"], scopes), [])
        self.assertEqual(maps.code_units([], scopes), [])
        self.assertEqual(maps.code_units(["."], iter(scopes)), scopes)

    def test_it_is_not_a_flow(self):
        """The module is in the registry's list of what isn't a flow, so the registry has no fault."""
        self.assertIn("maps", registry.NOT_FLOWS)
        self.assertFalse(hasattr(maps, "FLOW") or not hasattr(maps, "merge"))
        self.assertEqual(registry.check(registry.flows(), registry.module_names()), [])

    def test_it_touches_nothing(self):
        """The module only works on what it is given: no file, clock, process or context."""
        text = (support.CODE / "thinkerer" / "flows" / "maps.py").read_text(encoding="utf-8")
        self.assertIn("def merge(", text)
        for word in ("import os", "import time", "subprocess", "pathlib", "ctx", "open("):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
