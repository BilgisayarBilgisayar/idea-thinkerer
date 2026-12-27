"""The group check and its fix (G6 brief, step 118; SPEC 5.5; E38, E51, E52). A group is checked by the other family from
its builder before the next group's brief; what it finds is fixed by the builder's family, gated, and after a must looked at
once more (RECIPE 4.2, 7). Where a check stands is read from its file (`steps\\NN-MM-check.md`) and `item.json`'s `checks`,
`owed` and `unchecked`; one whose turns are over is marked `done` there.

A fix that isn't green, or didn't finish, is put back: only what the run itself changed or made, so a file that lay in the
code folder before (tracked and changed, not tracked, or ignored) is as it was. The parts only read."""
from __future__ import annotations

import os
import re
import shutil
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import Config
from ..engine import phases, queue, quota, usage, wsl
from ..engine.decide import Task
from ..engine.patterns import data_patterns, is_data
from ..engine.phases import RunResult, RunSetup, Settled
from ..store import files, history, runs, timeline
from ..store import work as work_store
from ..store.work import Work
from . import approval, briefs, checks, gates, guide, reads, work_runs
from .work_runs import Wait, rows, table

if TYPE_CHECKING:
    from ..context import Context

BUDGET = 400_000                     # bytes of diff a check is given in one run
MOST_READ = 1_000_000                # a bigger file is not looked into for a test's name
MOST_SAVED = 20_000_000              # a bigger file of yours is left alone: it is never deleted either
NO_GIT = "The code folder has no history of its own, so a fix there couldn't be put back."
FIX_WRAP_UP = "Quota wrap-up: stop working now. An unfinished fix is put back, so there is nothing to write down."
NAME = r"(?:NF|[MSN])\d{1,2}"

_NAMED = re.compile(rf"^ {{0,3}}(?:(?:#{{3,4}} |[-*+] |\d+[.)] |\| ?)\**|\*\*)({NAME})\b(.*)$")
_ALSO = re.compile(rf"^(?:, | and )({NAME})\b(.*)$")
_TAG = re.compile(r"^[\s*.]*(?:\(([^()]*)\)|\[([^\[\]]*)\])")
_WEIGHT = re.compile(r"\b(must|should|nit)\b")
_VERDICT = re.compile(r"^[\s*:.\u2014|-]*(?:\([^)]*\)[\s*:.\u2014-]*)?(fixed|applied|not a problem)\b(.*)$", re.I | re.S)
_RULING = re.compile(r"^[\s*:.\u2014|-]*(?:\([^)]*\)[\s*:.\u2014|-]*)*(accept|insist)", re.I)
_CELL = re.compile(r"\|[\s*]*(accept|insist)(?:ed|s)?\b", re.I)
_SETTLED = re.compile(r"^[\s*:.\u2014|-]*(stays|to change)\b", re.I)
_CLEAN = re.compile(r"^\W*(?:nothing (?:to change|found)|no findings)\b", re.I)
_WHERE = re.compile(r"^[\s*:\u2014\u2013-]*`?([^\s`:]*[\\/.][^\s`]*?:\d+(?:[-\u2013,]\d+)*)`?[`*\s:]*(.*)$", re.S)
_TEST_NAME = re.compile(r"\b(?:test_\w+|test[A-Z0-9]\w*|Test[A-Z_0-9]\w*|\w+_test|\w+Test)\b")
_QUOTED = re.compile(r"`([^`\n]{5,80})`|\"([^\"\n]{5,80})\"")

Section = tuple[str, list[str]]                      # (the "## " heading, casefolded; its lines)
Block = tuple[list[str], str, str, list[str]]        # (the names a line starts with, the rest, the line, the lines below)


@dataclass(frozen=True)
class Finding:
    id: str
    weight: str                                      # "must", "should" or "nit"
    safety: bool
    where: str
    text: str


@dataclass(frozen=True)
class Answer:
    id: str
    how: str                                         # "fixed" or "not_a_problem"
    text: str


# ---- reading a check -------------------------------------------------------------------------

