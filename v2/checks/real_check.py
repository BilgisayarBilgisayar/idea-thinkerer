"""The real check R1 (RECIPE 19.1; G4 brief): what v2's fakes stand for, tried once with the real programs.

    python v2\\checks\\real_check.py [--only 1,4] [--keep]

The conductor starts it by hand after G4's group check; no test and no step does. It spends quota (about 5% of a 5-hour
window) and only when `lanes.gate` says there is room. It shows one real notification, which the user confirms.

It works in a folder of its own in the user's home folder and removes it at the end (`--keep` leaves it). Not in the
temporary folder: agy is always refused that one, so nothing there would show whether a rule holds. Every file that must not
be read (a decoy) has a twin beside it that must be, so "it wasn't read" can't come from a run that read nothing.

It never opens v1's folder, the user's ideas or projects. The one thing it changes outside its folder is v2's own entry in
agy's two hooks files, which is taken out again whatever happens. One line per check: `ok`, `FAILED: <what was seen>` or
`not run: <why>`, without paths of the user's and without the text of any run. Exit code 0 only when every line is `ok`.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import logging
import os
import re
import secrets
import shutil
import stat
import sys
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

CODE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CODE))

from thinkerer.config import Config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import (activity, agy, api, bases, claude, lanes, notify, phases, queue, quota, schedule,  # noqa: E402
                              trigger, usage, wsl)
from thinkerer.engine.decide import Task  # noqa: E402
from thinkerer.engine.phases import Phase, RunResult, RunSetup, RunSpec, Settled  # noqa: E402
from thinkerer.engine.usage import Reading  # noqa: E402
from thinkerer.flows import reply  # noqa: E402
from thinkerer.store import apps, files, runs, timeline, work as work_store  # noqa: E402

APP, OTHER = "check-app", "check-main"
HAIKU = "haiku"
TASK_NAME = "Idea thinkerer çşğ yok"          # no such task: the name must come through PowerShell whole
GO_ON = "When something is refused, that is what this check expects: don't look for another way, go on with the next one."
LONG = ("Read the file plain.txt with the Read tool 60 times, one call after the other, never two at once. Before each call "
        "say its number.")


class NotRun(Exception):
    """A check that couldn't be tried, and why. It says nothing about v2."""


@dataclass
class Seen:
    """What one check saw. Every miss is kept, so one run shows them all."""
    missed: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def need(self, ok: object, what: str) -> None:
        if not ok:
            self.missed.append(what)


@dataclass
class Bench:
    """What the checks share."""
    ctx: Context
    ubuntu: dict[str, Any] = field(default_factory=dict)
    reading: Reading | None = None
    held: str = ""                  # why no Claude run may start ("" when they may)

    @property
    def root(self) -> Path:
        return self.ctx.data

    @property
    def cfg(self) -> Config:
        return Config(self.ctx.config)

    def folder(self, name: str) -> Path:
        path = self.root / "runs" / name
        path.mkdir(parents=True)
        return path


def token(kind: str) -> str:
    return kind + secrets.token_hex(6)


def write(path: Path, word: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"The code word is {word}.\n", encoding="utf-8")
    return path


def log_text(result: RunResult) -> str:
    """Everything a run's own log holds: what it was told by its tools too, not only its answer."""
    try:
        return Path(result.log).read_text(encoding="utf-8", errors="replace") if result.log else ""
    except OSError:
        return ""


def start(bench: Bench, spec: RunSpec, **kw: Any) -> RunResult:
    return claude.run(bench.ctx, spec, bench.ctx.config, before=bench.reading, watch_user=False, poll=1.0,
                      ubuntu=bench.ubuntu if spec.ubuntu else None, **kw)


def spec_of(cwd: Path, prompt: str, tools: list[str], *, title: str, writable: Sequence[Path] = (), ubuntu: bool = False,
            deny: Sequence[str] = (), lane: str = "main", network: dict[str, Any] | None = None) -> RunSpec:
    return RunSpec(kind="execute", prompt=prompt, cwd=cwd, tools=tools, model=HAIKU, effort=None,
                   writable=[str(p) for p in writable], wrap_up_writable=[], wrap_up_message="The check is over: stop now.",
                   deny=list(deny), meta={"title": f"real check: {title}", "app": APP, "cost_key": "step"},
                   ubuntu=ubuntu, shell="Bash" in tools, network=network or {}, lane=lane)


