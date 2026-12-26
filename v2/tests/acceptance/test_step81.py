"""Acceptance tests of step 81 (S1 brief, recipe 1.4): the phone block's journal and reducer (E08).

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import ast
import importlib
import importlib.util
import json
import os
import subprocess
import sys
import unittest

if not (support.CODE / "steps" / "81-report.md").exists():
    raise unittest.SkipTest("step 81 isn't built yet (no v2\\steps\\81-report.md)")

BLOCK = support.CODE / "blocks" / "phone-sync"
_NAME = "phone_sync_reference"                      # the block isn't on sys.path: an app copies its folder
_spec = importlib.util.spec_from_file_location(_NAME, BLOCK / "reference" / "__init__.py",
                                               submodule_search_locations=[str(BLOCK / "reference")])
sys.modules[_NAME] = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sys.modules[_NAME])
journal = importlib.import_module(_NAME + ".journal")
reducer = importlib.import_module(_NAME + ".reducer")

NOW = support.NOW                                   # 2027-01-15T08:00:00Z
CASES = ("two devices", "duplicates", "out of order", "half-written line", "clock skew", "the same second",
         "line ends", "a broken line")


def uid(n: int) -> str:
    return f"01{n:024d}"


def line(n: int, device: str, seq: int, at: str, thing="x", value=None, **more) -> str:
    return json.dumps({"id": uid(n), "device": device, "seq": seq, "at": at, "type": "set",
                       "data": {"thing": thing, "fields": {"v": n if value is None else value}}, **more})


class Bed(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.meeting = self.root / "meeting"
        self.meeting.mkdir()
        self.devices = self.meeting / "films" / "devices"

    def device(self, name, now=NOW):
        """A device with its own home folder; `clocks[name]` is what its clock says."""
        self.clocks = getattr(self, "clocks", {})
        self.clocks[name] = now
        return journal.Journal(self.root / "home" / name, name, meeting=self.meeting, app="films",
                               clock=lambda: self.clocks[name])

    def there(self, name, text) -> None:
        """A journal another device has left in the meeting place, as text or bytes."""
        self.devices.mkdir(parents=True, exist_ok=True)
        (self.devices / f"{name}.jsonl").write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))

    def values(self, j):
        r = reducer.Replica(reducer.last_writer)
        r.apply(j.events())
        return r.state


class TwoDevices(Bed):
    def test_each_hears_the_other(self):
        """E08: what one device writes, the other knows after both have synced, in the same order."""
        phone, pc = self.device("phone-1"), self.device("pc-1", NOW + 5)
        a = phone.write("set", {"thing": "film", "fields": {"seen": True}})
        b = pc.write("set", {"thing": "film", "fields": {"stars": 4}})
        self.assertEqual((a.seq, b.seq, a.device, a.at), (1, 1, "phone-1", "2027-01-15T08:00:00Z"))
        first = phone.sync()
        self.assertEqual((first.reached, first.sent, first.heard, first.problems), (True, 1, 0, []))
        second = pc.sync()
        self.assertEqual((second.sent, second.heard), (1, 1))
        self.assertEqual(phone.sync().heard, 1)
        self.assertEqual(phone.events(), pc.events())
        self.assertEqual([e.id for e in pc.events()], [a.id, b.id])
        self.assertEqual(self.values(pc), {"film": {"seen": True, "stars": 4}})
        self.assertEqual(sorted(p.name for p in self.devices.iterdir()), ["pc-1.jsonl", "phone-1.jsonl"])

    def test_works_with_the_meeting_place_out_of_reach(self):
        """E08: writing needs no meeting place, a missing one is never made, and what waited is sent later."""
        self.meeting.rmdir()
        phone = self.device("phone-1")
        phone.write("set", {"thing": "a", "fields": {"v": 1}})
        self.assertFalse(phone.sync().reached)
        self.assertFalse(self.meeting.exists())
        again = self.device("phone-1")                       # the app was closed and opened
        self.assertEqual(self.values(again), {"a": {"v": 1}})
        again.write("set", {"thing": "a", "fields": {"v": 2}})
        self.meeting.mkdir()
        self.assertEqual((again.sync().sent, again.sync().sent), (2, 0))
        alone = journal.Journal(self.root / "alone", "pc-9", clock=lambda: NOW)      # no meeting place chosen yet
        alone.write("set", {"thing": "a", "fields": {}})
        self.assertFalse(alone.sync().reached)

    def test_the_file(self):
        """E08: one line per event, in SPEC 11's shape, and a field of the app's own is kept."""
        phone = self.device("phone-1")
        e = phone.write("answer", {"text": "Çok iyi | \"ok\"\n"}, sig="ab12")
        phone.sync()
        raw = (self.devices / "phone-1.jsonl").read_bytes()
        self.assertEqual(raw, (self.root / "home" / "phone-1" / "devices" / "phone-1.jsonl").read_bytes())
        self.assertTrue(raw.endswith(b"}\n"))
        self.assertEqual(raw.count(b"\n"), 1)
        self.assertNotIn(b"\r", raw)
        value = json.loads(raw)
        self.assertEqual(list(value), ["id", "device", "seq", "at", "type", "data", "sig"])
        self.assertIn("Çok iyi", raw.decode("utf-8"))
        self.assertEqual(value["data"], {"text": "Çok iyi | \"ok\"\n"})
        found = journal.read(self.devices / "phone-1.jsonl")
        self.assertEqual((found.events, found.problems), ([e], []))
        self.assertEqual(dict(found.events[0].extra), {"sig": "ab12"})
        self.assertRegex(e.id, r"\A[0-7][0-9A-HJKMNP-TV-Z]{25}\Z")

    def test_what_cant_be_written(self):
        """E08: an event that others couldn't read is refused, and nothing of it is left."""
        phone = self.device("phone-1")
        for kind, data in (("", {}), ("x\ny", {}), ("x" * 101, {}), ("set", {"v": float("nan")}), ("set", ["no"]),
                           ("set", {"v": "\ud800"}), ("set", {"v": {1, 2}}), ("set", {"v": "x" * 1024 * 1024})):
            with self.assertRaises(journal.BadEvent, msg=repr(kind)[:40]):
                phone.write(kind, data)
        with self.assertRaises((journal.BadEvent, TypeError)):
            phone.write("set", {}, seq=9)
        self.assertEqual(phone.events(), [])
        self.assertEqual(phone.write("set", {}).seq, 1)
        for name in ("", "a b", "..", "a/b", "Phone", "con", "x" * 65, "a.b"):
            self.assertFalse(journal.valid_device(name), name)
            with self.assertRaises(ValueError):
                journal.Journal(self.root / "bad", name)
            with self.assertRaises(ValueError):
                journal.Journal(self.root / "bad-app", "phone-1", meeting=self.meeting, app=name)
        self.assertRegex(journal.new_device("phone"), r"\Aphone-[0-9a-f]{8}\Z")


