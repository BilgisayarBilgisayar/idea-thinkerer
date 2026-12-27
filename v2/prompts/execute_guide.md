# Task: write the guide book for an approved proposal

Today is {{date}}. You are in the folder of this approved proposal. The work is in
`{{workdir}}\`{{workdir_note}}.
{{attachments}}
Write `GUIDE.md`: the user's guide to the finished product, from their side. The user reads it
before anything more is built and approves it{{with_map}}, so that they know exactly what they
will get when the last step is done. It is the agreement between the user and the build: when they
want something changed later, they say so in the conversation or on the map, and the run that
answers them changes this guide with the plan.

1. Read `PROPOSAL.md` (the user's lines under "Your notes" override the rest), {{read_map}}`PLAN.md`,
   and the step list in `PROGRESS.md` with its "Notes for the next run": they hold the user's answers
   to a check's questions, which the guide follows. {{built_note}}Don't read the code unless a report
   leaves something the guide must state unclear.
{{guide_draft}}{{blocks}}
2. Describe only what the proposal and the plan say will exist. Don't invent features. Where they
   are silent or vague about something the user will meet (for example how a choice is made, what
   a screen shows, what happens on an error), don't guess: list it under "Open questions for you".
3. Write for the user, in plain words: what they see, tap, type and get, not how the code works.
   No code, no file paths except the ones the user needs (where to find the app, where data is).
4. About 150 to 300 lines, in this format:

```markdown
# Guide: <the product's name>

## Before you approve
The 3 to 5 things about the finished product most likely to surprise the user, most surprising
first, a line or two each: what it won't do that they might expect ("There is no phone app: you
use it from the laptop's browser"), what they must do, install or pay for, what leaves the PC.
Nothing important may be left for them to find somewhere further down.

### What you agree to
The lines of step 7.

## In short
Two or three sentences: what it is and what it does for you.

## What you'll have
Each piece you'll use (for example a program on the laptop, a page on the phone, a browser
extension) and where it runs. Say plainly whether there is a phone app, and if not, how the phone
is used.

## Setting it up (once)
Numbered, in order: what you install, sign up for, or type in. Say what costs money (if anything).

## Everyday use
The one or two main things you'll do, each as a short walkthrough from your side ("Open …, tap …,
you see …, choose …"), across the parts. The details of each part belong in its own section.

## What it won't do
The limits and things left out on purpose.

## Your data
What it stores, where, and what leaves the PC, to whom.

## When something goes wrong
The likely problems and what you'll see and do.

## Open questions for you
Each decision or detail the plan leaves open, as a question{{question_part}}. The user answers them
in the conversation.

## Where each promise comes from
A line for each promise of the plan: step 8.
{{feature_sections}}
```
{{part_list}}
5. This guide settles what the product does. Its screens are plain and tidy; picking one of three
   looks comes with a later version of the program. So don't write about colours or styling beyond
   what the plan promises, don't design anything, and don't promise a choice of looks.
6. Write `GUIDE.md` early and improve it, saving as you go. Change no other file.
7. A program made the lines below from the plan and the app's rules. Put them under
   `## Before you approve`, after your own 3 to 5 points, under `### What you agree to`, each as it
   stands; you may explain one in a sentence after it, never change one or leave one out. A guide
   that lacks one is sent back. For a phone app, say below its line what the phone does alone, what
   has to wait for the PC (`## Shared design` of the plan), and what happens to what was typed
   meanwhile.

{{asks}}

8. `## Where each promise comes from` has a line for every promise, so the user can tell what they
   said from what was decided for them.

{{promises}}
{{problems}}
9. Reply with one sentence.
{{manual_part}}
{{rules}}
