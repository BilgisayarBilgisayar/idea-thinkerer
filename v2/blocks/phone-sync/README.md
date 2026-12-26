# Phone-sync

A block for an app with a phone side. The phone and the computer each write what their user does into a journal of their own,
and catch up with each other through a folder both reach: the meeting place. An app copies the block into itself. The
computer's side is the Python reference in `reference\` (standard library only); the phone's side is written in Kotlin after
`kotlin-notes.md`.

## How it works

```
<home>\devices\<device>.jsonl                   on each device: its own journal, and a copy of each one it has heard of
<meeting place>\<app>\devices\<device>.jsonl    one for each device, which only that device writes
```

- What the user does is added to the device's own journal at home. The app works from home, with or without a meeting place.
- A sync hears first: it adds the lines it doesn't have to the home copies. Then it puts its own whole journal in the meeting
  place, if the one there lacks an event (and not over one it couldn't read or take in whole).
- Nothing is forgotten because a file in the meeting place got shorter or went away.
- Nothing syncs by itself: the app calls `sync`.
- A device's name, such as `phone-7f3a2c1b`, is made once and kept beside its home journals.

## An event

One line of JSON:

```
{"id":"01JZ8Q3M5K7N9P2R4T6V8W0X1Y","device":"phone-1","seq":17,"at":"2027-01-15T07:00:00Z","type":"set","data":{"thing":"task-1","fields":{"done":true}}}
```

`id` is a ULID, `seq` counts that device's events, `at` is UTC in whole seconds, and `type` and `data` are the app's. Further
fields (such as `sig`) are kept as they are. A line is at most 1,048,576 bytes and nests at most 100 deep.

## Order

Events are applied in (`at`, `device`, `seq`, `id`) order on every device, and of two with one id only the first counts. A new
event is never timed before its device's last one, and is at least a second after the newest the device has heard from another.
So what is written after hearing something sorts after it, whatever the clocks say. When an older event arrives late, the
state is folded again from the start.

## When two devices change the same thing

The default reducer, `last_writer`, lets the later one win, field by field. `set` puts fields on a thing, `remove` takes it
out, and any other type changes nothing. A `set` that sorts after a `remove` brings the thing back with only those fields.
Devices that haven't heard each other are ordered by their own clocks.

An app that needs better gives `Replica` its own reducer, `(state, event) -> state`: the same on both sides, looking at nothing
else. An event its reducer can't take is left out and named in `problems`.

## The meeting place

The user chooses it, for each app:

- **Syncthing**: no account, nothing in a cloud. Things pass only while both devices are on. On the phone it is Syncthing-Fork
  (see `kotlin-notes.md`).
- **A cloud folder** they have already: it holds what was sent, so the two never have to be on together. Its company can read
  it. Whether the phone can use that folder isn't known until it is tried.

The journals are plain text: the block encrypts and signs nothing. Whoever reaches the meeting place can read and write in it.

Only names that are a device's are read, and only lines that name the same device as their file. Syncthing's page
(https://docs.syncthing.net/users/syncing.html, read 2026-12-26) says that on a conflict "one of the files will be renamed to
`<filename>.sync-conflict-<date>-<time>-<modifiedBy>.<ext>`", that such copies "are treated as normal files after they are
created, so they are propagated between devices", and that its half files are named "`.syncthing.original-filename.ext.tmp` or,
on Windows, `~syncthing~original-filename.ext.tmp`". A conflict copy has a dot in its name, which no device name has, so it is
named in `problems` and not read; a half file doesn't end in `.jsonl`. What other sync programs do isn't known.

Windows takes `PC-1.jsonl` and `pc-1.jsonl` for one file. When something has renamed a device's own copy so, that device
sends nothing, or it would write over lines it hasn't read; `problems` says what the file must be called.

## Snapshots

For an app that needs a quicker start: `<meeting place>\<app>\snapshots\<device>.json`, holding
`{"device": "<device>", "at": {"<device>": <seq>}, "state": {...}}`, where `at` gives the last `seq` of each device that the
state holds. It is a help only, something to show while the journals are read: the state still comes from the journals, and a
journal is never cut because of a snapshot. The reference neither writes nor reads them.

## What it can't do

- A journal ends at 100 MB (104,857,600 bytes, about 500,000 events of 200 bytes). Then the app takes a new device name, after
  a sync under the old one: a device sends only its own journal.
- A clock years ahead pulls everyone's times ahead, since later must sort later. An app that shows a time to the user keeps the
  phone's own time in `data`.
- It can't tell who wrote a line. Whoever reaches the meeting place can write as any of your devices: change what the app
  shows, pin every later time at the year 9999, or fill your journal until nothing more can be added. An app that acts on what
  it hears checks a signature of its own, kept in a further field such as `sig`.
- What a phone hasn't sent to the meeting place is on that phone only, and is lost with it. Home is kept out of Android's own
  backup, which would put the journals in the user's Google Drive unasked (see `kotlin-notes.md`).
- It erases nothing: a removed thing leaves the state, and its earlier lines stay in the journals.
- A conflict copy is never read. Once its device has synced again, and still has the home journal it had, the copy can be
  deleted: that device sends its whole journal from home.
- It doesn't stop two programs from using one home folder or device name at once, and they must not.
- Each sync reads every journal in the meeting place whole.

## What is here

| File | What it is |
|---|---|
| `prompt.md` | what the runs that plan, describe and build an app with the block are told |
| `kotlin-notes.md` | what the Android side does the same way, and what is known about Android |
| `reference\journal.py` | events, the journals, and syncing with the meeting place |
| `reference\reducer.py` | from events to the app's state: `Replica` and `last_writer` |
| `tests\cases.json` | cases with the answers both sides give |
| `tests\test_cases.py` | runs those cases on the Python side |
| `tests\test_journal.py` | tests of the journals |
| `tests\test_reducer.py` | tests of the folding |

The tests run from this folder: `python -m unittest discover -s tests` (tried with Python 3.13).
