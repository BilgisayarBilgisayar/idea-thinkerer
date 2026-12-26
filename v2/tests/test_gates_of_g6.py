"""The two gates of RECIPE 21.3, tried on made-up mistakes: a file the journal follows is written only under its lock
(`journal_gate.py`), and everything Needs you or a notification shows says whether it is private."""
import support  # noqa: F401

import ast
import shutil
import threading
import unittest
from unittest import mock

import journal_gate
from thinkerer.context import Context
from thinkerer.flows import shelf
from thinkerer.store import files, journal

FLOWS = support.CODE / "thinkerer"
# (module, key of the thing or "" for all of them) that say `private=False` -> why that is so
NEVER_PRIVATE = {
    ("flows/needs.py", ""): "its words are the program's own, and NOTICES stands in a notification for those that aren't",
    ("flows/proposal.py", "inbox-links"): "the program's own words about its own file",
}


def context(root):
    (root / "ideas").mkdir()
    (root / "state").mkdir()
    return Context(data=root, code=support.CODE, config={}, settings={}, projects={}, clock=support.fixed_clock())


def run_one(body):
    """The result of a test whose body is `body`, with the gate as every test has it."""
    class One(unittest.TestCase):
        def test_it(self):
            body()

    result = unittest.TestResult()
    seen = list(journal_gate._seen)
    One("test_it").run(result)
    journal_gate._seen[:] = seen                # this test's own list goes on
    return result


class TheJournalsLock(unittest.TestCase):
    def setUp(self):
        root = support.temp_root()
        self.ctx = context(root.__enter__())
        self.addCleanup(root.__exit__, None, None, None)
        self.shelf = self.ctx.ideas / "shelf.md"

    def program(self, name, source):
        """A function of a made-up module of the program."""
        space = {"files": files, "path": self.shelf, "ctx": self.ctx, "shelf": shelf, "shutil": shutil}
        exec(compile(source, str(FLOWS / "flows" / "made_up.py"), "exec"), space)       # noqa: S102
        return space[name]

    def test_a_write_without_the_lock_fails_the_test(self):
        for write in ("files.write_text(path, 'x')", "files.write_json(path, 1)", "files.append_line(path, 'x')",
                      "files.unlink(path)", "files.rename(path, path.with_name('b.md'))", "shelf.add(ctx, ['x'], 'Claude')",
                      "files.write_bytes(path=path, data=b'x')", "shutil.copy2(files.__file__, path)",
                      "shutil.rmtree(ctx.ideas / 'attachments' / 'x', ignore_errors=True)"):
            settle = self.program("settle", f"def settle():\n    {write}\n")
            result = run_one(settle)
            self.assertEqual(len(result.failures), 1, write)
            self.assertIn("written without its lock by", result.failures[0][1], write)
            self.assertIn("flows.made_up.settle", result.failures[0][1], write)

    def test_an_error_the_program_catches_fails_it_too(self):
        settle = self.program("settle", "def settle():\n    try:\n        files.write_text(path, 'x')\n    except Exception:\n        pass\n")
        self.assertEqual(len(run_one(settle).failures), 1)

    def test_under_the_lock_it_passes(self):
        settle = self.program("settle", "def settle():\n    with ctx.lock('journal'):\n        files.write_text(path, 'x')\n"
                                        "        files.write_bytes(path=path, data=b'x')\n")
        self.assertTrue(run_one(settle).wasSuccessful())
        write = self.program("write", "def write():\n    files.write_text(path, 'x')\n")

        def act():
            with journal.action(self.ctx, "take-off", "x", [self.shelf]):
                write()
        self.assertTrue(run_one(act).wasSuccessful())

    def test_the_lock_of_another_thread_or_folder_is_not_ours(self):
        write = self.program("write", "def write():\n    files.write_text(path, 'x')\n")

        def in_another_thread():
            with self.ctx.lock("journal"):
                thread = threading.Thread(target=self._quiet, args=(write,))
                thread.start()
                thread.join()
        self.assertEqual(len(run_one(in_another_thread).failures), 1)

    @staticmethod
    def _quiet(write):
        try:
            write()
        except AssertionError:
            pass

    def test_a_mock_around_it_hides_nothing(self):
        write = self.program("write", "def write():\n    files.write_bytes(path, b'x')\n")

        def wrapped():
            with mock.patch.object(files, "write_bytes", wraps=files.write_bytes):
                write()
        self.assertEqual(len(run_one(wrapped).failures), 1)

    def test_switched_off_in_one_thread_it_goes_on_in_the_others(self):
        write = self.program("write", "def write():\n    files.write_text(path, 'x')\n")

        def beside():
            with journal_gate.not_watched():
                write()
                thread = threading.Thread(target=self._quiet, args=(write,))
                thread.start()
                thread.join()
        self.assertEqual(len(run_one(beside).failures), 1)

    def test_the_files_of_a_build_need_no_lock(self):
        """No action names them, and a run writes them all the time; the work's own files need it."""
        folder = self.ctx.data / "projects" / "tuner" / "work" / "a-tuner"
        for name, fails in (("app/dist/x.js", 0), ("repo/a.py", 0), (".build-env/env.sh", 0), (".trial/code/a.py", 0), (".check/diff.txt", 0),
                            (".tries/03-try1.patch", 0), ("item.json", 1), ("steps/acceptance/a.py", 1), ("apples.md", 1)):
            write = self.program("write", f"def write():\n    files.write_text(ctx.data / 'projects/tuner/work/a-tuner/{name}', 'x')\n")
            self.assertEqual(len(run_one(write).failures), fails, folder / name)

    def test_what_a_test_writes_itself_counts_for_nothing(self):
        self.assertTrue(run_one(lambda: files.write_text(self.shelf, "x")).wasSuccessful())
        self.assertTrue(run_one(lambda: shelf.add(self.ctx, ["x"], "Claude")).wasSuccessful())     # its caller holds it

    def test_other_files_need_no_lock(self):
        write = self.program("write", "def write():\n    files.write_text(ctx.state / 'runs.json', '[]')\n")
        self.assertTrue(run_one(write).wasSuccessful())

    def test_an_action_may_name_only_what_the_gate_knows(self):
        act = self.program("act", "def act(journal):\n    with journal.action(ctx, 'x', 'x', ['state/new.json']):\n        pass\n")
        self.assertIn("state/new.json", run_one(lambda: act(journal)).failures[0][1])


