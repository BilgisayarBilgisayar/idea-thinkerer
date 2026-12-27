# The prompts of G6's group check (two parts, side by side)

Written by the conductor on 2026-12-27, and changed the same day after the safety guards were trimmed. G6 is about 6,200 lines of program and 5,000 of
tests in eleven steps (step 114 was taken out again), so the check is split in two (RECIPE 7.2). Each part is one chat with Gemini. They change no code and write to different files, so they can run at the same time.

## For both parts

You check a finished group of steps of "idea thinkerer v2" as the other family (RECIPE 7, 19 and 21.4). The builders and the conductor were Claude.
Folder: `C:\Projects\idea-thinkerer-v2`, branch `v2`. What the group makes is for **apps that v2 builds**, not for v2 itself: "a gate", "a step" and "an
acceptance test" mean those of an app in `projects\<app>\work\<id>\`.

**Read first:** `v2\RECIPE.md` sections 4.2, 6, 7, 19 and 20.4 to 21.5; the top of `v2\steps\G6-brief.md` up to "How the pieces fit"; then for each of your
steps its part of the brief and its report (`v2\steps\<NN>-report.md`: the calls and the doubts first); then the code and its tests. The changes:
`git diff f810dad HEAD -- v2`, or one step at a time with `git log --oneline f810dad..HEAD`. Read in this order: the calls; what touches files, privacy,
the network or money; the rest. Say at the end what you didn't read.

**How strict: read this before the code**

The user decided on 2026-12-27 that far too much had gone into safety guards. Some even stopped ordinary use: a normal Python environment (`.venv`) kept
every build of a strict app from starting, and `you@example.com` in a form failed a step. So the guards were trimmed (the commit "v2: fewer safety guards";
P48 in `PROCESS.md`; SPEC 13, "Runs"). The user is the only one who uses v2, on their own PC, and plays no tricks on it.

*Three protections stay, and count as before:* a strict app's data never leaves the PC; a run never deletes or overwrites a file in a folder of the user's;
a power cut or a lost connection loses no work.

| What you see | What you do |
|---|---|
| It breaks one of the three in ordinary use | must, `safety` |
| Ordinary use gives a wrong result, a crash, a stuck build, a message that misleads, or a rule of SPEC isn't built | must or should, as always |
| **A guard stops or slows ordinary use:** an app that people really build couldn't get through it | must or should, like any other bug. Look for these on purpose |
| It needs an attacker, a run that cheats on purpose, or a file edited by hand in a strange way | at most one line under the nits, without a proposal |
| A guard that was there is gone, and none of the three is broken in ordinary use | nothing: it went on purpose |
| You would feel better with one more check, lock, scan or refusal, but can't say what goes wrong without it in ordinary use | nothing |

*Examples.* The PC loses power between two writes, and the step's work is gone: must. A strict app's `.mat` file lies in a folder that a Gemini run gets: must.
The user edits `GUIDE.md` by hand before the yes, or answers a question two days late: ordinary use. A run makes a test weaker because it can't get it green:
ordinary too, since runs do that by themselves. A run builds a link in order to get at the user's documents: nothing. A build of an app that isn't
strict could read a covered file with a command: accepted, nothing.

**What this does not mean:** it is no reason to read less, to try less, or to be kinder to the code. Read as closely as in G5, and try each must as before. Only
far-fetched cases go. Don't pass over a real bug because it touches privacy or deleting, and don't propose to take out one of the three protections. When you
can't tell whether a case is ordinary, write it down as a should with one sentence on how the user would get there; the conductor decides.

**What to look for**
1. Wrong behaviour against SPEC, the brief or FEATURES; a crash; lost data; a privacy hole.
2. What two steps assume about each other, and what no step has: the group is checked as a whole.
3. A pass that ends halfway (a power cut), a broken or missing file, what Windows and Ubuntu do differently with the same file.
4. Tests that pass although the rule is gone: take rules out one at a time in a throwaway copy in a temp folder. Prefer the rules
   that a build needs every day, and the three protections, at other places than the reports name.
5. **What can go.** The group came out at about 6,200 lines of program against about 3,850 planned, after 666 lines went on 2026-12-27. Name code, rules and tests that no ordinary use needs
   (RECIPE 21.4), and code that is there twice. That is a should, with the lines it would save.
6. A mistake that is in the brief itself counts as well: say so.

