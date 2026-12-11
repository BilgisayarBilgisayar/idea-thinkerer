"""Work on your projects comes back as a branch in the project itself (SPEC.md 5.8, part 5; D3).

A request, or an idea about a project, is built in a copy in lab\\ (lab.setup_item, made from one
commit of the project). When it is done, the runner turns what changed in the copy into one commit on
top of that same commit of your project, on a new branch `thinkerer/<part id>` (`-2` and so on if the
name is taken). It builds the commit through a temporary index, so your working files, your index and
your current branch are never touched; only new objects and the new branch appear in your repo.

You look at the branch in VS Code and merge it when you like. The runner sees the merge (another
branch of yours holds the commit) and marks the work as taken. Discard deletes the branch, but only
while it still holds just the runner's commit and isn't checked out.

Files go in the way `git add` would put them in your repo: each file's content comes from the copy's
commit and is hashed in your repo with your own settings for line endings and filters.
"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

from common import NOWIN

PREFIX = "thinkerer/"
# The runner's commits in your repo: a name of its own, no signing, no hooks. Not core.autocrlf: your
# repo's own line-ending settings apply. safecrlf off, so a line-ending warning can't stop it.
CFG = ["-c", "user.name=idea thinkerer", "-c", "user.email=idle-runner@localhost", "-c", "commit.gpgsign=false",
       "-c", "core.hooksPath=NUL", "-c", "core.safecrlf=false"]


class BranchError(RuntimeError):
    """The branch couldn't be made; the message says why."""


def _git(cwd: Path, *args: str, env: dict | None = None, data: bytes | None = None,
         check: bool = True) -> subprocess.CompletedProcess:
    p = subprocess.run(["git", *CFG, *args], cwd=cwd, capture_output=True, env=env, input=data,
                       creationflags=NOWIN)
    if check and p.returncode != 0:
        raise BranchError(f"git {' '.join(args[:2])} failed: {p.stderr.decode('utf-8', 'replace').strip()[:300]}")
    return p


def _out(p: subprocess.CompletedProcess) -> str:
    return p.stdout.decode("utf-8", "replace").strip()


def exists(repo: Path, name: str) -> bool:
    return _git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}", check=False).returncode == 0


def free_name(repo: Path, part: str) -> str:
    """thinkerer/<part>, or thinkerer/<part>-2 and so on when that name is taken."""
    word = "-".join(re.findall(r"[a-z0-9]+", part.lower()))[:40].strip("-") or "work"
    base = PREFIX + word
    name, n = base, 2
    while exists(repo, name):
        name, n = f"{base}-{n}", n + 1
    return name


def changed_files(work: Path, since: str) -> list[tuple[str, str]]:
    """(status, path) of what changed in the lab copy since its commit `since`: A, M, T or D."""
    p = subprocess.run(["git", "diff", "--name-status", "--no-renames", "-z", since, "HEAD"], cwd=work,
                       capture_output=True, creationflags=NOWIN)
    if p.returncode != 0:
        raise BranchError(f"the copy's changes couldn't be listed: {p.stderr.decode('utf-8', 'replace').strip()[:300]}")
    tokens = p.stdout.decode("utf-8", "replace").split("\0")
    return [(tokens[k][:1], tokens[k + 1]) for k in range(0, len(tokens) - 1, 2) if tokens[k]]


def make_branch(repo: Path, base: str, work: Path, since: str, name: str, message: str) -> str:
    """What changed in the lab copy `work` since its commit `since`, as one commit on your commit
    `base`, on the new branch `name` in `repo`. Returns the commit. Raises BranchError (nothing is
    left behind but loose objects) when it can't, or when nothing changed."""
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
    commit = _out(_git(repo, "commit-tree", tree, "-p", base, "-m", message))
    _git(repo, "update-ref", f"refs/heads/{name}", commit, "")     # "": only if the name is still free
    return commit


def state(repo: Path, name: str, commit: str) -> str:
    """"taken" (another branch of yours holds the commit: you merged it), "open" (the branch is there,
    not merged), or "gone" (deleted, and nothing holds the commit)."""
    p = _git(repo, "for-each-ref", "--contains", commit, "--format=%(refname)", "refs/heads", check=False)
    if p.returncode != 0:
        return "open" if exists(repo, name) else "gone"
    others = [r for r in _out(p).splitlines() if r and r != f"refs/heads/{name}"]
    if others:
        return "taken"
    return "open" if exists(repo, name) else "gone"


def delete(repo: Path, name: str, commit: str) -> str:
    """Discard: delete the branch if it still holds just the runner's commit and isn't checked out.
    Returns "" when it's gone, or why it was kept."""
    if not exists(repo, name):
        return ""
    if _out(_git(repo, "symbolic-ref", "-q", "HEAD", check=False)) == f"refs/heads/{name}":
        return "it is checked out in your project: switch to another branch first"
    if _out(_git(repo, "rev-parse", f"refs/heads/{name}")) != commit:
        return "it has commits of yours on it now, so it was kept"
    _git(repo, "update-ref", "-d", f"refs/heads/{name}", commit)
    return ""


def files_match(repo: Path, commit: str, paths: list[str]) -> bool:
    """Whether your current HEAD has these paths exactly as the commit has them."""
    return _git(repo, "diff", "--quiet", commit, "HEAD", "--", *paths, check=False).returncode == 0
