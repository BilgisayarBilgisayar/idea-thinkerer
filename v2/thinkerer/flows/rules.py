"""Rules per idea. Step 03 holds v1's four pattern functions, copied as they are from runner\\rules.py (they are the
best answer and have v1's tests); step 32 adds what a reply may never read (SPEC 5.6); steps 38-39 build the rest.

A reply runs in a temporary folder, and a project's rule such as `Read(/raw_data/**)` counts from the run's own folder:
so every rule is anchored to each folder the reply is given. A rules file that is there but can't be read stops it.
"""
from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine import claude
from ..store import apps, files

if TYPE_CHECKING:
    from ..context import Context


def pattern_rules(patterns: list[str]) -> list[str]:
    """Files never read, as permission deny rules relative to the run's folder: `*.csv` covers every
    .csv in it, `data/` the whole folder, `notes/plan.txt` that one file."""
    out = []
    for p in patterns:
        p = p.replace("\\", "/").strip()
        while p.startswith(("./", "/")):
            p = p[2:] if p.startswith("./") else p[1:]
        if not p:
            continue
        if p.endswith("/"):
            p += "**"
        out.append(f"Read({p if '/' in p or p.startswith('**') else '**/' + p})")
    return out


def _from_top(path: str | Path) -> str:
    """A folder's path from the disk's top, as an absolute rule writes it after `//`: C:\\x -> C/x."""
    text = str(path).replace("\\", "/").rstrip("/")
    if len(text) > 1 and text[1] == ":":
        text = text[0] + text[2:]
    return text.lstrip("/")


def _left(parts: list[str], floating: bool) -> str:
    """What is left of a rule after the project's folder; `floating`: a `**` still holds, so at any depth."""
    if parts in ([], ["**"]):
        return "/**"
    return ("" if floating else "/") + "/".join(parts)


def _reaching(rest: str, root: list[str]) -> list[str]:
    """An absolute rule's path (after `//`) as patterns in the project folder whose names from the top are `root`: []
    when it never reaches it. `*` and `?` stay within a name and `**` spans any number of them, so it may match in more
    than one way: every pattern that results is given. A rule that names the folder or a parent of it is "/**"."""
    parts = [x for x in rest.split("/") if x not in ("", ".")]
    if rest.endswith("/"):
        parts.append("**")
    out: list[str] = []
    seen: set[tuple[int, int]] = set()
    states = [(0, 0)]                                   # (names of the rule used, names of the folder matched)
    while states:
        i, j = states.pop()
        if (i, j) in seen:
            continue
        seen.add((i, j))
        if i == len(parts):
            out.append("/**")
        elif j == len(root):
            out.append(_left(parts[i:], False))
        elif parts[i] == "**":
            states.append((i + 1, j))
            if j + 1 == len(root):
                out.append(_left(parts[i:], True))
            else:
                states.append((i, j + 1))
        elif _glob(parts[i]).fullmatch(root[j]):
            states.append((i + 1, j + 1))
    return out


def data_patterns(deny: list[str], project_path: str = "", *, home: str | Path | None = None) -> list[str]:
    """A project's data rules (its Read deny rules) as patterns relative to its own folder, for the
    copy check of a strict project (SPEC.md section 6). `Read(/raw_data/**)` and `Read(./x.m)`
    hold at the project's top ("/raw_data/**", "/x.m"), `Read(**/*.mat)` and `Read(//**/*.mat)`
    anywhere in it, a name without a / at any depth, and an absolute path (`//c/...`, `C:/...` or
    `~/...`, `home` being the user's home folder) where it covers or reaches into the project (`_reaching`).
    A folder covers its contents."""
    root = [x for x in _from_top(Path(project_path).as_posix()).split("/") if x] if project_path else []
    out = []
    for r in deny:
        m = re.fullmatch(r"\s*Read\((.+)\)\s*", r)
        if not m:
            continue
        p = m.group(1).strip().replace("\\", "/")
        if p == "~" or p.startswith("~/"):
            p = "//" + _from_top(Path.home() if home is None else home) + p[1:]
        if re.match(r"[A-Za-z]:/", p):
            p = "//" + p[0] + p[2:]                      # C:/x -> //c/x
        if p.startswith("//"):
            rest = p[2:]
            found = _reaching(rest, root) if root else []
            if not found and rest.startswith("*"):
                found = [rest]                           # anywhere on the disk: in a copy too
        elif p.startswith("~"):
            continue                                     # another user's home
        else:
            anchored = p.startswith(("/", "./")) or "/" in p.rstrip("/")
            while p.startswith(("./", "/")):
                p = p[2:] if p.startswith("./") else p[1:]
            if anchored and not p.startswith("*"):
                p = "/" + p
            found = [p]
        for p in found:
            if p.endswith("/"):
                p += "**"
            if p.strip("/"):
                out.append(p)
    return list(dict.fromkeys(out))


