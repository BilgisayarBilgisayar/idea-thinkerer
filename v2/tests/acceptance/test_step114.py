"""Acceptance tests of step 114 (G6 brief, recipe 1.6): no covered file beside a terminal.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import os
import unittest

if not (support.CODE / "steps" / "114-report.md").exists():
    raise unittest.SkipTest("step 114 isn't built yet (no v2\\steps\\114-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import phases  # noqa: E402
from thinkerer.engine.phases import RunSpec  # noqa: E402
from thinkerer.flows import reads, registry, stash  # noqa: E402
from thinkerer.store import files  # noqa: E402

APP, WORK = "tuner", "a-tuner"
SECRET = "notes/private.txt"


class Stash(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.records = self.root / "projects" / APP
        self.folder = self.records / "work" / WORK
        self.code = self.folder / "app"
        (self.code / "notes").mkdir(parents=True)
        files.write_json(self.records / "app.json", {"name": APP, "title": "Tuner", "kind": "built_here"})
        files.write_json(self.records / "rules.json", {"rules": {"never_read": [SECRET]}, "history": []})
        files.write_json(self.folder / "item.json", {"id": WORK, "app": APP, "kind": "app"})
        files.write_text(self.code / "main.py", "print(1)\n")
        (self.code / SECRET).write_bytes(b"mine\r\n")

    def spec(self, **more):
        deny = reads.run_deny(self.ctx, APP, WORK, commands=True, folders=[self.folder])
        values = {"kind": "execute", "prompt": "x", "cwd": self.folder, "tools": ["Read", "Bash"], "model": "m",
                  "effort": None, "writable": [], "wrap_up_writable": [], "wrap_up_message": "", "deny": deny, "shell": True,
                  "meta": {"app": APP, "work": WORK, "player": "claude"}}
        return RunSpec(**{**values, **more})

    def there(self):
        return (self.code / SECRET).exists()

    def test_it_is_gone_while_the_run_goes_and_back_after(self):
        """S033: the file isn't in the folder while a run with commands goes; the same bytes are back, also when it raises."""
        with stash.around(self.ctx, self.spec()):
            self.assertFalse(self.there())
            self.assertTrue((self.code / "main.py").exists())
            kept = [p for p in (self.root / "state" / "stash").rglob("*") if p.is_file() and p.name != "list.json"]
            self.assertEqual(len(kept), 1)
        self.assertEqual((self.code / SECRET).read_bytes(), b"mine\r\n")
        with self.assertRaises(RuntimeError), stash.around(self.ctx, self.spec()):
            raise RuntimeError
        self.assertTrue(self.there())
        self.assertEqual(list((self.root / "state" / "stash").glob("*")), [])

    def test_a_run_without_commands_takes_nothing_out(self):
        """The `Read` rules hold such a run; nothing is moved for it."""
        with stash.around(self.ctx, self.spec(tools=["Read"], shell=False)):
            self.assertTrue(self.there())

    def test_after_a_crash_it_comes_back(self):
        """What a killed pass left out is put back by the next one, from the list that was written first."""
        going = stash.around(self.ctx, self.spec())
        going.__enter__()
        self.assertFalse(self.there())
        self.assertTrue(stash.put_back(self.ctx))
        self.assertEqual((self.code / SECRET).read_bytes(), b"mine\r\n")
        self.assertEqual(stash.put_back(self.ctx), [])

    def test_what_another_run_took_out_stays_out(self):
        """The reply lane has a process of its own: the pass doesn't put a file back into a folder where its run still works."""
        going = stash.around(self.ctx, self.spec())
        going.__enter__()
        path = next((self.root / "state" / "stash").rglob("list.json"))
        files.write_json(path, {**files.read_json(path, {}), "pid": os.getppid()})
        self.assertEqual(stash.put_back(self.ctx), [])
        self.assertFalse(self.there())
        files.write_json(path, {**files.read_json(path, {}), "pid": 0})
        self.assertTrue(stash.put_back(self.ctx))
        self.assertTrue(self.there())

    def test_a_new_file_with_its_name_is_never_written_over(self):
        """Both stay: the new one in its place, the user's in the stash, and Needs you says where."""
        with stash.around(self.ctx, self.spec()):
            (self.code / SECRET).write_bytes(b"new")
        self.assertEqual((self.code / SECRET).read_bytes(), b"new")
        left = stash.left_out(self.ctx)
        self.assertEqual([p.read_bytes() for p in left], [b"mine\r\n"])

    def test_one_that_git_keeps_refuses_the_run(self):
        """`git show` would show it: no run starts, nothing is moved, and it is no try (CantStart)."""
        for args in (("init", "-q"), ("add", "-A"), ("commit", "-q", "-m", "x")):
            support.git("-c", "user.name=t", "-c", "user.email=t@local", *args, cwd=self.code)
        with self.assertRaises(phases.CantStart) as said:
            stash.around(self.ctx, self.spec()).__enter__()
        self.assertIn(APP, str(said.exception))
        self.assertNotIn("private", str(said.exception))
        self.assertTrue(self.there())

    def test_it_stands_around_every_run(self):
        """The pass gets it from the registry, before the emulator."""
        names = [getattr(fn, "__name__", "") for fn in registry.hooks([]).around]
        self.assertLess(names.index("around"), names.index("emulator_for"))


if __name__ == "__main__":
    unittest.main()
