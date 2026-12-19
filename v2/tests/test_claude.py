"""A Claude run, the first part: engine\\claude.py (G3 brief, step 23). v1's tests for the settings of a run in Ubuntu and
on Windows, the env hook, the command line and the logged-out test, rebuilt on the per-run files (call 8), plus the brief's
extra cases: a run id that can't leave `run-files`, a second run with the same id, paths with spaces, the gate's keys.
No test starts a process: the command lines are only lists."""
import support  # noqa: F401

import json
import shlex
import sys
import unittest
from pathlib import Path

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import claude, wsl
from thinkerer.engine.phases import RunSpec

RUN_ID = "20270113-120000-execute"
UBUNTU = {"distro": "Ubuntu-24.04", "claude": "/home/u/.local/bin/claude", "home": "/home/u"}


def context(root: Path) -> Context:
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings={}, projects={})


def spec(cwd: Path, **kw: object) -> RunSpec:
    base: dict[str, object] = dict(
        kind="execute", prompt="p", cwd=cwd, tools=["Read", "Bash"], model="sonnet", effort="high", writable=[],
        wrap_up_writable=[], wrap_up_message="stop",
        protected=[str(cwd / "item.json"), str(cwd / "patches" / "*"), str(cwd / "app" / ".git" / "*"),
                   str(cwd / "GUIDE-CHANGE.md"), str(cwd / "design" / "*.png")])
    base.update(kw)
    return RunSpec(**base)  # type: ignore[arg-type]


class Files(unittest.TestCase):
    def test_a_run_id_that_leaves_the_folder_is_refused(self) -> None:
        """R031 (call 8, silent question 2): a name with .. or a path is a ValueError, and nothing is made."""
        with support.temp_root() as root:
            ctx = context(root)
            for bad in ("..", "../x", "a/b", "C:\\x", "", "..\\x", "con"):
                with self.assertRaises(ValueError, msg=bad):
                    claude.run_files(ctx, bad)
            self.assertEqual(list((ctx.state / "run-files").iterdir()), [])

    def test_two_runs_have_two_folders_and_removing_one_keeps_the_other(self) -> None:
        """R031 (call 8): the two lanes never share a file; a folder already gone is fine to remove again."""
        with support.temp_root() as root:
            ctx = context(root)
            a = claude.run_files(ctx, RUN_ID)
            b = claude.run_files(ctx, "20270113-120001-execute")
            self.assertNotEqual(a.folder, b.folder)
            claude.write_run_files(ctx, spec(root / "w"), a)
            claude.remove_run_files(a)
            claude.remove_run_files(a)
            self.assertFalse(a.folder.exists())
            self.assertTrue(b.folder.is_dir())

    def test_the_files_are_written_and_the_gate_is_open(self) -> None:
        """R031, R032: settings.json and gate.json hold what run_settings and gate_state say."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            sp = spec(root / "w", shell=True, shell_allow=["^git status$"], writable=["x"], wrap_up_writable=["y"])
            claude.write_run_files(ctx, sp, f)
            self.assertEqual(json.loads(f.settings.read_text(encoding="utf-8")), claude.run_settings(ctx, sp, f))
            gate = json.loads(f.gate.read_text(encoding="utf-8"))
            self.assertEqual(gate, {"mode": "open", "writable": ["x"], "wrap_up_writable": ["y"],
                                    "protected": sp.protected, "shell_allow": ["^git status$"],
                                    "wrap_up_message": "stop", "shell": "sandboxed"})
            self.assertNotIn("shell", claude.gate_state(spec(root / "w")))

    def test_hook_python_is_python_exe_when_there_is_one(self) -> None:
        """R032: a Windows run's hook is a .exe that has stdout."""
        exe = Path(claude.hook_python())
        self.assertEqual(exe.parent, Path(sys.executable).parent)
        self.assertTrue(exe.exists())


