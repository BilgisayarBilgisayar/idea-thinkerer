"""The sections of `ideas\\about-me.md` (G5 brief, step 37): read one, leave one out, or replace one's body while every
other byte stays as it was. A section begins at `## <title>` (the title may be followed by a space or a bracket, as in
v1's `## Taste (learned ...)`) and ends before the next `# ` or `## ` heading or a `---` line. The same title twice: the
first counts. The text functions take and give line ends as `\\n`. The file is the user's own, and personal: nothing
here logs it or puts it in an error.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

from ..store import files

if TYPE_CHECKING:
    from ..context import Context

BOM = "\ufeff"
BEFORE = "How proposals use this profile"                 # v1's place for a section that isn't there yet
_END = re.compile(r"^(?:#{1,2} |---[ \t\r]*$)", re.MULTILINE)


class Changed(ValueError):
    """The section isn't what the caller read any more."""


def path(ctx: Context) -> Path:
    return ctx.ideas / "about-me.md"


def _normal(text: str) -> str:
    return text.removeprefix(BOM).replace("\r\n", "\n").replace("\r", "\n")


def read(ctx: Context) -> str:
    """The profile; "" when there is none or it can't be read."""
    return _normal(files.read_text(path(ctx)) or "")


def _heading(title: str, text: str) -> re.Match[str] | None:
    return re.search(rf"^## {re.escape(title)}(?=\s|$|\()", text, re.MULTILINE)


def _bounds(text: str, title: str) -> tuple[int, int, int] | None:
    """(start of the heading, start of the body, end of the section)."""
    found = _heading(title, text)
    if found is None:
        return None
    newline = text.find("\n", found.end())
    body = len(text) if newline < 0 else newline + 1
    end = _END.search(text, body)
    return found.start(), body, end.start() if end else len(text)


def section(text: str, title: str) -> str:
    """The body under `## <title>`, without the blank lines around it; "" when there is none."""
    text = _normal(text)
    bounds = _bounds(text, title)
    return text[bounds[1]:bounds[2]].strip() if bounds else ""


def without(text: str, title: str) -> str:
    """v1's `taste.without_section`, for any title: the text without that section (the first of that title)."""
    text = _normal(text)
    bounds = _bounds(text, title)
    if bounds:
        text = text[:bounds[0]] + text[bounds[2]:]
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _spliced(text: str, title: str, body: str, newline: str) -> str:
    """`text` (its line ends as they are) with the section's body replaced, or the section added."""
    bounds = _bounds(text, title)
    body = body.replace("\n", newline)
    if bounds is None:
        before = _heading(BEFORE, text)
        at = before.start() if before else len(text)
        head, rest = text[:at], text[at:]
        if head and not head.endswith(("\n\n", "\n\r\n")):
            head += newline if head.endswith("\n") else newline * 2
        return head + f"## {title}{newline}{body}{newline}" + (newline + rest if rest else "")
    _start, start, end = bounds
    old = text[start:end]
    tail = old[len(old.rstrip()):].lstrip(" \t")            # the spaces after the old last line go with it
    if not old.strip():
        tail = newline * 2 if end < len(text) else newline
    elif not tail and end < len(text):
        tail = newline
    head = text[:start]
    if not head.endswith("\n"):
        head += newline
    return head + body + tail + text[end:]


def put(ctx: Context, title: str, body: str, *, expect: str | None = None) -> None:
    """Replace the body of the section `title` (or add the section), under the `about-me` lock; everything else stays
    byte for byte, a BOM and CRLF too. ValueError, and nothing written, for a body that would end its own section (a
    heading or a `---` line) or a file that isn't UTF-8 text; `Changed` when `expect` is given and the section no
    longer reads so."""
    body = _normal(body).strip("\n")
    if _END.search(body):
        raise ValueError("a section's text can't hold a heading or a --- line")
    with ctx.lock("about-me"):
        target = path(ctx)
        try:
            raw = target.read_bytes()
        except FileNotFoundError:
            raw = b""
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError("about-me.md isn't UTF-8 text") from None
        bom = BOM if text.startswith(BOM) else ""
        text = text[len(bom):]
        if expect is not None and section(text, title) != expect:
            raise Changed(f"the {title} section changed")
        newline = "\r\n" if "\r\n" in text else "\n"
        files.write_text(target, bom + _spliced(text, title, body, newline))
