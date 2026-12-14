"""Start one headless Claude run and watch it (SPEC.md sections 4.4 and 6), and probes."""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import wsl
from common import LAB, LOGS, NOWIN, ROOT, RUNNER, STATE, child_env, find_claude, minutes, python_exe, write_json
from usage import Reading, merge, parse_event, save_reading

GATE_FILE = STATE / "gate.json"
PAUSE = ROOT / "PAUSE"                  # written by the UI's pause button; a running step wraps up at once
SETTINGS_FILE = STATE / "run-settings.json"
CURRENT = STATE / "current_run.json"    # the run in progress and its log, for the web UI; removed at the end
HEARTBEAT = STATE / "heartbeat"
# Flags confirmed in Phase 0 (checks\FINDINGS.md): no user/project settings or skills, file tools
# confined to the working folder, no connectors, anything not allowed is denied, no /resume clutter.
BASE_FLAGS = ["--output-format", "stream-json", "--verbose", "--restricted", "--strict-mcp-config",
              "--permission-prompts", "none", "--no-session-persistence"]


@dataclass
class RunSpec:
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
    meta: dict = field(default_factory=dict)   # the task (title, lab item, phase), kept in CURRENT
    # A base conversation (SPEC.md 5.3): persist keeps this run's transcript so later runs can start
    # as copies of it; resume starts this run as a copy of that saved base (--fork-session), which
    # leaves the base as it was and saves no transcript of its own.
    persist: bool = False
    resume: str | None = None
    # Ubuntu (wsl.py, SPEC.md section 6): the run starts inside Ubuntu, in Claude Code's sandbox, which
    # also refuses commands' writes to everything in `protected`. shell: the gate lets Bash commands
    # through (the sandbox is their guard). network: the sandbox's internet rule (rules.network).
    ubuntu: bool = False
    shell: bool = False
    network: dict = field(default_factory=dict)
    # A script (Ubuntu path) every Bash command sources first, inside the sandbox: the builds'
    # environment (buildenv.py). A SessionStart hook names it in $CLAUDE_ENV_FILE, whose scripts
    # Claude Code runs ahead of each command (checked 2026-12-14).
    env_file: str = ""


@dataclass
class RunResult:
    run_id: str
    stop: str                       # "finished", "wrap-up: <why>", "killed: <why>", "error: <why>"
    started: float
    ended: float
    exit_code: int | None = None
    usage_before: float | None = None
    usage_after: float | None = None
    reply: str = ""
    denials: list = field(default_factory=list)
    log: str = ""
    sandbox_enabled: bool | None = None
    cost_usd: float | None = None
    stderr: str = ""
    session_id: str = ""            # empty if the run never started a conversation
    ubuntu: bool = False
    commands: list = field(default_factory=list)    # bash_commands(): what it actually ran


def rule_path(path: Path | str) -> str:
    """C:\\a\\b -> //c/a/b, the absolute-path form permission rules use."""
    p = Path(path).resolve().as_posix()
    return "//" + p[0].lower() + p[2:] if len(p) > 1 and p[1] == ":" else p


def sandbox_deny_write(protected: list[str]) -> list[str]:
    """The run's protected paths as the sandbox's write denials, in Ubuntu's form. A trailing wildcard
    stands for its folder. Paths that don't exist yet are listed too: the sandbox then refuses to
    create them (checked 2026-12-09, checks\\FINDINGS.md test 8, variant "writes")."""
    out = []
    for pat in protected:
        p = pat[:-2] if pat.endswith(("\\*", "/*")) else pat
        if "*" not in p and "?" not in p:
            out.append(wsl.to_linux(Path(p)))
    return out


