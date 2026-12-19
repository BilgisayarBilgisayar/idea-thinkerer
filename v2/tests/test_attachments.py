"""Attachments: store\\attachments.py (G2 brief, step 07). v1's test_attachments cases rebuilt on
`folder(ctx, ...)`; every fixture is built here in a temporary folder."""
import support  # noqa: F401

import json
import os
import subprocess
import threading
import time
import unittest
from pathlib import Path

from thinkerer.context import Context
from thinkerer.store import apps, attachments, files
from thinkerer.store.attachments import AttachError

PNG = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR\r\n--not-a-boundary\r\n\xff\xfe"


def make_ctx(base: Path, code: Path | None = None, toml: str = "") -> Context:
    data = base / "data"
    data.mkdir(exist_ok=True)
    (data / "projects.toml").write_text(toml, encoding="utf-8")
    ctx = Context(data=data, code=code or base / "code" / "v2", config={}, settings={}, projects={},
                  clock=support.fixed_clock())
    ctx.projects = apps.read_projects(ctx)
    return ctx


class Base(unittest.TestCase):
    def setUp(self) -> None:
        cm = support.temp_root()
        self.tmp = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.ctx = make_ctx(self.tmp)
        self.folder = attachments.folder(self.ctx, idea="idea-0123456789")

    def refused(self, code: str, src: Path | str, refused: list[tuple[str, Path]] | None = None,
                ctx: Context | None = None) -> None:
        with self.assertRaises(AttachError) as e:
            attachments.copy_source(ctx or self.ctx, self.folder, Path(src), "note", list(refused or []))
        self.assertEqual(str(e.exception), code, str(src))

    def make_source(self) -> Path:
        src = self.tmp / "my-app"
        names = {"app.py": "print(1)", "sub/b.py": "x = 2", "node_modules/pkg/index.js": "x",
                 ".git/config": "x", "build/out.js": "x", ".env": "KEY=1", "server.pem": "x",
                 "tool.exe": "MZ", "big.txt": "x" * 3000, "My Credentials.txt": "x"}
        for rel, text in names.items():
            (src / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / rel).write_text(text, encoding="utf-8")
        return src


class Where(Base):
    def test_folders(self) -> None:
        c = self.ctx
        self.assertEqual(attachments.folder(c, idea="plant-reminder"), c.ideas / "attachments" / "plant-reminder")
        self.assertEqual(attachments.folder(c, app="a"), c.projects_dir / "a" / "attachments")
        self.assertEqual(attachments.folder(c, app="a", work="w1"),
                         c.projects_dir / "a" / "work" / "w1" / "attachments")

    def test_exactly_one_owner_and_single_segments(self) -> None:
        c = self.ctx
        for kw in ({}, {"idea": "x", "app": "a"}, {"idea": "x", "work": "w"}):
            with self.assertRaises(ValueError):
                attachments.folder(c, **kw)                           # type: ignore[arg-type]  # on purpose
        for bad in ("..", "a/b", "a\\b", "con", "", "x:y"):
            with self.assertRaises(files.UnsafePath, msg=bad):
                attachments.folder(c, idea=bad)
            with self.assertRaises(files.UnsafePath, msg=bad):
                attachments.folder(c, app=bad)
            with self.assertRaises(files.UnsafePath, msg=bad):
                attachments.folder(c, app="a", work=bad)


