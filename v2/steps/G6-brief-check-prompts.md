# The prompts of G6's brief check (two parts, side by side)

Written by the conductor on 2026-12-26. Part 1 checks the brief and its acceptance tests (RECIPE 4.2e and 6). Part 2 checks what the brief stands on and nobody of the
other family has read yet: recipe 1.6, G6's split, and a brief fix of step 35. They write to different files, so they can run at the same time.

## For both parts

You are the other family (RECIPE 2) for "idea thinkerer v2". The planner and the conductor were Claude. Folder: `C:\Projects\idea-thinkerer-v2`, branch `v2`.

**Read first:** `v2\RECIPE.md` sections 1 to 8, 20 and 21; `v2\PLAN.md` G6 and G6b; `v2\SPEC.md` 3.2, 3.3, 3.5, 5.3 to 5.5, 5.8, 5.11, 5.14 and 13.

**Weight:** must, should or nit as RECIPE 7.1 says, each with its place and the case that goes wrong. **The case of a must happens in ordinary use:** the user does something they would really do, a
run makes a mistake by itself, a run reads a text from the internet, or the power goes at that moment. There is one user, on their own PC. What needs an attacker, a run that cheats on purpose, or a
file somebody edited by hand in a strange way is a nit, in one line, and nothing is added to the brief for it. Three things are always worth a must: the data under the agreement leaves the PC, a run
deletes or overwrites a file of the user's, work is lost. A claim that safety rests on is tried out or quoted (20.4), yours too:
one from memory is written "not known". What you couldn't show goes under "Not verified".

**Rules:** no program code, and no commit: the conductor commits your work as it is, one commit for each part. Never open `C:\Projects\_claude\ideas`, `projects`, `state`, `logs` or
`projects.toml`, any `.mat` or `.gcf` file, or the real `.claude` folder. Don't run `v2\checks\real_check.py`. Tests: `python v2/tests/run_all.py 12` (about a minute and a half).
Made-up apps in temp folders only, and delete only what you made.

**End your file with `## Questions for the user`:** only what is the user's to decide (RECIPE 3.3 and 20.6: money, privacy, installing, deleting, what can't be undone, a feature nobody
promised, taste), each with your advice, or `none`.

## Part 1: the brief of G6 and its acceptance tests

**You may change** `v2\steps\G6-brief.md` and `v2\tests\acceptance\test_step41.py`, `42`, `43`, `44`, `113` to `118`, `123` and `125`, and nothing else. For each test file you change, put its new
hash into `v2\tests\acceptance\MANIFEST.json` (sha256 of the bytes with `\r\n` read as `\n`); `"sealed": false` stays, the conductor seals. Where SPEC or PLAN should say something else, write it
down as a finding.

**What to do**
1. **Each step against SPEC, PLAN and FEATURES:** every pinned line has a rule and a test; every signature fits how the later steps use it; nothing needs a thing that a later step makes.
2. **The gaps:** where would two builders write different things that don't fit together? Close it in the brief with one sentence. Read the 14 silent questions (RECIPE 8) as questions about
   this step, not as a form that is filled in.
3. **The tests:** does each hold its rule, or would a wrong program pass it? They were tried on a throwaway version before you got them; what that showed stands near the end of the brief. A
   changed test is tried there again by the conductor.
4. **The 21 calls** at the end of the brief: right, or not, and why. Number 6 (the emulator keeps the PC's network) is settled.
5. **Length:** is there a rule nobody needs? Take it out, and say so in your section. A brief that says less is better when nothing goes wrong without it.

**Look hardest at**
- **The order of a build** (`PARTS`): is there a state in which every part says None and nothing goes on, or two wait for each other? Try: a check that is owed, a check that failed twice, a
  question that waits, a plan that lacks something after its last try, a crash between two writes.
- **Does it help the user?** Read it as the person who approved an idea and goes to bed: what do they find in the morning, what are they asked, and could they answer it? Would the app that comes out
  be better for this step? Say which rules bring them nothing.
- **How the twelve fit together:** what one step gives and the next one takes, with the same names and the same shape. The trial found most of its holes there.
- **The files that are moved away and put back** (step 114): a power cut at each moment, and a reply's run at the same time.
- **What starts a build** (steps 125, 43): only the user's approval, and only the user approves the guide book. Could a run's ordinary output count as either?
- **A wrong sealed test** (step 117): can it stop a build for good?
- **v1's data:** a plan, brief, guide or form that v1 wrote goes on where it was, without being asked for the new sections.

**At the end of the brief** add `## Checked by <model> (<date>)`: a line for each change (what was wrong, what stands there now), the calls you agree with by number, "Not verified", and then the
questions for the user.

## Part 2: recipe 1.6, the split of G6, and three small things

**You change nothing.** Your file: `v2\steps\G6-brief-check-2.md`, with findings, "Not verified" and the questions for the user. The conductor carries in what you find.

1. **Recipe 1.6** (`v2\RECIPE.md` section 21; SPEC 5.11's line on it; FEATURES E88; the brief's step 42, rule 4). The user has approved it; it takes effect once you have checked it (13.2). For each of the
   three rules: is it clear, can it be followed, does it contradict another section, and is there a case where it would cost much and bring nothing?
2. **Its programs:** `v2\checks\open_points.py`, `v2\checks\plan_order.py`, `v2\tests\journal_gate.py` and `v2\tests\test_gates_of_g6.py`. What do they miss, and when would they stop good work? For the
   first: write a made-up check file with an open must in an unusual form. For the third: is there a way to write a file the journal follows that it doesn't see?
3. **G6 and G6b in PLAN.md** (`git diff a92dcf7 HEAD -- v2/PLAN.md`): twelve steps and nine now. Is every behaviour of the old eight steps in one of them, is each FEATURES line pinned once, and is
   the table "what each step needs" true?
4. **SPEC as it was changed with the brief** (the last commits on `v2\SPEC.md`: 3.5, 4.2 to 4.4, 5.5, 13): does it still agree with itself and with the recipe?
5. **The brief fix of step 35** (RECIPE 6.3; `git show 69dc11c`): a run about a strict app's idea may not write `learned.md` any more. You proposed it; is the changed test right, and is the hash?
