"""The pass, first part: lock, lost runs, upkeep, the queue, the gates and the probe (SPEC 5.1; G3 brief, step 27).
Model: v1's `idle_runner.trigger` up to the run, `acquire_lock`, `recover_lost_run`, `prune_logs`, `log_decision`.

`run` is the pass: one function that calls one function per part (`load_config`, `recover_lost_runs`, `prune_logs`,
`plan`, `log_decision`, ...). What the flows give it comes in as `Hooks`, and everything that touches the PC comes in
as `World`; the tests replace each. The words of every decision, log line and note are v1's, since the shadow
comparison of SPEC 10 reads them; the new sentences are the environment check's (RECIPE 4.4).

Part 2 (step 28) is the run itself (`run_task`), the warm pings, STATUS.md, the chained pass and `main`: the command
line's pass, with its crash notice. The pass uses `ctx.clock()`; a file's time is a real time (`# real time:` says so
where it is read), and so is the life of a running process.
"""
from __future__ import annotations

import argparse
import contextlib
import functools
import math
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .. import config as config_module
from ..config import Config
from ..store import files, ideas, journal, runs, state
from ..store import work as work_store
from ..store.runs import LATEST, RunRecord
from ..store.work import Work
from . import activity, agy, bases, calibrate, claude, decide, phases, queue, quota, status, usage, wsl
from . import lanes as reply_lanes
from . import notify as notices
from .decide import Decision, Snapshot, Task
from .phases import Phase, Registry, RunResult, RunSpec
from .queue import Queue, TaskSource
from .usage import Reading

if TYPE_CHECKING:
    from ..context import Context

DAY = 24 * 3600
LOCKED = "another idle run is in progress"                          # v1's
OFFLINE = "no internet connection: idle runs wait until it's back"  # v1's
NO_CLAUDE_EXE = "No claude.exe found under .vscode\\extensions"     # the environment check's sentences are new (call 12)
NO_AGY = "agy isn't installed"
NO_UBUNTU_AGY = "agy isn't installed in Ubuntu"                     # G3 check S4: new, as the others
ENV_CHECKS = "env_checks.json"
ENV_LOCK = "env-checks"
CHECK_UBUNTU, CHECK_CLAUDE, CHECK_AGY = "ubuntu", "claude.exe", "agy"     # the checks' names in env_checks.json
CHECK_UBUNTU_AGY = "ubuntu agy"
ALERT_AFTER = DAY                  # a problem seen this long goes to Needs you, once
AGY_PLAYERS = ("gemini", "agy_claude")
LOG_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
FLOW_CHECK = "flow check"            # the start of the names of the flows' own checks there
MOST_REFUSED = 50                    # tasks one pass passes over because a flow check refused them
MOST_NOTED = 200                     # problems remembered there; the newest stay
LOST_KINDS = ("base", "warm")      # runs that write nothing in a work folder


@dataclass
class Hooks:
    """What the flows give the pass (G4 on); the tests give fakes."""
    sources: Sequence[TaskSource] = ()
    registry: Registry = field(default_factory=lambda: phases.REGISTRY)
    upkeep: Sequence[Callable[[Context], None]] = ()                        # Z14
    finish_approvals: Callable[[Context], None] | None = None               # SPEC 3.3
    active: Callable[[Context], Mapping[str, str]] | None = None            # E59
    env_checks: Sequence[Callable[[Context, RunSpec], str | None]] = ()     # E48: the emulator, a package host
    # What is set up around each run and taken down after it, in order and in reverse; CantStart on the way in: no run
    around: Sequence[Callable[[Context, RunSpec], contextlib.AbstractContextManager[object]]] = ()
    status_sections: Callable[[Context], list[str]] | None = None
    # What `bases.keep_warm` needs from the flows (step 28): a work's title by its proposal name, id or app; and whether a
    # step of the work would run in Ubuntu with commands now, with its network and its deny rules (R050).
    titles: Callable[[Context], Mapping[str, str]] | None = None
    base_settings: Callable[[Context, Work], tuple[bool, dict[str, Any], list[str]]] | None = None
    waiting: Callable[[Context], Sequence[notices.Waiting]] | None = None   # E32: what a notification is shown for


def _spawn(ctx: Context) -> None:
    """The default of `World.spawn`: the next pass of a keep-going build, started detached (Z15)."""
    spawn_pass(ctx)


def _start_reply(ctx: Context, target: str) -> None:
    """The default of `World.start_reply`: a held reply's pass, started detached."""
    from . import api                   # api imports this module
    api.start_reply(ctx, target)


@dataclass
class World:
    """The outside world; the tests replace each of these."""
    online: Callable[[], bool] = activity.online
    last_activity: Callable[[Context], float | None] = activity.last_activity
    probe: Callable[[Context], tuple[Reading | None, str]] = claude.probe
    claude_run: Callable[..., RunResult] = claude.run
    agy_run: Callable[..., RunResult] = agy.run
    gemini_read: Callable[[], str | None] = agy.usage_text
    ubuntu: Callable[[Context, float], dict[str, Any]] = wsl.status
    find_claude: Callable[[], Path | None] = activity.find_claude
    heartbeat_problem: Callable[[Context], str | None] = activity.heartbeat_problem      # Z18: for STATUS.md
    find_agy: Callable[[], str | None] = agy.find_agy
    ubuntu_cached: Callable[[Context], dict[str, Any]] = wsl.cached         # the last check, for STATUS.md: never starts Ubuntu
    spawn: Callable[[Context], None] = _spawn                               # Z15
    start_reply: Callable[[Context, str], None] = _start_reply              # SPEC 5.6: a reply a gate held
    notify: notices.Sender = notices.toast                                  # SPEC 5.9


@dataclass
class Pass:
    """What one pass carries from part to part."""
    ctx: Context
    args: argparse.Namespace
    hooks: Hooks
    world: World
    locked: bool                            # a dry run: another pass holds the lock
    cfg: Config
    paused: bool = False
    reading: Reading | None = None
    decision: Decision | None = None
    problems: list[str] = field(default_factory=list)
    probed: bool = False
    replanned: bool = False
    runs_done: int = 0
    last_ok: bool = False
    last_keep_going: bool = False
    offline: bool = False
    refused: dict[tuple[Any, ...], str] = field(default_factory=dict)      # the tasks a flow check refused, and their waits


def say(text: str) -> None:
    print(text)                             # a no-op under pythonw.exe


def _flag(args: argparse.Namespace, name: str) -> bool:
    return bool(getattr(args, name, False))


def _opt(args: argparse.Namespace, name: str) -> str | None:
    value = getattr(args, name, None)
    return value if isinstance(value, str) else None


