"""The contract between the two languages (S2 brief, step 72, rule 11).

`python v2\\tests\\webfixtures.py` writes, from the Python view types:
  - web\\fixtures\\SHAPES.json: each type's fields, as both languages check a value against them
  - web\\src\\views.ts: the same as TypeScript's types, so a page that uses a field that is gone no longer compiles
  - web\\fixtures\\<page>-<case>.json: made-up answers, built with a fixed clock
The types are the TypedDicts of thinkerer\\web\\views\\*.py (when there are any) and `Answer`, `Live` and `Problem` of
site.py. A later step adds its fixtures to BUILDERS and, for a new first word of a file's name, to TYPES.
"""
from __future__ import annotations

import support  # noqa: F401

import importlib
import json
import pkgutil
import types
import typing
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Literal, NotRequired, Required, Union, get_args, get_origin, get_type_hints

from thinkerer import web
from thinkerer.store.work import Step, parse_progress
from thinkerer.web import site
from thinkerer.web.views import map as mapview

WEB = support.CODE / "web"
SHAPES_FILE = WEB / "fixtures" / "SHAPES.json"
VIEWS_FILE = WEB / "src" / "views.ts"
OWN = {"SHAPES.json", "ROUTES.json"}           # in fixtures\ and not a value of a shape (ROUTES.json is step 62's)
TYPES = {"answer": "Answer", "live": "Live", "problem": "Problem", "map": "MapView"}
Shapes = dict[str, dict[str, dict[str, Any]]]
PLAIN: dict[object, str] = {str: "string", int: "number", float: "number", bool: "boolean", object: "unknown"}


# ---- the shapes ---------------------------------------------------------------------------------

def _is_typed_dict(value: object) -> bool:
    return isinstance(value, type) and typing.is_typeddict(value)


def _one(hint: Any, todo: list[type]) -> dict[str, Any]:
    """What one value is: a word, a number, a yes, one of some words, another TypedDict, or anything."""
    if hint in PLAIN:
        return {"is": PLAIN[hint]}
    if _is_typed_dict(hint):
        todo.append(hint)
        return {"is": hint.__name__}
    if get_origin(hint) is Literal and all(isinstance(w, str) for w in get_args(hint)):
        return {"is": "string", "one_of": list(get_args(hint))}
    raise TypeError(f"no shape for {hint!r}")


def _field(hint: Any, todo: list[type]) -> dict[str, Any]:
    extra: dict[str, Any] = {}
    if get_origin(hint) in (Union, types.UnionType):
        arms = [a for a in get_args(hint) if a is not type(None)]
        if len(arms) != 1 or len(get_args(hint)) != 2:
            raise TypeError(f"no shape for {hint!r}: only `something | None`")
        hint, extra = arms[0], {"null": True}
    origin, args = get_origin(hint), get_args(hint)
    if origin is list and len(args) == 1:
        return {**_one(args[0], todo), "list": True, **extra}
    if origin in (dict, Mapping) and len(args) == 2 and args[0] is str:
        return {**_one(args[1], todo), "map": True, **extra}
    return {**_one(hint, todo), **extra}


def shapes_of(wanted: Sequence[type]) -> Shapes:
    """The fields of the types, and of every type they hold, by the type's name."""
    todo, done = list(wanted), {}
    shapes: Shapes = {}
    while todo:
        kind = todo.pop()
        name = kind.__name__
        if name in done:
            if done[name] is not kind:
                raise TypeError(f"two types are called {name}")
            continue
        done[name] = kind
        fields: dict[str, dict[str, Any]] = {}
        optional = getattr(kind, "__optional_keys__", frozenset())
        for field, hint in get_type_hints(kind, include_extras=True).items():
            origin = get_origin(hint)
            may_miss = origin is NotRequired or (field in optional and origin is not Required)
            if origin in (NotRequired, Required):
                hint = get_args(hint)[0]
            fields[field] = {**_field(hint, todo), **({"optional": True} if may_miss else {})}
        shapes[name] = fields
    return dict(sorted(shapes.items()))


def types_of(shapes: Shapes) -> str:
    """The same shapes as TypeScript's types."""
    out = ["// Written by v2/tests/webfixtures.py from the Python view types. Don't change it by hand.", ""]
    for name, fields in shapes.items():
        out.append(f"export interface {name} {{")
        for field, spec in fields.items():
            kind = spec["is"]
            if "one_of" in spec:
                kind = " | ".join(json.dumps(w) for w in spec["one_of"])
            if spec.get("list"):
                kind = f"readonly ({kind})[]" if "one_of" in spec else f"readonly {kind}[]"
            elif spec.get("map"):
                kind = f"Readonly<Record<string, {kind}>>"
            if spec.get("null"):
                kind = f"{kind} | null"
            out.append(f"  readonly {field}{'?' if spec.get('optional') else ''}: {kind};")
        out += ["}", ""]
    return "\n".join(out)


