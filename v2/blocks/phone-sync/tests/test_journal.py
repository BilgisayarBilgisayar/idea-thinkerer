"""The journal: names, lines, writing, a crash, and what two devices hand each other in the meeting place.

Run from the block's folder: `python -m unittest discover -s tests`. It needs nothing but Python.
"""
import json
import os
import random
import subprocess
import sys
import tempfile
import threading
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))       # the block's folder, wherever it was copied to

from reference import journal, reducer  # noqa: E402

NOW = 1_800_000_000.0                   # 2027-01-15T08:00:00Z
NOW_TEXT = "2027-01-15T08:00:00Z"
AT = "2027-01-15T07:00:00Z"


def uid(n: int) -> str:
    return f"01{n:024d}"


def line(n: int = 1, device: str = "phone-1", **changes: Any) -> str:
    """One line as another writer might make it (spaces and all); a change of None takes the key out."""
    value = {"id": uid(n), "device": device, "seq": n, "at": AT, "type": "set",
             "data": {"thing": "x", "fields": {"v": n}}, **changes}
    return json.dumps({k: v for k, v in value.items() if v is not None})


def link_folder(target: Path, link: Path) -> bool:
    """A link to a folder, or a Windows junction where links aren't allowed; False when neither can be made."""
    try:
        os.symlink(target, link, target_is_directory=True)
        return True
    except OSError:
        return os.name == "nt" and not subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                                                      capture_output=True).returncode


class Bed(unittest.TestCase):
    def setUp(self) -> None:
        hold = tempfile.TemporaryDirectory()
        self.addCleanup(hold.cleanup)
        self.root = Path(hold.name).resolve()
        self.meeting = self.root / "meeting"
        self.meeting.mkdir()
        self.there_folder = self.meeting / "films" / "devices"
        self.clocks: dict[str, float] = {}

    def device(self, name: str, now: float = NOW) -> journal.Journal:
        self.clocks.setdefault(name, now)
        clock: Callable[[], float] = lambda: self.clocks[name]
        return journal.Journal(self.root / name, name, meeting=self.meeting, app="films", clock=clock)

    def home(self, name: str, of: str | None = None) -> Path:
        return self.root / name / "devices" / f"{of or name}.jsonl"

    def put_home(self, name: str, content: bytes, of: str | None = None) -> Path:
        path = self.home(name, of)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def there(self, name: str, content: str | bytes) -> Path:
        self.there_folder.mkdir(parents=True, exist_ok=True)
        path = self.there_folder / f"{name}.jsonl"
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return path


class Names(Bed):
    def test_device_names(self) -> None:
        """Lower-case ASCII, digits, `-` and `_`, 64 at most, and no name Windows keeps for itself."""
        for name in ("phone-1", "a", "_", "x" * 64, "con-1", "com0", "lpt10"):
            self.assertTrue(journal.valid_device(name), name)
        for name in ("", "x" * 65, "Phone", "a.b", "a b", "a/b", "a\\b", "..", "ü", "ａ", "a\n",
                     "con", "prn", "aux", "nul", "com1", "com9", "lpt1", "lpt9"):
            self.assertFalse(journal.valid_device(name), repr(name))

    def test_a_new_device(self) -> None:
        """The kind and eight random characters; a kind that can't start a name is refused."""
        first, second = journal.new_device("phone"), journal.new_device("phone")
        self.assertRegex(first, r"\Aphone-[0-9a-f]{8}\Z")
        self.assertNotEqual(first, second)
        for kind in ("", "Phone", "a b", "a.b", "x" * 56):
            with self.assertRaises(ValueError, msg=kind):
                journal.new_device(kind)
        self.assertEqual(len(journal.new_device("x" * 55)), 64)

    def test_the_app_is_checked_when_there_is_a_meeting_place(self) -> None:
        """A bad app name is refused with a meeting place; without one the name isn't used."""
        for app in ("", "../x", "App", "nul", "a.b"):
            with self.assertRaises(ValueError, msg=app):
                journal.Journal(self.root / "h", "pc-1", meeting=self.meeting, app=app)
        journal.Journal(self.root / "h", "pc-1", app="../x")
        self.assertEqual(list(self.meeting.iterdir()), [])


