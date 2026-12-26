"""The journals of a phone and a computer that meet in a folder both can reach (the meeting place).

Each device writes what its user does as events, one JSON object a line, into a journal of its own, and keeps at home
a copy of every journal it has heard of: `<home>/devices/<device>.jsonl`. That copy is what it works from, so it works
with no meeting place at all. In the meeting place there is `<meeting>/<app>/devices/<device>.jsonl`, one file per
device, which only that device writes. `Journal.sync` hears what the others left there and then leaves its own.

Nothing but Python's standard library is needed. Whoever reaches the meeting place can read and write in it, so what
comes from there is outside input. No message of this module ever quotes what a journal holds.
"""
from __future__ import annotations

import contextlib
import json
import math
import os
import re
import secrets
import stat
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import IO, Any

MAX_FILE = 100 * 1024 * 1024            # bytes; a larger journal isn't read
MAX_LINE = 1024 * 1024                  # bytes, without the line end
MAX_SEQ = 2 ** 53 - 1                   # what every JSON reader holds exactly
MAX_DEPTH = 100                         # objects and lists inside one another, the event itself counted
MAX_NAMED = 20                          # broken lines named for one file; the rest are counted
DEVICE = re.compile(r"[a-z0-9_-]{1,64}")                                             # lower case: Windows' names
ID = re.compile(r"[0-7][0-9A-HJKMNP-TV-Z]{25}")                                     # a ULID, in capitals
AT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")          # UTC, whole seconds

_CORE = ("id", "device", "seq", "at", "type", "data")                 # the keys of a line, in this order
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{n}" for n in range(1, 10)), *(f"lpt{n}" for n in range(1, 10))}
_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"                        # Crockford's base 32, as ULIDs use it
_BOM = b"\xef\xbb\xbf"
_EPOCH = datetime(1970, 1, 1)
_LAST_SECOND = (datetime(9999, 12, 31, 23, 59, 59) - _EPOCH) // timedelta(seconds=1)


class BadEvent(ValueError):
    """A line or an event that isn't one. Its text says which rule it breaks and never quotes the content."""


class JournalError(Exception):
    """This device's journals at home can't be read or written. Nothing was numbered or added."""