class Names(Base):
    def test_names(self) -> None:
        """T001, T002, T003: names are made safe, clashes get (2), the idea key is a hash of its line."""
        sn = attachments.safe_name
        self.assertEqual(sn("..\\..\\evil.png", set()), "evil.png")
        self.assertEqual(sn("a/b/c d?.txt", set()), "c d_.txt")
        self.assertEqual(sn("shot.png", {"Shot.png"}), "shot (2).png")
        self.assertEqual(sn("shot.png", {"shot.png", "shot (2).png"}), "shot (3).png")
        self.assertEqual(sn("notes.md", set()), "notes (2).md")             # NOTES.md is ours
        self.assertEqual(sn("", set()), "file")
        self.assertEqual(sn(".env", set()), "env")
        self.assertEqual(attachments.idea_key(" An idea "), attachments.idea_key("An idea"))
        self.assertRegex(attachments.idea_key("x"), r"^idea-[0-9a-f]{10}$")

    def test_device_names_get_an_underscore(self) -> None:
        sn = attachments.safe_name
        self.assertEqual(sn("con.txt", set()), "con_.txt")
        self.assertEqual(sn("con.tar.gz", set()), "con_.tar.gz")
        self.assertEqual(sn("COM0", set()), "COM0_")
        self.assertEqual(sn("lpt0.log", set()), "lpt0_.log")
        self.assertEqual(sn("NUL .txt", set()), "NUL _.txt")
        self.assertEqual(sn("console.txt", set()), "console.txt")
        for name in ("con.txt", "aux", "com1.x.y", "a" * 200, "..", "x:y", "  "):
            files.safe(self.folder, sn(name, set()))                      # never raises

    def test_a_device_name_is_saved_with_an_underscore(self) -> None:
        names = attachments.add_files(self.ctx, self.folder, [("con.txt", b"x")], "c")
        self.assertEqual(names, ["con_.txt"])
        self.assertEqual((self.folder / "con_.txt").read_bytes(), b"x")


class Uploads(Base):
    def test_uploads_keep_their_bytes_and_the_comment(self) -> None:
        """T002, T004, T005: exact bytes, the trimmed comment with each file, NOTES.md for runs."""
        names = attachments.add_files(self.ctx, self.folder,
                                      [("shot.png", PNG), ("parser.py", b"def f(): pass\r\n")],
                                      "  the main screen, and my parser  ", "2026-12-07")
        self.assertEqual(names, ["shot.png", "parser.py"])
        self.assertEqual((self.folder / "shot.png").read_bytes(), PNG)
        entries = attachments.load(self.folder)
        self.assertEqual([(e["name"], e["note"], e["bytes"]) for e in entries],
                         [("shot.png", "the main screen, and my parser", len(PNG)),
                          ("parser.py", "the main screen, and my parser", 15)])
        notes = (self.folder / "NOTES.md").read_bytes().decode("utf-8")
        self.assertIn("## shot.png\n(an image; added 2026-12-07)", notes)
        self.assertIn("## parser.py\n(a file;", notes)
        self.assertIn("Never change them.", notes)
        again = attachments.add_files(self.ctx, self.folder, [("shot.png", b"x")], "second", "2026-12-07")
        self.assertEqual(again, ["shot (2).png"])
        self.assertEqual((self.folder / "shot.png").read_bytes(), PNG)          # never overwritten

    def test_index_json_is_v1s_bytes(self) -> None:
        attachments.add_files(self.ctx, self.folder, [("a.txt", b"abc")], "näme", "2026-12-07")
        expected = json.dumps([{"name": "a.txt", "kind": "file", "note": "näme", "added": "2026-12-07",
                                "bytes": 3}], indent=1, ensure_ascii=False)
        self.assertEqual((self.folder / "index.json").read_bytes(), expected.encode("utf-8"))

    def test_upload_limits(self) -> None:
        """T006: no file is attach_none; one file over the limit refuses the upload and saves nothing."""
        with self.assertRaisesRegex(AttachError, "attach_none"):
            attachments.add_files(self.ctx, self.folder, [("", b"")], "note")
        saved = attachments.MAX_FILE
        attachments.MAX_FILE = 4
        try:
            with self.assertRaisesRegex(AttachError, "attach_big"):
                attachments.add_files(self.ctx, self.folder, [("a.txt", b"12"), ("b.txt", b"12345")], "note")
        finally:
            attachments.MAX_FILE = saved
        self.assertFalse(self.folder.exists())                                  # nothing half-saved

    def test_two_threads_keep_every_attachment(self) -> None:
        self.ctx.clock = time.time  # a real clock: locks read file times (G2 check S13)
        def add(prefix: str) -> None:
            for i in range(6):
                attachments.add_files(self.ctx, self.folder, [(f"{prefix}{i}.txt", b"x")], prefix)
        threads = [threading.Thread(target=add, args=(p,)) for p in "ab"]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(attachments.load(self.folder)), 12)
        self.assertEqual(len({e["name"] for e in attachments.load(self.folder)}), 12)


