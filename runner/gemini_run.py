"""Start one headless Gemini (agy) run and watch it: the Gemini twin of claude_run (NEXT-PLAN 6.5).

Uses the same RunSpec and RunResult contract as claude_run, with the safety flags proven in
checks\\FINDINGS.md section 14:
  - --mode accept-edits, --sandbox, --disable-slash-commands
  - per-run --settings (never saved to the user's agy settings): enableTerminalSandbox,
    toolPermission: proceed-in-sandbox, allowNonWorkspaceAccess: false, a read_file deny rule on
    the temp folder, the idea's deny rules and protected files, and command(*) denied when the job
    doesn't get a shell
  - --log-file checked to prove the sandbox, accept-edits mode and permission rules were active
    (agy's init event does not say, and --sandbox silently does nothing if the sandbox can't start)
  - a run with denied_actions or an empty response counts as failed even with SUCCESS and exit 0
  - cost_usd priced with gemini.call_cost

Since the review of 2026-12-16 (NEXT-PLAN 6.9), also:
  - IDLE_RUNNER=1 in agy's environment, or agy doesn't start: Order 11's hook stays out of runs, so
    agy's prompts are refused as FINDINGS 14 expects (with Order 11 approving them, agy read files
    outside its folder)
  - the write gate (hooks/agy_gate.py, installed in agy's hooks.json): the job's write list, protected
    files, no browser/subagents/web search, and the wrap-up, as Claude's gate does
  - the workspace agy reports in its log must be the run's own folders
  - Gemini's quota is read during the run; at its 5-hour limit the run wraps up
  - after the run, any file changed outside the write list fails the run (a second check, after the gate)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import sys

import claude_run
import gemini
import wsl
from common import LOGS, NOWIN, RUNNER, STATE, child_env, write_json
from config import PLAYERS

sys.path.insert(0, str(RUNNER / "hooks"))
import agy_gate  # noqa: E402
import gate as gate_rules  # noqa: E402

SETTINGS_FILE = STATE / "agy-run-settings.json"
GATE_FILE = STATE / "agy-gate.json"
HOOKS_FILE = Path.home() / ".gemini" / "config" / "hooks.json"
QUOTA_CHECK_EVERY = 300          # seconds between quota readings during a run
SKIP_DIRS = frozenset({".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".gradle"})
WORKSPACE = re.compile(r"workspaceDirs=\[([^\]]*)\]")
FORBIDDEN_FLAGS = ("--dangerously-skip-permissions", "--continue", "-c")
# What agy's --log-file must say (FINDINGS 14; checked during and after the run).
LOG_REQUIRED = (
    "Print mode: enabling terminal sandbox for this session",
    "Print mode: applying agent mode accept-edits",
    "toolPermission=proceed-in-sandbox",
)
LOG_FORBIDDEN = ("permissions=<nil>",)
UNREACHED = "error: the run never reached Gemini"
DISCONNECTED = "error: the connection to Gemini was lost"
NO_SANDBOX = "agy's sandbox, mode or rules didn't start (checked in its log)"
# Stops that are agy's own failure, not quota or the network: they count as a try, or a phase that
# always fails this way (a refused write in the final check, say) would run again every pass and
# never reach its report (review 2026-12-16).
WROTE_OUTSIDE = "error: agy changed files outside its list"
FAILED = ("error: agy refused an action", "error: agy returned an empty response", "error: agy ended with",
          "killed: " + NO_SANDBOX, WROTE_OUTSIDE)


QUOTA_WORDS = re.compile(r"quota|exhaust|429|rate.?limit", re.I)


def is_failure(stop: str) -> bool:
    return stop.startswith(FAILED) and not QUOTA_WORDS.search(stop)


def _rule_path(raw: str, cwd: Path, ubuntu: bool) -> str:
    """Turn a Claude Read(...) path into an agy read_file(...) path (absolute where possible)."""
    p = raw.strip().replace("\\", "/")
    while p.endswith("/**") or p.endswith("/*"):
        p = p[:-3] if p.endswith("/**") else p[:-2]
    m = re.match(r"^//([A-Za-z])(/.*)?$", p)
    if m:
        win = f"{m.group(1).upper()}:{(m.group(2) or '/').replace('/', chr(92))}"
        return wsl.to_linux(win) if ubuntu else win
    if p.startswith("./"):
        p = p[2:]
    if "*" in p or "?" in p:
        return p
    if re.match(r"^[A-Za-z]:/", p):
        win = p.replace("/", "\\")
        return wsl.to_linux(win) if ubuntu else win
    if p.startswith("/"):
        return p if ubuntu else str((cwd / p.lstrip("/")).resolve())
    resolved = (cwd / p).resolve()
    return wsl.to_linux(resolved) if ubuntu else str(resolved)


def translate_deny(deny: list[str], cwd: Path, ubuntu: bool) -> list[str]:
    """Translate Claude permission deny rules (Read(...), Bash(...)) to agy's rules."""
    out = []
    for rule in deny:
        m = re.fullmatch(r"\s*Read\((.+)\)\s*", rule)
        if m:
            out.append(f"read_file({_rule_path(m.group(1), cwd, ubuntu)})")
            continue
        m = re.fullmatch(r"\s*Bash\((.+)\)\s*", rule)
        if m:
            cmd = m.group(1).strip()
            if cmd.endswith(":*"):
                cmd = cmd[:-2].strip()
            if cmd:
                out.append(f"command({cmd})")
    return list(dict.fromkeys(out))


