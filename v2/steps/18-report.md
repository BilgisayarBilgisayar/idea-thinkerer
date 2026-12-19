# Step 18 report: Windows and probes

## Built
- `v2\thinkerer\engine\decide.py`, second part (316 lines in all, passes `mypy --strict`): `CHAT_PROBE_SLACK` (120),
  `OTHER_PLAYERS`, the two sentences `NO_WINDOW` and `ACTIVE_PROBE`, `_no_window`, `chat_probe`, `decide_all`,
  `is_other_player`, `decide_with_players`. `decide` now calls `chat_probe` right after the lock (so a probe is due even
  while paused, and a held lock still wins) and `_no_window` where step 17 had its single skip.
  - `_no_window` (Q005, Q007-Q010): activity after the last known reset, and less than `WINDOW` old, probes once (a probe
    already run in the pass is `"a probe gave no 5-hour reading"`); a keep-going snapshot with the switch on probes to
    start a window (`starts_window`, bypass `"starts a window (your switch is on)"`) unless a 7-day window that hasn't
    reset is at or above the pace line (the ceiling while pace is off); everything else skips with v1's sentence, forced
    or not. v1's three keep-going sentences are kept word for word.
  - `chat_probe` (Q011): v1's rules and words (`every` minutes less 2 minutes' slack; not when off, already probed, away
    `user_idle_minutes`, or the last activity is before the reset).
  - `decide_all` (Q004): v1's second chance with `t.keep_going` (was `t.data`); none when forced.
  - `decide_with_players` (G013): v1's logic. `is_other_player` is `task.player in ("gemini", "agy_claude")` (Gemini's
    check of the brief).
- Tests: `v2\tests\test_decide.py` grows from 32 to 50 tests: `Windows` (6), `WholeProject` (3), `ChatProbe` (4),
  `OtherPlayers` (5), each docstring naming its Q or G line first: v1's window and probe cases, the 5-hour age boundary
  (exactly 5 hours old does not probe), activity exactly at the reset, the pace line off, a 7-day window that has
  reset, the slack boundary (28 min due, 28 min less a second not), the 20-minute away boundary, a missing
  `chat_probe_minutes`, a decide_all that changes nothing it was given, a chat probe ahead of another player's job, and
  two equal-looking jobs keeping their places.
- Acceptance: `python -m unittest acceptance.test_step18` from `v2\tests\`: Ran 9 tests, OK (none skipped).
- Whole suite (`python -m unittest discover -s v2\tests` from the worktree root): Ran 711 tests, OK (skipped=13: the
  acceptance files of steps 19-30 that wait for their reports, and one symlink test).

## v1 code reused and why
- `decide_all`, `is_other_player`, `decide_with_players`, `chat_probe` and the window block of `decide` are v1's, kept
  word for word in their sentences and comparisons (SPEC 10's shadow comparison compares the reasons). Rewritten: the
  typing, the config as a `Mapping`, `Task` fields instead of `task.data[...]`.

## Calls the brief didn't settle
- **Queue position is by identity**, not `list.index` (which is by equality): two equal tasks (a dataclass compares by
  value) would otherwise be mistaken for each other.
- **The "other player" default words** are `"<player> job (no Claude window needed)"` (v1 defaulted to "gemini" when the
  task had no player; a `Task` always has one, and "claude" can't reach this line).
- **`chat_probe` and `s.reading`**: it treats a reading with no 5-hour window like no reading (`five is None`), as v1.
- **Run now and the window**: `run_now` doesn't change `_no_window`; only `keep_going` (not `run_now`) may start a window.
- **`bypassed` for a skip from `_no_window`** is the same list object `decide` was filling (empty at that point).
- **v1's paused-while-probing order is kept**: a due chat probe wins over PAUSE, as the brief's Q011 line says.

## Left
- Nothing for this step. Not committed. No contradiction with SPEC.md found.

## Tools
- Python 3.13.15; mypy 2.5.0. No packages installed.
