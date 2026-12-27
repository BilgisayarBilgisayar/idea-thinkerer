"""A step of an app is built (G6b brief, step 45; SPEC 5.3, 5.5, 5.11): which step is next, what its run gets and may
write, and how it ends. v1's step phase of `idle_runner.run_execute`. PROGRESS.md is the program's (E46), and the code of
a run that was cut short stays where it is, that of a failed one is put back."""
from __future__ import annotations

import argparse
import contextlib
import fnmatch
import re
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import Config
from ..engine import bases, phases, queue, trigger, wsl
from ..engine.decide import Task
from ..engine.phases import RunResult, RunSetup, Settled
from ..store import files, history, journal, runs
from ..store import work as work_store
from ..store.work import Step, Work
from . import acceptance, briefs, checks, form, gates, group_checks, plan, putback, reads, registry, rules, work_runs
from .work_runs import Wait, code_of, rows, table

if TYPE_CHECKING:
    from ..context import Context

KEPT = ".tries/progress.md"
NOTES, QUESTION = "Notes for the next run", "Question for you"
CLASHES = ("holds another file already", "isn't a plain path")     # what of `acceptance.activate` the planner can fix
_PLANNER = re.compile(r"[\s*_`>]*for the planner\b", re.IGNORECASE)
REPORT_RAN = ("what changed, file by file; what you ran (installs, tests and the app, each with its result, such as "
              "`pytest -q`: 14 passed); and what the next step needs to know.")
REPORT_UNRUN = "what changed, file by file; how you checked it without running anything; and what the next step needs to know."
INTERRUPTED = ("\n**The previous run on this item was stopped before it finished ({why}).** Check the files and the "
               "notes in PROGRESS.md, then finish or redo the step.\n")
PROBLEMS = "\n**The last try at this step didn't pass.** What stopped it:\n"
TESTS = ("- **This step's acceptance tests** are in `{folder}\\`: {tests}. Another run wrote them to check your work: they "
         "have to pass, and you don't change them. If one of them is wrong, don't work around it: set `State: BLOCKED` in "
         "`PROGRESS.md`, add a `## Question for you` section that starts with `For the planner:` and says which test and "
         "why, and stop.\n")
BLOCKS = "\n**The building blocks the plan uses:**\n\n{blocks}\n"


def _key(step: int) -> str:
    return f"step-{step:02d}"


def _next_step(work: Work) -> Step | None:
    return next((s for s in work.progress.steps if not s.done), None) if work.progress else None


def begun_part(ctx: Context, cfg: Config, work: Work) -> Task | Wait | None:
    """A step that has begun goes first: a check's fix would take back what lies uncommitted in the code folder."""
    step = _next_step(work)
    if step is None or putback.owner(work) != _key(step.n):
        return None
    for part in (briefs.brief_part, acceptance.trial_part, checks.brief_check_part, acceptance.seal_part, step_part):
        if (got := part(ctx, cfg, work)) is not None:
            return got
    return None


def step_part(ctx: Context, cfg: Config, work: Work) -> Task | Wait | None:
    """B035: the first step that isn't done, at its own cost."""
    step = _next_step(work)
    if step is None or work.progress is None:
        return None
    if work.progress.state == "BLOCKED":
        return Wait("blocked", {"question": work.progress.question})
    if work_runs.used_up(ctx, cfg, work, "step", step.n):
        listed = table(work.item, "problems").get(_key(step.n))
        said = f" ({str(listed[0]).partition(chr(10))[0]})" if isinstance(listed, list) and listed else ""
        return Wait("failed_twice", {"what": f"step {step.n:02d} ({work_store.step_title(step.text)}){said}"})
    if (brief := work_store.briefs_written(work.dir).get(step.n)) is None:
        return None
    return work_runs.task(ctx, cfg, work_runs.build_of(ctx, work), "step", f"step {step.n:02d}", step=step.n,
                          cost=step.cost, brief=brief)


