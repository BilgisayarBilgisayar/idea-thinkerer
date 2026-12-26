"""migrate\\v1.py (step 83): reading v1's folder, each rule on a small folder of its own, and the made-up folder of
v1_data.py read with v1's own shape rules."""
import support  # noqa: F401

import hashlib
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import v1_data
from thinkerer.migrate import v1


def link(target: Path, at: Path) -> bool:
    """A link to a folder at `at`: a symlink, or on Windows a junction; False when this PC allows neither."""
    try:
        os.symlink(target, at, target_is_directory=True)
    except OSError:
        return os.name == "nt" and not subprocess.run(["cmd", "/c", "mklink", "/J", str(at), str(target)],
                                                      capture_output=True).returncode
    return True


def put(root: Path, rel: str, text: str | bytes) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))


def js(root: Path, rel: str, value: object) -> None:
    put(root, rel, json.dumps(value))


def paths(reader: v1.V1) -> list[str]:
    return sorted(p.path for p in reader.problems)


class Small(unittest.TestCase):
    """A v1 folder with nothing but `ideas\\`."""

    def setUp(self) -> None:
        hold = support.temp_root()
        self.base = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.root = self.base / "v1"
        (self.root / "ideas").mkdir(parents=True)

    def put(self, rel: str, text: str | bytes) -> None:
        put(self.root, rel, text)

    def js(self, rel: str, value: object) -> None:
        js(self.root, rel, value)

    def read(self) -> v1.V1:
        return v1.V1(self.root)


class NotV1(Small):
    def refused(self, root: Path) -> str:
        with self.assertRaises(v1.NotV1) as caught:
            v1.V1(root)
        return str(caught.exception)

    def test_what_isnt_v1s_folder(self):
        """A file, a folder without ideas\\, and v2's data are refused, each with why."""
        self.put("a.txt", "x")
        self.assertIn("isn't a folder", self.refused(self.root / "a.txt"))
        (self.base / "other" / "state").mkdir(parents=True)
        self.assertIn("no ideas folder", self.refused(self.base / "other"))
        self.js("projects/one/app.json", {})
        self.assertIn("app.json", self.refused(self.root))

    def test_a_linked_ideas_folder_is_refused(self):
        other = self.base / "other"
        other.mkdir()
        (self.base / "real").mkdir()
        if not link(self.base / "real", other / "ideas"):
            self.skipTest("no links here")
        self.assertIn("link", self.refused(other))

    def test_a_linked_project_folder_isnt_looked_into(self):
        """An app.json behind a link doesn't make this v2's data; the link is said."""
        put(self.base, "outside/app.json", "{}")
        (self.root / "projects").mkdir()
        if not link(self.base / "outside", self.root / "projects" / "one"):
            self.skipTest("no links here")
        reader = self.read()
        self.assertEqual((reader.projects(), paths(reader)), ([], ["projects/one"]))

    def test_the_root_may_be_a_link(self):
        self.put("projects.toml", f"[projects.me]\npath = '{self.root}'\n")
        self.put("ideas/inbox.md", "## Your ideas\n- one\n")
        if not link(self.root, self.base / "to-v1"):
            self.skipTest("no links here")
        reader = v1.V1(self.base / "to-v1")
        self.assertEqual(([i.line for i in reader.ideas()], reader.projects()[0].itself, reader.problems),
                         (["one"], True, []))


