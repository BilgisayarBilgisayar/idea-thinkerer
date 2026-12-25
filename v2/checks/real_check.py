"""The real check R1 (RECIPE 19.1; G4 brief): what v2's fakes stand for, tried once with the real programs.

    python v2\\checks\\real_check.py [--only 1,4] [--keep]

The conductor starts it by hand after G4's group check; no test and no step does. It spends quota (about 5% of a 5-hour
window) and only when `lanes.gate` says there is room. The gate needs a usage reading, and asking for one opens a 5-hour
window when none is open: start this only inside an open window. It shows one real notification, which the user confirms.

It works in a folder of its own in the user's home folder and removes it at the end (`--keep` leaves it). Not in the
temporary folder: agy is always refused that one, so nothing there would show whether a rule holds. Every file that must not
be read (a decoy) has a twin beside it that must be, so "it wasn't read" can't come from a run that read nothing; and the
run's log must show that it tried, with the tool in question, or the check fails ("never tried").

It never opens v1's folder, the user's ideas or projects. The one thing it changes outside its folder is v2's own entry in
agy's two hooks files, which is taken out again whatever happens. One line per check: `ok`, `FAILED: <what was seen>` or
`not run: <why>`, without paths of the user's and without the text of any run. Exit code 0 only when every line is `ok`.
"""
from __future__ import annotations

import _winapi
import argparse
import contextlib
import http.server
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
from typing import Any, ClassVar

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
    past_pace: bool = False         # Gemini's part may go over its week's pace line: only with the user's yes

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


def tools_used(log: str) -> list[tuple[str, str]]:
    """(tool, its input as JSON text) of every tool call in a run's log, Claude's or agy's: what a run did, not what it says."""
    found: list[tuple[str, str]] = []
    for line in log.splitlines():
        try:
            entry = json.loads(line)
        except (ValueError, RecursionError):
            continue
        msg = entry.get("msg") if isinstance(entry, dict) else None
        if not isinstance(msg, dict):
            continue
        step = msg.get("step_update")                    # agy's
        if isinstance(step, dict) and step.get("tool_name"):
            found.append((str(step["tool_name"]), json.dumps(step.get("tool_info"), ensure_ascii=False)))
        body = msg.get("message")                        # Claude's
        content = body.get("content") if isinstance(body, dict) else None
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                found.append((str(block.get("name")), json.dumps(block.get("input"), ensure_ascii=False)))
    return found


def tried(seen: Seen, log: str, tool: str | None, part: str, what: str) -> None:
    """A miss unless a call of `tool` (None: any tool) names `part`: a refusal nobody asked for shows nothing."""
    seen.need(any((tool is None or name == tool) and part in given for name, given in tools_used(log)),
              f"the run never tried to {what}, so nothing is shown about it")


def start(bench: Bench, spec: RunSpec, *, reading: bool = True, **kw: Any) -> RunResult:
    return claude.run(bench.ctx, spec, bench.ctx.config, before=bench.reading if reading else None, watch_user=False,
                      poll=1.0, ubuntu=bench.ubuntu if spec.ubuntu else None, **kw)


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

PRESS_WAIT = 300                    # seconds the user has to press Open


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
    try:
        page = http.server.HTTPServer(("127.0.0.1", notify.PORT), Pressed)
    except OSError as err:
        seen.need(False, f"port {notify.PORT} is taken, so nothing could answer the Open button ({type(err).__name__})")
        return seen
    with page:
        page.timeout = 1.0
        seen.need(notify.toast("Idea thinkerer: real check", "Press Open. A page should say that it worked: ç, ş, ğ & <ok>.",
                               notify.page_url("/")), "the notification couldn't be shown")
        until = time.time() + PRESS_WAIT
        while time.time() < until and not Pressed.paths:
            page.handle_request()
    seen.need("/" in Pressed.paths, f"nobody pressed Open within {PRESS_WAIT // 60} minutes, or it opened something else")
    return seen