def _bodies(text: str, heading: str) -> list[str]:       # of each "## heading" that says something
    return [body for title, body in work_store.md_sections(text) if body and title.lower().startswith(heading.lower())]


def _replaced(text: str, heading: str, bodies: Sequence[str]) -> str:
    """`text` with every "## heading" section taken out, and `bodies` as one where the first was (at the end if none)."""
    parts = re.split(r"(?m)^(?=## )", text)
    hit = [n for n, part in enumerate(parts) if part.lower().startswith(f"## {heading.lower()}")]
    new = "\n".join((f"## {heading}", *bodies)) + "\n" if bodies else ""
    if not hit:
        return f"{text.rstrip(chr(10))}\n\n{new}" if new else text
    rest = [part for n, part in enumerate(parts) if n not in hit]
    rest.insert(hit[0], new + ("\n" if new and hit[0] < len(rest) else ""))
    return "".join(rest)


def progress_after(before: str, after: str, *, done: int = 0, day: str = "") -> str:
    """Rule 5: the text from `before` a run, with its notes and question out of `after`; `done`: the step to tick."""
    bom = work_store.BOM if before.startswith(work_store.BOM) else ""
    newline = "\r\n" if "\r\n" in before else "\n"
    text, ran = (t.removeprefix(work_store.BOM).replace("\r\n", "\n") for t in (before, after))
    if notes := _bodies(ran, NOTES):
        if not any(title.lower() == "steps" for title, _ in work_store.md_sections(ran)):
            notes = _bodies(text, NOTES) + notes            # the run emptied the file, so nothing of before goes
        text = _replaced(text, NOTES, notes)
    if work_store.parse_progress(ran).state == "BLOCKED" and (asked := _bodies(ran, QUESTION)):
        text = work_store.set_state(_replaced(text, QUESTION, asked), "BLOCKED")

    def tick(line: str) -> str:
        found = work_store.STEP_RE.match(line)
        if not found or int(found[2]) != done:
            return line
        line = line.replace("[ ]", "[x]", 1).rstrip()
        return line if work_store.DONE_RE.search(line) else f"{line} done {day}"

    if done:
        text = "\n".join(map(tick, text.split("\n")))
    return bom + text.replace("\n", newline)


def _text(path: Path) -> str:       # as it is, its BOM and line ends too; "" when it isn't there
    return (work_runs.bytes_of(path) or b"").decode("utf-8", "replace")


@contextlib.contextmanager
def _locked(ctx: Context, work: Work) -> Iterator[None]:
    with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT), \
            ctx.lock(work_store.lock_key(work.app, work.id), timeout=journal.LOCK_TIMEOUT):
        yield


def _take_progress(work: Work) -> str:
    """PROGRESS.md gets what counts of what a run left in it, and the text from before the run goes: that text, "" when
    none was kept. The caller holds the journal's lock and the work's."""
    kept, path = work.dir / KEPT, work.dir / work_store.PROGRESS
    if not kept.is_file():
        return ""
    before = _text(kept)
    files.write_bytes(path, progress_after(before, _text(path)).encode("utf-8"))
    files.unlink(kept)
    return before


def upkeep(ctx: Context) -> None:
    """A run that a power cut ended: nobody looked at it, so its ticks and its DONE don't count."""
    for work in work_store.all_work(ctx):
        if (work.dir / KEPT).is_file():
            try:
                with _locked(ctx, work):
                    _take_progress(work)
            except Exception:
                ctx.log.exception("%s/%s: PROGRESS.md couldn't be put right", work.app, work.id)


def settings(ctx: Context, work: Work) -> tuple[bool, dict[str, Any], list[str]]:
    """R050 (`Hooks.base_settings`): whether a step would have commands now, its network and its deny rules."""
    try:
        eff = rules.effective(ctx, work.app, work.id)
        commands = bool(eff.values["commands"]) and trigger.ubuntu_wanted(ctx.config, argparse.Namespace())
        deny = reads.run_deny(ctx, work.app, work.id, commands=commands, folders=[work.dir])
    except rules.RulesUnreadable:
        return False, {}, []
    return commands, form.network(eff, form.of(work)) if commands else {}, deny


