"""What v2 learns about the user (SPEC 5.14; G5 brief, step 111): the one-line notes Claude Code keeps about them, the
notes they paste from other chats, and the sums of their apps' use logs.

No chat is opened. Under the home folder's `.claude` only `settings.json` and `projects\\<folder>\\memory\\*.md` are read,
and a folder that may belong to a strict app is left alone by its name, before anything in it is touched. Where that
can't be known, nothing is collected. A point waits in `state\\learn.json` until the user presses Keep; only then does a
run get it, from `about-me.md`. What was looked at, and when, is in `state\\learn_seen.json`, so a daily look doesn't
change the file Take it back must find as it left it. A note's text never goes into a log or an error.
Once a week, when a sum has changed, the run `learn` looks at the sums of the apps that aren't strict and offers
suggestions (E82): for an app's own list, or for the shelf. It has no tools and answers with one `json` block; the
program sets everything else, and drops what names a strict app.
A waiting point of Claude's is shown only while the strict apps and `[learn] never` are as they were at the last look, and
only from a folder that look could open (`_private`): an app that turns strict takes its points out of sight at once, and
the next pass looks again. So a point needs to keep nothing about its folder but the hash of its name.
`strict_said` is the one answer to whether a text names a strict app; every flow asks it.
Lock order: the journal, then `learn`, then `about-me`.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import secrets
import shutil
import time
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import Config
from ..engine import activity, phases, queue, watch, wsl
from ..engine.decide import Task
from ..engine.phases import RunResult, RunSetup, Settled
from ..store import apps, files, history, ideas, journal, runs
from . import about_me, rules, shelf, suggestions
from .registry import BUSY, Stage, StageKind, Thing

if TYPE_CHECKING:
    from ..context import Context

SECTION = "What your chats show"
SOURCES = ("Claude", "Gemini", "another chat")
KINDS = ("user", "feedback")                 # the notes that are about the user
DAY = 86400
MAX_WAITING, PASTE_POINTS, POINT_CHARS = 60, 20, 200
NOTE_BYTES = PASTE_BYTES = 64 * 1024
NAME_LIMIT = 200                             # Claude Code cuts a longer folder name and adds its own ending
SHARED_FOLDER = "CLAUDE_CODE_PROJECT_DIR_NAME"      # with it, every project's notes stand in one folder
LOG_BYTES, WEEKS, NAMES, MAX_STAY = 5 * 1024 * 1024, 26, 100, 600
USE_NAMES, USE_CHARS = 20, 6000              # what a prompt gets: names of each kind an app, and characters in all
GONE = "That point isn't waiting any more."
PRIVATE = "It may be about a private app, so it isn't kept. You can delete it, and paste your own words instead."
WEEK, YEAR = 7 * DAY, 365 * DAY
SUGGESTED = 5                                # suggestions of one weekly run at most
SUMS_CHARS, PURPOSE_CHARS, NOES_CHARS = 12_000, 300, 4000     # of its prompt
TITLE = "what your apps' use suggests"
WRAP_UP = "Quota wrap-up: answer now, as well as you can, then stop."

_FIELD = re.compile(r"([ \t]*)([A-Za-z0-9_-]+)[ \t]*:(?:[ \t]+(.*))?$")
_LEAD = re.compile(r"^(?:[-*+\u2022\u2023\u25e6\u2013\u2014](?=\s|$)|\u2022|\d{1,2}[.)](?=\s)"
                   r"|(?:\*\*|__)?note about me(?:\*\*|__)?\s*:(?:\*\*|__)?)", re.IGNORECASE)
_HEADING = re.compile(r"#{1,6}(?:\s|$)")
_PLACE = re.compile(r"[a-z]:[\\/]|\\\\|/mnt/|/home/|/users/|~[\\/]|www\.", re.IGNORECASE)     # links too: "s:/"
_KEY = re.compile(r"(?<![A-Za-z0-9])(?:sk-|ghp_|AIza)|-----BEGIN")
_MAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_ENDING = re.compile(r"\s*\(from [^()\n]*\)$")
_SLUG = re.compile(r"[a-z0-9_.-]{1,64}")
_WEEK = re.compile(r"\d{4}-W\d{2}")
_FIELDS = {"time", "screen", "control", "typed"}


@dataclass(frozen=True)
class New:
    id: str
    text: str
    source: str                              # "Claude", "Gemini" or "another chat"
    at: float


def home() -> Path:
    """The user's home folder. Tests put a function that raises in its place."""
    return Path.home()


def _config_problem(ctx: Context) -> bool:
    """config.toml is broken or wrong about [learn]: what the user switched off or barred isn't known."""
    return any("[learn]" in line or line.startswith(("`learn = ", "config.toml is not valid TOML"))
               for line in getattr(ctx.config, "problems", []))


def _on(ctx: Context, key: str) -> bool:
    return not _config_problem(ctx) and ctx.config["learn"][key] is True


# ---- which folders are never opened --------------------------------------------------------------------

class _Unknown(ValueError):
    """What must not be opened can't be known, so nothing is; the message is for the user."""


@dataclass
class _Bar:
    """By its name alone, whether a folder of `.claude\\projects` is left alone."""
    starts: set[str] = field(default_factory=set)        # how a barred name begins (small letters)
    exact: set[str] = field(default_factory=set)         # barred names (small letters)
    words: set[str] = field(default_factory=set)         # barred wherever they stand in a name
    said: set[str] = field(default_factory=set)          # strict apps' names and titles, for a line of a note
    mark: str = ""                                       # one hash of what the strict apps and `[learn] never` bar

    def name(self, *given: str) -> None:
        for text in given:
            for form in (text, activity.transcript_folder(text).strip("-")):
                if any(c.isalnum() for c in form):
                    self.words.add(form)

    def pattern(self) -> re.Pattern[str]:
        joined = "|".join(re.escape(w) for w in sorted(self.words)) or r"(?!)"
        return re.compile(rf"(?<![A-Za-z0-9])(?:{joined})(?![A-Za-z0-9])", re.IGNORECASE)

    def bars(self, folder: str, inside: re.Pattern[str]) -> bool:
        low = folder.casefold()
        return (low[:NAME_LIMIT] in self.exact or low.startswith(tuple(self.starts))
                or inside.search(folder) is not None)


