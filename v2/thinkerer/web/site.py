"""What the server asks of pages, actions and uploads (S2 brief, step 62).

The server is the mechanism; a `Site` is the tables of functions it calls. Later steps fill the tables, one line
each. Also here: the shapes of what goes to the browser, and the hash that tells a page its text moved on.
"""
from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Literal, TypedDict

from ..context import Context

Query = Mapping[str, str]
Fields = Mapping[str, object]


class Refused(Exception):
    """An answer that isn't "done": the HTTP status, the words to show, and a short code for the script."""

    def __init__(self, status: int, text: str, why: str = "refused") -> None:
        super().__init__(text)
        self.status = status
        self.text = text
        self.why = why


@dataclass(frozen=True)
class Done:
    """What an action did: the words to show, and where to move to (an address of the app)."""
    notice: str
    go: str | None = None


@dataclass(frozen=True)
class UploadedFile:
    field: str
    name: str
    data: bytes


@dataclass(frozen=True)
class Upload:
    fields: Mapping[str, str]
    files: tuple[UploadedFile, ...]


View = Callable[[Context, Query], Mapping[str, object]]
Action = Callable[[Context, str, Fields], Done]
Attach = Callable[[Context, str, Upload], Done]


@dataclass(frozen=True)
class Site:
    views: Mapping[str, View]                    # by page
    actions: Mapping[str, Action]                # by action name
    attach: Mapping[str, Attach]                 # by kind of thing attached to
    live: Callable[[Context], str]               # changes when what pages show does (step 63; until then "0")
    side: View | None = None                     # the side panel (step 63)


class Answer(TypedDict):
    page: str
    view: object
    side: object
    live: str
    theme: Literal["day", "night"]
    token: str
    notice: str | None
    go: str | None


class Live(TypedDict):
    live: str
    theme: Literal["day", "night"]


class Problem(TypedDict):
    error: str
    why: str


def _no_change(ctx: Context) -> str:
    return "0"


def site() -> Site:
    """The real tables: empty until step 63."""
    return Site(views={}, actions={}, attach={}, live=_no_change)


def text_hash(text: str) -> str:
    """12 hex digits of the text's SHA-256, "\\r\\n" and "\\r" read as "\\n": an editor's line ends are no change."""
    plain = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(plain.encode("utf-8", "surrogatepass")).hexdigest()[:12]


def same(shown: object, now: str) -> None:
    """Refused (409, "stale") unless `shown` is the hash of the text as it is now."""
    if shown != text_hash(now):
        raise Refused(409, "This changed since you opened the page, so nothing was saved. "
                           "Look at it again and press once more.", "stale")