def _exclude(code: Path, lines: Sequence[str]) -> None:
    """B012: the build outputs of the app's forms stay out of its history."""
    path = code / ".git" / "info" / "exclude"
    have = files.read_text(path, "") or ""
    if missing := [line for line in lines if line not in have.splitlines()]:
        files.write_text(path, "\n".join([have.rstrip("\n"), *missing]) + "\n")


def _setup(ctx: Context, task: Task) -> RunSetup:
    """Rule 3, in its order. A second call for one run (a shared start) changes nothing."""
    work = work_runs.now(ctx, task)
    group = briefs.next_group(work)
    if group is None or group.first != task.step:
        raise work_runs.NotNow(briefs.NO_STEP)
    try:
        family = briefs.family(ctx, Config(ctx.config), work, group)
    except files.Locked as err:
        raise work_runs.NotNow(registry.BUSY) from err
    if family != ("gemini" if task.player == "gemini" else "claude"):
        raise work_runs.NotNow(f"The group of step {task.step:02d} is built by {queue.NAMES[family]}.")
    owner, code, was = _key(task.step), code_of(work), None
    if (code / ".git").is_dir():
        was = putback.resume(work, code, owner)
        if was is None:
            putback.recover(ctx, work, code)
    ready = work_runs.setup(ctx, task, commands=True)
    if not (code / ".git").is_dir():
        raise work_runs.NotNow(group_checks.NO_GIT)
    _exclude(code, form.git_excludes(form.of(work)))
    if "gates_ok" not in task.data:
        task.data["gates_ok"] = gates.ready(ctx, work)
    if fresh := was is None:
        try:
            was = putback.begin(work, code, owner)
        except OSError as err:
            raise work_runs.NotNow(f"The code folder can't be read ({type(err).__name__}).") from err
    task.data["was"] = was
    if why := acceptance.activate(ctx, work, task.step):           # after `begin`: the tests are the run's own files
        if fresh:                                                   # nothing of a run is there: it hasn't begun
            putback.put_back(work, code, was, owner)
            putback.end(work)
        if clash := [line for line in why if any(words in line for words in CLASHES)]:
            with contextlib.suppress(work_store.WorkError, files.Locked):
                acceptance.reopen(ctx, work, task.step, "; ".join(clash))
        raise work_runs.NotNow("; ".join(why))
    try:
        briefs.copy_blocks(ctx, work)
    except (files.Locked, OSError, ValueError) as err:
        raise work_runs.NotNow(f"A building block couldn't be copied ({type(err).__name__}).") from err
    files.write_bytes(work.dir / KEPT, files.read_bytes(work.dir / work_store.PROGRESS))
    report = work_store.report_path(work.dir, task.step)
    others = (p for p in (work.dir / "steps").iterdir() if p.is_file() and p != report)
    return replace(ready, protected=tuple(map(str, (*acceptance.copies(work), work.dir / plan.PLAN, *others))))


def _wrap_up(ctx: Context, task: Task) -> list[str]:
    folder = work_store.work_dir(ctx, task.app or "", task.work or "")
    return [str(folder / work_store.PROGRESS), str(work_store.report_path(folder, task.step))]


def _writable(ctx: Context, task: Task) -> list[str]:
    folder = work_store.work_dir(ctx, task.app or "", task.work or "")
    return [str(code_of(work_runs.now(ctx, task)) / "*"), *_wrap_up(ctx, task), str(folder / "alt-*" / "*")]


