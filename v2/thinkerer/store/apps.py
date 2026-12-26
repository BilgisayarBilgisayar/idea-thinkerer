"""Apps and projects.toml (SPEC 3.3; G2 brief, step 06).

`projects\\<name>\\app.json` says who an app is; `projects.toml` stays the one place for a project's `path`,
privacy and rules, and this is the only module that writes it. Models: v1's `rules.toml_value` and
`rules.set_project_value`, `intake.NAME_RE`/`RESERVED`/`default_name`, `webui.register_app`'s toml block
and `config.load_projects`.
"""
from __future__ import annotations

import copy
import json
import os
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import files
from .ideas import slugify

if TYPE_CHECKING:
    from ..context import Context

KINDS = ("built_here", "your_folder", "itself")
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")          # v1's intake rule
KEY_RE = re.compile(r"[A-Za-z0-9_-]+")
RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))}
SELF = "_claude"                  # the idea thinkerer itself: an app that valid_name would refuse
BOM = "﻿"
BAD_PATH = ("\r", "\n", "\x00")
# what an app without an entry in projects.toml keeps in its rules.json instead (G5 brief, step 38)
SWITCHES = ("privacy", "commands", "internet", "sites", "tools", "allow_gemini", "gemini_checks", "mad_scientist")


class AppError(Exception):
    """A change to an app or to projects.toml that can't be made (nothing was written)."""


@dataclass(frozen=True)
class App:
    name: str
    title: str
    kind: str
    folder: str | None
    picture: str | None
    created: float | None
    from_: tuple[str, ...]            # "from" in app.json
    registered: bool                  # has a [projects.<name>] section
    approving: dict[str, Any] | None  # SPEC 3.3's half-done approval marker


# ---- projects.toml, read -----------------------------------------------------------------------

def _toml_path(ctx_or_path: "Context | Path") -> Path:
    return ctx_or_path if isinstance(ctx_or_path, Path) else ctx_or_path.data / "projects.toml"


def _parse(raw: bytes) -> dict[str, Any]:
    """The parsed file; a leading BOM is stripped for tomllib only. Raises ValueError (also for
    TOMLDecodeError and UnicodeDecodeError, which are ValueErrors)."""
    text = raw.decode("utf-8")
    return tomllib.loads(text[1:] if text.startswith(BOM) else text)


def read_projects(ctx_or_path: "Context | Path") -> dict[str, Any]:
    """The [projects] table of projects.toml (a Context, or the path of the file); {} if the file is
    missing or broken."""
    try:
        value = _parse(files.read_bytes(_toml_path(ctx_or_path))).get("projects", {})
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def projects_problem(ctx: "Context") -> str | None:
    """Why projects.toml can't be read (None when it is fine or isn't there), for Needs you."""
    try:
        raw = files.read_bytes(_toml_path(ctx))
    except FileNotFoundError:
        return None
    except OSError as err:
        return f"projects.toml can't be opened ({type(err).__name__})."
    try:
        value = _parse(raw).get("projects", {})
    except UnicodeDecodeError:
        return "projects.toml isn't UTF-8 text."
    except ValueError as err:
        return f"projects.toml has a mistake ({err})."
    if not isinstance(value, dict):
        return "projects.toml has `projects` as something other than a table."
    return None


def _refresh(ctx: "Context") -> None:
    ctx.projects = read_projects(ctx)


# ---- names -------------------------------------------------------------------------------------

def valid_name(name: str) -> bool:
    """Letters, digits, - and _ (up to 64, starting with a letter or digit), and no reserved device name."""
    return bool(NAME_RE.fullmatch(name)) and name.lower() not in RESERVED


def _may_exist(name: str) -> bool:
    return valid_name(name) or name == SELF


def project_section(projects: dict[str, Any], name: str) -> tuple[str, dict[str, Any]] | None:
    """(the spelling projects.toml uses, its section) for `name`, matched without regard to case as Windows
    does for folders (the toml's spelling is the authority); None when there is no such table."""
    section = projects.get(name)
    if isinstance(section, dict):
        return name, section
    low = name.lower()
    for spelled, section in projects.items():
        if spelled.lower() == low and isinstance(section, dict):
            return spelled, section
    return None


