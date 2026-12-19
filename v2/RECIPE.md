# The build recipe

**Status: draft for the user's review (2026-12-19).** Nothing here takes effect until the user
approves it. Lines marked **New** are not yet in SPEC.md, PLAN.md or FEATURES.md; everything else
restates what is already agreed, with the place it was agreed.

This is how an idea becomes a working app: who does what, in what order, what each step must pass,
and what happens when something fails. It is **one recipe for two uses**:

- **Now:** how Claude, Gemini and the user build v2 itself, by hand, session by session.
- **In the app:** how v2 builds every app the user approves, on its own, as runs.

They are kept the same on purpose. Anything learned while building v2 changes this file, and so
changes how v2 builds apps (as the group check, E38, did). Where the two differ, section 9 says how.

How the app looks, its pages and its features can change freely. This recipe changes only as
section 10 says.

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
   someone other than its builder. (**New**, section 5)
6. **Silence in a brief is written down.** Every choice a builder makes because the brief didn't
   settle it goes in the step's report, where the group check reads it first. (G1-brief rules, E38)
7. **Small steps, one commit each.** A step is at most about 10% of a 5-hour window, and the work
   is never left half-committed. (PLAN "How each step goes")
8. **The recipe changes because of evidence.** Every mistake found is logged with what caught it.
   Mistakes that repeat become mechanical checks. (**New**, sections 7 and 8)

---

## 2. Who does what

| Role | Who | Effort | Writes | Never |
|---|---|---|---|---|
| **The user** | the user | – | decisions, approvals, picks, the recipe's changes | – |
| **Planner** | Claude Opus | plan xhigh, brief high (R036) | plan, guide book, briefs, acceptance tests | builds steps |
| **Checker** | the other family (E19) | high (G035, K004) | fixes in the file it checks, and a `## Checked by` section | checks its own family's work |
| **Builder** | Claude Sonnet, Opus on a retry (R035) | high | one step: its tests, its code, its report | changes the brief, the spec or the acceptance tests |
| **Fixer** | Claude (final fix and group fix) | high | fixes with tests, or "not a problem, because ..." | fixes without a test |
| **The gates** | programs (section 4) | no tokens | pass or fail | – |
| **Conductor** | now: a Claude Code session; in the app: the runner | **New:** never low effort (now) | commits, pushes, the catch log | skips a gate |

**New:** no role that plans, checks, fixes or conducts runs on low effort. The app sets efforts
itself. For sessions by hand, the user sets the effort, so this rule is a reminder to them.

---

## 3. The stages

Each stage has an owner, a result, a gate that must pass, and what happens when it fails. A stage
starts only when the one before it has passed its gate.

### 3.1 From idea to approved plan

| # | Stage | Owner | Result | Gate | When it fails |
|---|---|---|---|---|---|
| 1 | Proposal | Planner | the proposal | **the user approves it** | rejected, or changed and asked again |
| 2 | Plan | Planner | `PLAN.md`: the steps (each at most about 10%), their groups, the map, and the **language line with its reason (E37)**. **New:** the language's strictest free checker is named beside it (section 4.2) | a plan without a language line is sent back (step 42) | the tries policy (3.4) |
| 3 | Plan check | Checker | fixes and `## Checked by` | it added a `## Checked by` section | the tries policy; a check that can't run (privacy, limits) is skipped and recorded (E19). **New:** see 11.2 |
| 4 | Guide book | Planner | `GUIDE.md`, and "Before you approve" with each open choice and its cost | **the user approves it** | changed and asked again. **Nothing is built before this** |

Looks and the design come later, as SPEC 5.4 and 8.3 say. Their Look steps are built group by
group, exactly as in 3.2.

### 3.2 Each group of steps

The steps are built one group at a time. A group is the steps that share one brief.

