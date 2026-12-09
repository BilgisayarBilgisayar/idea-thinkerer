"""SANDBOX-PLAN.md part 2: build steps inside Ubuntu's sandbox. Paths, readiness, the run's command
line and settings, the gate for Ubuntu paths and sandboxed commands, and installed packages kept out
of the copy's history. Nothing here starts Ubuntu or Claude (phase0\\t10 does that)."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "hooks"))

import claude_run                                              # noqa: E402
import gate                                                    # noqa: E402
import idle_runner                                             # noqa: E402
import lab                                                     # noqa: E402
import wsl                                                     # noqa: E402
from config import DEFAULTS                                    # noqa: E402

READY = {"ready": True, "why": "", "distro": "Ubuntu-24.04", "home": "/home/u",
         "claude": "/home/u/.local/bin/claude"}
CHECK_OK = "home=/home/u\nclaude=yes\nbwrap=yes\nsocat=yes\npython3=yes\nlogin=1000\n"


class PathTests(unittest.TestCase):
    def test_windows_and_ubuntu_paths(self):
        self.assertEqual(wsl.to_linux(r"C:\Projects\_claude\lab\a"), "/mnt/c/Projects/_claude/lab/a")
        self.assertEqual(wsl.to_linux("D:/x"), "/mnt/d/x")
        self.assertEqual(wsl.to_linux("C:"), "/mnt/c")
        self.assertEqual(wsl.to_linux("/home/u"), "/home/u")
        self.assertEqual(wsl.to_windows("/mnt/c/Projects/x"), r"C:\Projects\x")
        self.assertEqual(wsl.to_windows("/home/u"), "/home/u")

    def test_the_two_internet_rules(self):
        self.assertEqual(wsl.network_for(None), {"allowedDomains": ["*"]})
        strict = wsl.network_for("strict")
        self.assertTrue(strict["strictAllowlist"])
        self.assertIn("pypi.org", strict["allowedDomains"])
        self.assertNotIn("*", strict["allowedDomains"])


class ReadinessTests(unittest.TestCase):
    def verdict(self, text, last=None):
        return wsl.verdict(wsl.parse_check(text), last)

    def test_ready(self):
        self.assertEqual(self.verdict(CHECK_OK), (True, ""))

    def test_what_is_missing(self):
        self.assertEqual(self.verdict(""), (False, "Ubuntu didn't start"))
        self.assertIn("isn't installed", self.verdict(CHECK_OK.replace("claude=yes\n", ""))[1])
        self.assertIn("bubblewrap", self.verdict(CHECK_OK.replace("bwrap=yes\n", ""))[1])
        self.assertIn("python3", self.verdict(CHECK_OK.replace("python3=yes\n", ""))[1])
        self.assertIn("isn't logged in", self.verdict(CHECK_OK.replace("login=1000\n", ""))[1])

    def test_an_expired_login_counts_until_you_log_in_again(self):
        self.assertEqual(self.verdict(CHECK_OK, {"login_failed": 2000}),
                         (False, "Claude Code's login in Ubuntu has expired"))
        self.assertEqual(self.verdict(CHECK_OK.replace("login=1000", "login=3000"), {"login_failed": 2000}),
                         (True, ""))

    def test_a_logged_out_run_is_recognised(self):
        self.assertTrue(claude_run.logged_out(1, {"is_error": True, "result": "Invalid API key · Please run /login"}, ""))
        self.assertTrue(claude_run.logged_out(1, {}, "OAuth token has expired"))
        self.assertFalse(claude_run.logged_out(0, {"result": "please run /login"}, ""))   # a run that worked
        self.assertFalse(claude_run.logged_out(1, {"is_error": True, "result": "rate limited"}, ""))


class CommandTests(unittest.TestCase):
    def spec(self, **kw):
        base = dict(kind="execute", prompt="p", cwd=Path(r"C:\Projects\_claude\lab\a"), tools=["Read", "Bash"],
                    model="sonnet", effort="high", writable=[], wrap_up_writable=[], wrap_up_message="stop",
                    protected=[r"C:\Projects\_claude\lab\a\item.json", r"C:\Projects\_claude\lab\a\patches\*",
                               r"C:\Projects\_claude\lab\a\app\.git\*", r"C:\Projects\_claude\lab\a\GUIDE-CHANGE.md"])
        base.update(kw)
        return claude_run.RunSpec(**base)

    def test_a_run_in_ubuntu_starts_through_wsl_with_ubuntu_paths(self):
        cmd = claude_run.command(None, self.spec(ubuntu=True, add_dirs=[Path(r"C:\x")]), READY)
        self.assertEqual(cmd[:7], ["wsl.exe", "-d", "Ubuntu-24.04", "--cd", "/mnt/c/Projects/_claude/lab/a",
                                   "-e", "/home/u/.local/bin/claude"])
        self.assertEqual(cmd[cmd.index("--settings") + 1], "/mnt/c/Projects/_claude/state/run-settings.json")
        self.assertEqual(cmd[cmd.index("--add-dir") + 1], "/mnt/c/x")
        self.assertIn("--restricted", cmd)

    def test_a_windows_run_is_unchanged(self):
        cmd = claude_run.command(r"C:\claude.exe", self.spec())
        self.assertEqual(cmd[:2], [r"C:\claude.exe", "-p"])
        self.assertIn(str(claude_run.SETTINGS_FILE), cmd)

    def test_the_settings_of_a_run_in_ubuntu(self):
        s = claude_run.run_settings(self.spec(ubuntu=True, network=wsl.NETWORK_OPEN))
        hook = s["hooks"]["PreToolUse"][0]["hooks"][0]
        self.assertEqual(hook["command"], "python3")
        self.assertEqual(hook["args"], ["/mnt/c/Projects/_claude/runner/hooks/gate.py",
                                        "/mnt/c/Projects/_claude/state/gate.json"])
        sb = s["sandbox"]
        self.assertEqual((sb["enabled"], sb["failIfUnavailable"], sb["allowUnsandboxedCommands"]), (True, True, False))
        self.assertEqual(sb["network"], wsl.NETWORK_OPEN)
        self.assertEqual(sb["filesystem"]["denyWrite"], [
            "/mnt/c/Projects/_claude/lab/a/item.json", "/mnt/c/Projects/_claude/lab/a/patches",
            "/mnt/c/Projects/_claude/lab/a/app/.git", "/mnt/c/Projects/_claude/lab/a/GUIDE-CHANGE.md"])
        self.assertTrue(s["permissions"]["blockReadsOutsideWorkingDirectories"])
        self.assertTrue(s["permissions"]["blockWritesOutsideWorkingDirectories"])

    def test_no_network_rule_means_no_internet(self):
        sb = claude_run.run_settings(self.spec(ubuntu=True))["sandbox"]
        self.assertEqual(sb["network"], {"allowedDomains": [], "strictAllowlist": True})

    def test_a_windows_run_has_no_sandbox_settings(self):
        s = claude_run.run_settings(self.spec())
        self.assertNotIn("sandbox", s)
        self.assertNotIn("blockReadsOutsideWorkingDirectories", s["permissions"])
        self.assertTrue(s["hooks"]["PreToolUse"][0]["hooks"][0]["command"].lower().endswith(".exe"))

    def test_base_conversations_are_found_on_both_sides(self):
        self.assertTrue(claude_run.is_idle_folder("C--Projects--claude-lab-a"))
        self.assertTrue(claude_run.is_idle_folder("-mnt-c-Projects--claude-lab-a"))
        self.assertFalse(claude_run.is_idle_folder("C--Users-me"))
        self.assertEqual(wsl.transcripts_root(READY),
                         Path(r"\\wsl.localhost\Ubuntu-24.04\home\u\.claude\projects"))
        self.assertIsNone(wsl.transcripts_root({}))


class GateTests(unittest.TestCase):
    STATE = {"mode": "open", "writable": [r"C:\Projects\_claude\lab\a\*"],
             "protected": [r"C:\Projects\_claude\lab\a\item.json", r"C:\Projects\_claude\lab\a\patches\*"],
             "wrap_up_writable": [r"C:\Projects\_claude\lab\a\PROGRESS.md"], "shell_allow": []}

    def test_ubuntu_paths_meet_the_windows_rules(self):
        st = self.STATE
        self.assertIsNone(gate.check(st, "Write", {"file_path": "/mnt/c/Projects/_claude/lab/a/app/x.py"}))
        self.assertIsNone(gate.check(st, "Write", {"file_path": "/mnt/c/projects/_CLAUDE/lab/a/app/x.py"}))
        self.assertIn("managed by the runner",
                      gate.check(st, "Write", {"file_path": "/mnt/c/Projects/_claude/lab/a/item.json"}))
        self.assertIn("managed by the runner",
                      gate.check(st, "Edit", {"file_path": "/mnt/c/Projects/_claude/lab/a/app/../patches/all.patch"}))
        self.assertIn("may only write",
                      gate.check(st, "Write", {"file_path": "/mnt/c/Projects/_claude/lab/b/x"}))
        self.assertIn("may only write", gate.check(st, "Write", {"file_path": "/home/u/.bashrc"}))

    def test_commands_only_for_runs_in_the_sandbox(self):
        self.assertIn("no shell", gate.check(self.STATE, "Bash", {"command": "pytest"}))
        boxed = dict(self.STATE, shell="sandboxed")
        self.assertIsNone(gate.check(boxed, "Bash", {"command": "pip install -r requirements.txt && pytest"}))
        self.assertIn("PowerShell is not available", gate.check(boxed, "PowerShell", {"command": "dir"}))
        self.assertEqual(gate.check(dict(boxed, mode="wrap_up", wrap_up_message="stop now"), "Bash",
                                    {"command": "pytest"}), "stop now")


class StepUbuntuTests(unittest.TestCase):
    def setUp(self):
        self.saved = wsl.status

    def tearDown(self):
        wsl.status = self.saved

    def test_off_until_part_4_unless_a_manual_run_asks(self):
        wsl.status = lambda cfg=None, now=None, fresh=False: READY
        self.assertIsNone(idle_runner.step_ubuntu(DEFAULTS, SimpleNamespace(force=False)))
        self.assertEqual(idle_runner.step_ubuntu(DEFAULTS, SimpleNamespace(force=True, ubuntu=True)), READY)
        on = dict(DEFAULTS, ubuntu={"distro": "Ubuntu-24.04", "build_steps": True})
        self.assertEqual(idle_runner.step_ubuntu(on, SimpleNamespace(force=False)), READY)

    def test_not_ready_means_windows_without_commands(self):
        wsl.status = lambda cfg=None, now=None, fresh=False: {"ready": False, "why": "x"}
        on = dict(DEFAULTS, ubuntu={"distro": "Ubuntu-24.04", "build_steps": True})
        self.assertIsNone(idle_runner.step_ubuntu(on, SimpleNamespace(force=False)))

    def test_needs_you_says_why_only_while_build_steps_are_on(self):
        on = dict(DEFAULTS, ubuntu={"distro": "Ubuntu-24.04", "build_steps": True})
        expired = {"ready": False, "why": "Claude Code's login in Ubuntu has expired"}
        self.assertIsNone(idle_runner.ubuntu_problem(DEFAULTS, expired))
        self.assertIsNone(idle_runner.ubuntu_problem(on, READY))
        text = idle_runner.ubuntu_problem(on, expired)
        self.assertIn("without commands", text)
        self.assertIn("type `claude`", text)


class PackageExcludeTests(unittest.TestCase):
    def test_installed_packages_never_reach_the_history_or_the_patches(self):
        tmp = Path(tempfile.mkdtemp(prefix="exclude-"))
        try:
            proposal = tmp / "a.md"
            proposal.write_text("# A\nStatus: APPROVED\n\n## Where it lives\nnew app\n", encoding="utf-8")
            lab.setup_item("a", proposal, {}, lab=tmp / "lab")
            work = tmp / "lab" / "a" / "app"
            (work / "main.py").write_text("print(1)\n", encoding="utf-8")
            for junk in (".venv/lib/x.py", "node_modules/pkg/index.js", "__pycache__/main.cpython-312.pyc"):
                (work / junk).parent.mkdir(parents=True, exist_ok=True)
                (work / junk).write_text("x", encoding="utf-8")
            self.assertTrue(lab.commit(work, "step"))
            tracked = lab.git(work, "ls-files").stdout.decode().split()
            self.assertEqual(tracked, ["main.py"])
            lab.commit(work, "again")                                    # the list is written once
            exclude = (work / ".git" / "info" / "exclude").read_text(encoding="utf-8")
            self.assertEqual(exclude.count(lab.EXCLUDE_MARK), 1)
            self.assertNotIn("node_modules", (work / ".gitignore").read_text() if (work / ".gitignore").exists() else "")
        finally:
            subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", str(tmp)], capture_output=True)


if __name__ == "__main__":
    unittest.main()
