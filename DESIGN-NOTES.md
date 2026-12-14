# Idle-quota scheduler: design notes

**History.** These are the first design notes, from 2026-11-29 to 2026-12-01. Much has changed
since: real use began at go-live, build steps got a shell inside Ubuntu's sandbox and install
packages into their project, Gemini reviews plans, and builds may start a window when you allow it.
`SPEC.md` is the current design and wins wherever the two differ.

Status: the design was agreed in chat (2026-11-29 to 2026-12-01). The spec was written on
2026-12-01 in [SPEC.md](SPEC.md). Decided on 2026-12-01: D1 is yes (audit runs may write to
`.claude_audits\`), and D2 is no for v1 (idle runs never start a 5-hour window; decide again after
the first week of logs). **The user approved the spec on 2026-12-01, and Phase 0 was done the same
day** (`checks\FINDINGS.md`). Its changes are folded into SPEC.md. **Phase 1 was done on
2026-12-02:** the runner is in `runner\`, the real heartbeat hook is in the user settings, and the
first proposal exists. **Phases 2 and 3 were done on 2026-12-02** (`checks\phase2-RESULTS.md`,
`checks\phase3-RESULTS.md`). On 2026-12-02 this folder became a git repo and got 4 audit units
(`.claude_audits\`). **Phase 4 was built on 2026-12-02** (see the status block at the top of
SPEC.md). **It went live at 2026-12-02 21:12** with the user's OK. The user wants no real use, meaning no scheduled task and no real approvals, until all
phases are done, so tests use throwaway items.

`ideas\inbox.md` exists and holds Gemini's ideas.
This is a project of its own, so none of its files go in Building_Acc.

## Goal
Shortly before each 5-hour Claude usage reset, spend the leftover quota on work the user has
approved, instead of losing it. Rules:
- Never go past **90% used** in the 5-hour window. The user leaves the exact reserve to Claude.
- Also pace idle work against the **7-day limit**. Burning every 5-hour window to 90% would use up
  the weekly limit within days.
- **Gemini isn't part of this.** The user dropped spending Gemini's budget on 2026-12-01.

## Agreed design
- **Folder layout** (`c:\Projects\_claude\`):
  - `ideas\inbox.md`: the user's raw ideas (one line is enough).
  - `ideas\proposals\<idea>.md`: Claude develops each idea into a plan with feasibility, cost (in
    5-hour windows), risks and a definition of done. Status moves from PROPOSED to APPROVED or
    REJECTED, and the user can edit any proposal before approving it. Claude's own ideas are marked
    "Claude's suggestion", and Gemini's are marked as Gemini's.
  - `ideas\about-me.md`: what Claude knows about the user, editable by the user.
  - `lab\<project>\`: one sandbox per project, plus one per brand-new app.
- **What idle runs do,** in priority order (changed 2026-12-03; SPEC.md 5.1 has the details):
  1. Revise proposals the user asked to change, and develop the user's own inbox ideas into
     proposals.
  2. Execute APPROVED items. Big roadmaps are split into steps, each run does the next step and
     saves its progress. Since 2026-12-04 this happens in three phases: Opus outlines the whole
     project with checkpoint steps, Opus briefs the steps just before they run, and Sonnet writes
     the code from the brief (SPEC.md 5.3). Since 2026-12-05 the outline also groups the steps:
     easy steps in the same area share one brief, and a hard or central step gets its own.
  3. Develop Gemini's inbox ideas into proposals.
  4. Refresh stale audits.
- **Sandbox, with no permission prompts inside it:**
  - Claude may create, edit and delete freely inside `lab\`.
  - The shell is limited to an allowlist of commands. Headless runs automatically deny everything
    else, because nobody is there to answer a prompt.
  - Repo copies contain only git-tracked files, so no real sensor data.
  - No commits or pushes to the real repos, no installs, and nothing sent off the PC.
  - Results are a patch plus a report, which the user reviews and applies.
- **When something unexpected happens:**
  - Try an alternative in an `alt-1` or `alt-2` subfolder, at most one or two per step, with a
    note explaining why.
  - Privacy issues and anything outside the sandbox still stop and wait for the user.
- **Audits:** add the audit system (per-module `AUDIT.md` files, the staleness hooks and the
  audit-update skill, as in Building_Acc) to every project. The user approves each project's audit
  units in a short setup proposal.
- **Learning about the user:** use `about-me.md`, the memory notes, inbox ideas and the user's
  approvals and rejections (with reasons). Avoid MATLAB in new ideas.
- **Trigger:** a Windows scheduled task about every 15 minutes, so it only runs while the PC is on
  and awake. Since 2026-12-05 a second task also checks about a minute after logon, unlock and wake
  from sleep, which the user sees as interruptions as big as turning the PC on.

## Technical findings so far
- Claude Code's statusline input reports `rate_limits.five_hour` and `rate_limits.seven_day`, each
  with `used_percentage` and `resets_at` (epoch seconds). Either window can be missing.
- The VS Code extension (2.1.332) gets `rate_limit_event` messages carrying
  `rate_limit_info.unifiedWindows` from the CLI. **First step of the build:** confirm that a
  headless `claude -p --output-format stream-json` run emits them too. Without that, the scheduler
  has no reliable way to read usage.
- Building_Acc's deny rules (e.g. no reading `.mat`/`.gcf`) only apply to sessions started inside
  Building_Acc. Lab runs need their own deny list.
- `.claude/TODO.md` in Building_Acc still lists the postponed Qwen model download and the agy
  sign-in. Neither blocks this project.
- Prompt caching (measured 2026-12-05): each fresh run reads only the static system prompt (about
  4-5k tokens) from the cache, and `--append-system-prompt-file` text isn't reused across runs.
  `--resume <id> --fork-session` is: with the run flags, a copy of a saved conversation read all of
  it from the cache, and could edit a file the saved conversation had read without reading it
  again. With `--no-session-persistence` the copy itself leaves no transcript. Without
  `--strict-mcp-config`, connector tools load after the first request and break the cache once.
  This is the basis of a group's shared start (SPEC.md 5.3).
