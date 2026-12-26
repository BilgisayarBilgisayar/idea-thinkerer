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
                 "app: pressed twice, sent once", "app: words written on words that changed meanwhile are said once, not sent",
                 "app: a Windows text that was drawn again under your words is saved once, and stays the new one",
                 "app: a choice made on an older choice is said once, not sent",
                 "app: saved while the page is on its way, the box never shows the words from before",
                 "app: saved, but the page can't be had: the words stay until it can",
                 "app: words added while another's change came in are still said of when the answer isn't drawn",
                 "your words: a box is held against what it shows, not against what it was given",
                 "your words: half a number or date stays, and is told of like any other",
                 "your words: a select whose options say what is chosen",
                 "your words: a radio you ticked stays when the page ticks another one")

    def test_live(self):
        """Z33, U028, U030: the page follows the server, and drawing again changes only what is different."""
        self.ran("app: a live refresh stops no go and draws over none", "app: no connection, and it comes back",
                 "app: an island's move is no new page, for the poll, an action, Back and Forward",
                 "app: an island that moves while the page is on its way stays where it went",
                 "app: Back to where an island was, once the island is gone, is a page again",
                 "app: started without a connection, the page comes when the server does",
                 "drawing again: what you type stays, the box in hand is not moved, another box starts empty",
                 "drawing again: a box follows the page until you type, and again once you agree with it")

    def test_the_map_data_on_the_page(self):
        """M019, M057: the page reads every made-up map's parts, levels and places; no line leads nowhere."""
        self.ran("map: every level of every map has its parts, and no line leads nowhere",
                 "map: an address keeps what else it says, and a place that isn't there is dropped", "map: the camera's numbers stay finite")

    def test_the_cards(self):
        """M018, M021, M022, M040, M043: each part's card has its name, moon and links, and what the page adds last."""
        self.ran("map: every card has its name, its moon and links that stay on the map",
                 "map: what the page adds comes last, its button with its action")

    def test_the_stage(self):
        """M020, M023, M024: a look that isn't there or breaks is the plain one, with every part; keys, Back, forms, broken maps."""
        self.ran("map: a look that is not there is the plain one, with every part of every map",
                 "map: a look that throws later makes way for the plain one", "map: the pan stays out from under the card, and zooms about the middle",
                 "map: keys go up one level at a time, and held keys are the browser's", "map: Back to another tab or page moves nothing",
                 "map: what you haven't saved stands over the map, and Esc works on the slider",
                 "map: no two boxes of a page share an id, and every form says which map it changes",
                 "map: a map that can't be read offers no Save, and what you typed in its text stays")

    def test_the_looks(self):
        """E26, M022, M024, M044: the board's layout, arrows, words, dots and memory, beyond the sealed boards."""
        self.ran("layout: a column that would get too long goes on beside it",
                 "layout: parts nothing is tied to fill the columns there are before new ones start",
                 "layout: outside the board, what only sends in is on the left and the rest on the right",
                 "layout: an id that is a word of JavaScript is only an id",
                 "arrows: one curve when nothing is in the way, a way round when a part is",
                 "arrows: a small step next to an end is straightened", "arrows: the words move off other words and stay off the parts",
                 "arrows: the head for the way back stands at the start, and a pile of parts still gives numbers",
                 "board: words show only when you point once there are more than twelve arrows",
                 "board: long words are cut at thirty characters, the whole of them in a title",
                 "board: a line that goes both ways has two heads and two dots, one of them running back",
                 "board: only what you dragged is remembered, and a part outside is not dragged",
                 "board: the data that came while you held a part is drawn when you let go",
                 "board: a mouse let go outside the map before the drag began holds nothing when it comes back",
                 "board: a click on the wall closes the card, and the click after a drag opens none",
                 "board: a remembered place that is no finite number is none",
                 "board: going inside and out again with motion ends on the board asked for")


if __name__ == "__main__":
    unittest.main()
