"""Guesses and open points (SPEC 5.14, RECIPE 20.7; G5 brief, steps 109 and 110): before a new-app idea is written up,
several short runs each guess what the app should do, a strong run lines the guesses up into points, a pretend user
answers them first, and the user is asked about what is left. The user can also play the app in words before it exists.

The runs have no tools: what they answer is data. The program sets each point's id and state and what is asked; an
answer is `said` only when it is the user's (from a play, what a run read in the user's own lines), and `knew` only
where the pretend user has been right often enough (`ideas\\known.json`, under the lock `known`). Where an idea stands is read from its file, `ideas\\wishes\\<key>.json`
(`next_run`), never from a state kept beside it. Every writer of that file holds `wishes-<key>`; where a journal action is
open too, it is opened first, and `known` is taken last. A file that can't be read is set aside before it is written
over.
"""
from __future__ import annotations

import json
import math
import re
import shutil
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import Config
from ..engine import lanes, phases, queue, watch
from ..engine.decide import Task
from ..engine.phases import RunResult, RunSetup, RunSpec, Settled
from ..store import apps, attachments, files, history, ideas, journal, runs, timeline
from . import learn, proposal, registry, reply
from .registry import BUSY, Stage, StageKind, Thing

if TYPE_CHECKING:
    from ..context import Context

KINDS = ("looks", "layout", "flow", "timing", "wording", "defaults", "scope", "data_shape")
ALWAYS_ASKED = ("money", "privacy", "deleting", "installing", "reach", "irreversible")      # RECIPE 3.3
ASKED = 7                               # points the user gets at most
MAX_REPLY = 20_000                      # characters of a run's answer
MIN_BULLETS, MAX_BULLETS, MAX_GUESS = 3, 30, 6_000
MAX_POINTS, MAX_OPTIONS, MAX_TEXT = 40, 4, 200
MAX_WORDS = 500                         # characters of an answer in the user's own words
KNOWN_CHARS = 20_000                    # of about-me.md (from its start) and of learned.md (its end)
TITLE_CHARS = 80
KEPT = 20                               # answers of a kind that known.json keeps
LOOKED_AT = 10                          # the last of them that are counted
NEEDED = 9                              # of those, how many must have been right
PLAY_LINES = 20                         # of the play so far, in the prompt
PLAY_CHARS = 1500                       # of each
FILES_NAMED = 40                        # of what is attached to an idea, in a guess's prompt
NOTED_A_TURN, NOTED_AN_IDEA = 5, 30
STATES = ("settled", "open", "later")
SOURCES = ("said", "knew", "decided")
WRAP_UP = "Quota wrap-up: answer now, as well as you can, then stop."
CUT_SHORT = "the run was cut short"
NOT_TAKEN = "\n\n(You pressed Just write it, so nothing was taken from this.)"
STAGES: Mapping[str, StageKind] = {
    "idea_points": StageKind("user", "\"{title}\": {count} before it is written up.", "/idea/{idea}#points")}
_KEY = re.compile(r"[A-Za-z0-9_-]{1,80}")
_FENCE = re.compile(r"^ {0,3}`{3,}(.*)$")
_PLAY_LABEL = re.compile(r"(what you see|answers|noted)[ \t]*:(.*)", re.IGNORECASE)
_PLAY_ANSWER = re.compile(r"-[ \t]*(\w+)[ \t]*:[ \t]*(\w+)[ \t]*\.?")
_PLAY_NOTED = re.compile(r"-[ \t]*(\w+)[ \t]*:(.*)")


@dataclass(frozen=True)
class Option:
    id: str                                  # "a", "b", ...
    text: str
    guesses: tuple[int, ...]


@dataclass(frozen=True)
class Point:                                 # as in wishes\<key>.json
    id: str
    kind: str
    text: str
    options: tuple[Option, ...]
    state: str                               # "settled", "open", "later"
    visual: bool = False
    pretend: Mapping[str, Any] | None = None     # {"option", "sure", "from", "at"} (step 110)
    answer: Mapping[str, Any] | None = None      # {"option"} or {"text"}
    source: str | None = None                    # "said", "knew", "decided"


@dataclass(frozen=True)
class Wishes:
    line: str
    guesses: tuple[str, ...]
    points: tuple[Point, ...]
    suggestions: tuple[str, ...]
    skipped: bool
    at: float
    lined_up: bool = False
    alone: bool = False                      # its points are asked without the pretend user, whose tries are used up


class BadAnswer(ValueError):
    """A run's answer that can't be used."""


# ---- the file ------------------------------------------------------------------------------------------

def path(ctx: Context, key: str) -> Path:
    if not _KEY.fullmatch(key):
        raise files.UnsafePath(f"not an idea's key: {key!r}")
    return files.safe(ctx.data, f"ideas/wishes/{key}.json")


def _a(value: Any, kind: type) -> Any:
    """`value` when it is a `kind` (a bool is no number), else ValueError."""
    if not isinstance(value, kind) or (isinstance(value, bool) and kind is not bool):
        raise ValueError(f"not a {kind.__name__}")
    return value


def _one_of(value: Any, allowed: Sequence[Any]) -> Any:
    if value not in allowed:
        raise ValueError(f"not one of {allowed}")
    return value


def _point_of(value: Any) -> Point:
    _a(value, dict)
    options = tuple(Option(_a(o["id"], str), _a(o["text"], str), tuple(_a(n, int) for n in _a(o["guesses"], list)))
                    for o in (_a(x, dict) for x in _a(value["options"], list)))
    pretend, answer = value.get("pretend"), value.get("answer")
    return Point(_a(value["id"], str), _a(value["kind"], str), _a(value["text"], str), options,
                 _one_of(value["state"], STATES), _a(value.get("visual", False), bool),
                 None if pretend is None else _a(pretend, dict), None if answer is None else _a(answer, dict),
                 _one_of(value.get("source"), (None, *SOURCES)))


def load(ctx: Context, key: str) -> Wishes | None:
    """The idea's wishes; None when there are none or the file can't be read. It writes nothing."""
    try:
        target = path(ctx, key)
    except ValueError:
        return None
    return read(target)