class Lines(unittest.TestCase):
    def test_a_line_and_back(self) -> None:
        """The keys in their order, no spaces, letters as they are, and further fields kept."""
        event = journal.Event(uid(1), "pc-1", 1, AT, "set", {"a": "Ölçü"}, {"sig": "x", "more": [1]})
        text = journal.line_of(event)
        self.assertEqual(text, '{"id":"' + uid(1) + '","device":"pc-1","seq":1,"at":"' + AT
                         + '","type":"set","data":{"a":"Ölçü"},"sig":"x","more":[1]}')
        self.assertEqual(journal.parse(text, "pc-1"), event)
        self.assertEqual(event.key, (AT, "pc-1", 1, uid(1)))
        self.assertEqual(journal.parse(line(data=None), "phone-1").data, {})

    def test_what_isnt_an_event(self) -> None:
        """Every rule of a line, and a reason that never says what the line holds."""
        deep = "[" * journal.MAX_DEPTH + "]" * journal.MAX_DEPTH
        marked = line(data={"v": "secret"})
        bad = ["", "secret", "[]", "1", '"secret"', marked + "x", marked.replace('"secret"', "NaN"),
               marked.replace('"secret"', "-Infinity"), marked.replace('"secret"', "1e999"),
               marked.replace('"secret"', "9" * 400), marked.replace('"secret"', "9" * 5000),
               marked.replace('"secret"', '"\\udc00"'), marked.replace('"v"', '"\\ud800"'), marked.replace("secret", "\ud800"),
               line(data={"v": "x" * journal.MAX_LINE}), line(extra=1).replace('"extra": 1', '"extra": ' + deep),
               '{"a":' * 100_000 + "1" + "}" * 100_000, "[" * 500_000,
               line(id=None), line(id="secret"), line(id=uid(1).replace("0", "8", 1)), line(id=uid(1) + "0"),
               line(id=7), line(device="con"), line(device=None), line(device="tablet-1"), line(device="secret."), line(seq=None),
               line(seq=0), line(seq=-1), line(seq=1.0), line(seq="1"), line(seq=True), line(seq=journal.MAX_SEQ + 1),
               line(at=None), line(at="secret"), line(at="2027-13-01T00:00:00Z"), line(at="2027-02-29T00:00:00Z"),
               line(at="2027-01-01T24:00:00Z"), line(at="0000-01-01T00:00:00Z"), line(at="2027-01-15T07:00:00.0Z"),
               line(at="２027-01-15T07:00:00Z"), line(type=None), line(type=""), line(type="secret\t"),
               line(type="x" * 101), line(type=3), line(data=[1]), line(data="secret")]
        for text in bad:
            with self.assertRaises(journal.BadEvent, msg=text[:120]) as caught:
                journal.parse(text, "phone-1")
            self.assertNotIn("secret", str(caught.exception))
            self.assertIsNone(caught.exception.__cause__)
        self.assertTrue(issubclass(journal.BadEvent, ValueError))

    def test_a_name_windows_keeps_is_no_events_device(self) -> None:
        """The rule of `valid_device`, for a line read and a line made."""
        for name in ("con", "lpt1"):
            with self.assertRaises(journal.BadEvent, msg=name):
                journal.parse(line(device=name), name)
            with self.assertRaises(journal.BadEvent, msg=name):
                journal.line_of(journal.Event(uid(1), name, 1, AT, "set", {}))

    def test_the_limits_themselves_are_allowed(self) -> None:
        """The largest seq, a type of 100 characters, a pair of surrogates and a line of just the limit."""
        self.assertEqual(journal.parse(line(seq=journal.MAX_SEQ), "phone-1").seq, journal.MAX_SEQ)
        self.assertEqual(len(journal.parse(line(type="ş" * 100), "phone-1").type), 100)
        self.assertEqual(journal.parse(line(type="\U0001f600 ok"), "phone-1").type, "\U0001f600 ok")
        event = journal.Event(uid(1), "pc-1", 1, AT, "set", {"v": ""})
        room = journal.MAX_LINE - len(journal.line_of(event))
        full = journal.Event(uid(1), "pc-1", 1, AT, "set", {"v": "x" * room})
        self.assertEqual(len(journal.line_of(full).encode()), journal.MAX_LINE)
        with self.assertRaises(journal.BadEvent):
            journal.line_of(journal.Event(uid(1), "pc-1", 1, AT, "set", {"v": "x" * (room - 1) + "ş"}))

    def test_what_cant_be_a_line(self) -> None:
        """A further field with a core field's name, and what JSON can't hold, are refused."""
        loop: list[Any] = []
        loop.append(loop)
        for name in ("id", "device", "seq", "at", "type", "data"):
            with self.assertRaises(journal.BadEvent, msg=name):
                journal.line_of(journal.Event(uid(1), "pc-1", 1, AT, "set", {}, {name: 1}))
        for data in ({"v": loop}, {"v": {1}}, {"v": object()}, {"v": float("inf")}, {(1,): 1}, {"v": 10 ** 5000}):
            with self.assertRaises(journal.BadEvent):
                journal.line_of(journal.Event(uid(1), "pc-1", 1, AT, "set", data))


