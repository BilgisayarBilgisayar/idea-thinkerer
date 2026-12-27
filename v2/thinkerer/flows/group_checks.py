"""The group check and its fix (G6 brief, step 118; SPEC 5.5; E38, E51, E52). A group is checked by the other family from
its builder before the next group's brief; what it finds is fixed by the builder's family, gated, and after a must looked at
once more (RECIPE 4.2, 7). Where a check stands is read from its file (`steps\\NN-MM-check.md`) and `item.json`'s `checks`,
`owed` and `unchecked`; one whose turns are over is marked `done` there.

A fix that isn't green, or didn't finish, is put back: only what the run itself changed or made, so a file that lay in the
code folder before (tracked and changed, not tracked, or ignored) is as it was. The parts only read."""
from __future__ import annotations

import os
import re
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import Config
from ..engine import phases, queue, quota, usage, wsl
from ..engine.decide import Task
from ..engine.phases import RunResult, RunSetup, Settled
from ..store import files, history, runs, timeline
from ..store import work as work_store
from ..store.check_text import (Answer, Finding, Section, answer_line, answers, answers_in, findings, insisted, kind_of,
                                rulings, sections_of, settled, since, unread)
from ..store.work import Work
from . import approval, briefs, checks, gates, guide, putback, work_runs
from .work_runs import Wait, bytes_of, code_of, rows, table, text_of

if TYPE_CHECKING:
    from ..context import Context

BUDGET = 400_000                     # bytes of diff a check is given in one run
MOST_READ = 1_000_000                # a bigger file is not looked into for a test's name
NO_GIT = "The code folder has no history of its own, so a fix there couldn't be put back."
FIX_WRAP_UP = "Quota wrap-up: stop working now. An unfinished fix is put back, so there is nothing to write down."

_TEST_NAME = re.compile(r"\b(?:test_\w+|test[A-Z0-9]\w*|Test[A-Z_0-9]\w*|\w+_test|\w+Test)\b")
_QUOTED = re.compile(r"`([^`\n]{5,80})`|\"([^\"\n]{5,80})\"")


# ---- which answers are good ------------------------------------------------------------------

class _Code:
    """The files of the code folder a test's name is looked for in: what git tracks, else what lies there."""

    def __init__(self, code: Path) -> None:
        self.code = code
        self._texts: list[tuple[str, str]] | None = None

    def _names(self) -> Iterable[str]:
        if (self.code / ".git").is_dir():
            return _split(history.output(self.code, "ls-files", "-z"))
        skip = {p.rstrip("/") for p in approval.PACKAGE_EXCLUDES if p.endswith("/")} | {".git"}
        out = []
        for here, folders, names in os.walk(self.code):
            folders[:] = [d for d in folders if d not in skip]
            out += [Path(here, n).relative_to(self.code).as_posix() for n in names if not n.endswith(".pyc")]
        return out

    def texts(self) -> list[tuple[str, str]]:
        if self._texts is None:
            self._texts = []
            for name in self._names():
                path = self.code / name
                try:
                    if not files.is_link(path) and path.is_file() and path.stat().st_size <= MOST_READ:
                        self._texts.append((name, files.read_bytes(path).decode("utf-8", "replace")))
                except OSError:
                    continue
        return self._texts

    def holds(self, name: str, tests_only: bool) -> bool:
        word = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)")
        return any(word.search(text) for where, text in self.texts()
                   if not tests_only or "test" in where.lower() or "spec" in where.lower() or "#[test]" in text)


def _good(answer: Answer, code: _Code) -> bool:
    """E51: "fixed" names a test that is there, "not a problem" gives a reason."""
    if answer.how == "not_a_problem":
        found = answer_line(answer.text)
        reason = re.sub(r"(?i)^\W*because\b", "", found[2] if found else "")
        return bool(re.search(r"[^\W\d_]{2,}", reason))
    return any(code.holds(name, False) for name in _TEST_NAME.findall(answer.text)) \
        or any(code.holds(a or b, True) for a, b in _QUOTED.findall(answer.text))


def _good_ids(sections: Sequence[Section], code: _Code) -> set[str]:
    return {a.id for a in answers_in(sections) if _good(a, code)}


# ---- where a check stands --------------------------------------------------------------------

def _split(out: bytes) -> list[str]:
    return [name for name in out.decode("utf-8", "replace").split("\0") if name]


def _name(work: Work, group: briefs.Group) -> str:
    """The name of the group's check file, after its brief's."""
    brief = work_store.briefs_written(work.dir).get(group.first) \
        or work_store.brief_path(work.dir, group.first, group.last).name
    return brief.removesuffix("-brief.md") + "-check.md"


