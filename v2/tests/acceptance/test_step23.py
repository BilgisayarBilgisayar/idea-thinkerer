"""Acceptance tests of step 23 (G3 brief, recipe 1.1): a Claude run's files, and agy's settings.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import sys
import unittest
from pathlib import Path

if not (support.CODE / "steps" / "23-report.md").exists():
    raise unittest.SkipTest("step 23 isn't built yet (no v2\\steps\\23-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import agy, claude, wsl  # noqa: E402
from thinkerer.engine.phases import RunSpec  # noqa: E402

RUN_ID = "20270113-120000-execute"
UBUNTU = {"distro": "Ubuntu-24.04", "claude": "/home/u/.local/bin/claude", "home": "/home/u"}


def context(root):
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings={}, projects={})


def spec(cwd, **kw):
    base = dict(kind="execute", prompt="do it", cwd=cwd, tools=["Read", "Edit", "Bash"], model="sonnet",
                effort="high", writable=[str(cwd / "app" / "*")], wrap_up_writable=[str(cwd / "PROGRESS.md")],
                wrap_up_message="wrap up", deny=["Read(//c/secret/**)", "Bash(curl:*)"],
                protected=[str(cwd / "item.json"), str(cwd / "attachments" / "*"), str(cwd / "design" / "*.png")],
                allow=["Bash(git status)"])
    base.update(kw)
    return RunSpec(**base)


class RunFiles(unittest.TestCase):
    def test_each_run_has_its_own_files(self):
        """Call 8: state\\run-files\\<run_id>\\ holds the run's settings and gate; a second one for the same id fails."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            self.assertEqual(f.folder, ctx.state / "run-files" / RUN_ID)
            self.assertEqual((f.settings, f.gate), (f.folder / "settings.json", f.folder / "gate.json"))
            self.assertTrue(f.folder.is_dir())
            with self.assertRaises(FileExistsError):
                claude.run_files(ctx, RUN_ID)
            claude.remove_run_files(f)
            self.assertFalse(f.folder.exists())

    def test_hooks_run_on_python_not_pythonw(self):
        """A hook needs stdout, so it runs on python.exe beside the interpreter."""
        self.assertEqual(Path(claude.hook_python()).parent, Path(sys.executable).parent)
        self.assertNotIn("pythonw", Path(claude.hook_python()).name.lower())


class Settings(unittest.TestCase):
    def test_a_windows_run(self):
        """R031: the gate hook is v2's hooks\\gate.py with the run's own gate file; v1's rules otherwise."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            s = claude.run_settings(ctx, spec(root / "w"), f)
            hook = s["hooks"]["PreToolUse"][0]
            self.assertEqual(hook["matcher"], "*")
            self.assertEqual(hook["hooks"], [{"type": "command", "command": claude.hook_python(),
                                              "args": [str(support.CODE / "hooks" / "gate.py"), str(f.gate)],
                                              "timeout": 10}])
            self.assertEqual(s["permissions"], {"deny": ["Read(//c/secret/**)", "Bash(curl:*)"],
                                                "allow": ["Bash(git status)"]})
            self.assertIs(s["autoMemoryEnabled"], False)
            self.assertNotIn("sandbox", s)

    def test_a_step_in_ubuntu(self):
        """R006, R032, PLAN 23: Ubuntu's python3 and /mnt paths, the sandbox block, the env file's hook."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            sp = spec(root / "w", ubuntu=True, shell=True, env_file="/mnt/c/w/.build-env/env.sh")
            s = claude.run_settings(ctx, sp, f)
            self.assertEqual(s["hooks"]["PreToolUse"][0]["hooks"][0],
                             {"type": "command", "command": "python3",
                              "args": [wsl.to_linux(support.CODE / "hooks" / "gate.py"), wsl.to_linux(f.gate)],
                              "timeout": 10})
            self.assertIs(s["permissions"]["blockReadsOutsideWorkingDirectories"], True)
            self.assertIs(s["permissions"]["blockWritesOutsideWorkingDirectories"], True)
            self.assertEqual(s["sandbox"], {
                "enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False,
                "autoAllowBashIfSandboxed": True,
                "network": {"allowedDomains": [], "strictAllowlist": True},
                "filesystem": {"denyWrite": claude.sandbox_deny_write(sp.protected)}})
            self.assertEqual(s["hooks"]["SessionStart"], [{"hooks": [claude.env_hook(sp.env_file)]}])
            hook = claude.env_hook(sp.env_file)
            self.assertEqual((hook["command"], hook["args"][-1]), ("sh", ". /mnt/c/w/.build-env/env.sh"))

    def test_protected_paths_as_sandbox_denials(self):
        """A folder's wildcard stands for the folder; other wildcards are left to the gate."""
        self.assertEqual(claude.sandbox_deny_write(["C:\\w\\a\\*", "C:\\w\\b.md", "C:\\w\\design\\*.png"]),
                         ["/mnt/c/w/a", "/mnt/c/w/b.md"])
        self.assertEqual(claude.rule_path("C:\\a\\b"), "//c/a/b")


