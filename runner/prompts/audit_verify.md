# Task: check audits against the code

Today is {{date}}. The current folder is {{where}}.

Use the `idle:audit-update` skill in **Verify** mode for these audits only: {{scopes}}.
- Read each one's code, within the privacy limits, and check every claim its `AUDIT.md` makes.
- Fix what's wrong, add what matters and is missing, and remove what no longer holds.
- Set both `last_audited_commit` and `last_verified_commit` to `git rev-parse HEAD`, as the skill
  says, once an audit is fully checked.
- Leave every other audit alone, and don't ask anything. Reply with the skill's report.

{{rules}}
