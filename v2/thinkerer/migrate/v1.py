"""Reading v1's data, for the steps that move it (84 to 87; SPEC 9.2 to 9.4): what is there, as it stands.

It only reads: no write, no lock, no program started. A missing file is normal. A thing that is there and can't
be read is a Problem in `V1.problems`, once, and is never left out in silence; what to do about it is the
migration's to decide. A Problem's `why` is a fixed sentence, so it never quotes a file.
"""
from __future__ import annotations

import json
import math
import os
import re
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from ..store import files, ideas, work

BOM = "\ufeff"
TOML = "projects.toml"
RUNS = "state/runs.json"
LINK = "it is a link, which isn't followed"
IN_THE_WAY = "it isn't a folder"
ODD_RULES = "what it says about privacy or files never read isn't understood, so its project counts as strict"
WHOSE = "it makes its project strict, and which project that is can't be told, so every project counts as strict"
SECTIONS = ("your ideas", "gemini's suggestions")            # of inbox.md, v1's tasks.SECTIONS
OLD_TITLES = ("detail the plan", "answer your guide change", "change the plan to match the guide")


class NotV1(Exception):
    """The folder isn't v1's data; the message says why, in plain words."""


@dataclass(frozen=True)
class Problem:
    path: str                        # from the root, with "/"
    why: str


@dataclass(frozen=True)
class Idea:
    line: str
    gemini: bool
    key: str
    link: Mapping[str, Any] | None   # the entry of state\inbox.json as it stands


@dataclass(frozen=True)
class Proposal:
    path: str
    text: str
    head: ideas.Proposal
    where: str | None                # the project its "Where it lives" names


@dataclass(frozen=True)
class Project:
    name: str
    folder: str                      # its `path` as it stands; "" without one
    table: Mapping[str, Any]
    strict: bool
    itself: bool
    registered: bool                 # in projects.toml; when not, its privacy isn't known, and `strict` False allows nothing


@dataclass(frozen=True)
class Item:
    slug: str
    path: str
    item: Mapping[str, Any]          # item.json whole
    progress: work.Progress | None
    project: str | None
    home: str | None
    requests: bool
    finished: bool


@dataclass(frozen=True)
class OldShape:
    kind: str
    path: str
    count: int = 1


