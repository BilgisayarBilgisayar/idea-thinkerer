"""Run records, tries and the runs in flight (SPEC 3.5, 5.4, 5.6; G2 brief, step 10).

`record()` is the only place a run record is made: it checks every field, so a cost type is never read from a
title again (E20). `runs.json` is a JSON list kept for good; `attempts.json` counts failed tries under the one
policy of SPEC 5.4 (E21); `current_run.json` and `current_reply.json` say what runs right now, one per lane.
Models: v1's `idle_runner.task_key`, `cost_key`, `crash_record` and `recover_lost_run`'s record, and the stops of
`claude_run` and `gemini_run`. Every write goes through `store.files`.
"""
from __future__ import annotations

import json
import math
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import files

if TYPE_CHECKING:
    from ..context import Context

LOST = "killed: the run stopped unexpectedly (the PC shut down or lost power, or the runner crashed)"
RUNAWAY = "killed: runaway:"
UNREACHED = ("error: the run never reached Claude", "error: the run never reached Gemini")
DISCONNECTED = ("error: the connection to Claude was lost", "error: the connection to Gemini was lost")
AGY_FAILED = ("error: agy refused an action", "error: agy returned an empty response", "error: agy ended with",
              "killed: agy's sandbox, mode or rules didn't start (checked in its log)",
              "error: agy changed files outside its list")
QUOTA_WORDS = re.compile(r"quota|exhaust|429|rate.?limit", re.I)
EXTRA_COST_KEYS = ("base", "warm", "probe")
# config.default.toml's [costs] keys but brief_per_extra_step, plus the extras; a test checks the file.
COST_KEYS: frozenset[str] = frozenset({
    "propose", "revise", "suggest", "plan", "brief", "check", "taste", "guide", "change", "step", "report",
    "final_fix", "unstuck", "audit", "audit_setup", "audit_verify", "map", "manual", "form", "looks",
    "design", "reply", "guess", "lineup", "pretend",
    "learn", "trial", "group_check", "group_fix", "fix_check", *EXTRA_COST_KEYS})
LANES = ("main", "reply")
RUN_FILES = "run-files"                # state\\run-files\\<run id>\\: one run's own files, gone when it ends
STOP_FILE = "stop"                     # in it: why the run has to stop now, in the user's words for them
PRIVATE = "you made its app more private"                # what a stop file says (`stop_live`)
STRICTER = "you made a rule of its app stricter"
TAKEN_BACK = "you took back a rule of its app"
STOPS = ("finished", "wrap-up: ", "killed: ", "error: ")
ID_RE = re.compile(r"\d{8}-\d{6}-[a-z_]+(-crash)?")
LABEL_MAX = 100                      # characters of a model id or a program's name (E67)
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
VERDICTS = ("clear", "count", "keep")


LATEST = 32_503_680_000.0            # the year 3000: later than any time the local clock can show


def _number(value: Any) -> bool:
    """A real, finite number (NaN and infinity are not times, and json would write them as non-JSON)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _time(value: Any) -> bool:
    """A number `time.localtime` can show."""
    return _number(value) and 0 <= value <= LATEST


def label(value: Any) -> str | None:
    """A model id or a program with its version: text of 1 to 100 characters without control characters, else None."""
    if not isinstance(value, str) or not value or len(value) > LABEL_MAX or _CONTROL.search(value):
        return None
    return value


def program(name: str, version: Any) -> str | None:
    """A record's `program`: the name and the version, cut to a label's length; None without a version that is one. A
    version that says the name itself ("agy 1.6.4") doesn't get it twice."""
    said = label(version)
    if said is None:
        return None
    return said if said.casefold().startswith(f"{name} ") else f"{name} {said}"[:LABEL_MAX]