def _label(group: briefs.Group) -> str:
    return f"step {group.first:02d}" if group.last == group.first else f"steps {group.first:02d} to {group.last:02d}"


def unanswered(work_dir: Path, first: int) -> list[Finding]:
    """The musts and shoulds of the check of the group that starts at step `first` without a good answer."""
    steps = work_dir / "steps"
    path = next(iter(sorted(steps.glob(f"{first:02d}-*check.md"))), None)
    if path is None:
        return []
    text = text_of(files.read_bytes(path))
    good = _good_ids(sections_of(text), _Code(work_store.workdir(work_dir, work_store.load_item(work_dir) or {})))
    return [f for f in findings(text) or [] if f.weight != "nit" and f.id not in good]


def _entry(work: Work, key: str) -> dict[str, Any]:
    value = table(work.item, "checks").get(key)
    return value if isinstance(value, dict) else {}


def _made(work: Work, key: str) -> bool:
    return _entry(work, key).get("by") in queue.NAMES


def _given_up(work: Work) -> set[str]:
    return {str(row.get("key")) for row in rows(work.item, "unchecked")}


def _todo(work: Work, number: str, text: str) -> list[Finding]:
    """What the planner sided with the checker on and has no answer yet."""
    sections = sections_of(text)
    said = settled(sections)
    done = _good_ids(since(sections, "settled", last=True), _Code(code_of(work)))
    asked = [f for f in insisted(text) if f.id in said and said[f.id][0] and f.id not in done]
    if f"should-{number}" in _given_up(work):
        asked = [f for f in asked if f.weight == "must"]
    return [replace(f, text=said[f.id][1]) for f in asked]


def _unsafe(work: Work, text: str) -> list[Finding]:
    """What is about safety, still asked for, and not fixed after the fix check (with a test, as everywhere)."""
    code = _Code(code_of(work))
    fixed = {a.id for a in answers_in(since(sections_of(text), "fix")) if a.how == "fixed" and _good(a, code)}
    return [f for f in insisted(text) if f.safety and f.id not in fixed]


def _unsettled(text: str) -> list[Finding]:
    """What is insisted on, isn't about safety and the planner hasn't decided."""
    original = {f.id for f in findings(text) or []}
    decided = settled(sections_of(text))
    return [f for f in insisted(text) if not f.safety and f.id in original and f.id not in decided]


def _open(work: Work, number: str, text: str) -> list[Finding]:
    """The musts and shoulds of the check that the fix still has to answer."""
    good = _good_ids(sections_of(text), _Code(code_of(work)))
    waived = f"should-{number}" in _given_up(work)
    return [f for f in findings(text) or []
            if f.weight != "nit" and f.id not in good and not (waived and f.weight == "should")]


def state(work: Work, group: briefs.Group) -> str:
    """"" (the group has no check of its own), "check", "fix", "fix_check", "safety_fix", "settle" or "done"."""
    steps = work.progress.steps if work.progress else []
    if group.look or group.steps or not steps or group.last >= max(s.n for s in steps):
        return ""                               # not built, a Look group or the last: the final check's (step 47)
    number = f"{group.first:02d}"
    entry, given_up = _entry(work, f"group-{number}"), _given_up(work)
    if f"group-{number}" in given_up or entry.get("by") in ("skipped", "owed"):
        return "done"
    text = text_of(bytes_of(work.dir / "steps" / _name(work, group)))
    found = findings(text)
    if not entry.get("by") or found is None:
        return "check"
    follow_up = f"unread-{number}"
    if unread(text) and not entry.get("unread_done") and follow_up not in given_up \
            and follow_up not in table(work.item, "checks"):
        return "check"
    sections = sections_of(text)
    musts = {f.id for f in found if f.weight == "must"}
    ruled = {name for block, _word in rulings(sections) for name in block[0]}
    fix = f"fix-{number}"
    if not (_made(work, fix) or (since(sections, "fix") and musts <= ruled)):
        if _entry(work, fix).get("by") in ("skipped", "owed") or fix in given_up:
            return "done"
        if _open(work, number, text):
            return "fix"
        return "fix_check" if musts else "done"
    if _unsafe(work, text):
        return "safety_fix"
    if _unsettled(text) and f"settle-{number}" not in given_up:
        return "settle"
    return "fix" if _todo(work, number, text) else "done"


# ---- the parts -------------------------------------------------------------------------------

def _task(ctx: Context, cfg: Config, work: Work, group: briefs.Group, phase: str, what: str, **data: Any) -> Task:
    return work_runs.task(ctx, cfg, work_runs.build_of(ctx, work), phase, f"{what} {_label(group)}", step=group.first,
                          group=group, check=_name(work, group), **data)