def settings_of(ctx: "Context", name: str, projects: dict[str, Any] | None = None) -> dict[str, Any]:
    """The app's own settings, wherever they are kept: its section of projects.toml (`projects`: that table, when the
    caller has it), or for an app without one the `SWITCHES` in `projects\\<name>\\rules.json`. {} when that can't be
    told or read, so that nothing is allowed by a file nobody could read."""
    projects = read_projects(ctx) if projects is None else projects
    if projects_problem(ctx):                        # asked after the read: it may have broken while it was read
        return {}
    found = project_section(projects, name)
    if found is not None:
        return dict(found[1])
    if any(spelled.casefold() == name.casefold() for spelled in projects):
        return {}                                    # there, but no table
    try:
        text = files.read_text(app_dir(ctx, name) / "rules.json")
        value = json.loads(text.removeprefix(BOM)) if text is not None else {}
    except (AppError, ValueError, RecursionError):
        return {}
    own = value.get("rules") if isinstance(value, dict) else None
    return {key: own[key] for key in SWITCHES if key in own} if isinstance(own, dict) else {}


def _dirs(path: Path) -> list[str]:
    try:
        return [p.name for p in path.iterdir() if p.is_dir()]
    except OSError:
        return []


def taken_names(ctx: "Context") -> dict[str, str]:
    """lower-case name -> the name as spelled, from `projects\\*\\`, projects.toml and `copies\\*\\`
    (as v1's intake did)."""
    out: dict[str, str] = {}
    for name in (*_dirs(ctx.projects_dir), *read_projects(ctx), *_dirs(ctx.copies)):
        out.setdefault(name.lower(), name)
    return out


def name_from_title(title: str, ctx: "Context") -> str:
    """The app's name for a title (SPEC 3.3 step 1): its slug ("app" when nothing is left), `-app` after
    a reserved name, then `-2`, `-3` ... until it is free without regard to case."""
    base = slugify(title, default="app")
    if base.lower() in RESERVED:
        base += "-app"
    taken = taken_names(ctx)
    name, n = base, 2
    while name.lower() in taken:
        name, n = f"{base}-{n}", n + 1
    return name


# ---- app.json ----------------------------------------------------------------------------------

def app_dir(ctx: "Context", name: str) -> Path:
    """`projects\\<name>\\`; AppError for a name that could leave `projects\\`."""
    if not name or name in (".", "..") or any(c in name for c in "/\\:\x00") or name != name.strip():
        raise AppError(f"{name!r} isn't an app name.")
    try:
        return files.safe(ctx.projects_dir, name)
    except files.UnsafePath as err:
        raise AppError(f"{name!r} isn't an app name ({err}).") from err


