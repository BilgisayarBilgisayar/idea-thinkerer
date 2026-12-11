"""The Map tab, plainly drawn (SPEC.md 5.8, part 2; PRODUCT.md 10.2 and 10.8). The look comes last
(part 7): this draws boxes and lines with the page's own colours and nothing more.

One level of the map at a time: the parts inside the part you opened (the top parts to start
with), as boxes in a grid, with the connections between them. A connection to a part inside a box
is drawn to that box; one to a part outside what's shown is listed under the map. Clicking a box
shows its panel (what it is, its section of the guide book, its steps and how many are done, its
code and whether those audits are current, its connections); opening a box goes inside it, and the
path at the top leads back up.

Everything is drawn here, on the server, as SVG: no script, nothing from the internet.
"""
from __future__ import annotations

import html
import math
import textwrap
from typing import Callable

import maps

BOX_W, BOX_H, GAP_X, GAP_Y, MARGIN = 210, 96, 130, 72, 16

CSS = """
.mp-crumbs{margin:0 0 10px;font-size:14px;color:var(--mist)}.mp-crumbs a{color:var(--text)}
.mp svg{width:100%;height:auto;display:block;overflow:visible}
.mp-box rect{fill:var(--card2);stroke:var(--line);stroke-width:1.5}
.mp-box:hover rect,.mp-box:focus rect{stroke:var(--mist)}.mp-box:focus{outline:none}
.mp-box.on rect{stroke:var(--lamptext);stroke-width:2.5}
.mp-box text{font-family:inherit}.mp-box .n{font-weight:650;fill:var(--text);font-size:14.5px}
.mp-box .l{fill:var(--mist);font-size:12px}.mp-box .p{fill:var(--dim);font-size:11.5px}
.mp-line{stroke:var(--mist);stroke-width:1.4;fill:none}.mp-head{fill:var(--mist)}
.mp-label{fill:var(--mist);font-size:11.5px;paint-order:stroke;stroke:var(--card);stroke-width:5px;
stroke-linejoin:round}
.mp-panel h3{margin:0 0 4px}.mp-panel ul{margin:4px 0 10px;padding-left:2px;list-style:none}
.mp-panel li{margin:2px 0}
.mp-panel .done{color:var(--tide)}.mp-panel h4{margin:12px 0 2px;font-size:13px;color:var(--mist);
text-transform:uppercase;letter-spacing:.04em}
"""


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def step_line(s) -> str:
    """A step as the panel lists it: its text without the part tag and the cost estimate."""
    text = maps.strip_tags(s.text)
    text = text.split(" (about ")[0].strip()
    return f"{s.n:02d} {text}"


def progress_text(done: int, total: int) -> str:
    return f"{done} of {total} step{'s' if total != 1 else ''}" if total else ""


def wrap(text: str, width: int, lines: int) -> list[str]:
    out = textwrap.wrap(text, width) or [""]
    if len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1][:width - 1].rstrip() + "…"
    return out


def edge(cx: float, cy: float, dx: float, dy: float, pad: float = 5) -> tuple[float, float]:
    """Where a line from a box's centre in direction (dx, dy) leaves the box."""
    t = min((BOX_W / 2 + pad) / abs(dx) if dx else math.inf, (BOX_H / 2 + pad) / abs(dy) if dy else math.inf)
    return cx + dx * t, cy + dy * t