class Copying(Base):
    def test_copying_a_folder_skips_what_runs_should_not_read(self) -> None:
        """T007, T008: a folder without VCS, dependencies, build output, secrets, binaries and big
        files; a single file as it is."""
        src = self.make_source()
        saved = attachments.FOLDER_FILE_LIMIT
        attachments.FOLDER_FILE_LIMIT = 2000
        try:
            name = attachments.copy_source(self.ctx, self.folder, src, "my current app", [], "2026-12-07")
        finally:
            attachments.FOLDER_FILE_LIMIT = saved
        self.assertEqual(name, "my-app")
        copied = sorted(p.relative_to(self.folder / name).as_posix() for p in (self.folder / name).rglob("*")
                        if p.is_file())
        self.assertEqual(copied, ["app.py", "sub/b.py"])
        (entry,) = attachments.load(self.folder)
        self.assertEqual((entry["kind"], entry["files"], entry["source"]), ("folder", 2, str(src.resolve())))
        self.assertEqual(entry["skipped"], {"secrets": 3, "binaries": 1, "large files": 1})
        self.assertIn("## my-app/\n(a copied folder: 2 files, from `",
                      (self.folder / "NOTES.md").read_bytes().decode("utf-8"))
        one = attachments.copy_source(self.ctx, self.folder, src / "app.py", "just this", [])
        self.assertEqual(one, "app.py")
        self.assertEqual((self.folder / "app.py").read_text(encoding="utf-8"), "print(1)")

    def test_a_quoted_path_is_copied(self) -> None:
        """T019: a path with quotes around it is cleaned and copied, node_modules left out."""
        src = self.make_source()
        for i, quoted in enumerate((f'"{src}"', f"'{src}'", f'  "{src}"  ')):
            folder = attachments.folder(self.ctx, idea=f"q{i}")
            name = attachments.copy_source(self.ctx, folder, attachments.clean_path(quoted), "n", [])
            self.assertEqual(name, "my-app")
            self.assertTrue((folder / name / "app.py").is_file())
            self.assertFalse((folder / name / "node_modules").exists())

    def test_clean_path(self) -> None:
        """T019: blanks and one pair of matching quotes go; ~ expands; empty or relative is attach_path."""
        cp = attachments.clean_path
        here = Path(self.tmp)
        self.assertEqual(cp(f'  "{here}"  '), here)
        self.assertEqual(cp(f"'{here}'"), here)
        self.assertEqual(cp("~"), Path.home())
        for bad in ("", "   ", '""', "relative\\dir", '"relative"', "''"):
            with self.assertRaisesRegex(AttachError, "attach_path", msg=bad):
                cp(bad)
        with self.assertRaisesRegex(AttachError, "attach_path"):
            cp(f'"{here}\'')                                   # mismatched quotes aren't a pair

    @unittest.skipUnless(os.name == "nt", "NTFS junctions")
    def test_a_junction_inside_a_copied_folder_is_not_followed(self) -> None:
        outside = self.tmp / "outside"
        outside.mkdir()
        (outside / "leak.txt").write_text("private", encoding="utf-8")
        src = self.make_source()
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(src / "linked"), str(outside)],
                              capture_output=True)
        if made.returncode != 0:
            self.skipTest("can't make a junction here")
        name = attachments.copy_source(self.ctx, self.folder, src, "n", [])
        self.assertFalse((self.folder / name / "linked").exists())
        self.assertFalse(list((self.folder / name).rglob("leak.txt")))
        os.rmdir(src / "linked")                                # the junction only, never the target
        self.assertTrue((outside / "leak.txt").is_file())