def view_types() -> list[type]:
    """`Answer`, `Live`, `Problem` and every TypedDict a module of thinkerer\\web\\views defines."""
    found: list[type] = [site.Answer, site.Live, site.Problem]
    folder = Path(web.__file__).parent / "views"
    if folder.is_dir():
        for module in pkgutil.iter_modules([str(folder)]):
            loaded = importlib.import_module(f"{web.__name__}.views.{module.name}")
            found += [v for v in vars(loaded).values() if _is_typed_dict(v) and v.__module__ == loaded.__name__]
    return found


# ---- does a value fit ---------------------------------------------------------------------------

def _fits(value: Any, spec: Mapping[str, Any], place: str, shapes: Shapes, found: list[str]) -> None:
    kind = spec["is"]
    if kind == "unknown":
        return
    if kind in shapes:
        _object(value, kind, place, shapes, found)
    elif kind == "string" and not isinstance(value, str):
        found.append(f"{place}: should be words")
    elif kind == "number" and (not isinstance(value, (int, float)) or isinstance(value, bool)):
        found.append(f"{place}: should be a number")
    elif kind == "boolean" and not isinstance(value, bool):
        found.append(f"{place}: should be yes or no")
    elif "one_of" in spec and value not in spec["one_of"]:
        found.append(f"{place}: is none of {', '.join(spec['one_of'])}")


def _object(value: Any, name: str, place: str, shapes: Shapes, found: list[str]) -> None:
    if not isinstance(value, dict):
        found.append(f"{place or name}: should be a {name}")
        return
    inside = f"{place}." if place else ""
    for field, spec in shapes[name].items():
        at = inside + field
        if field not in value:
            if not spec.get("optional"):
                found.append(f"{at}: is missing")
            continue
        got = value[field]
        if got is None and (spec.get("null") or spec["is"] == "unknown"):
            continue
        if spec.get("list"):
            if not isinstance(got, list):
                found.append(f"{at}: should be a list")
            else:
                for i, item in enumerate(got):
                    _fits(item, spec, f"{at}[{i}]", shapes, found)
        elif spec.get("map"):
            if not isinstance(got, dict):
                found.append(f"{at}: should be a table")
            else:
                for key, item in got.items():
                    _fits(item, spec, f"{at}.{key}", shapes, found)
        else:
            _fits(got, spec, at, shapes, found)
    found += [f"{inside}{field}: isn't a field of {name}" for field in value if field not in shapes[name]]


def problems(value: object, type: str, shapes: Shapes) -> list[str]:      # noqa: A002  (the brief's name)
    """What doesn't fit, each as "<place>: <words>"."""
    found: list[str] = []
    _object(value, type, "", shapes, found)
    return found


# ---- the made-up answers ------------------------------------------------------------------------

def _answer(page: str, **more: Any) -> dict[str, Any]:
    return {"page": page, "view": None, "side": None, "live": f"made-up-server-{int(support.NOW)}", "theme": "day",
            "token": "made-up-token", "notice": None, "go": None, **more}


def _problem(refuse: Callable[[], None]) -> dict[str, Any]:
    try:
        refuse()
    except site.Refused as no:
        return {"error": no.text, "why": no.why}
    raise AssertionError("nothing was refused")


def _unbuilt() -> None:
    raise site.Refused(404, "This page isn't built yet.", "missing")


BUILDERS: dict[str, Callable[[], dict[str, Any]]] = {
    "answer-home": lambda: _answer("home", view={"words": "A made-up page's data."}, side={"apps": 2}),
    "answer-moved": lambda: _answer("idea", go="/app/Piano", notice="Approved. It is an app now."),
    "live-night": lambda: {"live": f"made-up-server-{int(support.NOW) + 10}", "theme": "night"},
    "problem-stale": lambda: _problem(lambda: site.same(site.text_hash("as shown"), "as it is now")),
    "problem-unbuilt": lambda: _problem(_unbuilt),
}


# ---- the made-up maps (step 77) -----------------------------------------------------------------

