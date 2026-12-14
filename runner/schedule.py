"""Install, remove or inspect the Windows scheduled tasks that start the idle scheduler.

  python runner\\schedule.py install      both tasks (below)
  python runner\\schedule.py uninstall    both tasks
  python runner\\schedule.py show         state, last result, next run, settings
  python runner\\schedule.py start        start the 15-minute task once now

Testing: --name "<other task name>" --args "<idle_runner arguments>" makes a separate task, for
example one that only runs --status (and no wake task).

What the tasks do (SPEC.md 4.1):
- "Claude idle scheduler" runs pythonw.exe idle_runner.py (no console window) every 15 minutes,
  indefinitely, only while you're logged on (Interactive). It never wakes the PC, and skips the runs
  it missed while the PC was off or asleep.
- "Claude idle scheduler (wake)" runs idle_runner.py --soon wake about a minute after you log on,
  unlock the PC or wake it from sleep: those are as big an interruption as turning the PC on, so
  the scheduler checks afresh instead of waiting for the next 15-minute point (the user's request
  of 2026-12-05). If Windows refuses the wake-from-sleep trigger, logon and unlock remain.
- both run on battery when config.toml [runs] run_on_battery = true (the default), one instance at
  a time, and stop a pass still running past its runs' longest time (time_limit, from config.toml).
  idle_runner's lock keeps their passes from overlapping.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import NOWIN, ROOT, RUNNER, python_exe   # noqa: E402
from config import load_config                       # noqa: E402

TASK = "Claude idle scheduler"
WAKE_TASK = TASK + " (wake)"
TS = r"ROOT\Microsoft\Windows\TaskScheduler"
# Kernel-Power's "the system has resumed from sleep" (event 1 of Power-Troubleshooter, System log)
RESUMED = ("<QueryList><Query Id='0' Path='System'><Select Path='System'>*[System[Provider"
           "[@Name='Microsoft-Windows-Power-Troubleshooter'] and EventID=1]]</Select></Query></QueryList>")


def ps(script: str) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                          capture_output=True, text=True, creationflags=NOWIN)


def q(text: str) -> str:
    """A PowerShell single-quoted string."""
    return "'" + str(text).replace("'", "''") + "'"


def common_parts(extra_args: str) -> str | None:
    """PowerShell defining $a (the action), $s (settings) and $p (principal), or None without pythonw."""
    pythonw = Path(python_exe()).with_name("pythonw.exe")
    if not pythonw.exists():
        print(f"pythonw.exe not found next to {python_exe()}")
        return None
    runs = load_config()["runs"]
    battery = "-AllowStartIfOnBatteries -DontStopIfGoingOnBatteries" if runs["run_on_battery"] else ""
    argument = f'"{RUNNER / "idle_runner.py"}" {extra_args}'.strip()
    return f"""
