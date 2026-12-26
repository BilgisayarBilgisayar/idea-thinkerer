# Phone-sync: notes for the Android side

You write the phone's side in Kotlin; the computer's side is in Python. Both write and read the same journals and must give the
same answers, shown in `cases.json`. Don't change that file: a wrong case is a finding to report.

Each device writes what its user does as events, one a line, into a journal of its own, and keeps at home a copy of every
journal it has heard of. It works from home, so it needs no meeting place. The meeting place is a folder both devices reach,
where journals are handed over. A sync hears first (see Reading), then sends (see Writing). Whoever reaches the meeting place
can write in it: all that comes from there is outside input. No error or problem text quotes what a journal holds, and no
password or key goes into an event or the meeting place.

## The same on both sides

A pattern must match the whole text.

| What | Value | Why |
|---|---|---|
| Device name | `[a-z0-9_-]{1,64}` | it becomes a file name, and Windows takes capitals as the same letter |
| Event id | `[0-7][0-9A-HJKMNP-TV-Z]{25}` | a ULID |
| Time | `[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z` | UTC, whole seconds: text order is time order |
| Longest line (bytes) | `1048576` | UTF-8, without the line end |
| Largest file (bytes) | `104857600` | a larger journal isn't read |
| Largest seq | `9007199254740991` | 2^53 - 1, which every JSON reader holds exactly |
| Deepest nesting | `100` | objects and lists inside one another, the event itself counted |

## Files

- At home, in a folder of the app's own under `getNoBackupFilesDir()` (why: see On Android): `devices/<device>.jsonl`, one for
  each device heard of, your own too.
- In the meeting place: `<meeting>/<app>/devices/<device>.jsonl`. Only the device in the name writes it. `<app>` follows the
  rule for device names, and is the same name the computer's side uses.
- No device or app is named `con`, `prn`, `aux`, `nul`, `com1` to `com9` or `lpt1` to `lpt9`: Windows reserves them.
- Make your device name once per installation: `phone-` and 8 random hex digits from a secure random source, such as
  `phone-7f3a2c1b`. Check any name against its rule before making a path of it. Keep yours beside the home journals, so that
  an app that lost them takes a new name and never puts a shorter journal over its old one.
- Two devices with one name overwrite each other, so the name never goes to another phone: it stays out of every backup, as
  the home folder does.
- One running program uses a home folder, with one object that guards it: one lock around writing, syncing and listing
  events, shared by the screens and the background work.
- Capitals: `lowercase()`, never `toLowerCase()`. Kotlin's page says `lowercase()` works by "Unicode mapping rules of the
  invariant locale" (https://kotlinlang.org/api/core/kotlin-stdlib/kotlin.text/lowercase.html, read 2026-12-26), so a phone
  set to Turkish does the same.

## Ids

- A ULID: 26 characters of `0123456789ABCDEFGHJKMNPQRSTVWXYZ`, most significant first, 5 bits each.
- The first 10 are the milliseconds since 1970 by the device's clock (48 bits, kept within 0 to 2^48 - 1, in a `Long`, never
  an `Int`). The last 16 are 80 bits from a secure random source.

## Times and order

- `at` is `2027-01-15T07:00:00Z`: UTC, fractions cut off. What you write is kept between 1970 and 9999. An `at` that is read
  must be a real date (no 30 February, hours 0 to 23, minutes and seconds 0 to 59, no year 0000).
- The order, everywhere: (`at`, `device`, `seq`, `id`). `at`, `device` and `id` compare as text, character by character (all
  ASCII, no locale), `seq` as a number (2 before 10).
- `seq` counts a device's own events from 1. It goes up to 2^53 - 1, so it is a `Long`, never an `Int`.
- A file's own time is never read: order comes from the events alone.
- JSON numbers are compared as values, not as text. A whole number over the largest seq in the app's own `data` goes as text.

## Writing

### A new event

- `at` is the latest of: your clock; the `at` of your own last event; one second after the newest `at` you know from another
  device. So what is written after hearing something sorts after it, whatever the clocks say. At the last second of 9999 it
  stays there.
- `seq` is your largest known `seq` plus one; at the largest seq it stays there.
- One line: a JSON object with the keys in the order `id`, `device`, `seq`, `at`, `type`, `data`, then further ones (such as
  `sig`), none with one of those six names. No spaces after `,` or `:`, letters beyond ASCII written as themselves, no NaN or
  Infinity, UTF-8, ended by `\n` alone.
- First check the line with the rules under Reading. One they refuse is an error, and nothing is written. Look for half a
  character before the text is turned into bytes: what the encoder does with one isn't known.
- Adding it writes at home only, never to the meeting place. Before adding, mend the journal (see Reading). Return only when
  the line is on the disk: flush and `fsync`.
