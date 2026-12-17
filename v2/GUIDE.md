# Idea thinkerer v2: your guide

This is what changes for you, what stays the same, and the decisions that are yours. The pictures are
mock-ups with made-up content, in the look you picked for the app (look 4, night). v2's pages get
three looks of their own to pick from at the end, as every app does.

Gemini checks this guide, `FEATURES.md`, `SPEC.md` and `PLAN.md` first. Then you approve, or change
what you want. No v2 code is written before that.

## What changes for you

### Every app has one page

<img src="guide/pictures/apps.png" width="900">

- The menu is **Home, Ideas, Apps, Settings**. "In development" and "Projects" become one **Apps** page.
- **An app has one page.** Today Watch Companion has three: the idea it came from, its project page,
  and "A new look for Watch Companion". In v2 they are one page. The new look is the work being done
  on that page, and the first build is its earlier work.
- **One app's files sit in one folder** (`projects\watch-companion\`): its proposals, its work, its
  looks, its map and its conversation. `ideas\` keeps what is about you: the inbox, about-me, the
  app principles, what it learned and your taste.

<img src="guide/pictures/app-conversation.png" width="900">

At the top of an app's page you see **Right now** (what runs on this app) and **Last done** (what ran
last, and what came of it). The tabs are **Conversation**, **Map**, **Work: <what is being
done>** and **About** (audits, rules, files, manual, cost, activity).

<img src="guide/pictures/app-work.png" width="900">

The Work tab follows the work from proposal to your folder:
- a track of moons along the top, and the steps underneath.
- the guide book, the design you approved, and the look picker when it's time to pick.
- the button that puts the result in your folder.

Earlier work stays at the bottom.

### An idea is an idea until you approve it

<img src="guide/pictures/idea.png" width="900">

A new idea has its own page while it is a proposal: the rough map, "Before you decide", and your
decision. **Approving makes it an app**: it gets its page under Apps, and planning starts. Nothing is
built before you approve its guide book, as now.

### Your messages are answered right away

In the conversation picture above, the last answer came a minute after the message. When you write
on an idea's or an app's page, Claude answers at once, but only to **confirm** or to **ask**:
- **What I understood.**
- **What will happen.**
- **When:** for example "in the next idle session, between 22:41 and 23:29".

Nothing is changed by that answer. The work itself waits for the idle session, as agreed. **Unless
you say you want it now** ("do it now", "don't wait"), or you press **Do it now instead** under the
answer. Then it runs at once, still within your limits.

If an answer itself has to wait (paused, the week's pace line, no window running, Gemini's limits),
the page says why and until when. Answers are short: about 2% of a window each, at most 10 in one
window.

### Looks, one at a time

<img src="guide/pictures/picker.png" width="900">

The picker shows one look at a time, large but not full screen:
- ‹ › and the arrow keys step through the looks; ↑ ↓ step through a look's screens.
- Each look keeps its box for what you like or don't.
- Tick several looks to combine them, and say how.

A note that asks for a function ("real posters, please") adds a function step before the look is
built. v1 has a fix for this; v2 can't get it wrong.

### Home, and one "Needs you" that misses nothing

<img src="guide/pictures/home.png" width="900">

Everything waiting for you, from every idea and every app, is in one list, **most urgent first**:
1. a stuck step's question
2. a change Claude asks about
3. a guide book to approve
4. a look to pick
5. a proposal to decide
6. finished work for your folder
7. a folder that has grown

Each entry opens the exact place to answer it. On 2026-12-17, v1's list missed a question on Watch
Companion's request and a folder for gramirli's audits. In v2 every part of the app reports to one
list, and a test fails if any waiting state is left out. A finished app leaves the list once it's in
your folder. A grown folder can be left.

### Resume asks how

<img src="guide/pictures/resume.png" width="420">

**Run now** starts the queue at once and keeps going until this window resets, inside your limits.
**Wait for the usual time** says when that is.

### Settings, shorter

<img src="guide/pictures/settings.png" width="900">

Every choice you have today stays. The read-only text ("Models and folders", "How idle runs
decide") moves to the app's manual. Settings also shows the **work held back on purpose** and why
(today: new proposals, suggestions, the piano build and the audits' second checks), so it's clear why they
don't run.

### The phone block, for the apps it builds

<img src="guide/pictures/phone.png" width="900">

Any app's plan can use it. Watch Companion is the first to need it: after v2 runs, you ask for its
phone side on its page.

### What stays the same

- **Quota:** runs in the last hour of a window, wrap-up, the week's pace line, waiting while you
  use Claude, night hours, Do it now, Build the whole project, the dial and the week column.
- **Players:** Claude or Gemini per job, privacy first, the other side checks.
- **The path of an idea:**
  - inbox → proposal → your decision → plan → plan check → guide book (nothing is built before you
    approve it) → briefs and their checks → steps in Ubuntu's sandbox
  - then "try the app" → three looks → your pick → the design → Look steps
  - then the final check by the other side → the report → your folder
- **Your projects:** the app works on its own copy and never writes in your folder until you press
  "Update my folder". Audits keep up, every app has a map, and you can make small requests and
  bigger changes.
- **Learning about you,** attachments, the manual, costs, day and night, the safety rules, Order 66,
  and recovery after a crash.
- **Everything you have made.** Every idea, proposal, plan, conversation, map and look moves to v2.
  A test checks that the facts are the same before and after the move, and after moving back.

## How it gets built

1. **v1 keeps running** the whole time. v2 is built beside it (a separate folder, branch `v2`), on a
   copy of your data, and never writes in v1's folder.
2. **95 steps in 14 groups** (PLAN.md). Each step is at most about 10% of a window, with its tests.
   Together they come to **about 7 full 5-hour windows** of Claude's quota. Gemini's checks of each
   group's brief use Gemini's quota.
3. **You try v2** on the copy, then **pick its look** from three.
4. **Side by side:** for at least a day, v2 makes its decisions on your real data next to v1 without
   running anything, and they are compared. Every difference must be one this guide explains.
5. **The switch is yours.** Your data moves once to v2's own folder (`C:\Projects\thinkerer-data\`).
   v1's folder stays exactly as it was for a week, so going back is one step.

## Before you approve

Each item has a recommendation. **To answer, list only what you want different**, for example "all as
recommended, except D4: keep both looks, and F1 yes". Everything you don't mention goes as
recommended.

### 1. Open decisions

**O1. The map's look.** Four are on trial in v1, and you use Board (below). You have your own ideas
for it (PRODUCT.md 10.9, part 7).

<img src="guide/pictures/map-board-v1.png" width="700">

*Recommended:* v2 keeps Board while it is being built. When v2's pages get their three looks (step
84 onward), the map is drawn in each of them, and your ideas go into the box of each look. You then
pick the map's look with everything else. *Cost:* nothing extra. The other three map looks are not
carried over, which saves about 8% of a window.

**O2. The idea thinkerer as a project of its own** (NEXT-PLAN 7). v1 has it built but dormant: its
own copy, "Update my folder (and restart)" and "Return to previous version". It has a known gap: the
new page can fail to start while the old one still holds the port.

*Recommended:* in v2 the idea thinkerer is an app on the Apps page like the others, with its map,
audits and conversation, but changes to it are made in Claude Code sessions, as now. That means no
copy and no self-update yet. Updating itself while it runs is risky, and v2 is the big change to the
app right now. Self-update can come as a request later. *Cost:* about 2% of a window in v2, against
about 25% for the full self-update.

**O3. A local model as a third player** (NEXT-PLAN 6.11).

*Recommended:* later, not in v2's first version. It needs a model runtime installed in Ubuntu
(today's rule: no packages), and v2 first has to match v1. v2's players are built so that a third
one is one module added later. *Cost now:* about 6 steps (35%) plus the setup.

### 2. Languages

**L1. The pages.** *Recommended: A.*
- **A: TypeScript in the browser.** The engine stays Python and sends each page's data. This is
  where the map and Home's looks already are. Pages become readable and testable, and v1's pages are
  its largest file (7,000 lines of HTML inside Python). *Cost:* a build step and a second set of
  tests, both in Ubuntu, which already has Node. About 52% of a window for the pages.
- **B: Python, as now,** split into one small module per page. One language, no build step, but
  pages stay HTML written as text. *Cost:* about 45%.

Everything else stays Python: the engine, the flows, storage, the migration.

### 3. What to drop, merge or hide

Your survey of 12-14 kept all 59 features, one by one. These judge the whole. The evidence is what the
app recorded from 12-02 to 12-17: 115 runs, 4 approvals, 1 "ask for changes", no rejects.
"Lines" counts the behaviours in FEATURES.md each one removes or changes.

| | Proposal | Evidence | What you'd lose | Recommended |
|---|---|---|---|---|
| D1 | **Drop the old optional "Gemini review" card** (v1's "council"). You switch it on per idea, it sends the plan through the council script, and a run then revises the plan from Gemini's answer. **This is not the checking you set up on 12-16:** Gemini checking Claude's plans and briefs, and Claude checking Gemini's, stays, and v2 makes it stricter (never the writer's own model) | Never switched on (`council.json` is empty) | An optional extra review on top of the check every plan already gets | Drop (14 lines) |
| D2 | **Ideas from Claude and Gemini go on a shelf** with "Propose this" and a "Give me ideas" button, instead of a weekly automatic suggestion. Agreed with you on 12-07, never built | Suggestions have never run | Nothing; it was agreed | Yes (3 lines) |
| D3 | **Projects page: covers only** (no Rows or Tiles) | You use covers | Two views | Drop (1) |
| D4 | **One Home look** instead of two | You use Tonight | The Loop | **Your choice:** recommended keep Tonight only (6) |
| D5 | **Drop patches** (`NN.patch` files): the one commit in the app's copy replaced them | Unused since 12-11 | Nothing | Drop (2) |
| D6 | **Drop code kept for work started before 12-11 … 12-16.** The move converts that data once instead | Every current item already has the new shapes | Nothing | Drop (7) |
| D7 | **"Reverse this"** on a call fills your message box with a sentence instead of being a separate action | Never used | A dedicated button's record | Yes (3) |
| D8 | **Attachments: the 📎 in the message box,** with files listed under About. The attachments page, Files tab and side card go | Nothing attached so far | Two places that show the same files | Yes (2) |
| D9 | **Rules move under About.** The rule-change card in the conversation stays | Rules never changed | A tab | Yes (7) |
| D10 | **Settings' read-only text moves to the manual** | Read-only | Nothing | Yes |
| D11 | **"Plan only" and the approval's "wait / plan now / build all" go.** Approving starts the plan, and "build it all" is chosen when you approve the guide book, when the plan is known | The same choice is offered twice | One choice before the plan exists | Yes (2) |
| D12 | **Priority numbers become ↑ ↓ arrows** under More | One more number to judge on each proposal | Typing a number | Yes (3) |
| D13 | **Drop the general file viewer.** Each file opens where it belongs | Linked from three footnotes | Browsing `ideas\` and `lab\` in the app | Yes (1) |
| D14 | **"In development" and "Projects" become Apps** | Follows from one page per app | A page | Yes (1) |
| D15 | **Activity leaves the menu** and opens from "Now" in the side panel | | A menu entry | Yes |
| D16 | **"Register" and "Take in" become "Add a folder".** An app built here is registered by itself when you put it in a new folder | Register used once | A separate step after Take it home | Yes (7) |
| D17 | **Hide "Claude in Antigravity"** as a player choice (kept in the config for later) | One trial, 12-16 | Two choices in "Who does each job" | Yes |
| D18 | **"Do it now" in one place:** on the page of the thing it works on. Home shows the queue without buttons | Five places for the same task today | The button on Home | Yes |

### 4. Further ideas, if you want them

None of these is in the plan. Say which you want, and each becomes steps in the group it belongs to.

| | Idea | Cost | Recommended |
|---|---|---|---|
| F1 | **A Windows notification** when something new needs you (a stuck step, a look to pick) | 1 step, about 5% | Yes: you'd stop checking the page to see if anything is waiting |
| F2 | **Answer from your phone:** approve, answer a question, pick a look, through the phone block | about 6 steps (35%), plus an Android build of the app itself | Later, after Watch Companion's phone side proves the block |
| F3 | **Undo a decision** for 10 minutes (an approval, a rejection, a pick) | 2 steps, about 10% | Optional |
| F4 | **Search** across ideas, apps and conversations | 2 steps, about 10% | Not yet: there are about ten apps and ideas today |
| F5 | **v2 commits `ideas\` and `projects\` itself** after each change, instead of at the end of a Claude Code session | 1 step, about 4% | Yes: their history stops depending on a session remembering |
