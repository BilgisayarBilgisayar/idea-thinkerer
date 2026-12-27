"""The flow of a build (SPEC 5.3, 7; G6 brief, step 125): every approved work, what comes next for it and what waits
for the user. For each work it asks `PARTS`, in order: the first that doesn't say None decides. Which works there are and
in what order is `work_runs`'s; whose turn it is, and how many go on at once, is the queue's (`queue.limit_active`,
`_sort_key`), fed here by `active`.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..config import Config
from ..engine import queue
from ..engine.decide import Task
from ..store import apps, files, ideas
from ..store import work as work_store
from . import acceptance, briefs, checks, group_checks, guide, plan, registry, report, steps, work_runs
from .registry import Stage, StageKind, Thing
from .work_runs import Build, Part, Wait

if TYPE_CHECKING:
    from ..context import Context

LINK = "/app/{app}?tab=work#{work}"
STAGES: Mapping[str, StageKind] = {
    "form_unchosen": StageKind("user", "\"{title}\": pick what you get.", LINK),
    "guide_unapproved": StageKind("user", "\"{title}\": the guide book waits for your yes.", LINK),
    "blocked": StageKind("user", "\"{title}\" asks: {question}", LINK),
    "asks": StageKind("user", "The check of {title}'s {what} asks: {question} Advised: {advice}", LINK),
    "failed_twice": StageKind("user", "\"{title}\": {what} failed twice and waits for you.", LINK),
    "alert": StageKind("user", "{title} can't go on: {what}. The log says more.", LINK),
    "to_try": StageKind("user", "\"{title}\" is built: try it. How to open it: {path}", LINK),
    "building": StageKind("app"),
    "queued": StageKind("app"),
    "setting_up": StageKind("app"),
    "done": StageKind("done"),
}
SAME_ID = "another app has a work with the same name"
NO_ITEM = "its item.json can't be read"

# The parts of a build, in its order; each step of G6 writes its own in.
PARTS: list[Part] = [plan.form_part, plan.plan_part, checks.plan_check_part, checks.questions_part,
                     guide.guide_part, steps.begun_part, group_checks.group_part, group_checks.owed_part,
                     briefs.brief_part, acceptance.trial_part, checks.brief_check_part, acceptance.seal_part,
                     steps.step_part, report.report_part]


@dataclass(frozen=True)
class _Build(Thing):
    """A work with what its parts said, so `stage` doesn't ask them again."""
    name: str = "done"
    since: float = 0.0
    values: Mapping[str, str] = field(default_factory=dict)


def _next(ctx: Context, cfg: Config, build: Build) -> Task | Wait | None:
    """What the first part that has something says. One that raises stops only this work."""
    try:
        for part in PARTS:
            if (got := part(ctx, cfg, build.work)) is not None:
                return got
    except Exception as err:
        ctx.log.exception("%s/%s: what its build needs next couldn't be told", build.work.app, build.work.id)
        return Wait("alert", {"what": type(err).__name__})
    return None


def _begun(build: Build) -> bool:
    last = build.work.item.get("last_run")
    return isinstance(last, dict) and bool(last)


def _key(build: Build) -> str:
    return f"{build.work.app}/{build.work.id}"


def _cfg(ctx: Context) -> Config:
    """The settings, for what asks the parts without a pass's own."""
    return ctx.config if isinstance(ctx.config, Config) else Config(ctx.config)


def _state(got: Task | Wait | None) -> str:
    """How a work that has begun holds its slot (E59)."""
    waits = isinstance(got, Wait) and got.stage in STAGES and STAGES[got.stage].waits_for == "user"
    return "waiting" if waits else "building"


def _reports(ctx: Context) -> None:
    """Step 126: the report of each work whose build has nothing else to do. One that raises stops no other."""
    for b in work_runs.builds(ctx):
        if work_runs.finished(b.work):
            continue
        got = _next(ctx, _cfg(ctx), b)
        if isinstance(got, Wait) and got.values.get("report"):
            try:
                report.write(ctx, b)
            except Exception:
                ctx.log.exception("%s/%s: its report couldn't be written", b.work.app, b.work.id)


