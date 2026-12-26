# Group check G5 — Part A (ideas, wishes, taste and learning)

Checked by Gemini Neon on 2026-12-26 (RECIPE 7, 19 and 20.4–20.8).

## Scope and summary

- **Steps checked:** 35 (Propose), 109 (Guesses and open points), 110 (The pretend user, and playing an app in words), 37 (The shelf and taste), 111 (Learning from chats and use), 112 (Suggestions).
- **Files read:** `v2\RECIPE.md` (sections 4.2, 7, 19, 20.4–20.8), `v2\steps\G5-brief.md`, `v2\steps\CATCHES.md`, all six step reports (`35`, `109`, `110`, `37`, `111`, `112`); source modules `flows\proposal.py`, `flows\pictures.py`, `flows\wishes.py`, `flows\shelf.py`, `flows\taste.py`, `flows\about_me.py`, `flows\learn.py`, `flows\suggestions.py`, `flows\needs.py`, `flows\registry.py`, `store\ideas.py`, diffs in `flows\reply.py`, `store\state.py`, `store\runs.py`, `engine\decide.py`, `engine\queue.py`, `engine\phases.py`, `config.py`, `config.default.toml`, `migrate\copy_data.py`; cross-step interfaces in `flows\approval.py`, `flows\reads.py`, `flows\rules.py`, `store\files.py`, `store\journal.py`, `engine\activity.py`, `engine\wsl.py`, `engine\trigger.py`; all changed/new prompts (`gemini_notes.md`, `guess.md`, `learn_use.md`, `lineup.md`, `play.md`, `pretend.md`, `propose.md`, `proposal_template.md`, `revise.md`, `suggest.md`, `taste.md`); all six acceptance test files (`test_step35.py`, `test_step109.py`, `test_step110.py`, `test_step37.py`, `test_step111.py`, `test_step112.py`) and all eight unit test files (`test_proposal.py`, `test_wishes.py`, `test_play.py`, `test_about_me.py`, `test_shelf.py`, `test_taste.py`, `test_learn.py`, `test_suggestions.py`).
- **Tests run:** full suite (`python v2/tests/run_all.py 12`: `2481 of 2481 tests ran, 3 skipped, 0 of 155 parts failed, 55 s`), live reproductions of every `must` on temporary folders, and 42 single-rule mutations in throwaway copies (34 killed, 8 survived and filed below).
- **Summary:** **8 must** (6 `safety`), **8 should** (2 `safety`), **5 nit**.

| Step | What | Must | Should | Nit |
|---|---|---:|---:|---:|
| 35 | Propose | 3 (2 safety) | 2 (1 safety) | 1 |
| 109 | Guesses and open points | 2 (2 safety) | 0 | 0 |
| 110 | Pretend user and playing | 1 | 3 | 1 |
| 37 | The shelf and taste | 1 (1 safety) | 2 | 1 |
| 111 | Learning from chats and use | 1 (1 safety) | 0 | 1 |
| 112 | Suggestions | 0 | 1 (1 safety) | 1 |
| **Total** | | **8 (6 safety)** | **8 (2 safety)** | **5** |

---

## Answers to the five questions asked of Part A

