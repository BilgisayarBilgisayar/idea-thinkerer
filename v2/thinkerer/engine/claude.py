"""A Claude run (G3 brief, steps 23 and 24; SPEC 4.3, 6).

Each run has its own settings file and gate file, under `<data>\\state\\run-files\\<run_id>\\`, since two lanes run at
once (the main run and a reply). The first part (step 23) makes them: the settings that Claude Code is started with
(`--settings`), the gate's state (the rules `hooks\\gate.py` reads), the command line, and the one test of a logged-out
run. The second part (step 24) is the process: `run` starts it, feeds it the prompt, reads its stream into a log and
the usage file, has `watch.tick` decide on wrap-ups and kills every `poll` seconds, and ends with a `RunResult`;
`kill_tree`, `bash_commands`, `command_record` and `probe` come with it. Model: v1's `claude_run.py`, whose flags, rules
and sentences are kept exactly.

A running process is watched with the real clock (its life is real time); the Ubuntu check takes `ctx.clock()`. Files
are written through `store.files`. The program, the process starter and the user's activity are parameters, which the
tests replace with a fake `claude` (a small Python script) and a fake `popen`.
"""
from __future__ import annotations

import json
import math
import os
import shlex
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any, TextIO

from ..store import files, runs
from . import activity, usage, watch, wsl
from .phases import RunResult, RunSpec
from .usage import Reading

if TYPE_CHECKING:
    from ..context import Context

# Flags confirmed in Phase 0 of v1 (checks\FINDINGS.md): no user/project settings or skills, file tools confined to the
# working folder, no connectors, anything not allowed is denied, no /resume clutter.
BASE_FLAGS = ["--output-format", "stream-json", "--verbose", "--restricted", "--strict-mcp-config",
              "--permission-prompts", "none", "--no-session-persistence"]

RUN_FILES = runs.RUN_FILES
STOP_UNREADABLE = "you asked it to stop (the file that says why can't be read)"
STOP_UNSAID = "you asked it to stop"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)      # no console flashes up on Windows
NO_CLAUDE = "error: no claude.exe under .vscode\\extensions"
NO_ID = "error: no free run id (a run with the same id already exists)"
ID_TRIES = 3                    # a run id that clashes waits for the next second, at most twice
STDERR_KEPT = 2000              # characters of stderr a result keeps


@dataclass(frozen=True)
class RunFiles:
    folder: Path        # <data>\state\run-files\<run_id>\
    settings: Path      # its settings.json
    gate: Path          # its gate.json


def run_files(ctx: Context, run_id: str) -> RunFiles:
    """Make the folder of a run's own files. A run id that could leave `run-files` is a ValueError; one that already has
    a folder is a FileExistsError (two runs never share their files: the caller takes the next second's id)."""
    root = ctx.state / RUN_FILES
    root.mkdir(parents=True, exist_ok=True)
    try:
        if "/" in run_id or "\\" in run_id:
            raise files.UnsafePath("a run id is one name")
        folder = files.safe(root, run_id)
    except files.UnsafePath as err:
        raise ValueError(f"bad run id: {run_id!r} ({err})") from err
    folder.mkdir()
    return RunFiles(folder=folder, settings=folder / "settings.json", gate=folder / "gate.json")


def remove_run_files(run: RunFiles) -> None:
    """Delete the run's folder and what is in it. A folder that is already gone is fine."""
    shutil.rmtree(run.folder, ignore_errors=True)


def write_run_files(ctx: Context, spec: RunSpec, run: RunFiles) -> None:
    """Write the run's settings and its gate (open: it goes to wrap-up mode when the watcher says so)."""
    files.write_json(run.settings, run_settings(ctx, spec, run))
    files.write_json(run.gate, gate_state(spec))


def hook_python() -> str:
    """python.exe next to the running interpreter: a hook needs stdout, which pythonw.exe has none of."""
    exe = Path(sys.executable)
    candidate = exe.with_name("python.exe")
    return str(candidate if candidate.exists() else exe)


def rule_path(path: Path | str) -> str:
    """C:\\a\\b -> //c/a/b, the absolute-path form permission rules use (the drive letter in lower case)."""
    p = Path(path).resolve().as_posix()
    return "//" + p[0].lower() + p[2:] if len(p) > 1 and p[1] == ":" else p


