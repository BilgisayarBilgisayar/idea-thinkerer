# Step 04 report: the inbox

## Built
- `v2\thinkerer\store\ideas.py` (about 250 lines): `parse_inbox` (only `## Your ideas`, BOM and CRLF safe),
  `load_inbox`, `idea_key`, `add_idea`, `change_idea`, `links`, `link`, `edit_idea`, `slugify(text, default)`,
  `unique_slug` (case-insensitive), `taken_stems`, `IdeaError`; also `section_bounds` and `append_to_section`
  (add_idea needs them; step 05 uses them too, same signatures).
- `Context.lock(key, *, timeout, stale_after)` in `context.py`: key checked by `[A-Za-z0-9_.-]{1,160}`, no leading
  dot and `files.safe` (ValueError otherwise); lock files in `state\locks\`.
- `tests\test_ideas.py` (parse, slugs, add/change, links, `edit_idea`, `Context.lock`); `tests\test_files.py`'s
  `OnlyFilesWrites` narrowed: `files.write_text` / `files.write_bytes` pass, any other receiver is still caught
  (two new tests). Whole suite: 195 tests, all pass.

## v1 code reused and why
- `slugify`, `unique_slug`, `idea_key`, `section_bounds`, `append_to_section`, `add_idea` and `change_idea`:
  v1's code, because its tests pin it; changed only for `project` -> `app`, the one section, the BOM and the
  case-insensitive `unique_slug`. `edit_idea` follows `webui.post_idea_edit` without the page parts.

## Calls the brief didn't settle
- `Context.lock` makes `state\locks\` before checking the key with `files.safe`: on Windows `safe` resolved a
  not-yet-existing folder differently from an existing one and two threads racing on the first lock failed with
  "path leaves the root". A refused key (device name) can therefore leave an empty `state\locks\`.
- `link` creating a new entry without a `proposal` raises ValueError (nothing to keep); with an existing entry
  `app=None` means "leave as it is", so an app can't be cleared by `link`. Entries read from v1 without `app` get
  `"app": null` on the next `link`.
- `change_idea` keeps a trailing `\r` on the changed line, so it also works on un-normalized CRLF text.
- `edit_idea` writes nothing when the text is unchanged; a missing `inbox.md` is refused with the same sentence as
  a linked line. It moves attachments and the timeline with `shutil.move` under the inbox lock only (step 07's
  attachment lock doesn't exist yet).
- `taken_stems` lists every `*.md` file (case-insensitive suffix) of the proposals folders, `_*` included.
- No `add_to_inbox(ctx, ...)` (read, `add_idea`, write under the lock) was in the brief; the page step that adds
  ideas has to hold `ctx.lock("inbox")` itself or add it then.

## Left
- Nothing for this step. Not committed.

## Fixed in review (Claude, 2026-12-18)
Step 04's two-thread `link` test found two bugs in step 02's `files.lock` (the commit of step 04 went out
with this test failing; this commit fixes it):
- An unreadable lock (a file just created, not yet written) was judged by its mtime against the injected
  clock; with a test's fixed clock it looked stale and a held lock was taken over. The mtime is now
  compared with the real clock.
- On Windows, releasing failed for an instant when a waiter was reading the lock file, and the error was
  swallowed, leaving the lock with a live PID until every waiter timed out. The release now retries
  (`_release`, up to about a second). `test_files` pins it; the old mtime test now ages the file instead.
The whole suite then passed 38 runs in a row.
