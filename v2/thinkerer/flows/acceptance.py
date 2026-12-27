"""An app's acceptance tests (G6 brief, step 117; SPEC 5.3, RECIPE 6): the planner writes them beside the brief in
`work\\<id>\\steps\\acceptance\\`, a throwaway version of the group shows that each can fail and can pass (phase
"trial"), the other family checks them with the brief, the program seals them, switches each step's on as it starts and
runs them with the gates.

Their list, `MANIFEST.json`, is the planner's, and the program keeps its own marks in it: `sha256`, `activated`,
`reopened` and `reason` of a test, `sealed` and `rounds` of the list.

A part only reads. What the trial needs lies in `work\\<id>\\.trial\\`: `code\\` the throwaway version, `result.json`
what its tests did. It is deleted before the group's first step.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import Config
from ..engine import phases, wsl
from ..engine.decide import Task
from ..engine.phases import RunResult, RunSetup, Settled
from ..store import files, history, journal, plans
from ..store import work as work_store
from ..store.work import Work
from . import approval, briefs, checks, form, gates, plan, reads, registry, rules, work_runs
from .work_runs import Wait, table

if TYPE_CHECKING:
    from ..context import Context

FOLDER = "acceptance"                                  # below the work's steps\
MANIFEST = "MANIFEST.json"
TRIAL = ".trial"
RESULT = "result.json"
MOST_COPIED = 2 * 1024 ** 3                            # of code; a bigger app has no throwaway version
ACCEPTANCE = "its acceptance tests"                    # the gate's name
OWN = ("sha256", "activated", "reopened", "reason")    # the program's marks on a test
# never in a copy: git and the caches. Installed packages are no cache, so the tests find them there.
SKIPPED = frozenset({".git"} | {name.rstrip("/") for name in approval.PACKAGE_EXCLUDES
                                if name not in (".venv/", "venv/", "node_modules/")})
CANT_READ = "the list of its acceptance tests can't be read"
NO_SANDBOX = "The throwaway version needs Ubuntu's sandbox, which isn't there."
WRAP_UP = "Quota wrap-up: stop working now. This version is thrown away, so there is nothing to write down."

_HASH = re.compile(r"[0-9a-f]{64}")
_STEP = re.compile(r"Step\s+0*(\d+)\b", re.IGNORECASE)
_NOTHING = re.compile(r"(?im)^[ \t]*(?:[-*>]+[ \t]*)?\**nothing to try\**[ \t]*:\**[ \t]*[^ \t*]")


class _CantRun(Exception):
    """The tests couldn't be run at all: the environment, so no verdict on them."""


# ---- the list ------------------------------------------------------------------------------------------------------

def folder(work_dir: Path) -> Path:
    return work_dir / "steps" / FOLDER


def listed(work_dir: Path) -> dict[str, Any]:
    """MANIFEST.json, checked; {} when there is none, or one of another shape."""
    return _parsed(plan.doc(folder(work_dir) / MANIFEST)[0])


def _parsed(text: str) -> dict[str, Any]:
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return {}
    if not (isinstance(data, dict) and isinstance(data.get("run"), str) and isinstance(data.get("tests"), list)):
        return {}
    for test in data["tests"]:
        if not (isinstance(test, dict) and all(isinstance(test.get(k), str) and test[k] for k in ("file", "target"))
                and type(test.get("step")) is int and isinstance(test.get("promises"), list)
                and all(isinstance(p, str) for p in test["promises"])):
            return {}
    return data


