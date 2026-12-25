# Step 33 report: Do it now, Resume, per-app activity, the model that answered

## Built
- `engine\api.py`: `resume_now`, `resume_wait`, `Activity`, `activity`, `ACTIVITY_FOR` (E12, E13).
- `flows\reply.py`: `NotNow` and `do_now` (E10); a reply that says `Do it now: yes` to a message that queued a task
  calls it after the guard and the lane are let go; a reply's record has `model_id` and `program`.
- E67: the two fields on `phases.RunResult` and `runs.RunRecord`; `runs.label`, `model_name`, `latest_model_id`;
  `claude.py` reads them from the stream; `agy.py` has `version` and reads the init event's model; `wsl.py` asks for
  `agy_version` in the readiness check; `trigger.py`, `bases.py` and the reply pass them into the records;
  `calibrate.py` groups by the model that answered; `bases.py` neither copies nor keeps a shared start of another
  version.
- `agy._rule_paths`: a home that isn't text raises the usual ValueError (G3-check's note).
- Tests: `v2\tests\test_step33_own.py`. One existing unit test changed: `test_phases.py`
  (`test_run_records_have_v1s_fields_and_two_more`) lists `RunResult`'s two new fields, which the brief adds.

## Calls I made
- **A reply starts only the tasks its own messages queued.** `do_now` has a keyword the brief doesn't list, `only`.
  The brief's fallback (the first task of the owner's name, when the queued one isn't in the queue) is kept for the
  button and left out for a reply, because the user's answer of 2026-12-25 says "it can only be that task". Without it
  a reply could force older work nobody asked for now. A reply in that case says "Nothing is queued for this."
  The acceptance tests pass with either; the planner should confirm.
- A start that fails says "It couldn't be started; it comes in the next idle session." (the brief gives no sentence).
  A target `api.start_task` refuses (an inbox line over 400 characters) is treated the same way.
- Once a start has worked, a note that can't be written is only logged, so the page never says it didn't start.
- `model_id` is None when no answer event came, or only an error's and the run failed. `program` is kept whenever
  Claude Code's start named a version, since it is true of a run that got no answer.
- A shared start made before ids were kept is not dropped by the next result; `base_usable` makes it again once a
  newer record knows the model.
- A ping that another model answered keeps `ok` in its record and says "another model answered; the shared start will
  be rebuilt".
- `ubuntu.json` gets `agy_version` only when there is one. The check gives agy 20 seconds and no input, since the
  script itself arrives on stdin.

## Doubts
- safety: `Do it now` starts a forced pass, which skips the weekly pace line (not the wrap-up point or the ceiling),
  as v1's button does. The user's answer named only the wrap-up point and the ceiling.
- safety: the button's `do_now` can start a task the newest message didn't queue (the brief's fallback). That is a
  click, but step 70 should show what it will start.
- For an idea `activity` filters by `target`, as the brief says. A proposal or revision run's target is the inbox
  line or the proposal's file, not the idea's key, so those runs may not show on the idea's page. The same holds for
  `do_now`'s fallback on an idea. Step 70 should check this.
- "Doing it now, as you asked." is written when the pass is started. That pass can still skip it (no 5-hour window,
  or at the wrap-up point), and nothing says so in the conversation.
- `v2\steps\PROCESS.md` shows as modified in the worktree. I didn't touch it.

## Caught before green
- Unit test (`test_phases`): I added the fields to `RunResult` without looking for a test that lists them.
- Gate (`test_reports`): the report was still the stub at the first full run (expected).
- Unit test (`test_step33_own`): my own new test named a class of `test_agy` that doesn't exist.
- My reading of the code, no test: a failed note after a successful start would have said it wasn't started.

## Not tested
- A real Claude, agy and Ubuntu run: that their streams name the model as the fakes do, and the check script's
  `agy_version` line.
- A real detached pass started by `do_now` or `resume_now`.

## Left undone
- The web actions for Do it now, the two choices of Resume and Right now / Last done are step 70's.

## Tools
Python 3.13 standard library, unittest, mypy (through `test_types.py`), the parallel test runner.
