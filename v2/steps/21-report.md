# Step 21 report: The queue

## Built
- `v2\thinkerer\engine\queue.py` (about 580 lines, passes `mypy --strict`): `TaskSource`, `Options`, `Queue`, `BANDS`,
  `collect`, `order`, `task_targets`, `held_by_you`, `limit_active`; v1's `players.py` moved here (`CHOICES`, `JOBS`,
  `PHASE_JOB`, the model and level tables, `job_of`, `valid`, `idea_choices`, `set_idea_choice`, `settings_choices`,
  `config_choices`, `choice`, `balanced_pick`, `gemini_allowed`, `pick`, `gemini_effort`, `gemini_model`, `agy_model`);
  `assign_players`, `hold_player_tasks`, `skip_checks` (with `check_key` and `skip_note`); and `build`, the one queue.
  Decisions take `now` and read no clock; the files it writes are a work's `players.json` and `item.json`'s `checks`,
  both through `store.files` under the work's lock.
- `v2\config.default.toml`: `[players]` is `"low"` for all eight jobs (E39), `[gemini_effort] report` is `"medium"` (K004).
- Tests: `v2\tests\test_queue.py` (83 tests). Docstrings name E39, E59, G003-G006, G008-G012, G014-G017, G032, G034,
  G046, G047, K004, Q029, Q039, Q041, Q045, Q046, Q062 and X037 first. They cover: the band table of SPEC 5.3 and the order
  it gives (a bad band, a bool, a float or text last; stable inside a band; audits before maps; builds by keep-going then
  last run, a NaN or text `last_at` as never); `task_targets`; a source that raises or gives a non-task; `held_by_you`
  (wildcards, `kind:` for no target, any name of the task, empty or broken `hold.json`, the 60-character cut); E59's slot
  cases (waiting and building, one new item a pass, keep-going first, all tasks of the chosen item stay, other kinds and
  work-less builds not limited, a full house); `build` with `--only`, `--target`, hold and pause; the choice order, invalid
  values, `set_idea_choice` (unknown job, no such work, a broken file set aside, other keys kept); the job names; `pick`
  (v1's cases, strict privacy with `allow_gemini` exactly true, balanced with bad numbers); models and efforts (E39, K004);
  `assign_players` (jobs, privacy, balanced asks agy once and only then, the final check's builders, each check's writer,
  strict checks, bad items and unsafe names); `hold_player_tasks` (v1's `HoldTests`, no reading, a saved reading, agy's
  Claude group, a forced run, a spent week skipping a check, a 5-hour limit waited out, the final check never moving to the
  builder's family); `skip_checks` (the `checks` key, dry run, what cannot be recorded, two threads at once).
- Acceptance: `python -m unittest acceptance.test_step21` from `v2\tests\`: Ran 13 tests, OK (none skipped).
- Whole suite (`python -m unittest discover -s v2\tests` from the worktree root): Ran 884 tests, OK (skipped=11: the
  acceptance files of steps 22-30 that wait for their reports, and the symlink test).

## v1 code reused and why
- `players.py` (all of it) is v1's logic and sentences, word for word ("Gemini does step (settings's choice)", "strict privacy
  keeps it on Claude", "Gemini's week is N points behind its pace line"), since SPEC 10's shadow comparison reads them.
  Rewritten: typing, `Context` instead of module paths and `read_json`, `quota.claude_low` and `quota.player_limits`
  instead of v1's copies, a reading read defensively (RECIPE 8.1).
- `held_by_you` and `task_targets` (`idle_runner.py`): the same patterns and the same line; now through `store.state`'s
  `holds` and `hold_reason`, and the names come from the task's own fields instead of `task.data`.
- `assign_players`, `hold_player_tasks` and `skip_checks` (`idle_runner.py`): v1's rules and lines, on `Task.player`,
  `Task.phase` and `Task.step` instead of `task.data`, with E19 (below). `check_key` and the `checks` record are
  `lab.check_key` and `lab.record_checked`.

## Calls the brief didn't settle
- **Band names** in `BANDS`: `revise`, `work_change`, `app_change`, `app_looks`, `requests`, `manual`, `taste`, `propose`,
  `audits`, `maps`, `builds`, `audit_verify`, `suggest`. Band 10 has none (D2).
- **Audits before maps is enforced** in band 8 (a `map` task sorts after the others of the band), whichever source gave
  them first, since SPEC 5.3 says "audits, then maps". Everything else in a band keeps its source's order.
- **Keep-going builds are also ordered by `last_at`** among themselves (the brief says keep-going first, then oldest last
  run). A `last_at` that is not a finite number counts as 0 (never run). `band` must be an `int` (not a bool or float).
- **A build task with no app or no work is never limited** by `limit_active`; it can't be named as an item.
- **Which task starts the new item** (E59): the first keep-going new-item task, else the first new-item task, in the order
  given; every task of that work stays.
- **`limit_active` comes before `--only` and `--target`**, as the brief orders it. A consequence: with no item started and two
  new builds in the queue, "Do it now" on the second names a task the slot rule has already dropped, so nothing runs. The
  planner may want the filters first; I kept the brief's order.
- **The final check is also gated by privacy** (X037, E19), which v1 didn't do: a strict app Gemini may not read has its
  final check skipped (a Gemini-built strict app's, by Claude in Antigravity, too), never moved to the builder's family.
  New sentence: "strict privacy keeps Claude in Antigravity out, and Gemini checking Gemini finds little new". Without it a
  strict app's code would go to Gemini through the final check.
- **Who wrote it**: a plan or brief written by `claude` or `agy_claude` (both Claude's family) is checked by Gemini; one written
  by `gemini` by Claude. A writer name that is missing or unknown counts as Claude (v1's default). v1 gave Claude the check
  of an `agy_claude` write; E19 says never the same family.
- **`final_check`'s record key** is `"final_check"` in `item.json`'s `checks` (v1's `check_key` would have given `brief-00`).
  `plan` and `plan_check` give `plan`, everything else `brief-NN`.
- **A skipped final check's reason** and a spent week for any check use v1's sentence "..., and Claude checking Claude finds
  little new" (a Claude-built app's checker is Gemini, so the sentence is right); a Gemini-built app's final check moving to
  Claude says "..., so Claude does the final check" (v1's form).
- **No `PLAYER_PHASES` fallback**: v1's `hold_player_tasks` treated a `final_check` task with player `claude` as Gemini's.
  `assign_players` always tags the final check in `build`, so the fallback is dropped.
- **Only tasks of kind `execute` are tagged** (as v1); `plan_check`, `brief_check` and `final_check` need `phase` set on the
  task, and `step` for a brief.
- **`skip_checks` writes through `store.files` under the work's lock** (`store.work.lock_key`, `load_item`, `save_item`):
  `update_item` merges one level only, so setting one key of `checks` there would lose a concurrent write. A failed write
  (missing or broken `item.json`, a lock not got, an unsafe name) is logged as a warning and the task is still removed and
  returned as skipped; the check is planned again next pass.
- **`held` also lists each skipped check** (v1 did: `held += skipped`), in v1's form "<title>: check skipped, <why>".
- **`set_idea_choice`** keeps the file's other keys, sets a broken file aside (`players.json.broken-<n>`), and raises
  `FileNotFoundError` for a work folder that isn't there instead of making one. `idea_choices` ignores jobs it doesn't know.
- **`gemini_effort`** ignores a `[gemini_effort]` value that isn't an effort level; a fallback other than `medium` or `high`
  (so `low`, `xhigh`, `max`, none) gives `medium`.
- **`JOBS` labels**: the plan job is "The plan" (v1 listed outline, review and group in it), guide "The guide book, the looks
  and the design".
- **`balanced_pick` takes `{}` as no reading**, and a Claude week that has reset counts as no Claude reading.

## Differences from SPEC.md and RECIPE.md
- SPEC 5.5 and RECIPE 2.3 say a strict app's checks have their own switch (on for a new strict app, off for a registered one),
  replacing G032's skip. The brief keeps v1's G032 (skipped unless `allow_gemini`), and the switch has no place to live yet
  (the About page and the rules are G4 and later), so the queue follows the brief. A flow that adds the switch should set the
  task's `privacy` (or a field the queue reads) so a strict app with checks on reaches `_assign_check`.
- SPEC 5.5 says a spent week makes a check owed (E52) and the final check waits for it; the brief says the check is skipped
  and recorded. The record in `checks` (`by: "skipped"`, `run: <why>`) is what a later step can use to owe it.

## Left
- Nothing of step 21's list. The pass (step 28) calls `build`; `api.queue` (step 29) too. The flows' `TaskSource`s come with G4.
  Not committed.

## Tools
- Python 3.13.15; mypy 2.5.0. No packages installed.