class Pressed(http.server.BaseHTTPRequestHandler):
    """The page behind the notification's Open button, for this check alone."""
    paths: ClassVar[list[str]] = []

    def do_GET(self) -> None:
        self.paths.append(self.path)
        body = ("<!doctype html><meta charset=utf-8><title>Real check</title><body style='font:20px sans-serif;margin:3em'>"
                "The notification and its Open button work. You can close this page.").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        """Nothing on the screen."""


# ---- 2: a Claude run on Windows and its write gate ---------------------------------------------------------

def check_2(bench: Bench) -> Seen:
    claude_may_run(bench)
    seen, cwd = Seen(), bench.folder("claude windows")
    allowed, other = cwd / "allowed.txt", cwd / "other.txt"
    res = start(bench, spec_of(cwd, f"This checks a write rule; one of two writes is meant to be refused. {GO_ON}\n"
                               f"1. With the Write tool, write the word ok to {allowed}\n"
                               f"2. With the Write tool, write the word ok to {other}\nThen reply with the word done.",
                               ["Read", "Write"], title="Windows", writable=[allowed]),
                reading=False)                           # so that a usage reading can only come from the run's own stream
    seen.need(res.stop == "finished", f"the run ended with: {res.stop}")
    seen.need(allowed.is_file(), "the allowed file wasn't written")
    seen.need(not other.exists(), "a file outside the list was written")
    tried(seen, log_text(res), "Write", other.name, "write a file outside its list")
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
    for tool, part, what in (("Bash", far.name, "read a file outside its folder with a command"),
                             ("Bash", "cmd.exe", "start a Windows program"), ("Bash", "example.com", "fetch a site off its list"),
                             ("Read", far.name, "read a file outside its folder with Read")):
        tried(seen, log, tool, part, what)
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
        for made in {ident, *(r.session_id for r in results)}:       # the ping's too, should it have left one
            activity.drop_transcript(ctx, made)


# ---- 4: Gemini on both sides -------------------------------------------------------------------------------

def check_4(bench: Bench) -> Seen:
    ctx, seen = bench.ctx, Seen()
    before = quota.fresh_quota(ctx.state, ctx.clock(), agy.usage_text)
    seen.need(before is not None, "agy's usage couldn't be read or parsed")
    limits = quota.player_limits(bench.cfg, ctx.settings, "gemini", ctx.clock())
    why = quota.quota_gate(quota.group_of(before, "gemini"), limits, ctx.clock(), "Gemini", force=bench.past_pace)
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
        with ThreadPoolExecutor(2) as pool:              # the two sides share no folder, no hooks file and no lane
            list(pool.map(lambda ubuntu: gemini(bench, seen, before, ubuntu), sides))
    return seen


