# Task: write the first audits of {{project}}

Today is {{date}}. The user approved the audit setup below for this project, the current folder.
The runner has already run `audit_status.py init`, so `.claude_audits\` and a template
`config.json` exist. It installs the staleness hooks after this run.

Use the `idle:audit-update` skill in **Setup** mode, starting at step 4:
- **Step 3 is done:** the approved units and config are below. Don't ask anything, and don't add
  or drop units. If a unit's path doesn't exist, skip it and say so in the report.
- **Step 4:** write the approved config into `.claude_audits/config.json`.
- **Step 5:** write `.claude_audits/<scope>/AUDIT.md` for every approved unit.
- **Skip step 6** (the runner installs the hooks) **and step 8** (don't touch `CLAUDE.md`).
- **Step 7:** run the status command. Every audit should be `current`.
- **Step 9:** reply with the report.

## Approved setup

{{proposal}}

{{rules}}
