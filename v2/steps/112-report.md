# Step 112 report

## Built
- `flows\suggestions.py` (new, 323 lines): an app's list in `projects\<name>\suggestions.json` with `load`, `add`, `from_report`, `shown`, `yes` and
  `no`, as the brief lists them, and `drop_private`. `add` commits `projects\` itself.
- An open suggestion that names another app which is strict now isn't offered any more: `shown` leaves it out, `yes` refuses it, the next `add`
  drops it from the file, and `learn.upkeep` does that once a day for every list (its own mark, `cleaned`, so it runs with the use sums off
  too). While which apps are strict isn't known, `shown` gives nothing, `yes` refuses and nothing is dropped.
- `flows\learn.py` (797 to 1,044 lines): the weekly run (phase `learn`), its `FLOW` with the upkeep and no stage, and `strict_names`.
- `prompts\learn_use.md` (new). `learn` in `TASK_KINDS`, `COST_KEYS`, `PLACEHOLDERS` (`apps`, `use`, `noes`), `BANDS` (after `taste` in band 6),
  the config's `[models]`, `[effort]` and `[costs]`.
- Taken out again, as step 111 left them: the `learn` line of `NOT_FLOWS`, the special case in `registry.hooks`, `learn` in `test_registry.py`'s list.
- `flows\wishes.py`: `_block` is now `json_block`, so the weekly run reads its answer the same way.
- Tests: `test_suggestions.py` (new), `test_learn.py` (`Weekly`, 12 tests). Existing tests changed, each because the brief adds a kind or moves a
  module: `test_main.py` (16 kinds), `test_api.py` (16 kinds; the brief names only `test_main`), `test_registry.py` (`NOT_FLOWS`).

## Calls I made
- The use logs stay in `learn.py`: it is under the size gate, and moving them would have changed step 111's tests. The brief said about 380 lines
  plus 100; it is 1,044.
- A list that can't be read (broken JSON, or any row that isn't whole) is not set aside and not written: `add`, `yes` and `no` raise
  `suggestions.Unreadable`. Setting it aside would have forgotten every no. The weekly run skips that app's suggestions and says so in its note.
- A suggestion's `at` is when it was offered, and for a no when it was said (the brief's "no's of the last year" needs that).
- Ids are `s` and 8 random characters, so a dropped one's id is never used again. Text is one line of 500 characters at most, `rests_on` 600, a
  reason 500 (longer: ValueError, nothing is cut).
- `yes` marks the suggestion before the page's `wish` runs, so a crash there can't leave a message and an open suggestion. A failure that takes the
  message out opens it again.
- `no` is a journal action (Take it back), though the brief doesn't say so.
- "What each is for" is the "What it is" part of one of the app's proposals, 300 characters; an app without one has its name and title only.
- The weekly run is due when the digest of an app's sum differs from the one the last good run saw. Changed sums go first, 12,000 characters in all.
  What it saw and when are in `state\learn_seen.json`.
- An app whose own name or title says a strict app's name is left out of the run whole; so is a sum, a purpose or a no that says one.
- `add` for a strict app drops source `use` only; its own report, pretend user and guesses fill it.
- A row of the answer without an `app` key is dropped; only `"app": null` goes to the shelf. A list with no rows that count is a good run.
- As ruled: a no whose reason speaks of a strict app without naming it goes to the weekly run; it goes to Claude only.
- As ruled: a strict app with a common word for a name (say `lab`) makes `add` drop every suggestion that says the word, and leaves out apps such
  as `lab-tools`. That is the safe side.
- As ruled: Take it back on a yes or a no is refused once the list changed afterwards, as everywhere in v2 where the journal restores whole files;
  it goes to the group check.
- As ruled: `add` takes the journal's lock, so it isn't called inside a journal action. It is in the notes for later steps.
- As ruled: the empty name in Needs you (`The learn task for “” failed`) is fixed in step 38, with `taste`.

## Doubts
- safety: what is withdrawn is found by name alone. A suggestion made from app A's use that doesn't say A's name ("open on the list") stays in app
  B's list after A turns strict.
- safety: a suggestion already answered with yes or no stays in the file, as asked, also when it names an app that turned strict; B's runs can read it.
- safety: a line the weekly run put on the shelf stays there when the app it names turns strict, and the shelf's own run reads it.
- The guesses that approval (step 36) writes straight into the file aren't compared or capped by `add`.
- SPEC 3.5 could say what `at` is for a no; SPEC 4.2's module sizes don't match `learn.py` any more.

## Caught before green
- Type check: a dictionary without its type in the weekly run's due rule.
- Unit test (the whole suite): `test_api.py` counted 15 kinds.
- Gate `test_reports`: this report was still the stub.
- The five tests of the withdrawn suggestions failed before their code was written. The first tests of `suggestions.py` and of the weekly run were
  not run without their code, so protections were taken out one at a time in a throwaway copy, each time running the one test file. Two survived:
  - leaving strict apps out of the prompt by their strictness (`_others`): the search for their names caught the same apps, so no test noticed. A
    test now switches that search off.
  - the "changed since" rule of the due check: only the acceptance test held it. `test_learn.py` has its own test now.
  Caught at once: the strict check in `add`, `use` refused for a strict app, the second look at "open" under the lock, the reopening after a failed
  send, the strict check on the answer, the no's in the prompt, leaving out strict apps altogether, and the withdrawing in `shown`, `yes`, `add`
  and the upkeep.

## Not tested
- No real run of `learn`: whether Sonnet keeps to the form, what it costs (2 is a guess), and whether its suggestions are worth anything.
- A process that dies between two writes of `yes` or of the run's settle; only an exception is tested.
- `yes` while a reply is really running, and `add` against a second process (two threads only).
- A real app's use sum and proposal in the prompt.

## Ideas this opened
- A step's report can fill an app's list with `from_report` and `add` (now: two lines in the step that reads the report; later: the same)

## Left undone
- Nothing calls `from_report`, `shown`, `yes` or `no` yet: the report's, pretend user's and page's steps do. No page says that a list can't be read;
  the step that shows the list should.

## Tools
Python's standard library, git, the project's test runner and mypy through it, and a small script of my own for the taking out (deleted, with the
copies). No agents, no model runs, nothing installed.
