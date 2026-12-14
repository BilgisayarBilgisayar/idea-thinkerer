"""The map file (SPEC.md 5.8, part 2): reading, checking and writing MAP.md, and progress per part."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import maps                                                    # noqa: E402
from tasks import parse_progress                               # noqa: E402

SAMPLE = """# Map: Watch Companion

## Parts
- library: Library and Stremio | your films and series, kept in step with Stremio
  code: app/library/, app/stremio/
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


class ParseTests(unittest.TestCase):
    def test_the_sample_reads_as_written(self):
        m = maps.parse(SAMPLE)
        self.assertEqual(m.title, "Watch Companion")
        self.assertEqual([p.id for p in m.parts], ["library", "downloads", "advice"])
        self.assertEqual([p.id for p in m.children("downloads")], ["net-rules", "engine"])
        self.assertEqual(m.index["caps"].parent, "engine")
        self.assertEqual(m.index["library"].code, ["app/library/", "app/stremio/"])
        self.assertEqual(m.index["net-rules"].note, "your own rules decide, never a default")
        self.assertEqual(m.index["engine"].line, "resume and speed caps")
        self.assertEqual([p.id for p in m.path("caps")], ["downloads", "engine", "caps"])
        self.assertEqual(sorted(m.within("downloads")), ["caps", "downloads", "engine", "net-rules"])
        c = m.connections[1]
        self.assertEqual((c.a, c.b, c.label, c.note, c.both), ("net-rules", "engine", "allows",
                                                               "the engine asks before each start", False))
        self.assertTrue(m.connections[2].both)

    def test_writing_it_back_reads_the_same(self):
        m = maps.parse(SAMPLE)
        again = maps.parse(maps.render(m))
        self.assertEqual(again, m)
        self.assertEqual(maps.render(again), maps.render(m))

    def test_problems_are_named_with_their_lines(self):
        bad = ("# Map: X\n\n## Parts\n- a: A | one\n- a: Again | two\n- Bad Id: B\n    - deep: Too deep\n"
               "- b:  | no name\nsome prose\n\n## Connections\n- a -> nowhere: x\n- a -> a: self\nnot one\n")
        found = maps.problems(bad)
        text = "\n".join(found)
        for want in ("line 5: the id \"a\" is used twice", "line 6: not a part",
                     "line 7: \"deep\" is indented deeper", "line 8: \"b\" has no name", "line 9: not a part",
                     "line 12: the connection names \"nowhere\"", "line 13: a part can't connect to itself",
                     "line 14: not a connection"):
            self.assertIn(want, text)
        self.assertEqual(len(maps.problems("# Map: X\n")), 1)                 # one problem, said once
        self.assertIn("no parts", maps.problems("# Map: X\n")[0])
        self.assertEqual(maps.problems(SAMPLE), [])

    def test_ids_from_names(self):
        self.assertEqual(maps.make_id("Library and Stremio"), "library-and-stremio")
        self.assertEqual(maps.make_id("Wi-Fi rules!"), "wi-fi-rules")
        self.assertEqual(maps.make_id("???"), "part")


class EditTests(unittest.TestCase):
    """Part 3: the operations behind the Map tab's forms, and the free comparison."""

    def test_operations_keep_the_map_readable(self):
        m = maps.parse(SAMPLE)
        pid = maps.add_part(m, "Wi-Fi | rules", "only\non campus", inside="downloads")
        self.assertEqual((pid, m.index[pid].name, m.index[pid].line), ("wi-fi-rules", "Wi-Fi / rules", "only on campus"))
        self.assertEqual(maps.add_part(m, "Engine"), "engine-2")                       # ids stay unique
        maps.move_part(m, "caps", "")
        self.assertEqual((m.index["caps"].parent, m.parts[-1].id), ("", "caps"))
        with self.assertRaises(maps.MapError):
            maps.move_part(m, "downloads", "net-rules")                                # inside itself
        maps.connect(m, "advice", "caps", "limits | picks", both=True)
        maps.edit_connection(m, 0, "reads what you like", "only liked titles", False)
        maps.remove_part(m, "downloads")                                               # and what's inside it
        self.assertNotIn("engine", m.index)
        self.assertFalse(any("net-rules" in (c.a, c.b) for c in m.connections))
        self.assertEqual(maps.problems(maps.render(m)), [])
        with self.assertRaises(maps.MapError):
            maps.connect(m, "advice", "advice")
        with self.assertRaises(maps.MapError):
            maps.add_part(m, "  ")

    def test_the_comparison_says_what_changed_by_id(self):
        old = maps.parse(SAMPLE)
        new = maps.parse(SAMPLE)
        self.assertEqual(maps.compare(old, new), [])
        new.parts.reverse()                                                            # order doesn't count
        self.assertEqual(maps.compare(old, new), [])
        maps.edit_part(new, "engine", "Download engine", "resume, caps and retries", "")
        maps.move_part(new, "caps", "")
        maps.add_part(new, "Subtitles", "fetches subtitles", inside="library")
        maps.remove_part(new, "advice")
        maps.edit_connection(new, 0, "allows", "", True)       # advice's went with it: net-rules -> engine is first
        maps.connect(new, "library", "subtitles", "asks for")
        texts = [c["text"] for c in maps.compare(old, new)]
        self.assertIn("renamed \"Engine\" (engine) to \"Download engine\"", texts)
        self.assertIn("changed what \"Download engine\" (engine) does: \"resume and speed caps\" -> "
                      "\"resume, caps and retries\"", texts)
        self.assertIn("moved \"Speed caps\" (caps) from inside \"Engine\" to at the top", texts)
        self.assertIn("added the part \"Subtitles\" (subtitles) inside \"Library and Stremio\": fetches subtitles", texts)
        self.assertIn("removed the part \"Advice\" (advice)", texts)
        self.assertIn("changed the connection \"Network rules\" <-> \"Download engine\": note \"the engine asks "
                      "before each start\" -> \"\"; now both ways", texts)
        self.assertIn("connected \"Library and Stremio\" -> \"Subtitles\": asks for", texts)
        self.assertFalse(any("advice -> library" in t or "\"Advice\" ->" in t for t in texts))   # gone with advice
        parts = {p for c in maps.compare(old, new) for p in c["parts"]}
        self.assertTrue({"engine", "caps", "subtitles", "library", "advice"} <= parts)

    def test_a_brief_may_change_only_code_lines(self):
        old = maps.parse(SAMPLE)
        new = maps.parse(SAMPLE)
        new.index["engine"].code = new.index["engine"].code + ["engine/extra.py"]
        self.assertTrue(maps.only_code_changed(old, new))
        renamed = maps.parse(SAMPLE)
        maps.edit_part(renamed, "engine", "Download engine", renamed.index["engine"].line, renamed.index["engine"].note)
        self.assertFalse(maps.only_code_changed(old, renamed))
        joined = maps.parse(SAMPLE)
        maps.connect(joined, "library", "caps", "asks")
        self.assertFalse(maps.only_code_changed(old, joined))