| # | Stage | Owner | Result | Gate | When it fails |
|---|---|---|---|---|---|
| a | **Group check** (E38), from the second group on | Checker | findings on the last group | it read the last group's changes, its step reports (the builders' calls first) and its brief | the tries policy; skipped and recorded if it can't run |
| b | **Group fix** (E38) | Fixer | a fix with a test for each finding, or "not a problem, because ..." | the gates (section 4); every finding answered | the tries policy |
| c | **Brief** | Planner | `Gn-brief.md`: for each step, what it pins, what to read, signatures, rules, tests and when it is done. **New:** the silent questions answered (section 6), and the acceptance tests (section 5) | it follows PLAN and SPEC; where it disagrees, SPEC wins and says so | the tries policy |
| d | **Brief check** | Checker | fixes and `## Checked by`. **New:** the acceptance tests and the silent questions are checked too | it added a `## Checked by` section | the tries policy; skipped and recorded if it can't run |
| e | **Steps**, one at a time | Builder | 3.3 | 3.3 | 3.4 |

The last group has no group check of its own: the final check (3.5) covers it. Work with only one
group has no group check at all (E38).

### 3.3 One step

1. **Read** what the brief names, and only that. v1 and the user's data are only read.
2. **Tests first**, then code. Each test names the FEATURES lines it pins, first in its docstring.
3. **Acceptance tests (New).** The step's acceptance tests, written by the planner, are already in
   place. The builder may not change them. If one is wrong, the builder stops and says why (3.4).
4. **Green.** Every gate in section 4 passes. Tests that use threads or file times run three times.
5. **Report** (`NN-report.md`):
   - what was built;
   - which v1 code was reused, and why;
   - **every call the brief didn't settle**;
   - anything left undone.
6. **Commit and push.** The diff is scanned for private data, then committed as one commit that
   ends with the co-author line. Only the conductor pushes; Gemini never pushes. History is never
   rewritten.

Nothing is committed while a gate fails. A commit that would be red is not made.

### 3.4 When a run fails (the one tries policy, E21)

- **What counts as a try:** a run that finished without doing its job, or that crashed.
- **What doesn't count:** a stop by quota, wrap-up, PAUSE, the user, a lost connection, a lost run,
  a copy that didn't start, or a skipped check.
- **A step:** the first try is Sonnet. The second starts fresh on Opus (R035, R042). After two
  failed tries, the other family gives one second opinion, the "unstuck" run (G029). If the step
  still fails, it waits for the user in Needs you.
- **A step that can't go on** (a question only the user can answer, or a wrong acceptance test)
  ends BLOCKED with its question. That counts as a finished run, and INVESTIGATE.md is written
  (N004).
- **Any other run:** after two failed tries it is no longer planned, and Needs you says so.

### 3.5 After the last step

| # | Stage | Owner | Gate | When it fails |
|---|---|---|---|---|
| 1 | Audits caught up, and their second check (B024) | Builder, Checker | the audits match the code | after two failed tries the report goes ahead (B024). **New:** see 11.3 |
| 2 | **Final check** (B020–B022): light for an app under 6 steps with no internet, full otherwise | Checker | it added its findings | skipped and recorded if it can't run. After two failed tries the report goes ahead (B022). **New:** see 11.3 |
| 3 | Final fix | Fixer (always Claude) | the gates | the tries policy |
| 4 | Report | Planner | – | – |

### 3.6 Hand-over

The app is built in its own copy, never in the user's folders. The user tries it. **Update my
folder** is the only thing that writes into their folder, and **Leave it out** takes a result back.
(SPEC 5.9, CLAUDE.md)

---

## 4. The gates: checks that cost no tokens

### 4.1 Building v2 (now)

All of these run with `python -m unittest discover -s v2\tests`, and all must pass:

| Gate | What it stops |
|---|---|
| The unit tests of every step so far | a behaviour that broke |
| The acceptance tests of every built step (**New**, section 5) | a step that misread its brief |
| `test_types`: `mypy --strict` over `v2\thinkerer\` | mistakes in the shape of the code |
| `test_sizes`: no file over 1,500 lines | modules too big for a run to read whole |
| `test_privacy`: no user name, email address, user folder path or deny-listed word | private data in a public repository |
| `test_features`: report mode | a pinned line no test names |
| `OnlyFilesWrites`: only `store\files.py` writes files | writes that skip atomic saves, locks and line endings |
| From G10 on: `node --test` in Ubuntu | the same, for the pages |

Before every commit, the conductor also scans the diff for private data.

### 4.2 Apps v2 builds (in the app)

- Each app's own tests pass, run in Ubuntu's sandbox.
- **New:** so does the strictest free checker for its language, named in the plan beside the
  language line (E37):

  | Language | Checker |
  |---|---|
  | Python | `mypy --strict` |
  | TypeScript | `tsc --strict` |
  | Rust and Kotlin | their compilers, with warnings treated as errors |
  | MATLAB | `checkcode` |

  A checker that isn't installed yet waits for the user's yes, like any new tool (E37).

---

## 5. Acceptance tests: tests the builder didn't write (New)

**Why:** a builder writes its code and its tests from the same understanding, so both share the
same blind spots. A test written by someone else catches the brief being misread.

**Who writes them:** the planner, with the brief. For each step they turn its "Done when" and its
most important rules into a few tests: the behaviour, not the inside.

**Who checks them:** the checker, along with the brief. So two families have agreed on them before
any code exists.

**Where they live:**

| | Now | In the app |
|---|---|---|
| Location | `v2\tests\acceptance\test_stepNN.py` | the work's own test folder |
| Committed with | the brief | the brief run |
| Kept unchanged by | `MANIFEST.json` beside them, holding each file's hash and its step. A gate test fails if a file and its hash differ | the step runs' protected list (`phases.py`), so a step run can't write them at all |

**When they run:** the tests of step NN run once `NN-report.md` exists. While a step is being built
they are skipped, and the builder runs them directly. A step isn't done until they pass in the full
suite.

**When one is wrong:**
1. The builder stops and says why: now, in its final message; in the app, as BLOCKED with the
   question.
2. The planner fixes the test and its hash in a commit of its own, named as a brief fix.
3. The fix is logged in the catch log (section 7).

---

## 6. The silent questions every brief answers (New)

The builders of G2 made three to five choices per step that the brief didn't settle, and they fell
into the same few kinds. Each step's section in a brief answers every question that applies, or
says "n/a". The checker checks that none is missing.

1. **Broken input:**
   - What happens when a file is missing, empty or can't be read?
   - What happens when its JSON or TOML is broken?
   - A broken file is set aside, never overwritten (as `runs.json` and `settings.json` are).
2. **Limits:** is each limit "less than" or "at most"? Which unit is it in?
3. **Repeated calls:** what does a second call with the same input do? Does it replace, merge or
   refuse?
4. **At the same time:**
   - Which lock is held?
   - What happens if two threads or two lanes do this at once?
5. **Time:** the injected clock, or the real one? File times and threads always use the real one.
6. **Windows:**
   - Line endings and BOMs are kept.
   - A delete or rename that Windows refuses for an instant is retried.
   - Paths may hold spaces and brackets.
7. **Failure:** what is left behind when it fails halfway? What does the user see?
8. **Privacy:** can anything here reach the network, a log, or the public repository?

When the catch log shows a new kind of question twice, it is added here (section 8).

---

## 7. The catch log (New)

Every mistake found is one line in `v2\steps\CATCHES.md` (in the app: a record per work item):

| Date | Step | What was wrong | Caught by | Cost to fix |
|---|---|---|---|---|

**Caught by** is one of these:
- unit test
- acceptance test
- type check
- privacy scan
- builder
- group check
- final check
- conductor
- the user
- in use

Every group check reads the log. Every few groups, the conductor sums it up for the user:

- which gates catch things;
- which never do;
- what got through to the user or to use.

That is the evidence for changing the recipe (section 10). Building v2 starts the log with what G2
found (section 12).

---

## 8. Turning findings into checks (New)

When the same kind of finding appears twice in the catch log, it becomes, before the next group:

- a **gate** (a test or a scan, section 4), if a program can check it; or else
- a **silent question** (section 6), if it is a choice a brief must make.

The change and its catch-log lines are recorded together. A finding that became a gate should never
need a model to catch it again.

---

## 9. Now and in the app

| | Now (building v2) | In the app |
|---|---|---|
| Conductor | a Claude Code session, which the user starts | the runner, in the quota the user leaves |
| Checker | Gemini in Antigravity, by hand; its commits carry `Agent: Antigravity`, and Claude reviews them before pushing | an agy or Claude run, chosen by E19 |
| Builder | a Sonnet subagent, one at a time (never many at once) | a step run in Ubuntu's sandbox |
| Acceptance tests kept unchanged by | the hash gate | the protected list |
| After each step | the conductor also reads the step's report. **This is extra**: the app has no review between steps. The catch log shows whether it catches anything the group check would miss | nothing between steps; the group check reads the group |
| Commits | the `v2` branch, pushed after the scan | the app's own copy; the user's folder only on "Update my folder" |

---

## 10. Changing the recipe

1. Only the user approves a change. The change, its date and its reason go in section 13.
2. A change is checked by the other family before it takes effect, like a brief.
3. The same change goes into SPEC.md, PLAN.md and FEATURES.md in the same commit, so the app follows
   it too.
4. A change should rest on the catch log, or on a gap found in this file. Not on taste.

---

## 11. Open points for the user

Each comes with a recommendation.

### 11.1 Approve the New parts

The new parts are:

| Part | Where |
|---|---|
| Acceptance tests | section 5 |
| The silent questions | section 6 |
| The catch log | section 7 |
| Findings into checks | section 8 |
| No low effort | section 2 |
| A strict checker per language | section 4.2 |

**Recommended:** all of them. Their cost:
- the acceptance tests add about one more brief's worth of work per group;
- the silent questions and the catch log cost a little writing;
- the rest cost nothing.

### 11.2 Strict apps get no model check today

A strict app's code never goes to Gemini (X037). So under E19, every check of a strict app is
skipped:
- the plan check;
- the group checks;
- the brief checks;
- the final check.

Only the gates guard it, and v1's fallback to Claude was dropped on purpose.

**Recommended:** for strict apps, a **fresh Claude Opus run** does the checks. It is the same family
as the builder, so it is less independent. But it is a different model from the Sonnet builder, it
starts without the builder's context, and it is far better than no check. It is recorded as "checked
by Claude (strict)", so the difference stays visible.

### 11.3 A check that fails twice lets the work go on quietly

Today, after two failed tries, the report goes ahead without the final check (B022) or without the
audits' second check (B024).

**Recommended:** the report then says plainly, at the top, "This work was not checked: <why>". Needs
you also shows it once, so the user decides whether to take the app home unchecked.

### 11.4 Make this file the one home of the process

The rules of the process are now in four places:
- V2-PROMPT sections 6, 7 and 9;
- PLAN "How each step goes";
- each brief's "Rules for every step";
- SPEC 5.4 and 5.5.

That is how the group check went missing without either of us noticing, and how I first wrote it in
the wrong place in SPEC.

**Recommended:** once you approve this file, those places shrink to one line pointing here. SPEC
keeps only how the app carries the recipe out (phases, records, players).

---

## 12. The catch log so far (from G2)

| Step | What was wrong | Caught by | Cost to fix |
|---|---|---|---|
| 02 | A lock that had just been made was judged stale by the test's fixed clock | unit test (a new two-thread test of step 04) | a fix in review |
| 02 | On Windows, releasing a lock failed for an instant and left it held | unit test (the same) | a fix in review |
| 04 | A step was committed and pushed with a failing test | conductor (the next run) | one fix commit; commits now wait for green |
| 04 | A test's own cleanup hit the same Windows race | unit test (flaky) | a fix in the test |
| 01–05 | About 125 type mistakes, once the type check was switched on | type check | one annotation pass, no change in behaviour |
| 11 | A broken settings file would have been overwritten and lost | conductor (reading the step's calls) | a fix and its test |
| E38 | The group check was put after the brief, not before it | conductor (writing this file) | a fix in SPEC 5.4 |

---

## 13. Changes to the recipe

| Date | Change | Why |
|---|---|---|
| 2026-12-16 | The other family always checks (E19) | a model checking itself shares its blind spots |
| 2026-12-18 | `mypy --strict` from step 06 on; each app's language named in its plan (E37) | checks that cost no tokens; the right language per app |
| 2026-12-19 | The group check before each brief, from the second group on (E38) | each brief builds on the last group; mistakes are cheapest before that |
| 2026-12-19 | This file, as a draft | one home for the process |
