# Step 31 report: Stages and Needs you

## Built
- `v2\thinkerer\flows\registry.py` (new): `WAITS`, `URGENCY`, `PAGES`, `NOT_FLOWS` (`registry`, `rules`), `Thing`,
  `StageKind`, `Stage`, the `Flow` protocol, `make`, `link_problem`, `module_names`, `flows`, `check`, `hooks`.
- `v2\thinkerer\flows\needs.py` (new): `Need`, `CopyData`, the flow `Problems` (`FLOW`) with the seven rows of the
  brief's table, `waiting`, `status_lines`.
- `v2\thinkerer\__main__.py`: `run_pass` calls `trigger.main(ctx, args, registry.hooks())`.
- Tests: `v2\tests\test_registry.py` (9) and `v2\tests\test_needs.py` (10). One existing unit test changed:
  `test_main.PassCommandTests.test_the_pass_gets_the_data_root_and_its_exit_code`, because `trigger.main` now gets
  the hooks as a third argument (the brief's rule); it also checks that the flow `needs` is among the sources.

## Calls I made
- A flow with one bad stage, or that raises partway, shows only its `alert` need: its other needs are dropped for
  that look, since the sentence says the part couldn't be read. The other flows still show.
- The broken-flow need has `flow="needs"` (as its key says) and stays in STATUS.md's section, because
  `status.problems` doesn't list it. Only the flow `needs`' own problems are left out there.
- In a STATUS.md bullet, line breaks and runs of spaces in a question become one space.
- `link_problem` also refuses `.` and `..` (also percent-encoded) as a name, and any space or unprintable character.
- `make` also raises for a user-waiting stage whose name has no place in `URGENCY`.
- The thing's own `app`, `title`, `work` and `idea` win over a value of the same name given to `make`.
- `Problems.things` returns a private subclass of `Thing` that carries what was found, so `stage` doesn't look again.
- Titles of the problem needs (the brief gives none): "Alert", "Ubuntu isn't ready", "The activity hook",
  "Claude Code", "The last run", the app's name, the failed task's name. The broken-flow need's title is its sentence.

## Doubts
- `status.problems` doesn't list data found in a strict copy, and `status_lines` leaves the flow `needs` out, so
  STATUS.md won't show N008 once step 45 gives `copy_data` something (v1's STATUS.md did). Step 45's brief should
  settle which of the two adds it.
- `registry.hooks()` is called before `trigger.main`, so a flow module that fails to import ends the pass with a
  bare traceback and no crash notice in STATUS.md (Z16). The brief asks for the import error to be raised.

## Caught before green
- Unit test (`test_main`): the call to `trigger.main` got a third argument, and the step 28 test still unpacked two.
  The test was updated (see Built).

## Not tested
- A real pass with the real `Problems` flow (the real `claude.exe` search, session files and Ubuntu's saved check);
  the tests give fakes for them.
- How the STATUS.md section and the Markdown sentences look to the user.

## Left undone
none

## Tools
Python 3.13 standard library, unittest, mypy (through `test_types.py`), the parallel test runner.
