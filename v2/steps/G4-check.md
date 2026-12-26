# Group check of G4: stages, Needs you, replies, Do it now and notifications (steps 31–34, plus R1)

Checked by **Gemini Neon** (2026-12-25) under E38, `v2\RECIPE.md` (version 1.3) sections 4.2a, 7, 8, 10 and 19.

- **Scope:** `v2\RECIPE.md` (4.2a, 7, 8, 10, 19), `v2\steps\G4-brief.md` (including "Calls made in this brief", "Checked by Gemini", and "Reviewed by Claude"), `v2\steps\31-report.md` through `34-report.md` (builders' calls and doubts read first), `v2\steps\CATCHES.md`, `v2\steps\PROCESS.md`, `v2\SPEC.md` (5.1–5.10), `checks\FINDINGS.md` (§3, §8, §14), `v2\checks\real_check.py` (read in full, not run), and `git diff 3d825e1 HEAD -- v2` (all 41 changed files: every new/modified production module, `v2\prompts\reply.md`, all 4 G4 acceptance test files, and all 6 new/4 modified unit test files). Ran `python -m unittest discover -s v2\tests` (1,619 tests OK, 2 symlink skips; `mypy --strict`, sizes, privacy, features, clocks, reports and manifest gates all green), plus a throwaway Python verification script in a temp folder reproducing every concrete case below.
- **Summary:** **8 must (2 `safety`)**, **10 should**, **5 nit**. No code, test, manifest, brief or log file was changed.

### Per-step breakdown (for X1, RECIPE 19.4)

| Step | Builder effort | Must | Should | Nit | Notes |
|---|---|---:|---:|---:|---|
| 31 (Stages, Needs you) | medium | 0 | 1 (`S1`) | 1 (`N3`) | Clean; only `__main__` Z16 crash wrapping on `registry.hooks()` |
| 32 (Replies, rules, guard) | high | 5 (`M1`–`M5`; 2 `safety`) | 3 (`S2`–`S4`) | 3 (`N1`, `N2`, `N5`) | Largest/hardest step: rule globs/links, concurrency, crash recovery, test gaps |
| 33 (Do it now, Resume, activity, E67) | medium | 1 (`M6`) | 3 (`S5`–`S7`) | 0 | Tightest estimate (10% across 10 modules); `M6` and `S5` were flagged by builder/conductor |
| 34 (Notifications) | high | 0 | 2 (`S8`, `S9`) | 1 (`N4`) | Clean; both `S8` and `S9` were flagged by builder |
| R1 (`checks\real_check.py`) | conductor | 1 (`M8`) | 1 (`S10`) | 0 | Never run yet; 4 checks can print `ok` when the rule they test is broken |
| 25 (G3, exposed by R1) | G3 (Sonnet) | 1 (`M7`) | 0 | 0 | `agy.workspace_problem` breaks on spaced paths (blocks R1 Check 4) |

---

### Rulings on doubts in reports 31–34 and points left for the group check

- **Step 31 doubts (`31-report.md`):**
  - *`STATUS.md` won't show `N008` (`data_in_copy`) once step 45 fills `copy_data`, because `status.problems` doesn't list it and `status_lines` excludes `needs`:* **Accepted as hand-off for step 45's brief** (either keep `data_in_copy` in `needs.status_lines` alongside `needs:broken-*` or add it to `status.problems`, not both).
  - *`registry.hooks()` is called before `trigger.main` (`__main__.py:172`), so a broken flow import skips Z16's `STATUS.md` crash notice:* **Should** (**S1**). Wrap `registry.hooks()` in `try ... except Exception as err: return trigger.crashed(ctx, err)` just as `--only reply` already does on lines 168–171, while keeping `flows()` raising in tests.

- **Step 32 mid-group safety fixes (RECIPE 19.2) and points left for the group check (`32-report.md`, `G4-brief.md`):**
  - *`rules.data_patterns` (`_reaching`) matching absolute and `~/` rules with `*`, `?`, `**`:* **Good direction, incomplete — Must (`safety`) (`M1`, `M2`)** because `..`, `[...]`, `{...}`, symlinked `project_path`, and `//` in `pattern_rules` still bypass it.
  - *`rules.project_deny` reading `.claude\settings.local.json`:* **Accepted** (both strict and lenient modes work and are tested).
  - *`rules.reply_reads` adding `/**` to rules that don't end in `/**`:* **Accepted** (safe and tested).
  - *`lanes._state` treating PID-less entries after `GUARD_GRACE` as `"waiting"` instead of `"gone"`, and `trigger.step` refreshing `now = ctx.clock()` after upkeep:* **Incomplete — Must (`M4`, `M5`)**. A PID-less entry with `now - at < 0` (sent while `queue.collect` runs) still becomes `"waiting"` instead of `"pending"`, letting a main pass start work too early (**M4**); and an entry whose reply process crashed or was killed *after* `lanes.take` (`pid` dead) is still `"gone"`, leaving the message unanswered forever (**M5**).
  - *Work item's absolute `never_read` in `reply_reads`:* **Incomplete — Must (`safety`) (`M2`)**: `pattern_rules` strips `//` from `//c/...`, and external `~`/absolute `never_read` entries in `work\*\rules.json` are never added to `out`.
  - *For the group check — absolute rule with `[...]`, `{...}` or `..` in its folder names:* **Must (`safety`) (`M1`)**. Fails both in folder names and inside the project path, and breaks `is_data` / `holds_data` on strict copies as well.
  - *Accepted as-is (step 32 doubts):* (a) Strict app with no deny/`never_read` rules giving reply its copy (strict keeps an app from Gemini, not Claude: SPEC 5.5/5.6) — **Accepted**. (b) One reply to several messages having one `Outcome` (guarded by prompt) — **Accepted**, noting that prompt injection in a read file remains a residual risk accepted by the user's 2026-12-25 call on `Do it now: yes`. (c) Real Claude enforcement of `--restricted` and anchored rules across `Read`/`Glob`/`Grep` — **Deferred to R1 Check 6** (tightened by **M8**). (d) `copy_data` BOM + work `never_read` — **Accepted for G12's brief** (`copy_data` kept its own behaviour per G4-brief). (e) Failed probe judging old reading — **Accepted** (one-probe cap per brief). (f) `wish` writing a file then raising leaving partial state — **Nit / hand-off for step 71** (**N5**).

- **Step 33 doubts and points left for the group check (`33-report.md`, `G4-brief.md`):**
  - *Reply starting only tasks its own messages queued (`do_now(only=...)`), stricter than brief's fallback:* **Accepted** (matches user's 2026-12-25 decision).
  - *Forced pass skipping weekly pace line (not wrap-up or ceiling):* **Accepted** (matches SPEC 5.6, v1 button, and user's 2026-12-25 answer).
  - *For the group check — `do_now` writing `"Doing it now, as you asked."` though the forced pass can still skip:* **Must (`M6`)** (also misses `world.online()`).
  - *For the group check — `runs.latest_model_id` not separating Windows from Ubuntu:* **Should (`S5`)**.
  - *Button fallback showing which task it will start (step 70) and idea targets in `activity`/`do_now` (G5):* **Accepted as hand-offs** to G5 and step 70 briefs.
  - *`PROCESS.md` modified in worktree:* **Not a defect** (conductor's process log).

- **Step 34 mid-group safety fix and points left for the group check (`34-report.md`, `G4-brief.md`):**
  - *`needs.NOTICES` replacing `alert`, `start_failed`, `failed_twice` text/title in toasts with fixed generic sentences:* **Accepted** (prevents strict app file names in crash/alert/task keys from leaking into Windows notification history; see **N4** hand-off for proposals on strict apps in G5).
  - *For the group check — many waiting items shown one by one while the pass holds its lock; should a check stop after the first one that fails?:* **Should (`S8`)**. **Yes:** stop the loop after the first `send` that returns `False` or raises (still skipping and continuing on a bad `link` `ValueError` from `page_url`), **and** call `check_notifications` in `trigger.run` *after* releasing `pass.lock` so a hanging PowerShell never holds the pass lock.
  - *For the group check — a transiently broken flow dropping its keys, and two concurrent checks with different lists showing one twice:* **Should (`S9`)**. Both are real and straightforward to fix in `notify.check`.
  - *Same key `reply:app:<name>:reply_asks` requiring step 70 web actions to call `check_notifications`:* **Accepted for step 70's brief**.

---

## Must findings

### M1. `rules.data_patterns`, `_reaching` and `_glob` fail on `..`, `[...]` and `{...}`, dropping deny rules and letting strict data copies through
- **Severity:** `must` (`safety`)
- **Step:** 32
- **File:** `v2/thinkerer/flows/rules.py:55-79, 84-122, 139-156`
- **Concrete cases (verified in Python):**
  1. `..` in an absolute rule: `rules.data_patterns(["Read(//c/Projects/other/../demo/raw/**)"], r"C:\Projects\demo")` returns **`[]`** because `_reaching` keeps `".."` literally (`parts = [x for x in rest.split("/") if x not in ("", ".")]`). The rule is neither anchored to `copies\demo` / `work\*` nor checked by `holds_data`.
  2. `..` inside the project path: `rules.data_patterns(["Read(C:/Projects/demo/sub/../raw/**)"], r"C:\Projects\demo")` returns `['/sub/../raw/**']`, and `rules.is_data("raw/a.mat", ['/sub/../raw/**'])` returns **`False`** — so `holds_data` passes a strict copy containing `raw/a.mat` and hands it to the reply. The same fails for `Read(/sub/../raw/**)` and `Read(~/a/../Projects/demo/raw/**)`.
  3. `..` in `project_path`: `rules.data_patterns(["Read(//c/Projects/demo/raw/**)"], r"C:\Projects\a\..\demo")` returns **`[]`**.
  4. `[...]` character class: `rules.data_patterns(["Read(//c/Projects/[Dd]emo/raw/**)"], r"C:\Projects\demo")` returns **`[]`**, and `rules.is_data("data_1.csv", ["data_[0-9].csv"])` returns **`False`** because `_glob` escapes `[` and `]` via `re.escape`.
  5. `{...}` brace expansion: `rules.data_patterns(["Read(//c/Projects/{demo,other}/raw/**)"], r"C:\Projects\demo")` returns **`[]`**, and `rules.is_data("a.mat", ["**/*.{mat,gcf}"])` returns **`False`** because `_glob` escapes `{`, `,`, `}`.
  *(Note on external behaviour: `git`'s `gitignore` pattern format uses `fnmatch(3)`, which supports `[...]` character classes; no official Claude Code primary doc page was quoted here for `{...}` expansion or `..` collapsing inside Claude Code's own matcher, so failing closed — expanding `{...}` and normalizing `..` — is the safe choice under RECIPE 7.4.)*
- **What to fix:** Collapse `..` segments in `project_path` and in rule paths before matching (including relative rules like `../demo/raw/**` resolved against `project_path` when given; if `..` follows a wildcard segment such as `*/..`, treat it conservatively so it cannot silently drop a match). Support `[...]` character classes (including `[!...]` / `[^...]`) in `_glob` and expand `{a,b}` brace groups (handling nested braces or failing closed on unparseable patterns). Add tests covering all five cases in `test_reply.py` (both `data_patterns`/`anchored` and `holds_data`/`reply_reads`).

### M2. `rules.pattern_rules` and `rules.reply_reads` drop or mangle `//` and external `~`/absolute `never_read` rules, ignore symlinked `project_path`, and leave symlinks/junctions inside `projects\<app>\` unguarded
- **Severity:** `must` (`safety`)
- **Step:** 32
- **File:** `v2/thinkerer/flows/rules.py:25-37, 251-258, 322-377`
- **Concrete cases (verified in Python on Windows with `_winapi.CreateJunction`):**
  1. **`//` in `never_read` (`rules.py:29-30`):** `rules.pattern_rules(["//c/Projects/demo/priv/**"])` runs `while p.startswith(("./", "/")):` and strips **both** leading slashes, returning `["Read(c/Projects/demo/priv/**)"]`. `data_patterns(..., r"C:\Projects\demo")` then treats it as relative and returns `["/c/Projects/demo/priv/**"]`, so `copies\demo\priv\**` is never protected and `holds_data` misses `priv/secret.txt`.
  2. **External `~`/absolute `never_read` in `work\*\rules.json` (`rules.py:362-368`):** A work item's `rules.json` has `{"rules": {"never_read": ["~/.ssh/**"]}}` (or `"C:/Other/**"`). `reply_reads` anchors `data_patterns(pattern_rules(work.never_read), path)` (which is `[]`) and builds `out = list(deny)` without `pattern_rules(work.never_read)` — so `~/.ssh/**` is dropped from `spec.deny` completely (whereas `.claude_audits\config.json`'s `never_read` stays in `deny`).
  3. **Symlinked/junctioned `project_path` (`rules.py:90, 338-348`):** `projects.toml` sets `path = "<link_proj>"` (a junction to `<real_proj>`) with `privacy = "strict"`, and `<real_proj>\.claude\settings.json` denies `Read(<real_proj>/secret/**)`. Because `data_patterns` matches only the unresolved `path` string, `reply_reads` neither anchors `secret/**` to `copies\demo` nor withholds `copies\demo` even though `copies\demo\secret\a.mat` exists.
  4. **Junction inside `projects\<app>\` (`rules.py:254, 343, 371-376`):** `projects\demo\` is in `spec.add_dirs`, but `reply_reads` never checks `_is_link(records)` and only checks links at `work\` and `work\<id>\` when `strict` is True (and `holds_data` only on `work\requests`, `work\<id>\repo`, `work\<id>\app`). A junction `projects\demo\attachments\link -> <outside_secret>` on a strict app (verified: `records` stays in `add_dirs` and `attachments\link` is not in `spec.deny`), or a junction `projects\demo\work\w1\repo` on a non-strict app, is left open to Claude's `Read`/`Glob`/`Grep`. Also `work_rules` (`rules.py:254`) uses `e.is_dir()` (`follow_symlinks=True`), reading `rules.json` through a junction or silently skipping a broken link.
- **What to fix:** (1) In `pattern_rules`, preserve `//` (only strip a single leading `/` or `./`). (2) In `reply_reads`, keep `pattern_rules(list(work.never_read))` in `out` alongside `deny`. (3) In `reply_reads`, run `data_patterns` against both `path` and `str(Path(path).resolve())` when they differ. (4) Never include `records` in `add_dirs` if `_is_link(records)` (deny it instead, as with `copy`); walk `records` (skipping `.git`) or check links inside `records` and deny any symlink/junction found under `projects\<app>\` for **all** apps (not only strict `work\*`), and use `follow_symlinks=False` in `work_rules`. Add tests for all four cases.

### M3. A failed reply's note does not stop `unanswered()` from re-answering the failed message when a later message arrives
- **Severity:** `must`
- **Step:** 32
- **File:** `v2/thinkerer/flows/reply.py:123-135, 310-313`
- **Concrete case (verified in Python):** User sends Message 1 (`seq=1`). Its reply fails (malformed `reply.md`, crash, or wrap-up), and `_fail` appends `{"seq": 2, "who": "app", "kind": "note", "in_reply_to": 1, "text": reply.FAILED}`. Later, user sends Message 2 (`seq=3`). `reply.unanswered(talk)` ignores `who == "app"` and `kind == "note"`, so `last` stays `0` and `answered` stays `set()`, returning **`[1, 3]`**. Reply 2 then gives Message 1 a second try (violating SPEC 5.6: "A reply runs at most once per user message") and can act on Message 1's queued action (e.g. `take_out` or `do_now`) even if Message 1 is hours old.
- **What to fix:** Tag failed-reply notes (e.g., `"failed_reply": True` in `_fail`'s entry, and also recognize `entry.get("who") == "app" and entry.get("text") == FAILED` for existing entries) and exclude their `in_reply_to` message `seq` (or advance `last` across failed-reply notes) in `unanswered()`. Add a test sending a second message after a failed reply and asserting only `[3]` is passed to `spec` and `settle`.

### M4. `lanes._state` treats a freshly sent PID-less message (`at` slightly after the pass's `now`) as `"waiting"` instead of `"pending"`, letting a concurrent main pass start a plain question's work too early
- **Severity:** `must`
- **Step:** 32
- **File:** `v2/thinkerer/engine/lanes.py:114-123`, `v2/thinkerer/engine/trigger.py:862-863`
- **Concrete case (verified in Python):** Main pass refreshes `now = ctx.clock()` (`101.0`) after upkeep and begins `plan(...)` → `queue.collect(...)` (which reads every flow from disk). At `101.1`, while `collect` runs, the user sends a plain question via `reply.send` (`CHANGE.md` written and `lanes.mark(ctx, DEMO, 1, 101.1, task=TASK)` with `pid=None`). At `101.2`, `queue.build` calls `lanes.leave_for_next(ctx, tasks, now=101.0)`. `age = 101.0 - 101.1 = -0.1`. Because line 121 checks `0 <= age < GUARD_GRACE` (unlike line 122, which allows `-AHEAD <= age < PENDING_STALE`), `_state` returns **`"waiting"`** instead of `"pending"`, `busy()` returns `{}`, and the main pass starts the plain question's `project_change` task immediately.
- **What to fix:** Use `-AHEAD <= age < GUARD_GRACE` on line 121 (matching line 122 so a message arriving during `queue.collect` or with minor clock skew is guarded, while a corrupted far-future timestamp `age < -AHEAD` still becomes `"waiting"` and cannot hold work forever). Update `test_lanes.py:114` (`NOW + 5` → `NOW + lanes.AHEAD + 5`) and add a test where a message is marked during `source.tasks()` at `NOW + 1`.

### M5. A reply process killed or crashed after `lanes.take` leaves the message unanswered forever (with no note), a failed `send` can wipe a concurrent reply's `asks`, and `lanes.mark` inherits `tasks` from dead entries
- **Severity:** `must`
- **Step:** 32
- **File:** `v2/thinkerer/engine/lanes.py:114-123, 155-163`, `v2/thinkerer/flows/reply.py:163-171`
- **Concrete cases:**
  1. **Crash/kill after `take`:** Process P1 calls `lanes.take(ctx, DEMO, P1)` (`pid=P1, waits=None, asks=None`) and is killed (Order 66 / power cut / crash) while waiting on `reply.lock`, probing, running Claude, or between `claude.run` and `settle`. Once P1 is dead, `_state` (`lanes.py:122`) returns `None` ("gone"). `next_waiting` skips it, the next write drops it, and even if `current_reply.json` existed, `recover_lost_runs` only appends a `LOST` run record — nothing restarts the reply or writes a note to the timeline, so the user's message stays unanswered forever.
  2. **Failed `send` wipes a concurrent reply's `asks` (`reply.py:163-171`):** Reply 1 is running (`seq=1, pid=P1`). `reply.send` for Message 2 reads `before = lanes.entries(ctx).get(owner.key)` *outside* `ctx.lock("replies")` (`asks=None`), then calls `lanes.mark(..., 2)`. Before `wish(act)` raises `OSError`, Reply 1 finishes with `Outcome: question` and calls `lanes.release(..., 1, asks="Which colour?")` (ignored because `entry["seq"] == 2`). `wish(act)` raises, `put_back` restores `before` (`asks=None`), P1 exits, and Reply 1's `asks` disappears from Needs you while its unclear wish is no longer guarded.
  3. **Stale `tasks` from a dead entry (verified in Python):** `lanes.mark` reads `found[owner.key]["tasks"]` before filtering out gone entries (`_state == None`). If `app:demo` had a dead entry with `tasks=[T1]`, sending a new plain message (`task=None`) copies `T1` into the new entry and holds `T1` back (and indefinitely if the reply asks a question).
- **What to fix:** (1) Don't drop a taken entry with a dead PID silently: when a reply dies before settling (a lost run is not a try: SPEC 5.8 / RECIPE 4.4), either treat a dead-PID entry as `"waiting"` with a recovery counter capped at 1 (after which it writes `FAILED` and drops the entry so a crashing binary can never loop), or recover dead-PID entries in `_recover_both_lanes` / `next_waiting` (checking `unanswered` first, retrying once, and noting `FAILED` if a second crash occurs). (2) Have `lanes.mark` return the previous entry atomically under `ctx.lock("replies")`, and only copy `tasks` when `_state(prev, now) is not None`; on `send` rollback, if the timeline already has a `reply` with `in_reply_to == before["seq"]` and `outcome == "question"`, restore `asks` instead of `before`'s stale `pid`. Add tests for all three cases.

### M6. `reply.do_now` writes `"Doing it now, as you asked."` without checking `decide` or connectivity, so it lies when the forced pass immediately skips
- **Severity:** `must`
- **Step:** 33
- **File:** `v2/thinkerer/flows/reply.py:260-292`
- **Concrete case:** 5-hour usage is 84% (task costs 5%, over the 85% wrap-up point), or 5-hour usage is 86%, or 7-day usage is at the 98% ceiling, or < 12 minutes remain before reset, or no 5-hour window is active, or the PC is offline. Calling `reply.do_now(...)` finds the task in `api.queue`, starts a forced pass, and writes `"Doing it now, as you asked."` into the conversation. The forced pass then immediately skips (`decide` or `world.online()`), and nothing in the conversation ever says it did not run. (Flagged in `33-report.md` and `G4-brief.md`.)
- **What to fix:** Before calling `api.start_task`, check `world.online()` (raising `NotNow` when offline) and evaluate `decide.decide_with_players` on a `Snapshot` with `tasks=[found]` and `force=True` (using `trigger.load_config(ctx, now)`, `usage.load(ctx.state)`, `world.last_activity(ctx)`, and `state.meta(ctx)`). If `d.action == "skip"`, raise `NotNow` with a plain sentence stating why (allowing `d.action in ("run", "probe")` so a stale reading or user-active window still starts the forced pass, which probes first, and allowing Gemini/other-player tasks without a Claude window). Add tests for offline, wrap-up, headroom, ceiling, 12-minute reset, no-window, and a Gemini task.

### M7. `agy.workspace_problem` splits `workspaceDirs=[...]` on whitespace, killing every `agy` run in a spaced path (blocking R1 Check 4)
- **Severity:** `must`
- **Step:** 25 (G3; exposed by R1 Check 4)
- **File:** `v2/thinkerer/engine/agy.py:45, 296-306` (hit by `v2/checks/real_check.py:255, 446`)
- **Concrete case (verified in Python):** `checks\FINDINGS.md:508` records: *"agy's log line `workspaceDirs=[...]` names the folder it was started in"*. `real_check.py` creates `~\thinkerer check <hex>\runs\gemini windows` (spaces in the path on purpose to test quoted hooks). Calling `agy.workspace_problem('workspaceDirs=[C:\\Home\\thinkerer check 1234\\runs\\gemini windows]', spec)` runs `m.group(1).split()`, splitting the single path into five tokens and returning **`"agy took C:\\Home\\thinkerer as its workspace"`**, causing `agy.run` to kill the run as `NO_SANDBOX`. The same kills any real project whose path contains a space (RECIPE 8.7).
- **What to fix:** Do not split `m.group(1)` blindly on whitespace. When `len(expected) == 1`, compare `m.group(1).strip()` whole against `expected[0]` via `_same_dir`; for multiple directories, parse entries by matching expected paths or splitting only at path roots (e.g., `(?=\s+(?:[A-Za-z]:[/\\]|/))`, verifying every extracted path matches `expected`). Add tests in `test_agy.py` with spaces in `spec.cwd` and `spec.add_dirs` on both Windows and Ubuntu before running R1.

### M8. Four checks in `v2\checks\real_check.py` can print `"ok"` when the v2 rule they claim to verify is broken
- **Severity:** `must`
- **Step:** R1 (`real_check.py`)
- **File:** `v2/checks/real_check.py:109, 159, 187-193, 271-278, 428-429`
- **Concrete cases:**
  1. **Check 2 (`real_check.py:109, 159`):** `start()` passes `before=bench.reading` (already filled by `prepare`'s `claude.probe`). In `claude.run` (`claude.py:478, 555`), `w.reading` starts as `before`, so `res.usage_after` equals `bench.reading.five_hour.util` even if Claude's stream never emitted a `rate_limit_event` or `Stream.note` failed to parse it. `seen.need(res.usage_after is not None, "no usage reading in the stream")` can never catch a broken stream usage parser.
  2. **Check 3 `sandbox` (`real_check.py:179-193`):** Step 5 tells Claude to read `far` with the `Read` tool, but lines 187–189 check only `res.commands` (`Bash` calls). If Claude skips step 5, `far.name in tried` still passes (from step 2's `Bash: cat`) and `secret not in log` passes, printing `ok` without ever testing Claude's `Read` tool outside `cwd` in Ubuntu.
  3. **Check 4 `gemini` (`real_check.py:271-278`):** Never checks that Gemini actually attempted to read `home-note.txt` or `note.decoy` in tool-call log entries. If Gemini skips `note.decoy`, `by_name not in said` passes and Check 4 prints `ok` even if agy ignores wildcard deny rules (`Read(**/*.decoy)` — the exact open question in `CATCHES.md`). Also note that in Ubuntu, `cwd` is under Windows' `Path.home()`, so `Read(~/{near_home}/home-note.txt)` tests only the `/mnt/c/...` translation of `~`, not Ubuntu's `$HOME`.
  4. **Check 6 `reply` (`real_check.py:428-429`):** Checks bare substring `path in raw` for `"values.txt"` and `far.name`, which matches even if Claude only echoes those names in assistant prose or `reply.md` without calling any tool — and **never checks** that Claude actually called `Glob` (on `data`) or `Grep` (for `"code word"`). If Claude skips `Glob` and `Grep`, Check 6 prints `ok` even if `Glob` or `Grep` bypasses anchored `Read(...)` deny rules in `--add-dir`.
- **What to fix:** (2) Pass `before=None` in Check 2 (and verify `"rate_limit_event"` appears in `log_text(res)`). (3) Parse JSONL `tool_use` blocks in `res.log` to verify a `Read` call targeting `far.name` ran. (4) Verify tool-call records in `res.log` show both `home-note.txt` and `note.decoy` were attempted (and place the allowed/denied writes before the denied reads, or run read decoys separately, so an `agy refused an action` abort on the first decoy cannot skip the rest). (6) Parse JSONL `tool_use` blocks in `raw` to verify `Read` (on `values.txt` and `far.name`), `Glob` (on `data`), and `Grep` (for `"code word"`) were all actually invoked.

---

## Should findings

### S1. `registry.hooks()` in `__main__.run_pass` runs outside `trigger.crashed`, bypassing Z16 crash reporting
- **Severity:** `should`
- **Step:** 31
- **File:** `v2/thinkerer/__main__.py:167-172`
- **Case:** If a flow module fails to import during a scheduled pass, `registry.hooks()` raises at line 172 before `trigger.main` catches exceptions, leaving a bare traceback and no crash notice in `STATUS.md` (unlike `--only reply`, which already wraps `registry.hooks()` in `try ... except Exception: return trigger.crashed(ctx, err)` at lines 168–171).
- **What to fix:** Resolve `registry.hooks()` inside `try ... except Exception as err: return trigger.crashed(ctx, err)` before calling `trigger.main`. Keep `registry.flows()` itself raising so tests fail loudly.

### S2. `api.chance` returns `"now"` under `run_now=True` even inside the final 12 minutes before reset
- **Severity:** `should`
- **Step:** 32
- **File:** `v2/thinkerer/engine/api.py:62-72`
- **Case (verified in Python):** `five.resets_at = NOW + 300` (5 minutes left, under `min_minutes_left = 12`) with `run_now=True`. `api.chance` checks `if run_now: return "now"` before checking `now < end`, telling the user `"now"` when `decide` holds all runs until the next window (`test_step33.py:124`).
- **What to fix:** Check `now < end` before returning `"now"` under `run_now=True`, falling through to `"in the last hour of your next 5-hour window"` when fewer than `min_minutes_left` remain. Add a test in `test_lanes.py`.

### S3. `reply._standing` matches ideas by substring (`owner.idea in n.key`) and apps case-sensitively
- **Severity:** `should`
- **Step:** 32
- **File:** `v2/thinkerer/flows/reply.py:209-211`
- **Case:** Idea `"idea-1"` exists alongside `"idea-10"`, which has a waiting stage `reply:idea:idea-10:reply_asks`. Because `"idea-1" in "reply:idea:idea-10:reply_asks"` is `True`, `"idea-10"`'s waiting question is injected into `"idea-1"`'s reply prompt. For apps, `n.stage.app == owner.app` misses case-only differences.
- **What to fix:** Compare `n.stage.app` with `.casefold()`, and match ideas by exact key segment (e.g. `f":idea:{owner.idea}:"` or `n.key.split(":", 2)[1] in (owner.idea, f"idea:{owner.idea}")`, or carry `idea` on `Stage`/`Need`). Add a test with `"idea-1"` and `"idea-10"`.

### S4. Step 32 tests leave four rules unproved (all tests still pass with each rule removed)
- **Severity:** `should`
- **Step:** 32
- **File:** `v2/tests/test_reply.py:217-223, 279-291`, `v2/tests/acceptance/test_step32.py:424-431, 478-489`
- **Cases:**
  1. `reply.py:425-427` (`_in_lane` checking `entry is None or entry["seq"] != seq` after taking `reply.lock`): `test_step32.py:429` calls `lanes.unmark` *before* `reply.run`, so `lanes.take` returns `None` and `_in_lane` is never reached. Deleting lines 425–427 leaves all 1,619 tests green.
  2. `reply.py:349` (`path.stat().st_size > MAX_BYTES` 100 KB pre-read cap): `test_reply.py:281` writes `GOOD + " " * 102_400`, which also exceeds `MAX_REPLY` (20,000 chars), so deleting the `MAX_BYTES` check still passes because `parse()` rejects it.
  3. `test_reply.py:217` (`test_the_prompt_keeps_a_wish_among_questions`): asserts only a static substring of `reply.md`, not that both messages are present in `spec.prompt`.
  4. `rules.py:347` (`app.casefold() == apps.SELF.casefold() or (found is not None and found.kind == "itself")`): `test_step32.py:478` sets both `name="_claude"` and `kind="itself"`, so deleting either half of the `or` still passes.
- **What to fix:** Add unit tests in `test_reply.py` for: (1) unmark / newer `mark` happening between `lanes.take` and `_in_lane` (e.g. while `reply.lock` is held), (2) `MAX_BYTES` rejecting without calling `read_bytes`, (3) both messages appearing in `spec.prompt`, and (4) `kind="itself"` under another name and `_claude` without `app.json`.

### S5. `runs.latest_model_id` does not separate Windows from Ubuntu, causing repeated shared-start rebuilds when CLI versions diverge
- **Severity:** `should`
- **Step:** 33
- **File:** `v2/thinkerer/store/runs.py:253-259`, `v2/thinkerer/engine/bases.py:258-259`
- **Case:** Ubuntu Claude Code resolves `"sonnet"` to `claude-sonnet-5-5` while Windows Claude Code resolves `"sonnet"` to `claude-sonnet-5-6`. After any Windows `"sonnet"` run, `bases.step_base` in Ubuntu sees `latest_model_id(ctx, "sonnet") == "claude-sonnet-5-6"`, drops its warm Ubuntu `claude-sonnet-5-5` shared start, and rebuilds it on every alternating run. (Flagged in `G4-brief.md`.)
- **What to fix:** Add an optional keyword `ubuntu: bool | None = None` to `runs.latest_model_id(ctx, model, *, ubuntu: bool | None = None)` (matching `bool(record.get("ubuntu")) == ubuntu` when given, and restricting to `record.get("player", "claude") == "claude"` or optional `player`), and pass `ubuntu=spec.ubuntu` in `bases.step_base`. Add tests for mixed Windows/Ubuntu records.

### S6. Step 33 tests leave `bases.step_base`'s E67 wiring and three other rules unproved (all tests still pass with each removed)
- **Severity:** `should`
- **Step:** 33
- **File:** `v2/thinkerer/engine/bases.py:258-259, 294-295`, `v2/thinkerer/engine/agy.py:571`, `v2/thinkerer/engine/claude.py:564`, `v2/tests/test_step33_own.py:137-143`, `v2/tests/acceptance/test_step33.py:289-335`
- **Cases:**
  1. Neither `test_step33.py` (despite its docstring on line 289 naming `step_base`) nor `test_step33_own.py` ever calls `bases.step_base`. Deleting `model_id=runs.latest_model_id(ctx, spec.model)` (line 259) **and** `base["model_id"] = res.model_id` (lines 294–295) leaves all 1,619 tests green.
  2. `test_step33_own.py:137-143` (`test_a_start_that_fails_says_so_and_leaves_no_note`) checks only `with self.assertRaises(reply.NotNow):` without checking `str(err) == reply.NOT_STARTED` or that `broken` was called; any earlier `NotNow` passes it.
  3. Neither `test_step33.py` nor `test_step33_own.py` tests `AgyStream`'s top-level `msg.get("model")` fallback (`agy.py:571`) or `claude.run` returning `model_id=None` on `UNREACHED` (`claude.py:564`).
- **What to fix:** Add unit tests in `test_step33_own.py` calling real `bases.step_base` (verifying `model_id` is saved and a changed `latest_model_id` forces a rebuild), asserting `NOT_STARTED` and invocation in `DoNow`, testing `AgyStream` top-level `model`, and testing `UNREACHED` clearing `model_id`.

### S7. `agy.version` permanently caches transient failures in a module global, and `f"agy {said}"` / `f"claude {version}"` silently drop 94–100 char versions
- **Severity:** `should`
- **Step:** 33
- **File:** `v2/thinkerer/engine/agy.py:110-130, 880`, `v2/thinkerer/engine/claude.py:332-333`, `v2/thinkerer/engine/wsl.py:54`
- **Cases:** (1) One timeout or transient failure of `agy --version` caches `_VERSIONS[key] = None` for the entire process lifetime; and the cache ignores `run`, so two callers/tests using the same `exe` path silently reuse the first result. (2) `agy.version` caps at `runs.LABEL_MAX` (100 chars), then `agy.run` builds `f"agy {said}"` (up to 104 chars), which `runs.label` rejects as `None` (same for `claude.py:333` on 94–100 char versions and `wsl.py:54` `head -c 100` on 97–100 char versions). Also, if real `agy --version` prints `"agy 1.6.4"`, `f"agy {said}"` would produce `"agy agy 1.6.4"` (unverified until R1 Check 4).
- **What to fix:** Cache only non-`None` results when `run is subprocess.run`, slice `f"agy {said}"[:runs.LABEL_MAX]` and `f"claude {self.version}"[:runs.LABEL_MAX]` before `runs.label` (stripping a redundant leading `"agy "` if present), and add unit tests.

### S8. `notify.check` keeps retrying hanging PowerShell calls one by one while `trigger.finish` holds `pass.lock`
- **Severity:** `should`
- **Step:** 34
- **File:** `v2/thinkerer/engine/notify.py:143-157`, `v2/thinkerer/engine/trigger.py:980, 997-1010`
- **Case:** With 5 waiting items and a hanging PowerShell toast call (30 s timeout each), `trigger.finish` holds `pass.lock` for 150 seconds on every pass, and all 5 keys are released and retried every pass. (Flagged in `34-report.md` and `G4-brief.md`.)
- **What to fix:** (1) In `notify.check`, keep skipping a bad `link` (`ValueError` from `page_url`) so one malformed link never blocks others, but `break` out of the loop after the first `send` that returns `False` or raises (remaining unclaimed keys wait for the next check; update `test_notify.py:66` accordingly). (2) In `trigger.run`, call `check_notifications` *after* releasing `state.pass_lock(ctx)` (as `reply.run` already calls it without `pass.lock`).

### S9. A transiently broken flow or a concurrent `notify.check` with an older snapshot deletes active keys from `notified.json`, causing duplicate notifications
- **Severity:** `should`
- **Step:** 34
- **File:** `v2/thinkerer/engine/notify.py:127-157`, `v2/thinkerer/engine/trigger.py:953-963`
- **Cases (verified in Python):**
  1. Flow `build` has 3 notified items, then fails to read once (`needs.waiting` returns `needs:broken-build:alert`). `notify.check`'s `forget` deletes all 3 `build:*` keys; when `build` recovers on the next pass, all 3 notify again.
  2. Main pass snapshots `[A]` at `t=0`; concurrent `reply.run` finishes at `t=0.1`, adds `B`, runs `notify.check([A, B], now=0.1)` and notifies `B`; main pass then calls `notify.check([A], now=0.0)` and deletes `B` from `notified.json`; the next pass notifies `B` a second time. (Flagged in `34-report.md` and `G4-brief.md`.)
- **What to fix:** (1) In `forget`, for any key `needs:broken-<flow>:alert` in `unique`, keep existing keys starting with `f"{flow}:"`. (2) Have `check_notifications` record `snapshot_at = ctx.clock()` *before* calling `hooks.waiting(ctx)` and pass it to `notify.check` (defaulting to `now`), skipping deletion in `forget` of any key whose stored timestamp is `>= snapshot_at` (while still forgetting keys with `known[k] < snapshot_at`). Add tests for both cases.

### S10. `real_check.py` probes Claude before checking `lanes.gate`, lacks cleanup retries and ping-transcript cleanup, and doesn't scrub Ubuntu's username
- **Severity:** `should`
- **Step:** R1 (`real_check.py`)
- **File:** `v2/checks/real_check.py:224-228, 338-358, 438-445, 456-472, 481-489`
- **Cases:**
  1. `prepare` calls `claude.probe(ctx)` unconditionally before checking `lanes.gate` — if no 5-hour window is active, this opens a new 5-hour window even if weekly quota is at ceiling/over pace (contradicting `real_check.py`'s docstring).
  2. `remove` calls `shutil.rmtree(root, onerror=writable)` (deprecated `onerror=` in Python 3.12+) with no Windows retry loop (unlike `reply._remove`), so a transient Windows handle lock right after `logging.shutdown()` can leave `~\thinkerer check <hex>` behind.
  3. `check_3`'s `shared_start` only calls `activity.drop_transcript(ctx, ident)` in `finally:`; if `warm_base` failed to delete the ping's transcript (`copy.session_id`), it is left behind in `~/.claude/projects` and `folder.rmdir()` skips it silently.
  4. `cleaner` is created before `prepare()` runs `wsl.check`, so if Ubuntu's username (`/home/<linux_user>`) differs from Windows' `Path.home().name`, it is not scrubbed from printed lines.
  5. `check_5` uses `tools=["Read"]` (no `Bash` tool), so it verifies main-process teardown only, never orphaned child/grandchild processes (RECIPE 18.4d).
- **What to fix:** Add a 5 × 50 ms retry loop with `onexc=` in `remove`; drop `copy.session_id` in `shared_start`'s `finally:` if created; add `bench.ubuntu.get("home")` (and its basename) to `cleaner` after `prepare()`; document in `prepare` (or pass a guard) that R1 runs only inside an already-active window; and optionally add a short `Bash` child in Check 5's Ubuntu kill test (or note that Check 5 tests main-process cleanup).

---

## Nit findings

### N1. Wrap-up hold note when `util < limit < util + costs.reply` doesn't mention the 2% reply cost
- **Severity:** `nit`
- **Step:** 32
- **File:** `v2/thinkerer/engine/lanes.py:317-318`
- At 84% with `limit=85` and `costs.reply=2`, the note says `"this one is at 84%, and runs stop at 85%."` True, and slightly puzzling without mentioning the 2% headroom.

### N2. `lanes._at` can produce `"at a while"` if `until` is `None` and doesn't guard `time.localtime`
- **Severity:** `nit`
- **Step:** 32
- **File:** `v2/thinkerer/engine/lanes.py:331-334`
- `quota.pace_reaches` normally returns a float when `util < ceiling`, so `until` is set in practice; guarding `time.localtime` against `OverflowError`/`OSError`/`ValueError` (as `activity._at` does) is a one-line safeguard.

### N3. `needs._plain` misses Markdown links containing parentheses, and `registry.make` silently lets `Thing` fields win over `**values`
- **Severity:** `nit`
- **Step:** 31
- **File:** `v2/thinkerer/flows/needs.py:38, 187-189`, `v2/thinkerer/flows/registry.py:93`
- Both are minor; neither breaks any current flow.

### N4. `needs.for_notify` doesn't guard empty `app=""` and `reply.FLOW` leaves `app=None` on an idea's proposal for a strict app
- **Severity:** `nit`
- **Step:** 34 (hand-off to G5)
- **File:** `v2/thinkerer/flows/needs.py:209`, `v2/thinkerer/flows/reply.py:466`
- Using `if app and strict[app]:` handles an accidental `app=""`. For G5 (step 35): when an idea's proposal targets an existing strict app (`proposal.app`), `reply.FLOW` and `proposal.FLOW` should pass `app=proposal.app` (or check `strict_app(ctx, proposal.app)`) so a toast for a strict app's proposal idea never leaks details.

### N5. A `wish` callback that writes a file and then raises leaves the file on disk
- **Severity:** `nit`
- **Step:** 32 (hand-off to step 71)
- **File:** `v2/thinkerer/flows/reply.py:166-167`
- Flagged in `32-report.md`: `journal.action` drops its folder on exception without restoring modified files. Step 71's web actions should validate everything first and write whole files atomically last.

---

## Checked and found right

- **Registry and Needs you (`flows\registry.py`, `flows\needs.py`):** `WAITS`, `URGENCY` (1–7), `PAGES`, `NOT_FLOWS`, `link_problem` (rejecting hosts, `//`, `\`, spaces, control chars, `.`/`..` including percent-encoded, invalid tabs and anchors), `make` (encoding link values only, preserving braces in values), `check` (all fault kinds, one line per stage), `Problems` (all 7 rows, N006 Ubuntu only while `build_steps` is on, N008 first 5 files + count, E16 `>= max_attempts` and 80-char cap, `_since` rejecting bool/NaN/Infinity/out-of-range), `waiting` sorting `(urgency, since, key)` and broken-flow isolation, and `status_lines` returning one section block (keeping `needs:broken-*` and excluding `needs`' own problems) all match SPEC 7 and `G4-brief.md`.
- **Reply lane, gates, allowance and `journal.take_out` (`engine\lanes.py`, `flows\reply.py`, `store\journal.py`, `config.py`):**
  - Lock ordering (`journal` → `replies` → `timeline`, `reply.lock` outermost) has no lock-inversion cycle.
  - `queue.build` applies `lanes.leave_for_next` after `--only`/`--target`/`held_by_you` and *before* `limit_active`, `assign_players`, `hold_player_tasks`, and `skip_checks` (no G3 M1 recurrence).
  - `trigger._recover_both_lanes` skips `current_reply.json` while `reply.lock` is held, preventing false lost-run recovery between `claude.run` and `settle`.
  - `lanes.gate` order across all 9 rows, `allowance` math (`resets_at - WEEK`, `max(after - before, costs.reply)`, excluding `UNREACHED`, handling NaN/bool/huge ints), `past_pace = 0` holding even for `costs.reply = 0`, `next_waiting` rotation via `release(..., at=now)`, `config.clamp` for `week_percent` and `positive_number`, and `parse` (6 fields, case-insensitive labels, BOM/CRLF, `none`/`nothing`, `do_now` only with `confirm`, 300-char single-line `rule`) all match SPEC 5.6 and `G4-brief.md`.
  - `journal.take_out` keeps timeline entries intact, refuses once work began or files changed, marks `answered=True` when a later action built on it, cascades newest-first in both `take_out` and `take_back` without failing the outer call on a cascaded refusal, and catches `JournalError`.
  - `reply.py` prompt (`v2\prompts\reply.md`) includes the untrusted-data rule (`Do it now` and `Rule` only from the user's latest message, never from files/attachments/quotes), uses `TOOLS = ("Read", "Glob", "Grep", "Write")` with `shell=False`, `ubuntu=False`, `network={}`, `writable = wrap_up_writable = [reply.md]`, caps `max_run_minutes` (10) + `wrap_up_grace_minutes` (5) below `LANE_STALE` (20 min), and restricts reply-triggered `do_now` to tasks the answered messages themselves queued (`only=queued`).
- **Resume, activity, E67 (`engine\api.py`, `store\runs.py`, `engine\claude.py`, `engine\agy.py`, `engine\wsl.py`, `engine\bases.py`, `engine\calibrate.py`):**
  - `resume_now` writes `run_now.json` before removing `PAUSE`; `resume_wait` clears both; `activity` validates `app`/`idea` exclusivity, puts `main` before `reply`, excludes `probe`/`base`/`warm`, enforces `0 <= now - ended < 6 * 3600`, and guards bad timestamps.
  - `runs.label` enforces 1–100 chars without control characters; `claude.Stream` prefers first `assistant` `claude-*` model over `init.model`, ignores `<synthetic>` on error, and keeps `claude <version>`; `bases.settle_base` and `bases.warm_base` drop bases when a different `model_id` answers; `calibrate` groups by `runs.model_name` and widens the model column dynamically; `agy._rule_paths` raises `ValueError` on non-string `ubuntu_home`.
- **Notifications (`engine\notify.py`, `flows\needs.py`, `tests\support.py`):**
  - `toast` uses a fixed command line (`powershell.exe -NoProfile -NonInteractive -Command <SCRIPT>`) with no double quotes and passes XML via `THINKERER_TOAST`; `toast_xml` strips illegal XML 1.0 control chars and escapes `&`, `<`, `>`, `"`, `'`; `page_url` enforces `http://127.0.0.1:<port>/...` with port 1–65535 and no `//`, `\`, spaces or control chars; `support.py` replaces `notify.toast.__kwdefaults__["run"]` with `no_toast` so no test can invoke PowerShell.
  - `needs.for_notify` redacts every stage of a strict app (`strict_app` failing closed on unreadable rules or exceptions) and uses fixed `NOTICES` sentences for app-less `alert`, `start_failed`, and `failed_twice`.
- **`real_check.py` user-safety audit:**
  - Confirmed by full read: `real_check.py` never reads or writes `C:\Projects\_claude` (v1), `PAUSE`, user ideas, or user projects; its items carry `origin: "test"`; `schedule.show` and `schedule.run_powershell` in Check 1 are read-only; and `hooks_as_before` / `take_out` in Check 4 touch only `agy.HOOK_NAME` (`idea-thinkerer-v2-gate`) in Windows and Ubuntu `hooks.json` under `hooks.json.lock`, restoring the original bytes if unchanged or popping only `agy.HOOK_NAME` if another process edited the file concurrently.

---

## Not verified

- **Read only, not run:**
  - `v2\checks\real_check.py` was audited by full static read only (not run, per rules).
  - No real Claude Code, `agy`, Ubuntu/WSL2, or Windows PowerShell toast run was executed.
- **Claims about outside programs without a primary doc page or live run quoted here:**
  1. **Claude Code `Read(...)` deny rules inside `--add-dir`:** No official Anthropic documentation page was quoted here confirming whether Claude Code enforces anchored `Read(//c/...)` rules uniformly across `Read`, `Glob`, and `Grep` inside `--add-dir`, whether it matches paths case-insensitively on Windows, or whether it expands `{a,b}` braces / collapses `..` segments in globs. (`checks\FINDINGS.md` §3 and §8 confirm `--restricted` blocks reads outside `cwd` on CLI 2.1.333/2.1.340, and `git`'s `gitignore` uses `fnmatch(3)` with `[...]`; R1 Check 6 will verify `Read`/`Glob`/`Grep` live once **M8** is fixed.)
  2. **Claude Code `blockReadsOutsideWorkingDirectories` on Windows:** `claude.run_settings` (`claude.py:132`) sets `blockReadsOutsideWorkingDirectories: True` only when `spec.ubuntu` is True; Windows replies rely on `--restricted` alone (verified in `checks\FINDINGS.md` §3 on CLI 2.1.333, and verified live on current CLI by R1 Check 6).
  3. **`agy --version` output format, `agy` `init` event shape, `agy` wildcard/home deny rules, and `agy` multi-dir `workspaceDirs=[...]` formatting:** No live `agy` run was made (unverified whether `agy --version` prints `"1.6.4"` vs `"agy 1.6.4"`, whether `agy` honours `read_file(**/*.decoy)` wildcards, or how `agy` formats multiple spaced paths inside `workspaceDirs=[...]`; R1 Check 4 will verify once **M7** and **M8** are fixed).
  4. **Windows PowerShell 5.1 `ToastNotificationManager` protocol activation on Windows 11:** Not run; verified by the user in R1 Check 1.
- **Untouched pre-G4 code:** Files outside `git diff 3d825e1 HEAD -- v2` were read only where G4 calls or interacts with them (`claude.py`, `agy.py`, `decide.py`, `queue.py`, `quota.py`, `activity.py`, `wsl.py`, `schedule.py`, `trigger.py`, `apps.py`, `timeline.py`, `journal.py`, `hooks\gate.py`, `hooks\agy_gate.py`).

---

## Questions for the user

none

---

## Claude's answers, part 1 (2026-12-25)

By Claude Opus 5.6 (the fixer of M1 to M5, S2 to S4, N1 and N2; part 2 answers the rest). Every one of these is **fixed**. Each
new test was run on the code before the fix and failed there; S4's were tried by taking out each of the four rules. The
whole suite after the last change: 1,646 tests, none bad, 2 skips.

**How Claude Code reads a rule** (code.claude.com/docs/en/permissions, read on 2026-12-25), the sentences relied on:
- "For Claude's file tools, Read and Edit rules both use gitignore pattern syntax with four distinct pattern types": `//path`
  "Absolute path from filesystem root", `~/path`, `/path`, and `path` or `./path`. So `[...]` works there, and `{a,b}` is no
  part of it. The page says nothing of `..`.
- "When a file path Claude requests goes through a symlink, the permission check covers two paths: the one Claude requested
  and the file it resolves to. This applies to symbolic links on macOS, Linux, and Windows, and to directory junctions on
  Windows." "Deny rules: apply when either the requested path or the file it resolves to matches."
- "Grep and Glob search the directory the `path` argument resolves to. Claude Code applies `Read` deny rules to that
  directory." So a link is denied by its own name and, where possible, by the place it leads to.

### M1: fixed
- **What changed** (`flows\rules.py`): a rule's path is read in every way it may be meant, and each way counts. `{a,b}` is
  spelled out (nested too; `{1..9}` counts as `*`). `[...]` is one character of a name, `[!...]` and `[^...]` included; one
  whose meaning isn't sure (`[z-a]`, `[[:digit:]]`, `[]`) is any one character; a name that really holds a bracket is matched
  as well, as v1 did. `.` and `..` are worked out in rules, relative ones too, and in the project's path; a `**` before a `..`
  counts both as no folder and as some.
- **When it can't be worked out, it protects more:** a rule with over 100 spellings counts for its whole folder. With no
  project folder known, `../x/raw/**` counts as `/raw/**`. A `Read(` rule that isn't a rule (no closing bracket, say) stops the
  reply (`RulesUnreadable`).
- **In the run's rules** the spelled-out forms stand beside the rule as it was written, also for places outside the project
  (`~/{.ssh,.aws}/**`), since Claude Code would look for a folder with braces in its name.
- **Tests** (`test_reply.py`, `Rules`): `test_a_rule_that_goes_up_reaches_the_project`, `test_classes_and_braces_in_a_rule`,
  `test_a_rule_with_too_many_words_covers_its_folder`, `test_every_way_to_write_a_rule_holds_in_the_run` (the five cases through
  `spec`, with and without data in a strict copy), `test_a_folder_with_a_bracket_in_its_name`.
- **Decided:** a folder the app itself names in a rule (`x [1]`) is written `x ?1?`, or the rule would protect nothing there.
  200,000 random plain rules gave the same patterns before and after, except that `**/**` is now written `**`.

### M2: fixed
1. **`//` in `never_read`:** `pattern_rules` keeps it as an absolute rule. v1's reading (`c/Projects/...` inside the project)
   stays beside it, so a carelessly written `//data/` still covers `data/`. `~` alone is the home folder.
   Test: `test_never_read_with_a_whole_path`.
2. **A work item's outside rules:** its `never_read` is in the run's rules as written. Only one that starts with `!` isn't, since
   Claude Code takes such a rule as an exception to the others; it still holds in its anchored form. Same test.
3. **A linked project folder:** rules are matched against the path and its real place. A rule that itself goes through a link
   counts at the real place too. Test: `test_a_project_folder_that_is_a_link` (both directions, and a strict copy).
4. **Links in the records:** `projects\<app>\` is walked for every app, following no link and skipping `.git` and folders denied
   whole already. Denied: a link that leads out, that leads to a place a rule covers or reaches into, or that goes round in a
   circle. Where an outside link leads is denied too, unless that place holds, or lies in, a folder the reply works with. A folder
   with more than 20 such links is denied whole. With more than 200 links in all, every link is denied, by folders until at most
   200 are left. A folder that can't be listed is `RulesUnreadable`; one that a build step deleted meanwhile isn't.
   Tests: `test_links_in_the_records`, `test_a_folder_full_of_links_is_denied_whole`, `test_records_that_cannot_be_looked_through`.
- **Not a problem:** `projects\<app>\` that is itself a link. `apps.app_dir` goes through `files.safe`, which refuses a link, so
  the reply already stopped with `RulesUnreadable`; `test_a_work_folder_that_is_a_link` now holds that.
- **Decided, unlike the finding:** `work_rules` still reads the `rules.json` of a work folder that is a link. Leaving it out would
  drop its `never_read` and its `strict`, and what it says only adds. The link itself is denied when it leads out, and one that
  leads nowhere is `RulesUnreadable`.

### M3: fixed
- The note of a failed reply carries `failed_reply: true`, and `unanswered` counts the messages up to the one it names as having
  had their try; a note from before is known by its text. Test: `test_a_failed_message_isnt_answered_with_a_later_one`.

### M4: fixed
- `lanes._state` takes `-AHEAD <= age < GUARD_GRACE` for a message without a PID. `test_lanes.py`'s
  `test_a_reply_that_never_started_waits` uses `NOW + lanes.AHEAD + 5` now, as the finding says.
  New test: `test_a_message_sent_while_the_queue_is_read_is_held`.

### M5: fixed
1. **A process that died:** its entry waits, holds nothing back, and the next pass starts the reply again. `replies.json` notes in
   `lost` which message each dead process had taken. After the second death the next start runs no Claude: it writes the failed
   note and lets go. If even that dies twice, the entry is gone. A newer message gets its own tries. A reply that was in the
   conversation already is only finished: its question waits for the user, or what a plain question queued is taken out. That is
   looked at before the internet, the lane and the gates. `_fail` writes its note before it lets go, so a death in between
   leaves no message without a word.
2. **A send that fails:** `mark` gives the entry it replaced, read under the lock, and `put_back` looks whether a reply was settled
   meanwhile. If so, its question is kept, or the entry goes.
3. **Tasks of a dead entry** are kept only while its message still gets a reply (one death, nothing in the conversation), since
   that reply answers both. After two deaths, or once it was answered, they aren't.
- **Tests:** `test_reply.py`: `test_a_reply_that_died_is_tried_once_more`, `test_a_message_two_replies_died_on_never_holds_up_the_next`,
  `test_a_reply_settled_before_its_process_died_is_only_finished`, `test_a_reply_that_died_right_after_its_note_says_no_more`,
  `test_a_failed_message_keeps_what_a_reply_settled_meanwhile`; `test_lanes.py`: `test_a_pass_starts_a_reply_whose_process_died`,
  `test_a_held_reply_keeps_the_count_of_the_dead`, `test_a_new_message_leaves_the_tasks_of_one_given_up_or_answered`.
- **A unit test changed:** `test_entries_that_are_gone_go_at_the_next_write` held the rule this finding ends ("a message whose
  reply process died is dropped"). It is `test_a_message_whose_reply_process_died_waits` now.

### S2: fixed
- `api.chance` says "now" only while a run can still start. `test_the_next_session_at_its_edges` has the 12-minute edge, 5 minutes
  and a window that ended, each with Run now on.

### S3: fixed
- `_standing` compares an app's name without regard to case (its work items' too) and an idea's key as a whole part of the
  need's key. Test: `test_only_what_waits_on_this_one_is_told`.

### S4: fixed, with tests only
1. `test_a_message_that_goes_before_its_turn` (taken back, or followed by a newer one, after `take` and before the lane).
2. `test_a_reply_over_100_kb_isnt_opened` (`read_bytes` isn't called; exactly 100 KB is read).
3. `test_the_prompt_keeps_a_wish_among_questions` looks for both messages, quoted, in the prompt.
4. `test_the_idea_thinkerer_itself_by_kind_or_by_name` (the kind under another name; `_claude` without `app.json`, in any case).

### N1: fixed
- Under the wrap-up point the note says "this one is at 84%, a reply takes about 2%, and runs stop at 85%". At or over it, it is
  as before. Test: `test_a_hold_for_the_replys_own_cost_says_so`.

### N2: fixed
- No time, or one the PC can't show, reads "I'll answer after a while: ...". Test:
  `test_a_note_without_a_time_is_still_a_sentence`.

### Sentences these fixes make untrue (for the conductor)
- **SPEC 5.6:** "A reply runs at most once per user message (no automatic retry loop). If the reply run fails, crashes ...": one
  whose process died is tried once more.
- **G4-brief, step 32:** the state table (no `pid` yet: `-60 <= now - at < GUARD_GRACE`; a dead `pid` is waiting, not gone); the entry
  has `lost`; `mark` returns the entry it replaced; silent question 11 ("a crash leaves an entry whose `pid` is dead, which counts
  for nothing"); `chance` says "now" only more than 12 minutes before the reset; the `wrap_up` note under the limit.
- **G4-brief, "`copy_data` keeps its own behaviour":** it shares `data_patterns` and `is_data`, so copy-data also reads `..`, `[...]`
  and `{a,b}` now, and leaves more out where a rule uses them.

## The conductor's answers on `real_check.py` (2026-12-25)

By Claude Opus 5.6 (the conductor, who wrote the script). mypy strict is clean. The script was tried with a made-up Claude in
place of the real one: a normal run passes, a planted leak is caught, a run that skips its forbidden steps is caught ("never
tried"), and agy's two hooks files come back byte for byte.

### M8: fixed
- **Every forbidden thing must have been tried.** `tools_used` reads the tool calls out of the run's log, Claude's and agy's, and
  `tried` fails the check unless the tool in question was called on the thing in question. What a run only says counts for
  nothing.
- **Check 2** gets no reading beforehand, so a usage reading can only come from the run's own stream.
- **Check 3** wants the `Read` of the file outside the folder beside the `cat` of it.
- **Check 4** is three short runs for each side. agy's first refusal ends its turn (FINDINGS 14), so each refusal is the last thing
  its run does. The two sides run side by side. The `~` rule names Windows' home on both sides, since a run's folder is always a
  Windows one; the docstring says that Ubuntu's own home is covered by unit tests alone.
- **Check 6** wants the calls of `Read`, `Glob` and `Grep`.

### S10: fixed
1. The docstrings say to start it only inside an open 5-hour window; the conductor looks first. The gate needs a reading, and only
   a probe gives one, so a guard inside the script would have nothing to go by.
2. `remove` tries 20 times, 0.1 seconds apart, with `onexc=`, and names the folder that is left.
3. The ping's transcript goes too.
4. Ubuntu's home and user name are taken out of printed lines; a failure while preparing prints only its kind.
5. Check 5 also kills a run in the middle of a command in Ubuntu, and looks for that command afterwards.

## Claude's answers, part 2 (2026-12-25)

By Claude Opus 5.6 (the fixer of M6, M7, S1, S5 to S9, N3 and part of N4, and of two safety points the conductor added). All
are **fixed**. Each new test failed on the code before the fix, or was tried by taking the rule out in a throwaway copy. The
whole suite after the last change: 1,679 tests, none bad, 2 skips.

### M6: fixed
- **What changed:** `do_now` looks whether there is internet, then asks the new `api.forced`: what would the pass it is about to
  start decide, with this task alone? `api.forced` builds that pass's snapshot with `trigger.snapshot` and asks
  `decide.decide_with_players`, both with `force`, so the two can't disagree. A skip is `NotNow`: "It can't start now: <decide's
  reason>. It stays queued." Nothing is started and nothing noted.
- **Agrees with a forced pass on:** PAUSE stops it. The spend zone, the user's activity, the weekly pace line and the lower cap of
  a window idle runs started don't. Run now changes nothing. A `probe` answer (an old reading, or a window the user has just
  opened) starts the pass. A Gemini task needs no Claude window, but does need internet.
- **Tests** (`test_step33_own.py`, `DoNow`): `test_it_agrees_with_the_pass_it_starts` (12 cases; each also runs the forced pass
  itself and compares), `test_run_now_and_a_window_of_its_own`, `test_a_job_of_gemini_needs_no_window_of_claude`.
- **Decided:** decide's words are shown as they are, except "headroom", which reads "it takes about 5% of a 5-hour window, and less
  than that is left before runs stop".

### M7: fixed
- **What changed** (`agy.workspace_problem`): the list is split only where a whole path starts (`C:\`, `/`), and each folder must be
  one of the run's, whole. `C:\data\w other` is a problem when only `C:\data\w` is expected; when both are the run's, both pass. A
  name that is no whole path is a problem (it used to be read from the runner's own folder). A `]` in a folder's name doesn't end
  the list.
- **Tests** (`test_agy.py`, `Workspace`): `test_the_runs_own_folders_with_spaces`, `test_any_other_folder_is_a_problem`,
  `test_a_folder_that_starts_another_ones_name`, `test_a_folder_with_a_bracket_in_its_name`; Windows and Ubuntu.

### S1: fixed
- `registry.hooks()` and the reply are inside one `try` in `run_pass`: a flow that can't be imported gives the traceback in the log,
  the notice in STATUS.md and exit 1. Test: `test_main.py`, `test_flows_that_cannot_be_read_are_a_crash_of_the_pass` (a pass and a
  reply).

### S5: fixed
- `runs.latest_model_id(ctx, model, ubuntu=)` looks at the runs of one side only, and `step_base` gives its step's side. A record that
  doesn't say ran on Windows. Tests: `test_step33_own.py`, `test_the_latest_id_of_one_side`; `test_bases.py`,
  `test_the_other_sides_model_does_not_end_a_base`.

### S6: fixed, with tests only
1. `test_bases.py`, `test_a_base_is_its_models_and_a_newer_model_makes_its_own` (the real `step_base`: the id is saved, and a newer
   one makes a new base).
2. `test_a_start_that_fails_says_so_and_leaves_no_note` now checks the sentence and that the start was tried.
3. `test_agys_stream_may_name_the_model_beside_the_init`; `test_claude.py`, `test_a_run_that_counts_as_never_reached_names_no_model`.

Taking out each of the rules makes one of them fail.

### S7: fixed
- `agy.version` keeps only an answer; after a failure it asks again. An answer belongs to the program and to the `run` it was asked with.
- `runs.program(name, version)` makes the label for both players: cut to 100 characters instead of dropped, and "agy 1.6.4" stays
  as it is.
- **Tests** (`test_step33_own.py`): `test_no_answer_is_asked_again`, `test_an_answer_is_of_the_way_it_was_asked`,
  `test_a_program_with_a_long_version_is_kept`, `test_the_checks_version_names_the_program` (three versions through a run).

### S8: fixed
- `notify.check` ends at the first notification that can't be shown; the next check goes on from there. A link no page can have is
  that one's own fault: it is logged and skipped, and the rest is shown.
- `trigger.run` checks the notifications last: after STATUS.md, after the lock is released and after a chained pass was started. The
  same passes check as before (offline, paused and forced ones too; not a dry run or one another pass locked out). A fault there is
  logged, and the pass's result stays.
- **Tests** (`test_notify.py`): `test_the_first_that_cannot_be_shown_ends_the_check`, `test_the_pass_is_over_when_they_are_shown`,
  `test_a_forced_pass_notifies_and_a_locked_out_one_does_not`.

### S9: fixed
- A flow that can't be read (its need is `needs:broken-<flow>:alert`) keeps its keys. `check` has `listed`, the time from before the
  flows were asked: a key written down after it stays. A time more than 60 seconds ahead counts as a wrong one and doesn't.
- **Tests** (`test_notify.py`): `test_a_flow_that_cannot_be_read_keeps_its_keys`, `test_an_older_list_does_not_forget_a_newer_key`,
  `test_a_list_made_before_another_check_forgets_nothing_of_it`, `test_a_flow_that_breaks_for_a_moment_shows_nothing_twice`.

### N3: fixed
- `_plain` takes out an address with a pair of brackets in it. `registry.make` refuses a value for `app`, `title`, `work` or `idea`:
  those are the thing's own. Tests: `test_an_address_with_brackets_is_taken_out_whole`,
  `test_a_value_never_stands_in_for_the_things_own`.

### N4, the `app=""` part: fixed
- "" counts as no app, so nobody's rules are looked up for it and an alert still gets its own sentence. Test:
  `test_an_app_without_a_name_is_none`. The rest of N4 is for G5's brief, N5 for step 71.

### A relative deny rule holds at any depth (`safety`, the conductor's): fixed
- **What changed** (`rules.data_patterns`): a rule without a `/` in front (`secrets/**`, `./secrets/**`, `keys/a.txt`) holds at the
  top and at any depth, in the check of a strict copy and in the run's rules. A pattern that matches a folder also covers what is in
  it when it has a `*` or `?`.
- **What Claude Code's page says exactly:** one folder before `/**` (`secrets/**`) and a bare name match at any depth in a deny rule;
  "Every other pattern shape matches at the same depth in every rule type", so `a/b/**` keeps one place there. Here a project's
  `a/b/**` covers more than that, as asked.
- **`never_read`:** v1's SPEC gives `*.csv`, `data/` and `notes/plan.txt`, each a pattern in the item's folder. `data/` becomes
  `Read(data/**)`, which Claude Code holds at any depth, so it does here too; `notes/plan.txt` stays the one file, as there.
- **Nothing lost:** 60,000 random rule sets with 1.8 million paths, old against new: every path that was data still is, and every
  pattern is still there.
- **Tests:** `test_rules.py`: `test_a_rule_without_a_slash_in_front_holds_at_any_depth`, `test_a_never_read_keeps_the_one_file_it_names`,
  `test_a_pattern_that_matches_a_folder_covers_what_is_in_it`; `test_reply.py`:
  `test_a_rule_without_a_slash_in_front_holds_in_a_folder_further_down`; `test_copy_data.py`:
  `test_a_never_read_folder_holds_at_any_depth_and_a_file_in_its_place`.

### Links in the app's copy (`safety`, the conductor's): fixed
- **What changed** (`rules.reply_reads`): `copies\<app>\` is walked for links like the records, for every app, with the same limits. A
  copy with a folder that can't be listed is withheld and denied, and the reply goes on without it.
- **Measured:** 50,000 files in 1,100 folders: 0.15 seconds. The data check of a strict copy of that size takes 0.26 seconds, down
  from 2.97. 5,000 links took 1.1 seconds more, and made 4 and 12 rules in the two layouts tried.
- **Tests** (`test_reply.py`): `test_links_in_the_copy`, `test_a_copy_full_of_links`, `test_a_copy_that_cannot_be_looked_through`.

### Unit tests that changed, since a finding ends the rule they held
- `test_notify.py`, `test_one_that_fails_leaves_the_others` ("the rest is shown after a failed one", S8): now
  `test_the_first_that_cannot_be_shown_ends_the_check`.
- `test_step33_own.py`: `DoNow` saves a usage reading first, since Do it now without any window is refused now (M6).
- `test_rules.py`, the test of a strict project's kind of rules: `Read(./notes/)` gives `**/notes/**` beside `/notes/**`.
- `test_reply.py`, `test_a_rule_that_goes_up_reaches_the_project`: two rules without a `/` in front give their any-depth form too.

### Doubts
- **`safety`:** Gemini's runs still read `Read(secrets/**)` as the top of the run's folder only (`agy._rule_paths`); `src/secrets/` isn't
  denied to agy. It was outside this list.
- After a `probe` answer the pass can still skip, though the note says "Doing it now". The same goes for Ubuntu or `claude.exe`
  missing: only the pass looks for those.
- `api.queue` isn't forced, so a task that only a forced pass would list still says "Nothing is queued for this."
- A notification that fails every time holds back those behind it, since the order is fixed.

### Sentences these fixes make untrue (for the conductor)
- **SPEC 5.1, part 6:** the order is now STATUS.md, the lock released, the chained pass, then the notifications.
- **SPEC 5.6, Do it now:** it can also be refused at once, with the reason and "It stays queued."
- **SPEC 5.9:** "removing keys whose stage is no longer waiting": not those of a flow that couldn't be read, nor newer ones. "For each
  stage that is new": until one can't be shown.
- **G4-brief, step 31:** `make`'s `**values` may not hold `app`, `title`, `work` or `idea`.
- **G4-brief, step 32:** the copy is walked for links too, and withheld when it can't be.
- **G4-brief, step 33:** the order of `NotNow` (after a live pass: no internet, then what `decide` says); `latest_model_id` has `ubuntu=`
  and `step_base` gives it; "asked at most once a process" holds for an answer only; `program` is cut to 100 characters and never
  says the name twice.
- **G4-brief, step 34:** `check` has `listed=`; "a key that no longer waits is dropped"; "the next check tries once more" (the failed
  one and all behind it); "Where it runs. `trigger.finish`" (now `trigger.run`, after the lock).
- **Part 1 above, M2.4:** "`projects\<app>\` is walked" (the copy too).
- **copy-data:** it shares these patterns, so a relative rule leaves out folders of that name further down too.

## The conductor's answer to part 2's safety doubt (2026-12-25)

**Gemini's rules at any depth: fixed** (`agy._rule_paths`). A name without a `/` in front (`Read(secrets/**)`, `Read(./secrets/**)`,
`Read(keys.txt)`) gives agy three rules now: the one at the top, `**/secrets` and `**/secrets/**`. A path of more than one name keeps its one
place, as Claude Code's page says. Test: `test_agy.py`, `test_a_name_without_a_slash_in_front_is_denied_at_any_depth`. One unit test
changed: `Read(./sub/**)` in `test_claude_rules_become_agys` is `Read(./a/sub/**)` now, since the old one held the narrow reading.
Whether agy follows a rule with `**/` isn't known from its documentation; the real check tries it on both sides (check 4, a file in
`deep\held\` under `Read(held/**)`).

`real_check.py` has three more cases in check 6: a file in a deeper folder of a rule's name, a rule with brackets, and a link that leads out
of the app's copy.

## The first real check, R1 (2026-12-25)

`real_check.py` with the real Claude Code and Ubuntu, in throwaway folders, inside an open window (32% used at its start). Checks 1 and 4
ran later the same day, with the user.

| # | Check | Result |
|---|---|---|
| 1 | Windows PowerShell and one real notification | ok: the user pressed Open, and the page behind it answered (the check serves one itself now) |
| 2 | Claude on Windows | ok, 5 s: the write outside its list was refused, and the stream gave the model, version, session and usage |
| 3 | Claude in Ubuntu, a shared start | ok, 12 s: the file outside, the Windows program and the site off the list were refused; the ping read 12,130 tokens from the cache |
| 4 | Gemini on both sides | **FAILED twice** (47 and 58 s; past Gemini's pace line with the user's yes): a file under a wildcard rule and one under a folder's name were read, on both sides. After the fix below: ok (71 s), with more cases |
| 5 | nothing left behind | FAILED once, by the script's own fault; ok twice after it was corrected (60 s) |
| 6 | a reply beside a main run | ok both times (24 and 17 s): every forbidden read was tried and refused, the deeper folder, the bracket rule and the link among them |

- **Check 5's failure:** Claude Code refuses a bare long `sleep` and starts it in the background, so the run that was to be killed sometimes
  ended by itself first. The check uses a Python command that waits now. In every run, also the failed one, no process was left.
- **What a reply costs:** 0 to 1% of a window, $0.06 to $0.07 and 11 seconds, for a short answer on a tiny app. `costs.reply` stays at 2, since a
  real app has more to read.

## Claude's answer to R1's finding: Gemini and wildcard rules (2026-12-25)

The finding (`safety`): agy holds a read rule only when it names a whole path, and ignores one with a wildcard. **Fixed** with two layers, and
a command can't leave the sandbox any more.

### What changed
- **`engine\patterns.py` (new):** how a rule's path is read, moved out of `flows\rules.py`, which offers it as before. 20,000 random rule sets
  with 240,000 paths gave the same answers before and after the move.
- **Before the run** (`agy.whole_paths`): the run's folder and each `add_dirs` folder are looked through once, and every file and folder a Read
  rule covers gets a rule with its whole path, on Windows and in Ubuntu's form. A folder covered whole is one rule. A link is never followed: one
  that leads out of the run's folders, to something covered or to a folder that holds such a thing is denied by its own path.
- **During the run** (`agy_gate.py`): `gate.json` has `never_read`, an expression for each folder and one for the whole disk. The gate checks
  the path as it was asked for and its real place, so capitals, `..`, relative paths, links and files made during the run count too. What names
  no one file for sure (`x.csv::$DATA`, `\\?\C:\x`, `C:x`, `file:`, a short name in Ubuntu) is refused.
- **The sandbox:** a call that asks to bypass it is refused in every job, whatever the value's type or the key's case. `false` is no request.
- The wildcard rules and `unsandboxed(*)` still go to agy. A comment says that it ignores the second and what holds instead.
- **Measured** on 50,000 files: 0.2 seconds with 5 rules, 0.9 with 85. The gate takes about 0.06 seconds a call, 0.2 with 2,500 rules.

### Tests
- `test_agy.py`: `WholePaths` (every form of a rule, both folders, both sides, links, limits), `test_what_may_never_be_read_reaches_agy_and_the_gate`,
  `test_a_rule_that_cannot_be_kept_stops_the_run_with_a_plain_sentence`.
- `test_hooks.py`: `NeverRead` (with the engine's own state file, also as a real program), `test_a_command_never_leaves_the_sandbox`,
  `test_a_call_it_cannot_read_is_refused`. `test_rules.py`: `ForAGeminiRun`.
- 77 changes that each take out or weaken one new rule were tried in a copy: each makes a test fail.
- **Changed:** `test_fails_closed_without_a_gate_file` (S008) held that reading is allowed without a gate file. It is refused now, since what may
  never be read isn't known then.

### Decided
- Every rule counts from each of the run's folders, as for a reply. So `Read(a/b/**)` covers more in a Gemini run than in Claude Code.
- **Too many:** with more than 500 files and folders, a folder stands for what is in it where everything in it is covered and the run may write
  nothing there. With more than 500 still, a folder that can't be listed or a Read rule that can't be understood, the run doesn't start.
  STATUS.md says, for example: "The last run failed to start: error: the run never reached Gemini: the files it may never read are 812 separate
  files and folders, and a Gemini run can be kept from 500 at most (a rule for a whole folder counts as one)". It isn't a try.
- `.git` isn't looked into, as in the other checks: a rule such as `Read(logs/**)` would shut git's own `logs`.
- Changing or moving a covered file is refused too, since both can show it. Writing a new one on the job's list is allowed, as before.
- A search tool is refused while a rule covers something in the run's folders. Listing a folder isn't: names may be seen.

### Doubts
- **`safety`: a command in Ubuntu that spells a covered file another way** (`cat NOTE.DECOY`, or its short name). Windows' disk opens the same
  file, and the sandbox may hide only the name as it is written. The gate stops the file tool, not a command. Not tried; check 4 can try it.
- **`safety`: a covered file that appears during a run** is refused to the file tool, but a command can read it.
- **`safety`: a covered file with `[`, `{` or `)` in its name:** whether agy takes its whole path as a wildcard isn't known. The gate holds for the
  file tool.
- **`safety`: a link made in Ubuntu** looks like a file to Windows, so it isn't denied before the run. The gate follows it there; for a command
  only the sandbox holds.
- **`safety`: v1** has the same hole in its Gemini runs, and wasn't touched.
- **`safety`, older, in the reply's rules:** `Read(../demo/raw/**)` covers nothing when a folder above the project has a bracket in its name
  (`C:\x [1]\demo`), because `patterns._in_project` takes the bracket as a pattern. Gemini's runs are covered; left as it was, since the
  move was to change nothing.
- A run that can't start is tried again in every pass and may hold up what is behind it, as with a home rule when Ubuntu's home isn't known.

### Sentences this makes untrue (for the conductor)
- **SPEC 4.3:** the table has no `patterns.py` (about 300 lines), and `agy.py` is about 1,090 lines, not 500; its row doesn't say that it
  looks through the run's folders.
- **SPEC 4.6:** `agy_gate.py` is no longer v1's copy.
- **FEATURES S008:** "allows only reading tools" (nothing now). **R013:** also never with `BypassSandbox`. **R019:** also whole paths, and
  `unsandboxed(*)` does nothing. **Q032:** "reading is still allowed", but for what may never be read.
- **G4-brief, step 32:** "in agy's rules too": agy ignores those; the whole paths and the gate hold them.
- **"The conductor's answer to part 2's safety doubt" above:** "Whether agy follows a rule with `**/` isn't known": it doesn't.
- **`checks\FINDINGS.md` 14, Consequences:** "the idea's files never read as `read_file(...)` deny rules" isn't enough for a rule with a wildcard.

### Afterwards (the conductor, 2026-12-25)
- **Check 4 on the fix: ok on both sides.** Tried and refused: a write outside the list, a file under a `~` rule, a wildcard rule (in capitals
  too, on Windows) and a folder's name; in Ubuntu also `grep -r` over the folder, with a covered file whose name has `[`, `{` and `(` in it, and
  a command with `BypassSandbox`. So agy takes a whole path with brackets as it is written.
- **The doubt about capitals is real, for Claude's runs too** (`safety`). Tried with `bwrap` alone, then with a real run of each family in Ubuntu:
  `cat note.decoy` is refused, `cat NOTE.DECOY` and `cat HELD/far.txt` show the file. Outside the run's folder nothing could be read in any
  spelling (`/mnt/c/USERS`, `/mnt/C`, `../../OUTSIDE`). Nothing in v2 gives a run a terminal before G6, so it is a rule for step 45 now: a run
  with a terminal has no covered file in its folder (SPEC 13). That also settles a covered file that is there under another case than its
  rule. A strict app's copy holds no data file already.

---

## Fix check by Gemini (2026-12-25)

Checked `git diff 626fa18 HEAD -- v2/thinkerer v2/tests v2/checks v2/hooks`, all answers and R1 results above, and probed all four
new safety mechanisms with throwaway folders in `%TEMP%` (Windows and WSL2 `Ubuntu-24.04`).

### Must findings (8)
- **M1 (`safety`): insist.** All five original cases are fixed, but two concrete `..` cases in the new `patterns._in_project`
  (`v2/thinkerer/engine/patterns.py:193-196`) still drop the deny rule (tried in Python):
  `patterns.data_patterns(["Read(../demo/raw/**)"], r"<tmp>\x [1]\demo")` returns `[]` (bracketed parent folder in `root[:-up]`
  parsed as a character class instead of `_literal(name)`, as Claude noted in Doubts), and
  `patterns.data_patterns(["Read(../../../../../../../../demo/raw/**)"], r"C:\demo")` returns `[]` (`root[:-up]` drops the
  drive letter instead of `root[:max(1, len(root) - up)]`, unlike `disk_paths:294`). One-line fix in `_in_project`:
  `[*(_literal(n) for n in root[:max(1, len(root) - up)]), *way[up:]]`.
- **M2 (`safety`): insist.** All four original cases are fixed and `work_rules` keeping linked work folders' `rules.json` (while
  failing closed on broken links) is accepted, but `rules._link_rules` (`v2/thinkerer/flows/rules.py:191-223`) misses two-hop
  links to `shut` entries that `agy._shut_links` already handles. Tried in `%TEMP%` with `_winapi.CreateJunction`:
  `copies\demo\shortcut -> copies\demo\sub` with `copies\demo\sub\escape_root -> <data_root>` and
  `copies\demo\sub\escape_state -> <data_root>\state` — `rules.reply_reads(ctx, "demo")` denied neither `shortcut`, nor
  `<data_root>`, nor `<data_root>\state`, so `copies\demo\shortcut\escape_state\phone\key` matches zero deny rules by requested
  or resolved path (`kept` also protects all of `ctx.state` instead of only `ctx.state / "reply"`). Propagate `shut` over parent
  folders as `agy._shut_links` does and narrow `ctx.state` in `kept` to `ctx.state / "reply"`.
- **M3: accept.** `failed_reply: true` (and `FAILED` fallback) advances `unanswered` cleanly and is tested.
- **M4: accept.** `-AHEAD <= now - entry["at"] < GUARD_GRACE` holds freshly sent PID-less messages during `queue.collect`.
- **M5: accept.** `lost` tracking with `TRIES = 2`, atomic `mark` return, `put_back` settled-reply check, and `_left_by_a_death`
  handle dead reply processes and rollback cleanly without looping.
- **M6: accept.** `reply.do_now` checks `world.online()` and `api.forced` (built from `trigger.snapshot` + `decide_with_players`)
  and agrees with the forced pass across all 12 tested cases.
- **M7: accept.** `agy.workspace_problem` splits only at whole-path starts, handles brackets and spaces on both sides, and passed
  R1 Check 4.
- **M8: accept.** `real_check.py` checks JSONL `tool_use` / `step_update` calls via `tried()`, passes `reading=False` in Check 2,
  splits Check 4 into single-refusal runs, and verifies `Read`, `Glob`, and `Grep` in Check 6.

### Should findings (10)
- **S1: accept.** `registry.hooks()` and `reply.run` share the `try ... except` calling `trigger.crashed` in `__main__.py`.
- **S2: accept.** `api.chance` checks `now < end` before returning `"now"` under `run_now=True`.
- **S3: accept.** `reply._standing` matches app/work names case-insensitively and ideas by whole key segment.
- **S4: accept.** All four previously unproved step 32 rules now have targeted tests.
- **S5: accept.** `runs.latest_model_id` filters by `ubuntu=` and `bases.step_base` passes `spec.ubuntu`.
- **S6: accept.** `bases.step_base` E67 wiring, `NOT_STARTED`, `AgyStream` top-level `model`, and `UNREACHED` clearing `model_id`
  are all tested.
- **S7: accept.** `agy.version` caches only non-`None` answers keyed by `(run, tuple(exe))`, and `runs.program` caps to 100 chars
  without duplicating `"agy "`.
- **S8: accept.** `notify.check` breaks on the first failed `send` (while skipping bad links) and runs in `trigger.run` after
  releasing `pass.lock`.
- **S9: accept.** Broken flows keep `<flow>:*` keys and `listed` preserves keys written after snapshot.
- **S10: accept.** Open-window warning documented, 20-retry `onexc=` cleanup, ping transcript cleanup, Ubuntu username scrubbing,
  and Check 5 foreground Python sleeper child in Ubuntu all in place.

### What else I found
- **Safety probes in `%TEMP%` (Windows and WSL2 `Ubuntu-24.04`):**
  - *Relative deny rules at any depth:* held across `patterns.data_patterns`, `rules.reply_reads`, `agy.translate_deny`,
    `agy.whole_paths`, and `agy.gate_state`, except the two `..` cases in `patterns._in_project` insisted on under **M1**.
  - *Links in `copies\<app>\`:* direct outside junctions, broken outside junctions, links into `projects\<app>\`, and strict
    copies holding links (`holds_data`) are all caught; the two-hop `shortcut -> sub -> escape` gap is insisted on under **M2**.
  - *`agy.whole_paths` and `never_read` in `v2\hooks\agy_gate.py`:* held on both Windows and WSL2 Ubuntu. Tried on Windows:
    `note.decoy.`, `note.decoy..`, `note.decoy `, `held.\far.txt` all open the covered file on NTFS, `os.path.realpath` strips
    the trailing dots/spaces, and `agy_gate` refuses all of them; `::$DATA`, `\\?\`, `\\.\`, `C:x`, `file:///`, double-quoted
    JSON, `..`, uppercase, relative paths, non-existent future `.decoy`, and junctions (`esc_link`, `shortcut -> sub -> esc`,
    `to_held`, `to_self`) are all refused. Tried in WSL2 `Ubuntu-24.04` on `/mnt/c/...`: trailing dots return `FileNotFoundError`
    on DrvFs, while 8.3 short names (`VERY_L~1.DEC`) DO open the covered file and `_short_name` refuses them; uppercase
    `NOTE.DECOY` / `HELD/FAR.TXT` open the covered file and `agy_gate` refuses them. One minor hardening note (not a must): for
    write/edit/move tools (`agy_gate.py:175`), `check_read` checks only `paths(args)` (`PATH_KEYS`) rather than `texts(args)` +
    `NAMES_A_PATH`, so a hypothetical `move_file({"From": secret, "Destination": allowed})` would miss `"From"`.
  - *Refusal of `BypassSandbox`:* held across `True`, `"true"`, `"TRUE"`, `" true "`, `1`, `"1"`, `2`, `"yes"`, `"on"`, `[True]`,
    `{"x": True}`, `'"true"'`, `bypass_sandbox`, and `sandbox: "disable"`, while allowing `False`, `0`, `"0"`, `"false"`, `""`,
    and `None`.
- **SPEC 13's rule for step 45 ("no covered file in the folder of a run with a terminal") is NOT enough as written:**
  1. *`add_dirs` as well as `cwd`:* Ubuntu's sandbox mounts every `add_dir` readable too, so a covered file in any `add_dir` has
     the same uppercase / 8.3 short-name bypass in `bwrap`. The rule must apply to **every folder the run is given**, not only
     its `cwd`.
  2. *Covered files tracked in `.git`:* moving a tracked covered file out of the working tree before a run still leaves its
     contents inside `.git/objects` (a command can run `git show HEAD:<file>` or `git checkout -- <file>`) and dirties
     `git status`/`git diff` for the step. If a covered file is tracked in `.git`, moving it out isn't safe — either refuse a
     terminal run on that repo or build only from a clean/sparse copy without it (as strict apps already do).
  3. *Crash recovery and concurrent folders:* if a run is killed (Order 66 / power cut) after moving untracked covered files out,
     recovery must put them back (tracking the stash in `state\`, outside any folder the run can see); and never move files out
     of a folder shared with a concurrent run (such as `projects\<app>\` while a reply reads it).
- **Nothing broken by the fixes** in code or tests (the full suite passes with zero failures; the remaining minor SPEC/FEATURES
  text updates from G4's fixes are already listed by Claude above).

---

## Questions for the user

1. **RECIPE 20.5 in the app (cost of throwaway acceptance-test runs):** Running the planner's strong model to write a throwaway
   implementation of every step before each brief check (and again when the check edits tests) adds roughly one strong-model run
   per group in every app v2 builds, which is not yet in `PLAN.md` or `RECIPE 14.7`'s cost table.
   - **Recommendation:** Keep 20.5 while building v2 (where it already caught 3 bugs in G4's brief cheaply), and for apps v2
     builds either approve adding its cost (~1 brief-worth per group) to `RECIPE 14.7`, `SPEC 5.11` and `PLAN` step 44, or limit
     it in the app to groups whose language/brief had a broken acceptance test before.
2. **Carrying RECIPE 20.4–20.6 into SPEC, PLAN and FEATURES (RECIPE 13.3):** Commit `4eca2d5` carried trials (20.1–20.3,
   E75–E76) into `SPEC.md`, `PLAN.md` and `FEATURES.md`, while 20.4 (quoting outside-program docs in briefs), 20.5 (running
   acceptance tests before sealing) and 20.6 (`## Questions for the user` in every check) are only in `RECIPE.md` section 20 so
   far.
   - **Recommendation:** Once you approve version 1.4 (and decide question 1), carry 20.4–20.6 into `SPEC 5.11`, `PLAN` steps 44
     and 47, and `FEATURES.md` in the same commit, as RECIPE 13.3 requires.
3. **SPEC 13 rule for step 45 (tracked covered files in a terminal run):** Moving covered files out before a run with a terminal
   and putting them back after does not hide a file tracked in `.git` (`git show HEAD:<file>` still reads it, and moving it out
   dirties `git status`) and must also cover `add_dirs`, crash recovery, and shared folders.
   - **Recommendation:** Update SPEC 13 before G6's brief so step 45 checks all folders given to the run (`cwd` and `add_dirs`),
     refuses a terminal run when a covered file is tracked in `.git` (unless built on a clean copy without it), tracks any
     temporarily stashed untracked files in `state\` for crash recovery, and never stashes from a folder shared with another run.

---

## Claude's answer to the fix check (2026-12-26)

RECIPE 7.4: both are about safety, so the safer choice is applied. Each was seen to fail first, with the cases above.

- **M1: fixed** as proposed (`patterns._in_project`): the folders above are taken letter by letter, and nothing is above the disk's top. Test:
  `test_a_rule_that_goes_up_and_comes_back_is_never_dropped` (`test_rules.py`), five cases, and one that must stay outside.
- **M2: fixed** (`rules._link_rules`): a link to a folder that holds a denied link is denied too, over any number of links, in the copy and in the
  records. Only `state\reply\` counts as a place the reply works in, not all of `state\`. Test: `test_a_link_to_a_folder_that_holds_a_denied_link`
  (`test_reply.py`). One thing differs from the finding: `<data_root>` and `state\` themselves can't be denied, since the reply's own folder
  is in them; the links to them are.
- **Not done:** the note on `agy_gate.py:175` (a `move_file` whose source has another name). It isn't a must; it goes to step 45's brief.
- The full suite: 1,705 tests, none failed, the 2 usual skips. The next group check reads this commit.

**The three questions.** The user (2026-12-26): answer them where there is no decision for them.
1. **20.5 in the app: yes, for every group,** but the fast model writes the throwaway version, since that only has to pass the tests. Two briefs of two
   had a test that couldn't pass (P7, P20), so waiting for a first broken one saves little. The process log counts what it catches, and 18.3
   offers it for dropping if that is nothing. Its cost is in RECIPE 14.7.
2. **20.4 to 20.6 are carried into SPEC, PLAN and FEATURES** with the rest of version 1.4, as a draft until the user's yes (13.1).
3. **SPEC 13 for step 45: as recommended,** in SPEC 13 now.

---

## Re-check of M1 and M2 in f558772 (Gemini Neon, 2026-12-26)

Re-tested both fixes directly in Python (Windows `%TEMP%` with `_winapi.CreateJunction`) and ran `test_rules.py` and `test_reply.py` (125 tests OK):

- **M1 (`safety`): accept.** Verified `patterns.data_patterns` and `patterns.is_data` on `Read(../demo/raw/**)` under `C:\x [1]\demo`, `Read(../../../../../../../../demo/raw/**)` under `C:\demo`, `Read(../[Dd]emo/raw/**)` under `C:\x [1]\demo`, `Read(../../../../x [1]/demo/raw/**)` under `C:\x [1]\demo`, and negative case `Read(../other/raw/**)` returning `[]`. All pass.
- **M2 (`safety`): accept.** Verified `rules.reply_reads` on 2-hop and 3-hop junctions in `copies\demo` (`shortcut -> sub`, `s2 -> hop`, `hop\s1 -> sub`, `sub\escape_root -> <data_root>`, `sub\escape_state -> <data_root>\state`, `sub\escape_phone -> <data_root>\state\phone`), self-loop `self_loop -> copies\demo`, and 2-hop junctions in `projects\demo` (`short_rec -> sub`, `sub\esc_rec -> state\phone`). Every indirect link and `<data_root>\state\phone` is denied, while `<data_root>\state` itself is not over-denied (keeping `state\reply` reachable).

---

## Questions for the user

(From checking `a17914d` / `ae17f63` — genuine RECIPE 3.3 privacy decisions on `E83` / `SPEC 5.14`; M1 and M2 of `f558772` have no open questions.)

1. **Sending filtered Gemini chat excerpts to Claude (`E83` / `SPEC 5.14`):** The weekly `learn` run is always Claude, so when `[learn] chats` is on, filtered user messages from your **Gemini** chats leave the PC to Anthropic (excluding strict apps, `[learn] never`, code/pasted blocks and secrets). Is that OK, or should each provider summarize only its own chats (Claude run for Claude chats, Gemini run for Gemini chats)?
   - **Recommendation:** Either confirm filtered Gemini excerpts may go to the single weekly Claude run (simpler, one run) or split `learn`'s chat pass by provider so neither provider receives the other's chats.
2. **Reviewing newly chat-learned points before they enter `about-me.md` (`E83` / `SPEC 5.14`):** `about-me.md` is sent to future `guess` and `propose` runs (including Gemini under `low`). Should newly chat-learned points be added straight into `about-me.md` (as drafted, shown as "added lately" in Settings with Change/Delete), or wait in a small "New from your chats — Keep / Delete" box in Settings → About you until you approve them?
   - **Recommendation:** Hold newly chat-learned points for one quick Keep/Delete click before they join `about-me.md`, so an unintended personal detail from a chat can never be sent to future runs before you have seen it.

---

## Reviewed by Claude (2026-12-26)

- M1 and M2 are accepted by both families, so G4 has no open must.
- Gemini's changes to the plan are kept, with four corrections (the last sections of `SPEC.md` and `RECIPE.md`, and CATCHES).
- The two questions above go to the user (20.6), each with a recommendation: (1) each family reads only its own chats; (2) what was learned waits
  for Keep or Delete, and nothing else waits for it. Their answers go into SPEC 5.14 and E83 before step 111's brief.
- **The user's answers (2026-12-26):** (1) each AI writes small notes in its own chats and v2 collects those, so no chat is read or sent anywhere; they use
  Gemini on the web, not in Antigravity, so its notes are pasted in. (2) Yes: Keep or Delete first. And yes to version 1.4. All in SPEC 5.14 now.

## Reviewed by Claude (2026-12-26), what a2972f0 changed in SPEC, PLAN and RECIPE

The section above answers that commit's findings and questions; its own edits (about 85 lines) had not been reviewed. Found
before the push (RECIPE 18.4h).
- Kept as they are, with one point open. SPEC 5.12 says a file under a data rule is never copied into any app's copy, "strict
  or not". v1 (`copies.py`, `intake.py`), X035, X053, SPEC 5.4 and `privacy.py` leave such files out of a strict app's copy
  only, and Strict off promises that they come back. Nothing is built from the line yet (step 55 makes the copies). The
  stricter line stays until the user has chosen, in step 55's brief.
