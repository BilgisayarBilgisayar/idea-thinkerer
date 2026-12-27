# Group check G6 — Part A (what a run may touch, and what judges it)

Checked by Gemini Neon on 2026-12-27 (RECIPE 4.2, 6, 7, 13.2, 19 and 20.4–21.5; commit `a03b7b0`).

## Scope and summary

- **Steps checked:** 113 (The gates of an app: its tests and checks), 123 (It starts, and what it reaches), 117 (Acceptance tests), 118 (The group check and its fix), and the trimming of the safety guards (`460d4a6`) plus RECIPE 21.5 (`a03b7b0`). Step 114 (`flows\stash.py`) is history and was verified absent from code.
- **Files read:** `v2\RECIPE.md` (sections 1–21.5), `v2\SPEC.md` (sections 5.11–13), `v2\FEATURES.md` (E01–E89), `v2\steps\G6-brief.md`, `v2\steps\G6-check-prompts.md`, `v2\steps\CATCHES.md`, step reports `113`, `123`, `114`, `117`, `118`; full source of `flows\reads.py`, `flows\gates.py`, `flows\starts.py`, `flows\acceptance.py`, `flows\group_checks.py`, `flows\form.py`, `flows\build.py`, `flows\checks.py`, `flows\needs.py`; relevant sections and `f810dad..HEAD` diffs of `flows\approval.py`, `flows\briefs.py`, `flows\privacy.py`, `flows\registry.py`, `flows\rules.py`, `flows\work_runs.py`, `store\plans.py` (L1–160), `store\files.py`, `store\journal.py`, `engine\agy.py`, `engine\patterns.py`, `engine\phases.py`, `engine\queue.py`, `engine\quota.py`, `engine\trigger.py`, `engine\wsl.py`, `engine\emulator.py`; prompts `execute_trial.md`, `group_check.md`, `group_fix.md`, `fix_check.md`, `settle_calls.md`, and diffs of `commands.md` and `plan_format.md`; acceptance tests `test_step113.py`, `test_step123.py`, `test_step117.py`, `test_step118.py`, `MANIFEST.json`; unit tests `test_gates.py`, `test_starts.py`, `test_acceptance_of_apps.py`, `test_group_checks.py`, `test_reads.py`, `support.py`, `journal_gate.py`, and trimming diffs in `test_approval.py`.
- **What I didn't read:** Part B-only modules (`flows\plan.py`, `flows\guide.py`, `flows\guide_asks.py`, `store\plans.py:161-309`, `flows\briefs.py:1-249`), `v2\steps\PROCESS.md` (skipped to avoid looking up X3 halves), `v2\web\*` map changes in `a03b7b0`/`d48267d`, and full bodies of older tests outside the Part A list (`test_reply.py`, `test_copy_data.py`, `test_form.py`, `test_needs.py`, `test_build.py`).
- **Tests run:** full suite (`python v2/tests/run_all.py 12`: `OK: 3224 of 3224 tests ran, 3 skipped, 0 of 193 parts failed, 149 s`), live ordinary-app runs in real Ubuntu (`bwrap`, `venv`, `node --test`, `tar`) for both Python and Web apps (normal and strict), targeted reproductions in temp folders for every `must` and key `should`, and 15 single-rule mutations in throwaway copies (6 killed, 9 survived).
- **Summary:** **8 must** (3 `safety`), **11 should**, **5 nit**.

| Step | What | Must | Should | Nit |
|---|---|---:|---:|---:|
| 113 | The gates of an app: its tests and checks | 0 | 2 | 1 |
| 123 | It starts, and what it reaches | 0 | 1 | 1 |
| 117 | Acceptance tests | 0 | 3 | 0 |
| 118 | The group check and its fix | 5 (2 safety) | 3 | 2 |
| Trimming & 21.5 | Fewer safety guards (`460d4a6`) & RECIPE 21.5 (`a03b7b0`) | 3 (1 safety) | 2 | 1 |
| **Total** | | **8 (3 safety)** | **11** | **5** |

---

## Playing ordinary apps through Part A

Two made-up apps were run end-to-end in temp folders using real Ubuntu (`WSL2 Ubuntu-24.04`, real `bwrap`, real `tar`, real `git`), each tested as both **normal** and **strict** (`never_read = ["*.mat", "*.csv"]`, `allow_gemini = true`, `gemini_checks = true`):