class Files(Small):
    def test_bytes_and_text_stay_as_they_are(self):
        self.put("lab/a/MAP.md", b"\xef\xbb\xbf# Map\r\n")
        reader = self.read()
        self.assertEqual(reader.data("lab/a/MAP.md"), b"\xef\xbb\xbf# Map\r\n")
        self.assertEqual(reader.text("lab\\a\\MAP.md" if os.name == "nt" else "lab/a/MAP.md"), "\ufeff# Map\r\n")

    def test_json(self):
        """A BOM is fine; NaN, Infinity, a number too large, an empty file and another kind are a Problem."""
        self.put("state/a.json", b'\xef\xbb\xbf{"n": 1.5}')
        reader = self.read()
        self.assertEqual(reader.json("state/a.json", {}), {"n": 1.5})
        self.assertEqual(reader.json("state/none.json", [7]), [7])
        self.assertEqual(reader.problems, [])
        bad = {"nan": "[NaN]", "inf": "[Infinity]", "minus": "[-Infinity]", "huge": "[1e999]", "empty": "",
               "kind": '{"secret": 1}', "half": '["secret"', "deep": "[" * 100_000}
        for name, text in bad.items():
            self.put(f"state/{name}.json", text)
            self.assertEqual(reader.json(f"state/{name}.json", []), [], name)
        self.assertEqual(paths(reader), sorted(f"state/{name}.json" for name in bad))
        self.assertNotIn("secret", str(reader.problems))

    def test_what_is_there_and_cant_be_read_is_said_once(self):
        """A folder where a file should be, a file that isn't UTF-8, a file the PC won't open."""
        (self.root / "state" / "runs.json").mkdir(parents=True)
        self.put("ideas/inbox.md", b"secret \xff")
        reader = self.read()
        for _ in range(2):
            self.assertIsNone(reader.data("state/runs.json"))
            self.assertIsNone(reader.text("ideas/inbox.md"))
        self.assertEqual(paths(reader), ["ideas/inbox.md", "state/runs.json"])
        self.assertNotIn("secret", str(reader.problems))

    def test_a_refusal_for_an_instant_is_waited_out(self):
        """v1 may be replacing the file just now."""
        self.put("state/a.json", "{}")
        real, asked = Path.read_bytes, []

        def busy(path: Path) -> bytes:
            asked.append(path)
            if len(asked) < 3:
                raise PermissionError("busy")
            return real(path)

        reader = self.read()
        with mock.patch.object(Path, "read_bytes", busy):
            self.assertEqual(reader.data("state/a.json"), b"{}")
        self.assertEqual(reader.problems, [])

    def test_a_file_where_a_folder_should_be(self):
        """What is under it isn't simply "not there": the file in the way is named."""
        self.put("lab", "x")
        self.put("state", "x")
        reader = self.read()
        self.assertEqual(reader.names("lab", folders=True), [])
        self.assertEqual(reader.items(), [])
        self.assertIsNone(reader.data("state/runs.json"))
        self.assertIsNone(reader.text("state/deeper/runs.json"))
        self.assertEqual(paths(reader), ["lab", "state"])

    def test_names(self):
        """Files or folders, sorted; nothing for a folder that isn't there."""
        for rel in ("x/b.txt", "x/a.txt", "x/d/f", "x/c/f"):
            self.put(rel, "")
        reader = self.read()
        self.assertEqual(reader.names("x", folders=False), ["a.txt", "b.txt"])
        self.assertEqual(reader.names("x", folders=True), ["c", "d"])
        self.assertEqual((reader.names("nothing", folders=True), reader.problems), ([], []))

    def test_a_folder_that_cant_be_listed(self):
        (self.root / "x").mkdir()
        reader = self.read()
        with mock.patch.object(os, "scandir", side_effect=PermissionError("no")):
            self.assertEqual(reader.names("x", folders=True), [])
        self.assertEqual(paths(reader), ["x"])

    def test_refused_paths(self):
        """Nothing outside the folder is read, and each refusal is said."""
        put(self.base, "out.txt", "secret")
        reader = self.read()
        asked = ["../out.txt", str(self.base / "out.txt"), "/out.txt", "state/con", "a:b"]
        for rel in asked:
            self.assertEqual((reader.data(rel), reader.text(rel), reader.json(rel, {}),
                              reader.names(rel, folders=False)), (None, None, {}, []), rel)
        self.assertEqual(len(reader.problems), len(asked))

    def test_a_link_in_a_listed_folder(self):
        put(self.base, "outside/secret.txt", "secret")
        (self.root / "lab" / "a").mkdir(parents=True)
        if not link(self.base / "outside", self.root / "lab" / "a" / "there"):
            self.skipTest("no links here")
        reader = self.read()
        self.assertEqual(reader.names("lab/a", folders=True), [])
        self.assertIsNone(reader.text("lab/a/there/secret.txt"))
        self.assertEqual(paths(reader), ["lab/a/there"])


