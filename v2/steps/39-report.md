# Step 39 report: Privacy and data rules

## Built
- `flows\reads.py` (new): first the reading part of `rules.py`, moved as it was (`WorkRules`, `work_rules`, `_links`,
  `_link_rules`, `holds_data`, `reply_reads`, `strict_app`, `project_deny` and what they need), with the whole suite run
  on the move alone; then `run_deny`, `data_in` and `guard`. `rules.py` is down from 1,053 to 548 lines and offers the old
  names as before. `reads.py` is about 830 lines (the brief guessed 330: it counted only the named functions).
- `reply_reads` and `run_deny` put their rules together with the same function, so they can't differ.
- `registry.hooks()` puts `guard` in `env_checks`; `reply.run` takes the registry's hooks when it gets none, and asks them
  before Claude is started (`trigger.flow_checks`, the last loop of `_environment` as a function of its own, which step 40
  needs too); `"player": "claude"` in the reply lane's `meta`; `NOT_FLOWS` has `reads`.
- The keep-warm ping asks the same checks (`bases.keep_warm` and `warm_base` take `check`): the pass didn't ask them there,
  and a ping is a run on an app. A refused ping sends nothing and leaves the shared start.
- Item 5, `approval.py`: the strict apps are also looked for in the wishes file and in the names of attached files, and
  once more at the end of the copy (conversation and file names), which completes `strict_from` in the mark and `app.json`.
- Tests: `tests\test_reads.py` (new), seven in `test_approval.py`, one in `test_bases.py`.
- Existing tests changed: `test_reply.py` patches `reads.FEW_RULES` (two lines, as the brief says; one import), and
  `test_registry.py` lists `reads` in `NOT_FLOWS` (the rule of every step).

## Calls I made
- `guard` refuses a run whose folder is, or holds, `copies\` or `projects\` (it would get every app).
- While `projects.toml` can't be read, or names a folder that isn't text or a full path, no run at all starts: your
  folders aren't known then.
- A run path that isn't absolute is refused.
- In `ideas\` and `state\` the program's own `.md` and `.json` files and `ideas\attachments\` aren't data: without that a
  strict app with `Read(*.json)` could never run a proposal. Everything else there counts.
- Another app's copy or records in the same run are judged by that app's rules only.
- A records code folder closed whole by `deny` is fine only for a run without `Bash`: a shell isn't held back by `Read`.
- A file named in `writable` or `wrap_up_writable` is data by its name, also before it exists; in the records only inside
  a code folder. A pattern is checked as the folder before its first wildcard.
- Check runs of a strict app need `gemini_checks` (a true yes), every other run `allow_gemini`; one doesn't stand in for
  the other (step 40's `checks_allowed` reads it the same way).
- "Registered" folders: `path` and `folder` of every section of `projects.toml`, and every app record's folder.
- `run_deny` raises for a work that isn't there, as `effective` does.

## Doubts
- safety: `run_deny` gives no link rules. `reply_reads` denies the links in an app's records and copy, but a build step of a
  normal app (step 42) would follow one out of its folder unless that step adds them or refuses links.
- safety: for a strict app `guard` looks at the records' code folders only (as the brief says), so a link elsewhere in the
  records is held back by `reply_reads`' rules alone. A later run that gives the records without them would follow it.
- safety: in a run with `Bash`, what is attached is denied by `Read` rules only, which a command doesn't obey (SPEC 13:
  step 45 moves such files away).
- safety: `guard` looks at the folders when the spec is made. A file that arrives between the look and the run isn't seen
  (step 40's `still` narrows that; step 55 keeps the copy clean).
- A refusal ends the pass (E48's rule, `trigger.go_run`), and the next pass picks the same task first: one app that is
  refused for long (`refresh_copy` until step 55) holds up all other queued work. Step 40 or 55 should look.
- A strict app's rule that matches a program document outside `ideas\` and `state\` is taken as data. None is known.

## Caught before green
- After the move, the first whole suite: a unit test used `rules.claude` (`test_rules_layers`), which the move had dropped.
- Tests first: the new tests were run before the code (81 errors and 2 failures in `test_reads.py`, subtests counted; 5 of the new ones in
  `test_approval.py` failing).
- First run with the code, 5 failures and 1 error, all mistakes of my tests: two expected rule texts, three "yes" specs
  without anchors for their own folders (which also meant some "no" tests could pass for the wrong reason: every one now
  checks the reason), one bad run id. Then two more in the tests.
- 106 protections taken out one at a time in throwaway copies. 17 survived: two were code that did nothing (removed), the
  others got tests. A test for short names looked right and tested nothing; the run caught it too.

## Not tested
- No real Claude or Gemini; no run with `Bash` exists yet, so no build, shared start or warm ping of a real spec.
- UNC paths and drive substitutions as other spellings of your folder.
- A disk without short names skips two tests.

## Ideas this opened
- The page of an app can show `data_in` of its copy next to the Strict switch (now: nothing; later: a few lines, steps 45
  and 55 call it anyway).

## Left undone
None of step 39. `v2\SPEC.md` needs no word changed.

## Tools
Python 3.13 standard library, unittest, mypy (through `test_types.py`), the parallel test runner, a small script that ran
the test files concerned on changed copies in the scratch folder.
