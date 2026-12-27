"""What a run did to a work's code folder, and taking it back (RECIPE 4.3, 4.4; SPEC 5.5): only what the run itself changed
or made, so a file that lay there before (tracked and changed, not tracked, or ignored) is as it was. The fix of a group
check uses it (step 118), and a step that failed (45).

`begin` before the run, then `commit` or `put_back`, then `end`. What `begin` saw lies in `.tries\\open.*` until `end`: a
power cut in between leaves it there with its `owner`, and `recover` puts that run back before anything else is made of it."""
from __future__ import annotations

import re
import shutil
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

from ..store import files, history, journal
from ..store import work as work_store
from ..store.work import Work
from . import approval, reads

if TYPE_CHECKING:
    from ..context import Context

MOST_SAVED = 20_000_000              # a bigger file that git doesn't know is left alone: it is never deleted either
OPEN, DATA = "open.json", "open.bin"


@dataclass(frozen=True)
class Before:
    """The code folder as a run found it: its commit, the bytes of every file that wasn't as that commit has it (None:
    deleted), which of them git tracks, and every name git didn't know."""
    head: str
    saved: dict[str, bytes | None]
    tracked: frozenset[str]
    unknown: frozenset[str]                     # casefolded
    beside: dict[str, bytes | None] = field(default_factory=dict)    # files of the work's own folder that the run may write


@dataclass(frozen=True)
class Changed:
    """What the run changed: files of the commit, files it made, files that lay there unknown to git."""
    tracked: list[str]
    made: list[str]
    theirs: list[str]

    def __bool__(self) -> bool:
        return bool(self.tracked or self.made or self.theirs)


def _split(out: bytes) -> list[str]:
    return [name for name in out.decode("utf-8", "replace").split("\0") if name]


def _bytes(path: Path) -> bytes | None:
    """What lies there; None for nothing and for a link (Windows can't open one that was made in Ubuntu)."""
    return None if files.is_link(path) or not path.is_file() else files.read_bytes(path)


def head(code: Path) -> str:
    return history.output(code, "rev-parse", "HEAD").decode().strip() if (code / ".git").is_dir() else ""


def _snapshot(code: Path) -> Before:
    at = head(code)
    tracked = _split(history.output(code, "diff", "--name-only", "-z", "--no-renames", at))
    unknown = _split(history.output(code, "ls-files", "--others", "-z"))      # the ignored ones too
    packaged = {p.rstrip("/") for p in approval.PACKAGE_EXCLUDES if p.endswith("/")}
    saved = {name: _bytes(code / name) for name in tracked}
    for name in unknown:
        path = code / name
        if not packaged.intersection(name.split("/")[:-1]) and not files.is_link(path) and path.is_file() \
                and path.stat().st_size <= MOST_SAVED:
            saved[name] = files.read_bytes(path)
    return Before(at, saved, frozenset(tracked), frozenset(n.casefold() for n in unknown))


def begin(work: Work, code: Path, owner: str = "", beside: Sequence[str] = ()) -> Before:
    """The code folder as it is now, and the files `beside` it in the work's folder, kept on disk too. OSError when it
    can't be read."""
    before = replace(_snapshot(code), beside={name: _bytes(work.dir / name) for name in beside})
    kept, both = work.dir / ".tries", (before.saved, before.beside)
    files.write_bytes(kept / DATA, b"".join(data or b"" for some in both for data in some.values()))
    saved, others = ([[name, None if data is None else len(data)] for name, data in some.items()] for some in both)
    files.write_json(kept / OPEN, {"owner": owner, "head": before.head, "tracked": sorted(before.tracked),
                                   "unknown": sorted(before.unknown), "saved": saved, "beside": others})
    return before


def owner(work: Work) -> str:
    """Whose run began and was neither committed nor put back; "" when there is none."""
    said = files.read_json(work.dir / ".tries" / OPEN, {})
    return str(said.get("owner") or "") if isinstance(said, dict) else ""


_owner_of = owner


def resume(work: Work, code: Path, owner: str) -> Before | None:
    """What `begin` kept for this owner, while HEAD is still there: its run goes on."""
    before = _lost(work) if _owner_of(work) == owner else None
    return before if before is not None and head(code) == before.head else None


def restore(code: Path, before: Before, names: Sequence[str]) -> None:
    """Files that lay there unknown to git are as they were, after a run that was committed (RECIPE 21.4)."""
    for name in names:
        _restore(code, name, before.saved[name])


def _lost(work: Work) -> Before | None:
    """What `begin` kept for a run that nobody looked at afterwards."""
    said = files.read_json(work.dir / ".tries" / OPEN, {})
    try:
        data, at = files.read_bytes(work.dir / ".tries" / DATA), 0
        saved: dict[str, bytes | None] = {}
        beside: dict[str, bytes | None] = {}
        for some, names in ((saved, said["saved"]), (beside, said.get("beside", []))):
            for name, size in names:
                some[name] = None if size is None else data[at:at + size]
                at += size or 0
        if at != len(data):
            return None
        return Before(said["head"], saved, frozenset(said["tracked"]), frozenset(said["unknown"]), beside)
    except (OSError, KeyError, TypeError, ValueError):
        return None