def _sections(text: str) -> list[Section]:
    """The "## " sections outside fenced blocks, the lines before the first under ""."""
    out: list[Section] = [("", [])]
    fenced = False
    for line in text.removeprefix(work_store.BOM).replace("\r\n", "\n").split("\n"):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif fenced:
            continue
        elif line.startswith("## "):
            out.append((line[3:].strip().casefold().replace("\u2019", "'"), []))
        else:
            out[-1][1].append(line)
    return out


def _kind(head: str) -> str:
    if "answer" in head and "question" not in head:
        return "answers"
    for start, kind in (("fix check", "fix"), ("settled", "settled"), ("what i didn't read", "unread"),
                        ("questions for the user", "questions")):
        if head.startswith(start):
            return kind
    return ""


def _from(sections: list[Section], kind: str, last: bool = False) -> list[Section]:
    """The sections from the first (or last) of this kind on; none without one."""
    found = [n for n, (head, _lines) in enumerate(sections) if _kind(head) == kind]
    return sections[found[-1 if last else 0]:] if found else []


def _named(line: str) -> tuple[list[str], str]:
    found = _NAMED.match(line)
    if not found:
        return [], ""
    names, rest = [found[1]], found[2]
    while more := _ALSO.match(rest):
        names.append(more[1])
        rest = more[2]
    return names, rest


def _blocks(lines: Sequence[str], keep: Callable[[str, str], bool] = lambda line, rest: True) -> list[Block]:
    """Each line that starts with a finding's name and is kept, with the lines up to the next or to a heading."""
    out: list[Block] = []
    open_: list[str] | None = None
    for line in lines:
        names, rest = _named(line)
        if names and keep(line, rest):
            open_ = []
            out.append((names, rest, line, open_))
        elif line.startswith("#"):
            open_ = None
        elif open_ is not None:
            open_.append(line)
    return out


def _tags(rest: str) -> tuple[str, str]:
    """(the words in the brackets right after a name, what follows them)."""
    words: list[str] = []
    while found := _TAG.match(rest):
        words.append(found[1] or found[2] or "")
        rest = rest[found.end():]
    return " ".join(words).casefold(), rest


def _answer_line(rest: str) -> re.Match[str] | None:
    """The verdict of a line that answers; a title whose brackets give a weight is a finding."""
    return None if _WEIGHT.search(_tags(rest)[0]) else _VERDICT.match(rest)


def _findings(blocks: Iterable[Block]) -> list[Finding]:
    out = []
    for names, rest, _line, below in blocks:
        words, after = _tags(rest)
        said = _WEIGHT.search(words)
        where = _WHERE.match(after)
        head = where[2] if where else after.lstrip(" \t:.*\u2014\u2013-")
        body = "\n".join([head.strip(), *below]).strip()
        for name in names:
            weight = said[1] if said else {"S": "should", "N": "nit"}.get(name[0], "must")
            if name.startswith("NF") and not said:
                weight = "must"
            out.append(Finding(name, weight, "safety" in words, where[1] if where else "", body))
    return out


def findings(text: str) -> list[Finding] | None:
    """The findings of a check, a second one with the same id as "M1b"; None for a file that can't be read as a check:
    it has neither a "Nothing found" line nor findings with one of the sections every check ends with."""
    sections = _sections(text)
    mine = [(head, lines) for head, lines in sections if _kind(head) not in ("answers", "fix", "settled")]
    blocks: list[Block] = []
    for head, lines in mine:
        heads_only = _kind(head) in ("unread", "questions")
        blocks += _blocks(lines, lambda line, rest: not _answer_line(rest) and (line.startswith("#") or not heads_only))
    if any(line.startswith("#") for _n, _r, line, _b in blocks):    # a bullet below a heading is part of its case
        blocks = [b for b in blocks if b[2].startswith("#")]
    out: list[Finding] = []
    seen: set[str] = set()
    for found in _findings(blocks):
        name = found.id
        while name in seen:
            name += "b"
        seen.add(name)
        out.append(replace(found, id=name))
    clean = any(_CLEAN.match(line) for _head, lines in mine for line in lines)
    ends = any(_kind(head) in ("unread", "questions") for head, _lines in sections)
    return out if clean or (out and ends) else None


