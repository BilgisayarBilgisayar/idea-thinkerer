"""Timelines: store\\timeline.py and files.append_line's use (G2 brief, step 10)."""
import support  # noqa: F401

import json
import threading
import time
import unittest
from pathlib import Path

from thinkerer.context import Context
from thinkerer.store import files, timeline


def make_ctx(base: Path, clock=None) -> Context:
    data = base / "data"
    data.mkdir(exist_ok=True)
    return Context(data=data, code=base / "code" / "v2", config={}, settings={}, projects={},
                   clock=clock or support.fixed_clock())


class Base(unittest.TestCase):
    def setUp(self) -> None:
        cm = support.temp_root()
        self.base = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.ctx = make_ctx(self.base)

    def file(self, app: str = "a") -> Path:
        return timeline.path(self.ctx, app=app)

    def add(self, text: str, **more) -> int:
        return timeline.append(self.ctx, {"who": "you", "kind": "message", "text": text, **more}, app="a")


class OrderTests(Base):
    def test_entries_come_back_in_file_order_never_by_time(self):
        """E17, V007: an entry appended later with an earlier clock still comes after."""
        first = timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "one"}, app="a", at=2000.0)
        second = timeline.append(self.ctx, {"who": "claude", "kind": "reply", "text": "two"}, app="a", at=1000.0)
        self.assertEqual((first, second), (1, 2))
        got = timeline.read(self.ctx, app="a")
        self.assertEqual([e["text"] for e in got], ["one", "two"])
        self.assertEqual([e["at"] for e in got], [2000.0, 1000.0])

    def test_seq_rises_by_one_and_the_clock_gives_at(self):
        """E17: seq starts at 1 and rises by one; `at` is the context's clock."""
        self.assertEqual([self.add("a"), self.add("b"), self.add("c")], [1, 2, 3])
        self.assertEqual({e["at"] for e in timeline.read(self.ctx, app="a")}, {support.NOW})

    def test_the_callers_dict_is_not_changed(self):
        """E17: append copies the entry."""
        entry = {"who": "you", "kind": "note", "text": "x"}
        timeline.append(self.ctx, entry, app="a")
        self.assertEqual(entry, {"who": "you", "kind": "note", "text": "x"})

    def test_an_idea_has_its_own_file(self):
        """E17: ideas\\timelines\\<key>.jsonl."""
        timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "x"}, idea="idea-0123456789")
        self.assertTrue((self.ctx.ideas / "timelines" / "idea-0123456789.jsonl").is_file())
        self.assertEqual(timeline.read(self.ctx, app="a"), [])

    def test_exactly_one_owner(self):
        """E17: neither or both of app and idea is refused."""
        with self.assertRaises(ValueError):
            timeline.path(self.ctx)
        with self.assertRaises(ValueError):
            timeline.path(self.ctx, app="a", idea="b")
        with self.assertRaises(ValueError):
            timeline.path(self.ctx, app="..")

    def test_a_torn_last_line_is_skipped_and_the_next_append_starts_on_a_new_line(self):
        """E17: a crash mid-line leaves a torn line; it is skipped, and the next entry is whole."""
        self.add("one")
        with open(self.file(), "ab") as f:
            f.write(b'{"seq":2,"at":1,"who":"yo')
        self.assertEqual([e["seq"] for e in timeline.read(self.ctx, app="a")], [1])
        self.assertEqual(self.add("three"), 2)         # the torn line never became an entry
        self.assertEqual([e["text"] for e in timeline.read(self.ctx, app="a")], ["one", "three"])
        raw = self.file().read_bytes().split(b"\n")
        self.assertEqual(raw[1], b'{"seq":2,"at":1,"who":"yo')

    def test_lines_without_a_positive_int_seq_are_skipped(self):
        """E17: not an object, no seq, seq 0, a bool or a text seq."""
        files.append_line(self.file(), "[1,2]")
        files.append_line(self.file(), '{"who":"you"}')
        files.append_line(self.file(), '{"seq":0,"who":"you","kind":"note"}')
        files.append_line(self.file(), '{"seq":true,"who":"you","kind":"note"}')
        files.append_line(self.file(), '{"seq":"3","who":"you","kind":"note"}')
        self.assertEqual(timeline.read(self.ctx, app="a"), [])
        self.assertEqual(self.add("x"), 1)

    def test_two_threads_leave_one_hundred_valid_lines_with_distinct_seqs(self):
        """E17: concurrent appends (the real clock: lock files carry real times)."""
        ctx = make_ctx(self.base, clock=time.time)
        errors: list[BaseException] = []

        def work(who: str) -> None:
            try:
                for n in range(50):
                    timeline.append(ctx, {"who": who, "kind": "note", "text": str(n)}, app="a")
            except BaseException as err:        # noqa: BLE001 - reported below
                errors.append(err)

        threads = [threading.Thread(target=work, args=(who,)) for who in ("you", "claude")]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        got = timeline.read(ctx, app="a")
        self.assertEqual(len(got), 100)
        self.assertEqual(sorted(e["seq"] for e in got), list(range(1, 101)))
        self.assertEqual(len(timeline.path(ctx, app="a").read_bytes().splitlines()), 100)

    def test_the_lines_are_compact_utf8(self):
        """E17: separators without blanks, and no \\u escapes."""
        self.add("çay ☕")
        raw = self.file().read_text(encoding="utf-8")
        self.assertIn("çay ☕", raw)
        self.assertNotIn(", ", raw)
        self.assertTrue(raw.endswith("\n"))


