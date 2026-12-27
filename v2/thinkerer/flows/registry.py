"""The registry every flow joins (SPEC 7; G4 brief, step 31): a flow's stages as data, the order and the links of the
user-waiting ones, the check that nothing is left out, and the hooks a pass gets.

A flow is a module of this folder with a `FLOW`. It describes its stages as data (`stages`), so `check` can read them
without a fixture for each; `make` builds a `Stage` from that data.
"""
from __future__ import annotations

import importlib
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol
from urllib.parse import quote, unquote

from ..engine import trigger

if TYPE_CHECKING:
    from ..config import Config
    from ..context import Context
    from ..engine.decide import Task

WAITS = ("user", "app", "done")
# A user-waiting stage's place in Needs you (E15), by its name alone: two flows can't disagree.
URGENCY: Mapping[str, int] = {
    name: place for place, names in enumerate((
        ("blocked", "no_claude", "hook_broken", "ubuntu", "start_failed", "data_in_copy", "alert"),
        ("asks", "reply_asks", "request_asks"),
        ("guide_unapproved", "form_unchosen"),
        ("looks_pick", "design_unapproved", "try_app", "to_try"),
        ("proposal", "app_proposal", "audit_units", "idea_points"),
        ("result_waits", "request_failed", "copy_stuck", "failed_twice"),
        ("folders_grown",),
    ), start=1) for name in names}
PAGES: Mapping[str, tuple[str, ...]] = {
    "/": (), "/ideas": (), "/idea": (), "/apps": (), "/app": ("conversation", "map", "work", "about"), "/settings": (),
    "/activity": ()}
NOT_FLOWS: Mapping[str, str] = {
    "about_me": "sections of about-me.md, for taste and learn",
    "acceptance": "an app's acceptance tests and their trial; the flow of a build asks it",
    "approval": "what the user decides about a proposal; the flow is proposal's",
    "briefs": "the briefs of a build and the family that builds a group; the flow of a build asks it",
    "checks": "who checks a plan or a brief, and the questions of a check; the flow of a build asks it",
    "form": "what a new app becomes and how its build runs; the flow of a build asks it",
    "group_checks": "the check of a built group and its fix; the flow of a build asks it",
    "gates": "the tests and checks of an app, which the program runs after a step of its build",
    "guide": "the guide book of a build and the user's yes to it; the flow of a build asks it",
    "guide_asks": "what the guide book asks, its estimate and its sources, for guide",
    "maps": "the map of an app as data; its runs and draft come with step 50",
    "putback": "what a run did to a code folder, and taking it back; for group_checks",
    "pictures": "the names of the drawings a cover can show",
    "plan": "the form and plan runs of a build; the flow of a build asks it",
    "privacy": "the switches on About",
    "reads": "which files a run may read",
    "registry": "the registry itself",
    "report": "the report of a built app and the user's try of it; the flow of a build asks it",
    "rule_card": "a rule change to press Apply on",
    "rules": "what the runs may do; the other flows ask it",
    "starts": "whether an app starts and what it reaches; its gates ask it",
    "steps": "a step of an app and how it ends; the flow of a build asks it",
    "suggestions": "a list the other flows fill; shown on pages, never a stage",
    "work_runs": "what the parts of a build share; the flow is build's",
}
# a settle that couldn't have the journal's lock in time: the run is done again
BUSY = "something you did was still being written, so nothing was taken from the run; its answer is in its log"
_NAMED = ("/idea", "/app")            # pages that are one thing's: they need its name in the path
_LINK = re.compile(r"(?P<path>[^?#]*)(?:\?tab=(?P<tab>[^#]*))?(?:#(?P<anchor>[A-Za-z0-9_-]+))?")
_PLACEHOLDER = re.compile(r"\{(\w+)\}")


@dataclass(frozen=True)
class Thing:
    key: str                      # unique within its flow: "<app>/<work>", an idea's key, ...
    title: str
    app: str | None = None
    work: str | None = None
    idea: str | None = None
    private: bool = False         # a notification says nothing about it, as for a strict app's


@dataclass(frozen=True)
class StageKind:                  # what a flow says about one of its stages, as data
    waits_for: str
    ask: str = ""                 # for "user": the sentence, with {placeholders}
    link: str = ""                # for "user": page, tab and anchor, with {placeholders}


@dataclass(frozen=True)
class Stage:                      # SPEC 7
    name: str
    waits_for: str
    ask: str | None = None
    link: str | None = None
    urgency: int = 0
    since: float = 0.0
    app: str | None = None
    private: bool = False


class Flow(Protocol):
    name: str                     # its module's name
    stages: Mapping[str, StageKind]

    def things(self, ctx: Context) -> Iterable[Thing]: ...

    def stage(self, ctx: Context, thing: Thing) -> Stage: ...

    def tasks(self, ctx: Context, cfg: Config, now: float) -> list[Task]: ...      # queue.TaskSource's


def _fill(template: str, values: Mapping[str, str], encode: bool) -> str:
    """The template with each {name} replaced once (a value's own braces stay as they are)."""
    def value(found: re.Match[str]) -> str:
        if found[1] not in values:
            raise ValueError(f"no value for {{{found[1]}}}")
        return quote(values[found[1]], safe="") if encode else values[found[1]]

    return _PLACEHOLDER.sub(value, template)


