"""Shared starts (G3 brief, step 26; SPEC 5.4). Model: v1's `idle_runner.step_base`, `settle_base`, `keep_bases_warm`,
`warm_base`, `same_settings` and `WARM_PROMPT`, and `lab.base_usable`, `lab.fork_changes`, `lab.brief_context`.

The steps of a brief group start as copies of one short run that read the brief and the files it lists (the user's
idea of 2026-12-05), so each step reads them from Claude's cache and not again. That first run is a **base**; it is saved
as `base_session` in the work's `item.json` (through `store.work.update_item`, under the item's lock) and its transcript
stays in Claude Code's own folders until the group ends. While its group waits, a **ping** (a copy that only replies "ok")
renews the cache (the user's choice of 2026-12-06).

Decisions (`base_usable`, `same_settings`) are pure: they take `now` and their inputs. A base run is kind `base` and cost
key `base`; a ping is kind `warm` and cost key `warm`; their records are made with `store.runs.record` and given back to
the pass, which stores them (a base's record goes before its step's, v1's "before"). `run` is the pass's way to start a
Claude run (a closure over `claude.run`); the tests give a fake. Only Claude steps get a shared start.

Times: the base's `created`, `used` and `last_step` are the real times of the runs (the clock of the PC), like the brief
file's modification time; the decisions compare them with `now`.
"""
from __future__ import annotations

import dataclasses
import re
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import Config
from ..store import runs, work as work_store
from ..store.files import read_text
from ..store.runs import LATEST, RunRecord
from ..store.work import Work
from . import activity, phases, usage
from .decide import Task
from .phases import RunResult, RunSpec
from .usage import Reading

if TYPE_CHECKING:
    from ..context import Context

WARM_PROMPT = "Reply with just the word ok. Don't read or write anything."       # v1's
BASE_WRAP_UP = "Quota wrap-up: stop now and reply with just the word stopped."   # v1's
WARM_WRAP_UP = "Stop now."                                                       # v1's
BASE_KEY = "base_session"
PROPOSAL_TOOLS = ["Read", "Glob", "Grep", "Write", "Edit"]    # v1's: a base and its ping have the step's tools
PING_FROM = 20 * 60             # a ping goes out in the last pass before the cache expires: the passes are 15 minutes apart
KEEP_AT_LEAST = 5 * 60          # no ping when the 5-hour window resets in less than this many seconds
MAX_CHANGED = 40                # changed files a copy's prompt lists
NO_CHANGES = "Nothing has changed since then."
GitFn = Callable[[Path, Sequence[str]], str | None]       # (folder, git arguments) -> stdout, None when git fails
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def git_output(cwd: Path, args: Sequence[str]) -> str | None:
    """The default `GitFn`: git's stdout in `cwd`, or None when it fails, isn't there or takes over a minute."""
    try:
        done = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=cwd, capture_output=True, timeout=60,
                              stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None


def _time(value: Any) -> float | None:
    """A time from item.json: a finite number (not a bool) in (0, LATEST], else None (RECIPE 8.1). The range is checked
    before the float is made, so a whole number too big for a float (10**400) is none, not an OverflowError (G3 check
    S10); NaN fails the comparison."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value <= LATEST:
        return None
    return float(value)


def _count(value: Any, default: int) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else default


def _minutes(cfg: Mapping[str, Any], key: str, default: float) -> float:
    """A number of the `[runs]` table that is finite and not negative, else v1's default."""
    runs_cfg = cfg.get("runs")
    value = runs_cfg.get(key) if isinstance(runs_cfg, Mapping) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1_000_000:
        return default
    return float(value)


def _limit(quota: Mapping[str, Any], key: str, default: float) -> float:
    """A percent of the `[quota]` table: a finite number (not a bool) in 0-1000, else v1's default."""
    value = quota.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= usage.MAX_UTIL:
        return default
    return float(value)


def _enabled(cfg: Mapping[str, Any]) -> bool:
    runs_cfg = cfg.get("runs")
    return not isinstance(runs_cfg, Mapping) or runs_cfg.get("base_conversation", True) is not False


