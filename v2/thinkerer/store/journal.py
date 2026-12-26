"""The action journal behind "Take it back" (SPEC 5.10, E33; G2 brief, step 13).

An action is a user action that writes. `action()` copies what its declared paths hold into
`state\\actions\\<id>\\before\\`, runs the body, then records the `after` hashes, the folders it created and the
timeline entries it appended. `take_back()` puts it all back, but only while the work it queued has not begun and
nothing has changed since. `take_out()` (E65) puts back only the files of a message that turned out to be a plain
question, keeping its timeline entries; one a later action built on is marked `answered` and goes once that one does.
Timeline files are left out of the copies and the hashes: they are tracked only by the
`seq` numbers the action reports (`Action.appended`), and removed with `store.timeline.remove`.

Lock order: `journal`, then the file locks (timelines), then `git-*`. `files.lock` isn't re-entrant, so an
action's body never opens another action or calls `take_back`; a nested one raises `files.Locked` after
`LOCK_TIMEOUT`. Every write goes through `store.files`; git goes through `store.history`.
"""
from __future__ import annotations

import contextlib
import hashlib
import os
import re
import secrets
import shutil
import stat
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import files, history, runs, timeline

if TYPE_CHECKING:
    from ..context import Context

LOCK_TIMEOUT = 10.0                  # how long an action or take_back waits for the journal lock
KEEP_DAYS = 30
ORPHAN_AGE = 3600.0                  # a folder without action.json is a crash leftover after an hour
KIND_RE = re.compile(r"[a-z0-9_-]{1,40}")
ID_RE = re.compile(r"\d{8}-\d{6}-[a-z0-9_-]{1,40}-[0-9a-f]{4}")
HASH_RE = re.compile(r"[0-9a-f]{64}")


class JournalError(Exception):
    """Something Take it back refuses, in words the page can show."""


@dataclass
class Action:
    id: str
    kind: str
    label: str
    at: float
    app: str | None = None
    idea: str | None = None
    task: dict[str, Any] | None = None            # {"kind", "target"}: the work it queued, if any
    paths: list[str] = field(default_factory=list)            # data-relative, "/"-separated
    before: dict[str, str | None] = field(default_factory=dict)   # path -> sha256 before, None: no file
    after: dict[str, str | None] = field(default_factory=dict)
    created_dirs: list[str] = field(default_factory=list)
    timeline: list[dict[str, Any]] = field(default_factory=list)  # [{"app" | "idea": name, "seq": n}]
    answered: bool = False                        # a plain question that a later action built on (take_out)
    loosens_back: bool = False                    # taking it back would loosen a privacy rule: never offered
    tightens_back: bool = True                    # a rule: taking it back may forbid what a run now may, so runs end

    def appended(self, seq: int, *, app: str | None = None, idea: str | None = None) -> None:
        """Note a timeline entry this action appended (exactly one of `app` and `idea`)."""
        if (app is None) == (idea is None):
            raise ValueError("give exactly one of app and idea")
        if isinstance(seq, bool) or not isinstance(seq, int) or seq < 1:
            raise ValueError("seq is a positive whole number")
        self.timeline.append({"app": app, "seq": seq} if app is not None else {"idea": idea, "seq": seq})


# ---- small helpers -----------------------------------------------------------------------------

def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _norm(rel: str) -> tuple[str, ...]:
    return tuple(os.path.normcase(p) for p in Path(rel).parts)


def _overlap(a: str, b: str) -> bool:
    """Equal, or one an ancestor of the other, by whole path parts (case ignored on Windows)."""
    x, y = _norm(a), _norm(b)
    n = min(len(x), len(y))
    return x[:n] == y[:n]


