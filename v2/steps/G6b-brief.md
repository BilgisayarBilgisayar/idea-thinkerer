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
`flows\gates.py`, `flows\acceptance.py`, `flows\group_checks.py`, `flows\build.py`, `flows\registry.py` (`NOT_FLOWS`; `hooks`), `engine\phases.py` (`PLACEHOLDERS`), `prompts\execute_step.md`. Older tests that change: the lists of `PARTS` in `test_acceptance_of_apps.py`,
`test_briefs.py` and `test_group_checks.py`, and `test_the_folder`; in step 126 the same lists and `test_every_user_stage_has_its_sentence_and_link`. Read: `work_runs.py` and `putback.py` whole; `group_checks.py`: `_fix_setup`, `_fix_settle` (the nearest
thing to this step); `gates.py`: `run_all`, `ready`, `note`; `acceptance.py`: `activate`, `broken`, `gate`, `reopen`; `briefs.py`: `brief_part`, `family`, `copy_blocks`, `next_group`; `engine\trigger.py`: `_execute`; `engine\bases.py`: `step_base`; `store\work.py`:
`parse_progress`, `answer_question`; v1 `runner\idle_runner.py` 1336–1340 and 1755–1800.

```python
# flows\steps.py
def begun_part(ctx, cfg, work) -> Task | Wait | None                 # rule 1; in build.PARTS before group_checks.group_part
def step_part(ctx, cfg, work) -> Task | Wait | None                  # phase "step"; last in build.PARTS
def upkeep(ctx) -> None                                              # rule 5; after acceptance.upkeep
def progress_after(before: str, after: str, *, done: int = 0, day: str = "") -> str
def settings(ctx, work) -> tuple[bool, dict[str, Any], list[str]]    # Hooks.base_settings (R050)
# flows\putback.py
def begin(work, code, owner: str = "") -> Before                     # the owner is kept in open.json
def resume(work, code, owner: str) -> Before | None                  # what `begin` kept for this owner, while HEAD is still there
# flows\gates.py and flows\acceptance.py
def run_all(ctx, work, *, before, removed=0, bash=wsl.bash, step: int | None = None) -> Verdict
def gate(ctx, work, facts, run, step: int | None = None) -> Gate | None
def broken(work_dir, step: int | None = None) -> str
```

1. **Which step** (B035): the first unticked one, with its brief (`data["brief"]`), its own "(about N%)" as the cost, label `step 03`. BLOCKED: `Wait("blocked")`. Its tries used up: `Wait("failed_twice")` with the step's name and the first line of
   `problems["step-03"]`. The phase is `step`: job `step`, role `execute`, cost key `step`; the trigger already gives it a shared start on its first try.
   **A step that has begun goes first:** when `open.json` belongs to the first unticked step, `begun_part` gives the first answer of `brief_part`, `trial_part`, `brief_check_part`, `seal_part` and `step_part`; else None. Without it an owed check of an earlier
   group could start its fix, and that fix takes back what lies uncommitted in the code folder.
2. **The family** (E40): the setup asks `briefs.family`. When it isn't the family of `task.player`, `NotNow`: the next pass gives the step to the right one (`queue._keep_family`).
3. **What the setup does, in this order:** `putback.resume(work, code, "step-03")`; when there is nothing, `putback.recover`. `work_runs.setup(commands=True)`. No `.git`: `NotNow`. The lines of `form.git_excludes` that `.git\info\exclude` lacks are added (B012, B032).
   `gates.ready`. `putback.begin` unless resumed. Then `acceptance.activate`: after `begin`, so the tests count as the run's own files, go into its commit, and go away with a failed try. What it answers: "holds another file already" and "isn't a plain
   path" become `problems` of the brief, with `NotNow`, so the brief is mended; anything else is `NotNow` alone. `briefs.copy_blocks`. Last, the text of PROGRESS.md is kept in `.tries\progress.md` (rule 5). **The setup runs twice for one run** when there is a shared start: the second time changes nothing.
