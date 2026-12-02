"""Install, remove or inspect the Windows scheduled task that starts the idle scheduler.

  python runner\\schedule.py install      every 15 minutes while you're logged on
  python runner\\schedule.py uninstall
  python runner\\schedule.py show         state, last result, next run, settings
  python runner\\schedule.py start        start it once now

Testing: --name "<other task name>" --args "<idle_runner arguments>" makes a separate task, for
example one that only runs --status.

What the task does (SPEC.md 4.1):
- runs pythonw.exe idle_runner.py, so no console window appears
- repeats every 15 minutes, indefinitely, only while you're logged on (Interactive)
- never wakes the PC, and skips runs it missed while the PC was off or asleep
- runs on battery when config.toml [runs] run_on_battery = true (the default)
- one instance at a time, and stops anything still running after 75 minutes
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


def ps(script: str) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                          capture_output=True, text=True, creationflags=NOWIN)


def q(text: str) -> str:
    """A PowerShell single-quoted string."""
    return "'" + str(text).replace("'", "''") + "'"


def install(name: str, extra_args: str) -> int:
    pythonw = Path(python_exe()).with_name("pythonw.exe")
    if not pythonw.exists():
        print(f"pythonw.exe not found next to {python_exe()}")
        return 1
    battery = "-AllowStartIfOnBatteries -DontStopIfGoingOnBatteries" if load_config()["runs"]["run_on_battery"] else ""
    argument = f'"{RUNNER / "idle_runner.py"}" {extra_args}'.strip()
    script = f"""
$a = New-ScheduledTaskAction -Execute {q(pythonw)} -Argument {q(argument)} -WorkingDirectory {q(ROOT)}
$t = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 15)
$s = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 75) {battery}
$p = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\\$env:USERNAME" -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName {q(name)} -Action $a -Trigger $t -Settings $s -Principal $p `
  -Description 'Idle-quota scheduler (C:\\Projects\\_claude). Remove with: python runner\\schedule.py uninstall' -Force | Out-Null
"""
    out = ps(script)
    if out.returncode != 0:
        print(out.stderr.strip())
        return 1
    print(f"Installed scheduled task '{name}'.")
    return show(name)


def uninstall(name: str) -> int:
    out = ps(f"Unregister-ScheduledTask -TaskName {q(name)} -Confirm:$false")
    print(f"Removed scheduled task '{name}'." if out.returncode == 0 else out.stderr.strip())
    return out.returncode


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