def sandbox_deny_write(protected: list[str]) -> list[str]:
    """The run's protected paths as the sandbox's write denials, in Ubuntu's form. A trailing wildcard stands for its
    folder; any other wildcard is left to the gate. Paths that don't exist yet are listed too: the sandbox then refuses
    to create them (checked 2026-12-09, v1's checks\\FINDINGS.md test 8, variant "writes")."""
    out: list[str] = []
    for pat in protected:
        p = pat[:-2] if pat.endswith(("\\*", "/*")) else pat
        if "*" not in p and "?" not in p:
            out.append(wsl.to_linux(Path(p)))
    return out


def env_hook(env_file: str) -> dict[str, Any]:
    """The SessionStart hook that has every Bash command of the run source env_file first."""
    return {"type": "command", "command": "sh", "timeout": 10,
            "args": ["-c", 'if [ -n "$CLAUDE_ENV_FILE" ]; then printf \'%s\\n\' "$1" >> "$CLAUDE_ENV_FILE"; fi', "sh",
                     ". " + shlex.quote(env_file)]}


def run_settings(ctx: Context, spec: RunSpec, run: RunFiles) -> dict[str, Any]:
    """The settings Claude Code is started with (`--settings <run.settings>`): the run's deny and allow rules, no
    memory, and the gate hook on every tool call, pointed at this run's own gate file. A run in Ubuntu also gets
    Claude Code's sandbox (R031), and its hook runs there too, outside the sandbox: Ubuntu's python3 and /mnt/c paths."""
    gate = ctx.code / "hooks" / "gate.py"
    hook: dict[str, Any]
    if spec.ubuntu:
        hook = {"type": "command", "command": "python3", "args": [wsl.to_linux(gate), wsl.to_linux(run.gate)],
                "timeout": 10}
    else:
        hook = {"type": "command", "command": hook_python(), "args": [str(gate), str(run.gate)], "timeout": 10}
    settings: dict[str, Any] = {
        "permissions": {"deny": list(spec.deny), "allow": list(spec.allow)},
        "autoMemoryEnabled": False,
        "hooks": {"PreToolUse": [{"matcher": "*", "hooks": [hook]}]},
    }
    if spec.ubuntu:
        # v1's test 8: the run sees only its own folder (shell and file tools), can't start Windows programs, and
        # reaches only the sites of its network rule.
        settings["permissions"]["blockReadsOutsideWorkingDirectories"] = True
        settings["permissions"]["blockWritesOutsideWorkingDirectories"] = True
        settings["sandbox"] = {
            "enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False,
            "autoAllowBashIfSandboxed": True,
            "network": dict(spec.network) or {"allowedDomains": [], "strictAllowlist": True},
            "filesystem": {"denyWrite": sandbox_deny_write(spec.protected)},
        }
        if spec.env_file:
            settings["hooks"]["SessionStart"] = [{"hooks": [env_hook(spec.env_file)]}]
    return settings


def gate_state(spec: RunSpec) -> dict[str, Any]:
    """The gate file the hook reads (v1's keys): open at the start; the watcher sets "mode" to "wrap_up"."""
    gate: dict[str, Any] = {"mode": "open", "writable": list(spec.writable),
                            "wrap_up_writable": list(spec.wrap_up_writable), "protected": list(spec.protected),
                            "shell_allow": list(spec.shell_allow), "wrap_up_message": spec.wrap_up_message}
    if spec.shell:
        gate["shell"] = "sandboxed"
    return gate


def command(exe: Sequence[str], spec: RunSpec, run: RunFiles, ubuntu: Mapping[str, Any] | None) -> list[str]:
    """The claude command line for a run (the prompt goes in on stdin). `exe` is the program and any leading arguments.
    `ubuntu` is Ubuntu's saved state for a run that starts inside Ubuntu, whose paths are then given in Ubuntu's form
    (R029). A base keeps its transcript (no `--no-session-persistence`); a copy resumes it and forks (R024)."""
    path = wsl.to_linux if spec.ubuntu else str
    flags = [f for f in BASE_FLAGS if not (spec.persist and f == "--no-session-persistence")]
    args = ["-p", *flags, "--permission-mode", "acceptEdits",
            "--settings", path(run.settings), "--tools", ",".join(spec.tools), "--model", spec.model]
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
    return [*exe, *args]