class Order(Bed):
    def test_duplicates_change_nothing(self):
        """E08: an event applied twice, or standing twice in a file, counts once."""
        text = line(1, "phone-1", 1, "2027-01-15T07:00:00Z") + "\n"
        self.there("phone-1", text + text)
        pc = self.device("pc-1")
        self.assertEqual((pc.sync().heard, pc.sync().heard), (1, 0))
        self.assertEqual(len(pc.events()), 1)

        def count(state, event):
            return {**state, "n": state.get("n", 0) + 1}
        r = reducer.Replica(count)
        self.assertEqual(len(r.apply(pc.events())), 1)
        self.assertEqual(r.apply(pc.events()), [])
        self.assertEqual(r.state, {"n": 1})

    def test_out_of_order(self):
        """E08: an event that arrives late takes its place, and the state is as if it had come in time."""
        late = line(1, "phone-1", 1, "2027-01-15T06:00:00Z", value="old") + "\n"
        self.there("tablet-1", line(2, "tablet-1", 1, "2027-01-15T07:00:00Z", value="new") + "\n")
        pc = self.device("pc-1")
        pc.sync()
        r = reducer.Replica(reducer.last_writer)
        self.assertEqual([e.id for e in r.apply(pc.events())], [uid(2)])
        self.there("phone-1", late)
        pc.sync()
        self.assertEqual([e.id for e in r.apply(pc.events())], [uid(1)])
        self.assertEqual([e.id for e in pc.events()], [uid(1), uid(2)])
        self.assertEqual(r.state, {"x": {"v": "new"}})

        def names(state, event):
            return {"seen": [*state.get("seen", []), event.id]}
        events = pc.events()
        for order in (events, events[::-1]):
            r = reducer.Replica(names, start={"seen": []})
            for e in order:
                r.apply([e])
            self.assertEqual(r.state, {"seen": [uid(1), uid(2)]})

    def test_clock_skew(self):
        """E08: what is written after hearing something counts as later, whatever the clocks say."""
        pc, phone = self.device("pc-1", NOW), self.device("phone-1", NOW - 3600)      # the phone's is an hour behind
        pc.write("set", {"thing": "x", "fields": {"v": "pc"}})
        pc.sync()
        phone.sync()
        answer = phone.write("set", {"thing": "x", "fields": {"v": "phone"}})
        self.assertEqual(answer.at, "2027-01-15T08:00:01Z")
        self.clocks["phone-1"] = NOW - 7200                                           # its clock goes back
        self.assertEqual(phone.write("other", {}).at, "2027-01-15T08:00:01Z")
        self.clocks["phone-1"] = NOW + 60
        self.assertEqual(phone.write("other", {}).at, "2027-01-15T08:01:00Z")
        phone.sync()
        pc.sync()
        self.assertEqual(self.values(pc), {"x": {"v": "phone"}})
        self.assertEqual([e.seq for e in pc.events() if e.device == "phone-1"], [1, 2, 3])

    def test_times(self):
        """E08: a time is UTC, in whole seconds, and stays between 1970 and 9999."""
        self.assertEqual(journal.stamp(NOW + 0.999), "2027-01-15T08:00:00Z")
        self.assertEqual((journal.stamp(-5), journal.stamp(1e15)), ("1970-01-01T00:00:00Z", "9999-12-31T23:59:59Z"))
        self.there("phone-1", line(1, "phone-1", 1, "9999-12-31T23:59:59Z") + "\n")
        pc = self.device("pc-1")
        self.assertEqual(pc.sync().heard, 1)
        self.assertEqual(pc.write("set", {}).at, "9999-12-31T23:59:59Z")
        ids = [journal.new_id(NOW + n) for n in range(3)]
        self.assertEqual((ids, len(set(ids))), (sorted(ids), 3))
        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(ValueError):
                journal.stamp(bad)
            with self.assertRaises(ValueError):
                journal.new_id(bad)
        self.assertRegex(journal.new_id(-5), r"\A[0-7][0-9A-HJKMNP-TV-Z]{25}\Z")
        self.assertRegex(journal.new_id(1e15), r"\A[0-7][0-9A-HJKMNP-TV-Z]{25}\Z")
        early = journal.Event(uid(1), "phone-1", 1, "2027-01-15T07:00:00Z", "set", {"v": 1})
        late = journal.Event(uid(1), "phone-1", 1, "2027-01-15T08:00:00Z", "set", {"v": 2})
        self.assertEqual(journal.in_order([late, early]), [early])


