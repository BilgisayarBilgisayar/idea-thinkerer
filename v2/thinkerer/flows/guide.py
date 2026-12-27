"""The guide book of a build (G6 brief, step 43; SPEC 5.3, 5.5, 5.8): `GUIDE.md`, what the finished product will be from
the user's side, written after the plan, and their yes to it. Nothing is built before that yes. From v1's `lab.py` (the
guide book and its parts) and `idle_runner.py`'s `guide_prompt` and `settle_guide`. What the guide book asks, its
estimate and its sources are `guide_asks` (step 116).

`.guide\\` in the work's folder holds the records: `state.json` (`approved` and its time, the hashes `agreed` and `map`),
`agreed.md` and `draft.md`, a guide cut short. The part only reads.
"""
from __future__ import annotations

import dataclasses
import hashlib
import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import Config
from ..engine import phases
from ..engine.decide import Task
from ..engine.phases import RunResult, RunSetup, Settled
from ..store import apps, files, history, journal, runs, timeline
from ..store import work as work_store
from ..store.work import Work
from . import guide_asks, maps, plan, privacy, reads, registry, work_runs
from .checks import open_questions
from .guide_asks import Source, asks, estimate, missing, sources
from .work_runs import Wait

if TYPE_CHECKING:
    from ..context import Context

__all__ = ["Source", "asks", "estimate", "missing", "sources",                       # `guide_asks`', asked for here
           "Book", "after_guide", "agreed", "approve", "gaps", "guide_part", "part_named", "split", "state",
           "step_numbers", "text_hash", "waits"]

GUIDE, GUIDE_DIR = phases.GUIDE, phases.GUIDE_DIR
STATE, AGREED, DRAFT = "state.json", "agreed.md", "draft.md"
MAX_DOC = 512 * 1024                # a longer file isn't read
PART_HEAD = re.compile(r"^Part\s*:\s*(.*)$", re.IGNORECASE)
NO_GUIDE = "There is no guide book to approve yet."
APPROVED_ALREADY = "It is approved already."
CHANGED = "The guide book has changed since you opened it. Read it again."
ASKED = ("A check's question waits for your answer, and the answer may change this guide book. Approve it once it is "
         "answered.")
UNFINISHED = "This guide book isn't finished: a run is still writing it, or stopped halfway."
CHOOSE = "Say first whether the other family may check this app."
OWED_WHY = "you said yes after the plan was written; it is checked with the first steps"
WRAP_UP = "Quota wrap-up: stop working now. Save `GUIDE.md` as far as it is; the next run finishes it."
ATTACHED = "Where one shapes what the user gets (a screen they drew, their own code reused), say so in the guide."
PARTS_FORMAT = """
## Part: <id>
What this part does for you; how you use it, as walkthroughs from your side; what its screens show
and what each is for; and its steps ("steps 12–16"). One section for each part listed below."""
FEATURES_FORMAT = """
## Every feature
Each feature: what it does, where you find it, how you use it, and its step numbers ("steps 12–16")."""
PART_LIST = """
The `## Part:` sections come last, one for each of these parts, in this order, each headed exactly
`## Part: <id>` with the id from `MAP.md`. The user reads each one in its part's panel on the Map
tab, beside its steps, so it must make sense on its own. A part that holds others may get a short
section of its own too, if there is something to say about it as a whole.
{parts}
"""

# What follows a finished guide run (step 48: the manual): told the manual's text from before the run, each says what
# goes into the run's note. Called under the settle's locks.
after_guide: list[Callable[[Context, Work, str | None], str]] = []


@dataclass
class Book:
    general: str                                   # the title and every section that isn't a part's
    parts: dict[str, str]                          # part id -> its section, without the heading
    loose: list[tuple[str, str]]                   # "## Part:" sections naming no part on the map, or one twice


# --- reading --------------------------------------------------------------------------------------------------------

def text_hash(text: str) -> str:
    """Of the text as the user sees it: line endings and trailing spaces don't count as an edit."""
    norm = "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").split("\n")).strip()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def part_named(heading: str, m: maps.Map | None) -> str:
    """The part a "## Part: ..." heading names: "engine", "engine: Download engine", "Download engine (engine)" or
    "Download engine" all give "engine". "" when it names none on the map; without a map, its first word."""
    rest = heading.strip().strip("`*_ ")
    first = re.match(r"`?([A-Za-z0-9-]+)", rest)
    tries = ([first[1].lower()] if first else []) + [x.lower() for x in re.findall(r"[(`]([A-Za-z0-9-]+)[)`]", rest)]
    if m is None:
        return tries[0] if tries else ""
    for tag in tries:
        if tag in m.index:
            return tag
    bare = re.sub(r"\s*\(.*?\)\s*", " ", rest).strip()
    names = {bare.casefold(), rest.casefold()}
    return next((p.id for p in m.index.values() if p.name.casefold() in names), "")