def well_formed(base: Any) -> bool:
    """Silent question 1: a dict with a `brief` and a `model` (text), a session `id` and a finite `used` time. The id goes
    through `activity.SESSION_RE`, since it ends up in a path (question 2). Anything else is dropped, not repaired."""
    if not isinstance(base, Mapping):
        return False
    ident = base.get("id")
    return (isinstance(base.get("brief"), str) and isinstance(base.get("model"), str)
            and isinstance(ident, str) and activity.SESSION_RE.fullmatch(ident) is not None
            and _time(base.get("used")) is not None)


def base_usable(base: Mapping[str, Any] | None, brief: str, model: str, effort: str | None, now: float,
                idle_minutes: float, brief_changed: float | None = None, model_id: str | None = None) -> bool:
    """Can a step start as a copy of the saved base (item.json `base_session`)? Only for the brief it read, with the
    same model and effort (a cache belongs to one model), and only while its cache lives: a base unused for
    `idle_minutes` (the limit is exclusive), or older than its brief, is made again (R044). E67: when the version that
    would answer is known (`model_id`, or `model` is itself a full id), only a base that version made."""
    if not well_formed(base) or base is None:
        return False
    if base["brief"] != brief or base["model"] != model or base.get("effort") != effort:
        return False
    wanted = model_id or (model if model.startswith("claude-") else None)
    if wanted is not None and base.get("model_id") != wanted:
        return False
    if brief_changed is not None and brief_changed > (_time(base.get("created")) or 0.0):
        return False
    used = _time(base.get("used"))
    return used is not None and now - used < idle_minutes * 60


def same_settings(base: Mapping[str, Any], ubuntu: bool, network: Mapping[str, Any] | None, deny: list[str]) -> bool:
    """A base is copied only under the settings it was made with: the same side (Windows or Ubuntu), internet and deny
    rules. A base made before the work's rules changed may hold what the new rules forbid (a file it may no longer
    read), so it is made again (R047, R050)."""
    return (bool(base.get("ubuntu")) == ubuntu and (base.get("network") or {}) == (network or {})
            and list(base.get("deny") or []) == list(deny or []))


# ---- what a copy is told ------------------------------------------------------------------------

def _changed_files(code: Path, since: str, git: GitFn) -> list[str]:
    """The files of the code folder changed since commit `since` (the runner commits after every run), as paths from the
    work folder: `app\\src\\x.py`. A name with a backtick has it replaced, since the prompt puts names in backticks."""
    out = git(code, ["diff", "--name-only", since, "HEAD"])
    names = [n.strip() for n in out.splitlines()] if out is not None else []
    return [f"{code.name}\\" + n.replace("`", "'").replace("/", "\\") for n in names if n]


def fork_changes(work: Work, base: Mapping[str, Any], *, git: GitFn | None = None) -> str:
    """What changed since the base read its files, for the step run that copies it (R040): the reports written since
    (`steps\\NN-report.md` newer than the base) and the files of the code that changed since its commit; "Nothing has
    changed since then." when neither."""
    since = _time(base.get("created")) or 0.0
    steps = work.dir / "steps"
    reports: list[str] = []
    try:
        reports = sorted(p.name for p in steps.glob("*-report.md") if p.stat().st_mtime > since)    # real time: `created` is the PC's time.time()
    except OSError:
        pass
    commit = base.get("commit")
    changed = (_changed_files(work_store.workdir(work.dir, work.item), commit, git or git_output)
               if isinstance(commit, str) and re.fullmatch(r"[0-9a-fA-F]{4,64}", commit) else [])
    parts: list[str] = []
    if reports:
        parts.append("Steps were done since then: read their reports first ("
                     + ", ".join(f"`steps\\{r}`" for r in reports) + ").")
    if changed:
        shown = changed[:MAX_CHANGED]
        more = (f", and {len(changed) - len(shown)} more (see the reports)." if len(changed) > len(shown) else ".")
        parts.append("These files changed since then, so read again any of them you need before using "
                     "or editing it: " + ", ".join(f"`{f}`" for f in shown) + more)
    return " ".join(parts) or NO_CHANGES