def _answers(sections: Sequence[Section]) -> list[Answer]:
    out = []
    for _head, lines in sections:
        for names, rest, _line, below in _blocks(lines):
            found = _answer_line(rest)
            if found:
                how = "not_a_problem" if found[1].casefold() == "not a problem" else "fixed"
                out += [Answer(name, how, "\n".join([rest, *below]).strip()) for name in names]
    return out


def answers(text: str) -> list[Answer]:
    return _answers(_sections(text))


def _rulings(sections: Sequence[Section]) -> list[tuple[Block, str]]:
    """Each line of the fix check that accepts or insists."""
    out = []
    for head, lines in sections:
        if _kind(head) != "fix":
            continue
        for block in _blocks(lines):
            found = _RULING.match(block[1]) or (_CELL.search(block[1]) if block[2].lstrip().startswith("|") else None)
            if found:
                out.append((block, found[1].casefold()))
    return out


def insisted(text: str) -> list[Finding]:
    """What the fix check still asks for: the findings it insists on, and what it found in the fix itself (no nit)."""
    original = {f.id: f for f in findings(text) or []}
    sections = _sections(text)
    ruled = {block[2]: word for block, word in _rulings(sections)}
    out: list[Finding] = []
    for head, lines in sections:
        if _kind(head) != "fix":
            continue
        for names, rest, line, below in _blocks(lines):
            if line in ruled:
                if ruled[line] != "insist":
                    continue
                said = _findings([(names, rest, line, below)])
                for name, new in zip(names, said):
                    old = original.get(name)
                    out.append(Finding(name, old.weight if old else new.weight, new.safety or bool(old and old.safety),
                                       old.where if old else "", "\n".join([rest, *below]).strip(" |*:\n")))
            elif not _answer_line(rest):
                out += [f for f in _findings([(names, rest, line, below)]) if f.id not in original and f.weight != "nit"]
    return out


def _settled(sections: Sequence[Section]) -> dict[str, tuple[bool, str]]:
    """{id: (whether the planner says to change it, its line)} of the planner's decisions."""
    out = {}
    for head, lines in sections:
        if _kind(head) != "settled":
            continue
        for names, rest, _line, below in _blocks(lines):
            if found := _SETTLED.match(rest):
                said = " ".join([rest, *below]).strip(" :*-\u2014")
                for name in names:
                    out[name] = (found[1].casefold() == "to change", said)
    return out


def unread(text: str) -> str:
    """What the last "What I didn't read" names, "" for nothing."""
    found = [lines for head, lines in _sections(text) if _kind(head) == "unread"]
    said = []
    for line in found[-1] if found else []:
        if line.startswith("#"):
            break
        line = line.strip().lstrip("-*+ ")
        if line and not re.match(r"(?:nothing|none|n/a)\b", line, re.I):
            said.append(line)
    return " ".join(said)[:500]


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
                    if not path.is_symlink() and path.is_file() and path.stat().st_size <= MOST_READ:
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
        found = _answer_line(answer.text)
        reason = re.sub(r"(?i)^\W*because\b", "", found[2] if found else "")
        return bool(re.search(r"[^\W\d_]{2,}", reason))
    return any(code.holds(name, False) for name in _TEST_NAME.findall(answer.text)) \
        or any(code.holds(a or b, True) for a, b in _QUOTED.findall(answer.text))


def _good_ids(sections: Sequence[Section], code: _Code) -> set[str]:
    return {a.id for a in _answers(sections) if _good(a, code)}


# ---- where a check stands --------------------------------------------------------------------

def _text(data: bytes | None) -> str:
    return (data or b"").decode("utf-8-sig", "replace")


def _bytes(path: Path) -> bytes | None:
    return files.read_bytes(path) if path.is_file() else None


def _split(out: bytes) -> list[str]:
    return [name for name in out.decode("utf-8", "replace").split("\0") if name]


def _name(work: Work, group: briefs.Group) -> str:
    """The name of the group's check file, after its brief's."""
    brief = work_store.briefs_written(work.dir).get(group.first) \
        or work_store.brief_path(work.dir, group.first, group.last).name
    return brief.removesuffix("-brief.md") + "-check.md"


def _label(group: briefs.Group) -> str:
    return f"step {group.first:02d}" if group.last == group.first else f"steps {group.first:02d} to {group.last:02d}"


def _code(work: Work) -> Path:
    return work_store.workdir(work.dir, work.item)


