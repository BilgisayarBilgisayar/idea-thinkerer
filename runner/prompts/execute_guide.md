# Task: write the guide book for an approved proposal

Today is {{date}}. You are in `lab\{{slug}}\`, the sandbox for this approved proposal. The work is
in `{{workdir}}\`{{workdir_note}}.
{{attachments}}
Write `GUIDE.md`: the user's guide to the finished product, from their side. The user reads it
before anything more is built and approves it, so that they know exactly what they will get when
the last step is done. They may also edit it later to change what gets built, so it is the
agreement between the user and the build.

1. Read `PROPOSAL.md` (the user's lines under "Your notes" override the rest), `PLAN.md` and the
   step list in `PROGRESS.md`. {{built_note}}Don't read the code unless a report leaves something
   the guide must state unclear.
{{guide_draft}}
2. Describe only what the proposal and the plan say will exist. Don't invent features. Where they
   are silent or vague about something the user will meet (for example how a choice is made, what
   a screen shows, what happens on an error), don't guess: list it under "Open questions for you".
3. Write for the user, in plain words: what they see, tap, type and get, not how the code works.
   No code, no file paths except the ones the user needs (where to find the app, where data is).
4. About 150 to 300 lines, in this format:

```markdown
# Guide: <the product's name>

## In short
Two or three sentences: what it is and what it does for you.

## What you'll have
Each part you'll use (for example a program on the laptop, a page on the phone, a browser
extension) and where it runs. Say plainly whether there is a phone app, and if not, how the phone
is used. For each part with screens, list its screens and what each one is for.

## Setting it up (once)
Numbered, in order: what you install, sign up for, or type in. Say what costs money (if anything).

## Everyday use
Walkthroughs of the main things you'll do, each as numbered steps from your side ("Open …, tap …,
you see …, choose …"), including how you make the choices that matter (what to watch, what to
download, which version, and so on).

## Every feature
Each feature: what it does, where you find it, how you use it, and its step numbers ("steps 12–16").

## What it won't do
The limits and things left out on purpose.

## Your data
What it stores, where, and what leaves the PC, to whom.

## When something goes wrong
The likely problems and what you'll see and do.

## Open questions for you
Each decision or detail the plan leaves open, as a question. You answer them by editing this guide.
```

5. This guide settles what the product does. How it looks comes last: once every function is built
   and the user has tried the app, they pick one of three looks, and the Look steps style it. So
   don't write about colours or styling, and don't design anything.
6. Write `GUIDE.md` early and improve it, saving as you go. Change no other file.
7. Reply with one sentence.

{{rules}}
