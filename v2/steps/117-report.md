# Step 117 report

## Built
- `flows\acceptance.py` (757 lines): the list and what a brief must bring (`listed`, `problems`), the phase `trial` and `trial_part`, what a brief check does with the tests, `seal`, `seal_part`, the upkeep, `activate`, `broken`, `gate`, `reopen`, `promises_left`; `prompts\execute_trial.md`.
- Joined: `briefs` (prompt, may-write, problems, settle), `checks` (a brief check may write the tests; `acceptance-NN`; an unfinished one puts them back; a changed test runs on `.trial\code\`), `gates.run_all`, `PARTS` and the upkeep, `phases.protected`, `queue` (a trial is picked like a step; `check_key`), `trigger` (the fast model), `[models] trial`, `[effort] trial`, `NOT_FLOWS`.
- Older tests: `test_phases.py` (protected list), `test_registry.py` (`test_the_folder`), and **one the brief doesn't name**: `test_briefs.py` pinned the last three parts of `PARTS`, which `trial` and `seal` change.
- Tests: `tests\test_acceptance_of_apps.py` (40).
- Size: more than twice the brief's 330, and past the 400 where a step should stop. The whole step is built and green. The carry-over of the list around two runs, the trial as a full phase, and writing into the code safely take most of it.

## Calls I made
- Tests are asked for only when `PLAN.md` names a test command (a v1 plan has none), so briefs without a list stay good.
- After a brief or brief-check run the program puts an earlier group's sealed test back, with a note, and keeps its own marks in `MANIFEST.json` whatever the run wrote.
- `activated` is `{target, sha256}`. When a fix moves a target, the old copy goes, only if it is as the program left it.
- A check of taken-back tests may not write the brief, so it signs `steps\acceptance\NN-check.md`.
- The trial runs each test by itself, to name which did wrong. Exit code 126 or 127 is the environment: a try, and after two the check is told nobody ran them.
- The trial's copy keeps `.venv` and `node_modules` (no caches) and takes no links; its build environment lies in `.trial\.build-env\`.
- A brief run cut short that finds nothing keeps the listed problems, else the trial's failures would be lost (changes step 44 a little).
- A brief check that used up its tries counts as unchecked for the seal.
- `work_runs.build_of` answers for a work without a proposal (the sealed test asks `trial_part` so).
- A planner's fix that changes the brief too gets the brief check as before, beside the check of the tests.

## Doubts
- **Closed on 2026-12-27:** the throwaway copy lets Ubuntu copy its own links, and the tests run on it at the place of the original, so an app's `.venv` works there (tried in the real Ubuntu).
- safety: tried with junctions on made-up folders: the copy takes nothing through one, deleting `.trial\` doesn't follow one, and no test is written through one. A link made in Ubuntu inside `.trial\`: not known: take the safer reading (if Windows can't delete it, the step waits).
- **Settled by the conductor (2026-12-27).** Tried with real links from Ubuntu: `.trial\` couldn't be deleted once a venv was in it (`lib64`). Closed by `files.unstick`, which the journal's delete uses too. Also closed: `reads.guard` didn't know `.trial\code` as a code folder (`reads.CODE`). Tried too, and left for the group check: the copy of a venv has no `python`, so the tests in it end with 127 and nobody has run them after two tries.
- A `.venv` made in Ubuntu loses its links in the copy (not tried): tests that use it would read as failing in the trial, which costs one planner fix run.
- Android and Windows apps: the copy has no `.build-cache` and the trial no internet, so their builds likely can't run there. Worth asking in the group check.
- `gate` runs all targets at once, as the brief says, so "one passed for each file" is a count: a file with two tests can hide one with none.

## Caught before green
- Suite: the `PARTS` assertion in `test_briefs.py` (above).
- Type check: a variable reused in `keep`.
- My own reading, then a test: `keep` would crash on a list that was already of the wrong shape before the run.
- Own tests: four mistakes in the tests themselves (a rules file's shape, a brief's name, an order, a count).

## Not tested
- A real trial in Ubuntu, and a real planner writing the tests and the list: how many tries it takes, what the fast model costs.
- The emulator around an Android trial.

## Ideas this opened
- `gate` could run one file at a time, as the trial does: "each file passed" would be exact. A few lines and some seconds a step, with step 45.

## Left undone
- Step 45: call `activate` before each try and turn what it returns into a brief fix; nothing does yet.
- Step 119: before `reopen`, set `PROGRESS.md` back from BLOCKED, or `brief_part` shows the user's question. A second round raises `WorkError`.
- Step 121: a plan change sets aside the sealed tests and `.trial\`.

## Tools
- `reading.py map` and `show`. Whole files opened: `briefs.py` (changed all through), `work_runs.py`, `build.py`, `hooks\gate.py`, two prompts; parts of `claude.py` and of older tests by line range. Changes to existing files by small Python scripts in the scratchpad.
- `python -m unittest`, `run_all.py 12` (mypy inside it). No packages installed; nothing started Ubuntu, a sandbox, the emulator, Claude or agy.
