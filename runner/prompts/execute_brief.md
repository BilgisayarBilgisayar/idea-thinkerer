# Task: write the brief for step {{step}} of an approved item

Today is {{date}}. You are in `lab\{{slug}}\`, the sandbox for this approved proposal. The work
is in `{{workdir}}\`{{workdir_note}}.

Approved work is built in three phases: an outline of the whole project (`PLAN.md`), then, before
each step, a brief that details just that step, then the step itself. You write the brief for
**step {{step}}**: "{{step_text}}". A less capable model then writes the code from your brief, with
little thinking time, so it builds what the brief says instead of re-deciding it.

1. Read `PROGRESS.md` (especially "Notes for the next run"), then in `PLAN.md` the "Conventions"
   and "Shared design" sections and `## Step {{step}}`. Read the report of the step before this
   one in `steps\`, and the code in `{{workdir}}\` that this step uses or changes. Read
   `PROPOSAL.md` only for what those leave open; the user's lines under "Your notes" override the
   rest. Think about this step only.
2. Write `steps\{{step}}-brief.md` in the format below, and change no other file except as
   point 4 allows. Don't write the code.
3. **Decisions, not code.** Decide everything the coder would otherwise have to guess: names,
   signatures, data shapes, behaviour, edge cases, tests. Write them in plain words. Code belongs
   only where words would be less exact: function signatures, a table schema, a file format, an
   example input and output. No function bodies; the coder writes those.
4. **Short.** About 60 to 150 lines. Within those, leave the coder no room to go wrong. If the
   outline for this step doesn't fit the code that exists, follow the code and say so in the
   brief. If the step can't fit in about 600 new lines, brief the core of it and put the rest
   under "Notes for the next run" in `PROGRESS.md` for a later step. If the step can't be done
   without the user (a decision only they can make, or anything outside this folder), set
   `State: BLOCKED` in `PROGRESS.md`, add a `## Question for you` section with one clear
   question, and stop.
5. Write the file early and improve it, rather than composing it all in your head first: a run
   that thinks for a very long time without writing is stopped, and its thinking is lost.
6. Reply with one sentence.

```markdown
# Brief: step {{step}}: <the step's text>

## Goal
What works after this step that didn't before.

## Read first
The existing files and functions the coder must read and use, with what each is for here.

## Files
Each file to create or change, and what goes in it.

## Interfaces
Each public function, class and constant: its signature, one line on what it does, and the
errors it raises.

## Behaviour
The rules and edge cases, decided: what happens on empty input, on errors, on limits.

## Tests
Each test by name, and what it asserts. Fakes and fixtures they use.

## Not in this step
What to leave alone, and traps to avoid (for example code that must not be rewritten).
```

{{rules}}