def _time(value: Any) -> float | None:
    """`value` when it is a finite time in (0, LATEST], not a bool (RECIPE 8.1), else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) and 0 < number <= LATEST else None


def is_paused(ctx: Context) -> bool:
    return (ctx.data / "PAUSE").exists()


def _stamp(now: float, fmt: str = "%Y-%m-%d %H:%M") -> str:
    try:
        return time.strftime(fmt, time.localtime(now))
    except (OverflowError, OSError, ValueError):
        return time.strftime(fmt, time.localtime(0))


# ---- the config of a pass (Z13) ------------------------------------------------------------------------

def load_config(ctx: Context, now: float) -> Config:
    """Z13: the config file, with the user's settings applied for `now` (day or night, Right now). `ctx.settings` is
    read again too, so the queue and the gates see a change made on the page between two runs of one pass, and
    `ctx.config` becomes the file as read now (without the settings), so what reads it (the run's spec, the probe,
    Ubuntu) agrees with the config the gates use (G3 check S3)."""
    settings = state.settings(ctx)
    ctx.settings = settings
    raw = config_module.load(ctx.data, ctx.code)
    ctx.config = raw
    return quota.apply_settings(raw, settings, now)


# ---- the decisions log ---------------------------------------------------------------------------------

def log_decision(ctx: Context, d: Decision, now: float) -> None:
    """One line of `logs\\<date>\\decisions.log`, in v1's format (the shadow compares it, SPEC 10). A log that can't be
    written is a warning, never the end of the pass."""
    extra = f" [bypassed: {', '.join(d.bypassed)}]" if d.bypassed else ""
    line = f"{_stamp(now, '%H:%M:%S')} {d.action}: {'; '.join(d.reasons)}{extra}"
    try:
        files.append_line(ctx.logs / _stamp(now, "%Y-%m-%d") / "decisions.log", re.sub(r"[\r\n]+", " ", line))
    except OSError as err:
        ctx.log.warning("could not write the decisions log (%s)", type(err).__name__)


# ---- lost runs (S030, Z22) -----------------------------------------------------------------------------

def _alive(current: Mapping[str, Any]) -> bool:
    pid = current.get("pid")
    return isinstance(pid, int) and not isinstance(pid, bool) and files.pid_alive(pid)


def _ended(current: Mapping[str, Any], now: float) -> float:
    """When the lost run's life ended as far as can be told: its log's last write, else its start, else now."""
    log = current.get("log")
    if isinstance(log, str) and log:
        try:
            ended = _time(Path(log).stat().st_mtime)    # real time: a file time, only recorded
        except OSError:
            ended = None
        if ended is not None:
            return ended
    return _time(current.get("started")) or now


def _guard(ctx: Context, what: str, action: Callable[[], None]) -> bool:
    """Do one small piece of recovery; a failure is logged and the next piece still runs. Under the journal's lock: what
    is written here must not look like a part of an action that is just ending, which Take it back would take away."""
    try:
        with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
            action()
    except (OSError, ValueError, files.Locked) as err:      # UnsafePath is a ValueError
        ctx.log.warning("lost run: %s failed (%s: %s)", what, type(err).__name__, err)
        return False
    return True


def _settle_work(ctx: Context, current: Mapping[str, Any], record: RunRecord, now: float) -> None:
    """A lost run on a work item: its note, its half-written brief and its `last_run` (v1's words). Not for a base or a
    warm ping, which write nothing; not a try."""
    if any(v in LOST_KINDS for v in (current.get("kind"), current.get("phase"), record.cost_key)):
        return
    if not record.app or not record.work:
        return
    try:
        folder = work_store.work_dir(ctx, record.app, record.work)
    except files.UnsafePath:
        return
    if not (folder / work_store.ITEM).exists():
        return
    phase = current.get("phase")
    phase = phase if isinstance(phase, str) and phase else "a run"
    step = current.get("step")
    brief_name = current.get("brief")

    def brief() -> None:
        with ctx.lock(work_store.lock_key(record.app or "", record.work or "")):
            path = files.safe(folder / "steps", str(brief_name))
            work_store.settle_brief(path, work_store.draft_path(path), False, path.exists() and path.stat().st_size > 0)

    def note() -> None:
        with ctx.lock(work_store.lock_key(record.app or "", record.work or "")):
            work_store.append_note(folder / work_store.PROGRESS,
                                   f"{_stamp(now)}: run {record.id} stopped unexpectedly during {phase} (the PC shut "
                                   "down or lost power, or the runner crashed). Check the files before continuing.")

    def last_run() -> None:
        work_store.update_item(ctx, record.app or "", record.work or "", {"last_run": {
            "id": record.id, "phase": phase, "step": step if isinstance(step, int) and not isinstance(step, bool) else 0,
            "stop": runs.LOST, "ok": False, "at": now}})

    if phase == "brief" and isinstance(brief_name, str) and brief_name:
        _guard(ctx, "its half-written brief", brief)
    _guard(ctx, "its note", note)
    _guard(ctx, "its last run", last_run)


def recover_lost_runs(ctx: Context, now: float, *, lanes: Sequence[str] = runs.LANES) -> list[RunRecord]:
    """S030, Z22: a lane's current file whose `pid` is dead (or that can't be read) is a run lost to a shutdown, a
    power cut, a crash or Order 66. It is recorded in `runs.json` as lost, the file is removed, and a work item gets its
    note and its `last_run`. Not a try. A live `pid` is left alone, so a running reply is never touched. The second call
    finds no file. The work is settled with the record, even when the file can't be removed (G3 check S6): the next
    pass finds the record and does neither again. `lanes`: a reply recovers only its own."""
    found: list[RunRecord] = []
    for lane in lanes:
        path = runs.current_path(ctx, lane)
        if not path.exists():
            continue
        current = runs.read_current(ctx, lane)
        if current is not None and _alive(current):
            continue
        data: dict[str, Any] = dict(current) if current is not None else {}
        data.setdefault("lane", lane)
        record = runs.lost_record(data, _ended(data, now))
        recorded = any(r.get("id") == record.id and r.get("lane") == record.lane and r.get("stop") == runs.LOST
                       for r in runs.load(ctx))             # a pass that failed to remove the file records it once
        if not recorded:
            runs.append(ctx, record)
            _settle_work(ctx, data, record, now)
            found.append(record)
        _guard(ctx, "removing its file", functools.partial(files.unlink, path))
    return found


# ---- pruning the logs (S026) ---------------------------------------------------------------------------

def _is_link(path: Path) -> bool:
    return path.is_symlink() or os.path.isjunction(path)


def prune_logs(ctx: Context, keep_days: float, now: float) -> int:
    """S026: delete the `logs\\<date>\\` folders older than `keep_days` whole days (the folder's date is compared with the
    date `keep_days` before `now`: one a day older goes, one exactly that old stays). A folder that isn't named by a real
    date, and a link, stays. The number of folders deleted."""
    if isinstance(keep_days, bool) or not isinstance(keep_days, (int, float)) or not math.isfinite(keep_days) \
            or keep_days < 0:
        return 0
    try:
        cutoff = time.strftime("%Y-%m-%d", time.localtime(now - keep_days * DAY))
        names = sorted(p for p in ctx.logs.iterdir())
    except (OverflowError, OSError, ValueError):
        return 0
    deleted = 0
    for folder in names:
        if not LOG_DAY.fullmatch(folder.name) or folder.name >= cutoff:
            continue
        try:
            time.strptime(folder.name, "%Y-%m-%d")
            if _is_link(folder) or not folder.is_dir():
                continue
        except (ValueError, OSError):
            continue
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            deleted += 1
    return deleted


# ---- the environment (E48) -----------------------------------------------------------------------------

def _environment(ctx: Context, spec: RunSpec, player: str, hooks: Hooks,
                 world: World, now: float) -> Iterator[tuple[str, str | None]]:
    """Each check that applies to this run, in order, as (its name, its problem or None); a check runs only when the one
    before it was asked for the next. Ubuntu (a run in Ubuntu) and, for an agy run there, Ubuntu's own agy (the check's
    `agy` path: it starts that one, never agy.exe, G3 check S4); `claude.exe` (a Claude run on Windows); agy (an agy run
    on Windows); then each of `hooks.env_checks`, named by its place in the list."""
    if spec.ubuntu:
        found = world.ubuntu(ctx, now)
        why = found.get("why")
        yield CHECK_UBUNTU, (None if found.get("ready") is True else
                             "Ubuntu isn't ready" + (f": {why}" if isinstance(why, str) and why else ""))
        if player in AGY_PLAYERS:
            program = found.get("agy")
            yield CHECK_UBUNTU_AGY, None if isinstance(program, str) and program.startswith("/") else NO_UBUNTU_AGY
    elif player == "claude":
        yield CHECK_CLAUDE, NO_CLAUDE_EXE if world.find_claude() is None else None
    elif player in AGY_PLAYERS:
        yield CHECK_AGY, NO_AGY if world.find_agy() is None else None
    yield from flow_checks(ctx, spec, hooks)


def flow_checks(ctx: Context, spec: RunSpec, hooks: Hooks) -> Iterator[tuple[str, str | None]]:
    """The flows' own checks of a run (`hooks.env_checks`), as `_environment` gives them. A reply asks these too."""
    for n, check in enumerate(hooks.env_checks, 1):
        try:
            problem = check(ctx, spec)
        except Exception as err:
            ctx.log.exception("an environment check failed")
            problem = f"an environment check failed ({type(err).__name__})"
        yield f"{FLOW_CHECK} {n}", problem or None


