# Step 44 report

## Built
- `flows\briefs.py` (437 lines, 335 without docstrings, comments and blank lines, against the brief's "about 340"): `RECIPE_VERSION`, `QUESTIONS`, `Group`, `groups`, `next_group`, `previous`, `silent`, `problems`, `brief_part`, `family`, `copy_blocks`, the phase `brief`.
- `engine\queue.py`: a step goes to its group's family. `engine\trigger.py`: the group's effort. `engine\phases.py`: `BLOCKS`, the placeholders `recipe` and `questions`, `blocks\*` protected.
- `build.PARTS` has `brief_part` and `checks.brief_check_part`; `briefs` in `NOT_FLOWS` and `test_the_folder`; `plan.doc` (was `_doc`) and `plan.block_names`.
- Prompts: `execute_brief.md` in v2's words with what the program checks and E85; `brief_groups.md` (Look steps apart, the effort line); `execute_step.md` (the folder, E85); `execute_base.md` (the folder).
- Tests: `tests\test_briefs.py` (40).

## Calls I made
- `groups` gives each group's whole range; `next_group` narrows it to the steps not done. The number of a group (`family`, `recipe`, `problems`, tries, `brief-NN`) is the first step in its brief's file name, also after that step is done.
- While `PROGRESS.md` says BLOCKED and a step is left, `brief_part` waits as `blocked`, whatever the brief's state: nothing after it runs while a question is open.
- A run that ends with a question keeps what it wrote (v1), with what it lacks listed, so the next run after the answer completes it; a whole brief gets its writer and its check.
- A fix run cut before it touched the brief leaves it: `settle_brief` as it is would delete it.
- E85: closed code blocks aren't looked at (formats and examples, such as XML namespaces), the day stands on the same line, and a date inside the address doesn't count.
- The prompt names `GUIDE.md` too (v1 didn't; the brief's check reads it), and gives each silent question a short hint from RECIPE 8.
- `blocks\*` is protected by `phases.build_spec` when the folder is there, not by `phases.protected`, whose exact list an older test holds (step 117 changes that list).
- `family` picks with the quota readings saved in `state\`, since its signature has none; it asks no program.
- Two assertions of step 43 in `test_guide.py` changed, since this step changes their rule: the guide is no longer the last part, and after the yes the brief's run is planned (still no plan check). The brief's list of older tests doesn't name them.

## Doubts
- For step 45: `family` may answer otherwise than the player the queue had already given the first step of a group (other readings, a moment later). Its setup has to refuse or follow, not run on the other one.
- Claude's takeover of a group (the switch went off) is written only when `family` is asked again; until then the queue decides it anew each pass.
- A brief run has no web access, so for another program's behaviour it mostly writes "not known: take the safer reading" (E85).
- What a step needs of a group not built yet can't be fixed by a brief run (`PLAN.md` isn't its to write): it fails twice and waits. The plan's check should have caught it.
- Step 117 or 119 ("BLOCKED for the planner") has to set the state back when it reopens a brief, or `brief_part` shows the user's `blocked`.

## Caught before green
- Type check (gate): I reused `name` and `body` for a value that may be None.
- Suite: the two assertions of `test_guide.py` above.
- Own tests: two mistakes in the tests themselves (a clashing argument name; a map left changed by the case before).

## Not tested
- A real brief run by Claude or Gemini: whether it keeps the form at the first try, and how many tries it takes.
- A block's copy and its protection in Ubuntu's sandbox.

## Ideas this opened
- `briefs.problems` could be asked after a brief's check, as `plan.problems` is for a plan, so a check can't break the form. Nearly free now; a few lines in `checks`.

## Left undone
- Step 45: ask `family`; give the step prompts `plan.blocks_text` and `copy_blocks`. Step 117: the acceptance files in the brief's prompt and may-write. Steps 53 and 54: a Look group waits as `building` until `DESIGN.md` is there. Step 118: its part goes before `brief_part`.

## Tools
- Files read whole or by line ranges (trial X3 "without"); v1's `idle_runner.py`, `lab.py` and `tasks.py` by line ranges. `python -m unittest`, `run_all.py 12` (mypy inside it); small edits by a Python script in place.
- No packages installed; nothing started Ubuntu, a sandbox, the emulator, Claude or agy.
