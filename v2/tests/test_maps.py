"""flows\\maps.py (step 49): the map of an app, as data. v1's cases of test_maps.py and MergeTests, then the S1 brief's rules."""
import support  # noqa: F401

import copy
import random
import time
import unittest

from thinkerer.flows import maps, registry
from thinkerer.store import work

SAMPLE = """# Map: Film Shelf

## Parts
- library: Library and sync | your films and series, kept in step with your account
  code: app/library/, app/sync/
- downloads: Downloads | gets each file to this PC, by your rules
  code: app/downloads/
  - net-rules: Network rules | Wi-Fi only, quiet hours
    code: app/downloads/policy.py
    note: your own rules decide, never a default
  - engine: Engine | resume and speed caps
    - caps: Speed caps | how fast, and when
- advice: Advice | picks for tonight

## Connections
- advice -> library: reads your likes
- net-rules -> engine: allows | the engine asks before each start
- library <-> downloads: keep each other current
"""
SHOP = ("# Map: Shop\n\n## Parts\n- core: Core | the heart of it\n  code: core/\n- ui: Screens | what you see\n  code: ui/\n\n"
        "## Connections\n- ui -> core: asks\n")
THREE = "# Map: T\n\n## Parts\n- a: A | one\n- b: B | two\n- c: C | three\n\n## Connections\n- a -> b: reads\n- b -> c: feeds\n"
NO_UI = "- ui: Screens | what you see\n  code: ui/\n"
PUT_BACK = "the brief changed more than code: lines in MAP.md, so the map was put back"
AROUND = "the text around the parts and connections changed on both sides; the project's stays"
STEPS = work.parse_progress("State: ACTIVE\n## Steps\n"
                            "- [x] 01 Set up the project (about 3% of a window)\n"
                            "- [x] 02 Library: import (about 5% of a window) (part: library)\n"
                            "- [ ] 03 Engine: resume (part: engine)\n"
                            "- [x] 04 Caps (part: caps)\n"
                            "- [ ] 05 Something (part: gone)\n").steps


def chain(n: int) -> str:
    return "# Map: Deep\n\n## Parts\n" + "".join(f"{'  ' * k}- p{k}: P{k}\n" for k in range(n))


