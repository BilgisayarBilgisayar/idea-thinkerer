"""Finished work on a project, as one commit in the app's copy of it (SPEC.md 5.9; PRODUCT.md 11).

A request, or an idea about a project, is built in a copy in lab\\ (lab.setup_item, made from one
commit of the app's copy). When it is done, the runner turns what changed there into one commit on
top of that same commit (make_commit), and projectwork.bring_in merges it into the copy. The commit is
built through a temporary index, so the copy's working files and index are never touched until the
merge. (Until 2026-12-11 the commit went on a `thinkerer/<part>` branch in your own repo; section 11
replaced that: nothing is written in your folder.)

Files go in the way `git add` would put them in the repo: each file's content comes from the lab
commit and is hashed with the repo's own settings for line endings and filters.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

from common import NOWIN

# The runner's commits: a name of its own, no signing, no hooks. Not core.autocrlf: the repo's own
# line-ending settings apply. safecrlf off, so a line-ending warning can't stop it.
CFG = ["-c", "user.name=idea thinkerer", "-c", "user.email=idle-runner@localhost", "-c", "commit.gpgsign=false",
       "-c", "core.hooksPath=NUL", "-c", "core.safecrlf=false"]


class BranchError(RuntimeError):
    """The commit couldn't be made or brought in; the message says why."""


def _git(cwd: Path, *args: str, env: dict | None = None, data: bytes | None = None,
         check: bool = True) -> subprocess.CompletedProcess:
    p = subprocess.run(["git", *CFG, *args], cwd=cwd, capture_output=True, env=env, input=data,
                       creationflags=NOWIN)
    if check and p.returncode != 0:
        raise BranchError(f"git {' '.join(args[:2])} failed: {p.stderr.decode('utf-8', 'replace').strip()[:300]}")
    return p


def _out(p: subprocess.CompletedProcess) -> str:
    return p.stdout.decode("utf-8", "replace").strip()


def changed_files(work: Path, since: str) -> list[tuple[str, str]]:
    """(status, path) of what changed in the lab copy since its commit `since`: A, M, T or D."""
    p = subprocess.run(["git", "diff", "--name-status", "--no-renames", "-z", since, "HEAD"], cwd=work,
                       capture_output=True, creationflags=NOWIN)
    if p.returncode != 0:
        raise BranchError(f"the copy's changes couldn't be listed: {p.stderr.decode('utf-8', 'replace').strip()[:300]}")
    tokens = p.stdout.decode("utf-8", "replace").split("\0")
    return [(tokens[k][:1], tokens[k + 1]) for k in range(0, len(tokens) - 1, 2) if tokens[k]]


def make_commit(repo: Path, base: str, work: Path, since: str, message: str) -> str:
    """What changed in the lab copy `work` since its commit `since`, as one commit on the commit `base`
    of `repo`, that no ref points to yet. Returns the commit. Raises BranchError (nothing is left
    behind but loose objects) when it can't, or when nothing changed."""
    changed = changed_files(work, since)
    if not changed:
        raise BranchError("the work changed no file")
    with tempfile.TemporaryDirectory(prefix="thinkerer-index-") as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}
        _git(repo, "read-tree", base, env=env)
        for status, path in changed:
            if status == "D":
                _git(repo, "update-index", "--force-remove", "--", path, env=env)
                continue
            listed = subprocess.run(["git", "ls-tree", "HEAD", "--", path], cwd=work, capture_output=True,
                                    creationflags=NOWIN).stdout.decode("utf-8", "replace").split()
            if len(listed) < 3:
                raise BranchError(f"{path} couldn't be read from the copy")
            mode, blob = listed[0], listed[2]
            content = subprocess.run(["git", "cat-file", "blob", blob], cwd=work, capture_output=True,
                                     creationflags=NOWIN).stdout
            sha = _out(_git(repo, "hash-object", "-w", "--stdin", f"--path={path}", data=content)) \
                if mode != "120000" else _out(_git(repo, "hash-object", "-w", "--stdin", data=content))
            _git(repo, "update-index", "--add", "--cacheinfo", f"{mode},{sha},{path}", env=env)
        tree = _out(_git(repo, "write-tree", env=env))
    return _out(_git(repo, "commit-tree", tree, "-p", base, "-m", message))