RECIPES = """# Map: Recipe box

## Parts
- shelf: Recipe shelf | your recipes, by when you cooked them
  code: app/shelf/
  note: only your own recipes; nothing is fetched from the web
- kitchen: Cooking view | one recipe, step by step
  - reader: Step reader | big type, tap to go on
    code: app/cook/reader.py
  - timers: Timers | several at once, each with its name
- shopping: Shopping list | what a week of meals needs
  - merge: Adding up | one line for each thing you need
  - aisles: Aisles | in the order of your shop
- store: Storage | keeps everything on this PC
  code: app/store.py

## Connections
- shelf -> reader: opens a recipe
- reader -> timers: starts a timer | when a step names a time
- shelf -> merge: sends the week's meals
- merge -> aisles: hands on the list
- store <-> shelf: keeps the recipes
"""

RECIPE_PLAN = """State: ACTIVE
- [x] 01 A shelf that lists your recipes (about 8% of a window) done 2026-12-02 (part: shelf)
- [x] 02 Keep recipes on this PC: `app/store.py` (part: store)
- [x] 03 Read one step at a time (part: reader)
- [ ] 04 Timers that can run side by side (part: timers)
- [ ] 05 Add up the week's shopping (part: merge)
- [ ] 06 (Optional) Sort the list by your shop's aisles (part: aisles)
- [ ] 07 Tidy up and write the manual
"""

PHOTOS = """# Map: Photo drawer

## Parts
- import: Import | copies the camera's card, once
  code: app/import/
- albums: Albums | your photos, sorted by you
  code: app/albums/
  - faces: Who is in it | names you gave, kept here
  - trips: Trips | photos by place and date
- search: Search | finds a photo by words and date
- backup: Backup | a second copy on a disk of yours
  note: never deletes; it only adds

## Connections
- import -> albums: adds the new photos
- albums -> search: tells it what is new
- albums -> backup: copies each new photo | at night
- faces <-> search: names to look for
"""

GARDEN = """# Map: Garden planner

## Parts
- beds: Beds | where each bed is and how big
- plants: Plants | what likes what, and when to sow
- calendar: Calendar | what to do this week
- journal: Journal | what grew well last year

## Connections
- beds -> calendar: what is planted where
- plants -> calendar: when to sow and pick
- journal -> plants: what to try again
"""

BROKEN = """# Map: Budget

## Parts
- accounts: Accounts | where the money is
this line is prose, not a part
- accounts: Twice | the same id again

## Connections
- accounts -> goals: fills
"""


def _plan(text: str) -> list[Step]:
    return parse_progress(text).steps


def _wide() -> str:
    groups = {"desk": "Front desk", "rooms": "Rooms", "events": "Events", "money": "Money"}
    inside = ["Bookings", "Members", "Reminders", "Reports", "Keys", "Messages"]
    lines = ["# Map: Community house", "", "## Parts"]
    for key, name in groups.items():
        lines.append(f"- {key}: {name} | everything about the {name.lower()}")
        lines += [f"  - {key}-{n.lower()}: {n} | {n.lower()} of the {name.lower()}" for n in inside[:5]]
    lines += ["- paper: Paper forms | what still comes by hand", "- screen: Hall screen | today's plan by the door",
              "", "## Connections", "- desk -> rooms: books a room", "- rooms -> events: holds", "- events -> money: sends bills",
              "- desk-members -> money-reports: pays yearly", "- rooms-keys -> desk-reminders: asks back", "- paper -> desk: typed in",
              "- events -> screen: shows today"]
    return "\n".join(lines) + "\n"


def _deep() -> str:
    levels = [("town", "Town", "every map you keep"), ("street", "Street", "one part of the town"),
              ("house", "House", "one address on the street"), ("floor", "Floor", "one storey of the house"),
              ("room", "Room", "one room, with its things")]
    lines = ["# Map: Home inventory", "", "## Parts"]
    lines += [f"{'  ' * k}- {pid}: {name} | {line}" for k, (pid, name, line) in enumerate(levels)]
    lines += ["        - shelf: Shelf | what stands on it", "- search: Search | where did I put it",
              "", "## Connections", "- shelf -> search: tells what is there", "- room -> search: asks"]
    return "\n".join(lines) + "\n"


LOOP = """# Map: Study loop

## Parts
- read: Read | a chapter at a time
- quiz: Quiz | questions about what you read
- review: Review | what you got wrong, again

## Connections
- read -> quiz: makes questions from
- quiz -> review: hands on the wrong ones
- review -> read: sends you back to
"""

