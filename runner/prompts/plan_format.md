`PLAN.md` is the design that later runs follow. They run with much less thinking time, so they
build what this file says instead of re-deciding it. Decide everything that matters here, and be
concrete enough that two different people would write nearly the same code from it.

```markdown
# Plan: <proposal title>

## Conventions
Package and folder layout, naming, error handling, configuration, logging, how tests are written
and run, and any library choices with their reasons. Every step follows this section.

## Shared design
Data model (tables or classes with their fields and types), the main interfaces between modules,
file formats, and the flow of the app, in as much detail as the steps need.

## Step NN: <the step's text from PROGRESS.md>
- **Goal:** what works after this step that didn't before.
- **Files:** each file to create or change, and what it holds.
- **Interfaces:** every public function and class with its signature, a one-line description,
  and the errors it raises; constants and data shapes it introduces.
- **Behaviour:** rules and edge cases to handle, decided here.
- **Tests:** test names and what each asserts.
- **Not in this step:** things to leave for later steps.
- **Size:** estimated new lines (at most about 600, tests included).
```

Write one `## Step NN` section for every step that isn't ticked, numbered as in `PROGRESS.md`.
