# Group check of G3: the engine (steps 14–30)

Checked by **Gemini Neon** (2026-12-20) under E38, `v2\RECIPE.md` (version 1.1) sections 4.2a, 6.3, 7, 8 and 10.

- **Scope:** `v2\steps\G3-brief.md` (including "Calls made in this brief", "Checked by Gemini", and "Brief fix"), `v2\steps\14-report.md` through `30-report.md` (builders' calls read first), `v2\steps\CATCHES.md`, brief fix commit `b9be400`, and `git diff 3a20249 HEAD -- v2` (all 16 engine modules in `v2\thinkerer\engine\`, all 4 hooks in `v2\hooks\`, modified `store\files.py`, `store\work.py`, `__main__.py`, `config.default.toml`, and `v2\prompts\` verified against `runner\prompts\`). Ran `python -m unittest discover -s v2\tests` (1,389 tests OK, 2 symlink skips; `mypy --strict`, sizes, privacy, features, clocks and manifest gates all green).
- **Brief fix (`b9be400`) verdict:** **Needs one tightening** (details below). No extraneous changes in `test_step29.py` or `MANIFEST.json`; `gate.py` and `agy_gate.py` themselves satisfy the requirement, but the new test can be bypassed by a lazy import inside a function or `if __name__ == "__main__":`.
- **Summary:** 7 **must** (2 `safety`), 11 **should**, 5 **nit**. No code, test, manifest, brief or catch-log file was changed.

### Rulings on points raised by the builders
- **Step 16 (`store\files.py` retry & Z11):** **Accepted** (`files.py`'s 5 × 50 ms retry on Windows `PermissionError` for lock create and reads is sound and fail-safe). Naming `Z11` in `test_files.py` is a `nit` (**N1**).
- **Step 21 (`limit_active` before `--only`/`--target`):** **Must** (**M1**). It breaks both "Do it now" on a second unstarted build and `hold.json` (a held unstarted build starves other unstarted builds).
- **Step 21 (G032 strict-app checks & spent weekly quota `by: "skipped"`):** Deferring E41 (step 40) and E52 (step 47) matches `PLAN.md` and `G3-brief.md`; two hand-off **should** findings (**S1**, **S2**) guard the boundary so G5/G6 don't overload `task.privacy` or scrape prose in `"run"`.
- **Step 25 (`agy.py` size, unquoted hook command, `watch_user`, `gemini_usage.json`):** Size (~804 lines) is fine (well under 1,500). Unquoted hook command is **must (`safety`)** (**M3**). Honouring `watch_user` is fine (default stays `False`), with a **should** on injecting `last_activity` (**S7**). Saving `gemini_usage.json` from any reader is fine in design (v2 injects a closure), with a **should** to avoid regressing a newer saved `at` (**S8**).
- **Step 27 (`env_checks.json` & `load_config`):** Clearing the whole `env_checks.json` on any passing check (and storing only one problem) is **must** (**M4**): any non-Ubuntu run resets Ubuntu's 24-hour timer so Needs you never fires. `load_config` leaving `ctx.config` stale is **should** (**S3**).
- **Step 28 (`trigger.py` size, `phase.settle` crash, Ubuntu STATUS.md sentence, `engine.notify.check`):** Size (~925 lines) is fine. Losing the run's own record on a `phase.settle` crash is **must** (**M5**). The new STATUS.md Ubuntu sentence ("Build steps wait because Ubuntu isn't ready...") is **accepted** (matches v2's E48 behaviour). `engine.notify.check` (SPEC 5.1 part 6) is owned by **G4 step 34** (`PLAN.md`), not G3.
- **Step 30 (PowerShell UTF-8 stdin):** **Should** (**S11**): Windows PowerShell 5.1 reads redirected stdin in the console code page (garbling non-ASCII paths); switch `run_powershell` to `-EncodedCommand`.

---

## Brief fix check (`b9be400`, RECIPE 6.3)

- **What changed:** Checked `git show b9be400`. Only `v2/tests/acceptance/test_step29.py` (lines 50–56 in `Files.test_the_hooks_are_v2s_own_and_standalone`), `v2/tests/acceptance/MANIFEST.json` (`test_step29.py`'s SHA-256 only, verified matching `37adba758dc99aab1f821b3c8713a5bf34b05dd583ed64944dbbb89dd0858c44` with `\r\n` normalised to `\n`), `v2/steps/G3-brief.md` ("Brief fix" note), and `v2/steps/CATCHES.md` (1 row) changed.
- **Verdict — Needs one tightening (do not accept as-is):**
  - The `-I` import probe (`exec_module` in isolated Python, checking `sys.modules`) genuinely proves `gate.py` and `agy_gate.py` load standalone without `v2\` or `PYTHONPATH` and catches any top-level `import thinkerer` (even if the file mutates `sys.path`).
  - **Bypass case (`v2/tests/acceptance/test_step29.py:50-56`):** `exec_module` executes only top-level code with `__name__ == "h"` and never calls `main()`, `check()`, `decide()`, or `if __name__ == "__main__":`. A gate containing a lazy import inside a function — the exact pattern `v2/hooks/heartbeat.py:34-36` and `v2/hooks/statusline.py:35-37` use in the same folder (`sys.path.insert(...); from thinkerer... import ...`) — exits `0` and **passes** the test while violating "the gates import nothing of thinkerer".
  - **What to fix:** Keep the `-I` import probe, and in the same test walk `ast.parse(source)` for `gate.py` and `agy_gate.py`, failing if any `ast.Import` (`alias.name.split(".")[0] == "thinkerer"`) or `ast.ImportFrom` (`node.module` starting with `"thinkerer"`) appears anywhere in the file. (Verified by reading `v2/hooks/gate.py` and `v2/hooks/agy_gate.py` in full: neither imports `thinkerer` anywhere.)

---

## Must findings

### M1. `queue.build` runs `limit_active` before `--only`/`--target` and `held_by_you`, breaking "Do it now" and letting held builds starve others
- **Severity:** `must`
- **File:** `v2/thinkerer/engine/queue.py:566-573`
- **Case 1 ("Do it now" on a second unstarted build):** `active = {}`, `max_active_items = 2`, and two unstarted builds `appA/w1` and `appB/w2` are in band 9. The user presses "Do it now" on `appB/w2` (`Options(only="execute", target="appB/w2", force=True)`). Line 566 runs `limit_active` first, picks `appA/w1` as the one new item for this pass, and drops `appB/w2`. Lines 567–570 then filter by `--only` and `--target`, finding `[]` — nothing runs.
- **Case 2 (held unstarted build starves every other unstarted build):** `active = {}`, `max_active_items = 2`, two unstarted builds `appA/w1` and `appB/w2`, and `state\hold.json` holds `execute:appA/w1`. Line 566 picks `appA/w1` and drops `appB/w2`; line 572 (`held_by_you`) then drops `appA/w1`, returning `tasks = []`. `appB/w2` can never start while `appA/w1` is held.
- **What to fix:** Apply `--only`, `--target` (or `held_by_you` when `--target` is not set) *before* `limit_active` in `queue.build` (and record the brief's order update under RECIPE 7.4). Add tests for both cases.

### M2. `agy._rule_path` drops `cwd` on single-slash project-relative deny rules (`Read(/raw_data/**)`) in Ubuntu
- **Severity:** `must` (`safety`)
- **File:** `v2/thinkerer/engine/agy.py:126-127`
- **Case:** A strict project uses Claude Code's documented project-relative deny syntax `extra_deny = ["Read(/raw_data/**)", "Read(/outputs/**)"]` (as `runner\rules.py:206` documents and `Building_Acc` uses). Calling `agy.translate_deny(["Read(/raw_data/**)"], Path("C:\\Projects\\StrictApp"), ubuntu=True)` strips `/**` to `p = "/raw_data"`, hits `if p.startswith("/"): return p if ubuntu else ...`, and returns **`["read_file(/raw_data)"]`** (at the Linux filesystem root `/`) instead of **`["read_file(/mnt/c/Projects/StrictApp/raw_data)"]`**. On Windows (`ubuntu=False`) the same call resolves `cwd` (`C:\Projects\StrictApp\raw_data`), so in Ubuntu the deny rule silently fails to protect the project's confidential folder from agy.
- **What to fix:** In `_rule_path`, resolve single-leading-slash paths relative to `cwd` and convert via `wsl.to_linux((cwd / p.lstrip("/")).resolve())` when `ubuntu=True`, keeping already-Linux-mounted/system paths (e.g. `/mnt/...`, `/tmp`, `/tmp/...`) untouched. Add a test covering `Read(/raw_data/**)` with both `ubuntu=False` and `ubuntu=True`.

### M3. Unquoted agy hook command breaks on paths with spaces, silently disabling the write gate
- **Severity:** `must` (`safety`)
- **File:** `v2/thinkerer/engine/agy.py:274-278`, `v2/thinkerer/engine/agy.py:589-590`, `v2/hooks/agy_gate.py:126-127`
- **Case:** Python is installed under Windows' default system-wide path (`C:\Program Files\Python313\python.exe`) or the code folder contains a space (`C:\My Projects\idea-thinkerer-v2\v2`). `hook_entry` writes `"command": f"{python} {script}"` with no quoting (`C:\Program Files\Python313\python.exe C:/My Projects/.../agy_gate.py`). When agy invokes the PreToolUse hook, the command splits on whitespace and fails to start `agy_gate.py`; because agy ignores a crashed hook (`agy_gate.py:16`), the run proceeds without its write/browser/network gate.
- **What to fix:** Quote `python` and `script` individually whenever either contains whitespace (preserving the unquoted `"<python> <script>"` form when neither has spaces, so `test_step25.py:95-96` stays green), in both `agy.hook_entry` and `agy_gate.install`. Add a test with spaces in both `python` and `code`.

### M4. `note_environment` and `environment_wait` reset Ubuntu's 24-hour alert timer whenever any unrelated task runs
- **Severity:** `must`
- **File:** `v2/thinkerer/engine/trigger.py:350-368`, `v2/thinkerer/engine/trigger.py:371-384`
- **Case 1 (unrelated passing run wipes a broken environment's timer):** At 10:00, a build step checks Ubuntu and fails (`"Ubuntu isn't ready: login expired"`), writing `{"Ubuntu isn't ready: login expired": {"first": 10:00, "alerted": False}}`. At 10:15, a Windows proposal/audit/map/request runs (`spec.ubuntu=False`): `check_environment` does not check Ubuntu, returns `None`, and `environment_wait` calls `note_environment(ctx, None, 10:15)`, which **unlinks `env_checks.json`**. At 10:30, the build step tries again and records `"first": 10:30`. As long as any non-Ubuntu task runs once every 24 hours, the 24-hour alert to Needs you (E48, RECIPE 4.4) **never fires**.
- **Case 2 (two failing environments overwrite each other):** An Android build fails `"the emulator isn't running"` while an Ubuntu build fails `"Ubuntu isn't ready: ..."`. Line 366 writes `{problem: entry}` (replacing the whole dict instead of merging), so alternating checks wipe each other's `"first"` timestamp and neither reaches 24 hours.
- **What to fix:** Keep all active problems in `env_checks.json` instead of overwriting the file with `{problem: entry}`, and have `environment_wait` clear only the problem(s) belonging to checks that actually ran and passed on this run (keeping `note_environment(ctx, None, now)` clearing all entries when called directly so `test_step27.py:121-124` stays green).

### M5. A crash inside `phase.settle` discards the run's real record, usage, cost, player and log link
- **Severity:** `must`
- **File:** `v2/thinkerer/engine/trigger.py:540-546`, `v2/thinkerer/engine/trigger.py:618-623`
- **Case:** Claude or Gemini runs a build step, spends 6% of the 5-hour window and \$0.85, writes `logs\<date>\<run_id>.jsonl`, and edits `app\`; then `phase.settle(ctx, task, result)` raises an exception. `run_task`'s outer `except Exception` catches it and calls `_crash`, which writes only a generic `crash_record` with `usage_before=None`, `usage_after=None`, `cost_usd=None`, `model=None`, `player="claude"` (wrong for Gemini runs), and `log=<traceback.txt>`, completely losing `result`'s real `id`, `log`, `usage_before`/`usage_after`, `cost_usd`, `model`, `player`, `commands` and `_last_run` (breaking cost tracking and E50's 2× estimate stop). Furthermore, if `result` was stopped by quota/wrap-up/network and `settle` then crashed, `_crash` still counts a try (`"count"`).
- **What to fix:** Catch exceptions around `phase.settle` inside `_execute`: write the traceback file, record the run via `_run_record` with `result`'s real fields (`ok=False` and `note` naming the settle crash and traceback path), update `_last_run`, and apply the tries policy (`"count"` when `result.stop == "finished"`, or `try_verdict(False, result.stop, did_not_start=copy_failed)` so quota/network stops aren't miscounted).

### M6. `trigger._execute` ignores `run_now` for `watch_user`, causing "Resume → Run now" runs to wrap up immediately while the user is active
- **Severity:** `must`
- **File:** `v2/thinkerer/engine/trigger.py:578-581`
- **Case:** The user presses "Resume → Run now" while actively using Claude Code (`state\run_now.json` is active, `force=False`, `task.keep_going=False`). `decide.decide` bypasses the user-active gate (`"Run now: you are active"`) and starts the run. At `trigger.py:580`, `claude_run` passes `watch_user=not (force or task.keep_going)` — which is `True`. On the very next poll after any Claude Code activity (`activity_of() > started`), `claude.run` immediately sends `"wrap-up: you started using Claude Code"`, defeating SPEC 5.2 / 5.7 ("every task skips the spend zone and the idle wait, as whole-project builds do").
- **What to fix:** Compute `run_now = quota.run_now_on(state.run_now(ctx), reading, now)` in `_execute` (or pass it from `step`) and set `watch_user=not (force or task.keep_going or run_now)`. Add a test verifying `watch_user=False` under `run_now`.

### M7. `phases.build_spec` never puts `"brief"` into `spec.meta`, so `recover_lost_runs` can never settle a half-written brief
- **Severity:** `must`
- **File:** `v2/thinkerer/engine/phases.py:324-325`, `v2/thinkerer/engine/trigger.py:223`, `v2/thinkerer/engine/trigger.py:241`
- **Case:** A `brief` phase run starts via `trigger._execute` → `phases.build_spec`, writes half of `steps\04-06-brief.md`, and is killed by a power cut or Order 66. `phases.build_spec` populates `spec.meta` with only `{"title", "app", "work", "phase", "step", "cost_key", "player"}` — neither `RunSetup` nor `build_spec` copies `task.data.get("brief")` into `spec.meta`. Consequently `current_run.json` never carries `"brief"`, so on the next pass `trigger._settle_work` (`trigger.py:223, 241`) sees `brief_name is None` and skips `work_store.settle_brief`, leaving the half-written brief as a live brief file instead of moving it to `.draft.md` (S034, SPEC 5.8, G3-brief line 1082).
- **What to fix:** Copy a non-empty string `task.data.get("brief")` into `spec.meta["brief"]` in `phases.build_spec` (or allow `RunSetup` to supply `brief`), and test lost-brief recovery from a `current_run.json` produced by a `build_spec` run.

---

## Should findings

### S1. Hand-off for E41 (strict-app check switch) and mixed-family `final_check` in `queue.py`
- **Severity:** `should`
- **File:** `v2/thinkerer/engine/queue.py:425-452`
- Keeping v1's G032 skip in step 21 matches `PLAN.md` (which assigns E41 to G5 step 40 and E40/E53 to G6 steps 44/47). Two points must not slip through when G5/G6 wire them:
  1. Do **not** follow Step 21 report's suggestion to set `task.privacy = "normal"` on a strict app's check task — that would mislabel strict privacy for any other consumer of `task.privacy`. Add a dedicated check-permission flag (e.g. `allow_gemini_checks` / `checks_allowed`) consulted only in `_assign_check` and `_assign_final_check`.
  2. `_assign_final_check` (line 445) currently checks `"gemini" in builders` (v1); SPEC 5.5 and RECIPE 2.2 define the final checker of a mixed-family build as the other family from the *last group's* builder (`item.json["family"]`, added in step 44).

### S2. Hand-off for E52 (owed checks) in `queue.py`
- **Severity:** `should`
- **File:** `v2/thinkerer/engine/queue.py:502-535`
- `hold_player_tasks` and `skip_checks` record a spent weekly quota skip as `checks[key] = {"at": ..., "by": "skipped", "run": why}`, indistinguishable from a user/privacy skip (not owed, RECIPE 2.3/7.5) except by scraping the English prose in `"run"`. In addition, when Claude's weekly quota is spent, a Claude check of a Gemini-written plan or brief is not handled by `hold_player_tasks` (which skips `player not in PLAYER_NAMES`) and waits instead of being marked owed (RECIPE 2.2/7.5). When G6 step 47 builds E52, record owed checks in a structured field (`item.json["owed"]`, SPEC 5.11) and handle both families' spent weeks.

### S3. `trigger.load_config` refreshes `ctx.settings` mid-pass but leaves `ctx.config` stale
- **Severity:** `should`
- **File:** `v2/thinkerer/engine/trigger.py:155-161`
- `claude.probe(ctx)` (`claude.py:600`), `wsl.check`/`wsl.status` (`wsl.py:207, 222, 237`), and `phases.build_spec` (`phases.py:319-320`) all read `ctx.config` directly. If `config.toml` changes between runs in a pass (e.g. `[models]`, `[effort]`, or `[ubuntu] distro`), `p.cfg` reflects the new file while `ctx.config` keeps the startup copy. Assign `raw = config_module.load(ctx.data, ctx.code); ctx.config = raw` before returning `quota.apply_settings(raw, settings, now)`.

### S4. `trigger.check_environment` checks Windows `agy.exe` even for Ubuntu agy runs
- **Severity:** `should`
- **File:** `v2/thinkerer/engine/trigger.py:316-324`
- When `spec.ubuntu` is `True`, `agy.run` (`agy.py:622-630`) starts `~/.local/bin/agy` inside Ubuntu and never calls `find_agy()`. Yet `check_environment` runs `if player in AGY_PLAYERS and world.find_agy() is None:` unconditionally (unlike `elif player == "claude"` on line 321), blocking an Ubuntu agy run if Windows `agy.exe` is absent and giving a false pass if Windows `agy.exe` exists while Ubuntu `agy` does not. Gate the Windows `find_agy()` check under the non-Ubuntu branch (and check Ubuntu's `agy` when Ubuntu agy runs are used).

### S5. `trigger.py` never pins `state\run_now.json`'s `until=None` when it sees an active window
- **Severity:** `should`
- **File:** `v2/thinkerer/engine/trigger.py:703`
- SPEC 5.7 states that when "Resume → Run now" is pressed with no active window (`until: null`), "the first pass seeing an active window pins [it] to that window's reset" (Step 15 report also assumes the pass pins it). Currently `trigger.py` only reads `state.run_now(ctx)` and never calls `state.set_run_now(ctx, five.resets_at, now)`, so an unpinned `run_now.json` would remain active across every future 5-hour window indefinitely. Pin it in `trigger.py` (either in G3 fix or alongside G4 step 33).

### S6. `trigger.recover_lost_runs` permanently skips `_settle_work` if `files.unlink` fails on the first pass
- **Severity:** `should`
- **File:** `v2/thinkerer/engine/trigger.py:263-271`
- If Pass 1 appends the `LOST` record to `runs.json` (line 266) and `files.unlink(path)` fails (line 267), `continue` skips `_settle_work`. On Pass 2, `recorded` is `True` (line 263), `files.unlink(path)` succeeds, and `if not recorded:` (line 269) skips `_settle_work` again — so the work item's `PROGRESS.md` note, `last_run` and half-written brief are never settled. Run `_settle_work` when `not recorded` even if `unlink` failed (or before `unlink`).

### S7. `world.last_activity` is bypassed in `claude_run` and not injectable in `agy.run`
- **Severity:** `should`
- **File:** `v2/thinkerer/engine/trigger.py:579`, `v2/thinkerer/engine/agy.py:723`
- `trigger._execute` calls `world.claude_run(...)` without passing `last_activity=lambda: world.last_activity(ctx)`, so any test pairing `trigger` with real `claude.run` and a fake `World` touches the real `~\.claude\projects`. Similarly, `agy.run` calls `activity.last_activity(ctx)` directly at line 723 when `watch_user=True` instead of taking an optional `last_activity` parameter like `claude.run`.

### S8. `agy._save_reading` can overwrite a newer `state\gemini_usage.json`
- **Severity:** `should`
- **File:** `v2/thinkerer/engine/agy.py:545-555`, `v2/thinkerer/engine/agy.py:795-797`
- Saving the post-run quota reading from any `read_quota` callable is reasonable (v2 passes a closure rather than a module global), but `_save_reading` writes unconditionally inside `ctx.lock("gemini-usage")` without checking the existing file's `at`. If two lanes run concurrently and the slower lane holds an older reading, it overwrites a fresher `gemini_usage.json`. Check the existing saved `at` under the lock and write only when `at >= existing_at` (or existing `at` is missing/invalid).

### S9. `agy.run` crashes with `ValueError` on cross-drive `add_dirs` changes in `outside_changes`
- **Severity:** `should`
- **File:** `v2/thinkerer/engine/agy.py:790-793`
- On Windows, if `spec.add_dirs` includes a folder on a different drive from `spec.cwd` (e.g. `D:\...` vs `C:\...`) and agy modifies a disallowed file there, `os.path.relpath(p, spec.cwd)` raises `ValueError` *after* `runs.clear_current` has already run, aborting `agy.run` instead of returning `stop = WROTE_OUTSIDE`. Fall back to `p` on `ValueError`.

### S10. Huge JSON integers crash `quota._number` callers and `bases._time` with `OverflowError`
- **Severity:** `should`
- **File:** `v2/thinkerer/engine/quota.py:50-56, 230, 349`, `v2/thinkerer/engine/bases.py:64-69`
- Under RECIPE 8.1, `usage._number`, `claude.number`, `watch._number`, `wsl._time` and `trigger._time` all catch `OverflowError` when converting JSON integers to `float`. `quota._number` skips `float(...)` for `int`, so a huge integer (`10**400`) in `meta.json` `own_windows` or `gemini_usage.json` crashes `is_own_window` (line 230) and `_started` (line 349) with `OverflowError`. Likewise `bases._time` (line 68) calls `float(value)` without catching `OverflowError`, crashing `well_formed`/`base_usable`/`keep_warm` on a corrupted `item.json`.

### S11. `schedule.run_powershell` pipes UTF-8 on stdin to PowerShell 5.1, garbling non-ASCII paths
- **Severity:** `should`
- **File:** `v2/thinkerer/engine/schedule.py:39, 52-59`
- Although G3-brief specified `-Command -` on stdin, Windows PowerShell 5.1 reads redirected stdin in the console code page (not UTF-8), so any non-ASCII character in `ctx.data`, `ctx.code`, `pythonw`, or `--name` arrives garbled. Encoding the script as UTF-16LE base64 and passing `-EncodedCommand` inside `run_powershell` (leaving `ps: Callable[[str], CompletedProcess[str]]` unchanged so all tests and `test_step30.py` stay green) avoids the bug cleanly.

---

## Nit findings

### N1. Step 16's lock tests in `test_files.py` name `Z11` (owned by step 27)
- **Severity:** `nit`
- **File:** `v2/tests/test_files.py:521-585`
- The Opus retry's `files.py` fix (`_create` and `_read_bytes` retrying Windows `PermissionError` 5 × 50 ms) is solid. Naming `Z11` on those lock tests blurs step ownership slightly since `PLAN.md` assigns `Z11` to step 27 (which now also pins `Z11`'s pass-lock rules in `test_trigger.py`).

### N2. `activity.saved_transcripts` does not skip symlinked folders, and `activity._at` does not guard `localtime`
- **Severity:** `nit`
- **File:** `v2/thinkerer/engine/activity.py:144-145, 194`
- `saved_transcripts` checks `p.is_dir()` without `not _is_link(p)` (unlike `drop_transcript` on `extras`), and `_at` calls `time.strftime(..., time.localtime(stamp))` without catching `OverflowError`/`OSError`/`ValueError` as `status._local` does.

### N3. `calibrate.rows` does not check `math.isfinite` on config `estimate`
- **Severity:** `nit`
- **File:** `v2/thinkerer/engine/calibrate.py:53-54`
- `estimate` checks `isinstance(estimate, (int, float)) and not isinstance(estimate, bool)` without `math.isfinite(estimate)` (TOML allows `nan` and `inf`).

### N4. `agy.agy_commands` accepts `bool` as `step_index`
- **Severity:** `nit`
- **File:** `v2/thinkerer/engine/agy.py:463`
- `isinstance(idx, (int, str))` accepts `True`/`False`, which hash equal to `1`/`0` in `by_step`.

### N5. Windows Python path separator differs between `agy._hook_problem` and `agy_gate.py --install`
- **Severity:** `nit`
- **File:** `v2/thinkerer/engine/agy.py:589-590`, `v2/hooks/agy_gate.py:148`
- `agy._hook_problem` passes `claude.hook_python()` (backslashes on Windows) while `agy_gate.py --install` uses `Path(sys.executable).as_posix()` (forward slashes), so the two write different `command` strings for the same interpreter.

---

## What I didn't read

- **Read in full:**
  - `V2-PROMPT.md`, `CLAUDE.md`, `v2\RECIPE.md`, `v2\PLAN.md`, `v2\SPEC.md` (sections 1–5 and 9), `v2\steps\G2-check.md`, `v2\steps\G3-brief.md`, `v2\steps\CATCHES.md`, and `v2\steps\14-report.md` through `30-report.md`.
  - Brief fix `b9be400`, `v2\tests\acceptance\MANIFEST.json`, `v2\tests\acceptance\test_step21.py`, `test_step25.py`, `test_step27.py`, `test_step28.py`, `test_step29.py`, and `test_step30.py`.
  - Every production file added or modified in G3 (`3a20249..HEAD`): all 16 modules in `v2\thinkerer\engine\` (`usage.py`, `quota.py`, `decide.py`, `activity.py`, `wsl.py`, `phases.py`, `queue.py`, `watch.py`, `claude.py`, `agy.py`, `bases.py`, `trigger.py`, `status.py`, `calibrate.py`, `api.py`, `schedule.py`), all 4 hooks in `v2\hooks\` (`gate.py`, `agy_gate.py`, `heartbeat.py`, `statusline.py`), and the full diffs of `v2\thinkerer\store\files.py`, `v2\thinkerer\store\work.py`, `v2\thinkerer\__main__.py`, and `v2\config.default.toml`.
  - Verified all 50 files in `v2\prompts\` match `runner\prompts\` textually (only git CRLF normalization differs), read the G3 diff of `v2\tests\test_files.py` and `v2\tests\test_agy.py:1-100`, and ran the full test suite (`python -m unittest discover -s v2\tests`: 1,389 tests OK, 2 skips).
- **Not read for this check:**
  - The bodies of G3's unit test files (`test_usage.py`, `test_quota.py`, `test_decide.py`, `test_activity.py`, `test_wsl.py`, `test_phases.py`, `test_queue.py`, `test_watch.py`, `test_claude.py`, `test_agy.py:101-852`, `test_bases.py`, `test_trigger.py`, `test_trigger_run.py`, `test_status.py`, `test_calibrate.py`, `test_api.py`, `test_schedule.py`, `test_hooks.py`, `test_main.py`, `test_work.py`), verified by running the suite rather than line-by-line reading.
  - Acceptance test files `test_step14.py`–`test_step20.py`, `test_step22.py`–`test_step24.py`, and `test_step26.py` (previously checked in `e5e807c` and unchanged since `3a20249`).
  - v1's original source and test files outside targeted lookups in `runner\gemini_run.py`, `runner\rules.py`, and `runner\claude_run.py`, and untouched G1/G2 files outside `3a20249..HEAD`.

---

## Answers (Claude Opus, group fix part 1, 2026-12-20)

Scope: M1, M4, M5, M6, M7, S3, S4, S5, S6 and S7's `trigger` half (part 2 has the rest). I checked each case against the
code before fixing it. Every fix has a test that I ran against HEAD's `queue.py`, `trigger.py` and `phases.py` first: all
15 new or changed tests failed there, and they pass with the fix. No acceptance test pins any of the old behaviours,
so none of these had to stop. Files changed: `v2\thinkerer\engine\queue.py`, `trigger.py`, `phases.py`;
`v2\tests\test_queue.py`, `test_trigger.py`, `test_trigger_run.py`, `test_phases.py`.

- **M1: fixed.** Both cases are real: `limit_active` picked the first new build before `--target` and `held_by_you`
  dropped it. `queue.build` now runs `collect`, `order`, `--only`, `--target` (or else `held_by_you`), and only then
  `limit_active`, followed by the players, the quota holds and the skipped checks. When the slots are full, a named
  target still gets no room (E59 holds). Tests: `test_queue.Build.test_do_it_now_on_the_second_new_build_runs_it` and
  `test_a_held_new_build_leaves_the_slot_to_the_next`. Unit test changed: `test_the_slot_rule_comes_before_the_filters`
  is renamed `test_full_slots_keep_a_new_build_out_whatever_the_filters`. Its assertion stays, and it gains a
  target case. `acceptance\test_step21.py` doesn't pin the order, so there is no conflict.
  **Brief change (RECIPE 7.4):** in step 21's `build` bullet, move `limit_active` after "`--target` ... or else
  `held_by_you`". Reason: the slot rule has to choose among builds that may run. Otherwise "Do it now" (Q029) and
  hold.json starve the next new item.
  **Left for the planner:** a new build held by another player's quota (`hold_player_tasks`, which runs after the
  slots) still takes that pass's one new slot. That is only a wait of one pass or a 5-hour window, not a block, so I
  left it as it is.
- **M4: fixed.** Both cases are real. `environment_wait` now walks the checks that apply to this run one at a time.
  It passes `note_environment` the problem found, the check that found it (`check=`) and the checks that passed before
  it (`passed=`). Each entry in `env_checks.json` keeps its own `first` and now also stores the `"check"` that found
  it. A passing check clears only its own entries. A check that finds a new problem drops its own old one, which keeps
  the brief's "a problem that is not the remembered one starts afresh", now per check. A check that didn't run for
  this run (Ubuntu on a Windows run) leaves its entries alone. A direct `note_environment(ctx, None, now)` still
  clears the whole file (`acceptance\test_step27.py` is unchanged and green).
  Tests: `test_trigger.Environment.test_a_run_that_doesnt_check_ubuntu_keeps_its_day` (case 1),
  `test_two_broken_environments_keep_their_own_days` (case 2), and
  `NoteEnvironment.test_a_check_that_passes_clears_only_its_own_problem`.
  Unit test changed: `NoteEnvironment.test_another_problem_starts_its_own_day` pinned "only the problem seen now is
  kept", which was case 2's bug. It now pins that each problem keeps its own day.
  **Brief changes (step 27):** `note_environment` gains the keyword-only `check` and `passed`, and the file becomes
  `{problem: {"first", "alerted", "check"}}`. **Call for the planner:** a flow check in `hooks.env_checks` is named by
  its position ("flow check N"), and returning None counts as passing, which clears its problem. Once G4/G5 add the
  emulator and package-host checks, a check that doesn't apply to a run must not return None for that run, or it
  clears the problem of a run it does apply to (the same bug one level down). That brief should say how a check says
  "not for this run", for example by widening the type or by registering checks per kind of run.
- **M5: fixed.** The case is real. `_execute` now catches an exception from `phase.settle` and keeps the run's own
  record through `_run_record`: the real id, log, usage before and after, cost, model, player and stop, with
  `ok=False`. The record's note is `crashed while settling: <Type>: <message> (traceback: <path>)`, and the traceback
  goes to `logs\<date>\<run id>-settle-crash.txt`. The engine also writes the work's `last_run` and counts the try
  with `runs.try_verdict(False, stop, crashed=True, did_not_start=copy_failed)`.
  **Call:** the crash counts a try whatever stopped the run. That follows SPEC 5.8 ("a crash inside a run is a failed
  record and one try"), the brief, and `store.runs.try_verdict`'s own order (crashed counts). It differs from the
  check's suggestion to count only `finished` runs: a settle bug that recurs after quota stops would otherwise never
  run out of tries. A copy of a shared start that didn't start still keeps the count unchanged (`did_not_start`).
  Test: `test_trigger_run.RunATask.test_a_settle_that_raises_keeps_the_runs_own_record`, which uses a Gemini run, so
  the player is checked too, and a wrap-up stop that still counts.
  Unit test changed: `test_a_run_that_raises_is_a_crash_record_and_a_try` pinned "the run's own record is lost". It
  now makes the phase's prompt raise before any run, keeping its crash-record, traceback and try assertions, and
  checks that no player was called.
  **Brief change (step 28):** "An exception anywhere in it gives `store.runs.crash_record`" becomes "an exception
  before the run's result ...; one in `phase.settle` keeps the run's own record, failed, with the crash in its note,
  and counts a try". This reverses step 28's report call "a crash in `phase.settle` loses the run's own record".
- **M6: fixed.** The case is real: `decide` bypasses the user-active gate under Run now, but `watch_user` didn't.
  `_execute` now computes `quota.run_now_on(state.run_now(ctx), reading, now)` and passes
  `watch_user=not (force or task.keep_going or run_now)`. The shared start's run uses the same closure. Test:
  `test_trigger_run.RunATask.test_the_user_is_not_watched_under_run_now` covers a set end, the reset passed, and no end
  with an active window.
- **M7: fixed.** The case is real: `meta`, which `claude.run` and `agy.run` write into the current file, never held
  `brief`. `phases.build_spec` now adds `meta["brief"]` when `task.data["brief"]` is a non-empty string.
  `_settle_work` still confines the name to `steps\` (`files.safe`). Tests:
  `test_phases.Specs.test_the_brief_a_run_writes_is_in_its_meta`, and
  `test_trigger.Lost.test_a_brief_run_made_by_build_spec_is_settled_when_lost`, which builds the current file from a
  `build_spec` spec the way `claude.run` does and checks that the brief becomes its draft. `test_phases`'s exact-meta
  test is unchanged, since its task names no brief.
  **Brief change (step 20):** `meta` holds `title`, `app`, `work`, `phase`, `step`, `cost_key`, `player`, and `brief`
  when the task names one. Without it, step 27's "a half-written brief turned into its draft" can't happen.
- **S3: fixed.** `load_config` now sets `ctx.config` to the file as read this turn, without the settings
  (`apply_settings` deep-copies, so the settings never leak into it). Test:
  `test_trigger.Settings.test_the_context_sees_the_config_file_of_this_turn`. This reverses step 27's report call
  "leaves `ctx.config` as loaded". The brief's `load_config` line could say so.
- **S4: fixed for Windows' agy.exe.** `find_agy()` is checked only for an agy run on Windows. A run in Ubuntu gets
  only Ubuntu's readiness check. Test: `test_trigger.Environment.test_an_agy_run_in_ubuntu_needs_no_windows_agy`
  (`acceptance\test_step27.py`'s Windows case is unchanged).
  **Not done:** checking for Ubuntu's own `~/.local/bin/agy`. `wsl.CHECK_SCRIPT` doesn't look for it, and that is
  wsl and agy code outside this part. I didn't check what `agy.run` does in Ubuntu when that program is missing
  (whether it counts as a try). It belongs with part 2's agy findings or a later brief.
- **S5: fixed.** The case is real: `state.pin_run_now` existed (step 11) but nothing called it. A new
  `trigger.pin_run_now(p, now)` runs in each turn of `step` before the decision, except in a dry run. It pins a null
  `until` to the active window's reset (`usage.fresh`). `state.pin_run_now` never changes a set end and keeps `at`.
  Tests: `test_trigger_run.WholePass.test_run_now_with_no_end_is_pinned_to_the_window_the_pass_sees` (the dry run
  writes nothing, and a set end is unchanged) and `test_run_now_with_no_window_stays_unpinned`.
- **S6: fixed.** The case is real. `recover_lost_runs` now settles the work together with the new record, then
  removes the file. If the file can't be removed, the next pass finds the record and neither records nor settles
  again. Test: `test_trigger.Lost.test_a_file_that_cannot_be_removed_still_settles_the_work_once`. The order is now
  record, work, file, where the brief listed the file before the work. Nothing reads the file in between, so I
  recorded it here rather than as a brief change.
- **S7 (trigger half): fixed.** `_execute`'s `claude_run` passes `last_activity=lambda: world.last_activity(ctx)`.
  Test: `test_trigger_run.RunATask.test_the_users_activity_comes_from_the_world`. `agy.run`'s half is part 2's.

Gates: `python -m unittest discover -s v2\tests` from the worktree root: `Ran 1404 tests`, `OK (skipped=2)` (the two
symlink skips). This includes `mypy --strict`, the sizes check (`trigger.py` is 1,001 lines) and every acceptance test.
No gate file, acceptance test or manifest was touched.

## Answers (Claude Opus, group fix part 2, 2026-12-20)

Scope: M2, M3, S7's `agy.run` half, S8, S9, S10, S11, S4's Ubuntu half, the hand-offs S1 and S2, and the nits N1–N5;
then, as planner, items A (step 29's acceptance test) and B (the brief). I checked each case against the code first.
Each new or changed test was run against the code before the fix: all 17 failed there (the 18th, part 1's S4 test,
only had its fake Ubuntu given an agy path), and all pass with the fixes. No acceptance test pins any old behaviour I
changed, so nothing had to stop under RECIPE 6.3. Files changed: `v2\thinkerer\engine\agy.py`, `quota.py`, `bases.py`,
`calibrate.py`, `activity.py`, `schedule.py`, `wsl.py`, `trigger.py`; `v2\hooks\agy_gate.py`; `v2\tests\test_agy.py`,
`test_hooks.py`, `test_quota.py`, `test_bases.py`, `test_calibrate.py`, `test_schedule.py`, `test_wsl.py`,
`test_trigger.py`, `test_activity.py`. As planner: `v2\tests\acceptance\test_step29.py` and `v2\steps\G3-brief.md`.

- **M2 (safety): fixed.** The case is real, and v1's `gemini_run._rule_path` has the same line: `Read(/raw_data/**)`
  became `read_file(/raw_data)` in Ubuntu. A rule path with one leading `/` now resolves under the run's folder on both
  sides (in Ubuntu as its `/mnt` path). **Call:** I didn't keep the check's "leave `/mnt/...` and `/tmp` untouched". In
  Claude Code's rule syntax an absolute path is `//path` and `/tmp` means the project's own `tmp` folder, so treating
  `/tmp` as Ubuntu's would be the same bug. Absolute rules come as `//c/...` (`claude.rule_path`) and are unchanged, and
  so is any other `//...` path. Test: `test_agy.Rules.test_a_rule_from_the_projects_top_is_under_its_folder_on_either_side`.
- **M3 (safety): fixed.** The case is real. A new `agy.command_word` puts each word of the hook's command (the Python,
  the script) in double quotes when it holds a space, and `agy_gate.install` does the same (its own copy: the hook
  imports nothing of the engine). Without a space the command stays `<python> <script>` (`acceptance\test_step25.py`
  is unchanged and green). The quoting is checked against agy itself: the release notes inside this PC's `agy.exe` say
  hook commands on Windows "are now passed to `cmd.exe` exactly as written", after a fix for commands with double
  quotes "failing and being silently skipped". So quoting works on the agy installed here. An older agy would skip a
  quoted command, which is why paths without spaces (this PC's) keep the unquoted form. Tests:
  `test_agy.HooksFile.test_a_path_with_spaces_is_quoted_so_the_gate_still_starts` and
  `test_hooks.AgyGate.test_the_installer_quotes_paths_with_spaces_as_the_engine_does`, which copies the hooks to a
  folder with a space. **Not done:** a live run with a spaced path (for the switch's live checks, G14). Also, cmd.exe
  still expands `%` and Ubuntu's shell `$` and backticks inside double quotes, and no path here holds them. After any
  run, the second check (`outside_changes`) still catches a write outside the lists.
- **S7 (agy half): fixed.** `agy.run` takes `last_activity: Callable[[], float | None] | None = None`, used as
  `claude.run` uses its own. Test: `test_agy.Watching.test_the_users_activity_can_be_given`, with
  `activity.last_activity` made to fail if it is called. `trigger` passes `watch_user=False` to agy runs, so I didn't
  pass the closure there: it would never be read.
- **S8: fixed.** The case is real: the reading is taken outside the lock (`agy usage` may take up to a minute), and the
  write didn't look at what was there. Under the lock, a saved `at` in `(at, at + quota.QUOTA_EVERY]` is now kept. A
  saved reading further ahead than that comes from a clock that went back (as `quota._saved_quota` judges it) and is
  replaced, as is a broken one. Test: `test_agy.Good.test_a_newer_saved_reading_is_kept`.
- **S9: fixed.** The case is real: `ntpath.relpath` raises `ValueError` across drives, after `runs.clear_current`. A new
  `agy._shown` names such a file in full. Test: `test_agy.Endings.test_a_change_on_another_drive_is_named_in_full`
  (Windows only, with its reason given; it ran here).
- **S10: fixed.** The case is real in `is_own_window` and `_started` (`float - 10**400` and `float(10**400)` raise),
  and in `bases._time`. `quota._number` now returns a float and treats `OverflowError` as missing. `bases._time` checks
  the range before it makes the float (NaN fails the comparison). `right_now` and `run_now_on` behave as before for
  such a number ("no end", and "off"). Tests: `test_quota.OwnWindows.test_a_whole_number_too_big_for_a_float_is_ignored`,
  `test_quota.QuotaGate.test_a_whole_number_too_big_for_a_float_makes_no_window` and
  `test_bases.Usable.test_a_whole_number_too_big_for_a_float_is_not_a_time`.
- **S11: fixed, not the way the check proposed.** I checked by hand against this PC's Windows PowerShell 5.1 (only
  echoes and `Get-`/`Unregister-ScheduledTask` of a name that doesn't exist; nothing was registered). With
  `-Command -`, `'çı'` arrived as `'├з─▒'`. It also showed a second bug: `-Command -` runs the script line by line, so
  `show`'s first line (`Get-ScheduledTask ... -ErrorAction Stop`) failed, the rest ran, and the exit code was 0. A
  missing task was reported as found, where v1's `-Command <script>` exits 1. `-EncodedCommand` carries the text, but
  PowerShell then writes its errors as CLIXML (`#< CLIXML <Objs ...>`), which `install`, `uninstall` and `start` print.
  So the default `ps` is now `powershell -NoProfile -NonInteractive -Command <schedule.BOOTSTRAP>`, with the script on
  stdin as UTF-8. The bootstrap sets UTF-8 output, reads stdin as UTF-8 through a `StreamReader`, and runs it with
  `Invoke-Expression` plus one added line, `if (-not $?) { exit 1 }`. Checked by hand, it gives v1's exit codes in all
  four cases tried: a failing last statement gives 1, a failure followed by a success gives 0, a `-ErrorAction Stop`
  failure stops the script and gives 1, and a failing `... | Out-Null` gives 1. Text with ç and ı comes back whole,
  and errors come as plain text. (A variant with `$ErrorActionPreference = 'Stop'` was dropped: it would stop the wake
  task's fallback at the `$resume` lines Windows refuses.) `ps` keeps its type, and `acceptance\test_step30.py` is
  unchanged. Unit test changed: `test_schedule.DefaultPs.test_the_script_goes_on_stdin_with_no_window` pinned
  `-Command -`. It is now `test_the_script_goes_on_stdin_as_utf8_and_runs_whole` and pins the bootstrap; its input,
  UTF-8, window and timeout checks stay.
- **S4 (Ubuntu half): fixed.** What happens today when `~/.local/bin/agy` is missing: `wsl.exe` starts, prints its exec
  error on stderr and exits non-zero with nothing on stdout. `agy.run` then ends with `net_stop`'s "error: the run
  never reached Gemini (no internet, or agy couldn't start): <wsl's message>". That is not a try (the same path as the
  fake's `silent_fail` case), and it is safe: nothing of agy runs. But every pass would start Ubuntu again, keep a
  record that blames the internet, and never reach Needs you. Now `wsl.CHECK_SCRIPT` also looks for Ubuntu's own agy,
  and `wsl.check` saves `"agy"` (its path, or "") in `ubuntu.json`, leaving `ready` alone. The environment check gives
  an agy run in Ubuntu a check of its own after Ubuntu's readiness (`"ubuntu agy"`: "agy isn't installed in Ubuntu", a
  new sentence). So the run waits, is not a try, and keeps its own day for the 24-hour alert (part 1's M4 mechanism).
  `agy.run` is unchanged: if the program goes missing between the check and the run, the stop above is still not a
  try. An `ubuntu.json` saved before this change has no `agy`, so such a run waits for the next check, at most 10
  minutes. Tests: `test_wsl.Check.test_ubuntus_own_agy_is_looked_for_and_saved` and
  `test_trigger.Environment.test_an_agy_run_in_ubuntu_needs_ubuntus_agy`. Unit tests changed:
  `test_wsl.Check.test_the_script_goes_in_on_stdin_to_the_distro_and_the_answer_is_saved` (its exact state gains
  `"agy": ""`), and part 1's `test_trigger.Environment.test_an_agy_run_in_ubuntu_needs_no_windows_agy` (its fake Ubuntu
  now has an agy path; its assertions stay).
- **S1: not a problem in G3, because** nothing in G3 changes `task.privacy` for a check, and v1's G032 skip is what
  PLAN keeps until E41 (step 40), whose switch in About is what would set a check permission. A field now would be one
  no G3 line pins (G1/G2: "functions for lines pinned later name only this step's lines"). The same goes for
  `_assign_final_check`'s `"gemini" in builders`: that is v1's G016, and the last group's family (`item.json["family"]`)
  only exists with E40 (step 44), while E53 (step 47) changes the final check's rule. No v2 build runs before the switch
  (G14), so there is no stored format to carry over. **For those briefs:** step 40 keeps the strict app's check
  permission in a field of its own, read only by `_assign_check` and `_assign_final_check`. It never sets
  `task.privacy`, which `gemini_allowed`, `pick` and the deny rules read. Step 44 or 47 picks the final checker from the
  last group's family.
- **S2: not a problem in G3, because** E52 is step 47's. G3 writes v1's `{"at", "by": "skipped", "run"}`
  (`lab.record_checked`) as the brief asks ("v1's words stay"), and nothing in G3 reads a reason from `run`. SPEC 5.11
  puts owed checks in `item.json["owed"]`, not in `checks`, and with no v2 build before the switch there are no skip
  records to migrate when step 47 adds it. A Claude check of a Gemini-written plan waits on Claude's own gates today,
  as every Claude run does (v1). RECIPE 7.5 makes it owed only once E52 exists. **For step 47's brief:** record owed
  checks in `item.json["owed"]`, from both Gemini's spent week (`hold_player_tasks`) and Claude's (the Claude gate under
  `low`), and never infer "owed" from the `run` text.
- **N1: not changed, because** Z11 is the line these tests describe ("a lock file made with exclusive create"), and
  `files.lock` is how Z11's lock is made. Without it they would name no line. `test_features` counts a line wherever it
  is named, and PLAN, not the docstring, says which step owns it.
- **N2: fixed (both halves; two lines each).** `saved_transcripts` skips a folder that is a symlink or junction, so
  `drop_transcript` can't delete through one. `activity._at` shows "-" for a time `time.localtime` refuses, as
  `status._local` does. Tests: `test_activity.Dropping.test_a_run_folder_that_is_a_link_is_not_searched` (with a
  junction here, since this account can't make symlinks) and `test_activity.Broken.test_a_time_that_cant_be_shown_is_a_dash`.
- **N3: fixed (one line).** `calibrate.rows` also needs `math.isfinite(estimate)`. Test:
  `test_calibrate.Rows.test_an_estimate_that_is_not_a_finite_number_is_none`.
- **N4: fixed (one line).** A bool step index is skipped, as a list is. Test:
  `test_agy.Reading.test_a_step_index_that_is_true_is_not_step_1`.
- **N5: not changed, because** the two commands differ in more than slashes. The engine gives `python.exe` beside the
  interpreter (`claude.hook_python`, so a pass started by `pythonw` still gives the hook its stdout) and `python3` in
  Ubuntu. `--install` gives `sys.executable`. cmd.exe takes either slash, so both run. The only effect is that after a
  hand-run `--install`, the next run rewrites the entry once (atomically, under the hooks file's lock). v2 never calls
  `--install`. Since M3, both quote the same way.
- **A (planner): done.** In `acceptance\test_step29.py`, `Files.test_the_hooks_are_v2s_own_and_standalone` keeps the
  `-I` import probe. For `gate.py` and `agy_gate.py` it now also walks `ast.parse` of the file and fails, naming the
  lines, on any `ast.Import` whose name's first part is `thinkerer` or any `ast.ImportFrom` whose module's first part
  is `thinkerer`, anywhere in the file. I checked it on scratch copies of the hooks outside the repository. With a
  function in `gate.py` that does `from thinkerer.store import files`, the probe passed and the new check failed (line
  119). With `import thinkerer.engine.agy` under `if __name__ == "__main__":` in `agy_gate.py`, it failed at line 173.
  The real hooks pass. Only this test changed, and its LF line endings are kept. `MANIFEST.json` is untouched, so
  `test_acceptance_manifest` fails on step 29's hash (now `7a57727c...`) until the conductor reseals it.
- **B (planner): done.** `G3-brief.md` ends with `## Brief fix after the group check (Claude Opus, 2026-12-20)`, one
  line per change: part 1's (step 20's `meta["brief"]`, step 21's `build` order, step 27's `note_environment(check=,
  passed=)` and its `"check"` field, `load_config`, `pin_run_now`, `recover_lost_runs`' order, step 28's crash rule,
  and `watch_user` under Run now), part 2's (M2, M3, S4, S7, S8, S9, S11), and the step 29 test change. CRLF is kept.

**Outside my list:**
- `quota.fresh_quota` can also replace a newer `gemini_usage.json`. It asks agy (up to a minute) outside the lock, then
  writes unconditionally with `at` set to the turn's `now`, so a reading a lane saved meanwhile is overwritten by an
  older one. S8's guard would fit there too. It is step 16's code, so I left it.
- `agy._rule_path` turns Claude Code's home form `Read(~/.ssh/**)` into `<run folder>/~/.ssh` on both sides, so such a
  rule protects nothing in an agy run. `extra_deny` may hold that form (`test_rules` uses it). v1 has the same line.
- `wsl.check` now saves Ubuntu's agy path, but `agy.command` still builds `<home>/.local/bin/agy` itself (the same
  path). Using the saved one would tie the two together.

Gates: `python -m unittest discover -s v2\tests` from the worktree root: `Ran 1419 tests`, `FAILED (failures=1,
skipped=2)`. The one failure is `test_acceptance_manifest.Manifest.test_sealed_files_keep_their_hash` on
`test_step29.py`, as expected until the reseal. The two skips are the symlink skips. This includes `mypy --strict`,
the sizes check (`agy.py` 832 lines, `trigger.py` 1,007) and every other acceptance test. No gate file, manifest, or
acceptance test other than `test_step29.py` was touched.

---

## Fix check (Gemini Neon, 2026-12-21)

Under RECIPE 4.2c, 7.3 and 7.4. Read `v2\RECIPE.md` 7.3–7.4, both answer sections above, the full diffs of `d84a8b2`,
`6e83cbb` and `fcf8398`, `v2\steps\G3-brief.md` ("Brief fix after the group check"), `v2\steps\CATCHES.md`, and the
affected code in `quota.py`, `agy.py`, `agy_gate.py` and `test_step29.py`. Ran `python -m unittest discover -s v2\tests`
(`Ran 1419 tests`, `OK (skipped=2)` — all gates including `mypy --strict`, `test_acceptance_manifest`, `test_privacy`,
`test_sizes` and `test_clocks` green) and tested `schedule.run_powershell`'s UTF-8 bootstrap against Windows PowerShell
5.1 (read-only).

### Musts (7 of 7 accepted)
- **M1 — Accepted.** `queue.build` now applies `--only` and `--target` (or `held_by_you`) before `limit_active`, keeping E59's slot cap when slots are full; both new tests in `test_queue.py` fail without the fix.
- **M2 (`safety`) — Accepted.** Single-leading-slash paths (`Read(/raw_data/**)`) resolve under `cwd` on both sides (`/mnt/...` in Ubuntu), and the new test fails without the fix. **Ruling on departure:** agree with not exempting `/tmp` or `/mnt/...` — in Claude Code's rule syntax a single leading `/` is always project-relative and `//` is absolute, so leaving `/tmp` alone would keep the same bug for a project's own `tmp/`. (Minor note: non-drive `//...` like `Read(//etc/...)` currently keeps two slashes in Ubuntu instead of `/etc/...`; tidy alongside the `~` fix below.)
- **M3 (`safety`) — Accepted.** `agy.command_word` and `agy_gate._word` double-quote any command word containing whitespace while leaving space-free commands unquoted; both tests in `test_agy.py` and `test_hooks.py` fail without the fix.
- **M4 — Accepted.** `note_environment` keeps per-problem entries with their `"check"` owner and `environment_wait` clears only checks that actually ran and passed (direct `note_environment(ctx, None, now)` still clears all); all three new tests in `test_trigger.py` fail without the fix.
- **M5 — Accepted.** `_execute` catches exceptions from `phase.settle`, saves `logs\<date>\<run id>-settle-crash.txt`, preserves `result`'s real record/usage/cost/player/log via `_run_record` with `ok=False`, updates `last_run`, and the Gemini test fails without the fix. **Ruling on departure:** agree with counting a try on a settle crash even after a quota/wrap-up stop — it matches SPEC 5.8, `runs.try_verdict`'s precedence (`crashed` before `stop`), and prevents a recurring settle bug on wrapped-up runs from looping forever.
- **M6 — Accepted.** `_execute` computes `quota.run_now_on(...)` and passes `watch_user=not (force or task.keep_going or run_now)` (covering shared starts too); `test_the_user_is_not_watched_under_run_now` fails without the fix.
- **M7 — Accepted.** `phases.build_spec` copies a non-empty string `task.data["brief"]` into `spec.meta["brief"]`; both unit and end-to-end recovery tests fail without the fix.

### Shoulds (11 of 11 accepted)
- **S1 — Accepted (hand-off to steps 40, 44, 47).** Keeping G032/G016 in G3 matches `PLAN.md`, and the hand-off notes pin the guardrails (step 40 adds a dedicated check-permission field without mutating `task.privacy`; steps 44/47 pick the final checker from `item.json["family"]`).
- **S2 — Accepted (hand-off to step 47).** Deferring E52 matches `PLAN.md` and SPEC 5.11, and the hand-off note pins recording owed checks in `item.json["owed"]` for both families' spent weeks without parsing `"run"`.
- **S3 — Accepted.** `trigger.load_config` refreshes `ctx.config` to the raw config (without settings), verified by test.
- **S4 — Accepted.** Windows `find_agy()` runs only for non-Ubuntu agy runs; `wsl.CHECK_SCRIPT`/`wsl.check` probe and save `"agy"` in `ubuntu.json` (without changing `ready`), and `_environment` runs `"ubuntu agy"` (`"agy isn't installed in Ubuntu"`) for Ubuntu agy runs, all with tests.
- **S5 — Accepted.** `trigger.pin_run_now` runs each turn before `decide` (outside dry runs) and pins `until=None` to the active window's reset, with tests.
- **S6 — Accepted.** `recover_lost_runs` records and settles work before unlinking the current file, so a failed unlink settles once and doesn't lose work settlement on retry, with test.
- **S7 — Accepted.** `trigger._execute` passes `last_activity=lambda: world.last_activity(ctx)` to `claude_run`, and `agy.run` accepts `last_activity` (leaving `trigger`'s `watch_user=False` agy call clean), both with tests.
- **S8 — Accepted.** `agy._save_reading` checks saved `at` under `ctx.lock("gemini-usage")` and keeps a reading up to `QUOTA_EVERY` seconds newer, with test.
- **S9 — Accepted.** `agy._shown` falls back to the full path on `ValueError` from cross-drive `os.path.relpath`, with a Windows test carrying a skip reason.
- **S10 — Accepted.** `quota._number` catches `OverflowError` and `bases._time` range-checks before `float(...)`, both with `10**400` tests.
- **S11 — Accepted. Ruling on departure:** agree with `-Command <schedule.BOOTSTRAP>` reading UTF-8 stdin over `-EncodedCommand`. Tested by hand against this PC's Windows PowerShell 5.1: Turkish UTF-8 round-trips intact, `-ErrorAction Stop` halts and exits 1 with plain-text stderr (no CLIXML), and failing last statements exit 1 (also fixing `-Command -`'s line-by-line exit-code bug).

### Nits (5 of 5 accepted)
- **N1 — Accepted** (not changed; rationale is fine for a nit).
- **N2 — Accepted** (both symlink/junction skip in `saved_transcripts` and `localtime` guard in `_at` fixed, with tests).
- **N3 — Accepted** (`math.isfinite` added in `calibrate.rows`, with test).
- **N4 — Accepted** (`bool` excluded from `agy_commands` `step_index`, with test).
- **N5 — Accepted** (not changed; rationale is fine for a nit, and quoting now agrees under M3).

### Second brief fix (`6e83cbb`)
- **Step 29 acceptance test (`v2\tests\acceptance\test_step29.py`) — Accepted.** Keeps the `-I` import probe and adds an `ast.walk(ast.parse(...))` check over `gate.py` and `agy_gate.py` that fails on any `import thinkerer...` or `from thinkerer... import` anywhere in the file (including inside functions or `if __name__ == "__main__":`); passes on the real gates and the resealed `MANIFEST.json` (`test_step29.py` hash only changed).
- **`G3-brief.md` ("Brief fix after the group check") — Accepted.** Accurately records every brief-level change from parts 1 and 2 and the step 29 acceptance-test tightening.

### Fixer's two new findings (`CATCHES.md` lines 58–59)
- **`quota.fresh_quota` can overwrite a newer saved `gemini_usage.json` (`v2/thinkerer/engine/quota.py:470-491`) — `should`; fix now, before G4.** Same concurrent two-lane race as S8 (not data loss or security/privacy). Owned by G3 step 16 (no later step owns `quota.fresh_quota`), and G4 step 32 immediately adds the concurrent reply lane that can hit it; applying S8's lock-side `at < saved_at <= at + QUOTA_EVERY` guard fits cleanly into the same pre-G4 fix commit as the safety finding below.
- **Home deny rule (`Read(~/.ssh/**)`) becomes `<run folder>/~/.ssh` in agy runs (`v2/thinkerer/engine/agy.py:110-132`) — `must` (`safety`); fix now, before G4.** A deny rule in `extra_deny` silently fails to protect the user's home path in agy runs on both Windows and Ubuntu (same `safety` class as M2). Owned by G3 steps 23/25 (G5 step 39 only emits Claude-style deny rules and relies on `agy._rule_path` to translate them). When fixing: expand `~` / `~/...` against an injectable `home` on Windows (keeping tests off real `Path.home()`) and Ubuntu's home (and Windows' `/mnt/...` home where applicable) in Ubuntu, and strip the extra leading `/` on non-drive `//path` (`p[1:]` in Ubuntu, e.g. `//etc/...` -> `/etc/...`).
- *(Third "Outside my list" note on `agy.command` building `<home>/.local/bin/agy` directly rather than reading `ubuntu.json["agy"]`: fine as-is, no action needed.)*

---

## Answers to the fixer's two findings (Claude Opus 5.6, 2026-12-25)

Both are fixed as ruled above, in commit `b688bcc`, each with tests that failed first.

- **Home deny rules (must, `safety`): fixed.** `agy._rule_path` is now `_rule_paths`, since one rule can become two.
  `~` and `~/...` become the user's home on Windows; in Ubuntu they become Ubuntu's home and the Windows one as `/mnt/...`.
  `home` is a parameter of `run`, `run_settings` and `translate_deny`, so no test reads the real one. `//etc/...` loses
  its extra slash in Ubuntu.
  - **A departure:** when Ubuntu's home isn't known, a run with a home rule is refused ("the run never reached Gemini: a
    deny rule names the home folder, and Ubuntu's isn't known"). Leaving the rule out would have been quiet.
  - **Added:** a rule with a wildcard was passed on before its starting point was worked out, so `Read(/raw_data/*.csv)`
    protected nothing either. It keeps its starting point now; `**/*.env` stays as it is.
  - **Not known:** whether agy honours a wildcard in `read_file(...)` at all. v1 never tried it. Real check R1 does
    (RECIPE 19.1).
- **`quota.fresh_quota` (should): fixed** with S8's guard, inside the lock. This lane still gets its own reading; only the
  file keeps the newer one.

Tests: `test_agy.py` (`Rules`, three new; `Good.test_a_home_rule_reaches_agy_as_the_home_folder`) and
`test_quota.py` (`SavedQuota.test_a_newer_reading_saved_meanwhile_is_kept`). The full suite: 1,424 ran, 2 skipped (the
symlink skips), all green. No gate file, manifest or acceptance test was touched.

---

## Fix check of `b688bcc` (Gemini Neon, 2026-12-25)

Under RECIPE 7.3. Checked the full diff of `b688bcc` (`v2\thinkerer\engine\agy.py`, `quota.py`, `v2\tests\test_agy.py`,
`test_quota.py`), `v2\steps\CATCHES.md`, and ran `python -m unittest discover -s v2\tests` (1,424 tests OK, 2 symlink
skips; no gate file, manifest or acceptance test touched).

- **Home deny rules (`must`, `safety`) — Accepted.** `agy._rule_paths` expands `~` and `~/...` against an injectable
  `home` (default `Path.home()`) on Windows and against both `ubuntu_home` and the `/mnt/...` Windows home in Ubuntu;
  non-drive `//path` (`Read(//etc/ssl/**)`, `Read(//etc/*.conf)`) drops its extra leading slash in Ubuntu; `home` is
  plumbed through `run`, `run_settings` and `translate_deny` so tests never touch the real home.
  - **Ruling on departure (refusing an Ubuntu run with a home rule when Ubuntu's home isn't known) — Accepted.** Failing
    closed before `claim_run` (returning `UNREACHED`, leaving nothing on disk, counting no try) is strictly safer than
    silently dropping the Ubuntu half of `Read(~/.ssh/**)` (RECIPE 7.4). *(Minor non-blocking note: `_rule_paths` checks
    `not ubuntu_home or not ubuntu_home.startswith("/")`; `wsl.status` always stores a string, though guarding
    `not isinstance(ubuntu_home, str)` would also harden against a corrupted non-string `"home"` in `ubuntu.json`.)*
  - **Ruling on added wildcard fix — Accepted.** Previously `_rule_path` returned any pattern containing `*` or `?` raw
    before expanding `~`, drives, `./` or `/`, so `Read(/raw/*.csv)`, `Read(./raw/a?.csv)`, `Read(C:/x/*.mat)`,
    `Read(~/keys/*.pem)` and `Read(//etc/*.conf)` all lost their starting point in agy runs. `_rule_paths` and `_under`
    now resolve the base without calling `.resolve()` on the wildcard tail while leaving unanchored patterns (`**/*.env`)
    intact. Verifying whether agy itself honours wildcards inside `read_file(...)` belongs in real check R1 (RECIPE 19.1).
- **`quota.fresh_quota` (`should`) — Accepted.** Reads existing `gemini_usage.json` under `gemini-usage.lock` and skips
  overwriting when `now < held_at <= now + QUOTA_EVERY`, while still returning this lane's own reading; the new test
  covers `+5`, `+QUOTA_EVERY`, `+QUOTA_EVERY + 1` (clock back) and `-5`.

### Claude's answer (2026-12-25)

Both rulings are taken. The note on `_rule_paths` (a home in `ubuntu.json` that isn't text) goes to step 33, which changes
`agy.py` and `wsl.py` anyway: today it stops the run with an error, so nothing is left unprotected. G3 is closed.
