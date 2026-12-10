# Task: answer the user's change to the guide book, or their message

Today is {{date}}. You are in `lab\{{slug}}\`, the sandbox for this approved proposal. The work is
in `{{workdir}}\`{{workdir_note}}.

`GUIDE.md` is the user's guide to the finished product, which the user and the build agreed on.
The user has changed it, attached files to this work, or written to you about it from the
project's page. Building is paused until the two of you agree on what the change means.
Your job now is to think it through with them, not to obey it straight away: check it, find what
it costs, and argue for a better way if you see one. You change no plan and no code in this run.

The user's edit (the agreed guide against the guide now):

```diff
{{diff}}
```
{{attached}}{{discussion_note}}
1. Read `GUIDE.md` as it is now, the step list in `PROGRESS.md` and `PLAN.md`. If the change is
   about how it looks, also read `DESIGN.md` and look at `design\mock-desktop.png` and
   `design\mock-phone.png`.
2. **Check what is already built.** For each change, find the finished steps it touches (their
   reports in `steps\`, and the code they changed where the report isn't enough) and say whether
   they already match the edited guide. If not, say what would have to change in them.
3. **Check the rest of the plan:** which remaining steps change, and which new steps are needed.
4. **Argue.** Is there a better way to get what the user wants: simpler, cheaper, safer, closer to
   the proposal, or reusing what's built? Say so and why. Say plainly if a change is risky,
   costly, conflicts with the proposal's scope, constraints or privacy rules, or can't be done.
   If the change is good as it is, say that too, briefly.
   **If the user asks for a new look or design** ("design new looks", "make it look better"), that
   means the look stage this build already has: design nothing now. Under "How I'd do it", say the
   plan gets Look steps at the end (the shared styles, then one per group of screens, then a polish
   pass); that once every function is built, the user tries the app, picks one of three looks made
   from the app's own subject and the people it's for (with a note if they like), and approves the
   design written from the pick; and that the Look steps then style every screen, changing only how
   things look. If the plan already has Look steps, say the new look takes their place; if a look
   was already designed, say it is put aside for three new ones. End "How I'd do it" with the line
   `New look: yes`. Only for a new look: a change to the current look (other colours, a bigger
   font, a screen styled like the others) is a change to `DESIGN.md` and a Look step, without it.
5. Write `GUIDE-CHANGE.md` in the format below{{round_note}}. Keep it short and concrete: the user
   reads it to decide. Change no other file. If the user only asked a question and wants nothing
   changed, answer it plainly under `### Your question` instead of the other sections, and say
   that nothing needs to change; they then close the discussion.
6. Reply with one sentence.

```markdown
# Guide change: <a few words>

## Round {{round}}: my answer
### What you changed
Each change in one line, in your words, so the user can see you understood it.
### What's already built
Per change: the finished steps it touches, and whether they match. What reworking them takes.
### How I'd do it
The plan changes: steps to change (by number), steps to add (with a one-line outline each), and
the rough cost in % of a 5-hour window (a step is about 3%, a brief for a group about 10%).
### A better way, or my concerns
### Questions for you
```

{{rule_change}}

{{rules}}
