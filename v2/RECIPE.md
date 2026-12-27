# The build recipe

**Version 1.5 (2026-12-26), in effect from group G6; version 1.6 (five rules, section 21) from G6 too; Gemini checked the first four with G6's brief on 2026-12-27.** The user approved version 1.0 on 2026-12-19, after
Gemini's check and Claude's review. Version 1.1 added the first two checks that section 11 made from the catch
log. Version 1.2 adds the process log and the rules that came out of building G3 (section 18); Gemini checked it
and the user approved it on 2026-12-21, with one change (18.1). Version 1.3 adds real checks, fixed report sections and
what to do when a model changes (section 19); the user approved its parts and Gemini checked them on 2026-12-25.
Section 17 lists every change. Each brief names the version it follows (4.2).

Lines marked **New** were new in this recipe. Since 2026-12-19 they are in SPEC.md (5.4, 5.5, 5.11),
PLAN.md (the steps that build them) and FEATURES.md (E39–E64, E67–E70), and V2-PROMPT and PLAN point here for the
process (14.6). Everything else restates what is already agreed, with the place it was agreed.

This is how an idea becomes a working app: who does what, in what order, what each step must pass,
and what happens when something goes wrong. It is **one recipe for two uses**:

- **Now:** how Claude, Gemini and the user build v2 itself, by hand, session by session.
- **In the app:** how v2 builds every app the user approves, on its own, as runs.

The two are kept the same on purpose. Anything learned while building v2 changes this file, and so
changes how v2 builds apps (as the group check, E38, did). Section 12 says where the two differ.

How the app looks, its pages and its features can change freely. This recipe changes only as
section 13 says.

---

## 1. Principles

Each rule below follows from one of these.

1. **Nothing is built before the user approves the guide book.** (V2-PROMPT 5, 6.3)
2. **The writer never checks its own work.** The checker is always the other model family, because
   a model checking itself shares its blind spots. (E19, the user, 2026-12-16)
3. **A check that costs no tokens comes first.** Whatever a program can check (tests, types, sizes,
   private data) is checked by a program, at every step. Models judge only what programs can't.
   (the user, 2026-12-18)
4. **Containing is not judging.** The sandbox stops a run from doing harm, but says nothing about
   whether the work is right. Both are needed.
5. **The builder doesn't grade its own homework alone.** Some of each step's tests are written by
   someone other than its builder. (**New**, section 6)
6. **Never take a run's word for it.** Whatever a run says it did ("all tests pass"), the conductor
   checks for itself before anything is kept. (**New**, 5.2)
7. **Silence in a brief is written down.** Every choice a builder makes because the brief didn't
   settle it goes in the step's report, where the group check reads it first. (G1-brief rules, E38)
