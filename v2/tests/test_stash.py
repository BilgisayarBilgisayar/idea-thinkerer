"""No covered file beside a terminal (`flows\\stash.py`; G6 brief, step 114). Made-up files in temporary folders.

Every point where a crash can stop it has a test of its own: nothing of the user's is ever lost or written over."""
import support  # noqa: F401

import ctypes
import errno
import os
import time
import unittest
from pathlib import Path
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import phases
from thinkerer.engine.phases import RunSpec
from thinkerer.flows import gates, needs, reads, registry, stash
from thinkerer.store import files, journal
from thinkerer.store import work as work_store

APP, WORK = "tuner", "a-tuner"
NAMES = ("notes/private.txt", "notes/other.txt", "third.secret")
CONTENT = {name: f"mine {n}\r\n".encode() for n, name in enumerate(NAMES)}


class Killed(BaseException):
    """A kill or a power cut: nothing gets to tidy up."""


class Base(unittest.TestCase):
    never = ["notes/private.txt", "notes/other.txt", "*.secret"]

    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.records = self.root / "projects" / APP
        self.folder = self.records / "work" / WORK
        self.code = self.folder / "app"
        files.write_json(self.records / "app.json", {"name": APP, "title": "Tuner", "kind": "built_here"})
        self.rules(*self.never)
        files.write_json(self.folder / "item.json", {"id": WORK, "app": APP, "kind": "app"})
        files.write_text(self.code / "main.py", "print(1)\n")
        for name, data in CONTENT.items():
            self.put(name, data)
        self.stashes = self.root / "state" / "stash"

    def rules(self, *never):
        files.write_json(self.records / "rules.json", {"rules": {"never_read": list(never)}, "history": []})

    def put(self, name, data=b"x"):
        path = self.code / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def spec(self, **more):
        folders = [self.folder, *more.get("add_dirs", [])]
        deny = reads.run_deny(self.ctx, APP, WORK, commands=True, folders=folders)
        values = {"kind": "execute", "prompt": "x", "cwd": self.folder, "tools": ["Read", "Bash"], "model": "m",
                  "effort": None, "writable": [], "wrap_up_writable": [], "wrap_up_message": "", "deny": deny,
                  "shell": True, "meta": {"app": APP, "work": WORK, "player": "claude"}}
        return RunSpec(**{**values, **more})

    def there(self):
        return {name for name in NAMES if (self.code / name).exists()}

    def assert_all_back(self):
        for name, data in CONTENT.items():
            self.assertEqual((self.code / name).read_bytes(), data, name)
        self.assertEqual(list(self.stashes.glob("*")), [])

    def everything(self):
        """The bytes of every file that was the user's, wherever it is now."""
        return sorted(p.read_bytes() for p in (*self.code.rglob("*"), *self.stashes.rglob("*"))
                      if p.is_file() and p.read_bytes().startswith(b"mine"))

    def killed_at(self, call):
        """`files.rename` that dies in place of its `call`-th move (from 1)."""
        real, seen = files.rename, []

        def rename(src, dst):
            seen.append(src)
            if len(seen) == call:
                raise Killed
            real(src, dst)

        return mock.patch.object(files, "rename", rename)