4. **What the run may write:** the code folder, `steps\03-report.md`, `PROGRESS.md`, `alt-*\`. Never `PLAN.md`, a brief or another step's report. The same at the wrap-up.
5. **PROGRESS.md belongs to the program** (E46). `progress_after` starts from the text before the run. From the run's text it takes two things: the section "Notes for the next run", and `State: BLOCKED` with a "Question for you" that isn't
   empty. A tick, `State: DONE`, a step line that was changed or is gone: all as before. With `done`, that step gets `[x]` and `done <day>` at the end of its line (S035: whatever the run ticked or didn't).
   The settle does this first of all, before the gates, which read PROGRESS.md too; then `.tries\progress.md` goes. So that file is there only while nobody has looked at a run: when a power cut ended it, `upkeep` does the same at the start of the next pass, for every work (`work_store.all_work`)
   that has the file, and no tick of a lost run counts.
6. **How it ends.** "Said done": the report isn't empty, or the run ticked its box.

   | The run | The code | What is noted | Settled |
   |---|---|---|---|
   | finished, BLOCKED with a question | stays, `open.*` too | the question and the notes | ok |
   | finished, said done, gates green | one commit `step 03: <title>`, `putback.end` | the tick, the notes, `gates.note`; `noted` (replaced each time): each noted gate as "name: why", and a line "name: <line>" for each line of its `out`, since only there it says what was found; `tested_steps` when it ran commands in Ubuntu (B054); no report: a row in `gaps` | ok |
   | finished, not said done or gates failed; or a stop that counts as a try (`runs.try_verdict`) | `putback.put_back(..., "step-03-<run id>")`, `end` | PROGRESS.md as before; report and gate output moved beside the saved patch; `problems["step-03"]`: each failed gate with its why and the last 20 lines, and that folder | not ok |
   | finished, a gate is "broken" | stays | `gates_broken`; `problems["step-03"]`: the checks couldn't run, the work is still there | not ok, `counts=False`; but when `gates.ready` could ask right before, it is a failed try like the line above |
   | cut short (quota, a power cut, the user, no connection) | stays, `open.*` too | the notes | not ok |

   Green clears `problems["step-03"]`. Gates and git run before `work_runs.settle`, outside the lock; what is noted, inside it.
7. **`step` in the gates:** `None` is as now, every test that is switched on. A number means those of ticked steps and of that step. It holds for `broken` as well. A step passes its own number, a group fix 0: else the tests of a step that failed, which went away with it, fail a
   fix they have nothing to do with.
8. **A test the builder calls wrong** (RECIPE 6.3): a BLOCKED question that starts with "For the planner:". The state stays ACTIVE, the code stays, and `acceptance.reopen(ctx, work, 3, <the question>)` is called before `work_runs.settle`, since it takes the lock
   itself; the brief part does the rest. `WorkError` (it was opened once already): it stays BLOCKED for the user.
9. **The prompt** (`execute_step.md`): the program ticks, not the run ("write the report; the program runs the tests and ticks the step"). New placeholders: `{{acceptance}}` (where this step's tests are in the code, not to be changed, rule 8's sentence), `{{problems}}`
   (what the last try failed on, and where its patch is), `{{blocks}}` (`plan.blocks_text`). The report's sections are RECIPE 19.2's, each with at least "none"; the line form of "Calls I made" stays, since `work_store.calls` reads it. As in v1: `step_read_fork.md` and
   "The rules for every idle run, above, still apply." for a copy (R051), `step_read.md` for a fresh start (R042); `report_checks` with or without commands (R051, R052); `audit_step.md` when the code has audits; the "stopped before it finished" lines when the last run was this
   step and was cut short (S028).
10. **`settings`:** whether a step would have commands now (the app's rules, and `[ubuntu] build_steps`), its network and its deny rules, as the setup gives them. `registry.hooks` takes it from the build flow, like `active`.

**Silent questions.** *A setup that says `NotNow` again and again?* The pass keeps the reason and shows it after a day (E48). *Power cut after the commit and before the tick?* The step runs once more on finished code, finds nothing to do and is ticked. *The run commits by itself?* `changed` compares with the commit before it, and `put_back` resets to it. *The run changed nothing and
says done?* The gates decide. *Two steps at once?* The pass lock. *Strict?* `work_runs.setup`, `reads.guard` and `gates.note` as for a group fix. *`[ubuntu] build_steps` off?* No commands and the unrun report; the gates still judge (B031). *Offline, keys, time:* n/a.

**Tests of step 45** beside the acceptance tests: each line of rule 6's table with real git and `gates.run_all` replaced; an Android and a Windows step's settings and a page's (B016–B019); a shared start (the setup runs twice); an owed check while a step is cut short (rule 1); the exclude lines and the blocks; the brief's `problems` after a clash; a second "For the planner:"; what lands in `.tries`; `problems` gone after a green step.

---
## Step 126: A first report (about 3%)

Pins: none (47's stay with 47). Modules: `v2\thinkerer\flows\report.py` (new, about 150 lines); `flows\build.py` (`PARTS`, `STAGES`, `_reports` in `upkeep`); `flows\registry.py` (`NOT_FLOWS`, `URGENCY`: `to_try` beside `try_app`). Read: `store\plans.py`: `Facts`, `Start`, `facts`, `promises`; `acceptance.py`: `listed`, `promises_left`, `upkeep`; `store\work.py`: `calls_of`,
`md_sections`, `set_state`, `report_path`; `checks.py`: `answer` (an action of the user's); RECIPE 4.7 and 21.5.

```python
# flows\report.py
def text(ctx, work, title: str) -> str                               # REPORT.md
def write(ctx, build: Build) -> None                                 # writes it, for build._reports(ctx)
def report_part(ctx, cfg, work) -> Wait | None                       # last in build.PARTS
def tried(ctx, app: str, work: str, said: str = "") -> str           # the user tried it: the work is done
```

1. **When:** every step is ticked, the state is ACTIVE, there is no `REPORT.md`, and no part before it has something to do (an owed check, a fix). Then `report_part` gives `Wait("building", {"report": "due"})`, and `build._reports`, in the upkeep, writes it for each work whose
   `_next` says that (one that raises stops no other). `write` also adds an `app` entry of kind `report` with `ref` to the conversation, and commits both in `projects`. No run, no tokens.
2. **Its sections, in this order:**
   - `## Not checked`, always first: each line of `noted` with "a key or secret" before all else (`gates.privacy` lists those first, since its list is cut off); "Nobody but its builder has looked at the whole app: the final check isn't built yet"; each built group that no `group-NN` in `checks` stands for (the last one never has any); each row of `owed`, `unchecked` and `gaps`; each check that was skipped, with why (`run` in its row of `checks`); the promises without a
     test (`promises_left`); the other `noted` lines. In plain words ("the check of steps 01 to 02", not `group-01`).
   - `## How to open it`: the full path of `index.html` when the code folder has one at its top; else each `Start`: the folder, the command and the address or file. What to install first (`Facts.install`).
   - `## What was built`: each step's title, and the code folder.
   - `## What was promised`: each promise with where its tests are in the code (`target`), or "for you to judge", or "no test".
   - `## Calls I made`: from the reports, by step. `## Not tested`: that section of each report, unless it says none.
