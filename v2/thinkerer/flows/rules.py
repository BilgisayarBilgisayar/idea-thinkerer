"""What the runs may do on the user's PC (SPEC 5.5, 5.6, 13), from v1's runner\\rules.py. The pattern functions keep
v1's tests (step 03), step 32 adds what a reply may never read, and step 38 the rules themselves.

The layers: the defaults, the app's, the work's; the later one wins where it says something of the right shape. Files
never read and the user's rules in words only add up. An app that is strict anywhere is strict everywhere, and a rules
file that is there but can't be read stops the app's runs: it is never read as no changes. An app's own rules are
`projects\\<app>\\rules.json`, a work's `projects\\<app>\\work\\<work>\\rules.json`; for an app with an entry in
projects.toml its switches (`ENTRY_KINDS`, and the ones `apps.SWITCHES` adds) stand there instead. No run changes a
rule: `change` and `reset` are for the user's actions.

A reply runs in a temporary folder, and a project's rule such as `Read(/raw_data/**)` counts from the run's own folder:
so every rule is anchored to each folder the reply is given. A rules file that is there but can't be read stops it.

How a rule's path is read is in `engine\\patterns.py`, which the engine uses for a Gemini run too; its functions are offered
here as before.
"""
from __future__ import annotations

import copy
import json
import os
import re
import unicodedata
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine import claude, phases
from ..engine.patterns import _glob as _glob, _literal, _names, _paths, _reaching, disk_paths
from ..engine.patterns import data_patterns as data_patterns, is_data as is_data
from ..store import apps, files
from ..store import work as work_store

if TYPE_CHECKING:
    from ..context import Context


FEW_LINKS, FEW_RULES = 20, 200    # links denied one by one: in one folder, and in all

RULES_FILE = phases.RULES_FILE    # "rules.json"; no run may change a work's (X056)
KINDS = ("commands", "internet", "sites", "tools", "never_read", "privacy", "words")
ENTRY_KINDS = ("commands", "internet", "sites", "tools", "privacy")     # a registered app's stand in projects.toml
ADDS = ("never_read", "words")                                          # a layer only adds to these
INTERNET = ("open", "packages", "none")
PRIVACY = ("normal", "strict")
DEFAULTS: dict[str, Any] = {"commands": True, "internet": "packages", "sites": [], "tools": [], "never_read": [],
                            "privacy": "normal", "words": []}
PACKAGE_HOSTS = ["pypi.org", "files.pythonhosted.org", "registry.npmjs.org"]

# Tools in Ubuntu an app may use: "<key>": {"label": ..., "sites": [...], "about": <for the page>, "use": <for the step
# prompt>}. None are installed now (v1's FINDINGS, test 9).
TOOLS: dict[str, dict[str, Any]] = {}

# Runs have none of your keys or logins, so they can't publish; these refuse the commands as well.
PUBLISH_DENY = ("Bash(git push)", "Bash(git push *)", "Bash(git remote *)", "Bash(npm publish *)",
                "Bash(npm login *)", "Bash(twine upload *)", "Bash(gh *)")

FIXED = (
    "A run sees only this app's own folder: never the rest of your C: drive, your other projects, your "
    "Linux home, your Claude login or your keys.",
    "A run never starts Windows programs.",
    "A run never changes the runner's files here: the proposal, item.json, the guide book and its "
    "discussion, the design, the patches, your attachments, these rules, and the copy's git history.",
    "A run can't publish anything: it has none of your keys or logins, and git push and package uploads "
    "are refused.",
    "A piece of work is never less private than its app. Strict privacy means no open internet, and Gemini "
    "only where you allow it.",
    "A strict app's data is never in a run's folder: before every run, the runner checks the copy for files "
    "the app's rules mark as data, and no run starts while it finds any.",
)

LABELS = {"commands": "Commands", "internet": "Internet", "sites": "Extra sites", "tools": "Extra tools",
          "never_read": "Files never read", "privacy": "Privacy", "words": "Your rules"}
