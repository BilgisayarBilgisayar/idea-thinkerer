# Step 113 report

## Built
- `store\plans.py` (110 lines): `facts` and `promises`, pure.
- `flows\gates.py` (598 lines): `box`, `run`, `counts`, `tests`, `checker`, `silenced`, `names`, `privacy`, `run_all`.
- `store\work.py`: `md_sections` takes no heading from inside a closed code fence.
- `[runs] gate_minutes`, `[privacy] names`; `gates` in `NOT_FLOWS` and `test_the_folder`. Tests: `test_gates.py`.
- Size: `gates.py` is about twice the brief's 300 lines (448 without comments and blank lines). The silenced-line rules for five languages, the gate-file comparison and the reading of added lines take most of it. All of the step is built.
- Tried in this PC's Ubuntu on 2026-12-27, on made-up folders: no internet, while a server of its own on 127.0.0.1 answered; the folder beside the code folder, `/home`, `/mnt/c/Windows` and `cmd.exe` aren't there (the code folder's own parent folders are, each holding only the next one); `.git` and the env folder are read-only; the command's exit code comes back behind the marker; a `sleep` that doesn't end gives 124; a background process is gone afterwards; stdin is empty; `form`'s build environment script works in the box. A `.exe` compiled in the box did not start from inside it (WSL's interop found no socket); outside the box the same file ran.
- Runner summaries in `test_gates.py`: unittest, `node --test` (both reporters) and `go test -v` were printed in that Ubuntu. pytest (docs.pytest.org, how-to/output and getting-started), cargo (the Rust book, ch11-01) and `dotnet test` (vstest's `Resources.resx` and `ConsoleLogger.cs`) are from their sources, read on 2026-12-27. gradle and MATLAB use the app's own `tests:` line.

## Calls I made
- Gate files are compared with the version the work got (at the baseline, else in the first commit after it that added the file) instead of with the baseline alone: else the `mypy.ini` that step 1 makes would fail every later step. A new one counts from its first commit on. This relies on step 45 committing each step that passed.
- In `pyproject.toml` the whole `tool.mypy`, `tool.pytest` and `tool.ruff` tables are compared, not only their header lines.
- A skip's text needs 5 letters in every language. `eslint-disable` needs `-- reason` (words without `--` are read as rule names). `it.only` and `describe.only` count like `test.only`; a test can be skipped with `skip: 'why'`.
- The 1 MB limit is for text files; a binary file is looked at by its name only, whatever its size. A UTF-16 file is read as text.
- The box starts with an empty environment (`--clearenv`) and a fixed `PATH`, `HOME` and `LANG`, with nothing on stdin. A missing `bwrap`, or an error of `bwrap` itself, is "broken".
- A private word in a file's name is left out of the finding.
- The email expression also asks that a match starts where its run of characters starts: the same matches, but a long embedded blob no longer takes minutes.
- A gate keeps the last 8,000 characters of the output, and names at most 30 findings.

## Doubts
- **Changed on 2026-12-27 (fewer guards):** what looks private is noted and stops nothing; no finding for a link or a big file; a made-up address (`example.com`, `.test`) and a value that doesn't look random (`STORAGE_KEY = "my-app-settings-v1"`) don't count; a changed test or type-check setting passes when a new comment says why; a plan without a test command is noted; jest's and vitest's counts are read.
- pytest and mypy aren't installed in this Ubuntu, and the box holds no home folder. A plan's `python3 -m mypy` without it ends with exit code 1, so the app "fails" where the environment is at fault (only 126 and 127 are "broken"). Steps 42, 43 and 45 should see to it that tools are in the app's own `.venv` or installed for the whole system.
- Only the last 64 KB of output come back: a very long `go test -v` or cargo run would be counted low and fail as "fewer passed".
- `dotnet test` on Microsoft.Testing.Platform may print another summary than the one read here (not known: take the safer reading, so it fails as "names no number of tests").
- For step 45: Windows' git can't add a link made in Ubuntu ("Function not implemented", tried), so nothing is committed after a "a link" finding.
- For step 45: the scans run before the tests, so a file the tests write into the code folder is scanned only by the next run of the gates. Running `privacy` again right before the commit is free.

## Caught before green
- Unit and acceptance tests: unittest's `errors=` and `skipped=` were read with a leading space, so they weren't counted.
- `test_privacy` (gate): two made-up addresses stood whole in my test file.
- My own timing trial: the copied email expression was quadratic (about 2 s for 40,000 characters).

## Not tested
- `run_all` as a whole against the real Ubuntu (only `box` and `run`), and a real Gradle or Windows build inside the box.
- Real output of pytest and cargo (neither is installed) and of `dotnet test` (a test project needs packages from the internet).
- `names` with this PC's real user folder and git identity: tests use made-up ones.

## Ideas this opened
- `gates.privacy` needs only a folder and a commit, so it could also look at what "Update my folder" is about to copy to the user. A few lines, with step 56.

## Left undone
- The acceptance tests (step 117) and the start (step 123) aren't in `run_all` yet; a comment marks their place. `stash.away` around it is step 114's; nothing calls `run_all` before step 45.

## Tools
- `python -m unittest`, `v2\tests\run_all.py 12` (mypy inside it), Git Bash with a stand-in `bwrap` for the script test, Ubuntu through `wsl.exe` for the trials, web pages for the three runners not run here. No packages installed.
