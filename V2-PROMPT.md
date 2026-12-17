# Build the idea thinkerer v2, from scratch

You are one of two builders. **Claude** (Claude Code) plans, writes the briefs and builds. **Gemini**
(Antigravity) checks every plan and brief Claude writes, and Claude checks anything Gemini writes:
the other model always checks, never the writer's own (the user's decision of 2026-12-16; a model
checking itself shares its blind spots). Read this whole file before doing anything, then follow
the part for your role.

## 1. What you are building

The idea thinkerer is a personal app that spends Claude's and Gemini's unused quota on the user's
ideas: it turns an idea into a proposal, plans and builds it in a sandbox once approved, keeps the
user's own projects audited and mapped, and runs changes and requests on them. v1 works and is in
daily use: `C:\Projects\_claude\runner\` (about 21,000 lines of Python, 35 test files, 50 prompts).

v2 is a **new codebase with the same purpose**, built from what v1 taught: the same behaviours the
user relies on, a cleaner shape, and the changes in section 4. Rebuild, don't port: read v1 to learn
what it does and why, then write v2 the way you would have if you had known all of it from the start.
Copy v1 code only where it is already the best answer, and say so in the step's report.

## 2. Where, and what must not break

- **v1 keeps running the whole time.** The user's builds, audits and quota use go on in v1 until v2
  passes section 8 and the user switches. Never change `C:\Projects\_claude\runner\`, `config.toml`
  or anything v1 reads, except to fix a v1 bug the user asks about.
- **Build in a git worktree** of the same repository on a branch `v2`, at `C:\Projects\idea-thinkerer-v2\`
  (`git worktree add`). Never check out another branch in `C:\Projects\_claude\`: v1 runs from it.
- **Live data is read-only to v2 until the switch:** `ideas\`, `projects\`, `lab\`, `copies\`,
  `state\`, `projects.toml`. v2 develops and tests against a copy (`v2-data\` in the worktree,
  git-ignored), made by a script you write in the first steps and can rerun.
- `C:\Projects\_claude\PAUSE` pauses v1's runs. Leave it as the user set it.

## 3. Read first, in this order

1. `CLAUDE.md` (the project's rules), then `README.md`.
2. `PRODUCT.md`: what the app must do and how the user sees it (section 3 the requirements, 4 one
   page and one conversation per idea, 5 the layout, 10 the map, 11 the app's own copy).
3. `SPEC.md`: how v1 does everything. It is the behaviour reference; where it and the code
   disagree, the code and its tests win, and you note the difference.
4. `NEXT-PLAN.md`: what was built after v1, and **section 9**, the user's list for v2. Also section
   3.3 (languages) and section 6 (Gemini as a second player, the trial in 6.12).
5. `design\DESIGN.md` (the look the user picked), and `design\map-looks\` and `design\home-looks\`.
6. `ideas\about-me.md` (the user; its **Taste** section is how they like things to look and feel)
   and `ideas\app-principles.md` (what every app follows; v2 follows it too).
7. `.claude_audits\AUDIT_INDEX.md` and the audits of the units you are about to replace.
8. `runner\tests\`: the catalogue of behaviours. Each test that encodes something the user asked
   for (most docstrings say who asked and when) is a behaviour v2 keeps unless section 4 changes it.

Never read: `.mat` and `.gcf` files, and anything a project's `never_read` or `extra_deny` names
(Building_Acc's sensor data must not be shared: a rule from the user's professor).

## 4. What v2 changes

From `NEXT-PLAN.md` section 9 and the user's notes of 2026-12-16. The first item shapes the rest. The user
asks to be asked about any further change that would help them: list such ideas in the guide's "Before you
approve", each with what it costs.

1. **One page per app.** Today an app can have three pages: the idea it was built from, its project
   page, and each later piece of work on it ("A new look for Watch Companion" has a page of its own;
   the user: "it should stay connected to the main page"). In v2 an app has one page, its project
   page, with the work being done on it (plan, guide book, look, progress, conversation) shown
   there, and its history. A new idea has an idea page until it becomes an app.
2. **One app's files in its own folder.** Everything that concerns only one app lives under
   `projects\<name>\`: its proposals, its work folders (today `lab\<slug>\`), its looks, its map,
   audits notes and requests. `ideas\` keeps what is shared: the inbox, new-app proposals until they
   become an app, `about-me.md`, `app-principles.md`, `learned.md`, the taste notes.
3. **Looks one at a time.** Pickers show one look, or one screen of it, at a time, bigger but not
   full screen, with a way to step through; not a wall to scroll. Each look keeps its box for what
   the user likes or doesn't, and several can be ticked to combine.
4. **Smaller pieces.** v1's `webui.py` is 7,000 lines and `idle_runner.py` 3,200. v2 has modules a
   run can read whole: the engine (scheduling, quota, runs), each flow (proposal, build, look,
   project change, request, audits, map), storage, and the pages. Decide the languages per area
   (NEXT-PLAN 3.3: the engine stays Python; the pages may move to TypeScript in the browser, where
   the map and Home's looks already are) and put the choice in front of the user.
5. **A phone side that catches up with the computer** (NEXT-PLAN 9.6) as a building block any app's
   plan can use: the phone records what the user does somewhere both can reach, the computer catches
   up when it wakes (`app-principles.md` item 3). v2 provides it to the apps it builds; Watch
   Companion is the first to need it.
6. **Simpler, even if it drops things.** The user (2026-12-16): "you can drop some stuff. I couldn't find
   anything to drop while doing that survey but I still find the app to be all over the place." Their
   survey of 12-14 kept all 59 features; that was feature by feature. Now judge the whole: in the
   inventory, propose what to drop, merge or hide, by how often the user really uses it (`state\runs.json`,
   the decisions in `state\`, what their pages show) and by how much it adds to what they must read or
   decide. Fewer pages, fewer buttons, one place for each thing. The user still says yes to each drop.
7. **Your messages are answered right away, but only to confirm or ask.** The user doesn't want to wait
   for the hourly window, or to ask Claude Code what is going on. When they write on an idea's or app's
   page (a wish, a reply, a request, a change) and there is quota under the limits, a short answer runs at
   once, skipping "the last hour of the window" and the 15-minute check: **a confirmation** (what Claude
   understood, and what will happen and when) **or a question** about what is unclear. Nothing is changed
   or built by it: the work itself waits for the next idle session, as agreed (the user, 2026-12-17: "that
   way it won't disturb the workflow we agreed on"). **Unless the user says directly** that they want it
   done without waiting for the next idle session; then the work runs at once too. The limits (wrap-up,
   the week's pace, Gemini's limits) still hold, and the page says plainly when and why an answer waits.
   **Resuming lets you choose** (the user, 2026-12-17): "Resume" offers both "run now" (the queue starts
   at once, within the limits) and "wait for the usual time" (the last hour of the window), saying when
   that is.
8. **What it is doing, per app.** Each app's (and idea's) page shows what runs on it right now and what
   ran on it last, with what came of each: the same as Settings' activity and recent runs, but only this
   app's. "Right now" and "last done" are the first thing on the page when something is running or just
   finished.
9. **One "Needs you" that misses nothing.** Every decision, question, approval and pick waiting for the user,
   from every idea and every app, in one list, built from one place in the code that each flow reports to
   (not a list of special cases, as v1's grew: on 2026-12-17 it missed a question on Watch Companion's
   request and a folder to add to gramirli's audits). Each entry says what is asked and opens the place to
   answer it; the most urgent first.
10. **Settled now, no longer patched:** messages in time order in every conversation; a finished app
   taken home leaves "Needs you"; a look note that asks for a function adds a function step; no
   check by the writer's own model. v1 has fixes for each; v2 is shaped so they can't recur.

Open for the user to decide (put each in the spec's "Before you approve", with your recommendation):
the map's look (four are on trial in v1; the user has their own ideas: PRODUCT.md 10.9), the idea
thinkerer as a project of its own (NEXT-PLAN 7), and the local model as a third player (NEXT-PLAN 6.11).

## 5. What v2 keeps (behaviour, not code)

Each has its section in `SPEC.md`; keep the user-facing behaviour, improve the inside freely.

- **Quota:** Claude's runs start only in the last hour of a 5-hour window, stop at the wrap-up limit,
  follow the weekly pace line, wait while the user is active and respect night hours; Gemini has the
  same kinds of limits on its own quota; "Do it now" and "keep going" (SPEC 4).
- **Players per job:** Claude or Gemini per kind of work, privacy first (a strict project never goes
  to Gemini), the other side checks (SPEC 5.7, NEXT-PLAN 6).
- **The path of an idea:** inbox, proposal, approval, what it becomes (page, .exe or .apk), plan,
  plan check, guide book (**nothing is built before the user approves it**), briefs, brief checks,
  steps in Ubuntu's sandbox (Sonnet, a retry on Opus), "try the app", three looks drawn with every
  screen, the pick (with opinions, combinable), the design, its approval, Look steps, the final
  check by the other side, the final fix, the report, take it home (SPEC 5.2, 5.3, 5.11, 6).
- **The user's projects:** registered in `projects.toml`; the app works on **its own copy** and never
  writes in the user's folders until "Update my folder"; audits that keep up; a map per project;
  small requests and bigger changes from the project's page; a new look drawn, never described
  (SPEC 5.4, 5.8, 5.9).
- **Learning about the user:** `learned.md` from their decisions, the Taste section from their picks,
  `app-principles.md` in every run's rules (SPEC 5.5, 5.3).
- **Attachments, the manual of an app, the conversation per idea, the cost tracker, Home's looks,
  day and night, the dial and the week column** (SPEC 5.6, 5.10, 5.7, `design\DESIGN.md`).
- **Safety:** the sandbox and permission gate, deny rules, never-read lists, Order 66 (kills every
  agent, in WSL too), runs that never ask questions, wrap-up on quota, and recovery after a crash or
  a shutdown (SPEC 6, 7).
- **Data formats:** v2 reads v1's files (proposals, `item.json`, `PROGRESS.md`, `PLAN.md`, briefs,
  `CHANGE.md`, `MAP.md`, `.map\`, `design.json`, `pick.json`, `taste.json`, `runs.json`, settings)
  through one migration step, so nothing the user made is lost.

## 6. How the work goes (gates are the user's)

Every `v2\...` file below is in the worktree, `C:\Projects\idea-thinkerer-v2\v2\`.

1. **Inventory** (Claude). `v2\FEATURES.md`: every behaviour of v1 from SPEC, NEXT-PLAN and the tests,
   one line each with where it lives and the test that pins it, marked keep, change (section 4) or
   drop (with why). Nothing is dropped without the user's yes.
2. **Spec and plan** (Claude). `v2\SPEC.md` (the v2 design: modules, data layout, pages, the
   migration, the languages) and `v2\PLAN.md` (steps of at most about 10% of a 5-hour window each,
   grouped for briefs, each with its tests and a definition of done; the migration and a
   side-by-side run last). Plus `v2\GUIDE.md` for the user: what changes for them, with pictures of
   the new pages (they judge from pictures, never descriptions), and "Before you approve".
3. **Check** (Gemini) of the inventory, spec and plan, as in section 7. Then **the user approves the
   guide**. No v2 code is written before that.
4. **Briefs** (Claude), one per group of steps, then **checked** (Gemini) before the group starts.
5. **Steps** (Claude Sonnet; a failed step retries on Opus). Each step: its tests first, then the
   code, all of v2's tests green, a short report (`v2\steps\NN-report.md`), one commit on `v2`.
6. **The looks** of v2's pages last, as for any app: the user tries v2's functions on the data copy,
   then picks from three drawn looks (or keeps `design\DESIGN.md`).
7. **Side by side:** v2 runs on a fresh data copy next to v1 for at least a day of real decisions,
   without starting any run of its own (dry runs only), and its decisions are compared with v1's.
8. **The switch** is the user's: migrate the live data once, start v2, keep v1's folder as it was
   for a week so going back is one step.

## 7. For the checker

You read a plan, spec or brief the other model wrote, before anything is built from it. Find what
would make the build go wrong: errors (wrong facts, paths, names, formats), gaps (something section
4 or 5 needs that nothing builds; a decision left open that later work depends on; a case nobody
handles, especially migration of real data and recovery after a crash), contradictions with v1's
tested behaviour, and security holes (hostile input, paths, secrets, what reaches the network).
Fix them in the file itself, keep its format, and add at the end:

```markdown
## Checked by <model> (<date>)
- <each change, one line: what was wrong, and what it says now>
```

Don't restyle or re-plan what is fine. Write `- Nothing to change.` if it holds.

## 8. Done means

- Every "keep" line in `v2\FEATURES.md` has a v2 test that passes, and every "change" is built.
- The migration turns a copy of the live data into v2's layout and back to the same facts (a test
  compares them), and v2 shows every idea, app, plan, conversation and look the user has today.
- A day side by side: v2's decisions match v1's, or differ only where section 4 says they should.
- No v2 module is longer than a run can read whole (about 1,500 lines), and the user has approved
  the guide, the looks and the switch.

## 9. Rules for both builders

- **Decide, don't ask:** make the reasonable choice, say it in the report. Only the user's own
  decisions go to them (section 4's open points, anything dropped, approvals), and then together,
  each with your recommendation.
- **The user's data stays private.** No user name, email address or `C:\Users\<name>` path in any
  file of the repository; it is public (`github.com/BilgisayarBilgisayar/idea-thinkerer`). `ideas\`,
  `projects\`, `state\` and `projects.toml` are never committed. Scan every diff before a commit.
- **Commits** use the repository's own identity and end with the builder's co-author line. Claude
  pushes after the scan; **Gemini never pushes**, and its commits carry `Agent: Antigravity` so
  Claude reviews them first. Never rewrite history.
- **Tests run headless and cost no quota;** read only their failures.
- Don't run v1's self-update (NEXT-PLAN 7) for real, and don't start v1 runs by hand.
- Write in English, in plain words: the user's own vocabulary for what they see, better names than
  their casual words for code and files.
