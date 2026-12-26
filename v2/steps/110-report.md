# Step 110 report: The pretend user, and playing an app in words

## Built
- `flows\wishes.py` (952 lines against the brief's "to about 600"): the phase `pretend`, `parse_pretend`, `load_known`,
  `may_answer`, `change_answer`, the recording in `ideas\known.json`, `play`, `Play`, `parse_play`, the way "play" (spec,
  read, settle), and the cap of seven moved from the line-up's settle to the pretend user's.
- `flows\reply.py`: `send(..., way=)`, `Way`, `WAYS`, `lane_spec` (the reply lane's limits, shared by both kinds of answer).
- `prompts\pretend.md` and `play.md` (new). `lineup.md` has `{{points}}`: what was said in a play before the line-up.
- Tests: `v2\tests\test_play.py` (new, 18 tests). `test_wishes.py` changed because the rules it tests changed: its
  `lined_up` helper now lets the pretend user answer (nothing is asked before it), the history has one more commit, and
  the stage appears only after the pretend user.

## Calls I made
- `Wishes` has one more field, `alone`: its points are asked without the pretend user, whose tries are used up. It is
  set when the file is read for the user and written by the next writer, so a later reset of the tries can't run the
  pretend user after the user has answered.
- `max_open_proposals` no longer stops the run of an idea that already holds one of the places. An idea holds a place
  from its line-up, so with the old check its own pretend user never ran and it waited for good.
- An idea holds a place only once lined up: points noted in an early play don't count.
- A `Noted` line about a kind of `ALWAYS_ASKED` becomes a `later` point: the guide book asks it, no run settles it, and
  what the user said isn't lost. The brief says noted points are `said`; "a run never settles such a point" won.
- A play's reply ends with "Taken as what you want:" and each line taken, so the user sees what a run read in their words.
- A play's journal action has the task `propose` (as an answer's), and names the idea's file only when it may change it.
- An action names `known.json` only when it records something in it.
- `change_answer` also takes a settled point that wasn't `knew` (no miss is recorded). It refuses "You decide", and the
  answer a `said` or `knew` point already has (nothing is written).
- `Way` has a fourth field, `applies` (default: yes); the rule "no play once there is a proposal" lives there.
- The play's run has the tool `Write` only: it has nothing to read.
- The play's prompt also gets `known(ctx)`: the brief's silent question says the reply "has only the line and what is
  known".
- An answer of the pretend user to a point that isn't open any more is ignored, not an error.
- A `Noted` line that is there already isn't added twice.

## Doubts
- safety: the play's prompt holds `about-me.md` and `learned.md` (through `known`), which an ordinary reply doesn't get.
  It goes to Claude only, as the guesses' prompts do. If the brief's "what is known" meant only the idea's points, it is
  one line to take out.
- Which words of a play are the user's can only be told by the run. A run that reads more into them settles a point as
  `said` (never one of `ALWAYS_ASKED`). The reply names it, and Take it back on the reply undoes it.
- Taking back an answered play *message* (not its reply) removes the message and the reply from the conversation but
  leaves the points: the message's action doesn't know what its reply later changed. The play's action stays in the
  journal, but the page has lost the entry its button hangs on. The web step with that button should decide.
- A play line taken back while its run goes on (with another line still there) may still be read by that run.
- `known.json` is one file for all ideas, so once two ideas have recorded answers, Take it back on the earlier one is
  refused ("A later change built on it").

## Caught before green
- Acceptance test (step 109, `test_ideas_that_wait_count_as_open`): the limit of open proposals blocked the pretend user
  of the very idea that held the place. My own tests had not met it.
- Type check (`test_types.py`): `math.isfinite` on a value mypy couldn't narrow from `type(at) in (...)`.
- Unit tests (`test_wishes.py`, four tests in two rounds): they asked or counted before the pretend user had run. The
  rule changed; the tests were brought up to it.
- My own reading, no test: a play's first look at its answers took settled points too, so an action could name the file
  without changing it.
- The report gate failed on this report's stub (expected).

## Not tested
- A real pretend user or play: whether the models keep to the forms, what they cost, and whether a play's run takes only
  the user's own words.
- A whole pass with the three wishes phases (the flow and the phases are called directly).
- A settle and a button press on one idea at the same moment (the lock order is by reading).
- A reply process that dies between a play's write and its conversation entry.

## Ideas this opened
- `WAYS` makes another kind of answer a spec, a reader and a settle: "explain this like the guide book would" is a few
  lines now, the same later.
- `known.json` already says in which kinds v2 guesses the user badly: a line on Settings, About you, would be nearly free.

## Left undone
none of step 110. The pretend user at the final check is step 48; the page's buttons (play, change an answer) are the
web steps'.

## Tools
Python 3.13 standard library, unittest, mypy (through `test_types.py`), git in temporary folders, the parallel test
runner.
