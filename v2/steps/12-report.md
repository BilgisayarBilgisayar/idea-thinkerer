# Step 12 report: its own commits

## Built
- `v2\thinkerer\store\history.py` (144 lines): `REPOS`, `GIT_CFG`, `commit`, `repo_of`, `one_line`.
  `commit` holds `ctx.lock("git-<repo>", timeout=30)`, drops unusable paths with a warning, runs
  `git add -A -- <paths>`, `git diff --cached --quiet -- <paths>`, then `git commit -q -m <message> -- <paths>`,
  and returns `HEAD`'s hash. Any failure (git missing, not a repository, `index.lock`, timeout, busy lock) is
  logged and gives None.
- `tests\test_history.py` (15 tests, all in temporary repositories; skipped without git). E34 and Z34 are named
  first in docstrings. Whole suite: 415 tests, all pass on three runs, including `test_types.py` (`mypy --strict`).
  The two-thread test uses the real clock and real locks.

## v1 code reused and why
- `lab.GIT_CFG` (neutral identity, gpgsign off, autocrlf off, hooks off), with the name and email the brief
  gives and `os.devnull` in place of `NUL`; `lab.git`'s no-window flag.

## Calls the brief didn't settle
- `GIT_LITERAL_PATHSPECS=1` is set on every git call except `check-ignore` (which refuses it and takes names as
  given), so a file named `a[1].md` is one file, not a pattern. `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE` and two
  more are removed from the environment, so a git hook parent can't point the call elsewhere.
- A folder without its own `.git` returns None even inside another repository (no commit into a repository above).
- The repository folder itself is dropped as a path (it would be a blind `git add -A`); relative paths are taken
  relative to the repository; duplicate paths are listed once.
- The message: control characters (C0, DEL, C1) become spaces, runs of whitespace collapse, then it is cut to 200
  characters. A newline therefore separates words rather than joining them.
- The first commit of a repository with no commit yet works (tested).
- `repo_of` resolves both sides and compares whole parts, so a deleted file still gets its repository.

## Left
- Nothing for this step. Not committed. No contradiction with SPEC.md or v1.
