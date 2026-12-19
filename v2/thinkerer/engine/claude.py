"""A Claude run, the first part: its files (G3 brief, step 23; SPEC 4.3, 6).

Each run has its own settings file and gate file, under `<data>\\state\\run-files\\<run_id>\\`, since two lanes run at
once (the main run and a reply). This part makes them: the settings that Claude Code is started with (`--settings`),
the gate's state (the rules `hooks\\gate.py` reads), the command line, and the one test of a logged-out run. Step 24
adds the process itself. Model: v1's `claude_run.py`, whose flags, rules and sentences are kept exactly.

Nothing here starts a process. Files are written through `store.files`.
"""
from __future__ import annotations

import shlex
import shutil
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..store import files
from . import wsl
from .phases import RunSpec

if TYPE_CHECKING:
    from ..context import Context

# Flags confirmed in Phase 0 of v1 (checks\FINDINGS.md): no user/project settings or skills, file tools confined to the
# working folder, no connectors, anything not allowed is denied, no /resume clutter.
BASE_FLAGS = ["--output-format", "stream-json", "--verbose", "--restricted", "--strict-mcp-config",
              "--permission-prompts", "none", "--no-session-persistence"]

RUN_FILES = "run-files"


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
