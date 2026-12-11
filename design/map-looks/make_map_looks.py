"""Three looks for the map (part 7 of the map plan, PRODUCT.md section 10), drawn from a real map:
the piano build's MAP.md and its steps. Each look is one page you can open in a browser and use:
drag to move, scroll to zoom, click a part to open it, Back and Esc to go back.

    python design\\map-looks\\make_map_looks.py            the three pages
    python design\\map-looks\\make_map_looks.py --shots    and pictures of each (Edge, headless)

The pages read nothing and fetch nothing: the map is written into each page.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "runner"))

import drawings  # noqa: E402
import maps  # noqa: E402
import tasks  # noqa: E402
import shots  # noqa: E402

BUILD = ROOT / "lab" / "improve-my-piano-practice-software-project-piano-p"
TITLE = "Piano Practice Studio, next version"
LOOKS = (("look-1-rooms.html", "Rooms", "rooms.js"),
         ("look-2-board.html", "Board", "board.js"),
         ("look-3-sky.html", "Night sky", "sky.js"),
         ("look-4-palace.html", "Mind palace", "palace.js"))
TABS = ("Conversation", "Map", "Requests", "Audits", "Proposal", "Guide book", "Progress", "Files", "Rules")
ORDER = ("cobalt", "pink", "sun", "mint", "grape", "tangerine", "sky", "lime")   # a hue per top part


def step_title(text: str) -> tuple[str, bool]:
    """("Scoring engine", False) from a step's line: its name before the details in brackets."""
    text = maps.strip_tags(text).strip()
    optional = text.startswith("(Optional")
    text = re.sub(r"^\([^)]*\)\s*", "", text)
    name = re.split(r"\s\(|:\s`", text, maxsplit=1)[0]
    return name.strip().rstrip(":"), optional


def data() -> dict:
    m = maps.parse((BUILD / "MAP.md").read_text(encoding="utf-8"))
    steps = tasks.parse_progress((BUILD / "PROGRESS.md").read_text(encoding="utf-8")).steps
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
        bg, ink = drawings.HUES[hue[top.id]]          # rooms: a family's colour, from its top part
        own_bg, own_ink = drawings.HUES[hue[p.id]]
        own = {s.n for s in steps if maps.part_tag(s.text) == p.id}
        parts.append({
            "id": p.id, "name": p.name, "line": p.line, "note": p.note, "code": p.code,
            "parent": p.parent, "children": [c.id for c in p.parts],
            "depth": _depth(m, p.id),
            "hue": bg, "ink": ink, "own": own_bg, "ownInk": own_ink, "done": done[p.id][0], "total": done[p.id][1],
            "steps": [{"n": s.n, "title": step_title(s.text)[0], "optional": step_title(s.text)[1],
                       "done": s.done, "own": s.n in own}
                      for s in maps.steps_of(m, p.id, steps)],
        })
    return {"title": "Piano Practice", "build": TITLE, "top": [p.id for p in m.parts], "parts": parts,
            "connections": [{"a": c.a, "b": c.b, "label": c.label, "note": c.note, "both": c.both}
                            for c in m.connections],
            "whole": {"done": sum(s.done for s in steps), "total": len(steps)}}


def _depth(m: maps.Map, pid: str) -> int:
    n, p = 0, m.index[pid]
    while p.parent:
        n, p = n + 1, m.index[p.parent]
    return n


def page(file: str, name: str, script: str, d: dict) -> str:
    css = (HERE / "src" / "map.css").read_text(encoding="utf-8")
    common = (HERE / "src" / "map.js").read_text(encoding="utf-8")
    own = (HERE / "src" / script).read_text(encoding="utf-8")
    look = script[:-3]
    tabs = "".join(f'<a{" class=on" if t == "Map" else ""}>{t}</a>' for t in TABS)
    dock = "".join(f'<a href="{f}"{" class=on aria-current=page" if f == file else ""}>{n}</a>' for f, n, _ in LOOKS)
    piano = drawings.svg("piano")
    payload = json.dumps(d, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Map, look: {name}</title><style>{css}</style></head>
<body class="look-{look}">
<header class="top">
  <div class="who"><span class="tile">{piano}</span><div><div class="crumb">Projects / piano-practice / In development</div>
  <h1>{TITLE}</h1></div></div>
  <nav class="tabs" aria-label="Tabs">{tabs}</nav>
</header>
<main class="stage" id="stage">
  <div class="view" id="view" tabindex="-1"><div class="world" id="world"></div></div>
  <div class="bar"><nav class="where" id="where" aria-label="Where you are"></nav>
    <div class="zoom"><button type="button" data-zoom="out" aria-label="Zoom out">&minus;</button>
    <button type="button" data-zoom="in" aria-label="Zoom in">+</button>
    <button type="button" data-zoom="home">Whole map</button></div></div>
  <aside class="panel" id="panel" aria-live="polite"></aside>
  <p class="hint" id="hint">Drag to move around, scroll to zoom, click a part to open it. Esc goes back.</p>
  <div class="dock" aria-label="Looks to compare"><span>Look</span>{dock}
    <button type="button" id="theme">Day</button></div>
  <div class="toast" id="toast" role="status"></div>
</main>
<script>window.MAP_DATA = {payload};</script>
<script>{common}</script>
<script>{own}</script>
<script>MapLooks.start();</script>
</body></html>
"""


def take(file: Path, out: Path, w: int, h: int, hash_: str = "", day: bool = False) -> None:
    """A picture of one look at width w and height h, at the state the URL's hash names."""
    browser = shots.find_browser()
    if not browser:
        sys.exit("No Edge or Chrome found for pictures.")
    url = file.as_uri() + ("#" + hash_ if hash_ else "") + ("" if not day else ("&" if hash_ else "#") + "theme=day")
    with tempfile.TemporaryDirectory(prefix="map-look-", ignore_cleanup_errors=True) as tmp:
        cmd = [str(browser), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
               "--no-default-browser-check", "--disable-extensions", "--disable-sync", "--mute-audio",
               "--proxy-server=http://127.0.0.1:9", "--host-resolver-rules=MAP * ~NOTFOUND",
               f"--user-data-dir={tmp}", f"--window-size={w},{h}", "--virtual-time-budget=4000",
               f"--screenshot={out}", url]
        subprocess.run(cmd, capture_output=True, timeout=90)
    print(out.name, "ok" if out.exists() else "MISSING")


def main() -> None:
    d = data()
    for file, name, script in LOOKS:
        (HERE / file).write_text(page(file, name, script, d), encoding="utf-8")
        print("wrote", HERE / file)
    if "--shots" in sys.argv:
        for file, _, script in LOOKS:
            stem = file[:-5]
            take(HERE / file, HERE / f"{stem}-whole.png", 1440, 900, "shot=1")
            take(HERE / file, HERE / f"{stem}-inside.png", 1440, 900, "in=practice-studio&shot=1")
            take(HERE / file, HERE / f"{stem}-open.png", 1440, 900, "in=practice-studio&part=scoring&shot=1")
            take(HERE / file, HERE / f"{stem}-day.png", 1440, 900, "in=practice-studio&shot=1", day=True)
            take(HERE / file, HERE / f"{stem}-phone.png", 390, 844, "in=practice-studio&shot=1")


if __name__ == "__main__":
    main()
