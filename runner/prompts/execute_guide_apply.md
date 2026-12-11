# Task: change the plan to match the guide the user agreed to

Today is {{date}}. You are in `lab\{{slug}}\`, the sandbox for this approved proposal. The work is
in `{{workdir}}\`{{workdir_note}}.
{{attachments}}
The user edited `GUIDE.md` (or attached files to this work), and you discussed the change in
`GUIDE-CHANGE.md`. The user has now agreed: apply what the discussion settled on (your last "How
I'd do it", as changed by the user's last reply, which wins where they differ). Don't write code.

1. Read `GUIDE-CHANGE.md`, `GUIDE.md`, `PLAN.md` and `PROGRESS.md`. A `### Rule change` section
   there isn't yours to apply: the user decides it on the idea's page.
2. Update `PLAN.md`: the outlines of the remaining steps, new steps where they belong (including
   steps that rework finished parts so they match the guide), and `## Brief groups` for any steps
   you changed or added.
3. Update the step list in `PROGRESS.md` to match. **Never untick, remove or reword a finished
   (`- [x]`) step.** You may change, reorder, remove or add unfinished steps; number them on from
   the last finished step without gaps, each with its "(about N% of a window)" estimate.{{map_keep}}
4. Update `GUIDE.md` so it describes the agreed result, keeping the user's wording where it stands,
   and remove the open questions that are now answered.
5. If `DESIGN.md` exists and the change touches how it looks (a new screen, other colours, other
   pictures), update `DESIGN.md` and `design\mock.html` to match, as "How it looks" below
   describes. If there is no `DESIGN.md` yet, don't write one: the look is designed later. New
   function steps go before the Look steps (those whose text starts with `Look:`), which stay last
   and must cover every screen. **If the agreed change asks for a new look** and the plan has no
   Look steps (or all of them are ticked: a look was already applied), add them at the end, before
   the final report, in a brief group of their own: `Look: the shared styles, icons and parts`,
   then one `Look: style the … screens` per group of related screens, then
   `Look: polish every screen against the design`. Unticked Look steps already there are replaced
   by these. Don't design anything, and don't change `DESIGN.md` or the mock: when the discussion
   ends with `New look: yes`, the runner puts the old design aside, and the user picks one of three
   new looks once the functions are built.
6. Under "## Notes for the next run" in `PROGRESS.md`, add one line saying what changed and why.
7. Reply with one sentence.

{{ui_guide}}

{{rules}}
