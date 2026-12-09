"""Pictures of an app's design, so the user can choose and approve how it will look before it's built.

The guide run of a new app with screens writes three looks to choose from, lab\\<slug>\\design\\
look-1.html to look-3.html (prompts\\ui_guide.md); once the user picks one, a run writes
design\\mock.html from it: the main screen as the finished app will look. This module photographs
each page with headless Edge (or Chrome) at laptop and phone size, as <page>-desktop.png and
<page>-phone.png, which the web UI shows beside the guide book. The user's request of 2026-12-07:
apps looked plain because no step ever looked at them.

The page is a static file a Claude run wrote. What is opened is a copy with a Content-Security-Policy
added at its top that allows no script and nothing from outside the page, with the network also
unreachable (a proxy that doesn't exist, and every host name unresolvable), in a throwaway browser
profile. (Edge's own switch for turning scripts off also stops it taking the picture.) Only the
first screen of each size is captured.

The copy is shown inside a sandboxed frame of exactly the size wanted (no scripts a second way).
Headless Edge on Windows won't make a window narrower than about 500 px: asked for 390 px, it lays
the page out at 504 px and crops the picture, so a phone layout never showed. The frame gives the
page its true size, and CSS zoom draws the phone at twice its size so the picture is sharp.
"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Callable
from urllib.parse import quote

from common import NOWIN

DESIGN, DESIGN_DIR, MOCK = "DESIGN.md", "design", "mock.html"
# A new app is first offered three looks, each from its own subject and audience, and the user picks
# one before DESIGN.md and the mock are written from it (the user's choice of 2026-12-07).
LOOKS, LOOKS_NOTE = 3, "looks.md"
LOOK_PAGES = tuple(f"look-{n}.html" for n in range(1, LOOKS + 1))
PAGES = (MOCK,) + LOOK_PAGES
SIZES = {"desktop": (1440, 900, 1), "phone": (390, 844, 2)}   # page width, height, zoom


def picture(page: str, size: str) -> str:
    """The name of a page's picture at one size: mock-desktop.png, look-2-phone.png."""
    return f"{Path(page).stem}-{size}.png"


PICTURES = frozenset(picture(p, s) for p in PAGES for s in SIZES)   # the runner's pictures, never a run's
TIMEOUT = 60
FRAME = ("<!doctype html><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; "
         "frame-src file:; style-src 'unsafe-inline'\"><style>html,body{{margin:0;overflow:hidden}}"
         "iframe{{display:block;border:0;width:{w}px;height:{h}px;zoom:{z}}}</style>"
         "<iframe sandbox src=\"{src}\"></iframe>")
BROWSERS = (r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
            r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
            r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
            r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")


GUARD = ("<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; "
         "style-src 'unsafe-inline'; img-src data:; font-src data:\">")


def guarded(html: str) -> str:
    """The page with GUARD first, after its doctype, so it covers every script and request below it."""
    m = re.match(r"\s*<!doctype[^>]*>", html, re.I)
    return html[:m.end()] + GUARD + html[m.end():] if m else GUARD + html


def find_browser() -> Path | None:
    for p in BROWSERS:
        path = Path(os.path.expandvars(p))
        if "%" not in str(path) and path.is_file():
            return path
    return None


def command(browser: Path, page: Path, out: Path, window: tuple[int, int], profile: Path) -> list[str]:
    w, h = window
    return [str(browser), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
            "--no-default-browser-check", "--disable-extensions", "--disable-sync", "--mute-audio",
            "--proxy-server=http://127.0.0.1:9", "--host-resolver-rules=MAP * ~NOTFOUND",  # nothing leaves
            f"--user-data-dir={profile}", f"--window-size={w},{h}", f"--screenshot={out}", page.as_uri()]


def take(page: Path, out: Path, size: tuple[int, int, int], browser: Path, run: Callable = subprocess.run) -> bool:
    """One picture of page's first screen at size (width, height, zoom); False if none was made. An
    old picture is removed first, so a picture never shows a design that has since changed."""
    w, h, z = size
    out.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(prefix="mock-shot-", ignore_cleanup_errors=True) as tmp:
        copy = Path(tmp) / "page" / page.name
        copy.parent.mkdir()
        copy.write_text(guarded(page.read_text(encoding="utf-8", errors="replace")), encoding="utf-8")
        frame = copy.parent / "_frame.html"
        frame.write_text(FRAME.format(w=w, h=h, z=z, src=quote(page.name)), encoding="utf-8")
        try:
            run(command(browser, frame, out, (w * z, h * z), Path(tmp) / "profile"), capture_output=True,
                timeout=TIMEOUT, creationflags=NOWIN)
        except (OSError, subprocess.SubprocessError):
            return False
    return out.is_file() and out.stat().st_size > 0


def stale(item_dir: Path, page: str) -> bool:
    """Whether a page has no pictures yet, or one older than the page."""
    folder = item_dir / DESIGN_DIR
    when = (folder / page).stat().st_mtime
    return any(not (folder / picture(page, s)).is_file() or (folder / picture(page, s)).stat().st_mtime < when
               for s in SIZES)


def design_shots(item_dir: Path, browser: Path | None = None, run: Callable = subprocess.run) -> str:
    """Pictures of the item's mock and of the looks offered, those that are new or changed since their
    pictures. Returns a note for the run record ("" when there was nothing to photograph, for example a
    product with no screens). Never raises."""
    todo = [p for p in PAGES if (item_dir / DESIGN_DIR / p).is_file() and stale(item_dir, p)]
    if not todo:
        return ""
    what = "the look" if len(todo) == 1 else f"the {len(todo)} looks"
    browser = browser or find_browser()
    if browser is None:
        return f"no Edge or Chrome was found, so {what} {'has' if len(todo) == 1 else 'have'} no pictures yet"
    folder = item_dir / DESIGN_DIR
    try:
        taken = [1 for p in todo for s, size in SIZES.items()
                 if take(folder / p, folder / picture(p, s), size, browser, run)]
    except OSError as e:
        return f"the pictures of {what} couldn't be taken: {e}"
    return (f"pictures of {what} were taken" if len(taken) == len(todo) * len(SIZES) else
            f"the pictures of {what} couldn't be taken")
