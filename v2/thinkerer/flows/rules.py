"""Rules per idea. The pattern functions come from v1's runner\\rules.py and keep v1's tests (step 03); step 32 adds
what a reply may never read (SPEC 5.6); steps 38-39 build the rest.

A reply runs in a temporary folder, and a project's rule such as `Read(/raw_data/**)` counts from the run's own folder:
so every rule is anchored to each folder the reply is given. A rules file that is there but can't be read stops it.

How a rule's path is read is in `engine\\patterns.py`, which the engine uses for a Gemini run too; its functions are offered
here as before.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine import claude
from ..engine.patterns import _glob as _glob, _literal, _names, _paths, _reaching, disk_paths
from ..engine.patterns import data_patterns as data_patterns, is_data as is_data
from ..store import apps, files

if TYPE_CHECKING:
    from ..context import Context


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
    try:
        return [f"Read(//{path})" for path in disk_paths(deny)]
    except (OSError, ValueError) as err:
        raise RulesUnreadable(f"a rule's folder can't be looked up ({type(err).__name__})") from err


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
    it, to a place a rule covers or reaches into, to a folder that holds a denied link, or nowhere sure. A folder with many of
    them is denied whole, and with very many in all every link is denied, by the folders they are in, the deepest first.
    Where a link leads is denied too, unless a folder the reply works with is in it or around it, or there are too many."""
    if not links:
        return []
    real = folder.resolve()
    covered = [p.strip("/").split("/") for p in data_patterns([r for r in deny if r.startswith("Read(//")], str(real))]
    kept = [work.resolve() for work in (*given, ctx.state / "reply")]            # a reply's own folder is in the last
    shut: list[Path] = []
    inside: dict[Path, str] = {}                                # a link that stays in the folder, and where it leads there
    leads: list[str] = []
    for link in links:
        try:
            target = link.resolve()
            sure = not _is_link(target)
        except (OSError, RuntimeError):
            target, sure = link, False
        if len(links) <= FEW_RULES and sure and target.is_relative_to(real) \
                and not any(_reaching(c, target.relative_to(real).parts) for c in covered):
            inside[link] = target.relative_to(real).as_posix().casefold()
            continue
        shut.append(link)
        if sure and not any(target.is_relative_to(k) or k.is_relative_to(target) for k in kept):
            leads.append(_literal(claude.rule_path(target)))
    more = shut
    while more:                                                 # through a link to it, a denied one has another path
        around = {parent.as_posix().casefold() for link in more for parent in link.relative_to(folder).parents}
        more = [link for link, there in inside.items() if there in around]
        shut = [*shut, *more]
        inside = {link: there for link, there in inside.items() if there not in around}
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


def _own_strict(ctx: Context, app: str) -> bool:
    """Whether `projects\\<app>\\rules.json` makes the app strict: any `privacy` there but "normal" does.
    RulesUnreadable when the file is there and can't be read."""
    value = _read_rules(ctx.projects_dir / app / "rules.json")
    own = None if value is None else value.get("rules")
    if own is not None and not isinstance(own, dict):
        raise RulesUnreadable(f"{app}'s rules.json: rules isn't a table")
    privacy = (own or {}).get("privacy")
    if privacy is not None and not isinstance(privacy, str):
        raise RulesUnreadable(f"{app}'s rules.json: privacy isn't text")
    return privacy is not None and privacy.casefold() != "normal"


def start_strict(ctx: Context, app: str, at: float, by: str) -> None:
    """Write `projects\\<app>\\rules.json` for an app that is strict from its first day; one that is there stays."""
    path = apps.app_dir(ctx, app) / "rules.json"
    if not path.exists():
        files.write_json(path, {"rules": {"privacy": "strict"},
                                "history": [{"at": at, "rule": "privacy", "from": None, "to": "strict", "by": by}]})


def strict_app(ctx: Context, app: str) -> bool:
    """Whether the app is strict: `privacy = "strict"` in projects.toml, in the app's rules.json or in any work item's,
    and True when one of them can't be read."""
    if apps.projects_problem(ctx):
        return True
    try:
        privacy = _section(ctx, app).get("privacy")
        if privacy is not None and (not isinstance(privacy, str) or privacy.casefold() == "strict"):
            return True
        return _own_strict(ctx, app) or any(w.strict for w in work_rules(ctx, app))
    except RulesUnreadable:
        return True


def folded(text: str) -> str:
    """`text` as a name is looked for in it: any case (dotted and dotless i too), no accents, and `_`, `-` and a space
    all as one space."""
    plain = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(c for c in plain if not unicodedata.combining(c)).replace("\u0131", "i")
    return re.sub(r"[\s_-]+", " ", plain).strip()


def said_in(text: str, name: str) -> bool:
    """Whether `name` stands in `text` (already `folded`) as a whole word, in any form."""
    word = folded(name)
    return bool(word) and re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text) is not None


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


@dataclass(frozen=True)
class _Known:
    """An app's data rules as they were read."""
    deny: list[str]                     # the project's, as they are
    works: list[WorkRules]
    strict: bool
    project: list[str]                  # the project's, as patterns of its data files
    never: dict[Path, list[str]]        # each work's `never_read` as deny rules
    own: dict[Path, list[str]]          # and as patterns
    patterns: list[str]                 # all of them


def _known(ctx: Context, app: str) -> _Known:
    """RulesUnreadable when the app's rules can't all be known."""
    if problem := apps.projects_problem(ctx):                   # else a strict app's copy would come with no rules
        raise RulesUnreadable(problem)
    entry = _section(ctx, app)
    deny = project_deny(entry)
    if odd := next((rule for rule in deny if re.match(r"\s*read\s*\(", rule, re.IGNORECASE) and not _paths(rule)), None):
        raise RulesUnreadable(f"a deny rule can't be understood: {odd[:80]}")
    works = work_rules(ctx, app)
    _own_strict(ctx, app)                   # a rules.json of the app that can't be read: its rules aren't all known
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
    return _Known(deny, works, strict, project, never, own, patterns)


def data_rules(ctx: Context, app: str) -> tuple[bool, list[str]]:
    """(whether the app is strict, the patterns of its data files), for a look at a folder of its code (`holds_data`).
    RulesUnreadable as `reply_reads`."""
    known = _known(ctx, app)
    return known.strict, known.patterns


def reply_reads(ctx: Context, app: str) -> tuple[list[Path], list[str]]:
    """(the folders a reply on the app may read, the run's deny rules), SPEC 5.6. The folders: `projects\\<app>\\` and
    the app's copy, those that exist; never the copy of the idea thinkerer itself, and never a copy that is a link or can't
    be looked through, or a strict app's that holds data. The rules: the project's as they are, then anchored to every
    folder given and to every work folder (those still to come included), each work item's `never_read` as it is and
    anchored to its folders and the copy, a strict app's folders that hold data denied whole, and the links in the app's
    records and in its copy (`_link_rules`).
    RulesUnreadable when the rules can't all be known (a `projects\\<app>\\` that is a link included: files.safe)."""
    known_rules = _known(ctx, app)
    deny, works, strict, patterns = known_rules.deny, known_rules.works, known_rules.strict, known_rules.patterns
    project, never, own = known_rules.project, known_rules.never, known_rules.own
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
