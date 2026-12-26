# Idea thinkerer v2: your guide

This is what changes for you, what stays the same, and the decisions that are yours. The pictures are
mock-ups with made-up content, in the look you picked for the app (look 4, night). v2's pages get
three looks of their own to pick from at the end, as every app does.

**On 12-17 you answered every item of "Before you approve".** This version builds your answers in;
the last section lists them.

You approved this guide before the building began on 2026-12-18. **Changed since then** lists what your later
answers changed; the sections below already include it.

## Changed since then

**On 12-19 (the build recipe):**
- An idea needs you six times instead of seven. The proposal comes with what it becomes already picked, and the guide
  book asks everything else at once.
- When Claude is short of quota, Gemini writes and Claude checks, instead of everything waiting.
- After each group of steps, the other model reads all of it before the next group starts.
- While one app waits for you, the next one can start.

**On 12-21:** every app keeps a log of when it needed you and what each check caught. Every 3 groups you get a summary,
with proposals for doing it better.

**On 12-25:**
- A plain question gets its answer right away, and nothing is queued for it.
- Answers may go past the week's pace line, by up to 1% of the week.
- Home shows the 5-hour window once, in the sky. The round dial is gone; the week stays in the side panel.
- A phone app has to work on its own, with the laptop off.
- What you send the idea thinkerer from your phone waits until the laptop is open.
- v2 is tried with the real Claude and Gemini twice while it is being built, not only at the switch.

## What changes for you

### Every app has one page

<img src="guide/pictures/apps.png" width="900">

- The menu is **Home, Ideas, Apps, Settings**. "In development" and "Projects" become one **Apps** page.
- **At the top of Apps:** tick **Only what's being worked on** to hide the apps nothing is being done
  on, and switch between **Covers, Tiles and Rows**. You kept Tiles and Rows for when there are many
  apps.
- **The big "+"** among your apps adds a folder of yours. It replaces "Register" and "Take in". An
  app built here is added by itself when you put it in a new folder.
- **An app has one page.** Today Watch Companion has three: the idea it came from, its project page,
  and "A new look for Watch Companion". In v2 they are one page. The new look is the work being done
  on that page, and the first build is its earlier work.
