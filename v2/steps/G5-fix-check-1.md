# Fix check G5 — Part 1: approval, rules, privacy, and side steps S1

Checked by Gemini (Gemini 3 Pro / Neon) on 2026-12-26 against `v2\RECIPE.md` (sections 7, 20.4, 20.6), `v2\steps\G5-check-B.md` (findings and Claude's answers), and commit `896ba5a`.

## What was read

- `v2\RECIPE.md` (sections 7, 20.4, 20.6) and `v2\steps\G5-fix-check-prompts.md`.
- `v2\steps\G5-check-B.md` (all findings, Claude's answers, fixer's doubts, and the conductor's rulings).
- Full diff of `896ba5a` across all 36 files (`v2/thinkerer/`, `v2/blocks/phone-sync/`, `v2/tests/`, `v2/SPEC.md`, `v2/steps/G5-brief.md`, `v2/steps/S1-brief.md`).
- Surrounding code where needed: `v2/thinkerer/flows/reads.py`, `privacy.py`, `approval.py`, `rules.py`, `rule_card.py`, `proposal.py`, `reply.py`; `v2/thinkerer/engine/claude.py`, `agy.py`, `bases.py`, `phases.py`, `trigger.py`; `v2/thinkerer/migrate/v1.py`; `v2/thinkerer/store/apps.py`; `v2/blocks/phone-sync/reference/journal.py`.
- Cross-part diffs touching shared files: `a6c6522` (`approval.py`, `proposal.py`, `reply.py`) and `9439d08 --stat`.
- Full test suite on the working tree: `python v2/tests/run_all.py 12` — **2,737 of 2,737 passed**, 3 skipped, 0 failed (75 s).

---

## Accept or insist (M1–M8, S1–S7, N1–N2)

Every original case and at least two adjacent cases were run on made-up temp folders. Per RECIPE 7.3–7.4, **insist** is used only for **must** items that still fail on a reproduced case.

| Item | Verdict | Verification and notes |
|---|---|---|
| **M1** (`safety`, phone-sync `journal.py`) | **Accept** | Reproduced `PC-1.jsonl`, `pc-1.JSONL`, and a junction named `PC-1.jsonl` on Windows: all refuse to send (`sent=0`), record the problem, and keep the file intact; `phone-1.JSONL` (another device) is ignored silently. `README.md`, `prompt.md`, and `kotlin-notes.md` match. |
| **M2** (`safety`, `privacy.py`) | **Accept** | Reproduced dangling junction at `projects\<app>\work`, dangling junction at `projects\<app>\work\w1`, and live junction at `work` holding strict `w1`: all refused with nothing written. Live junction to an empty `work` folder lifts cleanly (`strict_app` becomes `False`). |
| **M3** (`safety`, `claude.py`, `agy.py`) | **Accept** | Verified stop file before `feed`, fast exit `< poll` before `clear_current`, stop file arriving during `wrap_up` (converted to `killed:`), and unreadable stop files (invalid UTF-8 and a directory named `stop`). None feeds the prompt or settles as `finished`. |
| **M4** (`safety`, `reads.py`) | **Insist** | Original 4 cases pass, and real `propose`/`reply` flows pass. **Still fails in two reproduced cases:** (1) **Internal junction in a strict app's records (`reads.py:739-764`, `_open_link`):** strict app `secret` (`extra_deny = ["Read(*.mat)"]`), `projects\secret\work\w1\repo\data.mat`, and a junction `projects\secret\work\w2\link_to_repo` (or `projects\secret\sub\link_to_repo`) -> `projects\secret\work\w1\repo`; a run with `cwd = projects\secret\work\w2` (or `sub`) and `deny = run_deny(ctx, "secret", None, commands=..., folders=[cwd])` passes `reads.guard(ctx, spec) is None` **both without `Bash` and with `Bash`**. `_records_data` skips `w1\repo` because `given` is `w2`/`sub`, `run_deny` does not anchor `w1`, and `_open_link` calls `_shut_links(ctx, records, ...)` using `records` (`projects\secret`) instead of `target` (`w2`/`sub`), so `_shut_links` treats `w1\repo` as safely inside `records` and returns `names = []`. (2) **`spec.shell=True` without `"Bash"` in `spec.tools` (`reads.py:832`):** `_app_problem` sets `commands = "Bash" in spec.tools` (unlike `rules.beyond` at `rules.py:498`, which checks `spec.shell or "Bash" in spec.tools`), whereas `agy.py:401, 632` enables `run_command` from `spec.shell` alone. Reproduced: a spec on strict `secret` with `shell=True`, `tools=["Read"]`, `cwd=projects\secret`, and `work\w1\repo\data.mat` closed only by `Read(...)` passes `reads.guard(ctx, spec) is None`, bypassing shell refusals in `_records_data`/`_open_link` and `PUBLISH_DENY`. |
| **M5** (`safety`, `reads.py`, `rules.py`) | **Insist** | Original cases pass when `meta["work"]` is set or `writable` is in that work. **Still fails in a reproduced case:** normal app `alpha` (`commands=True`, `internet="open"`), work `w1` (`commands=False`, `internet="none"`), spec with `cwd = projects\alpha\work\w1\repo`, `writable = []` (e.g. a read-only/base/check run), `meta = {"app": "alpha", "work": None, "player": "claude"}`, `tools = ["Read", "Bash"]`, `network = {"allowedDomains": ["*"]}`. `reads.guard(ctx, spec)` returns `None`. In `_app_problem` (`reads.py:850-861`), `run_deny` infers `w1` from `folders`, **but `works` only collects `meta["work"]` and `writable`/`wrap_up_writable`**, never `folders`, so `rules.beyond` only checks `work=None` (app-level rules) and misses `w1`'s stricter `commands`/`internet`/`sites`. |
| **M6** (`reads.py`) | **Accept** | Real `propose` specs (Claude and Gemini) mentioning a strict app that denies `*.jsonl` and `*.png` pass with `ideas\timelines\*.jsonl` and `ideas\wishes\<key>\*.png` (including `.PNG`), while `ideas\rogue.jsonl` and `ideas\wishes\<key>\deep\x.png` are still refused. |
| **M7** (`safety`, `privacy.py`, `rule_card.py`) | **Accept** | Normal Strict-on failures at any write or `stop_live` finish on a second press, and a third press is a no-op that preserves a later `allow_gemini = True`. Note: see **NF6 (`should`)** for a stale-history case where a second press returns `[]` and leaves looser state behind, and **NF8 (`should`)** for `rule_card`'s empty timeline text. |
| **M8** (`safety`, `rules.py`) | **Accept** | `rules.change(..., "privacy", "strict", work="w1")` passes `None` to `runs.stop_live`, stopping live runs on `w2`, `w1`, and app-level replies alike, while non-privacy work changes still target only that work. |
| **S1** (`trigger.py`, `reads.py`, `phases.py`) | **Accept** | Verified per-task timers for identical problem text (`note_environment`), `MOST_NOTED = 200` cap, `phases.EveryRun` ending the pass on global refusals, and `_save_decision` keeping refused tasks' wait reasons when a later task runs. |
| **S2** (`privacy.py`) | **Accept** | Verified with two concurrent threads via `threading.Barrier(2)`: one returns `['privacy']`, one returns `[]`, 1 timeline entry, 1 journal action. |
| **S3** (`rules.py`, `rule_card.py`, `journal.py`) | **Accept** | Verified `takes_away("sites", ..., internet="open")` returns `False`, and `Action.tightens_back` stops runs on `take_back` only when `True` (or `kind == "privacy"`), defaulting missing/odd values to `True`. Small note: see **NF10 (`nit`)**. |
| **S4** (`approval.py`) | **Accept (with notes)** | Power cuts across the 5 writes finish cleanly on the happy path and `approve` + `Take it back` restores prior state; pre-existing user files in `work\<stem>` (`made=False`) are preserved on `_undo`. **Two `must` bugs were introduced in S4's own code:** see **NF1** (transient error during `finish()` destroys `state\approval.json` and loses the user's approval/note) and **NF2** (case-different stem on Windows makes `reject("fix-bug")` approve `Fix-Bug.md`). |
| **S5** (`test_approval.py`) | **Accept** | Both missing tests (`test_named_only_in_the_approvals_own_note` and `test_a_file_in_a_git_folder`) are present and fail without their rules. |
| **S6** (`migrate/v1.py`) | **Accept (with notes)** | Whitespace around `"normal"`, `lab/*/rules.json`, `projects/*/rules.json`, and `lab/*` links are handled. **One `must` and one `should` remain in S6's own code:** see **NF3 (`must`)** (`projects\<name>` or `projects\` as a junction returns `strict = False`) and **NF5 (`should`)** (strict `lab\<slug>\rules.json` with `kind: "repo"` and missing `project`/`home` returns `strict = False`). |
| **S7** (`maps.py`) | **Accept** | `code_units(["src/app.py"], ["."])` returns `["."]` and `code_units(["."], ["src"])` returns `["src"]`. |
| **N1** (`apps.py`) | **Accept** | `_read_file` uses `files.read_bytes`; `_set_line` uses `_comment_at` and keeps inline comments after values containing `#`. |
| **N2** (`phone-sync` `journal.py`) | **Accept** | `parse` and `line_of` both reject Windows reserved names (`con`, `lpt1`) via `valid_device`. |

---

## Rulings on "not a problem" and settled doubts

- **N3 ("not a problem" — `migrate/v1.py:183` using `.splitlines()`):** **Agree.** Both v1's `tasks.parse_inbox` and v2's `ideas.load_inbox` split with `.splitlines()`, and `state/inbox.json` is keyed by those lines; changing it would break links for lines containing Unicode line separators.
- **Shared start saved as Strict is pressed (`bases.step_base`, `privacy._make_strict`):** **Mostly right; one gap (`NF4`).** Verified on a built-here app (`e1_built`): `apps.settings_of` reads `projects\<app>\rules.json` when there is no `projects.toml` entry, so pressing Strict via `privacy.set_switch` drops the base and its transcript. However, `step_base` checks `apps.settings_of(ctx, work.app).get("privacy") != privacy` instead of `reads.strict_app(ctx, work.app)`, so work-level strict or `projects.toml` becoming unreadable during `step_base` still keeps the base (see **NF4**).
- **Second "off" of a Gemini switch (`privacy.set_switch`):** **Right.** Re-calls `runs.stop_live` with no new journal action. (Minor concurrency edge: if two presses race and the first's `stop_live` fails, the waiting press sees `differs=False` in `_press` and raises `_Nothing` without calling `stop_live`, though a subsequent press does.)
- **Links in a run naming no app or a normal app (Claude accepted via Claude Code 2.1.337 trial; Gemini fixed via `reads._leads_out`):** **Right for v2's flows, with minor caveats.** Claude's `Read`/`Grep` refuses symlinks resolving outside its folders (2.1.337 trial), Ubuntu `bwrap` mounts only the workspace, and Windows Claude runs with `Bash` are limited to `AUDIT_SHELL_ALLOW`. For Gemini, `_leads_out` was verified on Python 3.13 Windows to catch dangling junctions into `yours` (`Path.resolve()` resolves dangling junctions to their target path) as well as junctions into `state/`, `projects/`, `copies/`, and `yours`. Caveats: `_leads_out` skips `.git/` (via `_links`) and allows links pointing outside `yours`/`data`/`copies`/`projects_dir` (matching the conductor's stated scope); also see **NF7** (missing test for `ctx.data` in `kept`).
- **Run ended before switch pressed / shell run on strict app's whole records with link / missing timeline entry after Strict on / fixer's four kept choices:** **Agree** (noting **NF1**, **NF2**, and **NF6** on the implementation details).

---

## Callers and cross-part assumptions

- **Changed signatures:** `rules.takes_away(..., *, internet=None)`, `journal.action(..., tightens_back=True)` / `Action.tightens_back`, `approval._into_app(..., begun=None)`, and `reads.guard` returning `phases.EveryRun(str)` (a `str` subclass) are all backwards-compatible with every caller across Parts A, B, and C.
- **Part A (`a6c6522`) ↔ Part B (`896ba5a`):**
  - `approval._strict_named` (updated in Part A to call `learn.strict_named`) merges cleanly with Part B's `approval.py`.
  - `proposal.Proposals.upkeep` (`link_found`, `note_decisions`, `finish`) and `finish_approvals` (`note_decisions`, `finish`) interact cleanly with `approval._settle`: a power-cut approval from `PROPOSED` or `REJECTED` is finished by `_settle` without a `journal.action`, and the next `note_decisions` records the decision (`PROPOSED`/`REJECTED` are in `DECIDED_FROM`) without triggering `_ask_again` (which only fires from `REVISE`, and `_revise_settle` calls `see_waiting` before a user can approve).
- **Part B ↔ Part C (`9439d08`):** No `v2/thinkerer/web/` module calls `privacy`, `rule_card`, `reads`, or `approval` yet. Part B's tweak to `test_web_browser.py` (measuring the card's centre) passes cleanly.

---

## Tests: five rule-removal mutations (throwaway copy in `%TEMP%`)

Five privacy/data rules inside `896ba5a` not individually named in the answers' "taken out" notes were removed one at a time in a temp copy of `v2`:

| # | Rule removed | Result |
|---|---|---|
| 1 | `reads.py:850-856` — deriving `written` works from `spec.writable`/`spec.wrap_up_writable` in `_app_problem` (`written = set()`) | **Held** — killed by `test_reads.GroupCheck.test_a_folder_of_one_work_brings_its_rules`. |
| 2 | `reads.py:750-751` — checking `_is_link` on intermediate path segments of `folder` inside `records` in `_open_link` | **Held** — killed by `test_reads.GroupCheck.test_a_link_anywhere_in_a_strict_apps_records`. |
| 3 | `reads.py:759-760` — passing `closed` (denied code folders) to `_shut_links` in `_open_link` | **NOT HELD (survived)** — all tests in `test_reads.py`, `test_rules_layers.py`, `test_reply.py`, `test_trigger_run.py`, and `acceptance/test_step39.py` passed (`OK`). |
| 4 | `reads.py:870` — including `ctx.data` in `kept` in `_leads_out` (blocking Gemini links to `state/`, `ideas/`, `projects.toml`) | **NOT HELD (survived)** — all tests above passed (`OK`). `test_a_link_out_of_the_folders_of_another_family` tests `projects/`, `yours/`, and `copies/`, never `state/` or `ctx.data`. |
| 5 | `approval.py:528-530` — checking `_has_all` before removing original attachments in `_settle` after a post-`APPROVED` power cut | **Held** — killed by `test_approval.InAnApp.test_a_power_cut_loses_nothing_that_came_after`. |

---

## New findings (in commit `896ba5a`'s own code)

### Must

- **NF1 (`safety`) — `v2/thinkerer/flows/approval.py:534-535, 581-583` (`_settle`, `_into_app`): a transient error while `finish()` resumes a power-cut approval permanently deletes the user's approval and note.**
  - *Case:* User approves `feat.md` in `alpha` with note `"please use dark mode"`; a power cut hits before `rewrite(APPROVED)`, leaving `state\approval.json`. On the next pass, `finish()` -> `_settle()` calls `_into_app(ctx, p, half.key, half.note, None, half)`, and `rewrite` raises a transient `files.Locked` (or `OSError`).
  - *What goes wrong:* `_into_app`'s `except BaseException:` unconditionally calls `_undo(ctx, half)`, which unlinks `state\approval.json` and deletes `work\feat\` and the timeline entry. `finish()` catches and logs the error; on the following pass, `state\approval.json` is gone, `feat.md` stays `PROPOSED`, and the user's approval and note are permanently lost (unlike `_approve_new`'s `approving`, which stays and retries).
  - *Fix:* When `begun is not None`, do not call `_undo(ctx, half)` on exception (leave `state\approval.json` so the next pass retries).

- **NF2 (`safety`) — `v2/thinkerer/flows/approval.py:534` (`_settle`): case-different stem on Windows makes `reject()` / `ask_changes()` approve a power-cut proposal instead of undoing it.**
  - *Case:* Power cut during `approve(ctx, "Fix-Bug")` in `alpha` leaves `state\approval.json` with `stem = "Fix-Bug"`. Before the next pass, the caller calls `approval.reject(ctx, "fix-bug", note="no thanks")` (which Windows / `ideas.find_proposal` matches to `Fix-Bug.md`).
  - *What goes wrong:* `_settle` checks `half.stem != deciding` (`"Fix-Bug" != "fix-bug"` -> `True`), so it **finishes approving** `Fix-Bug.md` (`Status: APPROVED`), and `reject()` then fails with `IdeaError: That proposal isn't waiting for you any more.`
  - *Fix:* Compare `half.stem.casefold() != (deciding or "").casefold()`.

- **NF3 (`safety`) — `v2/thinkerer/migrate/v1.py:258-262` (`V1.projects`): a junction at `projects\<name>` (or `projects\`) holding strict `rules.json` comes out as `strict = False`.**
  - *Case:* v1 root has `[projects.alpha]` with `privacy = "normal"` in `projects.toml`, and `projects\alpha` (or `projects\` itself) is a junction to a folder containing `rules.json: {"rules": {"privacy": "strict"}}`.
  - *What goes wrong:* `self.names("projects", folders=True)` skips links and records `Problem("projects/alpha", LINK)` (or `Problem("projects", LINK)`). `V1.projects()` checks only `lab/*` problems (in `_strict_work`), never `projects/*` problems, so `alpha` comes out with `strict = False` — whereas `reads.strict_app(ctx, "alpha")` returns `True`.
  - *Fix:* Mark a project strict when `projects/<name>` has a `Problem` (and every project strict when `projects` itself has a `Problem`, matching `lab`).

### Should

- **NF4 (`safety`) — `v2/thinkerer/engine/bases.py:287, 302-304` (`step_base`):** Checks `apps.settings_of(ctx, work.app).get("privacy") != privacy` instead of `reads.strict_app(ctx, work.app)`. Reproduced: if `rules.change(ctx, app, "privacy", "strict", work="w2")` runs during `step_base` on `w1`, or `projects.toml` (with `privacy` omitted) becomes broken during `step_base`, `base_session` and its transcript remain saved while `reads.strict_app` is `True`. Also leaves `ok=True` in the returned `RunRecord` when `base` is dropped.
- **NF5 (`safety`) — `v2/thinkerer/migrate/v1.py:301` (`V1._strict_work`):** A strict `lab\<slug>\rules.json` whose `item.json` is `{"id": "req1", "kind": "repo"}` (non-empty, missing `project` and `home`) passes `if not item or not all(...)`, so it is silently treated as a new app and leaves every project `strict = False` with zero `Problem`s. Only `item.get("kind") == "app"` is known to be a new app.
- **NF6 (`safety`) — `v2/thinkerer/flows/privacy.py:102-107, 169, 249-269` (`_finished`, `_changes`, `_make_strict`):** If `rules.json` history already ends with `{"rule": "privacy", "to": "strict"}` while `projects.toml` says `"normal"` (e.g. after editing `projects.toml` back to `"normal"` by hand, or registering a strict built-here app without `privacy = "strict"`), a Strict-on press that fails after Write 1 (`_set`) leaves `st.finished == True`; a second press then returns `[]` and leaves `refresh_copy` unset, work `internet: "open"`, and `base_session` intact. Reproduced on a temp folder.
- **NF7 (`safety`) — `v2/tests/test_reads.py` (mutations #3 and #4 above):** Add tests holding (a) `closed` code folders passed to `_shut_links` in `_open_link` (`reads.py:759-760`), and (b) `ctx.data` in `kept` in `_leads_out` (`reads.py:870`, e.g. a link from `ideas\` to `state\` or `projects.toml`).
- **NF8 — `v2/thinkerer/flows/rule_card.py:343, 354-355` (`apply`):** When a card's only line is `privacy: strict` finishing a half-done Strict on, `line.same` is `True` so `s.ready()` is `[]`, `said` is `""`, and the timeline and journal record `"Made a rule: "` with nothing after the colon. Reproduced on a temp folder.
- **NF9 (`safety`) — `v2/thinkerer/flows/reads.py:763` (`_open_link`):** Checks only `f"Read({name[:end]}/**)"` and never `f"Read({name})"`. Reproduced with a junction: a spec containing only `Read(link/**)` without `Read(link)` passes `_open_link`, whereas a file symlink at `link` is not covered by `Read(link/**)`.

### Nit

- **NF10 — `v2/thinkerer/flows/rule_card.py:331` (`_tightens_back`):** Calls `rules.takes_away(kind, value, was)` without `internet=...`, so taking back an added site while `internet == "open"` still stops live runs (conservative / fail-safe).

---

## Not verified

- **Real Claude Code 2.1.337, real `agy`, Ubuntu/WSL sandbox, and Android/Kotlin:** no live model runs, no WSL calls, and no re-running of the conductor's Claude Code 2.1.337 symlink trial.
- **Real file symlinks on Windows:** creating file symlinks requires elevated privileges on this PC; all link repros used Windows directory junctions (`mklink /J`).
- **Part A and Part C fixes (`a6c6522`, `9439d08`) and docs (`b4d8c32`, `a92dcf7`):** checked in the parallel Part 2 chat (only Part A's direct overlap with `approval.py`/`proposal.py`/`reply.py` was inspected here).
- **Code outside `896ba5a`** except directly surrounding callers/helpers listed under "What was read".

## Questions for the user

none
