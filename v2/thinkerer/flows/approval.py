"""What the user decides about a proposal (SPEC 3.3, 5.10; G5 brief, step 36): approve, reject, ask for changes, the
half-done or hand-made approvals the next pass carries out, and a work's code folder. v1's `lab.setup_item`. The flow
"proposal" offers these names as its own.

A decision from the page is one journal action with one timeline entry, so it can be taken back until its work began.
Approving a new app (SPEC 3.3): `app.json` with `approving`, then copies only (never a move), then the inbox line's link,
then the originals in `ideas\\` go, and `approving` is cleared last: `finish` runs the same steps again from any point and
ends in the same files. A proposal about an app gets its work in that app, and its status last. The idea's timeline stays.
A new app whose proposal or idea's conversation names a strict app starts strict, before anything is copied into it; no
new app is approved while `projects.toml` can't be read, since which apps are private isn't known then.

A mark in `state\\` (no run writes there) says that a work is being made; the next pass finishes what a power cut left of
it, and tries again on each pass until it can. The next decision about the same proposal takes it away first (`_before`).

A run never decides: `finish` carries out a `Status: APPROVED` it finds in a file only when the newest decision noted
for that proposal is the user's approval, and sets any other back to PROPOSED.
"""
from __future__ import annotations

import contextlib
import io
import json
import math
import os
import re
import secrets
import shutil
import stat
import tarfile
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine import phases
from ..store import apps, attachments, files, history, ideas, journal, timeline
from ..store import work as work_store
from . import pictures, rules

if TYPE_CHECKING:
    from ..context import Context

BECOMES = ("page", "windows", "android")
APPROVABLE = ("PROPOSED", "REJECTED")          # a rejected one can be approved after all
NOT_WAITING = "That proposal isn't waiting for you any more."
CANT_EDIT = "That proposal's name can't be edited here."
SETTING_UP = "The app is being set up; it will be ready at the next check."
NO_NOTE = "Write what should change: the revision works from your note."
NAME_TRIES = 5
SHOWN_IN_LABEL = 60
STEM = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}")      # what a lock, a timeline and a folder can all be named
HALF = "approval.json"                         # state\approval.json: the approval into an app that is being written (`_Half`)
HALF_LEFT = "An approval that was cut short is still being put right; try again in a moment."
HALF_OTHER = ("The approval of {name} was cut short and can't be finished yet, so no other work can be set up now. Try again "
              "in a moment, or answer {name} once more: that takes away what is left of it.")
MAKING = "making"                              # state\making\: a code folder until it is whole; no run reads there
GIT_TIMEOUT = 600.0
# Installed packages and caches, never part of a work's history (v1's lab.PACKAGE_EXCLUDES, with buildenv.CACHE). What
# the project itself tracks is in the baseline all the same.
PACKAGE_EXCLUDES = (".venv/", "venv/", "node_modules/", "__pycache__/", "*.pyc", ".pytest_cache/", ".mypy_cache/",
                    ".ruff_cache/", ".tox/", ".coverage", "htmlcov/", ".build-cache/", ".gradle/", ".kotlin/")
EXCLUDE_MARK = "# idea thinkerer: installed packages and caches"


class SettingUp(OSError):
    """An approval that stopped halfway: the next pass finishes it."""

    def __init__(self) -> None:
        super().__init__(SETTING_UP)


class _NameTaken(Exception):
    """Another approval took the app's name before this one wrote anything."""


@dataclass(frozen=True)
class _Marker:
    """`app.json`'s "approving": all that the rest of an approval needs."""
    proposal: str                   # the stem
    idea_key: str
    line: str                       # the inbox line; "" when it has none
    note: str
    day: str
    forms: list[str]
    at: float
    copied: bool = False            # everything is in the app: what is left is the link and the originals
    strict_from: list[str] = field(default_factory=list)        # the strict apps its words name


@dataclass(frozen=True)
class _Half:
    """`state\\approval.json`: an approval into an app that has begun and hasn't ended, and what was there before it."""
    app: str
    stem: str
    key: str
    note: str
    made: bool                      # the work's folder is this approval's own
    item: bool                      # ... or was there, with its item.json
    after: int                      # the newest entry of the app's conversation then
    was: str = "PROPOSED"           # the proposal's status then: another one is a later word of the user's


# ---- small things -----------------------------------------------------------------------------

def becomes(text: str) -> list[str]:
    """E42: what the app becomes, from the proposal's `Becomes:` field; ["page"] when it says nothing usable (B001)."""
    said = ideas.split_head(text)[1].get("Becomes", "")
    words = (part.strip(" .`*").lower() for part in re.split(r"[,;+]|\band\b", said))
    return list(dict.fromkeys(w for w in words if w in BECOMES)) or ["page"]


def rewrite(ctx: Context, path: Path, change: Callable[[str], str]) -> None:
    """`change` the proposal's text in the file's own style, under its lock; nothing is written when it is the same."""
    with ctx.lock(f"proposal-{path.stem}"):
        text, newline = files.read_doc(path)
        changed = change(text)
        if changed != text:
            files.write_doc(path, changed, newline)


def see_waiting(ctx: Context, name: str) -> None:
    """Note the proposal as seen waiting, so an answer given before the next pass is still a change from PROPOSED."""
    seen = ideas.load_seen(ctx)
    entry = seen.get(name)
    if not (isinstance(entry, dict) and entry.get("status") == "PROPOSED"):
        seen[name] = {"status": "PROPOSED", "since": ctx.clock()}
        ideas.save_seen(ctx, seen)


