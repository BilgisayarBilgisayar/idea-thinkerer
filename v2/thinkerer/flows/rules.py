"""Rules per idea. The pattern functions come from v1's runner\\rules.py and keep v1's tests (step 03); step 32 adds
what a reply may never read (SPEC 5.6); steps 38-39 build the rest.

A reply runs in a temporary folder, and a project's rule such as `Read(/raw_data/**)` counts from the run's own folder:
so every rule is anchored to each folder the reply is given. A rules file that is there but can't be read stops it.

Claude Code reads a rule's path as a gitignore pattern (code.claude.com/docs/en/permissions). Those have `[...]` but no
`{a,b}`, and nothing is said of `..`. A rule that may be meant in more than one way counts in each of them
(`_spellings`, `_straight`), beside the rule as it was written. In a deny rule `secrets/**` is a folder of that name at any
depth; only a path that starts with `/`, `//` or `~/` has one place (`_in_project`).
"""
from __future__ import annotations

import functools
import itertools
import json
import os
import re
from collections import Counter
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine import claude
from ..store import apps, files

if TYPE_CHECKING:
    from ..context import Context


MOST = 100                    # a rule that spells out more paths than this counts for its whole folder
ONE_FOLDER = re.compile(r"[^/]+/\*\*")
CLASS = re.compile(r"\[[!^]?\]?(?:\[[:.=][^/\]]*\]|[^\]/])*\]")       # gitignore's `[...]`: one character of a name
FEW_LINKS, FEW_RULES = 20, 200    # links denied one by one: in one folder, and in all


def pattern_rules(patterns: list[str]) -> list[str]:
    """Files never read, as permission deny rules relative to the run's folder: `*.csv` covers every
    .csv in it, `data/` the whole folder (and any other of that name further down, as Claude Code reads the rule),
    `notes/plan.txt` that one file. `//c/x/**` is a path from the disk's top, as
    in a permission rule, and the folder `c/x/` in the project too (v1's reading)."""
    out = []
    for p in patterns:
        p = p.replace("\\", "/").strip()
        if p.startswith("//") and p.strip("/"):
            out.append(f"Read({p}**)" if p.endswith("/") else f"Read({p})")
        if p == "~":
            out.append("Read(~/**)")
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


def _literal(text: str) -> str:
    """A path that is on the disk, for use in a rule: `[` would open a character class, and `?` matches it as well."""
    return re.sub(r"[\[\]]", "?", text)


# ---- the ways to read a rule's path ---------------------------------------------------------------------

def _braces(text: str) -> Iterator[str]:
    """`text` with its `{a,b}` spelled out, nested ones too; a sequence (`{1..9}`) is `*`, and a brace that isn't closed
    or holds one thing stays as it is."""
    for start in (m.start() for m in re.finditer(r"\{", text)):
        depth, cuts = 0, [start]
        for i in range(start, len(text)):
            depth += (text[i] == "{") - (text[i] == "}")
            if text[i] == "," and depth == 1:
                cuts.append(i)
            elif depth == 0:
                options = [text[a + 1:b] for a, b in itertools.pairwise([*cuts, i])]
                if len(options) == 1:
                    options = ["*"] if ".." in options[0] and "/" not in options[0] else []
                for option in options:
                    yield from _braces(text[:start] + option + text[i + 1:])
                if options:
                    return
                break
    yield text


def _class(text: str) -> str:
    """A `[...]` as a regular expression, "" for one whose meaning isn't sure (`[z-a]`, `[[:digit:]]`)."""
    negated = text[1] in "!^"
    body = text[1 + negated:-1]
    if not body or body[0] == "]" or "[" in body or "--" in body:
        return ""
    found = f"(?!/)[{'^' if negated else ''}{''.join(c if c == '-' else re.escape(c) for c in body)}]"
    try:
        re.compile(found)
    except re.error:
        return ""
    return found


@functools.lru_cache(maxsize=4096)
def _spellings(p: str) -> tuple[str, ...]:
    """Every way a rule's path may be meant: as it is, with its `{a,b}` spelled out (Claude Code has no such thing),
    with a `[...]` that isn't sure as any one character, and with a name that really holds a bracket."""
    forms = [p, *itertools.islice(_braces(p), MOST + 1)] if p.count("{") <= 20 else [p] * (MOST + 2)
    if len(forms) > MOST + 1:
        forms = [p, p[:p.index("{")].rpartition("/")[0] + "/**"]
    return tuple(dict.fromkeys(way for form in forms for way in (
        form, CLASS.sub(lambda m: m[0] if _class(m[0]) else "?", form), _literal(form))))


