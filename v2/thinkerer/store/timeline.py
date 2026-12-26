"""Timelines: one append-only JSON-lines file per app and per idea (SPEC 3.5, 6; G2 brief, step 10).

`projects\\<app>\\timeline.jsonl` and `ideas\\timelines\\<idea key>.jsonl`. The conversation is the file in
its own order, never sorted by `at` or by file dates (V007). Only this module writes a timeline (and
`ideas.edit_idea` moves one with its idea). Every write goes through `store.files` under a lock.

A removed entry (Take it back) leaves its `seq` behind: when the highest `seq` is removed, a tombstone line
`{"seq": n, "removed": true}` is kept so `append` never reuses it. `read` skips tombstones and torn lines.
"""
from __future__ import annotations

import contextlib
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import files

if TYPE_CHECKING:
    from ..context import Context

WHO = ("you", "claude", "gemini", "app")
KINDS = ("message", "reply", "proposal", "decision", "plan", "check", "guide", "looks", "pick", "design",
         "step", "question", "answer", "change", "request", "result", "report", "handover", "note")
NAME = "timeline.jsonl"
SEGMENT = re.compile(r"[A-Za-z0-9_.-]{1,160}")     # what `ctx.lock` takes in a key, so one plain name
KEY_MAX = 160                                       # `context.LOCK_KEY`'s length: the lock key
                                                    # is the name with its `timeline-...-` prefix


def _segment(name: Any, what: str) -> str:
    """`name` as the one plain path segment an app's name or an idea's key is; UnsafePath otherwise
    (no separators, no `.` or `..`, nothing a lock key or a Windows name can't hold)."""
    if not isinstance(name, str) or not SEGMENT.fullmatch(name) or name.endswith(".") or name.startswith("."):
        raise files.UnsafePath(f"{what} must be one plain name: {name!r}")
    return name


def _owner(ctx: Context, app: str | None, idea: str | None) -> tuple[str, str, Path, Path]:
    """(lock key, file name, the file, the owner's folder for `ref` and `files`)."""
    if (app is None) == (idea is None):
        raise ValueError("give exactly one of app and idea")
    if app is not None:
        folder = files.safe(ctx.projects_dir, _segment(app, "app"))
        return _key(f"timeline-app-{app}", "app"), app, folder / NAME, folder
    assert idea is not None
    folder = ctx.ideas
    file = files.safe(folder / "timelines", f"{_segment(idea, 'idea')}.jsonl")
    return _key(f"timeline-idea-{idea}", "idea"), idea, file, folder


def _key(key: str, what: str) -> str:
    """The owner's lock key; UnsafePath when the name is too long for one, so every check that takes the
    owner (`path` included) refuses it before anything is touched, not `ctx.lock` halfway (G2 fix check M6)."""
    if len(key) > KEY_MAX:
        raise files.UnsafePath(f"{what} is too long for its lock key ({len(key)} characters, at most {KEY_MAX})")
    return key


def path(ctx: Context, *, app: str | None = None, idea: str | None = None) -> Path:
    """`projects\\<app>\\timeline.jsonl`, or `ideas\\timelines\\<idea key>.jsonl` (exactly one is given).
    An app or idea that isn't one plain name (a `/`, `\\`, `..`) raises files.UnsafePath."""
    return _owner(ctx, app, idea)[2]


def _parse(raw: bytes) -> dict[str, Any] | None:
    """A line as an entry (or tombstone), or None when it isn't a JSON object with a positive int `seq`."""
    try:
        value = json.loads(raw.decode("utf-8"))
    except ValueError:
        return None
    if not isinstance(value, dict):
        return None
    seq = value.get("seq")
    if not isinstance(seq, int) or isinstance(seq, bool) or seq < 1:
        return None
    return value


def _lines(file: Path) -> list[bytes]:
    try:
        raw = file.read_bytes()
    except OSError:
        return []
    return [line.rstrip(b"\r") for line in raw.split(b"\n") if line.strip()]


def _live(value: dict[str, Any] | None) -> bool:
    return value is not None and value.get("removed") is not True


def read(ctx: Context, *, app: str | None = None, idea: str | None = None) -> list[dict[str, Any]]:
    """The valid, non-removed entries in file order. A torn line and a removed-entry marker are skipped."""
    out = []
    for raw in _lines(path(ctx, app=app, idea=idea)):
        value = _parse(raw)
        if value is not None and _live(value):
            out.append(value)
    return out


def _check_relative(owner: Path, name: str, value: Any) -> None:
    if not isinstance(value, str):
        raise ValueError(f"{name} must be text")
    try:
        files.safe(owner, value)
    except files.UnsafePath as err:
        raise ValueError(f"{name} {value!r} is not a safe relative path ({err})") from err


def _check(entry: dict[str, Any], owner: Path) -> None:
    if not isinstance(entry, dict):
        raise ValueError("an entry is a dict")
    if entry.get("who") not in WHO:
        raise ValueError(f"unknown who: {entry.get('who')!r}")
    if entry.get("kind") not in KINDS:
        raise ValueError(f"unknown kind: {entry.get('kind')!r}")
    if "seq" in entry or "at" in entry:
        raise ValueError("seq and at are set by the timeline")
    if "ref" in entry:
        _check_relative(owner, "ref", entry["ref"])
    if "files" in entry:
        names = entry["files"]
        if not isinstance(names, list):
            raise ValueError("files must be a list of paths")
        for name in names:
            _check_relative(owner, "files", name)