class Out(Base):
    def test_gone_and_back(self):
        with stash.around(self.ctx, self.spec()):
            self.assertEqual(self.there(), set())
            self.assertTrue((self.code / "main.py").exists())
            record = files.read_json(next(self.stashes.glob("*/list.json")), None)
            self.assertEqual((record["pid"], record["app"], len(record["files"])), (os.getpid(), APP, 3))
        self.assert_all_back()

    def test_no_spelling_of_the_name_opens_it(self):
        """S033: also other capitals and the short name of the disk."""
        long = self.put("a much longer name.secret", b"mine long")
        buffer = ctypes.create_unicode_buffer(500)
        ctypes.windll.kernel32.GetShortPathNameW(str(long), buffer, 500)
        spellings = [self.code / "NOTES" / "PRIVATE.TXT", self.code / "notes" / "PriVate.Txt", Path(buffer.value)]
        with stash.around(self.ctx, self.spec()):
            self.assertEqual([p for p in spellings if p.exists()], [])
        self.assertEqual(long.read_bytes(), b"mine long")

    def test_a_covered_folder_goes_as_one(self):
        self.rules("vault")
        self.put("vault/a/b.txt", b"mine b")
        with stash.around(self.ctx, self.spec()):
            self.assertFalse((self.code / "vault").exists())
            record = files.read_json(next(self.stashes.glob("*/list.json")), None)
            self.assertEqual([Path(e["from"]) for e in record["files"]], [self.code / "vault"])
        self.assertEqual((self.code / "vault" / "a" / "b.txt").read_bytes(), b"mine b")

    def test_a_folder_given_twice_is_taken_once(self):
        with stash.around(self.ctx, self.spec(add_dirs=[self.code, self.code / "notes"])):
            self.assertEqual(self.there(), set())
        self.assert_all_back()

    def test_the_programs_own_files_stay(self):
        """A rule like `*.json` or `*.md` never takes a file of the runner's from under the guard."""
        self.rules("*.json", "*.md")
        own = [self.folder / name for name in ("PLAN.md", "rules.json", "steps/01-report.md", ".guide/a.json",
                                               ".map/a.json", ".build-env/a.json")]
        for path in own:
            if not path.exists():
                files.write_text(path, "{}")
        taken = [self.put("data.json"), self.folder / "attachments" / "a.json", self.folder / ".trial" / "code" / "b.md",
                 self.folder / "repo" / "c.json"]
        for path in taken[1:]:
            files.write_text(path, "{}")
        with stash.around(self.ctx, self.spec()):
            self.assertEqual([p.exists() for p in own], [True] * len(own))
            self.assertEqual((self.folder / "item.json").exists(), True)
            self.assertEqual([p.exists() for p in taken], [False] * len(taken))
        self.assertEqual([p.exists() for p in taken], [True] * len(taken))

    def test_the_requests_copy_is_code(self):
        folder = self.records / "work" / "requests"
        files.write_text(folder / "a.secret", "mine")
        self.assertEqual(stash.covered(self.ctx, APP, None, [folder]), [folder / "a.secret"])

    def test_gits_folder_is_left(self):
        self.rules("*.secret", "config")
        self.put(".git/config")
        self.assertEqual(stash.covered(self.ctx, APP, WORK, [self.folder]), [self.code / "third.secret"])

    def test_a_link_that_is_covered_or_in_a_covered_folder_refuses(self):
        import _winapi
        outside = self.root / "outside"
        files.write_text(outside / "x.txt", "mine out")
        for rules, at in ((["vault"], "vault"), (["vault/"], "vault"), (["vault"], "vault/sub/link"),
                          (["vault/"], "vault/link")):
            with self.subTest(rules=rules, at=at):
                self.rules(*self.never, *rules)
                (self.code / at).parent.mkdir(parents=True, exist_ok=True)
                _winapi.CreateJunction(str(outside), str(self.code / at))
                with self.assertRaises(phases.CantStart) as said:
                    stash.around(self.ctx, self.spec()).__enter__()
                self.assertIn(APP, str(said.exception))
                self.assertEqual(self.there(), set(NAMES))
                os.rmdir(self.code / at)
        _winapi.CreateJunction(str(outside), str(self.code / "plain"))          # not covered: left, and not followed
        with stash.around(self.ctx, self.spec()):
            self.assertEqual((outside / "x.txt").read_text(), "mine out")
        os.rmdir(self.code / "plain")
        self.assert_all_back()

    def test_a_folder_that_cant_be_listed_or_rules_that_cant_be_read_refuse(self):
        real = os.scandir

        def scandir(path):
            if Path(path).name == "notes":
                raise PermissionError(13, "no")
            return real(path)

        spec = self.spec()
        with mock.patch.object(stash.os, "scandir", scandir), self.assertRaises(phases.CantStart):
            stash.around(self.ctx, spec).__enter__()
        files.write_text(self.records / "rules.json", "{")
        with self.assertRaises(phases.CantStart) as said:
            stash.around(self.ctx, spec).__enter__()
        self.assertNotIn("rules.json", str(said.exception))
        self.assertEqual(self.there(), set(NAMES))

    def test_nothing_covered_nothing_written(self):
        """No stash and no lock: a caller that holds the journal's lock isn't stopped."""
        self.rules()
        with self.ctx.lock("journal"), stash.away(self.ctx, "n", APP, WORK, [self.code]) as taken:
            self.assertEqual(taken, [])
        self.assertFalse(self.stashes.exists())

    def test_without_commands(self):
        with stash.around(self.ctx, self.spec(tools=["Read"], shell=False)):
            self.assertEqual(self.there(), set(NAMES))
        with stash.around(self.ctx, self.spec(meta={})):
            self.assertEqual(self.there(), set(NAMES))
        with stash.around(self.ctx, self.spec(tools=["Read"], shell=True)):        # Gemini's commands
            self.assertEqual(self.there(), set())

    def test_git_keeps_one(self):
        for args in (("init", "-q"), ("add", "-A"), ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")):
            support.git(*args, cwd=self.code)
        with self.assertRaises(stash.Tracked) as said:
            stash.around(self.ctx, self.spec()).__enter__()
        self.assertEqual(str(said.exception),
                         f"{APP}: git keeps 3 files its rules cover, so no run with commands starts on it")
        self.assertEqual(self.there(), set(NAMES))
        self.rules("vault")                                                          # in a covered folder too
        self.put("vault/a.txt")
        support.git("add", "-A", cwd=self.code)
        with self.assertRaises(stash.Tracked):
            stash.around(self.ctx, self.spec(cwd=self.code, add_dirs=[])).__enter__()

    def test_an_earlier_commit_of_a_strict_app_holds_one(self):
        """S033: a data file that was committed and then deleted is still in `git show`: no run with commands on a strict
        app, and one as before on another; a repository without a commit holds none."""
        def commit(what):
            support.git("add", "-A", cwd=self.code)
            support.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", what, cwd=self.code)

        for name in NAMES:
            files.unlink(self.code / name)
        support.git("init", "-q", cwd=self.code)
        strict = {"rules": {"never_read": self.never, "privacy": "strict"}, "history": []}
        files.write_json(self.records / "rules.json", strict)
        with stash.around(self.ctx, self.spec()):
            pass
        self.put("notes/private.txt")
        commit("with it")
        files.unlink(self.code / "notes/private.txt")
        commit("without it")
        with self.assertRaises(stash.Tracked) as said:
            stash.around(self.ctx, self.spec()).__enter__()
        self.assertEqual(str(said.exception), f"{APP}: earlier commits of its code hold 1 files its rules cover, "
                                              "so no run with commands starts on it")
        self.rules(*self.never)                                                      # not strict any more
        with stash.around(self.ctx, self.spec()):
            pass

    def test_another_disk(self):
        """Renaming only: what was taken goes back, and no run starts."""
        real = files.rename

        def rename(src, dst):
            if Path(src).name == "third.secret" or Path(src).name == "private.txt":
                raise OSError(errno.EXDEV, "another disk")
            real(src, dst)

        spec = self.spec()
        with mock.patch.object(files, "rename", rename), self.assertRaises(phases.CantStart) as said:
            stash.around(self.ctx, spec).__enter__()
        self.assertIn("moved", str(said.exception))
        self.assertNotIn("secret", str(said.exception))
        self.assert_all_back()

    def test_a_file_another_program_has_open(self):
        """Windows refuses the rename: the others go back, and it is no try."""
        spec = self.spec()
        with open(self.code / "third.secret", "rb"), self.assertRaises(phases.CantStart):
            stash.around(self.ctx, spec).__enter__()
        self.assert_all_back()

    def test_the_journals_lock_is_held_by_another(self):
        spec = self.spec()
        with support.journal_held(self.ctx), self.assertRaises(phases.CantStart):
            stash.around(self.ctx, spec).__enter__()
        self.assertEqual(self.there(), set(NAMES))

    def test_the_other_lanes_run_is_on_the_app(self):
        """Nothing is taken out of a folder another run is using."""
        spec = self.spec()
        current = self.root / "state" / "current_reply.json"
        files.write_json(current, {"pid": os.getppid(), "run_id": "r", "app": APP})
        with self.assertRaises(phases.CantStart):
            stash.around(self.ctx, spec).__enter__()
        self.assertEqual(self.there(), set(NAMES))
        for record in ({"pid": os.getppid(), "run_id": "r", "app": "else"}, {"pid": os.getpid(), "app": APP}):
            files.write_json(current, record)
            with stash.around(self.ctx, spec):
                self.assertEqual(self.there(), set())


class Crash(Base):
    """Each point where the pass can be killed, then what the next one does."""

    def crash(self, call):
        with self.killed_at(call), self.assertRaises(Killed):
            stash.around(self.ctx, self.spec()).__enter__()

    def test_between_the_list_and_the_first_rename(self):
        self.crash(1)
        self.assertEqual(self.there(), set(NAMES))
        self.assertEqual(len(list(self.stashes.glob("*/list.json"))), 1)
        self.assertEqual(stash.put_back(self.ctx), [])
        self.assert_all_back()

    def test_in_the_middle_of_taking_out(self):
        self.crash(2)
        self.assertEqual(len(self.there()), 2)
        self.assertEqual(self.everything(), sorted(CONTENT.values()))
        self.assertTrue(stash.put_back(self.ctx))
        self.assert_all_back()

    def test_after_the_last_one(self):
        going = stash.around(self.ctx, self.spec())
        going.__enter__()
        self.assertEqual(self.there(), set())
        lines = stash.put_back(self.ctx)
        self.assertEqual(len(lines), 1)
        self.assertNotIn("secret", lines[0])
        self.assert_all_back()

    def test_in_the_middle_of_putting_back(self):
        for call in (1, 2, 3):
            with self.subTest(call):
                going = stash.around(self.ctx, self.spec())
                going.__enter__()
                with self.killed_at(call), self.assertRaises(Killed):
                    stash.put_back(self.ctx)
                self.assertEqual(self.everything(), sorted(CONTENT.values()))
                stash.put_back(self.ctx)
                self.assert_all_back()

    def test_before_the_list_is_gone_and_before_the_folder_is(self):
        going = stash.around(self.ctx, self.spec())
        going.__enter__()
        with mock.patch.object(files, "unlink", side_effect=Killed), self.assertRaises(Killed):
            stash.put_back(self.ctx)
        self.assertEqual(stash.put_back(self.ctx), [])
        self.assert_all_back()
        (self.stashes / "empty").mkdir()                                    # killed between the list and its folder
        (self.stashes / "torn").mkdir()                                     # killed while the list was written
        (self.stashes / "torn" / "list.json.1.ab.tmp").write_text("{")
        self.assertEqual(stash.put_back(self.ctx), [])
        self.assertEqual(list(self.stashes.glob("*")), [])

    def test_a_run_starts_only_after_it_is_back(self):
        self.crash(3)
        with stash.around(self.ctx, self.spec()):
            self.assertEqual(self.there(), set())
            self.assertEqual(len(list(self.stashes.glob("*"))), 1)
        self.assert_all_back()

    def test_the_folder_is_made_again(self):
        going = stash.around(self.ctx, self.spec())
        going.__enter__()
        os.rmdir(self.code / "notes")
        stash.put_back(self.ctx)
        self.assert_all_back()

    def test_never_through_a_link(self):
        import _winapi
        outside = self.root / "outside"
        outside.mkdir()
        with stash.around(self.ctx, self.spec()):
            os.rmdir(self.code / "notes")
            _winapi.CreateJunction(str(outside), str(self.code / "notes"))
        self.assertEqual(list(outside.iterdir()), [])
        self.assertEqual(len(stash.left_out(self.ctx)), 2)
        self.assertEqual(self.everything(), sorted(CONTENT.values()))
        os.rmdir(self.code / "notes")
        stash.put_back(self.ctx)
        self.assert_all_back()

    def test_a_new_file_stays_and_so_does_the_old_one(self):
        with stash.around(self.ctx, self.spec()):
            (self.code / "notes" / "PRIVATE.TXT").write_bytes(b"new")
        self.assertEqual((self.code / "notes" / "private.txt").read_bytes(), b"new")
        self.assertEqual([p.read_bytes() for p in stash.left_out(self.ctx)], [CONTENT["notes/private.txt"]])
        self.assertEqual(stash.put_back(self.ctx), [])                       # nothing changed: nothing said again
        ((name, text),) = stash.alerts(self.ctx)
        folder = self.stashes / name
        self.assertEqual(text, f"1 files of {APP} are in {folder}, since new ones with their names were made: "
                               "put back the ones you want.")
        with stash.around(self.ctx, self.spec()):                            # the next run takes the new one too
            self.assertEqual(self.there(), set())
        self.assertEqual((self.code / "notes" / "private.txt").read_bytes(), b"new")
        (self.code / "notes" / "private.txt").unlink()                       # the user wants the old one
        stash.put_back(self.ctx)
        self.assert_all_back()
        self.assertEqual(stash.alerts(self.ctx), [])

    def test_killed_while_the_newer_one_of_a_name_is_out(self):
        """An old one that stayed out doesn't take the place of the newer one."""
        with stash.around(self.ctx, self.spec()):
            (self.code / "third.secret").write_bytes(b"mine, newer")
        self.ctx.clock = support.fixed_clock(support.NOW + 60)
        stash.around(self.ctx, self.spec()).__enter__()
        stash.put_back(self.ctx)
        self.assertEqual((self.code / "third.secret").read_bytes(), b"mine, newer")
        self.assertEqual([p.read_bytes() for p in stash.left_out(self.ctx)], [CONTENT["third.secret"]])

    def test_a_list_that_cant_be_read(self):
        going = stash.around(self.ctx, self.spec())
        going.__enter__()
        path = next(self.stashes.glob("*/list.json"))
        path.write_text("{")
        self.assertEqual(stash.put_back(self.ctx), [])
        self.assertEqual(self.there(), set())
        self.assertEqual(len(stash.left_out(self.ctx)), 3)
        self.assertIn(str(path.parent), stash.alerts(self.ctx)[0][1])
        self.assertEqual(self.everything(), sorted(CONTENT.values()))

    def test_another_process_has_them_out(self):
        going = stash.around(self.ctx, self.spec())
        going.__enter__()
        path = next(self.stashes.glob("*/list.json"))
        record = files.read_json(path, {})
        files.write_json(path, {**record, "pid": os.getppid()})
        self.assertEqual(stash.put_back(self.ctx), [])
        with self.assertRaises(phases.CantStart):                            # and no run starts beside it
            self.put("new.secret")
            stash.around(self.ctx, self.spec()).__enter__()
        (self.code / "new.secret").unlink()
        files.write_json(path, {**record, "pid": os.getppid(), "at": time.time() - 2 * 3600 - 1})
        self.assertTrue(stash.put_back(self.ctx))
        self.assert_all_back()

    def test_an_old_one_waits_while_a_run_is_on_the_app(self):
        """What couldn't go back doesn't come into a folder while another process's run works there."""
        with stash.around(self.ctx, self.spec()):
            (self.code / "third.secret").write_bytes(b"new")
        (self.code / "third.secret").unlink()
        current = self.root / "state" / "current_run.json"
        files.write_json(current, {"pid": os.getppid(), "run_id": "r", "app": APP})
        self.assertEqual(stash.put_back(self.ctx), [])
        self.assertFalse((self.code / "third.secret").exists())
        current.unlink()
        self.assertTrue(stash.put_back(self.ctx))
        self.assert_all_back()


class Gates(Base):
    def setUp(self):
        super().setUp()
        files.write_text(self.folder / "PLAN.md", "# Plan\n\n## Build facts\n- Test command: `pytest`\n"
                                                  "- Checker: none: a script\n- Start: none: a library\n")
        for args in (("init", "-q"), ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x", "--allow-empty")):
            support.git(*args, cwd=self.code)
        self.work = work_store.load_work(self.ctx, APP, WORK)

    def run_all(self):
        seen = []

        def bash(script, _cfg, *, timeout):
            seen.append(self.there())
            raise OSError("no Ubuntu")

        with mock.patch.object(gates, "names", return_value=["nobody"]):
            return gates.run_all(self.ctx, self.work, before=None, bash=bash), seen

    def test_the_commands_run_without_them(self):
        _verdict, seen = self.run_all()
        self.assertEqual(seen, [set()])
        self.assert_all_back()

    def test_git_keeps_one_so_the_gates_are_broken(self):
        support.git("add", "-A", "-f", cwd=self.code)
        verdict, seen = self.run_all()
        self.assertEqual((seen, verdict.ok), ([], False))
        self.assertIn("git keeps 3 files", verdict.broken)


class NeedsYou(Base):
    def strict(self, status="APPROVED", state="ACTIVE"):
        self.rules()
        files.write_json(self.records / "rules.json", {"rules": {"privacy": "strict", "never_read": ["*.secret"]}})
        files.write_text(self.records / "proposals" / f"{WORK}.md", f"# A tuner\nStatus: {status}\n")
        files.write_text(self.folder / "PROGRESS.md", f"State: {state}\n")

    def test_a_strict_apps_data_is_named(self):
        """S033, N008: a strict app's approved work, and its copy, with data files in them."""
        self.strict()
        files.write_text(self.root / "copies" / APP / "b.secret", "x")
        found = {(c.app, c.where): c.files for c in stash.copy_data(self.ctx)}
        self.assertEqual(found, {(APP, f"projects\\{APP}\\work\\{WORK}"): ("app/third.secret",),
                                 (APP, f"copies\\{APP}"): ("b.secret",)})
        lines = needs.status_lines(self.ctx, [needs.Problems(ubuntu=lambda c: {"ready": True}, heartbeat=lambda c: None,
                                                             find_claude=lambda: support.CODE)])
        self.assertIn("third.secret", lines[0])
        self.assertEqual(lines[0].count("third.secret"), 1)

    def test_done_unapproved_or_not_strict_is_not(self):
        for given in ({"state": "DONE"}, {"status": "PROPOSED"}):
            self.strict(**given)
            self.assertEqual(list(stash.copy_data(self.ctx)), [], given)
        self.strict()
        self.rules("*.secret")
        self.assertEqual(list(stash.copy_data(self.ctx)), [])

    def test_the_alert_of_what_stayed_out(self):
        with stash.around(self.ctx, self.spec()):
            (self.code / "third.secret").write_bytes(b"new")
        flow = needs.Problems(ubuntu=lambda c: {"ready": True}, heartbeat=lambda c: None,
                              find_claude=lambda: support.CODE)
        (need,) = needs.waiting(self.ctx, [flow])
        self.assertEqual(need.stage.name, "alert")
        self.assertIn(f"1 files of {APP} are in ", need.stage.ask)
        self.assertNotIn("third", need.stage.ask)
        self.assertIn("put back the ones you want", needs.status_lines(self.ctx, [flow])[0])

    def test_the_upkeep(self):
        self.assertIn(needs.put_back_stash, registry.hooks().upkeep)
        going = stash.around(self.ctx, self.spec())
        going.__enter__()
        with self.assertLogs("thinkerer", "WARNING"):
            needs.put_back_stash(self.ctx)
        self.assert_all_back()


class TakeBack(Base):
    def test_an_attachment_that_was_out_in_between(self):
        """E33: a rename back gives the same bytes, so Take it back finds what its action left."""
        path = self.folder / "attachments" / "a.secret"
        with journal.action(self.ctx, "attach", "Attach", [path]) as act:
            files.write_text(path, "mine attached")
        with stash.around(self.ctx, self.spec()):
            self.assertFalse(path.exists())
        journal.take_back(self.ctx, act.id)
        self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
