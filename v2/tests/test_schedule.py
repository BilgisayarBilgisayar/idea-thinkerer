"""The Windows tasks and the shortcut: engine\\schedule.py (G3 brief, step 30). v1's schedule.py, with v2's names.

No PowerShell runs and no task or shortcut is made: `ps` is a fake that records the scripts and registers nothing (the default
`ps` is tested with a fake `subprocess.run`). The settings are compared with v1's, which makes its task with the same
PowerShell: the fragments below are v1's, written out.
"""
import support  # noqa: F401

import contextlib
import io
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import schedule

NOW = support.NOW


def context(root: Path, runs: dict[str, Any] | None = None) -> Context:
    cfg = config.load(None, support.CODE)
    cfg["runs"].update(runs or {})
    return Context(data=root, code=support.CODE, config=cfg, settings={}, projects={}, clock=support.fixed_clock())


def done(code: int = 0, out: str = "", err: str = "") -> "subprocess.CompletedProcess[str]":
    return subprocess.CompletedProcess(["powershell"], code, out, err)


class Fake:
    """A `ps` that records every script; `answer` may give a result for a script (else success with no output)."""

    def __init__(self, answer: Any = None) -> None:
        self.scripts: list[str] = []
        self.answer = answer

    def __call__(self, script: str) -> "subprocess.CompletedProcess[str]":
        self.scripts.append(script)
        return self.answer(script) if self.answer else done()

    @property
    def text(self) -> str:
        return "\n".join(self.scripts)