class Times(unittest.TestCase):
    def test_stamp(self) -> None:
        """Whole seconds, UTC, between 1970 and 9999."""
        self.assertEqual(journal.stamp(NOW + 0.999), NOW_TEXT)
        self.assertEqual(journal.stamp(0), "1970-01-01T00:00:00Z")
        self.assertEqual(journal.stamp(-1e300), "1970-01-01T00:00:00Z")
        self.assertEqual(journal.stamp(1e300), "9999-12-31T23:59:59Z")
        self.assertEqual(journal.stamp(32_503_680_000), "3000-01-01T00:00:00Z")

    def test_ids(self) -> None:
        """A ULID: its first ten characters are the milliseconds, the rest random."""
        alphabet = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"

        def moment(made: str) -> int:
            value = 0
            for character in made[:10]:
                value = value * 32 + alphabet.index(character)
            return value
        self.assertEqual(moment(journal.new_id(NOW + 0.123)), 1_800_000_000_123)
        self.assertEqual(moment(journal.new_id(-5)), 0)
        self.assertEqual(moment(journal.new_id(1.7e308)), 2 ** 48 - 1)
        self.assertEqual(moment(journal.new_id(-1.7e308)), 0)
        made = {journal.new_id(NOW) for _ in range(200)}
        self.assertEqual(len(made), 200)
        for one in made:
            self.assertRegex(one, journal.ID)
        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(ValueError):
                journal.new_id(bad)
            with self.assertRaises(ValueError):
                journal.stamp(bad)


class Reading(Bed):
    def test_line_ends_and_broken_lines(self) -> None:
        """A BOM, `\\r\\n` and empty lines are fine; each broken line is named alone; an unended one isn't there."""
        path = self.there("phone-1", b"\xef\xbb\xbf" + line(1).encode() + b"\r\n\r\n\n\xff\n" + line(2).encode()
                          + b"\n{\n" + line(3).encode())
        found = journal.read(path)
        self.assertEqual([e.id for e in found.events], [uid(1), uid(2)])
        self.assertEqual(found.problems, ["line 4 of phone-1.jsonl is left out: it isn't UTF-8",
                                          "line 6 of phone-1.jsonl is left out: it isn't JSON"])

    def test_a_character_cut_in_the_middle_breaks_one_line(self) -> None:
        """Half of a letter's bytes stop that line alone; U+2028 inside a text ends no line."""
        odd = journal.line_of(journal.Event(uid(2), "phone-1", 2, AT, "set", {"v": "a b\x85c"}))
        path = self.there("phone-1", b'{"a":"\xc3\n' + odd.encode() + b"\n")
        found = journal.read(path)
        self.assertEqual(([e.data for e in found.events], len(found.problems)), ([{"v": "a b\x85c"}], 1))

    def test_rubbish_is_counted(self) -> None:
        """Twenty broken lines are named, and one sentence counts the others."""
        self.assertEqual(journal.MAX_NAMED, 20)
        found = journal.read(self.there("phone-1", "x\n" * 21))
        self.assertEqual(found.problems[-1], "1 more line of phone-1.jsonl is left out")
        found = journal.read(self.there("phone-1", "x\n" * 1000))
        self.assertEqual((len(found.problems), found.problems[-1]), (21, "980 more lines of phone-1.jsonl are left out"))
        self.assertEqual(len(journal.read(self.there("phone-1", "x\n" * 20)).problems), 20)

    def test_what_isnt_read(self) -> None:
        """A missing file is empty; a folder, a name no device has and a file too large are said."""
        self.assertEqual(journal.read(self.root / "phone-1.jsonl"), journal.Found([], []))
        (self.root / "phone-2.jsonl").mkdir()
        self.assertEqual(journal.read(self.root / "phone-2.jsonl").problems, ["phone-2.jsonl isn't read: it is a folder"])
        for name in ("Phone.jsonl", "a.b.jsonl", "phone-1.txt", "phone-1"):
            (self.root / name).write_text(line(1) + "\n", encoding="utf-8")
            found = journal.read(self.root / name)
            self.assertEqual((found.events, len(found.problems)), ([], 1), name)
        path = self.there("phone-1", line(1) + "\n")
        with mock.patch.object(journal, "MAX_FILE", path.stat().st_size - 1):
            self.assertEqual(journal.read(path).problems, ["phone-1.jsonl isn't read: it is too large"])
        with mock.patch.object(journal, "MAX_FILE", path.stat().st_size):
            self.assertEqual(len(journal.read(path).events), 1)

    def test_a_file_that_is_held_for_a_moment(self) -> None:
        """Windows refuses an open while a sync program swaps the file: tried again, and said when it lasts."""
        path = self.there("phone-1", line(1) + "\n")
        real, left = open, [4]

        def held(*args: Any, **more: Any) -> Any:
            if left[0]:
                left[0] -= 1
                raise PermissionError(13, "in use")
            return real(*args, **more)
        with mock.patch.object(journal, "open", held, create=True):
            self.assertEqual(len(journal.read(path).events), 1)
            left[0] = 5
            self.assertEqual(journal.read(path).problems, ["phone-1.jsonl isn't read: it can't be opened"])

    def test_in_order(self) -> None:
        """By time, device, number and id; of two with one id the first-sorting stays."""
        def event(n: int, at: str, device: str, seq: int) -> journal.Event:
            return journal.Event(uid(n), device, seq, at, "set", {})
        a = event(9, "2027-01-15T06:00:00Z", "pc-1", 5)
        b = event(3, AT, "pc-1", 2)
        c = event(4, AT, "pc-1", 10)
        d = event(1, AT, "phone-1", 1)
        e = event(2, AT, "phone-1", 1)
        again = event(9, AT, "pc-1", 1)
        self.assertEqual(journal.in_order([e, again, d, c, b, a, b]), [a, b, c, d, e])