class Settings(unittest.TestCase):
    def test_the_settings_of_a_run_in_ubuntu(self) -> None:
        """R031: v1's test_the_settings_of_a_run_in_ubuntu with the run's own gate file."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            cwd = root / "lab" / "a"
            s = claude.run_settings(ctx, spec(cwd, ubuntu=True, network=wsl.NETWORK_OPEN), f)
            hook = s["hooks"]["PreToolUse"][0]["hooks"][0]
            self.assertEqual(hook["command"], "python3")
            self.assertEqual(hook["args"], [wsl.to_linux(support.CODE / "hooks" / "gate.py"), wsl.to_linux(f.gate)])
            sb = s["sandbox"]
            self.assertEqual((sb["enabled"], sb["failIfUnavailable"], sb["allowUnsandboxedCommands"]),
                             (True, True, False))
            self.assertEqual(sb["network"], wsl.NETWORK_OPEN)
            self.assertEqual(sb["filesystem"]["denyWrite"], [
                wsl.to_linux(cwd / "item.json"), wsl.to_linux(cwd / "patches"), wsl.to_linux(cwd / "app" / ".git"),
                wsl.to_linux(cwd / "GUIDE-CHANGE.md")])
            self.assertTrue(s["permissions"]["blockReadsOutsideWorkingDirectories"])
            self.assertTrue(s["permissions"]["blockWritesOutsideWorkingDirectories"])

    def test_no_network_rule_means_no_internet(self) -> None:
        """R031: an Ubuntu run with no network rule reaches no site."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            sb = claude.run_settings(ctx, spec(root / "w", ubuntu=True), f)["sandbox"]
            self.assertEqual(sb["network"], {"allowedDomains": [], "strictAllowlist": True})

    def test_a_windows_run_has_no_sandbox_settings(self) -> None:
        """R032: no sandbox block, no outside-folder blocks, no SessionStart hook even with an env file; a .exe hook."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            s = claude.run_settings(ctx, spec(root / "w", env_file="/mnt/c/e.sh"), f)
            self.assertNotIn("sandbox", s)
            self.assertNotIn("blockReadsOutsideWorkingDirectories", s["permissions"])
            self.assertNotIn("SessionStart", s["hooks"])
            self.assertTrue(s["hooks"]["PreToolUse"][0]["hooks"][0]["command"].lower().endswith(".exe"))

    def test_the_hook_that_sources_the_env_file(self) -> None:
        """R006: an Ubuntu run with an env file gets a SessionStart hook; without one, none."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            with_env = claude.run_settings(ctx, spec(root / "w", ubuntu=True, env_file="/mnt/c/a b/env.sh"), f)
            self.assertEqual(with_env["hooks"]["SessionStart"], [{"hooks": [claude.env_hook("/mnt/c/a b/env.sh")]}])
            self.assertIn("PreToolUse", with_env["hooks"])
            without = claude.run_settings(ctx, spec(root / "w", ubuntu=True), f)
            self.assertNotIn("SessionStart", without["hooks"])

    def test_the_hook_names_the_script(self) -> None:
        """R006: the hook appends `. '<env.sh>'` to $CLAUDE_ENV_FILE; a path with a quote or a space stays one word."""
        hook = claude.env_hook("/mnt/c/it's here/env.sh")
        self.assertEqual((hook["type"], hook["command"], hook["timeout"]), ("command", "sh", 10))
        self.assertIn("CLAUDE_ENV_FILE", hook["args"][1])
        self.assertEqual(shlex.split(hook["args"][-1]), [".", "/mnt/c/it's here/env.sh"])

    def test_the_rules_come_from_the_spec_and_are_copies(self) -> None:
        """R031, silent question 2: the deny and allow lists are the spec's, and changing the settings leaves the spec alone."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            sp = spec(root / "w", deny=["Read(//c/x/**)"], allow=["Bash(ls)"])
            s = claude.run_settings(ctx, sp, f)
            s["permissions"]["deny"].append("more")
            self.assertEqual(sp.deny, ["Read(//c/x/**)"])
            self.assertEqual(claude.run_settings(ctx, sp, f)["permissions"],
                             {"deny": ["Read(//c/x/**)"], "allow": ["Bash(ls)"]})

    def test_paths_for_rules(self) -> None:
        """R031: the drive letter in lower case after //; a space stays in the path (no shell)."""
        self.assertEqual(claude.rule_path("C:\\a\\b"), "//c/a/b")
        self.assertEqual(claude.rule_path("D:/x y/z"), "//d/x y/z")

    def test_protected_paths_in_the_sandbox(self) -> None:
        """R031: a folder's wildcard stands for the folder; a pattern with another wildcard is left to the gate; a
        path with spaces is one item."""
        self.assertEqual(claude.sandbox_deny_write(["C:\\w x\\a\\*", "C:\\w x\\b.md", "C:\\w x\\d\\*.png", "C:\\w\\q?"]),
                         ["/mnt/c/w x/a", "/mnt/c/w x/b.md"])
        self.assertEqual(claude.sandbox_deny_write([]), [])