def unanswered(work_dir: Path, first: int) -> list[Finding]:
    """The musts and shoulds of the check of the group that starts at step `first` without a good answer."""
    steps = work_dir / "steps"
    path = next(iter(sorted(steps.glob(f"{first:02d}-*check.md"))), None)
    if path is None:
        return []
    text = _text(files.read_bytes(path))
    good = _good_ids(_sections(text), _Code(work_store.workdir(work_dir, work_store.load_item(work_dir) or {})))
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
    sections = _sections(text)
    settled = _settled(sections)
    done = {a.id for a in _answers(_from(sections, "settled", last=True))}
    asked = [f for f in insisted(text) if f.id in settled and settled[f.id][0] and f.id not in done]
    if f"should-{number}" in _given_up(work):
        asked = [f for f in asked if f.weight == "must"]
    return [replace(f, text=settled[f.id][1]) for f in asked]


def _unsafe(text: str) -> list[Finding]:
    """What is about safety, still asked for, and not fixed after the fix check."""
    fixed = {a.id for a in _answers(_from(_sections(text), "fix")) if a.how == "fixed"}
    return [f for f in insisted(text) if f.safety and f.id not in fixed]


def _unsettled(text: str) -> list[Finding]:
    """What is insisted on, isn't about safety and the planner hasn't decided."""
    original = {f.id for f in findings(text) or []}
    settled = _settled(_sections(text))
    return [f for f in insisted(text) if not f.safety and f.id in original and f.id not in settled]


def _open(work: Work, number: str, text: str) -> list[Finding]:
    """The musts and shoulds of the check that the fix still has to answer."""
    good = _good_ids(_sections(text), _Code(_code(work)))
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
    text = _text(_bytes(work.dir / "steps" / _name(work, group)))
    found = findings(text)
    if not entry.get("by") or found is None:
        return "check"
    follow_up = f"unread-{number}"
    if unread(text) and not entry.get("unread_done") and follow_up not in given_up \
            and follow_up not in table(work.item, "checks"):
        return "check"
    sections = _sections(text)
    musts = {f.id for f in found if f.weight == "must"}
    ruled = {name for block, _word in _rulings(sections) for name in block[0]}
    fix = f"fix-{number}"
    if not (_made(work, fix) or (_from(sections, "fix") and musts <= ruled)):
        if _entry(work, fix).get("by") in ("skipped", "owed") or fix in given_up:
            return "done"
        if _open(work, number, text):
            return "fix"
        return "fix_check" if musts else "done"
    if _unsafe(text):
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
    text = _text(_bytes(work.dir / "steps" / _name(work, group)))
    if at == "safety_fix":
        what, held = "the safety fix of", _unsafe(text)
    else:
        fix = _made(work, f"fix-{number}") or bool(_from(_sections(text), "fix"))
        asked = _todo(work, number, text) if fix else _open(work, number, text)
        what, held = "the fix of", [f for f in asked if f.weight == "must"]
    if not held:
        return None
    said = " ".join(held[0].text.split())[:200]
    return Wait("failed_twice", {"what": f"{what} what the check of {_label(group)} found ({held[0].id}: {said})"})


def _turn(ctx: Context, cfg: Config, work: Work, group: briefs.Group) -> Task | Wait | None:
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
            and findings(_text(_bytes(work.dir / "steps" / _name(work, group)))) is not None} if at == "check" else {}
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
        if kind == "unread" and _from(_sections(_text(_bytes(work.dir / "steps" / _name(work, group)))), "fix"):
            continue
        phase = "fix_check" if kind == "fix" else "group_check"
        if work_runs.used_up(ctx, cfg, work, phase, number) \
                or not _week_left(ctx, cfg, table(work.item, "family").get(f"{number:02d}")):
            continue
        data = {"unread": kind == "unread"} if phase == "group_check" else {}
        return _task(ctx, cfg, work, group, phase, "check the fix of" if kind == "fix" else "check", **data)
    return None


# ---- what a run is given ---------------------------------------------------------------------