def run(fn: Any, *a: Any, **k: Any) -> tuple[Any, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = fn(*a, **k)
    return code, out.getvalue()


class Fixture(unittest.TestCase):
    def setUp(self) -> None:
        cm = support.temp_root()
        self.root = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.ctx = context(self.root)
        self.pythonw = self.root / "pythonw.exe"


class Names(unittest.TestCase):
    def test_v2s_names_are_not_v1s(self) -> None:
        """Z01, Z02, Z24 (brief, call 3): v2's tasks and shortcut have names of their own, so v1 keeps working beside v2."""
        self.assertEqual(schedule.TASK, "Idea thinkerer v2")
        self.assertEqual(schedule.WAKE_TASK, "Idea thinkerer v2 (wake)")
        self.assertEqual(schedule.SHORTCUT, "Idea thinkerer v2")
        for name in (schedule.TASK, schedule.WAKE_TASK, schedule.SHORTCUT):
            self.assertNotIn("Claude idle scheduler", name)
            self.assertNotEqual(name, "Idea thinkerer")

    def test_quote_doubles_single_quotes(self) -> None:
        """Z01: a PowerShell single-quoted string; a path with ' or spaces stays one string."""
        self.assertEqual(schedule.quote("it's"), "'it''s'")
        self.assertEqual(schedule.quote("a b"), "'a b'")
        self.assertEqual(schedule.quote("''"), "''''''")
        self.assertEqual(schedule.quote(str(Path("C:/x y/it's"))), "'" + str(Path("C:/x y/it's")).replace("'", "''") + "'")


class TimeLimit(unittest.TestCase):
    def test_every_run_with_its_grace_and_half_an_hour(self) -> None:
        """Z01: v1's limit: runs per pass times (a run's minutes plus the wrap-up's grace), plus 30 minutes."""
        self.assertEqual(schedule.time_limit({"max_runs_per_trigger": 3, "max_run_minutes": 45, "wrap_up_grace_minutes": 5}), 180)
        self.assertEqual(schedule.time_limit({"max_runs_per_trigger": 1, "max_run_minutes": 1, "wrap_up_grace_minutes": 1}), 32)
        self.assertEqual(schedule.time_limit({"max_runs_per_trigger": 2, "max_run_minutes": 30.5, "wrap_up_grace_minutes": 0}), 91)

    def test_the_default_config_makes_v1s_limit(self) -> None:
        """Z01: with the default config the limit is whole minutes and covers a pass of the longest chain."""
        runs = config.load(None, support.CODE)["runs"]
        limit = schedule.time_limit(runs)
        self.assertIsInstance(limit, int)
        self.assertEqual(limit, runs["max_runs_per_trigger"] * (runs["max_run_minutes"] + runs["wrap_up_grace_minutes"]) + 30)


class Install(Fixture):
    def install(self, **kw: Any) -> tuple[Fake, int, str]:
        fake = kw.pop("fake", None) or Fake()
        code, out = run(schedule.install, self.ctx, ps=fake, pythonw=kw.pop("pythonw", self.pythonw), **kw)
        return fake, code, out

    def test_the_15_minute_task_has_v1s_settings(self) -> None:
        """Z01: a task every 15 minutes from a minute from now, one instance at a time, the time limit, battery flags,
        an interactive logon and limited rights; `pythonw.exe -m thinkerer pass --data <root>` in v2's folder."""
        fake, code, _ = self.install()
        self.assertEqual(code, 0)
        main = next(s for s in fake.scripts if schedule.quote(schedule.TASK) in s and "Register-ScheduledTask" in s)
        limit = schedule.time_limit(self.ctx.config["runs"])
        for part in (
                f"$a = New-ScheduledTaskAction -Execute {schedule.quote(str(self.pythonw))} -Argument "
                f"{schedule.quote(chr(45) + 'm thinkerer pass --data ' + chr(34) + str(self.root) + chr(34))} "
                f"-WorkingDirectory {schedule.quote(str(support.CODE))}",
                f"$s = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit "
                f"(New-TimeSpan -Minutes {limit}) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries",
                '$user = "$env:USERDOMAIN\\$env:USERNAME"',
                "$p = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited",
                "$t = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 15)",
                f"Register-ScheduledTask -TaskName {schedule.quote(schedule.TASK)} -Action $a -Trigger $t -Settings $s "
                "-Principal $p"):
            self.assertIn(part, main)
        self.assertTrue(main.rstrip().endswith("-Force | Out-Null"), "installing twice replaces the task")
        self.assertNotIn("-WakeToRun", main)          # it never wakes the PC (Z01)
        self.assertNotIn("-RunLevel Highest", main)

    def test_the_battery_flags_follow_the_config(self) -> None:
        """Z01: with run_on_battery off the task neither starts nor keeps running on battery (no flags)."""
        self.ctx = context(self.root, {"run_on_battery": False})
        fake, code, _ = self.install()
        self.assertEqual(code, 0)
        self.assertNotIn("-AllowStartIfOnBatteries", fake.text)
        self.assertNotIn("-DontStopIfGoingOnBatteries", fake.text)

    def test_the_time_limit_follows_the_config(self) -> None:
        """Z01: the task's limit is v1's time_limit of this config."""
        self.ctx = context(self.root, {"max_runs_per_trigger": 4, "max_run_minutes": 20, "wrap_up_grace_minutes": 5})
        fake, _, _ = self.install()
        self.assertIn("(New-TimeSpan -Minutes 130)", fake.text)

    def test_the_wake_task_has_three_triggers(self) -> None:
        """Z02: a task with `--soon wake`, a minute after logon, unlock and wake from sleep, v1's triggers."""
        fake, code, out = self.install()
        self.assertEqual(code, 0)
        wake = next(s for s in fake.scripts if schedule.quote(schedule.WAKE_TASK) in s and "Register-ScheduledTask" in s)
        for part in ("--soon wake", "$logon = New-ScheduledTaskTrigger -AtLogOn -User $user", "$logon.Delay = 'PT1M'",
                     "MSFT_TaskSessionStateChangeTrigger", "$unlock.StateChange = 8", "$unlock.Delay = 'PT1M'",
                     "MSFT_TaskEventTrigger", "Microsoft-Windows-Power-Troubleshooter", "EventID=1", "$resume.Delay = 'PT1M'",
                     "-Trigger @($logon, $unlock, $resume)", "-MultipleInstances IgnoreNew", "-LogonType Interactive"):
            self.assertIn(part, wake)
        self.assertIn("-m thinkerer pass --data", wake)
        self.assertIn(f"Installed scheduled task '{schedule.TASK}'.", out)
        self.assertIn(f"Installed scheduled task '{schedule.WAKE_TASK}'.", out)

    def test_windows_refusing_the_wake_trigger_falls_back(self) -> None:
        """Z02: when Windows refuses the wake-from-sleep trigger, the task is made again with logon and unlock only."""
        def answer(script: str) -> "subprocess.CompletedProcess[str]":
            if "@($logon, $unlock, $resume)" in script:
                return done(1, "", "The wake trigger is not allowed")
            return done()

        fake, code, out = self.install(fake=Fake(answer))
        self.assertEqual(code, 0)
        registered = [s for s in fake.scripts if schedule.quote(schedule.WAKE_TASK) in s and "Register-ScheduledTask" in s]
        self.assertEqual(len(registered), 2)
        self.assertIn("-Trigger @($logon, $unlock)", registered[1])
        self.assertNotIn("$resume,", registered[1].split("Register-ScheduledTask")[1])
        self.assertIn("Windows refused the wake-from-sleep trigger (The wake trigger is not allowed); "
                      "installing logon and unlock only.", out)

    def test_both_wake_attempts_failing_is_exit_1(self) -> None:
        """Z02, silent question 11: with the wake task refused twice, the error is printed and the exit code is 1."""
        def answer(script: str) -> "subprocess.CompletedProcess[str]":
            return done(1, "", "nope") if schedule.quote(schedule.WAKE_TASK) in script else done()

        _, code, out = self.install(fake=Fake(answer))
        self.assertEqual(code, 1)
        self.assertIn("nope", out)

    def test_a_failed_main_task_stops_there(self) -> None:
        """Z01, silent question 11: when the 15-minute task can't be made, its error is printed, the exit code is 1 and
        no wake task is tried."""
        fake, code, out = self.install(fake=Fake(lambda s: done(1, "", "access denied")))
        self.assertEqual(code, 1)
        self.assertIn("access denied", out)
        self.assertEqual(len(fake.scripts), 1)

    def test_a_test_task_has_its_own_name_and_arguments_and_no_wake_task(self) -> None:
        """Z01 (v1's --name and --args): another name makes that one task, with the extra arguments after `pass --data <root>`."""
        fake, code, out = self.install(name="Test task", extra_args="--status")
        self.assertEqual(code, 0)
        self.assertIn(schedule.quote("Test task"), fake.text)
        self.assertNotIn(schedule.quote(schedule.TASK), fake.text)
        self.assertNotIn(schedule.WAKE_TASK, fake.text)
        self.assertIn(f'--data "{self.root}" --status', fake.text)
        self.assertIn("Installed scheduled task 'Test task'.", out)

    def test_a_path_with_quotes_and_spaces_stays_one_string(self) -> None:
        """Z01 (silent question 2): a quote in a path is doubled; a space is inside quotes."""
        odd = self.root / "it's a folder"
        odd.mkdir()
        self.ctx = Context(data=odd, code=support.CODE, config=self.ctx.config, settings={}, projects={},
                           clock=support.fixed_clock())
        pythonw = odd / "py thon" / "pythonw.exe"
        fake, code, _ = self.install(pythonw=pythonw)
        self.assertEqual(code, 0)
        self.assertIn(schedule.quote(str(pythonw)), fake.text)
        self.assertIn("it''s a folder", fake.text)
        self.assertNotIn(f"-Execute {pythonw}", fake.text)

    def test_the_description_names_v2_and_no_personal_path(self) -> None:
        """Z01: the task says how to remove it, and nothing in it is v1's folder."""
        fake, _, _ = self.install()
        self.assertIn("-Description 'Idea thinkerer v2", fake.text)
        self.assertIn("python -m thinkerer schedule uninstall", fake.text)
        self.assertNotIn("_claude", fake.text)
        self.assertNotIn("idle_runner", fake.text)

    def test_the_default_pythonw_is_beside_python_and_needed(self) -> None:
        """Z01 (silent question 7): `pythonw.exe` beside `sys.executable`; with none there, nothing is registered."""
        self.assertEqual(schedule.default_pythonw(), Path(sys.executable).with_name("pythonw.exe"))
        fake = Fake()
        with mock.patch.object(schedule, "default_pythonw", return_value=self.root / "missing" / "pythonw.exe"):
            code, out = run(schedule.install, self.ctx, ps=fake)
        self.assertEqual(code, 1)
        self.assertIn("pythonw.exe not found", out)
        self.assertEqual(fake.scripts, [])

    def test_a_pythonw_given_is_used_as_it_is(self) -> None:
        """Z01: a `pythonw` the caller gives is used without checking it exists (tests and --name test tasks)."""
        fake, code, _ = self.install(pythonw=self.root / "no" / "pythonw.exe")
        self.assertEqual(code, 0)

    def test_installing_twice_gives_the_same_scripts(self) -> None:
        """Z01 (silent question 4): the same scripts both times, each replacing the task (-Force)."""
        a, _, _ = self.install()
        b, _, _ = self.install()
        self.assertEqual(a.scripts, b.scripts)
        self.assertGreaterEqual(a.text.count("-Force"), 2)

    def test_install_ends_by_showing_the_task(self) -> None:
        """Z01: like v1, install ends with `show`, so the user sees what was registered."""
        fake, _, out = self.install()
        self.assertTrue(any("Get-ScheduledTask -TaskName" in s for s in fake.scripts))


class Uninstall(Fixture):
    def test_both_tasks_are_removed(self) -> None:
        """Z03: uninstall removes the 15-minute task and the wake task, with no confirmation prompt."""
        fake = Fake()
        code, out = run(schedule.uninstall, self.ctx, ps=fake)
        self.assertEqual(code, 0)
        self.assertEqual(fake.scripts, [f"Unregister-ScheduledTask -TaskName {schedule.quote(schedule.TASK)} -Confirm:$false",
                                        f"Unregister-ScheduledTask -TaskName {schedule.quote(schedule.WAKE_TASK)} -Confirm:$false"])
        self.assertIn(f"Removed scheduled task '{schedule.TASK}'.", out)
        self.assertIn(f"Removed scheduled task '{schedule.WAKE_TASK}'.", out)

    def test_a_named_task_alone(self) -> None:
        """Z03: --name removes that task only."""
        fake = Fake()
        run(schedule.uninstall, self.ctx, ps=fake, name="Test task")
        self.assertEqual(fake.scripts, ["Unregister-ScheduledTask -TaskName 'Test task' -Confirm:$false"])

    def test_a_missing_task_is_exit_1_and_the_other_is_still_tried(self) -> None:
        """Z03, silent question 11: the error is printed, the code is 1, and the second task is still removed."""
        fake = Fake(lambda s: done(1, "", "No MSFT_ScheduledTask objects found"))
        code, out = run(schedule.uninstall, self.ctx, ps=fake)
        self.assertEqual(code, 1)
        self.assertEqual(len(fake.scripts), 2)
        self.assertIn("No MSFT_ScheduledTask objects found", out)


class ShowAndStart(Fixture):
    def test_show_lists_the_settings_and_the_wake_task(self) -> None:
        """Z03: show prints state, action, repetition, logon type, battery, wake, time limit, last and next run, then the
        wake task's triggers."""
        fake = Fake(lambda s: done(0, "THE OUTPUT\n"))
        code, out = run(schedule.show, self.ctx, ps=fake)
        self.assertEqual(code, 0)
        main, wake = fake.scripts
        for part in ("state:", "runs:", "repeats every:", "logon type:", "on battery:", "wakes the PC:", "time limit:",
                     "last run:", "next run:", "Get-ScheduledTaskInfo"):
            self.assertIn(part, main)
        self.assertIn(schedule.quote(schedule.TASK), main)
        self.assertIn(schedule.quote(schedule.WAKE_TASK), wake)
        self.assertIn("trigger:", wake)
        self.assertEqual(out.count("THE OUTPUT"), 2)

    def test_a_named_task_shows_alone(self) -> None:
        """Z03: --name shows that task only."""
        fake = Fake(lambda s: done(0, "x"))
        run(schedule.show, self.ctx, ps=fake, name="Test task")
        self.assertEqual(len(fake.scripts), 1)
        self.assertIn("'Test task'", fake.scripts[0])

    def test_no_such_task_is_exit_1_with_v1s_words(self) -> None:
        """Z03, silent question 11: v1's sentence, exit code 1."""
        fake = Fake(lambda s: done(1, "", "boom"))
        code, out = run(schedule.show, self.ctx, ps=fake)
        self.assertEqual(code, 1)
        self.assertIn(f"No scheduled task named '{schedule.TASK}'.", out)

    def test_start_runs_the_15_minute_task_once(self) -> None:
        """Z03: start starts the 15-minute task now."""
        fake = Fake()
        code, out = run(schedule.start, self.ctx, ps=fake)
        self.assertEqual(code, 0)
        self.assertEqual(fake.scripts, [f"Start-ScheduledTask -TaskName {schedule.quote(schedule.TASK)}"])
        self.assertIn(f"Started '{schedule.TASK}'.", out)

    def test_a_failed_start_prints_the_error_and_exits_1(self) -> None:
        """Z03, silent question 11."""
        code, out = run(schedule.start, self.ctx, ps=Fake(lambda s: done(5, "", "access denied")), name="T")
        self.assertEqual(code, 1)
        self.assertIn("access denied", out)


class Main(Fixture):
    def test_each_action_does_its_own_script(self) -> None:
        """Z03: `main` sends install, uninstall, show and start where they go, forwarding the name and the arguments."""
        for action, marker in (("install", "Register-ScheduledTask"), ("uninstall", "Unregister-ScheduledTask"),
                               ("show", "Get-ScheduledTaskInfo"), ("start", "Start-ScheduledTask")):
            with self.subTest(action=action):
                fake = Fake(lambda s: done(0, "ok"))
                self.pythonw.write_bytes(b"")
                with mock.patch.object(schedule, "default_pythonw", return_value=self.pythonw):
                    code, _ = run(schedule.main, self.ctx, action, ps=fake, name="Test task", extra_args="--status")
                self.assertEqual(code, 0)
                self.assertIn(marker, fake.text)
                self.assertIn("'Test task'", fake.text)

    def test_an_unknown_action_is_refused(self) -> None:
        """Z03: nothing runs for an action that isn't one of the four."""
        fake = Fake()
        with self.assertRaises(ValueError):
            schedule.main(self.ctx, "delete", ps=fake)
        self.assertEqual(fake.scripts, [])


class Shortcut(Fixture):
    def test_the_shortcut_runs_the_web_page_from_v2s_folder(self) -> None:
        """Z24: "Idea thinkerer v2.lnk" on the desktop, `pythonw.exe -m thinkerer web` in v2's folder."""
        fake = Fake(lambda s: done(0, "C:\\Desktop\\Idea thinkerer v2.lnk\n"))
        code, out = run(schedule.make_shortcut, self.ctx, ps=fake, pythonw=self.pythonw)
        self.assertEqual(code, 0)
        script = fake.scripts[0]
        for part in ("[Environment]::GetFolderPath('Desktop')", "Join-Path $d 'Idea thinkerer v2.lnk'",
                     f"$s.TargetPath = {schedule.quote(str(self.pythonw))}", "$s.Arguments = '-m thinkerer web'",
                     f"$s.WorkingDirectory = {schedule.quote(str(support.CODE))}", "$s.Save()"):
            self.assertIn(part, script)
        self.assertIn("Shortcut created: C:\\Desktop\\Idea thinkerer v2.lnk", out)

    def test_a_folder_is_enough_no_data_root_needed(self) -> None:
        """Z24: `make_shortcut` takes the code folder as well as a context (the `shortcut` command has no --data)."""
        fake = Fake()
        code, _ = run(schedule.make_shortcut, support.CODE, ps=fake, pythonw=self.pythonw)
        self.assertEqual(code, 0)
        self.assertIn(schedule.quote(str(support.CODE)), fake.text)
        self.assertNotIn("--data", fake.text)

    def test_a_folder_with_a_quote_in_its_name(self) -> None:
        """Z24 (silent question 2): the folder is one string."""
        odd = self.root / "it's here"
        fake = Fake()
        run(schedule.make_shortcut, odd, ps=fake, pythonw=self.pythonw)
        self.assertIn("it''s here", fake.text)

    def test_a_failed_call_is_exit_1(self) -> None:
        """Z24, silent question 11: the error is printed and the code is 1."""
        code, out = run(schedule.make_shortcut, self.ctx, ps=Fake(lambda s: done(1, "", "no desktop")), pythonw=self.pythonw)
        self.assertEqual(code, 1)
        self.assertIn("no desktop", out)

    def test_no_pythonw_makes_no_shortcut(self) -> None:
        """Z24 (silent question 7): with no pythonw.exe beside Python, nothing is made."""
        fake = Fake()
        with mock.patch.object(schedule, "default_pythonw", return_value=self.root / "missing" / "pythonw.exe"):
            code, out = run(schedule.make_shortcut, self.ctx, ps=fake)
        self.assertEqual(code, 1)
        self.assertEqual(fake.scripts, [])
        self.assertIn("pythonw.exe not found", out)


class DefaultPs(unittest.TestCase):
    """The default `ps` is the only code here that reaches PowerShell; `subprocess.run` is a fake in these."""

    def test_the_script_goes_on_stdin_as_utf8_and_runs_whole(self) -> None:
        """Z01 (G3 check S11): `powershell -NoProfile -NonInteractive -Command <bootstrap>`, the script as UTF-8 input,
        no console window, a time limit. Windows PowerShell 5.1 read `-Command -` in the console's code page (a path with
        ç or ı arrived garbled) and line by line (a failed first line didn't stop it, and the exit code was the last
        line's), so the bootstrap reads stdin as UTF-8 itself, runs it whole, writes its output as UTF-8 and exits with 1
        when the script's last statement failed, as v1's `-Command <script>` did."""
        calls: list[tuple[list[str], dict[str, Any]]] = []

        def fake_run(command: list[str], **kw: Any) -> "subprocess.CompletedProcess[str]":
            calls.append((command, kw))
            return done(0, "out")

        script = "$p = 'C:\\Kullanıcılar\\çalışma\\v2'\nGet-Date"
        with mock.patch.object(schedule.subprocess, "run", fake_run):
            got = schedule.run_powershell(script)
        self.assertEqual(got.stdout, "out")
        command, kw = calls[0]
        self.assertEqual(command[:4], ["powershell", "-NoProfile", "-NonInteractive", "-Command"])
        self.assertEqual(command[4], schedule.BOOTSTRAP)
        self.assertNotEqual(command[4], "-")
        boot = schedule.BOOTSTRAP
        self.assertEqual(boot, "[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); Invoke-Expression "
                               "(([IO.StreamReader]::new([Console]::OpenStandardInput(), [Text.UTF8Encoding]::new($false))"
                               '.ReadToEnd()) + "`nif (-not `$?) { exit 1 }")')
        self.assertEqual((kw["input"], kw["encoding"], kw["errors"], kw["text"]), (script, "utf-8", "replace", True))
        self.assertEqual(kw["creationflags"], schedule.NO_WINDOW)
        self.assertTrue(kw["capture_output"])
        self.assertIsNotNone(kw.get("timeout"))

    def test_powershell_missing_or_stuck_is_a_failed_call(self) -> None:
        """Z01, silent question 11: no PowerShell, or one that takes too long, is exit code 1 with a message, not a crash."""
        for error in (FileNotFoundError("no powershell"), subprocess.TimeoutExpired("powershell", 1)):
            with self.subTest(error=type(error).__name__):
                with mock.patch.object(schedule.subprocess, "run", side_effect=error):
                    got = schedule.run_powershell("x")
                self.assertEqual(got.returncode, 1)
                self.assertTrue(got.stderr)


if __name__ == "__main__":
    unittest.main()
