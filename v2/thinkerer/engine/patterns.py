"""How a deny rule's path is read (E09, R019): the pure part, which looks at no disk but in `disk_paths`.

It came from `flows\\rules.py`, which still offers all of it, so that the engine can use the same reading: `agy.py` keeps a
Gemini run from the files a rule covers, since agy itself ignores a rule with a wildcard (the first real check, 2026-12-25).

Claude Code reads a rule's path as a gitignore pattern (code.claude.com/docs/en/permissions). Those have `[...]` but no
`{a,b}`, and nothing is said of `..`. A rule that may be meant in more than one way counts in each of them
(`_spellings`, `_straight`), beside the rule as it was written. In a deny rule `secrets/**` is a folder of that name at any
depth; only a path that starts with `/`, `//` or `~/` has one place (`_in_project`).
"""
from __future__ import annotations

import functools
import itertools
import re
from collections.abc import Iterator, Sequence
from pathlib import Path

# Installed packages and caches: the app's own runs fetched or made them, so nothing of the user's is in there. They are
# full of links and of files with any name (scipy brings `.mat` files), so no look at a run's folder goes into them.
PACKAGES = (".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox",
            "htmlcov", ".build-cache", ".gradle", ".kotlin")

MOST = 100                    # a rule that spells out more paths than this counts for its whole folder
NOTHING = "(?!)"              # the expression no path matches
ONE_FOLDER = re.compile(r"[^/]+/\*\*")
CLASS = re.compile(r"\[[!^]?\]?(?:\[[:.=][^/\]]*\]|[^\]/])*\]")       # gitignore's `[...]`: one character of a name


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
            above = [_literal(name) for name in root[:max(1, len(root) - up)]]           # nothing is above the disk's top
            out += _reaching([*above, *way[up:]], root) if root else _reaching(way[up:], [None] * up)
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
    return re.compile(found if globs else NOTHING, re.IGNORECASE), tuple(way.lower().rstrip("/") + "/" for way in ways)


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


def understood(rule: str) -> bool:
    """Whether a rule is a `Read(...)` whose path can be read; a bare `Read`, or one without its closing bracket, isn't."""
    return bool(_paths(rule))


def expression(patterns: Sequence[str]) -> str:
    """`is_data`'s test as one regular expression, for a program that can't import this one (`hooks\\agy_gate.py`): a
    covered path matches it whole, without regard to case. A folder in which everything is covered matches with a `/`
    behind it; the folder the patterns count from, covered whole, as "". `NOTHING` when there are no patterns."""
    return _data_test(tuple(patterns))[0].pattern


# ---- the rules that name a place on the disk --------------------------------------------------------------

def disk_paths(deny: Sequence[str], home: str | Path | None = None, folders: Sequence[Path] = ()) -> list[str]:
    """The path of each rule that names a place on the disk (`//c/...`, `C:/...`, `~/...`), from the disk's top (`c/x/**`),
    spelled out: no `{a,b}`, no `..`, and a second time by the place's real path when a link is on the way. With `folders`,
    also of each rule that goes up out of one of them (`../x`). OSError or ValueError when a place can't be looked up."""
    ways: list[list[str]] = []
    for p in (p for rule in deny for p in _paths(rule)):
        top = _from_disk(p, home)
        if top is not None:
            ways += _straight(top, True)
            continue
        for root in ([_literal(name) for name in _names(folder)] for folder in folders):
            for way in _straight(p.split("/") + (["**"] if p.endswith("/") else []), False):
                if up := way.count(".."):
                    ways.append([*root[:max(1, len(root) - up)], *way[up:]])        # nothing is above the disk's top
    out: list[str] = []
    for way in ways:
        named = list(itertools.takewhile(lambda name: not re.search(r"[*?\[]", name), way))
        both = [way]
        if len(named) > 1 and len(named[0]) == 1:               # a drive's letter: `//server/...` isn't looked up
            real = _names(Path(f"{named[0]}:/" + "/".join(named[1:])).resolve())
            both.append([_literal(name) for name in real] + way[len(named):])
        out += ["/".join(names) for names in both if names]
    return list(dict.fromkeys(re.sub(r"^[A-Z]/", lambda m: m[0].lower(), path) for path in out))
