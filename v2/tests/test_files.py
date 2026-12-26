"""Tests of thinkerer.store.files (step 02)."""
import support  # noqa: F401
from support import NOW, REPO, fixed_clock, temp_root

import ast
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from thinkerer.store import files
from thinkerer.store.files import Locked, UnsafePath

CODE = Path(__file__).resolve().parent.parent


def tmp_names(folder: Path):
    return [p.name for p in folder.iterdir() if p.name.endswith(".tmp")]


class AtomicWrite(unittest.TestCase):
    def test_failure_after_temp_written_keeps_old_file(self):
        """Z30: a write that fails after the temporary file is written leaves the old file."""
        with temp_root() as root:
            target = root / "a.txt"
            target.write_bytes(b"old \xc3\xa9\r\n")
            with mock.patch("os.replace", side_effect=OSError("boom")), \
                    mock.patch("time.sleep"):
                with self.assertRaises(OSError):
                    files.write_text(target, "new")
            self.assertEqual(target.read_bytes(), b"old \xc3\xa9\r\n")
            self.assertEqual(tmp_names(root), [])

    def test_no_tmp_after_two_writes(self):
        """Z30: two writes in a row never leave a .tmp."""
        with temp_root() as root:
            files.write_text(root / "a.txt", "one")
            files.write_text(root / "a.txt", "two")
            self.assertEqual(tmp_names(root), [])
            self.assertEqual((root / "a.txt").read_text(encoding="utf-8"), "two")
            self.assertEqual([p.name for p in root.iterdir()], ["a.txt"])

    def test_creates_parents(self):
        """Z30: a write creates missing parent folders."""
        with temp_root() as root:
            files.write_json(root / "x" / "y" / "z.json", {"a": 1})
            self.assertEqual(json.loads((root / "x" / "y" / "z.json").read_text(encoding="utf-8")), {"a": 1})

    def test_replace_fails_twice_then_works(self):
        """Z30: os.replace failing twice, then succeeding, still writes."""
        real = os.replace
        calls = []

        def flaky(src, dst):
            calls.append(1)
            if len(calls) <= 2:
                raise PermissionError("busy")
            return real(src, dst)

        with temp_root() as root:
            with mock.patch("os.replace", side_effect=flaky), mock.patch("time.sleep"):
                files.write_bytes(root / "a.bin", b"\x00\x01")
            self.assertEqual(len(calls), 3)
            self.assertEqual((root / "a.bin").read_bytes(), b"\x00\x01")
            self.assertEqual(tmp_names(root), [])

    def test_gives_up_after_five_tries(self):
        """Z30: os.replace failing five times raises and leaves no .tmp."""
        with temp_root() as root:
            with mock.patch("os.replace", side_effect=PermissionError("busy")) as rep, \
                    mock.patch("time.sleep"):
                with self.assertRaises(PermissionError):
                    files.write_bytes(root / "a.bin", b"x")
            self.assertEqual(rep.call_count, 5)
            self.assertEqual(os.listdir(root), [])

    def test_temp_names_are_unique(self):
        """Z30: the temporary file has a unique name ending in .tmp."""
        seen = []
        real = os.replace

        def spy(src, dst):
            seen.append(Path(src).name)
            return real(src, dst)

        with temp_root() as root:
            with mock.patch("os.replace", side_effect=spy):
                files.write_text(root / "a.txt", "1")
                files.write_text(root / "a.txt", "2")
        self.assertEqual(len(set(seen)), 2)
        for name in seen:
            self.assertTrue(name.startswith("a.txt.") and name.endswith(".tmp"), name)

    def test_rename_moves_and_replaces(self):
        """Z30: rename moves a file onto another, replacing it."""
        with temp_root() as root:
            (root / "a").write_bytes(b"new")
            (root / "b").write_bytes(b"old")
            files.rename(root / "a", root / "b")
            self.assertEqual((root / "b").read_bytes(), b"new")
            self.assertFalse((root / "a").exists())

    def test_rename_retries_then_gives_up(self):
        """Z30: rename retries a failing os.replace (twice, then works; five times, raises)."""
        real = os.replace
        calls = []

        def flaky(src, dst):
            calls.append(1)
            if len(calls) <= 2:
                raise PermissionError("busy")
            return real(src, dst)

        with temp_root() as root:
            (root / "a").write_bytes(b"x")
            with mock.patch("os.replace", side_effect=flaky), mock.patch("time.sleep"):
                files.rename(root / "a", root / "b")
            self.assertEqual((len(calls), (root / "b").read_bytes()), (3, b"x"))
            (root / "c").write_bytes(b"y")
            with mock.patch("os.replace", side_effect=PermissionError("busy")) as rep, \
                    mock.patch("time.sleep"):
                with self.assertRaises(PermissionError):
                    files.rename(root / "c", root / "d")
            self.assertEqual(rep.call_count, 5)
            self.assertTrue((root / "c").exists())

    def test_rename_needs_the_parent_of_dst(self):
        """Z30: rename never creates folders: a missing parent is FileNotFoundError at once."""
        with temp_root() as root:
            (root / "a").write_bytes(b"x")
            with mock.patch("os.replace") as rep:
                with self.assertRaises(FileNotFoundError):
                    files.rename(root / "a", root / "no" / "b")
            rep.assert_not_called()

    def test_write_json_format(self):
        """Z30: write_json uses indent=1 and keeps non-ASCII text."""
        with temp_root() as root:
            files.write_json(root / "a.json", {"k": "é", "l": [1]})
            self.assertEqual((root / "a.json").read_text(encoding="utf-8"),
                             json.dumps({"k": "é", "l": [1]}, indent=1, ensure_ascii=False))


