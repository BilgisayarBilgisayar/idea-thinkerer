"""Which files a run may read (SPEC 5.6, 13; G5 step 39). It came out of `rules.py`, which still offers its names: an
app's deny rules as its folder, projects.toml and its rules.json files give them, the folders a reply may read, and the
look at a finished run's spec before anything starts (`guard`).

A rules file that is there but can't be read stops the app's runs: it is never read as no rules. How a rule's path is
read is in `engine\\patterns.py`.
"""
from __future__ import annotations

import itertools
import json
import os
import re
import unicodedata
from collections import Counter
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine import claude, phases, queue
from ..engine.patterns import _literal, _paths, _reaching, data_patterns, disk_paths, is_data
from ..store import apps, files

if TYPE_CHECKING:
    from ..context import Context
    from ..engine.phases import RunSpec


FEW_LINKS, FEW_RULES = 20, 200    # links denied one by one: in one folder, and in all

CODE = ("repo", "app", ".trial/code")      # a piece of work's code folders, below its own (step 117's throwaway version too)

RULES_FILE = phases.RULES_FILE    # "rules.json"; no run may change a work's (X056)
PRIVACY = ("normal", "strict")

# Runs have none of your keys or logins, so they can't publish; these refuse the commands as well.
PUBLISH_DENY = ("Bash(git push)", "Bash(git push *)", "Bash(git remote *)", "Bash(npm publish *)",
                "Bash(npm login *)", "Bash(twine upload *)", "Bash(gh *)")

# the other family's checks: `gemini_checks` allows these
CHECK_PHASES = ("plan_check", "brief_check", "group_check", "fix_check", "final_check")
MOST_NAMES = 20                                                 # of `data_in`
OWN_DOCUMENTS = (".md", ".json")        # what the program itself writes in ideas\\ and state\\: no data of an app's
OWN_PLACES = (("timelines", ".jsonl"), ("wishes", "*", ".png"))      # and by their place in ideas\\: talks and drawings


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


# ---- reading an app's rules ----------------------------------------------------------------------------------------

class RulesUnreadable(ValueError):
    """A rules file or the project's folder is there but can't be read: a reply never runs with rules it doesn't know."""


def _lock(ctx: Context, app: str) -> Any:
    return ctx.lock("rules-" + re.sub(r"[^A-Za-z0-9_.-]", "_", app)[:150])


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
        value = json.loads(files.read_bytes(path).decode("utf-8-sig"))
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