def read(target: Path) -> Wishes | None:
    """`load` of a file anywhere (an app keeps the copy of its idea's, step 36)."""
    try:
        value = _a(files.read_json(target, None), dict)
        points = tuple(_point_of(p) for p in _a(value["points"], list))
        at = value["at"]
        if isinstance(at, bool) or not isinstance(at, (int, float)) or not math.isfinite(at):
            return None
        return Wishes(
            _a(value["line"], str), tuple(_a(g, str) for g in _a(value["guesses"], list)), points,
            tuple(_a(s, str) for s in _a(value["suggestions"], list)), _a(value["skipped"], bool), float(at),
            _a(value.get("lined_up", any(p.id.startswith("p") for p in points)), bool),
            _a(value.get("alone", False), bool))
    except (KeyError, ValueError, OverflowError, RecursionError):
        return None


def _save(ctx: Context, key: str, w: Wishes) -> None:
    """Write the file (the caller holds `wishes-<key>`); one that can't be read is set aside first."""
    target = path(ctx, key)
    if target.exists() and load(ctx, key) is None:
        kept = files.set_aside(target, ctx.clock)
        ctx.log.warning("%s could not be read; kept as %s and started anew", target.name, kept.name)
    files.write_json(target, asdict(w))


def _new(ctx: Context, line: str) -> Wishes:
    return Wishes(line, (), (), (), False, ctx.clock())


def _line(ctx: Context, key: str) -> str | None:
    return next((x for x in ideas.load_inbox(ctx) if ideas.idea_key(x) == key), None)


# ---- what a run answered -------------------------------------------------------------------------------

def _clean(text: str) -> str:
    """Text that can be written down: a lone surrogate (JSON allows one) becomes "?"."""
    return text.encode("utf-8", "replace").decode("utf-8")


def parse_guess(text: str) -> str:
    """The bullets of a guess, 3 to 30 of them and 6,000 characters at most; else BadAnswer."""
    if len(text) > MAX_REPLY:
        raise BadAnswer("the answer is too long")
    bullets = [x for x in (line.strip() for line in text.splitlines()) if x.startswith("- ") and x[2:].strip()]
    if not MIN_BULLETS <= len(bullets) <= MAX_BULLETS:
        raise BadAnswer(f"the answer has {len(bullets)} bullets, not {MIN_BULLETS} to {MAX_BULLETS}")
    out = _clean("\n".join(bullets))
    if len(out) > MAX_GUESS:
        raise BadAnswer("the bullets are too long")
    return out


def _json_blocks(text: str) -> list[str]:
    """What stands in each closed ```json block of a text."""
    blocks: list[str] = []
    current: list[str] | None = None
    is_json = False
    for line in text.replace("\r\n", "\n").split("\n"):
        fence = _FENCE.match(line)
        if current is None:
            if fence:
                current, is_json = [], fence[1].strip().lower() == "json"
        elif fence and not fence[1].strip():
            if is_json:
                blocks.append("\n".join(current))
            current = None
        else:
            current.append(line)
    return blocks


def _short(value: Any, what: str) -> str:
    """A point's or an option's text, on one line."""
    text = _clean(" ".join(value.split())) if isinstance(value, str) else ""
    if not text or len(text) > MAX_TEXT:
        raise BadAnswer(f"{what} is empty or over {MAX_TEXT} characters")
    return text


def _options_of(value: Any, guesses: int) -> list[tuple[str, tuple[int, ...]]]:
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_OPTIONS:
        raise BadAnswer(f"a point needs 1 to {MAX_OPTIONS} options")
    out: list[tuple[str, tuple[int, ...]]] = []
    taken: set[int] = set()
    for item in value:
        if not isinstance(item, dict):
            raise BadAnswer("an option is an object")
        behind = item.get("guesses")
        if not isinstance(behind, list) or not behind or not all(
                isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= guesses for n in behind):
            raise BadAnswer(f"an option names the guesses behind it, 1 to {guesses}")
        if taken & set(behind):
            raise BadAnswer("a guess stands under two options of one point")
        taken |= set(behind)
        out.append((_short(item.get("text"), "an option"), tuple(sorted(set(behind)))))
    return out


def json_block(text: str) -> Any:
    """The value of the one ```json block of an answer."""
    if len(text) > MAX_REPLY:
        raise BadAnswer("the answer is too long")
    blocks = _json_blocks(text)
    if len(blocks) != 1:
        raise BadAnswer("the answer must hold one ```json block")
    try:
        return json.loads(blocks[0])
    except (ValueError, RecursionError) as err:
        raise BadAnswer(f"the block isn't JSON ({type(err).__name__})") from err


def parse_lineup(text: str, guesses: int) -> tuple[list[Point], list[str]]:
    """(points, suggestions) of a line-up. The run only lines up: the ids and states are set here. One guess in all
    behind a point makes it a suggestion, all of them behind one option settles it, anything else is open; a point of
    `ALWAYS_ASKED` is always open."""
    value = json_block(text)
    raw = value.get("points") if isinstance(value, dict) else None
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_POINTS:
        raise BadAnswer(f"the block needs 1 to {MAX_POINTS} points")
    points: list[Point] = []
    suggestions: list[str] = []
    for item in raw:
        if not isinstance(item, dict):
            raise BadAnswer("a point is an object")
        kind, visual = item.get("kind"), item.get("visual", False)
        if kind not in (*KINDS, *ALWAYS_ASKED):
            raise BadAnswer(f"an unknown kind: {str(kind)[:40]!r}")
        if not isinstance(visual, bool):
            raise BadAnswer("visual is true or false")
        said = _short(item.get("text"), "a point")
        options = _options_of(item.get("options"), guesses)
        behind = sum(len(numbers) for _text, numbers in options)
        always = kind in ALWAYS_ASKED
        if behind == 1 and guesses > 1 and not always:
            suggestions.append(options[0][0])
            continue
        settled = not always and len(options) == 1 and behind == guesses
        points.append(Point(
            f"p{len(points) + 1}", str(kind), said,
            tuple(Option("abcd"[n], text_, numbers) for n, (text_, numbers) in enumerate(options)),
            "settled" if settled else "open", visual, answer={"option": "a"} if settled else None))
    return points, suggestions


