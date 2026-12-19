# Step 20 report: Phase descriptors

## Built
- `v2\thinkerer\engine\phases.py` (about 290 lines, passes `mypy --strict`): `RunSpec` and `RunResult` (v1's `claude_run`
  fields in v1's order, plus `lane` and `player`), `Settled`, `RunSetup`, `Phase`, `Registry` and `REGISTRY`,
  `PLACEHOLDERS`, `WRAP_UP_MESSAGE`, `render_prompt`, `app_principles`, `protected`, `model_for`, `effort_for`,
  `build_spec`, and the work folder's file names as constants. Nothing in it writes a file or reads a clock.
  - `render_prompt(ctx, name, **values)` is v1's, reading `ctx.code\prompts\`. It fills the placeholders in one pass, so
    a value holding `{{x}}` stays as it is; a missing value raises `ValueError("prompt <name>: no value for a, b")`
    (sorted); `rules` defaults to `rules.md` plus the app principles, `template` to `proposal_template.md`, `ui_guide`
    to `ui_guide.md`, each read only when the template uses it and the caller gave none. `pictures` is the caller's.
  - `protected(work_dir, workdir, allow=, design=, map_ok=)` gives v1's `lab_protected` list in v1's order for a v2 work
    folder, with `players.json` added after `rules.json`. The council's names stay.
  - `build_spec` makes the `RunSpec` in one place (kind from the task; prompt, cwd, tools and rules from the phase and
    its setup; protected from the setup's work folder; model and effort from `model_for` and `effort_for` unless given;
    `meta` with title, app, work, phase, step, cost_key, player).
- `v2\prompts\`: v1's `runner\prompts\` copied byte for byte (50 files, checked with `cmp`). All 104 placeholders they use
  are exactly v1's known list.
- Tests: `v2\tests\test_phases.py` (29 tests). Docstrings name F004, F007, F008, R035, R036, S004, S010 and S037 first.
  They cover: every template renders when given every value; v1's missing-value, full-value and cover-picture cases;
  defaults read only when used and a missing file for them; a missing template named; values never rendered again;
  UTF-8 and line ends kept; the app principles (none, blank, heading only, not UTF-8); the list of placeholders equals
  what the files use; `protected` equals v1's list written out (plus `players.json`) for every flag, has no repeats,
  keeps a `repo\` code folder's own `.git`, and an `allow` of a name that isn't a written one frees nothing; model and
  effort cases (more than one failed try, other roles, a missing role, empty retry model, bad effort values); the two
  records' fields in v1's order; the registry's order, repeat and unknown name; `build_spec` with every setup field,
  with and without a work folder, a work folder without its code folder, no list shared between two specs.
- Acceptance: `python -m unittest acceptance.test_step20` from `v2\tests\`: Ran 11 tests, OK (none skipped).
- Whole suite (`python -m unittest discover -s v2\tests` from the worktree root): Ran 789 tests, OK (skipped=12: the
  acceptance files of steps 21-30 that wait for their reports, and the symlink test).

## v1 code reused and why
- `render_prompt`, `app_principles` (`idle_runner.py`), `lab_protected` (now `protected`), `execute_model` (now
  `model_for`) and the `RunSpec`/`RunResult` fields (`claude_run.py`) are v1's logic, kept so SPEC 10's shadow comparison
  sees the same prompts and protected lists. Rewritten: typing, `Context` instead of module constants, single-pass
  filling, the work folder's names as constants here (v1 imported them from `rules`, `lab`, `investigate`, `manual`,
  `maps`, `shots`, `council`, `buildenv`, which v2 doesn't have yet; `store.attachments.ATTACH` is imported).
- `v2\prompts\` is v1's files unchanged; the flow steps reread and change their own templates later (SPEC 4.6).

## Calls the brief didn't settle
- **Defaults are read only when used.** v1 read `rules.md`, `proposal_template.md` (and `ui_guide.md` when used) for every
  prompt; v2 reads each only when the template holds its placeholder and the caller didn't give a value. The text is
  the same; a fake code folder without those files works for a template that doesn't use them.
- **Filling is one pass** (silent question 2). In v1 the values were replaced one after another, so a value holding
  `{{x}}` could be filled by a later key; v1 only checked `rules` and `template` for placeholders. Now nothing is
  rendered twice. The real `rules.md`, `proposal_template.md` and `ui_guide.md` hold no placeholder, so no prompt changes.
- **App principles with only a heading** (`# Principles` and nothing else) add nothing; v1's pattern needed a newline
  after the heading, so v1 would have added the heading text itself. A file that isn't UTF-8 adds nothing.
- **A setup with a `work_dir` must name its `workdir`** (`build_spec` raises `ValueError`): without it the code
  folder's `.git` (`app\` or `repo\`) couldn't be protected, and guessing `app\` would leave a `repo\` unprotected.
  A setup with no work folder gets an empty protected list.
- **`PROPOSAL.md` and `patches\*` stay protected** (v1's list), since SPEC 3.2 says a work folder holds "the same files as
  v1 inside"; the acceptance test doesn't list them but doesn't forbid them.
- **`model_for` treats an empty model as absent**: `[models] <role>` empty falls back to `[models] execute`, and an empty
  `execute_retry` keeps the step on `execute` (v1 only handled a missing or empty `execute_retry`).
- **`effort_for` returns `None`** for a value that isn't non-blank text. In `build_spec`, an empty `model` or `effort`
  argument counts as not given (v1's `opts.model or ...`).
- **Meta `step` is `task.step`** (an int, 0 when the task has none); `app`, `work` may be `None`.
- **`RunSpec`/`RunResult` are defined in `phases.py`**, since the later acceptance tests import `RunSpec` from there.
  `RunSpec.meta` is `dict[str, Any]`, `denials` and `commands` are `list[Any]` (v1 left them bare).
- `AUDIT_SHELL_ALLOW` (step 29's) isn't here; step 29 adds it.

## Left
- No phase is registered (`REGISTRY` is empty): the flows fill it from G4. `Phase.cost`, `due`, `checks`, `job` and
  `settle` are only carried here; the queue (step 21) and the pass use them. Not committed. No contradiction with SPEC.md
  found (it sketches `Phase` with `Work`; the brief's call 1 moved the callables to the task and SPEC 5.4 is otherwise
  followed).

## Tools
- Python 3.13.15; mypy 2.5.0. No packages installed.
