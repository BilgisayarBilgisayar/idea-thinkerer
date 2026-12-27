# Step 123 report

## Built
- `flows\starts.py` (260 lines): `page_script`, `page`, `windows`, `android`, `permissions_of`, `permission_gate`, `ASK`, `start_gates`.
- `flows\gates.py`: `run_all` asks `start_gates` last, and not after a broken gate; `marked` is split out of `run`, for the scripts that go to Ubuntu outside the sandbox; `limit` gives `gate_minutes` in seconds.
- `starts` in `NOT_FLOWS` and in `test_the_folder`. Tests: `test_starts.py` (14).
- Tried: `ASK` for real on Windows; the page's script in Git Bash in its three endings (answers 0, ends early 3, never answers 1).
- aapt2's line formats are from its source (AOSP `tools/aapt2/dump/DumpManifest.cpp`, main, read 2026-12-27): `uses-permission: name='%s'`, `uses-permission-sdk-23: name='%s'`, `uses-implied-permission: name='%s'`, `permission: %s`, `package: name='%s'`, `launchable-activity: name='%s'`.

## Calls I made
- The file a build makes must end in `.exe` or `.apk`, else it fails without running: it is deleted first, and a wrong plan line must not delete a source file.
- A work without PROGRESS.md, or with no steps in it, has nothing to start.
- In `run_all`, an existing project's build environment is made for the forms its plan's starts name: it has no `form.json`, so it counted as a page, and an Android build would find no SDK.
- `start_gates` takes `run` as the brief writes it and doesn't use it: the parts' signatures take `env_file` and `bash`.
- `ASK` goes to `python3 -I -c`, so nothing of ours is written into the sandbox; it reads only the status line. A page has 30 s (its command 60); a build and the emulator's work have `gate_minutes`, the latter plus the boot.
- A build's exit code is the app's, 126 and 127 too, as for the tests. Every start gate is named "it starts"; `why` says which.
- An existing project whose plan has neither a start nor `none: <why>` gets no start gate. A start for an unknown form fails.
- `uses-permission-sdk-23` counts; a permission Android only implies, and one the app declares, don't.
- A package or activity that is no name fails "it starts" without starting the emulator.

## Doubts
- A missing `gradle` or `dotnet` (exit 127) reads as the app failing, as with a missing test tool (113's doubt).
- An existing Android or Windows project's build runs get their sites and settings from `form.chosen`, which says page. Steps 125 and 45 should take the plan's start forms too, else the offline build here finds nothing downloaded.
- An app that crashes and is started again by Android within the 3 s would still have a process, so it could pass (not known).

## Caught before green
- Nothing in the code. Two expectations of my own tests were wrong (the gates' names; the wait script is quoted once more inside the command).

## Not tested
- Everything in the real Ubuntu: a page inside `bwrap` (its `wait -n` and `kill` ran in Git Bash only), a Gradle and a Windows build offline in the box, `aapt2`, the emulator's boot, install, `am start` and `pidof`. All belong on R2's list.

## Ideas this opened
- While the emulator is up, one `adb exec-out screencap -p` would give a picture of the app's first screen: a few lines here, and step 47's report or a Look step could show it.

## Left undone
- none of step 123. The acceptance tests (117) aren't in `run_all` yet, `stash.away` around it is step 114's, and nothing calls `run_all` before step 45.

## Tools
- `reading.py map` and `show`; `sed` for module constants of `emulator.py`, `form.py` and v1 `buildenv.py`. Whole files: `journal_gate.py` (about 200 lines) and `test_gates_of_g6.py`, to see what needs a lock and `private=`; `test_sizes.py`.
- `python -m unittest`, `run_all.py 12` (mypy inside it), Git Bash for the page's script, WebFetch for aapt2's source. No packages installed.
