# The phone-sync block

## What it is

Each device writes what the user does into a journal of its own, one event a line, and keeps a copy of every journal it has
heard of. The journals meet in a folder both devices reach (the meeting place), and each device works with or without it.
Devices that have the same events have the same state, in whatever order the events arrived. The Python side is `reference\`,
used as it is; the phone's side is written in Kotlin after `kotlin-notes.md`.

## For the plan

- Name the app's events and what each changes, in a table:

  | Event (`type`) | `data` | What it changes |
  |---|---|---|
  | `set` | `{"thing": "<id>", "fields": {...}}` | puts each field on that thing |
  | `remove` | `{"thing": "<id>"}` | takes the thing out |

  These two are all the default reducer, `last_writer`, understands: with it any other type changes nothing.
- Name what happens when two devices change the same thing, and use `last_writer` unless the app needs better. With it the
  change that sorts later wins, field by field, and a change that sorts after a removal brings the thing back with only the
  fields it set. A change made after hearing another sorts after it; devices that haven't heard each other are ordered by
  their own clocks.
- An app's own reducer is written twice (Python and Kotlin) and looks only at the state and the event.
- Give each new thing a random id (a ULID, as `new_id` makes), never a counter: two devices would count the same numbers.
- Write the promise that the phone **works with the PC off** for its main tasks. Name each thing that **waits for the PC**
  (its files, a heavy computation) and how the phone shows it as waiting: the request is an event, the PC answers with an
  event, and until the phone has heard the answer it shows "waiting".
- Say that the **meeting place** is the user's choice, asked in the guide book. Whether the phone can use a given cloud
  folder isn't known here: call it untried until the user has seen it work on their phone.
- A line holds at most 1,048,576 bytes, so files and pictures don't go into events. Nothing is erased: the lines of a
  removed thing stay in the journals, so what the user must be able to erase doesn't go into an event either.
- One step builds the PC's side and one the phone's journal, before any screen that needs them.

## For the guide book

- Ask where the phone and the computer meet, with both choices in plain words:
  - **Syncthing**: no account, and nothing in a cloud. The two must be on at the same time to pass things on. On the phone
    the app to install is **Syncthing-Fork**.
  - A **cloud folder** you have already: it holds what was sent, so the two never have to be on together. The company that
    runs it can read it. It has to be tried on your phone before it is promised.
- Say what works with the PC off, and what shows as waiting until the PC is on again.
- Say that the meeting place is also the second copy: what the phone hasn't sent there is on the phone only (it is kept out of
  Android's own backup to Google Drive), and is lost with it.
- Say that whoever can open the folder can read and change what is in it.

## For the briefs

- Acceptance tests of an app with this block:
  - the phone's main tasks on the emulator with the meeting place out of reach: the acceptance test of the promise "works
    with the PC off";
  - every case of `tests\cases.json`, run on both sides;
  - what the app's own reducer does when two devices change the same thing, with the same answer on both sides.
- The builder of the phone's side reads `kotlin-notes.md`: the brief names it among what to read.

## For each build step

- Copy `reference\`, `tests\cases.json` and `kotlin-notes.md` into the app. Don't change `reference\` or `cases.json`: a wrong
  one is a finding to report, not an edit. Follow `kotlin-notes.md` for the Android side.
- The PC's side uses the reference:

  ```python
  import time
  from reference.journal import Journal, new_device, new_id
  from reference.reducer import Replica, last_writer

  device = new_device("pc")          # once per installation; keep it beside the journals in home
  journal = Journal(home, device, meeting=folder, app="my-app")     # no folder chosen: leave out meeting and app
  journal.write("set", {"thing": new_id(time.time()), "fields": {"done": False}})
  answer = journal.sync()            # when the app starts, and after a write
  replica = Replica(last_writer)
  replica.apply(journal.events())    # again after each write and sync
  ```

- `home` is a folder of the app's own, outside the meeting place. Only one running program uses it and its device name; its
  threads share one `Journal`. A `Replica` is used by one thread at a time.
- Show the user what went wrong: a `JournalError` says the journals couldn't be read or written, a `BadEvent` that the
  event was refused. Show also `journal.problems`, `replica.problems`, and `reached` and `problems` of a sync.
- When a problem says that nothing is sent until a file is called something else, the user renames that file in the meeting
  place: its capitals were changed, and its lines aren't read before. The app never does it by itself, and never deletes it.
- Never write another device's file. Never put a password or key into an event or the meeting place. What comes from the
  meeting place is outside input: check it before the app acts on it.
