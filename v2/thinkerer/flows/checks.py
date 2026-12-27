"""Who checks a plan or a brief, the check's runs, and the questions it asks the user (G6 brief, step 115; SPEC 5.5).
v1's `lab.checks_due` and `idle_runner.check_prompt` and `checked_now`. Which family runs a check is the queue's
(`assign_players`, `hold_player_tasks`, `skip_checks`): always the other one, else it is "skipped" or "owed".

The parts only read. A check that didn't finish is put back; one that used up its tries holds nothing up (`unchecked`).
"""
from __future__ import annotations

import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import Config
from ..engine import phases, queue, wsl
from ..engine.decide import Task
from ..engine.phases import RunResult, RunSetup, Settled
from ..store import files, history, journal, runs, timeline
from ..store import work as work_store
from ..store.work import Work
from . import plan, work_runs
from .work_runs import Wait, rows, table

if TYPE_CHECKING:
    from ..context import Context

# E89 (RECIPE 21.4): the one text every check's prompt says what counts with
WEIGHT = (
    "**What a must is.** A must is wrong behaviour, a broken promise, a crash, lost data, or a security or privacy hole, "
    "with a case that can happen in ordinary use: what the user would really do with the app, a mistake a run makes by "
    "itself, a text from the internet that a run reads, a power cut or a lost connection. If the proposal says that other "
    "people will use the app too, what they would really do counts. Always a must: data of a strict app leaves the PC, a "
    "run deletes or overwrites a file of the user's, or work is lost.\n"
    "What needs an attacker, a run that cheats on purpose or a file that somebody edited by hand in a strange way is a "
    "nit: one line, and no rule, test or code for it. (A test made weaker, a gate file changed, `Status: APPROVED` written "
    "into a file and a command asked to run outside the sandbox are ordinary mistakes of a run, and count.)\n"
    "**A guard can be the mistake.** A check, a refusal or a limit that keeps an ordinary app from being built or used is a "
    "finding like any other. Ask for a new one only with its case from ordinary use.\n"
    "A should is something that will cost later, such as a missing test or a misleading name. A nit is taste.")
KINDS = ("money", "privacy", "installing", "deleting", "reach", "irreversible", "feature")   # RECIPE 3.3's
MOST_ASKED, MOST_TEXT, MOST_READ, MOST_ANSWER = 7, 500, 64 * 1024, 2000
HEADING = "questions for the user"
NO_ADVICE = "no advice was given"
EMPTY = "Write your answer first."
TOO_LONG = "The answer is too long (over 2,000 characters)."
NO_QUESTION = "That question isn't there any more."
ANSWERED = "That question has its answer already."
WRAP_UP = ("Quota wrap-up: stop working now. An unfinished check is put back as it was before it, so there is nothing to "
           "write down.")
PLAN_FORM = (
    "**A plan has a fixed form that a program reads after you: keep it.** Each `## Step NN` section has `- **Makes:**` (the "
    "paths and names later steps rely on, each in backticks) and `- **Needs:**` (each in backticks with its step, or "
    "`none`): every need is among the Makes or the Promises of the step it names, and that step comes earlier. `## Promises` "
    "numbers P1, P2, ... without a gap, and each is used by a step's `Promises:` line or marked `(judged by the user)`. "
    "Don't rename or drop a section.\n")
EXTRA_PLAN = ("- **steps too big for one run** (over about 600 new lines with tests): split them, keeping the numbering of "
              "`PROGRESS.md` in step, each with its `## Step NN` section and its place in `## Brief groups`; a missing "
              "checkpoint;")
EXTRA_BRIEF = "- **tests** that don't try to break the step (bad input a user could really give, failure paths);"

_BRIEF_KEY = re.compile(r"(?:brief|acceptance)-(\d+)")
_BULLET = re.compile(r"^[-*+][ \t]+(.*)$")
_ASKED = re.compile(r"^[*`_ ]*\[[ \t]*(\w+)[ \t]*\][*`_ ]*(.*?)(?:\bI['’]d say\b[ \t]*:?[ \t]*(.*))?$")


# ---- what was checked, and what is due --------------------------------------------------------------------------

def _item(work: Work) -> dict[str, Any]:
    item = work_store.load_item(work.dir)
    if item is None:
        raise FileNotFoundError(f"no work item {work.app}/{work.id}")
    return item


def _without(item: Mapping[str, Any], name: str, key: str) -> list[dict[str, Any]]:
    """The rows of `item[name]` (`owed`, `unchecked`) but the check `key`'s."""
    return [row for row in rows(item, name) if row.get("key") != key]


