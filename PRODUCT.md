# Idea thinkerer: what it is, and how its interface should work

Agreed with you on 2026-12-07; it is the plan for the redesign. Parts 1 and 2 are built (section 9,
and `SPEC.md` 5.7 describes them); parts 3 and 4 are not built yet. Section 10, agreed on 2026-12-11,
adds a map of each project's parts, audits that keep up while an app is built, and a page for every
project. It takes in part 3 and some of part 4. Its first four parts, audits during builds, the
map to look at, changing the map (with the wishes of part 3), and the guide book and the proposal
around the map, were built the same day; the rest is not built yet.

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
  - Editing the guide's text yourself is no longer offered on the page. *(All of this was built on
    2026-12-11 with section 10, part 3: the same run answers a wish and a change on the map.)*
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
  project's row, not among your ideas. (As built, 2026-12-11: you decide it on the project's
  Audits tab.)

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

1. **Wishes in plain words for planned work.** Your message starts the change run instead of a
   diff of the guide's text. That run applies a straightforward change itself (map, guide book and
   plan) and asks you first only in the cases listed in 3C. *Built 2026-12-11 with section 10,
   part 3.*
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
3. **The message box.** *Partly built.* One box with stage buttons. Plain-words changes for
   planned ideas (the runner change in 7.1). Idea messages, editing and removing ideas.
   - Built on 2026-12-09: a message box on an approved idea's Conversation tab.
   - *Built 2026-12-11* with part 3 of section 10: the wish flow of 3C in that box. The change run
     answers a wish and a change on the map alike; its options are buttons, with Reply, "Drop my
     change" and Undo.
   - Not built yet: the box with stage buttons, messages on an idea before its proposal, editing
     and removing ideas.
