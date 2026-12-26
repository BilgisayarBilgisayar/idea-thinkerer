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

## Claude's answers (2026-12-26)

By Claude Opus 5.6 (the fixer of part B). M1 to M8, S1 to S7, N1 and N2 are **fixed**; N3 is **not a problem**. Each new test was
run on a copy of the code from before the fixes and failed there, or, where it needs a name that is new, with that fix taken out
in a throwaway copy (said below). The whole suite after the last change: 2,690 tests, none bad, 3 skips.

### M1: fixed
- **What changed** (`v2\blocks\phone-sync\reference\journal.py`, `Journal.sync`): a file in the meeting place whose name is this
  device's own but for its capitals (`PHONE-1.jsonl`, `phone-1.JSONL`) isn't read, is a problem in the answer, and stops the
  sending until it has its name back. Where the disk keeps both names apart (both are listed), the app sends as before.
- **The three texts** say it now: `README.md` (what the user does: gives the file its name back), `prompt.md` (the app
  neither renames nor deletes it), `kotlin-notes.md` (the reading and the sending part).
- **Tests** (`tests\test_journal.py`): `test_an_own_copy_in_other_capitals_is_not_written_over` (before: `sent` was 1 and the
  event was gone), `test_another_devices_copy_in_capitals_stops_nothing` (holds before and after).

### M2: fixed
- **What changed** (`flows\privacy.py`, `_read`): whether an app's rules can all be read is asked of `reads.work_rules`, the
  same function `strict_app` and the runs ask. So a `work` folder or a work that is a link leading nowhere refuses Strict off.
- **Test** (`test_privacy_switches.py`): `test_a_work_link_that_leads_nowhere_keeps_strict_on` (both links; before: no refusal).

### M3: fixed
- **What changed** (`engine\claude.py`, `run`, `stopped_late`; `engine\agy.py`, `run`): the stop file is looked for once right
  before the prompt is given, and once more after the process has ended and `runs.clear_current` has run, before the run's
  files go. A run found stopped there ends as `killed: <reason>`, so no flow settles it.
- **Tests** (`test_claude.py`, `test_agy.py`, class `Stopped`): `test_a_stop_left_before_the_prompt_holds_it_back` (before: the
  prompt was given), `test_a_stop_left_while_the_run_ends_still_counts` (before: `finished`).

### M4: fixed
- **What changed** (`flows\reads.py`): `run_deny` itself gives more, so what builds a run and what checks it can't differ. For
  the app's records or their `work` folder: every work's `never_read`, and the app's rules anchored in each code folder, those
  still to come too. For a folder of one work: that work's. `reply_reads` uses the same helpers.
