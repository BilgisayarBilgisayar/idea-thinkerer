# Step 22 report: The run watcher

## Built
- `v2\thinkerer\engine\watch.py` (about 220 lines, passes `mypy --strict`): `Limits`, `Watch`, `limits`, `kill_reason`,
  `wrap_reason`, `tick`, `thinking_after`, `is_runaway`, `net_stop`, and v1's `RUNAWAY`, `NO_SANDBOX`, `UNREACHED`,
  `DISCONNECTED`, `NET_ERROR`. Everything is pure: it takes `now` and its inputs and reads no file, clock or
  environment, and writes nothing.
- `v2\tests\test_watch.py` (39 tests). Docstrings name S025 and S029 first. They cover: the limits from the config and v1's
  defaults for anything missing or broken (bool, text, NaN, infinity, negative, a huge int, a section that isn't a table);
  every kill reason with v1's sentence and `>=`/`<=` edges (no sandbox, a runaway, the window's end and the sleep past it,
  the 5-hour hard stop, the week's ceiling, a wrap-up that took too long, the kill test timer) and their order; every
  wrap-up reason (the wrap-up point, the window's end, the run's length, the user, PAUSE, the test timer) and their order;
  `:g` in sentences (45, never 45.0; 92.5; 0.5); a stale reading ignored while the remembered window end still kills; a
  kill before a wrap-up; no second wrap-up; a killed run not checked again; a wrap-up turning into a kill after the grace;
  NaN in a reading; `thinking_after` (v1's test, restarts, other messages, floats, every bad estimate, a message that isn't
  a dict); `net_stop` (v1's test, both sentences, no dangling colon, the 150-character cut, stderr's last 2,000 characters,
  every connection word).
- Acceptance: `python -m unittest acceptance.test_step22` from `v2\tests\`: Ran 12 tests, OK (none skipped).
- Whole suite (`python -m unittest discover -s v2\tests` from the worktree root): Ran 934 tests, OK (skipped=10: the acceptance files of steps 23-30 and the symlink test).

## v1 code reused and why
- The loop of `claude_run.run`, its kill and wrap-up reasons, `thinking_after`, `is_runaway`, `net_stop` and the constants
  are v1's logic and sentences word for word, since SPEC 10's shadow comparison reads them. Rewritten: the loop as pure
  functions over `Limits` and `Watch`, typing, and defensive numbers (RECIPE 8.1). `usage.fresh` is step 14's copy of v1's
  `claude_run.fresh`; `minutes` is `quota.minutes` (v1's `common.minutes`, which `decide` re-exports).

## Calls the brief didn't settle
- **`limits` reads `cfg["quota"]` and `cfg["runs"]`** and falls back, key by key, to v1's defaults (85, 88, 98, 10, 3, 45, 5,
  60000) for a missing, non-numeric, bool, non-finite or out-of-range value (percent 0-1000, minutes 0-a week, tokens at
  least 1). The caller gives the config with the settings already applied (`quota.apply_settings`), so the window cap and the
  week's ceiling of the moment are what the watcher uses.
- **Silent question 4, after a kill:** `tick` returns None without changing `w.stop` once it starts with "killed: ". After a
  wrap-up it goes on checking kills (the grace, the hard stop), as v1 did, and never wraps up again (`wrap_reason` returns
  None while `wrap_started` is set).
- **`kill_reason` and `wrap_reason` work out the window's end themselves** (a fresh 5-hour window's reset, else
  `w.window_end`), so they give the same answer called alone or through `tick`; only `tick` stores `w.window_end`.
- **`w.thinking` formats with `,`** (`61,234`), as v1; `thinking_after` keeps the count for a bool, NaN, infinity, negative,
  text or missing estimate and for a message that isn't a dict; a float estimate is cut to a whole number (`int()`).
  An estimate of 0 is valid and sets the count to 0 (a new request starts again).
- **`is_runaway` only matches "killed: runaway:"** (not a bare "runaway:" or a wrap-up), as v1.
- **A `wrap_started` of any number** (also 0.0) counts as wrapping up (`is not None`, where v1 tested truth).
- **`net_stop` takes a `Mapping`** for `result`; the rest is v1's.
- **`user_active` means "the user used Claude Code after the run started"**: the caller (steps 23 and 25) works it out from
  `activity` and passes the bool; `paused` is whether PAUSE exists. `watch_user` of v1's loop is the caller's too.

## Differences from SPEC.md
- None found.

## Left
- Nothing of step 22's list. `claude.run` and `agy.run` (steps 24, 25) call `tick`. Not committed.

## Tools
- Python 3.13.15; mypy 2.5.0. No packages installed.