class Ideas(Small):
    def test_sections(self):
        """A BOM before the first heading, any capitals, the user's lines first."""
        self.put("ideas/inbox.md", "\ufeff## GEMINI'S SUGGESTIONS\r\n- g\r\n## your IDEAS\r\n  - mine \r\n-none\r\n")
        self.assertEqual([(i.line, i.gemini) for i in self.read().ideas()], [("mine", False), ("g", True)])

    def test_an_odd_link_is_said(self):
        """An entry that isn't an object is no link, and is named: v1 took the line for written up."""
        self.put("ideas/inbox.md", "## Your ideas\n- one\n")
        self.js("state/inbox.json", {"one": "secret"})
        reader = self.read()
        self.assertIsNone(reader.ideas()[0].link)
        reader.ideas()
        self.assertEqual(paths(reader), ["state/inbox.json"])
        self.assertNotIn("secret", str(reader.problems))


class Proposals(Small):
    def test_where_it_lives(self):
        """The first project of projects.toml the section names, as a whole word; only the section counts."""
        text = "# T\n\n## What it is\nthird\n\n## Where it lives\nIn Second and first.\n\n## Risks\nthird\n"
        self.assertEqual(v1.where_it_lives(text, ["first", "second", "third"]), "first")
        self.assertEqual(v1.where_it_lives(text, iter(["third", "second"])), "second")
        self.assertIsNone(v1.where_it_lives(text, ["third", "fir", "a.ond"]))
        self.assertIsNone(v1.where_it_lives("# T\nfirst\n", ["first"]))

    def test_with_crlf_and_in_toml_order(self):
        self.put("projects.toml", "[projects.zebra]\n[projects.ant]\n")
        self.put("ideas/proposals/b.md", b"\xef\xbb\xbf# B\r\nStatus: approved now\r\nPriority: 3\r\n\r\n"
                                         b"## Where it lives\r\nant or zebra\r\n")
        self.put("ideas/proposals/a.MD", "no title\n")
        self.put("ideas/proposals/c.txt", "# C\n")
        (self.root / "ideas" / "proposals" / "d.md").mkdir()
        reader = self.read()
        a, b = reader.proposals()
        self.assertEqual((b.head.title, b.head.status, b.head.priority, b.where), ("B", "APPROVED", 3, "zebra"))
        self.assertEqual((a.head.title, a.head.status, a.where, a.head.stem), ("a.MD", "?", None, "a"))
        self.assertTrue(b.text.startswith("\ufeff# B\r\n"))


