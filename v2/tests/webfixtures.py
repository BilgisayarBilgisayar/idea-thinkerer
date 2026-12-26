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
from thinkerer.web import site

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


# ---- writing ------------------------------------------------------------------------------------

def _json(value: object) -> str:
    return json.dumps(value, indent=1, ensure_ascii=False) + "\n"


def wanted() -> dict[Path, str]:
    """Every file this writes, with what it would hold."""
    shapes = shapes_of(view_types())
    out = {SHAPES_FILE: _json(shapes), VIEWS_FILE: types_of(shapes)}
    for name, build in BUILDERS.items():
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
