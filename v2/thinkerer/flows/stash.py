"""No covered file beside a terminal (G6 brief, step 114; SPEC 13 "Runs" and 3.5).

A `Read` rule holds a command back from nothing, and Ubuntu's sandbox hides only the exact spelling of a path, while
Windows' disk opens every one. So while a run with commands goes, the files its deny rules cover aren't in its folders:
each is renamed into `state\\stash\\<name>\\<number>` and renamed back afterwards. `list.json` there says where each one
was and is written before the first move, so that a pass that was killed is put right by the next one (`put_back`).

Nothing here copies or deletes a file of the user's, or writes over one: where a new file has the name of one that was
taken, both stay, and Needs you says where the old one is. Both ways hold the journal's lock.
"""
from __future__ import annotations

import contextlib
import os
import secrets
import time
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine import phases
from ..engine.patterns import data_patterns, is_data
from ..store import apps, attachments, files, history, ideas, journal, runs
from ..store import work as work_store
from . import reads

if TYPE_CHECKING:
    from ..context import Context
    from ..engine.phases import RunSpec
    from .needs import CopyData

STASH, LIST = "stash", "list.json"
LEFT_ALONE = 2 * 3600.0                 # as long as another process that lives keeps what it took out
NEW = "a new one with its name is there"
# all a run is given of a work's own folder: the rest is the program's, and no rule of the user's takes it away
PLACES = (("app",), ("repo",), (work_store.REQUESTS,), (".trial", "code"), (attachments.ATTACH,))


class Tracked(phases.CantStart):
    """Git keeps a covered file, so `git show` would show it: the app and how many, never a name."""


def _parts(path: Path) -> tuple[str, ...]:
    return tuple(os.path.normcase(part) for part in path.parts)


def _is_link(path: Path) -> bool:
    return path.is_symlink() or os.path.isjunction(path)


# ---- what is covered ---------------------------------------------------------------------------------------

def _places(ctx: Context, folder: Path) -> list[Path]:
    """Where to look in a folder a run is given: all of it, but in a work's folder only its code and attachments."""
    try:
        below = folder.resolve().relative_to(ctx.projects_dir.resolve()).parts
    except ValueError:
        return [folder]
    if len(below) == 3 and below[1].casefold() == "work" and below[2].casefold() != work_store.REQUESTS:
        return [folder.joinpath(*place) for place in PLACES]
    return [folder]


def _scan(folder: Path, place: Path, patterns: Sequence[str], app: str) -> Iterator[Path]:
    """The covered files and folders at and in `place`, by their names from `folder`; a covered folder is one, and no
    link is followed. CantStart for a link that is covered or in a covered folder, and for a folder that can't be
    listed."""
    def covers(path: Path) -> bool:
        return is_data(path.relative_to(folder).as_posix(), patterns)

    stack: list[tuple[Path, bool]] = []                     # (a folder to look into, whether a covered one holds it)

    def meet(path: Path, link: bool, is_folder: bool, inside: bool) -> Iterator[Path]:
        if link:                                            # what a rule says of the names behind it counts for it
            if inside or covers(path) or covers(path / "_"):
                raise phases.CantStart(f"{app}: a link stands where its rules cover, so no run with commands starts on it")
            return
        covered_now = not inside and covers(path)
        if covered_now:
            yield path
        if is_folder:
            stack.append((path, inside or covered_now))

    if place == folder:
        stack.append((folder, False))
    else:
        below = place.relative_to(folder).parts
        steps = (folder.joinpath(*below[:n]) for n in range(1, len(below) + 1))
        link = next((step for step in steps if _is_link(step)), None)
        if link is not None or os.path.lexists(place):
            yield from meet(link or place, link is not None, place.is_dir(), False)
    while stack:
        here, inside = stack.pop()
        try:
            with os.scandir(here) as found:
                entries = list(found)
        except OSError as err:
            if isinstance(err, FileNotFoundError) and here == folder:
                continue
            raise phases.CantStart(f"a folder of {app} can't be looked through, so no run with commands starts on it") from err
        for entry in entries:
            if entry.name.casefold() != ".git":
                link_here = entry.is_symlink() or entry.is_junction()
                yield from meet(Path(entry.path), link_here, not link_here and entry.is_dir(follow_symlinks=False), inside)


