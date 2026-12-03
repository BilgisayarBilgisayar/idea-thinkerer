# Idle-quota scheduler

Uses leftover Claude quota before each 5-hour reset for work the user approved. `SPEC.md` is the
agreed design and wins over everything else. `STATUS.md` (generated) shows the live state.

- **Tests:** run `python -m unittest discover -s tests` from `runner\`. Standard library and git
  only; never install packages.
- **UI:** `runner\webui.py` serves a local page on http://127.0.0.1:8710 (desktop shortcut "Idea
  thinkerer"). It only edits proposal Status/Priority/notes, inbox lines, a blocked item's
  PROGRESS.md and the PAUSE file. Its "Do it now" buttons start `idle_runner.py --force --only
  <kind> --target <name>` for the next revision, proposal or build step. "Build the whole project"
  writes `state\keep_going.json`, whose items run outside the spend zone (SPEC.md 5.3).
- **Gemini review:** `runner\council.py` is the only code that sends anything off the PC (an item's
  plan, to Gemini, opt-in per item, through `~/.council/scripts/ask_gemini.py` and its privacy
  gate). Never add `--accept-warnings` to unattended runs. Tests use a fake script.
- **Manual runs:** use `python runner\idle_runner.py --dry-run` first. Test with throwaway items
  (`Origin: test`) and `--projects <test file>`; never test on the user's real ideas or projects.
- **Don't read** `ideas\about-me.md` or anything under `state\` or `logs\` unless the task needs it.
  They hold personal and runtime data.

## Codebase audits
Before reading source to understand structure, check `.claude_audits/AUDIT_INDEX.md` first.
It indexes per-module `AUDIT.md` files (under `.claude_audits/`, mirroring source paths) that
summarize purpose, key files, interfaces, dependencies, and known issues. Git hooks flag stale
audits after pulls and checkouts (no LLM calls). Use the `audit-update` skill to refresh.