- A journal that would pass the largest file is an error: the app syncs under its old name until that has gone through (only a
  device's own journal is sent), and then takes a new one. If the disk refuses, it is an error too: cut the file back to its old length, and read
  the home journals again before the next call.

### Sending: the second half of a sync

- Send only when your copy in the meeting place lacks an event of your home journal: its id isn't there, or the one there with
  that id sorts later. You send your whole home journal, byte for byte.
- Don't send when that copy couldn't be read (a link, a folder, too large, it can't be opened, other capitals), or home couldn't take in all of
  it (home is full, the disk refused): you would put a shorter journal over events.
- Don't send either when your home journal can't be read.
- At home, in the app's own storage, a file can be put in place by a rename. In a folder the user picked, whether a rename may
  replace a file is not known: take the safer reading: write the file whole, in place. A reader that comes in between sees a
  cut last line, forgets nothing, and hears the rest the next time.
- Writing in place, nothing of the old content may stay after the new end. What your way of opening a file does about that
  isn't known here: cut the file to the new length yourself, or check it.
- Look for your file by its name, and make it only when it isn't there. Whether the folder gives a new file exactly the name
  asked for isn't known: check, and if it differs, delete that new file and report it.
- A failure is a problem to show, not a crash.

## Reading

### A line

- Split the bytes at `\n` yourself, as you read: whether the phone can hold a large journal in memory isn't known. What
  stands after the last `\n` isn't there yet: no event and no problem. A lone `\r` ends no line, so don't use a line reader
  that also cuts there or hands over an unended last line.
- Drop a BOM at the start of the first line and one `\r` at the end of a line. Skip empty lines.
- Decode each line on its own as UTF-8 and refuse one that isn't: never replace bad bytes. One broken line never loses the
  others.
- A line is an event when all of this holds:
  - at most the longest line, in bytes;
  - strict JSON: one object with nothing but JSON's white space around it (no comments, single quotes, bare words, comma
    before a closing bracket or raw control character inside a text);
  - `id` and `at` match their patterns, and `at` is a real date;
  - `device` follows the rule for device names (no reserved one either) and is the name of the file;
  - `seq` is a whole number from 1 to the largest seq, written without point or exponent: not `1.0`, `1e3`, `"1"` or `true`;
  - `type` is a text of 1 to 100 Unicode code points (not Kotlin's `length`), none in the Unicode categories "Other" or
    "Separator" except the plain space;
  - `data` is an object; a line without it has `{}`, and `null` is refused;
  - nowhere in it: NaN, Infinity, a number too large for a 64-bit float (`1e999`, or a whole number that long), half a
    character (`"\ud800"`, in a key too), or nesting over the deepest (101 is refused).
- What the phone's JSON reader lets through isn't known: check each of these yourself and test it. Whether it survives deep
  nesting is not known: take the safer reading: count the brackets outside of texts, and refuse a line over the limit, before
  it is read as JSON.
- Unknown fields and types are kept, never refused.
- What the phone's JSON reader does with one key twice in an object is not known, and no writer of ours makes one: Python takes
  the last.
- A broken line is left out and named, without quoting it: `line 7 of phone-1.jsonl is left out: it isn't JSON`. Name at most 20
  lines of a file; the rest are one more problem, `980 more lines of phone-1.jsonl are left out`.

### A file in the meeting place

- A name that doesn't end in `.jsonl` is ignored in silence (a sync program's half file).
- A `.jsonl` file whose name isn't a device name is not read but named (a sync program's conflict copy).
- When there is no file with your own name, but one that differs from it only in capitals (`Phone-1.jsonl`, or `.JSONL` at its
  end), don't read it, name it, and send nothing in this sync: in a folder that takes capitals for the same letter, writing your
  own file would replace it, with lines nobody has read. When both are there, the folder tells them apart: send as usual.
- A link, a folder, a file over the largest file or one that can't be opened is not read but named. The others go on. Count the
  bytes as you read; don't trust a size the folder reports.

### Hearing: the first half of a sync

- No meeting place chosen, or its folder isn't there, isn't a folder or can't be listed: "not reached", nothing else. Never
  make the meeting folder: a drive that isn't there must not become an empty folder.
- Inside it, make `<app>` and then `devices`, one level at a time. When either is a link or not a folder, read and write
  nothing: "not reached", with a problem naming it. When `devices` can't be listed, the same.
- Read every `.jsonl` file there, your own too (home may have been lost). Add to that device's home journal the lines of events
  that aren't there yet: the id is unknown, or this one sorts before the one you have. Add the line's own bytes, without BOM
  and `\r`, ended by `\n`; never write an event anew, or unknown fields may be lost.
- Mend the home journal before adding. From the first line that would pass the largest file, leave that journal's new lines
  out, with one problem. A failed write is a problem, not a crash; read home again before the next call.
- Nothing is ever forgotten because a file in the meeting place got shorter or went away.

### The home journals

- At opening, each of these is an error, and nothing goes on, since numbers would be given out twice: a home journal that is
  there and can't be read, is a link or a folder, or is over the largest file; `devices` itself as a link, a file or a folder
  that can't be listed. Other files are ignored; a `.jsonl` file whose name isn't a device name is reported, and so are broken
  lines.
