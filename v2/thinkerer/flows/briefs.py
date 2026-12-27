"""The briefs of a build (G6 brief, step 44; SPEC 5.3–5.5, RECIPE 4.2d–e and 8): the groups, a brief for each with the
phase "brief", and the one family that builds a group. From v1's brief run (`idle_runner.py`'s `brief_values` and
`settle_brief_map`, `tasks.py`'s choice of the next group).

A part only reads. A brief that lacks something isn't thrown away: it stays, the list is kept in `item.json`
(`problems["brief-NN"]`, NN the brief's first step) and the next run changes only that.
"""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import Config
from ..engine import bases, phases, queue, quota, usage
from ..engine.decide import Task
from ..engine.phases import RunResult, RunSetup, Settled
from ..store import apps, files, journal, plans, runs
from ..store import work as work_store
from ..store.work import Step, Work
from . import maps, plan, registry, work_runs
from .work_runs import Wait, table

if TYPE_CHECKING:
    from ..context import Context

RECIPE_VERSION = "1.6"
# RECIPE 8's silent questions, by their short names (a test holds them against RECIPE.md), with what each asks
QUESTIONS = ("broken input", "outside input", "limits", "repeated calls", "at the same time", "time", "windows",
             "text and language", "stored formats", "offline", "failure", "packages", "keys and passwords",
             "privacy and reach")
HINTS = (
    "a file missing, empty or broken; a number that is NaN, Infinity, a bool or far out of range",
    "text from the internet, a file of the user's or a program's output that is huge, odd or holds instructions",
    "is each limit \"less than\" or \"at most\", and in which unit",
    "does a second call with the same input replace, merge or refuse",
    "which lock is held; two threads, runs or devices at once",
    "which clock; time zones, daylight saving, a phone that slept a day",
    "line endings and BOMs, a refused delete or rename, spaces, reserved names, case, links",
    "text compares the same in every language (Turkish I and i); numbers and dates stored one fixed way",
    "which stored file changes, how older ones are read; no data of the user's is lost",
    "what happens without internet, and what waits until it is back",
    "what is left behind when it fails halfway, and what the user sees",
    "which, why, from where, at which pinned version",
    "where they are kept: never in code, history, a prompt or a log",
    "what can reach the network, a log or a public repository; what the app may touch")
ATTACHED = "List the attachments these steps use under the brief's “Read first”, each with what to take from it."
AUDITS_READ = ("Start with the audits: `{work}\\" + plan.AUDITS + "\\AUDIT_INDEX.md`, then the `AUDIT.md` of each unit "
               "these steps use or change. They say what the code does and where, so read code only where they don't "
               "answer: the files these steps change, and the parts of others they call into. ")
MAP_CODE = ("\n   If these steps create folders or files that no `code:` line in `MAP.md` names yet, add them to the "
            "`code:` line of the part each step builds (its `(part: <id>)` tag), relative to `{workdir}\\`. Change "
            "nothing else in `MAP.md`.")
AGAIN = "\n**Your brief is there. Change only what these name.** A program found them missing or wrong:\n"
DRAFT_NOTE = ("\n**An earlier run started this brief and was cut short.** Its draft is `steps\\{name}`: read it first "
              "and finish it rather than starting again.\n")
BLOCKS_INTRO = ("\n**The building blocks the plan uses.** Follow each one's notes below (those for briefs above all). "
                "Their files to read are in `" + phases.BLOCKS + "\\<name>\\`, a copy you don't change:\n\n{blocks}\n")
UNKNOWN = "not known: take the safer reading"
SECTIONS = ("Goal", "Files", "Interfaces", "Behaviour", "Tests", "Not in this step")
NO_STEP = "No step of it is left to write a brief for."
SHOWN = 5                          # of the problems, in what Needs you says
TESTS_ASK = """
9. **Acceptance tests** (an exception to point 2), in `steps\\acceptance\\`: a few for each step, in the app's own
   language and test runner, from what the brief fixes and nothing it leaves open. A program runs them before a step
   counts as done, and whoever codes it can't change them, so don't name them in the brief. List them in
   `steps\\acceptance\\MANIFEST.json`:
   `{"tests": [{"file": "P1_loop_test.py", "step": 3, "promises": ["P1"], "target": "tests/acceptance/test_loop.py"}], "run": "<command> {files}"}`
   `file` is the test's name in that folder, `target` where a copy of it goes in `<workdir>\\` (a new file of its own),
   and `run` begins like the plan's test command, `<test>`, with `{files}` where the targets go. Every step needs at
   least one test, unless it has nothing to try: then its section says `nothing to try: <why>`."""

