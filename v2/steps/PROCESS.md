# The process log

Kept by the conductor beside the catch log (`CATCHES.md`). The catch log records mistakes in the work; this file records
how the **process itself** behaved: what the recipe didn't cover, what each part of it earns, every time the user was
needed, and what each step cost.

**The user's decision (2026-12-20):** nothing in the pipeline is dropped until v2 is complete, so every part keeps
running and its worth can be measured. The cost of building v2 isn't the benchmark, but it is tracked. The app keeps the
same log for every app it builds (proposed for recipe 1.2, `RECIPE.md` section 18). Whenever the user was needed and a
program or a run could have done it instead, that is a candidate for automation, weighed by how often it happens and how
much it matters. The pipeline is expected to change as more apps are built.

Each group check reads this file with the catch log. The conductor's summary every few groups covers both (RECIPE 10).

---

## 1. Gaps: what the recipe didn't cover

Each line is a decision the conductor had to make without a rule. **Seen** counts how often, across groups. **Weight**
is how much a wrong decision would cost: *high* (lost work, a wrong result kept, or a stalled build), *medium* (wasted
quota or a wasted try), *low* (friction).

| # | Date | Where | What happened | What the conductor did | Seen | Weight | Could a program handle it? |
|---|---|---|---|---|---|---|---|
| P1 | 2026-12-20 | step 16 | The conductor's full-suite run failed in G2 code (a Windows lock race), not in the step's work. RECIPE 4.4 would have thrown away good work and charged the builder a try | Kept the step's work (saved as a patch first), gave the one Opus try the old code to fix with a test | 1 | high | Yes: if the failing test's files and what it calls aren't in the step's diff, the failure is old code's. Proposed rule 18.4a |
| P2 | 2026-12-20 | step 24 | The internet dropped mid-step; the builder died with half its work on disk | Resumed the same builder (its context intact) once the user said "continue"; not counted as a try | 1 | medium | Yes: resume automatically when the connection is back (the app's next pass already recovers lost runs). Proposed 18.4b |
| P3 | 2026-12-20 | step 29 | A brief fix needs the other family's check (6.3), but nothing says whether the build waits for it | Didn't wait: the check went into the G3 group check prompt | 1 | medium | Yes: treat it as an owed check (7.5). Proposed 18.4c |
| P4 | 2026-12-20 | step 24 | The builder returned with its own full-suite run still going in the background; the conductor's gate run could have collided with it | Waited for the process to end before running the gates; later builders were told to leave nothing running | 1 | medium | Yes: the conductor checks that the run left no process before its gates (in the app, `kill_tree`). Proposed 18.4d |
| P5 | 2026-12-20 | step 26 | A builder reported "the privacy test skipped"; only the conductor's skip count raised it. It was a second symlink test, misnamed | Listed the skipped tests by name to check | 1 | high (a gate that skips protects nothing) | Yes: gates never skip in the conductor's run, and skipped tests are listed by name against the expected ones. Proposed 18.4e |
| P6 | 2026-12-20 | every step | `v2\local.toml` isn't in the worktree, so `test_privacy`'s deny list is empty: it wouldn't catch the user's name | The conductor's own diff scan added the name and email address | every step | high | Yes: the privacy gate fails when its deny list is empty where the conductor runs. Proposed 18.4f |
| P7 | 2026-12-20 | step 29 | An acceptance test could never pass (two of its lines contradicted each other); both families had agreed on it | RECIPE 6.3: planner fix, manifest resealed | 1 | medium | Partly: an acceptance test run against nothing must fail for a stated reason; a cheap check before sealing is that each test's asserts don't contradict one another, which needs a model. Watch for a second case |
| P8 | 2026-12-20 | every step | Builders' reports say what passed in the end, not what failed along the way, so the acceptance tests' and unit tests' catches before a builder returns aren't counted | – | every step | medium (the parts' worth in section 2 is under-counted) | Yes: the report lists every failure seen before green. Proposed 18.4g |
| P10 | 2026-12-20 | after step 30 | Gemini committed its group check while the conductor was committing other work; the conductor's next push took Gemini's commit to GitHub before Claude had reviewed it (RECIPE 12) | Reviewed it afterwards: it touched only `G3-check.md` | 1 | medium (an unreviewed commit is public at once) | Yes: before a push, the conductor lists commits by other agents (`Agent: Antigravity`) since the last push and holds the push until each is reviewed |
| P11 | 2026-12-20 | steps 21–28 | Builders flagged doubts in their reports (the slot rule before "Do it now", an unquoted hook command, the environment timer, the settle crash). The recipe has no path to act on them mid-group, so they waited for the group check, where 4 of its 7 musts were exactly these, after later steps had been built on them | Passed them to the group check | 4 | medium (a later fix touches more code) | Partly: a builder's flagged doubt could go to the planner at once for a quick yes/no, as a wrong acceptance test does (6.3). Watch whether later groups repeat it |
| P12 | 2026-12-20 | step 29 | The other family's check of a brief fix found a way to fool it. RECIPE 6.3 allows "at most one brief-fix round per step"; it doesn't say whether tightening a fix after its check is a second round | Treated as part of the same round (the check's finding is applied) | 1 | low | Clarify 6.3 |
| P13 | 2026-12-20 | G3 group fix | To fix S11, the fixer ran harmless commands in the PC's real PowerShell (nothing registered) and found a better fix than the check proposed, which no fake could have shown. The recipe forbids tests from touching the PC but says nothing about a run probing it by hand | Allowed it after the fact; confirmed no task or shortcut changed | 1 | medium (useful, but a run on the real PC is outside the sandbox) | Partly: a list of read-only probes a run may make (in the app, inside the sandbox only). Watch for a second case |
| P14 | 2026-12-20 | after the group fix | RECIPE 4.2 makes the next brief wait for the fix check, and Gemini is started by hand, so Claude's work stops until the user can start Gemini | Followed the recipe | 1 | low now (the user is here); high in the app overnight | In the app, yes: the runner starts the check. For v2 now, no |
| P9 | 2026-12-20 | every step | The conductor can't see the quota used (window %), so RECIPE 4.6's estimate-against-actual can't be kept for v2's own build | Recorded tokens and minutes per step (section 4); the user then allowed reading `state\usage.json`, read at each step boundary from now on | every step | low now (high in the app, where 4.6 stops a build) | Yes: done by hand from now on; in the app the runner records it (E20) |
| P15 | 2026-12-25 | between groups | The models moved from 5.5 to 5.6 during the build. The records say only "opus" and "sonnet", so nothing shows which version built or checked what | Noted by hand here: G1 to G3 were built with 5.5, the work of 2026-12-25 with Opus 5.6 | 1 | medium (costs and each family's record mix two models) | Yes: the record keeps the model that really answered (E67). Proposed 19.4 |
| P16 | 2026-12-25 | the plan | Nothing real ran in v2 before the switch: every test uses a fake Claude, Gemini and Ubuntu | One real Haiku run by hand through `claude.run` (it finished, its gate refused one write, about $0.0009) | 1 | high (a wrong idea of the real programs would have shown only at the switch) | Partly: a script the conductor starts. Proposed 19.1 |
| P17 | 2026-12-25 | the estimate | PLAN's cost left out the fixes after each group check | Added them, at a third of the steps (G3's share), to be worked out again after each group | 1 | medium | Yes: E69. Proposed 19.3 |
| P18 | 2026-12-25 | the privacy check | Its word list was empty in this worktree (P6). With the list filled in, the first run raised a false alarm: the account name is also part of an English word | `v2\local.toml` made on this PC, with the name after a separator (`\`, `/`, a space, a quote) | 1 | low | Partly: G4's change to the gate can add the separators itself |
| P19 | 2026-12-25 | the check before G4 | The check called its GitHub design "verified against the documentation", but a page it relied on says the opposite about one part | The conductor read the pages itself and changed the design | 1 | medium (it would have shown only in G15) | Partly: a claim about an outside program names its page and quotes the sentence, so that a program can look the sentence up. Watch for a second case |
| P20 | 2026-12-25 | G4's brief | The conductor wrote the acceptance tests against code that doesn't exist yet, so nothing showed whether they can pass (P7 was such a test) | Tried all four files against a small throwaway version in its own scratch folder; the builders don't see it. It found 1 name that doesn't exist in both the brief and the tests, 1 lookup that could never work and 1 untrue sentence (CATCHES) | 2 (P7) | high (a guard that holds nothing, with green tests) | Yes, in part: a run writes the throwaway version, a program runs the tests on it. Proposed for the next recipe version: before the brief check, every acceptance test has passed once on a throwaway version |
| P21 | 2026-12-25 | G4's brief | The manifest is sealed as a whole, so it had to be opened for all groups each time a new brief adds its tests | An entry can carry `"sealed": false` until its brief check is reviewed; a step report on an unsealed file fails the gate | every group | medium (an earlier group's test could be changed unseen meanwhile) | Yes: done, in `test_acceptance_manifest.py` |
| P22 | 2026-12-25 | G4's brief | Reading every document and about a dozen modules whole filled the conductor's context before anything was written, and it was compacted; the user asked what had happened | Since then: only the signatures and sections needed, and every part saved to a file as soon as it is written | 1 | medium (time and quota; nothing was lost) | Partly: a brief's own reading list with line ranges, as the steps have. Watch for a second case |
| P23 | 2026-12-25 | G4's brief check | The checker changed 4 acceptance files and said itself that they were only read, not run | The conductor ran them on its throwaway version again: 79 pass; 2 gaps in the brief closed | 1 | medium | Yes: the same trial as P20, after the check too |
| P24 | 2026-12-25 | G4's brief check | The checker's 2 questions for the user stood only in its chat answer, which the conductor can't see, because the conductor's prompt asked for them there. The committed file mentioned one of them, and the conductor settled it without telling the user | The user pasted the answer and decided. From now on a check prompt asks for a section "Questions for the user" in the committed file, and the conductor passes each one on | 1 | medium (a decision that is the user's gets lost) | Yes: a check without that section (or `none` in it) fails, as with a step report. Proposed for the next recipe version |
| P25 | 2026-12-25 | G4's group check | Three safety faults (two musts, and the depth of relative rules) came from remembering how Claude Code reads a deny rule; its documentation answers all three | The conductor and the fixer read the page and quoted it in the answers | 1 (P19 is close) | high (a strict app's data could be read) | Partly: the brief quotes the sentence with its page and day. RECIPE 20.4 (draft) |
| P26 | 2026-12-25 | after the group check | Of its 18 musts and shoulds, 4 had been known since the steps were built (builders' doubts, the conductor's own reading) and waited for it, as 18.4 says; none was about safety | Kept: they were fixed in one go with the others | 2 (P11) | low (nothing was built on them meanwhile) | No change proposed |
| P27 | 2026-12-25 | G4's group fix | The fixer's safety doubts came after its fix. Two were real (relative rules at any depth; links in the copy), one wasn't (links made in Ubuntu) | The conductor settled them from the documentation and with a small test before part 2, and part 2 fixes the two | 1 | medium | Partly: 19.2's rule for doubts about safety holds for a fixer's answers too. Watch for a second case |
| P28 | 2026-12-26 | after G4's fix check | The check insisted on two safety musts and left three questions, and nothing told the user or the next session: the competition was talked over for a day while G4 counted as closed | The conductor of the competition found it when it looked for the questions, and fixed both first | 2 (section 3, 2026-12-25: open findings) | high (a safety fault left open) | Yes: when a session starts, a program lists every check with a must or a question that has no answer. **The user's yes: 2026-12-26** (RECIPE 21.1); its program is written before G6's brief |
| P29 | 2026-12-26 | the gates | The full suite takes two and a half minutes, and its last lines can hide whether it passed | Each test file in a process of its own, six at a time: 38 seconds, and the number of tests compared with what the loader finds | 1 | low | Yes: done with G5's brief, `v2\tests\run_all.py`; a part that is lost makes it fail |
| P30 | 2026-12-26 | the plan for 5.14 | Learning from chats was planned as a run that reads chat excerpts, and Claude and Gemini both added guards to it. Neither asked where the user's Gemini chats are (on the web, not on the PC), or looked at what Claude Code keeps by itself | The user asked for notes instead. Claude Code's notes were there already, so the run, the excerpt and most guards went | 2 (P25: not looked up) | medium (a part that is hard to keep private, built for chats that aren't there) | Partly: before a part is planned that reads something, look at one real place where it is, and ask the user how they use it. Watch for another case |
| P31 | 2026-12-26 | the plan for 5.14 | Two parts were planned in a step before the one that builds what they need (drawings before the picture program; the pretend user's look at a finished app before the final check), and Gemini's check of the plan moved one of them there | Writing the brief step by step, with v1's code and v2's functions open, showed both at once | 1 (P22: a step's order) | low (moved on paper) | Partly: when a plan is changed, list for each new part which function it calls and which step makes that function. Watch for another case |
| P32 | 2026-12-26 | 20.5, the first time | Acceptance tests tried on a throwaway version before the brief check (P23) | All ten files of G5 pass there together. The trial found 9 things in the brief or its tests before anyone read them: a step's test that the next step would have broken, a copy that isn't repeatable after a crash, Take it back refusing an approval, a hold that also stopped what the user asked for, a timeline field that takes only a path, `privacy: strict` from a message doing half of the switch, an engine module that would have imported a flow, two old tests that patch a moved name, and a reply that could start without the checks | 1 (P23) | high (each would have cost a builder's try or a finding of the group check) | Yes: 20.5 earns its place so far. Written by the conductor's model, not the fast one, so what it costs with the fast one isn't known yet |
| P33 | 2026-12-26 | 4.2, "Groups are built one at a time" | The user asked which groups can be built side by side. The plan doesn't say what a step needs from another, so it had to be worked out by hand: only the phone block (81, 82), the map (49) and reading v1 (83) need nothing that isn't built | The user started a second chat for these four steps, in a folder and branch of its own (`v2-side`), with one brief and one check for all four. An exception for this once; the recipe isn't changed. The same day a third chat started (`v2-web`: 62, 72, 77, 78), since the web steps need only what is built and step 49 | 1 | low | Partly: a step's row in the plan could name what it needs. Watch what the merge costs before proposing it. **The first merge** (`v2-side`, 2026-12-26): three files clashed, each a list both sides had added to; about 10 minutes of the conductor's, most of it for the plan and log changes, and no test failed. **The second** (`v2-web`, the same day): one clash, one line; about 5 minutes, most of it for the plan and log changes, since the other chat had written down each of them, and no test failed. After G5, G6 can go beside steps 55, 58 and 60 |
| P34 | 2026-12-26 | G5's brief check | The checker wrote what a Python function refuses, without a source or a try, and it was wrong for the case that matters (a link that stays inside the folder). 20.4 asks for the page and the sentence only for outside programs | The conductor tried it with a five-line script, changed the brief and added a test | 3 (P19, P25) | high (a strict app's data under another name) | Partly: a claim that a safety rule rests on is tried or quoted, whoever makes it, also about Python. The user said yes on 2026-12-26: RECIPE 20.4, version 1.5 |
| P35 | 2026-12-26 | after G5's brief check | The user had to look at each chat to see whether it was done | A hook on this PC shows a Windows notification when a chat is done or needs the user (outside the repository) | 1 | low | Yes: done |
| P36 | 2026-12-26 | X1 | The trial's row named what is compared, but not from which difference on the recipe would change, as RECIPE 20.2 asks | Judged as "can't tell"; X3's numbers are written down before its first step | 1 | low (a trial that can't be decided) | Yes: a trial without a number in "what would change the recipe" doesn't start |
| P37 | 2026-12-26 | G5's group fix | The 5-hour window stood at 90% when the fix was to start, with 36 minutes to go | The conductor waited for the reset with a timer and did the logs and trial X1 meanwhile, so that no fixer is cut off halfway | 1 | low | Yes: the app does it already (`decide.py`) |
| P38 | 2026-12-26 | G6's split | Step 46 was to build "audits catch-up", which needs a module of steps 58 and 59, two groups later | Moved to step 59, where it joins the build as a phase | 2 (P31) | medium (a step that can't be finished) | Yes, proposed for the next recipe version: a plan's step names the modules it needs, and a program checks that an earlier step makes each. **The user's yes: 2026-12-26** (RECIPE 21.2); its program is written before G6's brief |
| P39 | 2026-12-26 | G5's group fix | A test failed once in a full run. The conductor called it unsteady, found a likely cause (a busy PC) and fixed that; the fix passed every try, and the next full run failed in the same place | Recorded the values, found the real cause in the page's styles, and made the failure happen on purpose, before and after the fix | 1 (an unsteady test of step 111 is close) | medium (a wrong fix looks like a right one) | Half: a program can list each test that failed once and passed later. The rule would be for whoever fixes it: an unsteady failure counts as explained only when it can be made to happen |
| P40 | 2026-12-26 | G5's group check | Two musts and three relatives were one mistake: a run's settle wrote a file the journal follows without the journal's lock. Three more were another: a text left for a prompt or a notification without being asked whether it names a strict app | One function for the second (`learn.strict_said`), and the lock in every settle | 2 (G2's musts had locks too) | high (safety, and later flows can do it again) | Yes, both: while the tests run, a write to a file the journal follows without its lock fails; and every thing that Needs you or a notification shows says where its `private` comes from. **The user's yes: 2026-12-26** (RECIPE 21.3); its program is written before G6's brief |
| P41 | 2026-12-26 | before the push | A commit of Gemini's held two jobs, a fix check and a design check. Its findings were answered, and its own edits to SPEC, PLAN and RECIPE were taken as reviewed too. They weren't, for a day, and G5 was built meanwhile | The conductor listed Gemini's unpushed commits (18.4h), found a review for four of five, and read the fifth's edits: one point open (`G4-check.md`) | 2 (P10) | medium (one line goes against the Strict switch; nothing is built from it yet) | Yes: a program lists each commit with `Agent: Antigravity` that no "Reviewed by Claude" section names. Not proposed to the user yet |
| P42 | 2026-12-26 | the fix of G5's fix check | A fixer cleaned up after itself with `rm -rf` on the session's scratch folder, which the conductor used too: the drafts of G6's brief, eight test files and a throwaway checkout were gone | All of it was rebuilt within minutes from the commands in the session's own transcript, and the commit was still in git | 1 | medium (hours of work, saved by luck) | Yes, by the prompt: every agent gets a folder of its own to write scratch files in, and is told to delete nothing outside it. In the app each run has its own folder already |
| P43 | 2026-12-26 | 7.1, what a must is | The user asked why so much goes into safety, since they are the only user and wouldn't do such odd things. Much of it is about runs that work alone, but some guarded against cases that need an attacker, a run that cheats on purpose, or files edited by hand in a strange way: a network of its own for the emulator, for one | The conductor closed only what would stop a builder, go wrong in ordinary use or lose files, and left the rest out. The emulator's network went | 1 | medium (cost: rules, tests and checks nobody needs) | Yes, by a rule: a must names a case from ordinary use: what the user does, a mistake a run makes by itself, text from the internet that a run reads, or a power cut. Anything else is at most a nit. Guarded always: the sensor data stays on the PC, the user's files, no lost work. In the prompts of G6's brief check already. **The user's yes: 2026-12-27** (RECIPE 21.4, E89): "this app won't be getting any attacks and will be used by me only"; what the conductor finds necessary may still be done |
| P44 | 2026-12-27 | the cost of the way itself | The user asked how much is left and then why it takes so long, since v1's code was to be used and nothing bloated. Counted: v2 has 17,280 lines of code without comments (all of v1: 16,318) with about 40% done, 46,891 lines of tests (v1: 11,083), and briefs, plans and reports of about 350,000 words. By a rough estimate less than half of the quota goes into building the steps. 102 of the 253 lines in CATCHES are about safety | A lighter way, tried on G6b (X4). Step 87, the way back to v1, was dropped | 1 | high (quota, and the user's time) | Yes: sizes and quota against the plan are worked out by a program after each group and shown to the user, so that they needn't ask |
| P45 | 2026-12-27 | the conductor's own test run | The full run ended in `tail`, whose exit code is always 0, and the conductor took that for the suite's: it told the user "green" while 9 of 169 parts had failed (false alarms of its own new gate, as it turned out) | It read the suite's last line, said so, mended the gate and ran everything again before the commit | 1 | high (a wrong "green" can be committed) | Yes: `run_all.py`'s own exit code and its last line count, never a pipe's. In the app the runner reads the exit code itself (5.2) |
| P46 | 2026-12-27 | a builder at night | Step 116's builder had finished and wanted to delete its own scratch files with a loop of `rm`: that asks for the user's permission, and the user was asleep. It hung from 04:40 to 07:14, with 58% of that 5-hour window unused | The wake-up set for the window's reset found it. The conductor stopped the builder, corrected two lines of its report by hand and ran the checks itself; the scratch files stay | 1 | medium (2.5 hours of the night) | Yes, by the prompt: a builder deletes nothing by a command, not even its own scratch files. In the app a run can't ask at all: what isn't allowed is refused and the run goes on |
| P47 | 2026-12-27 | the size of a step | G6's brief says a step that goes over 400 lines of program stops at the first whole part that is green. The conductor's prompt for the builders said only "if you go well over it, say why", so nobody stopped: 11 of 12 steps went over 400, and the group came out at 6,861 lines against about 3,850 planned (+78%; the worst: 118 with 1,121, 117 with 899, 113 with 725) | The conductor counted after the last step; it had seen each step's size as it came and only logged it | 1 | medium (quota, and more code for the check and for every later reader) | Yes, for G6b: the prompt takes the brief's own words, and X4's limit (a quarter over the planned lines: stop, cut down or split) is checked by the conductor's script before a step is taken |
| P48 | 2026-12-27 | what the guards cost | The user, after G6: far too much went into safety guards, and some can break the app while they protect from what never happens in ordinary use. True: an ordinary Python environment stopped every build of a strict app and every Gemini run; `you@example.com` in a form failed a step; a data file made by a test stopped all later runs. Each guard had passed its own tests, since no test had an ordinary app in it | All guards sorted into three (keep, only note, take out) and shown to the user, then done: `flows\stash.py` gone, `reads.py` from 964 to 736 lines, about 670 lines of program and 1,100 of tests fewer in all | 2 (P43: the rule came, but what was built stayed) | high (the app wouldn't have run; quota) | Yes, by the prompts: a check also looks for guards that stop ordinary use, and such a guard is a finding like any other. And a made-up but ordinary app (`support.python_environment`) goes through every guard in the tests |
| P49 | 2026-12-27 | the order of the plan | The user turned the order round: first the few steps that let v2 build an app by itself, then two real apps, and what breaks there says what comes next. G6b is cut up by that, and X4 was to be judged on all nine of its steps | A trial fixed to a group that no longer exists as one | X4 goes on step by step: the planned share of a window and the week's share are written down for 45 and 126 first, and added up. Its last look by Gemini comes when the first app is built | 1 | low |
| P50 | 2026-12-27 | the check of the short brief | Gemini changed the acceptance tests of step 45, and the throwaway version they would have run on was gone: it lay in the scratch folder of the chat before | Read, sealed and given to the builder, who runs them first. All passed as they were | 2 (P23) | low | Yes: the throwaway version stays, outside the repository, until the check is reviewed (20.5 says so) |
| P51 | 2026-12-27 | the real check R2 | The conductor took `v2-data\` for a new folder, though its own look had just shown that it exists (it is the copy of the user's data from step 03): one line in the copied idea box and an empty commit in two of its histories | Taken back after a look at each, compared byte for byte, and the user told. R2 has a folder of its own outside the repository | 1 | medium (it could have been the real data) | Yes: whatever makes a data folder refuses one that is there already |
| P52 | 2026-12-27 | the real check R2 | v2's first questions: four of seven had one possible answer (free, nothing to install, nothing sent, no internet), since these kinds are always asked. And it fixed the level the game starts on before the user had said which levels there are | The conductor put the four into one line to confirm. The user answered all seven in one message, and asked what one of the conductor's sentences meant | 1 | medium (the user's time, for every app) | Yes: points of the kinds that are always asked, with one answer all guesses share, become one line to confirm; a point that hangs on an open one waits for it. For the choice after the first app |
| P53 | 2026-12-27 | the real check R2 | v2's first plan for a game that was approved as one file, 4 steps and about 30% of a window had 13 steps, about 69%, a server and a program to install. v2's own instructions asked for all of it: a page always meant a server, the use log needs one, and design steps were planned that nothing can carry out yet, so the build would never have ended. v2's check of the plan saw only the order of the steps | The conductor read the plan beside the approved proposal before letting v2 go on. A page can be one file now (plan, start check, report), no Look steps until step 54, and the planner is told to stay near the size the user approved | 1 | high (the user's quota, and an app they hadn't asked for) | Yes: a program could compare a plan with its proposal: the steps, their cost, and a program to install. For the choice after the first app |
| P54 | 2026-12-27 | the real check R2 | The guide book ends with "Open questions for you", and v2 has no place for the answers: the approval takes only a yes, and a wish for a change waits for step 51 | The conductor asks them in the chat with the approval and writes the answers under "Notes for the next run", which every brief and step reads | 1 | medium (an answer that reaches nobody) | Yes: these questions become questions of the work, as the plan check's are, so the build waits for the answers. For the choice after the first app |
| P55 | 2026-12-27 | the real check R2 | What went well: Claude's check of Gemini's plan (2 minutes, 1% of a window) found 13 faults before a line was written, among them a page that crashes where the browser blocks storage, arrow keys that did nothing on a fresh page, and a test helper that three steps needed and none made | — | — | — | No: keep the check of the plan by the other family, also for a small app |
| P56 | 2026-12-27 | the real check R2 | The user was given the guide book (14 KB of text) to approve. They had taken it for the builder's book, and expected "a rough plan like from the idea.png": the idea page of `v2\guide\pictures`, with a rough map, what it is, what to know before deciding, and the decision | The conductor drew that page for the game: the map, a rough picture of the screen, four points, the five steps, three questions | 1 | high (a yes to a text nobody reads is no yes) | Yes: what the user approves before the build is one short page like that, made from the plan and the map; the whole guide book is folded away under it and stays the builder's. For the pages (G9), and for the chat until then |
| P57 | 2026-12-27 | the real check R2 | **v2 built its first app by itself**: brief 16:55, five steps from 17:26 to 17:34, each at its first try, 52 tests, 5,391 lines with the tests; the report was there at once. The game opens from disk in Chrome and does what was promised (the conductor's script played it: marks, the computer's pause, keyboard, scores, reset, blocked storage; pictures at 320, 360 and 560 px, light and dark) | — | — | — | No: this is the lighter way at work |
| P58 | 2026-12-27 | the real check R2 | Where its cost went, at list prices, $12.13 in all: the five steps $3.71, the two trials of the tests $2.71, plans $1.86, brief $1.42, the brief's check $1.15, guide book $0.69, plan check $0.47. The trial builds the whole game once to try the tests, and again after the check changed them | — | — | medium (the trials cost three quarters of the real thing) | For the choice after the first app: a second trial only for the tests the check changed, or the throwaway version kept and only repaired |
| P59 | 2026-12-27 | the real check R2 | Nobody checked the code: a build with one group has no group check, because the final check was to do it, and that is step 47, not built. The report said so first. No run opens a page in a real browser either: Ubuntu has none, and the tests use a made-up one | The conductor opened and played it. It didn't read the code | 1 | high (for the next app) | Yes: until step 47 the last or only group gets its group check too, and a page is opened once in the PC's own browser. For the choice after the first app |
| P60 | 2026-12-27 | the real check R2 | The guide book asked for a yes to about 65% of a window. The steps, trials and brief took 13% of Gemini's window and the checks 4% of Claude's | — | — | low (too high frightens, and the stop at twice the estimate then stops nothing) | Yes: the estimate learns from what runs really cost (`--calibrate` measures it already), for each family's own window |
| P61 | 2026-12-27 | the real check R2 | **The throwaway version** (20.5): the user asked why the whole game was built twice for nothing. The rule says a *small* version; v2's prompt for it asks for all steps of the group and the app's own tests too, and a game of five steps is one group. The second round starts from an empty folder, where it could mend the first. Both rounds found nothing ($2.71, 16 minutes). The rule was in version 1.4, which the user approved as a whole, but the conductor never told them of it by itself, and saw the second round start over and let it run | The user's question | 1 | high (a quarter of the build's cost; and a rule the user doesn't know they agreed to) | Yes: for apps, off. A wrong acceptance test is caught already when its step fails and the builder calls the test wrong (117). To be decided with the user. And a rule that costs a run is told to the user by itself, in a sentence |
| P62 | 2026-12-27 | the quota readings | The user pointed out that Claude's use counts half at the moment: a holiday offer from 2026-12-21 22:00 to 2027-01-04 03:00, our time (press reports; Anthropic's own page not read). Every reading of Claude's window and week in between, G4 to R2 and X4's numbers too, is to be doubled before it is compared with one from outside those days; P60's 4% is about 8%. Tokens and dollars aren't touched | — | 1 | high (estimates learnt from these days would be half of the truth) | Yes: estimates and trials compare tokens or dollars, not percentages; what `--calibrate` learns leaves these days out or doubles them |
| P63 | 2026-12-27 | the real check R2 | The user tried the game: it works, Medium is just right, no copy needed. **Its look gets 4 of 10** (1: a simple text interface, 10: Notion, Duolingo, Netflix); it is close to Watch Companion and v1's home page (they have only seen Watch Companion as it was before any design: its new look was approved in v1 and never built, so it says nothing about v2's design rules). All of the checks looked at mistakes, none at whether it is a pleasure to use. The user's ideas for later: read real lessons on interfaces (Android's own, what sets the best ones apart), and look up how people turn ideas into products, since briefs, audits and small steps were a guess of theirs from how big companies and armies work | — | — | high (what the user sees first) | Yes: with steps 53 and 54 |
| P64 | 2026-12-27 | the way of working itself | The user: briefs, audits and small steps were a rough guess of how big companies work, and the whole system may be wrong, so it needs research as much as the looks do. A first look: Anthropic's "Harness design for long-running apps" (2026-03-24) had one run build an app in 20 minutes for $9 with its main function broken, and a planner, a builder and a critic in 6 hours for $200 with it working. Its planner stays at what the app does, since wrong details up front spread into the code; with a stronger model it dropped the small steps and the check after each, and kept the plan and one critic who uses the app in a browser. For looks: four criteria, a critic shown graded examples, 5 to 15 rounds. One build each, no statistics. Ours: 69% of the game's cost went to what surrounds the steps | Proposed to the user: first the reading and a small test on the same game (one run alone; one run with a critic that plays it), then the small fixes, since some mend parts that may go | — | high | The user, the same day: one build in one go without a critic first, a critic only if they find it wanting; and above all more reading and trials. In a fresh chat, from `v2\trials\WAYS-OF-WORKING.md` |

**Pushing v2 (the user, 2026-12-26):** yes, without the scan for personal data this once; the check of 18.4h was done first.

## 2. What each part earns

What each part of the pipeline caught, per group. A part that catches nothing for many groups is a candidate to drop,
**but only after v2 is complete** (the user, 2026-12-20).

| Part | G3: runs | G3: caught | Notes |
|---|---|---|---|
| Builder's own unit tests and gate runs | 17 steps | not recorded (P8) | one builder caught its own test's encoding mistake (step 24) |
| Acceptance tests, run by the builder | 17 | not recorded (P8); found one wrong acceptance test (step 29) | |
| Conductor's acceptance run (0 skips) | 18 | 0 | every step's acceptance tests passed when the conductor ran them |
| Conductor's full-suite run | 18 | 1 (step 16: the lock race in G2 code) | |
| Conductor's skip count (passed never drops) | 18 | 0 real; 1 false alarm looked into (P5) | |
| Conductor's gate-file check (5.3) | 18 | 0 | |
| Conductor's diff scan for private data | 18 | 0 | the only privacy check with the user's name in it (P6) |
| Conductor reading each report (RECIPE 12, extra) | 17 | 0 acted on during the group; its notes went into the group check prompt, and 4 of them became musts there (P11) | kept until v2 is complete |
| Retry on the strong model (Opus) | 1 (step 16) | fixed it | |
| Planner's brief fix (6.3) | 1 (step 29) | fixed the test | |
| Brief check (Gemini) | 1 (before G3) | 3 (CATCHES: the G3 brief line) | missed P7 |
| Group check (Gemini) | 1 (G3) | 7 must (2 safety), 11 should, 5 nit; none caught by any gate, acceptance test or conductor check before it | 4 of the 7 musts had been flagged by builders in their reports (P11) |
| Other family's check of a brief fix (6.3) | 1 (step 29) | 1: the fixed test could be fooled by an import inside a function | |
| Fix check (Gemini), before G4 | 1 (`b688bcc`) | 0: both fixes accepted, 1 note for step 33 | |
| Other family's check of the design and recipe 1.3, before G4 | 1 | 2 lines in CATCHES | the conductor's review of it caught 2 more, in what the check itself had added |
| Conductor's trial of the acceptance tests on a throwaway version (P20) | 2 (G4's brief, before and after its check) | 3 lines in CATCHES, then 2 gaps in the brief | the first time it was done |
| Brief check (Gemini), G4 | 1 | 10 lines in CATCHES, 5 of them must (3 safety) | the brief was 766 lines; for the trial of short briefs (the user, 2026-12-25) |
| Group check (Gemini), G4 | 1 | 8 must (2 safety), 10 should, 5 nit; no false alarm | by step: 31 none, 1, 1; 32 five, 3, 3; 33 one, 3, none; 34 none, 2, 1; the real check's script 1, 1, none; an older one (step 25) 1 must |
| Doubts of G4's fixers about safety, settled by the conductor | 5 | 3 real | P27 |
| Real check R1 (Claude's part) | 1, then check 5 three times more and check 6 once | 1, in the script itself; v2's own code passed everything that was tried | run before the user was back |
| Real check R1 (checks 1 and 4, with the user) | check 1 once, check 4 three times, two probes | 2 safety faults, one in v2 and v1 alike since the start; no test, brief check or group check could have seen them | the fix: Opus, 359,210 tokens, 52 tool calls, 25.8 min |
| Trial of the acceptance tests on a throwaway version, before the check (20.5), G5 | 1, ten files | 9 things (P32) | the first time before the check |
| The same for G6 | 1, twelve files | about 40 holes in the brief, five of them serious; no test was wrong | 350,735 tokens (Sonnet), 17.8 min |
| Brief check (Gemini), G5 | 1 | 9 lines in CATCHES, 5 of them about safety; no question for the user | the brief was 650 lines for ten steps |
| Conductor's review of G5's brief check, with the same trial | 1 | 4 lines in CATCHES, all about safety; 3 in what the check had added or passed | each new test was seen to fail with its part taken out (9 of 9) |
| Group check (Gemini), G5 with S1 and S2 | 1, in three parts side by side | 19 must (15 safety), 19 should, 12 nit; no question for the user | the steps built beside G5 had fewer: 81 one must, 72 two, 77 one, the other five none. No must or should was a false alarm (one half of a should, and three nits, were no problem) |
| Group fix, G5, in three parts side by side (Opus, effort high) | 1 | all 38 fixed, each with a test that fails without it; part A found six more places with the same mistakes on the way | tokens as reported: A 122,358 (63 tool calls, 26.4 min), B 336,105 (95, 27.5 min), C 287,419 (50, 19.9 min) |
| Fix check (Gemini), G5, in two parts side by side | 1 | 3 of the 38 fixes sent back (all safety), 5 new musts in the fix's own code, 10 should and nit; no false alarm, no question for the user | the first fix check with more than one finding. The fix had 38 parts, and new code has new mistakes |
| Fix of the fix check, G5, in two parts side by side (Opus) | 1 | all fixed, each with a test that fails without it; two more safety faults found on the way | tokens as reported: part 1 83,639 (58 tool calls, 25.5 min), part 2 269,995 (123, 39.7 min) |
| Doubts of these two fixers about safety, settled by the conductor | 10 | 1 real, fixed with a test; 1 passed on to step 85 | P27 |
| The two gates of RECIPE 21.3 | their first run | 2 real writes without the lock, in code of steps 27 and 28 that G3's group check and fix check had passed | no tokens; the whole suite still takes 77 to 87 seconds |
| Doubts of G5's fixers about safety, settled by the conductor | 8 | 4 real, fixed with 7 tests; for one, what Claude Code does with a link was tried out | P27 |
| Conductor's own run of the suite on each part alone, in a throwaway checkout | 7 | 1 unsteady test of step 78, in real Edge (in CATCHES) | the conductor's first explanation, a busy PC, was wrong, though its fix passed every try. The next full run showed it. The cause was found by making the failure happen on purpose |
| Group check (Gemini), G6, part A: steps 113, 117, 118, 123 and the trimmed guards | 1 | 8 must (3 safety), 11 should, 5 nit; no false alarm, no question for the user | by step (must, should, nit): 113 none, 2, 1; 123 none, 1, 1; 117 none, 3, none; 118 five, 3, 2; the trim, the conductor's own, three, 2, 1. Playing an ordinary app through the guards (21.5) found one of the musts at its first use |
| Group fix, G6, part A (Opus, the conductor itself) | 1 | all 8 musts and 11 shoulds, two of the nits | taking each new rule out by a program: 31 of 31 noticed. It found nothing by itself, and costs no tokens |
| Trial of the acceptance tests on a throwaway version (20.5), steps 45 and 126 | 2 rounds | ten holes in a brief of 2,000 words, two of them serious; no test was wrong, but two asked for a text the program never writes | tokens as reported (Sonnet): 152,626 and 193,338; 13.7 min. The second round was worth it: it found that what closed the first holes had two of its own |

## 3. When the user was needed

Every time the build waited for the user or the user stepped in, whether or not it was planned. **By design** means the
recipe asks for it (an approval, starting Gemini by hand now). The rest are candidates for automation.

| Date | Step | Why | By design? | Could it be automated? | Seen | Weight |
|---|---|---|---|---|---|---|
| 2026-12-20 | step 24 | The internet dropped; the session sat idle until the user typed "please continue" | no | yes (P2) | 1 | medium: a night of quota lost while the user sleeps |
| 2026-12-20 | after step 30 | Gemini's group check has to be started by the user with a prompt from Claude | yes, for building v2 (RECIPE 12) | in the app, yes: the runner starts the check | every group | low |
| 2026-12-20 | step 16 | The user asked what happens if the internet drops while they sleep | no (a question, not a stop) | partly: the conductor could say up front what stops an unattended session and how it recovers | 1 | low |

| 2026-12-25 | before G4 | The user asked the new model (Opus 5.6) for a review of all of v2, and answered its proposals the same day | no (the user's wish) | partly: a new model version could start a review by itself | 1 | medium: it found the missing real runs, prices and rules above |
| 2026-12-25 | before G4 | The two G3 findings had been ruled on 2026-12-21 and still waited for a fix, and the user's yes to recipe 1.2 wasn't in any document | no | yes: open findings and approvals not yet carried in are listed when a session starts | 1 | medium |
| 2026-12-25 | before G4 | Gemini's check of the fixes and of recipe 1.3 was started by the user with a prompt from Claude | yes, for building v2 (RECIPE 12) | in the app, yes: the runner starts the check | every group | low |

## 4. Cost

The builder's tokens, tool calls and minutes as the subagent reported them; the conductor's own use isn't measured (P9).
The brief's estimate is in % of a 5-hour window.

| Step | Builder | Tokens | Tool calls | Minutes | Brief's estimate | Notes |
|---|---|---|---|---|---|---|
| 14 | Sonnet | 130,371 | 23 | 4.4 | 4% | |
| 15 | Sonnet | 132,240 | 30 | 7.3 | 7% | |
| 16 | Sonnet + Opus retry | 117,019 + 134,974 | 25 + 57 | 6.8 + 10.4 | 5% | the retry fixed G2 code (P1) |
| 17 | Sonnet | 105,965 | 23 | 4.9 | 7% | |
| 18 | Sonnet | 84,912 | 19 | 3.3 | 7% | |
| 19 | Sonnet | 121,534 | 35 | 5.0 | 4% | |
| 20 | Sonnet | 143,273 | 35 | 5.4 | 7% | |
| 21 | Sonnet | 240,685 | 65 | 12.6 | 6% | `queue.py` about 580 lines |
| 22 | Sonnet | 95,299 | 23 | 3.9 | 6% | |
| 23 | Sonnet | 134,032 | 36 | 3.9 | 6% | |
| 24 | Sonnet | ? + 231,287 | ? + 7 | ? + 7.4 | 7% | cut off by the internet; the part before isn't reported (P2) |
| 25 | Sonnet | 260,581 | 50 | 15.7 | 7% | `agy.py` about 800 lines against the brief's 500 |
| 26 | Sonnet | 193,989 | 45 | 11.1 | 5% | |
| 27 | Sonnet | 262,601 | 59 | 11.2 | 7% | |
| 28 | Sonnet | 157,484 | 125 | 22.8 | 6% | `trigger.py` about 920 lines against the brief's 650 |
| 29 | Sonnet + Opus planner | 172,608 + 55,666 | 40 + 13 | 7.1 + 1.2 | 5% | the planner fixed an acceptance test (P7) |
| 30 | Sonnet | 160,235 | 38 | 9.8 | 6% | |
| **G3** | | **about 2.93 M** (step 24's first part not counted) | | **about 2.6 h** | **102%** | |

| Step (G4) | Builder, effort | Tokens | Tool calls | Minutes | Brief's estimate | Green at the first try | Notes |
|---|---|---|---|---|---|---|---|
| 31 | Sonnet, medium | 123,306 | 21 | 4.1 | 6% | yes | 1 failure before green (an older test unpacked two arguments). Its doubt for step 45's brief: STATUS.md doesn't show N008 |
| 32 | Sonnet, high | 135,236 | 83 | 19.1 | 9% | yes | 3 failures before green, 4 found by its own reading. It corrected the brief (a message sent during a reply). 5 safety doubts settled before step 33: 4 small fixes by the same builder (198,354 tokens, 21 calls, 5.4 min), which found 2 more: a message sent during a pass's upkeep wasn't guarded |
| 33 | Sonnet, medium | 223,146 | 34 | 7.4 | 10% | yes | 3 failures before green, 1 found by its own reading. It narrowed the brief for safety (a reply starts only what its own messages queued). 2 safety doubts, settled without a code change; 2 smaller faults found by the conductor wait for the group fix |
| 34 | Sonnet, high | 226,041 | 38 | 5.5 | 5% | yes | 2 failures before green (the type check; the stub report). 1 safety doubt, settled by the conductor in needs.py with a test (about 15 lines); 3 smaller doubts go to the group check |

| Step (G5) | Builder, effort | Tokens | Tool calls | Minutes | Brief's estimate | Green at the first try | Notes |
|---|---|---|---|---|---|---|---|
| 35 | Sonnet, medium | 193,692 | 32 | 5.8 | 7% | yes | 0 failures before green. 3 safety doubts, all real, settled at once: 7 small fixes by the same builder in two rounds (7.3 min more). It stopped at a sealed test that a ruling of the conductor would have broken, and showed that another ruling could overwrite the user's answer |
| 109 | Sonnet, high | 313,658 | 64 | 13.5 | 8% | yes | `wishes.py` 600 lines against the brief's 330. 2 safety doubts: 1 real (a fix by the same builder), 1 a note for the web step; 4 smaller ones noted for later |
| 110 | Sonnet, medium | 229,034 | 25 | 8.6 | 7% | yes | `wishes.py` 952 lines against the brief's 600. A step 109 acceptance test caught a mistake of the brief. 1 safety doubt, not a problem (the prompt goes to Claude only) |
| 36 | Sonnet, high | 87,959 (as reported; it looks too low for 70 calls) | 70 | 18.4 | 8% | yes | a module of its own (`approval.py`). It closed several holes by itself (a name decided on before isn't used again; the proposal is committed before a revision). 4 safety doubts: 2 fixed by the same builder, 1 for step 42's brief, 1 accepted. Each round of fixes opened new, smaller ones: 2 more fixed in a second round (171,825 tokens, 18 calls, 5.9 min; 196,984, 8 calls, 3.4 min), then 2 in the brief of step 39 |
| 37 | Sonnet, medium | 258,823 | 38 | 9.2 | 6% | yes | 708 lines of code against the brief's 510. 1 failure of its own test and 5 of the type check before green. 4 safety doubts, none needs code now: 2 are no problem (the PC, Claude only), 2 are notes for step 54 |
| 111 | Sonnet, high | 318,600 | 64 | 32.8 | 8% | yes | `learn.py` 773 lines against the brief's 380: it should have been two steps. 10 failing tests before green. It took 21 protections out one at a time: 2 had no test. 7 safety doubts: 1 fixed by the same builder (356,861 tokens, 19 calls, 16.9 min, slowed by an unsteady test and three chats on the PC), 6 accepted, since a point reaches nobody but the user before Keep. **The user asked why one step takes 40 minutes:** from G6 on a step expected to go over about 400 lines of code is split |
| 112 | Sonnet, medium | 215,985 | 36 | 8.9 | 8% | yes | 3 failures before green (the type check, a count of kinds in an older test, the stub report). It hadn't seen its tests fail, so the conductor asked for it: of 11 protections taken out, 2 had no test of the step's own. 1 safety doubt fixed (a suggestion that names an app which turned strict: 234,936 tokens, 7 calls, 4.9 min), 3 later ones accepted: such texts can name the app, never show its data |
| 38 | Sonnet, high | 330,847 | 71 | 22.5 | 8% | yes | `rules.py` 993 lines against the brief's 680 (step 39 moves a third out). All new tests were seen failing first; 3 failures of its own tests and 1 of the type check before green. 59 protections taken out one at a time: 2 had no test. 4 safety doubts, all real: 2 fixed by the same builder (with 2 smaller things: 26 calls, 15.1 min; 78,049 tokens as reported, which looks too low), 2 in SPEC and later steps' notes |
| 39 | Sonnet, medium | 311,818 | 53 | 23.5 | 5% | yes | `reads.py` 824 lines against the brief's 330, most of it moved out of `rules.py` (993 to 545). Tests seen failing first; 6 of its own failed after the code. 106 protections taken out one at a time: 17 had no test, 2 of them did nothing and went. 4 safety doubts: 3 are notes for steps 42, 45 and 55, 1 is narrowed by step 40. A fifth, one waiting app that holds up all work, fixed by the conductor (about 30 lines, 5 tests) |
| 40 | Sonnet, high | 303,296 | 135 | 42.9 | 8% | yes | `privacy.py` 404 and `rule_card.py` 359 lines against the brief's 220 and 260: over the 400 lines from which a step is split since G6. 11 errors and 10 failures before the code; 3 failures in the first full suite. 89 protections taken out one at a time: 17 had no test. 4 safety doubts, all real: 3 fixed by the conductor (about 45 lines, 10 tests, 17 protections tried), 1 is a note for step 55 |

Built beside G5 in a second chat (branch `v2-side`, merged on 2026-12-26), all at high effort, so not part of X1:

| Step (S1) | Builder, effort | Tokens | Tool calls | Minutes | Brief's estimate | Green at the first try | Notes |
|---|---|---|---|---|---|---|---|
| 81 | Sonnet, high | 198,817 | 33 | 11.9 | 6% | yes | 2 failures before green, both in its own tests. 3 safety doubts: one was a hole in the brief, closed by the builder; one a small fix by the conductor; one settled by a rule |
| 82 | Sonnet, high | 170,249 | 31 | 8.1 | 3% | yes | 3 safety doubts: one was a gap in the brief (Android's backup), closed by the conductor with the page (one web-fetch agent, 23,085 tokens); one a clearer message; one accepted |
| 49 | Sonnet, high | 203,448 | 26 | 11.3 | 7% | yes | no failure before green. 2 safety doubts: one a loss v1 had too, closed by the conductor; one passed on to step 50 |
| 83 | Sonnet, high | 256,660 | 33 | 10.2 | 7% | yes | 1 failure before green (mypy: four types missing). 2 safety doubts, both passed on to step 85 |

Built beside G5 in a third chat (branch `v2-web`, merged on 2026-12-26), one Sonnet each, not part of X1:

| Step (S2) | Tokens | Minutes | Green at the first try | Notes |
|---|---|---|---|---|
| The trial of the brief (20.5) | 553,000 | 26 | | two helpers; it found 4 mistakes in the tests and 9 holes in the brief |
| 62 | 220,000 | 8 | yes | two doubts about a waiting proposal's page, settled by the conductor |
| 72 | 304,000 | 17 | yes | the builder added a test in real Edge of its own idea |
| 77 | 51,000 as reported, which looks too low | 15 | yes | one safety doubt, settled in step 72's code |
| 78 | 365,000 | 20 | yes | what the conductor found, it found in pictures and in real Edge, not by the sealed tests |

G6, all Sonnet at high effort, one after another (recipe 1.6; the briefs were checked by Gemini before, and the acceptance tests tried on a throwaway version):

| Step (G6) | Tokens | Tool calls | Minutes | Brief's estimate | Program lines added | Green at the first try | Notes |
|---|---|---|---|---|---|---|---|
| 41 | 326,742 | 113 | 10.8 | 6% | 560 | yes | `form.py` 363 lines against the brief's 290: 170 of them are v1's scripts, word for word. One doubt, not about safety, goes to the group check: v1's stop script doesn't name the emulator it stops |
| 113 | 284,930 | 58 | 17.5 | 5% | 725 | yes | `gates.py` 598 lines against the brief's 300 (448 without comments and blank lines): over the 400 at which a step stops, but the builder finished it and said so. 3 failures before green. The box was tried in the real Ubuntu on made-up folders. One rule was made better than the brief's: a gate file is compared with how the work first got it, else the `mypy.ini` of step 1 would fail every later step |
| 123 | 166,860 | 35 | 9.8 | 5% | 294 | yes | `starts.py` 260 lines, the brief said 250. No failure in the code before green; two expectations of its own tests were wrong. Nothing of it has run in the real Ubuntu yet: all of it is on R2's list |
| 114 | 315,993 | 46 | 16.2 | 4% | 441 | yes | `stash.py` 372 lines against the brief's 200: the walk that refuses links, the crash handling and two messages for Needs you. 2 safety doubts, settled by the conductor: one was a real hole for a strict app (an earlier commit still holds a deleted data file), closed with about 25 lines and a test; one accepted (a command that outlives a killed pass has no internet, and its output goes nowhere) |
| 125 | 332,046 | 69 | 13.3 | 5% | 456 | yes | `work_runs.py` 285 lines against the brief's 190, `build.py` 152 against 170. 2 catches before green: the order by the conversation's yes (sealed test), a type (mypy). 1 safety doubt, accepted by the conductor: the brief gave a shell on Windows with no sandbox when `[ubuntu] build_steps` is off; now commands only in Ubuntu, as v1. An outdated line of the write gate taken out |
| 42 | 290,765 | 67 | 14.7 | 6% | 540 | yes | `plan.py` 335 lines against the brief's 300, `store\plans.py` 190 more against 90: one sentence for each thing a plan can lack. No failure of the program before green, three wrong setups in its own tests. It found two slips of the brief: `values` does give the rules, and `[runs] build_steps` doesn't exist |
| 115 | 327,063 | 61 | 12.6 | 5% | 461 | yes | `checks.py` 411 lines against the brief's 330: the two check runs with putting back an unfinished one. Before green only the write gate's two agreed lines and two wrong assertions of its own tests. Two tests of `test_queue.py` say "owed" now, as the brief says |
| 43 | 265,413 | 54 | 14.5 | 6% | 432 | yes | `guide.py` 428 lines against the brief's 340. 2 failures of the program before green, 3 more found by reading its own code. 1 safety doubt, accepted (the yes to Gemini's checks stays when the approval is taken back: it is an action of its own). Two rules of the brief made better by the builder |
| 116 | about 248,000 | 47 | 13.2 | 4% | 449 | yes | `guide_asks.py` 355 lines, a module of its own, against the brief's 170: `guide.py` would have gone over 500. No failure of the program before green but 4 types; a mistake in a test's set-up, and a test that passed only because no `state\` folder was there. No safety doubt. Stopped by the conductor at its last command (P46), so the tokens are from its transcript |
| 44 | 332,987 | 70 | 14.8 | 6% | 483 | yes | `briefs.py` 437 lines against the brief's 340 (335 without comments and blank lines). One type before green, and two mistakes in its own tests. Two assertions of step 43's tests changed, which the brief didn't name: a brief run now follows the yes to the guide book. No safety doubt |
| 117 | 362,003 | 72 | 21.6 | 6% | 899 | yes | `acceptance.py` 757 lines against the brief's 330, the largest of the group and past the 400 at which a step stops; the builder finished it and said so. One older test changed that the brief didn't name (the order of `PARTS`). 1 safety doubt, tried by the conductor on real links from Ubuntu: two faults, both closed with a test (the throwaway folder couldn't be deleted once it held a venv, so the build would have waited for ever; the last look before a run didn't know that folder as code). A third one is wider than the step and goes to the group check: with a venv in its folder the guard refuses every build run of a strict app |
| 118 | 364,464 before its chat was summarized once, 139,533 after | 110 | 26.8 | 6% | 1,121 | yes | `group_checks.py` 1,071 lines against the brief's 340 (818 without comments and blank lines): three times the plan, the worst of the group. Five kinds of runs, each with its own setup, prompt and end; reading the checks of two families; the put-back. The builder made the brief's put-back safer: file by file, where `git reset --hard` would have undone a file the user had changed before. The conductor tried it with real git: everything back byte for byte. 1 safety doubt, accepted |

G6b, the lighter way (X4), Sonnet at high effort:

| Step (G6b) | Tokens | Tool calls | Minutes | Brief's estimate | Program lines added | Green at the first try | Notes |
|---|---|---|---|---|---|---|---|
| 45 | 311,720 | 55 | 15.7 | 7% | 439 (limit 440) | yes | `steps.py` 370 lines against the brief's 270; Gemini's check had added six rules since that guess. The first step of the last thirteen that kept to its limit. No failure of the program before green but one type. 2 safety doubts, both accepted by the conductor: a file the user puts into the code folder while a step waits is taken for the run's, but a copy always stays (as for a fix, step 118); an ignored file of an earlier step goes back after a commit (named in the brief's review). For step 59: nothing pins an app's audits to a step's commit yet, and `audit_step.md` says something does |
| 126 | 195,226 | 43 | 13.0 | 3% | 159 (limit 190) | yes | `report.py` 139 lines against the brief's 150. No failure of the program before green. It found that the brief was wrong in one place (keys didn't stand first in what the privacy check lists) and put it right with one line. 1 safety doubt, right, and fixed by the conductor in a commit of its own: what the checks noted after a group fix wasn't kept for the report |

**Quota readings** (from v1's `state\usage.json`, read with the user's yes of 2026-12-20; from now on at each step
boundary):

| When | 5-hour window | Week | Note |
|---|---|---|---|
| 2026-12-20 12:45 (after G3 and its group check) | 57% | 89% (warning; resets Wed 23 Dec 01:00) | the first reading; G3's own share of the week isn't known |
| 2026-12-20 13:15 (after group fix part 1) | 70% | 91% | Opus, 255,192 tokens, 100 tool calls, 16.5 min: 10 findings fixed |
| 2026-12-20 13:45 (after group fix part 2) | 91% | 94% | Opus, 359,761 tokens, 166 tool calls, 24.7 min: 8 findings fixed, 2 answered, 3 nits, a brief fix |

| 2026-12-25 11:15 (during the work before G4) | 8% | 2% | Opus 5.6: the review of v2, the two open findings, recipe 1.2 carried in, 1.3 and the design changes drafted; the last reading before it (09:31) was 0% and 1% |
| 2026-12-25 12:45 (the review of Gemini's check, before G4) | 14% | 3% | the starting point for G4 |
| 2026-12-25 13:52 (step 31) | 28% | 6% | since 12:45: G4's brief, its review and trial, step 31, and answers to the user |
| 2026-12-25 14:15 (step 32 built) | 38% | 7% | since 13:52: step 32, and answers to the user |
| 2026-12-25 14:31 (step 33 built) | 0% (a new window) | 8% | since 14:15: step 33 and answers to the user; the old window ended at 14:30, so its last reading is lost |
| 2026-12-25 15:00 (step 34, the group check, half of the group fix) | 8% | 9% | Opus, group fix part 1: 347,785 tokens, 47 tool calls, 21.2 min: 10 findings fixed |
| 2026-12-25 15:30 (the design changes, group fix part 2 under way) | 24% | 12% | Opus, group fix part 2: 261,156 tokens, 96 tool calls, 27.5 min: 9 findings and 2 safety points fixed |
| 2026-12-25 16:00 (group fix part 2 reviewed, R1 without checks 1 and 4) | 33% | 14% | since 15:00: 25% of a window and 5% of the week, for the design changes, part 2 of the group fix with its review, and R1 |
| 2026-12-26 12:45 (step 35 and its fixes) | 61% | 28% | two other chats build beside this one, so a reading no longer says what one step costs |
| 2026-12-26 13:15 (steps 109, 110 and 36 built) | 85% | 32% | three chats at once |
| 2026-12-26 16:22 (step 36's fixes) | 0% (a new window) | 35% | the week resets Wed 30 Dec 01:00 |
| 2026-12-26 17:00 (step 111 being built) | 25% | 39% | since 16:22: the end of step 36, step 37 and most of 111, and two other chats |
| 2026-12-26 17:31 (step 112 being built) | 34% | 40% | |
| 2026-12-26 18:30 (step 39 being built) | 66% | 45% | since 17:31: the end of step 112, step 38, the merge of `v2-side`, most of step 39, and another chat |
| 2026-12-26 19:30 (step 40 being built) | 83% | 48% | since 18:30: the end of step 39 with its fix, most of step 40, answers to the user, and another chat |
| 2026-12-26 20:30 (before G5's group fix) | 90% | 49% | since 19:30: the end of step 40, the merge of `v2-web`, and the start of this session |
| 2026-12-26 21:45 (G5's group fix done, part A under review) | 28% (new window since 21:10) | 54% | since 20:30: trial X1, the program for X3, G6's split, and the group fix with its review: about 5% of the week |
| 2026-12-26 23:22 (the fix check's findings fixed, G6's brief half written) | 72% | 62% | since 21:45: Gemini's fix check read and settled, the programs of 21.1 to 21.3, two fixers, most of G6's brief with its tests: about 8% of the week |
| 2026-12-26 23:45 (G6's brief tried on a throwaway version) | 84% | 64% | since 23:22: the rest of the brief with its tests and prompts, and the trial: about 2% of the week |
| 2026-12-27 01:16 (G6's brief check under review) | 91% | 65% | since 23:45: recipe 21.4, X4, the check's review; the window ends at 02:10 |
| 2026-12-27 02:13 (**step 41 starts: G6's steps begin here**) | 0% (a new window) | 66% | the last reading before it was 98% and 66% at 01:45; the figure for G6 that X4 compares with counts from here, and G6's brief, trial and check before it took from 62% on |
| 2026-12-27 02:46 (steps 41 and 113 built) | 12% | 68% | since 02:13: two builders and their review |
| 2026-12-27 03:15 (steps 123 and 114 built) | 20% | 69% | since 02:46: two builders and their review |
| 2026-12-27 03:45 (steps 125 and 42 built) | 28% | 71% | since 03:15: two builders and their review |
| 2026-12-27 04:15 (steps 115 and 43 built) | 36% | 72% | since 03:45: two builders and their review |
| 2026-12-27 07:15 (step 116 built; a new window since 07:10) | 1% | 73% | the last reading of the old window was 42% and 73% at 04:45; nothing ran from 04:40 to 07:14 (P46) |
| 2026-12-27 07:45 (steps 44 and 117 built) | 10% | 75% | since 07:15: two builders and their review; 117's own check came after this reading |
| 2026-12-27 08:15 (**all twelve steps of G6 built**) | 17% | 76% | since step 41 started: 10% of a week for steps planned at 64% of a window, their review and four fixes of the conductor's. With the brief, its trial and its check (from 62%) it is 14%. The group check and the fixes come on top; the old way's figure of 0.38 a planned percent would give 24% for all of it |
| 2026-12-27 12:01 (the guards trimmed) | 30% | 78% | since 08:15: 2% of the week for the prompts of the group check, a talk with the user about the way itself, and the guards (P48) |
| 2026-12-27 14:15 (the group fix half done) | 12% (a new window since 12:10) | 80% | since 12:01: the new order, Gemini's check read, most of its fixes |
| 2026-12-27 14:45 (**X4 starts: the short brief of 45 and 126 is written, its trial runs**) | 21% | 82% | since 14:15: the rest of the group fix with its documents, the brief with its tests. 45 and 126 are 10% of a window as planned, so the old way would take about 4% of a week for them, from the brief to the fixes |
| 2026-12-27 15:15 (this session starts) | 23% | 82% | |
| 2026-12-27 16:00 (step 45 built, R2 begun) | 32% | 84% | since 15:15: Gemini's two checks reviewed and fixed, step 45, and seven short runs of v2 itself. The user took the stop at 85% of the week away |
| 2026-12-27 16:16 (step 126 built, before v2's first plan) | 38% | 85% | since 16:00: step 126 and its safety doubt. The plan itself was Gemini's (259 s, $1.13) |
| 2026-12-27 17:34 (tic-tac-toe built; a new window since 17:10) | 3% | 86% | since 16:16: v2's plan and brief checks, the fixes of its planning and guide book, and the talk; Gemini's window went from 52% to 68% |

The G3 group fix took about 5% of the week and 34% of a 5-hour window, for 7 must and 11 should.

## 5. Experiments on the pipeline

The user's decision of 2026-12-25: every part may be tried in another form, also one that doesn't look promising, one change at
a time and with enough trials to trust the result. This relaxes the rule of 2026-12-20 that nothing is dropped until v2 is
complete. What is measured, and what would change the recipe, is written here before the trial starts. Never part of a trial:
the checks on privacy, deny rules and the user's data. About 70 steps are left, so only big differences will show.

| # | What is tried | Where | What is compared | What would change the recipe | State |
|---|---|---|---|---|---|
| X1 | The builder's effort: medium and high by turns (RECIPE 19.4) | G4 and G5, 10 steps | green at the first try, findings of the group check per step, tokens | as RECIPE 19.4 says, after G5 | **done (2026-12-26): can't tell, so nothing changes** (steps stay at high). The numbers are under "X1, the result" below |
| X2 | A short brief: the promises, the acceptance tests and the silent questions, without the design | half of the steps left in G7 and G8, chosen before their briefs are written; after X3, not at the same time | the same, and tokens for writing the brief | no more musts in the short half, and clearly fewer tokens: briefs get shorter | **replaced by X4** (2026-12-27) |
| X3 | Smarter reading: a program lists every function and heading with its lines and first sentence (no tokens, never out of date); the brief names functions, not files; after each step a program compares what the builder opened with what it changed or used | half of G6's steps, chosen before its brief is written | tokens and lines read per step, files opened that weren't needed or were missing from the list, green at the first try | the numbers under "X3, before it starts" below: it becomes part of each step | its program is written (`v2\checks\reading.py`); which steps is chosen with G6's brief |
| X4 | The lighter way: a brief of half the length, one check by Gemini after building, a hard limit on size | G6b, all nine steps | quota for the planned work, and the musts that get past the check and the fixes | the numbers under "X4, before it starts" below: the lighter way becomes the recipe | the user's yes: 2026-12-27; starts with G6b's brief |

**X1, the result** (2026-12-26, after G5's group check). Lines are the program's own (`v2\thinkerer`), with the fixes made before the next step.

| | Steps | Lines | Green at the first try | Must | Should | Nit | Must per 1,000 lines | Should per 1,000 lines | Tokens per line | Minutes per 1,000 lines |
|---|---|---|---|---|---|---|---|---|---|---|
| Medium | 31, 33, 35, 110, 37, 112, 39 | 3,872 | 7 of 7 | 9 | 13 | 5 | 2.3 | 3.4 | 402 | 17 |
| High | 32, 34, 109, 36, 111, 38, 40 | 5,960 | 7 of 7 | 12 | 9 | 6 | 2.0 | 1.5 | 325 (without 36, whose count is wrong) | 26 |

By step in G5 (must, should, nit): 35: 3, 2, 1; 110: 1, 3, 1; 37: 1, 2, 1; 112: 0, 1, 1; 39: 3, 1, 0 (medium). 109: 2, 0, 0; 36: 0, 2, 0; 111: 1, 0, 1; 38: 0, 0, 1; 40: 4, 2, 0 (high).

- **What it says:** musts come at the same rate. High had about half the shoulds for its size, and took about half as long again.
- **Why that isn't enough:** the steps were all different, and high got the larger and harder ones (851 lines a step against 553). Part of what was found in 39 and 40 is
  the conductor's own code, not the builder's. Two steps make up most of the difference either way. RECIPE 20.2 asks for a large difference on v2's own steps, and this is none.
- **What stays:** `execute = "high"`, as it was. A cleaner answer needs the same app built both ways: the test apps (step 107).
- **A fault of the trial itself (P36):** what would count as better was never written as a number. X3 gets its numbers before its first step.

**X3, before it starts** (2026-12-26). The program is `v2\checks\reading.py`, tests in `test_reading.py`; it costs no tokens:
- `map <files>` lists every function, class and heading with its lines and first sentence; `show rules.effective "SPEC.md#5.11"` prints just those parts.
- `used <transcript> <before> <after> --named <brief>` compares what a builder opened with what its step changed or used, and with what the brief named. It knows
  opened text by the text itself, since most of it was opened in the shell (`sed`, `cat`), not with the Read tool.

What G5's ten builders opened (from their transcripts on this PC, so this cost nothing):

| Step | Code lines opened | In parts the step changed or used | Opened again | Document lines | Tokens read the first time | Again from the cache | Written |
|---|---|---|---|---|---|---|---|
| 35 | 3,994 | 25% | 176 | 710 | 227k | 3.4M | 63k |
| 109 | 5,935 | 21% | 352 | 973 | 321k | 10.5M | 103k |
| 110 | 3,345 | 27% | 19 | 1,258 | 209k | 2.1M | 55k |
| 36 | 6,622 | 24% | 994 | 1,254 | 689k | 10.3M | 198k |
| 37 | 5,160 | 13% | 271 | 836 | 239k | 3.4M | 65k |
| 111 | 3,730 | 22% | 54 | 845 | 337k | 13.9M | 165k |
| 112 | 4,182 | 28% | 199 | 889 | 216k | 4.3M | 69k |
| 38 | 3,875 | 31% | 594 | 726 | 405k | 13.2M | 182k |
| 39 | 5,231 | 37% | 517 | 549 | 292k | 7.5M | 103k |
| 40 | 6,895 | 36% | 3,285 | 1,238 | 641k | 16.1M | 221k |
| **On average** | **4,897** | **27%** | 646 | 928 | 358k | 8.5M | 122k |

What G6's builders open, by the same program, against the program lines each step added (all halves as chosen before the group):

| Step (X3's half) | Code lines opened | In parts the step changed or used | Opened again | Document lines | Tokens read the first time | Again from the cache | Written | Program lines added | Code lines opened per 100 | First-time tokens per 100 |
|---|---|---|---|---|---|---|---|---|---|---|
| 41 (without) | 3,934 | 26% | 200 | 968 | 326k | 6.3M | 74k | 560 | 703 | 58k |
| 113 (without) | 2,468 | 10% | 34 | 1,123 | 266k | 7.1M | 106k | 725 | 340 | 37k |
| 123 (with) | 1,325 | 21% | 56 | 670 | 148k | 2.5M | 59k | 294 | 451 | 50k |
| 114 (without) | 6,699 | 12% | 139 | 587 | 297k | 5.7M | 92k | 441 | 1,519 | 67k |
| 125 (without) | 6,038 | 16% | 216 | 715 | 313k | 8.1M | 75k | 456 | 1,324 | 69k |
| 42 (with) | 2,692 | 25% | 134 | 1,073 | 272k | 8.4M | 94k | 540 | 499 | 50k |
| 115 (without) | 5,499 | 21% | 221 | 1,187 | 308k | 7.6M | 76k | 461 | 1,193 | 67k |
| 43 (with) | 3,015 | 27% | 87 | 837 | 246k | 5.8M | 84k | 432 | 698 | 57k |
| 116 (with) | 2,748 | 31% | 199 | 945 | 228k | 5.4M | 72k | 449 | 612 | 51k |
| 44 (without) | 4,998 | 21% | 244 | 1,431 | 332k | 9.0M | 92k | 483 | 1,035 | 69k |
| 117 (with) | 4,656 | 34% | 182 | 948 | 343k | 9.6M | 140k | 899 | 518 | 38k |
| 118 (with) | 4,086 | 26% | 674 | 1,173 | 485k | 9.2M | 164k | 1,121 | 364 | 43k |

- **What the numbers can't say:** a part opened only to learn a pattern from, or a sealed test, counts as not used. 35 and 36 hold their later rounds of fixes too. So only the difference
  between the two halves counts, not the share itself.
- **Which steps** (chosen on 2026-12-26, before any brief of G6; chosen again that evening, still before it, since Gemini found that the half without had four of the six steps that port large v1
  files). Each half now has three of those, four steps that add to a file of v2, and three new files, and about the same size: **with** the program 42, 43, 116, 117, 118 and 123 in G6 (without it also 125, split off from 42 while the brief was written, so six and six), and 45, 47, 120
  and 122 in G6b (about 2,850 lines); **without** it 41, 44, 113, 114 and 115, and 46, 48, 119, 121 and 124 (about 2,800). All at the same effort. The brief of a step "with" names functions, not files, and its
  builder gets `map` of the files it needs and is told to open parts with `show`; the brief of a step "without" is written as G5's were.
- **What counts as better,** the half with the program against the other half of G6, each per 100 lines of program written: at least **40% fewer code lines opened** and at least **25% fewer
  tokens read the first time**, every step green within the same number of tries, and no more musts per 1,000 lines than the other half plus one. Less than that: can't tell, and nothing changes.

**X3, G6's half of the result** (2026-12-27, before the group check; G6b's halves come beside it):

| Half | Steps | Program lines | Code lines opened per 100 | First-time tokens per 100 | Green within the same tries |
|---|---|---|---|---|---|
| With the program | 42, 43, 116, 117, 118, 123 | 3,735 | 496 | 46k | all at the first |
| Without | 41, 44, 113, 114, 115, 125 | 3,126 | 948 | 59k | all at the first |
| Difference | | | **48% fewer** (asked: 40%) | **22% fewer** (asked: 25%) | none |

- **What it says:** can't tell, by the numbers set before: the lines pass, the tokens miss by a little. The musts for each step come with the group check, and can't change that for this half alone.
- **What makes it look better than it is:** both numbers count per line written, and the two largest steps (117 and 118, both far over their plan) are in the half with the program. Without these two it is 570 lines and 52k
  tokens per 100, so 40% and 12% fewer.

**X4, before it starts** (2026-12-27; the user asked for it after P44). Several changes at once, so it says whether the lighter way works, not which part of it did it. One at a time would take most of
the groups that are left (RECIPE 20.2, point 1: the user agreed to the exception).

| | As until now | The lighter way |
|---|---|---|
| The brief | G5: 17,000 words for ten steps, G6: 19,000 for twelve | at most 7,000 words for G6b's nine: what each step makes, its pins, the names and shapes other steps use, the rules, and only the silent questions that have an answer |
| Acceptance tests | written with the brief, tried on a throwaway version | the same (the trial is cheap and found the most) |
| Gemini's check of the brief | all of it | only the parts about the user's files, the write gate and the sandbox (in steps 45, 46 and 120), since these are never part of a trial (RECIPE 20.3) |
| Gemini's group check | all of it | the same |
| The fix check | after any must | only after a must about one of the three things of RECIPE 21.4 |
| Size | an estimate in the brief | a step whose program goes over its planned lines by a quarter stops and is cut down or split; no test for a case that 21.4 calls a nit |

- **What is measured.** Quota: G4, G5 and the eight steps beside them, 156% of a window as planned, took 59% of a week (3% on 2026-12-25 12:45, 62% on 2026-12-26 23:22), with all the talk, checks and
  fixes in it. That is 0.38% of a week for each planned percent, so G6b's 47 would take about **18% of a week** the old way. Lines aren't the measure, since leaner code would look worse; they are
  written down beside it. G6 is built the old way right before, and gives a second figure of the same kind.
- **What gets past:** when G6b is done and fixed, Gemini reads it once more in a fresh chat, only for musts. In G5 the fix check found 8 in about 16,600 lines, which would be 1 or 2 in G6b.
- **What counts as better:** at least a quarter less quota than G4 and G5 took (**at most 13% of a week**), and than G6 if G6 was cheaper; **at most 2 musts** in that last look, and none about the
  three things of 21.4. Then the lighter way goes into the recipe, after the other family's check and the user's yes. Less than that: the parts are looked at one by one.
- **Since the new order (P49):** steps 45 and 126 come first, with a brief of their own: 2,453 words after the trial, where seven thousand for nine steps would give them 1,560. Part of it is what all of G6b needs.
- **X3 goes on inside it:** its two halves of G6b are both built the lighter way. It is judged on G6 first, with G6b beside it.

**Candidates** (2026-12-25, suggested by the conductor after the user asked for more; not chosen yet). At about ten steps a
trial there is room for three or four more before the switch.

| # | What is tried | What is compared | Why it might matter |
|---|---|---|---|
| C1 | The builder's model: a smaller one for simple steps, a bigger one for the hard ones | green at the first try, musts per step, quota including the fixes | building is a large part of the cost, and every step uses the same model now |
| C2 | Step size: two small steps built as one | the same, per promise instead of per step | each step pays for its own start: reading the brief and the code again |
| C3 | Checks: one long check of a group against two short ones with different questions (does it do what was promised; how can it break) | musts found that the other form missed, false alarms, the user's time | shows whether a layer is missing or one is too many |
| C4 | Who writes the acceptance tests: the brief's writer or the other family, from the promises alone | mistakes in the brief the tests bring out, wrong tests | the same head writes the brief and its tests now, so both can share a mistake (P7, P20) |
| C5 | More daring proposals: one safe and one bold version of the same idea, and the user picks | which one is picked, and why | the only candidate about knowing the user; needs the user, so only a few times |
| C6 | The fixer's effort: high against xhigh, on the same model version | findings the fix check opens again, new faults the fix brings in, quota | G3's fixes ran at high (Opus 5.5) and G4's at xhigh (Opus 5.6), because the call sets no effort and the session's level applies; nobody chose that for fixes |

**Asked by the user on 2026-12-25, to carry into FEATURES, SPEC and PLAN before G5's brief:** two buttons on an app's Audits
part. "Update audits" starts the refresh that exists (A023) now instead of in the next idle run. "Update audits and what
depends on them" also checks the audits of the parts that use the changed ones, then the level above, up to an audit of the
whole app; it stops going up where an audit didn't change. New for this: a program that lists which part uses which (no
tokens) and the audit of the whole app. Steps 58, 59, 68 and 70.

**Added by the user the same day:** idle runs keep refreshing audits by themselves, as now. The app should also notice changes
made outside it. What v1 does (kept in the design): each pass takes over what was committed in the user's folder, and the
audits it touches become out of date (P015, P017, A025). Not seen: changes that aren't committed, and later changes in a folder without git
(P029). To carry in with the buttons: compare each file's date and size with a saved list, and only for those that differ the
content's fingerprint, since a date can change while the content doesn't (a checkout, a copy, a sync). In a git folder `git status`
does this already. A file under a data rule is compared by date and size only, never opened. Uncommitted changes show as "changed,
not committed yet" and don't start a refresh, so no audit describes half-finished work; a folder without git gets its changes
taken into the copy.

**A test bench of small apps** (the user's idea of 2026-12-25: build small apps to test the experiments on). A few small, different
apps, each with fixed promises and acceptance tests the builder never sees. The same app is built in both forms of an
experiment, so only the form differs; on v2's own steps every step is different, which hides small effects. Each form runs at
least three times per app, since one model answers differently each time. It is good idle work, because nobody waits for it, and it can
run again when a new model comes out. It doesn't show what happens in long projects, so X1 to X3 go on with v2's own steps.
Proposed: the first idle work after the switch; its place in PLAN is settled with G5's brief.

**No building test before G6** (the user, 2026-12-26). The conductor had proposed one small made-up app, built twice with today's recipe and
twice by one strong Claude in one session. The user's reason against it: a small app gets one group anyway, so it says little about small
apps and nothing about hard ones. They expect one strong model from start to finish to be cheaper for easy projects, and want that tried later:
it is the first way to try on the test apps (step 107, "One sitting" in `v2\trials\MIXES.md`). A way that does well there for a
reasonable quota is then tried on a large build of an app the user marks Mad Scientist, so no large test app is made (SPEC 5.13).

**Experiments on real projects** (the user's idea of 2026-12-25): a switch per project; while it is on, its work may be used to try
other ways of building, and the conductor may think up new ones that suit that project. Its name is **Mad Scientist** (the user's
choice, 2026-12-25), with a line under it such as "Tries unusual ways to build this app. Uses extra quota."; a robot in lab
goggles from the app's own drawings while it is on. The user accepts the extra tokens and the waiting: the switch is their yes to
both. Proposed form, to be settled with G5's brief:
- Off unless the user switches it on; not offered for a strict project. Never part of a trial: privacy, deny rules, the user's data, and
  the checks before work reaches the user's folder.
- A small request is built twice from the same commit, the usual way and the new way, each in its own work folder, with the same
  acceptance tests. The better one is handed over as usual; the user is asked only when both pass and look or work differently. A
  large build isn't doubled: its groups take turns.
- New ideas come from the project's own records (which steps failed, what checks keep finding, where the tokens went), one at a
  time. What is measured and what would count as better is written down before the start; a program compares the numbers.
- What works may become that project's own routine. It changes the recipe for all only once it has held on the test apps or on
  other projects too.
- Costs besides tokens: quota that other work then waits for, and the user's time if both versions have to be compared. So a trial
  gets a share of the quota, and planned work goes first.
Order: the test apps first, since they compare most cleanly; real projects then show whether it holds in long, untidy work.

**The use log and the chats** (the user's answers of 2026-12-25, for FEATURES, SPEC and PLAN with G5's brief):
- **Every app v2 builds keeps track of its own use,** without the user having to tell anything: which buttons and pages, how long, how
  it is used in general. The words the user types aren't kept, only that something was typed. Proposed besides: the log stays on the
  user's devices, the user can look at it, switch it off and delete it; a program sums it up, and only the sum goes into prompts.
- **v2 learns from the user's chats with Claude and with Gemini** as well: they say there what they feel and want, more than in any
  app. The project that is under a data agreement is left out, whole folder and all chats in it.

**Whether to pause v2 after G4** and try very different pipelines first (the user's question of 2026-12-25). The conductor's proposal: yes,
with a fixed limit. Three small test apps with hidden tests; about eight very different ways to build them; the best four, then the
best two against the recipe, three builds each; the user tries the results, since no test measures "useful" or "creative"; three
rounds, then G5. A rough estimate: 2 to 3 full windows, about half a week's quota. It has to come before G6, which builds the
recipe into the app. Of the 52 mistakes logged on 2026-12-25 up to then, 23 came from the briefs, so that is where to start.
**The user's answer the same day: yes.** They want to see up to 30 very
different ways first, wild ones too, and eight go into the competition. A fresh session does it, from `v2\trials\START.md`; the session
that built G4 closes G4.

**How it ended (the user, 2026-12-26): without a competition.** 43 ways were collected (`v2\trials\IDEAS.md`, `IDEAS-GEMINI.md`). The plan to try them
grew from 2 or 3 windows to 14 while it was talked over, until the user said it was getting out of hand. They then took all the ways of finding out
what they want, so there was nothing to choose between, and moved the length of a brief to v2's own steps (X2). The use log, learning from chats and
"ideas on the way" were carried into the design the same day (RECIPE 20.7 and 20.8, E77 to E84). **For the next such plan:** the smallest test that settles
the question first, and its cost before the design.
