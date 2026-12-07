# Task: write the brief for {{steps_label}} of an approved item

Today is {{date}}. You are in `lab\{{slug}}\`, the sandbox for this approved proposal. The work
is in `{{workdir}}\`{{workdir_note}}.
{{attachments}}
Approved work is built in three phases: an outline of the whole project (`PLAN.md`), then a brief
before each step or group of steps, then the steps themselves. You write the brief for
**{{steps_label}}**:

{{step_lines}}

A less capable model then writes the code for each step from your brief, one step per run, with
little thinking time, so it builds what the brief says instead of re-deciding it.

1. Everything you need from `PLAN.md` and `PROGRESS.md` is under "Context" at the end; don't
   read those two files. Read {{previous_report}}and the code in `{{workdir}}\` that these steps
   use or change. Read `PROPOSAL.md` only for what the context leaves open; the user's lines
   under "Your notes" override the rest. Think about these steps only. If these steps build or
   change anything the user sees and `DESIGN.md` exists, read it and look at
   `design\mock-desktop.png` and `design\mock-phone.png`: decide every screen detail in its terms
   (its colours, type, parts, pictures and motion, never new ones), and list `DESIGN.md` with the
   sections that apply, and the pictures, under "Read first".
{{draft_note}}
2. Write `{{brief_file}}` in the format below, with one `## Step NN` section per step. Change no
   other file except as point 4 allows. Don't write the code.
3. **Decisions, not code.** Decide everything the coder would otherwise have to guess: names,
   signatures, data shapes, behaviour, edge cases, tests. Write them in plain words. Code belongs
   only where words would be less exact: function signatures, a table schema, a file format, an
   example input and output. No function bodies; the coder writes those.
4. **Short.** For one step, about 60 to 150 lines. For a group, write what the steps share once,
   then about 30 to 80 lines per step, fewer for the easiest. Within that, leave the coder no room
   to go wrong. Write the steps in order, saving after each one. If the
   outline doesn't fit the code that exists, follow the code and say so in the brief. If a step
   can't fit in about 600 new lines, brief its core and say what is left for a later step. If a
   step can't be done without the user (a decision only they can make, or anything outside this
   folder), read `PROGRESS.md`, set `State: BLOCKED`, add a `## Question for you` section with one
   clear question, and stop.
5. Write the file early and improve it, rather than composing it all in your head first: a run
   that thinks for a very long time without writing is stopped, and its thinking is lost.
6. Reply with one sentence.

```markdown
# Brief: {{steps_label}}

## Read first
The existing files and functions the coder must read and use, with what each is for here.

## Shared by these steps
(Only for a group.) Types, names and rules all its steps use.

## Step NN: <the step's text>
### Goal
What works after this step that didn't before.
### Files
Each file to create or change, and what goes in it.
### Interfaces
Each public function, class and constant: its signature, one line on what it does, and the
errors it raises.
### Behaviour
The rules and edge cases, decided: what happens on empty input, on errors, on limits.
### Tests
Each test by name, and what it asserts. Fakes and fixtures they use.
### Not in this step
What to leave alone, and traps to avoid (for example code that must not be rewritten).
```

## Context

{{context}}

{{rules}}
