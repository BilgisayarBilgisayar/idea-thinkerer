"""The command line (Z08, finding 16) and the git-ignore lines (Z35)."""
import support  # noqa: F401

import contextlib
import io
import os
import subprocess
import sys
import unittest

from thinkerer import __main__ as cli

COMMANDS = ["pass", "web", "shortcut", "schedule", "copy-data", "migrate", "unmigrate", "facts", "shadow"]
V1_MESSAGE = ("--model, --effort, --only, --projects, --target, --ubuntu and the --test options "
              "need --force or --dry-run")


def run(*argv):
    """(exit code, stdout, stderr) of main(argv); argparse's SystemExit is turned into its code."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(list(argv))
        except SystemExit as stop:
            code = stop.code if isinstance(stop.code, int) else 1
    return code, out.getvalue(), err.getvalue()


class HelpTests(unittest.TestCase):
    def test_help_lists_all_nine_commands(self):
        """Z08: --help lists every command, and each command has its own --help."""
        code, out, _ = run("--help")
        self.assertEqual(code, 0)
        for name in COMMANDS:
            self.assertIn(name, out)
        for name in COMMANDS:
            code, out, _ = run(name, "--help")
            self.assertEqual(code, 0, name)
            self.assertIn(name, out)

    def test_python_dash_m_works_from_v2(self):
        """Z08: `python -m thinkerer --help` run from v2\\ lists the commands."""
        result = subprocess.run([sys.executable, "-m", "thinkerer", "--help"], cwd=support.CODE,
                                capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        for name in COMMANDS:
            self.assertIn(name, result.stdout)

    def test_only_lists_the_14_kinds_and_reply(self):
        """Finding 16: TASK_KINDS has v1's 14 kinds and the --only help lists them and reply."""
        self.assertEqual(len(cli.TASK_KINDS), 14)
        self.assertEqual(len(set(cli.TASK_KINDS)), 14)
        _, out, _ = run("pass", "--help")
        flat = " ".join(out.split())
        for kind in (*cli.TASK_KINDS, "reply"):
            self.assertIn(kind, flat)
        for flag in ("--dry-run", "--force", "--status", "--soon", "--calibrate", "--ubuntu", "--data"):
            self.assertIn(flag, out)


class ForceOrDryRunTests(unittest.TestCase):
    FLAGS = [["--model", "opus"], ["--effort", "high"], ["--only", "map"], ["--target", "x"],
             ["--projects", "f.toml"], ["--ubuntu"], ["--test-wrap-up-after", "5"], ["--test-kill-after", "5"]]

    def test_the_table_names_every_flag(self):
        """Z08: one table names the eight flags that need --force or --dry-run."""
        self.assertEqual(len(cli.NEEDS_FORCE_OR_DRY_RUN), 8)

    def test_each_flag_alone_is_refused(self):
        """Z08: each manual flag alone exits 2 with v1's message."""
        for flag in self.FLAGS:
            with self.subTest(flag=flag):
                code, _, err = run("pass", *flag)
                self.assertEqual(code, 2)
                self.assertIn(V1_MESSAGE, " ".join(err.split()))

    def test_each_flag_passes_with_force_or_dry_run(self):
        """Z08: with --force, and with --dry-run, the same flags are accepted (pass is built in step 28: exit 3)."""
        for flag in self.FLAGS:
            for gate in ("--force", "--dry-run"):
                with self.subTest(flag=flag, gate=gate):
                    code, _, err = run("pass", gate, *flag)
                    self.assertEqual(code, 3, err)

    def test_ubuntu_alone_is_refused(self):
        """Z08, finding 16: --ubuntu alone is refused, like the others (v1 let it through)."""
        self.assertEqual(run("pass", "--ubuntu")[0], 2)

    def test_the_reply_lane_needs_no_force(self):
        """SPEC 5.6: --soon message --only reply --target NAME passes without --force or --dry-run."""
        code, _, err = run("pass", "--soon", "message", "--only", "reply", "--target", "x")
        self.assertEqual(code, 3, err)

    def test_the_reply_lane_is_narrow(self):
        """SPEC 5.6: --only reply without --soon message, or with another manual flag, still needs --force."""
        for argv in (["--only", "reply"], ["--only", "reply", "--target", "x"],
                     ["--soon", "now", "--only", "reply", "--target", "x"],
                     ["--soon", "message", "--only", "reply"],
                     ["--soon", "message", "--only", "reply", "--target", "x", "--model", "opus"],
                     ["--soon", "message", "--only", "reply", "--target", "x", "--ubuntu"],
                     ["--soon", "message", "--only", "map", "--target", "x"]):
            with self.subTest(argv=argv):
                code, _, err = run("pass", *argv)
                self.assertEqual(code, 2)
                self.assertIn("need --force or --dry-run", " ".join(err.split()))
        self.assertEqual(run("pass", "--force", "--only", "reply")[0], 3)

    def test_bad_values_and_unknown_flags(self):
        """Z08, Z10: --only nonsense, a bad effort or model, test seconds that aren't above 0, and --once are refused."""
        for argv in (["--force", "--only", "nonsense"], ["--force", "--effort", "huge"],
                     ["--force", "--model", "gpt"], ["--force", "--test-kill-after", "0"],
                     ["--force", "--test-wrap-up-after", "-3"], ["--force", "--test-kill-after", "nan"],
                     ["--once"], ["--soon", "bogus"]):
            with self.subTest(argv=argv):
                self.assertEqual(run("pass", *argv)[0], 2)
        self.assertEqual(run("pass", "--force", "--model", "claude-opus-4-5", "--effort", "max")[0], 3)

    def test_status_and_calibrate_go_with_nothing_but_data(self):
        """Z08: --status and --calibrate are refused with any other option, and accepted with --data."""
        for argv in (["--status", "--force"], ["--calibrate", "--dry-run"], ["--status", "--calibrate"],
                     ["--status", "--soon"], ["--calibrate", "--only", "map", "--force"]):
            with self.subTest(argv=argv):
                self.assertEqual(run("pass", *argv)[0], 2)
        self.assertEqual(run("pass", "--status", "--data", "x")[0], 3)
        self.assertEqual(run("pass", "--calibrate")[0], 3)

    def test_soon_values(self):
        """--soon takes now (also when it has no value), ui, chain, wake and message."""
        for argv in (["--soon"], ["--soon", "now"], ["--soon", "ui"], ["--soon", "chain"], ["--soon", "wake"],
                     ["--soon", "message"]):
            with self.subTest(argv=argv):
                self.assertEqual(run("pass", *argv)[0], 3)