def logged_out(returncode: int | None, result: Mapping[str, Any], stderr: str) -> bool:
    """Whether a run failed because Claude Code isn't logged in (or its login expired)."""
    if returncode in (0, None) and not result.get("is_error"):
        return False
    return bool(wsl.LOGIN_ERROR.search(str(result.get("result") or "")) or wsl.LOGIN_ERROR.search(stderr[-2000:]))


# ---- the process (step 24) ---------------------------------------------------------------------

def child_env(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """The environment of a Claude run: not marked as nested, and marked as started by the runner (the status line hook
    and the gate read IDLE_RUNNER; its name stays v1's, so either version's hooks guard either version's runs)."""
    source = os.environ if env is None else env
    out = {k: v for k, v in source.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
    out["IDLE_RUNNER"] = "1"
    return out


def program(exe: Sequence[str] | None) -> list[str] | None:
    """The program and its leading arguments to start Claude Code on Windows: `exe` when given (its first word must be
    a file or on PATH), else the newest bundled `claude.exe`; None when there is none."""
    if exe is None:
        found = activity.find_claude()
        return None if found is None else [str(found)]
    if not exe or not exe[0]:
        return None
    return list(exe) if Path(exe[0]).is_file() or shutil.which(exe[0]) else None


def kill_tree(pid: int, *, run: Callable[..., Any] = subprocess.run) -> None:
    """End a process and everything it started (`taskkill /T /F`), without a window. Never raises."""
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return
    try:
        run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, timeout=30, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        pass


def number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


class Stream:
    """What the reader threads of one run see of its streams. `lock` guards the shared `Watch` and the fields below."""

    def __init__(self, ctx: Context, spec: RunSpec, run_id: str, started: float, log: TextIO, w: watch.Watch,
                 lock: threading.Lock) -> None:
        self.ctx, self.spec, self.run_id, self.started, self.log, self.w, self.lock = ctx, spec, run_id, started, log, w, lock
        self.result: dict[str, Any] | None = None
        self.sandbox: bool | None = None
        self.session = ""
        self.reached = False            # Claude answered at least once
        self.said = False               # E67: an answer event came (an error message is one too)
        self.answer_model: str | None = None     # the first answer's model
        self.init_model: str | None = None
        self.version: str | None = None
        self.first: float | None = None  # the 5-hour use when this run started (its own first report)
        self.stderr = b""

    def read_stdout(self, pipe: IO[bytes]) -> None:
        """Read the stream line by line (never whole) into the log; a line that fails is skipped, never the reading."""
        try:
            for raw in pipe:
                try:
                    self.line(raw)
                except Exception as err:        # a broken line or a full disk must not stop the pipe being drained
                    self.ctx.log.warning("a line of a run's stream was not handled: %s", type(err).__name__)
        finally:
            self.log.close()

    def read_stderr(self, pipe: IO[bytes]) -> None:
        """Keep only the end of stderr (a few times STDERR_KEPT bytes, so a cut never splits what is kept)."""
        while True:
            chunk = pipe.read(4096)
            if not chunk:
                return
            self.stderr = (self.stderr + chunk)[-4 * STDERR_KEPT:]

    def line(self, raw: bytes) -> None:
        text = raw.decode("utf-8", "replace").strip()
        if not text:
            return
        t = time.time()
        try:
            msg = json.loads(text)
        except (ValueError, RecursionError):
            msg = None
        if not isinstance(msg, dict):
            msg = {"raw": text}
        entry = {"t": round(t - self.started, 2), "msg": msg}
        try:
            line = json.dumps(entry, ensure_ascii=False)
            line.encode("utf-8")
        except UnicodeEncodeError:              # a lone surrogate escape in the text: the ASCII form keeps it
            line = json.dumps(entry)
        self.log.write(line + "\n")
        self.log.flush()
        self.note(msg, t)

    def note(self, msg: dict[str, Any], t: float) -> None:
        kind = msg.get("type")
        if kind in ("rate_limit_event", "assistant"):
            self.reached = True
        if kind == "rate_limit_event":
            new = usage.parse_event(msg, t, f"run:{self.run_id}")
            if new is not None:
                with self.lock:
                    if new.five_hour is not None and self.first is None:
                        self.first = new.five_hour.util
                    self.w.reading = usage.merge(self.w.reading, new)
                try:
                    usage.save(self.ctx.state, new)
                except (files.Locked, OSError) as err:
                    self.ctx.log.warning("a usage reading was not saved: %s", type(err).__name__)
        elif msg.get("subtype") == "init":
            sandbox, session = msg.get("sandbox_enabled"), msg.get("session_id")
            self.sandbox = sandbox if isinstance(sandbox, bool) else None
            self.session = session if isinstance(session, str) else ""
            self.init_model = runs.label(msg.get("model"))
            self.version = runs.label(msg.get("claude_code_version"))
            # The Phase 0 rule: commands only with a sandbox. failIfUnavailable already stops such a run at startup;
            # this is the second guard.
            if self.spec.ubuntu and "Bash" in self.spec.tools and sandbox is not True:
                with self.lock:
                    self.w.no_sandbox = True
        elif kind == "assistant":
            self.said = True
            body = msg.get("message")
            model = runs.label(body.get("model")) if isinstance(body, dict) else None
            if self.answer_model is None and model is not None and model.startswith("claude-"):
                self.answer_model = model
        elif kind == "result":
            self.result = msg
        with self.lock:
            self.w.thinking = watch.thinking_after(self.w.thinking, msg)


    def answered(self) -> str | None:
        """E67: the model that answered: the first answer's, else what the start named; None when nothing answered (no
        answer event, or only an error's)."""
        if self.answer_model is not None:
            return self.answer_model
        failed = bool((self.result or {}).get("is_error"))
        return self.init_model if self.said and not failed else None

    def program_name(self) -> str | None:
        return runs.program("claude", self.version)


def make_run_id(started: float, kind: str) -> str:
    return time.strftime("%Y%m%d-%H%M%S", time.localtime(started)) + "-" + kind


def claim(ctx: Context, run_id: str, log_path: Path) -> tuple[RunFiles, TextIO] | None:
    """The run's files folder and its new log, or None when another run has the id (its folder or log exists). Anything
    else that goes wrong leaves nothing of the run behind and is raised."""
    try:
        rf = run_files(ctx, run_id)
    except FileExistsError:
        return None
    try:
        return rf, files.open_log(log_path)
    except BaseException as err:
        remove_run_files(rf)
        if isinstance(err, FileExistsError):
            return None
        raise


def next_second() -> None:
    time.sleep(1.0 - time.time() % 1.0 + 0.01)


class Refused(Exception):
    """A run that can't get its own files: the stop to report and the id it was refused under."""

    def __init__(self, stop: str, run_id: str) -> None:
        super().__init__(stop)
        self.stop, self.run_id = stop, run_id


@dataclass(frozen=True)
class Claimed:
    """A run's id, log and files, all new: nobody else has them (`started` may be later than first asked)."""
    started: float
    run_id: str
    log_path: Path
    files: RunFiles
    log: TextIO


def claim_run(ctx: Context, kind: str, started: float) -> Claimed:
    """Take a free run id (`<second>-<kind>`) with its files folder and log. A clash with another run waits for the
    next second's id, at most `ID_TRIES` ids in all (call 14); the stop of a `Refused` is then `NO_ID`. Shared by
    Claude's runs and agy's: both are `YYYYMMDD-HHMMSS-<kind>`."""
    run_id = make_run_id(started, kind)
    for attempt in range(ID_TRIES):
        run_id = make_run_id(started, kind)
        log_path = ctx.logs / time.strftime("%Y-%m-%d", time.localtime(started)) / f"{run_id}.jsonl"
        try:
            claimed = claim(ctx, run_id, log_path)
        except ValueError as err:
            raise Refused(f"error: {err}", run_id) from err
        except OSError as err:
            raise Refused(f"error: the run's files could not be made ({type(err).__name__})", run_id) from err
        if claimed is not None:
            return Claimed(started, run_id, log_path, claimed[0], claimed[1])
        if attempt == ID_TRIES - 1:
            break
        next_second()
        started = time.time()
    raise Refused(NO_ID, run_id)


def feed(proc: subprocess.Popen[bytes], prompt: str) -> None:
    """Put the prompt in on stdin (in its own thread, so a process that never reads it can still be watched and killed)."""
    try:
        if proc.stdin is not None:
            proc.stdin.write(prompt.encode("utf-8", "replace"))
            proc.stdin.close()
    except (OSError, ValueError):               # the process already ended: its exit says why
        pass


def asked_to_stop(rf: RunFiles) -> str | None:
    """Why the run was asked to stop: the words of the stop file in its own files (`runs.stop_live`), or None. A file
    that is there and can't be read is a stop too."""
    try:
        words = files.read_bytes(rf.folder / runs.STOP_FILE).decode("utf-8").strip()
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError):
        return STOP_UNREADABLE
    return words or STOP_UNSAID


def stopped_late(rf: RunFiles, stop: str) -> str:
    """How the run ended, looked at once more after it is off the record as going (nobody writes it a stop file from
    then on) and before its files go: asked to stop while it was ending, it ends as `watch.tick` would have ended it."""
    asked = asked_to_stop(rf)
    return stop if asked is None or stop.startswith(watch.KILLED) else watch.KILLED + asked


def stop_process(proc: subprocess.Popen[bytes]) -> None:
    """Make sure the process is gone: wait for it, and if it won't go, kill it harder."""
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=10)