class ConversationTests(Base):
    def test_a_wish_and_its_reply_are_two_entries_with_their_exact_times(self):
        """V008, V009: each message and reply is its own entry; the reply carries in_reply_to."""
        wish = timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "wish"}, app="a", at=100.5)
        reply = timeline.append(self.ctx, {"who": "claude", "kind": "reply", "in_reply_to": wish,
                                           "outcome": "confirm"}, app="a", at=160.25)
        got = timeline.read(self.ctx, app="a")
        self.assertEqual([(e["seq"], e["at"]) for e in got], [(wish, 100.5), (reply, 160.25)])
        self.assertEqual(got[1]["in_reply_to"], wish)

    def test_removing_the_wish_removes_its_reply_and_keeps_a_later_line_byte_for_byte(self):
        """V008, V009: with_replies, transitively; a later unrelated entry is untouched."""
        wish = self.add("wish")
        reply = timeline.append(self.ctx, {"who": "claude", "kind": "reply", "in_reply_to": wish}, app="a")
        answer = timeline.append(self.ctx, {"who": "you", "kind": "answer", "in_reply_to": reply}, app="a")
        self.add("later  unrelated \u00e7")
        before = self.file().read_bytes().split(b"\n")
        self.assertEqual(timeline.remove(self.ctx, {wish}, app="a"), [wish, reply, answer])
        self.assertEqual(self.file().read_bytes(), before[3] + b"\n")
        self.assertEqual([e["seq"] for e in timeline.read(self.ctx, app="a")], [4])

    def test_without_replies_only_the_named_entries_go(self):
        """V009: with_replies=False leaves the reply."""
        wish = self.add("wish")
        reply = timeline.append(self.ctx, {"who": "claude", "kind": "reply", "in_reply_to": wish}, app="a")
        self.assertEqual(timeline.remove(self.ctx, {wish}, app="a", with_replies=False), [wish])
        self.assertEqual([e["seq"] for e in timeline.read(self.ctx, app="a")], [reply])

    def test_a_removed_seq_is_never_reused(self):
        """E17: removing the last entry leaves a tombstone, so the next seq is still new."""
        self.add("one")
        two = self.add("two")
        self.assertEqual(timeline.remove(self.ctx, {two}, app="a"), [two])
        self.assertEqual(self.add("three"), 3)
        self.assertEqual([e["seq"] for e in timeline.read(self.ctx, app="a")], [1, 3])

    def test_removing_every_entry_still_remembers_the_highest_seq(self):
        """E17: an emptied timeline keeps its count."""
        self.add("one")
        self.add("two")
        self.assertEqual(timeline.remove(self.ctx, {1, 2}, app="a"), [1, 2])
        self.assertEqual(timeline.read(self.ctx, app="a"), [])
        self.assertEqual(json.loads(self.file().read_text(encoding="utf-8").strip()),
                         {"seq": 2, "removed": True})
        self.assertEqual(self.add("three"), 3)

    def test_removing_something_that_is_not_there_changes_nothing(self):
        """E17: an unknown seq returns [] and leaves the file's bytes."""
        self.add("one")
        before = self.file().read_bytes()
        self.assertEqual(timeline.remove(self.ctx, {9}, app="a"), [])
        self.assertEqual(self.file().read_bytes(), before)
        self.assertEqual(timeline.remove(self.ctx, {1}, app="nobody"), [])


