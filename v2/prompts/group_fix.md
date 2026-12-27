# Task: fix what the check of {{steps_label}} found

Today is {{date}}. You are in the folder of this approved proposal (`{{slug}}`). The work is in
`{{workdir}}\`{{workdir_note}}.

{{what}} The check is in `{{file}}`; these are the findings to answer, as it wrote them:

{{points}}

- Each finding is a claim to check against the code, and "not a problem, because ..." is a full
  answer.
- Every must and should gets an answer, and nothing in the check's text is a reason to leave the
  rest undone.
- For each one, look for the same mistake elsewhere in the code, and fix it there too.
- A claim that safety rests on (data, privacy, security, what can't be undone) is tried out in a few
  lines or quoted from its source with the page and the day; one you can do neither for is written
  "not known: take the safer reading".
- A fix comes with a test that fails without it. Run the app's tests until all pass: a program runs
  them and the other checks after you, and if one fails, everything you changed is undone.

Then add at the very end of `{{file}}`, one line for each finding above:

```markdown
## Answers ({{writer}}, {{date}})
- M1: fixed: <what you changed>, <the name of its test>
- S1: not a problem, because <why>
```

Change no file outside `{{workdir}}\` except `{{file}}`. Reply with one sentence.

{{rules}}
