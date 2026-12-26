# Brief S1: the phone block, the map and reading v1 (steps 81, 82, 49 and 83)

**Written 2026-12-26. No step starts before Gemini has checked the whole brief and its acceptance tests (RECIPE 4.2e).**

Written for the builder of each step (Claude Sonnet; Opus on a retry) and for Gemini, who checks this brief and its acceptance tests before any step
starts. It follows **build recipe version 1.4** (`v2\RECIPE.md`), `v2\PLAN.md` and `v2\SPEC.md` sections 8.5, 9 and 11. Where this brief and SPEC.md
disagree, SPEC.md wins and the step's report says so; what the brief settles where SPEC leaves it open is in "Calls made in this brief" at the end.

**Why these four together:** they need nothing from G5 to G8. The user allowed them to be built beside G5 (an exception to RECIPE 4.2, "one group at a
time"), in the folder `C:\Projects\idea-thinkerer-v2-side` on the branch `v2-side`. The G5 chat merges the branch. About 23% of a 5-hour window.

| Order | Step | What | Files | Effort |
|---|---|---|---|---|
| 1 | 81 | Journal and reducer | `v2\blocks\phone-sync\reference\`, its `tests\`, `v2\tests\test_phone_sync.py` | high |
| 2 | 82 | Prompt and notes | `README.md`, `prompt.md`, `kotlin-notes.md` of the block | high |
| 3 | 49 | The map | `v2\thinkerer\flows\maps.py`, `v2\tests\test_maps.py`, one line in `flows\registry.py` | high |
| 4 | 83 | Reading v1 | `v2\thinkerer\migrate\v1.py`, `v2\tests\v1_data.py`, `v2\tests\test_v1.py` | high |

## Rules for every step

The "Rules for every step" of `G1-brief.md` to `G5-brief.md` hold unchanged. The ones that matter most here, and what is new:

- **Only these files.** The files in the table, the step's report, and in step 49 the list in `test_registry.py`. Nothing else: not PLAN, SPEC, RECIPE, FEATURES,
  PROCESS or CATCHES, no other module, nothing outside `C:\Projects\idea-thinkerer-v2-side`. If a file that isn't yours needs a change, say so in the report.
- **Never open the user's data:** nothing under `C:\Projects\_claude\` (its `ideas\`, `projects\`, `lab\`, `state\`, `logs\`), no `v2-data\`. v1's code is `runner\` in this
  folder. Every example is made up, and no app name of SPEC 9.2 stands in a test or an example.
- **The report** is `v2\steps\NN-report.md` with its eight sections (the stub of `G4-brief.md`, with `## Ideas this opened` between `## Not tested` and `## Left undone`).
  Making the file switches the step's acceptance tests on. At most three ideas, or `none`; none of them is built.
- **Acceptance tests** are `v2\tests\acceptance\test_step81.py`, `test_step82.py`, `test_step49.py`, `test_step83.py`. The builder never changes them, the manifest or a
  gate file. If one is wrong, stop and say why.
- **Tests** start with `import support  # noqa: F401`; the block's own tests don't, since they go along to an app. A test never touches the internet, a real sync
  program or the user's folders, and leaves no process.
- **An email address in a test** ends in `example.com` or `example.org`: `test_privacy` refuses any other (the trial of this brief failed on `example.invalid`).
- **Git:** the builder commits nothing. The conductor commits each step by the names of its files, never pushes and never uses `git stash`.
- **The app's own sentences** in this brief are exact.
- **All four acceptance test files pass** on a throwaway version (RECIPE 20.5, 2026-12-26), and every test in them fails on empty modules. One test (a linked journal) is
  skipped on this PC, where an account needs a right to make a symbolic link; it passed in Ubuntu. 3,000 random merges, 200 events synced in random orders and a journal cut after every byte held as well. What the trial found
  is in this brief already.

**The conductor, before each commit:** the whole suite (`python v2\tests\run_all.py`) with `THINKERER_CONDUCTOR=1`, the step's acceptance file, no active gate skipped, no
process left, the count of passed tests not lower than before, the report's sections.

---

## Step 81: Journal and reducer (about 6%)

Pins: **E08**. Files: `v2\blocks\phone-sync\reference\__init__.py` (empty), `journal.py` (about 380 lines), `reducer.py` (about 90), `v2\blocks\phone-sync\tests\`
(`test_journal.py`, `test_reducer.py`, `test_cases.py`, `cases.json`), `v2\tests\test_phone_sync.py`. Read: SPEC 11 (not 11.1 and 11.2, which use the block later);
`v2\thinkerer\store\files.py` 25–200 for the house way of replacing a file and mending a cut line.

**What it is for:** an app the user has asked for copies this folder into itself. So the reference imports nothing but Python's standard library, nothing of
`thinkerer`, and uses relative imports inside the package. It is written to be read by the builder of another app: every public name has a docstring that says what it promises.

```python
# reference\journal.py
MAX_FILE = 100 * 1024 * 1024            # bytes; a larger journal isn't read
MAX_LINE = 1024 * 1024                  # bytes, without the line end
MAX_SEQ = 2 ** 53 - 1                   # what every JSON reader holds exactly
MAX_DEPTH = 100                         # objects and lists inside one another, the event itself counted
MAX_NAMED = 20                          # broken lines named for one file; the rest are counted
DEVICE = re.compile(r"[a-z0-9_-]{1,64}")
ID = re.compile(r"[0-7][0-9A-HJKMNP-TV-Z]{25}")                                     # a ULID, in capitals
AT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")          # UTC, whole seconds

class BadEvent(ValueError)              # a line or an event that isn't one; its text never quotes the content
class JournalError(Exception)           # this device's own journal can't be read or written

@dataclass(frozen=True)
class Event:
    id: str; device: str; seq: int; at: str; type: str
    data: Mapping[str, Any] = {}        # (a default_factory)
    extra: Mapping[str, Any] = {}       # further top-level fields, such as "sig": kept
    @property
    def key(self) -> tuple[str, str, int, str]          # (at, device, seq, id): the order everywhere

@dataclass
class Found:  events: list[Event]; problems: list[str]
@dataclass
class Synced: reached: bool; sent: int; heard: int; problems: list[str]

def valid_device(name: str) -> bool                     # DEVICE, and no name Windows reserves (con, prn, aux, nul, com1-9, lpt1-9)
def new_device(kind: str) -> str                        # "phone-7f3a2c1b"; ValueError when the kind can't start a device name
def new_id(seconds: float) -> str                       # a ULID: 48 bits of milliseconds (clamped to [0, 2**48 - 1]), 80 random bits (secrets); ValueError when not finite
def stamp(seconds: float) -> str                        # "2027-01-15T08:00:00Z", kept between 1970 and 9999; ValueError when not finite
def line_of(event: Event) -> str                        # one line without its end; BadEvent when it can't be one
def parse(line: str, device: str) -> Event              # BadEvent when it isn't an event of that device
def read(path: Path) -> Found                           # one journal file; the device is the file's name
def in_order(events: Iterable[Event]) -> list[Event]    # sorted by key, each id once

class Journal:
    problems: list[str]                                 # what opening the home journals found
    def __init__(self, home: Path, device: str, *, meeting: Path | None = None, app: str = "", clock: Callable[[], float] = time.time)
    def write(self, type: str, data: Mapping[str, Any] | None = None, **extra: Any) -> Event
    def events(self) -> list[Event]                     # everything this device knows, in order
    def sync(self) -> Synced

# reference\reducer.py
State = dict[str, Any]
Reducer = Callable[[State, Event], State]               # gives a new state back and changes neither argument
def last_writer(state: State, event: Event) -> State    # the default reducer
class Replica:
    state: State; problems: list[str]
    def __init__(self, reducer: Reducer, *, start: Mapping[str, Any] | None = None)
    def apply(self, events: Iterable[Event]) -> list[Event]            # the ones that were new, in order
```

**Where things are**

1. Each device keeps `home\devices\<device>.jsonl` for itself and for every device it has heard of. That is the truth it works from, so the app does its job with no
   meeting place at all.
2. The meeting place has `<meeting>\<app>\devices\<device>.jsonl`, one file per device, which only that device writes. `app` follows the rule for device names; a bad one is a
   ValueError when a meeting place is given.
3. The meeting folder itself is never made: a drive that isn't there must not become an empty folder. `<app>` and `devices` inside it are made, one level at a time, and when either is there as a link, a Windows junction or not a folder, nothing is read or written: `reached=False`, with one problem that names it.

**A line**

4. JSON with the keys in this order: `id`, `device`, `seq`, `at`, `type`, `data`, then the extra ones. `ensure_ascii=False`, `separators=(",", ":")`, `allow_nan=False`, UTF-8, ended by
   `\n` alone.
5. What `parse` asks: at most `MAX_LINE` bytes; an object; `id`, `at` and `device` that match their whole pattern; the device is the one asked for; `at` a real date;
   `seq` a whole number, not a bool, from 1 to `MAX_SEQ`; `type` 1 to 100 printable characters; `data` an object (missing: `{}`). NaN, Infinity, a number too large for a float (`1e999`)
   and half a character (`"\ud800"`) are refused, wherever they stand. So are objects and lists more than `MAX_DEPTH` deep (Python 3.13 reads 2,000 levels and fails at 5,000, and another reader fails elsewhere, so the limit is a number of our own).
6. A line counts only when it ends in `\n`. What stands after the last `\n` isn't there yet: no event and no problem. A BOM at the start, `\r\n` and empty lines are fine.
7. Raw bytes are split on `b"\n"` and each whole line is decoded as UTF-8 on its own, so a non-UTF-8 line is one broken line and never loses the lines around it. A whole line that is broken is left out and named: `line 7 of phone-1.jsonl is left out: it isn't JSON`. The reason never quotes the line. The lines around it count.
   At most `MAX_NAMED` lines of a file are named; the others are one last problem, `980 more lines of phone-1.jsonl are left out`, so a file of rubbish can't fill the memory.

**Writing**

8. `write` adds the line at home and nothing else. It returns once the line is on the disk (flush and `fsync`). It never syncs; the app calls `sync` when it likes.
9. `seq` is this device's largest known `seq` plus one; at `MAX_SEQ` it stays there, and `id` tells such events apart. `at` is the largest of: the device's clock; its own last `at`; and one second after the newest `at` it knows from another
   device. So what is written after hearing something sorts after it, whatever the clocks say. At the last second of 9999 it stays there.
10. An event that others couldn't read (rule 5, or an extra field with a core field's name) is a BadEvent and leaves nothing behind. A disk that refuses is a JournalError, and
    a journal at home that would pass `MAX_FILE` is one too. After a failed write the next call reads the home journals again, so what is in memory never differs from the disk.
