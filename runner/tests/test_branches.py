"""Branches in your projects (SPEC.md 5.8, part 5): made through a temporary index, never touching your
working files, index or current branch; seen as taken once merged; deleted on Discard. Throwaway
repos only."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import branches                                                # noqa: E402

ID = ["-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=NUL"]


def git(cwd, *args):
    return subprocess.run(["git", *ID, *args], cwd=cwd, capture_output=True, check=True).stdout.decode().strip()


def write(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


class BranchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="branchtest-"))
        self.repo, self.work = self.tmp / "project", self.tmp / "copy"
        for root in (self.repo, self.work):
            root.mkdir()
            git(root, "init", "-q", "-b", "main")
            git(root, "config", "core.autocrlf", "false")
            write(root / "a.txt", b"one\n")
            write(root / "b.txt", b"gone soon\n")
            write(root / "src" / "c.py", b"x = 1\n")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "start")
        self.base, self.since = git(self.repo, "rev-parse", "HEAD"), git(self.work, "rev-parse", "HEAD")
        write(self.work / "a.txt", b"one\ntwo\n")                    # the work, in the copy
        (self.work / "b.txt").unlink()
        write(self.work / "src" / "d.py", b"y = 2\n")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "step")
        write(self.repo / "a.txt", b"my own unsaved edit\n")         # you, meanwhile
        write(self.repo / "src" / "c.py", b"x = 10\n")
        git(self.repo, "add", "src/c.py")                            # staged, not committed

    def tearDown(self):
        subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", str(self.tmp)], capture_output=True)

    def test_the_branch_holds_the_work_and_nothing_of_yours_moves(self):
        status = git(self.repo, "status", "--porcelain")
        name = branches.free_name(self.repo, "Download engine")
        self.assertEqual(name, "thinkerer/download-engine")
        commit = branches.make_branch(self.repo, self.base, self.work, self.since, name, "Requests: the engine")
        self.assertEqual(git(self.repo, "rev-parse", name), commit)
        self.assertEqual(git(self.repo, "rev-parse", f"{name}^"), self.base)
        self.assertEqual(git(self.repo, "show", f"{name}:a.txt"), "one\ntwo")
        self.assertEqual(git(self.repo, "show", f"{name}:src/d.py"), "y = 2")
        self.assertEqual(git(self.repo, "show", f"{name}:src/c.py"), "x = 1")       # from the base, not your index
        self.assertNotIn("b.txt", git(self.repo, "ls-tree", "-r", "--name-only", name))
        self.assertEqual(git(self.repo, "status", "--porcelain"), status)           # your files and index
        self.assertEqual((self.repo / "a.txt").read_bytes(), b"my own unsaved edit\n")
        self.assertEqual(git(self.repo, "symbolic-ref", "HEAD"), "refs/heads/main")
        self.assertEqual(git(self.repo, "log", "-1", "--format=%an", name), "idea thinkerer")
        self.assertEqual(branches.free_name(self.repo, "download engine"), "thinkerer/download-engine-2")
        with self.assertRaises(branches.BranchError):                               # never over an existing one
            branches.make_branch(self.repo, self.base, self.work, self.since, name, "again")

    def test_taken_once_merged_and_discard(self):
        name = branches.free_name(self.repo, "lib")
        commit = branches.make_branch(self.repo, self.base, self.work, self.since, name, "work")
        self.assertEqual(branches.state(self.repo, name, commit), "open")
        git(self.repo, "checkout", "-q", "-f", name)                  # you look at it (your edits aside)
        self.assertIn("checked out", branches.delete(self.repo, name, commit))
        write(self.repo / "e.txt", b"yours\n")
        git(self.repo, "add", "e.txt")
        git(self.repo, "commit", "-q", "-m", "mine on it")
        git(self.repo, "checkout", "-q", "-f", "main")
        self.assertIn("commits of yours", branches.delete(self.repo, name, commit))
        git(self.repo, "merge", "-q", "--no-edit", name)
        self.assertEqual(branches.state(self.repo, name, commit), "taken")
        other = branches.make_branch(self.repo, self.base, self.work, self.since, "thinkerer/other", "again")
        self.assertEqual(branches.delete(self.repo, "thinkerer/other", other), "")
        self.assertFalse(branches.exists(self.repo, "thinkerer/other"))
        self.assertEqual(branches.state(self.repo, "thinkerer/other", other), "gone")

    def test_line_endings_follow_your_repo(self):
        git(self.repo, "config", "core.autocrlf", "true")             # Windows style: LF in the repo
        write(self.work / "src" / "d.py", b"y = 2\r\nz = 3\r\n")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "crlf")
        commit = branches.make_branch(self.repo, self.base, self.work, self.since, "thinkerer/crlf", "work")
        blob = subprocess.run(["git", "cat-file", "blob", f"{commit}:src/d.py"], cwd=self.repo,
                              capture_output=True).stdout
        self.assertEqual(blob, b"y = 2\nz = 3\n")

    def test_nothing_changed(self):
        with self.assertRaisesRegex(branches.BranchError, "changed no file"):
            branches.make_branch(self.repo, self.base, self.work, git(self.work, "rev-parse", "HEAD"), "thinkerer/x", "w")


if __name__ == "__main__":
    unittest.main()
