# Step 02 report: files

## Built
- `v2\thinkerer\store\files.py` (261 lines, imports nothing from `thinkerer`): `read_text`, `read_json`, `read_doc`,
  `write_bytes`, `write_text`, `write_json`, `write_doc`, `fresh`, `safe`, `pid_alive`, `lock`, `UnsafePath`, `Locked`.
- `v2\tests\test_files.py`: 41 tests (whole suite: 103, all pass). Z30 and F019 docstrings name their lines. The
  symlink and the junction (`mklink /J`) cases of `safe` both ran here (no skips). Also an ast scan: no module under
  `v2\thinkerer\` except `store\files.py` calls `os.replace`, `open(..., "w"/"a"/"x"/"+")`, `.write_text` or
  `.write_bytes` (plus a test that the scan catches each).

## v1 code reused and why
- `common.write_text` (atomic write), `webui.read_doc`/`write_doc` (line ends), `idle_runner.pid_alive` (OpenProcess,
  exit code 259), the `O_CREAT | O_EXCL` lock of `idle_runner.acquire_lock`: folded into one module as the brief says.

## Calls the brief didn't settle
- `read_text` and `read_json` read bytes and decode UTF-8 (no newline translation); a non-UTF-8 file gives the default.
- `read_json` with a non-container `default` (e.g. `None`) returns any parsed type.
- `read_doc` raises if the file is missing or not UTF-8 (as v1); `write_json` has no trailing newline (as v1).
- `safe` also refuses a `rel` with only blanks, a leading `/` or `\` even on POSIX, trailing-dot/space reserved names
  (`con.tar.gz`, `CON .txt`); the returned path is `Path(root) / rel` (not resolved). `safe(root, ".")` is refused
  as "the root itself", as is any `rel` that resolves to the root.
- `pid_alive` also returns False for a non-int; on POSIX `PermissionError` from `os.kill` counts as alive.
- `lock`: a lock record whose `pid`/`started` aren't numbers counts as unreadable (judged by file mtime and `clock()`).
  If the stale rename hits `PermissionError` (file busy on Windows) the taker doesn't spin: it falls to the timeout
  check. After a successful rename it checks that what it moved is the record it judged stale (same token); if
  another taker had created a fresh lock in between, it links it back (`os.link`, fails harmlessly if the name is taken).
- Stale lock file names are `<name>.<pid>.<random>.stale`; the waiting step is 100 ms (shorter on the last step).

## Left
- Nothing. SPEC.md and the brief agreed. Not committed or pushed, as asked.
