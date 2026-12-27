"""Phase descriptors: what a kind of run on a piece of work is, described once (SPEC 5.4; G3 brief, step 20).

A flow describes each of its runs as a `Phase` and registers it; the engine asks the phase for its prompt, its
rules, what the run may write and how its result is settled, and never knows which flow it came from. `build_spec`
is the one place a run's `RunSpec` is made. Also here: `RunSpec` and `RunResult` (v1's `claude_run` fields, plus the
lane and the player), `render_prompt` (v1's, reading `v2\\prompts\\`), `protected` (v1's `lab_protected` for a v2
work folder, and `players.json` too: a run must never change who does its jobs), `model_for` (v1's
`execute_model`) and `effort_for`.

Nothing here writes a file or reads the clock. The registry is filled at import, before any thread starts.
"""
from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from ..store.attachments import ATTACH
from .decide import Task

if TYPE_CHECKING:
    from ..context import Context
    from ..store.work import Work

# The names in a work folder that no run may change (v1's: rules.RULES_FILE, lab.GUIDE and the others).
RULES_FILE = "rules.json"
PLAYERS_FILE = "players.json"
PROPOSAL = "PROPOSAL.md"
PATCHES = "patches"
GUIDE, GUIDE_DIR = "GUIDE.md", ".guide"
CHANGE, MAP_DIR, MAP = "CHANGE.md", ".map", "MAP.md"
FORM, FORM_CHOICE = "FORM.md", "form.json"
MANUAL, MANUAL_META, MANUAL_ASK = "MANUAL.html", "manual.json", "manual_ask.json"
INVESTIGATE_NOTE, INVESTIGATE_ANSWER, INVESTIGATE_OLD = "INVESTIGATE.md", "INVESTIGATE-ANSWER.md", ".investigate"
REVIEW, COUNCIL_DIR = "GEMINI-REVIEW.md", ".council"      # the council's: old work folders still hold them (D6)
BUILD_ENV = ".build-env"
TRIES = ".tries"                   # what a work's code was before a run, and the tries that were put back
ACCEPTANCE = "steps/acceptance"    # an app's acceptance tests, the planner's runs' to write (step 117)
BLOCKS = "blocks"                  # the program's copies of the building blocks, read by the runs
DESIGN, DESIGN_DIR = "DESIGN.md", "design"
PICTURE_GLOBS = ("*-desktop.png", "*-phone.png")           # the runner's pictures of the design (shots.SIZES)
WRITTEN_BY_RUNS = (GUIDE, CHANGE, MANUAL, FORM)            # protected unless the run's `may_write` names them

WRAP_UP_MESSAGE = ("Quota wrap-up: stop working now. Write exactly where you stopped and what is half-done under "
                   "'## Notes for the next run' in PROGRESS.md, then stop.")

# Shapes of the only shell commands an audit run may use (the audit skill's own list; v1's `audits.SHELL_ALLOW`, A019). The
# gate fullmatches the whole command against these, after refusing chaining, pipes and redirection (R015).
_SHA = r"[0-9a-fA-F]{7,40}"
_REF = rf"(?:{_SHA}|HEAD)"
_PATH = r'(?:"[\w .+@/-]+"|[\w.+@/-]+)'       # a quoted path may hold spaces ("Piano Edu.py")
_PATHS = rf"{_PATH}(?: {_PATH})*"
AUDIT_SHELL_ALLOW: list[str] = [
    r"python (?:\$HOME|~)/\.audit/scripts/audit_status\.py status",
    r"git rev-parse HEAD",
    rf"git diff (?:--name-only |--stat )?{_REF} {_REF} -- {_PATHS}",
    rf"git log --oneline {_REF}\.\.{_REF} -- {_PATHS}",
    rf"git status --short(?: -- {_PATHS})?",
    rf'git grep -c "" HEAD(?: -- {_PATHS})?',                 # line counts only, never contents
    rf"git ls-tree --name-only HEAD(?: {_PATH})?",
]

