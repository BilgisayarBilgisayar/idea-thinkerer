# Step 115 report

## Built
- `flows\checks.py` (411 lines): `WEIGHT`, `checked`, `due`, `tag`, `finished`, `asked`, `take_questions`, `open_questions`, `answer`, the parts `plan_check_part`, `questions_part`, `brief_check_part`, and the phases `plan_check` and `brief_check` (a check that isn't finished is put back).
- `engine\queue.py`: a spent week leaves a check "owe" (recorded as `by: "owed"` and in `owed`), Claude's too at its ceiling (`hold_player_tasks(..., reading)`); a later skip takes the owed row away.
- `store\runs.holds_up`: a check's or trial's used-up tries don't wait in Needs you.
- `build.PARTS` has the plan check and the questions; the `asks` sentence is the brief's. `execute_check.md` rewritten for v2; `weight` in `PLACEHOLDERS`.
- `checks` in `NOT_FLOWS` and `test_the_folder`; `checks.checked` and `checks.take_questions` in the gate's `UNDER_THE_LOCK`.
- Two tests of `test_queue.py` say "owed" now (the brief's changed rule): `test_a_spent_gemini_week_owes_the_check` (renamed from `..._skips_the_check`) and `test_a_spent_week_never_moves_a_check_to_the_writers_family`.
- Tests: `test_checks.py` (25).
- Size: 411 lines against the brief's 330: the two runs (setup, prompt, settle, put back) with their words.

## Calls I made
- A spent week is still what it was for Gemini: the pace line counts too, not only the ceiling, so its check is owed and not held. Claude's counts at the ceiling only (the brief).
- A check cut short by quota on its last try is not named `unchecked`: it counts as no try and runs again.
- A question line without "I'd say" is still asked ("no advice was given"): better than losing one about money. More than 7, and a line that can't be read, are gaps.
- A question with the same kind and words as an earlier one of this work isn't asked again (an old section read a second time).
- "A new problem" is one whose line wasn't there before the check, for every plan.
- `due` doesn't look at v1's council state ("nothing reads it"), so a v1 plan the council revised and nobody checked gets one check.
- The plan check's prompt has the plan's form in a short paragraph of its own, not the whole `plan_format.md`.

## Doubts
- A check lost to a power cut isn't put back (a lost run has no settle). Its files stay as far as it got, the next check reads them and is told what a program finds wrong; the plan run's own version is in `projects`' history.
- A check that is finished but leaves an older "Questions for the user" section and adds none makes no gap.
- "Gemini's week is used up" is also said when it is only above its pace line.

## Caught before green
- The journal gate: before its two lines were in `UNDER_THE_LOCK`.
- Own tests: two wrong assertions of mine (a problem's words; the plan's check comes before the questions). No fault in the program.

## Not tested
- A real plan or brief check by Claude or Gemini: whether it writes both sections as asked, and how good its questions are.
- A check in Claude in Antigravity never happens (checkers are Claude or Gemini).

## Ideas this opened
- none

## Left undone
- `brief_check_part` isn't in `PARTS` yet (step 44), and takes `brief-NN` only: a reopened `acceptance-NN` is due but its check, with the tests in what it may write, is step 117's.

## Tools
- Files were read whole or by line ranges, `queue.py`, `work.py` and `phases.py` whole. `python -m unittest`, `run_all.py 12` (mypy inside it). No packages installed; nothing started Ubuntu, a sandbox, Claude or agy.