SITE_RE = re.compile(r"(\*\.)?([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")          # used with fullmatch
PATTERN_RE = re.compile(r"[\w.*?\-/\\\[\] ]{1,200}")
MAX_SITES, MAX_PATTERNS, MAX_HISTORY = 30, 30, 100
MAX_WORDS, MAX_WORD_CHARS = 30, 300
STRICT_ONLY = "Only the Strict switch on About makes an app less private."
WHOLE_NEVER_READ = ("Files never read can't be set for a whole app that has a folder: they go in the folder's own "
                    ".claude\\settings.json. Apply the change to one piece of work only.")

INTERNET_WORDS = {
    "open": "open: any site, for packages and for trying the app's real services where no key is needed. Never "
            "send the project's files or data anywhere.",
    "packages": "package downloads only (PyPI and npm){sites}. Other sites are refused, so test network code "
                "with fakes.",
    "none": "none{sites}. Use what is already installed, and test network code with fakes.",
}
NO_SHELL_RULE = re.compile(r"^- You have no shell.*?(?=^- )", re.S | re.M)
# what a person may write by hand that plainly says what it means, in any case: `commands = "off"` is off
SAID: Mapping[str, Mapping[str, Any]] = {
    "commands": {"off": False, "no": False, "false": False, "none": False, "on": True, "true": True},
    "internet": {"off": "none", "no": "none", "false": "none", "none": "none", "packages": "packages", "open": "open"},
}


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


class RuleError(ValueError):
    """A change that isn't allowed, with the reason in plain words."""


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
        later = f"{_literal(claude.rule_path(records))}/work"
        bases += [f"{later}/requests", f"{later}/*", f"{later}/*/app", f"{later}/*/repo"]
    for work in works:
        bases += [form for folder in (work.folder, work.folder / "app", work.folder / "repo") for form in _forms(folder)]
    # a `!` in front would take away from the other rules; without one the rule is only added
    work_deny = [rule for found in (known_rules.whole, *never.values()) for rule in found
                 if not rule.startswith("Read(!")]
    held = _on_disk([*deny, *work_deny])
    for base in bases:
        held += _anchor([*project, *known_rules.whole_patterns], base)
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


# ---- the rules of an app and of its work (SPEC 5.5; step 38) ----------------------------------------------

@dataclass
class Effective:
    """The rules a run gets, after the layers and the fixed limits."""
    values: dict[str, Any]                                   # kind -> value
    source: dict[str, str]                                   # kind -> "default" | "app" | "work" | "privacy"
    notes: list[str] = field(default_factory=list)           # where a layer asked for what it doesn't get
    project_deny: list[str] = field(default_factory=list)    # the project's own deny rules (no layer removes them)
    project_privacy: str = "normal"                          # "strict" when the app is strict anywhere
    changed: dict[str, Any] = field(default_factory=dict)    # kind -> when the app or the work last changed it
    work: str | None = None                                  # the work these are the rules of; None: the whole app
    has_folder: bool = False

    @property
    def strict(self) -> bool:
        return bool(self.values["privacy"] == "strict")


def said(kind: str, value: Any) -> Any:
    """A stored value in its clean form, when it plainly says what it means (`SAID`; an internet that is `false` is none
    too); any other as it is, for the layer to judge."""
    if kind == "internet" and value is False:
        return "none"
    return SAID.get(kind, {}).get(value.casefold(), value) if isinstance(value, str) else value


def project_layer(settings: Mapping[str, Any] | None) -> dict[str, Any]:
    """What an app's own settings say about its rules: only the keys they set, and only values of the right shape. A
    privacy word that isn't "normal" is strict: a slip must never make an app less private."""
    p = settings or {}
    out: dict[str, Any] = {}
    privacy = p.get("privacy")
    if privacy is not None:
        out["privacy"] = "normal" if isinstance(privacy, str) and privacy.casefold() == "normal" else "strict"
    commands, internet = said("commands", p.get("commands")), said("internet", p.get("internet"))
    if isinstance(commands, bool):
        out["commands"] = commands
    if internet in INTERNET:
        out["internet"] = internet
    if isinstance(p.get("sites"), list):
        out["sites"] = [s for s in (str(x).lower() for x in p["sites"]) if SITE_RE.fullmatch(s)]
    if isinstance(p.get("tools"), list):
        out["tools"] = [str(t) for t in p["tools"]]
    return out