- **The guard** also takes the work from a path the run may write. For a strict app it looks for links anywhere in the records it
  gives (`_open_link`): one that `reply_reads` would close must be closed in the run's `deny`, by itself or by a folder around
  it; with `Bash` any such link refuses. In `ideas\attachments\` files don't count, links and folders that can't be listed do.
- **Bounded:** no link is followed, no file opened, `.git` and the code folders (looked through already) are left out.
- **Tests** (`test_reads.py`, `GroupCheck`): `test_the_records_bring_the_rules_of_every_work`,
  `test_a_folder_of_one_work_brings_its_rules`, `test_a_link_anywhere_in_a_strict_apps_records`,
  `test_a_link_in_what_the_user_attached` (all failed before); `test_a_reply_has_all_of_it` holds that a real reply still passes.

### M5: fixed
- **What changed** (`flows\rules.py`, `beyond`; `flows\reads.py`, `_app_problem`): the guard compares the finished spec with the
  rules in force now: commands, and every site it asks for. As it is asked again as `still`, the case of the finding is closed.
- **Where a run's tools and network are built** (looked up first): `phases.build_spec` (from the flow's `RunSetup`; no flow
  gives a network yet: propose, revise, wishes, shelf, taste and learn have no `Bash` either), `reply.lane_spec` (none),
  `bases.step_base` (a copy of the step's), `bases.warm_base` (what the base saved, with `Bash` in Ubuntu).
- **Never refused:** `localhost`; the hosts some kinds of app are built from, now in `rules.BUILD_HOSTS` (v1's list: Android and
  Gradle, .NET, Go), while the internet is package downloads or open; an audit's own fixed git commands while commands are off.
- **Not as the finding words it:** the sites are compared only for a run with commands, or of another family than Claude (whose page
  tool goes by that list). A Claude run without commands can't use the list, and the sealed `test_step39` wants such a one to pass.
- **Tests** (`test_reads.py`, `GroupCheck`): `test_rules_that_became_stricter_since_the_spec_was_built`,
  `test_the_open_internet_taken_away`, `test_what_an_ordinary_run_has` (all failed with the call of `beyond` taken out).

### M6: fixed
- **What changed** (`flows\reads.py`, `_own_document`): `ideas\timelines\*.jsonl` and `ideas\wishes\<key>\*.png` are the
  program's own by their place. The same kinds of file anywhere else in `ideas\` still count.
- **Test** (`test_reads.py`): `test_the_programs_talks_and_drawings` (before: the run was refused).

### M7: fixed
- **What changed** (`flows\privacy.py`, `_make_strict`, `_finished`, `_changes`): the history's word that the app was made strict is
  the last write, after what was running was asked to stop. Until it is there, pressing Strict on does the whole again; every part of
  it can be done twice. Once it is there a press writes nothing, also when the user allowed Gemini afterwards.
- **A `privacy: strict` line on a card** (`flows\rule_card.py`, `apply`) finishes it too, though the app is strict already.
- **Tests** (`test_privacy_switches.py`): `test_pressed_again_it_finishes_what_stopped_halfway` (each write fails in turn, for both
  kinds of app; then a third press is nothing), `test_a_stop_that_failed_is_tried_again`; `test_rule_card.py`:
  `test_a_strict_line_finishes_a_switch_that_stopped_halfway` (all failed before).

### M8: fixed
- **What changed** (`flows\rules.py`, `_end_looser`): a change to strict asks the runs on all of the app's work to stop.
- **Test** (`test_rule_card.py`): `test_strict_for_one_work_ends_the_runs_of_all` (before: the other work's run went on).

### S1: fixed
- **Timers** (`engine\trigger.py`, `note_environment`): two tasks with the same problem each have their own entry and day; Needs you
  says the words once. The newest 200 are kept, since a task that is gone never passes.
- **A no to every run** (`phases.EveryRun`): the guard answers so for a broken `projects.toml`, a folder that can't be placed, and an
  error while looking for your folders. The pass ends there, and any task the check gets further with clears it.
- **The wait** (`_save_decision`): the last decision names why refused tasks wait, also when it is a run.
- **Decided:** the upkeep still runs on each turn after a refusal about one task (50 at most); what holds for all takes one turn.
- **Tests** (`test_trigger.py`): `test_one_problem_of_two_tasks_has_two_days_and_one_alert`, `test_only_so_many_are_remembered`,
  `test_a_no_to_every_run_ends_the_pass`, `test_a_wait_is_not_hidden_by_the_run_after_it` (all failed before); `test_reads.py`:
  `test_which_nos_are_for_every_run` (before: there was no such kind of no).

### S2: fixed
- **What changed** (`flows\privacy.py`, `set_switch`, `_press`): when nothing is left to change once the locks are held, the
  press ends with `[]`: no action, no entry, no stop. `make_strict` (a card's) looks again too.
- **Test** (`test_privacy_switches.py`): `test_two_presses_at_once` (before: two actions).

### S3: fixed
- **What changed:** `rules.takes_away` knows the internet: with it open, a site less stops nothing. A rule's action keeps whether taking
  it back may forbid something (`journal.Action.tightens_back`, set by `rule_card.apply`); `take_back` stops the runs only then. Missing
  or odd, as in an older journal, counts as yes; a privacy switch taken back always stops them.
- **Tests:** `test_rule_card.py`: `test_a_site_less_while_the_internet_is_open_ends_nothing`,
  `test_taking_back_what_forbids_nothing_leaves_the_run` (both failed before); `test_journal.py`: `test_which_ones_end_what_runs`
  (failed with the condition taken out).

### S4: fixed
- **What changed** (`flows\approval.py`, `_Half`, `_settle`, `_undo`, `_into_app`): before its first write, an approval into an app
  leaves `state\approval.json` (which proposal, the note, what was there before), and takes it away after its last. No run writes there.
- **After a power cut:** the next pass finishes the approval the user gave, note included, as a new app's is finished. When the user
  decides about the same proposal first, what was begun is taken away before his answer is written. The attachments' originals
  go only when the work has every one of them, the same.
- **Tests** (`test_approval.py`): `test_a_power_cut_is_finished_by_the_next_pass`, `test_a_power_cut_and_then_another_answer` (stopped in
  five and four places; no, and yes with Take it back), `test_a_power_cut_loses_nothing_that_came_after`,
  `test_what_cannot_be_taken_away_yet_holds_the_next_one` (all failed with `_settle` doing nothing).

### S5: fixed
- **Tests** (`test_approval.py`): `test_named_only_in_the_approvals_own_note` (failed with `note` taken out of `_start`),
  `test_a_file_in_a_git_folder` (failed with the check taken out, and with its spellings taken out).

### S6: fixed
- **What changed** (`migrate\v1.py`, `projects`, `_strict_rules`, `_strict_work`): spaces around `normal` count as odd: strict, with a
  Problem. A `lab\*\rules.json` that says strict, or can't be read or understood, makes its project strict (by the name in `item.json`, or
  the folder it lives in), and so does a `projects\<name>\rules.json`. When it can't be told whose it is, or a folder of `lab\` is a
  link, every project counts as strict, with a Problem. A new app's work makes no other project strict.
- **Tests** (`test_v1.py`): `test_a_space_around_normal_is_strict`, `test_work_that_is_strict_makes_its_project_strict`,
  `test_a_folder_of_work_that_is_a_link` (all failed before).

### S7: fixed
- **What changed** (`flows\maps.py`, `code_units`): a unit of the whole app covers every code path.
- **Test** (`test_maps.py`): `test_the_audits_of_a_part` has the case now (before: `[]`).

### N1: fixed
- `store\apps.py`: `_read_file` reads through `files.read_bytes`, and `_set_line` finds the comment with `_comment_at`. Test:
  `test_apps.py`, `test_a_comment_after_a_value_that_holds_a_hash_is_kept` (before: the comment was lost). Mixed line ends: left, as you say.

### N2: fixed
- `reference\journal.py`, `parse` (and so `line_of`) checks `valid_device`. Test: `test_a_name_windows_keeps_is_no_events_device` (before:
  `con` was taken).

### N3: not a problem
- Because v1's own `tasks.parse_inbox` splits with `splitlines()`, and its `state\inbox.json` is keyed by those pieces: split in
  another way, a line with such a character would lose its link. v2's `ideas.load_inbox` splits the same way.

### Doubts
- `safety`: a shared start is saved by `bases.step_base` a moment after its run is off the record. Strict on pressed in just that
  moment doesn't see it, and its conversation stays until the start is dropped as usual. Not closed.
- `safety`: turning `allow_gemini` or `gemini_checks` off, when the run on the app couldn't be asked to stop: the user gets the error, but a
  second press finds the switch off and doesn't try again (M7 closes this for Strict only).
- `safety`: links are looked for when a run is about a strict app. A run in `ideas\` that names no app isn't checked for a link there
  into a strict app's folder, and a normal app's records may hold a link to another app's folder.
- `safety`: a run that ended before the switch was pressed is still settled: what it read, it read under the rules of then.
- A shell run on a strict app that is given its whole records is refused when there is any link in them, even one a rule closes.
- When only the entry in the conversation failed after Strict on, a second press doesn't write it: the app is strict, and the history says so.

### Unit tests that changed
- `test_v1.py`, `test_what_is_strict`: it held that `" Normal "` isn't strict and is no Problem, which S6 ends; its case is `"Normal"` now.
- No other test's rule changed. `test_what_isnt_an_event` (phone-sync) and `test_the_audits_of_a_part` only got more cases.

### Sentences these fixes make untrue
- `steps\G5-brief.md`, step 39, rule 2 (what `guard` says no to): add commands or sites the rules don't give now; every work's `never_read`
  and the code folders' anchors for the app's records; for a strict app a link anywhere in its records or in `ideas\attachments\`. "The app's
  records count by their code folders only" holds for data files, not for links. Lines 673 and 701 say the same of the records.
- `steps\G5-brief.md`, step 40, silent question "*Strict on, twice?*": the second changes nothing once the first has ended; one that
  stopped halfway is finished. Line 705 ("pressing it again changes nothing"): it does the rest now, the copy's mark too.
- `steps\G5-brief.md`, step 40, on `still`: the stop file is also looked for right before the prompt, and once more after the run.
- `steps\G5-brief.md`, step 36, silent questions: a power cut while a proposal about an app is approved leaves `state\approval.json`, and
  the next pass finishes it.
- `SPEC.md` 3.3 (the end): the same, beside `approving`. 3.5 (the table of files): `state\approval.json`, written by `flows.approval`.
- `SPEC.md` 5.4 ("When the no is about that one task ..."): a no of `reads.guard` that holds for every run ends the pass too.
- `SPEC.md` 8.2: "a rule of one piece of work leaves runs on other work alone": but for strict, which is the whole app's. "or a Take it
  back": only one that makes something stricter.
- `steps\S1-brief.md`, step 83, on `strict`: "(spaces and capitals aside)" is capitals only, and the work's `rules.json` counts. Step 81, rule 16:
  a file named as the device's own but for the capitals is a problem too, and nothing is sent meanwhile.

### For the conductor
- **S4, a choice of mine:** the next pass finishes the approval rather than taking it away, since the user gave it and new apps do so. To have
  it taken away instead, `_settle` calls `_undo` in both cases.
- **An app made strict by hand** in `projects.toml` has no word of it in its history, so the first press of Strict on (or a card's strict
  line) does the whole once: Gemini off, the copy marked. That is the safer reading, but it would turn off an `allow_gemini` written by hand.
- **Step 41** takes its hosts from `rules.BUILD_HOSTS`; one that isn't there or in the package hosts would be refused by the guard.
- **Steps 42 and 45:** build a spec's `deny` with `run_deny` and the folders really given, or the guard refuses it. For a strict app's records
  add the link rules (`reads._link_rules`), as a reply does.
- **Step 55** clears `refresh_copy`; a Strict on that was never finished marks the copy again when it is pressed.
- **Step 68:** a rule changed from the page should give its action `tightens_back`; without it a Take it back stops the runs.
- **Step 85** can take `strict` from `V1.projects()` as it is: work that is strict is in it now. Checking the copies for data stays its own.
- Nothing is needed in part A's files.

### The conductor on the doubts (2026-12-26)

Read with the whole diff. Each of the four new tests was run without its fix in a throwaway copy, and failed there.

- **A shared start saved a moment after its run: fixed.** `bases.step_base` looks at the app's privacy before the run and after saving, and drops
  the start when it changed. `privacy._make_strict` looks for shared starts again after the app is strict. So whichever comes second sees the
  other. Tests: `test_bases.py`, `test_strict_pressed_as_the_run_ends_drops_the_base`; `test_privacy_switches.py`,
  `test_a_shared_start_saved_after_the_first_look`.
- **A second "off" of a Gemini switch: fixed.** It asks the runs again to stop, and writes nothing. Test: `test_off_pressed_again_asks_the_run_again`.
- **Links in a run that names no app, or a normal app's: accepted for Claude, fixed for Gemini.** Tried with Claude Code 2.1.337, the flags of
  `claude.command` and made-up files: `Read` and `Grep` on a junction to a folder outside are refused ("resolves through a symlink to ..., which is
  outside ..."), and a search of the whole folder doesn't follow it. Of Gemini's program that isn't known, so `guard` refuses its run when a
  folder holds a link to a place of the program's or the user's that isn't given (`reads._leads_out`). Test: `test_reads.py`,
  `test_a_link_out_of_the_folders_of_another_family`.
- **A run that ended before the switch was pressed: accepted.** It read under the rules of then, and nothing starts from it that `guard` doesn't look at.
- **A shell run given a strict app's whole records, with a link in them: accepted.** A shell isn't held back by a `Read` rule, and no built flow gives one.
- **The missing entry in the conversation after Strict on: accepted.** The history has it.
- **The fixer's choices are kept:** the next pass finishes an approval; an app made strict by hand gets the whole switch at the first press
  (`allow_gemini` goes off with it, which is the safer way); the sites are compared only where a run can use them; the upkeep after a refused task.