4. **The rest.** *Not built yet, except as noted.*
   - Projects with Register and Open in VS Code (done: Register was built on 2026-12-11 with part 5
     of section 10, along with a page for every project).
   - the Suggestions shelf
   - cost per idea (done: the idea's page and Activity)
   - notifications, if you want them
   - a last pass over every word on the page

---

## 10. The map: a project's parts, audits that keep up, and every project (agreed 2026-12-11)

**Agreed with you on 2026-12-11. Parts 1 to 6 are built; part 7, the look of the map, is not built yet (10.9).** It grew from a friend's way of organizing big
projects and from three projects on GitHub (archify, visual-explainer and Understand-Anything),
used as ideas only: nothing of theirs is installed or run. It replaces the two proposals that were
here, fixes and changes for every project (now 10.6) and how runs handle problems (now 10.7), with
your decisions on both. `SPEC.md` 5.8 has the design.

### 10.1 What you asked for
- **One map per project.** An idea being built, a finished app and your own code each get one.
  Projects never share a map: Watch Companion's has nothing to do with Building_Acc.
- **The map is made of parts:** the big, mostly separate pieces of a project, like Downloads, Advice
  and Stremio in Watch Companion. They overlap a little, as in a Venn diagram, but each is big
  enough to stand on its own.
- **Parts hold parts,** as deep as needed. Opening a part takes you inside it, so you can travel
  through the whole project.
- **Connections can mean anything,** and can carry a short note that roughly says how two parts
  connect.
- **Claude draws the first map,** because it knows the project best. You play with it and fix the
  nuances.
- **When you save, Claude reads what changed,** works out what you meant and how it touches the
  other parts, and answers "What I understood:". Then the plan and the guide book change, the way
  3C works for a wish.
- **Steps keep their order,** because they are designed to follow each other. The map shows how far
  each part has come and what's left.
- **A change reshapes the parts it touches** (your correction of 2026-12-11). You describe a change
  or a new idea in plain words, for example how the app connects to the internet, and you never
  name parts. Finding every part it touches is the app's job; one idea often touches several. Those
  parts change, along with every step they concern, or all the steps if the change concerns them
  all. It never waits for the build to finish. An idea about a project you already have works the
  same way on that project's map. A new part appears only for something new.
- **What changed is kept in a short list** beside the map, the "revisions" you had in mind. You'll
  rarely need it, because old versions aren't what matters.
- **The map is the readable face of the proposal and the guide book,** which today are text walls
  you don't read in detail.
- **Audits are kept current while an app is built,** so each run goes straight to the code it needs:
  when it draws the map, reads your change, or plans a step.
- **The look comes last,** for the map page too. You picture a calm "mind palace" with parts
  floating quietly; that waits for the look stage.

### 10.2 The map
```
 Watch Companion                                       [+ Part] [Connect] [Save] [Undo]
 ┌───────────────────┐   "Picks use your likes"   ┌───────────────────┐
 │ Advice            │───────────────────────────►│ Library + Stremio │
 │ Picks, Ask        │                            │ your films, synced│
 │ 6 of 6 steps      │                            │ 7 of 7 steps      │
 └───────────────────┘                            └─────────┬─────────┘
                                                            │ "what to look for"
 ┌───────────────────┐   "sends what to get"      ┌─────────▼─────────┐
 │ Downloads    ▸ 3  │◄───────────────────────────│ Finding versions  │
 │ 8 of 8 steps      │                            │ 4 of 4 steps      │
 └───────────────────┘                            └───────────────────┘
 ▸ 3: three parts inside. Open it to go in; the path at the top takes you back up.
```
This is only an example; the real map is Claude's to draw.

- **What you see when you click a part,** in a panel beside the map:
  - one line on what it is, and its section of the guide book
  - its steps and how many are done ("6 of 8 steps"), counted from the plan, never typed in
  - where its code is, and whether those audits are current
  - the calls runs made in it (10.7), and anything waiting for your decision
  - when it last changed, and why
- **Where the first map comes from:**
  - a proposal has a rough map: the top parts only, one line each
  - planning draws the full map, and every step names the part it builds
  - a project you already have gets its map drawn from its audits
- **Steps that belong to no part** (setting up, handing over) count for the project as a whole.

### 10.3 Changing things on the map
1. You drag parts, add new ones, connect them, write notes, or put a part inside another. Then you
   press Save.
2. **Moving boxes around changes nothing else** and costs nothing.
3. For anything else, the runner compares the map with the last version for free and lists what
   changed: a part added, renamed or moved inside another, a new connection, a note.
4. **One Claude run answers.** It starts with "What I understood:", then says how the change touches
   the other parts and what it costs. Then it follows 3C:
   - **Straightforward:** it updates the map, the plan and the guide book itself, and says what it
     did. Undo reverses it.
   - **It asks you first only if** the change would redo finished steps or cost more than about 10%
     of a week, or if it sees a better way. Its options come as buttons.
   - **If your change can be read two ways,** it asks one short question with the readings as
     buttons.
5. **A change goes as far as it needs to.** Claude finds every part it touches; you never have to
   name one. It reshapes those parts: what they do, what's inside them, how they connect. It rewrites every unfinished step it concerns, across as many parts
   as that takes, up to all of them. Finished steps are never changed; reworking them comes as new
   steps in the parts they rework, as today. A new part is added only for something new.
6. **It doesn't wait.** The answer comes before the next build step, and building goes on with the
   changed plan. A change never waits for the build to finish.
7. **"What changed"** is a short list beside the map: each change with its date, "What I
   understood:", and the parts and steps it touched. It's made from the answers already kept, so it
   costs nothing, and no run reads it.

*As built on 2026-12-11 (plain until part 7):* the boxes sit in a grid, so there is nothing to drag
yet. You add a part with "+ Part" under the map; you change, move, remove or connect a part from
its panel; or you edit the whole map as text. Your edits wait as a draft, listed in words at the top
("Your changes, not saved yet"), until you press Save or Discard. A part's panel also says when it
last changed and why.

**The same run answers a wish you write** in the message box. So it is also the wish flow of 3C
(part 3 of section 9), and the two are built together. It replaces today's guide-change discussion
(Send, Agree, Close), which took two runs. One run should cost about what one of those did (about
6% of a 5-hour window); it will be measured.

### 10.4 The proposal and the guide book, around the map
- **A proposal's page opens with its rough map,** a short summary, and **"Before you decide"**: the
  few points most likely to change your mind. The full text is one click away.
- **The guide book splits** into one short general page (what you'll have, where it runs, setting it
  up, your data, what to do when something breaks) and one section per part, which opens when you
  click the part.
- **The general page starts with "Before you approve":** the 3–5 points that would surprise you
  most, like "there is no phone app". Nothing important can hide inside a box.
- **Approving the guide book approves the map** with it.

*As built on 2026-12-11 (plain until part 7):* the Guide book tab shows "Before you approve" first,
then the general page, then "Part by part", each part folded with a way to it on the map. Clicking
a part on the map shows its section under "In the guide book". If you have unsaved map edits, or a
change still waiting for Claude's answer, Approve waits until that is settled, since the answer can
change the guide book. A proposal waiting for you opens on its Proposal tab: the rough map as boxes
and lines, "What it is", "Before you decide", then the whole proposal folded and your decision. Until
the plan draws the full map, the Map tab shows the rough one. Guide books and proposals written
before this show whole, as they always did. When the map of an item planned before maps is drawn,
its guide book is arranged around that map in the same run, without changing what it says.

### 10.5 Audits that keep up
**Why it matters (your point of 2026-12-11):** the map's biggest advantage is that runs can reach
the programs and scripts they need when something changes or is being built. Today an app being
built has no audits at all. Audits exist only for registered projects, and audit work came 5th in
the queue and never once ran. Each brief reads the code from scratch instead, and that reading is
most of a brief's cost. A brief's "Read first" section is a rough, one-off audit.

**During a build:**
- **A new app's folders get audits from the first step.** Your friend's rule decides which folders:
  each folder gets one, and a folder inside it gets its own once it has two modules and about 300
  lines. Nothing stops to ask you.
- **Each step updates the audits of the folders it changed,** since it already has that code in
  hand. After each step the runner checks, for free, that none is out of date, and the next run
  catches up a stale one.
- **Briefs read the audits** of their part's folders first, then only the files their steps change.
- **A second check before the hand-over** reads the code again and confirms what the audits say.
  Each audit then carries two marks: when it was last updated, and when it was last checked against
  the code.
- **The audits go along with the app** to `C:\Projects\<name>`, and its `CLAUDE.md` tells every chat
  there to read them first.
- **Work on a copy of your project** starts with that project's audits.

**Your projects:**
- **Audit work moves up the queue,** right after your own proposals and before builds.
  piano-practice, gramirli and Watch Companion then get their folder proposals for you to approve.
- **The second check runs in idle time,** on the audit checked longest ago.
- **A folder that has grown enough for its own audit** is suggested on the project's page and added
  when you agree.
- **The "Codebase audits" note in `CLAUDE.md`** goes to council and order66 now. Neither has a
  `CLAUDE.md`, so each gets a new one holding just that note. From then on every project gets the
  note when its audits are set up, and handed-over apps get it in their `CLAUDE.md`.
- **The "code map for briefs"** you approved in principle on 2026-12-06 is dropped. Audits do that
  job, and each fact lives in one place.

### 10.6 Every project gets a page (was the proposed section 10)
Your words of 2026-12-07: "I want to use idea thinkerer not just for projects we built but to track
every project I put on there and add or change stuff from there as well."

- **A page for every project,** from the Projects tab, like an idea's page. It has the map, the
  conversation, open requests, finished changes, audits, rules, and Open in VS Code. A finished
  app's idea page and its project page become one page.
- **A request is a message** on that page, in plain words, in Turkish or English, with files such as
  a screenshot. It can also be a change you make on the map. Claude answers first with "What I
  understood:", the parts it touches, what it would change, and how big it is. The parts it touches
  change on the map, as in 10.3:
  - **Small** (about one build step or less, about 5% of a 5-hour window): it starts by itself, with
    no proposal and no plan. You can discard the result.
  - **Bigger:** Claude's answer is a short proposal (what, cost, risks) with **Approve** and **Not
    now**. Once approved, it takes the normal path as an idea about this project, with your notes
    already in it.
  - **Unclear:** one short question, with the readings as buttons.
- **Doing it:** a request runs like a build step, in a fresh copy of the project, inside Ubuntu's
  sandbox under the project's rules. It reads the project's audits first, writes a test that shows
  the problem, fixes it and runs the tests. Several small requests on one project are done
  together, so the project is read once.
- **Coming back: a branch in your project,** named `thinkerer/<part>`. The runner makes it without
  touching your working files. You look at it in VS Code and merge it when you like; Discard deletes
  it. This also replaces the patch file for bigger ideas about a project.
- **Queue order** (your correction of 2026-12-11): requests don't wait. Problem reports and change
  requests alike are answered right after proposal revisions, and small ones are done ahead of
  builds. A bigger one, once you approve it, joins your approved work in the order you set.
- **Privacy:** a strict project (Building_Acc) gets the same, with its data rules and the copy check.
  It never gets the open internet, and its requests never go to Gemini.
- **Register** (part 4 of section 9) becomes part of this: once an app runs, one click makes it a
  project.

*As built on 2026-12-11 (plain until part 7):*
- **The page.** "Open its page" on the Projects page leads to a project's page. It has five tabs:
  - **Conversation:** your messages and Claude's answers.
  - **Map:** you change it as on an idea's.
  - **Requests:** the branches to look at, what's still to do, and what couldn't be done.
  - **Audits:** with the folders that have grown.
  - **Rules.**
- **Answers.** Claude answers your message in the next idle run:
  - **Small:** it waits on the Requests tab as a request.
  - **Bigger:** a short proposal with Approve and Not now. Approve turns it into approved work about
    the project, with the conversation as its notes and your files with it.
  - **Unclear:** a question with buttons.
- **The request run.** It takes up to four small requests at once and comes back as one branch,
  `thinkerer/<part>`. Each request has its report and says whether it was tested.
- **Merging.** The page notices by itself when you merge a branch or delete it. Discard deletes the
  branch for you, but never one you've checked out or added commits to. A request that fails twice
  waits with the reason and Try again.
- **Ideas about a project** come back the same way, and their map changes go into the project's map
  when you merge. Where you and the idea changed the same thing, yours stays and the page says so.
- **Register** is one button on a finished app's page. Afterwards the app's idea page opens its
  project page, which starts with how the app was built.
- **"Draw the map again" was left out.** A project's map is changed on its Map tab. A fresh drawing
  would give the parts new ids, which waiting requests and ideas about the project rely on.

### 10.7 When runs make their own calls or get stuck (was section 11)
You asked on 2026-12-10 whether builds can solve problems the way an interactive chat does. Inside a
project they mostly can: they run tests, fix what fails, and try up to two other approaches before
asking. They can't follow a problem outside their folder (no admin rights, no Windows, no web
search), they know only what's written down, and they have about 45 minutes. Two additions:

1. **"Calls I made" in every step report.**
   - It lists the calls the run made on its own: what it chose, the other option, and why. "None" is
     a valid answer.
   - Today a run reports a judgment call only when it changes the brief. A call like "check usage
     even while paused" would show up nowhere.
   - The calls show on their part's panel and in the conversation, each with "Reverse this".
     Reversing one goes through the same run as a change on the map (3C).
2. **"Investigate this with Claude"** for problems outside a run's reach: a licence, system setup,
   hardware, an account, or a tool that won't run in the sandbox.
   - A blocked run's question gets a second button next to the answer box.
   - The runner writes a prepared note in the work folder (`INVESTIGATE.md`). It holds the run's
     notes, the errors it hit, the approaches it tried (`alt-*\WHY.md`), the step's brief, the
     idea's rules, its part of the map with the audits, and where the work is.
   - The page shows "Open in VS Code" and one line to paste, as taking a result does today. You
     don't have to explain the problem from scratch.
   - When the chat has solved or decided it, it writes its answer next to the note. The page offers
     that answer as your reply to the run's question, and your click sends it.

*As built on 2026-12-11 (plain until part 7):*
- **Calls in the conversation.** After the steps built, the conversation says "Step 05 made 2 calls on
  its own:" and lists them: what it chose, instead of what, and why.
