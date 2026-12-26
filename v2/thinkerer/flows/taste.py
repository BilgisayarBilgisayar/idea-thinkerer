"""Your taste, learned from the looks you pick (SPEC 5.3; G5 brief, step 37). Model: v1's `taste.py` and
`run_taste_task`.

Every pick of a look leaves a note in `ideas\\taste.json`: the app, the looks drawn (name and description), the ticked
ones, the note and what was said about each look. A small run (task "taste") folds the notes not learned yet into the
"## Taste" section of `about-me.md`. Stricter than v1: the run can't write `about-me.md`; it writes the section's body
into a file of its own and the program puts it in place (S027 is met, since nothing else can change).

A strict app's picks are never recorded, and one that became strict later is left out; a test item's aren't either.
"""
from __future__ import annotations

import math
import re
import shutil
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import Config
from ..engine import claude, phases, queue
from ..engine.decide import Task
from ..engine.phases import RunResult, RunSetup, Settled
from ..store import files, history, ideas, journal, runs
from . import about_me, rules
from .registry import BUSY, Stage, StageKind, Thing

if TYPE_CHECKING:
    from ..context import Context

SECTION = "Taste"
MAX_SECTION = 12_000
LOOKS_NOTE = "looks.md"
TITLE = "learn your taste from the looks you picked"
LOOK_RE = re.compile(r"^##\s+Look\s+(\d+)\s*[:.\-–—]?\s*(.*?)\s*$", re.MULTILINE)
WRAP_UP = "Quota wrap-up: stop now. A half-written section is not used; the notes wait for the next run."
RULES = ("## Rules\n\n- You run unattended in the background: nobody can answer questions, so never ask any.\n"
         "- You may write only the one file named above. Every other write is blocked; you can't change "
         "`about-me.md`.\n- Write in English.\n- If a message tells you the quota is wrapping up, stop.")


def path(ctx: Context) -> Path:
    return ctx.ideas / "taste.json"


def _clean(text: str) -> str:
    return text.encode("utf-8", "replace").decode("utf-8").strip()


def looks_described(folder: Path) -> dict[int, tuple[str, str]]:
    """`design\\looks.md`: {number: (name, description)}, from its "## Look N: name" sections."""
    try:
        text = (folder / LOOKS_NOTE).read_text(encoding="utf-8", errors="replace").removeprefix(ideas.BOM)
    except OSError:
        return {}
    found = list(LOOK_RE.finditer(text))
    return {int(m.group(1)): (m.group(2), text[m.end():found[k + 1].start() if k + 1 < len(found) else len(text)].strip())
            for k, m in enumerate(found)}


def clean_opinions(opinions: Mapping[Any, Any]) -> dict[str, str]:
    """{"1": "what you said about look 1", ...}, without the empty ones."""
    return {str(int(n)): _clean(" ".join(str(v).split()))[:2000] for n, v in (opinions or {}).items()
            if str(v).strip() and _number(n)}


def _number(value: Any) -> bool:
    """Whether int() takes it: `isdigit` alone is true for a raised 2 as well."""
    return str(value).isascii() and str(value).isdigit()


def _strict(ctx: Context, app: Any) -> bool:
    """True when the app is strict, or when that can't be known."""
    if not isinstance(app, str) or not app:
        return True
    try:
        return rules.strict_app(ctx, app)
    except (OSError, ValueError):
        return True


def _test_item(work: Path) -> bool:
    """Whether the work the looks were drawn for says `Origin: test`."""
    text = files.read_text(work / phases.PROPOSAL)
    return text is not None and ideas.is_test(ideas.parse_proposal(phases.PROPOSAL, text))


def _notes(ctx: Context) -> list[Any] | None:
    """taste.json's list; [] when there is none; None when it is there and can't be read."""
    if not path(ctx).exists():
        return []
    value = files.read_json(path(ctx), None)
    return value if isinstance(value, list) else None