def checked(ctx: Context, work: Work, key: str, by: str, run: str) -> None:
    """A check was made, so nothing is owed of it any more. The caller holds the journal's lock and the work's."""
    item = _item(work)
    item["checks"] = {**table(item, "checks"), key: {"at": ctx.clock(), "by": by, "run": run}}
    if owed := _without(item, "owed", key):
        item["owed"] = owed
    else:
        item.pop("owed", None)
    work_store.save_item(work.dir, item)


def give_up(work: Work, key: str, why: str) -> None:
    """The check had its tries: it is named as never made, and nothing waits for it. The caller holds both locks."""
    item = _item(work)
    item["unchecked"] = [*_without(item, "unchecked", key), {"key": key, "why": why}]
    item["owed"] = _without(item, "owed", key)
    work_store.save_item(work.dir, item)


def due(work: Work) -> tuple[str, ...]:
    """G030: what has a recorded writer and no check yet: "plan" while no step is done, "brief-NN" (and a reopened
    "acceptance-NN") while step NN isn't. What was never checked for good is left alone."""
    done = {step.n for step in work.progress.steps if step.done} if work.progress else set()
    seen = set(table(work.item, "checks")) | {str(row.get("key")) for row in rows(work.item, "unchecked")}
    found: list[tuple[int, str]] = []
    for key in table(work.item, "written_by"):
        brief = _BRIEF_KEY.fullmatch(key)
        if key in seen:
            continue
        if key == "plan" and not done:
            found.append((0, key))
        elif brief and int(brief[1]) not in done:
            found.append((int(brief[1]), key))
    return tuple(key for _step, key in sorted(found))


def _checked_sections(text: str) -> list[str]:
    return [head for head, _body in work_store.md_sections(text) if head.casefold().startswith("checked by")]


def tag(text: str) -> str | None:
    """The newest "## Checked by <who> (<day>)" line, or None."""
    found = _checked_sections(text)
    return f"## {found[-1]}" if found else None


def finished(before: str, after: str) -> bool:
    """G035: the check added its "## Checked by" section: one more than before (none in a code fence)."""
    return len(_checked_sections(after)) > len(_checked_sections(before))


# ---- its questions (E87) ----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Asked:
    kind: str
    text: str
    advice: str


def _entries(body: str) -> list[str]:
    """The lines of the section, a wrapped one joined to the line it goes on from."""
    out: list[str] = []
    open_line = False
    for raw in body.split("\n"):
        line = raw.strip()
        if line.startswith("#"):
            break
        bullet = _BULLET.match(line)
        if bullet:
            out.append(bullet[1])
        elif line and open_line:
            out[-1] += " " + line
        elif line:
            out.append(line)
        open_line = bool(line)
    return out


def _read(text: str) -> tuple[list[Asked], list[str]] | None:
    """(the questions of the last section, the lines that are none and can't be read); None without the section."""
    bodies = [body for head, body in work_store.md_sections(text[-MOST_READ:])
              if head.casefold().rstrip(":") == HEADING]
    if not bodies:
        return None
    asked_: list[Asked] = []
    bad: list[str] = []
    for line in _entries(bodies[-1]):
        if line.lstrip("*`_ ").casefold().startswith("none"):
            continue
        found = _ASKED.match(line)
        if found and found[1].casefold() in KINDS and found[2].strip():
            asked_.append(Asked(found[1].casefold(), found[2].strip()[:MOST_TEXT], (found[3] or "").strip()[:MOST_TEXT]))
        else:
            bad.append(line)
    return asked_, bad


def asked(text: str) -> list[Asked] | None:
    """The questions of the last "## Questions for the user", at most 7; [] for none; None when it isn't there."""
    found = _read(text)
    return None if found is None else found[0][:MOST_ASKED]


def _last_number(questions: list[dict[str, Any]]) -> int:
    ends = [str(q.get("id")).rpartition("-")[2] for q in questions]
    return max([int(end) for end in ends if end.isdigit()], default=0)


def add_questions(questions: list[dict[str, Any]], key: str, new: Sequence[Asked], at: float) -> None:
    """Append those that weren't asked before (by kind and text) to `item.json`'s `questions`, each with the next
    number."""
    known = {(q.get("kind"), q.get("text")) for q in questions}
    number = _last_number(questions)
    for ask in new:
        if (ask.kind, ask.text) not in known:
            number += 1
            questions.append({"id": f"{key}-{number}", "check": key, "kind": ask.kind, "text": ask.text,
                              "advice": ask.advice, "at": at, "answer": "", "answered": None})