def _patterns(ctx: Context, app: str, work: str | None, folders: Sequence[Path]) -> list[tuple[Path, list[str]]]:
    deny = reads.run_deny(ctx, app, work, commands=True, folders=folders)
    return [(folder, data_patterns(deny, str(folder))) for folder in folders]


def covered(ctx: Context, app: str, work: str | None, folders: Sequence[Path]) -> list[Path]:
    """Every file and folder in `folders` that a deny rule or a never-read list of the app (and of this piece of work)
    covers: full paths, each once, none inside another. CantStart when that can't be known."""
    found: dict[tuple[str, ...], Path] = {}
    try:
        for folder, patterns in _patterns(ctx, app, work, folders):
            for place in _places(ctx, folder):
                for path in _scan(folder, place, patterns, app):
                    found[_parts(path)] = path
    except (reads.RulesUnreadable, apps.AppError, OSError, ValueError) as err:
        raise phases.CantStart(f"the rules of {app} can't all be applied, so no run with commands starts on it") from err
    return [path for key, path in sorted(found.items()) if not any(key[:n] in found for n in range(1, len(key)))]


def _repos(folders: Sequence[Path]) -> list[Path]:
    return list(dict.fromkeys(place for folder in folders for place in (folder, *(folder.joinpath(*p) for p in PLACES))
                              if os.path.lexists(place / ".git")))


def tracked(folders: Sequence[Path], paths: Sequence[Path]) -> list[Path]:
    """The files among `paths`, or in them, that git keeps, in each of `folders` and their code folders that is a
    repository. OSError when git doesn't say."""
    wanted = {_parts(path) for path in paths}
    out: list[Path] = []
    for repo in _repos(folders):
        for name in history.output(repo, "ls-files", "-z").decode("utf-8", errors="replace").split("\0"):
            if name:
                parts = _parts(repo / name)
                if any(parts[:n] in wanted for n in range(1, len(parts) + 1)):
                    out.append(repo / name)
    return out


def _in_history(ctx: Context, app: str, work: str | None, folders: Sequence[Path]) -> int:
    """How many covered files any commit of these folders' repositories added, the ones deleted since too: `git show` still
    has them. OSError or RulesUnreadable when that can't be told."""
    found: set[tuple[str, ...]] = set()
    for folder, patterns in _patterns(ctx, app, work, folders):
        for repo in _repos([folder]):
            names = history.output(repo, "log", "--all", "--no-renames", "--diff-filter=A", "--format=", "--name-only", "-z")
            for name in names.decode("utf-8", errors="replace").split("\0"):
                path = repo / name.strip("\n")
                if path != repo and is_data(path.relative_to(folder).as_posix(), patterns):
                    found.add(_parts(path))
    return len(found)


# ---- the stashes -------------------------------------------------------------------------------------------

def _stashes(ctx: Context) -> list[Path]:
    try:
        return sorted(p for p in (ctx.state / STASH).iterdir() if p.is_dir() and not _is_link(p))
    except FileNotFoundError:
        return []


def _record(stash: Path) -> dict[str, Any] | None:
    """A stash's list.json, `{pid, at, app, files: [{from, to, in, kept}]}`, or None when there is none that can be
    read: then nothing is put back by guess."""
    value = files.read_json(stash / LIST, None)
    return value if isinstance(value, dict) and {"pid", "at", "app", "files"} <= value.keys() else None


def _going(record: dict[str, Any]) -> bool:
    """Whether another process that lives took these out, and not long ago."""
    pid = record["pid"]
    return pid != os.getpid() and files.pid_alive(pid) and time.time() - record["at"] < LEFT_ALONE      # real time


def _used(ctx: Context, app: str, own: Path) -> bool:
    """Whether another process's run is on the app now: one of a lane, or one that has files of it out."""
    for stash in _stashes(ctx):
        record = _record(stash) if stash != own else None
        if record is not None and record["app"].casefold() == app.casefold() and _going(record):
            return True
    mine = {str(cur.get("run_id") or "") for lane in runs.LANES
            if (cur := runs.read_current(ctx, lane)) is not None and cur.get("pid") == os.getpid()}
    return any(run_id not in mine for run_id in runs.live_on(ctx, app))


def _drop(stash: Path) -> None:
    """A stash that holds nothing of the user's any more: its list, then the folder, which goes only when empty."""
    for path in (stash / LIST, *stash.glob(f"{LIST}.*.tmp")):
        files.unlink(path)
    with contextlib.suppress(OSError):
        stash.rmdir()


