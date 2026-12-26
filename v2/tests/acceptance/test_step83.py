"""Acceptance tests of step 83 (S1 brief, recipe 1.4): reading v1's data, and a made-up v1 folder with every case.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import hashlib
import json
import os
import subprocess
import tomllib
import unittest
from unittest import mock

if not (support.CODE / "steps" / "83-report.md").exists():
    raise unittest.SkipTest("step 83 isn't built yet (no v2\\steps\\83-report.md)")

import v1_data  # noqa: E402
from thinkerer.migrate import v1  # noqa: E402

REAL = ("watch-companion", "piano", "gramirli", "giramirli", "fea-teaching", "stremi")      # names of the user's own


def tree(root) -> dict[str, tuple[int, str]]:
    """Every file under root: its time and the hash of its bytes."""
    return {p.relative_to(root).as_posix(): (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
            for p in sorted(root.rglob("*")) if p.is_file()}


class Bed(unittest.TestCase):
    """A small v1 folder written here, so the reader isn't tested with its own builder's data only."""

    def setUp(self):
        hold = support.temp_root()
        self.base = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.root = self.base / "v1"
        self.put("ideas/inbox.md", "\ufeff# Ideas\r\n- loose\r\n\r\n## Your ideas\r\n- a boat log\r\n-  \r\n- twice\r\n\r\n"
                                   "## Gemini's suggestions\r\n- tides\r\n- used\r\n\r\n## Notes\r\n- not an idea\r\n")
        self.js("state/inbox.json", {"a boat log": {"proposal": "boat-log.md", "at": 5}, "used": {"proposal": "u.md", "at": 6},
                                     "twice": "odd"})
        self.put("ideas/proposals/boat-log.md", "# Boat log\n\nStatus: APPROVED\nOrigin: Your ideas\nInbox line: \"a boat log\"\n\n"
                                                "## What it is\nNot in my-harbour2, nor in harbour.\n\n## Where it lives\nThe project "
                                                "`My-Harbour`.\n\n## Risks\nnone\n")
        self.put("ideas/proposals/tides.md", "# Tides\n\nStatus: PROPOSED\n\n## Where it lives\nA new app, near my-harbour2.\n")
        self.put("ideas/proposals/notes.txt", "not a proposal")
        self.put("projects.toml", "[projects.my-harbour]\npath = 'C:\\nowhere\\my-harbour'\n\n[projects.secret-sea]\n"
                                  "path = 'C:\\nowhere\\sea'\nprivacy = \"Strict\"\nextra_deny = [\"Read(*.key)\"]\n\n"
                                  f"[projects._claude]\npath = '{self.root}'\n")
        self.put("projects/old-app/MAP.md", "# Map\n")
        self.put("projects/.git/HEAD", "x")
        self.js("lab/boat-log/item.json", {"slug": "boat-log", "project": "my-harbour", "kind": "repo", "base_session": {"id": "x"}})
        self.put("lab/boat-log/PROGRESS.md", "State: DONE\n\n## Steps\n- [x] 01 All of it (about 5% of a window)\n")
        self.js("lab/tides/item.json", {"slug": "tides", "project": None, "kind": "app", "home": "C:\\nowhere\\tides", "new": 1})
        self.js("lab/my-harbour-requests/item.json", {"slug": "my-harbour-requests", "requests": True, "project": "my-harbour"})
        self.js("state/runs.json", [{"id": "1", "title": "Tides: detail the plan"}, {"id": "2", "title": "Tides: write the plan"},
                                    {"id": "3", "title": "Tides: detail the plan", "cost_key": "outline"}])

    def put(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))

    def js(self, rel, value):
        self.put(rel, json.dumps(value))


class Reading(Bed):
    def test_ideas(self):
        """The user's lines, then Gemini's, in the file's order, each with its key and its link as it stands."""
        found = v1.V1(self.root).ideas()
        self.assertEqual([(i.line, i.gemini) for i in found],
                         [("a boat log", False), ("twice", False), ("tides", True), ("used", True)])
        self.assertEqual(found[0].link, {"proposal": "boat-log.md", "at": 5})
        self.assertEqual([i.link for i in found[1:3]], [None, None])
        self.assertEqual(found[0].key, "idea-" + hashlib.sha256(b"a boat log").hexdigest()[:10])

    def test_proposals(self):
        """Each proposal with its head, its text as it stands, and the project its "Where it lives" names (P034's rule)."""
        found = {p.head.stem: p for p in v1.V1(self.root).proposals()}
        self.assertEqual(sorted(found), ["boat-log", "tides"])
        self.assertEqual((found["boat-log"].path, found["boat-log"].where), ("ideas/proposals/boat-log.md", "my-harbour"))
        self.assertEqual((found["boat-log"].head.status, found["boat-log"].head.inbox_line), ("APPROVED", "a boat log"))
        self.assertIsNone(found["tides"].where)                       # another word, and only near it
        self.assertTrue(found["boat-log"].text.startswith("# Boat log\n"))

    def test_projects(self):
        """Every project of projects.toml, and every folder of projects\\ that isn't in it."""
        found = {p.name: p for p in v1.V1(self.root).projects()}
        self.assertEqual(list(found), ["my-harbour", "secret-sea", "_claude", "old-app"])
        self.assertEqual([p.strict for p in found.values()], [False, True, False, False])
        self.assertEqual([p.itself for p in found.values()], [False, False, True, False])
        self.assertEqual([p.registered for p in found.values()], [True, True, True, False])
        self.assertEqual((found["my-harbour"].folder, found["old-app"].folder), ("C:\\nowhere\\my-harbour", ""))
        self.assertEqual(found["secret-sea"].table["extra_deny"], ["Read(*.key)"])

    def test_items(self):
        """Every piece of work, with all its fields, what it belongs to, and whether it is finished."""
        found = {i.slug: i for i in v1.V1(self.root).items()}
        self.assertEqual(list(found), ["boat-log", "my-harbour-requests", "tides"])
        boat, asked, tides = found.values()
        self.assertEqual((boat.path, boat.project, boat.home, boat.finished, boat.requests),
                         ("lab/boat-log", "my-harbour", None, True, False))
        self.assertEqual((boat.progress.steps[0].text[:9], asked.progress, asked.requests), ("All of it", None, True))
        self.assertEqual((tides.project, tides.home, tides.finished, tides.item["new"]), (None, "C:\\nowhere\\tides", False, 1))

    def test_old_shapes(self):
        """Each older shape is named once with where it is, and how many there are."""
        found = [(s.kind, s.path, s.count) for s in v1.V1(self.root).old_shapes()]
        self.assertEqual(found, [("base_session", "lab/boat-log/item.json", 1), ("cost_title", "state/runs.json", 1),
                                 ("gemini_suggestions", "ideas/inbox.md", 1)])