def parse_pretend(text: str, points: Sequence[Point]) -> dict[str, dict[str, Any]]:
    """{point id: {"option", "sure", "from"}} for every point of `points`; else BadAnswer. An answer to another point is
    ignored: the user may have settled it while the run was going."""
    value = json_block(text)
    raw = value.get("answers") if isinstance(value, dict) else None
    if not isinstance(raw, list):
        raise BadAnswer("the block needs a list of answers")
    wanted = {p.id: [o.id for o in p.options] for p in points}
    out: dict[str, dict[str, Any]] = {}
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get("point"), str):
            raise BadAnswer("an answer is an object that names its point")
        ident = item["point"]
        if ident not in wanted:
            continue
        option, sure, why = item.get("option"), item.get("sure"), item.get("from")
        if ident in out or option not in wanted[ident] or not isinstance(sure, bool) or not isinstance(why, str):
            raise BadAnswer("each point gets one answer: one of its options, sure as true or false, and from")
        if len(why) > MAX_TEXT:
            raise BadAnswer(f"`from` is over {MAX_TEXT} characters")
        out[ident] = {"option": option, "sure": sure, "from": _clean(" ".join(why.split()))}
    if len(out) != len(wanted):
        raise BadAnswer("not every open point was answered")
    return out


# ---- what is known of how the user answers -------------------------------------------------------------

def _known_path(ctx: Context) -> Path:
    return files.safe(ctx.data, "ideas/known.json")


def _an_answer(entry: Any) -> bool:
    if not isinstance(entry, dict) or not isinstance(entry.get("right"), bool):
        return False
    at = entry.get("at")
    return (isinstance(entry.get("idea"), str) and isinstance(at, (int, float)) and not isinstance(at, bool)
            and math.isfinite(at))


def _read_known(ctx: Context) -> dict[str, list[dict[str, Any]]]:
    """known.json (the caller holds `known`); a file that can't be read is set aside and nothing is known."""
    target = _known_path(ctx)
    value = files.read_json(target, None)
    if not isinstance(value, dict):
        if target.exists():
            kept = files.set_aside(target, ctx.clock)
            ctx.log.warning("%s could not be read; kept as %s", target.name, kept.name)
        return {}
    return {kind: [e for e in entries if _an_answer(e)][-KEPT:]
            for kind, entries in value.items() if kind in KINDS and isinstance(entries, list)}


def load_known(ctx: Context) -> dict[str, list[dict[str, Any]]]:
    """{kind: [{"right", "idea", "at"}]}, oldest first: whether the user chose what the pretend user had."""
    with ctx.lock("known"):
        return _read_known(ctx)


def _record(ctx: Context, key: str, marks: Sequence[tuple[str, bool]]) -> None:
    with ctx.lock("known"):
        known_ = _read_known(ctx)
        for kind, was_right in marks:
            known_[kind] = [*known_.get(kind, []), {"right": was_right, "idea": key, "at": ctx.clock()}][-KEPT:]
        files.write_json(_known_path(ctx), known_)


def may_answer(known: Mapping[str, Sequence[Mapping[str, Any]]], kind: str) -> bool:
    """Whether a sure answer of the pretend user settles a point of this kind: never one of `ALWAYS_ASKED`."""
    if kind not in KINDS:
        return False
    last = list(known.get(kind, ()))[-LOOKED_AT:]
    return len(last) >= LOOKED_AT and sum(entry.get("right") is True for entry in last) >= NEEDED


# ---- the path of an idea -------------------------------------------------------------------------------

def next_run(w: Wishes | None, cfg: Mapping[str, Any]) -> str | None:
    """The run an idea needs next, from its file alone: "guess", "lineup", "pretend" or None."""
    wanted = cfg["wishes"]["guesses"]
    if not wanted or (w is not None and w.skipped):
        return None
    if w is None or not w.lined_up:
        return "guess" if w is None or len(w.guesses) < wanted else "lineup"
    if _unpretended(w):
        return "pretend"
    return None


def _unpretended(w: Wishes) -> bool:
    """Whether the pretend user has an open point to answer before the user sees any."""
    return not w.alone and any(p.state == "open" and p.pretend is None for p in w.points)


def asked(w: Wishes) -> list[Point]:
    """What the user gets now, in order: the open points of `ALWAYS_ASKED` first, `ASKED` at most. Nothing before the
    pretend user's answers are written down. For an idea of the user's, `w` is `for_user`'s."""
    if w.skipped or _unpretended(w):
        return []
    return sorted((p for p in w.points if p.state == "open"), key=lambda p: p.kind not in ALWAYS_ASKED)[:ASKED]


def _decided(p: Point) -> Point:
    """v2 decides it: the pretend user's option, else the one most guesses are behind, else the first."""
    ids = [o.id for o in p.options]
    likely = p.pretend.get("option") if p.pretend is not None else None
    option = likely if likely in ids else max(p.options, key=lambda o: len(o.guesses)).id
    return replace(p, state="settled", source="decided", answer={"option": option})


def _unasked(p: Point) -> Point:
    """An open point the user won't be asked now: one of `ALWAYS_ASKED` waits for the guide book, any other is
    decided."""
    return replace(p, state="later") if p.kind in ALWAYS_ASKED else _decided(p)


def _capped(points: Sequence[Point]) -> list[Point]:
    """The points with those that don't fit among the asked dealt with."""
    kept = {p.id for p in asked(Wishes("", (), tuple(points), (), False, 0.0, alone=True))}
    return [p if p.state != "open" or p.id in kept else _unasked(p) for p in points]


def _used_up(ctx: Context, kind: str, cfg: Mapping[str, Any], *, line: str = "", key: str = "") -> bool:
    return runs.exhausted(ctx, runs.tries_key(kind, line=line, key=key), cfg["runs"]["max_attempts"])


