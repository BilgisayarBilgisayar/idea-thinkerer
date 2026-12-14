"""Home's looks (NEXT-PLAN.md 3: "Home is too boring: three looks for Home, as for the map"). Home shows the
same things in each look, with every button and form working; only the way they are laid out changes.
Four were built on 2026-12-14; the user kept two the same day:

- The loop: the app's loop, idea to proposal to your decision to building to the result, drawn as a
  ring of moons; everything on Home sits at its stage of the loop, with problems in the middle. The
  default.
- Tonight: the hours around now as a strip of sky (your night hours dark and starry, the day hours lit,
  with dawn and dusk at their edges, a few clouds and the sun on its arc), the 5-hour window and its
  reset on it, what ran earlier on its left, what needs you at "now", and what comes next on its right.

The server writes Home's data as JSON beside the old cards (webui.home_data); the browser draws the look
from it with the app's own script, written in TypeScript (runner\\web\\src\\home, compiled to
static\\home\\*.js, served as /static/home/<file>.js): nothing in the page runs, as the
Content-Security-Policy asks. The cards are not a look any more: they are only what Home shows when the
script can't run (no JavaScript, or a look that failed to draw). The pick is remembered in
state\\settings.json ("home_look"), as the map's look is; an old pick ("cards", "letter") means the default.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

import mapstage

LOOKS = {"loop": "The loop", "tonight": "Tonight"}
DEFAULT_LOOK = "loop"
STATIC = Path(__file__).resolve().parent / "static" / "home"
SCRIPT = "home.js"                       # the entry; it imports the others from the same folder
NAME_RE = re.compile(r"[a-z][a-z0-9-]*\.js")
# Where each thing on Home sits in the loop (and in the other looks' groups).
STAGES = ("give", "write", "decide", "build", "take")


def look_of(settings: dict) -> str:
    look = settings.get("home_look")
    return look if look in LOOKS else DEFAULT_LOOK


def css() -> str:
    return (STATIC / "home.css").read_text(encoding="utf-8")


def script_file(name: str) -> Path | None:
    """One of the looks' compiled scripts by its file name, or None: only plain names in static\\home."""
    if not NAME_RE.fullmatch(name):
        return None
    path = STATIC / name
    return path if path.is_file() else None


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def need_stage(cls: str) -> str:
    """A "Needs you" line's place: a problem ("bad") sits in the middle, a finished result is yours to
    take, anything else (a proposal, a question, a guide book, a look to pick) waits for your decision."""
    return {"bad": "problem", "ok": "take"}.get(cls, "decide")


def task_stage(kind: str) -> str:
    """Writing proposals and revising them is the proposal's stage; everything else is building."""
    return "write" if kind in ("propose", "revise", "suggest") else "build"


def payload(d: dict) -> str:
    return mapstage.payload(d)


def data_block(d: dict) -> str:
    """Home's data as the script reads it, inside Home's live part so it is renewed with it."""
    return f'<script type="application/json" class="hl-data">{payload(d)}</script>'


def dock(look: str, fields: str) -> str:
    """The buttons that switch Home's look, the one in use pressed. Without the script they post the form
    and the pick is saved (the page still shows the cards, as the script can't run); with it, the look
    changes in place and the pick is saved in the background."""
    buttons = "".join(f'<button type="submit" name="value" value="{k}" data-home-look="{k}" '
                      f'class="{"on" if k == look else ""}" aria-pressed="{"true" if k == look else "false"}">'
                      f"{esc(name)}</button>" for k, name in LOOKS.items())
    return (f'<form class="hl-dock" method="post" action="/settings" aria-label="Look of Home">{fields}'
            f"<span>Look</span>{buttons}</form>")


NOSCRIPT = ("<noscript><style>.hl .hl-classic{display:block!important}.hl .hl-view{display:none!important}"
            "</style></noscript>")


def page(look: str, dock_html: str, classic: str, compose: str) -> str:
    """Home's body: the heading and the dock, the cards (Home's live part and the new idea box, shown only
    without the script), and the empty view the script draws the look in. The script moves the new idea box into the look's place for
    it, so what you type survives a switch."""
    look = look if look in LOOKS else DEFAULT_LOOK
    return (f'<div class="hl" data-look="{look}"><div class="hl-head"><h1>Home</h1>{dock_html}</div>'
            f'<div class="hl-classic">{classic}<div class="hl-compose">{compose}</div></div>'
            '<div class="hl-view"></div>'
            f"{NOSCRIPT}</div>")