3. **Then it waits for the user:** `report_part` gives `Wait("to_try")`, a new stage for the user: `"{title}" is built: try it. How to open it: {path}`, the path of `REPORT.md`. BLOCKED by hand: `Wait("blocked")`.
4. **`tried`:** an action through the journal, so it can be taken back: `State: DONE`, and what the user said as their message in the conversation. DONE already, or no report yet: `WorkError` with a sentence. Then the work gets no more runs (B036). No page has a button for it yet, as for the guide book's yes:
   until the build's page is there, the user says it in the chat and the conductor calls it.

**Silent questions.** *A v1 plan without promises, facts or acceptance tests?* The section says so in one line. *A report that is there already?* It stays as it is. *A strict app?* The report stays in its own folder, and the notification says no more than for any strict app (`private`). *Steps added later?* n/a until step 50.

**Tests of step 126** beside the acceptance tests: a work with everything unchecked, one with nothing; a v1 plan; Take it back after `tried`; the notification of a strict app.

---
## Calls made in this brief

1. **A cut-short step keeps its work, a failed one doesn't** (RECIPE 4.4). A power cut counts as cut short, as in v1.
2. **PROGRESS.md is put together by the program** instead of undoing single ticks: a run can then spoil nothing in it, and there is no list of what to look for.
3. **The clean retry of E47 comes with step 45,** since `putback` has it already; step 46 keeps the second opinion and the pin.
4. **A missing report fails nothing** when the run ticked the box and the gates are green (RECIPE 19.2): it is named in the report.
5. **The last group gets no check of its code by the other family,** and tic-tac-toe with one group none at all, since the final check isn't there. The report says so first.
6. **After the trial (2026-12-27):** both steps were written once as a throwaway version, in two rounds. All tests passed, and it found eight holes that no test noticed, then two more in what closed them. New since: `begun_part`, `.tries\progress.md` with `upkeep`, `broken` by step, `noted` with
   what was found, and a report only when nothing else is due.

## Questions for the user

none
