# Step 109 report: Guesses and open points

## Built
- `flows\wishes.py` (new, 608 lines against the brief's "about 330"): the dataclasses and `load`, `parse_guess`,
  `parse_lineup`, `next_run`, `asked`, the phases `guess` and `lineup` (registered at import), `answer`, `just_write`,
  `points_text`, `known`, and the flow "wishes" with its stage `idea_points`.
- `prompts\guess.md` and `lineup.md` (new). `propose.md` has `{{points}}`; `proposal_template.md`'s "Before you decide"
  now names what v2 decided.
- `flows\proposal.py`: `waits_for_answers` is filled in, and the prompt gets the points.
- `store\ideas.py`: `edit_idea` removes `ideas\wishes\<key>.json` and `<key>\` when the line changes or goes.
- The lists a new kind joins: `decide.TASK_KINDS`, `runs.COST_KEYS` and `tries_key`, `[wishes]`, `[costs]`, `[models]`
  and `[effort]` with `config._limits` and the clamp kind `count_to_9`, `phases.PLACEHOLDERS`, `queue.BANDS` and
  `_sort_key`, `registry.URGENCY`.
- Tests: `v2\tests\test_wishes.py` (new). Existing tests changed because the rule they test changed: `test_main.py` and
  `test_api.py` (15 kinds, was 14), `test_config.py` (GOOD and BAD for `count_to_9`), `test_phases.py`
  (`points=""`), `test_proposal.py` (`guesses = 0` in its setup). The brief names all but `test_api.py`.
- After the step (the conductor's rulings): `flows\wishes.py` as under Calls; `store\runs.py` has `holds_up`, which
  `flows\needs.py` and `engine\status.py` ask; new tests in `test_wishes.py`, `test_needs.py` and `test_status.py`.

## Calls I made
- An idea holds one of the `max_open_proposals` places from its line-up (with points) until it is written, so also
  once its questions are answered. Counting only unanswered ones would let v2 ask about more ideas than it writes up.
- The pretend user's run is not made: `next_run` says "pretend" as the brief has it, and `_waits_for` reads that as
  "the user's turn". Step 110 changes that one place.
- `points_text` also lists the `later` points, as the user's to decide and not to be decided by the proposal.
- A run cut short (`killed`, `error`) adds nothing even if it left text; one that finished its turn in a wrap-up counts.
- A settle for a line that left the inbox, or for an idea to be just written, writes nothing and is not a failed try.
- `answer` and `just_write` commit `ideas\` themselves, as each settle does.
- "You decide" stores the option v2 takes (pretend user's, else most guesses, else first), source `decided`.
- The points reach `propose` in a code block, with a sentence saying they are about the app only.
- A point with one option that not every guess gave (4 of 5) is open, and is asked with that one option.
- Settled by the conductor after the step: Just write it never decides an open point of `ALWAYS_ASKED`. It becomes
  `later` and the guide book asks it; the timeline says "Asked again before it is built: ..." for each. "You decide" on
  such a point stays, as the user's own press.
- Settled by the conductor after the step: `points_text` also lists points still `open`, as the user's to decide, so
  none is lost silently.
- Settled by the conductor after the step: used-up tries of an idea's runs stop the guessing only. After the line-up its
  questions still wait for answers; before it, it is written as in v1. Step 110 makes no `pretend` task once they are
  used up.
- Settled by the conductor after the step: used-up `wishes:` tries aren't listed as skipped, in Needs you or in
  STATUS.md. The run records and the log show the failure.
- Settled by the conductor after the step, without a change: an edit of an idea removes its answers (the web step whose
  action records an edit declares the wishes paths); Do it now on such an idea, a hold on `propose:*` and the guesses not
  seeing attachments go to later briefs or the group check.

## Doubts
- Not looked up (RECIPE 20.4): whether Claude Code loads `CLAUDE.md` or memory into a run in `state\wishes\`. The
  guesses would get the same extra text each, not each other's answers. The conductor noted it for the first real runs.

## Caught before green
- My own test of `points_text` looked for "v2 decided" and found it in the introducing sentence first: a test bug.
- mypy (`test_types.py`): `ctx.config` is a `dict`, and three helpers asked for `Config`. They take a `Mapping` now.
- 15 tests of `test_proposal.py` failed as the brief foresaw: new-app ideas now wait for guesses. Its setup sets 0.
- `test_api.py` counted 14 kinds. Only the whole suite found it; the brief's list of tests to change did not have it.
- The report gate failed on this report's stub (expected).
- After the step: none unexpected. The six new or changed tests of the rulings failed before the change, as meant.

## Not tested
- A real guess or line-up: whether the models keep to the bullet and JSON forms, and what they cost (0.5 and 1 are the
  brief's guesses). `claude.exe` with `--tools ""` was checked on the command line built, not run.
- A whole pass with the two phases (the flow and the phases are called directly).
- A settle and an edit of the same idea at the same moment (the lock order is by reading).

## Ideas this opened
- `_settle` and `parse_lineup` can take any run that answers in text: a no-tool run with a checked JSON answer is now a
  few lines, for suggestions (112) or checks of one's own.
- The guesses could be given the app principles (`ideas\app-principles.md`), so that a point they settle doesn't go
  against them: one line in `known` now, the same later.

## Left undone
none of step 109. The pretend user and playing (110), approving (36) and the drawings (53) are their steps'.

## Tools
Python 3.13 standard library, unittest, mypy (through `test_types.py`), git in temporary folders, the parallel test
runner.