def sane(kind: str, value: Any) -> bool:
    """A work's stored value of the right shape; a hand-edited rules.json may hold anything."""
    if kind == "commands":
        return isinstance(value, bool)
    if kind == "internet":
        return value in INTERNET
    if kind == "privacy":
        return isinstance(value, str) and value.casefold() in PRIVACY
    if not (isinstance(value, list) and all(isinstance(x, str) for x in value)):
        return False
    return kind != "sites" or all(SITE_RE.fullmatch(s) for s in value)


def _word_problem(text: str) -> str | None:
    """Why `text`, stripped, can't stand as one bullet of a prompt, or None."""
    if not text:
        return "A rule needs some words."
    if len(text.splitlines()) > 1 or any(unicodedata.category(c) in ("Cc", "Cs") for c in text):
        return "A rule is one line of text."
    if text.startswith("#"):
        return "A rule can't be a heading."
    if "{{" in text:
        return "A rule can't hold {{."
    return None


def _one_rule(item: Any) -> str:
    return item.replace("\t", " ").strip() if isinstance(item, str) else ""


def _words(given: Any, notes: list[str]) -> list[str]:
    """A layer's rules in words, as stored. One that can't stand in a prompt is left out, with a note."""
    if given is None:
        return []
    out: list[str] = []
    for item in given if isinstance(given, list) else [None]:
        text = _one_rule(item)
        if _word_problem(text):
            notes.append("A rule in words that isn't one line of plain text is left out.")
        else:
            out.append(text)
    return out


def _never(given: Any) -> list[str]:
    """A layer's `never_read` (checked by `_own_rules`), without blanks."""
    return [p.strip() for p in _texts(given, "never_read") if p.strip()]


def _changes(kept: Mapping[str, Any]) -> dict[str, Any]:
    history = kept.get("history")
    return {h["rule"]: h.get("at") for h in (history if isinstance(history, list) else [])
            if isinstance(h, dict) and h.get("rule") in KINDS}


def clamp(eff: Effective) -> None:
    """The fixed limits no layer can loosen."""
    v = eff.values
    if eff.project_privacy == "strict" and v["privacy"] != "strict":
        v["privacy"], eff.source["privacy"] = "strict", "privacy"
        eff.notes.append("This app is strict, so everything on it stays strict.")
    if v["privacy"] == "strict" and v["internet"] == "open":
        v["internet"] = "packages"
        if eff.source["internet"] != "default":
            eff.notes.append("Strict privacy means no open internet, so runs get package downloads and the "
                             "sites listed instead.")
        eff.source["internet"] = "privacy"
    v["tools"] = [t for t in v["tools"] if t in TOOLS]
    v["commands"] = bool(v["commands"])


@dataclass(frozen=True)
class _Found:
    """The rules of an app or a work, with what a change of them writes."""
    eff: Effective
    spelled: str | None                # the app's name as projects.toml has it; None without an entry
    entry: dict[str, Any]              # its section there
    path: Path                         # the rules.json of the app, or of the work
    kept: dict[str, Any]               # what that holds
    own: dict[str, Any]                # and its `rules` table