class ProgressTests(unittest.TestCase):
    STEPS = parse_progress("State: ACTIVE\n## Steps\n"
                           "- [x] 01 Set up the project (about 3% of a window)\n"
                           "- [x] 02 Library: import (about 5% of a window) (part: library)\n"
                           "- [ ] 03 Engine: resume (part: engine)\n"
                           "- [x] 04 Caps (part: caps)\n"
                           "- [ ] 05 Something (part: gone)\n").steps

    def test_a_part_counts_the_steps_inside_it(self):
        m = maps.parse(SAMPLE)
        p = maps.progress(m, self.STEPS)
        self.assertEqual(p["library"], (1, 1))
        self.assertEqual(p["engine"], (1, 2))                   # its own step and its inner part's
        self.assertEqual(p["downloads"], (1, 2))
        self.assertEqual(p["advice"], (0, 0))
        self.assertEqual(p[""], (1, 2))                         # no part, or a part that isn't on the map
        self.assertEqual([s.n for s in maps.steps_of(m, "downloads", self.STEPS)], [3, 4])

    def test_tags(self):
        self.assertEqual(maps.part_tag("Engine: resume (about 5% of a window) (part: engine)"), "engine")
        self.assertEqual(maps.part_tag("Set up"), "")
        self.assertEqual(maps.strip_tags("- [ ] 03 Engine (part: engine)\n- [ ] 04 B\n"), "- [ ] 03 Engine\n- [ ] 04 B\n")
        m = maps.parse(SAMPLE)
        self.assertEqual(maps.tag_problems(m, self.STEPS), ["step 05 names the part \"gone\", which isn't on the map"])

    def test_which_box_stands_for_a_part(self):
        m = maps.parse(SAMPLE)
        self.assertEqual(maps.shown_at(m, "caps"), "downloads")
        self.assertEqual(maps.shown_at(m, "caps", "downloads"), "engine")
        self.assertEqual(maps.shown_at(m, "library", "downloads"), "")    # outside what's shown
        self.assertEqual(maps.shown_at(m, "downloads", "downloads"), "")  # the part you're inside

    def test_the_audits_of_a_part(self):
        scopes = ["app/library", "app/downloads", "app/downloads/policy", "Piano Edu.py"]
        self.assertEqual(maps.code_units(["app/downloads/"], scopes), ["app/downloads", "app/downloads/policy"])
        self.assertEqual(maps.code_units(["app/downloads/policy.py"], scopes), ["app/downloads"])
        self.assertEqual(maps.code_units(["Piano Edu.py"], scopes), ["Piano Edu.py"])
        self.assertEqual(maps.code_units(["."], scopes), scopes)

    def test_the_parts_the_guide_book_describes(self):
        """Part 4: a section per part that steps name themselves, in the map's order."""
        m = maps.parse(SAMPLE)
        self.assertEqual([p.id for p in maps.walk(m)],
                         ["library", "downloads", "net-rules", "engine", "caps", "advice"])
        self.assertEqual([(p.id, ns) for p, ns in maps.built_by(m, self.STEPS)],
                         [("library", [2]), ("engine", [3]), ("caps", [4])])       # not "downloads": no step of its own


class RoughMapTests(unittest.TestCase):
    """Part 4: a proposal's "## Map" section, drawn on its page."""

    def test_parts_and_connections_with_prose_around_them(self):
        section = ("The parts, roughly:\n\n  - lib: Library | your films\n    note: kept in step\n"
                   "  - dl: Downloads | gets them\n  - lib -> dl: asks for one\n\nThat's all.\n")
        m = maps.parse(maps.rough_text(section, "Films"))
        self.assertEqual((m.title, [p.id for p in m.parts]), ("Films", ["lib", "dl"]))
        self.assertEqual(m.index["lib"].note, "kept in step")
        self.assertEqual([(c.a, c.b, c.label) for c in m.connections], [("lib", "dl", "asks for one")])

    def test_a_section_without_parts_draws_nothing(self):
        self.assertTrue(maps.problems(maps.rough_text("Just prose, no parts.\n")))
        self.assertTrue(maps.problems(maps.rough_text("- Library: your films\n")))     # not an id


if __name__ == "__main__":
    unittest.main()