class NotBuiltTests(unittest.TestCase):
    CASES = [(["pass"], "28"), (["web"], "62"), (["shortcut"], "62"), (["schedule", "show"], "30"),
             (["migrate"], "85"), (["unmigrate"], "87"), (["facts", "."], "84"),
             (["shadow"], "97")]

    def test_a_command_not_built_exits_3_and_writes_nothing(self):
        """Z08: a command whose step hasn't come says which step on stderr, exits 3 and writes no file."""
        with support.temp_root() as cwd:
            old = os.getcwd()
            os.chdir(cwd)
            try:
                for argv, step in self.CASES:
                    with self.subTest(argv=argv):
                        code, out, err = run(*argv)
                        self.assertEqual(code, 3)
                        self.assertEqual(out, "")
                        self.assertIn(f"{argv[0]} is built in step", err)
                        self.assertIn(step, err)
                        self.assertEqual(list(cwd.iterdir()), [])
            finally:
                os.chdir(old)

    def test_copy_data_is_built_and_needs_from_and_to(self):
        """Step 03: copy-data needs --from and --to (exit 2 without), and no longer exits 3."""
        for argv in (["copy-data"], ["copy-data", "--from", "x"], ["copy-data", "--to", "x"]):
            with self.subTest(argv=argv):
                self.assertEqual(run(*argv)[0], 2)
        with support.temp_root() as cwd:
            code, out, err = run("copy-data", "--from", str(cwd / "nope"), "--to", str(cwd / "to"))
            self.assertEqual((code, out), (1, ""))
            self.assertNotIn("built in step", err)
            self.assertEqual(list(cwd.iterdir()), [])

    def test_a_refused_command_line_writes_nothing(self):
        """A refused command line and --help write no file."""
        with support.temp_root() as cwd:
            old = os.getcwd()
            os.chdir(cwd)
            try:
                run("pass", "--model", "opus")
                run("--help")
                self.assertEqual(list(cwd.iterdir()), [])
            finally:
                os.chdir(old)

    def test_no_command_is_an_error(self):
        """Without a command the command line is refused (exit 2)."""
        self.assertEqual(run()[0], 2)


class GitignoreTests(unittest.TestCase):
    PATHS = ["ideas/x", "projects/x", "projects.toml", "state/x", "logs/x", "lab/x", "copies/x",
             "v2-data/x", "v2-data.partial/x", "v2-data.old/x", "v2/local.toml"]

    def test_private_paths_are_ignored(self):
        """Z35: ideas, projects, projects.toml, state, logs, lab, copies, v2's data folders and v2/local.toml are ignored."""
        if not support.in_repository():
            self.skipTest("git or the repository isn't there")
        for path in self.PATHS:
            with self.subTest(path=path):
                result = support.git("check-ignore", "-q", path)
                self.assertEqual(result.returncode, 0, f"{path} is not git-ignored")


if __name__ == "__main__":
    unittest.main()