class Reading(unittest.TestCase):
    def test_the_sample_reads_as_written(self):
        """F006: parts, nesting, code and note lines, connections, path and within."""
        m = maps.parse(SAMPLE)
        self.assertEqual((m.title, m.intro, m.other), ("Film Shelf", "", ""))
        self.assertEqual([p.id for p in m.parts], ["library", "downloads", "advice"])
        self.assertEqual([p.id for p in m.children("downloads")], ["net-rules", "engine"])
        self.assertEqual(m.index["caps"].parent, "engine")
        self.assertEqual(m.index["library"].code, ["app/library/", "app/sync/"])
        self.assertEqual(m.index["net-rules"].note, "your own rules decide, never a default")
        self.assertEqual(m.index["engine"].line, "resume and speed caps")
        self.assertEqual([p.id for p in m.path("caps")], ["downloads", "engine", "caps"])
        self.assertEqual(sorted(m.within("downloads")), ["caps", "downloads", "engine", "net-rules"])
        c = m.connections[1]
        self.assertEqual((c.a, c.b, c.label, c.note, c.both),
                         ("net-rules", "engine", "allows", "the engine asks before each start", False))
        self.assertTrue(m.connections[2].both)

    def test_writing_it_back_reads_the_same(self):
        """M007: parse(render(m)) is m, and render says the same again."""
        m = maps.parse(SAMPLE)
        again = maps.parse(maps.render(m))
        self.assertEqual(again, m)
        self.assertEqual(maps.render(again), maps.render(m))
        self.assertEqual(maps.render(m), SAMPLE)

    def test_problems_are_named_with_their_lines(self):
        """M008: every fault with its line."""
        bad = ("# Map: X\n\n## Parts\n- a: A | one\n- a: Again | two\n- Bad Id: B\n    - deep: Too deep\n"
               "- b:  | no name\nsome prose\n\n## Connections\n- a -> nowhere: x\n- a -> a: self\nnot one\n")
        text = "\n".join(maps.problems(bad))
        for want in ("line 5: the id \"a\" is used twice", "line 6: not a part",
                     "line 7: \"deep\" is indented deeper", "line 8: \"b\" has no name", "line 9: not a part",
                     "line 12: the connection names \"nowhere\"", "line 13: a part can't connect to itself",
                     "line 14: not a connection"):
            self.assertIn(want, text)
        self.assertEqual(len(maps.problems("# Map: X\n")), 1)                 # one problem, said once
        self.assertIn("no parts", maps.problems("# Map: X\n")[0])
        self.assertEqual(maps.problems(SAMPLE), [])

    def test_a_problem_quotes_little(self):
        """M008: at most 60 characters of the map are quoted, long ids too."""
        a, b = "a" * 200, "b" * 200
        found = maps.problems(f"# Map\n\n## Parts\n- {a}: X\n- {a}: Y\n- {b}: \n    - {a}: Z\n{a}{b}\n\n"
                              f"## Connections\n- {a} -> c{b}\n{b}\n")
        self.assertGreaterEqual(len(found), 6)
        for p in found:
            self.assertNotIn("a" * 61, p)
            self.assertNotIn("b" * 61, p)

    def test_long_runs_of_spaces_are_read_quickly(self):
        """M008: a line near the length limit can't hold the reader up."""
        gap = " " * 100_000
        began = time.monotonic()
        m = maps.parse(f"# Map{gap}: T\n##{gap}Parts\n- a: A{gap}x\n  note: n{gap}y\n  code: c{gap}z\n")
        maps.rough_text(f"- a: A{gap}x\n  note: n{gap}y\n")
        self.assertEqual(maps.part_tag(f"a step{gap}x{gap}(part: a)"), "a")
        self.assertEqual(maps.strip_tags(f"a step{gap}x{gap}(part: a) (part: b)"), f"a step{gap}x")
        self.assertLess(time.monotonic() - began, 10)
        self.assertEqual((m.index["a"].note, m.index["a"].code), (f"n{gap}y", [f"c{gap}z"]))

    def test_a_second_note_or_code_line_adds_to_the_first(self):
        """F006, M007: v1 kept only the last one, and lost the other when the map was written back."""
        m = maps.parse("# Map\n\n## Parts\n- a: A\n  note: one\n  code: x/\n  note: two\n  code: y/, z.py\n  note:\n")
        self.assertEqual((m.index["a"].note, m.index["a"].code), ("one two", ["x/", "y/", "z.py"]))
        self.assertEqual(maps.parse(maps.render(m)), m)

    def test_the_rest_of_the_file_stays(self):
        """F006, M007: the user's own text is kept, before and after the two sections."""
        text = ("\ufeff# Map: Films\r\n\r\nMy own words.\r\n\r\n- and a list\r\n\r\n## Parts\r\n- a: A | one\r\n\r\n"
                "## Later\r\n- not a part\r\n\r\n### Deeper\r\nx\r\n\r\n## Connections\r\n\r\n## Ideas\r\nmore\r\n")
        m = maps.parse(text)
        self.assertEqual((m.title, m.intro), ("Films", "My own words.\n\n- and a list"))
        self.assertEqual(m.other, "## Later\n- not a part\n\n### Deeper\nx\n\n## Ideas\nmore")
        self.assertEqual(maps.render(m), "# Map: Films\n\nMy own words.\n\n- and a list\n\n## Parts\n- a: A | one\n\n"
                                         "## Later\n- not a part\n\n### Deeper\nx\n\n## Ideas\nmore\n")
        self.assertEqual(maps.parse(maps.render(m)), m)

    def test_text_keeps_its_own_shape(self):
        """F006: tabs, indents and text above the title stay; only blank lines at the ends go."""
        m = maps.parse("Above.\n# Map: T\n\n\tindented\twith tabs  \n\n\n## Parts\n- a: A\n## Notes\n    code\n\n   \n")
        self.assertEqual((m.intro, m.other), ("Above.\n\n\tindented\twith tabs  ", "## Notes\n    code"))
        self.assertEqual(maps.parse(maps.render(m)), m)
        split = maps.parse("# Map: T\n## One\n1\n\n## Parts\n- a: A\n## Two\n2\n")
        self.assertEqual(split.other, "## One\n1\n\n## Two\n2")
        self.assertEqual(maps.parse(maps.render(split)), split)

    def test_the_title(self):
        """F006: "# Map" alone is no title, and only the first "# " line before the sections is one."""
        plain = maps.parse("# Map\n\n## Parts\n- a: A\n")
        self.assertEqual((plain.title, maps.render(plain)), ("", "# Map\n\n## Parts\n- a: A\n"))
        for head, title in (("# Map:", ""), ("# Map : Shop", "Shop"), ("# Map of things", "Map of things"),
                            ("# Map: Map", "Map"), ("# Mapping", "Mapping"), ("# Shop", "Shop")):
            m = maps.parse(f"{head}\n## Parts\n- a: A\n")
            self.assertEqual(m.title, title, head)
            self.assertEqual(maps.parse(maps.render(m)), m, head)
        kept = maps.parse("# Map\n\n# Note heading\n\n## Parts\n- a: A\n")
        self.assertEqual((kept.title, kept.intro), ("", "# Note heading"))
        self.assertEqual(maps.parse(maps.render(kept)), kept)

    def test_line_ends(self):
        """F006, M008: only a line end ends a line."""
        self.assertEqual(maps.parse("# Map: X\r## Parts\r- a: A\r").index["a"].name, "A")
        self.assertEqual(maps.parse("# Map: X\n## Parts\n- a: A\u2028B | x\x0cy\n").index["a"].name, "A\u2028B")
        self.assertIn("line 4: not a part", maps.problems("# Map: X\r\n## Parts\r\n- a: A\x0b\r\nprose\r\n")[0])

    def test_limits(self):
        """M008: too long or too deep is one problem."""
        self.assertEqual(maps.problems(chain(maps.MAX_DEPTH)), [])
        self.assertEqual(maps.problems(chain(21)), ["line 24: the parts go deeper than 20 levels"])
        self.assertEqual(maps.problems(chain(900)), ["line 24: the parts go deeper than 20 levels"])
        self.assertEqual(maps.problems("x" * (maps.MAX_TEXT + 1)), ["the map is longer than 1,000,000 characters"])
        full = SAMPLE + "\n## Notes\n"
        self.assertEqual(maps.problems(full + "x" * (maps.MAX_TEXT - len(full))), [])
        with self.assertRaises(maps.MapError) as err:
            maps.parse("")
        self.assertEqual(len(err.exception.problems), 1)

    def test_ids_from_names(self):
        """M009: lower case, hyphens, "part" when nothing is left; letters with marks keep their letter."""
        self.assertEqual(maps.make_id("Library and sync"), "library-and-sync")
        self.assertEqual(maps.make_id("Wi-Fi rules!"), "wi-fi-rules")
        self.assertEqual(maps.make_id("???"), "part")
        self.assertEqual(maps.make_id("Çalışma Işığı"), "calisma-isigi")
        self.assertEqual(maps.make_id("İndirilenler ve öğeler"), "indirilenler-ve-ogeler")
        self.assertEqual(maps.make_id("Cafe\u0301 ﬁles"), "cafe-files")
        self.assertEqual(maps.make_id("日本"), "part")
        self.assertEqual(maps.parse("# Map\n## Parts\n- al-ma: Çalışma\n").index["al-ma"].name, "Çalışma")