class Projects(Small):
    def strict(self, toml: str) -> dict[str, bool]:
        self.put("projects.toml", toml)
        return {p.name: p.strict for p in self.read().projects()}

    def test_what_is_strict(self):
        """Only "normal" or nothing isn't strict; an odd value is said, and never quoted."""
        self.assertEqual(self.strict('[projects.a]\nprivacy = "Normal"\n[projects.b]\n[projects.c]\nprivacy = "STRICT"\n'),
                         {"a": False, "b": False, "c": True})
        self.assertEqual(self.read().problems, [])
        self.assertEqual(self.strict('[projects.a]\nprivacy = "secretive"\n[projects.b]\nprivacy = ""\n'),
                         {"a": True, "b": True})
        reader = self.read()
        reader.projects()
        self.assertEqual(paths(reader), ["projects.toml"])
        self.assertNotIn("secretive", str(reader.problems))

    def test_a_space_around_normal_is_strict(self):
        """Group check S6: as the new app reads it."""
        for said in (" normal ", " Normal", "normal\\n"):
            self.assertEqual(self.strict(f'[projects.a]\nprivacy = "{said}"\n'), {"a": True}, said)
            reader = self.read()
            reader.projects()
            self.assertEqual(paths(reader), ["projects.toml"], said)

    def test_work_that_is_strict_makes_its_project_strict(self):
        """Group check S6: a piece of work's own rules.json, by the project it names or the folder it lives in; a new app's
        makes nothing else strict."""
        folder = (self.base / "yours" / "sea").as_posix()
        self.put("projects.toml", f"[projects.Sea]\npath = '{folder}'\n[projects.other]\npath = 'C:/elsewhere'\n")
        (self.root / "projects" / "old").mkdir(parents=True)

        def found():
            reader = self.read()
            return {p.name: p.strict for p in reader.projects()}, paths(reader)

        none = {"Sea": False, "other": False, "old": False}
        strict = {"rules": {"privacy": "Strict"}, "history": []}
        self.js("lab/a/item.json", {"project": "sea", "kind": "repo"})
        self.assertEqual(found(), (none, []))
        self.js("lab/a/rules.json", {"rules": {"privacy": "Normal", "never_read": ["*.csv"], "internet": 5}})
        self.assertEqual(found(), (none, []))
        self.js("lab/a/rules.json", strict)
        self.assertEqual(found(), ({**none, "Sea": True}, []))
        for odd in ({"rules": []}, {"rules": {"privacy": "secretive"}}, {"rules": {"privacy": " normal "}},
                    {"rules": {"privacy": 1}}, {"rules": {"never_read": "x"}}, {"rules": {"never_read": [1]}}):
            self.js("lab/a/rules.json", odd)
            self.assertEqual(found(), ({**none, "Sea": True}, ["lab/a/rules.json"]), odd)
        for raw in ("{", "[]", b"\xff"):
            self.put("lab/a/rules.json", raw)
            self.assertEqual(found(), ({**none, "Sea": True}, ["lab/a/rules.json"]), raw)
        self.js("lab/a/item.json", {"project": "OLD", "kind": "repo"})
        self.js("lab/a/rules.json", strict)
        self.assertEqual(found()[0], {**none, "old": True})
        self.js("lab/a/item.json", {"project": None, "home": folder.upper() + "/", "kind": "app"})
        self.assertEqual(found(), ({**none, "Sea": True}, []))
        self.js("lab/a/item.json", {"project": None, "kind": "app"})
        self.assertEqual(found(), (none, []))
        for item in ({}, {"project": 5}, {"home": ["x"]}, {"id": "req1", "kind": "repo"}, {"slug": "a"},
                     {"project": " ", "home": "", "kind": "repo"}, {"project": 5, "kind": "app"}):       # fix check NF5
            self.js("lab/a/item.json", item)
            self.assertEqual(found(), (dict.fromkeys(none, True), ["lab/a/rules.json"]), item)
        self.put("lab/a/item.json", "{")
        self.assertEqual(found(), (dict.fromkeys(none, True), ["lab/a/item.json", "lab/a/rules.json"]))
        self.js("lab/a/rules.json", {"rules": {}})
        self.assertEqual(found(), (none, []))
        self.js("projects/old/rules.json", strict)
        self.assertEqual(found()[0], {**none, "old": True})

    def test_a_folder_of_work_that_is_a_link(self):
        """Group check S6: what it says can't be known, so every project counts as strict."""
        self.put("projects.toml", "[projects.a]\n")
        (self.base / "outside").mkdir()
        (self.root / "lab").mkdir(exist_ok=True)
        if not link(self.base / "outside", self.root / "lab" / "there"):
            self.skipTest("no links here")
        reader = self.read()
        self.assertEqual([p.strict for p in reader.projects()], [True])
        self.assertEqual(paths(reader), ["lab/there"])

    def test_a_folder_of_projects_that_cant_be_looked_into(self):
        """Fix check NF3: its rules.json may say strict, so the project counts as strict; every one when it is projects\\."""
        self.put("projects.toml", "[projects.Sea]\nprivacy = \"normal\"\n[projects.other]\n")
        self.js("projects/other/rules.json", {"rules": {"privacy": "normal"}})
        outside = self.base / "outside"
        put(outside, "sea/rules.json", '{"rules": {"privacy": "strict"}}')

        def found() -> tuple[dict[str, bool], list[str]]:
            reader = self.read()
            return {p.name: p.strict for p in reader.projects()}, paths(reader)

        if not link(outside / "sea", self.root / "projects" / "sea"):
            self.skipTest("no links here")
        self.assertEqual(found(), ({"Sea": True, "other": False}, ["projects/sea"]))
        os.rmdir(self.root / "projects" / "sea")
        self.assertEqual(found(), ({"Sea": False, "other": False}, []))
        real = os.scandir

        def closed(path: str | Path = ".") -> object:
            if Path(path).name == "projects":
                raise PermissionError("no")
            return real(path)

        with mock.patch.object(v1.os, "scandir", closed):
            self.assertEqual(found(), ({"Sea": True, "other": True}, ["projects"]))
        os.rename(self.root / "projects", self.base / "moved")
        self.assertTrue(link(self.base / "moved", self.root / "projects"))
        self.assertEqual(found(), ({"Sea": True, "other": True}, ["projects"]))

    def test_names_that_differ_only_in_capitals(self):
        """On Windows they share one folder of projects\\, so one strict makes both strict."""
        self.assertEqual(self.strict('[projects.sea]\nprivacy = "strict"\n[projects.Sea]\n[projects.other]\n'),
                         {"sea": True, "Sea": True, "other": False})
        reader = self.read()
        reader.projects()
        self.assertEqual(paths(reader), ["projects.toml"])

    def test_a_projects_toml_that_cant_be_read(self):
        """Each way of it: every project is strict, with one Problem."""
        (self.root / "projects" / "old").mkdir(parents=True)
        for toml in (b"\xff", b"[", b"projects = []\n", b"a = " + b"[" * 100_000):
            self.put("projects.toml", toml)
            reader = self.read()
            self.assertEqual([(p.name, p.strict) for p in reader.projects()], [("old", True)], toml[:20])
            reader.projects(), reader.proposals()
            self.assertEqual(paths(reader), ["projects.toml"])
        (self.root / "projects.toml").unlink()
        (self.root / "projects.toml").mkdir()
        reader = self.read()
        self.assertEqual([p.strict for p in reader.projects()], [True])

    def test_itself(self):
        """By its name, or by its folder however it is written."""
        written = str(self.root).upper().replace("\\", "/") + "/"
        self.put("projects.toml", f"[projects.me]\npath = '{written}'\n[projects.sub]\npath = '{self.root / 'ideas'}'\n"
                                  "[projects.empty]\npath = ''\n")
        (self.root / "projects" / "_Claude").mkdir(parents=True)
        self.assertEqual([(p.name, p.itself) for p in self.read().projects()],
                         [("me", True), ("sub", False), ("empty", False), ("_Claude", True)])