class LineEndings(unittest.TestCase):
    def test_crlf_stays_crlf(self):
        """F019: a CRLF file edited with read_doc and write_doc is CRLF throughout."""
        with temp_root() as root:
            p = root / "d.md"
            p.write_bytes(b"# T\r\nline one\r\nline two\r\n")
            text, nl = files.read_doc(p)
            self.assertEqual((text, nl), ("# T\nline one\nline two\n", "\r\n"))
            files.write_doc(p, text.replace("one", "1\nextra"), nl)
            raw = p.read_bytes()
            self.assertEqual(raw, b"# T\r\nline 1\r\nextra\r\nline two\r\n")
            self.assertNotIn(b"\r\r", raw)
            self.assertEqual(raw.replace(b"\r\n", b"").count(b"\n"), 0)

    def test_crlf_input_not_doubled(self):
        """F019: text that already holds CRLF doesn't become \\r\\r\\n."""
        with temp_root() as root:
            p = root / "d.md"
            files.write_doc(p, "a\r\nb\nc", "\r\n")
            self.assertEqual(p.read_bytes(), b"a\r\nb\r\nc")

    def test_lf_stays_lf(self):
        """F019: an LF file stays LF."""
        with temp_root() as root:
            p = root / "d.md"
            p.write_bytes(b"a\nb\n")
            text, nl = files.read_doc(p)
            self.assertEqual(nl, "\n")
            files.write_doc(p, text + "c\n", nl)
            self.assertEqual(p.read_bytes(), b"a\nb\nc\n")

    def test_bom_survives(self):
        """F019: a UTF-8 BOM is kept."""
        with temp_root() as root:
            p = root / "d.md"
            p.write_bytes(b"\xef\xbb\xbfa\r\nb\r\n")
            text, nl = files.read_doc(p)
            self.assertTrue(text.startswith("\ufeff"))
            files.write_doc(p, text + "c\n", nl)
            self.assertEqual(p.read_bytes(), b"\xef\xbb\xbfa\r\nb\r\nc\r\n")

    def test_write_text_keeps_bytes(self):
        """F019: write_text keeps bytes exactly (no newline conversion)."""
        with temp_root() as root:
            p = root / "d.txt"
            data = "a\r\nb\nc\r\r\nd\u00e9"
            files.write_text(p, data)
            self.assertEqual(p.read_bytes(), data.encode("utf-8"))


