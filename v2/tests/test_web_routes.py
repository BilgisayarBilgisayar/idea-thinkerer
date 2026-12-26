"""The app's addresses and the files that may go out (S2 brief, step 62): what the acceptance tests don't cover."""
import support  # noqa: F401

import json
import unittest
from pathlib import Path

from thinkerer.context import Context
from thinkerer.store import ideas
from thinkerer.web import routes

LINE = "A chess clock"


def put(path: Path, text: str = "x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def app(root: Path, name: str, **more) -> None:
    put(root / "projects" / name / "app.json", json.dumps({"name": name, "kind": "built_here", **more}))


class Data(unittest.TestCase):
    def setUp(self):
        manager = support.temp_root()
        self.root = manager.__enter__()
        self.addCleanup(manager.__exit__, None, None, None)
        put(self.root / "ideas" / "inbox.md", f"## Your ideas\n- {LINE}\n")
        app(self.root, "Piano")

    @property
    def ctx(self) -> Context:
        return Context.load(str(self.root), env={})

    def moved(self, key: str) -> str | None:
        return routes.moved(self.ctx, routes.Address("idea", {"key": key}))


class Segments(unittest.TestCase):
    def test_one_plain_name_or_nothing(self):
        """S043, S049: a segment is decoded strictly as UTF-8 and is never a way elsewhere."""
        for raw, want in (("a%20b", "a b"), ("%C3%A9", "é"), ("a.b", "a.b"), ("...", "..."), ("a+b", "a+b")):
            self.assertEqual(routes.segment(raw), want)
        for raw in ("", ".", "..", "%2E", "a%2Fb", "a%5Cb", "a%1F", "a%C2%85", "%", "%4", "%g0", "%C3", "\ud800"):
            with self.subTest(raw=raw):
                self.assertIsNone(routes.segment(raw))

    def test_the_first_value_of_each_key(self):
        """S054: the query keeps the first value of a key, reads "+" as a space and keeps empty values."""
        self.assertEqual(routes.query_of("a=1+2&a=3&b&c=&d=%26"), {"a": "1 2", "b": "", "c": "", "d": "&"})


class Moved(Data):
    def test_by_the_apps_from_and_by_where_the_proposal_is(self):
        """U025: an idea is an app's when the app's `from` holds its stem, or its proposal lies in the app's folder."""
        app(self.root, "Films", **{"from": ["film-list"]})
        put(self.root / "projects" / "Piano" / "proposals" / "tuner.md", "# Tuner\nStatus: APPROVED\n")
        self.assertEqual((self.moved("film-list"), self.moved("tuner"), self.moved("other")), ("/app/Films", "/app/Piano", None))

    def test_by_the_key_of_a_line_whose_proposal_moved(self):
        """U025: a line's own page follows its proposal into the app's folder."""
        put(self.root / "ideas" / "inbox.json", json.dumps({LINE: {"proposal": "clock.md", "at": 1}}))
        self.assertIsNone(self.moved(ideas.idea_key(LINE)))
        put(self.root / "projects" / "Piano" / "proposals" / "clock.md", "# Clock\nStatus: APPROVED\n")
        self.assertEqual(self.moved(ideas.idea_key(LINE)), "/app/Piano")

    def test_a_proposal_about_an_app_that_is_not_approved(self):
        """U025, S054: a proposal about an app lies in the app's folder and its line names the app from the start; its own page
        stays until it is approved, or it couldn't be decided there."""
        key, file = ideas.idea_key(LINE), self.root / "projects" / "Piano" / "proposals" / "clock.md"
        put(self.root / "ideas" / "inbox.json", json.dumps({LINE: {"proposal": "clock.md", "at": 1, "app": "Piano"}}))
        put(self.root / "ideas" / "attachments" / "clock" / "a.txt")
        for status, to in (("PROPOSED", None), ("REVISE", None), ("REJECTED", None), ("APPROVED", "/app/Piano")):
            put(file, f"# Clock\nStatus: {status}\n")
            for name in (key, "clock"):
                with self.subTest(status=status, name=name):
                    self.assertEqual(self.moved(name), to)
                    if to is None:
                        self.assertTrue(routes.there(self.ctx, routes.Address("idea", {"key": name})))
            self.assertEqual(routes.old(self.ctx, "/work/clock", {}), to or "/idea/clock")
            self.assertEqual(routes.file_of(self.ctx, "/idea/clock/file/attachments/a.txt") is None, to is not None)

    def test_a_link_to_an_app_that_is_not_there(self):
        """U025: a link naming an app that doesn't exist, or a broken inbox.json, moves nothing."""
        for text in (json.dumps({LINE: {"proposal": "clock.md", "app": "Nobody"}}), json.dumps({LINE: "x"}), "{"):
            put(self.root / "ideas" / "inbox.json", text)
            self.assertIsNone(self.moved(ideas.idea_key(LINE)))


class OldAddresses(Data):
    def test_a_piece_of_works_tabs(self):
        """S054: an old page of a piece of work leads to its app's Work tab, but for the map and About tabs."""
        put(self.root / "projects" / "Piano" / "work" / "w 1" / "item.json", "{}")
        for tab, want in ((None, "work"), ("conversation", "work"), ("progress", "work"), ("requests", "about"),
                          ("audits", "about"), ("rules", "about"), ("map", "map")):
            with self.subTest(tab=tab):
                query = {} if tab is None else {"tab": tab, "err": "stale"}
                self.assertEqual(routes.old(self.ctx, "/work/w%201", query), f"/app/Piano?tab={want}")
        self.assertIsNone(routes.old(self.ctx, "/nope/w%201", {}))
        self.assertIsNone(routes.old(self.ctx, "//work/w%201", {}))


class MayGoOut(Data):
    def test_a_name_windows_would_change(self):
        """S049: a name ending in a dot or space is another name for a file, and is refused."""
        put(self.root / "projects" / "Piano" / "attachments" / "a.txt")
        self.assertIsNotNone(routes.file_of(self.ctx, "/app/Piano/file/attachments/a.txt"))
        for name in ("a.txt.", "a.txt%20"):
            self.assertIsNone(routes.file_of(self.ctx, f"/app/Piano/file/attachments/{name}"))

    def test_an_ideas_files_by_its_stem(self):
        """S049, S050: a proposal's page has the files of its stem's folder, and of its drawings only PNGs."""
        put(self.root / "ideas" / "proposals" / "clock.md", "# Clock\n")
        put(self.root / "ideas" / "attachments" / "clock" / "a.txt")
        put(self.root / "ideas" / "wishes" / "clock" / "a.PNG")
        put(self.root / "ideas" / "wishes" / "clock" / "a.jpg")
        self.assertIsNotNone(routes.file_of(self.ctx, "/idea/clock/file/attachments/a.txt"))
        self.assertIsNotNone(routes.file_of(self.ctx, "/idea/clock/file/wishes/a.PNG"))
        self.assertIsNone(routes.file_of(self.ctx, "/idea/clock/file/wishes/a.jpg"))

    def test_an_app_named_thinkerer(self):
        """W021, S049: /manual/thinkerer is the idea thinkerer's, unless an app has exactly that name."""
        app(self.root, "_claude", kind="itself")
        put(self.root / "projects" / "_claude" / "MANUAL.html", "self")
        found = routes.manual_of(self.ctx, "/manual/thinkerer")
        self.assertEqual(found.parent.name if found else None, "_claude")
        app(self.root, "thinkerer")
        self.assertIsNone(routes.manual_of(self.ctx, "/manual/thinkerer"))
        put(self.root / "projects" / "thinkerer" / "MANUAL.html", "its own")
        found = routes.manual_of(self.ctx, "/manual/thinkerer")
        self.assertEqual(found.parent.name if found else None, "thinkerer")


if __name__ == "__main__":
    unittest.main()
