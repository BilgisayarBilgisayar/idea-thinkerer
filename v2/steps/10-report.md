# Step 10 report: timelines and runs

## Built
- `v2\thinkerer\store\timeline.py` (166 lines): `WHO`, `KINDS`, `path`, `append`, `read`, `remove`. Append-only
  JSON lines, `seq` never reused (a `{"seq":n,"removed":true}` tombstone when the highest seq is removed), file order
  only (E17, V007-V009).
- `v2\thinkerer\store\runs.py` (372 lines): `RunRecord` (validated in `__post_init__`), `record`, `crash_record`,
  `lost_record`, `append`, `load`, `cost_key`, `legacy_cost_key`, `tries_key`, `try_verdict`, `attempts`, `note_try`,
  `set_tries`, `exhausted`, `current_path`, `write_current`, `read_current`, `clear_current`, and the constants
  `LOST`, `RUNAWAY`, `UNREACHED`, `DISCONNECTED`, `AGY_FAILED`, `QUOTA_WORDS`, `EXTRA_COST_KEYS`, `COST_KEYS`.
- `store\files.py`: `append_line` (the only new function; the ast test is unchanged and green).
- `tests\test_timeline.py` (19 tests), `tests\test_runs.py` (27 tests), `AppendLine` in `tests\test_files.py`
  (3 tests). Whole suite: 374 tests, all pass on three runs, including `test_types.py` (`mypy --strict`).
  E17, E20, E21, K001, K017, K019, S024, V007, V008, V009 are named first in docstrings. B030 not built.

## v1 code reused and why
- `legacy_cost_key` is v1's `cost_key` word for word (the migration needs it); `tries_key` is v1's `task_key`
  keys; the stop texts (`LOST`, `RUNAWAY`, `UNREACHED`, `DISCONNECTED`, agy's `FAILED`, `QUOTA_WORDS`) are v1's,
  copied from `claude_run` and `gemini_run`.

## Changed from v1 (as the brief says)
- One tries policy for every kind (`try_verdict`); the cost type is stored on the record, never read from a title;
  `runs.json` that can't be read is set aside (`runs.json.broken-<epoch>`), not overwritten.

## Calls the brief didn't settle
- `RunRecord` checks its fields itself (`__post_init__`), so even a direct construction can't hold a bad stop,
  lane, id or cost key; `record(**fields)` sends every keyword that isn't a core field to `extra`, and defaults
  `note` to "", `target` to "", `app`, `work`, `phase` to None.
- `crash_record(error=...)` takes the exception itself and builds `note` "crashed: Type: msg" and `stop`
  "error: Type: msg" as v1 did; `trace_path` is only recorded (the caller saves the traceback).
- `lost_record` takes `lane` "reply" only when `kind == "reply"`; an unknown or retired cost key (`group`,
  `outline`, `council_revise`) falls back to `step`; `ended` is never before `started`; a missing kind is `"run"`.
- `try_verdict`: a record that is `ok` is "clear" even if `crashed`; `note_try` returns 0 for "clear" and for "keep"
  on an unknown key; `set_tries` with 0 or less removes the key (v1 stored 0).
- The same-second clash of `runs.json.broken-<epoch>` is avoided by adding one to the epoch until free.
- `timeline.remove` returns `[]` and leaves the file untouched when no given seq exists; torn lines and old
  tombstones are kept as they are; a `ref` or `files` entry is checked against the owner's folder (`projects\<app>\`,
  or `ideas\`), which need not exist.
- `timeline.append`'s `at` must be a number; `timeline.path` also validates `app` and `idea` as one safe segment.
- `current_*` writers take no lock (each lane has its own file).

## Left
- Nothing for this step. Not committed. No contradiction with SPEC.md or v1.
