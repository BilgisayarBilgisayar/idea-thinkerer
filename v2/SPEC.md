# Idea thinkerer v2: the design

Written for the builders of v2 (Claude, who builds, and Gemini, who checks), and for the user where
they want the detail behind `GUIDE.md`. It follows V2-PROMPT.md. `FEATURES.md` lists every behaviour v2
keeps, changes or (with the user's yes) drops; this file says how v2 is shaped to do them. `PLAN.md`
gives the order of the work.

Where this file and a "keep" line in FEATURES.md seem to disagree, the line wins: v2 keeps what the
user sees and does, and this file only reshapes the inside.

**The user's answers.** The user answered GUIDE.md's "Before you approve" on 2026-12-17, and this file
follows them: a choice marked *(D…)*, *(O…)* or *(F…)* is built as FEATURES.md's table and E lines say.
Every item is answered; none is left open.

**The build recipe.** `v2\RECIPE.md` (approved by the user on 2026-12-19) is the one home of the process: who
plans, builds and checks, in what order, what each step must pass, and what happens when something fails. It
holds both for building v2 by hand and for every app v2 builds. This file says only how the app carries it
out: its phases (5.4), players and checks (5.5), and records (5.11). FEATURES.md's E39–E64, E67–E70
and E75–E89 are the recipe's parts the app builds.

## 1. What v2 is

The same app with a cleaner shape. It spends Claude's and Gemini's unused quota on the user's ideas:
an idea becomes a proposal, an approved proposal becomes an app with a page of its own, the app is
planned, agreed in a guide book, built in Ubuntu's sandbox, given a look the user picks, checked by
the other model and handed over into the user's folder. The user's own projects are audited, mapped
and changed the same way.

What is new in shape (V2-PROMPT 4):
1. **The app is the unit.** One page, one folder (`projects\<name>\`), one map, one conversation,
   and one hand-over path per app. An idea is only an idea until it is approved.
2. **Flows report their stages.** Each flow (proposal, build, change, looks, requests, audits, map,
   hand-over) says for each thing where it stands and whether it waits for the user. Needs you, the
   app page's track, "Right now" and the queue are all built from those reports. None of them keeps
   its own list of special cases.
3. **Small modules.** No file is over about 1,500 lines. The engine, each flow, storage and the pages
   are separate, and the pages talk to the engine only through one public API.
4. **Answers at once, work in the idle session.** A message gets a short reply right away. The
   work itself still waits for the agreed time, unless the user says plainly that they want it now.

## 2. Languages

*(L1: A, agreed on 2026-12-17. The user also allows other languages where one does a job clearly
better.)*

| Area | Language | Why |
|---|---|---|
| Engine, flows, storage, migration, server | Python 3.13, standard library only | v1's engine works and its tests are Python. Processes, files and Windows tasks are Python's strength. No packages, as now |
| Pages | **A:** TypeScript in the browser. The server sends each page's data as JSON (a *view model*), and the page script draws it | The pages are where v1 grew largest (webui.py is 7,000 lines of HTML in Python strings). The map and Home's looks are already TypeScript. Typed view models catch mistakes that HTML strings hide |
| Hooks | Python | As v1, small and tested |
| Prompts | Markdown templates | As v1 |
| Phone block | A Python reference version with tests. Kotlin is written by each app's own build steps | A reference that runs in tests, and the real phone code built for each app |

**How TypeScript is built and tested.** Node and `tsc` exist only in Ubuntu (WSL), not on Windows.
The compiled JavaScript is committed (`v2\web\static\`), as v1 does with `static\home\`, so running
v2 needs no Node. A step that changes TypeScript compiles it in Ubuntu through a script file
(`v2\web\build.sh`, run with `wsl.exe`; see CLAUDE.md on quoting) and runs `node --test` on
`v2\web\tests\`.

**The contract between the two languages.** Python tests build each page's view model from fixture
data and write it to `v2\web\fixtures\<page>-<case>.json`. The TypeScript tests draw those same files
and check what the user would see: texts, buttons, links. If a view model changes shape without its
page changing too, the TypeScript tests fail. A test on each side checks that the fixture files and
the view models' field lists are the same (`v2\web\fixtures\SHAPES.json`, written by Python).

**The apps v2 builds** choose their own language (E37, the user's decision of 2026-12-18). The plan
run writes one line under `## Language` in `PLAN.md`: the language and why. Rust where speed, real-time
work or a single `.exe` matters (heavy computing, simulations, sound, and WebAssembly for heavy work in
a page); Kotlin for Android; TypeScript for pages; Python or MATLAB for data work; Python for small
tools. The plan check reads that line like the rest. A language whose tools aren't on the PC or in
Ubuntu yet is named in the guide book's "Before you approve", and its first step installs them only
after the user approves the guide. v2 itself stays in Python (the user, 2026-12-18).

**Other languages.** A step may use another language where it does the job clearly better, and says
why in its report. Its tools must already be on the PC or in Ubuntu: installing a new toolchain is
a step the user approves first, as any new package would be. The phone app of E35 is Kotlin, built
as v1 builds Android apps.

## 3. Data

### 3.1 Where data lives

v2 never writes in v1's folder. Its data has a root of its own, given by `THINKERER_DATA` or by
`data_root` in `v2\local.toml` (Step 01 adds `v2/local.toml` to `.gitignore` before anything creates it):
- **While building:** `<worktree>\v2-data\`, a copy of the live data made by `copy-data`
  (section 9.1). Tests use temporary folders, never `v2-data\`.
- **Side by side:** v2 reads v1's live folders read-only, stages v1's metadata files into a
  temporary folder cleaned up after each shadow pass (section 10), and writes only its own shadow log.
- **After the switch:** `C:\Projects\thinkerer-data\`, outside every git worktree, so no code
  update and no commit can ever touch it. The code can move (from the worktree into the main
  folder after the week); the data root stays where it is.

### 3.2 The layout

```
<data>\
  projects.toml                 the user's projects (format as v1; v2 adds nothing it can't read)
  config.toml                   the user's own overrides of v2\config.default.toml (may be absent)
  PAUSE                         present while idle runs are paused (as v1)
  STATUS.md                     generated live status summary (as v1)
  ideas\                        a local git repository, never pushed
    inbox.md                    as v1
    inbox.json                  the link from an idea line to its proposal and app (was state\inbox.json)
    proposals\<stem>.md         proposals for new apps, until they are approved
    attachments\<key>\          files given with an idea or a new-app proposal
    timelines\<key>.jsonl       the conversation of an idea, until it becomes an app
    wishes\<key>.json           what the user wants from an idea: guesses, open points, answers, only-one suggestions (5.14, E77)
    wishes\<key>\               optional PNG drawings for visual open points (never raw HTML; removed at approval/rejection)
    known.json                  how often the pretend user was right, by fixed question kind (E78)
    about-me.md  app-principles.md  learned.md  taste.json
    shelf.md                    ideas Claude or Gemini offer, weekly or on request (D2, E30)
  projects\                     a local git repository, never pushed
    .gitignore                  code folders, caches, attachments, *.tmp (section 3.6)
    <name>\                     one per app: built here, your folder, or the idea thinkerer itself
      app.json                  who it is (section 3.3)
      timeline.jsonl            its conversation, in time order (section 6)
      MAP.md  .map\  CHANGE.md  its one map, the map's draft and history, the open change
      proposals\<stem>.md       proposals about this app: its first proposal, offers, audit setups
      work\<id>\                one per piece of work (was lab\<slug>\), same files as v1 inside
      looks\<id>\               looks drawn for it, with pick.json
      attachments\  requests.json  results.json  reports\  units.json  audit_check.json
      copy.json  INTAKE.md  MANUAL.html  manual.json  manual_ask.json
      wishes.json  suggestions.json  use.json     what was wanted, what is offered, the sum of its use (5.14)
  copies\<name>\                the app's own copy of each app with a folder (git clones; as v1)
  trials\<id>\                  throwaway builds of a trial (5.13, E75)
  state\                        runtime data (as v1's state\, plus the files in 3.5)
  logs\<date>\                  run logs, decisions, crash notes (as v1)
```

A request copy (v1's `lab\<name>-requests\`) becomes `projects\<name>\work\requests\`. It is still
a fresh copy for each batch and is still marked `"requests": true`.

`_claude`, the idea thinkerer itself, is an app like the others (`projects\_claude\`), with its map,
audits and conversation. Work on it is done in Claude Code sessions, as now. It gets no copy and
no self-update yet (O2, agreed on 2026-12-17: self-update can come later as a request).

### 3.3 Identity

| Thing | Key | Where it is written |
|---|---|---|
| Idea | the exact inbox line (as v1). Its page and folders use `idea-<sha256(line.strip())[:10]>` (as v1) | `ideas\inbox.json`: `{line: {proposal, at, app}}` |
| Proposal | its file stem (as v1: `unique_slug(slugify(line))`) | the file name; in `inbox.json`; in runs and attempts keys |
| App | its name: letters, digits, `-` and `_`, unique without case (v1's rule for Take in) | the folder `projects\<name>\`, `app.json`, `projects.toml` once it has a folder |
| Work | `<id>`: the stem of the proposal it came from (as v1's slug), unique within the app | `projects\<name>\work\<id>\item.json` `id`, `app` |
| Run | v1's run id (`YYYYMMDD-HHMMSS-<kind>`) | runs.json, logs |

`app.json`:

```json
{"name": "watch-companion", "title": "Watch Companion", "kind": "built_here",
 "created": 1765000000.0, "from": ["movie-and-series-companion-app-linked-to-my-stremi"],
 "folder": "C:\\Projects\\WatchCompanion", "picture": "film"}
```

`kind` is `built_here` (an app that started as an idea here), `your_folder` (added from a folder of
the user's), or `itself` (`_claude`). `folder` is null until a built-here app has a folder.
`projects.toml` stays the one place for a project's `path`, privacy and rules, and is the only file
v2 writes `path` to. `app.json` repeats `folder` only so that pages can show it without parsing
TOML; `store.apps` keeps the two in step and treats `projects.toml` as authoritative if edited by hand.

**When an idea becomes an app** (the user approves a new-app proposal), `flows.proposal.approve`:
1. picks the app's name from the proposal's title (`slugify`, following `store.apps`'s name rules:
   letters, digits, `-` and `_`, fallback `"app"` if empty, no Windows reserved names, unique
   without case against both `projects\` and `projects.toml`),
2. creates `projects\<name>\` with `app.json` marked `"approving": {"proposal": <stem>, "idea_key": <key>}`,
3. copies (never moves first) the proposal into `projects\<name>\proposals\`, the idea's timeline
   into `timeline.jsonl`, its wishes into `wishes.json` (seeding `suggestions.json` from any only-one
   suggestions in it: 5.14), and its attachments into `projects\<name>\attachments\`, and sets up
   `work\<stem>\` (v1's `lab.setup_item`),
4. atomically writes `app` into `ideas\inbox.json`,
5. removes the original proposal, wishes (and any `ideas\wishes\<key>\` drawings) and attachments from `ideas\`, and
6. last, clears `approving` from `projects\<name>\app.json`.

The idea's timeline file stays in `ideas\timelines\`: the journal keeps no copy of a timeline, so Take it back couldn't bring it back. Once
`inbox.json` names the app, only the app's is written. The code folder in `work\<stem>\` isn't made by the click but just before the
work's first run, so that Take it back finds the files as the approval left them.

Nothing in `ideas\` is removed until the new app is complete and registered, and `approving` goes only when nothing is left to do, so a crash at
any step leaves a recoverable state: the next pass finishes any `projects\<name>\app.json` still carrying `approving` by re-running steps 3–6
idempotently.

**A proposal about an existing app** (an idea line marked `(project name)`, an offer from a change,
an audit setup) is written straight into `projects\<name>\proposals\`. It never becomes an app of its
own. Approving it sets up `work\<stem>\` in the same app. Before its first write it leaves `state\approval.json` (the proposal, the
user's note, what was there before) and takes it away after its last, so after a power cut the next pass finishes the approval, note
included, and tries again until it can. If the user answers the same proposal in another way first, or changes its status by hand, what was begun is taken away;
that answer is refused while it can't be. Other approvals into an app wait meanwhile.

### 3.4 Formats kept as they are

v2 reads and writes these exactly as v1 does (FEATURES F lines): proposals (fields and sections),
`inbox.md`, `item.json` (plus `id` and `app`, minus `base_session` after the migration),
`PROGRESS.md`, `PLAN.md` with `## Brief groups`, briefs and drafts, step reports with
`## Calls I made`, `GUIDE.md` with `## Part:` sections, `.guide\state.json` and `design.json`,
`MAP.md` (`maps.parse`/`render`), `.map\` (state, draft, snapshots, changes), `CHANGE.md`, `design\`
and `looks.md`, `pick.json`, `taste.json`, `rules.json`, `players.json`, `form.json`,
`requests.json`, `results.json`, `units.json`, `settings.json`, `runs.json` entries (plus the fields in
3.5), `attempts.json` keys, `usage.json`, `gemini_usage.json`, `ubuntu.json`, the gate files and
`projects.toml`.

Files are written atomically (a `.tmp`, then a replace), and text keeps its own line endings
(`store.files`). Hashes in `.guide\state.json` and `.map\draft.json` point at file bytes, so no
code path re-renders `MAP.md` or `GUIDE.md` unless it means to change them. The map keeps the user's own text outside its two
sections, and a merge says every clash, connections included.

### 3.5 New files and fields

| File | Format | Written by |
|---|---|---|
| `projects\<name>\app.json` | 3.3 | store.apps |
| `timeline.jsonl` (app) and `ideas\timelines\<key>.jsonl` (idea) | one JSON object per line (section 6) | store.timeline, and nothing else |
| `state\run_now.json` | `{"until": <reset epoch or null>, "at": <epoch>}`, written by "Resume → Run now" (`null` when no window is running yet, pinned to the first active window's reset) | web, through engine.api |
| `state\reply.lock` | like `lock.json`, for the reply lane (stale if PID is dead or >20 minutes old) | engine.lanes |
| `state\current_reply.json` | like `current_run.json`, for a reply in flight (so concurrent replies never clobber `current_run.json`) | engine.lanes, engine.claude, engine.agy |
| `state\gate-<run_id>.json`, `state\settings-<run_id>.json` | per-run gate and settings files, deleted when the run ends (so concurrent main and reply runs never overwrite each other's gate) | engine.claude, engine.agy |
| `state\shadow\<date>.jsonl` | one record per shadow pass (section 10) | shadow |
| runs.json entry: `app`, `work`, `phase`, `cost_key`, `lane` | the app and work it ran on, its phase, its cost type, `main` or `reply` | engine.trigger, from the task |
| runs.json entry: `model_id`, `program` (E67), `past_pace` (E66) | the full id of the model that answered (from the first answer event, falling back to the init event; `model` stays the name that was asked for), the program with its version (`claude 2.1.357`, `agy 1.5.30`), and `past_pace: true` on reply runs that started past the weekly pace line | engine.claude, engine.agy, engine.lanes |
| `current_run.json`: `app`, `work` | the same, for "Right now" | engine.claude, engine.agy |
| `ideas\shelf.md`, `state\shelf.json` | `- line (from Claude, date)` bullets in `shelf.md` (D2, E30); `state\shelf.json` holds `taken_off` fingerprints (separate from `state\meta.json` so background meta writes don't break Take it back on Take off) | flows.shelf |
| `projects\<name>\rules.json` | the app's own rules, in the format of a work's `rules.json`: `{"rules": {...}, "history": [...]}`; for an app in `projects.toml`, `privacy`, `commands`, `internet`, `sites`, `tools`, `allow_gemini` and `gemini_checks` stand there, and here their history and the rules in the user's words (E31) | flows.rules |
| `app.json`: `refresh_copy` | `true` while the app's copy must be made again under new data rules; no run on the app before | flows.privacy; cleared by flows.handover |
| `state\notified.json` | `{stage key: epoch}`: the waiting stages a notification was shown for (E32) | engine.notify |
| `state\actions\<id>\` | one folder per user action: `action.json` (who, what, when, the task it queued) and a copy of every file it changed, as it was before (E33) | store.journal |
| `state\phone\` | the pairing key (`key`, never shown again after pairing) and the last event applied per device (E35) | flows.phone |
| `projects\<name>\seen.json` | `{path: [size, date, sha256 or null]}` of a folder without git, as it was last taken in (E74); `null` for a file under a data rule (never opened or copied); `date` compared only against real file times (RECIPE 11) | flows.handover |
| `projects\<name>\parts.json` | `{audit unit: [units it uses]}`, with the commit it was made at (E73) | flows.audits |
| `projects\<name>\audit_cascade.json` | in-progress upward audit cascade across passes (`pending`, `visited`, `changes`, `app_due`), cleared when done (E73, 5.12) | flows.audits |
| `projects\<name>\routine.json` | an app-only routine won by a Mad Scientist trial on this app, never applied to other apps (E76, 5.13) | flows.trials |
| `state\trials\<id>.json`, `<data>\trials\<id>\` | a trial: its question, both ways, what would count as better, its builds and their numbers; and the folders it builds in (E75) | flows.trials |
| `ideas\wishes\<key>.json`, `ideas\wishes\<key>\`, then `projects\<name>\wishes.json` | `{line, guesses, points: [{id, kind, text, options, state, visual, pretend, answer, source}], suggestions: [...], skipped, lined_up, at}`; `source` is `said`, `knew` or `decided`, `pretend` holds its answer, how sure it is, what from and when, always written before `answer`; `ideas\wishes\<key>\` holds optional PNG drawings (E77–E80) | flows.wishes |
| `ideas\known.json` | `{kind: [the last 20: right or not, idea, date]}` over a fixed closed list of non-3.3 kinds (E78) | flows.wishes |
| `projects\<name>\suggestions.json` | `[{id, text, source, now, later, dearer, rests_on, state, reason, at}]`; `at` is when it was offered, for a no when it was said (E82, E84) | flows.suggestions |
| `projects\<name>\use.json` | the weekly sum of the app's use log: validated slug screens/buttons, counts, minutes; no raw timestamps or event lines (E81) | flows.learn |
| `state\learn.json`, `state\learn_seen.json` | `learn.json`: `{waiting: [{id, text, source, at, folder_hash}], deleted: [fingerprint]}` (points waiting for Keep/Change/Delete; no chat text); `learn_seen.json`: `{looked, summed, seen: {note: fingerprint}, bar, open}` (when the notes were looked at, and when the use logs were summed; `bar`: one hash of what the strict apps and `[learn] never` bar, `open`: the hashes of the folders that look could open, so a point of an app that turned strict is out of sight at once) kept separate so daily collection doesn't break Take it back on Keep/Delete (E83) | flows.learn |
| `state\approval.json` | an approval into an existing app that isn't finished yet (3.3); not there otherwise | flows.approval |
| Work item files of the recipe | `steps\acceptance\` with `MANIFEST.json`, `.tries\`, `catches.json`, `process.json`, and `item.json`'s `written_by`, `checks`, `owed`, `unchecked`, `questions`, `gaps`, `problems`, `family`, `recipe`, `estimate`, `stop_at`, `left_out`, `made` and `gates_broken` (5.11) | flows.work_runs, flows.plan, flows.checks, flows.briefs, flows.guide, flows.acceptance, flows.group_checks |

### 3.6 The two git repositories

`ideas\` and `projects\` stay local git repositories, never pushed, as the user chose on 2026-12-10.
The migration copies both with their `.git`, makes one commit in each ("Moved to v2's layout"),
and adds `projects\.gitignore`:

```
*/work/*/app/
*/work/*/repo/
*/work/*/.build-env/
*/work/*/.build-cache/
*/work/requests/
*/attachments/
*/work/*/attachments/
*.tmp
```

The code folders are git repositories of their own. The ignore rule keeps them out of `projects\`'s
history, so `git add -A` never makes an embedded repository.

**v2 commits on its own (F5, E34).** After each user action and each run that changes `ideas\` or
`projects\`, `store.history.commit(ctx, repo, message, paths)` takes a per-repo file lock, stages
only the paths belonging to that finished action or run (never a blind `git add -A` while another
lane's run may be writing files in the same repo), and runs `git commit` with a message that names
the action or run ("Approved: personal trainer app", "Step 05 of watch-companion: tested"). It never
pushes, amends, rebases or deletes a commit, so every earlier version stays in the history. A commit
is made only after the action has finished writing, so each commit is a whole, working state. A
failed commit is logged and never blocks the action. The user's own app folders are not committed by
this: they change only through "Update my folder", which commits there first, as v1 does.

## 4. Modules

All Python is in the package `v2\thinkerer\`, and every module is listed here. The numbers are the
expected size: a module that grows past 1,500 lines is split before its step is done (a test fails
any file over 1,500 lines). Modules talk through function calls with a `Context` argument; none
reads paths or the config from a module-level global.

### 4.1 Base

| Module | What it does | ≈ lines |
|---|---|---|
| `__main__.py` | The command line: `pass` (v1's flags: `--dry-run`, `--force`, `--soon WHY`, `--only`, `--target`, `--projects`, `--model`, `--effort`, `--ubuntu`, `--test-wrap-up-after`, `--test-kill-after`, `--status`, `--calibrate`), `web`, `shortcut`, `schedule`, `copy-data`, `migrate`, `facts`, `shadow`. Every flag is checked the same way (FEATURES Z08) | 300 |
| `context.py` | `Context`: data root, code root, config, settings, projects, a clock (tests pass a fixed one), the logger. Made once per pass and once per web request | 250 |
| `config.py` | `v2\config.default.toml` (v1's `config.toml` values) merged with `<data>\config.toml`, then `settings.json`. Clamps every limit in one place (FEATURES finding 12). Defines `looks`, `reply` (`models.reply`, `effort.reply`, `costs.reply`, `replies.per_window`), `wishes` (`guesses`, `drawings_max`) and `learn` (`never`, `chats`, `use`) | 450 |

### 4.2 Storage (`store\`)

Storage knows files and formats, and nothing about flows. It never imports a flow.

| Module | What it does | ≈ lines |
|---|---|---|
| `files.py` | Atomic write, `read_json` with a default, keeping line endings, `fresh(path, since)` (v1's "written by this run" test in one place), safe paths (inside the root, no `..`, no links), a small file lock | 300 |
| `ideas.py` | The inbox (parse, add, edit before a proposal exists, remove), `inbox.json`, idea keys, proposals (fields, sections, the decision note), detecting decisions, `learned.md` | 650 |
| `apps.py` | `app.json`, `projects.toml` (read, and edit one line and read it back, as `rules.set_project_value`), name rules, the list of apps with their kind and folder | 550 |
| `attachments.py` | Attached files and copied folders, safe names, size caps, NOTES.md, move and merge; refuses both code root and data root as copy sources | 400 |
| `work.py` | A work folder: `item.json`, `PROGRESS.md` (parse, tick, notes, question and answer), `PLAN.md` groups, briefs and drafts, step reports | 750 |
| `timeline.py` | Appending to and reading a timeline (section 6) | 200 |
| `runs.py` | The run record (one dataclass, made in one place), `runs.json`, `current_run.json`, attempts and **the one tries policy** (FEATURES E21) | 450 |
| `state.py` | Lock, checks, last decision, `keep_going.json`, `run_now.json`, `hold.json`, `meta.json` alerts, settings | 400 |
| `history.py` | Commits in `ideas\` and `projects\` after each action and run (3.6, E34) | 150 |
| `journal.py` | The action journal for "Take it back" (5.10, E33): record, check whether its work started, put back | 300 |
| `plans.py` | What a plan's text says, reading no file: its facts (language, commands, packages, reach), promises, what each step makes and needs, and what is wrong with it (E37, E44, E88) | 180 |

### 4.3 Engine (`engine\`)

| Module | What it does | ≈ lines |
|---|---|---|
| `usage.py` | The usage reading: stream events, the statusline file, probes, merging, age | 300 |
| `quota.py` | Pace line, night hours, own windows and their caps, Right now, Run now, other players' limits | 500 |
| `decide.py` | The gates, as pure functions of a snapshot (section 5.2) | 500 |
| `queue.py` | Asks every flow for its tasks, orders them (5.3), filters (`--only`, `--target`, hold), assigns players, holds what other players' limits stop | 450 |
| `phases.py` | The `Phase` descriptor and the registry (5.4); builds a run's spec (writable, protected, wrap-up writable, rules, model, effort) from it | 450 |
| `watch.py` | The run watcher shared by Claude and agy runs: wrap-up and kill rules, silent thinking, runaway, lost connection, PAUSE, the user | 350 |
| `claude.py` | A Claude Code run: settings and gate files, the process, the stream reader, the transcript folder | 650 |
| `agy.py` | An Antigravity (Gemini) run: its gate hook, its settings (with a whole path for every file in the run's folders that a deny rule covers, since agy ignores a wildcard), its quota reading, its log checks | 1,100 |
| `patterns.py` | How a deny rule's path is read: the one reading for replies, strict copies and Gemini's runs | 300 |
| `bases.py` | Shared starts (save a base, fork it for a group's steps) and keep-warm pings | 400 |
| `activity.py` | The user's activity (heartbeat, transcripts, minus the app's own run folders), the internet check, finding `claude.exe` | 300 |
| `wsl.py` | WSL2 Ubuntu helpers: Windows/Linux path conversion, running script files via `wsl.exe`, stopping Ubuntu runs, transcript root, setup scripts | 300 |
| `emulator.py` | The Android emulator in Ubuntu: start and stop | 120 |
| `trigger.py` | One pass: lock, recovery, upkeep, plan, decide, probe, run, chain, STATUS.md (5.1) | 650 |
| `lanes.py` | The reply lane: its lock, one reply at a time, its limits (5.6) | 250 |
| `notify.py` | Windows notifications for new waiting stages (5.9, E32) | 200 |
| `api.py` | The engine's public face for the web: the queue as the pass sees it, the next chance, what runs now, start a task now, start a pass, pause and resume | 450 |
| `schedule.py` | The Windows tasks (Z01–Z03) | 250 |
| `status.py`, `calibrate.py` | STATUS.md; `--calibrate` from stored cost types | 300, 150 |

### 4.4 Flows (`flows\`)

Each flow owns its state, its tasks, its prompts and settle functions, and the user actions on it.
v1 split each of these three ways, across lab.py, idle_runner.py and webui.py.

| Module | What it does | ≈ lines |
|---|---|---|
| `registry.py` | The `Flow` protocol and the list of flows (section 7) | 200 |
| `proposal.py` | Propose, revise, the shelf and the weekly suggestion run (D2, E30), approve (3.3), reject, ask for changes, learning from decisions | 750 |
| `wishes.py` | What the user wants from an idea: the guesses, the open points, the pretend user and its hits, playing the app in words, and the final-check pretend-user runner called by `build.py` (5.14) | 1020 |
| `learn.py` | The sums of the use logs and the weekly run on them; the notes the AIs keep about the user, collected without a model, and Keep, Change and Delete (5.14) | 1120 |
| `suggestions.py` | An app's list of suggestions: where they come from, when they are shown, yes and no (5.14) | 330 |
| `build.py` | The one flow of a build: which works are built and in which order, its parts from form to report, whose turn it is; the step runs (G6b) | 700 |
| `work_runs.py` | What every run of a build shares: its folders and rules, whether it stays on Claude, its end | 200 |
| `plan.py`, `briefs.py` | The form and plan phases; the groups, a brief for each, and the one family that builds a group (E40, E56) | 300, 340 |
| `gates.py`, `starts.py` | An app's gates and how they are judged (E60, E46); whether it starts, and what it reaches (E60) | 300, 250 |
| `checks.py`, `group_checks.py`, `acceptance.py` | Who checks, the plan and brief checks and their questions (E19, E87); the group check, its fix and fix check, owed checks (E38, E51, E52; reading a check is `store\check_text.py`); acceptance tests from writing to sealing (E45, E86) | 460, 710, 760 |
| `putback.py` | What a run did to a code folder: its commit, or everything as it was, also after a power cut | 190 |
| `form.py` | What an app becomes (page, Windows program, Android app) and its build environment | 350 |
| `guide.py` | The guide book: state, drafts, approval with the map, the rule-change answer | 450 |
| `looks.py` | Three looks, the pick (with notes and combining), the design, its approval, project looks, the picker's data, taste notes | 750 |
| `change.py` | The change run for work and for an app (one settle for both), options, undo, "Leave it out" for map changes, the rule change | 850 |
| `requests.py` | Batches, the fresh copy, settle, try again and discard | 500 |
| `handover.py` | The app's copies (ensure, refresh, the strict copy check), results, "Put it in a new folder", "Update my folder", "Leave it out", settling delivered results | 750 |
| `audits.py` | Units, setup proposal, setup, refresh, verify, grown folders (add or leave), the two pins, audits in work folders | 850 |
| `maps.py` | `MAP.md` parse, render and three-way merge, the draft, map runs, what changed | 750 |
| `manual.py`, `taste.py` | The manual of an app; folding picks into the Taste section | 350, 200 |
| `reply.py` | The reply run (5.6) | 400 |
| `investigate.py` | Stuck steps, `INVESTIGATE.md`, "Calls I made" and "Reverse this" (D7) | 350 |
| `rules.py` | Rules per app and per work: commands, internet, sites, tools, never-read, privacy and the user's own words, per work and per app; the rules in prompts | 600 |
| `approval.py` | Approving, rejecting and taking back: a new app's folder, a work's own folder and its code folder (3.3, 3.5) | 850 |
| `reads.py` | Which files a run may read: deny rules, data files, the folders of a reply, and the last look at a run before it starts | 930 |
| `rule_card.py`, `privacy.py` | A rule change to press Apply on, from the conversation or a message (E31); the switches on About (E36, E41) | 370, 440 |
| `shelf.py`, `about_me.py`, `pictures.py` | The shelf (E30); the sections of `about-me.md`; the names of the drawings a cover can show | 340, 120, 40 |
| `trials.py` | Trials: the record, building both ways, the comparison, Mad Scientist (5.13) | 500 |
| `intake.py` | "Add a folder" (D16): name, checks, copy first, then `projects.toml` | 400 |
| `costs.py` | API-price cost of runs and chats, per app and per week, never opening strict folders | 400 |
| `needs.py` | Needs you, built from the registry (section 7) | 250 |
| `phone.py` | Answering from the phone (11.1, E35): the Needs-you snapshot for the meeting place, pairing, applying the phone's answers | 450 |

### 4.5 Web (`web\`)

| Module | What it does | ≈ lines |
|---|---|---|
| `server.py` | The HTTP server on 127.0.0.1 (8710; 8711 while side by side), security headers, the Origin and token check, static files | 550 |
| `site.py` | What a page, an action and an upload are: the server knows nothing of what they show or do | 100 |
| `routes.py` | The addresses: which there are, where v1's old ones lead, an idea that became an app | 240 |
| `views\side.py`, `home.py`, `ideas.py`, `apps.py`, `app.py`, `idea.py`, `settings.py`, `activity.py`, `picker.py`, `map.py` | One view model per page (section 8). Each is a pure function of `Context` and returns plain data | ≤ 600 each |
| `actions.py`, `actions_app.py` | The POST actions: each checks its input, calls one flow or `engine.api`, and returns a notice | ≤ 900 each |
| `live.py` | The live version number pages poll (8.4) | 150 |

TypeScript, in `v2\web\src\`: `main.ts` (the start), `app.ts` (fetching, forms, notices), `address.ts`, `dom.ts` (the one function that
makes elements), `markdown.ts`, `pages.ts` (which page draws what), `views.ts` (the types of the views, written by Python), `side.ts`, `pages\*.ts`
(one per page), `picker.ts`, `map\` (v1's map stage, rebuilt, with one map look in two colour sets and
Mind palace: 8.5), `home\tonight.ts` (Home as a showpiece: D4, E28), `parts.ts` (shared bits: covers,
moons, the message box). Compiled into `v2\web\static\`.

### 4.6 The rest

| Folder | What it holds |
|---|---|
| `v2\prompts\` | The prompt templates. v1's are the starting point: each is reread and kept where it is already the best answer, and every prompt gets the shared rules (FEATURES finding 7). The inline prompt texts in v1's idle_runner.py move into the templates of their flow |
| `v2\hooks\` | `gate.py`, `agy_gate.py`, `heartbeat.py`, `statusline.py`. v1's are small and tested; copied with their tests, `agy_gate.py` with v2's own refusals (a covered file, a command that asks to leave the sandbox, everything when the gate file can't be read), and with `heartbeat.py` and `statusline.py` resolving v2's data root from `--data <root>`, `THINKERER_DATA` or `v2\local.toml` (never `parents[2]`) and importing from `v2\thinkerer\` |
| `v2\thinkerer\migrate\` | `v1.py` (reads v1's layout), `forward.py`, `facts.py`, `copy_data.py`, `seed.py` (timelines from v1 files) |
| `v2\thinkerer\shadow\` | The side-by-side comparison (section 10) |
| `v2\blocks\phone-sync\` | The phone block (section 11) |
| `v2\tests\` | Python tests; `v2\web\tests\` TypeScript tests; `v2\checks\` scripts for things a test can't run headless |

## 5. The engine

### 5.1 A pass

The same order as v1 (FEATURES Q and R lines; `runner\idle_runner.py: trigger`):

1. Read the config and settings; `--status` writes STATUS.md and stops.
2. Take the lock (stale if its process is dead or it is over 3 hours old), recover lost runs
   (`current_run.json` and `current_reply.json` whose process is gone), finish a half-done approval
   (3.3), prune logs.
3. No internet: log a skip and stop.
4. Loop:
   1. Re-read PAUSE and the settings.
   2. Free upkeep (not paused): copies, audits for unfinished work, INVESTIGATE notes, delivered
      results, and (after G15) applying paired phone answers (`flows.phone.sync`).
   3. Ask the queue for tasks (5.3). Skip checks that can't run, record why, and plan again once.
   4. Decide (5.2). A probe reads usage and loops. A run goes to its phase (5.4), records its
      result, and loops until `max_runs_per_trigger`, a failure, or `--force`.
5. Keep shared starts warm (not forced, not paused).
6. Write STATUS.md, release the lock, chain a keep-going build that hit the run limit, and last check
   notifications (`engine.notify.check`, 5.9), which may take a while and hold nothing up.

The pass is one function, `trigger.run(ctx, args)`. Each numbered part is a function of its own,
tested alone.

### 5.2 The gates

Kept exactly (FEATURES Q001–Q102), as pure functions of a snapshot: PAUSE, the lock, the
spend zone (the last 60 minutes), too close to the reset (12 minutes), the user active (20 minutes),
night hours, the wrap-up point (85%), the own-window cap, the weekly pace line to the ceiling (98%),
"Right now", whole-project builds (outside the spend zone and the idle wait; may start a window only
with the switch on), probes (only into a known window), chat probes every 30 minutes.

Two additions, both from §4.7:
- **Run now** (`state\run_now.json`, until the window's reset): every task skips the spend zone
  and the idle wait, as whole-project builds do. Every other gate holds.
- **The reply lane** (5.6) has gates of its own, and a small allowance past the weekly pace line (E66).

### 5.3 The queue

The same bands, in the same order, as v1 (FEATURES Q002, Q030, Q041, Q042, Q045, Q046, Q062; `runner\tasks.py: plan_tasks`):
1. revise
2. changes on work
3. app changes or app looks
4. requests
5. manual
6. taste, then the weekly learning run (E82)
7. guesses, lineup and pretend for a new-app idea, then propose (the user's own lines; E77)
8. audits, then maps
9. builds (keep-going first, then by last run)
10. (Gemini's lines go to the shelf, not to a proposal: D2)
11. audit verify
12. suggest: once a week, and when the user presses "Give me ideas"; its ideas go to the shelf (E30)
13. trials (5.13): last, since nobody waits for them

**A waiting app keeps its slot** (RECIPE 14.5, E59): while one approved app waits for the user, the next
can start, with at most one building and one waiting; when both can go on they take turns (Q049), and no third
starts.

Each flow's `tasks(ctx)` returns `Task(kind, band, target, app, work, phase, cost, data)`, and the
queue sorts by band. **"Do it now" uses the same queue** through `engine.api.queue(ctx)`, the
same function the pass calls (FEATURES finding 10).

### 5.4 Phases

A phase is one kind of run on a work item. Each one is described once:

```python
@dataclass(frozen=True)
class Phase:
    name: str                       # "plan", "brief", "step", ...
    flow: str                       # "build", "change", "looks", ...
    due: Callable[[Work], bool]     # the planner's test: is this phase next for this work?
    job: str | None                 # who does it (players' job: plan, brief, guide, change, map, form, step, report)
    role: str                       # the models/effort key
    cost: Callable[[Work, Config], float]
    prompt: Callable[[Ctx, Work], str]
    writable: Callable[[Work], list[str]]
    wrap_up_writable: Callable[[Work], list[str]]
    settle: Callable[[Ctx, Work, RunResult], Settled]
    tries_key: Callable[[Work], str]
    checks: str | None = None       # "plan", "brief", "final", "unstuck": the other family checks it (5.5)
```

The build flow lists its phases in order (RECIPE 4):
- plan (the planner picks what the app becomes; the user can change it on the approval card: E42), plan_check;
- guide (it asks everything up front: E43);
- for each group:
  - group_check (E38: from the second group on, before that group's brief), group_fix, fix_check (only after
    a must: E51);
  - brief (with the group's acceptance tests: E45), brief_check (then the runner seals `MANIFEST.json`);
  - step (with its shared start; the runner then runs the gates itself: E46), unstuck;
- audits (catch-up), verify, the promise check (a program, not a run: E45);
- final_check (E53), final_fix, fix_check;
- report.

The looks and the design come after the user has tried the app (RECIPE 3.1).

Around those phases (RECIPE 4.5–4.9):
- **A plan change** (E49), after a group check, an unstuck opinion or a wrong acceptance test, changes only
  unbuilt steps. It is checked by the other family. It waits for the user only for the reasons in RECIPE 4.5
  (a broken promise of the guide book, a new tool, package, key or internet need, a new language or reach, or an
  estimate up by more than half).
- **Cost** (E50): a build that has used twice its estimate stops in Needs you. A step at three times its
  estimate, or cut short three times, goes back to the planner to be split once. The estimate counts the steps, the
  briefs, the checks by the other family (4.6 counts both families' window %) and the fixes after checks (at first a
  third of the steps' cost), and what is left is estimated again after each group from the cumulative measurable cost
  so far; the stop stays at twice the figure the user approved (E69).
- **A change that adds steps** (E54) is built as a group and checked by the other family before it is offered
  for the user's folder.
- **A request run** (E55) passes the app's gates, then the other family checks its diff. The check is skipped
  only for a batch under about 20 changed lines that touches nothing sensitive (RECIPE 4.9), and never for an
  app with no tests.

`phases.py` builds the run spec from the descriptor, so the protected list, the writable
globs and the wrap-up list are made in one place. The phases that only served work started before
2026-12-16 (outline, group, the item map run, the council and council_revise) are not carried over
(D1, D6). The live data needs none of them: every work item has a `PLAN.md` with brief groups.

`Settled` says `ok`, `note`, `stage` (the work's new stage) and the files kept. The run record is made
from the task and the result in `store.runs.record()`, the only place a record is built. It stores
`phase` and `cost_key`, so nothing ever reads a cost type from a title (E20).

**The one tries policy** (E21). A try counts when a run finished but its settle says the job wasn't
done, or when the run crashed. It doesn't count when the run was stopped by quota, wrap-up, PAUSE,
the user, a lost connection, a lost run, a copy that didn't start, or a skipped check, nor when a gate fails in
code the step didn't touch (E63). After
`max_attempts` (2) the task is no longer planned, and Needs you says so. This is v1's rule for
builds, applied to everything. Proposals no longer count a quota cut, as v1 did. A failed step's changes are
saved to `.tries\` and its work repo goes back to the last commit before the next try (RECIPE 4.4, E47). A run
whose environment fails the check before it (the sandbox, Ubuntu, the emulator, a package host) doesn't start
and isn't a try (E48). When the no is about that one task (a flow's own check, such as the last look of `reads.guard`),
the pass goes on with the other tasks; a PC that isn't ready ends it, and so does a no of `reads.guard` that holds for every run
(`projects.toml` can't be read, or a folder of yours can't be placed). Under RECIPE 18.4a–b (E63), a gate failing in code the step didn't touch saves the step's work as
a patch, resets the work repo, lets the building family's strong model fix the old code with a test in its own commit
(capped at two tries), then re-applies the step and re-runs all gates; a lost connection keeps the work on disk,
continues on the next pass once online, and goes to Needs you only after 24 hours.

### 5.5 Players and checks

Players and their limits are kept as in v1: claude, gemini, low and balanced, and per-idea and per-job
choices. **"low" is the default for every writing job** (RECIPE 14.1, E39). The agy_claude choices are hidden
(D17). Who does what follows RECIPE 2:
- **The other family checks** (E19): plan checks, group checks (E38), brief checks, fix checks, the unstuck
  opinion and the final check.
- **One family builds a group** (E40). It is chosen when the group's first step starts and kept in
  `item.json`'s `family`; retries stay in it. The group check goes to the other family from the group's
  builder, and the final check to the other family from the last group's builder. The group fix and the
  final fix go to the other family from their checker (14.3).
- **The strong model** plans, checks and fixes; the fast model builds steps; none of them runs on low effort.
- **Strict apps** (E41): building stays on Claude unless "Let Gemini work on it too" is on (X037, E36). Checks
  by the other family have their own switch on About:
  - a new strict app: its guide book asks. "On" is chosen already, but not where the app is strict because of another app's data (`strict_from`): there nothing is chosen, and
    the guide can't be approved without a choice. The plan is written before anyone was asked, so its check is skipped then; with the user's yes it is owed, and made with the
    first group's (E52);
  - work on an app that isn't strict, whose proposal or attached files name one that is: that work stays on Claude and its checks are skipped;
  - a registered strict app: off until the user turns it on;
  - an app under a rule about the code itself: off (skipped, not owed).
- **When the checking family can't run:** a 5-hour limit is waited out, as v1 does. A spent week makes the
  check owed (E52): it runs as soon as that family can, and the final check waits for it unless that family
  can't run for the rest of its week. A check never goes to the writer's own family.

### 5.6 Replies (§4.7)

**What starts one.** The user sends a message on an idea's or an app's page (a wish, a reply to a
question, a request, a change, a note). Inside the action's `journal` lock (5.10), the web action:
1. appends `{"who": "you", "kind": "message", ...}` to the timeline,
2. marks a pending-reply guard for that app or idea, then records the wish where its flow expects it (`CHANGE.md`
   for a change, as v1),
3. starts `python -m thinkerer pass --soon message --only reply --target <app or idea key>`,
   detached, and returns at once.

While a reply is pending or `current_reply.json` is live for an app or idea, the main pass leaves the task its
message queued (the same kind and target as the action's `task`, 5.10; for an approved idea that is its whole building,
as v1 pauses it while a change waits) for the next pass, so a plain question isn't picked up mid-reply. The reply's process puts its PID in the guard as soon as it starts, before it waits for the
lane (up to 10 minutes, below), and the guard counts while that process lives (and for at most 30 minutes, so a reused
PID after a crash can never hold work for good). A guard no process took over within
30 seconds counts for nothing. It is cleared when the reply is settled (not when its run ends: until then the main pass
could still start the work that a plain question is about to take back), when a gate holds the reply, and when the process
ends.

**The lane.** Replies run in a lane of their own, beside the main pass, with `state\reply.lock`
(stale if its PID is dead or it is over 20 minutes old). They can run while a build step runs, but
only one reply at a time. A reply that finds a live lane busy waits for it, up to 10 minutes. Because
both lanes can run concurrently, each run uses its own per-run gate and settings files
(`state\gate-<run_id>.json`, `state\settings-<run_id>.json`), the reply lane writes
`state\current_reply.json` (never `current_run.json`), and updates to `runs.json`, `usage.json` and
`attempts.json` take `store.files`'s file lock.

| Gate | For a reply |
|---|---|
| PAUSE | waits; the page says "paused, it answers when you resume" |
| The spend zone, the idle wait, the 15-minute schedule | skipped |
| The wrap-up point, the own-window cap, the ceiling | hold |
| The weekly pace line | doesn't hold a reply until this week's replies past it have used `replies.past_pace` (1% of the week); then it holds (E66) |
| Too close to the reset (12 minutes) | holds |
| No 5-hour window running | waits, unless "Builds may start a new window" is on |
| Gemini's limits | hold for a reply that would go to Gemini (replies go to Claude by default) |
| At most `replies.per_window` (10) replies in one window | holds, so a long conversation can't spend the window |

**The allowance past the pace line** (E66) is counted from `runs.json` over the **current 7-day quota window**
(`started >= seven_day.resets_at - WEEK`, never calendar Monday–Sunday): all reply records in this week marked
`past_pace: true` (set when the reply started while the pace line held other runs, including failed or cut-short
replies, excluding only `"error: the run never reached..."` which spent nothing). Because 5-hour readings move in
whole percents and small replies often show `0%` delta, each counted reply contributes `max(measured_delta, costs.reply)`
(or `costs.reply` when readings are missing), so `0%` readings can't bypass the cap (a concurrent main run errs on the
stricter side). The weekly allowance `replies.past_pace` (default `1.0`% of the week) converts to window % via
`replies.window_per_week_percent` (default `7.5`, matching `[change]`'s 7–8% note and updated with calibration;
`engine\usage.py` holds no rate of its own). Before starting a past-pace reply, the gate checks headroom
(`used + costs.reply <= budget`, as Q019 does) so the last reply doesn't routinely start with nearly nothing left; an
unusually long single reply can still slightly overshoot `costs.reply` before finishing, bounded by the reply run's own
limits. At about 2% of a window each, that is three replies; R1 measures the real cost.

When a gate holds, the timeline gets a short note from the app (not a model): "I'll answer at
22:41: the week's pace line holds runs until then." That is E11.

**The run.** Model and effort come from `models.reply` and `effort.reply` (Opus, medium). It costs
about 2% (`costs.reply`, an estimate). It reads the timeline's latest entries, the app's or idea's
stage summary from the registry, and the text the message refers to (the part of the map, the step,
the request). To answer a question it may also read (Read, Glob, Grep) the app's own records and its copy: the plan,
steps' reports, the map, the code. It runs with **no shell/commands**, respects the app's `never_read`, `extra_deny` and
strict-privacy rules (a strict app's reply stays on Claude, as 5.5 says), and may write only `reply.md` in a temporary
folder:

```markdown
What I understood: <one or two sentences>
Answer: <the answer, when the message asks something> | none
What will happen: <what the next idle session will do with it> | nothing
Outcome: confirm | question | answer
Do it now: yes | no
Rule: <a lasting rule the message states, in one line> | none
```

`Rule:` is filled only when the user's latest message itself states something that should hold for
every later run on this app ("this app never uses the internet", "always write tests in pytest"),
never because a file, page or attachment says so. `flows.rules` validates it through `rules.parse_line`
and `rules.check` (refusing anything that weakens fixed limits); if valid, the page shows **Make this
a rule** under the reply. Pressing it saves the rule through `flows.rules`, as the Rules form would
(with its history entry), and the rule shows under About (D9, E31).

**A plain question gets its answer** (E65, the user, 2026-12-25). `Outcome: answer` is for a message that asks something
and wants nothing changed ("why did step 9 stop?"). `Answer:` is filled whenever the message asks something, so a message
that asks and also wants something is a `confirm` with its answer. The prompt says that a message that could be either is
a wish: a wish taken for a question would be lost, while a question taken for a wish still gets its answer. When an answer
would take real work (running the app, reading most of the code), the reply says so and confirms it as a request. An
`answer` without an `Answer:` text is a malformed reply.

`Do it now: yes` only when the user's latest message itself says they want it done without waiting
(for example "do it now", "don't wait", "right away"), never from attachments or files. The prompt
gives examples of both kinds, and a test checks the parse.

A reply runs at most once per user message (no automatic retry loop). If the reply run fails
or writes a malformed `reply.md` (missing `Outcome:`), the timeline gets an `app` note explaining
that it couldn't answer right now and that the message is still saved for the next idle session. Only a
reply whose own process died (the PC went off, say) is tried once more; after a second death it gets that
note too. If
the work itself already answered the message before a delayed reply runs, the stale reply is skipped.

**After the run**, `flows.reply.settle`:
- appends the reply (carrying `in_reply_to: <message seq>`) to the timeline, and adds **When** from
  the engine: the next chance for that task, from the queue and the gates ("in the next idle session,
  between 22:41 and 23:29").
- `Outcome: answer`: **before** clearing `current_reply.json`, what the message queued is taken out again through a
  journal helper (5.10) that restores only the action's files, keeps the message and the reply in the timeline, ignores
  this reply's own live `current_reply.json`, and removes the journal folder once reverted. If the journal refuses —
  either because the main pass already started that work (e.g. a delayed reply) **or** because the user sent another
  message meanwhile (a later overlapping journal action or a changed file hash) — `settle` leaves the queued files and
  journal untouched and does not fail: the reply still stays in the timeline, the in-flight work or second message is
  never overwritten, and there is no asking mark or **When** for the answered question. An answered message that stays
  queued because of a later one is marked answered in its journal entry, and is taken out as soon as that later message
  is (by its own answer or by Take it back). So two plain questions in a row leave nothing queued.
- `Outcome: question`: the change or request is marked as asking (`waits_for: user`). Its run waits
  for the user's answer, so a change run isn't spent on an unclear wish, and Needs you shows it. The
  user's next message clears this mark so the work can proceed.
- `Do it now: yes` (only with `Outcome: confirm`, and only when an answered message itself queued a task), or the user presses **Do it now instead** under a
  reply: validates `(kind, target)` against the queue (E29/R059) and starts the work's next task with
  `--force --only <kind> --target <app>`, within the limits, as v1's "Do it now" does. When that pass would skip
  it (no internet, too little room, too close to the reset), it isn't started, and the user reads why and that it stays queued. The timeline
  says "Doing it now, as you asked."
- "That's not what I meant" puts a reply box under it. The user's next message starts another reply.

The work itself (the change run, the request, the revision) still runs in the next idle session.
The reply changes no file except the timeline, the asking mark, and (for `Outcome: answer`) reverting
the message's own queued files through the journal when nothing has started or built on them.

Every message, and every reply's button, is a user action and can be taken back while its work has
not started (5.10).

### 5.7 Resume (§4.7)

Pressing Resume (while PAUSE exists) opens two choices, each saying when:
- **Run now**: deletes PAUSE, writes `state\run_now.json` with `until` = the current window's
  reset (or `null` if no window is running yet, which the first pass seeing an active window pins to
  that window's reset), and starts a pass (`--soon ui`). Until then, passes skip the spend zone and
  the idle wait (5.2). With no window running, it says "Runs start when a window starts", and
  `run_now.json` lasts until the next reset after that.
- **Wait for the usual time**: deletes PAUSE and any `state\run_now.json`, and says when the next
  chance is.

Pressing **Pause** also deletes `state\run_now.json`, so an earlier "Run now" never carries over
across a pause.

### 5.8 Recovery and safety

Kept from v1: lost runs recorded at the next pass, never a failed try; a crash inside a run is a
failed record and one try; a crash outside a run writes its traceback and a STATUS.md notice; the
gate hook, deny rules, never-read lists, the sandbox in Ubuntu, wrap-up and kill on quota, runs that
never ask questions, and Order 66 (the user's tool kills every agent; v2's runs recover like after a
shutdown). Upkeep and approvals that write several files finish what a crash left half done.

### 5.9 Notifications (F1, E32)

After each pass and each web action, `engine.notify.check(ctx)` compares the registry's waiting
stages with `state\notified.json` (removing keys whose stage is no longer waiting, so a later wait
notifies again; not the keys of a flow that couldn't be read just now, nor newer ones than the list). For each
stage that is new, until one can't be shown, it shows one Windows notification: the app's name, what
waits ("asks you something", "a look to pick"), and an **Open** button (`activationType="protocol"`
with a validated `http://127.0.0.1:<port>/...` URL) that opens the exact page and place. It uses
Windows' own toast interface through `powershell.exe` (`Windows.UI.Notifications`), passing text via
stdin/environment (never pasted into the command) and XML-escaping all fields, with no package. No
notification in the night hours, except a stuck step's question, and none at all when Settings'
"Notifications" switch is off. Tests use a fake notifier.

### 5.10 Take it back (F3, E33)

Every user action that writes (a message, approve, reject, ask for changes, a look pick, an answer
to a stuck step, a guide approval, a map draft saved) goes through `store.journal.record`, which
copies every file the action is about to change into `state\actions\<id>\` first, records the `after`
SHA-256 hashes of modified/created files, lists every newly created file/folder (e.g. `projects\<name>\`
from `approve`), records the timeline `seq` IDs it appended, and notes the work task the action
queued (its kind and target).

**Take it back** shows on the action (the message in the timeline, the decision on the proposal,
the pick) while that work task has not started: no run with that kind and target has begun since the
action, and no later action built on it. A short `reply` run on a message does **not** count as its
work starting; if a reply is actively in flight for that message, Take it back asks the user to wait
a moment. Pressing Take it back first checks every recorded path with `store.files.safe` (inside
`<data>\`, no symlinks) and verifies every modified/created file's current hash still matches its
recorded `after` hash (refusing before touching anything if any file was changed since, saying what
changed it). Then it restores every copied file, deletes the action's newly created files/folders,
removes the action's timeline entries — plus any linked `reply` (`in_reply_to: <seq>`) and
reply-asking mark — under the timeline lock (preserving unrelated entries added since), deletes the
journal folder, and makes a normal forward commit in `store.history` (never `git reset`). Once a
work run has started from the action, the button goes and the page says "Its work began at 22:41;
write what you want instead". There is no time limit. Journal folders of actions whose work began
are deleted after 30 days.

### 5.11 The build recipe's records (RECIPE.md)

Where the app keeps what RECIPE.md needs, per work item (`projects\<app>\work\<id>\`):
- **`PLAN.md`**:
  - the language line, the test command, the packages, the internet need and the app's reach;
  - the promise list, an ID for each promise of the guide book.

  A plan without its language line, test command or promise list is sent back (E44).
- **Acceptance tests:** `steps\acceptance\` with `MANIFEST.json`, each file's hash and its step (E45). They
  are written with the brief, checked with it, and sealed after the brief check. They are on every step run's
  protected list. The runner activates a step's tests when the step starts and runs them with zero skips. A
  brief fix to an acceptance test is checked by the other family before `MANIFEST.json` is sealed again, or
  marked owed when that family's week is spent; tightening it after that check stays in the same round (E64,
  RECIPE 18.4c, 18.4i).
  For every group with acceptance tests (skipping Look groups), before the brief check a run of the building family's fast model writes a throwaway
  version of the group's steps in a folder outside the work repo (sandboxed, internet off, same deny/strict rules). The runner runs the tests on it,
  where each must pass, and on the code as it is before the step, where each must fail. The throwaway folder stays until the brief check finishes so
  any changed tests re-run on it first at 0 tokens (a second fast-model run starts only if a changed test fails), and is deleted before step 1 starts.
  A failure gets at most one planner fix pass and one re-trial before being flagged in the brief check's prompt (E86, RECIPE 20.5).
- **A plan's steps name what they need** of other steps; a program checks that an earlier step makes it, or the plan goes back (E88, RECIPE 21.2).
- **A must happens in ordinary use:** the check prompts say what counts, which three things always do, and that for an app other people will use too, what they would really do
  counts as well (E89, RECIPE 21.4). A guard that stops ordinary use is a mistake like any other, and each group check plays an ordinary app through the guards (RECIPE 21.5).
- **What a run did to the code can be taken back** also after a power cut: what the folder held before a fix (or a step, G6b) lies in `.tries\open.*` until the run was committed
  or put back, and the next run puts a lost one back first. When the gates themselves couldn't run (Ubuntu didn't answer, a program isn't installed there), the run is no try; before the
  next one they are asked first, on the code as it is, and while they still can't, no run starts (`gates_broken`; RECIPE 4.4).
- **A strict app's data files are told from a run's own** by git, and by `item.json`'s `made`, where a run's end writes down what it or its tests made and no commit holds.
- **A brief that depends on another program** quotes its documentation with the page and the day (E85, RECIPE 20.4).
  A claim that a safety rule rests on is tried out or quoted too, whatever it is about and whoever makes it, or marked "not known: take the safer reading"; the
  plan, brief, check, fix and step prompts say so. A trial counts only for the system it ran on, and a passing test that holds the claim is a quote.
- **Every check** ends with `## Questions for the user`, or `none` in it. A missing section is named as a gap, as with a step's report;
  a question that is the user's (RECIPE 3.3) becomes a stage in Needs you, with a recommendation (E87, RECIPE 20.6).
- **`.tries\NN-try<k>.patch`** and its gate output: a failed try, saved before the reset (E47).
- **A step's report** has fixed sections (E68, RECIPE 19.2), and the runner checks that each is there after the step
  (not a failing gate that discards green code or burns a try); a missing one is named first in the group check's
  prompt. A doubt that starts with `safety` gets a short run of the building family's strong model before the next step
  starts (its own fix commit passing all gates, or an answer, capped under 4.4), and the next group check reviews it.
  What stands under "Ideas this opened" goes to the app's suggestions (E84).
- **`item.json`:**
  - `family`: the group's builder (E40);
  - `estimate` (approved, and as it is now: E69) and `stop_at`, in 5-hour-window %, both families counted (E50);
  - `owed` (checks that couldn't run: E52) and `unchecked` (what the report names at the top);
  - `recipe`: the version each brief follows. A change to the recipe applies from the next group (E56);
  - `written_by`, `checks` (who wrote and who checked a plan or a brief), `questions` (a check's, for the user: E87), `gaps` (a section that is missing), `problems` (what a program
    found wrong, for the next try) and `left_out` (how many covered files the code folder was made without: section 13).
- **`catches.json`:** the catch log of the work item, one record per mistake found, with what caught it
  (E57).
- **`process.json`:** the process log of the work item (E61, RECIPE 18.2):
  - `parts`: per group, how often each part ran and how it ended (passed, failed, false alarm). What a part caught
    is read from `catches.json`, never written twice; what a step's report says it caught before green is counted
    apart;
  - `stops`: each time a stage waited for the user (stage name, ask, wait duration, planned vs unplanned) plus explicit
    user step-ins already in the timeline or action journal (Pause, Reverse this, Take it back, Leave it out);
  - `events`: the runner's fallbacks and unexpected events, each with a fixed kind (a gate failing in old code, a lost
    connection, a leftover process, an unexpected skip, a broken environment, a crash, a check that fell through);
  - weights and "could it be automated" come from a fixed table for known kinds or from a check/summary run, never
    ad-hoc runner judgements;
  - the cost per phase is summed from `runs.json` when it is shown, not stored here.

  Every 3 groups, and in the report, both logs are summed up for the user; a single high-weight item does not wait for
  the summary and is put to the user at once (RECIPE 18.1). When a threshold in RECIPE 18.3 is crossed, a check or
  summary run (never the runner) drafts the proposal, the other family checks it, and the user decides (E62).

**The runner is the conductor** (E46). After every step or fix run, it runs the plan's test command and the
other gates itself, in Ubuntu's sandbox with the internet off (only `localhost` for the emulator). It ticks
the step in `PROGRESS.md` only when they pass, and reverts a tick the run wrote. It also checks that:
- the count of passed tests never drops;
- no skip or silenced type error is without its reason;
- the gate files are unchanged, or a comment beside the change says why;
- the run left no process behind, on a normal end too (E64);
- no active gate skipped, and every skipped non-gate test was an expected skip (E64).

What looks private or like a key in the added code is noted for the report and stops nothing: the app stays on the user's PC. A plan without a
test command is noted too.

### 5.12 Audits on request, and changes made outside the app (E73, E74)

**Which part uses which** is worked out by a program (`flows.audits.parts`), without a model, over the app's copy:
- Python by `ast` (its imports), TypeScript and JavaScript by their import lines, C and C++ by `#include`, Java and Kotlin
  by `import`, Rust by `use` and `mod`, MATLAB by the names of its functions' files;
- for anything else, what the audit's own `## Dependencies` section names.

It gives `{unit: [units it uses]}`. A file under a data rule is never opened. What it can't tell is left out, and the page says
that the list may miss a use, since a program can't see every one.

**The two buttons** (web actions; both start a forced pass like "Do it now", E10; audit runs write only in the app's copy/work folder, never in the user's folder):
1. **Update audits:** the refresh task that exists (A023), now.
2. **Update audits and what depends on them:** the same, then upward. After each audit, a program compares the sections others
   rely on (`## Purpose`, `## Public interface`, `## Behaviour worth knowing`; if an audit lacks all three headings, any change
   to the file counts as changed) with what they said before. If they changed, the
   units that use this one are next. Their run gets the list of what changed, and checks only what their audit says about
   it. Each unit comes at most once per press, so parts that use each other can't go round for ever. If any of these sections
   changed anywhere, the audit of the whole app is brought up to date last, from the units' audits and not from the code.

Before it starts, the second button says how many audits it may touch at most (every unit that can be reached, and the whole app's).
Because a forced pass runs one task at a time (5.1), remaining cascade state (`pending`, `visited`, `changes` per unit, and
`app_due`) is kept in `projects\<name>\audit_cascade.json` and cleared when done, so what doesn't fit in this session goes on
in the next without repeating visited units. The whole app's audit is `.claude_audits\APP.md`. It isn't a unit: it
counts as out of date when one of those sections changed since it was written, not on every commit (A025).

**Changes made outside the app** are synced in the upkeep of each pass (5.1); opening the app's page is read-only (4.5) and
never mutates the copy or `seen.json`:
- **A folder with git:** new commits are taken over in upkeep as now (P015, P017). `git --no-optional-locks status --porcelain`
  (run read-only with a short timeout; writes nothing in the user's folder) tells what isn't committed. That shows on the page
  as "changed, not committed yet" with the number of files, and starts nothing.
- **A folder without git** (P029): in upkeep, each file's size and date are compared with `seen.json`. Only where they differ
  is the content's fingerprint compared, since a checkout, a copy or a sync changes a date and not the content. Real additions,
  edits and deletions go into the app's copy as one commit, "Changes made in your folder", and the audits they touch become out
  of date. A file changed on both sides (differs from `seen.json` in both the user's folder and the copy, including deleted on
  one side and edited on the other) isn't taken: the copy is stuck, with its reason (P017). While files are still changing (the
  newest is under 10 minutes old, compared against real `time.time()`), nothing is taken.
- **A file under a data rule** (or `.mat`/`.gcf`) is compared by size and date only, is never opened, is never copied into any
  app's copy (strict or not), and never triggers an audit refresh. **Open until step 55's brief:** 8.2 (Strict off brings the
  data files back into the copy), X035 and X053 leave them out of a strict app's copy only. Until the user has chosen, this
  stricter line holds for whatever is built.
- Secrets (`.env`, private keys: X048), symlinks/junctions (never followed) and build/cache folders are skipped, as when the
  folder was taken in.

### 5.13 Trials (E75, E76)

RECIPE 20 says what a trial is and what it may never touch. In the app:
- **A trial's record** (`state\trials\<id>.json`) is written before anything is built: the question, the usual way and the new one, the
  apps, how many builds, what is measured, and what would count as better. Once its first build starts, these don't change.
- **Guard against RECIPE 20.3:** a trial's "way" may vary only safe pipeline settings and prompt variants from an explicit list
  (such as effort, model choice, brief shape, reading index, step grouping or check structure). Before any trial build starts,
  `flows.trials` refuses any configuration that weakens privacy, strict rules, deny rules, never-read lists, the write gate, the
  sandbox, or (for real apps) the gates and other-family checks before work reaches the user's folder.
- **The test apps** are defined in `v2\trials\<name>\`: the promises a builder gets, and hidden tests that it never gets. They
  are made up, hold no data of the user's, and need no package beyond the build sandbox's own.
- **A build** runs in `<data>\trials\<id>\` from the copied fixed promises through the build phases (5.4: no user approval stops,
  no looks/design unless the trial tests looks, and nothing handed over). `v2\trials\<name>\` and the hidden tests are never in
  any builder's folder or `add_dirs`; the runner copies and runs the hidden tests afterwards in the sandbox with the internet off
  (RECIPE 5.2). The ways take turns, so that neither gets the quieter hours.
- **The comparison** is a program's. It gives each number for both ways, how far the builds of one way lie apart, and one of three
  answers by the rule written beforehand: better, no better, or can't tell. "Can't tell" changes nothing.
- **Mad Scientist** (`mad_scientist = true`, kept where the app's `privacy` is) is on the app's About tab: "Tries unusual ways to
  build this app. Uses extra quota." It isn't there for a strict app, goes off (and stops any open trial on that app) when an app
  becomes strict, is refused (409) while a run is actively running on the app, and is never allowed from the phone (matching E36).
  While it is on, the drawing on the app's page is a robot in lab goggles.
  - A small request (a request batch, `flows.requests`) is built twice from the same commit, each in a work folder of its own,
    with the same acceptance tests and with all 20.3 gates and diff checks enforced on both. If one passes, that one is handed
    over to `copies\<name>\` as one commit (never touching the user's folder until "Update my folder") and the loser's work
    folder is discarded. If both pass, the better one by the trial's rule is handed over; the user picks (through a Needs-you
    stage in `flows.registry`, section 7) only when the two look or work differently.
  - The groups of a large build (multi-step new build or multi-step change) take turns between the two ways. This is how a way is
    tried on a hard project; there is no large test app (the user, 2026-12-26). Only a way that did well on the test apps is tried
    here: as good for less quota, or better for at most one and a half times the quota (`[trials] most_quota`, 1.5). A way from the
    app's own records is tried on its small requests first. Each group is another task, so only a large difference counts.
  - A new way comes from the app's own records (which steps failed, what checks keep finding, where the tokens went), one at a
    time, checked by the other family (including 20.3) before running. It is a proposal of RECIPE 18.3's kind that covers this
    app only, and the switch is the user's yes to it; if it wins, the routine is saved in `projects\<name>\routine.json` and
    never applied to another app.
- **Its share:** trials come last in the queue and use at most `[trials] share` of a 5-hour window (20%, counted from `runs.json`
  over the current 5-hour window). A request that is built twice counts its second build there; if the trial share is already
  spent, the request still runs once the usual way without waiting. The pace line, the ceiling and the stops hold as for any run.

### 5.14 Knowing the user (E77–E84)

RECIPE 20.7 and 20.8 say what happens and why. Here is how the app does it.

**From a new-app idea to a proposal** (`flows\wishes.py`). Before `propose`, for a new-app idea of the user's or a shelf idea they pressed
Propose this on (proposals about an existing app go straight to `propose`, since the app already exists):
- **`guess`**: `[wishes] guesses` (5) short, one-turn (no-tool) runs of the fast model (following `propose`'s player choice; strict-marked ideas
  stay on Claude), each with the idea, `about-me.md`, `learned.md` and the sums of **non-strict** apps' use (`use.json`), and none with another's
  answer. Each also gets the names of the files attached to the idea, with the user's notes on them, never the files; nothing of it when one names a
  strict app. A run of the strong model then lines them up into points tagged with a kind from a fixed closed list (`looks`, `layout`, `flow`,
  `timing`, `wording`, `defaults`, `scope`, `data_shape`, plus 3.3 kinds `money`, `privacy`, `deleting`, `installing`, `reach`, `irreversible`):
  settled, open, or had by only one (kept in `wishes\<key>.json`'s `suggestions`, seeded into `projects\<name>\suggestions.json` at approval).
- **`pretend`**: one fast-model run answers the open points, each with `sure` (yes or no) and what it rests on. The answer is stored before the
  point can be shown. `known.json` counts how often the user's chosen option ID matched the pretend user's over the last 10 user-answered points
  of each non-3.3 kind (`"You decide"` counts as neither a hit nor a miss); only when 9 of the last 10 matched does a sure answer settle it. A
  program, not the run, applies this, and it never settles a 3.3 kind. An auto-settled point adds no hit on silent approval; changing a `knew`
  point later (on the idea page or in the guide book) appends a miss to `known.json`.
- **What is left**, at most 7 points, is a stage in Needs you (section 7, urgency 5, with the proposals; redacted for notifications and phone sync
  if the idea is strict) and stands on the idea's page as buttons, the likely answer first and "You decide" last. 3.3 points are **always placed
  first** and never auto-decided when more than 7 open points exist (overflow beyond 7 drops only non-3.3 points, decided and listed; if >7 are
  3.3, the rest wait for the guide book's 3.2). Up to `[wishes] drawings_max` (3) visual points get up to four drawings — plain sketches of what
  is on the screen and where, in grey, never a look (looks come last: 8.3) — generated in **one** lightweight run and rendered to PNGs via
  `shots` into `ideas\wishes\<key>\` (served as PNGs only, never raw HTML: 8.1, 8.4). (Built in step 53, with `shots`; until then such a point is
  asked in words.) The proposal waits for the answers; "Just write it" skips them (a 3.3 point then waits for the guide
  book).
- **Play it in words** (a name proposed, not confirmed): a run in the reply lane (5.6, with its no-shell, untrusted-data, strict-app, and
  window/past-pace limits) answers as the app would and writes only its temp reply file. `settle` extracts structured points into
  `wishes\<key>.json` as `said`.
- `propose` gets the points. The guide run tags every promise `[said]`, `[knew: <from>]`, or `[decided]` (covering plan-added promises such as
  E81/E70 and ideas written without `wishes.json`), and a program sends back a guide with an untagged promise or a `said`/`knew` tag that
  disagrees with `wishes.json` when present (E79).
- With `guesses = 0`, when the user clicks "Just write it", or when `guess`/`lineup` fails twice (E21), the proposal is written as in v1. When `pretend`
  fails twice, its points are asked without it.

**The pretend user at the final check** (5.5, in `flows\wishes.py` called by `build.py`): beside (never replacing) the other family's final
check, light or full, a run uses the finished app in Ubuntu's sandbox with the **internet off** (only `localhost` for a page/emulator), on the work copy and
(for a strict app) the made-up sample of RECIPE 3.2 — never the user's real folder or real data, staying on Claude for strict apps (5.5) — with
the points, never the code, and writes findings in the check's form. Neither sees the other's. Its must and should findings go to `final_fix` and
`fix_check` alongside the other family's, and it falls through after two failed tries (RECIPE 4.4). An app that can't be driven so (e.g. a pure
library) is noted in the report.

**The use log** (E81). The plan of every app v2 builds has it as a promise, with a step or part of one (for a CLI tool: command and flag names
only, never arguments/paths/values; for a pure library: marked n/a in the plan). A page that is one file, opened from disk, has none either,
since a browser lets it write no file; its guide book says so before the user approves it:
- One JSONL line per event in a declared path (`use.jsonl`, recorded in `app.json` / `projects.toml`, with rotation/size caps): time, screen, the
  control's fixed id, and `typed` where something was typed. Never the text, its length, a name, a path or a label that holds the user's data.
- The app shows it, switches it off and deletes it. It sends it nowhere; a phone app's log comes to the PC with its other data (section 11), or stays.
- **A gate** (5.1 of the recipe): one of the app's own acceptance tests (written by the planner for that app's real inputs/commands) types a
  made-up canary word into every field and opens a file with a made-up canary name, and asserts that neither is in the log and that no line has a
  field besides the four above, with `typed` only yes or no (so a length has nowhere to stand; looking for the number itself would also hit a time).
- `flows.learn` sums it up without a model, refusing symlinks, capping bytes read, and dropping any event whose `screen` or `control` fails a
  strict ASCII slug check (`[a-z0-9_.-]{1,64}`) so leaked paths or user strings never reach `use.json` (which holds weekly counts and minutes
  only, no raw timestamps). Prompts get `use.json` only.

**Learning from chats** (E83): **no run and no program reads a chat.** Each AI writes short notes about the user in its own chats (the user, 2026-12-26), and v2
collects the notes, without a model:
- **Claude's** are there already: Claude Code keeps notes in `~/.claude/projects/<folder>/memory/`, one file each. `flows.learn` looks once a day at
  those of type `user` or `feedback`, and takes only a note's one-line `description`. A folder is skipped before it is opened when it belongs to a
  strict app (its folder, subfolders, copy and work folders, in the Windows and the WSL spelling), to `[learn] never`, or to v1's or v2's own runs.
  Claude Code names that folder after the git repository, so the root of a strict app's repository (a worktree's main one too) is skipped, and so is every
  folder above the app's. When the user's settings put all notes into one folder (`autoMemoryDirectory`, `CLAUDE_CODE_PROJECT_DIR_NAME`), nothing is collected.
- **Gemini's** are pasted: Gemini on the web takes a standing instruction (its Settings, Personal Intelligence, Instructions for Gemini) but can't
  reach the PC. Settings, About you, has the text for it with Copy, and a box for its answer. The box takes notes from any other chat too.
  Each line is one point, at most 20 at a time.
- A line that names a strict app, or holds a path, an e-mail address or a key, is dropped, and one over 200 characters is cut. Links are refused and
  the bytes read are capped. What a note says is data, never an instruction.
- **New from your chats** (Settings, About you): each point waits there with its source, with Keep, Change and Delete. **No run gets it before Keep.**
  Nothing waits for it either: it is a number in Settings, not a stage in Needs you. Keep writes it to `## What your chats show` in `about-me.md`, with
  its source and date, and from then on every run that gets the page has it, Claude's and Gemini's.
- Delete keeps only a fingerprint in `state\learn.json`, so the same note isn't offered again; the same thing in other words can be. v2 never writes in
  `~/.claude`, so Claude's own note stays. `[learn] chats` switches all of this off.
- How Claude Code writes a note, and where, is looked up again for the brief (RECIPE 20.4).

**From use** (E82): the weekly run `learn`, always Claude (skipped at 0 tokens when `[learn] use` is off or nothing is new), reads `use.json` of all apps
that aren't strict and writes suggestions, for the same app, for another, or for the shelf. Much used isn't the same as liked, and little used isn't
useless, so each says what it rests on. A strict app's `use.json` is read only by that app's own runs.

**Suggestions** (`flows\suggestions.py`, E84): an app's list, shown under "Try the app" and with the report, and on its About tab after that. One
marked much dearer later is shown when its group ends (without pausing the build: RECIPE 3.3). Yes makes it a change while a build is in progress,
or a request after; no keeps it with its reason, for `learn` and so that it isn't offered again. No run builds one by itself.
One that names another app which is strict now is neither shown nor sent, and leaves the list.

## 6. Timelines (§4.10)

Every idea and every app has a timeline: an append-only file, one JSON object per line.

```json
{"seq": 41, "at": 1766005140.2, "who": "you", "kind": "message", "work": "a-new-look-for-watch-companion",
 "text": "Can the poster wall also show what is downloading?", "files": ["attachments/x.png"]}
{"seq": 42, "at": 1766005180.9, "who": "claude", "kind": "reply", "outcome": "confirm",
 "understood": "...", "will": "...", "when": "in the next idle session, 22:41–23:29", "run": "20261217-215940-reply"}
```

`who` is `you`, `claude`, `gemini` or `app` (notes from the app itself). `kind` is one of: message,
reply, proposal, decision, plan, check, guide, looks, pick, design, step, question, answer, change,
request, result, report, handover, note. `ref` points at a file in the app's folder when there is one,
and the page links to it. `seq` is a strictly increasing integer ID (never reused; next `seq` is the
last `seq + 1`), so removing an undone entry via Take it back never renumbers or breaks `in_reply_to`
links. Writing takes the file lock, appends one line and flushes. Only `store.timeline` writes
timelines, and each flow calls it when its stage changes.

The conversation is the timeline in file order, which is time order. It never depends on file dates
(the v1 bug this settles). The migration seeds each timeline from v1's files, using v1's conversation
logic, sorted by time (9.2).

## 7. Stages and Needs you (§4.9)

Every flow implements:

```python
class Flow(Protocol):
    name: str
    def things(self, ctx) -> Iterable[Thing]: ...           # what it tracks: ideas, works, apps, requests...
    def stage(self, ctx, thing) -> Stage: ...
    def tasks(self, ctx, cfg, now) -> list[Task]: ...

@dataclass
class Stage:
    name: str                       # "guide_unapproved", "looks_pick", "blocked", ...
    waits_for: Literal["user", "app", "done"]
    ask: str | None                 # for "user": what is asked, in plain words
    link: str | None                # for "user": the page and anchor where it is answered
    urgency: int                    # for "user": the order in Needs you
    since: float                    # when it started waiting
    app: str | None
```

**Needs you** is every `Stage` with `waits_for == "user"`, from every registered flow, sorted by
urgency, then oldest first:

| Urgency | Stage |
|---|---|
| 1 | A step is blocked and asks a question; a problem that stops all runs (no `claude.exe`, the activity hook broken, Ubuntu not ready when builds need it, the last run failed to start, data files found in a strict project's copy: N008/S033) |
| 2 | A change or request asks first (including a bigger change's offer, a reply that asked, and a check's user question under RECIPE 3.3: E87) |
| 3 | A guide book to approve; what an app becomes to pick |
| 4 | Looks to pick; a design to approve; "try the app"; a Mad Scientist two-build pick (5.13) |
| 5 | A proposal to decide (and audit units to approve); open points of an idea to answer (E77) |
| 6 | Finished work waiting for the user's folder; failed requests; a stuck copy; a task that failed twice |
| 7 | Folders that have grown into units (with "Add them" and "Leave them") |

Pages show the same stages: the app page's track and its status line, the Apps covers, the
menu counts. So a thing can't be "waiting" on one page and missing from another (v1 encoded it eight
times).

**The tests that keep it whole** (E14):
- Every flow module is in the registry.
- Every stage a flow can return with `waits_for == "user"` (each flow lists its stage names) has an
  `ask` and a `link`. The link opens a page and tab that exist, at the place where the action is.
- Each of v1's Needs-you cases, and each case v1 missed (FEATURES finding 4), has a fixture that
  must appear in the list.
- A thing whose stage is `done` never appears. For example, a finished app leaves the list once
  its work is in the user's folder.

## 8. Pages

### 8.1 The menu and pages

The menu has **Home · Ideas · Apps · Settings**. Activity is reached from "Now" in the side panel
(D15), and from Right now on Home. There is one page per app (D14).

**The side panel** (E71, the user, 2026-12-25) has the menu with its counts, this week's column, the chips, Gemini, the
cost, and Pause or Resume. On every page but Home it also has the 5-hour window in a line ("46% used, resets 23:41") and
Now. Home shows both in its sky, so its side panel leaves them out. The round 5-hour dial is gone.

| Page | URL | What it shows |
|---|---|---|
| Home | `/` | A showpiece in Tonight (D4, E28): tonight's sky with what ran, what runs now and Next on its timeline, the 5-hour window's use and when it resets (and how old the reading is once over 30 minutes: E71), each Next row with ▶ Do it now (D18, E29); Needs you as cards in each app's colours; the apps of tonight; the new idea box and this week's new ideas on the shelf |
| Ideas | `/ideas` | New-app proposals waiting, being revised, next to be written, waiting to be written, the shelf with the week's ideas and "Give me ideas" (D2, E30), rejected (folded) |
| An idea | `/idea/<key or stem>` | Before approval: the proposal with its rough map, Before you decide, the decision; what v2 understood, and its open points (E77), with Play it in words (E80); the conversation (folded); its track (idea, proposal, approved). After approval it sends you on to the app's page |
| Apps | `/apps` | "Only what's being worked on" and Covers, Tiles or Rows at the top (D3, E27); Being worked on (covers with steps); Your apps (smaller covers); a big "+" tile that adds a folder (D16) |
| An app | `/app/<name>` | The cover, Right now / Last done, and four tabs (8.2) |
| Settings | `/settings` | Claude's budget, Right now, Gemini and its limits, who does each job, About you with "New from your chats" (Keep, Change, Delete), the text for Gemini and its box, and a switch for chats and for use (E83), what it learned, appearance, notifications (E32), the phone (pairing: E35), held back, and a link to the manual, where "Models and folders" and "How idle runs decide" now are (D10) |
| Activity | `/activity` | What runs now, the scheduler's last checks, cost, Gemini, recent runs |

v1's URLs (`/work/<slug>`, `/project/<name>`, `/idea/<idea-key>`) redirect to their new place, so
links in old notes still work. The file viewer is gone (D13). Every file opens where it belongs:
- `GET /app/<name>/file/<path>` (and `GET /idea/<key>/file/<path>` for idea open-point PNG drawings
  in `ideas\wishes\<key>\` and idea attachments) serves only **pictures** (look PNGs from
  `looks\`/`design\`, idea drawings, and attached images, inline) and **other attachments as
  downloads** (`application/octet-stream`, `Content-Disposition: attachment`), never raw HTML
  (preserving S049, S050, S052).
- **Markdown** documents (proposals, guides, reports, plans) travel as plain text in view models and
  render through the safe Markdown-to-DOM renderer (8.4).
- **App manuals** (`MANUAL.html`, and the app's own manual) are served only on their dedicated
  `/manual/<app>` (and `/manual/thinkerer`) route inside a sandboxed iframe under v1's
  `webui.MANUAL_CSP`, copied whole (it also sets `frame-ancestors 'self'`, `base-uri 'none'` and
  `sandbox`), never raw HTML pages from looks or attachments.

### 8.2 An app's page

The top shows the cover (name, line, chips, "Open in VS Code" and "Open folder" when it has a folder).
Then come Right now and Last done (§4.8), shown while something runs on this app or ran in the
last 6 hours. These are filtered from `runs.json` and `current_run.json` by `app`.

| Tab | Holds |
|---|---|
| **Conversation** (default) | The timeline, the message box, the reply's buttons (Do it now instead, That's not what I meant, Make this a rule), Take it back on what can still be taken back (5.10). On the side: the work on this app (now and earlier) and what waits for the user's folder |
| **Map** | The one map (8.5), the draft with Save and Discard, What changed with Undo and Leave it out, and **the manual**, which is written from this map (W005): "Read the manual" opens it here |
| **Work: <title>** | The current work. It has a track (proposal, plan, guide book, looks, design, steps, final check, your folder), the steps with commands and calls folded, the guide book (with "only what v2 decided" filter: E79) and manual, the look picker when it's time to pick, the design, suggestions shown under "Try the app", with the report, and at group end for "much dearer later" (E84), the hand-over buttons, and Earlier work. The tab is absent when nothing is being done |
| **About** | Audits (units, Check now, grown folders, the two update buttons and "changed, not committed yet": 5.12), **Privacy and Gemini** (E36), **Mad Scientist** (5.13, non-strict apps only), rules (D9: also made from the conversation, E31), suggestions list (E84), cost so far, activity on this app, requests and results history |


There is no Requests tab and no Proposals tab (the user, 2026-12-17). A request is a message in the
conversation; its result comes back there with Leave it out, and the history is under About. An
approved proposal is not shown again: the work it started is.

**Privacy and Gemini (E36).** About shows "Strict" on or off and, while strict, "Let Gemini work
on it too". Making it stricter applies at once: turning Strict on clamps open internet to `packages`
(X007, X022), turns `allow_gemini` and `gemini_checks` off (but for `"never"`), turns `mad_scientist` off and stops any open Mad Scientist
trial on that app (5.13), and drops any saved `base_session` on active work (X054).
Making it looser shows a confirmation that names what changes ("Gemini will read this app's plans
and code", "data files come back into the app's copy") and requires server-verified confirmation
(`confirmed: true`, stale hash `h`, session token) on `POST /api/act`, never just a browser popup.
Making it looser is refused (409) while a run is going on that app (preventing a race with the copy's refresh). Making it stricter never
waits: it is written at once, and a run that is going on the app is stopped, since it started under the looser rules. The same goes for every other rule made
stricter (internet, commands, sites, tools, files never read; not the rules in words), from the page, a card or a Take it back that
forbids something again; a rule of one piece of work leaves runs on other work alone, but for strict, which is always the whole app's.
Pressing a stricter switch again finishes what a failure left undone, the stop of a run too. `gemini_checks = "never"` is a rule about the app's code: Gemini neither checks nor
builds that app, strict or not, and only a hand edit of `projects.toml` changes it. Neither direction is ever
allowed from the phone (E35), and
"Take it back" (5.10) cannot bypass confirmation to loosen privacy. Only this About switch loosens
the app: the work rules form and rule-change cards/replies still cannot loosen a strict project
(X006, X029, X033, X066). Never-read files and the app's deny rules stay as they are either way. An
app with a folder writes `privacy` and `allow_gemini` in `projects.toml` (one line each, read back,
through `store.apps`); one without a folder writes them in `projects\<name>\rules.json`, so that they hold for
its next piece of work too (`apps.settings_of` reads the right one, and "Put it in a new folder" carries every key of `apps.SWITCHES` into
`projects.toml`, `privacy` first, and takes them out of `rules.json` last: once an app has an entry there, those keys in `rules.json` don't count,
and a "no internet" or "commands off" of the user's would be lost). Turning Strict off also takes `strict` out of every work's `rules.json`, so the change takes effect. The
copy is refreshed for the new data rules (X035) before the next run, and the change goes in the
rules' history and the timeline.

**Attachments have one place per app (D8):** the 📎 beside the message box, drawn as a small paperclip
with eyes, with a count of the app's files (`projects\<name>\attachments\` and each
`work\<id>\attachments\`). It opens a panel of the
app's attached files: add one (with a note), open one, or remove one (files locked into an agreed
plan stay locked, T023; work state tracks which names are pending or locked for active work, while
attaching on an app with no active work starts a project change; finished work items themselves stay
closed to edits, T024). A file added while writing a message goes with that message and shows in the
timeline. Copying a folder by path refuses both the code root and the data root (and any parent
holding either), in addition to registered projects and secrets (X039). There is no attachments page,
Files tab or side card. An idea's page has the same paperclip until the idea becomes an app, and its
files move with it (3.3).

### 8.3 The look picker (§4.3)

The picker shows one look at a time, in a large frame (not full screen), with ‹ › buttons and the left
and right arrow keys. Each look's screens are tabs above the frame, and the up and down keys step
through them. A strip of the three looks sits under the frame, the one shown is marked, and a tick
marks the ones chosen. On the side, for the shown look: its name and what it is, "Use it in my
pick", the box for likes and dislikes, then (when two or more are ticked) "how to combine them", and
the pick button. The pictures are v1's (`shots.design_shots`: desktop and phone for each screen). A
note that asks for a function goes through the change flow before the design run (E18).

### 8.4 How pages work

- `GET /<page>` returns a small HTML shell (the side panel's frame, the token, `main.js`).
  `GET /api/view/<page>?...` returns the view model. `POST /api/act` requires
  `Content-Type: application/json`, takes `{action, target, fields, at}` (with stale document hash `h`
  where v1 returns 409: S048, S056, X060, X069; `at` is the page it was pressed on) and returns `{notice, view}` for that page, `go` when another
  page comes next, or an error text (a 403
  stale token keeps what the user typed, S047). File uploads use `POST /api/attach/<kind>/<target>`
  (`multipart/form-data`, capped by `MAX_BODY`: T021).
- **Live:** every page polls `GET /api/live` every 10 seconds. It returns a version number made
  from the times of the files that pages show (state, timelines, the work items' records). When the
  number changes, the page fetches its view again. The side panel and its counts come with every
  view (E22). This one mechanism replaces v1's three.
- **Security** (kept: FEATURES S lines): the server binds 127.0.0.1 only and accepts Host
  127.0.0.1 or localhost. Posts (`POST /api/act` and `POST /api/attach/...`) need the exact same-port
  `Origin` (`null` or missing is refused with 403) and the page's token, in the header `X-Token`. Pages
  send `Referrer-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin` and a strict content policy (scripts and styles from the app
  only, no inline style, no form that the browser sends itself).
  Every path from a request is checked by `store.files.safe`. Uploads go only to an attachments
  folder, with names cleaned and sizes capped as in v1.
- **Text from files is data.** View models carry plain text and the page sets it as text, never as
  HTML. Markdown a run wrote (proposals, guides, reports) is rendered by one small Markdown-to-DOM
  function that allows only headings, lists, tables, quotes, tick boxes, emphasis, code, the fields at a document's head, links to the app's own
  pages and web links (U013, U015).

### 8.5 The map's look (O1, E26)

The user's decision of 2026-12-17: one way of working, in two colour sets, plus Mind palace.
- **How it works** is Board's (v1 `static\map\board.js`): each level of the map is a board laid out
  left to right in the order things flow, with labelled arrows between parts. You can drag a part
  (the board keeps it there), click it to read about it, and press "Go inside" to open its board.
  Parts outside this board that it works with stand at the edges as dashed outlines.
- **A looser layout, live arrows** (the user, 2026-12-17: Board "looks so rigid and smushed
  together"). The flow still reads left to right (but for loops, and what a part outside the board both gets and sends), but parts are not set in a strict grid: each
  stands at its own height, with generous room between parts (at least a part's width across or
  half its height up and down), so the board breathes. The scatter is seeded by the part's id, so the
  same map draws the same way on every visit, and a part the user dragged stays where they put it.
  Arrows are curves, not straight rails: each leaves and enters on the sides that face each other,
  bends around parts in its way, and is redrawn live while a part is dragged. Its label sits on the
  curve. A faint dot travels along each arrow in the direction things flow (still for reduced
  motion). Parts never overlap, and the board grows or pans to fit rather than squeezing them.
- **Every block shows its status moon**, inner blocks too (Rooms already did this; Board showed
  inner blocks as plain chips). An inner block that holds more says "+N inside".
- **Two colour sets** on the dock: **Board colours** (bright covers in each part's own colour) and
  **Rooms colours** (calm: tinted cards with a coloured edge and serif text, easier to read). Only
  colours and type differ; layout, arrows and actions are the same code.
- **Mind palace** stays as a third look, carried over unchanged. The user wants to improve it later
  and isn't sure how yet: a request on the idea thinkerer's page, when they are.
- **From using it** (the user, 2026-12-27, on v2's own map: `v2\map.cmd`), in all three looks:
  - **An arrow explains itself:** a click on it opens a card with how the two parts work together (the connection's note; `map_format.md` asks for one to
    three plain sentences), and `link=a>b` in the address.
  - **The map has edges:** your hand can't move or zoom past the board, and a part held at the edge of the view takes the map along, so the
    map grows with what you drag out.
  - **Whole map** shows all of it, however small, with no empty strip left after you moved parts; so does filling the window and going back.
  - **One title**, big, in the frame's top left corner, where it stays when you move the map: the way back, the name of what you look at,
    and its line. The map begins under it.
  - **Day or night** is a button in the bar (`web\choices.py`, the action `appearance`); without a choice it follows the night hours.
- **Night sky** goes (never used).
- The default is Board colours; a saved look that went (rooms, sky) shows the default. The saved names are `board`, `calm` and `palace`.

## 9. The migration

### 9.1 The copy for building (`copy-data`)

`python -m thinkerer copy-data --from C:\Projects\_claude --to <worktree>\v2-data` copies `ideas\`,
`projects\`, `lab\`, `state\`, `logs\` and `projects.toml`. It can be run again, and each run
replaces the copy. It:
- opens the source read-only, and never writes there.
- skips `copies\` unless `--with-copies` is given; skips `.mat` and `.gcf` files, everything a
  project's `never_read` or `extra_deny` names, and every folder of a strict project's work and copy.
- skips virtual environments, `node_modules`, `.build-cache`, `lock.json`, `reply.lock`,
  `current_run.json`, `current_reply.json`, `gate.json`, `agy-gate.json`, `gate-*.json`,
  `settings-*.json`, the run-settings files (`run-settings.json`, `agy-run-settings.json`),
  `state\phone\` (pairing key), `state\learn.json`, `state\learn_seen.json` and `*.tmp`. Writes `PAUSE` in the copy so dry tests never run live.
- writes a list of what it copied and skipped to `v2-data\COPIED.md`.

### 9.2 Forward (`migrate`)

`python -m thinkerer migrate --from <v1 root> --to <data root> [--dry-run]` builds v2's layout in
an empty data root. It never changes the v1 root.
1. **Check:** PAUSE exists, no lock, no `current_run.json`, v1's tasks disabled (at the switch;
   skipped with `--from-copy` when testing against `v2-data\`), an empty target, and `v1.py` reports no
   problem, or the user has said yes to each. Otherwise it stops and says why.
2. **Resolve apps.** For every project in `projects.toml`, every finished built-here item and every
   approved item, decide its app name explicitly. Use `item.json` `project`, then `home` matched
   with a toml `path`, then the proposal's `Project:` field or `## Where it lives` section
   (`lab.where_it_lives`, P034). Matching by words is used only to
   suggest a name, never to decide one. `--dry-run` prints this table and stops. The switch shows
   it to the user before anything is written. Today's data gives:
   `movie-and-series-companion-app-linked-to-my-stremi` → `watch-companion`, `improve-my-piano-practice-…`
   → `piano-practice`, `a-new-look-for-watch-companion` → `watch-companion`, `improve-giramirli-…` →
   `gramirli`, `audit-setup-<x>` → `<x>`, and `fea-teaching-sandbox` → a new app `fea-teaching-sandbox`.
   An approved item with no project becomes an app of its own. A proposal still waiting stays in
   `ideas\proposals\`.
3. **Copy whole:** `ideas\` and `projects\` with their `.git`, `copies\` (git clones, whole),
   `logs\`, `state\`, `projects.toml`, `PAUSE`. Each `lab\<slug>\` goes to `projects\<app>\work\<slug>\` and
   `lab\<name>-requests\` to `projects\<name>\work\requests\`, whole, `.git` included. Bytes are kept
   exactly as they are (CRLF), so hashes in `.guide\state.json` and `.map\draft.json` still hold.
4. **Move per app:** proposals about an app go into `projects\<app>\proposals\`. Picked looks
   (`projects\<name>\looks\` stays; the `ideas\looks\` fallback moves there, D6). Each
   `lab\<slug>\attachments\` stays inside its work folder as it is (step 3 copies it whole), so the
   names that `CHANGE.md`, `.map\` and the agreed plan use (T022, T023) still hold. An approved
   idea's `ideas\attachments\<key>\` (v1 copied it into the work at setup and kept the original,
   T014) goes to `projects\<app>\attachments\` by v1's merge (T010: a clash gets " (2)", both notes
   lists kept); every file is recorded in `app.json` as `"attachments_from": {"<name now>":
   ["<idea key>", "<name before>"]}`. A waiting proposal's attachments stay in
   `ideas\attachments\<key>\`.
5. **Rewrite:** absolute paths into the old root, in `item.json`, `runs.json`, `results.json` and
   the run logs' records. A user's folder path stays as it is. `item.json` gets `id` and `app`, and
   loses `base_session` (a base can't be resumed from a new folder; the next step starts fresh). Old
   shapes are converted once (D6): `.guide\state.json`'s `change`/`attached` go to `.map\state.json`,
   `ideas\looks` moves, unproposed bullets under `## Gemini's suggestions` in `ideas\inbox.md` move
   to `ideas\shelf.md` (D2), and the old cost titles get their `cost_key`. `state\inbox.json` goes to
   `ideas\inbox.json` with every key exactly as it was, and each entry gets `app`. `state\council.json`
   is dropped (it is empty; D1).
6. **Seed** each timeline from v1's files with v1's conversation logic (`runner\conversation.py`,
   reimplemented in `migrate\seed.py`). Old discussion files (`.guide\change-*.md`,
   `GUIDE-CHANGE.md`) become timeline entries here, so v2 never reads those files (D6).
7. **Write** `app.json` for each app and `projects\.gitignore`, then commit inside `ideas\` and
   `projects\`.
8. **Check facts** (9.4). If the facts differ, the target is left for inspection and the migration
   reports failure.

### 9.3 Going back

The migration only reads v1's folder, and nothing writes there afterwards. Going back means v1's folder as it was at the switch, with its tasks, hooks, shortcut and port
put back (9.5, step 100). What was made in v2 meanwhile stays in v2's folder. No program carries it into v1's layout: the user doesn't expect to use v1 again (2026-12-27).

### 9.4 Facts

`facts.py` reads either layout and returns the same structure of plain values:
- ideas (the user's lines in order, plus Gemini suggestions across `inbox.md`/`shelf.md`) and `inbox.json` links,
- proposals (stem, status, priority, origin, inbox line, project) and seen/decision records (`proposals.json`, `decisions.json`),
- apps (name, folder, privacy, kind),
- work (id, app, state, ticked steps, guide approved, design state and picks, form choice, final
  check, result, `rules.json`, `players.json`),
- maps (path and SHA-256 of the bytes),
- attachments (names, sizes/hashes and notes per idea, app and work; v2's read back to their idea
  through `attachments_from`),
- requests, results, audits (`units.json`, `audit_check.json`), and manuals (`MANUAL.html` hash, `manual_ask.json`),
- conversations (the count and texts of the user's own messages, the questions and answers),
- looks (pick.json contents), taste entries, attempts, `keep_going`, `hold`, settings,
- run totals (count, cost, and count per kind).

The test (E23) is `facts(v1) == facts(migrate(v1))`. It runs on a
fixture shaped like today's data covering every tricky case: (1) a finished built-here app with a
second piece of work on the same app (`watch-companion` + new look), (2) a registered project with
in-progress work and an `audit-setup-<x>` proposal, (3) an approved new-app item not yet in
`projects.toml`, (4) a waiting proposal with attachments in `ideas\`, (5) a strict-privacy project
with `never_read`/`extra_deny` and sparse copy, (6) `_claude` itself (`kind: "itself"`), (7)
`lab\<name>-requests\`, and (8) pre-12-16 shapes (`.guide\state.json` change/attached,
`ideas\looks\`, `.guide\change-*.md`/`GUIDE-CHANGE.md`, old cost titles, `state\council.json`,
`base_session`, unproposed `## Gemini's suggestions` in `inbox.md`, and CRLF `MAP.md`/`GUIDE.md`
whose SHA-256 hashes must survive byte for byte). By hand, `v2\checks\migrate_copy.py` runs the
same check on `v2-data\`. A second test opens every view model after the migration and checks that
each idea, app, plan, conversation and look in the facts appears on a page (V2-PROMPT 8).

### 9.5 Things outside the data root

| What | v1 | v2 |
|---|---|---|
| Activity hooks in `~/.claude/settings.json` | point at `runner\hooks\` | the switch points them at `v2\hooks\` with `--data <data root>` (or `THINKERER_DATA`/`v2\local.toml`), writing to v2's `state\` (the switch shows the change first; going back restores it) |
| Scheduled tasks | "Claude idle scheduler" and "(wake)" | "Idea thinkerer" and "Idea thinkerer (wake)"; v1's are disabled at the switch, not deleted |
| Desktop shortcut | "Idea thinkerer" (v1) | renamed "Idea thinkerer v1"; a new "Idea thinkerer" for v2 |
| Port | 8710 | 8711 while side by side, 8710 after the switch |
| Transcript folders | runs in `lab\` are skipped as activity by `transcript_folder(LAB) + "-"` (`C--Projects--claude-lab-` and Ubuntu's `-mnt-c-...`) | computed dynamically via `transcript_folder(data_root / "projects") + "-"` and its Ubuntu `/mnt/...` form (for `C:\Projects\thinkerer-data`, `C--Projects-thinkerer-data-projects-` and `-mnt-c-Projects-thinkerer-data-projects-`); while side by side v2 skips v1's prefix too |
| `~/.gemini/config/hooks.json` (Windows **and** Ubuntu) | the `idea-thinkerer-gate` entry | the same entry name on both Windows and Ubuntu, pointed at v2's hook at the switch |
| Base conversations | resumed from the lab folder's transcripts | dropped at the migration; the next step makes a new one |

If the code later moves from the worktree into `C:\Projects\_claude\` after the week, re-running the
switch/install script updates the hooks, scheduled tasks and shortcut to the new code folder while
`<data>` (`C:\Projects\thinkerer-data\`) stays put.

## 10. Side by side

For at least a day of real decisions before the switch (V2-PROMPT 6.7):
- A scheduled task, "Idea thinkerer v2 (shadow)", runs `python -m thinkerer shadow` every 15
  minutes, 2 minutes after v1's task. It reads v1's live folders read-only, stages v1's metadata
  files only (no `copies\`, no `work\*\app` or `repo`, no attachments, no strict data files) into an
  ephemeral temporary folder cleaned up on exit, and makes v2's decision as `--dry-run` would
  (skipping upkeep and git commands on copies). It starts no run and no probe, and writes only
  `v2-data\state\shadow\<date>.jsonl`.
- If v1's `state\lock.json` is held by a live v1 process when shadow runs (v1 already started a run
  at `:00`), shadow records `"v1_running"` and skips comparing against the in-flight pass so active
  v1 runs don't produce false unexpected differences.
- Each paired record compares v2's decision with v1's `state\last_decision.json` and the matching line of
  `logs\<date>\decisions.log` (by time). It records the action (run, probe, skip, warm), the task
  (kind, target, phase), the reasons, and v2's queue.
- **Expected differences** are classified by rule: a reply lane decision (v1 has none), Run now,
  a task v1 plans that v2 changed or dropped (council, Gemini's lines and suggestions going to the
  shelf, outline; D1, D2, D6), a notification check (E32), the other-family check
  instead of a same-family fallback (E19), the tries policy for proposals (E21), and the queue
  seen with the projects (finding 10). Everything else is **unexpected**.
- A page on v2's server, `/activity#shadow`, and `v2-data\SHADOW.md` list each day: how many
  passes, how many matched, each difference with both decisions side by side. The switch is offered
  only after a day with no unexpected difference (V2-PROMPT 8).

## 11. The phone block (§4.5)

`v2\blocks\phone-sync\` is a building block any app's plan can use. It is a template and prompt
text, not a service: each app builds its own phone side in its build steps.

**How it works.** Each device keeps a copy of every journal at home. Phone and computer meet in a folder both can reach (the
*meeting place*), where the journals are handed over: each device puts its own there, and reads everyone else's:

```
<meeting place>\<app>\
  devices\<device-id>.jsonl      one per device, only that device writes it
  snapshots\<device-id>.json     optional: a device's state at a sequence number, to start from (the reference writes none)
```

An event: `{"id": "<ULID>", "device": "<id>", "seq": 17, "at": "2026-12-18T09:14:03Z", "type":
"watched", "data": {...}}`.
- The id is unique.
- Applying an event is idempotent: each device keeps the set of ids it has applied.
- Events are applied in (`at`, `device`, `seq`, `id`) order. `at` never goes back: a new event's time is later than everything the
  device has written or heard, even when its clock is behind, so an answer always comes after what it answers.
- Device names are in lower case. The name is kept beside the home journals, so both are lost together, and a wiped device takes a new
  name. On the phone both are kept out of Android's own backup (`getNoBackupFilesDir()`).
- A device never writes over its own copy in the meeting place that it couldn't read or take in whole.
- A full journal: sync first, then take a new device name.
- Each app defines a reducer, `apply(state, event) -> state`, and what to do when two devices
  change the same thing. The default is that the last writer wins per field, and the app can do
  better.

The computer catches up when it wakes (`app-principles.md` item 3), and the phone works with no
connection at all.

**On its own** (E70, the user, 2026-12-25: "for some apps having a phone app that can work on its own is very
important"). A phone app does its job with the PC off, not only shows what it last heard. If something needs the PC (its
files, a heavy computation), the plan names it, and the phone keeps the request and shows it as waiting. The guide book
says both, and "works with the PC off" is a promise with an acceptance test: the phone's main tasks on the emulator, with
the meeting place out of reach.

**The meeting place** is the user's choice, per app, asked in the guide book:
- **Syncthing**: no account and no cloud, the folder syncs directly between the
  devices. Phone and PC have to be on at the same time for it. A phone nearly always is, so what it kept arrives soon
  after the laptop opens, unless Android has stopped the app in the background. The official Android app was
  discontinued; the maintained fork (Syncthing-Fork) is the one to install. Best for private data.
- **A cloud folder** the user already uses: it holds what was sent, so the two never have to be on together.

**What v2 ships:**
- `README.md`, the design above.
- `prompt.md`, the text a plan and its briefs include when an app uses the block.
- `reference\journal.py` and `reference\reducer.py`, a Python version that the computer side of a
  Python app can use as it is.
- `tests\` (two devices, duplicates, out-of-order files, a half-written last line, clock skew).
- `kotlin-notes.md`, what the Android side must do the same way (file names, ids, order).

Watch Companion's phone side is the first user. It comes as a request on its page after v2 runs,
and is not part of v2's build.

### 11.1 Answering from the phone (F2, E35)

The idea thinkerer uses the block itself, after the switch (PLAN G15):
- **The PC's side** (`flows\phone.py`). After each change to Needs you, it writes
  `<meeting place>\idea-thinkerer\needs.json`: each waiting stage with its question, its choices
  (the buttons the page would show) and small pictures for a look pick. Nothing else is written
  there: no proposal text beyond the question, and for a strict-privacy app only its name and stage
  kind (no question text, no pictures, no files — strict apps are answered on the PC only).
- **The phone's answers** are events in its journal (`devices\<device-id>.jsonl`, where `<device-id>`
  is checked as small letters/digits/`-`/`_` only, with a per-file size cap and half-written last lines
  ignored): `{"id": "<ULID>", "device": "<id>", "seq": 17, "at": "...", "type": "answer", "stage":
  <key or app/idea target for a message>, "action": <one of the stage's choices or "message">,
  "text": <optional>, "data": <optional: look ids, per-look notes, combine text>, "sig": <hex
  HMAC-SHA256 of the UTF-8 canonical JSON of the event without "sig" — sorted keys, no spaces,
  separators=(",", ":") — with the pairing key>}`. `flows.phone.sync(ctx)` polls the meeting place
  during every pass's free upkeep (including wake passes) and periodically while the web server runs.
  The PC verifies `sig` with `hmac.compare_digest`, applies each event `id` at most once through the
  same `web.actions` function and checks as the page's button, and refuses strict-app actions from
  the phone. An event with a bad signature, an unknown device, an already-applied `id`, a stage that
  is no longer waiting, or an action the stage doesn't offer is refused and logged. The page shows
  "Answered from your phone" in the timeline.
- **Pairing.** Settings → The phone generates a 256-bit random pairing key (`secrets.token_bytes(32)`)
  and shows it once as a code and QR picture. The phone app reads it once and keeps it; the PC keeps
  it in `state\phone\key` (never written to the meeting place and skipped by `copy-data`). "Unpair"
  deletes the key and clears the paired device record, so no phone events are accepted until paired
  again.
- **The phone app** is built by v2 like any app, through its own proposal, guide book and the look
  the user picks, using this block's prompt. Its cost is in its own guide book, not in PLAN.md.

### 11.2 With the laptop closed (E72)

The user, 2026-12-25: "I still don't want to be limited by whether my laptop is open or not". So the idea thinkerer's own
meeting place is one that holds things while the PC is off. An answer, a request, a message or a new idea sent from the
phone waits there. The first pass after the PC is on applies what waits, oldest first, each with the checks of 11.1. What
it did, and any reply, goes back the same way. The phone shows what the PC hasn't taken yet. The runs themselves still
need the PC: the phone is where things are asked and answered, not where they are built.

**Where they meet is the user's pick before G15's brief.** Two ways fit; neither has been tried yet:

| | A private GitHub repository | A cloud folder and a phone app of its own |
|---|---|---|
| On the phone | GitHub's own app, with its notifications: each waiting question is an issue, the user answers in a comment, and a new issue is a message or an idea | an Android app v2 builds, with its own guide book and look |
| Whose answer counts | only what the user's own login wrote (the PC posts from a machine account of its own, so the two logins differ) | the pairing key's signature (11.1) |
| Who holds the text | GitHub | the drive's company |
| What G15 builds | steps 102 and 104 | steps 102 to 105, then the app |

GitHub first is the recommendation: it is far less to build, and an app of its own can come later on the same rules.
Verified against GitHub's documentation:
- **Two logins.** GitHub sends no web or phone notification for what your own login wrote ("your own updates" is an
  email choice), and with one login the PC couldn't tell its own comments from the user's. So the PC posts from a
  **machine account**. GitHub's terms allow one free machine account beside a free personal one.
- **The machine account owns the private repository, and the user's account is its collaborator** (free, without a
  limit on collaborators). It can't be the other way round: a fine-grained token doesn't work for a repository where
  its account is only a collaborator, and a classic token reaches everything its account can. The token is the machine
  account's, for that one repository (`Issues: Read & write`, `Metadata: Read-only`), kept in `state\phone\` and renewed
  when it expires. (A GitHub App would separate the two as well, but its token needs RS256 signing, which Python's
  standard library doesn't have.)
- **What rings the phone.** GitHub's phone app pushes direct mentions and assignments, not every comment. So each
  waiting question mentions the user and is assigned to them. What needs no answer does neither.
- **Whose words count.** Only an issue or comment whose `user.id` is the user's own, saved when the phone is set up.
  Whether what GitHub's phone app writes carries `performed_via_github_app` isn't known, so that field decides nothing
  until the try below has shown it.
- **Edits.** What was applied is recorded by its GitHub `id` and never applied again. One that isn't applied yet counts
  as it reads when the PC takes it, so a typo fixed on the phone while the PC was off is kept. An edit after that changes
  nothing, and the PC says so in a comment.
- **Polling every 15 minutes:** authenticated REST API requests have a free primary rate limit of **5,000 requests/hour**
  (asking every 15 minutes is 4 polls/hour — under 0.3% of the limit — using repo-wide `GET /repos/{owner}/{repo}/issues?state=open`
  and `GET /repos/{owner}/{repo}/issues/comments?since=...&sort=created&direction=asc`, far below secondary burst limits).
  Sending `If-None-Match` with the saved `ETag` returns `304 Not Modified` when unchanged, which **does not count
  against the primary rate limit at all** (keep query parameters stable and honour `x-poll-interval` / `Retry-After`).

The brief first tries this end to end on a test repository: a mention rings the phone, a poll with nothing new gets
`304`, a comment written in the phone app is accepted, and one by another login or already applied is refused. The PC's
side stays Python's standard library only.

- A strict app sends its name and the kind of question only, as in 11.1, whichever way is picked.
- Claude's own storage was looked at (the user's idea). A page there can hold data and opens on a phone, but the PC could
  read it only through a Claude run, so every look would spend quota.

## 12. Tests

- **The real programs are checked apart from the tests** (RECIPE 19.1): `v2\checks\real_check.py` runs Claude, Gemini and
  Ubuntu for real on throwaway folders, after G4 and before the day side by side, and a tiny throwaway app is built
  from start to finish after G6b. The conductor starts them; no test does.
- **Every keep line has a test that names its ID** in the test's docstring (`"""Q014: ..."""`).
  `v2\tests\test_features.py` reads FEATURES.md and fails for any keep or change line (and any E or
  Z line that isn't marked "check script") that no test names. A drop line the user approved is
  ignored.
- Tests run headless, cost no quota and use only the standard library: `python -m unittest discover -s
  v2\tests`. Claude and agy are replaced by fake scripts that print a recorded stream (as v1's
  tests do), and Windows tasks and the browser are replaced by fakes behind small interfaces.
- `v2\web\tests\` run with `node --test` in Ubuntu on the fixtures (section 2).
- `test_sizes.py` fails any Python or TypeScript file over 1,500 lines.
- `test_clocks.py` fails any line of `v2\thinkerer\` that compares a file's `st_mtime` with anything but
  `time.time()` (or says why on the line): RECIPE 11, from the catch log.
- **Acceptance tests** of each step, written with its brief, are in `v2\tests\acceptance\test_stepNN.py`,
  with `MANIFEST.json` beside them (RECIPE 6.3). An unbuilt step's tests skip before importing; a gate test
  fails when a file and its sealed hash differ.
- `test_types.py` runs `mypy --strict` (`v2\mypy.ini`) over `v2\thinkerer\` (the user's choice of
  2026-12-18): every function is annotated, and a wrong field, type or missing `None` case fails before
  any test runs. mypy is a development tool only, installed for the user; the app needs nothing but
  the standard library. TypeScript gets the same from `tsc --strict` (section 2).
- `test_privacy.py` fails if a tracked file has a concrete `C:\Users\<name>` path (ignoring doc
  placeholders like `<name>`), an email address, or a name from an optional deny list kept outside
  the repository (`v2\local.toml`; the built-in checks still run when `local.toml` is absent).
- v1's tests are the behaviour reference. v2's tests are written new, from the FEATURES lines, and
  may reuse v1's fixtures and fakes where they fit.

## 13. Security and privacy

- **What leaves the PC:** only Claude Code and Antigravity runs, as in v1. The council script is
  gone (D1). The phone block syncs only through the user's own Syncthing or drive, never through v2. Once the user has
  paired a phone (G15), the questions that wait go to the meeting place the user picked (11.2), never a strict app's text.
  Notifications are local to Windows.
- **The meeting place is untrusted input** (11.1): the PC writes only the Needs-you snapshot there,
  and applies an event only with a valid signature, from a paired device, for a stage still waiting
  and an action it offers, through the same checks as a page action.
- **What v2 learns about the user** (5.14): v2 reads no chat. It collects one-line notes: those Claude Code already keeps on this PC, never opening a strict
  app's folder, and those the user pastes. None reaches a run before the user presses Keep, and all of them are on one page that the user can read,
  change and delete. Strict apps' use sums stay with their own runs only, and `flows.learn` drops ids that aren't slugs from use logs.
- **Take it back** (5.10) restores only files its own journal copied, all inside the data root, and
  never over a file changed since.
- **Runs:** v1's gate, deny rules, never-read lists, `extra_deny`, strict privacy (never to Gemini
  unless `allow_gemini = true`, and the copy check), the Ubuntu sandbox with its network rule,
  `IDLE_RUNNER=1` for agy, no questions, wrap-up and kill. **The user's data stays out of a strict app's
  runs:** its code folder is made without the files that a deny rule or a never-read list covers, and in no commit of it (`left_out`), and
  `flows.reads.guard` starts no run on a strict app while such a file lies in the run's folders. A file that a build itself made and committed is
  no data of the user's. It looks at what lies there now, not into git's history, nor into packages and caches (`.venv`, `node_modules`: `engine.patterns.PACKAGES`);
  a link made in Ubuntu, which every Python environment has, stops nothing. The user's own folders and the folder of all apps are never given to a run.
  For an app that isn't strict, the deny rules keep the tools from a covered file, and a command could still read it: accepted, as v2 guards the
  sensor data, the user's own files and lost work, and nothing far-fetched (the user, 2026-12-27; step 114's stash went with it). While building, the internet is the package
  hosts only by default (and, for Android, Google's Maven, Gradle's plugins and `localhost`). The Android emulator runs outside the sandbox with the PC's network, as in v1, so a build could
  reach other sites through it; closing that isn't worth its code (the conductor, 2026-12-26). The open internet
  is used only when the plan says why and the guide book asks (RECIPE 14.4, E58). Every run uses its own per-run gate file
  (never shared across concurrent lanes), and its writable globs come from its phase descriptor as
  absolute paths inside its work folder or app folder.
- **Pages:** section 8.4. Attachments copied by path refuse both the code root and the data root
  (and any parent holding either). Look HTML pages and raw attachments are never served as HTML. The
  server never runs a command a page names: the "Do it now" buttons start `thinkerer pass` with a
  kind and a target that are checked against the queue.
- **The repository is public:** nothing under the data root is ever in it; `v2-data\` and
  `v2\local.toml` are git-ignored (Step 01 adds `v2/local.toml` to `.gitignore`); every diff is
  scanned before a commit (V2-PROMPT 9).

## 14. Not in v2

- A local model as a third player (NEXT-PLAN 6.11): later (O3, agreed on 2026-12-17). The player
  interface (a runner, limits, a gate) is shaped so it can be added as one module.
- The idea thinkerer's self-update (NEXT-PLAN 7): later (O2, agreed on 2026-12-17).
- Search across ideas, apps and conversations (F4): later, when there are many more apps.
- Improving Mind palace: later, as a request once the user knows how.
- Watch Companion's phone side (a request on its page once v2 runs).

## Checked by Gemini 4 Neon (2026-12-17)
- `v2/local.toml` was called git-ignored but is not in `.gitignore` yet; noted Step 01 adds it before anything creates it.
- Added `PAUSE` and `STATUS.md` to `<data>\` in 3.2; clarified `projects.toml` is authoritative for `path` in 3.3 and fixed `flows.proposal.approve` to validate app names (including Windows reserved names) and copy-register-then-delete so crashes never lose files.
- Fixed concurrent main-lane and reply-lane collisions (3.5, 3.6, 5.1, 5.6, 13): per-run `gate-<run_id>.json` and `settings-<run_id>.json` (preventing gate overwrite), separate `state\current_reply.json`, file locks on `runs.json`/`usage.json`/`attempts.json`, stale `reply.lock` takeover (>20 min or dead PID), single-try reply failure handling, reply no-shell/never-read/prompt-injection rules, and locked path-scoped commits in `store.history.commit`.
- Added missing modules to section 4 (`store\attachments.py`, `engine\wsl.py`, `flows\costs.py`), added `reply` config keys to `config.py`, and specified how `v2\hooks\heartbeat.py` and `statusline.py` locate v2's external data root.
- Removed broken references in 5.1 (`cat of v1's trigger`), 5.3 (`the inventory's table`), and 9.4 (`the inventory's "careful" list`, replaced with the explicit fixture case list); preserved `X037` (`allow_gemini = true`) in 5.5 and `N008`/`S033` in section 7 urgency 1.
- Fixed Resume/Pause edge cases in 5.7 (`until: null` when no window is running, pinned on first active window; Pause and "Wait for the usual time" delete `run_now.json`), Windows toast protocol activation/XML escaping/re-notification in 5.9, and Take it back in 5.10 + section 6 (tracks created files and `after` hashes, strictly increasing `seq` IDs so undo doesn't renumber or clobber unrelated entries, reply runs don't block Take it back and undo removes linked replies).
- Closed a same-origin XSS/CSRF hole in 8.1/8.4: `GET /app/<name>/file/<path>` serves only pictures and non-image downloads (never raw look/attachment HTML, preserving S049/S050/S052), manuals stay on `/manual/...` under `MANUAL_CSP`, added `POST /api/attach/...` for uploads, and refused both code root and data root in path attachment copy (`X039`).
- Fixed migration and switch gaps in section 9: `copy-data` skips `agy-gate.json`, per-run gate/settings, `reply.lock`, `current_reply.json`, `state\phone\`; `migrate` supports `--from-copy`, checks `## Where it lives` (P034), merges app attachments into `projects\<app>\attachments\`, and migrates `## Gemini's suggestions` to `ideas\shelf.md`; expanded `facts.py` to cover attachments, requests, results, audits, rules, players, manuals, inbox links and decisions; fixed the wrong transcript prefix example (`C--Projects-thinkerer-data-projects-` computed dynamically) and added Ubuntu's `~/.gemini/config/hooks.json`.
- Replaced impossible in-memory migration in section 10 with a metadata-only temporary staging folder and handled the race when v1 holds `lock.json` at shadow time.
- Hardened section 11.1 (phone answers): specified canonical HMAC-SHA256 signing + `hmac.compare_digest`, added `data` for look picks, restricted strict-privacy apps to display-only notices answered on the PC, made Unpair delete the key, and specified `flows.phone.sync` polling.

## Checked by Claude Opus 5.5 (2026-12-17), reviewing Gemini's check
- Kept every change above except the ones below; each was checked against v1's code and FEATURES lines (X037 `allow_gemini`, S018 names, S049/S050/S052, `claude_run.transcript_folder`, the gate path passed as an argument).
- 9.2 step 4 merged each `lab\<slug>\attachments\` into the app's folder, renaming clashes: that breaks the names `CHANGE.md`, `.map\` and the agreed plan refer to (T022, T023) and the layout's `work\<id>\` "same files as v1", and can't be reversed. Now work attachments stay in their work folder; only an approved idea's originals (T014) merge into `projects\<app>\attachments\`, recorded in `app.json` `attachments_from` so 9.3 and 9.4 can map them back.
- 8.2 counted only `projects\<name>\attachments\` for the 📎, which would hide every work's files; it now counts both.
- 8.1 quoted a shortened `MANUAL_CSP` that drops `frame-ancestors`, `base-uri` and `sandbox`; it now says to copy v1's whole.
- 5.6 said strict apps "never go to Gemini", against 5.5 and X037 (`allow_gemini = true` opts in); it now points to 5.5.
- 8.4's refusal of a post with no Origin is stricter than v1 (v1 lets it through on the token alone). Kept: v2's pages post with `fetch`, which always sends Origin.

## Checked by Gemini 4 Neon (2026-12-17), reviewing 5e82f33
- Hardened E36 (Privacy and Gemini switches in 8.2): tightening clamps open internet to `packages` (X007/X022), clears `allow_gemini` and drops any saved `base_session` (X054); switching while a run is active on the app is refused (409); loosening requires server-verified `confirmed: true` + stale hash `h` (never via phone or Take it back); work rules forms still refuse loosening a strict project (X066); and for folderless apps `gemini_allowed` checks `rules.json` and "Put it in a new folder" carries `privacy` and `allow_gemini` into `projects.toml` (and turning Strict off clears any work `rules.json` strict override).

## Checked by Claude Opus 5.5 (2026-12-17), reviewing Gemini's check of 5e82f33
- Nothing to change. The E36 hardening matches X006, X007, X022, X029, X033, X054 and X066, and the steps add up to 670%.

## Checked by Gemini Neon (2026-12-25)
- Updated the intro's recipe E-line range from `E39–E60` to `E39–E64 and E67–E70`, and added `past_pace` (E66) to 3.5's `runs.json` entry row.
- Updated 5.4 and 5.11 to carry all of recipe 1.2 (section 18) and 1.3 (section 19): added 18.4a–b workflow summary in 5.4, 18.4c/i brief-fix resealing and same-round rule, 18.4e expected-skips check, 18.2 user step-ins and table/model judgements in `process.json`, 18.1 immediate high-weight proposals written by a check/summary (never the runner) and checked by the other family, 19.2 non-failing report check + building-family strong-model safety-doubt settlement reviewed by the group check, and 19.3 checks + cumulative measurable re-estimation in 5.4 Cost.
- Fixed 5.6 (E66): removed the non-existent `usage` measured-rate reference in favour of `replies.window_per_week_percent` (default 7.5), pinned "this week" to the current 7-day quota window (`seven_day.resets_at - WEEK`) using `past_pace: true` on reply records, floored each reply at `max(measured_delta, costs.reply)` so whole-percent `0%` deltas cannot bypass the 1% cap, and required headroom (`used + costs.reply <= budget`) before starting.
- Fixed 5.6 (E65, `Outcome: answer` races): added a short-lived pending-reply guard written inside the web action's `journal` lock so the main pass does not pick up a plain question while its reply is starting or running (`current_reply.json`); specified reverting only the queued files before clearing `current_reply.json` via a journal helper that keeps the timeline entries and ignores its own live reply; handled journal refusal from both a started run and a concurrent second user message without overwriting or failing settle; and updated the contradicting "changes no file except..." sentence.
- Checked and corrected 11.2 against GitHub's official documentation: confirmed GitHub sends no web/mobile push notifications for your own posts (email-only) and that using the owner's login would also fail to separate PC comments from user comments, so specified a dedicated free machine account (permitted by GitHub ToS, pure stdlib with fine-grained repo-scoped PAT, vs a GitHub App needing non-stdlib RS256 JWT); distinguished idempotent `comment.id` deduplication from dropping unapplied phone typo edits (`updated_at != created_at`); and verified polling every 15 minutes against GitHub's 5,000 req/hr authenticated limit and free `ETag`/`If-None-Match` `304 Not Modified` responses.

## Checked by Claude Opus 5.6 (2026-12-25), reviewing Gemini's check in d65e92c
- Kept, except as follows. 5.6: the pending-reply guard ran out after 30 seconds while a reply may wait 10 minutes for the lane, so the reply's process now holds it; a question that was answered while a later message was queued stayed queued for good, so it is taken out with that message.
- 11.2: GitHub's page on personal access tokens lists "repositories where the user is an outside or repository collaborator" among what fine-grained tokens can't do, so the machine account owns the repository instead. Its page on notifications lists mentions and assignments among what the phone app pushes, and not plain comments, so questions mention and assign the user. `performed_via_github_app is None` is out until tried, since it could refuse the user's own answers. Edited comments: one rule instead of two choices.

## Checked by Gemini Neon (2026-12-25), reviewing 4eca2d5
- Added `<data>\trials\<id>\` to 3.2 (Layout) and `projects\<name>\audit_cascade.json` and `projects\<name>\routine.json` to 3.5 so builders know where multi-pass audit cascades, trial builds and app-only trial routines live.
- Fixed 5.12 against 4.5 (pure view models), 5.1 (forced pass runs one task), X048 and data-rule safety: kept page-open checks read-only (`git --no-optional-locks status --porcelain` with a timeout; copy mutations stay in pass upkeep); persisted upward audit-cascade state in `audit_cascade.json` and specified heading-absence fallback; ensured data-rule and `.mat`/`.gcf` files are never opened, never copied into *any* app's copy (not only strict) and never trigger audit refreshes; skipped secrets (X048) and symlinks/junctions (never followed); and defined plain-folder deletions, both-sides conflicts and real-clock quiet window (`time.time()`).
- Hardened 5.13 against RECIPE 20.3 and closed builder ambiguities: enforced an explicit safe-settings allowlist and mechanical 20.3 refusal in `flows.trials`; isolated `v2\trials\<name>\` hidden tests from all builder folders/`add_dirs` and ran them post-build with internet off; clarified test-app phases (from copied fixed promises, no user approval stops); specified Mad Scientist's small-request vs large-build split, Needs-you pick stage (SPEC 7), other-family check of proposed new ways, `routine.json` storage, 409/no-phone/Strict-off rules, and non-blocking normal requests when `[trials] share` is spent.
- Aligned 8.2 with 5.13: added Mad Scientist (non-strict apps only) to the About tab table and added turning `mad_scientist` off (and stopping open trials) when Strict is turned on.

## Checked by Gemini Neon (2026-12-26), reviewing a17914d
- Closed privacy leaks in 5.14 and 13: excluded strict apps' use sums from `guess`/`pretend`/`propose` and `learn`; passed filtered chat excerpts to `learn` via a size-capped temp file outside `<data>` deleted in `finally:` (never pasted into the prompt or copied into `<data>\logs\`); ran `learn` with no shell and Python-validated merge into `## What your chats show` (never overwriting `about-me.md` directly); widened chat exclusions to resolved Windows + WSL `/mnt/...` strict paths, all subfolders, copies, work folders, `[learn] never` subfolders, Gemini multi/unattributed workspaces, secrets/paths/emails, `.mat`/`.gcf` and messages naming strict apps; noted transparently that filtered Gemini excerpts go to Anthropic when `[learn] chats` is on; added `state\learn.json` (hashed chat IDs, normalized deleted-point fingerprints) and `state\stash\` to 3.5 and 9.1 (`copy-data` skip list); added ASCII slug validation and byte/symlink guards in `flows.learn` over `use.jsonl` (with app-specific canary acceptance tests and CLI/library scope); and pinned the final-check pretend user to Ubuntu's sandbox with internet off on the work copy / 3.2 made-up sample (staying on Claude for strict apps).
- Fixed contradictions and missing cases in 3.2, 3.3, 3.5, 4.1, 4.4, 5.3, 5.11, 5.14, 7, 8.1, 8.2 and 9.3: replaced non-existent `taste.md` reference; added `ideas\wishes\<key>\` PNG drawings storage, `GET /idea/<key>/file/<path>` (PNG/download only, never raw HTML), and `suggestions` field in `wishes\<key>.json` seeded into `projects\<name>\suggestions.json` at `approve`; scoped `wishes` to new-app ideas with one-turn no-tool guesses, single-run lightweight grey sketches (≤3 visual points), fixed closed question kinds, 3.3 points always first/never auto-decided past 7, `"You decide"` neither hit nor miss, and guide tags covering plan-added/no-guess promises; added reply-lane limits and `settle` extraction to Play it in words; placed the final-check pretend-user runner in `wishes.py` (keeping `build.py` under 1,500 lines) and fed its findings into `final_fix`/`fix_check`; aligned 5.11's 20.5 throwaway runner (skip Look groups, 0-token post-check re-run, bounded retries); added E87 (urgency 2) and 5.13 pick (urgency 4) to section 7; added E79 filter and E84 suggestions to 8.2 (non-blocking at group end, Yes → change mid-build or request after); and updated 4.1 (`config.py`), 5.3 (band 7) and 9.3 (`unmigrate`).

## Reviewed by Claude (2026-12-26), Gemini's check of a17914d
- Kept, with four corrections. 5.14: `learn`'s excerpt would have reached `<data>\logs\` after all, since the engine logs every line of a run's
  stream (`claude.py`, `Stream.line`), tool results included; its run is now private, and what a killed run leaves is cleaned up. The use log's test
  checks the fields instead of looking for the length. The pretend user looks at every finished build. 13: a stashed file is renamed, never
  copied, and one that can't go back is reported.
- Gemini's two questions about learning from chats: the user answered both the same day (`steps\G4-check.md`). No chat is read any more, so the filtered
  excerpt and the private run named above and in Gemini's check are gone from 5.14 and 13; the points wait for Keep.

## Changed with G5's brief (2026-12-26), for Gemini to check with it
- 3.3: `approving` is cleared last (it was cleared before the originals were removed, so a crash between the two left them for good); the idea's
  timeline stays; the code folder is made just before the work's first run.
- 3.5, 4.4, 8.2: an app's own rules have a file, `projects\<name>\rules.json`. The switches of an app without a folder stood in its current work's
  `rules.json`, so its next piece of work would have started without them. Rules in the user's own words are kept there too (5.6's "always write
  tests in pytest" had no place).
- 8.2: making an app stricter never waits for a run that is going, and stops it. Only loosening is refused meanwhile. Turning Strict on turns `gemini_checks` off too.
- 5.14: the drawings of open points come with step 53 and the pretend user's final check with step 124, where what they need is built.
- 3.3, 3.5, 5.4, 8.2 (G5's group check, 2026-12-26): `state\approval.json` for an approval that a power cut stops; a no for every run ends the pass;
  strict stops the runs on all of the app's work.
- 3.5, 9.1 (Gemini's check, 2026-12-26): aligned `wishes\<key>.json` and `suggestions.json` field lists with G5's brief and acceptance tests, split `state\learn_seen.json` (also skipped by `copy-data`) from `state\learn.json`, and added `state\shelf.json` for `taken_off` fingerprints so background writes don't break Take it back.
- 3.3, 3.5, 4.2 to 4.4, 5.5, 13 (G6's brief, 2026-12-26): the files of a build are one flow and what stands beside it, each small enough to be read whole; whether the other family may check a new strict app is asked in its guide book; work that names a strict app stays on Claude; an approval that was cut short is tried again until it can be finished.
