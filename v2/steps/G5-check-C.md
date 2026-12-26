# Group check of G5 — Part C: the web server, the page's base and the map (steps 62, 72, 77, 78)

Checked by **Gemini Neon** (2026-12-26) under E38, `v2\RECIPE.md` (version 1.4) sections 4.2, 7, 19 and 20.4–20.8, and `v2\steps\G5-check-prompts.md` (Part C).

- **Scope:**
  - Process, specs and reports: `v2\RECIPE.md` (4.2, 7, 19, 20.4–20.8), `v2\steps\G5-brief.md` (top + step 36), `v2\steps\S2-brief.md` (whole, including "Calls made in this brief" and "Settled after each step"), `v2\steps\62-report.md`, `72-report.md`, `77-report.md`, `78-report.md` (calls and doubts read first), `v2\steps\CATCHES.md`, `v2\SPEC.md` (2, 3, 4.5, 8.1–8.5), `v2\FEATURES.md` (new E-lines).
  - Production code (read in the requested order): `v2\thinkerer\web\server.py`, `routes.py`, `site.py`, `run_web` in `v2\thinkerer\__main__.py`; `v2\web\src\dom.ts`, `markdown.ts`, `app.ts`, `address.ts`, `parts.ts`, `main.ts`, `pages.ts`, `views.ts`, `styles\base.css`, `v2\web\build.sh`, `tsconfig.json`; `v2\thinkerer\web\views\map.py`, `v2\web\src\pages\app.ts`, `v2\web\src\map\{model,card,edit,camera,looks,plain,stage,layout,arrows,board,palace}.ts`, `v2\web\src\styles\{map,board,palace}.css`.
  - G5/S1 integration read for cross-checking: `v2\thinkerer\store\{files,apps,ideas,work}.py`, `v2\thinkerer\flows\{maps,approval,privacy,reads}.py`.
  - Tests and tools read: `v2\tests\test_web_{server,routes,build,shapes,map,browser}.py`, `webfixtures.py`, `webpreview.py`, `v2\tests\acceptance\test_step{62,72,77,78}.py`, `v2\web\tests\*.ts`, and commit `ac1c8b8` (`test_claude.py`).
  - Left out (per prompt): `v2\web\static\` and `v2\web\fixtures\*.json`. **`static\` matches `src\`:** verified by `v2\web\build.sh --check` (run inside `test_web_build.py` and `test_step72.py`, exit 0, zero diffs or extra/missing files).
  - Commands run: `python v2/tests/run_all.py 12` (**OK: 2635 of 2635 tests ran, 3 skipped, 0 of 165 parts failed, 78 s**), plus throwaway verification scripts in temp folders (real server on free ports, Ubuntu Node, headless Edge, and 14 single-rule mutations in a temp copy).
- **Summary:** **3 must (2 `safety`)**, **4 should**, **4 nit**. No repository file was changed except this check file; no commit was made.

### Per-step breakdown

| Step | Must | Should | Nit | Notes |
|---|---:|---:|---:|---|
| 62 (The server) | 0 | 3 (`S1`, `S2`, `S3`) | 1 (`N1`) | Security headers, Host/Origin/token/body-drain order and `file_of` hold up well; gaps are half-approved apps in `routes.py`, junctions in `static_file`, and 3 untested security guards (`S3`) |
| 72 (TypeScript build & base) | 2 (`M1`, `M2`; both `safety`) | 0 | 0 | `el` / `markdown` XSS and link defenses are strong; two real form-state bugs in `dom.ts` (`\r\n` normalization on `<textarea>` causing old-text revert/overwrite on Save, and `<select>` without `value` never setting `crossed`) |
| 77 (The map stage) | 1 (`M3`) | 0 | 2 (`N2`, `N3`) | `stage.ts` pushes URLs without syncing `app.ts`'s `shown`, so the 10s poll fires an unneeded `load()` that races with map form saves and reverts the UI/box to stale pre-action text |
| 78 (The map's look) | 0 | 1 (`S4`) | 1 (`N4`) | Layout, arrow routing, board and palace hold up even on 120-part cyclic maps in real Edge; only missing a `1e999`/`Infinity` test for `remembered()` |

*(Commit `ac1c8b8` — one-line timing adjustment in `test_claude.py`: 0 must, 0 should, 0 nit.)*

---

### Rulings on doubts in reports 62, 72, 77 and 78

- **Step 62 (`62-report.md`):**
  - *Waiting proposal about an app sent away too early by `moved` (settled by conductor):* **Accepted** — `routes._is_idea` and `_app_of_idea` keep unapproved (`PROPOSED`/`REVISE`/`REJECTED`) app proposals on `/idea/<key|stem>` and redirect only once `APPROVED`.
  - *`moved` trusting `inbox.json`'s `app` written before approval (settled by conductor):* **Accepted** — `_app_of_idea` checks `any(p.status != "APPROVED" for p in proposals)` first.
  - *S055 pinned without a test (moved to step 63 in PLAN's appendix):* **For a later step** (step 63; already listed in `S2-brief.md` "Changes other files need").
  - *File sizes (`server.py` 554 lines, `routes.py` 228):* **Accepted** — well under the 1,500-line gate and clearly structured.
  - *Stopping (idle or Ctrl+C) doesn't wait for an in-flight request (`daemon_threads = True`):* **For a later step** (step 63/70) — safe while action tables are empty, but once POST actions write files, journal entries and git commits, shutdown should wait briefly for active POST handlers (or track active requests) before exiting.
- **Step 72 (`72-report.md`):**
  - *`#...` addresses not scrolled to (settled by conductor via `Env.arrived`):* **Accepted** — verified in `app.ts:261-263`, `main.ts:49-55`, and real Edge (`test_web_browser.py`).
  - *Focus not moved to `#page` after navigation (settled by conductor via `Env.arrived`):* **Accepted** — verified in `main.ts:53`.
  - *`el` letting `srcset`, `poster`, `ping` pass (settled by conductor via `DROPPED_ATTRS`):* **Accepted** — verified in `dom.ts:36, 73`.
  - *`select multiple` sends first choice only (no page uses one):* **Accepted** (for a later step only if a multi-select is ever added).
  - *Two `messageBox`es with identical action, target and fields on one page would share an `id`:* **Accepted** — don't render two identical message boxes on one page (also note `messageBox` strips only `h` from its key).