def last_look(ctx: Context, spec: RunSpec, hooks: Hooks) -> Callable[[], str | None]:
    """The flows' checks of `spec`, to ask once more when its run is about to get its prompt (`claude.run`'s `still`):
    the first problem, or None."""
    return lambda: next((problem for _name, problem in flow_checks(ctx, spec, hooks) if problem), None)


def check_environment(ctx: Context, spec: RunSpec, player: str, hooks: Hooks, world: World, now: float) -> str | None:
    """E48: the first problem that would make this run fail before it begins, or None. In order: Ubuntu not ready (a run
    in Ubuntu), no agy in Ubuntu (an agy run there), no `claude.exe` (a Claude run on Windows), no agy (an agy run on
    Windows), then each of
    `hooks.env_checks` (the emulator, a package host). A problem means the run doesn't start and isn't a try. A check
    that raises is a problem too, named by its error type."""
    return next((problem for _name, problem in _environment(ctx, spec, player, hooks, world, now) if problem), None)


def _env_entries(ctx: Context) -> dict[str, dict[str, Any]]:
    """`state\\env_checks.json` as {problem: {"first", "alerted"[, "check"]}}; the same problem found by a second check has
    its own entry, named with that check, whose `problem` is the text. A cache (call 2): a file that is broken, or an entry
    whose `first` isn't a finite time (not a bool), reads as nothing."""
    value = files.read_json(ctx.state / ENV_CHECKS, {})
    if not isinstance(value, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for problem, entry in value.items():
        first = _time(entry.get("first")) if isinstance(entry, dict) else None
        if isinstance(problem, str) and first is not None:
            out[problem] = {"first": first, "alerted": entry.get("alerted") is True}
            for key in ("check", "problem"):
                if isinstance(entry.get(key), str):
                    out[problem][key] = entry[key]
    return out


def note_environment(ctx: Context, problem: str | None, now: float, *, check: str | None = None,
                     passed: Collection[str] | None = None) -> None:
    """E48: remember when each problem was first seen. Seen for 24 hours (`now - first >= 86400`) it goes to Needs you
    once (`"<problem> (for a day now)"`; `alerted` keeps later passes from adding it again). Each problem keeps its own
    day (G3 check M4): `check` names the check that found `problem` (its other, older problem is dropped), and `passed`
    the checks that ran and passed, whose problems are cleared; the checks that didn't run for this run leave theirs.
    Two checks (two tasks) with the same problem each keep their own day, and its text goes to Needs you once. No problem
    and no `passed` clears the file. A write that fails is a warning."""
    path = ctx.state / ENV_CHECKS
    try:
        with ctx.lock(ENV_LOCK):
            if problem is None and passed is None:
                files.unlink(path)
                return
            gone = set(passed or ())
            kept = {key: e for key, e in _env_entries(ctx).items() if e.get("check") not in gone
                    and not (check is not None and e.get("check") == check and e.get("problem", key) != problem)}
            if problem is not None:
                same = {key: e for key, e in kept.items() if e.get("problem", key) == problem}
                name = next((key for key, e in same.items() if check is None or e.get("check") in (check, None)),
                            f"{problem} [{check}]" if problem in kept else problem)
                entry = kept.get(name)
                if entry is None or entry["first"] > now:       # new, or seen "in the future": the clock moved
                    entry = {"first": now, "alerted": False}
                if check is not None:
                    entry["check"] = check
                if name != problem:
                    entry["problem"] = problem
                if not entry["alerted"] and now - entry["first"] >= ALERT_AFTER:
                    if not any(e["alerted"] for e in same.values()):
                        state.add_alert(ctx, f"{problem} (for a day now)", now)
                    entry["alerted"] = True
                kept[name] = entry
            if kept:
                files.write_json(path, dict(sorted(kept.items(), key=lambda item: item[1]["first"])[-MOST_NOTED:]))
            else:
                files.unlink(path)
    except (OSError, files.Locked) as err:
        ctx.log.warning("could not keep the environment check (%s)", type(err).__name__)


def environment_wait(ctx: Context, d: Decision, spec: RunSpec, hooks: Hooks, world: World, now: float) -> Decision | None:
    """E48: the check before a run (step 28's `run_task` calls it once the run's spec is made). Notes the result (the
    problem found, and the checks that passed before it), and when there is a problem returns the decision that replaces
    the run: a skip with the reasons so far and `"<task title>: waits, <problem>"`, already logged and saved as the last
    decision. None when the run may start. What a flow check says is about this task alone (`one_task`), and is remembered
    under the task's own name: the same check passing for another task doesn't clear it. An `EveryRun` of its is about them
    all: it ends the pass, and is cleared by any task the check gets further with."""
    task = d.task
    problem: str | None = None
    failed: str | None = None
    one_task = False
    passed: list[str] = []
    for name, found in _environment(ctx, spec, task.player if task else "claude", hooks, world, now):
        if name.startswith(FLOW_CHECK) and task is not None and not isinstance(found, phases.EveryRun):
            passed.append(name)
            one_task = True
            name = f"{name}: {task.kind} {task.app or ''}/{task.work or task.target}"
        else:
            one_task = False
        if found:
            problem, failed = str(found), name
            break
        passed.append(name)
    note_environment(ctx, problem, now, check=failed, passed=passed)
    if problem is None:
        return None
    title = task.title if task else str(spec.meta.get("title") or spec.kind)
    return _waits(ctx, d, title, problem, one_task, now)


def _waits(ctx: Context, d: Decision, title: str, problem: str, one_task: bool, now: float) -> Decision:
    """The decision that replaces a run which can't start, logged and saved as the last one."""
    waiting = Decision("skip", [*d.reasons, f"{title[:queue.TITLE_WIDTH]}: waits, {problem}"], bypassed=list(d.bypassed),
                       one_task=one_task)
    log_decision(ctx, waiting, now)
    state.save_decision(ctx, decide.to_dict(waiting))
    return waiting


class _Around(phases.CantStart):
    """A CantStart from `Hooks.around`, so its problem is noted apart from one of a phase's setup."""


@contextlib.contextmanager
def _around(ctx: Context, spec: RunSpec, hooks: Hooks, now: float) -> Iterator[None]:
    """`hooks.around`, set up around one run in order and taken down in reverse, also when the run raises; what taking
    down raises is logged and never changes the run's result. A run that starts clears the last "can't start"."""
    entered: list[contextlib.AbstractContextManager[object]] = []
    try:
        for make in hooks.around:
            try:
                one = make(ctx, spec)
                one.__enter__()
            except phases.CantStart as err:
                raise _Around(str(err)) from err
            entered.append(one)
        note_environment(ctx, None, now, passed=("setup", "around"))
        yield
    finally:
        for one in reversed(entered):
            try:
                one.__exit__(None, None, None)
            except Exception:
                ctx.log.exception("taking down what was set up around a run failed")


# ---- the queue -----------------------------------------------------------------------------------------

def plan(ctx: Context, args: argparse.Namespace, hooks: Hooks, world: World, cfg: Config, reading: Reading | None,
         now: float) -> Queue:
    """The queue, as `api.queue` gets it: every source's tasks in SPEC 5.3's order, the slots, `--only`, `--target`, the
    holds, the players and the skipped checks (`queue.build`). PAUSE is read now, so a pause between two runs counts."""
    opts = queue.Options(only=_opt(args, "only"), target=_opt(args, "target"), force=_flag(args, "force"),
                         dry_run=_flag(args, "dry_run"), paused=is_paused(ctx))
    active: Mapping[str, str] | None = None
    if hooks.active is not None:
        try:
            active = hooks.active(ctx)
        except Exception:
            ctx.log.exception("the flows couldn't say which works are active")
    return queue.build(ctx, hooks.sources, opts, cfg=cfg, reading=reading, now=now, gemini_read=world.gemini_read,
                       active=active)


# ---- one run (SPEC 5.4) --------------------------------------------------------------------------------

STEP_PHASE = "step"                 # the phase whose first try starts as a copy of a shared start (R039)
REPLY_WIDTH = 500                   # characters of a run's reply and stderr a record keeps (v1)
CRASH_NAME = "trigger-crash"


def ubuntu_wanted(cfg: Mapping[str, Any], args: argparse.Namespace) -> bool:
    """Z09: build steps run in Ubuntu's sandbox when `[ubuntu] build_steps` is on, or for a manual `--force --ubuntu` run."""
    table = cfg.get("ubuntu")
    on = isinstance(table, Mapping) and table.get("build_steps") is True
    return on or (_flag(args, "force") and _flag(args, "ubuntu"))


def _model_and_effort(task: Task, phase: Phase, cfg: Config, args: argparse.Namespace,
                      tries: int) -> tuple[str | None, str | None]:
    """The model and effort given to `phases.build_spec` in place of its own, v1's rules for each player. A brief's task
    names its group's effort (`task.data["effort"]`), taken when `--effort` isn't given: "low" counts as medium (E39), and
    only Claude has xhigh and max (v1).
    Claude: `--model` and `--effort`, and medium for a stuck-step review; otherwise the phase's own (None). agy: Gemini's
    effort table (`queue.gemini_effort`, keyed "unstuck" or "check" for those phases, or by `task.data["effort_key"]`),
    and the agy model of the job (a step that already failed moves up to the strong one)."""
    given_model, given_effort = _opt(args, "model"), _opt(args, "effort")
    group = task.data.get("effort")
    if not given_effort and group in config_module.EFFORTS:
        given_effort = "medium" if group == "low" else group
        if task.player != "claude" and given_effort in ("xhigh", "max"):
            given_effort = "high"
    base = phases.effort_for(cfg, phase.role)
    unstuck = phase.checks == "unstuck"
    if task.player == "gemini":
        raw = task.data.get("effort_key")
        key = raw if isinstance(raw, str) else "unstuck" if unstuck else "check" if phase.checks in ("plan", "brief", "group") else None
        job = None if phase.role == "trial" else phase.job         # a trial has its own [effort], not the steps'
        effort: str | None = given_effort or queue.gemini_effort(cfg, job, base, key=key)
    else:
        effort = given_effort or ("medium" if unstuck else None)
    if task.player == "claude":
        return given_model, effort
    kind = "steps" if phase.role == "trial" else "check" if phase.checks else None      # a trial: the fast model
    model = given_model or queue.agy_model(cfg, task.player, phase.job, effort or base, kind=kind, retry=tries >= 1)
    return model, effort or base


def _brief_name(task: Task, work: Work) -> str:
    """The brief a step follows: the one its task names, else the one that covers it, else its own (v1)."""
    named = task.data.get("brief")
    if isinstance(named, str) and named:
        return named
    return work_store.briefs_written(work.dir).get(task.step) or work_store.brief_path(work.dir, task.step).name


def _run_record(task: Task, phase: Phase, spec: RunSpec, result: RunResult, ok: bool, note: str,
                copy: bool) -> RunRecord:
    """The record of a finished run: v1's fields, the phase, the cost key and the player (E20), and in `extra` what the run's
    sandbox, denials, commands and copy of a shared start were."""
    return runs.record(
        id=result.run_id, kind=task.kind, title=task.title, target=task.target, app=task.app, work=task.work,
        phase=phase.name, cost_key=phase.cost_key, lane=spec.lane, ok=ok, note=note, stop=result.stop,
        started=result.started, ended=result.ended, usage_before=result.usage_before, usage_after=result.usage_after,
        cost_usd=result.cost_usd, model=spec.model, model_id=result.model_id, program=result.program,
        effort=spec.effort, player=task.player, log=result.log or None,
        sandbox_enabled=result.sandbox_enabled, denials=len(result.denials), ubuntu=result.ubuntu,
        exit_code=result.exit_code, reply=result.reply[:REPLY_WIDTH], stderr=result.stderr[-REPLY_WIDTH:],
        base="copy" if copy else "", commands=claude.command_record(result.commands))


def _say_result(record: RunRecord) -> None:
    say(f"{'OK' if record.ok else 'FAILED'}: {record.title[:80]} ({record.stop}; 5-hour usage {record.usage_before} -> "
        f"{record.usage_after}){' ' + record.note if record.note else ''}")


def _note_task(ctx: Context, task: Task) -> None:
    """Put the task now running into the pass lock, for "what is it doing now"; failing to is never the run's end."""
    try:
        state.note_task(ctx, task.title, app=task.app, work=task.work)
    except (OSError, files.Locked) as err:
        ctx.log.warning("could not note the running task (%s)", type(err).__name__)


def _last_run(ctx: Context, task: Task, phase: Phase, result: RunResult, ok: bool) -> None:
    """The work's `last_run` (v1's): the page shows it, and items take turns by its time. A run that never reached its player
    changed nothing, so it isn't one."""
    if not task.app or not task.work or result.stop.startswith(runs.UNREACHED):
        return
    last: dict[str, Any] = {"id": result.run_id, "phase": phase.name, "step": task.step, "stop": result.stop, "ok": ok,
                            "at": ctx.clock(), "log": result.log, "shell": result.ubuntu}
    if task.player != "claude":
        last["player"] = task.player
    try:
        with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):     # not while an action on this work is ending (see `_guard`)
            work_store.update_item(ctx, task.app, task.work, {"last_run": last})
    except (OSError, ValueError, files.Locked) as err:          # no item.json, or an unsafe name, or a busy lock
        ctx.log.warning("could not note %s's last run (%s)", task.work, type(err).__name__)


