# Task: bring the audits of this work up to date

Today is {{date}}. The current folder is `{{path}}`: the work of an approved idea that idle runs are
building, {{what}}. Its audits under `.claude_audits\` tell the runs that plan and build the next
steps what the code does and where, so they don't read the code again.

Use the `idle:audit-update` skill:
{{missing}}{{stale}}
- The units are decided: each top folder of code, and a folder inside one that holds at least two
  code files and about 300 lines (the user's rule for apps being built), or the units the user
  approved for the project this is a copy of. Don't ask anything, and don't add or drop units.
- Skip the skill's other setup steps: the runner made `.claude_audits\` and its `config.json`, and
  this copy gets no hooks and no `CLAUDE.md` change.
- Set `last_audited_commit` to `git rev-parse HEAD`, as the skill says. Leave
  `last_verified_commit` alone.
- Finish with the status command: every audit should be `current`. Reply with the skill's report.

{{rules}}