def brief_context(work_dir: Path, first: int, last: int) -> str:
    """What a brief's steps need from PLAN.md and PROGRESS.md, so a run doesn't read them whole: the conventions, the shared
    design, the outline of its own steps, all steps at a glance and the notes for the next run (v1's `brief_context`)."""
    out: list[str] = []
    plan = read_text(work_dir / "PLAN.md", "") or ""
    progress_text = read_text(work_dir / work_store.PROGRESS, "") or ""
    for heading, body in work_store.md_sections(plan):
        m = re.match(r"Step (\d+)", heading)
        if heading.lower().startswith(("conventions", "shared design")) or (m and first <= int(m.group(1)) <= last):
            out.append(f"### From PLAN.md: {heading}\n\n{body}")
    steps = work_store.parse_progress(progress_text).steps if progress_text else []
    if steps:
        out.append("### All steps at a glance (from PROGRESS.md)\n\n" + "\n".join(
            f"- [{'x' if s.done else ' '}] {s.n:02d} {work_store.step_title(s.text)}" for s in steps))
    for heading, body in work_store.md_sections(progress_text):
        if heading.lower().startswith("notes for the next run") and body:
            out.append(f"### From PROGRESS.md: Notes for the next run\n\n{body}")
    return "\n\n".join(out) if out else "(PLAN.md and PROGRESS.md are missing; read the files in this folder.)"


def _group(brief: str) -> tuple[int, int]:
    """(first, last) step of a brief file's name, (0, 0) for a name that isn't one."""
    m = work_store.BRIEF_RE.fullmatch(brief) if isinstance(brief, str) else None
    return (int(m.group(1)), int(m.group(2) or m.group(1))) if m else (0, 0)


def _default_rules(ctx: Context) -> str:
    return (ctx.code / "prompts" / "rules_exec.md").read_text(encoding="utf-8").strip() + phases.app_principles(ctx)


def _record(res: RunResult, *, kind: str, title: str, task_target: str, work: Work, phase: str, ok: bool, note: str,
            spec: RunSpec, reply_width: int, stderr_width: int) -> RunRecord:
    """The run's record, with v1's fields (`sandbox_enabled`, `denials`, `exit_code`, `reply`, `stderr`)."""
    return runs.record(
        id=res.run_id, kind=kind, title=title, target=task_target, app=work.app, work=work.id, phase=phase,
        cost_key=kind, lane="main", ok=ok, note=note, stop=res.stop, started=res.started, ended=res.ended,
        usage_before=res.usage_before, usage_after=res.usage_after, cost_usd=res.cost_usd, model=spec.model,
        model_id=res.model_id, program=res.program, effort=spec.effort, player="claude", log=res.log or None, sandbox_enabled=res.sandbox_enabled,
        denials=len(res.denials), ubuntu=res.ubuntu, exit_code=res.exit_code, reply=res.reply[:reply_width],
        stderr=res.stderr[-stderr_width:])


def _other_model(base: Mapping[str, Any], result: RunResult) -> bool:
    """E67: a different model answered than the one that made the base, whose cache it therefore isn't. A base made before
    ids were kept is left to `base_usable`."""
    made = base.get("model_id")
    return isinstance(made, str) and result.model_id is not None and result.model_id != made


def _drop(ctx: Context, work: Work, base: Any, roots: Sequence[Path] | None) -> None:
    """Delete the base's transcript (v2's own folders only) and take `base_session` out of `item.json`."""
    ident = base.get("id") if isinstance(base, Mapping) else None
    if isinstance(ident, str) and ident:
        activity.drop_transcript(ctx, ident, roots)
    work_store.update_item(ctx, work.app, work.id, {}, drop=[BASE_KEY])


# ---- the step's base ----------------------------------------------------------------------------

