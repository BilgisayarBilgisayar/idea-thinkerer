"""An app's list of suggestions (SPEC 5.14, E84; G5 brief, step 112), in `projects\\<app>\\suggestions.json`: the
guesses only one run had, the builder's report, the pretend user and the weekly look at the use sums.

Nothing here starts work: `add` only writes the list, and `yes` is the user's own message to the app. A no is kept with
its reason and isn't offered again. A strict app's name is in no other list, and its own list gets nothing from `use`.
An open one that names an app which has turned strict since isn't offered any more: it isn't shown or accepted, and it
is dropped from the file by the next `add` or within a day (`drop_private`).
While a list can't be read it isn't written, so a no is never lost. Lock order: the journal, then `suggestions`.
"""
from __future__ import annotations

import math
import re
import secrets
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine import lanes
from ..store import apps, files, history, ideas, journal
from . import reply, rules

if TYPE_CHECKING:
    from ..context import Context

SOURCES = ("guess", "report", "pretend", "use")
STATES = ("open", "yes", "no")
WHENS = ("group", "try", "report", "about")
MAX_OPEN = 40
TEXT_CHARS, COST_CHARS, RESTS_CHARS, REASON_CHARS = 500, 100, 600, 500
REPORT_LINES = 3
NOT_OPEN = "That suggestion isn't open any more."
UNREADABLE = "The list of suggestions can't be read, so I won't change it until it is looked at."
_COSTS = re.compile(r"\(\s*now:\s*([^()]*?);\s*(?:later:\s*([^()]*?)|(much dearer later))\s*\)", re.IGNORECASE)
_NOTHING = re.compile(r"none\W*$", re.IGNORECASE)


class Unreadable(ValueError):
    """The list, or which apps are private, can't be known, so nothing is written."""


@dataclass(frozen=True)
class Suggestion:
    id: str
    text: str
    source: str
    now: str | None
    later: str | None
    dearer: bool
    rests_on: str
    state: str                       # "open", "yes" or "no"
    reason: str | None
    at: float                        # when it was offered; for a no, when it was said


def _rel(app: str) -> str:
    return f"projects/{app}/suggestions.json"


def _path(ctx: Context, app: str) -> Path:
    return apps.app_dir(ctx, app) / "suggestions.json"


def _row(value: Any) -> Suggestion | None:
    if not isinstance(value, dict):
        return None
    texts = [value.get(key) for key in ("id", "text", "rests_on")]
    optional = [value.get(key) for key in ("now", "later", "reason")]
    at = value.get("at")
    if not (all(isinstance(x, str) for x in texts) and all(x is None or isinstance(x, str) for x in optional)
            and texts[0] and texts[1] and value.get("source") in SOURCES and value.get("state") in STATES
            and isinstance(value.get("dearer"), bool)
            and isinstance(at, (int, float)) and not isinstance(at, bool) and math.isfinite(at)):
        return None
    return Suggestion(value["id"], value["text"], value["source"], value.get("now"), value.get("later"),
                      value["dearer"], value["rests_on"], value["state"], value.get("reason"), float(at))


def _read(ctx: Context, app: str) -> list[Suggestion]:
    """The list; [] when there is none; Unreadable when the file holds anything but whole rows."""
    path = _path(ctx, app)
    if not path.exists():
        return []
    value = files.read_json(path, None)
    rows = [_row(x) for x in value] if isinstance(value, list) else [None]
    if any(row is None for row in rows):
        raise Unreadable(UNREADABLE)
    return [row for row in rows if row is not None]


def _write(ctx: Context, app: str, rows: Sequence[Suggestion]) -> None:
    files.write_json(_path(ctx, app), [asdict(row) for row in rows])


def load(ctx: Context, app: str) -> list[Suggestion]:
    """The app's list, in the file's order; [] when there is none or it can't be read."""
    try:
        return _read(ctx, app)
    except (Unreadable, apps.AppError):
        return []


def _listed(ctx: Context, app: str) -> str | None:
    """The app's name as it is spelled, None when there is no such app."""
    return next((a.name for a in apps.apps(ctx, sync=False) if a.name.casefold() == app.casefold()), None)


def _one_line(value: Any, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.encode("utf-8", "replace").decode("utf-8").split())[:limit].rstrip()