11. A home journal (this device's or another's) whose last line has no end (a crash) is mended when it is opened and before it is added to — **after** rule 12 has verified it is a regular file, not a link/junction, and within `MAX_FILE`: a last line that decodes as UTF-8 and parses as a whole event (ignoring a trailing `\r` or a BOM on the first line) gets its `\n`, any other is cut off, then flushed and `fsync`ed. Only the file's last byte is read to know whether that is needed.
12. A home journal (or `home\devices` itself) that is there and can't be read, is a link/junction or a folder, or is over `MAX_FILE` is a JournalError at opening: going on would give out numbers twice. Non-`.jsonl` files in `home\devices\` are ignored; a `*.jsonl` whose name isn't a device name goes in `Journal.problems`.

**Syncing**

13. `sync` hears first, then sends. Without a meeting place, or when its folder isn't there, isn't a directory or can't be listed: `reached=False`, nothing else.
14. **Hears:** for every `*.jsonl` in the folder, its own too (the home folder may have been lost), the raw lines of events that aren't at home yet (their id isn't, or it is with a later place in the order: rule 18) — with any leading BOM from line 1 dropped and `\r\n` normalised to `\n` — are added to the home journal of that device (mending a cut tail first, flushed and `fsync`ed). Before appending, check that the home journal won't pass `MAX_FILE`: from the first line that would pass it on, that journal's new lines are left out, with one problem in `Synced.problems` for the journal, so the home journal never becomes unreadable at next opening. An `OSError` while writing at home is a problem (not an exception) and marks memory to re-read from disk on the next call. `heard` counts the events added. **Nothing is ever forgotten** because the meeting copy got shorter.
15. **Sends:** when the meeting copy of its own journal lacks an event, the whole home journal is written to `<device>.jsonl.tmp` beside it, flushed and `fsync`ed, and put in its place with `os.replace` (tried 5 times, 50 ms apart, when Windows refuses). `sent` is the number of events the copy lacked. A failure takes the `.tmp` away and is a problem, not an exception. A copy of its own that couldn't be read in Hears (link/junction, folder, over `MAX_FILE`, or couldn't be opened), or that home couldn't take in whole (its limit, a disk that refuses), isn't written over this time.
16. Not read, but named in `problems`: a `*.jsonl` whose name isn't a device name (a sync program's conflict copy: rule below), a link or junction, a folder, a file over `MAX_FILE`, a file that can't be opened. The others go on. Names without `.jsonl` at the end are ignored in silence.
17. One lock (a `threading.RLock`) guards every method, so a page's thread and a timer may share a Journal. Two programs must not use the same device name at once; the docstring says so.

What Syncthing does, from https://docs.syncthing.net/users/syncing.html (read 2026-12-26): on a conflict "one of the files will be renamed to
`<filename>.sync-conflict-<date>-<time>-<modifiedBy>.<ext>`", and conflict copies "are treated as normal files after they are created, so they are propagated between
devices". It "never writes directly to a destination file": its half files are named "`.syncthing.original-filename.ext.tmp` or, on Windows,
`~syncthing~original-filename.ext.tmp`". So a conflict copy has a dot in its name, which no device name has (rule 16), and a half file doesn't end in `.jsonl`. What
other sync programs do is **not known: take the safer reading**, which rules 6, 14 and 16 are.

**Folding**

18. `in_order` keeps, of two events with one id, the one that sorts first, so every device ends with the same. (Two with the same id, `at`, `device` and `seq` but other data can only be forged or faulty: there the first one heard stays.)
19. `Replica.apply` takes any events, in any order, known ones too. When every new one sorts after all it had, they are folded onto the state; otherwise the state is
    folded again from `start`. `start` is deep-copied and never changed.
20. A reducer that raises, or gives back something that isn't a dict, leaves the state as it was for that event, and `problems` names it: `event <id> (<type>) is left out: KeyError`. After
    folding anew, `problems` holds that folding's only.