def _note_try(ctx: Context, key: str, verdict: str) -> None:
    try:
        runs.note_try(ctx, key, verdict)
    except (OSError, files.Locked) as err:
        ctx.log.warning("could not count a try of %s (%s)", key, type(err).__name__)


def _fallback_key(task: Task) -> str:
    """The tries key of a task whose phase can't give one (nobody registered it): `store.runs.tries_key` when the task has
    what the key of its kind needs, else a key of its own, so a planning bug still counts and can't loop."""
    try:
        return runs.tries_key(task.kind, line=task.target, proposal=task.target, work=task.work, phase=task.phase,
                              step=task.step, app=task.app, key=task.target)
    except ValueError:
        return f"{task.kind}:{task.app or task.target}:{task.phase or ''}:{task.step}"


def _crash(ctx: Context, task: Task, phase: Phase | None, key: str | None, err: Exception, now: float,
           records: list[RunRecord]) -> None:
    """A run that raised instead of finishing: its traceback in `logs\\<date>\\`, a crash record, and a failed try (v1)."""
    ctx.log.exception("the run of %r crashed", task.title)
    cost = phase.cost_key if phase is not None else runs.legacy_cost_key({"kind": task.kind, "title": task.title})
    record = runs.crash_record(
        kind=task.kind, title=task.title, target=task.target, app=task.app, work=task.work,
        phase=phase.name if phase is not None else task.phase, cost_key=cost if cost in runs.COST_KEYS else "step",
        lane="reply" if task.kind == "reply" else "main", error=err, trace_path=None, now=now)
    trace = ctx.logs / _stamp(now, "%Y-%m-%d") / f"{record.id}.txt"
    try:
        files.write_text(trace, "".join(traceback.format_exception(err)))
        record = replace(record, log=str(trace))
    except OSError as failed:
        ctx.log.warning("could not write the traceback (%s)", type(failed).__name__)
    runs.append(ctx, record)
    records.append(record)
    _note_try(ctx, key or _fallback_key(task), "count")


