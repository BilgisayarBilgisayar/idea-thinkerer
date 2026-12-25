"""Runs in Ubuntu (WSL2), where Claude Code's sandbox works (SPEC 6): the first part (G3 brief, step 19).

On Windows, Claude Code runs commands unsandboxed, so idle runs there get no shell. Inside Ubuntu the sandbox shows a
run only its own folder. The engine stays on Windows and starts such a run through `wsl.exe`; a run's folder is the same
Windows folder, which Ubuntu sees under `/mnt`. This part knows the paths, the one way a script goes in, the command line
that starts Claude Code there, how a run is stopped and where Ubuntu keeps its transcripts. The second part (step 24) is
the readiness check: whether Ubuntu has what a run needs, saved in `state\\ubuntu.json` so the pages and STATUS.md can say
why without starting Ubuntu themselves. Model: v1's `wsl.py`.

`ubuntu.json` is a cache (brief, call 2): a broken file reads as `{}` and the next check overwrites it, and a `login`,
`checked` or `login_failed` that isn't a finite time reads as missing (RECIPE 8.1).

Nothing here is called by the tests for real: `run` is a parameter, replaced by a fake.
"""
from __future__ import annotations

import math
import re
import subprocess
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..store import files, runs
from ..store.runs import LATEST

if TYPE_CHECKING:
    from ..context import Context

DEFAULT_DISTRO = "Ubuntu-24.04"
CHECK_EVERY = 10 * 60          # seconds a "ready" answer is trusted
RECHECK_NOT_READY = 2 * 60     # and a "not ready" one

# The open internet rule: "*" opens every site. Each app's own rule comes from its rules.network (SPEC 6).
NETWORK_OPEN = {"allowedDomains": ["*"]}

# What a run says when Claude Code in Ubuntu is logged out or its login expired (v1's; used by step 23).
LOGIN_ERROR = re.compile(r"(?i)please run /login|not logged in|invalid api key|oauth token (?:has )?expired|"
                         r"authentication_error|login (?:has )?expired")

EXPIRED = "Claude Code's login in Ubuntu has expired"

LOGIN_HELP = ("Log in again: open the Ubuntu app (or run `wsl` in a terminal), type `claude`, follow the "
              "login link, then type `/exit`.")

CHECK_SCRIPT = r"""
printf 'home=%s\n' "$HOME"
[ -x "$HOME/.local/bin/claude" ] && echo claude=yes
command -v bwrap >/dev/null && echo bwrap=yes
command -v socat >/dev/null && echo socat=yes
command -v python3 >/dev/null && echo python3=yes
[ -f "$HOME/.claude/.credentials.json" ] && printf 'login=%s\n' "$(stat -c %Y "$HOME/.claude/.credentials.json")"
[ -x "$HOME/.local/bin/agy" ] && echo agy=yes
[ -x "$HOME/.local/bin/agy" ] && printf 'agy_version=%s\n' "$(timeout 20 "$HOME/.local/bin/agy" --version </dev/null 2>/dev/null | head -n 1 | head -c 100)"
true
"""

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
    return launch(st, cwd, claude, args)


def launch(st: Mapping[str, Any], cwd: Path, program: str, args: list[str]) -> list[str]:
    """The command line that starts `program` (a path inside Ubuntu, or a name on its PATH) there in `cwd` (a Windows
    path), in the distribution `st` names."""
    return ["wsl.exe", "-d", _name(st.get("distro")) or DEFAULT_DISTRO, "--cd", to_linux(cwd), "-e", program, *args]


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


def home_path(st: Mapping[str, Any], *parts: str) -> Path | None:
    """A place under Ubuntu's home, as Windows sees it (`\\\\wsl.localhost\\<distro>\\...`); None if its home isn't known."""
    home = st.get("home")
    if not isinstance(home, str) or not home.startswith("/"):
        return None
    return Path(rf"\\wsl.localhost\{_name(st.get('distro')) or DEFAULT_DISTRO}") / home.strip("/") / Path(*parts)


def transcripts_root(st: Mapping[str, Any]) -> Path | None:
    """Where Claude Code in Ubuntu keeps its transcripts, as Windows sees it (None if Ubuntu's home isn't known)."""
    return home_path(st, ".claude", "projects")


# ---- the readiness check (state\\ubuntu.json) ----------------------------------------------------

def _time(value: Any) -> float | None:
    """A time from a file or from the check script: a finite number (not a bool or text) in (0, LATEST], else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) and 0 < number <= LATEST else None


def _login(found: Mapping[str, str]) -> float | None:
    """When Claude Code's login in Ubuntu was made (its credentials file's time), or None for none or a bad one."""
    try:
        return _time(float(found["login"]))
    except (KeyError, ValueError, TypeError):
        return None


def parse_check(out: str) -> dict[str, str]:
    """The check script's `key=value` lines as a dict (a line without "=" is ignored; the last of a key wins)."""
    return dict(line.rstrip("\r").split("=", 1) for line in out.splitlines() if "=" in line)