def split(text: str, m: maps.Map | None = None) -> Book:
    """W010: `GUIDE.md` as the general page and a section per part. A guide written before maps is all general page."""
    chunks = re.split(r"^(## +.*?)\s*$", text.removeprefix("\ufeff").replace("\r\n", "\n"), flags=re.MULTILINE)
    general, parts, loose = [chunks[0].strip()], {}, []
    for k in range(1, len(chunks) - 1, 2):
        heading, body = chunks[k][2:].strip(), chunks[k + 1].strip()
        found = PART_HEAD.match(heading)
        if not found:
            general.append(f"{chunks[k].strip()}\n\n{body}".strip())
            continue
        tag = part_named(found[1], m)
        if tag and tag not in parts:
            parts[tag] = body
        else:
            loose.append((found[1].strip() or heading, body))
    return Book("\n\n".join(g for g in general if g) + "\n", parts, loose)


def _bytes(path: Path) -> bytes | None:
    try:
        return files.read_bytes(path)
    except FileNotFoundError:
        return None


def _text(path: Path) -> str | None:
    """The file's text, or None: not there, over 512 KB or not UTF-8."""
    try:
        if path.stat().st_size > MAX_DOC:
            return None
        return files.read_bytes(path).decode("utf-8")
    except (FileNotFoundError, UnicodeDecodeError):
        return None


def _map(work_dir: Path) -> maps.Map | None:
    text = _text(work_dir / maps.MAP)
    try:
        return maps.parse(text) if text is not None else None
    except maps.MapError:
        return None


def _map_hash(work_dir: Path) -> str:
    text = _text(work_dir / maps.MAP)
    return "" if text is None else text_hash(text)


def _record(work_dir: Path) -> dict[str, Any] | None:
    """`.guide\\state.json`: {} when there is none, None when it is broken or reached through a link."""
    try:
        path = files.safe(work_dir, f"{GUIDE_DIR}/{STATE}")
    except files.UnsafePath:
        return None
    if not path.exists():
        return {}
    value = files.read_json(path, None)
    return value if isinstance(value, dict) else None


def _there(path: Path) -> bool:
    """Whether there is a guide with anything in it."""
    data = _bytes(path)
    return data is not None and bool(data.strip())


def state(work_dir: Path) -> str:
    """"missing" (to be written), "unapproved" (waits for the user's yes) or "ok" (approved). Approved stays approved,
    whatever the text says now."""
    path = work_dir / GUIDE
    if not _there(path):
        return "missing"
    if (_record(work_dir) or {}).get("approved") is True:
        return "ok"
    return "unapproved" if _text(path) is not None else "missing"


def _half(work_dir: Path) -> bool:
    """A `GUIDE.md` that no run's end agreed: a run is writing it now, or had no end (a power cut) and left it half.
    Asked of a guide that isn't approved."""
    text = _text(work_dir / GUIDE)
    return text is not None and (_record(work_dir) or {}).get("agreed") != text_hash(text)


def gaps(work_dir: Path) -> list[str]:
    """W015: the parts that steps build and the guide has no section for (their names)."""
    m, text, progress = _map(work_dir), _text(work_dir / GUIDE), _text(work_dir / work_store.PROGRESS)
    if m is None or text is None or progress is None:
        return []
    have = split(text, m).parts
    return [p.name for p, _ in maps.built_by(m, work_store.parse_progress(progress).steps) if p.id not in have]


def step_numbers(numbers: Sequence[int]) -> str:
    """[3, 4, 5, 9] -> "steps 03–05, 09"."""
    spans: list[list[int]] = []
    for n in sorted(numbers):
        if spans and n == spans[-1][1] + 1:
            spans[-1][1] = n
        else:
            spans.append([n, n])
    return ("step " if len(numbers) == 1 else "steps ") + ", ".join(
        f"{a:02d}" if a == b else f"{a:02d}–{b:02d}" for a, b in spans)


