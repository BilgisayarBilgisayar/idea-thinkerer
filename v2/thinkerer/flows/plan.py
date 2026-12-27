"""The first two parts of a build (G6 brief, step 42): what a new app becomes, and the plan, with their phases "form" and
"plan". From v1's `idle_runner.py`.

A part only reads. A plan that lacks something isn't thrown away: its files stay, the list is kept in `item.json`
(`problems["plan"]`), and the next run changes only that.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine import phases
from ..engine.decide import Task
from ..engine.phases import RunResult, RunSetup, Settled
from ..store import files, journal, plans, runs
from ..store import work as work_store
from . import about_me, form, maps, rules, work_runs
from .work_runs import Wait

if TYPE_CHECKING:
    from ..config import Config
    from ..context import Context

PLAN = "PLAN.md"
MAX_DOC = 512 * 1024               # a longer file of the plan isn't parsed
AUDITS = ".claude_audits"
FORM_ATTACHED = ("Where one shows how the user wants to use the app (a phone screenshot, a sketch, an app they like), "
                 "let it shape your pick, and say so.")
PLAN_ATTACHED = "Plan with them, and in each step's outline name the attachments that step uses."
CHECKPOINT_UNRUN = ('Under "Needs from you", ask the user to run the tests after each checkpoint, since idle runs '
                    "can't run anything.")
CHECKPOINT_RUN = ("Build steps run their tests in a sandbox in Ubuntu (Linux), so a checkpoint runs the tests it writes "
                  'and fixes what fails. Under "Needs from you", list only what can\'t run there: parts that need '
                  "Windows, hardware or real accounts.")
BUILT_HERE = {
    "page": "a page on this PC, in the lighter of two ways that does what the proposal says. **One file**: a single "
            "`.html` with its styles and scripts inside, opened by a double click, nothing to install and no server; "
            "its data stays in the browser. For an app that needs nothing from the PC but a browser. **A small local "
            "server** and a page in the browser (http://127.0.0.1:<port>): only for an app that reads or writes files, "
            "calls a program, or works while no page is open. A proposal that promises one file or nothing to install "
            "gets one file, and no server beside it.",
    "windows": "a Windows program (.exe), built in Ubuntu: .NET (`dotnet publish -r win-x64 --self-contained "
               "-p:PublishSingleFile=true`; Avalonia for windows, its logic testable without a screen) or Go "
               "(`GOOS=windows`) for a small tool; never Python. The .exe can't run here: unit tests check the logic, "
               'and the user tries the program by hand (list that under "Needs from you").',
    "android": "an Android app (.apk) for the user's phone (Android 15 or newer, arm64): Kotlin with Jetpack Compose, "
               "or a web app wrapped with Capacitor if it is also a page. Gradle with AGP 8.7 and compileSdk/targetSdk "
               "35. Unit tests run on the JVM; steps can install the debug APK in an Android emulator and take "
               "screenshots. The user installs it on the phone by hand.",
}
MAP_FROM_PROPOSAL = "If `PROPOSAL.md` has a `## Map` section, start from its parts."
MAP_FROM_APP = ("It starts as a copy of the map of {app}, already in `MAP.md`: keep its parts and their ids. Reshape "
                "the parts this work changes (their lines, the parts inside them, their connections), and add a part "
                "only for something new. Tag each step with the part it changes.")
AGAIN = "\n**Your plan is there. Change only what these name.** A program found them missing or wrong:\n"
BLOCKS_INTRO = ("\n**Building blocks** are ready-made parts that come with the program. A plan that uses one names it in "
                "`PLAN.md` under `## Blocks`, one line each, `- <name>: <why>`. These are there:\n")
_BLOCK = re.compile(r"^[-*][ \t]+[`*]*([\w-]+)[`*]*[ \t]*:", re.MULTILINE)
SHOWN = 5                          # of the problems, in what Needs you says


# --- the parts ------------------------------------------------------------------------------------------------------

def form_part(ctx: Context, cfg: Config, work: work_store.Work) -> Task | Wait | None:
    """B033, B034, B040: the run that says what a new app becomes, or the wait for the user's pick. Only before there
    is a plan."""
    if work.progress is not None:
        return None
    state = form.state(work.dir, work.item)
    if state == "unchosen":
        return Wait("form_unchosen")
    if state != "missing":
        return None
    if work_runs.used_up(ctx, cfg, work, "form"):
        return Wait("failed_twice", {"what": "saying what it should become"})
    # Safety (B043): the run gets the user's profile, so a private work's stays on Claude even where Gemini may
    # otherwise work on its app
    return work_runs.task(ctx, cfg, work_runs.build_of(ctx, work), "form", "say what it should become",
                          claude_only=work_runs.private(ctx, work))


def _plan_due(work: work_store.Work) -> bool:
    if work.progress is None or not work.progress.steps:
        return True
    plan = work.dir / PLAN
    if not plan.is_file() or not plan.stat().st_size:
        return True
    if isinstance(work_runs.table(work.item, "problems").get("plan"), list):
        return True
    last = work.item.get("last_run")            # a run that didn't finish, maybe between the two files
    return (isinstance(last, dict) and last.get("phase") == "plan" and not last.get("ok")
            and "plan" not in work_runs.table(work.item, "written_by"))


def plan_part(ctx: Context, cfg: Config, work: work_store.Work) -> Task | Wait | None:
    if not _plan_due(work):
        return None
    if work_runs.used_up(ctx, cfg, work, "plan"):
        listed = work_runs.table(work.item, "problems").get("plan")
        said = ""
        if isinstance(listed, list) and listed:
            more = f"; and {len(listed) - SHOWN} more" if len(listed) > SHOWN else ""
            said = f" ({'; '.join(str(line) for line in listed[:SHOWN])}{more})"
        return Wait("failed_twice", {"what": f"the plan{said}"})
    return work_runs.task(ctx, cfg, work_runs.build_of(ctx, work), "plan", "plan the steps")


# --- what the prompts are told --------------------------------------------------------------------------------------

def form_note(ctx: Context, work: work_store.Work) -> str:
    """B042: what the user chose the app becomes and how each is built here. "" for work on an app that is there, and
    for a work without a pick."""
    if form.state(work.dir, work.item) != "ok":
        return ""
    lines = "\n".join(f"- {form.FORMS[f]}: {BUILT_HERE[f]}" for f in form.chosen(work.dir))
    return ("\n**What you get** (agreed with the user after the proposal; `FORM.md` has Claude's reasons):\n"
            f"{lines}\nPlan the build for exactly this. Say it in PLAN.md's first lines, so every brief and step builds "
            "for it, and end with a step that puts the finished program where the user takes it from: the built "
            "`.exe`, `.apk` or one-file `.html` in `dist\\` inside the app, with how to install or open it in the "
            "README.\n")


def plan_format(ctx: Context, work: work_store.Work, *, runs: bool) -> str:
    """What PLAN.md holds, with its brief groups. `runs`: the work's steps will have commands (B055)."""
    text = "\n\n".join((ctx.code / "prompts" / name).read_text(encoding="utf-8").strip()
                       for name in ("plan_format.md", "brief_groups.md"))
    return text.replace(CHECKPOINT_UNRUN, CHECKPOINT_RUN) if runs else text