def _stuck(work: Work, group: briefs.Group, at: str) -> Wait | None:
    """The fix had its tries: a must waits for the user (E51), a should doesn't."""
    number = f"{group.first:02d}"
    text = text_of(bytes_of(work.dir / "steps" / _name(work, group)))
    if at == "safety_fix":
        what, held = "the safety fix of", _unsafe(work, text)
    else:
        fix = _made(work, f"fix-{number}") or bool(since(sections_of(text), "fix"))
        asked = _todo(work, number, text) if fix else _open(work, number, text)
        what, held = "the fix of", [f for f in asked if f.weight == "must"]
    if not held:
        return None
    said = " ".join(held[0].text.split())[:200]
    return Wait("failed_twice", {"what": f"{what} what the check of {_label(group)} found ({held[0].id}: {said})"})


def _turn(ctx: Context, cfg: Config, work: Work, group: briefs.Group) -> Task | Wait | None:
    if putback.owner(work) == _owner(group):        # what lies there is half a fix, until `upkeep` has put it back
        return Wait("building")
    at = state(work, group)
    if at in ("", "done"):
        return None
    if at == "fix" or at == "safety_fix":
        phase = "safety_fix" if at == "safety_fix" else "group_fix"
        if work_runs.used_up(ctx, cfg, work, phase, group.first):
            return _stuck(work, group, at)
        return _task(ctx, cfg, work, group, phase, "fix what the check found in")
    phase, what = {"check": ("group_check", "check"), "fix_check": ("fix_check", "check the fix of"),
                   "settle": ("settle_calls", "settle the check of")}[at]
    if work_runs.used_up(ctx, cfg, work, phase, group.first):
        return None
    data = {"unread": _made(work, f"group-{group.first:02d}")
            and findings(text_of(bytes_of(work.dir / "steps" / _name(work, group)))) is not None} if at == "check" else {}
    return _task(ctx, cfg, work, group, phase, what, **data)


def group_part(ctx: Context, cfg: Config, work: Work) -> Task | Wait | None:
    """E38, E51: each check that has begun and isn't over, and that of the group built last while the next one has no
    brief yet."""
    if work.progress is None or work.progress.state == "BLOCKED":
        return None
    upcoming = briefs.next_group(work)
    last = None
    if upcoming and upcoming.first not in work_store.briefs_written(work.dir):
        last = briefs.previous(work, upcoming)
    for group in briefs.groups(work):
        key = f"group-{group.first:02d}"
        if not _entry(work, key).get("done") and (_made(work, key) or group == last):
            if (got := _turn(ctx, cfg, work, group)) is not None:
                return got
    return None


def _week_left(ctx: Context, cfg: Config, writer: Any) -> bool:
    """Whether the family that checks what `writer` wrote has week left, by the saved readings (no program is asked). A
    5-hour limit is waited out, so it doesn't count."""
    now = ctx.clock()
    if writer == "gemini":
        reading = usage.load(ctx.state)
        week = usage.fresh(reading.seven_day, now) if reading else None
        return not (week and week.util >= cfg["quota"]["weekly_ceiling"])
    saved = quota.fresh_quota(ctx.state, now, lambda: None)
    why = quota.quota_gate(quota.group_of(saved, "gemini"), quota.player_limits(cfg, ctx.settings, "gemini", now), now,
                           "Gemini")
    if why is None or "5-hour" in why:
        return True
    return saved is None and (ctx.state / "gemini_usage.json").is_file()    # over a week old: that week is over


def owed_plan_part(ctx: Context, cfg: Config, work: Work) -> Task | None:
    """An owed plan check, while no step is done and the guide book isn't approved (RECIPE 7.5)."""
    if work.progress is None or work.progress.state == "BLOCKED" or any(s.done for s in work.progress.steps) \
            or not any(r.get("key") == "plan" for r in rows(work.item, "owed")) \
            or guide.state(work.dir) == "ok" or work_store.briefs_written(work.dir) \
            or work_runs.used_up(ctx, cfg, work, "plan_check") \
            or not _week_left(ctx, cfg, table(work.item, "written_by").get("plan")):
        return None
    return work_runs.task(ctx, cfg, work_runs.build_of(ctx, work), "plan_check", "check the plan")