class Editing(unittest.TestCase):
    def test_operations_keep_the_map_readable(self):
        """M010: add, move, connect, edit and remove."""
        m = maps.parse(SAMPLE)
        pid = maps.add_part(m, "Wi-Fi | rules", "only\non campus", inside="downloads")
        self.assertEqual((pid, m.index[pid].name, m.index[pid].line), ("wi-fi-rules", "Wi-Fi / rules", "only on campus"))
        self.assertEqual(maps.add_part(m, "Engine"), "engine-2")
        maps.move_part(m, "caps", "")
        self.assertEqual((m.index["caps"].parent, m.parts[-1].id), ("", "caps"))
        with self.assertRaises(maps.MapError):
            maps.move_part(m, "downloads", "net-rules")
        maps.connect(m, "advice", "caps", "limits | picks", both=True)
        maps.edit_connection(m, 0, "reads what you like", "only liked titles", False)
        maps.remove_part(m, "downloads")
        self.assertNotIn("engine", m.index)
        self.assertFalse(any("net-rules" in (c.a, c.b) for c in m.connections))
        self.assertEqual(maps.problems(maps.render(m)), [])
        with self.assertRaises(maps.MapError):
            maps.connect(m, "advice", "advice")
        with self.assertRaises(maps.MapError):
            maps.add_part(m, "  ")

    def test_a_refused_change_changes_nothing(self):
        """M010: the reason in words, and the map as it was."""
        m = maps.parse(THREE)
        before = copy.deepcopy(m)
        no_part, no_link = "there is no part \"zz\"", "there is no such connection"
        for change, said in ((lambda: maps.edit_part(m, "zz", "N", "", ""), no_part),
                             (lambda: maps.edit_part(m, "a", " ", "x", ""), "a part needs a name"),
                             (lambda: maps.move_part(m, "zz", ""), no_part),
                             (lambda: maps.move_part(m, "a", "zz"), no_part),
                             (lambda: maps.move_part(m, "a", "a"), "\"A\" can't go inside itself or a part inside it"),
                             (lambda: maps.remove_part(m, "zz"), no_part),
                             (lambda: maps.add_part(m, "\n"), "a part needs a name"),
                             (lambda: maps.add_part(m, "N", inside="zz"), no_part + " to put it in"),
                             (lambda: maps.connect(m, "a", "zz"), no_part),
                             (lambda: maps.connect(m, "a", "a"), "a part can't connect to itself"),
                             (lambda: maps.edit_connection(m, 2, "x", "", False), no_link),
                             (lambda: maps.edit_connection(m, -1, "x", "", False), no_link),
                             (lambda: maps.disconnect(m, 9), no_link),
                             (lambda: maps.disconnect(m, -1), no_link),
                             (lambda: maps.steps_of(m, "zz", STEPS), no_part)):
            with self.assertRaises(maps.MapError) as err:
                change()
            self.assertEqual(err.exception.problems, [said])
            self.assertEqual(m, before)
        one = maps.parse("# Map: X\n## Parts\n- a: A\n  - b: B\n")
        with self.assertRaises(maps.MapError):
            maps.remove_part(one, "a")
        self.assertEqual(maps.problems(maps.render(one)), [])
        self.assertEqual(maps.remove_part(one, "b"), ["b"])
        maps.disconnect(m, 0)
        self.assertEqual([c.label for c in m.connections], ["feeds"])

    def test_what_is_typed_stays_on_its_line(self):
        """M010: control characters become spaces, and a cut text ends in no space."""
        self.assertEqual(maps.clean("a\x00b\x1b\x7fc\x85d\te"), "a b c d e")
        self.assertEqual(maps.clean("ab cd", 3), "ab")
        self.assertEqual(maps.clean("a\ud800b"), "a b")             # half a character can't be written to a file
        m = maps.parse(THREE)
        pid = maps.add_part(m, "Tab\tand\x00zero\x1b", "a\r\n## Parts\n- z: Z", note="n" * 399 + " tail")
        self.assertEqual((m.index[pid].name, m.index[pid].line), ("Tab and zero", "a ## Parts - z: Z"))
        self.assertEqual(m.index[pid].note, "n" * 399)
        maps.connect(m, pid, "a", "x|y", "p|q")
        self.assertEqual(maps.parse(maps.render(m)), m)

    def test_depth(self):
        """M010: an operation never goes below the deepest level."""
        m = maps.parse(chain(maps.MAX_DEPTH))
        maps.add_part(m, "Side")
        maps.add_part(m, "Inner", inside="side")
        before = copy.deepcopy(m)
        for change in (lambda: maps.add_part(m, "More", inside="p19"), lambda: maps.move_part(m, "side", "p18")):
            with self.assertRaises(maps.MapError) as err:
                change()
            self.assertEqual(err.exception.problems, ["the parts can't go deeper than 20 levels"])
            self.assertEqual(m, before)
        maps.move_part(m, "side", "p17")
        self.assertEqual(maps.problems(maps.render(m)), [])


