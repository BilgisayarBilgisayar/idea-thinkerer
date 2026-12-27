"""Shared test helpers: puts v2\\ on sys.path, makes temporary folders, a fixed clock.

`python -m unittest discover -s v2\\tests` puts only v2\\tests\\ on sys.path, so every test file starts
with `import support  # noqa: F401` before it imports `thinkerer`.
"""
from __future__ import annotations

import ctypes
import contextlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
CODE = TESTS.parent                 # v2\
REPO = CODE.parent                  # the repository (worktree) root

if str(CODE) not in sys.path:
    sys.path.insert(0, str(CODE))

from thinkerer.engine import notify  # noqa: E402
from thinkerer.flows import learn  # noqa: E402
from thinkerer.store import files, journal  # noqa: E402

import journal_gate  # noqa: E402

journal_gate.install()                  # a gate: RECIPE 21.3

NOW = 1_800_000_000.0               # a fixed moment, for clocks in tests


def no_toast(cmd, **_kw):
    """In place of `subprocess.run` in `notify.toast`: no test ever shows a real notification."""
    return subprocess.CompletedProcess(cmd, 1)


# `World.notify` and `notify.check` default to `toast` itself, so it is its own default that is replaced
notify.toast.__kwdefaults__["run"] = no_toast


def no_home() -> Path:
    """In place of `learn.home`: no test ever looks at the real home folder, a whole pass in a test included."""
    raise AssertionError("a test looked for the real home folder")


learn.home = no_home


def hhmm(t: float) -> str:
    """The local time of `t` as the night settings have it."""
    return time.strftime("%H:%M", time.localtime(t))


def fixed_clock(value: float = NOW):
    """A clock that always says `value`."""
    return lambda: value


@contextlib.contextmanager
def temp_root():
    """A temporary folder (resolved), removed afterwards, read-only files and links made in Ubuntu included."""
    path = Path(tempfile.mkdtemp(prefix="thinkerer-test-")).resolve()
    try:
        yield path
    finally:
        shutil.rmtree(path, onexc=files.unstick)


def git(*args: str, cwd: Path = REPO) -> subprocess.CompletedProcess | None:
    """Run git in `cwd`; None when git isn't there."""
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None


def as_an_action_ends(act, other):
    """`act()` makes one journal action; `other()` starts right after its body, before the journal looks at what the action
    left. What `other` gave, once both have ended."""
    got = []
    real = journal._record_after
    thread = threading.Thread(target=lambda: got.append(other()))

    def record(*args):
        if not thread.ident:
            thread.start()
            thread.join(1.0)                    # one that waits for the journal's lock is still there after it
        real(*args)

    with mock.patch.object(journal, "_record_after", record):
        act()
    thread.join()
    return got[0]


@contextlib.contextmanager
def journal_held(ctx):
    """Somebody else holds the journal's lock, and nobody waits long for it."""
    with mock.patch.object(journal, "LOCK_TIMEOUT", 0.05), ctx.lock("journal"):
        yield


def in_repository() -> bool:
    result = git("rev-parse", "--is-inside-work-tree")
    return bool(result and result.returncode == 0 and result.stdout.strip() == "true")


def ubuntu_link(link: Path, target: str, folder: bool = False) -> None:
    """A link as Ubuntu makes one on a Windows disk (every Python environment has some), without starting Ubuntu. `folder`:
    it leads to a folder that is there, and Windows takes it for one that can't be opened."""
    link.parent.mkdir(parents=True, exist_ok=True)
    link.mkdir() if folder else link.touch()
    data = (2).to_bytes(4, "little") + target.encode("utf-8")
    held = (0xA000001D).to_bytes(4, "little") + len(data).to_bytes(2, "little") + b"\0\0" + data
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.restype = ctypes.c_void_p
    # to write its attributes; share all; open what is there; the link itself, and folders too
    handle = ctypes.c_void_p(kernel.CreateFileW(str(link), 0x100, 7, None, 3, 0x02200000, None))
    try:
        if not kernel.DeviceIoControl(handle, 0x000900A4, held, len(held), None, 0, ctypes.byref(ctypes.c_ulong()), None):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel.CloseHandle(handle)


def python_environment(code: Path) -> None:
    """What `python3 -m venv .venv` and npm leave in a code folder, as far as links go, with a package that brings data."""
    for name, target, folder in ((".venv/bin/python3", "/usr/bin/python3", False), (".venv/bin/python", "python3", False),
                                 (".venv/lib64", "lib", True), ("node_modules/.bin/tool", "../tool/cli.js", False)):
        ubuntu_link(code / name, target, folder)
    for name in (".venv/pyvenv.cfg", ".venv/lib/python3.12/site-packages/scipy/a.mat", "node_modules/tool/cli.js"):
        (code / name).parent.mkdir(parents=True, exist_ok=True)
        (code / name).write_text("x\n", encoding="utf-8")
