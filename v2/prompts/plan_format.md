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

## Language
<the language>: <why this one, in one line>

## Build facts
- Test command: `<the command that runs all the tests>`
- Checker: `<the type check or lint command>`
- Start (page): `<command that starts it>` at http://127.0.0.1:<port>/
- Start (page): `<command that builds it>` makes dist/<name>.html
- Start (windows): `<command that builds it>` makes dist/<name>.exe
- Start (android): `<command that builds it>` makes dist/<name>.apk
- Packages: `<name>` (what for), `<name>` (what for)
- Internet: packages
- Reach: <the files, the network and whatever else the finished app may touch>
- Keys: none
- Use log: use.jsonl

## Promises
- P1: <one thing the user gets>
- P2: It keeps a log of its own use.
- P3: <a promise only the user can judge> (judged by the user)

## Conventions
Package and folder layout, naming, error handling, configuration, logging, how tests are written
and run, and library choices with a one-line reason each. Every step follows this section.

## Shared design
The data model (main tables or classes and their key fields), the modules and how they talk to
each other, file formats, and the main flow of the app. Only what more than one step relies on.

## Step NN: <the step's text from PROGRESS.md>
- **Goal:** what works after this step that didn't before (one or two sentences).
- **Files:** the files it creates or changes.
- **Makes:** `path/or/file.py`, `Name` that later steps rely on.
- **Needs:** `path/or/file.py` (01), `P1` (01), or none.
- **Promises:** P1, or none.
- **Done when:** how a reader can tell the step is finished.
```

A program reads these, and sends the plan back when something is missing:

- **Language:** Rust where speed, real-time work or a single `.exe` matters (heavy computing, simulations, sound),
  Kotlin for Android, TypeScript for pages, Python or MATLAB for data work, Python for small tools.
- **Build facts:** every line is there. A thing that is left out says why: `- Checker: none: <why>`,
  `- Start: none: <why>` (a library). The test command's output has to say how many tests passed: pytest, unittest,
  `node --test`, jest, vitest, cargo, `dotnet test` and `go test -v` do; with any other runner it ends with a line
  `tests: 12 passed, 0 failed, 0 skipped`. One Start line for each form of What you get (for an app that is there already,
  any form); a page has one of the two above: at its address when it has a server, or the file it is when it is one file
  (`true` as the command when nothing builds it). Packages, or `none`. Internet: `none`, `packages` or `open` (then say why; never `open` for a strict app).
  Keys: which, and where they are kept, or `none`. An Android app lists its permissions by their full names in Reach
  (`permissions: android.permission.CAMERA`). A site the build needs beyond the package sites is named on the Internet
  line in backticks. Two more lines only when they apply, both for the guide book: `- Install: <a program that has to
  be installed first, on this PC or in Ubuntu>`, and for an app whose data the runs may not read
  `- Sample: <the shape of a made-up sample of that data>`.
- **A phone works with the PC off.** An Android app has a promise that begins "It works with the PC off", made by a
  step and not "judged by the user", and `## Shared design` says what has to wait for the PC, if anything.
- **The use log.** Every app keeps a log of its own use, as one promise that begins "It keeps a log of its own use",
  with a step that makes it. It keeps which screens and buttons (commands and flag names for a command-line tool),
  when and for how long; that something was typed, never what; no names, contents or paths; at most 1 MB, the oldest
  half dropped. It stays on the user's devices, and the user can look at it, switch it off and delete it in the app.
  Each line is one JSON object, `{"time": <epoch>, "screen": "<slug>", "control": "<slug>"}` and `"typed": true` at
  most, no other key; a slug is 1 to 64 of the characters `a-z0-9_.-`. Build facts name its file, inside the app's
  folder. Two kinds of app say `- Use log: none: <why>` and need no such promise: a library without a user, and a page
  that is one file, since a page opened from disk can't write a file. Never add a server to get a log.
- **Promises:** `P1, P2, ...` without a gap, each in the `Promises:` line of at least one step, or marked
  `(judged by the user)`. No step names one that isn't there.
- **Makes and Needs**, in every step. `Makes:` the paths and names later steps rely on, each in backticks, or `none`;
  a path under `Files:` counts as made too. `Needs:` each in backticks with its step, such as `store.py` (01), or
  `none`: an earlier step must make it, or keep that promise. In a change to an app that exists, a file that is in it
  already is written `path` (there already).

Keep each step section to about 4 to 8 lines. Write one `## Step NN` section for every step that
isn't ticked, numbered as in `PROGRESS.md`, then the `## Brief groups` section described below.

**Checkpoints.** Where several steps must work together, add a checkpoint step, for example
`- [ ] 07 Checkpoint: end-to-end tests for import, matching and picks`. A checkpoint writes tests
that use the pieces of the steps before it together (fakes instead of the network) and fixes the
small mismatches it finds. Place one after each group of steps that forms a working piece, usually
every 4 to 6 steps, and one before the final handover. Not after every step. A build of up to 5
steps needs only one, and the proposal's own last step (a check of the whole app) can be it.
Under "Needs from you", ask the user to run the tests after each checkpoint, since idle runs can't run anything.

**Screens: functions first, the look last** (the user's choice). If the product has screens, plan
every function first, with plain, tidy screens: one shared stylesheet, consistent markup with
classes named by role, every screen and state there and usable, and no effort spent on looks. So
working out the functions never has a design in mind. The pictures the subject has (posters,
covers, photos) are functions too: fetch them from the source the app already uses, store them once
on this PC and show them, with a placeholder, in those plain screens.

Plan **no Look steps** (steps whose text starts with `Look:`): the part of the program that shows the
user three looks and writes the design isn't built yet, and a build with such a step would never
end. What the proposal itself says about the look (light and dark, X and O apart by shape) is a
function, and belongs to the steps that make the screens. An existing project keeps its look: its
screens follow the project's existing styles as they are built.

**Write as you go.** Write `PROGRESS.md` first, then `PLAN.md` section by section, saving after
each one. Don't compose the whole plan in your head before writing anything: a run that thinks
for a very long time without writing is stopped, and its thinking is lost.
