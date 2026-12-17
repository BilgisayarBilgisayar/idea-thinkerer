# Idea thinkerer v2: the plan

Written for the builders (Claude builds, Gemini checks each brief) and for the user's approval. It
puts `SPEC.md` in order: 95 steps in 14 groups. One brief covers each group. Every step is
at most about 10% of a 5-hour window. The migration and the side-by-side run come last.

## How each step goes

1. **Brief first.** Before a group starts, Claude writes its brief (`v2\steps\Gn-brief.md`) from this
   plan, SPEC.md and the FEATURES lines the group pins. Gemini checks the brief (V2-PROMPT 7) before
   any step of the group runs.
2. **Tests first.** A step writes its tests, then its code. Each test names the FEATURES line it pins
   (`"""Q014: ..."""`). The appendix lists the lines each step pins: every keep and change line
   has a step, assigned by its area and the v1 function it lives in.
3. **Green.** All of v2's tests pass (`python -m unittest discover -s v2\tests`, and from G10 on
   `node --test` in Ubuntu). No file is over 1,500 lines. Tests are headless and cost no quota.
4. **Report and commit.** `v2\steps\NN-report.md` says what was built, what v1 code was reused and
   why, and anything left. The diff is scanned for private data, then committed as one commit on
   branch `v2` and pushed.
5. **Who.** Steps run on Claude Sonnet. A step that fails twice is retried on Opus. Each step is one
   session (or one run) with its brief, the step's lines and the files it names.

**Done means, for every step:** its tests and all earlier tests pass; every line the appendix gives it
is named by a test; its module sizes hold; its report is written and committed. The column "Done
when" adds what is specific to the step.

**Cost.** The steps add up to about 610% of a 5-hour window (about 6.1 full windows).
The 14 briefs add about 0.8 more, and their checks use Gemini's quota, not Claude's. The
estimates follow v1's own (`[costs]`: a step 4–5%, a brief 5–6%) and will be measured as the work
goes. Nothing here runs before the user approves the guide.

**If the user decides otherwise** on a D proposal or an open decision, the brief of the group
concerned changes. A drop the user refuses becomes a keep line of the same step, at about 1% for each
line.

## The steps

### G1. Foundations (steps 01–03, about 16% of a window)