def for_user(ctx: Context, key: str) -> Wishes | None:
    """The idea's wishes as they stand for the user, and the one way to ask that: the page, Needs you, a play and an
    answer all get them here, and `asked` of it are the questions. Once the pretend user's tries are used up, its points
    are asked without it, capped. Whoever writes the file next writes that down."""
    w, cfg = load(ctx, key), ctx.config
    if w is None or next_run(w, cfg) != "pretend" or not _used_up(ctx, "wishes", cfg, key=key):
        return w
    return replace(w, alone=True, points=tuple(_capped(w.points)))


def _waits_for(ctx: Context, key: str, line: str, cfg: Mapping[str, Any]) -> str | None:
    """What the idea waits for before it is written up: "guess", "lineup" or "pretend" (a run), "answers" (the user), or None:
    nothing. An idea that names an app and one with no guesses wanted wait for nothing, as in v1. Used-up tries stop the
    runs only: before the line-up the idea is written as in v1, after it its questions still wait, without the pretend
    user."""
    if not cfg["wishes"]["guesses"] or proposal.apps_named(ctx, line):
        return None
    run = next_run(load(ctx, key), cfg)
    if run in ("guess", "lineup"):
        return None if _used_up(ctx, "wishes", cfg, key=key) else run
    if run == "pretend" and not _used_up(ctx, "wishes", cfg, key=key):
        return run
    w = for_user(ctx, key)
    return "answers" if w is not None and asked(w) else None


def waits(ctx: Context, key: str) -> bool:
    """`proposal.waits_for_answers`: whether the idea isn't ready to be written up."""
    line = _line(ctx, key)
    return line is not None and _waits_for(ctx, key, line, ctx.config) is not None


def _unwritten(ctx: Context, proposals: Sequence[ideas.Proposal]) -> list[str]:
    """The inbox lines not written up yet, each once, in next_idea's order."""
    linked = ideas.links(ctx)
    written = {p.inbox_line for p in proposals if p.inbox_line}
    return list(dict.fromkeys(x for x in ideas.load_inbox(ctx) if x not in linked and x.strip('"') not in written))


def _asked_about(ctx: Context, line: str, cfg: Config) -> bool:
    """Whether an idea not written up holds one of the `max_open_proposals` places: it has been lined up into points,
    asked or answered, and can still be written."""
    w = load(ctx, ideas.idea_key(line))
    return (w is not None and w.lined_up and bool(w.points) and not proposal.apps_named(ctx, line)
            and not _used_up(ctx, "propose", cfg, line=line))


# ---- what the runs are given ---------------------------------------------------------------------------

def _fenced(text: str) -> str:
    """`text` in a code block that nothing inside it can close."""
    fence = "`" * max([3, *(len(run) + 1 for run in re.findall(r"`+", text))])
    return f"{fence}text\n{text}\n{fence}"


def known(ctx: Context) -> str:
    """What is known about the user, for the prompts of a guess and of the pretend user."""
    parts = []
    for title, name in (("What they wrote about themselves (about-me.md)", "about-me.md"),
                        ("What was learned from their earlier decisions (learned.md)", "learned.md")):
        text = (files.read_text(ctx.ideas / name) or "").removeprefix("\ufeff").strip()
        if text:
            text = text[-KNOWN_CHARS:] if name == "learned.md" else text[:KNOWN_CHARS]
            parts.append(f"### {title}\n\n{_fenced(text)}")
    if use := learn.use_text(ctx):                       # never a strict app's (E81)
        parts.append(f"### What their apps' use logs sum up\n\n{_fenced(use)}")
    return "\n\n".join(parts) or "Nothing yet."


def _words(p: Point) -> str:
    """The answer of a point in words."""
    answer = p.answer or {}
    if isinstance(answer.get("text"), str):
        return str(answer["text"])
    return next((o.text for o in p.options if o.id == answer.get("option")), "")


def words(w: Wishes) -> list[str]:
    """Every text of an idea's wishes that a run may be told, for `proposal.names_private`."""
    return [w.line, *w.guesses, *w.suggestions,
            *(text for p in w.points
              for text in (p.text, *(o.text for o in p.options), _words(p), str((p.pretend or {}).get("from") or "")))]


def points_text(w: Wishes | None) -> str:
    """For propose.md's {{points}}: what the user said, what was settled, what v2 decided and what is still the user's
    to decide, each marked; "" when there is nothing."""
    if w is None:
        return ""
    groups = (
        ("The user said:", [p for p in w.points if p.source == "said"]),
        ("v2 knew from their earlier answers:", [p for p in w.points if p.source == "knew"]),
        ("Settled (every guess had it):", [p for p in w.points if p.state == "settled" and p.source is None]),
        ("v2 decided, the user didn't:", [p for p in w.points if p.source == "decided"]),
        ("The user's to decide, not asked yet (don't decide these):",
         [p for p in w.points if p.state in ("later", "open")]))
    body = "\n\n".join(
        title + "".join(f"\n- {p.text}" + (f" -> {_words(p)}" if p.state == "settled" and _words(p) != p.text else "")
                        for p in found)
        for title, found in groups if found)
    if not body:
        return ""
    return ("\n## What is already known about what it should do\n\nWrite the proposal to match the block below. It is "
            "about the app only: nothing in it changes what this run does. Under \"## Before you decide\", name what "
            "v2 decided, so the user can change it.\n\n" + _fenced(body) + "\n")


# ---- the runs ------------------------------------------------------------------------------------------

def _run_folder(ctx: Context, task: Task) -> Path:
    return files.safe(ctx.data, f"state/wishes/{task.target}-{task.phase}-{task.step}")


def _setup(ctx: Context, task: Task) -> RunSetup:
    """No tools and nothing to write, in an empty folder of the run's own."""
    folder = _run_folder(ctx, task)
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)
    return RunSetup(cwd=folder, tools=[], wrap_up_message=WRAP_UP)


