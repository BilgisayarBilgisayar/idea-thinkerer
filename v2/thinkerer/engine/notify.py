"""Windows notifications for what newly waits for the user (SPEC 5.9; G4 brief, step 34). v1 has none.

`check` compares what waits with `state\\notified.json` and shows one notification for each new thing; `toast` shows it
through Windows PowerShell, which has Windows' own toast types. No text of ours is ever part of a command line (the XML
goes through the environment), nothing leaves the PC, and the one address a notification opens is on 127.0.0.1.

A key is written down just before its notification is sent, so two checks at the same moment never show it twice; it is
taken out again when it couldn't be shown, and when it stops waiting.
"""
from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from xml.sax.saxutils import escape

from ..store import files
from . import quota

if TYPE_CHECKING:
    from ..context import Context

# The AppUserModelID of Windows PowerShell: a toast is shown only for a program Windows knows.
APP_ID = "{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe"
PORT = 8711
MAX_TITLE, MAX_TEXT = 80, 200
TIMEOUT = 30                        # seconds PowerShell may take
FILE = "notified.json"              # in state\: {key: when it was written down}
LOCK = "notified"
VARIABLE = "THINKERER_TOAST"        # the environment variable that holds the XML
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# The same for every notification, and without a double quote, which the command line's quoting would have to escape.
SCRIPT = "; ".join((
    "$ErrorActionPreference = 'Stop'",
    "[void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]",
    "[void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]",
    "$xml = [Windows.Data.Xml.Dom.XmlDocument]::new()",
    f"$xml.LoadXml($env:{VARIABLE})",
    "$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)",
    f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{APP_ID}').Show($toast)",
))
COMMAND = ("powershell.exe", "-NoProfile", "-NonInteractive", "-Command", SCRIPT)
_NOT_XML = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")     # what XML 1.0 doesn't allow


@dataclass(frozen=True)
class Waiting:                    # what the flows tell the engine
    key: str                      # the need's key
    title: str
    text: str
    link: str
    stuck: bool = False           # a stuck step's question: shown at night too


Sender = Callable[[str, str, str], bool]          # (title, text, url) -> was it shown


def page_url(link: str, port: int = PORT) -> str:
    """The address of a page of this app. ValueError unless `link` starts with one `/` and holds no backslash, space or
    control character, and `port` is a port."""
    if (not link.startswith("/") or link.startswith("//") or "\\" in link or " " in link or not link.isprintable()):
        raise ValueError(f"not a page of this app: {link!r}")
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError(f"not a port: {port!r}")
    return f"http://127.0.0.1:{port}{link}"


def _xml(value: str) -> str:
    return escape(_NOT_XML.sub("", value), {'"': "&quot;", "'": "&apos;"})


def toast_xml(title: str, text: str, url: str) -> str:
    """A notification of two texts with one button, Open; a click on the notification itself opens `url` too."""
    address = _xml(url)
    return (f'<toast launch="{address}" activationType="protocol"><visual><binding template="ToastGeneric">'
            f"<text>{_xml(title)}</text><text>{_xml(text)}</text></binding></visual><actions>"
            f'<action content="Open" activationType="protocol" arguments="{address}"/></actions></toast>')


def toast(title: str, text: str, url: str, *, run: Callable[..., Any] = subprocess.run) -> bool:
    """Show one notification: True when PowerShell ended with 0, False for anything else, never an exception."""
    try:
        done = run(list(COMMAND), env={**os.environ, VARIABLE: toast_xml(title, text, url)}, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW, timeout=TIMEOUT)
        return bool(done.returncode == 0)
    except Exception:
        return False


def _update(ctx: Context, change: Callable[[dict[str, Any]], None]) -> None:
    """Change `notified.json` under its lock. A file that is broken reads as empty: it is a cache."""
    path = ctx.state / FILE
    with ctx.lock(LOCK):
        before: dict[str, Any] = files.read_json(path, {})
        after = dict(before)
        change(after)
        if after != before:
            files.write_json(path, after)


def _claim(ctx: Context, key: str, now: float) -> bool:
    """Write `key` down; False when it already is: it was shown, or another check is showing it now."""
    taken: list[str] = []

    def change(known: dict[str, Any]) -> None:
        if key not in known:
            known[key] = now
            taken.append(key)

    _update(ctx, change)
    return bool(taken)


def _release(ctx: Context, key: str) -> None:
    """Take `key` out again: it couldn't be shown, so the next check tries once more."""
    def change(known: dict[str, Any]) -> None:
        known.pop(key, None)

    _update(ctx, change)


def check(ctx: Context, waiting: Sequence[Waiting], *, now: float, send: Sender = toast,
          port: int = PORT) -> list[str]:
    """E32: one notification for each thing in `waiting` that none was shown for, and the keys shown, in order. A key
    that no longer waits is forgotten. In the night only a stuck step is shown, and the rest waits for the day; with the
    switch off nothing is shown, and all of it counts as shown."""
    unique: dict[str, Waiting] = {}
    for item in waiting:
        unique.setdefault(item.key, item)
    on = ctx.settings.get("notifications") is not False
    night = quota.period_at(ctx.settings, now) == "night"

    def forget(known: dict[str, Any]) -> None:
        for key in [k for k in known if k not in unique]:
            del known[key]
        if not on:
            for key in unique:
                known.setdefault(key, now)

    _update(ctx, forget)
    shown: list[str] = []
    for item in unique.values():
        if not on or (night and not item.stuck) or not _claim(ctx, item.key, now):
            continue
        try:
            ok = send(item.title, item.text, page_url(item.link, port))
        except Exception:
            ctx.log.exception("the notification for %s failed", item.key)
            ok = False
        if ok:
            shown.append(item.key)
        else:
            ctx.log.warning("no notification for %s was shown; the next check tries again", item.key)
            _release(ctx, item.key)
    return shown