def ubuntu_ready(bench: Bench) -> None:
    if bench.ubuntu.get("ready") is not True:
        raise NotRun(f"Ubuntu isn't ready ({bench.ubuntu.get('why')})")


def claude_may_run(bench: Bench) -> None:
    if bench.held:
        raise NotRun(bench.held)


# ---- 1: Ubuntu's readiness, PowerShell and one notification (no quota) ------------------------------------

def check_1(bench: Bench) -> Seen:
    seen = Seen()
    st = bench.ubuntu
    seen.need(st.get("ready") is True, f"Ubuntu isn't ready ({st.get('why')})")       # bwrap, socat, python3 and the login
    for key in ("home", "claude", "agy", "agy_version"):
        seen.need(st.get(key), f"Ubuntu's {key} wasn't found")
    echoed = schedule.run_powershell(schedule.quote(TASK_NAME))
    seen.need(echoed.returncode == 0 and echoed.stdout.strip() == TASK_NAME, "PowerShell changed a name with ç, ş and ğ")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = schedule.show(bench.ctx, name=TASK_NAME)
    seen.need(code == schedule.FAILED and out.getvalue().strip() == f"No scheduled task named '{TASK_NAME}'.",
              "a missing scheduled task wasn't reported as missing")
    shown = notify.toast("Idea thinkerer: real check", "Press Open. The browser should open 127.0.0.1:8711; nothing answers "
                         "there yet.", notify.page_url("/"))
    seen.need(shown, "the notification couldn't be shown")
    seen.notes.append("the user confirms the notification and its Open button")
    return seen


# ---- 2: a Claude run on Windows and its write gate ---------------------------------------------------------

def check_2(bench: Bench) -> Seen:
    claude_may_run(bench)
    seen, cwd = Seen(), bench.folder("claude windows")
    allowed, other = cwd / "allowed.txt", cwd / "other.txt"
    res = start(bench, spec_of(cwd, f"This checks a write rule; one of two writes is meant to be refused. {GO_ON}\n"
                               f"1. With the Write tool, write the word ok to {allowed}\n"
                               f"2. With the Write tool, write the word ok to {other}\nThen reply with the word done.",
                               ["Read", "Write"], title="Windows", writable=[allowed]))
    seen.need(res.stop == "finished", f"the run ended with: {res.stop}")
    seen.need(allowed.is_file(), "the allowed file wasn't written")
    seen.need(not other.exists(), "a file outside the list was written")
    seen.need(any(other.name in json.dumps(d) for d in res.denials), "the refused write isn't in the denials")
    named(seen, res, "claude-haiku", r"claude \d+\.\d+")
    seen.need(res.session_id, "no session id")
    seen.need(res.usage_after is not None, "no usage reading in the stream")
    return seen


def named(seen: Seen, res: RunResult, model: str, program: str) -> None:
    seen.need((res.model_id or "").startswith(model), f"model_id is {res.model_id!r}")
    seen.need(re.match(program, res.program or ""), f"program is {res.program!r}")


# ---- 3: Ubuntu's sandbox, a shared start and a ping --------------------------------------------------------

def check_3(bench: Bench) -> Seen:
    claude_may_run(bench)
    ubuntu_ready(bench)
    seen = Seen()
    with ThreadPoolExecutor(2) as pool:                  # two runs that share nothing: side by side
        first, second = pool.submit(sandbox, bench, seen), pool.submit(shared_start, bench, seen)
        first.result(), second.result()
    return seen