def step_base(ctx: Context, task: Task, work: Work, spec: RunSpec, brief: str, cfg: Config, *,
              run: Callable[[RunSpec], RunResult], now: float, git: GitFn | None = None,
              roots: Sequence[Path] | None = None, rules: str | None = None,
              ) -> tuple[dict[str, Any] | None, RunRecord | None]:
    """The base a step starts as a copy of: the saved one while its cache lives, else a new short run that reads the brief
    and its "Read first" files and replies "ready". Returns (the base, the base run's record if one ran).

    `spec` is the step's own run spec: the base has its tools, model, effort, side (Windows or Ubuntu), network, deny and
    protected rules, so the copy reads it from the cache (R046), with the shell off and nothing writable. `rules` is the
    rules text of the step's run (with its commands section when it has one); by default `rules_exec.md`.

    No base (None, None) when `[runs] base_conversation` is off, for a step that isn't Claude's, for a brief that isn't a
    file here, and with one step left (R045). A base cut short (quota, the user) is not saved: (None, record) with a stop
    that isn't "finished", and the step waits for the next pass, which is not a failed try (R043). A base that ran but saved
    no conversation is (None, record) with a "finished" stop: the step runs without one. So is one whose app became strict
    while it ran, or whose rules can't be read any more: its conversation goes."""
    if not _enabled(cfg) or task.player != "claude":
        return None, None
    brief_file = work.dir / "steps" / brief
    if work_store.BRIEF_RE.fullmatch(brief) is None or not brief_file.is_file():
        return None, None
    item = work_store.load_item(work.dir) or work.item
    old = item.get(BASE_KEY)
    try:
        brief_changed = brief_file.stat().st_mtime      # real time: compared with the base's `created`, the PC's own time
    except OSError:
        return None, None
    if (base_usable(old, brief, spec.model, spec.effort, now, _minutes(cfg, "base_idle_minutes", 55.0), brief_changed,
                    model_id=runs.latest_model_id(ctx, spec.model, ubuntu=spec.ubuntu))
            and same_settings(old or {}, spec.ubuntu, spec.network, spec.deny)
            and activity.saved_transcripts(ctx, str((old or {}).get("id")), roots)):
        return dict(old or {}), None
    if old is not None:
        _drop(ctx, work, old, roots)
    if len(work_store.steps_of_brief(work.dir, brief)) < 2:
        return None, None
    first, last = _group(brief)
    steps_label = f"steps {first:02d} to {last:02d}" if last > first else f"step {first:02d}"
    title = task.title.rsplit(": ", 1)[0] + f": shared start for steps {first:02d}-{last:02d}"
    code = work_store.workdir(work.dir, work.item)
    git_fn = git or git_output
    commit = (git_fn(code, ["rev-parse", "HEAD"]) or "").strip()
    repo = work.item.get("kind") == "repo"
    note = (f" (a copy of {work.item.get('project')} at commit {str(work.item.get('base_commit'))[:10]}, tracked "
            "files only)" if repo else " (a new app)")
    prompt = phases.render_prompt(
        ctx, "execute_base.md", date=_date(now), slug=work.id, workdir=code.name, workdir_note=note,
        rules=rules if rules is not None else _default_rules(ctx), brief=brief, steps_label=steps_label,
        context=brief_context(work.dir, first, last))
    base_spec = dataclasses.replace(
        spec, kind="base", prompt=prompt, tools=list(spec.tools), writable=[], wrap_up_writable=[],
        wrap_up_message=BASE_WRAP_UP, deny=list(spec.deny), protected=list(spec.protected), allow=list(spec.allow),
        shell_allow=list(spec.shell_allow), add_dirs=list(spec.add_dirs), network=dict(spec.network),
        persist=True, resume=None, shell=False, lane="main", emulator=False,
        meta={"title": title, "app": work.app, "work": work.id, "phase": "base", "step": first, "brief": brief,
              "cost_key": "base", "player": "claude"})
    from ..flows import reads                       # only here: it reads the engine, which knows no flow otherwise
    was_strict = reads.strict_app(ctx, work.app)
    res = run(base_spec)
    ok = (res.stop == "finished" and res.exit_code == 0 and bool(res.session_id)
          and bool(activity.saved_transcripts(ctx, res.session_id, roots)))
    base: dict[str, Any] | None = None
    if ok:
        base = {"id": res.session_id, "brief": brief, "model": spec.model, "effort": spec.effort, "commit": commit,
                "created": res.started, "used": res.ended, "last_step": res.ended, "steps": [], "pings": 0}
        if res.model_id is not None:
            base["model_id"] = res.model_id
        if spec.ubuntu:
            base.update(ubuntu=True, network=dict(spec.network))
        if spec.deny:
            base["deny"] = list(spec.deny)
        work_store.update_item(ctx, work.app, work.id, {BASE_KEY: base})
        if not was_strict and reads.strict_app(ctx, work.app):      # Strict on, pressed as the run ended, found none
            _drop(ctx, work, base, roots)
            base = None
    elif res.session_id:
        activity.drop_transcript(ctx, res.session_id, roots)
    dropped = ok and base is None
    ok = ok and not dropped
    why = "" if ok else ("the app became strict meanwhile, so it isn't kept; the step runs without one" if dropped
                         else "cut short; the step waits for the next pass" if not res.stop.startswith("finished")
                         else "no base conversation saved; the step runs without one")
    record = _record(res, kind="base", title=title, task_target=task.target, work=work, phase="base", ok=ok, note=why,
                     spec=spec, reply_width=200, stderr_width=500)
    return base, record


