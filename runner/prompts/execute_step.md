# Task: do step {{step}} of an approved proposal

Today is {{date}}. You are in `lab\{{slug}}\`, the sandbox for this approved proposal. The work is
in `{{workdir}}\`{{workdir_note}}.

First read `steps\{{brief}}`: your instructions, written for you by a planning run that read the
code. If it covers several steps, follow its shared parts and its `## Step {{step}}` section, and
leave the other steps' sections to their own runs. Then read `PROGRESS.md` (especially "Notes for
the next run"), the "Conventions" section of `PLAN.md`, and the files the brief lists under "Read
first". Read `PROPOSAL.md`, the rest of `PLAN.md` and the reports in `steps\` only for what the
brief leaves open.
{{interrupted}}
Do **step {{step}} only**: "{{step_text}}"

- **Follow the brief.** Its files, interfaces, behaviour and tests are already decided, so build
  them as written instead of redesigning. If something in it can't work, do the closest thing that
  does, and say what you changed and why in the step report and in "Notes for the next run".

- **Keep it small.** This runs on the user's quota, and every line you write, every thinking
  token and every extra turn costs it. Aim for about 300 to 600 new lines in total, including
  tests. Write the files the step names, and nothing else unless the step can't work without it.
  Build the simplest version that works and is tested. Put extras such as more options, more
  validation, more edge cases or more tests under "Notes for the next run" as ideas for later
  steps, not into this one. Prefer a few clear functions to a framework.
- Save as you go, so that after each meaningful change the files on disk are something the next
  run can continue from.
- When the step is done:
  1. Write `steps\{{step}}-report.md` covering: what changed (file by file), how you checked it
     without running anything, what is untested, and what the next step needs to know.
  2. In `PROGRESS.md`, tick the step's box (`- [ ]` becomes `- [x]`) and add the date at the
     **end** of the line, keeping the number right after the box:
     `- [x] {{step}} <step text unchanged> done {{date}}`.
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