class Writing(Bed):
    def test_on_the_disk_when_it_returns(self) -> None:
        """The line is at home and fsynced, and nothing went to the meeting place."""
        phone = self.device("phone-1")
        with mock.patch.object(journal.os, "fsync", wraps=os.fsync) as synced:
            event = phone.write("set", {"thing": "a", "fields": {"v": 1}})
        self.assertEqual(synced.call_count, 1)
        self.assertEqual(self.home("phone-1").read_bytes(), journal.line_of(event).encode() + b"\n")
        self.assertEqual((event.seq, event.at, event.device), (1, NOW_TEXT, "phone-1"))
        self.assertEqual(list(self.meeting.iterdir()), [])

    def test_what_is_given_back_is_what_others_read(self) -> None:
        """A tuple comes back as the list it is on the disk, and later changes to the argument don't reach it."""
        phone = self.device("phone-1")
        data: dict[str, Any] = {"v": (1, 2), "w": [1]}
        event = phone.write("set", data)
        data["w"].append(2)
        self.assertEqual(event.data, {"v": [1, 2], "w": [1]})
        self.assertEqual(phone.events(), [event])
        self.assertEqual(phone.write("set").data, {})

    def test_numbers_and_times_go_on(self) -> None:
        """One past the largest seq; never before the device's own last time, one second after another's."""
        self.put_home("pc-1", (line(1, "pc-1", seq=7, at="2027-01-15T09:00:00Z") + "\n").encode())
        self.put_home("pc-1", (line(2, "phone-1", seq=50, at="2027-01-15T08:30:00Z") + "\n").encode(), "phone-1")
        pc = self.device("pc-1")
        event = pc.write("set")
        self.assertEqual((event.seq, event.at), (8, "2027-01-15T09:00:00Z"))
        self.put_home("pc-1", (line(3, "tablet-1", seq=1, at="2027-01-15T09:10:00Z") + "\n").encode(), "tablet-1")
        self.assertEqual(self.device("pc-1").write("set").at, "2027-01-15T09:10:01Z")

    def test_the_largest_seq_never_stops_writing(self) -> None:
        """Past 2**53 - 1 there is no number every reader holds: it stays there, so no line from elsewhere ends writing."""
        self.put_home("pc-1", (line(1, "pc-1", seq=journal.MAX_SEQ) + "\n").encode())
        pc = self.device("pc-1")
        made = [pc.write("set"), pc.write("set")]
        self.assertEqual([event.seq for event in made], [journal.MAX_SEQ] * 2)
        self.assertEqual(len(pc.events()), 3)
        self.assertEqual(self.device("pc-1").events(), pc.events())

    def test_nothing_is_left_of_a_refused_event(self) -> None:
        """No file, no number used, no extra field with a core name."""
        phone = self.device("phone-1")
        for name in ("id", "device", "seq", "at"):
            extra: dict[str, Any] = {name: 1}
            with self.assertRaises(journal.BadEvent, msg=name):
                phone.write("set", {}, **extra)
        with self.assertRaises(journal.BadEvent):
            phone.write("")
        self.assertFalse(self.home("phone-1").exists())
        self.assertEqual(phone.write("set", {}, sig="s").extra, {"sig": "s"})

    def test_a_disk_that_refuses(self) -> None:
        """JournalError; the file is as it was before, and memory is read from it again."""
        phone = self.device("phone-1")
        phone.write("set")
        before = self.home("phone-1").read_bytes()
        with mock.patch.object(journal.os, "fsync", side_effect=OSError(28, "full")):
            with self.assertRaises(journal.JournalError):
                phone.write("set", {"thing": "a"})
        self.assertEqual(self.home("phone-1").read_bytes(), before)
        self.put_home("phone-1", before + (line(5) + "\n").encode())           # what a half-failed write could leave
        self.assertEqual(sorted(e.seq for e in phone.events()), [1, 5])
        self.assertEqual(phone.write("set").seq, 6)

    def test_the_size_limit_at_home(self) -> None:
        """A journal that would pass MAX_FILE is a JournalError; one that just reaches it is written."""
        phone = self.device("phone-1")
        phone.write("set")
        size = self.home("phone-1").stat().st_size
        with mock.patch.object(journal, "MAX_FILE", 2 * size - 1):
            with self.assertRaises(journal.JournalError):
                phone.write("set")
            self.assertEqual(self.home("phone-1").stat().st_size, size)
        with mock.patch.object(journal, "MAX_FILE", 2 * size):
            phone.write("set")
            self.assertEqual(len(self.device("phone-1").events()), 2)

    def test_two_threads(self) -> None:
        """One lock: a hundred writes from two threads give a hundred numbers."""
        phone = self.device("phone-1")
        got: list[int] = []
        wrong: list[BaseException] = []

        def work() -> None:
            try:
                for n in range(50):
                    got.append(phone.write("set").seq)
                    if n % 10 == 0:
                        phone.sync()
                        phone.events()
            except BaseException as error:
                wrong.append(error)
        threads = [threading.Thread(target=work) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(wrong, [])
        self.assertEqual(sorted(got), list(range(1, 101)))
        self.assertEqual(len(self.device("phone-1").events()), 100)


class Opening(Bed):
    def test_a_crash_after_every_byte(self) -> None:
        """Cut anywhere in the second line: the first stays, nothing is a problem, and writing goes on."""
        first = (line(1) + "\n").encode()
        second = journal.line_of(journal.Event(uid(2), "phone-1", 2, AT, "set", {"v": "ş€"})).encode()
        for cut in range(len(second) + 2):
            path = self.put_home("phone-1", first + (second + b"\n")[:cut])
            phone = self.device("phone-1")
            whole = cut >= len(second)
            self.assertEqual(([e.seq for e in phone.events()], phone.problems), ([1, 2] if whole else [1], []), cut)
            self.assertEqual(path.read_bytes(), first + second + b"\n" if whole else first, cut)

    def test_a_mend_before_writing(self) -> None:
        """A cut line that appears while the app is open is mended before the next line is added."""
        phone = self.device("phone-1")
        phone.write("set")
        path = self.home("phone-1")
        path.write_bytes(path.read_bytes() + b'{"id":')
        phone.write("set")
        self.assertEqual((len(journal.read(path).events), journal.read(path).problems), (2, []))

    def test_a_whole_line_with_windows_end_or_mark(self) -> None:
        """A BOM on an only line and a lone `\\r` at the end don't make a whole event a cut one."""
        for content in (b"\xef\xbb\xbf" + line(1).encode(), line(1).encode() + b"\r"):
            path = self.put_home("phone-1", content)
            self.assertEqual(len(self.device("phone-1").events()), 1)
            self.assertEqual(path.read_bytes(), content + b"\n")

    def test_other_devices_are_mended_too(self) -> None:
        """What was heard is checked the same way, against its own device's name."""
        path = self.put_home("pc-1", (line(1) + "\n" + line(2, "tablet-1")).encode(), "phone-1")
        self.assertEqual(len(self.device("pc-1").events()), 1)
        self.assertEqual(path.read_bytes(), (line(1) + "\n").encode())

    def test_a_home_that_cant_be_used(self) -> None:
        """Going on would give out numbers twice: JournalError, and nothing is changed."""
        (self.root / "phone-1" / "devices" / "tablet-1.jsonl").mkdir(parents=True)
        with self.assertRaises(journal.JournalError):
            self.device("phone-1")
        (self.root / "phone-2").mkdir()
        (self.root / "phone-2" / "devices").write_text("x", encoding="utf-8")
        with self.assertRaises(journal.JournalError):
            self.device("phone-2")
        path = self.put_home("phone-3", b"cut and large")
        with mock.patch.object(journal, "MAX_FILE", 5), self.assertRaises(journal.JournalError):
            self.device("phone-3")
        self.assertEqual(path.read_bytes(), b"cut and large")
        self.put_home("phone-4", (line(1, "phone-4") + "\n").encode())
        with mock.patch.object(journal, "open", side_effect=PermissionError(13, "no"), create=True):
            with self.assertRaises(journal.JournalError):
                self.device("phone-4")

    def test_a_linked_home_folder(self) -> None:
        """`devices` that leads elsewhere is refused, and nothing there is mended."""
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "phone-1.jsonl").write_bytes(b"cut")
        (self.root / "phone-1").mkdir()
        if not link_folder(outside, self.root / "phone-1" / "devices"):
            self.skipTest("no links here")
        with self.assertRaises(journal.JournalError):
            self.device("phone-1")
        self.assertEqual((outside / "phone-1.jsonl").read_bytes(), b"cut")

    def test_what_else_is_in_the_folder(self) -> None:
        """Other files are ignored; a `.jsonl` no device has is named; broken lines at home are said."""
        self.put_home("phone-1", (line(1) + "\nrubbish\n").encode())
        (self.root / "phone-1" / "devices" / "notes.txt").write_text("x", encoding="utf-8")
        (self.root / "phone-1" / "devices" / "Old.copy.jsonl").write_text("x", encoding="utf-8")
        phone = self.device("phone-1")
        self.assertEqual(len(phone.problems), 2, phone.problems)
        self.assertTrue(any("Old.copy.jsonl" in p for p in phone.problems))
        self.assertTrue(any(p.startswith("line 2 of phone-1.jsonl") for p in phone.problems))


