"""Acceptance tests of step 113 (G6 brief, recipe 1.6): the gates of an app, its tests and checks.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import re
import subprocess
import unittest

if not (support.CODE / "steps" / "113-report.md").exists():
    raise unittest.SkipTest("step 113 isn't built yet (no v2\\steps\\113-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import wsl  # noqa: E402
from thinkerer.flows import gates  # noqa: E402
from thinkerer.store import files, plans  # noqa: E402
from thinkerer.store import work as work_store  # noqa: E402

PLAN = """# Plan: Tuner

## Language
Python: a small tool that reads files.

## Build facts
- Test command: `python3 -m pytest -q`
- Checker: `python3 -m mypy --strict src`
- Start (page): `python3 -m app --port 8123` at http://127.0.0.1:8123/
- Packages: `flask` (the server), `pytest` (its tests)
- Internet: packages
- Reach: its own folder; no network
- Keys: none

## Promises
- P1: It loops a hard part.
- P2: It feels quick to use. (judged by the user)
"""
KEYLIKE = "AKIA" + "ABCDEFGHIJKLMNOP"            # in two halves, or the repository's own scan finds it


class Sandbox:
    """In place of `wsl.bash`: answers each script with the output and the exit code that `answer(script)` gives, behind
    the marker the script itself asks for."""

    def __init__(self, answer):
        self.answer, self.scripts = answer, []

    def __call__(self, script, cfg, **_kw):
        self.scripts.append(script)
        got = self.answer(script)
        if isinstance(got, Exception):
            raise got
        out, code = got
        marker = re.search(r"([0-9a-f]{16,})", script)
        return subprocess.CompletedProcess([], 0, f"{out}\n{marker[1]} {code}\n".encode() if marker else out.encode(), b"")


class Reading(unittest.TestCase):
    def test_the_facts_of_a_plan(self):
        """E60: what the gates run by is read from PLAN.md."""
        got = plans.facts(PLAN)
        self.assertEqual((got.language, got.test, got.checker), ("Python", "python3 -m pytest -q", "python3 -m mypy --strict src"))
        self.assertEqual([(s.form, s.command, s.at) for s in got.starts],
                         [("page", "python3 -m app --port 8123", "http://127.0.0.1:8123/")])
        self.assertEqual((got.packages, got.internet), (("flask", "pytest"), "packages"))
        self.assertEqual([(p.id, p.judged) for p in plans.promises(PLAN)], [("P1", False), ("P2", True)])
        self.assertEqual(plans.facts("# Plan\n").test, "")
        none = plans.facts(PLAN.replace("`python3 -m mypy --strict src`", "none: MATLAB has none"))
        self.assertEqual((none.checker, bool(none.checker_why)), ("", True))

    def test_how_many_tests_ran(self):
        """E60: the last summary of each runner; none at all is None."""
        for out, want in (
                ("..s.\n5 passed, 1 skipped, 2 failed in 0.12s", (5, 2, 1)),
                ("Ran 12 tests in 0.1s\n\nOK (skipped=1)", (11, 0, 1)),
                ("Ran 12 tests in 0.1s\n\nFAILED (failures=2, errors=1, skipped=1)", (8, 3, 1)),
                ("# tests 4\n# pass 3\n# fail 0\n# skipped 1", (3, 0, 1)),
                ("test result: ok. 5 passed; 0 failed; 1 ignored; 0 measured\ntest result: ok. 2 passed; 0 failed; 0 ignored", (7, 0, 1)),
                ("tests: 12 passed, 0 failed, 1 skipped", (12, 0, 1)),
                ("\x1b[32m3 passed\x1b[0m in 1s", (3, 0, 0))):
            got = gates.counts(out)
            self.assertIsNotNone(got, out)
            self.assertEqual((got.passed, got.failed, got.skipped), want, out)
        self.assertIsNone(gates.counts("all good"))


class Judging(unittest.TestCase):
    def test_a_green_run_only_when_the_program_counted_it(self):
        """E60: exit code, a count, none failed, and never fewer passed than before (less the ones the brief removes)."""
        ran = gates.Ran(0, "5 passed in 0.1s")
        self.assertEqual(gates.tests(ran, None)[0].state, "passed")
        self.assertEqual(gates.tests(ran, None)[1], 5)
        self.assertEqual(gates.tests(ran, 5)[0].state, "passed")
        self.assertEqual(gates.tests(ran, 6)[0].state, "failed")
        self.assertEqual(gates.tests(ran, 6, removed=1)[0].state, "passed")
        for bad in (gates.Ran(1, "5 passed"), gates.Ran(0, "4 passed, 1 failed"), gates.Ran(0, "done"), gates.Ran(0, "0 passed")):
            self.assertEqual(gates.tests(bad, None)[0].state, "failed", bad)
        self.assertEqual(gates.tests(gates.Ran(None, "", "Ubuntu didn't answer"), None)[0].state, "broken")

    def test_the_checker(self):
        """E60: 0 passes, anything else fails; one that isn't installed is the environment's; none is noted, not passed."""
        facts = plans.facts(PLAN)
        self.assertEqual(gates.checker(facts, gates.Ran(0, "")).state, "passed")
        self.assertEqual(gates.checker(facts, gates.Ran(1, "error")).state, "failed")
        self.assertEqual(gates.checker(facts, gates.Ran(127, "not found")).state, "broken")
        none = plans.facts(PLAN.replace("`python3 -m mypy --strict src`", "none: MATLAB has none"))
        self.assertEqual(gates.checker(none, None).state, "noted")


class Running(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.ctx.config.setdefault("privacy", {})["names"] = ["Ayla Testname"]
        self.folder = self.root / "projects" / "tuner" / "work" / "a-tuner"
        self.code = self.folder / "app"
        self.code.mkdir(parents=True)
        files.write_json(self.root / "projects" / "tuner" / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here"})
        files.write_text(self.folder / "PLAN.md", PLAN)
        for args in (("init", "-q"), ("commit", "-q", "--allow-empty", "-m", "base")):
            support.git("-c", "user.name=t", "-c", "user.email=t@local", *args, cwd=self.code)
        self.base = support.git("rev-parse", "HEAD", cwd=self.code).stdout.strip()
        files.write_json(self.folder / "item.json", {"id": "a-tuner", "app": "tuner", "kind": "app", "baseline": self.base})

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def put(self, name, text):
        path = self.code / name
        path.parent.mkdir(parents=True, exist_ok=True)
        files.write_text(path, text)

    def test_the_box_holds_only_the_code_folder(self):
        """Safety: no network, nothing of the PC but the code folder; a command's quotes don't break out of it."""
        script = gates.box(self.code, "echo 'a \"b\" $HOME' ; ls", seconds=60)
        for want in ("bwrap", "--unshare-all", "--die-with-parent"):
            self.assertIn(want, script)
        self.assertNotIn("--share-net", script)
        mine = wsl.to_linux(self.code)
        for path in re.findall(r"/mnt/[^\s'\"]+", script):
            self.assertTrue(path.startswith(mine), path)

    def test_the_exit_code_cant_be_forged(self):
        """The command's own code is read behind a mark made for this run; without it the run never happened."""
        got = gates.run({}, self.code, "x", bash=Sandbox(lambda s: ("0123456789abcdef0123456789abcdef 0", 3)))
        self.assertEqual(got.code, 3)
        lost = gates.run({}, self.code, "x", bash=lambda *a, **k: subprocess.CompletedProcess([], 0, b"5 passed\n", b""))
        self.assertIsNone(lost.code)
        gone = gates.run({}, self.code, "x", bash=Sandbox(lambda s: subprocess.TimeoutExpired("wsl", 1)))
        self.assertEqual((gone.code, bool(gone.why)), (None, True))

    def test_a_silenced_line_needs_its_reason(self):
        """E60: a skip or a silenced check in what was added since fails, naming the file and the line."""
        self.put("ok.py", "import x  # type: ignore[import-untyped]  # it has no types\n")
        self.assertEqual(gates.silenced(self.code, self.base).state, "passed")
        for name, line in (("a.py", "import x  # type: ignore"), ("b.ts", "// @ts-ignore"), ("c.py", "@pytest.mark.skip"),
                           ("d.ts", "it.skip('x', () => {})"), ("e.rs", "#[ignore]")):
            self.put(name, f"\n{line}\n")
            got = gates.silenced(self.code, self.base)
            self.assertEqual(got.state, "failed", line)
            self.assertIn(name, got.why + got.out)
            (self.code / name).unlink()

    def test_the_privacy_gate(self):
        """E60, E64: a name, a user folder, an address or a key fails, and is never repeated; without names it fails too."""
        self.put("ok.py", 'KEY = "your-key-here-please"\n')
        self.assertEqual(gates.privacy(self.ctx, self.code, self.base).state, "passed")
        home = "C:" + "\\Users\\" + "someone\\x"
        for line in (f'KEY = "{KEYLIKE}"', "# by ayla testname", f"p = r'{home}'", "a = 'who@" + "example.org'"):
            self.put("bad.py", line + "\n")
            got = gates.privacy(self.ctx, self.code, self.base)
            self.assertEqual(got.state, "failed", line)
            self.assertNotIn(KEYLIKE, got.why + got.out)
        (self.code / "bad.py").unlink()
        with support.mock.patch.object(gates, "names", return_value=[]):
            self.assertEqual(gates.privacy(self.ctx, self.code, self.base).state, "failed")

    def test_all_of_them(self):
        """RECIPE 5.2: the program runs them; the count goes on to the next step; a broken sandbox isn't the app's fault."""
        good = Sandbox(lambda s: ("5 passed in 0.1s", 0))
        got = gates.run_all(self.ctx, self.work(), before=5, bash=good)
        self.assertTrue(got.ok, got)
        self.assertEqual((got.passed, got.broken), (5, ""))
        self.assertFalse(gates.run_all(self.ctx, self.work(), before=6, bash=good).ok)
        lost = gates.run_all(self.ctx, self.work(), before=5, bash=Sandbox(lambda s: OSError("no Ubuntu")))
        self.assertTrue(lost.broken)
        self.assertFalse(lost.ok)


if __name__ == "__main__":
    unittest.main()
