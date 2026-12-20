"""The pass, first part: lock, lost runs, upkeep, the queue, the gates and the probe (SPEC 5.1; G3 brief, step 27).
Model: v1's `idle_runner.trigger` up to the run, `acquire_lock`, `recover_lost_run`, `prune_logs`, `log_decision`.

`run` is the pass: one function that calls one function per part (`load_config`, `recover_lost_runs`, `prune_logs`,
`plan`, `log_decision`, ...). What the flows give it comes in as `Hooks`, and everything that touches the PC comes in
as `World`; the tests replace each. The words of every decision, log line and note are v1's, since the shadow
comparison of SPEC 10 reads them; the new sentences are the environment check's (RECIPE 4.4).

Part 2 (step 28) adds the run itself, the warm pings and the end of the pass. Until then a decision to run ends the
loop. The pass uses `ctx.clock()`; a file's time is a real time (`# real time:` says so where it is read).
"""
from __future__ import annotations

import argparse
import contextlib
import functools
import math
import os
import re
import shutil
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .. import config as config_module
from ..config import Config
from ..store import files, ideas, runs, state
from ..store import work as work_store
from ..store.runs import LATEST, RunRecord
from . import activity, agy, claude, decide, phases, queue, quota, usage, wsl
from .decide import Decision, Snapshot
from .phases import Registry, RunResult, RunSpec
from .queue import Queue, TaskSource
from .usage import Reading

if TYPE_CHECKING:
    from ..context import Context

DAY = 24 * 3600
LOCKED = "another idle run is in progress"                          # v1's
OFFLINE = "no internet connection: idle runs wait until it's back"  # v1's
NO_CLAUDE_EXE = "No claude.exe found under .vscode\\extensions"     # the environment check's sentences are new (call 12)
NO_AGY = "agy isn't installed"
ENV_CHECKS = "env_checks.json"
ENV_LOCK = "env-checks"
ALERT_AFTER = DAY                  # a problem seen this long goes to Needs you, once
AGY_PLAYERS = ("gemini", "agy_claude")
LOG_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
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
    status_sections: Callable[[Context], list[str]] | None = None


