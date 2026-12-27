# Task: a throwaway version of {{steps_label}}

Today is {{date}}. You are in a copy of an app's code. Build what the brief below asks for, for these
steps:

{{step_lines}}

This version is thrown away. It only has to make the tests pass: no reports, no tidying, no
documentation.

- You run unattended: nobody answers questions. Where the brief leaves something open, take the
  simplest way, and keep to every name, path and format it fixes.
- Read and write in this folder only. A path in the brief that starts with `app\` or `repo\` means
  this folder. The other files it names (`PLAN.md`, `GUIDE.md`, the audits) aren't here.
- Installed Python programs were copied along: start one by its module (`.venv/bin/python -m pytest`), since
  `.venv/bin/pytest` still names the place it was copied from.
{{rules}}
- Write the tests the brief's "Tests" sections name, and make them pass. Reply with one sentence.

## The brief

{{brief}}