def run_settings(spec: RunSpec) -> dict:
    if spec.ubuntu:      # the hook runs in Ubuntu too, outside the sandbox: Ubuntu's python3, /mnt/c paths
        hook = {"type": "command", "command": "python3",
                "args": [wsl.to_linux(RUNNER / "hooks" / "gate.py"), wsl.to_linux(GATE_FILE)], "timeout": 10}
    else:
        hook = {"type": "command", "command": python_exe(),
                "args": [str(RUNNER / "hooks" / "gate.py"), str(GATE_FILE)], "timeout": 10}
    settings = {
        "permissions": {"deny": spec.deny, "allow": spec.allow},
        "autoMemoryEnabled": False,
        "hooks": {"PreToolUse": [{"matcher": "*", "hooks": [hook]}]},
    }
    if spec.ubuntu:
        # Test 8: the run sees only its own folder (shell and file tools), can't start Windows
        # programs, and reaches only the sites of its network rule.
        settings["permissions"]["blockReadsOutsideWorkingDirectories"] = True
        settings["permissions"]["blockWritesOutsideWorkingDirectories"] = True
        settings["sandbox"] = {
            "enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False,
            "autoAllowBashIfSandboxed": True,
            "network": spec.network or {"allowedDomains": [], "strictAllowlist": True},
            "filesystem": {"denyWrite": sandbox_deny_write(spec.protected)},
        }
        if spec.env_file:
            settings["hooks"]["SessionStart"] = [{"hooks": [env_hook(spec.env_file)]}]
    return settings


def env_hook(env_file: str) -> dict:
    """The SessionStart hook that has every Bash command of the run source env_file first."""
    return {"type": "command", "command": "sh", "timeout": 10,
            "args": ["-c", 'if [ -n "$CLAUDE_ENV_FILE" ]; then printf \'%s\\n\' "$1" >> "$CLAUDE_ENV_FILE"; fi', "sh",
                     ". " + shlex.quote(env_file)]}


def read_heartbeat() -> float | None:
    """When the heartbeat hook last fired (your last Claude Code activity it saw)."""
    try:
        return float(HEARTBEAT.read_text(encoding="utf-8").split()[0])
    except (OSError, ValueError, IndexError):
        return None


TRANSCRIPTS = Path.home() / ".claude" / "projects"


def transcript_folder(cwd: Path | str) -> str:
    """The folder under ~/.claude/projects where Claude Code keeps the transcripts of runs in cwd:
    every character but letters and digits becomes "-" (C:\\Projects\\_claude\\lab -> C--Projects--claude-lab)."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(cwd))


# lab\<slug>\: base conversations of idle runs, as Windows names the folder and as Ubuntu does
# (/mnt/c/Projects/_claude/lab/<slug> -> -mnt-c-Projects--claude-lab-<slug>)
IDLE_FOLDERS = (transcript_folder(LAB) + "-", transcript_folder(wsl.to_linux(LAB)) + "-")


def is_idle_folder(name: str) -> bool:
    return name.lower().startswith(tuple(f.lower() for f in IDLE_FOLDERS))


def transcript_roots(root: Path | None = None) -> list[Path]:
    """Where saved base conversations can be: Windows' ~/.claude/projects, and Ubuntu's once known."""
    if root is not None:
        return [root]
    ubuntu = wsl.transcripts_root()
    return [TRANSCRIPTS] + ([ubuntu] if ubuntu else [])


def newest_transcript(root: Path | None = None) -> float | None:
    """Modification time of the newest Claude Code session transcript.

    Claude Code writes these itself on every message, so they show your activity even if the
    heartbeat hook breaks. Idle runs and probes write none (--no-session-persistence), except base
    conversations, which live in lab\\<slug>\\'s folder and are skipped here.
    Only file times are read, never contents.
    """
    newest = None
    for path in (root or TRANSCRIPTS).glob("*/*.jsonl"):
        if is_idle_folder(path.parent.name):
            continue
        try:
            t = path.stat().st_mtime
        except OSError:
            continue
        newest = t if newest is None or t > newest else newest
    return newest


def last_activity() -> float | None:
    """Your last Claude Code activity: the newer of the heartbeat and the session transcripts."""
    times = [t for t in (read_heartbeat(), newest_transcript()) if t]
    return max(times) if times else None


SESSION_RE = re.compile(r"^[0-9a-fA-F][0-9a-fA-F-]{7,}$")


def saved_transcripts(session_id: str, root: Path | None = None) -> list[Path]:
    """The saved transcript of an idle run's base conversation (only lab\\<slug>\\ folders are searched)."""
    if not SESSION_RE.match(session_id or ""):
        return []
    found = []
    for r in transcript_roots(root):
        try:
            folders = [p for p in r.iterdir() if p.is_dir() and is_idle_folder(p.name)] if r.exists() else []
        except OSError:                      # Ubuntu not reachable right now
            continue
        found += [f / f"{session_id}.jsonl" for f in folders if (f / f"{session_id}.jsonl").exists()]
    return found