@dataclass(frozen=True)
class RunRecord:
    """One run, as `runs.json` keeps it. Made by `record()` (or `crash_record`, `lost_record`); a bad field
    raises ValueError, so no record with a wrong stop, lane or cost type can be built or stored."""
    id: str                          # YYYYMMDD-HHMMSS-<kind>, v1's run id
    kind: str                        # a task kind, "reply", "probe", "warm" or "base"
    title: str
    target: str                      # what --target names: proposal stem, idea line, app or work
    app: str | None
    work: str | None
    phase: str | None
    cost_key: str                    # E20
    lane: str                        # "main" or "reply"
    ok: bool
    note: str
    stop: str
    started: float
    ended: float
    usage_before: float | None = None
    usage_after: float | None = None
    cost_usd: float | None = None
    model: str | None = None
    effort: str | None = None
    player: str = "claude"
    log: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)   # v1's other fields: sandbox_enabled, denials, ...
    model_id: str | None = None      # E67: the model that answered, by its full id (`model` is what was asked for)
    program: str | None = None       # E67: the program and its version

    def __post_init__(self) -> None:
        for name in ("model_id", "program"):                     # a bad one is none, never a lost record
            object.__setattr__(self, name, label(getattr(self, name)))
        if not isinstance(self.id, str) or not ID_RE.fullmatch(self.id):
            raise ValueError(f"bad run id: {self.id!r}")
        if not isinstance(self.kind, str) or not self.kind:
            raise ValueError("a run record needs a kind")
        if self.lane not in LANES:
            raise ValueError(f"bad lane: {self.lane!r}")
        if not isinstance(self.stop, str) or not self.stop.startswith(STOPS):
            raise ValueError(f"bad stop: {self.stop!r}")
        if self.cost_key not in COST_KEYS:
            raise ValueError(f"unknown cost key: {self.cost_key!r}")
        if not isinstance(self.ok, bool):
            raise ValueError("ok is true or false")
        for name in ("started", "ended"):
            if not _number(getattr(self, name)):
                raise ValueError(f"{name} is a time")
        core = {f.name for f in fields(self)}
        clash = sorted(core & set(self.extra))
        if clash:
            raise ValueError(f"extra holds core fields: {clash}")

    def to_json(self) -> dict[str, Any]:
        """Flat, with v1's field names, `target`, `app`, `work`, `phase`, `cost_key` and `lane` added."""
        out = {f.name: getattr(self, f.name) for f in fields(self) if f.name != "extra"}
        return {**out, **self.extra}


_CORE = {"id", "kind", "title", "cost_key", "lane", "ok", "note", "stop", "started", "ended"}


def record(**given: Any) -> RunRecord:
    """The only place a run record is made. Core fields by name; any other keyword (v1's `sandbox_enabled`,
    `denials`, `reply`, ...) goes to `extra`. `target` defaults to "", `note` to "". ValueError when a field is
    missing or breaks the rules of `RunRecord`."""
    values = dict(given)
    missing = sorted(n for n in _CORE - {"note"} if n not in values)
    if missing:
        raise ValueError(f"a run record needs {missing}")
    values.setdefault("note", "")
    values.setdefault("target", "")
    for name in ("app", "work", "phase"):
        values.setdefault(name, None)
    core = {f.name for f in fields(RunRecord)} - {"extra"}
    extra = dict(values.pop("extra", None) or {})
    for name in [n for n in values if n not in core]:
        extra[name] = values.pop(name)
    return RunRecord(**values, extra=extra)


def _stamp(now: float, kind: str, crash: bool = False) -> str:
    slug = re.sub(r"[^a-z_]", "_", kind.lower()) or "run"
    try:
        when = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    except (OverflowError, OSError, ValueError):
        when = time.strftime("%Y%m%d-%H%M%S", time.localtime(0))
    return when + f"-{slug}" + ("-crash" if crash else "")


def crash_record(*, kind: str, title: str, target: str, app: str | None, work: str | None, phase: str | None,
                 cost_key: str, lane: str, error: BaseException, trace_path: str | Path | None,
                 now: float) -> RunRecord:
    """A run that raised instead of finishing (v1's crash_record). The traceback is the caller's to save."""
    what = f"{type(error).__name__}: {error}"
    return record(id=_stamp(now, kind, True), kind=kind, title=title, target=target, app=app, work=work,
                  phase=phase, cost_key=cost_key, lane=lane, ok=False, note=f"crashed: {what}",
                  stop=f"error: {what}", started=now, ended=now,
                  log=None if trace_path is None else str(trace_path))