# v1's known list (runner\tests\test_phase4.py): every {{placeholder}} a template in v2\prompts may use.
PLACEHOLDERS: frozenset[str] = frozenset({
    "date", "app", "manual_part", "about_me", "form", "refresh", "sources", "commit", "frame", "line", "origin",
    "path", "decisions", "learn_clause", "rules", "template", "slug", "workdir", "workdir_note", "step",
    "step_text", "max_alt", "interrupted", "read_workdir", "base_line", "take", "project", "file", "layout",
    "scopes", "proposal", "config_rule", "project_note", "plan_format", "groups_format", "steps_label",
    "step_lines", "previous_report", "draft_note", "brief_file", "context", "brief", "read_first", "changes",
    "built_note", "guide_draft", "attachments", "attached", "ui_guide", "looks_draft", "task", "report_checks",
    "internet", "tools", "points", "rule_change", "current_rules", "tool_list", "strict_note", "notes", "section",
    "section_title", "taste", "audits", "audits_read", "audit_format", "missing", "stale", "what", "where",
    "map", "map_also", "map_except", "map_ticked", "map_keep", "map_start", "map_format", "read_code",
    "map_code", "built", "map_changes", "wrote", "step_cost", "brief_cost", "ask_above", "map_apply",
    "tag_rule", "with_map", "read_map", "question_part", "feature_sections", "part_list", "guide_arrange",
    "small", "requests", "base", "audits_note", "pictures", "depth_note", "try_note", "checker", "writer",
    "extra_checks", "read_list", "also", "whose", "about", "messages", "history", "standing", "folders", "reply_file",
    "apps", "use", "noes", "blocks", "problems", "weight", "asks", "promises", "questions", "recipe", "acceptance"})

_PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


class EveryRun(str):
    """Why no run at all may start now, from a flow's check of one run (`trigger.Hooks.env_checks`): the pass ends there
    instead of asking about every other task."""


class CantStart(Exception):
    """What a run needs around it couldn't be set up (from a phase's setup, or from `trigger.Hooks.around`): no run
    starts, and it is never a try (E48)."""


@dataclass
class RunSpec:
    """What one Claude or agy run needs: v1's `claude_run.RunSpec` fields exactly, plus the lane."""
    kind: str
    prompt: str
    cwd: Path
    tools: list[str]
    model: str
    effort: str | None
    writable: list[str]
    wrap_up_writable: list[str]
    wrap_up_message: str
    deny: list[str] = field(default_factory=list)
    protected: list[str] = field(default_factory=list)
    allow: list[str] = field(default_factory=list)          # permission allow rules (audit shell)
    shell_allow: list[str] = field(default_factory=list)    # whole-command regexes the gate accepts
    add_dirs: list[Path] = field(default_factory=list)
    plugin_dir: Path | None = None
    meta: dict[str, Any] = field(default_factory=dict)      # the task (title, app, work, phase), kept in current_*.json
    # A base conversation (SPEC 5.3): persist keeps this run's transcript so later runs can start as copies of it;
    # resume starts this run as a copy of that saved base (--fork-session).
    persist: bool = False
    resume: str | None = None
    # Ubuntu (engine\wsl.py): the run starts inside Ubuntu, in Claude Code's sandbox, which also refuses commands'
    # writes to everything in `protected`. shell: the gate lets Bash commands through. network: the sandbox's rule.
    ubuntu: bool = False
    shell: bool = False
    network: dict[str, Any] = field(default_factory=dict)
    env_file: str = ""              # a script (Ubuntu path) every Bash command sources first (the builds' environment)
    lane: str = "main"              # "main" or "reply": which current_*.json it writes (store.runs)
    emulator: bool = False          # the Android emulator runs around it (`flows.form.emulator_for`)