def end(work: Work) -> None:
    """The run was committed or put back."""
    files.unlink(work.dir / ".tries" / OPEN)
    files.unlink(work.dir / ".tries" / DATA)


def recover(ctx: Context, work: Work, code: Path) -> None:
    """Put back a run that a power cut ended before anyone looked at what it did, with the files `beside` it. One that was
    committed already stays."""
    before = _lost(work)
    if before is not None:
        if head(code) == before.head:
            put_back(work, code, before, f"lost-{ctx.clock():.0f}")
            with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
                for name, data in before.beside.items():
                    if _bytes(work.dir / name) != data:
                        _restore(work.dir, name, data)
        reads.note_made(ctx, work.app, work.id, work.dir)
    end(work)


def changed(code: Path, before: Before) -> Changed:
    now = _split(history.output(code, "diff", "--name-only", "-z", "--no-renames", before.head))
    new = _split(history.output(code, "ls-files", "--others", "--exclude-standard", "-z"))
    return Changed(
        [n for n in now if n not in before.saved and n.casefold() not in before.unknown]      # not what the run only staged
        + [n for n in before.tracked if _bytes(code / n) != before.saved[n]],
        [n for n in new if n.casefold() not in before.unknown and not n.endswith("/")],
        [n for n, data in before.saved.items() if n not in before.tracked and _bytes(code / n) != data])


def _delete(code: Path, name: str) -> None:
    """Delete `name` of the code folder; never through a link or a junction."""
    path = code
    for part in name.split("/")[:-1]:
        path = path / part
        if files.is_link(path):
            return
    path = code / name
    if files.is_link(path):
        files.drop_link(path)
    elif path.is_file():
        files.unlink(path)


def _make_room(code: Path, name: str) -> None:
    """A folder the run made where a file was: all in it is the run's."""
    if (code / name).is_dir() and not files.is_link(code / name):
        files.rmtree(code / name)


def _restore(code: Path, name: str, data: bytes | None) -> None:
    if data is None or files.is_link(code / name):
        _delete(code, name)
    if data is not None:
        _make_room(code, name)
        files.write_bytes(files.safe(code, name), data)


def put_back(work: Work, code: Path, before: Before, name: str) -> Path:
    """The code folder as the run found it. First the run's diff and the files it made go into `.tries\\<name>`, which is
    returned. Only what the run changed or made is touched; what git ignores and wasn't there before (a cache, installed
    packages) stays."""
    done = changed(code, before)
    kept = work.dir / ".tries" / re.sub(r"[^A-Za-z0-9._-]", "_", name)
    if not done:
        history.output(code, "reset", "-q", before.head)       # it may still have staged or committed what lay there
        return kept
    patch = b"".join(history.output(code, "diff", "--no-renames", "--no-ext-diff", "--no-textconv", before.head, "--",
                                    f":(literal){n}") for n in done.tracked if not files.is_link(code / n))
    files.write_bytes(kept / "changes.patch", patch)
    for n in [*done.made, *done.theirs]:
        if _bytes(code / n) is not None:
            (kept / "new" / n).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(code / n, kept / "new" / n)
    committed = set(_split(history.output(code, "ls-tree", "-r", "--name-only", "-z", before.head)))
    history.output(code, "reset", "-q", before.head)           # what the run staged, or committed by itself
    for n in done.made:
        _delete(code, n)
    for n in done.tracked:
        if n in before.saved:
            _restore(code, n, before.saved[n])
        elif n in committed:
            _make_room(code, n)
            history.output(code, "checkout", "-q", before.head, "--", f":(literal){n}")
        else:
            _delete(code, n)
    restore(code, before, done.theirs)
    return kept


def commit(work: Work, code: Path, done: Changed, message: str) -> None:
    """One commit of what the run changed and made: nothing that lay there before unknown to git, and no link that was
    made in Ubuntu, which git can't add on Windows."""
    differs = set(_split(history.output(code, "diff", "--name-only", "-z", "--no-renames", "HEAD"))) | set(done.made)
    names = [n for n in dict.fromkeys([*done.tracked, *done.made]) if n in differs and not files.is_link(code / n)]
    if not names:
        return
    listed = work.dir / ".check" / "commit"
    files.write_bytes(listed, b"".join(f":(literal){n}".encode() + b"\0" for n in names))
    paths = (f"--pathspec-from-file={listed}", "--pathspec-file-nul")
    history.output(code, "add", "-A", "-f", *paths)
    history.output(code, "commit", "-q", "-m", message, *paths)