def _paths(rule: str) -> list[str]:
    """The path of a `Read(...)` rule in every way it may be meant, `/` between names; [] for another rule. A backslash is
    Windows' separator, or gitignore's mark before a character that means itself."""
    m = re.fullmatch(r"\s*Read\((.+)\)\s*", rule)
    if not m or not m[1].strip():
        return []
    given = m[1].strip()
    marked = re.sub(r"\\[\[\]{}!# ]", "?", given)
    return list(dict.fromkeys(way for p in (given, marked) for way in _spellings(p.replace("\\", "/"))))


def _straight(parts: Sequence[str], absolute: bool) -> list[list[str]]:
    """A path's names without `.` and `..`: more than one way when a `**` stands before a `..`, since it may be no
    folder at all. What goes up past the start keeps its `..` in front (nothing is above the disk's top)."""
    ways: dict[tuple[str, ...], None] = {(): None}
    for part in parts:
        if part in ("", "."):
            continue
        if part != "..":
            ways = {(way if part == "**" and way[-1:] == ("**",) else (*way, part)): None for way in ways}
            continue
        up: dict[tuple[str, ...], None] = {}
        for way in ways:
            if way[-1:] == ("**",):
                up[way] = None
                way = way[:-1]
            if way and way[-1] != "..":
                up[way[:-1]] = None
            else:
                up[way if absolute else (*way, "..")] = None
        ways = up
        if len(ways) > MOST:
            return [["**"]]
    return [list(way) for way in ways]


def _from_disk(p: str, home: str | Path | None = None) -> list[str] | None:
    """The names of an absolute path in a rule (`//c/...`, `C:/...`, `~/...`) from the disk's top; None for any other."""
    if p == "~" or p.startswith("~/"):
        p = "//" + _literal(_from_top(Path.home() if home is None else home)) + p[1:]
    elif re.match(r"[A-Za-z]:/", p):
        p = "//" + p[0] + p[2:]                          # C:/x -> //c/x
    if not p.startswith("//"):
        return None
    return p[2:].split("/") + (["**"] if p.endswith("/") else [])


def _names(folder: str | Path) -> list[str]:
    """A folder's names from the disk's top."""
    return _straight(_from_top(Path(folder).as_posix()).split("/"), True)[0]


# ---- rules as patterns in a folder ----------------------------------------------------------------------

def _left(parts: Sequence[str], floating: bool) -> str:
    """What is left of a rule after the project's folder; `floating`: a `**` still holds, so at any depth."""
    if list(parts) in ([], ["**"]):
        return "/**"
    return ("" if floating else "/") + "/".join(parts)


def _reaching(parts: Sequence[str], root: Sequence[str | None]) -> list[str]:
    """An absolute rule's names as patterns in the project folder whose names from the top are `root` (None: a name that
    isn't known, so any): [] when it never reaches it. `*` and `?` stay within a name and `**` spans any number of them,
    so it may match in more than one way: every pattern that results is given. A rule that names the folder or a parent
    of it is "/**"."""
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
            continue
        if j == len(root):
            out.append(_left(parts[i:], False))
            continue
        name = root[j]
        if parts[i] == "**":
            states.append((i + 1, j))
            if j + 1 == len(root):
                out.append(_left(parts[i:], True))
            else:
                states.append((i, j + 1))
        elif name is None or _glob(parts[i]).fullmatch(name):
            states.append((i + 1, j + 1))
    return out


def _in_project(p: str, root: list[str], home: str | Path | None, never_read: bool) -> list[str]:
    """One way to read a rule's path, as patterns relative to the project folder `root` ([]: it isn't known). A path that
    starts with no `/` holds at the top and at any depth; of a `never_read`, only a folder's (`data/**`) does."""
    out: list[str] = []
    top = _from_disk(p, home)
    if top is not None:
        for way in _straight(top, True):
            found = _reaching(way, root) if root else []
            if not found and way and way[0].startswith("*"):
                found = ["/".join(way)]                  # anywhere on the disk: in a copy too
            out += found
        return out
    anchored = p.startswith(("/", "./")) or "/" in p.rstrip("/")
    for way in _straight(p.split("/") + (["**"] if p.endswith("/") and p.strip("/.") else []), False):
        up = way.count("..")
        if up:                                           # out of the project, and maybe into it again
            out += _reaching([*root[:-up], *way[up:]], root) if root else _reaching(way[up:], [None] * up)
            continue
        left = "/".join(way)
        here = "/**" if not way else "/" + left if anchored and not left.startswith("*") else left
        out.append(here)
        if way and not p.startswith("/") and "/" in here and not left.startswith("**/") \
                and (not never_read or ONE_FOLDER.fullmatch(left)):
            out.append("**/" + left if "/" in left else left)
    return out