LONG = """# Map: A very long name for an app that keeps the minutes of a neighbourhood association and more

## Parts
- minutes: The minutes of every meeting of the association, with who was there and what was decided about what | a line that goes on and on so that we see how a card wraps a very long explanation of one single part
  code: app/minutes/very/long/folder/names/that/keep/going/and/going/minutes_of_every_meeting.py
  note: Donaudampfschifffahrtsgesellschaftskapitaensmuetzenhersteller is one word, and it has to break
- decisions: Entscheidungsbeschlussvorlagenverwaltungsprogrammbestandteil | Donaudampfschifffahrtsgesellschaftskapitaensmuetzenhersteller

## Connections
- minutes -> decisions: every single decision that was taken at the meeting is copied there word for word | including the votes against it and the names of those who abstained
"""

ODD = """# Map: <b>Odd</b> names

## Parts
- html: <script>alert(1)</script> | <img src=x onerror=alert(2)> & "quotes"
- constructor: constructor | a part whose id is a word of JavaScript
- hebrew: \u05e9\u05dc\u05d5\u05dd \u05e2\u05d5\u05dc\u05dd | \u05de\u05e4\u05d4 \u05e9\u05dc \u05d4\u05d1\u05d9\u05ea
- arabic: \u0645\u0643\u062a\u0628\u0629 | \u0643\u062a\u0628\u064a
- emoji: \U0001F3B9 Keys \U0001F600 | pictures in a name

## Connections
- html -> constructor: </script><b>bold</b>
- hebrew <-> arabic: \u05e9\u05dc\u05d5\u05dd
"""


def _maps() -> dict[str, Callable[[], dict[str, Any]]]:
    def made(text: str, steps: str | None = None, **more: Any) -> Callable[[], dict[str, Any]]:
        def build() -> dict[str, Any]:
            data = mapview.map_data(text, None if steps is None else _plan(steps), **{"target": "Demo", "kind": "project", **more})
            return dict(data)
        return build

    extra: dict[str, list[mapview.MapExtra]] = {"reader": [
        {"title": "In the guide book", "text": "It shows **one step** at a time, in big type."},
        {"title": "Calls made here", "text": "", "items": [
            {"text": "Step 03: **no swiping**, a tap goes on", "note": "Made up for this picture.",
             "button": {"label": "Reverse this", "action": "call.reverse", "target": "Demo", "fields": {"call": "03-1"}}}]}]}
    changed = (RECIPES.replace("Timers | several", "Kitchen timers | several").replace("- store <-> shelf: keeps the recipes\n", "")
               .replace("- store: Storage", "  - pantry: Pantry | what you already have\n- store: Storage"))
    work = {"kind": "build", "subtitle": "Recipe box, next version", "editable": True}
    return {
        "map-build": made(RECIPES, RECIPE_PLAN, **work, extra=extra),
        "map-project": made(PHOTOS),
        "map-rough": made(GARDEN, kind="rough"),
        "map-draft": made(changed, RECIPE_PLAN, **work, current=RECIPES),
        "map-broken": made(BROKEN, kind="build", editable=True, title="Budget", current=GARDEN),
        "map-one": made("# Map: Tally\n\n## Parts\n- tally: Tally | counts what you tap\n", editable=True),
        "map-deep": made(_deep(), editable=True),
        "map-wide": made(_wide()),
        "map-loop": made(LOOP),
        "map-long-names": made(LONG, editable=True),
        "map-odd-names": made(ODD, editable=True),
    }


# ---- writing ------------------------------------------------------------------------------------

def _json(value: object) -> str:
    return json.dumps(value, indent=1, ensure_ascii=False) + "\n"


def wanted() -> dict[Path, str]:
    """Every file this writes, with what it would hold."""
    shapes = shapes_of(view_types())
    out = {SHAPES_FILE: _json(shapes), VIEWS_FILE: types_of(shapes)}
    for name, build in {**BUILDERS, **_maps()}.items():
        value = build()
        wrong = problems(value, TYPES[name.partition("-")[0]], shapes)
        if wrong:
            raise ValueError(f"{name}.json doesn't fit its shape: {'; '.join(wrong)}")
        out[WEB / "fixtures" / f"{name}.json"] = _json(value)
    return out


def stale() -> list[str]:
    """The files that differ from what would be written now (line ends aside: git gives Windows its own)."""
    files = wanted()
    out = [p.name for p, text in files.items()
           if not p.is_file() or p.read_text(encoding="utf-8").replace("\r\n", "\n") != text]
    out += [p.name for p in (WEB / "fixtures").glob("*.json") if p not in files and p.name not in OWN]
    return sorted(out)


def main() -> None:
    for path, text in wanted().items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        print(path.relative_to(support.CODE).as_posix())


if __name__ == "__main__":
    main()
