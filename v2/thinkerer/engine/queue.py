"""The queue and who does each job (SPEC 5.3, 5.5; G3 brief, step 21). Model: v1's `players.py` (moved here), the order of
`tasks.plan_tasks`, and `idle_runner`'s `task_targets`, `held_by_you`, `assign_players`, `hold_player_tasks` and
`skip_checks`.

`build` is the one queue: the pass and `api.queue` (the "Do it now" buttons) both call it. What a flow gives comes in as
a parameter, a `TaskSource` (flows aren't imported here). Every function that decides takes `now` and its inputs and reads
no clock; the files it reads are `state\\hold.json`, each work's `item.json` and `players.json`, and Gemini's saved quota,
and the only files it writes are a work's `players.json` (`set_idea_choice`) and the `checks` and `owed` of its
`item.json` (`skip_checks`), both through `store.files` under the work's lock.

Who checks (E19): a check is always done by the other family, and never moves to the writer's own family when the checker's
weekly quota is spent: it is owed, and made up for later (RECIPE 7.5). One the app's rules keep from the other family is
skipped, and the record says why. Decision reasons and notes are v1's words.
"""
from __future__ import annotations

import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from .. import config as config_module
from ..config import Config
from ..store import apps, files
from ..store import state as state_store
from ..store import work as work_store
from . import quota, usage
from .decide import Task
from .usage import Reading

if TYPE_CHECKING:
    from ..context import Context

PLAYERS_FILE = "players.json"          # an item's own choices, written by its page
NO_BAND = 13                           # where a task with a bad band sorts: after every real one
TITLE_WIDTH = 60                       # a task's title in a "held" line

# SPEC 5.3's bands, by name. Band 10 is empty: Gemini's lines go to the shelf, not to a proposal (D2).
BANDS: dict[str, int] = {
    "revise": 1, "work_change": 2, "app_change": 3, "app_looks": 3, "requests": 4, "manual": 5, "taste": 6, "learn": 6,
    "wishes": 7, "propose": 7, "audits": 8, "maps": 8, "builds": 9, "audit_verify": 11, "suggest": 12}
FIRST_BAND, LAST_BAND = 1, 12

CHOICES = {
    "claude": "Claude",
    "gemini": "Gemini",
    "low": "Gemini when Claude's quota is low",
    "balanced": "Whichever of Claude and Gemini is further behind its pace",
    "agy_claude": "Claude in Antigravity",
    "agy_claude_low": "Claude in Antigravity when Claude's quota is low",
}
# job -> (what the user sees, the phases it covers, "thinking" (Neon) or "steps" (Hydrogen)). Steps mirror Claude's: the
# hard thinking is done in the plan and the brief, so the code runs on the lighter model, and a step that failed once is
# retried on the strong one (Claude: Sonnet then Opus; Gemini: Hydrogen then Neon). Checks and audits have no job.
JOBS: dict[str, tuple[str, tuple[str, ...], str]] = {
    "plan": ("The plan", ("plan",), "thinking"),
    "brief": ("Briefs for each group of steps", ("brief",), "thinking"),
    "guide": ("The guide book, the looks and the design", ("guide", "looks", "design"), "thinking"),
    "change": ("Answering your changes", ("change",), "thinking"),
    "map": ("Drawing a build's map", ("map",), "thinking"),
    "form": ("What a new app becomes", ("form",), "thinking"),
    "step": ("Build steps and their shared starts", ("step", "trial"), "steps"),
    "report": ("The final report", ("report",), "steps"),
}
PHASE_JOB: dict[str, str] = {phase: job for job, (_, phases, _) in JOBS.items() for phase in phases}
GEMINI_MODELS = {"thinking": "gemini-4-neon", "steps": "gemini-4-hydrogen", "check": "gemini-4-neon"}
# agy's Claude models: the same model family, paid from agy's "Claude and GPT models" quota.
AGY_CLAUDE_MODELS = {"thinking": "claude-opus-5-5", "steps": "claude-sonnet-5-5"}
# agy's models come in these levels; Claude's "max" has no twin, so it gets the highest.
LEVELS = {"low": "low", "medium": "medium", "high": "high", "xhigh": "xhigh", "max": "xhigh"}
AGY_CLAUDE_LEVELS = {"low": "low", "medium": "medium", "high": "high", "xhigh": "high", "max": "high"}
# E39, K004: no job runs on low effort, so the report is medium here (v1 said low).
DEFAULT_GEMINI_EFFORT = {
    "plan": "high", "brief": "high", "guide": "medium", "change": "medium",
    "map": "medium", "form": "medium", "step": "high", "report": "medium",
    "final_check_full": "high", "final_check_light": "medium", "unstuck": "medium", "check": "high",
}
DEFAULT_CHOICE = "low"                 # E39 (RECIPE 14.1): when no level sets a job