def _day(ctx: Context) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ctx.clock()))


def _note(note: str) -> str:
    note = note.strip()
    if len(note) > ideas.MAX_TEXT:
        raise ideas.IdeaError(f"The note is too long (over {ideas.MAX_TEXT} characters).")
    return note


def _commit(ctx: Context, message: str, paths: Sequence[Path]) -> None:
    """One history commit in each repository these paths are in."""
    by_repo: dict[str, list[Path | str]] = {}
    for path in paths:
        if repo := history.repo_of(ctx, path):
            by_repo.setdefault(repo, []).append(path)
    for repo, found in by_repo.items():
        history.commit(ctx, repo, message, found)


def _half_done(ctx: Context) -> dict[str, dict[str, Any]]:
    """{app: its "approving"} of every approval that isn't finished."""
    return {app.name: app.approving for app in apps.apps(ctx, sync=False) if app.approving is not None}


def _waiting(ctx: Context, stem: str, statuses: Sequence[str]) -> ideas.Proposal:
    """The proposal `stem`, when the user can decide it now; IdeaError otherwise (one half approved can't be)."""
    if not STEM.fullmatch(stem):
        raise ideas.IdeaError(CANT_EDIT)
    found = ideas.find_proposal(ctx, stem)
    if found is None or found.status not in statuses \
            or any(mark.get("proposal") == stem for mark in _half_done(ctx).values()):
        raise ideas.IdeaError(NOT_WAITING)
    return found


def _idea_of(ctx: Context, p: ideas.Proposal) -> tuple[str, str]:
    """(the idea's inbox line, "" when it has none; its key, else the proposal's stem)."""
    line = next((x for x, entry in ideas.links(ctx).items()
                 if isinstance(entry, dict) and entry.get("proposal") == p.name), None)
    if line is None and p.inbox_line:               # the field gives a line back without its outer quotes
        line = next((x for x in ideas.load_inbox(ctx) if x.strip('"') == p.inbox_line), p.inbox_line)
    return (line, ideas.idea_key(line)) if line else ("", p.stem)


# ---- files of ideas\ that go into an app (no link is ever followed) ----------------------------

def _is_link(path: Path) -> bool:
    return path.is_symlink() or os.path.isjunction(path)


def _inside(folder: Path) -> tuple[list[Path], list[Path]]:
    """(the files, the folders, the deepest last) in `folder`; links and junctions are left alone."""
    found: list[Path] = []
    folders = [folder]
    for here in folders:                                    # the list grows as it is walked
        with os.scandir(here) as entries:
            for entry in entries:
                if entry.is_symlink() or entry.is_junction():
                    continue
                (folders if entry.is_dir(follow_symlinks=False) else found).append(Path(entry.path))
    return sorted(found), folders


def _remove_folder(folder: Path, keep: Sequence[str] = (), last: str = "") -> None:
    """Remove a folder's files one by one (`files.unlink`), `last` after the others and those in `keep` (at its top)
    not at all, then the folders left empty."""
    if _is_link(folder) or not folder.is_dir():
        return
    found, folders = _inside(folder)
    for file in sorted(found, key=lambda f: f == folder / last):
        if not (file.parent == folder and file.name in keep):
            files.unlink(file)
    for here in reversed(folders):
        with contextlib.suppress(OSError):
            here.rmdir()


def _sources(ctx: Context, stem: str, key: str) -> list[Path]:
    """The attachments of a proposal: its own folder, and the idea's when something is still there."""
    return [attachments.folder(ctx, idea=name) for name in dict.fromkeys((stem, key))]


def _copy_attachments(sources: Sequence[Path], dest: Path) -> None:
    """Copy what is attached into `dest`, under the same names, the list last: run again, it writes the same files.
    Not `attachments.merge`, which copies before it writes its list, so a second run would leave "a (2)"."""
    entries: list[dict[str, Any]] = []
    taken: set[str] = set()
    for source in sources:
        if _is_link(source) or not source.is_dir():
            continue
        listed = {str(e["name"]): e for e in attachments.load(source)}
        there = sorted(n for n in os.listdir(source) if n not in (attachments.INDEX, attachments.NOTES))
        for top in [*(n for n in listed if n in there), *(n for n in there if n not in listed)]:
            item = source / top
            if _is_link(item):
                continue
            name = attachments.safe_name(top, taken) if top.lower() in {t.lower() for t in taken} else top
            taken.add(name)
            if item.is_dir():
                for file in _inside(item)[0]:
                    target = files.safe(dest, f"{name}/{file.relative_to(item).as_posix()}")
                    files.write_bytes(target, file.read_bytes())
            else:
                files.write_bytes(files.safe(dest, name), item.read_bytes())
            if top in listed:
                entries.append({**listed[top], "name": name})
    if entries:
        attachments.save(dest, entries)


def _remove_attachments(ctx: Context, folder: Path) -> None:
    """The originals of what was copied. A list that can't be read was not copied: it and its notes stay."""
    with ctx.lock(attachments.lock_key(ctx, folder)):
        index = folder / attachments.INDEX
        unread = index.exists() and not isinstance(files.read_json(index, None), list)
        _remove_folder(folder, keep=(attachments.INDEX, attachments.NOTES) if unread else (), last=attachments.INDEX)