def _is_timeline(rel: str) -> bool:
    """`projects\\<app>\\timeline.jsonl` or `ideas\\timelines\\<idea>.jsonl`."""
    parts = [p.lower() for p in rel.split("/")]
    if len(parts) == 3 and parts[0] == "projects" and parts[2] == "timeline.jsonl":
        return True
    return len(parts) == 3 and parts[0] == "ideas" and parts[1] == "timelines" and parts[2].endswith(".jsonl")


def _rel(ctx: Context, given: str | os.PathLike[str]) -> str:
    """A declared path as data-relative text with '/'; UnsafePath if it can't be one."""
    path = Path(given)
    if path.is_absolute():
        try:
            path = path.relative_to(ctx.data)
        except ValueError as err:
            raise files.UnsafePath(f"{given} is outside the data folder") from err
    elif "\\" in str(given) and os.sep != "\\":
        raise files.UnsafePath("backslash in path")
    text = path.as_posix().rstrip("/")
    files.safe(ctx.data, text)
    return text


def _check_rel(ctx: Context, rel: Any, what: str) -> str:
    """A recorded path, checked as strictly as a declared one; JournalError if it can't be trusted."""
    if not isinstance(rel, str) or not rel or "\\" in rel or rel != Path(rel).as_posix():
        raise JournalError(f"The journal's {what} has a path I won't use: {rel!r}")
    try:
        files.safe(ctx.data, rel)
    except files.UnsafePath as err:
        raise JournalError(f"The journal's {what} has an unsafe path ({rel}): {err}") from err
    return rel


def _rmtree(path: Path) -> None:
    def onexc(func: Callable[..., Any], name: str, _exc: BaseException) -> None:
        os.chmod(name, stat.S_IWRITE)
        func(name)
    for attempt in range(5):
        try:
            shutil.rmtree(path, onexc=onexc)
            return
        except FileNotFoundError:
            return
        except OSError:
            if attempt == 4:
                raise
            time.sleep(0.05)


def _rmdir(path: Path) -> bool:
    """Remove an empty folder (with Windows' brief retries); False if it isn't empty or isn't there."""
    for _ in range(5):
        try:
            path.rmdir()
            return True
        except FileNotFoundError:
            return False
        except PermissionError:
            time.sleep(0.05)
        except OSError:
            return False
    return False