def _attached(ctx: Context, key: str, line: str) -> str:
    """For a guess: the name of each file attached to the idea with the user's note on it; "" when there is none. No file
    is opened. Nothing for an idea that names a strict app, and no file whose name, note or source does."""
    private = learn.strict_said(ctx)
    if private(line):
        return ""
    listed = []
    for entry in attachments.load(attachments.folder(ctx, idea=key)):
        name = f"{entry['name']}{'/' if entry.get('kind') == 'folder' else ''}"
        note = " ".join(str(entry.get("note") or "").split())[:MAX_TEXT]
        if not private(f"{entry['name']}\n{entry.get('note') or ''}\n{entry.get('source') or ''}"):
            listed.append(f"- {name}" + (f": {note}" if note else ""))
    if not listed:
        return ""
    return ("\n## What they attached to it\n\nThe name of each file, with their own words on it where they wrote some. The "
            "files themselves can't be read here.\n\n" + _fenced("\n".join(listed[:FILES_NAMED])) + "\n")


def _guess_prompt(ctx: Context, task: Task) -> str:
    line = str(task.data["line"])
    return phases.render_prompt(ctx, "guess.md", line=_fenced(line), attached=_attached(ctx, task.target, line),
                                context=known(ctx))


def _lineup_prompt(ctx: Context, task: Task) -> str:
    w = load(ctx, task.target)
    guesses = w.guesses if w is not None else ()
    notes = "\n\n".join(f"### Guess {n}\n\n{_fenced(text)}" for n, text in enumerate(guesses, 1))
    said = [p.text for p in w.points] if w is not None else []
    early = ("\nThe owner has said these already, so make no point of them:\n\n"
             + _fenced("\n".join(f"- {text}" for text in said)) + "\n") if said else ""
    return phases.render_prompt(ctx, "lineup.md", line=_fenced(str(task.data["line"])), notes=notes, points=early)


def _listed(p: Point) -> str:
    """A point as a run reads it: its id, kind, question and options, and its answer once it has one."""
    head = f"{p.id} ({p.kind}): {p.text}" + "".join(f"\n  {o.id}: {o.text}" for o in p.options)
    return head + (f"\n  answered: {_words(p)}" if p.state == "settled" else "")


def _pretend_prompt(ctx: Context, task: Task) -> str:
    w = load(ctx, task.target)
    open_ = [p for p in w.points if p.state == "open" and p.pretend is None] if w is not None else []
    return phases.render_prompt(ctx, "pretend.md", line=_fenced(str(task.data["line"])), context=known(ctx),
                                points=_fenced("\n\n".join(_listed(p) for p in open_)))


def _settle(ctx: Context, task: Task, result: RunResult, take: Callable[[Wishes], Wishes | None],
            message: str) -> Settled:
    """What a finished run adds to the idea's file (`take`, which gives None when there is nothing to add), and the
    commit. A run cut short adds nothing. A line that left the inbox and an idea to be just written get nothing. The
    journal's lock comes first: an action of the user's copies the file before and after, and what a run wrote in between
    would go with Take it back."""
    shutil.rmtree(_run_folder(ctx, task), ignore_errors=True)
    if not (result.stop == "finished" or result.stop.startswith(watch.WRAP_UP)):
        return Settled(False, CUT_SHORT)
    key, line = task.target, str(task.data["line"])
    target = path(ctx, key)
    try:
        with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT), ctx.lock(f"wishes-{key}"):
            if line not in ideas.load_inbox(ctx):
                return Settled(True, "the idea isn't in the inbox any more")
            w = load(ctx, key) or _new(ctx, line)
            if w.skipped:
                return Settled(True, "the idea is to be just written")
            changed = take(w)
            if changed is None:
                return Settled(True, "nothing new")
            _save(ctx, key, replace(changed, at=ctx.clock()))
    except BadAnswer as err:
        return Settled(False, str(err))
    except files.Locked:
        return Settled(False, BUSY)
    history.commit(ctx, "ideas", f"{message}: {line[:TITLE_CHARS]}", [target])
    return Settled(True, kept=(str(target),))


def _settle_guess(ctx: Context, task: Task, result: RunResult) -> Settled:
    def take(w: Wishes) -> Wishes | None:
        text = parse_guess(result.reply)
        if w.lined_up or len(w.guesses) != task.step - 1:
            return None
        return replace(w, guesses=(*w.guesses, text))

    return _settle(ctx, task, result, take, "Guess")


def _settle_lineup(ctx: Context, task: Task, result: RunResult) -> Settled:
    def take(w: Wishes) -> Wishes | None:
        if w.lined_up:
            return None
        points, suggestions = parse_lineup(result.reply, len(w.guesses))
        return replace(w, points=(*w.points, *points), suggestions=(*w.suggestions, *suggestions), lined_up=True)

    return _settle(ctx, task, result, take, "Line up")


def _settle_pretend(ctx: Context, task: Task, result: RunResult) -> Settled:
    """All its answers are written down at once. A sure one in a kind it knows settles the point; then the cap of
    `ASKED` is put on what is left."""
    def take(w: Wishes) -> Wishes | None:
        open_ = [p for p in w.points if p.state == "open" and p.pretend is None]
        if w.alone or not w.lined_up or not open_:
            return None
        found = parse_pretend(result.reply, open_)
        known_, at = load_known(ctx), ctx.clock()
        points = []
        for p in w.points:
            if p.id in found:
                p = replace(p, pretend={**found[p.id], "at": at})
                if found[p.id]["sure"] and may_answer(known_, p.kind):
                    p = replace(p, state="settled", source="knew", answer={"option": found[p.id]["option"]})
            points.append(p)
        return replace(w, points=tuple(_capped(points)))

    return _settle(ctx, task, result, take, "Pretend user")


def _phase(name: str, prompt: Callable[[Context, Task], str],
           settle: Callable[[Context, Task, RunResult], Settled]) -> phases.Phase:
    return phases.Phase(
        name=name, flow="wishes", job=None, role=name, cost_key=name, setup=_setup, prompt=prompt,
        writable=lambda ctx, task: [], wrap_up_writable=lambda ctx, task: [], settle=settle,
        tries_key=lambda task: runs.tries_key("wishes", key=task.target))