def lost_record(current: dict[str, Any], ended: float) -> RunRecord:
    """S030's record for a run whose runner vanished, built from the leftover current file. Never raises for a
    missing or odd field: a bad id is made up, an unknown cost type falls back to `step`."""
    kind = current.get("kind")
    kind = kind if isinstance(kind, str) and kind else "run"
    if not _time(ended):
        ended = time.time()                                  # a caller's bad clock can't stop crash recovery
    raw_start = current.get("started")
    started = float(raw_start) if isinstance(raw_start, (int, float)) and _time(raw_start) else ended
    run_id = current.get("run_id")
    if not isinstance(run_id, str) or not ID_RE.fullmatch(run_id):
        run_id = _stamp(started, kind)
    title = current.get("title")
    title = title if isinstance(title, str) else ""
    key = current.get("cost_key")
    if not isinstance(key, str) or key not in COST_KEYS:
        key = legacy_cost_key({"kind": kind, "title": title})
        if key not in COST_KEYS:
            key = "step"

    lane = current.get("lane")
    if lane not in LANES:
        lane = "reply" if kind == "reply" else "main"

    def text(name: str, *alt: str) -> str | None:
        for n in (name, *alt):
            value = current.get(n)
            if isinstance(value, str) and value:
                return value
        return None

    return record(id=run_id, kind=kind, title=title, target=text("target") or "", app=text("app"),
                  work=text("work", "slug"), phase=text("phase"), cost_key=key,
                  lane=lane, ok=False, note="stopped unexpectedly",
                  stop=LOST, started=started, ended=max(ended, started), log=text("log"), model=text("model"))


# ---- runs.json ---------------------------------------------------------------------------------

def runs_path(ctx: Context) -> Path:
    return ctx.state / "runs.json"


def _stored(ctx: Context) -> list[Any] | None:
    """The list in runs.json; [] when there is none; None when the file is there but isn't a list."""
    path = runs_path(ctx)
    if not path.exists():
        return []
    text = files.read_text(path)
    if text is None:
        return None
    if not text.strip():
        return []
    try:
        value = json.loads(text)
    except ValueError:
        return None
    return value if isinstance(value, list) else None


def _set_aside(ctx: Context) -> None:
    target = files.set_aside(runs_path(ctx), ctx.clock)
    ctx.log.warning("runs.json could not be read; kept as %s and started a new list", target.name)


def append(ctx: Context, *records: RunRecord) -> None:
    """Add records to runs.json under `ctx.lock("runs")`. A file that can't be read is never overwritten: it is
    renamed to `runs.json.broken-<epoch>` first and the list starts empty."""
    with ctx.lock("runs"):
        stored = _stored(ctx)
        if stored is None:
            _set_aside(ctx)
            stored = []
        files.write_json(runs_path(ctx), [*stored, *(r.to_json() for r in records)])


def load(ctx: Context) -> list[dict[str, Any]]:
    """Every record of runs.json (the dicts; [] when the file is missing or broken)."""
    return [r for r in (_stored(ctx) or []) if isinstance(r, dict)]


def model_name(record: Mapping[str, Any]) -> str:
    """What answered a run: its `model_id`, else the `model` that was asked for, else "?"."""
    return label(record.get("model_id")) or label(record.get("model")) or "?"


def latest_model_id(ctx: Context, model: str, *, ubuntu: bool | None = None) -> str | None:
    """The `model_id` of the newest record that has one and asked for `model`; None when no record does. `ubuntu` looks
    only at the runs of one side: each has a Claude Code of its own, and two versions may take a name like "sonnet" for
    two models. A record that doesn't say ran on Windows."""
    for record in reversed(load(ctx)):
        found = label(record.get("model_id"))
        if found is not None and record.get("model") == model \
                and (ubuntu is None or (record.get("ubuntu") is True) == ubuntu):
            return found
    return None


def legacy_cost_key(r: dict[str, Any]) -> str:
    """v1's `cost_key`, word for word: which cost a v1 record belongs to, read from its title (K001, K017)."""
    kind = r.get("kind", "")
    if kind == "execute":
        title = r.get("title")
        title = title if isinstance(title, str) else ""
        return ("plan" if title.endswith("plan the steps")
                else "outline" if title.endswith(("outline the plan", "detail the plan"))   # the old name
                else "brief" if re.search(r"brief for steps? \d+(-\d+)?$", title)
                else "base" if re.search(r"shared start for steps? \d+(-\d+)?$", title)
                else "warm" if re.search(r"shared start for steps? \d+(-\d+)? warm$", title)
                else "group" if title.endswith("group the steps for their briefs")
                else "council_revise" if title.endswith("revise the plan from Gemini's review")
                else "guide" if title.endswith("write the guide book")
                else "form" if title.endswith("say what it should become")
                else "change" if title.endswith(("answer your change", "answer your guide change",
                                                 "change the plan to match the guide"))   # the two old runs
                else "looks" if title.endswith("design three looks")
                else "design" if title.endswith("write the design from the look you picked")
                else "audit" if title.endswith("write and update the audits")
                else "audit_verify" if title.endswith("check the audits against the code")
                else "map" if title.endswith("draw the map")
                else "check" if title.endswith("check the plan")
                or re.search(r"check the brief for steps from \d+$", title)
                else "report" if title.endswith("final report") else "step")
    mapped = {"audit_propose": "propose", "project_change": "change", "requests": "step",
              "project_looks": "looks"}.get(kind, kind)               # "taste" is its own
    return str(mapped)