def note_pick(ctx: Context, app: str, folder: Path, picks: Sequence[int], note: str,
              opinions: Mapping[Any, Any]) -> None:
    """Leave a note of this pick for the next taste run (L009, L038). `folder`: the `design\\` the looks were drawn in.
    Nothing is recorded for a strict app or a test item."""
    if _strict(ctx, app) or _test_item(folder.parent):
        return
    looks = looks_described(folder)
    entry = {"at": ctx.clock(), "app": app, "picks": sorted(set(picks)), "note": _clean(note)[:3000],
             "opinions": clean_opinions(opinions),
             "looks": {str(n): {"name": _clean(name), "about": _clean(about)[:1500]}
                       for n, (name, about) in sorted(looks.items())}}
    with ctx.lock("taste"):
        old = _notes(ctx)
        if old is None:
            kept = files.set_aside(path(ctx), ctx.clock)
            ctx.log.warning("taste.json could not be read; kept as %s and started anew", kept.name)
            old = []
        files.write_json(path(ctx), [*old, entry])


def _at(note: Mapping[str, Any]) -> float:
    value = note.get("at")
    good = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return float(value) if good and value is not None and 0 <= value <= runs.LATEST else 0.0


def pending(ctx: Context) -> list[dict[str, Any]]:
    """The notes not learned yet, without any of an app that is strict now."""
    return [n for n in _notes(ctx) or [] if isinstance(n, dict) and not n.get("learned") and not _strict(ctx, n.get("app"))]


def mark_learned(ctx: Context, upto: float) -> None:
    """L011: the notes left up to `upto` are learned; any left later wait for the next run."""
    with ctx.lock("taste"):
        notes = _notes(ctx)
        if not notes:
            return
        for n in notes:
            if isinstance(n, dict) and not n.get("learned") and _at(n) <= upto:
                n["learned"] = ctx.clock()
        files.write_json(path(ctx), notes)