def _settle_crash(ctx: Context, task: Task, result: RunResult, err: Exception, now: float) -> str:
    """A settle that raised after its run (G3 check M5): the traceback in `logs\\<date>\\<run id>-settle-crash.txt`, and
    the note of the run's own record, naming the crash and where its traceback is."""
    ctx.log.exception("settling the run of %r crashed", task.title)
    note = f"crashed while settling: {type(err).__name__}: {err}"
    name = result.run_id if runs.ID_RE.fullmatch(result.run_id) else _stamp(now, "%Y%m%d-%H%M%S")
    trace = ctx.logs / _stamp(now, "%Y-%m-%d") / f"{name}-settle-crash.txt"
    try:
        files.write_text(trace, "".join(traceback.format_exception(err)))
    except OSError as failed:
        ctx.log.warning("could not write the traceback (%s)", type(failed).__name__)
        return note
    return f"{note} (traceback: {trace})"


def run_task(ctx: Context, task: Task, args: argparse.Namespace, hooks: Hooks, world: World, cfg: Config,
             reading: Reading | None, now: float, *, decision: Decision | None = None,
             waits: list[Decision] | None = None) -> list[RunRecord]:
    """SPEC 5.4: one task on its player. The phase is the registry's (`task.phase`, else its kind); the run's spec is
    `phases.build_spec` with the model and effort of the player; the environment is checked (E48: a problem ends the run
    before it starts, as `waits`' decision, and isn't a try); a Claude step starts as a copy of its shared start; the
    run goes to `world.claude_run` or `world.agy_run`; `phase.settle` says whether it did its job; the record is made by
    `store.runs.record` and appended, and the try counted (`store.runs.try_verdict`). The records, a shared start's first.
    An exception anywhere is a crash record and a failed try, so a planning bug can't loop (silent question 1); one in
    `phase.settle`, after the run happened, keeps the run's own record instead, failed, with a note naming the crash
    (G3 check M5)."""
    records: list[RunRecord] = []
    phase: Phase | None = None
    key: str | None = None
    try:
        phase = hooks.registry.get(task.phase or task.kind)
        key = phase.tries_key(task)
        _execute(ctx, task, phase, key, args, hooks, world, cfg, reading, now, decision, waits, records)
    except phases.CantStart as err:             # E48: no run, no try, and it is shown for this task alone
        check = "around" if isinstance(err, _Around) else "setup"
        note_environment(ctx, str(err), now, check=check)
        waiting = _waits(ctx, decision if decision is not None else Decision("run", [], task), task.title, str(err), True, now)
        say(f"{waiting.action.upper()}: " + "; ".join(waiting.reasons))
        if waits is not None:
            waits.append(waiting)
    except Exception as err:
        _crash(ctx, task, phase, key, err, now, records)
    return records