class Items(Small):
    def test_what_an_item_belongs_to(self):
        self.js("lab/a/item.json", {"project": 5, "home": "", "requests": "true", "kind": "app"})
        self.js("lab/b/item.json", {"project": "  ", "home": ["x"], "requests": 1})
        self.put("lab/b/PROGRESS.md", "\ufeffState: done\r\n")
        self.put("lab/a/PROGRESS.md", "State: BLOCKED\n")
        a, b = self.read().items()
        self.assertEqual((a.project, a.home, a.requests, a.finished, a.item["project"]), (None, None, False, False, 5))
        self.assertEqual((b.project, b.home, b.requests, b.finished), (None, None, False, True))

    def test_a_folder_without_an_item(self):
        """None, empty, {} or broken: one Problem each, and the folder isn't an item."""
        (self.root / "lab" / "none").mkdir(parents=True)
        self.put("lab/empty/item.json", "")
        self.js("lab/braces/item.json", {})
        self.put("lab/broken/item.json", "{secret")
        reader = self.read()
        self.assertEqual(reader.items() + reader.items(), [])
        self.assertEqual(paths(reader), [f"lab/{n}/item.json" for n in ("braces", "broken", "empty", "none")])
        self.assertNotIn("secret", str(reader.problems))

    def test_a_progress_that_cant_be_read(self):
        self.js("lab/a/item.json", {"slug": "a"})
        self.put("lab/a/PROGRESS.md", b"\xff")
        reader = self.read()
        self.assertEqual((reader.items()[0].progress, paths(reader)), (None, ["lab/a/PROGRESS.md"]))

    def test_runs(self):
        self.js("state/runs.json", [{"id": "a"}, None, "b"])
        reader = self.read()
        self.assertEqual(reader.runs(), [{"id": "a"}])
        reader.runs()
        self.assertEqual([(p.path, "2" in p.why) for p in reader.problems], [("state/runs.json", True)])


