# Step 06 report: apps

## Built
- `v2\thinkerer\store\apps.py` (421 lines; the brief guessed 550): `App`, `AppError`, `KINDS`, `NAME_RE`,
  `RESERVED`, `read_projects`, `projects_problem`, `valid_name`, `taken_names`, `name_from_title`,
  `app_dir`, `load_app`, `save_app`, `apps`, `toml_value`, `set_project_value`, `add_project`, `set_folder`.
- `Context.load` now reads `[projects]` with `apps.read_projects`; `context._read_projects` is gone.
- `tests\test_apps.py` (28 tests; F002 is named by the `set_project_value` tests). Whole suite: 254 tests, all
  pass on three runs, including `test_types.py` (`mypy --strict` over `v2\thinkerer\`, no errors).

## v1 code reused and why
- `set_project_value` and `toml_value` from `rules.py`: v1's tests pin the line-by-line edit (comment kept, key
  added after the last key, array replaced whole, line ends kept). Changed: it takes `ctx`, locks
  `projects-toml`, handles a BOM, writes with `files.write_bytes`, refreshes `ctx.projects`, raises `AppError`,
  and its read-back now also checks that nothing but that key changed (v1 checked only the key).
- `NAME_RE`, `RESERVED` from `intake.py`; `taken_names` follows its `projects\`, toml and `copies\` check.
- `add_project` follows `webui.register_app`'s toml block, with JSON quoting instead of single quotes.

## Calls the brief didn't settle
- `read_projects(ctx_or_path)` takes a `Context` or the `Path` of `projects.toml` itself (Context.load has no
  ctx yet).
- `_claude` is not a valid name (it starts with `_`) but SPEC 3.3 makes it an app, so `save_app`, `add_project`
  and `app_dir` accept it; `valid_name` still refuses it (nobody can name a new app that).
- `add_project` refuses a name already in `projects.toml` in any case, and a name that matches a `projects\` or
  `copies\` folder only in another case. A folder spelled exactly the same is allowed: the approval flow makes
  `projects\<name>\` first and registers after, so refusing it would make registering impossible.
- `add_project` makes `projects.toml` if it is missing; a file that is there but broken is refused.
- `set_folder` needs the project to be registered already (it calls `set_project_value`); a new section goes
  through `add_project`. Neither call nests the other's lock.
- `load_app` returns None for an unknown `kind` too, and takes the toml's `privacy` and `path`; `title` falls
  back to the name; `apps()` skips an app whose `app.json` is broken and which has no toml entry, and lists one
  with a toml entry as `your_folder`.
- `apps()` matches an `app.json` folder and a toml section by exact name.

## Left
- Nothing for this step. Not committed.