# ---- the parts of an approval -----------------------------------------------------------------

def _work(ctx: Context, app: str, stem: str, text: str, newline: str, kind: str, at: float,
          forms: Sequence[str] | None, sources: Sequence[Path]) -> None:
    """v1's `setup_item` up to the code folder, which the work's first run makes (`code_folder`). `item.json` is
    written last, and never over one that is there."""
    folder = work_store.work_dir(ctx, app, stem)
    files.write_doc(folder / phases.PROPOSAL, text, newline)
    if forms is not None:
        files.write_json(folder / phases.FORM_CHOICE, {"chosen": list(forms)})
    _copy_attachments(sources, folder / attachments.ATTACH)
    if not (folder / work_store.ITEM).exists():
        work_store.save_item(folder, {"id": stem, "app": app, "proposal": f"{stem}.md", "created": at, "kind": kind,
                                      "project": app if kind == "repo" else None, "step_bases": {}, "last_run": None})


def _entry(ctx: Context, app: str, stem: str, title: str, note: str, act: journal.Action | None,
           private: str = "") -> int | None:
    """The approval in the app's conversation, once; its seq, None when it is there already."""
    if any(e.get("approves") == stem for e in timeline.read(ctx, app=app)):
        return None
    text = f"Approved \"{title}\"." + (f" {note}" if note else "") + (f"\n{private}" if private else "")
    seq = timeline.append(ctx, {"who": "you", "kind": "decision", "text": text, "approves": stem}, app=app)
    if act is not None:
        act.appended(seq, app=app)
    return seq


def _texts(value: Any) -> list[str]:
    """Every text in a JSON value."""
    if isinstance(value, dict):
        return [t for found in value.values() for t in _texts(found)]
    if isinstance(value, list):
        return [t for found in value for t in _texts(found)]
    return [value] if isinstance(value, str) else []


def _said_in(path: Path) -> list[str]:
    """Every text in a JSON file; one that can't be read, as it is; [] when it isn't there."""
    if not path.is_file():
        return []
    text = files.read_bytes(path).decode("utf-8-sig", "replace")
    try:
        return _texts(json.loads(text))
    except (ValueError, RecursionError):
        return [text]


def _wished(ctx: Context, key: str) -> list[str]:
    """What the idea's wishes say: the points, the user's answers."""
    return _said_in(files.safe(ctx.data, f"ideas/wishes/{key}.json"))


def _attached(sources: Sequence[Path]) -> list[str]:
    """The names of the attached files and folders, and what their list says of them: the user's notes, where each came from."""
    names: list[str] = []
    for source in sources:
        if _is_link(source) or not source.is_dir():
            continue
        found, folders = _inside(source)
        names += [path.name for path in (*found, *folders[1:]) if path.name not in (attachments.INDEX, attachments.NOTES)]
        names += _said_in(source / attachments.INDEX)
    return names


def _strict_named(ctx: Context, said: Sequence[str]) -> list[str]:
    """The strict apps that `said` names, by name or title as a whole word in any form: unlike `apps_named`, no backticks
    are asked for, since a wrong hit only makes a new app private. One whose rules can't be read is strict, and so is one
    known by its rules.json alone. While which apps are strict isn't known, every app that is named counts."""
    from . import learn                     # its imports lead back to this module
    text = "\n".join(said)
    try:
        return learn.strict_named(ctx, text)
    except ValueError:
        folded = rules.folded(text)
        return [app.name for app in apps.apps(ctx, sync=False)
                if rules.said_in(folded, app.name) or rules.said_in(folded, app.title)]


def _private_like(ctx: Context, names: Sequence[str]) -> str:
    """What a new app's conversation says about why it is strict; "" when it isn't."""
    if not names:
        return ""
    titles = [found.title if (found := apps.load_app(ctx, name)) else name for name in names]
    like = " and ".join([", ".join(titles[:-1]), titles[-1]] if len(titles) > 1 else titles)
    which = "those apps" if len(titles) > 1 else "that app"
    return (f"It is private like {like}, because its proposal or conversation names {which}; "
            "the Strict switch on About changes that.")


def _start(ctx: Context, name: str, p: ideas.Proposal, line: str, key: str, note: str,
           forms: Sequence[str] | None) -> None:
    """The new app's `app.json`, marked "approving": the approval has begun."""
    text = files.read_doc(ideas.proposal_path(ctx, p.stem))[0]
    talk = [str(entry.get("text") or "") for entry in timeline.read(ctx, idea=key)]     # copied into the app too
    said = [text, line, note, *talk, *_wished(ctx, key), *_attached(_sources(ctx, p.stem, key))]
    marker = _Marker(p.stem, key, line, note, _day(ctx), list(forms if forms is not None else becomes(text)),
                     ctx.clock(), strict_from=_strict_named(ctx, said))
    private = {"strict_from": marker.strict_from} if marker.strict_from else {}      # stays for good (step 43)
    picture = pictures.picked(ideas.split_head(text)[1].get("Picture", ""))
    folder = apps.app_dir(ctx, name)
    try:
        apps.save_app(ctx, {"name": name, "title": p.title, "kind": "built_here", "created": marker.at,
                            "from": [p.stem], "folder": None, "picture": picture or None, **private,
                            "approving": asdict(marker)})
    except BaseException:
        with contextlib.suppress(OSError):
            folder.rmdir()                          # only an empty one goes, or the name would look taken
        raise