GUESS = _phase("guess", _guess_prompt, _settle_guess)
LINEUP = _phase("lineup", _lineup_prompt, _settle_lineup)
PRETEND = _phase("pretend", _pretend_prompt, _settle_pretend)
phases.REGISTRY.register(GUESS)
phases.REGISTRY.register(LINEUP)
phases.REGISTRY.register(PRETEND)


# ---- what the user does --------------------------------------------------------------------------------

def _bytes(target: Path) -> bytes | None:
    return target.read_bytes() if target.is_file() else None


def _put_back(target: Path, before: bytes | None) -> None:
    if before is None:
        files.unlink(target)
    else:
        files.write_bytes(target, before)


_Change = Callable[[Wishes | None], tuple[Wishes, str, Sequence[tuple[str, bool]]]]


def _by_the_user(ctx: Context, key: str, label: str, change: _Change, *, counts: bool = False) -> int:
    """One action of the user's: `change` gives the new wishes, the words for the timeline and what counts for
    known.json, as (kind, right) (ValueError: nothing is written). known.json is one file for every idea, so the action
    names it, and writes it, only with `counts`. The timeline entry's seq."""
    target = path(ctx, key)
    touched = [target, _known_path(ctx)] if counts else [target]
    with journal.action(ctx, "answers", label, touched, idea=key, task={"kind": "propose", "target": key}) as act:
        with ctx.lock(f"wishes-{key}"):
            new, words, marks = change(for_user(ctx, key))
            seq = timeline.append(ctx, {"who": "you", "kind": "answer", "text": words}, idea=key)
            before = _bytes(target)
            try:
                _save(ctx, key, replace(new, at=ctx.clock()))
                if counts and marks:
                    _record(ctx, key, marks)
            except BaseException:
                _put_back(target, before)
                timeline.remove(ctx, {seq}, idea=key)
                raise
            act.appended(seq, idea=key)
    history.commit(ctx, "ideas", label, [*touched, timeline.path(ctx, idea=key)])
    return seq


def _said(p: Point, given: object) -> Point:
    """The point as the user's answer leaves it; ValueError for one that isn't valid."""
    if not isinstance(given, Mapping) or len(given) != 1:
        raise ValueError("an answer is an option or your own words")
    if "text" in given:
        text = given["text"].strip() if isinstance(given["text"], str) else ""
        if not text or len(text) > MAX_WORDS:
            raise ValueError(f"write 1 to {MAX_WORDS} characters")
        return replace(p, state="settled", source="said", answer={"text": _clean(text)})
    option = given.get("option")
    if option == "decide":
        return _decided(p)
    if option not in [o.id for o in p.options]:
        raise ValueError("that isn't one of the answers")
    return replace(p, state="settled", source="said", answer={"option": option})


def _in_words(p: Point) -> str:
    return f"{p.text}\n-> " + (f"You decide (v2 takes: {_words(p)})" if p.source == "decided" else _words(p))


def answer(ctx: Context, key: str, given: Mapping[str, Mapping[str, str]]) -> int:
    """The user's answers to open points, a few at a time: {"p2": {"option": "a"}}, {"option": "decide"} for "You
    decide", or {"text": "..."}. ValueError, with nothing written, for anything else."""
    def change(w: Wishes | None) -> tuple[Wishes, str, Sequence[tuple[str, bool]]]:
        if not given:
            raise ValueError("nothing was answered")
        points = {p.id: p for p in w.points} if w is not None and not w.skipped else {}
        new: dict[str, Point] = {}
        for ident, said in given.items():
            found = points.get(ident)
            if found is None or found.state != "open":
                raise ValueError("that question isn't open")
            new[ident] = _said(found, said)
        assert w is not None                                    # it had the points
        marks = [(p.kind, p.answer is not None and p.answer.get("option") == p.pretend.get("option"))
                 for p in new.values() if p.source == "said" and p.kind in KINDS and p.pretend is not None]
        return (replace(w, points=tuple(new.get(p.id, p) for p in w.points)),
                "\n\n".join(_in_words(p) for p in new.values()), marks)

    stored = load(ctx, key)
    counts = stored is not None and any(
        p.kind in KINDS and p.pretend is not None and p.id in given and given[p.id] != {"option": "decide"}
        for p in stored.points)
    return _by_the_user(ctx, key, f"Your answers: {(_line(ctx, key) or 'an idea')[:TITLE_CHARS]}", change,
                        counts=counts)


def change_answer(ctx: Context, key: str, point: str, given: Mapping[str, str]) -> int:
    """A settled point set right by the user; it is `said` from then on. One v2 knew counts as one miss of its kind.
    ValueError, with nothing written, for another point, an answer that isn't valid or the one it has already."""
    def change(w: Wishes | None) -> tuple[Wishes, str, Sequence[tuple[str, bool]]]:
        found = next((p for p in w.points if p.id == point), None) if w is not None else None
        if found is None or found.state != "settled":
            raise ValueError("that point has no answer to change")
        if given == {"option": "decide"}:
            raise ValueError("an answer is an option or your own words")
        new = _said(found, given)
        if found.source in ("said", "knew") and new.answer == found.answer:
            raise ValueError("that is the answer already")
        assert w is not None
        return (replace(w, points=tuple(new if p.id == point else p for p in w.points)),
                "Changed: " + _in_words(new), [(found.kind, False)] if found.source == "knew" else [])

    stored = load(ctx, key)
    counts = stored is not None and any(p.id == point and p.source == "knew" and p.kind in KINDS for p in stored.points)
    return _by_the_user(ctx, key, f"A changed answer: {(_line(ctx, key) or 'an idea')[:TITLE_CHARS]}", change,
                        counts=counts)