class Damage(Bed):
    def test_what_isnt_there(self):
        """A missing file is normal: nothing found, no problem. A folder that isn't v1's data is refused."""
        for rel in ("state/inbox.json", "state/runs.json", "projects.toml", "ideas/inbox.md", "lab/boat-log/PROGRESS.md"):
            (self.root / rel).unlink()
        r = v1.V1(self.root)
        self.assertEqual((r.ideas(), r.runs(), [p.name for p in r.projects()]), ([], [], ["old-app"]))
        self.assertIsNone(r.items()[0].progress)
        self.assertEqual((r.text("ideas/nothing.md"), r.data("nothing/at/all.bin"), r.problems), (None, None, []))
        for wrong in (self.root / "nothing", self.root / "projects.txt", self.root / "state"):
            with self.assertRaises(v1.NotV1):
                v1.V1(wrong)
        self.js("projects/old-app/app.json", {"name": "old-app"})
        with self.assertRaises(v1.NotV1):
            v1.V1(self.root)

    def test_broken_files_are_said(self):
        """A file that is there and can't be read is a problem with its path, never what it says, and the rest is read."""
        self.put("state/inbox.json", "{secret")
        self.js("state/runs.json", [{"id": "1"}, "secret", 3])
        self.put("lab/tides/item.json", "[1]")
        self.put("lab/empty/x.txt", "")
        self.put("ideas/proposals/tides.md", b"# Tides \xff secret\n")
        r = v1.V1(self.root)
        self.assertEqual([i.line for i in r.ideas()], ["a boat log", "twice", "tides", "used"])
        self.assertEqual(len(r.runs()), 1)
        self.assertEqual([i.slug for i in r.items()], ["boat-log", "my-harbour-requests"])
        self.assertEqual([p.head.stem for p in r.proposals()], ["boat-log"])
        r.ideas(), r.items()                                          # asked twice, said once
        paths = [p.path for p in r.problems]
        self.assertEqual(sorted(paths), ["ideas/proposals/tides.md", "lab/empty/item.json", "lab/tides/item.json",
                                         "state/inbox.json", "state/runs.json"])
        self.assertNotIn("secret", str(r.problems))

    def test_projects_that_cant_be_read_are_strict(self):
        """When projects.toml is broken, or a project's privacy is odd, it counts as strict, and that is a problem said."""
        self.put("projects.toml", "[projects.my-harbour\n")
        r = v1.V1(self.root)
        self.assertEqual([(p.name, p.strict) for p in r.projects()], [("old-app", True)])
        self.assertEqual([p.path for p in r.problems], ["projects.toml"])
        self.put("projects.toml", "projects = 3\n")
        r = v1.V1(self.root)
        self.assertEqual([(p.name, p.strict) for p in r.projects()], [("old-app", True)])
        self.assertEqual([p.path for p in r.problems], ["projects.toml"])
        self.put("projects.toml", "\ufeff[projects]\nodd = 3\n[projects.a]\nprivacy = 1\n[projects.b]\nprivacy = \" STRICT \"\n"
                                  "[projects.c]\nprivacy = \"normal\"\n[projects.d]\npath = 4\n[projects.Old-App]\nprivacy = \"strict\"\n")
        r = v1.V1(self.root)
        self.assertEqual({p.name: p.strict for p in r.projects()},
                         {"odd": True, "a": True, "b": True, "c": False, "d": False, "Old-App": True})
        self.assertEqual({p.path for p in r.problems}, {"projects.toml"})
        self.put("state/keep_going.json", '{"x": NaN}')
        r = v1.V1(self.root)
        self.assertEqual(r.json("state/keep_going.json", {}), {})
        self.assertIn("state/keep_going.json", [p.path for p in r.problems])

    def test_links_arent_followed(self):
        """A link inside the folder is a problem said; what it leads to isn't read."""
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "item.json").write_text('{"slug": "elsewhere"}', encoding="utf-8")
        link = self.root / "lab" / "elsewhere"
        try:
            os.symlink(outside, link, target_is_directory=True)
        except OSError:
            if os.name != "nt" or subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)],
                                                 capture_output=True).returncode:
                self.skipTest("no links here")
        r = v1.V1(self.root)
        self.assertNotIn("elsewhere", [i.slug for i in r.items()])
        self.assertEqual([p.path for p in r.problems], ["lab/elsewhere"])
        self.assertIsNone(r.text("lab/elsewhere/item.json"))
        self.assertEqual([p.path for p in r.problems], ["lab/elsewhere"])          # the link's own path, once
        self.assertIsNone(r.text("../outside/item.json"))
        self.assertEqual([p.path for p in r.problems], ["lab/elsewhere", "../outside/item.json"])

    def test_nothing_is_written(self):
        """Reading changes no byte and no time of the folder, and starts no program."""
        before = tree(self.root)
        with mock.patch.object(subprocess, "Popen", side_effect=AssertionError("a program was started")):
            r = v1.V1(self.root)
            r.ideas(), r.proposals(), r.projects(), r.items(), r.runs(), r.old_shapes()
        self.assertEqual(tree(self.root), before)


