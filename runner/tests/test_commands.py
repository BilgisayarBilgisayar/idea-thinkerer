"""Build steps with commands (SPEC.md section 6): what they're told, and what the runner records."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import claude_run  # noqa: E402
import idle_runner  # noqa: E402
import rules  # noqa: E402
import webui  # noqa: E402
from sample_tool import SAMPLE, setUpModule, tearDownModule  # noqa: E402,F401


class PromptTests(unittest.TestCase):
    def test_the_commands_section_replaces_only_the_no_shell_rule(self):
        plain = idle_runner.exec_rules()
        self.assertIn("You have no shell", plain)
        text = idle_runner.exec_rules(idle_runner.commands_rule(rules.effective(None), "app"))
        self.assertNotIn("You have no shell", text)
        self.assertIn("You have **commands**", text)
        for kept in ("You run unattended", "`PROPOSAL.md` is the approved", "Write documents in English.",
                     "Read each file once", "quota is wrapping up"):
            self.assertIn(kept, text)
        self.assertNotIn("{{", text)
        self.assertEqual(len(text.splitlines()), len(plain.splitlines()) - 3
                         + len(idle_runner.commands_rule(rules.effective(None), "app").splitlines()))

    def test_the_internet_and_tools_come_from_the_ideas_rules(self):
        def words(**own):
            return idle_runner.commands_rule(rules.effective(None, {"rules": own}), "repo")
        self.assertIn("Internet: open: any site", words())
        self.assertIn("`repo/.venv`", words())
        self.assertIn("Internet: package downloads only (PyPI and npm). Other sites are refused",
                      words(internet="packages"))
        self.assertIn("Internet: none, plus a.org, b.org. Use what is already installed",
                      words(internet="none", sites=["a.org", "b.org"]))
        self.assertNotIn("Extra tool", words())
        self.assertIn("- Extra tool: MATLAB for Linux, run as `matlab -batch", words(tools=["matlab"]))
        strict = idle_runner.commands_rule(rules.effective({"path": "x", "privacy": "strict"}), "repo")
        self.assertIn("package downloads only", strict)

    def test_the_old_shell_question_is_gone_once_build_steps_are_on(self):
        """STATUS.md and the page asked "allowing a shell is your decision" until build steps got commands."""
        import copy
        import status
        from config import DEFAULTS
        runs = [{"sandbox_enabled": True, "started": 1796893289.0, "kind": "execute", "title": "a step", "ok": True,
                 "stop": "finished", "log": "x.jsonl"}]
        for on, shown in ((False, True), (True, False)):
            cfg = copy.deepcopy(DEFAULTS)
            cfg["ubuntu"]["build_steps"] = on
            text = status.render(cfg, None, None, runs, [], [], {}, {}, [], False)
            self.assertEqual("Allowing a shell in idle runs" in text, shown)

    def test_with_no_tools_installed(self):
        """No tools are installed in Ubuntu now (MATLAB was taken out, FINDINGS test 9): the page, the
        rule check and the guide review say so, and a step is told how to hand over what can't run."""
        from unittest import mock
        self.assertEqual(set(rules.TOOLS), set(SAMPLE))            # only the tests' own sample
        with mock.patch.dict(rules.TOOLS, clear=True):
            eff = rules.effective(None, {"rules": {"tools": ["matlab"]}})
            self.assertEqual(eff.values["tools"], [])
            with self.assertRaisesRegex(rules.RuleError, "No extra tools are installed in Ubuntu now"):
                rules.validate("tools", ["matlab"], eff)
            self.assertIn("No extra tools are installed in Ubuntu now", webui.rule_input("tools", eff, None))
            self.assertIn("The tools: none are installed in Ubuntu now", idle_runner.rule_change_note(eff))
            words = idle_runner.commands_rule(eff, "app")
            self.assertNotIn("Extra tool", words)
            self.assertIn("a program that isn't installed\n  here", words)
            self.assertIn("how the user checks it on Windows", words)

    def test_the_prompt_texts_the_runner_swaps_are_in_the_files(self):
        plan_format = (idle_runner.PROMPTS / "plan_format.md").read_text(encoding="utf-8")
        self.assertIn(idle_runner.CHECKPOINT_UNRUN, plan_format)
        self.assertIn("{{report_checks}}", (idle_runner.PROMPTS / "execute_step.md").read_text(encoding="utf-8"))
        proposals = (idle_runner.PROMPTS / "rules.md").read_text(encoding="utf-8")
        self.assertIn("run commands in a sandbox in Ubuntu", proposals)
        self.assertNotIn("with no\n  shell", proposals)


