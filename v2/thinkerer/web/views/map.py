"""The map's data, as the page gets it (S2 brief, step 77; SPEC 8.5). v1's `mapstage.data`, without its HTML.

Everything comes from the text shown and the plan's steps: nothing is read or written here. Colours are names;
`web/src/styles/map.css` gives each name its colour, so day, night and both colour sets are only styles.
"""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any, Literal, NotRequired, TypedDict

from ...flows import maps
from ...store.work import Step
from .. import site

HUES = ("cobalt", "pink", "sun", "mint", "grape", "tangerine", "sky", "lime")          # v1's ORDER
LOOKS = {"board": "Board colours", "calm": "Rooms colours", "palace": "Mind palace"}
DEFAULT_LOOK = "board"
Kind = Literal["build", "project", "rough"]     # work with a plan; an app's own map; a proposal's rough one

ONLY_ORDER = "Only the order of parts changed: saving changes nothing else."
AFTER_PROJECT = ("Saving sends them to Claude. The next run says what it understood, then takes a small change as a "
                 "request, offers a short proposal for a bigger one, or asks you first.")
AFTER_WORK = ("Saving pauses building. The next run says what it understood, then changes the plan and the guide "
              "book to match, or asks you first.")


class Count(TypedDict):
    done: int
    total: int


class MapStep(TypedDict):
    n: int
    title: str
    optional: bool
    done: bool
    own: bool
    part: str                                   # the part that owns it, "" for none


class MapButton(TypedDict):
    label: str
    action: str
    target: str
    fields: dict[str, object]


class MapExtraItem(TypedDict):
    text: str                                   # Markdown
    note: NotRequired[str]
    button: NotRequired[MapButton]


class MapExtra(TypedDict):
    title: str
    text: str                                   # Markdown, may be ""
    items: NotRequired[list[MapExtraItem]]


class MapPart(TypedDict):
    id: str
    name: str
    line: str
    note: str
    code: list[str]
    parent: str
    children: list[str]
    depth: int
    hue: str                                    # the family's colour: its top part's
    own: str                                    # its own colour
    done: int
    total: int
    steps: list[MapStep]
    extra: list[MapExtra]


class MapConnection(TypedDict):
    a: str
    b: str
    label: str
    note: str
    both: bool


class MapDraft(TypedDict):
    changes: list[str]
    after: str
    busy: bool


class MapView(TypedDict):
    kind: Kind
    target: str
    title: str
    subtitle: str
    top: list[str]
    parts: list[MapPart]
    connections: list[MapConnection]
    whole: Count
    loose: list[MapStep]
    look: Literal["board", "calm", "palace"]
    editable: bool
    draft: MapDraft | None
    text: str
    h: str
    problems: list[str]


def step_title(text: str) -> tuple[str, bool]:
    """("Scoring engine", False) from a step's line: its name before the details, and whether it is optional."""
    text = maps.strip_tags(text).strip()
    optional = text.startswith("(Optional")
    text = re.sub(r"^\([^)]*\)\s*", "", text)
    text = re.sub(r"\s+done \d{4}-\d\d-\d\d\b.*$", "", text)
    name = re.split(r"\s\(|:\s`", text, maxsplit=1)[0]
    return name.strip().rstrip(":"), optional


def look_of(settings: Mapping[str, Any]) -> str:
    """The look that was picked; one that went or was never there is the default."""
    saved = settings.get("map_look")
    return saved if isinstance(saved, str) and saved in LOOKS else DEFAULT_LOOK


def _colours(m: maps.Map) -> dict[str, str]:
    """Each part's own colour, different from its neighbours on one level (v1's)."""
    hue = {p.id: HUES[k % len(HUES)] for k, p in enumerate(m.parts)}
    for p in maps.walk(m):                      # a part comes before the parts inside it, so it has its colour
        start = HUES.index(hue[p.id]) + 1
        for j, c in enumerate(p.parts):
            hue[c.id] = HUES[(start + j) % len(HUES)]
    return hue


def _step(step: Step, m: maps.Map | None, pid: str) -> MapStep:
    title, optional = step_title(step.text)
    tag = maps.part_tag(step.text)
    return {"n": step.n, "title": title, "optional": optional, "done": step.done, "own": tag == pid and pid != "",
            "part": tag if m is not None and tag in m.index else ""}


def _parts(m: maps.Map, steps: Sequence[Step], extra: Mapping[str, Sequence[MapExtra]]) -> list[MapPart]:
    done = maps.progress(m, steps)
    own = _colours(m)
    out: list[MapPart] = []
    for p in maps.walk(m):
        path = m.path(p.id)
        out.append({"id": p.id, "name": p.name, "line": p.line, "note": p.note, "code": list(p.code), "parent": p.parent,
                    "children": [c.id for c in p.parts], "depth": len(path) - 1, "hue": own[path[0].id],
                    "own": own[p.id], "done": done[p.id][0], "total": done[p.id][1],
                    "steps": [_step(s, m, p.id) for s in maps.steps_of(m, p.id, steps)],
                    "extra": list(extra.get(p.id, ()))})
    return out


def _draft(current: str, text: str, m: maps.Map | None, kind: Kind, busy: bool) -> MapDraft:
    changes: list[str] = []
    if m is not None:
        try:
            old = maps.parse(current)
            changes = [f"renamed the map \"{old.title}\" to \"{m.title}\""] if old.title != m.title else []
            changes = changes + [c["text"] for c in maps.compare(old, m)] or [ONLY_ORDER]
        except maps.MapError:
            changes = []
    return {"changes": changes, "after": AFTER_PROJECT if kind == "project" else AFTER_WORK, "busy": busy}


def _lines_aside(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def map_data(text: str, steps: Sequence[Step] | None, *, target: str, kind: Kind, title: str = "", subtitle: str = "",
             look: str = DEFAULT_LOOK, editable: bool = False, current: str | None = None, busy: bool = False,
             extra: Mapping[str, Sequence[MapExtra]] | None = None) -> MapView:
    """The map of `text` for the page. steps: the plan's, None for a map without one. current: the saved map,
    when `text` may be a draft of it. A map that can't be read has its problems and its text, and no parts."""
    steps = steps or []
    m: maps.Map | None = None
    problems: list[str] = []
    try:
        m = maps.parse(text)
    except maps.MapError as e:
        problems = e.problems
    parts = [] if m is None else _parts(m, steps, extra or {})
    draft = None
    if current is not None and _lines_aside(current) != _lines_aside(text):
        draft = _draft(current, text, m, kind, busy)
    loose = [] if m is None else [s for s in (_step(x, m, "") for x in steps) if not s["part"]]
    return {
        "kind": kind, "target": target, "title": (m.title if m else "") or title or "Map", "subtitle": subtitle,
        "top": [] if m is None else [p.id for p in m.parts], "parts": parts,
        "connections": [] if m is None else [{"a": c.a, "b": c.b, "label": c.label, "note": c.note, "both": c.both}
                                             for c in m.connections],
        "whole": {"done": sum(1 for s in steps if s.done), "total": len(steps)}, "loose": loose,
        "look": "calm" if look == "calm" else "palace" if look == "palace" else "board",
        "editable": editable, "draft": draft, "text": text, "h": site.text_hash(text), "problems": problems,
    }
