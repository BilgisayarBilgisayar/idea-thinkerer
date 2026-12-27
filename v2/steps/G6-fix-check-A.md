# Fix check of G6 — Part A

Checked by **Gemini Neon** (2026-12-27) as the other family under `v2\RECIPE.md` sections 7.3, 7.4, 21.4 and 21.5, and `v2\steps\G6-fix-check-prompts.md`. Commit checked: `52b1870`. No code, test, brief or log was changed; no commit was made.

## What was read and run

- **Docs and prior check:** `v2\RECIPE.md` (sections 7, 20.4, 21.1–21.5), `v2\steps\G6-fix-check-prompts.md`, `v2\steps\G6-check-A.md` (all findings and Claude's answers), `v2\checks\open_points.py`.
- **Diff read in full (`git show 52b1870`):** all 36 changed files, including the new modules `v2\thinkerer\flows\putback.py` and `v2\thinkerer\store\check_text.py`, plus surrounding code in `v2\thinkerer\flows\{group_checks,gates,acceptance,reads,starts,checks,work_runs}.py`, `v2\thinkerer\store\{files,history}.py`, and `v2\thinkerer\engine\trigger.py`.
- **Tests and probes run:**
  - Full suite (`python v2/tests/run_all.py 12`): `OK: 3244 of 3244 tests ran, 5 skipped, 0 of 218 parts failed, 116 s`.
  - Targeted G6 Part A suite (`python v2/tests/run_all.py 4 test_group_checks test_gates test_acceptance_of_apps test_reads test_trigger test_starts`): `PART: 347 of 347 tests ran, 0 skipped, 0 of 25 parts failed, 38 s`.
  - Live probes in temp folders for all 8 musts plus adjacent cases, `flows\putback.py` edge cases, `store\check_text.py` vs `52b1870~1:flows/group_checks.py` on `G5-check-A.md`, `G5-check-B.md` and `G6-check-A.md`, and real `WSL2 Ubuntu-24.04` runs (`bwrap`, `.venv`, `node_modules`, `tar`, `git`, missing system vs `.venv` tools).

---

## Rulings on the 8 musts

| Finding | Ruling | Why |
|---|---|---|
| M1 | accept | Replayed: `work_runs.setup(commands=True)` checks `reads.data_in` and raises `NotNow` before `acceptance._copy` runs, so a strict app's `.mat` file never reaches `.trial\code`. Beside it: verified that a throwaway test writing `.trial\code\out.csv` does not stop `brief_check` (`reads.data_in == []`, `reads.guard is None`); if an app turned strict after a normal trial left data in `.trial\code`, `reads.run_deny` still denies `.trial/code` for read-only `brief_check` and `seal` deletes `.trial\` before step 1. |
| M2 | accept | Replayed: `_unsafe` (`group_checks.py:143-147`) and `_todo` (`group_checks.py:134-141`) require `_good(a, code)`, so an untested `fixed:` answer never closes the check (`done` stays unset, `state` stays `"safety_fix"`/`"fix"`). Beside it (pre-existing from step 118, not introduced by `52b1870`): in `_fix_settle` (`group_checks.py:620-622`), `good & fixed` intersects separate `Answer` lines by ID rather than checking `a.how == "fixed" and _good(a, code)` on the same answer; if try 1 writes `"not a problem, because ..."` and try 2 appends `"fixed: patched it"` without a test, `_fix_settle` returns `Settled(True)` (resetting tries) while `_unsafe` keeps `state == "safety_fix"`. |
| M3 | insist | Replayed: a power cut *before* `check.md` is written is now recovered cleanly by `putback.recover` on the next `_fix_setup`, and a power cut while `open.bin` is written before `open.json` leaves `_lost` returning `None` and cleans up safely. **Still broken on the most common power-cut moment (reproduced):** `group_fix` edits tracked `store.py` (even with broken code), adds `def test_fix_m1():` to tracked `test_store.py`, and appends `## Answers` to `check.md`, then the power goes off (or the run crashes) *before* `_fix_settle` commits (for example, during `gates.run_all`). Because `putback.begin` saves only `code/` and not `check.md`, and `putback.recover` is called only in `_fix_setup`, the next pass's `state(work, group)` reads the interrupted `check.md` and uncommitted tracked `test_store.py`, sees every finding answered, and transitions straight to `fix_check` (for musts) or `"done"` (for should-only checks). `putback.recover` never runs, `gates.run_all` never runs, `HEAD` never moves, `.tries\open.json` stays on disk, `fix_check` receives an **empty `.check\fix.patch` (`""`)**, and a should-only fix is silently treated as done with dirty, uncommitted, ungated code. **Beside it (reproduced):** if power cuts *after* `putback.commit` and *before* `take(work)` calls `gates.note` on a strict app whose `_gate` wrote an untracked `out_test.csv` (omitted from `changed`, which runs before `_gate`), `recover` skips `reads.made_now` when `head(code) != before.head`, leaving `out_test.csv` unrecorded in `item["made"]` and blocking later runs. **Fix:** persist `check.md`'s before-bytes with `.tries\open.*`, treat an unrecovered `.tries\open.json` in `state`/`group_part` as still needing recovery/fix before advancing to `fix_check`/`"done"` (restoring `check.md` when `head(code) == before.head`), and run `reads.made_now` in `recover` before `end(work)` even when `head(code) != before.head`. |
| M4 | accept | Replayed in real Ubuntu on file, directory, and broken symlinks (`0xa000001d`): `files.is_link` identifies all three, `files.drop_link` removes them without touching targets, and passing/failing fixes handle Ubuntu symlinks cleanly. (See **NF1** for what happens if a failing run in Ubuntu runs `git add -A` while a pre-existing Ubuntu symlink is present.) |
| M5 | accept | Replayed: covering an owed earlier `group-01` sets `commit=head, done=True` on `group-01`, so `group_part` moves straight to `group-02`'s fix without re-triggering `group-01`. Beside it: when `group-02` is checked by `group-01`'s own builder, `group-01` stays owed; `unread` follow-ups also keep `head` valid. |
| M6 | accept | Replayed: a `"broken"` gate sets `Settled(False, ..., counts=False)`, `trigger.py:789` leaves the try count unchanged, no `should` is waived, `gates_broken=True` is saved, and the next `_fix_setup` runs `gates.ready` -> `CantStart` -> `trigger.note_environment` (24-hour cap). When `gates.ready` succeeds (`gates_ok=True`) and gates break right after the run, `counts=True` prevents an infinite loop. (See **NF3** for `gates.ready` on a strict app whose test writes a data file.) |
| M7 | accept | Replayed in real Ubuntu: `(set -o pipefail; cd ... && tar -cf ... \| tar -xf ...) </dev/null` copies real `.venv` and `node_modules` links in a folder containing a space and `ü`, `.venv/bin/python` runs inside `bwrap` with `at=src`, and a failing `tar -xf` now exits `2` (`OSError` raised) instead of `0`. |
| M8 | accept | Replayed in real Ubuntu on a strict app (`never_read = ["*.csv", "*.local"]`): both untracked `out_test.csv` and git-ignored `out.local` written during `gates.run_all` are handled across failing Try 1 (`made=['out.local']`, `out_test.csv` deleted) and passing Try 2 (`made=['out.local', 'out_test.csv']`), leaving `reads.data_in == []` and `reads.guard is None` for `fix_check`. Beside it: v1 works without `baseline` work for both `kind="app"` and `kind="repo"`. |

---

## Rulings on the 11 shoulds

- **S1:** accept — `RECIPE.md` 5.3, 18.4f, 21.5, `FEATURES.md` E89, and `SPEC.md` 5.11 are aligned.
- **S2:** accept — both missing mutation tests added, hand-made record-junction tests dropped, and keeping the two `isinstance` checks on `meta`/`network` is fine.
- **S3:** accept — `_changed_gates` checks both `first` and `HEAD`, and `(?<!:)//` excludes URLs (minor note: if a builder commits its own edit to `mypy.ini` before `silenced` runs, `HEAD` already contains the edit so comparing with `first` still reuses an earlier step's comment).
- **S4:** accept, with a note — `gates.run` separates missing Ubuntu system tools/modules (`"broken"`) from missing `.venv` tools/modules (`"failed"`), `KEEP` is 1 MB, and `cancelled` is tested; however, `gates.checker` and `acceptance.gate`/`_outcomes` still map exit `126`/`127` to `"broken"` (see **NF4**).
- **S5:** accept — handled centrally in `gates.run`, verified in real Ubuntu.
- **S6:** accept — `acceptance.gate` runs each activated target individually (`test_each_file_passes_by_itself`).
- **S7:** accept — Android and Windows forms skip trials cleanly and tell the brief check why.
- **S8:** accept — `acceptance.seal` commits `MANIFEST.json` even when `_drop` fails, `approval._rmtree` uses `files.rmtree` retries, `checks._prompt` passes `reopened` to `queue.check_key`, and the unsealed guard has a test.
- **S9:** accept — `put_back` resets git's index and commits made by a failed run (see **NF1** and **NF2** for edge cases in `putback.py`).
- **S10:** accept — all five rules now have tests.
- **S11:** accept — `store\check_text.py` (232 lines), `flows\putback.py` (187 lines), `group_checks.py` down to 705 lines, and the four helpers consolidated in `work_runs.py`.

---

## The three answers that did something else (point 2)

1. **On M1 (refuse data before copying; don't scan `.trial\code`):** **Yes, the reason is right.** Verified: a throwaway test in a strict app writing `.trial\code\out.csv` leaves `.trial\code\` on disk until `seal`, so scanning `.trial\code\` in `reads._work_data` would trip `reads.guard` on `brief_check` and raise a false `Needs you` (repeating M8). Refusing in `work_runs.setup(commands=True)` prevents user data from ever being copied there, while `reads.run_deny` still covers `.trial/code` and `seal` deletes `.trial\` before step 1.
2. **On M6 (put back unjudged work with `counts=False`; ask gates first next time):** **Yes, the reason is right.** Leaving ungated edits on disk would violate RECIPE 4.3/5.2 or complicate later runs; putting them back (with a backup in `.tries\`) at zero try cost and running `gates.ready` before the next attempt stops wasted runs while the environment is broken and feeds `CantStart` into `trigger.note_environment`'s 24-hour Needs-you cap. Counting a try when `gates_ok=True` avoids infinite loops if a fix itself causes a broken gate. (Fix `NF3` so `gates.ready` doesn't leave test-written files unrecorded on strict apps.)
3. **On S4 (missing Ubuntu tool is `"broken"`, missing `.venv` tool is `"failed"`):** **Yes, the reason is right, but the fix is only half wired.** Only the user can install Ubuntu system programs/modules, whereas the builder owns `.venv` and can fix missing packages/binaries inside it. Verified in real Ubuntu: `gradle` (`command not found`) and `/usr/bin/python3: No module named ...` return `code=None` (`"broken"`), while `.venv/bin/python: No module named ...` and `.venv/bin/pytest: No such file or directory` keep exit codes `1`/`127`. However, only `gates.tests` preserves that distinction: `gates.checker` and `acceptance.gate`/`_outcomes` still convert exit `126`/`127` back into `"broken"` (**NF4**).

---

## What the fix itself broke (point 3)

- **`flows\putback.py`:** Yes — it can delete a pre-existing file that was there before the run (with no backup) and crash before reverting when a failing run runs `git add -A` (**NF1**, must, safety), and it skips `git reset` when a failing run only stages or commits pre-existing dirty files without changing their bytes (**NF2**, should). See also **NF5** and **NF6**.
- **`store\check_text.py`:** Verified by comparing `52b1870~1:v2/thinkerer/flows/group_checks.py` and `52b1870:v2/thinkerer/store/check_text.py` side by side on `v2\steps\G5-check-A.md` (21 findings, 19 answers), `v2\steps\G5-check-B.md` (18 findings, 18 answers), and `v2\steps\G6-check-A.md` (24 findings, 21 answers): **identical** across `findings`, `answers`, `rulings`, `insisted`, `settled`, and `unread`.

---

## Ordinary Python app through it (point 4, RECIPE 21.5)

Ran a small Python app with a real `.venv` made in Ubuntu (`python3 -m venv --without-pip .venv`), tests run via `.venv/bin/python -m unittest discover -s . -p 'test_*.py'`, and a test writing both an untracked `out_test.csv` and a git-ignored `out.local`, tested as both **normal** and **strict** (`never_read = ["*.csv", "*.local"]`, `allow_gemini = true`, `gemini_checks = true`):

- **Try 1 (fix introduces a bug):** `reads.guard` passed (`None`); real Ubuntu `bwrap` ran `.venv/bin/python -m unittest`, failed with exit code 1 (`ok=False, counts=True`); `put_back` restored `app.py`, `test_app.py`, and `check.md`, kept `.venv` links intact, deleted `out_test.csv`, kept git-ignored `out.local`, and on the strict app recorded `made=['out.local']` so `reads.data_in == []`.
- **Try 2 (fix is right):** `reads.guard` passed (`None`); real Ubuntu `bwrap` passed (`ok=True, counts=True, passed=2`); committed the fix, recorded `made=['out.local', 'out_test.csv']` on the strict app (`reads.data_in == []`), and `fix_check` started cleanly (`reads.guard is None`) with `.check\fix.patch` containing the new test.

Nothing stopped the ordinary app that shouldn't.

---

## New findings (in commit `52b1870` only)

### NF1 (must, safety): `v2\thinkerer\flows\putback.py:113, 154, 160-165` — `put_back` deletes a pre-existing > 20 MB untracked file (no backup) and crashes on a pre-existing Ubuntu symlink if a failing run runs `git add -A`
- **Case (reproduced):**
  1. A pre-existing untracked file `big.bin` (> `MOST_SAVED`, explicitly documented on L23 as *"left alone: it is never deleted either"*) is in `before.unknown` and omitted from `before.saved`. A failing `group_fix` run edits `store.py` and runs `git add -A` (the same ordinary mistake covered by `test_what_a_failed_run_staged_or_committed`). `putback.changed` (L113) sees `big.bin` in `git diff --name-only before.head`, sees `big.bin not in before.saved`, and puts it in `done.tracked`. `put_back` (L160-165) finds `big.bin` neither in `before.saved` nor in `committed` and calls `_delete(code, "big.bin")`. Result: `big.bin` is **permanently deleted** and has **no copy in `.tries\<run>\new\`** (because it was in `done.tracked`, not `done.made`/`done.theirs`).
  2. A pre-existing Ubuntu symlink `docs/latest -> v1` (also in `before.unknown` and not `before.saved`) is staged by Ubuntu `git add -A` (exit 0) during a failing run. `changed` puts `docs/latest` in `done.tracked`, and `put_back` L154 crashes with `OSError: git diff exited 128` before `git reset` or restoring `store.py` (and even past L154, L165 would delete `docs/latest`).
- **Fix:** Never put a path with `n.casefold() in before.unknown` into `done.tracked` (or never `_delete` any path in `before.unknown` — `git reset -q before.head` already unstages it), and skip `files.is_link(code / n)` in the `git diff` loop at L154.

### NF2 (should): `v2\thinkerer\flows\putback.py:144` — `put_back` skips `git reset` when a failing run only stages or commits pre-existing dirty files without changing their bytes
- **Case (reproduced):** Tracked `test_store.py` has pre-existing uncommitted edits (`in before.tracked` and `before.saved`). A failing run runs `git add test_store.py && git commit -m "by run"` without modifying `test_store.py`'s bytes (or reverts its other edits). `changed` returns empty `Changed([], [], [])`, so `if not done: return` (L144) exits before `git reset -q before.head`, leaving `HEAD` on the failed run's commit.
- **Fix:** Check `head(code) != before.head` (or staged diff against `before.head`) before returning early in `put_back`.

### NF3 (should): `v2\thinkerer\flows\gates.py:631-638` — `gates.ready` on a strict app does not record test-written data files (`reads.made_now`)
- **Case (reproduced):** On a strict app (`never_read = ["*.csv"]`) whose tests write `out_test.csv` into `code/`, `gates_broken` is `True` after an environment error. On the next pass, `_fix_setup` calls `gates.ready`, which runs `gates.run_all`: (a) if `run_all` passes, `out_test.csv` is written without updating `item["made"]`, so `reads.guard` immediately refuses the run (and leaves `.tries\open.json` on disk until the next pass's `recover` records it); (b) if `tests` passes (writing `out2.csv`) and `checker` is still broken, `CantStart` raises before `putback.begin`, leaving `out2.csv` unrecorded on disk so `work_runs.setup` refuses the app even after the checker is installed.
- **Fix:** After `run_all` in `gates.ready`, record any `reads.made_now` files in `item.json` under the journal lock (or delete newly created untracked test outputs when `ready` ran).

### NF4 (should): `v2\thinkerer\flows\gates.py:183`, `v2\thinkerer\flows\acceptance.py:419, 699` — `ran.code in (126, 127)` overrides `gates.run`'s S4 distinction for missing `.venv` tools
- **Case (reproduced):** When `.venv/bin/mypy` or `.venv/bin/pytest` is missing (exit 127, `No such file or directory`), `gates.run` intentionally keeps `code=127` so it counts as `"failed"` (builder's fault, per S4). `gates.checker` (`gates.py:183`) and `acceptance.gate` / `_outcomes` (`acceptance.py:699, 419`) then check `ran.code in (126, 127)` and turn it back into `"broken"` (`"the checker isn't installed in Ubuntu"` / `"a program the tests need isn't in Ubuntu"`).
- **Fix:** Rely on `gates.run` returning `ran.code is None` for missing Ubuntu system programs, rather than reclassifying all exit `126`/`127` as `"broken"` in `checker` and `acceptance`.

### NF5 (nit): `v2\thinkerer\flows\putback.py:83-88` — `_lost` does not check `at == len(data)`
- **Case (reproduced):** If `open.bin` is truncated relative to `open.json`, `data[at:at + size]` silently slices to `b""` for every saved entry instead of returning `None`, which would overwrite pre-existing files with zero bytes on recovery. One-line check (`if at != len(data): return None`) closes it.

### NF6 (nit): `v2\thinkerer\flows\putback.py:164` — `put_back` raises `PermissionError` if a failed run replaced a tracked file with a directory
- **Case (reproduced):** Deleting tracked `store.py` and creating `store.py/sub.txt` leaves an empty directory `store.py/` after `_delete`, causing `_restore` / `git checkout` to fail on Windows.

---

## Not verified

- Real NTFS sudden-power-cut write/rename reordering between `open.bin` and `open.json`.
- Live Android emulator, Windows `.exe` builds, and live Claude Code / Antigravity (`agy`) runs.

## Questions for the user

none

---

## Claude's answers (2026-12-27)

Every case was played again as a test that fails on `52b1870` and passes now. There is one round only (RECIPE 7.4), so the next group check reads these fixes.

- M3: fixed. What `putback.begin` keeps now names whose run it was and holds the check file's bytes too. A fix that a power cut ended is put back, answers and all, at the start of every pass (`group_checks.upkeep`), before anything reads its answers; until then the group says
  "building" and nothing goes on. If putting back fails, the pass names it. The files a strict app's tests wrote are written down also when the commit was in already. `test_a_power_cut_during_a_fix`, `test_a_power_cut_after_the_commit_of_a_strict_app`,
  `test_a_put_back_that_fails_is_named_and_nothing_goes_on`.
- NF1: fixed. A name git didn't know before the run is never counted as the run's own because it was staged, so it is neither deleted nor compared; a link is left out of the saved patch. `test_what_a_failed_run_only_staged` (a file too big to be kept, and a link from Ubuntu).
- NF2: fixed. git's index and `HEAD` go back also when no byte changed. `test_a_commit_of_what_lay_there_before`.
- NF3: fixed. `gates.ready` writes down what the tests made, before it says whether they could run. `test_the_gates_asked_first_on_a_strict_app`.
- NF4: fixed, a little otherwise than advised: `gates.absent` still takes 126 and 127 for Ubuntu's fault, unless the shell names a program by a path inside the app. Step 113's sealed test holds that a bare "not found" is the environment's. It is asked in all three places.
  `test_the_checker_without_a_reason_or_a_run`, `test_a_missing_program_of_the_app_itself`.
- NF5 and NF6 (nits): fixed, a line each, since they are in the same functions and NF6 would have left the group waiting. `test_a_kept_state_that_is_cut_short_overwrites_nothing`, `test_a_folder_where_a_file_was`.
- The note beside M2: fixed. A safety fix counts as answered by the same rule that keeps it open (`_unsafe`), so two half answers don't make a good one. In `test_a_safety_fix_needs_a_test`.
- The note on S3 (a builder commits its own change of `mypy.ini`): for step 45. Its settle takes such a commit back before the gates look (brief, rule 6).