def _execute(ctx: Context, task: Task, phase: Phase, key: str, args: argparse.Namespace, hooks: Hooks, world: World,
             cfg: Config, reading: Reading | None, now: float, decision: Decision | None, waits: list[Decision] | None,
             records: list[RunRecord]) -> None:
    force = _flag(args, "force")
    tries = runs.attempts(ctx).get(key, 0)
    if task.player != "claude" and task.player not in AGY_PLAYERS:
        raise ValueError(f"no player {task.player!r} can run a task")
    task.data["ubuntu"] = ubuntu_wanted(cfg, args)                  # Z09: for the step's setup to read
    lane = "reply" if task.kind == "reply" else "main"
    model, effort = _model_and_effort(task, phase, cfg, args, tries)

    def make_spec() -> RunSpec:
        return phases.build_spec(ctx, phase, task, failures=tries, model=model, effort=effort, lane=lane)

    spec = make_spec()
    waiting = environment_wait(ctx, decision if decision is not None else Decision("run", [], task), spec, hooks, world, now)
    if waiting is not None:
        say(f"{waiting.action.upper()}: " + "; ".join(waiting.reasons))
        if waits is not None:
            waits.append(waiting)
        return
    say(f"Running {task.kind}: {task.title[:80]} ...")
    _note_task(ctx, task)
    meta_windows = state.meta(ctx).get("own_windows")
    own = quota.is_own_window(reading, meta_windows if isinstance(meta_windows, list) else [], now)
    run_cfg = quota.run_config(cfg, own and not force)
    side = world.ubuntu(ctx, now) if spec.ubuntu else None
    wrap_after, kill_after = getattr(args, "test_wrap_up_after", None), getattr(args, "test_kill_after", None)
    run_now = quota.run_now_on(state.run_now(ctx), reading, now)     # Run now skips the idle wait (SPEC 5.2; G3 check M6)

    def claude_run(s: RunSpec) -> RunResult:
        with _around(ctx, s, hooks, now):
            return world.claude_run(ctx, s, run_cfg, before=reading, ubuntu=side if s.ubuntu else None,
                                    watch_user=not (force or task.keep_going or run_now), test_wrap_after=wrap_after,
                                    test_kill_after=kill_after, last_activity=lambda: world.last_activity(ctx),
                                    still=last_look(ctx, s, hooks))

    def keep(record: RunRecord) -> None:
        runs.append(ctx, record)
        records.append(record)

    work = work_store.load_work(ctx, task.app, task.work) if task.app and task.work else None
    base: dict[str, Any] | None = None
    if task.player == "claude" and phase.name == STEP_PHASE and tries == 0 and work is not None:
        base, base_record = bases.step_base(ctx, task, work, spec, _brief_name(task, work), run_cfg, run=claude_run, now=now)
        if base_record is not None:
            keep(base_record)
        if base is None and base_record is not None and not base_record.stop.startswith("finished"):
            _say_result(base_record)                    # cut short by quota or the user: the step waits for the next pass
            return
        if base is not None and work is not None:
            task.data["base"], task.data["base_changes"] = base, bases.fork_changes(work, base)
            spec = make_spec()                          # the phase's prompt reads the copy it is
            spec.resume = str(base["id"])
            spec.meta["base"] = base["id"]
    if task.player == "claude":
        result = claude_run(spec)
    else:
        def read_quota() -> dict[str, Any] | None:
            text = world.gemini_read()
            return quota.parse_quota(text, ctx.clock()) if isinstance(text, str) else None

        with _around(ctx, spec, hooks, now):
            result = world.agy_run(
                ctx, spec, run_cfg, before=quota.fresh_quota(ctx.state, now, world.gemini_read), model=spec.model,
                ubuntu=side, watch_user=False,
                five_cap=quota.player_limits(cfg, ctx.settings, task.player, now)["five_hour_cap"],
                test_wrap_after=wrap_after, test_kill_after=kill_after, read_quota=read_quota,
                still=last_look(ctx, spec, hooks))
    copy_failed = base is not None and not result.session_id        # the shared start couldn't be copied: not the step's fault
    if base is not None and work is not None:
        try:
            bases.settle_base(ctx, work, base, result, copy_failed)
        except (OSError, ValueError, files.Locked) as err:
            ctx.log.warning("could not settle the shared start (%s)", type(err).__name__)
    try:
        settled = phase.settle(ctx, task, result)
    except Exception as err:                        # the run happened: its own record, failed, and the crash's try
        record = _run_record(task, phase, spec, result, False, _settle_crash(ctx, task, result, err, now), base is not None)
        keep(record)
        _note_try(ctx, key, runs.try_verdict(False, result.stop, crashed=True, did_not_start=copy_failed))
        _last_run(ctx, task, phase, result, False)
        _say_result(record)
        return
    record = _run_record(task, phase, spec, result, settled.ok, settled.note, base is not None)
    keep(record)
    _note_try(ctx, key, runs.try_verdict(settled.ok, result.stop, did_not_start=copy_failed or not settled.counts))
    _last_run(ctx, task, phase, result, settled.ok)
    _say_result(record)


# ---- the next pass (Z09, Q058, Z15) ----------------------------------------------------------------------

def chain_needed(runs_done: int, max_runs: int, last_ok: bool, last_keep_going: bool, paused: bool, force: bool) -> bool:
    """Q058: start the next pass right away only when this pass stopped at its run limit, in a whole-project build that is
    going well (the user's request of 2026-12-03). Any other stop (a limit, a failure, a pause, nothing to do, a manual
    run) waits for the next 15-minute check."""
    return not force and not paused and last_ok and last_keep_going and runs_done >= max_runs


DETACHED, NEW_GROUP, NO_WINDOW, BREAKAWAY = 0x00000008, 0x00000200, 0x08000000, 0x01000000


def spawn_pass(ctx: Context, *, popen: Callable[..., Any] = subprocess.Popen) -> None:
    """Z15: a new pass, `pythonw.exe -m thinkerer pass --data <root> --soon chain` in v2's folder, detached and without a
    window, outside the scheduled task's job when it allows (v1's flags). Never raises: a pass that can't start waits for the
    next scheduled one."""
    exe = Path(sys.executable).with_name("pythonw.exe")
    program = str(exe) if exe.exists() else sys.executable
    command = [program, "-m", "thinkerer", "pass", "--data", str(ctx.data), "--soon", "chain"]
    for extra in (BREAKAWAY, 0):
        try:
            popen(command, cwd=str(ctx.code), close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                  stderr=subprocess.DEVNULL, creationflags=DETACHED | NEW_GROUP | NO_WINDOW | extra)
            return
        except (OSError, ValueError):
            continue
    ctx.log.warning("could not start the chained pass; the next scheduled one will")


# ---- the pass ------------------------------------------------------------------------------------------

def _recover(p: Pass, label: str, action: Callable[[], object]) -> None:
    """A part of the start of the pass; one that fails is a problem of the pass and the next part still runs."""
    try:
        action()
    except Exception as err:
        p.ctx.log.exception("%s failed", label)
        line = f"{label} failed: {type(err).__name__}: {err}"
        if line not in p.problems:
            p.problems.append(line)


def _recover_both_lanes(ctx: Context, now: float) -> None:
    """The main lane's lost run, and the reply lane's while no live process holds `reply.lock`: between a reply run's end
    and its settle the run's process is dead and the reply isn't lost."""
    recover_lost_runs(ctx, now, lanes=("main",))
    if not runs.current_path(ctx, "reply").exists():
        return
    with contextlib.ExitStack() as held:
        try:
            held.enter_context(reply_lanes.lane(ctx, wait=0.0))
        except files.Locked:
            return
        recover_lost_runs(ctx, now, lanes=("reply",))


def begin(p: Pass, now: float) -> None:
    """SPEC 5.1 part 2, after the lock: lost runs, half-done approvals, `learned.md` (Z17), old logs."""
    ctx = p.ctx
    _recover(p, "Recovering lost runs", lambda: _recover_both_lanes(ctx, now))
    if p.hooks.finish_approvals is not None:
        finish = p.hooks.finish_approvals
        _recover(p, "Finishing a half-done approval", lambda: finish(ctx))
    _recover(p, "Making learned.md", lambda: ideas.ensure_learned(ctx))
    _recover(p, "Pruning the logs", lambda: prune_logs(ctx, p.cfg["runs"]["keep_logs_days"], now))


def run_upkeep(p: Pass) -> None:
    """Z14: each upkeep callable in turn. One that raises is logged and listed in the pass's problems; the rest run."""
    for fn in p.hooks.upkeep:
        name = getattr(fn, "__name__", type(fn).__name__)
        _recover(p, f"Upkeep {name}", functools.partial(fn, p.ctx))


def go_offline(p: Pass, now: float) -> None:
    """No internet: nothing can run, and a run that tried would only fail. v1's skip."""
    d = Decision("skip", [OFFLINE])
    log_decision(p.ctx, d, now)
    state.save_decision(p.ctx, decide.to_dict(d))
    p.decision = d
    p.offline = True