NAMES = {"claude": "Claude", **quota.PLAYER_NAMES}
CHECK_PHASES = ("plan_check", "brief_check", "group_check", "fix_check")  # the other family checks
GROUP_CHECKS = ("group_check", "fix_check")       # of a group: the builder is `family`'s, not `written_by`'s
FIX_PHASES = ("group_fix", "safety_fix")          # the family that built the group fixes it
NEVER_CHECKED = "a rule about this app's code keeps the other family out"
FINAL_CHECK = "final_check"
SKIP_WHY = "no other model can check it"
LITTLE_NEW = "and Claude checking Claude finds little new"          # v1's sentence for a check that can't go elsewhere
OWED_WHY = "{}'s week is used up; it is checked as soon as it can"


class TaskSource(Protocol):
    """What a flow gives the queue: its name (for the line saying it couldn't plan) and its tasks."""
    name: str

    def tasks(self, ctx: Context, cfg: Config, now: float) -> list[Task]: ...


@dataclass
class Options:
    """What the command line says about this pass (`--only`, `--target`, `--force`, `--dry-run`, PAUSE)."""
    only: str | None = None
    target: str | None = None
    force: bool = False
    dry_run: bool = False
    paused: bool = False


@dataclass
class Queue:
    tasks: list[Task]             # in order, players assigned, ready for decide
    held: list[str]               # why the others wait, one line each
    skipped: list[Task]           # checks recorded as skipped or owed (the pass plans again once)