def _offered(found: Mapping[str, Any], at: float) -> Suggestion | None:
    """A found suggestion as a row of the list: the id, the state and the time are the program's."""
    text, source = _one_line(found.get("text"), TEXT_CHARS), found.get("source")
    if not text or not ideas.fingerprint(text) or not isinstance(source, str) or source not in SOURCES:
        return None
    return Suggestion("s" + secrets.token_hex(4), text, source, _one_line(found.get("now"), COST_CHARS) or None,
                      _one_line(found.get("later"), COST_CHARS) or None, found.get("dearer") is True,
                      _one_line(found.get("rests_on"), RESTS_CHARS), "open", None, at)


def _capped(rows: list[Suggestion]) -> list[Suggestion]:
    """At most `MAX_OPEN` open ones: the oldest from `use` go first, then the oldest."""
    open_ = [row for row in rows if row.state == "open"]
    open_.sort(key=lambda row: (row.source != "use", row.at))
    gone = {row.id for row in open_[:max(len(open_) - MAX_OPEN, 0)]}
    return [row for row in rows if row.id not in gone]


def _other_strict(ctx: Context, app: str) -> list[str]:
    """The names and titles of the strict apps other than `app`; Unreadable when which are strict isn't known."""
    from . import learn                      # learn imports this module
    try:
        strict = learn.strict_names(ctx)
    except ValueError as err:
        raise Unreadable(str(err)) from None
    return [word for low, words in strict.items() if low != app.casefold() for word in words]


def _names(row: Suggestion, others: Sequence[str]) -> bool:
    """Whether a field of the row says one of those names, in any form."""
    said = rules.folded(" \n ".join(x for x in (row.text, row.now, row.later, row.rests_on) if x))
    return any(rules.said_in(said, word) for word in others)


def _withdrawn(row: Suggestion, others: Sequence[str]) -> bool:
    """An open one that names another app which is strict now: it isn't offered any more. A yes or a no stays."""
    return row.state == "open" and _names(row, others)


def add(ctx: Context, app: str, found: Sequence[Mapping[str, Any]]) -> int:
    """Put what was found on the app's list; how many were new. Unreadable when the list or the strict apps can't be
    known. An app that isn't there gets nothing."""
    name = _listed(ctx, app)
    if name is None:
        return 0
    others = _other_strict(ctx, name)
    private = rules.strict_app(ctx, name)
    fresh: list[Suggestion] = []
    for item in found:
        row = _offered(item, ctx.clock())
        if row is not None and not (private and row.source == "use") and not _names(row, others):
            fresh.append(row)
    if not fresh:
        return 0
    with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT), ctx.lock("suggestions"):
        old = _read(ctx, name)
        rows = [row for row in old if not _withdrawn(row, others)]
        marks = {ideas.fingerprint(row.text): n for n, row in enumerate(rows)}
        new: set[str] = set()
        for row in fresh:
            at = marks.get(ideas.fingerprint(row.text))
            if at is None:
                marks[ideas.fingerprint(row.text)] = len(rows)
                rows.append(row)
                new.add(row.id)
                continue
            first = rows[at]
            if first.state == "open" and row.rests_on and row.rests_on not in first.rests_on:
                both = "; ".join(x for x in (first.rests_on, row.rests_on) if x)
                rows[at] = replace(first, rests_on=both[:RESTS_CHARS])
        rows = _capped(rows)
        if rows != old:
            _write(ctx, name, rows)
    if rows != old:
        history.commit(ctx, "projects", f"Suggestions for {name}", [_path(ctx, name)])
    return sum(row.id in new for row in rows)


def drop_private(ctx: Context) -> bool:
    """Take out of every app's list what isn't offered any more, so the file its runs can read is clean also when nothing
    is added. False, with nothing dropped, when which apps are strict isn't known."""
    for app in apps.apps(ctx, sync=False):
        try:
            if not _path(ctx, app.name).exists():
                continue
            others = _other_strict(ctx, app.name)
        except apps.AppError:
            continue
        except Unreadable:
            return False
        try:
            with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT), ctx.lock("suggestions"):
                old = _read(ctx, app.name)
                rows = [row for row in old if not _withdrawn(row, others)]
                if rows != old:
                    _write(ctx, app.name, rows)
        except (OSError, Unreadable, files.Locked) as err:      # one list never stops the others
            ctx.log.warning("a list of suggestions wasn't looked through (%s)", type(err).__name__)
            continue
        if rows != old:
            history.commit(ctx, "projects", f"Suggestions for {app.name} that are private now", [_path(ctx, app.name)])
    return True


