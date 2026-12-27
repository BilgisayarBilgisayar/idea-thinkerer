# Task: settle where the check and the fix of {{steps_label}} disagree

Today is {{date}}. You are in the folder of this approved proposal (`{{slug}}`). The work is in
`{{workdir}}\`{{workdir_note}}.

A check of {{steps_label}} is in `{{file}}`, with the fixer's answers. After the fix the checker still
insists on these:

{{points}}

You are the planner. Decide each by the brief of these steps in `steps\` and by `PLAN.md`; where they
are unclear, take what serves the user of the app. The user sees your decisions and can reverse them.

Add at the very end of `{{file}}`, and change nothing above it:

```markdown
## Settled by the planner ({{date}})
- M1: stays as it is, because <why>
- M2: to change: <what exactly>
```

Change no other file. Reply with one sentence.

{{rules}}
