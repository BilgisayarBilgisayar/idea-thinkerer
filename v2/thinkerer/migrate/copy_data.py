"""copy-data (SPEC 9.1): a copy of v1's live data to build and test against.

The source is only read: nothing here opens a file there for writing, runs git or changes a mode.
The copy is made in `<to>.partial`, then swapped in by renames, so a crash or a locked file leaves
the earlier copy whole (or a `.partial` / `.old` folder), never half of either under `<to>`.
"""
from __future__ import annotations

import fnmatch
import os
import shutil
import stat
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from collections.abc import Iterable
from typing import Any, Callable

from ..context import BadDataRoot, check_data_root
from ..flows import rules
from ..store import files
from ..store.files import write_text as save_text      # the one place that writes (store\files.py)

CODE = Path(__file__).resolve().parent.parent.parent          # v2\
FOLDERS = ("ideas", "projects", "lab", "state", "logs")        # copied when present; copies\ only on request
CACHE_DIRS = {"node_modules", ".build-cache", "__pycache__"}
DATA_SUFFIXES = (".mat", ".gcf")
STATE_NAMES = ("lock.json", "reply.lock", "current_run.json", "current_reply.json", "gate.json",
               "agy-gate.json", "gate-*.json", "settings-*.json", "run-settings.json", "agy-run-settings.json")
LOCK_AGE = 3 * 3600                    # v1's rule: a pass lock older than this is stale
PAUSE_TEXT = "made by copy-data: v2 never runs live work on this copy (dry runs only)\n"

RUNTIME, DATA, STRICT, LINKS, NOT_ASKED = "runtime", "data", "strict", "links", "not asked for"
HEADINGS = ((STRICT, "Strict projects (whole folders)"), (DATA, "Data rules"),
            (RUNTIME, "Runtime and caches"), (LINKS, "Links and other non-files (never followed)"),
            (NOT_ASKED, "Not asked for"))


class CopyRefused(Exception):
    """copy-data won't run (or failed), with the reason in plain words."""


@dataclass
class Skip:
    section: str
    parts: tuple[str, ...]            # path relative to the copy
    reason: str
    folder: bool = False
    files: int = 1


@dataclass
class Result:
    to: Path
    rows: dict[str, list[int]] = field(default_factory=dict)       # top name -> [files, bytes]
    skips: list[Skip] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def files(self) -> int:
        return sum(r[0] for r in self.rows.values())

    @property
    def size(self) -> int:
        return sum(r[1] for r in self.rows.values())

    def summary(self) -> str:
        folders = sum(1 for s in self.skips if s.folder)
        left = sum(s.files for s in self.skips if s.section != NOT_ASKED)
        text = (f"copied {self.files} files ({human(self.size)}) into {self.to}; left out {left} files "
                f"({folders} whole folders); see COPIED.md")
        return text + "".join(f"; {n}" for n in self.notes)


@dataclass
class Scope:
    """Data patterns that hold under one folder of the source, with the sub-folders (app, repo)
    whose contents they also hold for as if the sub-folder were the root."""
    patterns: list[tuple[str, str]] = field(default_factory=list)   # (pattern, label)
    subs: set[str] = field(default_factory=set)


Parts = tuple[str, ...]                          # a path as its parts, relative to the copy
Active = tuple[tuple[Parts, Scope], ...]       # the scopes that hold where the copy is now


def human(n: float) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{int(n)} bytes" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


def _key(parts: Iterable[str]) -> tuple[str, ...]:
    return tuple(os.path.normcase(p) for p in parts)


def _norm(path: object) -> str:
    return os.path.normcase(os.path.normpath(str(path))) if str(path).strip() else ""


def remove_tree(path: Path) -> None:
    """Remove a folder, even the read-only files git keeps in .git\\objects (as v1's copies.remove_tree)."""
    def writable(func: Callable[[str], Any], name: str, _exc: BaseException) -> None:
        os.chmod(name, stat.S_IWRITE)
        func(name)

    if os.path.lexists(path):
        shutil.rmtree(path, onexc=writable)


# ---------- the checks ----------

def _inside(child: Path, parent: Path) -> bool:
    a, b = _key(child.parts), _key(parent.parts)
    return a[:len(b)] == b


