"""The user's activity: when they last used Claude Code, and where Claude Code is (G3 brief, step 19; SPEC 5.2, 9.5).

The runs wait while the user is active (SPEC 4). Activity is the newer of two things: the heartbeat hook's file
(`<state>\\heartbeat`) and the newest session transcript Claude Code keeps itself under `~\\.claude\\projects`. Idle
runs and probes keep no transcripts (`--no-session-persistence`), except a run's base conversation, which lives in a
folder named after the run's work folder: those folders are skipped here, or v2's own runs would look like the user.

Only file times are read, never contents. Only v2's own run folders are ever deleted from (`drop_transcript`); v1's
folders, while v1 runs beside v2, are skipped as activity but never touched. Model: v1's `claude_run.py` and
`common.find_claude`.

Every outside thing is a parameter the tests replace: `roots` and `home` (the transcript folders), `connect`
and `env` (the network). Nothing reads the home folder at import.
"""
from __future__ import annotations

import os
import re
import shutil
import socket
import stat
import threading
import time
import tomllib
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..store import files
from ..store.runs import LATEST
from . import wsl

if TYPE_CHECKING:
    from ..context import Context

SESSION_RE = re.compile(r"[0-9a-fA-F][0-9a-fA-F-]{7,}")          # a session id; matched whole
API_HOST = ("api.anthropic.com", 443)
HEARTBEAT_LAG = 600                 # seconds: sessions this much newer than the heartbeat mean the hook is broken (Z18)
_EXTENSION = re.compile(r"anthropic\.claude-code-(\d+)\.(\d+)\.(\d+)-win32-x64")


def read_heartbeat(ctx: Context) -> float | None:
    """When the heartbeat hook last fired: the first number in `<state>\\heartbeat`. A file that is missing, empty,
    broken or not a finite time in (0, LATEST] reads as none (the next beat rewrites it)."""
    text = files.read_text(ctx.state / "heartbeat")
    if text is None:
        return None
    words = text.split()
    if not words:
        return None
    try:
        value = float(words[0])
    except ValueError:
        return None
    return value if 0 < value <= LATEST else None             # NaN fails both; infinity fails the second


def transcript_folder(cwd: Path | str) -> str:
    """The folder under `~\\.claude\\projects` where Claude Code keeps the transcripts of runs in `cwd`: every
    character but letters and digits becomes "-" (C:\\Projects\\_claude\\lab -> C--Projects--claude-lab)."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(cwd))


def run_prefixes(ctx: Context) -> tuple[str, ...]:
    """The folder-name starts of v2's own runs: its work folders (`<data>\\projects\\...`) as Windows names them
    and as Ubuntu does (`/mnt/c/...`)."""
    return (transcript_folder(ctx.projects_dir) + "-", transcript_folder(wsl.to_linux(ctx.projects_dir)) + "-")


def _v1_root(ctx: Context) -> Path | None:
    """`v1_root` of `<code>\\local.toml` (git-ignored, so no path of the user's is in the repository), or None."""
    try:
        with open(ctx.code / "local.toml", "rb") as f:
            value = tomllib.load(f).get("v1_root")
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError):
        return None
    return Path(value) if isinstance(value, str) and value.strip() else None


def skipped_prefixes(ctx: Context) -> tuple[str, ...]:
    """What is not the user's activity: `run_prefixes` and, while v1 runs beside v2 (`v1_root` in `local.toml`),
    v1's `lab` folder's two names."""
    v1 = _v1_root(ctx)
    if v1 is None:
        return run_prefixes(ctx)
    lab = v1 / "lab"
    return (*run_prefixes(ctx), transcript_folder(lab) + "-", transcript_folder(wsl.to_linux(lab)) + "-")


def default_roots(ctx: Context, *, home: Path | None = None) -> list[Path]:
    """Where transcripts can be: Windows' `~\\.claude\\projects`, and Ubuntu's once its home is known
    (`<state>\\ubuntu.json`). The home folder is looked up now, not at import."""
    roots = [(home if home is not None else Path.home()) / ".claude" / "projects"]
    saved = files.read_json(ctx.state / "ubuntu.json", {})
    ubuntu = wsl.transcripts_root(saved)
    return roots + [ubuntu] if ubuntu else roots


def _starts(name: str, prefixes: tuple[str, ...]) -> bool:
    return name.lower().startswith(tuple(p.lower() for p in prefixes))


def newest_transcript(ctx: Context, roots: Sequence[Path] | None = None) -> float | None:
    """The modification time of the newest session transcript (`<root>\\<folder>\\*.jsonl`) outside v2's own run
    folders; none when there is none. Other files and subagents' deeper folders are ignored; a file that can't be
    read is skipped. File times only, never contents."""
    skip = skipped_prefixes(ctx)
    newest: float | None = None
    for root in default_roots(ctx) if roots is None else roots:
        try:
            for path in root.glob("*/*.jsonl"):
                if _starts(path.parent.name, skip):
                    continue
                try:
                    info = path.stat()
                except OSError:
                    continue
                if not stat.S_ISREG(info.st_mode):
                    continue
                t = info.st_mtime       # real time: returned as a file time; callers compare it with time.time()
                if newest is None or t > newest:
                    newest = t
        except OSError:                 # Ubuntu not reachable right now
            continue
    return newest


