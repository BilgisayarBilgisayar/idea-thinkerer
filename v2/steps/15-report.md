# Step 15 report: Claude's limits

## Built
- `v2\thinkerer\engine\quota.py` (284 lines, passes `mypy --strict`), every function of the brief with its signature:
  `WEEK`, `DAY`, `MAX_EARLY_END`, `NIGHT_HOURS`, `CAP_CHOICES`, `WEEK_CHOICES`, `night_hours`, `period_at`,
  `period_settings`, `right_now`, `apply_settings`, `line_end`, `pace_line`, `pace_reaches`, `pace_rate`, `pace_name`,
  `run_config`, `is_own_window`, `limit_value`, `week_rows`, `run_now_on`. All pure: `now` is always given, nothing reads
  a file, the clock or the environment.
- `apply_settings` returns a deep copy (a `Config`, `.problems` kept) with `quota["period"]`, `quota["night"]` and, while
  Right now applies, `quota["right_now"] = True`. The cap and the ceiling go through `config.clamp("window_cap", ...)` and
  `config.clamp("week_ceiling", ...)`, so 100 applies as 97 and 5, 101, text, true and 55.5 fall back.
  `limit_value("window_cap")` is `config.whole(value, CAP_MIN, 100)` (100 stays 100 when saved); `"week_ceiling"` is
  `config.clamp` (10-98).
- `run_config(cfg, False)` is `cfg` itself; with `own` it is a shallow copy (its own `quota`, its own `problems` list).
- `week_rows` gives the week card as plain rows `{"text", "at", "bold"}` with v1's words (see the calls below).
- `v2\tests\test_quota.py` (46 tests), each docstring naming its FEATURES lines first (F003, Q022-Q026, Q052-Q055, Q060,
  Q067-Q068, Q083-Q084, Q092-Q093): v1's pace, cap, night, Right now, own-window and week card cases rebuilt, plus settings
  of any type, bad numbers in Right now and in `until`, bad night pairs, the 12-hour limit, `week_rows` for above, under,
  no pace line, a new week, over the ceiling and the 100 ceiling, and Run now's cases (no end, pinned end, broken end).
- Acceptance: `python -m unittest acceptance.test_step15` from `v2\tests\`: Ran 10 tests, OK (none skipped).
- Whole suite (`python -m unittest discover -s v2\tests`, mypy, sizes, privacy, features, clocks included), run twice:
  Ran 598 tests, OK (skipped=16: the 15 acceptance files of steps 16-30 that wait for their reports, and one symlink test).

## v1 code reused and why
- v1's `config.right_now`, `night_hours`, `period_at`, `period_settings`, `apply_settings`, `decide.line_end` to
  `pace_name`, `idle_runner.is_own_window`, `run_config` and the rows of `webui.week_bar_html` are followed rule for rule
  (the brief says v1's rules exactly; the shadow comparison compares them). Rewritten: validation (every value of any
  type goes through `config.clamp` or `config.whole`), the typing, `now` always given, and the week card as data instead
  of HTML. `remember_own_window` is not here: it is state bookkeeping (`store.state` has it already).

## Calls the brief didn't settle
- `period_at` compares in minutes (v1's); `line_end` compares in seconds of the day (v1's), so a reset at 08:00:30 is
  outside a night that ends at 08:00 and one at 22:59:59 is outside a night that starts at 23:00.
- Night hours need the strict form `HH:MM` (`fullmatch`, so "23:00\n" and "7:00" are refused, which v1's `$` let the first
  through); text that is not a pair of such hours, or two equal hours, is the default 23:00-08:00. `line_end` with a night
  that is not a pair of good hours ends the line at the reset (v1 would have raised).
- `right_now` checks the cap with `limit_value("window_cap")` (so it returns 100 as chosen; `apply_settings` clamps it to
  97, as v1) and the ceiling with `limit_value("week_ceiling")`. `until` is "no end" (None) when it is not a finite number
  or is beyond `LATEST`; a finite number at or below `now` ends it (so `until: 0` or a negative one is over: the safe
  side); `now == until` is over (v1's `>=`).
- `run_now_on`: a missing `until` counts as None (the file's meaning is "run now"); with no end it needs a window that is
  still active (`usage.fresh`), so before a window runs it is False (the pass pins the end first: SPEC 5.7); with an end
  it ignores the reading. An `until` that is a bool, text, NaN, infinity, or outside `(0, LATEST]` is off; so is
  anything that is not a dict.
- `is_own_window` ignores entries that are not finite numbers (the list comes from `meta.json`); the distance is
  strictly under 600 s, as v1.
- `week_rows`:
  - Row text is plain with v1's words; an "opens" row has its local time in its text (`"63% opens Tue 12:00"`) and the
    same moment in `at`, so the page may draw either. The resume time is the "you are here: N% used" row (`at` = when
    the line reaches the use, `bold` True), only while the use is above the pace line.
  - The last row is the line's end: `"the pace line reaches 98% at the reset"` or `"... at Tue 23:00, as your night
    begins"` (`at` = `line_end`). With no pace line (Right now) it says `"no pace line (Right now is on): idle runs may
    use the week up to 98% now"` with `at` None: the brief's Q068 sentence has no line to reach there.
  - v1's compact mode (labels dropped from most rows in a new week) is a drawing matter: every row keeps its text and the
    page decides. The "Measured HH:MM" note needs the reading's time, which the signature doesn't give: the page adds it.
  - Over the ceiling (use above the top row) there is no "you are here" row, as v1; the page's summary says it.
- `limit_value` of an unknown kind is None.
- Settings values of any type: a `weekly_ceiling` of 99 or 100 falls back to the config's value (98 by default) rather
  than being clamped to 98: `config.clamp("week_ceiling")` refuses it (v1 did the same, `week_value` is `None` above 98).
- `config.default.toml` already has `quota.period = "day"`, so `apply_settings` always overwrites it; the config given is
  not touched.

## Left
- Nothing for this step. Not committed. No contradiction with SPEC.md found.

## Tools
- Python 3.13.15; mypy 2.5.0. No packages installed.
