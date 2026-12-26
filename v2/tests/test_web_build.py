"""The gate on the pages' TypeScript (S2 brief, step 72, rule 12): `build.sh --check` passes, and the page tests that
pin lines of FEATURES.md are among those that ran and passed. A test in TypeScript has no docstring, so the ids
stand here. Without WSL it is skipped; the conductor's own run may not skip it."""
import support  # noqa: F401

import os
import re
import shutil
import subprocess
import unittest

from thinkerer.engine import wsl

BUILD = support.CODE / "web" / "build.sh"


class PageTests(unittest.TestCase):
    code: int
    said: str
    passed: set[str]

    @classmethod
    def setUpClass(cls):
        if not shutil.which("wsl.exe"):
            if os.environ.get("THINKERER_CONDUCTOR") == "1":
                raise AssertionError("no WSL: the conductor's run may not skip the page tests")
            raise unittest.SkipTest("Node and the compiler are in Ubuntu, and this PC has no WSL")
        done = subprocess.run(["wsl.exe", "-d", wsl.DEFAULT_DISTRO, "-e", "bash", wsl.to_linux(BUILD), "--check"],
                              capture_output=True, timeout=240)
        cls.code = done.returncode
        cls.said = (done.stdout + done.stderr).decode("utf-8", "replace")
        cls.passed = {m[1] for m in re.finditer(r"^ *ok \d+ - (.+?)\s*$", cls.said, re.M) if " # SKIP" not in m[1]}

    def ran(self, *names: str) -> None:
        for name in names:
            self.assertIn(name, self.passed, self.said[-3000:])

    def test_the_check_passes(self):
        """E07: it type-checks, static\\ is what compiles, and every page test passes."""
        self.assertEqual(self.code, 0, self.said[-3000:])
        self.ran("addresses: the shared table", "fixtures: every one fits its shape", "trees: words stay words and lists are flattened")

    def test_the_markdown(self):
        """S040, S041, U013, U014, U015: a document's words stay words; v1's blocks; its links into the app."""
        self.ran("markdown: everything is words", "markdown: any other link is its words", "markdown: odd texts end soon",
                 "markdown: v1's blocks", "markdown: emphasis across and inside", "markdown: links into the app, and brackets in an address")

    def test_your_words(self):
        """S047, S048: what you type stays through a refusal, a lost connection and another press."""
        self.ran("app: a sent box is emptied although the new page has another hash", "app: words typed while they are sent stay",
                 "app: words typed for one app never land in another's box", "app: refused, failing or gone",
                 "app: pressed twice, sent once")

    def test_live(self):
        """Z33, U028, U030: the page follows the server, and drawing again changes only what is different."""
        self.ran("app: a live refresh stops no go and draws over none", "app: no connection, and it comes back",
                 "app: started without a connection, the page comes when the server does",
                 "drawing again: what you type stays, the box in hand is not moved, another box starts empty",
                 "drawing again: a box follows the page until you type, and again once you agree with it")


if __name__ == "__main__":
    unittest.main()
