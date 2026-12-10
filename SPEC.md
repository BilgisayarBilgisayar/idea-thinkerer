# Idle-quota scheduler: spec

Status: **APPROVED on 2026-12-01.** Decisions D1 and D2 are in section 11.
- **Phase 0, done 2026-12-01:** see `phase0\FINDINGS.md`. Its changes are folded into sections
  4.1, 4.2, 5.4 and 6.
- **Phase 1, done 2026-12-02:**
  - The runner is in `runner\`, with 36 unit tests.
  - The heartbeat hook is installed.
  - A forced manual run wrote `ideas\proposals\fea-teaching-sandbox.md` and used 1% of the
    5-hour window.
  - The scheduled task isn't installed yet (Phase 4), so nothing runs unattended.
- **Phase 2, done 2026-12-02:** see `phase2\RESULTS.md`. A throwaway item went from plan through 3
  steps and a report. Its patches applied cleanly, including to a CRLF working tree, and both forced
  interruptions resumed. Two bugs were found and fixed. Throwaway items are marked `Origin: test`
  and are never recorded as your decisions.
- **Phase 3, done 2026-12-02:** see `phase3\RESULTS.md`. Proposing, setting up and refreshing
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
  - The go-live work is in commit `a39ea10`. This project's audits were refreshed and it's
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
| Take a finished result | On the item's page (In development), "Take the result": a new app has already been copied to `C:\Projects\<name>` with a `CLAUDE.md`. Open it in VS Code with the button and paste the line shown into a new chat. For an existing project, the line has the chat apply `patches\all.patch` on a branch (5.3). |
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
evidence is in `phase0\FINDINGS.md`.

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
  in Settings can switch back to 90% (`state\settings.json` `weekly_ceiling`: 90 or 98).
- **Example:** on day 2 of 7 (`f` ≈ 0.29), idle runs start only while weekly usage is under 28%.
- **What you keep:** at least 2% of the week, plus a proportional share of whatever time is left
  in it. Idle work never gets ahead of the calendar.
- **Heavy weeks:** if your own usage is above the line, idle runs pause. That's correct, because
  then the weekly limit is the tighter one, and an unused 5-hour window costs you nothing.
- **Every mode keeps it,** turbo and max included, except "Max + the whole week" (5.3), which you
  turn on for the last days before the weekly reset. Until that reset it lifts the pace line and
  keeps the ceiling at 98% (also if you chose 90%).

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
2. **Developing your next inbox idea into a proposal** (the "Your ideas" section, top to bottom).
3. **The next step of the active approved item.** Only one approved item is active at a time
   (`max_active_items = 1`), so items get finished rather than just started. This answers the
   "half-polished utilities" point in your profile. When the active item is done, the next
   `APPROVED` one becomes active, ordered by `Priority:` and then by approval date.
4. **Developing the next of Gemini's suggestions into a proposal**, once your ideas all have one.
   Proposals of either kind pause while 5 are waiting for your review (`max_open_proposals = 5`),
   so you don't get flooded.
5. **Refreshing a stale audit.**
6. **One of Claude's own suggestions,** only when every inbox idea already has a proposal. At
   most one per week, under the same 5-proposal limit.

After a run the runner checks the gates again and can start another task in the same spend zone.

### 5.2 Proposals
Each proposal is `ideas\proposals\<slug>.md`, from this template:

```markdown
# <Title>
Status: PROPOSED
Origin: your idea | Gemini's suggestion | Claude's suggestion
Inbox line: "<the line as you wrote it>"
Priority:
Cost estimate: about 1.5 windows over 6 steps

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
   a step never follows it.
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
your side: what you'll have and where it runs (whether there is a phone app, and if not how the
phone is used), setting it up, everyday use as walkthroughs, every feature with its step numbers,
what it won't do, your data, what to do when something goes wrong, and the open questions the plan
leaves. It is the agreement between you and the build (`lab.guide_state`):
1. **Written** after the plan (and the Gemini review, if any) by a "guide" run (`[models]/[effort]
   guide`: Opus, high, `[costs] guide`), which reads the proposal, the plan, and the reports of
   steps already built, and may write only `GUIDE.md`. A guide cut short becomes
   `.guide\draft.md`, which the next guide run finishes; it is never offered for approval.