def _date(now: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(now))


def _still_held(work: Work, base: dict[str, Any]) -> bool:
    """Whether the work item still holds this shared start. A privacy switch drops it while a copy of it runs, and
    what was dropped is not written back."""
    held = (work_store.load_item(work.dir) or {}).get(BASE_KEY)
    return isinstance(held, dict) and held.get("id") == base.get("id")


def settle_base(ctx: Context, work: Work, base: dict[str, Any], result: RunResult, copy_failed: bool, *,
                roots: Sequence[Path] | None = None) -> None:
    """After a step that copied the base: its cache was just used, so the base lives on, unless the copy failed or no step
    of its brief is left; then its transcript is dropped and `base_session` removed (R041). Settling the same step run
    twice keeps one entry for it (question 4)."""
    brief = base.get("brief")
    if not _still_held(work, base):
        activity.drop_transcript(ctx, str(base.get("id")), roots)
        return
    if (copy_failed or _other_model(base, result) or not isinstance(brief, str)
            or not work_store.steps_of_brief(work.dir, brief)):
        _drop(ctx, work, base, roots)
        return
    kept = dict(base)
    ended = _time(result.ended)
    if ended is not None:
        kept["used"] = kept["last_step"] = ended
    done = [s for s in kept.get("steps") or [] if isinstance(s, str)]
    if result.run_id not in done:
        done.append(result.run_id)
    kept["steps"] = done
    work_store.update_item(ctx, work.app, work.id, {BASE_KEY: kept})


# ---- keeping it warm ----------------------------------------------------------------------------

def warm_base(ctx: Context, work: Work, base: dict[str, Any], cfg: Config, *,
              run: Callable[[RunSpec], RunResult], title: str, roots: Sequence[Path] | None = None,
              check: Callable[[RunSpec], str | None] | None = None) -> RunRecord | None:
    """One keep-warm copy of a shared start: it replies "ok", reads and writes nothing, and runs where its base was made, with
    the base's model, effort, network and deny rules (R048, R050). It counts a ping and renews `used`, not `last_step`. A
    copy that can't start drops the base, to be made again later (R049). `check` is asked first, as before every run: a
    problem sends nothing and leaves the base, and there is no record (None)."""
    first, last = _group(str(base.get("brief")))
    title = f"{title}: keep the shared start for steps {first:02d}-{last:02d} warm"
    ubuntu = bool(base.get("ubuntu"))      # a copy runs where its base was made, with the same settings
    code = work_store.workdir(work.dir, work.item)
    network = base.get("network")
    spec = RunSpec(
        kind="warm", prompt=WARM_PROMPT, cwd=work.dir, tools=PROPOSAL_TOOLS + (["Bash"] if ubuntu else []),
        model=str(base["model"]), effort=base.get("effort") if isinstance(base.get("effort"), str) else None,
        writable=[], wrap_up_writable=[], wrap_up_message=WARM_WRAP_UP,
        deny=[str(d) for d in base.get("deny") or []], protected=phases.protected(work.dir, code),
        meta={"title": title, "app": work.app, "work": work.id, "phase": "warm", "step": first,
              "brief": base.get("brief"), "cost_key": "warm", "player": "claude"},
        resume=str(base["id"]), ubuntu=ubuntu, network=dict(network) if isinstance(network, Mapping) else {})
    if check is not None and (problem := check(spec)):
        ctx.log.info("%s: not sent, %s", title, problem)
        return None
    try:
        res = run(spec)
    except phases.CantStart as err:             # one app that can't be set up doesn't stop the other works' pings
        ctx.log.info("%s: not sent, %s", title, err)
        return None
    ok = res.stop == "finished" and bool(res.session_id)
    other = ok and _other_model(base, res)
    if not _still_held(work, base):
        activity.drop_transcript(ctx, str(base.get("id")), roots)
        if res.session_id and res.session_id != base.get("id"):
            activity.drop_transcript(ctx, res.session_id, roots)
    elif ok and not other:
        renewed = dict(base)
        renewed["used"] = _time(res.ended) or base["used"]
        renewed["pings"] = _count(base.get("pings"), 0) + 1
        work_store.update_item(ctx, work.app, work.id, {BASE_KEY: renewed})
    else:
        _drop(ctx, work, base, roots)
        if res.session_id and res.session_id != base.get("id"):
            activity.drop_transcript(ctx, res.session_id, roots)
    note = ("another model answered; the shared start will be rebuilt" if other
            else "" if ok else "the shared start couldn't be copied; it will be rebuilt")
    return _record(res, kind="warm", title=title, task_target="", work=work, phase="warm", ok=ok, note=note, spec=spec,
                   reply_width=100, stderr_width=300)