@dataclass(frozen=True)
class Event:
    """One thing that happened on one device. `seq` counts that device's events, `at` is UTC in whole seconds, and
    `extra` holds further top-level fields (such as "sig"), which are kept as they are. An event belongs to whoever
    holds the journal: don't change what is in `data` or `extra`."""

    id: str
    device: str
    seq: int
    at: str
    type: str
    data: Mapping[str, Any] = field(default_factory=dict)
    extra: Mapping[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> tuple[str, str, int, str]:
        """(at, device, seq, id): the order events are applied in, on every device."""
        return (self.at, self.device, self.seq, self.id)


@dataclass
class Found:
    """What one journal file holds: its events as they stand in it, and a sentence for what was left out."""

    events: list[Event]
    problems: list[str]


@dataclass
class Synced:
    """What a sync did: whether the meeting place was reached, how many of this device's events its copy there
    lacked and now has, how many lines were added at home, and a sentence for each thing that went wrong."""

    reached: bool
    sent: int
    heard: int
    problems: list[str]


# ---- names, ids and times ----------------------------------------------------------------------

def valid_device(name: str) -> bool:
    """True for a name a device (or an app) may have: 1 to 64 of a-z, 0-9, `_` and `-`, and none that Windows
    reserves. Only such a name is ever made into a path."""
    return DEVICE.fullmatch(name) is not None and name not in _RESERVED


def new_device(kind: str) -> str:
    """A new device name, such as "phone-7f3a2c1b". Make it once per installation and keep it beside the journals at
    home, so that whoever loses those takes a new name and never sends a shorter journal under the old one. ValueError
    when `kind` can't start a device name."""
    name = f"{kind}-{secrets.token_hex(4)}"
    if not kind or not valid_device(name):
        raise ValueError("that kind can't start a device name")
    return name


def new_id(seconds: float) -> str:
    """A new ULID for the moment `seconds` after 1970: 48 bits of milliseconds (kept inside what they hold) and 80
    random bits. Ids of later milliseconds sort later. ValueError when `seconds` isn't finite."""
    if not math.isfinite(seconds):
        raise ValueError("a time must be finite")
    value = int(max(0.0, min(seconds * 1000.0, float(2 ** 48 - 1)))) << 80 | secrets.randbits(80)
    return "".join(_ALPHABET[(value >> shift) & 31] for shift in range(125, -1, -5))


def stamp(seconds: float) -> str:
    """The moment `seconds` after 1970 as "2027-01-15T08:00:00Z": UTC, whole seconds, kept between 1970 and 9999.
    ValueError when `seconds` isn't finite."""
    if not math.isfinite(seconds):
        raise ValueError("a time must be finite")
    # added to 1970, since time.gmtime refuses far years on Windows
    return (_EPOCH + timedelta(seconds=int(max(0, min(seconds, _LAST_SECOND))))).isoformat() + "Z"


def _moment(at: str) -> datetime:
    """The date and time of an `at` that matches `AT`; ValueError when there is no such moment."""
    return datetime(int(at[0:4]), int(at[5:7]), int(at[8:10]), int(at[11:13]), int(at[14:16]), int(at[17:19]))


# ---- one line ----------------------------------------------------------------------------------

def _not_a_number(_text: str) -> float:
    raise BadEvent("it holds NaN or Infinity")


def _number(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise BadEvent("it holds a number too large for a float")
    return value


def _whole_number(text: str) -> int:
    try:
        value = int(text)
        float(value)
    except (ValueError, OverflowError):
        raise BadEvent("it holds a number too large for a float") from None
    return value


def _check(value: object) -> None:
    """BadEvent for half a character in any text, or objects and lists more than MAX_DEPTH deep."""
    todo: list[tuple[object, int]] = [(value, 1)]
    while todo:                                         # not by recursion: the depth is what is being asked
        item, depth = todo.pop()
        if isinstance(item, str):
            try:
                item.encode("utf-8")
            except UnicodeEncodeError:
                raise BadEvent("it holds half a character") from None
        elif isinstance(item, (dict, list)):
            if depth > MAX_DEPTH:
                raise BadEvent("it is nested too deep")
            inside = [*item.keys(), *item.values()] if isinstance(item, dict) else item
            todo.extend((one, depth + 1) for one in inside)


def parse(line: str, device: str) -> Event:
    """The event of one line (without its end) of the journal of `device`. BadEvent when it isn't an event of that
    device. Fields this version doesn't know are kept in `extra`, and any `type` is taken."""
    try:
        if len(line) > MAX_LINE or len(line.encode("utf-8")) > MAX_LINE:
            raise BadEvent("it is too long")
        value = json.loads(line, parse_constant=_not_a_number, parse_float=_number, parse_int=_whole_number)
    except BadEvent:
        raise
    except UnicodeEncodeError:
        raise BadEvent("it holds half a character") from None
    except RecursionError:
        raise BadEvent("it is nested too deep") from None
    except ValueError:
        raise BadEvent("it isn't JSON") from None
    if not isinstance(value, dict):
        raise BadEvent("it isn't an object")
    _check(value)
    event_id, name, seq, at, kind, data = (value.get(key, {} if key == "data" else None) for key in _CORE)
    if not isinstance(event_id, str) or not ID.fullmatch(event_id):
        raise BadEvent("its id isn't one")
    if not isinstance(name, str) or not valid_device(name):
        raise BadEvent("its device isn't one")
    if name != device:
        raise BadEvent("it is another device's")
    if type(seq) is not int or not 1 <= seq <= MAX_SEQ:
        raise BadEvent("its seq isn't one")
    if not isinstance(at, str) or not AT.fullmatch(at):
        raise BadEvent("its time isn't one")
    try:
        _moment(at)
    except ValueError:
        raise BadEvent("its time isn't a real date") from None
    if not isinstance(kind, str) or not 1 <= len(kind) <= 100 or not kind.isprintable():
        raise BadEvent("its type isn't one")
    if not isinstance(data, dict):
        raise BadEvent("its data isn't an object")
    return Event(event_id, name, seq, at, kind, data, {k: v for k, v in value.items() if k not in _CORE})


def line_of(event: Event) -> str:
    """The event as one line, without its end. BadEvent when it can't be one that others read: what `parse` refuses,
    what JSON can't hold, or a further field with a core field's name."""
    if any(key in event.extra for key in _CORE):
        raise BadEvent("a further field has the name of a core field")
    data = dict(event.data) if isinstance(event.data, Mapping) else event.data
    value = {"id": event.id, "device": event.device, "seq": event.seq, "at": event.at, "type": event.type,
             "data": data, **event.extra}
    try:
        line = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError, RecursionError):
        raise BadEvent("it can't be written as JSON") from None
    parse(line, event.device)
    return line


def _decode(line: bytes, device: str) -> Event:
    """`parse` for the bytes of one line."""
    if len(line) > MAX_LINE:
        raise BadEvent("it is too long")
    try:
        text = line.decode("utf-8")
    except UnicodeDecodeError:
        raise BadEvent("it isn't UTF-8") from None
    return parse(text, device)


def _events(raw: bytes, device: str, name: str) -> tuple[list[tuple[Event, bytes]], list[str]]:
    """Each event of a journal with the bytes of its line, and the problems of the file called `name`. A line
    counts when it ends in `\\n`: what stands after the last one isn't there yet."""
    found: list[tuple[Event, bytes]] = []
    problems: list[str] = []
    start = number = broken = 0
    while (end := raw.find(b"\n", start)) >= 0:         # one line at a time: a file of rubbish stays small
        line, start, number = raw[start:end], end + 1, number + 1
        if number == 1:
            line = line.removeprefix(_BOM)
        line = line.removesuffix(b"\r")
        if not line:
            continue
        try:
            found.append((_decode(line, device), line))
        except BadEvent as why:
            broken += 1
            if broken <= MAX_NAMED:
                problems.append(f"line {number} of {name} is left out: {why}")
    if more := max(0, broken - MAX_NAMED):
        problems.append(f"{more} more line{'' if more == 1 else 's'} of {name} {'is' if more == 1 else 'are'} left out")
    return found, problems


def in_order(events: Iterable[Event]) -> list[Event]:
    """The events sorted by `key`, each id once: of two with one id, the one that sorts first."""
    once: dict[str, Event] = {}
    for event in sorted(events, key=lambda one: one.key):
        once.setdefault(event.id, event)
    return list(once.values())


def _news(event: Event, known: Mapping[str, Event]) -> bool:
    """Whether `known` (by id) lacks the event, or has only a later-sorting one with its id."""
    old = known.get(event.id)
    return old is None or event.key < old.key


# ---- files -------------------------------------------------------------------------------------

def _unfit(path: Path, *, folder: bool = False) -> str | None:
    """Why `path` isn't used as a journal (or a folder): "" when it may be, None when nothing is there."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None
    except OSError:
        return "it can't be looked at"
    if stat.S_ISLNK(info.st_mode) or os.path.isjunction(path):
        return "it is a link"
    if folder:
        return "" if stat.S_ISDIR(info.st_mode) else "it isn't a folder"
    if stat.S_ISDIR(info.st_mode):
        return "it is a folder"
    if not stat.S_ISREG(info.st_mode):
        return "it isn't a file"
    return "it is too large" if info.st_size > MAX_FILE else ""


def _open(path: Path, mode: str) -> IO[bytes]:
    """`open`, tried again while Windows refuses because another program holds the file for a moment."""
    for _ in range(4):
        try:
            return open(path, mode)
        except PermissionError:
            time.sleep(0.05)
    return open(path, mode)


def _load(path: Path) -> tuple[bytes | None, str]:
    """(the journal's bytes, ""), or (None, why it isn't read), or (None, "") when it isn't there."""
    why = _unfit(path)
    if why is None or why:
        return None, why or ""
    try:
        with _open(path, "rb") as f:
            raw = f.read(os.fstat(f.fileno()).st_size + 1)
    except FileNotFoundError:
        return None, ""
    except OSError:
        return None, "it can't be opened"
    return (None, "it is too large") if len(raw) > MAX_FILE else (raw, "")


def read(path: Path) -> Found:
    """The events of one journal file, whose name is the device's: `<device>.jsonl`. A file that isn't there holds
    nothing; a link, a folder, a file over MAX_FILE, one that can't be opened or one no device has the name of is
    one problem, and each broken line another (MAX_NAMED of them named). Never raises for what is in the file."""
    path = Path(path)
    device = path.name.removesuffix(".jsonl")
    if device == path.name or not valid_device(device):
        return Found([], [f"{path.name} isn't read: its name isn't a device's"])
    raw, why = _load(path)
    if raw is None:
        return Found([], [f"{path.name} isn't read: {why}"] if why else [])
    found, problems = _events(raw, device, path.name)
    return Found([event for event, _ in found], problems)


def _mend(path: Path, device: str) -> int:
    """End a last line that has none when it is a whole event, or cut it off; the new size."""
    with _open(path, "r+b") as f:
        raw = f.read()
        kept = raw.rfind(b"\n") + 1
        tail = raw[kept:] if kept else raw.removeprefix(_BOM)
        try:
            _decode(tail.removesuffix(b"\r"), device)
        except BadEvent:
            f.truncate(kept)
            size = kept
        else:
            size = len(raw) + 1
            if size > MAX_FILE:
                raise JournalError(f"{path.name} at home can't be used: it is too large")
            f.seek(0, os.SEEK_END)
            f.write(b"\n")
        f.flush()
        os.fsync(f.fileno())
    return size


def _ready(path: Path, device: str) -> int:
    """A home journal made safe to read and to add to: first checked (a file, no link, not too large), then a cut
    last line mended. Its size, 0 when it isn't there. JournalError when it can't be used."""
    why = _unfit(path)
    if why is None:
        return 0
    if why:
        raise JournalError(f"{path.name} at home can't be used: {why}")
    try:
        with _open(path, "rb") as f:
            size = f.seek(0, os.SEEK_END)
            if size == 0:
                return 0
            f.seek(-1, os.SEEK_END)
            if f.read(1) == b"\n":
                return size
        return _mend(path, device)
    except OSError as error:
        raise JournalError(f"{path.name} at home can't be read or mended") from error


def _append(path: Path, lines: bytes, size: int) -> None:
    """Add whole lines to a file of `size` bytes and put them on the disk; when that fails, cut it back."""
    try:
        with _open(path, "ab") as f:
            f.write(lines)
            f.flush()
            os.fsync(f.fileno())
    except BaseException:
        with contextlib.suppress(OSError):
            os.truncate(path, size)
        raise


def _put(folder: Path, name: str, content: bytes) -> None:
    """Put `content` in place as `folder/name` all at once, through `<name>.tmp` beside it."""
    tmp = folder / f"{name}.tmp"
    try:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)                  # whatever stands there goes: it is never written through
        with _open(tmp, "xb") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        for _ in range(4):
            try:
                os.replace(tmp, folder / name)
                return
            except OSError:
                time.sleep(0.05)            # on Windows a sync program may hold the target for a moment
        os.replace(tmp, folder / name)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(tmp)


