"""A map drawn plainly on the server, as SVG: boxes and lines in the page's own colours, no script,
nothing from the internet. Used for a proposal's rough map (its Proposal tab) and the step list
under a build's map; the Map tab itself is mapstage.py with the looks in static/map (SPEC.md 5.8,
part 7). This module drew the whole Map tab before part 7.
"""
from __future__ import annotations

import html
import math
import textwrap
from typing import Callable

import maps

BOX_W, BOX_H, GAP_X, GAP_Y, MARGIN = 210, 96, 130, 72, 16

CSS = """
.mp svg{width:100%;height:auto;display:block;overflow:visible}
.mp-box rect{fill:var(--card2);stroke:var(--line);stroke-width:1.5}
.mp-box:hover rect,.mp-box:focus rect{stroke:var(--mist)}.mp-box:focus{outline:none}
.mp-box.on rect{stroke:var(--lamptext);stroke-width:2.5}
.mp-box text{font-family:inherit}.mp-box .n{font-weight:650;fill:var(--text);font-size:14.5px}
.mp-box .l{fill:var(--mist);font-size:12px}.mp-box .p{fill:var(--dim);font-size:11.5px}
.mp-line{stroke:var(--mist);stroke-width:1.4;fill:none}.mp-head{fill:var(--mist)}
.mp-label{fill:var(--mist);font-size:11.5px;paint-order:stroke;stroke:var(--card);stroke-width:5px;
stroke-linejoin:round}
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


def step_list(steps) -> str:
    return "<ul>" + "".join(f'<li class="{"done" if s.done else ""}">{"✓" if s.done else "○"} {esc(step_line(s))}</li>'
                            for s in steps) + "</ul>"