- **One app's files sit in one folder** (`projects\watch-companion\`): its proposals, its work, its
  looks, its map and its conversation. `ideas\` keeps what is about you: the inbox, about-me, the
  app principles, what it learned and your taste.

<img src="guide/pictures/app-conversation.png" width="900">

At the top of an app's page you see **Right now** (what runs on this app) and **Last done** (what ran
last, and what came of it). The tabs are **Conversation**, **Map**, **Work: <what is being
done>** and **About** (audits, privacy and Gemini, rules, cost, activity). The manual opens from the
Map tab, since it's written from the map. There is no Requests or Proposals tab: a request is a
message, and an approved proposal isn't shown again.

**What you can change about an app, from its page:**
- **Strict privacy** on or off, and for a strict app **Let Gemini work on it too**. Stricter applies
  at once; looser asks you to confirm and says what changes. Claude can suggest stricter, never
  looser. The files it never reads stay never read either way.
- Its rules (internet, sites, commands, tools, files never read), from About or by saying it in
  the conversation.
- Its folder, with Put it in a new folder, and its map, requests, changes and attachments.

**What stays outside the app:** the limits every app has (only its own folder, no Windows programs,
never the idea thinkerer's own files, nothing published), and a project's own deny rules
(`extra_deny` in `projects.toml` and the project's `.claude\settings.json`), which protect files
like Building_Acc's sensor data. Renaming an app or removing it from the idea
thinkerer isn't on the page either; that stays a hand edit, as in v1.

**Attachments have one place per app:** the paperclip with eyes beside the message box, with the
number of files on it. It opens the app's files, where you add one with a note, open one or remove
one. The attachments page, the Files tab and the side card go.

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

**New ideas every week.** Once a week Claude and Gemini put ideas of their own on a shelf on the
Ideas page, and **Give me ideas** asks for more at any time. **Propose this** turns one into a
proposal; nothing becomes a proposal without it. (Suggestions are on hold in v1 right now. v2's
Settings shows that hold, and the weekly ideas start once you lift it.)

### Your messages are answered right away

In the conversation picture above, the last answer came a minute after the message. When you write
on an idea's or an app's page, Claude answers at once. If you asked a plain question ("why did step 9 stop?"), you get
the answer, and that's all. If you want something done, the answer only **confirms** or **asks**:
- **What I understood.**
- **What will happen.**
- **When:** for example "in the next idle session, between 22:41 and 23:29".

Nothing is changed by that answer. The work itself waits for the idle session, as agreed. **Unless
you say you want it now** ("do it now", "don't wait"), or you press **Do it now instead** under the
answer. Then it runs at once, still within your limits.

- **Take it back.** As long as the work a message caused hasn't started, the message has **Take it
  back**. It removes the message and puts back everything the message changed. There is no time
  limit. The same goes for an approval, a rejection, a look pick or an answer. Once its work has
  started, the button goes, and the page says when the work began.
- **Rules from the conversation.** When you write something that should always hold ("this app never
  uses the internet"), Claude's answer offers **Make this a rule**. Rules are listed under About.

If an answer itself has to wait (paused, wrap-up, no window running, Gemini's limits), the page says why and until when.
Answers are short: about 2% of a window each, at most 10 in one window. Past the week's pace line they still come, until
they have used 1% of the week (about three answers); then they wait for the line too.

### Looks, one at a time

<img src="guide/pictures/picker.png" width="900">

The picker shows one look at a time, large but not full screen:
- ‹ › and the arrow keys step through the looks; ↑ ↓ step through a look's screens.
- Each look keeps its box for what you like or don't.
- Tick several looks to combine them, and say how.

A note that asks for a function ("real posters, please") adds a function step before the look is
built. v1 has a fix for this; v2 can't get it wrong.

### The map: one way of working, two colour sets

<img src="guide/pictures/map-board.png" width="900">

<img src="guide/pictures/map-rooms.png" width="900">

As you asked, Board and Rooms now work the same way and keep their own colours:
- **How it works is Board's.** Parts are laid out left to right in the order things flow, with
  labelled arrows between them. You can drag a part, and **Go inside** opens it.
- **Looser, with live arrows.** Parts are no longer packed in a stiff row: each sits at its own
  height with room around it, and the map looks the same every time you open it. Arrows are curves
  that bend around parts, follow a part while you drag it, and carry a faint dot in the direction
  things flow. (The pictures above still show the old, tighter layout.)
- **Every block shows its moon,** inner blocks too, as Rooms did.
- **Board colours** are bright. **Rooms colours** are calm and easier to read. You switch on the dock
  at the bottom.
- **Mind palace** stays as a third look, unchanged until you know how you want it improved.
  **Night sky** goes.

### Home, a showpiece

<img src="guide/pictures/home.png" width="900">

Home keeps only Tonight, and is no longer three columns of text:
- **Tonight's sky** carries everything on its timeline: what ran (the stars on the left), what runs
  now (the sun), and what comes next in the idle hour. The dome is your 5-hour window, with how much is used and when it
  resets.
- **The side panel** keeps the menu, the week and Pause. On the other pages it also says how much of the 5-hour window is
  used and what runs now.
- **▶ on every row of Next** starts that task now, whatever its place in the queue.
- **Needs you** is a row of cards in each app's colours, most urgent first:
  1. a stuck step's question
  2. a change Claude asks about
  3. a guide book to approve
  4. a look to pick
  5. a proposal to decide
  6. finished work for your folder
  7. a folder that has grown
- Under it: your apps of tonight, and the idea box with this week's new ideas.

Home's final look is picked with v2's three looks at the end. This is the direction.

Each "Needs you" card opens the exact place to answer. On 2026-12-17, v1's list missed a question
on Watch Companion's request and a folder for gramirli's audits. In v2 every part of the app reports
to one list, and a test fails if any waiting state is left out. A finished app leaves the list once
it's in your folder. A grown folder can be left.

### When something needs you: a notification, and your phone

<img src="guide/pictures/reach.png" width="900">

- **A Windows notification** when something new needs you, once per thing. **Open** takes you to the
  exact place. It stays quiet in your night hours, except for a stuck step, and Settings has a switch
  to turn it off.
- **Answer from your phone:** the same Needs you list on the phone. You can approve, answer a
  question, pick a look or write a message (a strict-privacy app shows only that it needs you and
  stays on the PC). Your answer reaches the PC through the phone block, and
  the PC checks it exactly as it checks a button on its page. This comes after the switch.
- **The laptop can be closed.** What you send waits in the cloud, and the PC takes it, in order, when it is next on. Only
  the building itself needs the laptop.
- **How it gets to your phone is your pick,** just before it is built. Either through GitHub's own phone app and a private
  repository (nothing new to build or install but that app; my recommendation), or through a phone app of its own, which
  v2 then builds like any app and pairs with a code on Settings.

### Resume asks how

<img src="guide/pictures/resume.png" width="420">

**Run now** starts the queue at once and keeps going until this window resets, inside your limits.
**Wait for the usual time** says when that is.

### Settings, shorter

<img src="guide/pictures/settings.png" width="900">

Every choice you have today stays, plus the notification switch and pairing your phone. Settings also
shows the **work held back on purpose** and why (today: new proposals, suggestions, the piano build
and the audits' second checks), so it's clear why they don't run. The read-only text ("Models and
folders", "How idle runs decide") moves to the app's manual, linked from Settings.

### The phone block, for the apps it builds

<img src="guide/pictures/phone.png" width="900">

Any app's plan can use it. Watch Companion is the first to need it: after v2 runs, you ask for its
phone side on its page. A phone app built with it **works on its own**: it does its job with the laptop off and keeps what
you do, and the laptop catches up when it is next on. If a part of it does need the laptop, its guide book says which.

### Its history, saved by itself

v2 commits `ideas\` and `projects\` itself after every change. It never pushes them, and never
rewrites history, so every earlier version is kept. Your own app folders still change only when you
press **Update my folder**, and their git history keeps the version before.

### What stays the same

- **Quota:** runs in the last hour of a window, wrap-up, the week's pace line, waiting while you
  use Claude, night hours, Do it now, Build the whole project, and the week column.
- **Players:** Claude or Gemini per job, privacy first, the other side checks.
- **The path of an idea:**
  - inbox → proposal → your decision → plan → plan check → guide book (nothing is built before you
    approve it) → briefs and their checks → steps in Ubuntu's sandbox
  - then "try the app" → three looks → your pick → the design → Look steps
  - then the final check by the other side → the report → your folder
- **Your projects:** the app works on its own copy and never writes in your folder until you press
  "Update my folder". Audits keep up, every app has a map, and you can make small requests and
  bigger changes.
- **Finding out what you want** (new, 12-26): v2 makes five guesses about your idea and asks you only where they differ, at most seven quick
  questions. The more often it guesses your answers right, the less it asks. The guide book says for each point whether you said it, v2 knew
  it, or v2 decided it.
- **Learning about you** (more of it, 12-26): from the looks you pick, your decisions, how you use the apps v2 builds, and short notes from your
  chats. v2 doesn't read the chats: Claude keeps such notes already, and Gemini's you paste in. A note is used only after you press Keep. All of it
  ends up on one page you can read, change and delete, and strict apps are left out.
- **Suggestions** (new, 12-26): while an app is built or used, ideas for it are collected, also from how you use another app. Nothing is built from
  them until you say yes.
- Attachments, the manual, costs, day and night, the safety rules, Order 66,
  and recovery after a crash.
- **Everything you have made.** Every idea, proposal, plan, conversation, map and look moves to v2.
  A test checks that the facts are the same before and after the move, and after moving back.

## How it gets built

1. **v1 keeps running** the whole time. v2 is built beside it (a separate folder, branch `v2`), on a
   copy of your data, and never writes in v1's folder.
2. **112 steps in 16 groups** (PLAN.md). Each step is at most about 10% of a window, with its tests.
   All of it is now estimated at **about 12.4 full 5-hour windows** of Claude's quota, and about 9.2 of them are still to
   come (12-26). The first figure, 7.6, left out the fixes after each check. It is worked out again after each group.
   Gemini's checks use Gemini's quota.
3. **You try v2** on the copy. You **pick its look** from three after the switch.
4. **Side by side:** for at least a day, v2 makes its decisions on your real data next to v1 without
   running anything, and they are compared. Every difference must be one this guide explains.
5. **The switch is yours.** Your data moves once to v2's own folder (`C:\Projects\thinkerer-data\`).
   v1's folder stays exactly as it was for a week, so going back is one step. What you made in v2 by then stays in v2's folder.
6. **After the switch:** trials of other ways to build, on small test apps and on apps where you turn on Mad Scientist (group 16);
   then v2's new look; then answering from your phone (group 15, about 20% of a window) and the phone app, built by v2 itself.

## Your answers of 12-17

| | You said | What v2 does |
|---|---|---|
| O1 | Combine Board and Rooms | One map that works as Board does, with a moon on every block, in Board's or Rooms' colours. Mind palace stays as it is for now; Night sky goes |
| O2, O3 | Agreed | The idea thinkerer is an app like the others, with no self-update yet. A local model comes later |
| L1 | Other languages are fine too | Pages in TypeScript, the rest in Python. Another language is used where it does a job clearly better. If it needs something installed, that comes to you first |
| D1 | Call it changed | "Changed": the old optional Gemini review gives way to the plan check every plan already gets from the other model |
| D2 | Keep new ideas weekly | Weekly ideas go on the shelf, plus Give me ideas at any time |
| D3 | Don't drop | Covers, Tiles and Rows stay, on the Apps page |
| D4 | Tonight only, but fancier | Home redrawn as a showpiece (picture above) |
| D7 | Yes | "Reverse this" puts its sentence in your message box, so you can change it before sending |
| D8 | Only one place per app: the paperclip with cute eyes | The 📎 beside the message box, drawn with eyes, opens the app's files. The attachments page, the Files tab and the side card go |
| D9 | Rules from the conversation too | Rules under About, and "Make this a rule" under Claude's answer |
| D10 | Yes | Settings' read-only text moves to the app's manual |
| D13 | Yes | No file browser inside the app; each file opens where it belongs |
| D14 | Merge, with a filter | One Apps page with "Only what's being worked on" |
| D15 | Yes | Activity leaves the menu and opens from "Now" in the side panel |
| D16 | A big plus | The "+" tile among your apps |
| D18 | "What if I need the second item right away?" | You can, and v1 lets you too, but only from that item's own page: Home's list has "Do it now" on the first task only. In v2 every row of Home's Next has its own ▶, and each page keeps its button |
| D5, D6, D11, D12, D17 | Not mentioned | As recommended |
| F1, F2 | Yes | Notifications in the build; answering from the phone after the switch |
| F3 | Yes, but no time limit | Take it back while its work hasn't started |
| F4 | Later | Search waits until there are many more apps |
| F5 | Yes | v2 saves the history of `ideas\` and `projects\` itself |

## Checked by Gemini 4 Neon (2026-12-17)
- Clarified under "Answer from your phone" that strict-privacy apps show only a notice on the phone and are answered on the PC, matching `SPEC.md` 11.1 and `PLAN.md` step 102.

## Checked by Claude Opus 5.5 (2026-12-17), reviewing Gemini's check
- Nothing to change. The phone line matches SPEC 11.1 and PLAN step 102; the user's answers are untouched.

## Checked by Gemini 4 Neon (2026-12-17), reviewing 5e82f33
- Nothing to change. Matches SPEC.md and PLAN.md on the privacy/Gemini switches, tabs, Map-tab manual, and looser map with live arrows.

## Checked by Gemini Neon (2026-12-25)
- Restored `wrap-up` in the list of reasons an answer may wait under "Your messages are answered right away", matching SPEC 5.6 and E11.
- Updated the remaining quota estimate under "How it gets built" from about 8.7 to about 8.8 full 5-hour windows to match PLAN.md's corrected Cost table (877%).