# --- agreeing ---------------------------------------------------------------------------------------------------------

def _save(ctx: Context, work_dir: Path, *, drop: Sequence[str] = (), **changes: Any) -> None:
    """Change `state.json`; a broken one is set aside first."""
    path = files.safe(work_dir, f"{GUIDE_DIR}/{STATE}")
    record = _record(work_dir)
    if record is None:
        files.set_aside(path, ctx.clock)
        record = {}
    files.write_json(path, {**{k: v for k, v in record.items() if k not in drop}, **changes})


def agreed(ctx: Context, work: Work, approved: bool) -> None:
    """`GUIDE.md` as it stands is what was agreed: kept as `.guide\\agreed.md`, with its hash and the map's. The caller
    holds the journal's lock and the work's."""
    data = files.read_bytes(work.dir / GUIDE)
    files.write_bytes(files.safe(work.dir, f"{GUIDE_DIR}/{AGREED}"), data)
    _save(ctx, work.dir, drop=("change", "attached"), agreed=text_hash(data.decode("utf-8", "replace")),
          map=_map_hash(work.dir), approved=approved, agreed_at=ctx.clock())


def _work(ctx: Context, app: str, work: str) -> Work:
    found = work_store.load_work(ctx, app, work)
    if found is None:
        raise work_store.WorkError(work_runs.GONE)
    return found


def waits(ctx: Context, app: str, work: str) -> str:
    """W031: why the guide book can't be approved now, or "". Steps 50 and 51 add the map's unsaved edits and a change
    that isn't answered."""
    found = work_store.load_work(ctx, app, work)
    if found is None:
        return work_runs.GONE
    if open_questions(found):
        return ASKED
    if state(found.dir) == "unapproved" and _half(found.dir):
        return UNFINISHED
    return ""


def _approvable(ctx: Context, app: str, work: str, shown: str) -> Work:
    """The work whose guide the user may say yes to now, having read the text whose hash is `shown`; else WorkError."""
    found = _work(ctx, app, work)
    stands = state(found.dir)
    if stands == "missing":
        why = NO_GUIDE
    elif stands == "ok":
        why = APPROVED_ALREADY
    elif text_hash(_text(found.dir / GUIDE) or "") != shown:
        why = CHANGED
    else:
        why = waits(ctx, app, work)
    if why:
        raise work_store.WorkError(why)
    return found


def _strict_from(ctx: Context, app: str) -> bool:
    """Whether the app was made strict because of another one's data (`app.json`)."""
    record = files.read_json(apps.app_dir(ctx, app) / "app.json", None)
    return isinstance(record, dict) and bool(record.get("strict_from"))


def _choose(ctx: Context, app: str, yes: bool, h: str | None) -> None:
    """Safety: the other family may check a strict app only on the user's own yes to what `privacy.asked` said (`h`)."""
    was = str(apps.settings_of(ctx, app).get("gemini_checks")).strip().casefold()
    # a "no" to what is off already isn't pressed: pressing it would stop whatever is running on the app
    if yes or was not in ("none", "false", "never"):
        privacy.set_switch(ctx, app, "gemini_checks", yes, confirmed=yes, h=h)


def _owe_plan(ctx: Context, work: Work) -> None:
    """A strict app's plan was written before anyone had been asked, so its check stands as skipped. With the yes it is
    owed, as any check that is made later. The caller holds the journal's lock and the work's."""
    item = work_store.load_item(work.dir)
    if item is None:
        raise work_store.WorkError(work_runs.GONE)
    made = work_runs.table(item, "checks")
    row = made.get("plan")
    if not (isinstance(row, dict) and row.get("by") == "skipped"):
        return
    at = ctx.clock()
    item["checks"] = {**made, "plan": {"at": at, "by": "owed", "run": OWED_WHY}}
    item["owed"] = [*(r for r in work_runs.rows(item, "owed") if r.get("key") != "plan"),
                    {"key": "plan", "at": at, "why": OWED_WHY}]
    work_store.save_item(work.dir, item)


