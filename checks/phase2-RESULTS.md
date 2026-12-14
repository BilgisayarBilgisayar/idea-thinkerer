# Phase 2 results: executing approved work

Date: 2026-12-02. Test item: a throwaway proposal ("TEST: temperature helpers", `Origin: test`) on a
throwaway repo (`phase2\testrepo`, now `checks\phase2-testrepo`, kept on this PC only). All runs used `--force --model sonnet --effort medium` to save
quota. Altogether they took the 5-hour window from 18% to 22%. The finished lab item is kept as
evidence in `phase2\evidence-lab-item\` (now `checks\phase2-evidence-lab-item\`, on this PC only).

## Definition of done

| Check | Result |
|---|---|
| A small approved item completes at least two steps | **Yes:** a plan run, 3 steps and a final report. `State: DONE`. |
| Its patches apply cleanly to a fresh copy | **Yes.** `01`, `02` and `03.patch` in order on one fresh `git archive` copy, and `all.patch` on another; the two results are identical. |
| ... and to the real repo | **Yes:** `git apply --check` is clean and `git apply` works in the test repo, whose working tree uses CRLF (`core.autocrlf=true`, like Building_Acc). The files come out consistently CRLF, with no mixed line endings. |
| A forced wrap-up leaves a resumable `PROGRESS.md` | **Yes** (the report run, wrap-up at 3 s). The gate refused 7 tool calls. Claude wrote exactly where it stopped, left `REPORT.md` unwritten, and the runner added a "was stopped" note. |
| A forced kill leaves a resumable `PROGRESS.md` | **Yes** (the report run, kill at 6 s). `PROGRESS.md` still parses, and the runner noted the kill. The next normal run wrote the report and set `State: DONE`. |
| Runs cut short by quota don't count as failures | **Yes:** `attempts.json` stayed empty. |

The generated code was correct when checked by hand: 5 conversions and 3 error cases. The generated
test file is valid Python but wasn't run, because `pytest` isn't installed on this machine. The
report listed running it under "needs you", as it should.

## Bugs found and fixed

1. **Step ticks weren't recognised.** Claude wrote `- [x] (2026-12-02) 01 ...`, with the date before
   the number, because the prompt said "add today's date after it". The parser now accepts a date
   before the number, and the prompt now asks for `... done <date>` at the end of the line. A test
   covers it.
2. **Wrong commit label.** A run that finished its step and was then wrapped up was committed as
   "(interrupted)". Commits are now labelled from the actual outcome, as "(unfinished)" only when
   the work isn't done.

## Not covered by this test

- **The mid-step case.** Sonnet finished each tiny step within 8 seconds, so wrap-up and kill were
  tested in the middle of the report run instead. The mechanism is the same: the gate, the notes,
  the runner's note and the resume prompt.
- **BLOCKED and alternatives (`alt-1\`).** Nothing went wrong, so these weren't exercised. The
  parsing and the "blocked keeps the slot" rule are unit-tested.
- **A real project with deny rules.** The test repo had `extra_deny` only. Copying Building_Acc's
  rules is unit-tested; the rules themselves were proven in Phase 0.