def _tests(data: Mapping[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = data.get("tests", [])
    return found


def _sealed(test: Mapping[str, Any]) -> bool:
    return bool(_HASH.fullmatch(str(test.get("sha256")))) and not test.get("reopened")


def _marked(test: Mapping[str, Any]) -> dict[str, Any]:
    """Where the program switched it on: {target, sha256}; {} when it didn't."""
    found = test.get("activated")
    return found if isinstance(found, dict) else {}


def digest(path: Path) -> str:
    """The sha256 of the file's bytes; "" when there is no file that can be read."""
    try:
        return hashlib.sha256(files.read_bytes(path)).hexdigest()
    except OSError:
        return ""


def _safe(root: Path, name: str) -> Path | None:
    """`root / name` when it is a plain path below it, with no link on the way and nothing of git's."""
    try:
        path = files.safe(root, name)
    except (OSError, ValueError):
        return None
    at = root
    for part in Path(name).parts:
        at = at / part
        if part.rstrip(". ").casefold() == ".git" or files.is_link(at):
            return None
    return path


# ---- what a brief must bring ---------------------------------------------------------------------------------------

def wanted(work: Work) -> bool:
    """Whether the plan names a test command, so there is a runner to write acceptance tests for (a v1 plan has none)."""
    return bool(plans.facts(plan.doc(work.dir / plan.PLAN)[0]).test)


def _runner(command: str) -> list[str]:
    """The words of a test command that say which runner it is: `python3 -m pytest`, `cargo test`, `pytest`."""
    words = command.split()
    if words[1:2] == ["-m"]:
        return words[:3]
    return words[:2] if words[1:2] in (["test"], ["run"]) else words[:1]


def _nothing_to_try(work: Work, group: briefs.Group) -> set[int]:
    """The steps whose section of the brief says "nothing to try: <why>"."""
    name = work_store.briefs_written(work.dir).get(group.first) or \
        work_store.brief_path(work.dir, group.first, group.last).name
    found = set()
    for heading, body in work_store.md_sections(plan.doc(work.dir / "steps" / name)[0]):
        if (step := _STEP.match(heading)) and _NOTHING.search(body):
            found.add(int(step[1]))
    return found


def problems(ctx: Context, work: Work, group: briefs.Group) -> list[str]:
    """E45: what the group's acceptance tests lack, one line each; they join the brief's."""
    nothing = _nothing_to_try(work, group)
    need = [] if group.look else [s.n for s in group.steps if s.n not in nothing]
    if not (folder(work.dir) / MANIFEST).is_file():
        return [f"there is no steps\\{FOLDER}\\{MANIFEST}: write a few tests for each step and list them there"] \
            if need else []
    data = listed(work.dir)
    if not data:
        return [f'steps\\{FOLDER}\\{MANIFEST} isn\'t of the form {{"tests": [{{"file", "step", "promises", "target"}}], '
                '"run"}']
    text = plan.doc(work.dir / plan.PLAN)[0]
    test_command, known = plans.facts(text).test, {p.id for p in plans.promises(text)}
    out, names, targets, code = [], set[str](), set[str](), work_runs.code_of(work)
    runner = _runner(test_command)
    if data["run"].split()[:len(runner)] != runner or "{files}" not in data["run"]:
        out.append(f'"run" must begin like the plan\'s test command (`{test_command}`) and name {{files}}')
    for test in _tests(data):
        name, target = test["file"], test["target"]
        if name.casefold() in names:
            out.append(f"`{name}` is listed twice")
        if plans.usual(target).casefold() in targets:
            out.append(f"two tests have the target `{target}`")
        names.add(name.casefold())
        targets.add(plans.usual(target).casefold())
        out += [f"`{name}` names {p}, which isn't a promise of the plan" for p in test["promises"] if p not in known]
        source, spot = _safe(folder(work.dir), name), _safe(code, target)
        if source is None or name == MANIFEST or not source.is_file():
            out.append(f"`{name}` isn't a file in steps\\{FOLDER}\\")
        elif _sealed(test) and digest(source) != test["sha256"]:
            out.append(f"`{name}` belongs to an earlier step and was changed")
        if spot is None:
            out.append(f"the target `{target}` isn't a plain path inside the app")
        elif not _sealed(test) and spot.exists() and _marked(test).get("target") != target:
            out.append(f"`{target}` is there already: a test goes into a new file of its own")
    have = {test["step"] for test in _tests(data)}
    return out + [f'step {n:02d} has no acceptance test (or say "nothing to try: <why>" in its section)'
                  for n in need if n not in have]


# ---- around the runs that write them -------------------------------------------------------------------------------

def snapshot(work_dir: Path) -> dict[str, bytes]:
    """Every file of the folder as it is, by its name below the work's folder."""
    top = folder(work_dir)
    found = sorted(top.rglob("*")) if top.is_dir() else []
    return {path.relative_to(work_dir).as_posix(): files.read_bytes(path) for path in found if path.is_file()}


def put_back(work_dir: Path, before: Mapping[str, bytes]) -> None:
    """The folder as `snapshot` saw it: what the run made goes, what it changed or deleted is written again."""
    for name in snapshot(work_dir):
        if name not in before:
            files.unlink(files.safe(work_dir, name))
    for name, data in before.items():
        path = work_dir / name
        if not path.is_file() or files.read_bytes(path) != data:
            files.write_bytes(path, data)


def _planners(test: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in test.items() if key not in OWN}


def keep(work_dir: Path, before: Mapping[str, bytes]) -> str:
    """After a run that may write the list: a sealed test is as it was before (put back with a note when it isn't), and
    the program's marks are its own, whatever the run wrote. The caller holds the journal's lock and the work's."""
    name = f"steps/{FOLDER}/{MANIFEST}"
    old = _parsed(before.get(name, b"").decode("utf-8-sig", "replace"))
    held = [test for test in _tests(old) if _sealed(test)]
    changed = False
    for test in held:
        source, data = f"steps/{FOLDER}/{test['file']}", before.get(f"steps/{FOLDER}/{test['file']}")
        path = work_dir / source
        if data is not None and (not path.is_file() or files.read_bytes(path) != data):
            files.write_bytes(path, data)
            changed = True
    new = listed(work_dir)
    if not new:
        if held:
            files.write_bytes(work_dir / name, before[name])
            changed = True
    else:
        was = {test["file"]: test for test in _tests(old)}
        switched = {str(_marked(test).get("target")): test["activated"] for test in _tests(old) if _marked(test)}
        tests = []
        for test in _tests(new):
            earlier = was.get(test["file"], {})
            if _sealed(earlier):
                changed = changed or _planners(test) != _planners(earlier)
                tests.append(earlier)
                continue
            mine = _planners(test) | {key: earlier[key] for key in OWN if key in earlier}
            if test["target"] in switched:
                mine["activated"] = switched[test["target"]]
            tests.append(mine)
        there = {test["file"] for test in tests}
        gone = [test for test in held if test["file"] not in there]
        changed = changed or bool(gone)
        kept = {"tests": gone + tests, "run": new["run"]} | {k: old[k] for k in ("sealed", "rounds") if k in old}
        if kept != new:
            files.write_json(work_dir / name, kept)
    return "an earlier step's test was changed; it was put back" if changed else ""


def fixed(ctx: Context, work: Work, group: briefs.Group, player: str) -> None:
    """The planner's fix of tests a builder called wrong is in: the other family checks them. The caller holds the
    journal's lock and the work's."""
    data = listed(work.dir)
    steps = {s.n for s in group.steps}
    mine = [test for test in _tests(data) if test.get("reopened") and test["step"] in steps]
    if not mine:
        return
    for test in mine:
        del test["reopened"]
    files.write_json(folder(work.dir) / MANIFEST, data)
    for n in sorted({test["step"] for test in mine}):
        work_runs.written(ctx, work, f"acceptance-{n:02d}", player)


# ---- the trial (E86) -----------------------------------------------------------------------------------------------

def _result(work_dir: Path) -> dict[str, Any]:
    found: dict[str, Any] = files.read_json(work_dir / TRIAL / RESULT, {})
    return found


def _untried(data: Mapping[str, Any], group: briefs.Group) -> bool:
    """Whether the group has a test a throwaway version tries: unsealed, and not one taken back after it was sealed."""
    rounds = data.get("rounds")
    steps = {s.n for s in group.steps} - ({int(n) for n in rounds if n.isdigit()} if isinstance(rounds, dict) else set())
    return any(test["step"] in steps and not _sealed(test) for test in _tests(data))


def _trial_due(work_dir: Path) -> bool:
    """None made yet; or one more after the planner's fix (round 1) or after the check changed a test."""
    result = _result(work_dir)
    return not result or result.get("round") == 1 or result.get("recheck") == "needed"


def _skipped(at: str, names: list[str]) -> list[str]:
    return [n for n in names if n in SKIPPED or n.endswith(".pyc") or files.is_link(os.path.join(at, n))]


def _too_big(code: Path) -> bool:
    total = 0
    for at, dirs, names in os.walk(code):
        left = set(_skipped(at, [*dirs, *names]))
        dirs[:] = [d for d in dirs if d not in left]
        for name in names:
            if name not in left:
                total += os.lstat(os.path.join(at, name)).st_size
        if total > MOST_COPIED:
            return True
    return False


def _no_trial(ctx: Context, work: Work) -> str:
    """Why this work has no throwaway version at all; "" when it has one."""
    try:
        commands = rules.effective(ctx, work.app, work.id).values["commands"]
    except rules.RulesUnreadable:
        return ""                                       # the run's setup says why it can't start
    if not commands:
        return "this app's rules allow no commands"
    code = work_runs.code_of(work)
    if {"android", "windows"} & set(form.of(work)):
        return "an Android app or a Windows program can't be built without the internet, so there was no throwaway version"
    return "the code is over 2 GB, so there was no throwaway version" if _too_big(code) else ""


def trial_part(ctx: Context, cfg: Config, work: Work) -> Task | Wait | None:
    """After the brief and before its check: a throwaway version of the group, to try its tests on."""
    group = briefs.next_group(work)
    if group is None or group.look:
        return None
    name = work_store.briefs_written(work.dir).get(group.first)
    if name is None or table(work.item, "problems").get(f"brief-{work_store.brief_first(name):02d}"):
        return None
    if not _untried(listed(work.dir), group) or not _trial_due(work.dir):
        return None
    if work_runs.used_up(ctx, cfg, work, "trial", group.first) or _no_trial(ctx, work):
        return None
    return work_runs.task(ctx, cfg, work_runs.build_of(ctx, work), "trial",
                          f"try the tests of step {group.first:02d} on a throwaway version", step=group.first,
                          brief=name, group=group)


def _drop(work_dir: Path, name: str) -> None:
    """Delete one of the trial's own folders, with a look at the path right before: below this work, and no link."""
    approval._rmtree(files.safe(work_dir, name))


def _copy(ctx: Context, code: Path, target: Path, bash: gates.Bash = wsl.bash) -> None:
    """The code without git and the caches. Windows can't copy a link that was made in Ubuntu, and without its links a
    Python environment has no Python, so Ubuntu copies those."""
    links: list[str] = []

    def skipped(at: str, names: list[str]) -> list[str]:
        out = _skipped(at, names)
        links.extend(Path(at, n).relative_to(code).as_posix() for n in out if n not in SKIPPED
                     and getattr(os.lstat(os.path.join(at, n)), "st_reparse_tag", 0) == files.LINKS[2])
        return out

    shutil.copytree(code, target, ignore=skipped)
    if links:
        # in brackets: `marked` asks for the exit code of one command, and either `tar` can be the one that fails
        ran = gates.marked(ctx.config, f"(set -o pipefail; cd {shlex.quote(wsl.to_linux(code))} && "
                                       f"tar -cf - --null --no-recursion -T <(printf '%s\\0' {shlex.join(links)}) "
                                       f"| tar -xf - -C {shlex.quote(wsl.to_linux(target))}) </dev/null", seconds=120, bash=bash)
        if ran.code != 0:
            raise OSError(ran.why or "Ubuntu couldn't copy its links")


def _setup(ctx: Context, task: Task) -> RunSetup:
    """In Ubuntu's sandbox with no internet, on a copy of the code that is all the run sees of the work."""
    work = work_runs.now(ctx, task)
    ready = work_runs.setup(ctx, task, commands=True)
    if not task.data["commands"]:
        raise work_runs.NotNow(NO_SANDBOX)
    trial = work.dir / TRIAL
    copy = trial / "code"
    try:
        _drop(work.dir, f"{TRIAL}/code")                # left by a crash, or the first round's
        _drop(work.dir, f"{TRIAL}/before")
        _copy(ctx, work_runs.code_of(work), copy)
    except (OSError, ValueError) as err:
        raise work_runs.NotNow(f"The code couldn't be copied for the throwaway version ({type(err).__name__}).") from err
    env_file = form.prepare(trial, copy, form.of(work))
    deny = reads.run_deny(ctx, work.app, work.id, commands=True, folders=[copy])
    deny += [f"Read({name}/**)" for name in reads._forms(folder(work.dir))]
    return replace(ready, cwd=copy, workdir=copy, deny=deny, env_file=env_file,
                   add_dirs=[trial / phases.BUILD_ENV] if env_file else [],
                   network={"allowedDomains": [form.LOCALHOST] if ready.emulator else [], "strictAllowlist": True},
                   wrap_up_message=WRAP_UP)


def _prompt(ctx: Context, task: Task) -> str:
    work = work_runs.now(ctx, task)
    group: briefs.Group = task.data["group"]
    eff = rules.effective(ctx, work.app, work.id)
    offline = replace(eff, values={**eff.values, "internet": "none", "sites": [], "tools": []})
    build = "\n".join(filter(None, (form.rule(form.of(work), "none", "."), work_runs.HIDDEN)))
    return phases.render_prompt(
        ctx, "execute_trial.md", date=time.strftime("%Y-%m-%d", time.localtime(ctx.clock())),
        steps_label=briefs._label(group), step_lines="\n".join(f"- {s.n:02d} {s.text}" for s in group.steps),
        rules=rules.commands_rule(ctx, offline, ".", build=build),
        brief=plan.doc(work.dir / "steps" / str(task.data["brief"]))[0])


def _files(ctx: Context, task: Task) -> list[str]:
    return [str(work_store.work_dir(ctx, task.app or "", task.work or "") / TRIAL / "code" / "*")]


def _outcomes(ctx: Context, work: Work, code: Path, run: str, tests: Sequence[Mapping[str, Any]],
              bash: gates.Bash) -> dict[str, bool]:
    """Whether each test passes, run by itself on the throwaway copy `code`, which seems to be the real one in there: its
    installed programs name that place."""
    for test in tests:
        source, spot = _safe(folder(work.dir), test["file"]), _safe(code, test["target"])
        if source is None or spot is None:
            raise _CantRun(f"`{test['target']}` can't be written")
        files.write_bytes(spot, files.read_bytes(source))
    env = form.prepare(work.dir / TRIAL, work_runs.code_of(work), form.of(work))
    out = {}
    for test in tests:
        ran = gates.run(ctx.config, code, run.replace("{files}", shlex.quote(test["target"])),
                        seconds=gates.limit(ctx.config), env_file=env, at=work_runs.code_of(work), bash=bash)
        if ran.code is None or gates.absent(ran):
            raise _CantRun(ran.why or "a program the test command needs isn't in Ubuntu")
        got = gates.counts(ran.out)
        out[test["file"]] = bool(ran.code == 0 and got and got.passed and not got.failed and not got.skipped)
    return out


def _tried(ctx: Context, work: Work, group: briefs.Group, bash: gates.Bash) -> list[str]:
    """E86: each of the group's tests fails on a copy of the untouched code and passes on the throwaway version; what
    didn't, a line each."""
    data = listed(work.dir)
    steps = {s.n for s in group.steps}
    tests = [test for test in _tests(data) if test["step"] in steps and not _sealed(test)]
    _drop(work.dir, f"{TRIAL}/before")
    try:
        _copy(ctx, work_runs.code_of(work), work.dir / TRIAL / "before", bash)
        before = _outcomes(ctx, work, work.dir / TRIAL / "before", data["run"], tests, bash)
    finally:
        _drop(work.dir, f"{TRIAL}/before")
    after = _outcomes(ctx, work, work.dir / TRIAL / "code", data["run"], tests, bash)
    return [f"`{name}` passes with nothing built yet, so it tests nothing" for name, ok in before.items() if ok] + \
        [f"`{name}` doesn't pass on a throwaway version that was built to the brief" for name, ok in after.items() if not ok]


def _settle(ctx: Context, task: Task, result: RunResult, bash: gates.Bash = wsl.bash) -> Settled:
    group: briefs.Group = task.data["group"]
    finished = result.stop.startswith("finished")
    cant, failed = "", []
    if finished:                                        # the tests run outside the journal's lock: they take minutes
        try:
            failed = _tried(ctx, work_runs.now(ctx, task), group, bash)
        except (_CantRun, phases.CantStart) as err:
            cant = str(err)
        except (OSError, ValueError, files.Locked) as err:
            cant = type(err).__name__

    def take(work: Work) -> Settled:
        if not finished:
            return Settled(False, "the throwaway version was cut short")
        if cant:
            return Settled(False, f"the acceptance tests couldn't be tried: {cant}")
        was = _result(work.dir)
        if not was:
            number, recheck = 1 if failed else 0, ""
            if failed:                                  # the planner gets one run to fix the brief or the tests
                key = f"brief-{work_store.brief_first(str(task.data['brief'])):02d}"
                work_runs.note_problems(work, key, [f"{line}: fix the test or the brief" for line in failed])
        elif was.get("round") == 1:
            number, recheck = 2, ""
        else:
            number, recheck = was.get("round", 0), "done"
        files.write_json(work.dir / TRIAL / RESULT,
                         {"step": group.first, "round": number, "recheck": recheck, "failed": failed})
        note = f"{len(failed)} didn't do as they should: {failed[0]}" if failed else "the tests did as they should"
        return Settled(True, note, kept=(work_store.ITEM,))

    return work_runs.settle(ctx, task, result, f"throwaway version for {briefs._label(group)}", take)


# ---- the check -----------------------------------------------------------------------------------------------------

def of_step(work_dir: Path, step: int) -> list[str]:
    """The files of one step's tests, by their names below the work's folder."""
    return [f"steps/{FOLDER}/{test['file']}" for test in _tests(listed(work_dir))
            if test["step"] == step and _safe(folder(work_dir), test["file"])]


def check_note(ctx: Context, work: Work, step: int, reopened: bool) -> str:
    """What the check's prompt says of the tests."""
    data = listed(work.dir)
    if reopened:
        mine = [test for test in _tests(data) if test["step"] == step]
        reason = next((str(test["reason"]) for test in mine if test.get("reason")), "not said")
        named = ", ".join(f"`{test['file']}`" for test in mine)
        return (f"- only the acceptance tests of step {step:02d} changed, because a builder called them wrong: {reason}\n"
                f"   Check {named} in `steps\\{FOLDER}\\` against the brief and fix only those files.")
    lines = [f"- **the acceptance tests** in `steps\\{FOLDER}\\` and their list `{MANIFEST}`, which you may change too: "
             "each step has one that can fail, they test only what the brief fixes, and none needs the internet. A test "
             "with a `sha256` belongs to an earlier step: leave it."]
    result = _result(work.dir)
    if failed := result.get("failed"):
        lines.append("A throwaway version couldn't show that these do their job: " + "; ".join(map(str, failed)) + ".")
    elif not result:
        lines.append(f"Nobody ran these tests: {_no_trial(ctx, work) or 'the throwaway version did not run'}.")
    return "\n   ".join(lines)


def after_check(ctx: Context, work: Work, before: Mapping[str, bytes], bash: gates.Bash) -> bool:
    """A test the check changed runs on the throwaway version, with no tokens; whether one of them fails there."""
    copy = work.dir / TRIAL / "code"
    data = listed(work.dir)
    changed = [test for test in _tests(data) if not _sealed(test) and (path := _safe(folder(work.dir), test["file"]))
               and path.is_file() and files.read_bytes(path) != before.get(f"steps/{FOLDER}/{test['file']}")]
    if not copy.is_dir() or not changed:
        return False
    try:
        return not all(_outcomes(ctx, work, copy, data["run"], changed, bash).values())
    except (_CantRun, phases.CantStart, OSError, ValueError, files.Locked) as err:
        ctx.log.warning("%s: the changed tests couldn't be tried (%s)", work.app, type(err).__name__)
        return False


def recheck(work_dir: Path) -> None:
    """One more throwaway version, once."""
    result = _result(work_dir)
    if result and result.get("recheck") != "done":
        files.write_json(work_dir / TRIAL / RESULT, {**result, "recheck": "needed"})


# ---- the seal ------------------------------------------------------------------------------------------------------

def _pending(work: Work, data: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The entries of `data` for the next group's tests that aren't sealed."""
    group = briefs.next_group(work)
    steps = {s.n for s in group.steps} if group else set()
    return [test for test in _tests(data) if test["step"] in steps and not _sealed(test)]


def _not_yet(ctx: Context, work: Work, pending: Sequence[Mapping[str, Any]]) -> str:
    """Why the next group's tests can't be sealed yet; "" when they can."""
    group = briefs.next_group(work)
    assert group is not None                            # there is nothing to seal without one
    name = work_store.briefs_written(work.dir).get(group.first)
    if name is None:
        return "the brief isn't written yet"
    number = work_store.brief_first(name)
    if table(work.item, "problems").get(f"brief-{number:02d}") or any(test.get("reopened") for test in pending):
        return "the brief waits for a fix"
    cfg, steps = Config(ctx.config), {s.n for s in group.steps}
    for key in checks.due(work):
        kind, _, n = key.partition("-")
        mine = kind == "brief" and int(n) == number or kind == "acceptance" and int(n) in steps
        if mine and not work_runs.used_up(ctx, cfg, work, "brief_check", int(n)):
            return "the check hasn't been made yet"
    if _result(work.dir).get("recheck") == "needed" and not work_runs.used_up(ctx, cfg, work, "trial", group.first):
        return "the changed tests wait for one more throwaway version"
    return ""


def seal(ctx: Context, work: Work) -> str:
    """E45, E86: give the next group's tests their hashes and delete the throwaway version, once the brief is checked (or
    its check is skipped, owed or unchecked). "" when that is done, else why not. The upkeep's: the parts only read."""
    path, data = folder(work.dir) / MANIFEST, listed(work.dir)
    if path.is_file() and not data:
        return CANT_READ
    pending = _pending(work, data)
    if not pending and not (work.dir / TRIAL).exists():
        return ""
    if pending and (why := _not_yet(ctx, work, pending)):
        return why
    written: list[Path | str] = []
    why = ""
    try:
        with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
            if pending:
                sources = [_safe(folder(work.dir), test["file"]) for test in pending]
                for test, source in zip(pending, sources):
                    if source is None or not source.is_file():
                        return f"`{test['file']}` is missing"
                for test, source in zip(pending, sources):
                    assert source is not None
                    content = files.read_bytes(source)
                    if b"\r\n" in content:              # hashes are of the bytes, and the copies are written with LF
                        files.write_bytes(source, content.replace(b"\r\n", b"\n"))
                    test["sha256"] = digest(source)
                    written.append(source)
                data["sealed"] = ctx.clock()
                files.write_json(path, data)
                written.append(path)
            try:
                _drop(work.dir, TRIAL)
            except (OSError, ValueError):
                why = "the throwaway version couldn't be deleted"       # the seal is on: the next pass deletes it
    except files.Locked:
        return registry.BUSY
    if written:
        history.commit(ctx, "projects", f"acceptance tests sealed: {work.app}", written)
    return why


def seal_part(ctx: Context, cfg: Config, work: Work) -> Task | Wait | None:
    """No step starts before the group's tests are sealed and the throwaway version is gone."""
    if (folder(work.dir) / MANIFEST).is_file() and not listed(work.dir):
        return Wait("alert", {"what": CANT_READ})
    return Wait("building") if _pending(work, listed(work.dir)) or (work.dir / TRIAL).exists() else None


def upkeep(ctx: Context) -> None:
    for build in work_runs.builds(ctx):
        if not work_runs.finished(build.work):
            try:
                seal(ctx, build.work)
            except Exception:
                ctx.log.exception("%s: its acceptance tests couldn't be sealed", build.work.app)


# ---- as the steps go -----------------------------------------------------------------------------------------------

def _switch_on(work: Work, test: dict[str, Any]) -> str:
    """Copy one sealed test to its place in the code, never over a file the program didn't put there; why not, or ""."""
    name, target = test["file"], test["target"]
    source, spot = _safe(folder(work.dir), name), _safe(work_runs.code_of(work), target)
    if source is None or digest(source) != test["sha256"]:
        return f"`{name}` isn't as it was sealed"
    if spot is None:
        return f"`{target}` isn't a plain path inside the app"
    mark = _marked(test)
    have = digest(spot)
    if spot.exists() and have != test["sha256"] and (not have or mark.get("target") != target):
        return f"`{target}` holds another file already"
    old = str(mark.get("target"))
    if mark and old != target and (before := _safe(work_runs.code_of(work), old)) and digest(before) == mark.get("sha256"):
        files.unlink(before)                            # the program's own copy, as it left it
    if have != test["sha256"]:
        files.write_bytes(spot, files.read_bytes(source))
    test["activated"] = {"target": target, "sha256": test["sha256"]}
    return ""


def activate(ctx: Context, work: Work, step: int) -> list[str]:
    """As a step starts: its tests go to their places, and those of the steps before are put back as they were. What
    stops the step, a line each."""
    path = folder(work.dir) / MANIFEST
    if not path.is_file():
        return []
    out = []
    try:
        with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
            data = listed(work.dir)
            if not data:
                return [CANT_READ]
            was = json.dumps(data)
            for test in _tests(data):
                if test["step"] != step and not _marked(test):
                    continue
                if not _sealed(test):
                    if test["step"] == step:
                        out.append(f"`{test['file']}` isn't sealed yet")
                    continue
                try:
                    why = _switch_on(work, test)
                except OSError as err:
                    why = f"`{test['target']}` couldn't be written ({type(err).__name__})"
                out += [why] if why else []
            if json.dumps(data) != was:
                files.write_json(path, data)
    except files.Locked:
        return [registry.BUSY]
    history.commit(ctx, "projects", f"acceptance tests on: {work.app} step {step:02d}", [path])
    return out


def _meant(work_dir: Path, data: Mapping[str, Any], step: int | None) -> list[dict[str, Any]]:
    """All the tests; with a `step`, those of the ticked steps and of that one, since a failed step's went with its code."""
    if step is None:
        return _tests(data)
    progress = work_store.parse_progress(files.read_text(work_dir / work_store.PROGRESS) or "")
    steps = {s.n for s in progress.steps if s.done} | {step}
    return [test for test in _tests(data) if test["step"] in steps]


def copies(work: Work, step: int | None = None) -> list[Path]:
    """The tests that are switched on in the code folder (of one step, or all)."""
    found = (_safe(work_runs.code_of(work), str(_marked(test).get("target"))) for test in _tests(listed(work.dir))
             if _marked(test) and step in (None, test["step"]))
    return [path for path in found if path is not None and path.is_file()]


def broken(work_dir: Path, step: int | None = None) -> str:
    """What of the sealed tests, and of their copies in the code, isn't as it was; "" when all is. `step`: see `gate`."""
    if not (folder(work_dir) / MANIFEST).is_file():
        return ""
    data = listed(work_dir)
    if not data:
        return CANT_READ
    code = work_store.workdir(work_dir, work_store.load_item(work_dir) or {})
    wrong = []
    for test in _meant(work_dir, data, step):
        if not _sealed(test):
            continue
        source = _safe(folder(work_dir), test["file"])
        if source is None or digest(source) != test["sha256"]:
            wrong.append(str(test["file"]))
        if mark := _marked(test):
            copy = _safe(code, str(mark.get("target")))
            if copy is None or digest(copy) != test["sha256"]:
                wrong.append(str(mark.get("target")))
    return ", ".join(wrong)


def gate(ctx: Context, work: Work, facts: plans.Facts, run: Callable[[str], gates.Ran],
         step: int | None = None) -> gates.Gate | None:
    """E45, E64: the tests that are switched on, those of the steps done and of the one that goes: each passes, none is
    skipped. None when there are none. It writes nothing. A step names itself and a group fix 0; None: every one."""
    if not (folder(work.dir) / MANIFEST).is_file():
        return None
    data = listed(work.dir)
    targets = [str(test["target"]) for test in _meant(work.dir, data, step) if _sealed(test) and _marked(test)]
    if data and not targets:
        return None
    if wrong := broken(work.dir, step):
        return gates.Gate(ACCEPTANCE, "failed", f"not as it was sealed: {wrong}")
    out = ""
    for target in targets:                              # each by itself: a file without a test hides behind no other
        ran = run(data["run"].replace("{files}", shlex.quote(target)))
        out = ran.out[-gates.OUT:]
        if ran.code is None or gates.absent(ran):
            return gates.Gate(ACCEPTANCE, "broken", ran.why or "a program the tests need isn't in Ubuntu", out)
        got = gates.counts(ran.out)
        if ran.code:
            why = ran.why or f"they ended with exit code {ran.code}"
        elif got is None:
            why = "the output names no number of tests"
        elif got.failed or got.skipped:
            why = f"{got.failed} failed and {got.skipped} skipped, and none may be"
        elif not got.passed:
            why = "no test ran"
        else:
            continue
        return gates.Gate(ACCEPTANCE, "failed", f"{target}: {why}", out)
    return gates.Gate(ACCEPTANCE, "passed", out=out)


def reopen(ctx: Context, work: Work, step: int, why: str) -> None:
    """A builder says a test of the step is wrong: the seal comes off that step's tests alone, and the planner gets one
    run to fix them. Once for a step (WorkError after that: the plan has to change)."""
    path = folder(work.dir) / MANIFEST
    with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
        data = listed(work.dir)
        mine = [test for test in _tests(data) if test["step"] == step]
        name = work_store.briefs_written(work.dir).get(step)
        if not mine or name is None:
            raise work_store.WorkError(f"Step {step:02d} has no acceptance test to check again.")
        rounds = table(data, "rounds")
        if f"{step:02d}" in rounds:
            raise work_store.WorkError(f"The tests of step {step:02d} were checked again once, so the plan has to change.")
        said = " ".join(why.split())[:500]
        for test in mine:
            test.pop("sha256", None)
            test.update(reopened="needs_fix", reason=said)
        data["rounds"] = {**rounds, f"{step:02d}": 1}
        files.write_json(path, data)
        item = work_store.load_item(work.dir) or {}
        key = f"brief-{work_store.brief_first(name):02d}"
        listed_now = table(item, "problems").get(key)
        line = (f"a builder says an acceptance test of step {step:02d} is wrong: {said}. Fix the test, or the brief; if "
                "both are right, change nothing")
        work_store.update_item(ctx, work.app, work.id, {"problems": {
            **table(item, "problems"), key: [*(listed_now if isinstance(listed_now, list) else []), line]}})
    history.commit(ctx, "projects", f"acceptance tests taken back: {work.app} step {step:02d}", [path, work.dir / work_store.ITEM])


def promises_left(ctx: Context, work: Work) -> list[str]:
    """RECIPE 6.4, for the final check: the plan's promises that no test of a ticked step names, without those the user
    judges."""
    done = {s.n for s in work.progress.steps if s.done} if work.progress else set()
    covered = {p for test in _tests(listed(work.dir)) if test["step"] in done for p in test["promises"]}
    return [p.id for p in plans.promises(plan.doc(work.dir / plan.PLAN)[0]) if not p.judged and p.id not in covered]


phases.REGISTRY.register(phases.Phase(
    name="trial", flow="build", job="step", role="trial", cost_key="trial", setup=_setup, prompt=_prompt,
    writable=_files, wrap_up_writable=_files, settle=_settle, tries_key=work_runs.tries_key))