def is_data(path: str, patterns: list[str]) -> bool:
    """Whether a file (relative to the project, / separators) matches one of the data patterns, the
    way gitignore matches: a pattern without a / matches the name at any depth. Case doesn't count
    (Windows' disks don't care about it either)."""
    path = path.strip("/")
    for pat in patterns:
        if "/" not in pat:
            if _glob(pat).fullmatch(path.rsplit("/", 1)[-1]):
                return True
            continue
        body = pat.lstrip("/")
        if _glob(body).fullmatch(path) or path.lower().startswith(body.lower().rstrip("/") + "/"):
            return True
    return False


def _glob(pat: str) -> re.Pattern[str]:
    out, i = [], 0
    while i < len(pat):
        if pat.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pat.startswith("**", i):
            out.append(".*")
            i += 2
        elif pat[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pat[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pat[i]))
            i += 1
    return re.compile("".join(out), re.IGNORECASE)


# ---- what a reply may never read (SPEC 5.6; step 32) ------------------------------------------------------

class RulesUnreadable(ValueError):
    """A rules file or the project's folder is there but can't be read: a reply never runs with rules it doesn't know."""


@dataclass(frozen=True)
class WorkRules:
    """One folder of `projects\\<app>\\work\\` and what its rules.json says (nothing when it has none)."""
    folder: Path
    never_read: tuple[str, ...]
    strict: bool


def _is_link(path: Path) -> bool:
    return path.is_symlink() or os.path.isjunction(path)


def _read_rules(path: Path) -> dict[str, Any] | None:
    """A JSON object from a rules file; None when there is none; RulesUnreadable for anything else."""
    try:
        value = json.loads(path.read_bytes().decode("utf-8-sig"))
    except (FileNotFoundError, NotADirectoryError):
        if not _is_link(path):
            return None
        raise RulesUnreadable(f"{path} is a link that leads nowhere") from None
    except (OSError, ValueError, RecursionError) as err:
        raise RulesUnreadable(f"{path} can't be read ({type(err).__name__})") from err
    if not isinstance(value, dict):
        raise RulesUnreadable(f"{path} doesn't hold a JSON object")
    return value


def _texts(value: Any, what: str) -> list[str]:
    if value is None:
        return []
    if not (isinstance(value, list) and all(isinstance(x, str) for x in value)):
        raise RulesUnreadable(f"{what} isn't a list of texts")
    return list(value)


