# Step 45 report

## Built
- `flows\steps.py` (370 lines): `begun_part`, `step_part`, `upkeep`, `progress_after`, `settings` and the phase `step` (setup, what it may write, prompt, settle), after rules 1 to 10 of the brief.
- `flows\putback.py`: `resume` and `restore`; `put_back` returns the folder in `.tries\` it saves into. `flows\gates.py`, `flows\acceptance.py`: `step` for `run_all`, `gate` and `broken`; `acceptance.copies`. `flows\group_checks.py`: a fix asks the gates with step 0. `flows\briefs.py`: a reopened test has the brief planned. `flows\build.py`, `flows\registry.py`: the two parts, the upkeep, `base_settings`, `steps` in `NOT_FLOWS`.
- `engine\phases.py`: `.tries\*` is protected, and `RunSetup.protected` holds what one run's setup adds.
- `prompts\execute_step.md`: the program ticks; the report has RECIPE 19.2's sections; `{{acceptance}}`, `{{problems}}`, `{{blocks}}`.
- `tests\test_steps.py`. Older tests changed: the lists of `PARTS` in `test_acceptance_of_apps.py`, `test_briefs.py` and `test_group_checks.py`, `test_the_folder`, and the protected list in `test_phases.py` (the brief didn't name that one; it compares the whole list, so `.tries\*` had to go in).
- Program added: 439 lines (`steps.py` 370, the other modules 69 added and 25 removed).
- B055 is pinned by the test that was there (`test_plan.py`, "B042, B055"); R053 by `test_steps.py`.

## Calls I made
- A new field `RunSetup.protected` instead of a list made outside the setup: the setup is the only place that knows the activated tests and the files in `steps\`.
- When `activate` fails in the setup that began the step, what it wrote is taken back and `.tries\open.*` goes, instead of leaving it: nothing of a run is there, so the step hasn't begun.
- A "For the planner:" question of a run that was cut short goes to the planner too, settled not ok, instead of to the user.
- Gates that raise count as "broken" (the work stays), instead of as a failed try.
- A journal lock that stays busy at the start of a settle is no try, and the next pass goes on from `.tries\`.
- The report of a failed try is moved, not copied, into the try's folder, and `checks.txt` holds every gate's output, the green ones too.
- Only `form.git_excludes` is added to `.git\info\exclude`, as the brief says; installed packages are left to the lines `approval.code_folder` writes.

## Doubts
- safety: a file the user puts into an app's code folder while a step has begun (cut short, waiting for its next run, maybe for days) is taken for the run's: committed when the step goes green, moved to `.tries\` when it fails or when the user ticks that step by hand. A copy stays in the history or in `.tries\`. It is the case accepted for group fixes (step 118), with a longer window.
- safety: an ignored file that an earlier step made and a later step changes goes back to how it was after the commit, as if it were the user's (the case the brief's review names and leaves).
- A PC crash between a commit that the run made itself and its settle leaves that commit; `resume` then doesn't find the state from before, so a later failed try doesn't take it back.
- A busy lock at the end of a settle (not at its start) after a try was put back leaves the run's report in `steps\`, and the next run then counts as having said it is done; the gates still judge.

## Caught before green
- Three of my own tests were set up wrong (the text of a runaway stop, a guide book without a yes, the line under `## Blocks`).
- mypy: a name not imported in `acceptance.py`, in a function that then went.
- The size: 446 lines added at first; docstrings and a few lines were cut to 439.

## Not tested
- A real run by Claude or Gemini, and Ubuntu: that the sandbox refuses writes to the activated tests, `PLAN.md`, the files in `steps\` and `.tries\` (for R2).
- A real gate run after a step (`gates.run_all` is replaced), and a real Android or Windows build with its emulator.
- A `git commit` that fails after `add`; a junction or a link made in Ubuntu inside the code folder.

## Ideas this opened
- A step whose work waits in the code folder could be shown on the app's page, so the user knows not to add files there.

## Left undone
- v1 pinned the audits to the step's commit (`audits.repin_after_step`); `audit_step.md` still tells the run that the runner does it, and nothing in v2 does. The brief doesn't name it.

## Tools
- `reading.py map` and `show` for most reads.
- Opened whole beyond the rule: `flows\work_runs.py`, `flows\putback.py` (the brief names both), `flows\build.py` (155 lines), `engine\phases.py` (`RunSetup`, `protected`, `build_spec`), the sealed acceptance test and the top of `test_group_checks.py` and `support.py`.
