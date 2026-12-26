# Step 37 report: The shelf and taste

## Built
- `flows\about_me.py`: `read`, `section`, `without`, `put` for one `## <title>` section of `about-me.md` (and `path`,
  `Changed`).
- `flows\shelf.py`: the shelf (`offers`, `add`, `propose_this`, `take_off`, `give_me_ideas`), when a suggestion run is
  due, the phase `suggest` and the flow `shelf` (no stage).
- `flows\taste.py`: `note_pick`, `pending`, `notes_text`, `mark_learned`, `looks_note`, the phase `taste` and the flow
  `taste` (no stage).
- `prompts\suggest.md` (three one-line ideas, no proposal) and `taste.md` (the section's body into a file of its own).
- `store\ideas.fingerprint`, `store\state.set_meta`, `about_me` in `registry.NOT_FLOWS`.
- Tests: `test_about_me.py`, `test_shelf.py`, `test_taste.py`. `test_registry.py` changed in one line: its list of
  modules that aren't flows has `about_me`, as the brief asks.

## Calls I made
- A section also ends before a `# ` heading (as before a `## ` one or a `---` line), so a top-level part of the profile
  after it is never replaced. `about_me.put` refuses a body with such a line, `---` too: the brief names only headings,
  but a `---` line would leave the rest of the body outside its section for good.
- `put` has `expect`: the taste run's section is put in only if the section still reads as when the task was made. An
  edit of the user's inside "## Taste" during the run then fails the try and the notes wait.
- The taste run counts only when it finished; a wrap-up's half section would replace a whole one. The suggestion run
  counts after a wrap-up too: a line is whole or absent.
- `ideas\` is committed for `about-me.md` before the new section goes in, so the old one is in the history.
- A taste task holds the newest note's time; the run is given, and marks learned, the notes up to it (not up to the
  run's start), so what is marked is what was shown.
- Propose this records the line in `taken_off` too, so an idea the user already took up isn't offered again after it
  leaves the inbox. Take it back forgets it.
- Its journal action names the task `propose`, so it can't be taken back once the proposal's run began.
- A fingerprint also reads the Turkish dotless i as i. It is in `store\ideas.py`, where steps 111 and 112 can use it.
- `add` leaves out a line over 300 characters and drops a `(from ..., date)` ending a run wrote itself. The settle
  takes the first three bullets.
- While `shelf.md` can't be read, `add`, both moves and Give me ideas refuse, and no run is planned. A broken
  `shelf.json` or `taste.json` is set aside when next written.
- The asked run's tries key is `suggest:asked`, the weekly one's `suggest:`. A `last_suggestion` in the future counts
  as never.
- A test item is told by `Origin: test` in the `PROPOSAL.md` beside the looks' `design\` folder. A note of an app that
  became strict later is left out of `pending`.
- The suggestion run uses `[models] proposal` and its effort; there is no `[models] suggest` key.
- Both runs are job-less (Claude only). Suggest has Read, Glob, Grep, Write; taste has Read, Write.

## Doubts
- safety: a run's log in `logs\` holds what it read and wrote, so the taste and suggestion runs' logs hold parts of
  `about-me.md`, and `runs.json` keeps the start of their reply. Every run that reads the profile already does this;
  the engine wasn't changed.
- safety: the suggestion run works in `ideas\`, so it can read all of it (proposals that name a strict app, wishes,
  attachments), as proposal runs can. It goes to Claude only.
- safety: what was learned from an app before it became strict stays in the Taste section.
- safety: `note_pick` can tell a test item only when the `PROPOSAL.md` is beside `design\`. The step that calls it
  should check that this is where it is.
- The taste run writes the whole section, so it can drop an old point. The one before is only in the history of
  `ideas\`.
- Take it back on Propose this or Take off is refused once something else changed `shelf.md` or the inbox, a weekly
  run included.
- An approved idea that didn't come through the shelf, and has left the inbox, can be offered again; only the prompt
  asks the run to read the proposals.

## Caught before green
- Unit test (`test_taste`): my own test wrote a strict `rules.json` in the wrong shape. The code was right.
- Type check (`test_types`): five errors in `notes_text`, one mistake (a value narrowed in a way mypy can't follow).
- The report gate failed on the stub (expected).
- My tests were written before the code but not run red first. The acceptance file passed at its first run.

## Not tested
- A real suggestion or taste run: whether the models keep to the forms, what they cost, and whether the gate lets a run
  in `ideas\` write its file under `state\`.
- A whole pass with the two flows (the flows and phases are called directly).
- The `ideas\` history itself: in the tests the folder is mostly no git repository, and the test of the earlier section
  checks only when it is one.
- Two processes at once; only threads.

## Ideas this opened
- `about_me.put` with `expect` is what a Settings "About you" save needs to not overwrite a run's section: nearly free
  now.
- `store\ideas.fingerprint` could keep an already approved idea off the shelf by reading the proposals' lines too: a
  few lines now, the same later.

## Left undone
None of step 37. For later steps: the pick on the page calls `note_pick`, names `ideas\taste.json` in its journal
action and commits it; the looks runs fill `{{taste}}` with `looks_note(ctx)`; a save of `about-me.md` from the page
holds the `about-me` lock.

## Tools
Python 3.13 standard library, unittest, mypy (through `test_types.py`), the parallel test runner.
