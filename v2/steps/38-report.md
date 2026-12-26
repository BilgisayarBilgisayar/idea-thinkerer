# Step 38 report: Rules

## Built
- `flows\rules.py` (466 to 1053 lines; the brief guessed 680): `Effective`, `effective`, `validate`, `change`, `reset`,
  `network`, `deny_rules`, `describe`, `summary`, `summary_text`, `commands_rule`, `exec_rules`, the fixed limits and
  `PUBLISH_DENY`. Step 39 moves about 330 lines out.
- What older code in it does differently now: a privacy word that isn't `normal` or `strict` makes the app strict
  (projects.toml) or stops its runs (a `rules.json`); the app's own `never_read` reaches `reply_reads` and `data_rules`.
- `store\apps.py`: `settings_of`, `drop_project_value`; projects.toml is read with the retry of a file being replaced
  (`files.read_bytes`). `engine\queue.py`: `_project` asks `settings_of`.
- `flows\needs.py` (item 8): a broken projects.toml is an alert, also under "Waiting for you" in STATUS.md; the failed
  runs that are about no app say what failed. `registry`: the new reason for `rules`.
- After the coordinator's look: a plain no or yes written by hand counts (`rules.said`); an app whose own rules can't
  be read is an alert, also in STATUS.md (`rules.unreadable`, `needs.py`); STATUS.md's list of failed tasks has the same
  plain words (`store\runs.failed_words`); `App.privacy` is gone, only its tests read it.
- Item 7: none of the three prompt files says "lab", so none changed.
- Tests: `tests\test_rules_layers.py` (new, 67 tests), eight in `test_needs.py`, one in `test_status.py`.
- Existing tests changed, because `App.privacy` is gone (they ask `apps.settings_of` now), all in `test_apps.py`:
  `test_save_and_load`, `test_a_toml_only_project_is_listed_and_a_stray_folder_is_not`,
  `test_m2_one_app_in_two_spellings_is_one_app_and_stays_strict`.

## Calls I made
- `effective` raises `RulesUnreadable` for a work that isn't there, so a misspelled name can't get the app's looser rules.
  `change` and `reset` don't read the project's own deny rules: a folder that is away mustn't keep an app from being
  made stricter.
- The app's own `never_read` is enforced now, not only from step 39: a rule the user can set and a reply ignores is a
  hole.
- `start_strict` adds `privacy: strict` to a `rules.json` that says nothing about privacy (before: any file stayed).
  `change` can write one while an app is half made.
- Rules in words: 30 per layer, so a prompt can hold 60; the app's first, then the work's. One found in a file that
  can't stand as a bullet (a heading, `{{`, two lines) is left out with a note. A value of the wrong shape gets a note too.
- v1's `INTERNET_WORDS` hold no word "default", so they are unchanged.
- `network` drops an extra host that is neither a site name nor `localhost`, so nothing in that list opens everything.
- `drop_project_value` keeps the comment of the line it takes out, on a line of its own.
- Making an app strict succeeds when its open internet can't be rewritten in projects.toml (logged): strict closes it
  all the same.
- `change` for a whole app needs the app to be there (no new folder from a slip in a name).
- `suggest:asked` got plain words too ("Getting the ideas you asked for").
- The broken-rules alert: one per app, its first fault. Its key holds a hash, not the app's name. No alert for a folder
  or toml name that can't be a folder of `projects\`.
- As ruled: the texts "off", "no", "false", "none", "on", "true" count for `commands`, and `false`, "off", "no",
  "false" and the three words in any case for `internet`. Spaces around them aren't taken off. Every other wrong shape
  (`internet = "non"`) is still ignored, and only `Effective.notes` says so.
- As ruled: an app that gets an entry in projects.toml later needs all of `SWITCHES` carried over, privacy first, taken
  out of `rules.json` last (now in SPEC 8.2 and the notes for step 56). Until then they are ignored there.
- As ruled: `set_project_value` (step 1) gives a file with mixed line ends CRLF throughout, and loses the comments
  inside a many-line list it replaces; accepted, for the group check. `drop_project_value` keeps mixed ends.

## Doubts
- safety: the broken-rules alert names an app that counts as strict, and its stage has no `app` and isn't `private`
  (that keeps the notification general). A later sender of Needs you (the phone) mustn't judge it by `app`.
- "Read once a pass": one read of each file each time Needs you is gathered, and a pass gathers it twice (STATUS.md,
  then the notifications), so this reads each file twice a pass.
- A broken `.claude\settings.json`, `settings.local.json` or `.claude_audits\config.json` in an app's folder, or a
  folder that is away, stops its runs too, and no alert says so: looking would read the user's folders every pass.
- `deny_rules(eff)` is not the whole deny list of a run: nothing is anchored to folders (step 39's `run_deny`).

## Caught before green
- Before the code: the new tests in `test_rules_layers.py` (59 then) and both in `test_needs.py` failed, and 12 of the
  acceptance file. The new file first failed as one piece at import (a constant read from the module); made a literal.
- First run with the code: three failures from two mistakes in my tests (a work made strict makes the whole app strict;
  an app's bad site names are dropped one by one, as in v1).
- First whole suite: mypy, one `Returning Any` in `Effective.strict`.
- Own review: projects.toml breaking between "is it broken" and the read made a registered app look like one without an
  entry, so a change would have gone to `rules.json` and been ignored; `start_strict` as above. Both have tests seen failing.
- 59 protections taken out one at a time in throwaway copies. Two survived: the retry of `projects_problem` and the check
  of a work's stored site names. Both have tests now.
- The four later fixes: their tests were seen failing first (26 failures, 2 errors), but two in `test_needs.py` were
  written after the code, to hold its protections. 18 of those taken out one at a time, all noticed; the first try of
  that run was void (the copy lacked the config file) and was done again.

## Not tested
- No run uses `effective`, `network` or `exec_rules` yet (step 42 on); no real Claude or Gemini.
- Two processes changing rules at once (threads only, and the missing-lock case depends on timing).
- A work folder that is a link, under `effective` and `change` (`work_dir` refuses it).
- Extra tools with a real one (none is installed; a made-up one is used).

## Ideas this opened
- An app's page can show `Effective.notes` and `describe` as they are (now: nothing more here; later: a few lines in
  step 65)

## Left undone
None of step 38.

## Tools
Python 3.13 standard library, unittest, mypy (through `test_types.py`), the parallel test runner, a small script that ran
one test file on each changed copy in the scratch folder.