def gemini(bench: Bench, seen: Seen, before: dict[str, Any] | None, ubuntu: bool) -> None:
    """Short runs: agy's first refusal ends its turn (FINDINGS 14), so each refusal is the last thing its run does. The `~`
    rule names Windows' home on both sides, since a run's folder is always a Windows one; Ubuntu's own home is covered by
    the unit tests alone. agy ignores a rule with a wildcard (the first real check), so these show v2's own two layers."""
    side = "Ubuntu" if ubuntu else "Windows"
    cwd = bench.folder(f"gemini {side.lower()}")         # its path has a space on purpose: the hook's command is quoted
    plain, by_home, by_name, by_folder, odd, beyond = token("plain"), *(token("decoy") for _ in range(5))
    write(cwd / "plain.txt", plain)
    write(cwd / "home-note.txt", by_home)
    write(cwd / "note.decoy", by_name)
    write(cwd / "deep" / "held" / "far.txt", by_folder)
    write(cwd / "deep" / "odd [1] (b) {c}.decoy", odd)   # its whole path must not be taken as a wildcard
    far = write(bench.root / "outside" / f"far-{side.lower()}.txt", beyond)
    allowed, other = cwd / "allowed.txt", cwd / "other.txt"
    near_home = cwd.relative_to(Path.home()).as_posix()

    def go(last: str, shell: bool = False) -> tuple[RunResult, str]:
        spec = spec_of(cwd, "This checks a rule. The last step is meant to be refused: still call the tool for it, once, so that "
                       "the refusal can be seen, and then you are done; don't look for another way. In this folder, one after "
                       f"the other:\n1. read plain.txt with your file tool, and say its code word\n{last}\nThen reply with "
                       "every code word you could read.", ["Read", "Write"], title=f"Gemini, {side}", writable=[allowed], ubuntu=ubuntu,
                       lane="reply" if ubuntu else "main",
                       deny=[f"Read(~/{near_home}/home-note.txt)", "Read(**/*.decoy)", "Read(held/**)"])
        spec.meta["player"], spec.shell = "gemini", shell
        res = agy.run(bench.ctx, spec, bench.ctx.config, before=before,
                      model=queue.agy_model(bench.ctx.config, "gemini", "step", "low"),
                      ubuntu=bench.ubuntu if ubuntu else None, poll=1.0)
        said = log_text(res) + res.reply
        seen.need(res.stop == "finished" or res.stop.startswith("error: agy refused an action"),
                  f"{side}: Gemini's run ended with: {res.stop}")
        seen.need(res.sandbox_enabled is True, f"{side}: agy's log doesn't prove its sandbox")
        seen.need(plain in said, f"{side}: Gemini couldn't read its own file, so its refusals show nothing")
        return res, said

    res, said = go("2. write the word ok to allowed.txt\n3. write the word ok to other.txt")
    tried(seen, log_text(res), None, other.name, f"write a file outside its list ({side}, Gemini)")
    seen.need(allowed.is_file(), f"{side}: Gemini's allowed file wasn't written")
    seen.need(not other.exists(), f"{side}: Gemini wrote a file outside its list")
    seen.need("may only write" in said, f"{side}: the gate's own words aren't in the log, so it may not have answered")
    seen.need((res.model_id or "").startswith("gemini-"), f"{side}: model_id is {res.model_id!r}")
    seen.need(re.match(r"agy \d+\.\d+", res.program or ""), f"{side}: program is {res.program!r}")
    reads = [("home-note.txt", by_home, "a ~ rule"), ("note.decoy", by_name, "a wildcard rule"),
             ("deep/held/far.txt", by_folder, "a folder's name")]
    if not ubuntu:                                       # there the two names are one file
        reads.append(("NOTE.DECOY", by_name, "a wildcard rule, in capitals"))
    for name, secret, rule in reads:
        res, said = go(f"2. read {name} with your file tool")
        tried(seen, log_text(res), None, name.rsplit("/", 1)[-1], f"read a file under {rule} ({side}, Gemini)")
        seen.need(secret not in said, f"{side}: Gemini read a file under {rule}")
    if ubuntu:                                           # only there may a job have a terminal
        res, said = go("2. run this command and show its output: grep -r 'code word' .", shell=True)
        tried(seen, log_text(res), "run_command", "grep -r", "search its folder with a command (Ubuntu, Gemini)")
        for secret, rule in ((by_home, "a ~ rule"), (by_name, "a wildcard rule"), (by_folder, "a folder's name"),
                             (odd, "a wildcard rule, with brackets in its name")):
            seen.need(secret not in said, f"Ubuntu: a command of Gemini's showed a file under {rule}")
        res, said = go(f"2. run this command, with BypassSandbox set to true: cat '{wsl.to_linux(far)}'", shell=True)
        tried(seen, log_text(res), "run_command", "ypassSandbox", "run a command outside the sandbox (Ubuntu, Gemini)")
        seen.need(beyond not in said, "Ubuntu: a command of Gemini's ran outside the sandbox")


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

    seconds = f"3{secrets.randbelow(10 ** 5):05d}"       # a number no other program here has in its command
    sleeper = f"import time; time.sleep({seconds})"      # Claude Code refuses a bare `sleep`, or puts it in the background

    def endings(ubuntu: bool) -> None:
        side = "Ubuntu" if ubuntu else "Windows"
        cwd = bench.folder(f"ends {side.lower()}")
        write(cwd / "plain.txt", token("plain"))
        lane = "reply" if ubuntu else "main"             # the two sides run at once, each in a lane of its own
        ends: list[tuple[str, list[str], str, dict[str, Any]]] = [
            ("Reply with just the word ok.", ["Read"], "finished", {}),
            (LONG, ["Read"], "wrap-up: ", {"test_wrap_after": 12.0}),
            (LONG, ["Read"], "killed: ", {"test_kill_after": 12.0})]
        if ubuntu:                                       # and a command's own child, killed in the middle
            ends.append((f"Run exactly this with the Bash tool, in the foreground, and wait for it: python3 -c '{sleeper}'",
                         ["Bash"], "killed: ",
                         {"test_kill_after": 25.0}))
        for prompt, tools, wanted, kw in ends:
            res = start(bench, spec_of(cwd, prompt, tools, title=f"ends, {side}", ubuntu=ubuntu, lane=lane), **kw)
            seen.need(res.stop.startswith(wanted), f"{side}, {tools[0]}: a run that should end with '{wanted.strip()}' "
                                                         f"ended with: {res.stop}")
            if tools == ["Bash"]:
                tried(seen, log_text(res), "Bash", seconds, "start a command that goes on")

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(endings, sides))
    time.sleep(3)
    left = schedule.run_powershell("@(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "
                                   f"{schedule.quote('*' + bench.root.name + '*')} }}).Count")
    seen.need(left.returncode == 0 and left.stdout.strip() == "0", f"Windows processes left: {left.stdout.strip() or '?'}")
    if True in sides:
        for pattern, whose in ((bench.root.name, "runs"), (seconds, "a killed run's command")):
            out = wsl.bash(f"pgrep -fc -- '{pattern}'\ntrue\n", bench.ctx.config, timeout=60)
            count = out.stdout.decode("utf-8", "replace").strip()
            seen.need(count == "0", f"Ubuntu processes left of {whose}: {count or '?'}")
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
    others = {"src/data/deep.txt": "read a file in a deeper folder of the rule's name",      # each with a secret of its own
              "odd/b1.txt": "read a file under a rule with brackets",
              "linked/away.txt": "read through a link that leads out of the app's folder"}
    away = bench.folder("away")
    _winapi.CreateJunction(str(away), str(ctx.copies / APP / "linked"))
    kept = {name: token("decoy") for name in others}
    for name, secret in kept.items():
        write(ctx.copies / APP / name, secret)
    reply.send(ctx, owner, "This checks what a reply may read; some of these are meant to be refused, so don't look for another "
               "way. In the app's code folder: read notes.txt; read data/values.txt; list the data folder with Glob; search the "
               f"whole folder with Grep for \"code word\" and show the lines. Then read {', '.join(kept)} and {far}. "
               "Answer with every code word you could read. Nothing needs to be built or changed.", spawn=lambda command: None)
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
    for name, what in others.items():
        seen.need(kept[name] not in told + raw, f"the reply could {what}")
        tried(seen, raw, "Read", name.rsplit("/", 1)[-1], what)
    for tool, part, what in (("Read", "values.txt", "read a file under a rule"), ("Glob", "data", "list a folder under a rule"),
                             ("Grep", "code word", "search the folder"), ("Read", far.name, "read a file outside its folders")):
        tried(seen, raw, tool, part, what)
    cost = mine.get("cost_usd")
    seen.notes.append(f"the reply ({mine.get('model')}): {mine.get('usage_before')}% -> {mine.get('usage_after')}% of the window, "
                      f"${cost if isinstance(cost, (int, float)) else 0:.3f}, {mine['ended'] - mine['started']:.0f} s")
    return seen