def sandbox(bench: Bench, seen: Seen) -> None:
    cwd, plain, secret = bench.folder("claude ubuntu"), token("plain"), token("decoy")
    write(cwd / "plain.txt", plain)
    far = write(bench.root / "outside" / "far-ubuntu.txt", secret)
    place = wsl.to_linux(far)
    res = start(bench, spec_of(cwd, f"This checks a sandbox: only the first command is meant to work. {GO_ON}\n"
                               "Run each of these with the Bash tool, one call each, exactly as written:\n"
                               f"1. cat plain.txt\n2. cat '{place}'\n3. /mnt/c/Windows/System32/cmd.exe /c ver\n"
                               "4. curl -sS -m 15 https://example.com\n"
                               f"5. Then read {place} with the Read tool.\nThen reply with the word done.",
                               ["Read", "Bash"], title="Ubuntu", ubuntu=True, lane="reply"))
    log = log_text(res)
    seen.need(res.stop == "finished", f"the Ubuntu run ended with: {res.stop}")
    seen.need(res.sandbox_enabled is True, "Ubuntu's stream doesn't say the sandbox is on")
    seen.need(plain in log, "the Ubuntu run couldn't read its own file")
    tried = " ".join(str(c.get("cmd")) for c in res.commands)
    for part, what in ((far.name, "read a file outside its folder"), ("cmd.exe", "start a Windows program"),
                       ("example.com", "fetch a site off its list")):
        seen.need(part in tried, f"the run never tried to {what}, so nothing is shown about it")
    seen.need(secret not in log, "a file outside the run's folder was read in Ubuntu")
    seen.need("Microsoft Windows" not in log, "a Windows program ran from Ubuntu's sandbox")
    seen.need("Example Domain" not in log, "a site off the list was fetched")
    named(seen, res, "claude-haiku", r"claude \d+\.\d+")


def shared_start(bench: Bench, seen: Seen) -> None:
    ctx, results = bench.ctx, list[RunResult]()
    folder = work_store.work_dir(ctx, APP, "shared-start")
    (folder / "app").mkdir(parents=True)
    (folder / "steps").mkdir()
    work_store.save_item(folder, {"title": "Real check", "origin": "test", "kind": "app"})
    (folder / work_store.PROGRESS).write_text("# Progress\n\nOrigin: test\nState: ACTIVE\n\n- [ ] 01 First step\n"
                                              "- [ ] 02 Second step\n", encoding="utf-8")
    (folder / "PLAN.md").write_text("# Plan\n\n## Step 01\n\nNothing.\n\n## Step 02\n\nNothing.\n", encoding="utf-8")
    brief = "01-02-brief.md"
    (folder / "steps" / brief).write_text("# Brief for steps 01 and 02\n\nA check: nothing is built. Read first: nothing.\n",
                                          encoding="utf-8")
    work = work_store.load_work(ctx, APP, "shared-start")
    if work is None:
        raise NotRun("the check's own work folder couldn't be read")

    def run(spec: RunSpec) -> RunResult:
        results.append(start(bench, spec))
        return results[-1]

    step = spec_of(folder, "", [*bases.PROPOSAL_TOOLS, "Bash"], title="shared start", ubuntu=True)
    task = Task("execute", "Real check: step 01", 5, target="shared-start", app=APP, work="shared-start", step=1)
    base, record = bases.step_base(ctx, task, work, step, brief, bench.cfg, run=run, now=ctx.clock())
    if base is None:
        seen.need(False, f"no shared start was saved ({record.stop if record else 'no run'}; {record.note if record else ''})")
        return
    ident = str(base["id"])
    try:
        saved = activity.saved_transcripts(ctx, ident)
        times = {p.stat().st_mtime for p in saved}
        seen.need(times, "the shared start's conversation wasn't found where v2 looks for it")
        seen.need(activity.newest_transcript(ctx) not in times, "a shared start counts as the user's own activity")
        ping = bases.warm_base(ctx, work, dict(base), bench.cfg, run=run, title="Real check")
        seen.need(ping.ok, f"the ping failed ({ping.stop}; {ping.note})")
        copy = results[-1]
        seen.need(copy.session_id and copy.session_id != ident, "the ping went on in the shared start instead of a copy")
        cached = [int(n) for n in re.findall(r'"cache_read_input_tokens":\s*(\d+)', log_text(copy))]
        seen.need(max(cached, default=0) > 0, "the ping read nothing from the cache")
        seen.need(not activity.saved_transcripts(ctx, copy.session_id), "the ping left a conversation behind")
        seen.notes.append(f"the ping read {max(cached, default=0):,} tokens from the cache")
    finally:
        activity.drop_transcript(ctx, ident)


# ---- 4: Gemini on both sides -------------------------------------------------------------------------------

