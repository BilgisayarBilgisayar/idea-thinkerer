# Step 111 report: Learning from chats and use

## Built
- `flows\learn.py` (796 lines; the brief guessed 380): the notes (`folders`, `collect`, `paste`, `clean`), the points
  that wait (`waiting`, `keep`, `delete`), the use logs (`sum_use`, `use_text`) and `upkeep`. No flow yet.
- `prompts\gemini_notes.md`, the brief's text word for word (compared by a program).
- `rules.folded` and `rules.said_in`, moved out of `approval.py`, which now uses them.
- `[learn] chats`, `use`, `never` in `config.default.toml`, with the clamp kind `texts` in `config.py`.
- `learn.json`, `learn_seen.json` and their set-aside files in `copy_data.STATE_NAMES`.
- `registry`: `learn` in `NOT_FLOWS` and `learn.upkeep` in the pass's hooks (only when the hooks take every flow).
  Step 112 gives `learn` a flow and takes both out again, and the name in `test_registry.py`.
- `wishes.known` gets `use_text`.
- `tests\support.py`: `learn.home` raises. `tests\test_learn.py`: 63 tests.
- Existing tests changed, both where the brief changes the behaviour: `test_config.py` (values of the new kind) and
  `test_registry.py` (the list of modules without a flow has `learn`).

## Calls I made
Ruled by the coordinator after the first build:
- **Every folder above a strict app's own folder is barred**, by its exact name, in all spellings, to the drive's root,
  with no exception. So chats opened in a folder that holds projects, or in the home folder when a strict app lies under
  it, give no notes. The data folder stays barred with all below it (SPEC 3.1: it stands outside every git worktree).
- The fetched page, saved by the tool under `.claude`, and my search of it: no problem (my own download of a public
  page).
- Accepted: `autoMemoryDirectory` in another settings scope, a strict app that was removed or renamed, a note that
  names it by another name. A point is shown to nobody but the user, and no run gets it before Keep.
- Accepted: points that wait when an app turns strict go at the next look, and `keep` refuses them already. What was
  kept before stays in `about-me.md`; the page with the Strict switch will say so.
- Accepted: looking for `.git` in and above a strict app's folder. Nothing of it leaves the function.

Which folders and lines are left alone (each only leaves out more than the brief does):
- **The repository's root.** The memory page (looked up 2026-12-26) says the folder name "is derived from the git
  repository, so all worktrees and subdirectories within the same repo share one auto memory directory". A strict app
  inside a larger repository, or one that is a worktree, has its notes under a name with nothing of the app in it. So
  the root of its repository (a worktree's main one too) is barred, that exact name. The same for `[learn] never`.
- A strict app's title bars a folder as its name does.
- `CLAUDE_CODE_PROJECT_DIR_NAME`, set in the environment or in `settings.json`, stops all collecting, as
  `autoMemoryDirectory` does: it puts every project's notes in one folder.
- A `config.toml` that is broken, or wrong about `[learn]`, stops collecting and summing: a misspelled `never` would
  otherwise bar nothing.
- Folder names are compared up to 200 characters (Claude Code cuts longer ones; I didn't look this up).
- A `never` entry that isn't a full path bars it wherever it stands in a name; `~` and `%NAME%` are expanded.
- Everything under the data folder is barred (v2's own runs), not only `projects\`.
- A link or web address in a line leaves it out (SPEC 5.14: "Links are refused").

Points:
- The daily look also drops a point whose folder is gone, and any point, pasted ones too, that names a strict app now.
- `keep` without new words refuses a point that names a strict app now, or came from the very folder of one. With the
  user's own words it goes through (the address and key checks only).
- After Change, the original's fingerprint counts as deleted.
- `paste` is a journal action, so it can be taken back. It refuses while chats are off and over 64 KB. Repeats, and
  lines past 20 or past a full list, count as left out.
- A collected point says `from Claude's notes`, a pasted one `from <source>`.
- A line is cut at exactly 200 characters, a space at the end included (the acceptance test asks for 200).
- A look that was blocked isn't recorded, so the next pass looks again.

Use logs:
- A file the app's data rules cover, `.mat` and `.gcf` are refused, checked on the name Windows would really open.
- A log the user deleted takes `use.json` with it.
- The sum is made anew from the log, so weeks that rotated out of it are gone. `at` changes only when the sum does.
  `projects\` is committed.
- An app without a folder has no sum.
- `learn_seen.json` also holds `summed`, so the logs are summed once a day.
- `use_text` is empty with `use = false`; it gives the 20 most used names of each kind an app, 6000 characters at most.
- `upkeep` catches any error from either half and logs its type only, so no traceback can carry a note.

## Doubts
- safety: a strict app's data in a folder of its own, outside the app and not above it, is not known as the app's:
  notes of chats opened there are collected, and only lines with the app's name or title, or a path, are dropped.
  `[learn] never` covers it.
- The whole suite failed in one part now and then, three times that I saw. Once I kept the name: `test_claude`,
  `test_three_clashes_are_an_error_not_a_try`, which asks for 1.5 s of waiting where the wait to the next second can
  come to 1.3 s by where in a second it starts. It isn't this step's and I left it. The other two weren't captured (one
  was a second failed part beside the unwritten report), so they may be something else.
- Take it back on Keep, Delete or a paste is refused once a later look or paste added a point to `learn.json`.

## Caught before green
- First run of the whole suite: 10 failing tests in 4 parts. `test_proposal`, 7: it calls every upkeep, which reached
  the guard, so `upkeep` now guards each half itself. `test_privacy`, 1: made-up e-mail addresses in my test, now put
  together. `test_types`, 1: a list of two types. `test_reports`, 1: the stub (expected).
- My tests were written before the code but not run red first. All 56 passed at once, so I removed 21 protections one
  at a time in throwaway copies. Three survived: a link inside an app's folder and a strict app with `rules.json` but
  no `app.json` had no test (added, both now fail without the protection); the size check before a note is opened has
  a second one after it.
- Own review: `keep` checked the name but not the folder of an app turned strict since (added with a test); a
  `%USERPROFILE%` entry in `never` barred nothing (expanded now).
- The acceptance file passed at its first run.
- With the ruled change: a drive's root would have been named `C-`, and Claude Code's folder is `C--` (fixed, tested).
  Each of six parts of the change was taken out in turn, and a test failed every time.

## Not tested
- Claude Code's real notes: no home folder was looked at, so their shape and the folder names on this PC rest on the
  brief and the memory page.
- A file that is a link (skipped silently where Windows gives no right to make one; folder junctions are tested).
- A whole pass with the upkeep, two processes at once (only threads), and the commits in a real repository.
- How long a full 5 MB log takes.

## Ideas this opened
- Settings can say why nothing is collected, with the reason `folders` gives (now: one line on the page; later: the same)
- The Strict switch can drop the app's waiting points at once by calling the look (now: a few lines in step 40; later:
  the same)

## Left undone
None of step 111. SPEC words to change: 3.5 (`learn_seen.json` has `summed`), 5.14 (the repository's root and the folders
above a strict app, the shared folder setting, and that a project's own settings can move its notes).

## Tools
Python 3.13 standard library, unittest, mypy (through `test_types.py`), the parallel test runner; one fetch of
https://code.claude.com/docs/en/memory; a small script that ran the tests on changed copies in the scratch folder.