def _marker(value: Any) -> _Marker:
    """`app.json`'s "approving"; ValueError for one that can't be used."""
    try:
        marker = _Marker(**value)
    except TypeError as err:
        raise ValueError("its approving mark can't be read") from err
    texts = (marker.proposal, marker.idea_key, marker.line, marker.note, marker.day)
    if not (all(isinstance(t, str) for t in texts) and STEM.fullmatch(marker.proposal)
            and STEM.fullmatch(marker.idea_key) and isinstance(marker.forms, list)
            and all(f in BECOMES for f in marker.forms) and isinstance(marker.at, (int, float))
            and not isinstance(marker.at, bool) and math.isfinite(marker.at)
            and isinstance(marker.strict_from, list) and all(isinstance(n, str) for n in marker.strict_from)):
        raise ValueError("its approving mark can't be read")
    return marker


def _copy_into_app(ctx: Context, name: str, m: _Marker, sources: Sequence[Path],
                   act: journal.Action | None) -> _Marker:
    """SPEC 3.3 step 3: copies only, each written the same way again. The mark, completed with the strict apps a message
    written since the start names."""
    from . import wishes                    # wishes imports the flow that imports this module
    app = apps.app_dir(ctx, name)
    stem = m.proposal
    if m.strict_from:
        rules.start_strict(ctx, name, m.at, "approval")         # first: what follows may hold what was read there
    text, newline = files.read_doc(ideas.proposal_path(ctx, stem))
    approved = ideas.decide(text, "APPROVED", m.note, m.day)
    files.write_doc(app / "proposals" / f"{stem}.md", approved, newline)
    for seq in timeline.copy_idea(ctx, m.idea_key, name):
        if act is not None:
            act.appended(seq, app=name)
    kept = files.safe(ctx.data, f"ideas/wishes/{m.idea_key}.json")
    if kept.is_file():
        files.write_bytes(app / "wishes.json", kept.read_bytes())
        found = wishes.load(ctx, m.idea_key)
        if found is not None and found.suggestions:             # step 112 reads them
            files.write_json(app / "suggestions.json", [
                {"id": f"s{n}", "text": said, "source": "guess", "now": None, "later": None, "dearer": False,
                 "rests_on": "one of the five guesses", "state": "open", "reason": None, "at": m.at}
                for n, said in enumerate(found.suggestions, 1)])
    _copy_attachments(sources, app / attachments.ATTACH)
    _work(ctx, name, stem, approved, newline, "app", m.at, m.forms, sources)
    title = ideas.parse_proposal(f"{stem}.md", text).title
    said = [*_texts(timeline.read(ctx, app=name)), *_attached(sources)]    # once more: written since the start counts
    late = [found for found in _strict_named(ctx, said)
            if found.casefold() != name.casefold() and found not in m.strict_from]
    if late:
        m = replace(m, strict_from=[*m.strict_from, *late])
        rules.start_strict(ctx, name, m.at, "approval")
        data = files.read_json(app / "app.json", {})
        apps.save_app(ctx, {**data, "strict_from": m.strict_from, "approving": asdict(m)})
    _entry(ctx, name, stem, title, m.note, act, _private_like(ctx, m.strict_from))
    return m


def _set_up(ctx: Context, name: str, act: journal.Action | None) -> list[Path]:
    """SPEC 3.3 steps 3 to 6 of an approval marked in `app.json`, from wherever it stopped; the paths it is about."""
    record = apps.app_dir(ctx, name) / "app.json"
    data = files.read_json(record, {})
    m = _marker(data.get("approving"))
    sources = _sources(ctx, m.proposal, m.idea_key)
    original = ideas.proposal_path(ctx, m.proposal)
    answers = files.safe(ctx.data, f"ideas/wishes/{m.idea_key}.json")
    drawings = files.safe(ctx.data, f"ideas/wishes/{m.idea_key}")
    with ctx.lock(f"wishes-{m.idea_key}"):
        if not m.copied:
            m = _copy_into_app(ctx, name, m, sources, act)
            if m.strict_from:
                data["strict_from"] = m.strict_from
            apps.save_app(ctx, {**data, "approving": asdict(replace(m, copied=True))})
        if problem := ideas.links_problem(ctx):             # linking would start the file anew
            raise ideas.IdeaError(problem)
        if m.line:
            entry = ideas.links(ctx).get(m.line)
            if not isinstance(entry, dict):
                ideas.link(ctx, m.line, proposal=f"{m.proposal}.md", app=name)
            elif entry.get("app") != name:
                ideas.link(ctx, m.line, app=name)
        files.unlink(original)
        files.unlink(answers)
        _remove_folder(drawings)
        for source in sources:
            _remove_attachments(ctx, source)
        data.pop("approving")
        apps.save_app(ctx, data)                            # last: nothing is left to do
    return [ctx.ideas / "inbox.json", original, answers, drawings, *sources, record.parent]


def _no_new_app(ctx: Context) -> str | None:
    """Why no new app can be approved now, in words; None when one can."""
    if problem := ideas.links_problem(ctx):
        return problem
    if problem := apps.projects_problem(ctx):
        return f"{problem} Until it is fixed I can't tell which apps are private, so no new app is made."
    return None


