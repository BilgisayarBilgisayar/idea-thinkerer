# Fix check of G5 — Part 2 (ideas, taste and learning; the web pages; Recipe 1.5; G6's split)

Checked by **Gemini Neon** (2026-12-26) as the other family under `v2\RECIPE.md` sections 7.3, 7.4, 13.2, 20.4 and 20.6, and `v2\steps\G5-fix-check-prompts.md` (Part 2). No repository file was changed except this check file; no commit was made.

---

## What was read and run

- **Recipe, findings, answers and process:** `v2\RECIPE.md` (whole, focusing on sections 7, 13.2, 20.4, 20.6), `v2\steps\G5-fix-check-prompts.md`, `v2\steps\G5-check-A.md` (findings, fixer's answers, and conductor's rulings), `v2\steps\G5-check-C.md` (findings and fixer's answers), `v2\steps\PROCESS.md` (gaps, trials X1 and X3).
- **Commits read in full:** `git show a6c6522` (Part A fix — code, prompts, docs, and tests), `git show 9439d08` (Part C fix — Python, TypeScript, docs, and tests), `git show b4d8c32` (Recipe 1.5 in `RECIPE.md`, `SPEC.md`, `FEATURES.md`, `PROCESS.md`), `git show a92dcf7` (G6's split in `PLAN.md`, `SPEC.md`, `PROCESS.md`), plus `git show --stat 896ba5a` (Part B summary for cross-part interfaces).
- **Surrounding code read for verification:** `v2\thinkerer\flows\{proposal,approval,learn,wishes,shelf,taste,suggestions,reply,needs}.py`, `v2\thinkerer\store\{journal,apps}.py`, `v2\thinkerer\web\{routes,server}.py`, `v2\web\src\{dom,app}.ts`, `v2\web\src\map\stage.ts`, `v2\prompts\{propose,revise}.md`, `v2\tests\acceptance\test_step35.py`, `v2\PLAN.md`, `v2\SPEC.md` (4.2, 5.11), and `v2\FEATURES.md` (all G6/G6b IDs).
- **Tests and probes run:**
  - Full suite: `python v2/tests/run_all.py 12` — **OK: 2737 of 2737 tests ran, 3 skipped, 0 of 166 parts failed, 130 s**.
  - Live adversarial probes on temp folders (Python for Part A's M2 power cuts, strict-app attachments/wishes, M8 `rules.json`-only strict app, S3 play/`just_write` races, and `BUSY` -> `link_found`; WSL Node 26.14 for `app.ts:321`; real headless Edge for `dom.ts` `<select>` and radio redraws).
  - Eight single-rule mutations in throwaway temp copies (distinct from the ones named in the answers), run against unit, neighbor, and acceptance test suites (6 survived, 2 killed).

---

## Rulings on findings: accept or insist

### Part A (`a6c6522`, `G5-check-A.md`)

| Finding | Severity | Ruling | Notes / verification |
|---|---|---|---|
| **M1** | must (`safety`) | **accept** | Original cases (new-app proposal naming strict app, deleted strict-app proposal, broken `projects.toml`) and strict app known by `rules.json` alone all stay out of `_decisions_block` and `_mark_learned`. See conductor's question below on removing `learned.md` from `spec.writable`, and **NF1** for clean idea lines with strict-named attachments/wishes. |
| **M2** | must (`safety`) | **insist** | Dead `revise` runs writing `REJECTED`/`APPROVED`/`DONE`/`""` are fixed, **but `_ask_again` breaks power-cut user approvals after `REVISE -> take_back -> approve`** (see concrete cases below). |
| **M3** | must | **accept** | Windows reserved device names (`Con`, `nul`, `COM1`, `Lpt9`) are in `taken` via `attachments.DEVICES` and get `-2.md`. |
| **M4** | must (`safety`) | **accept** | `wishes.Guessing.things` sets `private=private(line)` and `Guessing.tasks` sets `privacy="strict"` via `learn.strict_said(ctx)` (fails closed on broken `projects.toml`). See **NF1** for clean line + strict play-noted points. |
| **M5** | must (`safety`) | **accept** | `wishes._settle`, `proposal._settle`, `proposal._revise_settle`, and `proposal.link_found` acquire `journal` first and return `registry.BUSY` on timeout; verified `propose` `BUSY` on an `APPROVED` file is still reset to `PROPOSED` by the next `link_found`. Lock order is acyclic (see below). |
| **M6** | must | **accept** | `wishes.for_user(ctx, key)` is now the single public view used by Needs you, `answer`, `change_answer`, `just_write`, `_play_spec`, and `_play_settle`; verified `asked(for_user(ctx, key))` matches Needs you after pretend tries run out. |
| **M7** | must (`safety`) | **accept** | `shelf._settle`, `taste._settle`, and `learn._settle` acquire `journal` first and return `registry.BUSY` on `files.Locked`. Lock order is acyclic. |
| **M8** | must (`safety`) | **accept** | Verified subfolder (`<app>\src`), old folder (`D--Old-hush`), `rules.json`-only strict app (missing `app.json`), `[learn] never`, broken `projects.toml`, and Take-it-back on a deleted note: all stay hidden in `waiting` and refused in `keep` (even in user's own words), and drop on the next `collect`. See mutation survivor `M-A3` (`bar.exact` in `bar.mark`). |
| **S1** | should (`safety`) | **accept** | `Proposals.things`, `_revisions`, and `Proposals.tasks` use `learn.strict_said(ctx)`, plus the bonus fix on `reply.Replies.things`. Note: see **NF1** for clean line/proposal with strict-named attachments or wishes. |
| **S2** | should | **accept** | `test_an_audit_setup_is_not_revised_here` holds the guard. |
| **S3** | should | **accept** | **Note:** two small edges remain in `wishes._play_settle` (`wishes.py:904-916`): (1) if the play reply arriving after `just_write` had only `Answers:` and no `Noted:`, `if w.skipped and heard_in.noted:` is false so `NOT_TAKEN` is omitted (`NF5`); (2) if `just_write` races between reading `stored = for_user(...)` (line 904) and entering `journal.action(...)` (line 908), `_play_settle` still declares `[target]` in `paths` even though it writes nothing, causing `journal.can_take_back` on `just_write` to return `"A later change built on it"` (reproduced on a temp folder). |
| **S4** | should | **accept** | `_playable`, `reply._idea_line`, and `Proposals.things` all handle quoted inbox lines and `ideas.links(ctx)`. |
| **S5** | should | **accept** | `_play_spec` uses `for_user`, and the two mutation tests are added. Agree with "not a problem" on `counts` outside the lock (see below). |
| **S6** | should | **accept** | `test_the_earlier_section_is_in_the_history` initializes git with no `if`; `spec.deny` is checked in both `test_shelf` and `test_taste`. |
| **S7 / Q3** | should | **accept** | `shelf.add` deduplicates against proposals' `inbox_line` and `title`; `shelf._settle` drops offers naming a strict app via `strict_said`. |
| **S8** | should (`safety`) | **accept** | `suggestions.yes` re-checks `_withdrawn` inside the action; both previously surviving strict filters in `learn.py` now have tests. |
| **Q1** | — | **accept** | `wishes._attached` and `guess.md` include up to 40 attachment names + 200-char notes fenced, no tools/file opens, skipped for strict ideas and strict-named entries. Minor note in **NF5** (`note=None` stringifies as `"None"`). |
| **N1–N4** | nit | **accept** | Trailing word boundary in `_mark_learned` (agree with leaving earlier-decision reuse alone), `bool` check in `_an_answer`, `_spliced` trailing spaces, ASCII `_number`, resolved `_repositories`, and `use_text` filtering all look right. |

#### Why M2 is **insist** (`safety`)
`v2\thinkerer\flows\proposal.py:81-108` (`_set_by_a_button`, `_ask_again`) checks only `app.approving is not None` and `journal.actions(ctx)`. That misses two real power-cut windows in user approvals after `ask_changes` (`seen["a.md"] = "REVISE"`) -> `journal.take_back` -> `approval.approve`:
1. **Power cut in `approval._into_app` after `rewrite` sets `Status: APPROVED` and before `files.unlink(HALF)` + `journal._write`:** `proposal.FLOW.finish_approvals` (`_after_noting`) runs `note_decisions` before `finish`. Because `app.approving` is `None` (existing-app approvals use `state\approval.json`, not `app.approving`) and no `action.json` exists yet, `_ask_again` logs a false `"Not decided by you"` warning/commit and reverts `projects/demo/proposals/a.md` to `Status: PROPOSED`. Then `finish` runs `_settle`, sees `PROPOSED`, and calls `_into_app` a second time — **duplicating the user's approval note** in both `projects/demo/proposals/a.md` and `projects/demo/work/a/PROPOSAL.md` (reproduced: `status=APPROVED, note_count=2, work_note_count=2`).
2. **Power cut right after `files.unlink(HALF)` (in `_into_app`) or right after `apps.save_app` clears `approving` (in `_set_up`), and before `journal._write` writes `action.json`** (remember `journal._record_after` walks and hashes every file in `projects/<name>` in between): on the next pass, both `HALF` and `app.approving` are gone and there is still no `action.json`. `_ask_again` **silently reverts the completed approval back to `Status: PROPOSED`**, and `finish` does nothing because no marker remains. Reproduced for both:
   - Existing app: `projects/demo/proposals/a.md` reverted to `PROPOSED` while `projects/demo/work/a/item.json` (`work_exists=True`) and the `"Approved"` timeline entry remain orphaned on disk.
   - New app: `projects/piano/proposals/a.md` reverted to `PROPOSED` while the new app `piano` and `work/a/item.json` already exist and `ideas/proposals/a.md` was already deleted (leaving the new app unable to build under step 42's rule that work builds only while its proposal says `APPROVED`).

**Direction:** In `_ask_again`, do not revert `Status: APPROVED` when `state\approval.json` (`approval.HALF`) names `(p.app, p.stem)` or when `projects/<app>/work/<stem>/item.json` already exists (no run can write `state\approval.json` or `item.json`).

---

### Part C (`9439d08`, `G5-check-C.md`)

| Finding | Severity | Ruling | Notes / verification |
|---|---|---|---|
| **M1** | must (`safety`) | **accept** | Verified `shownBy`, `drawBox`, `choose`, `half`, and `forget` in Node and real Edge across CRLF `<textarea>`, lone `\r`, single-line `<input>`, `number`, `date`, missing `<select>` option, `badInput`, and radio groups. See **NF3** for the 2-redraw `crossed` reset edge case when a removed option/radio falls back to matching the server's empty/unchecked state. |
| **M2** | must (`safety`) | **accept** | `<select>` without a `value` attribute now tracks `record.value`, `record.given`, and `record.crossed` via `shownBy`; verified in Node and real Edge. |
| **M3** | must | **accept** | `App.moved(url)`, `places`, `owed`, and `clean` keep `shown` synced, stop the spurious 10s poll, send the real `at`, and never call `forget(form)` before the post-action view is drawn. See **NF2** for a new bug in `app.ts:321` when Back to another page races with `app.moved`. |
| **S1** | should | **accept** | `routes._apps` and `_app_of_idea` keep exactly one page reachable at every write/unlink point of `approval.approve`, and `apps._build` ensures `approving` is `dict | None`. See mutation survivor `M-C3` (`idea_key` fallback). |
| **S2** | should | **accept** | `server.static_file` checks `is_symlink()` and `is_junction()` at every component below `static\`. |
| **S3** | should | **accept** | `test_a_manual_that_is_a_link` and `test_a_header_sent_twice` now hold all three guards. |
| **S4** | should | **accept** | `board.test.ts` covers `1e999`, `-1e999`, and `null`. |
| **N1–N4** | nit | **accept** | Agree with leaving N1 (`after` only runs on validated paths) and N2 (`aria-pressed` toggle keeps stable accessible label); N3 (`renamed the map ...`) and N4 (`palace.ts` skips `glide(400)` while dragging) are cleanly fixed. |

---

## Rulings on "not a problem", doubts, and the conductor's question

### Part A
- **S5 `counts` outside the lock ("not a problem"):** **Agree.** `journal.action` must declare `paths` before taking the journal lock, and no question is shown before pretend answers are in; worst case is a missed hit count or a refused Take it back, never data loss.
- **Conductor's question — should a strict `propose`/`revise` run also lose `learned.md` from `spec.writable`, and `test_step35.py` change with it?:** **Yes — remove the permission and update `test_step35.py` as a brief fix (resealing `MANIFEST.json`).**
  - A strict `propose`/`revise` run reads a strict app's copy and records (`add_dirs`), while `learned.md` is injected into every future non-strict `propose`, `revise`, `guess`, `pretend`, `play`, and `suggest` prompt (including Gemini-eligible runs under `low`).
  - Keeping `learned.md` in `spec.writable` for `task.privacy == "strict"` relies only on prompt obedience (soft containment) rather than the write-gate hook (hard containment — Principle 4). Neither `propose.md` nor `revise.md` mentions writing `learned.md` outside `{{decisions}}`/`{{learn_clause}}`, so dropping `learned.md` from `_writable` (and skipping `ideas.ensure_learned` in `_reading`) when `task.privacy == "strict"` breaks no flow behaviour. Updating `test_step35.py:155-157` (`test_an_app_named_in_an_idea`, which tests strict app `demo`) to expect `[proposal_file]` only is a straightforward safety brief fix under RECIPE 6.3 / 7.4.
- **Conductor's other rulings on Part A doubts:**
  - `approval._strict_named` using `learn.strict_named` (including `rules.json`-only strict apps): **Agree.**
  - Hidden point remaining in `learn.json` / journal copies until next pass / 30 days: **Agree** (local-only, never read by any page or run).
  - What was kept in `about-me.md` / `learned.md` before an app turned strict: **Agree** (user-edited prose; handled by the Strict switch warning and links).
  - Hand-edited proposal after `REVISE` asked again: **Agree** (one extra click fails safe against a run deciding).
  - Power-cut approval after `REVISE -> take_back`: **Disagree — incomplete** (see M2 **insist** above).

### Part C
- **Four "known and accepted" doubts from the prompt:**
  1. *No `select multiple` without its own guard:* **Agree** (noted in `S2-brief.md` for step 73+; `isBox` already excludes `multiple`).
  2. *`static\` itself may be a link:* **Agree** (anyone able to replace `static\` can already replace the server code).
  3. *"This changed while you were writing" can be said once too often (line-end-only change, or typing on after an undrawn save):* **Agree** (fails safe; nothing is lost and one press sends).
  4. *After a save whose page can't be fetched, pressing again sends the same message twice:* **Agree** (unavoidable without server-side idempotency keys while the form keeps the user's words visible under `"Saved."`; edits are hash-guarded or idempotent).
- **Remaining Part C doubts (extra request on undrawn action; headless Edge `requestAnimationFrame` timer shim in palace test):** **Agree.**

---

## Hard-look checks: strict-app leaks, locks, and cross-part callers

### 1. What names a strict app (A: M1, M4, M8, S1)
Checked every path where a title, inbox line, note, attachment, wish, suggestion, or decision leaves for a prompt, notification, or shared file:
- **Covered cleanly:** `proposal._pending` / `_decisions_block`, `proposal.Proposals.things`, `wishes.Guessing.things`, `reply.Replies.things`, `wishes._attached` (for `guess.md`), `shelf._settle`, `learn.waiting` / `keep` / `collect` / `use_text` / `_prompt` / `_settle`, `suggestions.add` / `shown` / `yes` / `drop_private`, `approval._strict_named`.
- **One more hole found (`NF1` [must, safety]):** `proposal.Proposals.tasks`, `proposal._revisions`, and `wishes.Guessing.tasks` classify `task.privacy` using only `line` or `before`, ignoring **attachments** (`index.json` filenames/notes) and **wishes** (`wishes\<key>.json` user answers / play notes) that are then injected verbatim into `propose.md`, `revise.md`, `lineup.md`, and `pretend.md` on a `privacy="normal"` (Gemini-eligible) task.

### 2. The journal's lock (A: M5, M7)
Audited every `ctx.lock(` and `journal.action(` across `v2\thinkerer\`:
- Every settle that writes a journal-tracked file (`proposal._settle`, `proposal._revise_settle`, `proposal.link_found`, `proposal._ask_again`, `wishes._settle`, `shelf._settle`, `taste._settle`, `learn.collect`, `learn._settle`, `suggestions.add`, `suggestions.drop_private`, `approval._settle`, `approval.finish`) acquires **`journal` first**.
- The lock order forms a strict DAG: `journal` -> flow lock (`learn`, `shelf`, `suggestions`, `wishes-<key>`, `proposal-<stem>`, `app-<name>`) -> leaf locks (`about-me`, `inbox`, `known`, `attachments-*`, `timeline-*`, `rules-*`, `projects-toml`, `git-*`).
- No flow lock or leaf lock ever acquires `journal` inside it, and `history.commit` (`git-*`) runs outside `journal` in settles (and strictly inside `journal` -> `timeline` -> `git-*` in `journal.take_back`/`take_out`). **No deadlock cycle exists.**

### 3. Cross-part assumptions and callers
- **`wishes.for_user` / `wishes.asked`:** All internal callers updated (`wishes.py` only; no external module calls `wishes.asked` yet; `G5-brief.md` warns step 65 to call `wishes.asked(wishes.for_user(ctx, key))`).
- **`learn.strict_said` / `learn.strict_named` / `learn.strict_names`:** Called by `proposal.py`, `wishes.py`, `shelf.py`, `reply.py`, `approval.py`, `suggestions.py`. Circular imports are deferred inside functions; `mypy --strict` and all tests pass.
- **`shelf.add`:** Docstring requires caller to hold `journal` lock; both callers (`shelf._settle`, `learn._settle`) do.
- **`proposal.FLOW.finish_approvals` (`_after_noting`) vs Part B (`approval.py` S4):** `trigger.py:798` calls `finish_approvals`. Putting `note_decisions` before `finish` fixes the places where `a.md` is still `PROPOSED`, but breaks the post-`rewrite` / post-`unlink(HALF)` / post-clear-`approving` power-cut windows (see **M2 insist**).
- **`routes._apps` vs Part B (`approval.py`):** `routes.py` relies on `a.approving.get("copied") is True` (`apps._build` ensures `approving` is `dict | None`). Works cleanly with Part B's `approval._set_up`.
- **`app.moved` vs `pages/app.ts` and `stage.ts`:** `pages/app.ts` passes `app.moved` as `tools.push`, which `stage.ts:311` calls with `placeUrl(...)`. Works cleanly except for the `load(..., "stay")` race in **NF2**.

---

## Mutation checks on the fix's own rules (throwaway temp copy)

Eight single-rule mutations on privacy/data rules added or modified by `a6c6522` and `9439d08` (all distinct from the ones named in the answers), run against their unit tests plus neighboring/acceptance test files:

| # | Result | File & line | Rule removed | Why it matters |
|---|---|---|---|---|
| **M-A1** | **SURVIVED** | `v2\thinkerer\flows\proposal.py:299` | Drop `d.get('title')` from `private(f"{found.name}\n{d.get('title')}\n{text}")` in `_pending` | If a proposal's heading is edited after a decision is recorded, the old strict-app title in `decisions.json` leaks into `_decisions_block`. |
| **M-A2** | **SURVIVED** | `v2\thinkerer\flows\proposal.py:85` | Drop `act.kind in ("approve", "reject")` in `_set_by_a_button` | Any other journal action whose `after` hash matches the file would pass for an approve/reject button. |
| **M-A3** | **SURVIVED** | `v2\thinkerer\flows\learn.py:249` | Drop `bar.exact` from `parts` in `_strict`'s `bar.mark` hash | If a strict app's parent/repo folder changes (e.g. symlink/worktree into a repo) without changing `starts`/`words`/`said`/`never`, `learn_seen.json`'s `open` list isn't invalidated. |
| **M-A4** | **SURVIVED** | `v2\thinkerer\flows\wishes.py:911` | Drop inner `and not w.skipped` in `_play_settle` under `wishes-<key>` lock | A concurrent `just_write` between reading `stored` and taking the lock lets `_play_settle` still write `Noted` points onto the skipped file. |
| **M-A5** | **SURVIVED** | `v2\thinkerer\flows\proposal.py:123` | Drop `and p.kind != ideas.SETUP_KIND` in `note_decisions` M2 reset | An audit-setup proposal transitioning out of `REVISE` would be overwritten back to `PROPOSED` by `proposal.note_decisions`. |
| **M-C1** | **KILLED** | `v2\web\src\dom.ts:241` | Drop `if (before === null) node.checked = false;` for new radios | Caught by `dom.test.ts` ("a new one, that comes in before yours is looked at"). |
| **M-C2** | **KILLED** | `v2\web\src\app.ts:269` | Drop `&& !changed(form, before)` in `clean()` | Caught by `app.test.ts` ("words typed while they are sent stay"). |
| **M-C3** | **SURVIVED** | `v2\thinkerer\web\routes.py:124` | Drop `or a.approving.get("idea_key") == key` in `_app_of_idea` | `test_one_page_at_every_point` always has `inbox.json` linking `LINE -> clock.md`, so `stems` already holds `"clock"`; the `idea_key` fallback (needed when `inbox.json` has no link yet) is untested. |

---

## New findings in the fix's own code

### NF1 [must, `safety`] — Clean idea/proposal lines with strict-named attachments or wishes run as `privacy="normal"` and put strict names into prompts
- **Files:** `v2\thinkerer\flows\proposal.py:512, 598`, `v2\thinkerer\flows\wishes.py:988`
- **Reproduced case (temp folder):** Register strict app `quiet_lab` (title `"Night Watch"`).
  1. Add clean inbox line `"- A calendar dashboard"`, attach `night-watch-export.png` (note: `"from Night Watch"`), and settle a wish point `"Match Night Watch layout"` (or add it via `play` before `lineup`).
     - `proposal.FLOW.tasks` checks only `learn.strict_said(ctx)(line)` -> returns `Task("propose", ..., privacy="normal")` (Gemini-eligible under `low`), and `proposal._prompt` injects both `night-watch-export.png` and `"Match Night Watch layout"` into `propose.md` (and also includes `_decisions_block`).
     - `wishes.FLOW.tasks` checks only `learn.strict_said(ctx)(line)` -> returns `Task("wishes", ..., phase="lineup", privacy="normal")`, and `_lineup_prompt` injects `"Match Night Watch layout"` into `lineup.md`.
  2. Put a clean proposal `cal.md` in `Status: REVISE` with attachment `night-watch.png` (note `"from Night Watch"`). `proposal._revisions` checks only `private(before)` -> returns `Task("revise", ..., privacy="normal")`, while `_revise_prompt` injects `night-watch.png` and its note into `revise.md`.
- **Direction:** Have `Proposals.tasks`, `_revisions`, and `Guessing.tasks` run `strict_said` over the idea's/proposal's attachment names/notes (`attachments.load(...)`) and wishes text (`wishes.points_text(...)` / `w.points`) as well as `line`/`before` (matching `approval._start` in step 36).

### NF2 [must] — Pressing Back to another page while an island calls `app.moved()` crashes the page into `"This page couldn't be drawn."`
- **File:** `v2\web\src\app.ts:321`
- **Reproduced case (WSL Node 26.14):**
  1. Open `/app/Demo?tab=map` (`shown.at` is `{page: "app", query: {name: "Demo", tab: "map"}}`).
  2. Press Back to `/apps` (`back()` starts `load("/apps", "stay")`, fetching `/api/view/apps`).
  3. Before `/api/view/apps` returns, click a part on the still-visible map -> `app.moved("/app/Demo?tab=map&part=a")` increments `moves` and updates `shown`.
  4. `/api/view/apps` returns `{page: "apps", view: {list: ["Demo"]}}`. Line 321 checks `how === "stay" && hops === 0 && moves !== from && shown !== null` without checking `identity(where) === identity(shown.at)` (or tab), overwrites `where = shown.at` (`app`), and calls `pages["app"].draw({list: ["Demo"]})`.
  5. `pages["app"].draw` throws `TypeError`, caught by `draw()`, replacing the whole page with `"This page couldn't be drawn."` (`AFTER: "This page couldn't be drawn.Home" url: /app/Demo?tab=map&part=a`).
- **Direction:** Require `identity(where) === identity(shown.at)` (and matching `tab`) at `app.ts:321` — or have `app.moved` cancel/bump `wish` if a cross-page `stay` load is in flight and the user explicitly stayed on the island.

### NF3 [should, `safety`] — A second live redraw clears `record.crossed` when a removed `<select>` option or removed radio falls back to matching the server's empty/unchecked state
- **File:** `v2\web\src\dom.ts:223, 273` (`drawBox`, `choose`)
- **Reproduced live in real headless Edge:**
  1. `<select name="s" value="gone">` (initial value not in options -> `shown === ""`): user picks `"z"`, redraw 1 drops `"z"` (`node.value` becomes `""`, `record.crossed = true`). Redraw 2 arrives with the same `"gone"` / `["x", "y"]`: `before.value === record.value` (`"" === ""`), so `yours` is `false` and line 223 clears `record.crossed = false`. Clicking Save posts `{"s": ""}` with `"Saved."` and no `CROSSED` warning.
  2. `<input type="radio" name="pick">` (`a` checked): user ticks `c`, redraw 1 removes `c` AND unchecks all remaining radios (`pick = ""`), setting `crossed = true`. Redraw 2 arrives with the same `pick = ""` / `["a", "b"]`: `yours === undefined`, `drawnBefore === undefined`, `gone === false` -> `follows = true`, clearing `record.crossed = false`. Clicking Save posts with no `pick` and `"Saved."`, no `CROSSED` warning.
- **Direction:** In `drawBox` and `choose`, don't clear an existing `record.crossed` purely because a blank/unchecked control now equals a blank/unchecked server value; keep `crossed` until the user explicitly selects a valid value matching the server or submits/gets `uncross`.

### NF4 [should] — Six untested safety/data guards in the fix
- The six surviving mutations in the table above (`M-A1`, `M-A2`, `M-A3`, `M-A4`, `M-A5`, `M-C3`) each guard a real privacy or user-data invariant with no test that fails when removed.

### NF5 [nit] — Minor polish in `wishes.py`
- `v2\thinkerer\flows\wishes.py:528` (`_attached`): `f"{entry['name']}\n{entry.get('note')}"` formats `None` as `"None"` (use `entry.get('note') or ''`).
- `v2\thinkerer\flows\wishes.py:915` (`_play_settle`): `if w.skipped and heard_in.noted:` omits `NOT_TAKEN` when a play reply arriving after `just_write` had only `Answers:` and no `Noted:` (check `first.answers or heard_in.noted` or inspect parsed answers before `w.skipped`).

---

## Review of Recipe 1.5 (`git show b4d8c32`)

Checked `RECIPE.md` 20.4, `SPEC.md` 5.11, `FEATURES.md` E85, and `PROCESS.md` P34 against the rest of `RECIPE.md` (especially 4.2, 5.1, 7, 12, 13.2, 13.3, 20.4).

- **Clear?** Yes — well-scoped ("what a rule *relies on*, not every sentence about the code") and uses the same definition of safety as 7.1 and 19.2.
- **Can it be followed? Does it contradict another section?**
  - **No hard contradiction**, because the fallback (`or quoted from its source` / `"not known: take the safer reading"`) covers runs without shell or web access.
  - **Three small gaps worth tightening before G6:**
    1. **Read-only / wrong-OS runs:** In the app, `plan`, `brief`, and checker runs often have no shell (`shell=False`), internet off, or run inside Ubuntu's sandbox where Windows claims (junctions, CRLF, NTFS reserved names, PowerShell) cannot be tried out. A Linux trial on a Windows filesystem claim gives false confidence. Adding one line — *"a trial only proves the OS/runtime it ran on; where a run has no shell or can't reach the target OS/docs, quote the source/docs or write 'not known: take the safer reading'"* — makes it unambiguous and safe.
    2. **v2-centric phrasing in a two-use recipe:** 20.4 (`Python and its library, Windows, v2's own code`) and E85 (`also about Python or v2's own code`) read as v2-only, even though `RECIPE.md` governs apps built in Rust, Kotlin, TypeScript, Python, and MATLAB. Generalizing to *"the app's language/library, OS, or existing code (e.g. Python, Windows, v2's own code)"* fits both uses.
    3. **RECIPE 13.3 completeness (`PLAN.md` & `plan` prompt):** `SPEC.md` 5.11 and `FEATURES.md` E85 name `"the brief, check, fix and step prompts"`, omitting **`plan`** (even though 20.4 names `planner`), and `b4d8c32` didn't update `PLAN.md` (where step 44 still says only `outside programs quoted (E85)`, with nothing in steps 45, 115, 118, or 47). Adding a note to those steps (or to `build.py`/`checks.py`'s prompt rules) keeps `PLAN.md` in sync under 13.3.
- **Where it could cost much and bring nothing (13.2):**
  - **Re-trying already-tested v2/app internals on every step:** If builders and checkers run throwaway scripts every time they cite an already-tested internal helper (e.g., `files.safe` or `rules.strict_app`), it burns turns and quota for zero new evidence. Clarifying that **citing the exact function lines or an existing passing unit test counts as "quoted from its source"** — reserving new throwaway scripts for stdlib/OS/external behaviour or untested branches — keeps the cost near zero while catching every P19/P25/P34-class mistake.

---

## Review of G6's split (`git show a92dcf7`) and Trial X3 (`PROCESS.md`)

### 1. FEATURES coverage
- **Complete, zero losses, zero duplicates.** Old G6 (steps 41–48) pinned **145** FEATURES IDs. After `a92dcf7`, G6 + G6b (18 steps) pin **143** IDs and step 59 (`flows\audits.py`) takes the remaining **2** (`B023`, `B024`). Diff between `old G6` and `new G6 + G6b + moved-to-59` is empty, and no ID is duplicated anywhere in `PLAN.md`.

### 2. Dependencies — does any step need something built later?
Several appendix IDs and cross-step hooks still sit ahead of the step that builds their flow:
- **Step 42 (`Form and plan`, G6) pins step/report-phase IDs built in G6b:** `B031` (build steps in Ubuntu), `B035` (next unticked step with brief), `B036` (final report when every step is ticked), `B057` (report's `Folder name:`), and `S028` (`interrupted` passed to step prompt) belong in **step 45** (`Steps`) and **step 47** (`Final check, fix and report`), not step 42.
- **Step 115 (`Who checks, and the plan check`, G6) pins `G018`** (unstuck review after a step fails twice), while steps and unstuck aren't built until **steps 45–46** (G6b). `G018` belongs beside `G029` in step 46. (Likewise `G030`–`G031`, `G035`–`G036` include brief checks, which step 44 builds four steps later.)
- **Step 118 (`The group check and its fix`, G6) pins `E52`**, whose second half ("the final check waits for owed checks ... The report names at the top every check never made...") cannot be wired end-to-end until **step 47** (G6b).
- **Step 43 (`The guide book`, G6) vs Step 48 (`manual.py`, G6b):** `W014` (the guide run writes the visual manual and validates/records `manual.json`) is in step 48, five steps after `guide.py` is built in step 43 — fine if step 48's brief explicitly hooks `manual.py` back into `guide.py`.
- **Step 120 (`Failures that aren't the step's`, G6b) overlaps earlier steps on `E64`:** no-skip / non-empty-privacy gates are already in step 113's "Done when", brief-fix check/same-round rules are already in step 117, and report sections (`## Caught before green`) are already in step 119. Worth clarifying in the briefs which step pins which part of `E64`.

### 3. Is any of the 18 steps still too big?
With G5's observed 1.4x–2.5x overrun over brief guesses, **three steps stand out as likely over 400 lines:**
- **Step 113 (`flows\gates.py`, est. 350 lines):** Runs tests, 5 language checkers, privacy + key scan, "it starts" across 3 platforms (page HTTP probe, Android APK/emulator, Windows build + Ubuntu test), Android manifest permissions, test-count tracking, skip/silence scanners, and no-skip/non-empty-deny rules. Easily **550–700 lines** — strongest candidate to split (e.g., core runner/test/checker/silence gates vs platform start-gates + Android reach).
- **Step 48 (`flows\manual.py` + final-check pretend user in `flows\wishes.py`, est. 350 lines):** Bundles two unrelated modules. `SPEC.md` 4.2 already budgets `manual.py` alone at 350 lines (`W001–W008, W014, Z28`); adding the sandboxed final-check pretend-user runner in `wishes.py` (`E78`) will push step 48 past **500–600 lines**. Splitting `manual.py` and the final-check pretend user is a clean cut.
- **Step 42 (`flows\build.py`: Form and plan, est. 350 lines, 20 IDs):** Likely **500+ lines** unless the misassigned G6b IDs (`B031`, `B035`, `B036`, `B057`, `S028`) move to steps 45 and 47.

### 4. Trial X3 (`PROCESS.md`, "X3"): is the step choice fair?
- **What is well balanced:** 9 vs 9 steps (5+4 in G6/G6b on both sides), identical estimated size (**2,650 vs 2,650 lines**; 1,500 vs 1,450 in G6 and 1,150 vs 1,200 in G6b), same effort, fixed quantitative stop rule (40% fewer code lines opened, 25% fewer first-read tokens per 100 lines written, no more musts per 1,000 lines + 1), locked before G6's brief is written.
- **One real asymmetry to watch (or rebalance before G6's brief):**
  - **Without X3** carries **84 FEATURES IDs** and **4 of the 6 heavy v1-port / new-module steps** (`41` [21 IDs], `115` [21 IDs], `43` [10 IDs], `45` [14 IDs], `48` [10 IDs]), where builders must open large legacy v1 files (`buildenv.py`, `lab.py`, `manual.py`).
  - **With X3** carries **59 FEATURES IDs** and **6 of the 9 extension steps** that add to an existing module (`116` on `guide.py`, `118` on `checks.py`, `44`/`120`/`121`/`47` on `build.py`), where `map`/`show` shines most on already-large v2 files.
  - Because `with` is tilted toward v2-only extension steps and `without` toward v1 ports, the raw line/token comparison could partly reflect step kind rather than `reading.py`. Swapping two equal-sized pairs before G6's brief is written (e.g., `43` [without, 350] <-> `113` [with, 350], and `48` [without, 350] <-> `47` [with, 350]) keeps the 2,650 / 2,650 parity while balancing v1 ports vs v2-only extensions across both halves.

---

## Not verified

- **Part B's own code and diff (`896ba5a`):** Out of Part 2's scope (owned by Part 1); read only `approval.py` and `git show --stat 896ba5a` where it intersects with Part A (`note_decisions`, `_strict_named`) and Part C (`routes._apps`).
- **Real Claude / Gemini runs and real `.claude` folder:** Forbidden by check rules; no real model run or `v2\checks\real_check.py` was executed.
- **Unprivileged Windows file symlinks:** Tested Windows directory junctions (and `test_web_server` / `test_web_routes` skip file symlinks without Developer Mode/admin privileges).
- **Separate OS-process lock contention:** Verified lock ordering statically across all modules and tested concurrency via threads (`as_an_action_ends`, `journal_held`), not multi-process OS runs.
- **Interactive headed Edge behaviour:** Verified DOM/form/map logic in real headless Edge; did not visually inspect interactive dragging or animation in a headed window.

---

## Questions for the user

none

---

## Claude's answers (2026-12-26)

By Claude Opus 5.6 (the fixer of part 2). M2, NF1, NF2, NF3, NF5 and S3's second edge are **fixed**, and the six rules of NF4 have
their tests; none is "not a problem". The conductor has the question about `learned.md`. **How the tests were seen to fail:** each
rule was taken out by itself in a throwaway copy, and the tests named here failed there: 33 changes in `proposal.py`, 14 in
`wishes.py`, `learn.py` and `routes.py`, 24 in the pages' code and 4 in real Edge. Two changes in the pages' code made nothing fail:
`places.clear()` in `load` (an old line; closing the island clears them too), and noting a lost radio on one radio of its group
instead of on all (it comes to the same). The whole suite after the last change: 2,785 tests, none bad, 3 skipped.

### M2: fixed
- **What counts as the user's own APPROVED now** (`v2\thinkerer\flows\proposal.py`, `_by_a_button`, `_cut_short`, `_last_run`,
  `_ask_again`), when the proposal was last seen as REVISE:
  1. the mark of an approval that hasn't ended: `approving` in the app's `app.json`, or `state\approval.json`, naming this app and
     this proposal, in any capitals;
  2. the work the approval made, when its `created` is no earlier than the proposal's last revision;
  3. an approve or reject action with the same bytes, also no earlier than that. REJECTED has this one only.
- **Checked, not assumed:** no flow's `writable` holds anything in `state\`, an `app.json` or an `item.json`; `phases.protected` lists a
  work's `item.json` besides.
- **An approval from before the REVISE is no proof.** A dead run can write the old text again, byte for byte. So the time a revision
  begins is noted in the proposal's entry in `state\proposals.json` (`run`), and only what came later counts.
- **No revision starts** while such a mark names the proposal (`_revisions`), nor when its file changed after the task was made
  (`_revise_setup`). Else the mark could stand for a run's word.
- **Found on the way:** the ends of a propose and a revise run, and `link_found`, set back an answer the user gave by a button just
  before them. They keep it now.
- **Found on the way:** a revision that writes `Kind: audit setup` and dies kept its own APPROVED. It is set back now.
- **Tests** (`v2\tests\test_proposal.py`): `test_a_power_cut_in_an_approval_after_a_revise` (both windows, an app you have and a new
  one; before: the user's yes became PROPOSED), `test_a_dead_revision_cannot_put_an_old_answer_back`,
  `test_the_marks_of_other_approvals`, `test_no_revision_while_the_mark_of_an_approval_names_it`,
  `test_a_revision_that_was_taken_back_since_it_was_planned`, `test_an_answer_given_before_the_runs_end_was_seen`,
  `test_an_answer_given_while_a_revision_ends`.

### NF1: fixed
- **One question** (`proposal.names_private`): the line, the proposal's text, each attached file's name, note and source, the names in
  attached folders, all that is kept in the wishes (`wishes.words`), and whether the app itself is strict. What can't be read counts
  as private.
- **Who asks it:** the tasks of propose, revise, guess, line-up and pretend, and the choice of decisions a run is shown.
- **Asked again when the run is made** (`_setup`, `_revise_setup`), so a file attached after the task was made counts.
- A strict task still runs, on Claude.
- **Tests:** `test_proposal.test_what_makes_an_idea_or_a_proposal_a_strict_task`, `test_a_file_attached_since_the_task_was_made`,
  `test_a_decision_on_a_proposal_with_a_strict_apps_file`; `test_wishes.test_a_run_about_a_strict_apps_things_is_a_strict_one`
  (before: all of them `normal`).

### NF2: fixed
- **What changed** (`v2\web\src\app.ts`, `moved`): the island's move is the newest wish, so a page that is still on its way is dropped.
  Nothing is drawn again, so what you typed stays, and a page that fails can't take its place. The old line that drew one page's
  answer as another's is gone.
- **Another tab is another page** (`sameTab`). After Back the real map builds its address from the address bar, so its move then
  carries the other page's or tab's address, and that is where it leads.
- **The same for a link:** when you press a link and then the map before the page came, you stay on the map.
- **Tests** (`v2\web\tests\app.test.ts`): "app: you go on with an island while another page is on its way: you stay, and what you typed
  too" (Back and a link; another page, app and tab; one move and two; the page comes, fails, is gone or silent; before: "This page
  couldn't be drawn."), "app: a move under the address of another tab, as the map makes one after Back, leads to that tab".

### NF3: fixed
- **What changed** (`v2\web\src\dom.ts`, `drawBox`, `choose`, new `lost`, `holds`): a choice the page took away is kept apart from
  `crossed`, with what the box was left with. It is said at Save until you choose again, were told, or the form was sent. Until then
  the box stays empty: nobody chooses for you.
- **The same fault, twice more:** a radio you ticked that went without a word when the page had none ticked, or when the ticked one
  went too (`takeOut`). And radios without a `key`: with "b" gone, the tick of "b" went over to "c". A radio is used again only for the
  same `value` now, and a tick follows its value.
- **Tests:** in real headless Edge `test_web_browser.test_words_on_a_page_drawn_again` (select and radio, drawn twice more; before:
  "Saved." with an empty choice). In `v2\web\tests\dom.test.ts`: "your words: a choice that is no more is told of until you chose again
  or were told", "your words: a radio you ticked that is no more is told of the same way", "your words: a tick goes with its value, not
  with its place".

### NF4: fixed
| Rule | Test that fails without it |
|---|---|
| M-A1 | `test_proposal.test_a_decision_whose_title_was_changed_since` |
| M-A2 | `test_proposal.test_an_action_that_is_no_answer` |
| M-A3 | `test_learn.test_a_strict_app_that_becomes_a_worktree_takes_the_notes_out_of_sight` |
| M-A4 | `test_play.test_pressed_while_the_answer_goes_in` (the rule is in `_heard` now) |
| M-A5 | `test_proposal.test_an_audit_setup_keeps_its_word` |
| M-C3 | `test_web_routes.test_one_page_at_every_point_without_a_link` |

M-C3 had a reason to survive: the fixture wrote `Inbox-line:`, which is no field (it is `Inbox line:`). It is right now.

### NF5 and S3's second edge: fixed
- **NF5, `_attached`** (`v2\thinkerer\flows\wishes.py`): no note is no word. A file's source is asked about too.
  **Test:** `test_wishes.test_a_file_without_a_note_is_told_whatever_an_app_is_called`.
- **NF5, `_play_settle`:** a play that only answered points says "nothing was taken" too.
  **Test:** `test_play.test_just_write_it_says_so_whatever_the_play_said`.
- **S3:** the action names the idea's file only when it writes it (`_put_play`). When that turns out otherwise under the lock, it looks
  again. **Tests:** `test_pressed_while_the_answer_goes_in`, `test_what_is_known_already_is_not_taken_in_again` (before: Take it back on
  the earlier action was refused).

### Doubts
- `safety`, **not mine to change:** `approval._attached` looks at the names of attached files, not at their notes or sources. Tried in a
  temp folder: a proposal for a new app with `a.png` and the note "from Night Watch" gives an app that isn't strict. `_start` and
  `_into_app` could add `_texts` of each `index.json`.
- `safety`: `about-me.md` and `learned.md` still go into every guess, pretend and propose prompt. A strict app's name the user or an
  older run wrote there goes along, also in a `normal` task. This was accepted for part A.
- `safety`: a propose or revise run works in `ideas\` and can read the other proposals and attachments there. Its `privacy` speaks of its
  own idea only. That is fine while these runs are always on Claude; the step that gives them to another player must give them a
  folder of their own.
- `safety`: the reply lane's runs (a play, a message about an idea) have no `privacy`; they are always on Claude.
- An approval cut short is asked again, though it was the user's, when no mark is left and the work's `created` is older than the
  revision. That needs a work left from an earlier approval of the same proposal.
- A REJECTED whose power cut came before its action was written is asked again: nothing tells it from a run's word.
- When the PC's clock is set back between a revision and the answer, the user is asked again.
- An approval after a REVISE that no pass saw in between leaves no entry in `decisions.json`, as before.
- You chose again after your choice was gone, and the page's own choice changed too: it is said once although you know.
- A box that leaves the page altogether takes what you typed in it along, as before. Only choices are told of.
- `/apps?part=a`: after Back to another page, a click on the map leads to that page with the map's words in the address. It does no
  harm. `map\stage.ts` could build the address from the last one it saw instead of the address bar.
- One run of the whole suite had a failure in `acceptance.test_step77` whose words couldn't be printed. It didn't come back in seven
  runs of that file or in the next whole run; I don't know what it was.

### Unit tests that changed
- `test_web_routes.test_one_page_at_every_point`: its fixture's field, and its body is shared with the new test.
- `test_web_browser.test_words_on_a_page_drawn_again`: only added to; its first two posts are compared as before.
- `dom.test.ts` and `app.test.ts`: only added to.

### Sentences these fixes make untrue
- **SPEC 4.2:** `wishes.py` has about 1,020 lines (it says 990).
- **`G5-brief.md`, step 35, item 2 and step 36, item 8:** `privacy` is `strict` when any app *it* names is strict. Also when an attached
  file (name, note, source) or its wishes name one, or when that can't be read.
- **`G5-brief.md`, step 35, item 5 and step 36, item 8:** a status a run left is set to PROPOSED. Not when a button of the user's wrote it
  since the run began.
- **`G5-brief.md`, "After G5's group check", step 35, `note_decisions`:** "that no button of the user's wrote". An approval that began and
  was cut short counts as the button. An entry in `state\proposals.json` may hold `run`: when its last revision began.
- **`G5-brief.md`, "After G5's group check", first line:** a text about an idea or a proposal is asked of `proposal.names_private`.
- **`G5-brief.md`, step 110, the silent questions:** `journal.action(ctx, "play", ..., [wishes_rel], ...)`. The file is named only when
  something is taken in.
- **`S2-brief.md`, step 72, rule 5:** an element is never reused for one with another `type`, `name`, ... A radio neither for one with
  another `value`.
- **`S2-brief.md`, "After G5's group check", step 72, rule 5:** the choice that is gone is said for radios too, and until you choose again
  or were told. **Rule 7:** `moved` also drops a page that is on its way.

### Caught before green
- My own check of the tests was worthless at first: the throwaway copy left out `steps\`, so the Edge test ended in an error there and
  every change looked "found". Each run starts with an unchanged copy now, which must pass; everything was run again.
- That second run found one rule without a test (`_last_run` counts from the revision's begin, not from the REVISE). It has one now.
- The new test for M-C3 failed at first because of the fixture's wrong field (above).

### The conductor on the doubts (2026-12-26)

- **`approval._attached` looked only at names: fixed.** A new app also starts strict when the user's note on an attached file, or where it came from, names a strict app;
  a list that can't be read is searched as it is. `proposal.names_private` asks the same function. Test: `test_approval.py`,
  `test_what_the_list_of_attached_files_says` (before: three of its four cases started normal).
- **The question about `learned.md`: done as both families said.** A strict propose or revise run may not write it any more, and doesn't make it. This is a brief fix:
  the sealed `test_step35.py` asks for it now, and `MANIFEST.json` has its new hash. Test: `test_proposal.py`, `test_a_strict_run_cannot_write_the_notes`.
- **An approval into an app you have, whose proposal names a strict app:** the app stays as you set it. G6's brief keeps that work on Claude (step 125, rule 4, with a test).
- **`about-me.md` and `learned.md` in ordinary prompts: accepted,** as for part A. The user can read and change both.
- **Propose and revise can read the other proposals: accepted while they run on Claude alone.** It is written down for the step that would give them to another player.
- **The runs of the reply lane have no `privacy`: accepted,** they are always on Claude.
- **Asked again after a REJECTED that was cut short, a clock set back, or an older approval's work: accepted.** Being asked twice is the safer mistake.
- **`propose` or `revise` whose proposal changed since the task was made costs one try:** accepted, it is a window of seconds.
- **`acceptance.test_step77` failed once and nobody knows why:** in CATCHES as an unsteady test. It hasn't come back in four whole runs since.
