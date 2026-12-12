"""The looks of the map (part 7 of the map plan, PRODUCT.md section 10), drawn from a real map: the
piano build's MAP.md and its steps. Each page opens in one look and switches to the others in place,
as the app's Map tab does: drag to move, scroll to zoom, click a part to open it, Back and Esc to go
back, the Depth slider for how far each block opens.

The pages are made with the app's own code (runner\\mapstage.py) and files (runner\\static\\map), so
what you see here is what the app shows; frame.css is only the page around the map.

    python design\\map-looks\\make_map_looks.py            the pages
    python design\\map-looks\\make_map_looks.py --shots    and pictures of each (Edge, headless)

The pages read nothing and fetch nothing: the map and the script are written into each page.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlencode

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "runner"))

import drawings  # noqa: E402
import maps  # noqa: E402
import mapstage  # noqa: E402
import tasks  # noqa: E402
import shots  # noqa: E402

BUILD = ROOT / "lab" / "improve-my-piano-practice-software-project-piano-p"
TITLE = "Piano Practice Studio, next version"
LOOKS = (("look-1-rooms.html", "rooms"), ("look-2-board.html", "board"),
         ("look-3-sky.html", "sky"), ("look-4-palace.html", "palace"))
TABS = ("Conversation", "Map", "Requests", "Audits", "Proposal", "Guide book", "Progress", "Files", "Rules")
# In the app a part's card ends with the forms that change it; here, buttons that say so.
ACTS = ('<div class="acts"><button type="button" class="main" data-mock="Change this part">Change this part</button>'
        '<button type="button" data-mock="Add a part inside">Add a part inside</button></div>')


def link(at: str, part: str) -> str:
    return "#" + urlencode({k: v for k, v in (("in", at), ("part", part)) if v})


def page(look: str, d: dict, sheets: dict[str, str]) -> str:
    css = (HERE / "frame.css").read_text(encoding="utf-8") + mapstage.css()
    script = mapstage.script().replace("</script", "<\\/script")
    tabs = "".join(f'<a{" class=on" if t == "Map" else ""}>{t}</a>' for t in TABS)
    stage = mapstage.stage(d, sheets, look, mapstage.dock(look), key="design", route="hash",
                           label=f"The map of {d['title']}")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Map, look: {mapstage.LOOKS[look]}</title><style>{css}</style></head>
<body>
<header class="top">
  <div class="who"><span class="tile">{drawings.svg("piano")}</span><div><div class="crumb">Projects / piano-practice / In development</div>
  <h1>{TITLE}</h1></div></div>
  <nav class="tabs" aria-label="Tabs">{tabs}</nav>
</header>
{stage}
<script>{script}</script>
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
    m = maps.parse((BUILD / "MAP.md").read_text(encoding="utf-8"))
    steps = tasks.parse_progress((BUILD / "PROGRESS.md").read_text(encoding="utf-8")).steps
    d = mapstage.data(m, steps, "Piano Practice", TITLE)
    sheets = {p["id"]: mapstage.sheet(d, p["id"], link, "build", ACTS) for p in d["parts"]}
    for file, look in LOOKS:
        (HERE / file).write_text(page(look, d, sheets), encoding="utf-8", newline="\n")
        print("wrote", HERE / file)
    if "--shots" in sys.argv:
        for file, _ in LOOKS:
            stem = file[:-5]
            take(HERE / file, HERE / f"{stem}-whole.png", 1440, 900, "shot=1")
            take(HERE / file, HERE / f"{stem}-inside.png", 1440, 900, "in=practice-studio&shot=1")
            take(HERE / file, HERE / f"{stem}-open.png", 1440, 900, "in=practice-studio&part=scoring&shot=1")
            take(HERE / file, HERE / f"{stem}-day.png", 1440, 900, "in=practice-studio&shot=1", day=True)
            take(HERE / file, HERE / f"{stem}-phone.png", 390, 844, "in=practice-studio&shot=1")


if __name__ == "__main__":
    main()
