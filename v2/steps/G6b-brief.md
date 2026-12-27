# Brief for the first part of G6b: a step is built, and a first report (steps 45 and 126)

**Written 2026-12-27, the lighter way (X4 in `PROCESS.md`).** Its acceptance tests are tried on a throwaway version. Gemini checks only step 45's rules 3, 4, 5 and 8 (the user's files, what a run may write, the sandbox).
Written for the builder of each step (Claude Sonnet, effort high) and for Gemini. It follows recipe 1.6; where it and `SPEC.md` disagree, SPEC wins and the report says so.

**What it makes:** v2 can build an app from the approved guide book to the end by itself, and says what it built. Blocked steps with a page (119), a second opinion (46), failures in old code (120) and the final
check (47) wait. "The gates", "a step" and "an acceptance test" below are the app's, not v2's.

**The rules** of `G6-brief.md` ("Rules for every step of G6", "How the pieces fit") hold. Both steps are in the half of X3 with the reading program: find your way with `python v2/checks/reading.py map <files>` and `show <file> <name>`.
**Size is a limit:** over 440 lines of program in step 45, or 190 in 126, you stop at the first whole part that is green and say what is left. A case needs a rule or a test only when it can happen in ordinary use (RECIPE 21.4).

---
## Step 45: Steps (about 7%)

Pins: **E46, B012, B016–B019, B031, B032, B035, B054, B055, R042, R051–R053, S028, S035** (B055 and R053 are built: name their test). Modules: `v2\thinkerer\flows\steps.py` (new, about 270 lines); small changes in `flows\putback.py`,
`flows\gates.py`, `flows\acceptance.py`, `flows\group_checks.py`, `flows\build.py`, `flows\registry.py` (`NOT_FLOWS`; `hooks`), `prompts\execute_step.md`. Read: `work_runs.py` and `putback.py` whole; `group_checks.py`: `_fix_setup`, `_fix_settle` (the nearest
thing to this step); `gates.py`: `run_all`, `ready`, `note`; `acceptance.py`: `activate`, `broken`, `gate`, `reopen`; `briefs.py`: `brief_part`, `family`, `copy_blocks`, `next_group`; `engine\trigger.py`: `_execute`; `engine\bases.py`: `step_base`; `store\work.py`:
`parse_progress`, `answer_question`; v1 `runner\idle_runner.py` 1336–1340 and 1755–1800.

```python
# flows\steps.py
def step_part(ctx, cfg, work) -> Task | Wait | None                  # phase "step"; last in build.PARTS
def progress_after(before: str, after: str, *, done: int = 0, day: str = "") -> str
def settings(ctx, work) -> tuple[bool, dict[str, Any], list[str]]    # Hooks.base_settings (R050)
# flows\putback.py
def begin(work, code, owner: str = "") -> Before                     # the owner is kept in open.json
def resume(work, code, owner: str) -> Before | None                  # what `begin` kept for this owner, while HEAD is still there
# flows\gates.py and flows\acceptance.py
def run_all(ctx, work, *, before, removed=0, bash=wsl.bash, step: int | None = None) -> Verdict
def gate(ctx, work, facts, run, step: int | None = None) -> Gate | None
```

1. **Which step** (B035): the first unticked one, with its brief (`data["brief"]`), its own "(about N%)" as the cost, label `step 03`. BLOCKED: `Wait("blocked")`. Its tries used up: `Wait("failed_twice")` with the step's name and the first line of
   `problems["step-03"]`. The phase is `step`: job `step`, role `execute`, cost key `step`; the trigger already gives it a shared start on its first try.
2. **The family** (E40): the setup asks `briefs.family`. When it isn't the family of `task.player`, `NotNow`: the next pass gives the step to the right one (`queue._keep_family`).
3. **What the setup does, in this order:** `putback.resume(work, code, "step-03")`; when there is nothing, `putback.recover`. `work_runs.setup(commands=True)`. No `.git`: `NotNow`. The lines of `form.git_excludes` that `.git\info\exclude` lacks are added (B012, B032).
   `gates.ready`. `putback.begin` unless resumed. Then `acceptance.activate`: after `begin`, so the tests count as the run's own files, go into its commit, and go away with a failed try. What it answers: "holds another file already" and "isn't a plain
   path" become `problems` of the brief, with `NotNow`, so the brief is mended; anything else is `NotNow` alone. `briefs.copy_blocks`. **The setup runs twice for one run** when there is a shared start: the second time changes nothing.
