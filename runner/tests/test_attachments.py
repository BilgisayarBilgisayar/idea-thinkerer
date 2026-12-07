"""Attachments (the user's request of 2026-12-07): files and folders the user gives an idea, a proposal
or approved work, each with a comment. Temporary folders only."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import attachments                                             # noqa: E402
from attachments import AttachError                            # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR\r\n--not-a-boundary\r\n\xff\xfe"


class AttachmentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="attachtest-"))
        self.folder = self.tmp / "ideas" / "attachments" / "idea-0123456789"

    def tearDown(self):
        subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", str(self.tmp)], capture_output=True)

    def refused(self, code, src, refused=()):
        with self.assertRaises(AttachError) as e:
            attachments.copy_source(self.folder, Path(src), "note", list(refused))
        self.assertEqual(str(e.exception), code, src)

    def test_names(self):
        self.assertEqual(attachments.safe_name("..\\..\\evil.png", set()), "evil.png")
        self.assertEqual(attachments.safe_name("a/b/c d?.txt", set()), "c d_.txt")
        self.assertEqual(attachments.safe_name("shot.png", {"Shot.png"}), "shot (2).png")
        self.assertEqual(attachments.safe_name("shot.png", {"shot.png", "shot (2).png"}), "shot (3).png")
        self.assertEqual(attachments.safe_name("notes.md", set()), "notes (2).md")       # NOTES.md is ours
        self.assertEqual(attachments.safe_name("", set()), "file")
        self.assertEqual(attachments.safe_name(".env", set()), "env")
        self.assertEqual(attachments.idea_key(" An idea "), attachments.idea_key("An idea"))
        self.assertRegex(attachments.idea_key("x"), r"^idea-[0-9a-f]{10}$")

    def test_uploads_keep_their_bytes_and_the_comment(self):
        names = attachments.add_files(self.folder, [("shot.png", PNG), ("parser.py", b"def f(): pass\r\n")],
                                      "  the main screen, and my parser  ", "2026-12-07")
        self.assertEqual(names, ["shot.png", "parser.py"])
        self.assertEqual((self.folder / "shot.png").read_bytes(), PNG)
        entries = attachments.load(self.folder)
        self.assertEqual([(e["name"], e["note"], e["bytes"]) for e in entries],
                         [("shot.png", "the main screen, and my parser", len(PNG)),
                          ("parser.py", "the main screen, and my parser", 15)])
        notes = (self.folder / "NOTES.md").read_text(encoding="utf-8")
        self.assertIn("## shot.png\n(an image; added 2026-12-07)", notes)
        self.assertIn("## parser.py\n(a file;", notes)
        self.assertIn("Never change them.", notes)
        again = attachments.add_files(self.folder, [("shot.png", b"x")], "second", "2026-12-07")
        self.assertEqual(again, ["shot (2).png"])
        self.assertEqual((self.folder / "shot.png").read_bytes(), PNG)          # never overwritten

    def test_upload_limits(self):
        with self.assertRaisesRegex(AttachError, "attach_none"):
            attachments.add_files(self.folder, [("", b"")], "note")
        saved = attachments.MAX_FILE
        attachments.MAX_FILE = 4
        try:
            with self.assertRaisesRegex(AttachError, "attach_big"):
                attachments.add_files(self.folder, [("a.txt", b"12"), ("b.txt", b"12345")], "note")
        finally:
            attachments.MAX_FILE = saved
        self.assertFalse(self.folder.exists())                                  # nothing half-saved

    def make_source(self):
        src = self.tmp / "my-app"
        files = {"app.py": "print(1)", "sub/b.py": "x = 2", "node_modules/pkg/index.js": "x",
                 ".git/config": "x", "build/out.js": "x", ".env": "KEY=1", "server.pem": "x",
                 "tool.exe": "MZ", "big.txt": "x" * 3000, "My Credentials.txt": "x"}
        for rel, text in files.items():
            (src / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / rel).write_text(text, encoding="utf-8")
        return src

    def test_copying_a_folder_skips_what_runs_should_not_read(self):
        src = self.make_source()
        saved = attachments.FOLDER_FILE_LIMIT
        attachments.FOLDER_FILE_LIMIT = 2000
        try:
            name = attachments.copy_source(self.folder, src, "my current app", [], "2026-12-07")
        finally:
            attachments.FOLDER_FILE_LIMIT = saved
        self.assertEqual(name, "my-app")
        copied = sorted(p.relative_to(self.folder / name).as_posix() for p in (self.folder / name).rglob("*")
                        if p.is_file())
        self.assertEqual(copied, ["app.py", "sub/b.py"])
        (entry,) = attachments.load(self.folder)
        self.assertEqual((entry["kind"], entry["files"], entry["source"]), ("folder", 2, str(src.resolve())))
        self.assertEqual(entry["skipped"], {"secrets": 3, "binaries": 1, "large files": 1})
        self.assertIn("## my-app/\n(a copied folder: 2 files, from `", (self.folder / "NOTES.md").read_text(
            encoding="utf-8"))
        one = attachments.copy_source(self.folder, src / "app.py", "just this", [])
        self.assertEqual(one, "app.py")
        self.assertEqual((self.folder / "app.py").read_text(encoding="utf-8"), "print(1)")

    def test_what_cannot_be_copied(self):
        src = self.make_source()
        project = self.tmp / "projects" / "Building_Acc"
        project.mkdir(parents=True)
        (project / "data.csv").write_text("sensor", encoding="utf-8")
        refused = [("Building_Acc", project), ("_claude", self.tmp / "sched")]
        (self.tmp / "sched" / "x").mkdir(parents=True)
        self.refused("attach_path", self.tmp / "missing", refused)
        self.refused("attach_project", project, refused)
        self.refused("attach_project", project / "data.csv", refused)
        self.refused("attach_project", self.tmp / "projects", refused)                # holds a project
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

    def test_change_a_comment_and_remove(self):
        attachments.add_files(self.folder, [("a.txt", b"a")], "first")
        attachments.copy_source(self.folder, self.make_source() / "sub", "a folder", [])
        self.assertTrue(attachments.set_note(self.folder, "a.txt", " better "))
        self.assertEqual(attachments.load(self.folder)[0]["note"], "better")
        self.assertFalse(attachments.set_note(self.folder, "nope", "x"))
        self.assertFalse(attachments.remove(self.folder, "..\\..\\x"))
        self.assertTrue(attachments.remove(self.folder, "sub"))
        self.assertFalse((self.folder / "sub").exists())
        self.assertTrue(attachments.remove(self.folder, "a.txt"))
        self.assertFalse(self.folder.exists())                                  # the last one: folder gone

    def test_merge_moves_them_on_and_renames_clashes(self):
        dest = self.folder.parent / "plant-reminder"
        attachments.add_files(self.folder, [("a.txt", b"idea's"), ("b.png", PNG)], "from the idea")
        attachments.add_files(dest, [("a.txt", b"proposal's")], "already there")
        self.assertEqual(attachments.merge(self.folder, dest, move=True), ["a (2).txt", "b.png"])
        self.assertFalse(self.folder.exists())
        self.assertEqual([e["name"] for e in attachments.load(dest)], ["a.txt", "a (2).txt", "b.png"])
        self.assertEqual((dest / "a (2).txt").read_bytes(), b"idea's")
        copy = self.tmp / "lab" / "x" / "attachments"
        self.assertEqual(attachments.merge(dest, copy, move=False), ["a.txt", "a (2).txt", "b.png"])
        self.assertTrue((dest / "b.png").exists())                              # a copy keeps the original
        self.assertEqual(attachments.merge(self.tmp / "none", copy, move=True), [])

    def test_the_prompt_note(self):
        self.assertEqual(attachments.prompt_note(self.folder, "attachments"), "")
        attachments.add_files(self.folder, [("shot.png", PNG)], "the screen")
        note = attachments.prompt_note(self.folder, "attachments\\idea-0123456789", "Use them.")
        self.assertIn("(`shot.png`)", note)
        self.assertIn("`attachments\\idea-0123456789\\NOTES.md`", note)
        self.assertTrue(note.rstrip().endswith("Never change them. Use them."))


class MultipartTests(unittest.TestCase):
    def test_a_browser_upload(self):
        import webui
        b = "----WebKitFormBoundaryAbC123"
        body = (f'--{b}\r\nContent-Disposition: form-data; name="t"\r\n\r\ntok\r\n'
                f'--{b}\r\nContent-Disposition: form-data; name="note"\r\n\r\nekran görüntüsü\r\nline 2\r\n'
                f'--{b}\r\nContent-Disposition: form-data; name="files"; filename="ekran.png"\r\n'
                f"Content-Type: image/png\r\n\r\n").encode() + PNG + (
                f'\r\n--{b}\r\nContent-Disposition: form-data; name="files"; filename=""\r\n'
                f"Content-Type: application/octet-stream\r\n\r\n\r\n--{b}--\r\n").encode()
        form, files = webui.parse_multipart(body, f"multipart/form-data; boundary={b}")
        self.assertEqual(form, {"t": "tok", "note": "ekran görüntüsü\r\nline 2"})
        self.assertEqual(files, [("files", "ekran.png", PNG)])
        self.assertEqual(webui.parse_multipart(body, "multipart/form-data"), ({}, []))


class ProposalRunTests(unittest.TestCase):
    """A proposal run reads the idea's attachments, and once it has written the proposal they move
    with it."""

    def setUp(self):
        import claude_run
        import idle_runner
        self.cr, self.ir = claude_run, idle_runner
        self.tmp = Path(tempfile.mkdtemp(prefix="attachrun-"))
        self.ideas = self.tmp / "ideas"
        (self.ideas / "proposals").mkdir(parents=True)
        (self.tmp / "projects.toml").write_text("", encoding="utf-8")
        self.saved = (idle_runner.IDEAS, idle_runner.PROPOSALS, idle_runner.LEARNED, claude_run.run)
        idle_runner.IDEAS, idle_runner.PROPOSALS = self.ideas, self.ideas / "proposals"
        idle_runner.LEARNED = self.ideas / "learned.md"
        claude_run.run = self.fake_run
        self.specs = []

    def tearDown(self):
        self.ir.IDEAS, self.ir.PROPOSALS, self.ir.LEARNED, self.cr.run = self.saved
        subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", str(self.tmp)], capture_output=True)

    def fake_run(self, spec, cfg, reading, **kw):
        import time
        self.specs.append(spec)
        target = Path(spec.writable[0])
        target.write_text("# Plant reminder\nStatus: PROPOSED\nOrigin: your idea\n", encoding="utf-8")
        os.utime(target, (time.time() + 5, time.time() + 5))
        return self.cr.RunResult("r1", "finished", time.time() - 1, time.time(), exit_code=0, session_id="s")

    def run_task(self, kind, data):
        from config import DEFAULTS
        from decide import Task
        opts = SimpleNamespace(model=None, effort=None, force=True, projects=str(self.tmp / "projects.toml"))
        st = {"decisions": [], "inbox_map": {}, "attempts": {}, "meta": {}}
        return self.ir.run_proposal_task(Task(kind, "t", 3, data), DEFAULTS, st, None, opts), st

    def test_the_idea_attachments_go_to_the_proposal(self):
        line = "Plant reminder: water my plants"
        idea = self.ideas / "attachments" / attachments.idea_key(line)
        attachments.add_files(idea, [("sketch.png", PNG)], "how the reminder should look")
        record, st = self.run_task("propose", {"line": line, "origin": "your idea", "file": "plant-reminder.md"})
        self.assertTrue(record["ok"], record["note"])
        self.assertIn(f"`attachments\\{idea.name}\\NOTES.md`", self.specs[0].prompt)
        self.assertIn("(`sketch.png`)", self.specs[0].prompt)
        self.assertNotIn(str(idea), " ".join(self.specs[0].writable))
        self.assertFalse(idea.exists())
        moved = self.ideas / "attachments" / "plant-reminder"
        self.assertEqual((moved / "sketch.png").read_bytes(), PNG)
        self.assertEqual(st["inbox_map"][line]["proposal"], "plant-reminder.md")
        # a revision reads them where they are now
        (self.ideas / "proposals" / "plant-reminder.md").write_text("# P\nStatus: REVISE\n", encoding="utf-8")
        self.run_task("revise", {"proposal": "plant-reminder.md"})
        self.assertIn("`attachments\\plant-reminder\\NOTES.md`", self.specs[1].prompt)

    def test_no_attachments_no_note(self):
        self.run_task("propose", {"line": "Plain idea", "origin": "your idea", "file": "plain-idea.md"})
        self.assertNotIn("The user attached files", self.specs[0].prompt)
        self.assertFalse((self.ideas / "attachments").exists())


if __name__ == "__main__":
    unittest.main()