def _find(ctx: Context, app: str, work: str | None, *, deny: bool) -> _Found:
    """RulesUnreadable when the rules can't all be known. `deny`: read the project's own deny rules too, which is what a
    run needs and a change doesn't (a folder that is away mustn't keep the user from making an app stricter)."""
    try:
        records = apps.app_dir(ctx, app)
        folder = work_store.work_dir(ctx, app, work) if work is not None else None
    except (apps.AppError, ValueError) as err:
        raise RulesUnreadable(str(err)) from err
    if folder is not None and not folder.is_dir():          # a misspelled work would get the app's looser rules
        raise RulesUnreadable(f"{app} has no work {work}.")
    section = _section(ctx, app)
    found = apps.project_section(apps.read_projects(ctx), app)
    spelled = found[0] if found else None
    if problem := apps.projects_problem(ctx):       # asked after the reads: else an app seems to have no entry
        raise RulesUnreadable(problem)
    work_rules(ctx, app)                                    # one that can't be read may be the strict one
    app_kept, app_own = _app_rules(ctx, app)
    settings: Mapping[str, Any] = section if spelled else app_own
    project = project_deny(section) if deny else []

    values = copy.deepcopy(DEFAULTS)
    source = {kind: "default" for kind in KINDS}
    notes: list[str] = []
    layer = project_layer(settings)
    for kind, value in layer.items():
        values[kind], source[kind] = value, "app"
    notes += [f"The app's setting for {LABELS[kind].lower()} isn't understood, so it is ignored."
              for kind in ENTRY_KINDS if kind in settings and kind not in layer]
    for kind, items in (("never_read", _never(app_own.get("never_read"))), ("words", _words(app_own.get("words"), notes))):
        if items:
            values[kind], source[kind] = list(dict.fromkeys(items)), "app"
    changed = _changes(app_kept)

    kept, own, path = app_kept, app_own, records / RULES_FILE
    if folder is not None:
        path = folder / RULES_FILE
        kept, own = _own_rules(path, f"{work}'s {RULES_FILE}")
        for kind in ENTRY_KINDS:
            if kind not in own:
                continue
            value = said(kind, own[kind])
            if sane(kind, value):
                values[kind] = value.casefold() if kind == "privacy" else copy.deepcopy(value)
                source[kind] = "work"
            else:
                notes.append(f"This work's setting for {LABELS[kind].lower()} isn't understood, so it is ignored.")
        for kind, items in (("never_read", _never(own.get("never_read"))), ("words", _words(own.get("words"), notes))):
            if items:
                values[kind], source[kind] = list(dict.fromkeys([*values[kind], *items])), "work"
        changed.update(_changes(kept))

    record = apps.load_app(ctx, app)
    has_folder = bool(record and record.folder) or bool(str(section.get("path") or section.get("folder") or "").strip())
    eff = Effective(values, source, list(dict.fromkeys(notes)), project, "strict" if strict_app(ctx, app) else "normal",
                    changed, work, has_folder)
    clamp(eff)
    return _Found(eff, spelled, section if spelled else {}, path, kept, own)


def effective(ctx: Context, app: str, work: str | None = None) -> Effective:
    """The rules of a run on the app (`work` None) or on one piece of its work: the defaults, the app's, the work's, then
    the fixed limits. RulesUnreadable when a rules file of the app, projects.toml or the project's folder can't be read,
    or there is no such work."""
    return _find(ctx, app, work, deny=True).eff


# ---- changing them ------------------------------------------------------------------------------------------

def parse_list(text: str) -> list[str]:
    return [x for x in re.split(r"[\s,;]+", text or "") if x]


def _list(value: Any, split: Any, what: str) -> list[str]:
    """A list of texts as a form or a card gives it: a list, or one text that `split` takes apart."""
    if isinstance(value, str):
        return list(split(value))
    if isinstance(value, (list, tuple)) and all(isinstance(x, str) for x in value):
        return list(value)
    raise RuleError(f"{what} are a list of texts.")


