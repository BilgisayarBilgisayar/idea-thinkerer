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


if __name__ == "__main__":
    unittest.main()
