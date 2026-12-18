# Idle-quota scheduler: spec

Status: **APPROVED on 2026-12-01.** Decisions D1 to D3 are in section 11.
- **Phase 0, done 2026-12-01:** see `checks\FINDINGS.md`. Its changes are folded into sections
  4.1, 4.2, 5.4 and 6.
- **Phase 1, done 2026-12-02:**
  - The runner is in `runner\`, with 36 unit tests.
  - The heartbeat hook is installed.
  - A forced manual run wrote `ideas\proposals\fea-teaching-sandbox.md` and used 1% of the
    5-hour window.
  - The scheduled task isn't installed yet (Phase 4), so nothing runs unattended.
- **Phase 2, done 2026-12-02:** see `checks\phase2-RESULTS.md`. A throwaway item went from plan through 3
  steps and a report. Its patches applied cleanly, including to a CRLF working tree, and both forced
  interruptions resumed. Two bugs were found and fixed. Throwaway items are marked `Origin: test`
  and are never recorded as your decisions.
- **Phase 3, done 2026-12-02:** see `checks\phase3-RESULTS.md`. Proposing, setting up and refreshing
  audits all worked on a throwaway repo:
  - only `.claude_audits\` changed
  - the private file stayed private
  - two bugs were found and fixed
- **Phase 4, built 2026-12-02:**
  - `runner\schedule.py` installs, shows and removes the scheduled task. It was tested with a
    throwaway task that ran `--status` hidden, with result 0.
  - `--calibrate` compares measured costs with the `[costs]` estimates.
  - The audit findings were fixed: the second activity signal, crash handling, the placeholder
    check, a single `SETUP_KIND`, and log pruning.
  - 72 unit tests.
- **Live since 2026-12-02 21:12.**
  - The go-live work is in commit `6d2173c`. This project's audits were refreshed and it's
    registered in `projects.toml`.
  - The scheduled task "Claude idle scheduler" is installed. Its first trigger exited with result 0
    and skipped because the reset was 3 h 27 min away.
- **After go-live:**
  - check the v1 definition of done (section 9) after 3 days: done 2026-12-10, all met except an
    unattended audit refresh
  - run `--calibrate` and update `[costs]` after about a week: done 2026-12-10 (brief, extra step,
    step)
  - decide D2 again after the first week of logs: you revised it on 2026-12-03 (section 11)
- **Build steps with commands, 2026-12-09 to 12-10:** build steps run inside Ubuntu's sandbox and
  test their own work, and every idea has its own rules. Built in seven parts (section 8), now all
  in section 6.
- **The map, agreed 2026-12-11:** a map of each project's parts, audits kept current while an app
  is built, and a page for every project, with requests that come back as branches. The design is
  in 5.8 (`PRODUCT.md` section 10); it is built in seven parts (section 8). Parts 1 to 6 were built
  on 2026-12-11; part 7 (the map's look) on 2026-12-12: four looks you switch between on the Map
  tab, on trial for about a week before you pick one.
- **The app's own copy, 2026-12-11:** after the first real runs you decided that the app never
  writes in your folders. It works on its own copy of each project, a project and the work on it
  share one page, and finished work goes to a new folder the first time and into that folder after
  your OK later. This replaces D1, D3 and the branches of 5.8; it is in 5.9 (`PRODUCT.md` section 11).

Based on [DESIGN-NOTES.md](DESIGN-NOTES.md). Once you approve this spec, it wins wherever the two
differ.

## 1. What it does

Shortly before each 5-hour usage reset, a background job uses quota that would otherwise be lost
for work you've approved. It turns your ideas into proposals, builds approved ones in a sandbox
and refreshes stale audits. It never takes the 5-hour window past 90%, it keeps pace with the
weekly limit, and it stays out of your way while you're using Claude.

## 2. How you use it

| To | Do this |
|---|---|
| Add an idea | Add a line to `ideas\inbox.md`, in Turkish or English. One rough line is enough. |
| Give an idea, a proposal or approved work files | In the web UI, press 📎 under the idea (or on the proposal's or the work's page). Upload files or copy a folder from this PC, with a comment on each (5.6). |
| See what's going on | Open the web UI (the "Idea thinkerer" desktop shortcut). Home lists what needs you; the side panel always shows the 5-hour and weekly budget and what's running (5.7). `STATUS.md` has the same as text. |
| Approve or reject a proposal | In `ideas\proposals\<idea>.md`, set `Status:` to `APPROVED` or `REJECTED`. When you reject one, write the reason under "Your notes". |
| Ask for changes to a proposal | Set `Status: REVISE` and write what to change under "Your notes". |
| Order approved work | Set `Priority:` in the proposals (1 goes first). |
| Take a finished result | A new app: on its page, "Take the result": it has already been copied to `C:\Projects\<name>` with a `CLAUDE.md`. Open it in VS Code with the button and paste the line shown into a new chat. Work on one of your projects (an idea or requests): on the project's page, Requests tab, press **Put it in a new folder** the first time and **Update my folder** after that (5.9). |
| Pause everything | Create an empty file named `PAUSE` in `C:\Projects\_claude\`. Delete it to resume. |
| Change limits or models | Edit `config.toml` (defaults are in appendix A). |

## 3. Folder layout (`C:\Projects\_claude\`)

```
DESIGN-NOTES.md        the agreed design
SPEC.md                this file
STATUS.md              generated after every trigger; start here
PAUSE                  (optional) its presence stops all idle runs
config.toml            limits, timings, models
projects.toml          registered projects: path, git or not, extra deny rules, privacy and other rules (6)
ideas\
  inbox.md             your raw ideas (idle runs only read it)
  about-me.md          your profile (idle runs only read it)
  learned.md           what idle runs learned from your decisions
  proposals\<slug>.md  one proposal per idea
  attachments\         files you attached to an idea (idea-<hash>\) or a proposal (<slug>\) (5.6)
lab\<slug>\            one sandbox per approved item (layout in 5.3)
copies\<name>\         the app's own copy of each registered project, with its audits (5.9; git-ignored)
projects\<name>\       each project's map, conversation, requests and finished work (5.8, 5.9)
runner\                scheduler code, prompts, hook scripts, tests
state\                 machine-written: usage cache, heartbeat, lock, proposal states,
                       ubuntu.json (whether Ubuntu is ready for build steps, section 6)