class Comparing(unittest.TestCase):
    def test_the_comparison_says_what_changed_by_id(self):
        """M011: what changed, order ignored, with the parts it touches."""
        old, new = maps.parse(SAMPLE), maps.parse(SAMPLE)
        self.assertEqual(maps.compare(old, new), [])
        new.parts.reverse()
        self.assertEqual(maps.compare(old, new), [])
        maps.edit_part(new, "engine", "Download engine", "resume, caps and retries", "")
        maps.move_part(new, "caps", "")
        maps.add_part(new, "Subtitles", "fetches subtitles", inside="library")
        maps.remove_part(new, "advice")
        maps.edit_connection(new, 0, "allows", "", True)
        maps.connect(new, "library", "subtitles", "asks for")
        texts = [c["text"] for c in maps.compare(old, new)]
        self.assertIn("renamed \"Engine\" (engine) to \"Download engine\"", texts)
        self.assertIn("changed what \"Download engine\" (engine) does: \"resume and speed caps\" -> "
                      "\"resume, caps and retries\"", texts)
        self.assertIn("moved \"Speed caps\" (caps) from inside \"Engine\" to at the top", texts)
        self.assertIn("added the part \"Subtitles\" (subtitles) inside \"Library and sync\": fetches subtitles", texts)
        self.assertIn("removed the part \"Advice\" (advice)", texts)
        self.assertIn("changed the connection \"Network rules\" <-> \"Download engine\": note \"the engine asks "
                      "before each start\" -> \"\"; now both ways", texts)
        self.assertIn("connected \"Library and sync\" -> \"Subtitles\": asks for", texts)
        self.assertFalse(any("advice -> library" in t or "\"Advice\" ->" in t for t in texts))
        parts = {p for c in maps.compare(old, new) for p in c["parts"]}
        self.assertTrue({"engine", "caps", "subtitles", "library", "advice"} <= parts)

    def test_two_connections_between_the_same_parts(self):
        """M011: told apart by their label, or by their order when the labels are the same."""
        old = maps.parse(THREE.replace("- a -> b: reads\n", "- a -> b: reads\n- a -> b: writes\n"))
        new = maps.parse(THREE)
        self.assertEqual([c["text"] for c in maps.compare(old, new)], ["removed the connection \"A\" -> \"B\" (writes)"])
        self.assertEqual([c["text"] for c in maps.compare(new, old)], ["connected \"A\" -> \"B\": writes"])
        self.assertEqual(maps.compare(old, copy.deepcopy(old)), [])
        relabelled = maps.parse(THREE.replace("reads", "copies"))
        self.assertEqual([c["text"] for c in maps.compare(new, relabelled)],
                         ["changed the connection \"A\" -> \"B\": label \"reads\" -> \"copies\""])
        same = maps.parse(THREE.replace("- a -> b: reads\n", "- a -> b: reads\n- a -> b: reads | twice\n"))
        self.assertEqual([c["text"] for c in maps.compare(new, same)], ["connected \"A\" -> \"B\": reads (note: twice)"])

    def test_the_text_around_counts(self):
        """M011, M012: said last, and more than code: lines."""
        old = maps.parse(THREE)
        said = {"text": "changed the text around the parts and connections", "parts": []}
        for new in (maps.parse(THREE + "\n## Notes\nmine\n"), maps.parse(THREE.replace("## Parts", "mine\n\n## Parts"))):
            self.assertEqual(maps.compare(old, new), [said])
            self.assertFalse(maps.only_code_changed(old, new))
        renamed = maps.parse(THREE.replace("A | one", "Ay | one") + "\n## Notes\nmine\n")
        self.assertEqual(maps.compare(old, renamed)[-1], said)
        titled = maps.parse(THREE.replace("Map: T", "Map: U"))
        self.assertEqual(maps.compare(old, titled), [])
        self.assertFalse(maps.only_code_changed(old, titled))

    def test_a_brief_may_change_only_code_lines(self):
        """M012: a rename or a new connection is more than a code: line."""
        old, new = maps.parse(SAMPLE), maps.parse(SAMPLE)
        new.index["engine"].code = new.index["engine"].code + ["engine/extra.py"]
        self.assertTrue(maps.only_code_changed(old, new))
        renamed = maps.parse(SAMPLE)
        maps.edit_part(renamed, "engine", "Download engine", renamed.index["engine"].line, "")
        self.assertFalse(maps.only_code_changed(old, renamed))
        joined = maps.parse(SAMPLE)
        maps.connect(joined, "library", "caps", "asks")
        self.assertFalse(maps.only_code_changed(old, joined))
        one = maps.parse("# Map\n## Parts\n- a: A | x\n  note: y|z\n")
        self.assertFalse(maps.only_code_changed(one, maps.parse("# Map\n## Parts\n- a: A | x|y\n  note: z\n")))

    def test_only_code_lines_stay(self):
        """M037: anything more than code: lines, a broken map or a deleted one is put back, with a note."""
        coded = SHOP.replace("code: ui/", "code: ui/, web/")
        for after in (coded, SHOP, coded.replace("\n", "\r\n")):
            self.assertEqual(maps.settle_code_lines(SHOP, after), (after, ""))
        for after in (coded.replace("Screens", "Pages"), coded.replace("asks", "tells"), coded + "\n## More\nx\n", "gone",
                      "", None):
            self.assertEqual(maps.settle_code_lines(SHOP, after), (SHOP, PUT_BACK), after)
        self.assertEqual(maps.settle_code_lines(None, "a new map"), ("a new map", ""))
        self.assertEqual(maps.settle_code_lines(None, None), (None, ""))
        self.assertEqual(maps.settle_code_lines("broken", "broken"), ("broken", ""))
        self.assertEqual(maps.settle_code_lines("broken", SHOP), ("broken", PUT_BACK))