def _blocks(ctx: Context) -> dict[str, Path]:
    """The building blocks (SPEC 11): name to its prompt."""
    return {prompt.parent.name: prompt for prompt in sorted((ctx.code / "blocks").glob("*/prompt.md"))}


def _named(plan: str) -> list[str]:
    """The blocks `## Blocks` names."""
    body = next((body for heading, body in work_store.md_sections(plan) if heading.casefold() == "blocks"), "")
    return [name for name in dict.fromkeys(_BLOCK.findall(body)) if name.casefold() != "none"]


def _block_list(ctx: Context) -> str:
    lines = [f"- {name}: {prompt.read_text(encoding='utf-8').partition(chr(10))[0].lstrip('# ').strip()}"
             for name, prompt in _blocks(ctx).items()]
    return BLOCKS_INTRO + "\n".join(lines) + "\n" if lines else ""


def block_names(ctx: Context, work: work_store.Work) -> list[str]:
    """The blocks the work's plan names that are there."""
    known = _blocks(ctx)
    return [name for name in _named(doc(work.dir / PLAN)[0]) if name in known]


def blocks_text(ctx: Context, work: work_store.Work) -> str:
    """The whole prompt of each block the work's plan names, for the guide, the briefs and the steps."""
    known = _blocks(ctx)
    return "\n\n".join(known[name].read_text(encoding="utf-8").strip() for name in block_names(ctx, work))


