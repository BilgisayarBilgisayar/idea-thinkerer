# Step 40 report: A rule from the conversation, and the privacy switches

## Built
- `flows\privacy.py` (404 lines; the brief guessed 220): `asked`, `set_switch`, `NeedsYes`, `Busy`, `Stale`, and for the
  card `strict_files` and `make_strict`. What takes the room: reading every place that holds a setting, naming the files
  for the journal, and taking the history and conversation entry back when the last write fails.
- `flows\rule_card.py` (359; guessed 260): v1's `Line`, `Suggestion`, `parse_line`, `parse_suggestion`, `check`, and
  `of_reply`, `apply`.
- The stop: `watch.tick(stop_reason=)`, the `stop` file read by `claude.run` and `agy.run`, `still` asked after the run is
  on record and before its prompt (`trigger.last_look`, used by the pass, the keep-warm runs and replies),
  `store\runs.live_on` and `stop_live`.
- `store\journal.py`: `Action.loosens_back`; taking a privacy action back stops the app's runs.
- `engine\queue.py`: `checks_allowed`. `engine\bases.py`: a dropped shared start isn't written back by the run that
  copied it. `store\apps.py`: `set_project_values` (several keys, one write). `prompts\reply.md`, `rule_change.md`.
- Tests: `tests\test_rule_card.py` and `tests\test_privacy_switches.py` (new), additions to the watch, claude, agy,
  journal, queue, bases, reply and trigger-run tests.
- Existing tests changed: two strict-check tests in `test_queue.py` (they set `gemini_checks`, as the brief says), and the
  list of modules that are no flows in `test_registry.py` (two more).

## Calls I made
- `gemini_checks = "never"` refuses turning `allow_gemini` on too, not only `gemini_checks`: the brief's words for it are
  that the other family is kept out.
- `NeedsYes`, `Busy` and `Stale` are kinds of `rules.RuleError`, so a page can show any refusal with one catch.
- Strict on goes on past a work that can't be read or is a link (it is left as it is); Strict off refuses then.
- Strict on for an app without an entry whose `rules.json` can't be read: its runs are asked to stop, then `RuleError`
  (there is nowhere to write; the app counts as strict meanwhile).
- Every write that gives more (Strict off, a Gemini switch on) puts the history and the conversation entry first and the
  setting last, and takes the two back if anything fails.
- A dropped shared start loses its saved conversation too, not only its name in `item.json`.
- A card for all of the app's work: a work with its own value follows, but gets no more by it than the card said. A card
  refuses to remove a list entry that isn't the target's own.
- A card line that the app has already writes nothing there and still reaches a work whose own value differs.
- An odd `loosens_back` value in a journal file counts as true. A stop file that can't be read, or is empty, stops.
- The current-run file has a new field, `reads` (the folders the run works in and reads), so a run is found by them.
- `rule_change.md` offers only `privacy: strict`.

## Doubts
- safety: `gemini_checks = "never"` keeps the checks away, but on an app that isn't strict Gemini can still be picked to
  build it and read its code. I would have `gemini_allowed` and `guard` refuse Gemini for such an app.
- safety: a card or a rule from a message that tightens something else than privacy (no internet, commands off, a file
  never read) doesn't stop a run that is going, so it keeps the looser rules to its end. I would stop the app's runs for
  any tightening, from the card and from `rules.change`.
- safety: when Strict on fails after its first write, pressing it again does nothing (the app's own setting is strict
  already), so the copy can stay unmarked. The data check holds runs while data is in the copy; I would have step 55
  remember under which privacy it made a copy and make it again when that differs.
- safety: when projects.toml can't be changed safely (the app as an inline table, say) Strict on fails at its first write,
  so nothing is written and nothing is stopped. I would stop the app's runs even then.
- A reply that a switch stops gets the "couldn't answer" note and isn't tried again.

## Caught before green
- Before the code: 205 tests run, 10 failures and 11 errors; the two new files failed as one piece each, at the import.
- First run with the code: a syntax error from my own edit of `store\apps.py`; one of my tests expected a third write
  where there are two. The acceptance file passed at its first run (13 tests), mypy too.
- First whole suite: one of my tests gave a stopped run a fake settle that said ok; the privacy gate took a made-up git
  address in my test for a real one.
- 89 protections taken out one at a time in throwaway copies. 17 survived: one removal was written wrongly (it changed
  nothing); a second look under the lock in `make_strict` did nothing and is gone; the rest got tests (and in `stop_live`
  a name comparison that `files.safe` already makes is gone). A second round had one survivor, which has an assertion now.
- Own review afterwards: the switch took `base_session` out of `item.json` and left the saved conversation on disk. Fixed;
  its assertion was written with the code, not seen failing.
- A mistyped shell command of mine waited for input and left an empty file in the folder above the worktree. I stopped it
  and deleted the file.

## Not tested
- No real Claude, Gemini or `agy`, and WSL never woken: stopping a run in Ubuntu is the same call as for a kill, not tried.
- Two processes pressing switches at once, and a run that starts between the "is anything going" look and the writes.
- A conversation or journal file that can't be written during a switch (the injected failures are the other writes).
- The history commit of a card (only a switch's commit is looked at). The wording of `says` beyond two words in it.

## Ideas this opened
- A stop file ends any one run cleanly, so the Activity page could have a Stop button (now: nothing; later: a few lines
  in step 65)

## Left undone
None of step 40. Nothing clears `refresh_copy` until step 55, as the brief says.

## Tools
Python 3.13 standard library, unittest, mypy (through `test_types.py`), the parallel test runner, a script in the scratch
folder that made each removal in one of six copies and ran the test files that concern it.