The package, files, and the copy of the live data to build against.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 01 Package and settings | `v2\thinkerer\` with `__main__.py` (every command and flag of SPEC 4.1, checked one way), `context.py`, `config.py` (`config.default.toml` from v1's `config.toml`, the merge, one clamp per kind of limit, `looks` defined). `test_sizes.py`, `test_privacy.py`, `test_features.py` (report mode: lists lines no test names yet) | `python -m thinkerer --help` lists every command; a bad flag combination exits with v1's message; the three meta tests run | 5 | 6 |
| 02 Files | `store\files.py`: atomic write, `read_json` with a default, line endings kept, `fresh()`, `safe()` paths (no `..`, no links, inside a root), a file lock | a crash mid-write (simulated) leaves the old file; CRLF survives an edit | 2 | 4 |
| 03 The copy of the live data | `migrate\copy_data.py` and `copy-data` (SPEC 9.1). Run once by hand into `v2-data\` after the tests pass | `v2-data\COPIED.md` lists what was copied and skipped; a test shows the source is never written and every skip rule holds | 0 | 6 |

### G2. Storage (steps 04–11, about 44% of a window)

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
| 11 State | `store\state.py`: lock, checks, last decision, keep_going, run_now, hold, meta alerts, settings | a stale lock (dead PID, 3 hours) is taken over; hold patterns match as v1's | 0 | 5 |

### G3. Engine (steps 12–28, about 102% of a window)

Scheduling, quota and runs, with fakes for Claude, agy and Windows.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 12 Usage readings | `engine\usage.py`: stream events, the statusline file, probe merges, age | v1's usage tests' cases pass | 4 | 4 |
| 13 Claude's limits | `engine\quota.py`: pace line, night hours, own windows and caps, Right now, Run now | v1's pace and cap cases pass; Run now ends at the reset | 15 | 7 |
| 14 Other players' limits | `engine\quota.py`: Gemini's and other players' limits, fresh quota, groups | v1's player limit cases pass | 7 | 5 |
| 15 The gates | `engine\decide.py`: pause, lock, spend zone, too close to the reset, the user active, wrap-up, ceiling, forced runs | each gate of SPEC 5.2 is one test named by its Q line | 0 | 7 |
| 16 Windows and probes | `engine\decide.py`: probes, starting a window, chat probes, the keep-going second chance, Run now, players' decisions | v1's decide tests' cases pass | 20 | 7 |
| 17 The user's activity | `engine\activity.py`: heartbeat, transcripts minus the app's own run folders (both prefixes while side by side), online, finding claude.exe | v2's run folders never count as the user's activity | 4 | 4 |
| 18 Phase descriptors | `engine\phases.py`: the `Phase` type, the registry, the run spec (writable, protected, wrap-up writable, model, effort, rules), prompt rendering | a fake phase produces v1's protected list for the same item | 8 | 7 |
| 19 The queue | `engine\queue.py`: bands, filters, holds, players assigned, holds by other players' limits; flows are fakes here | the band order of SPEC 5.3 and `--only`/`--target`/hold cases pass | 24 | 6 |
| 20 The run watcher | `engine\watch.py`: wrap-up and kill rules, silent thinking, runaway, lost connection, PAUSE, the user | every wrap-up and kill reason is a test with a fake clock | 1 | 6 |
| 21 A Claude run: its files | `engine\claude.py`: run settings (deny, allow, hooks, sandbox in Ubuntu), the gate file, the command line | the files for a step in Ubuntu match v1's for the same rules | 8 | 6 |
| 22 A Claude run: the process | `engine\claude.py`: the process, stream reader, current_run, logs, kill tree, Ubuntu login checks (fake claude script) | a fake run streams, wraps up and is killed as v1's tests expect | 7 | 7 |
| 23 An agy (Gemini) run | `engine\agy.py`: its gate hook install, settings, IDLE_RUNNER, quota reading, log checks, files changed outside | v1's gemini_run and agy_gate cases pass with a fake agy | 13 | 7 |
| 24 Shared starts | `engine\bases.py`: saving a base, forking it, keep-warm pings and their limits | v1's base cases pass | 10 | 5 |
| 25 A pass, part 1 | `engine\trigger.py`: lock, recovery of lost runs, half-done approvals, pruning logs, the internet check, upkeep calls, plan, decide, probe | a pass with fakes logs v1's decisions for v1's cases | 6 | 7 |
| 26 A pass, part 2 | `engine\trigger.py`: the run loop, records, chaining, STATUS.md, crash handling, `--dry-run`, `--status`, `--calibrate` | a crash outside a run writes its notice; a keep-going build chains | 7 | 6 |
| 27 Hooks | `v2\hooks\`: gate.py, agy_gate.py, heartbeat.py, statusline.py, with their tests, writing to v2's data root | v1's gate tests' cases pass | 24 | 5 |
| 28 Engine API and Windows tasks | `engine\api.py` (queue, next chance, now, start a task, pass, pause, resume) and `engine\schedule.py` | `api.queue` equals the pass's queue for the same data; task XML matches v1's settings | 4 | 6 |

### G4. Stages, Needs you and replies (steps 29–31, about 20% of a window)

The registry every flow reports to, and the answers at once.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 29 Stages and Needs you | `flows\registry.py`, `flows\needs.py`: the Flow protocol, urgency order, problems as stages, the completeness tests of SPEC 7 (with fake flows until each flow joins) | the registry test fails for a flow or a user-waiting stage left out | 9 | 6 |
| 30 Replies | `engine\lanes.py` and `flows\reply.py`: the lane, its gates, the reply run and its parse, When, the app's note when a gate holds | every gate row of SPEC 5.6 is a test; the parse rejects a reply without Outcome | 2 | 8 |
| 31 Do it now, Resume, per-app activity | Do it now from a reply or its button, Resume's two choices, `app`/`work` on runs for Right now and Last done | Resume → Run now skips only the spend zone and the idle wait | 3 | 6 |

### G5. Ideas and rules (steps 32–36, about 35% of a window)

From an idea line to an approved app; the rules every run follows.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 32 Propose | `flows\proposal.py`: the propose task and prompt, settle, the inbox link, attachments moved, learning from decisions | a fake propose run writes a proposal that reads as PROPOSED | 6 | 7 |
| 33 Decide and approve | `flows\proposal.py`: revise, approve (an idea becomes an app: SPEC 3.3), reject, ask for changes, proposals about an app | a crash in the middle of an approval is finished by the next pass | 4 | 8 |
| 34 The shelf and taste | The shelf with Propose this and Give me ideas (D2), `flows\taste.py` | nothing is proposed without the user pressing Propose this (if D2) | 8 | 5 |
| 35 Rules | `flows\rules.py`: commands, internet, sites, tools, privacy, per work and per app, history, apply to all work, exec rules in prompts | v1's rules tests' cases pass; Apply to all work writes the rule once | 49 | 9 |
| 36 Privacy and data rules | `flows\rules.py`: never-read, extra_deny, data patterns, strict privacy, deny rules for runs | a strict app's data never appears in any run's allowed paths | 14 | 6 |

### G6. Build (steps 37–44, about 54% of a window)

The phases of a piece of work, form to report.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 37 What it becomes | `flows\form.py` and build environments (page, Windows program, Android app, emulator) | v1's buildenv cases pass | 20 | 6 |
| 38 Plan and checks | `flows\build.py`: form, plan (drawing the map), plan check by the other family (E19), skipped checks recorded | a Claude plan gets a Gemini check, a strict one gets 'skipped' with its reason | 50 | 8 |
| 39 The guide book | `flows\guide.py`: the guide phase, drafts, approval with the map, rule changes in the guide | an approved guide stays approved after a byte-identical migration | 9 | 7 |
| 40 Briefs | `flows\build.py`: brief and brief check, groups, efforts, drafts, map code lines | a brief never spans function and Look steps | 3 | 7 |
| 41 Steps | `flows\build.py`: step (with the shared start), ticks, BLOCKED, `flows\investigate.py` and calls | a blocked step gets INVESTIGATE.md and a Needs-you stage | 22 | 8 |
| 42 Unstuck and audits in work | unstuck by the other family, audits catch-up, the second check before the report | unstuck runs once per stuck step | 0 | 6 |
| 43 Final check, fix and report | final check (other family), final fix, report, keep-going behaviour | a Claude-built app's final check goes to Gemini or is skipped, never to Claude | 2 | 7 |
| 44 The manual | `flows\manual.py` | v1's manual cases pass | 10 | 5 |

### G7. Changes, looks and the map (steps 45–50, about 44% of a window)

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 45 The map | `flows\maps.py`: parse, render, edit operations, three-way merge, problems, tags | v1's maps tests' cases pass | 22 | 7 |
| 46 Map runs and the draft | draft save and discard, map runs for apps, what changed, Leave it out for map changes (E03) | Leave it out takes only that work's map changes out | 17 | 7 |
| 47 Changes: asking | `flows\change.py`: wishes, options, CHANGE.md, attachments to planned work, the change prompt | a wish while building pauses the build as v1's | 11 | 7 |
| 48 Changes: settling | one settle for work and apps, undo, snapshots, briefs set aside, bigger change offers, looks outcome, rule changes | v1's settle_change and settle_project_change cases pass through one function | 25 | 8 |
| 49 Three looks | `flows\looks.py`: the looks run (every screen), settle, pictures (`shots`), app looks | a looks run that writes DESIGN.md early has it removed | 15 | 7 |
| 50 The pick and the design | the pick with notes and combining, taste notes, a note that asks for a function goes through the change flow (E18), design, approval, try the app, the picker's data (E05) | a function note adds a function step before Look steps | 13 | 8 |

### G8. Apps, copies, requests and audits (steps 51–57, about 47% of a window)

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 51 The app's copies | `flows\handover.py`: ensure, refresh, view, problems, the strict copy check | v1's copies cases pass; `_claude` is used in place | 7 | 6 |
| 52 Hand-over | results, Put it in a new folder (registers a built-here app: E04), Update my folder, Leave it out, delivered results, folder checks by path parts | a sibling folder like `_claude-old` is accepted; one path for every result | 41 | 9 |
| 53 Requests | `flows\requests.py`: batches, the fresh copy, settle, try again, discard | v1's request cases pass | 9 | 7 |
| 54 Audits: setup and refresh | `flows\audits.py`: units by rule, setup proposal, setup run, refresh, notes | v1's audits cases pass | 15 | 7 |
| 55 Audits: checks and growth | verify, the two pins, grown folders (add or leave), Check now, audits in work folders | a grown folder can be left and leaves Needs you | 15 | 7 |
| 56 Add a folder | `flows\intake.py` (D16): names, checks, the copy first, then projects.toml | v1's intake cases pass, including the '..' and case fixes | 8 | 5 |
| 57 Costs | `flows\costs.py`: API-price cost of runs and chats, per app and per week, never opening strict folders | v1's costs cases pass; strict chats are never opened | 13 | 6 |

### G9. Server and view models (steps 58–66, about 65% of a window)

Every page's data as JSON, and every action.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 58 The server | `web\server.py`: routes, the shell, security headers, Origin and token, static files, the app file route, old URL redirects | v1's security cases pass (Origin null refused, paths refused) | 35 | 8 |
| 59 Side panel and live | `web\live.py`, `views\side.py`: dial, week column, chips, Gemini, cost, Now, counts (E22) | counts and Needs you agree in one view | 23 | 6 |
| 60 Home | `views\home.py`: tonight's sky data (D4), Right now and Last done, Needs you, Next without buttons (D18), the idea box | the fixture of every Needs-you case shows on Home | 4 | 6 |
| 61 Ideas and an idea | `views\ideas.py`, `views\idea.py`, their actions (add, edit, decide) | an approved idea's page sends you to its app | 15 | 7 |
| 62 Apps and an app: top and conversation | `views\apps.py`, `views\app.py`: covers, Right now and Last done, the Conversation tab | every app in the fixture is on Apps once | 13 | 7 |
| 63 An app: Work and Map tabs | the track, steps, guide book and manual, picker, design, hand-over, Earlier work, the map tab's data | each stage of the build flow shows on the Work tab | 53 | 9 |
| 64 An app: About tab | audits, rules (D9), files and attachments (D8), manual, cost, activity, requests and results | the About tab lists every attachment of the app | 21 | 6 |
| 65 Settings and Activity | `views\settings.py` (with held back: E25), `views\activity.py` | every setting v1 had is settable | 40 | 8 |
| 66 Actions on an app | messages (start a reply), map draft, undo, Leave it out, requests, hand-over, audits, pick, guide approval, answers | every action checks its input and target | 32 | 8 |

### G10. Pages in TypeScript (steps 67–74, about 52% of a window)

Drawn from the view models; tests on the fixtures (SPEC 2).

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 67 Build and base | `web\build.sh`, `main.ts` (router, fetch, notices, live), `parts.ts`, the fixture contract test | `node --test` runs in Ubuntu; the shapes test passes on both sides | 2 | 7 |
| 68 Side panel and Home | `side.ts`, Home with Tonight (D4) | Home draws every fixture | 7 | 6 |
| 69 Ideas and an idea | `pages\ideas.ts`, `pages\idea.ts` | the decision buttons post the right actions | 0 | 6 |
| 70 Apps and the conversation | `pages\apps.ts`, `pages\app.ts` Conversation | the reply's buttons and the message box work on fixtures | 0 | 7 |
| 71 Work tab and picker | the Work tab and `picker.ts` (one look at a time, keys, ticks: E05) | the picker steps with arrow keys and keeps each note | 0 | 7 |
| 72 The map | `map\*.ts`: the Board look, travel inside parts, editing and the draft | v1's mapstage cases pass on the new stage | 10 | 8 |
| 73 About, Settings, Activity | the About tab, `settings.ts`, `activity.ts` | every Settings choice posts | 0 | 6 |
| 74 Phone width and appearance | phone layout, day and night appearance, Not connected | pages fit 390 px wide | 0 | 5 |

### G11. The phone block (steps 75–76, about 9% of a window)

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 75 Journal and reducer | `blocks\phone-sync\reference\` and its tests (SPEC 11) | two devices, duplicates, out of order, a half-written line, clock skew | 1 | 6 |
| 76 Prompt and notes | `README.md`, `prompt.md`, `kotlin-notes.md` | a plan prompt can include it by name | 0 | 3 |

### G12. Migration (steps 77–82, about 41% of a window)

Last of the building: v1's data into v2's layout and back.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 77 Reading v1 | `migrate\v1.py` and a fixture builder shaped like today's data (every case in the inventory's careful list) | the fixture has each careful case | 0 | 7 |
| 78 Facts | `migrate\facts.py` over both layouts (SPEC 9.4) | facts of the fixture match a hand-written expected file | 0 | 6 |
| 79 Forward: check, resolve, copy | the checks, resolving apps (the dry-run table), copying whole | the dry run prints today's mapping as SPEC 9.2 lists it | 0 | 8 |
| 80 Forward: move, rewrite, seed | moving per app, rewriting paths, dropping bases, old shapes converted, timelines seeded, app.json, gitignore, the commits | facts(v1) == facts(migrate(v1)) | 0 | 8 |
| 81 Reverse and round trip | `migrate\reverse.py`, the round-trip test (E23), every idea, app, plan, conversation and look on a page after migration | facts(unmigrate(migrate(v1))) == facts(v1) | 1 | 8 |
| 82 On the real copy | `v2\checks\migrate_copy.py` run on `v2-data\`; its report | the report shows no lost fact on the real copy | 1 | 4 |

### G13. The looks of v2's pages (steps 83–90, about 53% of a window)

As for any app (V2-PROMPT 6.6): the user tries v2 on the copy, then picks.

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 83 Try v2 | a checklist page of what to try on `v2-data\`; fixes for what the user finds | the user has tried each function | 0 | 6 |
| 84 Look 1 | every page drawn in a first look (or DESIGN.md kept, if the user says so) | every page has a picture in look 1 | 0 | 7 |
| 85 Look 2 | the same in a second look | — | 0 | 7 |
| 86 Look 3 | the same in a third look | — | 0 | 7 |
| 87 The pick and the design | the pick (notes, combine), DESIGN-V2.md and the mock pages | the user approved the design | 0 | 6 |
| 88 Look step: shared styles | shared styles, side panel, Home | pages match the mocks | 0 | 6 |
| 89 Look step: ideas and apps | Ideas, an idea, Apps, an app | — | 0 | 7 |
| 90 Look step: the rest | picker, map, Settings, Activity | — | 0 | 7 |

### G14. Side by side and the switch (steps 91–95, about 28% of a window)

| Step | What it builds and tests | Done when | Lines | ≈ % |
|---|---|---|---|---|
| 91 Shadow passes | `shadow\`: the in-memory migration, a dry decision, pairing with v1's logs | a shadow pass writes only its record | 0 | 7 |
| 92 Comparing decisions | the classifier of expected differences, `SHADOW.md`, `/activity#shadow` | each expected kind of difference of SPEC 10 has a test | 1 | 6 |
| 93 A day side by side | install the shadow task; at least a day of v1's real decisions | a day with no unexpected difference | 0 | 3 |
| 94 The switch and going back | scripts for the switch and for going back (tasks, hooks, shortcut, port, agy hook, migration), each with a dry run that shows every change first | both scripts' dry runs list every change; the user presses the switch | 0 | 7 |
| 95 Done | `test_features.py` in fail mode, v2's README and CLAUDE.md, the final report | V2-PROMPT 8 holds | 0 | 5 |