1. **Python app with a real `.venv` made in Ubuntu (`python3 -m venv --without-pip .venv`),** an HTML email form (`placeholder="you@example.com"`), browser storage key (`STORAGE_KEY = "my-app-settings-v1"`), and a `unittest` test that writes `out_test.csv` into the code folder:
   - **Normal:** Passed `reads.guard` (Claude & Gemini), `agy.run_settings` (Gemini), `acceptance` trial (`_copy` with real `tar`, `_outcomes` with real `bwrap` + `at=_code(work)`), `acceptance.seal` (deleting real Ubuntu `.venv/lib64` via `files.unstick`), `gates.run_all` (real `bwrap` running `.venv/bin/python -m unittest`), and a failing `group_fix` (restored `app.py` and `check.md` cleanly).
   - **Strict:** Passed `trial`, `seal`, `gates.run_all`, and failing `group_fix`. **What stopped it:** because the passing test wrote `out_test.csv` into the code folder during `gates.run_all` and left it untracked, `reads._made` did not exclude it, so `reads.guard` refused the very next run (`group_check` / next step) with `"pyapp is strict, and a folder of this run holds files that its rules mark as data."` `Needs you` (`needs._copy_data`) names `app/out_test.csv`, which the user can delete, **but** every subsequent gate run recreates `out_test.csv` and freezes the build again (filed as **M8**).
   - **Strict with `x.mat` in the code folder:** Refused by `reads.guard` for both Claude (`group_fix`) and Gemini (`group_fix` and `group_check`) with the actionable message above (and no filename leaked in `reads.guard`'s own sentence). **However**, if `trial._setup` ran before `reads.guard` refused it, `trial._setup` already copied `x.mat` into `.trial\code\x.mat`; after the user deletes `app\x.mat` as told, `.trial\code\x.mat` is missed by `reads._work_data`, `needs._copy_data` clears, and `reads.guard` lets both Gemini `brief_check` and Claude `step` (`Bash`) start (filed as **M1**).
2. **Web app with real `node_modules` and Ubuntu symlinks (`node_modules/.bin/demo-cli`, plus `node_modules/demo-pkg/fixture.mat`),** email form (`you@example.com`), `STORAGE_KEY = "web-app-settings-v1"`, `node server.mjs`, and `node --test` writing a small CSV to `os.tmpdir()`:
   - **Normal and strict:** Passed every stage cleanly — `reads.guard`, `acceptance` trial (real `tar` + `bwrap`), `acceptance.seal`, and `gates.run_all` including real `starts.page` against `node server.mjs` inside `bwrap`.

---

## Check of RECIPE 21.5 (under RECIPE 13.2)

- **Can it be followed?** Yes. Weighing an overly strict guard like any other bug and playing an ordinary Python/Web app (normal + strict) through the group check is concrete, repeatable, and directly surfaced **M8** here.
- **Does it contradict another rule?** Two stale sections remain in `RECIPE.md`, and two companion docs lag under 13.3 (filed as **S1**):
  1. `RECIPE.md` 18.4f (L1066) still states that the conductor's privacy gate fails when its deny list is empty *"in the app runner ... or at least the PC's user name in the app"*, contradicting 21.5 and `gates.privacy` (`460d4a6`).
  2. `RECIPE.md` 5.3 (L496) still says gate files are out of reach / unchanged, lagging `SPEC.md` 5.11 and `gates.py` (*"or a comment beside the change says why"*).
  3. Under RECIPE 13.3, commit `a03b7b0` added 21.5 to `RECIPE.md` and `flows\checks.py` (`WEIGHT`), but did not carry *"a guard that stops ordinary use is a mistake like any other"* into `FEATURES.md` (E89) or `SPEC.md` 5.11.
- **Could it be taken too far?** Two minor risks to clarify in a sentence:
  1. *"A new guard names its case ... Without one it isn't built"* should not be misread by a builder or fixer as permission to skip ordinary error handling / input validation (`files.safe`, bounds checks, unreadable-file handling).
  2. Making an app's privacy scan *"only notes"* is safe because v2 never pushes built apps (`SPEC 13`), but if an app's proposal explicitly says it is public / for other people (21.4), hardcoded secrets or user paths in git history are painful to scrub before publishing — noting that distinction (or flagging keys prominently at the top of the report in step 47) keeps the intent clear.

---

## Rulings on doubts (prompts and step reports)

### Conductor's 12 doubts (`G6-check-prompts.md`)

1. **`reads._made` — can a user's file get into a build commit in ordinary use?** — **nit / should (M8 for the converse, N5 for the mid-run drop).** In ordinary use the user does not drop real `.mat` files into v2's internal `work\<id>\repo\` while a run is executing; however, if they do during `group_fix`, `_commit` commits it and `reads._made` then lets Gemini `fix_check` read it in `.check\fix.patch` (reproduced, **N5**). The real everyday problem is the **converse** (**M8**): a test in a strict app writing a small data file during `gates.run_all` leaves it untracked (not in `_made`), freezing every subsequent run, and migrated v1 strict works without `baseline` get `_made == set()`.
2. **`reads.data_files` skips `.venv`, `node_modules` and caches, and follows no link.** — **accepted.** Ordinary use never stores the user's real sensor data inside package/cache folders (`.venv`, `node_modules`, `__pycache__`, etc.), and skipping them is required so `scipy`'s `.mat` files and Ubuntu venv links don't stop builds. (Note: `data_files`'s `not files.is_link(entry)` guard has no test and survived mutation; see **S2**.)
3. **`acceptance._copy` with Ubuntu `tar` (spaces, `ü`, Ubuntu not running).** — **must (M7).** Spaces and `ü` in both folder and symlink names work in real Ubuntu (`my app ü/code` + `sub ü/link ü.txt` + `dir link ü`, tried). When Ubuntu isn't running, `wsl.exe` starts it on demand, or an unreachable Ubuntu returns `code=None` -> `NotNow` in `_setup` (`CantStart`, no try). **However**, `acceptance.py:358-360` omits grouping parentheses around `cd ... && set -o pipefail && tar -cf ... | tar -xf ...`, so `gates.marked`'s `${PIPESTATUS[0]}` reads only `tar -cf` and returns `0` even when `tar -xf` fails (reproduced in real Ubuntu, **M7**).
4. **123 & 125: `form.of` gives an existing Android/Windows project the build sites of its plan's `Start` lines.** — **accepted.** The extra hosts come strictly from `rules.BUILD_HOSTS` under `"packages"` only (never arbitrary domains from `PLAN.md`), `localhost` is only for Android's emulator (accepted in SPEC 13), and the user approves `GUIDE.md` before any build step runs.
5. **117: `files.unstick` deletes a directory link alone, never its target — right everywhere?** — **accepted (with nit N1).** Every caller (`store\journal.py:136`, `flows\approval.py:773`, `tests\support.py:71`, `test_group_checks.py:619`) is safe: `os.rmdir` removes only the reparse-point link without descending into the target. Narrowing the check from `FILE_ATTRIBUTE_REPARSE_POINT & FILE_ATTRIBUTE_DIRECTORY` to `st_reparse_tag in files.LINKS` avoids touching non-link directory reparse points (such as OneDrive placeholders) (**N1**).
6. **118: a fix lost to a power cut leaves partial changes that the next fix treats as the user's and omits from the commit.** — **must, safety (M3).** Reproduced: after a power cut between `group_fix` editing `a.py` and settle, the next fix commits only `b.py`, leaving `M a.py` uncommitted so `HEAD` doesn't match what `gates.run_all` tested and hand-over loses `a.py`. Persist the snapshot on disk under `.check\` (or `.tries\`) so the next pass cleans up or includes the lost run cleanly.
7. **118: user file added during `group_fix` deleted on failure (copy in `.tries\`); untracked file > 20 MB not restored.** — **accepted.** The work's code folder is v2's own copy, not a folder of the user's; `.tries\` keeps a copy of deleted files, and skipping >20 MB untracked files avoids blowing up RAM in `_snapshot`.
8. **113, 123: missing tools read as app failure (`python3 -m mypy` -> 1; missing `gradle`/`dotnet` -> 127 in starts); 64 KB output cap; `dotnet test` newer platform.** — **should (S4, S5).** Missing environment tools should be `"broken"`, not `"failed"`, so they don't burn tries or blame the app. For `tail -c 65536`, single-summary runners (`pytest`, `unittest`, `node --test`, `jest`, `vitest`) are unaffected, while line-summing runners (`go test -v`, multi-crate `cargo`, multi-project `dotnet`) can lose earlier lines on large suites.
9. **123: an Android app that crashes and restarts within 3 s can pass `pidof`.** — **nit (N3).** Real edge case, cheap to tighten later by comparing `pidof` before and after `sleep 3` or checking `logcat -d -b crash`.
10. **117: `acceptance.gate` runs all targets at once, so a 2-test file hides a 0-test file.** — **should (S6).** Reproduced: running 2 targets with `"2 passed in 0.1s"` passes even if the second file has 0 tests. Running one target at a time (as `_outcomes` already does) closes it cleanly.
11. **117: throwaway copy has no `.build-cache` and no internet, so Android/Windows apps can't build in a trial.** — **should (S7).** Confirmed: `SKIPPED` omits `.build-cache` and `trial` has no internet, so offline `gradle`/`dotnet`/`go` builds fail in `trial` and `_outcomes`.
12. **Size (113: 604 vs 300; 117: 764 vs 330; 118: 1,046 vs 340).** — **should (S11).** Yes: split `group_checks.py` into check parsing (`~244` lines) and shared work-repo put-back/commit (`~105` lines, which step 45 needs too), bringing `group_checks.py` to `~700` lines; deduplicate shared helpers (`_bytes`, `_text`, `_code`, `_tries_key`, `~40` lines across G6). `gates.py` (604) and `acceptance.py` (764) are readable as-is (optional `trial.py` split of `~203` lines if `acceptance.py` grows).

### Additional doubts in the step reports

- **`113-report.md` (Windows git can't add an Ubuntu symlink; scans run before tests):** **for a later step (step 45)** for Windows git + Ubuntu links; the test-created file issue on strict apps is **M8** here.
- **`117-report.md` (Ubuntu `.venv` links lost / `.trial` deletion / `reads.guard`):** **accepted** — closed by the 2026-12-27 trim except **M1** (`.trial\code` missed in `_work_data`) and **M7** (`tar -xf` exit code).
- **`118-report.md` (v1 plan without test command fails `group_fix`):** **accepted** — closed by `460d4a6` (`gates.run_all` now notes a missing test command instead of failing).

---

## Findings

### Must

### M1 (must, safety): `v2\thinkerer\flows\reads.py:368-378`, `v2\thinkerer\flows\acceptance.py:365-378` — Strict app's `.trial\code\` is not scanned by `reads._work_data`
- **Step:** Trimming (`460d4a6`, touching step 117).
- **Ordinary-use case (reproduced):** A strict app (`never_read = ["*.mat"]`, `gemini_checks = true`) has a real data file `x.mat` in `work\<id>\app\`. When `trial` is prepared, `acceptance._setup` (`acceptance.py:375`) runs `_copy(ctx, _code(work), copy)` *before* `reads.guard` runs, copying `x.mat` into `work\<id>\.trial\code\x.mat`. `reads.guard` then refuses `trial` (seeing `app\x.mat`), and `Needs you` (`needs._copy_data` -> `reads.data_in`) tells the user to remove `app/x.mat`. Once the user removes `app\x.mat`, `.trial\code\x.mat` remains on disk. Because `reads._work_data` (L374) loops over `(work / "app", work / "repo")` instead of `CODE = ("repo", "app", ".trial/code")`, `reads.data_in(work)` and `needs._copy_data` both return `[]`, and `reads.guard` returns `None` for both Gemini `brief_check` (`cwd=work`) and Claude `step` (`Bash`, `cwd=work`).
- **Fix:** Scan all folders in `CODE` (including `.trial/code`) in `reads._work_data`, and add a test with a covered file present only in `.trial\code\`.

### M2 (must, safety): `v2\thinkerer\flows\group_checks.py:369-384, 940-948` — Untested `safety_fix` or post-`settle_calls` fix marks the group check `done=True`
- **Step:** 118.
- **Ordinary-use case (reproduced):** After `fix_check` insists on a `safety` must `M1`, `safety_fix` commits a code change and writes `## Answers` with `- M1: fixed: patched it` (forgetting the test name — a routine model mistake). In `_fix_settle` (L941-944), `good = _good_ids(...)` rejects `M1` and prepares `Settled(False, "1 finding has no good answer yet: M1")`, keeping `check.md` on disk. Line 947 then calls `_mark(work, group)` -> `state(now, group)` -> `_unsafe(text)` (L382), which calls raw `_answers(...)` instead of `_good_ids(...)`, sees `- M1: fixed: patched it`, returns `[]`, so `state` returns `"done"` and `_mark` writes `checks["group-01"]["done"] = True`. The same applies to `_todo` (L372) after `settle_calls`. On the next pass `group_part` returns `None` and the untested safety fix goes through permanently.
- **Fix:** Use `_good_ids(..., _Code(_code(work)))` in `_unsafe` and `_todo`, and avoid marking `done` when `_fix_settle` failed (`said`).

### M3 (must, safety): `v2\thinkerer\flows\group_checks.py:645-666, 716-726, 749` — Power cut during `group_fix` leaves interrupted edits out of the commit (Doubt 6)
- **Step:** 118.
- **Ordinary-use case (reproduced):** `group_fix` edits `a.py`, then a power cut kills the PC before `_fix_settle` runs (`_Before` lived only in `task.data["was"]`). On the next pass, `group_fix` runs again; `_snapshot` records the interrupted edits to `a.py` as pre-existing (`before.saved`), the run edits `b.py` and writes answers, `gates.run_all` passes on `a.py + b.py`, and `_commit` commits only `['b.py']`, leaving `'M a.py'` uncommitted. `fix_check` (`fix.patch`) never sees `a.py`, and hand-over to `copies\<name>` loses the fix.
- **Fix:** Persist the pre-fix snapshot on disk (e.g. under `.check\` or `.tries\`) in `_fix_setup` and remove it only on settle, so a rebooted pass restores or commits the interrupted run's changes cleanly (and reuse it in step 45).

### M4 (must): `v2\thinkerer\flows\group_checks.py:653, 673-676, 684, 699` — Ubuntu symlinks outside `PACKAGE_EXCLUDES` block every `group_fix` or crash `_put_back`
- **Step:** 118.
- **Ordinary-use case (reproduced):** An app or run creates an Ubuntu symlink outside `.venv`/`node_modules` (e.g. a symlinked fixture, `docs/latest`, or a non-standard venv name). On Windows, `Path.is_symlink()` is `False` for WSL symlinks (`0xA000001D`) and `path.is_file()` / `path.stat()` raises `OSError(22, 'The file cannot be accessed by the system')`. In `_snapshot` (L653) this becomes `NotNow("The code folder can't be read (OSError).")`, stalling `group_fix` indefinitely; in `_put_back` (L699, unprotected by `try/except`) it crashes before restoring any tracked files, leaving a failed fix applied. `_delete` (L673-676) and `_restore` (L684) have the same gap.
- **Fix:** Use `files.is_link(path)` in `_snapshot`, `_put_back`, `_delete`, `_restore`, and `_Code.texts`, and test with `support.ubuntu_link`.

### M5 (must): `v2\thinkerer\flows\group_checks.py:848-850, 476-488` — Covering an owed earlier `group-XX` check leaves `done` unset and immediately re-triggers it
- **Step:** 118.
- **Ordinary-use case (reproduced):** Group 1's check (`group-01`) was owed when Gemini's week ran out (`01-02-check.md` was never created). Group 2 finishes, Gemini's week resets, and `group_part` runs `group-03`'s check (which covers everything since baseline). `_check_settle` clears `"group-01"` via `checks.checked(ctx, work, "group-01", "gemini", run_id)` (L849) without setting `done=True`. On the next pass, `group_part` sees `_made(work, "group-01")` is `True` and `not done`, calls `state(work, group1)` -> `01-02-check.md` is missing -> returns `"check"`, and launches a redundant `group_check` for `group-01`.
- **Fix:** When `_check_settle` clears an owed `group-XX` key, set `done=True` (and `commit=task.data["head"]`) on its `checks` row.

### M6 (must): `v2\thinkerer\flows\group_checks.py:756-763, 919-948` — A `"broken"` gate in `group_fix` reverts valid work, counts a failed try, and waives `should`s
- **Step:** 118.
- **Ordinary-use case (reproduced):** `group_fix` finishes normally, then `gates.run_all` returns `Gate("its tests", "broken", "Ubuntu didn't answer")` (environment failure, not the app's fault). `_gate` (L761) collapses `"broken"` and `"failed"`, `_fix_settle` puts back the valid fix and returns `Settled(False, ...)`, `trigger` calls `runs.try_verdict(False, "finished")` -> `"count"` (violating RECIPE 4.4 and `gates.py`'s contract), and on try 2 line 945 waives remaining `should` findings into `unchecked` (`should-01`) and leaves `must` findings in `failed_twice`.
- **Fix:** Separate `verdict.broken` from failed gates so an environment failure does not count a try or waive `should` findings.

### M7 (must): `v2\thinkerer\flows\acceptance.py:358-362` — `acceptance._copy` misses `tar -xf` failures because `gates.marked` checks `PIPESTATUS[0]` (Doubt 3)
- **Step:** Trimming (`460d4a6`, in `acceptance.py`).
- **Ordinary-use case (reproduced in real Ubuntu):** `acceptance._copy` passes `cd ... && set -o pipefail && tar -cf - ... | tar -xf - -C <target>` to `gates.marked` without grouping parentheses. `gates.marked` appends `2>&1 | tail -c 65536` and emits `${PIPESTATUS[0]}`, which is `tar -cf -`'s exit code (`0`), ignoring `tar -xf -`'s exit code (`PIPESTATUS[1]`). When `tar -xf` fails (tested with an unwritable/missing target), `marked` returns `code=0`, `_copy` silently succeeds with zero symlinks copied, and the trial's tests fail with exit 127.
- **Fix:** Wrap the command in `(cd ... && set -o pipefail && tar -cf - ... | tar -xf - -C ...) </dev/null` so `PIPESTATUS[0]` captures the `pipefail` subshell exit code.

### M8 (must): `v2\thinkerer\flows\reads.py:354-378`, `v2\thinkerer\flows\group_checks.py:919-922` — A test writing a small data file into a strict app's code folder freezes all later runs
- **Step:** Trimming (`460d4a6`, interacting with step 118).
- **Ordinary-use case (reproduced in the ordinary-app run):** On a strict app whose rules cover `*.csv` or `*.mat`, an ordinary test writes a small output file (`out_test.csv`) into the working directory (`code/`) during `gates.run_all`. Even when the gates pass: (a) in `group_checks._fix_settle` (L919-922), `_changed` is computed *before* `_gate`, so `_commit` does not commit `out_test.csv`; (b) `reads._made` only excludes files added in commits since `baseline`, so untracked `out_test.csv` triggers `reads.guard` and stops every subsequent run (`fix_check`, next step), repeating after every test run. In addition, on a migrated v1 strict work with no `"baseline"` in `item.json`, `reads._made` returns `set()`, so even committed test fixtures stop every run.
- **Fix:** Document in `commands.md` / step prompts that tests write temporary data files to `/tmp` (or clean up), make `_fix_settle` handle files created during `_gate` (or clean untracked test outputs), and give `reads._made` the same `base_commit` / `EMPTY_TREE` fallback as `gates.since_of` (only when `item` has a git repo) or document the v1 strict migration rule.

---

### Should

### S1 (should): `v2\RECIPE.md:496, 1066, 1366`, `v2\FEATURES.md` (E89), `v2\SPEC.md` (5.11) — RECIPE 21.5 contradictions and missing companion updates
- **Step:** Trimming & 21.5 (`a03b7b0`).
- **Issue:** `RECIPE.md` 18.4f (L1066) still requires the app runner's privacy gate to fail on an empty deny list, and 5.3 (L496) still forbids changing gate files without mentioning the new comment rule. Under 13.3, `a03b7b0` did not carry 21.5's *"a guard that stops ordinary use is a mistake like any other"* into `FEATURES.md` (E89) or `SPEC.md` 5.11. Also clarify in 21.5 that "guard" does not mean ordinary input validation/error handling.

### S2 (should): `v2\thinkerer\flows\reads.py:338`, `v2\thinkerer\flows\acceptance.py:417`, `v2\tests\test_reads.py:213, 349, 366` — Missing tests for trimmed guards and ~35 lines of non-ordinary tests
- **Step:** Trimming (`460d4a6`).
- **Issue:** Two core protections added/kept in `460d4a6` survived mutation testing: removing `not files.is_link(entry)` in `reads.data_files` (`reads.py:338`, where Python 3.13 Windows `DirEntry.is_dir(follow_symlinks=False)` returns `True` on NTFS junctions) and removing `at=_code(work)` in `acceptance._outcomes` (`acceptance.py:417`, the bind-at-original-path fix for venv shebangs). Conversely, `test_reads.py` still keeps ~35 lines for non-ordinary cases under 21.4: hand-created junctions inside `data\projects\` (`L213, L366`, ~20 lines) and non-string internal `meta`/`network` types already enforced by `mypy --strict` (`reads.py:664-667`, `test_reads.py:349`, ~15 lines).

### S3 (should): `v2\thinkerer\flows\gates.py:422-451` — `_changed_gates` lets later steps loosen gate files by reusing an earlier comment, and treats URLs as comments
- **Step:** 113.
- **Issue (reproduced):** Because `_changed_gates` compares `_reasons(now) - _reasons(was)` against the *first* commit (`first`) instead of `HEAD`, adding one legitimate comment to `mypy.ini` in step 2 lets step 3 (and every later step) set `strict = False` with no new comment and pass `silenced(..., lock_gates=True)`. In `_reasons` (L425), `re.search(r"(?:#|;|//).*", line)` matches `//` inside URLs (`"$schema": "https://json.schemastore.org/tsconfig"`), so adding a schema URL lets a step loosen `tsconfig.json` without a comment.

### S4 (should): `v2\thinkerer\flows\gates.py:101-106, 162, 182` — Missing Python checker misclassified as app failure, 64 KB cap for line-summing runners, and untested `cancelled` count (Doubt 8)
- **Step:** 113.
- **Issue:** Running `python3 -m mypy` when `mypy` is not installed exits `1`, which `gates.checker` (L182) classifies as `"failed"` (app fault) instead of `"broken"` (environment). `gates.marked`'s `tail -c 65536` can truncate early `--- PASS` / `test result:` lines for verbose `go test -v`, multi-crate `cargo`, or multi-project `dotnet test` output (causing false "fewer passed" failures). Also, dropping `+ last.get("cancelled", 0)` in `gates.py:162` (`node --test`) survived mutation testing because `NODE_SPEC` and `NODE_TAP` in `test_gates.py` both have `cancelled 0`.

### S5 (should): `v2\thinkerer\flows\starts.py:113` — Missing `gradle`/`dotnet` (exit 126/127) in start builds reads as app failure (Doubt 8)
- **Step:** 123.
- **Issue:** `starts._built` treats exit codes `126` and `127` as `"failed"` rather than `"broken"`, so a missing `gradle` or `dotnet` tool in Ubuntu blames the app and burns tries instead of waiting on the environment.

### S6 (should): `v2\thinkerer\flows\acceptance.py:701-715` — `acceptance.gate` hides a 0-test file behind a multi-test file (Doubt 10)
- **Step:** 117.
- **Issue (reproduced):** `acceptance.gate` runs all activated targets in one command and checks only `got.passed >= len(targets)`. When target 1 has 2 passing tests and target 2 has 0 tests, `got.passed == 2 >= 2` passes. Running one target per command (matching `_outcomes` at `acceptance.py:415-421`) enforces "at least one passed per file".

### S7 (should): `v2\thinkerer\flows\acceptance.py:345-363, 379, 414` — Throwaway trial cannot build Android or Windows apps offline (Doubt 11)
- **Step:** 117.
- **Issue:** `SKIPPED` excludes `.build-cache` from `_copy` while `trial` and `_outcomes` run with internet off, so Android (`gradle --offline`) and Windows (`dotnet`/`go`) apps have no cached dependencies in `.trial\code\` and cannot compile or run tests. Either bind `.build-cache` read-only / copy it within the 2 GB limit, or skip trials for offline compiled forms with a clear note for the brief check.

### S8 (should): `v2\thinkerer\flows\acceptance.py:585-595, 652`, `v2\thinkerer\flows\checks.py:362` — Uncommitted manifest when `_drop` fails, wrong writer in reopened-check prompt, and untested unsealed guard
- **Step:** 117.
- **Issue (reproduced):** (1) In `acceptance.seal` (L585-595), if `_drop(work.dir, TRIAL)` raises `OSError` (compounded by `approval._rmtree` having no Windows retry loop, unlike `journal._rmtree`), `seal` returns early after writing `sha256` into `MANIFEST.json` without calling `history.commit`; on the next pass `pending` is empty so the sealed manifest is never committed to `projects`. (2) In `checks._prompt` (L362), `queue.check_key(task.phase or "", task.step)` omits `bool(task.data.get("reopened"))`, so a reopened `acceptance-02` fix written by Gemini is introduced to Claude as `"another Claude run"`. (3) Removing `if not _sealed(test):` in `acceptance.activate` (`acceptance.py:652`) survived mutation testing.

### S9 (should): `v2\thinkerer\flows\group_checks.py:689-714` — `_put_back` leaves the git index dirty when a failed fix ran `git add`
- **Step:** 118.
- **Issue (reproduced):** If a failing `group_fix` staged a new file (`git add new.py`) before failing gates, `_put_back` deletes `new.py` from disk without unstaging it, leaving `AD new.py` in `git status --porcelain` (and leaves staged modifications in the index for files restored via `_restore`). Running `git reset -q` for the restored/deleted paths keeps the index clean.

### S10 (should): `v2\thinkerer\flows\group_checks.py:759, 798, 863, 884, 942` — Five rules in `group_checks.py` have no test that fails without them
- **Step:** 118.
- **Issue (verified by mutation):** Removing each of these five rules left `test_group_checks.py` and `test_step118.py` green:
  1. `L942` (`_fix_settle`): `safety_fix` requiring `how == "fixed"` (not `"not_a_problem"`).
  2. `L798` (`_covered_owed`): requiring `(writer == "gemini") != (checker == "gemini")` before clearing an owed check.
  3. `L759` (`_gate`): passing `before=item["passed"]` instead of `before=None` to `gates.run_all` (the mock in `FixRuns.setUp` never inspects `before`).
  4. `L863` (`_fix_check_settle`): rejecting a cut-short `fix_check`.
  5. `L884` (`_settle_settle`): rejecting a cut-short `settle_calls`.

### S11 (should): `v2\thinkerer\flows\group_checks.py` (1,046 lines) & duplicate helpers across G6 flows — Extract check parsing, work-repo put-back, and shared helpers (Doubt 12)
- **Step:** 118 (and G6 flows).
- **Issue & concrete savings:** `group_checks.py` is 1,046 lines (857 non-blank/comment, 3× the 340 planned):
  - Extract check-file parsing + `_Code` (`L72-315`, **~244 lines**) into a pure module (e.g. `store\check_text.py`), cutting `group_checks.py` to ~800 lines.
  - Extract `_Before`/`_Changed`/`_snapshot`/`_changed`/`_put_back`/`_commit` (`L622-727`, **~105 lines**) into a shared module (e.g. `flows\work_git.py`) now, which step 45 needs verbatim — brings `group_checks.py` to **~700 lines** and prevents ~100 lines of duplication in G6b.
  - Deduplicate `_bytes`, `_text`, `_code`, and `_tries_key` repeated across `briefs.py`, `checks.py`, `group_checks.py`, `guide.py`, `acceptance.py`, `plan.py`, and `wishes.py` into `work_runs.py` (**~40 lines saved**).
  - `gates.py` (604 lines) and `acceptance.py` (764 lines) are cohesive and well under 1,500 lines (`acceptance.py`'s `trial` block, `L275-477`, ~203 lines, is an optional split if it grows).

---

### Nit

### N1 (nit): `v2\thinkerer\store\files.py:144-152` — Narrow `files.unstick` from all directory reparse points to `LINKS`
- Checking `getattr(st, "st_reparse_tag", 0) in LINKS` matches `files.is_link` and avoids treating non-link directory reparse points (e.g. OneDrive placeholders) as links (Doubt 5).

### N2 (nit): `v2\thinkerer\flows\gates.py:293, 437` — Missing `:(literal)` on `git ls-tree`, and optional UTF-16 source decoding
- Line 437 (`git ls-tree --name-only since -- name`) omits the `:(literal)` prefix used on line 440; UTF-16 source-file decoding (`L293` + `test_utf16`, ~10 lines) is rarely needed in ordinary apps.

### N3 (nit): `v2\thinkerer\flows\starts.py:173-184` — Android crash-and-restart within 3 s can pass `pidof` (Doubt 9)
- Comparing `pidof` right after `am start` with `pidof` after `sleep 3` (or checking `logcat -d -b crash`) catches an immediate crash-restart.

### N4 (nit): `v2\thinkerer\flows\group_checks.py:505, 513-534` — Stale `unread-NN` row in `owed` and imprecise `_week_left` comment
- When `owed_part` skips an owed `unread-NN` because `## Fix check` already exists, the row remains in `item.json["owed"]` until final check. Line 505's comment (`"over a week old"`) also fires when `gemini_usage.json` is unreadable or corrupt.

### N5 (nit): `v2\thinkerer\flows\group_checks.py:716-726` — A user manually dropping a real `.mat` file into `work\<id>\repo\` while `group_fix` runs would be committed and shown in `.check\fix.patch` (Doubt 1)
- Reproduced in Probe 6; one-line nit under RECIPE 21.4 because `work\<id>\repo\` is v2's internal copy and users rarely drop sensor files there mid-run.

---

## Checked and found right

- **Trimming (`460d4a6`):** `flows\stash.py` and `rules.beyond` are cleanly removed with zero stale code references; `reads.guard` refuses `x.mat` in a strict app's `app\`/`repo\`/`copy` for both Claude and Gemini without leaking filenames; `agy.run_settings` walks real Ubuntu `.venv` and `node_modules` without crashing; `approval._leave_out` strips covered files before the baseline commit (mutation killed) and `approval._unpack` turns git symlinks into plain link-text files (mutation killed); `gates.privacy` notes secrets/names/emails without blocking builds, skips `example.com`/`.test` and non-random storage keys (`STORAGE_KEY = "my-app-settings-v1"`).
- **Step 113 (`gates.py`, `plans.py`):** Real `bwrap` sandbox runs `.venv/bin/python -m unittest` and `node --test` cleanly with no internet, read-only `.git` (mutation killed), per-run cryptographic exit-code marker, and `timeout=seconds + 30` passed to `wsl.bash`; `counts` parses `pytest`, `unittest`, `node --test`, `jest`, `vitest`, `cargo`, `dotnet`, `go test -v`, and `tests:`; `md_sections` ignores headings inside closed code fences.
- **Step 123 (`starts.py`):** Real `starts.page` passes against `node server.mjs` inside real Ubuntu `bwrap`; `ASK` passes live Windows socket tests; `starts.windows` rejects non-`.exe`, missing `MZ`, stale pre-existing `.exe`, and path escapes; `starts.android` validates package/activity regex before shell use, filters `DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`, waits for `sys.boot_completed`, uninstalls via `EXIT` trap (mutation killed), and stops the emulator in a context manager even on errors.
- **Step 117 (`acceptance.py`):** Real Ubuntu `trial` (`_copy` + `_outcomes` with `at=_code(work)`) and `seal` (removing real Ubuntu `.venv/lib64` via `files.unstick`) work end-to-end; `trial` runs offline on the fast model with `steps\acceptance\*` denied (mutation killed); `keep` restores tampered earlier sealed tests; `reopen` caps at one round per step and routes `acceptance-NN` to the other family; `seal_part` and `trial_part` are read-only.
- **Step 118 (`group_checks.py`, `queue.py`):** Parsing handles G5-style check formats, duplicate IDs, tables, and `Nothing found.`; `fix_check` uses its own `fix-NN` key and `reads.CHECK_PHASES` includes `group_check`/`fix_check`; `group_fix` updates `item["passed"]` (mutation killed), saves failed patches/new files into `.tries\`, preserves pre-existing tracked edits/untracked/ignored files on failure, and puts check findings in quoted blocks; `settle_calls` logs reversible calls to `timeline.jsonl`; `journal_gate.py` passed across all 3,224 tests.
- **Mutation testing summary (15 single-rule mutations in throwaway copies):** 6 killed (`approval._leave_out`, `approval._unpack`, `gates.box` `.git` ro-bind, `starts._open_script` `EXIT` trap, `acceptance._setup` denying `steps\acceptance`, `group_checks._fix_settle` saving `passed`); 9 survived and are filed in **S2**, **S4**, **S8**, and **S10**.

---

## Not verified

- Live Android emulator boot, `aapt2`, `adb install`, `am start`, and `pidof` in Ubuntu (deferred to real check R2; tested with fakes only).
- Live Windows `.exe` compilation (`dotnet`/`go`) and live `pytest`, `mypy`, `cargo`, `jest`, `vitest` runs inside Ubuntu `bwrap` (real Ubuntu trials used `unittest` and `node --test`).
- Live Claude Code and Antigravity (`agy`) runs on Windows and Ubuntu (deferred to R2).
- `acceptance._copy` with thousands of symlinks (e.g. a `pnpm` store approaching bash `ARG_MAX`) and `group_checks._put_back` when `git commit` fails after `git add`.
- Part B modules (`form` approval/plan/guide/briefs/work_runs/build/checks flows outside their interfaces with Part A).

## Questions for the user

none

## Claude's answers (2026-12-27)

Each finding was looked at again in the code before it was changed. 24 findings, no false alarm. Each rule that is new was taken out in a throwaway copy, one at a time: 31 of 31 times a test failed, and on
an unchanged copy none did. The whole suite passes. Line numbers above are those before the fix.

### M1: fixed, in another place than asked
`work_runs.setup(commands=True)` refuses a strict app's data before anything is copied, so it never gets into `.trial\code`. Looking through `.trial\code` as well would have made a file that a throwaway
test wrote there stop the real build, which is M8 again. Test: `test_a_strict_apps_data_never_gets_there`.
### M2: fixed
`_unsafe` and `_todo` count an answer only when its test exists, as everywhere else. Test: `test_a_safety_fix_needs_a_test`.
### M3: fixed
What the folder held before a fix lies in `.tries\open.json` and `open.bin` until the run is committed or put back (`flows\putback.py`). The next fix puts a lost one back first, unless it was committed
already. Tests: `test_a_power_cut_during_a_fix`, `test_a_power_cut_after_the_commit`.
### M4: fixed
Links are told by `files.is_link` in all five places. Tried on real links made in Ubuntu. Test: `test_links_that_were_made_in_ubuntu`. Seen on the way: git on Windows doesn't list such a link to a folder at all, so one
that a failed fix made stays behind; it holds nothing.
### M5: fixed
Test: `test_an_owed_check_of_an_earlier_group_is_made_with_it`.
### M6: fixed
A run whose gates couldn't judge is put back and is no try, and no should is waived for it. Before the next one the gates are asked first, on the code as it is, so that no run is spent while they still can't. If they
could right before the run and can't after it, it counts, since then the run did it. Tests: `test_a_broken_gate_is_no_commit`, `test_what_the_environment_did_is_no_try`.
### M7: fixed
With brackets and `pipefail` inside them. In real Ubuntu a failing `tar -xf` is seen now, and the links of a venv and of `node_modules` arrive, in a folder with a space and `ü`. Test: `test_the_copys_links_and_its_tests_place`.
### M8: fixed
What a run or its tests made stands in `item.json`'s `made` at its end, and a v1 work without a baseline counts from its first commit. The prompt asks for test files in `/tmp`. Tests:
`test_data_that_a_test_writes_stops_no_later_run`, `test_made_without_a_baseline`.

### S1: fixed
RECIPE 5.3, 18.4f and 21.5, FEATURES E89, SPEC 5.11.
### S2: fixed, but for a few lines
Two tests added (`test_a_linked_folder_is_not_looked_into`, and the copy's place in `test_the_copys_links_and_its_tests_place`), the test with junctions in the records is gone. The two short looks at an odd `meta` and
`network` stay: they are the only thing between a mistake in a later flow and a strict app's rule.
### S3: fixed
Each gate file is compared with the first commit and with the last one, and `//` in an address is no comment. Test: `test_one_steps_reason_is_not_the_next_ones`.
### S4: fixed
A program or module that Ubuntu itself lacks is "broken", with its name. One that the app's own `.venv` lacks stays "failed", since the builder can put it there. The cut is at 1 MB, and `cancelled` has a test. Test:
`test_a_program_that_isnt_installed`.
### S5: fixed
By the same place (`gates.run`), so every gate has it.
### S6: fixed
Test: `test_each_file_passes_by_itself`.
### S7: fixed
Android and Windows apps get no trial, and the brief's check is told so. Test: `test_an_app_that_needs_the_internet_to_be_built`. An app whose tests need a package has the same trouble in its first group: a note for its brief.
### S8: fixed
Tests: `test_a_file_that_cannot_go_holds_the_step`, `test_the_check_of_a_fixed_test_names_its_writer`, `test_one_that_isnt_sealed_stops_its_step`.
### S9: fixed
Test: `test_what_a_failed_run_staged_or_committed`.
### S10: fixed
All five have a test now, among them `test_the_count_of_tests_may_not_drop` and `test_a_check_that_was_cut_short_doesnt_count`.
### S11: fixed
`store\check_text.py` (232 lines) and `flows\putback.py` (187); `group_checks.py` has 705 instead of 1,046, and the four helpers stand in `work_runs.py` once.

### N1: fixed
### N2: fixed in half
The `:(literal)` is in. UTF-16 stays: Windows PowerShell writes such files by itself.
### N3: not done
As the check says, for later: it needs the emulator to be tried, and an app that does this is seen at once by whoever opens it.
### N4: not done
Neither changes what happens.
### N5: not done
The folder is v2's own copy.
