"""Type checks: mypy in strict mode over v2\\thinkerer\\ (the user's choice of 2026-12-18).

A mistake in the shape of the code (a wrong field, a missing None case, a wrong type) fails here
before any test or run meets it. Skipped, with a message, where mypy isn't installed.
"""
import support  # noqa: F401

import importlib.util
import subprocess
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec("mypy"), "mypy isn't installed (python -m pip install --user mypy)")
class TypeTests(unittest.TestCase):
    def test_the_code_passes_mypy_strict(self):
        """Every module of v2\\thinkerer\\ passes `mypy --strict` (v2\\mypy.ini)."""
        out = subprocess.run([sys.executable, "-m", "mypy", "--config-file", "mypy.ini", "thinkerer"],
                             cwd=support.CODE, capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=600)
        self.assertEqual(out.returncode, 0, "mypy found problems:\n" + out.stdout[-6000:] + out.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
