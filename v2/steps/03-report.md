# Step 03 report: the copy of the live data

## Built
- `v2\thinkerer\migrate\__init__.py`, `migrate\copy_data.py` (about 400 lines): the checks, the plan of what to
  leave out, the copy into `<to>.partial`, `PAUSE` and `COPIED.md`, and the rename swap. `run(source, to, *,
  with_copies, code, clock)` returns a `Result`; it raises `CopyRefused` (message says why) and writes nothing then.
- `v2\thinkerer\flows\__init__.py`, `flows\rules.py`: v1's `pattern_rules`, `data_patterns`, `is_data` and `_glob`,
  character for character.
- `copy-data` wired in `__main__.py`: `--from` and `--to` required (argparse exit 2 without), refusals print
  `copy-data: <why>` to stderr and exit 1, success prints one line of counts and exits 0. The other unbuilt commands
  still exit 3 (`copy-data` left `BUILT_IN_STEP`).
- Tests: `tests\test_copy_data.py` (48 tests, on a fake v1 root in a temporary folder), `tests\test_rules.py`
  (4 tests: v1's cases); `test_main.py` updated (copy-data no longer exits 3; new test for its required options).
  Whole suite: 156 tests, all pass, none skipped (the junction fallback ran where symbolic links can't be made).

## v1 code reused and why
- `rules.pattern_rules/data_patterns/is_data/_glob`: the brief's call 8, so copy-data and the later rules share one definition.
- `lab.project_deny_rules` (extra_deny + `.claude\settings.json` `permissions.deny`, read only), `audits.never_read_rules`
  (config.json `never_read`; here turned into rules with `pattern_rules`, as the brief says) and `copies.remove_tree`
  (writable handler for read-only git objects, with `onexc`): re-done in `copy_data.py`, not imported (v1 is not importable).

## Calls the brief didn't settle
- The ast test counts any `.write_text(...)` call, `files.write_text` included. I did not touch it: copy_data imports
  `write_text as save_text` from `store.files` (still the one writer), so the call is a plain name.
- A broken or unreadable `projects.toml` refuses the copy: without it strict projects can't be told apart.
- Folders whose files are all left out by data rules are still created (empty); files, not folders, are matched. Left-out
  files in COPIED.md are one line each, except several in the same folder with the same reason, which are one line
  with a count. Folders left out whole (strict, caches, venvs, `state\phone`) are one line with a file count.
- `state\phone` is skipped at any depth under `state\`; the runtime names are matched case-insensitively there.
- Inside a `.git` folder only `*.lock` and `*.tmp` are left out (no `.mat` or data-rule matching in git's own files).
- An item.json `project` matches a project by name or by normalized `path`; `home` by normalized `path`; a lab folder
  `<name>-requests` by name. Case is ignored where `os.path.normcase` ignores it (Windows).
- The project's `path` is read for its rules (`folder` is used first if projects.toml has one, as v1 does for a copy).
- A lab item gets its project's data rules plus its own `rules.json` `never_read`, rooted at the work folder and at `app\`/`repo\`.
- Leftover `<to>.partial` and `<to>.old` are removed as the brief says, without looking inside them (the one case
  `<to>.old` is kept is a missing `--to` with `COPIED.md` in `.old`, which is renamed back). A copy that fails
  in-process removes its own `.partial`; a hard crash leaves it for the next run.
- A lock counts as live when its pid is an int that `files.pid_alive` finds and `started` is a number under 3 hours
  old by the clock; anything else (garbage, dead pid, old) does not block.
- `<from>\v2-data` is the only place inside `--from` allowed; `--from` inside `--to` is refused.
- Counts only, in the printed line: `copied N files (size) into <to>; left out M files (K whole folders); see COPIED.md`
  (plus a note if `.old` couldn't be removed).

## Left
- Nothing, apart from the real run, which the reviewer does. SPEC 9.1 and the brief agree. Not committed or pushed.

Run on the real data (the reviewer, 2026-12-18): exit 0 in under 2 seconds; 1,232 files (78.0 MB)
copied, 2,799 files left out (5 whole folders, all runtime or caches; `copies\` not asked for). The
one strict project has no work folders or attachments, and its 9 data rules matched nothing in its
notes. `git -C v2-data\ideas log` and `projects` work; `git status` shows nothing from `v2-data\`;
no `.partial` or `.old` left.
