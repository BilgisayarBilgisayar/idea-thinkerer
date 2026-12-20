# Step 24 report: A Claude run: the process

## Built
- `v2\thinkerer\engine\claude.py` (second part; about 605 lines in all, passes `mypy --strict`): `run`, `kill_tree`,
  `bash_commands`, `command_record`, `probe`, and four helpers the brief didn't list: `child_env`, `program`, the reader class
  `_Stream`, and `_claim` (the run id's folder and log). `run` is v1's loop on step 22's `watch.tick` (real clock, every `poll`
  seconds), with `usage.save` for each rate-limit event, step 23's per-run files, the lane's current file through
  `store.runs.write_current` (v1's fields plus `lane`, `cost_key` and the spec's meta, cleared at the end), the log through
  `files.open_log`, and PAUSE at `<data>\PAUSE`.
- `v2\thinkerer\engine\wsl.py` (second part; about 238 lines in all): `CHECK_EVERY`, `RECHECK_NOT_READY`, `CHECK_SCRIPT`,
  `LOGIN_HELP`, `parse_check`, `verdict`, `state_path`, `cached`, `check`, `status`, `login_failed` (and `EXPIRED`, the one
  sentence they share).
- `v2\thinkerer\store\files.py`: `open_log(path) -> TextIO` (the one new writer; `OnlyFilesWrites` is green).
- Tests: `v2\tests\test_claude.py` (+40 tests: the run and its files, lanes, the stream, results, wrap-up and kill, Ubuntu,
  can't-start cases, run id clashes, crashes, kill_tree, child_env, probe, B027, B028), `v2\tests\test_wsl.py` (+14: v1's
  ReadinessTests on the cache, the cache's odd cases), `v2\tests\test_files.py` (+3: `open_log`). Docstrings name B027, B028,
  R025-R028, Z20, Z21, S025, S029, Q035 or the call first.
- Acceptance: `python -m unittest acceptance.test_step24` from `v2\tests\`: Ran 7 tests, OK (none skipped).
- Whole suite (`python -m unittest discover -s v2\tests` from the worktree root): Ran 1034 tests, OK (skipped=8: the acceptance
  files of steps 25-30 and the symlink test).

## v1 code reused and why
- `claude_run.run`'s loop and sentences, `command_record`, `bash_commands`, `probe`, `_kill_tree`, and `wsl.py`'s `CHECK_SCRIPT`,
  `LOGIN_HELP`, `parse_check`, `verdict`, `check`, `status`, `cached`, `login_failed` are v1's logic and words (SPEC 10's shadow
  comparison reads them). Rewritten: typing; the loop's decisions live in step 22's `watch`; per-run files and lane files; every
  parameter the tests replace (`popen`, `run`, `exe`, `ubuntu`, `last_activity`); and defensive reading of numbers and stream
  lines (RECIPE 8.1).

## Calls the brief didn't settle
- **`open_log` uses mode "x"**: a log that exists is a `FileExistsError`, so the id clash (call 14) is found atomically; the
  folder is made first.
- **A run id clash** is: the run-files folder exists (`run_files` raises `FileExistsError`) or the log exists. A clash removes
  only what this attempt made, waits for the next second (`time.time() % 1` plus 10 ms), takes a new `started` and the new id;
  three ids in all, then the stop `error: no free run id (a run with the same id already exists)` (new sentence).
- **A missing program** (no bundled claude.exe, an explicit `exe` that is empty, blank, or whose first word is neither a file nor
  on PATH) gives v1's one sentence `error: no claude.exe under .vscode\extensions`. A `popen` `OSError` gives the new
  `error: Claude Code could not be started (<strerror>)`; a file that can't be made, `error: the run's files could not be made
  (<type>)`; a bad run id (`ValueError`), `error: bad run id: ...`. An Ubuntu without Claude's place (`command` raises) is
  v1's "never reached Claude: Ubuntu isn't ready (<reason>)". All leave no log, no run files and no current file.
- **The prompt goes in from its own thread**, so a process that never reads stdin can still be killed (v1 wrote in the loop's
  thread). The poll sleeps with `proc.wait(timeout=poll)`, so a finished run ends at once (v1 slept the full 2 seconds first).
- **stderr** is read in chunks and only its last 8,000 bytes are held; the result keeps the last 2,000 characters.
- **A stream line** that is JSON but not an object is logged as `{"raw": ...}` too; a lone surrogate escape is logged in ASCII
  form; a failing line (or a lock held on `usage.json`) is logged with `ctx.log.warning` and the pipe is still drained.
- **The current file's fields**: `cost_key` defaults to the spec's kind; the spec's `meta` comes next, and the run's own fields
  (`run_id`, `kind`, `log`, `started`, `cwd`, `model`, `effort`, `pid`, `max_thinking_tokens`, `lane`) are written last, so a
  meta key can't overwrite them (v1 let meta win).
- **The current file is cleared only on a normal end** (`clear_current`, by run id); a crash leaves it for step 27's recovery. The
  `finally` kills a process still running and removes the run's folder; the log is closed by its reader (or by the `finally`
  if the reader never started).
- **Ubuntu check inside `run`**: `ubuntu` (given) else `wsl.status(ctx, ctx.clock())`; ready means `ready is True`. `kill` calls
  `wsl.stop_runs(state, wsl.to_linux(settings path))`; a login failure calls `wsl.login_failed(ctx, ctx.clock())`.
- **`wsl.cached`** drops `login`, `checked` and `login_failed` that aren't a finite time in (0, `LATEST`]; `status` treats a
  `checked` in the future as stale and checks again. `check` and `login_failed` take `ctx.lock("ubuntu")` around the write only
  (the 90-second script runs outside the lock). `check` also turns any other `OSError` or `SubprocessError` of wsl.exe into a
  "not ready" answer ("wsl.exe could not be run (<type>)"). `parse_check` strips a trailing `\r`.
- **`probe`** takes its reading time from `ctx.clock()`; the model is `[models] probe` (Haiku if missing); `popen` replaces
  `subprocess.run`, with `communicate(timeout=120)`; on a timeout it kills the tree and says "the probe timed out".
- **`kill_tree`** ignores a pid that isn't a positive int, passes a 30-second timeout, and never raises.
- **`bash_commands`** reads the log as bytes decoded with replacement; `command_record` ignores `keep <= 0` (no last list) and
  `width < 1`.
- **Tests** replace `wsl.stop_runs`, `wsl.status` and `activity.find_claude` with `mock.patch` where an Ubuntu run is killed or
  no program is given, since `run` has no parameter for them and nothing may reach wsl.exe or the home folder.

## Differences from SPEC.md
- None found.

## Left
- Nothing of step 24's list. `agy.run` (step 25) can reuse `child_env`, `kill_tree` and `_claim`'s pattern. Not committed.

## Tools
- Python 3.13.15; mypy 2.5.0. No packages installed.
