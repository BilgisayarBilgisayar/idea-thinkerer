# Idea thinkerer v2: the plan

Written for the builders (Claude builds, Gemini checks each brief) and for the user's approval. It
puts `SPEC.md` in order: 125 steps in 17 groups (step 87, the way back to v1's layout, was dropped on 2026-12-27; 126 was split off from 47 the same day). One brief covers each group. A step's number says when it was planned, its
group when it is built: 109 to 112 belong to G5, 113 to 126 to G6 and G6b. Every step is
at most about 10% of a 5-hour window. Migration and the side-by-side run come before the switch;
G16, the new look (steps 90–96) and G15 come after it.

## How each step goes

As `v2\RECIPE.md` says (section 4: briefs and checks in 4.2, one step in 4.3, failures in 4.4; the gates in
section 5). The column "Done when" adds what is specific to each step, and the appendix gives each step the
FEATURES lines its tests name.

**The user follows it on a map** (their idea, 2026-12-27): `v2\map.cmd` shows `v2\MAP.md` on the page made for any app's map. A step's report ticks it there by itself.
The conductor keeps the line under "## Now" true, and a step that joins or leaves the plan does so in the map too (`test_v2_map`).

**Cost,** in % of a 5-hour window (worked out again after each group, RECIPE 19.3):

| | All of v2 | Still to do after G5 and the eight steps built beside it (2026-12-26) |
|---|---|---|
| The steps | 782 | 453 |
| The 17 briefs, each with its acceptance tests (RECIPE 14.7) | 204 | 132 |
| The fixes after each group's check: a third of the steps, as G3's took (34 for 102) | 261 | 151 |
| The real checks R1 (twice, one done) and R2 (RECIPE 19.1) | 45 | 40 |
| **Together** | **1,292 (about 13 full windows)** | **776 (about 8 full windows)** |

The step estimates follow v1's own (`[costs]`: a step 4–5%, a brief 5–6%). The briefs row (12% per group) includes the
conductor's brief-time acceptance-test trial (RECIPE 20.5; 20.7's per-idea guesses run in the app, not while building v2).
The figure for fixes rests on one group, so it is the least certain: during G5 three chats shared the window, so what it cost can't be told from the readings. Gemini's checks use Gemini's quota, not Claude's
(in the app, RECIPE 4.6 and 19.3 count both families' window % toward the build's estimate and stop).

**Prompts.** `v2\prompts\` holds copies of v1's, and 18 of them still name `lab\`. The step that first uses a prompt
reads it again: v2's paths and sections, and no more instructions than the current models need. Its tests fail while a
prompt of a built flow says `lab\`.

**The user's answers** of 2026-12-17 to every item of GUIDE.md's "Before you approve" are built in.

**No competition before G5** (the user, 2026-12-26). The pause after G4 for a competition of pipelines ended without one: v2 gets all the ways of
finding out what the user wants (steps 109 to 112), so there was nothing to choose between. The other ideas wait in `v2\trials\MIXES.md`, for
trials after the switch (G16). Smarter reading is tried on half of G6's steps (`PROCESS.md`, X3), and after it a short brief in G7 and G8 (X2).
**Corrected by the user the same day:** this settled only the part about finding out what they want. The ways of **building** an app are still untested, and G6 builds
today's way into v2. A small test before G6 was proposed and the user decided against it the same day (`PROCESS.md` section 5, "No building test before G6"):
new ways of building are tried on the test apps, then on a large build of an app marked Mad Scientist. The other ways of `MIXES.md` (stages 2 to 5) stay with G16.

**With G5's first step** the report gate (`test_reports.py`) asks for `## Ideas this opened` too (RECIPE 20.8), and a script runs the test files side by side
(`PROCESS.md`, P29). Both are the conductor's, in the brief's commit.

