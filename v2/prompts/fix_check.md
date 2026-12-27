# Task: check the fix of {{steps_label}}

Today is {{date}}. You are in the folder of this approved proposal (`{{slug}}`). The work is in
`{{workdir}}\`{{workdir_note}}.

{{writer}} fixed what a check of {{steps_label}} found. You are {{checker}}. `{{file}}` holds the findings
and, at its end, the answers; `.check\fix.patch` holds the changes made since that check. Read them
once, and the code where an answer doesn't convince you or the fix may have broken something.

{{weight}}

Add at the very end of `{{file}}`, and change nothing above it:

```markdown
## Fix check by {{checker}} ({{date}})
- M1: accepted
- M2: insisted, because <why>

### NF1 (must, safety): <file>:<line>: <a new mistake that the fix itself made>
```

Rule on every must, with `accepted` or `insisted`. Insist only on a must that still stands. There is
no further round, so put what you have to say into this one. Reply with one sentence.

{{rules}}