def check(source: Path, to: Path, code: Path, clock: Callable[[], float]) -> tuple[Path, Path]:
    """The resolved (source, to), or CopyRefused saying why not. Writes nothing."""
    source = Path(source).resolve()
    if not (source / "ideas").is_dir() or not (source / "runner" / "idle_runner.py").is_file():
        raise CopyRefused(f"{source} doesn't look like v1's folder (it needs ideas\\ and runner\\idle_runner.py)")
    try:
        to = check_data_root(to, code)
    except BadDataRoot as err:
        raise CopyRefused(f"--to can't be a data folder: {err}") from None
    if to == source:
        raise CopyRefused("--to is the same folder as --from")
    if _inside(to, source) and _key(to.parts) != _key((source / "v2-data").parts):
        raise CopyRefused("--to is inside --from; the only place allowed there is v2-data")
    if _inside(source, to):
        raise CopyRefused("--from is inside --to")
    if to.exists():
        if not to.is_dir():
            raise CopyRefused(f"{to} is a file, not a folder")
        if any(to.iterdir()) and not (to / "COPIED.md").is_file():
            raise CopyRefused(f"{to} isn't empty and isn't an earlier copy (it has no COPIED.md), so it "
                              "is left alone")
    lock = files.read_json(source / "state" / "lock.json", {})
    pid, started = lock.get("pid"), lock.get("started")
    if (isinstance(pid, int) and files.pid_alive(pid) and isinstance(started, (int, float))
            and clock() - started < LOCK_AGE):
        raise CopyRefused("v1 is running a pass; try again when it ends")
    return source, to


# ---------- what to leave out ----------

def read_projects(source: Path) -> dict[str, dict[str, Any]]:
    path = source / "projects.toml"
    if not path.is_file():
        return {}
    try:
        with open(path, "rb") as f:
            table = tomllib.load(f).get("projects", {})
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError) as err:
        raise CopyRefused(f"projects.toml can't be read ({type(err).__name__}), so strict projects can't "
                          "be told apart; nothing is copied") from None
    if not isinstance(table, dict):
        raise CopyRefused("projects.toml has no [projects] table I can read; nothing is copied")
    return {str(k): v for k, v in table.items() if isinstance(v, dict)}


def project_patterns(name: str, entry: dict[str, Any]) -> list[tuple[str, str]]:
    """The project's data rules as v1's lab.project_deny_rules gathers them (extra_deny and the
    folder's .claude\\settings.json permissions.deny, read only), plus the never_read of its
    .claude_audits\\config.json, as (pattern, label)."""
    path = str(entry.get("path") or "")
    deny = [x for x in (entry.get("extra_deny") or []) if isinstance(x, str)] \
        if isinstance(entry.get("extra_deny"), list) else []
    never = []
    folder_text = str(entry.get("folder") or path)
    if folder_text.strip():
        folder = Path(folder_text)
        perms = files.read_json(folder / ".claude" / "settings.json", {}).get("permissions")
        if isinstance(perms, dict) and isinstance(perms.get("deny"), list):
            deny += [x for x in perms["deny"] if isinstance(x, str)]
        audits = files.read_json(folder / ".claude_audits" / "config.json", {}).get("never_read")
        if isinstance(audits, list):
            never = [g for g in audits if isinstance(g, str) and g.strip()]
    patterns = rules.data_patterns(deny + rules.pattern_rules(never), path)
    return [(p, f"data rule {p} of project {name}") for p in patterns]


