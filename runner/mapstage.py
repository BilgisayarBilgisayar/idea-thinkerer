"""The Map tab's stage (SPEC.md 5.8, part 7; PRODUCT.md 10): the map drawn in one of four looks you switch
between in place, Rooms, Board, Night sky and Mind palace, with a slider for how deep each block opens.

The server writes the stage: the map's data as JSON, and for each part the card its sheet shows when you
open it (what it is, how far it's built, what it works with, its steps and code, and whatever the page
adds, such as its section of the guide book and the forms that change it). The browser draws the map
from the data with the app's own script, static\\map\\*.js, served as /static/map.js: no script in the
page and nothing from the internet, as the Content-Security-Policy asks. The design pages in
design\\map-looks are made with these same functions and files.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Callable

import drawings
import maps

LOOKS = {"rooms": "Rooms", "board": "Board", "sky": "Night sky", "palace": "Mind palace"}
DEFAULT_LOOK = "palace"
ORDER = ("cobalt", "pink", "sun", "mint", "grape", "tangerine", "sky", "lime")   # a hue per top part
STATIC = Path(__file__).resolve().parent / "static" / "map"
SCRIPTS = ("map.js", "rooms.js", "board.js", "sky.js", "palace.js")


def script() -> str:
    """The whole script, shared part first and each look after it; its last line starts the stage."""
    return "\n".join((STATIC / f).read_text(encoding="utf-8") for f in SCRIPTS) + "\nMapLooks.boot();\n"


def css() -> str:
    return (STATIC / "map.css").read_text(encoding="utf-8")


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def step_title(text: str) -> tuple[str, bool]:
    """("Scoring engine", False) from a step's line: its name before the details in brackets."""
    text = maps.strip_tags(text).strip()
    optional = text.startswith("(Optional")
    text = re.sub(r"^\([^)]*\)\s*", "", text)
    text = re.sub(r"\s+done \d{4}-\d\d-\d\d\b.*$", "", text)
    name = re.split(r"\s\(|:\s`", text, maxsplit=1)[0]
    return name.strip().rstrip(":"), optional


def depth(m: maps.Map, pid: str) -> int:
    n, p = 0, m.index[pid]
    while p.parent:
        n, p = n + 1, m.index[p.parent]
    return n


def data(m: maps.Map, steps, title: str, subtitle: str = "") -> dict:
    """What the looks draw: every part with its colours, place and progress, and the connections. steps
    None for a map with no plan (a project's own map, or a proposal's rough one)."""
    steps = steps or []
    done = maps.progress(m, steps)
    hue = {}                            # each part's own colour: different from its neighbours on one level
    for k, p in enumerate(m.parts):
        hue[p.id] = ORDER[k % len(ORDER)]
    for p in maps.walk(m):
        start = ORDER.index(hue[p.id]) + 1
        for j, c in enumerate(p.parts):
            hue[c.id] = ORDER[(start + j) % len(ORDER)]
    parts = []
    for p in maps.walk(m):
        top = p
        while top.parent:
            top = m.index[top.parent]
        bg, ink = drawings.HUES[hue[top.id]]          # a family's colour, from its top part
        own_bg, own_ink = drawings.HUES[hue[p.id]]
        own = {s.n for s in steps if maps.part_tag(s.text) == p.id}
        parts.append({
            "id": p.id, "name": p.name, "line": p.line, "note": p.note, "code": list(p.code),
            "parent": p.parent, "children": [c.id for c in p.parts], "depth": depth(m, p.id),
            "hue": bg, "ink": ink, "own": own_bg, "ownInk": own_ink,
            "done": done.get(p.id, (0, 0))[0], "total": done.get(p.id, (0, 0))[1],
            "steps": [{"n": s.n, "title": step_title(s.text)[0], "optional": step_title(s.text)[1],
                       "done": s.done, "own": s.n in own}
                      for s in maps.steps_of(m, p.id, steps)],
        })
    return {"title": title or m.title or "Map", "build": subtitle, "top": [p.id for p in m.parts], "parts": parts,
            "connections": [{"a": c.a, "b": c.b, "label": c.label, "note": c.note, "both": c.both}
                            for c in m.connections],
            "whole": {"done": sum(1 for s in steps if s.done), "total": len(steps)}}