def append(ctx: Context, entry: dict[str, Any], *, app: str | None = None, idea: str | None = None,
           at: float | None = None) -> int:
    """Add `entry` (a copy; the caller's dict is untouched) with the next `seq` and `at`; returns the seq.

    `at` is `ctx.clock()` unless given (the migration passes historical times). ValueError for an unknown
    `who` or `kind`, a preset `seq` or `at`, a `ref` or `files` that isn't a safe relative path, or an entry
    that isn't JSON."""
    key, _name, file, owner = _owner(ctx, app, idea)
    _check(entry, owner)
    with ctx.lock(key):
        highest = 0
        for raw in _lines(file):
            value = _parse(raw)
            if value is not None:
                highest = max(highest, int(value["seq"]))
        seq = highest + 1
        stamp = ctx.clock() if at is None else at
        if isinstance(stamp, bool) or not isinstance(stamp, (int, float)):
            raise ValueError("at must be a number")
        full = {"seq": seq, "at": stamp, **entry}
        try:
            line = json.dumps(full, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        except (TypeError, ValueError) as err:
            raise ValueError(f"the entry is not JSON: {err}") from err
        files.append_line(file, line)
    return seq


def remove(ctx: Context, seqs: set[int], *, app: str | None = None, idea: str | None = None,
           with_replies: bool = True) -> list[int]:
    """Take entries out (Take it back): `seqs`, and with `with_replies` every entry whose `in_reply_to`
    points, directly or through other removed entries, at one of them. Surviving lines are kept byte for byte.
    When the highest `seq` of the file is removed, a tombstone keeps it from being reused. Returns the
    seqs removed, in order."""
    key, _name, file, _owner_folder = _owner(ctx, app, idea)
    with ctx.lock(key):
        lines = _lines(file)
        parsed = [_parse(raw) for raw in lines]
        entries = {int(v["seq"]): v for v in parsed if v is not None and _live(v)}
        gone = {n for n in seqs if n in entries}
        if with_replies:
            grew = True
            while grew:
                grew = False
                for n, value in entries.items():
                    parent = value.get("in_reply_to")
                    if n not in gone and isinstance(parent, int) and not isinstance(parent, bool) \
                            and parent in gone:
                        gone.add(n)
                        grew = True
        if not gone:
            return []
        highest = max((int(v["seq"]) for v in parsed if v is not None), default=0)
        kept = [raw for raw, v in zip(lines, parsed) if v is None or not (_live(v) and int(v["seq"]) in gone)]
        if highest in gone:
            kept.append(json.dumps({"seq": highest, "removed": True}, separators=(",", ":")).encode("utf-8"))
        files.write_bytes(file, b"\n".join(kept) + b"\n")          # the kept lines, byte for byte
    return sorted(gone)


def move_idea(ctx: Context, old: str, new: str) -> bool:
    """An idea's key changed (it was edited): move `ideas\\timelines\\<old>.jsonl` to `<new>.jsonl`, under both
    keys' locks (taken in sorted order). Only when the old file is there and the new one isn't; True if moved."""
    old_key, _, src, _ = _owner(ctx, None, old)
    new_key, _, dst, _ = _owner(ctx, None, new)
    with contextlib.ExitStack() as locks:
        for key in sorted({old_key, new_key}):
            locks.enter_context(ctx.lock(key))
        if not src.is_file() or dst.exists():
            return False
        files.rename(src, dst)
        return True


def copy_idea(ctx: Context, key: str, app: str) -> list[int]:
    """The idea's conversation becomes the new app's (SPEC 3.3): `ideas\\timelines\\<key>.jsonl` is copied to
    `projects\\<app>\\timeline.jsonl` with its `seq` numbers and its removed-entry markers, under both keys' locks
    (taken in sorted order). The idea's file stays. The live seqs of the app's timeline; when that file is there
    already nothing is written, so a second copy adds nothing."""
    idea_key, _, src, _ = _owner(ctx, None, key)
    app_key, _, dst, _ = _owner(ctx, app, None)
    with contextlib.ExitStack() as locks:
        for name in sorted({idea_key, app_key}):
            locks.enter_context(ctx.lock(name))
        there = dst.exists()
        found = [(raw, value) for raw in _lines(dst if there else src) if (value := _parse(raw)) is not None]
        if found and not there:
            files.write_bytes(dst, b"\n".join(raw for raw, _value in found) + b"\n")
    return [int(value["seq"]) for _raw, value in found if _live(value)]


def drop_if_empty(ctx: Context, *, app: str | None = None, idea: str | None = None) -> bool:
    """Delete the timeline file when it holds no entry (Take it back, for a file the action made), under the
    timeline's lock so an append can't land between the check and the delete. True if it was deleted."""
    key, _name, file, _owner_folder = _owner(ctx, app, idea)
    with ctx.lock(key):
        if not file.is_file() or any(_live(_parse(raw)) for raw in _lines(file)):
            return False
        files.unlink(file)
        return True

