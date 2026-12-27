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
def begin(work, code, owner: str = "", beside=()) -> Before          # there already, and so is `owner(work)`: whose run lies in open.json (a fix: "fix-01")
def resume(work, code, owner: str) -> Before | None                  # what `begin` kept for this owner, while HEAD is still there
# flows\gates.py and flows\acceptance.py
def run_all(ctx, work, *, before, removed=0, bash=wsl.bash, step: int | None = None) -> Verdict
def gate(ctx, work, facts, run, step: int | None = None) -> Gate | None
def broken(work_dir, step: int | None = None) -> str
```

1. **Which step** (B035): the first unticked one, with its brief (`data["brief"]`), its own "(about N%)" as the cost, label `step 03`. BLOCKED: `Wait("blocked")`. Its tries used up: `Wait("failed_twice")` with the step's name and the first line of
   `problems["step-03"]`. The phase is `step`: job `step`, role `execute`, cost key `step`; the trigger already gives it a shared start on its first try.
   **A step that has begun goes first:** when `putback.owner(work)` is the first unticked step (`step-03`), `begun_part` gives the first answer of `brief_part`, `trial_part`, `brief_check_part`, `seal_part` and `step_part`; else None. Without it an owed check of an earlier
   group could start its fix, and that fix takes back what lies uncommitted in the code folder.
2. **The family** (E40): the setup asks `briefs.family`. When it isn't the family of `task.player`, `NotNow`: the next pass gives the step to the right one (`queue._keep_family`).
3. **What the setup does, in this order:** `putback.resume(work, code, "step-03")`; when there is nothing, `putback.recover`. `work_runs.setup(commands=True)`. No `.git`: `NotNow`. The lines of `form.git_excludes` that `.git\info\exclude` lacks are added (B012, B032).
   `gates.ready` (kept on `task.data` so the second setup of a shared start doesn't run it twice). `putback.begin` unless resumed. Then `acceptance.activate`: after `begin`, so the tests count as the run's own files, go into its commit, and go away with a failed try. What it answers: "holds another file already" and "isn't a plain
   path" call `acceptance.reopen(ctx, work, 3, <why>)` (unsealing the step's tests and noting `problems` of the brief, so `acceptance.keep` lets the planner change `target`, capped at one round) and raise `NotNow` (`WorkError`: `NotNow` alone); anything else is `NotNow` alone. `briefs.copy_blocks`. Last, the text of PROGRESS.md is kept in `.tries\progress.md` (rule 5). **The setup runs twice for one run** when there is a shared start: the second time changes nothing.
4. **What the run may write:** the code folder, `steps\03-report.md`, `PROGRESS.md`, `alt-*\`. Never `PLAN.md`, a brief or another step's report. At the wrap-up (`wrap_up_writable`), only `PROGRESS.md` and `steps\03-report.md`. Add `.tries\*` to `phases.protected` (no run writes it), and put in the step run's `protected` (so both the write gate and Ubuntu's `denyWrite` refuse them): each activated acceptance test copy in `code` (the file itself, not its parent folder), `PLAN.md`, and every existing file in `steps\` other than `steps\03-report.md`.
5. **PROGRESS.md belongs to the program** (E46). `progress_after` starts from the text before the run, normalizing `\r\n` (keeping `before`'s line ends and BOM). From the run's text it takes two things: all non-empty `## Notes for the next run` sections combined into one (keeping `before`'s notes when the run has none, and appending the run's notes to `before`'s when the run dropped `## Steps`, as after an emptied file with a lost-run note), and `State: BLOCKED` with all non-empty `## Question for you` sections combined (ignoring empty ones so a second section isn't hidden by an empty first). A tick, `State: DONE`, a step line that was changed or is gone: all as before. With `done`, that step gets `[x]` and `done <day>` at the end of its line (S035: whatever the run ticked or didn't).
   The settle does this first of all (under the journal and work locks), before the gates, which read PROGRESS.md too; then `.tries\progress.md` goes. So that file is there only while nobody has looked at a run: when a power cut ended it, `upkeep` does the same (under the journal and work locks) at the start of the next pass, for every work (`work_store.all_work`)
   that has the file, and no tick of a lost run counts.
