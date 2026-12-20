# Step 30 report: Engine API and Windows tasks

## Built
- `v2\thinkerer\engine\api.py` (new, 129 lines, passes `mypy --strict`): the engine's face for the web.
  - `queue(ctx, hooks, world, *, now)`: `trigger.load_config` (the user's settings applied for `now`), the saved reading
    (`usage.load`) and `trigger.plan` with a dry pass's options (no `--only`, no `--target`, PAUSE read now). A test runs a real
    dry pass (`trigger.run` with `dry_run`) and compares the "Candidate tasks:" line it prints with the one made from
    `api.queue`, paused and not.
  - `next_chance(cfg, reading, now)`: the reset less `spend_zone_minutes`, or `now` inside the zone; `None` with no live
    window (no reading, no 5-hour window, or a reset that is `now` or past).
  - `now_running(ctx)`: both lanes' current files, kept while the `pid` is a real positive int (not a bool) and alive.
  - `start_task` / `start_pass`: build `[pythonw, "-m", "thinkerer", "pass", "--data", <root>, "--soon", "ui", "--force",
    "--only", <kind>, "--target", <target>]` (or `--soon <why>`) as one list. `kind` is checked against
    `__main__.TASK_KINDS`, `why` against `__main__.SOON_WHY`, and `target` must be text, not empty, at most 400 characters, with
    no CR, LF or NUL; else `ValueError` and nothing starts. `spawn` is a parameter; the default is `api.detach`
    (v1's flags, as `trigger.spawn_pass`: detached, new group, no window, breakaway first and again without it; raises the
    `OSError` when both fail).
  - `pause` (writes `PAUSE`, then `state.clear_run_now` under its lock), `resume` (removes it; none is fine), `paused`
    (`trigger.is_paused`: the file exists, whatever it holds).
- `v2\thinkerer\engine\schedule.py` (new, 262 lines): v1's PowerShell with v2's names (`Idea thinkerer v2`, `... (wake)`,
  shortcut `Idea thinkerer v2.lnk`; call 3). The action is `pythonw.exe -m thinkerer pass --data "<root>" [extra args]` with
  working folder `ctx.code`; settings, principal, triggers, the wake task with its fallback to logon and unlock, `-Force`,
  `time_limit` and the battery flags are v1's. `install`, `uninstall`, `show`, `start`, `make_shortcut`, `main`, all taking
  `ps` (default `run_powershell`) and, where it matters, `pythonw`, `name`, `extra_args`.
- `v2\thinkerer\__main__.py`: `schedule <install|uninstall|show|start>` (`run_schedule`: loads the context, exit 1 with the
  reason when there is no data root, forwards `--name` and `--args`) and `shortcut` (`run_shortcut`: `schedule.make_shortcut`
  on v2's folder, no `--data`) are built; both left `BUILT_IN_STEP`.
- Tests (written first; each docstring names its FEATURES lines first):
  - `v2\tests\test_api.py` (new, 18 tests): the queue equals a dry pass's (paused and not), the settings and the hold, nothing
    written; the next chance; live runs only; command lines (one list item whatever the target holds, every kind, accepted by
    `check_pass`), every refusal, the default detach with a fake `popen`, pause and resume (incl. a broken PAUSE file).
  - `v2\tests\test_schedule.py` (new, 35 tests): names, `quote`, `time_limit`, the install script's settings against v1's
    fragments written out, battery flags and time limit following the config, the wake task, its fallback and failures, a test
    task (`--name`, `--args`), paths with `'` and spaces, installing twice, uninstall, show, start, `main`, the shortcut (from a
    `Context` or a folder), and the default `ps` with a fake `subprocess.run`.
  - `v2\tests\test_main.py`: `NotBuiltTests.CASES` drops `shortcut` and `schedule show` (both are built now); new class
    `ScheduleCommandTests` (5 tests: forwarding, the four actions, no data root, the shortcut with no data root, its exit code).
- Acceptance: `python -m unittest acceptance.test_step30` from `v2\tests\`: Ran 9 tests, OK (none skipped).
- Whole suite: `python -m unittest discover -s v2\tests` from the worktree root: Ran 1389 tests, OK (skipped=2; both skips are
  the symbolic-link tests of earlier steps, "this account can't make symbolic links").
- No test makes or changes a task or shortcut: every one passes a fake `ps`; nothing installs.

## v1 code reused and why
- v1's `schedule.py` (all of it) and `webui.make_shortcut`: the PowerShell, the settings, `time_limit`, v1's sentences ("Installed
  scheduled task", "Removed scheduled task", "Started", "No scheduled task named", "Windows refused the wake-from-sleep trigger
  (...); installing logon and unlock only."). It was already the best answer, and the settings are what the brief compares.
  Rewritten: the module takes a `Context` and a `ps` parameter instead of reading globals and calling PowerShell itself, the
  action is v2's command, and the description names no folder.

## Calls the brief didn't settle
- **`start_task` refuses an empty or blank target** (and a non-text one), besides the brief's one line of at most 400 characters:
  `--target ""` would match nothing.
- **A target that starts with `-` and has no space** (e.g. `-x`) is passed as a list item as the acceptance test requires
  (`"--target", target`, not `--target=...`), and `argparse` then refuses the pass (exit 2) instead of taking it as the value.
  Targets are proposal files, work ids and inbox lines; none of those start that way. Not guarded.
- **`api.detach`** is a public function (the default of `spawn`), with a `popen` parameter for the tests; it reuses `trigger`'s
  flags (`DETACHED`, `NEW_GROUP`, `NO_WINDOW`, `BREAKAWAY`). `start_task` is not for the reply lane (`reply` is not in
  `TASK_KINDS`; it starts with `--soon message`).
- **`api.queue` builds the dry pass's `Namespace` itself** (`dry_run=True`, `force=False`, no `--only`, no `--target`); with a
  dry run a skipped check isn't recorded, so asking for the queue writes no record.
- **The default `ps` has a 120-second timeout** and turns a missing PowerShell or a timeout into a failed call (exit code 1 and a
  message on stderr), not an exception.
- **`install` and `make_shortcut` check `pythonw.exe` only when they choose it** (beside `sys.executable`; none there: v1's
  "pythonw.exe not found" message and exit 1, nothing registered). A `pythonw` the caller gives is used as it is, as the
  acceptance test needs (a temporary folder).
- **Exit codes are 0 or 1**: v1 returned PowerShell's own code from `show`, `start` and `uninstall`; silent question 11 says 1.
- **`schedule.main` raises `ValueError` for another action**; argparse already limits the command line to the four.
- **`schedule` needs a data root** (the context): the task's command names it. `uninstall`, `show` and `start` don't use it, but
  the brief's signatures take a `Context`.
- **`--args` with a value that starts with `--`** must be written `--args=--status` (argparse, as in v1).
- **The task's description** is "Idea thinkerer v2 (idle-quota scheduler). Remove with: python -m thinkerer schedule uninstall":
  v1's names its folder, v2's none.
- **The script goes to PowerShell on stdin, encoded as UTF-8** (the brief). Windows PowerShell 5.1 reads redirected input in the
  console's code page, so a data root or code folder with letters outside ASCII might arrive garbled. Untested (no real
  PowerShell runs here); if it shows up at the switch, the fix is `-EncodedCommand` in `run_powershell` alone.
- **The shortcut has no `--data`**: `python -m thinkerer web` finds its data root from `THINKERER_DATA` or `local.toml`, as the
  brief says.

## Not done
- Nothing installs the tasks or the shortcut (the brief: at the switch). `api` and `schedule` are not run against a real PowerShell.
- `web` is still built in step 62.

## Disagreements with SPEC.md
- None found.

## Tools
- Python 3.13.15, mypy 2.5.0; nothing installed.
