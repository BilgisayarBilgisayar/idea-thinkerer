"""gemini_run.py: the Gemini twin of claude_run (NEXT-PLAN 6.5). Never calls real agy."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import claude_run  # noqa: E402
import gemini  # noqa: E402
import gemini_run  # noqa: E402
from config import DEFAULTS  # noqa: E402

GOOD_LOG = (
    "I1215 10:00:00.001 1 cli_setting_manager.go:107] CLI settings initialized: "
    "permissions=&{Allow:[] Deny:[read_file(C:\\Temp)] Ask:[] V2Migrated:false}, "
    "toolPermission=proceed-in-sandbox\n"
    "I1215 10:00:00.002 1 session.go:91] Print mode: enabling terminal sandbox for this session\n"
    "I1215 10:00:00.003 1 printmode.go:970] Print mode: applying agent mode accept-edits\n"
    "I1215 10:00:00.004 1 manager.go:2106] SetCycleMode called: accept-edits\n"
)

FAKE_AGY = r"""
import json, os, sys, time
args = sys.argv[1:]
log_file = args[args.index("--log-file") + 1] if "--log-file" in args else None
mode = os.environ.get("FAKE_AGY_MODE", "ok")
raw = sys.stdin.read()
if log_file:
    with open(log_file, "w", encoding="utf-8") as f:
        if mode == "no_sandbox":
            f.write("I1215 cli_setting_manager.go:107] CLI settings initialized: permissions=&{Deny:[x]}, toolPermission=proceed-in-sandbox\n")
            f.write("I1215 printmode.go:970] Print mode: applying agent mode accept-edits\n")
        else:
            f.write(os.environ["FAKE_AGY_LOG"])
def emit(ev):
    print(json.dumps(ev), flush=True)
emit({"event": "init", "conversation_id": "conv-123", "init": {"model": "gemini-4-neon-high", "cwd": os.getcwd()}})
if mode == "slow":
    time.sleep(10)
emit({"event": "step_update", "step_update": {"step_index": 1, "state": "DONE", "step_type": "agent_response",
      "usage": {"input_tokens": 1000, "output_tokens": 100, "thinking_tokens": 50, "cache_read_tokens": 500}}})
emit({"event": "step_update", "step_update": {"step_index": 2, "state": "ACTIVE", "step_type": "tool",
      "tool_name": "run_command", "tool_info": {"name": "run_command", "parameters": {"CommandLine": "pytest -q"}}}})
emit({"event": "step_update", "step_update": {"step_index": 2, "state": "DONE", "step_type": "tool",
      "tool_name": "run_command", "tool_info": {"name": "run_command", "parameters": {"CommandLine": "pytest -q"}}}})
res = {"conversation_id": "conv-123", "status": "SUCCESS", "response": "Done.",
       "usage": {"input_tokens": 10000, "output_tokens": 500, "thinking_tokens": 200, "cache_read_tokens": 4000}}
if mode == "denied":
    res["response"] = ""
    res["denied_actions"] = [{"action": "read_file", "display_name": "Read"}]
elif mode == "empty":
    res["response"] = "   "
elif mode == "write_outside":
    open("PROPOSAL.md", "w").write("changed by agy")
elif mode == "write_allowed":
    open("PROGRESS.md", "w").write("progress")