# ---- the journal of one device -----------------------------------------------------------------

class Journal:
    """The journals one device keeps at home, and its way to the meeting place. One lock guards every method, so a
    page's thread and a timer may share a Journal. Two programs (or two Journals) must not use the same device name
    at once: each would give out the other's numbers."""

    problems: list[str]                                 # what opening the home journals found

    def __init__(self, home: Path, device: str, *, meeting: Path | None = None, app: str = "",
                 clock: Callable[[], float] = time.time) -> None:
        """Open the journals under `home/devices`, mending a last line a crash has cut. `meeting` is the folder both
        reach (it is never made here) and `app` the app's folder in it, named by the rule for device names. `clock`
        gives seconds since 1970. ValueError for a bad name; JournalError when a journal at home can't be used."""
        if not valid_device(device):
            raise ValueError("that isn't a device name")
        if meeting is not None and not valid_device(app):
            raise ValueError("that isn't an app name")
        self._folder = Path(home) / "devices"
        self._device = device
        self._meeting = None if meeting is None else Path(meeting)
        self._app = app
        self._clock = clock
        self._lock = threading.RLock()
        self._read_home()

    def _read_home(self) -> None:
        """Take what is at home into memory."""
        self._stale = True                              # until all of it has been read
        self._known: dict[str, dict[str, Event]] = {}   # device -> id -> event
        self._seq, self._own_at, self._heard_at = 0, "", ""
        problems: list[str] = []
        names: list[str] = []
        why = _unfit(self._folder, folder=True)
        if why:
            raise JournalError(f"devices at home can't be used: {why}")
        if why == "":
            try:
                names = sorted(os.listdir(self._folder))
            except OSError as error:
                raise JournalError("devices at home can't be listed") from error
        for name in names:
            if not name.endswith(".jsonl"):
                continue
            device = name.removesuffix(".jsonl")
            if not valid_device(device):
                problems.append(f"{name} at home isn't read: its name isn't a device's")
                continue
            _ready(self._folder / name, device)
            raw, why = _load(self._folder / name)
            if raw is None:
                raise JournalError(f"{name} at home can't be used: {why or 'it is gone'}")
            found, broken = _events(raw, device, name)
            problems += broken
            for event, _ in found:
                self._remember(event)
        self.problems = problems
        self._stale = False

    def _refresh(self) -> None:
        """After something failed at home, read it again: memory never differs from the disk."""
        if self._stale:
            self._read_home()

    def _remember(self, event: Event) -> None:
        known = self._known.setdefault(event.device, {})
        if _news(event, known):
            known[event.id] = event
        if event.device == self._device:
            self._seq, self._own_at = max(self._seq, event.seq), max(self._own_at, event.at)
        else:
            self._heard_at = max(self._heard_at, event.at)

    def _home_journal(self, device: str) -> tuple[Path, int]:
        """The home journal of `device`, made ready to add to, and its size."""
        why = _unfit(self._folder, folder=True)
        if why:
            raise JournalError(f"devices at home can't be used: {why}")
        if why is None:
            self._folder.mkdir(parents=True, exist_ok=True)
        path = self._folder / f"{device}.jsonl"
        return path, _ready(path, device)

    def write(self, type: str, data: Mapping[str, Any] | None = None, **extra: Any) -> Event:
        """Add an event of this device at home and give it back as others will read it. When this returns, the line
        is on the disk; `sync` hands it over later. It sorts after everything this device knows of. BadEvent when
        others couldn't read it, and JournalError when the disk refuses or the journal is full: then it isn't there."""
        with self._lock:
            self._refresh()
            now = self._clock()
            after_heard = stamp((_moment(self._heard_at) - _EPOCH).total_seconds() + 1) if self._heard_at else ""
            at = max(stamp(now), self._own_at, after_heard)          # later than all it has heard, whatever clocks say
            seq = min(self._seq + 1, MAX_SEQ)            # there it stays, as `at` does in 9999: `id` still tells them apart
            line = line_of(Event(new_id(now), self._device, seq, at, type, {} if data is None else data, extra))
            made = parse(line, self._device)
            added = line.encode("utf-8") + b"\n"
            self._stale = True
            try:
                path, size = self._home_journal(self._device)
                if size + len(added) > MAX_FILE:
                    raise JournalError("this device's journal is full: sync, then take a new device name")
                _append(path, added, size)
            except OSError as error:
                raise JournalError(f"{self._device}.jsonl at home can't be written") from error
            self._remember(made)
            self._stale = False
            return made

    def events(self) -> list[Event]:
        """Everything this device knows, its own and what it has heard, in order."""
        with self._lock:
            self._refresh()
            return in_order(event for known in self._known.values() for event in known.values())

    def sync(self) -> Synced:
        """Hear what the others have left in the meeting place, then leave this device's own journal there. Nothing
        is ever forgotten because a copy there got shorter, and a copy that couldn't be taken in whole isn't written
        over: nor is one whose name differs from this device's only in capitals, which on Windows is the same file. What
        goes wrong there, or while writing what was heard, is a problem in the answer. JournalError only
        when the journals at home already couldn't be read."""
        with self._lock:
            self._refresh()
            problems: list[str] = []
            folder = self._meeting_folder(problems)
            if folder is None:
                return Synced(False, 0, 0, problems)
            try:
                names = sorted(os.listdir(folder))
            except OSError:
                return Synced(False, 0, 0, [f"{self._app}/devices in the meeting place can't be listed"])
            heard = 0
            copy: dict[str, Event] = {}                     # what this device's own copy there holds
            whole = True                                    # ... and whether home has all of it
            own = f"{self._device}.jsonl"
            for name in names:
                if name != own and name.casefold() == own and own not in names:     # where capitals count, both are there
                    problems.append(f"{name} isn't read, and nothing is sent until it is called {own}")
                    whole = False
                    continue
                if not name.endswith(".jsonl"):
                    continue
                device = name.removesuffix(".jsonl")
                if not valid_device(device):                # a sync program's conflict copy, for one
                    problems.append(f"{name} isn't read: its name isn't a device's")
                    continue
                raw, why = _load(folder / name)
                if raw is None:
                    if why:
                        problems.append(f"{name} isn't read: {why}")
                        whole = whole and device != self._device
                    continue
                found, broken = _events(raw, device, name)
                problems += broken
                added, all_of_it = self._hear(device, found, problems)
                heard += added
                if device == self._device:
                    whole = all_of_it
                    copy = {event.id: event for event in in_order(event for event, _ in found)}
            sent = self._send(folder, copy, problems) if whole else 0
            return Synced(True, sent, heard, problems)

    def _meeting_folder(self, problems: list[str]) -> Path | None:
        """`<meeting>/<app>/devices`, its two folders made when the meeting folder is there; None when not."""
        if self._meeting is None:
            return None
        try:
            with os.scandir(self._meeting):
                pass
        except OSError:
            return None
        folder, shown = self._meeting, ""
        for part in (self._app, "devices"):
            folder, shown = folder / part, f"{shown}/{part}".lstrip("/")
            why = _unfit(folder, folder=True)
            if why is None:
                try:
                    folder.mkdir(exist_ok=True)             # never its parents: the meeting folder isn't made
                    why = _unfit(folder, folder=True)
                except OSError:
                    why = "it can't be made"
            if why != "":
                problems.append(f"{shown} in the meeting place isn't used: {why or 'it is gone'}")
                return None
        return folder

    def _hear(self, device: str, found: list[tuple[Event, bytes]], problems: list[str]) -> tuple[int, bool]:
        """Add at home the lines of `device` that aren't there; (how many, whether that was all of them)."""
        first: dict[str, tuple[Event, bytes]] = {}
        for event, line in found:
            if event.id not in first or event.key < first[event.id][0].key:
                first[event.id] = event, line
        known = self._known.get(device, {})
        new = [(event, line) for event, line in first.values() if _news(event, known)]
        if not new:
            return 0, True
        stale, self._stale = self._stale, True
        whole = True
        try:
            path, size = self._home_journal(device)
            total = size
            for k, (_, line) in enumerate(new):
                total += len(line) + 1
                if total > MAX_FILE:                        # past it the journal couldn't be opened again
                    problems.append(f"not all of {device}.jsonl is kept: the journal at home is full")
                    new, whole = new[:k], False
                    break
            if new:
                _append(path, b"".join(line + b"\n" for _, line in new), size)
        except (OSError, JournalError):
            problems.append(f"what {device}.jsonl holds couldn't be written at home")
            return 0, False                                 # the next call reads home again
        for event, _ in new:
            self._remember(event)
        self._stale = stale
        return len(new), whole

    def _send(self, folder: Path, copy: Mapping[str, Event], problems: list[str]) -> int:
        """Put the whole home journal in place of this device's copy when that lacks an event; how many it lacked."""
        lacking = sum(_news(event, copy) for event in self._known.get(self._device, {}).values())
        if not lacking:
            return 0
        name = f"{self._device}.jsonl"
        try:
            path, _ = self._home_journal(self._device)
            raw, _why = _load(path)
            if raw is None:                                 # gone or odd since it was read: send nothing
                self._stale = True
                problems.append(f"{name} at home can't be read, so it isn't sent")
                return 0
            _put(folder, name, raw)
        except (OSError, JournalError):
            problems.append(f"{name} couldn't be put in the meeting place")
            return 0
        return lacking
