# Step 13 report: the action journal

## Built
- `v2\thinkerer\store\journal.py`: `Action` (with `appended`), `action` (context manager), `actions`, `can_take_back`,
  `take_back`, `prune`, `JournalError`, and the constants `LOCK_TIMEOUT`, `KEEP_DAYS`, `ORPHAN_AGE`. Passes `mypy --strict`.
  `action` holds `ctx.lock("journal")` for the whole block, copies what the declared paths hold into
  `state\actions\<id>\before\` (timeline files left out), records `after` hashes, `created_dirs` and the reported timeline
  entries, and writes `action.json`; a body that raises deletes the journal folder. `take_back` checks everything before
  touching anything, restores, removes timeline entries (`timeline.remove(..., with_replies=True)`), removes timelines left
  empty in created folders and then empty created folders (deepest first), deletes the journal and commits through
  `history.commit` ("Took back: <label>") in each repository touched.
- `tests\test_journal.py` (31 tests; one, the symlink test, is skipped where the PC can't make a symlink). E33 is named first
  in every docstring. Whole suite: 446 tests, all pass on three runs, including `test_types.py` (`mypy --strict`). The
  thread test uses the real clock and real locks.

## v1 code reused and why
- None. v1 had no journal. `files.safe`, `files.pid_alive`, `files.lock`, `timeline.remove`, `runs.load/read_current` and
  `history.commit` are used as they are.

## Calls the brief didn't settle
- `LOCK_TIMEOUT` (10 s) is a module constant, so the nested-action test can lower it to 0.3 s instead of waiting 10 s.
- A declared path outside the data root, or unsafe, raises `files.UnsafePath` at once (no journal is made); a bad `kind`
  (not `[a-z0-9_-]{1,40}`) or `task` raises `ValueError`; a link or junction met while walking raises `JournalError`.
  Declared paths may be `str` or absolute `Path`s under the data root; they are stored data-relative with `/`.
- `before` holds every existing non-timeline file under the declared paths, plus `None` for a declared path that didn't
  exist; `after` holds every such file now, plus `None` for every `before` key that is gone. "Later" is by `(at, id)`.
- `take_back` also refuses a recorded path that isn't under a declared path, a `before` copy that is missing or no longer
  matches its recorded hash, and a file that was deleted by the action but is back. `can_take_back` checks only the
  brief's three conditions (it does not read files).
- The time in "Its work began at HH:MM" is the earliest main-lane run (or `current_run.json`) of the task's kind and target
  at or after the action, in local time. `prune` measures the 30 days from that same moment and ignores the reply lane.
- `take_back` returns the data-relative files it restored or deleted (sorted); missing ancestor folders of a declared path
  are not recorded as created (only folders at or under a declared path).
- An orphan folder's age (`prune`) is its modification time against `now`.

## Left
- Nothing for this step. Not committed. No contradiction with SPEC.md or the brief.