def _spellings(place: str | Path) -> set[str]:
    """The transcript names of a folder: as given and resolved, as Windows and as Ubuntu name it, in small letters."""
    def named(form: str) -> str:
        trimmed = form.rstrip("\\/")
        if not trimmed or trimmed.endswith(":"):         # a drive's root keeps its separator: C:\ is "c--"
            trimmed += "\\"
        return activity.transcript_folder(trimmed)[:NAME_LIMIT].casefold()

    forms = [str(place)]
    if Path(place).is_absolute():
        with contextlib.suppress(OSError, ValueError, RuntimeError):
            forms.append(str(Path(place).resolve()))
    return {named(x) for f in forms for x in (f, wsl.to_linux(f))}


def _below(name: str) -> str:
    """How the names of the folders under the folder of `name` begin; a drive's root's name ends with the dash."""
    return name if len(name) == 3 and name.endswith("--") else name + "-"


def _above(place: str) -> set[Path]:
    """Every folder above `place`, as given and resolved, to the drive's root: a chat opened in one can be about any
    project under it."""
    folder = Path(place)
    if not folder.is_absolute():
        return set()
    forms = [folder]
    with contextlib.suppress(OSError, ValueError, RuntimeError):
        forms.append(folder.resolve())
    return {parent for form in forms for parent in form.parents}


def _repositories(place: str) -> list[Path]:
    """The root of the git repository `place` is in, as given and resolved, and a worktree's main one. Claude Code names
    the memory folder after it, so it can be a strict app's folder with nothing of the app in its name. Only `.git`
    itself is looked at."""
    folder = Path(place)
    if not folder.is_absolute():
        return []
    forms = [folder]
    with contextlib.suppress(OSError, ValueError, RuntimeError):
        forms.append(folder.resolve())
    return list(dict.fromkeys(root for form in forms for root in _repository(form)))


def _repository(folder: Path) -> list[Path]:
    for here in (folder, *folder.parents):
        dotgit = here / ".git"
        try:
            if dotgit.is_dir():
                return [here]
            if not dotgit.is_file():
                continue
            with open(dotgit, "rb") as f:
                words = f.read(4096).decode("utf-8", "replace").strip()
        except (OSError, ValueError):
            continue
        if not words.startswith("gitdir:"):
            return [here]
        target = Path(os.path.normpath(here / words[len("gitdir:"):].strip()))
        parts = target.parts
        return [here, Path(*parts[:parts.index(".git")])] if ".git" in parts[1:] else [here]
    return []


@dataclass(frozen=True)
class _Strict:
    name: str
    said: set[str]                           # its name and titles
    folders: list[str]                       # the user's


def _strict_apps(ctx: Context) -> dict[str, _Strict]:
    """The strict apps, by name in small letters; `_Unknown` when which they are can't be known."""
    if problem := apps.projects_problem(ctx):
        raise _Unknown(f"{problem} Which apps are private isn't known.")
    listed = {app.name.casefold(): app for app in apps.apps(ctx, sync=False)}
    projects = apps.read_projects(ctx)
    names = {low: app.name for low, app in listed.items()}
    for name in projects:
        names.setdefault(name.casefold(), name)
    try:
        with os.scandir(ctx.projects_dir) as found:         # an app can be strict by its rules.json alone
            for entry in found:
                if entry.is_dir():
                    names.setdefault(entry.name.casefold(), entry.name)
    except FileNotFoundError:
        pass
    except OSError as err:
        raise _Unknown(f"The projects folder can't be listed ({type(err).__name__}).") from None
    if apps.projects_problem(ctx):                          # it broke while it was read
        raise _Unknown("projects.toml is being changed.")
    out = {}
    for low, name in names.items():
        if not rules.strict_app(ctx, name):
            continue
        record = files.read_json(ctx.projects_dir / name / "app.json", {})
        section = apps.project_section(projects, name)
        app = listed.get(low)
        said = [name, *(t for t in (app.title if app else None, record.get("title")) if isinstance(t, str))]
        given: list[Any] = [app.folder if app else None, record.get("folder"),
                            *((section[1].get("path"), section[1].get("folder")) if section else ())]
        out[low] = _Strict(name, set(said), [p for p in given if isinstance(p, str) and p.strip()])
    return out


def _strict(ctx: Context) -> _Bar:
    """The strict apps: what of theirs is never opened, and what a note may not say. `_Unknown` when the apps or
    their folders can't all be known."""
    bar = _Bar()
    for app in _strict_apps(ctx).values():
        for place in (*app.folders, str(ctx.copies / app.name), str(ctx.projects_dir / app.name)):
            bar.starts |= _spellings(place)
        for place in app.folders:
            for other in (*_above(place), *_repositories(place)):       # that folder alone, not what else is in it
                bar.exact |= _spellings(other)
        bar.said |= app.said
        bar.name(*app.said)
    parts = (bar.starts, bar.exact, bar.words, bar.said, ctx.config["learn"]["never"])
    bar.mark = _hash(json.dumps([sorted(part) for part in parts]))
    return bar


def strict_names(ctx: Context) -> dict[str, set[str]]:
    """Each strict app (small letters) with its name and titles; ValueError when which apps are strict isn't known."""
    return {low: app.said for low, app in _strict_apps(ctx).items()}


def strict_named(ctx: Context, text: str) -> list[str]:
    """The strict apps a text names, as `strict_said` finds them; ValueError when which apps are strict isn't known."""
    return [app.name for app in _strict_apps(ctx).values() if _names(app.said, text)]