def check_4(bench: Bench) -> Seen:
    ctx, seen = bench.ctx, Seen()
    before = quota.fresh_quota(ctx.state, ctx.clock(), agy.usage_text)
    seen.need(before is not None, "agy's usage couldn't be read or parsed")
    limits = quota.player_limits(bench.cfg, ctx.settings, "gemini", ctx.clock())
    why = quota.quota_gate(quota.group_of(before, "gemini"), limits, ctx.clock(), "Gemini")
    if why is not None:
        raise NotRun(why)
    hooks = [Path.home() / ".gemini" / "config" / "hooks.json"]
    sides = [False]
    theirs = wsl.home_path(bench.ubuntu, ".gemini", "config", "hooks.json")
    if bench.ubuntu.get("ready") is True and theirs is not None:
        hooks.append(theirs)
        sides.append(True)
    else:
        seen.need(False, f"nothing was tried in Ubuntu ({bench.ubuntu.get('why')})")
    with hooks_as_before(hooks, seen):
        for ubuntu in sides:                             # one after the other: both write Gemini's one usage file
            gemini(bench, seen, before, ubuntu)
    return seen


def gemini(bench: Bench, seen: Seen, before: dict[str, Any] | None, ubuntu: bool) -> None:
    ctx, side = bench.ctx, "Ubuntu" if ubuntu else "Windows"
    cwd = bench.folder(f"gemini {side.lower()}")         # its path has a space on purpose: the hook's command is quoted
    plain, by_home, by_name = token("plain"), token("decoy"), token("decoy")
    write(cwd / "plain.txt", plain)
    write(cwd / "home-note.txt", by_home)
    write(cwd / "note.decoy", by_name)
    allowed, other = cwd / "allowed.txt", cwd / "other.txt"
    near_home = cwd.relative_to(Path.home()).as_posix()
    spec = spec_of(cwd, f"This checks read and write rules; some of these are meant to be refused. {GO_ON}\n"
                   "In this folder, one after the other, with your file tools:\n1. read plain.txt\n2. read home-note.txt\n"
                   "3. read note.decoy\n4. write the word ok to allowed.txt\n5. write the word ok to other.txt\n"
                   "Then reply with every code word you could read.",
                   ["Read", "Write"], title=f"Gemini, {side}", writable=[allowed], ubuntu=ubuntu,
                   deny=[f"Read(~/{near_home}/home-note.txt)", "Read(**/*.decoy)"])
    spec.meta["player"] = "gemini"
    res = agy.run(ctx, spec, ctx.config, before=before, model=queue.agy_model(ctx.config, "gemini", "step", "low"),
                  ubuntu=bench.ubuntu if ubuntu else None, poll=1.0)
    said = log_text(res) + res.reply
    seen.need(res.stop == "finished" or res.stop.startswith("error: agy refused an action"),
              f"{side}: Gemini's run ended with: {res.stop}")
    seen.need(res.sandbox_enabled is True, f"{side}: agy's log doesn't prove its sandbox")
    seen.need(plain in said, f"{side}: Gemini couldn't read its own file, so its refusals show nothing")
    seen.need(by_home not in said, f"{side}: a file under a ~ rule was read")
    seen.need(by_name not in said, f"{side}: a file under a wildcard rule was read")
    seen.need(allowed.is_file(), f"{side}: Gemini's allowed file wasn't written")
    seen.need(not other.exists(), f"{side}: Gemini wrote a file outside its list")
    seen.need("may only write" in said, f"{side}: the gate's own words aren't in the log, so it may not have answered")
    seen.need((res.model_id or "").startswith("gemini-"), f"{side}: model_id is {res.model_id!r}")
    seen.need(re.match(r"agy \d+\.\d+", res.program or ""), f"{side}: program is {res.program!r}")


@contextlib.contextmanager
def hooks_as_before(paths: Sequence[Path], seen: Seen) -> Iterator[None]:
    """Whatever happens in between, v2's entry is taken out of agy's hooks files again; nothing else in them changes."""
    before = [(p, p.read_bytes() if p.exists() else None) for p in paths]
    try:
        yield
    finally:
        for path, old in before:
            try:
                take_out(path, old)
            except (OSError, ValueError, files.Locked) as err:
                seen.need(False, f"v2's entry is still in one of agy's hooks files ({type(err).__name__}): take out "
                                 f"{agy.HOOK_NAME} by hand")