class Reading(unittest.TestCase):
    def test_read_text(self):
        with temp_root() as root:
            self.assertIsNone(files.read_text(root / "no"))
            self.assertEqual(files.read_text(root / "no", "d"), "d")
            (root / "a").write_bytes(b"x\r\ny")
            self.assertEqual(files.read_text(root / "a"), "x\r\ny")
            (root / "b").write_bytes(b"\xff\xfe")
            self.assertEqual(files.read_text(root / "b", "d"), "d")

    def test_read_json_defaults(self):
        """Z30: missing, empty, broken, non-UTF-8 and wrong-typed files give the default."""
        with temp_root() as root:
            (root / "empty").write_bytes(b"")
            (root / "broken").write_text("{", encoding="utf-8")
            (root / "latin").write_bytes(b'{"a": "\xe9"}')
            (root / "list").write_text("[1]", encoding="utf-8")
            (root / "dict").write_text('{"a": 1}', encoding="utf-8")
            for name in ("missing", "empty", "broken", "latin", "list"):
                self.assertEqual(files.read_json(root / name, {"d": 1}), {"d": 1}, name)
            self.assertEqual(files.read_json(root / "dict", []), [])
            self.assertEqual(files.read_json(root / "dict", {}), {"a": 1})
            self.assertEqual(files.read_json(root / "list", []), [1])

    def test_read_json_non_container_default_keeps_any_type(self):
        with temp_root() as root:
            (root / "n").write_text("5", encoding="utf-8")
            self.assertEqual(files.read_json(root / "n", None), 5)
            self.assertIsNone(files.read_json(root / "missing", None))

    def test_read_json_default_is_a_deep_copy(self):
        """Z30: changing the returned default doesn't change the caller's."""
        with temp_root() as root:
            default = {"a": [1, 2]}
            got = files.read_json(root / "missing", default)
            got["a"].append(3)
            self.assertEqual(default, {"a": [1, 2]})
            self.assertIsNot(got, default)

    def test_a_read_windows_refuses_for_an_instant_is_tried_again(self):
        """Z30: a read Windows refuses for an instant (another thread's os.replace onto the file) is tried again, so
        a proposal being saved never reads as missing: read_text, read_json and read_doc (G3 step 16 retry)."""
        with temp_root() as root:
            target = root / "x.md"
            target.write_bytes(b'{"a": 1}\r\n')
            real, calls = Path.read_bytes, []

            def refuse_once(self: Path) -> bytes:
                calls.append(1)
                if len(calls) % 2 == 1:
                    raise PermissionError(13, "Permission denied")
                return real(self)

            with mock.patch.object(Path, "read_bytes", refuse_once):
                self.assertEqual(files.read_text(target), '{"a": 1}\r\n')
                self.assertEqual(files.read_json(target, {}), {"a": 1})
                self.assertEqual(files.read_doc(target), ('{"a": 1}\n', "\r\n"))
            self.assertEqual(len(calls), 6)

    def test_a_read_refusal_that_lasts_is_not_hidden(self):
        """Z30: a read refused five times in a row (50 ms apart) is what it was before: the default for read_text and
        read_json, PermissionError from read_doc. A folder (refused by Windows too) isn't waited on."""
        with temp_root() as root:
            target = root / "x.md"
            target.write_text("x", encoding="utf-8")
            calls: list[int] = []

            def refuse(self: Path) -> bytes:
                calls.append(1)
                raise PermissionError(13, "Permission denied")

            with mock.patch.object(Path, "read_bytes", refuse), mock.patch("time.sleep") as sleep:
                self.assertEqual(files.read_text(target, "d"), "d")
                self.assertEqual(files.read_json(target, {"d": 1}), {"d": 1})
                with self.assertRaises(PermissionError):
                    files.read_doc(target)
                self.assertEqual((len(calls), sleep.call_count), (15, 12))
                calls.clear()
                self.assertEqual(files.read_text(root, "d"), "d")
                self.assertEqual(len(calls), 1)


class Fresh(unittest.TestCase):
    def setUp(self):
        self.cm = temp_root()
        self.root = self.cm.__enter__()
        self.p = self.root / "f"
        self.p.write_text("x", encoding="utf-8")
        os.utime(self.p, (1000, 1000))

    def tearDown(self):
        self.cm.__exit__(None, None, None)

    def test_older_newer_slack(self):
        self.assertFalse(files.fresh(self.p, 1010))
        self.assertTrue(files.fresh(self.p, 1000))
        self.assertTrue(files.fresh(self.p, 990))
        self.assertTrue(files.fresh(self.p, 1000.5))        # within the 1 s slack
        self.assertTrue(files.fresh(self.p, 1001))          # exactly the slack
        self.assertFalse(files.fresh(self.p, 1001.5))
        self.assertTrue(files.fresh(self.p, 1010, slack=10))

    def test_missing_and_folder(self):
        self.assertFalse(files.fresh(self.root / "no", 0))
        self.assertFalse(files.fresh(self.root, 0))

    def test_nonempty(self):
        self.p.write_bytes(b"")
        os.utime(self.p, (1000, 1000))
        self.assertTrue(files.fresh(self.p, 1000))
        self.assertFalse(files.fresh(self.p, 1000, nonempty=True))