def verdict(found: Mapping[str, str], last: Mapping[str, Any] | None = None) -> tuple[bool, str]:
    """(ready, why not) from the check script's answers, v1's reasons in v1's order. A login that isn't a finite time
    counts as no login; one at or before the time of the last refused run counts as expired (until a newer login)."""
    home = found.get("home")
    if not isinstance(home, str) or not home.startswith("/"):
        return False, "Ubuntu didn't start"
    if found.get("claude") != "yes":
        return False, "Claude Code isn't installed in Ubuntu"
    if found.get("bwrap") != "yes" or found.get("socat") != "yes":
        return False, "the sandbox's tools (bubblewrap and socat) are missing in Ubuntu"
    if found.get("python3") != "yes":
        return False, "python3 is missing in Ubuntu (the run gate needs it)"
    login = _login(found)
    if login is None:
        return False, "Claude Code in Ubuntu isn't logged in"
    failed = _time((last or {}).get("login_failed"))
    if failed is not None and login <= failed:         # no new login since a run was refused
        return False, EXPIRED
    return True, ""


def state_path(ctx: Context) -> Path:
    return ctx.state / "ubuntu.json"


def cached(ctx: Context) -> dict[str, Any]:
    """The last answer without looking again (for the pages and STATUS.md). `{}` when the file is missing or broken;
    a `login`, `checked` or `login_failed` that isn't a finite time is left out (a missing one)."""
    saved = files.read_json(state_path(ctx), {})
    for key in ("login", "checked", "login_failed"):
        if saved.get(key) is not None and _time(saved[key]) is None:
            del saved[key]
    return dict(saved)


def _text(value: Any) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return value if isinstance(value, str) else ""


def check(ctx: Context, now: float, *, run: Callable[..., Any] = subprocess.run) -> dict[str, Any]:
    """Look inside Ubuntu now and save the answer to `state\\ubuntu.json`. A wsl.exe that is missing, that can't be
    started or that takes too long is a "not ready" answer with its reason, never an error. `agy` is the path of Ubuntu's
    own agy (the one an agy run there starts), or "" without one; it doesn't change `ready`, which is about Claude's runs
    (G3 check S4: the pass checks it before an agy run in Ubuntu)."""
    try:
        p = bash(CHECK_SCRIPT, ctx.config, timeout=90, run=run)
        found = parse_check(_text(p.stdout))
        error = _text(p.stderr).strip().replace("\x00", "")
    except FileNotFoundError:
        found, error = {}, "wsl.exe not found"
    except subprocess.TimeoutExpired:
        found, error = {}, "Ubuntu took too long to start"
    except (OSError, subprocess.SubprocessError) as err:
        found, error = {}, f"wsl.exe could not be run ({type(err).__name__})"
    with ctx.lock("ubuntu"):
        last = cached(ctx)
        ready, why = verdict(found, last)
        if not ready and not found.get("home"):
            why = "WSL isn't installed" if error == "wsl.exe not found" else f"{why}: {error[-200:]}".rstrip(": ")
        home = found.get("home", "")
        state: dict[str, Any] = {"ready": ready, "why": why, "checked": now, "distro": distro(ctx.config),
                                 "home": home, "claude": f"{home}/.local/bin/claude" if home else "",
                                 "agy": f"{home}/.local/bin/agy" if home and found.get("agy") == "yes" else "",
                                 "login": _login(found)}
        version = runs.label(found.get("agy_version", "").strip())
        if state["agy"] and version:
            state["agy_version"] = version                          # E67: for an agy run's record
        if last.get("login_failed") and not ready and why.endswith("expired"):
            state["login_failed"] = last["login_failed"]
        files.write_json(state_path(ctx), state)
    return state


def status(ctx: Context, now: float, *, fresh: bool = False,
           run: Callable[..., Any] = subprocess.run) -> dict[str, Any]:
    """The cached answer while it is recent enough (CHECK_EVERY when ready, RECHECK_NOT_READY when not), else a new
    check. A saved time in the future, or none, is not recent."""
    saved = cached(ctx)
    checked = _time(saved.get("checked"))
    if not fresh and saved and checked is not None and saved.get("distro") == distro(ctx.config):
        age = now - checked
        if 0 <= age < (CHECK_EVERY if saved.get("ready") is True else RECHECK_NOT_READY):
            return saved
    return check(ctx, now, run=run)


def login_failed(ctx: Context, now: float) -> None:
    """A run was refused for its login: Ubuntu counts as not ready until a newer login."""
    with ctx.lock("ubuntu"):
        saved = cached(ctx)
        saved.update({"ready": False, "why": EXPIRED, "login_failed": now, "checked": now})
        files.write_json(state_path(ctx), saved)