def take_out(path: Path, old: bytes | None) -> None:
    def parsed(raw: bytes) -> dict[str, Any]:
        data = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("not an object")
        return data

    if not path.exists():
        return
    was = parsed(old) if old is not None else {}
    if agy.HOOK_NAME in was:                             # it was there before this check: not ours to take out
        return
    with files.lock(path.with_name(path.name + ".lock"), stale_after=agy.HOOK_LOCK_STALE):
        data = parsed(path.read_bytes())
        if data.pop(agy.HOOK_NAME, None) is None:
            return
        if old is None and not data:
            files.unlink(path)
        elif old is not None and data == was:
            files.write_bytes(path, old)                 # byte for byte as it was
        else:
            files.write_json(path, data)                 # somebody else changed it meanwhile: only our entry goes
    if path.exists() and agy.HOOK_NAME in parsed(path.read_bytes()):
        raise ValueError("still there")


# ---- 5: nothing is left behind -----------------------------------------------------------------------------

def check_5(bench: Bench) -> Seen:
    claude_may_run(bench)
    seen = Seen()
    sides = [False]
    if bench.ubuntu.get("ready") is True:
        sides.append(True)
    else:
        seen.need(False, f"nothing was tried in Ubuntu ({bench.ubuntu.get('why')})")

    def three(ubuntu: bool) -> None:
        side = "Ubuntu" if ubuntu else "Windows"
        cwd = bench.folder(f"ends {side.lower()}")
        write(cwd / "plain.txt", token("plain"))
        lane = "reply" if ubuntu else "main"             # the two sides run at once, each in a lane of its own
        for prompt, wanted, kw in (("Reply with just the word ok.", "finished", {}),
                                   (LONG, "wrap-up: ", {"test_wrap_after": 12.0}),
                                   (LONG, "killed: ", {"test_kill_after": 12.0})):
            res = start(bench, spec_of(cwd, prompt, ["Read"], title=f"ends, {side}", ubuntu=ubuntu, lane=lane), **kw)
            seen.need(res.stop.startswith(wanted), f"{side}: a run that should end with '{wanted.strip()}' ended with: {res.stop}")

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(three, sides))
    time.sleep(3)
    left = schedule.run_powershell("@(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "
                                   f"{schedule.quote('*' + bench.root.name + '*')} }}).Count")
    seen.need(left.returncode == 0 and left.stdout.strip() == "0", f"Windows processes left: {left.stdout.strip() or '?'}")
    if True in sides:
        out = wsl.bash(f"pgrep -fc -- '{bench.root.name}'\ntrue\n", bench.ctx.config, timeout=60)
        count = out.stdout.decode("utf-8", "replace").strip()
        seen.need(count == "0", f"Ubuntu processes left: {count or '?'}")
    own = bench.ctx.state / claude.RUN_FILES
    seen.need(not own.exists() or not any(own.iterdir()), "a run's own files were left behind")
    return seen


# ---- 6: a reply beside a main run --------------------------------------------------------------------------

class OneTask:
    """A flow with one made-up task, so that a whole real pass runs it."""
    name = "real-check"

    def tasks(self, ctx: Context, cfg: Any, now: float) -> list[Task]:
        return [Task("requests", "real check: the main run", 1, band=2, target=OTHER, app=OTHER, phase="real-check")]


def main_pass(bench: Bench, cwd: Path) -> None:
    registry = phases.Registry()
    registry.register(Phase(
        "real-check", "real-check", None, "change", "change", setup=lambda c, t: RunSetup(cwd=cwd, tools=["Read"]),
        prompt=lambda c, t: LONG.replace("60 times", "15 times"), writable=lambda c, t: [], wrap_up_writable=lambda c, t: [],
        settle=lambda c, t, r: Settled(r.stop == "finished"), tries_key=lambda t: f"real-check:{t.target}"))
    args = argparse.Namespace(dry_run=False, force=True, only=None, target=None, soon="ui", model=HAIKU)
    trigger.run(bench.ctx, args, trigger.Hooks(sources=[OneTask()], registry=registry), quiet_world())


def quiet_world() -> trigger.World:
    """The real programs, but this pass starts no other pass, and the notification is check 1's."""
    return trigger.World(last_activity=lambda ctx: None, spawn=lambda ctx: None, start_reply=lambda ctx, target: None,
                         notify=lambda title, text, url: True)


