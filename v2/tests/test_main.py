"""The command line (Z08, finding 16) and the git-ignore lines (Z35)."""
import support  # noqa: F401

import contextlib
import io
import os
import subprocess
import sys
import unittest
from unittest import mock

from thinkerer import __main__ as cli
from thinkerer.context import NoDataRoot
from thinkerer.store import files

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


def accepted(*argv):
    """check_pass's verdict on a `pass` command line: None when the line is accepted. Nothing is started."""
    return cli.check_pass(cli.build_parser().parse_args(["pass", *argv]))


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
        """Finding 16: TASK_KINDS has v1's 14 kinds and v2's wishes and learn, and the --only help lists them and reply."""
        self.assertEqual(len(cli.TASK_KINDS), 16)
        self.assertEqual(len(set(cli.TASK_KINDS)), 16)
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
        """Z08: with --force, and with --dry-run, the same flags are accepted (check_pass: no pass is started)."""
        for flag in self.FLAGS:
            for gate in ("--force", "--dry-run"):
                with self.subTest(flag=flag, gate=gate):
                    self.assertIsNone(accepted(gate, *flag))

    def test_ubuntu_alone_is_refused(self):
        """Z08, finding 16: --ubuntu alone is refused, like the others (v1 let it through)."""
        self.assertEqual(run("pass", "--ubuntu")[0], 2)

    def test_the_reply_lane_needs_no_force(self):
        """SPEC 5.6: --soon message --only reply --target NAME passes without --force or --dry-run."""
        self.assertIsNone(accepted("--soon", "message", "--only", "reply", "--target", "x"))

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
        self.assertIsNone(accepted("--force", "--only", "reply"))

    def test_bad_values_and_unknown_flags(self):
        """Z08, Z10: --only nonsense, a bad effort or model, test seconds that aren't above 0, and --once are refused."""
        for argv in (["--force", "--only", "nonsense"], ["--force", "--effort", "huge"],
                     ["--force", "--model", "gpt"], ["--force", "--test-kill-after", "0"],
                     ["--force", "--test-wrap-up-after", "-3"], ["--force", "--test-kill-after", "nan"],
                     ["--once"], ["--soon", "bogus"]):
            with self.subTest(argv=argv):
                self.assertEqual(run("pass", *argv)[0], 2)
        self.assertIsNone(accepted("--force", "--model", "claude-opus-4-5", "--effort", "max"))

    def test_status_and_calibrate_go_with_nothing_but_data(self):
        """Z08: --status and --calibrate are refused with any other option, and accepted with --data."""
        for argv in (["--status", "--force"], ["--calibrate", "--dry-run"], ["--status", "--calibrate"],
                     ["--status", "--soon"], ["--calibrate", "--only", "map", "--force"]):
            with self.subTest(argv=argv):
                self.assertEqual(run("pass", *argv)[0], 2)
        self.assertIsNone(accepted("--status", "--data", "x"))
        self.assertIsNone(accepted("--calibrate"))

    def test_soon_values(self):
        """--soon takes now (also when it has no value), ui, chain, wake and message."""
        for argv in (["--soon"], ["--soon", "now"], ["--soon", "ui"], ["--soon", "chain"], ["--soon", "wake"],
                     ["--soon", "message"]):
            with self.subTest(argv=argv):
                self.assertIsNone(accepted(*argv))