class CannotBeCopied(Base):
    def test_what_cannot_be_copied(self) -> None:
        """X039: each refusal has its code and nothing is saved."""
        src = self.make_source()
        project = self.tmp / "projects" / "Building_Acc"
        project.mkdir(parents=True)
        (project / "data.csv").write_text("sensor", encoding="utf-8")
        refused = [("Building_Acc", project), ("_claude", self.tmp / "sched")]
        (self.tmp / "sched" / "x").mkdir(parents=True)
        self.refused("attach_path", self.tmp / "missing", refused)
        self.refused("attach_project", project, refused)
        self.refused("attach_project", project / "data.csv", refused)
        self.refused("attach_project", self.tmp / "projects", refused)             # holds a project
        self.refused("attach_scheduler", self.tmp / "sched" / "x", refused)
        self.refused("attach_broad", Path(self.tmp.anchor), refused)
        self.refused("attach_broad", Path.home(), refused)
        self.refused("attach_secret", src / ".env")
        junk = self.tmp / "junk"
        (junk / "node_modules").mkdir(parents=True)
        (junk / "node_modules" / "x.js").write_text("x", encoding="utf-8")
        (junk / "a.exe").write_text("MZ", encoding="utf-8")
        self.refused("attach_empty", junk)
        saved = attachments.FOLDER_MAX_FILES
        attachments.FOLDER_MAX_FILES = 1
        try:
            self.refused("attach_limits", src)
        finally:
            attachments.FOLDER_MAX_FILES = saved
        self.assertFalse(self.folder.exists())

    def test_the_schedulers_own_folders_and_registered_projects(self) -> None:
        """X039: the code repository, the data root and a folder inside each are attach_scheduler; a
        registered project's folder, a file in it and a folder holding it are attach_project."""
        repo = self.tmp / "repo"
        (repo / ".git").mkdir(parents=True)
        (repo / "v2" / "thinkerer").mkdir(parents=True)
        (repo / "docs").mkdir()
        (repo / "docs" / "a.md").write_text("x", encoding="utf-8")
        shop = self.tmp / "work" / "shop"
        shop.mkdir(parents=True)
        (shop / "main.py").write_text("x", encoding="utf-8")
        toml = f"[projects.shop]\npath = {json.dumps(str(shop))}\n"
        ctx = make_ctx(self.tmp, code=repo / "v2", toml=toml)
        (ctx.data / "ideas").mkdir()
        for src in (repo, repo / "v2", repo / "v2" / "thinkerer", repo / "docs", repo / "docs" / "a.md",
                    ctx.data, ctx.data / "ideas"):
            self.refused("attach_scheduler", src, attachments.refused_sources(ctx), ctx)
        for src in (shop, shop / "main.py", self.tmp / "work"):
            self.refused("attach_project", src, attachments.refused_sources(ctx), ctx)
        self.assertFalse(self.folder.exists())

    def test_a_code_folder_without_a_repository_does_not_refuse_its_parent(self) -> None:
        other = self.tmp / "elsewhere"
        other.mkdir()
        (other / "f.txt").write_text("x", encoding="utf-8")
        sources = attachments.refused_sources(self.ctx)                        # code = tmp\code\v2
        self.assertNotIn(self.ctx.code.parent, [p for _, p in sources])
        name = attachments.copy_source(self.ctx, self.folder, other, "n", sources)
        self.assertEqual(name, "elsewhere")


class Changing(Base):
    def test_change_a_comment_and_remove(self) -> None:
        """T009: comments trimmed; remove a file or a folder; a traversal name is refused; the last
        removal takes the folder."""
        c = self.ctx
        attachments.add_files(c, self.folder, [("a.txt", b"a")], "first")
        attachments.copy_source(c, self.folder, self.make_source() / "sub", "a folder", [])
        self.assertTrue(attachments.set_note(c, self.folder, "a.txt", " better "))
        self.assertEqual(attachments.load(self.folder)[0]["note"], "better")
        self.assertIn("better", (self.folder / "NOTES.md").read_text(encoding="utf-8"))
        self.assertFalse(attachments.set_note(c, self.folder, "nope", "x"))
        self.assertFalse(attachments.remove(c, self.folder, "..\\..\\x"))
        self.assertTrue(attachments.remove(c, self.folder, "sub"))
        self.assertFalse((self.folder / "sub").exists())
        self.assertTrue(attachments.remove(c, self.folder, "a.txt"))
        self.assertFalse(self.folder.exists())                                 # the last one: folder gone

    def test_a_traversal_name_deletes_nothing(self) -> None:
        """T009: even a name written into index.json by hand can't reach outside the folder."""
        c = self.ctx
        victim = self.folder.parent / "victim.txt"
        attachments.add_files(c, self.folder, [("a.txt", b"a")], "n")
        victim.write_text("keep", encoding="utf-8")
        entries = attachments.load(self.folder) + [{"name": "..\\victim.txt", "kind": "file", "note": "x"}]
        files.write_json(self.folder / "index.json", entries)
        self.assertFalse(attachments.remove(c, self.folder, "..\\victim.txt"))
        self.assertTrue(victim.is_file())
        self.assertEqual(len(attachments.load(self.folder)), 2)               # nothing changed