def _approve_new(ctx: Context, found: ideas.Proposal, note: str, forms: Sequence[str] | None) -> str:
    if problem := _no_new_app(ctx):
        raise ideas.IdeaError(problem)
    stem = found.stem
    name = apps.name_from_title(found.title, ctx)
    line, key = _idea_of(ctx, found)
    paths = [f"projects/{name}", "ideas/inbox.json", f"ideas/proposals/{stem}.md", f"ideas/wishes/{key}.json",
             f"ideas/wishes/{key}", *(f"ideas/attachments/{x}" for x in dict.fromkeys((stem, key)))]
    with journal.action(ctx, "approve", f"Approve {found.title}"[:SHOWN_IN_LABEL], list(paths), app=name, idea=key,
                        task={"kind": "execute", "target": stem}) as act:
        # the paths were chosen before the lock was ours: look again before the first write
        now = _waiting(ctx, stem, APPROVABLE)
        if now.app is not None or name.lower() in apps.taken_names(ctx) or os.path.lexists(ctx.projects_dir / name):
            raise _NameTaken
        _start(ctx, name, now, line, key, note, forms)
        try:
            written = _set_up(ctx, name, act)
        except (OSError, files.Locked) as err:
            raise SettingUp() from err
    _commit(ctx, f"Approve: {found.title}", written)
    return name


def _begun(ctx: Context) -> _Half | None:
    """The approval that was cut short, or None. A mark that can't be read is dropped, with a warning."""
    path = ctx.state / HALF
    if not path.exists():
        return None
    try:
        half = _Half(**json.loads(files.read_bytes(path).decode("utf-8")))
        kinds = {"made": bool, "item": bool, "after": int}
        if all(type(value) is kinds.get(name, str) for name, value in asdict(half).items()) \
                and STEM.fullmatch(half.stem) and STEM.fullmatch(half.key):
            return half
    except (TypeError, ValueError, RecursionError):
        pass
    ctx.log.warning("%s can't be read, so what an approval that was cut short left isn't known", HALF)
    files.unlink(path)
    return None


def _undo(ctx: Context, half: _Half) -> bool:
    """Take away what an approval into an app made before its status said so; False, and the mark stays, when not all
    of it could be."""
    try:
        folder = work_store.work_dir(ctx, half.app, half.stem)
        if half.made:
            _remove_folder(folder)
        elif not half.item:
            files.unlink(folder / work_store.ITEM)
        seqs = {int(e["seq"]) for e in timeline.read(ctx, app=half.app)
                if e.get("approves") == half.stem and int(e["seq"]) > half.after}
        if seqs:
            timeline.remove(ctx, seqs, app=half.app)
        files.unlink(ctx.state / HALF)
    except (OSError, ValueError, apps.AppError, files.Locked) as err:
        ctx.log.warning("what an approval in %s left was not all removed (%s)", half.app, type(err).__name__)
        return False
    return True


def _has_all(dest: Path, source: Path) -> bool:
    """Whether every file attached in `source` is in `dest` too, the same."""
    if _is_link(source) or not source.is_dir():
        return True
    for file in _inside(source)[0]:
        copy = dest / file.relative_to(source)
        if file.name not in (attachments.INDEX, attachments.NOTES) \
                and not (copy.is_file() and copy.read_bytes() == file.read_bytes()):
            return False
    return True


def _settle(ctx: Context, deciding: str | None = None) -> list[str]:
    """An approval into an app that a power cut or a kill stopped (its mark is still there): finished, as a new app's is.
    An error on the way leaves the mark, for the next pass. The user decides about the proposal `deciding` now, or has given
    it another status by hand, so what was begun for that one is taken away instead; IdeaError when `deciding`'s can't be,
    since a mark that is left would approve it after the user's no."""
    if not (ctx.state / HALF).exists():
        return []
    with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
        half = _begun(ctx)
        if half is None:
            return []
        p = next((q for q in ideas.load_proposals(ctx) if q.app == half.app and q.stem == half.stem), None)
        if p is not None and p.status == "APPROVED":            # only the second copies of the attachments were left
            folder = work_store.work_dir(ctx, half.app, half.stem)
            sources = _sources(ctx, half.stem, half.key)
            if not all(_has_all(folder / attachments.ATTACH, source) for source in sources):
                ctx.log.warning("%s: what is attached in ideas isn't all in its work, so it stays there", p.name)
                sources = []
            written = _drop_sources(ctx, p, sources)
            files.unlink(ctx.state / HALF)
        elif p is not None and p.status == half.was and half.stem != deciding:
            written = _into_app(ctx, p, half.key, half.note, None, half)
        else:
            if not _undo(ctx, half) and half.stem == deciding:
                raise ideas.IdeaError(HALF_LEFT)
            return []
        _commit(ctx, f"Approve: {p.title}", written)
        return [f"{p.name}: its approval was cut short; it is finished now, in {half.app}"]


def _before(ctx: Context, stem: str) -> str:
    """Before the user's answer about the proposal `stem`: its name as its file has it (Windows finds the file in any
    capitals), once nothing is left of an approval of it that was cut short. Another proposal's that can't be finished now
    holds up no answer but an approval that needs the same mark (`_into_app` says so)."""
    names = {p.stem for p in ideas.load_proposals(ctx)}
    alike = [name for name in names if name.casefold() == stem.casefold()]
    if stem not in names and len(alike) == 1:
        stem = alike[0]
    try:
        _settle(ctx, stem)
    except Exception as err:
        half = _begun(ctx)
        if half is not None and half.stem == stem:
            raise
        ctx.log.warning("an approval that was cut short was not finished (%s: %s)", type(err).__name__, err)
    return stem


