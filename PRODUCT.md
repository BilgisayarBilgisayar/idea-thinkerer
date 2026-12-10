# Idea thinkerer: what it is, and how its interface should work

Agreed with you on 2026-12-07; it is the plan for the redesign. Parts 1 and 2 are built (section 9,
and `SPEC.md` 5.7 describes them); parts 3 and 4 are not built yet. Section 10, fixes and changes
for every project, is a proposed addition waiting for your decisions. Section 11 holds two
additions (step reports list their own calls, and stuck runs hand over to a chat), to be folded
into your coming big update on outlines and features.

---

## 1. What the app is

**Idea thinkerer turns Claude quota you would otherwise lose into finished work.** You drop in
ideas. It writes proposals. You decide. It builds the ones you approve in a sandbox while you're
away, and stops to ask you only where your answer matters. Then it hands you the result.

The whole app is one loop:

```
  you give an idea ──► proposal ──► you decide ──► plan + guide book ──► you approve
        ▲                                                                   │
        │                                                                   ▼
  a finished app becomes            you take the result ◄── it builds, step by step
  one of your projects,                                     (asking you only when needed)
  which new ideas can improve
```

Around the loop are three supporting jobs:
- **Spending wisely.** It uses only what's left of your 5-hour and weekly limits, and stays out
  of your way.
- **Keeping you informed.** It shows what it's doing, what's next, and what needs you.
- **Knowing your code and you.** It keeps your registered projects, their audits, your profile,
  and what it learned from your decisions.

You do only three things in it: **give** (ideas, files, answers, changes), **decide** (approve,
reject, agree), and **take** (finished results). Everything else is the app's job, and the
interface should feel that way.

### Three stages, three names (your naming, 2026-12-07)
Everything you start moves through three stages, and the menu follows them:
- **Ideas:** what you've written, and its proposal while you decide on it. The Suggestions shelf
  is here too.
- **In development:** approved. It is being planned, waiting for your OK on its guide book, or
  being built.
- **Projects:** finished, and living on your PC as code. This means:
  - apps the thinkerer built (copied to `C:\Projects\…`)
  - the projects you already had (Building_Acc, piano-practice, gramirli, …)

An idea can be *about* a project. "Improve my piano practice software" is an idea about
piano-practice: it goes through Ideas and In development, and when it's finished, its changes go
back into that project. Each thing keeps **one page** from start to finish; only the tab that
lists it changes.

---

## 2. How you've used it so far (from the logs and state, 12-02 to 12-07)

| What | Evidence |
|---|---|
| Runs | 85: 74 on the movie build, 6 proposals, 2 revisions, 3 audit runs |
| Decisions | 2 approvals (movie, piano), 1 "ask for changes", **0 rejections** |
| Waiting proposals | 4: three of your own ideas, and Gemini's FEA sandbox, waiting since the first days |
| Gemini's suggestions | 10 in the inbox; only 1 was ever proposed |
| Claude's weekly suggestion | **never ran** |
| Gemini plan review | **never turned on** |
| Changing a plan | **never through the page.** Both changes (Stremio likes; dropping Trakt) were made by asking me in chat |
| Questions from a blocked build | **none** in 34 steps; no alternative attempts were needed either |
| Budget settings | Max by day and by night, new windows allowed, weekly line up to 98%, "build the whole project" |
| Adding ideas | your 5 ideas went in through chat, not the Ideas page |
| Taking the result | done by hand in chat today (now automatic) |
| Projects tab | you looked for the film app there, because "project" meant two different things |
| Audits | 3 runs in the background; you never saw them |

**What this tells us:**
- The parts you use most are buried. The budget bars sit halfway down Home.
- The parts you went to chat for (changing a plan, taking a result) are the ones the page made
  hard.
- Several features have never been used: Gemini review, suggestions, rejecting, priority,
  blocked questions. They should be quieter, not gone. They matter when they happen.

---

## 3. What the final app must do

### A. Capture ideas
- **Keep:** one box to write an idea, optionally about one of your projects, optionally with files.
- **Add:** edit or remove an idea from the page. Today that means editing `inbox.md` by hand.
- **Change (agreed 2026-12-07):** suggestions wait on a **Suggestions shelf** and **don't become
  proposals by themselves.** One click, "Propose this", moves one to your ideas. Today they compete
  with your ideas for the 5 open proposal places and for quota.