def _prompt(ctx: Context, task: Task) -> str:
    work = work_runs.now(ctx, task)
    values = work_runs.values(ctx, task, work)
    folder, number = values["workdir"], f"{task.step:02d}"
    text = next((s.text for s in work.progress.steps if s.n == task.step), "") if work.progress else ""
    named = {"step": number, "brief": str(task.data["brief"])}
    if task.data.get("base"):                                       # R051: a copy of the shared start
        read_first = phases.render_prompt(ctx, "step_read_fork.md", **named,
                                          changes=str(task.data.get("base_changes") or bases.NO_CHANGES))
        values["rules"] = "The rules for every idle run, above, still apply."
    else:
        read_first = phases.render_prompt(ctx, "step_read.md", **named)
    last = table(work.item, "last_run")
    cut = work.interrupted and last.get("phase") == "step" and last.get("step") == task.step      # S028
    failed = table(work.item, "problems").get(_key(task.step))
    problems = PROBLEMS + "".join("- " + str(line).replace("\n", "\n  ") + "\n"
                                  for line in failed) if isinstance(failed, list) else ""
    code = code_of(work)
    mine = ", ".join(f"`{p.relative_to(code).as_posix()}`" for p in acceptance.copies(work, task.step))
    audits = phases.render_prompt(ctx, "audit_step.md", workdir=folder, audit_format=(
        ctx.code / "prompts" / "audit_format.md").read_text(encoding="utf-8").strip()) if (code / plan.AUDITS).is_dir() else ""
    values.update(
        named, step_text=text, read_first=read_first, interrupted=INTERRUPTED.format(why=work.interrupted) if cut else "",
        problems=problems, acceptance=TESTS.format(folder=folder, tests=mine) if mine else "",
        blocks=BLOCKS.format(blocks=blocks) if (blocks := plan.blocks_text(ctx, work)) else "", audits=audits,
        max_alt=str(ctx.config["runs"]["max_alternatives_per_step"]),
        report_checks=REPORT_RAN if task.data.get("commands") else REPORT_UNRUN)
    return phases.render_prompt(ctx, "execute_step.md", **values)


def _gates(ctx: Context, work: Work, step: int, bash: Callable[..., Any]) -> gates.Verdict:
    passed = work.item.get("passed")
    try:
        return gates.run_all(ctx, work, before=passed if type(passed) is int else None, bash=bash, step=step)
    except Exception as err:            # whatever it is, the run's work isn't judged by it
        ctx.log.exception("%s/%s: the gates of a step didn't run", work.app, work.id)
        return gates.Verdict((gates.Gate("the checks", "broken", type(err).__name__),))


def _built(name: str, patterns: Sequence[str]) -> bool:
    """Whether `name` is a build output, by git's exclude lines of the two forms that have them."""
    *folders, last = name.split("/")
    return any(p[:-1] in folders if p.endswith("/") else fnmatch.fnmatchcase(last, p) for p in patterns)


