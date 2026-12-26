"""The runtime state of v2: the pass lock, checks, keep-going, run-now, holds, meta and settings (G2 brief,
step 11; SPEC 3.5, 5.3, 5.6, 5.7).

Models: v1's `idle_runner` (`lock_holder`, `acquire_lock`, `note_task`, `record_check`, `record_end`,
`keep_going_slugs`, `may_start_windows`, `remember_own_window`, `held_by_you`) with their rules. Storage knows
no statuses: callers pass what the file's keys are checked against. Every read-modify-write holds a small lock
(`ctx.lock`), and every write goes through `store.files`.
"""
from __future__ import annotations

import contextlib
import fnmatch
import math
import os
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Collection, Iterator

from . import files

if TYPE_CHECKING:
    from ..context import Context

PASS_STALE = 3 * 3600          # a pass lock older than this is taken over, as v1's
WEEK = 7 * 24 * 3600
KEEP_ALERTS = 50
KEEP_WINDOWS = 50
HOLDS_THE_TASK = (None, "chain")    # passes that keep the 15-minute task busy: its own, and the chained ones


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _dict(path: Path) -> dict[str, Any]:
    value = files.read_json(path, {})
    return value if isinstance(value, dict) else {}


# ---- the pass lock ---------------------------------------------------------------------------

def _lock_path(ctx: Context) -> Path:
    return ctx.state / "lock.json"


_HELD: dict[str, str] = {}          # lock file -> the token this process's pass holds it with


@contextlib.contextmanager
def pass_lock(ctx: Context) -> Iterator[None]:
    """Hold state\\lock.json for one pass; `files.Locked` at once when another live pass holds it."""
    path = _lock_path(ctx)
    with files.lock(path, stale_after=PASS_STALE, timeout=0, clock=ctx.clock) as token:
        _HELD[str(path)] = token
        try:
            yield
        finally:
            _HELD.pop(str(path), None)


def lock_holder(ctx: Context) -> dict[str, Any] | None:
    """The live holder of the pass lock (its process alive, under 3 hours old), or None."""
    info = _dict(_lock_path(ctx))
    pid, started = info.get("pid"), info.get("started")
    if not isinstance(pid, int) or isinstance(pid, bool) or not isinstance(started, (int, float)) \
            or isinstance(started, bool) or not math.isfinite(started):
        return None
    if files.pid_alive(pid) and ctx.clock() - started <= PASS_STALE:
        return info
    return None


def note_task(ctx: Context, title: str, *, app: str | None = None, work: str | None = None) -> None:
    """Put the task now running into this process's lock (for "what is it doing now"); pid, started and
    token stay, so the release still matches. Nothing happens when the lock is not this pass's: another
    process's, or one taken over from it (a different token) while it slept."""
    path = _lock_path(ctx)
    info = _dict(path)
    if info.get("pid") != os.getpid() or info.get("token") != _HELD.get(str(path)):
        return
    for key in ("task", "task_started", "app", "work"):
        info.pop(key, None)
    info["task"], info["task_started"] = title, ctx.clock()
    if app is not None:
        info["app"] = app
    if work is not None:
        info["work"] = work
    files.write_json(path, info)


# ---- checks.json (Q056, Q057) ------------------------------------------------------------------

def checks(ctx: Context) -> dict[str, Any]:
    return _dict(ctx.state / "checks.json")


def record_check(ctx: Context, by: str | None, now: float) -> None:
    """Q056: when this pass started and what started it; only the 15-minute task's own passes (`by` None)
    set "scheduled"."""
    path = ctx.state / "checks.json"
    with ctx.lock("checks"):
        data = _dict(path)
        data["last"], data["last_by"] = now, by or "scheduled"
        if not by:
            data["scheduled"] = now
        files.write_json(path, data)


def record_end(ctx: Context, by: str | None, now: float) -> None:
    """Q057: busy_until, only for the 15-minute task's own passes and the ones it chained."""
    if by not in HOLDS_THE_TASK:
        return
    path = ctx.state / "checks.json"
    with ctx.lock("checks"):
        data = _dict(path)
        data["busy_until"] = now
        files.write_json(path, data)


# ---- the last decision ---------------------------------------------------------------------------

def save_decision(ctx: Context, d: dict[str, Any]) -> None:
    files.write_json(ctx.state / "last_decision.json", {**d, "at": d.get("at", ctx.clock())})


def last_decision(ctx: Context) -> dict[str, Any] | None:
    return _dict(ctx.state / "last_decision.json") or None


# ---- keep_going.json (Q059) --------------------------------------------------------------------

def keep_going(ctx: Context, approved: set[str], finished: set[str]) -> set[str]:
    """Q059: the work ids asked to be built whole; those not approved or finished are dropped from the file
    (rewritten only then)."""
    path = ctx.state / "keep_going.json"
    with ctx.lock("keep-going"):
        wanted = _dict(path)
        keep = {k: v for k, v in wanted.items() if k in approved and k not in finished}
        if keep != wanted:
            files.write_json(path, keep)
        return set(keep)


def want_keep_going(ctx: Context, work: str, on: bool, now: float) -> None:
    path = ctx.state / "keep_going.json"
    with ctx.lock("keep-going"):
        wanted = _dict(path)
        if on:
            if work in wanted:
                return
            wanted[work] = {"since": now}
        elif wanted.pop(work, None) is None:
            return
        files.write_json(path, wanted)