4. **What the run may write:** the code folder, `steps\03-report.md`, `PROGRESS.md`, `alt-*\`. Never `PLAN.md`, a brief or another step's report. The same at the wrap-up.
5. **PROGRESS.md belongs to the program** (E46). `progress_after` starts from the text before the run. From the run's text it takes two things: the section "Notes for the next run", and `State: BLOCKED` with a "Question for you" that isn't
   empty. A tick, `State: DONE`, a step line that was changed or is gone: all as before. With `done`, that step gets `[x]` and `done <day>` at the end of its line (S035: whatever the run ticked or didn't).
6. **How it ends.** "Said done": the report isn't empty, or the run ticked its box.

   | The run | The code | What is noted | Settled |
   |---|---|---|---|
   | finished, BLOCKED with a question | stays, `open.*` too | the question and the notes | ok |
   | finished, said done, gates green | one commit `step 03: <title>`, `putback.end` | the tick, the notes, `gates.note`; `noted`: the noted gates as "name: why"; `tested_steps` when it ran commands in Ubuntu (B054); no report: a row in `gaps` | ok |
   | finished, not said done or gates failed; or a stop that counts as a try (`runs.try_verdict`) | `putback.put_back(..., "step-03-<run id>")`, `end` | PROGRESS.md as before; report and gate output moved beside the saved patch; `problems["step-03"]`: each failed gate with its why and the last 20 lines, and that folder | not ok |
   | finished, a gate is "broken" | stays | `gates_broken`; `problems["step-03"]`: the checks couldn't run, the work is still there | not ok, `counts=False`; but when `gates.ready` could ask right before, it is a failed try like the line above |
   | cut short (quota, a power cut, the user, no connection) | stays, `open.*` too | the notes | not ok |

   Green clears `problems["step-03"]`. Gates and git run before `work_runs.settle`, outside the lock; what is noted, inside it.
7. **`step` in the gates:** `None` is as now, every test that is switched on. A number means those of ticked steps and of that step. A step passes its own number, a group fix 0: else the tests of a step that was cut short fail a fix it has nothing to do with.
8. **A test the builder calls wrong** (RECIPE 6.3): a BLOCKED question that starts with "For the planner:". The state stays ACTIVE, the code stays, and `acceptance.reopen(ctx, work, 3, <the question>)` is called before `work_runs.settle`, since it takes the lock
   itself. `WorkError` (it was opened once already): it stays BLOCKED for the user.
9. **The prompt** (`execute_step.md`): the program ticks, not the run ("write the report; the program runs the tests and ticks the step"). New placeholders: `{{acceptance}}` (where this step's tests are in the code, not to be changed, rule 8's sentence), `{{problems}}`
   (what the last try failed on, and where its patch is), `{{blocks}}` (`plan.blocks_text`). The report's sections are RECIPE 19.2's, each with at least "none"; the line form of "Calls I made" stays, since `work_store.calls` reads it. As in v1: `step_read_fork.md` and
   "The rules for every idle run, above, still apply." for a copy (R051), `step_read.md` for a fresh start (R042); `report_checks` with or without commands (R051, R052); `audit_step.md` when the code has audits; the "stopped before it finished" lines when the last run was this
   step and was cut short (S028).
10. **`settings`:** whether a step would have commands now, its network and its deny rules, as the setup gives them. `registry.hooks` takes it from the build flow, like `active`.

**Silent questions.** *Power cut after the commit and before the tick?* The step runs once more on finished code, finds nothing to do and is ticked. *The run commits by itself?* `changed` compares with the commit before it, and `put_back` resets to it. *The run changed nothing and
says done?* The gates decide. *Two steps at once?* The pass lock. *Strict?* `work_runs.setup`, `reads.guard` and `gates.note` as for a group fix. *`[ubuntu] build_steps` off?* No commands and the unrun report; the gates still judge (B031). *Offline, keys, time:* n/a.

**Tests of step 45** beside the acceptance tests: each line of rule 6's table with real git and `gates.run_all` replaced; an Android and a Windows step's settings and a page's (B016–B019); a shared start (the setup runs twice); a group fix while a step is cut short (rule 7).

---
## Step 126: A first report (about 3%)

Pins: none (47's stay with 47). Modules: `v2\thinkerer\flows\report.py` (new, about 150 lines); `flows\build.py` (`PARTS`, `STAGES`, `upkeep`); `flows\registry.py` (`NOT_FLOWS`). Read: `store\plans.py`: `Facts`, `Start`, `facts`, `promises`; `acceptance.py`: `listed`, `promises_left`, `upkeep`; `store\work.py`: `calls_of`,
`md_sections`, `set_state`, `report_path`; `checks.py`: `answer` (an action of the user's); RECIPE 4.7 and 21.5.

```python
# flows\report.py
def text(ctx, work, title: str) -> str                               # REPORT.md
def upkeep(ctx) -> None                                              # writes it once every step is ticked
def report_part(ctx, cfg, work) -> Wait | None                       # after step_part
def tried(ctx, app: str, work: str, said: str = "") -> str           # the user tried it: the work is done
```

1. **When:** every step is ticked, the state is ACTIVE, there is no `REPORT.md`. The upkeep writes it (one work that raises stops no other), adds an `app` entry of kind `report` with `ref` to the conversation, and commits both in `projects`. No run, no tokens.
2. **Its sections, in this order:**
   - `## Not checked`, always first: what looks like a key (`noted`) before all else; "Nobody but its builder has looked at the whole app: the final check isn't built yet"; each row of `owed`, `unchecked` and `gaps`; each check that was skipped, with why; the promises without a
     test (`promises_left`); the other `noted` lines. In plain words ("the check of steps 01 to 02", not `group-01`).
   - `## How to open it`: the full path of `index.html` when the code folder has one at its top; else each `Start`: the folder, the command and the address or file. What to install first (`Facts.install`).
   - `## What was built`: each step's title, and the code folder.
   - `## What was promised`: each promise with its tests' names, or "for you to judge", or "no test".
   - `## Calls I made`: from the reports, by step. `## Not tested`: that section of each report, unless it says none.