- **Add (your request, so the shelf never runs dry once Gemini's 10 are used up):**
  - **"Give me 5 new ideas"** on the shelf. A Claude run reads your profile, what it learned from
    your decisions, your projects, and the ideas you already have. It adds 5 one-line ideas to the
    shelf, each with a short "why it fits you". These are lines, not full proposals, so it's cheap:
    one run, about 3–5% of a 5-hour window.
  - **Weekly:** the same run happens once a week by itself, replacing today's single weekly
    proposal.

### B. Decide
- **Keep:** approve, ask for changes, or reject a proposal, with your notes. Approve the guide book.
- **Simplify:**
  - "After approving: wait / plan only / build all" goes away. Approving always starts planning,
    and planning ends at the guide book, which waits for your OK anyway. That is where you choose
    **"Build in idle time"** or **"Build it all now"**.
  - "Back to waiting" and the priority number move into a small "More" menu. The build order
    becomes up and down arrows on the list of approved ideas.

### C. Build, with you in the loop only where it matters
- **Keep, unchanged:** plan, guide book, briefs, steps, checkpoints, retries, the runaway guard,
  shared starts, and the rule that finished steps are never undone.
- **Change how you ask for a change to planned work (your choice, 2026-12-07: "only simple
  statements and wishes from me").** Today you open the whole guide book and edit its text. Then
  Claude compares versions, answers, and you agree. Instead, you **write a wish in plain words**,
  with a picture if it helps. For example, "it should also use my Stremio likes". This is what you
  did with me in chat on 12-06.
  - Claude checks the wish against the steps already built and the plan.
  - **If it's straightforward,** Claude updates the guide book and the plan itself, and tells you
    what it did in the conversation. You can undo it.
  - **It stops and asks you first only if the change would:**
    - redo finished steps,
    - cost a lot (more than about 10% of a week),
    - or take a way Claude thinks is worse than an alternative it would suggest.
  - Editing the guide's text yourself is no longer offered on the page.
  - **Guarding against misunderstandings** (your concern: "I'm not sure I can explain what I have
    in mind well each time"):
    - Every answer starts with **"What I understood:"** in one or two lines, before what Claude
      did. A wrong reading shows at a glance, and "Undo" reverses it.
    - **If a wish can be read in more than one way, Claude doesn't guess.** It asks one short
      question with the readings as buttons ("Did you mean A or B?"), so you only click.
    - You can write in Turkish or English, whichever says it better.
    - The changed steps are built at the earliest in the next run, so a misreading caught when
      you see the answer costs nothing.
- **Keep:** answering a blocked build's question (rare, but essential), stop / build it all now,
  and "do the next step now".
- **Keep, and use more (your choice, 2026-12-07: "I really like the idea of you two working
  together"):** Gemini plan review.
  - It is **on by default** for new ideas, and never for strict-privacy projects.
  - Each idea has one switch for it.
  - Its result shows up as a message in the conversation, not as a card of its own.

### D. Hand over
- **Keep (automatic since today):** a new app is copied to `C:\Projects\<name>` with its
  `CLAUDE.md`. The idea's page offers "Open in VS Code" and the line to paste.
- **Add:** a "Register as a project" button once it runs, instead of editing `projects.toml` by
  hand. This closes the loop: the app becomes one of your projects, and new ideas can improve it.

### E. Spend wisely: the budget
- **Keep, always visible:** the 5-hour bar (used, where runs stop, the reset time) and the weekly
  bar (used, the pace line, when the line reaches 98%).
- **Keep, in one place (Settings):**
  - day and night choices: Normal / Turbo / Max / Max + whole week
  - night hours
  - "may start a new window"
  - weekly 90% / 98%

  Today the window switch appears on both Home and Work.
- **Keep:** the tall "week at a glance" bar you asked for on 12-06, as the detailed view behind
  the weekly bar.
- **Add:** what each idea has cost so far, for example "Movie app: 41 weekly points over 34
  steps". It helps you decide what's worth approving.

### F. Keep you informed
- **"Needs you"** is the heart of Home: proposals to decide, a guide to approve, Claude's answer
  waiting, a question, a result to take. The count shows in the side menu.
- **"Now"**: what is running (a short line always in the side panel; the full live view on the
  Activity page).
- **"Next up"**: the scheduler's queue in its real order, with "Do it now" on the first item.
  This replaces the four separate "do it now" places (Home, Ideas, proposal, work).
- **Activity page:** recent runs with their cost, the checks log, and the scheduler's health. All
  of that moves off Home.
- **Windows notifications (agreed 2026-12-07)** when something needs you: a proposal is ready, a
  guide book is ready, Claude asks you something, or a result is finished. A click opens that idea's
  page.

### G. Projects: finished, and your code
- **Keep:** your registered code folders, their privacy level, and audit state.
- **Add:** finished work is listed here too.
  - An app the thinkerer built shows where it was copied, and offers "Register" so new ideas can
    improve it.
  - An improvement to one of your projects shows "patch ready to apply" until you've taken it.
- **Add:** "Open in VS Code" and "Register a folder".
- **Keep automatic:** audits. They run quietly, and an audit-setup proposal appears on that
  project's row, not among your ideas.

### H. Know you
- **Keep:** "About you" (`about-me.md`) and "What it learned" (`learned.md`).
- **Change:** they move from the Profile tab into Settings, and "About you" becomes editable on
  the page.

### Kept in the background, with no new interface
Scheduling and wake-ups, gates and pacing, offline nights, crash recovery, log pruning,
calibration, attachments storage, `STATUS.md`. `STATUS.md` keeps being written, but the app no
longer points you to it: the page replaces it.

---

## 4. The big simplification: one page and one conversation, from idea to project

Today something you start appears on three tabs as it grows (Ideas, then Proposals, then Work). Each tab has its
own forms:
- the idea form
- notes plus Approve / Changes / Reject
- the guide editor plus Reply / Agree / Undo
- the answer box
- the attachments page

You noticed it: **they're all the same gesture.** You tell Claude something about this idea,
sometimes with files. Only the consequence differs, and it depends on how far the idea has
come.

So everything you start gets **one page** with **one message box** (text plus 📎 files). The buttons
beside it change with the stage:

| Where it is | What you can send | What happens |
|---|---|---|
| An idea, not yet proposed | **Add detail** | the proposal run reads it |
| Proposal waiting for you | **Approve** · **Ask for changes** · **Reject**, each with your words | Approve: planning starts. Changes: it's rewritten. Reject: future proposals learn from your reason |
| Planning / guide book ready | **Approve: build in idle time** · **Approve: build it all now** · **A wish** | building starts, or the guide book is changed |
| Building | **A wish** · **Build it all now / Stop** | Claude says what it understood. It makes a straightforward change itself, or asks you first (3C) |
| Claude asks you about a wish | **one of its options** · **Reply** · **Drop my wish** | the guide book and plan are updated, then building continues |
| Blocked with a question | **Answer** | building continues |
| Done | **Open in VS Code** · **Register as a project** · **New idea for it** | the loop closes |

The page shows the whole story as a **conversation**, built from the files that already exist:
- your idea line
- the proposal written
- your notes and decisions
- revisions
- the guide book
- each change discussion, round by round
- questions and answers
- files you attached
- milestones such as "steps 12–23 built overnight"
- the report

Nothing new needs to be stored to show this.

---

## 5. The layout

The page is too narrow today (1000 px in the middle of a wide screen). The new layout uses
the full width: a **fixed side panel** on the left, and the page beside it. The names and
numbers in these sketches are only examples.

```
┌──────────────────────────┬───────────────────────────────────────────────────────────────┐
│ 💡 Idea thinkerer        │  Home                                                         │
│                          │                                                               │
│  ● Home            3     │  Needs you                                                    │
│    Ideas                 │  ┌─────────────────────────────────────────────────────────┐ │
│    In development        │  │ 📄 Personal trainer app: proposal waiting · 4 days   ›  │ │
│    Projects              │  │ 📘 Piano practice: guide book ready to approve       ›  │ │
│    Activity · Settings   │  │ ✅ Watch Companion: finished, take the result        ›  │ │
│                          │  └─────────────────────────────────────────────────────────┘ │
│ ─────────────────────    │                                                               │
│ 5-HOUR       62%         │  Next up                                                      │
│ ██████▌░░░░|░░           │   1. Piano practice: brief for steps 04–07 (≈8%)  [Do it now] │
│ resets 14:00 · stops 85% │   2. Proposal: 3D modelling with CAD as code (≈4%)            │
│                          │   3. Proposal: Gemini's FEA sandbox (≈4%)                     │
│ WEEK         41%         │                                                               │
│ ████▏░░░░░░░░░           │  Recently                                                     │
│ line 44% → 98% Tue 23:00 │   Overnight: 9 steps of the movie app, 23 weekly points       │
│ Max day · Max night      │   [All activity ›]                                            │
│ ─────────────────────    │                                                               │
│ NOW                      │  ┌ New idea ───────────────────────────────────────────────┐ │
│ Piano: step 03 · 4 min   │  │ Write a rough line…                         📎  [Add]   │ │
│ writing tests            │  └─────────────────────────────────────────────────────────┘ │
│ next check 14:15         │                                                               │
│                          │                                                               │
│ [ Pause ]                │                                                               │
└──────────────────────────┴───────────────────────────────────────────────────────────────┘
```

**The side panel** (on every page):
- the menu
- the 5-hour bar
- the **vertical weekly bar**
- the current window and week choices, in one line
- "Now", the next check, and Pause

It updates itself every few seconds through a small script the app serves itself (agreed
2026-12-07); nothing comes from the internet. On a narrow window it folds into a bar at the top.

**The vertical weekly bar stays in the side panel** (your request): knowing when the next
percentages open is the most useful thing on the page. It shows:
- what is used, as one solid block
- the next ten or so percentages, each with the time it opens
- the rest up to the ceiling, squeezed, ending at "98% Tue 23:00"

```
  WEEK  41% used
  ┌────┐
  │    │ 98%  Tue 23:00
  │ ┆  │  …
  │    │ 47%  20:40
  │    │ 46%  19:20
  │    │ 45%  18:00
  │    │ 44%  16:40   ◄ the pace line now
  │░░░░│ 43%  open
  │░░░░│ 42%  open
  │████│ 41%  used
  │████│
  └────┘
```

**Ideas, In development, Projects** replace today's Ideas, Proposals and Work tabs:

```
  IDEAS
  [ New idea …                                              📎  About a project ▾  [Add] ]
  Waiting for you (4)   Personal trainer app · proposal, 4 days            ›
                        3D modelling with CAD as code · proposal, 4 days   ›
  Being written (1)     Plant reminder · proposal next                      ›
  ▸ Suggestions (10)    [Give me 5 new ideas]          ▸ Rejected (0)

  IN DEVELOPMENT
  Piano practice   ███░░░░░░░ 3/20 steps · building it all now · step 03 now   ›  ▲▼
  Personal trainer guide book ready: waiting for your OK                       ›  ▲▼

  PROJECTS
  Watch Companion   finished 12-07 · C:\Projects\watch-companion · [Open in VS Code] [Register]
  Building_Acc      privacy: strict · 4 audits, current                        [Open in VS Code]
  piano-practice    1 audit stale · patch ready to apply (from "Piano practice")
```

**One idea's page:**

```
  Piano practice                         ● Idea ─ ● Proposal ─ ● Guide ─ ◐ Building ─ ○ Done
  improves your project piano-practice · 3 of 20 steps · cost so far 6 weekly points

  [ Conversation ]  [ Proposal ]  [ Guide book ]  [ Progress ]  [ Files 📎 2 ]

  ┌ conversation ───────────────────────────────────┐   ┌ Build ───────────────────────┐
  │ you · Dec 2   "Improve my piano practice…"      │   │ ● Build it all now   [Stop]  │
  │ Claude · Dec 3   wrote the proposal  ›          │   │   step 03 of 20 now          │
  │ you · Dec 7   Approved: "keep MIDI input"       │   │ Gemini review   off          │
  │ Claude · Dec 7   plan (20 steps) + guide book › │   │ Order: 1st of 1 approved     │
  │ you · Dec 7   Approved the guide, build all now │   └──────────────────────────────┘
  │ Claude · Dec 7   steps 01–03 built  ›           │
  └─────────────────────────────────────────────────┘
  ┌───────────────────────────────────────────────────────────────────────────────────┐
  │ Tell Claude…                                                                      │
  │                                                         📎   [Ask for changes]    │
  └───────────────────────────────────────────────────────────────────────────────────┘
```

**Projects:** your code folders, with privacy, audits, and "Open in VS Code". Plus "Register a
folder" and, after a hand-over, "Register Watch Companion".

**Activity:** the live view of the running run, recent runs with cost, the checks log, and the
scheduler's health.

**Settings:**
- Budget: day and night choices, night hours, new windows, weekly 90/98, whole week, and the
  week-at-a-glance bar
- About you, and what it learned
- Where finished apps go
- The models and effort in use, shown for reference (`config.toml` sets them)
- Help: how it works, in a few lines

**Finished-product details:**
- the same word for the same thing everywhere
- short labels instead of paragraphs (details behind a "?")
- real empty states ("No ideas waiting. Add one above.")
- no raw file paths in the page (an "Open folder" link instead)
- notices that say what happened in one line
- dark mode kept

---

## 6. Inventory: keep, merge, move, drop

| Today | Verdict |
|---|---|
| Tabs Home · Proposals · Ideas · Work · Projects · Profile | **Reorganize** into Home · Ideas · In development · Projects · Activity · Settings |
| Budget bars halfway down Home | **Move** to the side panel, always visible |
| Week-at-a-glance bar, 90/98 choice | **Move** to Settings › Budget, linked from the weekly bar |
| Window switch and caps (on Home and Work) | **Move** to Settings, once; a one-line summary in the side panel |
| "What it's doing now" (on Home, Work, item pages) | **Move** to the side panel (short) and Activity (full) |
| Four "Do it now" places | **Merge** into "Next up" on Home, plus "Build it all now" on the idea's page |
| Needs you | **Keep**, as Home's main content |
| Scheduler card, recent runs, recent checks | **Move** to Activity |
| How-it-works card | **Move** to Settings › Help |
| Idea form, proposal form, guide editor, reply/agree/undo, answer box, attach page | **Merge** into one message box with stage buttons; editing the guide's text yourself goes away |
| Separate Ideas / Proposals / Work lists | **Reorganize** by stage: Ideas (ideas and proposals) · In development (approved) · Projects (finished, and your own code) |
| Proposal page, work page | **Merge** into one idea page with tabs |
| "After approving: wait / plan only / build all" | **Drop**; the choice moves to the guide approval |
| "Plan only" button | **Drop** (planning always stops at the guide book) |
| Priority number | **Replace** with up/down order on approved ideas |
| "Back to waiting" | **Move** to a "More" menu |
| Gemini review card with its states | **Shrink** to one switch, on by default (not for strict privacy); results shown as messages |
| Gemini's suggestions section, auto-proposed | **Change** to a Suggestions shelf with "Propose this" |
| Claude's weekly suggestion (one full proposal; never ran) | **Change** to 5 one-line ideas a week on the shelf, plus "Give me 5 new ideas" |
| Profile tab (read-only) | **Move** to Settings; "About you" becomes editable |
| Projects table | **Keep**, plus Open in VS Code and Register |
| File viewer | **Keep** as a tool behind links, not in the menu |
| "File: C:\…" lines under pages | **Drop**; use "Open folder" |
| Whole-page auto-refresh (wipes what you're typing) | **Replace** with a live side panel, which keeps the vertical weekly bar |
| Long notices after each click | **Shorten** to one line |
| Editing ideas only in `inbox.md` | **Add** edit and remove on the page |
| Registering projects only in `projects.toml` | **Add** a Register button |
| Cost per idea | **Add** |
| Windows notification when something needs you | **Add** |

---

## 7. What changes behind the page

Almost nothing. The runner, the files and the rules stay as they are. The page reads and writes
the same files. Five small changes:

1. **Wishes in plain words for planned work.** Your message starts the guide-change run instead
   of a diff of the guide's text. That run applies a straightforward change itself (guide book
   and plan) and asks you first only in the cases listed in 3C.
2. **Messages on an idea before its proposal** are stored with its attachments (a message is an
   attachment without a file), and the proposal run reads them.
3. **Suggestions stop being proposed by themselves.** The suggest run writes 5 one-line ideas to the shelf, not a full proposal. It runs weekly and from the button.
4. **Edit or remove an idea, and register a project,** from the page. These edit `inbox.md` and
   `projects.toml` for you.
5. **Cost per idea:** add up `runs.json` by item. Nothing new is recorded.

---

## 8. Decisions

**Your answers, 2026-12-07:**
- **2. Suggestions:** on a shelf, plus "Give me 5 new ideas" and 5 new ideas each week, so it
  never runs dry.
- **3. Changing planned ideas:** simple wishes in plain words. Claude handles them itself and
  stops to ask only in the cases listed in 3C.
- **4. Live side panel:** allowed, and it keeps the vertical weekly bar.
- **5. Windows notifications:** yes.
- **6. Gemini plan review:** kept, and on by default (not for strict-privacy projects).
- **1. Names:** three stages, Ideas → In development → Projects (your naming). See section 1.
- **3, confirmed:** with the safeguards against misunderstanding listed in 3C.

The questions as first asked:

1. **Names.** "Ideas" for everything in the loop (an idea stays an idea until it's done), and
   "Projects" only for your code folders. Or would you rather call the loop items "Projects" and
   the code folders "Code"?
2. **Suggestions.** Should Gemini's 10 and Claude's weekly one wait on a shelf until you pick
   one (my recommendation)? Or keep proposing them automatically, or drop suggestions entirely?
3. **Changing a planned idea.** Should a plain-words message be the main way (my
   recommendation), with editing the guide's text kept as a secondary option?
4. **Live side panel.** The page runs no scripts today, as a safety choice. A tiny script served
   by the app itself, nothing from the internet, would let the bars and "Now" update by
   themselves without reloading the page and wiping what you're typing. Allow it (my
   recommendation), or keep zero scripts and reload?
5. **Windows notifications** when something needs you: yes or no?
6. **Gemini plan review:** keep as a small toggle (my recommendation) or remove it?

---

## 9. How I would build it

In four parts. Each part works on its own and is tested before the next. Old addresses keep
working (they redirect), and no file on disk changes format.

1. **The frame.** *Done 2026-12-07 (SPEC.md 5.7).*
   - the side panel with live budget, Now and Pause
   - Settings (budget, about you, help) and Activity
   - Home reduced to Needs you, Next up and New idea
2. **The three stages.** *Done 2026-12-07 in look 4 (SPEC.md 5.7, `design\DESIGN.md`).* The
   Ideas, In development and Projects tabs, plus one page per item with its tabs and conversation.
   These replace the Ideas, Proposals and Work pages.
3. **The message box.** *Not built yet.* One box with stage buttons. Plain-words changes for
   planned ideas (the runner change in 7.1). Idea messages, editing and removing ideas.
   - Built ahead of it on 2026-12-09: a message box on an approved idea's Conversation tab. It
     still uses the guide discussion (Send, Agree, Close), not the wish flow of 3C.
4. **The rest.** *Not built yet, except as noted.*
   - Projects with Register and Open in VS Code (Open in VS Code is done)
   - the Suggestions shelf
   - cost per idea (done: the idea's page and Activity)
   - notifications, if you want them
   - a last pass over every word on the page

---

## 10. Proposed: fixes and changes for every project (your request of 2026-12-07)

**Not decided and not built.** This adds to the plan above; it doesn't replace it. Your words:

> "I will of course test or rather use the app and tell you whenever there is a mistake so maybe
> the idea thinkerer actually needs this revisions thing for all projects. Yes I want to use idea
> thinkerer not just for projects we built but to track every project I put on there and add or
> change stuff from there as well."

### What's there today
- An idea about a project goes the whole way: proposal, approval, plan, guide book, steps, and a
  patch at the end. That's right for a new feature, but far too heavy for "the Picks page crashes
  when a title has no poster".
- An approved idea has a message box (2026-12-09), but only until it's finished. A finished app or
  one of your own projects has nowhere to send a problem or a wish.
- Since 2026-12-10, build steps run inside Ubuntu's sandbox, so a fix can come with a test that
  shows the problem and then passes.

### What's missing: the loop after "done"
You use a project, notice a problem or want a change, and say so in one line. The thinkerer does it
and hands it back for your OK. It works the same for apps it built (Watch Companion) and for your
own code (Building_Acc, piano-practice, gramirli, council, order66).

### How it would work
1. **A page for every project** (from the Projects tab), like an idea's page: its conversation,
   open requests, finished changes, audits, rules, and Open in VS Code. A finished app's idea page
   and its project page become one page.
2. **A request is a message on that page,** in plain words, in Turkish or English, with files such
   as a screenshot. Claude answers first with "What I understood:", what it would change, and the
   size:
   - **Small** (about one build step): it goes straight into the build queue as a request, with no
     proposal or plan.
   - **Bigger:** it becomes an idea about this project and takes the normal path, with your notes
     already in it.
   - **Unclear:** one short question, with the possible readings as buttons.
3. **Doing it:** a request runs like a build step, in a fresh copy of the project, inside Ubuntu's
   sandbox under the project's rules. It reads the project's audits first instead of the whole code
   (that's where a run's cost goes), writes a test that shows the problem, fixes it, and runs the
   tests. Several small requests on one project are done together, so the project is read once.
4. **Handing it back:** you see what changed and what was tested, and you choose Take or Discard.
5. **Privacy:** a strict project (Building_Acc) gets the same, with its data rules and the copy
   check. It never gets the open internet, and its requests never go to Gemini.

### Decisions I need from you
1. **How a change comes back.**
   - *Recommended:* **a branch in the project** (for example `thinkerer/picks-poster-crash`). You
     see the diff in VS Code and merge it with one click. Nothing in your working files changes
     until you do. This means runs may add a branch to your repos; today they may only write
     `.claude_audits\`.
   - Or **a patch file** you apply, as today.
   - Or **committed straight to the project**, which you can undo with a revert.
2. **Small requests skip the proposal.** *Recommended:* yes, when Claude estimates one build step
   or less (about 5% of a 5-hour window). Anything bigger asks you first.
3. **Start without asking?** *Recommended:* a clear, small request starts by itself after the
   "What I understood:" answer, and you can discard the result. The alternative is that each one
   waits for a Go click.
4. **Where requests go in the queue.** *Recommended:* problem reports right after revisions, ahead
   of approved builds, because a bug blocks you now. Change requests come after approved builds.

### Where it fits
It needs Register (part 4) and the message box with "What I understood:" (part 3), so I'd build it
together with parts 3 and 4. Your coming update on how outlines and features are organized may
change parts of this; it will be folded in before anything is built.

---

## 11. For the big update: how runs handle problems (your request of 2026-12-10)
You asked whether builds can solve problems the way an interactive chat does, with the MATLAB
licence hunt and the "check usage even while paused" call as examples. Inside a project they
mostly can: build steps run tests, fix what fails, work around what can't run, try up to two other
approaches and then ask. They can't follow a problem outside their folder (no admin rights, no
Windows, no web search), they know only what's written down, and they have about 45 minutes. You
asked for these two additions, to be folded into your big update on how outlines and features
are organized:

1. **"Calls I made" in every step report.**
   - Today a run reports a judgment call only when it changes the brief. A call like "check usage
     even while paused" would show up nowhere.
   - Each step report gets a short section listing the calls the run made on its own: what it
     chose, the other option, and why. "None" is a valid answer.
   - The calls appear in the idea's conversation, each with a way to reverse it. A reversal goes
     the guide-change route: Claude says what it understood, argues if it disagrees, and the plan
     changes after your Agree.
2. **"Investigate this with Claude" for problems outside a run's reach.**
   - When a run is blocked by something outside its folder (a licence, system setup, hardware, an
     account, a tool that won't run in the sandbox), its question gets a second button next to the
     answer box.
   - The button prepares a chat for an interactive session like this one, which can do what the
     run can't. The chat comes with:
     - the run's notes, the errors it hit and the approaches it tried (`alt-*\WHY.md`)
     - the step's brief and the idea's rules
     - where the work is
   - You don't have to explain the problem from scratch.
   - When the chat has solved or decided it, its answer goes back as the reply to the run's
     question, and the build continues.
   - Open question for the update: how the chat is opened (a `vscode://` link to a prepared
     prompt, a file to paste, or a new Claude Code session started by the runner).