def _covered(ctx: Context, work: Work, code: Path) -> Callable[[str], bool]:
    """Whether the app's rules keep a file of the code folder from being read, by its name; also one that is gone."""
    try:
        deny = reads.run_deny(ctx, work.app, work.id, commands=True, folders=[code])
        patterns = [*data_patterns(deny, str(code)), *reads.data_rules(ctx, work.app)[1]]
    except reads.RulesUnreadable as err:
        raise work_runs.NotNow(work_runs.NO_RULES.format(app=work.app)) from err

    def covered(name: str) -> bool:
        parts = name.split("/")
        return any(is_data("/".join(parts[:n]), patterns) for n in range(1, len(parts) + 1))
    return covered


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
    shell. What the app's rules cover is left out; what doesn't fit is named. `rest`: the part the first run didn't get."""
    folder = work.dir / ".check"
    if not (code / ".git").is_dir():
        files.write_text(folder / name, "The code folder has no history: read the files themselves.\n")
        return
    log = history.output(code, "log", "--date=short", "--format=%h %ad %s",
                         "HEAD" if since == gates.EMPTY_TREE else f"{since}..HEAD")
    changed = _split(history.output(code, "diff", "--name-only", "-z", "--no-renames", since, "HEAD"))
    covered = _covered(ctx, work, code)
    shown = [n for n in changed if not covered(n)]
    parts = _diff(code, since, shown)
    text, left = parts[1] if rest and parts[1][0] else parts[0]
    notes = [f"# Not in this file: {', '.join(left)}"] if left else []
    if len(shown) < len(changed):
        notes.append(f"# {len(changed) - len(shown)} changed files that the app's rules cover are left out.")
    files.write_bytes(folder / name, text + "".join(f"{n}\n" for n in notes).encode())
    files.write_bytes(folder / "log.txt", log)


def _head(code: Path) -> str:
    return history.output(code, "rev-parse", "HEAD").decode().strip() if (code / ".git").is_dir() else ""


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
        return [str(_code(work) / "*"), str(path)]
    return [str(path)]


def _setup(ctx: Context, task: Task) -> RunSetup:
    """A check's run has no shell: the changes are written out for it. It may write the check's file only."""
    work = work_runs.now(ctx, task)
    ready = work_runs.setup(ctx, task)
    code, group = _code(work), task.data["group"]
    if task.phase == "group_check":
        _write_changes(ctx, work, code, _since(work, group.first), "diff.patch", rest=bool(task.data.get("unread")))
    elif task.phase == "fix_check":
        commit = _entry(work, f"group-{group.first:02d}").get("commit")
        _write_changes(ctx, work, code, str(commit or _since(work, group.first)), "fix.patch")
    task.data.update(before=_bytes(_check_path(ctx, task)), head=_head(code))
    return replace(ready, wrap_up_message=checks.WRAP_UP)


# ---- the fix run -----------------------------------------------------------------------------

@dataclass(frozen=True)
class _Before:
    """The code folder as a fix run found it: its commit, the bytes of every file that wasn't as that commit has it
    (None: deleted), which of them git tracks, and every name git didn't know."""
    head: str
    saved: dict[str, bytes | None]
    tracked: frozenset[str]
    unknown: frozenset[str]                     # casefolded


@dataclass(frozen=True)
class _Changed:
    """What the run changed: files of the commit, files it made, files that lay there unknown to git."""
    tracked: list[str]
    made: list[str]
    theirs: list[str]

    def __bool__(self) -> bool:
        return bool(self.tracked or self.made or self.theirs)


def _snapshot(code: Path) -> _Before:
    head = history.output(code, "rev-parse", "HEAD").decode().strip()
    tracked = _split(history.output(code, "diff", "--name-only", "-z", "--no-renames", head))
    unknown = _split(history.output(code, "ls-files", "--others", "-z"))      # the ignored ones too
    packaged = {p.rstrip("/") for p in approval.PACKAGE_EXCLUDES if p.endswith("/")}
    saved = {name: _bytes(code / name) for name in tracked}
    for name in unknown:
        path = code / name
        if not packaged.intersection(name.split("/")[:-1]) and not path.is_symlink() and path.is_file() \
                and path.stat().st_size <= MOST_SAVED:
            saved[name] = files.read_bytes(path)
    return _Before(head, saved, frozenset(tracked), frozenset(n.casefold() for n in unknown))


