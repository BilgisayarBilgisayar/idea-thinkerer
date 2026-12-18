"""Work items: one piece of approved work, `projects\\<app>\\work\\<id>\\` (SPEC 3.2, 3.4; G2 brief, step 08).

First part: `item.json`, `PROGRESS.md` and the list of work. Models: v1's `tasks.py` (`Step`, `Progress`,
`parse_progress`), `lab.py` (`load_item`, `save_item`, `append_note`, `tick_finished_step`, `step_title`,
`workdir`, the loading half of `load_items`) and `webui.answer_question`. Step 09 adds plans and briefs.

Storage only: the flow states (guide, design, change, form, final check, checks due) are added by the
flows, so `Work` has no field for them. Every write goes through `store.files`. A function that changes a
file and has no `ctx` (`append_note`, `tick_finished_step`, `save_item`) is called by a caller that holds
`ctx.lock(lock_key(app, work))`, as `update_item` does itself.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import files
from .ideas import MAX_TEXT, append_to_section, section_bounds, set_field

if TYPE_CHECKING:
    from ..context import Context

REQUESTS = "requests"            # projects\<app>\work\requests\ (SPEC 3.2)
ITEM = "item.json"
PROGRESS = "PROGRESS.md"
STATES = ("ACTIVE", "BLOCKED", "DONE")
BOM = "﻿"

# "- [x] 01 text", also tolerating a date or note before the number: "- [x] (2026-12-02) 01 text"
STEP_RE = re.compile(r"^\s*- \[([ xX])\]\s*(?:\([^)]*\)\s*|\d{4}-\d{2}-\d{2}:?\s+)?(\d+)\.?\s+(.+?)\s*$")
COST_RE = re.compile(r"about\s+(\d+(?:\.\d+)?)\s*%")
DONE_RE = re.compile(r"\bdone\s+\(?\d{4}-\d{2}-\d{2}\)?\s*$", re.IGNORECASE)
# The steps that style the app, last in the plan: "- [ ] 14 Look: the library and detail screens".
LOOK_STEP_RE = re.compile(r"^\s*Look\s*[:\-–—]", re.IGNORECASE)


class WorkError(Exception):
    """A refusal of `answer_question` or `set_state`, with the sentence the page shows."""


@dataclass
class Step:
    n: int
    done: bool
    text: str
    cost: float | None


@dataclass
class Progress:
    state: str                     # ACTIVE, BLOCKED or DONE
    steps: list[Step]
    question: str = ""


@dataclass
class Work:
    app: str
    id: str
    dir: Path
    item: dict[str, Any]
    progress: Progress | None      # None until PLAN's run wrote PROGRESS.md
    interrupted: str               # why the last run stopped early, if it did (B046)
    last_player: str               # "claude", "gemini" or "agy_claude"
    last_at: float                 # when the last run was (item.json last_run.at): items take turns


# ---- where ---------------------------------------------------------------------------------------

def _segment(name: str, what: str) -> str:
    if not isinstance(name, str) or not name.strip() or re.search(r"[\\/]", name):
        raise files.UnsafePath(f"{what} must be one plain name: {name!r}")
    return name


def work_dir(ctx: "Context", app: str, work: str) -> Path:
    """`projects\\<app>\\work\\<work>\\`; both names single safe segments (files.UnsafePath otherwise)."""
    base = files.safe(ctx.projects_dir, _segment(app, "app"))
    return files.safe(files.safe(base, "work"), _segment(work, "work"))


def lock_key(app: str, work: str) -> str:
    """The key of `ctx.lock` for read-modify-write on one work item's files."""
    return f"work-{app}-{work}"


def workdir(work_dir: Path, item: dict[str, Any]) -> Path:
    """Where the built thing is: `repo\\` for a copy of a project, `app\\` for a new app."""
    return work_dir / ("repo" if item.get("kind") == "repo" else "app")


# ---- item.json -----------------------------------------------------------------------------------

