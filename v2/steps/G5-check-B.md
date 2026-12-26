# Group check G5 — Part B: approval, rules, privacy, and side steps S1

Checked by Gemini (Gemini 3 Pro / Neon) on 2026-12-26 against `v2\RECIPE.md` (1.4), `v2\steps\G5-brief.md`, `v2\steps\S1-brief.md`, `v2\SPEC.md`, `v2\FEATURES.md` and `v2\steps\CATCHES.md`.

## Scope and summary

- **Steps checked:** 36, 38, 39, 40 (from G5, `61b060a..HEAD`), plus side steps 81 (`adbca27`), 82 (`409f04d`), 49 (`d955cf4`) and 83 (`d4b969d`) merged in `5478518` / `1be50df`.
- **Test suite:** `python v2/tests/run_all.py 12` — **2,635 of 2,635 passed**, 3 skipped, 0 failed (72 s).
- **Totals:** **8 must** (7 tagged `safety`), **7 should**, **3 nit**. Every `must` was reproduced on a made-up temp folder before being written down.

| Step | Must | Should | Nit |
|---|---:|---:|---:|
| 36 (Decide and approve) | 0 | 2 | 0 |
| 38 (Rules) | 0 | 0 | 1 |
| 39 (Privacy and data rules) | 3 (2 `safety`) | 1 | 0 |
| 40 (Rule card and privacy switches) | 4 (4 `safety`) | 2 | 0 |
| 81 (Phone-sync journal and reducer) | 1 (1 `safety`) | 0 | 1 |
| 82 (Phone-sync prompt and notes) | 0 | 0 | 0 |
| 49 (The map) | 0 | 1 | 0 |
| 83 (Reading v1) | 0 | 1 | 1 |
| **Total** | **8 (7 `safety`)** | **7** | **3** |

---

## Answers to the eight questions asked of Part B

