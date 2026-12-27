"""PLAN.md's facts and promises (G6 brief, step 113), which the program's gates and the start of an app run by, and what
a plan must have (step 42, `problems`).

Pure: every function takes the plan's text and reads no file. Sections are found with `work.md_sections`, headings in any
case. A value a line doesn't give is empty; `problems` says what is missing.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from . import work as work_store

# "- Test command: `...`", also with the label in bold
_FACT = re.compile(r"^[-*][ \t]+\**([^:\n*]+?)\**[ \t]*:\**[ \t]*(.*?)[ \t]*$", re.MULTILINE)
_TICKED = re.compile(r"`([^`\n]+)`")
_NONE = re.compile(r"none\b[\s:,.;–—-]*(.*)", re.IGNORECASE)
_START = re.compile(r"start \(([a-z]+)\)")
_AT = re.compile(r"\b(?:at|makes)\s+`?([^\s`]+)")
PERMISSIONS_PART = re.compile(r"\bpermissions?\s*:([^;\n]*)", re.IGNORECASE)
_PERMISSION = re.compile(r"[A-Za-z]\w*(?:\.\w+){2,}")          # a full name: android.permission.CAMERA
_PROMISE = re.compile(r"^[-*][ \t]+\**(P\d+)\**[ \t]*:\**[ \t]*(.*?)[ \t]*$", re.MULTILINE)
_JUDGED = re.compile(r"\(\s*judged by the user\s*\)", re.IGNORECASE)

# what a step's section says, with the indented lines that go on from it
_FIELD = re.compile(r"^[-*][ \t]+\**(Files|Makes|Needs|Promises)\**[ \t]*:\**(.*(?:\n(?![ \t]*[-*])[ \t]+\S.*)*)",
                    re.MULTILINE | re.IGNORECASE)
_STEP_HEAD = re.compile(r"step[ \t]+(\d+)\b", re.IGNORECASE)
_STEP_OF = re.compile(r"\s*\(\s*(?:step\s*)?(\d+|there already)\s*\)", re.IGNORECASE)      # after a need
_ID = re.compile(r"\bP\d+\b")
MOST_PERCENT = 10          # of a 5-hour window, for one step
MOST_STEPS = 10            # in one brief group
USE_LOG = "It keeps a log of its own use"          # how that promise begins (E81)
PC_OFF = "It works with the PC off"                # how an Android app's promise begins (E70)


@dataclass(frozen=True)
class Start:
    form: str                  # "page", "windows" or "android"
    command: str               # what to run
    at: str = ""               # the address it answers on, or the file it makes


@dataclass(frozen=True)
class Facts:
    language: str = ""
    why: str = ""
    test: str = ""
    checker: str = ""
    checker_why: str = ""      # checker "" with a reason: "none: <why>"
    starts: tuple[Start, ...] = ()
    start_why: str = ""
    packages: tuple[str, ...] = ()
    internet: str = ""
    internet_why: str = ""
    reach: str = ""
    permissions: tuple[str, ...] = ()
    keys: str = ""
    use_log: str = ""
    use_log_why: str = ""
    install: str = ""          # a program to install first; "" for none
    sample: str = ""           # the shape of the made-up data, for an app whose data the runs may not read


@dataclass(frozen=True)
class Promise:
    id: str
    text: str
    judged: bool = False


@dataclass(frozen=True)
class Made:
    """One step's section: what later steps may need of it, and what it needs of earlier ones."""
    makes: tuple[str, ...] = ()                     # the names of `Makes:` and `Files:`, as `usual` gives them
    needs: tuple[tuple[str, str], ...] = ()         # (name, "01", "there already" or "" for none)
    promises: tuple[str, ...] = ()
    wrong: tuple[str, ...] = ()                     # what its `Makes:` or `Needs:` line lacks


def _section(plan: str, name: str) -> str:
    return next((body for heading, body in work_store.md_sections(plan) if heading.casefold() == name.casefold()), "")


def _ticked(value: str) -> str:
    found = _TICKED.search(value)
    return found[1].strip() if found else ""


def _none(value: str) -> str | None:
    """The reason of a "none: <why>"; None when the value is something else."""
    found = _NONE.match(value)
    return found[1].strip() if found else None


def _lines(plan: str) -> dict[str, str]:
    """`## Build facts`, label (in small letters) to value; the first of two."""
    lines: dict[str, str] = {}
    for label, value in _FACT.findall(_section(plan, "Build facts")):
        lines.setdefault(" ".join(label.casefold().split()), value)
    return lines