def moon(f: float | None, r: float) -> str:
    """A moon lit as far as f, as the looks draw it; None: nothing builds it, a dashed outline."""
    c, w = r + 1.5, 2 * r + 3
    lit = ""
    if f is not None and f >= 1:
        lit = f'<circle cx="{c:g}" cy="{c:g}" r="{r:g}" class="lit"/>'
    elif f:
        rx, s = r * abs(1 - 2 * f), 1 if f > .5 else 0
        lit = (f'<path class="lit" d="M{c:g} {c - r:g}A{r:g} {r:g} 0 0 1 {c:g} {c + r:g}'
               f'A{rx:.2f} {r:g} 0 0 {s} {c:g} {c - r:g}z"/>')
    return (f'<svg class="moon{" none" if f is None else ""}" viewBox="0 0 {w:g} {w:g}" width="{w:g}" height="{w:g}" '
            f'aria-hidden="true"><circle cx="{c:g}" cy="{c:g}" r="{r:g}" class="disc"/>{lit}</svg>')


PROGRESS = {   # a part no step builds: (it has code, it has none), by the kind of map
    "build": ("Already in your code; this work doesn't change it", "No step builds it yet"),
    "project": ("In your code", "Not in the code yet"),
    "rough": ("In your code", "Not planned yet: the planning run names the steps that build it"),
}


def sheet(d: dict, pid: str, link: Callable[[str, str], str], kind: str = "build", extra: str = "") -> str:
    """The card of one part, as its sheet shows it: where it sits, what it is, how far it's built, what's
    inside it, what it works with, the steps that build it and its code; then `extra`, what the page adds.
    kind: "build" (work with a plan), "project" (a project's own map: no plan) or "rough" (a proposal's)."""
    P = {p["id"]: p for p in d["parts"]}
    p = P[pid]
    trail = [f'<a data-go="" href="{esc(link("", ""))}">{esc(d["title"])}</a>']
    up, chain = p["parent"], []
    while up:
        chain.insert(0, up)
        up = P[up]["parent"]
    trail += [f'<a data-go="{esc(a)}" href="{esc(link(a, ""))}">{esc(P[a]["name"])}</a>' for a in chain]
    f = p["done"] / p["total"] if p["total"] else (1 if p["code"] else None)
    if p["total"]:
        prog = (f'<b>{p["done"]} of {p["total"]}</b> step{"s" if p["total"] != 1 else ""} built'
                + (", with the parts inside it" if p["children"] else ""))
    else:
        prog = PROGRESS[kind][0 if p["code"] else 1]
    out = ['<button class="close" type="button" data-close aria-label="Close">&times;</button>',
           f'<div class="path">{" / ".join(trail)}</div>',
           f'<h2><span class="sw"></span>{esc(p["name"])}</h2>']
    if p["line"]:
        out.append(f'<p class="line">{esc(p["line"])}</p>')
    out.append(f'<div class="prog">{moon(f, 13)}<span>{prog}</span></div>')
    if p["note"]:
        out.append(f'<div class="keep"><small>Keep in mind</small>{esc(p["note"])}</div>')
    if p["children"]:
        out.append("<h3>Inside it</h3><div class=\"chips\">" + "".join(
            f'<a data-go="{esc(pid)}" data-part="{esc(c)}" href="{esc(link(pid, c))}">{esc(P[c]["name"])}</a>'
            for c in p["children"]) + "</div>")
    mine = [c for c in d["connections"] if pid in (c["a"], c["b"])]
    if mine:
        rows = []
        for c in mine:
            other = c["b"] if c["a"] == pid else c["a"]
            way = "with" if c["both"] else "to" if c["a"] == pid else "from"
            o = P[other]
            rows.append(f'<li><a data-go="{esc(o["parent"] or "")}" data-part="{esc(other)}" '
                        f'href="{esc(link(o["parent"] or "", other))}" style="--h:{esc(o["hue"])}">'
                        f'<span class="dir">{way}</span>{esc(o["name"])}<small>{esc(c["label"])}'
                        + (f' ({esc(c["note"])})' if c["note"] else "") + "</small></a></li>")
        out.append('<h3>Works with</h3><ul class="links">' + "".join(rows) + "</ul>")
    if p["steps"]:
        owner = {s["n"]: q["name"] for q in d["parts"] for s in q["steps"] if s["own"]}
        rows = []
        for s in p["steps"]:
            by = "" if s["own"] else owner.get(s["n"], "")      # a step of a part inside it: which one
            rows.append(f'<li class="{"done" if s["done"] else ""}"><span class="ck">{"&#10003;" if s["done"] else ""}</span>'
                        f'<span class="n">{s["n"]:02d}</span><span>{esc(s["title"])}'
                        + (f" <em>({esc(by)})</em>" if by else "") + (" <em>optional</em>" if s["optional"] else "")
                        + "</span></li>")
        out.append('<h3>Built in these steps</h3><ul class="steps">' + "".join(rows) + "</ul>")
    if p["code"]:
        out.append('<h3>Its code</h3><div class="chips">' + " ".join(f"<code>{esc(c)}</code>" for c in p["code"]) + "</div>")
    return "".join(out) + extra