- **Step 77 (`77-report.md`):**
  - *Live refresh gives typed words the new hash, letting Save overwrite newer text (settled by conductor via `crossed`/`uncross`):* **Must (`safety`) (`M1`, `M2`)** — the fix works for LF `<input>`/`<textarea>`, checkboxes and `<select value=...>`, but fails on Windows CRLF `<textarea>`s (`M1`) and on `<select>` without a `value` attribute (`M2`).
  - *`app.ts` still holds the old address after a map move, so the next poll fetches the view once more:* **Must (`M3`)** — combined with the next doubt, it is not merely an extra request.
  - *That poll counts as a new wish, so an action pressed while it is in flight isn't drawn from its answer:* **Must (`M3`)** — `send()` calls `forget(form)` before returning early, reverting the box and card to stale pre-action text while displaying `"Saved."`.
- **Step 78 (`78-report.md`):**
  - *A board wider than the window is cut at the right because zoom floors at `0.62` (as v1):* **For a later step** (step 80 / user taste; follows S2-brief rule 10 and SPEC 8.5).
  - *Long chains make long boards (264 px between columns):* **Accepted** — required by SPEC 8.5 and S2-brief rule 2.
  - *Two arrows routed round the same parts can share a stretch of lane:* **Accepted** — known trade-off; distinct side offsets are a clean optional follow-up.
  - *120-part board arrow timing (~3 ms avg / ~11 ms worst, ~400 ms on drop):* **Accepted** — verified 120 parts + 121 arrows build in 270 ms in Node and render cleanly in real Edge.
  - *Mind palace physics compared by eye with v1's code, not against a screenshot of v1:* **Accepted** (visual comparison with a live window belongs to the first headed check noted in S2-brief).
  - *Not from this step: `test_claude.Ends` (step 24) flaky Windows temp cleanup once:* **Accepted** (outside Part C; passed in `run_all.py 12`).

---

## Must findings