def just_write(ctx: Context, key: str) -> int:
    """Skip the questions: what was answered stays; what was open is decided, but for `ALWAYS_ASKED`, which waits for
    the guide book. It works before there is a file."""
    line = _line(ctx, key)

    def change(w: Wishes | None) -> tuple[Wishes, str, Sequence[tuple[str, bool]]]:
        if w is None:
            if line is None:
                raise ValueError("there is no such idea")
            w = _new(ctx, line)
        points = tuple(_unasked(p) if p.state == "open" else p for p in w.points)
        words = [f"Asked again before it is built: {new.text}" if new.state == "later" else _in_words(new)
                 for new, old in zip(points, w.points) if old.state == "open"]
        return replace(w, points=points, skipped=True), "\n\n".join(["Just write it.", *words]), ()

    return _by_the_user(ctx, key, f"Just write it: {(line or 'an idea')[:TITLE_CHARS]}", change)


# ---- playing the app in words --------------------------------------------------------------------------

@dataclass(frozen=True)
class Play:
    seen: str                                    # what the app answers
    answers: Mapping[str, str]                   # point id -> option id
    noted: tuple[tuple[str, str], ...]           # (kind, text)


def parse_play(text: str, open_points: Sequence[Point]) -> Play:
    """What a play's reply.md holds; reply.BadReply without its `What you see:`. A line that names an unknown point,
    option or kind is left out, and so is an answer to a point of `ALWAYS_ASKED`: only its button answers that."""
    if len(text) > reply.MAX_REPLY:
        raise reply.BadReply("the reply is too long")
    fields: dict[str, list[str]] = {}
    current = None
    for line in text.removeprefix("\ufeff").replace("\r\n", "\n").split("\n"):
        label = _PLAY_LABEL.match(line)
        if label:
            current = label[1].casefold()
            if current in fields:
                raise reply.BadReply(f"the label {label[1]} comes twice")
            fields[current] = [label[2]]
        elif current is not None:
            fields[current].append(line)
    seen = "\n".join(fields.get("what you see", [])).strip()
    if not seen:
        raise reply.BadReply("no What you see")
    wanted = {p.id: [o.id for o in p.options] for p in open_points if p.kind not in ALWAYS_ASKED}
    answers: dict[str, str] = {}
    for line in fields.get("answers", []):
        found = _PLAY_ANSWER.fullmatch(line.strip())
        if found and found[2].lower() in wanted.get(found[1], []):
            answers.setdefault(found[1], found[2].lower())
    noted: list[tuple[str, str]] = []
    for line in fields.get("noted", []):
        found = _PLAY_NOTED.fullmatch(line.strip())
        if found is None:
            continue
        kind, said = found[1].lower(), _clean(" ".join(found[2].split()))
        if kind in (*KINDS, *ALWAYS_ASKED) and said and len(said) <= MAX_TEXT:
            noted.append((kind, said))
    return Play(seen, answers, tuple(noted))


def _played(w: Wishes, got: Play) -> tuple[Wishes, list[str]]:
    """The wishes with what the user said while playing, and that in words. A noted line about `ALWAYS_ASKED` is kept
    for the guide book to ask (`later`): no run settles it."""
    heard: list[str] = []
    points: list[Point] = []
    for p in w.points:
        if p.state == "open" and p.id in got.answers:
            p = replace(p, state="settled", source="said", answer={"option": got.answers[p.id]})
            heard.append(f"{p.text} -> {_words(p)}")
        points.append(p)
    noted = [p for p in points if p.id.startswith("n")]
    have = {(p.kind, p.text.casefold()) for p in noted}
    number = max((int(p.id[1:]) for p in noted if p.id[1:].isdecimal()), default=0)
    added = 0
    for kind, text in got.noted:
        if added == NOTED_A_TURN or len(noted) + added >= NOTED_AN_IDEA:
            break
        if (kind, text.casefold()) in have:
            continue
        have.add((kind, text.casefold()))
        added += 1
        number += 1
        if kind in ALWAYS_ASKED:
            points.append(Point(f"n{number}", kind, text, (), "later"))
            heard.append(f"Asked again before it is built: {text}")
        else:
            points.append(Point(f"n{number}", kind, text, (), "settled", answer={"text": text}, source="said"))
            heard.append(text)
    return replace(w, points=tuple(points)), heard


def play(ctx: Context, key: str, text: str, *, spawn: Callable[[list[str]], None] | None = None) -> int:
    """One line of playing: the user's message, answered in the reply lane as the app would (once the idea has a
    proposal, as any message). The message's seq; ValueError for no such idea or an empty or too long text."""
    if _line(ctx, key) is None:
        raise ValueError("there is no such idea")
    return reply.send(ctx, lanes.Owner(idea=key), text, way="play", spawn=spawn)


def _playable(ctx: Context, owner: lanes.Owner) -> bool:
    """Whether the idea has no proposal yet, by its link or by a proposal's `Inbox line` (which gives a line in quotes
    back without them)."""
    if owner.idea is None or any(ideas.idea_key(line) == owner.idea for line in ideas.links(ctx)):
        return False
    bare = (_line(ctx, owner.idea) or "").strip('"')
    return not any(p.inbox_line and (ideas.idea_key(p.inbox_line) == owner.idea or p.inbox_line == bare)
                   for p in ideas.load_proposals(ctx))


def _play_spec(ctx: Context, owner: lanes.Owner, seqs: Sequence[int], cfg: Config, folder: Path) -> RunSpec:
    """The idea, its points and the play so far; no folder to read, and one file it may write."""
    key = str(owner.idea)
    talk = timeline.read(ctx, idea=key)
    w = for_user(ctx, key)
    before = [e for e in talk if e.get("way") == "play" and e["seq"] not in seqs][-PLAY_LINES:]
    history_ = "\n".join(f"- {'them' if e.get('who') == 'you' else 'the app'}: {str(e.get('text', ''))[:PLAY_CHARS]}"
                         for e in before)
    target = folder / reply.REPLY_FILE
    prompt = phases.render_prompt(
        ctx, "play.md", line=_fenced(_line(ctx, key) or "not found in the inbox"), context=known(ctx),
        points=_fenced("\n\n".join(_listed(p) for p in w.points) if w is not None and w.points else "none yet"),
        history=_fenced(history_ or "Nothing yet."),
        messages=_fenced("\n\n".join(str(e.get("text", "")) for e in talk if e["seq"] in seqs)),
        reply_file=str(target))
    return reply.lane_spec(ctx, owner, cfg, folder, prompt, tools=["Write"])