class Progressing(unittest.TestCase):
    def test_a_part_counts_the_steps_inside_it(self):
        """M013: its own steps and those inside it; the rest under ""."""
        m = maps.parse(SAMPLE)
        p = maps.progress(m, iter(STEPS))
        self.assertEqual((p["library"], p["engine"], p["downloads"], p["advice"], p[""]),
                         ((1, 1), (1, 2), (1, 2), (0, 0), (1, 2)))
        self.assertEqual([s.n for s in maps.steps_of(m, "downloads", STEPS)], [3, 4])

    def test_tags(self):
        """M014: read, stripped, and a part the map doesn't have is a problem."""
        self.assertEqual(maps.part_tag("Engine: resume (about 5% of a window) (part: engine)"), "engine")
        self.assertEqual(maps.part_tag("Set up"), "")
        self.assertEqual(maps.strip_tags("- [ ] 03 Engine (part: engine)\n- [ ] 04 B\n"), "- [ ] 03 Engine\n- [ ] 04 B\n")
        self.assertEqual(maps.tag_problems(maps.parse(SAMPLE), STEPS),
                         ["step 05 names the part \"gone\", which isn't on the map"])

    def test_which_box_stands_for_a_part(self):
        """M015: the box at the shown level."""
        m = maps.parse(SAMPLE)
        self.assertEqual(maps.shown_at(m, "caps"), "downloads")
        self.assertEqual(maps.shown_at(m, "caps", "downloads"), "engine")
        self.assertEqual(maps.shown_at(m, "library", "downloads"), "")
        self.assertEqual(maps.shown_at(m, "downloads", "downloads"), "")

    def test_the_parts_the_guide_book_describes(self):
        """W009: a section per part that steps name themselves, in the map's order."""
        m = maps.parse(SAMPLE)
        self.assertEqual([p.id for p in maps.walk(m)],
                         ["library", "downloads", "net-rules", "engine", "caps", "advice"])
        self.assertEqual([(p.id, ns) for p, ns in maps.built_by(m, STEPS)],
                         [("library", [2]), ("engine", [3]), ("caps", [4])])


class Rough(unittest.TestCase):
    def test_parts_and_connections_with_prose_around_them(self):
        """M016: a proposal's "## Map" section, titled by the idea."""
        section = ("The parts, roughly:\n\n  - lib: Library | your films\n    note: kept in step\n"
                   "  - dl: Downloads | gets them\n  - lib -> dl: asks for one\n\nThat's all.\n")
        m = maps.parse(maps.rough_text(section, "Films"))
        self.assertEqual((m.title, [p.id for p in m.parts]), ("Films", ["lib", "dl"]))
        self.assertEqual(m.index["lib"].note, "kept in step")
        self.assertEqual([(c.a, c.b, c.label) for c in m.connections], [("lib", "dl", "asks for one")])

    def test_the_title_and_the_lines(self):
        """M016: the title is one clean line, and only a line end ends a line."""
        m = maps.parse(maps.rough_text("- a: A\u2028B | one\r\n", "Films\n## Parts | x"))
        self.assertEqual((m.title, list(m.index), m.index["a"].name), ("Films ## Parts / x", ["a"], "A\u2028B"))
        self.assertEqual(maps.parse(maps.rough_text("- a: A\n")).title, "")

    def test_a_section_without_parts_draws_nothing(self):
        """M017: prose only, or bullets without an id."""
        self.assertTrue(maps.problems(maps.rough_text("Just prose, no parts.\n")))
        self.assertTrue(maps.problems(maps.rough_text("- Library: your films\n")))


