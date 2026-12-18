# Step 09 report: plans and briefs

## Built
- `v2\thinkerer\store\work.py` (now 461 lines; the brief guessed 750): `parse_groups`, `group_effort`, `group_of`,
  `brief_cost`, `brief_first`, `brief_path`, `draft_path`, `report_path`, `settle_brief`, `briefs_written`,
  `steps_of_brief`, `md_sections`, `Call`, `calls`, `calls_of`, and v1's `GROUP_RE`, `EFFORT_RE`, `BRIEF_RE`,
  `REPORT_RE`, `MAX_CALLS`.
- `store\files.py`: `rename(src, dst)`; `write_bytes` now shares its retry loop with it (a private `_replace`).
- `tests\test_plans.py` (19 tests; F012 and F014 are named first in their docstrings) and three `rename` tests in
  `tests\test_files.py` (Z30). Whole suite: 325 tests, all pass on two runs, including `test_types.py`
  (`mypy --strict`) and the ast test that only `files.py` writes.

## v1 code reused and why
- `parse_groups`, `group_effort`, `group_of`, `brief_cost`, `brief_first`, `brief_path`, `draft_path`,
  `settle_brief`, `briefs_written`, `steps_of_brief`, `md_sections` and the calls parse (`calls.section`/`parse`/
  `of_item`): copied as v1 has them, since v1's tests pin them and the brief says so.

## Changed from v1 (as the brief says)
- `settle_brief` moves the brief to its draft with `files.rename` (atomic, with the Windows retry), not `os.replace`.
- `steps_of_brief` reads PROGRESS.md through `files.read_text`.

## Calls the brief didn't settle
- `Call`, the regexes and `MAX_CALLS` live in `work.py` (not a new module); the brief's `calls(report, step)` and
  `calls_of(work_dir)` are the names. v1's `reversed_calls`, `mark_reversed` and `wish_text` are not built (step 45, D7).
- `parse_groups`, `group_effort`, `md_sections` and `calls` strip a BOM and read CRLF text the same as LF (v1 would
  have missed `## Brief groups` after a BOM only for the first line, which is never a heading; the cleaning is for
  safety and matches step 08's `parse_progress`).
- `calls_of` decodes reports with `errors="replace"` as v1 did (a report with a stray byte still counts);
  `files.read_text` would have dropped the whole file.
- `rename` raises `FileNotFoundError` at once when the parent of `dst` is missing (instead of retrying five times),
  and does not create it. Any other `OSError` is retried like `write_bytes`.
- `tick_finished_step` (step 08) now builds the report's path with `report_path`.
- `brief_cost` returns a `float` (v1 returned whatever the config held).
- A multi-step-wide `parse_groups` test for a BOM and CRLF plan was added beyond v1's cases.

## Left
- Step 44 decides what a plan without `## Brief groups` does (`parse_groups` returns None). Not committed. No
  contradiction with SPEC.md or v1.
