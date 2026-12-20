# Step 26 report: Shared starts

## Built
- `v2\thinkerer\engine\bases.py` (about 400 lines, passes `mypy --strict`): `WARM_PROMPT` (v1's), `base_usable`, `same_settings`,
  `fork_changes`, `step_base`, `settle_base`, `keep_warm` and `warm_base` with the signatures of the brief, and the pieces they
  need: `well_formed` (silent question 1), `brief_context` (v1's `lab.brief_context`, which v2 had no home for yet),
  `git_output` (the default `GitFn`), `BASE_WRAP_UP` and `WARM_WRAP_UP` (v1's sentences), `PROPOSAL_TOOLS` (v1's list),
  `BASE_KEY = "base_session"`, `NO_CHANGES`.
- `v2\thinkerer\store\work.py`: `update_item` takes an optional keyword `drop=[...]` (keys removed under the same lock), since a
  base is taken out of `item.json` by removing its key (v1's `item.pop`) and `update_item` could only merge. Nothing else about
  it changed (`test_work` +1).
- Tests: `v2\tests\test_bases.py` (55 tests: v1's `BaseConversationTests` and `test_base_usable` on v2 work folders with a fake
  `run`, temporary transcript folders and a fake git; each docstring names its line first: Q064, R039-R041, R043-R050), and one
  test in `test_work.py`.
- Acceptance: `python -m unittest acceptance.test_step26` from `v2\tests\`: Ran 4 tests, OK (none skipped).
- Whole suite: see the final message.

## v1 code reused and why
- `base_usable`, `same_settings`, `fork_changes`, `brief_context`, `step_base`, `settle_base`, `keep_bases_warm`, `warm_base`,
  `WARM_PROMPT`: v1's rules, titles, notes, wrap-up sentences and the order of the checks, word for word (the shadow comparison
  of SPEC 10 reads them). Rewritten: the work folder is v2's (`projects\<app>\work\<id>\`), `item.json` goes through
  `update_item`'s lock, runs come in as a parameter, records are `store.runs.record`, numbers read from `item.json` are
  checked (RECIPE 8.1), and git is a parameter.

## Calls the brief didn't settle
- **`step_base` takes the step's own `RunSpec`** (the brief's `spec`) and builds the base's spec from it: same tools, model,
  effort, side (Windows or Ubuntu), network, deny, protected, allow and add-dirs (copies, not shared lists), with `kind="base"`,
  `persist=True`, `resume=None`, `shell=False`, nothing writable and v1's wrap-up message. So "reads only what its step may
  read" (R046, question 14) holds by construction.
- **The base's rules text is a keyword `rules`** (default `rules_exec.md` plus `app-principles.md`). v1 put the commands section
  (`commands_rule`, which needs the work's rules and its forms) into it for an Ubuntu step; that belongs to the flow, so the
  pass gives the text. `date`, `slug`, `workdir` and `workdir_note` are made from the work item here (v1's words).
- **Extra optional keywords** beyond the brief's signatures, all for the outside world: `git: GitFn` (on `step_base` and
  `fork_changes`; default runs `git` in the code folder, `None` result when it fails), `roots` (the transcript folders; default
  `activity.default_roots`) on `step_base`, `settle_base`, `keep_warm` and `warm_base`, and `rules`.
- **`keep_warm`'s `settings_of(ctx, work)` returns `(commands, network, deny)`**: whether the work's rules would give a step
  commands in Ubuntu now, and the network and deny rules such a step gets. As v1, the side compared is
  `base.ubuntu and commands`, and the network is compared only for an Ubuntu base. Without it no rules check is made.
- **`titles`** is looked up by the work's `proposal` (v1's key), then its id, then its app; the id when none is there.
- **A step on another player** (`task.player != "claude"`) gets `(None, None)` here as well as from the pass (v1 checked it in
  the caller). A retry (R042, step 45) is not decided here: the caller doesn't call `step_base` on a retry.
- **`base_session` must be well formed to be used or pinged**: a dict with text `brief` and `model`, an `id` matching
  `activity.SESSION_RE` (it ends up in a path) and a `used` time that is finite, not a bool, in `(0, LATEST]`. A malformed one
  is dropped (transcript too, when its id is usable) and the step makes a new base; in `keep_warm` it is dropped without a
  ping. `created` and `last_step` that aren't times count as missing (0, or `created` for `last_step`).
- **`commit` is given to git only when it is 4-64 hex characters**, so a changed `item.json` can't make a git option of it.
  File names from git have a backtick replaced by `'`, since the prompt puts names in backticks.
- **A saved base is still copied for the group's last step** (v1's order: the saved base is looked at before "one step left");
  settling then drops it. A stale `base_session` of another brief is dropped before the one-step check.
- **`settle_base` keeps `used`/`last_step` unchanged** when the result's `ended` isn't a good time, and lists a step run once.
  When the base has no usable `brief`, it is dropped.
- **`warm_base` doesn't catch an exception of `run`** (v1 didn't); a ping record has `target=""`. A failed ping also drops the
  ping's own new session when it differs from the base's. Its tools are `PROPOSAL_TOOLS` (+ `Bash` for Ubuntu) and its protected
  list is `phases.protected(work.dir, code)` with nothing allowed, as v1's `lab_protected` default; the base's `base_session`
  has no field for tools, since "keys as v1".
- **The base's record** has v1's fields (`sandbox_enabled`, `denials` as a count, `ubuntu`, `exit_code`, `reply` 200 characters,
  `stderr` 500) in `extra`; the ping's `reply` is 100 and `stderr` 300 (v1's).
- **The run ids** are `YYYYMMDD-HHMMSS-base` and `...-warm` (the spec's `kind`), valid for `store.runs.ID_RE`.
- **`now`** decides (`base_usable`, `keep_warm`); the brief file's modification time and the base's times are real times, the
  line reading `st_mtime` says `# real time:`.

## Differences from SPEC.md
- None found.

## Left
- Nothing of step 26's list. Step 28's pass gives `run` (a closure over `claude.run` with `before`, `exe`, `ubuntu`, ...),
  `settings_of`, `titles`, the commands `rules` text, and calls `settle_base` with `copy_failed = bool(base) and not
  result.session_id`; it stores the records (the base's before its step's). Not committed.

## Tools
- Python 3.13.15; mypy 2.5.0. No packages installed.