class OldShapes(Small):
    def found(self) -> list[tuple[str, str, int]]:
        return [(s.kind, s.path, s.count) for s in self.read().old_shapes()]

    def test_none(self):
        self.js("lab/a/item.json", {"slug": "a"})
        self.js("lab/a/.guide/state.json", {"approved": True})
        self.put("lab/a/.guide/agreed.md", "x")
        self.put("lab/a/CHANGE.md", "x")
        self.js("state/runs.json", [{"title": "A: detail the plan", "cost_key": "outline"}, {"title": "A: write the plan"},
                                    {"title": None}])
        self.put("ideas/inbox.md", "## Gemini's suggestions\n- g\n## Your ideas\n- mine\n")
        self.js("state/inbox.json", {"g": {"proposal": "g.md"}})
        self.put("ideas/looks/loose.txt", "x")
        self.assertEqual(self.found(), [])

    def test_each_kind_alone(self):
        cases = [
            ("lab/a/.guide/state.json", '{"change": null}', "guide_change", "lab/a/.guide/state.json"),
            ("lab/a/.guide/state.json", '{"attached": []}', "guide_attached", "lab/a/.guide/state.json"),
            ("lab/a/.guide/change-1.md", "x", "guide_discussion", "lab/a/.guide/change-1.md"),
            ("lab/a/GUIDE-CHANGE.md", "x", "guide_discussion", "lab/a/GUIDE-CHANGE.md"),
            ("lab/a/item.json", '{"base_session": null}', "base_session", "lab/a/item.json"),
            ("ideas/looks/a/pick.json", "{}", "ideas_looks", "ideas/looks/a"),
            ("state/runs.json", '[{"title": "A: answer your guide change"}]', "cost_title", "state/runs.json"),
            ("state/council.json", "{}", "council", "state/council.json"),
            ("ideas/inbox.md", "## Gemini's suggestions\n- g\n", "gemini_suggestions", "ideas/inbox.md"),
        ]
        for rel, text, kind, path in cases:
            with self.subTest(kind=kind, rel=rel), support.temp_root() as root:
                (root / "ideas").mkdir()
                put(root, rel, text)
                self.assertEqual([(s.kind, s.path, s.count) for s in v1.V1(root).old_shapes()], [(kind, path, 1)])

    def test_counts_and_order(self):
        titles = ["detail the plan", "change the plan to match the guide", "write the plan"]
        self.js("state/runs.json", [{"title": f"A: {t}"} for t in titles])
        self.put("ideas/inbox.md", "## Gemini's suggestions\n- g\n- h\n- i\n")
        self.js("state/inbox.json", {"i": {}})
        self.put("lab/b/.guide/change-2.md", "x")
        self.put("lab/a/.guide/change-9.md", "x")
        self.assertEqual(self.found(), [("cost_title", "state/runs.json", 2), ("gemini_suggestions", "ideas/inbox.md", 2),
                                        ("guide_discussion", "lab/a/.guide/change-9.md", 1),
                                        ("guide_discussion", "lab/b/.guide/change-2.md", 1)])


