# Step 43 report

## Built
- `flows\guide.py` (428 lines, about 300 of them program): `Book`, `text_hash`, `split`, `part_named`, `state`, `gaps`, `step_numbers`, `agreed`, `waits`, `approve`, `guide_part`, the phase `guide` and the empty `after_guide`. Ported from v1's `lab.py` and `idle_runner.py`.
- `build.PARTS` has `guide_part` after the questions; `guide` in `NOT_FLOWS` and `test_the_folder`; `guide.agreed` in the gate's `UNDER_THE_LOCK` (no other line). `execute_guide.md` in v2's words.
- Tests: `tests\test_guide.py` (39), with v1's guide cases, v1's hash on five texts and every way of approving a strict app.

## Calls I made
- Only a `GUIDE.md` that a run's end agreed to (`agreed` in `state.json` is its hash) waits for the user and can be approved. The brief tells a half guide by `last_run` after a power cut, which misses a run that is still writing: its prompt says to save as it goes, so the user would be asked to approve half a guide. Price: a guide whose `state.json` is broken is written again, from the draft.
- With a yes, the plan's `"skipped"` row becomes `"owed"` (and a row in `owed`), as every other owed check looks. The brief says to take the row out of `checks`; then `checks.due` would plan a plan check right after the approval and rewrite an approved plan.
- Only `checks=True` is a yes. A no to a switch that is off isn't pressed: `set_switch` would stop whatever runs on the app.
- Everything that refuses an approval is asked before the switch is pressed, so a refused approval presses nothing.
- The prompt also gets the plan's building blocks and a line on the notes in `PROGRESS.md` (the answers to a check's questions).
- An `after_guide` hook is given the manual's text from before the run (None: there was none).
- `waits` also gives the sentence for an unfinished guide and for a work that is gone.

## Doubts
- safety: if the approval fails after the switch was pressed (the guide changed in that instant, or the journal is busy), or is taken back later, the yes to Gemini stays. It is the user's own and has its own Take it back (the brief's "an action of its own").
- Step 50: a change run that ends on an unapproved guide without `agreed` or putting the text back would have the guide written again. Its settle has to do one of the two.

- **Settled by the conductor (2026-12-27).** The safety doubt is accepted: the yes is the user's own, stands in the conversation and has its own Take it back. The first two calls are right and stay.

## Caught before green
- Unit test: `files.set_aside` takes a clock; I had left it out.
- Unit test: a guide changed since the page showed it was refused as unfinished, not as changed (the order of the reasons).
- My own reading: the guide a run is still writing could be approved (the first call above); `split`'s spacing differed from v1's; my "busy" test passed on `work_runs`' lock, not on the draft's.

## Not tested
- A real guide run by Claude or Gemini: the format, a section per part, the length.
- A page sending `shown` and `h` (there is none for builds yet).
- A real power cut; the half file and the lost run's record were made by the tests.

## Ideas this opened
- none

## Left undone
- `asks`, the estimate, the sources and `missing` (step 116); the manual and `MANUAL.html` in `may_write` (step 48); unsaved map edits and an unanswered change in `waits` (steps 50, 51).
- The owed plan check is made by step 118's `owed_part`; until then it is only listed.

## Tools
- `reading.py map` and `show`; v1's `lab.py` and `idle_runner.py`, the brief and a few module heads by line ranges; `python -m unittest`, `run_all.py 12` (mypy inside it).
- Opened whole beyond the rule: `build.py` (152 lines), `journal_gate.py` and `test_gates_of_g6.py` (the two gates), the step's acceptance file, both `execute_guide.md`, and the reports of steps 125, 42 and 115.
- v1's hashes came from running `guide_hash` alone, cut out of its source. No packages installed; nothing started Ubuntu, a sandbox, Claude or agy.