def validate(kind: str, value: Any, eff: Effective) -> Any:
    """A change from the page or from the conversation, checked, in its stored form. RuleError with the reason when it
    isn't allowed."""
    if kind == "commands":
        if isinstance(value, bool):
            return value
        if value not in ("on", "off"):
            raise RuleError("Commands are either on or off.")
        return value == "on"
    if kind == "internet":
        if value not in INTERNET:
            raise RuleError("The internet is open, package downloads only, or none.")
        if value == "open" and eff.strict:
            raise RuleError("A strict app can't have the open internet. Choose package downloads only or none, and "
                            "list the sites it needs.")
        return value
    if kind == "sites":
        sites = [s for s in (x.lower().strip() for x in _list(value, parse_list, "Extra sites")) if s]
        if bad := [s for s in sites if not SITE_RE.fullmatch(s)]:
            raise RuleError(f"Not a site name: {', '.join(bad[:3])}. Write names like pypi.org or *.example.com "
                            "(the star covers the site's subdomains).")
        if len(sites) > MAX_SITES:
            raise RuleError(f"At most {MAX_SITES} sites; for more, open the internet.")
        return list(dict.fromkeys(sites))
    if kind == "tools":
        tools = _list(value, parse_list, "Extra tools")
        if unknown := [t for t in tools if t not in TOOLS]:
            known = f"The tools: {', '.join(TOOLS)}." if TOOLS else "No extra tools are installed in Ubuntu now."
            raise RuleError(f"Unknown tool: {', '.join(unknown)}. {known}")
        return list(dict.fromkeys(tools))
    if kind == "never_read":
        if eff.work is None and eff.has_folder:
            raise RuleError(WHOLE_NEVER_READ)
        patterns = [p for p in (x.strip() for x in _list(value, str.splitlines, "Files never read")) if p]
        if bad := [p for p in patterns if not PATTERN_RE.fullmatch(p) or ".." in p or p.startswith(("~", "//"))]:
            raise RuleError(f"Not a file pattern: {bad[0][:60]}. Write one per line, inside the app's folder: *.csv, "
                            "data/ or notes/plan.txt.")
        if len(patterns) > MAX_PATTERNS:
            raise RuleError(f"At most {MAX_PATTERNS} patterns.")
        return list(dict.fromkeys(patterns))
    if kind == "privacy":
        if value not in PRIVACY:
            raise RuleError("Privacy is normal or strict.")
        if value == "normal" and (eff.strict or eff.project_privacy == "strict"):
            raise RuleError(STRICT_ONLY)
        return value
    if kind == "words":
        items = _list(value, lambda text: [x for x in text.splitlines() if x.strip()], "Rules in words")
        out: list[str] = []
        for text in map(_one_rule, items):
            if problem := _word_problem(text):
                raise RuleError(problem)
            if len(text) > MAX_WORD_CHARS:
                raise RuleError(f"A rule is at most {MAX_WORD_CHARS} characters.")
            out.append(text)
        out = list(dict.fromkeys(out))
        if len(out) > MAX_WORDS:
            raise RuleError(f"At most {MAX_WORDS} rules in words.")
        return out
    raise RuleError("Unknown rule.")


def _lock(ctx: Context, app: str) -> Any:
    return ctx.lock("rules-" + re.sub(r"[^A-Za-z0-9_.-]", "_", app)[:150])


def _to_change(ctx: Context, app: str, work: str | None) -> _Found:
    """`_find` for a change, with what would make the write wrong refused before anything is written."""
    found = _find(ctx, app, work, deny=False)
    if work is None and found.spelled is None and not found.path.parent.is_dir():
        raise RuleError(f"There is no app {app}.")
    if not isinstance(found.kept.get("history") or [], list):
        raise RulesUnreadable(f"{found.path.parent.name}'s {RULES_FILE}: history isn't a list")
    return found


def _save(ctx: Context, found: _Found, own: Mapping[str, Any], kind: str, before: Any, after: Any, by: str) -> None:
    history = found.kept.get("history") or []
    entry = {"at": ctx.clock(), "rule": kind, "from": before, "to": after, "by": by}
    files.write_json(found.path, {**found.kept, "rules": dict(own), "history": [*history, entry][-MAX_HISTORY:]})


