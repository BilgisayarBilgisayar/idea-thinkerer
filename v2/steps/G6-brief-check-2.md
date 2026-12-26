# G6 brief check, Part 2: recipe 1.6, the split of G6, and three small things

Checked by Gemini Neon (2026-12-27), as the other family (RECIPE 2, 13.2). Nothing in the repository was changed besides writing this file.

What was run to verify claims:
- `python v2/checks/open_points.py` (`Nothing is open in 16 files.`, exit 0) and `python v2/checks/plan_order.py` (`79 steps, and each finds what it needs.`, exit 0)
- `test_acceptance_manifest`, `acceptance.test_step35`, `test_proposal`, `test_gates_of_g6`, `test_plan_order` (85 tests, all passed), and `test_features` (10 tests, all passed)
- Live Python probes on temporary folders for `open_points.py`, `plan_order.py`, `journal_gate.py`, `SaysIfPrivate`, `FEATURES.md`/`PLAN.md` coverage and sums, and `test_step35.py`'s SHA-256 hash.

---

## 1. Recipe 1.6 (`v2\RECIPE.md` section 21)

The user has approved all four rules (2026-12-26 and 2026-12-27). Overall, recipe 1.6 is practical, costs zero extra tokens for 21.1–21.3, and cuts real noise in 21.4 without exposing the user to ordinary-use harm — once the wording gaps in **M2**, **S6**, and **S7** are fixed and the gate bugs in **M1** and **S1–S4** are closed.