def _num(value: Any) -> float | None:
    """`value` when it is a real, finite number (not a bool, text, NaN or infinity), else None (RECIPE 8.1)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


# ---- the order ---------------------------------------------------------------------------------

def _band(task: Task) -> int:
    band = task.band
    if isinstance(band, int) and not isinstance(band, bool) and FIRST_BAND <= band <= LAST_BAND:
        return band
    return NO_BAND


def _sort_key(task: Task) -> tuple[int, int, float]:
    band = _band(task)
    if band == BANDS["builds"]:               # keep-going items first, then the work whose last run is oldest
        return band, 0 if task.keep_going else 1, _num(task.last_at) or 0.0
    if band == BANDS["taste"]:                # taste, then the weekly learning run (SPEC 5.3)
        return band, 1 if task.kind == "learn" else 0, 0.0
    if band == BANDS["propose"]:              # an idea's guesses before a proposal (SPEC 5.3)
        return band, 0 if task.kind == "wishes" else 1, 0.0
    if band == BANDS["audits"]:               # audits, then maps (a map is also band 8)
        return band, 1 if task.kind == "map" else 0, 0.0
    return band, 0, 0.0


def order(tasks: list[Task]) -> list[Task]:
    """The tasks by SPEC 5.3's bands (Q041, Q045, Q046, Q062), each source's own order kept inside a band (a stable
    sort), except builds: keep-going items first, then the oldest last run, so the items take turns. A band that isn't a
    whole number from 1 to 12 sorts last."""
    return sorted(tasks, key=_sort_key)


def task_targets(task: Task) -> set[str]:
    """What --target can name to pick this task: its target (the proposal file, inbox line or project), its app, its work
    and "<app>/<work>"; the empty ones are left out."""
    names = {task.target, task.app or "", task.work or ""}
    if task.app and task.work:
        names.add(f"{task.app}/{task.work}")
    return {n for n in names if n}


def collect(ctx: Context, sources: Sequence[TaskSource], cfg: Config, now: float) -> tuple[list[Task], list[str]]:
    """Every source's tasks. A source that raises (or gives something that isn't a list of tasks) is logged with its
    traceback and gives no tasks this pass; its line goes in the second list. It never stops the pass."""
    tasks: list[Task] = []
    held: list[str] = []
    for source in sources:
        try:
            got = list(source.tasks(ctx, cfg, now))
            if not all(isinstance(t, Task) for t in got):
                raise TypeError("it gave something that is not a task")
        except Exception as err:
            ctx.log.exception("%s couldn't plan its tasks", source.name)
            held.append(f"{source.name}: couldn't plan its tasks ({err})")
            continue
        tasks.extend(got)
    return tasks, held


def held_by_you(ctx: Context, tasks: list[Task]) -> tuple[list[Task], list[str]]:
    """`state\\hold.json` {"<kind>:<target>": "why"}: work held back on purpose (Q029; the user, 2026-12-16: while runs
    test the app, only the tests run). The pattern may use * wildcards; a task with no target is "<kind>:"."""
    hold = state_store.holds(ctx)
    if not hold:
        return list(tasks), []
    keep: list[Task] = []
    held: list[str] = []
    for task in tasks:
        why = state_store.hold_reason(hold, task.kind, sorted(task_targets(task)))
        if why is None:
            keep.append(task)
        else:
            held.append(f"{task.title[:TITLE_WIDTH]}: held, {why}")
    return keep, held


def limit_active(tasks: list[Task], active: Mapping[str, str], max_active: int) -> list[Task]:
    """A waiting app keeps its slot (E59, RECIPE 14.5). `active` maps each started, unfinished work ("<app>/<work>") to
    "building" or "waiting". A build task (kind "execute") of a work that is not in it starts a new item: it stays only
    while fewer than `max_active` items are started and fewer than `max_active - 1` (at least one) are building, so a
    second starts only while the first waits; at most one new item a pass, a keep-going one first. Builds of works that
    are already active always stay, and so does every task that isn't a build of a named work."""
    def key(task: Task) -> str | None:
        return f"{task.app}/{task.work}" if task.kind == "execute" and task.app and task.work else None

    new = [t for t in tasks if (k := key(t)) is not None and k not in active]
    chosen: str | None = None
    building = sum(1 for state in active.values() if state == "building")
    if new and len(active) < max_active and building < max(1, max_active - 1):
        first = next((t for t in new if t.keep_going), new[0])
        chosen = key(first)
    return [t for t in tasks if (k := key(t)) is None or k in active or k == chosen]


# ---- who does a job ----------------------------------------------------------------------------

def job_of(phase: str | None) -> str | None:
    """The job a phase belongs to, or None for work that has none (audits, checks) (G006)."""
    return PHASE_JOB.get(phase) if phase else None


def valid(choice: Any) -> str | None:
    return choice if isinstance(choice, str) and choice in CHOICES else None


def _known(data: Any) -> dict[str, str]:
    """The jobs and valid choices of a table read from a file; anything else gives none (RECIPE 8.1)."""
    if not isinstance(data, Mapping):
        return {}
    return {j: c for j, c in data.items() if isinstance(j, str) and j in JOBS and valid(c)}


def idea_choices(work_dir: Path | None) -> dict[str, str]:
    """An item's own choices (`players.json` in its work folder); {} when missing or broken."""
    return _known(files.read_json(work_dir / PLAYERS_FILE, {})) if work_dir else {}


def _raw_choices(ctx: Context, path: Path) -> dict[str, Any]:
    """The file as a dict. A file that is there but is not a JSON object is set aside, never overwritten."""
    text = files.read_text(path)
    if text is None:
        return {}
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if isinstance(data, dict):
        return data
    files.set_aside(path, ctx.clock)
    return {}


def set_idea_choice(ctx: Context, app: str, work: str, job: str, choice: str | None) -> None:
    """The item page's switch (G047): one job's choice is replaced, the rest of the file stays. None, "" or an invalid
    choice goes back to Settings' choice. ValueError for an unknown job; FileNotFoundError for no such work."""
    if job not in JOBS:
        raise ValueError(f"unknown job {job!r}")
    folder = work_store.work_dir(ctx, app, work)
    if not folder.is_dir():
        raise FileNotFoundError(f"no work item {app}/{work}")
    with ctx.lock(work_store.lock_key(app, work)):
        data = _raw_choices(ctx, folder / PLAYERS_FILE)
        if valid(choice):
            data[job] = choice
        else:
            data.pop(job, None)
        files.write_json(folder / PLAYERS_FILE, data)