class Damage(Bed):
    def test_a_half_written_last_line(self):
        """E08: a last line without its end is not there yet: no problem now, heard when it is whole."""
        one, two = line(1, "phone-1", 1, "2027-01-15T07:00:00Z"), line(2, "phone-1", 2, "2027-01-15T07:00:01Z")
        pc = self.device("pc-1")
        for cut in (two[:20], two):                          # cut in the middle, and only the line end missing
            self.there("phone-1", one + "\n" + cut)
            got = pc.sync()
            self.assertEqual(got.problems, [])
            self.assertEqual([e.id for e in pc.events()], [uid(1)])
        self.there("phone-1", one + "\n" + two + "\n")
        self.assertEqual(pc.sync().heard, 1)

    def test_a_crash_while_writing(self):
        """E08: this device's own cut line is taken out, or finished when it is whole, and writing goes on."""
        phone = self.device("phone-1")
        phone.write("set", {"thing": "a", "fields": {}})
        home = self.root / "home" / "phone-1" / "devices" / "phone-1.jsonl"
        whole = home.read_bytes()
        home.write_bytes(whole + b'{"id":"01')
        again = self.device("phone-1")
        self.assertEqual((again.write("set", {}).seq, len(again.events())), (2, 2))
        self.assertTrue(home.read_bytes().startswith(whole + b'{"id":"'))
        self.assertEqual(journal.read(home).problems, [])
        home.write_bytes(home.read_bytes()[:-1])             # only the line end is missing: the event is there
        third = self.device("phone-1")
        self.assertEqual((third.write("set", {}).seq, len(third.events())), (3, 3))
        self.assertEqual(journal.read(home).problems, [])

    def test_broken_lines(self):
        """E08: a broken line is left out and named without what it says; the lines around it count."""
        good, last = line(1, "phone-1", 1, "2027-01-15T07:00:00Z"), line(9, "phone-1", 9, "2027-01-15T07:00:09Z")
        at = "2027-01-15T07:00:02Z"
        bad = ["{secret", "[1]", line(2, "tablet-1", 2, at), line(3, "phone-1", 0, at), line(3, "phone-1", True, at),
               line(4, "phone-1", 4, "2027-02-30T07:00:00Z"), line(4, "phone-1", 4, "2027-01-15T07:00:00+01:00"),
               line(5, "phone-1", 5, at).replace(uid(5), "secret"), line(6, "phone-1", 6, at, value=float("nan")),
               line(7, "phone-1", 7, at, value="\ud800"), line(8, "phone-1", 8, at).replace('"fields": {"v": 8}', '"v": 1e999'),
               line(10, "phone-1", 10, at, value="x" * (journal.MAX_LINE + 1)),
               '{"id":"' + uid(11) + '","device":"phone-1","seq":11,"at":"' + at + '","type":"set","data":{"a":'
               + "[" * (journal.MAX_DEPTH - 1) + "]" * (journal.MAX_DEPTH - 1) + "}}"]
        text = "\n".join([good, *bad, last]) + "\n"
        self.there("phone-1", text)
        pc = self.device("pc-1")
        got = pc.sync()
        self.assertEqual([e.id for e in pc.events()], [uid(1), uid(9)])
        self.assertEqual(len(got.problems), len(bad), got.problems)
        self.assertTrue(all("phone-1.jsonl" in p for p in got.problems))
        self.assertIn("line 2", got.problems[0])
        self.assertNotIn("secret", " ".join(got.problems))

    def test_how_deep_and_how_many(self):
        """E08: an event nested to the limit counts and one level more doesn't, written or read; rubbish is counted, not listed."""
        phone = self.device("phone-1")
        deep: list = []
        for _ in range(journal.MAX_DEPTH - 3):
            deep = [deep]                                    # with the event and its data: exactly the limit
        self.assertEqual(journal.MAX_DEPTH, 100)
        self.assertEqual(phone.write("set", {"a": deep}).data, {"a": deep})
        with self.assertRaises(journal.BadEvent):
            phone.write("set", {"a": [deep]})
        self.assertEqual(self.device("phone-1").events(), phone.events())
        self.there("tablet-1", "rubbish\n" * 1000 + line(1, "tablet-1", 1, "2027-01-15T07:00:00Z") + "\n")
        got = phone.sync()
        self.assertEqual((got.heard, len(got.problems)), (1, 21))
        self.assertIn("980 more", got.problems[-1])

    def test_line_ends(self):
        """E08: a mark at the start, Windows line ends, empty lines and a file that isn't UTF-8 stop nothing."""
        one, two = line(1, "phone-1", 1, "2027-01-15T07:00:00Z"), line(2, "phone-1", 2, "2027-01-15T07:00:01Z")
        self.there("phone-1", b"\xef\xbb\xbf" + one.encode() + b"\r\n\r\n\n" + two.encode() + b"\r\n")
        self.there("tablet-1", b"\xff\xfe\n" + line(3, "tablet-1", 1, "2027-01-15T07:00:02Z").encode() + b"\n")
        pc = self.device("pc-1")
        got = pc.sync()
        self.assertEqual((got.heard, len(got.problems)), (3, 1))

    def test_other_files(self):
        """E08: only a device's own journal is read: a sync program's copies and links are named, its half files ignored."""
        good = line(1, "phone-1", 1, "2027-01-15T07:00:00Z") + "\n"
        self.there("phone-1", good)
        conflict = "phone-1.sync-conflict-20270115-070000-ABCDEFG.jsonl"
        (self.devices / conflict).write_text(line(2, "phone-1", 2, "2027-01-15T07:00:00Z") + "\n", encoding="utf-8")
        (self.devices / "~syncthing~phone-2.jsonl.tmp").write_text("x\n", encoding="utf-8")
        (self.devices / "tablet-1.jsonl").mkdir()
        pc = self.device("pc-1")
        got = pc.sync()
        self.assertEqual([e.id for e in pc.events()], [uid(1)])
        self.assertEqual(len(got.problems), 2, got.problems)
        self.assertTrue(any(conflict in p for p in got.problems))
        self.assertTrue(any("tablet-1" in p for p in got.problems))

    def test_a_linked_journal_isnt_read(self):
        """E08: a link in the meeting place is named, never followed."""
        outside = self.root / "outside.jsonl"
        outside.write_text(line(1, "phone-1", 1, "2027-01-15T07:00:00Z") + "\n", encoding="utf-8")
        self.devices.mkdir(parents=True)
        try:
            os.symlink(outside, self.devices / "phone-1.jsonl")
        except OSError:
            self.skipTest("this account may not make links")
        pc = self.device("pc-1")
        self.assertEqual((pc.sync().heard, len(pc.sync().problems)), (0, 1))

    def test_a_linked_folder_isnt_used(self):
        """E08: when the app's folder in the meeting place leads elsewhere, nothing is read there and nothing written."""
        outside = self.root / "outside"
        (outside / "devices").mkdir(parents=True)
        (outside / "devices" / "tablet-1.jsonl").write_text(line(1, "tablet-1", 1, "2027-01-15T07:00:00Z") + "\n", encoding="utf-8")
        link = self.meeting / "films"
        try:
            os.symlink(outside, link, target_is_directory=True)
        except OSError:
            if os.name != "nt" or subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)],
                                                 capture_output=True).returncode:
                self.skipTest("no links here")
        phone = self.device("phone-1")
        phone.write("set", {})
        got = phone.sync()
        self.assertEqual((got.reached, got.sent, got.heard, len(got.problems)), (False, 0, 0, 1))
        self.assertEqual([p.name for p in (outside / "devices").iterdir()], ["tablet-1.jsonl"])

    def test_nothing_is_forgotten(self):
        """E08: a meeting place that was emptied, or a home folder that was lost, is filled again."""
        phone, pc = self.device("phone-1"), self.device("pc-1")
        for n in range(3):
            phone.write("set", {"thing": "a", "fields": {"v": n}})
        phone.sync()
        pc.sync()
        self.there("phone-1", "")
        pc.sync()
        self.assertEqual(len(pc.events()), 3)
        self.assertEqual(phone.sync().sent, 3)
        support.shutil.rmtree(self.root / "home" / "phone-1")          # the phone's app was wiped, its device id kept
        new = self.device("phone-1")
        self.assertEqual((new.events(), new.sync().heard), ([], 3))
        self.assertEqual(new.write("set", {}).seq, 4)
        new.sync()
        pc.sync()
        self.assertEqual(len(pc.events()), 4)

    def test_size_limits_protect_home_and_meeting(self):
        """E08: oversized files aren't read or overwritten, and hearing never pushes a home journal over MAX_FILE."""
        from unittest import mock
        phone = self.device("phone-1")
        phone.write("set", {"thing": "a", "fields": {"v": 1}})
        big = (line(1, "phone-1", 1, "2027-01-15T07:00:00Z") + "\n") * 5
        self.there("phone-1", big)
        with mock.patch.object(journal, "MAX_FILE", len(big) - 1):
            got = phone.sync()
            self.assertEqual((got.sent, got.heard), (0, 0))
            self.assertEqual(len(got.problems), 1)
            self.assertEqual((self.devices / "phone-1.jsonl").read_bytes(), big.encode("utf-8"))
        home = self.root / "home" / "pc-1" / "devices" / "pc-1.jsonl"
        home.parent.mkdir(parents=True, exist_ok=True)
        home.write_bytes(big.encode("utf-8"))
        with mock.patch.object(journal, "MAX_FILE", len(big) - 1):
            with self.assertRaises(journal.JournalError):
                self.device("pc-1")
        pc = self.device("pc-2")
        one = line(1, "phone-1", 1, "2027-01-15T07:00:00Z") + "\n"
        two = line(2, "phone-1", 2, "2027-01-15T07:00:01Z") + "\n"
        self.there("phone-1", one)
        self.assertEqual(pc.sync().heard, 1)
        self.there("phone-1", two)
        with mock.patch.object(journal, "MAX_FILE", len(one) + len(two) - 1):
            got = pc.sync()
            self.assertEqual((got.heard, len(got.problems)), (0, 1))
        self.assertEqual(len(self.device("pc-2").events()), 1)

    def test_a_write_that_fails(self):
        """E08: when the disk refuses, the event isn't there, the caller hears of it, and the next write works."""
        phone = self.device("phone-1")
        phone.write("set", {})
        with support_failing_fsync():
            with self.assertRaises(journal.JournalError):
                phone.write("set", {"thing": "a", "fields": {}})
        after = phone.write("set", {"thing": "b", "fields": {}})
        self.assertIn(after, phone.events())
        self.assertEqual(self.device("phone-1").events(), phone.events())


