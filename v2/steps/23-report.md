# Step 23 report: A Claude run: its files

## Built
- `v2\thinkerer\engine\claude.py` (about 150 lines, passes `mypy --strict`): `BASE_FLAGS`, `RunFiles`, `run_files`,
  `remove_run_files`, `hook_python`, `rule_path`, `sandbox_deny_write`, `env_hook`, `run_settings`, `gate_state`,
  `command`, `logged_out`, and one helper the brief didn't list, `write_run_files` (below). Nothing starts a process.
- `v2\thinkerer\engine\agy.py` (about 90 lines): `translate_deny`, `protected_deny`, `temp_deny`, `run_settings` (call 7;
  step 25 adds the rest). It writes nothing and starts nothing.
- `v2\tests\test_claude.py` (19 tests) and `v2\tests\test_agy.py` (7 tests). Docstrings name R006, R019, R024, R028-R032
  first. They cover v1's tests named in the brief on the per-run paths (the settings of a run in Ubuntu and on Windows,
  the env hook, a base and a copy's command line, the Ubuntu command line, the logged-out test, agy's rules and the browser
  denial), and: a run id that tries to leave `run-files` (`..`, a path, a drive, a device name, empty), two runs with two
  folders, removing a folder twice, the written settings and gate files, the gate's keys, an Ubuntu run with no saved
  state, no effort and no flag, only the last 2,000 characters of stderr, paths with spaces, a quote in the env file's name,
  the spec's lists left unchanged, each agy rule once, `allowedDomains` of `None`.
- Acceptance: `python -m unittest acceptance.test_step23` from `v2\tests\`: Ran 10 tests, OK (none skipped).
- Whole suite (`python -m unittest discover -s v2\tests` from the worktree root): Ran 969 tests, OK (skipped=9: the acceptance
  files of steps 24-30 and the symlink test).

## v1 code reused and why
- `claude_run.py`'s `BASE_FLAGS`, `rule_path`, `sandbox_deny_write`, `run_settings`, `env_hook`, `command` and `logged_out`,
  and `gemini_run.py`'s `_rule_path`, `translate_deny`, `protected_deny`, `temp_deny` and `run_settings` are v1's rules and
  sentences exactly (SPEC 10's shadow comparison and the hooks read them). What changed: typing, the per-run settings and
  gate paths (call 8), the gate hook's path from `ctx.code` instead of a module path, `exe` as the program plus any leading
  arguments, `temp_deny`'s optional `temp`, and `python_exe` renamed `hook_python` (it reads `sys.executable` at call time).

## Calls the brief didn't settle
- **`write_run_files(ctx, spec, run)`** (added): writes `settings.json` and `gate.json` with `files.write_json`, so step 24
  has one call and the writing goes through `store.files`. The brief's signatures return dicts and say "written with
  `files.write_json`" without naming who writes.
- **`gate_state` is Claude's gate** (v1's keys: `mode`, `writable`, `wrap_up_writable`, `protected`, `shell_allow`,
  `wrap_up_message`, and `shell: "sandboxed"` only for a shell run). agy's gate state (with its `network` flag) is step 25's.
- **`run_files` checks the id by `files.safe` plus "one name"** (no `/` or `\`), not by `store.runs.ID_RE`: a bad id is a
  `ValueError`, an existing folder a `FileExistsError` (silent question 4), and `run-files` itself is made if missing.
- **`remove_run_files` uses `shutil.rmtree(..., ignore_errors=True)`**: a folder already gone, or a file Windows holds for an
  instant, never raises; a folder that stays is for a later pass to clear (it is only a cache of this run's rules).
- **`run_settings` copies the lists** (`deny`, `allow`, `network`), so editing the settings never changes the spec.
- **`command` with `spec.ubuntu` and no Ubuntu state** raises `ValueError` (from `wsl.command`) rather than making a command
  that can't start; the caller (step 24) turns that into an `error:` stop. `exe` is ignored for an Ubuntu run (Claude's place
  in Ubuntu is in the state).
- **`logged_out` takes a `Mapping`**, and `result.get("result")` of any type is turned to text first (v1's).
- **agy's `temp_deny`** resolves a given `temp` as it resolves the default, so both sides show the same form.

## Differences from SPEC.md
- None found.

## Left
- Nothing of step 23's list. `claude.run` and `agy.run` (steps 24 and 25) write these files, remove them when the run ends
  (and when it fails before starting, silent question 11), and take the next second's id after a `FileExistsError`. The hook
  `v2\hooks\gate.py` is step 29's; these settings only name it. Not committed.

## Tools
- Python 3.13.15; mypy 2.5.0. No packages installed.