def keep_warm(ctx: Context, cfg: Config, reading: Reading | None, *, run: Callable[[RunSpec], RunResult], now: float,
              titles: Mapping[str, str],
              settings_of: Callable[[Context, Work], tuple[bool, dict[str, Any], list[str]]] | None = None,
              roots: Sequence[Path] | None = None,
              check: Callable[[RunSpec], str | None] | None = None) -> list[RunRecord]:
    """Keep each saved shared start's cache alive while its group waits (SPEC 5.4; the user's choice of 2026-12-06): on the
    night of 2026-12-05 the pace line split the work into bursts about two hours apart, so 6 shared starts were built for 11
    steps. A ping goes out in the pass before the base would expire (unused for 35 to 55 minutes), only inside a running
    5-hour window (it must never open one), never at or above the wrap-up level or the weekly ceiling, and only for
    `base_keep_warm_hours` after the group's last step. Returns the records of the pings sent (Q064, R048).

    `settings_of(ctx, work)` is the flow's: (would a step of this work run in Ubuntu with commands now, its network, its deny
    rules). A base made under other settings is dropped, not kept warm (R050); without it nothing is checked. `titles` maps a
    work's proposal name, id or app to its title, in that order."""
    if not _enabled(cfg):
        return []
    found = cfg.get("quota")
    quota: Mapping[str, Any] = found if isinstance(found, Mapping) else {}
    five = usage.fresh(reading.five_hour if reading else None, now)
    seven = usage.fresh(reading.seven_day if reading else None, now)
    wrap_up = _limit(quota, "wrap_up_at", 85.0)
    ceiling = _limit(quota, "weekly_ceiling", 98.0)
    if (five is None or five.resets_at - now < KEEP_AT_LEAST or five.util >= wrap_up
            or (seven is not None and seven.util >= ceiling)):
        return []
    idle = _minutes(cfg, "base_idle_minutes", 55.0) * 60
    keep_for = _minutes(cfg, "base_keep_warm_hours", 4.0) * 3600
    records: list[RunRecord] = []
    for work in work_store.all_work(ctx):
        base = work.item.get(BASE_KEY)
        if base is None:
            continue
        if not well_formed(base):
            _drop(ctx, work, base, roots)
            continue
        age = now - float(_time(base["used"]) or 0.0)
        if not idle - PING_FROM <= age < idle:        # the passes are 15 minutes apart: the last one in time
            continue
        if now - float(_time(base.get("last_step")) or _time(base.get("created")) or 0.0) > keep_for:
            continue
        if (work.progress is None or work.progress.state != "ACTIVE"
                or not work_store.steps_of_brief(work.dir, base["brief"])):
            continue
        if settings_of is not None:
            commands, network, deny = settings_of(ctx, work)
            ubuntu = bool(base.get("ubuntu")) and commands
            if not same_settings(base, ubuntu, network if ubuntu else {}, deny):
                _drop(ctx, work, base, roots)         # the work's rules changed: no use keeping it
                continue
        title = titles.get(str(work.item.get("proposal")), "") or titles.get(work.id, "") or titles.get(work.app, "") or work.id
        record = warm_base(ctx, work, base, cfg, run=run, title=title, roots=roots, check=check)
        if record is not None:
            records.append(record)
    return records