class Plan:
    """Which folders of the source are left out whole, and which data patterns hold where."""

    def __init__(self, source: Path, with_copies: bool) -> None:
        self.projects = read_projects(source)
        self.strict: dict[Parts, str] = {}       # folder (relative, normcased parts) -> reason
        self.scopes: dict[Parts, Scope] = {}
        patterns = {n: project_patterns(n, e) for n, e in self.projects.items()}
        for name, entry in self.projects.items():
            if entry.get("privacy") == "strict":
                why = f"strict project {name}"
                self.strict[_key(("copies", name))] = why
                self.strict[_key(("projects", name, "attachments"))] = why
            self.add(("projects", name), patterns[name])
            if with_copies:
                self.add(("copies", name), patterns[name])
        lab = source / "lab"
        for item_dir in sorted(lab.iterdir()) if lab.is_dir() else []:
            if not item_dir.is_dir() or item_dir.is_symlink():
                continue
            base = ("lab", item_dir.name)
            item = files.read_json(item_dir / "item.json", {})
            own = files.read_json(item_dir / "rules.json", {}).get("rules")
            own = own if isinstance(own, dict) else {}
            owner = self.owner(item)
            requests = next((n for n in self.projects if _key([item_dir.name]) == _key([n + "-requests"])), None)
            target = owner or requests
            if own.get("privacy") == "strict":
                self.strict[_key(base)] = "strict work item (its rules.json)"
            elif target and self.projects[target].get("privacy") == "strict":
                self.strict[_key(base)] = f"strict project {target}"
            mine = [(p, f"data rule {p} of this work item") for p in rules.data_patterns(
                rules.pattern_rules([x for x in own.get("never_read", []) if isinstance(x, str)])
                if isinstance(own.get("never_read"), list) else [])]
            self.add(base, (patterns[owner] if owner else []) + mine, subs=("app", "repo"))

    def add(self, base: Parts, patterns: list[tuple[str, str]], subs: Parts = ()) -> None:
        if patterns:
            scope = self.scopes.setdefault(_key(base), Scope())
            scope.patterns += patterns
            scope.subs |= {_key([s])[0] for s in subs}

    def owner(self, item: dict[str, Any]) -> str | None:
        """The project an item.json names, by `project` (name or folder) or by `home` (its folder)."""
        for name, entry in self.projects.items():
            path = _norm(entry.get("path") or "")
            project, home = str(item.get("project") or ""), item.get("home") or ""
            if (project and (_key([project]) == _key([name]) or (path and _norm(project) == path))) \
                    or (path and home and _norm(home) == path):
                return name
        return None


# ---------- the copy ----------

class Copier:
    def __init__(self, plan: Plan, dest: Path, result: Result) -> None:
        self.plan, self.dest, self.result = plan, dest, result

    def skip(self, section: str, parts: Parts, reason: str, folder: bool = False, count: int = 1) -> None:
        self.result.skips.append(Skip(section, parts, reason, folder, count))

    def copy_dir(self, src: Path, parts: Parts, active: Active) -> None:
        dst = self.dest.joinpath(*parts)
        os.makedirs(dst, exist_ok=True)
        with os.scandir(src) as it:
            entries = sorted(it, key=lambda e: e.name.casefold())
        for e in entries:
            child = parts + (e.name,)
            if e.is_symlink() or e.is_junction():
                self.skip(LINKS, child, "a link, never followed")
            elif e.is_dir(follow_symlinks=False):
                self.dir_entry(e, child, active)
            elif e.is_file(follow_symlinks=False):
                self.file_entry(e, child, active)
            else:
                self.skip(LINKS, child, "not a regular file")
        st = os.stat(src)
        os.utime(dst, ns=(st.st_atime_ns, st.st_mtime_ns))

    def dir_entry(self, e: os.DirEntry[str], parts: Parts, active: Active) -> None:
        key = _key(parts)
        low = e.name.casefold()
        why = self.plan.strict.get(key)
        if why:
            return self.skip(STRICT, parts, why, True, count_files(e.path))
        if low in CACHE_DIRS:
            reason = f"{e.name}, never copied"
        elif os.path.isfile(os.path.join(e.path, "pyvenv.cfg")):
            reason = "a virtual environment (it holds pyvenv.cfg)"
        elif low == "phone" and key[0] == "state":
            reason = "state\\phone holds the pairing key"
        else:
            scope = self.plan.scopes.get(key)
            return self.copy_dir(Path(e.path), parts, active + ((key, scope),) if scope else active)
        self.skip(RUNTIME, parts, reason, True, count_files(e.path))

    def file_entry(self, e: os.DirEntry[str], parts: Parts, active: Active) -> None:
        found = self.left_out(e.name, parts, active)
        if found:
            return self.skip(found[0], parts, found[1])
        shutil.copy2(e.path, self.dest.joinpath(*parts))
        row = self.result.rows.setdefault(parts[0], [0, 0])
        row[0] += 1
        row[1] += e.stat().st_size

    def left_out(self, name: str, parts: Parts, active: Active) -> tuple[str, str] | None:
        low = name.lower()
        in_git = ".git" in _key(parts[:-1])
        if low.endswith(".tmp"):
            return RUNTIME, "*.tmp"
        if in_git:
            return (RUNTIME, "git's own lock file") if low.endswith(".lock") else None
        if _key(parts[:1]) == ("state",) and len(parts) > 1:
            for pattern in STATE_NAMES:
                if fnmatch.fnmatchcase(low, pattern):
                    return RUNTIME, f"v1 runtime file ({pattern})"
        if low.endswith(DATA_SUFFIXES):
            return DATA, f"{low[low.rindex('.'):]} files are never copied"
        for base, scope in active:
            rel = parts[len(base):]
            for cand in [rel] + ([rel[1:]] if len(rel) > 1 and _key(rel[:1])[0] in scope.subs else []):
                path = "/".join(cand)
                for pattern, label in scope.patterns:
                    if rules.is_data(path, [pattern]):
                        return DATA, label
        return None


