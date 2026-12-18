# Step 05 report: proposals

## Built
- `v2\thinkerer\store\ideas.py` (now about 510 lines; the brief guessed 650): `Proposal`, `parse_proposal`,
  `audit_units`, `split_head`, `set_field`, `note_block`, `decide`, `set_priority`, `proposal_path`,
  `load_proposals`, `find_proposal`, `edit_proposal`, `is_test`, `teaches_nothing`, `detect_decisions`,
  `load_seen`/`save_seen`, `load_decisions`/`add_decisions`/`mark_learned`, `learned_path`/`ensure_learned`,
  with the constants `USER_STATUSES`, `ACTIONS`, `FIELD_RE`, `LEARNED_HEADER`, `SETUP_KIND`. It reuses step
  04's `section_bounds`, `append_to_section`, `MAX_TEXT`, `BOM` and `IdeaError`.
- `tests\test_proposals.py` (30 tests). Whole suite: 225 tests, all pass (one run in four failed on step 02's `test_files.Lock.test_gets_it_when_released_during_wait`, a timing flake in `files.lock`, not in this step's code; the other three passed).

## v1 code reused and why
- Copied from v1 as it is, because v1's tests pin it: `_field`, `parse_proposal` (plus `stem` and `app`),
  `parse_units` (as `audit_units`), `FIELD_RE`, `split_head`, `note_block`, `is_test`, `teaches_nothing`,
  `detect_decisions`, `LEARNED_HEADER`, `ACTIONS`. `section_bounds` and `append_to_section` were already
  there from step 04.
- Changed: the BOM (`﻿# Title` still matches in `parse_proposal`, `split_head` and `set_field`, and a new
  field goes under the title, after the BOM); `set_field` also keeps `\r\n` on an un-normalized text and
  copes with a title that has no line end; `decide` is v1's `decide_proposal` without the priority.

## Calls the brief didn't settle
- `set_field` raises `IdeaError` for a value holding a line break (it could fake another field), and returns the
  text unchanged when the field already has that value (compared after stripping). So `Status: approved (changed
  by you)` is changed by `set_field(..., "approved")` only if the value differs as a whole.
- `set_priority(None)` removes the first `Priority:` line, a blank one too (the template's), line end included.
- `edit_proposal` finds the proposal by stem across the whole data root (stems are unique, step 04), then locks
  `proposal-<stem>`. A stem that the lock refuses (a hand-made file name with a space) is an `IdeaError`.
  Reading the file again inside the lock means a proposal deleted in between is also an `IdeaError`.
- `proposal_path` and `_proposals_dir` refuse a stem or app with `/`, `\`, `..`, `.` or nothing before calling
  `files.safe` (which alone would let `a/b` through as a nested path).
- `load_proposals` skips a file that can't be decoded as UTF-8 (v1 would have crashed); `.md` is matched without
  case; an app is any folder under `projects\`, whether or not it has `app.json`.
- `add_decisions` writes nothing for an empty list; `mark_learned` writes only when something changed.
  `ensure_learned` creates the file with `files.write_text` and never rewrites an existing one.
- `detect_decisions`, `is_test` and `teaches_nothing` take any object with the `Proposal` fields they use.

## Left
- Nothing for this step. Not committed.

## Fixed in review (Claude, 2026-12-18)
- Step 02's `test_gets_it_when_released_during_wait` failed now and then: its timer thread deleted the lock
  file while the waiter was reading it, which Windows refuses for an instant. The timer now retries the
  delete. The whole suite then passed 14 runs in a row.