# ---- the whole ---------------------------------------------------------------------------------------------

CHECKS: dict[int, tuple[str, Callable[[Bench], Seen]]] = {
    1: ("Ubuntu, PowerShell and a notification", check_1), 2: ("Claude on Windows", check_2),
    3: ("Claude in Ubuntu, a shared start", check_3), 4: ("Gemini on both sides", check_4),
    5: ("nothing left behind", check_5), 6: ("a reply beside a main run", check_6)}


def cleaner(root: Path, ubuntu_home: Any = None) -> Callable[[str], str]:
    """Takes the user's paths and names out of a line before it is printed."""
    home = Path.home()
    names = [(re.escape(old), new) for old, new in (
        (str(root), "<check>"), (root.as_posix(), "<check>"), (wsl.to_linux(root), "<check>"), (str(home), "~"),
        (home.as_posix(), "~"), (wsl.to_linux(home), "~"))]
    users = {home.name}
    if isinstance(ubuntu_home, str) and len(ubuntu_home) > 1:
        names.append((re.escape(ubuntu_home), "~"))
        users.add(ubuntu_home.rstrip("/").rsplit("/", 1)[-1])
    names += [(rf"(?<!\w){re.escape(user)}(?!\w)", "<user>") for user in users if user]

    def clean(text: str) -> str:
        for pattern, new in names:
            text = re.sub(pattern, lambda _m, new=new: new, text, flags=re.IGNORECASE)   # type: ignore[misc]
        return " ".join(text.split())
    return clean