def strict_said(ctx: Context) -> Callable[[str], bool]:
    """Whether a text names a strict app, by name or title, in any form and without backticks. Every text does while
    which apps are strict isn't known. They are looked up once, when the first text is asked about."""
    known: list[str] | None = None

    def says(text: str) -> bool:
        nonlocal known
        if known is None:
            try:
                known = sorted({word for words in strict_names(ctx).values() for word in words})
            except _Unknown:
                return True
        return _names(known, text)

    return says


def _bar_the_rest(ctx: Context, bar: _Bar, home_folder: Path) -> None:
    """v2's and v1's own runs, and `[learn] never`."""
    bar.starts |= {p.casefold() for p in activity.skipped_prefixes(ctx)}
    for form in _spellings(ctx.data):
        bar.exact.add(form)
        bar.starts.add(_below(form))
    for entry in ctx.config["learn"]["never"]:
        text = os.path.expandvars(entry.strip())
        if text == "~" or text.startswith(("~/", "~\\")):
            text = str(home_folder) + text[1:]
        if re.match(r"[A-Za-z]:|[\\/]", text):
            for form in _spellings(text):
                bar.exact.add(form)
                bar.starts.add(_below(form))
            for root in _repositories(text):
                bar.exact |= _spellings(root)
        else:
            bar.name(text)                                  # not a full path: barred wherever it stands