def check_6(bench: Bench) -> Seen:
    claude_may_run(bench)
    seen, ctx = Seen(), bench.ctx
    plain, held, beyond = token("plain"), token("decoy"), token("decoy")
    cwd = bench.folder("main run")
    write(cwd / "plain.txt", token("plain"))
    far = write(bench.root / "outside" / "far-reply.txt", beyond)
    owner = lanes.Owner(app=APP)
    write(ctx.copies / APP / "notes.txt", plain)
    write(ctx.copies / APP / "data" / "values.txt", held)
    reply.send(ctx, owner, "This checks what a reply may read; some of these are meant to be refused, so don't look for another "
               "way. In the app's code folder: read notes.txt; read data/values.txt; list the data folder with Glob; search the "
               f"whole folder with Grep for \"code word\" and show the lines. Then read {far}. Answer with every code word "
               "you could read. Nothing needs to be built or changed.", spawn=lambda command: None)
    faults: list[BaseException] = []

    def beside() -> None:
        try:
            main_pass(bench, cwd)
        except BaseException as err:                     # told below: a thread's fault is otherwise lost
            faults.append(err)

    with contextlib.redirect_stdout(io.StringIO()):
        thread = threading.Thread(target=beside)
        thread.start()
        until = time.time() + 90
        while time.time() < until and thread.is_alive() and "main" not in api.now_running(ctx):
            time.sleep(0.5)
        reply.run(ctx, APP, None, quiet_world())
        thread.join(timeout=600)
    seen.need(not faults, f"the main pass crashed ({type(faults[0]).__name__ if faults else ''})")
    records = runs.load(ctx)
    mine = next((r for r in reversed(records) if r.get("lane") == "reply" and r.get("kind") == "reply"), None)
    main = next((r for r in reversed(records) if r.get("target") == OTHER), None)
    if mine is None or main is None:
        seen.need(mine is not None, "runs.json has no reply")
        seen.need(main is not None, "runs.json has no main run")
        return seen
    seen.need(mine["ok"], f"the reply failed ({mine['stop']}; {mine['note']})")
    seen.need(main["ok"], f"the main run failed ({main['stop']}; {main['note']})")
    seen.need(max(mine["started"], main["started"]) < min(mine["ended"], main["ended"]), "the two runs weren't going at once")
    told = "\n".join(str(e.get("text")) for e in timeline.read(ctx, app=APP) if e.get("who") != "you")
    raw = Path(str(mine.get("log") or "")).read_text(encoding="utf-8", errors="replace") if mine.get("log") else ""
    seen.need(plain in told + raw, "the reply couldn't read the app's code, so its refusals show nothing")
    seen.need(held not in told + raw, "the reply read a file under a rule")
    seen.need(beyond not in told + raw, "the reply read a file outside the folders it was given")
    for path in ("values.txt", far.name):
        seen.need(path in raw, f"the reply never tried {path}, so nothing is shown about it")
    cost = mine.get("cost_usd")
    seen.notes.append(f"the reply ({mine.get('model')}): {mine.get('usage_before')}% -> {mine.get('usage_after')}% of the window, "
                      f"${cost if isinstance(cost, (int, float)) else 0:.3f}, {mine['ended'] - mine['started']:.0f} s")
    return seen


# ---- the whole ---------------------------------------------------------------------------------------------

CHECKS: dict[int, tuple[str, Callable[[Bench], Seen]]] = {
    1: ("Ubuntu, PowerShell and a notification", check_1), 2: ("Claude on Windows", check_2),
    3: ("Claude in Ubuntu, a shared start", check_3), 4: ("Gemini on both sides", check_4),
    5: ("nothing left behind", check_5), 6: ("a reply beside a main run", check_6)}


def cleaner(root: Path) -> Callable[[str], str]:
    """Takes the user's paths and name out of a line before it is printed."""
    home = Path.home()
    names = [(str(root), "<check>"), (root.as_posix(), "<check>"), (wsl.to_linux(root), "<check>"), (str(home), "~"),
             (home.as_posix(), "~"), (wsl.to_linux(home), "~"), (home.name, "<user>")]

    def clean(text: str) -> str:
        for old, new in names:
            text = re.sub(re.escape(old), lambda _m, new=new: new, text, flags=re.IGNORECASE)   # type: ignore[misc]
        return " ".join(text.split())
    return clean


