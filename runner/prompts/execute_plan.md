# Task: plan the build of an approved proposal

Today is {{date}}. You are in `lab\{{slug}}\`, the sandbox for this approved proposal.
`PROPOSAL.md` is the approved version. The work goes in `{{workdir}}\`{{workdir_note}}.

Read `PROPOSAL.md`{{read_workdir}}. Then write `PROGRESS.md` in exactly the format below. Create
or change no other file.

The user's lines under "Your notes" in `PROPOSAL.md` (often answers to "Needs from you") override
the rest of the proposal where they differ. Plan accordingly, and copy what later steps must know
into "Notes for the next run".

- Turn the proposal's plan into numbered steps. Each step produces files, fits in about 10% of a
  5-hour window, and leaves things in a state another run can pick up from. Keep the proposal's
  order and scope. You may split a big step in two.
- Size each step at about 300 to 600 new lines in total, including tests. A step that would need
  more becomes two steps. Small steps cost less quota and are easier for the user to check.
- Things only the user can do, such as running tests, installing or building, are not steps. List
  them under "Needs from you", saying after which step each is needed.
- Reply with one sentence.

```markdown
# Progress: <proposal title>
State: ACTIVE
{{base_line}}
## Steps
- [ ] 01 <step>: <files it produces> (about N% of a window)
- [ ] 02 <step>: <files it produces> (about N% of a window)

## Needs from you
- <after step NN: what the user runs or decides>

## Notes for the next run
```

{{rules}}
