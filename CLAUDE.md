# Idle-quota scheduler

Uses leftover Claude quota before each 5-hour reset for work the user approved. `SPEC.md` is the
agreed design and wins over everything else. `STATUS.md` (generated) shows the live state.

- **Tests:** run `python -m unittest discover -s tests` from `runner\`. Standard library and git
  only; never install packages.
- **UI:** `runner\webui.py` serves a local page on http://127.0.0.1:8710 (desktop shortcut "Idea
  thinkerer"; SPEC.md 5.7). It writes only:
  - proposals' Status, Priority and notes, new lines in `ideas\inbox.md`, and `ideas\about-me.md`
    (Settings, About you)
  - attachments; for an approved item: your side of a change (`CHANGE.md`, `.map\`, including
    the calls you reversed), its map (`MAP.md`, saved from the Map tab's draft), the guide's
    approval (`.guide\`), its look picks, a blocked item's PROGRESS.md answer (which also moves
    `INVESTIGATE.md` and its answer into `.investigate\`), and its `rules.json`
  - `projects.toml`, only for "Apply to all work on <project>" on a rule-change card, Register (it
    adds a project), and Put it in a new folder (it moves the project's `path`)
  - on a project's page (`/project/<name>`): your side of a change (`projects\<name>\CHANGE.md`,
    `.map\`, `attachments\`), its `MAP.md`, `requests.json`, `results.json` and `units.json`, and
    the app's copy (`copies\<name>\`: Leave it out reverts a result there)
  - in a folder of yours, only what you press: Put it in a new folder (a new folder) and Update my
    folder (commits in a folder that came from the app), and Register's audit hooks in a finished
    app's folder (SPEC.md 5.9)
  - `state\settings.json`, `council.json` and `keep_going.json`, and the PAUSE file
- **Projects are copied:** runs and pages work on `copies\<name>\`, the app's own copy of each
  registered project (`runner\copies.py`, SPEC.md 5.9; git-ignored). The user's folders are only
  read, except `_claude` itself, which is used in place.

  Its "Do it now" buttons start `idle_runner.py --force --only <kind> --target <name>`. "Build the
  whole project" writes `state\keep_going.json`, whose items run outside the spend zone (SPEC.md 5.3).
- **Ubuntu:** build steps run inside Claude Code's sandbox in WSL2 Ubuntu (`runner\wsl.py`, SPEC.md
  6). To run something in Ubuntu, put it in a script file and run that with `wsl.exe`; PowerShell
  quoting breaks inline commands. Root work goes through `wsl -d Ubuntu-24.04 -u root`.
- **Gemini review:** `runner\council.py` is the only code that sends anything off the PC (an item's
  plan, to Gemini, opt-in per item, through `~/.council/scripts/ask_gemini.py` and its privacy
  gate). Never add `--accept-warnings` to unattended runs. Tests use a fake script.
- **Manual runs:** use `python runner\idle_runner.py --dry-run` first. Test with throwaway items
  (`Origin: test`) and `--projects <test file>`; never test on the user's real ideas or projects.
- **Don't read** `ideas\about-me.md` or anything under `state\` or `logs\` unless the task needs it.
  They hold personal and runtime data.
- **Public on GitHub:** this repository is public (https://github.com/BilgisayarBilgisayar/idea-thinkerer,
  since 2026-12-12). Never commit personal data here: `ideas\`, `projects\` and `projects.toml` are
  git-ignored, and so are `state\`, `logs\`, `lab\` and `copies\`.
- **Save `ideas\` and `projects\` at the end of each work session:** each is a local git repository
  of its own, never pushed. Commit inside each one (`git -C ideas add -A`, then `git -C ideas commit`;
  the same for `projects`), so the proposals, notes and project maps the UI and runs write have a
  history (the user's choice, 2026-12-10; `projects\` holds each registered project's `MAP.md`,
  conversation, requests and finished work since 2026-12-11). Attachments stay ignored there too.
  Their history up to 2026-12-12 came from this repository's.

## Codebase audits
Before reading source to understand structure, check `.claude_audits/AUDIT_INDEX.md` first.
It indexes per-module `AUDIT.md` files (under `.claude_audits/`, mirroring source paths) that
summarize purpose, key files, interfaces, dependencies, and known issues. Git hooks flag stale
audits after pulls and checkouts (no LLM calls). Use the `audit-update` skill to refresh.