def support_failing_fsync():
    from unittest import mock
    return mock.patch.object(journal.os, "fsync", side_effect=OSError(28, "No space left on device"))


class Folding(Bed):
    def test_last_writer(self):
        """E08: the default is that the last writer wins per field, and nothing else changes the state."""
        def event(kind, data, n=1):
            return journal.Event(uid(n), "pc-1", n, "2027-01-15T07:00:00Z", kind, data)
        state = {"a": {"x": 1, "y": 2}}
        after = reducer.last_writer(state, event("set", {"thing": "a", "fields": {"y": None, "z": 3}}))
        self.assertEqual(after, {"a": {"x": 1, "y": None, "z": 3}})
        self.assertEqual(state, {"a": {"x": 1, "y": 2}})
        self.assertEqual(reducer.last_writer(after, event("remove", {"thing": "a"})), {})
        for kind, data in (("other", {"thing": "a", "fields": {"x": 9}}), ("set", {}), ("set", {"thing": 1, "fields": {}}),
                           ("set", {"thing": "a", "fields": [1]}), ("remove", {"thing": "b"}), ("remove", {})):
            self.assertEqual(reducer.last_writer(state, event(kind, data)), state, (kind, data))

    def test_a_reducer_that_fails(self):
        """E08: an event the app's own function can't take is left out and named; the others count."""
        def picky(state, event):
            if event.type == "forgets":
                return None
            return {**state, event.id: event.data["v"]}
        events = [journal.Event(uid(1), "pc-1", 1, "2027-01-15T07:00:00Z", "set", {"v": 1}),
                  journal.Event(uid(2), "pc-1", 2, "2027-01-15T07:00:00Z", "set", {"secret": 1}),
                  journal.Event(uid(3), "pc-1", 3, "2027-01-15T07:00:00Z", "forgets", {}),
                  journal.Event(uid(4), "pc-1", 4, "2027-01-15T07:00:00Z", "set", {"v": 4})]
        r = reducer.Replica(picky)
        r.apply(events)
        self.assertEqual(r.state, {uid(1): 1, uid(4): 4})
        self.assertEqual(len(r.problems), 2)
        self.assertIn(uid(2), r.problems[0])
        self.assertNotIn("secret", " ".join(r.problems))
        earlier = journal.Event(uid(0), "pc-1", 1, "2027-01-15T06:00:00Z", "set", {"v": 0})
        r.apply([earlier])
        self.assertEqual(r.state, {uid(0): 0, uid(1): 1, uid(4): 4})
        self.assertEqual(len(r.problems), 2)                        # refolding replaced problems, never doubled them
        start = {"seed": {"k": 1}}
        r2 = reducer.Replica(reducer.last_writer, start=start)
        r2.apply([journal.Event(uid(5), "pc-1", 1, "2027-01-15T07:00:00Z", "set", {"thing": "seed", "fields": {"k": 2}})])
        self.assertEqual(start, {"seed": {"k": 1}})                 # start is never changed