def settings_choices(settings: Any) -> dict[str, str]:
    """Settings' choices (G046): `settings.json` "job_players"."""
    return _known(settings.get("job_players")) if isinstance(settings, Mapping) else {}


def config_choices(cfg: Mapping[str, Any]) -> dict[str, str]:
    return _known(cfg.get("players"))


def choice(job: str, cfg: Mapping[str, Any], settings: Any = None, work_dir: Path | None = None) -> tuple[str, str]:
    """(choice, where it came from: "idea", "settings", "config" or "default"). The default is "low" (E39)."""
    for where, found in (("idea", idea_choices(work_dir)), ("settings", settings_choices(settings)),
                         ("config", config_choices(cfg))):
        if job in found:
            return found[job], where
    return DEFAULT_CHOICE, "default"


def _behind(used: float, resets_at: float, limits: Mapping[str, Any], now: float) -> float | None:
    """How many points a week's usage is below its pace line (negative: ahead of it); None once the week has reset."""
    if resets_at <= now:
        return None
    return quota.pace_line(limits, resets_at, now) - used


def balanced_pick(reading: Reading | None, gemini: dict[str, Any] | None, cfg: Config, settings: Any,
                  now: float) -> tuple[str, str]:
    """The job goes to whichever of Claude and Gemini is further below its own pace line, so both weeks end near their
    ceilings together (G004). Gemini only with a reading that shows room (its 5-hour limit not reached); a week of
    Gemini's that hasn't started has all of it left; without Claude's reading, Claude's own gates decide."""
    seven = usage.fresh(reading.seven_day, now) if reading else None
    claude = _behind(seven.util, seven.resets_at, cfg["quota"], now) if seven else None
    if not gemini:
        return "claude", ""
    lim = quota.player_limits(cfg, settings, "gemini", now)
    five = gemini.get("five_hour")
    if isinstance(five, dict) and five.get("started"):
        used, resets_at = _num(five.get("used", 0)), _num(five.get("resets_at"))
        if used is None or resets_at is None:
            return "claude", ""
        if resets_at > now and used >= lim["five_hour_cap"]:
            return "claude", ""
    week = gemini.get("weekly")
    week = week if isinstance(week, dict) else {}
    if week.get("started"):
        used, resets_at = _num(week.get("used", 0)), _num(week.get("resets_at"))
        behind = _behind(used, resets_at, lim, now) if used is not None and resets_at is not None else None
    else:
        behind = float(lim["weekly_ceiling"])
    if behind is None or behind <= 0:
        return "claude", ""
    if claude is None or behind > claude:
        return "gemini", (f"Gemini's week is {behind:.0f} points behind its pace line"
                          + (f", Claude's {claude:.0f}" if claude is not None else ""))
    return "claude", ""


def gemini_allowed(privacy: str, project: Mapping[str, Any] | None) -> bool:
    """Strict privacy keeps a job on Claude, unless projects.toml allows Gemini for the project (X037: exactly true). A
    rule about the app's code (`kept_out`) keeps it on Claude whatever else is set."""
    if kept_out(project):
        return False
    return privacy != "strict" or bool(project and project.get("allow_gemini") is True)


def kept_out(project: Mapping[str, Any] | None) -> bool:
    """`gemini_checks = "never"`: a rule about the app's code keeps the other family out of all of it, building too."""
    return bool(project) and str((project or {}).get("gemini_checks")).strip().casefold() == "never"


def checks_allowed(project: Mapping[str, Any] | None, privacy: str) -> bool:
    """Whether the other family may check a plan, a brief or a finished app (E41). The checks have their own switch: a
    strict app's go to Gemini only with `gemini_checks` exactly true, whatever `allow_gemini` says of building.
    "never" is a rule about the app's code, and holds for any app."""
    if kept_out(project):
        return False
    return privacy != "strict" or bool(project and project.get("gemini_checks") is True)


