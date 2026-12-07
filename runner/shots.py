"""Pictures of an app's design mock, so the user can approve how it will look before it's built.

The guide run of a product with screens writes lab\\<slug>\\design\\mock.html: the main screen as the
finished app will look (prompts\\ui_guide.md). This module photographs it with headless Edge (or
Chrome) at laptop and phone size, as design\\mock-desktop.png and design\\mock-phone.png, which the
web UI shows beside the guide book. The user's request of 2026-12-07: apps looked plain because
no step ever looked at them.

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
SIZES = {"mock-desktop.png": (1440, 900, 1), "mock-phone.png": (390, 844, 2)}   # page width, height, zoom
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


def design_shots(item_dir: Path, browser: Path | None = None, run: Callable = subprocess.run) -> str:
    """Pictures of the item's mock, if it has one. Returns a note for the run record ("" when the item
    has no mock, for example a product with no screens). Never raises."""
    page = item_dir / DESIGN_DIR / MOCK
    if not page.is_file():
        return ""
    browser = browser or find_browser()
    if browser is None:
        return "no Edge or Chrome was found, so the look has no pictures yet"
    try:
        taken = [name for name, size in SIZES.items() if take(page, item_dir / DESIGN_DIR / name, size, browser, run)]
    except OSError as e:
        return f"the pictures of the look couldn't be taken: {e}"
    return ("pictures of the look were taken" if len(taken) == len(SIZES) else
            "the pictures of the look couldn't be taken")
