"""The shelf (SPEC 3.5, 5.3; G5 brief, step 37): one-line ideas Claude or Gemini offer, in `ideas\\shelf.md` as
`- line (from <name>, <YYYY-MM-DD>)`. Nothing on it becomes a proposal by itself (D2): Propose this moves a line into
the inbox, from where it goes the way of any idea. What the user took off is remembered in `state\\shelf.json` and not
offered again. The suggestion run (v1's `suggest`) writes three lines into a file of its own; the program places them.

It is due weekly once every idea of the user's is written up, or when the user presses Give me ideas (`state\\meta.json`
`ideas_asked`, a task with the target `asked`, so no hold keeps it back: Q029). While `shelf.md` can't be read nothing
is added and no run starts.
"""
from __future__ import annotations

import math
import re
import shutil
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import Config
from ..engine import api, claude, phases, queue, watch
from ..engine.decide import Task
from ..engine.phases import RunResult, RunSetup, Settled
from ..store import files, history, ideas, journal, runs, state
from .registry import BUSY, Stage, StageKind, Thing

if TYPE_CHECKING:
    from ..context import Context

BY_CLAUDE = "Claude"
MAX_LINE = 300                       # a line on the shelf
PER_RUN = 3
MAX_OFFERS = 12                      # this many wait: no run by itself
WEEK = 7 * 86400
ASKED = "asked"
ASKED_KEY = "suggest:asked"
UNREADABLE = "shelf.md can't be read, so I won't change it until it is looked at."
GONE = "That idea isn't on the shelf any more."
HEADER = ("# Shelf\n\nIdeas offered to you. Nothing here is written up until you press Propose this.\n\n")
WRAP_UP = "Quota wrap-up: write the ideas file now with what you have, and stop."
_SUFFIX = re.compile(r"\s*\(from ([^()\n]+), (\d{4}-\d{2}-\d{2})\)$")


@dataclass(frozen=True)
class Offer:
    line: str
    by: str                          # "" for a line written without it
    day: str


def path(ctx: Context) -> Path:
    return ctx.ideas / "shelf.md"


def _taken_path(ctx: Context) -> Path:
    return ctx.state / "shelf.json"


def _read(ctx: Context) -> tuple[str, str]:
    """(shelf.md's text, its line end); ("", "\\n") when there is none; IdeaError when it can't be read."""
    try:
        return files.read_doc(path(ctx))
    except FileNotFoundError:
        return "", "\n"
    except (OSError, UnicodeDecodeError):
        raise ideas.IdeaError(UNREADABLE) from None


def _parse(text: str) -> list[Offer]:
    out = []
    for raw in text.removeprefix(ideas.BOM).split("\n"):
        if not raw.startswith("- ") or not raw[2:].strip():
            continue
        line = raw[2:].strip()
        found = _SUFFIX.search(line)
        out.append(Offer(line[:found.start()], found[1], found[2]) if found else Offer(line, "", ""))
    return out


def offers(ctx: Context) -> list[Offer]:
    """What waits on the shelf, in the file's order; [] when it can't be read."""
    try:
        return _parse(_read(ctx)[0])
    except ideas.IdeaError:
        return []


def _taken(ctx: Context) -> list[str] | None:
    """The fingerprints taken off; None when the file is there and can't be read."""
    target = _taken_path(ctx)
    if not target.exists():
        return []
    value = files.read_json(target, None)
    found = value.get("taken_off") if isinstance(value, dict) else None
    return [x for x in found if isinstance(x, str)] if isinstance(found, list) else None


def _remember(ctx: Context, line: str) -> None:
    """`line` isn't offered again (the caller holds the shelf's lock)."""
    old = _taken(ctx)
    if old is None:
        kept = files.set_aside(_taken_path(ctx), ctx.clock)
        ctx.log.warning("shelf.json could not be read; kept as %s and started anew", kept.name)
        old = []
    mark = ideas.fingerprint(line)
    if mark and mark not in old:
        files.write_json(_taken_path(ctx), {"taken_off": [*old, mark]})


def _clean(line: str) -> str:
    """One offered line as it is written: one line, no bullet, no ending of the shelf's own; "" when it is too long."""
    line = " ".join(line.encode("utf-8", "replace").decode("utf-8").split()).removeprefix("- ")
    line = _SUFFIX.sub("", line).strip()
    return line if len(line) <= MAX_LINE else ""