_SUBHEAD = re.compile(r"(?mi)^###[ \t]+Silent questions\b[^\n]*$")
_STEP = re.compile(r"Step\s+0*(\d+)\b", re.IGNORECASE)
_ANSWER = re.compile(r"^[ \t]*(?:(?:[-*+]|\d+\.)[ \t]+)?\**[ \t]*("
                     + "|".join(q.replace(" ", r"[ \t]+") for q in sorted(QUESTIONS, key=len, reverse=True))
                     + r")[ \t]*\**[ \t]*:\**(.*)$", re.IGNORECASE)
_URL = re.compile(r"https?://[^\s`'\"<>()\[\]{}]*", re.IGNORECASE)
_HOST = re.compile(r"https?://([^/:?#]*)", re.IGNORECASE)
_DAY = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")


# --- the groups -----------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Group:
    first: int
    last: int
    look: bool
    steps: tuple[Step, ...]                       # the steps of it that aren't done


def groups(work: Work) -> list[Group]:
    """B047: all of them, in step order: PLAN.md's "## Brief groups", a step outside them alone. A group of a v1 plan
    that mixes function and Look steps is one for each kind."""
    steps = sorted(work.progress.steps, key=lambda s: s.n) if work.progress else []
    planned = work_store.parse_groups(files.read_text(work.dir / plan.PLAN) or "") or ()
    found: list[tuple[tuple[tuple[int, int], bool], list[Step]]] = []
    for step in steps:
        key = (work_store.group_of(planned, step.n), work_store.is_look_step(step.text))
        if not found or found[-1][0] != key:
            found.append((key, []))
        found[-1][1].append(step)
    return [Group(run[0].n, run[-1].n, look, tuple(s for s in run if not s.done)) for (_, look), run in found]


def next_group(work: Work) -> Group | None:
    """B050: the group of the first step that isn't done, from that step to its last one that isn't."""
    for group in groups(work):
        if group.steps:
            return replace(group, first=group.steps[0].n, last=group.steps[-1].n)
    return None


def previous(work: Work, group: Group) -> Group | None:
    """The group that was built before it."""
    before = [g for g in groups(work) if g.last < group.first]
    return before[-1] if before else None


def _brief_of(work: Work, group: Group) -> tuple[str, int]:
    """(the name of the group's brief file, its first step): the one on disk that covers it, else the one to write."""
    on_disk = work_store.briefs_written(work.dir).get(group.first)
    name = on_disk or work_store.brief_path(work.dir, group.first, group.last).name
    return name, work_store.brief_first(name)


def _key(number: int) -> str:
    return f"brief-{number:02d}"


def _label(group: Group) -> str:
    return f"step {group.first:02d}" if group.last == group.first else f"steps {group.first:02d} to {group.last:02d}"


# --- what a brief must have -----------------------------------------------------------------------------------------

def _answered(body: str) -> set[str]:
    """The questions a section's `### Silent questions` answer: a name and after its colon a word, or lines below."""
    found: set[str] = set()
    for heading in _SUBHEAD.finditer(body):
        rest = body[heading.end():]
        end = re.search(r"(?m)^#{1,3}[ \t]", rest)
        lines = (rest[:end.start()] if end else rest).split("\n")
        for i, line in enumerate(lines):
            if not (match := _ANSWER.match(line)):
                continue
            below = lines[i + 1] if i + 1 < len(lines) else ""
            if match[2].strip() or below[:1] in (" ", "\t") and below.strip():
                found.add(" ".join(match[1].casefold().split()))
    return found