class Merging(unittest.TestCase):
    def merge(self, base, ours, theirs):
        kept = [maps.parse(x) for x in (base, ours, theirs)]
        given = copy.deepcopy(kept)
        m, conflicts = maps.merge(*given)
        self.assertEqual(given, kept)
        self.assertEqual(maps.parse(maps.render(m)), m)
        return m, conflicts

    def test_the_ideas_changes_go_into_the_projects_map(self):
        """M001: both sides' changes, no conflicts."""
        m, conflicts = self.merge(SHOP, SHOP.replace("the heart of it", "the heart"),
                                  SHOP.replace("what you see", "every screen")
                                  .replace("  code: ui/\n", "  code: ui/\n- report: Report | totals by month\n")
                                  .replace("- ui -> core: asks\n", "- ui -> core: asks\n- report -> core: reads\n"))
        self.assertEqual((conflicts, m.index["core"].line, m.index["ui"].line), ([], "the heart", "every screen"))
        self.assertIn("report", m.index)
        self.assertEqual([(c.a, c.b) for c in m.connections], [("ui", "core"), ("report", "core")])

    def test_both_sides_changed_the_same_thing(self):
        """M002: the project's stays, and a removed part that changed is kept."""
        mine = SHOP.replace("what you see", "mine")
        m, conflicts = self.merge(SHOP, mine, SHOP.replace("what you see", "theirs"))
        self.assertEqual((m.index["ui"].line, conflicts),
                         ("mine", ["\"Screens\" (ui): its line changed on both sides; the project's stays"]))
        no_ui = SHOP.replace(NO_UI, "").replace("\n## Connections\n- ui -> core: asks\n", "")
        m, conflicts = self.merge(SHOP, mine, no_ui)
        self.assertEqual((sorted(m.index), conflicts),
                         (["core", "ui"], ["the idea removed \"Screens\" (ui), but it changed on the project's map "
                                           "meanwhile, so it stays"]))
        _, conflicts = self.merge(SHOP, no_ui, mine)
        self.assertEqual(conflicts, ["\"Screens\" (ui) was removed from the project's map, so the idea's changes to it "
                                     "were left out"])

    def test_a_part_removed_by_the_idea_goes(self):
        """M003: with its connections."""
        theirs = SHOP.replace(NO_UI, "").replace("\n## Connections\n- ui -> core: asks\n", "")
        m, conflicts = self.merge(SHOP, SHOP, theirs)
        self.assertEqual((list(m.index), m.connections, conflicts), (["core"], [], []))

    def test_added_on_both_sides(self):
        """M002: the same id twice is a conflict only when they differ."""
        new = SHOP.replace("\n## Conn", "- log: Log | {}\n\n## Conn")
        m, conflicts = self.merge(SHOP, new.format("mine"), new.format("mine"))
        self.assertEqual((m.index["log"].line, conflicts), ("mine", []))
        m, conflicts = self.merge(SHOP, new.format("mine"), new.format("theirs"))
        self.assertEqual((m.index["log"].line, conflicts),
                         ("mine", ["\"Log\" (log) was added on both sides; the project's version stays"]))

    def test_moves_that_would_nest_a_part_in_itself(self):
        """M004: one of them goes to the top, never a part that only hangs under them."""
        m, conflicts = self.merge("# Map\n\n## Parts\n- a: A\n- b: B\n", "# Map\n\n## Parts\n- a: A\n  - b: B\n",
                                  "# Map\n\n## Parts\n- b: B\n  - a: A\n")
        self.assertEqual(([p.id for p in m.parts], m.index["b"].parent), (["a"], "a"))
        self.assertEqual(conflicts, ["\"A\" (a) would be inside itself, so it is at the top"])
        m, conflicts = self.merge("# Map\n\n## Parts\n- c: C\n- a: A\n- b: B\n",
                                  "# Map\n\n## Parts\n- c: C\n- a: A\n  - b: B\n",
                                  "# Map\n\n## Parts\n- b: B\n  - a: A\n  - c: C\n")
        self.assertEqual((m.index["a"].parent, m.index["b"].parent, m.index["c"].parent), ("", "a", "b"))
        self.assertEqual(conflicts, ["\"A\" (a) would be inside itself, so it is at the top"])

    def test_a_part_whose_holder_is_gone(self):
        """M003: it goes to the top, and that is said."""
        base = "# Map\n\n## Parts\n- a: A\n- b: B\n"
        m, conflicts = self.merge(base, base + "  - new: New | mine\n", "# Map\n\n## Parts\n- a: A\n")
        self.assertEqual([p.id for p in m.parts], ["a", "new"])
        self.assertEqual(conflicts, ["\"New\" (new) is at the top now, since the part that held it is gone"])

    def test_too_deep_after_a_merge(self):
        """M001: two moves that together go too deep still give a map that can be read."""
        base = chain(12) + "- x: X\n"
        ours = base + "".join(f"{'  ' * k}- q{k}: Q{k}\n" for k in range(1, 12))
        m, conflicts = self.merge(base, ours, chain(12) + "  " * 12 + "- x: X\n")
        self.assertIn("q11", m.index)
        self.assertEqual(conflicts, ["\"Q8\" (q8) is at the top now, since it was more than 20 levels deep"])
        self.assertEqual([p.id for p in m.parts], ["p0", "q8"])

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
        _, conflicts = self.merge(THREE, THREE + "- a -> c: mine\n", THREE + "- a -> c: theirs\n")
        self.assertEqual(conflicts, ["the connection \"A\" -> \"C\" was added on both sides; the project's version stays"])
        _, conflicts = self.merge(THREE, THREE + "- a <-> c: mine\n", THREE + "- a -> c: theirs\n")
        self.assertEqual(conflicts, ["the connection \"A\" <-> \"C\" was added on both sides; the project's version stays"])

    def test_connections_merge_field_by_field(self):
        """M001, M002: as parts do."""
        def line(text):
            return THREE.replace("- a -> b: reads\n", f"- a {text}\n")
        m, conflicts = self.merge(THREE, line("-> b: reads | slowly"), line("<-> b: copies"))
        c = m.connections[0]
        self.assertEqual((c.label, c.note, c.both, conflicts), ("copies", "slowly", True, []))
        m, conflicts = self.merge(THREE, line("-> b: mine"), line("<-> b: theirs | new"))
        c = m.connections[0]
        self.assertEqual((c.label, c.note, c.both), ("mine", "new", True))
        self.assertEqual(conflicts, ["the connection \"A\" <-> \"B\" changed on both sides; the project's stays"])

    def test_a_connection_whose_part_is_gone(self):
        """M003: silent, unless a side had just made or changed it; then one line."""
        no_c = THREE.replace("- c: C | three\n", "").replace("- b -> c: feeds\n", "")
        m, conflicts = self.merge(THREE, THREE, no_c)
        self.assertEqual((len(m.connections), conflicts), (1, []))
        left = "the connection \"B\" -> \"C\" was left out, since one of its parts is gone"
        self.assertEqual(self.merge(THREE, THREE.replace("feeds", "fills"), no_c)[1], [left])
        self.assertEqual(self.merge(THREE, no_c, THREE.replace("feeds", "fills"))[1], [left])
        self.assertEqual(self.merge(THREE, no_c, THREE + "- a -> c: asks\n")[1],
                         ["the connection \"A\" -> \"C\" was left out, since one of its parts is gone"])

    def test_two_connections_are_both_kept(self):
        """M001: neither side's second connection is lost."""
        two = THREE.replace("- a -> b: reads\n", "- a -> b: reads\n- a -> b: writes\n")
        m, conflicts = self.merge(THREE, THREE, two)
        self.assertEqual((sorted(c.label for c in m.connections), conflicts), (["feeds", "reads", "writes"], []))
        m, conflicts = self.merge(two, two, THREE)
        self.assertEqual((sorted(c.label for c in m.connections), conflicts), (["feeds", "reads"], []))

    def test_the_text_around(self):
        """M001: the user's own text survives; a clash is said once."""
        mine, theirs = THREE + "\n## Notes\nmine\n", THREE + "\n## Notes\ntheirs\n"
        self.assertEqual(self.merge(THREE, mine, THREE)[0].other, "## Notes\nmine")
        self.assertEqual(self.merge(THREE, THREE, theirs)[0].other, "## Notes\ntheirs")
        m, conflicts = self.merge(THREE, mine, theirs)
        self.assertEqual((m.other, conflicts), ("## Notes\nmine", [AROUND]))
        m, conflicts = self.merge(THREE, mine.replace("## Parts", "mine intro\n\n## Parts"),
                                  theirs.replace("## Parts", "their intro\n\n## Parts"))
        self.assertEqual((m.intro, m.other, conflicts), ("mine intro", "## Notes\nmine", [AROUND]))

    def test_the_title_is_the_projects(self):
        """M001: also when the project's map has none."""
        m, _ = self.merge(THREE, THREE.replace("# Map: T", "# Map"), THREE.replace("Map: T", "Map: U"))
        self.assertEqual(m.title, "")

    def test_nothing_left(self):
        """M004: refused, not made empty."""
        two = "# Map: X\n\n## Parts\n- a: A\n- b: B\n"
        with self.assertRaises(maps.MapError) as err:
            maps.merge(maps.parse(two), maps.parse(two.replace("- b: B\n", "")), maps.parse(two.replace("- a: A\n", "")))
        self.assertEqual(err.exception.problems, ["the merged map has no parts"])