def _changed(code: Path, before: _Before) -> _Changed:
    now = _split(history.output(code, "diff", "--name-only", "-z", "--no-renames", before.head))
    new = _split(history.output(code, "ls-files", "--others", "--exclude-standard", "-z"))
    return _Changed(
        [n for n in now if n not in before.saved] + [n for n in before.tracked if _bytes(code / n) != before.saved[n]],
        [n for n in new if n.casefold() not in before.unknown and not n.endswith("/")],
        [n for n, data in before.saved.items() if n not in before.tracked and _bytes(code / n) != data])


def _delete(code: Path, name: str) -> None:
    """Delete `name` of the code folder; never through a link or a junction."""
    path = code
    for part in name.split("/")[:-1]:
        path = path / part
        if path.is_symlink() or path.is_junction():
            return
    path = code / name
    if path.is_symlink() or path.is_file():
        files.unlink(path)


def _restore(code: Path, name: str, data: bytes | None) -> None:
    if data is None:
        _delete(code, name)
        return
    if (code / name).is_symlink():
        files.unlink(code / name)
    files.write_bytes(files.safe(code, name), data)


def _put_back(ctx: Context, work: Work, code: Path, before: _Before, run: str) -> None:
    """The code folder as the run found it. First the run's diff and the files it made go into `.tries\\`. Only what the
    run changed or made is touched; what git ignores and wasn't there before (a cache, installed packages) stays, and so
    does a new file that the app's rules cover: no copy of it is made, and it may be data you put there meanwhile."""
    changed, covered = _changed(code, before), _covered(ctx, work, code)
    kept = work.dir / ".tries" / f"group_fix-{re.sub(r'[^A-Za-z0-9._-]', '_', run)}"
    patch = b"".join(history.output(code, "diff", "--no-renames", "--no-ext-diff", "--no-textconv", before.head, "--",
                                    f":(literal){n}") for n in changed.tracked if not covered(n))
    files.write_bytes(kept / "changes.patch", patch)
    for name in [*changed.made, *changed.theirs]:
        path = code / name
        if not covered(name) and not path.is_symlink() and path.is_file():
            (kept / "new" / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, kept / "new" / name)
    committed = set(_split(history.output(code, "ls-tree", "-r", "--name-only", "-z", before.head)))
    for name in changed.made:
        if not covered(name):
            _delete(code, name)
    for name in changed.tracked:
        if name in before.saved:
            _restore(code, name, before.saved[name])
        elif name in committed:
            history.output(code, "checkout", "-q", before.head, "--", f":(literal){name}")
        else:
            _delete(code, name)
    for name in changed.theirs:
        _restore(code, name, before.saved[name])


def _commit(ctx: Context, work: Work, code: Path, changed: _Changed, message: str) -> None:
    """One commit of what the run changed and made: nothing that lay there before unknown to git, nothing covered."""
    covered = _covered(ctx, work, code)
    differs = set(_split(history.output(code, "diff", "--name-only", "-z", "--no-renames", "HEAD"))) | set(changed.made)
    names = [n for n in dict.fromkeys([*changed.tracked, *changed.made]) if n in differs and not covered(n)]
    if not names:
        return
    listed = work.dir / ".check" / "commit"
    files.write_bytes(listed, b"".join(f":(literal){n}".encode() + b"\0" for n in names))
    paths = (f"--pathspec-from-file={listed}", "--pathspec-file-nul")
    history.output(code, "add", "-A", "-f", *paths)
    history.output(code, "commit", "-q", "-m", message, *paths)


def _asked(work: Work, group: briefs.Group, phase: str) -> tuple[list[Finding], str]:
    """(what the fix run has to answer, the section its answers come after: "" for any)."""
    number = f"{group.first:02d}"
    text = _text(_bytes(work.dir / "steps" / _name(work, group)))
    if phase == "safety_fix":
        return _unsafe(text), "fix"
    if _made(work, f"fix-{number}") or _from(_sections(text), "fix"):
        return _todo(work, number, text), "settled"
    return _open(work, number, text), ""