### M1. Editing a Windows CRLF `<textarea>` across any redraw reverts it to the old text on Save and silently overwrites the saved text on the next Save
- **Severity:** `must` (`safety`)
- **Step:** 72 (directly affects Step 77's `"The map as text"` and every future document edit form on Windows)
- **File:** `v2/web/src/dom.ts:177-186` (interacting with `v2/web/src/app.ts:385, 396, 403`)
- **Concrete case (verified live in real headless Edge against a real server on a temp folder):**
  1. A form has `<textarea name="text" value="line 1\r\nline 2\r\n">` (as Windows `MAP.md`, `about-me.md`, or proposals keep CRLF line endings; `views/map.py:191` sends `text` verbatim).
  2. On initial render (`fresh=true`), the browser normalizes `ta.value` to `"line 1\nline 2\n"`, so `dom.ts:183` stores `record.value = "line 1\nline 2\n"`.
  3. The user types `"line 1\nline 2\nline 3"`.
  4. Any redraw happens before Save (e.g., a 10s `/api/live` poll, or clicking a part on the map — **even when the server text has not changed**). Because the box is dirty (`follows === false`), `dom.ts:183` runs `record.value = follows ? node.value : want`, storing the **unnormalized** string `"line 1\r\nline 2\r\n"` in `record.value`.
  5. The user clicks Save. The server saves `"line 1\nline 2\nline 3"` (as CRLF) and returns 200 OK `"Saved."` with the new text and hash `h2`.
  6. `app.ts:385` calls `forget(form)` before `draw()`. `forget` assigns `box.value = record.value` (`"line 1\r\nline 2\r\n"`), which Edge normalizes to `"line 1\nline 2\n"`.
  7. `app.ts:396` then calls `draw()` → `dom.ts:179`: `before.value` (`"line 1\nline 2\n"`) !== `record.value` (`"line 1\r\nline 2\r\n"`) and !== `want`, so **`follows` is `false`**. `dom.ts` refuses to put the newly saved text into the textarea, **reverting the textarea to the pre-edit text `"line 1\nline 2\n"`** and setting `record.crossed = true` — which `app.ts:403`'s `finally` (`uncross(form)`) immediately erases!
  8. On the next Save press, no `CROSSED` warning is shown and the form posts `{"h": "h2", "text": "line 1\nline 2\n"}`, **silently overwriting the newly saved text with the old pre-edit text**.
  - Observed Edge output: `initial: "line 1\nline 2\n"`, `afterType: "line 1\nline 2\nline 3"`, `afterSave: "line 1\nline 2\n"`, `noticeAfterSave: "Saved."`, `noticeSecondSave: "Saved."`, server received `[{'h': 'h1', 'text': 'line 1\nline 2\nline 3'}, {'h': 'h2', 'text': 'line 1\nline 2\n'}]`.
- **What to fix:** Normalize `want` to match DOM control value normalization when comparing with `before.value` and storing `record.value` (for `<textarea>`: `\r\n` and `\r` → `\n`; for single-line `<input>`: strip `\r`/`\n`), and in `forget(form)` sync `record.value = box.value` after assigning `box.value`. Add a real-Edge regression test in `test_web_browser.py` with CRLF text.

### M2. `<select>` without a `value` attribute never sets `record.crossed`, silently overwriting a concurrent server-side change
- **Severity:** `must` (`safety`)
- **Step:** 72
- **File:** `v2/web/src/dom.ts:151, 176-188`
- **Concrete case (verified in Node against `dom.ts` + `app.ts`):**
  1. A form renders `<select name="choice">` whose default is set via `<option value="x" selected>` (no `value` attribute on `<select>`, as in `test_web_browser.py:30`), with `h = "h1"`.
  2. The user selects `"z"`.
  3. A live refresh arrives where the server changed the default to `<option value="y" selected>` and bumped `h` to `"h2"`.
  4. `wantedValue(tree)` (`dom.ts:151`) returns `null` when `<select>` has no `value` attribute, so `dom.ts:180-183` is skipped completely: `dom.ts:188` restores `node.value = "z"`, **leaving `record.crossed = false`** while updating `h` to `"h2"`.
  5. Submitting the form sends `{"action": "save", "fields": {"h": "h2", "choice": "z"}}` with notice `"Saved."` and **no `CROSSED` warning**, silently overwriting `"y"`.
  *(Step 77's `map.move` passes `value: p.parent` on `<select>` so it is unaffected; any `<select>` built with `<option selected>` only is affected.)*
- **What to fix:** In `wantedValue(tree)` for `<select>` without a `value` attribute, derive the wanted value from the child `<option>` with `selected` (or the first `<option>`'s `value` / text), matching `FElement.value` in `test_step72.py`. Then `<select>` tracks `record.given`, `record.value`, and `record.crossed` uniformly. Add a test in `app.test.ts` and `test_web_browser.py`.

### M3. Map navigation desynchronizes `app.ts`'s `shown`, causing the 10s poll to start an unnecessary `load()` that races with map form saves and reverts the UI to stale pre-action data
- **Severity:** `must`
- **Step:** 77 (interacting with Step 72's `app.ts`)
- **File:** `v2/web/src/app.ts:295, 368-398`, `v2/web/src/map/stage.ts:311`
- **Concrete case (verified in Node against `app.ts` + `stage.ts`):**
  1. Open `/app/Demo?tab=map` (`shown.at` is `{page: "app", query: {name: "Demo", tab: "map"}}`).
  2. Click part `a` on the map: `stage.ts:311` calls `tools.push("/app/Demo?tab=map&part=a")`, changing `env.here()` while `app.ts`'s `shown` stays at `/app/Demo?tab=map`.
  3. Edit `line` in `"Change this part"` from `"old line"` to `"new line"`.
  4. The 10s poll (`tick()`) runs with `/api/live` unchanged (`"1"`). Because `viewUrl(address(env.here())) !== viewUrl(shown.at)` (`app.ts:295`), `tick()` starts a full `load("/app/Demo?tab=map&part=a", "stay")` (`++wish`, so `settled !== wish` while in flight).
  5. While that `load()` is in flight, the user clicks Save (`map.edit`). `send()` posts `{at: "/app/Demo?tab=map", ...}` (stale `at`, missing `&part=a`), the server saves `"new line"` and replies 200 OK `"Saved."` with the new map, and the pre-action `load()` also finishes with `"old line"`.
  6. `app.ts:385` calls `forget(form)` (reverting the edit box to `"old line"`), then exits early at `app.ts:386` (`!then.settled || generation !== then.generation`) **without drawing the action's response or refreshing**.
  - Observed result: `notice: "Saved."`, `finalBox: "old line"`, `cardHasNewLine: false`, `cardHasOldLine: true`, `postAt: "/app/Demo?tab=map"`.
- **What to fix:** Keep `app.ts`'s `shown` in sync when an island pushes a same-page address (e.g. a method on `App` or syncing `shown` inside `env.push` / when `identity` matches so `tick()` doesn't treat `?tab=map&part=a` as a new page load and `send()` sends the real current `at`), and in `send()` do not call `forget(form)` when returning early without applying or refreshing the action's result. Add a test in `app.test.ts` / `map-stage.test.ts`.

---

## Should findings

### S1. `routes.py` treats half-approved apps (`app.approving` set, Step 36) as existing apps at `/app/<name>` before copying and privacy setup finish
- **Severity:** `should`
- **Step:** 62 (G5 step 36 integration)
- **File:** `v2/thinkerer/web/routes.py:80-81, 127-132`
- **Case (verified on a temp folder):** If `flows/approval._approve_new` crashes right after `_start` (creating `projects\<name>\app.json` with `"approving": {..., "copied": false}`, before `_copy_into_app` runs `rules.start_strict` or copies the proposal, timeline, wishes, attachments and work), `routes.there(ctx, Address("app", {"name": name}))` returns **`True`** while `routes.moved(ctx, Address("idea", {"key": stem}))` returns **`None`**. Both `/idea/<stem>` and `/app/<name>` resolve as 200 at once, exposing a half-built app folder (with no `rules.json` yet even when `strict_from` is non-empty).
- **What to fix:** Decide and enforce one consistent rule for `app.approving` across `routes.there`/`routes.moved` (e.g., exclude `a.approving is not None and not a.approving.get("copied")` from `_app_names`, keeping it reachable once `copied` is true so a crash after `unlink(original)` still redirects `/idea/<stem>` to `/app/<name>`). Add a test in `test_web_routes.py`.

### S2. `server.static_file` follows Windows directory junctions and symlinks inside `static/`
- **Severity:** `should`
- **Step:** 62
- **File:** `v2/thinkerer/web/server.py:376-389`
- **Case (verified on a temp folder on Windows):** Created an unprivileged Windows junction `static\junc -> outside_dir` holding `leak.js`. `GET /static/junc/leak.js` returned **`200 OK`** with the outside file's bytes, because `static_file` checks `part in os.listdir(here)` and `here.is_file()` without checking `here.is_symlink() or here.is_junction()` or calling `files.safe`. *(Lower risk than `attachments\` because `static\` is committed code, not user/run data, hence `should`.)*
- **What to fix:** Reject `here.is_symlink() or here.is_junction()` at every path step in `static_file` (or validate with `files.safe` after the exact-case `os.listdir` walk) and add a junction test in `test_web_server.py`.

### S3. Three security checks in `server.py` and `routes.py` have no test that fails when they are removed
- **Severity:** `should`
- **Step:** 62
- **File:** `v2/thinkerer/web/routes.py:229`, `v2/thinkerer/web/server.py:456-459`, `v2/tests/test_web_routes.py`, `v2/tests/test_web_server.py`
- **Evidence (mutation tests in a temp copy — all 3 survived the full unit + acceptance suite):**
  1. `routes.manual_of`: replacing `_file(ctx.projects_dir, [name, "MANUAL.html"])` with a direct path check (dropping `files.safe`, allowing a junction/symlink `MANUAL.html` to serve `ideas\about-me.md`) passed every test.
  2. `server.check_sender`: dropping `len(origins) != 1` (allowing duplicate `Origin` headers) passed every test.
  3. `server.check_sender`: dropping `len(tokens) != 1` (allowing duplicate `X-Token` headers) passed every test.
- **What to fix:** Add a Windows junction test for `/manual/<app>` in `test_web_routes.py` and duplicate `Origin` / `X-Token` header tests in `test_web_server.py`.

### S4. `board.ts:remembered()` has no test for non-finite saved coordinates (`1e999` / `Infinity`)
- **Severity:** `should`
- **Step:** 78
- **File:** `v2/web/src/map/board.ts:138`, `v2/web/tests/board.test.ts`
- **Evidence (mutation test in a temp copy — survived):** Replacing `Number.isFinite(spot?.x) && Number.isFinite(spot?.y)` with `typeof spot.x === "number" && typeof spot.y === "number"` passed every Node and acceptance test because existing tests only passed a string (`{"x": "far"}`) and broken JSON, never `{"a": {"x": 1e999, "y": 0}}` (which `JSON.parse` decodes as `Infinity`).
- **What to fix:** Add a `1e999` (`Infinity`) saved-position case to `board.test.ts`.

---

## Nit findings

- **N1 (`nit`, Step 62) — `v2/thinkerer/web/server.py:487`:** `Handler.after` logs `self.path.partition('?')[0]` while `Handler.serve` (`server.py:284`) uses raw `requestline` (`path`); harmless because `after` only runs for validated `/api/act` and `/api/attach/...` paths.
- **N2 (`nit`, Step 77) — `v2/web/src/map/stage.ts:177, 326-331`:** `toggleBig` changes `title` between `"Fill the window"` and `"Back into the page"` while leaving `aria-label` fixed as `"Fill the window"` (fine with `aria-pressed`, minor tooltip/label inconsistency).
- **N3 (`nit`, Step 77) — `v2/thinkerer/web/views/map.py:156`:** Changing only `# Map: <title>` or blank lines yields `maps.compare(...) == []` and displays `"Only the order of parts changed: saving changes nothing else."` (matches S2-brief rule 1 literally).
- **N4 (`nit`, Step 78) — `v2/web/src/map/palace.ts:550-555`:** Unlike `board.ts:498-501`, if live data adds or removes a card while the user is dragging one in Mind palace (`drag !== null`), `glide(400)` animates all notes including the held card.

---

## Answers to the six questions asked of Part C

1. **Can another page in the user's browser, or another program on the PC without the token, read anything or press anything?**
   - **Another browser page:** **No.** Blocked by exact single-header `Host` (DNS rebinding), exact single-header `Origin` + `X-Token` (`secrets.compare_digest`) + `Content-Type` on POSTs, `Cross-Origin-Resource-Policy: same-origin`, `X-Content-Type-Options: nosniff`, `Cache-Control: no-store`, `frame-ancestors 'none'` (`'self'` on `/manual/`), no `Access-Control-*` headers, and `MANUAL_CSP`'s scriptless opaque-origin `sandbox`.
   - **Another local program without the token:** **Cannot press anything** without the token (POST returns 403 `token`). It **can read every `GET` endpoint** (`/`, `/api/view/*`, `/api/live`, `/health`, `/app/*/file/*`, `/manual/*`) with `Host: 127.0.0.1:<port>` — and since `GET /` and `GET /api/view/*` return the session token, a local process running as the same user can fetch `/` first to obtain the token (inherent to a passwordless localhost UI; such a process can already read `<data>\` on disk).
2. **Can text that a run wrote become an element, a script, or a link that leaves the app unseen?**
   - **No.** `el()` enforces case-insensitive tag/attribute allow/deny rules, rejects control characters/`//`/`\`/bad schemes, forces `target="_blank" rel="noopener noreferrer"` on external `<a>` and `sandbox` on `<iframe>`, and brands trees with a private `WeakSet` so JSON objects can never render as elements. `markdown.ts` outputs `el()` trees and plain text only; `server.py` forces `Content-Disposition: attachment` + `application/octet-stream` + `nosniff` on HTML/SVG attachments and isolates manuals under `MANUAL_CSP`; `test_strict` enforces zero `innerHTML`/`eval`/`document.write`.
3. **Can a path in an address reach a file it shouldn't?**
   - **Data files (`file_of`, `manual_of`):** **No.** Verified against private app `rules.json`/`app.json`/`MAP.md`/`work\*\repo\`/`work\requests\repo\`/`copies\`, `state\`, `ideas\about-me.md`, `projects.toml`, symlinks/junctions, case mismatches, trailing dots/spaces, NTFS `:` streams, and reserved device names (`con`, `nul`).
   - **Static files (`static_file`):** **Yes via a junction/symlink inside `static\` (`S2`)** — verified with a Windows junction.
4. **Can what the user typed be lost, sent twice, sent to another app, or put an older text over a newer one?**
   - **Sent twice or to another app:** **No** (verified `sending` dedup, `clearPage()` on identity change, `signature()` keying on `data-target`/`data-act`/`name`/`type`).
   - **Lost or older text over newer:** **Yes — see `M1`, `M2`, and `M3`** (CRLF `<textarea>` revert/overwrite on Save, `<select>` without `value` missing `crossed`, and map `tick()`/`load()` racing with `send()`).
5. **Does the map hold with odd maps (loops, 120 parts, very long names, unreadable map)?**
   - **Yes.** Verified in Node and real Edge: 120-part cyclic map (`p119 -> p0`, `p50 <-> p10`, duplicate edge, 100-char names) built in 1.2 ms in Python, 270 ms in Node (`board`), and rendered all 120 cards in both `board` (121 arrows) and `palace` in real Edge with zero console/CSP errors; `map-long-names`, `map-odd-names` (`<script>`, RTL, emoji, `constructor`), and broken/empty/deep/>1M-char maps all degrade cleanly.
6. **Do these steps fit what G5 changed meanwhile (`maps.py`, private app step 40, half-done approval step 36)?**
   - **`maps.py` (step 49):** Fits cleanly (`parse`, `compare` with `intro`/`other`, multiple connections between the same `(a, b)` pair, `walk`/`progress`/`steps_of`/`part_tag`/`strip_tags`; see `N3` for title-only draft text).
   - **Private app (step 40):** Fits cleanly (never exposes `rules.json`, `copies\`, `work\*\repo\`, or `projects.toml`; tolerates `refresh_copy`/`strict_from` and broken `projects.toml`).
   - **Half-done approval (step 36):** Mostly fits (`moved` keeps unapproved proposals at `/idea/<stem>` and handles audit setups/app proposals), with one rough edge (`S1`: `/app/<name>` returns 200 while `app.approving` has `copied: false`).

---

## Checked and found right

- **Full test suite & `static\` sync:** `python v2/tests/run_all.py 12` passed (**2,635 tests ran, 3 skipped, 0 failed**, including `mypy --strict`, `build.sh --check` via WSL `tsc 7.0.2` and `Node 26.14`, `webfixtures.stale() == []`, all 4 acceptance test suites, and real headless Edge browser tests).
- **Mutation tests that killed their mutants (10 of 14 caught):** case-sensitive `static_file` (`M3`), `already_running` `data_id` check (`M4`), `attached` `Content-Disposition: attachment` for HTML/SVG (`M6`), `note_error` omitting query strings (`M7`), `file_of` refusing moved idea attachments (`M8`), `dom.ts:force` removing mixed-case duplicate attributes (`M9`), `dom.ts:signature` including `data-target` (`M10`), `app.ts:send` enforcing `crossed(form)` (`M11`), `markdown.ts:target` rejecting control characters (`M12`), and `app.ts:send` duplicate-press guard (`M14`).
- **Quoted external docs (RECIPE 20.4):** Code matches all six quoted behaviours in `S2-brief.md` (`style.setProperty` without `'unsafe-inline'`, `Origin` on POST, `CORP: same-origin`, Node native TS `.ts` imports + `erasableSyntaxOnly` + `tsc` `rewriteRelativeImportExtensions`, raw `requestline` reading for `//`, and `in_edge` stripping `__COMPAT_LAYER`).
- **Contract between Python and TypeScript:** `webfixtures.py` (`shapes_of`, `types_of`, `problems`), `src\views.ts`, `SHAPES.json`, `ROUTES.json`, and `tests\shapes.ts` agree across both languages with zero stale files.
- **Map geometry and styles:** Board column/vertical clearances (`ACROSS = 264`, `max(h)/2 + 22 + scatter`), ghost separation (`>= 180` across, `>= 40` vertical), smooth Bézier obstacle-avoiding arrows, label placement off parts/labels/lines, and `.mp-stage`/`.mp-under` CSS scoping all verified.

---

## Not verified

- **Manual interactive browser / headed visual checks:** Real pointer capture and touch pinch on a physical screen, travelling SVG `<animateMotion>` dots, animated board-to-board flights, Mind palace interactive card dragging, and visual comparison of Mind palace against v1's screenshots (headless Edge tested DOM, events, layout, CSS policy, and static rendering only).
- **Windows-specific edge cases not exercisable without elevated privileges or extra setup:** File-level NTFS symlinks (blocked by `WinError 1314` without admin/Developer Mode; Windows directory junctions were tested instead), `pythonw.exe` real MessageBoxW display, and `test_web_build.py` skip path on a machine without WSL.
- **Unbuilt G9 integration:** `Site.views`/`actions`/`attach`/`side`/`live` tables are still empty until steps 63–70; end-to-end tests used stub sites and `webpreview.py` fixtures.
- **Skipped reading (per prompt):** `v2\web\static\*` (compiled output; verified byte-equivalent to `src\` via `build.sh --check`) and `v2\web\fixtures\*.json` (generated fixtures; verified against `SHAPES.json` and `webfixtures.stale()`).

---

## Questions for the user

none

---

## Claude's answers (2026-12-26)

By Claude Opus 5.6 (the fixer). M1 to M3 and S1 to S4 are **fixed**, so are N3 and N4; N1 and N2 stay as they are. Each new test was seen to
fail: on the code before the fix, or with the one line taken out in a throwaway copy. The whole suite after the last change:
2,662 tests, none bad, 3 skips.

### M1: fixed
- **What changed** (`dom.ts`, `drawBox` and `shownBy`): your words are held against what the box *shows*, never against what the page gave it.
  Only an element can say what it makes of a value, so when a box holds your words a second, unseen one is drawn from the same tree and
  asked. That covers every box that cleans its value: a textarea's line ends (a lone `\r` too), one-line boxes, numbers, dates, and a
  select whose wanted choice has no option. `forget` also takes over what the box shows after it was set, and ends `crossed`.
- **Near relatives found:**
  - **Half a number or date** (`-`, a date without its year) has the value `""`, so it looked untouched and the next drawing wiped it. It counts as
    your words now (`validity.badInput`).
  - **Radios:** when the page ticked another one, the browser unticked yours, without a word. The radios of a form are now set together at the end of
    a drawing (`choose`): yours stays, and the next press says that the page changed.
- **Tests:** in real Edge with CRLF text, `test_web_browser.py`, `test_words_on_a_page_drawn_again`; in Node, `app.test.ts` "a Windows text that was
  drawn again under your words is saved once, and stays the new one", and `dom.test.ts` "a box is held against what it shows, not against what it
  was given", "half a number or date stays, and is told of like any other" and "a radio you ticked stays when the page ticks another one".
- **Seen to fail:** all of them on the old code. In Edge the box went back to `line 1\nline 2\n` under "Saved.", as the finding says; so did the
  one-line box, the number, the date and the select without its option.

### M2: fixed
- **What changed** (`dom.ts`, `drawBox`): a select without a `value` is watched like any other box: what its options choose is what an unseen one
  drawn from the same tree shows. When the option you chose is gone, the select stays empty (nobody chooses for you) and the next press says so.
- **Tests:** `app.test.ts` "a choice made on an older choice is said once, not sent", `dom.test.ts` "a select whose options say what is chosen", and the
  Edge test of M1.
- **Seen to fail:** all three on the old code: it sent "x" over "y" without a word.

### M3: fixed
- **What changed:**
  - **`app.ts`, `App.moved(url)`, new:** an island says that it shows another place of its page. It pushes the address and `shown` knows it, so the poll
    asks for nothing and an action sends the real `at`. `pages\app.ts` gives it to the stage as its `push`. An address of another page is a real
    change of page and loads.
  - **`back`:** Back and Forward to where an island has been on this page only move `shown` (the stage follows them itself). Every other address loads, also once
    the island is gone or another page was between.
  - **`refresh` and `load`** draw for the place where the island is by the time the answer comes.
  - **`send`:** the box is emptied right before the page is drawn as it is after the action, never earlier (`clean`). When the answer can't be drawn, the page is asked
    for again: at once, or when the load on its way ends, or at the next poll (`owed`). Until then the box keeps your words.
- **Tests** (`app.test.ts`): "an island's move is no new page, for the poll, an action, Back and Forward", "an island that moves while the page is on its way
  stays where it went", "Back to where an island was, once the island is gone, is a page again", "saved while the page is on its way, the box never
  shows the words from before", "saved, but the page can't be had: the words stay until it can", "words added while another's change came in are still
  said of when the answer isn't drawn". In Edge, `test_a_map_in_use` now looks at the place each action was sent from.
- **Seen to fail:** the two about saving on the old code, the Edge test too (no `part` in what was asked for). The others with one line out each: `shown` not set,
  `places` not looked at or not cleared, the older place drawn, no refresh after the load, no poll of what is owed, `uncross` in any case.

### S1: fixed
- **What changed** (`routes.py`, `_apps`, `_app_of_idea`): an app with `approving` is there only once that says `copied`. From then on its idea leads to it, by the mark
  itself: the link isn't written yet then, and the original still says PROPOSED. (Without this second half both pages would have stood after `copied`.)
- **Test:** `test_web_routes.py`, `test_one_page_at_every_point`: a real approval that stops at each of its writes and removals in turn; every time exactly one of the two pages is
  there, with its files.
- **Seen to fail:** without the filter, without the mark, and with an app that is there only when all is done.

### S2: fixed
- **What changed** (`server.py`, `static_file`): a symlink or junction at any part of the path below `static\` is a 404.
- **Test:** `test_web_server.py`, `test_no_link_in_static_is_followed` (a junction at the top and one inside a folder; symlinks where the PC lets them be made; this one
  doesn't). **Seen to fail:** without the check.

### S3: fixed, with tests only
- `test_web_routes.py`, `test_a_manual_that_is_a_link` (an app's folder that is a junction; a linked `MANUAL.html` where the PC lets one be made), and `test_web_server.py`,
  `test_a_header_sent_twice` (two Origins, two tokens, in both orders, alike, and none).
- **Seen to fail:** with each of the three rules taken out; for Origin also with the last one counting.

### S4: fixed, with a test only
- `board.test.ts`, "a remembered place that is no finite number is none" (`1e999`, `-1e999`, `null`). **Seen to fail:** with `typeof … === "number"`.

### N1: not changed
- `after` runs only when the raw path was exactly `/api/act` or began with `/api/attach/`, and for those `self.path` is the same text.

### N2: not a problem
- The button says with `aria-pressed` whether it is on, so its name must stay the same: "Back into the page, pressed" would say the opposite. The title is for the mouse.

### N3: fixed for the title
- `views\map.py`, `_draft`: a changed title is a line of its own (`renamed the map "Garden" to "Yard"`). Test: `test_web_map.py`, `test_drafts`. Seen to fail without it. A draft that differs
  in empty lines only still says "Only the order of parts changed"; that nothing else changes is true.

### N4: fixed
- `palace.ts`, `update`: while you hold a card, the web settles around it (`run`) and no glide moves the card. Test: `test_web_browser.py`, `test_the_board_in_use`. Seen to fail on the old code: the
  card didn't follow the hand for the 400 ms of the glide.

### Doubts
- **`safety`:** a `select multiple` isn't watched: a choice made on an older one would go out without a word, and only its first choice is sent anyway. No page has one; step 73 or later must not add one
  without building both.
- **`safety`:** `static_file` doesn't refuse a `static\` that is itself a link, since the program's own folder may lie behind one. Whoever can replace that folder can replace the program.
- **`safety`:** "This changed while you were writing" can be said once too often: when the text changed only in what the box doesn't show (line ends, say), or when your own save couldn't be drawn and you had
  typed on. Nothing is lost by it; one more press sends.
- While the page can't be fetched after a save, the box keeps the sent words under "Saved.". Pressing again sends them again: an edit is refused or saves the same, a message would be there twice.
- When an action's answer isn't drawn (you went elsewhere, or two were on their way), there is one more request.
- Mind palace's frames were tested in Edge with a timer in place of the browser's frames, which it doesn't draw without a window.

### Unit tests that changed
- No rule of an old test ended. Three tests ask for more than before: `test_a_map_in_use` (the place of each action), `test_the_board_in_use` (a part that comes while you hold a card, N4) and `test_drafts` (the
  title, N3). `test_web_build.py` names the new page tests.
- `dom-fake.ts`, the small page of the tests, now cleans values, chooses options and unticks radios as Edge does; the Edge test of M1 holds it to that.

### Sentences these fixes make untrue (for the conductor)
- **S2-brief, step 62, rule 2:** "the app is one of `apps.apps(ctx, sync=False)` with exactly this name": and not one whose `approving` doesn't say `copied` yet.
- **S2-brief, step 62, rule 4:** add: an app whose `approving` says `copied` has its idea already, also while the original still says PROPOSED; before `copied` the idea keeps its page.
- **S2-brief, step 62, rule 13:** add: a link or junction at any part of the path is a 404.
- **S2-brief, step 72, rule 5:** "only while they still are what was drawn last": as the box shows it, not as the page gave it; half a number or date counts as typed; the radios of a form go together; a choice whose
  option is gone leaves the select empty and is said.
- **S2-brief, step 72, rule 7:** `App` also has `moved(url)`. "The form resets to what the new view gives": right before that view is drawn; until then it keeps the words, and a page that couldn't be drawn is asked
  for again. "A slow page or action never draws over the one you went to since" still holds: it asks for the page you are on.
- **S2-brief, step 77, rule 1:** `draft` has a line for a changed title before `maps.compare`'s.
- **S2-brief, "Settled after each step", step 77:** "one more request after a move" is no longer so.

### For the conductor
- **Steps 63 and 66:** a list of apps made with `apps.apps` alone would show an app that is still being copied, with a link that is a 404. Use `routes`' rule there too.
- **Step 75 and later:** an island that changes the address itself calls `app.moved`, not `env.push`, and must follow Back to those places itself.
- Nothing here needs the user.
