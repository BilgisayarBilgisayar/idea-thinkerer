"""What the runs may do on the user's PC (SPEC 5.5, 5.6, 13), from v1's runner\\rules.py. The pattern functions keep
v1's tests (step 03), and step 38 adds the rules themselves.

The layers: the defaults, the app's, the work's; the later one wins where it says something of the right shape. Files
never read and the user's rules in words only add up. An app that is strict anywhere is strict everywhere, and a rules
file that is there but can't be read stops the app's runs: it is never read as no changes. An app's own rules are
`projects\\<app>\\rules.json`, a work's `projects\\<app>\\work\\<work>\\rules.json`; for an app with an entry in
projects.toml its switches (`ENTRY_KINDS`, and the ones `apps.SWITCHES` adds) stand there instead. No run changes a
rule: `change` and `reset` are for the user's actions.

Which files a run may read is in `reads.py` (it came out of here in step 39), and how a rule's path is read in
`engine\\patterns.py`; the names of both are offered here as before.
"""
from __future__ import annotations

import copy
import os
import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine import claude as claude, phases
from ..engine.patterns import _glob as _glob
from ..engine.patterns import data_patterns as data_patterns, is_data as is_data
from ..store import apps, files, runs
from ..store import work as work_store
# what was here until step 39, offered as before
from .reads import (FEW_LINKS as FEW_LINKS, FEW_RULES as FEW_RULES, PRIVACY, PUBLISH_DENY as PUBLISH_DENY,
                    RULES_FILE as RULES_FILE, RulesUnreadable as RulesUnreadable, WorkRules as WorkRules, _app_rules,
                    _lock, _own_rules, _section, _texts, anchored as anchored, data_rules as data_rules,
                    folded as folded, has_commands, holds_data as holds_data, pattern_rules as pattern_rules,
                    project_deny as project_deny, reply_reads as reply_reads, said_in as said_in,
                    start_strict as start_strict, strict_app as strict_app, unreadable as unreadable,
                    work_rules as work_rules)

if TYPE_CHECKING:
    from ..context import Context
    from ..engine.phases import RunSpec


KINDS = ("commands", "internet", "sites", "tools", "never_read", "privacy", "words")
ENTRY_KINDS = ("commands", "internet", "sites", "tools", "privacy")     # a registered app's stand in projects.toml
ADDS = ("never_read", "words")                                          # a layer only adds to these
INTERNET = ("open", "packages", "none")
DEFAULTS: dict[str, Any] = {"commands": True, "internet": "packages", "sites": [], "tools": [], "never_read": [],
                            "privacy": "normal", "words": []}
PACKAGE_HOSTS = ["pypi.org", "files.pythonhosted.org", "registry.npmjs.org"]
# what building some kinds of app downloads from (v1's list, for the `extra` of `network`; step 41 takes them from here):
# Android and Gradle, .NET, Go. They come with the package downloads only.
BUILD_HOSTS = ["dl.google.com", "maven.google.com", "repo.maven.apache.org", "repo1.maven.org", "plugins.gradle.org",
               "plugins-artifacts.gradle.org", "api.nuget.org", "proxy.golang.org", "sum.golang.org"]

# Tools in Ubuntu an app may use: "<key>": {"label": ..., "sites": [...], "about": <for the page>, "use": <for the step
# prompt>}. None are installed now (v1's FINDINGS, test 9).
TOOLS: dict[str, dict[str, Any]] = {}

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


class RuleError(ValueError):
    """A change that isn't allowed, with the reason in plain words."""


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


def takes_away(kind: str, before: Any, after: Any, *, internet: str | None = None) -> bool:
    """Whether a run that started under `before` may do something that `after` forbids. The user's words are no lock, and
    the extra sites give nothing while the `internet` of the same rules is open (None: not known)."""
    if kind == "never_read":
        return any(item not in before for item in after)
    if kind == "sites" and internet == "open":
        return False
    if kind in ("sites", "tools"):
        return any(item not in after for item in before)
    if kind == "internet":
        return INTERNET.index(after) > INTERNET.index(before)
    if kind == "privacy":
        return bool(after == "strict" != before)
    return kind == "commands" and bool(before) and not after


def one_internet(ctx: Context, app: str, work: str | None, eff: Effective) -> str | None:
    """The internet of every run that the rules `eff` are for, to ask `takes_away` with. None when some work of the app has a
    setting of its own: the whole app's extra sites may count there, open as the app's internet is."""
    own = work is None and any("internet" in _own_rules(w.folder / RULES_FILE, f"{w.folder.name}'s {RULES_FILE}")[1]
                               for w in work_rules(ctx, app))
    return None if own else str(eff.values["internet"])


def _end_looser(ctx: Context, app: str, kind: str, was: Effective, work: str | None) -> None:
    """After a change: what is running started under the rules before it, so a stricter one ends it (E36), and so does one
    that can't be read back."""
    try:
        stricter = takes_away(kind, was.values[kind], _to_change(ctx, app, work).eff.values[kind],
                              internet=one_internet(ctx, app, work, was))
    except (RulesUnreadable, RuleError):
        stricter = True
    if stricter:                                    # strict anywhere is strict everywhere: every work's runs
        runs.stop_live(ctx, app, runs.STRICTER, None if kind == "privacy" else work)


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
            _end_looser(ctx, app, kind, found.eff, work)
            return True
        for key, new in written.items():                    # the privacy first
            try:
                apps.set_project_value(ctx, entry, key, new)
            except apps.AppError as err:
                if key == kind:
                    raise RuleError(str(err)) from err
                ctx.log.warning("%s: %s stays in projects.toml, which can't be changed there", app, key)
        _save(ctx, found, found.own, kind, before, value, by)
        _end_looser(ctx, app, kind, found.eff, work)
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
        _end_looser(ctx, app, kind, found.eff, work)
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


def beyond(ctx: Context, spec: RunSpec, app: str, work: str | None) -> str | None:
    """Why a finished spec asks for more than the rules of the app (and this work) give now, or None: they may have become
    stricter since it was built. Its commands, and the sites a run can reach: one with commands, or one of the other
    families, whose own page tool goes by the same list. RulesUnreadable when the rules can't be known."""
    # the git and status commands of an audit, each a fixed text of ours, are no commands of the app's
    audit = bool(spec.shell_allow) and not spec.shell and not spec.ubuntu \
        and all(rule in phases.AUDIT_SHELL_ALLOW for rule in spec.shell_allow)
    commands = has_commands(spec)
    sites = spec.network.get("allowedDomains") or []
    asked = set(sites) - {"localhost"} if commands or spec.meta.get("player") != "claude" else set()
    if not asked and (audit or not commands):
        return None
    eff = _find(ctx, app, work, deny=False).eff
    if commands and not audit and not eff.values["commands"]:
        return f"The rules of {app} no longer let a run use commands."
    allowed = network(eff, BUILD_HOSTS)["allowedDomains"]
    if asked and "*" not in allowed and asked - set(allowed):
        return f"The rules of {app} no longer let a run reach every site this one asks for."
    return None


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