- **Calls on the map.** A part's panel lists the calls its steps made, under "Calls made here".
- **Reversing a call.** "Reverse this" sends the call to Claude as a change: "it chose X instead of Y,
  because Z; I'd rather have Y". Claude answers it like any change, and the call then shows when you
  asked.
- **Requests too.** Request reports on a project's page list their calls as well. There you reverse
  one by discarding the branch or writing to Claude.
- **Investigate.** When a run gets stuck, a card next to your answer box says what to do: open the
  item's folder in VS Code and paste the line it shows. The runner's note tells the chat what the run
  knew, including, for a private project, not to read its data. Once the chat writes its answer,
  your answer box is filled with it, for you to check and send.

### 10.8 The page
- **A Map tab** next to Conversation, Proposal, Guide book, Progress and Files. While an idea is
  still a proposal, it shows the rough map.
- **On the map:**
  - click a part to see its panel
  - open a part to go inside it; the path at the top takes you back up
  - **+ Part**, **Connect**, notes on parts and connections, **Save** and **Undo**
- **Drawn by a small script the app serves itself,** like the side panel's. Nothing comes from the
  internet.
- **Plain first.** Once it works and you've used it, you get three looks to pick from, then the
  design, the same way an app does.

### 10.9 How it's built
Seven parts. Each works on its own and is tested before the next.