def _restore(source: Path, target: Path) -> None:
    """Put a saved copy back as one atomic step (a copy beside the target, then renamed onto it), so a crash
    never leaves a half-written file."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{target.name}.{os.getpid()}.{secrets.token_hex(4)}.restore")
    try:
        shutil.copy2(source, tmp)
        files.rename(tmp, target)
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()


def _walk(ctx: Context, rel: str) -> tuple[list[str], list[str]]:
    """(files, folders) at or under `rel`, as data-relative names; timeline files are left out.

    Every entry is checked with `files.safe`, so a link or junction raises JournalError."""
    try:
        root = files.safe(ctx.data, rel)
    except files.UnsafePath as err:
        raise JournalError(f"{rel} is not a safe path: {err}") from err
    if not os.path.lexists(root):
        return [], []
    found_files: list[str] = []
    found_dirs: list[str] = []
    stack = [rel]
    while stack:
        current = stack.pop()
        full = ctx.data / current
        try:
            if files.safe(ctx.data, current) and full.is_file():
                if not _is_timeline(current):
                    found_files.append(current)
                continue
            found_dirs.append(current)
            names = sorted(os.listdir(full))
        except files.UnsafePath as err:
            raise JournalError(f"{current} is a link or can't be used: {err}") from err
        except OSError as err:
            raise JournalError(f"Can't read {current}: {err}") from err
        stack.extend(f"{current}/{name}" for name in names)
    return sorted(found_files), sorted(found_dirs)


# ---- recording ---------------------------------------------------------------------------------

def _action_dir(ctx: Context) -> Path:
    return ctx.state / "actions"


def _write(ctx: Context, act: Action) -> None:
    files.write_json(_action_dir(ctx) / act.id / "action.json", asdict(act))


@contextmanager
def action(ctx: Context, kind: str, label: str, paths: list[Any], *, app: str | None = None,
           idea: str | None = None, task: dict[str, Any] | None = None, loosens_back: bool = False,
           tightens_back: bool = True) -> Iterator[Action]:
    """Record one action: hold the journal lock for the whole `with` block and yield its `Action`.

    A body that raises leaves no journal (the exception goes on). Never nest actions (see the module note)."""
    if not isinstance(kind, str) or not KIND_RE.fullmatch(kind):
        raise ValueError(f"bad action kind: {kind!r}")
    if task is not None and not (isinstance(task.get("kind"), str) and isinstance(task.get("target"), str)):
        raise ValueError("a task is {'kind': text, 'target': text}")
    declared: list[str] = []
    for given in paths:
        rel = _rel(ctx, given)
        if rel not in declared:
            declared.append(rel)
    with ctx.lock("journal", timeout=LOCK_TIMEOUT):
        at = ctx.clock()
        newest = max((a.at for a in actions(ctx)), default=None)
        if newest is not None and at <= newest:
            at = newest + 0.001                      # the order of actions is strict, whatever the clock says
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(at))
        for _ in range(100):                         # 4 hex digits: a clash within one second is possible
            ident = f"{stamp}-{kind}-{secrets.token_hex(2)}"
            if not (_action_dir(ctx) / ident).exists():
                break
        else:
            raise JournalError("Couldn't find a free name for this action; try again")
        act = Action(id=ident, kind=kind, label=label, at=at, app=app,
                     idea=idea, task=dict(task) if task else None, paths=declared, loosens_back=loosens_back,
                     tightens_back=tightens_back)
        folder = _action_dir(ctx) / act.id
        try:
            existing_dirs = _snapshot_before(ctx, act, folder)
            yield act
            _record_after(ctx, act, existing_dirs)
            _write(ctx, act)
        except BaseException:
            _rmtree(folder)
            raise


def _snapshot_before(ctx: Context, act: Action, folder: Path) -> set[str]:
    """Copy what the declared paths hold into `before\\` and hash it; the folders that exist now."""
    (folder / "before").mkdir(parents=True, exist_ok=True)
    existing: set[str] = set()
    for rel in act.paths:
        found_files, found_dirs = _walk(ctx, rel)
        existing.update(found_dirs)
        if not found_files and not found_dirs:
            act.before[rel] = None
        for name in found_files:
            source = ctx.data / name
            target = files.safe(folder / "before", name)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            act.before[name] = _hash_file(source)
    return existing


def _record_after(ctx: Context, act: Action, existing_dirs: set[str]) -> None:
    created: set[str] = set()
    for rel in act.paths:
        found_files, found_dirs = _walk(ctx, rel)
        created.update(d for d in found_dirs if d not in existing_dirs)
        for name in found_files:
            act.after[name] = _hash_file(ctx.data / name)
    for key in act.before:
        act.after.setdefault(key, None)
    act.created_dirs = sorted(created)


# ---- reading -----------------------------------------------------------------------------------

def _hashes(value: Any) -> dict[str, str | None] | None:
    if not isinstance(value, dict):
        return None
    out: dict[str, str | None] = {}
    for key, digest in value.items():
        if not isinstance(key, str) or not (digest is None or (isinstance(digest, str) and HASH_RE.fullmatch(digest))):
            return None
        out[key] = digest
    return out


def _strings(value: Any) -> list[str] | None:
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return list(value)
    return None


def _load(folder: Path) -> Action | None:
    """The action in `folder\\action.json`, or None if it is missing, broken or doesn't fit its folder."""
    raw = files.read_json(folder / "action.json", None)
    if not isinstance(raw, dict):
        return None
    ident, at = raw.get("id"), raw.get("at")
    before, after = _hashes(raw.get("before")), _hashes(raw.get("after"))
    paths, created = _strings(raw.get("paths")), _strings(raw.get("created_dirs"))
    entries = raw.get("timeline")
    task = raw.get("task")
    if not (isinstance(ident, str) and ident == folder.name and ID_RE.fullmatch(ident)):
        return None
    if isinstance(at, bool) or not isinstance(at, (int, float)):
        return None
    if before is None or after is None or paths is None or created is None:
        return None
    if not (isinstance(entries, list) and all(
            isinstance(e, dict) and isinstance(e.get("seq"), int) and not isinstance(e.get("seq"), bool)
            and e["seq"] >= 1 and ("app" in e) != ("idea" in e)
            and isinstance(e.get("app", e.get("idea")), str) for e in entries)):
        return None
    if not (task is None or (isinstance(task, dict) and isinstance(task.get("kind"), str)
                             and isinstance(task.get("target"), str))):
        return None
    kind, label, app, idea = raw.get("kind"), raw.get("label"), raw.get("app"), raw.get("idea")
    if not (isinstance(kind, str) and isinstance(label, str)
            and (app is None or isinstance(app, str)) and (idea is None or isinstance(idea, str))):
        return None
    return Action(id=ident, kind=kind, label=label, at=float(at), app=app, idea=idea, task=task, paths=paths,
                  before=before, after=after, created_dirs=created, timeline=list(entries),
                  answered=raw.get("answered") is True,
                  loosens_back=raw.get("loosens_back", False) is not False,      # an odd value: the safer way
                  tightens_back=raw.get("tightens_back") is not False)           # and an older journal has none


