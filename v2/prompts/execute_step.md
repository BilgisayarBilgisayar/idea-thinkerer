# Task: do step {{step}} of an approved proposal

Today is {{date}}. You are in the folder of this approved proposal (`{{slug}}`). The work is
in `{{workdir}}\`{{workdir_note}}.

{{read_first}}{{interrupted}}{{problems}}{{blocks}}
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
- A claim that safety rests on (data, privacy, security, what can't be undone) is tried out in a few
  lines or quoted from its source with the page and the day; one you can do neither for is written
  "not known: take the safer reading".
- Save as you go, so that after each meaningful change the files on disk are something the next
  run can continue from.
{{audits}}{{acceptance}}- When the step is done, write `steps\{{step}}-report.md`. The program then runs the tests and ticks the
  step, so don't tick it yourself. The report has these sections, in this order, each with at least one
  line or `none`:
  - `## Built`: {{report_checks}}
  - `## Calls I made`: each choice you made on your own that the user might want the other way (a
    library, a default, how something behaves, something the brief asked for that you did differently or
    left out), one line each: `- <what you chose> instead of <the other option>: <why>`. Write `- None`
    if there were none. The user can reverse each one from the page.
  - `## Doubts`: what you aren't sure of; one about data, privacy, security or what can't be undone
    starts with `safety`.
  - `## Caught before green`: what the tests or checks found that you had to fix.
  - `## Not tested`: what couldn't be run here, and how the user checks it.
  - `## Ideas this opened`: three lines at most.
  - `## Left undone`
  - `## Tools`
  Then update "Notes for the next run" in `PROGRESS.md`.
- If something unexpected stops the step, you may try up to {{max_alt}} alternative approaches.
  Put each in its own folder (`alt-1\`, `alt-2\`) with a `WHY.md` saying what failed and why this
  approach should work. If they fail too, set `State: BLOCKED` in `PROGRESS.md`, add a
  `## Question for you` section with one clear question, and stop.
- A privacy problem, or a need for anything outside this folder, blocks immediately: set
  `State: BLOCKED` and ask.
- Don't start the next step.
- Reply with two sentences: what you did, and what comes next.

{{rules}}