21. `last_writer`: `"set"` with `{"thing": "<id>", "fields": {...}}` puts each field on the thing (null is a value; if the previous value of `thing` in `state` isn't a mapping, start from `{}` without crashing); `"remove"` with `{"thing": "<id>"}` takes the thing out. Any other type
    or shape leaves the state as it is.

**The shared cases.** `tests\cases.json` is read by the Python tests and by the Android side, so both are held to the same answers:

```json
{"cases": [{"name": "two devices", "readings": [{"phone-1": "<the file's whole text>", "pc-1": "..."}], "order": ["<id>", "..."],
            "state": {}, "problems": 0}],
 "writes": [{"name": "a clock that is behind", "device": "pc-1", "clock": 1766048400, "journals": {"phone-1": "..."}, "at": "2026-12-18T09:00:01Z", "seq": 1}]}
```

`readings` is how the folder looks, one time after the other; after each, what is found is applied to one Replica of `last_writer`. `order` and `state` are the end, `problems` the number of lines
left out in the last reading. A write case has those journals at home, then writes with that clock. Names that must be there: `two devices`, `duplicates`, `out of order`,
`half-written line`, `clock skew`, `the same second`, `line ends`, `a broken line`. At least three write cases: the first event, a clock behind another device's, and the device's own clock gone back.

**`v2\tests\test_phone_sync.py`** copies the block to a temporary folder and runs its tests there (`python -m unittest discover -s tests`), so it is known to stand alone; asks that more than 10 tests
ran; and runs `mypy --strict` on `reference` there (skipped where mypy isn't installed). It names E08.

**Silent questions:** *Broken input?* Rules 5 to 7, 10 to 12. *Huge or hostile?* `MAX_FILE`, `MAX_LINE`, no link is followed, names are checked before a path is made of them. *Limits?* All "at most".
*Twice?* A second `sync` hears and sends nothing. *At once?* Rule 17; two devices write two files. *Time?* Only the clock that is given; no file time is read. Far years are made by adding seconds to 1970: `time.gmtime`
refuses them on Windows (found in the trial). *Windows?* Rules 2, 12, 15; device names have no capitals, since `Phone-1.jsonl` and `phone-1.jsonl` are one file there. *Language?* Names and ids are ASCII and compared as
they stand. *Stored formats?* An unknown field or type is kept, never refused, so an older app can pass on what a newer one wrote. *Offline?* Rule 1. *Failure?* Rules 10, 15. *Packages?* None. *Keys?* None are kept; the README says that whoever
reaches the meeting place can read and write in it. *Privacy?* `problems` quotes no content.

### Tests of step 81

The block's own: each rule above, with a fixed clock and a temporary folder. Besides the acceptance tests' cases: 200 events over 3 devices synced in random orders (a fixed seed) give one state on all; a crash after every byte of a
line (cut the file at each length) never loses an earlier event or gives a problem at the next opening; `fsync` failing; `os.replace` refusing 4 times, then 5 times; two threads writing 50 events each give 100 different `seq`.

---

## Step 82: Prompt and notes (about 3%)

Pins: none. Files: `v2\blocks\phone-sync\README.md`, `prompt.md`, `kotlin-notes.md`; checks for them go into `v2\tests\test_phone_sync.py`. Read: SPEC 11, RECIPE 19.6 (an app that works on its own), 20.4, FEATURES E08, E44, E70;
step 81's code and report.

**A block's text for a prompt is `v2\blocks\<name>\prompt.md`.** Steps 42, 43 and 44 read it by the block's name and give it to `phases.render_prompt` as a value, which is never rendered again. It has no `{{`.

1. **`prompt.md`** is written for the runs of an app that uses the block: at most 8,000 characters, title `# The phone-sync block`, and these sections in this order:
   - `## What it is`: three or four sentences: each device writes what the user does into a journal of its own, they meet in a folder both reach, any order of arrival gives the same state. The Python side is `reference\`, used as
     it is; the phone's side is written in Kotlin after `kotlin-notes.md`.
   - `## For the plan`: name the app's events and what each changes, in a table; name what happens when two devices change the same thing, and use `last_writer` unless the app needs better; write the promise that the phone **works
     with the PC off** for its main tasks, and name each thing that **waits for the PC** (its files, a heavy computation) and how the phone shows it as waiting; say that the **meeting place** is the user's choice, asked in the guide
     book; one step builds the PC's side, one the phone's journal, before any screen that needs them.
   - `## For the guide book`: ask where the two meet, with both choices in plain words. Syncthing: no account, nothing in a cloud, the two must be on at the same time; on the phone the app to install is **Syncthing-Fork**. A
     **cloud folder** the user has already: it holds what was sent, so they never have to be on together, and its company can read it. Say what works with the PC off, and what shows as waiting.
   - `## For the briefs`: the acceptance tests of an app with the block: the phone's main tasks on the emulator with the meeting place out of reach (an acceptance test for the promise), `tests\cases.json` run on both sides, and what the
     app's own reducer does when two devices change the same thing. The builder of the phone's side reads `kotlin-notes.md`.
   - `## For each build step`: copy `reference\` and `tests\cases.json` into the app and don't change them (a wrong one is a finding, not an edit); follow `kotlin-notes.md` for the Android side; never write another device's file; never put a password or key into an event or the meeting place;
     data from the meeting place is outside input.
2. **`kotlin-notes.md`** is for the builder of the Android side. Sections: `## The same on both sides` (a table `| What | Value | Why |` with these seven rows and the reference's own values in backticks: `Device name`, `Event id`, `Time`, `Longest line (bytes)`,
   `Largest file (bytes)`, `Largest seq`, `Deepest nesting`), `## Files`, `## Ids`, `## Times and order`, `## Writing`, `## Reading`, `## Folding`, `## The shared cases` (names every key of `cases.json` in backticks), `## On Android`. Each says the same as step 81's rules,
   shorter. What needs saying besides:
   - The home journal is in the app's own storage, where a file can be put in place by a rename. In a folder the user picked, whether a rename may replace a file is **not known: take the safer reading**: write the file whole, in place.
     A reader that comes in between sees a cut last line, forgets nothing (rule 14), and hears the rest the next time.
   - `seq` (up to `2^53 - 1`) and ULID's 48-bit millisecond timestamp use 64-bit `Long`, never 32-bit `Int`. JSON numbers are compared as values, not as text. A whole number over `MAX_SEQ` in an app's own `data` goes as text.
   - `type`'s 100 characters are Unicode code points, not Kotlin's `length`. What the phone's JSON reader does with one key twice in an object is not known, and no writer of ours makes one: Python takes the last.
   - The device name is kept beside the home journals, so that an app that lost them takes a new name (rule 15 and `new_device`). Both are under `getNoBackupFilesDir()`: Android's own backup, on by default, would put them in the user's
     Google Drive and the name on their next phone (https://developer.android.com/identity/data/autobackup, read 2026-12-26; added after the step).
   - Whether a JSON reader on the phone survives deep nesting is **not known: take the safer reading**: count the brackets outside of texts, and refuse a line over the limit, before it is read as JSON.
   - Capitals: `lowercase()`, never `toLowerCase()`. Kotlin's page says `lowercase()` works by "Unicode mapping rules of the invariant locale"
     (https://kotlinlang.org/api/core/kotlin-stdlib/kotlin.text/lowercase.html, read 2026-12-26), so a phone set to Turkish does the same.
3. **`## On Android`** quotes these, each with its page and the day (all read 2026-12-26), and nothing about Android from memory:
   - https://developer.android.com/training/data-storage/shared/documents-files : `ACTION_OPEN_DOCUMENT_TREE` "allows users to select a specific directory, granting your app access to all of the files" in it. Of the grant for a file the page
     says it "lasts until the user's device restarts", and that the app can "take" the "persistable URI permission grant that the system offers", with `contentResolver.takePersistableUriPermission(uri, takeFlags)`. Whether a folder's grant differs
     is not known: take it every time. The page also cautions: "Even after calling `takePersistableUriPermission()`, your app doesn't retain access to the URI if the associated document is moved or deleted. In those cases, you need to ask permission again to regain access to the URI." From Android 11 on "you cannot use the
     `ACTION_OPEN_DOCUMENT_TREE` intent action to request access to" "The root directory of the internal storage volume.", the root of an SD card, and "The `Download` directory.". So the user picks or makes a folder of its own for the meeting place, and the app asks again if access is lost.
   - https://developer.android.com/reference/androidx/work/PeriodicWorkRequest : "Periodic work has a minimum interval of 15 minutes.", and "execution may be delayed because `WorkManager` is subject to OS battery
     optimizations, such as doze mode." So the app syncs when it is opened and after each write, and the 15 minutes are a second net.
   - Syncthing on Android, https://github.com/syncthing/syncthing-android : "This app is discontinued. The last release on Github and F-Droid will happen with the December 2024 Syncthing version." The fork's page,
     https://github.com/researchxxl/syncthing-android , says: "Head to the "releases" section or F-Droid for builds."
4. **`README.md`** is the design, for a person: `## How it works` (with the folder layout), `## An event` (one whole example on one line, which `parse` takes), `## Order`, `## When two devices change the same thing`, `## The meeting place` (the two choices, and who can read it),
   `## Snapshots`, `## What it can't do`, `## What is here` (a table `| File | What it is |` with every file but `README.md` and `__init__.py`, in backticks; none that isn't there).
   - **Snapshots** gives the format for an app that needs a quicker start: `snapshots\<device>.json` = `{"device", "at": {"<device>": <seq>}, "state"}`, a help only: a journal is never cut because of one. The reference doesn't write them.
   - **What it can't do:** a journal ends at 100 MB (about 500,000 events of 200 bytes); then the app takes a new device name, after a sync under the old one. A clock years ahead pulls everyone's times ahead, since later must sort later: an app that shows a time to the
     user keeps the phone's own time in `data`. Whoever reaches the meeting place can write into it: an app that acts on what it hears checks a signature (SPEC 11.1's `sig`, which stays in `extra`). Once its device has synced again (and still has its home journal), a conflict copy can be deleted: that device sends its whole journal from home.

**Silent questions:** *Limits?* `prompt.md` is at most 8,000 characters. *Stored formats?* The notes and the reference change together: `test_step82` compares their numbers. *Language?* The prompt tells what to ask the user, in English; the app's own language is the plan's; Kotlin uses `lowercase()`. *Offline?* `prompt.md` requires the "works with the PC off" promise and acceptance test. *Keys?* `prompt.md` forbids putting passwords or keys in events or the meeting place. *Privacy?* The guide book says who can read the
meeting place. The rest: n/a, since these are texts.

### Tests of step 82

The links in the three texts name files that are there; the seven rows equal the reference's constants; every quoted page has a day.

---

## Step 49: The map (about 7%)

Pins: **A027, F006, M001–M004, M007–M017, M037** (its pure half: what a brief may change), **W009**. Module: `v2\thinkerer\flows\maps.py` (about 700 lines), tests `v2\tests\test_maps.py`. Read: `runner\maps.py` (all of it, the model),
`runner\tests\test_maps.py`, `runner\tests\test_projectwork.py` 66–104, `runner\idle_runner.py` 1470–1485 and 1488–1496; FEATURES' lines of the pins; `v2\thinkerer\store\work.py` 44–60 (`Step`).

**M044, M053 and M054 aren't this step's:** they are the page's look and the draft, which come with steps 78 and 50 (see "Changes other files need"). Don't name them in a docstring.

A port of v1's module: the same names, the same words in every problem and every line of a comparison, for this module's sentences reach the user and Claude's prompts. It works only on what it is given: no file, no clock, no Context. What
differs from v1 is listed here, and nothing else does.

```python
MAP = "MAP.md"; MAX_TEXT = 1_000_000; MAX_DEPTH = 20
class Change(TypedDict): text: str; parts: list[str]
@dataclass class Part            # as v1
@dataclass class Connection      # as v1
@dataclass class Map             # as v1, and:
    intro: str = ""              # the text between the title and the first section
    other: str = ""              # every section that is neither Parts nor Connections, with its heading
class MapError(ValueError): problems: list[str]

def make_id(name) ; def parse(text) -> Map ; def problems(text) -> list[str] ; def render(m) -> str
def clean(text, width=200) ; def unique_id(m, name)
def add_part(m, name, line="", inside="", note="") -> str ; def edit_part(m, pid, name, line, note) ; def move_part(m, pid, inside) ; def remove_part(m, pid) -> list[str]
def connect(m, a, b, label="", note="", both=False) ; def edit_connection(m, k, label, note, both) ; def disconnect(m, k)
def compare(old, new) -> list[Change] ; def only_code_changed(old, new) -> bool
def settle_code_lines(before: str | None, after: str | None) -> tuple[str | None, str]        # new: v1's settle_brief_map without the file
def part_tag(step_text) ; def strip_tags(text) ; def tag_problems(m, steps) ; def progress(m, steps) ; def steps_of(m, pid, steps) ; def walk(m) ; def built_by(m, steps)      # steps: Iterable[store.work.Step]
def rough_text(section, title="") -> str
def merge(base, ours, theirs) -> tuple[Map, list[str]]
def shown_at(m, pid, inside="") -> str ; def code_units(code, scopes) -> list[str]
```

**Reading and writing**

1. A BOM is dropped. Lines end at `\n`, `\r\n` or a lone `\r` and at nothing else (v1's `splitlines` also cut at characters such as U+2028, so its line numbers could differ from an editor's).
2. **The user's own text stays.** v1 dropped what isn't a part or a connection as soon as the map was written back. Now `intro` and `other` keep it, blank lines inside included, ends trimmed. `render` writes the title, `intro`, Parts, Connections, `other`, each
   with one blank line between. `parse(render(m)) == m` for every map that `parse` gave. A second `note:` or `code:` line under one part adds to the first (v1 kept the last one only).
3. `# Map` alone is a map without a title (v1 read the title "Map"). `# Map of things` is titled "Map of things". Only the first `# ` heading before the first `## ` section is the title (track a `saw_title` flag, not `not m.title`), so a `# ` line after `# Map` stays in `intro` and `parse(render(m)) == m` holds.
4. More than `MAX_TEXT` characters: one problem, `the map is longer than 1,000,000 characters`, and nothing else is read. A part deeper than `MAX_DEPTH` levels: `line 24: the parts go deeper than 20 levels`, said once for the file.
5. `make_id` folds letters to their plain form first (NFKD without the marks, and `ı` to `i`): `Çalışma Işığı` gives `calisma-isigi`, where v1 gave `al-ma-i`. Existing ids are never made anew.
6. `rough_text` puts the title through `clean`.

**The operations**

7. **A refused operation leaves the map as it was.** v1's `remove_part` emptied the map before it refused to. An unknown part is `there is no part "zz"`, also in `edit_part`, `move_part`, `remove_part` and `steps_of` (v1: a KeyError); a number of a connection that isn't there, negative ones too, is
   `there is no such connection`.
8. `clean` also turns control characters and half characters into spaces, and a text cut at its width has no space at its end, so what was typed reads back the same.
9. `add_part` and `move_part` refuse to go below `MAX_DEPTH`: `the parts can't go deeper than 20 levels`.

**Comparing**

10. Two connections between the same two parts are two things (v1 kept one). When any of the compared maps has more than one from a to b, those are told apart by their label too; two with the same label, by their order.
11. A change in `intro` or `other` is said last: `changed the text around the parts and connections`, with no parts. It is more than `code:` lines, so `only_code_changed` is False. A changed title isn't listed, as in v1.
12. `settle_code_lines`: with no map before, or no difference, `(after, "")`. Only `code:` lines differ: `(after, "")`. Anything else (more changed, one of the two can't be read, the map deleted): `(before, "the brief changed more than code: lines in MAP.md, so the map was put back")`.

**Merging** (`ours` is the app's own map, "the project's" in the words; `theirs` the idea's)

13. None of the three maps that are given is changed. The parts merge as in v1, field by field, with v1's words.
14. **A part that has to move is said.** Its holder is gone: it goes to the top, `"New" (new) is at the top now, since the part that held it is gone`. Both sides' moves would put it inside itself: the first part actually in the cycle in the map's order (i.e. walking `parent` returns to `pid` itself, never detaching a child outside the cycle) goes to the top, `"A" (a) would be inside itself, so it is at the
    top` (as in v1, the other part then stays where the project has it). Deeper than `MAX_DEPTH` (checked top-down after building the tree): `"Q8" (q8) is at the top now, since it was more than 20 levels deep`. v1 did the first two in silence.
15. **Connections merge by the same rules as parts (label, note and direction one by one), and clashes are said** (v1 kept the project's in silence; use `<->` for two-way connections, as `compare` does), told apart as in rule 10:
    - `the connection "A" -> "B" changed on both sides; the project's stays`
    - `the connection "A" -> "B" was added on both sides; the project's version stays` (only when they differ)
    - `the connection "A" -> "B" was removed from the project's map, so the idea's changes to it were left out`
    - `the idea removed the connection "A" -> "B", but it changed on the project's map meanwhile, so it stays`
    - `the connection "A" -> "B" was left out, since one of its parts is gone`: only when a side had added or changed it, and then it is the only line about it.
16. `intro` and `other` each: the side that changed it wins; both changed it differently: the project's stays, with one line `the text around the parts and connections changed on both sides; the project's stays`. The title is the project's.
17. No parts left: MapError `the merged map has no parts`.

**The rest**

18. `code_units` compares without regard to capitals, reads `\` as `/`, drops a leading `./`, and ignores empty code strings. The units come back as they were given; `scopes` may be any iterable.
19. `flows\registry.py`: `NOT_FLOWS` gets `"maps": "the map of an app as data; its runs and draft come with step 50"`. `test_the_folder` in `test_registry.py` lists the names: `maps` is added there.

**Silent questions:** *Broken input?* `problems` and MapError with every fault, each with its line. *Huge?* Rule 4. *Limits?* At most `MAX_TEXT` characters, at most `MAX_DEPTH` levels, `clean` widths at most 80/200/400 characters. *Twice?* Every reading function gives the same again; `add_part` twice makes two parts (`-2`). *At once?* n/a: no shared state; step 50 holds the lock
around the draft. *Time?* None. *Windows?* The caller keeps the file's line ends (`files.read_doc` / `write_doc`). *Language?* Rules 5 and 18. *Stored formats?* Every MAP.md v1 reads, this reads the same, but for rules 1 to 4. *Offline, Packages, Keys?* n/a (pure data, standard library only). *Failure?* Rule 7. *Privacy?* A problem quotes at most 60
characters of the user's own map, on their own page.

**For step 50's brief:** "Leave it out" can be made of `merge` with the maps the other way round, but the sentences then say "the idea" for the wrong side; it needs its own words. What the idea removed goes without a clash line, the parts inside included: the page shows
`compare(ours, merged)` beside the clashes, and that names each one. A map whose text would be longer than `MAX_TEXT` isn't saved, since it couldn't be read again. `path`, `children`, `within` and `shown_at` raise KeyError for an unknown part: a page checks an id from
its address first.

### Tests of step 49

`test_maps.py` ports every case of v1's `test_maps.py` and of `MergeTests`, with their IDs, then the rules above. Besides the acceptance tests' cases: 300 random maps (a fixed seed) where `parse(render(m)) == m`; the same maps changed at random on two sides, where the merged map reads back as it is, and a part of one side
that isn't in it is one the other side removed.

---

## Step 83: Reading v1 (about 7%)

Pins: none (SPEC 9.2, 9.4). Files: `v2\thinkerer\migrate\v1.py` (about 330 lines), `v2\tests\v1_data.py` (about 260), `v2\tests\test_v1.py`. Read: SPEC 9.2 to 9.4; v1's `runner\lab.py` 1–130 and 640–700, `runner\tasks.py` 12–60, `runner\attachments.py` 1–110, `runner\projectwork.py` 1–100 and 367–395, `runner\idle_runner.py` 180–192 and
418–450; v2's `store\ideas.py` (`parse_proposal`, `idea_key`), `store\work.py` (`parse_progress`), `store\files.py` (`safe`, `_read_bytes`), `migrate\copy_data.py` 140–170.

**What it is for:** steps 84 to 87 read v1's folder through this one class: to list its facts, to move it and to check the move. So it says what is there, as it stands, and decides nothing.

```python
class NotV1(Exception)                  # in plain words why the folder isn't v1's data
@dataclass(frozen=True)
class Problem:  path: str; why: str     # path from the root, with "/"; why never quotes the content
@dataclass(frozen=True)
class Idea:     line: str; gemini: bool; key: str; link: Mapping[str, Any] | None      # link: the entry of state\inbox.json as it stands
@dataclass(frozen=True)
class Proposal: path: str; text: str; head: ideas.Proposal; where: str | None          # where: P034's project
@dataclass(frozen=True)
class Project:  name: str; folder: str; table: Mapping[str, Any]; strict: bool; itself: bool; registered: bool
@dataclass(frozen=True)
class Item:     slug: str; path: str; item: Mapping[str, Any]; progress: work.Progress | None; project: str | None; home: str | None; requests: bool; finished: bool
@dataclass(frozen=True)
class OldShape: kind: str; path: str; count: int = 1

def where_it_lives(text: str, projects: Iterable[str]) -> str | None       # v1's lab.where_it_lives, unchanged

class V1:
    root: Path; problems: list[Problem]
    def __init__(self, root: Path)      # NotV1
    def data(self, rel: str) -> bytes | None           # the bytes as they stand, for hashes and copies
    def text(self, rel: str) -> str | None             # UTF-8, line ends and BOM as they stand
    def json(self, rel: str, default: T) -> T          # T is a dict or a list; the default when it isn't there or isn't that
    def names(self, rel: str, *, folders: bool) -> list[str]      # what is in a folder, sorted; [] when it isn't there
    def ideas(self) -> list[Idea] ; def proposals(self) -> list[Proposal] ; def projects(self) -> list[Project]
    def items(self) -> list[Item] ; def runs(self) -> list[dict[str, Any]] ; def old_shapes(self) -> list[OldShape]
```

1. **Read only.** Nothing is written, no lock is taken, no git or other program is started, no file is opened for writing.
2. **NotV1:** not a folder; no real `ideas\` folder in it (a symlink or junction at `ideas\` is refused too); or an `app.json` in a real (non-link) folder of `projects\` (that is v2's data).
3. **A missing file is normal** and gives nothing. **A file that is there and can't be read is a Problem**, once, however often it is asked for: it can't be opened, it isn't UTF-8, it isn't JSON (or contains non-standard `NaN`/`Infinity` constants), it isn't the kind asked for. A leading UTF-8 BOM is accepted in JSON files and `projects.toml` (`text` keeps the BOM verbatim). The rest is read. What the migration does about them is step 85's (see "Changes other files need").
4. **Paths** go through `files.safe`. `data`, `text`, `json` and `names` never raise `UnsafePath`: a path `files.safe` refuses isn't read and returns `None`, `default` or `[]` (recording a Problem: at the link's own path for a link or junction, at the path asked for otherwise, since a missing file and a refused one must not look alike; `names` also checks `is_symlink() or is_junction()` on each entry it lists and records a Problem if the folder itself isn't a directory or can't be listed). The root may be reached through a link. A file is read with `files._read_bytes`, which waits out the instant in which v1 replaces it.
5. **Ideas:** v1's `parse_inbox`: `- ` lines under `## Your ideas`, then those under `## Gemini's suggestions`, each stripped; a BOM is dropped. `link` is None when there is no entry or the entry isn't an object.
6. **Proposals:** `ideas\proposals\*.md`, by name. `head` is `ideas.parse_proposal(name, text)`, and `where` is `where_it_lives(text, ...)` over the registered projects in `projects.toml`'s order.
7. **Projects:** the tables of `projects.toml` in its order, then each folder of `projects\` whose name isn't already in `projects.toml` ignoring case (not registered; names with a dot in front aren't projects). `folder` is the `path` as it stands, "" when missing or not text. `itself`: the name is `_claude` (ignoring case), or `folder` matches the root (case and slashes normalised against `root` and `root.resolve()`).
   **`strict` errs on the safe side:** it is False only for `privacy = "normal"` (spaces and capitals aside) or no `privacy`. Any other value is strict. A project that isn't a table is strict, with a Problem; so is one whose privacy is neither normal nor strict, and two names that differ only in capitals when either is strict. **When `projects.toml` is there and can't be read (or its `projects` key isn't a table), every project is strict**, with one Problem.
8. **Items:** each folder of `lab\`. `item` is `item.json` whole, unknown fields too. No `item.json`, a broken one or an empty one (empty file or `{}`): one Problem at `lab/<slug>/item.json`, and the folder isn't an item. `progress` is `work.parse_progress` of `PROGRESS.md`, or None. `finished`: its state is DONE. `requests`: `item["requests"]` is exactly true. `project` and
   `home` are None when missing, empty or not text.
9. **Runs:** the objects of `state\runs.json`; how many entries weren't objects is one Problem.
10. **Old shapes** (SPEC 9.4's case 8), sorted by kind and path (`cost_title` and `gemini_suggestions` only when `count > 0`; links never followed):

    | Kind | Where |
    |---|---|
    | `guide_change`, `guide_attached` | `lab/<slug>/.guide/state.json` has `change`, `attached` |
    | `guide_discussion` | each `lab/<slug>/.guide/change-*.md`, and `lab/<slug>/GUIDE-CHANGE.md` |
    | `base_session` | `lab/<slug>/item.json` has it |
    | `ideas_looks` | each folder of `ideas/looks/` |
    | `cost_title` | `state/runs.json`; count: records without a `cost_key` whose title ends in `detail the plan`, `answer your guide change` or `change the plan to match the guide` |
    | `council` | `state/council.json` is there |
    | `gemini_suggestions` | `ideas/inbox.md`; count: Gemini's lines without a link |

**The made-up folder.** `v1_data.build(base: Path, *, with_git: bool = True) -> Path` makes `base\v1` (what it returns) and `base\folders\<name>` (the user's folders). The times written in it are fixed, and two builds give the same bytes, but for the places that hold the folder's own path. With git: the three folders and copies are real repositories (the strict one's copy a sparse checkout made as v1's `copies.make` does it: `sparse-checkout set
--no-cone /* !readings/`), and `ideas\` and `projects\` have a `.git`. With `with_git=False`, the same files are written under `base\v1` without `.git\` or `copies\`. Git's user is `Test`, `test@example.com`, its dates are fixed, nothing asks for a signature. The names below are what the acceptance tests and steps 84 to 87 look for:

| Case of SPEC 9.4 | What is there |
|---|---|
| 1 finished app and more work on it | `lab\film-shelf-for-my-evenings\` (kind app, project null, `home` = the `path` of `[projects.film-shelf]`, DONE) and `lab\a-new-look-for-film-shelf\` (project film-shelf, with `.guide\design.json` and a `pick`), with their approved proposals in `ideas\proposals\` |
| 2 a registered project | `[projects.note-keeper]`, `lab\sort-notes-by-place\` (steps left), `ideas\proposals\sort-notes-by-place.md` (`## Where it lives` naming `note-keeper`), `ideas\proposals\audit-setup-note-keeper.md`, and in `projects\note-keeper\`: `MAP.md`, `requests.json`, `results.json`, `units.json` |
| 3 approved, not registered | `lab\rain-watcher\` (kind app, no project, no home) and its APPROVED proposal |
| 4 waiting, with attachments | `ideas\proposals\quiet-timer.md` (PROPOSED), `ideas\attachments\quiet-timer\`, and `ideas\attachments\idea-<hash>\` of an idea without a proposal, each with `index.json`, `NOTES.md`, and at least one attached file listed in `index.json` |
| 5 strict | `[projects.lab-notes]` with `privacy = "strict"` and one `extra_deny`; its folder has `main.py`, `.claude_audits\config.json` with `"never_read": ["readings/"]`, and a file in `readings\`; `copies\lab-notes\` is sparse (has `main.py`, no `readings\`) |
| 6 itself | `[projects._claude]`, whose path is `base\v1` |
| 7 requests | `lab\note-keeper-requests\` (`"requests": true`) |
| 8 older shapes | all kinds of the table above: the guide ones in `lab\sort-notes-by-place\`, whose `MAP.md` and `GUIDE.md` have `\r\n`; `base_session` in rain-watcher; `ideas\looks\a-new-look-for-film-shelf\pick.json` while `projects\film-shelf\looks\` isn't there; `runs.json` with the three old titles and `write the plan`; an empty `state\council.json`; one Gemini line with a link and one without |

Also there, since facts are read from them (9.4): `state\` `proposals.json`, `decisions.json`, `attempts.json`, `settings.json`, `keep_going.json`, `hold.json`, `meta.json`; `ideas\` `about-me.md` (made up), `taste.json`, `learned.md`; `logs\` (with at least one dated log file); `PAUSE`. Each piece of work has `item.json`, `PROPOSAL.md`, `PLAN.md`, `PROGRESS.md`, `MAP.md` and `GUIDE.md` in the shape v1's code writes.

**Silent questions:** *Broken input?* Rules 3, 7, 8 (`NaN`/`Infinity` in JSON refused as a Problem; BOM accepted in JSON and `projects.toml`; broken files never overwritten). *Outside input / Huge?* Paths go through `files.safe` (links, junctions, `..`, reserved names refused without raising); the user's own files are read whole, no size limit. *Limits?* None (n/a). *Twice?* The same answer, read again from the disk; problems don't pile up. *At once?* The migration runs with v1 paused (SPEC 9.2); rule 4 covers the rest. *Time?* None read. *Windows?* Bytes stay as they are; `path` uses `/`; `projects\` and `itself` compare ignoring case. *Language?* Slugs and names
as they stand; section names of the inbox without regard to capitals, as v1. *Stored formats?* That is the step. *Offline, Packages, Keys?* n/a (local disk, standard library only, no secrets read or logged). *Failure?* Nothing to leave behind. *Privacy?* Problems quote no content, and the module prints and logs nothing.

### Tests of step 83

`test_v1.py`: each rule on a small folder of its own; each kind of old shape alone and none at all; a JSON file with a BOM; a proposal with `\r\n`; an item whose `project` is a number; `Where it lives` with two projects (the first in `projects.toml`'s order) and with the name outside the section. The fixture: each file reads with v1's own shape rules, and no
name of SPEC 9.2 is in it.

---

## Calls made in this brief (for the checker)

What SPEC and PLAN left open, or what this brief changes in them. Please look at each one.

1. **Each device has a full home copy** of every journal, and the meeting place is only where they are handed over. SPEC 11 has the journals in the meeting place. Without this the phone couldn't work with the meeting place out of reach, and a sync program that empties a folder would lose the user's data.
2. **`at` runs ahead of a slow clock** (rule 9 of step 81), and **`id` is the 4th tie-breaker in the sort key** `(at, device, seq, id)`. SPEC 11 orders by (`at`, `device`, `seq`) and says nothing of clocks that differ; with the plain clock, an answer given on a phone an hour behind would lose to what it answered, and adding `id` makes the order strictly total. The price: a clock years ahead pulls every time after it ahead.
3. **Device names are lower case only.** SPEC 11.1 allows letters, digits, `-` and `_`.
4. **Snapshots are described, not built.** SPEC 11 calls them optional; the journal of a normal app is a few thousand lines, read whole each time.
5. **A block is a folder under `v2\blocks\`, and its text for prompts is `prompt.md`.** PLAN says only "a plan prompt can include it by name".
6. **M044 goes to step 78, M053 and M054 to step 50:** they stood with step 49 because of their letters, but one is the page's look and the others are the draft.
7. **The map keeps the user's own text** (`intro`, `other`). v1 dropped it in silence.
8. **Connection clashes and parts that had to move are said** in a merge. v1 was silent about both.
9. **FEATURES M004 says crossed moves end "with both parts at the top level".** v1's code puts one there and leaves the other where the project has it. The brief keeps what v1 does: the project's own move stays.
10. **Everything that isn't plainly normal is strict** when v1's `projects.toml` is read. v1 itself treats only the exact word `strict` so.
11. **Step 83 finds, step 85 decides:** a broken file doesn't stop the reader, and it is never left out in silence.
12. **`v1.py` calls `files._read_bytes`,** a private name, for its retry. Making it public is a change in a file that isn't this chat's (below).
13. **All four steps run at high effort** (the user's word), so they aren't part of trial X1.

## Changes other files need (for the G5 chat, at the merge)

| File | Change |
|---|---|
| PLAN, step 49's IDs | without M044, M053, M054 |
| PLAN, step 50's IDs | with M053, M054; add to its text: "Leave it out needs its own words, not `merge`'s"; its brief takes the lines "For step 50's brief" at the end of step 49 here |
| PLAN, step 78's IDs | with M044 |
| PLAN, step 42 | a plan names each block it uses under `## Blocks`: `- phone-sync: <why>`; the plan prompt gets the `prompt.md` of the blocks it may use; add `"blocks"` to `engine\phases.py:PLACEHOLDERS` |
| PLAN, step 43 | the guide prompt of an app with a block gets that block's `prompt.md` (so it sees `## For the guide book`) |
| PLAN, step 44 | the brief and step prompts of an app with a block get that block's `prompt.md`, and the runs may read `v2\blocks\<name>\` |
| PLAN, step 82 | its test in words: "a prompt gets the block's text by its name, and the Kotlin notes' numbers are the reference's" |
| SPEC 11 | "a device never writes over its own copy that it couldn't read or take in whole"; "the device name is kept beside the home journals"; "each device keeps a copy of every journal at home; the meeting place is where they are handed over"; the rule for `at` and the 4-tuple sort key `(at, device, seq, id)` (call 2); device names in lower case, in 11.1 too; snapshots aren't written by the reference; a full journal: sync first, then a new device name; on the phone the home journals and the name are kept out of Android's own backup |
| SPEC 11, Syncthing | nothing: "the maintained fork (Syncthing-Fork)" is still right. It is kept at github.com/researchxxl/syncthing-android now (seen 2026-12-26) |
| SPEC 8.5 or the map's section | the map keeps text outside its two sections; a merge says every clash, connections included |
| PLAN, step 84 | `v1.py` lists proposals whose name starts with `_`; v1 and v2's `load_proposals` skip them. `facts` counts them the same way in both layouts |
| PLAN, step 85 (safety) | before `copies\` is copied whole, each strict project's copy is checked for the files it mustn't hold: v1 leaves them out only for the exact word `strict`, and `v1.py` is stricter. A folder of `projects\` with `registered` False has no known privacy: it is copied, and nothing reads it as "may be read" |
| PLAN, steps 85 and 86 | the made-up folder has the old root's path only in `projects.toml` and the `item.json` files, and no work folder with its own `.git` (`lab\<slug>\app\`, `repo\`), `.map\` or `copy.json`: these steps add what they need to `tests\v1_data.py` |
| SPEC 9.2, step 1 | "and `v1.py` reports no problem, or the user has said yes to each" |
| FEATURES M004 | "end with one of them at the top level and the other where the project's map has it" |
| `store\files.py` | `_read_bytes` could be `read_bytes`; then `migrate\v1.py` uses that |
| `test_registry.py` | both branches add names to `NOT_FLOWS` and to `test_the_folder`: the merge keeps both |
| `MANIFEST.json` | both branches add entries: the merge keeps both, and the hashes are checked by the gate |

**The merge was tried** in a throwaway clone on 2026-12-26 (`v2` at `74b138c`, `v2-side` at `d4b969d`): 2020 of 2020 tests ran, 9 skipped, none failed. Only the last two files of the table conflict. In `MANIFEST.json` take `v2`'s side (its `test_step40.py` is sealed, this branch's isn't yet) and add
this branch's four entries (81, 82, 49, 83). In `test_registry.py` the list gets the names of both sides, sorted.

**Bugs found in files that aren't this chat's:** none.

**Owed after the merge:** these four steps have no group check of their own. They are read in the next group check (G5's), so its prompt names their commits (RECIPE 7.5).

## Rows for the logs (for the G5 chat)

**CATCHES.md** (the brief's trial on a throwaway version):

| Date | Step | What was wrong | Built by | Caught by | Cost to fix |
|---|---|---|---|---|---|
| 2026-12-26 | 81 | `time.gmtime` refuses years far ahead on Windows, so one event with a wrong clock would have stopped every write after it | Claude (Opus, the throwaway) | the trial on a throwaway version (20.5) | a line in the brief, before any code |
| 2026-12-26 | 49 | v1 loses the user's own text in MAP.md, a second connection between two parts, and every clash between connections, all in silence | v1 | the brief (reading v1's code for the port) | rules in the brief |
| 2026-12-26 | 49 | FEATURES M004 describes a result v1's code doesn't give | Claude (the feature list) | the trial on a throwaway version (20.5) | a line in the brief and in FEATURES |
| 2026-12-26 | 83 | The privacy gate refuses the made-up git address in a fixture | Claude (Opus, the throwaway) | the gate, in the trial | a line in the brief |
| 2026-12-26 | 81 | The brief let a device write over its own copy in the meeting place when that was too large to read, let what it hears push its home journal over the limit (the app then couldn't open it), and mended a cut line before looking whether the file was a link (safety) | Claude (Opus, the brief) | the brief check (Gemini) | rules and tests, before any code |
| 2026-12-26 | 83 | A folder that differs only in capitals from a strict project in `projects.toml` would have counted as a second project that isn't strict (safety) | Claude (Opus, the brief) | the brief check (Gemini) | a rule and a test, before any code |
| 2026-12-26 | 81 | A test of the brief check asked that 2,000 nested levels be refused, which Python 3.13 reads: no build could have passed it | Gemini (the brief check) | the changed tests, run again on the throwaway version (20.5) | a limit of our own in the brief |
| 2026-12-26 | 81 | A meeting-place file full of broken lines would have made one message for each, millions in the worst case | Claude (Opus, the brief); not seen by the brief check | the review of the brief check | a rule and a test, before any code |

| 2026-12-26 | 81 | Rule 15 let a device write its shorter journal over its own copy when home couldn't take that in whole; nor did a forged `seq` at the limit leave it able to write (safety) | Claude (Opus, the brief); not seen by the brief check | the builder's report (its doubts) | a line of code each, two tests |
| 2026-12-26 | 82 | The brief's Android notes said nothing of Android's own backup, which is on by default: the journals would have gone to the user's Google Drive unasked, and the device name to their next phone, where two phones overwrite each other (safety) | Claude (Opus, the brief); not seen by the brief check | the builder's report (its doubts), then the page read by the conductor | a rule in the notes and a line in the other two texts |
| 2026-12-26 | 49 | Of two `note:` or `code:` lines under one part only the last was kept, and writing the map back lost the other in silence (safety) | v1; not seen by the brief or its check | the builder's report (its doubts) | three lines and a test |
| 2026-12-26 | 49 | v1's line patterns took quadratic time on a long run of spaces (1.4 s for 20,000, about an hour near the length limit) | v1; not seen by the brief or its check | the builder, timing v1's patterns before writing | none: written the other way from the start |

**PROCESS.md, cost:**

| Step (S1) | Builder, effort | Tokens | Tool calls | Minutes | Brief's estimate | Green at the first try | Notes |
|---|---|---|---|---|---|---|---|
| 81 | Sonnet, high | 198,817 | 33 | 11.9 | 6% | yes | 2 failures before green, both in its own tests. 3 safety doubts: one was a hole in the brief, closed by the builder; one a small fix by the conductor; one settled by a rule |
| 82 | Sonnet, high | 170,249 | 31 | 8.1 | 3% | yes | 3 safety doubts: one was a gap in the brief (Android's backup), closed by the conductor with the page (one web-fetch agent, 23,085 tokens); one a clearer message; one accepted |
| 49 | Sonnet, high | 203,448 | 26 | 11.3 | 7% | yes | no failure before green. 2 safety doubts: one a loss v1 had too, closed by the conductor; one passed on to step 50 |
| 83 | Sonnet, high | 256,660 | 33 | 10.2 | 7% | yes | 1 failure before green (mypy: four types missing). 2 safety doubts, both passed on to step 85 |

---

## Checked by Gemini (Gemini Neon, 2026-12-26)

### Findings

- **must (`safety`) — Step 81 (`S1-brief.md` rules 3, 11–12, 14–16; `test_step81.py`), sync data loss, home-journal overflow, and link/junction order:**
  1. Rule 15 refused to overwrite this device's own meeting copy only when it couldn't be opened or was a link, missing an oversized (> `MAX_FILE`) or directory copy: because Hears skips files over `MAX_FILE` (rule 16), Sends saw 0 events and would overwrite the oversized meeting copy, losing any events home didn't have. Fixed rule 15 so Sends skips overwriting whenever Hears couldn't read the copy (link/junction, folder, over `MAX_FILE`, or open error), and explicitly requires `flush` + `fsync` on `<device>.jsonl.tmp` before `os.replace`.
  2. Rule 14 appended heard raw lines to `home\devices\<device>.jsonl` without capping home size at `MAX_FILE`, without stripping a line-1 BOM or `\r`, and without mending a cut tail or `fsync`/error handling: a meeting file pushing home over `MAX_FILE` would trigger rule 12 (`JournalError`) on next opening and lock the app out, and a mid-file BOM would break parsing. Fixed rule 14 to mend first, strip a leading BOM and normalise `\r\n`, refuse appends that would pass `MAX_FILE` (recording a problem in `Synced.problems`), `flush` + `fsync`, and turn `OSError` into a problem + reload on next call.
  3. Opening must run rule 12 (regular file, not link/junction, within `MAX_FILE`) **before** rule 11 (mend/truncate) so a symlinked home journal is never truncated outside `home`; rule 3 also refuses symlinked/junctioned `<app>` or `devices` folders in the meeting place, and rules 12/16 cover Windows junctions (`is_junction()`).
  4. Added tests in `test_step81.py` for invalid `app` names (`"../escape"`, `"App"`, `"con"`), oversized meeting copies not read or overwritten, oversized home journals raising `JournalError`, and hearing capped at `MAX_FILE`.
- **must — Step 81 (`S1-brief.md` rules 7, 19, 21, `new_id`; `test_step81.py`), per-line UTF-8 decoding, `new_id` bounds, and missing acceptance coverage:** `test_step81.py:test_line_ends` requires `b"\xff\xfe\n"` on line 1 to leave line 2 readable, which needs splitting raw bytes on `b"\n"` and decoding per line, unstated in rule 7; `new_id(seconds)` didn't clamp timestamps to ULID's 48-bit ms range `[0, 2**48 - 1]` or reject non-finite floats (producing an invalid ULID on negative or > year-10889 clocks). Fixed rule 7, `new_id`, rule 19 (`start` deep-copied), and rule 21 (non-mapping `state[thing]` guard). Added acceptance tests in `test_step81.py` for deep JSON nesting, `MAX_LINE` in `read`, non-finite/out-of-range `stamp`/`new_id`, `in_order` keeping the lower key on duplicate `id`, `Replica` clearing `problems` on refold and preserving `start`, and switched `test_the_shared_cases` from `seen.update` to `journal.in_order`.
- **must — Step 82 (`S1-brief.md` rule 1, "Changes other files need"; `test_step82.py`), brief-vs-test mismatch and missing step 43 prompt wiring:** `test_step82.py:test_it_speaks_to_each_run` required `kotlin-notes.md` inside `## For each build step`, where the brief omitted it; and `prompt.md` has `## For the guide book` while the brief and "Changes other files need" wired only steps 42 and 44 (missing step 43's guide prompt and `"blocks"` in `engine\phases.py:PLACEHOLDERS`). Fixed the brief, "Changes other files need", and `test_step82.py` (docstring, asserting both Syncthing URLs and `shown is not None`).
- **must (`safety`) — Step 83 (`S1-brief.md` rules 2–4, 7, fixture table; `test_step83.py`), `UnsafePath` contract, case-insensitive strict safety, and fixture brief-vs-test mismatches:**
  1. `test_links_arent_followed` asserts `r.text("../outside/item.json") is None`, whereas rule 4 didn't state that `data`/`text`/`json`/`names` catch `UnsafePath` rather than raising. Fixed rule 4 (`UnsafePath` caught, `names` skips links/junctions with a Problem) and rule 2 (`NotV1` refuses symlink/junction `ideas\` and skips links in `projects\`).
  2. Matching unregistered `projects\` folders against `projects.toml` case-sensitively on Windows could emit a duplicate non-strict `Project` for a strict project differing only in case, and a non-table `projects` key (`projects = 3`) in `projects.toml` wasn't required to mark all projects strict. Fixed rule 7 (case-insensitive matching, non-table `projects` -> all strict, normalised `itself` root path comparison) and added tests in `test_step83.py`.
  3. `test_step83.py` asserted `ideas\proposals\sort-notes-by-place.md` (`where == "note-keeper"`) and `copies\lab-notes\main.py`, neither of which the brief's fixture table named; `test_case_4` didn't verify each attachment folder has at least one file, `test_case_8` split `inbox.md` on `\n` only, and `test_it_is_made_up_and_the_same_every_time` decoded files without `errors="replace"`. Fixed the fixture table and `test_step83.py`.
- **must — Step 49 (`S1-brief.md` rules 3, 14; `test_step49.py`), `# Map` title-steal and cycle-descendant detachment:** Copying v1's `not m.title` check with rule 3 (`# Map` -> `title == ""`) steals a `# ` line in `intro` as the title and breaks `parse(render(m)) == m`; copying v1's `if up in seen:` cycle check detaches children of a cycled pair that appear earlier in map order. Fixed rule 3 (`saw_title` flag), rule 14 (`up == pid`, top-down depth pruning), and added tests in `test_step49.py` (including `intro` + `other` clash giving one line).
- **should — Step 83 (`S1-brief.md` rules 3, 6–8, 10, silent questions; `test_step83.py`), BOM in JSON/TOML, `NaN`/`Infinity` (RECIPE 8.1), and rule clarifications:** Stated that `V1.json` rejects `NaN`/`Infinity` as a Problem (answering RECIPE 8.1) and strips leading BOMs on JSON and `projects.toml` (tested in `test_step83.py`), clarified `proposals().where` uses registered projects in `projects.toml` order, `folder == ""` on non-text `path`, empty `{}` `item.json`, `count > 0` for `cost_title`/`gemini_suggestions`, and `with_git=False`.
- **should — Step 82 (`S1-brief.md` rules 2–4), Kotlin `Long`, Android moved/deleted folder caution, and conflict-copy wording:** Specified 64-bit `Long` for `seq` and 48-bit ms timestamps in `kotlin-notes.md`; quoted the Android `documents-files` `Caution:` on re-asking permission if the directory is moved or deleted; qualified README's conflict-copy deletion advice ("once its device has synced again and still has its home journal").
- **should — Step 81 (`S1-brief.md` rule 12, Call 2, "Changes other files need"):** Documented the 4th sort-key field `id` in Call 2 and SPEC 11's change row, and specified handling of non-`.jsonl` / invalid-name `*.jsonl` files in `home\devices\`.
- **nit — RECIPE 8 silent questions and Step 49 rules 15/18:** Filled in the omitted silent-question labels in Steps 82, 49 and 83, noted `<->` in Step 49 rule 15 conflict text, and noted ignoring empty code strings in `code_units`.

### Checked and found right

- **All 6 quoted pages (RECIPE 20.4):** Opened all six live URLs (`docs.syncthing.net/users/syncing.html`, `kotlinlang.org/.../lowercase.html`, `developer.android.com/.../documents-files`, `developer.android.com/.../PeriodicWorkRequest`, `github.com/syncthing/syncthing-android`, `github.com/researchxxl/syncthing-android`) and verified every quoted sentence verbatim.
- **All 13 calls in "Calls made in this brief":** Every call is sound, respects SPEC/FEATURES/the user's decisions, and improves safety (full home copy, HLC monotonicity, lowercase Windows-safe device names, keeping `MAP.md` text and reporting merge clashes, fail-closed `strict` on v1, M044/M053/M054 reassignment, keeping v1's M004 behaviour, high effort).
- **Step 49 against v1 (`runner\maps.py`, `test_maps.py`, `test_projectwork.py`, `idle_runner.py:settle_brief_map`), `store\work.py`, and `flows\registry.py`:** All signatures, error strings, comparison/merge texts, `MAX_DEPTH` arithmetic (`chain(20)` / `q8`), `settle_code_lines` deletion fix, `NOT_FLOWS` + `test_registry.py` wiring, and FEATURES pins (`A027`, `F006`, `M001–M004`, `M007–M017`, `M037`, `W009`) match.
- **Step 83 against v1 (`lab.py`, `tasks.py`, `attachments.py`, `projectwork.py`, `idle_runner.py:cost_key`, `copies.py:make`) and v2 (`store\ideas.py`, `store\work.py`, `store\files.py`, `migrate\copy_data.py`):** All v1 file shapes, `where_it_lives`, `parse_inbox`, the three old `cost_key` titles, sparse-checkout syntax, `NotV1`, read-only guarantees, and SPEC 9.4's 8 cases match.
- **Step 81 core design:** ULID format, JSON key order, `at` monotonicity, `seq` recovery after home wipe, conflict-copy isolation (Syncthing, Dropbox, Google Drive, OneDrive), and `test_privacy.py` (`example.com`/`example.org`) all hold.

### What couldn't be checked

- **Acceptance tests against a real implementation:** None of steps 81, 82, 49 or 83 is built yet, so the four modified acceptance test files were verified by static review, `py_compile`, and running the existing suite (`run_all.py`, where they stay skipped until their reports exist); the conductor's throwaway re-run (RECIPE 20.5) will run the updated tests before sealing `MANIFEST.json`.
- **Android SAF / WorkManager and Syncthing-Fork on a real device/emulator:** Checked only against the official documentation pages quoted in Step 82, not live on Android.

## Questions for the user

none

## Reviewed by Claude (Opus 5.6, 2026-12-26)

Every finding is accepted and every change kept. The quoted caution on Android's page was read again and stands there word for word. The changed tests were run on the throwaway version, taught the new rules: all 75 pass (one is
skipped on this PC and passed in Ubuntu), and none passes on empty modules. Changed or added after the check:

- **A limit for nesting** (`MAX_DEPTH`, 100). The check's test wanted 2,000 levels refused as "too deep to read", but Python 3.13 reads them. A number of our own also holds the phone's side to the same answer.
- **Broken lines are counted after the first 20** (`MAX_NAMED`), and a full home journal is one problem, not one for each line.
- **A linked `<app>` or `devices` folder** always gives `reached=False` with one problem (the check left two ways open), and has a test.
- **A path that `files.safe` refuses is always a Problem** in step 83, a `..` too: "it isn't there" and "it was refused" must not look the same.

The four files are sealed with this commit.

## Settled after each step (the conductor)

**Step 81** (its report's doubts):

- `safety`, rule 15: the builder was right. A copy of its own that home couldn't take in whole isn't written over either; the rule says so now.
- `safety`, forged lines in a device's own copy: a `seq` at the limit no longer ends writing (it stays there; a small fix with its test). A time in 9999 and a filled journal stay possible for whoever can write in the meeting place: the
  README says so under "What it can't do", and an app that acts on what it hears checks a signature.
- `safety`, a wiped home and a slow cloud folder: the device name is kept beside the home journals, so both are lost together and the app takes a new name. Its old journal is then heard as another device's.
- One key twice, and characters against code points: for the Kotlin notes (step 82).
- Accepted: a line can stay when `fsync` fails and cutting the file back fails too. `journal.py` has about 640 lines, not 380.

**Step 82** (its report's doubts):

- `safety`, Android's backup: looked up. It is on by default and goes to the user's Google Drive, so the home folder with the device name is under `getNoBackupFilesDir()`. The prompt has the guide book say that what a phone hasn't sent is lost
  with the phone. The three texts say so now.
- `safety`, a full journal: the message says to sync first, and the notes keep the old name until that sync has gone through. Nothing in the block remembers it: about 500,000 events on one phone is far off for the apps meant here.
- `safety`, writing in place in a picked folder: accepted. What is lost needs the phone gone in that same moment; whether a rename may replace a file there isn't known.
- A cloud folder on the phone: untried, and all three texts say so. The first app that wants one tries it on the user's phone before its plan promises it.
- Rule 18 says now what happens with a tie. Apps copy `kotlin-notes.md` too: accepted.
- For later: cases of refused lines in `cases.json`, before the first phone side is written.

**Step 49** (its report's doubts):

- `safety`, what the idea removed goes without a clash line: that is what taking an idea in means, and `compare(ours, merged)` names every part and connection that went. Step 50's page shows it (written at the end of step 49).
- `safety`, a second `note:` or `code:` line: it adds to the first now, so nothing is lost. Rule 2 says so.
- A map over `MAX_TEXT` after an operation, and an unknown part in a page's address: for step 50, written there too.
- Half a character: `clean` makes it a space now. The tag pattern is no longer quadratic either, with the same matches as v1's on 200,000 random texts.
- Accepted: connections merge field by field; a clash between one of two connections from a to b doesn't say which; the other calls in the report.

**Step 83** (its report's doubts):

- `safety`, a project that is strict here and wasn't for v1 (`"Strict"`): the reader is right to be stricter. What its copy holds is checked in step 85, before anything is copied (in "Changes other files need").
- `safety`, a folder of `projects\` that isn't registered: `strict` stays False, as rule 7 says, and the code says now that this allows nothing. Step 85's row has it too.
- The proposals with `_`, and what the made-up folder doesn't have: rows for steps 84 to 86.
- Half a character in a JSON file: accepted. The files are copied as bytes; a step that writes one anew tests it.
- Rule 7 left out what the acceptance test's words say, that an odd privacy is a Problem. The builder followed the test, and the rule says it now.
- Run in Ubuntu too, on a copy: steps 49 and 83, 126 tests, none skipped. That covers the report's line "The reader on Ubuntu", and links there are real symbolic links.
- For later: `migrate --dry-run` also prints the reader's problems, so they are settled days before the switch.

---

## After G5's group check (2026-12-26)

The check is `G5-check-B.md`, with the answers at its end. Where a rule above says otherwise, this holds:

- **Step 81, rule 16:** a file in the meeting place named as this device's own but for its capitals is a problem too, and nothing is sent until it has its name back. A device name that Windows keeps for itself (`con`) is no event's device.
- **Step 83, on `strict`:** capitals don't matter, spaces do (`" normal "` is strict, with a Problem). A `rules.json` of the project or of any of its work that says strict, or can't be read, makes the project strict; when it can't be told whose the work is, every project is.
- **Step 83, since Gemini's fix check:** a project is strict too when its folder in `projects\`, or `projects\` itself, is a link or can't be listed (with a Problem), and every project is when strict work names no project and isn't a new app.