def change(ctx: Context, app: str, kind: str, value: Any, *, work: str | None = None, by: str = "page") -> bool:
    """Save one rule of one work, or of the whole app (`work` None), checked first, with its history; False when nothing
    changed. RuleError, and nothing written, when it isn't allowed. Making an app strict also takes away an open internet
    of the same place. Only the user's actions call this, and only `privacy.py` with "privacy" (step 40)."""
    with _lock(ctx, app):
        found = _to_change(ctx, app, work)
        value = validate(kind, value, found.eff)
        entry = found.spelled if work is None and kind in ENTRY_KINDS else None
        own = found.entry if entry else found.own
        before = own.get(kind) or [] if kind in ADDS else found.eff.values[kind]
        if kind in own and before == value and said(kind, own[kind]) == value:
            return False
        written = {kind: value}
        if kind == "privacy" and value == "strict" and said("internet", own.get("internet")) == "open":
            written["internet"] = "packages"
        if entry is None:
            _save(ctx, found, {**found.own, **written}, kind, before, value, by)
            return True
        for key, new in written.items():                    # the privacy first
            try:
                apps.set_project_value(ctx, entry, key, new)
            except apps.AppError as err:
                if key == kind:
                    raise RuleError(str(err)) from err
                ctx.log.warning("%s: %s stays in projects.toml, which can't be changed there", app, key)
        _save(ctx, found, found.own, kind, before, value, by)
    return True


def reset(ctx: Context, app: str, kind: str, *, work: str | None = None, by: str = "page") -> bool:
    """Back to the app's setting or the default; False when this work (or the app) hadn't changed it. A strict privacy
    isn't reset: RuleError."""
    if kind not in KINDS:
        raise RuleError("Unknown rule.")
    with _lock(ctx, app):
        found = _to_change(ctx, app, work)
        entry = found.spelled if work is None and kind in ENTRY_KINDS else None
        own = found.entry if entry else found.own
        if kind not in own:
            return False
        before = said(kind, own[kind])
        if kind == "privacy" and before is not None and str(before).casefold() != "normal":
            raise RuleError(STRICT_ONLY)
        if entry is not None:
            try:
                apps.drop_project_value(ctx, entry, kind)
            except apps.AppError as err:
                raise RuleError(str(err)) from err
        _save(ctx, found, {k: v for k, v in found.own.items() if entry or k != kind}, kind, before, None, by)
    return True


# ---- what a run gets of them, and how they read ---------------------------------------------------------------

def network(eff: Effective, extra: Sequence[str] = ()) -> dict[str, Any]:
    """The sandbox's internet rule for a run with commands (`RunSpec.network`). `extra`: the hosts of what the app
    becomes (step 41), added only to the package hosts. A strict app never gets every site."""
    v = eff.values
    if v["internet"] == "open" and not eff.strict:
        return {"allowedDomains": ["*"]}
    hosts = list(v["sites"])
    if v["internet"] in ("packages", "open"):
        hosts += PACKAGE_HOSTS + [h for h in extra if h == "localhost" or SITE_RE.fullmatch(h)]
    for t in v["tools"]:
        hosts += TOOLS[t]["sites"]
    return {"allowedDomains": sorted(set(hosts)), "strictAllowlist": True}


def deny_rules(eff: Effective, commands: bool = False) -> list[str]:
    """The project's own deny rules, the files never read, and for a run with commands the publishing commands. Where
    they hold (a run's folders) is for who builds the run's spec."""
    never = [r for r in pattern_rules(eff.values["never_read"]) if not r.startswith("Read(!")]     # `!` takes away
    return list(dict.fromkeys([*eff.project_deny, *never, *(PUBLISH_DENY if commands else ())]))