class NotBuiltTests(unittest.TestCase):
    CASES = [(["web"], "62"),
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


class PassCommandTests(unittest.TestCase):
    """Step 28: `pass` makes its context and hands the pass to `trigger.main`. Nothing real is started: `trigger.main` is a fake."""

    def test_no_data_root_is_exit_1_with_the_reason(self):
        """Z16: a pass with no data folder says why on stderr, exits 1 and starts nothing (no fall-back onto v1's data)."""
        with mock.patch.object(cli.Context, "load", side_effect=NoDataRoot("No data folder: give --data")), \
                mock.patch.object(cli.trigger, "main") as started:
            code, out, err = run("pass", "--force", "--model", "opus")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("No data folder", err)
        started.assert_not_called()

    def test_the_pass_gets_the_data_root_and_its_exit_code(self):
        """Z16: `--data` is the context's root, the command line goes to `trigger.main` as it is, and its code is the exit code."""
        with support.temp_root() as root, mock.patch.object(cli.trigger, "main", return_value=7) as started:
            code, _, _ = run("pass", "--dry-run", "--only", "map", "--data", str(root))
            self.assertEqual(code, 7)
            ctx, args, hooks = started.call_args.args
            self.assertIn("needs", [source.name for source in hooks.sources])
            self.assertEqual(ctx.data, root.resolve())
            self.assertEqual((args.dry_run, args.only, args.force), (True, "map", False))

    def test_flows_that_cannot_be_read_are_a_crash_of_the_pass(self):
        """Z16: a flow that can't be imported stops a pass and a reply with exit 1, the traceback in the log and a notice in
        STATUS.md, never a bare error; nothing is started."""
        for argv in (("pass",), ("pass", "--soon", "message", "--only", "reply", "--target", "demo")):
            with self.subTest(argv), support.temp_root() as root, self.assertLogs("thinkerer", "ERROR"), \
                    mock.patch.object(cli.registry, "hooks", side_effect=ImportError("no such flow")), \
                    mock.patch.object(cli.reply, "run") as replied, mock.patch.object(cli.trigger, "main") as started:
                self.assertEqual(run(*argv, "--data", str(root))[0], 1)
                started.assert_not_called()
                replied.assert_not_called()
                trace, = (root / "logs").rglob("*-trigger-crash.txt")
                self.assertIn("ImportError: no such flow", trace.read_text(encoding="utf-8"))
                self.assertIn(trace.name, (root / "STATUS.md").read_text(encoding="utf-8"))

    def test_projects_replaces_the_projects_of_the_data_root(self):
        """Z08: `--projects FILE` puts that file's projects in the context in place of the data root's projects.toml."""
        with support.temp_root() as root, mock.patch.object(cli.trigger, "main", return_value=0) as started:
            files.write_text(root / "projects.toml", '[projects.real]\npath = "C:/real"\n')
            other = root / "test-projects.toml"
            files.write_text(other, '[projects.demo]\npath = "C:/demo"\n')
            run("pass", "--dry-run", "--data", str(root))
            self.assertEqual(list(started.call_args.args[0].projects), ["real"])
            run("pass", "--dry-run", "--projects", str(other), "--data", str(root))
            self.assertEqual(list(started.call_args.args[0].projects), ["demo"])

    def test_the_data_root_is_never_the_code_or_a_v1_folder(self):
        """Z16: a data root inside the code folder is refused with exit 1 (it would mix data into the repository)."""
        with mock.patch.object(cli.trigger, "main") as started:
            code, _, err = run("pass", "--data", str(support.CODE / "tmp-data"))
        self.assertEqual(code, 1)
        self.assertIn("code folder", err)
        started.assert_not_called()


class ScheduleCommandTests(unittest.TestCase):
    """Step 30: `schedule` and `shortcut` are built. Nothing real is made: `schedule.main` and `schedule.make_shortcut` are fakes."""

    def test_schedule_forwards_the_action_name_and_args(self):
        """Z01, Z03: `schedule <action> --data ROOT --name N --args=A` (an argument that starts with `--` is joined with `=`) gives `schedule.main` the context, the action, the task's
        name and its extra arguments; its code is the exit code."""
        with support.temp_root() as root, mock.patch.object(cli.schedule, "main", return_value=4) as called:
            code, _, _ = run("schedule", "install", "--data", str(root), "--name", "Test", "--args=--status")
            self.assertEqual(code, 4)
            ctx = called.call_args.args[0]
            self.assertEqual(ctx.data, root.resolve())
            self.assertEqual(called.call_args.args[1], "install")
            self.assertEqual(called.call_args.kwargs, {"name": "Test", "extra_args": "--status"})
            run("schedule", "show", "--data", str(root))
            self.assertEqual(called.call_args.kwargs, {"name": None, "extra_args": ""})

    def test_schedule_actions_are_the_four(self):
        """Z03: install, uninstall, show and start; another action or none is refused (exit 2) and nothing is run."""
        with mock.patch.object(cli.schedule, "main") as called:
            for argv in (["schedule"], ["schedule", "delete"]):
                self.assertEqual(run(*argv)[0], 2)
            called.assert_not_called()

    def test_schedule_with_no_data_root_is_exit_1(self):
        """Z01: the task's command names the data root, so none given is exit 1 with the reason, and nothing is made."""
        with mock.patch.object(cli.Context, "load", side_effect=NoDataRoot("No data folder: give --data")), \
                mock.patch.object(cli.schedule, "main") as called:
            code, out, err = run("schedule", "show")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("No data folder", err)
        called.assert_not_called()

    def test_the_shortcut_needs_no_data_root(self):
        """Z24: `shortcut` makes the shortcut for v2's own folder, with no --data and no data root anywhere."""
        with mock.patch.object(cli.schedule, "make_shortcut", return_value=0) as called, \
                mock.patch.object(cli.Context, "load", side_effect=AssertionError("no context needed")):
            code, _, _ = run("shortcut")
        self.assertEqual(code, 0)
        self.assertEqual(called.call_args.args, (support.CODE,))

    def test_the_shortcuts_exit_code_is_the_commands(self):
        """Z24: a shortcut that couldn't be made is the command's exit code."""
        with mock.patch.object(cli.schedule, "make_shortcut", return_value=1):
            self.assertEqual(run("shortcut")[0], 1)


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