1. **Guesses and attachments (`guess.md`):** Currently `wishes._guess_prompt` passes only `line` and `known(ctx)`, so a guess never knows what is attached to the idea. Naming the attached files **along with each file's user note from `index.json`** (a short fenced list when present, no tools, no file contents read, no folder created) is enough for the common case without raising cost or breaking the no-tools rule. Bare filenames alone help for descriptive names (`layout-sketch.png`) but miss generic ones (`IMG_0421.png`, `notes.txt`); including the user's short note beside each name closes most of the gap while keeping guesses fast and tool-free.
2. **Whole-file Take it back on `shelf.md`, `known.json`, `learn.json`, `suggestions.json`:** **Good enough** as designed, **provided** background run settles hold `ctx.lock("journal")` so they never interleave with an open journal action (see **M5** and **M7**). Whole-file hash-checked restore matches SPEC 5.10 / E33 ("only while nothing has changed since") and avoids building a second, error-prone partial-JSON undo path. `shelf.md` and `suggestions.json` are written by background runs at most weekly; `learn.json` is left untouched on empty daily looks (`learn_seen.json` is separate). Only `known.json` is shared across all ideas, so answering two ideas back-to-back blocks Take it back on the first—acceptable because `change_answer` already fixes any point on the first idea.
3. **Approved idea offered again on the shelf:** **Worth closing.** An approved idea whose inbox line stays in `inbox.md` is already skipped by `shelf.add`, so the gap hits ideas whose inbox line was removed/edited or migrated from v1, or whose proposal title differs from its inbox line. Adding `p.inbox_line` and `p.title` from `ideas.load_proposals(ctx)` to `have` in `shelf.add` (`shelf.py:128`) is two lines, zero tokens, and uses `ideas.fingerprint` with no downside (filed as **S7**).
4. **Can anything from a strict app reach a prompt, a note, a suggestion or another app?** **Yes — three leaks reproduced and filed as `must (safety)`:**
   - **New-app proposal naming a strict app -> `learned.md` -> every future prompt (`M1`):** `proposal._pending` skips only `found.app is not None and rules.strict_app(...)`; a rejected/revised new-app proposal (`found.app is None`) naming a strict app, a deleted strict-app proposal (`found is None`), or decisions while `projects.toml` is broken are sent to the next unrelated proposal run to copy into `learned.md`.
   - **Waiting note from a strict app's subfolder or old folder -> `about-me.md` (`M8`):** After an app turns strict, `learn.waiting` still shows its notes for up to 24 hours, and `learn.keep`'s `_private` only checks exact hashes of `bar.starts | bar.exact`, missing notes from subfolders (`<app>\src`) or old folders (`D--Old-<app>`) and writing them into `about-me.md`.
   - **Unbackticked strict app name/title -> Windows notifications (`M4`, `S1`):** `wishes.FLOW.things` never sets `private=True` and `proposal.FLOW.things` only checks backticked `apps_named`, leaking strict app names/titles into persistent Windows toasts even when step 36's `approval._strict_named` treats the same text as strict.
   - *Notes/taste kept before an app turned strict:* Stay in `about-me.md` (cannot safely auto-edit user-edited prose); `G5-brief.md`'s notes for steps 54 and 65/70 (Claude-only `looks_note` and warning + links on the Strict switch) are the right way to handle them.
   - *Use logs and suggestions:* Clean — strict apps' use logs never reach `use_text(ctx)`, `wishes.known(ctx)`, or the weekly `learn` run, and `suggestions` blocks strict app names/titles in any form (`_`, `-`, spaces, accents, Turkish `ı`/`İ`) across `add`, `shown`, `yes`, and `drop_private` (see **S8** for two untested filters and an out-of-lock re-check).
5. **Can a run decide something that is the user's?** **One hole reproduced (`M2`):** a `revise` run that writes `Status: REJECTED` and crashes or is killed before `_revise_settle` silently rejects the user's proposal, because `note_decisions` ignores `REVISE -> REJECTED` while updating `proposals.json` to `REJECTED` and `approval.finish` only resets unauthorized `APPROVED` proposals. Every other user-decision gate held up under testing and mutation: `propose`/`revise` writing `Status: APPROVED` (both settled and crashed before settle), `ALWAYS_ASKED` points across `parse_lineup`/`pretend`/`_unasked`/`just_write`/`play`, `learn.collect` never writing `about-me.md`, and `shelf`/`suggestions.add`/`learn._settle` never starting work or proposing.

---

## Rulings on doubts in the step reports

### Step 35 (`35-report.md`)
- *`safety: with state\proposals.json unreadable or gone and inbox.json not naming a proposal either, the proposal counts as never seen, and an answered one goes back to PROPOSED.`* — **accepted.** Requires losing both files at once, and resetting to `PROPOSED` (re-asking the user) fails safe compared to acting on an unverified `APPROVED`.
- *`A crash between the link and the history commit leaves the files uncommitted until a later commit names them.`* — **accepted.** Matches the brief's rule that history commits are best-effort and never fail a run.

### Step 109 (`109-report.md`)
- *`Not looked up (RECIPE 20.4): whether Claude Code loads CLAUDE.md or memory into a run in state\wishes\.`* — **for a later step.** Already noted for the first real runs of `guess`; not a cross-guess leak, only possible shared prompt noise.

