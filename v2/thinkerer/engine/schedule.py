"""The Windows scheduled tasks that start a pass, and the desktop shortcut (G3 brief, step 30; SPEC 4.1, 5.7). Model: v1's
`runner\\schedule.py` and `webui.make_shortcut`, with v2's names and v2's command (`pythonw.exe -m thinkerer pass --data <root>`
in v2's folder).

  python -m thinkerer schedule install      both tasks (below)
  python -m thinkerer schedule uninstall    both tasks
  python -m thinkerer schedule show         state, last result, next run, settings
  python -m thinkerer schedule start        start the 15-minute task once now

- "Idea thinkerer v2" runs a pass every 15 minutes, indefinitely, only while the user is logged on (Interactive, limited
  rights). It never wakes the PC and skips the runs it missed while the PC was off or asleep.
- "Idea thinkerer v2 (wake)" runs `pass --soon wake` about a minute after logon, unlock or wake from sleep. If Windows refuses
  the wake-from-sleep trigger, logon and unlock remain.
- Both run on battery when `[runs] run_on_battery` is on, one instance at a time, and are stopped by Windows after `time_limit`.

The PowerShell goes through `ps`, a parameter: a function that runs a script and gives its result. The default runs
PowerShell with the script on stdin (as UTF-8); the tests give a fake that records the scripts and registers nothing. Nothing in G3
installs anything: the names differ from v1's, so v1's task keeps working beside v2's.
"""
from __future__ import annotations

import math
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from ..context import Context

TASK = "Idea thinkerer v2"
WAKE_TASK = TASK + " (wake)"
SHORTCUT = "Idea thinkerer v2"
TS = r"ROOT\Microsoft\Windows\TaskScheduler"
# Kernel-Power's "the system has resumed from sleep" (event 1 of Power-Troubleshooter, System log)
RESUMED = ("<QueryList><Query Id='0' Path='System'><Select Path='System'>*[System[Provider"
           "[@Name='Microsoft-Windows-Power-Troubleshooter'] and EventID=1]]</Select></Query></QueryList>")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# Windows PowerShell 5.1 reads a script given as `-Command -` in the console's code page (a path with ç or ı arrives
# garbled) and runs it line by line (an error that should stop it doesn't). So the command reads stdin as UTF-8 itself and
# runs it whole, its output in UTF-8 too, and ends with exit code 1 when the script's last statement failed, as v1's
# `-Command <script>` did (G3 check S11; checked by hand on 2026-12-20, PowerShell 5.1). `-EncodedCommand` would carry
# the text too, but makes PowerShell write its errors as CLIXML, which `install` and `show` print.
UTF8 = "[Text.UTF8Encoding]::new($false)"
LAST_FAILED = '"`nif (-not `$?) { exit 1 }"'            # a PowerShell string: a line added after the script's own
BOOTSTRAP = (f"[Console]::OutputEncoding = {UTF8}; Invoke-Expression "
             f"(([IO.StreamReader]::new([Console]::OpenStandardInput(), {UTF8}).ReadToEnd()) + {LAST_FAILED})")
POWERSHELL = ["powershell", "-NoProfile", "-NonInteractive", "-Command", BOOTSTRAP]
PS_TIMEOUT = 120.0          # seconds a PowerShell call may take
BASE_MINUTES = 30           # a pass's time for probes and keeping bases warm, on top of its runs (v1)
FAILED = 1

Ps = Callable[[str], "subprocess.CompletedProcess[str]"]


def default_pythonw() -> Path:
    """`pythonw.exe` beside the running Python: a task or shortcut with no console window."""
    return Path(sys.executable).with_name("pythonw.exe")