def pin_run_now(p: Pass, now: float) -> None:
    """SPEC 5.7 (G3 check S5): "Run now" pressed with no window running has no end (`until: null`); the first pass that
    sees an active window pins it to that window's reset, so it ends there. A set end is never changed (`state.pin_run_now`);
    a file that can't be written is a warning, and the next pass tries again."""
    ctx = p.ctx
    saved = state.run_now(ctx)
    five = usage.fresh(p.reading.five_hour if p.reading else None, now)
    if saved is None or saved.get("until") is not None or five is None:
        return
    try:
        state.pin_run_now(ctx, five.resets_at)
    except (OSError, files.Locked) as err:
        ctx.log.warning("could not pin Run now to the window's reset (%s)", type(err).__name__)


def snapshot(p: Pass, q: Queue, now: float) -> Snapshot:
    """What the gates look at: the reading, the user's last activity, the tasks, and the switches (PAUSE, force, the
    own-window rule from `meta.json`, the user's "start windows" switch, Run now)."""
    ctx = p.ctx
    own_windows = state.meta(ctx).get("own_windows")
    own = quota.is_own_window(p.reading, own_windows if isinstance(own_windows, list) else [], now)
    return Snapshot(now, p.reading, p.world.last_activity(ctx), q.tasks, paused=p.paused, locked=p.locked,
                    probed=p.probed, force=_flag(p.args, "force"), may_start_window=state.may_start_windows(ctx.settings),
                    own_window=own, run_now=quota.run_now_on(state.run_now(ctx), p.reading, now))


def probe(p: Pass, d: Decision, now: float) -> bool:
    """A probe reads usage and the loop goes on: the reading is merged with the one known and saved (and the window it
    started, if it started one, is remembered). False when the probe gave nothing: the loop ends."""
    ctx = p.ctx
    p.probed = True
    new, err = p.world.probe(ctx)
    if new is None:
        p.problems.append("Usage probe failed: " + err)
        return False
    merged = usage.merge(p.reading, new)
    try:
        merged = usage.save(ctx.state, merged)
    except files.Locked:
        ctx.log.warning("usage.json is locked; this pass keeps the reading in memory")
    p.reading = merged
    five = merged.five_hour
    if d.starts_window and five is not None:
        state.remember_own_window(ctx, five.resets_at, now)
    return True


def _task_id(task: Task) -> tuple[Any, ...]:
    """What makes a task the same one when the queue is planned again."""
    return task.kind, task.app, task.work, task.target, task.phase, task.step


def _save_decision(p: Pass, d: Decision) -> None:
    """`d` as the last decision, with why the tasks refused before it wait (S1): a run in between doesn't hide them."""
    p.decision = replace(d, reasons=[*d.reasons, *(why for why in p.refused.values() if why not in d.reasons)])
    state.save_decision(p.ctx, decide.to_dict(p.decision))


def go_run(p: Pass, d: Decision, now: float) -> bool:
    """SPEC 5.1 part 4.4: the decided task runs, its record is kept, and the loop goes round again unless the run was forced,
    didn't go well, or this was the pass's last run (`max_runs_per_trigger`). A task a flow check refused is passed over
    for the rest of the pass, so one app that waits doesn't hold up the others. True when it goes round again."""
    task = d.task
    if task is None:                          # a decision to run always names its task
        return False
    ctx, args = p.ctx, p.args
    waits: list[Decision] = []
    records = run_task(ctx, task, args, p.hooks, p.world, p.cfg, p.reading, now, decision=d, waits=waits)
    if waits:                                 # the environment isn't ready (E48): the decision says why
        _save_decision(p, waits[0])
        if not waits[0].one_task or _flag(args, "force"):
            return False
        p.refused[_task_id(task)] = waits[0].reasons[-1]
        return len(p.refused) < MOST_REFUSED
    p.runs_done += 1
    p.last_ok = bool(records) and records[-1].ok
    p.last_keep_going = task.keep_going
    p.reading = usage.load(ctx.state) or p.reading        # the run's own readings
    return not (_flag(args, "force") or not p.last_ok or p.runs_done >= p.cfg["runs"]["max_runs_per_trigger"])


def step(p: Pass) -> bool:
    """One turn of SPEC 5.1's loop: PAUSE and the settings again (Z13), the upkeep (Z14), the queue, the decision, and a
    probe. True when the loop goes round again."""
    ctx, args = p.ctx, p.args
    dry = _flag(args, "dry_run")
    now = ctx.clock()
    p.paused = is_paused(ctx)
    p.cfg = load_config(ctx, now)
    if not dry and not p.paused:
        run_upkeep(p)
        now = ctx.clock()           # the upkeep takes a while, and a message sent meanwhile is held by this turn (E65)
    q = plan(ctx, args, p.hooks, p.world, p.cfg, p.reading, now)
    q.tasks = [task for task in q.tasks if _task_id(task) not in p.refused]
    q.held += p.refused.values()
    for task in q.skipped:
        say(queue.skip_note(task))
    if q.skipped and not dry and not p.replanned:
        p.replanned = True                    # plan again (once a pass): the step behind the check comes next
        return True
    if not dry:
        pin_run_now(p, now)
    d = decide.decide_with_players(snapshot(p, q, now), p.cfg)
    if q.held and d.action == "skip":
        d.reasons += q.held
    say(f"{d.action.upper()}: " + "; ".join(d.reasons) + (f"  [bypassed: {', '.join(d.bypassed)}]" if d.bypassed else ""))
    if dry:
        p.decision = d
        say("Candidate tasks: " + ("; ".join(f"{t.kind} '{t.title[:60]}' ~{t.cost:g}%" for t in q.tasks) or "none"))
        if p.reading:
            say(f"Usage reading from {_stamp(p.reading.at)} ({p.reading.source}).")
        return False
    log_decision(ctx, d, now)
    _save_decision(p, d)
    if d.action == "probe":
        return probe(p, d, now)
    return go_run(p, d, now)


def body(ctx: Context, args: argparse.Namespace, hooks: Hooks, world: World, *, locked: bool) -> Pass:
    """The pass without its lock: what `run` does once it holds it (or, in a dry run, once it has looked)."""
    dry = _flag(args, "dry_run")
    now = ctx.clock()
    p = Pass(ctx, args, hooks, world, locked, cfg=load_config(ctx, now), paused=is_paused(ctx))
    if not dry:
        begin(p, now)
        if not world.online():
            go_offline(p, now)
            return p
    p.reading = usage.load(ctx.state)
    while step(p):
        pass
    return p


def _warm(p: Pass, now: float) -> None:
    """SPEC 5.1 part 5 (Q064): a copy that only says "ok" renews each waiting shared start. Their records are appended and one
    `warm` line goes in the decisions log (v1's)."""
    ctx, world = p.ctx, p.world
    reading = usage.load(ctx.state) or p.reading

    def ping(spec: RunSpec) -> RunResult:
        with _around(ctx, spec, p.hooks, now):
            return world.claude_run(ctx, spec, p.cfg, before=reading, ubuntu=world.ubuntu(ctx, now) if spec.ubuntu else None,
                                    watch_user=False, still=last_look(ctx, spec, p.hooks))

    titles = p.hooks.titles(ctx) if p.hooks.titles is not None else {}

    def refused(spec: RunSpec) -> str | None:
        return last_look(ctx, spec, p.hooks)()

    kept = bases.keep_warm(ctx, p.cfg, reading, run=ping, now=now, titles=titles, settings_of=p.hooks.base_settings,
                           check=refused)
    if kept:
        runs.append(ctx, *kept)
        log_decision(ctx, Decision("warm", [f"kept warm: {r.title}" + ("" if r.ok else f" ({r.note})") for r in kept]), now)