def pick(job: str | None, cfg: Config, settings: Any, work_dir: Path | None, reading: Reading | None, *,
         privacy: str = "normal", project: Mapping[str, Any] | None = None, now: float,
         gemini: dict[str, Any] | None = None) -> tuple[str, str]:
    """(the player, why) for one job: "claude", "gemini" or "agy_claude". A phase with no job runs on Claude (G008)."""
    if job is None:
        return "claude", ""
    chosen, where = choice(job, cfg, settings, work_dir)
    if chosen == "claude":
        return "claude", ""
    if not gemini_allowed(privacy, project):
        return "claude", NEVER_CHECKED if kept_out(project) else "strict privacy keeps it on Claude"
    if chosen == "balanced":
        return balanced_pick(reading, gemini, cfg, settings, now)
    if chosen == "gemini":
        return "gemini", f"Gemini does {job} ({where}'s choice)"
    if chosen == "agy_claude":
        return "agy_claude", f"Claude in Antigravity does {job} ({where}'s choice)"
    low = quota.claude_low(reading, cfg, now)
    if not low:
        return "claude", ""
    if chosen == "agy_claude_low":
        return "agy_claude", f"Claude in Antigravity does {job}: {low}"
    return "gemini", f"Gemini does {job}: {low}"


def gemini_effort(cfg: Mapping[str, Any], job: str | None, fallback: str | None = None, key: str | None = None) -> str:
    """The effort level of a Gemini job (K004: avoid xhigh so Gemini's week lasts; E39: no job on low). The user's own
    `[gemini_effort]` values stay theirs, a low one too; a value that is not an effort level is ignored."""
    table = dict(DEFAULT_GEMINI_EFFORT)
    own = cfg.get("gemini_effort")
    for name, value in (own.items() if isinstance(own, Mapping) else ()):
        if isinstance(name, str) and config_module.clamp("effort", value) is not None:
            table[name] = value
    if key and key in table:
        return table[key]
    if job and job in table:
        return table[job]
    return fallback if fallback in ("medium", "high") else "medium"


def _models(cfg: Mapping[str, Any]) -> dict[str, str]:
    own = cfg.get("gemini_models")
    return {**GEMINI_MODELS, **({k: v for k, v in own.items() if isinstance(v, str)} if isinstance(own, Mapping) else {})}


def _kind(job: str | None, kind: str | None) -> str:
    return kind or (JOBS[job][2] if job in JOBS else "thinking")


def gemini_model(cfg: Mapping[str, Any], job: str | None, effort: str | None, kind: str | None = None) -> str:
    """agy's Gemini model for a job: Neon for thinking jobs, Hydrogen for steps, at the effort's level (G009)."""
    models = _models(cfg)
    return f"{models.get(_kind(job, kind), models['thinking'])}-{LEVELS.get(effort or 'high', 'high')}"


def agy_model(cfg: Mapping[str, Any], player: str, job: str | None, effort: str | None, kind: str | None = None,
              retry: bool = False) -> str:
    """The agy model for either Gemini or Claude in Antigravity (G010). `retry`: a step that already failed once moves
    up to the strong model, as Claude's steps go from Sonnet to Opus (G011)."""
    if retry and job == "step" and not kind:
        kind = "thinking"
    if player == "agy_claude":
        base = AGY_CLAUDE_MODELS.get(_kind(job, kind), AGY_CLAUDE_MODELS["thinking"])
        return f"{base}-{AGY_CLAUDE_LEVELS.get(effort or 'high', 'high')}"
    return gemini_model(cfg, job, effort, kind=kind)


# ---- tagging the tasks -------------------------------------------------------------------------

def _folder(ctx: Context, task: Task) -> Path | None:
    """The task's work folder, when it names one that is there (an unsafe name is no folder)."""
    if not task.app or not task.work:
        return None
    try:
        folder = work_store.work_dir(ctx, task.app, task.work)
    except files.UnsafePath:
        return None
    return folder if folder.is_dir() else None


def _item(folder: Path | None) -> dict[str, Any]:
    return (work_store.load_item(folder) if folder else None) or {}


def _project(ctx: Context, task: Task) -> dict[str, Any] | None:
    """The task's app's own settings: from projects.toml, or for an app without an entry from its rules.json."""
    return apps.settings_of(ctx, task.app, ctx.projects) if task.app else None


