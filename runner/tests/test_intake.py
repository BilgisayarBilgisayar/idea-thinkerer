"""intake.py: take in any existing folder as a project (NEXT-PLAN 8)."""
import json
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from helpers import wipe  # noqa: E402

import intake  # noqa: E402
import manual  # noqa: E402


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(wipe, self.tmp)

    def test_detect_stack_python_and_node(self):
        py_dir = self.tmp / "pyapp"
        py_dir.mkdir()
        (py_dir / "app.py").write_text("print('hi')\n", encoding="utf-8")
        (py_dir / "tests").mkdir()
        info = intake.detect_stack(py_dir)
        self.assertIn("Python", info["languages"])
        self.assertIn("python app.py", info["run_hints"])
        self.assertTrue(any("pytest" in h for h in info["test_hints"]))
        self.assertFalse(info["is_git"])

        js_dir = self.tmp / "jsapp"
        js_dir.mkdir()
        (js_dir / "tsconfig.json").write_text("{}", encoding="utf-8")
        (js_dir / "package.json").write_text(json.dumps({"scripts": {"dev": "vite", "test": "vitest"}}),
                                             encoding="utf-8")
        info2 = intake.detect_stack(js_dir)
        self.assertIn("TypeScript", info2["languages"])
        self.assertIn("npm run dev", info2["run_hints"])
        self.assertIn("npm test", info2["test_hints"])

    def test_take_in_plain_folder_leaves_original_untouched_and_queues_manual(self):
        src = self.tmp / "my-tool"
        src.mkdir()
        (src / "main.py").write_text("x = 1\n", encoding="utf-8")
        (src / "secret.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        (src / "__pycache__").mkdir()
        (src / "__pycache__" / "main.pyc").write_bytes(b"00")

        projects_file = self.tmp / "projects.toml"
        copies_root = self.tmp / "copies"
        project_data = self.tmp / "projects"

        res = intake.take_in_folder(src, "", projects_file, copies_root, project_data,
                                    privacy="strict", description="data analysis tool")
        self.assertEqual(res["name"], "my-tool")
        # Original folder is untouched (still no .git)
        self.assertFalse((src / ".git").exists())
        # Copy is a git repo, skipped __pycache__ and strict .csv data
        copy = Path(res["copy"])
        self.assertTrue((copy / ".git").is_dir())
        self.assertTrue((copy / "main.py").is_file())
        self.assertFalse((copy / "secret.csv").exists())
        self.assertFalse((copy / "__pycache__").exists())
        # projects.toml has the entry with privacy and description
        reg = tomllib.loads(projects_file.read_text(encoding="utf-8"))["projects"]["my-tool"]
        self.assertEqual(reg["path"], str(src))
        self.assertEqual(reg["privacy"], "strict")
        self.assertEqual(reg["description"], "data analysis tool")
        # INTAKE.md written and manual queued
        self.assertTrue((project_data / "my-tool" / "INTAKE.md").is_file())
        self.assertTrue(manual.asked(project_data / "my-tool"))

        # Duplicate name or path refused
        with self.assertRaises(intake.IntakeError):
            intake.take_in_folder(src, "", projects_file, copies_root, project_data)
        # Strict: the data rules are registered, so runs may not read them either
        self.assertIn("Read(**/*.csv)", reg["extra_deny"])

    def _setup(self):
        src = self.tmp / "src"
        src.mkdir()
        (src / "main.py").write_text("x = 1\n", encoding="utf-8")
        app = self.tmp / "app"
        (app / "copies").mkdir(parents=True)
        (app / "keep.txt").write_text("keep\n", encoding="utf-8")
        return src, app, app / "projects.toml", app / "copies", app / "projects"

    def test_names_that_leave_copies_are_refused_and_nothing_is_removed(self):
        """2026-12-16 review: ".." made copies\\.. (the app's own folder) the copy and removed it."""
        src, app, pf, cr, pd = self._setup()
        for bad in ("..", ".", "a/b", "con", "my app", "x.", "-x"):
            with self.subTest(bad=bad), self.assertRaises(intake.IntakeError):
                intake.take_in_folder(src, bad, pf, cr, pd, app_root=app)
        self.assertTrue((app / "keep.txt").is_file())
        self.assertFalse(pf.exists())

    def test_a_name_differing_only_in_case_is_refused(self):
        src, app, pf, cr, pd = self._setup()
        (cr / "piano").mkdir()
        (cr / "piano" / "work.py").write_text("unfinished\n", encoding="utf-8")
        with self.assertRaises(intake.IntakeError):
            intake.take_in_folder(src, "Piano", pf, cr, pd, app_root=app)
        self.assertTrue((cr / "piano" / "work.py").is_file())

    def test_the_apps_own_folder_is_refused(self):
        src, app, pf, cr, pd = self._setup()
        for folder in (app, cr, self.tmp):
            with self.subTest(folder=folder), self.assertRaises(intake.IntakeError):
                intake.take_in_folder(folder, "x", pf, cr, pd, app_root=app)

    def test_secrets_never_enter_a_plain_copy(self):
        src, app, pf, cr, pd = self._setup()
        for f in (".env", ".env.local", "server.pem", "id_rsa", "credentials.json"):
            (src / f).write_text("secret\n", encoding="utf-8")
        res = intake.take_in_folder(src, "s", pf, cr, pd, app_root=app)
        copy = Path(res["copy"])
        self.assertTrue((copy / "main.py").is_file())
        self.assertEqual(sorted(p.name for p in copy.iterdir() if p.name != ".git"), ["main.py"])

    def test_a_failed_copy_registers_nothing(self):
        src, app, pf, cr, pd = self._setup()
        (src / ".git").mkdir()                      # looks like git, but isn't a repository
        with self.assertRaises(intake.IntakeError):
            intake.take_in_folder(src, "broken", pf, cr, pd, app_root=app)
        self.assertFalse(pf.exists())
        self.assertFalse((cr / "broken").exists())


if __name__ == "__main__":
    unittest.main()