def load_item(work_dir: Path) -> dict[str, Any] | None:
    """`item.json` as a dict (any extra field kept), None if missing, broken or not a dict."""
    value = files.read_json(work_dir / ITEM, None)
    return value if isinstance(value, dict) else None


def save_item(work_dir: Path, item: dict[str, Any]) -> None:
    files.write_json(work_dir / ITEM, item)


def update_item(ctx: "Context", app: str, work: str, changes: dict[str, Any]) -> dict[str, Any]:
    """Merge `changes` into `item.json` under the item's lock; the new item. FileNotFoundError if
    there is none. `id` and `app` are the item's identity and can't be changed (ValueError)."""
    folder = work_dir(ctx, app, work)
    if {"id", "app"} & changes.keys():
        raise ValueError("an item's id and app can't be changed")
    with ctx.lock(lock_key(app, work)):
        item = load_item(folder)
        if item is None:
            raise FileNotFoundError(f"no work item {app}/{work}")
        item.update(changes)
        save_item(folder, item)
        return item


# ---- PROGRESS.md ---------------------------------------------------------------------------------

def _clean(text: str) -> str:
    return text.removeprefix(BOM).replace("\r\n", "\n")


def parse_progress(text: str) -> Progress:
    """The state, the numbered steps (a date before the number is fine) and the open question."""
    text = _clean(text)
    m = re.search(r"^State:[ \t]*(.*)$", text, re.MULTILINE)
    state = ((m.group(1).strip() if m else "").split() or ["ACTIVE"])[0].upper()
    steps = []
    for line in text.splitlines():
        s = STEP_RE.match(line)
        if s:
            cost = COST_RE.search(s.group(3))
            steps.append(Step(int(s.group(2)), s.group(1) != " ", s.group(3),
                              float(cost.group(1)) if cost else None))
    q = re.search(r"^## Question for you\s*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    return Progress(state, steps, q.group(1).strip() if q else "")


def is_look_step(text: str) -> bool:
    return bool(LOOK_STEP_RE.match(text))


def step_title(text: str, width: int = 90) -> str:
    """A step line's name, without its file list and cost: "Metadata cache and TMDB"."""
    head = re.sub(r"\s*\(about [^)]*\)\s*$", "", text).split(":", 1)[0].strip()
    return head if len(head) <= width else head[:width - 1] + "…"


def append_note(progress_path: Path, line: str) -> None:
    """Add a line under "## Notes for the next run" in PROGRESS.md (at the end if the heading is
    missing). Does nothing when the file isn't there. Keeps the file's line endings and BOM."""
    if not progress_path.exists():
        return
    text, newline = files.read_doc(progress_path)
    m = re.search(r"^## Notes for the next run[^\n]*\n", text, re.MULTILINE)
    if m:
        nxt = re.search(r"^## ", text[m.end():], re.MULTILINE)
        cut = m.end() + (nxt.start() if nxt else len(text) - m.end())
        text = text[:cut].rstrip("\n") + f"\n- {line}\n" + ("\n" + text[cut:] if nxt else "")
    else:
        text = text.rstrip("\n") + f"\n\n## Notes for the next run\n- {line}\n"
    files.write_doc(progress_path, text, newline)


def tick_finished_step(work_dir: Path, step: int, since: float) -> bool:
    """Tick step NN's box when its run finished the step but left the box empty: the line already
    ends in "done <date>" and steps\\NN-report.md was written during the run (`since`). Then the
    step counts as done instead of costing an Opus retry (2026-12-05: step 11 of the movie build)."""
    progress_path, report = work_dir / PROGRESS, work_dir / "steps" / f"{step:02d}-report.md"
    if not (progress_path.exists() and files.fresh(report, since)):
        return False
    text, newline = files.read_doc(progress_path)
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        m = STEP_RE.match(line)
        if m and int(m.group(2)) == step and m.group(1) == " " and DONE_RE.search(m.group(3)):
            lines[i] = line.replace("[ ]", "[x]", 1)
            files.write_doc(progress_path, "".join(lines), newline)
            return True
    return False


def answer_question(text: str, answer: str, day: str) -> str:
    """Record your answer to a blocked item's question and make it active again.

    The question's heading becomes "Answered question (date)", so a later question isn't confused
    with this one, and the answer also goes under "Notes for the next run". WorkError when the answer
    is empty or too long or the item isn't blocked. Returns the new text (\\n line ends)."""
    answer = answer.strip()
    if not answer:
        raise WorkError("Write your answer first.")
    if len(answer) > MAX_TEXT:
        raise WorkError(f"The answer is too long (over {MAX_TEXT} characters).")
    text = text.replace("\r\n", "\n")
    if parse_progress(text).state != "BLOCKED":
        raise WorkError("This item isn't waiting for an answer any more.")
    bounds = section_bounds(text, "Question for you")
    if bounds:
        start, end = bounds
        quoted = "\n".join(f"> {line}" if line.strip() else ">" for line in answer.splitlines())
        section = re.sub(r"^## Question for you[^\n]*", f"## Answered question ({day})",
                         text[start:end].rstrip("\n"), count=1, flags=re.IGNORECASE)
        rest = text[end:]
        text = text[:start] + section + f"\n\n**Your answer:**\n\n{quoted}\n" + ("\n" + rest if rest else "")
    text = append_to_section(text, "Notes for the next run",
                             f"- {day}: the user answered the blocked question: {' '.join(answer.split())}")
    return set_field(text, "State", "ACTIVE")


def set_state(text: str, state: str) -> str:
    """The text with its `State:` line set (ACTIVE, BLOCKED or DONE; WorkError for anything else)."""
    if state not in STATES:
        raise WorkError(f"State must be one of {', '.join(STATES)}.")
    return set_field(text, "State", state)


# ---- loading work --------------------------------------------------------------------------------

def _interrupted(item: dict[str, Any]) -> str:
    """The last run's `stop` when it wasn't ok and didn't finish (B046), else ''."""
    last = item.get("last_run")
    if not isinstance(last, dict) or not last or last.get("ok"):
        return ""
    stop = last.get("stop", "")
    return "" if str(stop).startswith("finished") else str(stop)


def _number(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def _build(app: str, work: str, folder: Path, item: dict[str, Any]) -> Work:
    text = files.read_text(folder / PROGRESS)
    last = item.get("last_run")
    last = last if isinstance(last, dict) else {}
    return Work(app, work, folder, item, parse_progress(text) if text is not None else None,
                _interrupted(item), str(last.get("player") or "claude"), _number(last.get("at")))


def load_work(ctx: "Context", app: str, work: str) -> Work | None:
    """One work item, or None when it has no `item.json` (or is the requests copy, never listed)."""
    folder = work_dir(ctx, app, work)
    item = load_item(folder)
    if item is None or item.get(REQUESTS) or work == REQUESTS:
        return None
    return _build(app, work, folder, item)


def _subfolders(path: Path) -> list[Path]:
    try:
        found = [p for p in path.iterdir() if p.is_dir() and not p.is_symlink() and not p.is_junction()]
    except OSError:
        return []
    return sorted(found, key=lambda p: p.name)


def all_work(ctx: "Context") -> list[Work]:
    """Every app's work items that have an `item.json`, sorted by (app, id). The requests copy
    (`work\\requests\\`, marked `"requests": true`) is not listed."""
    out: list[Work] = []
    for app in _subfolders(ctx.projects_dir):
        if app.name.startswith("."):
            continue
        for folder in _subfolders(app / "work"):
            if folder.name == REQUESTS:
                continue
            item = load_item(folder)
            if item is None or item.get(REQUESTS):
                continue
            out.append(_build(app.name, folder.name, folder, item))
    return sorted(out, key=lambda w: (w.app, w.id))
