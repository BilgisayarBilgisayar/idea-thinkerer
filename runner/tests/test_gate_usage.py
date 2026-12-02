"""The PreToolUse gate (paths, shell, wrap-up) and usage-event parsing."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "hooks"))

from gate import check                                  # noqa: E402
from usage import Reading, Window, merge, parse_event   # noqa: E402

STATE = {"mode": "open", "writable": ["C:/Projects/_claude/ideas/proposals/x.md",
                                      "C:\\Projects\\_claude\\ideas\\learned.md"],
         "wrap_up_writable": ["C:/Projects/_claude/ideas/proposals/x.md"],
         "wrap_up_message": "wrap up now"}


class GateTests(unittest.TestCase):
    def test_writes_only_to_listed_paths(self):
        self.assertIsNone(check(STATE, "Write", {"file_path": r"C:\Projects\_claude\ideas\proposals\x.md"}))
        self.assertIsNone(check(STATE, "Edit", {"file_path": "c:/projects/_claude/ideas/learned.md"}))
        self.assertIn("may only write", check(STATE, "Write", {"file_path": r"C:\Projects\_claude\ideas\inbox.md"}))
        self.assertIn("may only write", check(STATE, "Write", {}))

    def test_reading_allowed_shell_denied(self):
        self.assertIsNone(check(STATE, "Read", {"file_path": "anything"}))
        self.assertIn("no shell", check(STATE, "Bash", {"command": "ls"}))
        self.assertIn("no shell", check(STATE, "PowerShell", {"command": "ls"}))

    def test_wrap_up(self):
        s = dict(STATE, mode="wrap_up")
        self.assertIsNone(check(s, "Write", {"file_path": "C:/Projects/_claude/ideas/proposals/x.md"}))
        self.assertEqual(check(s, "Edit", {"file_path": "C:/Projects/_claude/ideas/learned.md"}), "wrap up now")
        self.assertEqual(check(s, "Read", {"file_path": "C:/a"}), "wrap up now")

    def test_fails_closed_without_state(self):
        self.assertIsNone(check(None, "Read", {}))
        self.assertIsNotNone(check(None, "Write", {"file_path": "C:/Projects/_claude/ideas/proposals/x.md"}))


EVENT = {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "unifiedWindows": {
    "five_hour": {"utilization": 0.42, "resetsAt": 1796150400, "status": "allowed"},
    "seven_day": {"utilization": 0.38, "resetsAt": 1796162400, "status": "allowed"}}}}


class UsageTests(unittest.TestCase):
    def test_parse_event(self):
        r = parse_event(EVENT, 100.0, "probe")
        self.assertEqual((r.five_hour.util, r.five_hour.resets_at, r.seven_day.util), (42.0, 1796150400, 38.0))
        self.assertIsNone(parse_event({"type": "assistant"}, 1, ""))
        self.assertIsNone(parse_event({"type": "rate_limit_event", "rate_limit_info": {}}, 1, ""))

    def test_merge_keeps_current_window_the_new_reading_lacks(self):
        old = Reading(Window(40, 5000), Window(30, 9000), 100, "old")
        new = Reading(Window(45, 5000), None, 200, "new")
        m = merge(old, new)
        self.assertEqual((m.five_hour.util, m.seven_day.util, m.at), (45, 30, 200))

    def test_merge_drops_expired_window(self):
        old = Reading(Window(40, 150), Window(30, 150), 100, "old")
        new = Reading(None, Window(31, 9000), 200, "new")
        self.assertIsNone(merge(old, new).five_hour)


if __name__ == "__main__":
    unittest.main()