def where_it_lives(text: str, projects: Iterable[str]) -> str | None:
    """The first of `projects` that a proposal's "Where it lives" section names (v1's lab.where_it_lives)."""
    m = re.search(r"^## Where it lives\s*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    section = m.group(1) if m else ""
    for name in projects:
        if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", section, re.IGNORECASE):
            return name
    return None


def _is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def _finite(text: str) -> float:
    """For json.loads: NaN, Infinity and a number too large for a float are no JSON here."""
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("not a finite number")
    return value


def _same(path: str) -> str:
    """A folder's path, for comparing: case and slashes don't count."""
    return os.path.normpath(path.replace("\\", "/")).lower()


def _text_or_none(value: object) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


class V1:
    """One v1 folder. Every call reads the disk again."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.problems: list[Problem] = []
        if not self.root.is_dir():
            raise NotV1(f"{self.root} isn't a folder")
        inside = self.root / "ideas"
        if _is_link(inside) or not inside.is_dir():
            raise NotV1(f"{self.root} has no ideas folder of its own (a link doesn't count), so it isn't v1's data")
        for name in self.names("projects", folders=True):
            if os.path.lexists(self.root / "projects" / name / "app.json"):
                raise NotV1(f"{self.root} has an app.json under projects, so it is the new app's data, not v1's")

    # ---- files -----------------------------------------------------------------------------------

    def data(self, rel: str) -> bytes | None:
        """The file's bytes as they stand; None when it isn't there or can't be read."""
        path = self._path(rel)
        if path is None:
            return None
        try:
            return files.read_bytes(path)
        except (FileNotFoundError, NotADirectoryError):
            self._in_the_way(rel)
        except OSError:
            self._problem(rel, "it can't be opened")
        return None

    def text(self, rel: str) -> str | None:
        """The file as UTF-8, line ends and BOM as they stand."""
        raw = self.data(rel)
        if raw is None:
            return None
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            self._problem(rel, "it isn't UTF-8")
            return None

    def json[T: dict[str, Any] | list[Any]](self, rel: str, default: T) -> T:
        """The file's JSON when it is of `default`'s type, else `default`."""
        text = self.text(rel)
        if text is None:
            return default
        try:
            value = json.loads(text.removeprefix(BOM), parse_float=_finite, parse_constant=_finite)
        except (ValueError, RecursionError):
            self._problem(rel, "it isn't JSON")
            return default
        if not isinstance(value, type(default)):
            self._problem(rel, "it holds another kind of JSON than it should")
            return default
        return value

    def names(self, rel: str, *, folders: bool) -> list[str]:
        """The folders (or the files) in a folder, sorted, links left out; [] when it isn't there."""
        path = self._path(rel)
        if path is None:
            return []
        try:
            with os.scandir(path) as entries:
                listed = [e.name for e in entries]
        except FileNotFoundError:
            self._in_the_way(rel)
            return []
        except NotADirectoryError:
            self._problem(rel, IN_THE_WAY)
            return []
        except OSError:
            self._problem(rel, "it can't be listed")
            return []
        found = []
        for name in listed:
            entry, at = path / name, f"{rel}/{name}"
            try:
                if _is_link(entry):
                    self._problem(at, LINK)
                    continue
                is_folder = entry.is_dir()
                if not is_folder and not entry.is_file():
                    self._problem(at, "it is neither a file nor a folder")
                elif is_folder == folders:
                    found.append(name)
            except OSError:
                self._problem(at, "it can't be looked at")
        return sorted(found)

    # ---- what v1 kept ----------------------------------------------------------------------------

    def ideas(self) -> list[Idea]:
        """The user's lines of inbox.md, then Gemini's."""
        found: dict[str, list[str]] = {name: [] for name in SECTIONS}
        section = ""
        for raw in (self.text("ideas/inbox.md") or "").removeprefix(BOM).splitlines():
            line = raw.strip()
            if line.startswith("## "):
                section = line[3:].strip().lower()
            elif section in found and line.startswith("- ") and line[2:].strip():
                found[section].append(line[2:].strip())
        links: dict[str, Any] = self.json("state/inbox.json", {})
        out = []
        for section in SECTIONS:
            for line in found[section]:
                link = links.get(line)
                if line in links and not isinstance(link, dict):
                    self._problem("state/inbox.json", "an entry isn't an object")
                out.append(Idea(line, section != SECTIONS[0], ideas.idea_key(line),
                                link if isinstance(link, dict) else None))
        return out

    def proposals(self) -> list[Proposal]:
        registered = list(self._toml()[0])
        out = []
        for name in self.names("ideas/proposals", folders=False):
            path = f"ideas/proposals/{name}"
            text = self.text(path) if name.lower().endswith(".md") else None
            if text is not None:
                out.append(Proposal(path, text, ideas.parse_proposal(name, text), where_it_lives(text, registered)))
        return out

    def projects(self) -> list[Project]:
        """projects.toml's in its order, then the folders of projects\\ that aren't in it. One is strict as the new app
        reads it (`reads.strict_app`): by its table, by its own rules.json or that of any of its work, or because its folder
        is a link or can't be looked into (all are, when `projects\\` itself is)."""
        table, unreadable = self._toml()
        found = []
        for name, value in table.items():
            section = value if isinstance(value, dict) else {}
            privacy = section.get("privacy", "normal")
            word = privacy.casefold() if isinstance(privacy, str) else ""
            if not isinstance(value, dict):
                self._problem(TOML, "one of its projects isn't a table, so it counts as strict")
            elif word not in ("normal", "strict"):
                self._problem(TOML, "a project's privacy is neither normal nor strict, so it counts as strict")
            path = section.get("path")
            folder = path if isinstance(path, str) else ""
            strict = not isinstance(value, dict) or word != "normal"
            found.append(Project(name, folder, section, strict, self._itself(name, folder), True))
        known = {p.name.lower() for p in found}
        kept = self.names("projects", folders=True)
        names, folders, every = self._strict_work()
        names |= {name.lower() for name in kept if self._strict_rules(f"projects/{name}/rules.json")}
        unseen = [m[1] for p in self.problems if (m := re.fullmatch(r"projects(?:/([^/]+))?", p.path))]
        names |= {name.lower() for name in unseen if name}
        every = every or None in unseen
        found = [replace(p, strict=p.strict or every or p.name.lower() in names
                         or bool(p.folder.strip()) and _same(p.folder) in folders) for p in found]
        if len(known) < len(found):             # on Windows they share one folder of projects\
            self._problem(TOML, "two of its projects differ only in capitals")
            strict_names = {p.name.lower() for p in found if p.strict}
            found = [replace(p, strict=p.name.lower() in strict_names) for p in found]
        for name in kept:
            if not name.startswith(".") and name.lower() not in known:
                found.append(Project(name, "", {}, unreadable or every or name.lower() in names, self._itself(name, ""),
                                     False))
        return found

    def _strict_rules(self, rel: str) -> bool:
        """Whether a rules.json makes its project strict: it says so, or it is there and can't be read or understood."""
        value: dict[str, Any] = self.json(rel, {})
        if any(p.path == rel for p in self.problems):
            return True
        rules = value.get("rules")
        own = {} if rules is None else rules
        privacy = own.get("privacy") if isinstance(own, dict) else None
        never = own.get("never_read") if isinstance(own, dict) else None
        if not isinstance(own, dict) or not (privacy is None or isinstance(privacy, str)
                                             and privacy.casefold() in ("normal", "strict")) \
                or not (never is None or isinstance(never, list) and all(isinstance(x, str) for x in never)):
            self._problem(rel, ODD_RULES)
            return True
        return isinstance(privacy, str) and privacy.casefold() == "strict"

    def _strict_work(self) -> tuple[set[str], set[str], bool]:
        """What the work in lab\\ makes strict: (the projects' names, in small letters; their folders, as `_same` has
        them; every project, when a work that does so doesn't say whose it is, or a folder of lab\\ can't be looked into)."""
        names: set[str] = set()
        folders: set[str] = set()
        every = False
        for slug in self.names("lab", folders=True):
            rel = f"lab/{slug}/rules.json"
            if not self._strict_rules(rel):
                continue
            item: dict[str, Any] = self.json(f"lab/{slug}/item.json", {})
            project, home = item.get("project"), item.get("home")
            named = _text_or_none(project) or _text_or_none(home) or item.get("kind") == "app"       # a new app names none
            if not named or not all(x is None or isinstance(x, str) for x in (project, home)):
                self._problem(rel, WHOSE)
                every = True
            if text := _text_or_none(project):
                names.add(text.lower())
            if text := _text_or_none(home):
                folders.add(_same(text))
        return names, folders, every or any(re.fullmatch(r"lab(/[^/]+)?", p.path) for p in self.problems)

    def items(self) -> list[Item]:
        """The folders of lab\\ that have an item.json."""
        out = []
        for slug in self.names("lab", folders=True):
            path = f"lab/{slug}"
            at = f"{path}/item.json"
            item: dict[str, Any] = self.json(at, {})
            if not item:
                if not any(p.path == at for p in self.problems):
                    self._problem(at, "there is none, or it is empty, so the folder isn't read as a piece of work")
                continue
            text = self.text(f"{path}/PROGRESS.md")
            progress = None if text is None else work.parse_progress(text)
            out.append(Item(slug, path, item, progress, _text_or_none(item.get("project")),
                            _text_or_none(item.get("home")), item.get("requests") is True,
                            progress is not None and progress.state == "DONE"))
        return out

    def runs(self) -> list[dict[str, Any]]:
        found: list[Any] = self.json(RUNS, [])
        runs = [r for r in found if isinstance(r, dict)]
        if len(runs) < len(found):
            self._problem(RUNS, f"entries that aren't objects: {len(found) - len(runs)}")
        return runs

    def old_shapes(self) -> list[OldShape]:
        """What is kept in a way v1 itself has left behind, which the move converts or drops (SPEC 9.4, case 8)."""
        found = []
        for slug in self.names("lab", folders=True):
            path = f"lab/{slug}"
            guide: dict[str, Any] = self.json(f"{path}/.guide/state.json", {})
            found += [OldShape(f"guide_{key}", f"{path}/.guide/state.json")
                      for key in ("change", "attached") if key in guide]
            found += [OldShape("guide_discussion", f"{path}/.guide/{name}")
                      for name in self.names(f"{path}/.guide", folders=False)
                      if name.lower().startswith("change-") and name.lower().endswith(".md")]
            if self._there(f"{path}/GUIDE-CHANGE.md"):
                found.append(OldShape("guide_discussion", f"{path}/GUIDE-CHANGE.md"))
            if "base_session" in self.json(f"{path}/item.json", {}):
                found.append(OldShape("base_session", f"{path}/item.json"))
        found += [OldShape("ideas_looks", f"ideas/looks/{name}") for name in self.names("ideas/looks", folders=True)]
        titles = sum(not r.get("cost_key") and str(r.get("title", "")).endswith(OLD_TITLES) for r in self.runs())
        if titles:
            found.append(OldShape("cost_title", RUNS, titles))
        if self._there("state/council.json"):
            found.append(OldShape("council", "state/council.json"))
        unlinked = sum(i.gemini and i.link is None for i in self.ideas())
        if unlinked:
            found.append(OldShape("gemini_suggestions", "ideas/inbox.md", unlinked))
        return sorted(found, key=lambda s: (s.kind, s.path))

    # ---- inside ----------------------------------------------------------------------------------

    def _problem(self, rel: str, why: str) -> None:
        problem = Problem(Path(rel).as_posix(), why)
        if problem not in self.problems:
            self.problems.append(problem)

    def _path(self, rel: str) -> Path | None:
        """root / rel, or None (and a Problem) when it mustn't be read."""
        try:
            return files.safe(self.root, rel)
        except files.UnsafePath:
            link = self._link_in(rel)
            if link:
                self._problem(link, LINK)
            else:
                self._problem(rel, "this path is refused, so it isn't read")
        except OSError:
            self._problem(rel, "it can't be looked at")
        return None

    def _link_in(self, rel: str) -> str | None:
        """The way to the first link in rel; None when there is none, or rel doesn't stay inside by its looks."""
        parts = Path(rel).parts
        if ":" in rel or Path(rel).anchor or ".." in parts:
            return None
        for n in range(1, len(parts) + 1):
            if _is_link(self.root.joinpath(*parts[:n])):
                return "/".join(parts[:n])
        return None

    def _in_the_way(self, rel: str) -> None:
        """Something not there is normal; a file where one of its folders should be is not."""
        parts = Path(rel).parts
        for n in range(1, len(parts)):
            if self.root.joinpath(*parts[:n]).is_file():
                self._problem("/".join(parts[:n]), IN_THE_WAY)
                return

    def _there(self, rel: str) -> bool:
        path = self._path(rel)
        return path is not None and os.path.lexists(path)

    def _toml(self) -> tuple[dict[str, Any], bool]:
        """projects.toml's [projects], and whether the file is there and couldn't be read."""
        text = self.text(TOML)
        if text is None:
            return {}, any(p.path == TOML for p in self.problems)
        try:
            table = tomllib.loads(text.removeprefix(BOM)).get("projects", {})
        except (ValueError, RecursionError):
            self._problem(TOML, "it isn't TOML")
            return {}, True
        if not isinstance(table, dict):
            self._problem(TOML, "its projects entry isn't a table")
            return {}, True
        return table, False

    def _itself(self, name: str, folder: str) -> bool:
        """Whether the project is v1 itself."""
        if name.lower() == "_claude":
            return True
        return bool(folder) and _same(folder) in (_same(str(self.root)), _same(str(self.root.resolve())))
