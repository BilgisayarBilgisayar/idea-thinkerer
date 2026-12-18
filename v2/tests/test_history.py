"""v2's own commits: store\\history.py (G2 brief, step 12). Every repository is a temporary one."""
import support  # noqa: F401

import ast
import logging
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from thinkerer.context import Context
from thinkerer.store import history

GIT = shutil.which("git") is not None
NEUTRAL = ["-c", "user.name=test", "-c", "user.email=test@localhost", "-c", "commit.gpgsign=false",
           "-c", "core.hooksPath=NUL"]


def g(cwd: Path, *args: str) -> str:
    out = subprocess.run(["git", *NEUTRAL, *args], cwd=cwd, capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=60)
    assert out.returncode == 0, out.stderr
    return out.stdout


class Logs(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(record.getMessage())


@unittest.skipUnless(GIT, "git isn't installed")
class Base(unittest.TestCase):
    def setUp(self) -> None:
        cm = support.temp_root()
        self.base = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        data = self.base / "data"
        (data / "state").mkdir(parents=True)
        log = logging.getLogger(f"history-test-{id(self)}")
        log.propagate = False
        self.logs = Logs()
        log.addHandler(self.logs)
        self.ctx = Context(data=data, code=self.base / "code" / "v2", config={}, settings={}, projects={},
                           clock=support.fixed_clock(), log=log)
        self.repo = self.ctx.ideas
        self.repo.mkdir()
        g(self.repo, "init", "-q")
        (self.repo / "keep.md").write_text("one\n", encoding="utf-8")
        (self.repo / "gone.md").write_text("bye\n", encoding="utf-8")
        g(self.repo, "add", "-A")
        g(self.repo, "commit", "-q", "-m", "first")

    def count(self) -> int:
        return int(g(self.repo, "rev-list", "--count", "HEAD").strip())


class CommitTests(Base):
    def test_one_action_makes_one_commit_with_only_its_changes(self):
        """E34, Z34: two files written and one deleted give one commit named by its message."""
        before = self.count()
        (self.repo / "new.md").write_text("a\n", encoding="utf-8")
        (self.repo / "keep.md").write_text("two\n", encoding="utf-8")
        (self.repo / "gone.md").unlink()
        (self.repo / "other.md").write_text("not mine\n", encoding="utf-8")
        h = history.commit(self.ctx, "ideas", "Approved: a thing",
                           [self.repo / "new.md", self.repo / "keep.md", self.repo / "gone.md"])
        self.assertEqual(self.count(), before + 1)
        self.assertEqual(h, g(self.repo, "rev-parse", "HEAD").strip())
        self.assertEqual(g(self.repo, "log", "-1", "--format=%s"). strip(), "Approved: a thing")
        self.assertEqual(g(self.repo, "log", "-1", "--format=%an <%ae>").strip(),
                         "idea-thinkerer <idea-thinkerer@localhost>")
        changes = sorted(g(self.repo, "show", "--name-status", "--format=", "HEAD").split("\n"))
        self.assertEqual([c for c in changes if c], ["A\tnew.md", "D\tgone.md", "M\tkeep.md"])
        self.assertIn("other.md", g(self.repo, "status", "--porcelain"))
        again = history.commit(self.ctx, "ideas", "Again", [self.repo / "new.md", self.repo / "keep.md"])
        self.assertIsNone(again)
        self.assertEqual(self.count(), before + 1)

    def test_relative_paths_and_the_projects_repository_work(self):
        """E34: a path relative to the repository is accepted; both repositories can be committed in."""
        (self.repo / "sub").mkdir()
        (self.repo / "sub" / "a.md").write_text("x", encoding="utf-8")
        self.assertIsNotNone(history.commit(self.ctx, "ideas", "Rel", ["sub"]))
        self.assertIn("sub/a.md", g(self.repo, "show", "--name-only", "--format=", "HEAD"))
        proj = self.ctx.projects_dir
        proj.mkdir()
        g(proj, "init", "-q")
        (proj / "p.md").write_text("x", encoding="utf-8")
        self.assertIsNotNone(history.commit(self.ctx, "projects", "First of all", [proj / "p.md"]))
        self.assertEqual(g(proj, "log", "-1", "--format=%s").strip(), "First of all")

    def test_a_file_named_like_a_pattern_is_taken_literally(self):
        """E34: a name with * or [ is one file, not a pattern."""
        (self.repo / "a[1].md").write_text("x", encoding="utf-8")
        (self.repo / "b.md").write_text("x", encoding="utf-8")
        history.commit(self.ctx, "ideas", "Literal", [self.repo / "a[1].md"])
        self.assertEqual(g(self.repo, "show", "--name-only", "--format=", "HEAD").split(), ["a[1].md"])

    def test_the_first_commit_of_an_empty_repository(self):
        """E34: a repository with no commit yet gets its first one."""
        empty = self.ctx.projects_dir
        empty.mkdir()
        g(empty, "init", "-q")
        (empty / "x.md").write_text("x", encoding="utf-8")
        self.assertIsNotNone(history.commit(self.ctx, "projects", "Start", [empty / "x.md"]))

    def test_an_index_lock_returns_none_logs_and_keeps_the_files(self):
        """E34, Z34: a git failure never stops the action."""
        (self.repo / "new.md").write_text("a\n", encoding="utf-8")
        (self.repo / ".git" / "index.lock").write_text("", encoding="utf-8")
        before = self.count()
        self.assertIsNone(history.commit(self.ctx, "ideas", "Blocked", [self.repo / "new.md"]))
        self.assertEqual(self.count(), before)
        self.assertEqual((self.repo / "new.md").read_text(encoding="utf-8"), "a\n")
        self.assertTrue(self.logs.lines)
        (self.repo / ".git" / "index.lock").unlink()
        self.assertIsNotNone(history.commit(self.ctx, "ideas", "Free", [self.repo / "new.md"]))

    def test_a_folder_that_is_not_a_repository_returns_none(self):
        """E34: no repository, no commit, no error; and no commit into one further up."""
        shutil.rmtree(self.repo / ".git", onerror=lambda f, p, e: (Path(p).chmod(0o700), f(p)))
        (self.repo / "new.md").write_text("a", encoding="utf-8")
        self.assertIsNone(history.commit(self.ctx, "ideas", "No repo", [self.repo / "new.md"]))
        self.assertTrue(self.logs.lines)
        self.assertIsNone(history.commit(self.ctx, "projects", "Missing folder", [self.ctx.projects_dir / "x"]))

    def test_git_missing_returns_none(self):
        """E34: no git program is a logged failure, not an exception."""
        (self.repo / "new.md").write_text("a", encoding="utf-8")
        old = history.GIT_CFG
        original = subprocess.run
        def boom(*a, **k):
            raise FileNotFoundError("git")
        subprocess.run = boom  # type: ignore[assignment]
        try:
            self.assertIsNone(history.commit(self.ctx, "ideas", "x", [self.repo / "new.md"]))
        finally:
            subprocess.run = original
        self.assertEqual(history.GIT_CFG, old)
        self.assertTrue(self.logs.lines)

    def test_ignored_outside_git_and_missing_paths_are_dropped(self):
        """E34: only usable paths are staged; the rest are warned about, never an error."""
        (self.repo / ".gitignore").write_text("*.tmp\n", encoding="utf-8")
        g(self.repo, "add", ".gitignore")
        g(self.repo, "commit", "-q", "-m", "ignore")
        (self.repo / "x.tmp").write_text("t", encoding="utf-8")
        (self.repo / "real.md").write_text("r", encoding="utf-8")
        outside = self.base / "elsewhere.md"
        outside.write_text("o", encoding="utf-8")
        sneaky = self.repo / ".." / "elsewhere.md"
        h = history.commit(self.ctx, "ideas", "Mixed", [
            self.repo / "x.tmp", outside, sneaky, self.repo / ".git" / "config", self.repo / "nothing.md",
            self.repo, self.repo / "real.md"])
        self.assertIsNotNone(h, self.logs.lines)
        self.assertEqual(g(self.repo, "show", "--name-only", "--format=", "HEAD").split(), ["real.md"])
        self.assertGreaterEqual(len(self.logs.lines), 6)
        self.assertIsNone(history.commit(self.ctx, "ideas", "Only bad", [outside, self.repo / "x.tmp"]))
        self.assertIsNone(history.commit(self.ctx, "ideas", "None", []))

    def test_a_sibling_folder_with_the_same_prefix_is_outside(self):
        """E34: whole path parts, so ideas-old is not inside ideas."""
        old = self.base / "data" / "ideas-old"
        old.mkdir()
        (old / "a.md").write_text("a", encoding="utf-8")
        self.assertIsNone(history.commit(self.ctx, "ideas", "x", [old / "a.md"]))
        self.assertIsNone(history.repo_of(self.ctx, old / "a.md"))

    def test_a_bad_repository_name_raises(self):
        """E34: only ideas and projects are repositories of the app's own."""
        for bad in ("lab", "", "..", "Ideas "):
            with self.assertRaises(ValueError):
                history.commit(self.ctx, bad, "x", [])

    def test_the_message_becomes_one_short_line(self):
        """E34: control characters go, the length is cut at 200, an empty one is "Update"."""
        (self.repo / "a.md").write_text("a", encoding="utf-8")
        history.commit(self.ctx, "ideas", "Line one\nline two\r\n\x00\ttab\x1b!", [self.repo / "a.md"])
        self.assertEqual(g(self.repo, "log", "-1", "--format=%B").strip(), "Line one line two tab !")
        (self.repo / "b.md").write_text("b", encoding="utf-8")
        history.commit(self.ctx, "ideas", "x" * 500, [self.repo / "b.md"])
        self.assertEqual(len(g(self.repo, "log", "-1", "--format=%s").strip()), 200)
        (self.repo / "c.md").write_text("c", encoding="utf-8")
        history.commit(self.ctx, "ideas", " \n\x00 ", [self.repo / "c.md"])
        self.assertEqual(g(self.repo, "log", "-1", "--format=%s").strip(), "Update")

    def test_two_threads_commit_their_own_files_one_each(self):
        """E34: the per-repository lock makes concurrent actions whole commits, with the real clock."""
        import threading
        ctx = Context(data=self.ctx.data, code=self.ctx.code, config={}, settings={}, projects={}, log=self.ctx.log)
        before = self.count()
        results: list[str | None] = []

        def act(name: str) -> None:
            for i in range(3):
                p = self.repo / f"{name}{i}.md"
                p.write_text(name, encoding="utf-8")
                results.append(history.commit(ctx, "ideas", f"{name} {i}", [p]))

        threads = [threading.Thread(target=act, args=(n,)) for n in ("a", "b")]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertTrue(all(results), self.logs.lines)
        self.assertEqual(self.count(), before + 6)
        self.assertEqual(g(self.repo, "status", "--porcelain").strip(), "")


class RepoOfTests(unittest.TestCase):
    def test_repo_of_names_the_folder_by_whole_parts(self):
        """E34: ideas, projects or None; case is ignored on Windows, and a deleted file still counts."""
        with support.temp_root() as base:
            ctx = Context(data=base / "data", code=base / "v2", config={}, settings={}, projects={})
            self.assertEqual(history.repo_of(ctx, ctx.ideas / "inbox.json"), "ideas")
            self.assertEqual(history.repo_of(ctx, ctx.projects_dir / "a" / "MAP.md"), "projects")
            self.assertEqual(history.repo_of(ctx, str(ctx.projects_dir)), "projects")
            self.assertIsNone(history.repo_of(ctx, ctx.data / "ideas-old" / "x"))
            self.assertIsNone(history.repo_of(ctx, ctx.state / "x.json"))
            self.assertIsNone(history.repo_of(ctx, ctx.ideas / ".." / "state" / "x"))


class NoRewriteTests(unittest.TestCase):
    def test_the_module_never_names_a_command_that_rewrites_or_sends(self):
        """E34: an ast scan of its string constants (not docstrings) for push, amend, rebase, reset, gc, prune."""
        path = Path(history.__file__)
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docs = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body:
                first = node.body[0]
                if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                    docs.add(id(first.value))
        words = re.compile(r"\b(push|amend|rebase|reset|gc|prune)\b", re.I)
        found = [n.value for n in ast.walk(tree)
                 if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs
                 and words.search(n.value)]
        self.assertEqual(found, [])
        self.assertTrue(any(isinstance(n, ast.Constant) and n.value == "commit" for n in ast.walk(tree)))


if __name__ == "__main__":
    unittest.main()