3. **Then it waits for the user:** `report_part` gives `Wait("to_try")`, a new stage for the user: `"{title}" is built: try it. How to open it: {path}`, the path of `REPORT.md`. Before the upkeep has written it: `Wait("building")`.
4. **`tried`:** an action through the journal, so it can be taken back: `State: DONE`, and what the user said as their message in the conversation. DONE already, or no report yet: `WorkError` with a sentence. Then the work gets no more runs (B036).

**Silent questions.** *A v1 plan without promises, facts or acceptance tests?* The section says so in one line. *A report that is there already?* It stays as it is. *A strict app?* The report stays in its own folder, and the notification says no more than for any strict app (`private`). *Steps added later?* n/a until step 50.

**Tests of step 126** beside the acceptance tests: a work with everything unchecked, one with nothing; a v1 plan; Take it back after `tried`; the notification of a strict app.

---
## Calls made in this brief

1. **A cut-short step keeps its work, a failed one doesn't** (RECIPE 4.4). A power cut counts as cut short, as in v1.
2. **PROGRESS.md is put together by the program** instead of undoing single ticks: a run can then spoil nothing in it, and there is no list of what to look for.
3. **The clean retry of E47 comes with step 45,** since `putback` has it already; step 46 keeps the second opinion and the pin.
4. **A missing report fails nothing** when the run ticked the box and the gates are green (RECIPE 19.2): it is named in the report.
5. **Tic-tac-toe gets no check of the built code by the other family** when its plan has one group, since the final check isn't there. The report says so first.

## Questions for the user

none
