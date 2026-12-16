"""How every app works (ideas\\app-principles.md; the user's request of 2026-12-16): in every run's rules."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import idle_runner  # noqa: E402


class PrinciplesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="principles-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        orig = idle_runner.IDEAS
        idle_runner.IDEAS = self.tmp
        self.addCleanup(setattr, idle_runner, "IDEAS", orig)

    def test_every_run_follows_them(self):
        self.assertEqual(idle_runner.app_principles(), "")             # no file: nothing added
        (self.tmp / "app-principles.md").write_text(
            "# How my apps work\n\n## Confirmed by you\n\n1. **A phone app works on its own.**\n", encoding="utf-8")
        for rules in (idle_runner.exec_rules(), idle_runner.exec_rules(name="rules_request.md"),
                      idle_runner.render_prompt("propose.md", line="x", origin="y", path="p", date="d", decisions="",
                                                learn_clause="", project_note="", attachments="")):
            self.assertIn("A phone app works on its own", rules)
            self.assertIn("### Confirmed by you", rules)                # its headings sit under the rules
        self.assertNotIn("# How my apps work", idle_runner.app_principles())


if __name__ == "__main__":
    unittest.main()
