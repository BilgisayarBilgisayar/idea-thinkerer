# Step 16 report: Other players' limits

## Built
- `v2\thinkerer\engine\quota.py`, second part (the file is now 506 lines, passes `mypy --strict`): `PLAYER_NAMES`,
  `QUOTA_EVERY` (600), `player_limits`, `quota_gate`, `parse_group`, `parse_quota`, `group_of`, `fresh_quota`,
  `claude_low`, each with the brief's signature (plus `minutes` and two keyword/constant additions, see the calls).
  Step 15's first part is unchanged apart from the imports and the module docstring.
  - `player_limits` is Claude's wrap-up point, ceiling and pace line until the player's own numbers are set; a cap goes
    through `config.clamp("window_cap")` (100 applies as 97, 5, 55.5, `True`, NaN and text fall back), a ceiling through
    `config.clamp("week_ceiling")`, and Right now goes through step 15's `right_now` (so its `until`, bad numbers and
    off states are the same as Claude's). It returns a new dict; the config given is never touched.
  - `quota_gate` has v1's sentences word for word. The reading is a file, so a window's `used` and `resets_at` must be
    finite, non-bool numbers or the window says nothing.
  - `parse_group` / `parse_quota` skip a bucket whose `remaining_fraction` is not a finite non-bool number in [0, 1] or
    whose `reset_time` is not a good ISO time in `(0, LATEST]`; only the numbers and the group's model names are kept.
  - `fresh_quota(state, now, read)` follows the brief: the saved reading while younger than 600 s; else `read()`,
    parsed and saved under `state\locks\gemini-usage.lock`; when agy can't answer, the saved reading up to a week old
    (call 4), else `None`. A saved `at` that is not a finite non-bool number in `(0, LATEST]` makes the file count as
    broken.
  - `claude_low` has v1's two sentences and the ceiling sentence; a window that has reset (`usage.fresh`) says nothing.
- Tests: 18 new tests in `v2\tests\test_quota.py` (now 64), each docstring naming its FEATURES lines first (G001,
  G002, G007, G023-G025): v1's `test_gemini_limits_like_claudes`, `QuotaTests` and `test_gemini_when_low` rebuilt, plus
  bad settings of any type, the config left alone, every reason's sentence, force, windows not started or already
  reset, bad numbers in a saved reading, every bad bucket (NaN, Infinity, bool, text, outside [0, 1], bad times, zones),
  text that is not a reading (including a 100,000-deep `[`), an old reading when agy can't answer, one over a week old,
  a broken or far-future `gemini_usage.json`, and a held lock.
- Acceptance: `python -m unittest acceptance.test_step16` from `v2\tests\`: Ran 7 tests, OK (none skipped).
- Whole suite (`python -m unittest discover -s v2\tests` from the worktree root; mypy, sizes, privacy, features, clocks
  included): Ran 632 tests, OK (skipped=15: the 14 acceptance files of steps 17-30 that wait for their reports, and one
  symlink test).

## v1 code reused and why
- v1's `config.player_limits`, `decide.quota_gate`, `gemini.parse_group`, `parse_quota`, `group_of`, `fresh_quota` and
  `players.claude_low` are followed rule for rule and word for word (the brief says so; SPEC 10's shadow comparison
  compares them). Rewritten: validation of every number read from a file, the typing, `now` always given, the state
  folder instead of a path, the lock, and the fallback to a saved reading. v1's `read_quota`, `find_agy` and the
  background `Quota` class are not here: step 25 gives the real reader and step 66 the page's refresh.

## Calls the brief didn't settle
- `minutes(seconds)` (v1's `common.minutes`) is in `quota.py`, since the gate's sentence needs it and `quota.py` may not
  import `decide.py` (step 17 lists `minutes` there, and can re-export this one: `from .quota import minutes`). It is a
  public name and word for word v1's.
- `fresh_quota` has one keyword-only parameter the brief doesn't list, `timeout: float = 10.0` (the wait for the
  gemini-usage lock), as `usage.save` has, so a test of a held lock doesn't wait ten seconds. A save that fails
  (`files.Locked` or `OSError`) still returns the new reading and leaves the old file: the file is a cache. An
  exception from `read()` itself is not caught; step 25's reader gives `None` when agy can't answer.
- A saved reading whose `at` is in the future: within 600 s ahead (clock skew) it counts as young; further ahead
  (a clock set back, or a bad file) it is treated as broken, so it is neither fresh nor used as the fallback. v1 took any
  future `at` as fresh. Fresh is `abs(now - at) < 600`; the fallback is `-600 < now - at <= 7 days` (exactly a week is
  still used, "over a week" is not).
- An ISO time with no zone is read as UTC (v1 read it in the PC's local zone); agy always sends `Z`, so nothing changes
  in practice and the answer no longer depends on the zone. An offset like `+02:00` is respected.
- `parse_group` accepts a bucket twice for one window: the last one wins (v1's loop). A bucket with a `window` other
  than `"5h"` or `"weekly"` is ignored. `remaining_fraction` of `0` (all used) and `1` (nothing used) are good.
- `parse_quota` also returns `None` for deeply nested text (`RecursionError` is caught), and a non-dict "claude_group"
  in a saved file gives `group_of(..., "agy_claude")` no group.
- `quota_gate` treats a window as "not started" when `started` is falsy, as v1; `used` missing counts as 0 (v1's default).
  A window whose reset time is not after `now` says nothing (v1: `> now`).
- `player_limits` has `"until"` only while Right now applies (v1). Its `five_hour_cap` from Right now goes through
  `config.clamp("window_cap")` (v1: `min(cap, CAP_TOP)`), the same result.
- `claude_low` takes `cfg` as the config with the settings applied (`apply_settings`), so a Right now with no pace line is
  honoured; the ceiling sentence is checked before the pace-line one, as v1.

## Left
- Nothing for this step. Not committed. No contradiction with SPEC.md found.

## Tools
- Python 3.13.15; mypy 2.5.0. No packages installed.

## Retry (Opus)
The conductor's full-suite run failed once on `test_proposals: RoundTripTests.test_two_edits_at_once_both_land`
(`PermissionError(13, 'Permission denied')` escaping `edit_proposal`), code from G2 that step 16 doesn't touch. A flaky
gate is a must, not a re-run (RECIPE 5.2), so it was traced and fixed.

- **Cause.** `files.lock`'s `_try_create` opens the lock file with `os.open(O_CREAT | O_EXCL)` and caught only
  `FileExistsError`. On Windows that create is now and then refused with `PermissionError` around the moment the last
  holder's file is being deleted; nothing caught it, so it escaped `lock()` and the edit. Confirmed, not guessed: the
  message `'Permission denied'` is the C runtime's (`os.open`, `open`), while `os.replace` and `unlink` say `'Access
  is denied'` and `'...being used by another process'`; and six threads taking one `files.lock` for 40 s raised that
  exact error from `_try_create` 7 times in 6,689 takes (0 after the fix).