def data_patterns(deny: list[str], project_path: str = "", *, home: str | Path | None = None,
                  never_read: bool = False) -> list[str]:
    """A project's data rules (its Read deny rules) as patterns relative to its own folder, for the
    copy check of a strict project (SPEC.md section 6). `Read(/raw_data/**)` holds at the project's top
    ("/raw_data/**"), `Read(**/*.mat)` and `Read(//**/*.mat)` anywhere in it, a path without a / in front
    (`Read(secrets/**)`, `Read(./x.m)`, a bare name) at the top and at any depth, and an absolute path (`//c/...`, `C:/...` or
    `~/...`, `home` being the user's home folder) where it covers or reaches into the project (`_reaching`),
    as does one that goes up with `..`. A folder covers its contents. `{a,b}` and `[...]` count in every way they may be
    meant (`_spellings`). With no `project_path`, a rule that goes up is taken to come down into the project.

    Claude Code keeps `Read(a/b/**)` and `Read(a/b.txt)` to the one place; here a project's rule covers more. `never_read`:
    the rules are a work item's (`pattern_rules`), and such a path stays the one file or folder it names."""
    root = _names(project_path) if project_path else []
    return list(dict.fromkeys(found for rule in deny for p in _paths(rule)
                              for found in _in_project(p, root, home, never_read)))


def is_data(path: str, patterns: Sequence[str]) -> bool:
    """Whether a file (relative to the project, / separators) matches one of the data patterns, the
    way gitignore matches: a pattern without a / matches the name at any depth, and one that matches a folder
    covers what is in it. Case doesn't count (Windows' disks don't care about it either)."""
    path = path.strip("/")
    whole, inside = _data_test(tuple(patterns))
    return whole.fullmatch(path) is not None or path.lower().startswith(inside)


@functools.lru_cache(maxsize=4096)
def _data_test(patterns: tuple[str, ...]) -> tuple[re.Pattern[str], tuple[str, ...]]:
    """The patterns as one test, since a copy may hold tens of thousands of files: (what a data file's path matches,
    what the path of one in a folder that is named letter by letter starts with)."""
    ways = [way.lstrip("/") if "/" in way else "**/" + way for given in patterns for way in _spellings(given) if way]
    globs = dict.fromkeys(glob for way in ways for glob in (way, way if way.endswith("**") else way.rstrip("/") + "/**"))
    found = "|".join(_glob(glob).pattern for glob in globs)
    return re.compile(found if globs else "(?!)", re.IGNORECASE), tuple(way.lower().rstrip("/") + "/" for way in ways)


@functools.lru_cache(maxsize=4096)
def _glob(pat: str) -> re.Pattern[str]:
    out, i = [], 0
    while i < len(pat):
        found = CLASS.match(pat, i)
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
        elif found:
            out.append(_class(found[0]) or "[^/]")
            i = found.end()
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
    return _anchor(data_patterns(deny, project_path), _literal(claude.rule_path(folder)))


def _forms(folder: Path) -> list[str]:
    """The folder as permission rules name it; for a link, both its own path and where it leads."""
    return list(dict.fromkeys(_literal(form) for form in (f"{claude.rule_path(folder.parent)}/{folder.name}",
                                                          claude.rule_path(folder))))


def _on_disk(deny: Sequence[str]) -> list[str]:
    """Each rule that names a place on the disk (`//c/...`, `C:/...`, `~/...`), spelled out for Claude Code: no `{a,b}`,
    no `..`, and a second time by the place's real path when a link is on the way."""
    out: list[str] = []
    for top in (_from_disk(p) for rule in deny for p in _paths(rule)):
        for way in _straight(top, True) if top is not None else []:
            named = list(itertools.takewhile(lambda name: not re.search(r"[*?\[]", name), way))
            ways = [way]
            if len(named) > 1 and len(named[0]) == 1:           # a drive's letter: `//server/...` isn't looked up
                try:
                    real = _names(Path(f"{named[0]}:/" + "/".join(named[1:])).resolve())
                except (OSError, ValueError) as err:
                    raise RulesUnreadable(f"a rule's folder can't be looked up ({type(err).__name__})") from err
                ways.append([_literal(name) for name in real] + way[len(named):])
            out += [f"Read(//{'/'.join(names)})" for names in ways if names]
    return list(dict.fromkeys(re.sub(r"^Read\(//[A-Z]/", lambda m: m[0][:-2] + m[0][-2:].lower(), rule) for rule in out))