def _fix_setup(ctx: Context, task: Task) -> RunSetup:
    """A fix has commands in the sandbox. What lies in the code folder before it is kept, to tell what the run did."""
    work = work_runs.now(ctx, task)
    ready = work_runs.setup(ctx, task, commands=True)
    code = _code(work)
    if not (code / ".git").is_dir():
        raise work_runs.NotNow(NO_GIT)
    task.data["asked"], task.data["after"] = _asked(work, task.data["group"], task.phase or "")
    try:
        task.data["was"] = _snapshot(code)
    except OSError as err:
        raise work_runs.NotNow(f"The code folder can't be read ({type(err).__name__}).") from err
    task.data["before"] = _bytes(_check_path(ctx, task))
    return replace(ready, wrap_up_message=FIX_WRAP_UP)


def _gate(ctx: Context, work: Work, bash: Callable[..., Any]) -> tuple[str, int | None]:
    """(why the gates and the privacy look don't let the fix be committed, else ""; the tests that passed)."""
    passed = work.item.get("passed")
    verdict = gates.run_all(ctx, work, before=passed if type(passed) is int else None, bash=bash)
    if not verdict.ok:
        gate = next(g for g in verdict.gates if g.state in ("failed", "broken"))
        return f"{gate.name}: {gate.why}", None
    # the tests may have written since the scan (step 113's report)
    found = gates.privacy(ctx, _code(work), gates.since_of(work.item))
    return (f"{found.name}: {found.why}", None) if found.state == "failed" else ("", verdict.passed)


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
    return sum(_kind(head) == "unread" for head, _lines in _sections(text))


def _check_settle(ctx: Context, task: Task, result: RunResult) -> Settled:
    group, follow_up = task.data["group"], bool(task.data.get("unread"))
    number = f"{group.first:02d}"
    name = f"steps/{task.data['check']}"
    key = f"{'unread' if follow_up else 'group'}-{number}"

    def take(work: Work) -> Settled:
        before, after = task.data["before"], _bytes(work.dir / name)
        old, new = _text(before), _text(after)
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
        said = new[len(old):] if follow_up and new.startswith(old) else new
        checks.take_questions(ctx, work, f"group-{number}", said, result.run_id)
        _mark(work, group)
        return Settled(True, "", kept=(name, work_store.ITEM))

    return work_runs.settle(ctx, task, result, f"group check of {_label(group)}", take)


def _fix_check_settle(ctx: Context, task: Task, result: RunResult) -> Settled:
    group = task.data["group"]
    name, key = f"steps/{task.data['check']}", f"fix-{group.first:02d}"

    def take(work: Work) -> Settled:
        old, new = _text(task.data["before"]), _text(_bytes(work.dir / name))
        musts = {f.id for f in findings(old) or [] if f.weight == "must"}
        ruled = {n for block, _word in _rulings(_sections(new)) for n in block[0]}
        why = ""
        if not result.stop.startswith("finished"):
            why = "the check was cut short"
        elif findings(new) is None or not _from(_sections(new), "fix") or not musts <= ruled:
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
        old, new = _text(task.data["before"]), _text(_bytes(work.dir / name))
        asked = [f.id for f in _unsettled(old)]
        settled = _settled(_sections(new))
        why = ""
        if not result.stop.startswith("finished"):
            why = "the run was cut short"
        elif findings(new) is None or not set(asked) <= set(settled):
            why = "it didn't decide every finding"
        if why:
            return _unfinished(ctx, task, work, result, why, f"settle-{number}")
        for one in asked:
            timeline.append(ctx, {"who": "claude", "kind": "check", "work": work.id, "call": f"group-{number}-{one}",
                                  "text": f"A call on the check of {_label(group)}: {one} {settled[one][1]}"},
                            app=work.app)
        _mark(work, group)
        return Settled(True, "", kept=(name, work_store.ITEM, str(timeline.path(ctx, app=work.app))))

    return work_runs.settle(ctx, task, result, f"calls on the check of {_label(group)}", take)


