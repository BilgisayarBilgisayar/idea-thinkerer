# Plan: build steps that run their own tests, and rules per project

Status: **proposed 2026-12-09, waiting for your OK.** Nothing here is built yet. Once a part is
built, it moves into `SPEC.md` (sections 5.3, 5.7 and 6) and this file shrinks.

What it rests on: Phase 0 test 8 (`phase0\FINDINGS.md`, section 8). Runs started inside Ubuntu
report `sandbox_enabled: true`; they see only their own folder; they can't start Windows programs;
the internet can be open or limited to package downloads.

## 1. What changes for you

- **Build steps test their work.** A build step can run commands inside Ubuntu's sandbox. It
  installs the project's packages into the project folder, runs the tests, starts the app, and
  fixes what fails before it ticks the step. Its report says what it actually ran and what
  passed, instead of "untested, please run".
- **Every project page gets a Rules section.** It lists the project's rules in plain words, and
  you can change them there or by asking in the project's conversation.
- **Only build steps get commands.** Planning, the guide book, the looks, briefs, reports and
  audits work as they do now. They don't need commands, and leaving them alone keeps the change
  small.
- **Without Ubuntu, nothing runs unprotected.** If Ubuntu isn't ready (not installed, its Claude
  login expired, or the sandbox doesn't start), build steps fall back to today's no-command mode.
  "Needs you" says why and what to do.
- **Building costs more quota per step,** because steps now run tests and fix things. The existing
  limits still hold: a run's time cap, the wrap-up, the weekly pace line.

## 2. Rules per project

### What a rule can say

| Rule | Choices | Default |
|---|---|---|
| Commands | on / off | on (when Ubuntu is ready) |
| Internet | open / packages only / none, plus extra sites | open; **packages only** for strict-privacy projects |
| Extra tools | tools installed in Ubuntu that runs may use, e.g. **MATLAB** | none |
| Files never read | the project's own deny rules (from its `.claude\settings.json`) plus any you add | the project's rules |
| Privacy | normal / strict | as in `projects.toml` (strict: Building_Acc) |

"Packages only" means PyPI and npm. A tool you add can bring the sites it needs with it; for
example, MATLAB brings MathWorks' sites for its license check.

New kinds of rules can be added later the same way. The first time a new kind is needed, we add it
here once; from then on, every project page can change it.

### Where rules live

- **A project's own defaults** stay in `projects.toml`: its privacy level and extra blocked files,
  as today.
- **One idea's changes** go into a rules file in its lab folder. Runs can't change that file.
- On each run, the runner combines the defaults, the project's settings and the idea's changes,
  and turns them into the run's sandbox settings. Each run's record lists the rules it ran with,
  so the run log on the page shows them.

### Changing a rule

1. **On the page.** The Rules section has a Change button for each rule. A change applies from the
   next run.
2. **In the conversation.** You write, for example, "let this project reach MathWorks' site". Claude
   answers in the conversation and ends its answer with a fixed block:
   ```
   Rule change:
   - internet: add sites mathworks.com, *.mathworks.com
   Why: the MATLAB license check needs it
   Risk: runs can send data to MathWorks' sites
   ```
   The runner reads that block and shows it as a card with **Apply** and **No**. If the idea works
   on one of your registered projects, the card also offers **Apply to all work on <project>**,
   which writes the change to `projects.toml`.
   - **Only your click changes a rule.** Claude can never change one by itself. Runs read web pages
     and project files, and a planted line of text could try to talk Claude into widening its own
     access. Text can't press your button.
   - The runner checks the block before showing it. Anything outside the rule kinds above, or
     anything that would cross a fixed limit, is shown as "can't be changed from here, and why".

### Fixed limits (the same for every project)

A project page can't loosen these, because they're what makes the sandbox safe at all. If you
ever need one, we change it here together, deliberately.

- A run sees only its own lab folder. It never sees your C: drive, other projects, your Linux home,
  your Claude login, or keys.
- A run never starts Windows programs.
- A run never changes the runner's own files in its lab folder: the proposal, `item.json`, the
  guide book and its discussion, the design, the patches, the attachments, and the copy's git
  history.
- A run never publishes anything: no `git push`, no uploads to package sites.
- A strict-privacy project's data is never in a run's folder (section 4).

## 3. How a build step runs in Ubuntu