def add(ctx: Context, lines: Sequence[str], by: str) -> int:
    """Put each new line on the shelf; how many were new. One that is in the inbox, on the shelf, written up already (by
    its idea's line or its title) or was taken off isn't. The caller holds the journal's lock (a journal action copies
    shelf.md before and after). IdeaError when shelf.md can't be read, ValueError for a `by` that can't stand in the ending."""
    if not by.strip() or any(c in by for c in "(),\r\n"):
        raise ValueError(f"not a name for an offer: {by!r}")
    with ctx.lock("shelf"):
        text, newline = _read(ctx)
        taken = _taken(ctx)
        if taken is None:
            ctx.log.warning("shelf.json could not be read; lines taken off before may be offered again")
        written = [x for p in ideas.load_proposals(ctx) for x in (p.inbox_line, p.title)]
        have = {ideas.fingerprint(x) for x in (*ideas.load_inbox(ctx), *written, *(o.line for o in _parse(text)))}
        have |= set(taken or ())
        day = time.strftime("%Y-%m-%d", time.localtime(ctx.clock()))
        new = []
        for line in map(_clean, lines):
            mark = ideas.fingerprint(line)
            if mark and mark not in have:
                have.add(mark)
                new.append(f"- {line} (from {by}, {day})")
        if new:
            start = text.rstrip("\n") + "\n" if text.removeprefix(ideas.BOM).strip() else text + HEADER
            files.write_doc(path(ctx), start + "\n".join(new) + "\n", newline)
        return len(new)


def _find(ctx: Context, line: str) -> Offer:
    """The offer of that line (the caller holds the shelf's lock); IdeaError when it isn't there."""
    for offer in _parse(_read(ctx)[0]):
        if offer.line == line.strip():
            return offer
    raise ideas.IdeaError(GONE)


def _drop(ctx: Context, line: str) -> None:
    text, newline = _read(ctx)
    bom = ideas.BOM if text.startswith(ideas.BOM) else ""
    kept = [raw for raw in text.removeprefix(ideas.BOM).split("\n")
            if not (raw.startswith("- ") and any(o.line == line for o in _parse(raw)))]
    files.write_doc(path(ctx), bom + "\n".join(kept), newline)


def _label(line: str) -> str:
    return line if len(line) <= 80 else line[:77] + "..."


def _to_inbox(ctx: Context, line: str) -> None:
    """`line` at the end of "Your ideas". One already there is left: a move that stopped halfway is finished."""
    with ctx.lock("inbox"):
        target = ideas.inbox_path(ctx)
        try:
            text, newline = files.read_doc(target)
        except FileNotFoundError:
            text, newline = "# Inbox\n", "\n"
        except (OSError, UnicodeDecodeError):
            raise ideas.IdeaError("inbox.md can't be read, so nothing was moved.") from None
        if line not in ideas.parse_inbox(text):
            files.write_doc(target, ideas.add_idea(text, line), newline)


def propose_this(ctx: Context, line: str) -> str:
    """Move an offered line to the end of "Your ideas" (E30), as one action that can be taken back until its proposal
    run begins; the idea's key. The inbox is written first, so a crash leaves the line in both, and a second press
    finishes."""
    idea = " ".join(line.split())
    key = ideas.idea_key(idea)
    changed: list[Path | str] = [ideas.inbox_path(ctx), path(ctx)]
    with journal.action(ctx, "propose-this", f"Propose this: {_label(idea)}", [*changed, _taken_path(ctx)], idea=key,
                        task={"kind": "propose", "target": key}):
        with ctx.lock("shelf"):
            offer = _find(ctx, line)
            _to_inbox(ctx, idea)
            _remember(ctx, offer.line)
            _drop(ctx, offer.line)
    history.commit(ctx, "ideas", f"Propose this: {_label(idea)}", changed)
    return key


def take_off(ctx: Context, line: str) -> None:
    """Take a line off the shelf for good (Take it back brings it back)."""
    with journal.action(ctx, "take-off", f"Took off the shelf: {_label(line)}", [path(ctx), _taken_path(ctx)]):
        with ctx.lock("shelf"):
            offer = _find(ctx, line)
            _remember(ctx, offer.line)
            _drop(ctx, offer.line)
    history.commit(ctx, "ideas", f"Take off the shelf: {_label(line)}", [path(ctx)])


def give_me_ideas(ctx: Context, *, spawn: Callable[[list[str]], None] | None = None) -> None:
    """E30's button: ask for a run now, whatever the weekly rules say, with its tries afresh. IdeaError when shelf.md
    can't be read."""
    _read(ctx)
    state.set_meta(ctx, "ideas_asked", ctx.clock())
    runs.set_tries(ctx, ASKED_KEY, 0)
    api.start_task(ctx, "suggest", ASKED, spawn=spawn)


# ---- when it is due ------------------------------------------------------------------------------------

def _all_written_up(ctx: Context) -> bool:
    """Every idea of the user's has its proposal. False while that can't be known."""
    if ideas.links_problem(ctx):
        return False
    target = ideas.inbox_path(ctx)
    if target.exists() and files.read_text(target) is None:
        return False
    linked = ideas.links(ctx)
    written = {p.inbox_line for p in ideas.load_proposals(ctx) if p.inbox_line}
    return all(line in linked or line.strip('"') in written for line in ideas.load_inbox(ctx))