def cost_key(r: dict[str, Any]) -> str:
    """The stored cost type; v1's title reading only for a record that has none (until the migration)."""
    stored = r.get("cost_key")
    if isinstance(stored, str) and stored:
        return stored
    return legacy_cost_key(r)


# ---- tries -------------------------------------------------------------------------------------

def tries_key(kind: str, *, line: str | None = None, proposal: str | None = None, work: str | None = None,
              phase: str | None = None, step: int = 0, app: str | None = None, key: str | None = None) -> str:
    """The attempts key of a task (S024; v1's `task_key`, unchanged so attempts.json migrates as it is).
    ValueError when a kind's own fields are missing: a key made of "None" would be shared by every such task."""
    def need(**given: Any) -> None:
        missing = [n for n, v in given.items() if v is None or v == ""]
        if missing:
            raise ValueError(f"tries_key({kind!r}) needs {', '.join(missing)}")

    if kind == "propose":
        need(line=line)
        return f"propose:{line}"
    if kind == "revise":
        need(proposal=proposal)
        return f"revise:{proposal}"
    if kind == "suggest":
        return "suggest:"
    if kind == "wishes":                        # one count for an idea's guesses, line-up and pretend user
        need(key=key)
        return f"wishes:{key}"
    if kind == "execute":
        need(work=work, phase=phase)
        return f"execute:{work}:{phase}:{step}"
    if kind in ("project_change", "requests", "project_looks"):   # a new change, or a new try, counts afresh
        need(app=app, key=key)
        return f"{kind}:{app}:{key}"
    return f"{kind}:{app or ''}"


def try_verdict(ok: bool, stop: str, *, crashed: bool = False, did_not_start: bool = False) -> str:
    """Does a run count as a failed try? "clear" (it worked: drop the count), "count" or "keep" (SPEC 5.4).

    Order: ok, did_not_start, crashed, then the stop: a run that finished without doing the job, a runaway
    and one of agy's own failures (not a quota stop) count; everything else, a cut by quota, the reset, PAUSE
    or the user, a lost connection, `LOST`, a wrap-up, keeps the count as it was."""
    if ok:
        return "clear"
    if did_not_start:
        return "keep"
    if crashed:
        return "count"
    if stop.startswith("finished") or stop.startswith(RUNAWAY):
        return "count"
    if stop.startswith(AGY_FAILED) and not QUOTA_WORDS.search(stop):
        return "count"
    return "keep"


def _attempts_path(ctx: Context) -> Path:
    return ctx.state / "attempts.json"


def attempts(ctx: Context) -> dict[str, int]:
    """attempts.json as {key: failed tries}; {} when missing or broken."""
    value = files.read_json(_attempts_path(ctx), {})
    return {k: v for k, v in value.items()
            if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool)}


def note_try(ctx: Context, key: str, verdict: str) -> int:
    """Apply a `try_verdict` to `key` under `ctx.lock("attempts")`; returns the count now (0 after "clear")."""
    if verdict not in VERDICTS:
        raise ValueError(f"bad verdict: {verdict!r}")
    with ctx.lock("attempts"):
        counts = attempts(ctx)
        if verdict == "keep":
            return counts.get(key, 0)
        if verdict == "clear":
            if key not in counts:
                return 0
            del counts[key]
        else:
            counts[key] = counts.get(key, 0) + 1
        files.write_json(_attempts_path(ctx), counts)
        return counts.get(key, 0)


def set_tries(ctx: Context, key: str, n: int) -> None:
    """Set a key's count (the flows' own rules: S033's maximum, the unstuck run's `max - 1`); 0 or less clears."""
    if isinstance(n, bool) or not isinstance(n, int):
        raise ValueError("tries are a whole number")
    with ctx.lock("attempts"):
        counts = attempts(ctx)
        if n > 0:
            counts[key] = n
        else:
            counts.pop(key, None)
        files.write_json(_attempts_path(ctx), counts)


FELL_THROUGH = ("plan_check", "brief_check", "group_check", "fix_check", "final_check", "trial")


def holds_up(key: str) -> bool:
    """Whether a task whose tries are used up stays undone, so the user is told. An idea's guesses don't (`wishes:`): the
    idea goes on without them. A build's checks and its trial don't either: it goes on, and its report names the check."""
    if key.startswith("execute:"):
        return key.split(":")[-2] not in FELL_THROUGH
    return not key.startswith("wishes:")