2. **Approved** by you on the item's page. Nothing more is built until then ("Wait for my OK", your
   choice). An item with every step done gets no guide.
3. **Edited** by you at any time, on the page's editor. An edit (spacing doesn't count) pauses
   building. A "guide_review" run (Opus, high) gets the diff against the agreed version, checks
   each change against the finished steps (their reports, and the code where needed) and the rest
   of the plan, and argues for a better way if it sees one (your choice: "argue before you accept
   it"). It writes only `GUIDE-CHANGE.md`: what you changed, what's already built and what
   reworking it takes, how it would do it with rough costs, concerns, and questions.
4. **Discussed** on the item's page: reply (the next review run answers it as round N+1), agree, or
   undo your edit. Editing the guide again while an answer waits counts as a reply.
5. **Applied** after you agree, by a "guide_apply" run (Opus, high), which updates `PLAN.md`, the
   unfinished steps in `PROGRESS.md` and `GUIDE.md`. It may add steps that rework finished parts,
   but never untick, drop or reword a finished step: if it does, the runner restores the three files
   and the try counts as failed. Briefs whose steps changed move to `.guide\old-briefs\`, so new
   ones are written. A guide you had approved stays approved; a first guide you edited before
   approving waits for your OK again, since the run rewords it.

`.guide\` holds `state.json` (the agreed version's hash, approved, the discussion's state and
round), `agreed.md` and past discussions (`change-<time>.md`). No run may write the guide files
except the one guide run that owns each, and no run may write `.guide\`.

**The look (your requests of 2026-12-07: apps looked plain, no step ever looked at them; one look
doesn't suit every app; and of 2026-12-09: the look comes last, once the app is built, so working
out each function never has a design in mind).** The plan builds every function first with plain,
tidy screens (one shared stylesheet, markup named by role, every state usable; pictures such as
posters are functions and are built then too), and ends with **Look steps** (text starting with
`Look:`, `tasks.is_look_step`): the shared styles first, then one per group of screens, then a
polish pass. They change only how things look. A brief never covers both kinds. A copy of a
project keeps its look and gets no Look steps unless the proposal or you ask for a new one. Asking
for a new look in the conversation or the guide book always means this stage: the answering run
designs nothing and says so, and the run applying what you agreed adds the Look steps
(`prompts\execute_guide_review.md`, `execute_guide_apply.md`). Its answer ends with the line
`New look: yes` (only for a new look, not a change to the current one). Once the change you agreed
to is applied, the runner sees that line in the last answer (`lab.asks_new_look`) and, if a look was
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
2. **pick** (you): on the Guide book tab, pick a look, with a note if you like ("look 2 with look
   3's colours").
3. **design** (an Opus run, `prompts\execute_design.md`): `DESIGN.md` (colour, type, space,
   pictures, parts, motion, the screens, rules for the coder) and `design\mock.html` (the main
   screen as the finished app will look, self-contained, no scripts), from the pick and your note.
4. **unapproved** (you): approve the design, ask for changes (the design run goes again with them),
   or pick another look. Then the Look steps are built, and you test the app once more.

A look run cut short never counts: a half-written `DESIGN.md` moves to `.guide\draft-design.md`.
Only the looks and design runs, and the guide_apply run when an agreed change touches the look,
may write the design; the looks run alone writes the looks.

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
- **Max + the whole week (your request of 2026-12-05),** for the days before the weekly reset: max,
  and also no weekly pace line, with a weekly ceiling of 98%. It's stored as
  `whole_week_until`, the 7-day reset time when you turned it on, so it switches itself off at that
  reset and the cap goes back to your earlier choice. Picking 30, 80 or 100 turns it off sooner. It
  can't be turned on before a weekly reading exists.
- **By day and at night (your request of 2026-12-05):** the four choices exist twice, for the day
  (`own_window_cap`, `whole_week_until`) and for the night (`night_own_window_cap`,
  `night_whole_week_until`), for example 30 or 80% by day and max at night. The night is 23:00 to
  08:00 unless you set other hours in the UI (`night_start`, `night_end`). The choice for the time a
  pass decides applies (`config.apply_settings`, `quota.period`), so a window running from the night
  into the day gets the day's choice from then on. "Max + the whole week" at night lifts the pace
  line only at night. Until you pick a night choice, the night follows the day. A change that raises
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
  GUIDE-CHANGE.md    the discussion of your edit of the guide, while there is one
  DESIGN.md          the look, for products with screens
  design\            looks.md and look-1..3.html (the looks run), mock.html (the design run), and the
                     runner's pictures of each, <page>-desktop.png and <page>-phone.png
  .guide\            the runner's records of the guide (agreed version, state, past discussions) and
                     of the look (design.json)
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
   - that nothing has ever been run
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
   `apps_home = ""` to leave new apps in `lab\`.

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
- **Finding stale audits.** The runner runs `audit_status.py status` in every registered git
  project. This is free: no Claude calls.
- **Refreshing them.** Refresh runs use the `audit-update` skill. `--restricted` doesn't load your
  own skills, so before each run the runner copies the current `SKILL.md` into a per-run plugin
  folder and passes it with `--plugin-dir`. The skill then appears as `idle:audit-update`.
- **Current state of the projects.**
  - Building_Acc already has audits.
  - `council` and `order66` aren't git repos, and the audit tools need git. `STATUS.md` lists
    them under "Projects and audits". Once a project is a git repo with a first commit, it gets a
    setup proposal like any other.
- **Setting up a project.** Each registered git project without audits gets an audit-setup
  proposal (`Kind: audit setup`), with audit units chosen from `audit_status.py layout`, which
  reports counts and sizes and never file contents, plus the project's `CLAUDE.md` and README.
  Approving it doesn't count as an idea decision in `learned.md`. After you approve it:
  1. The runner runs `init`.
  2. A setup run writes the approved config and the first audits.
  3. The runner installs the staleness hooks with `audit_status.py install-hooks`.
- **Safety checks.** Staleness is checked read-only (`git diff --quiet`, as the script does it).
  After every audit run, the runner compares `git status` with its state before the run, and any
  change outside `.claude_audits\` raises an alert in `STATUS.md`.
- **Writing audits (D1, decided 2026-12-01: yes).** `.claude_audits\` is git-ignored by design
  (its `.gitignore` is `*`), so audits can't be delivered in a patch. Audit runs therefore write
  directly to `<repo>\.claude_audits\` in your real projects, and to nothing else in the repo.
  They also get read-only git commands and the project's own deny rules.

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
- **Adding files to work that is already planned** goes the way a guide-book edit does (5.3):
  1. The files wait as part of a change (`.guide\state.json` `attached`), and building pauses.
  2. The next run checks how they fit what's built and the plan, and answers you in
     `GUIDE-CHANGE.md`. Attaching while its answer waits for you counts as your reply.
  3. Once you agree, the plan-change run names them in the step outlines, and they become part of
     the agreed plan. From then on they can't be changed or removed.
  4. "Undo my edit" removes the files attached for that change.

  Nothing can change on finished work, and nothing can be added while the plan-change run is
  working.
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
per stage and one page per idea) are done:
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
- **In development:** each approved idea with where it is and its steps as dots. **Projects:** what
  was finished here, and your registered code, each with "Open in VS Code".
- **One page per idea,** `/idea/<slug>` (the proposal's file name, or the idea's key before it is
  written), from the idea to the finished app: a cover, its five stages as moon phases with their
  dates, and tabs: Conversation (the idea, the proposal, your notes, the guide book, each day's
  built steps, questions and answers, put together from the files by `runner\conversation.py`,
  with the form for whatever waits for you), Proposal, Guide book, Progress, Files. Beside it: what
  you can do now, Build and Gemini review controls, the cost so far, and the steps by the day they
  were built. The old addresses (`/proposals/<name>.md`, `/work/<slug>`) redirect here; the forms
  still post to them.
- **It updates itself** every 10 seconds through `/static/live.js`, the app's only script. The
  script fetches `/live/<part>` (side, home, activity, work) and replaces that part of the page. It
  skips a part while you type in it, and stops while the tab is hidden. The Content-Security-Policy
  allows scripts and fetches from this app only. There is no whole-page refresh on these pages.
- **Home:** how many things need you and the next chance for idle runs, Needs you, Next up (the
  scheduler's queue in its own order, with "Do it now" on the first task), Recently, and the box for
  a new idea.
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
- **Writing to Claude about a project** (the user's request of 2026-12-09): at the end of an approved
  item's Conversation tab, once its guide book is written, a box for a message and files
  (`/work/<slug>/chat`). It joins the same discussion as an edit of the guide book
  (`lab.discuss`, `GUIDE-CHANGE.md`): building pauses, the next guide_review run answers in the
  conversation (a question gets an answer and "nothing needs to change"), and the box then offers
  Send (discuss more), Agree (the plan changes, as for a guide edit) and Close (or Undo my change,
  when the guide was edited or files came with it, which removes them). The files are attachments
  with the message as their comment. Not for a finished project: it lives in its own folder, and a
  chat there changes it. Not while a question waits: its answer form is shown instead.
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
| Refresh an audit | the real repo | `.claude_audits\` only (D1) | the same, plus Skill and the skill's fixed commands, each checked by a validator (below) |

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

**What Ubuntu provides.** `phase0\ubuntu_tools.sh` installs it once, as root and outside any run
(safe to run again):
- Python's pip and venv
- the C/C++ build tools, unzip and xz
- Node.js LTS from nodejs.org, checked against its checksum (26.14 on 2026-12-09)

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
- The guide-review run that answers you is told the idea's rules now (`prompts\rule_change.md`).
  If you asked for something they don't allow, or your change needs it, its answer ends with:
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
- Your answer is kept in `.guide\state.json` ("rule_change") and added to `GUIDE-CHANGE.md` as
  "Your answer to the rule change", so the next round of the discussion knows it. The discussion
  stays open. The run that changes the plan is told the section isn't its to apply.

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
7. This spec and `phase0\FINDINGS.md` brought up to date.

The plan itself, `SANDBOX-PLAN.md`, was deleted once all of it was here. It's in git history.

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
- [ ] At least one stale audit was refreshed unattended. **Not yet.** Audits come fifth in the task
      order, and approved work always had a task first. The only audit runs so far were the test
      ones on 12-02.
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

Both were made on 2026-12-01.

- **D1: may audit runs write to `<repo>\.claude_audits\`? Yes,** to that folder only (see 5.4).
  Without it, audits couldn't be refreshed unattended.
- **D2: may idle runs start a 5-hour window themselves? No, not in v1.** One example would be
  overnight, when the week is under pace. That would use weekly quota you'd otherwise lose, but if
  you sat down during that window you'd find most of it already used. Decide again after the first
  week of logs.
  **Revised on 2026-12-03 by you:** whole-project builds may start a window when your UI switch is on,
  and use at most 30% of it, which leaves most of it for you (section 5.3). Everything else still
  never starts one. A bug found at the same time is fixed: activity after the last known reset but
  more than 5 hours old no longer leads to a probe, which would have started a window.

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
```