def project_deny(entry: Mapping[str, Any], *, lenient: bool = False) -> list[str]:
    """A project's deny rules as v1's lab.project_deny_rules gathers them (`extra_deny` and the folder's
    `.claude\\settings.json` permissions.deny, read only), plus those of its `settings.local.json` and the never_read of
    its `.claude_audits\\config.json`.

    RulesUnreadable for a configured folder that can't be listed and for anything of these that is malformed. `lenient`
    (the copy of v1's data for building) keeps what can be read and drops the rest."""
    extra = entry.get("extra_deny")
    if lenient:
        deny = [x for x in extra if isinstance(x, str)] if isinstance(extra, list) else []
    else:
        deny = _texts(extra, "extra_deny")
        for key in ("path", "folder"):
            given = entry.get(key)
            if given is None or (isinstance(given, str) and not given.strip()):
                continue
            if not isinstance(given, str):
                raise RulesUnreadable(f"the project's {key} isn't text")
            try:
                os.listdir(given)
            except (OSError, ValueError) as err:
                raise RulesUnreadable(f"the project's folder can't be read ({type(err).__name__})") from err
    folder_text = str(entry.get("folder") or entry.get("path") or "")
    never: list[str] = []
    if folder_text.strip():
        both = [Path(folder_text) / ".claude" / name for name in ("settings.json", "settings.local.json")]
        audits = Path(folder_text) / ".claude_audits" / "config.json"
        if lenient:
            for settings in both:
                perms = files.read_json(settings, {}).get("permissions")
                if isinstance(perms, dict) and isinstance(perms.get("deny"), list):
                    deny += [x for x in perms["deny"] if isinstance(x, str)]
            listed = files.read_json(audits, {}).get("never_read")
            never = [g for g in listed if isinstance(g, str)] if isinstance(listed, list) else []
        else:
            for settings in both:
                perms = (_read_rules(settings) or {}).get("permissions")
                if perms is not None and not isinstance(perms, dict):
                    raise RulesUnreadable(f"{settings}: permissions isn't a table")
                deny += _texts((perms or {}).get("deny"), f"{settings}: permissions.deny")
            never = _texts((_read_rules(audits) or {}).get("never_read"), f"{audits}: never_read")
    return deny + pattern_rules([g for g in never if g.strip()])


def _anchor(patterns: list[str], base: str) -> list[str]:
    """data_patterns' patterns as deny rules under `base`, a folder in the absolute form permission rules use."""
    return [f"Read({base}{p})" if p.startswith("/") else f"Read({base}/{p})" if "/" in p else f"Read({base}/**/{p})"
            for p in patterns]


def anchored(deny: list[str], project_path: str, folder: Path) -> list[str]:
    """A project's data rules, holding under `folder` as they hold in the project."""
    return _anchor(data_patterns(deny, project_path), claude.rule_path(folder))


def _forms(folder: Path) -> list[str]:
    """The folder as permission rules name it; for a link, both its own path and where it leads."""
    return list(dict.fromkeys([f"{claude.rule_path(folder.parent)}/{folder.name}", claude.rule_path(folder)]))


def work_rules(ctx: Context, app: str) -> list[WorkRules]:
    """Every folder of the app's `work\\` (the requests copy too) with its rules.json's `never_read` and privacy.
    RulesUnreadable when the folder can't be listed or a rules.json is there and unreadable or malformed."""
    try:
        with os.scandir(ctx.projects_dir / app / "work") as found:
            folders = sorted(Path(e.path) for e in found if e.is_dir())
    except FileNotFoundError:
        return []
    except OSError as err:
        raise RulesUnreadable(f"{app}'s work folder can't be read ({type(err).__name__})") from err
    out: list[WorkRules] = []
    for folder in folders:
        value = _read_rules(folder / "rules.json")
        own = None if value is None else value.get("rules")
        if own is not None and not isinstance(own, dict):
            raise RulesUnreadable(f"{folder.name}'s rules.json: rules isn't a table")
        own = own or {}
        privacy = own.get("privacy")
        if privacy is not None and not isinstance(privacy, str):
            raise RulesUnreadable(f"{folder.name}'s rules.json: privacy isn't text")
        never = _texts(own.get("never_read"), f"{folder.name}'s rules.json: never_read")
        out.append(WorkRules(folder, tuple(never), str(privacy).casefold() == "strict"))
    return out


def _section(ctx: Context, app: str) -> dict[str, Any]:
    """The app's section of projects.toml ({} when it has none); RulesUnreadable when it is there and no table."""
    projects = apps.read_projects(ctx)
    found = apps.project_section(projects, app)
    if found is not None:
        return found[1]
    if any(name.casefold() == app.casefold() for name in projects):
        raise RulesUnreadable(f"projects.toml: {app} isn't a table")
    return {}


def strict_app(ctx: Context, app: str) -> bool:
    """Whether the app is strict: `privacy = "strict"` in projects.toml or in any work item's rules.json, and True when
    one of them can't be read."""
    if apps.projects_problem(ctx):
        return True
    try:
        privacy = _section(ctx, app).get("privacy")
        if privacy is not None and (not isinstance(privacy, str) or privacy.casefold() == "strict"):
            return True
        return any(w.strict for w in work_rules(ctx, app))
    except RulesUnreadable:
        return True


