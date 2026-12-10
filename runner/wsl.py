"""Runs in Ubuntu (WSL2), where Claude Code's sandbox works (SPEC.md section 6; phase0\\FINDINGS.md test 8).

On Windows, Claude Code runs commands unsandboxed, so idle runs there get no shell. Inside Ubuntu the
sandbox shows a run only its own folder, blocks Windows programs and limits the internet to the
project's rule. The runner stays on Windows and starts such a run through wsl.exe; the run's folder
is the same lab folder, which Ubuntu sees under /mnt/c.

Whether Ubuntu is ready is checked with one small script (no Claude involved) and cached in
state\\ubuntu.json, so the web UI and STATUS.md can say why without starting Ubuntu themselves.
"""
from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path

from common import NOWIN, STATE, read_json, write_json

STATE_FILE = STATE / "ubuntu.json"
CHECK_EVERY = 10 * 60          # seconds a "ready" answer is trusted
RECHECK_NOT_READY = 2 * 60     # and a "not ready" one
DEFAULT_DISTRO = "Ubuntu-24.04"

# The two internet rules (decided 2026-12-09): open for normal projects, package downloads only for
# strict-privacy ones. "*" opens every site (test 8; the docs don't mention it).
NETWORK_OPEN = {"allowedDomains": ["*"]}
PACKAGE_HOSTS = ["pypi.org", "files.pythonhosted.org", "registry.npmjs.org"]
NETWORK_PACKAGES = {"allowedDomains": PACKAGE_HOSTS, "strictAllowlist": True}

# What a run says when Claude Code in Ubuntu is logged out or its login expired.
LOGIN_ERROR = re.compile(r"(?i)please run /login|not logged in|invalid api key|oauth token (?:has )?expired|"
                         r"authentication_error|login (?:has )?expired")

CHECK_SCRIPT = r"""
printf 'home=%s\n' "$HOME"
[ -x "$HOME/.local/bin/claude" ] && echo claude=yes
command -v bwrap >/dev/null && echo bwrap=yes
command -v socat >/dev/null && echo socat=yes
command -v python3 >/dev/null && echo python3=yes
[ -f "$HOME/.claude/.credentials.json" ] && printf 'login=%s\n' "$(stat -c %Y "$HOME/.claude/.credentials.json")"
true
"""


def distro(cfg: dict | None) -> str:
    return ((cfg or {}).get("ubuntu") or {}).get("distro") or DEFAULT_DISTRO


def network_for(privacy: str | None) -> dict:
    return dict(NETWORK_PACKAGES if privacy == "strict" else NETWORK_OPEN)


def to_linux(path: Path | str) -> str:
    """C:\\a\\b -> /mnt/c/a/b: how Ubuntu sees a Windows path. Other paths are returned as they are."""
    p = str(path).replace("\\", "/")
    m = re.match(r"^([A-Za-z]):(/.*)?$", p)
    return f"/mnt/{m.group(1).lower()}{m.group(2) or ''}" if m else p


def to_windows(path: str) -> str:
    """/mnt/c/a/b -> C:\\a\\b. Other paths are returned as they are."""
    m = re.match(r"^/mnt/([A-Za-z])(/.*)?$", path)
    return m.group(1).upper() + ":" + (m.group(2) or "/").replace("/", "\\") if m else path


def wsl_bash(script: str, cfg: dict | None = None, user: str | None = None,
             timeout: float = 120) -> subprocess.CompletedProcess:
    """Run a bash script inside Ubuntu. The script goes in on stdin: nothing to quote."""
    cmd = ["wsl.exe", "-d", distro(cfg)] + (["-u", user] if user else []) + ["-e", "bash", "-s"]
    return subprocess.run(cmd, input=script.encode(), capture_output=True, timeout=timeout,
                          creationflags=NOWIN)


def parse_check(out: str) -> dict:
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)