class Merging(Base):
    def test_merge_moves_them_on_and_renames_clashes(self) -> None:
        """T010: a move renames clashes, keeps both lists and removes the old folder; a missing
        source merges nothing."""
        c = self.ctx
        dest = self.folder.parent / "plant-reminder"
        attachments.add_files(c, self.folder, [("a.txt", b"idea's"), ("b.png", PNG)], "from the idea")
        attachments.add_files(c, dest, [("a.txt", b"proposal's")], "already there")
        self.assertEqual(attachments.merge(c, self.folder, dest, move=True), ["a (2).txt", "b.png"])
        self.assertFalse(self.folder.exists())
        self.assertEqual([e["name"] for e in attachments.load(dest)], ["a.txt", "a (2).txt", "b.png"])
        self.assertEqual((dest / "a (2).txt").read_bytes(), b"idea's")
        copy = attachments.folder(c, app="x", work="w1")
        self.assertEqual(attachments.merge(c, dest, copy, move=False), ["a.txt", "a (2).txt", "b.png"])
        self.assertTrue((dest / "b.png").exists())
        self.assertEqual(attachments.merge(c, self.tmp / "none", copy, move=True), [])

    def test_merge_copies_files_folders_and_both_lists_and_keeps_the_originals(self) -> None:
        """T014: an idea's attachments are copied into the work's folder with move=False."""
        c = self.ctx
        attachments.add_files(c, self.folder, [("shot.png", PNG)], "the screen", "2026-12-07")
        attachments.copy_source(c, self.folder, self.make_source() / "sub", "a folder", [], "2026-12-07")
        work = attachments.folder(c, app="shop", work="w1")
        attachments.add_files(c, work, [("old.txt", b"o")], "was there")
        names = attachments.merge(c, self.folder, work, move=False)
        self.assertEqual(names, ["shot.png", "sub"])
        self.assertEqual([e["name"] for e in attachments.load(work)], ["old.txt", "shot.png", "sub"])
        self.assertEqual([e["note"] for e in attachments.load(work)], ["was there", "the screen", "a folder"])
        self.assertEqual((work / "shot.png").read_bytes(), PNG)
        self.assertTrue((work / "sub" / "b.py").is_file())
        self.assertIn("## sub/", (work / "NOTES.md").read_text(encoding="utf-8"))
        # the originals stay, with their own list
        self.assertEqual([e["name"] for e in attachments.load(self.folder)], ["shot.png", "sub"])
        self.assertEqual((self.folder / "shot.png").read_bytes(), PNG)
        self.assertTrue((self.folder / "sub" / "b.py").is_file())

    def test_only_the_named_ones_move(self) -> None:
        c = self.ctx
        dest = self.folder.parent / "p"
        attachments.add_files(c, self.folder, [("a.txt", b"a"), ("b.txt", b"b")], "n")
        self.assertEqual(attachments.merge(c, self.folder, dest, move=True, only=["b.txt"]), ["b.txt"])
        self.assertEqual([e["name"] for e in attachments.load(self.folder)], ["a.txt"])
        self.assertEqual([e["name"] for e in attachments.load(dest)], ["b.txt"])

    def test_a_clash_without_regard_to_case_is_renamed(self) -> None:
        """T010: shot.png never overwrites Shot.png."""
        c = self.ctx
        dest = self.folder.parent / "p"
        attachments.add_files(c, dest, [("Shot.png", b"theirs")], "n")
        attachments.add_files(c, self.folder, [("shot.png", b"mine")], "n")
        self.assertEqual(attachments.merge(c, self.folder, dest, move=False), ["shot (2).png"])
        self.assertEqual((dest / "Shot.png").read_bytes(), b"theirs")
        self.assertEqual((dest / "shot (2).png").read_bytes(), b"mine")

    def test_the_same_folder_is_a_no_op(self) -> None:
        c = self.ctx
        attachments.add_files(c, self.folder, [("a.txt", b"a")], "n")
        before = (self.folder / "index.json").read_bytes()
        self.assertEqual(attachments.merge(c, self.folder, self.folder, move=True), [])
        self.assertEqual(attachments.merge(c, self.folder, self.folder / ".." / self.folder.name, move=True), [])
        self.assertEqual((self.folder / "index.json").read_bytes(), before)
        self.assertTrue((self.folder / "a.txt").is_file())

    def test_a_tampered_entry_name_is_skipped(self) -> None:
        c = self.ctx
        dest = self.folder.parent / "p"
        attachments.add_files(c, self.folder, [("a.txt", b"a")], "n")
        (self.folder.parent / "outside.txt").write_text("keep", encoding="utf-8")
        files.write_json(self.folder / "index.json",
                         attachments.load(self.folder) + [{"name": "..\\outside.txt", "kind": "file"}])
        self.assertEqual(attachments.merge(c, self.folder, dest, move=True), ["a.txt"])
        self.assertTrue((self.folder.parent / "outside.txt").is_file())
        self.assertFalse((dest / "outside.txt").exists())

    def test_opposite_merges_at_once_do_not_deadlock(self) -> None:
        c = self.ctx
        c.clock = time.time  # a real clock: locks read file times (G2 check S13)
        other = self.folder.parent / "other"
        attachments.add_files(c, self.folder, [("a.txt", b"a")], "n")
        attachments.add_files(c, other, [("b.txt", b"b")], "n")
        errors: list[BaseException] = []

        def go(src: Path, dest: Path) -> None:
            try:
                for _ in range(5):
                    attachments.merge(c, src, dest, move=False)
            except BaseException as err:                 # noqa: BLE001 - reported below
                errors.append(err)
        threads = [threading.Thread(target=go, args=(self.folder, other)),
                   threading.Thread(target=go, args=(other, self.folder))]
        for t in threads:
            t.start()
        for t in threads:
            t.join(60)
        self.assertFalse(any(t.is_alive() for t in threads))
        self.assertEqual(errors, [])