@dataclass
class RunResult:
    """How a run ended: v1's `claude_run.RunResult` fields exactly, plus who ran it and what answered (E67)."""
    run_id: str
    stop: str                       # "finished", "wrap-up: <why>", "killed: <why>", "error: <why>"
    started: float
    ended: float
    exit_code: int | None = None
    usage_before: float | None = None
    usage_after: float | None = None
    reply: str = ""
    denials: list[Any] = field(default_factory=list)
    log: str = ""
    sandbox_enabled: bool | None = None
    cost_usd: float | None = None
    stderr: str = ""
    session_id: str = ""            # empty if the run never started a conversation
    ubuntu: bool = False
    commands: list[Any] = field(default_factory=list)    # what it actually ran
    player: str = "claude"          # who ran it: "claude", "gemini" or "agy_claude"
    model_id: str | None = None     # E67: the model that answered, by its full id; None when nothing answered
    program: str | None = None      # E67: "claude 2.1.340" or "agy 1.6.4"


@dataclass(frozen=True)
class Settled:
    """What a phase's settle function says about a finished run (SPEC 5.4)."""
    ok: bool
    note: str = ""
    stage: str | None = None        # the work's new stage, if it changed
    kept: tuple[str, ...] = ()      # files kept
    counts: bool = True             # False: the environment kept it from being judged, so it is no try (RECIPE 4.4)


@dataclass(frozen=True)
class RunSetup:
    """What a phase's run needs besides its prompt and its lists of writable paths."""
    cwd: Path
    tools: list[str]
    deny: list[str] = field(default_factory=list)
    allow: list[str] = field(default_factory=list)
    shell_allow: list[str] = field(default_factory=list)
    add_dirs: list[Path] = field(default_factory=list)
    shell: bool = False
    ubuntu: bool = False
    network: dict[str, Any] = field(default_factory=dict)
    env_file: str = ""
    plugin_dir: Path | None = None
    work_dir: Path | None = None    # the work folder whose files are protected (None: no work item)
    workdir: Path | None = None     # its code folder (app\ or repo\)
    may_write: tuple[str, ...] = ()     # protected names this run writes (GUIDE.md, CHANGE.md, ...)
    design: bool = False
    map_ok: bool = False
    wrap_up_message: str = ""      # "": WRAP_UP_MESSAGE, which speaks of a work item's PROGRESS.md
    emulator: bool = False
    protected: tuple[str, ...] = ()     # more that this run may not change, beside `protected(...)`


@dataclass(frozen=True)
class Phase:
    """One kind of run, described once. The callables take the task (G3 brief, call 1): a phase on a work item reads
    its work through `task.app` and `task.work`; proposals, audits, maps and requests have no work item."""
    name: str
    flow: str
    job: str | None                 # the players' job (step 21)
    role: str                       # the [models] and [effort] key
    cost_key: str                   # the [costs] key, stored on the run record (E20)
    setup: Callable[[Context, Task], RunSetup]
    prompt: Callable[[Context, Task], str]
    writable: Callable[[Context, Task], list[str]]
    wrap_up_writable: Callable[[Context, Task], list[str]]
    settle: Callable[[Context, Task, RunResult], Settled]
    tries_key: Callable[[Task], str]
    cost: Callable[[Context, Task], float] | None = None    # None: [costs][cost_key]
    due: Callable[[Work], bool] | None = None               # build phases: is it next for this work?
    checks: str | None = None       # "plan", "brief", "final", "unstuck": the other family checks it


class Registry:
    """The phases the flows describe, by name, in the order they were registered."""

    def __init__(self) -> None:
        self._phases: dict[str, Phase] = {}

    def register(self, phase: Phase) -> None:
        if phase.name in self._phases:
            raise ValueError(f"phase {phase.name!r} is already registered")
        self._phases[phase.name] = phase

    def get(self, name: str) -> Phase:
        try:
            return self._phases[name]
        except KeyError:
            raise KeyError(f"no phase named {name!r}") from None

    def names(self) -> list[str]:
        return list(self._phases)