# ---- links in the folders a reply is given --------------------------------------------------------------

def _links(folder: Path, denied: Collection[Path]) -> list[Path]:
    """Every link in `folder`, none followed; `.git` and the folders in `denied` aren't looked into. RulesUnreadable
    when a folder can't be listed: no link seen isn't no link there."""
    found: list[Path] = []
    stack = [folder]
    while stack:
        here = stack.pop()
        try:
            with os.scandir(here) as entries:
                for entry in entries:
                    if entry.is_symlink() or entry.is_junction():
                        found.append(Path(entry.path))
                    elif entry.is_dir(follow_symlinks=False) and entry.name.casefold() != ".git" \
                            and Path(entry.path) not in denied:
                        stack.append(Path(entry.path))
        except OSError as err:
            # a build step beside this reply may have deleted it; a path too long for Windows says "not found" too
            if isinstance(err, FileNotFoundError) and here != folder and len(str(here)) < 240:
                continue
            raise RulesUnreadable(f"{here.name} can't be looked through ({type(err).__name__})") from err
    return found


def _link_rules(ctx: Context, folder: Path, links: Sequence[Path], given: Sequence[Path],
                deny: Sequence[str]) -> list[str]:
    """The rules that deny the `links` in one folder a reply is given (the app's records, or its copy) which lead out of
    it, to a place a rule covers or reaches into, or nowhere sure. A folder with many of them is denied whole, and with
    very many in all every link is denied, by the folders they are in, the deepest first. Where a link leads is denied
    too, unless a folder the reply works with is in it or around it, or there are too many."""
    if not links:
        return []
    real = folder.resolve()
    covered = [p.strip("/").split("/") for p in data_patterns([r for r in deny if r.startswith("Read(//")], str(real))]
    kept = [work.resolve() for work in (*given, ctx.state)]
    shut: list[Path] = []
    leads: list[str] = []
    for link in links:
        try:
            target = link.resolve()
            sure = not _is_link(target)
        except (OSError, RuntimeError):
            target, sure = link, False
        if len(links) <= FEW_RULES and sure and target.is_relative_to(real) \
                and not any(_reaching(c, target.relative_to(real).parts) for c in covered):
            continue
        shut.append(link)
        if sure and not any(target.is_relative_to(k) or k.is_relative_to(target) for k in kept):
            leads.append(_literal(claude.rule_path(target)))
    full = Counter(link.parent for link in shut)
    closed = {link.parent if full[link.parent] > FEW_LINKS else link for link in shut}
    while len(closed) > FEW_RULES:
        deepest = max(len(path.parts) for path in closed)
        closed = {path.parent if len(path.parts) == deepest else path for path in closed}
    names = [*sorted(_forms(path)[0] for path in closed), *(leads if len(leads) <= FEW_RULES else [])]
    return [rule for name in dict.fromkeys(names) for rule in (f"Read({name})", f"Read({name}/**)")]


def work_rules(ctx: Context, app: str) -> list[WorkRules]:
    """Every folder of the app's `work\\` (the requests copy too) with its rules.json's `never_read` and privacy. One
    that is a link counts too: its rules only add to the others, and a reply doesn't read through it (`_link_rules`).
    RulesUnreadable when the folder can't be listed, a link leads nowhere, or a rules.json is there and unreadable or
    malformed."""
    work = ctx.projects_dir / app / "work"
    try:
        with os.scandir(work) as found:
            paths = sorted(Path(e.path) for e in found if e.is_dir() or e.is_symlink())
    except FileNotFoundError:
        if not _is_link(work):
            return []
        raise RulesUnreadable(f"{app}'s work folder is a link that leads nowhere") from None
    except OSError as err:
        raise RulesUnreadable(f"{app}'s work folder can't be read ({type(err).__name__})") from err
    if lost := next((path for path in paths if _is_link(path) and not path.exists()), None):
        raise RulesUnreadable(f"{lost.name} in {app}'s work folder is a link that leads nowhere")
    out: list[WorkRules] = []
    for folder in (path for path in paths if path.is_dir()):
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
    stack = [(str(folder), "")]                                 # a folder, and its path in `folder` with a / behind it
    while stack:
        here, inside = stack.pop()
        try:
            with os.scandir(here) as found:
                for entry in found:
                    if entry.is_symlink() or entry.is_junction():
                        return True
                    is_folder = entry.is_dir(follow_symlinks=False)
                    if is_folder and entry.name.casefold() == ".git":
                        continue
                    if is_data(inside + entry.name, patterns):
                        return True
                    if is_folder:
                        stack.append((entry.path, f"{inside}{entry.name}/"))
        except OSError:
            return True
    return False