class CommandRecordTests(unittest.TestCase):
    def log(self, *msgs):
        f = Path(self.tmp.name) / "run.jsonl"
        f.write_text("\n".join(json.dumps({"t": n, "msg": m}) for n, m in enumerate(msgs)) + "\nnot json\n",
                     encoding="utf-8")
        return f

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    @staticmethod
    def use(i, name, **inp):
        return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": i, "name": name, "input": inp}]}}

    @staticmethod
    def result(i, error=False):
        return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": i, "is_error": error,
                                                         "content": "out"}]}}

    def test_the_commands_come_from_the_log(self):
        f = self.log({"type": "system", "subtype": "init"},
                     self.use("a", "Bash", command="python3 -m venv .venv"), self.result("a"),
                     self.use("b", "Read", file_path="x"), self.result("b", error=True),
                     self.use("c", "Bash", command=".venv/bin/python -m pytest -q"), self.result("c", error=True),
                     {"type": "user", "message": {"content": "a plain string"}},
                     self.use("d", "Bash", command="sleep 999"))
        self.assertEqual(claude_run.bash_commands(f), [
            {"cmd": "python3 -m venv .venv", "ok": True},
            {"cmd": ".venv/bin/python -m pytest -q", "ok": False},
            {"cmd": "sleep 999", "ok": None}])
        self.assertEqual(claude_run.bash_commands(Path(self.tmp.name) / "missing.jsonl"), [])

    def test_what_a_run_record_keeps(self):
        self.assertIsNone(claude_run.command_record([]))
        cmds = [{"cmd": f"c{n}", "ok": n % 3 != 0} for n in range(40)] + [{"cmd": "x" * 300, "ok": None}]
        rec = claude_run.command_record(cmds)
        self.assertEqual((rec["ran"], rec["failed"], len(rec["last"])), (41, 14, 30))
        self.assertEqual(rec["last"][-1], {"cmd": "x" * 199 + "…", "ok": None})
        self.assertEqual(rec["last"][0]["cmd"], "c11")


class PageTests(unittest.TestCase):
    def test_the_page_shows_what_ran(self):
        self.assertEqual(webui.commands_text({"ran": 12, "failed": 2}), "12 commands, 2 ended with an error")
        self.assertEqual(webui.commands_text({"ran": 1, "failed": 0}), "1 command")
        self.assertEqual(webui.commands_text(None), "")
        run = {"kind": "execute", "title": "A: x: step 03", "started": 1, "ended": 61, "ok": True,
               "commands": {"ran": 2, "failed": 1, "last": [{"cmd": "pytest -q <b>", "ok": False},
                                                             {"cmd": "pytest -q", "ok": True}]}}
        html = webui.commands_card([run, {"kind": "execute", "title": "A: x: report"}])
        self.assertIn("Commands its last build step ran", html)
        self.assertIn("<code>pytest -q &lt;b&gt;</code>", html)
        self.assertIn('title="ended with an error">✗', html)
        self.assertIn("A · step 03", html)
        self.assertEqual(webui.commands_card([{"kind": "execute"}]), "")
        self.assertIn("2 commands, 1 ended with an error", webui.runs_table([run]))


if __name__ == "__main__":
    unittest.main()
