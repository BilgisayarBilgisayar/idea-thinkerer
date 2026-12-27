"""The only place in thinkerer that writes files: atomic writes, line endings, safe paths, a small lock.

Imports nothing from the rest of `thinkerer`. Models: v1's `common.write_text`, `webui.read_doc` and
`write_doc`, `idle_runner.pid_alive`, and the lock code of `idle_runner.py` (SPEC 3.4, 6).
"""
from __future__ import annotations

import contextlib
import copy
import ctypes
import json
import math
import os
import secrets
import shutil
import stat
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, TextIO

StrPath = str | os.PathLike[str]     # what the functions below take for a file or folder


class UnsafePath(ValueError):
    """A relative path that could leave its root or reach something odd."""


class Locked(RuntimeError):
    """The lock is held by someone else; `holder` is its record, when it could be read."""

    def __init__(self, path: StrPath, holder: dict[str, Any] | None = None) -> None:
        self.path = Path(path)
        self.holder = holder
        super().__init__(f"{self.path} is locked" + (f" by {holder}" if holder else ""))


# ---- reading -----------------------------------------------------------------------------------

def _read_bytes(path: Path) -> bytes:
    """The file's bytes. On Windows an open for reading is refused for an instant while another thread or
    process replaces the file (`write_bytes`'s os.replace): retried then, as `unlink` is (5 tries, 50 ms apart),
    so a proposal being saved never reads as missing (the G3 step 16 retry). A refusal that lasts is raised, and
    a folder (which Windows also refuses with PermissionError) at once."""
    attempt = 1
    while True:
        try:
            return path.read_bytes()
        except PermissionError:
            if attempt >= 5 or path.is_dir():
                raise
            attempt += 1
            time.sleep(0.05)


def read_bytes(path: StrPath) -> bytes:
    """The file's bytes, with the retry of a file that is being replaced; OSError as `Path.read_bytes`."""
    return _read_bytes(Path(path))


def read_text(path: StrPath, default: str | None = None) -> str | None:
    """The file's text (UTF-8, newlines as they are), or `default` when it isn't there."""
    try:
        return _read_bytes(Path(path)).decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return default


def read_json(path: StrPath, default: Any) -> Any:
    """The parsed JSON, or a deep copy of `default` when the file is missing, empty, broken, not
    UTF-8, or (for a dict or list `default`) of another type. Never raises for those."""
    try:
        value = json.loads(_read_bytes(Path(path)).decode("utf-8"))
    except (OSError, ValueError):
        return copy.deepcopy(default)
    if isinstance(default, (dict, list)) and not isinstance(value, type(default)):
        return copy.deepcopy(default)
    return value


def read_doc(path: StrPath) -> tuple[str, str]:
    """(text with \\n line ends, the file's own line end), so a save keeps the file's style."""
    raw = _read_bytes(Path(path)).decode("utf-8")
    return raw.replace("\r\n", "\n"), "\r\n" if "\r\n" in raw else "\n"


# ---- writing -----------------------------------------------------------------------------------

def write_bytes(path: StrPath, data: bytes) -> None:
    """Write a file atomically: a temporary file beside it, fsync, then os.replace onto it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        _replace(tmp, path)
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()


def _replace(src: Path, dst: Path) -> None:
    for attempt in range(5):
        try:
            os.replace(src, dst)
            return
        except OSError:
            if attempt == 4:
                raise
            time.sleep(0.05)           # on Windows a reader may hold the target for a moment


def unlink(path: StrPath) -> None:
    """Delete a file, with the retry of `write_bytes` for what Windows refuses for an instant (5 tries, 50 ms
    apart); a file that is already gone is fine."""
    path = Path(path)
    for attempt in range(5):
        try:
            path.unlink()
            return
        except FileNotFoundError:
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.05)


LINKS = (0xA000000C, 0xA0000003, 0xA000001D)        # Windows' marks: a symlink, a junction, a link made in Ubuntu


def is_link(path: StrPath | os.DirEntry[str]) -> bool:
    """A link of any kind. One that was made in Ubuntu (every Python environment has some) is a file, or a folder that
    can't be opened, to `is_symlink` and `is_dir`. False for what isn't there."""
    try:
        seen = path.stat(follow_symlinks=False) if isinstance(path, os.DirEntry) else os.lstat(path)
    except OSError:
        return False
    return stat.S_ISLNK(seen.st_mode) or getattr(seen, "st_reparse_tag", 0) in LINKS


def drop_link(path: StrPath) -> None:
    """Delete a link, never what it leads to. One to a folder (made in Ubuntu, or a junction) goes as a folder does."""
    folder = getattr(os.lstat(path), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_DIRECTORY
    (os.rmdir if folder else os.unlink)(path)


def unstick(func: Callable[..., Any], name: str, _err: BaseException) -> None:
    """The `onexc` of `shutil.rmtree`: git's objects are read-only. And a link to a folder that was made in Ubuntu (every
    venv has one, `lib64`) looks like a folder that can't be opened: the link goes, never what it leads to."""
    if is_link(name):
        drop_link(name)
        return
    os.chmod(name, stat.S_IWRITE)
    func(name)