def owed_part(ctx: Context, cfg: Config, work: Work) -> Task | Wait | None:
    """E52: what `owed` says, as soon as its family can. An owed plan or brief check waits for the next group check once
    the guide book is approved."""
    if work.progress is None or work.progress.state == "BLOCKED":
        return None
    if got := owed_plan_part(ctx, cfg, work):
        return got
    groups = {g.first: g for g in briefs.groups(work)}
    owed = [str(r.get("key")).partition("-") for r in rows(work.item, "owed")]
    for number, kind in sorted((int(n), kind) for kind, _, n in owed if n.isdigit() and kind in ("group", "fix", "unread")):
        group = groups.get(number)
        if group is None:
            continue
        # a follow-up adds findings, so it comes before the fix check or not at all
        if kind == "unread" and since(sections_of(text_of(bytes_of(work.dir / "steps" / _name(work, group)))), "fix"):
            continue
        phase = "fix_check" if kind == "fix" else "group_check"
        if work_runs.used_up(ctx, cfg, work, phase, number) \
                or not _week_left(ctx, cfg, table(work.item, "family").get(f"{number:02d}")):
            continue
        data = {"unread": kind == "unread"} if phase == "group_check" else {}
        return _task(ctx, cfg, work, group, phase, "check the fix of" if kind == "fix" else "check", **data)
    return None


# ---- what a run is given ---------------------------------------------------------------------

