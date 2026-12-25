# Step 32 report: Replies

## Built
- `v2\thinkerer\engine\lanes.py` (new): `Owner`, `owner_of`, the guard in `state\replies.json` (`entries`, `mark`,
  `unmark`, `put_back`, `take`, `release`, `busy`, `leave_for_next`, `next_waiting`), the lock `reply.lock` (`lane`),
  the gates (`gate`, `allowance`) and the app's sentences (`note`).
- `v2\thinkerer\flows\reply.py` (new): `parse`, `send`, `spec`, `settle`, `run` and the flow `reply` (`FLOW`, stage
  `reply_asks`). `flows.registry` finds it by itself.
- `v2\prompts\reply.md` (new).
- Changed: `store\journal.py` (`action_of`, `take_out`, `answered`, the cascade after `take_back`), `flows\rules.py`
  (`RulesUnreadable`, `project_deny`, `anchored`, `strict_app`, `reply_reads`, drive-letter rules),
  `migrate\copy_data.py`, `engine\decide.py` (`TASK_KINDS`), `engine\queue.py`, `engine\trigger.py`
  (`World.start_reply`, the reply lane's recovery, a waiting reply is started), `engine\api.py` (`chance`,
  `start_reply`), `engine\phases.py`, `config.py`, `config.default.toml`, `__main__.py`.
- Four fixes after the conductor's review:
  - `rules.data_patterns`: an absolute or `~/` rule that covers or reaches into the project's folder gives a pattern
    (`*` and `?` within a name, `**` over any number; every way it matches is kept). New keyword `home`.
  - `rules.project_deny` also gathers `.claude\settings.local.json`, strict and lenient.
  - `rules.reply_reads`: every anchored rule that doesn't end in `/**` is also given with `/**` added.
  - `lanes`: an entry with no PID that is older than `GUARD_GRACE`, or from the future, is waiting, not gone; a later
    pass starts it. `reply.run` moves such an entry of an unknown target to the back too.
- Two more of the same kind, found while fixing: a work item's absolute `never_read` path into the project is no
  longer dropped by `reply_reads`; and `trigger.step` reads the time again after the upkeep, so a message sent during
  it is held by that turn (it was dated after the pass's `now`, and nothing held its task).
- Tests: `v2\tests\test_lanes.py` (23) and `v2\tests\test_reply.py` (39). One existing unit test changed:
  `test_config.py`, because `[replies]` has two new settings (`past_pace`, `window_per_week_percent`) with two new
  kinds of limit (`week_percent`, `positive_number`).

## Calls I made
- The messages a reply answers are not "all after the last `reply` entry", as the brief's run step 5 says. A message
  sent while a reply is being written stands before that reply in the timeline, so it would never be answered. They are
  the user's messages newer than the newest message the last reply answered, that no entry of Claude or Gemini names.
- A `send` that fails puts the guard back as it was (`lanes.put_back`), so the message before it stays guarded. The
  message is taken out first, and a failure of the cleanup is logged and never hides the first error.
- A project's rules are also anchored to `work\*`, `work\*\app`, `work\*\repo` and `work\requests`, so they hold for
  work folders made later.
- A strict app's `work\<id>\app\` is checked for data like `repo\`; a `work\` or `work\<id>\` that is a link is denied.
- A copy that is a link is withheld for any app. A withheld copy, and the app's own copy, are also denied by rule.
- In the data check a folder's name counts too, since a rule such as `Read(private)` means the folder.
- A project's absolute rules are anchored against `folder`, else `path`, as v1's `copies.data_patterns` does.
- `project_deny` has `lenient=True` for `copy_data`, which keeps what can be read.
- The count of replies in a window leaves out runs that never reached Claude.
- A target that names no app or idea moves its waiting entry to the back, so it can't starve the others.
- When every message was taken back while the reply ran, no reply is added.
- The prompt says `answer` only when none of the messages wants anything changed, since `answer` takes back what each
  of them queued.
- "Where the work stands" uses `needs.waiting` with the flow `needs`' three looks at the PC (Ubuntu, Claude Code, the
  hook) switched off: none of them belongs to one app.
- The sentences for `offline` and for a busy lane are mine.
- An absolute rule that starts with `*` and never matches the project's folder is kept as it was before (anywhere).

## Doubts
- safety: that a reply can't read outside its folders, and that the anchored rules hold for Read, Glob and Grep, is
  only shown by a real run. The tests check the rules' text.
- safety: what counts as a data file comes from the deny rules and `never_read` alone, so a strict app with neither
  gives the reply its whole copy.
- safety: one reply to several messages has one `Outcome`. If the model says `answer` although one of them was a wish,
  that wish's recorded work is taken out. Only the prompt prevents it; the message itself stays in the conversation.
- safety: `copy_data`, which keeps its own behaviour, still reads a settings file that starts with a BOM as empty
  (`files.read_json`), and doesn't match a work item's absolute `never_read` path against the project's folder. In both
  cases it may copy a file the rule names. A reply handles both.
- safety: an absolute rule whose folder names use `[...]`, `{...}` or `..` is not matched against the project's folder,
  so it is not anchored.
- A probe that fails leaves the gates judging the old reading, since the brief allows one probe.
- A `wish` that writes a file and then raises leaves the file as written: the journal drops its record and `send` takes
  out only the message and the guard. Step 71's web actions should write whole files, last.

## Caught before green
- Unit test (`test_registry`): `run_pass` read `args.only`, which an existing caller doesn't give.
- Type check (`test_types`): in `config.clamp` I used one name for a whole number and for a decimal one.
- Unit test (`test_reply`, written with the fix): `send`'s new cleanup named `files.Locked`, but inside `send` `files`
  is the parameter, so the cleanup raised `AttributeError`.
- My own reading of the code after the tests were green, no test: the prompt let a later question take out an earlier
  wish; a failing guard restore would have left the failed message in the timeline; absolute rules were anchored against
  `path` even when `folder` names your folder; the app's own copy was left out but not denied.
- The 39 acceptance tests and my first 52 passed on their first run.
- In the four fixes: unit test (`test_reply`): my test of the local settings wrote a BOM, which the lenient read
  doesn't take (see Doubts). Unit test (`test_queue`): I first put the time fix in `queue.build`, which must never read
  the clock (RECIPE 8.6); it is in `trigger.step` now. My own spot check, no test: a work item's absolute
  `never_read` was dropped.
- One test of mine changed with fix 4: `test_entries_that_are_gone_go_at_the_next_write` no longer expects a message
  nobody took over to be dropped.

## Not tested
- A real Claude run: what the rules really refuse, how it follows the prompt (`Do it now`, `Rule`, wish or question),
  and the wrap-up.
- The real start of a detached reply process, and two real processes meeting at the lane or the guard.
- A real usage probe that opens a 5-hour window.

## Left undone
- For step 33: `run` takes `hooks` and doesn't use it yet; `Do it now: yes` is read into the reply and does nothing;
  a reply's record has no `model_id` or `program`.
- For step 34: a finished or failed reply sends no notification.

## Tools
Python 3.13 standard library, unittest, mypy (through `test_types.py`), the parallel test runner.