## Appendix: which lines each step pins

Line IDs are FEATURES.md's. A step's tests name each of its lines. Lines marked drop are built
only if the user refuses the drop.

| Step | Lines |
|---|---|
| 01 Package and settings | E06, Z08, Z10, Z29, Z35. If the user agrees to drop them, these are not built: Z10 |
| 02 Files | F019, Z30 |
| 03 The copy of the live data | — (no v1 line; see the step) |
| 04 The inbox | I006–I007 |
| 05 Proposals | A021, F009, F016–F017, I004, I008 |
| 06 Apps | F002 |
| 07 Attachments | T001–T011, T014, T019, X039 |
| 08 Work items | B037, B046, B048, F010–F011, F015, N007. If the user agrees to drop them, these are not built: B037, B048 |
| 09 Plans and briefs | F012, F014 |
| 10 Timelines and runs | B030, E17, E20–E21, K001, K017, K019, S024, V007–V009. If the user agrees to drop them, these are not built: B030 |
| 11 State | — (no v1 line; see the step) |
| 12 Usage readings | Q035–Q038 |
| 13 Claude's limits | F003, Q022–Q026, Q052–Q053, Q055, Q067–Q068, Q083–Q084, Q092–Q093 |
| 14 Other players' limits | G001–G002, G007, G013, G023–G025 |
| 15 The gates | — (no v1 line; see the step) |
| 16 Windows and probes | Q004–Q021, Q027–Q028 |
| 17 The user's activity | Q043–Q044, Z12, Z19 |
| 18 Phase descriptors | F004, F007–F008, R035–R036, S004, S010, S037 |
| 19 The queue | G003–G006, G008–G012, G014–G017, G032, G034, G046–G047, K004, Q029, Q041, Q045–Q046, Q062, X037 |
| 20 The run watcher | S025 |
| 21 A Claude run: its files | R006, R019, R024, R028–R032 |
| 22 A Claude run: the process | B027–B028, R025–R027, Z20–Z21 |
| 23 An agy (Gemini) run | G026–G028, R020–R023, S012–S017 |
| 24 Shared starts | R039–R040, R043–R050 |
| 25 A pass, part 1 | S026, Z11, Z13–Z14, Z17, Z22 |
| 26 A pass, part 2 | Z04–Z07, Z09, Z15–Z16 |
| 27 Hooks | A019–A020, Q032–Q034, R007–R018, R033–R034, S008, S011, S032, X038, Z18 |
| 28 Engine API and Windows tasks | Z01–Z03, Z24 |
| 29 Stages and Needs you | E14–E16, N005–N006, N008–N011. If the user agrees to drop them, these are not built: N005 |
| 30 Replies | E09, E11 |
| 31 Do it now, Resume, per-app activity | E10, E12–E13 |
| 32 Propose | I002–I003, I005, I009–I011 |
| 33 Decide and approve | E01–E02, I012, P035 |
| 34 The shelf and taste | L009–L014, L038, S027 |
| 35 Rules | B025–B026, F001, K003, K021, R001, V001–V006, X002–X007, X010–X016, X018–X022, X025, X028–X034, X041, X047–X052, X054, X056, X066, X073 |
| 36 Privacy and data rules | S001–S002, X001, X008–X009, X017, X023–X024, X026–X027, X036, X040, X053, X055 |
| 37 What it becomes | B001–B010, B041, B070, F013, R002–R005, S003, Z25–Z26 |
| 38 Plan and checks | B022–B024, B029, B031, B033–B036, B038–B040, B042–B045, B047, B049–B053, B057–B058, B073, E19, G018–G022, G029–G031, G033, G035–G040, Q048–Q051, S028, X044–X046, X063. If the user agrees to drop them, these are not built: B029, G019–G022, G037–G040, X044–X046 |
| 39 The guide book | W010–W013, W015–W016, W028–W029, W031. If the user agrees to drop them, these are not built: W016 |
| 40 Briefs | K020, R037–R038 |
| 41 Steps | B012, B016–B019, B032, B054–B055, C008–C010, C030, N001–N004, R042, R051–R053, S033, S035 |
| 42 Unstuck and audits in work | — (no v1 line; see the step) |
| 43 Final check, fix and report | B020–B021 |
| 44 The manual | W001–W008, W014, Z28 |
| 45 The map | A027, F006, M001–M004, M007–M017, M037, M044, M053–M054, W009 |
| 46 Map runs and the draft | E03, M025–M034, M049, M052, P010, S021–S023. If the user agrees to drop them, these are not built: M033 |
| 47 Changes: asking | C011–C012, C017, C020–C021, C024–C026, T012–T013, T022 |
| 48 Changes: settling | C001–C007, C013–C016, C018–C019, C028, I001, M035–M036, P001, Q001–Q002, S038–S039, W017, X042, X057 |
| 49 Three looks | L001–L008, L016, L018, L021–L025 |
| 50 The pick and the design | E05, E18, L015, L017, L019–L020, L027, L029–L031, L036–L037, L039 |
| 51 The app's copies | P013–P016, P021, P061, X035 |
| 52 Hand-over | A017, B011, B013–B015, B056, B059–B061, E04, M005–M006, P005, P007, P011, P017–P020, P022–P027, P033–P034, P036, P042, P044, P046–P047, P051–P053, P058, S005–S007, W018, Z27 |
| 53 Requests | K002, P002–P004, P006, P008–P009, P012, Q003 |
| 54 Audits: setup and refresh | A002, A004–A007, A012, A016, A018, A022–A026, A028, S009 |
| 55 Audits: checks and growth | A001, A003, A008–A011, A013–A015, A030–A031, Q030–Q031, Q042, Z36 |
| 56 Add a folder | P028–P032, S018–S020 |
| 57 Costs | K005–K016, X043. If the user agrees to drop them, these are not built: K016 |
| 58 The server | S029–S031, S034, S036, S040–S056, U001–U002, U004, U012–U015, U024–U025, U028, U030, Z23, Z31. If the user agrees to drop them, these are not built: S042, U012, U024 |
| 59 Side panel and live | E22, F018, K022, K025, K027, Q072, Q074–Q076, Q082, Q086, Q090, Q096–Q100, U017–U022 |
| 60 Home | N012, U011, U016, U029 |
| 61 Ideas and an idea | A032, G041, I013–I025. If the user agrees to drop them, these are not built: G041 |
| 62 Apps and an app: top and conversation | P038–P040, P048, P050, P055–P057, U023, U026–U027, V010–V011 |
| 63 An app: Work and Map tabs | B062–B069, B071–B072, B074–B079, I026–I029, L026, L028, L032–L035, M038–M039, M041–M042, M047–M048, M055–M056, M058, Q077–Q081, Q087, W019–W027, W030, W032–W033. If the user agrees to drop them, these are not built: B066 |
| 64 An app: About tab | A029, A033–A036, T015–T018, T020–T021, T023–T025, X058–X062, X064–X065 |
| 65 Settings and Activity | E25, G042–G045, I030, K018, K023–K024, K026, K028–K029, Q039–Q040, Q047, Q054, Q056–Q061, Q063–Q066, Q069–Q071, Q073, Q085, Q088–Q089, Q091, Q094–Q095, Q101–Q102, U003, Z32 |
| 66 Actions on an app | C022–C023, C027, C029, M045–M046, M050–M051, P037, P041, P043, P045, P049, P054, P059–P060, R041, R054–R061, X067–X072, X074. If the user agrees to drop them, these are not built: P037 |
| 67 Build and base | E07, Z33 |
| 68 Side panel and Home | F005, U005–U010. If the user agrees to drop them, these are not built: U005–U007, U009–U010 |
| 69 Ideas and an idea | — (no v1 line; see the step) |
| 70 Apps and the conversation | — (no v1 line; see the step) |
| 71 Work tab and picker | — (no v1 line; see the step) |
| 72 The map | M018–M024, M040, M043, M057 |
| 73 About, Settings, Activity | — (no v1 line; see the step) |
| 74 Phone width and appearance | — (no v1 line; see the step) |
| 75 Journal and reducer | E08 |
| 76 Prompt and notes | — (no v1 line; see the step) |
| 77 Reading v1 | — (no v1 line; see the step) |
| 78 Facts | — (no v1 line; see the step) |
| 79 Forward: check, resolve, copy | — (no v1 line; see the step) |
| 80 Forward: move, rewrite, seed | — (no v1 line; see the step) |
| 81 Reverse and round trip | E23 |
| 82 On the real copy | Z34 |
| 83 Try v2 | — (no v1 line; see the step) |
| 84 Look 1 | — (no v1 line; see the step) |
| 85 Look 2 | — (no v1 line; see the step) |
| 86 Look 3 | — (no v1 line; see the step) |
| 87 The pick and the design | — (no v1 line; see the step) |
| 88 Look step: shared styles | — (no v1 line; see the step) |
| 89 Look step: ideas and apps | — (no v1 line; see the step) |
| 90 Look step: the rest | — (no v1 line; see the step) |
| 91 Shadow passes | — (no v1 line; see the step) |
| 92 Comparing decisions | E24 |
| 93 A day side by side | — (no v1 line; see the step) |
| 94 The switch and going back | — (no v1 line; see the step) |
| 95 Done | — (no v1 line; see the step) |

## What is checked at the end (V2-PROMPT 8)

- `test_features.py` in fail mode: every keep and change line, and every E and Z line, is named by a
  passing test, or by a check script for what a test can't run headless (the Windows tasks, the
  desktop shortcut, the switch).
- The migration round trip on the fixture and the real copy (steps 80–82).
- A day side by side with no unexpected difference (step 93).
- No module over 1,500 lines; the user approved the guide, the looks and the switch.