# the runs that are about no app and no idea, by their attempts key, in plain words (Needs you and STATUS.md)
FAILED_WORDS: Mapping[str, str] = {
    "taste:": "Learning your taste",
    "learn:": "Looking at how you use your apps",
    "suggest:": "Looking for new ideas for the shelf",
    "suggest:asked": "Getting the ideas you asked for",
}


def failed_words(key: str, n: int) -> str | None:
    """"Learning your taste failed twice" for a key of `FAILED_WORDS`; None for any other task."""
    words = FAILED_WORDS.get(key)
    return None if words is None else f"{words} failed {'twice' if n == 2 else f'{n} times'}"


def exhausted(ctx: Context, key: str, max_attempts: int) -> bool:
    """True when the key has used all its tries: the queue stops planning it and Needs you says so."""
    return attempts(ctx).get(key, 0) >= max_attempts


# ---- the runs in flight ------------------------------------------------------------------------

def current_path(ctx: Context, lane: str) -> Path:
    """`state\\current_run.json` for the main lane, `state\\current_reply.json` for the reply lane."""
    if lane not in LANES:
        raise ValueError(f"bad lane: {lane!r}")
    return ctx.state / ("current_run.json" if lane == "main" else "current_reply.json")


def write_current(ctx: Context, lane: str, data: dict[str, Any]) -> None:
    """v1's fields (`pid`, `run_id`, `kind`, `title`, `work`, `phase`, `step`, `brief`, `log`, `started`,
    `model`) plus `app`, `target`, `cost_key` and `lane`; the lane's own file only."""
    if not isinstance(data, dict):
        raise ValueError("the current run is a dict")
    files.write_json(current_path(ctx, lane), data)


def read_current(ctx: Context, lane: str) -> dict[str, Any] | None:
    value = files.read_json(current_path(ctx, lane), None)
    return value if isinstance(value, dict) else None


def clear_current(ctx: Context, lane: str, run_id: str) -> None:
    """Remove the lane's file, but only if it still names `run_id` (a newer run's file stays)."""
    path = current_path(ctx, lane)
    cur = read_current(ctx, lane)
    if cur is not None and cur.get("run_id") == run_id:
        files.unlink(path)


def _within(path: str, root: Path) -> bool:
    """Whether `path` is `root` or in it, without regard to case."""
    try:
        parts, base = Path(path).resolve().parts, root.resolve().parts
    except (OSError, ValueError):
        return False
    return [p.casefold() for p in parts[:len(base)]] == [p.casefold() for p in base]


def live_on(ctx: Context, app: str, work: str | None = None) -> list[str]:
    """The ids of the live runs on `app`, in either lane: a run that names the app, or that reads in its copy or its
    records. With `work`, without the runs that name another piece of work."""
    found = []
    for lane in LANES:
        cur = read_current(ctx, lane)
        if cur is None:
            continue
        pid, run_id, reads = cur.get("pid"), cur.get("run_id"), cur.get("reads")
        if not isinstance(pid, int) or isinstance(pid, bool) or not 0 < pid < 2**31 or not files.pid_alive(pid):
            continue
        doing = cur.get("work")
        if work is not None and isinstance(doing, str) and doing.casefold() != work.casefold():
            continue
        folders = [cur.get("cwd"), *(reads if isinstance(reads, list) else [])]
        named = cur.get("app")
        if (isinstance(named, str) and named.casefold() == app.casefold()) or any(
                _within(folder, base / app) for folder in folders if isinstance(folder, str) and folder
                for base in (ctx.copies, ctx.projects_dir)):
            found.append(run_id if isinstance(run_id, str) else "")
    return found


def stop_live(ctx: Context, app: str, why: str, work: str | None = None) -> None:
    """Ask every live run on `app` (`live_on`) to stop: a stop file in the run's own files, which its watcher reads. Every run is
    tried; the first failure is raised after them."""
    failed: OSError | None = None
    for run_id in live_on(ctx, app, work):
        if not run_id:                                # no id of its own: nothing is written for it
            continue
        try:
            folder = files.safe(ctx.state, f"{RUN_FILES}/{run_id}")
            if folder.is_dir():
                files.write_text(folder / STOP_FILE, why)
        except files.UnsafePath:
            continue
        except OSError as err:
            failed = failed or err
    if failed is not None:
        raise failed