1. **Audits during builds.** Built on 2026-12-11, not yet tried on a real build.
   - audits in the lab, kept by every step and checked by the runner
   - briefs that read them
   - the second check before the hand-over
   - the new queue order
   - the `CLAUDE.md` notes for council and order66
2. **The map, to look at.** Built on 2026-12-11, not yet tried on a real run.
   - the map file
   - planning draws it and names each step's part
   - a map drawn for projects you already have
   - the Map tab, with travel inside parts and progress per part
3. **Changing the map.** Built on 2026-12-11, not yet tried on a real run.
   - editing the map on its tab, saving and discarding
   - the free comparison, and the run that answers (it replaced the guide discussion)
   - wishes in the message box (part 3 of section 9), with options as buttons, Drop and Undo
   - "What changed", and when each part last changed
   - briefs noting where each part's code is
4. **The proposal and the guide book around the map.** Built on 2026-12-11, not yet tried on a real
   run.
   - the guide book: "Before you approve", the general page, and a section for each part, which
     shows when you click the part
   - approving the guide book approves the map
   - an older guide book arranged around the map when its map is drawn
   - proposals with a rough map and "Before you decide", which the proposal's page opens with
5. **Every project.** Built on 2026-12-11, not yet tried on a real run.
   - a page for every project, with its message box, map, requests, audits and rules
   - small requests done by themselves and coming back as a branch; bigger ones as a short proposal
   - ideas about a project coming back as a branch, with their map merged into the project's
   - growing folders, and Register (from part 4 of section 9)
6. **"Calls I made", and "Investigate this with Claude".** Built on 2026-12-11, not yet tried on a
   real run.
   - the calls each step made on its own, in the conversation and on its part's panel, with "Reverse
     this"
   - the runner's note when a run gets stuck, the card that leads to a chat in VS Code, and that
     chat's answer offered as yours
7. **The look of the map.**

**First real test:** piano-practice. It gets its audits and its map. Today's "Improve my piano
practice" work (1 of 19 steps built) then goes onto that map: its steps reshape the parts they
change, and new parts appear only for what it adds. Then comes Watch Companion's map, where everything is built and
you can play freely. Idle runs stay paused until you give the go. *Changed by you the same day:*
the first runs come before part 7; they led to section 11.