def rmtree(path: StrPath) -> None:
    """Delete a folder with all in it, with the retry of `unlink`; one that isn't there is fine."""
    for attempt in range(5):
        try:
            shutil.rmtree(path, onexc=unstick)
            return
        except FileNotFoundError:
            return
        except OSError:
            if attempt == 4:
                raise
            time.sleep(0.05)


def rename(src: StrPath, dst: StrPath) -> None:
    """Move a file onto `dst` (replacing one there), with the retry of `write_bytes`: 5 tries, 50 ms
    apart. The parent of `dst` must exist (FileNotFoundError at once if not)."""
    src, dst = Path(src), Path(dst)
    if not dst.parent.is_dir():
        raise FileNotFoundError(f"no folder for {dst}")
    _replace(src, dst)


def set_aside(path: StrPath, clock: Callable[[], float]) -> Path:
    """Rename a file that can't be read to `<name>.broken-<epoch>` (a free name; `clock` gives the epoch), so
    that the next write never destroys it. Returns the new path."""
    path = Path(path)
    n = int(clock())
    target = path.with_name(f"{path.name}.broken-{n}")
    while target.exists():
        n += 1
        target = path.with_name(f"{path.name}.broken-{n}")
    rename(path, target)
    return target


def append_line(path: StrPath, line: str) -> None:
    """Append one line (and its newline) to a file, creating it and its folders; flushed and fsynced.

    `line` must hold no `\\n` or `\\r` (ValueError). If the file's last byte isn't a newline (a line torn by
    a crash), a newline is written first so the torn line stays on its own. The caller holds its own lock."""
    if "\n" in line or "\r" in line:
        raise ValueError("a line must not hold a line break")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+b") as f:
        f.seek(0, os.SEEK_END)
        prefix = b""
        if f.tell() > 0:
            f.seek(-1, os.SEEK_END)
            if f.read(1) != b"\n":
                prefix = b"\n"
        f.write(prefix + line.encode("utf-8") + b"\n")     # in append mode every write lands at the end
        f.flush()
        os.fsync(f.fileno())


def open_log(path: StrPath) -> TextIO:
    """A new log, open for writing: UTF-8, "\\n" line ends (no conversion), its folder made. A log is written as the
    run goes, line by line, so it can't be atomic. The file must not exist yet (FileExistsError: two runs never share a
    log); the caller writes and flushes each line itself and closes it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return open(path, "x", encoding="utf-8", newline="\n")


def write_text(path: StrPath, text: str) -> None:
    """UTF-8, verbatim: no newline conversion (hashes of saved files depend on exact bytes)."""
    write_bytes(path, text.encode("utf-8"))


def write_json(path: StrPath, data: Any) -> None:
    write_text(path, json.dumps(data, indent=1, ensure_ascii=False))


def write_doc(path: StrPath, text: str, newline: str = "\n") -> None:
    """Write `text` with every line end made `newline` (a CRLF file stays CRLF, an LF file LF)."""
    write_text(path, text.replace("\r\n", "\n").replace("\n", newline))


def fresh(path: StrPath, since: float, *, nonempty: bool = False, slack: float = 1.0) -> bool:
    """True when `path` is a file written at or after `since` (less `slack`), and not empty if asked. `since` is
    a real time (`time.time()` when the run started), never an injected clock: file times are the OS's."""
    try:
        path = Path(path)
        if not path.is_file():
            return False
        info = path.stat()
    except OSError:
        return False
    return info.st_mtime >= since - slack and (not nonempty or info.st_size > 0)    # real time: see above


# ---- safe paths --------------------------------------------------------------------------------

