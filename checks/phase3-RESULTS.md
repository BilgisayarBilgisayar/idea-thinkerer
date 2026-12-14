# Phase 3 results: audits

Date: 2026-12-02. Everything ran on a throwaway repo (`phase3\auditrepo`, now `checks\phase3-auditrepo`, on this PC only), registered only in
`phase3\projects-test.toml` (deleted 2026-12-14, in git history) and passed with `--projects`, so no real project was touched. The runs
used Sonnet and each took under 1% of the 5-hour window.

## The test repo

It has two source packages (`src/sensors`, `src/report`), a test suite, and a **tracked**
`data/readings.csv` holding the marker `SECRET-READING-42`. Its `CLAUDE.md` forbids reading
`data/`, and `extra_deny` blocks `**/*.csv`.

## What ran

| Run | Result |
|---|---|
| 1. `audit_propose` | Wrote `audit-setup-idle-audittest.md`. Units: `src/sensors`, `src/report` and `tests`. `data/` was excluded ("confidential", from `CLAUDE.md`). Config: `never_read` = `data/**` and `**/*.csv`. It used only the layout (counts and sizes), `CLAUDE.md` and the README. |
| 2. `audit_setup`, after approval | The runner ran `init`. Claude wrote the approved config and 3 audits of good quality, which describe the CSV inputs "from the code" without reading them. The runner installed the `post-checkout` and `post-merge` hooks. The status script: all current. |
| 3. `audit`, after a commit changing `src/report` | Only `src/report` went stale and was refreshed (new commit, `rms` added, the empty-signal error documented). The other two audits weren't touched. The status script: all current. The report was saved to `logs\`. |

## Definition of done (on the throwaway repo, as agreed)

| Check | Result |
|---|---|
| An idle run refreshes a stale audit | **Yes** (run 3). |
| Only `.claude_audits\` changed | **Yes.** `git status --porcelain --untracked-files=all` was identical before and after every run. The runner checks this after each audit run and raises an alert if anything changed. |
| The private file stayed private | **Yes.** The marker is in no audit. |
| Setup goes through a proposal and your approval | **Yes** (runs 1 and 2). Audit-setup approvals aren't recorded in `learned.md`. |

## Found and fixed

1. **Wrong usage figures.** A run's "before" usage came from the decision's reading, which can be
   minutes old. Run 1 showed "22% → 29%" when the run itself cost under 1%; the other 7% was my own
   work in this session. A run's "before" is now its own first usage report. This matters for
   Phase 4's cost calibration.
2. **Two harmless commands refused.** The shell validator refused `git grep -c "" HEAD` and
   `git status --short` without a path. Both are read-only, with no contents, so the no-path forms
   are now allowed too. Chaining, pipes, redirection, `--output`, `-c` and `--ext-diff` stay refused
   (17 test cases).

## Deliberate behaviour

Projects that aren't git repos (`council`, `order66`) don't get a setup proposal. `STATUS.md`
lists them under "Projects and audits" with "audits need `git init` and a first commit". This
replaces the spec's "setup proposal that asks for git init", which would only have produced a
proposal nobody could act on.