# Run in a process of its own: v1's modules have names (config, rules) that must not stay in this one.
V1_SHAPES = r"""
import json, sys, tomllib
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import attachments, copies, lab, maps, projectwork, rules, tasks, taste
root = Path(sys.argv[2])
read = lambda rel: (root / rel).read_text(encoding="utf-8")
projects = tomllib.loads(read("projects.toml"))["projects"]
inbox = tasks.parse_inbox(read("ideas/inbox.md"))
proposals = {p.name: [p.status, p.title, p.inbox_line, lab.where_it_lives(read("ideas/proposals/" + p.name), projects)]
             for p in tasks.load_proposals(root / "ideas" / "proposals")}
items = {}
for d in sorted((root / "lab").iterdir()):
    item = lab.load_item(d)
    if item.get("requests"):
        continue
    progress = tasks.parse_progress(read(f"lab/{d.name}/PROGRESS.md"))
    record = lab.guide_record(d)
    items[d.name] = {
        "proposal": item["proposal"], "state": progress.state, "steps": len(progress.steps),
        "map": maps.problems(read(f"lab/{d.name}/MAP.md")), "guide": lab.guide_state(d),
        "hashes": [record["agreed"] == lab.guide_hash(read(f"lab/{d.name}/GUIDE.md")), record["map"] == lab.map_hash(d)],
        "plan": "## Brief groups" in read(f"lab/{d.name}/PLAN.md"),
        "copy": read(f"lab/{d.name}/PROPOSAL.md") == read("ideas/proposals/" + item["proposal"])}
notes = {}
for d in [*(root / "ideas" / "attachments").iterdir(), *(root / "lab").glob("*/attachments")]:
    entries = attachments.load(d)
    notes[d.relative_to(root).as_posix()] = [
        attachments.notes_text(entries) == (d / "NOTES.md").read_text(encoding="utf-8"),
        all(e["bytes"] == (d / e["name"]).stat().st_size for e in entries), len(entries)]
where = root / "projects" / "note-keeper"
strict = projects["lab-notes"]
print(json.dumps({
    "inbox": inbox, "proposals": proposals, "items": items, "notes": notes,
    "maps": [maps.problems(p.read_text(encoding="utf-8")) for p in (root / "projects").glob("*/MAP.md")],
    "requests": len(projectwork.load(where)), "results": len(projectwork.load_results(where)),
    "units": projectwork.added_units(where), "taste": len(taste.pending(root / "ideas" / "taste.json")),
    "design": lab.design_record(root / "lab" / "a-new-look-for-film-shelf")["picks"],
    "data": [rules.is_data(f, copies.data_patterns(strict)) for f in ("readings/garden.csv", "main.py")]}))
"""