def last_activity(ctx: Context, roots: Sequence[Path] | None = None) -> float | None:
    """The user's last Claude Code activity: the newer of the heartbeat and the session transcripts."""
    times = [t for t in (read_heartbeat(ctx), newest_transcript(ctx, roots)) if t is not None]
    return max(times) if times else None


def saved_transcripts(ctx: Context, session_id: str, roots: Sequence[Path] | None = None) -> list[Path]:
    """The saved transcript of a base conversation of v2's own runs. Only v2's run folders are searched (never v1's
    and never the user's); an id that isn't a session id (`../x`) finds nothing, and no name is joined from input
    but the id that matched."""
    if not isinstance(session_id, str) or not SESSION_RE.fullmatch(session_id):
        return []
    own = run_prefixes(ctx)
    found: list[Path] = []
    for root in default_roots(ctx) if roots is None else roots:
        try:
            folders = sorted(p for p in root.iterdir() if _starts(p.name, own) and p.is_dir() and not _is_link(p))
            found += [f / f"{session_id}.jsonl" for f in folders if (f / f"{session_id}.jsonl").is_file()]
        except OSError:                 # Ubuntu not reachable right now, or no such folder
            continue
    return found


def _is_link(path: Path) -> bool:
    return path.is_symlink() or os.path.isjunction(path)


def drop_transcript(ctx: Context, session_id: str, roots: Sequence[Path] | None = None) -> None:
    """Delete a base conversation that is no longer used, with its folder of extras if it has one. Missing: nothing
    happens. A delete that fails leaves the file (logged); the next settle tries again. Links are never followed."""
    for path in saved_transcripts(ctx, session_id, roots):
        try:
            files.unlink(path)
        except OSError as err:
            ctx.log.warning("could not delete a base conversation: %s", type(err).__name__)
            continue
        extras = path.parent / session_id
        if extras.is_dir() and not _is_link(extras):
            shutil.rmtree(extras, ignore_errors=True)


def online(timeout: float = 5.0, *, env: Mapping[str, str] | None = None,
           connect: Callable[..., Any] = socket.create_connection) -> bool:
    """Whether Claude's API can be reached at all: any HTTPS proxy in `env` counts as online (the CLI would use it);
    else one TCP connection to api.anthropic.com:443, nothing sent. Answers offline within `timeout` seconds, even
    when the name lookup hangs (the connection is tried in a thread that is left behind)."""
    env = os.environ if env is None else env
    if (env.get("HTTPS_PROXY") or "").strip() or (env.get("https_proxy") or "").strip():
        return True
    answer: list[bool] = []

    def attempt() -> None:
        try:
            connect(API_HOST, timeout=timeout).close()
            answer.append(True)
        except Exception:               # any failure to connect is offline
            answer.append(False)

    thread = threading.Thread(target=attempt, name="online-check", daemon=True)
    thread.start()
    thread.join(timeout)
    return answer == [True]


def _at(stamp: float | None) -> str:
    """v1's `local`: "-" for no time, else the local time; a time the PC can't show (far beyond any date) is "-" too."""
    if not stamp:
        return "-"
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(stamp))
    except (OverflowError, OSError, ValueError):
        return "-"


def heartbeat_problem(ctx: Context, roots: Sequence[Path] | None = None) -> str | None:
    """Z18: v1's sentence when the newest session transcript is more than `HEARTBEAT_LAG` seconds newer than the
    heartbeat (or there is a session and no heartbeat): the activity hook in `~\\.claude\\settings.json` doesn't fire. None
    otherwise, and with no session at all. File times only; `roots` replaces where transcripts are looked for."""
    beat, sessions = read_heartbeat(ctx), newest_transcript(ctx, roots)
    if not sessions or (beat is not None and sessions - beat <= HEARTBEAT_LAG):
        return None
    return (f"The activity hook looks broken: Claude Code sessions were active at {_at(sessions)}, but "
            f"the heartbeat last fired at {_at(beat)}. Idle runs still see your activity through the "
            "session files. Check the `hooks` entries in `~/.claude/settings.json` (the Python path in "
            "particular), then use Claude Code once and look here again.")


def find_claude(home: Path | None = None) -> Path | None:
    """The newest `claude.exe` bundled with the VS Code extension (its folder moves on every update); none when
    there is none (the caller says so as a problem)."""
    base = (home if home is not None else Path.home()) / ".vscode" / "extensions"
    best: tuple[tuple[int, ...], Path] | None = None
    try:
        for exe in base.glob("anthropic.claude-code-*-win32-x64/resources/native-binary/claude.exe"):
            m = _EXTENSION.fullmatch(exe.parents[2].name)
            if m is None or not exe.is_file():
                continue
            version = tuple(int(x) for x in m.groups())
            if best is None or version > best[0]:
                best = (version, exe)
    except OSError:
        return None
    return best[1] if best else None