def make(flow: Flow, thing: Thing, name: str, *, since: float, **values: str) -> Stage:
    """The stage `name` of `thing`, from the flow's description of it. ValueError for a name the flow doesn't list, a
    user-waiting one with no place in URGENCY, a value for a name that is the thing's own (its app, title, work or idea: a
    stage's app is always the thing's), a placeholder without a value, or a filled link `link_problem` refuses."""
    kind = flow.stages.get(name)
    if kind is None:
        raise ValueError(f"the flow {flow.name} has no stage {name!r}")
    own = {"app": thing.app, "title": thing.title, "work": thing.work, "idea": thing.idea}
    if twice := sorted(own.keys() & values.keys()):
        raise ValueError(f"{', '.join(twice)} of the stage {name!r} is the thing's own")
    given = {**values, **{k: v for k, v in own.items() if v is not None}}
    if kind.waits_for != "user":
        return Stage(name, kind.waits_for, since=since, app=thing.app, private=thing.private)
    if name not in URGENCY:
        raise ValueError(f"the stage {name!r} has no place in URGENCY")
    link = _fill(kind.link, given, True)
    problem = link_problem(link)
    if problem:
        raise ValueError(f"bad link {link!r}: {problem}")
    return Stage(name, kind.waits_for, _fill(kind.ask, given, False), link, URGENCY[name], since, thing.app,
                 thing.private)


def link_problem(link: str) -> str | None:
    """Why `link` isn't a place in the app's own pages, or None."""
    if not link.isprintable() or " " in link or "\\" in link:
        return "it has a space, a backslash or a control character"
    found = _LINK.fullmatch(link)
    if found is None:
        return "only ?tab= and then #anchor may follow the path"
    path, tab = found["path"], found["tab"]
    if path in PAGES and path not in _NAMED:
        page = path
    else:
        page, _, name = path.rpartition("/")
        if page not in _NAMED or unquote(name) in ("", ".", ".."):
            return "no such page"
    if tab is not None and tab not in PAGES[page]:
        return "the page has no such tab"
    return None


def module_names() -> list[str]:
    """The .py files of this folder, without __init__."""
    return sorted(p.stem for p in Path(__file__).parent.glob("*.py") if p.stem != "__init__")


def flows() -> list[Flow]:
    """The `FLOW` of every module that has one, by module name. An import that fails is raised."""
    modules = (importlib.import_module(f"{__package__}.{name}") for name in module_names())
    return [module.FLOW for module in modules if hasattr(module, "FLOW")]


def _stage_problem(name: str, kind: StageKind) -> str | None:
    if kind.waits_for not in WAITS:
        return f"waits for {kind.waits_for!r}, not one of {', '.join(WAITS)}"
    if kind.waits_for != "user":
        return None
    if not kind.ask:
        return "has no question"
    if not kind.link:
        return "has no link"
    if name not in URGENCY:
        return "has no place in URGENCY"
    problem = link_problem(_PLACEHOLDER.sub("x", kind.link))
    return f"has a bad link ({problem})" if problem else None


def check(flows: Sequence[Flow], modules: Sequence[str], not_flows: Mapping[str, str] = NOT_FLOWS) -> list[str]:
    """One line per thing that is left out or wrong (E14); [] when all is well."""
    names = [f.name for f in flows]
    out = [f"the module {m} has no flow and no reason in NOT_FLOWS" for m in modules
           if m not in names and m not in not_flows]
    for name in not_flows:
        if name not in modules:
            out.append(f"NOT_FLOWS names {name}, which is no module")
        elif name in names:
            out.append(f"NOT_FLOWS names {name}, which is a flow")
    for name in dict.fromkeys(names):
        if name not in modules:
            out.append(f"the flow {name} is no module of flows")
        if names.count(name) > 1:
            out.append(f"two flows are named {name}")
    for flow in flows:
        for name, kind in flow.stages.items():
            problem = _stage_problem(name, kind)
            if problem:
                out.append(f"the stage {name} of {flow.name} {problem}")
    return out


def hooks(found: Sequence[Flow] | None = None) -> trigger.Hooks:
    """What the flows give a pass: the last look before every run (`reads.guard`), what is set up around it (the emulator),
    every flow as a source of tasks, their section of STATUS.md, what waits for a notification, the upkeep (`upkeep`)
    and half-done approvals (`finish_approvals`) of the flows that have some, and who is being built (`active`) and the
    works' titles (`titles`) from the flow that knows them."""
    from . import form, needs, reads           # needs imports this module
    given = list(flows() if found is None else found)
    upkeep = [fn for flow in given for fn in getattr(flow, "upkeep", ())]
    finishers = [fn for flow in given if (fn := getattr(flow, "finish_approvals", None)) is not None]
    active = next((fn for flow in given if (fn := getattr(flow, "active", None)) is not None), None)
    titles = next((fn for flow in given if (fn := getattr(flow, "titles", None)) is not None), None)
    settings = next((fn for flow in given if (fn := getattr(flow, "base_settings", None)) is not None), None)

    def finish(ctx: Context) -> None:
        for fn in finishers:
            fn(ctx)

    return trigger.Hooks(sources=given, upkeep=upkeep, env_checks=[reads.guard], around=[form.emulator_for],
                         status_sections=lambda ctx: needs.status_lines(ctx, given),
                         waiting=lambda ctx: needs.for_notify(ctx, given),
                         finish_approvals=finish if finishers else None, active=active, titles=titles,
                         base_settings=settings)