$user = "$env:USERDOMAIN\\$env:USERNAME"
$a = New-ScheduledTaskAction -Execute {q(pythonw)} -Argument {q(argument)} -WorkingDirectory {q(ROOT)}
$s = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes {time_limit(runs)}) {battery}
$p = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
"""


def time_limit(runs: dict) -> int:
    """Minutes Windows lets one pass run: every run it may chain (each up to max_run_minutes plus the
    wrap-up's grace), plus half an hour for probes and keeping bases warm. A fixed 75 cut off passes
    of 2-3 long runs (Gemini review 12-14)."""
    return runs["max_runs_per_trigger"] * (runs["max_run_minutes"] + runs["wrap_up_grace_minutes"]) + 30


def register(name: str, triggers: str) -> str:
    return (f"Register-ScheduledTask -TaskName {q(name)} -Action $a -Trigger {triggers} -Settings $s -Principal $p "
            "-Description 'Idle-quota scheduler (C:\\Projects\\_claude). Remove with: python runner\\schedule.py "
            "uninstall' -Force | Out-Null\n")


def install(name: str, extra_args: str) -> int:
    parts = common_parts(extra_args)
    if parts is None:
        return 1
    out = ps(parts + "$t = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) "
                     "-RepetitionInterval (New-TimeSpan -Minutes 15)\n" + register(name, "$t"))
    if out.returncode != 0:
        print(out.stderr.strip())
        return 1
    print(f"Installed scheduled task '{name}'.")
    code = install_wake() if name == TASK else 0
    print()
    return show(name) or code


def install_wake() -> int:
    """The second task: a check about a minute after logon, unlock and wake from sleep."""
    parts = common_parts("--soon wake")
    if parts is None:
        return 1
    triggers = f"""
$logon = New-ScheduledTaskTrigger -AtLogOn -User $user
$logon.Delay = 'PT1M'
$unlock = New-CimInstance -CimClass (Get-CimClass -Namespace {q(TS)} -ClassName MSFT_TaskSessionStateChangeTrigger) -ClientOnly
$unlock.StateChange = 8
$unlock.UserId = $user
$unlock.Delay = 'PT1M'
$unlock.Enabled = $true
$resume = New-CimInstance -CimClass (Get-CimClass -Namespace {q(TS)} -ClassName MSFT_TaskEventTrigger) -ClientOnly
$resume.Subscription = {q(RESUMED)}
$resume.Delay = 'PT1M'
$resume.Enabled = $true
"""
    out = ps(parts + triggers + register(WAKE_TASK, "@($logon, $unlock, $resume)"))
    if out.returncode != 0:
        print(f"Windows refused the wake-from-sleep trigger ({out.stderr.strip()[:200]}); "
              "installing logon and unlock only.")
        out = ps(parts + triggers + register(WAKE_TASK, "@($logon, $unlock)"))
    if out.returncode != 0:
        print(out.stderr.strip())
        return 1
    print(f"Installed scheduled task '{WAKE_TASK}'.")
    return 0


def uninstall(name: str) -> int:
    code = 0
    for task in (name, WAKE_TASK) if name == TASK else (name,):
        out = ps(f"Unregister-ScheduledTask -TaskName {q(task)} -Confirm:$false")
        print(f"Removed scheduled task '{task}'." if out.returncode == 0 else out.stderr.strip())
        code = code or out.returncode
    return code


def start(name: str) -> int:
    out = ps(f"Start-ScheduledTask -TaskName {q(name)}")
    print(f"Started '{name}'." if out.returncode == 0 else out.stderr.strip())
    return out.returncode


def show(name: str) -> int:
    script = f"""
$t = Get-ScheduledTask -TaskName {q(name)} -ErrorAction Stop
$i = Get-ScheduledTaskInfo -TaskName {q(name)}
"state:            $($t.State)"
"runs:             $($t.Actions[0].Execute) $($t.Actions[0].Arguments)"
"repeats every:    $($t.Triggers[0].Repetition.Interval) for $(if ($t.Triggers[0].Repetition.Duration) {{ $t.Triggers[0].Repetition.Duration }} else {{ 'ever' }})"
"logon type:       $($t.Principal.LogonType)"
"on battery:       start=$(-not $t.Settings.DisallowStartIfOnBatteries) keep running=$(-not $t.Settings.StopIfGoingOnBatteries)"
"wakes the PC:     $($t.Settings.WakeToRun)    catches up missed runs: $($t.Settings.StartWhenAvailable)"
"time limit:       $($t.Settings.ExecutionTimeLimit)    instances: $($t.Settings.MultipleInstances)"
"last run:         $($i.LastRunTime)  result: $($i.LastTaskResult)"
"next run:         $($i.NextRunTime)"
"""
    out = ps(script)
    print(out.stdout.rstrip() if out.returncode == 0 else f"No scheduled task named '{name}'.")
    if name == TASK:
        print()
        show_wake()
    return out.returncode


def show_wake() -> int:
    script = f"""
$t = Get-ScheduledTask -TaskName {q(WAKE_TASK)} -ErrorAction Stop
$i = Get-ScheduledTaskInfo -TaskName {q(WAKE_TASK)}
"{WAKE_TASK}: $($t.State)"
"runs:             $($t.Actions[0].Execute) $($t.Actions[0].Arguments)"
foreach ($x in $t.Triggers) {{
  $what = switch ($x.CimClass.CimClassName) {{
    'MSFT_TaskLogonTrigger' {{ 'logon' }}
    'MSFT_TaskSessionStateChangeTrigger' {{ "session change $($x.StateChange) (8 = unlock)" }}
    'MSFT_TaskEventTrigger' {{ 'wake from sleep (Power-Troubleshooter event 1)' }}
    default {{ $x.CimClass.CimClassName }}
  }}
  "trigger:          $what, delay $($x.Delay)"
}}
"last run:         $($i.LastRunTime)  result: $($i.LastTaskResult)"
"""
    out = ps(script)
    print(out.stdout.rstrip() if out.returncode == 0 else f"No scheduled task named '{WAKE_TASK}'.")
    return out.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["install", "uninstall", "show", "start"])
    parser.add_argument("--name", default=TASK, help=f"task name (default: {TASK})")
    parser.add_argument("--args", default="", help="extra idle_runner.py arguments (testing)")
    a = parser.parse_args()
    return {"install": lambda: install(a.name, a.args), "uninstall": lambda: uninstall(a.name),
            "show": lambda: show(a.name), "start": lambda: start(a.name)}[a.command]()


if __name__ == "__main__":
    sys.exit(main())
