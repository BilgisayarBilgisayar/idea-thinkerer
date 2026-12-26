"""The two gates of RECIPE 21.3, tried on made-up mistakes: a file the journal follows is written only under its lock
(`journal_gate.py`), and everything Needs you or a notification shows says whether it is private."""
import support  # noqa: F401

import ast
import threading
import unittest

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
        space = {"files": files, "path": self.shelf, "ctx": self.ctx, "shelf": shelf}
        exec(compile(source, str(FLOWS / "flows" / "made_up.py"), "exec"), space)       # noqa: S102
        return space[name]

    def test_a_write_without_the_lock_fails_the_test(self):
        for write in ("files.write_text(path, 'x')", "files.write_json(path, 1)", "files.append_line(path, 'x')",
                      "files.unlink(path)", "files.rename(path, path.with_name('b.md'))", "shelf.add(ctx, ['x'], 'Claude')"):
            settle = self.program("settle", f"def settle():\n    {write}\n")
            result = run_one(settle)
            self.assertEqual(len(result.failures), 1, write)
            self.assertIn("written without its lock by", result.failures[0][1], write)
            self.assertIn("flows.made_up.settle", result.failures[0][1], write)

    def test_an_error_the_program_catches_fails_it_too(self):
        settle = self.program("settle", "def settle():\n    try:\n        files.write_text(path, 'x')\n    except Exception:\n        pass\n")
        self.assertEqual(len(run_one(settle).failures), 1)

    def test_under_the_lock_it_passes(self):
        settle = self.program("settle", "def settle():\n    with ctx.lock('journal'):\n        files.write_text(path, 'x')\n")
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
        found = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            called = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ""
            if called not in kinds:
                continue
            said = next((k.value for k in node.keywords if k.arg == "private"), None)
            key = node.args[0].value if node.args and isinstance(node.args[0], ast.Constant) else None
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


if __name__ == "__main__":
    unittest.main()