def svg(m: maps.Map, inside: str, selected: str, counts: dict | None, link: Callable[[str, str], str]) -> str:
    """One level of the map as SVG: the boxes inside `inside` and the lines between them."""
    level = m.children(inside)
    n = len(level)
    cols = 1 if n == 1 else 2 if n <= 4 else 3 if n <= 9 else 4
    rows = math.ceil(n / cols)
    width = 2 * MARGIN + cols * BOX_W + (cols - 1) * GAP_X
    height = 2 * MARGIN + rows * BOX_H + (rows - 1) * GAP_Y
    centre = {}
    for k, p in enumerate(level):
        col, row = k % cols, k // cols
        centre[p.id] = (MARGIN + col * (BOX_W + GAP_X) + BOX_W / 2, MARGIN + row * (BOX_H + GAP_Y) + BOX_H / 2)

    pairs: dict[tuple[str, str], dict] = {}            # the lines: one per pair of boxes
    for c in m.connections:
        a, b = maps.shown_at(m, c.a, inside), maps.shown_at(m, c.b, inside)
        if not a or not b or a == b:
            continue
        key = tuple(sorted((a, b)))
        line = pairs.setdefault(key, {"fwd": False, "back": False, "labels": [], "notes": []})
        forward = (a, b) == key
        line["fwd"] |= forward or c.both
        line["back"] |= (not forward) or c.both
        if c.label and c.label not in line["labels"]:
            line["labels"].append(c.label)
        if c.note:
            line["notes"].append(c.note)

    out = [f'<svg viewBox="0 0 {width} {height}" style="max-width:{width}px" role="group" '
           f'aria-label="The parts{" inside " + esc(m.index[inside].name) if inside else ""}, and how they connect">',
           '<defs><marker id="mp-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
           'orient="auto-start-reverse"><path class="mp-head" d="M0,0 L10,5 L0,10 z"/></marker></defs>']
    for (a, b), line in pairs.items():
        (ax, ay), (bx, by) = centre[a], centre[b]
        dx, dy = bx - ax, by - ay
        x1, y1 = edge(ax, ay, dx, dy)
        x2, y2 = edge(bx, by, -dx, -dy)
        marks = (' marker-end="url(#mp-arrow)"' if line["fwd"] else "") + \
                (' marker-start="url(#mp-arrow)"' if line["back"] else "")
        title = "; ".join(line["labels"] + line["notes"])
        out.append(f'<g><title>{esc(title)}</title><line class="mp-line" x1="{x1:.0f}" y1="{y1:.0f}" '
                   f'x2="{x2:.0f}" y2="{y2:.0f}"{marks}/>')
        label = "; ".join(line["labels"])
        if label:
            label = label if len(label) <= 34 else label[:33].rstrip() + "…"
            out.append(f'<text class="mp-label" x="{(x1 + x2) / 2:.0f}" y="{(y1 + y2) / 2 - 4:.0f}" '
                       f'text-anchor="middle">{esc(label)}</text>')
        out.append("</g>")
    for p in level:
        cx, cy = centre[p.id]
        x, y = cx - BOX_W / 2, cy - BOX_H / 2
        done, total = (counts or {}).get(p.id, (0, 0))
        below = " · ".join(t for t in (progress_text(done, total),
                                       f"{len(p.parts)} inside ▸" if p.parts else "") if t)
        title = p.name + (f": {p.line}" if p.line else "")
        out.append(f'<a class="mp-box{" on" if p.id == selected else ""}" href="{esc(link(inside, p.id))}">'
                   f"<title>{esc(title)}</title>"
                   f'<rect x="{x:.0f}" y="{y:.0f}" width="{BOX_W}" height="{BOX_H}" rx="10"/>'
                   f'<text class="n" x="{x + 14:.0f}" y="{y + 24:.0f}">{esc(wrap(p.name, 24, 1)[0])}</text>')
        for k, text in enumerate(wrap(p.line, 31, 2)):
            out.append(f'<text class="l" x="{x + 14:.0f}" y="{y + 44 + 15 * k:.0f}">{esc(text)}</text>')
        if below:
            out.append(f'<text class="p" x="{x + 14:.0f}" y="{y + BOX_H - 12:.0f}">{esc(below)}</text>')
        out.append("</a>")
    out.append("</svg>")
    return "".join(out)


def crumbs(m: maps.Map, inside: str, link: Callable[[str, str], str]) -> str:
    """The path at the top: Map › Downloads › Engine, each step back a link."""
    trail = [f'<a href="{esc(link("", ""))}">{esc(m.title or "Map")}</a>' if inside else esc(m.title or "Map")]
    path = m.path(inside) if inside else []
    for k, p in enumerate(path):
        last = k == len(path) - 1
        trail.append(esc(p.name) if last else f'<a href="{esc(link(p.id, ""))}">{esc(p.name)}</a>')
    return '<p class="mp-crumbs">' + " › ".join(trail) + "</p>"


def elsewhere(m: maps.Map, inside: str) -> list[str]:
    """Connections from the parts shown to parts outside them, as lines of text."""
    if not inside:
        return []
    out = []
    for c in m.connections:
        a, b = maps.shown_at(m, c.a, inside), maps.shown_at(m, c.b, inside)
        if bool(a) == bool(b):
            continue
        arrow = "↔" if c.both else "→"
        out.append(f"{m.index[c.a].name} {arrow} {m.index[c.b].name}" + (f": {c.label}" if c.label else "")
                   + (f" ({c.note})" if c.note else ""))
    return out