def describe(kind: str, eff: Effective) -> str:
    """A rule's value in plain words."""
    v = eff.values[kind]
    if kind == "commands":
        return ("On: build steps run tests, installs and the app inside Ubuntu's sandbox." if v else
                "Off: build steps write code without running it.")
    if kind == "internet":
        return {"open": "Open: any site.",
                "packages": "Package downloads only (PyPI and npm), and the extra sites.",
                "none": "None, apart from the extra sites."}[v]
    if kind == "sites":
        if eff.values["internet"] == "open":
            return "Not needed while the internet is open." + (f" Listed for later: {', '.join(v)}." if v else "")
        return ", ".join(v) if v else "None."
    if kind == "tools":
        return "; ".join(f"{TOOLS[t]['label']} ({TOOLS[t]['about']})" for t in v) if v else "None."
    if kind == "never_read":
        parts = [", ".join(v)] if v else []
        if eff.project_deny:
            n = len(eff.project_deny)
            parts.append(f"{'and ' if v else ''}the project's own {n} deny rule{'s' if n != 1 else ''}")
        return " ".join(parts) if parts else "None beyond the fixed limits."
    if kind == "privacy":
        return "Strict: no open internet, and Gemini only where you allow it." if v == "strict" else "Normal."
    if kind == "words":
        return " ".join(v) if v else "None."
    return str(v)


def summary(eff: Effective, commands: bool) -> dict[str, Any]:
    """What a run's record keeps about the rules it ran with (`commands`: it really had them)."""
    v = eff.values
    return {"commands": bool(commands), "internet": v["internet"] if commands else "none",
            "sites": list(v["sites"]) if commands and v["internet"] != "open" else [],
            "tools": list(v["tools"]) if commands else [], "privacy": v["privacy"],
            "deny_rules": len(deny_rules(eff, commands))}


def summary_text(kept: Any) -> str:
    """One line for a run's record on the page; "" when the run recorded no rules."""
    if not isinstance(kept, dict):
        return ""
    if not kept.get("commands"):
        parts = ["no commands"]
    else:
        words = {"open": "open internet", "packages": "package downloads", "none": "no internet"}
        internet = kept.get("internet")
        line = words.get(internet, internet) if isinstance(internet, str) else str(internet)
        sites, tools = kept.get("sites"), kept.get("tools")
        if isinstance(sites, list) and sites:
            line += f" + {len(sites)} site{'s' if len(sites) != 1 else ''}"
        parts = ["commands in Ubuntu", str(line)]
        if isinstance(tools, list) and tools:
            parts.append(", ".join(str(TOOLS.get(str(t), {}).get("label", t)) for t in tools))
    if kept.get("privacy") == "strict":
        parts.append("strict privacy")
    return "; ".join(parts)


# ---- the rules in prompts -------------------------------------------------------------------------------------

def commands_rule(ctx: Context, eff: Effective, workdir: str, build: str = "") -> str:
    """The rules about commands for a build step that has them; `build`: how what the app becomes is built and tried
    (step 41)."""
    v = eff.values
    sites = f", plus {', '.join(v['sites'])}" if v["sites"] else ""
    internet = INTERNET_WORDS[v["internet"]].replace("{sites}", sites)
    tools = "".join(f"\n- Extra tool: {TOOLS[t]['use']}" for t in v["tools"])
    text = (ctx.code / "prompts" / "commands.md").read_text(encoding="utf-8").strip()
    text = text.replace("{{workdir}}", workdir).replace("{{internet}}", internet).replace("{{tools}}", tools)
    return text + "\n" + build if build else text


def exec_rules(ctx: Context, eff: Effective, commands: str | None = None, name: str = "rules_exec.md") -> str:
    """The rules of a run: `rules_exec.md` (or the request runs' `rules_request.md`), with its "no shell" rule replaced
    by `commands` for a run that has them, then how every app works, then the user's rules in words."""
    text = (ctx.code / "prompts" / name).read_text(encoding="utf-8").strip()
    if commands:
        text = NO_SHELL_RULE.sub(lambda _: commands.rstrip() + "\n", text)
    text += phases.app_principles(ctx)
    if words := eff.values["words"]:
        text += ("\n\n## The user's rules for this app\n\nThey never loosen a rule above.\n\n"
                 + "\n".join(f"- {word}" for word in words))
    return text
