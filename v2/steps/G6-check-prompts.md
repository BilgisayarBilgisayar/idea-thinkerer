# The prompts of G6's group check (two parts, side by side)

Written by the conductor on 2026-12-27. G6 is about 6,800 lines of program and 6,000 of tests in twelve steps, so the check is split in two
(RECIPE 7.2). Each part is one chat with Gemini. They change no code and write to different files, so they can run at the same time.

## For both parts

You check a finished group of steps of "idea thinkerer v2" as the other family (RECIPE 7, 19 and 21.4). The builders and the conductor were Claude.
Folder: `C:\Projects\idea-thinkerer-v2`, branch `v2`. What the group makes is for **apps that v2 builds**, not for v2 itself: "a gate", "a step" and "an
acceptance test" mean those of an app in `projects\<app>\work\<id>\`.

**Read first:** `v2\RECIPE.md` sections 4.2, 6, 7, 19 and 20.4 to 21.4; the top of `v2\steps\G6-brief.md` up to "How the pieces fit"; then for each of your
steps its part of the brief and its report (`v2\steps\<NN>-report.md`: the calls and the doubts first); then the code and its tests. The changes:
`git diff f810dad HEAD -- v2`, or one step at a time with `git log --oneline f810dad..HEAD`. Read in this order: the calls; what touches files, privacy,
the network or money; the rest. Say at the end what you didn't read.

**What to look for**
1. Wrong behaviour against SPEC, the brief or FEATURES; a crash; lost data; a privacy hole.
2. What two steps assume about each other, and what no step has: the group is checked as a whole.
3. A pass that ends halfway (a power cut), a broken or missing file, what Windows and Ubuntu do differently with the same file.
4. Tests that pass although the rule is gone: take rules out one at a time in a throwaway copy in a temp folder. Prefer rules about
   privacy, deleting and the user's yes, at other places than the reports name.
5. **What can go.** The group came out at 6,861 lines of program against about 3,850 planned. Name code, rules and tests that no ordinary use needs
   (RECIPE 21.4), and code that is there twice. That is a should, with the lines it would save.
6. A mistake that is in the brief itself counts as well: say so.