class Audits(unittest.TestCase):
    def test_the_audits_of_a_part(self):
        """A027: the units in and under a folder, the one holding a file, "." every one."""
        scopes = ["app/library", "app/downloads", "app/downloads/policy", "Notes Box.py"]
        self.assertEqual(maps.code_units(["app/downloads/"], scopes), ["app/downloads", "app/downloads/policy"])
        self.assertEqual(maps.code_units(["app/downloads/policy.py"], scopes), ["app/downloads"])
        self.assertEqual(maps.code_units(["Notes Box.py"], scopes), ["Notes Box.py"])
        self.assertEqual(maps.code_units(["."], scopes), scopes)
        for whole in (".", "./", ""):                                     # an audit unit of the whole app holds it all
            self.assertEqual(maps.code_units(["src/app.py"], [whole]), [whole])
        self.assertEqual(maps.code_units(["src/app.py"], ["app", "."]), ["."])
        self.assertEqual(maps.code_units([], ["."]), [])

    def test_spelling(self):
        """A027: capitals, backslashes and "./" don't matter, and an empty string is no path."""
        scopes = ["App/Library", "app\\downloads", "Notes Box.py"]
        self.assertEqual(maps.code_units([".\\app\\library\\files.py"], scopes), ["App/Library"])
        self.assertEqual(maps.code_units(["APP/"], scopes), ["App/Library", "app\\downloads"])
        self.assertEqual(maps.code_units(["app/lib"], scopes), [])
        self.assertEqual(maps.code_units(["", ""], scopes), [])
        self.assertEqual(maps.code_units(["./"], iter(scopes)), scopes)
        self.assertEqual(maps.code_units(["app", "notes box.py"], iter(scopes)), scopes)