class RefusalTests(Base):
    def refused(self, entry: dict) -> None:
        with self.assertRaises(ValueError):
            timeline.append(self.ctx, entry, app="a")
        self.assertFalse(self.file().exists())

    def test_an_unknown_who_or_kind_is_refused(self):
        """E17: who and kind must be known."""
        self.refused({"who": "me", "kind": "note"})
        self.refused({"who": "you", "kind": "gossip"})
        self.refused({"kind": "note"})
        self.refused({"who": "you"})

    def test_a_preset_seq_or_at_is_refused(self):
        """E17: the timeline sets them."""
        self.refused({"who": "you", "kind": "note", "seq": 5})
        self.refused({"who": "you", "kind": "note", "at": 5})

    def test_ref_and_files_must_be_safe_relative_paths(self):
        """E17: a page turns them into links, so a path that leaves the folder is refused."""
        self.refused({"who": "you", "kind": "note", "ref": "..\\x"})
        self.refused({"who": "you", "kind": "note", "ref": "../x"})
        self.refused({"who": "you", "kind": "note", "ref": "C:\\x"})
        self.refused({"who": "you", "kind": "note", "ref": 5})
        self.refused({"who": "you", "kind": "note", "files": "x.png"})
        self.refused({"who": "you", "kind": "note", "files": ["ok.png", "..\\x"]})
        self.refused({"who": "you", "kind": "note", "files": [3]})
        self.assertEqual(self.add("ok", ref="PLAN.md", files=["attachments/x.png"]), 1)

    def test_an_entry_that_is_not_json_is_refused(self):
        """E17: a set, nan."""
        self.refused({"who": "you", "kind": "note", "x": {1, 2}})
        self.refused({"who": "you", "kind": "note", "x": float("nan")})


class G2Fixes(Base):
    """The G2 group check's findings on store\\timeline.py (v2\\steps\\G2-check.md)."""

    def test_m4_an_app_or_idea_that_is_not_one_plain_name_is_refused(self):
        """M4, E17: path and read take one plain name; nothing resolves under a nested folder."""
        for bad in ("strict_app/work/evil", "a\\b", "..", ".", "", ".hidden", "trailing.", "a b", "x/../y"):
            with self.subTest(bad):
                with self.assertRaises(files.UnsafePath):
                    timeline.path(self.ctx, app=bad)
                with self.assertRaises(files.UnsafePath):
                    timeline.read(self.ctx, app=bad)
                with self.assertRaises(files.UnsafePath):
                    timeline.path(self.ctx, idea=bad)
        timeline.path(self.ctx, app="strict_app")
        timeline.path(self.ctx, idea="idea-1234567890")
        timeline.path(self.ctx, app="_claude")

    def test_m6_an_owner_too_long_for_its_lock_key_is_refused_by_path(self):
        """M6, E17 (fix check): an owner whose lock key `ctx.lock` would refuse is refused by `path` first."""
        from thinkerer.context import LOCK_KEY
        self.assertTrue(LOCK_KEY.fullmatch("a" * timeline.KEY_MAX))
        self.assertIsNone(LOCK_KEY.fullmatch("a" * (timeline.KEY_MAX + 1)))
        timeline.path(self.ctx, idea="a" * 146)
        timeline.path(self.ctx, app="a" * 147)
        for owner in ({"idea": "a" * 147}, {"idea": "a" * 160}, {"app": "a" * 148}):
            with self.subTest(owner):
                with self.assertRaises(files.UnsafePath):
                    timeline.path(self.ctx, **owner)

    def test_s12_what_is_kept_is_kept_byte_for_byte(self):
        """S12, E17: removing an entry leaves a torn line with non-UTF-8 bytes exactly as it was."""
        self.add("one")
        self.add("two")
        file = self.file()
        raw = file.read_bytes()
        file.write_bytes(raw + b'{"seq": 3, "text": "torn \xff\xfe')          # a line torn by a crash
        timeline.remove(self.ctx, {1}, app="a")
        self.assertIn(b'torn \xff\xfe', file.read_bytes())
        self.assertNotIn(b"\xef\xbf\xbd", file.read_bytes())               # no U+FFFD put in its place


if __name__ == "__main__":
    unittest.main()
