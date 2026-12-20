# Step 25 report: An agy (Gemini) run

## Built
- `v2\thinkerer\engine\agy.py` (second part; about 800 lines in all, passes `mypy --strict`; the brief said about 500, the
  rest is the typed stream reading and the robust parsing of RECIPE 8.1): the constants (`HOOK_NAME = "idea-thinkerer-v2-gate"`,
  `QUOTA_CHECK_EVERY`, `SKIP_DIRS`, `WORKSPACE`, `FORBIDDEN_FLAGS`, `LOG_REQUIRED`, `LOG_FORBIDDEN`, `UNREACHED`,
  `DISCONNECTED`, `NO_SANDBOX`, `WROTE_OUTSIDE`, `FAILED`, `QUOTA_WORDS`, all v1's words), `find_agy`, `is_failure`,
  `assert_safe_command`, `command`, `check_agy_log`, `workspace_problem`, `hook_entry`, `ensure_gate_hook`, `norm`, `matches`,
  `snapshot`, `outside_changes`, `child_env`, `usage_text` and `run`; plus helpers the brief didn't list: `gate_state`,
  `preamble`, `call_cost` (with `PRICES`), `agy_commands`, `five_used`, `net_stop`, `AgyStream`, `HOOK_LOCK_STALE`.
- `v2\thinkerer\engine\claude.py`: the pieces a run of either kind needs are now public, so `agy.run` shares them instead of
  copying: `Stream`, `claim`, `make_run_id`, `next_second`, `feed`, `stop_process`, `number` (renamed from their underscore
  names; `test_claude.py` follows), and a new `claim_run(ctx, kind, started) -> Claimed` (with `Refused`) that holds the
  run id retry of call 14. `claude.run` now calls it; its behaviour is unchanged (all of `test_claude` passes).
- `v2\thinkerer\engine\wsl.py`: `launch(st, cwd, program, args)` (`command` calls it) and `home_path(st, *parts)`
  (`transcripts_root` calls it).
- Tests: `v2\tests\test_agy.py` (+45 tests: v1's `test_gemini_run` cases with a fake agy, the hooks file, the command line in
  Windows and Ubuntu, find_agy, usage_text, cost, commands, stops, quota wrap-up, runaway, PAUSE, watch_user, Ubuntu start
  and kill, odd stream lines, threads installing the hook together), `v2\tests\test_wsl.py` (+1). Docstrings name G026-G028,
  Q040, R020-R023, S012-S017 or the call first.
- Acceptance: `python -m unittest acceptance.test_step25` from `v2\tests\`: Ran 10 tests, OK (none skipped).
- Whole suite (`python -m unittest discover -s v2\tests` from the worktree root): Ran 1082 tests, OK (skipped=7: the acceptance
  files of steps 26-30 and the symlink test).

## v1 code reused and why
- `gemini_run.run`, `command`, `assert_safe_command`, `check_agy_log`, `workspace_problem`, `snapshot`, `outside_changes`,
  `agy_commands`, `preamble`, `gate_state`, `_net_stop`, `is_failure`, `FAILED`, `QUOTA_WORDS`, `find_agy` (from `gemini.py`),
  `call_cost` and `PRICES`, and `gate.norm` / `gate.matches` (copied, as the brief says) are v1's logic and words (SPEC 10's
  shadow comparison reads them). Rewritten: typing; one run folder (settings, gate, log) per run through step 23's and 24's
  helpers; the loop's decisions through step 22's `watch.tick`; every outside call is a parameter (`exe`, `popen`, `ubuntu`,
  `hooks_file`, `read_quota`, `run`); and defensive reading of numbers and stream lines (RECIPE 8.1).

## Calls the brief didn't settle
- **The loop's checks keep v1's order and words.** agy's own kills come first (its log's proof of the sandbox, then a runaway
  think with agy's sentence "thought about N tokens in one go", which differs from Claude's), then `watch.tick` (max run
  length, PAUSE, the test timers; the window checks never fire since agy gives no Claude `Reading`), then the quota cap. A
  wrap-up still ends the process at once, as in v1.
- **`watch_user` is honoured when true** (the user's use of Claude Code after the start is "wrap-up: you started using Claude
  Code", through `activity.last_activity`). v1 accepted the parameter and ignored it; the default stays False, so by default
  a run behaves as v1's did.
- **The hook for an Ubuntu run** goes in Ubuntu's own `~/.gemini/config/hooks.json`, reached as Windows sees it
  (`wsl.home_path(state, ".gemini", "config", "hooks.json")`, the `\\wsl.localhost\<distro>\...` share), with command
  `python3 <code as /mnt/...>/hooks/agy_gate.py`. v1 ran `python3 agy_gate.py --install` inside Ubuntu instead; step 29 needn't
  provide `--install`. An explicit `hooks_file` is used for either kind of run (the tests give one). An Ubuntu whose home is
  unknown refuses the run: "error: the run never reached Gemini: Ubuntu's home isn't known, so the write gate can't be
  installed there" (new sentence).
- **`ensure_gate_hook` takes a lock only when it has to write**: a lock file `hooks.json.lock` beside the hooks file (held for
  the write, 60 s stale), and it reads the file again inside the lock. An entry that is already right is checked without the
  lock, writes nothing and makes no lock file. A held lock gives "... (another run is changing it)". The file is written with
  `files.write_json` (indent 1, not v1's indent 2); values of other keys are unchanged. A BOM is read through and dropped on
  rewrite. The problem sentences are v1's "couldn't install the write gate in <file> (<why>)": "it can't be read", "it isn't
  valid JSON", "it isn't a JSON object".
- **The hook command is not quoted**, as v1's wasn't (a python or code path with a space would break it); v1's paths have none.
- **New stops, all "error:" and not tries**: "error: agy could not be started (<strerror>)" (popen's OSError; v1 raised),
  "... (no pipes)", "error: the run's files could not be written (<type>)", the no-free-run-id stop of step 24, a bad run id.
  A hooks-file problem and a missing agy are "error: the run never reached Gemini: <why>" (v1's prefix). `RuntimeError`
  (S016 or an unsafe command) is raised after the run's folder, log and current file are removed.
- **The run id** is `YYYYMMDD-HHMMSS-<kind>` through `claude.claim_run`: same uniqueness retry (three ids, then `NO_ID`), same
  folders (`state\run-files\<run_id>\settings.json`, `gate.json`; log `logs\<date>\<run_id>.jsonl`; agy's own log beside it as
  `<run_id>.agy.log`).
- **`player`** is `str(spec.meta.get("player") or "gemini")`; the current file carries it as a field (written after `meta`, so
  meta can't change it, like step 24's fields); `RunResult.player` too, also on refused runs. `five_cap` defaults to
  `quota.player_limits(Config(cfg), ctx.settings, player, <start>)["five_hour_cap"]`, using the `cfg` given (the brief's text).
- **The quota reading after the run** is saved to `state\gemini_usage.json` under the `gemini-usage` lock (as
  `quota.fresh_quota` writes it) for players `gemini` and `agy_claude`, only when it has a good `at`. v1 did it only when the
  reader was its own `gemini.read_quota`; v2 can't compare readers, so any reading with an `at` is saved. A reading is asked
  for after the run only when `before` is not None (v1). A reader that raises is logged and counts as no reading.
- **Numbers from the stream** (thinking tokens, usage counts, `used`) must be finite, not bool, at least 0 (`used`: at most
  `usage.MAX_UTIL`), else 0 or missing. A step whose `step_index` isn't an int or text is skipped by `agy_commands` (v1 would
  have crashed on a list, and kept a missing index as a key).
- **`find_agy(home)`**: with `home` given, WinGet is looked for under `<home>\AppData\Local`; otherwise under `LOCALAPPDATA`,
  else `Path.home()`. `AGY_PATH` and PATH are always read from the environment.
- **`command` for Ubuntu** uses `wsl.launch` with `<home>/.local/bin/agy` when Ubuntu's `home` is known, else plain `agy` (v1
  passed the Windows path as the fallback, which can't run in Ubuntu). The timeout is from `watch.limits(cfg)` (v1's defaults for
  a missing or broken value).
- **`exe`** is checked like step 24's: an empty list, a blank first word or one that is neither a file nor on PATH is "agy.exe
  not found".

## Differences from SPEC.md
- None found.

## Left
- Nothing of step 25's list. Step 28's pass gives `read_quota` (parse_quota of `usage_text()`), `hooks_file` (the real
  `~\.gemini\config\hooks.json`, left to the default `Path.home()` lookup when None) and decides `watch_user`. Step 29's
  `agy_gate.py` needs no `--install`. Not committed.

## Tools
- Python 3.13.15; mypy 2.5.0. No packages installed.
