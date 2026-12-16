"""hooks/agy_gate.py: the write gate for Gemini (agy) runs (NEXT-PLAN 6.9, review 2026-12-16)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hooks"))

import agy_gate  # noqa: E402

ITEM = "C:\\Projects\\_claude\\lab\\idea"
STATE = {"mode": "open", "writable": [ITEM + "\\PROGRESS.md", ITEM + "\\app\\*"],
         "wrap_up_writable": [ITEM + "\\PROGRESS.md"], "protected": [ITEM + "\\PROPOSAL.md"],
         "wrap_up_message": "Stop now.", "network": False}


def ev(name, **args):
    return {"hookEventName": "PreToolUse", "toolCall": {"name": name, "args": args}}


class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.gate_file = Path(self.tmp.name) / "gate.json"
        self.write_state(STATE)
        self.env = {"IDLE_RUNNER": "1", "IDLE_RUNNER_GATE": str(self.gate_file)}

    def tearDown(self):
        self.tmp.cleanup()

    def write_state(self, state):
        self.gate_file.write_text(json.dumps(state), encoding="utf-8")

    def denied(self, event, env=None):
        out = agy_gate.decide(event, self.env if env is None else env)
        return out is not None and out["decision"] == "deny"

    def test_silent_outside_a_run(self):
        """The user's Antigravity and the council never see this hook act."""
        self.assertIsNone(agy_gate.decide(ev("write_file", Path="C:\\anything.txt"), {}))
        self.assertIsNone(agy_gate.decide(ev("browser_subagent"), {}))

    def test_writes_only_to_the_list(self):
        self.assertFalse(self.denied(ev("write_file", Path=ITEM + "\\PROGRESS.md", Content="x")))
        self.assertFalse(self.denied(ev("edit_file", Path=ITEM + "\\app\\main.py")))
        self.assertTrue(self.denied(ev("edit_file", Path=ITEM + "\\PLAN.md")))
        self.assertTrue(self.denied(ev("write_file", Path="C:\\Projects\\_claude\\runner\\x.py")))
        self.assertTrue(self.denied(ev("write_file", Path=ITEM + "\\PROPOSAL.md")))           # protected

    def test_hostile_paths(self):
        for p in (ITEM + "\\app\\..\\PLAN.md", ITEM + "\\..\\other\\PROGRESS.md", "..\\..\\x",
                  "/mnt/c/Projects/_claude/state/x.json", ITEM.upper() + "\\PROPOSAL.MD"):
            self.assertTrue(self.denied(ev("write_file", Path=p)), p)
        # The same allowed file, named as Ubuntu or with other case, is still allowed
        self.assertFalse(self.denied(ev("write_file", Path="/mnt/c/projects/_claude/lab/idea/PROGRESS.md")))

    def test_agy_double_encoded_path(self):
        self.assertFalse(self.denied(ev("edit_file", Path=json.dumps(ITEM + "\\PROGRESS.md"))))
        self.assertTrue(self.denied(ev("edit_file", Path=json.dumps(ITEM + "\\PLAN.md"))))

    def test_a_write_naming_no_file_is_refused(self):
        self.assertTrue(self.denied(ev("write_file", Content="x")))
        self.assertTrue(self.denied(ev("delete_everything_tool", Target="x")))    # unknown write-ish tool

    def test_never_tools(self):
        for name in ("browser_subagent", "invoke_subagent", "search_web", "generate_image", "mcp_call"):
            self.assertTrue(self.denied(ev(name)), name)

    def test_web_only_with_the_internet_rule(self):
        self.assertTrue(self.denied(ev("read_url_content", Url="https://pypi.org")))
        self.write_state({**STATE, "network": True})
        self.assertFalse(self.denied(ev("read_url_content", Url="https://pypi.org")))

    def test_commands_only_with_a_shell(self):
        self.assertTrue(self.denied(ev("run_command", CommandLine="pytest")))
        self.write_state({**STATE, "shell": "sandboxed"})
        self.assertFalse(self.denied(ev("run_command", CommandLine="pytest")))

    def test_wrap_up(self):
        self.write_state({**STATE, "mode": "wrap_up", "shell": "sandboxed"})
        self.assertFalse(self.denied(ev("write_file", Path=ITEM + "\\PROGRESS.md")))
        self.assertTrue(self.denied(ev("edit_file", Path=ITEM + "\\app\\main.py")))
        self.assertTrue(self.denied(ev("run_command", CommandLine="pytest")))
        self.assertFalse(self.denied(ev("read_file", Path=ITEM + "\\PLAN.md")))

    def test_fails_closed_without_a_gate_file(self):
        env = {"IDLE_RUNNER": "1", "IDLE_RUNNER_GATE": str(Path(self.tmp.name) / "missing.json")}
        self.assertFalse(self.denied(ev("read_file", Path=ITEM + "\\PLAN.md"), env))
        self.assertTrue(self.denied(ev("write_file", Path=ITEM + "\\PROGRESS.md"), env))
        self.assertTrue(self.denied(ev("run_command", CommandLine="dir"), env))
        self.gate_file.write_text("not json", encoding="utf-8")
        self.assertTrue(self.denied(ev("write_file", Path=ITEM + "\\PROGRESS.md")))

    def test_install_keeps_other_hooks(self):
        hooks = Path(self.tmp.name) / "config" / "hooks.json"
        hooks.parent.mkdir()
        order11 = {"order11": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": "x"}]}]}}
        hooks.write_text(json.dumps(order11), encoding="utf-8")
        self.assertTrue(agy_gate.install(hooks, "python"))
        self.assertFalse(agy_gate.install(hooks, "python"))                  # once only
        data = json.loads(hooks.read_text(encoding="utf-8"))
        self.assertEqual(data["order11"], order11["order11"])
        self.assertTrue(agy_gate.installed(hooks.read_text(encoding="utf-8")))
        self.assertFalse(agy_gate.installed(json.dumps(order11)))
        fresh = Path(self.tmp.name) / "new" / "hooks.json"                   # no file yet
        self.assertTrue(agy_gate.install(fresh, "python"))
        self.assertTrue(agy_gate.installed(fresh.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
