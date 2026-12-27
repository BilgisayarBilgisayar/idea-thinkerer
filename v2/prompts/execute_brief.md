# Task: write the brief for {{steps_label}} of an approved item

Today is {{date}}. You are in the folder of this approved proposal (`{{slug}}`). The work
is in `{{workdir}}\`{{workdir_note}}.
{{attachments}}{{problems}}
Approved work is built in three phases: an outline of the whole project (`PLAN.md`), then a brief
before each step or group of steps, then the steps themselves. You write the brief for
**{{steps_label}}**:

{{step_lines}}

A less capable model then writes the code for each step from your brief, one step per run, with
little thinking time, so it builds what the brief says instead of re-deciding it.

1. Everything you need from `PLAN.md` and `PROGRESS.md` is under "Context" at the end; don't
   read those two files. {{audits_read}}Read {{previous_report}}and the code in `{{workdir}}\` that
   these steps use or change. Read `GUIDE.md` (the guide book the user approved) and `PROPOSAL.md`
   only for what the context leaves open; the user's lines under "Your notes" override the rest.
   Think about these steps only.
   - **Look steps** (their text starts with `Look:`): read `DESIGN.md` and look at
     `design\mock-desktop.png` and `design\mock-phone.png`. Decide every screen detail in its terms
     (its colours, type, parts, pictures and motion, never new ones), and list `DESIGN.md` with the
     sections that apply, and the pictures, under "Read first". These steps change only how things
     look: say so in each step, and name the ids, names and hooks the code and tests rely on, which
     must stay as they are.
   - **Other steps that build screens:** plain and tidy, as the plan's conventions say: the shared
     stylesheet, markup named by role, every state there and usable, and no effort on looks, which
     the Look steps add at the end. A copy of an existing project follows its existing styles; if
     it has a `DESIGN.md`, decide screen details in its terms as for Look steps.
{{draft_note}}{{blocks}}
2. Write `{{brief_file}}` in the format below, with one `## Step NN` section per step. Change no
   other file except as point 4 allows. Don't write the code.{{map_code}}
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
5. **What a program checks** after you, and sends the brief back for:
   - its second line is `Recipe {{recipe}}`;
   - every step above has its `## Step NN` section with all the headings of the format;
   - in the format's "Silent questions", each line is answered in a few words, or `n/a`, in place of
     its hint in `< >`. In a group, what holds for every step can stand once under
     `## Shared by these steps` instead. `Look:` steps have none;
   - a web address outside this PC has a day (`YYYY-MM-DD`) on the same line: the day of the quote.
6. **What is claimed is quoted.** A claim that safety rests on (data, privacy, security, what can't
   be undone) is tried out or quoted from its source with the page and the day, and so is every point
   where a step depends on how another program behaves. You have no shell and no web access: quote
   the code or a document that is in this folder, and for anything else write
   "not known: take the safer reading", and decide the step that way.
7. Write the file early and improve it, rather than composing it all in your head first: a run
   that thinks for a very long time without writing is stopped, and its thinking is lost.
8. Reply with one sentence.{{acceptance}}

```markdown
# Brief: {{steps_label}}
Recipe {{recipe}}

## Read first
The audits of the folders these steps change or use (`{{workdir}}\.claude_audits\<folder>\AUDIT.md`,
if there are any), then the existing files and functions the coder must read and use, with what
each is for here.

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
Each test by name, and what it asserts. Fakes and fixtures they use. These tests decide when the
step is done, whoever builds it (Claude or Gemini), so include the ones that try to break it: for
code that deletes, moves or overwrites files or builds a path from input, hostile input (`..`, an
absolute path, a case-only difference, a symlink, the app's own folder); for every retry or loop,
the failure path (an error, an empty reply, a limit) and what stops it.
{{questions}}### Not in this step
What to leave alone, and traps to avoid (for example code that must not be rewritten).
```

## Context

{{context}}

{{rules}}
