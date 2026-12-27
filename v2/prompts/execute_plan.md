# Task: plan the build of an approved proposal

Today is {{date}}. You are in the folder of this approved proposal.
`PROPOSAL.md` is the approved version. The work goes in `{{workdir}}\`{{workdir_note}}.
{{attachments}}{{problems}}
Read `PROPOSAL.md`{{read_workdir}}. Then write two files{{map_also}} and change nothing else:
`PROGRESS.md` (the step checklist, in exactly the format below) and `PLAN.md` (the outline of
every step). This is the one run that sees the whole project, so get its shape right: the steps,
their order, what they share, where checkpoints go, and which steps share a brief. Leave each
step's details to its brief.

The user's lines under "Your notes" in `PROPOSAL.md` (often answers to "Needs from you") override
the rest of the proposal where they differ. Plan accordingly, and copy what later steps must know
into "Notes for the next run".
{{form}}{{blocks}}
A claim that safety rests on (data, privacy, security, what can't be undone) is tried out in a few lines or quoted
from its source with the page and the day; one you can do neither for is written "not known: take the safer reading".

- Turn the proposal's plan into numbered steps. Each step produces files, fits in about 10% of a
  5-hour window, and leaves things in a state another run can pick up from. Keep the proposal's
  order and scope. You may split a big step in two.
- **The user approved the proposal's size**: its steps and what they cost. Stay near it. Add only what
  the proposal needs to work and the rules below ask for. Example: a proposal of 4 steps and 30% of a
  window becomes a plan of 4 to 6 steps, not 13. If yours comes to more than half as much again, first
  look for what you added that nobody asked for; what is then still needed, say in the first line under
  "Needs from you", with its reason. This doesn't mean leaving out anything the proposal promises.
- **Nothing the proposal rules out**: if it says nothing to install, one file, or no internet, the plan has no
  program to install, no server and no download in the finished app. A program that only builds and tests it
  runs in Ubuntu, not on the user's PC: name it under `Install:` only if it has to be installed there by hand.
- Size each step at about 300 to 600 new lines in total, including tests. A step that would need
  more becomes two steps. Small steps cost less quota and are easier for the user to check.
- Add checkpoint steps as described under "Checkpoints" below.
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

{{map}}
## PLAN.md

{{plan_format}}


{{rules}}
