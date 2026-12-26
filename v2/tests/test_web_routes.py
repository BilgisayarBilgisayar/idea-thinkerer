"""The app's addresses and the files that may go out (S2 brief, step 62): what the acceptance tests don't cover."""
import support  # noqa: F401

import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from thinkerer.context import Context
from thinkerer.flows import approval
from thinkerer.store import files, ideas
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


class HalfApproved(Data):
    """An approval that stops where a crash could stop it: at each write and removal, one after the other."""

    def stops_at(self, nth: int) -> bool:
        """Approve the proposal, but the `nth` write or removal fails, and all after it; False when it didn't get that far."""
        count = 0

        def counted(real):
            def one(*args, **kwargs):
                nonlocal count
                count += 1
                if count >= nth:
                    raise OSError("the disk is gone")
                return real(*args, **kwargs)
            return one

        with mock.patch.object(files, "write_bytes", counted(files.write_bytes)), \
                mock.patch.object(files, "unlink", counted(files.unlink)):
            try:
                approval.approve(self.ctx, "clock")
            except (OSError, files.Locked, ideas.IdeaError):
                pass
        return count >= nth

    def test_one_page_at_every_point(self):
        """U025, S054: while an approval is half done, the idea has its page and the app none, until all is copied into
        the app; from then on it is the other way round, also with the original still there."""
        put(self.root / "ideas" / "inbox.json", json.dumps({LINE: {"proposal": "clock.md", "at": 1}}))
        self.at_every_point()

    def test_one_page_at_every_point_without_a_link(self):
        """U025, S054: so it is when the inbox doesn't say yet which proposal the line became: the app's mark names it."""
        self.at_every_point()

    def at_every_point(self):
        put(self.root / "ideas" / "proposals" / "clock.md", f"# Clock\nStatus: PROPOSED\nInbox line: {LINE}\n")
        put(self.root / "ideas" / "attachments" / "clock" / "a.txt")
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        folder = self.root / "projects" / "clock"
        seen = set()
        for nth in range(1, 200):
            got_there = self.stops_at(nth)
            found = files.read_json(folder / "app.json", {})
            mark = found.get("approving")
            state = "none" if not found else "done" if mark is None else "copied" if mark["copied"] else "copying"
            seen.add(state)
            if state != "none":
                self.assertEqual(found["name"], "clock")
            ready = state in ("copied", "done")
            for name in (ideas.idea_key(LINE), "clock"):
                with self.subTest(nth=nth, state=state, name=name):
                    self.assertEqual(self.moved(name), "/app/clock" if ready else None)
                    if not ready:
                        self.assertTrue(routes.there(self.ctx, routes.Address("idea", {"key": name})))
            with self.subTest(nth=nth, state=state):
                self.assertEqual(routes.there(self.ctx, routes.Address("app", {"name": "clock"})), ready)
                self.assertEqual(routes.old(self.ctx, "/project/clock", {}), "/app/clock" if ready else None)
                self.assertEqual(routes.old(self.ctx, "/work/clock", {}), "/app/clock?tab=work" if ready else "/idea/clock")
                self.assertEqual(routes.file_of(self.ctx, "/idea/clock/file/attachments/a.txt") is None, ready)
                self.assertEqual(routes.file_of(self.ctx, "/app/clock/file/attachments/a.txt") is not None, ready)
            if not got_there:
                break
            for path in sorted(self.root.rglob("*"), reverse=True):         # as it was, for the next point
                if path.is_file() and path not in before:
                    path.unlink()
                elif path.is_dir() and not any(path.iterdir()):
                    path.rmdir()
            for path, data in before.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
        self.assertEqual(seen, {"none", "copying", "copied", "done"})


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

    def test_a_manual_that_is_a_link(self):
        """S049, W021: a manual reached through a link isn't served, whichever part of its path the link is."""
        put(self.root / "ideas" / "about-me.md", "private")
        put(self.root / "elsewhere" / "MANUAL.html", "not an app's")
        put(self.root / "projects.toml", "[projects.Films]\npath = 'C:/made-up'\n")          # an app by this alone
        put(self.root / "projects" / "Piano" / "MANUAL.html", "its own")
        self.assertIsNotNone(routes.manual_of(self.ctx, "/manual/Piano"))
        tried = 0
        if os.name == "nt":                             # a junction needs no rights; a link to a file does
            link = self.root / "projects" / "Films"
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(self.root / "elsewhere")],
                           check=True, capture_output=True)
            self.addCleanup(lambda: os.path.isjunction(link) and os.rmdir(link))
            self.assertIn("Films", routes._app_names(self.ctx))
            self.assertIsNone(routes.manual_of(self.ctx, "/manual/Films"))
            tried += 1
        manual = self.root / "projects" / "Piano" / "MANUAL.html"
        manual.unlink()
        try:
            manual.symlink_to(self.root / "ideas" / "about-me.md")
        except OSError:
            pass                                        # this PC lets no link to a file be made
        else:
            self.assertIsNone(routes.manual_of(self.ctx, "/manual/Piano"))
            tried += 1
        if not tried:
            self.skipTest("this PC lets neither a symlink nor a junction be made: nothing to check")


if __name__ == "__main__":
    unittest.main()