def protected_deny(protected: list[str], ubuntu: bool) -> list[str]:
    """Protected files as agy write_file(...) deny rules."""
    out = []
    for pat in protected:
        p = pat[:-2] if pat.endswith(("\\*", "/*")) else pat
        if "*" not in p and "?" not in p and p:
            target = wsl.to_linux(Path(p)) if ubuntu else str(Path(p).resolve())
            out.append(f"write_file({target})")
    return list(dict.fromkeys(out))


def temp_deny(ubuntu: bool) -> list[str]:
    """FINDINGS 14: agy's file tool reads the temp folder without asking unless denied."""
    win_temp = Path(tempfile.gettempdir()).resolve()
    if ubuntu:
        return ["read_file(/tmp)", f"read_file({wsl.to_linux(win_temp)})"]
    return [f"read_file({win_temp})"]


def run_settings(spec: claude_run.RunSpec) -> dict:
    """Per-run agy settings (--settings, never saved to the user's agy settings)."""
    deny = temp_deny(spec.ubuntu) + translate_deny(spec.deny, spec.cwd, spec.ubuntu)
    deny += protected_deny(spec.protected, spec.ubuntu)
    deny += ["unsandboxed(*)", "mcp(*)", "execute_url(*)"]     # execute_url: the browser subagent
    if not spec.shell:
        deny.append("command(*)")
    allow = [f"read_url({d})" for d in (spec.network or {}).get("allowedDomains") or [] if d]
    return {
        "enableTerminalSandbox": True,
        "toolPermission": "proceed-in-sandbox",
        "allowNonWorkspaceAccess": False,
        "permissions": {"allow": list(dict.fromkeys(allow)), "deny": list(dict.fromkeys(deny))},
    }


def assert_safe_command(cmd: list[str], settings: dict, ubuntu: bool = False) -> None:
    """Refuse to start agy without every FINDINGS 14 safety flag and setting."""
    for arg in cmd[1:]:
        if arg in FORBIDDEN_FLAGS or arg.startswith("--dangerously") or arg.startswith("--mode="):
            raise RuntimeError(f"refusing to run agy with {arg}")
    if "--mode" not in cmd or cmd[cmd.index("--mode") + 1] != "accept-edits":
        raise RuntimeError("agy must run with --mode accept-edits")
    if "--sandbox" not in cmd:
        raise RuntimeError("agy must run with --sandbox")
    if "--settings" not in cmd:
        raise RuntimeError("agy must run with --settings")
    if "--log-file" not in cmd:
        raise RuntimeError("agy must run with --log-file to prove the sandbox started")
    if settings.get("toolPermission") != "proceed-in-sandbox":
        raise RuntimeError("agy's --settings must pin toolPermission to proceed-in-sandbox")
    if settings.get("enableTerminalSandbox") is not True:
        raise RuntimeError("agy's --settings must enable the terminal sandbox")
    if settings.get("allowNonWorkspaceAccess") is not False:
        raise RuntimeError("agy's --settings must disable non-workspace access")
    deny = (settings.get("permissions") or {}).get("deny") or []
    for req in temp_deny(ubuntu):
        if req not in deny:
            raise RuntimeError(f"agy's --settings must deny the temp folder ({req})")