class CommandLine(unittest.TestCase):
    def test_windows(self):
        """R024, R030: v1's flags; a persisted base keeps its transcript; a copy forks it."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            exe = [sys.executable, "fake_claude.py"]
            cmd = claude.command(exe, spec(root / "w", add_dirs=[root / "x"]), f, None)
            self.assertEqual(cmd, [*exe, "-p", *claude.BASE_FLAGS, "--permission-mode", "acceptEdits",
                                   "--settings", str(f.settings), "--tools", "Read,Edit,Bash", "--model", "sonnet",
                                   "--effort", "high", "--add-dir", str(root / "x")])
            self.assertIn("--no-session-persistence", claude.BASE_FLAGS)
            base = claude.command(exe, spec(root / "w", persist=True), f, None)
            self.assertNotIn("--no-session-persistence", base)
            fork = claude.command(exe, spec(root / "w", resume="abc"), f, None)
            self.assertEqual(fork[-3:], ["--resume", "abc", "--fork-session"])

    def test_ubuntu(self):
        """R029: an Ubuntu run starts through wsl.exe in its folder, with Ubuntu's paths."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            cmd = claude.command([sys.executable], spec(root / "w", ubuntu=True, effort=None), f, UBUNTU)
            self.assertEqual(cmd[:7], ["wsl.exe", "-d", "Ubuntu-24.04", "--cd", wsl.to_linux(root / "w"), "-e",
                                       UBUNTU["claude"]])
            self.assertEqual(cmd[cmd.index("--settings") + 1], wsl.to_linux(f.settings))
            self.assertNotIn("--effort", cmd)

    def test_a_logged_out_run_is_recognised(self):
        """R028: a failed run whose result or stderr asks for a login."""
        self.assertFalse(claude.logged_out(0, {}, ""))
        self.assertTrue(claude.logged_out(1, {"is_error": True, "result": "Please run /login"}, ""))
        self.assertTrue(claude.logged_out(1, {}, "error: OAuth token has expired"))
        self.assertFalse(claude.logged_out(1, {"is_error": True, "result": "the step failed"}, ""))


class AgySettings(unittest.TestCase):
    def test_run_settings_has_findings14_rules(self):
        """R019: the sandbox pinned, no browser, no MCP, the temp folder and protected files denied."""
        with support.temp_root() as root:
            sp = spec(root / "w", shell=False, network={"allowedDomains": ["pypi.org", ""]})
            s = agy.run_settings(sp)
            self.assertEqual((s["enableTerminalSandbox"], s["toolPermission"], s["allowNonWorkspaceAccess"]),
                             (True, "proceed-in-sandbox", False))
            deny = s["permissions"]["deny"]
            for rule in ("unsandboxed(*)", "mcp(*)", "execute_url(*)", "command(*)", "read_file(C:\\secret)",
                         "command(curl)", f"write_file({(root / 'w' / 'item.json').resolve()})",
                         f"write_file({(root / 'w' / 'attachments').resolve()})"):
                self.assertIn(rule, deny)
            self.assertEqual(s["permissions"]["allow"], ["read_url(pypi.org)"])
            self.assertNotIn("command(*)", agy.run_settings(spec(root / "w", shell=True))["permissions"]["deny"])

    def test_the_temp_folder(self):
        """R019: agy's file tool reads the temp folder unless denied, on either side."""
        self.assertEqual(agy.temp_deny(True, Path("C:\\t")), ["read_file(/tmp)", "read_file(/mnt/c/t)"])
        self.assertEqual(agy.temp_deny(False, Path("C:\\t")), [f"read_file({Path('C:/t').resolve()})"])
        self.assertEqual(agy.translate_deny(["Read(//c/a/**)", "Bash(rm:*)", "Edit(x)"], Path("C:\\w"), True),
                         ["read_file(/mnt/c/a)", "command(rm)"])


if __name__ == "__main__":
    unittest.main()