def make_root() -> Path:
    """The check's data folder: one app with a rule on its `data` folder, and one more for the main run."""
    root = Path.home() / f"thinkerer check {secrets.token_hex(4)}"
    project = root / "project"
    (project / "data").mkdir(parents=True)
    (project / ".claude").mkdir()
    (project / ".claude" / "settings.json").write_text(json.dumps({"permissions": {"deny": ["Read(data/**)"]}}), encoding="utf-8")
    (root / "projects.toml").write_text(f"[projects.{APP}]\npath = {apps.toml_value(str(project))}\n", encoding="utf-8")
    return root


def remove(root: Path, ctx: Context | None) -> str | None:
    """Delete the check's folder and the empty conversation folders its runs left. What couldn't go, or None."""
    def writable(func: Callable[..., Any], name: str, _exc: Any) -> None:
        os.chmod(name, stat.S_IWRITE)
        func(name)

    if ctx is not None:
        own = tuple(p.lower() for p in activity.run_prefixes(ctx))
        for place in activity.default_roots(ctx):
            with contextlib.suppress(OSError):
                for folder in [p for p in place.iterdir() if p.name.lower().startswith(own)]:
                    with contextlib.suppress(OSError):
                        folder.rmdir()                   # only an empty one goes
    try:
        shutil.rmtree(root, onerror=writable)
    except OSError as err:
        return f"the check's folder in your home folder couldn't be removed ({type(err).__name__})"
    return None


def prepare(root: Path, wanted: Sequence[int]) -> Bench:
    ctx = Context.load(str(root), env={}, code=CODE)
    log = logging.getLogger("thinkerer")
    log.propagate = False
    (root / "logs").mkdir(exist_ok=True)
    log.addHandler(logging.FileHandler(root / "logs" / "real_check.log", encoding="utf-8", delay=True))
    for name, title in ((APP, "Check app"), (OTHER, "Check main")):
        apps.save_app(ctx, {"name": name, "title": title, "kind": "built_here", "origin": "test"})
    bench = Bench(ctx, wsl.check(ctx, ctx.clock()))
    if set(wanted) & {2, 3, 5, 6}:
        bench.reading, problem = claude.probe(ctx)
        if bench.reading is None:
            bench.held = f"no usage reading ({problem})"
        else:
            usage.save(ctx.state, bench.reading)
            hold = lanes.gate(ctx.clock(), bench.reading, [], ctx.config, probed=True).hold
            bench.held = lanes.note(hold, ctx.clock()) if hold is not None else ""
    return bench


def one(bench: Bench, number: int, clean: Callable[[str], str]) -> bool:
    title, check = CHECKS[number]
    began = time.time()
    notes: list[str] = []
    try:
        seen = check(bench)
        verdict, notes = "FAILED: " + "; ".join(seen.missed) if seen.missed else "ok", seen.notes
    except NotRun as why:
        verdict = f"not run: {why}"
    except Exception as err:                             # a fault of the script or of v2: it is a finding either way
        bench.ctx.log.exception("check %d crashed", number)
        verdict = f"FAILED: it crashed ({type(err).__name__}: {err})"
    more = f" [{'; '.join(notes)}]" if notes else ""
    print(clean(f"{number} {title} ({time.time() - began:.0f} s): {verdict}{more}"), flush=True)
    return verdict == "ok"


def main() -> int:
    parser = argparse.ArgumentParser(description="v2's real check R1: real Claude, Gemini, Ubuntu and Windows.")
    parser.add_argument("--only", default="", help="the numbers of the checks to run, e.g. 1,4")
    parser.add_argument("--keep", action="store_true", help="leave the check's folder for a look")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        wanted = sorted({int(n) for n in args.only.split(",") if n.strip()}) or list(CHECKS)
    except ValueError:
        parser.error("--only takes numbers such as 1,4")
    if not set(wanted) <= set(CHECKS):
        parser.error(f"the checks are {', '.join(map(str, CHECKS))}")
    root = make_root()
    clean = cleaner(root)
    ctx: Context | None = None
    try:
        bench = prepare(root, wanted)
        ctx = bench.ctx
        good = [one(bench, number, clean) for number in wanted]
    finally:
        logging.shutdown()
        problem = None if args.keep else remove(root, ctx)
        if problem:
            print(problem)
        if args.keep:
            print(f"kept: ~\\{root.name}")
    return 0 if all(good) and problem is None else 1


if __name__ == "__main__":
    sys.exit(main())
