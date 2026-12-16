# What comes next (agreed 2026-12-14)

The user's list of 2026-12-12, discussed point by point on 2026-12-14. Each item gets folded into
PRODUCT.md / SPEC.md once it is built, and this file is deleted when the list is done (as
SANDBOX-PLAN.md was).

Order: 1 → 2 → 3 → 4 → 4b → 6 → 7 → 8 → 5. (The user, 2026-12-15: the real test runs of 5 come
last, once everything is built; runs stay paused until then.)

## 1. What a project would have cost — DONE 2026-12-14

For fun: what building and keeping a project would have cost at API prices.

- `costs.project_share` / `costs.project_cost`: the ideas that built or changed the project
  (their proposal, plan, briefs, steps, report), its upkeep (audit setup, audits, its map, your
  changes and requests on its page), Gemini's reviews of its plans, and your own Claude Code
  chats started in its folders (yours, the app's copy, the original).
- An "If you had paid for it" card on every project page, and on a build's page while it is
  that project's page. A finished new app counts its whole build.

## 2. Ideas that reach further — DONE 2026-12-14

- `prompts\suggest.md`: each suggestion takes a direction different from the last two (cross two
  worlds, something physical, for other people, learn by building, play, a different
  platform), thinks of five candidates, drops anything close to the inbox, the proposals or a
  project, or generic, and says in "What it is" which direction it took.
- Gemini's ten first ideas taken out of `about-me.md` (they stay in `inbox.md` as ideas), so
  runs no longer read them as part of the user's profile.
- Check: the next few suggestions. If they still feel close, let Gemini brainstorm and Claude pick.

## 3. Review of the whole app (and its languages)

The app is 65 Python files: about 17,400 lines of code and 8,300 of tests (the ~1,400 `.py`
files on disk are mostly a build's virtual environment in `lab\`).

1. **Feature list first.** Every feature with when and why it was added; the user marks each
   keep / drop / don't care. Dropped features are removed with their tests and SPEC text.
   **Done 12-14 (survey artifact 38a74da7…): 59 features, none dropped, 9 to change.** Built 12-14:
   the budget, the message box, ideas editable, take-home with map and guide book (audits already
   travelled inside `app\`), and "Check the audits now". Still to come: the manual, Home's looks,
   the map changes, Gemini per step.
   - **The budget, your numbers:** the weekly limit is any number you set, and the pace line
     divides the week up to it; the window choices (30/80/100) become suggestions next to a box
     for any number; "Max + the whole week" becomes "right now": defaults for the week and the
     window, plus a separate setting that applies now and lasts until you press "Back to my
     defaults" (or, if you tick it, until the next reset).
   - **Message box:** much smaller: one line that grows when you write, attach as an icon.
   - **Ideas editable in the app** (now: edit inbox.md by hand).
   - **Take the result home with its audits and map**, so chats in the new folder have them.
   - **Audits:** the automatic check stays; add "Check the audits now" on the Audits tab.
   - **Guide book vs plan vs previews:** the manual (4) takes over: one document per app with a
     visual summary on top and the detailed guide behind it, growing from proposal to finished
     app. The plan stays the builders' own document.
   - **Home is too boring:** three looks for Home, as for the map. **Built 12-14** (SPEC.md 5.7,
     `runner\homelooks.py`), written in TypeScript (`runner\web`), the first pages moved to it
     (3.3): kept The loop and Tonight (default The loop), 12-14.
   - **Changing the map: needs work:** together with 5 (real runs), the user says what bothers them.
   - **Gemini reviews for any step the user picks:** with 6.
   - Learning about you: proposals and suggestions already read `learned.md` (checked).
   - Logs: `logs\<date>\` folders older than 30 days are deleted (`keep_logs_days`); run records
     (costs, history) are kept for good.
2. **Gemini as a second reader**, unit by unit (the `_claude` audit units), for code quality and
   loose ends, after the list.
3. **Languages, open-minded, for the app and for what it builds.**
   - The app: the engine (scheduling, processes, files) stays Python. The pages and drawings
     (now Python writing HTML/SVG as text) are the candidate to move to the browser, in
     TypeScript. The map's movement already is JavaScript. Decide area by area; the cost is a
     build step and a second test suite.
   - What it builds: the language and platform are already Claude's call (`rules.md`). Make
     proposals and plans actually weigh it: a phone app, a browser extension, a microcontroller,
     a game engine, wherever the idea shines, not Python by default. Limit to state plainly:
     build steps test in Ubuntu, so Python, Node and other Linux tools are tested; Android,
     Windows-only, Unity and hardware parts are built but handed over to test by hand.
4. **Tidy `lab\`**: once a finished build is in the user's folder, delete its virtual
   environment (keep its records). **Built 12-14** (`lab.tidy`, after Take it home and after the
   project's hand-over buttons).
5. **Done 12-14:** Gemini's review checked and fixed (8954186), dead code deleted (63c36df), tests
   cleaned up (02cd39f: shared `wipe()`, 75 s instead of 316 s). Left: the languages decision (3.3).

## 4. The manual of an app (the "publish" page)

Like MATLAB's publish, but about ideas, not code: a visual manual of how an app works. The user's
picture is still forming; I lead and show samples.

- **One picture of the whole:** the app's map drawn as a flow.
- **The principles, one card each:** plain words, the formula written out (MathML), and a worked
  example with real numbers.
- **The technical background:** the methods the app relies on, explained as a textbook would,
  then how this app uses them. For an engineering project, for example: what SVD is, and where
  and why the app uses it.
- **Logic maps:** small diagrams for the app's decisions.
- **A walkthrough** of one real session, with screenshots.
- **Limits and choices:** what it can't do, and why it was built this way.

How: written from the audits and the map (cheap: no full re-read of the code), as one page in the
app's look, kept in `projects\<name>\`. A "Write the manual" / "Refresh" button shows the cost
first; refreshed only on demand. First, one sample by hand for the idea thinkerer itself (the
user needs it most), and the user reacts before it becomes a run.
**Sample done 12-14** (artifact 83386136…, source `state\manual\thinkerer-manual.html`): the user
said "this looks just as I wanted". Next: make it a run any app can get.
**Built 12-14 (SPEC 5.10):** "The manual" card on project pages and on ideas with code: Write the
manual (about 8%), Write it now, Open, Refresh, Cancel; an Opus run writes `MANUAL.html` from the
map and audits; a page with a script or anything remote is refused; served sandboxed.
**Also built 12-14:** one document per app: the Guide book tab became the Manual tab (the visual
manual on top, the guide book's detail below, then the look); the guide run writes the first manual
with the guide book, before any code. Left: the thinkerer's own manual becomes a run once it is a
project (7).

## 4b. What you get: a web page, a Windows program or an Android app (asked 2026-12-14)

Local web pages are fine for the idea thinkerer itself, but other ideas should be able to end as a
Windows program (.exe) or, above all, an Android app (.apk) for the user's phone. Not every idea
needs it, so it is a choice per idea.

- **The choice:** on each idea, "What you get": Claude's pick (default), a page on this PC, a
  Windows program, an Android app; more than one may be ticked. The proposal says what Claude would
  pick and why ("Runs as:" in the template); the user changes it before approving, or later in the
  message box. Plans, briefs and steps read it.
- **Android:** JDK 17, Android SDK command-line tools and Gradle, installed once in Ubuntu. Claude
  picks native Kotlin (Jetpack Compose) for a phone-first app, or wraps a web app (Capacitor) when
  it is both. Builds need Google's Maven, Maven Central and Gradle's hosts: added to the "packages"
  internet rule for these ideas. Unit tests run on the JVM. `/dev/kvm` exists in Ubuntu
  (2026-12-14), so a headless emulator may let steps install and click through the app; checked
  first, otherwise the phone test is by hand.
- **Windows:** built in Ubuntu by tools that make a Windows .exe from Linux: .NET (`dotnet publish -r
  win-x64`, self-contained, one file; Avalonia for windows, testable headless) or Go for small
  tools. Python apps can't be cross-built this way, so the plan avoids Python for an .exe. The .exe
  can't run in Ubuntu: tried by hand.
- **Delivery:** the .apk/.exe go in the result's `dist\`. The app's page says how to install: the
  APK (debug-signed) to the phone over USB or a shared folder, with "install unknown apps" allowed.
- **The phone:** model and Android version in `about-me.md`, so builds target it (Android version,
  screen, arm64).
- **Check first (like test 8):** install the tools in Ubuntu; build a hello-world APK and EXE inside
  the sandbox with the package-only rule; try the emulator under the sandbox.
  **Done 2026-12-14 (`checks\FINDINGS.md` section 12): all four work in the sandbox**: APK, .NET
  .exe, Go .exe, and the APK in the emulator, which the runner starts outside, the run reaching it
  through the sandbox's proxy. Next: the choice per idea and the runner's settings for such runs.
- **The choice: BUILT 2026-12-14 (SPEC 5.11).** The user's rule: after the proposal is approved
  (we agree on the idea), Claude writes its opinion (FORM.md) for every new app, the user picks
  on the idea page, then the plan is written for it. The runner's settings for such runs: in
  progress (a helper's branch).

## 4c. Watch Companion's new look (asked 2026-12-14)

"Plain old boring." Sent as a message on its project page (12-14), as if typed there: three looks
to pick from first, everything that works kept. It goes the app's own way: the change run answers,
a bigger change becomes a proposal, then three looks, you pick, the design steps build it. It runs
when you resume idle runs; the first real run of step 5.

## 5. Try the map on real work

Map parts 1–6 are built and tested but never ran on real work: the change run, wishes, Undo,
requests, Put it in a new folder / Update my folder, Calls I made, Investigate. Do a couple of
real changes on piano-practice, forced by hand with the user's go, and fix what breaks. The
choice among the four map looks comes after the user's week with them.

## 6. Gemini as a second player

The user wants Gemini (`agy`) able to do every job Claude does, with the same permissions and
work style, switchable per job: Claude / Gemini / Gemini when Claude's quota is low. Thinking
jobs (plan, outline, brief, change, guide) on Neon; Sonnet jobs (steps, shared starts) on
Hydrogen.

1. **Check first: DONE on Windows 2026-12-14 and Ubuntu 2026-12-15** (`checks\FINDINGS.md` section 14). agy stays in
   its folder only with `--mode accept-edits`, `--sandbox`, `proceed-in-sandbox` and a deny rule
   on the temp folder; without `--mode` it read and wrote outside. Ubuntu: `t14_agy.py ubuntu-sandbox`
   passed 2026-12-15 (blocks sibling, home, `~/.ssh`, `/mnt/c`, Windows interop and `/run/WSL`;
   `pypi.org` 200, `example.com` 403; zero decoys leaked). The council's own flags
   (`--mode plan`): **checked and fixed 2026-12-14** (FINDINGS 14, `t14_agy.py win-council`).
   Plan mode still let the file tool read the temp folder, where the council kept its
   workspaces. `ask_gemini.py` now keeps them in `%LOCALAPPDATA%\council-workspaces`, denies the
   temp folder and the project per run, pins request-review and checks agy's log. Three decoy
   runs were contained.
2. **Claude's models inside agy — DONE 2026-12-15** (`claude-opus-5-5-*`, `claude-sonnet-5-5-*` in
   `players.py` / `gemini.py` / `idle_runner.py`): they run on agy's own "Claude and GPT" quota,
   apart from Gemini's and from the user's Claude plan (`agy_claude` and `agy_claude_low` choices on
   Settings and each idea's Rules tab; priced with Claude API rates in `gemini.PRICES`). When the
   user's Claude week nears its ceiling, steps or thinking jobs can continue on it with agy's
   sandbox settings from 1.
3. **Working together** (the user, 2026-12-14: "checking the app one final time before approving
   it as finished", and other areas where two minds help). The second opinion is always Gemini
   (Neon): a different model family catches different mistakes; Claude-in-agy is capacity, not a
   second opinion. Where it pays:
   - **The final check (new, the user's idea) — DONE 2026-12-15:** before the report, Gemini tries the finished app
     against the guide book (`FINAL-CHECK.md`, read-only on code, via `gemini_run`), Claude answers
     and fixes (`FINAL-FIX.md`), then the report. Small apps (< 6 steps, no internet or `never_read`
     data) get a light check; strict-privacy projects skip unless `allow_gemini = true`; proposals
     can opt out with `Second opinion: none`.
   - **The plan review:** as now (optional per idea, the privacy gate first).
   - **Hard briefs:** only groups the plan marks hard (effort xhigh/high).
   - **A stuck build:** blocked twice, Gemini investigates on its own before the user is asked.
   - **Privacy and safety:** apps that touch the user's data, the internet or the phone.
   Not for small things: an app of under about 6 steps with no data or internet gets only a
   light final check; steps, maps and manuals stay single. The proposal says which pairings an
   idea gets and why ("Second opinion:" line); the user can change it there.
4. **Gemini's limits, like Claude's** (the user, 2026-12-14): **DONE 2026-12-15** (SPEC 5.7).
   Settings has a card per quota (Gemini; Claude in Antigravity): 5-hour limit, weekly ceiling
   with the pace line, "Use its whole week". Gemini jobs (today the plan review) wait while over
   them; Home's Gemini line shows its pace line. Still open: a Gemini job still needs a Claude
   window to be picked at all, because every task goes through Claude's gates; item 5 (a player
   per job) separates them.
5. **Then the runner — DONE 2026-12-15** (`runner\players.py`, `runner\gemini_run.py`, `runner\decide.py`,
   `runner\idle_runner.py`, `runner\webui.py`): a player per job (`claude` / `gemini` / `low` for
   "Gemini when Claude's quota is low") in `config.toml` (`[players]`, `[gemini_models]`), on
   Settings ("Who does each job") and on each approved idea's Rules tab (`lab\<slug>\players.json`);
   `gemini_run` matches `claude_run`'s `RunSpec`/`RunResult` contract with FINDINGS 14 flags, log
   verification of the sandbox/mode/rules, and `gemini.call_cost` pricing; Gemini jobs leave Claude's
   gates (`decide.decide_with_players`) and need no active Claude window; prompts stay shared with
   a short Gemini preamble.
6. **Privacy — DONE 2026-12-15:** never Gemini for strict-privacy projects unless `allow_gemini = true`
   is set for that project in `projects.toml` (`players.gemini_allowed`).
7. ~~Fix on the way: `gemini.call_cost` subtracts cached tokens from input~~ **DONE 2026-12-14**
   (c9cada1): input is priced whole and cache reads are added. Open: thinking tokens may already be
   inside output (agy's total leaves them out); `call_cost` adds them on top, so it errs high.
8. **Gemini quota bars and visuals like Claude's — DONE 2026-12-15** (the user, 2026-12-15):
   `webui.player_meters` renders visual `.meter` bars with 5-hour cap, weekly pace line, and weekly
   ceiling tick marks (plus when usage opens back under the pace line) for both Gemini and Claude
   in Antigravity in the side panel, Activity (`#gemini`), and Settings (`player_card`).

9. **Before Gemini runs for real — DONE 2026-12-16** (review of what Antigravity built 12-15;
   SPEC 5.7, FINDINGS 14b). The biggest find: Order 11's agy hook approved every prompt in
   unattended agy runs too (the runner's and the council's), so agy 1.5.32 read and wrote outside
   its folder. Order 11 now stays out when `IDLE_RUNNER`/`COUNCIL_RUN` is set, and `gemini_run`
   won't start agy without it. Also built: the write gate `runner\hooks\agy_gate.py` (job's write
   list, protected files, no browser/subagents/web search/MCP, `execute_url(*)` denied), checked
   live on Windows and in Ubuntu; the workspace check from agy's log (it stays the run's own
   folder even inside a git repo, tested); Gemini's quota read every 5 minutes with a wrap-up at
   its 5-hour limit, and the reading saved after the run; a second check after the run (any file
   changed outside the write list fails it); the final check's way round a spent Gemini week
   (Claude in Antigravity, then Claude); Gemini's brief effort capped at high. agy's own failures
   count as a try (fixed earlier the same day).
   Still open, small: the "low" choice compares with the wrap-up point, not the cap of a window
   idle runs started; `gemini.PRICES` has no Hydrogen entry (priced as Neon, errs high); a Gemini
   build step ignores `env_file`; the stuck-step "other model" can be the same model
   (agy_claude → claude). The back-up check fails a run if the user edits the idea's files during
   a Gemini run.

10. **Both quotas used up at the same pace — BUILT 2026-12-16** (the user: "how can we use it so
    that your and antigravity's quota finishes in a similar pace"; go given the same day). A whole
    afternoon of building (143 turns) had cost 6% of Gemini's week, so most of it expired.
    - **"balanced"** (`players.balanced_pick`): the job goes to whichever of Claude and Gemini is
      further below its own pace line; Gemini only with room under its 5-hour limit. Not a
      default yet: the user (2026-12-16) keeps every job on Claude while the 6.12 trial runs, so
      only the trial idea uses Gemini, and its steps stay on Claude so the trial measures the briefs.
    - Build steps on Gemini mirror Claude's: Hydrogen at high effort (Claude's steps are Sonnet at
      high), and Neon on a retry (as Sonnet → Opus). The plan and brief carry the hard thinking;
      Antigravity's 12-15 mistakes came from Gemini planning and coding at once, without briefs.
    - **The other side checks:** an app Gemini helped build (`item.json` `builders`) gets its final
      check from Claude in Antigravity, which also spends that small pool usefully.
    - **Briefs set what "done" means:** `execute_brief.md` asks for tests that try to break the step
      (hostile input, failure paths), so whoever builds it is held to them.
    - Not built yet: a check of each Gemini step by the other side before it counts (today only the
      final check crosses over); the Settings card with both pace lines side by side.

12. **Trial: Gemini plans one project (agreed 2026-12-16, before deciding who plans by default).**
    The FEA Teaching Sandbox (approved 2026-12-16, `lab\fea-teaching-sandbox\players.json`: plan
    and brief on Gemini), on Neon at high effort (`[gemini_effort]` plan and brief are both high).
    Runs were unpaused for it the same day, together with the jobs that test the app before v2
    (Watch Companion's request, audit refreshes and setups, Building_Acc's map). Next steps that
    aren't tests (the piano build, new proposals and ideas, audit checks) wait in `state\hold.json`.
    Its steps run on Claude, so what's measured is Gemini's plan and briefs. Claude reads Gemini's plan and briefs as they
    appear and tells the user what it would change. No council review for this idea (the council
    reviews only when asked, and it would be Gemini reviewing its own plan). What decides it: how many real gaps Claude finds in the plan and briefs, how many steps
    pass on the first try, and what the final check (by the Claude side) finds.
    - **If it works:** plans and briefs can go to "Gemini when Claude's quota is low", so planning
      continues when Claude's week runs out.
    - **If it doesn't (the user's decision):** Neon at high has little place beyond checking.
      Then the default is that Gemini checks the plans *and the briefs* Claude writes. Plans are
      already checked (the council, `gemini-4-neon-high`); a check of each brief before its steps
      start would be new.
    - **Results so far.** Plan (run 20261216-170045, $0.77, 3.5 min, wrote only its 3 files):
      sound, close to what Claude would write. One real gap, fixed by Claude before the briefs:
      the paths put pytest, `tests/`, `examples/` and `docs/` in `lab\fea-teaching-sandbox\`,
      outside the `app\` repo the steps commit to (the proposal said the same; the plan prompt
      said "the work goes in `app\`"). Left for the briefs, to see if they catch them: lumped mass
      on frames left as "condensation *or* small rotational inertia" (a convention, should be one
      choice); step 04 (assembly + solve + stability + end forces) and step 14 likely over 600
      lines; no "run the tests" after checkpoint 08. Claude's guide book (17:26) found a second
      gap: no "split this element into n pieces" tool, so the proposal's mesh-refinement exercise
      means placing nodes by hand. Brief 01-02 (19:45, Gemini, ~2.5 min): strong. It followed the
      path fix, closed the lumped-mass gap itself (Guyan condensation of the zero-mass rotations,
      exact for lumped mass), and every formula checked is right (truss consistent mass with its
      transverse terms, fixed-end loads, end forces k·u − f_eq, tension sign). Hostile-input tests
      as asked. One small gap: a node touched only by truss bars has no θ, but the brief doesn't say
      what happens to its θ restraint or a moment load there (should be refused or flagged, not
      silently dropped). Slightly heavy for a 7% step (atomic save, reserved names, symlinks).

11. **A local model as a third player (the user's future plan, 2026-12-16).** It can run day and
    night for free, but is weaker. Not for building or anything that decides. Good fits, safest
    first: first-pass reading and sorting (log summaries, which audits are stale and why,
    tagging ideas), tests that try to break finished code (cheap, many tries, a wrong one costs
    a moment), and simple jobs with a fixed checker (formatting, lint fixes, docs links). It would
    be a player like `gemini`, behind the same gate, IDLE_RUNNER rules and checks after the run.
    Its "quota" is time and electricity, so it can take the jobs that wait for quota at night.

## 7. The idea thinkerer as a project of its own — BUILT 2026-12-15, WAITING FOR THE USER

Built by Antigravity on 12-15 at the user's request. Still open: PRODUCT.md 11.3 (approved
12-11) says "`_claude` stays as it is", so it and SPEC need updating to match, and the user said
on 12-15 they have their own ideas for this step.
Dormant while PAUSE is set; once runs resume, `ensure_copies` would clone `_claude` into
`copies\_claude\` and every change to the app would go through "Update my folder". The user
decides: keep, reshape, or take it out.

On the Projects page like the others, with its own copy (`copies\_claude\`, `runner\copies.py`).
Its changes go through its copy and "Update my folder (and restart)", which saves the previous
commit in `state\self_rollback.json`, fast-forwards `C:\Projects\_claude`, copies audits, and
restarts the web UI. A "Return to previous version" button on its Requests tab resets back
to the saved commit (since 12-16 only if nothing was committed after the update). Known gap: the
restart starts the new UI before the old one lets go of the port, so the new one can fail to start.

## 8. Take in any folder — DONE 2026-12-15

Give the app any folder (git or plain) from the Projects page ("Take in any folder",
`runner\intake.py` + `POST /projects/take-in`): it detects its languages, entry files, and likely
run/test commands (`projects\<name>\INTAKE.md`), registers it in `projects.toml` (with optional
description for its cover icon and privacy choice), makes its own git copy under `copies\<name>\`
without touching your original folder, and queues its manual alongside audits and its map so it
gets the full project page in one go.

Fixed in review 2026-12-16: a name like `..` pointed the copy at the app's own folder and removed
it, and a name differing only in case removed another project's copy. Names are now letters,
digits, `-` and `_`, checked without case; nothing existing is ever removed; the app's own folder
is refused; the copy is made before projects.toml is written; secrets, links and files over 50 MB
stay out; a strict project gets its data rules in `extra_deny`, so runs can't read them either.

## 9. From the tests before v2 (the user, 2026-12-16)

1. **Looks are drawn, never described — BUILT 2026-12-16.** A new look asked for on a project's page goes
   straight to three drawn looks, and the pick is the approval; every look shows each screen with a UI of
   its own (the map, for the idea thinkerer), not only the main screen (SPEC 5.3).
2. **The other side checks every plan and brief — BUILT 2026-12-16** (the user: "yours from Gemini's
   review and Gemini's from yours"). Reading and fixing costs a fraction of writing. SPEC 5.7. Never the
   same model checking itself (the user: "we probably won't get any new information"): when Gemini can't,
   the check is skipped.
3. **Your taste, learned from your picks — BUILT 2026-12-16.** Each look in a picker has a box for what
   you like or don't about it, and you can tick several looks to combine them. The design run reads both;
   a short run (`taste`) folds each pick into about-me's "Taste" section, in its own words and checked
   against what it already says, design and beyond ("a design preference really mirrors what kind of
   stuff I like"). Look runs lean on that section. Started by hand from the picks so far. SPEC 5.3.
4. **Looks one at a time (for v2).** The pickers are a wall of pictures to scroll through. Show one look
   (or one screen) at a time, bigger but not full screen, with a way to step between them.
5. **One page per app (for v2; the first v2 item).** "Gıramırli 2.2" (an idea) and "gramirli" (the
   project) are two pages that show different things: audits and the map belong to the project. Watch
   Companion has three: the idea it was built from, its project page, and now "A new look for Watch
   Companion", which the user doesn't want as a page of its own (2026-12-16: "it should stay connected to
   the main page"). In v2 an app has one page: its project page, with the work being done on it (its
   plan, guide book, look, progress and conversation) shown there, and its history. For now the work's
   "Improves <project>" chip links to the project's page.
   **Its files too (the user, 2026-12-16: "everything that only concerns one app in its own folder").**
   Picked looks already moved to `projects\<name>\looks\`. Still shared: proposals about an existing app
   (`ideas\proposals\a-new-look-for-watch-companion.md`, `audit-setup-<name>.md`, `improve-...md`) and
   its work folders (`lab\a-new-look-for-watch-companion\` beside every other work). In v2 they go under
   `projects\<name>\` (proposals, work). New-app ideas stay in `ideas\` until they become an app; the
   inbox, about-me and the taste notes stay shared, since they are about you, not one app.

6. **A phone side that catches up with the computer (for v2 or after; the user, 2026-12-16).** Asked first
   for Watch Companion ("a phone app that doesn't require me to be next to my computer; whenever my
   computer opens it checks whether new updates were done through my phone"), with "this feature can
   become handy for other apps as well". Built for Watch Companion through its request; once it works,
   make it a shared building block (the phone records what you do somewhere both reach, the computer
   catches up when it wakes) that any app's plan can use.

### Tests left before v2 (listed 2026-12-16)
Done on 2026-12-16: a project request answered, audit refreshes and first audits, maps for four
projects, a guide book, three looks drawn for a project and picked, the note on a pick reaching the
design run (which found the poster gap above). Left, in the order they come:
1. **FEA trial** (runs by itself): its steps, the first real `brief_check` (Claude checking Gemini's
   brief), the "try the app" gate, three looks drawn for a new app and picked on its Manual tab (the
   first real taste note and `taste` run), the final check by the Claude side, then the verdict on
   Gemini's role.
2. **Watch Companion's new look, end to end** (runs by itself): the lab copy made from the pick,
   a plan with the poster function step and Look steps, the first real `plan_check` (Gemini checking
   Claude's plan), design from the pick, your OK, the Look steps, then "Update my folder".
3. **Gramirli's audit setup** (needs you: approve the units on its Audits tab): the setup run, then its map.
4. **A small request on a project** (needs you: ask for one small fix on any project's page): never run
   for real. The request run, its result as one commit in the app's copy, and "Update my folder".

## Open questions the user asked

- How to read only the relevant parts of a file, and whether runs could save tokens that way.
  (Answer with 3: audits and the map already point runs at the right files; inside a file,
  reading by line ranges from the audit's notes is the next step.)
- Why run all the tests every time: running them costs no Claude quota (plain Python); only
  reading their output does, so runs should read only failures.
