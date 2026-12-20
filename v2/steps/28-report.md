# Step 28 report: A pass, part 2

## Built
- `v2\thinkerer\engine\trigger.py` (529 -> 918 lines, passes `mypy --strict`; the brief guessed about 650): the rest of the
  pass.
  - **One run**: `run_task(ctx, task, args, hooks, world, cfg, reading, now, *, decision=None, waits=None)` returns the run's
    records (a shared start's first). It finds the phase in the registry (`task.phase`, else its kind), makes the spec with
    `phases.build_spec` (model and effort of the player), checks the environment (E48), starts a Claude step as a copy of
    its shared start (`bases.step_base`, `fork_changes`, `settle_base`), runs it on `world.claude_run` or `world.agy_run`,
    lets `phase.settle` say whether it did its job, makes the record with `store.runs.record` (E20: phase, cost type, player,
    lane, sandbox, denials, commands, the 500-character reply and stderr, `base: "copy"`), appends it, counts the try with
    `runs.try_verdict` (E21) and writes the work's `last_run`. An exception anywhere is a crash record (`...-<kind>-crash`,
    traceback in `logs\<date>\<id>.txt`) and a failed try (S024).
  - `ubuntu_wanted` (Z09), `chain_needed` (Q058), `spawn_pass` (Z15: `pythonw -m thinkerer pass --data <root> --soon chain`,
    detached, no window, breakaway flag first, then without).
  - The end of the pass: `go_run` (the run, the record counters, the reading re-read, the loop goes on until
    `max_runs_per_trigger`, a failure, or `--force`), `_warm` (Q064: `bases.keep_warm`, one `warm:` line), `write_status`
    and `finish` (STATUS.md after every pass, Z06), the chain after the lock is released, `status_only` (Z05), `crashed`
    (Z16) and `main` (Z04, Z05, Z07, Z16: check and end records, `--calibrate`, a crash outside a run is exit 1).
  - `Hooks` gained `titles` and `base_settings` (what `keep_warm` needs from the flows); `World` gained `ubuntu_cached`
    and a real `spawn`; `Pass` gained `offline`.
- `v2\thinkerer\engine\status.py` (new, 175 lines): `render`, `problems`, `ubuntu_problem`, `write`, `crash_notice`.
- `v2\thinkerer\engine\calibrate.py` (new, 69 lines): `rows` and `main`; groups runs by the stored cost type and model (E20).
- `v2\thinkerer\__main__.py`: `pass` is built (`run_pass`: loads the context, refuses a missing or bad data root with exit 1,
  `--projects FILE` replaces the projects, then `trigger.main`).
- Tests (written first; each docstring names its FEATURES lines first):
  - `v2\tests\test_trigger_run.py` (new, 635 lines, 36 tests): one task (record, tries, crash, unregistered phase, unknown
    player, environment wait, Ubuntu, `--model`/`--effort`, user watching, reply lane, own window, Gemini and its retry, no
    agy), a step's shared start (first try copies a new base, next steps copy it and the last drops it, a base cut short
    makes the step wait, a retry is not a copy), and a whole pass (run limit, failure, force, the wait, `chain_needed`, the
    chain after the lock is released, a spawn that fails, `spawn_pass`, warm pings, STATUS.md, `--dry-run`, `--status`, check
    and end records, a crash outside a run, `--calibrate`).
  - `v2\tests\test_status.py` (new, 11 tests) and `v2\tests\test_calibrate.py` (new, 6 tests).
  - `v2\tests\test_trigger.py`: helpers added (`make_phase`, `registry`, `Runner`, `Once`, `ok_settle`); step 27's
    `test_a_decision_to_run_is_logged_and_saved` is now `test_a_decision_to_run_is_logged_saved_and_run`: a decision to run
    now runs the task, so the test gives a fake phase and player and checks the log, the saved decision, the record and
    that the loop then finds nothing to do.
  - `v2\tests\test_main.py`: `pass` is no longer "not built", so `NotBuiltTests` lost its `pass` case, and the tests that
    expected exit 3 for a valid pass command line (`test_each_flag_passes_with_force_or_dry_run`,
    `test_the_reply_lane_needs_no_force`, `test_the_reply_lane_is_narrow`, `test_bad_values_and_unknown_flags`,
    `test_status_and_calibrate_go_with_nothing_but_data`, `test_soon_values`) check that the line is accepted
    (`accepted(...)`) instead; `PassCommandTests` (4 tests) is new: no data root is exit 1 and starts nothing, `--data` and
    the code folder reach `trigger.main`, `--projects` replaces the projects, a data root inside the code folder is refused.