REGISTRY = Registry()               # the flows fill it (G4 on); tests make their own


# ---- prompts (F004, F007, F008) -----------------------------------------------------------------

def app_principles(ctx: Context) -> str:
    """`ideas\\app-principles.md`, what every app follows (the user's request of 2026-12-16), as the end of the rules of
    every run that proposes, plans, builds or checks an app. "" while there is no such file or it has no text."""
    try:
        text = (ctx.ideas / "app-principles.md").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return ""
    body = re.sub(r"^# .*(?:\n|$)", "", text, count=1).strip()
    if not body:
        return ""
    return ("\n\n## How the user's apps work (`app-principles.md`)\n\nFollow these in whatever you propose, plan, "
            "build or check, unless the idea's own rules narrow them. Where the work can't follow one, say so "
            "and why.\n\n" + re.sub(r"(?m)^## ", "### ", body))


def _prompt_file(ctx: Context, name: str) -> str:
    return (ctx.code / "prompts" / name).read_text(encoding="utf-8")


def render_prompt(ctx: Context, name: str, **values: str) -> str:
    """Fill a template's {{placeholders}} (F007). A placeholder with no value is a ValueError naming the missing ones,
    not a literal "{{name}}" in the prompt. `rules` defaults to rules.md plus the app principles, `template` to
    proposal_template.md and `ui_guide` to ui_guide.md; every other value is the caller's. A value is inserted as
    text and never rendered again. A missing template is a FileNotFoundError naming it."""
    text = _prompt_file(ctx, name)
    used = set(_PLACEHOLDER.findall(text))
    given = dict(values)
    if "rules" in used and "rules" not in given:
        given["rules"] = _prompt_file(ctx, "rules.md").strip() + app_principles(ctx)
    if "template" in used and "template" not in given:
        given["template"] = _prompt_file(ctx, "proposal_template.md").strip()
    if "ui_guide" in used and "ui_guide" not in given:
        given["ui_guide"] = _prompt_file(ctx, "ui_guide.md").strip()
    missing = used - set(given)
    if missing:
        raise ValueError(f"prompt {name}: no value for {', '.join(sorted(missing))}")
    return _PLACEHOLDER.sub(lambda m: given[m.group(1)], text)


# ---- what no run may change (S004, S010, S037) --------------------------------------------------

def protected(work_dir: Path, workdir: Path, *, allow: Collection[str] = (), design: bool = False,
              map_ok: bool = False) -> list[str]:
    """Files in a work folder that no run may change, whatever else it may write: v1's `lab_protected`, as absolute
    Windows paths with `\\*` for a folder's contents. The guide book, the change's discussion, the manual and the form
    belong to the user and the runs that write them: `allow` names those a run writes. MAP.md is written only by the
    runs that may (`map_ok`); no run writes `.map\\`, the runner's records of the user's changes (SPEC 5.8). The design
    (DESIGN.md and design\\) is agreed with the user: only runs that write it (`design`) may change it, and none may
    touch the runner's pictures of it. The user's attachments, the work's rules, the note the runner writes when a run
    is stuck and its answer, the build environment, the council's files and who does each job (`players.json`) are
    never changed by any run. The acceptance tests are changed only by the runs that write or check them."""
    top = Path(work_dir)
    code = Path(workdir)
    out = [str(top / PROPOSAL), str(top / "item.json"), str(top / RULES_FILE), str(top / PLAYERS_FILE),
           str(top / PATCHES / "*"), str(code / ".git" / "*"),
           str(top / REVIEW), str(top / COUNCIL_DIR / "*"),
           str(top / GUIDE_DIR / "*"), str(top / ATTACH / "*"),
           str(top / MAP_DIR / "*"), str(top / INVESTIGATE_NOTE),
           str(top / INVESTIGATE_ANSWER), str(top / INVESTIGATE_OLD / "*"),
           str(top / BUILD_ENV / "*"), str(top / TRIES / "*")]
    if ACCEPTANCE not in allow:
        out.append(str(top / ACCEPTANCE / "*"))
    out += [str(top / f) for f in WRITTEN_BY_RUNS if f not in allow]
    out += [str(top / MANUAL_META), str(top / MANUAL_ASK), str(top / FORM_CHOICE)]
    if not map_ok:
        out.append(str(top / MAP))
    if design:
        out += [str(top / DESIGN_DIR / g) for g in PICTURE_GLOBS]
    else:
        out += [str(top / DESIGN), str(top / DESIGN_DIR / "*")]
    return out