### 21.1 What no one has answered is listed when a session starts
- **Clear?** Mostly yes. One small gap: 21.1 says "the check files of `v2\steps\`", whereas `open_points.py` also scans `-brief.md` files for open user questions, and neither 21.1 nor 7.1 states the exact Markdown format `open_points.py` expects (that lives only in `open_points.py`'s docstring).
- **Can it be followed?** Yes — zero tokens, sub-second run.
- **Contradictions?** None with SPEC/FEATURES (explicitly scoped to "Now (building v2)"; in the app, Needs you holds questions and `group_checks.py` holds open musts). Note that 21.1's closing phrase "what is unchecked stands at the top of the report (4.7)" refers to skipped/failed checks rather than unanswered findings; `group_checks.py` (step 118) is what blocks on unanswered musts.
- **Cost much, bring nothing?** No. Only false-positive friction if `open_points.py` rejects a genuinely clean check file (see **S2**).

### 21.2 A plan's steps name what they need
- **Clear?** Yes at the recipe level. In `v2\steps\G6-brief.md` step 42 rule 4, two details need tightening (**S7**): (a) it says "a step whose line has text and no backticks is a problem: 'Needs names nothing in backticks'" right after allowing `none` (make explicit that `none` is excluded), and (b) it says `Files:` stays separate from `Makes:`, which risks a planner putting a file in `Files:` and forgetting to repeat it in `Makes:`, burning a retry.
- **Can it be followed?** Yes, both in `v2\PLAN.md` (`plan_order.py`) and in the app (step 42 / E88). One edge to keep in mind for step 121 (plan changes / step splits): step 42 rule 4 requires each needed step to have a *lower number*, which holds for fresh plans (numbered 1..N in build order) but means plan changes/splits in step 121 must keep unbuilt step numbers in ascending order.
- **Contradictions?** `RECIPE 4.1` (Plan gate) and `RECIPE 5.1` (v2 gates table) were not updated to list 21.2 / `test_plan_order.py` (**N1**). No contradiction with SPEC 5.11 or E88.
- **Cost much, bring nothing?** Zero tokens in v2; negligible prompt length in the app. Could burn unnecessary plan retries only if strict formatting friction (**S7**) trips a valid plan.

### 21.3 Two repeated mistakes are gates (v2's own tests)
- **Clear?** Mostly yes. Explicitly scoped to v2's own tests. One mismatch between the rule text and the implementation: 21.3 says *"Everything that Needs you or a notification shows says whether it is private. A flow that leaves it out fails; 'it can't be known' counts as private."* The gate (`SaysIfPrivate`) checks only that `Thing(...)` calls pass `private=`; it does not check direct `Stage(...)` / `notify.Waiting(...)` calls, nor the "can't be known counts as private" rule (**S4**).
- **Can it be followed?** Yes — already caught a real lock omission in steps 27 and 28 on its first run (`CATCHES.md:215`).
- **Contradictions?** None (`RECIPE 5.3` is cited directly; `RECIPE 5.1` just doesn't list the new gate files yet — **N1**).
- **Cost much, bring nothing?** Zero tokens. However, `journal_gate.py`'s `FOLLOWED` pattern matches *everything* under `projects/<app>/` (including `work/<id>/app/...`, `.tries/`, `steps/acceptance/`), and `SaysIfPrivate` scans all of `v2\thinkerer\` by bare class name — see **S1** and **S4** for where they can stop good work.

### 21.4 A must happens in ordinary use
- **Clear?** Mostly clear in `RECIPE.md`, with three gaps:
  1. **Multi-user clause and `should` findings dropped in E89 / SPEC 5.11 / step 115 (`M2`):** RECIPE 21.4 explicitly includes *"An app that other people will use too (its proposal says so) counts what they would really do as ordinary use."* Both `FEATURES.md` E89 and `SPEC.md` 5.11 drop that clause, and step 115 defines `checks.WEIGHT` as one fixed text for all check prompts. E89 also writes *"Anything else is a nit and gets no rule, test or code"*, which taken literally collapses ordinary `should` findings (missing tests, misleading names — RECIPE 7.1) into nits.
  2. **Tension with RECIPE 8.2 (`S6`):** Silent question 2 still asks every brief *"what does a hostile or huge input do? For example, a 2 GB file, a name with `..` in it, or a page with a script"*, while 21.4 says a brief *"has no rule and no test for such a case alone"* when it needs an attacker.
  3. **Ambiguity around "a run that cheats on purpose" (`S6`):** A checker should not mistake ordinary LLM shortcuts (weakening/skipping tests, editing a protected file, writing `Status: APPROVED`, asking to disable the sandbox when a command fails) for "cheating on purpose"; those are ordinary run mistakes that RECIPE 5.3 and the gates exist to stop. Clarifying that "cheating on purpose" means deliberately crafting host/sandbox escapes (like routing traffic out through the Android emulator — P43) prevents misreading.
- **Can it be followed?** Yes, once E89 / `checks.WEIGHT` carry the multi-user sentence and keep `should` intact.
- **Contradictions?** Contradicts E89's wording (drops multi-user apps and threatens `should` findings — **M2**), and sits in tension with RECIPE 8.2 (**S6**).
- **Cost much, bring nothing?** The opposite: it saves tokens and complexity by cutting low-probability defensive code.

### 21.4 tested against `v2\steps\CATCHES.md`
Reviewing every group-check and fix-check must across G2–G5 in `v2\steps\CATCHES.md` (about 45 musts):
- **Musts that 21.4 would have called nits:**
  1. **G2 M5 (step 10, `CATCHES.md:17`):** `NaN`, `Infinity`, or `1e20` as a timestamp in `current_run.json` / `runs.json`. Python's `time.time()` never writes those; reaching this needs a strange hand-edit. **Would it have hurt the user? No.**
  2. **G2 M6 and its G2 fix-check insist (step 13, `CATCHES.md:18, 36`):** a tampered timeline entry in `action.json`, and a 147–160 character owner name hitting the lock-key length limit. Only v2 writes `action.json`, using short app slugs and 15-char idea keys. **Would it have hurt the user? No.**
  3. **G2 M7 (step 13, `CATCHES.md:19`):** a directory created at the exact path where an action deleted a file before Take it back. Needs a strange manual edit inside `<data>`. **Would it have hurt the user? No.**
  4. **G5-check-B M2 (step 40, `CATCHES.md:183`):** a dangling symlink/junction placed at `projects\<app>\work`. v2 never creates a symlink there, and the bug even failed safe (the app stayed strict). **Would it have hurt the user? No.**
  5. **Sub-cases of G4 fix-check insists (`CATCHES.md:117-118`) and G5-check-B M4 (`CATCHES.md:185`):** a deny rule with 8 leading `../` segments under a bracketed folder, 2-hop/3-hop nested junctions inside `copies\` leading to `state\phone`, and junctions inside `projects\<app>`. (The other halves of G4 M1/M2 and G5-check-B M4 — `[...]`/`{a,b}` deny rules, whole-path `never_read`, work-level `never_read` — happen in ordinary use and guard strict data, so they remain musts.) **Would dropping the nested-junction / 8-parent sub-cases have hurt the user? No.**
  6. *(Borderline)* **G2 M4 (step 10, `CATCHES.md:16`):** multi-segment `app`/`idea` passed to `timeline.path` — only reachable via a programming bug or tampered `action.json`, though cheap to keep.
- **Musts that still stay musts under 21.4:** Every other must in G2–G5 — all 7 G3 musts, G4 M3–M8, all 8 G5-check-A musts, G5-check-B M1/M3/M5–M8, all 3 G5-check-C musts (CRLF textarea, `<select>`, map redraw), and all G5 fix-check strict-data/power-cut musts — happens in ordinary use (user edits, run mistakes, crashes/power cuts, Windows spaces/case/reserved names, broken `projects.toml`) or hits one of the three always-musts (strict data leaving PC, user files overwritten, lost work). None of those would have been lost.

---

## 2. The four programs of Recipe 1.6

### `v2\checks\open_points.py`
- **What it misses (verified on temp files — `M1`):**
  1. **Unusual open-must formats silently pass (exit 0) whenever the file contains at least one other recognized finding or ruling:**
     - Asterisk bullets (e.g. `*` instead of `-` before a finding ID, even though `_ENTRY` accepts `*`), numbered lists (`1.`), bare bold lines (`**M4:**`), or indented bullets — none match `_NAMED` (`open_points.py:29`).
     - A bulleted finding under a neutral heading (e.g. `## Findings`) whose weight is written in parentheses `(must)` instead of brackets `[must]` — `what` is empty and `elif line.startswith("#")` (`open_points.py:109`) only flags headings, silently dropping bulleted findings.
     - Two findings on one line (e.g. `M1 and M2`): `_names` parses both, but `open_points.py:101, 108` record only `names[0]`, dropping `names[1:]`.
     - Findings placed in a Markdown table (`| **M2** | must | ... |`) are skipped by `elif not line.startswith("|")` (`open_points.py:105`); if another finding/ruling exists, the table findings vanish silently.
     - A 3-column fix-check table with a location/summary column between the ID and `insist` (e.g. `| **M2** | bar.py:20 | **insist** |`) fails `_RULING` (`open_points.py:32-33`).
  2. **Unanswered user questions silently marked answered (`open_points.py:88-93`):**
     - A question that quotes a past user decision with a date (`the user (2026-12-26)`) inside the question itself matches `_THE_USER` on its own line and is immediately recorded as `answered=True`.
     - If there are two questions and the user answers only the first (`**The user (2026-12-27)** on 1: yes`), lines 88–90 flip `answered=True` on *every* preceding question in `out.points`.
- **When it stops good work (verified — `S2`):**
  1. A genuinely clean check file (0 findings, `- Nothing to change.`, `## Questions for the user` -> `none`) fails with exit 1: `can't be read this way: no finding and no ruling was found in it` (`open_points.py:123-124`).
  2. Fenced code blocks are not skipped: quoting an example finding inside triple backticks under a Must heading is flagged as an open must.
  3. A user answer written without `(YYYY-MM-DD)` (e.g. `**The user:** yes`) never matches `_THE_USER` and stays flagged as open.

### `v2\checks\plan_order.py`
- **What it misses (verified — `S3`):**
  1. **False `makes` (`plan_order.py:45`):** `_FILE.findall(row[3])` treats *any* `place\mod.py` mentioned in a step's "What it builds and tests" cell as a module that step *makes* — even prose like "mentions `flows\b.py`". In a temp-plan test, step 01 mentioning `flows\b.py` (actually built in step 03) let step 02 list `flows.b` in Needs and pass with `[]`.
  2. **Unlisted dependencies:** Because the Needs table is hand-written, forgetting to list a dependency in the table (the exact mistake in P31/P38) still passes `plan_order.py` (see **S5**, where step 114 omits steps 41 and 113).
  3. **Limited module scope (`plan_order.py:20, 23`):** Only 2-part Python names under `flows`, `engine`, `store`, `migrate`, `web`, `shadow`. Misses `hooks\`, `blocks\`, top-level `thinkerer\*.py`, `web\views\*.py`, and TypeScript `web\src\*.ts`.
- **When it stops good work (verified — `S3`):**
  1. Rejects valid 3-part modules like `web.views.home` (G9 builds `views\side.py`, `views\home.py`, etc.): `needs 'web.views.home', which is no step and no module`.
  2. Rejects `none` or `—` in a step's Needs cell (only a blank cell passes).
  3. Rejects ASCII hyphen ranges (`90-96`) in `Built in this order:` (splits only on en-dash `\u2013`).

### `v2\tests\journal_gate.py`
- **Ways to write a file the journal follows that `journal_gate.py` does NOT see (all verified on temp folders — `S1`):**
  1. **`shutil.copy2` / `shutil.copytree` / `shutil.rmtree` / `Path.mkdir` / `Path.rmdir`:** Not forbidden by `OnlyFilesWrites` (`v2\tests\test_files.py:718-754`) and actually used on followed paths by `store\attachments.py`, `store\ideas.py:274`, and `flows\approval.py:777`. Calling `shutil.copy2` or `shutil.rmtree` on `ideas\attachments\...` without the journal lock passes unseen.
  2. **`files.open_log(path)` (`store\files.py:173`):** Allowed by `OnlyFilesWrites`, not patched in `journal_gate.install()` (`journal_gate.py:169`). Writing a followed file via `files.open_log` passes unseen.
  3. **Relative paths:** `_followed` (`journal_gate.py:92-98`) loops `n` from `len(parts) - 1` down to `1`, skipping `n = 0`, so `Path("ideas/shelf.md")` returns `None` and passes unseen.
  4. **Data folder without `state\` directory yet:** `_followed` requires `Path(*parts[:n], "state").is_dir()`, so minimal tests that don't pre-create `state\` bypass the gate silently.
  5. **`mock.patch(..., wraps=...)` on `files.*` / `store.*`:** `_callers()` (`journal_gate.py:87`) breaks as soon as a stack frame is outside `PROGRAM` (except `journal_gate.py` and `contextlib.py`). Wrapping `files.write_text` with `unittest.mock` stops the stack walk at `mock.py`, leaving `outside == []` and bypassing the gate.
  6. **Over-broad `APART` exemptions (`journal_gate.py:117`):** `any(c in APART for c in callers)` exempts a listed function for *every* followed file, not only the file its reason describes (e.g. a bug in `flows.learn.sum_use` writing `projects.toml` or `ideas/about-me.md` would pass).
  7. **Subprocess writes** (child Python / fake run scripts / `git`): in-process patching cannot observe them (inherent to monkey-patching).
- **When it stops good work (verified — `S1`):**
  1. **Keyword arguments crash (`journal_gate.py:125`):** `_guarded` reads `args[place]` positionally; calling `files.write_bytes(path=p, data=b"ok")` (even while holding the journal lock!) raises `IndexError: tuple index out of range`.
  2. **Over-broad `FOLLOWED` on `projects/[^/]+/.+`:** Matches every file under `projects/<app>/`, including work-repo code (`projects/<app>/work/<id>/app/...`), `.tries/`, and `steps/acceptance/`. Any G6/G6b helper writing under a work folder without the journal lock or an `APART` entry will fail tests (even files no user action ever declares).
  3. **Global `_off` (`journal_gate.py:55, 107`):** Not thread-local, so `not_watched()` disables the gate across concurrent threads.

### `v2\tests\test_gates_of_g6.py` (`SaysIfPrivate` and `TheJournalsLock`)
- **What `SaysIfPrivate` misses (verified — `S4`):**
  1. Direct `Stage(...)` or `notify.Waiting(...)` construction without `private=` (checks only `Thing` and its subclasses).
  2. Subclasses whose base imports `Thing` under an alias (`from .registry import Thing as Item`).
  3. Any future stage added to `flows\needs.py` (blanket `("flows/needs.py", "")` exemption in `NEVER_PRIVATE`), even if its stage name isn't in `NOTICES`.
  4. Non-constant values (`private = False; Thing(..., private=private)` passes because `isinstance(said, ast.Constant)` is False), and does not verify RECIPE 21.3's `"it can't be known" counts as private`.
- **When `SaysIfPrivate` stops good work (verified — `S4`):**
  1. **Cross-package name collision (`test_gates_of_g6.py:135-138`):** `FLOWS` is `v2\thinkerer\` (the whole package, not just `flows\`), and `problems()` checks *every* call matching any `Thing` subclass name across all modules. If a future flow defines `class Work(Thing): ...` or `class Plan(Thing): ...`, every unrelated `Work(...)` or `obj.Work(...)` call anywhere in `store\`, `engine\`, `web\`, or `migrate\` fails the gate.
  2. Passing `key=` as a keyword argument (`Thing(key="inbox-links", title="t", private=False)`) fails even when `("flows/proposal.py", "inbox-links")` is in `NEVER_PRIVATE`, because `test_gates_of_g6.py:117` checks only positional `node.args[0]`.
  3. Passing `private` positionally or via `**kwargs` fails (`said is None`).

---

## 3. G6 and G6b in `v2\PLAN.md` (`git diff a92dcf7 HEAD -- v2/PLAN.md` and vs old 8 steps in `a92dcf7~1`)

- **Every behaviour of the old eight steps (41–48) accounted for?** **Yes.** Comparing `a92dcf7~1` (the old 8 steps) against `HEAD` (12 steps in G6 + 9 in G6b):
  - All build behaviours are preserved across the 21 steps.
  - `B023` and `B024` (build audit catch-up and second check) moved cleanly to step 59 (`flows\audits.py`), with a clear note under G6b.
  - `B058` (keep an app's own `CLAUDE.md` on top with handoff below) moved cleanly from step 42 to step 56 (`flows\handover.py`).
  - `E88` (step 42) and `E89` (step 115) were added for Recipe 1.6.
- **Each FEATURES line pinned exactly once?** **Yes.** Verified both by script and by running `test_features.py`: all 957 feature lines (`832` tested + `36` Z + `89` E) appear in `PLAN.md`'s appendix with 0 missing, 0 extra, and 0 duplicates. (`v2\FEATURES.md:29` still says `87 new in v2 (E)` instead of `89` — **N2**.)
- **Group percentages and Cost table:** All 17 group headers match their step sums exactly (total 125 steps = `790%`; 52 built, 79 remaining = `461%`; fixes `263%` / `154%`; real checks `45%` / `40%`). Two small table errors (**S5**):
  1. In the Cost table's "Still to do" column, briefs is `144` (`12 × 12%`), but G11 (steps 81–82) is already built, leaving **11** remaining groups (`11 × 12 = 132%`, column total `787%`), unless G13 is counted as 2 briefs (which would make "All of v2" 18 briefs, not 17).
  2. The `Lines` column of steps 56 (`41` vs `42` in appendix) and 59 (`16` vs `18` in appendix) was not incremented when `B058` and `B023–B024` moved there (plus pre-existing count mismatches on steps 38, 62, 63, 69, 72). Also note that G6/G6b repurpose the `Lines` column to mean expected program lines rather than FEATURES line count (explained in G6's intro, though G6b's table header says only `Lines`).
- **Is the table "what each step needs" true?** **Ordering holds for all 79 unbuilt steps** (`plan_order.py` passes and every real dependency across G6, G6b, and G7–G16 is built earlier), **but several G6 rows omit direct dependencies** (**S5**):
  - **Step 114** lists only `flows.reads, engine.patterns`, omitting **step 41** (`Hooks.around`, `engine.phases.CantStart`) and **step 113** (`flows.gates.run_all`, which step 114 wraps with `stash.away`).
  - **Steps 115, 116, 43, 44, 117, 118** omit direct G6 imports (`113`, `114`, `125`, `41`, `42`) that are only transitively implied via other listed steps (safe in the current order, fragile if steps are reordered later).

---

## 4. `v2\SPEC.md` as changed with the brief (3.5, 4.2–4.4, 5.5, 5.11–5.12, 13)

Most of the recent edits agree well with `PLAN.md` and `RECIPE.md` (`3.3` cut-short approval retries, `4.2–4.4` new module split all under 1,500 lines, `5.11` E85/E88, `13` `state\stash\<name>\` and emulator network disclosure). Remaining disagreements:

- **SPEC 5.5 vs RECIPE 2.3, RECIPE 4.1, and `flows\reads.py` (`M3`):**
  1. `SPEC 5.5` now says a new strict app's guide book asks whether the other family may check it ("On" pre-chosen, except nothing chosen for `strict_from`, where approving without a choice is refused). Because `RECIPE 4.1` runs **plan check (stage 3) before the guide book (stage 4)** while `gemini_checks` is still off (`approval.py:386`, `reads.py:868-870`), every new strict app's plan check is recorded as `"skipped"` before the user ever chooses — and never runs even if they turn checks on in the guide book.
  2. `RECIPE 2.3` was not updated to match `SPEC 5.5`: it still says *"for a new strict app, the guide book says it will be checked (3.2) and the switch can turn checks off"*, omitting `strict_from` and the new rule that work on a non-strict app whose proposal/attachments name a strict app stays on Claude with checks skipped.
  3. Related code trap in `v2\thinkerer\flows\reads.py:39`: `CHECK_PHASES = ("plan_check", "brief_check", "final_check")` omits `group_check` and `fix_check`, so once step 118 runs, `reads.guard` will refuse Gemini group/fix checks on a strict app even when `gemini_checks = True`.
- **SPEC 5.11 E89 (`M2`):** Same omission of RECIPE 21.4's multi-user app clause as in `FEATURES.md` E89.
- **Small internal/recipe sync nits (`N1`):**
  - `SPEC 5.12:841` cites `5.4 (Strict off brings the data files back into the copy)` — wrong section number; that rule is in `SPEC 8.2`.
  - `SPEC 3.5:237` describes `list.json` as `[{from, to}]`, while step 114 rule 6 stores `pid`, `at`, and `kept` there too.
  - `SPEC 3.5:238` adds `written_by`, `checks`, `questions`, `gaps`, `problems`, `left_out` to `item.json` pointing to `(5.11)`, while `SPEC 5.11:772-777` still lists only 6 keys.
  - `SPEC 4.4` still omits `flows\approval.py` (named in `SPEC 3.5`).
  - `SPEC 13` notes that the Android emulator keeps v1's PC network (matching P43 and the user's decision), while `RECIPE 14.4` does not mention this caveat yet.

---

## 5. The brief fix of step 35 (RECIPE 6.3; `git show 69dc11c`)

- **Is the changed test right?** **Yes.**
  - `v2\tests\acceptance\test_step35.py:138-142` (`test_an_app_named_in_an_idea`, which tests strict app `demo`) now asserts `spec.writable` contains only the proposal file and not `ideas\learned.md`.
  - `v2\thinkerer\flows\proposal.py:331, 470-472` skips `ideas.ensure_learned` and excludes `learned.md` from `_writable` when `task.privacy == "strict"`. Checked `engine\phases.py:320-337`: `phase.setup` runs before `phase.writable`, so late-attached strict files that flip `task.privacy = "strict"` in `_setup`/`_revise_setup` are caught too.
  - `v2\tests\test_proposal.py:883-896` (`test_a_strict_run_cannot_write_the_notes`) verifies both `propose` and `revise`, confirming `learned.md` *is* writable for a normal task and *not* in `writable` or `wrap_up_writable` once a strict-named attachment is added. All 85 tests across `test_acceptance_manifest`, `test_step35`, `test_proposal`, `test_gates_of_g6`, and `test_plan_order` pass.
  - Two minor nits (**N3**): `test_step35.py` itself no longer has an assertion that a *non-strict* `propose` run still includes `learned.md` in `spec.writable` (only `test_proposal.py` tests that now), and `CATCHES.md:202` was not updated to note that `test_step35.py` was changed in a brief fix (RECIPE 6.3 item 3).
- **Is the hash right?** **Yes.**
  - Computed SHA-256 of `v2\tests\acceptance\test_step35.py` with `\r\n` read as `\n`: `98fdc813012f5110b5505e168433b16ca46117de6d757ffedc78cc2a8de1998f`.
  - `v2\tests\acceptance\MANIFEST.json` matches digit for digit, with root `"sealed": true` and `test_step35.py` sealed; `test_acceptance_manifest.py` passes.

---

## Must findings

### M1. `v2\checks\open_points.py:29, 88-112` — silently misses open musts and unanswered user questions in ordinary Markdown
- **Case (ordinary use):** A checker writes an open must as an asterisk bullet (`*`), numbered item (`1.`), bare bold line, two findings on one line (`M1 and M2`), a bulleted `(must)` under a neutral `## Findings` heading, or a table row alongside one recognized finding; or writes a 3-column fix-check table with a location column before `insist`; or writes a user question quoting `the user (2026-12-26)` in the question text; or two questions exist and the user answers only question 1.
- **What goes wrong:** Verified on temporary files: `open_points.py` returns `[]` (exit 0, "Nothing is open"), silently hiding open musts and unanswered user questions and defeating RECIPE 21.1.
- **Fix:** Accept `[*+-]` and numbered prefixes in `_NAMED` (or warn on any `M\d+`/`S\d+` line not recognized), parse all `names` (not only `names[0]`), support table rows and multi-column fix-check rulings, treat bulleted findings with no weight under neutral headings as `odd` (not only `#` lines), match `_THE_USER` only on answer lines *after* a question rather than inside the question itself, and track per-question answers (or require explicit "all" / question numbers).

### M2. `v2\FEATURES.md:158` (E89), `v2\SPEC.md:759` (5.11), and `v2\steps\G6-brief.md:485, 513` (step 115) — E89 drops RECIPE 21.4's multi-user clause and collapses `should` findings into nits
- **Case (ordinary use):** (a) v2 builds an app whose proposal says other people will use it too (RECIPE 21.4 explicitly includes what those users would really do as ordinary use), or (b) a checker finds an ordinary `should` (missing test, misleading name — RECIPE 7.1) that has no runtime failure case.
- **What goes wrong:** E89 and SPEC 5.11 omit the multi-user sentence, and step 115 uses one constant `checks.WEIGHT` for all check prompts, instructing checkers to treat multi-user issues as nits; E89's *"Anything else is a nit and gets no rule, test or code"* also tells checkers to discard ordinary `should` findings.
- **Fix:** Add RECIPE 21.4's multi-user sentence to E89, SPEC 5.11, and `checks.WEIGHT`, and replace *"Anything else is a nit"* in E89 with RECIPE 21.4's wording (*"What needs an attacker, a run that cheats on purpose, or a file edited by hand in a strange way is a nit"*), preserving `should` findings under RECIPE 7.1.

### M3. `v2\SPEC.md:543-549` (5.5) vs `v2\RECIPE.md:107-112` (2.3), `v2\RECIPE.md:187-196` (4.1), and `v2\thinkerer\flows\reads.py:39, 868-870` — new strict apps skip their plan check before the guide book asks, and `reads.py` lacks `group_check`/`fix_check`
- **Case (ordinary use):** The user approves a new strict app (or an app marked `strict_from` because its idea named a strict app). Stage 3 (`plan_check`) runs before Stage 4 (`guide`), while `gemini_checks` is still off (`approval.py:386`, `reads.py:868-870`).
- **What goes wrong:** `plan_check` is recorded as `"skipped"` (not owed) before the user sees the guide book's switch, so even after the user approves checks in the guide book, the plan is never checked. `RECIPE 2.3` also still contradicts `SPEC 5.5` (omitting `strict_from` and the skip for non-strict work naming a strict app). In addition, `flows\reads.py:39` sets `CHECK_PHASES = ("plan_check", "brief_check", "final_check")` without `group_check` or `fix_check`, which will block Gemini group/fix checks on strict apps with `gemini_checks = True` once step 118 runs.
- **Fix:** Decide and document in both `SPEC 5.5` and `RECIPE 2.3` whether a new strict app's pre-guide `plan_check` is intentionally skipped (noted in the report) or marked owed and run after guide approval if the user turns checks on; sync `RECIPE 2.3` with `SPEC 5.5` on `strict_from` and non-strict work naming a strict app; and add `group_check` and `fix_check` (and `unstuck` if covered by `gemini_checks`) to `reads.CHECK_PHASES` in step 118/46.

---

## Should findings

### S1. `v2\tests\journal_gate.py:55, 87, 92-98, 117, 125, 169` — unseen writes to followed files and keyword-argument crash
- **Verified gaps:** `journal_gate.py` does not see `shutil.copy2`/`copytree`/`rmtree` (used by `store\attachments.py`, `store\ideas.py`, `flows\approval.py`), `files.open_log`, relative paths (`n = 0`), temp roots without `state\`, writes through `mock.patch(..., wraps=...)` (`_callers()` stops at `mock.py`), or off-target writes inside an `APART`-listed function.
- **Verified false failures:** Keyword arguments to `files.write_bytes`/`unlink`/`rename`/`append_line` raise `IndexError`; `_off` is global instead of thread-local; `FOLLOWED` matches all of `projects/<app>/.+` including `work/<id>/app/...`, `.tries/`, and `steps/acceptance/`, which will trip G6/G6b helpers unless scoped or explicitly listed.
- **Fix:** Bind arguments via `inspect.signature` or support kwargs in `_guarded`, resolve paths before `_followed`, patch `files.open_log` (and consider guarding `shutil.copy2`/`rmtree` on followed paths), skip `mock.py` in `_callers`, make `_off` thread-local, and scope `APART` entries to their target file patterns.

### S2. `v2\checks\open_points.py:72-125` — stops good work on clean checks, fenced code blocks, and undated user answers
- **Verified:** A clean check file (`- Nothing to change.`, `## Questions for the user` -> `none`) fails with `no finding and no ruling was found in it`; a fenced code block quoting a finding triggers a false open must; a user answer without `(YYYY-MM-DD)` is never recognized as answered.
- **Fix:** Accept an explicit `- Nothing to change.` / `no findings` marker as a valid clean check, ignore fenced code blocks (` ``` `), and document the required user-answer format in RECIPE 21.1 / 20.6.

### S3. `v2\checks\plan_order.py:20, 23, 45, 50, 94` — false `makes` extraction and rejections of valid G9/empty needs
- **Verified:** `_FILE.findall(row[3])` treats any `place\mod.py` mentioned in a step's description as something that step *makes*, allowing misordered references to pass. Conversely, `plan_order.py` rejects valid 3-part modules (`web.views.home`, needed for G9), rejects `none`/`—` in `Needs`, and rejects ASCII hyphen ranges (`90-96`).
- **Fix:** Allow multi-segment module paths (`(?:PLACES)(?:\.\w+)+`), allow `none`/`—` as empty needs, accept `-` alongside `\u2013` in ranges, and mark made modules distinctly (or parse only the leading/explicit module list) so mentions of other steps' files don't count as `makes`.

### S4. `v2\tests\test_gates_of_g6.py:105-138` — `SaysIfPrivate` misses direct `Stage(...)` calls and risks cross-package name collisions
- **Verified:** `SaysIfPrivate` misses direct `Stage(...)`/`notify.Waiting(...)` calls, aliased `Thing` imports, and future stages in `flows\needs.py` (blanket `("flows/needs.py", "")` exemption). Because it scans all of `v2\thinkerer\` by bare class name, defining any `Thing` subclass named `Work`, `Plan`, or `Item` breaks unrelated calls across `store\`, `engine\`, `web\`, and `migrate\`. Passing `key=` by keyword also breaks `NEVER_PRIVATE` lookup.
- **Fix:** Check `Stage(...)` and `notify.Waiting(...)` calls too (or restrict `Stage` construction to `registry.make`), resolve subclass names per-module or restrict scanning to `flows\`, read `key=` from keywords as well as `args[0]`, and replace the blanket `flows/needs.py` exemption with per-stage reasons.

### S5. `v2\PLAN.md:19, 179-200, 451-462` — incomplete G6 rows in "what each step needs", stale `Lines` counts, and off-by-one remaining briefs
- **Verified:**
  - Step 114's Needs row (`flows.reads, engine.patterns`) omits **41** (`Hooks.around`, `CantStart`) and **113** (`flows.gates.run_all`), both directly used/edited by step 114 in `G6-brief.md`; steps 115–118 and 43–44 also omit direct G6 imports that are only transitively ordered.
  - Cost table "Still to do" counts `144` (`12 × 12%`) for briefs, though G11 (81–82) is already built, leaving 11 groups (`132%`, total `787%`).
  - Steps 56 (`41` vs `42`) and 59 (`16` vs `18`) still have pre-move `Lines` counts after receiving `B058` and `B023–B024` (and steps 38, 62, 63, 69, 72 also differ from their appendix counts).
- **Fix:** Add `41, 113` to step 114's Needs row (and direct G6 dependencies to 115–118), reconcile the remaining-briefs count (`132%` or explain the 12th brief), and update the stale `Lines` cells.

### S6. `v2\RECIPE.md:470-476` (8.2) and `v2\RECIPE.md:1291-1297` (21.4) — wording tension on hostile inputs and "cheating on purpose"
- **Where:** `RECIPE 8.2` still asks every brief for rules against *"a hostile or huge input... a 2 GB file, a name with `..` in it, or a page with a script"*, clashing with `21.4`'s *"A brief keeps to the same: it has no rule and no test for such a case alone."* And `21.4`'s *"a run that cheats on purpose"* could be misread by a checker as downgrading ordinary LLM shortcuts (weakening tests, editing protected files, writing `Status: APPROVED`, requesting unsandboxed commands).
- **Fix:** Narrow `RECIPE 8.2` to outside inputs the app meets in ordinary use (internet text, user-attached files, another program's output, or multi-user input), and add a parenthetical in `21.4` noting that ordinary model mistakes (skipping tests, writing `Status: APPROVED`, disabling the sandbox) stay musts while deliberate host/emulator exploits are nits.

### S7. `v2\steps\G6-brief.md:450` (step 42, rule 4) — `Makes`/`Needs` formatting friction
- **Where:** Step 42 rule 4 states *"a step whose line has text and no backticks is a problem: 'Needs names nothing in backticks'"* right after allowing `none`, and keeps `Files:` separate from `Makes:`.
- **Fix:** Explicitly exempt `none` from the no-backticks error, and clarify in `plan_format.md` (or count `Files:` paths as `Makes`) so a planner doesn't burn a retry by listing a file under `Files:` without repeating it in `Makes:`.

---

## Nit findings

### N1. `v2\SPEC.md:237-238, 336, 772-777, 841` and `v2\RECIPE.md:190, 297, 868` — minor cross-reference drift
- `SPEC 5.12:841` cites `5.4` for "Strict off brings the data files back into the copy"; it is `SPEC 8.2`.
- `SPEC 3.5:237` says `list.json` is `[{from, to}]` (step 114 rule 6 also stores `pid`, `at`, `kept`); `SPEC 3.5:238` lists 12 `item.json` keys under `(5.11)` while `SPEC 5.11:772-777` lists 6; `SPEC 4.4` omits `flows\approval.py`.
- `RECIPE 4.1` (Plan gate), `RECIPE 5.1` (v2 gates table), and `RECIPE 14.4` (Android emulator network note) don't yet mirror 21.2, 21.3, and `SPEC 13`.

### N2. `v2\FEATURES.md:29` — stale E-line count
- Says `and 87 new in v2 (E)` after adding `E88` and `E89`; should say `89` (957 total).

### N3. Step 35 brief fix (`69dc11c`) — minor test/log notes
- `v2\tests\acceptance\test_step35.py` no longer has a positive check that a non-strict `propose` run includes `learned.md` in `spec.writable` (still tested in `v2\tests\test_proposal.py:890`).
- `v2\steps\CATCHES.md:202` has no follow-up note that `test_step35.py` was updated as a brief fix (RECIPE 6.3 item 3).

---

## What I didn't read
- The rest of `v2\steps\G6-brief.md` outside steps 41–44, 113–116, and 123–125 (Part 1 covers the full brief and its acceptance tests).
- The G6 acceptance tests (`test_step41.py` through `test_step125.py` — Part 1's scope).
- The full test suite (`python v2/tests/run_all.py 12`): ran the targeted test files for Part 2 instead (`test_acceptance_manifest`, `test_step35`, `test_proposal`, `test_gates_of_g6`, `test_plan_order`, `test_features`).

## Not verified
- Full-suite run (`python v2/tests/run_all.py 12`) was not executed in this check (no code was changed).
- Every non-G6 row of `PLAN.md`'s "what each step needs" table was checked for ordering against `PLAN.md`/`SPEC.md` descriptions rather than against future (not-yet-written) briefs for G6b–G16.

## Questions for the user
none

---

## Claude's answers (2026-12-27)

- **M1: fixed.** `open_points.py` reads every form named here (other bullets, numbers, bare bold, two names on one line, `(must)`, table rows, a verdict in any column), and a name that starts a line and gets no weight anywhere is listed as unreadable, so a new form can't hide one. A question that quotes an older decision isn't answered by it, and "The user (<day>) on 1 and 3" answers those two alone. `test_other_ways_to_write_a_must`, `test_each_question_by_itself`.
- **M2: fixed** in E89, SPEC 5.11 and step 115, rule 7: the sentence about apps that other people use too, and should and nit as RECIPE 7.1 has them. `checks.WEIGHT` stays one text; the sentence says when it holds ("if the proposal says ...").
- **M3: fixed.** Nothing about a new strict app goes to the other family before the user has said yes, so the plan's check stands as skipped until then. The yes in the guide book makes it owed, and the first group's check reads the plan with it (SPEC 5.5, steps 43 and 116, with a test there). RECIPE 2.3 follows SPEC 5.5 now. `reads.CHECK_PHASES` is in step 118.
- **S1: fixed,** but for two parts. Arguments by name, a mock around the program, `shutil.copy2`, `copytree` and `rmtree`, and switching it off in one thread alone; a build's own files (`app\`, `repo\`, `.build-env\`, `.build-cache\`, `.trial\`, `.check\`, `.tries\`) need no lock, since no action names them, so the brief's lines for `APART` are gone. Not a problem: `open_log` writes logs, the program's paths are never relative, and the data folder always has `state\`; an exception in `APART` for one file of a function would add words for a mistake nobody has made. Tests in `test_gates_of_g6.py`.
- **S2: fixed.** A check that says it found nothing is fine, and what stands between ``` lines is skipped. The user's words without a day stay unrecognised on purpose: the question is then listed once too often, never too seldom. The form stands at the top of the program, and RECIPE 21.1 says so. `test_an_example_and_a_check_without_findings`.
- **S3: fixed** for the views of G9, `none` and a plain hyphen (`test_what_g9_needs_to_say`). Not a problem: a file that a row only mentions. Of all modules that two rows name, one isn't there yet (`flows.build`, steps 125 and 45), and 125 comes first.
- **S4: fixed.** Only modules in `flows\` are looked at, so a class of the same name elsewhere is none; `Stage` is made by `registry.make` alone, which passes `private` on; `key=` is read by name too. Not a problem: `needs.py`'s exception for all of its stages. Its words are the program's own, and `NOTICES` holds a sentence for each that isn't.
- **S5: fixed.** The rows of steps 114 to 118, 43 and 44, and the counts of the seven steps that aren't built. The table of costs had 132 for the briefs already (a9615bb).
- **S6: fixed.** Silent question 2 asks for a text from the internet, a file of the user's or another program's output, and 21.4 says what cheating on purpose is.
- **S7: fixed.** `none` is no problem, and a path under `Files:` counts as made.
- **N1, N2, N3: done:** the wrong numbers and lists in SPEC, a pointer in RECIPE 4.1, 5.1 and 14.4, the count in FEATURES, a line in the catch log. `test_step35.py` stays as it is, since `test_proposal.py` holds the other half.