def drop_transcript(session_id: str, root: Path | None = None) -> None:
    """Delete a base conversation that is no longer used, with its folder of extras if it has one."""
    for path in saved_transcripts(session_id, root):
        path.unlink(missing_ok=True)
        shutil.rmtree(path.with_suffix(""), ignore_errors=True)


RUNAWAY = "runaway:"     # in RunResult.stop after "killed: "; such a stop counts as a failed try


def thinking_after(tokens: int, msg: dict) -> int:
    """Tokens of the current silent think after one stream event. The CLI reports a running estimate
    ("thinking_tokens" events, starting again with each request); any message from the model, such as
    a tool call or text, ends the silence."""
    if msg.get("type") == "system" and msg.get("subtype") == "thinking_tokens":
        return int(msg.get("estimated_tokens") or 0)
    if msg.get("type") == "assistant":
        return 0
    return tokens


def is_runaway(stop: str) -> bool:
    return stop.startswith("killed: " + RUNAWAY)


def fresh(window, now: float):
    """A usage reading's window, or None if that window has already reset: a reading taken before the
    PC slept through a reset says nothing about the new window, so it mustn't stop a run. The next
    request brings a fresh one."""
    return window if window and window.resets_at > now else None


def command(claude: Path | str, spec: RunSpec, ubuntu: dict | None = None) -> list[str]:
    """The claude command line for a run (the prompt goes in on stdin). ubuntu: wsl.status() for a
    run that starts inside Ubuntu, whose paths are then given in Ubuntu's form."""
    path = wsl.to_linux if spec.ubuntu else str
    flags = [f for f in BASE_FLAGS if not (spec.persist and f == "--no-session-persistence")]
    args = ["-p", *flags, "--permission-mode", "acceptEdits",
            "--settings", path(SETTINGS_FILE), "--tools", ",".join(spec.tools), "--model", spec.model]
    if spec.effort:
        args += ["--effort", spec.effort]
    for d in spec.add_dirs:
        args += ["--add-dir", path(d)]
    if spec.plugin_dir:
        args += ["--plugin-dir", path(spec.plugin_dir)]
    if spec.resume:
        args += ["--resume", spec.resume, "--fork-session"]
    if spec.ubuntu:
        return wsl.command(ubuntu or {}, spec.cwd, args)
    return [str(claude), *args]


NO_SANDBOX = "the sandbox didn't start, so the run was stopped before it could use commands"


# Without internet (the user's nights, 2026-12-06) a run ends on its own with an error. That is never
# the task's fault: it must not count as a failed try, which would retry the step on Opus and stop the
# item after two. Such runs get an "error:" stop instead of "finished".
UNREACHED = "error: the run never reached Claude"
DISCONNECTED = "error: the connection to Claude was lost"
NET_ERROR = re.compile(r"(?i)connection error|connection refused|network error|ENOTFOUND|ECONNRESET|"
                       r"ETIMEDOUT|EAI_AGAIN|fetch failed|socket hang up|getaddrinfo")
API_HOST = ("api.anthropic.com", 443)


def online(timeout: float = 5.0) -> bool:
    """Whether Claude's API can be reached at all: a TCP connection, nothing is sent."""
    if os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy"):    # the CLI would use the proxy
        return True
    try:
        socket.create_connection(API_HOST, timeout=timeout).close()
        return True
    except OSError:
        return False