def _own_rules(path: Path, name: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """(what a rules.json holds, its `rules` table), both {} when there is none. RulesUnreadable when it is there and
    can't be read, or says something about privacy or files never read that isn't understood; `name` is it in words."""
    value = _read_rules(path) or {}
    own = value.get("rules")
    if own is None:
        own = {}
    if not isinstance(own, dict):
        raise RulesUnreadable(f"{name}: rules isn't a table")
    privacy = own.get("privacy")
    if privacy is not None and not (isinstance(privacy, str) and privacy.casefold() in PRIVACY):
        raise RulesUnreadable(f"{name}: privacy isn't normal or strict")
    _texts(own.get("never_read"), f"{name}: never_read")
    return value, own


def _app_rules(ctx: Context, app: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """`_own_rules` of the app's own `projects\\<app>\\rules.json`."""
    return _own_rules(ctx.projects_dir / app / RULES_FILE, f"{app}'s {RULES_FILE}")


def _odd_rule(deny: Sequence[str]) -> str | None:
    """A deny rule that says Read and can't be understood, or None."""
    return next((rule for rule in deny if re.match(r"\s*read\s*\(", rule, re.IGNORECASE) and not _paths(rule)), None)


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
    """The rules that deny the links in one folder a reply is given, and where they lead (`_shut_links`)."""
    return [rule for name in dict.fromkeys(itertools.chain(*_shut_links(ctx, folder, links, given, deny)))
            for rule in (f"Read({name})", f"Read({name}/**)")]


def _shut_links(ctx: Context, folder: Path, links: Sequence[Path], given: Sequence[Path],
                deny: Sequence[str]) -> tuple[list[str], list[str]]:
    """What to deny, as rules name it, for the `links` in one `folder` a run is really given (of a reply: the app's records, or its copy) which
    lead out of it, to a place a rule covers or reaches into, to a folder that holds a denied link, or nowhere sure. A folder with many of
    them is denied whole, and with very many in all every link is denied, by the folders they are in, the deepest first.
    Where a link leads is denied too, unless a folder the reply works with is in it or around it, or there are too many."""
    if not links:
        return [], []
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
    return sorted(_forms(path)[0] for path in closed), leads if len(leads) <= FEW_RULES else []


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
        _, own = _own_rules(folder / RULES_FILE, f"{folder.name}'s {RULES_FILE}")
        never = _texts(own.get("never_read"), f"{folder.name}'s {RULES_FILE}: never_read")
        out.append(WorkRules(folder, tuple(never), str(own.get("privacy")).casefold() == "strict"))
    return out


def _section(ctx: Context, app: str) -> dict[str, Any]:
    """The app's own settings (`apps.settings_of`); RulesUnreadable when its entry in projects.toml is there and no
    table."""
    projects = apps.read_projects(ctx)
    if apps.project_section(projects, app) is None and any(name.casefold() == app.casefold() for name in projects):
        raise RulesUnreadable(f"projects.toml: {app} isn't a table")
    return apps.settings_of(ctx, app, projects)


def _own_strict(ctx: Context, app: str) -> bool:
    """Whether `projects\\<app>\\rules.json` makes the app strict. RulesUnreadable when the file is there and can't
    be read, or says anything about privacy but "normal" or "strict"."""
    return str(_app_rules(ctx, app)[1].get("privacy")).casefold() == "strict"


def start_strict(ctx: Context, app: str, at: float, by: str) -> None:
    """Make `projects\\<app>\\rules.json` say strict, for an app that is strict from its first day. A file that says
    something about privacy stays as it is, and so does one that can't be read (which counts as strict)."""
    path = apps.app_dir(ctx, app) / RULES_FILE
    with _lock(ctx, app):
        try:
            kept, own = _app_rules(ctx, app)
        except RulesUnreadable:
            return
        history = kept.get("history") or []
        if own.get("privacy") is None:
            entry = {"at": at, "rule": "privacy", "from": None, "to": "strict", "by": by}
            files.write_json(path, {**kept, "rules": {**own, "privacy": "strict"},
                                    "history": [*history, entry] if isinstance(history, list) else history})


def strict_app(ctx: Context, app: str) -> bool:
    """Whether the app is strict: `privacy = "strict"` in projects.toml, in the app's rules.json or in any work item's,
    and True when one of them can't be read, or says anything but "normal" or "strict"."""
    if apps.projects_problem(ctx):
        return True
    try:
        privacy = _section(ctx, app).get("privacy")
        if privacy is not None and (not isinstance(privacy, str) or privacy.casefold() != "normal"):
            return True
        return _own_strict(ctx, app) or any(w.strict for w in work_rules(ctx, app))
    except RulesUnreadable:
        return True


def _check_section(projects: Mapping[str, Any], app: str) -> None:
    """RulesUnreadable when the app's own section of projects.toml is what stops its runs."""
    found = apps.project_section(dict(projects), app)
    if found is None:
        if any(name.casefold() == app.casefold() for name in projects):
            raise RulesUnreadable(f"projects.toml: {app} isn't a table")
        return
    entry = found[1]
    for key in ("path", "folder"):
        if entry.get(key) is not None and not isinstance(entry[key], str):
            raise RulesUnreadable(f"projects.toml: {app}'s {key} isn't text")
    if _odd_rule(_texts(entry.get("extra_deny"), f"projects.toml: {app}'s extra_deny")):
        raise RulesUnreadable(f"projects.toml: a deny rule in {app}'s extra_deny can't be understood")


def unreadable(ctx: Context) -> list[tuple[str, str]]:
    """(app, which file and why) for each app whose runs are stopped by its own rules: its rules.json, a work's, or its
    section of projects.toml. Each file is read once. For Needs you, which has one line of its own while projects.toml
    as a whole can't be read."""
    projects = apps.read_projects(ctx)
    try:
        with os.scandir(ctx.projects_dir) as found:
            folders = [entry.name for entry in found if entry.is_dir()]
    except OSError:
        folders = []
    names = {name.casefold(): name for name in (*folders, *projects)}         # projects.toml's spelling wins
    out = []
    for app in sorted(names.values(), key=str.casefold):
        try:
            _check_section(projects, app)
            try:
                apps.app_dir(ctx, app)
            except apps.AppError:
                continue                                    # no name a folder of projects\\ can have, or a link
            _own_rules(ctx.projects_dir / app / RULES_FILE, f"projects\\{app}\\{RULES_FILE}")
            work_rules(ctx, app)
        except RulesUnreadable as err:
            out.append((app, str(err)))
    return out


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


def _own_document(path: Path, ideas: Path) -> bool:
    """A file the program itself writes, in a folder of its own: a document, or a talk or a drawing where those are kept."""
    name = path.name.casefold()
    if name.endswith(OWN_DOCUMENTS):
        return True
    parts, top = _parts(path), _parts(ideas)
    below = parts[len(top):-1] if _within(parts, top) else ()
    return any(len(below) == len(place) - 1 and name.endswith(place[-1])
               and all(want in ("*", got.casefold()) for want, got in zip(place, below)) for place in OWN_PLACES)


def _walk(folder: Path, patterns: Sequence[str], inside: str = "", ideas: Path | None = None) -> Iterator[str]:
    """The names in `folder` (relative, with /) that are data files by `patterns`, and each link or folder that can't be
    listed, which may hold one. `inside`: where `folder` is in the app, so that a rule anchored at the app's top holds.
    With `ideas` (the ideas folder; `folder` is one of the program's own) the program's documents don't count, and in
    `attachments`, what the user gave, only links and folders that can't be listed do. `.git` isn't looked into."""
    if _is_link(folder) or (inside and is_data(inside, patterns)):
        yield "."
        return
    top = f"{inside}/" if inside else ""
    attached = _parts(ideas / "attachments") if ideas is not None else ()
    stack = [(str(folder), "", False)]      # a folder, its path in `folder` with a / behind it, whether only links count
    while stack:
        here, path, given = stack.pop()
        try:
            with os.scandir(here) as found:
                entries = sorted(found, key=lambda e: e.name.casefold())
            for entry in entries:
                if entry.is_symlink() or entry.is_junction():
                    yield path + entry.name
                    continue
                is_folder = entry.is_dir(follow_symlinks=False)
                if is_folder and entry.name.casefold() == ".git":
                    continue
                if ideas is not None and is_folder and (given or _parts(Path(entry.path)) == attached):
                    stack.append((entry.path, f"{path}{entry.name}/", True))
                    continue
                if ideas is not None and not is_folder and (given or _own_document(Path(entry.path), ideas)):
                    continue
                if is_data(top + path + entry.name, patterns):
                    yield path + entry.name
                elif is_folder:
                    stack.append((entry.path, f"{path}{entry.name}/", False))
        except OSError:
            yield path.rstrip("/") or "."


def holds_data(folder: Path, patterns: list[str]) -> bool:
    """True when `folder` has a data file in it, is or holds a link, or can't be walked. `.git` isn't looked into."""
    return next(_walk(folder, patterns), None) is not None


@dataclass(frozen=True)
class _Known:
    """An app's data rules as they were read."""
    deny: list[str]                     # the project's, as they are
    works: list[WorkRules]
    strict: bool
    project: list[str]                  # the project's, as patterns of its data files
    whole: list[str]                    # the app's own `never_read` as deny rules
    whole_patterns: list[str]           # and as patterns
    never: dict[Path, list[str]]        # each work's `never_read` as deny rules
    own: dict[Path, list[str]]          # and as patterns
    patterns: list[str]                 # all of them


def _known(ctx: Context, app: str) -> _Known:
    """RulesUnreadable when the app's rules can't all be known."""
    if problem := apps.projects_problem(ctx):                   # else a strict app's copy would come with no rules
        raise RulesUnreadable(problem)
    entry = _section(ctx, app)
    deny = project_deny(entry)
    if odd := _odd_rule(deny):
        raise RulesUnreadable(f"a deny rule can't be understood: {odd[:80]}")
    works = work_rules(ctx, app)
    own_app = _app_rules(ctx, app)[1]       # one that can't be read: the app's rules aren't all known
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
    whole = pattern_rules(_texts(own_app.get("never_read"), "never_read"))
    whole_patterns = reach(whole, never_read=True)
    never = {w.folder: pattern_rules(list(w.never_read)) for w in works}
    own = {folder: reach(found, never_read=True) for folder, found in never.items()}
    patterns = [*project, *whole_patterns, *(p for found in own.values() for p in found)]
    return _Known(deny, works, strict, project, whole, whole_patterns, never, own, patterns)


def _never_deny(found: Sequence[list[str]]) -> list[str]:
    """Files never read as rules of a run; a `!` in front would take away from the other rules, and without one the rule
    is only added."""
    return [rule for rules in found for rule in rules if not rule.startswith("Read(!")]


def _put_together(deny: list[str], never: list[str], anchors: Sequence[tuple[list[str], str]]) -> list[str]:
    """A run's deny rules: the project's as they are, the files never read, and each set of data patterns under its folder
    (`anchors`: the patterns and the folder as rules name it)."""
    held = _on_disk([*deny, *never])
    for patterns, base in anchors:
        held += _anchor(patterns, base)
    # a rule may name a folder: what is under it is denied by name, not by how Claude Code reads a bare one
    out = [*deny, *never]
    for rule in held:
        out += [rule] if rule.endswith("/**)") else [rule, rule[:-1] + "/**)"]
    return out


def _code_forms(folder: Path) -> list[str]:
    """A piece of work's folder and its code folders, as rules name them."""
    return [form for place in (folder, *(folder / name for name in CODE)) for form in _forms(place)]


def _code_places(records: Path, works: Sequence[WorkRules]) -> list[str]:
    """Where code can be in an app's records, as rules name it: every work's folders, those still to come included."""
    later = f"{_literal(claude.rule_path(records))}/work"
    return [f"{later}/requests", f"{later}/*", *(f"{later}/*/{name}" for name in CODE),
            *(form for work in works for form in _code_forms(work.folder))]


def run_deny(ctx: Context, app: str, work: str | None, *, commands: bool,
             folders: Sequence[Path] | None = None) -> list[str]:
    """Every deny rule of a run on this app (`work` None) or on one piece of its work: the project's as they are and
    anchored to the run's `folders` (without them the app's copy, and the work's folder with its `app\\` and `repo\\`),
    the files the app and this work never read, and with `commands` the publishing commands. A folder of the app's records
    brings the rules of the work it is in or holds, as `reply_reads` gives them. RulesUnreadable when the rules can't all
    be known, or there is no such work."""
    known = _known(ctx, app)
    item: WorkRules | None = None
    if work is not None:
        item = next((w for w in known.works if w.folder.name.casefold() == work.casefold()), None)
        if item is None:
            raise RulesUnreadable(f"{app} has no work {work}.")
    if folders is None:
        folders = [ctx.copies / app, *([item.folder, *(item.folder / name for name in CODE)] if item else [])]
    bases = [form for folder in folders for form in _forms(folder)]
    held: list[WorkRules] = []                                  # the other work the folders give
    code: list[str] = []
    copies: list[str] = []
    for folder in folders:
        _name, kind, inside = _owners(ctx, folder).get(app.casefold(), ("", "", ()))
        low = [part.casefold() for part in inside]
        if kind == "copy":
            copies += _forms(folder)
        elif kind == "records" and low[1:] == [] and low[:1] in ([], ["work"]):
            code += _code_places(apps.app_dir(ctx, app), known.works)
            held += known.works
        elif kind == "records" and low[:1] == ["work"]:
            mine = [w for w in known.works if w.folder.name.casefold() == low[1]]
            code += [form for w in mine for form in _code_forms(w.folder)]
            held += mine
    anchors = [([*known.project, *known.whole_patterns], base) for base in [*bases, *code]]
    never = [known.whole]
    if item is not None:
        never.append(known.never[item.folder])
        anchors += [(known.own[item.folder], base) for base in bases]
    for other in held:
        never.append(known.never[other.folder])
        anchors += [(known.own[other.folder], base) for base in [*_code_forms(other.folder), *copies]]
    out = _put_together(known.deny, _never_deny(never), anchors)
    return list(dict.fromkeys([*out, *(PUBLISH_DENY if commands else ())]))


def data_rules(ctx: Context, app: str) -> tuple[bool, list[str]]:
    """(whether the app is strict, the patterns of its data files), for a look at a folder of its code (`holds_data`).
    RulesUnreadable as `reply_reads`."""
    known = _known(ctx, app)
    return known.strict, known.patterns


def reply_reads(ctx: Context, app: str) -> tuple[list[Path], list[str]]:
    """(the folders a reply on the app may read, the run's deny rules), SPEC 5.6. The folders: `projects\\<app>\\` and
    the app's copy, those that exist; never the copy of the idea thinkerer itself, and never a copy that is a link or can't
    be looked through, or a strict app's that holds data. The rules: the project's as they are and the app's own
    `never_read`, both then anchored to every folder given and to every work folder (those still to come included), each
    work item's `never_read` as it is and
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
        bases += _code_places(records, works)
    anchors = [([*project, *known_rules.whole_patterns], base) for base in bases]
    for work in works:
        anchors += [(own[work.folder], form)
                    for form in (*_code_forms(work.folder), *(_forms(copy) if copy_given else ()))]
    out = _put_together(deny, _never_deny([known_rules.whole, *never.values()]), anchors)
    denied: list[Path] = []
    if strict:
        requests = records / "work" / "requests"
        code = [requests, *(work.folder / name for work in works for name in CODE)]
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


# ---- the last look before a run (step 39) ----------------------------------------------------------------

_Parts = tuple[str, ...]


def _plain(path: Path | str) -> Path:
    """The path as written, without `..`, and without Windows' `\\\\?\\` in front."""
    text = os.path.abspath(path)
    return Path(text[4:] if text.startswith("\\\\?\\") and text[5:6] == ":" else text)


def _parts(path: Path) -> _Parts:
    return tuple(os.path.normcase(part) for part in path.parts)


def _spots(path: Path | str) -> list[_Parts]:
    """A path as its names, twice: as written and by where it leads (links, short names, case)."""
    plain = _plain(path)
    return [_parts(plain), _parts(_plain(plain.resolve()))]


def _within(path: _Parts, folder: _Parts) -> bool:
    return path[:len(folder)] == folder


def _owners(ctx: Context, path: Path) -> dict[str, tuple[str, str, _Parts]]:
    """The apps whose folder `path` is or is in: {the name in small letters: (the name, "copy" or "records", the names
    below the app's folder)}. By where it leads; as written when that is elsewhere, or the app's folder is a link."""
    plain = _plain(path)
    real = _plain(plain.resolve())
    out: dict[str, tuple[str, str, _Parts]] = {}
    for kind, base in (("copy", ctx.copies), ("records", ctx.projects_dir)):
        led = _plain(base.resolve())
        found = False
        for spot, top in ((real, led), (plain, _plain(base))):
            if len(spot.parts) <= len(top.parts) or not _within(_parts(spot), _parts(top)):
                continue
            name = spot.parts[len(top.parts)]
            if not found or _is_link(base / name):
                out.setdefault(name.casefold(), (name, kind, spot.parts[len(top.parts) + 1:]))
            found = True
    return out


def _is_own(ctx: Context, path: Path) -> bool:
    """A folder of the program's own documents."""
    return any(_within(_spots(path)[1], _spots(top)[1]) for top in (ctx.ideas, ctx.state))


def _your_folders(ctx: Context) -> list[tuple[str, _Parts]]:
    """(the app, a spelling of its folder) for each folder of yours, from projects.toml and the apps' records; `_claude`
    apart, which is used in place. ValueError for one that can't be placed."""
    given: list[tuple[str, Any]] = []
    for name, section in apps.read_projects(ctx).items():
        if not isinstance(section, dict):
            raise ValueError(f"{name} isn't a table")
        given += [(name, section.get(key)) for key in ("path", "folder")]
    given += [(app.name, app.folder) for app in apps.apps(ctx, sync=False) if app.kind != "itself"]
    out: list[tuple[str, _Parts]] = []
    for name, folder in given:
        if name.casefold() == apps.SELF.casefold() or folder is None or (isinstance(folder, str) and not folder.strip()):
            continue
        if not (isinstance(folder, str) and Path(folder).is_absolute()):
            raise ValueError(f"the folder of {name} isn't a full path")
        out += [(name, spot) for spot in _spots(folder)]
    return out


def _closed(folder: Path, deny: Sequence[str]) -> bool:
    return all(f"Read({form}/**)" in deny for form in _forms(folder))


def _records_data(records: Path, folder: Path, inside: _Parts, known: _Known, deny: Sequence[str],
                  commands: bool) -> Iterator[str]:
    """What of an app's records counts as data in `folder` (its names below `records`: `inside`): what is in the code
    folders (`CODE` of each work, `work\\requests`) and each link on the way to them. One that `deny`
    closes whole is fine for a run without a shell, which `deny` doesn't hold back."""
    given = tuple(os.path.normcase(part) for part in inside)
    code = [records / "work" / "requests", *(w.folder / name for w in known.works for name in CODE)]
    links = [f for f in (records / "work", *(w.folder for w in known.works)) if _is_link(f)]
    for target in [*links, *code]:
        below = target.relative_to(records).parts
        name = tuple(os.path.normcase(part) for part in below)
        if not (_within(given, name) or _within(name, given)) or (not commands and _closed(target, deny)):
            continue
        if target in links:
            yield "/".join(below[len(inside):]) or "."
        elif _within(given, name):                      # the folder is a code folder, or in one
            yield from _walk(folder, known.patterns, "/".join(inside[len(below):]))
        elif os.path.lexists(target):
            to = "/".join(below[len(inside):])
            yield from (to if found == "." else f"{to}/{found}" for found in _walk(target, known.patterns))


def _shut(name: str, deny: Collection[str]) -> bool:
    """Whether the rules close a link, by its name in them. `Read(x/**)` is what is in x and not x itself, as in gitignore
    (tried with git, 2026-12-26), so a link to a file needs `Read(x)` too. A folder around it that is closed holds both."""
    return (f"Read({name})" in deny and f"Read({name}/**)" in deny) \
        or any(f"Read({name[:m.start()]}/**)" in deny for m in re.finditer("/", name) if m.start())


def _open_link(ctx: Context, app: str, folders: Sequence[Path], known: _Known, spec: RunSpec, needed: Sequence[str],
               commands: bool) -> bool:
    """Whether one of the `folders` given to a run on a strict app is of the app's records and holds a link that the run's
    rules leave open (a shell isn't held back by them), or a folder that can't be listed. A link is fine only where it
    stays in the folder that was given: the records around that one aren't given with it. The code folders are looked at
    by `_records_data`."""
    records = apps.app_dir(ctx, app)
    code = [records / "work" / "requests", *(w.folder / name for w in known.works for name in CODE)]
    given: list[Path] = []
    for folder in folders:
        found = _owners(ctx, folder).get(app.casefold())
        if found is None or found[1] != "records" or not folder.is_dir():
            continue
        if any(_is_link(records.joinpath(*found[2][:n])) for n in range(1, len(found[2]) + 1)):
            return True
        given.append(records.joinpath(*found[2]))
    closed = [f"Read({form}/**)" for place in code if _closed(place, spec.deny) for form in _forms(place)]
    deny = set(spec.deny)
    for target in given:
        around = [*code, *(other for other in given if _parts(other) != _parts(target))]
        if any(_within(_parts(target), _parts(place)) for place in around):     # a code folder, or seen with the one around it
            continue
        try:
            links = _links(target, set(code))
        except RulesUnreadable:
            return True
        names, _leads = _shut_links(ctx, target, links, (spec.cwd, *spec.add_dirs), [*needed, *closed])
        if names and (commands or not all(_shut(name, deny) for name in names)):
            return True
    return False


def _data_in(ctx: Context, app: str, folder: Path, known: _Known, deny: Sequence[str],
             commands: bool) -> Iterator[str]:
    """The data of a strict app in a folder a run gets, by name. Another app's folder is judged by that app's rules."""
    owners = _owners(ctx, folder)
    found = owners.get(app.casefold())
    if owners and found is None:
        return
    if not folder.is_dir():
        yield "."
    elif found is None:
        yield from _walk(folder, known.patterns, ideas=ctx.ideas if _is_own(ctx, folder) else None)
    elif found[1] == "copy":
        yield from _walk(folder, known.patterns, "/".join(found[2]))
    else:
        yield from _records_data(apps.app_dir(ctx, app), folder, found[2], known, deny, commands)


def data_in(ctx: Context, app: str, folder: Path) -> list[str]:
    """A strict app's data files in a folder a run gets, `MOST_NAMES` at most, for the user's page only: never for a log,
    a prompt, an error or a notification. [] for a normal app. RulesUnreadable when the rules can't all be known."""
    known = _known(ctx, app)
    if not known.strict:
        return []
    return list(itertools.islice(_data_in(ctx, app, folder, known, (), False), MOST_NAMES))


def _written(ctx: Context, app: str, named: str, known: _Known, deny: Sequence[str], commands: bool) -> bool:
    """Whether a path a run may write holds or is data of a strict app: a folder (or a pattern's folder) as the run's
    folders are looked at, a file by its name, one still to be made too."""
    path = _writing(named)
    if path.is_dir():
        return next(_data_in(ctx, app, path, known, deny, commands), None) is not None
    owners = _owners(ctx, path)
    found = owners.get(app.casefold())
    if found is None:
        if owners or (_is_own(ctx, path) and _own_document(path, ctx.ideas)):
            return False
        return is_data(path.name, known.patterns)
    _, kind, inside = found
    if kind == "records":
        low = [part.casefold() for part in inside]
        if low[:2] == ["work", "requests"]:
            inside = inside[2:]
        elif low[:1] == ["work"] and low[2:3] in (["app"], ["repo"]):
            inside = inside[3:]
        elif low[:1] == ["work"] and low[2:4] == [".trial", "code"]:
            inside = inside[4:]
        else:
            return False
    return bool(inside) and is_data("/".join(inside), known.patterns)


def _writing(named: str) -> Path:
    """A path a run may write; of a pattern, the folder before its first `*`, `?` or `[`."""
    return Path(*itertools.takewhile(lambda part: not re.search(r"[*?\[]", part), Path(named).parts))


def has_commands(spec: RunSpec) -> bool:
    """Whether a run may use commands: Claude's come with the tool, another family's with `shell` alone (`agy.py`). No
    `Read` rule holds them back."""
    return spec.shell or "Bash" in spec.tools


def _works_at(records: Path, works: Sequence[WorkRules], paths: Sequence[Path]) -> list[str | None]:
    """The works a run with these `paths` is on, as they are written and by where links lead: each that a path is in, and
    each that it holds. With the app's whole `work\\` or its records, the app itself too (None)."""
    top = _spots(records / "work")
    placed = [(w.folder.name, _spots(w.folder)) for w in works]
    out: list[str | None] = []
    for spots in map(_spots, paths):
        if any(_within(there, here) for there in top for here in spots):
            out.append(None)
        out += [name for name, places in placed
                if any(_within(here, there) or _within(there, here) for there in places for here in spots)]
    return list(dict.fromkeys(out))


def _app_problem(ctx: Context, spec: RunSpec, app: str) -> str | None:
    """Why this run on `app` may not start."""
    records = apps.app_dir(ctx, app)
    known = _known(ctx, app)
    if os.path.lexists(records / "app.json"):
        record = json.loads(files.read_bytes(records / "app.json").decode("utf-8-sig"))
        if record.get("refresh_copy") not in (None, False):
            return f"The copy of {app} is being made again under its new privacy."
    folders = [folder for folder in (spec.cwd, *spec.add_dirs) if app.casefold() in _owners(ctx, folder)]
    commands = has_commands(spec)
    hidden = f"{app} is strict, and this run would get data of it, a link, or a folder that can't be looked through."
    if spec.meta.get("player") != "claude" and queue.kept_out(apps.settings_of(ctx, app)):
        return f"A rule about the code of {app} keeps Gemini out of it."
    if known.strict:
        if spec.meta.get("player") != "claude":
            key = "gemini_checks" if spec.meta.get("phase") in CHECK_PHASES else "allow_gemini"
            if apps.settings_of(ctx, app).get(key) is not True:
                return f"{app} is strict, so only Claude may run on it."
        allowed = spec.network.get("allowedDomains")
        if allowed is not None and "*" in allowed:
            return f"{app} is strict, so no run on it may reach any site."
        if any(next(_data_in(ctx, app, folder, known, spec.deny, commands), None) is not None
               for folder in (spec.cwd, *spec.add_dirs)) \
                or any(_written(ctx, app, named, known, spec.deny, commands)
                       for named in (*spec.writable, *spec.wrap_up_writable)):
            return hidden
    meant = spec.meta.get("app")
    work = spec.meta.get("work") if isinstance(meant, str) and meant.casefold() == app.casefold() else None
    works = [work, *_works_at(records, known.works, [_writing(named) for named in (*spec.writable, *spec.wrap_up_writable)])]
    needed = [rule for one in dict.fromkeys(works) for rule in run_deny(ctx, app, one, commands=commands, folders=folders)]
    if set(needed) - set(spec.deny):
        return f"The run on {app} lacks a rule that keeps it from files it may not read."
    if known.strict and _open_link(ctx, app, folders, known, spec, needed, commands):
        return hidden
    from . import rules                             # it reads this module: only here, when both are there
    # `run_deny` has the files never read of the works in `folders`; what else those works' rules say is asked here
    works += _works_at(records, known.works, (spec.cwd, *spec.add_dirs))
    return next((why for one in dict.fromkeys(works) if (why := rules.beyond(ctx, spec, app, one))), None)


def _leads_out(ctx: Context, spec: RunSpec, yours: Sequence[_Parts]) -> bool:
    """Whether a folder given to the run holds a link to a place of the program's or the user's that isn't given to it, or
    can't be looked through. Asked for another family only: Claude Code refuses a path that "resolves through a symlink" to
    a place outside its folders, and its searches don't follow one (tried on 2.1.337, 2026-12-26)."""
    folders = (spec.cwd, *spec.add_dirs)
    given = [spot for folder in folders for spot in _spots(folder)]
    kept = [*yours, *(spot for base in (ctx.data, ctx.copies, ctx.projects_dir) for spot in _spots(base))]
    try:
        leads = [_spots(link)[1] for folder in folders if folder.is_dir() for link in _links(folder, ())]
    except (RulesUnreadable, OSError, RuntimeError):
        return True
    return any(not any(_within(lead, there) for there in given)
               and any(_within(lead, place) or _within(place, lead) for place in kept) for lead in leads)


def _look(ctx: Context, spec: RunSpec) -> str | None:
    """`guard`'s answer: an `EveryRun` for what no run gets past, whatever its app."""
    if apps.projects_problem(ctx):
        return phases.EveryRun("projects.toml can't be read, so which folders are yours isn't known and no run starts.")
    writes = [*spec.writable, *spec.wrap_up_writable]
    paths = [spec.cwd, *spec.add_dirs, *(_writing(named) for named in writes)]
    if not all(path.is_absolute() for path in paths):
        return "The run names a path that isn't a full one, so it can't be checked."
    try:
        yours = _your_folders(ctx)
    except ValueError:
        return phases.EveryRun("projects.toml or an app's record names a folder that can't be placed, so no run starts.")
    except Exception as err:                            # not about this run either; its words may name a file
        return phases.EveryRun(f"The run can't be checked ({type(err).__name__}), so it doesn't start.")
    every = [spot for base in (ctx.copies, ctx.projects_dir) for spot in _spots(base)]
    named: dict[str, str] = {}
    for path in paths:
        spots = _spots(path)
        for app, folder in yours:
            if any(_within(spot, folder) or _within(folder, spot) for spot in spots):
                return f"The run would get your own folder of {app}, or one in it or around it."
        if any(_within(base, spot) for base in every for spot in spots):
            return "The run would get the folders of every app."
        for low, found in _owners(ctx, path).items():
            named.setdefault(low, found[0])
    meant = spec.meta.get("app")
    if meant is not None:
        if not isinstance(meant, str):
            return "The run's app isn't a name, so it can't be checked."
        named.setdefault(meant.casefold(), meant)
    for app in named.values():
        try:
            problem = _app_problem(ctx, spec, app)
        except RulesUnreadable:
            return f"The rules of {app} can't be read, so no run on it starts."
        except Exception as err:                        # its words may name a file: the type only
            return f"The run on {app} can't be checked ({type(err).__name__}), so it doesn't start."
        if problem:
            return problem
    if spec.meta.get("player") != "claude" and _leads_out(ctx, spec, [folder for _app, folder in yours]):
        return "A folder of this run holds a link out of it, and only Claude is known not to follow one."
    return None


def guard(ctx: Context, spec: RunSpec) -> str | None:
    """The last look before any run, at the finished spec, whatever the flow meant: why it may not start, in one
    sentence that names the app and never a file, or None. When it can't tell, it says no. One of the pass's
    `Hooks.env_checks` (E48), so a no isn't a try; a reply asks it too."""
    try:
        return _look(ctx, spec)
    except Exception as err:
        return f"The run can't be checked ({type(err).__name__}), so it doesn't start."