def _str_or_none(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _build(name: str, data: dict[str, Any] | None, project: dict[str, Any] | None) -> App | None:
    """An App from app.json's dict and the toml section (either may be None; not both)."""
    if data is None:
        if project is None:
            return None
        data = {"title": name, "kind": "your_folder"}
    kind = data.get("kind")
    if kind not in KINDS:
        return None
    title = data.get("title")
    created = data.get("created")
    origin = data.get("from")
    folder = _str_or_none(data.get("folder"))
    if project is not None:
        if isinstance(project.get("path"), str) and project["path"]:
            folder = project["path"]                       # projects.toml is the authority
    approving = data.get("approving")
    return App(name=name, title=title if isinstance(title, str) and title.strip() else name,
               kind=str(kind), folder=folder, picture=_str_or_none(data.get("picture")),
               created=float(created) if isinstance(created, (int, float)) and not isinstance(created, bool)
               else None,
               from_=tuple(x for x in origin if isinstance(x, str)) if isinstance(origin, list) else (),
               registered=project is not None,
               approving=approving if isinstance(approving, dict) else None)


def _read_app_json(ctx: "Context", name: str) -> dict[str, Any] | None:
    try:
        path = app_dir(ctx, name) / "app.json"
    except AppError:
        return None
    data = files.read_json(path, None)
    return data if isinstance(data, dict) else None


def load_app(ctx: "Context", name: str) -> App | None:
    """The app, or None when its app.json is missing or broken (a hand-added toml entry with no
    app.json is listed by `apps()`, not here)."""
    data = _read_app_json(ctx, name)
    if data is None:
        return None
    found = project_section(read_projects(ctx), name)
    return _build(found[0] if found else name, data, found[1] if found else None)


def save_app(ctx: "Context", data: dict[str, Any]) -> None:
    """Write `projects\\<name>\\app.json` (atomically, under `app-<name>`); AppError for an invalid
    name or kind. `_claude` is the one name that isn't valid for a new app but is allowed here."""
    name = data.get("name")
    if not isinstance(name, str) or not _may_exist(name):
        raise AppError(f"{name!r} isn't a name an app can have.")
    if data.get("kind") not in KINDS:
        raise AppError(f"{data.get('kind')!r} isn't a kind of app (one of {', '.join(KINDS)}).")
    folder = data.get("folder")
    if folder is not None and (not isinstance(folder, str) or any(c in folder for c in BAD_PATH)):
        raise AppError("The app's folder isn't a path projects.toml can hold.")
    path = app_dir(ctx, name) / "app.json"
    with ctx.lock(f"app-{name}"):
        for other in _dirs(ctx.projects_dir):
            if other != name and other.lower() == name.lower():
                raise AppError(f"{name} would overwrite the app {other} (a name that differs only in case).")
        files.write_json(path, data)


def _sync_folder(ctx: "Context", name: str, folder: str) -> None:
    """Set only "folder" in an existing app.json, under its lock (hand edits and extra keys stay)."""
    with ctx.lock(f"app-{name}"):
        data = _read_app_json(ctx, name)
        if data is None or data.get("folder") == folder:
            return
        data["folder"] = folder
        files.write_json(app_dir(ctx, name) / "app.json", data)


def apps(ctx: "Context", *, sync: bool = True) -> list[App]:
    """Every app, sorted by name: each `projects\\<name>\\app.json` and each `[projects.<name>]`.
    projects.toml's `path` wins over app.json's `folder`, and with `sync` the app.json is corrected."""
    projects = read_projects(ctx)
    names: dict[str, str] = {}                       # lower case -> the spelling (projects.toml's wins)
    for n in _dirs(ctx.projects_dir):
        if (ctx.projects_dir / n / "app.json").is_file():
            names.setdefault(n.lower(), n)
    for n, v in projects.items():
        if isinstance(v, dict):
            names[n.lower()] = n
    out: list[App] = []
    for name in sorted(names.values(), key=lambda n: (n.lower(), n)):
        project = projects[name] if isinstance(projects.get(name), dict) else None
        data = _read_app_json(ctx, name)
        app = _build(name, data, project)
        if app is None:
            continue
        if sync and data is not None and app.folder and data.get("folder") != app.folder:
            try:
                _sync_folder(ctx, name, app.folder)
            except AppError:
                pass
        out.append(app)
    return out


# ---- projects.toml, written --------------------------------------------------------------------

def toml_value(v: Any) -> str:
    """A TOML value: true/false, an array of strings, or a string (JSON quoting, which TOML reads the same)."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, list):
        return "[" + ", ".join(json.dumps(str(x)) for x in v) + "]"
    return json.dumps(str(v))


def _expected(value: Any) -> Any:
    """What `toml_value(value)` reads back as."""
    if isinstance(value, (bool, list)):
        return [str(x) for x in value] if isinstance(value, list) else value
    return str(value)


def _read_file(ctx: "Context") -> tuple[str, str, bool]:
    """(text without BOM, its line end, had a BOM); AppError when the file isn't there or isn't UTF-8."""
    try:
        raw = _toml_path(ctx).read_bytes().decode("utf-8")
    except FileNotFoundError:
        raise AppError("projects.toml isn't there.") from None
    except (OSError, UnicodeDecodeError) as err:
        raise AppError(f"projects.toml can't be read ({type(err).__name__}).") from err
    bom = raw.startswith(BOM)
    if bom:
        raw = raw[1:]
    return raw, "\r\n" if "\r\n" in raw else "\n", bom


def _write_file(ctx: "Context", text: str, bom: bool) -> None:
    files.write_bytes(_toml_path(ctx), ((BOM if bom else "") + text).encode("utf-8"))
    _refresh(ctx)


def _tables(text: str) -> dict[str, Any]:
    try:
        value = tomllib.loads(text)
    except tomllib.TOMLDecodeError as err:
        raise AppError(f"projects.toml doesn't read as TOML ({err}).") from err
    return value


def _check_key(key: str) -> None:
    if not KEY_RE.fullmatch(key):
        raise AppError(f"{key!r} isn't a key projects.toml can take here.")


def set_project_value(ctx: "Context", name: str, key: str, value: Any) -> None:
    """F002: set one key of [projects.<name>] in projects.toml, leaving every other line, comment and line
    ending as it is (a multi-line array is replaced whole). The result is read back, and must differ from
    the old file's only in that key, before it replaces the file; AppError, and nothing written, if the
    file is missing, the project isn't in it, or the result doesn't come out right."""
    set_project_values(ctx, name, {key: value})


def set_project_values(ctx: "Context", name: str, values: Mapping[str, Any]) -> None:
    """`set_project_value` for several keys in one write: all of them, or none."""
    for key in values:
        _check_key(key)
    with ctx.lock("projects-toml"):
        _set_values(ctx, name, values)


def _set_value(ctx: "Context", name: str, key: str, value: Any) -> None:
    """`set_project_value` with the `projects-toml` lock already held by the caller."""
    _set_values(ctx, name, {key: value})


def _set_line(lines: list[str], start: int, key: str, value: Any) -> None:
    """Put `key = value` into the table whose header is `lines[start]`."""
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^\s*\[", lines[i])), len(lines))
    new = f"{key} = {toml_value(value)}"
    at = next((i for i in range(start + 1, end) if re.match(rf"^\s*{re.escape(key)}\s*=", lines[i])), None)
    if at is None:
        keys = [i for i in range(start + 1, end) if re.match(r"^\s*[A-Za-z0-9_-]+\s*=", lines[i])]
        last = keys[-1] if keys else start
        if keys and re.match(r"^[^=]*=\s*\[", lines[last]):     # the last key's array may go on over lines
            while last < end - 1 and "]" not in lines[last]:
                last += 1
        lines.insert(last + 1, new)
    else:
        stop = at
        if re.match(r"^[^=]*=\s*\[", lines[at]):          # an array may go on over several lines
            while stop < end - 1 and "]" not in lines[stop]:
                stop += 1
        old = lines[at]
        comment = ""
        if stop == at and "#" in old:                      # keep its comment, if it's really one
            head, _, tail = old.partition("#")
            try:
                tomllib.loads(head)
                comment = " " * max(1, len(head) - len(new)) + "#" + tail
            except tomllib.TOMLDecodeError:
                pass
        lines[at:stop + 1] = [new + comment]


def _set_values(ctx: "Context", name: str, values: Mapping[str, Any]) -> None:
    raw, nl, bom = _read_file(ctx)
    lines = raw.replace("\r\n", "\n").split("\n")
    n = re.escape(name)
    header = re.compile(rf"^\s*\[\s*projects\s*\.\s*(?:{n}|\"{n}\"|'{n}')\s*\]\s*(#.*)?$")
    start = next((i for i, x in enumerate(lines) if header.match(x)), None)
    if start is None:
        raise AppError(f"{name} isn't in projects.toml.")
    for key, value in values.items():
        _set_line(lines, start, key, value)
    text = nl.join(lines)
    unsafe = AppError("projects.toml couldn't be changed safely, so nothing was changed. Change it by "
                      "hand, or apply the change to this idea only.")
    try:
        before, after = tomllib.loads(raw), tomllib.loads(text)
        section = before["projects"][name]
        if not isinstance(section, dict):
            raise unsafe
        section.update({key: _expected(value) for key, value in values.items()})
    except (tomllib.TOMLDecodeError, KeyError, TypeError):
        raise unsafe from None
    if after != before:
        raise unsafe
    _write_file(ctx, text, bom)


def _comment_at(line: str) -> int | None:
    """Where the comment of a `key = value` line starts: the first `#` with a whole value before it."""
    for at, char in enumerate(line):
        if char == "#":
            try:
                tomllib.loads(line[:at])
            except tomllib.TOMLDecodeError:
                continue
            return at
    return None


def drop_project_value(ctx: "Context", name: str, key: str) -> bool:
    """Take one key out of [projects.<name>], leaving every other byte of projects.toml as it is; a comment on the key's
    line stays on a line of its own. False when the section has no such key. The result is read back, and must differ
    from the old file's only in that key, before it replaces the file; AppError, and nothing written, if the file is
    missing or broken, the project isn't in it, or the result doesn't come out right."""
    _check_key(key)
    unsafe = AppError("projects.toml couldn't be changed safely, so nothing was changed. Change it by hand.")
    with ctx.lock("projects-toml"):
        raw, _, bom = _read_file(ctx)
        before = _tables(raw)
        table = before.get("projects")
        section = table.get(name) if isinstance(table, dict) else None
        if not isinstance(section, dict):
            raise AppError(f"{name} isn't in projects.toml.")
        if key not in section:
            return False
        lines = re.findall(r"[^\n]*\n|[^\n]+$", raw)     # each with its own line end
        n = re.escape(name)
        header = re.compile(rf"^\s*\[\s*projects\s*\.\s*(?:{n}|\"{n}\"|'{n}')\s*\]\s*(#.*)?$")
        start = next((i for i, x in enumerate(lines) if header.match(x)), None)
        if start is None:
            raise unsafe
        end = next((i for i in range(start + 1, len(lines)) if re.match(r"^\s*\[", lines[i])), len(lines))
        at = next((i for i in range(start + 1, end) if re.match(rf"^\s*{re.escape(key)}\s*=", lines[i])), None)
        if at is None:
            raise unsafe
        stop = at
        if re.match(r"^[^=]*=\s*\[", lines[at]):          # an array may go on over several lines
            while stop < end - 1 and "]" not in lines[stop]:
                stop += 1
        old = lines[at]
        comment = _comment_at(old) if stop == at else None
        indent = old[:len(old) - len(old.lstrip(" \t"))]
        lines[at:stop + 1] = [] if comment is None else [indent + old[comment:]]
        text = "".join(lines)
        del section[key]
        if _tables(text) != before:
            raise unsafe
        _write_file(ctx, text, bom)
    return True


def _parts(folder: str) -> tuple[str, ...]:
    try:
        resolved = Path(folder).resolve()
    except (OSError, RuntimeError, ValueError):       # a path that can't be resolved is compared as written
        resolved = Path(os.path.abspath(folder))
    return tuple(os.path.normcase(p) for p in resolved.parts)


def _same_place(a: str, b: str) -> bool:
    """Two folders compared by whole resolved path parts, case ignored on Windows."""
    return _parts(a) == _parts(b)


def _check_folder(ctx: "Context", folder: Any, own: str | None) -> str:
    """`folder` as a clean string, or AppError: no \\r, \\n or NUL, and not another project's path."""
    if not isinstance(folder, str) or not folder.strip():
        raise AppError("A folder is needed.")
    if any(c in folder for c in BAD_PATH):
        raise AppError("The folder's path has a character projects.toml can't hold.")
    for other, section in read_projects(ctx).items():
        if other == own or not isinstance(section, dict):
            continue
        path = section.get("path")
        if isinstance(path, str) and path and _same_place(path, folder):
            raise AppError(f"That folder is already registered as {other}.")
    return folder


def add_project(ctx: "Context", name: str, fields: dict[str, Any], comment: str) -> None:
    """Append `# <comment>` and a `[projects.<name>]` section to projects.toml (the one place a section is
    added), changing nothing else, keeping its line endings and BOM; AppError, and nothing written, for an
    invalid name, a name already registered or spelled in another case by another folder, a bad or already
    registered `path`, a key that isn't `[A-Za-z0-9_-]+`, or a result that doesn't read back as given."""
    if not _may_exist(name):
        raise AppError("Give the project a name of letters, digits, - and _ (up to 64), like my-app.")
    for key in fields:
        _check_key(key)
    one_line = " ".join(re.sub(r"[\r\n\x00]+", " ", comment).split())
    with ctx.lock("projects-toml"):
        if "path" in fields:                            # inside the lock: two adds can't both pass it
            _check_folder(ctx, fields["path"], name)
        try:
            raw, nl, bom = _read_file(ctx)
        except AppError:
            if _toml_path(ctx).exists():
                raise
            raw, nl, bom = "", "\n", False
        before = _tables(raw)
        registered = before.get("projects", {})
        if not isinstance(registered, dict):
            raise AppError("projects.toml has `projects` as something other than a table.")
        if any(k.lower() == name.lower() for k in registered):
            raise AppError(f"{name} is already in projects.toml.")
        if any(low == name.lower() and spelled != name for low, spelled in taken_names(ctx).items()):
            raise AppError(f"A project with the name {name} (in another case) already exists.")
        add = ([f"# {one_line}"] if one_line else []) + [f"[projects.{name}]"]
        add += [f"{key} = {toml_value(value)}" for key, value in fields.items()]
        text = raw
        if text and not text.endswith("\n"):
            text += nl
        if text.strip():
            text += nl
        text += nl.join(add) + nl
        expected = copy.deepcopy(before)
        expected.setdefault("projects", {})[name] = {k: _expected(v) for k, v in fields.items()}
        if _tables(text) != expected:
            raise AppError("projects.toml couldn't take it, so nothing was changed.")
        _write_file(ctx, text, bom)


def set_folder(ctx: "Context", name: str, folder: str) -> None:
    """Point a registered project at `folder`: projects.toml's `path` first, then `"folder"` in app.json
    if there is one (its other keys stay); AppError for a bad folder or another project's."""
    _check_key("path")
    with ctx.lock("projects-toml"):                     # the check and the write under one lock
        folder = _check_folder(ctx, folder, name)
        _set_value(ctx, name, "path", folder)
    _sync_folder(ctx, name, folder)