class TheFixture(unittest.TestCase):
    """The made-up folder has each case of SPEC 9.4, looked at in its files, not through the reader."""

    @classmethod
    def setUpClass(cls):
        hold = support.temp_root()
        cls.base = hold.__enter__()
        cls.addClassCleanup(hold.__exit__, None, None, None)
        cls.root = v1_data.build(cls.base)
        cls.toml = tomllib.loads((cls.root / "projects.toml").read_text(encoding="utf-8"))["projects"]

    def js(self, rel):
        return json.loads((self.root / rel).read_text(encoding="utf-8"))

    def raw(self, rel):
        return (self.root / rel).read_bytes()

    def test_case_1_a_finished_app_and_more_work_on_it(self):
        first, second = self.js("lab/film-shelf-for-my-evenings/item.json"), self.js("lab/a-new-look-for-film-shelf/item.json")
        self.assertEqual((first["kind"], first["project"], first["home"]), ("app", None, self.toml["film-shelf"]["path"]))
        self.assertIn(b"State: DONE", self.raw("lab/film-shelf-for-my-evenings/PROGRESS.md"))
        self.assertEqual((second["kind"], second["project"]), ("repo", "film-shelf"))
        self.assertIn("pick", self.js("lab/a-new-look-for-film-shelf/.guide/design.json"))

    def test_case_2_work_on_a_registered_project_and_its_audit_setup(self):
        self.assertEqual(self.js("lab/sort-notes-by-place/item.json")["project"], "note-keeper")
        self.assertIn(b"- [ ]", self.raw("lab/sort-notes-by-place/PROGRESS.md"))
        setup = self.raw("ideas/proposals/audit-setup-note-keeper.md")
        self.assertIn(b"Kind: audit setup", setup)
        self.assertIn(b"Project: note-keeper", setup)
        for name in ("requests.json", "results.json", "units.json", "MAP.md"):
            self.assertTrue((self.root / "projects" / "note-keeper" / name).is_file(), name)

    def test_case_3_an_approved_app_not_registered(self):
        self.assertNotIn("rain-watcher", self.toml)
        item = self.js("lab/rain-watcher/item.json")
        self.assertEqual((item["kind"], item["project"], item.get("home")), ("app", None, None))
        self.assertIn(b"Status: APPROVED", self.raw("ideas/proposals/rain-watcher.md"))

    def test_case_4_a_waiting_proposal_with_attachments(self):
        self.assertIn(b"Status: PROPOSED", self.raw("ideas/proposals/quiet-timer.md"))
        folders = [p for p in (self.root / "ideas" / "attachments").iterdir()]
        self.assertIn("quiet-timer", [p.name for p in folders])
        self.assertTrue(any(p.name.startswith("idea-") for p in folders))           # and an idea that has no proposal yet
        for folder in folders:
            names = {e["name"] for e in json.loads((folder / "index.json").read_text(encoding="utf-8"))}
            self.assertGreaterEqual(len(names), 1, folder.name)
            self.assertEqual(names, {p.name for p in folder.iterdir()} - {"index.json", "NOTES.md"})

    def test_case_5_a_strict_project(self):
        section = self.toml["lab-notes"]
        self.assertEqual((section["privacy"], len(section["extra_deny"])), ("strict", 1))
        folder = self.base / "folders" / "lab-notes"
        self.assertEqual(str(folder), section["path"])
        rules = json.loads((folder / ".claude_audits" / "config.json").read_text(encoding="utf-8"))["never_read"]
        self.assertEqual(rules, ["readings/"])
        self.assertTrue(any((folder / "readings").iterdir()))
        copy = self.root / "copies" / "lab-notes"
        self.assertTrue((copy / "main.py").is_file())
        self.assertFalse((copy / "readings").exists())
        self.assertIn("!readings/", (copy / ".git" / "info" / "sparse-checkout").read_text(encoding="utf-8"))

    def test_case_6_itself(self):
        self.assertEqual(self.toml["_claude"]["path"], str(self.root))

    def test_case_7_the_requests_folder(self):
        item = self.js("lab/note-keeper-requests/item.json")
        self.assertEqual((item["requests"], item["project"]), (True, "note-keeper"))

    def test_case_8_older_shapes(self):
        state = self.js("lab/sort-notes-by-place/.guide/state.json")
        self.assertTrue({"change", "attached"} <= set(state))
        self.assertTrue(list((self.root / "lab" / "sort-notes-by-place" / ".guide").glob("change-*.md")))
        self.assertTrue((self.root / "lab" / "sort-notes-by-place" / "GUIDE-CHANGE.md").is_file())
        self.assertTrue((self.root / "ideas" / "looks" / "a-new-look-for-film-shelf" / "pick.json").is_file())
        self.assertFalse((self.root / "projects" / "film-shelf" / "looks").exists())
        titles = [r["title"] for r in self.js("state/runs.json")]
        for old in ("detail the plan", "answer your guide change", "change the plan to match the guide", "write the plan"):
            self.assertTrue(any(t.endswith(old) for t in titles), old)
        self.assertTrue((self.root / "state" / "council.json").is_file())
        self.assertIn("base_session", self.js("lab/rain-watcher/item.json"))
        links = self.js("state/inbox.json")
        gemini = self.raw("ideas/inbox.md").decode("utf-8").replace("\r\n", "\n").split("## Gemini's suggestions\n")[1].split("\n")
        self.assertTrue([x for x in gemini if x.startswith("- ") and x[2:] not in links])
        self.assertTrue([x for x in gemini if x.startswith("- ") and x[2:] in links])
        for name in ("MAP.md", "GUIDE.md"):
            raw = self.raw(f"lab/sort-notes-by-place/{name}")
            self.assertEqual((raw.count(b"\r\n") > 1, raw.count(b"\n")), (True, raw.count(b"\r\n")))

    def test_the_reader_reads_it_whole(self):
        """The reader finds every case in it, without a problem."""
        r = v1.V1(self.root)
        self.assertEqual({s.kind for s in r.old_shapes()},
                         {"guide_change", "guide_attached", "guide_discussion", "ideas_looks", "cost_title", "council",
                          "base_session", "gemini_suggestions"})
        self.assertEqual({(p.name, p.strict, p.itself) for p in r.projects()},
                         {("film-shelf", False, False), ("note-keeper", False, False), ("lab-notes", True, False),
                          ("_claude", False, True)})
        self.assertEqual(sorted(i.slug for i in r.items() if i.finished), ["film-shelf-for-my-evenings"])
        self.assertEqual({i.slug: i.project for i in r.items()}["note-keeper-requests"], "note-keeper")
        self.assertEqual({p.head.stem: p.where for p in r.proposals()}["sort-notes-by-place"], "note-keeper")
        self.assertEqual(r.problems, [])
        for name in ("proposals", "decisions", "attempts", "settings", "keep_going", "hold", "meta"):
            self.assertIsNotNone(r.data(f"state/{name}.json"), name)

    def test_it_is_made_up_and_the_same_every_time(self):
        """No name of the user's is in it, and two builds give the same bytes."""
        with support.temp_root() as other:
            again = v1_data.build(other, with_git=False)
            first, second = ({k: h for k, (_, h) in tree(root).items() if ".git/" not in k and not k.startswith("copies/")
                              and k != "projects.toml" and not k.endswith("/item.json")}      # those hold the folder's path
                             for root in (self.root, again))
            self.assertEqual(first, second)
            self.assertGreater(len(first), 50)
        for path in self.base.rglob("*"):
            if path.is_file() and ".git" not in path.parts:
                text = (path.relative_to(self.base).as_posix() + path.read_text(encoding="utf-8", errors="replace")).lower()
                self.assertEqual([n for n in REAL if n in text], [], path)


if __name__ == "__main__":
    unittest.main()