WORDS = ("a", "Films", "Çay", "ışık", "x|y", "p: q", "->", "<->", "## Parts", "- z: Z", "\t", "\u2028", "  ", "note:", "code:",
         "(part: a)", "#")


def phrase(rng: random.Random) -> str:
    return " ".join(rng.choice(WORDS) for _ in range(rng.randint(0, 4)))


def alter(rng: random.Random, m: maps.Map, times: int) -> None:
    """Random operations; the refused ones change nothing."""
    for _ in range(times):
        ids = list(m.index)
        pid, other, k = rng.choice(ids), rng.choice(["", *ids]), rng.randrange(len(m.connections) + 1)
        kind = rng.randrange(10)
        try:
            if kind == 0:
                maps.add_part(m, phrase(rng), phrase(rng), other, phrase(rng))
            elif kind == 1:
                maps.edit_part(m, pid, rng.choice((m.index[pid].name, phrase(rng))), phrase(rng), phrase(rng))
            elif kind == 2:
                maps.move_part(m, pid, other)
            elif kind == 3:
                maps.remove_part(m, pid)
            elif kind in (4, 5):
                maps.connect(m, pid, other or pid, rng.choice(("", "x", phrase(rng))), phrase(rng), rng.random() < 0.3)
            elif kind == 6:
                maps.disconnect(m, k)
            elif kind == 7:
                maps.edit_connection(m, k, rng.choice(("", "x", phrase(rng))), phrase(rng), rng.random() < 0.3)
            elif kind == 8:
                m.index[pid].code = rng.choice(([], ["app/"], ["a b.py", "c/"]))
            elif rng.random() < 0.5:
                m.intro = rng.choice(("", "My words.", "a\n\n- b: c\n# not a title", "    indented\n\ttext"))
            else:
                m.other = rng.choice(("", "## Notes\nmine", "## Later\n- a -> b\n\n### Deeper\n\n## Ideas"))
        except maps.MapError:
            pass


def random_map(rng: random.Random) -> maps.Map:
    m = maps.Map(maps.clean(phrase(rng)))
    maps.add_part(m, "Root")
    alter(rng, m, rng.randint(0, 40))
    return m


class Random(unittest.TestCase):
    def test_random_maps_read_back(self):
        """F006, M007, M010: 300 maps made by operations, and the same text written less tidily."""
        rng = random.Random(49)
        for _ in range(300):
            m = random_map(rng)
            text = maps.render(m)
            self.assertEqual(maps.parse(text), m, text)
            untidy = "Above.\n" + text.replace("\n## Parts", "\n## Extra\nx\n\n## Parts").replace("\n- ", "\n\n* ")
            read = maps.parse(untidy.replace("\n", rng.choice(("\r\n", "\r", "\n"))))
            self.assertEqual(maps.parse(maps.render(read)), read, untidy)

    def test_random_merges_read_back(self):
        """M001, M003, M004: a part of one side is missing only when the other side removed it."""
        rng = random.Random(4901)
        merged_maps = 0
        for _ in range(300):
            base = random_map(rng)
            ours, theirs = copy.deepcopy(base), copy.deepcopy(base)
            alter(rng, ours, rng.randint(0, 12))
            alter(rng, theirs, rng.randint(0, 12))
            given = copy.deepcopy((base, ours, theirs))
            try:
                m, _ = maps.merge(base, ours, theirs)
            except maps.MapError as e:
                self.assertEqual(e.problems, ["the merged map has no parts"])
                continue
            merged_maps += 1
            self.assertEqual((base, ours, theirs), given)
            self.assertEqual(maps.parse(maps.render(m)), m, maps.render(m))
            for side, opposite in ((ours, theirs), (theirs, ours)):
                for pid in side.index.keys() - m.index.keys():
                    self.assertTrue(pid in base.index and pid not in opposite.index, pid)
        self.assertGreater(merged_maps, 250)


class NotAFlow(unittest.TestCase):
    def test_it_is_in_the_registrys_list(self):
        """E14: the module is named as not a flow."""
        self.assertEqual(registry.NOT_FLOWS["maps"], "the map of an app as data; its runs and draft come with step 50")


if __name__ == "__main__":
    unittest.main()