def net_stop(stop: str, reached: bool, returncode: int | None, result: dict, stderr: str) -> str:
    """The stop of a run that ended on its own with an error: UNREACHED if not one answer came from
    Claude (no internet, or the CLI couldn't start), DISCONNECTED if the error was the connection.
    Any other stop is kept."""
    if stop != "finished" or (returncode in (0, None) and not result.get("is_error")):
        return stop
    lines = stderr.strip().splitlines()
    detail = (str(result.get("result") or "").strip() or (lines[-1] if lines else "")).replace("\n", " ")
    if not reached:
        return f"{UNREACHED} (no internet, or the CLI couldn't start): {detail[:150]}".rstrip(": ")
    if NET_ERROR.search(detail) or NET_ERROR.search(stderr[-2000:]):
        return f"{DISCONNECTED}: {detail[:150]}".rstrip(": ")
    return stop


def _kill_tree(pid: int) -> None:
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, creationflags=NOWIN)


def run(spec: RunSpec, cfg: dict, before: Reading | None, watch_user: bool = True,
        test_wrap_after: float | None = None, test_kill_after: float | None = None) -> RunResult:
    """Run and watch. test_wrap_after / test_kill_after (seconds) force a wrap-up or kill, for testing."""
    q, r = cfg["quota"], cfg["runs"]
    started = time.time()
    run_id = time.strftime("%Y%m%d-%H%M%S", time.localtime(started)) + "-" + spec.kind
    five_before = before.five_hour.util if before and before.five_hour else None
    ubuntu = wsl.status(cfg) if spec.ubuntu else None
    claude = None if spec.ubuntu else find_claude()
    if spec.ubuntu and not ubuntu.get("ready"):
        return RunResult(run_id, f"{UNREACHED}: Ubuntu isn't ready ({ubuntu.get('why')})", started, time.time(),
                         usage_before=five_before, ubuntu=True)
    if not spec.ubuntu and claude is None:
        return RunResult(run_id, "error: no claude.exe under .vscode\\extensions", started, time.time(),
                         usage_before=five_before)
    log_path = LOGS / time.strftime("%Y-%m-%d", time.localtime(started)) / f"{run_id}.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(SETTINGS_FILE, run_settings(spec))
    gate = {"mode": "open", "writable": spec.writable, "wrap_up_writable": spec.wrap_up_writable,
            "protected": spec.protected, "shell_allow": spec.shell_allow,
            "wrap_up_message": spec.wrap_up_message}
    if spec.shell:
        gate["shell"] = "sandboxed"
    write_json(GATE_FILE, gate)

    cmd = command(claude, spec, ubuntu)

    proc = subprocess.Popen(cmd, cwd=spec.cwd, env=child_env(), stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NOWIN)
    write_json(CURRENT, {"run_id": run_id, "kind": spec.kind, "log": str(log_path), "started": started,
                         "cwd": str(spec.cwd),
                         "model": spec.model, "effort": spec.effort, "pid": proc.pid,
                         "max_thinking_tokens": r["max_thinking_tokens"], **spec.meta})
    proc.stdin.write(spec.prompt.encode("utf-8"))          # the prompt goes in on stdin
    proc.stdin.close()

    # thinking: tokens of the current silent think (the CLI's running estimate). Usage readings only
    # arrive when a request starts, so this is the only sign of a run thinking on and on.
    shared = {"reading": before, "result": None, "sandbox": None, "stderr": b"", "thinking": 0}
    lock = threading.Lock()

    def read_stdout() -> None:
        with log_path.open("w", encoding="utf-8") as log:
            for raw in proc.stdout:
                text = raw.decode("utf-8", "replace").strip()
                if not text:
                    continue
                t = time.time()
                try:
                    msg = json.loads(text)
                except ValueError:
                    msg = {"raw": text}
                log.write(json.dumps({"t": round(t - started, 2), "msg": msg}, ensure_ascii=False) + "\n")
                log.flush()
                if msg.get("type") in ("rate_limit_event", "assistant"):
                    shared["reached"] = True                     # Claude answered at least once
                if msg.get("type") == "rate_limit_event":
                    new = parse_event(msg, t, f"run:{run_id}")
                    if new:
                        with lock:
                            if new.five_hour and shared.get("first") is None:
                                shared["first"] = new.five_hour.util     # usage when this run started
                            shared["reading"] = merge(shared["reading"], new)
                            save_reading(shared["reading"])
                elif msg.get("subtype") == "init":
                    shared["sandbox"] = msg.get("sandbox_enabled")
                    shared["session"] = msg.get("session_id") or ""
                    # The Phase 0 rule: commands only with a sandbox. failIfUnavailable already
                    # stops such a run at startup; this is the second guard.
                    if spec.ubuntu and "Bash" in spec.tools and msg.get("sandbox_enabled") is not True:
                        shared["no_sandbox"] = True
                elif msg.get("type") == "result":
                    shared["result"] = msg
                with lock:
                    shared["thinking"] = thinking_after(shared["thinking"], msg)

    def read_stderr() -> None:
        shared["stderr"] = proc.stderr.read()

    readers = [threading.Thread(target=read_stdout, daemon=True),
               threading.Thread(target=read_stderr, daemon=True)]
    for t in readers:
        t.start()

    stop, wrap_started, window_end = "finished", None, None
    while proc.poll() is None:
        time.sleep(2)
        now = time.time()
        with lock:
            reading, thinking = shared["reading"], shared["thinking"]
        five = fresh(reading.five_hour if reading else None, now)
        seven = fresh(reading.seven_day if reading else None, now)
        if five:
            window_end = five.resets_at
        # The end of the window this run was working in. A reading that went stale at the start says
        # nothing (fresh), but once the run watched a window, sleeping past its reset must not let the
        # run go on into a new one (Gemini review 12-14).
        left = window_end - now if window_end else None

        kill = None
        if shared.get("no_sandbox"):
            kill = NO_SANDBOX
        elif thinking >= r["max_thinking_tokens"]:
            kill = f"{RUNAWAY} thought about {thinking:,} tokens in one go without doing anything"
        elif left is not None and left <= q["kill_minutes_before_reset"] * 60:
            kill = (f"the 5-hour window resets in {minutes(left)}" if left > 0
                    else "the 5-hour window reset while the PC slept")
        elif five and five.util >= q["hard_stop_at"]:
            kill = f"5-hour usage reached {five.util:g}%"
        elif seven and seven.util >= q["weekly_ceiling"]:
            kill = f"7-day usage reached {seven.util:g}%"
        elif wrap_started and now - wrap_started >= r["wrap_up_grace_minutes"] * 60:
            kill = "the wrap-up took too long"
        elif test_kill_after is not None and now - started >= test_kill_after:
            kill = f"test: forced kill after {test_kill_after:g} s"
        if kill:
            _kill_tree(proc.pid)
            if spec.ubuntu:
                wsl.stop_runs(ubuntu, wsl.to_linux(SETTINGS_FILE))
            stop = "killed: " + kill
            break

        if wrap_started is None:
            why = None
            if five and five.util >= q["wrap_up_at"]:
                why = f"5-hour usage reached {five.util:g}%"
            elif left is not None and left <= q["wrap_up_minutes_before_reset"] * 60:
                why = f"the 5-hour window resets in {minutes(max(0, left))}"
            elif now - started >= r["max_run_minutes"] * 60:
                why = f"the run reached {r['max_run_minutes']} minutes"
            elif watch_user and (last_activity() or 0) > started:
                why = "you started using Claude Code"
            elif PAUSE.exists():                       # the UI's pause button: act now, not at the next check
                why = "you paused idle runs"
            elif test_wrap_after is not None and now - started >= test_wrap_after:
                why = f"test: forced wrap-up after {test_wrap_after:g} s"
            if why:
                gate["mode"] = "wrap_up"
                write_json(GATE_FILE, gate)
                wrap_started, stop = now, "wrap-up: " + why

    proc.wait()
    for t in readers:
        t.join(timeout=10)
    GATE_FILE.unlink(missing_ok=True)
    CURRENT.unlink(missing_ok=True)
    result = shared["result"] or {}
    stderr = shared["stderr"].decode("utf-8", "replace")
    if spec.ubuntu and stop == "finished" and logged_out(proc.returncode, result, stderr):
        wsl.login_failed()                   # Ubuntu counts as not ready until you log in again
        stop = f"{UNREACHED}: Claude Code's login in Ubuntu has expired. {wsl.LOGIN_HELP}"
    stop = net_stop(stop, bool(shared.get("reached")), proc.returncode, result, stderr)
    after = shared["reading"]
    # The run's own first report is a truer "before" than the decision's reading, which can be
    # minutes old (and include your own usage since then).
    first = shared.get("first")
    return RunResult(
        run_id, stop, started, time.time(), proc.returncode, first if first is not None else five_before,
        after.five_hour.util if after and after.five_hour else None,
        str(result.get("result") or ""), result.get("permission_denials") or [], str(log_path),
        shared["sandbox"], result.get("total_cost_usd"), stderr[-2000:],
        str(result.get("session_id") or shared.get("session") or ""), spec.ubuntu,
        bash_commands(log_path) if "Bash" in spec.tools else [])