def count_files(path: str) -> int:
    return sum(len(names) for _r, _d, names in os.walk(path))


def describe(result: Result, with_copies: bool, clock: Callable[[], float]) -> str:
    """COPIED.md: paths relative to the copy; a skipped folder is one line."""
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(clock()))
    out = ["# The copy of the live data", "",
           f"Made by `copy-data` on {when} from the v1 folder, with copies: {'yes' if with_copies else 'no'}.",
           "v2 runs only dry runs here: PAUSE is set.", "", "## Copied", "| Folder | Files | Size |", "|---|---|---|"]
    for name, (n, size) in sorted(result.rows.items()):
        out.append(f"| {name if name == 'projects.toml' else name + chr(92)} | {n} | {human(size)} |")
    out += [f"| Total | {result.files} | {human(result.size)} |", "", "## Left out"]
    for section, heading in HEADINGS:
        groups: dict[tuple[Parts, str], list[Parts]] = {}
        lines = []
        for s in result.skips:
            if s.section != section:
                continue
            if s.folder:
                lines.append(f"- {chr(92).join(s.parts)}\\  ({s.reason}; {s.files} files)")
            else:
                groups.setdefault((s.parts[:-1], s.reason), []).append(s.parts)
        for (parent, reason), found in groups.items():
            if len(found) == 1:
                lines.append(f"- {chr(92).join(found[0])}  ({reason})")
            else:
                lines.append(f"- {chr(92).join(parent)}\\  ({len(found)} files: {reason})")
        out += ["", f"### {heading}"] + (sorted(lines) or ["- none"])
    return "\n".join(out) + "\n"


def run(source: Path, to: Path, *, with_copies: bool = False, code: Path = CODE,
        clock: Callable[[], float] = time.time) -> Result:
    """Copy `source` (a v1 root) into `to`, replacing an earlier copy. Raises CopyRefused."""
    source, to = check(source, to, code, clock)
    partial, old = to.with_name(to.name + ".partial"), to.with_name(to.name + ".old")
    plan = Plan(source, with_copies)
    if not to.exists() and (old / "COPIED.md").is_file():
        os.rename(old, to)                         # a crash between the two renames of a swap: put it back
    remove_tree(partial)
    remove_tree(old)
    result = Result(to)
    try:
        os.makedirs(partial)
        copier = Copier(plan, partial, result)
        for name in FOLDERS + (("copies",) if with_copies else ()):
            src = source / name
            if src.is_symlink() or src.is_junction():
                copier.skip(LINKS, (name,), "a link, never followed")
            elif src.is_dir():
                copier.copy_dir(src, (name,), ())
        if not with_copies and (source / "copies").is_dir():
            copier.skip(NOT_ASKED, ("copies",), "copies are copied only with --with-copies", True, 0)
        if (source / "projects.toml").is_file():
            shutil.copy2(source / "projects.toml", partial / "projects.toml")
            result.rows["projects.toml"] = [1, (source / "projects.toml").stat().st_size]
        save_text(partial / "PAUSE", PAUSE_TEXT)
        save_text(partial / "COPIED.md", describe(result, with_copies, clock))
    except OSError as err:
        remove_tree(partial)
        raise CopyRefused(f"the copy failed ({type(err).__name__}: {err}); the earlier copy is untouched") from None
    except Exception:
        remove_tree(partial)
        raise
    swap(partial, to, old, result)
    return result


def swap(partial: Path, to: Path, old: Path, result: Result) -> None:
    """to -> to.old, partial -> to (back again if that fails), then remove to.old."""
    if to.exists():
        try:
            os.rename(to, old)
        except OSError as err:
            remove_tree(partial)
            raise CopyRefused(f"{to} can't be replaced ({err}); a file in it may be open. Nothing was "
                              "changed") from None
    try:
        os.rename(partial, to)
    except OSError as err:
        if old.exists():
            os.rename(old, to)
        remove_tree(partial)
        raise CopyRefused(f"the new copy couldn't be put in place ({err}); the earlier copy is back") from None
    try:
        remove_tree(old)
    except OSError:
        result.notes.append(f"{old.name} couldn't be removed; the next run will")
