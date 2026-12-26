# Step 35 report: Propose

## Built
- `flows\proposal.py` (new): the phase `propose` (registered at import), the flow "proposal" with its five stages,
  `apps_named`, `app_of`, `note_decisions`, `link_found`, `open_count`, `next_idea`, `waits_for_answers` (False).
- `flows\pictures.py` (new): v1's `PICTURES` unchanged, `text`, `picked`.
- `store\ideas.py`: `links_problem`.
- `flows\rules.py`: `reply_reads` raises `RulesUnreadable` when `projects.toml` is broken.
- `flows\registry.py`: `app_proposal` at place 5, `pictures` in `NOT_FLOWS`, and `hooks` gives a pass each flow's
  `upkeep`.
- After the step (the conductor's rulings): `store\ideas.py` sets a broken `proposals.json` or `decisions.json` aside;
  `flows\registry.py` has `Thing.private` and `Stage.private`; `flows\needs.py` honours it; `flows\proposal.py` changed
  as under Calls.
- `engine\phases.py`: `RunSetup.wrap_up_message` (default "": the old one).
- `prompts\propose.md` (the path may be an app's folder) and `proposal_template.md` ("Where it lives").
- Tests: `v2\tests\test_proposal.py` (new). One existing test changed: `test_the_folder` in `test_registry.py` now
  lists `pictures` in `NOT_FLOWS`, as the brief says.

## Calls I made
- A proposal run gets its own wrap-up sentence (v1's): the engine's one tells a run to write `PROGRESS.md`, which a
  proposal run has none of.
- The task's `app` is the app the line is marked for, so holds, `--target` and records know it.
- A mark that names no known app is no mark: the idea is a new app.
- The decisions block: an app's proposal isn't in the run's folder, so its "Your notes" are quoted in the prompt. A
  decision on a strict app's proposal is left out, so the user's notes on it don't reach `learned.md`; it stays
  unlearned.
- A decision is marked learned when `learned.md` names its proposal's file; the prompt now asks for that name.
- `link_found` also moves the idea's attachments and commits, since a run lost between the file and the link did
  neither.
- A line that begins or ends with a quote is matched with the quotes stripped, as the `Inbox line` field is read.
- `note_decisions` writes the decisions before the statuses it has seen, so a crash repeats one and loses none.
- A named app's note gives its copy and its records, whichever exist.
- Settled by the conductor after the step: a run never decides. A decision is only a change from PROPOSED, REJECTED or
  APPROVED; `link_found` runs before `note_decisions`; a settled proposal is noted as
  seen at once and gets the task's `Inbox line`; attachments move before the link; a broken `decisions.json` or
  `proposals.json` is set aside; a new-app proposal that names a strict app is `private`, and its notification says
  only that it asks something (`Thing.private`, `Stage.private`).
- Settled by the conductor after the step: a run that writes another status than PROPOSED still fails (the sealed
  `test_step35.py` asks for that, with no link), but its file is set to PROPOSED with the task's `Inbox line` and noted
  as seen, and the next `link_found` links it.
- Settled by the conductor after the step: `link_found` sets a status back to PROPOSED only when the seen file has no
  entry for the proposal; any other is linked as it is, so an answer of the user's is never overwritten. A run's
  APPROVED that was seen while `inbox.json` was broken is for step 36: `finish` approves only what `decisions.json` says
  the user approved.
- Accepted by the conductor after the step: a decision made during a run is marked learned when `learned.md` already
  names its proposal; a named app's relative deny rules (`**/*.csv`) also hold in `ideas\`, so such an attachment of
  the idea isn't read.

## Doubts
- safety: with `state\proposals.json` unreadable or gone and `inbox.json` not naming a proposal either, the proposal
  counts as never seen, and an answered one goes back to PROPOSED.
- A crash between the link and the history commit leaves the files uncommitted until a later commit names them.

## Caught before green
none: my tests, the acceptance tests and the type check passed on their first run after the code. The only failure of
the first whole-suite run was the report gate on this report's stub (expected). The changes after the step: none;
ruling 1's conflict with the sealed test was found by reading it, before the code.

## Not tested
- A real proposal run: whether Claude follows the path in an app's folder, names the file in `learned.md`, and picks a
  drawing.
- A whole pass with these hooks (the upkeep is called directly, the queue through the flow).

## Ideas this opened
- A flow can now give a pass its own upkeep by naming it (`upkeep`): nearly free for any later flow, nothing now or
  later.
- A phase can now say its own wrap-up sentence: audits and maps, which have no `PROGRESS.md`, could use one for a few
  lines now, or in their own steps.

## Left undone
none of step 35. Guesses and open points (109), approving (36) and the suggestion run (37) are their steps'.

## Tools
Python 3.13 standard library, unittest, mypy (through `test_types.py`), git in temporary folders, the parallel test
runner.