def take_questions(ctx: Context, work: Work, key: str, text: str, run: str) -> None:
    """A finished check's questions into `item.json` (`questions`), and what it left out or can't be read as into
    `gaps`, which the next group check is told. One that was asked before isn't asked again. The caller holds the
    journal's lock and the work's."""
    item = _item(work)
    questions, gaps = rows(item, "questions"), rows(item, "gaps")
    found = _read(text)
    wrong: list[str] = []
    if found is None:
        wrong.append('the check has no "## Questions for the user" section')
    else:
        asked_, bad = found
        add_questions(questions, key, asked_[:MOST_ASKED], ctx.clock())
        if len(asked_) > MOST_ASKED:
            wrong.append(f"{len(asked_) - MOST_ASKED} more questions than {MOST_ASKED} were left out")
        wrong += [f"a line among its questions can't be read: {line[:200]}" for line in bad]
    gaps += [{"where": key, "what": f"{what} (run {run})", "at": ctx.clock()} for what in wrong]
    if questions:
        item["questions"] = questions
    if gaps:
        item["gaps"] = gaps
    work_store.save_item(work.dir, item)


def open_questions(work: Work) -> list[Mapping[str, Any]]:
    return [q for q in rows(work.item, "questions") if not q.get("answered")]


def answer(ctx: Context, app: str, work: str, id: str, said: str) -> None:
    """E87: the user's answer to a check's question, as one action: into the question, the notes of PROGRESS.md (which the
    next run reads) and the app's conversation. WorkError for an empty or too long one, or a question that isn't open."""
    said = said.strip()
    if not said:
        raise work_store.WorkError(EMPTY)
    if len(said) > MOST_ANSWER:
        raise work_store.WorkError(TOO_LONG)
    folder = work_store.work_dir(ctx, app, work)
    item_path, progress = folder / work_store.ITEM, folder / work_store.PROGRESS
    with journal.action(ctx, "answer", f"Answered a question of {app}", [item_path, progress], app=app) as act:
        with ctx.lock(work_store.lock_key(app, work)):
            item = work_store.load_item(folder)
            if item is None:
                raise work_store.WorkError(work_runs.GONE)
            questions = rows(item, "questions")
            question = next((q for q in questions if q.get("id") == id), None)
            if question is None:
                raise work_store.WorkError(NO_QUESTION)
            if question.get("answered"):
                raise work_store.WorkError(ANSWERED)
            question.update(answer=said, answered=ctx.clock())
            item["questions"] = questions
            work_store.save_item(folder, item)
            about = " ".join(str(question.get("text")).split())
            work_store.append_note(progress, f"The user, on {about}: {' '.join(said.split())}")
            act.appended(timeline.append(ctx, {"who": "you", "kind": "answer", "text": f'On "{about}": {said}'},
                                         app=app), app=app)
    history.commit(ctx, "projects", f"Answered a question: {app}", [item_path, progress, timeline.path(ctx, app=app)])


def _what(check: str) -> str:
    """What the question is about, in the stage's words."""
    for start, name in (("plan", "plan"), ("brief", "brief"), ("acceptance", "brief"), ("guide", "guide book")):
        if check.startswith(start):
            return name
    return "group check"


def questions_part(ctx: Context, cfg: Config, work: Work) -> Task | Wait | None:
    """E87: a check's question waits for the user before anything more is built."""
    waiting = open_questions(work)
    if not waiting:
        return None
    first = waiting[0]
    at = first.get("at")
    since = float(at) if isinstance(at, (int, float)) and math.isfinite(at) else 0.0
    return Wait("asks", {"what": _what(str(first.get("check"))), "question": str(first.get("text")),
                         "advice": str(first.get("advice") or NO_ADVICE)}, since)


# ---- the parts ---------------------------------------------------------------------------------------------------

def plan_check_part(ctx: Context, cfg: Config, work: Work) -> Task | Wait | None:
    """G031: the plan is checked before the guide book, an owed one too while there is no yes yet (step 118). A check
    that used up its tries is passed by."""
    if "plan" not in due(work):
        from . import group_checks                              # it uses this module
        return group_checks.owed_plan_part(ctx, cfg, work)
    if work_runs.used_up(ctx, cfg, work, "plan_check"):
        return None
    return work_runs.task(ctx, cfg, work_runs.build_of(ctx, work), "plan_check", "check the plan")