class SaysIfPrivate(unittest.TestCase):
    """What a flow shows names `private=`: asked of the names in it, or a reason above why it never is."""

    def problems(self, tree, name, kinds):
        """Only a flow makes a `Thing`, so a class of the same name elsewhere is none; a `Stage` is `registry.make`'s to make."""
        found = []
        if not name.startswith("flows/"):
            return found
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            called = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ""
            if called == "Stage" and name not in ("flows/registry.py", "flows/needs.py"):
                found.append(f"{name}:{node.lineno} Stage is made by registry.make, which says whether it is private")
            if called not in kinds:
                continue
            said = next((k.value for k in node.keywords if k.arg == "private"), None)
            first = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "key"), None)
            key = first.value if isinstance(first, ast.Constant) else None
            if said is None:
                found.append(f"{name}:{node.lineno} {called} doesn't say whether it is private")
            elif isinstance(said, ast.Constant) and said.value is not True and not {(name, ""), (name, key)} & set(NEVER_PRIVATE):
                found.append(f"{name}:{node.lineno} {called} says private={said.value} without a reason in NEVER_PRIVATE")
        return found

    def kinds(self, trees):
        """`Thing` and every class made from it, over any number of steps."""
        kinds = {"Thing"}
        while True:
            more = {node.name for tree in trees for node in ast.walk(tree) if isinstance(node, ast.ClassDef)
                    and any((b.id if isinstance(b, ast.Name) else getattr(b, "attr", "")) in kinds for b in node.bases)}
            if more <= kinds:
                return kinds
            kinds |= more

    def test_every_flow(self):
        trees = {p.relative_to(FLOWS).as_posix(): ast.parse(p.read_text(encoding="utf-8")) for p in sorted(FLOWS.rglob("*.py"))}
        kinds = self.kinds(trees.values())
        self.assertGreaterEqual(len(kinds), 4)
        self.assertEqual([line for name, tree in trees.items() for line in self.problems(tree, name, kinds)], [])

    def test_it_finds_one_that_is_left_out(self):
        source = ("class A(registry.Thing): pass\nclass B(A): pass\nB('k', 't')\nregistry.Thing('k', 't', private=False)\n"
                  "B('k', 't', private=private(t))\nB('k', 't', private=True)\n")
        tree = ast.parse(source)
        self.assertEqual(self.problems(tree, "flows/x.py", self.kinds([tree])),
                         ["flows/x.py:3 B doesn't say whether it is private",
                          "flows/x.py:4 Thing says private=False without a reason in NEVER_PRIVATE"])
        self.assertEqual(self.problems(tree, "store/x.py", self.kinds([tree])), [])
        tree = ast.parse("Stage('a', 'user')\nThing(key='inbox-links', title='t', private=False)\n")
        self.assertEqual(self.problems(tree, "flows/proposal.py", {"Thing"}),
                         ["flows/proposal.py:1 Stage is made by registry.make, which says whether it is private"])


if __name__ == "__main__":
    unittest.main()