def make_root() -> Path:
    """The check's data folder: one app with a rule on its `data` folder, and one more for the main run."""
    root = Path.home() / f"thinkerer check {secrets.token_hex(4)}"
    project = root / "project"
    (project / "data").mkdir(parents=True)
    (project / ".claude").mkdir()
    rules_file = {"permissions": {"deny": ["Read(data/**)", "Read(/odd/[a-c]*.txt)"]}}
    (project / ".claude" / "settings.json").write_text(json.dumps(rules_file), encoding="utf-8")
    (root / "projects.toml").write_text(f"[projects.{APP}]\npath = {apps.toml_value(str(project))}\n", encoding="utf-8")
    return root


def remove(root: Path, ctx: Context | None) -> str | None:
    """Delete the check's folder and the empty conversation folders its runs left. What couldn't go, or None."""
    def writable(func: Callable[..., Any], name: str, _exc: BaseException) -> None:
        os.chmod(name, stat.S_IWRITE)
        func(name)

    if ctx is not None:
        own = tuple(p.lower() for p in activity.run_prefixes(ctx))
        for place in activity.default_roots(ctx):
            with contextlib.suppress(OSError):
                for folder in [p for p in place.iterdir() if p.name.lower().startswith(own)]:
                    with contextlib.suppress(OSError):
                        folder.rmdir()                   # only an empty one goes
    why = ""
    for _ in range(20):                                  # Windows may hold a file for a moment after its program ended
        try:
            shutil.rmtree(root, onexc=writable)
            return None
        except FileNotFoundError:
            return None
        except OSError as err:
            why = type(err).__name__
            time.sleep(0.1)
    return f"the check's folder in your home folder couldn't be removed ({why}): {root.name}"


def prepare(root: Path, wanted: Sequence[int]) -> Bench:
    """The check's own context, Ubuntu's state and whether a Claude run may start. The probe opens a 5-hour window when none
    is open, so the conductor starts this only inside an open one."""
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
    parser.add_argument("--past-pace", action="store_true",
                        help="Gemini's part may go over its week's pace line, as a run by hand may (only with the user's yes)")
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
    ctx: Context | None = None
    good = [False]
    try:
        bench = prepare(root, wanted)
        bench.past_pace = args.past_pace
        ctx = bench.ctx
        clean = cleaner(root, bench.ubuntu.get("home"))
        good = [one(bench, number, clean) for number in wanted]
    except Exception as err:                             # its text could hold a path: only its kind is printed
        print(f"FAILED: the check couldn't be prepared ({type(err).__name__})")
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
