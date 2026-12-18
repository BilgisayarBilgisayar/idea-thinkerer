# Step 07 report: attachments

## Built
- `v2\thinkerer\store\attachments.py` (409 lines; the brief guessed 400): `folder`, `lock_key`, `load`, `save`,
  `notes_text`, `safe_name`, `clean_path`, `add_files`, `refused_sources`, `check_source`, `skipped_reason`,
  `copy_source`, `remove`, `set_note`, `merge`, `prompt_note`, `AttachError`, v1's constants and error codes.
  `idea_key` is re-exported from `store.ideas`.
- `tests\test_attachments.py` (28 tests). T001-T011, T014, T019 and X039 are each named first in a docstring. Whole
  suite: 281 tests, all pass on three runs, including `test_types.py` (`mypy --strict`, no errors).

## v1 code reused and why
- All of v1's `attachments.py` (constants, `index.json` and `NOTES.md` bytes, `load`, `notes_text`, `check_source`,
  `skipped_reason`, `prompt_note`, the logic of `add_files`, `copy_source`, `remove`, `set_note`, `merge`): its
  tests pin the behaviour, so only the places the brief names changed. v1's cases are rebuilt on `folder(ctx, ...)`.
- `index.json` is v1's bytes (`files.write_json` is the same `json.dumps(indent=1, ensure_ascii=False)`); a test
  compares them.

## Changed from v1 (as the brief says)
- Where: `folder(ctx, idea= | app=, work=)`, every name one safe segment; the writers take `ctx` and hold
  `attachments-<12 hex of the data-relative path>`; `merge` locks both folders in sorted order, no-op on the same folder.
- `safe_name` puts `_` after a device name in the first dot-part (`con.tar.gz` to `con_.tar.gz`).
- `copy_source` skips linked and junctioned subfolders and names `files.safe` refuses; `merge` compares clashes
  without regard to case and skips entries `files.safe` refuses; `remove` refuses a traversal name.
- `refused_sources(ctx)` and `clean_path` as the brief says.

## Calls the brief didn't settle
- `add_files`'s parameter is `uploads`, not v1's `files`: the name `files` is the `store.files` module, which the
  step-04 ast scan recognises by that name.
- `merge` on the same folder returns `[]`.
- A file or folder name in a copied folder that `files.safe` refuses is counted in `skipped` as `"unsafe names"`
  (not dropped silently); the key appears only when it happens.
- `copy_source` removes a half-copied folder if a copy fails midway (v1 left it).
- `clean_path`: mismatched quotes are not a pair and stay (so the path is then probably refused as missing);
  a quoted blank or `""` gives `attach_path`.
- `merge`'s `copytree` uses `symlinks=True` so a link in an attachment is copied as a link, never followed.
- `refused_sources` lists `ctx.code` and `ctx.data` always, and `ctx.code.parent` only when it holds `.git` or
  `runner\idle_runner.py`. A registered project with an empty `path` is left out.
- `remove` looks the name up in `index.json` first, so an unknown or traversal name returns False before any
  path check; a tampered entry whose name `files.safe` refuses also returns False and deletes nothing.

## Left
- Nothing for this step. Not committed. No contradiction with SPEC.md or v1.