# --- what a plan lacks ----------------------------------------------------------------------------------------------

def doc(path: Path) -> tuple[str, str]:
    """(the text, "") of a file of the plan or a brief, or ("", why there is none to read)."""
    try:
        if path.stat().st_size > MAX_DOC:
            return "", f"{path.name} is over 512 KB"
        return files.read_bytes(path).decode("utf-8-sig"), ""
    except FileNotFoundError:
        return "", f"{path.name} is missing"
    except (OSError, UnicodeDecodeError):
        return "", f"{path.name} can't be read as UTF-8 text"


def _there(code: Path, name: str) -> bool:
    """Whether the path is in the code folder, reached through no link."""
    try:
        return files.safe(code, name).exists()
    except (files.UnsafePath, OSError):
        return False


def _draws(ctx: Context, work: work_store.Work) -> bool:
    """Whether the plan draws the work's map (v1's `map_ready`): a new app draws its own, and work on an app that is
    there starts from the app's, so it has one only when the app does."""
    return work.item.get("kind") != "repo" or (ctx.projects_dir / work.app / maps.MAP).is_file()


def _map_problems(ctx: Context, work: work_store.Work, progress: work_store.Progress) -> list[str]:
    path = work.dir / maps.MAP
    if not path.is_file() and not _draws(ctx, work):
        return []
    text, unread = doc(path)
    if unread:
        return [unread]
    if found := maps.problems(text):
        return [f"{maps.MAP}: {line}" for line in found]
    return maps.tag_problems(maps.parse(text), progress.steps)


def problems(ctx: Context, work: work_store.Work) -> list[str]:
    """What `plans.problems` finds in the files as they are, and what only the files can tell: the map, the blocks and
    what is in the code folder already."""
    (plan, no_plan), (said, no_progress) = doc(work.dir / PLAN), doc(work.dir / work_store.PROGRESS)
    if no_plan or no_progress:
        return [why for why in (no_plan, no_progress) if why]
    progress = work_store.parse_progress(said)
    repo = work.item.get("kind") == "repo"
    code = work_store.workdir(work.dir, work.item)
    out = plans.problems(plan, progress, forms=() if repo else form.chosen(work.dir),
                         strict=work_runs.private(ctx, work), exists=lambda name: repo and _there(code, name))
    out += _map_problems(ctx, work, progress)
    known = _blocks(ctx)
    return out + [f"PLAN.md names a building block that isn't there: {name}" for name in _named(plan) if name not in known]


# --- the phases -----------------------------------------------------------------------------------------------------

def _paths(ctx: Context, task: Task, *names: str) -> list[str]:
    folder = work_store.work_dir(ctx, task.app or "", task.work or "")
    return [str(folder / name) for name in names]


def _form_files(ctx: Context, task: Task) -> list[str]:
    return _paths(ctx, task, phases.FORM)


def _form_setup(ctx: Context, task: Task) -> RunSetup:
    task.data["before"] = files.read_text(work_runs.now(ctx, task).dir / phases.FORM)
    return work_runs.setup(ctx, task, may_write=(phases.FORM,))


def _form_prompt(ctx: Context, task: Task) -> str:
    work = work_runs.now(ctx, task)
    return phases.render_prompt(ctx, "execute_form.md", **work_runs.values(ctx, task, work, attached=FORM_ATTACHED),
                                about_me=about_me.read(ctx).strip() or "(no profile written yet)")


def _form_settle(ctx: Context, task: Task, result: RunResult) -> Settled:
    def take(work: work_store.Work) -> Settled:
        finished = result.stop.startswith("finished")
        if form.settle(work.dir, task.data.get("before"), finished):
            return Settled(True, kept=(phases.FORM,))
        return Settled(False, "FORM.md doesn't name a pick" if finished else "the run was cut short")

    return work_runs.settle(ctx, task, result, "what you get", take)