def reply_reads(ctx: Context, app: str) -> tuple[list[Path], list[str]]:
    """(the folders a reply on the app may read, the run's deny rules), SPEC 5.6. The folders: `projects\\<app>\\` and
    the app's copy, those that exist; never the copy of the idea thinkerer itself, and never a copy that is a link or can't
    be looked through, or a strict app's that holds data. The rules: the project's as they are, then anchored to every
    folder given and to every work folder (those still to come included), each work item's `never_read` as it is and
    anchored to its folders and the copy, a strict app's folders that hold data denied whole, and the links in the app's
    records and in its copy (`_link_rules`).
    RulesUnreadable when the rules can't all be known (a `projects\\<app>\\` that is a link included: files.safe)."""
    entry = _section(ctx, app)
    deny = project_deny(entry)
    if odd := next((rule for rule in deny if re.match(r"\s*read\s*\(", rule, re.IGNORECASE) and not _paths(rule)), None):
        raise RulesUnreadable(f"a deny rule can't be understood: {odd[:80]}")
    works = work_rules(ctx, app)
    path = str(entry.get("folder") or entry.get("path") or "")     # your folder: absolute rules name it (v1)
    strict = strict_app(ctx, app)
    roots = [path]
    if path:
        try:
            roots.append(str(Path(path).resolve()))             # a rule may name a linked project's real folder
        except (OSError, ValueError) as err:
            raise RulesUnreadable(f"the project's folder can't be looked up ({type(err).__name__})") from err

    def reach(given: list[str], never_read: bool = False) -> list[str]:
        spelled = [*given, *_on_disk(given)]
        return list(dict.fromkeys(p for root in roots for p in data_patterns(spelled, root, never_read=never_read)))

    project = reach(deny)
    never = {w.folder: pattern_rules(list(w.never_read)) for w in works}
    own = {folder: reach(found, never_read=True) for folder, found in never.items()}
    patterns = [*project, *(p for found in own.values() for p in found)]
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
    copy_links: list[Path] = []
    if os.path.lexists(copy):                                   # a copy that isn't given is denied too
        shut = itself or _is_link(copy) or (strict and holds_data(copy, patterns))
        if not shut and copy.is_dir():
            try:
                copy_links = _links(copy, ())
            except RulesUnreadable as err:                      # a folder that can't be listed may hold any link
                ctx.log.warning("a reply on %s doesn't get its copy: %s", app, err)
                shut = True
            else:
                given.append(copy)
                copy_given = True
        if shut:
            withheld += [f"Read({form}/**)" for form in _forms(copy)]
    bases = [form for folder in given for form in _forms(folder)]
    if records.is_dir():
        later = f"{_literal(claude.rule_path(records))}/work"
        bases += [f"{later}/requests", f"{later}/*", f"{later}/*/app", f"{later}/*/repo"]
    for work in works:
        bases += [form for folder in (work.folder, work.folder / "app", work.folder / "repo") for form in _forms(folder)]
    # a `!` in front would take away from the other rules; without one the rule is only added
    work_deny = [rule for found in never.values() for rule in found if not rule.startswith("Read(!")]
    held = _on_disk([*deny, *work_deny])
    for base in bases:
        held += _anchor(project, base)
    for work in works:
        folders = [work.folder, work.folder / "app", work.folder / "repo", *([copy] if copy_given else [])]
        for base in (form for folder in folders for form in _forms(folder)):
            held += _anchor(own[work.folder], base)
    # a rule may name a folder: what is under it is denied by name, not by how Claude Code reads a bare one
    out = [*deny, *work_deny]
    for rule in held:
        out += [rule] if rule.endswith("/**)") else [rule, rule[:-1] + "/**)"]
    denied: list[Path] = []
    if strict:
        requests = records / "work" / "requests"
        code = [requests, *(work.folder / name for work in works for name in ("repo", "app"))]
        links = [records / "work", *(work.folder for work in works)]
        for folder in [*(f for f in links if _is_link(f)),
                       *(f for f in code if os.path.lexists(f) and holds_data(f, patterns))]:
            withheld += [f"Read({form}/**)" for form in _forms(folder)]
            denied.append(folder)
    known = out + withheld
    if records.is_dir():
        withheld += _link_rules(ctx, records, _links(records, set(denied)), given, known)
    withheld += _link_rules(ctx, copy, copy_links, given, known)
    return given, list(dict.fromkeys(out + withheld))