### Step 110 (`110-report.md`)
- *`safety: the play's prompt holds about-me.md and learned.md (through known), which an ordinary reply doesn't get.`* — **accepted.** Play is Claude-only with `tools=["Write"]` and `add_dirs=[]`, same trust boundary as `guess`/`pretend` (depends on fixing **M1** so strict-app notes don't enter `learned.md`).
- *`Which words of a play are the user's can only be told by the run...`* — **accepted.** `ALWAYS_ASKED` is enforced in code (`parse_play` and `_played`), every taken item is echoed in `"Taken as what you want:"`, and Take it back on the reply undoes `wishes\<key>.json`.
- *`Taking back an answered play message (not its reply) removes the message and the reply from the conversation but leaves the points...`* — **for a later step.** Already recorded in `G5-brief.md` for web step 65/70 (either cascade-undo the play reply's action or refuse while it is live).
- *`A play line taken back while its run goes on (with another line still there) may still be read by that run.`* — **accepted.** Inherent to async runs; same as ordinary replies and reversible via Take it back on the reply.
- *`known.json is one file for all ideas, so once two ideas have recorded answers, Take it back on the earlier one is refused.`* — **accepted.** See Question 2 above.

### Step 37 (`37-report.md`)
- *`safety: a run's log in logs\ holds what it read and wrote, so the taste and suggestion runs' logs hold parts of about-me.md...`* — **accepted.** Local-only, git-ignored, skipped by `copy-data`, same as proposal runs.
- *`safety: the suggestion run works in ideas\, so it can read all of it... It goes to Claude only.`* — **accepted** for reading `ideas\` on Claude only; **should** for `shelf._settle` not filtering strict app names out of what Claude writes onto `shelf.md` (**S7**).
- *`safety: what was learned from an app before it became strict stays in the Taste section.`* — **for a later step.** Handled by step 54 (Claude-only `looks_note`) and the Strict switch warning (step 65/70).
- *`safety: note_pick can tell a test item only when the PROPOSAL.md is beside design\.`* — **for a later step.** Already recorded in `G5-brief.md` for step 54.
- *`The taste run writes the whole section, so it can drop an old point. The one before is only in the history of ideas\.`* — **should.** The design is fine once the pre-replace commit is actually tested; `test_taste.py:192` never initialized git so that guard had zero test coverage (**S6**).
- *`Take it back on Propose this or Take off is refused once something else changed shelf.md or the inbox, a weekly run included.`* — **accepted** for sequential runs (see Question 2); the concurrent interleaving hazard is **must (safety)** (**M7**).
- *`An approved idea that didn't come through the shelf, and has left the inbox, can be offered again...`* — **should.** Cheap two-line fix in `shelf.add` (**S7**).

### Step 111 (`111-report.md`)
- *`safety: a strict app's data in a folder of its own, outside the app and not above it, is not known as the app's... [learn] never covers it.`* — **accepted.** Covered by `[learn] never` plus the user's Keep gate.
- *`The whole suite failed in one part now and then... test_three_clashes_are_an_error_not_a_try...`* — **accepted.** Already fixed in step 22's test (`CATCHES.md` 2026-12-26).
- *`Take it back on Keep, Delete or a paste is refused once a later look or paste added a point to learn.json.`* — **accepted.** See Question 2 above.

### Step 112 (`112-report.md`)
- *`safety: what is withdrawn is found by name alone. A suggestion made from app A's use that doesn't say A's name... stays in app B's list after A turns strict.`* — **accepted.** Generic UX suggestions reveal nothing private about A once A isn't named.
- *`safety: a suggestion already answered with yes or no stays in the file...`* — **accepted.** Needed so `no` stays a `no`, and `learn._noes` strips it from future weekly prompts.
- *`safety: a line the weekly run put on the shelf stays there when the app it names turns strict...`* — **accepted.** Local-only and read only by Claude-only `suggest`.
- *`The guesses that approval (step 36) writes straight into the file aren't compared or capped by add.`* — **accepted.** `parse_lineup` already caps points at 40 (`<= MAX_OPEN`), and any later `add` deduplicates and caps.
- *`SPEC 3.5 could say what at is for a no; SPEC 4.2's module sizes don't match learn.py any more.`* — **nit** (**N5**).

---

## Findings

### Must

- **M1 [safety] (Step 35) — `v2\thinkerer\flows\proposal.py:226-237` (`_pending`):** Decisions on new-app proposals that name a strict app, decisions on deleted strict-app proposals, and decisions when `projects.toml` is broken leak into `learned.md` and future prompts.
  - *Why:* Line 235 checks `if found is None or found.app is None or not rules.strict_app(ctx, found.app):`. Both `found is None` and `found.app is None` short-circuit past `strict_app`.
  - *Reproduced case:* Register strict app `hush` (title `"Quiet Lab"`). Create and reject `ideas\proposals\helper-for-hush.md` (`Inbox line: "Helper for \`hush\`"`, notes mentioning private data), and create, reject, then delete `projects\hush\proposals\secret-feature.md` (`# Secret Sensor Export`). Building the spec for an unrelated normal idea `"Build a music timer"` includes both `proposals/helper-for-hush.md` ("Helper for Quiet Lab") and `proposals/secret-feature.md` ("Secret Sensor Export") in `_decisions_block`, asking the run to read `helper-for-hush.md` and append its notes to `learned.md` (which then enters every future `guess`, `pretend`, `play`, `propose`, and `suggest` prompt).
  - *Direction:* Return `[]` when `apps.projects_problem(ctx)` is truthy; skip `found is None` unless its `proposal` and `title` are checked against strict app names/titles (or drop missing-proposal decisions from `_decisions_block`); and for `found.app is None`, skip any proposal whose title, inbox line, or text names a strict app in any form (`rules.said_in(rules.folded(...), ...)`).

- **M2 [safety] (Step 35) — `v2\thinkerer\flows\proposal.py:56, 217, 380-405` (`DECIDED_FROM`, `_revise_setup`, `_revise_settle`):** A `revise` run that writes `Status: REJECTED` (or another status) and crashes or is killed before `_revise_settle` silently rejects the user's proposal.
  - *Reproduced case:* Proposal `piano.md` is `PROPOSED` and linked. User runs `approval.ask_changes(ctx, "piano", "make it simpler")` (`Status: REVISE`). `revise` setup (`_revise_setup`) runs `note_decisions`, recording `REVISE` in `proposals.json`. The run writes `Status: REJECTED` into `piano.md` and dies before `_revise_settle`. On the next pass, `proposal.FLOW.upkeep` runs (`link_found`, `note_decisions`, `finish`): `link_found` skips the already-linked proposal; `note_decisions` ignores `REVISE -> REJECTED` (not in `DECIDED_FROM`) while updating `proposals.json` to `REJECTED`; `approval.finish` only resets unauthorized `APPROVED` proposals. Result: `piano.md` stays `Status: REJECTED`, stage `"done"`, disappearing from Needs you and the revise queue with no user decision.
  - *Direction:* When upkeep sees a transition out of `REVISE` to anything other than `REVISE` or `PROPOSED` (e.g. `REJECTED` or `?`) without a recorded user decision (`approval.reject` itself refuses non-`PROPOSED` proposals), reset the file to `PROPOSED` and call `see_waiting` so the user is asked.

- **M3 (Step 35) — `v2\thinkerer\flows\proposal.py:505` (`Proposals.tasks`):** An inbox idea whose slug is a Windows reserved device name (`con`, `nul`, `aux`, `prn`, `com1`–`com9`, `lpt1`–`lpt9`) crashes `propose` on every pass.
  - *Reproduced case:* Add inbox line `- Con: a conference planner` (with `guesses = 0`). `ideas.slugify` splits on `:` and returns `"con"`, `unique_slug` returns `"con"`, and `task.data["file"]` is `"con.md"`. Calling `phases.build_spec` invokes `_target` -> `ideas.proposal_path(ctx, "con", None)` -> `files.safe(..., "con.md")`, which raises `IdeaError: Not a valid proposal name.` every pass until tries run out.
  - *Direction:* Include `{f"{name.lower()}.md" for name in files._RESERVED}` in `taken` passed to `ideas.unique_slug` (or handle reserved names inside `ideas.unique_slug` / `ideas.slugify`), turning `"con"` into `"con-2"`.

- **M4 [safety] (Step 109) — `v2\thinkerer\flows\wishes.py:922` (`Guessing.things`):** Windows notifications leak strict app names and titles for ideas waiting for answers.
  - *Reproduced case:* Register strict app `quiet_lab` with title `"Night Watch"`. Add inbox idea `- Dashboard for Night Watch` (no backticks, so `proposal.apps_named` returns `[]` and `wishes` runs guesses, lineup, and pretend). `Guessing.things` yields `_Asking(key, title, idea=key, ...)` without ever setting `private=True`. Calling `needs.for_notify(ctx, [wishes.FLOW])` emits `('Dashboard for Night Watch', '"Dashboard for Night Watch": 1 question before it is written up.')` — putting the strict app's title into persistent Windows notifications even though step 36's `approval._strict_named` marks that exact text strict (`['quiet_lab']`). Also fails open when `projects.toml` is broken.
  - *Direction:* Set `private=True` on `_Asking` whenever `apps.projects_problem(ctx)` is truthy or `line` names any strict app by name or title in any form (`rules.said_in(rules.folded(line), word)`). (See **S1** for the matching backtick-only check in `proposal.py:485`.)

- **M5 [safety] (Step 109) — `v2\thinkerer\flows\wishes.py:541-565` (`_settle`):** Background `guess`, `lineup`, and `pretend` settles write `ideas\wishes\<key>.json` under `ctx.lock(f"wishes-{key}")` without holding `ctx.lock("journal")`.
  - *Why:* `wishes.answer`, `change_answer`, `just_write`, and `_play_settle` all wrap `ideas\wishes\<key>.json` in `journal.action(...)` (which acquires `journal`, runs the body under `wishes-<key>`, releases `wishes-<key>`, and then hashes `after` under `journal`). Because `_settle` does not acquire `ctx.lock("journal")` first (unlike `learn.collect` and `suggestions.add`), `_settle` can write between releasing `wishes-<key>` and `journal.action.__exit__` hashing the file; a subsequent Take it back then matches the combined hash and silently wipes out the finished run's guess, lineup, or pretend data.
  - *Direction:* Acquire `ctx.lock("journal", timeout=journal.LOCK_TIMEOUT)` before `ctx.lock(f"wishes-{key}")` in `wishes._settle` (same lock order already documented at the top of `wishes.py`).

- **M6 (Step 110) — `v2\thinkerer\flows\wishes.py:369-374, 401-407` (`asked`, `_view`):** After `pretend` exhausts its tries, the public API `wishes.asked(wishes.load(ctx, key))` returns `[]` even while Needs you directs the user to `/idea/<key>#points` to answer questions.
  - *Reproduced case:* Complete 5 guesses and a lineup with 1 open point (`layout`), then exhaust tries on `wishes:<key>` (`runs.set_tries(..., max_attempts)`). `wishes.FLOW.things` (which calls private `_view`) produces `idea_points` asking `'""Quiet" mode": 1 question before it is written up.'` at `/idea/<key>#points`. Calling `wishes.asked(wishes.load(ctx, key))` returns `[]`, because `w.alone` is still `False` on disk until the user answers a question (which the web page cannot render if `asked(load(...))` is empty).
  - *Direction:* Either persist `alone=True` and the `_capped` points in `_settle_pretend` when the last try fails (or expose a public `for_user(ctx, key)` / accept `ctx` in `asked`, and have `load` or a public view function apply the exhausted-tries capping consistently — also fixing `_play_spec` at `wishes.py:842`).

- **M7 [safety] (Step 37) — `v2\thinkerer\flows\shelf.py:277` (`shelf._settle`) and `v2\thinkerer\flows\taste.py:219` (`taste._settle`):** Background `suggest` and `taste` settles write journal-tracked files (`ideas\shelf.md` and `ideas\about-me.md`) without holding `ctx.lock("journal")`.
  - *Reproduced case:* `shelf.take_off` runs inside `journal.action(..., [shelf.md, shelf.json])`. Right after `with ctx.lock("shelf"):` exits inside `take_off` and before `journal.action.__exit__` hashes `shelf.md`, `shelf._settle` calls `shelf.add(ctx, ["Brand new Claude idea"], "Claude")` (without `journal` lock, unlike `learn.py:981` which does take it). `journal.action.__exit__` hashes `shelf.md` including `"Brand new Claude idea"`. Calling `journal.take_back` on `take_off` succeeds and restores `shelf.md` to before, **silently deleting `"Brand new Claude idea"`**. The same race exists between `learn.keep` (`journal.action` tracking `about-me.md`) and `taste._settle` calling `about_me.put` without `ctx.lock("journal")`, where Take it back on `learn.keep` silently wipes the newly written `## Taste` section after `taste.json` has already marked the picks learned.
  - *Direction:* Acquire `ctx.lock("journal", timeout=journal.LOCK_TIMEOUT)` around `add(...)` in `shelf._settle` and around `about_me.put(...)` in `taste._settle` (preserving the global lock order: `journal`, then `shelf`/`about-me`).

- **M8 [safety] (Step 111) — `v2\thinkerer\flows\learn.py:486-490, 497-501, 626-627` (`_private`, `waiting`, `keep`):** Waiting notes collected from a subfolder or an old folder of an app that turns strict remain visible in `learn.waiting` for up to 24 hours and pass `learn.keep` into `about-me.md`.
  - *Reproduced case:* Register app `hush` at `<outside>\Quiet Lab` with `privacy = "normal"`. Collect notes from subfolder `<outside>\Quiet Lab\src` (`"prefers 10ms sensor sampling"`) and old folder `D--Old-hush` (`"likes dark charts"`). Switch `hush` to `privacy = "strict"`. Same day (before the 24-hour cooldown on `learn.collect` expires): `learn.waiting(ctx)` still returns both points, and `learn.keep(ctx, pt.id)` accepts **both** and writes them into `ideas\about-me.md`! `_private` checks `point["folder_hash"] in {_hash(x) for x in bar.starts | bar.exact}`, which only matches the exact app root hash, never a subfolder hash (`c--...-quiet-lab-src`) or a `bar.words` match (`d--old-hush`).
  - *Direction:* Filter newly-strict points in `learn.waiting(ctx)` (and return `[]` when `_strict` raises `_Unknown`), store enough non-sensitive prefix/token hashes on each waiting point (e.g. hashes of its folder's ancestor prefixes and word tokens) so `_private` matches `bar.starts` and `bar.words` without needing `home()`, and trigger a strict-point purge when Strict is switched on (step 40).

---

### Should

- **S1 [safety] (Step 35) — `v2\thinkerer\flows\proposal.py:485` (`Proposals.things`):** `private` on a new-app proposal stage checks only backticked `apps_named(ctx, f"{p.title}\n{p.inbox_line}")`. A proposal titled `# Night Watch Dashboard` (naming strict app `quiet_lab` by title or without backticks) gets `private=False` and leaks its title into Windows notifications, even though step 36's `approval._strict_named` marks it strict; it also fails open when `projects.toml` is broken. Use strict-app name/title whole-word matching (`rules.said_in(rules.folded(...), ...)`) and fail closed on `apps.projects_problem(ctx)`.
- **S2 (Step 35) — `v2\thinkerer\flows\proposal.py:425` (`_revisions`, mutation survivor `S02`):** Removing `or p.kind == ideas.SETUP_KIND` in `_revisions` leaves every test green. Add a test that a `Kind: audit setup` proposal with `Status: REVISE` does not produce a `proposal` revise task.
- **S3 (Step 110) — `v2\thinkerer\flows\wishes.py:864-882` (`_play_settle`):** When `w.skipped` is `True` (user pressed `just_write` while a play reply was in flight), `_play_settle` skips open-point `Answers` but still appends `Noted` points and overwrites `wishes\<key>.json`, causing `journal.take_back` on `just_write` to fail with `"A later change built on it"`. Guard `changes` / `_played` with `and not w.skipped`.
- **S4 (Step 110) — `v2\thinkerer\flows\wishes.py:836-838` (`_playable`):** `_playable` checks `ideas.idea_key(p.inbox_line) == owner.idea` and ignores `ideas.links(ctx)`. For an inbox line starting or ending with quotes (e.g. `'"Quiet" mode'`, explicitly supported by step 35), `p.inbox_line` strips outer quotes so `idea_key(p.inbox_line) != idea_key(line)` and `_playable` returns `True` even after the proposal exists and is linked. Check `ideas.links(ctx)` (by `idea_key(line) == owner.idea`) and match stripped quotes as `_unwritten` does.
- **S5 (Step 110) — `v2\thinkerer\flows\wishes.py:705, 842, 874` (mutation survivors `S05`, `S06`):**
  - Removing `and given[p.id] != {"option": "decide"}` from `counts` in `answer()` (`wishes.py:705`) and removing `if changes else []` from `_play_settle` (`wishes.py:874`) both pass all tests; add tests verifying Take it back still works when another idea answers after a `"You decide"` answer or after a no-change play reply.
  - Also, `_play_spec` (`wishes.py:842`) calls `load(ctx, key)` instead of `_view(...)`, so when `pretend` exhausted tries on >7 open points, `play.md` shows overflow points that `_play_settle` silently drops; and `answer()`/`change_answer()` compute `counts` outside the lock (`wishes.py:705, 729`).
- **S6 (Step 37) — `v2\tests\test_taste.py:192-201` (mutation survivor `S17`), `v2\thinkerer\flows\shelf.py:252` (`S07`), `v2\thinkerer\flows\taste.py:187` (`S08`):**
  - `test_the_earlier_section_is_in_the_history` in `test_taste.py:192` never calls `support.git("init", ...)` on `ideas\`, so `if (self.root / "ideas" / ".git").exists():` is always `False` and the assertion never executes (removing `history.commit(..., "Before learning your taste", ...)` at `taste.py:217` passes every test). Initialize the git repo and remove the conditional `if`.
  - No test checks `spec.deny` on `shelf._setup` (`shelf.py:252`) or `taste._setup` (`taste.py:187`); removing both `deny` lists passes every test. Add assertions on `spec.deny`.
- **S7 (Step 37) — `v2\thinkerer\flows\shelf.py:128, 277` (`add`, `_settle`):** `shelf.add` only deduplicates against `inbox.md`, `shelf.md`, and `taken_off`, not `ideas.load_proposals(ctx)` (so an already-approved/proposed idea whose inbox line was removed or migrated can be re-offered in the same words — Question 3). Also, `shelf._settle` does not filter strict app names out of Claude's offers before adding them to `shelf.md` (unlike `learn._settle` in step 112).
- **S8 [safety] (Step 112) — `v2\thinkerer\flows\learn.py:939, 982` (mutation survivors `S11`, `S12`) and `v2\thinkerer\flows\suggestions.py:284`:**
  - Two strict-app privacy filters in the weekly `learn` run pass all tests when removed: `and not _names(said, purpose)` in `learn._prompt` (`learn.py:939`, filtering a normal app's proposal `## What it is`) and `rests` in `if _names(said, f"{row['text']} \n {rests}"):` in `learn._settle` (`learn.py:982`). Add unit tests that fail without each.
  - In `suggestions.yes` (`suggestions.py:284`), `_withdrawn(row, _other_strict(ctx, name))` is checked only before acquiring the journal/suggestions locks, not re-checked inside `mark(act)`. Re-check inside `mark(act)` so an app turning strict concurrently cannot have its suggestion accepted.

---

### Nit

- **N1 (Step 35) — `v2\thinkerer\flows\proposal.py:318-323` (`_mark_learned`):** Matches `d['proposal']` in `learned.md` without a trailing word boundary and regardless of whether the file name came from an earlier decision on the same proposal (e.g., rejected once, later approved).
- **N2 (Step 110) — `v2\thinkerer\flows\wishes.py:308-311` (`_an_answer`):** Accepts `at = True` because `bool` subclasses `int` (unlike `load()` which checks `not isinstance(at, bool)`).
- **N3 (Step 37) — `v2\thinkerer\flows\about_me.py:84` and `v2\thinkerer\flows\taste.py:63, 149`:** In `about_me._spliced`, `old.rstrip()` preserves trailing spaces from the end of the old section's last line and appends them onto the new body; in `taste.py`, `str(n).isdigit()` accepts Unicode superscripts like `"²"` on which `int(n)` raises `ValueError` (`isascii() and isdigit()` avoids it).
- **N4 (Step 111) — `v2\thinkerer\flows\learn.py:158, 791` (`_repositories`, `use_text`):** `_repositories` does not resolve symlinks on `place` (so a symlinked worktree whose real path is itself a worktree of an outer repo could miss the outer main repo); `use_text(ctx)` does not filter a normal app whose screen/control name happens to match a strict app's name (unlike step 112's `_sums`).
- **N5 (Step 112) — `v2\SPEC.md` 3.5 and 4.2:** As flagged in `112-report.md`, `SPEC 3.5` does not yet note that `suggestions.json`'s `at` records the refusal time for a `no`, and `SPEC 4.2`'s module sizes lag `learn.py` (1,044 lines).

---

## Checked and found right

- **Full test suite:** `python v2/tests/run_all.py 12` passed (`2481 of 2481 tests ran, 3 skipped, 0 of 155 parts failed, 55 s`).
- **`reads.guard` compatibility:** Built real `RunSpec` objects for `guess`, `propose` (naming a strict app), `suggest`, `taste`, and `learn` on temporary fixtures; `reads.guard` returned `None` (allowed) for all five.
- **No-tools and read/write containment:** `guess`, `lineup`, `pretend`, and `learn` all run with `tools=[]`, `writable=[]`, `add_dirs=[]`, `shell=False`, `network={}`, and fenced prompt data; `play` runs with `tools=["Write"]`, `add_dirs=[]`, writable only `reply.md`; `taste` and `suggest` cannot write `about-me.md`, `inbox.md`, or `shelf.md` directly.
- **`ALWAYS_ASKED` / user's-yes protections:** Verified by code reading and mutations (`M08`–`M14`, `M18`–`M20`, `M24`): single-guess and all-agree `ALWAYS_ASKED` points stay open in `parse_lineup`; overflow and `just_write` move them to `later`, never `decided`; `may_answer` rejects non-`KINDS`; `play` drops answers to `ALWAYS_ASKED` and marks `Noted` `ALWAYS_ASKED` as `later`; mixed play + ordinary messages fall back to ordinary replies; `propose` and `revise` settles reset unauthorized statuses and record `see_waiting`.
- **Use-log safety (`learn.sum_use`):** Verified on temp fixtures that `.mat`, `.gcf`, data-rule files (including case-mismatched `RAW_DATA/use.jsonl` against `Read(/raw_data/**)` on Windows), symlinks/junctions, out-of-root paths, malformed JSON, unknown fields, future/bool/NaN timestamps, and broken `projects.toml` are all refused or dropped without quoting rejected lines; `_tail` bounds reads to 5 MB and cleanly handles cuts on and off line boundaries.
- **Broken files and Windows line endings:** `about_me.put`, `shelf.add`, and `ideas.py` preserve UTF-8 BOMs and CRLF; broken `inbox.json` stops `propose`, `wishes`, `link_found`, and weekly `suggest` and surfaces as an alert in Needs you; broken `suggestions.json` raises `Unreadable` without overwriting (preserving `no` entries); broken `learn.json`, `learn_seen.json`, `wishes\<key>.json`, `known.json`, `shelf.json`, `taste.json`, `proposals.json`, and `decisions.json` are set aside before overwriting.
- **Mutation tests killed (34 of 42):** `M01`–`M24` (all 24 first-batch mutations across steps 35, 109, 110, 37, 111, 112), plus `S01`, `S03`, `S04`, `S09`, `S10`, `S13`, `S14`, `S15`, `S16`, `S18`. (The 8 survivors are filed in `S2`, `S5`, `S6`, and `S8`.)

---

## Not verified

- **Real model runs:** No real Claude or Gemini runs were started (forbidden by check rules). Whether Sonnet/Opus reliably keep to the bullet/JSON/section formats of `guess.md`, `lineup.md`, `pretend.md`, `play.md`, `suggest.md`, `taste.md`, and `learn_use.md`, what they cost in quota, and whether Claude Code reads a parent `CLAUDE.md` into `state\wishes\` or `state\learn-run` remain for real checks.
- **Real `.claude` home folder:** Never opened (forbidden by check rules). Front-matter shape and folder naming on this PC rest on Claude Code's documentation and made-up fixtures.
- **Windows 8.3 short paths and file symlinks:** Did not test whether Windows 8.3 short paths (`QUIETL~1`) can appear in `.claude\projects\` or whether unprivileged Windows file symlinks (as opposed to directory junctions) behave identically in `learn._notes`.
- **Multi-process concurrency:** Tested lock races by deterministic hook/thread interleaving, not across separate OS processes.
- **Not read (outside Part A's scope, owned by Part B):** `flows\privacy.py`, `flows\rule_card.py`, `flows\maps.py`, `migrate\v1.py`, `blocks\phone-sync\`, full bodies of `flows\approval.py` (read only the sections interfacing with `wishes`, `suggestions`, `proposal`, and `finish`), `flows\reads.py` (read up to `reply_reads`), `flows\rules.py` (read top exports/layers), `engine\claude.py`, `engine\agy.py`, `engine\watch.py`, `engine\bases.py`, `store\apps.py`, `store\history.py`, `store\timeline.py`, and Part B's step reports (`36`, `38`, `39`, `40`, `49`, `81`, `82`, `83`) and tests.

---

## Questions for the user

none