def _order(act: Action) -> tuple[float, str]:
    return act.at, act.id


def actions(ctx: Context) -> list[Action]:
    """Every finished action, newest first by `(at, id)`; an unfinished folder is skipped."""
    root = _action_dir(ctx)
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return []
    found = [a for a in (_load(root / n) for n in names if (root / n).is_dir()) if a is not None]
    return sorted(found, key=_order, reverse=True)


def _find(ctx: Context, action_id: str) -> Action:
    if not isinstance(action_id, str):
        raise JournalError("That action isn't in the journal")
    try:
        folder = files.safe(_action_dir(ctx), action_id)
    except files.UnsafePath as err:
        raise JournalError(f"That is not an action id ({err})") from err
    if len(Path(action_id).parts) != 1:
        raise JournalError("That is not an action id")
    act = _load(folder) if folder.is_dir() else None
    if act is None:
        raise JournalError("That action isn't in the journal (it may already be taken back or cleared)")
    return act


def _began(ctx: Context, act: Action) -> float | None:
    """When the work of the action's task began (the earliest main-lane run since, or the run in flight)."""
    if act.task is None:
        return None
    times: list[float] = []
    for r in runs.load(ctx):
        started = r.get("started")
        if r.get("kind") == act.task["kind"] and r.get("target") == act.task["target"] \
                and r.get("lane", "main") == "main" and isinstance(started, (int, float)) \
                and not isinstance(started, bool) and started >= act.at:
            times.append(float(started))
    cur = runs.read_current(ctx, "main")
    if cur is not None and cur.get("kind") == act.task["kind"] and cur.get("target") == act.task["target"]:
        started = cur.get("started")
        if isinstance(started, (int, float)) and not isinstance(started, bool) and started >= act.at:
            times.append(float(started))
    return min(times) if times else None


def action_of(ctx: Context, seq: int, *, app: str | None = None, idea: str | None = None) -> Action | None:
    """The newest action that appended the entry `seq` to the app's or the idea's timeline (exactly one is given)."""
    if (app is None) == (idea is None):
        raise ValueError("give exactly one of app and idea")
    for act in actions(ctx):
        for entry in act.timeline:
            owned = (str(entry.get("app", "")).casefold() == app.casefold() if app is not None
                     else entry.get("idea") == idea)
            if owned and entry["seq"] == seq:
                return act
    return None