def _weekly(ctx: Context, cfg: Config, now: float) -> bool:
    """I011: by itself, at most `claude_suggestions_per_week` times a week, with fewer than 12 offers waiting."""
    per_week = cfg["runs"]["claude_suggestions_per_week"]
    if per_week <= 0 or runs.exhausted(ctx, runs.tries_key("suggest"), cfg["runs"]["max_attempts"]):
        return False
    last: Any = state.meta(ctx).get("last_suggestion")
    if (isinstance(last, (int, float)) and not isinstance(last, bool) and math.isfinite(last) and 0 < last <= now
            and now - last < WEEK / per_week):
        return False                                      # a time in the future counts as never
    return len(offers(ctx)) < MAX_OFFERS and _all_written_up(ctx)


# ---- the run -------------------------------------------------------------------------------------------

def _own(ctx: Context) -> Path:
    """The one file the run writes."""
    return files.safe(ctx.data, "state/suggest/ideas.md")


def _setup(ctx: Context, task: Task) -> RunSetup:
    own = _own(ctx)
    own.parent.mkdir(parents=True, exist_ok=True)
    files.unlink(own)                                     # what an earlier try left is not this run's answer
    ctx.ideas.mkdir(parents=True, exist_ok=True)
    deny = [f"Edit({claude.rule_path(ctx.ideas / name)})" for name in ("inbox.md", "about-me.md", "shelf.md")]
    return RunSetup(cwd=ctx.ideas, tools=["Read", "Glob", "Grep", "Write"], deny=deny, add_dirs=[own.parent],
                    wrap_up_message=WRAP_UP)


def _prompt(ctx: Context, task: Task) -> str:
    return phases.render_prompt(ctx, "suggest.md", date=time.strftime("%Y-%m-%d", time.localtime(ctx.clock())),
                                path=str(_own(ctx)))


def _files(ctx: Context, task: Task) -> list[str]:
    return [str(_own(ctx))]


def _settle(ctx: Context, task: Task, result: RunResult) -> Settled:
    """The run's first three bullets go on the shelf, by Claude, but for one that names a strict app. A wrap-up's file
    counts: a line is whole or absent."""
    from . import learn                      # learn imports this module
    own = _own(ctx)
    text = files.read_text(own)
    shutil.rmtree(own.parent, ignore_errors=True)
    if not (result.stop.startswith("finished") or result.stop.startswith(watch.WRAP_UP)):
        return Settled(False, "the run was cut short")
    if text is None:
        return Settled(False, "the run didn't write its ideas")
    bullets = [x.strip()[2:] for x in text.removeprefix(ideas.BOM).splitlines() if x.strip().startswith("- ")]
    private = learn.strict_said(ctx)
    try:
        with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
            added = add(ctx, [x for x in bullets[:PER_RUN] if not private(x)], BY_CLAUDE)
    except ideas.IdeaError as err:
        return Settled(False, str(err))
    except files.Locked:
        return Settled(False, BUSY)
    if not added:
        return Settled(False, "the run wrote no new idea")
    if task.target == ASKED:
        state.set_meta(ctx, "ideas_asked", None)
    else:
        state.set_meta(ctx, "last_suggestion", ctx.clock())
    history.commit(ctx, "ideas", "Ideas for the shelf", [path(ctx)])
    return Settled(True, kept=(str(path(ctx)),))


SUGGEST = phases.Phase(
    name="suggest", flow="shelf", job=None, role="proposal", cost_key="suggest", setup=_setup, prompt=_prompt,
    writable=_files, wrap_up_writable=_files, settle=_settle,
    tries_key=lambda task: ASKED_KEY if task.target == ASKED else runs.tries_key("suggest"))
phases.REGISTRY.register(SUGGEST)


# ---- the flow "shelf" ----------------------------------------------------------------------------------

@dataclass
class Shelf:
    """No stage: the shelf is on the Ideas page, and nothing on it waits for anyone."""
    name: str = "shelf"
    stages: Mapping[str, StageKind] = field(default_factory=dict)

    def things(self, ctx: Context) -> Iterable[Thing]:
        return []

    def stage(self, ctx: Context, thing: Thing) -> Stage:
        raise ValueError(f"the shelf has no stages: {thing.key}")

    def tasks(self, ctx: Context, cfg: Config, now: float) -> list[Task]:
        """One run at most: the one asked for, else the weekly one."""
        try:
            _read(ctx)
        except ideas.IdeaError:
            return []
        if state.meta(ctx).get("ideas_asked") is not None \
                and not runs.exhausted(ctx, ASKED_KEY, cfg["runs"]["max_attempts"]):
            target, title = ASKED, "ideas you asked for"
        elif _weekly(ctx, cfg, now):
            target, title = "", "new ideas for the shelf"
        else:
            return []
        return [Task("suggest", title, float(cfg["costs"]["suggest"]), band=queue.BANDS["suggest"], target=target,
                     phase=SUGGEST.name)]


FLOW = Shelf()