def silent(brief: str, group: Group) -> list[str]:
    """E56: one line for each step of the group that leaves some of the 14 unanswered; the shared section answers for
    all of them. A Look group isn't asked."""
    if group.look:
        return []
    shared: set[str] = set()
    own: dict[int, set[str]] = {}
    for heading, body in work_store.md_sections(brief):
        if found := _STEP.match(heading):
            own.setdefault(int(found[1]), _answered(body))
        elif heading.casefold().startswith("shared by these steps"):
            shared |= _answered(body)
    out = []
    for step in group.steps:
        missing = [q for q in QUESTIONS if q not in shared | own.get(step.n, set())]
        if missing:
            out.append(f"step {step.n:02d} doesn't answer: {', '.join(missing)}")
    return out


def _undated(text: str) -> list[str]:
    """E85: a web address outside this PC without a day on its line. Code blocks are formats and examples, not
    quotes, so they aren't looked at."""
    where, out = "the top of the brief", []
    for line in work_store.FENCE_RE.sub("", text.replace("\r\n", "\n")).split("\n"):
        if line.startswith("## "):
            found = _STEP.match(line[3:].strip())
            where = f"step {int(found[1]):02d}" if found else line[3:].strip()
        urls = [u for u in _URL.findall(line) if (host := _HOST.match(u)) and
                host[1].rstrip(".").casefold() not in ("", "127.0.0.1", "localhost")]
        if urls and not _DAY.search(_URL.sub("", line)):
            out.append(f"{where}: {urls[0].rstrip('.,;:')} has no day (YYYY-MM-DD) on its line")
    return out


def _unbuilt_needs(work: Work, group: Group) -> list[str]:
    """What a step of the group needs of a step that isn't built and isn't in the group."""
    made = plans.steps_of(plan.doc(work.dir / plan.PLAN)[0])
    done = {s.n for s in work.progress.steps if s.done} if work.progress else set()
    mine = {s.n for s in group.steps}
    return [f"step {n:02d} needs `{name}` of step {int(at):02d}, which isn't built yet"
            for n in sorted(mine) for name, at in made.get(n, plans.Made()).needs
            if at.isdigit() and int(at) not in done | mine]


def _version(item: dict[str, Any], number: int) -> str:
    """E56: the recipe version the group's brief follows; it never changes while the group is built."""
    kept = table(item, "recipe").get(f"{number:02d}")
    return kept if isinstance(kept, str) else RECIPE_VERSION


def problems(ctx: Context, work: Work, group: Group) -> list[str]:
    """What the group's brief lacks, one line each."""
    name, number = _brief_of(work, group)
    text, unread = plan.doc(work.dir / "steps" / name)
    if unread:
        return [unread]
    out = []
    lines = text.split("\n")
    version = _version(work.item, number)
    if len(lines) < 2 or lines[1].strip().strip("*_ ").rstrip(".") != f"Recipe {version}":
        out.append(f'the second line doesn\'t say "Recipe {version}"')
    sections: dict[int, str] = {}
    for heading, body in work_store.md_sections(text):
        if found := _STEP.match(heading):
            sections.setdefault(int(found[1]), body)
    there = []
    for step in group.steps:
        section = sections.get(step.n)
        if section is None:
            out.append(f"step {step.n:02d} has no `## Step {step.n:02d}` section")
            continue
        there.append(step)
        lacks = [f"`### {part}`" for part in SECTIONS if not re.search(rf"(?mi)^###[ \t]+{part}\b", section)]
        if lacks:
            out.append(f"step {step.n:02d} has no {', '.join(lacks)}")
    out += silent(text, replace(group, steps=tuple(there)))      # one without a section is named above
    out += _undated(text) + _unbuilt_needs(work, group)
    from . import acceptance                                     # it uses this module
    if acceptance.wanted(work):
        out += acceptance.problems(ctx, work, group)
    return out


# --- the part -------------------------------------------------------------------------------------------------------

