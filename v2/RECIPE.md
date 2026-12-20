# The build recipe

**Version 1.1 (2026-12-19).** The user approved version 1.0 on 2026-12-19, after Gemini's check and Claude's
review. Version 1.1 adds the first two checks that section 11 made from the catch log (section 17); Gemini
checked it and the user approved it on 2026-12-20. Each brief
names the version it follows (4.2).

Lines marked **New** were new in this recipe. Since 2026-12-19 they are in SPEC.md (5.4, 5.5, 5.11),
PLAN.md (the steps that build them) and FEATURES.md (E39–E60), and V2-PROMPT and PLAN point here for the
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
  building): for a **new** strict app, the guide book says it will be checked (3.2) and the switch
  can turn checks off; for an **existing** registered strict app (which has no new-app guide book),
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
  test command or its promise list.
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
- a lost connection or a lost run;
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
| From G10 on: `tsc --strict` and `node --test` in Ubuntu | the same, for the pages (SPEC 2, 12) |

Before every commit, the conductor also scans the diff for private data.

**Apps v2 builds (New).** Each app's first step sets these up, and the plan check makes sure they
are planned:

| Gate | What it stops |
|---|---|
| The app's tests (the plan's test command) | a behaviour that broke |
| Its acceptance tests and the promise check (6.4) | a misread brief, or a promise never built |
| Its language's strictest free checker, where installed in the sandbox: `mypy --strict` (Python), `tsc --strict` (TypeScript), the compiler with warnings as errors (Rust, Kotlin), `checkcode` (MATLAB; skipped and noted when MATLAB isn't in the sandbox) | mistakes in the shape of the code |
| The privacy scan, the same as v2's, plus strings that look like keys | private data or secrets in the app's history |
| It starts: a page answers on its port; an Android app installs and starts on the emulator (B008's commands); a Windows program builds, and its tests run in Ubuntu (B060) | an app that passes its tests but won't run |
| Its reach: an Android app declares no permission outside the plan's list | an app that asks for more than it should |

A checker that isn't installed yet waits for the user's yes (E37), asked in the guide book (3.2).

### 5.2 The conductor runs them itself (New)

After every builder or fixer run, the conductor runs every gate itself, with no model involved.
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
   per step; another disagreement goes to Needs you.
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

A must comes with its case: the input or state, and what goes wrong. Checkers don't restyle or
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
2. **Outside input:** what does a hostile or huge input do? For example, a 2 GB file, a name with
   `..` in it, or a page with a script.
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
| Secrets in the app's code or history | asked for in the guide and kept outside; the privacy scan on every commit | New: 3.2, 5.1 |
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
- conductor
- the user
- in use

Every group check reads the log. Every few groups, the conductor sums it up for the user:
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
| After each step | the conductor also reads the step's report. **This is extra:** the app has no review between steps, and the catch log shows whether it catches anything the group check would miss | nothing between steps |
| Commits | the `v2` branch, pushed after the scan | the work folder's repo (`work\<id>\app\` or `repo\`), handed over to `copies\<name>\` as one commit at the end; never pushed |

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
  `localhost` for the emulator and `adb` (B017).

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

---

## 18. Proposed for version 1.2 (draft: not in effect)

Drafted by Claude (Opus) on 2026-12-20 from the user's decision of that day and the process log of building G3
(`v2\steps\PROCESS.md`). Under section 13 it takes effect only after Gemini's check and the user's yes, from the next
group of each build. Once approved, it is carried into SPEC.md, PLAN.md and FEATURES.md in the same commit (13.3).

### 18.1 The user's decision (2026-12-20)

- **Nothing is dropped while v2 is being built.** Every part of this recipe keeps running until v2 is complete, so there
  is evidence of what each part is worth. The cost of building v2 is tracked, but it isn't the benchmark.
- **The app does the same for every app it builds.** Every time the user was needed while building an app (an
  approval, an answer, a mistake to sort out, anything), the record says why, and whether a program or a run could have
  done it. If one could, it becomes a candidate for automation, weighed by how often it happens and how much it matters.
- **The pipeline evolves** as more apps are built, and that log is what it evolves from.

### 18.2 The process log (beside section 10's catch log)

Now `v2\steps\PROCESS.md`; in the app, one record per work item next to its catch log, summed across items. It holds:

1. **Gaps:** each decision the conductor had to make because this recipe had no rule: what happened, what was done,
   how often it has been seen, its weight (high: lost work, a wrong result kept, or a stalled build; medium: wasted quota
   or a try; low: friction), and whether a program could handle it.
2. **What each part earns:** per group, how often each part ran and what it caught (the gates, the acceptance tests,
   the conductor's checks, the retries, every check by the other family).
3. **When the user was needed:** each stop or step-in, with *by design* or not, whether it could be automated, how often
   and its weight.
4. **Cost:** per step, the run's tokens, minutes and, where it can be read, the window %, next to the plan's estimate
   (4.6), and each module's size next to the brief's guess.

Every group check reads it along with the catch log. The conductor's summary every few groups covers it (section 10).

### 18.3 From the log to a change (extends section 11)

- A **gap** seen twice, or once with a high weight, becomes a proposed rule.
- A **stop for the user** that could have been automated, seen twice or once with a high weight, becomes a proposed
  automation, with what it would cost and what could go wrong without the user.
- A **part that catches nothing** over many groups becomes a proposal to drop or merge it. For v2 itself, only after v2
  is complete (18.1); in the app, only on the log's evidence.
- Each proposal goes to the user with its evidence (the log's lines). The user decides, as with every change here (13).

### 18.4 Rules proposed from G3's log

a. **A gate that fails in code the step didn't touch** (the failing test's module and what it calls are not in the
   step's diff) is not the builder's try. The step's work is kept. The building family's strong model fixes the old code
   with a test that fails without the fix, in the same commit as the step, and the catch log names the step that built
   the old code. (PROCESS P1)
b. **A run cut off by a lost connection** is resumed (the same session, its work kept) when the connection is back,
   without waiting for the user. If it can't be resumed, a fresh run starts and keeps the work on disk. Neither is a try.
   (P2)
c. **A brief fix's check by the other family** (6.3) doesn't hold up the build: it is owed (7.5) and goes into the next
   check of that family. (P3)
d. **Before the conductor's gates,** no process the run started is still alive (in the app, `kill_tree`). (P4)
e. **Gates never skip in the conductor's run** (privacy, types, sizes, features, clocks, the acceptance manifest), and
   every skipped test is listed by name against the expected ones (unbuilt steps' acceptance tests and declared
   environment skips). (P5)
f. **The privacy gate fails when its deny list is empty** where the conductor runs it. (P6)
g. **A step's report lists every failure seen before green** (which test, and what it caught), so section 18.2's
   "what each part earns" counts the catches made before the builder returns. (P8)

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