def _start_map(ctx: Context, work: work_store.Work) -> None:
    """v1's `start_map`: work on an app with a map starts from it, kept in `.map\\project-base.md` too, so that what
    the work changes in it can go back into the app's map."""
    source, target = ctx.projects_dir / work.app / maps.MAP, work.dir / maps.MAP
    if work.item.get("kind") != "repo" or target.exists() or not source.is_file():
        return
    try:
        data = files.read_bytes(source)
        with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
            files.write_bytes(work.dir / phases.MAP_DIR / "project-base.md", data)
            files.write_bytes(target, data)
    except (OSError, files.Locked) as err:
        raise phases.CantStart(f"the app's map couldn't be copied ({type(err).__name__})") from err


def _plan_files(ctx: Context, task: Task) -> list[str]:
    return _paths(ctx, task, PLAN, work_store.PROGRESS, maps.MAP)


def _plan_setup(ctx: Context, task: Task) -> RunSetup:
    _start_map(ctx, work_runs.now(ctx, task))
    return work_runs.setup(ctx, task, map_ok=True)


def _plan_prompt(ctx: Context, task: Task) -> str:
    work = work_runs.now(ctx, task)
    repo = work.item.get("kind") == "repo"
    code = work_store.workdir(work.dir, work.item)
    read_workdir = base_line = ""
    if repo:
        read_workdir = f" and look through `{code.name}\\` to see the existing code"
        if (code / AUDITS).is_dir():
            read_workdir += (f", starting with its audits (`{code.name}\\{AUDITS}\\AUDIT_INDEX.md` and the `AUDIT.md` "
                             "files it lists), which say what the code does and where; read code only where they don't "
                             "answer")
        commit = work.item.get("base_commit")
        base_line = f"Base: {work.app} @ {commit[:10]}\n" if isinstance(commit, str) else ""
    drawing = _draws(ctx, work)
    map_part = ""
    if drawing:
        map_format = (ctx.code / "prompts" / "map_format.md").read_text(encoding="utf-8").strip()
        map_part = phases.render_prompt(ctx, "map_plan.md", map_format=map_format,
                                        map_start=MAP_FROM_APP.format(app=work.app) if repo else MAP_FROM_PROPOSAL)
    commands = bool(task.data.get("ubuntu")) and bool(rules.effective(ctx, work.app, work.id).values["commands"])
    listed = work_runs.table(work.item, "problems").get("plan")
    again = ""
    if isinstance(listed, list) and any((work.dir / name).is_file() for name in (PLAN, work_store.PROGRESS)):
        again = AGAIN + "".join(f"- {line}\n" for line in listed)
    values: dict[str, Any] = {
        **work_runs.values(ctx, task, work, attached=PLAN_ATTACHED), "read_workdir": read_workdir,
        "base_line": base_line, "map": map_part, "map_also": ', plus `MAP.md` ("The map", below),' if drawing else "",
        "form": form_note(ctx, work), "plan_format": plan_format(ctx, work, runs=commands),
        "blocks": _block_list(ctx), "problems": again}
    return phases.render_prompt(ctx, "execute_plan.md", **values)


def _plan_settle(ctx: Context, task: Task, result: RunResult) -> Settled:
    def take(work: work_store.Work) -> Settled:
        found = problems(ctx, work)
        kept = tuple(name for name in (work_store.PROGRESS, PLAN, maps.MAP) if (work.dir / name).is_file())
        if not result.stop.startswith(runs.UNREACHED):     # a run that never reached the model says nothing about it
            work_runs.note_problems(work, "plan", found)
        if found:
            many = "thing is" if len(found) == 1 else "things are"
            return Settled(False, f"{len(found)} {many} missing in the plan: {found[0]}", kept=kept)
        if not result.stop.startswith("finished"):
            return Settled(False, "the run was cut short", kept=kept)
        work_runs.written(ctx, work, "plan", task.player)
        return Settled(True, kept=kept)

    return work_runs.settle(ctx, task, result, "plan", take)


for _name, _setup, _prompt, _files, _settle in (
        ("form", _form_setup, _form_prompt, _form_files, _form_settle),
        ("plan", _plan_setup, _plan_prompt, _plan_files, _plan_settle)):
    phases.REGISTRY.register(phases.Phase(
        name=_name, flow="build", job=_name, role=_name, cost_key=_name, setup=_setup, prompt=_prompt,
        writable=_files, wrap_up_writable=_files, settle=_settle, tries_key=work_runs.tries_key))
