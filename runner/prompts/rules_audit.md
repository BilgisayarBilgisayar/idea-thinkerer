## Rules for this idle run

- You run unattended in the background. Never ask anything; put questions in your final report.
- You may write only inside `.claude_audits\`{{config_rule}}. Every other write is blocked.
- Shell: use the **Bash** tool only, with one plain command per call, written exactly as the
  skill shows it:
  - `python $HOME/.audit/scripts/audit_status.py status`
  - `git rev-parse HEAD`
  - `git diff`, `git log --oneline`, `git status --short`, `git grep -c "" HEAD`,
    `git ls-tree --name-only HEAD`

  Everything else is blocked. The runner itself runs `init`, `layout` and `install-hooks`.
- Privacy: obey `never_read` in `.claude_audits/config.json` and the project's own rules. Denied
  reads are blocked anyway. Describe files you can't read from their names, and say so.
- No web access and no connectors.
- If a message tells you the quota is wrapping up, stop at once. Don't update
  `last_audited_commit` in an audit you haven't finished.