# ---- run_now.json ----------------------------------------------------------------------------------

def run_now(ctx: Context) -> dict[str, Any] | None:
    data = _dict(ctx.state / "run_now.json")
    return data if "at" in data or "until" in data else None


def set_run_now(ctx: Context, until: float | None, now: float) -> None:
    with ctx.lock("run-now"):
        files.write_json(ctx.state / "run_now.json", {"until": until, "at": now})


def pin_run_now(ctx: Context, reset: float) -> None:
    """Give a null `until` the first window's reset; never changes a set one, never makes the file."""
    path = ctx.state / "run_now.json"
    with ctx.lock("run-now"):
        data = run_now(ctx)
        if data is not None and data.get("until") is None:
            files.write_json(path, {**data, "until": reset})


def clear_run_now(ctx: Context) -> None:
    path = ctx.state / "run_now.json"
    with ctx.lock("run-now"):
        for _ in range(100):               # on Windows a reader can hold the file for an instant
            try:
                path.unlink(missing_ok=True)
                return
            except PermissionError:
                time.sleep(0.01)
        path.unlink(missing_ok=True)


# ---- hold.json -------------------------------------------------------------------------------------

def holds(ctx: Context) -> dict[str, str]:
    return {str(k): str(v) for k, v in _dict(ctx.state / "hold.json").items()}


def hold_reason(hold: dict[str, str], kind: str, targets: Collection[str]) -> str | None:
    """Why `<kind>:<target>` is held (patterns with * wildcards, first match wins, as v1's `held_by_you`);
    a task with no target is `<kind>:`. `targets` is a collection of names, never one bare string."""
    if isinstance(targets, str):
        raise TypeError("hold_reason takes a collection of targets, not one string (it would split it into letters)")
    names = [f"{kind}:{t}" for t in targets] or [f"{kind}:"]
    return next((str(why) for pat, why in hold.items() for n in names if fnmatch.fnmatchcase(n, pat)), None)


# ---- meta.json -------------------------------------------------------------------------------------

def meta(ctx: Context) -> dict[str, Any]:
    return _dict(ctx.state / "meta.json")


def set_meta(ctx: Context, key: str, value: Any) -> None:
    """One key of meta.json set (None: removed), the rest kept."""
    path = ctx.state / "meta.json"
    with ctx.lock("meta"):
        data = _dict(path)
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
        files.write_json(path, data)


def remember_own_window(ctx: Context, resets_at: float, now: float) -> None:
    """After a probe that started a window: note its reset, so the cap applies to it (week old ones go)."""
    if resets_at <= now:
        return
    path = ctx.state / "meta.json"
    with ctx.lock("meta"):
        data = _dict(path)
        old = data.get("own_windows", [])
        old = [r for r in old if _number(r) and r > now - WEEK] if isinstance(old, list) else []
        data["own_windows"] = (old + [resets_at])[-KEEP_WINDOWS:]
        files.write_json(path, data)


def add_alert(ctx: Context, text: str, now: float) -> None:
    """An alert for "Needs you", prefixed with the local date and time; the last 50 are kept."""
    path = ctx.state / "meta.json"
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(now))
    with ctx.lock("meta"):
        data = _dict(path)
        old = data.get("alerts", [])
        old = [a for a in old if isinstance(a, str)] if isinstance(old, list) else []
        data["alerts"] = (old + [f"{stamp}: {text}"])[-KEEP_ALERTS:]
        files.write_json(path, data)


def alerts(ctx: Context) -> list[str]:
    value = meta(ctx).get("alerts", [])
    return [a for a in value if isinstance(a, str)] if isinstance(value, list) else []


# ---- settings.json (Q061) ----------------------------------------------------------------------------

def settings(ctx_or_path: Context | Path) -> dict[str, Any]:
    """settings.json as a dict ({} when missing or broken); takes a Context or the file's path, so
    `Context.load` can call it before there is a Context."""
    path = ctx_or_path if isinstance(ctx_or_path, Path) else ctx_or_path.state / "settings.json"
    return _dict(path)


def update_settings(ctx: Context, changes: dict[str, Any]) -> dict[str, Any]:
    """Merge `changes` key by key (a None value removes the key) and refresh `ctx.settings`. The caller
    checks the values (`config.clamp`). A file that can't be read is never overwritten: it is renamed to
    `settings.json.broken-<epoch>` first (as runs.json is)."""
    path = ctx.state / "settings.json"
    with ctx.lock("settings"):
        missing = object()
        raw = files.read_json(path, missing) if path.exists() else {}
        if isinstance(raw, dict):
            data: dict[str, Any] = raw
        else:
            target = files.set_aside(path, ctx.clock)
            ctx.log.warning("settings.json could not be read; kept as %s and started anew", target.name)
            data = {}
        for key, value in changes.items():
            if value is None:
                data.pop(key, None)
            else:
                data[key] = value
        files.write_json(path, data)
        ctx.settings = data
        return dict(data)


def may_start_windows(settings: dict[str, Any]) -> bool:
    """Q061: may whole-project builds start a 5-hour window? Off unless the user turned it on."""
    return bool(settings.get("start_windows"))
