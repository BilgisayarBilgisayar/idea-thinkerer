`PLAN.md` is the outline of the whole build. It is phase 1 of three:

1. **The outline (this file):** the whole project at a glance. It fixes what must be the same
   everywhere and what each step is for, groups the steps for their briefs, and leaves each
   step's details out.
2. **A brief per group of steps:** just before a group runs, another run reads this outline and
   the code written so far, and writes detailed instructions for those steps.
3. **The steps:** a run per step writes the code from the brief.

So decide here only what spans steps: the conventions, the shared design, and how the steps fit
together. Don't write function signatures, test lists or edge cases for single steps; the brief
decides those, with the real code in front of it.

```markdown
# Plan: <proposal title>

## Conventions
Package and folder layout, naming, error handling, configuration, logging, how tests are written
and run, and library choices with a one-line reason each. Every step follows this section.

## Shared design
The data model (main tables or classes and their key fields), the modules and how they talk to
each other, file formats, and the main flow of the app. Only what more than one step relies on.

## Step NN: <the step's text from PROGRESS.md>
- **Goal:** what works after this step that didn't before (one or two sentences).
- **Files:** the files it creates or changes.
- **Uses:** what it relies on from earlier steps.
- **Done when:** how a reader can tell the step is finished.
```

Keep each step section to about 4 to 8 lines. Write one `## Step NN` section for every step that
isn't ticked, numbered as in `PROGRESS.md`, then the `## Brief groups` section described below.

**Checkpoints.** Where several steps must work together, add a checkpoint step, for example
`- [ ] 07 Checkpoint: end-to-end tests for import, matching and picks`. A checkpoint writes tests
that use the pieces of the steps before it together (fakes instead of the network) and fixes the
small mismatches it finds. Place one after each group of steps that forms a working piece, usually
every 4 to 6 steps, and one before the final handover. Not after every step. Under "Needs from
you", ask the user to run the tests after each checkpoint, since idle runs can't run anything.

**Screens: functions first, the look last** (the user's choice). If the product has screens, plan
every function first, with plain, tidy screens: one shared stylesheet, consistent markup with
classes named by role, every screen and state there and usable, and no effort spent on looks. So
working out the functions never has a design in mind. The pictures the subject has (posters,
covers, photos) are functions too: fetch them from the source the app already uses, store them once
on this PC and show them, with a placeholder, in those plain screens.

Then end the plan with the **Look steps**, after the last checkpoint of the functions and before
the final report. Each one's text starts with `Look:`, for example
`- [ ] 15 Look: the shared styles, icons and parts` (always the first) and
`- [ ] 16 Look: style the library and detail screens`, one per group of related screens, and the
last `Look: polish every screen against the design`. They form brief groups of their own. They're
built only after the user has tried the working app, picked one of three looks and approved the
design (`DESIGN.md`), and they change only how things look, never what they do. A copy of an
existing project keeps its look: its screens follow the project's existing styles as they are
built, and it gets no Look steps unless the proposal or the user asks for a new look.

**Write as you go.** Write `PROGRESS.md` first, then `PLAN.md` section by section, saving after
each one. Don't compose the whole plan in your head before writing anything: a run that thinks
for a very long time without writing is stopped, and its thinking is lost.