logs\<date>\           full stream log and decision record of every trigger and run
```

## 4. When it runs

### 4.1 Trigger
A Windows scheduled task starts `runner\idle_runner.py` through `pythonw.exe` every 15 minutes,
only while you're logged on and the PC is awake. It never wakes the PC. It also runs on battery
when `run_on_battery = true`, which is the default. Without that, Windows' default keeps the task
queued and never starts it while the laptop is unplugged. Most triggers check the gates and exit in
about a second without calling Claude.

A second task, "Claude idle scheduler (wake)", runs `idle_runner.py --soon wake` about a minute
after you log on, unlock the PC or wake it from sleep (Power-Troubleshooter event 1). Your request
of 2026-12-05: these interrupt as much as turning the PC on, so the scheduler checks afresh instead
of waiting for the next 15-minute mark. `schedule.py install` installs and `uninstall` removes both.

**Sleep, shutdown and power loss.** A run frozen by sleep goes on when the PC wakes. Its 45-minute
limit is wall-clock time, so a long sleep usually ends it with a wrap-up, and a usage reading from
a window that reset while the PC slept no longer stops it (`claude_run.fresh`). A run killed by a
shutdown or a flat battery leaves `state\current_run.json` behind. The next pass finds it with its
process gone and records the run as "stopped unexpectedly" (`idle_runner.recover_lost_run`):
- the item gets a note and an interrupted last run, so the next run checks the files first
- a brief that was half-written becomes its draft
- it doesn't count as a failed try

Files already written stay. Only the run's unsaved work is lost.

### 4.2 Reading usage
The runner uses three sources:

1. **The run stream.** Every idle run uses `--output-format stream-json`, and the runner reads
   rate-limit events from it as they arrive: used % and reset time for the 5-hour and 7-day
   windows. The latest reading goes to `state\usage.json`. Phase 0 measured how this works: a run
   reports once at the start and again whenever the value changes, in 1% steps, and the runner
   always uses the latest report.
2. **Probes.** When the cached reading is more than 15 minutes old and a decision depends on it,
   the runner sends a minimal headless request (Haiku, no tools) to get a fresh reading. It only
   probes when a 5-hour window is known to be active, so a probe never starts a new window.
   **While you use Claude Code** (activity in the last 20 minutes), it also probes every 30 minutes
   (`chat_probe_minutes`, 0 = off; the user's choice of 2026-12-10), because your chats in the VS
   Code extension report no usage (5.7). This check runs while idle runs are paused too, since it
   reads usage and does no work. It happens before every other gate except the lock.
3. **An activity heartbeat.** A tiny hook in your user settings writes the time of your latest
   Claude Code activity to `state\heartbeat` on each prompt, tool call and stop. It holds no
   usage numbers. It tells the runner whether you're active, and that a window must have started
   even when no reading exists yet. Idle runs don't trigger it, because they ignore user settings
   (see section 6).

4. **Claude Code's session files** (`~/.claude/projects/*/*.jsonl`), added in Phase 4. Claude Code
   writes them on every message, without any hook, and idle runs never write one. Only their
   modification times are read. The runner uses the newer of these and the heartbeat. If the
   session files are more than 10 minutes newer than the heartbeat, `STATUS.md` warns that the
   heartbeat hook looks broken.

A 5-hour window counts as active if the cached reset time is still in the future, or if the
heartbeat is newer than the last known reset. In the second case the reset time is unknown, so
the runner probes.

**Known gap:** usage on claude.ai (web or phone) doesn't trigger the heartbeat. In a window where
that is your only use, the runner doesn't know a window is active and skips it. Skipping is the
safe way to fail here.

**Former build blocker, now cleared:** Phase 0 confirmed that headless runs report usage. The
evidence is in `checks\FINDINGS.md`.

### 4.3 Gates
A run starts only if every gate passes:

| Gate | Default |
|---|---|
| There's no `PAUSE` file, and no other idle run holds the lock | |
| A 5-hour window is active, and its reset is 12 to 60 minutes away (the "spend zone") | `spend_zone_minutes = 60`, `min_minutes_left = 12` |
| You haven't used Claude Code for 20 minutes | `user_idle_minutes = 20` |
| The 5-hour headroom (85%, the wrap-up point, minus current usage) covers the chosen task's cost estimate, so the task can finish before wrap-up | estimates start at 3–10% and are recalibrated from logs |
| Weekly usage is below the pace line (4.5) and below its ceiling (98%, or 90% if you choose) | `weekly_ceiling = 98` |

### 4.4 Stopping
| When | What happens |
|---|---|
| 5-hour usage reaches **85%**, or 10 minutes are left before the reset, or the run has gone 45 minutes, or you start using Claude Code | **Wrap-up.** A PreToolUse hook blocks every tool call except saving `PROGRESS.md` and the step report, and tells Claude to stop. |
| 5-hour usage reaches **88%**, or 3 minutes are left before the reset, or weekly usage reaches the ceiling (98%), or wrap-up has lasted 5 minutes | **Hard stop.** The runner kills the run. Saved progress stays. |

Readings arrive with a short delay, and a step in progress keeps spending briefly after wrap-up
starts. Stopping new work at 85% and killing the run at 88% keeps the final figure under 90%.
Phase 4 measures the real overshoot from the logs and adjusts these numbers.

A run never continues past a reset. Usage after the reset would come out of your fresh window,
and could start a new window that you didn't start.

### 4.5 Weekly pacing
The pace line rises evenly from 0% when the week starts to the ceiling (98%) at the line's end. An
idle run may start only while weekly usage is below it: `98 × f` percent, where `f` is the part of
the time from the week's start to the line's end that has passed.

- **The line's end (your request of 2026-12-07):** if the weekly reset falls in your night hours
  (5.3, 23:00–08:00 by default), the line ends as that night begins, never more than 12 hours early;
  otherwise at the reset. A Wednesday 01:00 reset puts it at Tuesday 23:00, so the last points open
  while you're usually still online. After that the line stays at the ceiling until the reset.
- **Why 98% and not 90% (your request of 2026-12-07):** the 10% kept at the end of a 90% line
  opened late on the last night, when you were often offline or at your 5-hour limit, so neither you
  nor idle runs used it. Ending at 98% spreads those points over the whole week (about 0.59 points an
  hour instead of 0.54), so catching up never needs more than one 5-hour window. The "This week" card
  in Settings can set any end from 10 to 98% (`state\settings.json` `weekly_ceiling`; 2026-12-14).
- **Example:** on day 2 of 7 (`f` ≈ 0.29), idle runs start only while weekly usage is under 28%.
- **What you keep:** at least 2% of the week, plus a proportional share of whatever time is left
  in it. Idle work never gets ahead of the calendar.
- **Heavy weeks:** if your own usage is above the line, idle runs pause. That's correct, because
  then the weekly limit is the tighter one, and an unused 5-hour window costs you nothing.
- **Every mode keeps it,** turbo and max included, except "Right now" with "without the pace line"
  ticked (5.3), for example "Use the whole week" in the last days before the weekly reset: then the
  week's limit you set there is the only weekly limit.

If a separate model-specific weekly limit shows up in the readings, the same rule applies to it.

**The week at a glance (your request of 2026-12-06).** The "This week" card in Settings is a tall
bar with one row per percent, from just below your usage (or the pace line, whichever is lower) up
to the ceiling: the used rows, the rows open to idle runs now, and for every other row the time the
pace line reaches it (`start + (end − start) × p / ceiling`, `decide.pace_reaches`). The pace
line's row is marked, and the side says when runs may go on if you are above it, and when the line
reaches the ceiling. The part above the ceiling is shown as yours. Below the bar are the two choices
of where the line ends, "Up to 90%" and "Up to 98%". With "the whole week" on, every row up to the
ceiling is open. With more than 50 rows (early in a week, up to 98) the rows get thinner and only
every fifth row, your usage and the pace line keep a label; every row's time shows on hover. A short
version of it is always in the side panel (5.7).

## 5. What it works on

### 5.1 Priority
Each run takes the first task in this list that fits the remaining headroom. Your own input comes
first (your decision of 2026-12-03): proposals cost a few percent while a build takes many runs,
so a new idea of yours isn't stuck behind a build.

1. **Revising proposals** that you marked `REVISE`.
2. **Answering you:** the change run for a map you saved, a wish or a message, first on ideas in
   development, then on your projects (5.8, parts 3 and 5).
3. **Small requests on your projects** (5.8, part 5): one run per project for those waiting.
   Then **the manuals you asked for** (5.10), oldest first.
4. **Developing your next inbox idea into a proposal** (the "Your ideas" section, top to bottom).
5. **Audits on your projects:** approved setups, setup proposals, then refreshing stale audits.
   Until 2026-12-11 this came fifth, after builds, and never ran (section 9).
6. **The next run of the active approved item,** which includes its own audits (5.8). Only one
   approved item is active at a time (`max_active_items = 1`), so items get finished rather than
   just started. This answers the "half-polished utilities" point in your profile. When the active
   item is done, the next `APPROVED` one becomes active, ordered by `Priority:` and then by
   approval date.
7. **Developing the next of Gemini's suggestions into a proposal**, once your ideas all have one.
   Proposals of either kind pause while 5 are waiting for your review (`max_open_proposals = 5`),
   so you don't get flooded.
8. **A second check of one audit on your projects** (`audit_verify`, 5.8).
9. **One of Claude's own suggestions,** only when every inbox idea already has a proposal. At
   most one per week, under the same 5-proposal limit.

After a run the runner checks the gates again and can start another task in the same spend zone.

**Changes with the map (5.8):** part 1 brought in items 5, 6's audits and 8; part 3 brought in
item 2 for ideas, and part 5 item 2 for projects and item 3.

### 5.2 Proposals
Each proposal is `ideas\proposals\<slug>.md`, from this template:

```markdown
# <Title>
Status: PROPOSED
Origin: your idea | Gemini's suggestion | Claude's suggestion
Inbox line: "<the line as you wrote it>"
Priority:
Cost estimate: about 1.5 windows over 6 steps
Picture: <one of the drawings in runner\drawings.py PICTURES: its cover's drawing>

## Your notes
(Your reason when you reject it, or what to change when you set REVISE.)

## What it is
## Why it fits you
## Plan
1. <step>: <what it produces> (about N% of a window)
## Feasibility
## Risks
## Definition of done
- [ ] <checkable outcome>
## Needs from you
Installs, data, hardware or decisions. "Nothing" if there are none.
## Where it lives
New app in lab\<slug>\app\, or a copy of <project> in lab\<slug>\repo\ delivered as a patch.
```

**Writing rules**
- Proposals are in English and follow `about-me.md` and `learned.md`:
  - the language and stack are Claude's choice, with C#, Unity and Arduino all allowed (since
    2026-12-02)
  - prefer free tools. MATLAB or other paid tools only for a really large benefit, explained under
    "Feasibility"
  - local AI models of 9B or smaller (6 GB GPU)
- A proposal that is mostly unknowns says so instead of guessing.
- A "window" means one whole 5-hour window, from 0 to 100%.

**Who edits what**
- Idle runs never edit `inbox.md`. The runner tracks which inbox lines already have a proposal in
  `state\inbox.json`. If you change a line, it counts as a new idea.
- Claude edits a proposal only while it is `PROPOSED` or `REVISE`.
- When you approve a proposal, the runner copies it to `lab\<slug>\PROPOSAL.md`. That frozen copy
  is what gets built.

**With the map (5.8, part 4, built 2026-12-11):** after "What it is", the template has `## Map` (the
3 to 7 top parts in `MAP.md`'s own lines, `- <id>: <Name> | <one line>`, and how they work together,
`- <id> -> <id>: <label>`) and `## Before you decide` (the 2 to 5 points most likely to change your
mind). The propose, suggest and revise runs write them; a revision adds them to a proposal from
before. The plan run starts `MAP.md` from these parts. The page shows the rough map as boxes and
lines (`maps.rough_text`); one that can't be read shows as written.

### 5.3 Executing approved items

**Three phases: outline, brief, code (your decision of 2026-12-04, refining that of 2026-12-03).**
1. **Outline.** The first run on an approved item sees the whole project. It writes `PROGRESS.md`
   (the steps) and `PLAN.md`: the conventions, the shared design, and a short section per step
   (goal, files, what it uses, done-when), but no per-step details. It adds checkpoint steps, about
   every 4 to 6 steps and before the handover, which write tests that use the earlier steps
   together. It ends with `## Brief groups` (below). It runs on `[models] plan` / `[effort] plan`
   (Opus, xhigh) and may write only those two files.
2. **Brief.** Just before each group of steps, a run on `[models] brief` / `[effort] brief` (Opus,
   high) writes the brief: `steps\NN-brief.md` for one step, `steps\NN-MM-brief.md` for a group. It
   reads the code those steps use. It doesn't read `PLAN.md` and `PROGRESS.md`: the prompt carries
   what it needs from them (`lab.brief_context`: conventions, shared design, its steps' outlines, all
   steps at a glance, notes for the next run). A brief is decisions, not code: names, signatures,
   data shapes, behaviour, edge cases and tests, about 60 to 150 lines for one step, or the shared
   part once plus 40 to 80 lines per step for a group. It may write only that file and
   `PROGRESS.md` (to block with a question). A brief cut short after writing becomes
   `NN-brief.draft.md`, which the next brief run finishes. Anything else half-written is deleted, so
   a step never follows it. When the copy has audits (5.8, part 1, built), a brief reads them
   first, then only the files its steps change or call into, and its "Read first" lists the audits
   first.
3. **Code.** Each step run follows its brief (for a group, the shared part and its own `## Step NN`
   section) on `[models] execute` (Sonnet, high effort). A step that failed once is retried on
   `[models] execute_retry` (Opus).

**Brief groups (your decisions of 2026-12-05).** A brief costs about as much as a step whether it
covers one step or ten, mostly for reading the project, so the outline groups the steps. Grouping
is the default: steps in the same area (the same module, data or repeated pattern) share a brief,
1 to 10 consecutive steps per group, about 5 on average, and a checkpoint can join the steps it
checks. Only a step whose design is hard to get right and that much of the rest builds on (the core
data model or algorithm, tricky concurrency, an untested API) gets a brief of its own. The first
rule ("hard, central or risky gets its own", at most 4 per group) let Opus brief 22 of the movie
build's 27 remaining steps alone, so its groups were removed to be redone. The groups are the
`## Brief groups` lines in `PLAN.md` ("- Steps 03–09: why", "- Step 10: why"). An outline without
them gets one "group" run first (Opus, high, `[costs] group`), which only adds that section. If
grouping fails twice, every step gets its own brief. A group's brief is estimated at
`[costs] brief` plus `brief_per_extra_step` per extra step (5% and 1.5%, measured over six groups
on 2026-12-10). A group line may name the effort of its brief, "- Steps 26–32 (effort: medium):
why"; otherwise `[effort] brief` applies.

**The medium-effort test (2026-12-06, result 2026-12-10).** You chose to try Opus medium on the
movie build's easy group, steps 28–34 after the renumbering, set by hand.
- It cost $3.09, $0.44 per step. That's the same as the largest high-effort group (13–18, $0.47 per
  step).
- All seven steps finished on Sonnet at the first try, as the high-effort ones did.
- So effort neither saved nor hurt. A brief's cost is mostly reading the project, and the size of
  its group decides the cost per step. The default stays high.

**Small savings (2026-12-05).** Runs are told to read each file once per run (14 repeated reads,
about 14k tokens, on the night of 2026-12-05). A step run that wrote its report and "done <date>"
but left its box unticked counts as done: the runner ticks it (`lab.tick_finished_step`) instead
of an Opus retry that only ticks it.

**Shared start for a group (your idea of 2026-12-05).** Every run used to start cold, so each step
of a group wrote the same brief and files into the cache again. Before the first step of a group
with at least two steps left, a short "shared start" run (the step's model and effort, Sonnet high)
reads the brief, the files under its "Read first" and the context from `PLAN.md` and `PROGRESS.md`,
writes nothing, and replies "ready". Its transcript is kept (no `--no-session-persistence`). Each
step of the group then starts as a copy of it (`--resume <base> --fork-session`, itself not saved),
so it reads all of that from the cache. The copies never see each other. The step prompt tells a
copy which reports were written and which files of the work changed since the shared start
(`git diff` from the commit it read), so it reads only those again. Measured with the run flags:
a copy's first request read the whole base from the cache (4,980 tokens) and wrote 356, and a copy
can edit a file the base read without reading it again.
- The base is noted in `item.json` (`base_session`: id, brief, model, effort, commit, created,
  used). A step copies it only for the same brief, model and effort (a cache belongs to one model),
  while it was used less than `[runs] base_idle_minutes` (55) ago (the cache lives 60 minutes and
  every copy renews it), and while the brief is older than it. Otherwise a new base is built and the
  old transcript deleted. After the group's last step the base is deleted.
- A retry starts fresh (on Opus, which can't use Sonnet's cache). A base cut short by quota or by
  you ends the pass and the step waits; that isn't a failed try. If a base can't be saved, the step
  runs fresh, and if a copy can't start, the base is dropped and the next try starts fresh, without
  counting as a failed try.
- Base runs are their own entries in the run history ("<item>: shared start for steps 13-17",
  cost type `base`). Their transcripts live in `~/.claude/projects/C--Projects--claude-lab-<slug>\`,
  which the activity check ignores, so they never look like you using Claude Code.
- **Kept warm (2026-12-06).** On its first night the pace line split the work into bursts about 2
  hours apart, so 6 shared starts were built for 11 steps and the copies' savings (about 28k
  tokens of cache writes each) only paid for the rebuilds. Now, in the last 15-minute pass before a
  waiting base would expire, the runner sends a copy that only replies "ok" (`keep_bases_warm`).
  It reads the whole base from the cache, which renews it for another hour, for a few hundredths
  of a percent of a 5-hour window instead of about 1.5% for a rebuild. Only inside an active
  5-hour window (a ping never opens one), below the wrap-up level, not when paused or forced, and
  for at most `[runs] base_keep_warm_hours` (4) after the group's last step. Pings are in the run
  history ("keep the shared start for steps 13-18 warm", cost type `warm`) and `decisions.log`.
- `[runs] base_conversation = false` turns it off.

A run cut short by quota isn't a failure. An item planned before `PLAN.md` existed gets one
"outline" run first, at the plan settings, which outlines the remaining steps and may split them
or add checkpoints. Build steps in Ubuntu run their tests themselves (section 6), and "Needs from
you" keeps only what can't run there. Steps on Windows have no shell, so nobody runs their tests
until you do: "Needs from you" asks you to run them after each checkpoint.

**Runaway guard (2026-12-04).** Usage readings arrive only when a request starts, so a run that
thinks on and on is invisible to the quota checks. The watcher follows the CLI's thinking-token
estimate. One silent think of `[runs] max_thinking_tokens` (60k, about 7% of a window on Opus)
stops the run, and that counts as a failed try. On 2026-12-04 an outline run thought for about
128k tokens without writing anything, which cost about 15% of a window.

**Gemini review of the plan (your decision of 2026-12-03), opt-in per item.** The checkbox is on
the approve form and the item's page. Once `PLAN.md` exists, the runner itself (`runner\council.py`,
not a Claude run) sends a brief to Gemini through the council skill's script, read-only. The brief
holds `PLAN.md`, the step list, and the proposal's "What it is" and "Definition of done", but not
your notes or the reasons from your profile. The script's privacy gate checks every brief. Unattended
runs never accept its warnings: a WARN or BLOCK waits for you in the UI, which offers "send anyway"
(WARN only), "try again" and "skip". A Claude run at the plan settings then revises `PLAN.md` from
`GEMINI-REVIEW.md` and writes `COUNCIL.md` (points taken and not taken, with Gemini quoted). Steps
wait until the review is done or skipped. If Gemini fails twice, the item is built without the
review. Projects with `privacy = "strict"` are never offered it and never sent. Gemini's part uses
Google's quota, and the revision costs `[costs] council_revise`.

**The guide book (your request of 2026-12-06).** `GUIDE.md` describes the finished product from
your side. Since part 4 (5.8, built 2026-12-11) it is arranged around the map:
`## Before you approve` (the 3 to 5 points that would surprise you most), then the general page (in
short, what you'll have and where it runs, whether there is a phone app, setting it up, everyday use
across the parts, what it won't do, your data, what to do when something goes wrong, and the open
questions the plan leaves), then one `## Part: <id>` section per part that steps build, in the
map's order: what it does for you, how you use it, its screens and its step numbers. Without a map
(a copy of a project waiting for the project's map) it lists every feature instead. It is the
agreement between you and the build (`lab.guide_state`):
1. **Written** after the plan (and the Gemini review, if any) by a "guide" run (`[models]/[effort]
   guide`: Opus, high, `[costs] guide`), which reads the proposal, `MAP.md`, the plan, and the
   reports of steps already built, and may write only `GUIDE.md`. The prompt lists the parts to
   write about, with their steps (`maps.built_by`); the run's note names any it left out
   (`lab.guide_gaps`). A guide cut short becomes `.guide\draft.md`, which the next guide run
   finishes; it is never offered for approval.
2. **Approved** by you on the item's page, and **the map with it**. Nothing more is built until
   then ("Wait for my OK", your choice). The form carries the hashes of the guide and the map you
   saw. While your map edits aren't saved, or a change of yours waits for its answer, approving
   waits (`lab.approval_waits`): the answer may change the guide book. An item with every step done
   gets no guide.
3. **Changed** the way anything is changed (since 2026-12-11, 5.8 part 3): you ask for a change in
   your own words in the conversation's message box ("Ask for a change" on the Guide book tab
   leads there), attach files, or change the map. The change run answers, and changes the guide
   book with the plan, or asks you first. The page has no editor for the guide's text any more. A
   guide you had approved stays approved; a first guide changed before you approved it waits for
   your OK again. The change run keeps the part sections in step with the map.

**On the page** (plain until part 7): the Guide book tab shows the general page, then "Part by
part" (each part's section, folded, with "See it on the map"). Each part's panel on the Map tab
shows its section under "In the guide book" (`lab.split_guide`; a heading may name its part by id,
by "Name (id)" or by name). A guide from before part 4 shows whole, as before; the map run that
draws the map of an item planned before maps also arranges its guide book (5.8).

`.guide\` holds `state.json` (the agreed version's hash, the map's hash beside it, approved and
when), `agreed.md`, the briefs
put aside when their steps changed (`old-briefs\`), looks put aside (`old-looks\`), and discussions
of the guide from before 2026-12-11 (`change-<time>.md`, still shown in the conversation). Only the
guide run and the change run may write `GUIDE.md` (and the map run, once, to arrange a guide from
before maps), and no run may write `.guide\`.

**The look (your requests of 2026-12-07: apps looked plain, no step ever looked at them; one look
doesn't suit every app; and of 2026-12-09: the look comes last, once the app is built, so working
out each function never has a design in mind).** The plan builds every function first with plain,
tidy screens (one shared stylesheet, markup named by role, every state usable; pictures such as
posters are functions and are built then too), and ends with **Look steps** (text starting with
`Look:`, `tasks.is_look_step`): the shared styles first, then one per group of screens, then a
polish pass. They change only how things look. A brief never covers both kinds. A copy of a
project keeps its look and gets no Look steps unless the proposal or you ask for a new one. Asking
for a new look always means this stage: the change run designs nothing and says so, and adds the
Look steps (`prompts\execute_change.md`). Its answer has the line `New look: yes` (only for a new
look, not a change to the current one). Once it applies the change, the runner sees that line in
its answer (`lab.asks_new_look`) and, if a look was
already designed, puts it aside (`DESIGN.md` and `design\` to `.guide\old-looks\<time>\`, its record
kept under "earlier") so the stage starts again with three new looks; you try the app again first
only if the change also added functions (`lab.new_look`). The guide run designs nothing. Before the first Look step (`lab.look_gate`, recorded in `.guide\design.json`):
0. **try** (you): every function is built. You try the app; if something is missing, you tell
   Claude in the conversation (it's added before the Look steps); if it has everything, you say so.
1. **looks** (an Opus run, `prompts\execute_looks.md`), reading the real screens: for a product with screens (a new app, or a copy that
   was asked for a new look), three looks to choose from, each a different answer from the app's own subject and the people it's for (a
   training app might get a stopwatch look, a coach's-notebook look and a gym-floor look; another
   app gets other ones): `design\looks.md` (a name and a few sentences each) and
   `design\look-1.html` to `look-3.html`, the same main screen with the same sample content. For a copy,
   all three are new directions that keep what its users rely on. A product with no screens gets `## No screens` in `DESIGN.md`, and building goes on.
   **Every screen with a UI of its own** (a map, a canvas, a player, a dashboard) gets its own page in each look,
   `design\look-<n>-<screen>.html`, named under `## Screens` in `looks.md`; the runner photographs each, and the
   pick shows every screen of every look (the user's request of 2026-12-16: looks are judged from pictures, never
   from descriptions). The design run writes a `design\mock-<screen>.html` for each of them too.
   **A new look asked for on a project's page** skips the proposal in words: the change run answers
   `Outcome: looks`, a `project_looks` run draws the three in `projects\<name>\design\`, and your pick there is the
   approval (`projectwork.pick_look`): the work becomes an approved proposal, the picked look goes to
   the project's own folder, `projects\<name>\looks\<proposal>\` (never a shared folder, the user's wish of
   2026-12-16; the three drawn go aside to `projects\<name>\.map\old-looks\<time>\`), and `lab.setup_item` puts it in the new idea's `design\` with the pick recorded, so its
   design is written from that pick before its Look steps.
2. **pick** (you): on the Guide book tab, pick a look, or tick several to combine them, with a note if you
   like ("look 2 with look 3's colours"). Each look has a box for what you like or don't about it
   (2026-12-16): the design run reads them (`design.json` `picks`, `opinions`), and every pick leaves a note
   in `ideas\taste.json` for a short `taste` run (`taste.py`, `prompts\taste.md`, Opus medium), which folds
   it into the "Taste" section of `about-me.md`: what you like and don't, in design and beyond, in its own
   words, checked against what the section already says, each point with how sure it is and which picks it
   came from. A change it makes outside that section is undone. The runs that draw three looks lean on
   that section (`taste.looks_note`): at least two of the three follow it, one may try something else.
3. **design** (an Opus run, `prompts\execute_design.md`): `DESIGN.md` (colour, type, space,
   pictures, parts, motion, the screens, rules for the coder) and `design\mock.html` (the main
   screen as the finished app will look, self-contained, no scripts), from the pick and your note.
4. **unapproved** (you): approve the design, ask for changes (the design run goes again with them),
   or pick another look. Then the Look steps are built, and you test the app once more.

A look run cut short never counts: a half-written `DESIGN.md` moves to `.guide\draft-design.md`.
Only the looks and design runs, and the change run when a change touches the look, may write the
design; the looks run alone writes the looks.

After each of those runs, the runner (`shots.py`) photographs every design page that is new or
changed since its pictures (the looks and the mock) with headless Edge (or Chrome) at laptop size
(1440×900) and phone size (390×844, drawn at 2× so it's sharp), as `design\<page>-desktop.png` and
`design\<page>-phone.png`. What it opens is a copy of the page in a throwaway folder and browser
profile: a Content-Security-Policy is added at its top that allows no script and nothing from
outside, the page sits in a sandboxed frame of exactly the size wanted, and the network is
unreachable (a dead proxy, every host name unresolvable). The frame is needed because headless
Edge won't make a window narrower than about 500 px. No run may write the pictures.

Briefs for Look steps read `DESIGN.md` and the pictures, and name the ids and hooks the code and
tests rely on, which must stay; briefs for other screen steps keep them plain and tidy
(`prompts\execute_brief.md`).

**Pace of building (your decision of 2026-12-03).** By default an approved item gets steps only in
idle runs. From the web UI you can instead:
- **Plan only**: one run that writes `PROGRESS.md`, then wait for your choice
- **Do just step NN**: one manual run (`--force`)
- **Build the whole project**: the item goes into `state\keep_going.json`. Its steps then run at any
  time of day and even while you use Claude, step after step, until it's `DONE`, `BLOCKED` (it goes
  on after you answer), or you press Stop. Every other limit still applies: the wrap-up point, the
  weekly pace line and ceiling, and no run across a reset. Such an item comes before the
  one-active-item rule. Its runs don't wrap up when you become active.
- **New windows for whole-project builds** (D2 revised, see section 11): with the switch "Whole-project
  builds may start a new 5-hour window" on (`state\settings.json`), such a build may start a window
  when none is active, for example at night. Idle runs then stop at `own_window_cap` (30%) of that
  window, so the rest is yours. The window is recorded in `meta.json` (`own_windows`). Nothing else
  ever starts a window, and no window is started while weekly usage is above the pace line. Turn the
  switch off on days you'll use Claude a lot.
- **Turbo (your request of 2026-12-04):** how much of such a window idle runs may use is your choice
  in the UI (`state\settings.json` `own_window_cap`): 30% (normal), 80% (turbo) or 100% (max). With
  max, runs wrap up at 97% and are killed at 99%, so they end cleanly before the limit. The choice
  only affects windows a build started. In your own windows, the wrap-up point (85%) holds, and the
  weekly pace line holds in both. Raising it starts a pass at once, in case a build was waiting at
  the old cap.
- **Any numbers, and "Right now" (your request of 2026-12-14; replaces "Max + the whole week" of
  2026-12-05).** The window share is any whole number from 10 to 100 (`config.cap_value`; 30, 80 and
  100 are offered as buttons) and the weekly limit any from 10 to 98 (`config.week_value`; 90 and 98
  offered); the pace line rises evenly to it. These are your defaults. **Right now**
  (`settings.json` `right_now`: `own_window_cap`, `weekly_ceiling`, `weekly_pace`, `until`) applies
  over them, day and night, until you press "Back to my defaults", or, if you tick it, until the weekly
  reset (`until`; needs a weekly reading). "Use the whole week" fills it with 100%, 98%, no pace line,
  until the reset. An old `whole_week_until` still works until it expires.
- **By day and at night (your request of 2026-12-05):** the window share exists twice, for the day
  (`own_window_cap`) and for the night (`night_own_window_cap`), for example 30 or 80% by day and max
  at night. The night is 23:00 to
  08:00 unless you set other hours in the UI (`night_start`, `night_end`). The choice for the time a
  pass decides applies (`config.apply_settings`, `quota.period`), so a window running from the night
  into the day gets the day's choice from then on. Until you pick a night choice, the night follows the day. A change that raises
  the limits in effect now starts a pass at once.

**Seeing what runs are doing (2026-12-04).**
- Each pass records its start in `state\checks.json`, with what started it in "last_by". "scheduled"
  holds only the 15-minute task's passes. Other passes carry `--soon <why>`: `ui`, `chain`, or `wake`
  (logon, unlock, wake from sleep). The UI uses it to show when the last check was, when the next
  is due, and any wake check since. During a run the next check is due at the next 15-minute mark,
  because the task skips triggers while its own pass runs. After sleep, a wake check shows that the
  PC slept rather than that the task is off. A pass of the task, or a `chain` pass it started,
  records its end as "busy_until" (2026-12-07), so after a long build the next check is the first
  15-minute mark after that end, not "overdue".
- While a Claude run works, `claude_run` keeps `state\current_run.json`, which names the run, its
  log, model and folder. The UI's "What it's doing now" card reads the live log and shows:
  - the current action, or how long the run has been thinking silently and roughly how many tokens
  - its last short note, its recent tool calls with their file paths, and the files it has written
  - the run's last usage reading
  - a warning when nothing has been logged for 3 minutes

  It never shows file contents.

```
lab\<slug>\
  PROPOSAL.md        frozen copy of the approved proposal
  PROGRESS.md        step checklist, state, notes for the next run
  PLAN.md            the outline: conventions, shared design, each step, brief groups
  GUIDE.md           the guide book: the finished product from your side, approved by you
  MAP.md             the map: parts, what's inside what, connections, notes (5.8)
  CHANGE.md          the discussion of your change while there is one: your words, your map changes,
                     Claude's answers (5.8, part 3)
  .map\              the runner's records of changes: the map as Claude last answered it, your draft,
                     the change's state, the files kept for Undo, and What changed (changes\)
  DESIGN.md          the look, for products with screens
  design\            looks.md and look-1..3.html (the looks run), mock.html (the design run), and the
                     runner's pictures of each, <page>-desktop.png and <page>-phone.png
  .guide\            the runner's records of the guide (agreed version, approval, discussions from
                     before 2026-12-11, briefs put aside) and of the look (design.json)
  attachments\       files you attached, with NOTES.md (5.6); no run may change them
  rules.json         the rules you changed for this idea on its Rules tab, with their history (section 6);
                     no run may change it
  REPORT.md          written when the item is finished
  repo\  or  app\    the work itself
  steps\NN-brief.md, NN-MM-brief.md   a brief for one step or a group (NN-brief.draft.md: cut short)
  steps\NN-report.md what each step changed, how it was checked, what comes next
  patches\NN.patch, all.patch   (repo items only)
  alt-1\, alt-2\     alternatives, each with a WHY.md
```

1. **Setup (done by the runner, not Claude).** If the item works on an existing repo, the runner
   exports the tracked files at `HEAD` with `git archive` into `repo\`, and makes that copy its
   own git repo with a baseline commit. It records the source commit. Untracked and ignored files,
   such as sensor data and outputs, never come across. Otherwise the runner creates `app\`.
2. **First run.** Claude splits the plan into steps in `PROGRESS.md`. Each step should fit in one
   spend zone, which means about 10% of a window or less.
3. **Each later run.** Claude does the next step, saves progress after each meaningful change, and
   writes `steps\NN-report.md`.
4. **After each run (runner).** The runner commits the lab copy as "step NN" and exports
   `patches\NN.patch` plus a cumulative `patches\all.patch` against the baseline.
5. **When something unexpected happens.** Claude may try up to two alternatives, in `alt-1\` and
   `alt-2\`, each with a `WHY.md`. If those fail too, the item becomes `BLOCKED`, and its question
   shows up under **Needs you**. A privacy question, or a need for files outside the sandbox,
   blocks the item immediately.
6. **When the item is finished.** Claude writes `REPORT.md`: the definition-of-done checklist with
   evidence for each line, how to apply the result, and what is still untested. **Needs you**
   then lists the item as ready for review. Taking the result is up to you: run `git apply` on
   the patch in the real repo (the report names the commit it's based on), or copy the app.
7. **Taking it home (runner, added 2026-12-07 at your request).** For a new app, the report run
   names a folder (`Folder name:` under REPORT.md's title). Once the report is done, the runner
   copies `app\`, with its git history, to `[runs] apps_home` (default `C:\Projects`), into
   `<apps_home>\<name>`, or `<name>-2` if that folder is taken. It also writes a `CLAUDE.md` there.
   A chat opened in that folder loads that file automatically. The scheduler's own memory notes
   don't load in that folder.

   The `CLAUDE.md` says:
   - where the report, the proposal, the guide book and the step reports are
   - what was tested (`lab.run_status`, corrected 2026-12-11): which build steps ran their tests
     in Ubuntu's sandbox (each step done there with commands is recorded in `item.json`
     `tested_steps`), that nothing has run on Windows or called a real service yet, or, when no step
     had commands, that nothing has ever been run
   - the first steps: set it up, run the tests and fix them, then the real services, with you
     typing any password or key yourself
   - to register the app in `projects.toml` once its tests pass and you agree
   - how it should look: when the app runs, take headless Edge screenshots at laptop and phone
     size, compare them with `DESIGN.md` and the mock, and fix the differences with you (the
     frontend-design skill helps)

   `DESIGN.md` and `design\` are copied next to the app. If the app already has a `CLAUDE.md`, the
   handoff is added to the end of it. The item's Work
   page then shows a "Take the result" card with:
   - an "Open in VS Code" button (a `vscode://` link)
   - the line to paste into a new chat there

   For work on an existing project, nothing is copied: your project stays untouched. The card's
   line has the chat apply `patches\all.patch` on a new branch, run the tests and fix them. Set
   `apps_home = ""` to leave new apps in `lab\`. *Since 5.9 (2026-12-11), the runner puts the work
   into the app's copy of the project itself at the hand-over, as one commit, and the card sends
   you to the project's Requests tab, where Put it in a new folder or Update my folder takes it to
   a folder of yours; the patches are still written. (Part 5 of the map had it make a
   `thinkerer/<part id>` branch in your project; 5.9 replaced that the same day.)* Since part 1,
   the handoff `CLAUDE.md` gets the "Codebase audits" note when the app has audits.

`PROGRESS.md` format:

```markdown
# Progress: <title>
State: ACTIVE | BLOCKED | DONE
Base: Building_Acc @ <commit>     (repo items only)
## Steps
- [x] 01 <step> (2026-12-03, 6% of a window)
- [ ] 02 <step>   <- next
## Notes for the next run
```

### 5.4 Audits
- **Where they live (5.9, since 2026-12-11).** A project's audits live on the app's copy,
  `copies\<name>\.claude_audits\`, not in your folder. Everything below that says "the project"
  means that copy; `_claude` itself is the one project audited in place.
- **Finding stale audits.** The runner runs `audit_status.py status` in every registered git
  project. This is free: no Claude calls.
- **Refreshing them.** Refresh runs use the `audit-update` skill. `--restricted` doesn't load your
  own skills, so before each run the runner copies the current `SKILL.md` into a per-run plugin
  folder and passes it with `--plugin-dir`. The skill then appears as `idle:audit-update`.
- **Current state of the projects.**
  - Building_Acc already has audits.
  - `council` and `order66` have been git repos since 2026-12-10, and each has audits (unit
    `scripts`). On 2026-12-11 each got a `CLAUDE.md` holding only the "Codebase audits" note (D3).
    The file isn't committed in those repos; that's yours to do. A project that isn't a git repo is
    listed in `STATUS.md` under "Projects and audits"; once it has a first commit, it gets a setup
    proposal like any other.
- **Changes with the map (5.8, part 1, built 2026-12-11):** audits inside every build, kept by the
  steps; a second check against the code (`last_verified_commit`); audit work ahead of builds; and
  the "Codebase audits" note in `CLAUDE.md` for every project whose audits are set up.
- **Setting up a project.** Each registered git project without audits gets an audit-setup
  proposal (`Kind: audit setup`), with audit units chosen from `audit_status.py layout`, which
  reports counts and sizes and never file contents, plus the project's `CLAUDE.md` and README.
  Approving it doesn't count as an idea decision in `learned.md`. You decide it on the project's
  Audits tab (built 2026-12-11): the units, what stays out and what to check, with Approve, Ask for
  changes and Reject. It isn't listed among your ideas; Home's "Needs you", the Projects page and
  the project's "Now" card point to that tab, and `/idea/<its name>` goes there too. After you
  approve it:
  1. The runner runs `init`.
  2. A setup run writes the approved config and the first audits.
  3. For `_claude` only, the runner installs the staleness hooks with `audit_status.py
     install-hooks`. Copies need none: the runner checks them itself on every pass (5.9).
- **Safety checks.** Staleness is checked read-only (`git diff --quiet`, as the script does it).
  After every audit run, the runner compares `git status` with its state before the run, and any
  change outside `.claude_audits\` raises an alert in `STATUS.md`.
- **Writing audits (D1, decided 2026-12-01: yes; replaced by 5.9 on 2026-12-11).**
  `.claude_audits\` is git-ignored by design (its `.gitignore` is `*`), so audits can't be
  delivered in a patch. Audit runs write directly to `.claude_audits\` of the app's copy (until
  5.9: of your real project), and to nothing else in it. They also get read-only git commands and
  the project's own deny rules.

### 5.5 Learning about you
- When you change a proposal's status, the runner records the change together with your notes.
- The next proposal run summarizes new decisions into `ideas\learned.md` as dated lines: what you
  approved or rejected, why, and any patterns.
- Proposals read both `about-me.md` and `learned.md`. Idle runs never edit `about-me.md`. In a
  normal session I can merge `learned.md` into it when you ask.

### 5.6 Attachments
Added 2026-12-07, at your request: you can give an idea, a proposal or approved work your own files,
for example code to start from or a picture of the screen you want, each with a comment saying
what it is and what to take from it (`runner\attachments.py`).

- **Adding them.** In the web UI, press 📎 under an idea on the Ideas page, or "Attach files" on a
  proposal's or a work item's page. You can upload several files at once (up to 20 MB each and
  30 MB together; files sent together share a comment), or paste the path of a folder or file on
  this PC to copy it. A comment is required. You can change a comment or remove a file afterwards.
  Images show as thumbnails.
- **Copying a folder** takes a snapshot, so later changes to the original aren't seen. Skipped:
  - version control, dependencies and build output (`.git`, `node_modules`, `venv`, `build`,
    `dist`, `bin`, `obj` and similar)
  - binaries and archives
  - files over 2 MB
  - anything named like a secret (`.env`, `*.pem`, `*.key`, `id_rsa`, names containing
    "credential" or "secret")

  A copy holds at most 3,000 files and 50 MB. Refused: a whole drive, your whole user folder, the
  scheduler's own folder, and any folder that is, holds or is inside a registered project. Runs
  read those where they are, under their own deny rules, when you choose the project for an idea,
  so Building_Acc's data can never come in through a copy.
- **Where they live, following the idea:**
  - An inbox idea's go in `ideas\attachments\idea-<hash>\`, named by a hash of its line, so
    editing the line leaves them behind.
  - When its proposal is written, they move to `ideas\attachments\<proposal>\`.
  - When building starts, setup copies them to `lab\<slug>\attachments\`. Files added after that
    go there directly.

  Each folder has `index.json` (the list the UI keeps) and `NOTES.md`, written from it: one
  section per file with your comment.
- **Who reads them.** The prompt tells each run below that they exist, where `NOTES.md` is, and
  what to do with them. A run opens a file only when its task needs it (images and PDFs can be
  read too).
  - Proposal and revise runs build the proposal on them and name the files where they shape it.
    To have a waiting proposal rewritten with new files, press "Ask for changes".
  - Planning names, in each step's outline, the attachments that step uses.
  - The guide book says where one shapes what you get.
  - Briefs list the ones their steps use under "Read first", which is how step runs find them.
- **Adding files to work that is already planned** is a change like any other (5.8, part 3):
  1. The files wait as part of a change (`.map\state.json` `attached`), and building pauses. Until
     Claude answers, you can remove a file or change its comment; removing the only one ends the
     change.
  2. The change run checks how they fit what's built and the plan, and answers in `CHANGE.md`. It
     names them in the step outlines that use them, or asks you first. Attaching while Claude asks
     you counts as your reply.
  3. Once it has applied the change, they are part of the agreed plan and can't be changed or
     removed. "Drop my change" removes the files attached for that change.

  Nothing can change on finished work, and nothing can be added while the change run is working.
- **Privacy.** Attachments stay on this PC. They reach Anthropic only when a run opens one, like
  everything else a run reads. They are never sent to Gemini: the council sends only `PLAN.md`,
  the step list and two sections of the proposal, which may name an attachment but never include
  it. No run may change them (`lab_protected`, and proposal runs may write only their proposal).
  `/raw/` serves only files under an `attachments\` folder. Images display; everything else
  downloads, and is never shown as a page.
- **Not supported:** video, and anything not on this PC (such as links).

### 5.7 The web UI
`runner\webui.py` serves the page at `http://127.0.0.1:8710` (this PC only). The redesign agreed
on 2026-12-07 is in `PRODUCT.md`; its look is in `design\DESIGN.md` (look 4, chosen from the
pictures in `design\looks\`). It is built in four parts; parts 1 (the frame) and 2 (the pages
per stage and one page per idea) are done. The map (5.8) adds a Map tab to every idea's page, a page
for every project, and one message box whose wishes go to the change run in place of the guide
discussion below:
- **The side panel,** on every page:
  - the menu: Home (with the Needs-you count), Ideas (with the waiting count), In development,
    Projects; then Activity and Settings
  - the 5-hour window on a 24-hour dial: the night hours, the window, the part when idle runs may
    start, the reset, and the time now
  - **the week as a short vertical bar** (your request of 2026-12-07): used, open now, the next 8
    percents with the time each opens, then the ceiling with the time the line reaches it
  - the day's and the night's window choice, and whether builds may start a window
  - **Cost this week** (your request of 2026-12-07): what this week's work would cost at API prices,
    idle runs and your own Claude Code chats, linking to the details on Activity (`runner\costs.py`)
  - Now: what is running (from its live log) or when the next check is, and Pause
- **Light and dark:** by default the pages are dark during your night hours (the same hours as the
  night budget) and light otherwise; Settings, Appearance can keep them always light or always
  dark (`appearance` in `state\settings.json`). The side panel's refresh switches it when the hour
  comes.
- **Ideas:** a box for a new idea; the proposals waiting for you as covers (each subject gets a
  drawing and a colour, `runner\drawings.py`), the ones being revised, the next idea to be written
  (with "Do it now"), the rest in the order they'll be written, and the rejected ones folded away.
- **A picture for everything new (2026-12-11):** the run that writes a proposal or a project's audit
  setup picks its drawing (`Picture:`, from `drawings.PICTURES`); before that, the words of its
  title choose one (`drawings.SUBJECTS`); when nothing fits, its initials. Only the app itself has
  the bulb.
- **In development:** each approved idea with where it is and its steps as dots. **Projects:** your
  registered code and the apps finished here, as covers, rows (with "Open its page" and "Open in VS
  Code") or small tiles; the switch at the top changes it in place and remembers the choice
  (`projects_view` in `state\settings.json`).
- **One page per idea,** `/idea/<slug>` (the proposal's file name, or the idea's key before it is
  written), from the idea to the finished app: a cover, its five stages as moon phases with their
  dates, and tabs: Conversation (the idea, the proposal, your notes, the guide book, each day's
  built steps, questions and answers, put together from the files by `runner\conversation.py`,
  with the form for whatever waits for you), Map, Proposal, Guide book, Progress, Files, Rules. A
  proposal waiting for you opens on the Proposal tab, with the decision there too (5.8, part 4);
  everything else opens on the conversation. Beside it: what you can do now, Build and Gemini
  review controls, the cost so far, and the steps by the day they were built. The old addresses (`/proposals/<name>.md`, `/work/<slug>`) redirect here; the forms
  still post to them.
- **It updates itself** every 10 seconds through `/static/live.js`, the app's only script. The
  script fetches `/live/<part>` (side, home, activity, work) and replaces that part of the page. It
  skips a part while you type in it, and stops while the tab is hidden. The Content-Security-Policy
  allows scripts and fetches from this app only. There is no whole-page refresh on these pages.
- **Home:** how many things need you and the next chance for idle runs, Needs you, Next up (the
  scheduler's queue in its own order, with "Do it now" on the first task), Recently, and the box for
  a new idea.
  **Two looks** for it (`runner\homelooks.py`), switched in place on the dock beside the heading, the
  pick kept in `state\settings.json` (`home_look`) as the map's is. Four were built on 2026-12-14
  (NEXT-PLAN.md 3: "Home is too boring"); the user kept two the same day: **The loop** (the default:
  idea, proposal, your decision, building, result as a ring of moons, everything on Home at its
  stage, problems in the middle) and **Tonight** (the hours around now as a strip of sky, with the
  5-hour window, when idle runs may start, the runs that ran and the reset; under it what ran
  earlier, what needs you now and what comes next). Tonight's sky: your night hours dark with
  stars; your day hours (the rest, so sunrise is when your night hours end and sunset when they
  begin: no real sun times, nothing fetched) a sky gradient with dawn and dusk glowing at their
  edges, a few clouds fixed to their hours (they sway a little unless the system asks for
  reduced motion), and the sun on its dotted arc at now, low and warm near dusk; by night a moon at now.
  Labels on the sky sit on small chips so they read in both themes. Cards and Letter went: a saved
  pick of either shows The loop. Each look shows the same things and keeps every form; the server
  writes Home's data as JSON in its live part (`home_data`), and the browser draws the look from it.
  These scripts are the app's first in **TypeScript**: sources in `runner\web\src\home\`, compiled
  into `runner\static\home\*.js` (both are committed; the app serves only the compiled files, as
  `/static/home/<file>.js`). **Build:** `npm install` once, then `npm run build` in `runner\web` (Node
  from Ubuntu works: `wsl -d Ubuntu-24.04` and `cd` to the folder under `/mnt/c`). The old cards are
  not a look: Home shows them only when the script can't run (no JavaScript) or a look fails to
  draw. `design\home-looks\make_home_looks.py` serves the looks on made-up data and takes pictures
  of them (`--night 03:00-14:00` moves your night hours to see Tonight's sky at another time of day).
- **Activity:** what the run in progress is doing, the scheduler's checks, the cost at API prices
  (this week and last: idle runs by kind of work, your chats by folder, and each item so far), and
  the last 20 runs. Costs: idle runs use the `cost_usd` Claude Code reports; your chats are priced
  from the token counts in Claude Code's transcripts (`~\.claude\projects`), each reply once.
  Building_Acc's transcript folder is never opened, and the lab folders are skipped (their runs are
  already counted). Transcripts are deleted after 30 days by default, so older weeks are not shown.
- **Settings:** the budget (new windows, day and night choices, night hours, the week at a glance
  with 90/98%), Appearance, About you (editable: `ideas\about-me.md`, with a check that it didn't change since
  the page was opened), what it learned, the models in use, and how idle runs decide. `/profile`
  redirects here.
- **The look of an item** (5.3): on the idea's Guide book tab, under the guide book: first that
  the look comes last; once the functions are built, "Try the app" with where it is and "It has
  everything: design the look"; then the three looks with their pictures and descriptions to pick
  from (a note is optional), then the design written from the pick with Approve and Ask for
  changes, then its pictures and a link to `DESIGN.md`. Trying, picking and approving are listed
  under Needs you. `/raw/lab/<slug>/design/`
  serves only the runner's picture names (`shots.PICTURES`), never the pages.
- **Writing to Claude about a project** (the user's requests of 2026-12-09 and 2026-12-11): at the
  end of an approved item's Conversation tab, once it is planned, a box for a wish in your own words
  and files (`/work/<slug>/chat`, `lab.wish`, `CHANGE.md`). Building pauses and the change run
  answers (5.8, part 3): it says what it understood, then applies the change, asks you first, or
  answers a question ("nothing needed to change"). While it waits to answer, the box offers Send
  (add to what you said) and "Drop my change". While Claude asks you, its options are buttons, next
  to Reply and "Drop my change". Otherwise the box offers "Undo the last change" while Undo is
  possible. The files are attachments with the message as their comment. Not for a finished
  project: it lives in its own folder, and a chat there changes it. Not while a question waits: its
  answer form is shown instead.
- **Your chats' usage and Gemini** (the user's request of 2026-12-07): a Claude Code `statusLine`
  (`runner\hooks\statusline.py`) saves the 5-hour and weekly readings while you chat (the higher
  reading within one window wins), and the runner probes when a new window starts while you're
  active.
  - **The status line works only in Claude Code in a terminal** (checked 2026-12-10). The VS Code
    extension, where you chat, doesn't run it, and its transcripts hold no readings. So during a
    chat the bars move only when the runner probes or runs. Since 2026-12-10 the runner probes
    every 30 minutes while you're active, paused or not (4.2, `chat_probe_minutes`).
  - The side panel and Activity show the Antigravity quota (`agy usage --json`, free, read at
    most every 10 minutes) and the runner's Gemini reviews priced at API rates (`gemini.py`). The
    Gemini app's own usage can't be read.
  - **Gemini's limits, like Claude's** (NEXT-PLAN 6.4, the user's wish of 2026-12-14; built
    2026-12-15). The reading also keeps agy's "Claude and GPT models" group apart (`claude_group`),
    a quota of its own. Settings, "Gemini and Antigravity": for each of the two quotas, a 5-hour
    limit, a weekly ceiling with the pace line, and "Use its whole week" until its reset (settings.json
    `players`, `config.player_limits`; Claude's wrap-up point and ceiling until set). Before a pass
    picks a task, `idle_runner.hold_player_tasks` asks agy (at most every 10 minutes) and holds every
    Gemini job that `decide.quota_gate` stops: over the 5-hour limit, within `min_minutes_left` of
    its reset, over the ceiling or the pace line (a run by hand skips only the pace line), or no
    reading. Unlike Claude's runs, a Gemini job may start a 5-hour window: the user rarely uses that
    quota themselves.
  - **A player per job and `gemini_run`** (NEXT-PLAN 6.2, 6.5 and 6.6; built 2026-12-15). Each build job
    (`plan`, `brief`, `guide`, `change`, `map`, `form`, `step`, `report`) can run on Claude, Gemini,
    "Gemini when Claude's quota is low" (`low`), "balanced" (whichever of Claude and Gemini is
    further below its own pace line, so both weeks end near their ceilings together; NEXT-PLAN 6.10,
    `players.balanced_pick`), Claude in Antigravity (`agy_claude`), or "Claude in
    Antigravity when Claude's quota is low" (`agy_claude_low`), set in `config.toml` (`[players]`),
    on Settings ("Who does each job", `settings.json` `job_players`), or per idea on its Rules tab
    (`lab\<slug>\players.json`, first match wins). Every job defaults to Claude while the Gemini
    planning trial runs (NEXT-PLAN 6.12): only the trial idea uses Gemini, through its own
    `players.json`. Work held back on purpose is listed in `state\hold.json`
    (`{"<kind>:<target>": "why"}`, wildcards allowed; `idle_runner.held_by_you`); a job named with
    `--target` is never held. Thinking
    jobs map to Gemini 4 Neon, steps and the report to Gemini 4 Hydrogen; in agy, Claude Opus 5.5
    and Sonnet 5.5. Steps mirror Claude's: the plan and the brief carry the hard thinking, so the
    code runs on the lighter model at high effort, and a step that failed once is retried on the
    strong one (Hydrogen → Neon, as Sonnet → Opus) (`[gemini_models]`, `[gemini_effort]`,
    `runner\players.py`).
    Strict-privacy ideas and projects stay on Claude unless `allow_gemini = true` is set for that
    project in `projects.toml`. Non-Claude jobs run through `runner\gemini_run.py` (same `RunSpec` /
    `RunResult` contract as `claude_run.py`, priced with `gemini.call_cost`, pinned to FINDINGS 14's
    `--mode accept-edits`, `--sandbox`, `proceed-in-sandbox`, temp-folder deny rule, and `--log-file`
    verification that the sandbox and rules started), and bypass Claude's gates via
    `decide.decide_with_players` so they never need an active Claude window.
    Hardened on 2026-12-16 (NEXT-PLAN 6.9): agy runs with `IDLE_RUNNER=1`, so Order 11's hook stays
    out and agy's prompts are refused as FINDINGS 14 expects (FINDINGS 14b); the write gate
    `runner\hooks\agy_gate.py`, installed in agy's `hooks.json` on Windows and in Ubuntu and acting
    only inside runs, holds Gemini to the job's write list, protected files and wrap-up as
    `hooks\gate.py` holds Claude, and refuses the browser, subagents, web search and MCP; agy's
    reported workspace must be the run's own folders; Gemini's quota is read every 5 minutes and the
    run wraps up at its 5-hour limit; and after the run any file changed outside the write list
    fails it.
  - **The final check before the report** (NEXT-PLAN 6.3; built 2026-12-15). For an app with a
    `GUIDE.md`, once all steps are done and before `REPORT.md`, Gemini runs read-only against the
    finished app and its guide book (`final_check` -> `FINAL-CHECK.md`, bypassing Claude's gates),
    then Claude verifies and fixes any real bugs (`final_fix` -> `FINAL-FIX.md`), then `report`.
    Both documents appear on the idea's Progress tab. Apps under 6 steps with no internet and no
    `never_read` data get a light check; strict-privacy projects skip unless `allow_gemini = true`;
    proposals can opt out with `Second opinion: none`.
    Since 2026-12-16 the other side checks: an app Gemini helped build (`item.json` `builders`) is
    checked by Claude in Antigravity instead. When the checker's week is spent, the check goes to
    Claude in Antigravity, then to Claude (still read-only); a 5-hour limit is waited out.
  - **The other side checks every plan and brief** (the user's decision of 2026-12-16). Before
    anything is built from a plan or a brief, the other model reads it: Claude's by Gemini (agy,
    `gemini-4-neon`, high), Gemini's by Claude (Opus, high). One run (`plan_check` before the guide
    book, `brief_check` before the brief's first step; `prompts\execute_check.md`) fixes errors,
    gaps, contradictions and security holes in place, without re-planning what is fine, and adds
    `## Checked by <model> (<date>)` listing each change. `item.json` `written_by` records who wrote
    each (`plan`, `brief-NN`) and `checks` when it was checked (`lab.checks_due`). Never the writer's
    own model: it shares the writer's blind spots and finds little new (the user, 2026-12-16), so a
    strict idea or a spent Gemini week skips the check, recorded as `"by": "skipped"`
    (`idle_runner.skip_checks`); a 5-hour limit is waited out. A check that fails twice is skipped
    too, so it never blocks the build. A plan already revised from a council review needs no
    check. Plans and briefs written before the decision have no record and no check.
  - **The idea thinkerer as a project of its own** (NEXT-PLAN 7; built 2026-12-15). `_claude` now
    uses its own copy under `copies\_claude\` like every other registered project (`copies.py`).
    "Update my folder (and restart)" fast-forwards `C:\Projects\_claude`, saves the previous commit
    in `state\self_rollback.json`, copies audits, and restarts `webui.py`. "Return to previous
    version" (`copies.rollback_app`) resets back to the saved commit (refusing if uncommitted changes
    exist, or, since 12-16, if anything was committed after the update) and restarts the web UI.
    Built by Antigravity at the user's request. PRODUCT.md 11.3 still says "`_claude` stays as it
    is", and the user has ideas of their own for this step, so it waits for them (NEXT-PLAN 7) and
    does nothing while PAUSE is set.

### 5.8 The map, audits that keep up, and every project (agreed 2026-12-11; all seven parts built)

Agreed with you on 2026-12-11: `PRODUCT.md` section 10 and your fifteen decisions in 10.10. It is
built in seven parts (section 8), each tested before the next. Parts 1 (audits during builds), 2
(the map, to look at), 3 (changing the map), 4 (the guide book and the proposal around the map), 5
(every project) and 6 ("Calls I made" and "Investigate this with Claude") were built on
2026-12-11, and their passages below say so and how they were built; part 7, the look of the map,
was built on 2026-12-12 (the Map tab, below). None has had a real run yet: your choice of 2026-12-11 is that the
first real runs come once all seven parts are built.

**One home per fact** (from your friend's scheme). Nothing is kept in two places:

| Fact | Lives in | Written by |
|---|---|---|
| A project's parts, what's inside what, connections, notes | `MAP.md` | plan, outline, map and change runs; you on the Map tab |
| Where you moved the covers in the Board look | your browser (its local storage), per map and level | the page only; no run reads it |
| What a part does for you | its section of `GUIDE.md` | guide and change runs (and a map run arranging a guide from before maps) |
| The steps, their order, the part each builds | `PLAN.md`, `PROGRESS.md` | plan, outline and change runs; steps tick their own |
| How far a part has come | nowhere: counted from `PROGRESS.md` when shown | the runner |
| What the code does, and where | the audits (`.claude_audits\`) | steps, audit runs |
| What was built, and when | git: each step's commit | the runner |
| The calls a run made on its own | its step report, `## Calls I made` | the step run |

**The map file.** `MAP.md` is plain text, so Claude writes and reads it cheaply and the runner can
compare two versions (the idea of archify's before/after compare):

```markdown
# Map: Watch Companion

## Parts
- library: Library and Stremio | your films and series, kept in step with Stremio
  code: app/library/, app/stremio/
- downloads: Downloads | gets each file to this PC, by your rules
  code: app/downloads/
  - net-rules: Network rules | Wi-Fi only, quiet hours
    code: app/downloads/policy.py
  - engine: Engine | resume and speed caps

## Connections
- advice -> library: reads your likes
- net-rules -> engine: allows | the engine asks before each start
```

- A part is `- <id>: <name> | <one line>`, indented two spaces per level inside the part that holds
  it. Its `code:` line names the folders or files that build it, relative to the project's folder
  (an item's `app\` or `repo\`), which is how a run finds its audits. A `note:` line holds a note
  on the part. Both sit two spaces deeper than the part.
- An id is made from the name once and never changes, so a rename shows as a rename. Ids are unique
  within a map.
- A connection is `- <id> -> <id>: <label>`, with ` | <note>` when it has a note, and `<->` for
  both ways. It may join parts at any depth. When one end sits inside a closed part, the page draws
  the line to that closed part.
- `runner\maps.py` reads, checks and writes the file (`parse`, `problems`, `render`) and counts
  progress per part.
- Your edits on the page (part 3, built) go into a draft (`.map\draft.md`); Save writes the whole
  file after checking that no run changed the map since your first edit. A map that doesn't parse
  is never saved.
- A run that leaves a map that can't be read: a map run fails its try and both its files go back as
  they were. A plan, outline or Gemini-revision run keeps its other work, and the runner puts the
  map back as it was, or removes it, so a map run draws it next. A change run's whole change is
  undone. (As built: the plan costs 8%, the map 5%.)
- Which runs may write `MAP.md` (`idle_runner.MAP_WRITERS`): plan, outline, map, Gemini revision,
  change, and brief runs (which may only add `code:` lines). Every other run has it protected.
  After each of them the runner copies `MAP.md` to `.map\answered.md` (`lab.keep_answered`), so a
  run's own map is never taken for a change of yours.

**Where maps live.**
- **A proposal:** a `## Map` section with the top parts only, `- <name>: <one line>`. While the idea
  is a proposal, the Map tab shows it. A map you change there goes to the revise run with your
  notes when you press "Ask for changes".
- **An idea in development:** `lab\<slug>\MAP.md`, with `.map\` (the layout, `answered.md` = the
  version Claude last answered, and snapshots for Undo).
- **A registered project:** `projects\<name>\` in this folder: `MAP.md`, `.map\`, the project's
  conversation and its requests. A handed-over app's map moves there when you register it.
- **Work on a project** (an idea about it, or a bigger request): the item's `MAP.md` starts as a copy
  of the project's map (`lab.start_map`, built), which is also kept as `.map\project-base.md`. The
  work changes the parts it touches there, and adds a part only for something new. Until the project
  has its map, the work has none: drawing its own would give the project's parts other ids. *Part 5,
  built; since 5.9:* when its work goes into the app's copy (until 5.9: when you merged its branch),
  the runner merges the item's map into the project's
  (`maps.merge`, three-way by id, field by field, against `project-base.md`). What only the work
  changed comes in, and what only you changed stays. Where both changed the same thing, the
  project's version stays and the Requests tab lists it. The merge waits while a change of yours on
  the project is waiting for Claude.

**Steps name their part.** The plan and outline runs end each step line in `PROGRESS.md` with
`(part: <id>)`, for example `- [ ] 14 Download engine: resume and speed caps (part: engine)`, and
`PLAN.md`'s section for the step says the same.
- A step that builds two parts names the main one.
- A step for the whole project (setting up, a checkpoint across parts, the hand-over) names none.
- A part's progress is its own steps and those of the parts inside it, counted when shown.
- An item planned before maps existed gets one "map" run (phase `map`, `prompts\execute_map.md`)
  that writes `MAP.md` and adds the tags. It comes before the next brief, never between the steps
  of one brief, and is skipped after 2 failed tries. The runner checks that `PROGRESS.md` changed
  only by its tags, that every tag names a part on the map, and that some step got one; otherwise
  both files go back as they were. If the item's guide book is from before maps (no `## Part:`
  section), the same run arranges it around the map (part 4, `GUIDE_ARRANGE`): each part's section
  from what the guide already says, and "Before you approve" from its own points, adding and
  dropping nothing. The guide goes back as it was if the map run is undone, if it lost half its
  text, or if no section names a part on the map (`settle_map_guide`); otherwise it stays approved
  as it was.
- Gemini's revision keeps the tags and tags the steps it adds, and may add a part to `MAP.md` only
  for something new (the `{{map_keep}}` text). The change run tags the steps it adds or rewrites
  (`{{tag_rule}}`).

**Who draws.**
- **Proposal, suggestion and revise runs** write the rough map (3 to 7 top parts, one line each)
  and `## Before you decide`: the few points most likely to change your mind (built in part 4:
  `prompts\proposal_template.md`, 5.2).
- **Plan and outline runs** write `MAP.md` (built: `prompts\map_plan.md`, with the format and how to
  draw in `prompts\map_format.md`): the rough map's parts, opened into inner parts where that helps.
  They tag the steps. The `code:` lines come from the files each step's outline names.
- **A "map" run** draws the first map of a registered project from its audits (`AUDIT_INDEX.md` and
  each unit's `AUDIT.md`), reading code only where they don't answer (built: task `map`,
  `prompts\map_draw.md`). It runs in `projects\<name>\` here, reads the project through
  `--add-dir` under the project's deny rules and the files it marks as never read, and writes only
  that `MAP.md`. If the project changes during the run, it fails and you get an alert. It is queued
  after every other audit task once a project's audits are current. Opus, high effort (`[models]
  map`, `[effort] map`), `[costs] map` (5% to start, then measured). *Left out in part 5:* a "Draw
  the map again" button. A map you want different, you change on the project's Map tab; a fresh
  drawing would give the parts new ids, which waiting requests and ideas about the project rely on.
- **Brief runs** (part 3, built) add `code:` lines for the folders and files their steps create
  (`{{map_code}}`). The runner checks that nothing else in `MAP.md` changed
  (`maps.only_code_changed`); otherwise it puts the map back and says so in the run's note, and the
  brief stands.

**The Map tab** (built 2026-12-11 and given its look on 2026-12-12, part 7: `runner\mapstage.py`,
`runner\static\map\`). The map spans the page under the tabs, as tall as the window, and opening the
tab scrolls it into view. The server writes the map's data (as JSON) and each part's card; the app's
own script, `/static/map.js`, draws the map from them. Nothing runs in the page and nothing comes
from the internet (the Content-Security-Policy allows only the app's own scripts).
- **Four looks**, switched in place on the dock at the bottom of the map: Rooms (blocks nested in
  blocks), Board (covers on a dotted board, with the parts inside each cover as chips; you can drag
  them around), Night sky (moons around the project, with small moons for the parts inside) and
  Mind palace (cards pinned on a wall, tied with red thread, the default). The look you pick is kept
  in `state\settings.json` (`map_look`) and used on every map. You asked for all four on trial for
  about a week (2026-12-12); then you pick one and the others go.
- **Depth**, the slider in the bar: how many levels each block opens. At 1 you see the blocks; at 2
  each block with the parts inside it by name; at 3 those open too. Going into a part always opens
  it. The slider remembers its place in your browser.
- Each part shows its name, its line and its progress as a moon ("N of M" steps, counted from
  `PROGRESS.md`, the steps of its inner parts too; full when it is already in your code and no step
  builds it; a dashed outline when nothing builds it yet). Connections are lines with their labels;
  one whose end sits inside a part that isn't open is drawn to that part.
- Drag to move around, scroll or pinch to zoom, − and + and "Whole map" in the bar, and a button that
  makes the map fill the window. Esc closes the open part, then goes up a level, then leaves the full
  window.
- Clicking a part opens its card on the right (at the bottom on a phone): where it sits, its line,
  its progress, its note ("Keep in mind"), the parts inside it, what it works with (each a link),
  the steps that build it with ticks (a step of a part inside it names that part), its `code:` paths
  and whether their audits are current, its section of the guide book ("In the guide book", part 4),
  when a change last touched it, the calls its steps made (part 6) and, where the map can change,
  "Change this part" and "Connections" (part 3). Under the map: "+ Part" at the level you're at,
  "Edit the map as text", the steps for the whole work, and what changed.
- Where you are is kept in the address, so Back, Forward and a reload keep your place, without
  reloading the page: `/idea/<slug>?tab=map&in=<part>&part=<part>`. The trail in the bar leads back
  up. The Map tab never reloads by itself.
- The design pages in `design\map-looks` (`make_map_looks.py`) are made with the same code and files,
  from the piano build's map, with a Day/Night button.
- A finished app registered as a project shows that project's map. Until planning draws the map, a
  proposal with a rough map shows that (part 4), saying the full one comes with the plan. Without
  any map the tab says why: still a proposal, not planned, planned before maps (the map run comes
  next), or a copy of a project waiting for the project's map. A map that can't be read shows its
  problems.
- While the guide book waits for your OK, a note above the map says that approving it approves the
  map too (part 4).
- **Your projects:** the Map tab of `/project/<name>` (part 5). The Projects page links to the page
  with "Open its page". A project's map has no plan, so its cards show no steps ("In your code" or
  "Not in the code yet"); a proposal's rough map says "Not planned yet".
- The calls the part's steps made on their own, with "Reverse this" (part 6, below).
- The proposal tab keeps its small drawing of the rough map (`runner\mapview.py`, drawn on the
  server).

**Changing the map on the Map tab** (part 3, built 2026-12-11, `webui.map_tab`, `map_action`; its
forms sit in each part's card since part 7). For work in development that isn't finished, and (since part 5) for a registered
project that is a git repository; never while Claude answers a change. A project's change has no
Undo: a small one becomes a request, which you discard instead.
- Under the map: **+ Part** at the level shown, and **Edit the map as text** (the whole `MAP.md` in a
  box; a text that can't be read isn't kept, and your text stays in the box with the problems).
- In the panel of the part you clicked: **Change this part** (name, line, note), **Put it inside**
  another part or at the top (never inside itself), **Remove** it with the parts inside it, and
  **Connections**: add one from this part, change a label or note or make it both ways, remove one.
- Each edit goes into the draft (`maps.py`: `add_part`, `edit_part`, `move_part`, `remove_part`,
  `connect`, `edit_connection`, `disconnect`). While there is one, a card at the top, "Your
  changes, not saved yet", lists what changed in words, with **Save: Claude answers it** (disabled
  while a run works on the item) and **Discard my changes**. Every form carries the hash of the
  draft it was made from, so an old page can't overwrite newer edits.
- **What changed,** a card beside the map: each change Claude answered, newest first, with its
  date, what Claude understood, the parts and the number of steps it changed, "Undo this change"
  on the last one while Undo is possible, and "dropped" or "undone" where that happened. Each
  part's panel shows "Last changed <day>: <what Claude understood>".

**The change run** (part 3, built 2026-12-11: phase `change` in `idle_runner`, `prompts\execute_change.md`,
the change section of `lab.py`). It answers a map you saved, a wish you wrote and files you attached
to planned work, the same way. It replaced guide_review and guide_apply (their prompts are gone)
and the Send, Agree and Close box of 5.7.
1. **You save the map.** The runner compares `MAP.md` with `.map\answered.md` by id
   (`maps.compare`, free) and lists what changed: parts added, removed, renamed or moved; one-liners,
   notes and `code:` lines changed; connections added, removed or changed. A map saved with
   changes is a change waiting (`lab.change_state` "review"); if only the order of parts changed,
   nothing waits. The first save on a map from before part 3 first takes the map as it was as the
   answered one.
2. **You write a wish** in the message box (`lab.wish`). Files sent with it become attachments with
   the wish as their comment (5.6). A wish, files and a map change can travel together. While the
   change waits, more words or another save add to it.
3. **Building pauses,** and the change run comes right after proposal revisions in the queue
   (`tasks.plan_changes`): Opus, high effort, `[costs] change` (6% to start, then measured). Before
   it starts, the runner keeps the files it may change (`.map\before-<time>\`: `MAP.md`, `GUIDE.md`,
   `PLAN.md`, `PROGRESS.md`, `CHANGE.md` and the answered map), then adds your map changes to
   `CHANGE.md` as "Your map changes". The prompt gives the list of map changes, how many steps are
   built, the files you attached, and the costs of a step and a brief. The run reads `CHANGE.md`,
   `MAP.md`, `GUIDE.md`, `PLAN.md` and `PROGRESS.md`, the reports of finished steps in the parts
   touched and those parts' audits, and code only where the audits don't answer. It may write
   those five files and the design files, nothing else.
4. **It answers in `CHANGE.md`.** It opens with `What I understood:` in one or two lines, says how
   the change touches the parts, what's already built and what reworking it takes, and the cost,
   and ends with `Outcome: applied`, `Outcome: asks` or `Outcome: no change`:
   - **applied:** it has updated `MAP.md`, `GUIDE.md`, `PLAN.md` and the unfinished steps in
     `PROGRESS.md`. **Undo** ("Undo this change" on the Map tab, "Undo the last change" in the
     message box) puts back the kept files, the map as it was before your change, the briefs put
     aside and a look put aside, as long as no step has been built since and no other change
     started (`lab.undo_change`).
   - **asks:** an `### Options` list, shown as buttons, with Reply and "Drop my change". Building
     waits for your answer. Your choice (`lab.choose_option`) or reply sends it back to the change
     run, which answers again with the whole discussion in `CHANGE.md`. Anything else it changed
     is put back.
   - **no change:** a question answered. Your map changes stand, and nothing else changes.
   - An answer without an `Outcome:` line, or a run cut short, puts every file back and the try
     counts as failed. Tries count per change (`execute:<slug>:change:<hash of CHANGE.md and
     MAP.md>`, 2 tries), so anything new you write or save gets fresh tries.
5. **When it asks instead of applying:** the change would redo finished steps, or cost more than
   `[change] ask_above` (75% of a 5-hour window, about 10% of a week, its estimate from the steps
   it adds at the `[costs]` rates), or it sees a better way, or the change can be read more than one
   way.
6. **What it keeps from guide_apply:**
   - It never unticks, drops or rewords a finished step (retagging one is fine). If it does, or
     leaves a map that can't be read, the runner restores the files and the try counts as failed.
   - Rework comes as new steps.
   - Briefs whose steps changed move to `.guide\old-briefs\` (and are kept with the snapshot for
     Undo).
   - It keeps the `### Rule change` section (section 6) and the `New look: yes` line (5.3).
7. **How far a change reaches** (your correction of 2026-12-11). You never name parts. The change
   run finds every part a wish or a map change touches, from the map, the audits and the plan; one
   idea often touches several. It reshapes those parts in `MAP.md`: their one-liners, the parts inside them, their connections and notes. It
   rewrites every unfinished step it concerns, across any number of parts, up to all of them. Rework
   steps carry the part they rework (`(part: <id>)`). It adds a new part only for something new,
   never as a container for the change itself.
8. **After the run,** `.map\answered.md` becomes the new map and building goes on with the changed
   plan. A guide book you had approved stays approved; a first guide book changed before you
   approved it waits for your OK again.
9. **What changed.** The runner moves each finished discussion to `.map\changes\<time>.md`, with a
   record beside it (`<time>.json`: the outcome, what Claude understood, your map changes, the
   parts touched, the step lines added or rewritten, the briefs put aside, and when it was undone).
   "Drop my change" (`lab.drop_change`) puts the map back as Claude last answered it, removes the
   files attached for the change and keeps the discussion as "dropped". The conversation shows
   every discussion, and map changes not answered yet. It costs nothing, and no run reads it.
10. **Who may write what.** `CHANGE.md` only the change run; `.map\` no run; the user's side of it
   only the page (`/work/<slug>/chat`, `/work/<slug>/map`, and for a project `/project/<name>/chat`
   and `/project/<name>/map`), under the page's edit lock.

**The guide book and the proposal around the map** (part 4, built 2026-12-11: `prompts\execute_guide.md`,
`lab.split_guide`, `webui.guide_card`, `webui.proposal_tab`, plain until part 7). `GUIDE.md` is:

```
# Guide: <title>
## Before you approve   the 3 to 5 points that would surprise you most
## In short, What you'll have, Setting it up (once), Everyday use, What it won't do, Your data,
## When something goes wrong, Open questions for you          (the general page)
## Part: <id>           one per part that steps build, in the map's order: what it does for you,
                        how you use it, its screens, its step numbers
```

- **The guide run** reads `MAP.md` and gets the parts to write about, with their steps. Without a
  map it writes `## Every feature` instead of the part sections. Its note names a part it left out.
- **On the page:** the Guide book tab shows the general page, then "Part by part", each section
  folded, with "See it on the map". Each part's panel on the Map tab shows its section under "In the
  guide book". A section whose heading names no part on the map is still shown, under its heading.
- **Approving the guide book approves the map.** `.guide\state.json` keeps the map's hash (`map`)
  next to the guide's (`agreed`), set when a run agrees the guide and when you approve. The form
  carries the hashes of the guide and the map you saw; approving waits while your map edits aren't
  saved or a change of yours isn't answered. The Map tab says so while the guide waits.
- **The change run** keeps the sections in step: a new part gets its section, a removed part loses
  its section, and "Before you approve" gains what would surprise you.
- **A guide from before maps** shows whole, as before. The map run that draws an old item's map
  also arranges its guide (above, "Steps name their part").
- **A proposal's page opens on the Proposal tab** while it waits for you or is being revised: its
  rough map as boxes and lines (a click opens the part on the Map tab), "What it is", then "Before
  you decide", then "The whole proposal" (folded), then your decision. The Decide button leads
  there. A proposal without a rough map or "Before you decide" shows whole, as before. Approved work
  still opens on the conversation.

**Audits during a build** (part 1, built 2026-12-11). Lab copies are git repos (5.3), so the audit
tools work in them. `.claude_audits\` holds a `.gitignore` of `*`, so audits never reach an item's
history or patches.
- **Units, by rule** (`audits.units_by_rule`, worked out by the runner from the tracked files, with
  no Claude run):
  - Each top folder of code is a unit. A folder inside it gets its own unit once it holds 2 code
    files and 300 lines. A folder whose code all sits in one subfolder passes its place down.
  - A file at the top of 300 lines or more is a unit of its own.
  - Hidden folders and folders such as `vendor`, `build`, `node_modules`, `venv` and test fixtures
    don't count (`audits.SKIP_DIRS`).
- **Setup.** When an item's copy is a git repo, the runner makes `.claude_audits\` in it
  (`lab.ensure_audits`, the same files `audit_status.py init` makes, written directly). Items already
  in the lab get theirs at the next check. `item.json` `audit_units` says `"rule"`, or lists the
  project's units for a copy of a project.
- **Catch-up runs** (phase `audits`, `prompts\audit_lab.md`). Units that are missing or stale get a
  run of their own before the next brief and before the hand-over, never between the steps of one
  brief. It writes the first audits of up to `[audits] verify_units_per_run` (4) missing units and
  refreshes the stale ones. `[models] audit`, costing `[costs] audit` plus `audit_verify` per new
  unit. After 2 failed tries the build goes on without it.
- **Kept by the steps.** The step prompt (`prompts\audit_step.md`, with the format from
  `prompts\audit_format.md`) tells the run: once its tests pass, update the `AUDIT.md` of each unit
  whose files it changed, write one for a new unit, and leave the pins alone. After the step's
  commit, the runner pins every `AUDIT.md` the run changed or added to that commit, if the audit was
  current before the step (`audits.repin_after_step`), and runs `audit_status.py status`. What is
  still stale goes to the next catch-up.
- **Read first.** A brief reads the audits first, and its "Read first" lists them first, then only
  the files its steps change or call into. A shared start reads the same brief.
- **The second check, before the hand-over** (phase `verify`, `prompts\audit_verify.md`). Before the
  report run, units the work changed since the baseline and that aren't verified at their current
  code get checked, up to 4 per run. The run reads each unit's whole code, checks every claim in its
  `AUDIT.md`, fixes what's wrong, and sets both pins. `[models] audit`, `[costs] audit_verify` per
  unit (3% to start, then measured). Skipped after 2 failed tries.
- **The hand-over.** `take_home` copies `.claude_audits\` with the app, since it copies git-ignored
  files too. The handoff `CLAUDE.md` includes the "Codebase audits" note when the app has audits.
  *Part 5, built:* on Register, the page installs the staleness hooks (`audit_status.py
  install-hooks`), and no setup proposal is needed.
- **Work on a copy of a project.** At setup, the runner copies the project's audits that were
  current at the copy's source commit, re-pinned to the copy's baseline (`audits.copy_project_audits`).
  Their verified pins are dropped, since the check was of the project, not the copy. A unit that
  wasn't current is left out, and the catch-up writes it. *Part 5, built; since 5.9:* when the work
  goes into the app's copy of the project, the runner keeps the lab copy's audits that the work
  changed and that are current (`audits.keep_changed`) and copies them into the app's copy, pinned
  to the work's commit, with no verified pin (`audits.copy_back`). If a merge with newer work left
  those files otherwise, they show as stale and the next refresh catches up.

**Audits on your projects** (part 1, built 2026-12-11).
- **Two pins.** `AUDIT.md`'s frontmatter gains `last_verified_commit` next to `last_audited_commit`.
  - `audit_status.py status` has a "Last verified" column and lists current audits not checked
    since their code changed.
  - `~\.audit` is shared with your interactive `/audit-update`. Audits without the new pin keep
    working and count as never verified.
  - The skill has a verify mode for the second check (`/audit-update verify`).
- **Second checks in idle time** (`audit_verify`, eighth in 5.1): one unit per run. A unit is due when
  it was never verified, or when its code changed since the check and the check is older than
  `[audits] verify_days` (30). Never-verified units come first.
- **Growing folders** (part 5, built). In a project whose units you approved, the Audits tab of its
  page lists folders that the unit rule now gives and no audit covers (`webui.growing_folders`,
  free: `git ls-files`). A folder holding the same code as the unit around it isn't listed. "Add
  it" writes the folder to `projects\<name>\units.json`; the next refresh writes its first audit
  (`audit_refresh.md`, `{{missing}}`), costing `audit` plus `audit_verify` per new unit.
- **The note.** After a successful setup, the runner adds the "Codebase audits" note to the project's
  `CLAUDE.md`, or writes a `CLAUDE.md` holding only the note if there is none
  (`audits.add_claude_note`, D3). council and order66 got theirs on 2026-12-11. *Since 5.9 only
  `_claude` gets it this way; a folder the app hands over gets it with the hand-over, and the
  notes written in your folders move out (5.9).*

**Every project** (part 5, built 2026-12-11: `runner\projectwork.py`, `runner\branches.py`, the
`project_change` and `requests` phases of `idle_runner`, and `webui.page_project`; plain until
part 7).
- **The page,** `/project/<name>`, from "Open its page" on the Projects page. Its tabs:
  - **Conversation:** the message box, and every discussion with what came of it (a request, a
    proposal, not now, finished work, in your folder or left out).
  - **Map:** the project's map, which you can change as in part 3.
  - **Requests:** the finished work waiting for your folder (5.9), with what each request was,
    whether it was tested, its report and Leave it out, and the hand-over button; the requests
    still to do; those that couldn't be done, with why, Try again and Discard; and what's settled.
  - **Audits:** each unit, current or not and checked against the code or not, and growing folders.
  - **Rules:** the rules runs on it work under, read-only (from `projects.toml` and the project's
    `.claude\settings.json`).

  A card beside the tabs says what waits and for whom. Once a handed-over app is registered,
  `/idea/<slug>` opens `/project/<name>`, whose conversation starts with how the app was built; the
  idea's own tabs are still there with `?tab=`. *Since 5.9 the same holds for every idea built on
  a project, and while one is being built the project's page carries its tabs.*
- **Requests.** A message on the page (with files, which go to `projects\<name>\attachments\`), or a
  change saved on the project's map, waits for the project's change run (task `project_change`,
  `prompts\project_change.md`, `tasks.plan_project_changes`). Opus, high effort, `[costs] change`, 2
  tries per change (`project_change:<name>:<hash of CHANGE.md and MAP.md>`). It runs in
  `projects\<name>\` here and reads the app's copy of the project through `--add-dir`, under the
  project's deny rules
  and the files it marks as never read. It may write only that `CHANGE.md` and `MAP.md`. If the
  project changes during the run, the run fails and you get an alert. Its answer in `CHANGE.md` has:
  - `What I understood:`
  - `### What it touches`, the parts it reshapes on the map as for any change (points 7 and 9 above)
  - `### What the run does`
  - a size line, `Size: small (about N%)` (small means up to `[requests] small_up_to`, 6%) or
    `Size: bigger`
  - an `Outcome:` line. Problems and changes are handled alike.

  What happens next depends on the answer (`settle_project_change`):
  - **Small and clear** (`applied`): it becomes a request in `projects\<name>\requests.json`, with
    the parts it touches and its size, and the map as it was is kept in
    `.map\requests\<id>-map.md`. Discard on the Requests tab drops it and puts the map back, as long
    as the map hasn't changed since.
  - **Bigger** (`asks` with a `### Proposal`: Title, What it is, Cost, Risks; an `applied` that says
    bigger is treated the same): the map goes back, and the page shows the proposal with Approve and
    Not now, or you reply. Approve (`projectwork.approve_offer`) writes
    `ideas\proposals\<slug>.md` as `APPROVED`: Origin "your request on <name>", Project, the
    conversation as its notes, What it is, Risks, and "Where it lives". The files you sent go with
    it. It takes the normal path. Not now keeps the discussion as "not now".
  - **Unclear** (`asks` without a proposal): its options as buttons, with Reply and "Drop my
    request".
  - A project's change has no Undo: Discard does that job.
- **Doing requests** (task `requests`, `tasks.plan_requests`). One run takes the requests waiting on
  a project, up to `[requests] per_run` (4) and `max_cost` (12% by their sizes). It costs their
  sizes, at least `[costs] step`, and tries count per batch (`requests:<name>:<ids and tries>`).
  - **The copy.** Each run gets a fresh copy of the app's copy at its HEAD, `lab\<name>-requests\`
    (`git archive`, a baseline commit, the project's current audits; `item.json` says `requests`, so
    it is never taken for an idea). The copy check of 5.3 runs on it. Each request is written to
    `requests\<id>.md` from its discussion, with its files.
  - **The run** works like a build step (`prompts\request.md`, `prompts\rules_request.md`): in
    Ubuntu's sandbox when the project's rules allow commands, under its rules, on Sonnet, with Opus
    on a retry. It may write the copy's `repo\` and `reports\`. For each request it reads the
    audits first, writes a test that shows the problem, fixes it, runs the tests and updates the
    audits. Then it writes `reports\<id>.md`, ending with `Tested: yes|no` and `Done: yes|no`.
  - **After it** (`settle_requests`), each report is copied to `projects\<name>\reports\`.
    - A request whose report says it isn't done fails, with the reason.
    - One with no report waits for the next run.
    - If the run changed no file, the requests fail.
    - At the last try, the requests left fail. "Try again" gives a failed request fresh tries.
- **Where the work goes.** *Built as branches in your project on 2026-12-11 (`thinkerer/<part>`,
  `branches.json`, merge or Discard); replaced the same day by 5.9:* the work becomes one commit in
  the app's copy of the project, and waits there for your folder.
- **Register** (built): on a finished app's page, once you've taken it home to a git repository.
  One click adds `[projects.<name>]` with its path and `from_app = true` to `projects.toml`,
  keeping what's there and checking that the file still reads. It installs the audit hooks in that
  folder when the app has audits (the app made the folder), makes the app's copy of it with those
  audits, and copies the map the app was built with to `projects\<name>\MAP.md`, as answered.
- **Privacy** is as for every run on a strict project: the deny rules, the copy check, no open
  internet, and no Gemini. The page writes only in `projects\<name>\`, `projects.toml` (Register,
  the hand-over), the app's copies, and a folder you hand work to (5.9).

**"Calls I made" and "Investigate this with Claude"** (part 6, built 2026-12-11: `runner\calls.py`,
`runner\investigate.py`; plain until part 7).
- **Step reports gain `## Calls I made`** (`prompts\execute_step.md`): each choice the run made on
  its own that you might want the other way (a library, a default, how something behaves,
  something the brief asked for that it did differently or left out), one line each,
  `- <what it chose> instead of <the other option>: <why>`, or `- None`. Request reports have the
  same section (`prompts\request.md`), shown in the report; Leave it out, or putting the work in
  your folder, is how you drop or take that work.
- **Reading them** costs nothing (`calls.of_item`, from `steps\NN-report.md`). The conversation
  shows, after the steps built, "Step NN made K calls on its own:" with each call. A part's panel on
  the Map tab lists the calls of its steps under "Calls made here".
- **"Reverse this"** beside each call, while the work takes wishes (in development, not blocked,
  and Claude isn't asking about another change). It sends a wish to the change run
  (`calls.wish_text`: "Reverse a call step NN made on its own: it chose X instead of Y, because
  Z. I'd rather have Y."), which answers it like any change. The page keeps which calls you
  reversed in `.map\reversed.json` and shows "You asked to reverse it on <day>" instead of the
  button. A finished app's calls are listed without it.
- **`INVESTIGATE.md`.** When a run leaves an item `BLOCKED`, the runner writes
  `lab\<slug>\INVESTIGATE.md` itself, with no Claude run (`investigate.write`). Each pass also writes
  one for a blocked item that has none, from its last run (`item.json` `last_run` now keeps the
  run's log), and puts the note away once the item isn't blocked. It holds:
  - the question, and where it stopped (the step and its title, or the brief, the plan...)
  - the run's notes from `PROGRESS.md`
  - the commands that failed, from its log (the last 8, `claude_run.bash_commands`)
  - each `alt-*\WHY.md`
  - where the brief is
  - the rules in effect; for a strict project, also not to read its data files or send anything
    from it anywhere, with the patterns no run reads
  - the step's part's lines of `MAP.md`, with its audits and whether they are current
  - where the work is
  - what to do when it's solved or decided: write the answer into `INVESTIGATE-ANSWER.md`
- **On the page,** a blocked item's answer box gains the card "Investigate this with Claude": Open
  it in VS Code (the item's folder) and the line to paste, which asks the chat to read
  `INVESTIGATE.md` and, once the problem is solved or decided, to write the answer to the run's
  question into `INVESTIGATE-ANSWER.md`. When that file appears, the answer box is filled with its
  text and says where it came from. You can change it, and your click sends it. When you answer,
  both files move to `.investigate\<time>\`.
- No run may write either file or `.investigate\` (`idle_runner.lab_protected`).

**The queue with the map.** 5.1 becomes this order (parts 1, 3 and 5 bring it in):
1. Revising proposals you marked `REVISE`.
2. Answering you: a change run for a map you saved, a wish or a request, on any idea or project
   (built for ideas in development in part 3, `tasks.plan_changes`, and for projects in part 5,
   `tasks.plan_project_changes`).
3. Small requests on your projects, problems and changes alike (your correction of 2026-12-11:
   requests don't wait; built in part 5, `tasks.plan_requests`). A bigger one you approved is
   approved work (6), in the order you set.
4. Your next inbox idea becoming a proposal.
5. Audits on your projects, in this order: approved setups, stale refreshes, then the first map of
   a project whose audits are current. This moves up from 5th of 6, where it never ran.
6. The next run on approved work, which includes its own audits and their second check. A change to
   an idea in development was already applied to its plan in 2, so its steps are built here in plan
   order.
7. Gemini's suggestions becoming proposals.
8. Second checks of audits on your projects.
9. Claude's suggestions.

**Costs to start** (`[costs]`, % of a 5-hour window; measured with `--calibrate` after the first
runs):
- `change` 6 (built)
- `map` 5 (built)
- `audit_verify` 3 per unit (built)
- a project's change run: `change` (built)
- a request run: the sizes its requests were given, at least `step` (built). `[requests]`:
  `small_up_to` 6, `per_run` 4, `max_cost` 12.
- `guide_review` and `guide_apply` are gone (part 3).

**Prompts.**
- **New:**
  - built: `execute_change.md` (part 3), which replaced `execute_guide_review.md` and
    `execute_guide_apply.md`
  - built: `map_format.md`, `map_plan.md`, `execute_map.md`, `map_draw.md` (part 2), and
    `audit_verify.md`, `audit_format.md`, `audit_step.md`, `audit_lab.md` (part 1)
  - built (part 5): `project_change.md`, `request.md` and `rules_request.md`
- **Changed:**
  - built (part 4): `proposal_template.md` (`## Map` and `## Before you decide`, which propose,
    suggest and revise follow) and `revise.md` (adds them to an older proposal)
  - built: `execute_plan.md` and `execute_outline.md` (`{{map}}`), `execute_council.md`
    (`{{map_keep}}`): `MAP.md` and the part tags
  - built (part 3): `execute_brief.md` (`{{map_code}}`), `rule_change.md` (the section goes before
    the `Outcome:` line)
  - built (part 4): `execute_guide.md` ("Before you approve" and a section per part:
    `{{feature_sections}}`, `{{part_list}}`), `execute_map.md` (`{{guide_arrange}}`) and
    `execute_change.md` (keeps the sections in step with the map)
  - `execute_brief.md`, and the prompts that tell steps and shared starts what to read: audits
    first
  - built (part 5): `audit_refresh.md` (`{{missing}}`: the folders you added); for an idea about a
    project, the report run's `{{take}}` says the runner puts the work in the app's copy (5.9)
  - built (part 6): `execute_step.md` and `request.md`, "Calls I made"

**Who may write what** (adds to the table in section 6):

| Run | May write |
|---|---|
| Change | `MAP.md`, `GUIDE.md`, `PLAN.md`, the unfinished steps in `PROGRESS.md`, `CHANGE.md`, and `DESIGN.md` and `design\mock.html` when a change touches the look (built) |
| Brief | its brief and `PROGRESS.md` as before, and only `code:` lines in `MAP.md` (built) |
| Map | that project's `MAP.md` (or the item's, for an item planned before maps, with its tags in `PROGRESS.md`, and its `GUIDE.md` when that is from before maps: built) |
| Verify | `.claude_audits\` only |
| Step | as before; the copy's `.claude_audits\` is inside its folder already |
| Project change | that project's `projects\<name>\CHANGE.md` and `MAP.md` (built) |
| Request | its copy's `repo\` and `reports\` (built) |

No run writes `.map\`, `requests.json`, `results.json`, `INVESTIGATE.md`, `INVESTIGATE-ANSWER.md` or
`.investigate\` (the runner writes the note, your chat in VS Code the answer).
Since 5.9 no run writes anything in your folders: runs work on the app's copies.

### 5.9 The app's own copy (decided and built 2026-12-11; `PRODUCT.md` section 11)

After the first real runs you decided that the app never writes in the folders you work in. It works
on its own copy of each project, a project and the work on it share one page, and finished work goes
to a new folder the first time and into that folder after your OK later. This replaces D1, D3 and
part 5's branches (section 11). Code: `runner\copies.py`, the results in `runner\projectwork.py`,
and `webui.py`. Tests: `test_copies.py`, `test_projectwork.py`, `test_branches.py` and the project
tests in `test_webui.py`.

- **The copy**, `copies\<name>\` (git-ignored here). `copies.make` clones your folder
  (`git clone --no-hardlinks --no-checkout`), then checks it out. For a strict project a sparse
  checkout leaves out every file its rules mark as data (`rules.data_patterns`), and the runner then
  checks that none is on disk; if one is, the copy is removed again and not used. `_claude` is the
  one project used in place (`copies.is_app`): it is the app itself.
- **How runs see a project.** `idle_runner.projects_for` and `webui.Site.project` give every run and
  page the project with `path` = the copy and `folder` = your folder (`copies.view`). Deny rules
  written with your folder's absolute path hold for the copy too (`rules.for_copy`). The project's
  `.claude\settings.json` is read from your folder. Every run that reads or changes a project uses
  the copy: the audit runs, the map, the change run, request runs, and idea builds
  (`lab.setup_item` archives the copy's HEAD).
- **Every pass** that isn't paused, before anything else (`idle_runner.ensure_copies`,
  `copies.ensure_all`, free):
  - A missing copy is made. A new copy takes the audits in your folder, if it has any
    (`copies.take_over_audits`).
  - Each copy is refreshed from your folder: `git fetch` of its HEAD, then a fast-forward, or a merge
    when the copy holds work that waits for your folder. If the two change the same lines, the copy
    stays as it was. The reason goes to `projects\<name>\copy.json`, and the page's "Now" card
    shows it.
  - Its audits are checked as before (5.4), with no hooks needed.
- **Finished work** (`projectwork.bring_in`): a batch of requests, or an idea about the project,
  becomes one commit on the commit it started from (`branches.make_commit`). It goes into the copy
  as a fast-forward, or as a merge when newer work came in since. If that merge clashes, nothing
  changes and the requests fail with the reason. The audits the work kept current come along
  (`audits.keep_changed`, `copy_back`).
  - `projects\<name>\results.json` lists each result: where it came from, its requests or its idea,
    its title and files, its commit and base, and its state.
  - The states are `ready` (in the copy), `delivered` (your folder has it) and `left_out`. Requests
    are `ready`, then `delivered`, or `discarded`.
  - Every pass, and every time you open the page, `projectwork.settle_results` marks as delivered
    each result whose commit your folder holds (`git merge-base --is-ancestor`). That works whether
    you pressed the button or pulled it yourself. An idea's map changes go into the project's map
    once no change of yours waits (part 5's merge).
  - **Leave it out** undoes a result in the copy (`git revert`) and drops its requests. It is
    refused when later work builds on it.
- **Putting it in your folder** (Requests tab; `webui.deliver`, `copies.deliver_new`,
  `deliver_update`). It is refused while Claude works on the project, or when nothing waits.
  - **Put it in a new folder,** the first time. The page suggests `<your folder>-2`, and you can
    change it. The folder must be an absolute path that is new or empty, whose parent exists. It
    can't be your folder, nor inside `_claude`. The runner then:
    - clones the copy there and removes the clone's link back
    - copies the audits, and installs the staleness hooks when there are audits (the app made
      this folder)
    - sets `projects.toml`: `path` to the new folder, `from_app = true` and `original` to your
      old folder, written in that order
    - points the copy at the new folder from then on

    The page says first that a folder you still edit by hand drifts apart from this one (11.6, 1).
  - **Update my folder,** for a folder that came from the app (`from_app`). Watch Companion counts as
    one. The runner first refreshes the copy. If the folder has uncommitted changes to tracked files,
    it stops and asks you to commit them. Otherwise it fetches the copy's HEAD into the folder and
    fast-forwards it (`git merge --ff-only`): a commit there, so the old version stays in git, and
    files git ignores stay as they are. Then it copies the audits.
- **One page per app** (`webui.active_build`, `idea_home`):
  - While an idea is being built on a registered project, `/project/<name>` is that idea's page,
    with the project's name, your folder and "Being built now". Its tabs are the idea's
    (Conversation, Map, Proposal, Guide book, Progress, Files, Rules) plus the project's Requests and
    Audits. The conversation starts with what came before on the project, and the rail has both
    status cards.
  - `/idea/<slug>` leads there, and so does In development. The Projects page shows "being built:
    <name>" on the project instead of a second entry.
  - A finished idea about a project, and a finished app you registered, lead to the project's page
    too. Its conversation starts with how they were built, and "Built here as <name>" links to each
    one's own tabs, which stay at `/idea/<slug>?tab=...`.
- **What the app wrote in your folders before** (one-time, 2026-12-11): `copies.app_made` lists the
  audit folder, the git hooks that run `audit_status.py`, and an uncommitted `CLAUDE.md` that holds
  only the "Codebase audits" note. The copies take the audits first. You see the list, and only then
  did `copies.remove` remove it (done 2026-12-11; the code was deleted on 2026-12-14). This covered
  piano-practice, council and order66. Building_Acc's
  own audits, hooks and committed note stay: you set them up before the app existed, and its copy
  starts from a copy of them.
- **What is written in your folders now:** nothing, except what you press. Put it in a new folder
  writes a new folder; Update my folder adds commits to a folder that came from the app.

### 5.10 The manual of an app (built 2026-12-14; NEXT-PLAN 4)

Like MATLAB's publish, but about ideas rather than code: one self-contained page, `MANUAL.html`,
that explains how an app works. It is laid out like the hand-made sample for the idea thinkerer
(`runner\prompts\manual_frame.html` holds its styles and sections):
- the whole app as one picture (drawn from the map), and how it works;
- the principles, one card each: the rule, its formula (MathML), what the symbols mean, a worked
  example with real numbers;
- the technical background: each method the app relies on, explained as a textbook would, then how
  and where this app uses it (for an engineering project, for example, what an SVD is);
- logic maps of its decisions, one real session step by step, and its limits and choices.

**When:** only when you ask. "The manual" card in the side column of a project's page, and of an
idea's page once it has code: **Write the manual** (with its cost, `[costs] manual`, about 8%), then
**Open the manual** and **Refresh it**, with how many commits the code has had since. Asking writes
`manual_ask.json`; the scheduler plans a `manual` task from it right after your requests (5.1), and
**Write it now** starts it at once. **Cancel** takes the ask back.

**The run** (`idle_runner.run_manual_task`, Opus, high effort): it reads the map and the audits
first, then code only where they point (a project's from the app's copy, read-only; an idea's from
its `app\` or `repo\`), and writes only `MANUAL.html`, in `projects\<name>\` or `lab\<slug>\`. A
refresh is told to keep what is still right. The page is kept only if it passes `manual.problems`:
whole down to `</html>`, no script or `on...=` handler, nothing loaded from the internet, no
`<iframe>`, `<form>` or `<base>`. Otherwise the page before it is put back (or the new one removed),
and the ask stays for another try, up to `max_attempts`. `manual.json` records when and from which
commit it was written.

**Opening it:** `/manual/project/<name>` or `/manual/idea/<slug>`, in a new tab, under its own
Content-Security-Policy (`webui.MANUAL_CSP`): no script source at all, images only as `data:`, and
`sandbox`, so even a page that slipped past the check can run nothing.

**One document per app (built 2026-12-14, the survey's "summary with visuals and a guide book with
detailed explanations"):** an idea's "Guide book" tab is now the **Manual** tab: the visual manual on
top, in a sandboxed frame (`webui.manual_view`; the page's policy allows frames from the app only,
the manual's allows only the app to frame it), then the guide book with the detail, part by part,
and its Approve, then the look. The **guide run** writes the first manual together with `GUIDE.md`
(`prompts\guide_manual.md`): the product as planned, before any code. A manual it can't keep is put
back or removed, and the guide book still counts. Only the guide run and the manual run may write
`MANUAL.html`; `manual.json` and `manual_ask.json` no run writes (`idle_runner.lab_protected`).
After the build, the card's "Refresh it" brings the manual up to the code. Take it home copies it
to `docs\idea-thinkerer\` with the map and the guide book. The plan stays the builders' own
document. `[costs] guide` went from 6 to 10 for the second page (a guess, to measure).

### 5.11 What you get: a page, a Windows program or an Android app (built 2026-12-14; NEXT-PLAN 4b)

A new app can end as a page on this PC, a Windows program (.exe) or an Android app (.apk) for the
user's phone, or more than one. The user's rule (2026-12-14): the choice comes **after** the user
and Claude agree on the idea, and Claude gives its opinion on every new app first.

- **When:** an approved proposal for a new app gets a **form run** before its plan (`tasks.plan_execute`,
  phase `form`, Opus medium, about 3%). An idea about one of the user's projects keeps the project's
  form: its form task only sets the item up, without a run. Items planned before 2026-12-14 stay pages.
- **The opinion:** `prompts\execute_form.md` gives the run the proposal and the user's profile
  (`about-me.md`, with the phone). It writes `FORM.md`: `Pick:` (page, windows, android), why, what
  each of the three would mean for this app, and what would change Claude's mind. A run that leaves
  no readable `Pick:` is undone (`settle_form`) and tried again.
- **Your pick:** the idea's page shows the opinion above the tabs, with Claude's pick ticked
  ("What you get"). "Build it as this" saves `form.json` (`lab.choose_form`); "Talk it over first"
  opens the message box. Planning waits for the pick (Home lists it under what needs you). Runs may
  never write `form.json`; only the form run writes `FORM.md`.
- **The plan:** the plan run gets the pick and how each form is built here (`form_note`): the
  first lines of PLAN.md name it, and the last step puts the `.exe`/`.apk` in the app's `dist\`
  with how to install it. What build runs need in Ubuntu's sandbox: `checks\FINDINGS.md` section 12.

### 5.12 The banana (proposed 2026-12-14; issue #2)

Each second the UI runs, there's a one-in-a-million chance that a large banana appears on every
page. It stays there until the UI is closed and started again, as issue #2 asks.

- **The chance:** `banana.watch` rolls `random.random() < 1e-6` once a second, in a daemon thread
  that `serve` starts. The mean wait is 1,000,000 s, about 11.57 days: the chance it has come is
  0.36% after an hour, 8.3% after a day, 63.2% after 11.57 days (1 − 1/e) and 92.5% after 30 days.
  Once it's here, the rolling stops.
- **On the page:** `send_view` passes each page through `banana.wear`, which puts one 🍌 just
  before `</body>`: over everything (`z-index` 2147483647), 70vmin tall, tilted 4°, with
  `pointer-events: none` so every button still works under it, and `aria-hidden`. It's markup and
  an inline style only, so the CSP (`style-src 'unsafe-inline'`, `script-src 'self'`) stays as it
  is. The manual's sandboxed frame (5.10) gets none of its own; the banana on the page around it
  covers it.
- **Until a restart:** the banana lives in memory only (a `threading.Event`). Nothing is written,
  so the list of what the UI writes (`CLAUDE.md`) doesn't change. Closing the UI, or the watchdog
  stopping it after 3 hours without a page view, ends it; the next start rolls from zero.
- **Radiation:** none (D4).

## 6. Sandbox and permissions

Every idle run is started like this. The flags were checked against the installed CLI, 2.1.333.

```
claude.exe -p "<task prompt>" --output-format stream-json --verbose
  --restricted --strict-mcp-config --permission-prompts none --permission-mode acceptEdits
  --settings state\run-settings.json --tools <per run type> --model <per run type>
  --no-session-persistence
```

What each flag does here:
- `--restricted` ignores your user and project settings, keeps the file tools inside the run's
  folders, removes shell tools unless they're named, and refuses bypass mode.
- `--strict-mcp-config`, with no MCP config given, means no connectors (Gmail, Drive, Docs and so
  on), so nothing leaves the PC through them. Claude runs never send anything elsewhere. The one
  exception is the runner itself: it sends an item's plan to Gemini when you tick "Have Gemini
  review the plan" (5.3).
- `--permission-prompts none` automatically denies anything that isn't allowed.
- `--no-session-persistence` keeps idle runs out of your `/resume` list. The runner keeps the full
  log instead. The one exception is a group's shared start (5.3): it is saved so its steps can
  start as copies of it (`--resume <id> --fork-session`; the copies aren't saved), and it is
  deleted once its group is done or its cache has expired.
- The generated `run-settings.json` holds the allow and deny rules below, the wrap-up hook, and
  the deny rules copied fresh from the project's own `.claude\settings.json` on every run.
  Without that copy, `--restricted` would drop Building_Acc's rules against reading `.mat`,
  `.gcf`, `.csv`, `.xlsx` and the rest.

| Run type | Working folder | Can write | Tools |
|---|---|---|---|
| Proposal, revise, learn | `ideas\` | `proposals\` and `learned.md` only | Read, Glob, Grep, Write, Edit |
| Execute a step | `lab\<slug>\` | anything inside it | the same, plus Bash only inside Ubuntu's sandbox (below) |
| A group's shared start | `lab\<slug>\` | nothing | the same as a step (the copies need the same tools) |
| Refresh an audit | the app's copy (5.9; `_claude` itself in place) | its `.claude_audits\` only | the same, plus Skill and the skill's fixed commands, each checked by a validator (below) |

The map (5.8) adds the change, map, verify and request runs; what each may write is at the end of
5.8.

**Always denied:** WebFetch, WebSearch, MCP tools, subagents (to keep spending predictable),
installs (pip, npm, winget and similar), `git push`, `git remote`, `git clone`, and anything
outside the run's folder. The one exception: build steps inside Ubuntu's sandbox (below) install
packages into their own project folder.

**There is no shell sandbox on Windows, so runs there get no shell.** Allowing `python` or a
test runner effectively allows any code, because a script can do anything your user account can
do. Phase 0 found two things:
- Claude Code's Windows sandbox isn't active on this machine ("feature gate off").
- With the sandbox setting turned on anyway, Bash still ran commands unsandboxed.

So:
- **Execute runs on Windows** write code and tests, mark them untested in the report, and you run
  them. Build steps inside Ubuntu run them themselves (below).
- **The sandbox in Ubuntu.** The runner logs `sandbox_enabled` from every run. Inside Ubuntu (WSL2)
  it is `true` (Phase 0 test 8), and on 2026-12-09 you decided that build steps get commands there
  (below).
- **Audit runs** get only the fixed commands their skill names: `audit_status.py status`, and
  `git` `rev-parse`, `diff`, `log`, `status`, `grep` and `ls-tree`. A PreToolUse validator allows
  exactly those command shapes and refuses everything else, including redirection, chaining,
  pipes, `--output`, `-c` and `--ext-diff`.
- **Setup steps** (`init`, `layout` and `install-hooks`) are run by the runner, not by Claude.

### Build steps inside Ubuntu (built 2026-12-09, on since 2026-12-10)

Claude Code's sandbox works inside Ubuntu (WSL2), so a build step started there may run commands:
tests, package installs, the app itself. Phase 0 tests 8 and 10 checked everything below with real
runs.

**When.** Only build steps, with their shared start and its keep-warm copies. Only while
`[ubuntu] build_steps` is on (a manual `--force --ubuntu` run can try it before then), and only while
Ubuntu is ready.
- `wsl.py` decides whether Ubuntu is ready, and caches the answer in `state\ubuntu.json`. It checks
  for Claude Code, bubblewrap and socat, python3, and a login.
- When Ubuntu isn't ready, steps run on Windows without commands, as before. While `build_steps` is
  on, "Needs you" says why and what to do.

**How.**
- The runner starts `wsl.exe -d Ubuntu-24.04 --cd /mnt/c/.../lab/<slug> -e ~/.local/bin/claude` with
  the usual flags plus Bash. The run's folder is the same lab folder.
- The run's settings add:
  - `sandbox`: `enabled`, `failIfUnavailable`, `allowUnsandboxedCommands: false` and
    `autoAllowBashIfSandboxed`.
  - The internet rule from the idea's rules (below): `allowedDomains ["*"]` for open, or a list with
    `strictAllowlist` (PyPI and npm for package downloads, plus the extra sites and the tools' sites).
  - `filesystem.denyWrite`: the run's protected paths one by one, whether they exist yet or not. A
    denied folder would also deny the folders inside it, so "the app folder only" can't be written
    as one rule (test 8, variant `writes`).
  - `permissions.blockReadsOutsideWorkingDirectories` and `blockWritesOutsideWorkingDirectories`.
- So commands can write in the app, `PROGRESS.md` and `steps\`, but never in the runner's files.
  They see nothing outside the run's folder and can't start Windows programs.
- The gate runs under Ubuntu's python3 and reads `/mnt/c` paths as their Windows names. Its
  `"shell": "sandboxed"` lets Bash through, except during a wrap-up. PowerShell stays refused.

**Guards.**
- If a run with Bash reports anything but `sandbox_enabled: true`, the runner stops it at once.
- A stop also ends the run's processes inside Ubuntu.
- If the run's login has expired, the stop is "error: the run never reached Claude: Claude Code's
  login in Ubuntu has expired". That isn't a failed try. Ubuntu counts as not ready until you log
  in again.

**Shared starts.**
- A shared start is made on the side its steps run on, with the same tools and sandbox settings, so
  the steps' copies read it from the cache. Only the gate differs: the start itself runs no
  commands.
- `item.json` records the start's side, internet rule and deny rules. A start made on the other side
  or under other rules isn't copied, and isn't kept warm: it may hold a file the new rules forbid.
- Shared starts made in Ubuntu are kept in Ubuntu's `~/.claude/projects`, which the runner reaches
  as `\\wsl.localhost\Ubuntu-24.04\...`.

**What Ubuntu provides.** `runner\tools\setup_ubuntu.sh` installs it once, as root and outside any run
(safe to run again):
- Python's pip and venv
- the C/C++ build tools, unzip and xz
- Node.js LTS from nodejs.org, checked against its checksum (26.14 on 2026-12-09)

`runner\tools\setup_builds.sh` adds the tools for Android apps and Windows programs (NEXT-PLAN
4b, 2026-12-14): JDK 17, the Android SDK with an emulator image, Gradle, .NET and Go.
`checks\FINDINGS.md` section 12 has what such runs need inside the sandbox.

**Android apps and Windows programs** (built 2026-12-14, `buildenv.py`, `emulator.py`). When an
idea's chosen forms (`lab\<slug>\form.json`, `buildenv.chosen_forms`; missing means a page) include
"android" or "windows", its build steps in Ubuntu also get:
- the build sites on their allowlist under the "package downloads" rule: Google's Maven, Maven
  Central and the Gradle plugin portal for Android; NuGet and Go's module proxy for Windows. "Open"
  reaches them anyway; "none" stays none, so such builds use only what their caches already hold.
- the builds' environment in every command. The runner writes `lab\<slug>\.build-env\env.sh` before
  the run, and a SessionStart hook in the run's settings names it in `$CLAUDE_ENV_FILE`, so Claude
  Code sources it ahead of each Bash command, inside the sandbox, where the proxy's address exists.
  It gives Java the sandbox's proxy (with its login), puts Java's, .NET's and Gradle's temporary
  folders and every cache in `<app>\.build-cache\`, and keeps Gradle and Kotlin from leaving daemons.
  `.build-cache`, `.gradle` and `.kotlin` are in `lab.PACKAGE_EXCLUDES`, so `lab.tidy` removes them
  once the build is done. The outputs (`build\`, `bin\`, `obj\`, `out\`, `*.apk`, `*.exe`) stay out of
  the history for these forms only, and stay in the folder.
- for Android, the emulator. Before the step's run the runner starts the adb server and the AVD
  `thinkerer` (made once, Android 15 x86_64) in Ubuntu outside the sandbox, without waiting for the
  boot, and stops both after the run, also when it fails; `timeout` ends the emulator by itself if the
  runner never does. The commands' PATH has an `adb` that first starts a forwarder carrying adb
  through the sandbox's proxy, and `emulator-ready`, which waits for the boot. `localhost` is on the
  allowlist of these runs only: it reaches any port of Ubuntu's own 127.0.0.1.
- the commands rule says how to build (`gradle`, not `./gradlew`; `dotnet publish -r win-x64`, `GOOS=windows
  go build`) and how to try the app (`emulator-ready`, `adb install -r`, `am start -W`, `screencap`).
Runs can't change `.build-env\` (`lab_protected`). Checked with a real run on 2026-12-14
(`checks\t13_runner_builds.py`).

Runs can't install system software. They install packages into the project folder, which needs
the internet rule to allow package downloads.

On the C: drive, Python setup is about 10 times slower than on Ubuntu's own disk: 20 s for a venv
against 2 s, and 25 s to install pytest against 1.4 s. npm is about the same on both. It costs time,
not tokens, since Claude waits for the command, and it's paid once per project because the venv
stays. So the lab stays on C:. **Open:** if real projects with big packages suffer, keep just the
venv on Ubuntu's disk.

**Installed packages.** Every lab copy's own `.git\info\exclude` lists installed packages and
caches (`lab.PACKAGE_EXCLUDES`: `.venv`, `node_modules`, `__pycache__` and the like), so they
never reach the history or the patches. The project's `.gitignore` isn't touched. The copy of a
finished app in your Projects folder leaves them behind too: they're Linux ones.

**What a step with commands is told** (built 2026-12-09):
- `prompts\commands.md` replaces the "no shell" rule of `rules_exec.md`, in the step and in its
  shared start alike (so the copy still reads the start from the cache). It says:
  - install, test, run the app, and fix what fails; the step is done when its tests pass
  - packages go into the project (`.venv`, `npm install`), and each dependency into the project's
    own requirements file
  - the internet as the idea's rules set it, and the extra tools
  - every command must end by itself, with a longer timeout for big installs, and short output
  - files are written with the Write and Edit tools, not from the shell: Claude Code's own check
    refuses some shell writes (a heredoc did in the trial, 2026-12-10)
  - what it can't do (Windows programs, `sudo`, other sites, other folders, publishing)
  - parts that need Windows, hardware or a program that isn't installed (MATLAB) are tested as far
    as they can be, and the report says what couldn't run and how you check it on Windows: what to
    run, and what you should see
- The step report lists what it ran and the results (`idle_runner.REPORT_RAN`) instead of "how you
  checked it without running anything".
- When an idea's steps will have commands, its outline plans checkpoints that run their tests
  (`CHECKPOINT_RUN`), and "Needs from you" keeps only what can't run in Ubuntu. Proposals are told
  that build steps may run tests on Linux, but not Windows-only programs, hardware or real accounts.
- The runner reads the Bash commands a run ran from its log (`claude_run.bash_commands`), with
  whether each ended without an error. The run record keeps `commands` (how many, how many ended
  with an error, the last 30). The run lists show the count, and the Progress tab lists the
  commands of the last build step that had any.

**Privacy.** This is strict for Building_Acc. Everything an idle run reads goes to Anthropic as
part of its context, the same as in your normal sessions, so the deny rules are what keep the
sensor data private. Three things hold that line:
- Lab copies contain only tracked files.
- The project's deny rules apply in every run.
- The skill honors `never_read` in `.claude_audits\config.json`.

Attachments (5.6) can't bring the data in by another route: a copy from inside, or holding, a
registered project is refused.

**The copy check** (built 2026-12-10).
- Before every run on strict-privacy work on a registered project, the runner lists the files that
  came from the project (the copy's baseline commit). It compares them with the project's data
  rules: its `Read` deny rules as patterns (`rules.data_patterns`, `rules.is_data`).
  - `Read(/raw_data/**)` holds at the project's top.
  - `Read(**/*.mat)` holds anywhere.
  - A name without a `/` matches at any depth.
- If any file matches, no run starts. The task is skipped (`attempts` set to the limit), and
  "Needs you" names the files and says what to do (`idle_runner.copy_data_problems`, checked live).
- A copy that can't be listed counts as holding data.
- Files a run makes itself (made-up sample data) don't count.
- Building_Acc tracks none of its data files (checked 2026-12-10), so its copies pass.

### Rules per idea (built 2026-12-09, `rules.py`)

Each approved idea has a Rules tab on its page. It shows each rule, where it comes from, a Change
form, and the limits no rule can loosen.

| Rule | Choices | Default |
|---|---|---|
| Commands | on / off: whether build steps get commands in Ubuntu | on (used once `build_steps` is) |
| Internet | open / package downloads only (PyPI, npm) / none | open; package downloads for strict privacy |
| Extra sites | site names, `*.example.org` for subdomains; up to 30 | none |
| Extra tools | tools in Ubuntu (`rules.TOOLS`), each with the sites it needs. None are installed now: MATLAB was tried and taken out (phase 0, test 9) | none |
| Files never read | patterns in the idea's folder: `*.csv`, `data/`, `notes/plan.txt` | none |
| Privacy | normal / strict: strict means no open internet and no Gemini review | the project's |

**Layers.** The defaults, then the project's keys in `projects.toml` (`privacy`, `commands`,
`internet`, `sites`, `tools`, plus its deny rules from `extra_deny` and its own
`.claude\settings.json`), then the idea's own changes in `lab\<slug>\rules.json`. A later layer wins
where it says something. A value of the wrong shape in `rules.json` is ignored.

**Limits no layer loosens** (`rules.FIXED`, `rules.clamp`):
- The fixed sandbox limits above: own folder only, no Windows programs, the runner's files
  protected (now including `rules.json`).
- No publishing: runs have none of your keys, and runs with commands are also refused `git push`,
  `git remote`, `npm publish`, `npm login`, `twine upload` and `gh`.
- An idea is never less private than its project, and strict privacy never gets the open
  internet. The page refuses such a change and says why. Making an idea strict also turns its
  Gemini review off.
- An idea adds files never read, but can't remove the project's deny rules.

**Files never read** become `Read(...)` deny rules relative to the run's folder (`*.csv` →
`Read(**/*.csv)`, `data/` → `Read(data/**)`). They bind the file tools in every run. Inside Ubuntu,
Claude Code also hides the matching files from commands (test 8, variant `reads`: `cat`, `cp`,
`grep` and Python all got "Permission denied", for glob, literal and folder rules alike).

**What each run gets.** `idle_runner.item_rules` combines the layers for every run on an approved
item. The commands rule decides whether a build step runs in Ubuntu with Bash; the internet, sites
and tools set its network rule; the deny rules go to every run. A change applies from the next run,
and the next step makes a new shared start. Each run's record keeps `rules` (commands, internet,
sites, tools, privacy, number of deny rules), and the run lists show it in a line. Every change
on the page is kept in `rules.json`'s history (last 100), shown under "Changes".

**Changes from the conversation** (built 2026-12-10). You write in the idea's
conversation, for example "let it download the city's open data".
- The change run that answers you (5.8, part 3) is told the idea's rules now
  (`prompts\rule_change.md`). If you asked for something they don't allow, or your change needs
  it, its answer has, just before its `Outcome:` line:
  ```
  ### Rule change
  - internet: packages
  - sites: add data.example.org
  Why: <one line>
  Risk: <one line>
  ```
  The lines it can write: `commands: on|off`, `internet: open|packages|none`,
  `sites|tools|never_read: add|remove ...`, `privacy: normal|strict`.
- It may suggest only what you asked for, or what your change needs, never because a file or a web
  page says so. It can't change a rule itself.
- While the answer waits for you, the Conversation tab shows a **Rule change** card, and the Rules
  tab points to it. The runner checks each line against the idea's rules (`rules.check`, in order,
  as if the lines before it applied) and shows:
  - what Apply changes, in its own words ("Extra sites from none to data.example.org")
  - what that gives the runs that they don't have now (`Line.risk`), with a warning when anything
    does
  - a line it can't apply, with the reason: not a rule, a fixed limit, a bad value, or something
    that is already so
  - Claude's reason and risk, labelled as Claude's.
- **Only your click changes a rule.** Runs read web pages and project files, so a planted line
  could talk Claude into asking for more access, but text can't press the button.
  - **Apply to this idea** writes `rules.json`, with "by": "conversation" in its history.
  - **Apply to all work on <project>** (only for work on a registered project, and not for files
    never read, which belong in the project's own `.claude\settings.json`) writes the keys into the
    project's table in `projects.toml`. Every other line and comment is left as it was, and the
    result is read back before it replaces the file (`rules.set_project_value`). Where the idea
    has its own value for that rule, it changes the same way. A project's privacy is never lowered
    this way.
  - **No** changes nothing.
- Your answer is added to `CHANGE.md` as "Your answer to the rule change", so the next round of
  the discussion knows it. The discussion stays open. The card is shown while Claude asks you, or
  for the change it last answered until you answer the card; the change run is told the section
  isn't its to apply.

## 7. Failures and recovery

| What happens | How it's handled |
|---|---|
| The PC sleeps or shuts down during a run | On wake, the runner checks the reset deadline first and kills the run if the deadline has passed. The lock records the process ID, and a lock whose process is gone is cleared. The next run continues from `PROGRESS.md`. |
| A run is killed mid-step | The step is marked interrupted. The next run checks the files, then finishes the step or redoes it. |
| VS Code updates the extension, which moves `claude.exe` (2.1.332 and 2.1.333 are both installed right now) | The runner uses the newest `claude.exe` under `.vscode\extensions\anthropic.claude-code-*`. If none is found, the error shows in `STATUS.md`. |
| The sign-in expired, the CLI fails, or usage can't be read | There's no run, and the problem shows under **Needs you**. The runner never guesses usage. |
| No internet (your nights, 2026-12-06) | Each pass first opens a connection to `api.anthropic.com:443` (nothing is sent). Without one it logs "no internet" and does nothing else: no run, no probe, no keep-warm ping. A run that ends with an error before Claude answered once gets the stop "error: the run never reached Claude", and one whose error is the connection gets "error: the connection to Claude was lost" (`claude_run.net_stop`). Neither counts as a failed try, so a step isn't moved to Opus or stopped after two. The weekly pace line keeps rising meanwhile, so the share is used once the internet is back (until the weekly reset). |
| A limit gets hit anyway | The run ends, the overshoot is logged, and the thresholds get reviewed. |
| The runner itself has a bug | The decision logic is a pure function with unit tests, and every decision is logged with its reasons. |
| A run crashes (Python exception) | The traceback goes to `logs\<date>\`, a failed run record shows in `STATUS.md`, and the crash counts as a failed attempt, so it can't repeat forever. A crash outside any run puts a notice at the top of `STATUS.md`. |
| The heartbeat hook breaks (for example, Python was upgraded) | The session files still show your activity, and `STATUS.md` warns about the hook (4.2). |
| A prompt template and its caller drift apart | A placeholder with no value stops the run with an error instead of reaching Claude as literal `{{name}}`. |
| Logs pile up | `logs\<date>\` folders older than `keep_logs_days` (30) are deleted. |

## 8. Build plan

Everything is built in this folder in Python 3.13 using only the standard library (`tomllib` for
config, `unittest` for tests), so nothing gets installed. Each phase ends with your review.

**Phase 0: check the assumptions.** About one session, run together with you. It costs a little
quota.
1. Does headless stream-json report 5-hour and 7-day usage? Which fields, and on every request or
   only at thresholds?
2. What does one probe cost?
3. Under `--restricted` plus `--settings`: do the allow and deny rules apply, can a PreToolUse
   hook from the settings file deny tool calls, and does the `audit-update` skill load?
4. Does Claude Code's shell sandbox work on Windows in headless runs, with writes confined and the
   network blocked?
5. Does the heartbeat hook fire in VS Code extension sessions?
6. Can Task Scheduler start the runner hidden, without a console window flashing?

Done when `FINDINGS.md` answers each question with evidence. If question 1 fails, section 4.2 gets
redesigned before Phase 1.

**Phase 1: skeleton and proposals.**
- Build `config.toml`, `projects.toml`, the runner with its decision logic and tests, usage
  reading, the lock, logs, `STATUS.md`, and the proposal, revise and learn runs.
- Add the heartbeat hook to your user settings.
- Trigger runs by hand with `python runner\idle_runner.py --once`. Add `--dry-run` to show the
  decision and its reasons without running anything.

Done when the tests pass, a dry run explains its decision, and one manual run turns an inbox idea
into a proposal within the limits.

**Phase 2: execution.** Build the lab setup, repo copies, step runs, patches, alternatives, the
wrap-up hook and the hard stop.

Done when:
- a small test item you approve completes at least two steps, and their patches apply cleanly to a
  fresh copy of the repo
- a forced wrap-up and a forced kill both leave a `PROGRESS.md` that the next run can continue from

**Phase 3: audits.** Add the staleness checks, refresh runs for Building_Acc, and setup proposals
for `council` and `order66`.

Done when an idle run refreshes a stale Building_Acc audit and `git status` shows that only
`.claude_audits\` changed.

**Phase 4: scheduling and calibration.** Set up the Task Scheduler entry and calibrate the cost
estimates from the logs.

Done when the v1 definition of done below is met.

**After v1: build steps with commands** (2026-12-09 to 12-10). The plan was approved on
2026-12-09 and built in seven parts, each checked before the next one started:
1. **Ubuntu tools:** pip, venv, Node and the C/C++ tools. Phase 0 test 8, variant `tools`, made a
   venv, an npm package and a C program inside the sandbox.
2. **Runs in Ubuntu:** `runner\wsl.py`. Phase 0 test 10 passed with real Haiku runs: shared starts,
   protected files, wrap-up and stop.
3. **Rules per idea:** `runner\rules.py` and the Rules tab.
4. **Commands for build steps:** `prompts\commands.md`, and reports that list what ran. It was tried
   on Piano Practice step 01 (FINDINGS section 11), then `[ubuntu] build_steps` was turned on.
5. **Rule changes from the conversation:** the card with Apply and No.
6. **The copy check** for strict projects. MATLAB was tried and not kept (FINDINGS section 9).
7. This spec and `checks\FINDINGS.md` brought up to date.

The plan itself, `SANDBOX-PLAN.md`, was deleted once all of it was here. It's in git history.

**The map** (agreed 2026-12-11, design in 5.8, `PRODUCT.md` section 10). Built in seven parts, in
this order, each tested before the next:
1. **Audits during builds** (built 2026-12-11, `test_build_audits.py`):
   - units by rule in the lab, kept by every step and re-pinned by the runner
   - briefs and shared starts that read audits first
   - the second check before the hand-over, with `last_verified_commit` in `~\.audit` and the skill
   - the new queue order
   - the "Codebase audits" note for council and order66, and in every handoff `CLAUDE.md`

   Not yet tried on a real build: that needs your go while idle runs are paused.
2. **The map, to look at** (built 2026-12-11, `test_maps.py`, `test_map_runs.py` and the map tests in
   `test_webui.py`):
   - `MAP.md` and its parser
   - the plan and outline runs draw it and tag the steps
   - the map run for registered projects, and for items planned before maps
   - the Map tab with travel inside parts and progress per part, and a map page per project

   Not yet tried on a real run: that needs your go while idle runs are paused.
3. **Changing the map** (built 2026-12-11, the change-run and map tests in `test_lab.py`,
   `test_map_runs.py`, `test_maps.py`, and `test_webui.py`):
   - editing on the Map tab (parts, connections, the map as text) into a draft, Save and Discard
   - the free comparison, and the change run, which replaced guide_review and guide_apply
   - `PRODUCT.md` part 3: the message box with wishes, options as buttons, Drop, Undo
   - What changed, and each part's last change
   - brief runs adding `code:` lines

   Not yet tried on a real run: your choice is to try all parts once all seven are built.
4. **The guide book and the proposal around the map** (built 2026-12-11, `GuideAroundTheMapTests`
   and the guide and map-run tests in `test_lab.py`, `test_maps.py`, and the guide and proposal
   tests in `test_webui.py`):
   - the guide book with "Before you approve", the general page and a section per part, written
     around the map; each part's section in its panel; approving it approves the map
   - the map run arranging a guide from before maps, and the change run keeping the sections
   - proposals with a rough map and "Before you decide"; the proposal's page opening on them, and
     the rough map on the Map tab until the plan

   Not yet tried on a real run: your choice is to try all parts once all seven are built.
5. **Every project** (built 2026-12-11, `test_projectwork.py`, `test_branches.py`, and the project
   page tests in `test_webui.py`):
   - the project's page with its tabs, the message box and its change run: small requests, bigger
     ones offered as proposals (Approve, Not now), unclear ones as questions
   - the request run in a fresh copy, and its branch in your project, made without touching your
     working files; merges and deletions seen for free; Discard and Try again
   - ideas about a project coming back as a branch, their maps merged into the project's
   - the audits a branch updated coming back when you merge it; growing folders
   - Register

   Not yet tried on a real run: your choice is to try all parts once all seven are built.
6. **"Calls I made" and `INVESTIGATE.md`** (built 2026-12-11, `test_calls.py` and the call and
   investigate tests in `test_webui.py`):
   - `## Calls I made` in step and request reports, read for free; shown in the conversation and on
     each part's panel, with "Reverse this", which sends a wish to the change run
   - `INVESTIGATE.md` written by the runner when a run leaves an item blocked (and caught up each
     pass), the "Investigate this with Claude" card, and the chat's `INVESTIGATE-ANSWER.md` offered
     as your answer

   Not yet tried on a real run: your choice is to try all parts once all seven are built.
   *Its branches were replaced the same day by the app's own copy (5.9), built and tested as below.*
7. **The look of the map:** three looks, a pick, then the design.

**The app's own copy** (5.9, decided after the first real runs and built 2026-12-11, before part 7;
`test_copies.py`, `test_projectwork.py`, `test_branches.py`, `test_build_audits.py` and the project
tests in `test_webui.py`):
- the copy made, refreshed by fast-forward or next to waiting work, and a conflict reported; a
  strict project's data files left out; your folder's deny rules holding for the copy
- an audit setup writing on the copy only: no audit folder, hooks or note in your folder
- a request and an idea going into the copy as one commit, your folder untouched; delivered once
  your folder has it; Leave it out
- Put it in a new folder (refused for your folder and for a relative path), then Update my folder
  (refused with uncommitted changes, and when nothing waits)
- one page: an idea built on a project is the project's page, with its tabs; finished, the
  project's page again, with how it was built
- what the app wrote in your folders, listed and removed; a lab copy made before its project had
  audits taking them after all

First real test: piano-practice. It gets its audits and its map. Then the "Improve my piano
practice" work (1 of 19 steps built) goes onto that map: its steps reshape the parts they change, and
new parts appear only for what it adds. Then Watch Companion's map. Each test run needs your go while
idle runs are paused.

## 9. Definition of done for v1

Checked on 2026-12-10 from `logs\*\decisions.log` and `state\runs.json`, covering 12-02 to 12-10:
449 checks, 79 runs the scheduler started, and 90 runs in all.

- [x] It ran unattended for 3 days of normal use: every day from 12-02 to 12-10, until you paused it.
- [x] The logs show all of the following:
  - no 5-hour window above 90%: the highest reading after a run was 83%
  - no idle run while you were active, apart from the agreed exceptions: whole-project builds (your
    choice of 2026-12-03, 26 runs) and runs started by hand ("Do it now" and test runs, 23)
  - no idle run across a reset: no run's 5-hour reading went down between its start and its end
  - no idle run started above the weekly pace line: the 2 that did were test runs started by hand
    on 12-09
- [x] At least one inbox idea became a proposal you approved, and its steps produced a report and
      a result you could take: Watch Companion, 34 of 34 steps, done on 12-07.
- [ ] At least one stale audit was refreshed unattended. **Not yet.** Audits came fifth in the task
      order, and approved work always had a task first. The only audit runs so far were the test
      ones on 12-02. Since 2026-12-11 they come before builds (5.1), so this should happen once
      idle runs resume.
- [x] `STATUS.md` shows usage, recent runs and everything that needs you.
- [x] The runner's tests pass headless.

What the logs also show:
- **Every run so far skipped a gate by your choice.** 56 were whole-project builds and 23 were
  started by hand. In the last hour of a window, plain idle runs always found a reason to wait:
  you were active (20 times), the weekly pace line (12), or no window was open (27).
- **Offline handling has worked.** 15 checks waited because there was no internet (from 12-07).

## 10. Not in v1

- spending Gemini's own quota on idle work (dropped on 2026-12-01). Gemini only reviews plans, when
  you turn that on for an item (5.3).
- notifications beyond `STATUS.md` and the page. Windows notifications are agreed for part 4 of
  the redesign (`PRODUCT.md`), not built yet.
- web research during idle runs
- installs by idle runs, except the packages a build step in Ubuntu installs into its own project
  (section 6)
- more than one active item at a time
- running while the PC sleeps
- starting new 5-hour windows, except whole-project builds when your switch allows it (D2, revised
  2026-12-03)

## 11. Decisions

D1 and D2 were made on 2026-12-01, and D3 on 2026-12-11. D1 and D3 were replaced on 2026-12-11 by
your decision that the app never writes in your folders (5.9, `PRODUCT.md` section 11).

- **D1: may audit runs write to `<repo>\.claude_audits\`? Yes,** to that folder only (see 5.4).
  Without it, audits couldn't be refreshed unattended. *Replaced by 5.9: audit runs write in the
  app's copy of the project, and nothing is written in your folder.*
- **D2: may idle runs start a 5-hour window themselves? No, not in v1.** One example would be
  overnight, when the week is under pace. That would use weekly quota you'd otherwise lose, but if
  you sat down during that window you'd find most of it already used. Decide again after the first
  week of logs.
  **Revised on 2026-12-03 by you:** whole-project builds may start a window when your UI switch is on,
  and use at most 30% of it, which leaves most of it for you (section 5.3). Everything else still
  never starts one. A bug found at the same time is fixed: activity after the last known reset but
  more than 5 hours old no longer leads to a probe, which would have started a window.
- **D3: may the runner write into your projects beyond `.claude_audits\`? Yes, two things only**
  (your decisions of 2026-12-11, `PRODUCT.md` 10.10, decisions 8 and 10):
  - `thinkerer/*` branches. The runner makes them through git's plumbing on a temporary index, and
    deletes them when you discard the work. Your working files, index and current branch are never
    touched.
  - The "Codebase audits" note in `CLAUDE.md` once a project's audits are set up. Where there is no
    `CLAUDE.md`, it writes a new one holding only the note.

  Claude runs still write only `.claude_audits\` there (D1). The note and the branches (part 5,
  5.8) were built on 2026-12-11.

  *Replaced the same day by 5.9:* the runner writes nothing in your folders. Finished work waits in
  the app's copy until you press Put it in a new folder or Update my folder, and only folders the
  app hands over get the note.

- **D4: is the banana radioactive? No** (proposed 2026-12-14, issue #2; awaiting the Owner's
  signature). A real banana's potassium-40 does about 15 decays a second, about 0.1 µSv per banana
  eaten. The app's banana is one emoji in the page's markup and holds no potassium, so the
  radiation poisoning raised in issue #2 can't happen, and no foil (tin, or the aluminium sold as
  tin) is needed around the PC. The rest is in 5.12.

## Appendix A: `config.toml` defaults

```toml
[quota]
spend_zone_minutes = 60            # runs start only this close to the 5-hour reset
min_minutes_left = 12              # no new run with less time than this before the reset
wrap_up_minutes_before_reset = 10
kill_minutes_before_reset = 3
wrap_up_at = 85                    # 5-hour used %
hard_stop_at = 88                  # 5-hour used %; the ceiling is 90
weekly_ceiling = 98                # the weekly pace line rises evenly to this, reached at the reset, or
                                   # as the night begins if the reset falls in your night hours (the
                                   # "This week" card in Settings can switch it to 90)
user_idle_minutes = 20
probe_max_age_minutes = 15
chat_probe_minutes = 30            # while you use Claude Code, read usage this often, also when
                                   # paused (0 = off)

[runs]
max_run_minutes = 45
wrap_up_grace_minutes = 5
max_active_items = 1
max_open_proposals = 5
claude_suggestions_per_week = 1
max_alternatives_per_step = 2
run_on_battery = true              # false: the scheduled task only starts on AC power
apps_home = 'C:\Projects'          # finished new apps are copied here, with a CLAUDE.md (5.3)

[models]
proposal = "opus"
execute = "opus"
audit = "sonnet"
probe = "haiku"

[ubuntu]                           # build steps inside Ubuntu's sandbox, with commands (section 6)
distro = "Ubuntu-24.04"
build_steps = true                 # the code's default is false; on since 2026-12-10

[audits]                           # 5.8, part 1
verify_days = 30                   # a changed unit's second check is due once the last is this old
verify_units_per_run = 4           # units per catch-up or second-check run in a build

[requests]                         # 5.8, part 5: what you ask for on a project's page
small_up_to = 6                    # up to this size (% of a 5-hour window) a request is done by itself
per_run = 4                        # one request run takes at most this many requests on a project,
max_cost = 12                      # ...and at most this much work in all (at least one request)
```