def _settings_problem(claude: Path) -> str | None:
    """Why the notes of every project could stand in one folder, a strict app's among them; None when they can't."""
    if os.environ.get(SHARED_FOLDER):
        return f"{SHARED_FOLDER} is set, so every project's notes can stand in one folder."
    unread = "Claude Code's settings.json can't be read, so where it keeps its notes isn't known."
    try:
        value = json.loads((claude / "settings.json").read_bytes().decode("utf-8-sig"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError):
        return unread
    if not isinstance(value, dict):
        return unread
    if "autoMemoryDirectory" in value:
        return "Claude Code's settings.json has autoMemoryDirectory, so every project's notes can stand in one folder."
    env = value.get("env")
    if isinstance(env, dict) and SHARED_FOLDER in env:
        return f"Claude Code's settings.json sets {SHARED_FOLDER}, so every project's notes can stand in one folder."
    return None


def _look(ctx: Context, given: Path | None) -> tuple[_Bar, list[tuple[str, Path]] | None, str | None]:
    """(the strict apps, the folders that may be opened as (name, its `memory`) or None when there is no projects
    folder, why nothing is collected). `_Unknown` when that can't be known."""
    bar = _strict(ctx)
    try:
        claude = (given if given is not None else home()) / ".claude"
    except (RuntimeError, OSError):
        raise _Unknown("The home folder can't be found.") from None
    _bar_the_rest(ctx, bar, claude.parent)
    why = _settings_problem(claude)
    inside = bar.pattern()
    found: list[tuple[str, Path]] = []
    try:
        with os.scandir(claude / "projects") as entries:
            for entry in sorted(entries, key=lambda e: e.name):
                if bar.bars(entry.name, inside):            # by its name, before anything in it is touched
                    continue
                memory = os.path.join(entry.path, "memory")
                if entry.is_symlink() or entry.is_junction() or not entry.is_dir(follow_symlinks=False) \
                        or os.path.islink(memory) or os.path.isjunction(memory):
                    continue
                found.append((entry.name, Path(memory)))
    except FileNotFoundError:
        return bar, None, why
    except OSError as err:
        raise _Unknown(f"Claude Code's projects folder can't be listed ({type(err).__name__}).") from None
    return bar, found, why


def folders(ctx: Context, *, home: Path | None = None) -> tuple[list[Path], str | None]:
    """The memory folders that may be opened, and why there are none."""
    if not _on(ctx, "chats"):
        return [], ("config.toml has a mistake that touches learning, so nothing is collected." if _config_problem(ctx)
                    else "Learning from chats is switched off.")
    try:
        _bar, found, why = _look(ctx, home)
    except _Unknown as err:
        return [], str(err)
    if why:
        return [], why
    return [memory for _name, memory in found or [] if memory.is_dir()], None


# ---- a note and a line ---------------------------------------------------------------------------------

def _unquoted(value: str) -> str | None:
    """A front matter value without its quotes; None for one that goes over more lines."""
    if value in (">", "|", ">-", "|-", ">+", "|+"):
        return None
    if value[:1] not in ("'", '"'):
        return value
    if len(value) < 2 or value[-1] != value[0]:
        return None
    inner = value[1:-1]
    return inner.replace("''", "'") if value[0] == "'" else inner.replace('\\"', '"').replace("\\\\", "\\")


def _description(text: str) -> str | None:
    """A note's one line, when its front matter says it is about the user. `type` stands at the top or under
    `metadata:`; a note with two kinds counts only when both are about the user."""
    lines = text.removeprefix("\ufeff").replace("\r\n", "\n").split("\n")
    if lines[0].strip() != "---":
        return None
    kinds: list[str | None] = []
    described, parent, level = None, "", ""
    for line in lines[1:]:
        if line.strip() == "---":
            break
        found = _FIELD.match(line)
        if not found:
            continue
        indent, key, value = found[1], found[2], _unquoted((found[3] or "").strip())
        if not indent:
            parent, level = key, ""
            if key == "description":
                described = value
            elif key == "type":
                kinds.append(value)
        elif parent == "metadata":
            level = level or indent
            if indent == level and key == "type":
                kinds.append(value)
    else:
        return None                                         # the front matter never ends
    if not kinds or any(kind is None or kind.casefold() not in KINDS for kind in kinds):
        return None
    return described or None


def _notes(memory: Path) -> Iterator[tuple[str, str]]:
    """(file name, its one line) of each note about the user in one `memory` folder."""
    try:
        with os.scandir(memory) as found:
            entries = sorted(found, key=lambda e: e.name)
    except OSError:
        return
    for entry in entries:
        name = entry.name.casefold()
        if not name.endswith(".md") or name == "memory.md":
            continue
        try:
            if entry.is_symlink() or entry.is_junction() or not entry.is_file(follow_symlinks=False) \
                    or entry.stat(follow_symlinks=False).st_size > NOTE_BYTES:
                continue
            with open(entry.path, "rb") as f:
                raw = f.read(NOTE_BYTES + 1)
            line = _description(raw.decode("utf-8")) if len(raw) <= NOTE_BYTES else None
        except (OSError, UnicodeDecodeError):
            continue
        if line:
            yield entry.name, line


def _plain(line: str) -> str:
    """One line without invisible characters, its spaces single, without its bullet and `Note about me:`."""
    line = "".join(c for c in line if c.isspace() or unicodedata.category(c)[0] != "C")
    line = " ".join(line.split())
    while True:
        shorter = _LEAD.sub("", line, count=1).strip()
        if shorter == line:
            return line
        line = shorter


def _silent(plain: str) -> bool:
    """Nothing to say: an empty line, a rule of dashes, a heading."""
    return not any(c.isalnum() for c in plain) or _HEADING.match(plain) is not None


def _secret(plain: str) -> bool:
    """An e-mail address, or something like a key."""
    def long_key(word: str) -> bool:
        letters, digits = sum(c.isalpha() for c in word), sum(c.isdigit() for c in word)
        return letters > 0 and digits > 0 and letters + digits >= 24

    return bool(_KEY.search(plain) or _MAIL.search(plain)) or any(long_key(word) for word in plain.split())


def _names(said: Iterable[str], line: str) -> bool:
    text = rules.folded(line)
    return any(rules.said_in(text, name) for name in said)


def _clean(line: str, said: Iterable[str]) -> str | None:
    plain = _plain(line)
    if _silent(plain) or _PLACE.search(plain) or _secret(plain) or _names(said, plain):
        return None
    return plain[:POINT_CHARS]


def clean(ctx: Context, line: str) -> str | None:
    """One point as it may be shown; None when it is left out (with the strict apps unknown: every line)."""
    try:
        said = _strict(ctx).said
    except _Unknown:
        return None
    return _clean(line, said)


# ---- the points that wait ------------------------------------------------------------------------------

def _points_path(ctx: Context) -> Path:
    return ctx.state / "learn.json"


def _seen_path(ctx: Context) -> Path:
    return ctx.state / "learn_seen.json"


def _table(ctx: Context, path: Path, *, aside: bool) -> dict[str, Any]:
    """A state file's object; a broken one reads as empty, and with `aside` it is kept beside (before a write)."""
    value = files.read_json(path, None)
    if isinstance(value, dict):
        return value
    if aside and path.exists():
        kept = files.set_aside(path, ctx.clock)
        ctx.log.warning("%s could not be read; kept as %s and started anew", path.name, kept.name)
    return {}


def _is_point(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    at = value.get("at")
    return (all(isinstance(value.get(key), str) and value[key] for key in ("id", "text"))
            and value.get("source") in SOURCES and isinstance(value.get("folder_hash"), str)
            and isinstance(at, (int, float)) and not isinstance(at, bool))


def _load(ctx: Context, *, aside: bool = False) -> tuple[list[dict[str, Any]], list[str]]:
    """(the points that wait, the fingerprints of the deleted ones)."""
    data = _table(ctx, _points_path(ctx), aside=aside)
    points, deleted = data.get("waiting"), data.get("deleted")
    return ([p for p in points if _is_point(p)] if isinstance(points, list) else [],
            [x for x in deleted if isinstance(x, str)] if isinstance(deleted, list) else [])


def _save(ctx: Context, points: list[dict[str, Any]], deleted: list[str]) -> None:
    files.write_json(_points_path(ctx), {"waiting": points, "deleted": deleted})


def _point(text: str, source: str, at: float, folder_hash: str) -> dict[str, Any]:
    return {"id": secrets.token_hex(8), "text": text, "source": source, "at": at, "folder_hash": folder_hash}


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def _folder_hash(name: str) -> str:
    """What a point keeps of the folder it came from."""
    return _hash(name.casefold())


def _private(ctx: Context) -> Callable[[dict[str, Any]], bool]:
    """Whether a waiting point may be a strict app's: it names one, or it came from a folder that the last look, under the
    strict apps there are now, didn't find open. `_Unknown` when which apps are strict isn't known."""
    bar = _strict(ctx)
    state = _table(ctx, _seen_path(ctx), aside=False)
    found = state.get("open") if state.get("bar") == bar.mark else None
    open_folders = {x for x in found if isinstance(x, str)} if isinstance(found, list) else set()
    return lambda p: _names(bar.said, p["text"]) or bool(p["folder_hash"] and p["folder_hash"] not in open_folders)


def _section_marks(ctx: Context) -> set[str]:
    """The fingerprints of what stands in the section already."""
    lines = about_me.section(about_me.read(ctx), SECTION).split("\n")
    return {ideas.fingerprint(_ENDING.sub("", line.strip().removeprefix("- "))) for line in lines} - {""}


def waiting(ctx: Context) -> list[New]:
    """What waits for Keep, Change or Delete; nothing that may be a strict app's, and nothing at all while which apps
    are strict isn't known."""
    points = _load(ctx)[0]
    if not points:
        return []
    try:
        private = _private(ctx)
    except _Unknown:
        return []
    there = _section_marks(ctx)
    return [New(p["id"], p["text"], p["source"], p["at"]) for p in points
            if ideas.fingerprint(p["text"]) not in there and not private(p)]


def _recent(last: Any, now: float) -> bool:
    """Done less than a day ago. A time in the future counts as never."""
    return isinstance(last, (int, float)) and not isinstance(last, bool) and 0 < last <= now and now - last < DAY


def collect(ctx: Context, now: float, *, home: Path | None = None) -> int:
    """Once a day, and when the strict apps or `[learn] never` changed since, the lines of Claude Code's notes about the
    user that are new; how many. A point that came from a folder which may not be opened now, or names a strict app now,
    is dropped."""
    if not _on(ctx, "chats"):
        return 0
    state = _table(ctx, _seen_path(ctx), aside=False)
    try:
        if _recent(state.get("looked"), now) and state.get("bar") == _strict(ctx).mark:
            return 0
        bar, found, why = _look(ctx, home)
    except _Unknown:
        return 0
    notes = [(_hash(f"{name}/{file}"), _folder_hash(name), line)
             for name, memory in (found or [] if why is None else []) for file, line in _notes(memory)]
    open_folders = None if found is None else {_folder_hash(name) for name, _memory in found}
    try:
        # the journal's lock: an action copies learn.json before and after, so nothing else may write it in between
        with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT), ctx.lock("learn"):
            return _merge(ctx, now, bar, open_folders, notes, looked=why is None)
    except files.Locked:
        return 0


def _merge(ctx: Context, now: float, bar: _Bar, open_folders: set[str] | None,
           notes: list[tuple[str, str, str]], *, looked: bool) -> int:
    """Under the locks: drop what may no longer wait, add what is new, and remember what was seen."""
    points, deleted = _load(ctx, aside=True)
    said = bar.said
    kept = [p for p in points if not _names(said, p["text"])
            and (not p["folder_hash"] or open_folders is None or p["folder_hash"] in open_folders)]
    dropped = {ideas.fingerprint(p["text"]) for p in points if p not in kept}
    state = _table(ctx, _seen_path(ctx), aside=True)
    seen = state.get("seen")
    seen = {k: v for k, v in seen.items() if v not in dropped} if isinstance(seen, dict) else {}
    known = {ideas.fingerprint(p["text"]) for p in kept} | set(deleted) | _section_marks(ctx)
    new = 0
    for key, folder, line in notes:
        text = _clean(line, said)
        mark = ideas.fingerprint(text) if text else ""
        if not text or seen.get(key) == mark:
            continue
        if mark not in known:
            if len(kept) >= MAX_WAITING:
                continue                                    # it waits; not seen yet
            kept.append(_point(text, "Claude", now, folder))
            known.add(mark)
            new += 1
        seen[key] = mark
    if kept != points:
        _save(ctx, kept, deleted)
    after = {**state, "seen": seen, **({"looked": now} if looked else {}),
             **({"bar": bar.mark, "open": sorted(open_folders)} if open_folders is not None else {})}
    if looked or after != state:
        files.write_json(_seen_path(ctx), after)
    return new


def paste(ctx: Context, text: str, source: str) -> tuple[int, int]:
    """Points the user pasted from a chat: (added, left out). The user's action, which can be taken back. ValueError
    when nothing can be taken in, with the reason."""
    if source not in SOURCES:
        raise ValueError(f"not a source of notes: {source!r}")
    if not _on(ctx, "chats"):
        raise ValueError("Learning from chats is switched off.")
    if len(text.encode("utf-8", "replace")) > PASTE_BYTES:
        raise ValueError("That is too much text at once (64 KB at most).")
    said = _strict(ctx).said                                # _Unknown is a ValueError with the reason
    offered, left = [], 0
    for line in text.splitlines():
        if _silent(_plain(line)):
            continue
        point = _clean(line, said)
        if point is None:
            left += 1
        else:
            offered.append(point)

    def fresh(points: list[dict[str, Any]], deleted: list[str]) -> list[str]:
        known = {ideas.fingerprint(p["text"]) for p in points} | set(deleted) | _section_marks(ctx)
        out: list[str] = []
        for point in offered:
            mark = ideas.fingerprint(point)
            if mark not in known and len(out) < min(PASTE_POINTS, MAX_WAITING - len(points)):
                out.append(point)
                known.add(mark)
        return out

    added: list[str] = []
    if fresh(*_load(ctx)):
        with journal.action(ctx, "learn-paste", "Pasted notes about you", [_points_path(ctx)]):
            with ctx.lock("learn"):
                points, deleted = _load(ctx, aside=True)
                added = fresh(points, deleted)
                _save(ctx, [*points, *(_point(t, source, ctx.clock(), "") for t in added)], deleted)
    return len(added), left + len(offered) - len(added)


def _find(points: list[dict[str, Any]], id: str) -> dict[str, Any]:
    for point in points:
        if point["id"] == id:
            return point
    raise ValueError(GONE)


def _own_words(text: str) -> str:
    """The user's words for a point. They may name what they like; only the address and key checks hold."""
    plain = _plain(text)
    if _silent(plain):
        raise ValueError("There is nothing to keep in that.")
    if _secret(plain):
        raise ValueError("That looks like it holds an e-mail address or a key, so it isn't kept.")
    return plain[:POINT_CHARS].rstrip()


def keep(ctx: Context, id: str, text: str | None = None) -> None:
    """Put a waiting point into about-me.md, in the user's words when `text` is given; one that may be a strict app's
    can't be kept in any words, since those of the note may still be in them. One action. about-me.md is
    written first: after a crash in between, the point is in the section and isn't offered again."""
    own = None if text is None else _own_words(text)
    target = about_me.path(ctx)
    with journal.action(ctx, "learn-keep", "Kept a note about you", [target, _points_path(ctx)]):
        with ctx.lock("learn"):
            points, deleted = _load(ctx, aside=True)
            point = _find(points, id)
            if _private(ctx)(point):                        # strict since it was collected
                raise ValueError(PRIVATE)
            line = own or point["text"].rstrip()
            mark = ideas.fingerprint(line)
            if mark not in _section_marks(ctx):
                who = "Claude's notes" if point["folder_hash"] else point["source"]
                entry = f"- {line} (from {who}, {time.strftime('%Y-%m-%d', time.localtime(ctx.clock()))})"
                old = about_me.section(about_me.read(ctx), SECTION)
                about_me.put(ctx, SECTION, f"{old}\n{entry}" if old else entry, expect=old)
            if (was := ideas.fingerprint(point["text"])) != mark:
                deleted.append(was)                          # the user's words stand in its place
            _save(ctx, [p for p in points if p is not point], deleted)
    history.commit(ctx, "ideas", "Keep a note about you", [target])


def delete(ctx: Context, id: str) -> None:
    """Drop a waiting point; only its fingerprint is kept, so the same note isn't offered again."""
    with journal.action(ctx, "learn-delete", "Deleted a note about you", [_points_path(ctx)]):
        with ctx.lock("learn"):
            points, deleted = _load(ctx, aside=True)
            point = _find(points, id)
            mark = ideas.fingerprint(point["text"])
            _save(ctx, [p for p in points if p is not point], deleted if mark in deleted else [*deleted, mark])


# ---- the use logs (E81) --------------------------------------------------------------------------------

def _slug(value: Any) -> bool:
    return isinstance(value, str) and _SLUG.fullmatch(value) is not None


def _week_of(at: float) -> str:
    return time.strftime("%G-W%V", time.localtime(max(at, 0)))


def _entry(raw: bytes, now: float) -> tuple[float, str, str] | None:
    """(time, screen, control) of a line that counts, else None."""
    try:
        value = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        return None
    if not isinstance(value, dict) or not value.keys() <= _FIELDS:
        return None
    at, screen, control = value.get("time"), value.get("screen"), value.get("control")
    if isinstance(at, bool) or not isinstance(at, (int, float)) or not 0 <= at <= now:      # nan and inf fail too
        return None
    if not _slug(screen) or not _slug(control) or not isinstance(value.get("typed", False), bool):
        return None
    return float(at), str(screen), str(control)


def _sum(counted: list[tuple[float, str, str]], now: float) -> dict[str, Any]:
    """The weeks of use.json: the last 26, and the most used names of each kind in them."""
    wanted = {_week_of(now - n * 7 * DAY) for n in range(WEEKS)}
    opened: dict[str, Counter[str]] = {}
    seconds: dict[str, Counter[str]] = {}
    used: dict[str, Counter[str]] = {}
    for n, (at, screen, control) in enumerate(counted):
        week = _week_of(at)
        if week not in wanted:
            continue
        after = counted[n + 1][0] - at if n + 1 < len(counted) else 0.0
        opened.setdefault(week, Counter())[screen] += n == 0 or counted[n - 1][1] != screen
        seconds.setdefault(week, Counter())[screen] += int(min(max(after, 0.0), MAX_STAY))
        used.setdefault(week, Counter())[control] += 1
    out = {}
    for week in sorted(used):
        screens = sorted(opened[week], key=lambda s: (-opened[week][s] - seconds[week][s] / 60, s))[:NAMES]
        controls = sorted(used[week], key=lambda c: (-used[week][c], c))[:NAMES]
        out[week] = {"screens": {s: {"opened": opened[week][s], "minutes": round(seconds[week][s] / 60)}
                                 for s in screens},
                     "controls": {c: used[week][c] for c in controls}}
    return out


def _tail(path: Path) -> list[bytes]:
    """The lines of the log's last part; one cut in two where it starts is left out."""
    with open(path, "rb") as f:
        size = f.seek(0, os.SEEK_END)
        f.seek(max(size - LOG_BYTES - 1, 0))
        if size > LOG_BYTES:
            f.readline(LOG_BYTES + 1)
        return f.read(LOG_BYTES).split(b"\n")


def sum_use(ctx: Context, app: str, now: float) -> bool:
    """Sum the app's use log into `projects\\<app>\\use.json`; whether there is a sum of it now. The log is the file
    `use_log` of app.json names inside the app's folder; never a link, a data file or one outside. A log the user
    deleted takes its sum with it. `at` changes only when the sum does."""
    if not _on(ctx, "use"):
        return False
    try:
        records = apps.app_dir(ctx, app)
        found = apps.load_app(ctx, app)
        name = files.read_json(records / "app.json", {}).get("use_log")
        if found is None or not found.folder or not isinstance(name, str) or not name.strip():
            return False
        root = Path(found.folder)
        if not root.is_absolute() or not root.is_dir():
            return False
        log = files.safe(root, name)
        real = log.resolve().relative_to(root.resolve()).as_posix()      # the name Windows would really open
        if real.casefold().endswith((".mat", ".gcf")) or rules.is_data(real, rules.data_rules(ctx, app)[1]):
            return False
        target = records / "use.json"
        if not os.path.lexists(log):
            if target.exists():
                with ctx.lock("learn"):
                    files.unlink(target)
                history.commit(ctx, "projects", f"{app}'s use log is gone", [target])
            return False
        if not log.is_file():
            return False
        lines = [line for line in _tail(log) if line.strip()]
    except (apps.AppError, ValueError, OSError):            # UnsafePath and RulesUnreadable are ValueErrors
        return False
    counted = [entry for line in lines if (entry := _entry(line, now)) is not None]
    if left := len(lines) - len(counted):
        ctx.log.info("%d lines of a use log didn't count", left)
    weeks = _sum(counted, now)
    with ctx.lock("learn"):
        if files.read_json(target, {}).get("weeks") == weeks:
            return True
        files.write_json(target, {"weeks": weeks, "at": now})
    history.commit(ctx, "projects", f"The sum of {app}'s use", [target])
    return True


def _use_of(ctx: Context, app: str) -> str:
    """One app's sum as a prompt gets it; "" when there is none. use.json is checked again: it can be changed by hand."""
    try:
        weeks = files.read_json(apps.app_dir(ctx, app) / "use.json", {}).get("weeks")
    except apps.AppError:
        return ""
    if not isinstance(weeks, dict):
        return ""
    opened: Counter[str] = Counter()
    minutes: Counter[str] = Counter()
    used: Counter[str] = Counter()
    seen: list[str] = []

    def count(value: Any) -> bool:
        return isinstance(value, int) and not isinstance(value, bool) and value >= 0

    for week in sorted(weeks):
        row = weeks[week]
        if not _WEEK.fullmatch(week) or not isinstance(row, dict):
            continue
        screens, controls = row.get("screens"), row.get("controls")
        for screen, value in screens.items() if isinstance(screens, dict) else ():
            if _slug(screen) and isinstance(value, dict) and count(value.get("opened")) and count(value.get("minutes")):
                opened[screen] += value["opened"]
                minutes[screen] += value["minutes"]
        for control, value in controls.items() if isinstance(controls, dict) else ():
            if _slug(control) and count(value):
                used[control] += value
        seen.append(week)
    if not opened and not used:
        return ""
    screens_text = ", ".join(f"{s} {n}, {minutes[s]} min" for s, n in opened.most_common(USE_NAMES))
    used_text = ", ".join(f"{c} {n}" for c, n in used.most_common(USE_NAMES))
    return (f"{app} ({seen[0]} to {seen[-1]}):\n- screens (times opened, minutes there): {screens_text}\n"
            f"- buttons and commands (times used): {used_text}")


def use_text(ctx: Context, *, app: str | None = None) -> str:
    """The sums for a prompt: of every app that isn't strict, or of `app` alone (a strict app's own runs)."""
    if not _on(ctx, "use"):
        return ""
    if app is not None:
        return _use_of(ctx, app)[:USE_CHARS]
    try:
        found, said = _others(ctx)
    except _Unknown:
        return ""
    return "\n\n".join(_sums(found, said, ctx).values())[:USE_CHARS]


def _clean_lists(ctx: Context, now: float) -> None:
    """Once a day, whatever is switched off: it is about what is private."""
    if apps.projects_problem(ctx) or _recent(_table(ctx, _seen_path(ctx), aside=False).get("cleaned"), now) \
            or not any(ctx.projects_dir.glob("*/suggestions.json")):
        return
    try:
        if not suggestions.drop_private(ctx):
            return                                          # not known yet: the next pass looks again
    except Exception as err:
        ctx.log.warning("the suggestions weren't looked through (%s)", type(err).__name__)
        return
    with ctx.lock("learn"):
        files.write_json(_seen_path(ctx), {**_table(ctx, _seen_path(ctx), aside=True), "cleaned": now})


def upkeep(ctx: Context) -> None:
    """The pass's part: look at the notes, sum each app's use log, and take out of the apps' lists of suggestions what
    names an app that is strict now; each once a day."""
    now = ctx.clock()
    try:
        collect(ctx, now)
    except Exception as err:        # the sums go on; only the type is logged: a message or a traceback could hold a note
        ctx.log.warning("the notes weren't looked at (%s)", type(err).__name__)
    _clean_lists(ctx, now)
    if not _on(ctx, "use") or apps.projects_problem(ctx) \
            or _recent(_table(ctx, _seen_path(ctx), aside=False).get("summed"), now):
        return
    for app in apps.apps(ctx, sync=False):
        try:
            sum_use(ctx, app.name, now)
        except Exception as err:    # one app's log never stops the others
            ctx.log.warning("a use log wasn't summed (%s)", type(err).__name__)
    with ctx.lock("learn"):
        files.write_json(_seen_path(ctx), {**_table(ctx, _seen_path(ctx), aside=True), "summed": now})


# ---- the weekly run on the sums (E82) ------------------------------------------------------------------

class BadAnswer(ValueError):
    """An answer of the weekly run that can't be read."""


def _others(ctx: Context) -> tuple[list[apps.App], list[str]]:
    """(the apps that may be in the prompt, the strict apps' names). `_Unknown` when that isn't known. An app whose own
    name or title says a strict one's is left out too."""
    said = sorted(_strict(ctx).said)
    return [a for a in apps.apps(ctx, sync=False)
            if not rules.strict_app(ctx, a.name) and not _names(said, f"{a.name} \n {a.title}")], said


def _sums(found: Sequence[apps.App], said: Sequence[str], ctx: Context) -> dict[str, str]:
    """{app: its sum as a prompt gets it}, without one that says a strict app's name."""
    return {a.name: block for a in found if (block := _use_of(ctx, a.name)) and not _names(said, block)}


def _digest(block: str) -> str:
    return _hash(block)


def _seen_sums(state: Mapping[str, Any]) -> dict[str, Any]:
    value = state.get("sums")
    return value if isinstance(value, dict) else {}


def _due(ctx: Context, now: float) -> dict[str, str]:
    """{app: the digest of its sum} of what the run would get: the changed sums first, as many as the prompt holds.
    {} when it isn't due: once a week at most, and only when a sum has changed since."""
    state = _table(ctx, _seen_path(ctx), aside=False)
    last = state.get("suggested")
    if isinstance(last, (int, float)) and not isinstance(last, bool) and 0 < last <= now and now - last < WEEK:
        return {}                                           # a time in the future counts as never
    try:
        found, said = _others(ctx)
    except _Unknown:
        return {}
    sums, seen = _sums(found, said, ctx), _seen_sums(state)
    changed = [name for name, block in sums.items() if seen.get(name) != _digest(block)]
    if not changed:
        return {}
    out: dict[str, str] = {}
    size = 0
    for name in [*changed, *(n for n in sums if n not in changed)]:
        size += len(sums[name])
        if out and size > SUMS_CHARS:
            break
        out[name] = _digest(sums[name])
    return out


def _purpose(ctx: Context, app: str) -> str:
    """What the app is for: "What it is" of one of its proposals; "" when none says."""
    try:
        found = sorted((apps.app_dir(ctx, app) / "proposals").glob("*.md"))
    except (apps.AppError, OSError):
        return ""
    for path in found:
        text = (files.read_text(path) or "").replace("\r\n", "\n")
        part = re.search(r"^## What it is[ \t]*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
        if part and part[1].strip():
            return " ".join(part[1].split())[:PURPOSE_CHARS]
    return ""


def _noes(ctx: Context, found: Sequence[apps.App], said: Sequence[str], now: float) -> list[str]:
    """What the user said no to in the last year, the newest first, with the reasons."""
    rows = [(s.at, app.name, s) for app in found for s in suggestions.load(ctx, app.name)
            if s.state == "no" and now - s.at < YEAR]
    out: list[str] = []
    size = 0
    for _at, name, s in sorted(rows, key=lambda row: -row[0]):
        line = f"- {name}: {s.text} (reason: {' '.join((s.reason or 'none given').split())})"
        if _names(said, line):
            continue
        size += len(line)
        if size > NOES_CHARS:
            break
        out.append(line)
    return out


def _run_folder(ctx: Context) -> Path:
    return files.safe(ctx.data, "state/learn-run")


def _setup(ctx: Context, task: Task) -> RunSetup:
    """No tools and nothing to write, in an empty folder of the run's own."""
    folder = _run_folder(ctx)
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)
    return RunSetup(cwd=folder, tools=[], wrap_up_message=WRAP_UP)


def _prompt(ctx: Context, task: Task) -> str:
    from .wishes import _fenced            # wishes imports this module
    found, said = _others(ctx)
    listed = []
    for app in found:
        purpose = _purpose(ctx, app.name)
        line = f"- {app.name} ({app.title})"
        listed.append(f"{line}: {purpose}" if purpose and not _names(said, purpose) else line)
    sums = _sums(found, said, ctx)
    use = "\n\n".join(sums[name] for name in task.data["sums"] if name in sums)
    noes = "\n".join(_noes(ctx, found, said, ctx.clock()))
    return phases.render_prompt(ctx, "learn_use.md", apps=_fenced("\n".join(listed)), use=_fenced(use),
                                noes=_fenced(noes or "Nothing yet."))


def _rows(text: str) -> list[Any]:
    """The first five suggestions of an answer; BadAnswer when it can't be read."""
    from . import wishes
    try:
        value = wishes.json_block(text)
    except wishes.BadAnswer as err:
        raise BadAnswer(str(err)) from None
    found = value.get("suggestions") if isinstance(value, dict) else None
    if not isinstance(found, list):
        raise BadAnswer("the block has no list of suggestions")
    return found[:SUGGESTED]


def _settle(ctx: Context, task: Task, result: RunResult) -> Settled:
    """Each suggestion goes to its app's list, or with `"app": null` to the shelf, by Claude. One that names a strict
    app, or an app that isn't there or is strict, is dropped. Written last: that the run was had, and what it saw."""
    shutil.rmtree(_run_folder(ctx), ignore_errors=True)
    if not (result.stop == "finished" or result.stop.startswith(watch.WRAP_UP)):
        return Settled(False, "the run was cut short")
    if not _on(ctx, "use"):
        return Settled(True, "the use sums are switched off")
    try:
        rows = _rows(result.reply)
        found, said = _others(ctx)
    except (BadAnswer, _Unknown) as err:
        return Settled(False, str(err))
    names = {a.name.casefold(): a.name for a in found}
    mine: dict[str, list[dict[str, Any]]] = {}
    shelved: list[str] = []
    for row in rows:
        if not isinstance(row, dict) or "app" not in row or not isinstance(row.get("text"), str) \
                or not row["text"].strip():
            continue
        rests = row.get("rests_on") if isinstance(row.get("rests_on"), str) else ""
        app = row["app"]
        if _names(said, f"{row['text']} \n {rests}"):
            continue
        if app is None:
            shelved.append(row["text"])
        elif isinstance(app, str) and app.casefold() in names:
            mine.setdefault(names[app.casefold()], []).append(
                {"text": row["text"], "source": "use", "rests_on": rests or "your apps' use"})
    unread = 0
    for name, offered in mine.items():
        try:
            suggestions.add(ctx, name, offered)
        except suggestions.Unreadable:
            unread += 1
        except files.Locked:                                # what was added before stays, and isn't added twice
            return Settled(False, BUSY)
    if shelved:
        try:
            with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
                added = shelf.add(ctx, shelved, shelf.BY_CLAUDE)
        except ideas.IdeaError as err:
            return Settled(False, str(err))
        except files.Locked:
            return Settled(False, BUSY)
        if added:
            history.commit(ctx, "ideas", "Ideas for the shelf from your apps' use", [shelf.path(ctx)])
    with ctx.lock("learn"):
        state = _table(ctx, _seen_path(ctx), aside=True)
        files.write_json(_seen_path(ctx), {**state, "suggested": ctx.clock(),
                                           "sums": {**_seen_sums(state), **task.data["sums"]}})
    return Settled(True, f"{unread} lists of suggestions can't be read" if unread else "")


LEARN = phases.Phase(
    name="learn", flow="learn", job=None, role="learn", cost_key="learn", setup=_setup, prompt=_prompt,
    writable=lambda ctx, task: [], wrap_up_writable=lambda ctx, task: [], settle=_settle,
    tries_key=lambda task: runs.tries_key("learn"))
phases.REGISTRY.register(LEARN)


# ---- the flow "learn" ----------------------------------------------------------------------------------

@dataclass
class Learning:
    """No stage: learning waits for nobody."""
    name: str = "learn"
    stages: Mapping[str, StageKind] = field(default_factory=dict)
    upkeep: Sequence[Callable[[Context], None]] = field(default_factory=lambda: (upkeep,))

    def things(self, ctx: Context) -> Iterable[Thing]:
        return []

    def stage(self, ctx: Context, thing: Thing) -> Stage:
        raise ValueError(f"learn has no stages: {thing.key}")

    def tasks(self, ctx: Context, cfg: Config, now: float) -> list[Task]:
        """One run a week at most, while `[learn] use` is on and a sum has changed (E82): else 0 tokens."""
        if not _on(ctx, "use") or apps.projects_problem(ctx) \
                or runs.exhausted(ctx, runs.tries_key("learn"), cfg["runs"]["max_attempts"]):
            return []
        sums = _due(ctx, now)
        if not sums:
            return []
        return [Task("learn", TITLE, float(cfg["costs"]["learn"]), band=queue.BANDS["learn"], phase=LEARN.name,
                     data={"sums": sums})]


FLOW = Learning()