def check_key(phase: str, step: int = 0, again: bool = False) -> str:
    """The key of a check in `item.json`'s `checks` (and of its writer in `written_by`): "plan", "brief-NN",
    "acceptance-NN" (`again`: a brief check of tests taken back), "group-NN", "unread-NN" (`again`: the follow-up on
    what a group check didn't read), "fix-NN" or "final_check" (v1 had no key for the final check)."""
    if phase in ("plan", "plan_check"):
        return "plan"
    if phase == FINAL_CHECK:
        return FINAL_CHECK
    if phase == "group_check":
        return f"{'unread' if again else 'group'}-{step:02d}"
    if phase == "fix_check":
        return f"fix-{step:02d}"
    return f"{'acceptance' if again else 'brief'}-{step:02d}"


def _task_key(task: Task) -> str:
    return check_key(task.phase or "", task.step, bool(task.data.get("reopened") or task.data.get("unread")))


def _builder(item: Mapping[str, Any], task: Task, project: Mapping[str, Any] | None) -> str:
    """The family that built the group that starts at the task's step: Claude where Gemini may not build."""
    family = item.get("family")
    kept = family.get(f"{task.step:02d}") if isinstance(family, dict) else None
    return "gemini" if kept == "gemini" and gemini_allowed(task.privacy, project) else "claude"


def _family_of(name: Any) -> str:
    """"claude" or "gemini": agy's Claude is Claude's family; a name we don't know counts as no record (Claude)."""
    return "gemini" if name == "gemini" else "claude"


def _assign_check(ctx: Context, task: Task, item: dict[str, Any], project: dict[str, Any] | None) -> None:
    """The other family checks a plan, a brief or a built group (G032, E40): Claude's work by Gemini, Gemini's by Claude.
    Never the writer's own family: when Gemini may not read this app, the check is skipped."""
    written = item.get("written_by")
    if task.phase in GROUP_CHECKS:
        writer: Any = _builder(item, task, project)
    else:
        writer = written.get(_task_key(task)) if isinstance(written, dict) else None
    writer_name = writer if isinstance(writer, str) and writer in NAMES else "claude"
    other = "claude" if _family_of(writer_name) == "gemini" else "gemini"
    if other == "gemini" and not checks_allowed(project, task.privacy):
        task.player = "skip"
        task.player_why = (NEVER_CHECKED if kept_out(project)
                           else f"strict privacy keeps Gemini out, {LITTLE_NEW}")
    else:
        task.player = other
        task.player_why = f"{NAMES[other]} checks what {NAMES[writer_name]} wrote"


def _assign_final_check(task: Task, item: dict[str, Any], project: dict[str, Any] | None) -> None:
    """The other side does the final check (G016): Gemini for an app Claude built (or when the builders are unknown),
    Claude in Antigravity for one Gemini helped build. A strict app Gemini may not read is skipped, as its other checks."""
    builders = item.get("builders")
    gemini_helped = isinstance(builders, list) and "gemini" in builders
    other = "agy_claude" if gemini_helped else "gemini"
    task.player, task.player_why = other, ""
    if not checks_allowed(project, task.privacy):
        task.player = "skip"
        task.player_why = (NEVER_CHECKED if kept_out(project) else
                           "strict privacy keeps Gemini out, " + LITTLE_NEW if other == "gemini" else
                           "strict privacy keeps Claude in Antigravity out, and Gemini checking Gemini finds little new")