emit({"event": "result", "result": res})
"""


def make_spec(cwd: Path, shell: bool = False) -> claude_run.RunSpec:
    return claude_run.RunSpec(
        kind="execute", prompt="Build step 01.", cwd=cwd, tools=["Read", "Write"],
        model="gemini-4-neon-high", effort="high", writable=[str(cwd / "PROGRESS.md")],
        wrap_up_writable=[str(cwd / "PROGRESS.md")], wrap_up_message="Stop now.",
        deny=["Read(//c/secret/raw/**)", "Bash(git push:*)"],
        protected=[str(cwd / "PROPOSAL.md"), str(cwd / ".council" / "*")],
        shell=shell, network={"allowedDomains": ["pypi.org"]} if shell else {},
    )


class SettingsAndSafetyTests(unittest.TestCase):
    def test_run_settings_has_findings14_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            s = gemini_run.run_settings(make_spec(cwd, shell=False))
            self.assertTrue(s["enableTerminalSandbox"])
            self.assertEqual(s["toolPermission"], "proceed-in-sandbox")
            self.assertFalse(s["allowNonWorkspaceAccess"])
            deny = s["permissions"]["deny"]
            self.assertIn(gemini_run.temp_deny(False)[0], deny)
            self.assertIn("read_file(C:\\secret\\raw)", deny)
            self.assertIn("command(git push)", deny)
            self.assertIn(f"write_file({(cwd / 'PROPOSAL.md').resolve()})", deny)
            self.assertIn("command(*)", deny)
            self.assertIn("unsandboxed(*)", deny)
            self.assertIn("mcp(*)", deny)

            s_shell = gemini_run.run_settings(make_spec(cwd, shell=True))
            self.assertNotIn("command(*)", s_shell["permissions"]["deny"])
            self.assertIn("read_url(pypi.org)", s_shell["permissions"]["allow"])

    def test_assert_safe_command_refuses_unsafe_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            spec = make_spec(cwd)
            settings = gemini_run.run_settings(spec)
            good = gemini_run.command("agy.exe", spec, cwd / "a.log", DEFAULTS, settings)
            gemini_run.assert_safe_command(good, settings)

            for bad in (
                [x for x in good if x != "--sandbox"],
                [*good, "--dangerously-skip-permissions"],
                [*good, "--mode=auto"],
                [x if x != "accept-edits" else "auto" for x in good],
            ):
                with self.assertRaises(RuntimeError):
                    gemini_run.assert_safe_command(bad, settings)

            bad_settings = {**settings, "toolPermission": "auto"}
            with self.assertRaises(RuntimeError):
                gemini_run.assert_safe_command(good, bad_settings)

    def test_check_agy_log(self):
        self.assertEqual(gemini_run.check_agy_log(GOOD_LOG), [])
        self.assertTrue(gemini_run.check_agy_log(GOOD_LOG.replace("enabling terminal sandbox", "nope")))
        self.assertTrue(gemini_run.check_agy_log(GOOD_LOG.replace("accept-edits", "auto")))
        self.assertTrue(gemini_run.check_agy_log(GOOD_LOG + "\npermissions=<nil>\n"))

    def test_workspace_must_be_the_runs_own_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp) / "lab" / "idea"
            spec = make_spec(cwd)
            spec.add_dirs = [Path(tmp) / "code"]
            line = "I1216 x] workspaceDirs=[{}] appDataDir=y"
            self.assertIsNone(gemini_run.workspace_problem("no line yet", spec))
            self.assertIsNone(gemini_run.workspace_problem(line.format(f"{cwd} {Path(tmp) / 'code'}"), spec))
            self.assertIsNone(gemini_run.workspace_problem(line.format(str(cwd).upper() + "\\"), spec))
            self.assertIn("as its workspace", gemini_run.workspace_problem(line.format(tmp), spec))
            self.assertIn("as its workspace", gemini_run.workspace_problem(line.format(f"{cwd} C:\\"), spec))

    def test_outside_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            spec = make_spec(cwd)
            (cwd / "PROPOSAL.md").write_text("a", encoding="utf-8")
            (cwd / "keep.txt").write_text("a", encoding="utf-8")
            (cwd / ".git").mkdir()
            before = gemini_run.snapshot([cwd])
            (cwd / "PROGRESS.md").write_text("ok", encoding="utf-8")         # on the list
            (cwd / "PROPOSAL.md").write_text("bigger", encoding="utf-8")     # protected
            (cwd / "keep.txt").unlink()                                      # deleted
            (cwd / "new.py").write_text("x", encoding="utf-8")               # created
            (cwd / ".git" / "index").write_text("x", encoding="utf-8")       # tool folder: skipped
            got = [Path(p).name for p in gemini_run.outside_changes(before, gemini_run.snapshot([cwd]), spec)]
            self.assertEqual(sorted(got), ["PROPOSAL.md", "keep.txt", "new.py"])

    def test_browser_is_denied(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("execute_url(*)", gemini_run.run_settings(make_spec(Path(tmp)))["permissions"]["deny"])


class RunTests(unittest.TestCase):
    def _run_fake(self, mode: str, shell: bool = True, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cwd, logs, state = root / "work", root / "logs", root / "state"
            cwd.mkdir()
            logs.mkdir()
            state.mkdir()
            script = root / "fake_agy.py"
            script.write_text(FAKE_AGY, encoding="utf-8")
            spec = make_spec(cwd, shell=shell)

            real_command = gemini_run.command

            def fake_cmd(agy, sp, agy_log, cfg, settings, ubuntu=None, settings_path=gemini_run.SETTINGS_FILE):
                real = real_command(agy, sp, agy_log, cfg, settings, ubuntu, settings_path)
                return [sys.executable, str(script), *real[1:]]

            env_patch = {"FAKE_AGY_MODE": mode, "FAKE_AGY_LOG": GOOD_LOG}
            self.hooks_file = state / "hooks.json"
            with mock.patch.object(gemini_run, "LOGS", logs), \
                 mock.patch.object(gemini_run, "SETTINGS_FILE", state / "agy-settings.json"), \
                 mock.patch.object(gemini_run, "GATE_FILE", state / "agy-gate.json"), \
                 mock.patch.object(gemini_run, "HOOKS_FILE", self.hooks_file), \
                 mock.patch.object(claude_run, "CURRENT", state / "current_run.json"), \
                 mock.patch.object(claude_run, "PAUSE", state / "PAUSE"), \
                 mock.patch.object(gemini, "find_agy", return_value="agy.exe"), \
                 mock.patch.object(gemini_run, "command", side_effect=fake_cmd), \
                 mock.patch.dict("os.environ", env_patch):
                res = gemini_run.run(spec, DEFAULTS, **kwargs)
            self.hooks_text = self.hooks_file.read_text(encoding="utf-8") if self.hooks_file.exists() else ""
            return res

    def test_ok_run_verifies_sandbox_and_prices_cost(self):
        before = {"five_hour": {"started": True, "used": 10.0}}
        after = {"five_hour": {"started": True, "used": 12.5}}
        res = self._run_fake("ok", shell=True, before=before, read_quota=lambda: after)
        self.assertEqual(res.stop, "finished")
        self.assertTrue(res.sandbox_enabled)
        self.assertEqual(res.reply, "Done.")
        self.assertEqual(res.session_id, "conv-123")
        self.assertEqual(res.usage_before, 10.0)
        self.assertEqual(res.usage_after, 12.5)
        self.assertEqual(res.commands, [{"cmd": "pytest -q", "ok": True}])
        expected = gemini.call_cost({"input_tokens": 10000, "output_tokens": 500,
                                     "thinking_tokens": 200, "cache_read_tokens": 4000},
                                    "gemini-4-neon-high")
        self.assertAlmostEqual(res.cost_usd, expected)

    def test_no_sandbox_in_log_fails_run(self):
        res = self._run_fake("no_sandbox")
        self.assertFalse(res.sandbox_enabled)
        self.assertTrue(res.stop.startswith("killed: " + gemini_run.NO_SANDBOX))

    def test_denied_actions_fails_even_with_exit_zero(self):
        res = self._run_fake("denied")
        self.assertEqual(res.exit_code, 0)
        self.assertTrue(res.stop.startswith("error: agy refused an action"))
        self.assertEqual(len(res.denials), 1)

    def test_empty_response_fails_even_with_exit_zero(self):
        res = self._run_fake("empty")
        self.assertEqual(res.exit_code, 0)
        self.assertEqual(res.stop, "error: agy returned an empty response")

    def test_wrap_up_and_kill_timers(self):
        res = self._run_fake("slow", test_wrap_after=0.1)
        self.assertTrue(res.stop.startswith("wrap-up: test:"))
        res2 = self._run_fake("slow", test_kill_after=0.1)
        self.assertTrue(res2.stop.startswith("killed: test:"))

    def test_missing_agy_returns_unreached(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(gemini, "find_agy", return_value=None):
            res = gemini_run.run(make_spec(Path(tmp)), DEFAULTS)
            self.assertTrue(res.stop.startswith(gemini_run.UNREACHED))

    def test_a_write_outside_the_list_fails_the_run(self):
        """6.9: the second check after the gate. PROPOSAL.md is protected and not on the list."""
        res = self._run_fake("write_outside")
        self.assertTrue(res.stop.startswith(gemini_run.WROTE_OUTSIDE), res.stop)
        self.assertIn("PROPOSAL.md", res.stop)
        self.assertTrue(gemini_run.is_failure(res.stop))
        self.assertEqual(self._run_fake("write_allowed").stop, "finished")

    def test_the_gate_hook_is_installed_before_the_run(self):
        self._run_fake("ok")
        self.assertTrue(gemini_run.agy_gate.installed(self.hooks_text))

    def test_no_run_without_the_runner_mark(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(gemini, "find_agy", return_value="agy.exe"), \
             mock.patch.object(gemini_run, "child_env", return_value={}):
            with self.assertRaises(RuntimeError):
                gemini_run.run(make_spec(Path(tmp)), DEFAULTS)

    def test_wraps_up_at_the_five_hour_limit(self):
        with mock.patch.object(gemini_run, "QUOTA_CHECK_EVERY", 0):
            res = self._run_fake("slow", read_quota=lambda: {"five_hour": {"started": True, "used": 91.0}},
                                 five_cap=90)
        self.assertTrue(res.stop.startswith("wrap-up: Gemini's 5-hour usage reached 91%"), res.stop)
        self.assertFalse(gemini_run.is_failure(res.stop))

    def test_which_stops_count_as_a_try(self):
        """Review 2026-12-16: agy's own failures count, or a final check refused every time would
        run every pass; quota and the network don't."""
        for stop in ("error: agy refused an action (write_file)", "error: agy returned an empty response",
                     "error: agy ended with exit 3: boom", "killed: " + gemini_run.NO_SANDBOX + " (x)"):
            self.assertTrue(gemini_run.is_failure(stop), stop)
        for stop in ("finished", "wrap-up: 5-hour cap", gemini_run.UNREACHED, gemini_run.DISCONNECTED + ": x",
                     "error: agy ended with RESOURCE_EXHAUSTED: quota exceeded"):
            self.assertFalse(gemini_run.is_failure(stop), stop)


if __name__ == "__main__":
    unittest.main()