def brief_part(ctx: Context, cfg: Config, work: Work) -> Task | Wait | None:
    """B038, B049: the brief of the next group, when its first step has none or the one there lacks something. The
    parts before this one see to the guide book's yes and the group check of the group before."""
    group = next_group(work)
    if group is None or work.progress is None:
        return None
    name, number = _brief_of(work, group)
    listed = table(work.item, "problems").get(_key(number))
    if work.progress.state == "BLOCKED":
        return Wait("blocked", {"question": work.progress.question})
    from . import acceptance                                     # it uses this module
    tests, steps = acceptance.listed(work.dir).get("tests", []), {s.n for s in group.steps}
    reopened = any(t.get("reopened") and t["step"] in steps for t in tests)      # a test a builder calls wrong
    if group.first in work_store.briefs_written(work.dir) and not isinstance(listed, list) and not reopened:
        return None
    if group.look and not (work.dir / phases.DESIGN).is_file():
        return Wait("building")                                 # steps 53 and 54 make it before this part
    if work_runs.used_up(ctx, cfg, work, "brief", number):
        said = ""
        if isinstance(listed, list) and listed:
            more = f"; and {len(listed) - SHOWN} more" if len(listed) > SHOWN else ""
            said = f" ({'; '.join(str(line) for line in listed[:SHOWN])}{more})"
        return Wait("failed_twice", {"what": f"the brief for {_label(group)}{said}"})
    data: dict[str, Any] = {"brief": name}
    if effort := work_store.group_effort(files.read_text(work.dir / plan.PLAN) or "", group.first):
        data["effort"] = effort                                 # `trigger._model_and_effort` takes it
    return work_runs.task(ctx, cfg, work_runs.build_of(ctx, work), "brief", f"write the brief for {_label(group)}",
                          step=number, cost=work_store.brief_cost(cfg["costs"], len(group.steps)), **data)


# --- the family -----------------------------------------------------------------------------------------------------

def family(ctx: Context, cfg: Config, work: Work, group: Group) -> str:
    """E40: "claude" or "gemini", who builds the group: chosen once, when its first step is about to start, as the job
    "step" would be picked then, and kept in `item.json`. A rule wins: an app the other family may no longer see goes
    to Claude."""
    now = ctx.clock()
    number = f"{_brief_of(work, group)[1]:02d}"
    project = apps.settings_of(ctx, work.app, ctx.projects)
    privacy = "strict" if work_runs.private(ctx, work) else "normal"
    player, _why = queue.pick("step", cfg, ctx.settings, work.dir, usage.load(ctx.state), privacy=privacy,
                              project=project, now=now, gemini=quota.fresh_quota(ctx.state, now, lambda: None))
    with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
        current = work_store.load_item(work.dir) or {}
        kept = table(current, "family").get(number)
        if kept == "gemini" and not queue.gemini_allowed(privacy, project):
            player = "claude"
        elif kept in ("claude", "gemini"):
            return str(kept)
        chosen = "gemini" if player == "gemini" else "claude"       # Claude in Antigravity is Claude's family
        work_store.update_item(ctx, work.app, work.id, {"family": {**table(current, "family"), number: chosen}})
    return chosen


# --- the run --------------------------------------------------------------------------------------------------------

def copy_blocks(ctx: Context, work: Work) -> None:
    """The files of each block the plan names, copied into the work's `blocks\\<name>\\` for its runs to read, and made
    again when the block changed. No run is given a folder of the program's."""
    for name in plan.block_names(ctx, work):
        source, target = ctx.code / "blocks" / name, files.safe(work.dir, f"{phases.BLOCKS}/{name}")
        wanted, have = _tree(source), _tree(target)
        if wanted != have:
            with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
                if target.is_dir():
                    shutil.rmtree(target)
                for relative, data in wanted.items():
                    files.write_bytes(target / relative, data)


def _tree(folder: Path) -> dict[str, bytes]:
    """{path below the folder: bytes} of its files, without Python's caches."""
    return {path.relative_to(folder).as_posix(): files.read_bytes(path) for path in sorted(folder.rglob("*"))
            if path.is_file() and "__pycache__" not in path.parts}