def assign_players(ctx: Context, tasks: list[Task], cfg: Config, reading: Reading | None, now: float,
                   gemini_read: Callable[[], str | None]) -> None:
    """Tag each build task with who will run it: "claude", "gemini", "agy_claude" or, for a check no other family can do,
    "skip" (G014, G016, G032). Gemini's quota is read only when a job is "balanced", and once (G004)."""
    gemini: dict[str, Any] | None = None
    asked = False
    for task in tasks:
        if task.kind != "execute":
            continue
        folder = _folder(ctx, task)
        if task.phase == FINAL_CHECK:
            _assign_final_check(task, _item(folder), _project(ctx, task))
            continue
        if task.phase in CHECK_PHASES:
            _assign_check(ctx, task, _item(folder), _project(ctx, task))
            continue
        if task.phase in FIX_PHASES:
            task.player = _builder(_item(folder), task, _project(ctx, task))
            task.player_why = f"{NAMES[task.player]} built the group"
            continue
        job = job_of(task.phase)
        if not job:
            continue
        if task.data.get("claude_only"):          # the form run of a private work, which gets the user's profile
            task.player_why = "strict privacy keeps it on Claude"
            continue
        if not asked and choice(job, cfg, ctx.settings, folder)[0] == "balanced":
            asked = True
            gemini = quota.fresh_quota(ctx.state, now, gemini_read)
        task.player, task.player_why = pick(job, cfg, ctx.settings, folder, reading, privacy=task.privacy,
                                            project=_project(ctx, task), now=now, gemini=gemini)
        if task.phase == "step" and folder:          # a trial is picked like a step, and pins no family
            _keep_family(task, folder, _project(ctx, task))


def _keep_family(task: Task, folder: Path, project: Mapping[str, Any] | None) -> None:
    """E40: one family builds a group. A step of a group that has one (`item.json`'s `family`, by the brief's first
    step) goes to it, and waits for its limits as any other. A rule wins: an app the other family may no longer see is
    Claude's."""
    first = work_store.brief_first(work_store.briefs_written(folder).get(task.step, ""))
    table = _item(folder).get("family")
    kept = table.get(f"{first:02d}") if isinstance(table, dict) else None
    if kept == "gemini" and not gemini_allowed(task.privacy, project):
        why = NEVER_CHECKED if kept_out(project) else "strict privacy keeps it on Claude"
        task.player, task.player_why = "claude", f"Claude takes the group over: {why}"
    elif kept in ("claude", "gemini") and _family_of(task.player) != kept:
        task.player = kept
        task.player_why = f"the group stays with {NAMES[kept]}: it began there"


def hold_player_tasks(ctx: Context, tasks: list[Task], cfg: Config, now: float, force: bool,
                      gemini_read: Callable[[], str | None],
                      reading: Reading | None = None) -> tuple[list[Task], list[str]]:
    """The tasks that may go on, and why the rest wait: a job of another player waits while its quota is over the limits
    the user set for it (Q039, G015), as Claude's runs do for Claude's. agy is asked only when such a job is in the list.

    A check goes round a spent week and never moves to the writer's own family (G017, G034, E19): it is "owe", made up
    for later (RECIPE 7.5), and the build goes on. That is Gemini's check, its final check too, and Claude's while
    `reading` says its week is at the ceiling. A Gemini-built app's final check moves from Claude in Antigravity to Claude,
    which is still the other family. A 5-hour limit is waited out."""
    keep: list[Task] = []
    held: list[str] = []
    gemini: dict[str, Any] | None = None
    asked = False
    week = usage.fresh(reading.seven_day, now) if reading else None
    for task in tasks:
        player = task.player
        if player == "claude" and task.phase in CHECK_PHASES and week and week.util >= cfg["quota"]["weekly_ceiling"]:
            task.player, task.player_why = "owe", OWED_WHY.format("Claude")
            keep.append(task)
            continue
        if player not in quota.PLAYER_NAMES:
            keep.append(task)
            continue
        if not asked:
            asked = True
            gemini = quota.fresh_quota(ctx.state, now, gemini_read) or {}
        why = quota.quota_gate(quota.group_of(gemini, player), quota.player_limits(cfg, ctx.settings, player, now), now,
                               NAMES[player], force)
        spent_week = why is not None and "weekly usage" in why
        if why and spent_week and (task.phase in CHECK_PHASES or (task.phase == FINAL_CHECK and player == "gemini")):
            task.player, task.player_why = "owe", OWED_WHY.format(NAMES[player])
            keep.append(task)
        elif why and spent_week and task.phase == FINAL_CHECK:
            task.player, task.player_why = "claude", f"{why}, so Claude does the final check"
            keep.append(task)
        elif why:
            held.append(f"{task.title[:TITLE_WIDTH]}: waits, {why}")
        else:
            keep.append(task)
    return keep, held