def _settle(ctx: Context, task: Task, result: RunResult, bash: Callable[..., Any] = wsl.bash) -> Settled:
    """Rule 6's table, and rule 8."""
    work = work_runs.now(ctx, task)
    step, key, code, before = task.step, _key(task.step), code_of(work), task.data["was"]
    path, report = work.dir / work_store.PROGRESS, work_store.report_path(work.dir, step)
    try:
        with _locked(ctx, work):                        # first of all: the gates read PROGRESS.md too
            ran = work_store.parse_progress(_text(path))
            was = _take_progress(work)
    except files.Locked:
        return Settled(False, registry.BUSY, counts=False)
    if putback.head(code) != before.head:               # the run committed by itself
        history.output(code, "reset", "-q", "--mixed", before.head)
    work = work_runs.now(ctx, task)
    progress = work.progress
    asked = progress.question if progress and progress.state == "BLOCKED" else ""
    finished = result.stop.startswith("finished")
    reported = bool(work_runs.bytes_of(report))
    said = reported or any(s.n == step and s.done for s in ran.steps)
    verdict = _gates(ctx, work, step, bash) if finished and said and not asked else None
    failed: list[str] = []
    if not finished and runs.try_verdict(False, result.stop) == "count":
        failed = [f"the run ended without finishing: {result.stop}"]
    elif finished and not said and not asked:
        failed = ["neither a report nor a tick says the step is done"]
    elif verdict and not verdict.ok and (not verdict.broken or task.data.get("gates_ok")):
        failed = [f"{g.name}: {g.why}\n" + "\n".join(g.out.splitlines()[-20:])
                  for g in verdict.gates if g.state in ("failed", "broken")]
    broke = verdict.broken if verdict and not failed else ""
    for_planner = bool(not failed and _PLANNER.match(asked))        # rule 8: a test the builder calls wrong
    if for_planner:
        try:
            acceptance.reopen(ctx, work, step, asked)               # it takes the lock itself
        except (work_store.WorkError, files.Locked):
            for_planner = False                                     # opened once already: the user's
    green = verdict is not None and verdict.ok
    if verdict and green:
        done = putback.changed(code, before)
        title = next((s.text for s in progress.steps if s.n == step), "") if progress else ""
        putback.commit(work, code, done, f"step {step:02d}: {work_store.step_title(title)}")
        outputs = form.git_excludes(form.of(work))
        putback.restore(code, before, [n for n in done.theirs if not _built(n, outputs)])      # RECIPE 21.4, 21.5
    elif failed:
        kept = putback.put_back(work, code, before, f"{key}-{result.run_id}")
    if green or failed:
        putback.end(work)

    def take(work: Work) -> Settled:
        mine = (work_store.PROGRESS, work_store.ITEM, *([f"steps/{report.name}"] if report.is_file() else []))
        gates.note(ctx, work, verdict.passed if verdict and green else None, bool(broke))
        if verdict and green:
            day = time.strftime("%Y-%m-%d", time.localtime(ctx.clock()))
            files.write_bytes(path, progress_after(_text(path), _text(path), done=step, day=day).encode("utf-8"))
            work_runs.note_problems(work, key, [])
            item = work_store.load_item(work.dir) or {}
            item["noted"] = [f"{g.name}: {line}" for g in verdict.gates if g.state == "noted"
                             for line in (g.why, *g.out.splitlines()) if line.strip()]
            if result.ubuntu and result.commands:                   # B054
                tested = item.get("tested_steps")
                item["tested_steps"] = sorted({*(tested if isinstance(tested, list) else []), step})
            if not reported:
                item["gaps"] = [*rows(item, "gaps"), {"where": key, "what": "the step has no report", "at": ctx.clock()}]
            work_store.save_item(work.dir, item)
            return Settled(True, kept=mine)
        if failed:
            if was:
                files.write_bytes(path, was.encode("utf-8"))        # PROGRESS.md as before
            if report.is_file():
                files.write_bytes(kept / "report.md", files.read_bytes(report))
                files.unlink(report)
            if verdict:
                files.write_text(kept / "checks.txt", "\n\n".join(f"{g.name}: {g.state}: {g.why}\n{g.out}"
                                                                 for g in verdict.gates))
            where = f"the try's patch, files, report and checks are in `{kept.relative_to(work.dir)}`"
            work_runs.note_problems(work, key, [*failed, where])
            return Settled(False, failed[0].partition("\n")[0], kept=mine)
        if broke:
            why = f"the checks couldn't run ({broke}); the work is still there"
            work_runs.note_problems(work, key, [why])
            return Settled(False, why, counts=False, kept=mine)
        if for_planner:
            text, newline = files.read_doc(path)
            files.write_doc(path, work_store.set_state(_replaced(text, QUESTION, ()), "ACTIVE"), newline)
            return Settled(finished, "an acceptance test goes back to the planner", kept=mine)
        if asked:
            return Settled(finished, "the run asks a question of you", kept=mine)
        return Settled(False, "the step was cut short", kept=mine)

    return work_runs.settle(ctx, task, result, f"step {step:02d}", take)


phases.REGISTRY.register(phases.Phase(
    name="step", flow="build", job="step", role="execute", cost_key="step", setup=_setup, prompt=_prompt,
    writable=_writable, wrap_up_writable=_wrap_up, settle=_settle, tries_key=work_runs.tries_key))
