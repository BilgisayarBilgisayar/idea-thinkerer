# Step 82 report

## Built
- `v2\blocks\phone-sync\prompt.md` (new): the text the plan, guide book, brief and build runs of an app get, with a short
  usage example of the reference (run once as written: it works). About 5,000 of the 8,000 characters.
- `v2\blocks\phone-sync\kotlin-notes.md` (new): the rules of step 81 the phone keeps, the seven constants, the shared cases
  and what is quoted about Android and Kotlin. About 15,500 characters.
- `v2\blocks\phone-sync\README.md` (new): the design, the meeting places, snapshots, limits and the table of files.
- `v2\tests\test_phone_sync.py`: three checks added: what the texts name is in the block, the seven rows equal the
  reference's constants, every paragraph or bullet with a web page has the day it was read.

## Calls I made
- `prompt.md` has apps copy `kotlin-notes.md` beside `reference\` and `cases.json`, since the run that writes the Android
  side doesn't see this repository. The brief names only the last two.
- Advice the brief doesn't have, in the notes or the prompt: keep the phone's device name out of backups; look for the
  meeting file before making it and check the name a new one got; after writing in place, nothing old may stay past the new
  end; look for half a character before encoding; read journals without holding them whole.
- Advice for plans: a new thing gets a random id, never a counter (two devices would count the same numbers); what the user
  must be able to erase doesn't go into an event, since journals keep every line.
- A new device name for a full journal comes after a sync under the old one. The brief says only "takes a new device name",
  and the reference sends only the journal of the name it was opened with.
- A conflict copy may be deleted once its device has synced again "and still has the home journal it had"; a journal rebuilt
  after a loss isn't that.
- A cloud folder is called untried on the phone until the user has seen it work, in all three texts.
- The sentence that a file in the app's own storage can be put in place by a rename is the brief's; no page is quoted for it.
- The notes spell out "Other" and "Separator" as what `isprintable` refuses, and that `seq` as `1.0` is refused: "JSON
  numbers are compared as values" alone could be read as allowing it.

## Doubts
- safety: after a full journal and a new device name, events of the old name that weren't sent yet reach the others only if
  the app opens a Journal under the old name again and syncs. The texts say to sync first; a phone that can't reach the
  meeting place at that moment has to remember it, and nothing in the block does. The same holds for a restored phone that
  has the old journals and, as the notes advise, not the old name.
- safety: what Android backs up and puts back on another phone isn't known here. If the name travels with the app's storage,
  two phones write under one name and overwrite each other's journal. To be looked up before the first app with a phone side.
- safety: writing the meeting file in place (the brief's rule for a picked folder) leaves it shorter for a moment. If the
  phone is lost or wiped right then, events that no other device had heard yet are gone from the meeting place too.
- Whether the phone can pick and keep a cloud drive's folder isn't known, yet SPEC 11 and the guide book offer it as one of
  two choices. An app that chooses it may find at its build that only Syncthing works.
- Brief rule 18 says every device ends with the same of two events with one id. Two lines with one id and the same (`at`,
  `device`, `seq`) but other data keep whichever a device had first, in `journal.py` and `Replica`. Only a forged or faulty
  line does that. The notes say what the code does.
- Whether a run can follow the notes without seeing the reference is not tried; `cases.json` doesn't hold nesting, half
  characters, `seq` as `1.0`, the sync rules or a cut home journal, so the phone's own tests have to.

## Caught before green
- No unexpected test failure: the eight acceptance tests and my three checks passed the first time they ran with the texts.
  The one failure of the whole suite was the report gate on the empty stub.
- My own reading of the texts against `journal.py`, no test: the notes allowed nothing after the object (white space is
  taken), asked `fields` of a `remove` too, said every device keeps the same of two events with one id, and `prompt.md`'s
  example lacked `import time`.

## Not tested
- A real phone, Android, Kotlin, Syncthing or a cloud drive. The quoted pages weren't opened again: the sentences and days
  are the brief's, which the brief check verified.
- A Kotlin side written from the notes alone.
- A plan, guide book or brief run that is given `prompt.md`: the wiring is steps 42 to 44.

## Ideas this opened
- More shared cases in `cases.json` for lines that must be refused (nesting, half a character, `seq` as `1.0`), so the
  phone's reader is held to them by the file it already runs.

## Left undone
Nothing of this step. For the G5 chat at the merge: SPEC 11 could say that a new device name comes after a sync under the
old one, and `journal.py`'s "take a new device name" message doesn't say it.

## Tools
Python 3.13, `unittest`, standard library only. Two throwaway scripts in the session's scratchpad: one to edit the texts, one
to run `prompt.md`'s example and try lines against `parse`. No internet.