# ---- models and efforts (R035, R036) ------------------------------------------------------------

def model_for(cfg: Mapping[str, Any], role: str, failures: int) -> str:
    """The model for a run on approved work, by role. Steps (role "execute") run on `[models] execute` (Sonnet); a step
    that already failed once is retried on `[models] execute_retry` (Opus): the user's choice of 2026-12-03. Every
    other role keeps its model whatever the tries. A run cut short by quota isn't a failure, so it continues on the
    same model."""
    models = cfg["models"]
    if role == "execute" and failures >= 1 and models.get("execute_retry"):
        return str(models["execute_retry"])
    return str(models.get(role) or models["execute"])


def effort_for(cfg: Mapping[str, Any], role: str) -> str | None:
    """`[effort][role]`, or None when the config has none."""
    table = cfg.get("effort")
    value = table.get(role) if isinstance(table, Mapping) else None
    return value if isinstance(value, str) and value.strip() else None


# ---- the run's spec, in one place ---------------------------------------------------------------

def build_spec(ctx: Context, phase: Phase, task: Task, *, failures: int, model: str | None = None,
               effort: str | None = None, lane: str = "main") -> RunSpec:
    """The `RunSpec` of `phase` on `task`. The kind is the task's (as v1); the prompt, the working folder, the tools
    and the rules come from the phase and its setup; the protected list from the setup's work folder (none without
    one); the model and effort from `model_for` and `effort_for` unless given (`--model`, `--effort`). `meta` (which
    the run's current file holds) names the brief the task gives in `data["brief"]`, so a brief run lost halfway can be
    settled (S034; G3 check M7)."""
    setup = phase.setup(ctx, task)
    if setup.work_dir is None:
        keep: list[str] = []
    elif setup.workdir is None:
        raise ValueError(f"phase {phase.name}: a setup with a work folder must name its code folder (workdir)")
    else:
        keep = protected(setup.work_dir, setup.workdir, allow=setup.may_write, design=setup.design,
                         map_ok=setup.map_ok)
        if (setup.work_dir / BLOCKS).is_dir():          # only the program makes them
            keep.append(str(setup.work_dir / BLOCKS / "*"))
        keep += setup.protected
    meta: dict[str, Any] = {"title": task.title, "app": task.app, "work": task.work, "phase": phase.name,
                            "step": task.step, "cost_key": phase.cost_key, "player": task.player}
    brief = task.data.get("brief")
    if isinstance(brief, str) and brief:
        meta["brief"] = brief
    return RunSpec(
        kind=task.kind, prompt=phase.prompt(ctx, task), cwd=setup.cwd, tools=list(setup.tools),
        model=model or model_for(ctx.config, phase.role, failures),
        effort=effort or effort_for(ctx.config, phase.role),
        writable=list(phase.writable(ctx, task)), wrap_up_writable=list(phase.wrap_up_writable(ctx, task)),
        wrap_up_message=setup.wrap_up_message or WRAP_UP_MESSAGE, deny=list(setup.deny), protected=keep, allow=list(setup.allow),
        shell_allow=list(setup.shell_allow), add_dirs=list(setup.add_dirs), plugin_dir=setup.plugin_dir,
        meta=meta, ubuntu=setup.ubuntu, shell=setup.shell, network=dict(setup.network), env_file=setup.env_file,
        lane=lane, emulator=setup.emulator)