def make_link(link: Path, target: Path) -> bool:
    try:
        os.symlink(target, link, target_is_directory=True)
        return True
    except (OSError, NotImplementedError):
        pass
    if os.name == "nt":
        res = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                             capture_output=True, text=True)
        return res.returncode == 0 and link.exists()
    return False


class Safe(unittest.TestCase):
    def test_a_file_deleted_while_it_is_looked_up(self):
        """Windows gives such a file's path as C:\\$Extend\\$Deleted for an instant: looked up again, not refused. A path
        that leads outside every time still is."""
        with temp_root() as root:
            real, asked = Path.resolve, []

            def resolve(path, strict=False):
                if path.name == "inbox.lock":
                    asked.append(path)
                    if len(asked) <= gone:
                        return Path("C:/$Extend/$Deleted/0001")
                return real(path, strict)

            with mock.patch.object(Path, "resolve", resolve):
                gone = 3
                self.assertEqual(files.safe(root, "inbox.lock"), root / "inbox.lock")
                self.assertEqual(len(asked), 4)
                gone = 10_000
                with self.assertRaises(UnsafePath):
                    files.safe(root, "inbox.lock")

    def check_bad(self, root, rel):
        with self.assertRaises(UnsafePath, msg=repr(rel)):
            files.safe(root, rel)

    def test_refused(self):
        with temp_root() as root:
            for rel in ["..", "../x", "a/../../x", "a\\..\\..\\x", ".", "", "./", "/abs", "/foo",
                        "\\foo", "C:x", "C:\\x", "C:/x", "\\\\server\\share", "a:b", "a\x00b",
                        "nul", "NUL", "CON.txt", "con.tar.gz", "a/aux", "a/Com1.md", "lpt9",
                        "x:", "a/b:stream", str(root), str(root.parent)]:
                self.check_bad(root, rel)

    def test_good(self):
        with temp_root() as root:
            got = files.safe(root, "a/b/c.txt")
            self.assertEqual(got, root / "a" / "b" / "c.txt")
            self.assertEqual(files.safe(root, Path("x") / "y"), root / "x" / "y")
            self.assertEqual(files.safe(root, "console.txt"), root / "console.txt")
            self.assertEqual(files.safe(root, "com10"), root / "com10")
            self.assertEqual(files.safe(root, "a.b"), root / "a.b")

    def test_sibling_with_same_prefix(self):
        with temp_root() as base:
            root, old = base / "root", base / "root-old"
            root.mkdir()
            old.mkdir()
            self.check_bad(root, "../root-old")
            self.check_bad(root, "..\\root-old\\x")
            self.assertEqual(files.safe(old, "x"), old / "x")
            self.assertEqual(files.safe(root, "x"), root / "x")

    def test_existing_target_ok(self):
        with temp_root() as root:
            (root / "d").mkdir()
            (root / "d" / "f").write_text("x", encoding="utf-8")
            self.assertEqual(files.safe(root, "d/f"), root / "d" / "f")

    def test_link_pointing_out(self):
        with temp_root() as base:
            root, outside = base / "root", base / "outside"
            root.mkdir()
            outside.mkdir()
            (outside / "secret").write_text("s", encoding="utf-8")
            if not make_link(root / "link", outside):
                self.skipTest("can't make a symbolic link or junction here")
            self.check_bad(root, "link")
            self.check_bad(root, "link/secret")
            self.check_bad(root, "link/new")

    def test_junction(self):
        if os.name != "nt":
            self.skipTest("junctions are Windows only")
        with temp_root() as base:
            root, outside = base / "root", base / "outside"
            root.mkdir()
            outside.mkdir()
            res = subprocess.run(["cmd", "/c", "mklink", "/J", str(root / "j"), str(outside)],
                                 capture_output=True, text=True)
            if res.returncode != 0:
                self.skipTest("can't make a junction here")
            self.check_bad(root, "j/x")
            self.check_bad(root, "j")


