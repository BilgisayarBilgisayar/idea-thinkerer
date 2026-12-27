"""v2's own commits in `ideas\\` and `projects\\` (SPEC 3.6, E34, Z34; G2 brief, step 12).

`commit()` stages only the paths of one finished action or run, so another lane's half-written files in the
same repository are never swept in. It never pushes, amends, rebases, resets or deletes a commit, and it never
blocks: any failure is logged and gives None. Git settings are v1's neutral ones (`lab.GIT_CFG`), with a name of
its own. Git does the writing here; nothing in this module writes a file.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

from . import files

if TYPE_CHECKING:
    from ..context import Context

REPOS = ("ideas", "projects")
GIT_CFG = ["-c", "user.name=idea-thinkerer", "-c", "user.email=idea-thinkerer@localhost",
           "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", "-c", f"core.hooksPath={os.devnull}"]
TIMEOUT = 60
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"       # git's own name for no files at all
LOCK_TIMEOUT = 30.0
MESSAGE_MAX = 200
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)       # 0 where there is no such flag
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_DROP_FROM_ENV = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_COMMON_DIR")


class _GitFailed(Exception):
    """A git call that didn't end the way the commit needs; its text goes to the log."""


def _parts(path: Path) -> tuple[str, ...]:
    return tuple(os.path.normcase(p) for p in path.parts)


def _inside(child: Path, parent: Path) -> bool:
    a, b = _parts(child), _parts(parent)
    return a[:len(b)] == b


def _folder(ctx: Context, repo: str) -> Path:
    return ctx.ideas if repo == "ideas" else ctx.projects_dir


def repo_of(ctx: Context, path: Path | str) -> str | None:
    """"ideas", "projects" or None: which of the two folders `path` is in, by whole path parts."""
    try:
        full = Path(path).resolve()
    except (OSError, ValueError):
        return None
    for repo in REPOS:
        if _inside(full, _folder(ctx, repo).resolve()):
            return repo
    return None


def one_line(message: str) -> str:
    """The message as one plain line of at most 200 characters ("Update" if nothing is left)."""
    text = " ".join(_CONTROL.sub(" ", message).split())
    return text[:MESSAGE_MAX].rstrip() or "Update"


def _env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in _DROP_FROM_ENV}
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def output(cwd: Path, *args: str, timeout: float = TIMEOUT) -> bytes:
    """What one git command prints, in `cwd`, with the neutral settings: for a repository that isn't one of the app's
    own (a work's code folder, and the folder it is made from). OSError when git can't be run or says no; its words
    aren't passed on, since they can name the user's files."""
    try:
        done = subprocess.run(["git", *GIT_CFG, *args], cwd=cwd, env=_env(), stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
    except subprocess.SubprocessError as err:
        raise OSError(f"git {args[0]}: {type(err).__name__}") from err
    if done.returncode != 0:
        raise OSError(f"git {args[0]} exited {done.returncode}")
    return done.stdout


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = _env()
    if args[0] != "check-ignore":               # it refuses the setting, and takes names as they are
        env["GIT_LITERAL_PATHSPECS"] = "1"      # a file name is never a pattern
    try:
        return subprocess.run(["git", *GIT_CFG, *args], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=TIMEOUT, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as err:
        raise _GitFailed(f"git {args[0]}: {type(err).__name__}: {err}") from err


def _ok(cwd: Path, *args: str, want: tuple[int, ...] = (0,)) -> int:
    """Run git; the exit code if it is one of `want`, else _GitFailed with git's own words."""
    out = _git(cwd, *args)
    if out.returncode not in want:
        raise _GitFailed(f"git {args[0]} exited {out.returncode}: {(out.stderr or out.stdout).strip()[:300]}")
    return out.returncode


def _usable(ctx: Context, root: Path, paths: list[Path | str]) -> list[str]:
    """The paths to commit, relative to `root`: inside it, not .git, not ignored, on disk or tracked."""
    real = root.resolve()
    chosen: list[str] = []
    for path in paths:
        given = Path(path)
        try:
            full = (given if given.is_absolute() else real / given).resolve()
        except (OSError, ValueError):
            ctx.log.warning("history: dropped %s (can't be resolved)", path)
            continue
        if not _inside(full, real) or _parts(full) == _parts(real):
            ctx.log.warning("history: dropped %s (not inside %s)", path, real.name)
            continue
        rel = Path(*full.parts[len(real.parts):])
        if any(os.path.normcase(part) == ".git" for part in rel.parts):
            ctx.log.warning("history: dropped %s (inside .git)", path)
            continue
        name = rel.as_posix()
        if name in chosen:
            continue
        if _git(real, "check-ignore", "-q", "--", name).returncode == 0:
            ctx.log.warning("history: dropped %s (git ignores it)", path)
            continue
        if not os.path.lexists(full) and _git(real, "ls-files", "--error-unmatch", "--", name).returncode != 0:
            ctx.log.warning("history: dropped %s (neither on disk nor tracked)", path)
            continue
        chosen.append(name)
    return chosen


def commit(ctx: Context, repo: str, message: str, paths: list[Path | str]) -> str | None:
    """Commit the changes in `paths` (only) in `<data>\\<repo>\\`; the new commit's hash.

    None when nothing was committed: nothing changed, or a failure, which is logged and never raised."""
    if repo not in REPOS:
        raise ValueError(f"not a repository of the app's own: {repo!r}")
    root = _folder(ctx, repo)
    try:
        with ctx.lock(f"git-{repo}", timeout=LOCK_TIMEOUT):
            if not (root / ".git").exists():             # never commit into a repository above it
                ctx.log.warning("history: %s is not a git repository", root)
                return None
            chosen = _usable(ctx, root, paths)
            if not chosen:
                return None
            _ok(root, "add", "-A", "--", *chosen)
            if _ok(root, "diff", "--cached", "--quiet", "--", *chosen, want=(0, 1)) == 0:
                return None                              # nothing is staged
            _ok(root, "commit", "-q", "-m", one_line(message), "--", *chosen)
            head = _git(root, "rev-parse", "HEAD")
            return head.stdout.strip() if head.returncode == 0 and head.stdout.strip() else None
    except files.Locked:
        ctx.log.warning("history: the %s repository is busy; nothing was committed", repo)
    except (_GitFailed, OSError) as err:
        ctx.log.warning("history: no commit in %s: %s", repo, err)
    return None