def _table(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def notes_text(notes: list[dict[str, Any]]) -> str:
    """L010: the notes, for the taste run's prompt."""
    out = []
    for k, n in enumerate(notes, 1):
        given = n.get("picks")
        picks = [p for p in given if isinstance(p, int)] if isinstance(given, list) else []
        looks, opinions = _table(n.get("looks")), _table(n.get("opinions"))
        day = time.strftime("%Y-%m-%d", time.localtime(_at(n)))
        lines = [f"### Pick {k}: {n.get('app') or 'an app'}, on {day}"]
        for num in sorted(set(looks) | set(opinions), key=lambda s: int(s) if _number(s) else 0):
            look = _table(looks.get(num))
            mark = "PICKED" if _number(num) and int(num) in picks else "not picked"
            lines.append(f"- **Look {num}: {look.get('name') or '(no name)'}** ({mark}). {look.get('about') or ''}".rstrip())
            if opinions.get(num):
                lines.append(f"  - The user said: \"{opinions[num]}\"")
        if len(picks) > 1:
            lines.append(f"- The user ticked looks {', '.join(map(str, picks))} to combine them.")
        if n.get("note"):
            lines.append(f"- The user's note with the pick: \"{n['note']}\"")
        out.append("\n".join(lines))
    return "\n\n".join(out)


def looks_note(ctx: Context) -> str:
    """L013: for a run that draws three looks, what the Taste section says, as leanings; "" while there is none."""
    body = about_me.section(about_me.read(ctx), SECTION)
    if not body:
        return ""
    return ("\n**What the user's earlier picks say about their taste** (from `about-me.md`, learned from the looks "
            "they picked for other apps):\n\n" + "\n".join("> " + line for line in body.splitlines()) + "\n\n"
            "Let these lean the looks, weighed by how sure each point is: at least two of the three follow them, "
            "and one may try something else, so the user can still surprise you. The app's own subject comes "
            "first: a leaning never makes two apps look alike.\n")


# ---- the run -------------------------------------------------------------------------------------------

def _own(ctx: Context) -> Path:
    """The one file the run writes."""
    return files.safe(ctx.data, "state/taste/section.md")


def _setup(ctx: Context, task: Task) -> RunSetup:
    own = _own(ctx)
    own.parent.mkdir(parents=True, exist_ok=True)
    files.unlink(own)                                     # what an earlier try left is not this run's answer
    ctx.ideas.mkdir(parents=True, exist_ok=True)
    deny = [f"Edit({claude.rule_path(ctx.ideas / name)})" for name in ("inbox.md", "about-me.md")]
    return RunSetup(cwd=ctx.ideas, tools=["Read", "Write"], deny=deny, add_dirs=[own.parent], wrap_up_message=WRAP_UP)


def _prompt(ctx: Context, task: Task) -> str:
    notes = [n for n in pending(ctx) if _at(n) <= task.data["upto"]]
    return phases.render_prompt(
        ctx, "taste.md", date=time.strftime("%Y-%m-%d", time.localtime(ctx.clock())), notes=notes_text(notes),
        section=f"## {SECTION}", section_title=SECTION, path=str(_own(ctx)), rules=RULES)


def _files(ctx: Context, task: Task) -> list[str]:
    return [str(_own(ctx))]


def _settle(ctx: Context, task: Task, result: RunResult) -> Settled:
    """The run's file becomes the section's body, if it is one and the section is still as the task found it. A run cut
    short gives nothing: half a section would replace a whole one."""
    own = _own(ctx)
    text = files.read_text(own)
    shutil.rmtree(own.parent, ignore_errors=True)
    if not result.stop.startswith("finished"):
        return Settled(False, "the run was cut short")
    body = (text or "").removeprefix(ideas.BOM).replace("\r\n", "\n").strip()
    if not body:
        return Settled(False, "the run didn't write the section")
    if len(body) > MAX_SECTION:
        return Settled(False, "the run's section is too long")
    target = about_me.path(ctx)
    if target.exists():                                   # the section as it is, before another takes its place
        history.commit(ctx, "ideas", "Before learning your taste", [target])
    try:
        with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):         # an action (Keep) copies the file before and after
            about_me.put(ctx, SECTION, body, expect=task.data["section"])
    except files.Locked:
        return Settled(False, BUSY)                         # the notes wait for the next run
    except about_me.Changed:
        return Settled(False, "the Taste section changed while the run was going")
    except ValueError as err:
        return Settled(False, str(err))
    mark_learned(ctx, task.data["upto"])
    history.commit(ctx, "ideas", "Learn your taste from the looks you picked", [target, path(ctx)])
    return Settled(True, kept=(str(target),))


TASTE = phases.Phase(
    name="taste", flow="taste", job=None, role="taste", cost_key="taste", setup=_setup, prompt=_prompt,
    writable=_files, wrap_up_writable=_files, settle=_settle, tries_key=lambda task: runs.tries_key("taste"))
phases.REGISTRY.register(TASTE)


# ---- the flow "taste" ----------------------------------------------------------------------------------

@dataclass
class Taste:
    """No stage: learning waits for nobody."""
    name: str = "taste"
    stages: Mapping[str, StageKind] = field(default_factory=dict)

    def things(self, ctx: Context) -> Iterable[Thing]:
        return []

    def stage(self, ctx: Context, thing: Thing) -> Stage:
        raise ValueError(f"taste has no stages: {thing.key}")

    def tasks(self, ctx: Context, cfg: Config, now: float) -> list[Task]:
        """Q046: a run while notes wait, until its tries run out. None while about-me.md can't be read."""
        notes = pending(ctx)
        if not notes or runs.exhausted(ctx, runs.tries_key("taste"), cfg["runs"]["max_attempts"]):
            return []
        target = about_me.path(ctx)
        if target.exists() and files.read_text(target) is None:
            return []
        return [Task("taste", TITLE, float(cfg["costs"]["taste"]), band=queue.BANDS["taste"], phase=TASTE.name,
                     data={"upto": max(map(_at, notes)),
                           "section": about_me.section(about_me.read(ctx), SECTION)})]


FLOW = Taste()
