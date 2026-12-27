# Step 42 report

## Built
- `flows\plan.py` (335 lines): the parts and phases "form" and "plan", `form_note`, `plan_format`, `problems`, `blocks_text`.
- `store\plans.py` (110 to 300 lines): `Made`, `steps_of`, `usual`, `problems` (steps, facts, use log, promises, brief groups, `Makes`/`Needs`).
- `build.PARTS` has the two parts; `work_runs.build_of`; `queue.assign_players` keeps a task with `claude_only` on Claude; `plan` in `NOT_FLOWS` and `test_the_folder`; `blocks` and `problems` in `PLACEHOLDERS`.
- Prompts: `execute_plan.md`, `plan_format.md`, `execute_form.md`, `rules.md`. `store\work.py`: nothing to do.
- Tests: `tests\test_plan.py` (27).
- Size: about 525 lines of program against the brief's 390, nearly all of it in the checks: one sentence for each thing a plan can lack, and the reading of `Makes` and `Needs`. It is all one part and green, so nothing was cut off.

## Calls I made
- The plan's `{{rules}}` comes from `work_runs.values` (`rules_exec.md` with the user's words), as v1 and step 125 have it. The brief says "`values` gives no `rules`", which isn't so; leaving them out would have dropped the user's rules for the app and sent the run to read `about-me.md`, which it can't.
- "On Claude only when the app is strict" holds even where `allow_gemini` is on: the form run of a private work carries `claude_only`, a small change in `engine\queue.py`.
- `form_part` says None once there is a `PROGRESS.md` (v1), so a planned v1 work without `form.json` gets no form run.
- B055 reads `[ubuntu] build_steps` (through `task.data["ubuntu"]`); the brief's `[runs] build_steps` doesn't exist.
- A new app's plan must write `MAP.md`; work on an app without a map is asked for none. Work on an app with one starts from a copy of it, also kept as `.map\project-base.md` (v1's `start_map`).
- Every step needs its `## Step NN` section and its place in a brief group, ticked or not, as rule 3 says.
- "1 thing is missing", not "1 things are missing". A run that never reached the model saves no list.
- A `Needs:` may also be written `(step 01)`. `Makes: none` is allowed, as `Needs: none` is.

## Doubts
- A work with steps and no `PLAN.md` is planned again (rule 2). For a v1 work with ticked steps the run could write `PROGRESS.md` anew; the prompt doesn't say to keep the ticks.
- `form_note` is v1's words, which say "A page on this PC: a page on this PC: ..." twice over.
- `map_format.md` still says a map that can't be read "is thrown away"; a plan's stays and is listed.

## Caught before green
- Unit tests: three wrong setups in my own tests (`runs.UNREACHED` is a tuple, a `rules.json` needs its `rules` table, the settings key is `job_players`). No fault in the program.

## Not tested
- A real form or plan run: whether it fills the new sections at the first try, and how many tries it takes.
- A plan by Gemini or Claude in Antigravity.

## Ideas this opened
- `steps_of` knows which step needs which: the work's tab could show what waits on what. Nearly free to read; the page's part later, with the build's page.

## Left undone
- An Android app's promise "works with the PC off" is step 116's (rule 3).

## Tools
- `reading.py map` and `show`; `python -m unittest`; `run_all.py 12`. One prompt was rendered from a throwaway script in the scratchpad.
- Opened whole: `store\plans.py` and `hooks\gate.py` (under 150 lines), `journal_gate.py`, `test_gates_of_g6.py` and `support.py` (a little over: the two new gates and the helpers), the step's acceptance file, the step 125 report and the prompts. The brief, v1's `idle_runner.py`, `lab.py` and `tasks.py`, and parts of the tests of steps 115 and 116 were read by line ranges.
- No packages installed; nothing started Ubuntu, a sandbox, Claude or agy.