8. **Ask the user once, early, and rarely after.** Every decision that is the user's is gathered
   into the guide book. During the build, the builder decides, writes the call down, and goes on.
   (**New**, section 3; V2-PROMPT 9's "decide, don't ask", for every app)
9. **Small steps, one commit each.** A step is at most about 10% of a 5-hour window, and the work
   is never left half-committed. (PLAN "How each step goes")
10. **The recipe changes because of evidence.** Every mistake found is logged with what caught it.
    Mistakes that repeat become mechanical checks. (**New**, sections 10 and 11)

---

## 2. Who does what

### 2.1 Roles

The roles are the same whichever family fills them.

| Role | Who | Writes | Never |
|---|---|---|---|
| **The user** | the user | decisions, approvals, picks, changes to this recipe | – |
| **Planner** | the strong model of the family chosen for the job (2.2) | plan, guide book, briefs, acceptance tests, plan changes | builds steps |
| **Builder** | the fast model of the group's family; its strong model on a retry (R035, G011) | one step: its tests, its code, its report | changes the brief, the spec, the acceptance tests or a gate (5.3) |
| **Checker** | the strong model of the other family (E19) | findings, and fixes inside a plan, brief or pre-build acceptance tests it checks | changes app code |
| **Fixer** | **New:** the strong model of the family that built the work (today the final fix is always Claude: 14.3) | fixes with tests, or "not a problem, because ..." | fixes without a test |
| **The gates** | programs (section 5) | pass or fail | – |
| **Conductor** | now: a Claude Code session; in the app: the runner | runs the gates, commits, keeps the catch log | skips a gate, or takes a run's word for it |

Models in each family (G009, R035, R036, G035, K004):

| | Claude | Gemini |
|---|---|---|
| **Strong model:** plans, briefs, checks, fixes, retries | Opus | Neon |
| **Fast model:** steps, reports | Sonnet | Hydrogen |

The model names live in the config, not here. A new model changes the config, not this recipe.

**New:** no planning, checking, fixing or conducting is done on low effort.

### 2.2 Which family writes (the user's question, 2026-12-19)

**This is already in v2** (players, G003–G009). Each writing job (proposal — which absorbs `form`,
3.1 — plan, guide, brief, step, change, map, report) has its own choice:

- **Claude** or **Gemini**.
- **low:** Gemini when Claude's week is at its pace line, or its 5-hour window is at the wrap-up
  point. Otherwise Claude. (G007)
- **balanced:** whichever family is further below its own pace line. (G004)

The default is Claude for every job (G003). **Agreed (14.1):** "low" becomes the default for every
writing job. Then Gemini writes when Claude is short, Claude checks it, and the other way round.

**New:** rules that keep mixed families safe.

- **A group is built by one family.** The family is chosen by the step job's choice when the
  group's first step starts, and kept for the whole group. Retries stay in that family (G011); only
  the unstuck opinion comes from the other family (G018). So "the other family" is always clear for
  the group check.
- The planner's family is chosen the same way, for each plan or brief run. The brief check is done
  by the other family from the brief's writer. The group check is done by the other family from the
  group's builder. For the final check of a mixed-family build, the checker is the other family from
  the last group's builder (earlier groups were already checked by their opposite family), and the
  final fix runs on the other family from the final checker.
- A check whose family is held by a short wait (a 5-hour limit or spend zone) waits for it (SPEC
  5.5). When its family's **weekly** quota is spent, the check is skipped and **owed** (7.5), so
  neither family freezes a build for days. It never moves to the writer's own family (E19).

### 2.3 Strict apps get checks too (the user, 2026-12-19)

The user's point: whatever is private is kept from every model alike, so Gemini sees nothing that
Claude doesn't. v2 bears this out:

- A strict app's data files are left out of its copy (X035, X047), and the strict copy check (S033)
  runs before Gemini runs as well as Claude runs.
- Never-read files and deny rules hold for Gemini runs exactly as for Claude runs (R019, X040).
- Secrets stay out of plain-folder copies (X048), untracked `.env` files are not cloned by git, and
  the privacy scan catches key-like secrets in tracked files (5.1).

**New, replacing G032's skip:** the other family checks a strict app's plan, briefs and code like
any other app's.

- Building a strict app stays on Claude, unless its "Let Gemini work on it too" is on (X037, E36).
- **Separate check switch on About** (distinct from "Let Gemini work on it too", which covers
  building): for a **new** strict app, the guide book asks (3.2; "on" stands there already, unless the
  app is strict because of another app's data; SPEC 5.5), and until the answer nothing goes to the other family; for an **existing** registered strict app (which has no new-app guide book),
  checks start **off** until the user turns them on.

One difference remains: who receives the code, Anthropic or Google, each under its own terms. Where
a rule (a professor's, a university's) covers the code itself and not only the data, the app's
checks stay off (skipped, not owed, and noted in the report).

---

## 3. The user's inputs (New)

The aim is to go from the idea to the finished app in as few visits as possible, and never make the
user wait on something they didn't need to decide.

### 3.1 Where the build waits for the user

| Today | Agreed (14.2) |
|---|---|
| 1. Approve the proposal | 1. Approve the proposal, **with what you get** (a page, a Windows program, an Android app) already picked by the planner and adjustable on the approval card |
| 2. Pick what you get (B067–B070) | merged into 1 |
| 3. Approve the guide book | 2. Approve the guide book, which asks **everything else up front** (3.2) |
| 4. Try the app (L016's "try") | 3. Try the app |
| 5. Pick the look | 4. Pick the look, drawn after the app is tried: **the design comes last** |
| 6. Approve the design | 5. Approve the design |
| 7. Take it home | 6. Take it home |

Six visits instead of seven. The look stays last, after the user has tried the app (the user,
2026-12-19: they don't mind the visits).

### 3.2 What the guide book asks, so nothing is asked later

Each of these is decided before the build starts, in "Before you approve":

- the language, its checker, and any tool that has to be installed (E37);
- the packages the app uses, by name;
- the internet while building (none, packages only, or open) and why;
- what the finished app may reach: files, the network, the phone's permissions;
- any keys or passwords the app needs, and where they will be kept. Never in the code, the
  history, a prompt or a log;
- for an app whose data the models may not read: **a made-up sample with the same shape as the real
  data**. The user gives it once, or the planner writes one from the user's description and the user
  confirms it. Without it, the code is built blind to the real files;
- whether the other family checks it (2.3);
- the estimate, and the point at which the build stops to ask (4.6).

### 3.3 What may stop the build for the user

Only these. Each goes into Needs you, saying what is asked and where to answer it (E15):

1. A decision only the user can make, which the guide book didn't settle:
   - spending money;
   - privacy;
   - installing a tool;
   - deleting or changing the user's data;
   - a feature the guide didn't promise;
   - anything that can't be undone.
2. A plan change that breaks a promise of the guide book (4.5).
3. The build has used twice its estimate (4.6).
4. A step still failing after its tries and the second opinion (4.4).
5. A build environment that has been broken for a day (4.4).

Everything else, the builder decides, writes down as a call, and goes on. The user sees every call
in the conversation and can reverse it (C029).

---

## 4. The stages

Each stage has an owner, a result, a gate that must pass, and what happens when it fails. A stage
starts only when the one before it has passed its gate.

### 4.1 From idea to approved plan

**1. Proposal**
- **Owner:** Planner.
- **Result:** the proposal (and, **New**, what you get: 3.1).
- **Gate:** **the user approves it.**
- **If it fails:** rejected, or changed and asked again.

**2. Plan**
- **Owner:** Planner.
- **Result:** `PLAN.md`, with:
  - the steps (each at most about 10%), their groups and the map;
  - the **language line and its reason** (E37);
  - **New:** the language's checker, **the test command**, the packages, the internet need and the
    app's reach;
  - **New:** **the promise list** (6.4).
- **Gate:** a plan without its language line is sent back (step 42). **New:** so is one without its
  test command or its promise list, or with a step whose needs no earlier step makes (21.2).
- **If it fails:** the tries policy (4.4).

**3. Plan check**
- **Owner:** Checker.
- **Result:** fixes, and a `## Checked by` section.
- **Gate:** the check added a `## Checked by` section.
- **If it fails:** the tries policy. A check that can't run is owed (7.5).

**4. Guide book**
- **Owner:** Planner.
- **Result:** `GUIDE.md`, made from the promise list. Its "Before you approve" asks everything in
  3.2.
- **Gate:** **the user approves it.**
- **If it fails:** changed and asked again. **Nothing is built before this.**

Looks and the design follow SPEC 5.4 and 8.3, and their timing is covered in 3.1. Look steps are
built group by group, as in 4.2.

### 4.2 Each group of steps

A group is the steps that share one brief. Groups are built one at a time.

**a. Group check (E38),** from the second group on
- **Owner:** Checker.
- **What it reads:**
  - every commit since the last group check, whoever made it: builders, fixers or the conductor;
  - the step reports, the builders' calls first;
  - the brief the group was built from;
  - the catch log (section 10).
- **Result:** findings (7.1).
- **If it can't run:** it is owed (7.5).

**b. Group fix**
- **Owner:** Fixer.
- **When:** when the group check found a must or should (nits alone don't start a run, 7.1).
- **Result:** every must and should finding answered (7.3).
- **Gate:** the gates (section 5).

**c. Fix check (New)**
- **Owner:** Checker.
- **When:** only when the group check found a must (7.3).
- **Gate:** the checker accepts, or 7.4 settles it.

**d. Brief**
- **Owner:** Planner.
- **Result:** `Gn-brief.md`. For each step: what it pins, what to read, signatures, rules, tests and
  when it is done. **New:** the silent questions answered (section 8), and the acceptance tests
  (section 6).
- **Gate:** it follows PLAN and SPEC. Where it disagrees with them, SPEC wins and the brief says so.

**e. Brief check**
- **Owner:** Checker.
- **Result:** fixes and `## Checked by`. **New:** the acceptance tests and the silent questions are
  checked too; if the checker edits the brief's signatures or rules (or finds a bug in an acceptance
  test), it updates the group's pre-build acceptance tests alongside the brief so the two stay in
  sync.
- **Gate:** the check added a `## Checked by` section, and existing gates still pass; the conductor
  then seals `MANIFEST.json` and adds the acceptance tests to the protected list before step 1
  starts (6.3).
- **If it can't run:** it is owed (7.5).

**f. Steps,** one at a time: section 4.3.

**When a group has no group check:**
- The first group has nothing before it to check.
- The last group's group check is the final check (4.7).
- Work with only one group has no group check at all (E38).

**New:** each brief names the version of this recipe it follows. A change to the recipe applies
from the next group, never in the middle of one.

### 4.3 One step

1. **Read** what the brief names, and only that. v1 and the user's folders are never written to, and
   never-read / deny-listed files are never read (X040, X047).
2. **Tests first,** then code. Each test names the FEATURES lines (or, for an app, the promise IDs)
   it pins, first in its docstring.
3. **Acceptance tests** (**New**) are already in place, written by the planner. The builder may not
   change them (6.3).
4. **Green.**
   - The builder runs every gate (section 5). Tests that use threads or file times repeat inside the
     test itself so one gate run stresses them (5.2).
   - **New:** then the conductor runs every gate again itself (5.2), including running the step's
     own acceptance tests with zero skips (6.3).
5. **Report** (`NN-report.md`, or the step's report in the app):
   - what was built;
   - which v1 code was reused, and why;
   - **every call the brief didn't settle**;
   - anything left undone;
   - every failure caught before green (18.4g);
   - **New:** the versions of the tools and packages it used (when commands ran).
6. **Commit.**
   - Now: the diff is scanned for private data, committed as one commit ending with the co-author
     line, and pushed by the conductor. Gemini never pushes.
   - In the app: one commit in the work folder's own git repo (`work\<id>\app\` or `work\<id>\repo\`,
     not `copies\<name>\`, which receives finished work only at hand-over: 4.8, P011). Nothing is
     pushed.
   - History is never rewritten.

Nothing is committed while a gate fails.

### 4.4 When a run fails

**What counts as a try** (the one tries policy, E21): a run that finished without doing its job, or
that crashed.

**What doesn't count:**
- a stop by quota, wrap-up, PAUSE or the user;
- a lost connection (18.4b) or a lost run;
- a gate that fails in code the step didn't touch (18.4a);
- a copy that didn't start;
- a skipped check;
- **New:** a run whose environment didn't work: the sandbox, Ubuntu, the emulator or a package host
  (when the step uses one) didn't start or didn't answer. The conductor checks the environment
  before the run (B010 already reports the emulator's start), and a failed check means the run
  doesn't start. If the environment fails for a day (24 hours), it goes to Needs you, saying what
  failed.

**A step:**
1. The first try is the family's fast model.
2. The second starts fresh, on its strong model (R035, R042, G011).
3. Then the other family gives its unstuck opinion, once (G018, G029).
4. Then one fresh retry runs on the building family's strong model with that opinion (G018).
5. If that fails too, the step waits for the user in Needs you.

**New: a retry starts clean.**
- The failed try's tracked and untracked changes (excluding ignored build caches and venvs, B032)
  are saved in the work folder (`.tries\NN-try<k>.patch`, protected from builders and git-ignored),
  together with the gate output that failed.
- The work repo (`work\<id>\app\` or `work\<id>\repo\`) goes back to the last commit and non-ignored
  untracked files are removed (keeping `.venv`, `.build-env` and `.build-cache`), so a retry never
  builds on a half-done mess. Any tick in `PROGRESS.md` from the failed try is reverted too.
- Both the retry's prompt and the unstuck run's prompt name the saved patch(es) and gate output, so
  they can see what failed.
- A run cut short by quota or wrap-up didn't fail, so its work stays, as today.

**BLOCKED** (N004) is only for the reasons in 3.3. A builder that believes an acceptance test is
wrong ends BLOCKED for the planner, not the user (6.3).

**Any other run:**
- **A check or build-audit run** that fails twice falls through and does not block the build, and
  what went unchecked is named at the top of the report (G031, B022, B024, 4.7).
- **Any other run** (plan, brief, guide, fix with an open must, report): after two failed tries it
  is no longer planned, and Needs you says so.

### 4.5 When the plan must change (New)

A group check, an unstuck opinion or a wrong acceptance test can show that the plan itself is wrong.
Then:

1. The planner changes the plan for the steps not yet built. Finished steps are never touched
   (S038). Any already-written brief or unbuilt acceptance tests for the changed steps are set aside
   and rebuilt.
2. The other family checks the change, as it would a brief.
3. The change waits for the user (3.3) if it:
   - breaks a promise of the guide book;
   - adds a tool, a package, a key/password or an internet need;
   - changes the language, or widens what the finished app may reach (files, network, phone
     permissions: 3.2);
   - or raises the estimate by more than half.

   Otherwise it goes ahead, and shows in the conversation as a call the user can reverse.

### 4.6 Cost (New)

Builds use quota that would otherwise go unused, but a build gone wrong could still spend weeks of
it.

- The plan's estimate is recorded in 5-hour-window %, next to the runs' costs kept for each item
  (E20, P026). Both families' window % count toward it (so Gemini runs with 0 Claude cost can't
  bypass the cap).
- **A build that has used twice its estimate stops for the user's yes** (3.3). Saying yes sets the
  next stop (by default the next doubling), so a runaway build can never spend unchecked after one
  yes.
- **A step that has used three times its estimate,** or has been cut short by wrap-up three times,
  goes back to the planner to be split once (4.5). If splitting fails, or a split step still hits
  the limit, it goes to Needs you.

### 4.7 After the last step

1. **Owed checks** are made first (7.5).
2. **Audits** are caught up, with their second check (B024).
3. **The promise check** (**New**, 6.4) must pass.
4. **Final check** (B020–B022; **New:** for every finished build, including multi-step work on an
   existing app, unless checks are off under 2.3 / `Second opinion: none`): light for an app under 6
   steps with no internet, full otherwise. Run by the other family from the last group's builder
   (2.2).
5. **Final fix** by the Fixer — the other family from the final checker (14.3, 2.2) — when the final
   check found a must or should.
6. **Fix check** (7.3), when the final check found a must.
7. **Report.** **New:** anything left unchecked is named at the top: any owed check that was never
   made, any plan/brief/group/fix/final check that failed twice and fell through (G031, B022), any
   unread part of a partial check (7.2), or checks turned off by the user (2.3).

### 4.8 Hand-over

Each work item is built in its own work repo (`work\<id>\app\` or `work\<id>\repo\`, cloned from
`copies\<name>\` for existing apps: P010), then handed over into `copies\<name>\` as one commit
after the final report (P011, E04). The user's folder is never touched by a run:
- **"Update my folder"** is the only thing that writes into an existing folder of the user's, and
  it refuses while tracked files have uncommitted changes (P022).
- **"Put it in a new folder"** creates a new folder for a new app, never over an existing one
  (B056, E04).
- **A refresh that conflicts** with the user's changes is refused, and the copy is left clean
  (P016).
- **"Leave it out"** takes a result back.

### 4.9 Changes and requests on an app that exists (New)

Most work on the user's own projects comes as changes and requests, not new builds. Today only new
apps get a final check (B020). So:

- **A change that adds steps** is built like a group: a brief, its check, the steps, then a check of
  the change by the other family (and Fixer + Fix check if it finds a must or should, 7.3–7.4)
  before it is offered for the user's folder.
- **A request run** (one batch of waiting requests, P012) passes the app's configured gates, run by
  the conductor. The other family then checks its diff (with Fixer + Fix check on must/should,
  7.3–7.4), before the result is offered.
  - A request run whose whole batch is under about 20 changed lines, with green gates and nothing
    touching data, privacy, the network, money, file deletion/paths, keys/auth or gate/config files
    (verified mechanically; if unsure, run the check), may skip the check. The skip is recorded.
  - The catch log will show whether 20 is right.
- **An app with no tests:** its results say so, and its check is never skipped.

---

## 5. The gates: checks that cost no tokens

### 5.1 What they are

**Building v2 (now).** All of these run with `python -m unittest discover -s v2\tests`, and all must
pass:

| Gate | What it stops |
|---|---|
| The unit tests of every step so far | a behaviour that broke |
| The acceptance tests of every built step (**New**, section 6) | a step that misread its brief |
| `test_types`: `mypy --strict` over `v2\thinkerer\` | mistakes in the shape of the code |
| `test_sizes`: no file over 1,500 lines | modules too big for a run to read whole |
| `test_privacy`: no user name, email address, user folder path or deny-listed word | private data in a public repository |
| `test_features`: report mode, strict at the end (V2-PROMPT 8) | a promised behaviour that no test names |
| `OnlyFilesWrites`: only `store\files.py` writes files | writes that skip atomic saves, locks and line endings |
| `test_clocks`: a file's `st_mtime` is compared only with `time.time()` (version 1.1, from the catch log) | an injected clock judging real file times |
| `journal_gate` and `SaysIfPrivate` (21.3), `test_plan_order` (21.2) | a write that "Take it back" would wipe out; a notification that names something private; a step planned before what it needs |
| From G10 on: `tsc --strict` and `node --test` in Ubuntu | the same, for the pages (SPEC 2, 12) |

Before every commit, the conductor also scans the diff for private data.

**Apps v2 builds (New).** Each app's first step sets these up, and the plan check makes sure they
are planned:

| Gate | What it stops |
|---|---|
| The app's tests (the plan's test command) | a behaviour that broke |
| Its acceptance tests and the promise check (6.4) | a misread brief, or a promise never built |
| Its language's strictest free checker, where installed in the sandbox: `mypy --strict` (Python), `tsc --strict` (TypeScript), the compiler with warnings as errors (Rust, Kotlin), `checkcode` (MATLAB; skipped and noted when MATLAB isn't in the sandbox) | mistakes in the shape of the code |
| The privacy scan, the same as v2's, plus strings that look like keys | nothing: it notes private data or secrets for the report (21.5) |
| It starts: a page answers on its port; an Android app installs and starts on the emulator (B008's commands); a Windows program builds, and its tests run in Ubuntu (B060) | an app that passes its tests but won't run |
| Its reach: an Android app declares no permission outside the plan's list | an app that asks for more than it should |

A checker that isn't installed yet waits for the user's yes (E37), asked in the guide book (3.2).

### 5.2 The conductor runs them itself (New)

After every builder or fixer run, the conductor runs every gate itself, with no model involved. First it makes
sure the run left no process behind (18.4d), and no active gate may skip in its run (18.4e, 18.4f).
In the app it runs them in the sandbox **with the internet off** (only `localhost`, for the
emulator and `adb`); now, the conductor session runs them on the PC. A run that says "all green" when it isn't is a failed try.

- **Now:** the conductor session runs the full suite before each commit. This has been done since
  step 04's slip.
- **In the app:** the runner runs the plan's test command and the other gates in Ubuntu after each
  step, before it commits. The runner ticks the step in `PROGRESS.md` (or reverts any tick the step
  wrote) only after its own gates pass. Today the runner relies on the step's own report (R051,
  R052, B054).
- **A gate is run once, never again until it passes.** A test that fails and then passes with no
  change is logged as a must for the group fix. Tests that use threads or file times are made to
  repeat inside the test itself, so the conductor never has to run them twice.

### 5.3 Nobody weakens a gate (New)

**Gate files are out of reach** of builders and fixers:
- the checker's settings (`mypy.ini`, tsconfig's strict options, build/test runner scripts like
  `build.sh`, and strict tool/test sections in project manifests — or the conductor passes strict
  flags and the plan's test command directly);
- the meta tests;
- the acceptance tests and their manifest;
- the privacy deny list;
- the test command.

One exception (since the guards were trimmed on 2026-12-27; 21.5): in an app, a later step may change a setting of its checker or tests, for a package
without types, say, when a comment beside the change says why. Each change needs a comment of its own.

How that is enforced:
- **In the app:** these files are on the step runs' protected list (S032).
- **Now:** the conductor refuses any step commit that touches them.
- **Changing them:** changing a gate is a change to this recipe (section 13). Changing an acceptance
  test is a brief fix (6.3).

**The test count never drops.** The conductor records how many **passed (non-skipped)** tests ran
after each step. Fewer than before fails the step, unless its brief removes those tests by name.

**Nothing is silenced without a reason** (checked mechanically by a gate):
- no test is skipped without a reason written beside it;
- no type check is silenced without its error code and a reason (G2's rule for mypy, for every
  language).

---

## 6. Acceptance tests and the promise list (New)

### 6.1 Why

A builder writes its code and its tests from the same understanding, so both share the same blind
spots. A test written by someone else catches the brief being misread.

### 6.2 Who writes and checks them

**Writing:** the planner writes them, along with the brief. For each step, it turns the step's "done
when" and its most important rules into a few tests.
- They test the behaviour, not the inside.
- They use only what the brief fixes: signatures, command lines, routes and file formats. So a
  sensible choice the builder makes inside a function can't break them.

**Checking:** the checker checks them along with the brief. Two families have agreed on them before
any code exists.

**Look steps** have no acceptance tests of their looks. Their gate is that every screen of the
design renders (in the runner's pictures). Whether it matches the design is for the final check and
the user to judge.

### 6.3 Where they live and how they are kept

| | Now | In the app |
|---|---|---|
| Where | `v2\tests\acceptance\test_stepNN.py` (unbuilt steps skip before importing so earlier steps stay green) | staged outside the compiled test source (e.g. `steps\acceptance\stepNN.*`) and activated by the conductor as each step starts, so unbuilt steps never break compilation in `tsc`, Rust or Kotlin |
| Committed with | the brief (updated if brief check changes the brief, 4.2e) | the brief run (and brief check if needed, 4.2e) |
| They run once | the step starts (run explicitly with 0 skips before commit, then in the full suite once `NN-report.md` exists) | the step starts (activated and run explicitly with 0 skips before the conductor ticks the box, then in the full suite) |
| Kept unchanged by | `MANIFEST.json` beside them, sealed after brief check (each file's hash and its step; a gate fails if a file and its hash differ), and the conductor's commit check (5.3) | `MANIFEST.json` sealed after brief check, and the step runs' protected list |

While earlier steps of the group are being built, later steps' acceptance tests stay inactive so
they cannot fail compilation or imports. A step isn't done until the conductor runs its acceptance
tests directly (with at least one test executed and zero skipped) and the full suite passes.

**When one is wrong:**
1. The builder stops, saying why: now, in its final message; in the app, BLOCKED for the planner
   (4.4).
2. If the planner agrees, it fixes the test in a commit of its own named as a brief fix; the other
   family checks the fix (as in 4.5) and the conductor updates `MANIFEST.json`. If the planner says
   the test is right, that counts as a failed try for the builder (4.4). At most one brief-fix round
   per step (18.4i says what counts as one; 18.4c, when its check runs); another disagreement goes to Needs you.
3. Any fixed test goes in the catch log (section 10).

### 6.4 The promise list

Each promise of the guide book ("What you'll have") becomes one line in the plan, with an ID, the
way v2's own behaviours are lines in FEATURES.md.

- Each acceptance test names the promise IDs it covers, first in its docstring.
- Before the final check, a gate checks that every promise is either covered by a passing acceptance
  test, or marked "judged by the user" (a look, a feel).

So a promise nobody built is found by a program, not by a model's reading. For v2 itself,
FEATURES.md is the promise list, and `test_features` turns strict at the end.

---

## 7. How checks work (New)

### 7.1 What a finding is

Every finding has a severity, a file and line:
- **must:** wrong behaviour, a broken promise, a crash, lost data, or a security or privacy hole
  (tagged `safety` when it concerns data, privacy, security or anything that can't be undone);
- **should:** something that will cost later, such as a missing test or a misleading name;
- **nit:** taste.

A must comes with its case: the input or state, and what goes wrong. From version 1.6 on, that case happens in ordinary use (21.4). Checkers don't restyle or
re-plan what works. Nits are listed, but never fixed in a run of their own.

**Where findings go.** A check of a plan, a brief or acceptance tests fixes what it finds in the file itself,
keeping its format. It then adds `## Checked by <model> (<date>)` at the end, with one line per change saying
what was wrong and what it says now, or `- Nothing to change.` A group check, final check or fix check writes
its findings in a file of its own (`v2\steps\Gn-check.md` now; the check's record in the app), and the fixer's
answers go at its end.

### 7.2 What a checker didn't read

If there is too much to read whole, the checker reads in this order:
1. the calls;
2. anything touching files, privacy, the network or money;
3. the rest.

Its findings end with what it didn't read. A check that read half is not recorded as a whole one:
one follow-up check reads only the unread files (never re-reading the same half in a loop), and
anything still unread is named at the top of the report as unchecked (4.7).

### 7.3 The fix, and the fix check

The fixer answers every must and should finding, in one of two ways:
- **fixed,** with a test that fails without the fix; or
- **"not a problem, because ..."**

When the check found a must, the checker reads the answers and the fix's diff once, in one short
run. It either accepts them, or insists on a must. (A fix check that can't run is owed under 7.5;
one that fails twice is named in the report under 4.7.)

### 7.4 When they still disagree

There is one round only. On a must the checker still insists on:

- **About safety** (tagged `safety`: data, privacy, security, anything that can't be undone): the
  safer choice wins. If the fixer hadn't applied it, one mandatory fix run applies it (or stops in
  Needs you if it fails), and the report says so.
- **Anything else:** the brief and the spec decide. Where they are unclear, the planner settles it
  in a brief fix, recorded as a call the user can reverse (and applied by the fixer if the planner
  sides with the checker).

The user is never asked to referee, unless the choice is one of those in 3.3.

### 7.5 Checks that couldn't run are owed

A check skipped because its family's **weekly** quota is spent (Gemini's week, G034, or Claude's
weekly ceiling when Gemini is writing under `low`, 2.2) doesn't hold up the build. (A 5-hour limit
is waited out, SPEC 5.5; checks turned off by the user in 2.3 are skipped, not owed.) An owed check:

- runs as soon as its family can, reading everything since the last check (any must/should findings
  go through Group fix and Fix check, 4.2b–c);
- if a plan check is owed when the guide book is written, the guide book notes that the plan hasn't
  been checked yet;
- the final check doesn't start while a check is owed, unless the family can't run for the rest of
  its week;
- a check that is never made is named at the top of the report (4.7).

---

## 8. The silent questions every brief answers (New)

The G2 builders made three to five choices per step that the brief didn't settle, and those choices
fell into a few kinds. Each step's section in a brief answers every question below that applies, or
says "n/a". The checker checks that none is missing.

1. **Broken input:**
   - What happens when a file is missing, empty or unreadable, or its JSON or TOML is broken?
   - A broken file is set aside, never overwritten (as `runs.json` and `settings.json` are).
   - A number read from a file may be NaN, Infinity, a bool or far out of range (Python's `json` reads `NaN`
     and `Infinity`). Which values are accepted, and what happens to the rest? (Added from the catch log, 11.)
2. **Outside input:** what does a text from the internet, a file the user attaches or another program's output do
   when it is huge, odd or holds instructions? For example, a 2 GB file, a name with `..` in it, or a page with a
   script. (What needs an attacker is a nit: 21.4.)
3. **Limits:** is each limit "less than" or "at most"? In which unit?
4. **Repeated calls:** does a second call with the same input replace, merge or refuse?
5. **At the same time:** which lock is held? What if two threads, two lanes or two devices do this
   at once?
6. **Time:**
   - The injected clock or the real one? File times and threads always use the real one.
   - What about time zones, daylight saving, or a phone that slept for a day?
7. **Windows:**
   - Line endings and BOMs are kept.
   - A delete or rename that Windows refuses for an instant is retried.
   - Paths may hold spaces and brackets; watch case-insensitive collisions, reserved names (`con`,
     `nul`, `prn`, `aux`, `com1`–`com9`, `lpt1`–`lpt9`), trailing dots/spaces, and symlinks/junctions.
8. **Text and language:**
   - Text compares and changes case the same way whatever the phone's language. On a phone set to
     Turkish, Java's plain `toLowerCase` turns `I` into `ı`.
   - Numbers and dates are shown the user's way but stored one fixed way. A spreadsheet saved in
     Turkish writes 3,5 for three and a half.
9. **Stored formats:**
   - Does this step change a file the app keeps? How are files from the older version read?
   - An update must never lose the user's data.
10. **Offline:** what happens without internet? What does the phone keep until the PC catches up
    (`app-principles.md`, item 3)?
11. **Failure:** what is left behind when it fails halfway? What does the user see?
12. **Packages:** which ones, why, from where, and at which pinned version?
13. **Keys and passwords:** where are they kept? Never in the code, the history, a prompt or a log.
14. **Privacy and reach:** can anything here reach the network, a log or a public repository? What
    may the finished app touch?

When the catch log shows a new kind of question twice, it is added here (section 11).

---

## 9. Hazards and their guards

Everything we could think of that might go wrong while v2 builds an app, and what stops it.
**Kept** means v2 already has the guard, as the IDs show. **New** points to this file.

### Runs and quota

| Hazard | Guard | |
|---|---|---|
| A run dies: power cut, crash, Order 66 | it is recorded at the next pass, and is not a failed try; a half-written brief or guide becomes a draft | Kept: S030, S034, S036, SPEC 5.8 |
| A run thinks forever | it is killed as a runaway | Kept: S029 |
| Quota runs out mid-run | wrap-up, then a kill; not a try | Kept: SPEC 5.8, E21 |
| A step never fits in one run | split after three times its estimate, or three cut-shorts | New: 4.6 |
| A build spends weeks of quota | it stops at twice its estimate | New: 4.6 |
| The environment is broken | checked before each run; not a try; Needs you after a day | New: 4.4 |
| Either family's week is spent | the check is skipped, then owed | Kept: G034; New: 2.2, 7.5 |

### Builders

| Hazard | Guard | |
|---|---|---|
| A run says green, but isn't | the conductor runs the gates itself, sandboxed with network off | New: 5.2 |
| A test passes only sometimes | it is never re-run until green; logged as a must | New: 5.2 |
| Tests get weakened, skipped or deleted | gate files out of reach, the test count, reasons beside skips | New: 5.3 |
| The brief is misread | acceptance tests by another writer; the group check | New: 6; E38 |
| The brief is silent | the silent questions; calls recorded, and reversible by the user | New: 8; Kept: C029 |
| A retry builds on a failed try's mess | retries start clean | New: 4.4 |
| A run writes outside its area | the protected list and the gate hook | Kept: S032, S037, S015 |
| A run changes a finished step | refused | Kept: S038 |
| A builder asks what it could decide | decide, and record the call | New: 3.3 |

### Plans and checks

| Hazard | Guard | |
|---|---|---|
| The plan is wrong | the plan check; the plan-change path | Kept: E19; New: 4.5 |
| A promise is never built | the promise list and its gate | New: 6.4 |
| A checker waves everything through | the catch log shows what later stages caught that it missed | New: 10 |
| Checker and fixer disagree | one round; the safer side wins on safety; otherwise the text decides | New: 7.4 |
| A checker can't read it all | it says what it didn't read | New: 7.2 |
| A check fails twice | it doesn't block, and the report says what went unchecked | Kept: G031, B022; New: 4.7 |
| Two families build in one group | one family per group | New: 2.2 |
| Changes and requests go unchecked | the gates, and a check of the diff | New: 4.9 |

### Security and privacy

| Hazard | Guard | |
|---|---|---|
| Private data in the copy | strict data is left out; the copy check refuses Claude and Gemini runs alike | Kept: X035, X047, S033; New: 2.3 |
| Secrets in the copy | left out of plain-folder copies; untracked files not cloned; privacy scan catches tracked keys | Kept: X048; New: 5.1 |
| Secrets in the app's code or history | asked for in the guide and kept outside; the privacy scan on every commit notes what it finds (21.5) | New: 3.2, 5.1 |
| A page or a package tells the builder what to do | what a run reads is data; the network rule | Kept: R001, X038, X041; see 14.4 |
| A bad or unplanned package | named in the plan and checked; builders may not install unplanned packages (needs a plan change waiting for the user), and gates check manifests against the plan | New: 3.2, 4.5, 8 |
| The finished app reaches too far | its reach is in the plan; Android permissions outside the plan fail the gate | New: 5.1 |
| A Gemini run without its sandbox | killed unless its log proves the sandbox | Kept: S012, S014 |

### The user's things

| Hazard | Guard | |
|---|---|---|
| The user's folder is overwritten | runs work in the work repo and hand over to the copy; "Update my folder" only by the user's press, refused with uncommitted tracked changes; conflicts refused | Kept: P013, P015, P016, P022 |
| A new app goes over an existing folder | never | Kept: B056 |
| The models may not read the real data | a made-up sample with the same shape | New: 3.2 |
| The user asks for a change mid-build | the change flow; finished steps are never touched | Kept: C-lines, S038 |
| The user is away | the build waits in Needs you, with one notification | Kept: E15, E32; see 14.5 |

### The recipe

| Hazard | Guard | |
|---|---|---|
| The recipe changes mid-build | the change applies from the next group | New: 4.2 |
| Lessons get lost | the catch log; findings become checks | New: 10, 11 |
| Process rules live in several places | this file becomes their one home | 14.6 |

---

## 10. The catch log (New)

Every mistake found is one line in `v2\steps\CATCHES.md` (in the app, one record per work item):

| Date | Step | What was wrong | Built by | Caught by | Cost to fix |
|---|---|---|---|---|---|

**Built by** is the family that built the step.

**Caught by** is one of these:
- unit test
- acceptance test
- type check
- privacy scan
- conductor's gate run
- builder
- plan check
- brief check
- group check
- fix check
- final check
- real check
- conductor
- the user
- in use

Every group check reads the log. Every 3 groups (after G5, G8, G11 and so on, and at v2's end), the conductor
sums it up for the user, together with the process log (18.2):
- which gates catch things, and which never do;
- what got through to the user, or into use;
- each family's record as builder and as checker.

That last item is the evidence for the "low" and "balanced" defaults (2.2). The whole summary is the
evidence for changing this recipe (section 13). The log is `v2\steps\CATCHES.md` (section 16).

---

## 11. Turning findings into checks (New)

When the same kind of finding appears twice in the catch log, then before the next group it becomes:

- a **gate** (a test or a scan, section 5), if a program can check it; or
- a **silent question** (section 8), if it is a choice a brief must make.

The change is recorded together with the catch-log lines that led to it. A finding that has become a
gate should never need a model to catch it again.

---

## 12. Now and in the app

| | Now (building v2) | In the app |
|---|---|---|
| Conductor | a Claude Code session, started by the user, not on low effort | the runner, in the quota the user leaves |
| Writing family | Claude, for every job (V2-PROMPT: Claude plans and builds) | per job: Claude, Gemini, low or balanced (2.2) |
| Checker | Gemini in Antigravity, started by the user with a prompt Claude gives; its commits carry `Agent: Antigravity`, and Claude reviews them before pushing | an agy or Claude run (E19) |
| Builder | a Sonnet subagent, one at a time (never many at once) | a step run in Ubuntu's sandbox |
| Gates run by | the conductor, before each commit | the runner, after each step (5.2) |
| Acceptance tests kept by | the hash gate and the commit check | the protected list |
| After each step | the conductor also reads the step's report. **This is extra:** the app has no general review between steps, and the catch log shows whether it catches anything the group check would miss | a mechanical check of the report's sections, and strong-model settlement of any `safety` doubt (19.2); no general review between steps |
| Commits | the `v2` branch, pushed after the scan and after reviewing other agents' commits (18.4h) | the work folder's repo (`work\<id>\app\` or `repo\`), handed over to `copies\<name>\` as one commit at the end; never pushed |

---

## 13. Changing the recipe

1. Only the user approves a change. The change, its date and its reason go in section 17.
2. The other family checks a change before it takes effect, as with a brief.
3. The same change goes into SPEC.md, PLAN.md and FEATURES.md in the same commit, so the app
   follows it too.
4. A change takes effect from the next group of each build in progress (4.2).
5. A change should rest on the catch log, or on a gap found in this file. Not on taste.

---

## 14. The user's answers (2026-12-19)

The user answered each point. All but 14.2 follow the recommendation; 14.2 keeps the design last.

### 14.1 "low" as the default for writing jobs

**Agreed.** Gemini writes when Claude is short, and Claude checks it. Nothing changes while Claude
has quota.

### 14.2 Fewer visits (3.1)

**Agreed in part.** The proposal comes with what you get already picked. The looks are still drawn
after the user has tried the app, and the design is still approved on its own: "design should come
last". Six visits instead of seven.

### 14.3 The final fix by the family that built the app

Today the final fix is always Claude's (SPEC 5.5).

**Agreed:** the building family makes it (specifically, the other family from the final checker on a
mixed-family build: 2.2, 4.7). It knows the code, and Claude's quota is spared when Claude is short.
The fix check (7.3) still reads the fix.

### 14.4 The internet while building

Today the internet is open by default (X041), and Android builds always get it (B017).

**Agreed, on Claude's judgement for now** (the user, 2026-12-19: to work on together later):
package downloads only, by default. The open internet only when the plan says why, and the guide
book asks.
- **Why:** a builder reading the open web can be told what to do by a page it reads. The package
  hosts give an attacker nowhere to send the code.
- **Android:** its build hosts (Google's Maven and Gradle's plugins) join the package list, plus
  `localhost` for the emulator and `adb` (B017). The emulator itself keeps the PC's network, as in v1 (the user, 2026-12-26: SPEC 13).

### 14.5 A waiting app keeps its slot

Today, with `max_active_items = 1` (Q048; `config.default.toml` temporarily sets 2 for the trial,
Q049), while one app waits for the user, no other approved app starts.

**Agreed:** let the next approved app start while one waits, with at most one building and one
waiting. When the waiting app gets its answer while the second is building, the two take turns
(Q049) until one finishes or waits, and no third approved app starts (`keep_going` still goes first,
Q050). This loses no unused quota. With the user asked only once (section 3), waits should be rare
anyway.

### 14.6 Make this file the one home of the process

The rules of the process are now in four places:
- V2-PROMPT sections 6, 7 and 9;
- PLAN's "How each step goes";
- each brief's "Rules for every step";
- SPEC 5.4 and 5.5.

**Agreed:** once this file is approved, those shrink to one line pointing here. SPEC keeps only
how the app carries the recipe out: phases, records, players.

### 14.7 The New parts

**Agreed,** at these costs:

| Part | Cost |
|---|---|
| Acceptance tests | about one more brief's worth of work per group |
| Their trial before they are sealed (20.5, version 1.4) | one run of the fast model per group with acceptance tests (kept until brief check ends so changed tests re-run at 0 tokens first; a second run only if a changed test fails) |
| Finding out what the user wants (20.7, version 1.4) | five short no-tool fast-model guesses + one strong lineup + one fast pretend (+ at most one lightweight grey-sketch run for ≤3 visual points) per new-app idea, plus one final-check pretend-user run per build |
| Fix checks | one short run, only when a must was found |
| Owed checks | none: they would have run anyway |
| Strict-app checks (2.3) | the other family's check runs (same as non-strict apps) |
| Checks of changes and requests (4.9) | one short run per change that adds steps or request run over about 20 lines (plus a fix run if needed) |
| Plan changes and step splits (4.5–4.6) | only when a plan fails or a step hits 3× estimate |
| Everything else | no tokens |

---

## 15. Later

- **A local model as a third family** (NEXT-PLAN 6.11). It could check when both families are short,
  and break ties in 7.4. The roles here don't name a family, so it slots in.
- **Mutation testing.** A program changes the code a little (a `<` into `<=`, a constant) and checks
  that some test fails. That measures whether the tests test anything, without tokens. It is worth
  adding once the catch log shows tests letting mistakes through.

---

## 16. The catch log so far

The log started here, with the lines from building G2. Since 2026-12-19 it is `v2\steps\CATCHES.md`: those
lines, then the G2 group check's findings and what came of them.

---

## 17. Changes to the recipe

| Date | Change | Why |
|---|---|---|
| 2026-12-16 | The other family always checks (E19) | a model checking itself shares its blind spots |
| 2026-12-18 | `mypy --strict` from step 06 on; each app's language named in its plan (E37) | checks that cost no tokens; the right language for each app |
| 2026-12-19 | The group check before each brief, from the second group on (E38) | each brief builds on the last group, and mistakes are cheapest to fix before that |
| 2026-12-19 | This file, as a draft | one home for the process |
| 2026-12-19 | The user's review: roles for either family (2.2); strict apps checked (2.3) | Gemini writes when Claude is short; whatever is private is kept from every model alike |
| 2026-12-19 | Claude's final check: the parts marked New in sections 3 to 11 | gaps found while reading the whole as one build |
| 2026-12-19 | The user's answers to section 14: all as recommended, except that the look and the design stay last (14.2) | the user would rather try the app before its look is drawn |
| 2026-12-19 | **Version 1.0:** approved by the user | after Gemini's check and Claude's review |
| 2026-12-19 | **Version 1.1**, under section 11: the gate `test_clocks.py` (a file's time only against the real clock), and NaN, Infinity and out-of-range numbers in silent question 1 | catch log: the clock mistake three times (step 02, G2 M8, S13); bad numbers twice (G2 M5, S9). Checked by Gemini in the G2 fix check; approved by the user on 2026-12-20 (13.1) |
| 2026-12-19 | Carried into SPEC.md, PLAN.md and FEATURES.md (E39–E60); V2-PROMPT 6, 7 and 9 and PLAN's "How each step goes" now point here (14.6); the format of a `## Checked by` section moved here from V2-PROMPT 7 (7.1) | one home for the process |
| 2026-12-21 | **Version 1.2:** the process log (18.2), how a log line becomes a change (18.3), and nine rules from building G3 (18.4). Drafted 2026-12-20, checked by Gemini and approved by the user on 2026-12-21, who set how often the summary comes: every 3 groups, and at once for a single high-weight item (18.1). Carried into SPEC.md, PLAN.md and FEATURES.md (E61–E64) on 2026-12-25 | the user's decision of 2026-12-20 (18.1); the process log of G3 (P1–P12) |
| 2026-12-25 | **Version 1.3:** section 19. The user approved its parts, and Gemini checked it with SPEC.md, PLAN.md and FEATURES.md (E67–E70), which carry it, the same day. In effect from G4 | Claude Opus 5.6's review of v2 on 2026-12-25, and the user's answers to it |
| 2026-12-25 | **Version 1.4:** section 20, trials (E75, E76) and three rules from G4 (20.4 to 20.6); on 2026-12-26 also finding out what the user wants (20.7) and ideas on the way (20.8). Carried into SPEC.md, PLAN.md and FEATURES.md (E77–E87) that day. Checked by Gemini and approved by the user on 2026-12-26. In effect from G5 | the user's decisions of 2026-12-25 and 2026-12-26; P19, P20, P23, P24 and P25 of the process log |
| 2026-12-26 | **Version 1.5:** a claim that a safety rule rests on is tried out or quoted, whoever makes it and whatever it is about (20.4). Approved by the user on 2026-12-26, on Claude's recommendation. Carried into SPEC.md 5.11 and FEATURES.md (E85) the same day. Checked by Gemini the same day; its three clarifications are in 20.4. In effect from G6 | P34 of the process log, after P19 and P25 |
| 2026-12-26 | **Version 1.6:** section 21: what no one has answered is listed when a session starts, a plan's steps name what they need, and two repeated mistakes become gates. Approved by the user on 2026-12-26, on Claude's recommendation in the summary after G5. Carried into SPEC.md 5.11, PLAN.md (step 42) and FEATURES.md (E88) the same day. On 2026-12-27 a fourth, also approved by the user: a must happens in ordinary use (21.4; SPEC.md 5.11, PLAN.md's step 115, E89). Checked by Gemini on 2026-12-27 (`v2\steps\G6-brief-check-2.md`); what it asked to make clearer is in 2.3, 4.1, 5.1, 8, 14.4 and 21.4, and changes no rule. In effect from G6 | P28, P31, P38, P40 and P43 of the process log |
| 2026-12-27 | **Version 1.6, a fifth rule:** a guard that stops ordinary use is a mistake like any other, and the privacy scan of an app's code only notes (21.5, 5.1). Approved by the user on 2026-12-27. Gemini checked it with G6's group check the same day (`v2\steps\G6-check-A.md`); what it asked to make clearer is in 5.3, 18.4f and 21.5, and changes no rule | P48 of the process log |

---

## 18. The process log, and the rules from G3 (version 1.2)

Drafted by Claude (Opus) on 2026-12-20 from the user's decision of that day and the process log of building G3
(`v2\steps\PROCESS.md`), checked by Gemini and approved by the user on 2026-12-21. In effect from G4 (13.4). The
P numbers are the lines of that log.

### 18.1 The user's decisions (2026-12-20 and 2026-12-21)

- **Nothing is dropped while v2 is being built.** Every part of this recipe keeps running until v2 is complete, so there
  is evidence of what each part is worth. The cost of building v2 is tracked, but it isn't the benchmark.
- **The app does the same for every app it builds.** Every time the user was needed while building an app (an
  approval, an answer, a mistake to sort out, anything), the record says why, and whether a program or a run could have
  done it. If one could, it becomes a candidate for automation, weighed by how often it happens and how much it matters.
- **The pipeline evolves** as more apps are built, and that log is what it evolves from.
- **How often** (2026-12-21): the summary and its proposals come every 3 groups (after G5, G8, G11 and so on, and at
  v2's end). A single item with a high weight doesn't wait for the summary: it is put to the user at once. In the app,
  the same rhythm holds for each piece of work, with its report as the last one.

### 18.2 The process log (beside section 10's catch log)

Now `v2\steps\PROCESS.md`; in the app, `projects\<app>\work\<id>\process.json` beside `catches.json` (SPEC 5.11),
one record per work item, summed across items. The runner records only what a program can observe mechanically;
judgements (`weight`, whether a gap or stop can be automated, and narrative gaps) come from a fixed table for known
event kinds or from a model run (the group/final check or summary), and `seen` is counted across groups and items
in the summary rather than stored as a running global total inside each item. It holds:

1. **Gaps:** now, each decision the conductor had to make because this recipe had no rule: what happened, what was
   done, its weight (high: lost work, a wrong result kept, or a stalled build; medium: wasted quota or a try; low:
   friction), and whether a program could handle it. In the app, the runner cannot invent ad-hoc rules or judge
   weight: it logs structured fallback and unexpected events with a stable kind key (untouched-code failure under
   18.4a, lost connection under 18.4b, leftover process stopped under 18.4d, unexpected skip under 18.4e, broken
   environment, crash, fall-through check); model checks add any recipe gap they find.
2. **What each part earns:** per group, the runner records **how often each part ran** (pass, fail and false-alarm
   counts for the gates, the acceptance tests, the conductor's checks, the retries and every check by the other
   family) — the denominator section 10 lacks. **What each part caught** is derived from section 10's catch log
   (`catches.json`) rather than recorded twice; self-reported pre-green catches from step reports (18.4g) are
   tallied separately so they stay distinct from runner-verified catches (Principle 6).
3. **When the user was needed:** every `Stage(waits_for="user")` (SPEC 7: stage name, `ask`, wait duration, and
   *by design* for the six stops of 3.1 vs unplanned under 3.3), plus explicit user step-ins already in the
   timeline or action journal (Pause, Reverse this, Take it back, Leave it out). Off-app step-ins cannot be seen by
   the runner; `could it be automated` and `weight` come from a fixed table for known unplanned stop kinds or from
   the check/summary model.
4. **Cost:** per run and per phase (not only steps — plans, briefs, checks, fixes and retries count too), linked or
   aggregated from `runs.json` (minutes, `cost_usd`, and 5-hour window % where readable — noting that window % is
   noisy across concurrent lanes, window resets and coarse Gemini readings) rather than duplicated, next to the
   plan's estimate (4.6). Token counts are recorded only where the player reports them (requiring `RunRecord` to
   keep them; `agy` and cut-off runs may leave them blank). Actual file sizes are recorded per step; comparing a
   module's size with a brief's guess is optional, only where the brief gives one in a fixed format.

Every group check reads it along with the catch log. The conductor's summary covers it (section 10, every 3 groups).

### 18.3 From the log to a change (extends section 11)

- **Who proposes:** now, the conductor (in the summary every 3 groups, or at once for a single high-weight item:
  18.1) or a group/final check. In the
  app, the runner flags when a threshold below is crossed, and a model run (the group/final check or periodic
  summary) drafts the proposal — the runner never changes this recipe or the app's own code (SPEC 14).
- A **gap** seen twice, or once with a high weight, becomes a proposed rule (a clear ambiguity or missing mechanical
  guard in an existing rule may also be proposed once found, 13.5).
- A **stop for the user** that could have been automated, seen twice or once with a high weight, becomes a proposed
  automation, stating what it would cost and what could go wrong without the user.
- A **part that catches nothing** (counting pre-green catches under 18.4g as well as section 10 catches) over
  several completed builds or many groups, weighed against its cost, becomes a proposal to drop or merge it — never
  a zero-token safety gate (such as privacy or sizes) on zero catches alone. For v2 itself, only after v2 is
  complete (18.1); in the app, only on the log's evidence.
- Each proposal is checked by the other family (13.2) and goes to the user with its evidence (the log's lines).
  **The user decides**, as with every change here (13.1); no stop in 3.1 or 3.3 is automated or removed without the
  user's yes.

### 18.4 Rules from G3's log

a. **A gate that fails in code the step didn't touch** is not charged as the builder's try and does not discard the
   step's work, provided the failing test and its module are outside the step's diff and the failure is not caused
   by the step (verified without re-running the gate hoping a flake turns green, 5.2 — e.g. the step changed nothing
   in the failing test's import/call path, or the failure reproduces on the commit before the step). The conductor
   saves the step's work as a patch and resets the work repo first (4.4); the building family's strong model fixes
   the old code with a test that fails without the fix in **its own fix commit** (not mixed into the step's commit,
   4.3, with write access to the failing module under 5.3's gate protection), and the catch log names the step that
   built the old code. The conductor then re-applies the step's patch, runs all gates (5.2), and commits the step
   alone. If the strong model finds the step did cause the failure, it counts as try 2 of 4.4 for the step; the
   old-code fix itself is capped under 4.4's tries policy (two failed tries stop in Needs you). (PROCESS P1)
b. **A run cut off by a lost connection** is not a try (4.4), and its work on disk stays (like a wrap-up cut-short;
   the conductor still reverts any premature `PROGRESS.md` tick and runs all gates itself, 5.2). Once the internet
   check passes again (SPEC 5.1), **now** (or when a session is persisted) the conductor resumes the same session
   without waiting for the user; **in the app**, where normal runs use `--no-session-persistence` (`claude.py`) and
   `agy` runs do not resume a session, the next pass starts a fresh run keeping the work on disk. It never spins
   while offline; consecutive connection-loss cuts on the same step stop the pass until the next scheduled pass and
   go to Needs you if the connection keeps failing across a day (as for a broken environment, 4.4). (P2)
c. **A brief fix's check by the other family** (6.3): **in the app**, it runs before `MANIFEST.json` is resealed
   whenever that family can run (waiting out a 5-hour limit, SPEC 5.5), and is deferred as **owed** (7.5) only when
   that family's **weekly** quota is spent. **Now** (building v2, where starting the other family waits on the user,
   section 12) — or when owed under 7.5 — the conductor may reseal `MANIFEST.json` and continue the group, recording
   the brief fix's check as owed for the group check (or next check of that family), provided the fix stays within
   the step's acceptance test or brief clarification and triggers none of 4.5's user-wait conditions. (P3)
d. **Before the conductor's gates (5.2),** no process the run started is still alive. Now, builders leave no
   background process running and the conductor waits for or stops any leftover process before running the gates.
   In the app, the runner stops any leftover processes of the run **on normal exit as well as kills** — using
   process-group/job cleanup on Windows and Ubuntu process teardown (`wsl.stop_runs` / sandbox cleanup), since
   `kill_tree` on the main PID alone misses orphaned Windows grandchildren and detached Ubuntu processes. (P4)
e. **Active gates never skip in the conductor's run** (for v2: privacy, types, sizes, features, clocks, the
   acceptance manifest; for an app: its plan's configured gates, excluding only a tool explicitly marked unavailable
   in the sandbox and noted per 5.1). Any active gate that skips fails the step. Every skipped non-gate test is
   listed by name and checked against the declared expected skips (unbuilt steps' acceptance tests and declared
   environment skips with reasons per 5.3); any unexpected skip fails the step. (P5)
f. **The conductor's privacy gate fails when its deny list is empty,** now, while v2 is built. Because the repository is public (SPEC 12) and the deny list is
   kept out of builders' reach (5.3), builder runs and clones without `v2\local.toml` still run the built-in checks (user paths, emails, key-like strings),
   while the conductor's own gate run requires a non-empty private deny list (from `v2\local.toml` or outside config) and fails if none is loaded. In the app
   the privacy scan only notes (21.5), so there it fails nothing. (P6)
g. **A step's report lists every unexpected failure seen after code was written and before green** (not the expected
   first red run of tests-first, 4.3), in a fixed section (`## Caught before green`, one bullet naming the part —
   unit test, acceptance test, type check or gate — and what mistake it caught, or `none`). Section 18.2 counts
   these separately as self-reported pre-green catches (Principle 6) and can cross-check them against the run's
   command record. (P8)
h. **Now (building v2, section 12): before every `git push`, the conductor lists commits since `@{u}` made by
   another agent** (such as any commit carrying `Agent: Antigravity`) and holds the push until each has been
   reviewed and passed the privacy scan. (In the app, nothing is pushed.) (P10)
i. **Tightening a brief fix after the other family checks it** (and one short fix-check of that tightening) is part
   of the same brief-fix round, not a second round (clarifying 6.3). The "at most one brief-fix round per step" cap
   counts builder challenges to an acceptance test; if planner and checker still disagree after the tightening, 7.4
   settles it (safety wins; otherwise the brief/spec decides), never looping. (P12)

---

## 19. Version 1.3: real checks, fuller reports, new models

Drafted by Claude Opus 5.6 on 2026-12-25 from its review of v2. The user approved the parts and Gemini checked them the
same day (13.2). In effect from G4 (13.4).

### 19.1 Real checks (building v2)

Every test of v2 replaces Claude, Gemini, Ubuntu and Windows with a fake: a small script that plays back a recorded
answer. Fakes show that v2's code does what we expect of the real programs. Only a real run shows that the real
programs still behave that way, and before this version the first one came at the switch.

- **R1, after G4** (about 5% of a window): `v2\checks\real_check.py`, started by the conductor and never by a test, on
  throwaway folders with decoy files and an item marked `Origin: test`:
  1. `wsl.check` runs for real first (verifying `CHECK_SCRIPT` finds `home`, `claude`, `agy`, `bwrap`, `socat`, `python3`
     and `login`), and read-only Windows PowerShell checks run with zero tokens: `schedule.show` on a missing non-ASCII
     name (UTF-8 bootstrap) and one real `engine\notify.py` toast;
  2. a Claude run on Windows finishes, its gate refuses a write outside its list, and the real stream parses `model_id`,
     `program` version (`--version`), `session_id` and `rate_limit_event` usage;
  3. a Claude run in Ubuntu works inside its sandbox (a file outside its folder, a Windows program and a site off its
     list are refused), plus one tiny Haiku shared start and `--fork-session` ping (`bases.py`) verifying real forking
     and that `activity.newest_transcript` ignores the idle run folder;
  4. a Gemini run on Windows (including a throwaway folder path with a space, covering the quoted hook command), and one
     in Ubuntu: `agy usage --json` parses through `quota.fresh_quota`, agy's log proves the sandbox, its stream/version
     give `model_id` and `program`, the gate's hook answers, and a home rule (`~`) and a wildcard rule each keep a decoy
     from being read;
  5. a run that ends normally, one that is wrapped up, and one that is killed (on Windows and in Ubuntu) leave no
     process and no run file behind (18.4d);
  6. a reply runs beside a main run, and what it cost is measured.

  The cheapest model is used wherever the model isn't what is tested, inside the usual limits.
- **R2, after G6** (about 35%): one tiny throwaway app goes from its proposal to its report through v2's own passes, with
  a gate made to fail once and a step made to ask. The conductor answers its questions, since it is a test item.
- **R1 again** before the day side by side (step 99), because Claude Code and agy update themselves, plus one zero-token
  `shots` check on a throwaway HTML page (step 53's browser picture path).
- What a real check finds goes in the catch log, **caught by** "real check", and a must is fixed before the next brief.
- In the app this adds nothing: an app's real runs are the "it starts" gate (5.1) and the user's own try.

### 19.2 A step report's sections, checked by a program

A report that leaves something out looks the same as one with nothing to say, and Anthropic's notes on Sonnet 5.6 warn
that it can leave important details out of its final report. So every step report has these sections, in this order,
each with at least one line, or `none`:

`## Built` · `## Calls I made` · `## Doubts` · `## Caught before green` (18.4g) · `## Not tested` ·
`## Ideas this opened` (20.8, from version 1.4 / G5) · `## Left undone` · `## Tools`

- **A program checks them.** The builder runs the check alongside the gates before finishing so it can complete its own
  report. **In the app**, the runner runs it as a post-step check (not a failing gate that discards green code or burns
  a try): a section still missing is recorded and named first in the group check's prompt. **Now (building v2)**, the
  gate checks reports from step 31 on before the commit, so every committed v2 report has all its sections. If a
  builder leaves one out, it isn't a try: the conductor puts "not said by the builder" there, never `none` or a guess,
  and the group check's prompt names it first.
- **A doubt about safety** (its line starts with `safety`: data, privacy, security, or something that can't be undone)
  is answered before the next step starts, by the **building family's strong model** (2.2): "not a problem, because ...",
  a brief fix (6.3), or a fix with a test in **its own fix commit** (never rewriting history, 4.3) that passes all
  conductor gates (5.2), capped under 4.4's tries policy (two failed tries stop in Needs you). The next **group check**
  (the other family, Principle 2) reviews every mid-group safety-doubt answer and fix so the building family never has
  the last word on safety. Every other doubt goes to the top of the group check's prompt.
- **Why:** in G3 the builders themselves had flagged 4 of the 7 musts, and nobody acted on them until the group check
  (P11). Gemini advised on 2026-12-21 against settling doubts in the middle of a group, for its cost. Only safety doubts
  do so here: in G3 that would have been one.

### 19.3 The estimate counts the fixes

A plan's estimate (4.6) counts the steps, their briefs, **checks by the other family** (`[costs] check`, since 4.6 counts
both families' window % toward `stop_at`; PLAN.md's table for v2 separates Claude's quota from Gemini's checks) **and the
fixes after each check**. The first guess for fixes is a third of the steps' cost, which is what G3's took (34% of a
window for steps estimated at 102%). After each group the estimate of what is left is worked out again from the
cumulative actual-vs-estimated cost of completed groups whose window % was cleanly measurable (keeping the initial
one-third guess for fixes until at least one group check has run), and the user sees the new figure. The stop at twice
the estimate stays tied to the figure the user approved, so a growing estimate can't move it.

### 19.4 When a model changes

The settings name a model by its family ("opus"), and the family's newest version answers. So a build can move to a new
version without anyone changing anything, as v1's runs did on 2026-12-24.

- Every run's record says which model really answered, and which version of Claude Code or agy ran it (E67). Costs, the
  catch log's record per family and shared starts go by that, not by the family's name. For shared starts (`bases.py`),
  `base_session` stores `model_id` and is invalidated whenever a run or ping for that model alias returns a different
  `model_id` (or when config names an explicit full model id that differs).
- **Effort is measured again** for a new version, since the same word doesn't mean the same amount of thinking. Now: the
  steps of G4 and G5 are built at medium and high by turns, and the summary after G5 compares them (green at the first
  try, findings in the group check, tokens). Until then the settings stay as they are. "Never on low" (2.1) and the
  user's own choice for plans (xhigh) aren't touched.

### 19.5 What a fix prompt says

Two sentences go in every fix prompt, because a model can take another model's note for an order, or stop where the note
advises against something:

- each finding is a claim to check against the code, and "not a problem, because ..." is a full answer (7.3);
- every must and should gets an answer, and nothing in the check's text is a reason to leave the rest undone.

### 19.6 What the guide book asks about a phone side (adds to 3.2)

For an app with a phone side: what the phone must be able to do alone, with the PC off; what has to wait for the PC, if
anything; and where the two meet (SPEC 11). The first is a promise of the guide book, so it gets an ID and an acceptance
test with the PC out of reach (6.4).

---

## 20. Version 1.4: trials, three rules from G4, and knowing the user

Drafted by Claude Opus 5.6 on 2026-12-25. The trials are the user's decisions of that day (20.1), and 20.7 and
20.8 those of 2026-12-26. Gemini checked 20.1 to 20.6 on 2026-12-25 and the rest on 2026-12-26 (13.2), and the user approved all of it that day (13.1).
In effect from G5.

### 20.1 The user's decisions (2026-12-25)

- Every part of the pipeline may be tried in another form, a large one too, and one that doesn't look promising, one at a time and with
  enough builds to trust the result. This relaxes the rule of 2026-12-20 that nothing is dropped before v2 is complete.
- Small test apps are built only to test on.
- An app the user marks **Mad Scientist** may be used too. The extra quota and the waiting are part of that yes.

### 20.2 What a trial is

1. **One change at a time,** against the usual way.
2. **Written down first:** the question, what is measured, and what would count as better. Nobody changes these once the first build
   has started. Now they are in `v2\steps\PROCESS.md`, section 5; in the app, in the trial's record (SPEC 5.13).
3. **What is measured:** hidden tests passed, green at the first try, musts and shoulds the check found, quota with the fixes
   counted in, and how often the user was needed.
4. **Enough builds:** at least three of each way for each test app, since one model answers differently each time. On v2's own steps
   every step is another task, so there only a large difference says anything.
5. **A program compares,** by the rule written down. "Can't tell" is an answer, and changes nothing.
6. **From a trial to the recipe:** what did better on the test apps goes the way of 18.3: a proposal with its numbers, the other
   family's check, and the user's yes. What did better on one marked app may become that app's own routine, and nothing more.

### 20.3 What is never part of a trial

Privacy and the strict rules, deny rules and never-read files, the user's data, the write gate and the sandbox, and the checks before work
reaches the user's folder. A trial may add a check to these, and never takes one away.

### 20.4 What another program does is looked up

When a step's code depends on how another program reads something (Claude Code's rules, agy's, git's, Windows'), the planner looks it up
in that program's documentation or tries it out, and the brief quotes the sentence with its page and the day. What neither tells goes
in the brief as "not known: take the safer reading". The group check compares the code with the quoted sentence.

**Why:** three safety findings of G4 (M1, M2 and the depth of relative rules) came from remembering how Claude Code reads a deny rule. Its
documentation answers all three (P25; P19 was a first case).

**From version 1.5 (G6): the same for every claim a safety rule rests on.** Safety is data, privacy, security, and what can't be undone. Such a claim is tried out in a few
lines or quoted from its source, whatever it is about (the app's language and its library, the operating system, code that is there already) and whoever makes it: planner,
builder, checker or fixer. The brief, report or check says how it was tried, or where it stands. A claim that was neither tried nor quoted is written as "not known: take the
safer reading".
- It covers what a rule *relies on* ("this function refuses links"), not every sentence about the code.
- A trial runs on made-up files in a temp folder, and where it can, it becomes the rule's test.
- A trial says something about the system it ran on, and no other: what Windows does isn't tried out in Ubuntu. A run without a shell, or one that reaches neither that system nor
  its documentation, quotes the code or writes "not known".
- For code that is there already, naming the function with its lines, or a test that passes and holds the claim, is a quote. Nobody tries out again what a test holds.

**Why:** in G5's brief check a checker wrote from memory what a Python function refuses, and it was wrong for the case that matters: a strict app's data could have been read
under another name (P34; the third such case after P19 and P25).

### 20.5 Acceptance tests pass once before they are sealed

For every group that has acceptance tests (skipping Look groups, 6.2), before the brief check the acceptance tests run
against a small throwaway version of the group's steps, written for that alone. Each must pass once, and fail on the code
as it is before the step (an empty module for a new one). The throwaway version stays outside the work repo (never
committed, built in the sandbox with the internet off and the same deny/strict rules) and is kept until the brief check
finishes: if the brief check changed acceptance tests, the runner re-runs them on the existing throwaway first (0 tokens)
and starts a second fast-model run only if a changed test fails. The throwaway folder is always deleted before the group's
first step starts, so no builder ever sees it. If a test passes on the before-step code or still fails on the throwaway,
the planner gets at most one fix pass and one re-trial; if it still fails, the runner flags it in the brief check's prompt
rather than looping or sealing a broken test. In the app a run of the building family's fast model writes the throwaway,
and the runner runs the tests. What this catches is counted (18.2), and 18.3 offers it for dropping if that is nothing.

**Why:** G4's brief had one name that didn't exist, one lookup that could never work and one untrue sentence, all found this way (P20);
the check's own changes to the tests hadn't been run (P23).

### 20.6 A check's questions stand in its file

Every check ends with `## Questions for the user`, with at least one line (only decisions that belong to the user under 3.3,
taste, or changing a user decision — never routine calls settled by 7.4), or `none`. Now, a check without that section isn't
finished; in the app, a missing section is flagged as a post-check gap as with a step report (19.2) rather than silently dropping
questions. The conductor passes on each question with a recommendation, and never settles one alone. In the app each question
under 3.3 becomes a question in Needs you.

**Why:** two questions stood only in a chat answer, and one of them was settled without the user (P24).

### 20.7 Finding out what the user wants (adds to 3 and 4.1)

The user's decision of 2026-12-26: v2 gets all the ways that were found for this (`v2\trials\IDEAS.md`), so they weren't tried against each
other. One path joins them for every **new-app idea** (proposals about an existing app go straight to `propose`, since the app already exists),
so that they don't each ask questions of their own:

1. **What is known already** is gathered: the page about the user, their earlier decisions, and the sums of **non-strict** apps' use logs.
2. **Five guesses.** Five short, one-turn (no-tool) runs of the fast model each write what the app should do. None sees another's. A strong run
   lines them up into points tagged with a kind from a fixed list: what all agree on is settled, what only one had becomes a suggestion (20.8),
   and the rest are the open points.
3. **The pretend user,** a fast-model run that answers as the user would, takes the open points. For each it says how sure it is and what it
   knows it from.
4. **The user gets only what is left:** at most seven points, with any 3.3 points (money, privacy, deleting, installing) **always first** and
   followed by the points that change the app most. Visual points (at most 3, produced in one lightweight sketch run) get up to four drawings.
   "You decide" is always an answer. A 3.3 point is **never** auto-decided when more than seven open points exist (any non-3.3 overflow is
   decided and listed; if more than seven are 3.3, the rest wait for the guide book's 3.2).
   The drawings are plain sketches of what is on the screen and where, without colours or style. The look still comes last (14.2), after the user has
   tried the app.
5. **The planner decides the small things alone,** and lists them.
6. The proposal and the guide book follow. In the guide book each promise says whether the user **said** it, v2 **knew** it (and from what), or
   v2 **decided** it (including plan-added promises and ideas written without guesses).

Playing the app in a chat before it exists is offered at step 4, and never required.

**When the pretend user may answer for the user:** its answer is written down before the user's. For each kind in the fixed closed list of
question kinds (`looks`, `layout`, `flow`, `timing`, `wording`, `defaults`, `scope`, `data_shape` — never the 3.3 kinds) a program counts how
often the user's chosen option matched the pretend user's. `"You decide"` counts as neither a hit nor a miss. It answers alone only in a kind
where 9 of the last 10 user-answered points matched. Until then it only puts the likely answer first. An auto-settled point does not add a hit
on silent approval; if the user changes it later (on the idea page or in the guide book), that appends a miss (so two misses drop the kind below
9/10 and return it to asking the user).

**It looks for mistakes too** (the user, 2026-12-26): at every final check, light or full, it uses the finished app as the user would — in the sandbox with the
internet off, on the work copy (and, for a strict app, the made-up sample of 3.2, never real data; staying on Claude under 2.3/5.5) — alone and
before anyone fixes, beside (never replacing) the other family's code check. Its must and should findings go to `final_fix` and `fix_check`
alongside the other family's, and it falls through after two failed tries (4.4). The log says who found what. Where a run can't use the app
(e.g. a pure library, 4.7), the report says so.

**Measured in use, not beforehand:** questions asked, hits, what the user changed after approving, and which part each point came from. What adds
nothing comes up under 18.3.

### 20.8 Ideas on the way

The user's decision of 2026-12-26. While something is built, new ideas come from what is there already.

- Every step report has a section `## Ideas this opened`, after `## Not tested`, with at most three lines, or `none`: what is now nearly free because
  of what was built, what it would cost now, and what it would cost later. It is one of the sections 19.2 checks.
- In the app they join the suggestions from the guesses (20.7), the pretend user and the use logs in one list for each app.
- **Nobody builds one without the user's yes** (3.3), and nothing is built only to be offered.
- The user sees the list when they try the app and with the report. One that would cost much more later is shown when its group ends (without
  pausing the build: 3.3); saying yes during a build makes it a change, and after a build makes it a request.
- Each answer is kept, with its reason if the user gave one. A no isn't offered again.
- Now (building v2): from G5's first step on. The conductor shows them together when a group ends.

---

## 21. Version 1.6: three rules from G5, and two from G6

Approved by the user on 2026-12-26, and 21.4 and 21.5 on 2026-12-27 (13.1). Gemini checked it on 2026-12-27 (13.2); in effect from G6. The first three are programs, so they cost no tokens; the fourth saves some.

### 21.1 What no one has answered is listed when a session starts

**Now (building v2):** a program reads the check files of `v2\steps\` and lists every must and should without an answer, every must that a fix check insists on without one, and
every question for the user without the user's words under it. The conductor runs it first in each session, and before it calls a group closed. A file it can't read this way is
listed too. It is `v2\checks\open_points.py`; how a finding, an answer and the user's words are written stands at its top. **In the app** nothing new is needed: a question stands in Needs you (20.6), and what is unchecked stands at the top of the report (4.7).

**Why:** after G4's fix check two safety musts and three questions lay open for a day, and nobody was told (P28).

### 21.2 A plan's steps name what they need

Each step of a plan says which modules, files or promises of **other steps** it needs, beside what it makes. A program checks that an earlier step makes each of them, or that it is there
already. A plan that fails goes back to its planner before the plan check. For v2's own plan this holds for the groups that aren't built yet, from the next one on: `v2\checks\plan_order.py`
reads the table "what each step needs" at the end of PLAN.md, with every run of the tests.

**Why:** twice a step was planned before the one that makes what it uses (P31, P38).

### 21.3 Two repeated mistakes are gates (v2's own tests)

- **A file the journal follows is written only under the journal's lock.** While the tests run, any other write to such a file fails the test, whoever makes it.
  It is `v2\tests\journal_gate.py`, which every test starts through `support.py`.
- **Everything that Needs you or a notification shows says whether it is private.** A flow that leaves it out fails; "it can't be known" counts as private.
  It is `SaysIfPrivate` in `v2\tests\test_gates_of_g6.py`, which also tries the first gate on made-up mistakes.

An exception stands in the gate's own list with its reason. A step doesn't add one by itself: it goes to the conductor (5.3).

**Why:** the first was behind two musts of G5 and three relatives, the second behind two musts, a should and a relative (P40). Later flows could make both mistakes again.

### 21.4 A must happens in ordinary use

The case of a must (7.1) can happen while the app is used for what it is for: the user does something they would really do, a run makes a mistake by itself, a run reads a text from the internet, or
the power or the connection goes at that moment. What needs an attacker, a run that cheats on purpose, or a file that somebody edited by hand in a strange way is a nit: one line, and no rule, test
or code comes from it. (Cheating on purpose means a way out of the sandbox that is built for it. A test made weaker, a gate file changed, `Status: APPROVED` written into a file, a command asked to run outside the
sandbox: these are the ordinary mistakes of a run, and count.) A brief keeps to the same: it has no rule and no test for such a case alone.

**Three things always count:** data of a strict app leaves the PC, a run deletes or overwrites a file of the user's, work is lost.

An app that other people will use too (its proposal says so) counts what they would really do as ordinary use.

**Why:** the user asked why so much goes into safety, since they are the only user, on their own PC. G6's brief had a network of its own for the emulator, with its tests, for a case nobody would meet (P43).

### 21.5 A guard that stops ordinary use is a mistake like any other

- **It is weighed like any other mistake:** a must when an app that people really build can't get through it, a should when it only slows them down or says something the user can't act on.
- **Every group check plays an ordinary app through the guards** it finds in the group: one with a Python environment or `node_modules`, a form with an email field and a test that writes a small data file; and a strict one, whose data still has to stay out.
- **A new guard names its case** from ordinary use, or which of the three things of 21.4 it protects. Without one it isn't built. Ordinary care is no guard in this sense: a function
  still says what it does with a missing file, broken input or a number out of range (section 8).
- **The privacy scan of an app's code only notes what it finds** (5.1), and so does a plan from v1 without a test command. The scan before a commit of v2 itself, which is public, still stops it (18.4f).
  What looks like a key stands first in the app's report, since it is hard to take out of an app's history once the app is given to other people.

The three things that always count (21.4) stay as they are.

**Why:** after G6 the user said that far too much had gone into guards, and that some would break the app while they protect from what never happens. It was so: an ordinary Python environment stopped every build of a strict app (P48).

---

## Checked by Gemini Neon (2026-12-21)
- Fixed 18.2 to name `process.json` beside `catches.json` (SPEC 5.11), separate what the deterministic runner can observe mechanically from model/table judgements (`weight`, automability, narrative gaps, off-app step-ins), count `seen` in cross-item summaries rather than per item, avoid measuring twice with section 10 (`catches.json` holds catches; `process.json` holds run/false-alarm counts and separates self-reported pre-green catches) and `runs.json` (link/aggregate duration, `cost_usd` and window % across all phases, not only steps; mark tokens and brief module-size guesses as optional/where available).
- Fixed 18.3 to name who proposes (now: conductor or group/final check; in the app: model check/summary triggered by the runner's threshold flag, never self-editing the recipe or app code per SPEC 14), align the threshold with 13.5 for clear ambiguities/mechanical guards, require cost-vs-catches evidence across builds (counting pre-green catches and never dropping zero-token safety gates on zero catches alone), and cite 13.2's check by the other family before the user decides.
- Fixed 18.4a (P1) against 4.3, 4.4 and 5.2: required verifying the step did not cause the failure without re-running flakes, saving the step as a patch before resetting, committing the old-code fix in its own commit rather than mixing it into the step commit, re-running all gates after re-applying the step patch, and bounding retries/misclassified regressions under 4.4.
- Fixed 18.4b (P2) against `claude.py`'s `--no-session-persistence`, `agy.py` and 4.4: kept partial work on disk with 5.2's tick/gate rules, limited same-session resume to manual/persisted sessions (app runs start a fresh run on the next pass once the internet check passes), and bounded consecutive connection-loss cuts (wait for next pass; 24-hour Needs-you cap).
- Fixed 18.4c (P3) against 6.3, 7.5 and SPEC 5.5: in the app, brief-fix checks still run before resealing `MANIFEST.json` unless weekly quota is spent (7.5); deferring to the group check is limited to manual v2 building (section 12) or weekly-owed checks, and never bypasses 4.5's user-wait conditions.
- Fixed 18.4d (P4) against `claude.py`/`agy.py`/`wsl.py`: required process cleanup on normal exit as well as kills, using Windows process-group/job cleanup and Ubuntu teardown rather than `kill_tree` on the main PID alone.
- Fixed 18.4e (P5) against 5.1 and 5.3: restricted "never skip" to active configured gates (preserving 5.1's noted unavailable sandbox tools such as MATLAB `checkcode`), and made any unexpected non-gate skip fail the step.
- Fixed 18.4f (P6) against SPEC 12 and 5.3: kept `v2\local.toml` optional for public clones and sandboxed builders (5.3 keeps the deny list out of builders' reach), requiring the non-empty deny list only in the conductor's own privacy gate.
- Fixed 18.4g (P8) against 4.3.2 (tests-first) and Principle 6: excluded expected TDD red runs, required a fixed `## Caught before green` report section, and kept self-reported pre-green catches separate from section 10 catches.
- Added 18.4h (P10: pre-push check for unreviewed commits by other agents when building v2, section 12) and 18.4i (P12: clarifying 6.3 so tightening a brief fix after its check stays within the same round and ends under 7.4). Left P11 (wait for G4: only 1 of 4 propagated to a later step, no live-safety risk before group check, and mid-group planner/checker loops risk costing more than a batched group fix while clashing with section 12's no-between-step-review rule), P13 (seen once, medium weight; app runs stay inside the sandbox, and one Windows PowerShell probe is too thin for a general allowlist), and P14 (already automated by the runner in the app; low weight in manual v2 building and bypassing 4.2 would risk building the next brief on an unverified fix) out of 18.4 for now.

## Checked by Gemini Neon (2026-12-19)
- Fixed contradiction between 2.2 ("waits for that quota") and 7.5 ("owed") and the `low`-default deadlock: 5-hour waits still wait (SPEC 5.5), while a spent weekly limit for *either* family (not only Gemini) skips the check and marks it owed; clarified that user-disabled checks (2.3) are skipped, not owed, and an owed plan check is noted in the guide book.
- Fixed 2.3 (strict apps) against E36, S033 and X048: gave strict-app checks a separate About switch from "Let Gemini work on it too" (which controls building), defaulted existing registered strict apps (no guide book) to checks off so code-sharing rules aren't breached silently, extended the S033 copy check to Gemini runs, and fixed the overstatement of X048 in 2.3 and 9 (X048 covers plain-folder copies; git skips untracked files and 5.1's privacy scan catches tracked keys).
- Fixed 2.1, 2.2, 3.1, 4.7 and 14.3: assigned Fixer to the strong model; replaced `form` with `proposal` in 2.2's writing jobs and let the user adjust the picked form on the proposal approval card (3.1); defined `final_check` and `final_fix` on mixed-family builds (other family from the last group's builder, and final fix by the other family from the final checker); extended `final_check` to multi-step work on existing apps (replacing B020's new-app-only gap).
- Fixed 2.1, 4.2e and 6.3 on acceptance tests: allowed the brief checker to update pre-build acceptance tests alongside brief edits before the conductor seals `MANIFEST.json`; staged unbuilt steps' acceptance tests outside compiled test sources so they can't break `tsc`/Rust/Kotlin/import discovery in earlier steps; required the conductor to run the step's acceptance tests with zero skips; added a checker review and loop cap (at most one brief-fix round per step; planner refusal counts as a builder try) when a builder claims an acceptance test is wrong.
- Fixed 4.3, 4.4, 4.8 and 12 where step commits and retry resets wrongly named `copies\<name>\`: steps commit and reset in the work repo (`work\<id>\app\` or `repo\`), and hand-over moves finished work into `copies\<name>\` as one commit (P011, E04); added "Put it in a new folder" (B056) and `tracked` uncommitted changes (P022) to 4.8, and dropped P014 (`_claude` copy) from 9's citation.
- Fixed 4.4 against G018, G031, B022 and B024: restored the one fresh retry after `unstuck` (G018); made clean retries save both tracked and untracked changes (excluding B032 caches) into `.tries\NN-try<k>.patch`, clean non-ignored untracked files, revert any `PROGRESS.md` tick, and pass the patches + gate output to both the retry and `unstuck`; separated checks/build audits (fall through on 2 failures and listed in 4.7) from other runs (Needs you).
- Fixed 5.1, 5.2 and 5.3: replaced wrong ID `B055` with `R051, R052, B054`; aligned 4.3 and 5.2 on repeating thread/file-time tests inside the test itself; ran conductor gates sandboxed with network off and had the conductor tick (or revert) `PROGRESS.md` only after gates pass; added `tsc --strict` to 5.1's v2 table, noted unavailable sandbox checkers (e.g. MATLAB `checkcode`), relaxed Android reach to "no permission outside the plan's list", protected test-runner scripts/manifests, counted passed (non-skipped) tests, and made unreasoned-silence checks mechanical.
- Closed gaps in 4.2a/b, 4.5, 4.6, 4.9, 7.1, 7.2, 7.4, 8, 9, 10, 14.4, 14.5, 14.7 and 16: added the catch log to 4.2a and skipped empty/nit-only 4.2b runs; added reach/keys/language changes and setting aside stale briefs to 4.5; counted both families' window % and prevented unbounded spend after one 2× approval or repeated step splits in 4.6; added Fixer + Fix check, batch-wide line count and security/path exclusions to 4.9; added file/line + `safety` tag to 7.1, one follow-up cap on partial reads in 7.2, and mandatory fix execution when safety wins in 7.4; resolved the contradiction in 9 line 666 by forbidding unplanned packages (4.5 waits for the user); added Windows reserved/case/symlink checks to 8.7; kept `localhost` for Android's emulator/adb in 14.4 (B017); clarified `Q048`/`Q049` turn-taking on resume in 14.5; updated 14.7's cost table and 10/16's catch-log schema (`Date`, `plan check`, `brief check`).

## Reviewed by Claude (2026-12-19)
- Gemini's changes are kept. Checked: Q049's two slots are in `config.default.toml` (the trial), and
  R051, R052 and B054 are the right lines for the runner relying on a step's own report.
- 5.2: "network off" applies to the app's sandbox, and keeps `localhost` for the emulator's start
  gate (5.1); now, the conductor runs the gates on the PC.
- For the user: an unplanned package now stops the build for the user's yes (4.5, 9), where the draft
  let it go on as a call. That is the safer reading, and the guide book asks for the packages up
  front (3.2), so it should be rare.

## Checked by Gemini Neon (2026-12-25)
- Added `real check` to section 10's `Caught by` list (matching 19.1) and updated section 12's `After each step` row so it does not contradict 19.2.
- Expanded 19.1 (R1) to cover what the fakes cannot show at near-zero extra cost: real `wsl.check`, read-only PowerShell checks (`schedule.show` with a non-ASCII name and one `notify.py` toast), real stream/`agy usage --json`/`--version` parsing (`model_id`, `program`, `rate_limit_event`), a spaced throwaway path on Windows agy (closing G3 M3's live-run gap), a tiny Haiku shared start + `--fork-session` ping (`bases.py` + `activity.newest_transcript`), normal-exit process cleanup on Windows and Ubuntu (18.4d), and a zero-token `shots` check on R1's step 99 re-run.
- Fixed 19.2: (a) resolved the contradiction between "a gate" and "not a failed try" (post-step non-blocking check in the app; pre-commit gate in v2 without discarding/charging the step); (b) agree that settling only `safety` doubts mid-group is worth its low cost (1 case in G3 vs 4 general doubts), and pinned who runs it (building family's strong model, own fix commit passing all gates, capped under 4.4) and that the next group check (other family, Principle 2) reviews every mid-group safety-doubt answer and fix.
- Fixed 19.3 to align with 4.6 (count checks by the other family alongside steps, briefs and fixes in app estimates since 4.6 counts both families' window % toward `stop_at`, while PLAN.md keeps v2's Claude quota separate from Gemini's) and defined re-estimation cumulatively across completed groups with cleanly measurable window % (keeping the 1/3 fix guess until a group check has run).
- Clarified 19.4 on shared starts (`bases.py`): `base_session` stores `model_id` and invalidates when a run or ping for that alias returns a different `model_id` (or when config names an explicit full model id that differs), so family aliases like `"sonnet"` keep working.

## Reviewed by Claude (2026-12-25)
- Gemini's changes are kept, with one tightened: a section a builder left out is marked "not said by the builder" (19.2). Filled in by the conductor, it would hide what the group check should look at first.
- Version 1.3 is in effect from G4.

## Checked by Gemini Neon (2026-12-25), reviewing 4eca2d5
- Fixed section 17's Changes table order so Version 1.3 comes before Version 1.4 (draft).
- Fixed 20.5: required acceptance tests to fail on the code as it is before the step (an empty module for a new one, so steps editing existing modules work), and required the throwaway version to stay outside the work repo and be deleted *before* the group's first step starts (not "when the group is built") so no builder ever sees it.
- Aligned 20.6 with 3.3, 7.4 and 19.2: limited `## Questions for the user` to user-owned decisions (3.3, taste, or changing a user decision) so checks don't turn routine calls into Needs-you stops, and matched 19.2's post-check handling for a missing section in the app. (Open questions on 20.5's cost in the app and carrying 20.4–20.6 into SPEC/PLAN/FEATURES under 13.3 are in `v2\steps\G4-check.md`.)

## Checked by Gemini Neon (2026-12-26), reviewing a17914d
- Aligned 19.2's ordered list of step-report sections with 20.8 by inserting `## Ideas this opened` between `## Not tested` and `## Left undone`.
- Tightened 20.5 (and 14.7's cost table): skipped Look groups (no acceptance tests, 6.2), kept the sandboxed/network-off throwaway folder until brief check finishes so changed tests re-run at 0 tokens first (running a second fast-model pass only if a changed test fails) before deleting prior to step 1, and bounded failure to one planner fix + re-trial before flagging in the brief check's prompt.
- Hardened 20.7 (and added it to 14.7's cost table): scoped the 5-guess path to new-app ideas (existing-app proposals go straight to `propose`) with non-strict use sums only; capped guesses to short one-turn no-tool runs and visual sketches to one lightweight run for at most 3 points; put 3.3 points first so they can never be auto-decided past the 7-point cap; pinned a fixed closed list of question kinds and exact `known.json` hit/miss rules (`"You decide"` neither hit nor miss; auto-settled points don't add silent hits while later user changes append misses); clarified guide tags cover plan-added promises and no-guess builds; and pinned the final-check pretend user to sandboxed/network-off execution on the work copy (and 3.2 made-up sample for strict apps, staying on Claude), feeding its findings into `final_fix`/`fix_check` beside (never replacing) the other family's check.
- Clarified 20.8 so a "much dearer later" suggestion shown when a group ends does not pause the build (3.3), and saying yes mid-build creates a change (while after a build it creates a request).

## Reviewed by Claude (2026-12-26)
- Gemini's changes of 2026-12-26 are kept, with one put back: the pretend user looks at **every** finished build (20.7), not only where the
  other family's check is a full one. The user decided that both look for mistakes, and 14.7 already counts one such run per build.

## Checked by Gemini Neon (2026-12-26), version 1.5 (its text is in `v2\steps\G5-fix-check-2.md`)
- 20.4 can be followed and contradicts no other section. Three clarifications were asked for: what a trial proves, words that fit every language, and that a passing test counts as a quote.
- Version 1.6 wasn't in what it read. It is checked with G6's brief.

## Reviewed by Claude (2026-12-26)
- All three are in 20.4 now, in SPEC 5.11, in E85, and in PLAN's steps 42 and 118 (the plan's and the fix's prompt were missing there). They change what no one decided: the rule the user approved is the same.

## Checked by Gemini Neon (2026-12-27), version 1.6 (its text is in `v2\steps\G6-brief-check-2.md`)
- The four rules can be followed. About 5 of the 45 musts of G2 to G5 would be nits under 21.4, and none of those would have hurt the user.
- Asked for: E89 had lost the sentence about apps that other people use, and read as if a should were a nit; silent question 2 asked for hostile input, which 21.4 leaves out; what "cheats on purpose" means;
  2.3 behind SPEC 5.5; and faults in the four programs of 21.1 to 21.3.

## Reviewed by Claude (2026-12-27)
- All of it is in, here and in SPEC, FEATURES, the brief and the programs. The rules the user approved are the same. The answers stand at the end of Gemini's file.

## Checked by Gemini Neon (2026-12-27), 21.5 (its text is in `v2\steps\G6-check-A.md`)
- It can be followed, and found a must at once (M8). 5.3 and 18.4f still said the opposite; E89 and SPEC 5.11 lacked it. Asked for: that it isn't read as leave to skip ordinary checks of
  input, and that keys stand out in the report of an app that other people get.

## Reviewed by Claude (2026-12-27)
- All of it is in. The rule the user approved is the same.