def run_powershell(script: str) -> subprocess.CompletedProcess[str]:
    """The default `ps`: the script on PowerShell's stdin as UTF-8, read and run whole by `BOOTSTRAP` (a terminating error
    stops it; the exit code is 1 when its last statement failed, as v1's), its output read as UTF-8; no window. PowerShell
    missing or taking over `PS_TIMEOUT`
    seconds is a failed call (exit code 1 and a message), not an exception."""
    try:
        return subprocess.run(POWERSHELL, input=script, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              creationflags=NO_WINDOW, timeout=PS_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as err:
        return subprocess.CompletedProcess(POWERSHELL, FAILED, "", f"PowerShell did not run: {type(err).__name__}: {err}")


def quote(text: str) -> str:
    """A PowerShell single-quoted string (v1's `q`)."""
    return "'" + str(text).replace("'", "''") + "'"


def time_limit(runs: Mapping[str, Any]) -> int:
    """Z01, v1's: minutes Windows lets one pass run: every run it may chain (each up to `max_run_minutes` plus the wrap-up's
    grace), plus half an hour for probes and keeping bases warm."""
    return int(math.ceil(runs["max_runs_per_trigger"] * (runs["max_run_minutes"] + runs["wrap_up_grace_minutes"]) + BASE_MINUTES))


def common_parts(ctx: Context, pythonw: Path, extra_args: str) -> str:
    """PowerShell defining `$a` (the action: `pythonw -m thinkerer pass --data <root>` and `extra_args`, in v2's folder), `$s`
    (the settings: one instance at a time, the time limit, the battery flags) and `$p` (the principal: this user, an
    interactive logon, limited rights)."""
    runs = ctx.config["runs"]
    battery = "-AllowStartIfOnBatteries -DontStopIfGoingOnBatteries" if runs["run_on_battery"] else ""
    argument = f'-m thinkerer pass --data "{ctx.data}" {extra_args}'.strip()
    return f"""
$user = "$env:USERDOMAIN\\$env:USERNAME"
$a = New-ScheduledTaskAction -Execute {quote(str(pythonw))} -Argument {quote(argument)} -WorkingDirectory {quote(str(ctx.code))}
$s = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes {time_limit(runs)}) {battery}
$p = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
"""


def register(name: str, triggers: str) -> str:
    """The line that makes (or, with -Force, replaces) a task from `$a`, `$s` and `$p`."""
    return (f"Register-ScheduledTask -TaskName {quote(name)} -Action $a -Trigger {triggers} -Settings $s -Principal $p "
            "-Description 'Idea thinkerer v2 (idle-quota scheduler). Remove with: python -m thinkerer schedule "
            "uninstall' -Force | Out-Null\n")


def _pythonw_to_use(pythonw: Path | None) -> Path | None:
    """The `pythonw.exe` to use: the one given as it is, else the one beside Python; None (with a message) when that isn't there."""
    if pythonw is not None:
        return pythonw
    found = default_pythonw()
    if found.exists():
        return found
    print(f"pythonw.exe not found next to {sys.executable}")
    return None


def install(ctx: Context, *, ps: Ps | None = None, pythonw: Path | None = None, name: str | None = None,
            extra_args: str = "") -> int:
    """Z01, Z02: the 15-minute task, then (for v2's own task name) the wake task, then `show`. Installing twice replaces the tasks.
    Exit code 0, or 1 with the error printed."""
    run = ps or run_powershell
    exe = _pythonw_to_use(pythonw)
    if exe is None:
        return FAILED
    name = name or TASK
    parts = common_parts(ctx, exe, extra_args)
    out = run(parts + "$t = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) "
                      "-RepetitionInterval (New-TimeSpan -Minutes 15)\n" + register(name, "$t"))
    if out.returncode != 0:
        print(out.stderr.strip())
        return FAILED
    print(f"Installed scheduled task '{name}'.")
    code = install_wake(ctx, run, exe) if name == TASK else 0
    print()
    return show(ctx, ps=run, name=name) or code


def install_wake(ctx: Context, run: Ps, pythonw: Path) -> int:
    """Z02: the second task, a pass about a minute after logon, unlock and wake from sleep; without the wake trigger when Windows
    refuses it."""
    parts = common_parts(ctx, pythonw, "--soon wake")
    triggers = f"""
$logon = New-ScheduledTaskTrigger -AtLogOn -User $user
$logon.Delay = 'PT1M'
$unlock = New-CimInstance -CimClass (Get-CimClass -Namespace {quote(TS)} -ClassName MSFT_TaskSessionStateChangeTrigger) -ClientOnly
$unlock.StateChange = 8
$unlock.UserId = $user
$unlock.Delay = 'PT1M'
$unlock.Enabled = $true
$resume = New-CimInstance -CimClass (Get-CimClass -Namespace {quote(TS)} -ClassName MSFT_TaskEventTrigger) -ClientOnly
$resume.Subscription = {quote(RESUMED)}
$resume.Delay = 'PT1M'
$resume.Enabled = $true
"""
    out = run(parts + triggers + register(WAKE_TASK, "@($logon, $unlock, $resume)"))
    if out.returncode != 0:
        print(f"Windows refused the wake-from-sleep trigger ({out.stderr.strip()[:200]}); "
              "installing logon and unlock only.")
        out = run(parts + triggers + register(WAKE_TASK, "@($logon, $unlock)"))
    if out.returncode != 0:
        print(out.stderr.strip())
        return FAILED
    print(f"Installed scheduled task '{WAKE_TASK}'.")
    return 0


def uninstall(ctx: Context, *, ps: Ps | None = None, name: str | None = None) -> int:
    """Z03: remove the task (and, for v2's own, its wake task). Each is tried; the code is 1 if any couldn't be removed."""
    run = ps or run_powershell
    name = name or TASK
    code = 0
    for task in (name, WAKE_TASK) if name == TASK else (name,):
        out = run(f"Unregister-ScheduledTask -TaskName {quote(task)} -Confirm:$false")
        print(f"Removed scheduled task '{task}'." if out.returncode == 0 else out.stderr.strip())
        code = code or (0 if out.returncode == 0 else FAILED)
    return code


def start(ctx: Context, *, ps: Ps | None = None, name: str | None = None) -> int:
    """Z03: start the 15-minute task once now."""
    run = ps or run_powershell
    name = name or TASK
    out = run(f"Start-ScheduledTask -TaskName {quote(name)}")
    print(f"Started '{name}'." if out.returncode == 0 else out.stderr.strip())
    return 0 if out.returncode == 0 else FAILED


def show(ctx: Context, *, ps: Ps | None = None, name: str | None = None) -> int:
    """Z03: the task's state, action, repetition, logon type, battery and wake settings, time limit, last and next run; for v2's
    own task, the wake task's triggers after it."""
    run = ps or run_powershell
    name = name or TASK
    script = f"""
$t = Get-ScheduledTask -TaskName {quote(name)} -ErrorAction Stop
$i = Get-ScheduledTaskInfo -TaskName {quote(name)}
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
    out = run(script)
    print(out.stdout.rstrip() if out.returncode == 0 else f"No scheduled task named '{name}'.")
    if name == TASK:
        print()
        show_wake(run)
    return 0 if out.returncode == 0 else FAILED


def show_wake(run: Ps) -> int:
    script = f"""
$t = Get-ScheduledTask -TaskName {quote(WAKE_TASK)} -ErrorAction Stop
$i = Get-ScheduledTaskInfo -TaskName {quote(WAKE_TASK)}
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
    out = run(script)
    print(out.stdout.rstrip() if out.returncode == 0 else f"No scheduled task named '{WAKE_TASK}'.")
    return 0 if out.returncode == 0 else FAILED


def make_shortcut(ctx: Context | Path, *, ps: Ps | None = None, pythonw: Path | None = None) -> int:
    """Z24: "Idea thinkerer v2.lnk" on the desktop, running `pythonw.exe -m thinkerer web` in v2's folder. `ctx` may be the code
    folder itself (the `shortcut` command has no data root). Exit code 0, or 1 with the error printed."""
    run = ps or run_powershell
    code = ctx.code if isinstance(ctx, Context) else Path(ctx)
    exe = _pythonw_to_use(pythonw)
    if exe is None:
        return FAILED
    script = f"""
$d = [Environment]::GetFolderPath('Desktop')
$p = Join-Path $d {quote(SHORTCUT + '.lnk')}
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($p)
$s.TargetPath = {quote(str(exe))}
$s.Arguments = '-m thinkerer web'
$s.WorkingDirectory = {quote(str(code))}
$s.Description = 'Open the idea thinkerer v2 page (idle scheduler)'
$s.Save()
$p
"""
    out = run(script)
    if out.returncode != 0:
        print(out.stderr.strip())
        return FAILED
    print(f"Shortcut created: {out.stdout.strip()}")
    return 0


def main(ctx: Context, action: str, *, ps: Ps | None = None, name: str | None = None, extra_args: str = "") -> int:
    """`python -m thinkerer schedule <action>`: install (with `extra_args` for a test task), uninstall, show or start."""
    if action == "install":
        return install(ctx, ps=ps, name=name, extra_args=extra_args)
    if action == "uninstall":
        return uninstall(ctx, ps=ps, name=name)
    if action == "show":
        return show(ctx, ps=ps, name=name)
    if action == "start":
        return start(ctx, ps=ps, name=name)
    raise ValueError(f"not an action: {action!r}")
