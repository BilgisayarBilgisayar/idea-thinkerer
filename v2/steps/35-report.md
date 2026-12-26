# Step 35 report: Propose

## Built
- `flows\proposal.py` (new): the phase `propose` (registered at import), the flow "proposal" with its five stages,
  `apps_named`, `app_of`, `note_decisions`, `link_found`, `open_count`, `next_idea`, `waits_for_answers` (False).
- `flows\pictures.py` (new): v1's `PICTURES` unchanged, `text`, `picked`.
- `store\ideas.py`: `links_problem`.
- `flows\rules.py`: `reply_reads` raises `RulesUnreadable` when `projects.toml` is broken.
- `flows\registry.py`: `app_proposal` at place 5, `pictures` in `NOT_FLOWS`, and `hooks` gives a pass each flow's
  `upkeep`.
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

## Doubts
- safety: as the brief has it, a run that writes `Status: APPROVED` (or any other) fails, but its file stays. The next
  upkeep notes APPROVED as the user's decision and links the idea, and step 36's `finish` of a hand-edited APPROVED
  proposal could then approve something the user never saw. Step 36 should be settled on this before it is built.
- safety: a proposal for a new app that only names a strict app has no app on its stage, so its title goes into a
  notification and `STATUS.md` as it is.
- safety (old, step 05's): a `decisions.json` that can't be read is read as empty and overwritten by the next
  decision; `note_decisions` now calls that on every pass.
- A failed run that left a file with the `Inbox line` (another status, or half written with no `Status:`) is skipped by
  `next_idea` and linked by the next upkeep, as the brief has it. The idea then isn't tried again, and with a status
  other than PROPOSED nothing asks the user about it.
- A decision made while a run is going, on a proposal `learned.md` already names from an earlier one, is marked learned
  without having been recorded.
- A crash between the link and the move of the attachments leaves them under the idea's key.
- A named app's relative deny rules (`**/*.csv`) also hold in `ideas\`, so such an attachment of the idea isn't read.

## Caught before green
none: my tests, the acceptance tests and the type check passed on their first run after the code. The only failure of
the first whole-suite run was the report gate on this report's stub (expected).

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