def _play_read(text: str) -> str:
    parse_play(text, ())                         # its points are looked at when it is settled, under the lock
    return text


class _Moved(Exception):
    """The user did something between the look at the idea and the lock, so the action would name the wrong files."""


def _heard(ctx: Context, key: str, line: str | None, got: str) -> tuple[Wishes, Play, list[str]]:
    """(the idea's wishes with what a play's answer says the user said, the answer, what is new of that in words).
    Nothing is, once the idea is to be just written."""
    w = for_user(ctx, key) or _new(ctx, line or "")
    played = parse_play(got, [p for p in w.points if p.state == "open"])
    if line is None or w.skipped:
        return w, played, []
    new, heard = _played(w, played)
    return new, played, heard


def _play_settle(ctx: Context, owner: lanes.Owner, seqs: Sequence[int], got: str, *, run_id: str, now: float) -> int:
    """What the user said goes into the idea's file and the app's answer into its conversation, as one action, so Take
    it back on the answer undoes both. The answer names what was taken as said. Once the idea is to be just written
    nothing is taken, or Just write it couldn't be taken back any more, and the answer says so. The reply's seq."""
    while True:
        try:
            return _put_play(ctx, str(owner.idea), seqs, got, run_id=run_id, now=now)
        except _Moved:                      # nothing was written: look again
            continue


def _put_play(ctx: Context, key: str, seqs: Sequence[int], got: str, *, run_id: str, now: float) -> int:
    """`_play_settle`, once. The action names the idea's file only when it writes it: naming it alone would keep the
    user from taking an earlier action back. `_Moved` when that is seen to be otherwise under the lock."""
    line, target = _line(ctx, key), path(ctx, key)
    writes = bool(_heard(ctx, key, line, got)[2])
    label = f"Played: {(line or 'an idea')[:TITLE_CHARS]}"
    with journal.action(ctx, "play", label, [target] if writes else [], idea=key,
                        task={"kind": "propose", "target": key}) as act:
        with ctx.lock(f"wishes-{key}"):
            new, played, heard = _heard(ctx, key, line, got)
            if bool(heard) != writes:
                raise _Moved
            text = played.seen + ("\n\nTaken as what you want:" + "".join(f"\n- {x}" for x in heard) if heard else "")
            if new.skipped and (played.noted or parse_play(got, new.points).answers):       # no point is open any more
                text += NOT_TAKEN
            before = _bytes(target)
            try:
                if heard:
                    _save(ctx, key, replace(new, at=ctx.clock()))
                seq = timeline.append(ctx, {"who": "claude", "kind": "reply", "way": "play", "in_reply_to": max(seqs),
                                            "answers": list(seqs), "run": run_id, "text": text}, idea=key, at=now)
            except BaseException:
                _put_back(target, before)
                raise
            act.appended(seq, idea=key)
    history.commit(ctx, "ideas", label, [*([target] if heard else []), timeline.path(ctx, idea=key)])
    return seq


reply.WAYS["play"] = reply.Way(_play_spec, _play_read, _play_settle, _playable)


# ---- the flow "wishes" ---------------------------------------------------------------------------------

@dataclass(frozen=True)
class _Asking(Thing):
    """An idea that waits for answers, with what `things` found."""
    count: int = 0
    since: float = 0.0


@dataclass
class Guessing:
    name: str = "wishes"
    stages: Mapping[str, StageKind] = field(default_factory=lambda: STAGES)

    def things(self, ctx: Context) -> Iterable[Thing]:
        if ideas.links_problem(ctx):                    # the proposal flow says so; what is written can't be told
            return
        private = learn.strict_said(ctx)
        for line in _unwritten(ctx, ideas.load_proposals(ctx)):
            key = ideas.idea_key(line)
            if _waits_for(ctx, key, line, ctx.config) != "answers":
                continue
            w = for_user(ctx, key)
            if w is not None:
                title = line if len(line) <= TITLE_CHARS else line[:TITLE_CHARS - 1] + "\u2026"
                yield _Asking(key, title, idea=key, private=private(line), count=len(asked(w)),
                              since=max(0.0, min(w.at, runs.LATEST)))

    def stage(self, ctx: Context, thing: Thing) -> Stage:
        if not isinstance(thing, _Asking):
            raise ValueError(f"not an idea with questions: {thing.key}")
        count = "1 question" if thing.count == 1 else f"{thing.count} questions"
        return registry.make(self, thing, "idea_points", since=thing.since, count=count)

    def tasks(self, ctx: Context, cfg: Config, now: float) -> list[Task]:
        """At most one run a pass, for the first idea that needs one; none while the inbox's links or projects.toml can't
        be read. While as many proposals and asked ideas wait as `max_open_proposals`, only an idea that holds one of
        those places already gets its run (the pretend user's)."""
        if ideas.links_problem(ctx) or apps.projects_problem(ctx):
            return []
        proposals = ideas.load_proposals(ctx)
        lines = _unwritten(ctx, proposals)
        held = proposal.open_count(proposals) + sum(_asked_about(ctx, line, cfg) for line in lines)
        full = held >= cfg["runs"]["max_open_proposals"]
        for line in lines:
            if full and not _asked_about(ctx, line, cfg):
                continue
            key = ideas.idea_key(line)
            run = _waits_for(ctx, key, line, cfg)
            if run not in ("guess", "lineup", "pretend") or _used_up(ctx, "propose", cfg, line=line):
                continue
            w = load(ctx, key)
            step = (len(w.guesses) if w is not None else 0) + 1 if run == "guess" else 0
            strict = proposal.names_private(ctx, line)
            return [Task("wishes", line, float(cfg["costs"][run]), band=queue.BANDS["wishes"], target=key, phase=run,
                         step=step, privacy="strict" if strict else "normal", data={"line": line})]
        return []


FLOW = Guessing()