def panel(m: maps.Map, selected: str, inside: str, steps, units: dict | None,
          link: Callable[[str, str], str], guide: dict[str, str] | None = None) -> str:
    """What you see beside the map: the part you clicked, or the level you're at. guide: the part's
    section of the guide book, as HTML, by part id (part 4)."""
    counts = maps.progress(m, steps) if steps is not None else None
    if not selected:
        out = ['<div class="mp-panel"><p class="muted">Click a part to see what it is, its steps and its code. '
               "A part with others inside opens with ▸.</p>"]
        if steps is not None and not inside:
            whole = [s for s in steps if maps.part_tag(s.text) not in m.index]
            if whole:
                out.append(f"<h4>For the whole project · {progress_text(*counts[''])}</h4>" + step_list(whole))
        return "".join(out) + "</div>"
    p = m.index[selected]
    out = [f'<div class="mp-panel"><h3>{esc(p.name)}</h3>']
    if p.line:
        out.append(f"<p>{esc(p.line)}</p>")
    if p.note:
        out.append(f'<p class="muted">{esc(p.note)}</p>')
    if p.parts:
        out.append(f'<p><a class="btn sm" href="{esc(link(p.id, ""))}">Open it ▸</a> '
                   f'<span class="muted small">{len(p.parts)} parts inside: '
                   f'{esc(", ".join(c.name for c in p.parts))}</span></p>')
    if guide and guide.get(p.id):
        out.append(f'<h4>In the guide book</h4><div class="md">{guide[p.id]}</div>')
    if steps is not None:
        mine = maps.steps_of(m, p.id, steps)
        out.append(f"<h4>Steps · {progress_text(*counts[p.id]) or 'none yet'}</h4>")
        out.append(step_list(mine) if mine else '<p class="muted small">No step builds this part.</p>')
    if p.code:
        out.append("<h4>Code</h4><ul>")
        for c in p.code:
            out.append(f"<li><code>{esc(c)}</code></li>")
        out.append("</ul>")
        if units is not None:
            found = maps.code_units(p.code, list(units))
            if found:
                out.append('<p class="small">Audits: ' + ", ".join(
                    f"<code>{esc(s)}</code> {'out of date' if units[s].stale else 'current'}" for s in found) + "</p>")
            else:
                out.append('<p class="small muted">No audit covers this code yet.</p>')
    links = []
    for c in m.connections:
        if c.a in m.within(p.id) and c.b not in m.within(p.id):
            other, arrow = c.b, "↔" if c.both else "→"
        elif c.b in m.within(p.id) and c.a not in m.within(p.id):
            other, arrow = c.a, "↔" if c.both else "←"
        else:
            continue
        links.append(f"<li>{arrow} {esc(m.index[other].name)}" + (f": {esc(c.label)}" if c.label else "")
                     + (f' <span class="muted">({esc(c.note)})</span>' if c.note else "") + "</li>")
    if links:
        out.append("<h4>Connections</h4><ul>" + "".join(links) + "</ul>")
    return "".join(out) + "</div>"


def step_list(steps) -> str:
    return "<ul>" + "".join(f'<li class="{"done" if s.done else ""}">{"✓" if s.done else "○"} {esc(step_line(s))}</li>'
                            for s in steps) + "</ul>"


def view(text: str, inside: str, selected: str, steps, units: dict | None,
         link: Callable[[str, str], str], guide: dict[str, str] | None = None) -> tuple[str, str]:
    """(the map, the panel) as HTML for MAP.md's text at one level; steps None for a project's map
    (no plan, so no progress). A map that can't be read shows why, instead of a picture."""
    try:
        m = maps.parse(text)
    except maps.MapError as e:
        items = "".join(f"<li>{esc(p)}</li>" for p in e.problems[:8])
        return f'<p>This map can\'t be read:</p><ul class="small">{items}</ul>', ""
    if inside not in m.index or not m.index[inside].parts:
        inside = ""
    if selected not in m.index:
        selected = ""
    counts = maps.progress(m, steps) if steps is not None else None
    picture = crumbs(m, inside, link) + f'<div class="mp">{svg(m, inside, selected, counts, link)}</div>'
    others = elsewhere(m, inside)
    if others:
        picture += ('<p class="small muted" style="margin-top:10px">Connections outside '
                    f'{esc(m.index[inside].name)}:</p><ul class="small muted">'
                    + "".join(f"<li>{esc(o)}</li>" for o in others) + "</ul>")
    return picture, panel(m, selected, inside, steps, units, link, guide)