def approve(ctx: Context, app: str, work: str, *, shown: str, checks: bool | None = None, h: str | None = None) -> None:
    """W029: the user's yes to the guide book, and the map with it, as one action that can be taken back until the build
    goes on. `shown`: the hash of the text the page showed. WorkError with the reason when it can't be approved.

    `checks` counts for a strict app alone: whether the other family may check it (only True is a yes; `h` is
    `privacy.asked`'s). It is pressed first, an action of its own, and None sets nothing. An app that is strict because of
    another one's data isn't approved without a choice."""
    found = _approvable(ctx, app, work, shown)
    strict = reads.strict_app(ctx, app)
    if strict and checks is None and _strict_from(ctx, app):
        raise work_store.WorkError(CHOOSE)
    if strict and checks is not None:
        _choose(ctx, app, checks is True, h)
    title = next((b.title for b in work_runs.builds(ctx) if (b.work.app, b.work.id) == (app, work)), work)
    record, item = found.dir / GUIDE_DIR / STATE, found.dir / work_store.ITEM
    with journal.action(ctx, "guide", f"Approved the guide book of {title}", [record, item], app=app,
                        task={"kind": "execute", "target": work}) as act:
        with ctx.lock(work_store.lock_key(app, work), timeout=journal.LOCK_TIMEOUT):
            current = _approvable(ctx, app, work, shown)        # again: it may have changed meanwhile
            mapped = _map_hash(current.dir)
            _save(ctx, current.dir, approved=True, approved_at=ctx.clock(), agreed=shown, map=mapped)
            if strict and checks is True:
                _owe_plan(ctx, current)
            guide_asks.save_estimate(ctx, current)
            said = f'Approved the guide book{" and the map" if mapped else ""} of "{title}".'
            act.appended(timeline.append(ctx, {"who": "you", "kind": "guide", "text": said}, app=app), app=app)
    history.commit(ctx, "projects", f"Approved the guide book: {title}",
                   [record, item, found.dir / GUIDE, timeline.path(ctx, app=app)])


# --- the part ---------------------------------------------------------------------------------------------------------

def guide_part(ctx: Context, cfg: Config, work: Work) -> Task | Wait | None:
    """W012: after the plan and its check, while a step is left: the run that writes the guide book, the wait for the
    user's yes, or (approved) nothing, and the briefs begin."""
    if work.progress is None or all(step.done for step in work.progress.steps):
        return None
    stands = state(work.dir)
    if stands == "ok":
        return None
    if stands == "unapproved" and not _half(work.dir):
        at = (_record(work.dir) or {}).get("agreed_at")
        since = float(at) if isinstance(at, (int, float)) and math.isfinite(at) else 0.0
        return Wait("guide_unapproved", since=since)
    if work_runs.used_up(ctx, cfg, work, "guide"):
        return Wait("failed_twice", {"what": "the guide book"})
    return work_runs.task(ctx, cfg, work_runs.build_of(ctx, work), "guide", "write the guide book")


# --- the run ----------------------------------------------------------------------------------------------------------

def _to_draft(work_dir: Path) -> None:
    """S036: move `GUIDE.md` to `.guide\\draft.md`, for the next run to finish."""
    draft = files.safe(work_dir, f"{GUIDE_DIR}/{DRAFT}")
    draft.parent.mkdir(exist_ok=True)
    files.rename(work_dir / GUIDE, draft)


def _setup(ctx: Context, task: Task) -> RunSetup:
    ready = work_runs.setup(ctx, task, may_write=(GUIDE,))
    work = work_runs.now(ctx, task)
    try:
        with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT), \
                ctx.lock(work_store.lock_key(work.app, work.id), timeout=journal.LOCK_TIMEOUT):
            stands = state(work.dir)
            if _there(work.dir / GUIDE) and (stands == "missing" or stands == "unapproved" and _half(work.dir)):
                _to_draft(work.dir)
    except files.Locked as err:
        raise work_runs.NotNow(registry.BUSY) from err
    task.data["before"] = _bytes(work.dir / GUIDE)
    task.data["manual"] = _text(work.dir / phases.MANUAL)
    return dataclasses.replace(ready, wrap_up_message=WRAP_UP)


