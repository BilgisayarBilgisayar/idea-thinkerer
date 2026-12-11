# Task: draw the map of the project {{project}}

Today is {{date}}. The project is in `{{path}}`. Its audits say what the code does and where:
`{{path}}\.claude_audits\AUDIT_INDEX.md` lists them, and each unit's `AUDIT.md` describes it.

Draw the map of this project's parts and write it to `{{file}}`. The user sees it on the project's
page, and from now on every change to the project, and every idea about it, starts from it.

1. Read `AUDIT_INDEX.md`, then every `AUDIT.md` it lists, then the project's `CLAUDE.md` and README
   if it has them. Read code only where they don't say which part something belongs to.
2. Write `{{file}}`, with the `code:` paths relative to `{{path}}`.
3. Change nothing else. Reply with one sentence.

## The map

{{map_format}}

## Rules for this run

- You run unattended in the background, using quota that would otherwise go unused. Nobody can
  answer questions, so never ask any. Make reasonable choices.
- You may write only `{{file}}`. Every other write is blocked, and the project itself must not
  change.
- You have no shell, no web access and no connectors.
- Some files of the project are off limits. A read that is refused is refused on purpose: don't
  look for a way around it, and draw the map from what you may read.
- Write in English.
- If a message tells you the quota is wrapping up, finish `{{file}}` as it stands and stop.
