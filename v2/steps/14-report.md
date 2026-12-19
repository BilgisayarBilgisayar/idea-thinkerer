# Step 14 report: usage readings

## Built
- `v2\thinkerer\engine\__init__.py` (empty) and `v2\thinkerer\engine\usage.py` (about 210 lines, passes `mypy --strict`):
  `Window`, `Reading` (frozen), `SAME` (120), `THROTTLE` (30), `parse_event` (Q035), `merge` (Q036, Q037), `fresh`
  (Q063), `age`, `to_dict`, `from_dict`, `path`, `load`, `save` and `status_line` (Q038), with the signatures of the
  brief. All of them take the state folder, not a `Context`, so the status line hook (step 29) can call them.
- `save` holds `files.lock(state\locks\usage.lock, stale_after=60, timeout=timeout)` across reading the saved reading,
  merging and `files.write_json`; it is the same lock file as `ctx.lock("usage")`. A broken or missing `usage.json` is
  no reading and is overwritten (call 2); nothing is set aside.
- Numbers (RECIPE 8.1) go through one helper: a bool, text, NaN, infinity or an integer too big for a float is refused.
  `parse_event`: use 0-10 (fraction), reset in `(0, LATEST]`. `from_dict` and `status_line`: use 0-1000 (percent), same
  reset range; `from_dict` also needs `at` in `(0, LATEST]`. A window that breaks this is `None`; the other window stays.
- `tests\test_usage.py` (29 tests): v1's `UsageTests` (parse, both merge cases, the higher use, the status line) rebuilt,
  plus NaN, bool, text, negative, huge and out-of-range numbers, the edge of `SAME`, the round trip and v1's file shape,
  a broken `usage.json` (six kinds) read as none and overwritten, a failed write that keeps the old file, the usage lock
  held by someone else, two threads saving one window 20 times with the real clock, and the status line: local reset
  time, one window alone, `IDLE_RUNNER` (shown, nothing saved, no lock folder made), the throttle's edge, a held lock
  (line shown, nothing saved), a broken saved file, and an unusable state folder (never raises).
- Acceptance: `python -m unittest acceptance.test_step14` from `v2\tests\`: Ran 14 tests, OK (none skipped).
- Whole suite (`python -m unittest discover -s v2\tests`, mypy, sizes, privacy, features, clocks included):
  Ran 553 tests, OK (skipped=17: the 16 acceptance files of steps 15-30 that wait for their reports, and one symlink test).

## v1 code reused and why
- v1's `usage.py` merge rules (`_window`, `merge`), `fresh` and the status line's throttle and line format are kept as
  they were (the brief says v1's rules exactly, and the shadow comparison of SPEC 10 compares them). Everything else is
  rewritten: validation, the lock, and the state-folder signatures are new.

## Calls the brief didn't settle
- `IDLE_RUNNER` counts as set when its value is non-empty (v1: `os.environ.get(...)` truthy), so `IDLE_RUNNER=""` saves.
- `from_dict` of a dict with a good `at` but two bad windows gives a `Reading(None, None, ...)`, not `None` (v1 kept such
  a reading too); it merges as no windows. `from_dict({})` is `None` (no `at`).
- `age` is `now - reading.at` with no clamping (v1's `s.now - s.reading.at`), so a reading from the future has a negative age.
- `parse_event` rounds the percent to a tenth (v1); a non-string `status` becomes `""`; a non-string `source` read from a
  file becomes `""`.
- `save` lets `files.Locked` (and any write error) propagate; only `status_line` swallows them (it must never fail),
  and it still shows the line when the save is skipped. The status line's wait for the lock is `STATUS_LOCK_WAIT = 1.0`
  (a module constant); the throttle check reads the saved file without the lock (writes are atomic).
- `status_line` formats times with `time.localtime` (local time, as the brief says); constants `LOCK_STALE = 60` and
  `MAX_UTIL = 1000` are module-level names for the brief's numbers.
- The module imports `LATEST` from `store.runs` (the brief names it) with relative imports, like the store modules.

## Left
- Nothing for this step. Not committed. No contradiction with SPEC.md; the brief's two ranges (0-10 fraction for events,
  0-1000 percent for files and the status line) are followed as the "Checked by Gemini" note clarifies.

## Tools
- Python 3.13.15; mypy 2.5.0. No packages installed.