class CommandLine(unittest.TestCase):
    def test_a_run_in_ubuntu_starts_through_wsl_with_ubuntu_paths(self) -> None:
        """R029: wsl.exe in the run's folder, the settings file, extra folders and the plugin as Ubuntu paths."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            sp = spec(root / "w", ubuntu=True, add_dirs=[Path("C:\\x")], plugin_dir=Path("C:\\p q"))
            cmd = claude.command([sys.executable], sp, f, UBUNTU)
            self.assertEqual(cmd[:7], ["wsl.exe", "-d", "Ubuntu-24.04", "--cd", wsl.to_linux(root / "w"), "-e",
                                       "/home/u/.local/bin/claude"])
            self.assertEqual(cmd[cmd.index("--settings") + 1], wsl.to_linux(f.settings))
            self.assertEqual(cmd[cmd.index("--add-dir") + 1], "/mnt/c/x")
            self.assertEqual(cmd[cmd.index("--plugin-dir") + 1], "/mnt/c/p q")
            self.assertIn("--restricted", cmd)
            self.assertNotIn(sys.executable, cmd)

    def test_an_ubuntu_run_without_ubuntus_state_is_an_error(self) -> None:
        """R029: Claude's place in Ubuntu isn't known yet: a ValueError, never a command that can't start."""
        with support.temp_root() as root:
            f = claude.run_files(context(root), RUN_ID)
            with self.assertRaises(ValueError):
                claude.command([sys.executable], spec(root / "w", ubuntu=True), f, None)

    def test_a_windows_run_is_unchanged(self) -> None:
        """R030: the program and its leading arguments, then -p and the run's own settings file."""
        with support.temp_root() as root:
            f = claude.run_files(context(root), RUN_ID)
            cmd = claude.command([r"C:\claude.exe"], spec(root / "w", plugin_dir=root / "pl"), f, None)
            self.assertEqual(cmd[:2], [r"C:\claude.exe", "-p"])
            self.assertEqual(cmd[cmd.index("--settings") + 1], str(f.settings))
            self.assertEqual(cmd[cmd.index("--plugin-dir") + 1], str(root / "pl"))
            self.assertEqual(cmd[cmd.index("--tools") + 1], "Read,Bash")
            self.assertEqual(cmd[cmd.index("--permission-mode") + 1], "acceptEdits")

    def test_a_base_keeps_its_transcript_and_a_copy_forks_it(self) -> None:
        """R024: v1's test: a persisted base drops --no-session-persistence; a copy resumes and forks; base flags stay."""
        with support.temp_root() as root:
            f = claude.run_files(context(root), RUN_ID)
            exe = [r"C:\claude.exe"]
            plain = claude.command(exe, spec(root / "w"), f, None)
            self.assertIn("--no-session-persistence", plain)
            self.assertNotIn("--resume", plain)
            base = claude.command(exe, spec(root / "w", persist=True), f, None)
            self.assertNotIn("--no-session-persistence", base)
            self.assertIn("--restricted", base)
            copy = claude.command(exe, spec(root / "w", resume="abc-1"), f, None)
            self.assertEqual(copy[-3:], ["--resume", "abc-1", "--fork-session"])
            self.assertIn("--no-session-persistence", copy)
            self.assertIn("--no-session-persistence", claude.BASE_FLAGS)     # the shared list is never changed

    def test_no_effort_no_flag(self) -> None:
        """R030: an empty effort adds no --effort."""
        with support.temp_root() as root:
            f = claude.run_files(context(root), RUN_ID)
            self.assertNotIn("--effort", claude.command(["c"], spec(root / "w", effort=None), f, None))
            self.assertNotIn("--effort", claude.command(["c"], spec(root / "w", effort=""), f, None))


class LoggedOut(unittest.TestCase):
    def test_a_logged_out_run_is_recognised(self) -> None:
        """R028: v1's test: a failed run asking for a login; not a run that worked, nor a rate limit."""
        self.assertFalse(claude.logged_out(0, {}, ""))
        self.assertFalse(claude.logged_out(None, {}, "oauth token has expired"))
        self.assertTrue(claude.logged_out(1, {"is_error": True, "result": "Please run /login"}, ""))
        self.assertTrue(claude.logged_out(1, {"is_error": True, "result": "Invalid API key"}, ""))
        self.assertTrue(claude.logged_out(1, {}, "error: OAuth token has expired"))
        self.assertTrue(claude.logged_out(0, {"is_error": True, "result": "Not logged in"}, ""))
        self.assertFalse(claude.logged_out(1, {"is_error": True, "result": "rate limit reached"}, "429"))
        self.assertFalse(claude.logged_out(1, {"is_error": True, "result": "the step failed"}, ""))

    def test_only_the_end_of_stderr_is_read(self) -> None:
        """R028: a login phrase far back in a long stderr (more than 2,000 characters from the end) isn't one."""
        self.assertFalse(claude.logged_out(1, {}, "please run /login" + "x" * 2500))
        self.assertTrue(claude.logged_out(1, {}, "x" * 2500 + "please run /login"))


if __name__ == "__main__":
    unittest.main()