def command_record(commands: list[dict], keep: int = 30, width: int = 200) -> dict | None:
    """What a run record keeps of the commands: how many ran, how many ended with an error (a failing
    test counts), and the last `keep` of them, each cut to `width` characters."""
    if not commands:
        return None
    clip = lambda s: s if len(s) <= width else s[:width - 1] + "…"          # noqa: E731
    return {"ran": len(commands), "failed": sum(c.get("ok") is False for c in commands),
            "last": [{"cmd": clip(c.get("cmd", "")), "ok": c.get("ok")} for c in commands[-keep:]]}


def bash_commands(log_path: Path | str) -> list[dict]:
    """The Bash commands a run ran, in order, from its log rather than from what it says it ran:
    {"cmd": the command, "ok": True if it ended without an error (exit code 0), False if it failed or
    was refused, None if it never finished}."""
    try:
        lines = Path(log_path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    uses, out = {}, []
    for line in lines:
        try:
            msg = json.loads(line).get("msg")
        except (ValueError, AttributeError):
            continue
        body = msg.get("message") if isinstance(msg, dict) else None
        content = body.get("content") if isinstance(body, dict) else None
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use" and block.get("name") == "Bash":
                entry = {"cmd": str((block.get("input") or {}).get("command", "")), "ok": None}
                uses[block.get("id")] = entry
                out.append(entry)
            elif block.get("type") == "tool_result" and block.get("tool_use_id") in uses:
                uses[block["tool_use_id"]]["ok"] = not block.get("is_error")
    return out


def logged_out(returncode: int | None, result: dict, stderr: str) -> bool:
    """Whether a run failed because Claude Code isn't logged in (or its login expired)."""
    if returncode in (0, None) and not result.get("is_error"):
        return False
    return bool(wsl.LOGIN_ERROR.search(str(result.get("result") or "")) or wsl.LOGIN_ERROR.search(stderr[-2000:]))


def probe(cfg: dict) -> tuple[Reading | None, str]:
    """One minimal Haiku request to get a fresh usage reading. Returns (reading, error)."""
    claude = find_claude()
    if claude is None:
        return None, "no claude.exe under .vscode\\extensions"
    STATE.mkdir(exist_ok=True)
    cmd = [str(claude), "-p", "Reply with just OK.", *BASE_FLAGS, "--model", cfg["models"]["probe"],
           "--tools", ""]
    try:
        out = subprocess.run(cmd, cwd=STATE, env=child_env(), stdin=subprocess.DEVNULL,
                             capture_output=True, timeout=120, creationflags=NOWIN)
    except subprocess.TimeoutExpired:
        return None, "the probe timed out"
    reading, now = None, time.time()
    for raw in out.stdout.decode("utf-8", "replace").splitlines():
        try:
            msg = json.loads(raw)
        except ValueError:
            continue
        new = parse_event(msg, now, "probe")
        if new:
            reading = merge(reading, new)
    if reading is None:
        err = out.stderr.decode("utf-8", "replace").strip()[-300:]
        return None, f"the probe returned no usage reading (exit {out.returncode}){': ' + err if err else ''}"
    return reading, ""
