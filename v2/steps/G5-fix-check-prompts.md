# The prompts of G5's fix check (two parts, side by side)

Written by the conductor on 2026-12-26. The group check found 19 musts, so the other family reads the answers and the fix's diff once
(RECIPE 7.3, 7.4). The fix is about 3,600 new lines, half of them tests, so it is in two parts. They change no code and write to different
files, so they can run at the same time.

## For both parts

You read the fix of group G5 of "idea thinkerer v2" as the other family (RECIPE 7.3 and 7.4). The fixers and the conductor were Claude.
Folder: `C:\Projects\idea-thinkerer-v2`, branch `v2`.

**Read first:** `v2\RECIPE.md` sections 7 and 20.4; the findings of your part and the answers at the end of the same file; then the diff
of your commits; then the code around it where you need it.

**What to do**
1. **For each must and should: accept, or insist.** Try your original case again on a made-up folder, and two cases beside it that
   the fix may have missed (another spelling, another order, a failure halfway, a link, two processes at once). Insist only on a
   **must**, with the case that still goes wrong. A should you're not content with is a note.
2. **For each "not a problem" and each doubt that was settled:** is the reason right?
3. **What the fix itself broke:** the calls that changed, their callers in other files, and what the three parts assume about each other.
4. **The tests:** take five of the fix's rules about privacy or your data out, one at a time, in a throwaway copy in a temp folder. Name each one that
   no test holds. Choose others than the answers name.
5. **New findings** in the fix's own code: must, should or nit, as RECIPE 7.1 says, each with file, line and its case.

There is one round only (7.4). Don't look for more in code that the fix didn't touch, don't restyle, and no points for guesses: what
you couldn't show goes under "Not verified".

**Rules:** change no code, test, manifest, brief or log. Write only your own file. No commit. Never open
`C:\Projects\_claude\ideas`, `projects`, `state`, `logs` or `projects.toml`, any `.mat` or `.gcf` file, or the real `.claude`
folder. Don't run `v2\checks\real_check.py`. Tests: `python v2/tests/run_all.py 12` (about a minute and a half). Made-up apps in temp folders only.

**Your file has:** what you read; a table with accept or insist for each must and should; the rulings on the doubts; new findings;
"Not verified"; and at the end `## Questions for the user` with only what is the user's to decide (RECIPE 20.6), or "none".

## Part 1: approval, rules, privacy, and the steps built beside the group

Your file: `v2\steps\G5-fix-check-1.md`. The findings and answers: `v2\steps\G5-check-B.md`. The diff: `git show 896ba5a`.

Look hardest at:
- **`reads.py`, the last look before a run** (M4, M5, M6): does it still let through every run the flows really make, and is there a folder,
  a link or a rule that it doesn't ask about? `_leads_out` is new and was written by the conductor. It rests on a trial of Claude Code 2.1.337,
  told at the end of the answers.
- **`privacy.py`** (M7, S2, and the conductor's two additions): each write fails in turn, then a second press. Is there an order in which
  an app says "strict" and something looser stays?
- **`approval.py`** (S4): a power cut at each write, then the next pass, another answer, or Take it back. Can what was there before be lost?
- **`claude.py`, `agy.py`** (M3): a stop file at each moment of a run.
- **`migrate\v1.py`** (S6): does any project that is strict in v1 come out as normal?

## Part 2: ideas, taste and learning; the web pages; the recipe; the plan of G6

Your file: `v2\steps\G5-fix-check-2.md`. The findings and answers: `v2\steps\G5-check-A.md` and `v2\steps\G5-check-C.md`. The diffs: `git show a6c6522` (part A) and
`git show 9439d08` (part C).

Look hardest at:
- **What names a strict app** (A: M1, M4, M8, S1): each place where a title, a line, a note or a decision leaves for a prompt, a
  notification or a file that every run reads. Is there one more?
- **The journal's lock** (A: M5, M7): the order of the locks in every settle; can two of them wait for each other?
- **`proposal.note_decisions`** (A: M2): is there a way in which a word of yours is taken for a run's, or a run's for yours? The approval that part B
  finishes after a power cut meets this rule; the conductor tried that at five places (told at the end of the answers).
- **One question of the conductor's:** a run about a strict idea isn't asked to write into `learned.md` any more, but it still may, because step 35's sealed test
  names the file. Should the permission go too, and the test change with it?
- **`dom.ts`, `app.ts`, `stage.ts`** (C: M1 to M3): words you typed must never be lost, and never written over somebody's newer ones. Try it in real Edge.
  Known and accepted, say if you disagree: no `select multiple` without its own guard; `static\` itself may be a link; "changed while you were writing"
  can be said once too often; after a save whose page can't be fetched, pressing again sends the same message twice.

Then two texts, read against each other (no code):
- **Recipe 1.5** (`git show b4d8c32`: one rule added to 20.4, with its lines in SPEC 5.11 and FEATURES E85) **and 1.6** (section 21: three rules, with SPEC 5.11, FEATURES E88 and
  PLAN's step 42). The user has approved both. For each rule: is it clear, can it be
  followed, does it contradict another section, and is there a case where it would cost much and bring nothing (13.2)?
- **G6's split** (`git show a92dcf7`): `v2\PLAN.md` cuts G6 into eighteen steps in two groups, so that no step is over about 400 lines. Is every behaviour of
  FEATURES that stood in G6 still in a step? Does any step need something that is built later? Is one of them still too big?
  Which steps have the reading program of trial X3 stands in `v2\steps\PROCESS.md`, "X3": is the choice fair?
