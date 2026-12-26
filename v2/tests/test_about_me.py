"""flows\\about_me.py (step 37): the sections of about-me.md, read, cut out and replaced without touching the rest."""
import support  # noqa: F401

import threading
import unittest

from thinkerer import config
from thinkerer.context import Context
from thinkerer.flows import about_me
from thinkerer.store import files

BOM = "\ufeff"
TEXT = ("# About me\n\n## Work\n- Piyano çalarım.\n\n## Taste (learned from the looks you picked)\nWhat shows.\n\n"
        "### Design\n- old\n\n---\n\n## Other\n- x\n\n## How proposals use this profile\nShort.\n")


class Base(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.path = self.root / "ideas" / "about-me.md"
        self.path.parent.mkdir(parents=True)


class Pure(Base):
    def test_the_section(self):
        """L012: the body under the heading, with its subsections, up to the next section or a rule line."""
        body = about_me.section(TEXT, "Taste")
        self.assertEqual(body, "What shows.\n\n### Design\n- old")
        self.assertEqual(about_me.section(TEXT, "Tast"), "")
        self.assertEqual(about_me.section(TEXT, "Nothing"), "")
        self.assertEqual(about_me.section("## Taste(x)\n- a\n", "Taste"), "- a")
        self.assertEqual(about_me.section(BOM + "## Taste\r\n- a\r\n", "Taste"), "- a")
        self.assertEqual(about_me.section("## Tastes\n- a\n", "Taste"), "")

    def test_without(self):
        """L012: only the section itself is left out; any other change still shows."""
        changed = TEXT.replace("- old", "- new")
        self.assertEqual(about_me.without(TEXT, "Taste"), about_me.without(changed, "Taste"))
        self.assertNotEqual(about_me.without(TEXT, "Taste"), about_me.without(TEXT.replace("- x", "- y"), "Taste"))
        self.assertIn("## Other", about_me.without(TEXT, "Taste"))

    def test_twice_the_first_counts(self):
        """The same section twice: the first counts, the second stays."""
        twice = "## Taste\n- a\n\n## Taste\n- b\n"
        self.assertEqual(about_me.section(twice, "Taste"), "- a")
        files.write_text(self.path, twice)
        about_me.put(self.ctx, "Taste", "- c")
        self.assertEqual(files.read_text(self.path), "## Taste\n- c\n\n## Taste\n- b\n")


class Put(Base):
    def test_only_the_body_changes(self):
        """L012, S027: the heading line, a rule line and every other section stay byte for byte."""
        files.write_text(self.path, TEXT)
        about_me.put(self.ctx, "Taste", "- yeni şey\n\n### Beyond design\n- ığüşöç İ")
        self.assertEqual(files.read_text(self.path),
                         TEXT.replace("What shows.\n\n### Design\n- old", "- yeni şey\n\n### Beyond design\n- ığüşöç İ"))

    def test_bom_crlf_and_mixed_ends(self):
        """F019: a BOM and CRLF stay; lines outside the section keep their own ends."""
        raw = (BOM + "## A\r\nmixed\n## Taste\r\n- o\r\n\r\n## B\r\nz").encode()
        self.path.write_bytes(raw)
        about_me.put(self.ctx, "Taste", "- n\n- m")
        self.assertEqual(self.path.read_bytes(), raw.replace(b"- o", b"- n\r\n- m"))

    def test_spaces_after_the_old_text_go_with_it(self):
        """L012: they were the old last line's, not the new one's."""
        for end in ("\n", "\r\n"):
            files.write_bytes(self.path, f"## Taste{end}- old  \t{end}{end}## B{end}z".encode())
            about_me.put(self.ctx, "Taste", "- new")
            self.assertEqual(self.path.read_bytes(), f"## Taste{end}- new{end}{end}## B{end}z".encode())

    def test_missing_section_and_file(self):
        """A missing section goes above "How proposals use this profile", else at the end."""
        files.write_text(self.path, "## A\n- a")
        about_me.put(self.ctx, "Taste", "- t")
        self.assertEqual(files.read_text(self.path), "## A\n- a\n\n## Taste\n- t\n")
        self.path.unlink()
        about_me.put(self.ctx, "Taste", "- t")
        self.assertEqual(files.read_text(self.path), "## Taste\n- t\n")

    def test_an_empty_section(self):
        files.write_text(self.path, "## Taste\n## B\n- b\n")
        about_me.put(self.ctx, "Taste", "- t")
        self.assertEqual(files.read_text(self.path), "## Taste\n- t\n\n## B\n- b\n")
        files.write_text(self.path, "## Taste")
        about_me.put(self.ctx, "Taste", "- t")
        self.assertEqual(files.read_text(self.path), "## Taste\n- t\n")

    def test_a_body_that_would_leave_its_section_is_refused(self):
        """S027: a heading or a rule line in the body would become text outside the section."""
        files.write_text(self.path, TEXT)
        for body in ("- a\n## Work\n- no", "# x", "- a\n---\n- b", "- a\r## x"):
            with self.subTest(body), self.assertRaises(ValueError):
                about_me.put(self.ctx, "Taste", body)
        self.assertEqual(files.read_text(self.path), TEXT)

    def test_a_file_that_cannot_be_read_is_never_overwritten(self):
        self.path.write_bytes(b"\xff\xfe\x00")
        with self.assertRaises(ValueError):
            about_me.put(self.ctx, "Taste", "- a")
        self.assertEqual(self.path.read_bytes(), b"\xff\xfe\x00")
        self.assertEqual(about_me.read(self.ctx), "")

    def test_expect(self):
        """A section changed since it was read isn't replaced."""
        files.write_text(self.path, TEXT)
        with self.assertRaises(about_me.Changed):
            about_me.put(self.ctx, "Taste", "- a", expect="- other")
        self.assertEqual(files.read_text(self.path), TEXT)
        about_me.put(self.ctx, "Taste", "- a", expect=about_me.section(TEXT, "Taste"))

    def test_two_at_once(self):
        """Two writers of different sections: both are there, under the about-me lock."""
        files.write_text(self.path, "## A\n- a\n")
        threads = [threading.Thread(target=about_me.put, args=(self.ctx, f"S{n}", f"- {n}")) for n in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        text = files.read_text(self.path)
        for n in range(8):
            self.assertEqual(about_me.section(text, f"S{n}"), f"- {n}")


if __name__ == "__main__":
    unittest.main()
