# Step 11 report: state

## Built
- `v2\thinkerer\store\state.py` (255 lines): `PASS_STALE`, `pass_lock`, `lock_holder`, `note_task`, `checks`,
  `record_check`, `record_end`, `save_decision`, `last_decision`, `keep_going`, `want_keep_going`, `run_now`,
  `set_run_now`, `pin_run_now`, `clear_run_now`, `holds`, `hold_reason`, `meta`, `remember_own_window`,
  `add_alert`, `alerts`, `settings`, `update_settings`, `may_start_windows`.
- `context.py`: `Context.load` reads settings through `store.state.settings(path)`; `_read_json_dict` and its
  "Step 11 moves this" comment are gone (and the unused `json` import).
- `tests\test_state.py` (27 tests). Whole suite: 401 tests, all pass on three runs, including `test_types.py`
  (`mypy --strict`). Q056, Q057, Q059, Q061 are named first in docstrings; tests of the other functions say
  "No pinned line (step 11)". Thread tests (checks, settings, alerts) use the real clock and real locks.

## v1 code reused and why
- v1's rules word for word: `record_check`/`record_end` (`HOLDS_THE_TASK`), `keep_going_slugs`' drop rule,
  `remember_own_window` (week, last 50), `held_by_you`'s matching (pattern outer, names inner, `fnmatchcase`),
  and the three test cases for Q056/Q057, Q059, Q061.

## Calls the brief didn't settle
- `save_decision` stores the dict given and adds `at` (`ctx.clock()`) only when the caller gave none; the file is
  `last_decision.json` as v1. `last_decision` returns None for a missing, broken or empty file.
- `note_task` replaces the task fields each time (a second call without `app` or `work` drops the old ones), and
  does nothing when the lock isn't this process's or doesn't exist.
- `lock_holder` uses `<= PASS_STALE` (the brief; v1 had `<`).
- `remember_own_window` ignores a reset that is not after `now` (v1's check on the reading); other `meta.json`
  keys are kept. Non-string alerts and non-number windows already in the file are dropped on the next write.
- `want_keep_going(on=True)` keeps the first `since` of an item already wanted; off for an unknown item writes
  nothing. `run_now` reads None unless the file is a dict with `until` or `at`. `holds` turns reasons into text.
- `clear_run_now` retries a Windows `PermissionError` on delete (step 04's review note).
- `update_settings` treats a broken settings file as `{}` and replaces it; `ctx.settings` is set to the new dict.
- Lock-test fixtures use the real PID and a dead PID from a finished child process.

## Left
- Nothing for this step. Not committed. No contradiction with SPEC.md or v1.

## Fixed in review

- `update_settings` no longer overwrites a settings.json it can not read: the file is renamed to `settings.json.broken-<epoch>` first, as runs.json is (test `test_update_settings_keeps_a_broken_file_aside`).