def dead_pid() -> int:
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    return proc.pid


class Pid(unittest.TestCase):
    def test_alive_and_dead(self):
        self.assertTrue(files.pid_alive(os.getpid()))
        self.assertFalse(files.pid_alive(dead_pid()))
        for bad in (0, -1):
            self.assertFalse(files.pid_alive(bad))

    def test_running_child_is_alive(self):
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            self.assertTrue(files.pid_alive(proc.pid))
        finally:
            proc.kill()
            proc.wait()
        self.assertFalse(files.pid_alive(proc.pid))


class Lock(unittest.TestCase):
    def test_taken_and_released_with_missing_parent(self):
        with temp_root() as root:
            p = root / "sub" / "x.lock"
            with files.lock(p, stale_after=100):
                rec = json.loads(p.read_text(encoding="utf-8"))
                self.assertEqual(rec["pid"], os.getpid())
                self.assertTrue(rec["token"])
                self.assertIn("started", rec)
            self.assertFalse(p.exists())
            self.assertEqual(os.listdir(p.parent), [])

    def test_released_on_error(self):
        with temp_root() as root:
            p = root / "x.lock"
            with self.assertRaises(KeyError):
                with files.lock(p, stale_after=100):
                    raise KeyError("x")
            self.assertFalse(p.exists())

    def test_waits_until_timeout(self):
        with temp_root() as root:
            p = root / "x.lock"
            with files.lock(p, stale_after=100):
                start = time.monotonic()
                with self.assertRaises(Locked) as cm:
                    with files.lock(p, stale_after=100, timeout=0.3):
                        self.fail("got a held lock")
                self.assertGreaterEqual(time.monotonic() - start, 0.25)
                self.assertEqual(cm.exception.holder["pid"], os.getpid())
            self.assertFalse(p.exists())

    def test_timeout_zero_fails_at_once(self):
        with temp_root() as root:
            p = root / "x.lock"
            with files.lock(p, stale_after=100):
                start = time.monotonic()
                with self.assertRaises(Locked):
                    with files.lock(p, stale_after=100, timeout=0):
                        pass
                self.assertLess(time.monotonic() - start, 0.1)

    def test_gets_it_when_released_during_wait(self):
        with temp_root() as root:
            p = root / "x.lock"
            got = []
            def release():                 # on Windows the waiter may be reading it at that instant
                for _ in range(200):
                    try:
                        p.unlink()
                        return
                    except PermissionError:
                        time.sleep(0.01)

            with files.lock(p, stale_after=100):
                threading.Timer(0.2, release).start()
                with files.lock(p, stale_after=100, timeout=5):
                    got.append(1)
            self.assertEqual(got, [1])

    def test_dead_pid_taken_over(self):
        with temp_root() as root:
            p = root / "x.lock"
            p.write_text(json.dumps({"pid": dead_pid(), "started": time.time(), "token": "old"}),
                         encoding="utf-8")
            with files.lock(p, stale_after=3600, timeout=0):
                self.assertEqual(json.loads(p.read_text(encoding="utf-8"))["pid"], os.getpid())
            self.assertEqual(os.listdir(root), [])

    def test_old_lock_taken_over_with_fixed_clock(self):
        with temp_root() as root:
            p = root / "x.lock"
            p.write_text(json.dumps({"pid": os.getpid(), "started": NOW - 1000, "token": "old"}),
                         encoding="utf-8")
            with files.lock(p, stale_after=100, timeout=0, clock=fixed_clock()):
                rec = json.loads(p.read_text(encoding="utf-8"))
                self.assertEqual(rec["started"], NOW)
                self.assertNotEqual(rec["token"], "old")
            self.assertEqual(os.listdir(root), [])

    def test_young_lock_of_live_process_not_taken(self):
        with temp_root() as root:
            p = root / "x.lock"
            p.write_text(json.dumps({"pid": os.getpid(), "started": NOW - 10, "token": "t"}),
                         encoding="utf-8")
            with self.assertRaises(Locked):
                with files.lock(p, stale_after=100, timeout=0, clock=fixed_clock()):
                    pass
            self.assertTrue(p.exists())

    def test_release_retries_a_delete_windows_refuses_for_an_instant(self):
        """A waiter reading the lock file as it is released mustn't leave the lock behind."""
        with temp_root() as root:
            p = root / "x.lock"
            real_unlink, calls = Path.unlink, []

            def flaky_unlink(self, *a, **k):
                calls.append(self)
                if len(calls) == 1:
                    raise PermissionError("in use")
                return real_unlink(self, *a, **k)

            with mock.patch.object(Path, "unlink", flaky_unlink):
                with files.lock(p, stale_after=100, timeout=0):
                    pass
            self.assertFalse(p.exists())
            self.assertEqual(len(calls), 2)

    def test_a_create_windows_refuses_for_an_instant_is_tried_again(self):
        """Z11: the exclusive create Windows refuses (PermissionError) while the last holder's file is still being
        deleted is tried again, not raised: two edits of one proposal at once failed on it (G3 step 16 retry)."""
        with temp_root() as root:
            p = root / "x.lock"
            real_open, calls = os.open, []

            def refuse_once(path, flags, *a, **k):
                if Path(path) == p:
                    calls.append(1)
                    if len(calls) == 1:
                        raise PermissionError(13, "Permission denied")
                return real_open(path, flags, *a, **k)

            for timeout in (10, 0):                       # timeout=0 too: a refusal isn't "someone holds it"
                calls.clear()
                with mock.patch("os.open", refuse_once):
                    with files.lock(p, stale_after=100, timeout=timeout) as token:
                        self.assertEqual(json.loads(p.read_text(encoding="utf-8"))["token"], token)
                self.assertEqual(len(calls), 2)
                self.assertFalse(p.exists())

    def test_a_refusal_that_lasts_is_raised_never_taken_for_the_lock(self):
        """Z11: a create refused five times in a row (50 ms apart) raises PermissionError; the body never runs."""
        with temp_root() as root:
            p = root / "x.lock"
            calls, ran = [], []

            def refuse(path, flags, *a, **k):
                calls.append(1)
                raise PermissionError(13, "Permission denied")

            with mock.patch("os.open", refuse), mock.patch("time.sleep") as sleep:
                with self.assertRaises(PermissionError):
                    with files.lock(p, stale_after=100, timeout=10):
                        ran.append(1)
            self.assertEqual((len(calls), ran), (5, []))
            self.assertEqual([c.args for c in sleep.call_args_list], [(0.05,)] * 4)
            self.assertFalse(p.exists())

    def test_the_lock_survives_a_lock_file_hammered_by_threads(self):
        """Z11: four threads taking and releasing one lock 50 times each never see an error or two holders (the
        race the G3 step 16 retry fixed showed about once in a thousand takes; repeated here, RECIPE 5.2)."""
        with temp_root() as root:
            p = root / "x.lock"
            inside, worst, errors, done = [0], [0], [], []

            def work():
                try:
                    for _ in range(50):
                        with files.lock(p, stale_after=100, timeout=30):
                            inside[0] += 1
                            worst[0] = max(worst[0], inside[0])
                            inside[0] -= 1
                            done.append(1)
                except Exception as err:                    # noqa: BLE001
                    errors.append(err)

            threads = [threading.Thread(target=work) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual((errors, worst[0], len(done)), ([], 1, 200))
            self.assertEqual(os.listdir(root), [])

    def test_unreadable_lock_goes_by_mtime(self):
        with temp_root() as root:
            p = root / "x.lock"
            p.write_text("garbage", encoding="utf-8")
            with self.assertRaises(Locked):        # fresh by its mtime, whatever the injected clock says
                with files.lock(p, stale_after=100, timeout=0, clock=fixed_clock(time.time() + 10_000)):
                    pass
            old = time.time() - 1000
            os.utime(p, (old, old))
            with files.lock(p, stale_after=100, timeout=0, clock=fixed_clock(0)):
                pass
            self.assertFalse(p.exists())

    def test_release_keeps_a_lock_another_holder_took_over(self):
        with temp_root() as root:
            p = root / "x.lock"
            other = {"pid": os.getpid(), "started": time.time(), "token": "someone-else"}
            with files.lock(p, stale_after=100):
                p.write_text(json.dumps(other), encoding="utf-8")   # same PID, another token
            self.assertEqual(json.loads(p.read_text(encoding="utf-8")), other)

    def test_release_when_file_already_gone(self):
        with temp_root() as root:
            p = root / "x.lock"
            with files.lock(p, stale_after=100):
                p.unlink()
            self.assertFalse(p.exists())

    def test_threads_exclude_each_other(self):
        with temp_root() as root:
            p = root / "x.lock"
            inside, worst = [0], [0]

            def work():
                with files.lock(p, stale_after=100, timeout=10):
                    inside[0] += 1
                    worst[0] = max(worst[0], inside[0])
                    time.sleep(0.01)
                    inside[0] -= 1

            threads = [threading.Thread(target=work) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(worst[0], 1)
            self.assertEqual(os.listdir(root), [])


class AppendLine(unittest.TestCase):
    """files.append_line (step 10)."""

    def test_creates_folders_and_adds_lines(self):
        """E17: the parent folders are made; each line ends with a newline, UTF-8."""
        with temp_root() as root:
            target = root / "a" / "b" / "t.jsonl"
            files.append_line(target, "one")
            files.append_line(target, "two \u00e7")
            self.assertEqual(target.read_bytes(), "one\ntwo \u00e7\n".encode("utf-8"))

    def test_a_line_break_is_refused(self):
        """E17: a line holds no \\n or \\r, and nothing is written."""
        with temp_root() as root:
            for bad in ("a\nb", "a\rb", "a\r\nb", "\n"):
                with self.assertRaises(ValueError):
                    files.append_line(root / "t.txt", bad)
            self.assertFalse((root / "t.txt").exists())

    def test_a_torn_last_line_stays_on_its_own_line(self):
        """E17: a file that doesn't end with a newline gets one first."""
        with temp_root() as root:
            target = root / "t.txt"
            target.write_bytes(b"whole\ntorn")
            files.append_line(target, "next")
            self.assertEqual(target.read_bytes(), b"whole\ntorn\nnext\n")
            target.write_bytes(b"")
            files.append_line(target, "first")
            self.assertEqual(target.read_bytes(), b"first\n")


class OpenLog(unittest.TestCase):
    def test_a_new_log_has_its_folder_and_utf8_and_plain_line_ends(self):
        """Z20 (step 24): a log is opened new, its folders made, UTF-8, and "\\n" is not turned into CRLF."""
        with temp_root() as root:
            target = root / "logs" / "2027-01-13" / "run.jsonl"
            with files.open_log(target) as log:
                log.write('{"t": 0, "msg": "é…"}\n')
                log.flush()
                self.assertEqual(target.read_bytes(), '{"t": 0, "msg": "é…"}\n'.encode("utf-8"))
                log.write("second\n")
            self.assertEqual(target.read_bytes().count(b"\r"), 0)
            self.assertTrue(target.read_bytes().endswith(b"second\n"))

    def test_an_existing_log_is_never_opened_again(self):
        """Call 14 (step 24): two runs never share a log: opening one that exists is a FileExistsError, and it is
        left as it was."""
        with temp_root() as root:
            target = root / "run.jsonl"
            target.write_bytes(b"first run\n")
            with self.assertRaises(FileExistsError):
                files.open_log(target)
            self.assertEqual(target.read_bytes(), b"first run\n")

    def test_a_path_may_be_text_or_a_path(self):
        """Z20 (step 24): StrPath."""
        with temp_root() as root:
            files.open_log(str(root / "a" / "b.jsonl")).close()
            self.assertTrue((root / "a" / "b.jsonl").is_file())


class OnlyFilesWrites(unittest.TestCase):
    """Done when: store\\files.py is the only module that writes files itself."""

    WRITE_MODE = set("wax+")

    def problems(self, tree: ast.AST, name: str):
        found = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            attr = func.attr if isinstance(func, ast.Attribute) else None
            plain = func.id if isinstance(func, ast.Name) else None
            if attr in ("write_text", "write_bytes"):
                # a call on the store.files module itself (imported as `files`) is the one writer
                if not (isinstance(func.value, ast.Name) and func.value.id == "files"):
                    found.append(f"{name}:{node.lineno} {attr}")
            elif attr == "replace" and isinstance(func.value, ast.Name) and func.value.id == "os":
                found.append(f"{name}:{node.lineno} os.replace")
            elif plain == "open" or attr == "open":
                # open(path, mode) / Path.open(mode) / os.fdopen is not checked here
                args = list(node.args)
                mode = None
                if plain == "open" and len(args) >= 2:
                    mode = args[1]
                elif attr == "open" and args:
                    mode = args[0]
                for kw in node.keywords:
                    if kw.arg == "mode":
                        mode = kw.value
                if mode is None:
                    continue
                if not (isinstance(mode, ast.Constant) and isinstance(mode.value, str)):
                    found.append(f"{name}:{node.lineno} open with a computed mode")
                elif self.WRITE_MODE & set(mode.value):
                    found.append(f"{name}:{node.lineno} open(..., {mode.value!r})")
        return found

    def test_only_store_files_writes(self):
        found = []
        for path in sorted((CODE / "thinkerer").rglob("*.py")):
            rel = path.relative_to(CODE / "thinkerer")
            if rel.parts == ("store", "files.py"):
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            found += self.problems(tree, str(rel))
        self.assertEqual(found, [])

    def test_the_scan_sees_writes(self):
        tree = ast.parse("import os\nos.replace(a, b)\nopen(p, 'w')\nopen(p, mode='ab')\n"
                         "q.write_text('x')\nq.write_bytes(b'')\nq.open('x')\nopen(p)\nopen(p, 'rb')\n")
        self.assertEqual(len(self.problems(tree, "t")), 6)

    def test_the_scan_allows_the_files_module_only(self):
        """Step 04 narrowed the scan: files.write_text/write_bytes pass, any other receiver is caught."""
        tree = ast.parse("files.write_text(p, 'x')\nfiles.write_bytes(p, b'')\n")
        self.assertEqual(self.problems(tree, "t"), [])
        tree = ast.parse("self.files.write_text(p, 'x')\nfile.write_text('x')\nother.write_bytes(b'')\n"
                         "Path(p).write_text('x')\n")
        self.assertEqual(len(self.problems(tree, "t")), 4)


class G2Fixes(unittest.TestCase):
    """Helpers the G2 fixes added to store\\files.py (v2\\steps\\G2-check.md)."""

    def test_unlink_retries_then_gives_up_and_a_missing_file_is_fine(self):
        """S8: a refusal Windows makes for an instant is retried five times, then raised."""
        from unittest import mock
        with temp_root() as root:
            target = root / "t.txt"
            target.write_text("x")
            calls: list[int] = []
            real = Path.unlink

            def refuse(self: Path, missing_ok: bool = False) -> None:
                if self == target:
                    calls.append(1)
                    raise PermissionError("in use")
                real(self, missing_ok=missing_ok)

            with mock.patch.object(Path, "unlink", refuse):
                with self.assertRaises(PermissionError):
                    files.unlink(target)
            self.assertEqual(len(calls), 5)
            target.unlink()
            files.unlink(target)

    def test_set_aside_never_overwrites_an_earlier_set_aside(self):
        """S2: a file that can't be read is renamed to <name>.broken-<epoch>, with a free name each time."""
        with temp_root() as root:
            target = root / "inbox.json"
            for text in ("one", "two"):
                target.write_text(text)
                files.set_aside(target, lambda: 1234.0)
            self.assertEqual(sorted(p.name for p in root.iterdir()), ["inbox.json.broken-1234", "inbox.json.broken-1235"])
            self.assertEqual((root / "inbox.json.broken-1234").read_text(), "one")

    def test_lock_yields_its_token_and_a_non_finite_started_is_stale_by_mtime(self):
        """S9: the token in the lock file is the one the `with` gets; a record with started=Infinity is judged by its file."""
        with temp_root() as root:
            path = root / "l.lock"
            with files.lock(path, stale_after=600) as token:
                self.assertEqual(json.loads(path.read_text())["token"], token)
            path.write_text(json.dumps({"pid": os.getpid(), "started": float("inf")}))
            old = time.time() - 3600
            os.utime(path, (old, old))
            with files.lock(path, stale_after=600, timeout=0.5):
                pass


if __name__ == "__main__":
    unittest.main()
