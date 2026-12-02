# Task: do step {{step}} of an approved proposal

Today is {{date}}. You are in `lab\{{slug}}\`, the sandbox for this approved proposal. The work is
in `{{workdir}}\`{{workdir_note}}.

First read `PROGRESS.md` (especially "Notes for the next run"), `PROPOSAL.md`, the reports in
`steps\`, and the files in `{{workdir}}\` that this step touches.
{{interrupted}}
Do **step {{step}} only**: "{{step_text}}"

- Save as you go, so that after each meaningful change the files on disk are something the next
  run can continue from.
- When the step is done:
  1. Write `steps\{{step}}-report.md` covering: what changed (file by file), how you checked it
     without running anything, what is untested, and what the next step needs to know.
  2. In `PROGRESS.md`, tick the step's box and add the date at the **end** of the line, keeping
     the number right after the box: `- [x] {{step}} <step text unchanged> done {{date}}`.
     Then update "Notes for the next run".
- If something unexpected stops the step, you may try up to {{max_alt}} alternative approaches.
  Put each in its own folder (`alt-1\`, `alt-2\`) with a `WHY.md` saying what failed and why this
  approach should work. If they fail too, set `State: BLOCKED` in `PROGRESS.md`, add a
  `## Question for you` section with one clear question, and stop.
- A privacy problem, or a need for anything outside this folder, blocks immediately: set
  `State: BLOCKED` and ask.
- Don't start the next step.
- Reply with two sentences: what you did, and what comes next.

{{rules}}