def _drop_sources(ctx: Context, p: ideas.Proposal, sources: Sequence[Path]) -> list[Path]:
    """The originals of the attachments an approved work has now; the paths the whole approval wrote."""
    assert p.app is not None
    for source in sources:                  # approved: what can't be removed now is only a second copy
        try:
            _remove_attachments(ctx, source)
        except (OSError, files.Locked) as err:
            ctx.log.warning("the attachments of %s were not removed from ideas (%s)", p.name, type(err).__name__)
    return [ideas.proposal_path(ctx, p.stem, p.app), work_store.work_dir(ctx, p.app, p.stem),
            timeline.path(ctx, app=p.app), *sources]


def _into_app(ctx: Context, p: ideas.Proposal, key: str, note: str, act: journal.Action | None,
              begun: _Half | None = None) -> list[Path]:
    """Approve a proposal about an app: its work first, its status last; the paths written. What was made is removed
    again when it can't be finished. An audit setup gets no work: the audits read its status. `begun`: the mark of an
    approval that was cut short, to go on from. The user's yes to that one stands, so an error leaves the mark and what is
    made for the next pass, and each part finds what it wrote before."""
    app, stem = p.app, p.stem
    assert app is not None
    if begun is None and (left := _begun(ctx)) is not None:     # another one, which `_settle` couldn't end
        raise ideas.IdeaError(HALF_LEFT if left.stem == stem else HALF_OTHER.format(name=left.stem))
    path = ideas.proposal_path(ctx, stem, app)
    day = _day(ctx)
    text, newline = files.read_doc(path)
    approved = ideas.decide(text, "APPROVED", note, day)
    setup = p.kind == ideas.SETUP_KIND
    sources = [] if setup else _sources(ctx, stem, key)
    folder = work_store.work_dir(ctx, app, stem)
    half = begun or _Half(app, stem, key, note, not folder.exists(), (folder / work_store.ITEM).exists(),
                          max((int(e["seq"]) for e in timeline.read(ctx, app=app)), default=0), p.status)
    files.write_json(ctx.state / HALF, asdict(half))        # before the first write, and gone after the last
    try:
        if not setup:
            _work(ctx, app, stem, approved, newline, "repo", ctx.clock(), None, sources)
        _entry(ctx, app, stem, p.title, note, act)
        rewrite(ctx, path, lambda t: ideas.decide(t, "APPROVED", note, day))
    except BaseException:
        if begun is None:
            _undo(ctx, half)
        raise
    written = _drop_sources(ctx, p, sources)
    try:
        files.unlink(ctx.state / HALF)
    except OSError as err:                                  # the next pass finds nothing left to do, and drops it
        ctx.log.warning("the mark of an approval was not removed (%s)", type(err).__name__)
    return written


def _approve_in_app(ctx: Context, found: ideas.Proposal, note: str) -> str:
    app, stem = found.app, found.stem
    assert app is not None
    key = _idea_of(ctx, found)[1]
    paths = [f"projects/{app}/proposals/{stem}.md", f"projects/{app}/work/{stem}",
             *(f"ideas/attachments/{x}" for x in dict.fromkeys((stem, key)))]
    task = None if found.kind == ideas.SETUP_KIND else {"kind": "execute", "target": stem}
    with journal.action(ctx, "approve", f"Approve {found.title}"[:SHOWN_IN_LABEL], list(paths), app=app, idea=key,
                        task=task) as act:
        now = _waiting(ctx, stem, APPROVABLE)
        if now.app != app:
            raise ideas.IdeaError(NOT_WAITING)
        written = _into_app(ctx, now, key, note, act)
    _commit(ctx, f"Approve: {found.title}", written)
    return app


# ---- the decisions ------------------------------------------------------------------------------

def approve(ctx: Context, stem: str, *, note: str = "", forms: Sequence[str] | None = None) -> str:
    """Approve a proposal; the app's name. `forms` is what the user picked on the card (E42), for a new app.
    IdeaError when it isn't waiting; SettingUp when a new app's approval stopped halfway."""
    note = _note(note)
    if forms is not None and (not forms or any(f not in BECOMES for f in forms)):
        raise ideas.IdeaError("An app becomes a page, a Windows program or an Android app.")
    chosen = None if forms is None else list(dict.fromkeys(forms))
    stem = _before(ctx, stem)
    for _ in range(NAME_TRIES):
        found = _waiting(ctx, stem, APPROVABLE)
        if found.app is not None:
            return _approve_in_app(ctx, found, note)
        try:
            return _approve_new(ctx, found, note, chosen)
        except _NameTaken:
            continue
    raise ideas.IdeaError("Couldn't find a free name for the app; try again.")