def _no_spawn(ctx: Context) -> None:
    """The default of `World.spawn` until step 28 (`spawn_pass`): no chained pass."""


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
    find_agy: Callable[[], str | None] = agy.find_agy
    spawn: Callable[[Context], None] = _no_spawn                            # spawn_pass, step 28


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
    read again too, so the queue and the gates see a change made on the page between two runs of one pass. `ctx.config`
    stays as it was loaded."""
    settings = state.settings(ctx)
    ctx.settings = settings
    return quota.apply_settings(config_module.load(ctx.data, ctx.code), settings, now)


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
    """Do one small piece of recovery; a failure is logged and the next piece still runs."""
    try:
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


def recover_lost_runs(ctx: Context, now: float) -> list[RunRecord]:
    """S030, Z22: a lane's current file whose `pid` is dead (or that can't be read) is a run lost to a shutdown, a
    power cut, a crash or Order 66. It is recorded in `runs.json` as lost, the file is removed, and a work item gets its
    note and its `last_run`. Not a try. A live `pid` is left alone, so a running reply is never touched. The second call
    finds no file."""
    found: list[RunRecord] = []
    for lane in runs.LANES:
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
        if not _guard(ctx, "removing its file", functools.partial(files.unlink, path)):
            continue
        if not recorded:
            _settle_work(ctx, data, record, now)
            found.append(record)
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

def check_environment(ctx: Context, spec: RunSpec, player: str, hooks: Hooks, world: World, now: float) -> str | None:
    """E48: the first problem that would make this run fail before it begins, or None. In order: Ubuntu not ready (a run
    in Ubuntu), no `claude.exe` (a Claude run on Windows), no agy (an agy run), then each of `hooks.env_checks` (the
    emulator, a package host). A problem means the run doesn't start and isn't a try. A check that raises is a problem
    too, named by its error type."""
    if spec.ubuntu:
        found = world.ubuntu(ctx, now)
        if found.get("ready") is not True:
            why = found.get("why")
            return "Ubuntu isn't ready" + (f": {why}" if isinstance(why, str) and why else "")
    elif player == "claude" and world.find_claude() is None:
        return NO_CLAUDE_EXE
    if player in AGY_PLAYERS and world.find_agy() is None:
        return NO_AGY
    for check in hooks.env_checks:
        try:
            problem = check(ctx, spec)
        except Exception as err:
            ctx.log.exception("an environment check failed")
            return f"an environment check failed ({type(err).__name__})"
        if problem:
            return problem
    return None


def _env_entries(ctx: Context) -> dict[str, dict[str, Any]]:
    """`state\\env_checks.json` as {problem: {"first", "alerted"}}. A cache (call 2): a file that is broken, or an entry
    whose `first` isn't a finite time (not a bool), reads as nothing."""
    value = files.read_json(ctx.state / ENV_CHECKS, {})
    if not isinstance(value, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for problem, entry in value.items():
        first = _time(entry.get("first")) if isinstance(entry, dict) else None
        if isinstance(problem, str) and first is not None:
            out[problem] = {"first": first, "alerted": entry.get("alerted") is True}
    return out


def note_environment(ctx: Context, problem: str | None, now: float) -> None:
    """E48: remember when a problem was first seen. Seen for 24 hours (`now - first >= 86400`) it goes to Needs you once
    (`"<problem> (for a day now)"`; `alerted` keeps later passes from adding it again). No problem (the check passed)
    clears the file; a problem that is not the remembered one starts afresh. A write that fails is a warning."""
    path = ctx.state / ENV_CHECKS
    try:
        with ctx.lock(ENV_LOCK):
            if problem is None:
                files.unlink(path)
                return
            entry = _env_entries(ctx).get(problem)
            if entry is None or entry["first"] > now:           # new, or seen "in the future": the clock moved
                entry = {"first": now, "alerted": False}
            if not entry["alerted"] and now - entry["first"] >= ALERT_AFTER:
                state.add_alert(ctx, f"{problem} (for a day now)", now)
                entry["alerted"] = True
            files.write_json(path, {problem: entry})
    except (OSError, files.Locked) as err:
        ctx.log.warning("could not keep the environment check (%s)", type(err).__name__)


def environment_wait(ctx: Context, d: Decision, spec: RunSpec, hooks: Hooks, world: World, now: float) -> Decision | None:
    """E48: the check before a run (step 28's `run_task` calls it once the run's spec is made). Notes the result, and when
    there is a problem returns the decision that replaces the run: a skip with the reasons so far and
    `"<task title>: waits, <problem>"`, already logged and saved as the last decision. None when the run may start."""
    task = d.task
    problem = check_environment(ctx, spec, task.player if task else "claude", hooks, world, now)
    note_environment(ctx, problem, now)
    if problem is None:
        return None
    title = (task.title if task else str(spec.meta.get("title") or spec.kind))[:queue.TITLE_WIDTH]
    waiting = Decision("skip", [*d.reasons, f"{title}: waits, {problem}"], bypassed=list(d.bypassed))
    log_decision(ctx, waiting, now)
    state.save_decision(ctx, decide.to_dict(waiting))
    return waiting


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


def begin(p: Pass, now: float) -> None:
    """SPEC 5.1 part 2, after the lock: lost runs, half-done approvals, `learned.md` (Z17), old logs."""
    ctx = p.ctx
    _recover(p, "Recovering lost runs", lambda: recover_lost_runs(ctx, now))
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
    q = plan(ctx, args, p.hooks, p.world, p.cfg, p.reading, now)
    for task in q.skipped:
        say(queue.skip_note(task))
    if q.skipped and not dry and not p.replanned:
        p.replanned = True                    # plan again (once a pass): the step behind the check comes next
        return True
    d = decide.decide_with_players(snapshot(p, q, now), p.cfg)
    if q.held and d.action == "skip":
        d.reasons += q.held
    p.decision = d
    say(f"{d.action.upper()}: " + "; ".join(d.reasons) + (f"  [bypassed: {', '.join(d.bypassed)}]" if d.bypassed else ""))
    if dry:
        say("Candidate tasks: " + ("; ".join(f"{t.kind} '{t.title[:60]}' ~{t.cost:g}%" for t in q.tasks) or "none"))
        if p.reading:
            say(f"Usage reading from {_stamp(p.reading.at)} ({p.reading.source}).")
        return False
    log_decision(ctx, d, now)
    state.save_decision(ctx, decide.to_dict(d))
    if d.action == "probe":
        return probe(p, d, now)
    return False                              # a run: step 28 runs it and goes round again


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


def run(ctx: Context, args: argparse.Namespace, hooks: Hooks | None = None, world: World | None = None) -> int:
    """SPEC 5.1's pass, parts 1 to 4.4. A dry run takes no lock and writes nothing; any other pass takes the pass lock
    (Z11: stale when its process is dead or it is over 3 hours old) and, when another holds it, logs v1's skip, sets
    `args.locked_out` and ends."""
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
        body(ctx, args, hooks, world, locked=False)
    return 0
