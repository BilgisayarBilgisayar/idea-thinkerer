"""Shared paths and small helpers for the idle-quota scheduler."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # C:\Projects\_claude
RUNNER = ROOT / "runner"
STATE = ROOT / "state"
LOGS = ROOT / "logs"
IDEAS = ROOT / "ideas"
PROPOSALS = IDEAS / "proposals"
LAB = ROOT / "lab"
PROJECT_DATA = ROOT / "projects"                       # per registered project: its map (SPEC.md 5.8)
COPIES = ROOT / "copies"                               # the app's own copy of each project (SPEC.md 5.9)
NOWIN = 0x08000000                                     # subprocess.CREATE_NO_WINDOW


def read_json(path: Path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_text(path: Path, text: str) -> None:
    """Write a file atomically, so a reader never sees half of it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def write_json(path: Path, data) -> None:
    write_text(path, json.dumps(data, indent=1, ensure_ascii=False))


def local(ts: float | None, fmt: str = "%Y-%m-%d %H:%M") -> str:
    return "-" if not ts else time.strftime(fmt, time.localtime(ts))


def minutes(seconds: float) -> str:
    m = int(round(seconds / 60))
    return f"{m // 60} h {m % 60} min" if m >= 60 else f"{m} min"


def find_claude() -> Path | None:
    """Newest claude.exe bundled with the VS Code extension (its folder moves on every update)."""
    best = None
    base = Path.home() / ".vscode" / "extensions"
    for exe in base.glob("anthropic.claude-code-*-win32-x64/resources/native-binary/claude.exe"):
        m = re.search(r"claude-code-(\d+)\.(\d+)\.(\d+)", str(exe))
        if m:
            ver = tuple(int(x) for x in m.groups())
            if best is None or ver > best[0]:
                best = (ver, exe)
    return best[1] if best else None


def python_exe() -> str:
    """python.exe next to the running interpreter (pythonw.exe has no stdout, which hooks need)."""
    exe = Path(os.sys.executable)
    candidate = exe.with_name("python.exe")
    return str(candidate if candidate.exists() else exe)


def child_env() -> dict:
    """Environment for Claude runs: not marked as nested, and marked as started by the runner."""
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
    env["IDLE_RUNNER"] = "1"
    return env