1. **`reads.guard` (bypass and false refusal):**
   - **Passes when it shouldn't:** (a) Missing work-level `never_read` and missing `/raw_data/**` anchors under `work/*/repo` when `add_dirs` gives `projects\<app>` (or `cwd` is `projects\<app>\work\<w>\repo`) with `meta["work"]` unset (`M4`); (b) a junction/symlink inside `projects\<app>` outside `work/` or inside `ideas\attachments\` pointing straight to a strict app's user folder (`M4`); (c) revoked `commands = False`, `internet = "none"`, or removed `sites` when a build spec was built before the rule changed (`M5`).
   - **Refused when it shouldn't be:** an ordinary `propose` or `revise` run mentioning a strict app that denies `*.jsonl` or `*.png` is refused solely because v2's own `ideas\timelines\*.jsonl` or `ideas\wishes\*\*.png` sits in `ideas\` (`M6`).
2. **Switch to strict while a run is starting, going or ending:**
   - **Starting:** two windows remain. First, if `privacy.set_switch("strict", True)` runs right after `still()` returns `None` and before `feed()` starts, it writes `stop`, yet `claude.run`/`agy.run` still feed the prompt and only poll `asked_to_stop(rf)` after `poll = 2.0 s` — a fast run finishing within `< 2 s` exits as `"finished"` and is settled (`M3`). Second, for non-strict rule tightening (`commands: off`, `internet: none`, `sites` removed) between `build_spec` and `write_current`, `stop_live` misses the run and `still()` (`guard`) passes it (`M5`).
   - **Going:** `stop_live` finds the run in either lane (including by `reads`) and writes `stop`, though the process can continue for up to `poll = 2.0 s` (or finish as `"finished"` within that window if `asked_to_stop` isn't re-checked on exit: `M3`).
   - **Ending:** `bases.settle_base` and `warm_base` re-check `_still_held` so a dropped `base_session` is never written back. Once `proc` exits before `stop` is noticed, `settle` still runs (a proposal or reply completed right as Strict went on is kept).
3. **Error or crash after each write of the switch, both ways:**
   - **Strict off:** safe at every normal write (`refresh_copy` -> work files -> history/timeline -> app's `privacy = "normal"` last, with rollback on failure; work-only strict writes app `strict` first). **Exception:** a dangling junction/symlink at `projects\<app>\work` bypasses `_lift`'s refusal and writes `privacy = "normal"` into `projects.toml` while `strict_app` stays `True` (`M2`).
   - **Strict on:** after write 1 (`_set`), the app is strict (`privacy = "strict"`, Gemini/Mad Scientist off, app `internet` clamped). **However**, if a crash/error hits after write 1, retrying `set_switch("strict", True)` returns `[]` and does nothing, leaving `refresh_copy` unset, work `rules.json` with `internet: "open"`, and `base_session` + its transcript intact (`M7`).
4. **`Decision.one_task` / `Pass.refused` (conductor's change in step 39):**
   - **Can it loop?** No infinite loop: `len(p.refused) < MOST_REFUSED` (50) bounds it. However, a global `guard` failure (e.g. broken `projects.toml`) is tagged `one_task=True`, so a pass loops through every task in the queue (up to 50) and re-runs `run_upkeep(p)` on every turn (`S1b`).
   - **Can it hide a wait from the user?** Yes, in two ways (`S1a`, `S1c`): (a) when two tasks hit the same `guard` problem text, `env_checks.json` keys by problem text alone and overwrites `check` with the second task, so the second task later passing clears the first task's 24-hour Needs-you timer; (b) when Task A is refused and Task B runs, `last_decision.json` overwrites Task A's wait with Task B's `"run"` decision (`q.held` is only appended on `"skip"`).
5. **`rules._end_looser` / `runs.stop_live` (conductor's change in step 40):**
   - **Gets past:** `rules.change(ctx, app, "privacy", "strict", work="w1")` makes the whole app (including `w2`) strict, but passes `work="w1"` to `stop_live`, skipping any live run on `w2` (`M8`). Also, a run between `build_spec` and `write_current` misses `stop_live` and passes `still()` for `commands`/`internet`/`sites` (`M5`).
   - **Stopped for nothing:** removing a site while `internet == "open"` stops live runs even though `sites` is unused when open (`S3`); `journal.take_back` stops live runs for every `kind == "rule"` action, including taking back a `words` rule or a tightening rule (`S3`). Tightening `commands`/`internet`/`sites`/`tools` also stops no-command runs like `reply` or `propose` (conservative, since `current_run.json` does not record `commands`).
6. **Crash at each point of an approval (step 36):**
   - **New app (`_approve_new`):** safe at every point; `app.json`'s `approving` (with `copied`) lets `finish` resume idempotently from any crash point with nothing of the user's lost, and `note_decisions` runs before `finish` without duplicating or reverting it.
   - **Existing app (`_into_app`):** Python `OSError`/exceptions roll back cleanly via `except BaseException:`, **but** a hard crash (power cut / SIGKILL / Order 66) between `_work`/`_entry` and `rewrite(APPROVED)` leaves `work\<stem>\item.json` and the `"Approved"` timeline entry orphaned while the proposal stays `PROPOSED`; `finish` ignores it, and retrying `approve` + `take_back` leaves both behind (`S4`). Nothing of the user's is lost.
7. **`projects.toml` mixed line endings turned to CRLF (`store\apps.py`, step 01):**
   - **Not worth a fix.** `projects.toml` is a local, git-ignored Windows config file; TOML ignores LF vs CRLF, and normalising mixed endings to CRLF is harmless (even cleaner in Windows editors). Logged as part of `N1`.
8. **Do the merged S1 parts fit the code they were merged into?**
   - **`maps.py` and the journal (`store\journal.py` / `flows\registry.py`):** yes — `maps.py` is pure data, registered in `NOT_FLOWS` and `test_registry.py`, matches `store\work.Step`, and preserves `intro`/`other` cleanly for step 50's journalled edits. One minor bug carried over from v1 (`code_units` missing whole-app `"."` scope: `S7`).
   - **`migrate\v1.py` and `reads`' idea of strict:** **two mismatches (`S6`)** — `v1.py` strips whitespace around `"normal"` (treating `" normal "` as non-strict with no `Problem`, while `reads.strict_app` treats it as strict), and `v1.py` never inspects `lab\*\rules.json` (which in v1 can mark a project's work strict while `projects.toml` says `"normal"`, whereas `reads.strict_app` makes the whole app strict). Commit `1be50df` did cleanly switch `v1.py` to public `files.read_bytes`.

---

## Findings

### Must

- **M1 (`safety`) — Step 81 (`v2/blocks/phone-sync/reference/journal.py:552-568`): Windows case-colliding meeting file (`PC-1.jsonl`) is overwritten without being heard, losing events.**
  - *Case:* On Windows, `<meeting>/<app>/devices/` holds `PC-1.jsonl` (capitalised, e.g. renamed by a user or sync tool) containing an event of `pc-1` not present at home. `Journal(home, "pc-1", meeting=meeting, app="my-app")` writes another event and calls `sync()`.
  - *What goes wrong:* `sync()` checks `valid_device("PC-1")` -> `False`, records `"PC-1.jsonl isn't read: its name isn't a device's"`, and executes `continue` **without setting `whole = False`**. `_send()` then runs `os.replace("pc-1.jsonl.tmp", "pc-1.jsonl")`, which on case-insensitive Windows overwrites `PC-1.jsonl` with the home journal. The unheard event in `PC-1.jsonl` is permanently lost from both the meeting place and home.
  - *Fix:* Before `continue` on an invalid device name in `sync()`, if `device.casefold() == self._device`, set `whole = False`.

- **M2 (`safety`) — Step 40 (`v2/thinkerer/flows/privacy.py:109-111, 281-294`): dangling link/junction at `projects\<app>\work` lets Strict off write `privacy = "normal"` while `strict_app` stays `True`.**
  - *Case:* A registered strict app `secret` has a broken junction (or symlink) at `projects\secret\work`. `reads.strict_app(ctx, "secret")` returns `True` (fail-closed in `reads.work_rules`). The user calls `privacy.set_switch(ctx, "secret", "strict", False, confirmed=True, h=ask.h)`.
  - *What goes wrong:* `privacy._read` catches `FileNotFoundError` from `(records / "work").iterdir()` and sets `folders = []`, leaving `unread = False` and `linked_strict = False`. `_lift` therefore succeeds, writes `privacy = "normal"` into `projects.toml`, and appends `"Turned Strict off"` to the timeline — contradicting `reads.strict_app` (still `True`) and leaving `projects.toml` loosened if the broken link is later removed.
  - *Fix:* In `privacy._read`, check `reads._is_link(records / "work")` before/on `FileNotFoundError` (matching `reads.work_rules`) and set `linked_strict = True`.

- **M3 (`safety`) — Step 40 (`v2/thinkerer/engine/claude.py:524-548`, `v2/thinkerer/engine/agy.py:979-1019`): stop file written right after `still()` is ignored before `feed()` and missed altogether by fast runs finishing within `poll` (2.0 s).**
  - *Case:* A run passes `still()` right as `privacy.set_switch(ctx, "app", "strict", True)` finishes writing `projects.toml` and creates `state\run-files\<run_id>\stop`, before `feed()` starts; the process finishes in under `poll` (2.0 s).
  - *What goes wrong:* `claude.run` (and `agy.run`) still starts `feed` (sending the prompt under looser rules) and `proc.wait(timeout=poll)` returns and `break`s before `asked_to_stop(rf)` is ever called. The run exits with `stop = "finished"`, and its caller settles the output produced under the looser rules.
  - *Fix:* Check `asked_to_stop(rf)` once immediately before starting `feed` (killing without sending the prompt if present), and once more after `proc.wait` returns before keeping `w.stop == "finished"`.

- **M4 (`safety`) — Step 39 (`v2/thinkerer/flows/reads.py:419, 669-706, 755-777`): `reads.guard` misses work-level `never_read`, `work/*/repo` anchors, and junctions in `projects\<app>` or `ideas\attachments\`.**
  - *Cases (all reproduced with `reads.guard(ctx, spec) is None`):*
    1. Normal app `alpha` with `extra_deny = ["Read(/raw_data/**)"]` and `work\w1\rules.json` setting `never_read: ["secret.csv"]`. A spec with `add_dirs = [projects\alpha]`, `meta = {"app": "alpha", "work": None, "player": "claude"}` and `deny = run_deny(ctx, "alpha", None, commands=False, folders=[projects\alpha])` lacks both `w1`'s `never_read` and `/raw_data/**` anchored under `work\w1\repo`, yet passes `guard`.
    2. A spec with `cwd = projects\alpha\work\w1\repo` whose `meta` omits `"work"` lacks `w1`'s `never_read`, yet passes `guard` (instead of inferring `work` from the path under `projects\<app>\work\<w>`).
    3. Strict app `secret` with a junction `projects\secret\shortcut -> your_secret` (holding `data.mat`): a spec with `add_dirs = [projects\secret]` and `deny = run_deny(...)` (missing `_link_rules`) passes `guard`, because `_records_data` only inspects `work`, `work\*`, `work\requests`, `work\*\app`, and `work\*\repo`.
    4. Real `propose` spec (`cwd = ideas/`) mentioning strict app `secret` when a junction `ideas\attachments\foo\shortcut -> your_secret` exists: `_walk` skips `ideas\attachments` completely (`reads.py:419, 701`) without checking for links inside it, so `guard` passes it.
  - *Fix:* In `_app_problem`, derive `work` from any `projects\<app>\work\<w>` path when `meta["work"]` is absent; when `projects\<app>` (or `work`) is in `folders`, require every work's `never_read` and anchors on `work\*\app`, `work\*\repo`, `work\requests` (matching `reply_reads`); check links anywhere under `projects\<app>` (unless closed in `spec.deny`) and inside `ideas\attachments\` (even while skipping ordinary attached files).

- **M5 (`safety`) — Step 39 (`v2/thinkerer/flows/reads.py:747-777`, with Step 40's `still()`): `reads.guard` does not check `commands`, `internet`, or `sites` against the app/work's effective rules, so a run starting while those are tightened still runs with the revoked access.**
  - *Case:* A build spec is built with `tools=["Read", "Bash"]` and `network=rules.network(eff)` (`packages` + `api.example.org`). Before `claude.run` writes `current_run.json`, the user sets `commands = False`, `internet = "none"`, and `sites = []`. `runs.stop_live` sees no current run, and then `still()` calls `reads.guard(ctx, spec)`.
  - *What goes wrong:* `guard` only checks `"*"` in `allowedDomains` for strict apps (`reads.py:765`) and never checks `eff.values["commands"]`, `eff.values["internet"]`, or `eff.values["sites"]`. `guard` returns `None`, and the run starts with `Bash`, PyPI/npm, and `api.example.org`.
  - *Fix:* In `_app_problem`, verify against `rules.effective` (without requiring the user's folder to be online if `deny` already checked): refuse `"Bash"` when `commands` is `False`, refuse non-empty `allowedDomains` (or domains outside `rules.network(eff)["allowedDomains"]`, allowing known `extra` hosts if marked) when `internet`/`sites` tightened.

- **M6 — Step 39 (`v2/thinkerer/flows/reads.py:41, 701`): `reads.guard` refuses legitimate `propose` and `revise` runs mentioning a strict app when `ideas\` holds v2's own `.jsonl` timelines or `.png` sketches.**
  - *Case:* Strict app `secret` has `extra_deny = ["Read(*.jsonl)"]` (or `Read(*.png)`). An unrelated idea has a conversation (`ideas\timelines\<key>.jsonl`) or a drawing (`ideas\wishes\<key>\a.png`). An idea `"A companion tool for \`secret\`"` builds a real `proposal.PROPOSE` spec (`cwd = ideas/`).
  - *What goes wrong:* `OWN_DOCUMENTS = (".md", ".json")` does not include `.jsonl` (or `ideas\timelines\` / `ideas\wishes\`). `_walk` flags `ideas\timelines\<key>.jsonl` (or `ideas\wishes\<key>\a.png`) as data of `secret` and refuses the run.
  - *Fix:* Extend `OWN_DOCUMENTS` to include `.jsonl` (and exempt `ideas\wishes\*\*.png` sketches, or walk `ideas\` by v2's own known document types while still refusing links).

- **M7 (`safety`) — Step 40 (`v2/thinkerer/flows/privacy.py:150, 219-239`): retrying Strict on after a mid-switch error is a no-op, leaving `refresh_copy` unset, work `internet: "open"`, and `base_session` intact.**
  - *Case:* App `app` has a copy, a work `w1` with `internet: "open"` and a saved `base_session`. `privacy.set_switch(ctx, "app", "strict", True)` succeeds on write 1 (`_set` writes `privacy = "strict"` to `projects.toml`) and then fails with `OSError` on `_mark_copy`. The user retries `privacy.set_switch(ctx, "app", "strict", True)`.
  - *What goes wrong:* `_changes` returns `[]` as soon as `st.settings.get("privacy")` is `"strict"` (`privacy.py:150`). The retry returns `[]` without marking `refresh_copy`, closing `w1`'s `internet: "open"`, dropping `w1`'s `base_session` (and transcript), or stopping live runs.
  - *Fix:* In `_changes(ctx, st, "strict", True)`, also return the remaining changes when any of `OFF_WHEN_STRICT` is on, any app/work has open internet, `st.bases` is non-empty, or `st.has_copy and not st.marked` (so retrying Strict on is idempotent and completes a partial switch).

- **M8 (`safety`) — Step 40 (`v2/thinkerer/flows/rules.py:400-408`): `rules.change(..., "privacy", "strict", work="w1")` makes every work of the app strict, but fails to stop a live run on another work (`w2`).**
  - *Case:* App `app` has works `w1` and `w2`; a live run is going on `w2` (`cur["work"] == "w2"`). `rules.change(ctx, "app", "privacy", "strict", work="w1")` runs.
  - *What goes wrong:* `rules.effective(ctx, "app", "w2").strict` becomes `True` (step 38 rule 4: strict anywhere is strict everywhere), but `_end_looser` calls `runs.stop_live(ctx, app, runs.STRICTER, work="w1")`, which filters out `w2` (`runs.py:487`) and leaves `w2` running under looser rules.
  - *Fix:* Pass `None` instead of `work` to `runs.stop_live` when `kind == "privacy"`.

### Should

- **S1 — Step 39 (conductor's addition in `v2/thinkerer/engine/trigger.py:393-447, 859-911`): `Decision.one_task` / `Pass.refused` has three edge-case flaws.**
  1. `env_checks.json` is keyed by `problem` text alone (`trigger.py:418`). When two tasks fail `flow check 1` with the same problem text (e.g. `refresh_copy`), the second overwrites `entry["check"]` with its own task key; when the second task later passes, `note_environment` deletes `kept[problem]`, resetting the first task's 24-hour Needs-you timer. Key by `(check, problem)` or track per-check timers.
  2. Global `guard` refusals (broken `projects.toml` or unplaceable folder) set `one_task=True`, so `step(p)` loops across every queued task (up to `MOST_REFUSED = 50`) and re-runs `run_upkeep(p)` on every turn (`trigger.py:891`). Either return `one_task=False` for global refusals or skip `run_upkeep` on retry turns after a refusal.
  3. `q.held` is only appended to `d.reasons` when `d.action == "skip"` (`trigger.py:904`), so if Task A is refused and Task B runs, `last_decision.json` drops Task A's wait.

- **S2 — Step 40 (`v2/thinkerer/flows/privacy.py:362-383`): concurrent tightening `set_switch` writes duplicate history/timeline entries.**
  - Inside `journal.action` + `reads._lock`, `changed = _changes(ctx, st, switch, on)` is recomputed (`privacy.py:362`), but when `changed` is empty (another caller already flipped the switch while waiting for the lock), `set_switch` does not return `[]`: it runs `_make_strict` / `_set` again and appends a second `"Turned Strict on"` timeline entry while returning `[]`. Add `if not changed: return []` inside the lock (after the `Stale` check for loosening).

- **S3 — Step 40 (`v2/thinkerer/flows/rules.py:387-397`, `v2/thinkerer/store/journal.py:519-522`): runs are stopped unnecessarily on two non-tightening changes.**
  1. `rules.takes_away("sites", ...)` stops live runs when removing a site even while `was.values["internet"] == "open"` (where `sites` is unused). Pass `was` (or `internet`) so removing a site while open doesn't stop runs.
  2. `journal.take_back` calls `runs.stop_live` for every `act.kind == "rule"`, including taking back a `words` rule (which changes no sandbox lock) or taking back a tightening rule (which loosens).

- **S4 — Step 36 (`v2/thinkerer/flows/approval.py:451-471`): hard crash in `_into_app` leaves orphaned `work\<stem>\` and `"Approved"` timeline entry.**
  - A Python exception rolls back cleanly, but a hard kill (power cut / SIGKILL / Order 66) between `_work`/`_entry` and `rewrite(APPROVED)` leaves `work\<stem>\item.json` and an `"Approved"` timeline entry while the proposal stays `PROPOSED`. `finish` ignores it, a subsequent `reject()` leaves `work\<stem>\` orphaned, and a subsequent `approve()` + `take_back()` fails to remove `work\<stem>\` or the timeline entry.

- **S5 — Step 36 (`v2/thinkerer/flows/approval.py:315, 655`, `v2/tests/test_approval.py`): two security/privacy rules have no test that fails without them.**
  - Found by rule-removal mutations: (1) dropping `note` from `said` in `approval._start` (`approval.py:315`) passes all tests in `test_approval.py` and `test_step36.py` (and `_copy_into_app` runs its late check *before* `_entry` writes `note` to the timeline, so a strict app named only in `note` would silently make a normal app); (2) dropping the `.git`/`git~1` archive-member check in `approval._unpack` (`approval.py:655`) passes all tests. Add one test for each.

- **S6 — Step 83 (`v2/thinkerer/migrate/v1.py:238-262`): `V1.projects()` disagrees with `reads.strict_app` in two strictness cases.**
  1. `v1.py:245` strips whitespace (`privacy.strip().lower()`), so `privacy = " normal "` produces `strict=False` with no `Problem`, whereas `reads.strict_app` (`reads.py:303`) does not strip and treats `" normal "` as `strict=True`. Match `reads.py` (don't strip, or treat whitespace-padded `"normal"` as odd + strict + Problem).
  2. `V1.projects()` ignores `lab\*\rules.json`, whereas v1 allows per-item `rules.json` with `privacy: "strict"` and `reads.strict_app` makes any app with a strict/unreadable work `rules.json` strict everywhere. Either read `lab\*\rules.json` in `V1` or explicitly check it in step 85 before copying `copies\`.

- **S7 — Step 49 (`v2/thinkerer/flows/maps.py:718-727`): `code_units` ignores a whole-app scope `"."`.**
  - `maps.code_units(["src/app.py"], ["."])` returns `[]` instead of `["."]` because `_path(".")` is `""` and line 725 checks `or not c` without `or not s`, contradicting the docstring ("or one that holds a path"). (Carried over from v1's `runner\maps.py:558`.)

### Nit

- **N1 — Step 38 (`v2/thinkerer/store/apps.py:312, 378-385, 393`):** `_read_file` still calls `_toml_path(ctx).read_bytes()` instead of `files.read_bytes(...)` (unlike `read_projects` and `projects_problem`); `_set_line` uses `old.partition("#")` instead of `_comment_at`, dropping an inline comment if the value itself contains `#`. Mixed line endings turning to CRLF in `_set_values` is not worth a fix (local Windows file).
- **N2 — Step 81 (`v2/blocks/phone-sync/reference/journal.py:217, 232-243`):** `parse` and `line_of` check `DEVICE` rather than `valid_device`, so `line_of` accepts reserved Windows names like `"con"` that `read()` rejects.
- **N3 — Step 83 (`v2/thinkerer/migrate/v1.py:183`):** `V1.ideas()` uses `.splitlines()` (which splits on U+2028/U+2029/U+0085), unlike `maps.py`'s explicit `\r\n|\r|\n` split.

---

## Rulings on every doubt in the step reports

### Step 40 (`40-report.md`)
1. `safety` — `gemini_checks = "never"` on non-strict app still allowed Gemini to build: **accepted** (already fixed in `41862fc` via `queue.kept_out` and `reads.guard`, verified).
2. `safety` — tightening non-privacy rules didn't stop live runs: **must** (conductor added `_end_looser`/`stop_live`, but see **M5**, **M8**, and **S3** for remaining gaps/over-stopping).
3. `safety` — Strict on failing after write 1 makes retrying a no-op, leaving `refresh_copy` unset (and work `internet`/shared starts behind): **must** (see **M7**; step 55 tracking copy privacy is also good defense-in-depth, **for a later step**).
4. `safety` — inline-table `projects.toml` failing first write didn't stop live runs: **accepted** (already fixed via `try/finally: runs.stop_live`, verified).
5. Stopped reply gets `"couldn't answer"` and isn't retried: **for a later step** (step 65).

### Step 39 (`39-report.md`)
1. `safety` — `run_deny` gives no link rules: **for a later step** (steps 42/45; see **M4** for links in `guard`).
2. `safety` — `guard` checks records' code folders only, relying on `reply_reads` for links elsewhere in `projects\<app>`: **must** (see **M4**, reproduced in `REPRO 2a`).
3. `safety` — `Bash` ignores `Read` deny rules on attachments: **for a later step** (step 45, SPEC 13).
4. `safety` — file arriving between `guard` and run start: **for a later step** (step 55; see **M3** for the `still()`-to-`feed()` stop-file window).
5. Refusal ended the whole pass (E48): **should** (conductor added `Decision.one_task`/`Pass.refused`, but see **S1** for its three edge cases).
6. Strict rule matching a program document outside `ideas\`/`state\` counts as data: **accepted** (and see **M6** for v2's own `.jsonl`/`.png` inside `ideas\`).

### Step 38 (`38-report.md`)
1. `safety` — broken-rules alert has `app=None`, `private=False`: **for a later step** (step 102 phone sender; desktop notifications already use generic `NOTICES["alert"]`).
2. "Read once a pass" reads twice (STATUS.md + notifications): **accepted**.
3. Broken `.claude\settings.json`/`settings.local.json`/`.claude_audits\config.json` or missing user folder gives no Needs-you alert: **for a later step** (step 55).
4. `deny_rules(eff)` isn't anchored to folders: **accepted** (`reads.run_deny` anchors them).

### Step 36 (`36-report.md`)
1. `safety` — attachments and `wishes.json` not searched for strict app names: **accepted** (closed in step 39, verified).
2. `safety` — message written between approval start and copy not searched: **accepted** (closed in step 39, verified).
3. `safety` — step 42 must check `APPROVED` and skip `approving` apps: **for a later step** (step 42; see also **S4**).
4. `safety` — step 43 must not auto-enable `gemini_checks` for `strict_from` apps: **for a later step** (step 43).
5. Approval of a new app that starts strict is never learned: **accepted**.
6. Strict app with an everyday-word name/title makes many new apps start strict: **accepted** (fail-safe; reversible on About).
7. Hand-edited `APPROVED` waiting on broken `projects.toml` only logged: **accepted** (closed in step 38 via `needs.py`).
8. v1 migration needs work folders or `decisions.json` before `finish`: **for a later step** (step 88).
9. Hand-edited `Origin: test` set to `APPROVED` is reverted: **accepted**.
10. Pending reply or later message on idea after approval writes to idea timeline: **for a later step** (step 65).
11. Built-here app with neither folder nor copy has no source for `code_folder` on a later change: **for a later step** (step 42).
12. Half-done approval whose original proposal was deleted by hand stays half-done: **accepted**.
13. Drawings removed at approval; step 53 may want the picked one: **for a later step** (step 53).

### Step 83 (`83-report.md`)
1. `safety` — project strict here (`"Strict"` or odd value) wasn't strict in v1, so v1 copy holds data: **for a later step** (step 85; also see **S6**).
2. `safety` — unregistered `projects\<name>\` folder has `strict=False`: **for a later step** (step 85; documented on `Project.registered`).
3. Made-up folder can't put old root path in `runs.json`/`results.json`: **for a later step** (steps 85–86).
4. `ideas\proposals\_*.md` listed here, skipped by `load_proposals`: **for a later step** (step 84).
5. Unpaired surrogate in JSON accepted: **accepted** (bytes copied verbatim).

### Step 49 (`49-report.md`)
1. `safety` — untouched children/connections of a kept-by-ours part removed without clash line: **accepted** (matches v1 and rules 13/15; `compare(ours, merged)` lists them in step 50).
2. `safety` — second `note:`/`code:` line dropped the first: **accepted** (fixed in `d955cf4`, verified).
3. Operations/`render` can push a map near `MAX_TEXT` over `MAX_TEXT`: **for a later step** (step 50).
4. Two connections `a -> b`: clash doesn't say which; relabelling is remove + add: **accepted**.
5. `clean` left unpaired surrogates: **accepted** (fixed in `d955cf4`, verified).
6. `shown_at`/`path`/`children`/`within` raise `KeyError` on unknown part: **for a later step** (step 50).

### Step 81 (`81-report.md`)
1. `safety` — rule 15 overwrote own meeting copy when home couldn't take it whole: **accepted** (fixed in `adbca27`; see **M1** for Windows case-collision overwrite).
2. `safety` — forged meeting lines pinning `seq`/`at` or filling home journal: **accepted** (`seq` clamping fixed; 9999/filling documented in `README.md` with signing).
3. `safety` — wiped home + slow cloud folder sending shorter journal under old name: **accepted** (name stored beside home journals under `getNoBackupFilesDir()`).
4. Duplicate JSON key in one object: **accepted** (documented in `kotlin-notes.md`).
5. Failed `fsync` + failed `truncate` leaves line on disk despite `JournalError`: **accepted** (`_stale = True` reloads disk on next call).

### Step 82 (`82-report.md`)
1. `safety` — full journal requires sync under old name before switching device name: **accepted** (documented across all three texts).
2. `safety` — Android Auto Backup: **accepted** (looked up and fixed to `getNoBackupFilesDir()`).
3. `safety` — in-place write in SAF picked folder briefly truncates meeting file: **accepted**.
4. Cloud drive folder on phone untried: **accepted** (marked untried in all three texts).
5. Identical `(at, device, seq, id)` tie keeps first heard: **accepted** (documented in brief and `kotlin-notes.md`).
6. `cases.json` lacks negative/refused line cases: **for a later step** (before first Android build).

---

## Checked and found right

- **Rule-removal mutations (18 privacy and user-yes rules removed one at a time in throwaway temp copies, beyond the builders' reports):** **16 of 18 were killed** by existing tests (the 2 survivors are `S5`). Killed:
  - `approval.py`: saving `strict_from` on late mention (`M36-2`), rolling back half-made work folder on failure in `_into_app` (`M36-4`).
  - `rules.py`: checking `work_rules` when `work is None` (`M38-1`), refusing `~`/`//` in `never_read` (`M38-2`), `not eff.strict` guard in `network()` (`M38-3`), downgrading open internet on `privacy="strict"` in `change()` (`M38-4`).
  - `reads.py`: checking `wrap_up_writable` for strict data (`M39-1`), checking `wrap_up_writable` against user folders (`M39-2`), disallowing closed code folder when `Bash` is present (`M39-3`).
  - `privacy.py`, `rule_card.py`, `journal.py`: writing app `strict` before clearing work `strict` in `_lift` (`M40-1`), `gemini_checks="never"` refusing `allow_gemini=True` (`M40-2`), sorting `privacy: strict` first in `rule_card.check` (`M40-3`), preventing silent loosening of stricter work in `_for_work` (`M40-4`), treating odd `loosens_back` values as `True` in `journal._load` (`M40-5`).
  - `phone-sync/reference/journal.py`: unlinking pre-existing `.tmp` before `xb` create (`M81-1`).
  - `migrate/v1.py`: propagating `strict` across case-colliding project names (`M83-1`).
- **Write ordering and rollback in `privacy.py`:** `_allow` writes history and timeline first and rolls both back on failure, writing the loosened setting last; `_lift` sets app-level `strict` before clearing work-level `strict`, and removes `"privacy"` from a registered app's `rules.json` only while `projects.toml` still says `"strict"`.
- **`queue.checks_allowed` and `kept_out` (`engine\queue.py`):** separate `gemini_checks` vs `allow_gemini`, and `gemini_checks = "never"` blocks Gemini for both building and checking (including on non-strict apps) in both `queue.py` and `reads.guard`.
- **`bases.settle_base` / `warm_base` (`engine\bases.py`):** `_still_held` prevents a concurrent run from writing a dropped `base_session` back after Strict on, and `warm_base` runs `check` (`last_look`) before sending.
- **`approval._approve_new` and `timeline.copy_idea`:** lock-checked name retry, `approving` + `copied` idempotency, `timeline.copy_idea` sorted dual-locking and idempotency, `code_folder` refusing any symlink/hardlink in tar archives before unpacking, and `note_decisions` preventing a run from approving by writing `Status: APPROVED`.
- **`maps.py`:** quadratic regex fix, `# Map` vs `# Map of things` with `saw_title`, preserving `intro`/`other` and multiple `note:`/`code:` lines, top-down depth pruning and cycle-member-only detaching in `_settle_holders`, field-by-field connection merge.
- **`phone-sync` (`reducer.py`, `prompt.md`, `kotlin-notes.md`, `README.md`, `cases.json`):** `Replica` incremental vs refold logic, `last_writer` immutability, all 7 constants matching `journal.py`, `prompt.md` under 8,000 chars with no `{{`, `getNoBackupFilesDir()` and Android docs dates consistent across all three texts.
- **Full suite:** `python v2/tests/run_all.py 12` passed cleanly (2,635 passed, 3 skipped, 0 failed).

---

## Not verified

- **Real Claude Code, `agy`, Ubuntu/WSL sandbox, or Android/Kotlin:** no real runs, no WSL calls, no real Syncthing/cloud folder, and no live Android device/emulator. Stopping a running Ubuntu process via the stop file is verified only in unit tests with fakes, not live in WSL.
- **Real symlinks to files on Windows:** tests and repros used Windows directory junctions (`mklink /J`), since creating file symlinks requires elevated privileges on this PC.
- **Files not read line-by-line** (all ran in `run_all.py 12` and were exercised by our 18 rule-removal mutations):
  - Unit tests: `v2/tests/test_rules_layers.py`, `test_approval.py`, `test_maps.py`, `test_v1.py`, `v2/blocks/phone-sync/tests/test_journal.py`, `test_reducer.py`, `test_cases.py`, and the diff additions to `test_agy.py`, `test_apps.py`, `test_bases.py`, `test_claude.py`, `test_journal.py`, `test_needs.py`, `test_queue.py`, `test_reply.py`, `test_status.py`, `test_trigger.py`, `test_trigger_run.py`, `test_watch.py`.
  - Acceptance test files: `v2/tests/acceptance/test_step36.py`, `test_step38.py`, `test_step39.py`, `test_step40.py`, `test_step49.py`, `test_step81.py`, `test_step82.py`, `test_step83.py`.
  - Part A's steps and modules (`35, 109, 110, 37, 111, 112`), checked in the parallel Part A chat.
  - Pre-G5 code outside the `61b060a..HEAD` diff and surrounding context.

## Questions for the user

none