def skip_note(task: Task) -> str:
    said = "owed" if task.player == "owe" else "skipped"
    return f"{task.title[:TITLE_WIDTH]}: check {said}, {task.player_why or SKIP_WHY}"


def _record_skip(ctx: Context, task: Task) -> None:
    """item.json "checks"[key] = {at, by: "skipped" or "owed", run: why} (v1's `lab.record_checked`), under the work's
    lock. An owed one has one row in "owed" too; a skipped one none."""
    if not task.app or not task.work:
        return
    folder = work_store.work_dir(ctx, task.app, task.work)
    with ctx.lock(work_store.lock_key(task.app, task.work)):
        item = work_store.load_item(folder)
        if item is None:
            raise FileNotFoundError(f"no work item {task.app}/{task.work}")
        checks = item.get("checks")
        checks = dict(checks) if isinstance(checks, dict) else {}
        key = _task_key(task)
        why, at = task.player_why or SKIP_WHY, ctx.clock()
        owe = task.player == "owe"
        checks[key] = {"at": at, "by": "owed" if owe else "skipped", "run": why}
        item["checks"] = checks
        listed = item.get("owed")
        owed = [row for row in listed if isinstance(row, dict) and row.get("key") != key] \
            if isinstance(listed, list) else []
        if owe:
            owed.append({"key": key, "at": at, "why": why})
        if owed:
            item["owed"] = owed
        else:
            item.pop("owed", None)
        work_store.save_item(folder, item)


def skip_checks(ctx: Context, tasks: list[Task], dry_run: bool) -> tuple[list[Task], list[Task]]:
    """The checks no other family can do now (assign_players or hold_player_tasks made them "skip" or "owe") are recorded
    as skipped or owed, so the build goes on from the plan or brief as written. Returns (the other tasks, those). A record that
    can't be written is logged and the check is planned again next pass (silent question 11); nothing is recorded in a
    dry run."""
    keep: list[Task] = []
    skipped: list[Task] = []
    for task in tasks:
        if task.player not in ("skip", "owe"):
            keep.append(task)
            continue
        skipped.append(task)
        if dry_run:
            continue
        try:
            _record_skip(ctx, task)
        except (OSError, ValueError, files.Locked) as err:       # UnsafePath is a ValueError; FileNotFoundError an OSError
            ctx.log.warning("couldn't record that %r was skipped (%s: %s)", task.title, type(err).__name__, err)
    return keep, skipped


# ---- the queue ---------------------------------------------------------------------------------

def build(ctx: Context, sources: Sequence[TaskSource], opts: Options, *, cfg: Config, reading: Reading | None,
          now: float, gemini_read: Callable[[], str | None], active: Mapping[str, str] | None = None) -> Queue:
    """The one queue the pass and `api.queue` both call (SPEC 5.3). In order: every source's tasks, the bands, `--only`
    (by kind), `--target` (a task named by hand is never held by hold.json) or else the holds, the work a reply keeps
    for the next pass (E65: named by hand too), the slots (E59), the players, the other players' quota holds (not while paused), and the skipped checks.

    The slots come after the filters (G3 check M1; the brief listed them before): the pass's one new item is chosen among
    the builds that may run, so "Do it now" on a second new build runs that build, and a held new build doesn't keep the
    next one from starting."""
    tasks, held = collect(ctx, sources, cfg, now)
    tasks = order(tasks)
    if opts.only:
        tasks = [t for t in tasks if t.kind == opts.only]
    if opts.target:
        tasks = [t for t in tasks if opts.target in task_targets(t)]
    else:
        tasks, lines = held_by_you(ctx, tasks)
        held += lines
    from . import lanes                 # lanes imports this module
    tasks, lines = lanes.leave_for_next(ctx, tasks, now)     # before the slots: a guarded build takes none (G3 M1)
    held += lines
    tasks = limit_active(tasks, active or {}, cfg["runs"]["max_active_items"])
    assign_players(ctx, tasks, cfg, reading, now, gemini_read)
    if not opts.paused:
        tasks, lines = hold_player_tasks(ctx, tasks, cfg, now, opts.force, gemini_read, reading)
        held += lines
    tasks, skipped = skip_checks(ctx, tasks, opts.dry_run)
    held += [skip_note(t) for t in skipped]
    return Queue(tasks, held, skipped)
