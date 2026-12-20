# Step 27 report: A pass, part 1

## Built
- `v2\thinkerer\engine\trigger.py` (529 lines, passes `mypy --strict`): `Hooks`, `World`, `run`, `plan`,
  `load_config`, `recover_lost_runs`, `prune_logs`, `check_environment`, `note_environment` and `log_decision` with the
  signatures of the brief, and the parts `run` is made of: `body` (the pass without its lock), `begin` (lost runs,
  half-done approvals, `learned.md`, pruning), `run_upkeep`, `go_offline`, `snapshot`, `probe`, `step` (one turn of the
  loop), `environment_wait` (what step 28's `run_task` calls after it has made the run's spec), and `Pass` (what one pass
  carries: the config, the reading, the decision, `problems`, `probed`, `replanned`, the run counters step 28 fills).
- `run`: a dry run takes no lock and writes nothing; any other pass holds `state.pass_lock` (Z11: stale when its process is
  dead or it is over 3 hours old) and, when another holds it, logs `skip: another idle run is in progress`, sets
  `args.locked_out = True` and returns 0 without touching anything. The loop (`step`) is SPEC 5.1 part 4: PAUSE and the
  settings again (Z13), the upkeep (Z14), the queue (`plan`, planned once more when checks were skipped), the snapshot,
  `decide.decide_with_players`, the log and the saved last decision, and a probe whose reading is merged and saved.
- Tests: `v2\tests\test_trigger.py` (60 tests; each docstring names its lines first: E48, S026, S030, Z11, Z13, Z14, Z17,
  Z22), covering v1's lost-run and prune-logs tests, the held lock and its 3-hour rule, offline, PAUSE, nothing to do, a
  probe that merges, a probe that fails, an upkeep that raises, a half-done approval that fails, the environment check and its
  24-hour alert, a dry run that writes nothing, and the queue (`plan`).
- Acceptance: `python -m unittest acceptance.test_step27` from `v2\tests\`: Ran 6 tests, OK (none skipped).
- Whole suite: see the final message.

## v1 code reused and why
- `recover_lost_run`, `prune_logs`, `log_decision` and the loop of `trigger` up to the probe: v1's order, words, record fields and
  note text word for word (the shadow comparison of SPEC 10 reads them). Rewritten: v2's current files (one per lane), records
  through `store.runs`, the work item through `store.work` under its lock, files through `store.files`, the clock as a
  parameter, and the checks of RECIPE 8.1.

## Calls the brief didn't settle
- **`run` returns after the decision to run.** Until step 28, a "run" decision is logged, saved and ends the loop; nothing runs,
  and `test_a_decision_to_run_is_logged_and_saved` (and the dry-run test's lines) say so. Step 28 replaces the last line of
  `step` with the run, and fills `Pass.runs_done`, `last_ok` and `last_keep_going`.
- **`body` and `Pass`** (not in the brief) are the pass without its lock and what it carries, so a test can see the pass's
  `problems`, `decision` and `reading`, and step 28 can add the warm pings, STATUS.md and the chain after `body` without
  restructuring `run`.
- **`environment_wait` is new**, since the check needs the run's `RunSpec`, which is made in step 28's `run_task`: it notes the
  result and, for a problem, returns a skip decision (the reasons so far plus `"<title cut at 60>: waits, <problem>"`, the same
  cut as the other held lines), already logged and saved as the last decision. Its `task` is `None` so a page never reads the
  skip as "will run".
- **Which problems apply to which run.** Ubuntu not ready is checked for any run whose spec is for Ubuntu (Claude or agy); a
  Windows `claude.exe` only for a Claude run on Windows (a Claude run in Ubuntu needs none); agy only for an agy run, either side.
  A message with no reason from Ubuntu is `Ubuntu isn't ready` (no dangling colon); `ready` must be exactly `True`. A flow's check
  that raises is a problem, `an environment check failed (<ErrorType>)` (the type only, so the remembered problem stays the same
  text from pass to pass), and is logged.
- **`note_environment` keeps only the problem seen now** (`{problem: {"first", "alerted"}}`), so a problem that goes away and comes
  back starts its day again. A `first` that is in the future (the clock moved) starts afresh too, as does any entry that is
  broken. A write that fails is a warning, never the end of the pass. The check passing deletes the file (nothing to clear when
  there is none).
- **`load_config` refreshes `ctx.settings`** (so the queue and the gates see a setting changed between two runs) but leaves
  `ctx.config` as loaded; the user's `config.toml` is read again for each turn into the returned config.
- **A lost run's records and the order**: the record is appended, then the file removed (as the brief lists them), then the work
  item's brief, note and `last_run`, each guarded on its own. A record that is already in `runs.json` (same id, lane and LOST
  stop: a pass that couldn't remove the file) isn't added again. A `pid` that isn't a positive whole number is a dead process. A
  `base`, `warm` or non-work run changes no work item. `item.json` that can't be read is never overwritten (`update_item` finds
  none; logged).
- **`prune_logs`** also accepts a number of days that isn't whole, and deletes nothing for NaN, infinity, a bool, text or a negative
  number. A folder named like a date but not one (`2026-13-45`), a file and a link stay. It returns how many folders went.
- **`hooks.active` that raises** gives the queue no active works (logged), so a new item may start that pass; at most one starts
  anyway (call 13).
- **An upkeep's problem** reads `Upkeep <function name> failed: <ErrorType>: <message>`; the same line isn't listed twice in one
  pass. The pass's other starting parts (lost runs, the approvals hook, `learned.md`, pruning) are guarded the same way, each
  with its own line (`Recovering lost runs failed: ...`).
- **`World.spawn`'s default** is a function that does nothing until step 28 gives `spawn_pass`.
- **Printed lines** (`SKIP: ...`, `Candidate tasks: ...`, `Usage reading from ...`, a skipped check's note) are v1's and come out
  of `step`; the dry run's pins (Z04) are step 28's, but the lines belong to the loop so they are here.
- **Left out on purpose:** v1's `detect_decisions` (learning from the user's decisions, `proposals.json`/`decisions.json`) is not in
  step 27's list and belongs to the proposal flow (SPEC 3.3, G4); STATUS.md, the warm pings and the chain are step 28's.

## Differences from SPEC.md
- None found. (SPEC 5.1 puts "finish a half-done approval" after the lost runs; so does the code.)

## Left
- Step 28: the run itself, `environment_wait` at its call site, the warm pings, STATUS.md, `chain_needed`, `spawn_pass`, `main`.

## Tools
- Python 3.13.15; mypy 2.5.0. No packages installed.