def _why_began(ctx: Context, act: Action) -> str | None:
    began = _began(ctx, act)
    if began is None:
        return None
    return f"Its work began at {time.strftime('%H:%M', time.localtime(began))}; write what you want instead"


BUILT_ON = "A later change built on it"
ASK_AGAIN = "Use the switch on About: it says what changes."


def _built_on(ctx: Context, act: Action) -> bool:
    return any(other.id != act.id and _order(other) > _order(act)
               and any(_overlap(a, b) for a in act.paths for b in other.paths) for other in actions(ctx))


def _why_not(ctx: Context, act: Action) -> str | None:
    if act.loosens_back:
        return ASK_AGAIN
    why = _why_began(ctx, act)
    if why:
        return why
    if _built_on(ctx, act):
        return BUILT_ON
    cur = runs.read_current(ctx, "reply")
    if cur is not None:
        pid = cur.get("pid")
        if isinstance(pid, int) and not isinstance(pid, bool) and files.pid_alive(pid) and (
                (act.app is not None and act.app == cur.get("app"))
                or (act.idea is not None and act.idea == cur.get("target"))):
            return "A reply is being written; try again in a moment"
    return None


def can_take_back(ctx: Context, action_id: str) -> tuple[bool, str]:
    """(True, "") or (False, why, in plain words)."""
    try:
        why = _why_not(ctx, _find(ctx, action_id))
    except JournalError as err:
        return False, str(err)
    return (False, why) if why else (True, "")


# ---- taking it back ----------------------------------------------------------------------------

def _check_record(ctx: Context, act: Action, folder: Path) -> None:
    """Every recorded path is safe and under a declared one, and every `before` copy is intact."""
    declared = [_check_rel(ctx, p, "paths") for p in act.paths]
    for what, names in (("before", list(act.before)), ("after", list(act.after)),
                        ("created folders", act.created_dirs)):
        for name in names:
            _check_rel(ctx, name, what)
            if not any(_overlap(name, d) and len(_norm(name)) >= len(_norm(d)) for d in declared):
                raise JournalError(f"The journal's {what} names {name}, which the action didn't declare")
    for entry in act.timeline:                    # before anything is touched: each owner is one plain name
        try:
            timeline.path(ctx, app=entry.get("app"), idea=entry.get("idea"))
        except (files.UnsafePath, ValueError) as err:
            raise JournalError(f"The journal's timeline entries name an owner I won't use: {err}") from err
    for name, digest in act.before.items():
        if digest is None:
            continue
        try:
            copy = files.safe(folder / "before", name)
        except files.UnsafePath as err:
            raise JournalError(f"The copy of {name} can't be used: {err}") from err
        if not copy.is_file() or _hash_file(copy) != digest:
            raise JournalError(f"The saved copy of {name} is missing or has changed")


def _changed_since(ctx: Context, act: Action) -> list[str]:
    """Files whose current state isn't what the action left, or that appeared under a declared folder."""
    changed: list[str] = []
    made = {os.path.normcase(d) for d in act.created_dirs}
    for name in sorted({*act.before, *act.after}):
        full = ctx.data / name
        now = _hash_file(full) if full.is_file() else None
        # a folder or a link where the action left no file (and made no folder) is a change too
        if now != act.after.get(name) or (now is None and os.path.lexists(full)
                                          and os.path.normcase(name) not in made):
            changed.append(name)
    known = {n for n, d in act.after.items() if d is not None}
    for rel in act.paths:
        found_files, found_dirs = _walk(ctx, rel)
        for name in found_files:
            if name not in known and name not in changed:
                changed.append(name)
        for name in found_dirs:                  # a folder the action made holds only folders it made
            if os.path.normcase(name) not in made and name not in changed and any(
                    _overlap(name, d) and len(_norm(name)) >= len(_norm(d)) for d in act.created_dirs):
                changed.append(name)
    return sorted(changed)