def holds_data(folder: Path, patterns: list[str]) -> bool:
    """True when `folder` has a data file in it, is or holds a link, or can't be walked. `.git` isn't looked into."""
    if _is_link(folder):
        return True
    stack = [folder]
    while stack:
        try:
            with os.scandir(stack.pop()) as found:
                for entry in found:
                    path = Path(entry.path)
                    if _is_link(path):
                        return True
                    is_folder = entry.is_dir(follow_symlinks=False)
                    if is_folder and entry.name.casefold() == ".git":
                        continue
                    if is_data(path.relative_to(folder).as_posix(), patterns):
                        return True
                    if is_folder:
                        stack.append(path)
        except OSError:
            return True
    return False


def reply_reads(ctx: Context, app: str) -> tuple[list[Path], list[str]]:
    """(the folders a reply on the app may read, the run's deny rules), SPEC 5.6. The folders: `projects\\<app>\\` and
    the app's copy, those that exist; never the copy of the idea thinkerer itself, and never a copy that is a link, or a
    strict app's that holds data. The rules: the project's as they are, then anchored to every folder given and to every
    work folder (those still to come included), each work item's `never_read` anchored to its folders and the copy, and a
    strict app's folders that hold data denied whole. RulesUnreadable when the rules can't all be known."""
    entry = _section(ctx, app)
    deny = project_deny(entry)
    works = work_rules(ctx, app)
    path = str(entry.get("folder") or entry.get("path") or "")     # your folder: absolute rules name it (v1)
    strict = strict_app(ctx, app)
    patterns = data_patterns(deny, path)
    patterns += [p for w in works for p in data_patterns(pattern_rules(list(w.never_read)), path)]
    try:
        records = apps.app_dir(ctx, app)
    except apps.AppError as err:
        raise RulesUnreadable(str(err)) from err
    given: list[Path] = [records] if records.is_dir() else []
    withheld: list[str] = []
    copy = ctx.copies / app
    found = apps.load_app(ctx, app)
    itself = app.casefold() == apps.SELF.casefold() or (found is not None and found.kind == "itself")
    copy_given = False
    if os.path.lexists(copy):                                   # a copy that isn't given is denied too
        if itself or _is_link(copy) or (strict and holds_data(copy, patterns)):
            withheld += [f"Read({form}/**)" for form in _forms(copy)]
        elif copy.is_dir():
            given.append(copy)
            copy_given = True
    bases = [form for folder in given for form in _forms(folder)]
    if records.is_dir():
        later = f"{claude.rule_path(records)}/work"
        bases += [f"{later}/requests", f"{later}/*", f"{later}/*/app", f"{later}/*/repo"]
    for work in works:
        bases += [form for folder in (work.folder, work.folder / "app", work.folder / "repo") for form in _forms(folder)]
    held: list[str] = []
    project = data_patterns(deny, path)
    for base in bases:
        held += _anchor(project, base)
    for work in works:
        own = data_patterns(pattern_rules(list(work.never_read)), path)
        folders = [work.folder, work.folder / "app", work.folder / "repo", *([copy] if copy_given else [])]
        for base in (form for folder in folders for form in _forms(folder)):
            held += _anchor(own, base)
    # a rule may name a folder: what is under it is denied by name, not by how Claude Code reads a bare one
    out = list(deny)
    for rule in held:
        out += [rule] if rule.endswith("/**)") else [rule, rule[:-1] + "/**)"]
    if strict:
        requests = records / "work" / "requests"
        code = [requests, *(work.folder / name for work in works for name in ("repo", "app"))]
        links = [records / "work", *(work.folder for work in works)]
        for folder in [*(f for f in links if _is_link(f)),
                       *(f for f in code if os.path.lexists(f) and holds_data(f, patterns))]:
            withheld += [f"Read({form}/**)" for form in _forms(folder)]
    return given, list(dict.fromkeys(out + withheld))
