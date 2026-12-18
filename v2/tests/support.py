"""Shared test helpers: puts v2\\ on sys.path, makes temporary folders, a fixed clock.

`python -m unittest discover -s v2\\tests` puts only v2\\tests\\ on sys.path, so every test file starts
with `import support  # noqa: F401` before it imports `thinkerer`.
"""
from __future__ import annotations

import contextlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TESTS = Path(__file__).resolve().parent
CODE = TESTS.parent                 # v2\
REPO = CODE.parent                  # the repository (worktree) root

if str(CODE) not in sys.path:
    sys.path.insert(0, str(CODE))

NOW = 1_800_000_000.0               # a fixed moment, for clocks in tests


def fixed_clock(value: float = NOW):
    """A clock that always says `value`."""
    return lambda: value


@contextlib.contextmanager
def temp_root():
    """A temporary folder (resolved), removed afterwards, read-only files included."""
    path = Path(tempfile.mkdtemp(prefix="thinkerer-test-")).resolve()
    try:
        yield path
    finally:
        shutil.rmtree(path, onerror=_writable)


def _writable(func, name, _exc):
    import os
    import stat
    os.chmod(name, stat.S_IWRITE)
    func(name)


def git(*args: str, cwd: Path = REPO) -> subprocess.CompletedProcess | None:
    """Run git in `cwd`; None when git isn't there."""
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None


def in_repository() -> bool:
    result = git("rev-parse", "--is-inside-work-tree")
    return bool(result and result.returncode == 0 and result.stdout.strip() == "true")
