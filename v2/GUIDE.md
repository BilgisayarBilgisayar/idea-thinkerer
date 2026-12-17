# Idea thinkerer v2: your guide

This is what changes for you, what stays the same, and the decisions that are yours. The pictures are
mock-ups with made-up content, in the look you picked for the app (look 4, night). v2's pages get
three looks of their own to pick from at the end, as every app does.

**On 12-17 you answered "Before you approve".** This version builds your answers in. Four items I
explained badly (D7, D10, D13, D15) are explained again at the end, and they still wait for you.

Gemini checks this guide, `FEATURES.md`, `SPEC.md` and `PLAN.md` next. Then you approve, or change
what you want. No v2 code is written before that.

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
done>**, **Files** and **About** (audits, rules, manual, cost, activity).

Attachments stay everywhere they are today: the 📎 in the message box, the attachments page, the
Files tab and the card beside the conversation.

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
on an idea's or an app's page, Claude answers at once, but only to **confirm** or to **ask**:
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

### The map: one way of working, two colour sets

<img src="guide/pictures/map-board.png" width="900">

<img src="guide/pictures/map-rooms.png" width="900">

As you asked, Board and Rooms now work the same way and keep their own colours:
- **How it works is Board's.** Parts are laid out left to right in the order things flow, with
  labelled arrows between them. You can drag a part, and **Go inside** opens it.
- **Every block shows its moon,** inner blocks too, as Rooms did.
- **Board colours** are bright. **Rooms colours** are calm and easier to read. You switch on the dock
  at the bottom.
- **Mind palace** stays as a third look, unchanged until you know how you want it improved.
  **Night sky** goes.

### Home, a showpiece

<img src="guide/pictures/home.png" width="900">

Home keeps only Tonight, and is no longer three columns of text:
- **Tonight's sky** carries everything on its timeline: what ran (the stars on the left), what runs
  now (the sun), and what comes next in the idle hour.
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
  question, pick a look or write a message. Your answer reaches the PC through the phone block, and
  the PC checks it exactly as it checks a button on its page. Phone and PC are paired once with a
  code on Settings, and only the paired phone's answers count. This comes after the switch. The
  phone app itself is then built by v2 like any app, with its own guide book and three looks for you
  to pick from.

### Resume asks how

<img src="guide/pictures/resume.png" width="420">

**Run now** starts the queue at once and keeps going until this window resets, inside your limits.
**Wait for the usual time** says when that is.

### Settings, shorter

<img src="guide/pictures/settings.png" width="900">