6. **How it ends.** First of all, before the gates and in every row: when the run committed by itself, `HEAD` goes back to `before.head` with `git reset --mixed`, so that the gates compare with the step before and `resume` finds its place.
   "Said done": the report isn't empty, or the run ticked its box.

   | The run | The code | What is noted | Settled |
   |---|---|---|---|
   | finished, BLOCKED with a question | stays, `open.*` too | the question and the notes | ok |
   | finished, said done, gates green | one commit `step 03: <title>`; restore any `done.theirs` outside `form.git_excludes` from `before.saved`; `putback.end` | the tick, the notes, `gates.note`; `noted` (replaced each time): each noted gate as "name: why", and a line "name: <line>" for each line of its `out`, since only there it says what was found; `tested_steps` when it ran commands in Ubuntu (B054); no report: a row in `gaps` | ok |
   | finished, not said done or gates failed; or a stop that counts as a try (`runs.try_verdict`) | `putback.put_back(..., "step-03-<run id>")`, `end` (`putback.changed` excludes `before.unknown` from `done.tracked` so a staged pre-existing file over `MOST_SAVED` isn't deleted) | PROGRESS.md as before; report and gate output moved beside the saved patch; `problems["step-03"]`: each failed gate with its why and the last 20 lines, and that folder | not ok |
   | finished, a gate is "broken" | stays, `open.*` too | `gates_broken`; `problems["step-03"]`: the checks couldn't run, the work is still there | not ok, `counts=False`; but when `gates.ready` could ask right before, it is a failed try like the line above |
   | cut short (quota, a power cut, the user, no connection) | stays, `open.*` too | the notes | not ok |

   Green clears `problems["step-03"]`. Gates and git run before `work_runs.settle`, outside the lock; what is noted, inside it.
7. **`step` in the gates:** `None` is as now, every test that is switched on. A number means those of ticked steps and of that step. It holds for `broken` as well. A step passes its own number, a group fix 0: else the tests of a step that failed, which went away with it, fail a
   fix they have nothing to do with.
8. **A test the builder calls wrong** (RECIPE 6.3): a BLOCKED question that starts with "For the planner:" (ignoring case and leading whitespace/emphasis). The state stays ACTIVE (with that `## Question for you` section dropped from `PROGRESS.md`), the code and `open.*` stay, `acceptance.reopen(ctx, work, 3, <the question>)` is called before `work_runs.settle`, since it takes the lock
   itself, and it settles `ok=True` (so reopening on try 2 doesn't exhaust `max_attempts`, while `rounds` caps it at one round); `briefs.brief_part` also plans the brief while any test of the group has `reopened` set (so a planner run that ends `BLOCKED` and is answered can't clear `problems` and leave `seal_part` waiting for nobody). `WorkError` (it was opened once already): it stays BLOCKED for the user.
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

---
## Checked by Gemini Neon (2026-12-27)

Checked step 45 rules 1 and 3 to 8 (played through on made-up temp folders with the real `putback.py`, `acceptance.py`, `briefs.py`, `checks.py`, `phases.protected`, `hooks\gate.py` and `claude.sandbox_deny_write`).

| Severity | Count |
|---|---|
| must | 6 |
| should | 2 |
| nit | 4 |

### Findings and changes

- **M1 (must, Rule 3 — `activate` clash on a sealed test loops forever):** In a multi-step group (`01-02-brief.md`), all steps' tests are sealed before step 01 starts; if step 01 (or a person) creates a file at step 02's target (`tests/acceptance/test_2.py`), `acceptance.activate` answers "`tests/acceptance/test_2.py` holds another file already". Writing that into `problems["brief-01"]` without unsealing step 02's test caused `acceptance.keep` to revert every change the planner made to `MANIFEST.json` (`_sealed(earlier)` is True) and `acceptance.problems` to return `[]`, so `brief` settled `ok=True` (clearing its tries) and looped forever. **Changed:** Rule 3 now calls `acceptance.reopen(ctx, work, 3, <why>)` on those two answers (with `WorkError` falling back to `NotNow` alone); added `Setup.test_a_clashing_target_unseals_the_test` in `test_step45.py`.
- **M2 (must, safety, Rules 3 & 6 + `putback.py` — pre-existing files lost on green or deleted on `put_back`):** (a) If a person's untracked file (`my-notes.txt`) or ignored file (`.env`) lay in `code` before the run and the run overwrote or deleted it before passing, `putback.changed` listed it in `done.theirs`, `putback.commit` ignored `done.theirs`, and `putback.end` deleted `open.bin`, permanently losing the file (RECIPE 21.4). (b) A pre-existing file over `MOST_SAVED` (20 MB) is in `before.unknown` but not `before.saved`; if a run staged it (`git add`) and failed, `putback.changed` put it in `done.tracked` and `put_back` deleted it. **Changed:** Rule 6 restores `done.theirs` outside `form.git_excludes` (so Android/Windows build outputs stay, RECIPE 21.5) from `before.saved` before `putback.end`, and `putback.changed` excludes `before.unknown` from `done.tracked`; added `Ends.test_preexisting_files_stay_after_a_green_step` in `test_step45.py`.
- **M3 (must, safety, Rule 4 + `phases.py` — activated acceptance tests and `.tries\*`/`PLAN.md`/briefs/other reports writable):** (a) `writable` has `code/*` and `phases.protected` only lists `steps/acceptance/*`, not the activated copies in `code` (`tests/acceptance/test_1.py`), so an ordinary edit or formatter run spoils them and wastes the step and a try (RECIPE 6.3). (b) In Ubuntu's sandbox, `cwd` is the work folder and only `sandbox_deny_write(spec.protected)` is read-only to Bash; `.tries\*` (`open.json`, `open.bin`, `progress.md`, saved patches — RECIPE 4.4), `PLAN.md`, and other files in `steps\` were missing from `protected`, so a Bash command could spoil them. **Changed:** Rule 4 adds `.tries\*` to `phases.protected` and puts the activated test copies (file paths only, so `pytest` can write `__pycache__`), `PLAN.md`, and other existing files in `steps\` in the step run's `protected`; extended `Setup.test_what_the_run_gets` in `test_step45.py`.
- **M4 (must, Rule 5 — `PROGRESS.md` mistakes lose notes, questions or corrupt lines):** (a) Two `## Notes for the next run` sections or an empty `## Question for you` above a real one caused first-match readers (`section_bounds`, `parse_progress`) to drop new notes or the user's question. (b) Emptying `PROGRESS.md` (or emptying it before a power cut, after which `recover_lost_runs` creates a new `## Notes for the next run` with no `## Steps`) wiped out earlier notes including answered user questions. (c) `\r\n` line ends risked stray `\r` before `done <day>`. Also noted that pre-gate `progress_after` and `upkeep` take the journal and work locks (`journal_gate.py`). **Changed:** Rule 5 specifies `\r\n`/BOM handling, combining duplicate Notes/Question sections, keeping/appending `before`'s notes when emptied, and locking; added `Progress.test_ordinary_mistakes_in_progress` in `test_step45.py`.
- **M5 (must, Rule 8 — deadlock after `brief` blocks on a reopened test, try exhaustion on try 2, stale question):** (a) After `acceptance.reopen`, if `brief` ends `State: BLOCKED` with a user question and `found == []`, `briefs._settle` clears `problems["brief-01"]` without calling `acceptance.fixed`; once the user answers, `brief_part`, `trial_part` and `brief_check_part` all return `None` while `seal_part` returns `Wait("building")` forever (`acceptance.seal` says `"the brief waits for a fix"`). (b) Rule 8 did not specify `Settled(ok/counts)`; counting it as a failed try when try 2 reopens immediately exhausts `max_attempts` (`failed_twice`) before the step runs on the fixed test. (c) Leaving `## Question for you\nFor the planner: ...` in `PROGRESS.md` leaves a stale question on disk. **Changed:** Rule 8 settles `ok=True`, drops that `## Question for you` section when keeping `ACTIVE`, and has `briefs.brief_part` plan the brief whenever any test of the group has `reopened` set; updated `Ends.test_a_test_the_builder_calls_wrong` in `test_step45.py`.
- **M6 (must, Rules 1, 3, 6 — broken-gate row omits `open.* too`, and a run self-committing breaks `resume` and one-commit):** (a) Rule 6 Row 4 (`broken`) said `stays` without `open.* too`; calling `putback.end` there (as `group_checks._fix_settle` does) puts the step's uncommitted files into `before.unknown` on the next pass so `putback.commit` omits them. (b) A Gemini (`agy`) run in Ubuntu can run `git commit` by mistake (`agy.SKIP_DIRS` skips `.git` and terminal sandbox does not `denyWrite` `.git`): on a quota cut-short, `putback.resume` saw `HEAD != before.head` and `recover` dropped `before.head` so a later failure could never roll back the WIP commit; on green, `putback.commit` diffed against `HEAD` and left the WIP commit(s) instead of one `step 03: <title>` commit. **Changed:** Rule 6 Row 4 explicitly keeps `open.* too`, and Rows 2 & 5 run `git reset --mixed before.head` if `HEAD` moved before committing or keeping working-tree changes; updated `Ends.test_a_gate_that_cant_judge` and added `Ends.test_a_run_that_commits_by_itself` in `test_step45.py`.
- **S1 (should, Rule 4 — `wrap_up_writable` kept `code/*`):** On a Claude wrap-up, `gate.py` only shows `WRAP_UP_MESSAGE` when a tool call is denied; leaving `code/*` writable at wrap-up lets a run keep editing code without seeing the wrap-up message. **Changed:** Rule 4 narrows `wrap_up_writable` to `PROGRESS.md` and `steps\03-report.md`; checked in `Setup.test_what_the_run_gets`.
- **S2 (should, Rule 3 — `gates.ready` ran twice on a shared start):** After a broken gate, a shared start runs `setup` twice; caching `gates.ready` on `task.data` avoids running the full test suite twice before the step begins. **Changed:** Rule 3 notes keeping `gates.ready` on `task.data`.
- **N1 (nit, Rule 3 / `acceptance.activate`):** After a failed try where `put_back` removed an activated test, `MANIFEST.json` still carries `activated` for that target, so a file placed manually at that exact acceptance-test target path between retries would be overwritten on the next `activate`.
- **N2 (nit, Rules 1 & 5 — power cut during gates or while offline):** A power cut during the gates (after `claude.run` cleared `current_run.json`, before `trigger._execute` appends `runs.json`) drops that run's record from `runs.json` (no work or progress is lost); a power cut followed by an offline pass leaves any premature tick in `PROGRESS.md` until the next online pass runs `upkeep`.
- **N3 (nit, Rule 6 — pre-existing uncommitted edit to a tracked file in `code`):** If someone manually edited a tracked file inside `work\<id>\app\` and a green run also edited it, `putback.commit` commits the run's version and `end` drops `open.bin` (users don't normally edit tracked files inside `work\<id>\app\`, RECIPE 4.8).
- **N4 (nit, Rule 8 — `"For the planner:"` formatting):** Matching case-insensitively after stripping leading whitespace/emphasis avoids missing a planner note over markdown bolding (included alongside M5 in Rule 8).

### Tried and found right

- Power cuts after `begin`, after `activate`, in the middle of a run (with premature ticks/DONE), during tests, between `putback.commit` and `putback.end`, and between `putback.end` and the tick: no work is lost, `begun_part` keeps an owed group fix from reverting uncommitted step code, and `resume`/`recover` handle `HEAD` having moved at `putback.commit` without reverting the commit.
- Three quota cut-shorts in a row followed by failed tests (with a pre-existing `notes.txt` in `code`): `Before` stayed anchored at `H0` across all three cut-shorts; on failure, `putback.put_back` saved all four runs' files into `.tries\step-01-r4\new\` and restored `code` cleanly to `H0` with `notes.txt` intact.
- Red (`put_back`) path with pre-existing `.env`, `my-notes.txt`, and uncommitted tracked `README.md`: all three were restored to their exact pre-run bytes while run-created `store.py` was removed.
- Ordinary writable paths (`code/src/a.py`, `code/.gitignore`, `code/.claude_audits/src/AUDIT.md`, `steps/01-report.md`, `PROGRESS.md`, `alt-1/WHY.md`) all pass `hooks\gate.py`, and blocked file-tool paths (`PLAN.md`, `steps/01-02-brief.md`, `steps/02-report.md`, `steps/acceptance/t1.py`, `.tries/open.json`) are denied.
- Second `"For the planner:"` on the same step hits `rounds` -> `WorkError` -> stays `BLOCKED` for the user (cannot loop). Step 02 of a `01-02-brief.md` group reopening `acceptance-02` does not hang `seal` on `brief-01` because `checks.due` skips `brief-01` once step 01 is done.

### Not verified

- Step 45 is not implemented yet (`flows\steps.py` does not exist), so `test_step45.py` skips at import and its assertions were verified by reading and against the existing modules (`putback.py`, `acceptance.py`, `briefs.py`, `checks.py`, `phases.py`, `hooks\gate.py`) rather than against a live `steps.py`.
- Rules 2, 7, 9, 10 of step 45 and all of step 126 (outside this check's scope).
- Live Ubuntu/WSL2 `bwrap` execution and real `claude`/`agy` subprocess runs.

## Questions for the user

none

## Reviewed by Claude (2026-12-27)
- All of it is kept: the six musts and two shoulds each name something that happens in ordinary use. The changed tests were read, not run on a throwaway version again (it is gone, and the week's quota is nearly used up): the builder runs them first, and one that is wrong is a brief fix (RECIPE 6.3).
- Taking back the run's own commit moved from two rows of rule 6 to its start: the gates need it too (the note on S3 in `G6-fix-check-A.md`), and so does a step that is BLOCKED.
- Known and left: an ignored file that an earlier step made (a small database, say) and a later step changes goes back to how it was after the commit, as if it were the user's. Which of the two it is can't be told, and losing the user's is worse. The builder names it under `## Doubts` if it meets it.
- N1 to N3 stay as they are (nits).