def facts(plan: str) -> Facts:
    lines = _lines(plan)
    language, _, why = _section(plan, "Language").partition("\n")[0].lstrip("-* ").partition(":")

    checker = lines.get("checker", "")
    no_checker = _none(checker)
    starts: list[Start] = []
    for label, value in lines.items():
        form, command = _START.fullmatch(label), _TICKED.search(value)
        if form and command:
            at = _AT.search(value, command.end())
            starts.append(Start(form[1], command[1].strip(), at[1].rstrip(".,;)") if at else ""))

    internet, rest = "", lines.get("internet", "")
    if word := re.match(r"[A-Za-z]+", rest):
        internet, rest = word[0].lower(), rest[word.end():]
    reach = lines.get("reach", "")
    asked = lines.get("permissions", "") + " " + " ".join(PERMISSIONS_PART.findall(reach))

    install, sample = (lines.get(label, "") for label in ("install", "sample"))
    use_log = lines.get("use log", "")
    no_log = _none(use_log)
    if no_log is None:
        use_log = _ticked(use_log) or (use_log.split() or [""])[0]
    return Facts(language=language.strip(), why=why.strip(), test=_ticked(lines.get("test command", "")),
                 checker="" if no_checker is not None else _ticked(checker), checker_why=no_checker or "",
                 starts=tuple(starts), start_why=_none(lines.get("start", "")) or "",
                 packages=tuple(_TICKED.findall(lines.get("packages", ""))), internet=internet,
                 internet_why=rest.lstrip(" :,;–—-"), reach=reach,
                 permissions=tuple(dict.fromkeys(_PERMISSION.findall(asked))), keys=lines.get("keys", ""),
                 use_log="" if no_log is not None else use_log, use_log_why=no_log or "",
                 install="" if _none(install) is not None else install,
                 sample="" if _none(sample) is not None else sample)


def promises(plan: str) -> list[Promise]:
    """`## Promises`: "- P1: ..." lines, in order."""
    return [Promise(name, _JUDGED.sub("", text).strip(), bool(_JUDGED.search(text)))
            for name, text in _PROMISE.findall(_section(plan, "Promises"))]


def usual(text: str) -> str:
    """A path or name as it is compared: / for \\, no ./, case kept."""
    name = text.strip().replace("\\", "/")
    while "/./" in name:
        name = name.replace("/./", "/")
    while name.startswith("./"):
        name = name[2:]
    return name


def one_file(start: Start) -> bool:
    """Whether this is a page that is one file, opened from disk: no server, nothing to install."""
    return start.form == "page" and start.at.lower().endswith(".html") and "://" not in start.at


def _step_sections(plan: str) -> list[tuple[int, str]]:
    return [(int(found[1]), body) for heading, body in work_store.md_sections(plan)
            if (found := _STEP_HEAD.match(heading))]


def _made(body: str) -> Made:
    fields: dict[str, str] = {}
    for name, value in _FIELD.findall(body):
        fields.setdefault(name.casefold(), value.strip())
    wrong = []
    for name in ("Makes", "Needs"):
        said = fields.get(name.casefold())
        if said is None:
            wrong.append(f"it has no `{name}:` line")
        elif not _TICKED.search(said) and not _NONE.match(said):
            wrong.append(f"{name} names nothing in backticks")
    needed = fields.get("needs", "")
    needs = []
    for found in _TICKED.finditer(needed):
        at = _STEP_OF.match(needed, found.end())
        needs.append((usual(found[1]), at[1].lower() if at else ""))
    makes = [usual(name) for key in ("makes", "files") for name in _TICKED.findall(fields.get(key, ""))]
    return Made(tuple(dict.fromkeys(makes)), tuple(needs), tuple(_ID.findall(fields.get("promises", ""))), tuple(wrong))


def steps_of(plan: str) -> dict[int, Made]:
    """What each `## Step NN` section says; the first of two."""
    out: dict[int, Made] = {}
    for n, body in _step_sections(plan):
        out.setdefault(n, _made(body))
    return out


def _fact_problems(plan: str, forms: Sequence[str], strict: bool) -> list[str]:
    said, out = facts(plan), []
    if not said.language or not said.why:
        out.append("`## Language` needs one line: the language, a colon and why")
    if not said.test:
        out.append("Build facts have no test command in backticks")
    if not said.checker and not said.checker_why:
        out.append("Build facts have no checker (a command in backticks, or `none: <why>`)")
    if not said.start_why:
        started = {start.form for start in said.starts}
        out += [f"Build facts have no start for {form} (`- Start ({form}): ...`, or `- Start: none: <why>`)"
                for form in forms if form not in started]
        if not forms and not started:
            out.append("Build facts have no start (`- Start (page): ...`, or `- Start: none: <why>`)")
    if not _lines(plan).get("packages"):
        out.append("Build facts have no packages line (`none` if there are none)")
    if said.internet not in ("none", "packages", "open"):
        out.append("Build facts need an internet line: none, packages or open")
    elif strict and said.internet == "open":
        out.append("the app is strict, so its internet in Build facts can't be open")
    if not said.reach:
        out.append("Build facts have no reach line (what the app may touch)")
    if not said.keys:
        out.append("Build facts have no keys line (`none` if it has none)")
    if not said.use_log and not said.use_log_why:
        out.append("Build facts have no use log (`- Use log: <file>`, or `none: <why>`)")
    return out