def _decide(ctx: Context, stem: str, status: str, note: str, kind: str, run: str | None) -> None:
    """A decision that only changes the proposal: REJECTED or REVISE. `run`: the kind of run that it queues, if any."""
    note = _note(note)
    stem = _before(ctx, stem)
    found = _waiting(ctx, stem, ("PROPOSED",))
    key = _idea_of(ctx, found)[1]
    app, idea = found.app, None if found.app else key
    path = ideas.proposal_path(ctx, stem, app)
    drawings = files.safe(ctx.data, f"ideas/wishes/{key}")
    paths: list[Any] = [path, drawings] if status == "REJECTED" else [path]
    task = {"kind": run, "target": stem} if run else None
    day = _day(ctx)
    said = "Rejected" if status == "REJECTED" else "Asked for changes to"
    with journal.action(ctx, kind, f"{said} {found.title}"[:SHOWN_IN_LABEL], paths, app=app, idea=key,
                        task=task) as act:
        if _waiting(ctx, stem, ("PROPOSED",)).app != app:
            raise ideas.IdeaError(NOT_WAITING)
        rewrite(ctx, path, lambda t: ideas.decide(t, status, note, day))
        if status == "REJECTED":
            with ctx.lock(f"wishes-{key}"):
                _remove_folder(drawings)
        text = f"{said} \"{found.title}\"." + (f" {note}" if note else "")
        seq = timeline.append(ctx, {"who": "you", "kind": "decision", "text": text}, app=app, idea=idea)
        act.appended(seq, app=app, idea=idea)
    _commit(ctx, f"{said}: {found.title}", [*paths, timeline.path(ctx, app=app, idea=idea)])


def reject(ctx: Context, stem: str, *, note: str = "") -> None:
    """No, with the reason if there is one; the drawings of its open points go."""
    _decide(ctx, stem, "REJECTED", note, "reject", None)


def ask_changes(ctx: Context, stem: str, note: str) -> None:
    """Send it back with what should change; a revision run is queued."""
    if not note.strip():
        raise ideas.IdeaError(NO_NOTE)
    _decide(ctx, stem, "REVISE", note, "changes", "revise")


# ---- what the next pass carries out -------------------------------------------------------------

def _needs_work(ctx: Context, p: ideas.Proposal, half: dict[str, dict[str, Any]]) -> bool:
    """APPROVED, and nothing was made for it (v1: no lab\\<slug>)."""
    if p.status != "APPROVED" or p.kind == ideas.SETUP_KIND or not STEM.fullmatch(p.stem) \
            or any(mark.get("proposal") == p.stem for mark in half.values()):
        return False
    try:
        names = [p.app] if p.app else os.listdir(ctx.projects_dir)
    except FileNotFoundError:
        names = []
    return not any((ctx.projects_dir / name / "work" / p.stem / work_store.ITEM).exists() for name in names)


def _carry_out(ctx: Context, p: ideas.Proposal) -> str:
    """One APPROVED without work: carried out when the newest decision noted for it is the user's approval."""
    said = [d.get("to") for d in ideas.load_decisions(ctx) if isinstance(d, dict) and d.get("proposal") == p.name]
    path = ideas.proposal_path(ctx, p.stem, p.app)
    if not said or said[-1] != "APPROVED":
        rewrite(ctx, path, lambda t: ideas.set_field(t, "Status", "PROPOSED"))
        see_waiting(ctx, p.name)
        ctx.log.warning("the proposal %s says APPROVED, but not by the user; set to PROPOSED", p.name)
        _commit(ctx, f"Not approved by you: {p.title}", [path])
        return f"{p.name}: set back to PROPOSED, since nothing says you approved it"
    line, key = _idea_of(ctx, p)
    if p.app is not None:
        _commit(ctx, f"Approve: {p.title}", _into_app(ctx, p, key, "", None))
        return f"{p.name}: you approved it; its work is set up in {p.app}"
    if problem := _no_new_app(ctx):                 # the status stays: the next pass tries again
        raise ideas.IdeaError(problem)
    name = apps.name_from_title(p.title, ctx)
    _start(ctx, name, p, line, key, "", None)
    _commit(ctx, f"Approve: {p.title}", _set_up(ctx, name, None))
    return f"{p.name}: you approved it; it is now the app {name}"


def finish(ctx: Context) -> list[str]:
    """Finish each half-done approval, into an app or of a new one, and carry out what the user approved by hand; what it did, in words. Each under
    the journal's lock, so it never meets an approval or a Take it back halfway. One that fails is logged and left."""
    done: list[str] = []
    try:
        done += _settle(ctx)
    except Exception as err:
        ctx.log.warning("an approval that was cut short was not finished (%s: %s)", type(err).__name__, err)
    for name in _half_done(ctx):
        try:
            with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
                if name in _half_done(ctx):
                    _commit(ctx, f"Approve: {name}", _set_up(ctx, name, None))
                    done.append(f"{name}: the app is set up")
        except Exception as err:
            ctx.log.warning("the approval of %s was not finished (%s: %s)", name, type(err).__name__, err)
    half = _half_done(ctx)
    for p in [p for p in ideas.load_proposals(ctx) if _needs_work(ctx, p, half)]:
        try:
            with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
                now = next((q for q in ideas.load_proposals(ctx) if (q.app, q.name) == (p.app, p.name)), None)
                if now is not None and _needs_work(ctx, now, _half_done(ctx)):
                    done.append(_carry_out(ctx, now))
        except Exception as err:
            ctx.log.warning("%s was not carried out (%s: %s)", p.name, type(err).__name__, err)
    return done


# ---- the code folder (the work's first run makes it: step 42) -----------------------------------

def _rmtree(path: Path) -> None:
    def writable(func: Callable[..., Any], name: str, _err: BaseException) -> None:
        os.chmod(name, stat.S_IWRITE)               # git's objects are read-only
        func(name)
    if path.is_dir():
        shutil.rmtree(path, onexc=writable)