def _prompt(ctx: Context, task: Task) -> str:
    work = work_runs.now(ctx, task)
    steps = work.progress.steps if work.progress else []
    built = sum(step.done for step in steps)
    m = _map(work.dir)
    parts = maps.built_by(m, steps) if m else []
    blocks = plan.blocks_text(ctx, work)
    values = work_runs.values(ctx, task, work, attached=ATTACHED)
    values.update(
        with_map=" with its map (the parts the user sees on the Map tab)" if parts else "",
        read_map="`MAP.md` (the product's parts, as the user sees them on the Map tab), " if m else "",
        question_part=", naming the part it is about" if parts else "",
        feature_sections=PARTS_FORMAT if parts else FEATURES_FORMAT,
        part_list=PART_LIST.format(parts="\n".join(
            f"- `{p.id}` ({p.name}): {step_numbers(ns)}" for p, ns in parts)) if parts else "",
        built_note=(f"{built} of the {len(steps)} steps are already built: where the guide describes something they "
                    "built, read their reports in `steps\\` so you describe it as it was actually built. ")
        if built else "",
        guide_draft=(f"\n**An earlier run's guide book isn't finished.** Its draft is "
                     f"`{GUIDE_DIR}\\{DRAFT}`: read it and finish it as `GUIDE.md` rather than starting again.\n")
        if (work.dir / GUIDE_DIR / DRAFT).is_file() else "",
        manual_part="",
        **guide_asks.prompt_values(ctx, ctx.config, work),
        blocks=f"\n**The building blocks the plan uses,** which the guide's product has:\n\n{blocks}\n" if blocks else "")
    return phases.render_prompt(ctx, "execute_guide.md", **values)


def _files(ctx: Context, task: Task) -> list[str]:
    return [str(work_store.work_dir(ctx, task.app or "", task.work or "") / GUIDE)]


def _settle(ctx: Context, task: Task, result: RunResult) -> Settled:
    """A finished guide book waits for the user's yes; one that isn't finished is kept as a draft, never as a guide to
    approve. Whether the file is this run's own is told by its text. One that lacks something of what it asks is sent
    back, and after the last try the user gets it with that written above it."""
    def take(work: Work) -> Settled:
        after = _bytes(work.dir / GUIDE)
        if after is None or not after.strip() or after == task.data.get("before"):
            return Settled(False, "the run wrote no guide book")
        text = _text(work.dir / GUIDE)
        if text is None or not result.stop.startswith("finished"):
            _to_draft(work.dir)
            why = "the run was cut short" if text is not None else "the guide book is over 512 KB or isn't UTF-8 text"
            return Settled(False, why, kept=(f"{GUIDE_DIR}/{DRAFT}",))
        lacks = missing(ctx, work, text)
        if lacks and not work_runs.last_try(ctx, Config(ctx.config), task):
            _to_draft(work.dir)
            work_runs.note_problems(work, "guide", lacks)
            many = "thing" if len(lacks) == 1 else "things"
            return Settled(False, f"the guide book lacks {len(lacks)} {many}: {lacks[0]}",
                           kept=(f"{GUIDE_DIR}/{DRAFT}", work_store.ITEM))
        if lacks:
            said = "".join(f"- {line}\n" for line in lacks)
            files.write_text(work.dir / GUIDE, "**What this guide book lacks** (a program checked it):\n\n"
                                               f"{said}\n{text.removeprefix(chr(0xfeff))}")
        agreed(ctx, work, approved=False)
        work_runs.note_problems(work, "guide", [])
        guide_asks.ask_waited(ctx, work)
        kept = [GUIDE, f"{GUIDE_DIR}/{AGREED}", f"{GUIDE_DIR}/{STATE}", work_store.ITEM]
        draft = work.dir / GUIDE_DIR / DRAFT
        if draft.exists():
            files.unlink(draft)
            kept.append(f"{GUIDE_DIR}/{DRAFT}")
        notes = ["the guide book is written and waits for your yes"]
        if missed := gaps(work.dir):
            notes.append(f"it has no section for {', '.join(missed)}")
        if lacks:
            notes.append("what it still lacks is written above it")
        if guide_asks.broken_wishes(ctx, work):
            notes.append("wishes.json can't be read, so no point of it is in the guide book")
        notes += [said for hook in after_guide if (said := hook(ctx, work, task.data.get("manual")))]
        return Settled(True, "; ".join(notes), kept=tuple(kept))

    return work_runs.settle(ctx, task, result, "guide book", take)


def _tries_key(task: Task) -> str:
    return runs.tries_key("execute", work=task.work, phase=task.phase, step=task.step)


phases.REGISTRY.register(phases.Phase(
    name="guide", flow="build", job="guide", role="guide", cost_key="guide", setup=_setup, prompt=_prompt,
    writable=_files, wrap_up_writable=_files, settle=_settle, tries_key=_tries_key))
