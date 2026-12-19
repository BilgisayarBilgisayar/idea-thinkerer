"""Runs in Ubuntu (WSL2), where Claude Code's sandbox works (SPEC 6): the first part (G3 brief, step 19).

On Windows, Claude Code runs commands unsandboxed, so idle runs there get no shell. Inside Ubuntu the sandbox shows a
run only its own folder. The engine stays on Windows and starts such a run through `wsl.exe`; a run's folder is the same
Windows folder, which Ubuntu sees under `/mnt`. This part knows the paths, the one way a script goes in, the command line
that starts Claude Code there, how a run is stopped and where Ubuntu keeps its transcripts. Step 24 adds the readiness
check (`state\\ubuntu.json`). Model: v1's `wsl.py`.

Nothing here is called by the tests for real: `run` is a parameter, replaced by a fake.
"""
from __future__ import annotations

import re
import subprocess
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

DEFAULT_DISTRO = "Ubuntu-24.04"

# The open internet rule: "*" opens every site. Each app's own rule comes from its rules.network (SPEC 6).
NETWORK_OPEN = {"allowedDomains": ["*"]}

# What a run says when Claude Code in Ubuntu is logged out or its login expired (v1's; used by step 23).
LOGIN_ERROR = re.compile(r"(?i)please run /login|not logged in|invalid api key|oauth token (?:has )?expired|"
                         r"authentication_error|login (?:has )?expired")

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)      # no console flashes up on Windows
_DRIVE = re.compile(r"^([A-Za-z]):(/.*)?$")
_BAD_NAME = re.compile(r"[\x00-\x1f\x7f]")


def _name(value: Any) -> str | None:
    """A distro or user name wsl.exe can be given as one argument: text, not blank, no control characters, and not
    starting with "-" (it would be read as an option); else None."""
    if not isinstance(value, str):
        return None
    name = value.strip()
    if not name or name.startswith("-") or _BAD_NAME.search(name):
        return None
    return name


def distro(cfg: Mapping[str, Any] | None) -> str:
    """The Ubuntu distribution: `[ubuntu] distro` of the config, else Ubuntu-24.04."""
    table = (cfg or {}).get("ubuntu")
    return (_name(table.get("distro")) if isinstance(table, Mapping) else None) or DEFAULT_DISTRO


def to_linux(path: Path | str) -> str:
    """C:\\a\\b -> /mnt/c/a/b: how Ubuntu sees a Windows path. Other paths are returned as they are (with "/")."""
    text = str(path).replace("\\", "/")
    m = _DRIVE.match(text)
    return f"/mnt/{m.group(1).lower()}{m.group(2) or ''}" if m else text


def bash(script: str, cfg: Mapping[str, Any] | None, *, user: str | None = None, timeout: float = 120,
         run: Callable[..., subprocess.CompletedProcess[bytes]] = subprocess.run) -> subprocess.CompletedProcess[bytes]:
    """Run a bash script inside Ubuntu. The script goes in on stdin: nothing to quote (CLAUDE.md: a script, not an
    inline command). `user` is "root" for root work; a name that wsl.exe could read as an option is refused."""
    who = None if user is None else _name(user)
    if user is not None and who is None:
        raise ValueError(f"bad Ubuntu user: {user!r}")
    cmd = ["wsl.exe", "-d", distro(cfg)] + (["-u", who] if who else []) + ["-e", "bash", "-s"]
    return run(cmd, input=script.encode("utf-8"), capture_output=True, timeout=timeout, creationflags=_NO_WINDOW)


def command(st: Mapping[str, Any], cwd: Path, args: list[str]) -> list[str]:
    """The command line that starts Claude Code inside Ubuntu in `cwd` (a Windows path). `st` is Ubuntu's saved
    state: its `distro` and the `claude` path inside Ubuntu."""
    claude = st.get("claude")
    if not isinstance(claude, str) or not claude.startswith("/"):
        raise ValueError("Claude Code's place in Ubuntu isn't known yet")
    return ["wsl.exe", "-d", _name(st.get("distro")) or DEFAULT_DISTRO, "--cd", to_linux(cwd), "-e", claude, *args]


def stop_runs(st: Mapping[str, Any], marker: str, *, run: Callable[..., Any] = subprocess.run) -> None:
    """End any claude process in Ubuntu whose command line holds `marker` (the run's settings path). Stopping
    wsl.exe already ends it (checked 2026-12-09); this is the second guard. Never raises."""
    if not marker:
        return                                  # an empty marker would match every process
    cmd = ["wsl.exe", "-d", _name(st.get("distro")) or DEFAULT_DISTRO, "-e", "pkill", "-f", "--", marker]
    try:
        run(cmd, capture_output=True, timeout=30, creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        pass


def transcripts_root(st: Mapping[str, Any]) -> Path | None:
    """Where Claude Code in Ubuntu keeps its transcripts, as Windows sees it (None if Ubuntu's home isn't known)."""
    home = st.get("home")
    if not isinstance(home, str) or not home.startswith("/"):
        return None
    return Path(rf"\\wsl.localhost\{_name(st.get('distro')) or DEFAULT_DISTRO}") / home.strip("/") / ".claude" / "projects"