def write_status(p: Pass, now: float) -> None:
    """Z06: STATUS.md from what the pass knows, with the flows' parts (`hooks.status_sections`; one that raises is a problem
    line, not the end of the page) and the problems of the PC (Ubuntu's last check, `claude.exe`)."""
    ctx, world = p.ctx, p.world
    sections: list[str] = []
    found = list(p.problems)
    if p.hooks.status_sections is not None:
        try:
            sections = list(p.hooks.status_sections(ctx))
        except Exception as err:
            ctx.log.exception("the flows' parts of STATUS.md failed")
            found.append(f"The flows' parts of this page failed: {type(err).__name__}: {err}")
    try:
        beat = world.heartbeat_problem(ctx)
    except Exception:
        ctx.log.exception("the activity hook's check failed")
        beat = None
    listed = status.problems(ctx, p.cfg, found, ubuntu=world.ubuntu_cached(ctx), claude_found=world.find_claude() is not None,
                             heartbeat=beat)
    status.write(ctx, status.render(ctx, p.cfg, p.reading, p.decision, listed, is_paused(ctx), sections))


def _start_waiting_reply(p: Pass, now: float) -> None:
    """SPEC 5.6: a reply a gate held is started again, one a pass; its process judges its gates itself."""
    try:
        owner = reply_lanes.next_waiting(p.ctx, now)
        if owner is not None:
            p.world.start_reply(p.ctx, owner.name)
    except Exception:
        p.ctx.log.exception("could not start a waiting reply")


def check_notifications(ctx: Context, hooks: Hooks, world: World) -> None:
    """SPEC 5.9: a notification for each thing that newly waits, at the end of a pass and of a reply, after either has let
    go of its lock (a PowerShell that hangs takes 30 seconds). The settings are read again, since the switch or the night
    hours may have changed during a run. A fault is logged, never the end of what called it."""
    if hooks.waiting is None:
        return
    try:
        ctx.settings = state.settings(ctx)
        listed = ctx.clock()                    # before the flows are read: what is written down since is newer
        waiting = hooks.waiting(ctx)
        notices.check(ctx, waiting, now=ctx.clock(), send=world.notify, listed=listed)
    except Exception:
        ctx.log.exception("the notifications failed")


def finish(p: Pass) -> None:
    """SPEC 5.1 parts 5 and 6, still under the lock: keep the shared starts warm (not forced, not paused, not offline),
    start a waiting reply (not paused, not offline) and write STATUS.md (an OSError there is logged: the pass is done
    either way)."""
    ctx = p.ctx
    now = ctx.clock()
    if not p.offline and not _flag(p.args, "force") and not is_paused(ctx):
        _recover(p, "Keeping the shared starts warm", lambda: _warm(p, now))
    if not p.offline and not is_paused(ctx):
        _start_waiting_reply(p, now)
    try:
        write_status(p, now)
    except OSError as err:
        ctx.log.warning("could not write STATUS.md (%s)", type(err).__name__)


def run(ctx: Context, args: argparse.Namespace, hooks: Hooks | None = None, world: World | None = None) -> int:
    """SPEC 5.1's pass. A dry run takes no lock and writes nothing; any other pass takes the pass lock (Z11: stale when its
    process is dead or it is over 3 hours old) and, when another holds it, logs v1's skip, sets `args.locked_out` and ends.
    After the loop: the warm pings, STATUS.md, the lock released, the next pass when a keep-going build hit its run limit
    (Q058, Z15), and last the notifications, which may take a while and hold nothing up."""
    hooks = Hooks() if hooks is None else hooks
    world = World() if world is None else world
    if _flag(args, "dry_run"):
        body(ctx, args, hooks, world, locked=state.lock_holder(ctx) is not None)
        return 0
    with contextlib.ExitStack() as held:
        try:
            held.enter_context(state.pass_lock(ctx))
        except files.Locked:
            log_decision(ctx, Decision("skip", [LOCKED]), ctx.clock())
            args.locked_out = True                # main() then leaves busy_until to the pass that runs
            return 0
        p = body(ctx, args, hooks, world, locked=False)
        finish(p)
    if chain_needed(p.runs_done, p.cfg["runs"]["max_runs_per_trigger"], p.last_ok, p.last_keep_going, is_paused(ctx),
                    _flag(args, "force")):
        try:
            world.spawn(ctx)
        except Exception:
            ctx.log.exception("could not start the chained pass")
    check_notifications(ctx, hooks, world)
    return 0


# ---- the command line's pass (Z05, Z16) -------------------------------------------------------------------

def status_only(ctx: Context, args: argparse.Namespace, hooks: Hooks, world: World) -> None:
    """Z05: `--status` rewrites STATUS.md from the last decision and the saved reading, and does nothing else."""
    now = ctx.clock()
    p = Pass(ctx, args, hooks, world, False, cfg=load_config(ctx, now), paused=is_paused(ctx))
    p.reading = usage.load(ctx.state)
    p.decision = decide.from_dict(state.last_decision(ctx))
    write_status(p, now)
    say("STATUS.md updated.")


def crashed(ctx: Context, err: BaseException) -> int:
    """Z16: a pass that crashed outside any run: the traceback in `logs\\<date>\\<stamp>-trigger-crash.txt`, v1's notice at the
    top of STATUS.md, and the error code 1. Each part is tried even when the one before it failed."""
    ctx.log.error("the pass crashed", exc_info=err)
    now = ctx.clock()
    trace = ctx.logs / _stamp(now, "%Y-%m-%d") / f"{_stamp(now, '%Y%m%d-%H%M%S')}-{CRASH_NAME}.txt"
    try:
        files.write_text(trace, "".join(traceback.format_exception(err)))
    except OSError as failed:
        ctx.log.warning("could not write the traceback (%s)", type(failed).__name__)
    try:
        status.crash_notice(ctx, trace, now)
    except OSError as failed:
        ctx.log.warning("could not write the crash notice (%s)", type(failed).__name__)
    return 1


def main(ctx: Context, args: argparse.Namespace, hooks: Hooks | None = None, world: World | None = None) -> int:
    """Z16, Z05, Z07: what `python -m thinkerer pass` does once it has its context. `--calibrate` prints the table;
    `--status` rewrites STATUS.md; any other pass records its check (not a dry run), runs, and records its end (not a dry run
    or a pass another held out). An exception outside a run is `crashed`: exit code 1."""
    hooks = Hooks() if hooks is None else hooks
    world = World() if world is None else world
    if _flag(args, "calibrate"):
        return calibrate.main(ctx)
    by = _opt(args, "soon") or ("manual" if _flag(args, "force") else None)
    dry = _flag(args, "dry_run")
    try:
        if _flag(args, "status"):
            status_only(ctx, args, hooks, world)
            return 0
        if not dry:
            state.record_check(ctx, by, ctx.clock())
        code = run(ctx, args, hooks, world)
        if not (dry or _flag(args, "locked_out")):
            state.record_end(ctx, by, ctx.clock())
        return code
    except Exception as err:
        return crashed(ctx, err)
