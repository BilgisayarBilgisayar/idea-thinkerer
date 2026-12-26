# Step 81 report

## Built
- `v2\blocks\phone-sync\reference\journal.py` (new): `Event`, `Found`, `Synced`, `BadEvent`, `JournalError`,
  `valid_device`, `new_device`, `new_id`, `stamp`, `line_of`, `parse`, `read`, `in_order` and `Journal` (E08).
  Standard library only. `reference\__init__.py` is empty.
- `reference\reducer.py` (new): `last_writer` and `Replica`.
- The block's own tests (new): `tests\test_journal.py`, `test_reducer.py`, `test_cases.py` and `cases.json` (10 cases,
  4 write cases), 55 tests in about 5 to 7 seconds.
- `v2\tests\test_phone_sync.py` (new): copies the block away, runs its tests there with this repository off the path,
  and runs `mypy --strict` on `reference` there.

## Calls I made
- A device's own copy in the meeting place is also not written over when home didn't take all of it in: the limit at
  home left lines out, or writing them failed. Rule 15 names only the cases where the copy couldn't be read.
- "Not at home yet" (rule 14) is judged by id and order: a line whose id is known but which sorts earlier is added
  too, so that rule 18 holds. `Replica` folds anew for such an event and doesn't give it back as new. `sent` uses the
  same rule. The shared cases have it as "one id on two lines".
- `write` gives back the event as read from its own line, so a tuple comes back as a list.
- A failed append is cut back to the file's old size, so the event "isn't there" although the line had been written
  before `fsync` failed.
- `read`: a file that isn't there is empty with no problem; a name that doesn't end in `.jsonl` is one problem.
- `new_device` also refuses an empty kind, which would give a name starting with `-`.
- The meeting folder that can't be listed is silent (rule 13); `<app>\devices` that can't be listed gives
  `reached=False` with one problem.
- Whatever stands at `<device>.jsonl.tmp` is removed and the half file is made new, so a link put there is never
  written through.
- A whole number too large for a float is refused like `1e999`. "1 to 100 characters" counts code points, and
  "printable" is Python's `isprintable`.
- `last_writer` copies the field values, and takes `thing` only as a text. A reducer that changes the state and then
  raises isn't undone, since a reducer changes neither argument.
- An open that Windows refuses is tried 5 times, 50 ms apart, as `store\files.py` does.
- The sentences the brief doesn't give are my own ("... isn't read: it is a link", "not all of ... is kept: the journal
  at home is full", "the reducer gave back no state").
- `journal.py` is about 640 lines, not about 380.

## Doubts
- safety: rule 15 as written loses data. A wiped phone whose home can't take all of its own meeting copy (rule 14's
  limit, or a disk that refuses) would, in the same sync, put its shorter home journal over that copy. I don't send
  then. The brief and SPEC should say so, for the Kotlin side too.
- safety: rule 14 takes this device's own file back from the meeting place, so whoever can write there can add lines
  as this device: one with `seq` at `2^53 - 1` stops all its later writing for good, one with `at` in 9999 pins every
  later time there, and enough of them fill its home journal. The brief's design; not changed.
- safety: after a wiped home, a device that writes and syncs before the cloud program has brought its own old copy
  down sends a shorter file under that name. Whether the program then keeps the old one, and as what, is not known; a
  conflict copy is named but never read (rule 16).
- A line with one key twice is read as Python reads it (the last wins). What a phone's JSON reader does isn't known, so
  such a line from another writer could give two states. For step 82's notes, with the two points under "Calls I made"
  about characters and numbers.
- When `fsync` fails and cutting the file back fails too, the line can stay and show after the next reading, although
  the caller got a `JournalError`; an app that writes it again then has it twice.

## Caught before green
- unit test: my test of the limit at home set it below the size of the meeting file, so the file wasn't read at all.
  A mistake in the test, not in the code.
- unit test: my test of a failed write expected events in `seq` order; `events()` gives them by time. A mistake in the
  test, not in the code.

## Not tested
- A real phone, a real sync program and a real cloud folder.
- A power cut: `fsync` is called on each file, never on its folder.
- Symbolic links to files: this account may not make them (the one skipped acceptance test). Junctions were tested.
- Speed and memory near `MAX_FILE`: each sync reads and parses every journal in the meeting place whole.
- Linux and Android.

## Ideas this opened
- The reference could check a signature (the `sig` of SPEC 11.1) before it takes back a line of this device's own
  copy, which would close the second doubt for apps that sign.
- A sync could skip parsing a meeting file whose bytes are the same as last time, for apps with long journals.

## Left undone
`README.md`, `prompt.md` and `kotlin-notes.md` are step 82's.

## Tools
Python 3.13.15, `unittest`, mypy 2.5.0. Throwaway probes outside the repository: very deep lines parsed on threads with
small stacks, 4,000 damaged journal files, and 40 random runs of three devices with the meeting place cut short or
emptied.