def brief_check_part(ctx: Context, cfg: Config, work: Work) -> Task | Wait | None:
    """A brief is checked before its steps are built; so are the tests of a step that a builder called wrong, after the
    planner's fix (`acceptance-NN`, a check of that brief that may write those tests alone)."""
    briefs = work_store.briefs_written(work.dir)
    for key in due(work):
        kind, _, number = key.partition("-")
        if kind not in ("brief", "acceptance"):
            continue
        step, reopened = int(number), kind == "acceptance"
        name = briefs.get(step)
        if name and not work_runs.used_up(ctx, cfg, work, "brief_check", step):
            label = f"check the {'changed tests' if reopened else 'brief'} of step {step:02d}"
            return work_runs.task(ctx, cfg, work_runs.build_of(ctx, work), "brief_check", label, step=step, brief=name,
                                  **({"reopened": True} if reopened else {}))
    return None


# ---- the runs ----------------------------------------------------------------------------------------------------

def _names(task: Task) -> tuple[str, ...]:
    """The files the check may write, below the work's folder; the first is the one it signs. A check of taken-back
    tests signs a note of its own beside them and doesn't write the brief."""
    if task.phase == "plan_check":
        return (plan.PLAN, work_store.PROGRESS)
    if task.data.get("reopened"):
        return (f"{phases.ACCEPTANCE}/{task.step:02d}-check.md", *task.data["tests"])
    return (f"steps/{task.data.get('brief')}",)


def _bytes(path: Path) -> bytes | None:
    return files.read_bytes(path) if path.is_file() else None


def _text(data: bytes | None) -> str:
    return (data or b"").decode("utf-8-sig", "replace")


def _files(ctx: Context, task: Task) -> list[str]:
    folder = work_store.work_dir(ctx, task.app or "", task.work or "")
    names = [*_names(task)]
    if task.data["acceptance"] and not task.data.get("reopened"):
        names.append(f"{phases.ACCEPTANCE}/*")
    return [str(folder / name) for name in names]


def _setup(ctx: Context, task: Task) -> RunSetup:
    from . import acceptance                                     # it uses this module
    work = work_runs.now(ctx, task)
    # a brief with tests: the check may change them too (empty for a plan, and for a brief without any)
    tests = acceptance.snapshot(work.dir) if task.phase == "brief_check" else {}
    task.data["acceptance"] = tests
    if task.data.get("reopened"):
        task.data["tests"] = acceptance.of_step(work.dir, task.step)
    task.data["before"] = {name: _bytes(work.dir / name) for name in _names(task)}
    if task.phase == "plan_check":
        task.data["problems"] = plan.problems(ctx, work)
    elif tests:
        task.data["problems"] = _test_problems(ctx, work)
    ready = work_runs.setup(ctx, task, may_write=(phases.ACCEPTANCE,) if tests else ())
    return replace(ready, wrap_up_message=WRAP_UP)


def _test_problems(ctx: Context, work: Work) -> list[str]:
    """What the acceptance tests of the group that is next lack."""
    from . import acceptance, briefs
    group = briefs.next_group(work)
    return [] if group is None else acceptance.problems(ctx, work, group)


def _prompt(ctx: Context, task: Task) -> str:
    work = work_runs.now(ctx, task)
    key = queue.check_key(task.phase or "", task.step)
    checker = queue.NAMES.get(task.player, "Claude")
    writer = queue.NAMES.get(str(table(work.item, "written_by").get(key)), "Claude")
    if writer == checker:
        writer = f"another {writer} run"
    values = work_runs.values(ctx, task, work)
    folder = values["workdir"]
    audits = ""
    if (work_store.workdir(work.dir, work.item) / plan.AUDITS).is_dir():
        audits = (f", and the audits (`{folder}\\{plan.AUDITS}\\AUDIT_INDEX.md` and the `AUDIT.md` files it lists), "
                  "which say what the code does and where")
    if task.phase == "plan_check":
        code = f"; look through `{folder}\\` for the existing code it changes{audits}" if work.item.get("kind") == "repo" \
            else ""
        said = ("**A program found these wrong in the plan; fix them too:**\n"
                + "".join(f"- {line}\n" for line in task.data.get("problems", [])))
        values.update(
            what="plan", file=plan.PLAN, extra_checks=EXTRA_PLAN,
            also=", and in `PROGRESS.md` when a step's line changes (the same numbers and format)",
            read_list=("`PROPOSAL.md` (the user's lines under \"Your notes\" override the rest), `FORM.md` if there is "
                       f"one, then `PLAN.md` and `PROGRESS.md`{code}"),
            problems=PLAN_FORM + ("\n" + said if task.data.get("problems") else ""))
    else:
        from . import acceptance
        brief = f"steps\\{task.data.get('brief')}"
        extra = EXTRA_BRIEF
        if task.data["acceptance"]:
            note = acceptance.check_note(ctx, work, task.step, bool(task.data.get("reopened")))
            extra += "\n   " + note
        values.update(
            what="brief", file=brief, also="", extra_checks=extra, problems="",
            read_list=("`PLAN.md` (its conventions, shared design and the sections of the steps this brief covers), "
                       f"`GUIDE.md`, the code in `{folder}\\` these steps build on{audits}, then `{brief}`"))
        if task.data.get("reopened"):
            signed = _names(task)[0].replace("/", "\\")
            values.update(what="changed acceptance tests", file=signed,
                          also=" (your own note: it isn't there yet), and in the tests named above",
                          read_list=f"`{brief}`, then the tests named below and `steps\\acceptance\\MANIFEST.json`")
    return phases.render_prompt(ctx, "execute_check.md", **values, writer=writer, checker=checker, weight=WEIGHT)