def verdict(found: dict, last: dict | None = None) -> tuple[bool, str]:
    """(ready, why not) from the check script's answers."""
    if not found.get("home", "").startswith("/"):
        return False, "Ubuntu didn't start"
    if found.get("claude") != "yes":
        return False, "Claude Code isn't installed in Ubuntu"
    if found.get("bwrap") != "yes" or found.get("socat") != "yes":
        return False, "the sandbox's tools (bubblewrap and socat) are missing in Ubuntu"
    if found.get("python3") != "yes":
        return False, "python3 is missing in Ubuntu (the run gate needs it)"
    if "login" not in found:
        return False, "Claude Code in Ubuntu isn't logged in"
    failed = (last or {}).get("login_failed")
    if failed and float(found["login"]) <= failed:     # no new login since a run was refused
        return False, "Claude Code's login in Ubuntu has expired"
    return True, ""


def check(cfg: dict | None = None, now: float | None = None) -> dict:
    """Look inside Ubuntu now and save the answer to state\\ubuntu.json."""
    now = time.time() if now is None else now
    last = read_json(STATE_FILE, {})
    try:
        p = wsl_bash(CHECK_SCRIPT, cfg, timeout=90)
        found = parse_check(p.stdout.decode("utf-8", "replace"))
        error = p.stderr.decode("utf-8", "replace").strip().replace("\x00", "")
    except FileNotFoundError:
        found, error = {}, "wsl.exe not found"
    except subprocess.TimeoutExpired:
        found, error = {}, "Ubuntu took too long to start"
    ready, why = verdict(found, last)
    if not ready and not found.get("home"):
        why = "WSL isn't installed" if error == "wsl.exe not found" else f"{why}: {error[-200:]}".rstrip(": ")
    home = found.get("home", "")
    state = {"ready": ready, "why": why, "checked": now, "distro": distro(cfg), "home": home,
             "claude": f"{home}/.local/bin/claude" if home else "",
             "login": float(found["login"]) if "login" in found else None}
    if last.get("login_failed") and not ready and why.endswith("expired"):
        state["login_failed"] = last["login_failed"]
    write_json(STATE_FILE, state)
    return state


def status(cfg: dict | None = None, now: float | None = None, fresh: bool = False) -> dict:
    """The cached answer while it's recent enough, else a new check."""
    now = time.time() if now is None else now
    st = read_json(STATE_FILE, {})
    age = now - st.get("checked", 0)
    if not fresh and st and st.get("distro") == distro(cfg) and age < (CHECK_EVERY if st.get("ready")
                                                                          else RECHECK_NOT_READY):
        return st
    return check(cfg, now)


def cached() -> dict:
    """The last answer without looking again (for the web UI and STATUS.md)."""
    return read_json(STATE_FILE, {})


def login_failed(now: float | None = None) -> None:
    """A run was refused for its login: Ubuntu counts as not ready until you log in again."""
    st = read_json(STATE_FILE, {})
    st.update({"ready": False, "why": "Claude Code's login in Ubuntu has expired",
               "login_failed": time.time() if now is None else now, "checked": time.time()})
    write_json(STATE_FILE, st)


LOGIN_HELP = ("Log in again: open the Ubuntu app (or run `wsl` in a terminal), type `claude`, follow the "
              "login link, then type `/exit`.")


def command(st: dict, cwd: Path, args: list[str]) -> list[str]:
    """The command line that starts claude inside Ubuntu in cwd (a Windows path)."""
    return ["wsl.exe", "-d", st.get("distro") or DEFAULT_DISTRO, "--cd", to_linux(cwd), "-e", st["claude"], *args]


def stop_runs(st: dict, marker: str) -> None:
    """End any claude process in Ubuntu whose command line holds marker (the run's settings path).
    Stopping wsl.exe already ends it (checked 2026-12-09); this is the second guard."""
    try:
        subprocess.run(["wsl.exe", "-d", st.get("distro") or DEFAULT_DISTRO, "-e", "pkill", "-f", "--", marker],
                       capture_output=True, timeout=30, creationflags=NOWIN)
    except (OSError, subprocess.TimeoutExpired):
        pass


def transcripts_root(st: dict | None = None) -> Path | None:
    """Where Claude Code in Ubuntu keeps its transcripts, as Windows sees it (None if not known yet)."""
    st = cached() if st is None else st
    home = st.get("home") or ""
    if not home.startswith("/"):
        return None
    return Path(rf"\\wsl.localhost\{st.get('distro') or DEFAULT_DISTRO}") / home.strip("/") / ".claude" / "projects"