def run(ctx: Context, spec: RunSpec, cfg: Mapping[str, Any], *, before: Reading | None,
        exe: Sequence[str] | None = None, ubuntu: Mapping[str, Any] | None = None, watch_user: bool = True,
        test_wrap_after: float | None = None, test_kill_after: float | None = None,
        popen: Callable[..., subprocess.Popen[bytes]] = subprocess.Popen, poll: float = 2.0,
        last_activity: Callable[[], float | None] | None = None,
        still: Callable[[], str | None] | None = None) -> RunResult:
    """Run and watch (v1's `claude_run.run`). `cfg` is the config the pass gives; `before` the reading the decision used.
    `test_wrap_after` and `test_kill_after` (seconds) force a wrap-up or a kill, for testing.

    A run that can't start (no program, Ubuntu not ready, no free run id, a process that won't start) ends with an
    "error:" stop before anything of it is left behind; those are not tries of the task.

    `still` is asked once more when the run is on record as going and before it gets its prompt: a reason ends it
    ("killed: <reason>") with nothing sent. So what the user changed on the way here is seen by one side or the other:
    by this look, or by whoever changed it finding the run and leaving it a stop file. The file is looked for right
    before the prompt is given, while the run works, and once more when it has ended."""
    started = time.time()
    five_before = before.five_hour.util if before is not None and before.five_hour is not None else None

    def refused(why: str, run_id: str) -> RunResult:
        return RunResult(run_id, why, started, time.time(), usage_before=five_before, ubuntu=spec.ubuntu)

    first_id = make_run_id(started, spec.kind)
    state: Mapping[str, Any] | None = None
    exe_list: list[str] = []
    if spec.ubuntu:
        state = ubuntu if ubuntu is not None else wsl.status(ctx, ctx.clock())
        if state.get("ready") is not True:
            return refused(f"{watch.UNREACHED}: Ubuntu isn't ready ({state.get('why')})", first_id)
    else:
        found = program(exe)
        if found is None:
            return refused(NO_CLAUDE, first_id)
        exe_list = found

    # The run's own files: a clash with another run's folder or log waits for the next second's id (call 14).
    try:
        claimed = claim_run(ctx, spec.kind, started)
    except Refused as err:
        return refused(err.stop, err.run_id)
    started, run_id, log_path, rf, log = claimed.started, claimed.run_id, claimed.log_path, claimed.files, claimed.log

    def abandon() -> None:
        log.close()
        try:
            files.unlink(log_path)
        except OSError:
            pass
        remove_run_files(rf)

    try:
        write_run_files(ctx, spec, rf)
        cmd = command(exe_list, spec, rf, state)
    except ValueError as err:                       # Claude's place in Ubuntu isn't known
        abandon()
        return refused(f"{watch.UNREACHED}: Ubuntu isn't ready ({err})", run_id)
    except OSError as err:
        abandon()
        return refused(f"error: the run's files could not be written ({type(err).__name__})", run_id)
    try:
        proc = popen(cmd, cwd=spec.cwd, env=child_env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE, creationflags=NO_WINDOW)
    except OSError as err:
        abandon()
        return refused(f"error: Claude Code could not be started ({err.strerror or type(err).__name__})", run_id)
    out, err_pipe = proc.stdout, proc.stderr
    if out is None or err_pipe is None:
        kill_tree(proc.pid)
        abandon()
        return refused("error: Claude Code could not be started (no pipes)", run_id)

    lim = watch.limits(cfg)
    w = watch.Watch(started=started, reading=before)
    lock = threading.Lock()
    stream = Stream(ctx, spec, run_id, started, log, w, lock)
    gate = gate_state(spec)
    activity_of = last_activity if last_activity is not None else (lambda: activity.last_activity(ctx))
    threads = [threading.Thread(target=stream.read_stdout, args=(out,), daemon=True),
               threading.Thread(target=stream.read_stderr, args=(err_pipe,), daemon=True)]

    def stop_now() -> None:
        kill_tree(proc.pid)
        if state is not None:
            wsl.stop_runs(state, wsl.to_linux(rf.settings))

    try:
        runs.write_current(ctx, spec.lane, {
            "cost_key": spec.kind, **spec.meta, "run_id": run_id, "kind": spec.kind, "log": str(log_path),
            "started": started, "cwd": str(spec.cwd), "reads": [str(spec.cwd), *map(str, spec.add_dirs)],
            "model": spec.model, "effort": spec.effort, "pid": proc.pid,
            "max_thinking_tokens": lim.max_thinking_tokens, "lane": spec.lane})
        why = still() if still is not None else None
        why = asked_to_stop(rf) if why is None else why
        if why is None:
            threads.append(threading.Thread(target=feed, args=(proc, spec.prompt), daemon=True))
        else:
            w.stop = watch.KILLED + why
            stop_now()
        for thread in threads:
            thread.start()
        while why is None:
            try:
                proc.wait(timeout=poll)
                break
            except subprocess.TimeoutExpired:
                pass
            now = time.time()
            active = False
            if watch_user and w.wrap_started is None:
                try:
                    active = (activity_of() or 0) > started
                except OSError:
                    active = False
            with lock:
                action = watch.tick(lim, w, now, user_active=active, paused=(ctx.data / "PAUSE").exists(),
                                    test_wrap_after=test_wrap_after, test_kill_after=test_kill_after,
                                    stop_reason=asked_to_stop(rf))
            if action == "kill":
                stop_now()
                break
            if action == "wrap":
                gate["mode"] = "wrap_up"
                files.write_json(rf.gate, gate)
        stop_process(proc)
        for thread in threads:
            thread.join(timeout=10)
        runs.clear_current(ctx, spec.lane, run_id)
        with lock:
            w.stop = stopped_late(rf, w.stop)
    finally:
        if threads[0].ident is None:
            log.close()                             # the reader never started: nobody else will
        if proc.poll() is None:                     # a crash of the runner: nothing of the run may go on
            kill_tree(proc.pid)
            try:
                proc.kill()
            except OSError:
                pass
        for pipe in (proc.stdin, out, err_pipe):     # a pipe a thread still reads is left to it
            if pipe is not None and not any(th.is_alive() for th in threads):
                try:
                    pipe.close()
                except OSError:
                    pass
        remove_run_files(rf)

    with lock:
        stop, reading = w.stop, w.reading
    result: dict[str, Any] = stream.result or {}
    stderr = stream.stderr.decode("utf-8", "replace")
    if spec.ubuntu and stop == "finished" and logged_out(proc.returncode, result, stderr):
        wsl.login_failed(ctx, ctx.clock())         # Ubuntu counts as not ready until you log in again
        stop = f"{watch.UNREACHED}: Claude Code's login in Ubuntu has expired. {wsl.LOGIN_HELP}"
    stop = watch.net_stop(stop, stream.reached, proc.returncode, result, stderr)
    # The run's own first report is a truer "before" than the decision's reading, which can be minutes old (and include
    # the user's own use since then).
    five_after = reading.five_hour.util if reading is not None and reading.five_hour is not None else None
    denials, cost = result.get("permission_denials"), number(result.get("total_cost_usd"))
    session = result.get("session_id")
    return RunResult(
        run_id, stop, started, time.time(), proc.returncode, stream.first if stream.first is not None else five_before,
        five_after, str(result.get("result") or ""), list(denials) if isinstance(denials, list) else [], str(log_path),
        stream.sandbox, cost, stderr[-STDERR_KEPT:], session if isinstance(session, str) and session else stream.session,
        spec.ubuntu, bash_commands(log_path) if "Bash" in spec.tools else [],
        model_id=None if stop.startswith(runs.UNREACHED) else stream.answered(), program=stream.program_name())