def _broken(ctx: Context) -> Iterable[tuple[str, str, str]]:
    """(app, work, title) of each approved proposal whose work folder has no `item.json` that can be read."""
    if apps.projects_problem(ctx):
        return
    for p in ideas.load_proposals(ctx):
        if p.app is None or p.status != "APPROVED" or p.kind == ideas.SETUP_KIND:
            continue
        try:
            folder = work_store.work_dir(ctx, p.app, p.stem)
        except files.UnsafePath:
            continue
        if folder.is_dir() and work_store.load_item(folder) is None and not work_runs.unfinished(ctx, p.app, p.stem):
            yield p.app, p.stem, p.title


@dataclass
class Builds:
    name: str = "build"
    stages: Mapping[str, StageKind] = field(default_factory=lambda: STAGES)
    upkeep = (group_checks.upkeep, acceptance.upkeep, steps.upkeep, _reports)
    base_settings = staticmethod(steps.settings)

    def things(self, ctx: Context) -> Iterable[Thing]:
        built, doubled = work_runs.split(ctx)
        said = {_key(b): _next(ctx, _cfg(ctx), b) for b in built if not work_runs.finished(b.work)}
        active = {_key(b): _state(said[_key(b)]) for b in built if _key(b) in said and _begun(b)}
        new = [got for key, got in said.items() if key not in active and isinstance(got, Task)]
        starts = {(t.app, t.work)                                     # the one the queue would start next
                  for t in queue.limit_active(new, active, ctx.config["runs"]["max_active_items"])}
        for b in built:
            w, got = b.work, said.get(_key(b))
            since, asked = w.last_at or b.approved, {}
            if work_runs.finished(w):
                name = "done"
            elif isinstance(got, Wait):
                name, since, asked = got.stage, got.since or since, dict(got.values)
            elif _begun(b):
                name = "building"
            else:
                name = "setting_up" if (w.app, w.id) in starts else "queued"
            yield _Build(_key(b), b.title, w.app, w.id, private=work_runs.private(ctx, w), name=name, since=since,
                         values=asked)
        others = [(b.work.app, b.work.id, b.title, SAME_ID) for b in doubled]
        others += [(app, work, title, NO_ITEM) for app, work, title in _broken(ctx)]
        for app, work, title, why in others:
            ctx.log.warning("%s/%s isn't built: %s", app, work, why)
            bare = work_store.Work(app, work, work_store.work_dir(ctx, app, work), {}, None, "", "claude", 0.0)
            yield _Build(f"{app}/{work}", title, app, work, private=work_runs.private(ctx, bare), name="alert",
                         values={"what": why})

    def stage(self, ctx: Context, thing: Thing) -> Stage:
        if not isinstance(thing, _Build):
            raise ValueError(f"not a build: {thing.key}")
        return registry.make(self, thing, thing.name, since=thing.since, **thing.values)

    def tasks(self, ctx: Context, cfg: Config, now: float) -> list[Task]:
        """The next run of each work that isn't finished, in Q051's order (the queue gives them turns)."""
        said = (_next(ctx, cfg, b) for b in work_runs.builds(ctx) if not work_runs.finished(b.work))
        return [got for got in said if isinstance(got, Task)]

    def active(self, ctx: Context) -> Mapping[str, str]:
        """E59: {"<app>/<work>": "building" or "waiting"} of every work that has begun and isn't finished."""
        return {_key(b): _state(_next(ctx, _cfg(ctx), b)) for b in work_runs.builds(ctx)
                if _begun(b) and not work_runs.finished(b.work)}

    def titles(self, ctx: Context) -> Mapping[str, str]:
        """A work's title by its proposal's name and by its id (`bases.keep_warm`)."""
        return {name: b.title for b in work_runs.builds(ctx) for name in (f"{b.work.id}.md", b.work.id)}


FLOW = Builds()