def command(agy: str, spec: claude_run.RunSpec, agy_log: Path, cfg: dict, settings: dict,
            ubuntu: dict | None = None, settings_path: Path = SETTINGS_FILE) -> list[str]:
    """The agy command line for a run (the prompt goes in on stdin as stream-json)."""
    path = wsl.to_linux if spec.ubuntu else str
    r = cfg["runs"]
    timeout_min = max(1, int(r["max_run_minutes"] + r["wrap_up_grace_minutes"]))
    args = [
        "--input-format", "stream-json", "--output-format", "stream-json",
        "--model", spec.model, "--mode", "accept-edits", "--sandbox",
        "--settings", path(settings_path), "--log-file", path(agy_log),
        "--print-timeout", f"{timeout_min}m", "--disable-slash-commands",
    ]
    for d in spec.add_dirs:
        args += ["--add-dir", path(d)]
    if spec.ubuntu:
        st = ubuntu or {}
        home = st.get("home") or ""
        agy_bin = f"{home}/.local/bin/agy" if home else agy
        cmd = ["wsl.exe", "-d", st.get("distro") or wsl.DEFAULT_DISTRO, "--cd", wsl.to_linux(spec.cwd),
               "-e", agy_bin, *args]
    else:
        cmd = [str(agy), *args]
    assert_safe_command(cmd, settings, ubuntu=spec.ubuntu)
    return cmd


def check_agy_log(text: str) -> list[str]:
    """Problems found in agy's --log-file, or [] if the sandbox, mode and rules were proven active."""
    problems = [f"missing '{req}'" for req in LOG_REQUIRED if req not in text]
    problems += [f"found '{bad}'" for bad in LOG_FORBIDDEN if bad in text]
    return problems


def _same_dir(a: str, b: str) -> bool:
    return gate_rules.norm(a.strip().rstrip("\\/")) == gate_rules.norm(b.strip().rstrip("\\/"))


def workspace_problem(text: str, spec: claude_run.RunSpec) -> str | None:
    """agy must take only the run's own folders as its workspace (FINDINGS 14 feared it may widen to
    a git root, which would open the whole app). None while the log doesn't say yet, or if it's right."""
    m = WORKSPACE.search(text)
    if not m:
        return None
    path = wsl.to_linux if spec.ubuntu else str
    expected = [path(spec.cwd)] + [path(d) for d in spec.add_dirs]
    for d in (x for x in m.group(1).split() if x):
        if not any(_same_dir(d, e) for e in expected):
            return f"agy took {d} as its workspace"
    return None


def gate_state(spec: claude_run.RunSpec) -> dict:
    """gate.json for agy_gate.py: the same fields as Claude's gate, plus the internet rule."""
    state = {"mode": "open", "writable": spec.writable, "wrap_up_writable": spec.wrap_up_writable,
             "protected": spec.protected, "wrap_up_message": spec.wrap_up_message,
             "network": bool((spec.network or {}).get("allowedDomains"))}
    if spec.shell:
        state["shell"] = "sandboxed"
    return state


