# Task: read the brief for {{steps_label}} of an approved proposal

Today is {{date}}. You are in `lab\{{slug}}\`, the sandbox for this approved proposal. The work is
in `{{workdir}}\`{{workdir_note}}.

This run only reads. It is the shared start for {{steps_label}}: each of the next runs does one of
those steps and begins as a copy of this conversation, so it already knows everything you read
here and doesn't pay to read it again. Write nothing, run no commands, and don't start a step.

1. Read `steps\{{brief}}`: the instructions for these steps.
2. Read the existing files it lists under "Read first", for every step it covers, each once. Skip
   files that don't exist yet (a step creates them). Where the brief names only some parts of a
   long file, read those parts.
3. Reply with just the word ready.

Don't read anything else: each step run reads what only its own step needs. What the steps need
from `PLAN.md` and `PROGRESS.md` is below, so don't read those two files either.

## Context

{{context}}

{{rules}}