def _timeline_owner(rel: str) -> tuple[str | None, str | None]:
    """(app, idea) of a timeline file's data-relative name."""
    parts = rel.split("/")
    return (parts[1], None) if parts[0].lower() == "projects" else (None, parts[2][:-len(".jsonl")])


def take_back(ctx: Context, action_id: str) -> list[str]:
    """Put everything the action changed back; the data-relative files restored or removed.

    JournalError (nothing touched) if it can't be taken back or a file changed since."""
    with ctx.lock("journal", timeout=LOCK_TIMEOUT):
        act = _find(ctx, action_id)
        why = _why_not(ctx, act)
        if why:
            raise JournalError(why)
        folder = _action_dir(ctx) / act.id
        _check_record(ctx, act, folder)
        changed = _changed_since(ctx, act)
        if changed:
            raise JournalError(CHANGED + ", ".join(changed))
        done = _put_files_back(ctx, act, folder)
        unstopped = False
        # what was allowed may not be any more: a run that is going ends
        if act.app and (act.kind == "privacy" or (act.kind == "rule" and act.tightens_back)):
            try:
                runs.stop_live(ctx, act.app, runs.PRIVATE if act.kind == "privacy" else runs.TAKEN_BACK)
            except OSError:
                unstopped = True
        touched = _remove_entries(ctx, act)
        _remove_created(ctx, act, touched)
        _rmtree(folder)
        _commit(ctx, f"Took back: {act.label}", act, touched)
        _take_out_answered(ctx)
        if unstopped:
            raise JournalError("Taken back, but a run that is going couldn't be asked to stop.")
        return sorted(done)


CHANGED = "Changed since, so I won't touch it: "


def _put_files_back(ctx: Context, act: Action, folder: Path) -> list[str]:
    """The action's new files removed and its saved copies put back; the data-relative names."""
    done: list[str] = []
    for name, digest in sorted(act.after.items()):
        if digest is not None and act.before.get(name) is None:
            files.unlink(ctx.data / name)
            done.append(name)
    for name, digest in sorted(act.before.items()):
        if digest is not None:
            _restore(files.safe(folder / "before", name), ctx.data / name)
            done.append(name)
    return done


# ---- taking an answered question out (E65) ------------------------------------------------------

def take_out(ctx: Context, action_id: str) -> tuple[list[str], str]:
    """Put back the files of a message that was only a question, keeping every timeline entry: (the actions taken out,
    this one first, "") or ([], why not). Refused, with nothing touched, once its work began or a file changed since; one a
    later action built on is marked `answered` and is taken out when that one is. A live reply is no reason to refuse."""
    with ctx.lock("journal", timeout=LOCK_TIMEOUT):
        try:
            why = _take_out(ctx, _find(ctx, action_id))
        except JournalError as err:
            return [], str(err)
        return ([], why) if why else ([action_id, *_take_out_answered(ctx)], "")


def _take_out(ctx: Context, act: Action) -> str:
    """`take_out` with the journal lock held: "" when it was taken out, else why not. JournalError for a bad record."""
    why = ASK_AGAIN if act.loosens_back else _why_began(ctx, act)
    if why:
        return why
    if _built_on(ctx, act):
        if not act.answered:
            act.answered = True
            _write(ctx, act)
        return BUILT_ON
    folder = _action_dir(ctx) / act.id
    _check_record(ctx, act, folder)
    changed = _changed_since(ctx, act)
    if changed:
        return CHANGED + ", ".join(changed)
    _put_files_back(ctx, act, folder)
    for rel in sorted(act.created_dirs, key=lambda r: len(_norm(r)), reverse=True):
        _rmdir(files.safe(ctx.data, rel))          # only an empty one goes: a timeline stays
    _rmtree(folder)
    if act.paths:
        _commit(ctx, f"Only a question, so taken out: {act.label}", act, [])
    return ""