def ensure_gate_hook(spec: claude_run.RunSpec, cfg: dict, hooks_file: Path | None = None) -> str | None:
    """Install agy_gate.py in agy's hooks.json (Windows, or Ubuntu's for a run there). None when it is
    in place, else why not: the run must not start without it."""
    if spec.ubuntu:
        script = wsl.to_linux(RUNNER / "hooks" / "agy_gate.py")
        try:
            res = wsl.wsl_bash(f'python3 "{script}" --install ~/.gemini/config/hooks.json python3\n', cfg, timeout=60)
        except (OSError, subprocess.SubprocessError) as e:
            return f"couldn't install the write gate in Ubuntu ({e})"
        out = res.stdout.decode("utf-8", "replace").strip()
        return None if res.returncode == 0 and out in ("changed", "unchanged") else \
            f"couldn't install the write gate in Ubuntu ({out or res.stderr.decode('utf-8', 'replace')[-200:]})"
    target = hooks_file or HOOKS_FILE
    try:
        agy_gate.install(target, str(Path(sys.executable)))
        ok = agy_gate.installed(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return f"couldn't install the write gate in {target} ({e})"
    return None if ok else f"the write gate isn't in {target}"


def snapshot(dirs: list[Path]) -> dict[str, tuple[int, int]]:
    """{file: (size, mtime_ns)} under the run's folders, skipping tool folders (.git, venvs, caches)."""
    out = {}
    for root in dirs:
        for here, subdirs, files in os.walk(root):
            subdirs[:] = [d for d in subdirs if d not in SKIP_DIRS]
            for f in files:
                p = os.path.join(here, f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                out[p] = (st.st_size, st.st_mtime_ns)
    return out


def outside_changes(before: dict, after: dict, spec: claude_run.RunSpec) -> list[str]:
    """Files created, changed or deleted that the job's write lists don't allow."""
    allowed = list(spec.writable) + list(spec.wrap_up_writable)
    changed = [p for p in after if before.get(p) != after[p]] + [p for p in before if p not in after]
    return sorted(p for p in changed if not gate_rules.matches(p, allowed) or gate_rules.matches(p, spec.protected))


def preamble(spec: claude_run.RunSpec) -> str:
    """Short Gemini-specific preamble kept separate from the shared prompts (NEXT-PLAN 6.5)."""
    writable = ", ".join(Path(p).name if not p.endswith(("*", "\\*", "/*")) else p for p in spec.writable)
    shell_line = ("You have a sandboxed terminal tool (`run_command`); use it where the instructions say Bash."
                  if spec.shell else "Terminal commands are disabled for this job; use only file tools.")
    return (
        "You are running headless as Gemini through `agy` in a sandboxed workspace.\n"
        "- Where the instructions name Claude tools (`Read`, `Write`, `Edit`, `Glob`, `Grep`, `Bash`), "
        "use your built-in file, search and terminal tools.\n"
        f"- {shell_line}\n"
        f"- Only write files allowed for this job ({writable or 'inside this folder'}); never modify protected files.\n"
        "- End your turn with a short, plain summary line of what you did (never leave the final reply empty).\n\n"
    )


def agy_commands(log_path: Path | str) -> list[dict]:
    """The terminal commands a Gemini run ran, from its stream log: [{"cmd": ..., "ok": True|False|None}]."""
    try:
        lines = Path(log_path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    by_step, order = {}, []
    for line in lines:
        try:
            msg = json.loads(line).get("msg")
        except (ValueError, AttributeError):
            continue
        if not isinstance(msg, dict) or msg.get("event") != "step_update":
            continue
        su = msg.get("step_update")
        if not isinstance(su, dict) or su.get("tool_name") != "run_command":
            continue
        idx = su.get("step_index")
        info = su.get("tool_info") or {}
        cmd = str((info.get("parameters") or {}).get("CommandLine") or "")
        if idx not in by_step:
            entry = {"cmd": cmd, "ok": None}
            by_step[idx] = entry
            order.append(entry)
        elif cmd and not by_step[idx]["cmd"]:
            by_step[idx]["cmd"] = cmd
        state = su.get("state")
        if state == "DONE":
            by_step[idx]["ok"] = True
        elif state in ("ERROR", "CANCELLED"):
            by_step[idx]["ok"] = False
    return order


def _five_used(reading: dict | None, player: str = "gemini") -> float | None:
    group = gemini.group_of(reading, player)
    five = (group or {}).get("five_hour") or {}
    return float(five["used"]) if five.get("started") and "used" in five else None


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _net_stop(stop: str, reached: bool, returncode: int | None, result: dict, stderr: str) -> str:
    status = str(result.get("status") or "").upper()
    failed = returncode not in (0, None) or (status and status != "SUCCESS")
    if stop != "finished" or not failed:
        return stop
    lines = stderr.strip().splitlines()
    detail = (str(result.get("error") or result.get("response") or "").strip()
              or (lines[-1] if lines else "")).replace("\n", " ")
    if not reached:
        return f"{UNREACHED} (no internet, or agy couldn't start): {detail[:150]}".rstrip(": ")
    if claude_run.NET_ERROR.search(detail) or claude_run.NET_ERROR.search(stderr[-2000:]):
        return f"{DISCONNECTED}: {detail[:150]}".rstrip(": ")
    return f"error: agy ended with {status or f'exit {returncode}'}: {detail[:150]}".rstrip(": ")


def run(spec: claude_run.RunSpec, cfg: dict, before: dict | None = None, watch_user: bool = False,
        test_wrap_after: float | None = None, test_kill_after: float | None = None,
        player: str = "gemini", read_quota=None, five_cap: float | None = None,
        hooks_file: Path | None = None) -> claude_run.RunResult:
    """Run agy and watch it. Same contract as claude_run.run. five_cap: the player's 5-hour limit (%);
    with read_quota, the quota is read every QUOTA_CHECK_EVERY seconds and the run wraps up there."""
    r = cfg["runs"]
    started = time.time()
    run_id = time.strftime("%Y%m%d-%H%M%S", time.localtime(started)) + "-" + spec.kind + "-gemini"
    five_before = _five_used(before, player)
    ubuntu = wsl.status(cfg) if spec.ubuntu else None
    agy = None if spec.ubuntu else gemini.find_agy()
    if spec.ubuntu and not (ubuntu and ubuntu.get("ready")):
        why = ubuntu.get("why") if isinstance(ubuntu, dict) else "Ubuntu not checked"
        return claude_run.RunResult(run_id, f"{UNREACHED}: Ubuntu isn't ready ({why})", started, time.time(),
                                    usage_before=five_before, ubuntu=True)
    if not spec.ubuntu and not agy:
        return claude_run.RunResult(run_id, f"{UNREACHED}: agy.exe not found", started, time.time(),
                                    usage_before=five_before)
    env = {**child_env(), "NO_COLOR": "1", "IDLE_RUNNER_GATE": str(GATE_FILE)}
    if not env.get("IDLE_RUNNER"):
        raise RuntimeError("agy must run with IDLE_RUNNER=1, or Order 11's hook would approve its prompts")
    if spec.ubuntu:      # Windows variables reach Ubuntu only when WSLENV names them
        env["WSLENV"] = ":".join(x for x in (env.get("WSLENV", ""), "IDLE_RUNNER", "IDLE_RUNNER_GATE/p") if x)
    no_gate = ensure_gate_hook(spec, cfg, hooks_file)
    if no_gate:
        return claude_run.RunResult(run_id, f"{UNREACHED}: {no_gate}", started, time.time(),
                                    usage_before=five_before, ubuntu=spec.ubuntu)
    log_path = LOGS / time.strftime("%Y-%m-%d", time.localtime(started)) / f"{run_id}.jsonl"
    agy_log = log_path.with_suffix(".agy.log")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    settings = run_settings(spec)
    write_json(SETTINGS_FILE, settings)
    write_json(GATE_FILE, gate_state(spec))
    cmd = command(agy or "agy", spec, agy_log, cfg, settings, ubuntu)
    files_before = snapshot([spec.cwd, *spec.add_dirs])

    proc = subprocess.Popen(cmd, cwd=spec.cwd, env=env, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NOWIN)
    write_json(claude_run.CURRENT, {
        "run_id": run_id, "kind": spec.kind, "log": str(log_path), "started": started,
        "cwd": str(spec.cwd), "model": spec.model, "effort": spec.effort, "pid": proc.pid,
        "player": player, "max_thinking_tokens": r["max_thinking_tokens"], **spec.meta,
    })
    full_prompt = preamble(spec) + spec.prompt
    proc.stdin.write((json.dumps({"event": "user", "message": {"content": full_prompt}}, ensure_ascii=False)
                      + "\n").encode("utf-8"))
    proc.stdin.close()

    shared = {"result": None, "stderr": b"", "thinking": 0, "session": "", "reached": False, "init": False}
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
                ev = msg.get("event") if isinstance(msg, dict) else None
                if ev == "init":
                    with lock:
                        shared["init"] = True
                        shared["session"] = str(msg.get("conversation_id") or "")
                elif ev == "step_update":
                    su = msg.get("step_update") or {}
                    st_type = su.get("step_type")
                    if st_type in ("agent_response", "tool"):
                        with lock:
                            shared["reached"] = True
                            if st_type == "agent_response":
                                u = su.get("usage") or {}
                                shared["thinking"] = int(u.get("thinking_tokens") or 0)
                            else:
                                shared["thinking"] = 0
                elif ev == "result":
                    with lock:
                        shared["result"] = msg.get("result") or {}
                        shared["reached"] = True

    def read_stderr() -> None:
        shared["stderr"] = proc.stderr.read()

    readers = [threading.Thread(target=read_stdout, daemon=True),
               threading.Thread(target=read_stderr, daemon=True)]
    for t in readers:
        t.start()

    stop, sandbox_checked, last_quota = "finished", False, started
    while proc.poll() is None:
        time.sleep(2)
        now = time.time()
        with lock:
            thinking, got_init = shared["thinking"], shared["init"]
        kill, wrap = None, None
        if got_init and not sandbox_checked:
            log_text = _read_text(agy_log)
            if "CLI settings initialized" in log_text or "SetCycleMode called" in log_text:
                sandbox_checked = True
                problems = check_agy_log(log_text)
                ws = workspace_problem(log_text, spec)
                if problems or ws:
                    kill = NO_SANDBOX + (f" ({ws})" if ws else "")
        if not kill and read_quota and five_cap is not None and now - last_quota >= QUOTA_CHECK_EVERY:
            last_quota = now
            used = _five_used(read_quota(), player)
            if used is not None and used >= five_cap:
                wrap = f"{PLAYERS.get(player, player)}'s 5-hour usage reached {used:g}% (limit {five_cap:g}%)"
        if kill:
            pass
        elif thinking >= r["max_thinking_tokens"]:
            kill = f"{claude_run.RUNAWAY} thought about {thinking:,} tokens in one go"
        elif test_kill_after is not None and now - started >= test_kill_after:
            kill = f"test: forced kill after {test_kill_after:g} s"
        elif now - started >= r["max_run_minutes"] * 60:
            wrap = f"the run reached {r['max_run_minutes']} minutes"
        elif claude_run.PAUSE.exists():
            wrap = "you paused idle runs"
        elif test_wrap_after is not None and now - started >= test_wrap_after:
            wrap = f"test: forced wrap-up after {test_wrap_after:g} s"
        if kill or wrap:
            claude_run._kill_tree(proc.pid)
            if spec.ubuntu:
                wsl.stop_runs(ubuntu, wsl.to_linux(SETTINGS_FILE))
            stop = ("killed: " + kill) if kill else ("wrap-up: " + wrap)
            break

    proc.wait()
    for t in readers:
        t.join(timeout=10)
    for pipe in (proc.stdout, proc.stderr):
        try:
            pipe.close()
        except OSError:
            pass
    claude_run.CURRENT.unlink(missing_ok=True)

    result = shared["result"] or {}
    stderr = shared["stderr"].decode("utf-8", "replace")
    log_text = _read_text(agy_log)
    log_problems = check_agy_log(log_text)
    ws = workspace_problem(log_text, spec)
    if ws:
        log_problems.append(ws)
    sandbox_ok = not log_problems
    reply = str(result.get("response") or "")
    denials = result.get("denied_actions") or []
    usage = result.get("usage") if isinstance(result.get("usage"), dict) else None
    cost = gemini.call_cost(usage, spec.model) if usage else None

    if stop == "finished":
        if not sandbox_ok and shared["reached"]:
            stop = f"killed: {NO_SANDBOX} ({'; '.join(log_problems)})"
        else:
            stop = _net_stop(stop, bool(shared["reached"]), proc.returncode, result, stderr)
            if stop == "finished" and denials:
                names = ", ".join(str(d.get("display_name") or d.get("action") or "action")
                                  for d in denials[:5] if isinstance(d, dict))
                stop = f"error: agy refused an action ({names or len(denials)})"
            elif stop == "finished" and not reply.strip():
                stop = "error: agy returned an empty response"
    # The second check: whatever the gate let through, nothing outside the write lists may change.
    outside = outside_changes(files_before, snapshot([spec.cwd, *spec.add_dirs]), spec)
    if outside:
        shown = ", ".join(os.path.relpath(p, spec.cwd) for p in outside[:5])
        stop = f"{WROTE_OUTSIDE} ({shown}{', ...' if len(outside) > 5 else ''})"

    after = (read_quota() if read_quota else None) if before is not None else None
    if after and player in ("gemini", "agy_claude") and read_quota is gemini.read_quota:
        write_json(STATE / "gemini_usage.json", after)     # the next job sees what this run spent
    five_after = _five_used(after, player) if after is not None else five_before
    return claude_run.RunResult(
        run_id=run_id, stop=stop, started=started, ended=time.time(), exit_code=proc.returncode,
        usage_before=five_before, usage_after=five_after, reply=reply, denials=denials,
        log=str(log_path), sandbox_enabled=sandbox_ok, cost_usd=cost, stderr=stderr[-2000:],
        session_id=str(result.get("conversation_id") or shared["session"] or ""),
        ubuntu=spec.ubuntu, commands=agy_commands(log_path) if spec.shell else [],
    )