class TheBlock(Bed):
    def test_the_shared_cases(self):
        """E08: tests\\cases.json has every case of the plan, and the reference agrees with it."""
        data = json.loads((BLOCK / "tests" / "cases.json").read_text(encoding="utf-8"))
        self.assertEqual(set(CASES) - {c["name"] for c in data["cases"]}, set())
        for case in data["cases"]:
            with self.subTest(case["name"]):
                r, seen, problems = reducer.Replica(reducer.last_writer), [], 0
                for k, reading in enumerate(case["readings"]):
                    problems = 0
                    for device, text in reading.items():
                        path = self.root / case["name"].replace(" ", "-") / str(k) / f"{device}.jsonl"
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(text.encode("utf-8"))
                        found = journal.read(path)
                        problems += len(found.problems)
                        seen.extend(found.events)
                        r.apply(found.events)
                self.assertEqual([e.id for e in journal.in_order(seen)], case["order"])
                self.assertEqual((r.state, problems), (case["state"], case["problems"]))
        self.assertGreaterEqual(len(data["writes"]), 3)
        for k, case in enumerate(data["writes"]):
            with self.subTest(case["name"]):
                home = self.root / f"write-{k}"
                (home / "devices").mkdir(parents=True)
                for device, text in case["journals"].items():
                    (home / "devices" / f"{device}.jsonl").write_bytes(text.encode("utf-8"))
                event = journal.Journal(home, case["device"], clock=lambda c=case: c["clock"]).write("set", {})
                self.assertEqual((event.at, event.seq), (case["at"], case["seq"]))

    def test_it_stands_alone(self):
        """E08: the reference needs nothing but Python itself, and its own tests pass where it is copied to."""
        for path in sorted((BLOCK / "reference").glob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                    [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level else []
                for name in names:
                    self.assertIn(name.split(".")[0], sys.stdlib_module_names, path.name)
        copy = self.root / "an app" / "sync"
        support.shutil.copytree(BLOCK, copy, ignore=support.shutil.ignore_patterns("__pycache__"))
        out = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=copy, capture_output=True,
                             text=True, encoding="utf-8", errors="replace", timeout=300)
        self.assertEqual(out.returncode, 0, out.stderr[-3000:])
        self.assertRegex(out.stderr, r"Ran [1-9][0-9]+ tests")


if __name__ == "__main__":
    unittest.main()