def _diff(code: Path, since: str, names: Sequence[str]) -> list[tuple[bytes, list[str]]]:
    """The diff of `names` since `since` in two parts of at most `BUDGET`, each with what isn't in it."""
    parts: list[list[bytes]] = [[], []]
    sizes = [0, 0]
    inside: list[set[str]] = [set(), set()]
    for name in names:
        if min(sizes) > BUDGET - 1000:
            break
        text = history.output(code, "diff", "--no-renames", "--no-ext-diff", "--no-textconv", since, "HEAD", "--",
                              f":(literal){name}")
        if len(text) > BUDGET // 2:
            text = text[:BUDGET // 2] + b"\n[cut here: read the file itself]\n"
        for n in (0, 1):
            if sizes[n] + len(text) <= BUDGET:
                parts[n].append(text)
                sizes[n] += len(text)
                inside[n].add(name)
                break
    return [(b"".join(parts[n]), [name for name in names if name not in inside[n]]) for n in (0, 1)]


def _write_changes(ctx: Context, work: Work, code: Path, since: str, name: str, *, rest: bool = False) -> None:
    """`.check\\<name>`, and for the check `.check\\log.txt`: the commits and the diff since `since`, since a check has no
    shell. What doesn't fit is named. `rest`: the part the first run didn't get."""
    folder = work.dir / ".check"
    if not (code / ".git").is_dir():
        files.write_text(folder / name, "The code folder has no history: read the files themselves.\n")
        return
    log = history.output(code, "log", "--date=short", "--format=%h %ad %s",
                         "HEAD" if since == gates.EMPTY_TREE else f"{since}..HEAD")
    changed = _split(history.output(code, "diff", "--name-only", "-z", "--no-renames", since, "HEAD"))
    parts = _diff(code, since, changed)
    text, left = parts[1] if rest and parts[1][0] else parts[0]
    files.write_bytes(folder / name, text + (f"# Not in this file: {', '.join(left)}\n" if left else "").encode())
    files.write_bytes(folder / "log.txt", log)


def _since(work: Work, first: int) -> str:
    """The commit of the latest group check before this group's, else where the scans start."""
    made = [(int(key[6:]), str(entry.get("commit"))) for key, entry in table(work.item, "checks").items()
            if key.startswith("group-") and key[6:].isdigit() and isinstance(entry, dict)
            and re.fullmatch(r"[0-9a-f]{40,64}", str(entry.get("commit")))]
    return max((m for m in made if m[0] < first), default=(0, gates.since_of(work.item)))[1]


def _check_path(ctx: Context, task: Task) -> Path:
    return work_store.work_dir(ctx, task.app or "", task.work or "") / "steps" / str(task.data["check"])


def _files(ctx: Context, task: Task) -> list[str]:
    path = _check_path(ctx, task)
    if task.phase in ("group_fix", "safety_fix"):
        work = work_runs.now(ctx, task)
        return [str(code_of(work) / "*"), str(path)]
    return [str(path)]


def _setup(ctx: Context, task: Task) -> RunSetup:
    """A check's run has no shell: the changes are written out for it. It may write the check's file only."""
    work = work_runs.now(ctx, task)
    ready = work_runs.setup(ctx, task)
    code, group = code_of(work), task.data["group"]
    if task.phase == "group_check":
        _write_changes(ctx, work, code, _since(work, group.first), "diff.patch", rest=bool(task.data.get("unread")))
    elif task.phase == "fix_check":
        commit = _entry(work, f"group-{group.first:02d}").get("commit")
        _write_changes(ctx, work, code, str(commit or _since(work, group.first)), "fix.patch")
    task.data.update(before=bytes_of(_check_path(ctx, task)), head=putback.head(code))
    return replace(ready, wrap_up_message=checks.WRAP_UP)


# ---- the fix run -----------------------------------------------------------------------------

def _asked(work: Work, group: briefs.Group, phase: str) -> tuple[list[Finding], str]:
    """(what the fix run has to answer, the section its answers come after: "" for any)."""
    number = f"{group.first:02d}"
    text = text_of(bytes_of(work.dir / "steps" / _name(work, group)))
    if phase == "safety_fix":
        return _unsafe(work, text), "fix"
    if _made(work, f"fix-{number}") or since(sections_of(text), "fix"):
        return _todo(work, number, text), "settled"
    return _open(work, number, text), ""


def _owner(group: briefs.Group) -> str:
    return f"fix-{group.first:02d}"


def upkeep(ctx: Context) -> None:
    """A fix that a power cut ended goes back, its answers too, before anyone reads them as given."""
    failed: Exception | None = None
    for build in work_runs.builds(ctx):
        if putback.owner(build.work).startswith("fix-"):
            try:
                putback.recover(ctx, build.work, code_of(build.work))
            except Exception as err:
                ctx.log.exception("%s/%s: a fix that was cut off couldn't be put back", build.work.app, build.work.id)
                failed = err
    if failed:
        raise failed                    # so that the pass names it


def _fix_setup(ctx: Context, task: Task) -> RunSetup:
    """A fix has commands in the sandbox. What lies in the code folder before it is kept, to tell what the run did."""
    work = work_runs.now(ctx, task)
    code = code_of(work)
    if (code / ".git").is_dir():
        putback.recover(ctx, work, code)
    ready = work_runs.setup(ctx, task, commands=True)
    if not (code / ".git").is_dir():
        raise work_runs.NotNow(NO_GIT)
    task.data["gates_ok"] = gates.ready(ctx, work)
    task.data["asked"], task.data["after"] = _asked(work, task.data["group"], task.phase or "")
    try:
        task.data["was"] = putback.begin(work, code, _owner(task.data["group"]), (f"steps/{task.data['check']}",))
    except OSError as err:
        raise work_runs.NotNow(f"The code folder can't be read ({type(err).__name__}).") from err
    task.data["before"] = bytes_of(_check_path(ctx, task))
    return replace(ready, wrap_up_message=FIX_WRAP_UP)


def _gate(ctx: Context, work: Work, bash: Callable[..., Any]) -> tuple[str, int | None, bool]:
    """(why the gates don't let the fix be committed, else ""; the tests that passed; whether the gates couldn't judge)."""
    passed = work.item.get("passed")
    verdict = gates.run_all(ctx, work, before=passed if type(passed) is int else None, bash=bash, step=0)
    if not verdict.ok:
        gate = next(g for g in verdict.gates if g.state in ("failed", "broken"))
        return f"{gate.name}: {gate.why}", None, bool(verdict.broken)
    return "", verdict.passed, False


# ---- after a run -----------------------------------------------------------------------------

def _set(work: Work, key: str, value: Callable[[dict[str, Any]], None]) -> None:
    """`value` changes the row `checks[key]` of `item.json`. The caller holds the journal's lock and the work's."""
    item = work_store.load_item(work.dir)
    if item is None:
        raise FileNotFoundError(f"no work item {work.app}/{work.id}")
    all_ = dict(table(item, "checks"))
    row = dict(all_.get(key) or {})
    value(row)
    all_[key] = row
    work_store.save_item(work.dir, {**item, "checks": all_})


def _mark(work: Work, group: briefs.Group) -> None:
    """`done` in the group's row once nothing of its check is left, so a later change can't open it again."""
    key = f"group-{group.first:02d}"
    now = replace(work, item=work_store.load_item(work.dir) or {})
    if _made(now, key):
        over = state(now, group) == "done"
        _set(work, key, lambda row: row.update(done=True) if over else row.pop("done", None))


def _covered_owed(work: Work, group: briefs.Group, checker: str) -> list[str]:
    """The owed checks that this group check makes too: of the plan, and of briefs and groups up to this one, that the
    other family wrote."""
    out = []
    for row in rows(work.item, "owed"):
        key = str(row.get("key"))
        kind, _, number = key.partition("-")
        if kind == "plan" or kind in ("brief", "acceptance") and number.isdigit() and int(number) <= group.last:
            writer = table(work.item, "written_by").get(key)
        elif kind == "group" and number.isdigit() and int(number) < group.first:
            writer = table(work.item, "family").get(number)
        else:
            continue
        if (writer == "gemini") != (checker == "gemini"):
            out.append(key)
    return out


def _unfinished(ctx: Context, task: Task, work: Work, result: RunResult, why: str, key: str) -> Settled:
    """The check's file back as it was, and after the last try that counts `key` is named as never made."""
    checks._put_back(work.dir / "steps", {str(task.data["check"]): task.data["before"]})
    if runs.try_verdict(False, result.stop) == "count" and work_runs.last_try(ctx, Config(ctx.config), task):
        checks.give_up(work, key, why)
        _mark(work, task.data["group"])
    return Settled(False, why)


def _unread_heads(text: str) -> int:
    return sum(kind_of(head) == "unread" for head, _lines in sections_of(text))


def _check_settle(ctx: Context, task: Task, result: RunResult) -> Settled:
    group, follow_up = task.data["group"], bool(task.data.get("unread"))
    number = f"{group.first:02d}"
    name = f"steps/{task.data['check']}"
    key = f"{'unread' if follow_up else 'group'}-{number}"

    def take(work: Work) -> Settled:
        before, after = task.data["before"], bytes_of(work.dir / name)
        old, new = text_of(before), text_of(after)
        found = findings(new)
        why = ""
        if not result.stop.startswith("finished"):
            why = "the check was cut short"
        elif after == before or found is None:
            why = "it can't be read as a check"
        elif follow_up and (not {f.id for f in findings(old) or []} <= {f.id for f in found}
                            or _unread_heads(new) <= _unread_heads(old)):
            why = "it dropped what was found, or didn't say what it still hasn't read"
        if why:
            return _unfinished(ctx, task, work, result, why, key)
        covered = _covered_owed(work, group, task.player)
        checks.checked(ctx, work, key, task.player, result.run_id)
        if follow_up:
            _set(work, f"group-{number}", lambda row: row.update(unread_done=True))
            if left := unread(new):
                checks.give_up(work, key, f"not read: {left}")
        else:
            _set(work, key, lambda row: row.update(commit=task.data["head"]))
        for owed in covered:
            checks.checked(ctx, work, owed, task.player, result.run_id)
            if owed.startswith("group-"):               # it has no file of its own: what was found stands in this one
                _set(work, owed, lambda row: row.update(commit=task.data["head"], done=True))
        said = new[len(old):] if follow_up and new.startswith(old) else new
        checks.take_questions(ctx, work, f"group-{number}", said, result.run_id)
        _mark(work, group)
        return Settled(True, "", kept=(name, work_store.ITEM))

    return work_runs.settle(ctx, task, result, f"group check of {_label(group)}", take)


def _fix_check_settle(ctx: Context, task: Task, result: RunResult) -> Settled:
    group = task.data["group"]
    name, key = f"steps/{task.data['check']}", f"fix-{group.first:02d}"

    def take(work: Work) -> Settled:
        old, new = text_of(task.data["before"]), text_of(bytes_of(work.dir / name))
        musts = {f.id for f in findings(old) or [] if f.weight == "must"}
        ruled = {n for block, _word in rulings(sections_of(new)) for n in block[0]}
        why = ""
        if not result.stop.startswith("finished"):
            why = "the check was cut short"
        elif findings(new) is None or not since(sections_of(new), "fix") or not musts <= ruled:
            why = 'its "## Fix check" section doesn\'t rule on every must'
        if why:
            return _unfinished(ctx, task, work, result, why, key)
        checks.checked(ctx, work, key, task.player, result.run_id)
        if new.startswith(old) and checks.asked(new[len(old):]):
            checks.take_questions(ctx, work, f"group-{group.first:02d}", new[len(old):], result.run_id)
        _mark(work, group)
        return Settled(True, "", kept=(name, work_store.ITEM))

    return work_runs.settle(ctx, task, result, f"fix check of {_label(group)}", take)


def _settle_settle(ctx: Context, task: Task, result: RunResult) -> Settled:
    """The planner's decisions, each in the app's conversation as a call the user can reverse (step 119)."""
    group = task.data["group"]
    name, number = f"steps/{task.data['check']}", f"{group.first:02d}"

    def take(work: Work) -> Settled:
        old, new = text_of(task.data["before"]), text_of(bytes_of(work.dir / name))
        asked = [f.id for f in _unsettled(old)]
        decided = settled(sections_of(new))
        why = ""
        if not result.stop.startswith("finished"):
            why = "the run was cut short"
        elif findings(new) is None or not set(asked) <= set(decided):
            why = "it didn't decide every finding"
        if why:
            return _unfinished(ctx, task, work, result, why, f"settle-{number}")
        for one in asked:
            timeline.append(ctx, {"who": "claude", "kind": "check", "work": work.id, "call": f"group-{number}-{one}",
                                  "text": f"A call on the check of {_label(group)}: {one} {decided[one][1]}"},
                            app=work.app)
        _mark(work, group)
        return Settled(True, "", kept=(name, work_store.ITEM, str(timeline.path(ctx, app=work.app))))

    return work_runs.settle(ctx, task, result, f"calls on the check of {_label(group)}", take)


def _fix_settle(ctx: Context, task: Task, result: RunResult, bash: Callable[..., Any] = wsl.bash) -> Settled:
    """A green fix is one commit; any other is put back, its check file too. Then every finding it was asked for needs
    a good answer."""
    work = work_runs.now(ctx, task)
    group, before = task.data["group"], task.data["was"]
    number, code, name = f"{group.first:02d}", code_of(work), f"steps/{task.data['check']}"
    why, passed, broken = "", None, False
    if not result.stop.startswith("finished"):
        why = "the fix was cut short"
    else:                                   # the gates and git work outside the journal's lock, which isn't re-entrant
        try:
            if changed := putback.changed(code, before):
                why, passed, broken = _gate(ctx, work, bash)
                if not why:
                    putback.commit(work, code, changed, f"fix what the check of {_label(group)} found")
        except Exception as err:            # whatever it is, the run's code isn't left half-taken
            ctx.log.exception("%s/%s: the gates of a fix didn't run", work.app, work.id)
            why = f"the gates couldn't run ({type(err).__name__})"
    if why:
        putback.put_back(work, code, before, f"group_fix-{result.run_id}")
    putback.end(work)
    counts = not broken or bool(task.data.get("gates_ok"))       # RECIPE 4.4: what the environment did isn't a try

    def take(work: Work) -> Settled:
        gates.note(ctx, work, passed, broken)
        last = counts and runs.try_verdict(False, result.stop) == "count" and work_runs.last_try(ctx, Config(ctx.config), task)
        asked: list[Finding] = task.data["asked"]
        if why:
            checks._put_back(work.dir / "steps", {str(task.data["check"]): task.data["before"]})
            left, said = asked, why
        else:
            sections = sections_of(text_of(bytes_of(work.dir / name)))
            after = task.data["after"]
            if task.phase == "safety_fix":
                left = _unsafe(work, text_of(bytes_of(work.dir / name)))
            else:
                good = _good_ids(since(sections, after, last=after == "settled") if after else sections, _Code(code))
                left = [f for f in asked if f.id not in good]
            many = "finding has" if len(left) == 1 else "findings have"
            said = f"{len(left)} {many} no good answer yet: {', '.join(f.id for f in left)}" if left else ""
        if last and task.phase == "group_fix" and any(f.weight == "should" for f in left):
            checks.give_up(work, f"should-{number}", said)          # a should holds nothing up
        _mark(work, group)
        return Settled(not said, said, kept=(work_store.ITEM, *(() if why else (name,))), counts=counts)

    return work_runs.settle(ctx, task, result, f"fix of {_label(group)}", take)


# ---- the prompts -----------------------------------------------------------------------------

def _quoted(found: Sequence[Finding]) -> str:
    out = []
    for f in found:
        tag = f"{f.weight}, safety" if f.safety else f.weight
        head = f"### {f.id} ({tag}): {f.where + ': ' if f.where else ''}{f.text}"
        out.append("\n".join(f"> {line}".rstrip() for line in head.split("\n")))
    return "\n>\n".join(out)


def _listed(title: str, lines: Sequence[str]) -> str:
    return f"**{title}**\n" + "".join(f"- {line[:400]}\n" for line in lines[:40]) if lines else ""


def _notes(ctx: Context, work: Work, group: briefs.Group, checker: str) -> str:
    """What the program knows that the checker is told: the builders' calls first, what was never checked or said."""
    steps = range(group.first, group.last + 1)
    calls = [f"step {c.step:02d}: {c.text}" for c in work_store.calls_of(work.dir) if c.step in steps]
    silent = [f"step {n:02d}" for n in steps
              if not re.search(r"(?mi)^## Calls I made", text_of(bytes_of(work_store.report_path(work.dir, n))))]
    owed = [f"{key}: check it too" for key in _covered_owed(work, group, checker)]
    earlier = []
    for path in sorted((work.dir / "steps").glob("*-check.md")):
        if work_store.brief_first(path.name.replace("-check.md", "-brief.md")) < group.first:
            earlier += [f"{path.name}, {f.id}: {f.text.splitlines()[0] if f.text else ''}"
                        for f in insisted(text_of(files.read_bytes(path))) if f.id.startswith("NF") and not f.safety]
    return "\n".join(filter(None, (
        _listed("The builders' calls (read these first):", calls),
        _listed("Never checked by the other family, so look at these as well:", owed),
        _listed("Found in an earlier fix, for you to judge:", earlier),
        _listed("Never checked at all:", [f"{r.get('key')}: {r.get('why')}" for r in rows(work.item, "unchecked")]),
        _listed("Left out by an earlier check:", [f"{r.get('where')}: {r.get('what')}" for r in rows(work.item, "gaps")]),
        _listed("Reports without their section of calls:", silent))))


def _what_to_check(ctx: Context, work: Work, task: Task, folder: str) -> str:
    group, name = task.data["group"], str(task.data["check"])
    if task.data.get("unread"):
        left = unread(text_of(bytes_of(work.dir / "steps" / name)))
        return (f"The check was written already, in `steps\\{name}`, and didn't read: {left}. Read only that "
                "(`.check\\diff.patch` now holds what didn't fit before). Change nothing that is there. Add at the end of "
                f"the file `## Follow-up ({time.strftime('%Y-%m-%d', time.localtime(ctx.clock()))})`, your findings under "
                "it, then its own `## What I didn't read` and `## Questions for the user`.")
    reports = ", ".join(f"`steps\\{n:02d}-report.md`" for n in range(group.first, group.last + 1)
                        if work_store.report_path(work.dir, n).is_file())
    brief = work_store.briefs_written(work.dir).get(group.first)
    read = ["the builders' calls below", "`.check\\log.txt` and `.check\\diff.patch` (the commits and the changes since "
            "the last check)", f"the reports {reports}" if reports else "",
            f"the brief `steps\\{brief}` and `PLAN.md`" if brief else "`PLAN.md`"]
    if (work.dir / phases.ACCEPTANCE / "MANIFEST.json").is_file():
        read.append(f"the acceptance tests and `{phases.ACCEPTANCE.replace('/', chr(92))}\\MANIFEST.json`")
    return (f"Read, in this order: {'; '.join(filter(None, read))}; then the code in `{folder}\\` where you need it. When "
            "there is too much, what touches files, privacy, the network or money comes first. Look for errors, for what "
            "the plan or the brief promises and nothing does, for contradictions and for holes in security; when you find "
            "one mistake, look for the same elsewhere.")


def _prompt(ctx: Context, task: Task) -> str:
    work = work_runs.now(ctx, task)
    group, name = task.data["group"], str(task.data["check"])
    values = work_runs.values(ctx, task, work)
    builder = queue.NAMES.get(str(table(work.item, "family").get(f"{group.first:02d}")), "Claude")
    values.update(steps_label=_label(group), file=f"steps\\{name}", checker=queue.NAMES.get(task.player, "Claude"))
    if task.phase == "group_check":
        values.update(writer=builder, weight=checks.WEIGHT, notes=_notes(ctx, work, group, task.player),
                      what=_what_to_check(ctx, work, task, values["workdir"]))
        return phases.render_prompt(ctx, "group_check.md", **values)
    if task.phase == "fix_check":
        values.update(writer=builder, weight=checks.WEIGHT)
        return phases.render_prompt(ctx, "fix_check.md", **values)
    if task.phase == "settle_calls":
        values.update(points=_quoted(_unsettled(text_of(bytes_of(work.dir / "steps" / name)))))
        return phases.render_prompt(ctx, "settle_calls.md", **values)
    what = {"": "Fix what the check found.",
            "fix": "The check insists on this after your fix, and it is about safety: take the safer side and fix it.",
            "settled": "The planner sided with the check on these: change what each line says."}[task.data["after"]]
    values.update(writer=queue.NAMES.get(task.player, "Claude"), what=what, points=_quoted(task.data["asked"]))
    return phases.render_prompt(ctx, "group_fix.md", **values)


for _phase, _role, _cost, _checks, _set_up, _end in (
        ("group_check", "check", "group_check", "group", _setup, _check_settle),
        ("fix_check", "check", "fix_check", "group", _setup, _fix_check_settle),
        ("group_fix", "check", "group_fix", None, _fix_setup, _fix_settle),
        ("safety_fix", "check", "group_fix", None, _fix_setup, _fix_settle),
        ("settle_calls", "plan", "fix_check", None, _setup, _settle_settle)):
    phases.REGISTRY.register(phases.Phase(
        name=_phase, flow="build", job=None, role=_role, cost_key=_cost, setup=_set_up, prompt=_prompt,
        writable=_files, wrap_up_writable=_files, settle=_end, tries_key=work_runs.tries_key, checks=_checks))