def _source(ctx: Context, app: str) -> tuple[Path, bool, list[str]]:
    """(the repository an app's code is taken from, whether the app is strict, its data patterns)."""
    if problem := apps.projects_problem(ctx):
        raise ValueError(f"The code folder of {app} wasn't made: {problem}")
    try:
        strict, patterns = rules.data_rules(ctx, app)
    except rules.RulesUnreadable as err:
        raise ValueError(f"The rules of {app} can't all be read, so its code folder wasn't made.") from err
    source = ctx.copies / app
    if not os.path.lexists(source):
        found = next((a for a in apps.apps(ctx, sync=False) if a.name.casefold() == app.casefold()), None)
        if found is None or not found.folder:
            raise ValueError(f"{app} has no folder and no copy yet, so there is nothing to build on; put it in a "
                             "folder first (its About page)")
        source = Path(found.folder)
    if not (source / ".git").exists():
        raise ValueError(f"The code of {app} isn't in a git repository, so its code folder wasn't made.")
    return source, strict, patterns


def _unpack(archive: bytes, into: Path, app: str) -> None:
    """`git archive`'s tar into `into`. A link refuses all of it, before anything is unpacked: `filter="data"` lets one
    that stays inside through, and on Windows it becomes a second copy of the file under a name no rule knows."""
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tar:
        members = tar.getmembers()
        if any(m.issym() or m.islnk() for m in members):
            raise ValueError(f"The repository of {app} holds a link, so no code folder was made.")
        if any(part.split(":")[0].rstrip(" .").casefold() in (".git", "git~1")
               for m in members for part in m.name.split("/")):
            raise ValueError(f"The repository of {app} holds a file in a .git folder, so no code folder was made.")
        tar.extractall(into, filter="data")


def _leave_out(ctx: Context, app: str, work: str, temp: Path) -> int:
    """S033: take what the rules cover out of a code folder that was just unpacked, before its first commit, so that git
    never keeps it there and runs with commands can start (`stash`). How many files; ValueError when it can't be told."""
    from . import stash
    try:
        found = stash.covered(ctx, app, work, [temp])
    except phases.CantStart as err:
        raise ValueError(f"The code folder of {app} wasn't made: {err}.") from err
    count = 0
    for path in found:
        if path.is_dir():
            count += len(_inside(path)[0])
            _rmtree(path)
        else:
            count += 1
            files.unlink(path)
    return count


def _make(ctx: Context, app: str, work: str, kind: Any, temp: Path, target: Path) -> None:
    """v1's `setup_item` from the code folder on, under a temporary name until it is whole."""
    changes: dict[str, Any] = {}
    message = "baseline: new app"
    temp.mkdir(parents=True)
    if kind == "repo":
        source, strict, patterns = _source(ctx, app)
        base = history.output(source, "rev-parse", "HEAD").decode().strip()
        _unpack(history.output(source, "archive", "--format=tar", base, timeout=GIT_TIMEOUT), temp, app)  # P035
        if strict and rules.holds_data(temp, patterns):
            raise ValueError(f"{app} is strict and its repository holds data files, so no code folder was made.")
        changes = {"base_commit": base, "project_path": str(source)}
        if not strict and (left := _leave_out(ctx, app, work, temp)):
            changes["left_out"] = left
        message = f"baseline: {app} @ {base[:10]}"
    history.output(temp, "init", "-q")
    files.write_text(temp / ".git" / "info" / "exclude", "\n".join((EXCLUDE_MARK, *PACKAGE_EXCLUDES)) + "\n")
    history.output(temp, "add", "-A", "-f", timeout=GIT_TIMEOUT)             # what is tracked, ignored or not
    history.output(temp, "commit", "-q", "--allow-empty", "-m", message, timeout=GIT_TIMEOUT)
    changes["baseline"] = history.output(temp, "rev-parse", "HEAD").decode().strip()
    with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):     # only now: no button waits while git works
        work_store.update_item(ctx, app, work, changes)         # before the rename: a crash makes both again
        files.rename(temp, target)


def code_folder(ctx: Context, app: str, work: str) -> Path:
    """P035: the work's `app\\` (empty) or `repo\\` (the tracked files of the app's copy, else of its folder, which is
    only read), less what the rules of a project that isn't strict cover, with a git of its own and a baseline commit; made
    when it isn't there, and the end of that takes the journal's lock, so the caller doesn't hold it. ValueError, in words
    that name the app and no file, when it can't be made."""
    try:
        folder = work_store.work_dir(ctx, app, work)
        item = work_store.load_item(folder)
        if item is None:
            raise ValueError(f"{app} has no work {work}, so there is no code folder to make.")
        target = work_store.workdir(folder, item)
        if target.is_dir():
            return target
        making = ctx.state / MAKING
        with ctx.lock(MAKING, timeout=60, stale_after=3600):        # one at a time, so what is in there is left over
            _rmtree(making)
            try:
                _make(ctx, app, work, item.get("kind"), making / secrets.token_hex(4), target)
            finally:
                try:
                    _rmtree(making)
                except OSError as err:
                    ctx.log.warning("a half-made code folder was left in state (%s)", type(err).__name__)
    except (OSError, tarfile.TarError, apps.AppError, files.Locked) as err:
        ctx.log.warning("no code folder for %s/%s (%s: %s)", app, work, type(err).__name__, err)
        raise ValueError(f"The code folder of {app} couldn't be made ({type(err).__name__}).") from err
    return target
