# Step 17 report: The gates

## Built
- `v2\thinkerer\engine\decide.py`, first part (211 lines, passes `mypy --strict`): `WINDOW`, `Task`, `Decision`,
  `Snapshot` (the brief's fields), `minutes` (re-exported from `quota.py`, where step 16 put it), `decide`, `to_dict`,
  `from_dict`.
  - `decide(s, cfg)` is pure and follows v1's order and sentences word for word: the lock, PAUSE, no active 5-hour
    window (even forced), too close to the reset (even forced), the spend zone, the user active, the wrap-up point (or
    the cap in a window idle runs started, unless forced), "rejected", the stale reading's one probe, no 7-day reading,
    the ceiling (even forced), the pace line, no tasks, the first task that fits under the headroom, else the cheapest
    is named. The comparisons are v1's (`left < min`, `left > spend zone`, `now - heartbeat < idle`, `util >= limit`,
    `cost <= headroom`). The pace line comes from step 15's `quota.pace_line` and `quota.pace_name`.
  - **Run now**: with `s.run_now` the spend-zone and user-active gates are bypassed, and `bypassed` gets `"Run now:
    spend zone"` and `"Run now: you are active"` (the new sentences), only for the gates that were actually bypassed.
    With `s.force` the plain `"spend zone"` / `"you are active"` come instead. Every other gate holds (tests: the
    wrap-up point, the ceiling, the pace line, too close, rejected, no window, lock, PAUSE, the stale probe).
  - `to_dict` / `from_dict`: v1's keys (`action`, `reasons`, `task`, `bypassed`, `starts_window`) with the task's `kind`,
    `title`, `cost`, `target`, `app`, `work`, `phase`. `from_dict` gives `None` for a non-dict, an unknown action, reasons
    or bypassed that aren't lists of texts, a `starts_window` that isn't a bool, a task that isn't a dict/text/None, a
    task with a missing or non-text kind or title, a `cost` that is NaN, infinite, a bool, text or missing, and a
    target/app/work/phase of the wrong type.
- Tests: `v2\tests\test_decide.py`, 32 tests (new file), each docstring naming its Q lines first: one test per gate
  (Q012-Q021, Q027, Q028) with v1's `DecideTests` cases for the gates, each boundary ("less than" or "at most":
  exactly 60 min to the reset, exactly 12 min, exactly 20 min of activity, exactly a 15-minute-old reading, usage at the
  wrap-up point, cost equal to the headroom, usage equal to the pace line and the ceiling), the order of the gates, the
  pace line as the ceiling when the pace is off, the cap of a window idle runs started, keep-going's bypass names, Run
  now's two bypasses, force winning over Run now, Run now stopped by every other gate, the snapshot and config left
  alone, and the saved decision (round trip through JSON, no task, copies, every bad shape, NaN costs, a v1 file whose
  task was its title only, optional fields).
- Acceptance: `python -m unittest acceptance.test_step17` from `v2\tests\`: Ran 17 tests, OK (none skipped).
- Whole suite (`python -m unittest discover -s v2\tests` from the worktree root; mypy, sizes, privacy, features, clocks
  included): Ran 685 tests, OK (skipped=14: the acceptance files of steps 18-30 that wait for their reports, and one
  symlink test).

## v1 code reused and why
- `decide.decide`'s gates (the part from "Time gates" to "Pick the first task"), its sentences and its comparisons are
  v1's, kept exactly because SPEC 10's shadow comparison compares the reasons. Rewritten: the typing, the config given as
  a `Mapping`, `Task` with its own fields (v1 kept them in `data`), the Run now rule, and the saved shape with the
  checks on every number. v1's chat probe, window probes, `decide_all`, `decide_with_players` are step 18's.

## Calls the brief didn't settle
- **Keep-going and Run now both set** (no force): v1's `"whole project: "` words are used (`"whole project: spend zone"`),
  since a keep-going build is the older, more specific rule. Both rules bypass the same two gates, so only the words differ.
- **`bypassed` for Run now** lists a gate only when it was actually bypassed (a Run now pass inside the spend zone, with
  the user away, bypasses nothing and says nothing), as v1 does for `keep_going`.
- **The no-window gate** in this part is the one v1 sentence for every case (no reading, no 5-hour window in it, or a
  reset at or before `now`), forced or not. Step 18 replaces it with the probe rules (activity after the reset, the
  switch that may start a window) and `s.heartbeat`, `s.probed`, `s.may_start_window` are unused until then.
- **`to_dict` has no `at`.** v1's `decision_to_dict` added `time.time()`, and `decision_from_dict` turned it into a
  "HH:MM:" prefix. `decide.py` is pure (no clock), so `to_dict` doesn't stamp it; the step that writes
  `last_decision.json` (28) can add the time beside it. `from_dict` ignores any `at` and the other unknown keys, so it
  reads a v1 file; v1's `task` text (the title) reads as no task, and a v1 file with no `starts_window` reads as false.
- **`from_dict` needs `reasons` to be a list of texts** and the action to be `skip`, `probe` or `run`; missing
  `bypassed` is `[]`, missing `starts_window` is false, missing `target` is `""`.
- **`minutes`** is `quota.minutes` re-exported (`from .quota import minutes as minutes`), as step 16's report said,
  so there is one copy.
- `WINDOW`, `Task.band`, `step`, `privacy`, `keep_going`, `last_at`, `player` and `player_why` are declared as the brief
  gives them and are not used by `decide` (steps 18 and 21 use them).
- **Floats in the headroom**: the reasons use `{:g}` as v1 does, so `85 - 84.9` shows as `0.1`; the comparison is on the
  exact float, as v1 (a test uses a cost of 0.05 for that reason).

## Left
- Nothing for this step. Not committed. No contradiction with SPEC.md found.

## Tools
- Python 3.13.15; mypy 2.5.0. No packages installed.