# ---- what a run ran ----------------------------------------------------------------------------

def command_record(commands: list[dict[str, Any]], keep: int = 30, width: int = 200) -> dict[str, Any] | None:
    """What a run record keeps of the commands: how many ran, how many ended with an error (a failing test counts), and
    the last `keep` of them, each cut to `width` characters (the last one "…"). None when nothing ran."""
    if not commands:
        return None
    width = max(width, 1)

    def clip(text: str) -> str:
        return text if len(text) <= width else text[:width - 1] + "…"

    return {"ran": len(commands), "failed": sum(c.get("ok") is False for c in commands),
            "last": [{"cmd": clip(str(c.get("cmd", ""))), "ok": c.get("ok")} for c in (commands[-keep:] if keep > 0 else [])]}


def bash_commands(log: Path) -> list[dict[str, Any]]:
    """The Bash commands a run ran, in order, from its log rather than from what it says it ran: {"cmd": the command,
    "ok": True if it ended without an error, False if it failed or was refused, None if it never finished}. Other tools,
    plain-string messages and lines that aren't JSON are ignored; a missing log gives none."""
    try:
        lines = Path(log).read_bytes().decode("utf-8", "replace").splitlines()
    except OSError:
        return []
    uses: dict[str, dict[str, Any]] = {}
    out: list[dict[str, Any]] = []
    for line in lines:
        try:
            entry = json.loads(line)
        except (ValueError, RecursionError):
            continue
        msg = entry.get("msg") if isinstance(entry, dict) else None
        body = msg.get("message") if isinstance(msg, dict) else None
        content = body.get("content") if isinstance(body, dict) else None
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use" and block.get("name") == "Bash":
                given = block.get("input")
                item: dict[str, Any] = {"cmd": str(given.get("command", "")) if isinstance(given, dict) else "", "ok": None}
                if isinstance(block.get("id"), str):
                    uses[block["id"]] = item
                out.append(item)
            elif block.get("type") == "tool_result":
                use = block.get("tool_use_id")
                if isinstance(use, str) and use in uses:
                    uses[use]["ok"] = not block.get("is_error")
    return out