### 10.10 Your decisions (2026-12-11)
All fifteen as recommended:
1. On the page, the tab is **Map** and its pieces are **parts**.
2. Proposals get a rough map, and a proposal's page opens with it.
3. The guide book splits into a section per part, plus a short general page with "Before you
   approve".
4. Each step updates the audits of the folders it changed, and the runner checks after each step.
5. Which folders get audits in a new app is decided by rule (two modules and about 300 lines). For
   your own projects you still approve the folders.
6. A second check against the code runs before each hand-over, and in idle time for your projects.
   It adds a "last checked" mark to the audit tool in `~\.audit`, which your `/audit-update` uses
   too.
7. Audit work moves up, right after your proposals and before builds.
8. The "Codebase audits" note in `CLAUDE.md` goes to council and order66 now, and to every project
   when its audits are set up.
9. The code map for briefs is dropped.
10. Changes come back to your projects as a branch, `thinkerer/<part>`.
11. Small requests skip the proposal and start by themselves; bigger ones get a short proposal with
    Approve and Not now.
12. Problem reports come right after revisions and ahead of builds. *Changed by you the same day:*
    change requests don't wait either. A change reshapes the parts it touches, which Claude finds
    without you naming them, and every step it concerns, up to all of them, and the build goes on with the changed plan. A separate part is
    only for something new. What changed is kept in a short list beside the map.
13. Investigate: a prepared note, "Open in VS Code", and a line to paste.
14. It's built in the seven parts of 10.9, in that order.
15. The first test is on piano-practice, then Watch Companion.

**Left out on purpose:**
- The Suggestions shelf, notifications and the last pass over the wording stay in part 4 of
  section 9.
- Your friend's memory pruning is for my own notes about this project, not for the thinkerer. I can
  offer it separately.

## 11. The app works on its own copy (your decisions of 2026-12-11; plan approved the same day, with the open points as recommended)

### 11.1 What you asked for
After the first real runs you saw the piano work in two places: piano-practice under Projects, with
the new audits and map, and "Piano Practice Studio, next version" under In development, with
neither. Your words: you shouldn't see your old files in this app. The whole idea is to improve or
build the app from a copy without touching the original files. The old files belong inside the
project instead of in a separate place, and the app copies the originals, works on the copies, and
leaves the originals in their folder.

Your answers the same day:
1. When an improved version is finished, it goes to a **new folder**, as Watch Companion did.
2. This applies to **all the projects you wrote yourself**: piano-practice, Building_Acc, council,
   order66 and gramirli.
3. Later versions go into **that same folder, after your OK**.
4. What the app already put in your folders **moves to the app**.

### 11.2 What changes for you
- **One page per app.** A project and the work on it are one page. For piano, that page has the
  Conversation, Map, Audits, Requests and Rules tabs. While an idea is being built for it, the page
  also has that idea's Proposal, Guide book, Progress and Files. In development and Projects both
  lead to that page. The original folder doesn't appear anywhere as a project of its own.
- **The app's copy.** The app copies your folder into a folder of its own, and that copy is what it
  reads, audits, maps and changes. Your folder is only read, to refresh the copy with what you've
  committed there, before new work starts. Building_Acc's copy leaves out every file its privacy
  rules protect.
- **Nothing is written in your folder.** That means no audit folder, no git hooks, no "Codebase
  audits" note in its CLAUDE.md, and no branches. The app checks the copy's audits itself on every
  pass, so it doesn't need the hooks.