class PromptNote(Base):
    def test_the_prompt_note(self) -> None:
        """T011: the files in backticks, NOTES.md named, "Never change them." and an optional sentence;
        nothing when there are none."""
        self.assertEqual(attachments.prompt_note(self.folder, "attachments"), "")
        attachments.add_files(self.ctx, self.folder, [("shot.png", PNG)], "the screen")
        note = attachments.prompt_note(self.folder, "attachments\\idea-0123456789", "Use them.")
        self.assertIn("(`shot.png`)", note)
        self.assertIn("`attachments\\idea-0123456789\\NOTES.md`", note)
        self.assertTrue(note.rstrip().endswith("Never change them. Use them."))


class Locks(Base):
    def test_the_lock_key_follows_the_data_relative_path(self) -> None:
        key = attachments.lock_key(self.ctx, self.folder)
        self.assertRegex(key, r"^attachments-[0-9a-f]{12}$")
        self.assertEqual(key, attachments.lock_key(self.ctx, self.folder / ".." / self.folder.name))
        self.assertNotEqual(key, attachments.lock_key(self.ctx, attachments.folder(self.ctx, app="a")))
        attachments.add_files(self.ctx, self.folder, [("a.txt", b"a")], "n")
        self.assertEqual(list((self.ctx.state / "locks").glob("*.lock")), [])      # released


