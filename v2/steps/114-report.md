# Step 114 report

## Built
- `flows\stash.py` (372 lines): `Tracked`, `covered`, `tracked`, `away`, `around`, `put_back`, `left_out`, `alerts`, `copy_data`, `new_name`.
- `registry.hooks`: `stash.around` before the emulator's; `stash` in `NOT_FLOWS` and `test_the_folder`. `gates.run_all`: the tests, checker and starts run inside `stash.away`; what it raises is a broken gate.
- `approval._make`: a project that isn't strict has its covered files left out before the baseline (`item.json` `left_out`).
- `needs`: `copy_data` is `stash.copy_data`, the upkeep `put_back_stash`, an `alert` for what stayed out; `status_lines` keeps both. `copy_data.py` skips `state\stash\`.
- Tests: `test_stash.py`, one more in `test_approval.py` and in `test_copy_data.py`.
- Size: about twice the brief's 200 lines. The walk that refuses links, the crash handling and the two things for Needs you take it.

## Calls I made
- "A work's folder" is `projects\<app>\work\<id>`, but not `work\requests`, which is code as a whole. Any other folder is scanned whole, `.git` aside.
- A link counts as covered also when what is behind it would be (`data/**` and a link `data`).
- `list.json` has `app` (for the alert and to see another run on the app) and, per file, `in` (the folder the run got: no link is gone through below it). Once a put-back has left something, its `pid` is 0, so a reused process id holds nobody up.
- `put_back` takes the newest stash first: of two files with one name, the later one gets the place. It waits while another process's run is on the app.
- `around` calls `put_back` only for runs with commands ("any other run: nothing"); the upkeep covers the rest.
- `approval` finds what to leave out with `stash.covered`, the reading a run uses, so the two can't disagree (`rules.data_rules` reads a never-read path more narrowly).
- A second sentence in the alert for what couldn't be moved back for another reason, and one for a list that can't be read.
- `engine\status.py` needed no change: `needs.status_lines` carries both lines.

## Doubts
- **Taken out on 2026-12-27.** `flows\stash.py` and its tests are gone (the user: far too much went into safety guards, and some would break the app in ordinary use). What stays: a strict app's code folder is made without its data files, and `reads.guard` starts no run on it while one lies in its folders (SPEC 13). The rest of this report is about what was there.
- safety: only what git tracks now is asked, as the brief says. A covered file that an earlier commit of the code folder holds (committed, then removed, or covered by a rule added later) can still be read with `git show`.
- safety (not known: take the safer reading): if the pass is killed during a gate, the command in Ubuntu may go on until its `timeout`, and no current run file says so, so the next pass could move the files back under it.
- For step 45: a build that makes a file its rules cover (a made-up `*.csv`) and commits it would stop every later run with commands on that app (`Tracked`). The step's commit should leave covered files out.
- For step 45: `gates.run_all` must be called outside the journal's lock, or a work with covered files is "broken" (the lock isn't re-entrant).
- For step 88: a v1 work whose baseline holds covered files gets no run with commands.
- The stashed files are named by numbers, so the user learns which is which only from `list.json` there. The alert doesn't say so (the brief's sentence is kept).
- A rule like `data/**` covers each file, not the folder, so a big data folder is renamed file by file, twice a run.

- **Settled by the conductor (2026-12-27).** The first safety doubt is closed for a strict app: `away` also asks which files any commit added (`_in_history`), since deleting the file is what a user does after the refusal, and `git show` would still have it. For another app what git tracks now is enough. The second is accepted: what runs on after a killed pass has no internet, and its output goes nowhere.

## Caught before green
- My own reading, then a test for it: put back oldest first, a killed pass could give the place to the older of two files with one name (nothing lost, but swapped).
- `test_reports` only, for the report's stub.

## Not tested
- A run in the real Ubuntu sandbox with files stashed, and a pass really killed (each crash point is a fake that dies in place of a rename or delete).
- A really different disk (a fake raises `EXDEV`); a file open in another program was tried for real.
- A link made in Ubuntu: Windows takes it for a file, so it would be moved as one and not followed (not tried).

## Ideas this opened
- `list.json` knows where each file was, so About could show what stayed out with a "Put it back" button per file (the old one beside the new). Some 40 lines, with the page work (step 68).

## Left undone
- none of step 114.

## Tools
- `python -m unittest`, `run_all.py 12` (mypy inside it). Whole files read: `reads.py`, `patterns.py`, `needs.py`, `approval.py`, `registry.py`, `files.py`, `gates.py`. No packages installed, nothing started in Ubuntu.