def _setup(ctx: Context, task: Task) -> RunSetup:
    work = work_runs.now(ctx, task)
    from . import acceptance
    group = next_group(work)
    if group is None:
        raise work_runs.NotNow(NO_STEP)
    tests = not group.look and acceptance.wanted(work)
    ready = work_runs.setup(ctx, task, map_ok=(work.dir / maps.MAP).is_file(),
                            may_write=(phases.ACCEPTANCE,) if tests else ())
    try:
        copy_blocks(ctx, work)
    except files.Locked as err:
        raise work_runs.NotNow(registry.BUSY) from err
    except (OSError, ValueError) as err:
        raise work_runs.NotNow(f"A building block couldn't be copied ({type(err).__name__}).") from err
    task.data.update(group=group, tests=tests, acceptance=acceptance.snapshot(work.dir),
                     before=work_runs.bytes_of(work.dir / "steps" / str(task.data["brief"])),
                     map=work_runs.bytes_of(work.dir / maps.MAP), recipe=_version(work.item, task.step))
    return ready


def _prompt(ctx: Context, task: Task) -> str:
    work = work_runs.now(ctx, task)
    group: Group = task.data["group"]
    name = str(task.data["brief"])
    brief = work.dir / "steps" / name
    draft = work_store.draft_path(brief)
    values = work_runs.values(ctx, task, work, attached=ATTACHED)
    folder = values["workdir"]
    built = [s.n for s in work.progress.steps
             if s.n < group.first and work_store.report_path(work.dir, s.n).is_file()] if work.progress else []
    listed = table(work.item, "problems").get(_key(task.step))
    again = ""
    if isinstance(listed, list) and (brief.is_file() or draft.is_file()):
        again = AGAIN + "".join(f"- {line}\n" for line in listed)
    blocks = plan.blocks_text(ctx, work)
    questions = "" if group.look else "### Silent questions\n" + "".join(
        f"- {q.capitalize()}: <{hint}>\n" for q, hint in zip(QUESTIONS, HINTS))
    audits = (work_store.workdir(work.dir, work.item) / plan.AUDITS).is_dir()
    values.update(
        steps_label=_label(group), brief_file=f"steps\\{name}",
        step_lines="\n".join(f"- {s.n:02d} {s.text}" for s in group.steps),
        previous_report=f"`steps\\{max(built):02d}-report.md` (the step before) " if built else "",
        draft_note=DRAFT_NOTE.format(name=draft.name) if draft.is_file() else "",
        context=bases.brief_context(work.dir, group.first, group.last),
        audits_read=AUDITS_READ.format(work=folder) if audits else "",
        map_code=MAP_CODE.format(workdir=folder) if task.data.get("map") is not None else "",
        blocks=BLOCKS_INTRO.format(blocks=blocks) if blocks else "",
        problems=again, questions=questions, recipe=str(task.data["recipe"]),
        acceptance=_tests_ask(work, folder) if task.data["tests"] else "")
    return phases.render_prompt(ctx, "execute_brief.md", **values)


def _tests_ask(work: Work, workdir: str) -> str:
    """What the brief's run is told of the acceptance tests, the ones of earlier steps that stay as they are included."""
    from . import acceptance
    command = plans.facts(plan.doc(work.dir / plan.PLAN)[0]).test
    said = TESTS_ASK.replace("<command>", command).replace("<workdir>", workdir).replace("<test>", command)
    kept = [f"`{test['file']}`" for test in acceptance.listed(work.dir).get("tests", []) if test.get("sha256")]
    if kept:
        said += f"\n   These belong to earlier steps and stay as they are, in the list too: {', '.join(kept)}."
    return said


def _files(ctx: Context, task: Task) -> list[str]:
    folder = work_store.work_dir(ctx, task.app or "", task.work or "")
    out = [folder / "steps" / str(task.data["brief"]), folder / work_store.PROGRESS]
    if task.data.get("map") is not None:
        out.append(folder / maps.MAP)
    if task.data.get("tests"):
        out.append(folder / phases.ACCEPTANCE / "*")
    return [str(path) for path in out]


