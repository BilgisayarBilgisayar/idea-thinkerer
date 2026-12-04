"""What the idle run in progress is doing now, from its live log (for the web UI).

claude_run.run writes state\\current_run.json (the run and its log) while a run works. The log has
one stream event per line, {"t": seconds since the start, "msg": event}. Only the kinds of events,
tool names and file paths are shown, never file contents or the model's text beyond its short notes.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from claude_run import thinking_after

READ_ALL = 8 * 1024 * 1024          # read a log whole up to this size, otherwise its last TAIL bytes
TAIL = 2 * 1024 * 1024


@dataclass
class Activity:
    elapsed: float = 0.0              # seconds from the run's start to its last event
    thinking: int = 0                 # tokens of the current silent think (0: not thinking)
    actions: list = field(default_factory=list)   # [(t, tool, target)], oldest first
    written: list = field(default_factory=list)   # files written or edited, in order, no repeats
    note: str = ""                    # the model's last short message
    note_t: float | None = None
    usage: float | None = None        # 5-hour % at the run's last usage reading
    usage_t: float | None = None
    last_action_t: float | None = None
    finished: bool = False
    events: int = 0


def read_events(path: Path) -> list[dict]:
    """The log's events. Size comes from the open file: a folder listing can show 0 bytes for a
    file that another process is still writing."""
    try:
        with open(path, "rb") as f:
            size = os.fstat(f.fileno()).st_size
            if size > READ_ALL:
                f.seek(size - TAIL)
                f.readline()                                  # drop the partial first line
            data = f.read()
    except OSError:
        return []
    events = []
    for raw in data.splitlines():
        try:
            events.append(json.loads(raw))
        except ValueError:
            continue                                          # a line still being written
    return events


def _relative(path: str, cwd: str) -> str:
    """A path inside the run's folder, shortened to the part below it (either slash style)."""
    p, base = path.replace("\\", "/"), cwd.replace("\\", "/").rstrip("/") + "/"
    return p[len(base):] if cwd and p.lower().startswith(base.lower()) else p


def _target(tool_input: dict, cwd: str) -> str:
    for key in ("file_path", "notebook_path", "path"):
        value = tool_input.get(key)
        if isinstance(value, str) and value:
            value = _relative(value, cwd)
            pattern = tool_input.get("pattern")
            return f"{pattern} in {value}" if isinstance(pattern, str) and key == "path" else value
    for key in ("pattern", "command", "skill", "description"):
        value = tool_input.get(key)
        if isinstance(value, str) and value:
            return value[:120]
    return ""


def summarize(events: list[dict], cwd: str = "", keep: int = 8) -> Activity:
    a = Activity(events=len(events))
    for event in events:
        t, msg = event.get("t"), event.get("msg")
        if not isinstance(msg, dict) or not isinstance(t, (int, float)):
            continue
        a.elapsed = max(a.elapsed, float(t))
        a.thinking = thinking_after(a.thinking, msg)
        kind = msg.get("type")
        if kind == "assistant":
            for block in (msg.get("message") or {}).get("content") or []:
                if block.get("type") == "tool_use":
                    tool_input = block.get("input") if isinstance(block.get("input"), dict) else {}
                    target = _target(tool_input, cwd)
                    a.actions.append((float(t), str(block.get("name", "")), target))
                    a.last_action_t = float(t)
                    if block.get("name") in ("Write", "Edit", "NotebookEdit") and target \
                            and target not in a.written:
                        a.written.append(target)
                elif block.get("type") == "text" and str(block.get("text", "")).strip():
                    a.note, a.note_t = " ".join(str(block["text"]).split())[:300], float(t)
                    a.last_action_t = float(t)
        elif kind == "rate_limit_event":
            info = msg.get("rate_limit_info") or {}
            five = ((info.get("unifiedWindows") or {}).get("five_hour") or {}).get("utilization")
            if isinstance(five, (int, float)):
                a.usage, a.usage_t = round(float(five) * 100, 1), float(t)
        elif kind == "result":
            a.finished = True
    a.actions = a.actions[-keep:]
    return a
