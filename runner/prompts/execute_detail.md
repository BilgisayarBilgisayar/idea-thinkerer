# Task: write the detailed design for an approved item's remaining steps

Today is {{date}}. You are in `lab\{{slug}}\`, the sandbox for this approved proposal. The work
is in `{{workdir}}\`{{workdir_note}}.

This item was planned before plans had a design file, so `PROGRESS.md` has only one-line steps.
Write `PLAN.md`: the design that the remaining steps follow. This is the run with plenty of
thinking time. Every step after it runs with less, so take the time to get the design right.

1. Read `PROPOSAL.md` (the user's lines under "Your notes" override the rest where they differ),
   then `PROGRESS.md`, the reports in `steps\`, and the code the finished steps wrote in
   `{{workdir}}\`.
2. Steps already ticked (`- [x]`) are done. Don't change their lines in `PROGRESS.md`, and design
   the remaining steps around the code that exists.
3. You may rewrite the remaining step lines in `PROGRESS.md`: split a step that would need more
   than about 600 new lines (tests included) into two, or merge tiny ones. Number them on from the
   last ticked step, keep the format `- [ ] NN <step>: <files it produces> (about N% of a window)`,
   and keep `State:` as it is.
4. Write `PLAN.md`. Change no other file, and don't change the code.
5. Reply with one sentence.

## PLAN.md

{{plan_format}}

{{rules}}