def _put(taken: Path, target: Path, root: Path) -> str | None:
    """One file or folder back where it was, or why not. `root`: the folder the run was given."""
    if os.path.lexists(target):
        return NEW
    below = target.relative_to(root).parts[:-1]
    if any(_is_link(root.joinpath(*below[:n])) for n in range(len(below) + 1)):
        return "a link stands where its folder was"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        files.rename(taken, target)
    except OSError as err:
        return f"it can't be moved there ({type(err).__name__})"
    return None


def _back(stash: Path) -> tuple[int, int]:
    """Put back what a stash's list names, the last taken first; the caller holds the journal's lock. (how many went
    back, how many newly couldn't). One that isn't in the stash was never taken, or is back already."""
    record = _record(stash)
    if record is None:
        return 0, 0
    left: list[dict[str, str]] = []
    back = new = 0
    for entry in reversed(record["files"]):
        taken = stash / entry["to"]
        if not os.path.lexists(taken):
            continue
        why = _put(taken, Path(entry["from"]), Path(entry["in"]))
        if why is None:
            back += 1
        else:
            new += "kept" not in entry
            left.append({**entry, "kept": why})
    left.reverse()
    kept = {**record, "pid": 0, "files": left}              # its run is over: what stays holds nobody up
    if not left:
        _drop(stash)
    elif kept != record:
        files.write_json(stash / LIST, kept)
    return back, new


def _lines(app: str, stash: Path, back: int, new: int) -> list[str]:
    out = [f"{app}: {back} files its rules cover are back where they were"] if back else []
    return out + ([f"{app}: {new} files couldn't go back and stay in {stash}"] if new else [])


def put_back(ctx: Context) -> list[str]:
    """Put back what a run that is over left out (a kill, a power cut, a place that was taken then); a line for each.
    OSError or files.Locked when it can't be done now."""
    if not _stashes(ctx):
        return []
    lines: list[str] = []
    with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):     # under it no stash is half made
        for stash in reversed(_stashes(ctx)):   # newest first: of two with one name, the later one gets the place
            record = _record(stash)
            if record is None:
                if all(p.suffix == ".tmp" for p in stash.iterdir()):    # killed before its list was there
                    _drop(stash)
            elif not _going(record) and not _used(ctx, record["app"], stash):
                lines += _lines(record["app"], stash, *_back(stash))
    return lines


def left_out(ctx: Context) -> list[Path]:
    """What couldn't go back, as it lies in its stash. All that is in one whose list can't be read."""
    out: list[Path] = []
    for stash in _stashes(ctx):
        record = _record(stash)
        if record is None:
            out += sorted(p for p in stash.iterdir() if p.name != LIST and p.suffix != ".tmp")
        else:
            out += [stash / e["to"] for e in record["files"] if "kept" in e and os.path.lexists(stash / e["to"])]
    return out


def alerts(ctx: Context) -> list[tuple[str, str]]:
    """(the stash's name, what Needs you says) for each stash something stayed in. No file is named."""
    out: list[tuple[str, str]] = []
    for stash, n in Counter(path.parent for path in left_out(ctx)).items():
        record = _record(stash)
        if record is None:
            text = f"{n} files are in {stash}, since the list of where they were can't be read"
        else:
            new = all(e.get("kept", NEW) == NEW for e in record["files"])
            why = "since new ones with their names were made" if new else "since they couldn't be moved back"
            text = f"{n} files of {record['app']} are in {stash}, {why}"
        out.append((stash.name, f"{text}: put back the ones you want."))
    return out


# ---- around a run ------------------------------------------------------------------------------------------

def new_name(ctx: Context) -> str:
    """A stash's name: the run's id isn't known yet."""
    return f"{int(ctx.clock())}-{secrets.token_hex(2)}"


