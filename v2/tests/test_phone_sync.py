"""The phone-sync block (step 81): copied to another folder, as an app copies it, its tests pass and its types hold."""
import support  # noqa: F401

import importlib.util
import os
import re
import subprocess
import sys
import unittest

BLOCK = support.CODE / "blocks" / "phone-sync"


class PhoneSync(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.copy = root / "an app" / "sync"
        support.shutil.copytree(BLOCK, self.copy, ignore=support.shutil.ignore_patterns("__pycache__"))

    def run_there(self, *args):
        """Python in the copy, with nothing of this repository on its path."""
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "MYPYPATH")}
        return subprocess.run([sys.executable, "-m", *args], cwd=self.copy, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=240)

    def test_its_own_tests_pass_where_it_is_copied_to(self):
        """E08: the block stands alone: its own tests run in the copy, more than ten of them, and pass."""
        out = self.run_there("unittest", "discover", "-s", "tests")
        self.assertEqual(out.returncode, 0, out.stderr[-6000:])
        ran = re.search(r"^Ran (\d+) tests", out.stderr, re.M)
        self.assertIsNotNone(ran, out.stderr[-2000:])
        self.assertGreater(int(ran[1]), 10)

    @unittest.skipUnless(importlib.util.find_spec("mypy"), "mypy isn't installed (python -m pip install --user mypy)")
    def test_the_reference_passes_mypy_strict(self):
        """E08: the reference passes `mypy --strict` as an app gets it."""
        out = self.run_there("mypy", "--strict", "reference")
        self.assertEqual(out.returncode, 0, out.stdout[-6000:] + out.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