**Findings:** as RECIPE 7.1 says: **must** (tag `safety` where it concerns data, privacy, security or what can't be undone), **should**, **nit**, each with file
and line. **A must names a case from ordinary use** (RECIPE 21.4): what the user does, a mistake a run makes by itself, text from the internet that a run reads, or
a power cut. A case that needs an attacker, a run that cheats on purpose or a file edited by hand in a strange way is at most a nit. Three things always count: a
strict app's data leaves the PC, a run deletes or overwrites a file of the user's, work is lost. Try each must on a made-up folder before you write it
down. Don't restyle or re-plan what works. No points for guesses: what you couldn't show goes under "Not verified".

**Rules:** change no code, test, manifest, brief or log. Write only your own check file. No commit. Never open `C:\Projects\_claude\ideas`, `projects`, `state`,
`logs` or `projects.toml`, `C:\Projects\v2-data`, any `.mat` or `.gcf` file, or the real `.claude` folder. Don't run `v2\checks\real_check.py`. Tests: `python v2/tests/run_all.py 12`
(about a minute and a half; its own last line and exit code count, never a pipe's). Made-up apps in temp folders only. A small bash script of yours may
run in Ubuntu on made-up files, to see what a link or a sandbox does.

**Your file has:** scope and summary (how many must, should, nit); a table with must, should and nit for **each step** (a trial needs it: X3 in `PROCESS.md`; don't look
up which half a step was in before you're done); a ruling on each doubt below and in the reports (accepted, should, must, or for a later step); the findings;
"Checked and found right"; "Not verified"; and at the end `## Questions for the user` with only what is the user's to decide (RECIPE 20.6), each with your
advice, or "none".

## Part A: what a run may touch, and what judges it

- **Steps:** 113, 123, 114, 117, 118. **File:** `v2\steps\G6-check-A.md`.
- **Code:** `flows\gates.py`, `starts.py`, `stash.py`, `acceptance.py`, `group_checks.py`; what changed in `flows\reads.py`, `needs.py`, `approval.py`, `checks.py`, `briefs.py`,
  `store\plans.py` (step 113's part), `store\files.py`, `store\journal.py`, `engine\queue.py`, `engine\phases.py`; the prompts `execute_trial.md`, `group_check.md`, `group_fix.md`, `fix_check.md`,
  `settle_calls.md`; and their tests.
- **Order:** 114, 118 (the put-back), 117 (the trial's folder, `activate`), then 113, 123, then the rest of 118.

**First: a must the conductor found, tried on a real venv (2026-12-27).** An app's `.venv` made in Ubuntu holds links (`bin/python3` to `/usr/bin/python3`, `lib64`
to `lib`), and `node_modules/.bin` does too. The brief's own example plan runs its tests with `.venv/bin/python`. With such a folder in the app's code:
  1. `reads.guard` refuses every build run of a strict app ("would get data of it, a link, or a folder that can't be looked through"), and every Gemini run of any app;
  2. `acceptance._copy` leaves the links out, so `.venv/bin/python` is missing in the throwaway version: exit code 127, two trials spent, and nobody has run the tests.
  The conductor's proposal: links inside `.venv`, `venv` and `node_modules` that stay in the same folder or lead below `/usr` don't count, and the copy makes the same links in
  Ubuntu. Is that safe for a strict app? How does the program learn where such a link leads, since Windows can't open it? What else in v2 trips over these links?

**Doubts from the reports and the conductor, a ruling on each:**
1. (safety; the conductor's own change) 114, `stash._in_history`: a strict app whose code folder's history ever held a covered file gets no run with commands, since `git show` still has it.
   Right for `work\requests` (the code as a whole) and for the copy? What does the user do then?
2. (safety; the conductor's own changes) 117: `files.unstick` deletes a link that looks like a folder, never what it leads to; `reads.CODE` makes `.trial\code` a code folder for the guard and the deny rules.
3. (safety, accepted by the conductor) 114: a command that outlives a killed pass runs on beside files that were put back; it has no internet and its output goes nowhere.
4. (safety, accepted by the conductor) 118: a file that the user puts into the app's code folder while a fix runs is deleted when the fix fails; a copy stays in `.tries\`.
5. 118: a fix lost to a power cut leaves its changes uncommitted. The next fix takes them for the user's: the gates test them, and the commit leaves them out, so what is committed isn't
   what was tested. Should the snapshot lie on disk, so that the next pass puts a lost run back?
6. 118: `_covered` can raise inside `_put_back` when the rules can't be read at that moment: the code then stays half-taken.
7. 118 and 45: a plan without a test command (v1's plans) fails the gate every time, so every fix is put back and a must ends as "failed twice".
8. 118: a file of the user's over 20 MB that git doesn't know is never deleted, and not restored when a run changes it.
9. 113: the privacy gate counts reserved example addresses (`you@example.com`), so an ordinary app with an email field fails. The conductor's advice: `example.com`, `.org`, `.net` and the names under
   `.example`, `.test` and `.invalid` don't count. (The sealed test of 113 has an `example.org` address in line 173.)
10. 113, 123: a tool that isn't there reads as the app's failure (`python3 -m mypy` without mypy ends with 1; a missing `gradle` or `dotnet` with 127 in a start). Only the last 64 KB of output are
    counted. `dotnet test` on its newer platform may print another summary.
11. 123: a build run on an existing Android or Windows project is taken for a page, so it gets no build sites. May the plan's Start lines, which a run wrote, open them? The conductor's advice: yes
    for the sites under "packages"; localhost for the emulator only once the guide book is approved.
12. 123: an app that crashes and that Android starts again within 3 seconds could pass.
13. 114: stashed files are numbers, and only `list.json` says which is which. `data/**` moves each file by itself, twice a run: how long for a folder of 50,000 files? A covered file that a build itself makes and
    commits stops every later run.
14. 117: `gate` runs all targets at once, so "one passed for each file" is only a total: a file with two tests hides one with none. One at a time, as the trial does?
15. 117: the throwaway copy has no `.build-cache` and no internet, so an Android or Windows app can't be built there.
16. **Size:** 113 gave 598 lines for a module planned at 300, 114 372 for 200, 117 757 for 330, 118 1,071 for 340. What can go? Should reading a check (about 260 lines) and the put-back (about 130, which step 45
    needs too) be modules of their own?

## Part B: from the yes to a proposal to the brief of a group

- **Steps:** 41, 125, 42, 115, 43, 116, 44. **File:** `v2\steps\G6-check-B.md`.
- **Code:** `flows\form.py`, `engine\emulator.py`, `flows\work_runs.py`, `build.py`, `plan.py`, `checks.py`, `guide.py`, `guide_asks.py`, `briefs.py`, `store\plans.py`; what changed in `flows\wishes.py`, `registry.py`,
  `engine\trigger.py`, `engine\queue.py`, `engine\phases.py`, `store\work.py`, `store\runs.py`; the prompts of the plan, the guide book, the brief and the checks; and their tests.
- **Order:** 43 and 116 (the user's yes and what it covers), 115 (what goes to the other family), 125 (what a run is given), then 42, 44, 41.

**Doubts from the reports and the conductor, a ruling on each:**
1. (conductor) 116: the guide book can say "This needs your OK: the open internet while it is built", or a site, but the yes to the guide book doesn't change the app's rule, so the build runs without
   it. The conductor's advice: the approval gives exactly what the line names, as an entry of `rules.json` that Take it back removes; a strict app never gets the open internet that way. Is that the user's to decide?
2. (safety, accepted by the conductor) 43: the yes to Gemini's checks of a strict app stays on when the approval fails right after it or is taken back, since it is an action of its own.
3. (safety, settled by the conductor) 125: commands only in Ubuntu's sandbox; the brief had a shell on Windows when `[ubuntu] build_steps` is off.
4. 116: a guide book can be approved still saying "You weren't asked yet: ..." after the user answered that point.
5. 116: `asks` is worked out again when the run ends: when a rule, an owed check or the estimate changed meanwhile, a good guide lacks a line that wasn't there when it started. A reworded line costs a second run.
6. 116: a second guide run that is cut short puts its half over the whole draft of the first.
7. 43: a `GUIDE.md` that the user edits by hand before the yes counts as half-written: it becomes the draft, and a run finishes it.
8. 115: a power cut during a check leaves a half-changed plan, which the next check takes as it is.
9. 115: "Gemini's week is used up" is also said when Gemini is only above its pace line for the week: wrong words for the user.
10. 115: a finished check that adds no questions section but leaves an older one gives no gap.
11. 125: `work_runs.task` asks `builds(ctx)` for each piece of work, and `things` asks `private` for each: how long with 30 works and long conversations? The page asks it too.
12. 125: a part only reads, but `task` calls `state.keep_going`, which writes `keep_going.json` anew. A yes noted late can change the order of two works once. A work whose parts all say None holds its slot as "building".
13. 42: a v1 work with ticked steps and no `PLAN.md` is planned anew, and the prompt doesn't say to keep the ticks. The plan's format asks sections only for steps that aren't ticked, the program for every step.
14. 42: a normal app whose proposal names a strict one is told "the app is strict", and can't have the open internet. `map_format.md` still says that a map that can't be read is thrown away.
15. 42: a complete plan of a run that was cut short at its very end is written again. About 30 sentences of what a plan can lack: will good plans be sent back for nothing?
16. 44: `briefs.family` can differ from what the queue picked a moment before (step 45 has to follow it or refuse).
17. 44: a brief run has no web access, so E85 mostly gives "not known: take the safer reading". Is that what E85 wants?
18. 44: a step that needs something of a group that isn't built yet: the brief run can't mend it, fails twice and waits. A brief that is opened again while `PROGRESS.md` says BLOCKED shows the user a question that isn't theirs.
19. 41: v1's stop script sends `adb emu kill` without naming a device, so an emulator of the user's own in Ubuntu could be the one that stops.
20. **Size:** 41 481 lines for 410 planned, 125 437 for 360, 42 525 for 390, 115 411 for 330, 43 428 for 340, 116 355 for 170, 44 437 for 340. What can go?