_RESERVED = {"CON", "PRN", "AUX", "NUL",
             *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def _key(path: Path) -> tuple[str, ...]:
    return tuple(os.path.normcase(part) for part in path.parts)


LOOKS = 20      # a file deleted while it is looked up (a lock) is "C:\\$Extend\\$Deleted\\..." to Windows for that instant


def safe(root: StrPath, rel: StrPath) -> Path:
    """`root / rel`, or UnsafePath when rel could leave root, hits a link, or is a Windows oddity."""
    text = str(rel)
    if not text.strip():
        raise UnsafePath("empty path")
    if "\x00" in text:
        raise UnsafePath("NUL character in path")
    if ":" in text:
        raise UnsafePath("':' in path")
    if text[0] in "/\\":
        raise UnsafePath("rooted path")
    rel_path = Path(text)
    if rel_path.anchor or rel_path.is_absolute():
        raise UnsafePath("absolute path")
    if ".." in rel_path.parts:
        raise UnsafePath("'..' in path")
    for part in rel_path.parts:
        if part.split(".")[0].rstrip(" ").upper() in _RESERVED:
            raise UnsafePath(f"reserved device name: {part}")
    root_real = Path(root).resolve()
    if not rel_path.parts:
        raise UnsafePath("path is the root itself")
    current = root_real
    for part in rel_path.parts:
        current = current / part
        if current.is_symlink() or current.is_junction():
            raise UnsafePath(f"link in path: {part}")
        if not current.exists():
            break
    root_key = _key(root_real)
    for _ in range(LOOKS):
        target_key = _key((root_real / rel_path).resolve())
        if len(target_key) > len(root_key) and target_key[:len(root_key)] == root_key:
            return Path(root) / rel_path
    raise UnsafePath("path leaves the root")


# ---- processes and the lock --------------------------------------------------------------------

def pid_alive(pid: int) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = ctypes.c_void_p
        k.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = k.OpenProcess(0x1000, False, pid)        # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(handle, ctypes.byref(code))
        k.CloseHandle(handle)
        return bool(ok) and code.value == 259             # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _record(path: Path) -> dict[str, Any] | None:
    """The lock's record as a dict, or None when it can't be read as one."""
    value = read_json(path, None)
    return value if isinstance(value, dict) else None


def _is_stale(path: Path, stale_after: float, clock: Callable[[], float]) -> bool:
    record = _record(path)
    pid, started = (record or {}).get("pid"), (record or {}).get("started")
    if isinstance(pid, int) and isinstance(started, (int, float)) \
            and not isinstance(pid, bool) and not isinstance(started, bool) and math.isfinite(started):
        return not pid_alive(pid) or clock() - started > stale_after
    try:                       # a file's mtime is real time, so compare it with the real clock, never
        return time.time() - path.stat().st_mtime > stale_after    # an injected one (step 04's review)
    except OSError:
        return False


def _create(path: Path) -> int | None:
    """The new lock file's descriptor, or None when it already exists. On Windows the exclusive create is refused
    (PermissionError, not FileExistsError) for an instant while the last holder's file is still being deleted:
    retried then, as `unlink` is (5 tries, 50 ms apart), so a waiter never fails on a lock just released (the G3
    step 16 retry). A refusal that lasts is raised, never taken for the lock."""
    attempt = 1
    while True:
        try:
            return os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return None
        except PermissionError:
            if attempt >= 5:
                raise
            attempt += 1
            time.sleep(0.05)


def _try_create(path: Path, token: str, clock: Callable[[], float]) -> bool:
    fd = _create(path)
    if fd is None:
        return False
    record = {"pid": os.getpid(), "started": clock(), "token": token}
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(record, f)
        f.flush()
        os.fsync(f.fileno())
    return True


def _take_over(path: Path) -> bool:
    """Move a stale lock aside (one contender's rename wins), then delete what we moved.

    If what we moved turns out to be a live lock somebody created in the meantime, put it back."""
    stale = path.with_name(f"{path.name}.{os.getpid()}.{secrets.token_hex(4)}.stale")
    judged = _record(path)
    try:
        os.rename(path, stale)
    except FileNotFoundError:
        return True                              # someone else took it over first: try again
    except PermissionError:
        return False
    moved = _record(stale)
    if moved is not None and judged is not None and moved.get("token") != judged.get("token"):
        with contextlib.suppress(OSError):
            os.link(stale, path)                 # fails if a newer lock is already there
    with contextlib.suppress(OSError):
        stale.unlink()
    return True


@contextlib.contextmanager
def lock(path: StrPath, *, stale_after: float, timeout: float = 10.0,
         clock: Callable[[], float] = time.time) -> Iterator[str]:
    """Hold the lock file `path`; Locked if someone else holds it past `timeout` (0: at once). Yields this
    acquisition's token, the one the lock file carries while it is ours.

    A lock is taken over when its process is dead, or it is older than `stale_after`. On exit the
    file is removed only if it still carries this acquisition's token."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_hex(8)
    deadline = time.monotonic() + max(timeout, 0)
    while True:
        if _try_create(path, token, clock):
            break
        if _is_stale(path, stale_after, clock) and _take_over(path):
            continue
        if time.monotonic() >= deadline:
            raise Locked(path, _record(path))
        time.sleep(min(0.1, max(deadline - time.monotonic(), 0.001)))
    try:
        yield token
    finally:
        _release(path, token)


def _release(path: Path, token: str, tries: int = 100) -> None:
    """Remove the lock file if it is still ours. On Windows a waiter reading the file at that moment
    makes the read or the delete fail for an instant: retry then, or the lock would be left behind
    with a live PID and block every waiter until its timeout (found in step 04's review)."""
    for _ in range(tries):
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            return
        except PermissionError:
            time.sleep(0.01)
            continue
        except OSError:
            return
        try:
            record = json.loads(raw.decode("utf-8"))
        except ValueError:
            return
        if not (isinstance(record, dict) and record.get("token") == token):
            return
        try:
            path.unlink()
            return
        except FileNotFoundError:
            return
        except PermissionError:
            time.sleep(0.01)
        except OSError:
            return