class Syncing(Bed):
    def test_hear_then_send_then_nothing(self) -> None:
        """A second sync hears and sends nothing."""
        phone, pc = self.device("phone-1"), self.device("pc-1")
        phone.write("set")
        pc.write("set")
        self.assertEqual(phone.sync(), journal.Synced(True, 1, 0, []))
        self.assertEqual(pc.sync(), journal.Synced(True, 1, 1, []))
        self.assertEqual(phone.sync(), journal.Synced(True, 0, 1, []))
        self.assertEqual((pc.sync(), phone.sync()), (journal.Synced(True, 0, 0, []), journal.Synced(True, 0, 0, [])))

    def test_no_meeting_place(self) -> None:
        """None chosen, not there, or a file: not reached, and nothing is made or said."""
        for place in (None, self.root / "gone" / "deeper", self.root / "a-file"):
            (self.root / "a-file").write_text("x", encoding="utf-8")
            phone = journal.Journal(self.root / "h", "phone-1", meeting=place, app="films")
            phone.write("set")
            self.assertEqual(phone.sync(), journal.Synced(False, 0, 0, []))
        self.assertFalse((self.root / "gone").exists())

    def test_a_folder_of_the_app_that_isnt_one(self) -> None:
        """A file where `<app>` or `devices` should be is one problem, and nothing is written."""
        phone = self.device("phone-1")
        phone.write("set")
        (self.meeting / "films").write_text("x", encoding="utf-8")
        got = phone.sync()
        self.assertEqual((got.reached, got.sent, got.heard, len(got.problems)), (False, 0, 0, 1))
        self.assertIn("films", got.problems[0])
        (self.meeting / "films").unlink()
        (self.meeting / "films").mkdir()
        self.there_folder.write_text("x", encoding="utf-8")
        got = phone.sync()
        self.assertEqual((got.reached, len(got.problems)), (False, 1))
        self.assertIn("devices", got.problems[0])

    def test_a_linked_devices_folder(self) -> None:
        """`devices` that leads elsewhere is not used."""
        outside = self.root / "outside"
        outside.mkdir()
        (self.meeting / "films").mkdir()
        if not link_folder(outside, self.there_folder):
            self.skipTest("no links here")
        phone = self.device("phone-1")
        phone.write("set")
        got = phone.sync()
        self.assertEqual((got.reached, got.sent, len(got.problems)), (False, 0, 1))
        self.assertEqual(list(outside.iterdir()), [])

    def test_a_folder_that_cant_be_listed(self) -> None:
        """The meeting place refusing is silence; its devices folder refusing is said."""
        phone = self.device("phone-1")
        phone.write("set")
        phone.sync()
        with mock.patch.object(journal.os, "scandir", side_effect=PermissionError(13, "no")):
            self.assertEqual(phone.sync(), journal.Synced(False, 0, 0, []))
        with mock.patch.object(journal.os, "listdir", side_effect=PermissionError(13, "no")):
            got = phone.sync()
        self.assertEqual((got.reached, len(got.problems)), (False, 1))

    def test_heard_lines_are_kept_as_they_were_written(self) -> None:
        """Home gets the line's own bytes, without the mark and with `\\n`; unknown fields and types stay."""
        one, two = line(1, new="field"), line(2, type="a type of tomorrow")
        self.there("phone-1", b"\xef\xbb\xbf" + one.encode() + b"\r\nbroken\r\n" + two.encode() + b"\r\n")
        self.put_home("pc-1", b'{"cut', "phone-1")
        pc = self.device("pc-1")
        got = pc.sync()
        self.assertEqual((got.heard, len(got.problems)), (2, 1))
        self.assertEqual(self.home("pc-1", "phone-1").read_bytes(), (one + "\n" + two + "\n").encode())
        self.assertEqual(pc.events()[0].extra, {"new": "field"})

    def test_one_id_twice_ends_the_same_everywhere(self) -> None:
        """A device that heard the later-sorting line first takes the earlier one as well."""
        early, late = line(1, at="2027-01-15T06:00:00Z"), line(1, at=AT, type="other")
        self.there("phone-1", late + "\n")
        pc = self.device("pc-1")
        pc.sync()
        self.there("phone-1", early + "\n" + late + "\n")
        self.assertEqual(pc.sync().heard, 1)
        tablet = self.device("tablet-1")
        self.assertEqual(tablet.sync().heard, 1)
        self.assertEqual(pc.events(), tablet.events())
        self.assertEqual(self.device("pc-1").events(), tablet.events())
        self.assertEqual(pc.sync().heard, 0)

    def test_the_cap_at_home(self) -> None:
        """From the first line that would pass the limit on, the rest is left out, with one problem."""
        lines = [line(1) + "\n", line(2, data={"v": "x" * 500}) + "\n", line(3) + "\n"]
        path = self.there("phone-1", lines[0])
        pc = self.device("pc-1")
        self.assertEqual(pc.sync().heard, 1)
        # the meeting copy is shorter than what home would become: the first line is there already
        path.write_bytes((lines[1] + lines[2]).encode())
        with mock.patch.object(journal, "MAX_FILE", len(lines[0]) + len(lines[1]) - 1):
            got = pc.sync()
        self.assertEqual((got.heard, len(got.problems)), (0, 1))          # line 3 would fit, but comes after
        self.assertIn("phone-1.jsonl", got.problems[0])
        self.assertEqual(self.home("pc-1", "phone-1").read_bytes(), lines[0].encode())
        self.assertEqual(pc.sync().heard, 2)

    def test_an_own_copy_the_limit_cut_short_is_not_written_over(self) -> None:
        """Home can't hold all of this device's meeting copy: the copy keeps what only it has."""
        kept = (line(1) + "\n" + line(2) + "\n").encode()
        path = self.there("phone-1", kept)
        phone = self.device("phone-1")
        phone.write("set", {"v": "x" * 1000})           # home is already large, so only one of the two fits
        with mock.patch.object(journal, "MAX_FILE", self.home("phone-1").stat().st_size + len(line(1)) + 1):
            got = phone.sync()
        self.assertEqual((got.sent, got.heard, len(got.problems)), (0, 1, 1))
        self.assertEqual(path.read_bytes(), kept)

    def test_an_own_copy_that_wasnt_taken_in_is_not_written_over(self) -> None:
        """A wiped home whose limit or disk stops the hearing: the copy that has the events stays as it is."""
        kept = (line(1) + "\n" + line(2) + "\n").encode()
        path = self.there("phone-1", kept)
        phone = self.device("phone-1")
        phone.write("set")
        with mock.patch.object(journal.os, "fsync", side_effect=OSError(28, "full")):
            got = phone.sync()
        self.assertEqual((got.sent, got.heard, len(got.problems)), (0, 0, 1))
        self.assertEqual(path.read_bytes(), kept)
        self.assertEqual(len(phone.events()), 1)
        got = phone.sync()
        self.assertEqual((got.sent, got.heard, got.problems), (1, 2, []))
        self.assertEqual(len(journal.read(path).events), 3)

    def test_an_own_copy_that_cant_be_opened_is_not_written_over(self) -> None:
        """Rule 15: what couldn't be read isn't replaced."""
        path = self.there("phone-1", line(9) + "\n")
        phone = self.device("phone-1")
        phone.write("set")
        real = journal._load
        with mock.patch.object(journal, "_load",
                               lambda p: (None, "it can't be opened") if p == path else real(p)):
            got = phone.sync()
        self.assertEqual((got.sent, got.heard, got.problems), (0, 0, ["phone-1.jsonl isn't read: it can't be opened"]))
        self.assertEqual(path.read_text(encoding="utf-8"), line(9) + "\n")

    def test_an_own_copy_in_other_capitals_is_not_written_over(self) -> None:
        """Windows takes `PHONE-1.jsonl` and `phone-1.jsonl` for one file, and only the first isn't read: nothing is
        sent over an event it has. Once the user has given it its name back it is heard and sent."""
        for name in ("PHONE-1.jsonl", "Phone-1.JSONL", "phone-1.jsonL"):
            with self.subTest(name):
                self.there_folder.mkdir(parents=True, exist_ok=True)
                path = self.there_folder / name
                path.write_bytes((line(9) + "\n").encode())
                phone = self.device("phone-1")
                phone.write("set")
                got = phone.sync()
                self.assertEqual((got.reached, got.sent, got.heard), (True, 0, 0))
                self.assertEqual(got.problems, [f"{name} isn't read, and nothing is sent until it is called phone-1.jsonl"])
                self.assertEqual([p.name for p in self.there_folder.iterdir()], [name])
                self.assertEqual(path.read_bytes(), (line(9) + "\n").encode())
                path.rename(self.there_folder / "half")
                (self.there_folder / "half").rename(self.there_folder / "phone-1.jsonl")
                got = phone.sync()
                self.assertEqual((got.sent, got.heard, got.problems), (1, 1, []))
                (self.there_folder / "phone-1.jsonl").unlink()
                self.home("phone-1").unlink()

    def test_another_devices_copy_in_capitals_stops_nothing(self) -> None:
        """It isn't this device's, so its own events still go out."""
        self.there("PC-1", line(1, "pc-1") + "\n")
        phone = self.device("phone-1")
        phone.write("set")
        got = phone.sync()
        self.assertEqual((got.sent, got.heard, len(got.problems)), (1, 0, 1))

    def test_replace_refused(self) -> None:
        """Four refusals are waited out; a fifth is a problem, with no half file left."""
        phone = self.device("phone-1")
        phone.write("set")
        real, left = os.replace, [4]

        def held(src: str, dst: str) -> None:
            if left[0]:
                left[0] -= 1
                raise PermissionError(13, "in use")
            real(src, dst)
        with mock.patch.object(journal.os, "replace", held):
            self.assertEqual(phone.sync(), journal.Synced(True, 1, 0, []))
            phone.write("set")
            before = (self.there_folder / "phone-1.jsonl").read_bytes()
            left[0] = 5
            got = phone.sync()
        self.assertEqual((got.reached, got.sent, len(got.problems)), (True, 0, 1))
        self.assertEqual([p.name for p in self.there_folder.iterdir()], ["phone-1.jsonl"])
        self.assertEqual((self.there_folder / "phone-1.jsonl").read_bytes(), before)
        self.assertEqual(phone.sync().sent, 1)

    def test_something_at_the_half_files_name_is_not_written_through(self) -> None:
        """A second name of another file there is removed, and that file stays as it was."""
        outside = self.root / "outside"
        outside.write_bytes(b"keep me")
        self.there_folder.mkdir(parents=True)
        try:
            os.link(outside, self.there_folder / "phone-1.jsonl.tmp")
        except OSError:
            self.skipTest("no hard links here")
        phone = self.device("phone-1")
        phone.write("set")
        self.assertEqual(phone.sync().sent, 1)
        self.assertEqual(outside.read_bytes(), b"keep me")

    def test_a_home_journal_that_turns_bad_while_open(self) -> None:
        """In sync it is a problem; the next call reads home again and says so."""
        pc = self.device("pc-1")
        self.there("phone-1", line(1) + "\n")
        (self.root / "pc-1" / "devices" / "phone-1.jsonl").mkdir(parents=True)
        got = pc.sync()
        self.assertEqual((got.heard, len(got.problems)), (0, 1))
        with self.assertRaises(journal.JournalError):
            pc.events()

    def test_random_orders(self) -> None:
        """200 events over 3 devices with clocks that differ, synced as they come: one state on all."""
        chance = random.Random(81)
        devices = [self.device("phone-1", NOW - 3600), self.device("pc-1", NOW), self.device("tablet-1", NOW + 90)]
        written = 0
        while written < 200:
            one = chance.choice(devices)
            if chance.random() < 0.8:
                thing = chance.choice("abcde")
                if chance.random() < 0.1:
                    one.write("remove", {"thing": thing})
                else:
                    one.write("set", {"thing": thing, "fields": {chance.choice("xy"): written}})
                written += 1
                for name in self.clocks:
                    self.clocks[name] += chance.choice((0, 0, 1))
            else:
                self.assertEqual(one.sync().problems, [])
        for one in chance.sample(devices, 3) + chance.sample(devices, 3):
            self.assertEqual(one.sync().problems, [])
        all_of_them = devices[0].events()
        self.assertEqual(len(all_of_them), 200)
        states = []
        for one in devices:
            self.assertEqual(one.events(), all_of_them)
            shuffled = list(one.events())
            chance.shuffle(shuffled)
            replica = reducer.Replica(reducer.last_writer)
            while shuffled:
                size = chance.randint(1, 20)
                replica.apply(shuffled[:size])
                del shuffled[:size]
            states.append(replica.state)
        whole = reducer.Replica(reducer.last_writer)
        whole.apply(all_of_them)
        self.assertEqual(states, [whole.state] * 3)


if __name__ == "__main__":
    unittest.main()