**Findings:** as RECIPE 7.1 says: **must** (tag `safety` where it concerns data, privacy, security or what can't be undone), **should**, **nit**, each with file
and line. **A must names its case from ordinary use** (RECIPE 21.4 and the table above): what the user does, a mistake a run makes by itself, text from the internet
that a run reads, or a power cut. Try each must on a made-up folder before you write it
down. Don't restyle or re-plan what works. No points for guesses: what you couldn't show goes under "Not verified".

**Rules:** change no code, test, manifest, brief or log. Write only your own check file. No commit. Never open `C:\Projects\_claude\ideas`, `projects`, `state`,
`logs` or `projects.toml`, `C:\Projects\v2-data`, any `.mat` or `.gcf` file you didn't make up yourself, or the real `.claude` folder. Don't run `v2\checks\real_check.py`. Tests: `python v2/tests/run_all.py 12`
(about a minute and a half; its own last line and exit code count, never a pipe's). Made-up apps in temp folders only. A small bash script of yours may
run in Ubuntu on made-up files, to see what a link or a sandbox does.

**Your file has:** scope and summary (how many must, should, nit); a table with must, should and nit for **each step** (a trial needs it: X3 in `PROCESS.md`; don't look
up which half a step was in before you're done); a ruling on each doubt below and in the reports (accepted, should, must, or for a later step); the findings;
"Checked and found right"; "Not verified"; and at the end `## Questions for the user` with only what is the user's to decide (RECIPE 20.6), each with your
advice, or "none".

## Part A: what a run may touch, and what judges it

- **Steps:** 113, 123, 117, 118, and the trimming of the guards itself. **File:** `v2\steps\G6-check-A.md`.
- **Code:** `flows\gates.py`, `starts.py`, `acceptance.py`, `group_checks.py`; what changed in `flows\reads.py`, `form.py`, `needs.py`, `approval.py`, `checks.py`, `briefs.py`,
  `store\plans.py` (step 113's part), `store\files.py`, `store\journal.py`, `engine\agy.py`, `patterns.py`, `queue.py`, `phases.py`; the prompts `execute_trial.md`, `group_check.md`,
  `group_fix.md`, `fix_check.md`, `settle_calls.md`; and their tests.
- **Order:** the trimming, 118 (the put-back), 117 (the trial's folder, `activate`), then 113, 123, then the rest of 118. Step 114's part of the brief is history.

**First: play an ordinary app through it.** Two made-up apps, one normal and one strict: a Python app with a `.venv` made in Ubuntu, and a web app with `node_modules`.
Each has a form with an email field, a settings key in the browser's storage and a test that writes a small data file. Take them through `reads.guard`, `gates.run_all`,
`acceptance`'s trial and a group fix that fails. What stops them, and is the message one the user can act on? Then once more with a real data file (made up, `x.mat`) in the
strict app's code folder: it has to be refused, for Claude and for Gemini.

**Also yours:** RECIPE 21.5 is new since 2026-12-27 and no one but Claude has read it. Check it as 13.2 says: can it be followed, does it contradict another rule, and could it be taken too far?

**Doubts from the reports and the conductor, a ruling on each:**
1. (the conductor's own change) `reads._made`: a covered file that a commit since the baseline added counts as the build's own, not as the user's data. Can a file of the user's get into such a commit in
   ordinary use? One that the user puts into the app's code folder during the build, say.
2. (the conductor's own change) `reads.data_files` doesn't look into `.venv`, `node_modules` and caches, and follows no link. Does ordinary use put the user's data there?
3. (the conductor's own change) `acceptance._copy` lets Ubuntu copy its links with `tar`, and the tests run at the place of the original. What if Ubuntu isn't running, or a name has spaces or `ü`?
4. (the conductor's own change) 123 and 125: a build run on an existing Android or Windows project gets the build sites of the forms that its plan's Start lines name (`form.of`). A run wrote that plan. Enough,
   since these are the package sites, and localhost for the emulator?
5. 117: `files.unstick` deletes a link that looks like a folder, never what it leads to. Right in every place that uses it?
6. 118: a fix lost to a power cut leaves its changes uncommitted. The next fix takes them for the user's: the gates test them, and the commit leaves them out, so what is committed isn't
   what was tested. Should the snapshot lie on disk, so that the next pass puts a lost run back?
7. 118: a file that the user puts into the app's code folder while a fix runs is deleted when the fix fails; a copy stays in `.tries\`. A file of the user's over 20 MB that git doesn't know is never deleted,
   and not restored when a run changes it. The conductor accepted both, since the folder is the app's own copy.
8. 113, 123: a tool that isn't there reads as the app's failure (`python3 -m mypy` without mypy ends with 1; a missing `gradle` or `dotnet` with 127 in a start). Only the last 64 KB of output are
   counted. `dotnet test` on its newer platform may print another summary.
9. 123: an app that crashes and that Android starts again within 3 seconds could pass.
10. 117: `gate` runs all targets at once, so "one passed for each file" is only a total: a file with two tests hides one with none. One at a time, as the trial does?
11. 117: the throwaway copy has no `.build-cache` and no internet, so an Android or Windows app can't be built there.
12. **Size:** 113 has 604 lines for a module planned at 300, 117 764 for 330, 118 1,046 for 340. What can go? Should reading a check (about 260 lines) and the put-back (about 130, which step 45
    needs too) be modules of their own?

## Part B: from the yes to a proposal to the brief of a group

- **Steps:** 41, 125, 42, 115, 43, 116, 44. **File:** `v2\steps\G6-check-B.md`.
- **Code:** `flows\form.py`, `engine\emulator.py`, `flows\work_runs.py`, `build.py`, `plan.py`, `checks.py`, `guide.py`, `guide_asks.py`, `briefs.py`, `store\plans.py`; what changed in `flows\wishes.py`, `registry.py`,
  `engine\trigger.py`, `engine\queue.py`, `engine\phases.py`, `store\work.py`, `store\runs.py`; the prompts of the plan, the guide book, the brief and the checks; and their tests.
- **Order:** 43 and 116 (the user's yes and what it covers), 115 (what goes to the other family), 125 (what a run is given), then 42, 44, 41.

**First: play three ordinary builds through it,** from the yes to a proposal to the brief of the first group: a small web page, a change to an app that is there already, and a strict app.
Answer one question late, and let one run be cut off by a power cut. Where does the build stand still, ask for the same thing twice, or say something the user can't act on?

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