def payload(d: dict) -> str:
    """The data as JSON a <script type="application/json"> can hold: no "<", ">" or "&" in it as such."""
    return (json.dumps(d, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")
            .replace("&", "\\u0026"))


BIG = ('<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.6" '
       'stroke-linecap="round" aria-hidden="true"><path d="M2 6V2h4M10 2h4v4M14 10v4h-4M6 14H2v-4"/></svg>')


def stage(d: dict, sheets: dict[str, str], look: str, dock_html: str, key: str = "", route: str = "query",
          label: str = "The map") -> str:
    """The stage: the data, the empty view the script draws in, the bar (where you are, the depth slider,
    zoom), the sheet, the hint, the dock that switches looks, and each part's card as a <template>."""
    look = look if look in LOOKS else DEFAULT_LOOK
    cards = "".join(f'<template data-part="{esc(pid)}">{html_}</template>' for pid, html_ in sheets.items())
    return (f'<section class="mp-stage look-{look}" data-look="{look}" data-route="{route}" data-key="{esc(key)}" '
            f'aria-label="{esc(label)}">'
            f'<script type="application/json" class="mp-data">{payload(d)}</script>'
            '<div class="view" tabindex="-1"><div class="world"></div></div>'
            '<div class="bar"><nav class="where" aria-label="Where you are"></nav>'
            '<div class="zoom"><button type="button" data-zoom="out" aria-label="Zoom out">&minus;</button>'
            '<button type="button" data-zoom="in" aria-label="Zoom in">+</button>'
            '<button type="button" data-zoom="home">Whole map</button>'
            f'<button type="button" data-zoom="big" aria-pressed="false" aria-label="Fill the window" '
            f'title="Fill the window">{BIG}</button></div></div>'
            '<aside class="panel" aria-live="polite" data-mp-level></aside>'
            '<p class="hint"></p>'
            f"{dock_html}"
            '<div class="toast" role="status"></div>'
            "<noscript><p>The map is drawn by the app's script: it needs JavaScript on.</p></noscript>"
            f"{cards}</section>")


def dock(look: str, fields: str = "") -> str:
    """The dock that switches looks, the one in use pressed. fields: the app's form fields, so the app
    remembers your pick (the script sends it in the background; without the script, the form does); none
    in the design pages, which have a Day/Night button instead."""
    kind = "submit" if fields else "button"
    buttons = "".join(f'<button type="{kind}" name="value" value="{k}" data-look-pick="{k}" '
                      f'class="{"on" if k == look else ""}" aria-pressed="{"true" if k == look else "false"}">'
                      f"{esc(name)}</button>" for k, name in LOOKS.items())
    if fields:
        return (f'<form class="dock" method="post" action="/settings" aria-label="Look of the map">{fields}'
                f"<span>Look</span>{buttons}</form>")
    return (f'<div class="dock" aria-label="Look of the map"><span>Look</span>{buttons}'
            '<button type="button" data-theme-toggle>Day</button></div>')