- **Handing it over.** When work is finished (an idea's build, or a batch of requests), the page
  shows what changed.
  - The first time, **Put it in a new folder** copies the result to a new folder under
    `C:\Projects`, with a short CLAUDE.md as Watch Companion got. The final report suggests the
    folder's name, and you can change it before you press.
  - From then on, that folder is the project's folder. The page points to it, the copy is
    refreshed from it, and later versions go into it when you press **Update my folder**. That is a
    git commit there, so the old version stays in git, and files git ignores (a database, your
    config) are left alone. If you have changes there you haven't committed, it asks you to commit
    them first.
  - Your original folder stays as the old version.
- **Apps built here** (Watch Companion) work the same way: their folder already came from the app,
  so later versions update it after your OK.

### 11.3 What moves, and what stays
- **Moves to the app:** the audits the app wrote in piano-practice (today) and in council and order66
  (12-10). They become the copies' audits, so nothing is written twice. Then the audit folders, the
  two git hooks and the uncommitted "Codebase audits" notes in CLAUDE.md are removed from those
  three folders. You see the list before anything is removed.
- **Stays, because you set it up yourself before the app existed:** Building_Acc's audits (from
  11-29), its hooks and the note in its committed CLAUDE.md. The app's copy starts from a copy of
  those audits. The app stops refreshing the ones in your folder; `/audit-update` in a chat there
  still does.
- **`_claude` stays as it is:** it is the app itself, and its audits serve our chats about it.
- **Watch Companion's audit units** (waiting on its Audits tab) are written on the app's copy once
  you approve them.
- **The piano build** starts from piano-practice's audits. This also mends the one-time fault of
  2026-12-11: its copy was made a minute before piano-practice had audits, so it had empty audit
  settings.

### 11.4 What it replaces
- **D1** (audit runs write in your repo's `.claude_audits\`): audits now live on the app's copy.
- **D3 and part 5's branches** (work comes back as a `thinkerer/<part>` branch you merge): replaced
  by Put it in a new folder and Update my folder.
- **10.10 item 8** (the "Codebase audits" note in your projects' CLAUDE.md): only folders the app
  hands over get it.

### 11.5 How it's built
1. **The copy.** The app makes a copy of each registered project when you register it, and now for
   the five projects you wrote yourself and for Watch Companion. It refreshes each copy before new
   work. Every run that reads or changes a project uses the copy: audit setup, refresh and second
   check, the map, your messages, requests, idea builds (each cloned from the copy) and proposals.
2. **Moving what's there,** as in 11.3, with the list shown first.
3. **One page per app.** The project page carries the idea's tabs, and In development, Projects and
   the idea's old address lead there.
4. **Handing over:** Put it in a new folder and Update my folder replace the branches. The project's
   folder moves to the new one.
5. **The documents and the tests.**

After that come the piano runs (step 02, then its map), then Watch Companion's audits and map,
then part 7 of the map (its look).

### 11.6 Open points, with my recommendation
1. **A project you still edit by hand** (Building_Acc, gramirli): its first finished change from the
   app goes to a new folder, as decided. From then on you'd work in that folder; otherwise your
   folder and the app's copy drift apart. The page says this before you press. *Recommended: yes,
   as decided.*
2. **Building_Acc's own audits stay in your folder** (11.3). *Recommended: yes.*
3. **`_claude` stays as it is** (11.3). *Recommended: yes.*

### 11.7 As built (2026-12-11)
Parts 1, 3, 4 and 5 are built, as above; `SPEC.md` 5.9 has the details. Some things you'll notice:
- **The copies** are in `C:\Projects\_claude\copies\`, one folder per project. Every idle pass that
  isn't paused makes a missing one and brings each up to what you've committed in your folder. If
  your new commits and the app's waiting work change the same lines, the copy stays as it was and
  the project's page says so.
- **Finished work** is on the project's Requests tab. Each piece shows what it was and the files it
  changes, with **Leave it out**. Below them is the button: **Put it in a new folder** (with the
  suggested folder, `<your folder>-2`, which you can change) or **Update my folder**.
- **While an idea is built on a project,** the project's page shows "Being built now" and has the
  idea's tabs as well as its own. The Projects page shows "being built: <name>" on the project, and
  the idea's old address leads there. When it's finished, the page is the project's again: how it
  was built opens its conversation, and its report and steps are one click away.
- **Part 2** (moving what the app put in your folders) is done by hand with you: the copies take
  the audits first, then you see the list, and only then is it removed.