def _take(ctx: Context, stash: Path, app: str, paths: Sequence[Path], folders: Sequence[Path]) -> None:
    """Move `paths` into the new folder `stash`, the list of them first. All or none: CantStart."""
    entries = [{"from": str(path), "to": str(n), "in": str(next(f for f in folders if path.is_relative_to(f)))}
               for n, path in enumerate(paths)]
    try:
        with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
            if _used(ctx, app, stash):
                raise phases.CantStart(f"another run is using {app}, so nothing its rules cover can be moved out of the way")
            stash.mkdir(parents=True)
            try:
                files.write_json(stash / LIST, {"pid": os.getpid(), "at": time.time(), "app": app, "files": entries})
                for entry in entries:
                    files.rename(entry["from"], stash / entry["to"])
            except OSError:
                _back(stash)
                if not (stash / LIST).exists():
                    _drop(stash)
                raise
    except (OSError, files.Locked) as err:
        raise phases.CantStart(f"{app}: what its rules cover couldn't be moved out of the way ({type(err).__name__}), so no "
                               "run with commands starts on it") from err


@contextmanager
def away(ctx: Context, name: str, app: str, work: str | None, folders: Sequence[Path]) -> Iterator[list[Path]]:
    """While this is entered, nothing that the rules of `app` (and `work`) cover is in `folders`; what was taken out,
    as its paths were. CantStart, with nothing moved, when that can't be done."""
    paths = covered(ctx, app, work, folders)
    try:
        kept = tracked(folders, paths) if paths else []
        # a strict app's data isn't shown by an old commit either; for another app what git tracks now is enough
        past = _in_history(ctx, app, work, folders) if not kept and reads.strict_app(ctx, app) else 0
    except (OSError, reads.RulesUnreadable, apps.AppError) as err:
        raise phases.CantStart(f"git didn't say which files of {app} it keeps, so no run with commands starts on it") from err
    if kept:
        raise Tracked(f"{app}: git keeps {len(kept)} files its rules cover, so no run with commands starts on it")
    if past:
        raise Tracked(f"{app}: earlier commits of its code hold {past} files its rules cover, so no run with commands starts on it")
    if not paths:
        yield []
        return
    stash = ctx.state / STASH / name
    _take(ctx, stash, app, paths, folders)
    try:
        yield paths
    finally:
        if (stash / LIST).exists():             # else `put_back` had it already
            try:
                with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
                    for line in _lines(app, stash, 0, _back(stash)[1]):     # only what couldn't go back is said
                        ctx.log.warning("%s", line)
            except (OSError, files.Locked) as err:      # the list stays, and `put_back` takes it from there
                ctx.log.warning("what %s's rules cover isn't back yet (%s)", app, type(err).__name__)


@contextmanager
def around(ctx: Context, spec: RunSpec) -> Iterator[None]:
    """One of `Hooks.around`. For a run with commands: what an earlier one left out goes back first, and on an app, what
    its rules cover is away while it goes. Nothing for any other run."""
    app, work = spec.meta.get("app"), spec.meta.get("work")
    if not reads.has_commands(spec):
        yield
        return
    try:
        for line in put_back(ctx):
            ctx.log.warning("%s", line)
    except (OSError, files.Locked) as err:          # those files are still out, so this run doesn't see them
        ctx.log.warning("what an earlier run left out isn't back yet (%s)", type(err).__name__)
    if not (isinstance(app, str) and app):
        yield
        return
    with away(ctx, new_name(ctx), app, work if isinstance(work, str) else None, [spec.cwd, *spec.add_dirs]):
        yield


# ---- a strict app with data in its folders (S033, N008) ----------------------------------------------------

def copy_data(ctx: Context) -> Iterable[CopyData]:
    """For Needs you: the data files, by name, in the folder of each strict app's approved work that isn't done, and in
    the app's copy. No run starts on those (`reads.guard`)."""
    from .needs import CopyData                             # needs imports this module
    said = {(p.app, p.stem): p.status for p in ideas.load_proposals(ctx)}
    found: dict[str, CopyData] = {}
    for work in work_store.all_work(ctx):
        if said.get((work.app, work.id)) != "APPROVED" or (work.progress and work.progress.state == "DONE"):
            continue
        for folder, where in ((work.dir, f"projects\\{work.app}\\work\\{work.id}"),
                              (ctx.copies / work.app, f"copies\\{work.app}")):
            if where in found or not folder.is_dir():
                continue
            try:
                names = reads.data_in(ctx, work.app, folder)        # [] for an app that isn't strict
            except (reads.RulesUnreadable, apps.AppError, OSError):
                continue                                            # Needs you says that itself
            if names:
                found[where] = CopyData(work.app, where, tuple(names))
    return list(found.values())
