"""The conversation's order (conversation.py; the user's report of 2026-12-16: a wish sent after the guide
book was approved showed above the approval)."""
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import conversation  # noqa: E402
import lab  # noqa: E402
from conversation import Message  # noqa: E402


def at(hm: str) -> float:
    return time.mktime(time.strptime(f"2026-12-16 {hm}", "%Y-%m-%d %H:%M"))


class OrderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="convtest-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_a_wish_after_the_approval_shows_after_it(self):
        change = self.tmp / "CHANGE.md"
        change.write_text("# Your change\n\n## Your wish (2026-12-16 21:24)\n\nA better title.\n", encoding="utf-8")
        msgs = conversation.discussion(change)
        self.assertEqual(msgs[0].at, at("21:24"))
        ok = Message("you", "2026-12-16", "guide_ok", "**Approved the guide book.**", at=at("19:39"))
        plan = Message("claude", "2026-12-16", "plan", "Planned it.", at=at("17:00"))
        built = Message("claude", "2026-12-16", "built", "Built step 01.")          # a day only: keeps its place
        shown = [m.kind for m in conversation.in_order([*msgs, built, ok, plan])]
        self.assertEqual(shown, ["plan", "guide_ok", "change", "built"])

    def test_claudes_answer_follows_the_wish_it_answers(self):
        change = self.tmp / "CHANGE.md"
        change.write_text("# Your change\n\n## Your wish (2026-12-16 21:24)\n\nA better title.\n\n"
                          "## My answer (2026-12-16)\nWhat I understood: a new title.\n\nOutcome: asks\n", encoding="utf-8")
        wish, answer = conversation.discussion(change)
        self.assertGreater(answer.at, wish.at)
        old = self.tmp / "old.md"                                       # written before times were kept
        old.write_text("# Your change\n\n## Your wish (2026-12-10)\n\nx\n\n## My answer (2026-12-10)\ny\n",
                       encoding="utf-8")
        self.assertEqual([m.at for m in conversation.discussion(old)], [0.0, 0.0])

    def test_your_part_is_written_with_its_time(self):
        item = self.tmp / "item"
        item.mkdir()
        today = time.strftime("%Y-%m-%d")
        lab.wish(item, "A better title.", [], today)
        text = (item / lab.CHANGE).read_text(encoding="utf-8")
        self.assertRegex(text, rf"## Your wish \({today} \d\d:\d\d\)")
        lab.wish(item, "And shorter.", [], "2026-01-01")                # not today: no time is made up
        self.assertIn("## Your wish (2026-01-01)", (item / lab.CHANGE).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
