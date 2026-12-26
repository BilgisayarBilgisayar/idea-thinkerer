# Step 36 report: Decide and approve

## Built
- `flows\approval.py` (new, about 670 lines; in `NOT_FLOWS`): `BECOMES`, `becomes`, `approve`, `reject`, `ask_changes`,
  `finish`, `code_folder`. It is a module of its own because `proposal.py` with it would have been far past 750 lines.
  `flows\proposal.py` offers these names as the brief lists them.
- `flows\proposal.py` (about 510 lines): the phase `revise`, a task for each proposal sent back, `finish` last in the
  upkeep, and `finish_approvals` for the start of a pass.
- `flows\registry.py`: `hooks` gives a pass each flow's `finish_approvals`; `approval` in `NOT_FLOWS`.
- `flows\rules.py`: `data_rules` (strict and the data patterns of an app); the reading part of `reply_reads` moved into
  `_known`, with the same behaviour.
- `store\timeline.py`: `copy_idea`. `store\history.py`: `output` (git with `GIT_CFG`, its output as bytes).
- After the step (the conductor's rulings on two safety doubts):
  - A new app whose proposal names a strict app starts strict. `flows\rules.py` has `start_strict`, and `strict_app`
    reads `projects\<app>\rules.json`; a broken one also stops a reply.
  - A yes or a no taken back is an entry in `decisions.json` (`store\ideas.py`: `detect_decisions`).
  - For that approval a strict app is known by its name or title however it is written, also in the idea's
    conversation; and no new app is approved while `projects.toml` can't be read (`flows\approval.py`).
- Prompts: the `Becomes:` line in `proposal_template.md`, `propose.md` asks for it, `revise.md` keeps it.
- Tests: `tests\test_approval.py` (new, 43; 18 of them for the rulings). Two existing tests changed. `test_the_folder` in `test_registry.py` lists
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
- Ruled: a new app whose proposal, inbox line, approval note or idea's conversation names a strict app starts strict.
  `rules.json` is written before anything is copied, `app.json` keeps the names as `strict_from`, and the approval's
  entry says why. A mark without the names still finishes.
- Ruled: for this one look, a name or a title counts as a whole word in any case, with or without backticks, and `_`,
  `-` and a space are the same. Accents are dropped too, and the dotless `i` reads as `i`. `apps_named` keeps its
  backticks rule everywhere else.
- Ruled: while `projects.toml` can't be read, approving a new app is refused before anything is written. A hand-edited
  `APPROVED` keeps its status and is tried again at each pass; a marked approval goes on, since its mark has the names.
  Approving a proposal about an app works as before. The sentence says "I", as the one for `inbox.json` does.
- Ruled: a proposal about an app that isn't strict, naming a strict one, changes nothing: that app has its own switch,
  and what is learned goes to Claude only.
- In that `rules.json`, any `privacy` but `normal` counts as strict, as step 38's brief says for all of them.
- Ruled: a change from `APPROVED` or `REJECTED` back to `PROPOSED` is noted, so a taken-back approval is not the newest
  word after the next pass, and what runs before `finish` notes it first. Both entries are told to the next proposal
  run if the first wasn't learned yet. `finish`'s own way back to `PROPOSED` is noted as seen, so it makes no entry.
- One proposal per name is compared: during a half-done approval it is in two places, and the app's copy counts.
  Without that, a stuck approval would add "back to waiting" at every pass.
- Accepted: an approval carried out from a hand edit, or completed by `finish`, has no Take it back. A hand edit from
  `REVISE` to `APPROVED` before the revision ran is asked again.

## Doubts
- safety: what was attached to the idea, and the answers and suggestions in `wishes.json`, are copied into the new app
  too and aren't looked at, so a strict app named only there doesn't make the new one strict.
- safety: a message written on the idea after the approval has begun (a reply still running, or while it is half done),
  and before the conversation is copied, goes into the new app without being looked at.
- safety: step 42 must build only a proposal whose status is `APPROVED`, and skip an app whose `app.json` has
  `approving`. A process that dies between `item.json` and the status, or a status set back by hand, leaves work under
  a proposal that isn't approved. (For step 42's brief.)
- safety: step 43 must not turn `gemini_checks` on by itself for an app with `strict_from`. (For step 43's brief.)
- The approval of a new app that starts strict is never learned: a strict app's decisions are left out of `learned.md`.
- A strict app whose name or title is an everyday word will make many new apps start private.
- A hand-edited `APPROVED` that waits for `projects.toml` says why only in the log: nothing built so far puts a broken
  `projects.toml` under "Needs you".
- `APPROVED` with no work and no recorded approval goes back to `PROPOSED`. Data brought over from v1 needs its work
  folders or its decisions. (For step 88's brief.)
- A test item (`Origin: test`) is never recorded as a decision, so setting one to `APPROVED` by hand is reverted.
- A reply still pending at approval, or a later message on the idea, is written in the idea's timeline, not the app's.
  (For step 65's brief.)
- An app that was built here and has neither a folder nor a copy gets no code folder for a later change.
- A half-done approval whose original proposal the user deletes stays half done and is logged at every pass.
- The drawings go at approval, as SPEC 3.3 says; step 53 may want the picked one. (For step 53's brief.)

## Caught before green
- My test of the code folder expected an empty `state\making`, but the code removes the folder. The test was wrong; its
  first run caught it.
- On the whole suite, step 35's `test_an_answer_is_never_overwritten` failed: the upkeep now carries out the
  hand-edited `APPROVED` in it, which changed the list's order. That test caught it (see Built).
- Found by reading my own code again, not by a failing test, and each now has one: a hand-set `REVISE` on a name no lock
  can take would have crashed the settle; a revision dying before its settle could lose a note that was in no commit.
- The step's acceptance tests passed on their first run.
- For the rulings: reading the change showed that noting "back to waiting" would repeat at every pass while an approval
  is half done. My first test of `finish`'s way back never reached `finish` (the upkeep's linking set the status
  first), so it would have passed without the guard. Both were seen by reading, and both tests now fail when their guard
  is taken out.

## Not tested
- A real revision run, and whether a real planner fills `Becomes:` sensibly.
- A whole pass (`trigger`) with a revision task and these hooks; the hooks and the phase are tried by themselves.
- Two processes approving at once; the taken name is simulated.
- `code_folder` on a large real repository, long paths, `export-ignore`, or git filters such as LFS, which
  `git archive` runs.
- The history commits of an approval after it is taken back.
- A run on a new app that started strict: no kind of run on a new app exists yet.

## Ideas this opened
- The approve card could say beforehand that the new app will start strict, and why.

## Left undone
- Nothing of step 36. `code_folder` has no caller until step 42, and the buttons come with the web steps, as the brief
  says.

## Tools
Python 3.13 standard library, unittest, mypy (through `test_types.py`), git in temporary folders, the parallel test
runner.