def _fix_settle(ctx: Context, task: Task, result: RunResult, bash: Callable[..., Any] = wsl.bash) -> Settled:
    """A green fix is one commit; any other is put back, its check file too. Then every finding it was asked for needs
    a good answer."""
    work = work_runs.now(ctx, task)
    group, before = task.data["group"], task.data["was"]
    number, code, name = f"{group.first:02d}", _code(work), f"steps/{task.data['check']}"
    why, passed = "", None
    if not result.stop.startswith("finished"):
        why = "the fix was cut short"
    else:                                   # the gates and git work outside the journal's lock, which isn't re-entrant
        try:
            if changed := _changed(code, before):
                why, passed = _gate(ctx, work, bash)
                if not why:
                    _commit(ctx, work, code, changed, f"fix what the check of {_label(group)} found")
        except Exception as err:            # whatever it is, the run's code isn't left half-taken
            ctx.log.exception("%s/%s: the gates of a fix didn't run", work.app, work.id)
            why = f"the gates couldn't run ({type(err).__name__})"
    if why:
        _put_back(ctx, work, code, before, result.run_id)

    def take(work: Work) -> Settled:
        last = runs.try_verdict(False, result.stop) == "count" and work_runs.last_try(ctx, Config(ctx.config), task)
        asked: list[Finding] = task.data["asked"]
        if why:
            checks._put_back(work.dir / "steps", {str(task.data["check"]): task.data["before"]})
            left, said = asked, why
        else:
            if passed is not None:
                work_store.save_item(work.dir, {**(work_store.load_item(work.dir) or {}), "passed": passed})
            sections = _sections(_text(_bytes(work.dir / name)))
            after = task.data["after"]
            fixed = {a.id for a in _answers(_from(sections, after)) if a.how == "fixed"}
            good = _good_ids(_from(sections, after, last=after == "settled") if after else sections, _Code(code))
            left = [f for f in asked if f.id not in (good & fixed if task.phase == "safety_fix" else good)]
            many = "finding has" if len(left) == 1 else "findings have"
            said = f"{len(left)} {many} no good answer yet: {', '.join(f.id for f in left)}" if left else ""
        if last and task.phase == "group_fix" and any(f.weight == "should" for f in left):
            checks.give_up(work, f"should-{number}", said)          # a should holds nothing up
        _mark(work, group)
        return Settled(not said, said, kept=(work_store.ITEM, *(() if why else (name,))))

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
              if not re.search(r"(?mi)^## Calls I made", _text(_bytes(work_store.report_path(work.dir, n))))]
    owed = [f"{key}: check it too" for key in _covered_owed(work, group, checker)]
    earlier = []
    for path in sorted((work.dir / "steps").glob("*-check.md")):
        if work_store.brief_first(path.name.replace("-check.md", "-brief.md")) < group.first:
            earlier += [f"{path.name}, {f.id}: {f.text.splitlines()[0] if f.text else ''}"
                        for f in insisted(_text(files.read_bytes(path))) if f.id.startswith("NF") and not f.safety]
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
        left = unread(_text(_bytes(work.dir / "steps" / name)))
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
        values.update(points=_quoted(_unsettled(_text(_bytes(work.dir / "steps" / name)))))
        return phases.render_prompt(ctx, "settle_calls.md", **values)
    what = {"": "Fix what the check found.",
            "fix": "The check insists on this after your fix, and it is about safety: take the safer side and fix it.",
            "settled": "The planner sided with the check on these: change what each line says."}[task.data["after"]]
    values.update(writer=queue.NAMES.get(task.player, "Claude"), what=what, points=_quoted(task.data["asked"]))
    return phases.render_prompt(ctx, "group_fix.md", **values)


def _tries_key(task: Task) -> str:
    return runs.tries_key("execute", work=task.work, phase=task.phase, step=task.step)


for _phase, _role, _cost, _checks, _set_up, _end in (
        ("group_check", "check", "group_check", "group", _setup, _check_settle),
        ("fix_check", "check", "fix_check", "group", _setup, _fix_check_settle),
        ("group_fix", "check", "group_fix", None, _fix_setup, _fix_settle),
        ("safety_fix", "check", "group_fix", None, _fix_setup, _fix_settle),
        ("settle_calls", "plan", "fix_check", None, _setup, _settle_settle)):
    phases.REGISTRY.register(phases.Phase(
        name=_phase, flow="build", job=None, role=_role, cost_key=_cost, setup=_set_up, prompt=_prompt,
        writable=_files, wrap_up_writable=_files, settle=_end, tries_key=_tries_key, checks=_checks))