def _take_out_answered(ctx: Context) -> list[str]:
    """Each action marked `answered` that nothing builds on any more, newest first. One that can't be taken out is left
    as it is."""
    out: list[str] = []
    for act in actions(ctx):
        if not act.answered:
            continue
        try:
            if not _take_out(ctx, act):
                out.append(act.id)
        except (JournalError, OSError, ValueError, files.Locked) as err:
            ctx.log.warning("an answered question's files were left (%s: %s)", type(err).__name__, err)
    return out


def _remove_entries(ctx: Context, act: Action) -> list[Path]:
    owners: dict[tuple[str, str], set[int]] = {}
    for entry in act.timeline:
        key = ("app", entry["app"]) if "app" in entry else ("idea", entry["idea"])
        owners.setdefault(key, set()).add(int(entry["seq"]))
    touched: list[Path] = []
    for (who, name), seqs in sorted(owners.items()):
        app, idea = (name, None) if who == "app" else (None, name)
        timeline.remove(ctx, seqs, app=app, idea=idea, with_replies=True)
        touched.append(timeline.path(ctx, app=app, idea=idea))
    return touched


def _remove_created(ctx: Context, act: Action, touched: list[Path]) -> None:
    for rel in act.created_dirs:                         # a timeline left empty in a folder the action made
        folder = ctx.data / rel
        if not folder.is_dir():
            continue
        for child in sorted(os.listdir(folder)):
            name = f"{rel}/{child}"
            if _is_timeline(name) and (folder / child).is_file():
                app, idea = _timeline_owner(name)
                try:
                    dropped = timeline.drop_if_empty(ctx, app=app, idea=idea)
                except (files.UnsafePath, ValueError):        # not a timeline a name can own: left as it is
                    continue
                if dropped and folder / child not in touched:
                    touched.append(folder / child)
    for rel in sorted(act.created_dirs, key=lambda r: len(_norm(r)), reverse=True):
        _rmdir(files.safe(ctx.data, rel))


def _commit(ctx: Context, message: str, act: Action, touched: list[Path]) -> None:
    by_repo: dict[str, list[Path | str]] = {}
    for path in [*(ctx.data / p for p in act.paths), *touched]:
        repo = history.repo_of(ctx, path)
        if repo is not None and path not in by_repo.setdefault(repo, []):
            by_repo[repo].append(path)
    for repo, paths in by_repo.items():
        history.commit(ctx, repo, message, paths)


# ---- clearing out ------------------------------------------------------------------------------

def prune(ctx: Context, now: float) -> int:
    """Delete the journals of actions whose work began more than 30 days before `now`, and crash leftovers
    (a folder without action.json) older than an hour. An action whose work never began is kept. A folder whose
    action.json is there but can't be read goes after 30 days. Folder ages are by the real clock, never `now`;
    links and junctions are skipped."""
    root = _action_dir(ctx)
    removed = 0
    with ctx.lock("journal", timeout=LOCK_TIMEOUT):
        try:
            names = sorted(os.listdir(root))
        except OSError:
            return 0
        real = time.time()                       # file times are the OS's: never compared with an injected `now`
        for name in names:
            folder = root / name
            if folder.is_symlink() or folder.is_junction() or not folder.is_dir():
                continue
            act = _load(folder)
            if act is None:
                # no action.json: a crash leftover after an hour; one that is there but can't be read still
                # holds the user's backups, so it waits out the 30 days like any other journal
                limit = ORPHAN_AGE if not (folder / "action.json").exists() else KEEP_DAYS * 86400.0
                try:
                    old = real - folder.stat().st_mtime > limit     # real time: `real` is time.time()
                except OSError:
                    continue
                if old:
                    _rmtree(folder)
                    removed += 1
                continue
            began = _began(ctx, act)
            if began is not None and now - began > KEEP_DAYS * 86400.0:
                _rmtree(folder)
                removed += 1
    return removed
