# Step 36 report: Decide and approve

## Built
- `flows\approval.py` (new, about 620 lines; in `NOT_FLOWS`): `BECOMES`, `becomes`, `approve`, `reject`, `ask_changes`,
  `finish`, `code_folder`. It is a module of its own because `proposal.py` with it would have been far past 750 lines.
  `flows\proposal.py` offers these names as the brief lists them.
- `flows\proposal.py` (about 510 lines): the phase `revise`, a task for each proposal sent back, `finish` last in the
  upkeep, and `finish_approvals` for the start of a pass.
- `flows\registry.py`: `hooks` gives a pass each flow's `finish_approvals`; `approval` in `NOT_FLOWS`.
- `flows\rules.py`: `data_rules` (strict and the data patterns of an app); the reading part of `reply_reads` moved into
  `_known`, with the same behaviour.
- `store\timeline.py`: `copy_idea`. `store\history.py`: `output` (git with `GIT_CFG`, its output as bytes).
- Prompts: the `Becomes:` line in `proposal_template.md`, `propose.md` asks for it, `revise.md` keeps it.
- Tests: `tests\test_approval.py` (new, 25). Two existing tests changed. `test_the_folder` in `test_registry.py` lists
  `approval` in `NOT_FLOWS`. `test_an_answer_is_never_overwritten` in `test_proposal.py` compares each proposal by
  name: a hand-edited `APPROVED` is now carried out in the upkeep, so that proposal moves into an app and the list's
  order changes.

## Calls I made
- The revision stays in `proposal.py`; what the user decides is in `approval.py`.
- The `approving` mark also has `copied`, set once everything is in the app. A crash while the originals are removed
  then never copies again from half-removed ones.
- `finish` does each item under the journal's lock, so it never meets an approval or a Take it back halfway, and it
  waits while `inbox.json` is broken. Approving a new app is refused then too.
- A proposal whose approval is half done can't be approved, rejected or sent back.
- What a pass runs before anything else notes the user's decisions before `finish`, or a hand edit made since the last
  pass would be taken for a run's word.
- A proposal name the user has ever decided on isn't used again, and a new proposal's run forgets what was seen under
  its file's name: an old record can't speak for a new file.
- A revision notes the decisions and commits the proposal before its run, so a note written by hand survives a run that
  dies before its settle. An unchanged file means the run wrote nothing.
- A hand-set `REVISE` on a file name that no lock can take (with a space, say) is skipped, and approving or rejecting
  such a name on the page says it can't be edited there.
- Approving an audit setup only sets its status and writes the entry: no work and no task. `finish` leaves setups alone.
- Approving a proposal about an app removes what it made if it can't finish; the attachments' originals go only after
  the status is written.
- An attachments list that can't be read is left in `ideas\` with its notes, not deleted. The drawings are removed, not
  copied (SPEC 3.3).
- `code_folder` records `base_commit`, `project_path` and `baseline` in `item.json`, adds with `-f` (tracked files that
  are also ignored belong to the baseline), refuses a source without its own `.git`, refuses links and members of a
  `.git` folder, and builds under `state\making\`, where no run reads.

## Doubts
- safety: a new app approved from a proposal that names a strict app is an ordinary app, though its proposal and
  conversation may hold details of the strict one. Nothing runs on it yet; steps 42 and 43 need a rule before it does.
- safety: step 42 must build only a proposal whose status is `APPROVED`, and skip an app whose `app.json` has
  `approving`. A process that dies between `item.json` and the status, or a status set back by hand, leaves work under
  a proposal that isn't approved.
- safety: an approval carried out from a hand edit, and one that `finish` completes, has no journal action, so there is
  no Take it back for it.
- safety: a taken-back approval stays the newest entry in `decisions.json` (and in what is learned). Today no run can
  write that proposal again without a `REVISE` of yours coming after it; a later step that lets a run edit a waiting
  proposal would have to record the take-back.
- `APPROVED` with no work and no recorded approval goes back to `PROPOSED`. Data brought over from v1 (step 88) needs its
  work folders or its decisions.
- A test item (`Origin: test`) is never recorded as a decision, so setting one to `APPROVED` by hand is reverted.
- A hand edit from `REVISE` to `APPROVED`, before the revision ran, is reverted: nothing is counted from `REVISE`.
- A reply still pending at approval, or a later message on the idea, is written in the idea's timeline, not the app's.
  The web step (65) should send them to the app.
- An app that was built here and has neither a folder nor a copy gets no code folder for a later change.
- A half-done approval whose original proposal the user deletes stays half done and is logged at every pass.
- The drawings go at approval, as SPEC 3.3 says; step 53 may want the picked one.

## Caught before green
- My test of the code folder expected an empty `state\making`, but the code removes the folder. The test was wrong; its
  first run caught it.
- On the whole suite, step 35's `test_an_answer_is_never_overwritten` failed: the upkeep now carries out the
  hand-edited `APPROVED` in it, which changed the list's order. That test caught it (see Built).
- Found by reading my own code again, not by a failing test, and each now has one: a hand-set `REVISE` on a name no lock
  can take would have crashed the settle; a revision dying before its settle could lose a note that was in no commit.
- The step's acceptance tests passed on their first run.

## Not tested
- A real revision run, and whether a real planner fills `Becomes:` sensibly.
- A whole pass (`trigger`) with a revision task and these hooks; the hooks and the phase are tried by themselves.
- Two processes approving at once; the taken name is simulated.
- `code_folder` on a large real repository, long paths, `export-ignore`, or git filters such as LFS, which
  `git archive` runs.
- The history commits of an approval after it is taken back.

## Ideas this opened
- The approve card could say when a new app comes from a proposal that names a strict app, and offer Strict there.
- Taking back a decision could also take it out of what is learned about your taste.

## Left undone
- Nothing of step 36. `code_folder` has no caller until step 42, and the buttons come with the web steps, as the brief
  says.

## Tools
Python 3.13 standard library, unittest, mypy (through `test_types.py`), git in temporary folders, the parallel test
runner.