# ---- the probe ---------------------------------------------------------------------------------

def probe(ctx: Context, *, exe: Sequence[str] | None = None,
          popen: Callable[..., subprocess.Popen[bytes]] = subprocess.Popen) -> tuple[Reading | None, str]:
    """One minimal request (the probe model, Haiku) to get a fresh usage reading. Returns (reading, error)."""
    found = program(exe)
    if found is None:
        return None, "no claude.exe under .vscode\\extensions"
    models = ctx.config.get("models")
    model = models.get("probe") if isinstance(models, Mapping) else None
    ctx.state.mkdir(parents=True, exist_ok=True)
    cmd = [*found, "-p", "Reply with just OK.", *BASE_FLAGS, "--model", model if isinstance(model, str) else "haiku",
           "--tools", ""]
    try:
        proc = popen(cmd, cwd=ctx.state, env=child_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE, creationflags=NO_WINDOW)
        stdout, stderr = proc.communicate(timeout=120)
    except subprocess.TimeoutExpired:
        kill_tree(proc.pid)
        try:
            proc.kill()
        except OSError:
            pass
        return None, "the probe timed out"
    except OSError as err:
        return None, f"the probe could not be started ({err.strerror or type(err).__name__})"
    reading: Reading | None = None
    now = ctx.clock()
    for raw in stdout.decode("utf-8", "replace").splitlines():
        try:
            msg = json.loads(raw)
        except (ValueError, RecursionError):
            continue
        new = usage.parse_event(msg, now, "probe")
        if new is not None:
            reading = usage.merge(reading, new)
    if reading is None:
        err_text = stderr.decode("utf-8", "replace").strip()[-300:]
        return None, (f"the probe returned no usage reading (exit {proc.returncode})"
                      f"{': ' + err_text if err_text else ''}")
    return reading, ""