- Acceptance: `python -m unittest acceptance.test_step28` from `v2\tests\`: Ran 5 tests, OK (none skipped).
- Whole suite: see the final message.

## v1 code reused and why
- v1's `execute` (the run, its record fields, `crash_record`, `task_key`), `chain_needed`, `spawn_pass` (flags and
  command), `ubuntu_wanted`, `calibrate`, `status.render` and `status_problems`, and `main`'s crash handling: v1's order, field
  names, flags and wording are kept (the shadow of SPEC 10 and the pages read them). Rewritten: records go through
  `store.runs`, files through `store.files`, the phase and its settle come from the registry instead of v1's per-kind
  branches, the clock is a parameter, and v1's cost type is read from the stored `cost_key`, not guessed from the title.

## Calls the brief didn't settle
- **`run_task` has two extra keyword-only parameters**, `decision` and `waits`: the environment wait needs the decision it
  replaces and hands the waiting decision back through `waits` (the function returns `[]` then). `go_run` makes the pass end
  with that decision as the last one.
- **A crash in `phase.settle` loses the run's own record** (a crash record only, and a failed try, as the brief says for a
  crash); the run's usage is still in `usage.json`.
- **The copy of a shared start**: after the base is made or found, `task.data["base"]` and `["base_changes"]` are set and the
  spec is rebuilt, so the flow's prompt can say it is a copy and list what changed (R040); the spec's `resume` is the base's
  session. A copy that gave no session id (it couldn't start) is not the step's fault: a "keep" try, and the base is dropped.
- **`Hooks.titles` and `Hooks.base_settings`** are new, for `bases.keep_warm`. `World.ubuntu_cached` is new: STATUS.md reads
  the last Ubuntu check and never starts Ubuntu. `Pass.offline` keeps the warm pings from running when there was no internet.
- **`last_run`** is written by the engine (phase, step, stop, ok, time, log, side, player); the flows' settle keeps the ticks,
  commits, patches and the PROGRESS note on a stop. A run that never reached its player writes none.
- **STATUS.md's Ubuntu sentence is new**: "Build steps wait because Ubuntu isn't ready: <why>. <fix>" (v1's said steps ran
  without commands, which v2 no longer does). It is shown only while `[ubuntu] build_steps` is on. STATUS.md also lists a
  task that failed its tries, and the "working sandbox" note, as v1 did.
- **The record's `player`** is the task's, and the printed result line uses the title (v1 printed the file name).
- **A phase nobody registered**: the try is counted under `runs.tries_key` when the task has what its kind needs, else
  `kind:app-or-target:phase:step`, so a planning bug cannot loop.
- **`effort_key`** may be given in `task.data` for a Gemini task; the final check's key isn't derived here (medium).
- **Writing STATUS.md fails** (OSError): logged, not a crash. `crashed` tries each part (traceback, notice) on its own.
- **`__main__.run_pass`** turns a missing or bad data root into `pass: <reason>` on stderr and exit 1.
- **`spawn_pass` never raises**; with no `pythonw.exe` beside Python it uses `python.exe`.
- **`test_trigger_run.py`** exists because `test_trigger.py` would have gone over 1,500 lines (E06).
- **Typing of tests**: the new test files pass `mypy --strict` apart from lines that were there already (step 27's `type:
  ignore` and `list.append` lambdas, `support.py`, the untyped `test_main.py`); the gate checks only `thinkerer\`.

## Not done
- `engine.notify.check` (SPEC 5.1 part 6) is not built; it isn't one of this step's lines.
- The flows' sources, phases and sections are still empty until G4; a real pass has nothing to run yet.

## Disagreements with SPEC.md
- None found. (The brief's size guess for `trigger.py` was about 650 lines; it is 918.)

## Tools
- Python 3.13.15, mypy 2.5.0, git; nothing installed.