class G2Fixes(Base):
    """The G2 group check's findings on store\\attachments.py (v2\\steps\\G2-check.md)."""

    def test_s2_a_broken_index_is_set_aside_by_every_write_and_never_overwritten(self) -> None:
        """S2, T010: add_files, set_note, remove and copy_source keep an unreadable index.json as index.json.broken-N."""
        c = self.ctx
        attachments.add_files(c, self.folder, [("a.txt", b"a")], "first")
        for n, write in enumerate((
                lambda: attachments.add_files(c, self.folder, [("b.txt", b"b")], "second"),
                lambda: attachments.set_note(c, self.folder, "a.txt", "new"),
                lambda: attachments.remove(c, self.folder, "a.txt"),
                lambda: attachments.copy_source(c, self.folder, self.make_source() / "sub", "f", []))):
            with self.subTest(n):
                for stale in self.folder.glob("index.json.broken-*"):
                    stale.unlink()
                (self.folder / "index.json").write_text("{broken", encoding="utf-8")
                write()
                kept = list(self.folder.glob("index.json.broken-*"))
                self.assertEqual([p.read_text(encoding="utf-8") for p in kept], ["{broken"])

    def test_s4_a_link_inside_a_merged_folder_is_not_copied(self) -> None:
        """S4, T010: merge leaves links and junctions out, as copy_source does, so Take it back can still walk the app."""
        c = self.ctx
        src = self.make_source() / "sub"
        outside = self.tmp / "secret-place"
        outside.mkdir()
        (outside / "x.txt").write_text("outside", encoding="utf-8")
        attachments.copy_source(c, self.folder, src, "a folder", [])
        copied = self.folder / "sub"
        try:
            os.symlink(outside, copied / "lnk", target_is_directory=True)
        except (OSError, NotImplementedError):
            if os.name != "nt" or subprocess.run(["cmd", "/c", "mklink", "/J", str(copied / "lnk"), str(outside)],
                                                 capture_output=True).returncode != 0:
                self.skipTest("can't make a link or a junction here")
        dest = attachments.folder(c, app="shop")
        attachments.merge(c, self.folder, dest, move=False)
        self.assertTrue((dest / "sub" / "b.py").is_file())
        self.assertFalse(os.path.lexists(dest / "sub" / "lnk"))
        self.assertTrue((outside / "x.txt").is_file())

    def test_s4_an_attachment_that_is_itself_a_link_is_not_followed(self) -> None:
        """S4, T010: a junction or link put where an attachment was is skipped by merge, not copied out of."""
        c = self.ctx
        outside = self.tmp / "elsewhere"
        outside.mkdir()
        (outside / "x.txt").write_text("outside", encoding="utf-8")
        attachments.add_files(c, self.folder, [("a.txt", b"a")], "n")
        files.write_json(self.folder / "index.json",
                         attachments.load(self.folder) + [{"name": "lnk", "kind": "folder", "note": ""}])
        try:
            os.symlink(outside, self.folder / "lnk", target_is_directory=True)
        except (OSError, NotImplementedError):
            if os.name != "nt" or subprocess.run(["cmd", "/c", "mklink", "/J", str(self.folder / "lnk"),
                                                  str(outside)], capture_output=True).returncode != 0:
                self.skipTest("can't make a link or a junction here")
        dest = attachments.folder(c, app="shop")
        self.assertEqual(attachments.merge(c, self.folder, dest, move=False), ["a.txt"])
        self.assertFalse(os.path.lexists(dest / "lnk"))

    def test_s4_a_failing_move_loses_nothing_and_records_nothing_half_done(self) -> None:
        """S4, T010: if the copy of the second file fails, the first is not moved away and neither list changes."""
        from unittest import mock
        c = self.ctx
        dest = self.folder.parent / "p"
        attachments.add_files(c, self.folder, [("a.txt", b"a"), ("b.txt", b"b")], "n")
        real = attachments.shutil.copy2

        def copy2(src, dst, **kw):
            if str(src).endswith("b.txt"):
                raise OSError("disk full")
            return real(src, dst, **kw)

        with mock.patch.object(attachments.shutil, "copy2", copy2):
            with self.assertRaises(OSError):
                attachments.merge(c, self.folder, dest, move=True)
        self.assertEqual([e["name"] for e in attachments.load(self.folder)], ["a.txt", "b.txt"])
        self.assertTrue((self.folder / "a.txt").is_file() and (self.folder / "b.txt").is_file())
        self.assertEqual(attachments.load(dest), [])
        self.assertFalse((dest / "a.txt").exists())                     # the half-made copy was taken away

    def test_a_moved_idea_folder_is_the_one_the_new_key_names(self) -> None:
        """M11, T010: move_idea_folder moves only into a free place and says whether it did."""
        c = self.ctx
        attachments.add_files(c, self.folder, [("a.txt", b"a")], "n")
        self.assertTrue(attachments.move_idea_folder(c, "idea-0123456789", "idea-new"))
        self.assertTrue((attachments.folder(c, idea="idea-new") / "a.txt").is_file())
        self.assertFalse(attachments.move_idea_folder(c, "idea-0123456789", "idea-new"))      # nothing to move
        attachments.add_files(c, self.folder, [("z.txt", b"z")], "n")
        self.assertFalse(attachments.move_idea_folder(c, "idea-0123456789", "idea-new"))      # target taken
        self.assertTrue((self.folder / "z.txt").is_file())


if __name__ == "__main__":
    unittest.main()