def _promise_problems(plan: str, made: dict[int, Made], forms: Sequence[str]) -> list[str]:
    listed, out = promises(plan), []
    ids = [promise.id for promise in listed]
    used = {name for step in made.values() for name in step.promises}
    if not listed:
        out.append("PLAN.md has no `## Promises` (P1, P2, ...)")
    elif ids != [f"P{n}" for n in range(1, len(ids) + 1)]:
        out.append("the promise ids aren't P1, P2, ... without a gap or a twin")
    out += [f"no step's `Promises:` line names {p.id}" for p in listed if not p.judged and p.id not in used]
    out += [f"step {n:02d} names {name}, which isn't under `## Promises`"
            for n, step in sorted(made.items()) for name in step.promises if name not in ids]
    logs = any(p.id in used and p.text.casefold().startswith(USE_LOG.casefold()) for p in listed)
    if not logs and not facts(plan).use_log_why:
        out.append(f'no promise that a step makes begins with "{USE_LOG}" (or `- Use log: none: <why>`)')
    off = (p for p in listed if p.id in used and not p.judged and p.text.casefold().startswith(PC_OFF.casefold()))
    if "android" in forms and not any(off):
        out.append(f'an Android app needs a promise that begins "{PC_OFF}", made by a step and not judged by the user')
    return out


def _group_problems(plan: str, progress: work_store.Progress) -> list[str]:
    if work_store.parse_groups(plan) is None:                       # what the briefs are planned by
        return ["PLAN.md has no `## Brief groups` section"]
    ranges = [(int(found[1]), int(found[2] or found[1])) for line in _section(plan, "Brief groups").splitlines()
              if (found := work_store.GROUP_RE.match(line))]
    numbers = {step.n for step in progress.steps}
    look = {step.n for step in progress.steps if work_store.is_look_step(step.text)}
    covered = [n for a, b in ranges for n in range(a, b + 1)]
    out = []
    if any(b < a for a, b in ranges):
        out.append("`## Brief groups` has a range that runs backwards")
    if covered != sorted(set(covered)):
        out.append("`## Brief groups` doesn't name the steps in order, each once")
    if left := sorted(numbers - set(covered)):
        out.append(f"`## Brief groups` leaves out step {', '.join(f'{n:02d}' for n in left)}")
    if set(covered) - numbers:
        out.append("`## Brief groups` names a step that isn't in PROGRESS.md")
    for a, b in ranges:
        group = numbers & set(range(a, b + 1))
        if b - a + 1 > MOST_STEPS:
            out.append(f"the brief group {a:02d}–{b:02d} has more than {MOST_STEPS} steps")
        if group & look and group - look:
            out.append(f"the brief group {a:02d}–{b:02d} mixes Look steps with others")
    if look and numbers - look and min(look) < max(numbers - look):
        out.append("the Look steps must come last")
    return out


def _need_problems(made: dict[int, Made], exists: Callable[[str], bool]) -> list[str]:
    """E88: each need is among the `Makes` or the promises of the step it names, and that step comes earlier."""
    out = []
    for n, step in sorted(made.items()):
        out += [f"step {n:02d}: {wrong}" for wrong in step.wrong]
        for name, at in step.needs:
            what = f"step {n:02d} needs `{name}`"
            if at == "there already":
                if not exists(name):
                    out.append(f"{what} (there already), which isn't in the app's code")
            elif not at:
                out.append(f"{what} without its step")
            elif not (int(at) < n and int(at) in made):
                out.append(f"{what} of step {int(at):02d}, which isn't an earlier step")
            elif name not in made[int(at)].makes and name not in made[int(at)].promises:
                out.append(f"{what}, which step {int(at):02d} doesn't make")
    return out


def problems(plan: str, progress: work_store.Progress, *, forms: Sequence[str], strict: bool,
             exists: Callable[[str], bool]) -> list[str]:
    """What the plan lacks (E37, E44, E81, E88), one line each, naming the step or the section. `forms`: what a new app
    becomes, each of which needs a start; none for an app that is there, where any start will do. `exists` says whether
    a path is in that app's code."""
    numbers = [step.n for step in progress.steps]
    out = []
    if progress.state != "ACTIVE":
        out.append("PROGRESS.md must say `State: ACTIVE`")
    if not numbers:
        out.append("PROGRESS.md has no steps")
    elif numbers != list(range(1, len(numbers) + 1)):
        out.append("the steps in PROGRESS.md aren't numbered 01, 02, ... without a gap or a twin")
    out += [f'step {step.n:02d} needs "(about N%)" of at most {MOST_PERCENT}% in PROGRESS.md' for step in progress.steps
            if step.cost is None or not 0 < step.cost <= MOST_PERCENT]
    sections = [n for n, _body in _step_sections(plan)]
    out += [f"PLAN.md has no `## Step {n:02d}` section" for n in dict.fromkeys(numbers) if n not in sections]
    for n in dict.fromkeys(sections):
        if n not in numbers:
            out.append(f"PLAN.md has a section for step {n:02d}, which isn't in PROGRESS.md")
        elif sections.count(n) > 1:
            out.append(f"PLAN.md has two sections for step {n:02d}")
    made = {n: step for n, step in steps_of(plan).items() if n in numbers}
    return [*out, *_fact_problems(plan, forms, strict), *_promise_problems(plan, made, forms),
            *_group_problems(plan, progress), *_need_problems(made, exists)]