- **A second refusal on the same path.** A probe of one thread `os.replace`-ing a file while another reads it got
  1,352 read refusals (`PermissionError`) in 5 s. `edit_proposal` finds the proposal with `read_text` outside the lock,
  so a read that met the other edit's save turned into `None`, and the edit would fail with "That proposal isn't there
  any more." (an `IdeaError`, not yet seen in a gate run, but the same race). `read_doc` and `read_json` read the same way.
- **Fix** (`v2\thinkerer\store\files.py`), the way `unlink` and `write_bytes` already retry (5 tries, 50 ms apart):
  - `_create` (new, used by `_try_create`): a `PermissionError` from the exclusive create is tried again, whatever the
    lock's `timeout` (so `timeout=0`, the pass lock's, doesn't fail on it either); a refusal that lasts five tries is
    raised, never taken as the lock and never turned into `Locked`.
  - `_read_bytes` (new, used by `read_text`, `read_json` and `read_doc`): a `PermissionError` on reading is tried again;
    one that lasts gives what it gave before (the default, or the error from `read_doc`). A folder, which Windows also
    refuses with `PermissionError`, isn't waited on.
  - Checked and left as they are: `_release` (already retries its read and delete), `_take_over` (a refused rename is
    "not taken over", and the wait loop tries again), `_is_stale` (an unreadable record falls back to the file time, an
    `OSError` on `stat` is "not stale"), `write_bytes`' `os.replace` (already retried).
- **Tests** in `v2\tests\test_files.py`, each failing without the fix (run against `HEAD`'s `files.py`: 3 failures,
  1 error): `Lock.test_a_create_windows_refuses_for_an_instant_is_tried_again` (an `os.open` refused once, with timeout
  10 and 0), `Lock.test_a_refusal_that_lasts_is_raised_never_taken_for_the_lock`,
  `Reading.test_a_read_windows_refuses_for_an_instant_is_tried_again` and
  `Reading.test_a_read_refusal_that_lasts_is_not_hidden`; plus `Lock.test_the_lock_survives_a_lock_file_hammered_by_threads`
  (4 threads x 50 takes, the repeat inside the test of RECIPE 5.2; it passes without the fix too, since the race is about
  one in a thousand takes, so the four above are the guard). `test_two_edits_at_once_both_land` is unchanged.
- **Call:** the lock tests name **Z11** (the lock file made with exclusive create), which PLAN gives to step 27; no
  step-02 line covers the lock, and the read tests name Z30. Step 27 still has to pin the rest of Z11 (the pass's
  3-hour rule and its sentence).
- **Seen, not changed:** in the 40 s hammer, a waiter can also lose to threads that take the lock again at once and
  end in `Locked` after its 10 s timeout (the waiter sleeps 100 ms between tries). That is fairness under a tight loop
  no caller has, not a lost or doubled lock.
- **Step 16's own work** was reviewed against the brief and v1 (`player_limits`, `quota_gate`, `parse_group`,
  `parse_quota`, `group_of`, `fresh_quota`, `claude_low`, the sentences, call 4, RECIPE 8.1's checks) and kept unchanged.
- **Runs after the fix:** `python -m unittest acceptance.test_step16` from `v2\tests\`: Ran 7 tests, OK (none skipped).
  `python -m unittest discover -s v2\tests` from the worktree root: Ran 637 tests, OK (skipped=15). `test_proposals`
  and `test_files` run six more times: OK each time; 150 rounds of the two-edit test in a loop: no error.