def from_report(text: str) -> list[dict[str, Any]]:
    """The first three lines of a step report's "## Ideas this opened"; a line's indented lines belong to it."""
    bullets: list[str] = []
    inside = False
    for line in text.removeprefix("\ufeff").replace("\r\n", "\n").split("\n"):
        if line.startswith("## "):
            inside = line[3:].strip().casefold() == "ideas this opened"
        elif not inside or not line.strip():
            continue
        elif line.startswith(("- ", "* ")):
            bullets.append(line[2:].strip())
        elif line[0].isspace() and bullets:
            bullets[-1] += " " + line.strip()
    out: list[dict[str, Any]] = []
    for bullet in [b for b in bullets if not _NOTHING.match(b)][:REPORT_LINES]:
        said = " ".join(bullet.split())
        costs = _COSTS.search(said)
        idea = " ".join((said[:costs.start()] + said[costs.end():]).split()) if costs else said
        out.append({"text": idea, "source": "report", "rests_on": "a step's report",
                    "now": costs[1] if costs else None, "later": costs[2] if costs else None,
                    "dearer": "much dearer later" in said.casefold()})
    return out


def shown(ctx: Context, app: str, when: str) -> list[Suggestion]:
    """The open ones a moment shows: when a group ends the much dearer ones, else all. None that names an app which is
    strict now, and none at all while that isn't known. ValueError for no such moment."""
    if when not in WHENS:
        raise ValueError(f"not a moment to show suggestions: {when!r}")
    found = [s for s in load(ctx, app) if s.state == "open" and (when != "group" or s.dearer)]
    if not found:
        return []
    try:
        others = _other_strict(ctx, app)
    except Unreadable:
        return []
    return [s for s in found if not _withdrawn(s, others)]


def _open(rows: Sequence[Suggestion], id: str) -> Suggestion:
    for row in rows:
        if row.id == id and row.state == "open":
            return row
    raise ValueError(NOT_OPEN)


def _answered(ctx: Context, app: str, id: str, state: str, *, was: str = "open", reason: str | None = None,
              at: float | None = None) -> None:
    """Set one suggestion's state from `was`, under the list's lock (the caller holds the journal's)."""
    with ctx.lock("suggestions"):
        rows = _read(ctx, app)
        if was == "open":
            _open(rows, id)
        _write(ctx, app, [replace(r, state=state, reason=reason, at=r.at if at is None else at)
                          if r.id == id and r.state == was else r for r in rows])


def yes(ctx: Context, app: str, id: str, **as_a_message: Any) -> int:
    """The user's yes: its text is their message to the app, sent as any other (`reply.send` with what the page gives a
    message: `wish`, `paths`, `task`), and it is marked inside that action, before the page's `wish`, so two presses
    give one message and Take it back opens it again. The message's seq; ValueError when it isn't open. Whether it names
    an app that is strict now is looked at again inside the action."""
    name = _listed(ctx, app)
    if name is None:
        raise ValueError(NOT_OPEN)
    row = _open(_read(ctx, name), id)
    if _withdrawn(row, _other_strict(ctx, name)):
        raise ValueError(NOT_OPEN)
    text = row.text
    wish: Callable[[journal.Action], None] | None = as_a_message.pop("wish", None)
    paths = [*as_a_message.pop("paths", ()), _rel(name)]
    marked = False

    def mark(act: journal.Action) -> None:
        nonlocal marked
        if _withdrawn(_open(_read(ctx, name), id), _other_strict(ctx, name)):
            raise ValueError(NOT_OPEN)
        _answered(ctx, name, id, "yes")
        marked = True
        if wish is not None:
            wish(act)

    try:
        seq = reply.send(ctx, lanes.Owner(app=name), text, wish=mark, paths=paths, **as_a_message)
    except BaseException:
        if marked:                                       # the message was taken out again, so it is open again
            try:
                with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
                    _answered(ctx, name, id, "open", was="yes")
            except (OSError, ValueError, files.Locked) as err:
                ctx.log.warning("a suggestion that wasn't sent stays marked (%s)", type(err).__name__)
        raise
    history.commit(ctx, "projects", f"Yes to a suggestion for {name}", [_path(ctx, name)])
    return seq


def no(ctx: Context, app: str, id: str, reason: str = "") -> None:
    """The user's no, with its reason when they give one. One action, which can be taken back."""
    why = reason.strip()
    if len(why) > REASON_CHARS:
        raise ValueError(f"the reason is longer than {REASON_CHARS} characters")
    name = _listed(ctx, app)
    if name is None:
        raise ValueError(NOT_OPEN)
    _open(_read(ctx, name), id)
    with journal.action(ctx, "suggestion-no", "No to a suggestion", [_rel(name)], app=name):
        _answered(ctx, name, id, "no", reason=why or None, at=ctx.clock())
    history.commit(ctx, "projects", f"No to a suggestion for {name}", [_path(ctx, name)])