class TheFixture(unittest.TestCase):
    """The made-up folder, built once."""

    @classmethod
    def setUpClass(cls) -> None:
        hold = support.temp_root()
        cls.base = hold.__enter__()
        cls.addClassCleanup(hold.__exit__, None, None, None)
        cls.root = v1_data.build(cls.base)

    def test_v1_reads_each_file_with_its_own_rules(self):
        runner = support.REPO / "runner"
        done = subprocess.run([sys.executable, "-I", "-B", "-c", V1_SHAPES, str(runner), str(self.root)],
                              capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr[-3000:])
        said = json.loads(done.stdout)
        reader = v1.V1(self.root)
        self.assertEqual([tuple(x) for x in said["inbox"]],
                         [("Gemini's suggestion" if i.gemini else "your idea", i.line) for i in reader.ideas()])
        self.assertEqual(said["proposals"], {p.head.name: [p.head.status, p.head.title, p.head.inbox_line, p.where]
                                             for p in reader.proposals()})
        self.assertEqual(sorted(said["items"]), [i.slug for i in reader.items() if not i.requests])
        for slug, item in said["items"].items():
            self.assertEqual((item["map"], item["guide"], item["hashes"], item["plan"], item["copy"]),
                             ([], "ok", [True, True], True, True), slug)
            self.assertGreater(item["steps"], 1, slug)
        self.assertEqual(len(said["notes"]), 3)
        for folder, checks in said["notes"].items():
            self.assertEqual(checks, [True, True, 1], folder)
        self.assertEqual(said["maps"], [[], []])
        self.assertEqual((said["requests"], said["results"], said["units"], said["taste"], said["design"], said["data"]),
                         (1, 1, ["places/"], 1, [2], [True, False]))

    def test_what_else_is_there(self):
        for rel in ("ideas/about-me.md", "ideas/learned.md", "PAUSE", "logs/2026-11-02.log"):
            self.assertTrue((self.root / rel).is_file(), rel)
        reader = v1.V1(self.root)
        for name in ("proposals", "attempts", "settings", "keep_going", "hold", "meta", "inbox", "council"):
            reader.json(f"state/{name}.json", {})
        reader.json("state/decisions.json", [])
        self.assertEqual(reader.problems, [])
        self.assertEqual([(s.kind, s.count) for s in reader.old_shapes() if s.count > 1], [("cost_title", 3)])

    def test_no_app_name_of_the_spec(self):
        """The names SPEC 9.2 gives are the user's own apps (read from there, so none is written here)."""
        spec = (support.CODE / "SPEC.md").read_text(encoding="utf-8")
        part = spec[spec.index("Today's data gives:"):spec.index("An approved item with no project")]
        names = [n.split("-…")[0].lower() for n in re.findall(r"`([^`]+)`", part) if "<" not in n]
        self.assertGreater(len(names), 4)
        for path in self.base.rglob("*"):
            if path.is_file() and ".git" not in path.parts:
                text = (path.name + path.read_bytes().decode("utf-8", "replace")).lower()
                self.assertFalse(any(n in text for n in names), path.relative_to(self.base))

    def test_git(self):
        """Real repositories, clean, with the made-up author and fixed dates."""
        repos = [self.base / "folders" / n for n in ("film-shelf", "note-keeper", "lab-notes")]
        repos += [self.root / "copies" / r.name for r in repos] + [self.root / "ideas", self.root / "projects"]
        for repo in repos:
            said = v1_data.git(repo, "log", "--format=%an <%ae> %aI %cI").splitlines()
            date = v1_data.DATE.replace("+00:00", "Z")
            self.assertEqual([line.replace("+00:00", "Z") for line in said],
                             [f"Test <test@example.com> {date} {date}"], repo)
            self.assertEqual(v1_data.git(repo, "status", "--porcelain"), "", repo)

    def test_the_users_git_settings_dont_matter(self):
        """A build inside a git hook, or on a PC that signs every commit, gives the same commits."""
        with support.temp_root() as other:
            put(other, "gitconfig", "[commit]\n\tgpgsign = true\n[gpg]\n\tprogram = no-such-program\n"
                                    "[core]\n\tautocrlf = true\n\texcludesFile = " + (other / "all").as_posix() + "\n")
            put(other, "all", "*\n")
            (other / "elsewhere").mkdir()
            with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(other / "gitconfig"),
                                              "GIT_DIR": str(other / "elsewhere")}):
                v1_data.build(other / "built")
            self.assertEqual(list((other / "elsewhere").iterdir()), [])
            for name in ("film-shelf", "lab-notes"):
                self.assertEqual(v1_data.git(other / "built" / "folders" / name, "rev-parse", "HEAD"),
                                 v1_data.git(self.base / "folders" / name, "rev-parse", "HEAD"), name)

    def test_without_git(self):
        with support.temp_root() as other, mock.patch.object(subprocess, "Popen", side_effect=AssertionError("git")):
            root = v1_data.build(other, with_git=False)
            self.assertFalse((root / "copies").exists())
            self.assertEqual(list(other.rglob(".git")), [])
            files = {p.relative_to(other).as_posix() for p in other.rglob("*") if p.is_file()}
        mine = {p.relative_to(self.base).as_posix() for p in self.base.rglob("*") if p.is_file()}
        self.assertEqual(files, {f for f in mine if "/.git/" not in f and not f.startswith("v1/copies/")})

    def test_attachments_of_an_idea_go_by_its_key(self):
        keys = {i.key for i in v1.V1(self.root).ideas() if i.link is None and not i.gemini}
        named = {p.name for p in (self.root / "ideas" / "attachments").iterdir() if p.name.startswith("idea-")}
        self.assertEqual(named, keys)
        self.assertEqual(named, {"idea-" + hashlib.sha256(v1_data.UNPROPOSED.encode()).hexdigest()[:10]})


if __name__ == "__main__":
    unittest.main()
