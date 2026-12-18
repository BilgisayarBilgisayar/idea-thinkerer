# Step 01 report: package and settings

## Built
- `.gitignore`: `v2-data.partial/`, `v2-data.old/` and `v2/local.toml` (first change; `local.toml` itself not created).
- `v2\config.default.toml`: every section and key of v1's `DEFAULTS` with the values of v1's tracked
  `config.toml` and its comments; `costs.outline/group/council_revise` left out; added `models.looks`,
  `effort.looks`, `gemini_effort.check`, `models.reply`, `effort.reply`, `costs.reply`, `[replies] per_window`.
- `v2\thinkerer\`: `__init__.py`, `__main__.py` (nine commands, `NEEDS_FORCE_OR_DRY_RUN`, `TASK_KINDS`, exit 3
  for unbuilt commands), `context.py` (`check_data_root`, `data_root`, `Context`), `config.py` (`load`,
  `whole`, `clamp`, `LIMITS`, `Config.problems`), `store\__init__.py`.
- Tests in `v2\tests\`: `support.py`, `test_main`, `test_context`, `test_config`, `test_sizes`,
  `test_privacy`, `test_features` (report mode). 62 tests, all pass.

## v1 code reused
- `config.whole`, the cap and week limits (10-100 / 10-98, `CAP_TOP` 97) and `_merge`'s section-by-key-by-key rule
  (in `config.load`), so the keep lines Q023, Q025, Q052, Q053, Q084, Q092, Q093 stay as they were.
- v1's `--help` texts and the "need --force or --dry-run" message (with `--ubuntu` added), and its stdout UTF-8 setting.

## Calls the brief didn't settle
- `models.map` and `effort.map` are in v1's `DEFAULTS` but not in its tracked `config.toml`; I added them
  (`opus`, `high`) to `config.default.toml` so the file holds every `DEFAULTS` key.
- `test_privacy` email rule: the domain must be dotted **and end in letters**. v1's `runner\tests\test_buildenv.py`
  line 146 holds a proxy URL (`user:pass@127.0.0.1:3128`) that the brief's "dotted domain" rule would flag.
- `--data` is on `pass`, `web`, `schedule` and `shadow` (the commands that read data). `copy-data`, `migrate` and
  `unmigrate` take `--from`/`--to` and, for now, don't require them (step 03 and steps 85-87 decide); `facts` takes ROOT.
- `--soon` takes only `now`, `ui`, `chain`, `wake`, `message` (anything else exits 2). Abbreviated options are off
  (`allow_abbrev=False`), so `--on` doesn't mean `--only`.
- The reply lane also needs `--target`; `--soon message --only reply` without a target needs `--force`/`--dry-run`.
- Unknown top-level keys of the user's file (outside any table) are kept and noted like unknown sections.
- `unmigrate`'s help and the unbuilt message give `85-86` with an ASCII hyphen.
- `Context.log` uses `field(default_factory=...)` (same value as the brief's default).
- `store\__init__.py` has a docstring only, as `__init__.py` does.

## Left
- `v2\local.toml` is not made (you make it). `with_settings` comes in step 15, the `projects`/`settings` readers move in
  steps 06 and 11 (a comment marks each).
- Nothing in FEATURES.md or PLAN.md was flagged: IDs are unique, every non-drop line is given to exactly one step.
  `test_features` is in report mode (885 lines not yet named).