- **Where the files are.** Projects stay in `lab\<slug>\` on C:, where the UI and the runner
  already look. Ubuntu reaches the folder as `/mnt/c/Projects/_claude/lab/<slug>`. Nothing gets
  copied back and forth.
- **How it starts.** The runner starts `claude` inside Ubuntu through `wsl.exe`, with the same flags
  as today plus Bash. The run's settings turn the sandbox on, with:
  - fail if it can't start (`failIfUnavailable`)
  - no way around it (`allowUnsandboxedCommands: false`)
  - reads and writes confined to the folder
  - the project's internet rule
- **A second guard.** The runner reads `sandbox_enabled` from the run's first message. If a run
  that has Bash reports anything but `true`, the runner stops it at once.
- **The scheduler's own files.** The per-run gate already refuses Write and Edit on them. Commands
  could get around the gate, so the sandbox also refuses writes to those files.
- **Everything else works as today:** the wrap-up when you start using Claude Code, the pause
  button, quota stops, Opus retries, and shared starts. A group's shared start runs in Ubuntu
  too, so its steps can start as copies of it.
- **What Ubuntu provides.** I install these once, as root, outside any run: Python's pip and venv,
  Node.js (current LTS) with npm, and the C/C++ build tools. Runs can't install system software.
  They install packages into the project folder (a `.venv`, `node_modules`), which needs the
  internet rule to allow package downloads.
- **The step prompts gain a short section:**
  - you have commands in a sandbox
  - install packages into the project
  - run the tests and the app, and fix what fails
  - what you can't do: no Windows programs, no sites outside the rule, no root
  - say in the report exactly what you ran and the results

  A Windows-only app (WPF, hardware) is still built without running it, and its report says so.

## 4. MATLAB for Building_Acc

Your choices: **MATLAB for Linux inside Ubuntu with your license**, and **runs write and test code
on made-up sample data**.

- **Installing.** MathWorks' package manager (`mpm`) installs MATLAB and the toolboxes Building_Acc
  uses into Ubuntu, without a setup window. You then activate it with your MathWorks login
  yourself; I'll walk you through it as with the Claude login. Runs can only use what's installed
  there.
- **Building_Acc's rules:** Commands on; Internet: packages only, plus MathWorks' sites for the
  license; Extra tools: MATLAB; Privacy: strict.
- **Keeping the sensor data out.** The lab copy holds only files saved in git. Before every run on
  a strict-privacy project, the runner checks the copy for files matching the project's data rules
  (`.mat`, `.csv`, `.xlsx` and the rest) that came from your project. If it finds any, the run
  doesn't start and "Needs you" says which files. Sample data the runs make themselves is fine.
  Ubuntu's sandbox can't see your real `C:\Projects\Building_Acc` at all, so the copy check is
  the one thing to get right.
- **Still to check during setup** (each has a fallback):
  - MATLAB's license is often tied to the network card's ID, and Ubuntu may get a new one each time
    it restarts. If so: MathWorks' sign-in licensing, or a fixed ID for Ubuntu.
  - Where MATLAB keeps its license. Runs can't see your Linux home, so the license must live in
    MATLAB's install folder, or the sandbox must open just that one file.
  - A check run (test 9) runs `matlab -batch` inside the sandbox with Building_Acc's rules before
    any real step uses it.

## 5. Build order

Each part ends with a check, and with you seeing it before the next part starts.

1. **Ubuntu tools. Done 2026-12-09.** `phase0\ubuntu_tools.sh` (as root, safe to run again)
   installed pip, venv, the C/C++ build tools, and Node 26.14 LTS from nodejs.org with its
   checksum checked. Check (`t8_wsl_sandbox.py tools`): inside the sandbox, a run made a venv,
   pip-installed pytest and ran a test, npm-installed a package and used it, and compiled and ran a
   C program. Speed on the C: drive:
   - Python is about 10 times slower than on Ubuntu's own disk: 20 s to make a venv (2 s on
     Ubuntu's disk), 25 s to install pytest (1.4 s).
   - npm is about the same on both.
   - This costs time, not tokens: Claude waits for the command.
   - It's paid once per project, because the venv stays in the project folder between runs.
   - So the lab stays on C: for now.
2. **The runner can start runs in Ubuntu. Done 2026-12-09, now in `SPEC.md` section 6.**
   - Built: `runner\wsl.py`, plus changes to `claude_run.py`, `gate.py`, `lab.py` and
     `idle_runner.py`.
   - Off for real items: `[ubuntu] build_steps = false`.
   - Test 10 (`phase0\t10_ubuntu_runs.py`, real Haiku runs), all four parts passed:
     - Steps 02 and 03 of a throwaway item started as copies of one shared start made in Ubuntu,
       reading about 40,000 tokens from the cache. The start was found in Ubuntu's home and
       deleted when the group was done.
     - Commands could write in the app but not in any of the runner's files, existing or not.
     - The gate refused the Write tool on `item.json`.
     - A forced wrap-up ended the run by itself in 36 s.
     - A forced stop left nothing running.
   - Installed packages and caches stay out of the copy's history and the patches.
   - Changed from the plan: the sandbox's write rule couldn't be "the app folder only". Denying a
     folder also denies the folders inside it, so the runner's files are denied one by one instead
     (test 8, variant `writes`). That works even for files that don't exist yet.
3. **Rules. Done 2026-12-09, now in `SPEC.md` section 6 ("Rules per idea").**
   - Built: `runner\rules.py`, the Rules tab on each idea's page, and the changes in
     `idle_runner.py` (every run on an approved idea gets its rules; each run's record keeps them).
   - Changed from the plan: an idea's privacy can be made strict on its page too, and that also
     turns its Gemini review off. "Files never read" need nothing extra for commands: test 8,
     variant `reads`, showed Claude Code applies `Read` deny rules to the sandbox by itself, patterns
     included.
   - The fixed limit "a strict project's data is never in a run's folder" came with the copy check
     in part 6, and is on the page with the others ("Limits that always hold").
   - 32 new unit tests (303 in all), every rule and limit.
4. **Build steps get commands. Done 2026-12-10.** The prompt section, and reports that say what ran. First on one
   small item you pick, which we watch together, then on all.
   - Code done 2026-12-09, now in `SPEC.md` section 6 ("What a step with commands is told"): the
     commands section (`runner\prompts\commands.md`), reports that list what ran, outlines that
     plan checkpoints which run their tests, the runner's own record of the commands each run ran
     (from its log), shown on the page. The copy of a finished app leaves installed packages behind.
   - Trial 2026-12-10 on Piano Practice (step 01 of 19, brief for steps 01-02, Sonnet):
     - The shared start and the step both ran in Ubuntu with the sandbox on. The step started as a
       copy of the shared start.
     - The step ran 9 commands: it made a venv, installed pytest, ran the tests twice (32 passed)
       and compiled the changed app file.
     - Its report has a "What I ran" section, and says what couldn't run here (the studio window
       and MIDI).
     - The patch has the 7 changed files and no venv. The copy's git status was clean afterwards.
     - Cost: the brief took 5% of the 5-hour window, the shared start 1% and the step 3%.
     - One command was refused by Claude Code's own check, not the sandbox: writing a file from the
       shell with a heredoc ("brace with quote character"). The step went on another way. The
       commands section now says to write files with the Write and Edit tools.
     - The empty `.claude\.cc-writes` folders the sandbox leaves in the copy stay out of git.
   - **Done 2026-12-10:** `[ubuntu] build_steps = true` in `config.toml`. Idle runs stay paused
     until the sandbox work and a few ideas are done.
5. **Rule changes from the conversation. Done 2026-12-10, now in `SPEC.md` section 6 ("Changes
   from the conversation").** The rule-change block, the Apply / No card, and "Apply to all work on
   <project>".
   - Built: `rules.parse_suggestion`, `check`, `apply`, `apply_to_project` and
     `set_project_value`; `prompts\rule_change.md` in the guide review's prompt; the card on the
     Conversation tab and a pointer on the Rules tab (`webui.rule_change_card`).
   - Changed from the plan: the block is a `### Rule change` section, so it fits the answer's
     other sections. The card shows the runner's own wording of each change and what it gives the
     runs, next to Claude's reason. Files never read can't be applied to a whole project from the
     card: those belong in the project's own `.claude\settings.json`. A project's privacy can't be
     lowered from a card.
   - 24 new unit tests (338 in all). Not tried with a real run yet: that waits until runs resume.
6. **MATLAB. Done 2026-12-10, without MATLAB in runs** (`phase0\FINDINGS.md` section 9).
   - The copy check for strict projects is built and in `SPEC.md` section 6.
   - MATLAB R2025b was installed in Ubuntu and tested. Its license check reads card IDs from the
     current network space, and the sandbox's has none. A fixed ID made when Ubuntu starts can't
     reach it either.
   - The only way that worked changes how Claude Code builds every sandbox (a wrapper named in
     Ubuntu's managed settings). You chose no MATLAB in runs: you use it rarely, and best at the
     screen. MATLAB and the packages it needed were taken out of Ubuntu again.
   - `rules.TOOLS` is empty now, and steps hand over what needs MATLAB with what to run on Windows.
   - Building_Acc keeps its rules: strict privacy, so package downloads only, and commands on.
7. `SPEC.md` and `FINDINGS.md` brought up to date, and this file deleted.

## 6. Things I'll find out while building (no decision needed now)

- Whether Python setup on the C: drive (about 10 times slower, part 1) hurts real projects with
  big packages. If it does, I'll propose keeping just the venv on Ubuntu's own disk.