def _keep_map(work: Work, before: bytes | None) -> str:
    """A brief run may add only `code:` lines to MAP.md; else the map is put back, and a note says so."""
    path = work.dir / maps.MAP
    after = work_runs.bytes_of(path)
    if before is None or after == before:
        return ""
    _text, note = maps.settle_code_lines(before.decode("utf-8-sig", "replace"),
                                         None if after is None else after.decode("utf-8-sig", "replace"))
    if note:
        files.write_bytes(path, before)
    return note


def _keep_version(work: Work, number: int, version: str) -> None:
    """The caller holds the journal's lock and the work's."""
    item = work_store.load_item(work.dir)
    if item is None:
        raise FileNotFoundError(f"no work item {work.app}/{work.id}")
    if f"{number:02d}" not in table(item, "recipe"):
        item["recipe"] = {**table(item, "recipe"), f"{number:02d}": version}
        work_store.save_item(work.dir, item)


def _settle(ctx: Context, task: Task, result: RunResult) -> Settled:
    """S034, B039: a finished brief replaces its draft, a cut one becomes the draft, and what a failed run wrote nothing
    into goes. One that lacks something stays for the next run; a run that ends with a question is a finished one."""
    name, key = str(task.data["brief"]), _key(task.step)

    def take(work: Work) -> Settled:
        from . import acceptance
        brief = work.dir / "steps" / name
        draft = work_store.draft_path(brief)
        before, after = task.data["before"], work_runs.bytes_of(brief)
        note = _keep_map(work, task.data["map"])
        was = task.data["acceptance"]
        put = acceptance.keep(work.dir, was) if task.data["tests"] else ""
        finished = result.stop.startswith("finished")
        blocked = work.progress is not None and work.progress.state == "BLOCKED"
        written = bool(after) and after != before
        had_draft = draft.is_file()
        if before is None or after != before:               # an untouched brief of an earlier run stays as it is
            work_store.settle_brief(brief, draft, written and (finished or blocked), written)
        touched = ((f"steps/{name}", before is not None or brief.is_file()),
                   (f"steps/{draft.name}", had_draft or draft.is_file()),
                   (maps.MAP, task.data["map"] is not None), (work_store.PROGRESS, True), (work_store.ITEM, True),
                   *((path, True) for path in sorted({*was, *acceptance.snapshot(work.dir)})))
        kept = tuple(path for path, there in touched if there)
        asks = "the run asks a question of you"
        if not (brief.is_file() and brief.stat().st_size):
            why = asks if blocked else "the run was cut short" if not finished else "the run wrote no brief"
            return Settled(blocked, why, kept=kept)
        if written:
            _keep_version(work, task.step, str(task.data["recipe"]))
        found = problems(ctx, work, task.data["group"])
        # a run that never reached the model says nothing about it, and a cut one doesn't say a listed fix is made
        if not result.stop.startswith(runs.UNREACHED) and (found or finished or blocked):
            work_runs.note_problems(work, key, found)
        if found and not blocked:
            many = "thing is" if len(found) == 1 else "things are"
            return Settled(False, f"{len(found)} {many} missing in the brief: {found[0]}", kept=kept)
        if not finished and not blocked:
            return Settled(False, "the run was cut short", kept=kept)
        if not found and (written or key not in table(work.item, "written_by")):
            work_runs.written(ctx, work, key, task.player)
        if not found and not blocked:
            acceptance.fixed(ctx, work, task.data["group"], task.player)
        unknown = files.read_bytes(brief).decode("utf-8", "replace").casefold().count(UNKNOWN)
        notes = [asks] if blocked else []
        if unknown:
            many = "thing is" if unknown == 1 else "things are"
            notes.append(f"{unknown} {many} not known and take the safer reading")
        return Settled(True, "; ".join([*notes, *filter(None, [note, put])]), kept=kept)

    return work_runs.settle(ctx, task, result, f"brief for {_label(task.data['group'])}", take)


phases.REGISTRY.register(phases.Phase(
    name="brief", flow="build", job="brief", role="brief", cost_key="brief", setup=_setup, prompt=_prompt,
    writable=_files, wrap_up_writable=_files, settle=_settle, tries_key=work_runs.tries_key))
