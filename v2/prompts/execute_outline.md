# Task: outline the remaining steps of an approved item

Today is {{date}}. You are in `lab\{{slug}}\`, the sandbox for this approved proposal. The work
is in `{{workdir}}\`{{workdir_note}}.
{{attachments}}
This item was planned before plans had an outline file, so `PROGRESS.md` has only one-line steps.
Write `PLAN.md`: the outline that the remaining steps' briefs work from. This run sees the whole
project, so get its shape right and leave each step's details to its brief.

1. Read `PROPOSAL.md` (the user's lines under "Your notes" override the rest where they differ),
   then `PROGRESS.md` and the reports in `steps\`. Look at the code the finished steps wrote in
   `{{workdir}}\` only as far as the conventions and the shared design need; the briefs read it in
   detail later.
2. Steps already ticked (`- [x]`) are done. Don't change their lines in `PROGRESS.md`{{map_ticked}}.
3. You may rewrite the remaining step lines in `PROGRESS.md`: split a step that would need more
   than about 600 new lines (tests included) into two, merge tiny ones, and add checkpoint steps.
   Number them on from the last ticked step, keep the format
   `- [ ] NN <step>: <files it produces> (about N% of a window)`, and keep `State:` as it is. If
   you renumber, update the step numbers under "Needs from you" to match.
4. Write `PLAN.md`, ending with its `## Brief groups` section. Change no other file{{map_except}}, and
   don't change the code.
5. Reply with one sentence.

{{map}}
## PLAN.md

{{plan_format}}

{{rules}}