Every choice you have today stays, plus the notification switch and pairing your phone. Settings also
shows the **work held back on purpose** and why (today: new proposals, suggestions, the piano build
and the audits' second checks), so it's clear why they don't run. The read-only text moves to the
manual only if you agree to D10 (below).

### The phone block, for the apps it builds

<img src="guide/pictures/phone.png" width="900">

Any app's plan can use it. Watch Companion is the first to need it: after v2 runs, you ask for its
phone side on its page. The idea thinkerer uses it too, for answering from your phone.

### Its history, saved by itself

v2 commits `ideas\` and `projects\` itself after every change. It never pushes them, and never
rewrites history, so every earlier version is kept. Your own app folders still change only when you
press **Update my folder**, and their git history keeps the version before.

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
2. **105 steps in 15 groups** (PLAN.md). Each step is at most about 10% of a window, with its tests.
   Together with the briefs they come to **about 7.6 full 5-hour windows** of Claude's quota; your
   answers added about 0.6. Gemini's checks of each group's brief use Gemini's quota.
3. **You try v2** on the copy, then **pick its look** from three.
4. **Side by side:** for at least a day, v2 makes its decisions on your real data next to v1 without
   running anything, and they are compared. Every difference must be one this guide explains.
5. **The switch is yours.** Your data moves once to v2's own folder (`C:\Projects\thinkerer-data\`).
   v1's folder stays exactly as it was for a week, so going back is one step.
6. **After the switch:** answering from your phone (group 15, about 20% of a window), then the phone
   app, built by v2 itself.

## Your answers, and four that are still yours

### What you decided on 12-17

| | You said | What v2 does |
|---|---|---|
| O1 | Combine Board and Rooms | One map that works as Board does, with a moon on every block, in Board's or Rooms' colours. Mind palace stays as it is for now; Night sky goes |
| O2, O3 | Agreed | The idea thinkerer is an app like the others, with no self-update yet. A local model comes later |
| L1 | Other languages are fine too | Pages in TypeScript, the rest in Python. Another language is used where it does a job clearly better. If it needs something installed, that comes to you first |
| D1 | Call it changed | "Changed": the old optional Gemini review gives way to the plan check every plan already gets from the other model |
| D2 | Keep new ideas weekly | Weekly ideas go on the shelf, plus Give me ideas at any time |
| D3 | Don't drop | Covers, Tiles and Rows stay, on the Apps page |
| D4 | Tonight only, but fancier | Home redrawn as a showpiece (picture above) |
| D8 | Definitely no | Withdrawn. D8 never took attaching away; it only merged the places that list the files. Now every place stays as in v1 |
| D9 | Rules from the conversation too | Rules under About, and "Make this a rule" under Claude's answer |
| D14 | Merge, with a filter | One Apps page with "Only what's being worked on" |
| D16 | A big plus | The "+" tile among your apps |
| D18 | "What if I need the second item right away?" | You can, and v1 lets you too, but only from that item's own page: Home's list has "Do it now" on the first task only. In v2 every row of Home's Next has its own ▶, and each page keeps its button |
| D5, D6, D11, D12, D17 | Not mentioned | As recommended |
| F1, F2 | Yes | Notifications in the build; answering from the phone after the switch |
| F3 | Yes, but no time limit | Take it back while its work hasn't started |
| F4 | Later | Search waits until there are many more apps |
| F5 | Yes | v2 saves the history of `ideas\` and `projects\` itself |

### Still yours: four I explained badly

**D7. "Reverse this."** When a build step has to choose something on its own, it writes the choice
down as a "call". For example, it keeps your practice history in one file instead of a small
database, because nothing needs more. Calls appear in the conversation, each with a **Reverse this**
button. Today, pressing it sends a fixed sentence to Claude at once: "Reverse a call step 05 made on
its own: it chose one file instead of a database, because nothing needs more. I'd rather have the
database."

D7 keeps the button, but puts that sentence into your message box instead of sending it. You can add
to it or change it before you press Send. Then it goes like any message: Claude answers at once, and
you can take it back. You'd lose only the "You asked to reverse it on <day>" mark on the call; your
message in the conversation shows the same thing. *Recommended: yes.*

**D10. Settings' read-only text.** Settings has two boxes you can read but not change:
- **"Models and folders"**: which model each kind of work uses, and where finished apps go. These
  are set in a config file, not on the page.
- **"How idle runs decide"**: a long explanation of the rules (only windows you started, the last
  hour, the pace line…).

D10 moves both into the idea thinkerer's own manual, the one every app has, with a link from
Settings. Every choice you can change stays in Settings. *Recommended: yes; Settings gets shorter.*

**D13. The file browser inside the app.** Today some links ("The proposal", "The outline") open a
plain page that shows the file's text. From there you can click up into its folder and browse
other files of `ideas\` and `lab\` inside the app.

D13 replaces that browsing page: each file opens where it belongs. The proposal shows on the idea's
page, the plan and reports on the Work tab, and the guide book in its card. The Files tab keeps
listing every file and attachment (D8), and "Open folder" still opens the real folder in Windows.
You'd lose only clicking around folders inside the app. *Recommended: yes.*

**D15. Activity in the menu.** Today the menu has six entries: Home, Ideas, In development,
Projects, Activity, Settings. Activity is the page with every run, the scheduler's checks and the
costs.

D15 takes it off the menu, which becomes Home, Ideas, Apps, Settings. The page itself stays exactly
as it is. You open it by clicking **Now** in the side panel (or "All activity" under it), and each
app's About tab shows that app's own activity. *Recommended: yes.*

To answer, list only what you want different, for example "D7 yes, D13 no". Anything you don't
mention goes as recommended.
