"""Finished work as one commit (SPEC.md 5.9): made through a temporary index, never touching the
repo's working files, index or current branch, and with no ref pointing to it until projectwork
brings it in. Throwaway repos only."""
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


class CommitTests(unittest.TestCase):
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
        write(self.work / "a.txt", b"one\ntwo\n")                    # the work, in the lab copy
        (self.work / "b.txt").unlink()
        write(self.work / "src" / "d.py", b"y = 2\n")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "step")
        write(self.repo / "a.txt", b"an unsaved edit\n")             # the repo's own state, meanwhile
        write(self.repo / "src" / "c.py", b"x = 10\n")
        git(self.repo, "add", "src/c.py")                            # staged, not committed

    def tearDown(self):
        subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", str(self.tmp)], capture_output=True)

    def test_the_commit_holds_the_work_and_nothing_else_moves(self):
        status, refs = git(self.repo, "status", "--porcelain"), git(self.repo, "for-each-ref")
        commit = branches.make_commit(self.repo, self.base, self.work, self.since, "Requests: the engine")
        self.assertEqual(git(self.repo, "rev-parse", f"{commit}^"), self.base)
        self.assertEqual(git(self.repo, "show", f"{commit}:a.txt"), "one\ntwo")
        self.assertEqual(git(self.repo, "show", f"{commit}:src/d.py"), "y = 2")
        self.assertEqual(git(self.repo, "show", f"{commit}:src/c.py"), "x = 1")       # from the base, not the index
        self.assertNotIn("b.txt", git(self.repo, "ls-tree", "-r", "--name-only", commit))
        self.assertEqual(git(self.repo, "status", "--porcelain"), status)             # working files and index
        self.assertEqual(git(self.repo, "for-each-ref"), refs)                        # no branch, no ref
        self.assertEqual((self.repo / "a.txt").read_bytes(), b"an unsaved edit\n")
        self.assertEqual(git(self.repo, "log", "-1", "--format=%an", commit), "idea thinkerer")

    def test_line_endings_follow_the_repo(self):
        git(self.repo, "config", "core.autocrlf", "true")             # Windows style: LF in the repo
        write(self.work / "src" / "d.py", b"y = 2\r\nz = 3\r\n")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "crlf")
        commit = branches.make_commit(self.repo, self.base, self.work, self.since, "work")
        blob = subprocess.run(["git", "cat-file", "blob", f"{commit}:src/d.py"], cwd=self.repo,
                              capture_output=True).stdout
        self.assertEqual(blob, b"y = 2\nz = 3\n")

    def test_nothing_changed(self):
        with self.assertRaisesRegex(branches.BranchError, "changed no file"):
            branches.make_commit(self.repo, self.base, self.work, git(self.work, "rev-parse", "HEAD"), "w")


if __name__ == "__main__":
    unittest.main()
