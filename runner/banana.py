"""The banana (issue #2, SPEC.md 5.12): each second the UI runs, a one-in-a-million chance that a
large banana appears on every page. Once it's there it stays until the UI is closed and started
again: it lives in memory only, so nothing is written and a restart clears it.

It's one emoji in the page's own markup, which the CSP already allows (inline styles yes, scripts
no), so it needs no route, no file and no new rule. Zero potassium."""
from __future__ import annotations

import random
import threading
from typing import Callable

CHANCE = 1e-6                     # per second: the mean wait is 1,000,000 s, about 11.57 days
TICK = 1.0                        # seconds between rolls

# Over everything, clicks pass through it, hidden from screen readers; tilted 4° (angle of attack).
BANANA = ('<div class="banana" aria-hidden="true" style="position:fixed;inset:0;display:flex;'
          'align-items:center;justify-content:center;pointer-events:none;z-index:2147483647;'
          'font-size:70vmin;line-height:1;transform:rotate(-4deg)">\U0001F34C</div>')

_here = threading.Event()         # set once; only a restart clears it


def here() -> bool:
    return _here.is_set()


def roll(rng: Callable[[], float] = random.random) -> bool:
    """One second's chance. True once the banana is here; later rolls can't take it away."""
    if not _here.is_set() and rng() < CHANCE:
        _here.set()
    return _here.is_set()


def watch(stop: threading.Event | None = None, rng: Callable[[], float] = random.random,
          tick: float = TICK) -> None:
    """Rolls every tick until the banana comes (nothing left to roll for after that) or stop is set."""
    stop = stop or threading.Event()
    while not roll(rng) and not stop.wait(tick):
        pass


def start() -> None:
    threading.Thread(target=watch, name="banana", daemon=True).start()


def wear(page: str) -> str:
    """The page, with the banana just before its last </body> once the banana is here."""
    if not _here.is_set():
        return page
    head, tag, tail = page.rpartition("</body>")
    return head + BANANA + tag + tail if tag else page + BANANA