def _tries_key(task: Task) -> str:
    return runs.tries_key("execute", work=task.work, phase=task.phase, step=task.step)


def _why_unfinished(ctx: Context, task: Task, work: Work, result: RunResult, main: str) -> str:
    """"" for a check that is finished, else why it isn't. `main`: the file it checks, below the work's folder."""
    if not result.stop.startswith("finished"):
        return "the check was cut short"
    if not finished(_text(task.data["before"][main]), _text(_bytes(work.dir / main))):
        return 'it added no "## Checked by" section'
    if task.phase == "plan_check":
        new = [line for line in plan.problems(ctx, work) if line not in task.data.get("problems", [])]
        if new:
            return f"it broke the plan's form: {new[0]}"
    elif task.data["acceptance"] and not task.data.get("reopened"):
        new = [line for line in _test_problems(ctx, work) if line not in task.data.get("problems", [])]
        if new:
            return f"it broke the tests: {new[0]}"
    return ""


def _put_back(folder: Path, before: Mapping[str, bytes | None]) -> None:
    for name, data in before.items():
        path = folder / name
        if data is None:
            files.unlink(path)
        elif _bytes(path) != data:
            files.write_bytes(path, data)


def _settle(ctx: Context, task: Task, result: RunResult, bash: Callable[..., Any] = wsl.bash) -> Settled:
    """A finished check is recorded with its questions. Any other is put back as it was, and after the last try that
    counts it is named as never made."""
    from . import acceptance
    key = queue.check_key(task.phase or "", task.step, bool(task.data.get("reopened")))
    main = _names(task)[0]
    tests = task.data["acceptance"]
    again = False                                       # changed tests run on the throwaway version, outside the lock
    if tests and result.stop.startswith("finished"):
        again = acceptance.after_check(ctx, work_runs.now(ctx, task), tests, bash)

    def take(work: Work) -> Settled:
        before = task.data["before"]
        why = _why_unfinished(ctx, task, work, result, main)
        if why:
            _put_back(work.dir, before)
            if tests:
                acceptance.put_back(work.dir, tests)
            if runs.try_verdict(False, result.stop) == "count" and work_runs.last_try(ctx, Config(ctx.config), task):
                give_up(work, key, why)
            return Settled(False, why)
        note = ""
        if tests:
            note = acceptance.keep(work.dir, tests)
            if again:
                acceptance.recheck(work.dir)
        checked(ctx, work, key, task.player, result.run_id)
        take_questions(ctx, work, key, _text(_bytes(work.dir / main)), result.run_id)
        kept = dict.fromkeys([*before, *tests, *(acceptance.snapshot(work.dir) if tests else {})])
        return Settled(True, note, kept=tuple(kept))

    label = "plan check" if task.phase == "plan_check" else f"brief check of step {task.step:02d}"
    return work_runs.settle(ctx, task, result, label, take)


for _name, _checks in (("plan_check", "plan"), ("brief_check", "brief")):
    phases.REGISTRY.register(phases.Phase(
        name=_name, flow="build", job=None, role="check", cost_key="check", setup=_setup, prompt=_prompt,
        writable=_files, wrap_up_writable=_files, settle=_settle, tries_key=_tries_key, checks=_checks))