- Mend, at opening and before adding, only after those checks: when the last byte isn't `\n`, a last line that is a whole
  event of that device (a `\r` at its end, or a BOM on the first line, aside) gets its `\n`, and any other is cut off. Then
  `fsync`. If the added `\n` would pass the largest file, that is an error.

## Folding

- All events of all journals, in order, each id once: of two with one id, the one that sorts first; when both have the same
  place in the order, the one you had first.
- The state is the reducer applied to each in turn, from a start state that is never changed. New events that all sort after
  those applied go on top; otherwise (an older one arrived, or an earlier one of a known id) fold again from the start.
- A reducer takes (state, event), gives a new state, changes neither, and looks at nothing else: no clock, no random number, no
  setting. One that throws or gives back no object leaves the state as it was for that event, and the problem
  `event <id> (<type>) is left out: <why>` is kept (the kind of error, never its message, which could quote the event).
  After folding anew, only that folding's problems count.
- The default reducer, `last_writer`:
  - `set` with `{"thing": "<id>", "fields": {...}}` puts each field on the thing. `null` is a value. If what stood at `thing`
    isn't an object, start from `{}`.
  - `remove` with `{"thing": "<id>"}` takes the thing out.
  - `thing` must be a text, and for `set` `fields` an object. Any other type or shape changes nothing.
- An app's own reducer gives the same state as the computer's, from the same events.

## The shared cases

`cases.json` has two lists, `cases` and `writes`; each entry has a `name`. Run all of them.

- In `cases`, `readings` is how the meeting folder looks, one time after the other: each maps a device name to the whole text of
  its file. For each reading, write the texts as UTF-8 to `<device>.jsonl` files (a BOM in a text included), read them, and
  apply what is found to one state of `last_writer`, kept from reading to reading. `order` is the ids of all events found, in
  order, each once. `state` is the state at the end. `problems` is the number of lines left out in the last reading.
- In `writes`, put `journals` (device name to text) at home as `devices/<device>.jsonl`, open the home folder as `device`
  with a clock that says `clock` (seconds since 1970, not milliseconds), and write one `set` with empty `data`. The event
  must have this `at` and `seq`.

## On Android

What is said of Android here is from these pages. What they don't say isn't known: take the safer reading and try it on a phone.

- The meeting place is a folder the user picks
  (https://developer.android.com/training/data-storage/shared/documents-files, read 2026-12-26): `ACTION_OPEN_DOCUMENT_TREE`
  "allows users to select a specific directory, granting your app access to all of the files" in it. Of the grant for a file
  the page says it "lasts until the user's device restarts", and that the app can "take" the "persistable URI permission grant
  that the system offers", with `contentResolver.takePersistableUriPermission(uri, takeFlags)`. Whether a folder's grant
  differs is not known: take it every time.
- The same page cautions (read 2026-12-26): "Even after calling `takePersistableUriPermission()`, your app doesn't retain access
  to the URI if the associated document is moved or deleted. In those cases, you need to ask permission again to regain access
  to the URI." So the app says when it has lost the folder and asks again; meanwhile it works from home.
- From Android 11 on, says that page (read 2026-12-26), "you cannot use the `ACTION_OPEN_DOCUMENT_TREE` intent action to request
  access to" "The root directory of the internal storage volume.", the root of an SD card, and "The `Download` directory.". So
  the user picks or makes a folder of its own for the meeting place.
- Home is under `getNoBackupFilesDir()`, the device name with it. Android's backup page
  (https://developer.android.com/identity/data/autobackup, read 2026-12-26) says: "Apps that target Android 6.0 (API level 23)
  or higher automatically participate in Auto Backup.", "Android preserves app data by uploading it to the user's Google
  Drive", and "Files in directories returned by getCacheDir(), getCodeCacheDir(), or getNoBackupFilesDir() are always
  excluded even if you try to include them." What is in `getFilesDir()` is included. There the journals would go to a cloud
  the user wasn't asked about, and the name to their next phone. This way a new phone takes a new name and hears the old
  journals from the meeting place. Without a meeting place, what was done on a lost phone is lost: the guide book says so.
- Background sync (https://developer.android.com/reference/androidx/work/PeriodicWorkRequest, read 2026-12-26): "Periodic work
  has a minimum interval of 15 minutes.", and "execution may be delayed because `WorkManager` is subject to OS battery
  optimizations, such as doze mode." So the app syncs when it is opened and after each write, and the 15 minutes are a second
  net.
- Syncthing (https://github.com/syncthing/syncthing-android, read 2026-12-26): "This app is discontinued. The last release on
  Github and F-Droid will happen with the December 2024 Syncthing version."
- The fork the user installs, Syncthing-Fork (https://github.com/researchxxl/syncthing-android, read 2026-12-26): "Head to the
  "releases" section or F-Droid for builds."
- A cloud drive instead: whether its app on the phone lets its folder be picked, and whether it keeps the files there when
  there is no internet, is not known. Don't say it works before it was tried on the user's phone.