**The order after the switch** (the user's answers of 2026-12-25): G16 (trials) comes first, since the pipeline matters most to the
user. Then the new look (steps 90–96; step 89, trying v2, stays before the switch), then G15. Until its new look, v2 keeps v1's
design. Science and fine-tuning as a second kind of work get a plan of their own after that.

**The order from 2026-12-27 on** (the user, that day): v2 is used as soon as it can build something, and what breaks or annoys the user then decides what is built next.

1. **G6's group check, part A, and its fixes.** Part B (planning and the guide book) waits until the first app is built: using it shows what matters there.
2. **Step 45 and step 126,** a simple version of step 47, both from one short brief (the lighter way: X4 in `PROCESS.md`). G6b's other steps wait.
3. **v2 builds tic-tac-toe by itself,** from the idea to the report, and the user tries it. Its rules are so clear that a fault is v2's and not the idea's. This is the real check R2 as well,
   but with an app the user says yes to and tries: what only the user can answer goes to them.
   Done on 2026-12-27. **Before the second app** (the user, that day): is v2's way of working the right one? One build of the same game in one go, more reading, then a decision with the user:
   `trials\WAYS-OF-WORKING.md`.
4. **The second app is a small first piece of the user's PC helper** (its plan is in the user's `ideas\pc-helper\`): they type a command, the local model picks one of a few fixed actions, shows it,
   and then does it. No clicking in windows, no voice, no deleting and no sending. v2 builds and tests in Ubuntu, so what only Windows can show is the user's to try.
5. **After each app,** what broke or annoyed the user is written down (`PROCESS.md`), and the next step is chosen from that with them. Until then the groups below say what there is to build and what needs
   what, not when: a step nobody misses may never be built. The three protections of RECIPE 21.4 aren't part of this choice.

## The steps

### G1. Foundations (steps 01–03, about 16% of a window)

The package, files, and the copy of the live data to build against.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 01 Package and settings | Add `v2/local.toml` to `.gitignore`; `v2\thinkerer\` with `__main__.py` (every command and flag of SPEC 4.1, checked one way), `context.py`, `config.py` (`config.default.toml` from v1's `config.toml`, the merge, one clamp per kind of limit, `looks` and `reply` defined). `test_sizes.py`, `test_privacy.py`, `test_features.py` (report mode: lists lines no test names yet) | `python -m thinkerer --help` lists every command; `v2/local.toml` is git-ignored; a bad flag combination exits with v1's message; the three meta tests run | 5 | 6 |
| 02 Files | `store\files.py`: atomic write, `read_json` with a default, line endings kept, `fresh()`, `safe()` paths (no `..`, no links, inside a root), a file lock | a crash mid-write (simulated) leaves the old file; CRLF survives an edit | 2 | 4 |
| 03 The copy of the live data | `migrate\copy_data.py` and `copy-data` (SPEC 9.1). Run once by hand into `v2-data\` after the tests pass | `v2-data\COPIED.md` lists what was copied and skipped; a test shows the source is never written and every skip rule holds | 0 | 6 |

### G2. Storage (steps 04–13, about 55% of a window)

Every file format v2 keeps, read and written in one place.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 04 The inbox | `store\ideas.py`: inbox parse, add, edit and remove before a proposal, `inbox.json` links (exact keys), idea keys, slugs | v1's inbox fixtures parse the same; an edited line keeps its link only before a proposal | 2 | 5 |
| 05 Proposals | `store\ideas.py`: proposal fields and sections, the decision note, detecting decisions, `learned.md` | every v1 proposal shape in the fixtures reads and writes back byte for byte | 6 | 6 |
| 06 Apps | `store\apps.py`: `app.json`, `projects.toml` (read; one-line edit read back), names, the app list | a toml edit changes one line only; names follow v1's Take in rules | 1 | 6 |
| 07 Attachments | `store\attachments.py`: add files and folders, index and notes, safe names, size caps, move and merge | v1's attachment tests' cases pass | 14 | 5 |
| 08 Work items | `store\work.py`: `item.json`, `PROGRESS.md` (parse, tick, notes, question and answer, a box ticked but left empty) | v1's PROGRESS fixtures (dates before numbers, BLOCKED) parse the same | 7 | 6 |
| 09 Plans and briefs | `store\work.py`: `PLAN.md` brief groups and efforts, brief and draft paths, step reports, `## Calls I made` | group lines with ranges and efforts parse as v1's | 2 | 5 |
| 10 Timelines and runs | `store\timeline.py` (SPEC 6), `store\runs.py`: the one run record, runs.json, current_run, attempts, the one tries policy (E21), `cost_key` stored (E20) | records carry app, work, phase, cost_key; the tries table of SPEC 5.4 is a test | 11 | 6 |
| 11 State | `store\state.py`: lock, checks, last decision, keep_going, run_now, hold, meta alerts, settings | a stale lock (dead PID, 3 hours) is taken over; hold patterns match as v1's | 4 | 5 |
| 12 Its own commits | `store\history.py` (SPEC 3.6, F5): one commit in `ideas\` or `projects\` after each action and run that changes them; never push, amend or rewrite; a failed commit is logged and never blocks | a fake action leaves exactly one commit named after it; a git failure doesn't stop the action | 2 | 4 |
| 13 The action journal | `store\journal.py` (SPEC 5.10, F3): copy the files an action changes and note the task it queued; has its work started; put back; refuse over later changes | taking back a fake approval restores every file byte for byte; refused once its run started or a file changed since | 1 | 7 |

### G3. Engine (steps 14–30, about 102% of a window)

Scheduling, quota and runs, with fakes for Claude, agy and Windows.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 14 Usage readings | `engine\usage.py`: stream events, the statusline file, probe merges, age | v1's usage tests' cases pass | 5 | 4 |
| 15 Claude's limits | `engine\quota.py`: pace line, night hours, own windows and caps, Right now, Run now | v1's pace and cap cases pass; Run now ends at the reset | 17 | 7 |
| 16 Other players' limits | `engine\quota.py`: Gemini's and other players' limits, fresh quota, groups | v1's player limit cases pass | 6 | 5 |
| 17 The gates | `engine\decide.py`: pause, lock, spend zone, too close to the reset, the user active, wrap-up, ceiling, forced runs | each gate of SPEC 5.2 is one test named by its Q line | 12 | 7 |
| 18 Windows and probes | `engine\decide.py`: probes, starting a window, chat probes, the keep-going second chance, Run now, players' decisions | v1's decide tests' cases pass | 9 | 7 |
| 19 The user's activity | `engine\activity.py` and `engine\wsl.py`: heartbeat, transcripts minus the app's own run folders (both prefixes while side by side), WSL paths/scripts/stop, online, finding claude.exe | v2's run folders never count as the user's activity | 5 | 4 |
| 20 Phase descriptors | `engine\phases.py`: the `Phase` type, the registry, the run spec (writable, protected, wrap-up writable, model, effort, rules), prompt rendering | a fake phase produces v1's protected list for the same item | 8 | 7 |
| 21 The queue | `engine\queue.py`: bands, filters, holds, players assigned, holds by other players' limits; flows are fakes here; a waiting app keeps its slot (E59); "low" as every writing job's default (E39) | the band order of SPEC 5.3 and `--only`/`--target`/hold cases pass | 27 | 6 |
| 22 The run watcher | `engine\watch.py`: wrap-up and kill rules, silent thinking, runaway, lost connection, PAUSE, the user | every wrap-up and kill reason is a test with a fake clock | 2 | 6 |
| 23 A Claude run: its files | `engine\claude.py`: run settings (deny, allow, hooks, sandbox in Ubuntu), per-run gate/settings files, the command line | the files for a step in Ubuntu match v1's for the same rules | 8 | 6 |
| 24 A Claude run: the process | `engine\claude.py`: the process, stream reader, current_run, logs, kill tree, Ubuntu login checks (fake claude script) | a fake run streams, wraps up and is killed as v1's tests expect | 7 | 7 |
| 25 An agy (Gemini) run | `engine\agy.py`: its gate hook install, settings, IDLE_RUNNER, quota reading, log checks, files changed outside | v1's gemini_run and agy_gate cases pass with a fake agy | 14 | 7 |
| 26 Shared starts | `engine\bases.py`: saving a base, forking it, keep-warm pings and their limits | v1's base cases pass | 12 | 5 |
| 27 A pass, part 1 | `engine\trigger.py`: lock, recovery of lost runs (`current_run.json` and `current_reply.json`), half-done approvals, pruning logs, the internet check, upkeep calls, plan, decide, probe; the check of a run's environment before it starts (E48) | a pass with fakes logs v1's decisions for v1's cases | 8 | 7 |
| 28 A pass, part 2 | `engine\trigger.py`: the run loop, records, chaining, STATUS.md, crash handling, `--dry-run`, `--status`, `--calibrate` | a crash outside a run writes its notice; a keep-going build chains | 8 | 6 |
| 29 Hooks | `v2\hooks\`: gate.py, agy_gate.py, heartbeat.py, statusline.py, with their tests, resolving v2's data root via `--data`, `THINKERER_DATA` or `v2\local.toml` | v1's gate tests' cases pass | 24 | 5 |
| 30 Engine API and Windows tasks | `engine\api.py` (queue, next chance, now, start a task, pass, pause, resume) and `engine\schedule.py` | `api.queue` equals the pass's queue for the same data; task XML matches v1's settings | 4 | 6 |

### G4. Stages, Needs you and replies (steps 31–34, about 30% of a window)

The registry every flow reports to, and the answers at once.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 31 Stages and Needs you | `flows\registry.py`, `flows\needs.py`: the Flow protocol, urgency order, problems as stages, the completeness tests of SPEC 7 (with fake flows until each flow joins) | the registry test fails for a flow or a user-waiting stage left out | 9 | 6 |
| 32 Replies | `engine\lanes.py` and `flows\reply.py`: the lane (`current_reply.json`, stale `reply.lock` takeover, per-run gate files, pending-reply guard), its gates (with the 1% of the week past the pace line: E66), the reply run (no shell, single try) and its parse, answers to plain questions (E65, safe journal revert, two questions in a row), When, the app's note when a gate holds or a reply fails | every gate row of SPEC 5.6 is a test; the parse rejects a reply without Outcome and reads Rule:; an answered question leaves nothing queued and never clobbers a started run or later message | 4 | 9 |
| 33 Do it now, Resume, per-app activity | Do it now from a reply or its button, Resume's two choices, `app`/`work` on runs for Right now and Last done; the model and program version that really ran, on every record (E67: `runs`, `phases`, `claude`, `agy`, `wsl`, `trigger`, `calibrate`, `bases`) | Resume → Run now skips only the spend zone and the idle wait; a record made by a fake that answers as another model names that model | 4 | 10 |
| 34 Notifications | `engine\notify.py` (SPEC 5.9, F1): one Windows notification per new waiting stage, opening its place; quiet at night except a stuck step; the Settings switch; text passed to powershell.exe as data | a fake notifier gets one call per new stage, none at night but a stuck step's, none when switched off | 1 | 5 |

**Real check R1** follows this group's check: real `wsl.check` and read-only PowerShell checks (`schedule.show`, `notify`),
Claude on Windows and in Ubuntu (including real stream/`--version` parsing and a Haiku `--fork-session`), Gemini on both
(including `agy usage --json` and a spaced path), normal-exit/wrap-up/kill cleanup, and a reply beside a run, for real,
on throwaway folders (RECIPE 19.1; about 5%).

### G5. Ideas and rules (steps 35–40 and 109–112, about 73% of a window)

From an idea line to an approved app, knowing the user as well as possible on the way (SPEC 5.14); the rules every run follows. Built in the order
of the table.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 35 Propose | `flows\proposal.py`: the propose task and prompt, settle, the inbox link, attachments moved, learning from decisions | a fake propose run writes a proposal that reads as PROPOSED | 6 | 7 |
| 109 Guesses and open points | `flows\wishes.py`: for new-app ideas (non-strict use sums only), five short no-tool guesses, lineup into fixed kinds (only-one points saved as suggestions in `wishes\<key>.json`), open points as a stage with 3.3 points always first (never auto-decided) and "You decide", points for `propose` (5.14; its drawings are step 53's) | five fake guesses give settled, open and only-one points; at most 7 are asked and no 3.3 point is auto-decided; with no guesses the proposal is written as in v1 | 1 | 8 |
| 110 The pretend user, and playing an app in words | `flows\wishes.py`: its answer before the user's, hits by fixed kind ("You decide" neither hit nor miss), when it may answer alone, a later change as a miss; Play it in words in the reply lane (5.6 limits, `settle` extracts `said`); its run at the final check is step 124's | below 9 of the last 10 it settles nothing, and never a 3.3 point; playing writes no app file | 2 | 7 |
| 36 Decide and approve | `flows\proposal.py`: revise, approve (an idea becomes an app: SPEC 3.3, carrying `wishes.json`, seeding `suggestions.json` from only-one points, and cleaning up `ideas\wishes\<key>\` drawings), reject, ask for changes, proposals about an app; the approval card with what it becomes already picked (E42) | a crash in the middle of an approval is finished by the next pass | 5 | 8 |
| 37 The shelf and taste | The shelf with Propose this and Give me ideas, filled by the weekly suggestion run (D2, E30), `flows\taste.py` | a week's run fills the shelf; nothing is proposed without Propose this; a hold on suggestions holds the weekly run | 9 | 6 |
| 111 Learning from chats and use | `flows\learn.py`: the notes Claude Code keeps about the user (type `user` and `feedback`, one line each; no chat is read), and the notes pasted from Gemini or another chat, as points that wait for Keep, Change or Delete before they join `about-me.md`; the weekly sums of the use logs (E81's summarizer) | a strict app's, `[learn] never`'s and a run's memory folder is never opened; no prompt holds a point before Keep; a deleted note isn't offered again; an app's log is only ever read by the program, and ids that aren't slugs are dropped | 1 | 8 |
| 112 Suggestions | `flows\suggestions.py`: the list, its four sources, when it is shown (including group-end "much dearer later" without pausing the build), yes as a change mid-build or request after, no with its reason; the weekly run on the use sums (E82): suggestions from one non-strict app's use for another | nothing is built without a yes; a no isn't offered again; a strict app's use reaches no other app | 2 | 8 |
| 38 Rules | `flows\rules.py`: commands, internet, sites, tools, privacy and rules in the user's own words, per work and per app, history, exec rules in prompts; internet while building: the package hosts by default (E58) | v1's rules tests' cases pass; a rule made for the app holds for its next piece of work too | 31 | 8 |
| 39 Privacy and data rules | `flows\reads.py`: never-read, extra_deny, data patterns, strict privacy, deny rules for runs, and the last look before any run | a strict app's data never appears in any run's allowed paths | 10 | 5 |
| 40 A rule from the conversation, and the privacy switches | `flows\rule_card.py`: v1's rule change card, Apply to all work, the reply's Rule: line, Make this a rule, saved through `flows\rules.py` with its history (D9, E31); `flows\privacy.py`: About's Strict and Let Gemini switches (E36): stricter at once, looser only after the confirmation, the copy refreshed for the new data rules; a strict app's own check switch (E41) | a rule made from a message shows under About and in the next run's rules; Apply to all work writes the rule once; a half-done switch leaves the app strict | 21 | 8 |

### G6. Build, first part: from the approved idea to a checked brief (steps 41–44, 113–118, 123 and 125, about 64% of a window)

Split on 2026-12-26 (the user's rule of that day: a step expected to go over about 400 lines of program is split; G5's steps came to 1.4 to 2.5 times their brief's guess).
The eight steps of G6 are twenty-one now (125 was split off from 42 while G6's brief was written), in two groups with a brief and a group check each, so that each check can be read whole. They are built in the order of the
tables. The files beside `build.py` keep it well under 1,500 lines. "Lines" is what the step is expected to come to,
tests not counted; a step whose brief comes to more than 400 is split again there.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 41 What it becomes | `flows\form.py`: the forms and their build environments (page, Windows program, Android app); `engine\emulator.py`: the emulator, as v1 starts it; `Hooks.around` in `engine\trigger.py`: what is set up around a run | v1's buildenv cases pass; an emulator that doesn't start stops the run | 400 | 6 |
| 113 The gates of an app: its tests and checks | `store\plans.py`: the facts of a plan; `flows\gates.py`: runs an app's gates in the sandbox with the internet off and judges them: the plan's test command, the language's checker, the privacy scan with strings that look like keys (noted, stops nothing); the count of passed tests, skips and silenced checks without a reason (E60) | a gate that skips fails; a count that drops fails | 300 | 5 |
| 123 It starts, and what it reaches | `flows\starts.py`: a page answers on its port, an Android app installs and opens on the emulator, a Windows program builds and its tests run in Ubuntu; an Android app's permissions against the plan's list (E60) | each kind's start gate passes on a fixture app and fails on one that doesn't start; a permission outside the list fails | 250 | 5 |
| 114 No covered file beside a terminal | **Built, and taken out again on 2026-12-27** (the user: far too much went into safety guards). It was `flows\stash.py`, which moved covered files away while a run had a terminal; what is left of it is `flows.reads.guard` for strict apps (SPEC 13) | — | 200 | 4 |
| 125 The flow of a build | `flows\build.py`: the one flow of a build and its parts in order; slots and turns; `flows\work_runs.py`: what every build run shares (its folders, its rules, its end) | only what the user approved is built; a second work starts only while the first waits; a work that names a strict app stays on Claude | 360 | 5 |
| 42 Form and plan | `flows\plan.py`: the form and plan phases (its prompt asks for E85's quotes too), the plan's language line, test command, packages, reach and promise list (E37, E44); the use log as a promise (E81); `## Blocks` with the blocks' `prompt.md` (`"blocks"` in `engine\phases.py:PLACEHOLDERS`) | a plan without its language line, test command or promise list is sent back, and so is one whose step needs what no earlier step makes (E88) | 390 | 6 |
| 115 Who checks, and the plan check | `flows\checks.py`: the other family, `## Checked by`, a check that is skipped, waits or is owed, a check's questions for the user (E19, E87); the plan check on it; a claim that a safety rule rests on is tried out or quoted (E85); what counts as a must (E89), one text for every check's prompt | a Claude plan gets a Gemini check, a strict one gets "skipped" with its reason; a check never goes to the writer's family | 300 | 5 |
| 43 The guide book | `flows\guide.py`: the guide phase, drafts, parts by the map, approval with the map, rule changes in the guide | an approved guide stays approved after a byte-identical migration | 350 | 6 |
| 116 What the guide book asks | in `guide.py`: everything asked up front, an owed plan check noted (E43); what a phone side does with the PC off (E70); where each point comes from (E79); the blocks' `prompt.md` | a plan with a phone side but no "works with the PC off" promise is sent back | 150 | 4 |
| 44 Briefs | `flows\briefs.py`: groups, efforts, drafts, map code lines, the brief and its check; one family per group (E40); the silent questions and the recipe version (E56); outside programs quoted (E85); the blocks' `prompt.md` in brief and step prompts, a copy of the block to read | a brief never spans function and Look steps; one without its silent questions is sent back | 350 | 6 |
| 117 Acceptance tests | `flows\acceptance.py`: written with the brief, tried on a throwaway version, sealed, switched on when their step starts; a brief fix and its check (E45, E86) | a brief without acceptance tests is sent back; the throwaway version is gone before the first step; a changed sealed test refuses the step | 300 | 6 |
| 118 The group check and its fix | `flows\group_checks.py`: the group check, the group fix (its prompt asks for E85's quotes too), the answers, the fix check and how a disagreement ends (E38, E51); owed and unread checks (E52's first half; the rest is step 47's) | a second group's brief waits for the first's group check, a one-group item has none; a must nobody answered holds the brief | 300 | 6 |

### G6b. Build, second part: from the first step to the report (steps 45–48, 119–122, 124 and 126, about 48% of a window)

45 and 126 are built first and alone; the others wait (see "The order from 2026-12-27 on").

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 45 Steps | `flows\build.py`: the step run (with the shared start) in Ubuntu, the runner's own gates after it, the commit, and the tick only after them (E46) | a run that says green but isn't is a failed try; a tick the run wrote is taken back | 350 | 7 |
| 126 A first report | `flows\report.py`: when the last step is ticked, the program itself writes what was built, how to open it, each promise with its test, and everything that wasn't checked or was only noted; then the app waits for the user under Needs you, to be tried. No run and no final check yet (47) | an app whose steps are all done gets its report once, with every check that never ran at its top, and waits to be tried | 150 | 3 |
| 119 Blocked steps, calls and doubts | `flows\investigate.py`: BLOCKED, `INVESTIGATE.md`, the answer, "Calls I made", "Reverse this"; the report's sections and safety doubts settled before the next step (E68) | a blocked step gets INVESTIGATE.md and a Needs-you stage; a report without a section is named in the group check's prompt | 350 | 6 |
| 46 Retries and unstuck | clean retries with the failed try's patch (E47), the other family's opinion (G018), the last try | unstuck runs once per stuck step; a retry starts from the last commit, with the failed try's patch named | 250 | 5 |
| 120 Failures that aren't the step's | old code that fails, a lost connection (E63); processes left behind (E64, whose other parts are in 113, 117 and 119) | a gate that fails in old code costs the step no try and none of its work | 250 | 5 |
| 121 Plan changes | the planner changes only what isn't built, sets briefs and tests aside, and asks only for RECIPE 4.5's reasons (E49) | a change that breaks a promise waits for the user; any other is a call they can reverse | 200 | 4 |
| 47 Final check, fix and report | added to 126's report: the final check for every finished build (E53), which waits for owed checks (E52), the promise check, final fix, the report written by a run, with the folder's name, keep-going | a Claude-built app's final check goes to Gemini or is skipped, never to Claude; the report names every check that never ran | 250 | 4 |
| 122 The two logs | the catch log (E57), the process log (E61), their sums and what comes of them (E62) | the logs hold what a program saw; a kind seen twice is offered with its evidence | 250 | 5 |
| 48 The manual | `flows\manual.py`, and its place in the guide run of step 43 (W014) | v1's manual cases pass; a guide run whose manual has a script keeps the guide and puts the manual back | 350 | 5 |
| 124 The pretend user at the final check | in `flows\wishes.py`, its run beside the final check, its findings going to `final_fix` with the other family's (5.14, E78) | it runs in the sandbox with the internet off, and never on real data; where an app can't be used by a run, the report says so | 200 | 4 |

**Audits in a piece of work** (catching up before a brief, the second check before the report: B023, B024) stood in step 46, but need `flows\audits.py`, which steps 58 and 59 build. They
belong to step 59 now, as phases that join the build there; so does pinning an app's audits to a step's commit (v1's `repin_after_step`), which `audit_step.md` already promises.

**Built the lighter way** (trial X4, the user's yes of 2026-12-27): `v2\steps\PROCESS.md`, section 5, says what that is and what would count as better.

**Real check R2** comes right after steps 45 and 126: tic-tac-toe, from its proposal to its report, built by v2 itself
(RECIPE 19.1; about 35%).

### G7. Changes, looks and the map (steps 49–54, about 45% of a window)

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 49 The map | `flows\maps.py`: parse, render, edit operations, three-way merge, problems, tags | v1's maps tests' cases pass | 19 | 7 |
| 50 Map runs and the draft | draft save and discard, map runs for apps, what changed, Leave it out for map changes (E03): it needs its own words, not `merge`'s; the brief takes the lines "For step 50's brief" at the end of step 49 in `S1-brief.md` | Leave it out takes only that work's map changes out | 20 | 7 |
| 51 Changes: asking | `flows\change.py`: wishes, options, CHANGE.md, attachments to planned work, the change prompt | a wish while building pauses the build as v1's | 11 | 7 |
| 52 Changes: settling | one settle for work and apps, undo, snapshots, briefs set aside, bigger change offers, looks outcome, rule changes; a change that adds steps is checked like a group (E54) | v1's settle_change and settle_project_change cases pass through one function | 26 | 8 |
| 53 Three looks | `flows\looks.py`: the looks run (every screen), settle, pictures (`shots`; it waits for the picture to be written before the page's folder goes, since Edge 159 ends at once and saves it a moment later, where v1 found none; when one browser takes none, the next is tried), app looks; the drawings of an idea's open points, up to three points in one run (5.14, E77) | a looks run that writes DESIGN.md early has it removed; a point's drawings show only what is where, in grey | 17 | 8 |
| 54 The pick and the design | the pick with notes and combining, taste notes, a note that asks for a function goes through the change flow (E18), design, approval, try the app, the picker's data (E05); `plan_format.md` asks for Look steps again (its paragraph from before 2026-12-27, taken out for R2 since a plan with them never ended), and `execute_guide.md` step 5 speaks of the looks again | a function note adds a function step before Look steps | 13 | 8 |

### G8. Apps, copies, requests and audits (steps 55–61, about 52% of a window)

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 55 The app's copies | `flows\handover.py`: ensure, refresh, view, problems, the strict copy check; changes made outside the app (E74, SPEC 5.12) | v1's copies cases pass; `_claude` is used in place; a changed date alone takes nothing over; a data file is never opened | 9 | 7 |
| 56 Hand-over | results, Put it in a new folder (registers a built-here app: E04), Update my folder, Leave it out, delivered results, folder checks by path parts | a sibling folder like `_claude-old` is accepted; one path for every result | 42 | 9 |
| 57 Requests | `flows\requests.py`: batches, the fresh copy, settle, try again, discard; the request run's diff check and its skip rule (E55) | v1's request cases pass | 10 | 8 |
| 58 Audits: setup and refresh | `flows\audits.py`: units by rule, setup proposal, setup run, refresh, notes | v1's audits cases pass | 15 | 7 |
| 59 Audits: checks and growth | verify, the two pins, grown folders (add or leave), Check now, audits in work folders (catching up before a brief, the second check before the report); which part uses which, updating upward, the whole app's audit (E73, SPEC 5.12) | a grown folder can be left and leaves Needs you; an audit that tells others nothing new stops the way up; parts that use each other end | 18 | 9 |
| 60 Add a folder | `flows\intake.py` (D16): names, checks, the copy first, then projects.toml | v1's intake cases pass, including the '..' and case fixes | 10 | 5 |
| 61 Costs | `flows\costs.py`: API-price cost of runs and chats, per app and per week, never opening strict folders; the cost stop at twice the estimate, and step splits (E50); the estimate with its fixes, worked out again after each group (E69); a model newer than the price table has no price, never an older one's | v1's costs cases pass; strict chats are never opened; a new estimate never moves the stop the user approved | 15 | 7 |

### G9. Server and view models (steps 62–71, about 73% of a window)

Every page's data as JSON, and every action.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 62 The server | `web\server.py`: routes, the shell, security headers, Origin and token, static files, the app and idea file routes (pictures — including idea open-point PNG drawings — and attachment downloads only, never raw look/attachment HTML), `/manual/...` under `MANUAL_CSP`, `POST /api/attach/...`, old URL redirects | v1's security cases pass (Origin null refused, paths and look HTML refused) | 30 | 8 |
| 63 Side panel and live | `web\live.py`, `views\side.py`: the week column, chips, Gemini, cost, Pause, counts (E22); the 5-hour line and Now on every page but Home (E71) | counts and Needs you agree in one view | 25 | 6 |
| 64 Home | `views\home.py`: the showpiece's data (D4, E28): tonight's sky with what ran, Right now and Next, and the 5-hour window's use, reset and the reading's age (E71); ▶ Do it now on every Next row (D18, E29); Needs you cards; the apps of tonight; the idea box and the week's shelf | the fixture of every Needs-you case shows on Home; every Next row starts its own task; the 5-hour figure is on Home once, and what runs now only in the sky and as a mark on its app's cover | 6 | 7 |
| 65 Ideas and an idea | `views\ideas.py`, `views\idea.py`, their actions (add, edit, decide), what v2 understood and the open points (E77, E80) | an approved idea's page sends you to its app | 15 | 8 |
| 66 Apps and an app: top and conversation | `views\apps.py`, `views\app.py`: covers, tiles and rows, Only what's being worked on, the + tile (D3, D14, D16: E27), Right now and Last done, the Conversation tab | every app in the fixture is on Apps once; the filter hides exactly the apps with nothing being done | 14 | 8 |
| 67 An app: Work and Map tabs | the track, steps, guide book (with "only what v2 decided" filter: E79) and first visual manual, picker, design, suggestions under "Try the app", with the report and at group end (E84), hand-over, Earlier work, the map tab's data and "Read the manual" (opening the app's manual from Map) | each stage of the build flow shows on the Work tab | 54 | 9 |
| 68 An app: About tab and the paperclip | About: audits (with both update buttons and what isn't committed yet: E73, E74), Privacy and Gemini switches (E36), rules (D9), suggestions list (E84), cost, activity, requests and results; the 📎's panel of the app's files (D8: the one attachment place) | the 📎's panel lists every attachment of the app; adding and removing work | 21 | 6 |
| 69 Settings and Activity | `views\settings.py` (with held back: E25; "New from your chats" with Keep/Change/Delete, the text for Gemini and its box, and switches for chats and use: E83), `views\activity.py` | every setting v1 had is settable | 30 | 8 |
| 70 Actions on an app | `web\choices.py`'s `ACTIONS` (there already: the map's look, day or night), messages (start a reply), map draft, undo, Leave it out, requests, hand-over, audits (including both update buttons: E73), pick, guide approval (including changing a `knew` point as a miss: E78), answers, suggestion yes/no+reason (E84), Privacy and Gemini switches (E36: server-verified confirmation on loosening, 409 while a run is active) | every action checks its input and target | 31 | 8 |
| 71 Take it back | every writing action goes through the journal; Take it back on messages, decisions, picks and answers, and its refusals (SPEC 5.10, E33) | each kind of action can be taken back before its run starts, and not after | 0 | 5 |

### G10. Pages in TypeScript (steps 72–80, about 63% of a window)

Drawn from the view models; tests on the fixtures (SPEC 2).

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 72 Build and base | `web\build.sh`, `main.ts` (router, fetch, notices, live), `parts.ts`, the fixture contract test | `node --test` runs in Ubuntu; the shapes test passes on both sides, and `src\views.ts` is what Python writes | 2 | 7 |
| 73 Side panel and Home | `side.ts`, Home as a showpiece in Tonight (D4, E28) | Home draws every fixture | 10 | 8 |
| 74 Ideas and an idea | `pages\ideas.ts`, `pages\idea.ts`, the open points and Play it in words | the decision buttons post the right actions | 0 | 7 |
| 75 Apps and the conversation | `pages\apps.ts` (covers, tiles, rows, the filter, the + tile), `pages\app.ts` Conversation (Make this a rule, Take it back, the 📎 with its panel) | the reply's buttons and the message box work on fixtures | 0 | 8 |
| 76 Work tab and picker | the Work tab (including guide "only what v2 decided" filter and suggestions: E79, E84) and `picker.ts` (one look at a time, keys, ticks: E05) | the picker steps with arrow keys and keeps each note | 0 | 7 |
| 77 The map stage | `map\*.ts`: the stage, travel inside parts, editing and the draft | v1's mapstage cases pass on the new stage | 10 | 8 |
| 78 The map's look | one look that works as Board does, with a moon on every block, in Board's and Rooms' colours; the looser seeded layout and live curved arrows (SPEC 8.5); Mind palace carried over (SPEC 8.5, O1, E26) | both colour sets draw every fixture map alike but for colours; no two parts overlap and the spacing minimum holds on every fixture; the same map lays out the same twice; dragging a part redraws its arrows; a saved rooms or sky look shows the default | 2 | 7 |
| 79 About, Settings, Activity | the About tab (with audits' two update buttons and "changed, not committed yet": E73, E74; Privacy and Gemini switches and loosening confirmation: E36; suggestions list: E84), `settings.ts` (including "New from your chats" with Keep/Change/Delete, the text for Gemini and its box, and chats/use switches: E83), `activity.ts` | every Settings choice and About privacy switch posts | 0 | 6 |
| 80 Phone width and appearance | phone layout, day and night appearance, Not connected | pages fit 390 px wide | 0 | 5 |

### G11. The phone block (steps 81–82, about 9% of a window)

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 81 Journal and reducer | `blocks\phone-sync\reference\` and its tests (SPEC 11) | two devices, duplicates, out of order, a half-written line, clock skew | 1 | 6 |
| 82 Prompt and notes | `README.md`, `prompt.md`, `kotlin-notes.md` | a prompt gets the block's text by its name, and the Kotlin notes' numbers are the reference's | 0 | 3 |

### G12. Migration (steps 83–86 and 88, about 33% of a window)

Last of the building: v1's data into v2's layout. There is no way back into v1's (the user, 2026-12-27): v1's folder stays as it was at the switch.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 83 Reading v1 | `migrate\v1.py` and a fixture builder shaped like today's data (every case in SPEC 9.4) | the fixture has each case of SPEC 9.4 | 0 | 7 |
| 84 Facts | `migrate\facts.py` over both layouts (SPEC 9.4); `v1.py` lists proposals whose name starts with `_`, while v1 and v2's `load_proposals` skip them: both layouts count them the same way | facts of the fixture match a hand-written expected file | 0 | 6 |
| 85 Forward: check, resolve, copy | the checks, resolving apps (the dry-run table), copying whole. **Safety:** before `copies\` is copied, each strict project's copy is checked for the files it mustn't hold (v1 leaves them out only for the exact word `strict`; `v1.py` is stricter), and a folder of `projects\` with `registered` False has no known privacy: it is copied, and nothing reads it as "may be read". The dry run prints the reader's problems too. The made-up folder (`tests\v1_data.py`) gets what 85 and 86 need: the old root's path in more files, and work folders with a `.git` of their own, `.map\` and `copy.json` | the dry run prints today's mapping as SPEC 9.2 lists it | 0 | 8 |
| 86 Forward: move, rewrite, seed | moving per app, rewriting paths, dropping bases, old shapes converted, timelines seeded, app.json, gitignore, the commits | facts(v1) == facts(migrate(v1)) (E23) | 1 | 8 |
| 88 On the real copy | every idea, app, plan, conversation and look on a page after migration, on the made-up folder; `v2\checks\migrate_copy.py` run on `v2-data\`; its report | the report shows no lost fact on the real copy | 0 | 4 |

### G13. The looks of v2's pages (steps 89–96, about 53% of a window)

Steps 90–96 come after the switch (see "The order after the switch" above); step 89 stays before it.

As for any app (V2-PROMPT 6.6): the user tries v2 on the copy, then picks.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 89 Try v2 | a checklist page of what to try on `v2-data\`; fixes for what the user finds | the user has tried each function | 0 | 6 |
| 90 Look 1 | every page drawn in a first look, Home as its showpiece (or DESIGN.md kept, if the user says so) | every page has a picture in look 1 | 0 | 7 |
| 91 Look 2 | the same in a second look | — | 0 | 7 |
| 92 Look 3 | the same in a third look | — | 0 | 7 |
| 93 The pick and the design | the pick (notes, combine), DESIGN-V2.md and the mock pages | the user approved the design | 0 | 6 |
| 94 Look step: shared styles | shared styles, side panel, Home | pages match the mocks | 0 | 6 |
| 95 Look step: ideas and apps | Ideas, an idea, Apps, an app | — | 0 | 7 |
| 96 Look step: the rest | picker, map, Settings, Activity | — | 0 | 7 |

### G14. Side by side and the switch (steps 97–101, about 28% of a window)

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 97 Shadow passes | `shadow\`: metadata-only temporary migration (SPEC 10), a dry decision, skipping comparison while v1 holds `lock.json`, pairing with v1's logs | a shadow pass writes only its record and never touches v1's live files | 0 | 7 |
| 98 Comparing decisions | the classifier of expected differences, `SHADOW.md`, `/activity#shadow` | each expected kind of difference of SPEC 10 has a test | 1 | 6 |
| 99 A day side by side | R1 again (RECIPE 19.1), then install the shadow task; at least a day of v1's real decisions | a day with no unexpected difference | 0 | 3 |
| 100 The switch and going back | scripts for the switch and for going back (tasks, `~/.claude/settings.json` hooks with `--data`, shortcut, port, both Windows and Ubuntu `~/.gemini/config/hooks.json`, migration), each with a dry run that shows every change first | both scripts' dry runs list every change; the user presses the switch | 0 | 7 |
| 101 Done | `test_features.py` in fail mode, v2's README and CLAUDE.md, the final report | V2-PROMPT 8 holds | 0 | 5 |

### G15. Answering from your phone (steps 102–105, about 20% of a window)

SPEC 11.1 and 11.2 (F2). After the switch, because it acts on the real data and needs v2 running for real. **Before its
brief, the user picks where phone and PC meet** (SPEC 11.2). With GitHub, steps 103 and 105 fall away: its own phone app
is used, and a free machine account that owns the repository, with a token for that repository only, stands in for the
pairing (so the phone gets notifications, and the PC's posts stay apart from the user's). The user makes that account.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 102 Needs you for the phone | `flows\phone.py`: `needs.json` in the meeting place after each change, only the questions and their choices | the snapshot matches Needs you; a strict app's stage carries nothing but its kind | 0 | 5 |
| 103 Pairing | Settings → The phone: a one-time 256-bit code and its QR picture, `state\phone\key`, Unpair (deletes key and paired device) | after Unpair, events signed with the old key are refused | 0 | 5 |
| 104 Answers from the phone | `flows.phone.sync` polling (in upkeep and server), canonical HMAC-SHA256 verification (`hmac.compare_digest`), applying events once each through `web.actions` with the same checks; refusals logged; "Answered from your phone" in the timeline; what was sent while the PC was off, applied in order by the first pass (E72) | every refusal case of SPEC 11.1 is a test; an answer applied twice does nothing; three days of messages arrive in order | 2 | 7 |
| 105 The phone app's proposal | the phone app as v2's own idea: its proposal, written with the phone block's prompt, for the user to approve like any app | the proposal waits on the Ideas page | 0 | 3 |

### G16. Trials (steps 106–108, about 19% of a window)

SPEC 5.13, RECIPE 20. The first group after the switch, and its first trials are the first idle work.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 106 Trials | `flows\trials.py`: the record, mechanical RECIPE 20.3 guard (refusing configs that weaken safety/privacy/sandbox/gates/pre-handover checks), building both ways in turn in `<data>\trials\<id>\` with hidden tests out of builder folders and run post-build with internet off, the numbers, the comparison by the rule written beforehand; its share of the quota | made-up numbers give better, no better and can't tell; a started trial's rule can't change; a trial config touching 20.3 is refused | 0 | 6 |
| 107 The test apps | 3 or 4 small, different apps (such as a page, a command-line tool, a library with awkward input, something with saved data): promises and hidden tests, each tried on one good and one faulty version | the hidden tests pass on the good version and fail on the faulty one; no builder's folder holds them | 1 | 7 |
| 108 Mad Scientist | the switch, its words and its robot (409 while running, never via phone, turned off with open trials stopped when Strict turns on); a small request built twice (Needs-you pick stage when both pass and differ; usual single run if trial share is spent), a large build by turns, only with a way that did well on the test apps within `[trials] most_quota`; new ways from the app's own records checked by the other family, winning app routine in `routine.json` | never offered for a strict app; only one of the two is handed over; off means no second build; turning Strict on stops open trials; a way that lost on the test apps, or cost too much there, is refused for a large build | 1 | 6 |

## Appendix: which lines each step pins

Line IDs are FEATURES.md's. A step's tests name each of its lines. Lines the user agreed to drop are
not built.

| Step | Lines |
|---|---|
| 01 Package and settings | E06, Z08, Z10, Z29, Z35. Dropped with the user's yes, not built: Z10 |
| 02 Files | F019, Z30 |
| 03 The copy of the live data | — (no v1 line; see the step) |
| 04 The inbox | I006–I007 |
| 05 Proposals | A021, F009, F016–F017, I004, I008 |
| 06 Apps | F002 |
| 07 Attachments | T001–T011, T014, T019, X039 |
| 08 Work items | B037, B046, B048, F010–F011, F015, N007. Dropped with the user's yes, not built: B037, B048 |
| 09 Plans and briefs | F012, F014 |
| 10 Timelines and runs | B030, E17, E20–E21, K001, K017, K019, S024, V007–V009. Dropped with the user's yes, not built: B030 |
| 11 State | Q056–Q057, Q059, Q061 |
| 12 Its own commits | E34, Z34 |
| 13 The action journal | E33 |
| 14 Usage readings | Q035–Q038, Q063 |
| 15 Claude's limits | F003, Q022–Q026, Q052–Q055, Q060, Q067–Q068, Q083–Q084, Q092–Q093 |
| 16 Other players' limits | G001–G002, G007, G023–G025 |
| 17 The gates | Q012–Q021, Q027–Q028 |
| 18 Windows and probes | G013, Q004–Q011 |
| 19 The user's activity | Q043–Q044, Q047, Z12, Z19 |
| 20 Phase descriptors | F004, F007–F008, R035–R036, S004, S010, S037 |
| 21 The queue | E39, E59, G003–G006, G008–G012, G014–G017, G032, G034, G046–G047, K004, Q029, Q039, Q041, Q045–Q046, Q062, X037 |
| 22 The run watcher | S025, S029 |
| 23 A Claude run: its files | R006, R019, R024, R028–R032 |
| 24 A Claude run: the process | B027–B028, R025–R027, Z20–Z21 |
| 25 An agy (Gemini) run | G026–G028, Q040, R020–R023, S012–S017 |
| 26 Shared starts | Q064, R039–R041, R043–R050 |
| 27 A pass, part 1 | E48, S026, S030, Z11, Z13–Z14, Z17, Z22 |
| 28 A pass, part 2 | Q058, Z04–Z07, Z09, Z15–Z16 |
| 29 Hooks | A019–A020, Q032–Q034, R007–R018, R033–R034, S008, S011, S032, X038, Z18 |
| 30 Engine API and Windows tasks | Z01–Z03, Z24 |
| 31 Stages and Needs you | E14–E16, N005–N006, N008–N011. Dropped with the user's yes, not built: N005 |
| 32 Replies | E09, E11, E65–E66 |
| 33 Do it now, Resume, per-app activity | E10, E12–E13, E67 |
| 34 Notifications | E32 |
| 35 Propose | I002–I003, I005, I009–I011 |
| 109 Guesses and open points | E77 |
| 110 The pretend user, and playing an app in words | E78, E80 |
| 36 Decide and approve | E42, E01–E02, I012, P035 |
| 37 The shelf and taste | E30, L009–L014, L038, S027 |
| 111 Learning from chats and use | E83 |
| 112 Suggestions | E82, E84 |
| 38 Rules | E58, B025–B026, F001, K003, K021, R001, U001, X001–X007, X010–X016, X018–X022, X041, X049, X052, X054, X056 |
| 39 Privacy and data rules | S001–S002, X008–X009, X017, X023–X024, X036, X040, X055 |
| 40 A rule from the conversation, and the privacy switches | E41, E31, E36, V001–V006, X025–X034, X066, X073 |
| 41 What it becomes | B001–B010, B041, B070, F013, R002–R005, S003, S031, Z25–Z26 |
| 113 The gates of an app: its tests and checks | E60 |
| 123 It starts, and what it reaches | — (no v1 line; see the step) |
| 114 No covered file beside a terminal | S033 |
| 125 The flow of a build | B044–B045, Q048–Q051 |
| 42 Form and plan | E37, E44, E81, E88, B033–B034, B040, B042–B043 |
| 115 Who checks, and the plan check | E19, E87, E89, B029, G019–G022, G030–G031, G033, G035–G040, X044–X046, X063 |
| 43 The guide book | S036, W010–W013, W015–W016, W028–W029, W031. Dropped with the user's yes, not built: W016 |
| 116 What the guide book asks | E43, E70, E79 |
| 44 Briefs | E40, E56, E85, B038–B039, B047, B049–B053, K020, R037–R038, S034 |
| 117 Acceptance tests | E45, E86 |
| 118 The group check and its fix | E38, E51 |
| 45 Steps | E46, B012, B016–B019, B031–B032, B035, B054–B055, R042, R051–R053, S028, S035 |
| 126 A first report | — (47's lines stay with 47; see the step) |
| 119 Blocked steps, calls and doubts | E68, B073, C008–C010, C030, N001–N004 |
| 46 Retries and unstuck | E47, G018, G029 |
| 120 Failures that aren't the step's | E63–E64 |
| 121 Plan changes | E49 |
| 47 Final check, fix and report | E52–E53, B020–B022, B036, B057 |
| 122 The two logs | E57, E61–E62 |
| 48 The manual | W001–W008, W014, Z28 |
| 124 The pretend user at the final check | — (no v1 line; see the step) |
| 49 The map | A027, F006, M001–M004, M007–M017, M037, W009 |
| 50 Map runs and the draft | E03, M025–M034, M049, M052–M054, P010, S021–S023. Dropped with the user's yes, not built: M033 |
| 51 Changes: asking | C011–C012, C017, C020–C021, C024–C026, T012–T013, T022 |
| 52 Changes: settling | E54, C001–C007, C013–C016, C018–C019, C028, I001, M035–M036, P001, Q001–Q002, S038–S039, W017, X042, X057 |
| 53 Three looks | L001–L008, L016, L018, L021–L025, X050–X051 |
| 54 The pick and the design | E05, E18, L015, L017, L019–L020, L027, L029–L031, L036–L037, L039 |
| 55 The app's copies | E74, P013–P016, P021, P061, X035, X053 |
| 56 Hand-over | A017, B011, B013–B015, B056, B058–B061, E04, M005–M006, P005, P007, P011, P017–P020, P022–P027, P033–P034, P036, P042, P044, P046–P047, P051–P053, P058, S005–S007, W018, Z27 |
| 57 Requests | E55, K002, P002–P004, P006, P008–P009, P012, Q003 |
| 58 Audits: setup and refresh | A002, A004–A007, A012, A016, A018, A022–A026, A028, S009 |
| 59 Audits: checks and growth | E73, B023–B024, A001, A003, A008–A011, A013–A015, A030–A031, Q030–Q031, Q042, Z36 |
| 60 Add a folder | P028–P032, S018–S020, X047–X048 |
| 61 Costs | E50, E69, K005–K016, X043 |
| 62 The server | S042–S052, S054, U002, U012, U024–U025, U028, U030, Z23, Z31. Dropped with the user's yes, not built: S042, U012, U024 |
| 63 Side panel and live | E22, F018, K022, K025, K027, Q072, Q074–Q076, Q082, Q086, Q090, Q096–Q100, S055, U004, U017–U022 |
| 64 Home | E29, E71, N012, U011, U016, U029 |
| 65 Ideas and an idea | A032, G041, I013–I025 |
| 66 Apps and an app: top and conversation | E27, P038–P040, P048, P050, P055–P057, U023, U026–U027, V010–V011 |
| 67 An app: Work and Map tabs | B062–B069, B071–B072, B074–B079, I026–I029, L026, L028, L032–L035, M038–M039, M041–M042, M047–M048, M055–M056, M058, Q077–Q081, Q087, W019–W027, W030, W032–W033. Dropped with the user's yes, not built: B066 |
| 68 An app: About tab and the paperclip | A029, A033–A036, T015–T018, T020–T021, T023–T025, X058–X062, X064–X065 |
| 69 Settings and Activity | E25, G042–G045, I030, K018, K023–K024, K026, K028–K029, Q065–Q066, Q069–Q071, Q073, Q085, Q088–Q089, Q091, Q094–Q095, Q101–Q102, S053, S056, U003, Z32 |
| 70 Actions on an app | C022–C023, C027, C029, M045–M046, M050–M051, P037, P041, P043, P045, P049, P054, P059–P060, R054–R061, X067–X072, X074 |
| 71 Take it back | — (no v1 line; see the step) |
| 72 Build and base | E07, S040–S041, U013–U015, Z33 |
| 73 Side panel and Home | E28, F005, U005–U010. Dropped with the user's yes, not built: U005, U007 |
| 74 Ideas and an idea | — (no v1 line; see the step) |
| 75 Apps and the conversation | — (no v1 line; see the step) |
| 76 Work tab and picker | — (no v1 line; see the step) |
| 77 The map stage | M018–M024, M040, M043, M057 |
| 78 The map's look | E26, M044 |
| 79 About, Settings, Activity | — (no v1 line; see the step) |
| 80 Phone width and appearance | — (no v1 line; see the step) |
| 81 Journal and reducer | E08 |
| 82 Prompt and notes | — (no v1 line; see the step) |
| 83 Reading v1 | — (no v1 line; see the step) |
| 84 Facts | — (no v1 line; see the step) |
| 85 Forward: check, resolve, copy | — (no v1 line; see the step) |
| 86 Forward: move, rewrite, seed | E23 |
| 88 On the real copy | — (no v1 line; see the step) |
| 89 Try v2 | — (no v1 line; see the step) |
| 90 Look 1 | — (no v1 line; see the step) |
| 91 Look 2 | — (no v1 line; see the step) |
| 92 Look 3 | — (no v1 line; see the step) |
| 93 The pick and the design | — (no v1 line; see the step) |
| 94 Look step: shared styles | — (no v1 line; see the step) |
| 95 Look step: ideas and apps | — (no v1 line; see the step) |
| 96 Look step: the rest | — (no v1 line; see the step) |
| 97 Shadow passes | — (no v1 line; see the step) |
| 98 Comparing decisions | E24 |
| 99 A day side by side | — (no v1 line; see the step) |
| 100 The switch and going back | — (no v1 line; see the step) |
| 101 Done | — (no v1 line; see the step) |
| 102 Needs you for the phone | — (no v1 line; see the step) |
| 103 Pairing | — (no v1 line; see the step) |
| 104 Answers from the phone | E35, E72 |
| 105 The phone app's proposal | — (no v1 line; see the step) |
| 106 Trials | — (no v1 line; see the step) |
| 107 The test apps | E75 |
| 108 Mad Scientist | E76 |

## Appendix: what each step needs

RECIPE 21.2, for every step that isn't built yet. `v2\checks\plan_order.py` reads this table and the steps above, and `test_plan_order.py` runs it: a step may
need only a step that is built before it, or a module that is there or that such a step makes. A step that is changed gets its row changed too.

**Built in this order:** G6, G6b, G7, G8, G9, G10, G12, 89, G14, G16, 90–96, G15.

| Step | Needs |
|---|---|
| 41 What it becomes | `flows.rules`, `engine.wsl` |
| 113 The gates of an app: its tests and checks | 41, `engine.wsl`, `store.work` |
| 123 It starts, and what it reaches | 41, 113 |
| 114 No covered file beside a terminal | 41, 113, `flows.reads`, `flows.approval`, `flows.needs`, `engine.patterns` |
| 125 The flow of a build | 41, `flows.approval`, `flows.reads`, `flows.learn`, `engine.phases`, `engine.queue` |
| 42 Form and plan | 41, 113, 125, `flows.maps` |
| 115 Who checks, and the plan check | 42, 113, 125, `engine.queue`, `flows.privacy` |
| 43 The guide book | 42, 115, 125, `flows.maps`, `flows.rules`, `flows.privacy` |
| 116 What the guide book asks | 41, 42, 43, 113, 115, `flows.wishes`, `flows.rules` |
| 44 Briefs | 42, 43, 115, 125, `flows.maps`, `store.work` |
| 117 Acceptance tests | 44, 113, 114, 115, 125 |
| 118 The group check and its fix | 44, 113, 114, 115, 117, 125 |
| 45 Steps | 44, 113, 114, 117, 123, `engine.bases` |
| 126 A first report | 45, 115, 117, 118 |
| 119 Blocked steps, calls and doubts | 45, 118 |
| 46 Retries and unstuck | 45, 115, 119 |
| 120 Failures that aren't the step's | 45, 46, 113 |
| 121 Plan changes | 42, 44, 115, 117 |
| 47 Final check, fix and report | 45, 115, 117, 118, 126 |
| 122 The two logs | 47, 118, `store.runs` |
| 48 The manual | 43, 47 |
| 124 The pretend user at the final check | 47, `flows.wishes` |
| 50 Map runs and the draft | `flows.maps`, `store.journal`, 118 |
| 51 Changes: asking | 45, 50 |
| 52 Changes: settling | 51, 50, 118, 121 |
| 53 Three looks | 42, `flows.wishes`, `flows.pictures` |
| 54 The pick and the design | 53, 52, `flows.taste` |
| 55 The app's copies | `flows.reads`, `flows.privacy`, `store.apps` |
| 56 Hand-over | 55, 47 |
| 57 Requests | 55, 56, 113, 118 |
| 58 Audits: setup and refresh | 55, `flows.approval` |
| 59 Audits: checks and growth | 58, 44, 47 |
| 60 Add a folder | 55 |
| 61 Costs | 121, `store.runs` |
| 63 Side panel and live | `web.server`, `flows.needs` |
| 64 Home | 63, `flows.shelf` |
| 65 Ideas and an idea | 63, `flows.wishes`, `flows.approval` |
| 66 Apps and an app: top and conversation | 63, 55 |
| 67 An app: Work and Map tabs | 66, 43, 45, 48, 50, 53, 54, 56, `flows.suggestions` |
| 68 An app: About tab and the paperclip | 66, 57, 59, 61, `flows.privacy`, `flows.rule_card` |
| 69 Settings and Activity | 63, 122, `flows.learn` |
| 70 Actions on an app | 67, 68, 52, 56, 57, 59 |
| 71 Take it back | 65, 70, `store.journal` |
| 73 Side panel and Home | 63, 64, `web.server` |
| 74 Ideas and an idea | 65, 73 |
| 75 Apps and the conversation | 66, 70, 71, 73 |
| 76 Work tab and picker | 67, 70, 75 |
| 79 About, Settings, Activity | 68, 69, 70, 75 |
| 80 Phone width and appearance | 74, 75, 76, 79 |
| 84 Facts | `migrate.v1` |
| 85 Forward: check, resolve, copy | 84, 55, `migrate.v1` |
| 86 Forward: move, rewrite, seed | 85, 50, 53, 58 |
| 88 On the real copy | 86, 80, `migrate.copy_data` |
| 89 Try v2 | 80, 88 |
| 97 Shadow passes | 86, `engine.decide` |
| 98 Comparing decisions | 97, 69 |
| 99 A day side by side | 98 |
| 100 The switch and going back | 88, 99, `engine.schedule` |
| 101 Done | 100 |
| 106 Trials | 45, 47, 113, 117, 122 |
| 107 The test apps | 106 |
| 108 Mad Scientist | 106, 107, 57, 68 |
| 90 Look 1 | 89 |
| 91 Look 2 | 89 |
| 92 Look 3 | 89 |
| 93 The pick and the design | 90, 91, 92 |
| 94 Look step: shared styles | 93 |
| 95 Look step: ideas and apps | 94 |
| 96 Look step: the rest | 94 |
| 102 Needs you for the phone | 101, `flows.needs` |
| 103 Pairing | 101, 69 |
| 104 Answers from the phone | 102, 103, 70 |
| 105 The phone app's proposal | 104, `flows.proposal` |

## What is checked at the end (V2-PROMPT 8)

- `test_features.py` in fail mode: every keep and change line, and every E and Z line, is named by a
  passing test, or by a check script for what a test can't run headless (the Windows tasks, the
  desktop shortcut, the switch).
- The migration's facts on the made-up folder and the real copy (steps 86 and 88).
- A day side by side with no unexpected difference (step 99).
- No module over 1,500 lines; the user approved the guide, the looks and the switch.

## Checked by Gemini 4 Neon (2026-12-17)
- Added `v2/local.toml` to `.gitignore` and `reply` config keys in step 01 so personal deny-list entries can't be committed.
- Reassigned 32 misplaced engine/flow lines in the appendix (and updated their step line counts): moved `Q012–Q021, Q027–Q028` from step 18 to step 17 (matching step 17's "Done when"); moved `S029` (22), `S030` (27), `S031` (41), `S034` (44), `S036` (43) out of step 62; moved `Q056–Q057, Q059, Q061` (11), `Q063` (14), `Q054, Q060` (15), `Q047` (19), `Q039` (21), `Q040` (25), `Q064` (26), `Q058` (28) out of step 69; moved `R041` out of step 70 into step 26; moved `G029` (46) and `B022` (47) out of step 42.
- Aligned steps 19, 23, 27, 29, 32, 62, 83, 97, 100, 103 and 104 with the SPEC.md fixes: added `engine\wsl.py` in step 19, per-run gate files and `current_reply.json` in steps 23/27/32, hook data-root resolution in step 29, safe `/manual/...` and `POST /api/attach/...` in step 62, replaced the missing "inventory's careful list" reference in step 83 with `SPEC 9.4`, replaced in-memory shadow migration in step 97 with metadata-only temp staging + `lock.json` skip, added Ubuntu `~/.gemini/config/hooks.json` in step 100, and added key deletion on Unpair and canonical HMAC-SHA256 + `flows.phone.sync` in steps 103–104.


## Checked by Claude Opus 5.5 (2026-12-17), reviewing Gemini's check
- Nothing to change. Every FEATURES line is pinned by exactly one step in the appendix, and each step's Lines column equals its appendix count; the lines Gemini moved now sit with the step that builds them.

## Checked by Gemini 4 Neon (2026-12-17), reviewing 5e82f33
- Updated the step total in Cost from 668% to 670% (matching step 40's +2%).
- Updated steps 67, 68, 70 and 79 so the Map tab's "Read the manual" and About's Privacy and Gemini switches (with server-verified loosening confirmation and 409 while running) are built in the view models, actions and TypeScript pages.

## Checked by Gemini Neon (2026-12-25)
- Raised step 33 from 8% to 10% (G4: 28% → 30%) and named all eight finished modules E67 touches (`runs`, `phases`, `claude`, `agy`, `wsl`, `trigger`, `calibrate`, `bases`): 8% is too low for E10/E12/E13 plus retrofitting eight finished modules and their tests (G4's brief should keep E10/E12/E13 lean since G3 already built `api.start_task`/`pause`/`resume`/`pin_run_now`, or split E67 if it grows past 10%).
- Fixed the Cost table math: `225` and `170` were slightly below one-third of `687` (`229`) and `514` (`171`), and the totals rounded differently; with step 33 at 10%, the columns now add up exactly (`689 + 180 + 230 + 45 = 1,144`, about 11.4 windows; `516 + 144 + 172 + 45 = 877`, about 8.8 windows), and noted the RECIPE 4.6/19.3 distinction for app estimates.
- Aligned step 32 (pending-reply guard and safe journal revert), R1 after G4, step 46 (full E64 scope) and G15 (GitHub machine account + repo-scoped fine-grained PAT) with SPEC.md and RECIPE.md; verified all 105 step `Lines` counts and appendix IDs match FEATURES.md (940 lines, 0 missing/extra/duplicate).

## Checked by Gemini Neon (2026-12-25), reviewing 4eca2d5
- Verified all PLAN sums and counts: all 16 group headers match their step sums (`711%` total across 108 steps, `538%` after G3; briefs `192` / `156`; fixes `237` / `179`; real checks `45`; totals `1,185` ≈ `11.9` windows and `918` ≈ `9.2` windows), and every step's `Lines` column and appendix ID matches `FEATURES.md` (944 lines: 832 + 36 + 76, 0 missing/extra/duplicate).
- Updated the intro's stale "come last" / "G15 comes after the switch" lines to match "The order after the switch" (G16, steps 90–96, then G15).
- Added E73/E74 UI wiring mentions in steps 70 (audit update actions) and 79 (About tab TypeScript) so those builders don't miss them, and aligned steps 106 and 108 with SPEC 5.13's mechanical RECIPE 20.3 guard, hidden-test isolation, Needs-you pick stage, `routine.json` and Strict-on cancellation.

## Checked by Gemini Neon (2026-12-26), reviewing a17914d
- Verified all PLAN sums, line counts and FEATURES coverage: all 16 group headers match their step sums (`751%` total across 112 steps, `548%` remaining after G4; briefs `192` / `144`; fixes `250` / `183`; real checks `45` / `40`; totals `1,238` ≈ `12.4` windows and `915` ≈ `9.2` windows), and every step's `Lines` column and appendix ID matches `FEATURES.md` (955 lines: 832 + 36 + 87, 0 missing/extra/duplicate). Added a note under Cost clarifying that the briefs row includes the conductor's brief-time 20.5 trial for v2 and 20.7 runs in the app.
- Fixed G5/G6 step boundaries and wording: moved `wishes.json` / `suggestions.json` hand-over and drawings cleanup cleanly into step 36 (`approve`); placed the sandboxed final-check pretend-user runner in `flows\wishes.py` (step 110, called from step 47 so `build.py` stays under 1,500 lines); fixed the misplaced `"Ideas this opened"` clause in step 45; and aligned steps 109–112 with the hardened SPEC 5.14 privacy and cost rules (noting step 111 builds E81's summarizer while step 42 pins E81).
- Added the missing G9/G10 UI and server wiring for E78, E79, E83 and E84 in steps 62 (`GET /idea/<key>/file/<path>` PNG drawings), 67/76 (guide book "only what v2 decided" filter and Work-tab suggestions), 68/79 (About suggestions list), 69/79 (Settings → About you "added lately", Change/Delete and chats/use switches), and 70 (suggestion yes/no+reason and changing a `knew` point).
