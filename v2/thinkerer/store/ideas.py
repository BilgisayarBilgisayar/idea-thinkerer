"""The inbox and the slugs of proposals (SPEC 3.3; G2 brief, step 04).

`inbox.md` is the user's file too: pure text functions here take and return strings, and the functions
that read, change and write take `ctx.lock("inbox")` for the whole of it. Models: v1's `tasks.parse_inbox`,
`slugify`, `unique_slug`, `webui.add_idea`, `change_idea`, `append_to_section`, `post_idea_edit` and
`attachments.idea_key`.
"""
from __future__ import annotations

import hashlib
import re
import shutil
import unicodedata
from pathlib import Path

from . import files

INBOX_SECTION = "Your ideas"
MAX_TEXT = 8000                      # the longest idea, note or answer accepted (v1's)
BOM = "﻿"
LINKED = ("Only an idea not written up yet can be changed here. "
          "Ask for changes on its proposal instead.")


class IdeaError(Exception):
    """A refusal, with the sentence the page shows."""


# ---- the text of inbox.md ----------------------------------------------------------------------

def inbox_path(ctx) -> Path:
    return ctx.ideas / "inbox.md"


def _split_bom(text: str) -> tuple[str, str]:
    return (BOM, text[1:]) if text.startswith(BOM) else ("", text)


def _is_your_ideas(heading_line: str) -> bool:
    return heading_line[3:].strip().lower() == INBOX_SECTION.lower()


def parse_inbox(text: str) -> list[str]:
    """Every "- " bullet under "## Your ideas", in file order, empty ones skipped, each stripped.

    Other sections are ignored, Gemini's suggestions too (they live on the shelf in v2)."""
    found: list[str] = []
    inside = False
    for raw in _split_bom(text)[1].splitlines():
        line = raw.strip()
        if line.startswith("## "):
            inside = _is_your_ideas(line)
        elif inside and line.startswith("- ") and line[2:].strip():
            found.append(line[2:].strip())
    return found


def load_inbox(ctx) -> list[str]:
    text = files.read_text(inbox_path(ctx))
    return parse_inbox(text) if text is not None else []


def idea_key(line: str) -> str:
    return "idea-" + hashlib.sha256(line.strip().encode("utf-8")).hexdigest()[:10]


def section_bounds(text: str, heading: str) -> tuple[int, int] | None:
    """Start and end of the "## heading" section, heading line included."""
    m = re.search(rf"^## {re.escape(heading)}[^\n]*(\n|$)", text, re.MULTILINE | re.IGNORECASE)
    if not m:
        return None
    nxt = re.search(r"^## ", text[m.end():], re.MULTILINE)
    return m.start(), m.end() + (nxt.start() if nxt else len(text) - m.end())


def append_to_section(text: str, heading: str, block: str) -> str:
    """Add block at the end of the "## heading" section. A missing section is created before the
    first other "## " heading (or at the end)."""
    bom, text = _split_bom(text)
    bounds = section_bounds(text, heading)
    if bounds is None:
        first = re.search(r"^## ", text, re.MULTILINE)
        cut = first.start() if first else len(text)
        return bom + (text[:cut].rstrip("\n") + f"\n\n## {heading}\n{block}\n"
                      + ("\n" + text[cut:] if first else ""))
    start, end = bounds
    rest = text[end:]
    return bom + text[:start] + text[start:end].rstrip("\n") + "\n" + block + "\n" + ("\n" + rest if rest else "")


def _idea_line(idea: str, app: str, apps) -> str:
    """The one-line form of an idea, with the app marker v1 writes: (project `name`)."""
    idea = " ".join(idea.split())
    if not idea:
        raise IdeaError("Write the idea first.")
    if len(idea) > MAX_TEXT:
        raise IdeaError(f"That's too long for one idea (over {MAX_TEXT} characters).")
    if app:
        if app not in apps:
            raise IdeaError("Unknown project.")
        if f"`{app}`" not in idea:
            idea += f" (project `{app}`)"
    return idea


def add_idea(text: str, idea: str, app: str = "", apps=()) -> str:
    """Add "- idea" at the end of the "## Your ideas" section of inbox.md's text."""
    idea = _idea_line(idea, app, apps)
    if idea in parse_inbox(text):
        raise IdeaError("That idea is already in the inbox.")
    return append_to_section(text, INBOX_SECTION, f"- {idea}")


def change_idea(text: str, old: str, new: str, app: str = "", apps=()) -> str:
    """Change an idea's line, or remove it when `new` is empty. Only the first "- old" bullet under
    "## Your ideas" counts."""
    bom, body = _split_bom(text)
    lines = body.split("\n")
    inside, at = False, None
    for n, raw in enumerate(lines):
        line = raw.strip()
        if line.startswith("## "):
            inside = _is_your_ideas(line)
        elif inside and line.startswith("- ") and line[2:].strip() == old:
            at = n
            break
    if at is None:
        raise IdeaError("That idea isn't in the inbox any more.")
    if not " ".join(new.split()):
        del lines[at]
        return bom + "\n".join(lines)
    without = bom + "\n".join(lines[:at] + lines[at + 1:])
    add_idea(without, new, app, apps)                  # the same checks as a new idea
    raw = lines[at]
    indent = raw[:len(raw) - len(raw.lstrip())]
    lines[at] = indent + "- " + _idea_line(new, app, apps) + ("\r" if raw.endswith("\r") else "")
    return bom + "\n".join(lines)


# ---- links to proposals (inbox.json) -----------------------------------------------------------

def _links_path(ctx) -> Path:
    return ctx.ideas / "inbox.json"


def links(ctx) -> dict:
    """{line: {"proposal": "<stem>.md", "at": epoch, "app": name | None}}; {} if missing or broken."""
    return files.read_json(_links_path(ctx), {})


def link(ctx, line: str, *, proposal: str | None = None, app: str | None = None) -> None:
    """Record that `line` became `proposal`, or belongs to `app`.

    Setting a proposal sets `at` to now; a call with only `app` keeps the proposal and `at`."""
    with ctx.lock("inbox"):
        data = links(ctx)
        entry = data.get(line) if isinstance(data.get(line), dict) else None
        if entry is None:
            if proposal is None:
                raise ValueError("a new link needs a proposal")
            entry = {"proposal": proposal, "at": ctx.clock(), "app": app}
        else:
            if proposal is not None:
                entry["proposal"], entry["at"] = proposal, ctx.clock()
            if app is not None:
                entry["app"] = app
            entry.setdefault("app", None)
        data[line] = entry
        files.write_json(_links_path(ctx), data)


def _move_if_free(src: Path, dst: Path) -> None:
    if src.exists() and not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))


def edit_idea(ctx, key: str, new: str, app: str = "", apps=None) -> str | None:
    """Change (or, with `new` empty, remove) the inbox idea whose key is `key`.

    Only an idea not written up yet: a line that is missing or linked to a proposal is refused.
    Returns the new line, or None when removed. Attachments and the timeline follow the new key."""
    apps = ctx.projects if apps is None else apps
    with ctx.lock("inbox"):
        path = inbox_path(ctx)
        try:
            text, newline = files.read_doc(path)
        except (OSError, UnicodeDecodeError):
            raise IdeaError(LINKED) from None
        line = next((l for l in parse_inbox(text) if idea_key(l) == key), None)
        if line is None or links(ctx).get(line):
            raise IdeaError(LINKED)
        changed = change_idea(text, line, new, app, apps)
        if changed != text:
            files.write_doc(path, changed, newline)
        if not " ".join(new.split()):
            return None
        result = _idea_line(new, app, apps)
        new_key = idea_key(result)
        if new_key != key:
            _move_if_free(ctx.ideas / "attachments" / key, ctx.ideas / "attachments" / new_key)
            _move_if_free(ctx.ideas / "timelines" / f"{key}.jsonl", ctx.ideas / "timelines" / f"{new_key}.jsonl")
        return result


# ---- names of proposals ------------------------------------------------------------------------

def slugify(text: str, default: str = "idea") -> str:
    head = text.split(":")[0] if ":" in text[:80] else " ".join(text.split()[:6])
    head = re.sub(r"\(.*?\)", "", head).replace("ı", "i").replace("İ", "I")
    head = unicodedata.normalize("NFKD", head).encode("ascii", "ignore").decode()   # ç->c, ş->s, ğ->g
    slug = re.sub(r"[^a-z0-9]+", "-", head.lower()).strip("-")
    return slug[:50].rstrip("-") or default


def unique_slug(slug: str, taken: set[str]) -> str:
    """`slug`, or `slug-2`, `slug-3` ... the first whose "<name>.md" isn't in `taken` (case ignored)."""
    low = {t.lower() for t in taken}
    name, n = slug, 2
    while f"{name}.md".lower() in low:
        name, n = f"{slug}-{n}", n + 1
    return name


def taken_stems(ctx) -> set[str]:
    """Every "x.md" used by a proposal (ideas\\proposals\\ and each app's proposals\\) or a work folder
    of an app (not the requests copy), so a stem names one thing across the data root."""
    taken: set[str] = set()
    folders = [ctx.ideas / "proposals"]
    work_roots = []
    try:
        apps = [p for p in ctx.projects_dir.iterdir() if p.is_dir()]
    except OSError:
        apps = []
    for app in apps:
        folders.append(app / "proposals")
        work_roots.append(app / "work")
    for folder in folders:
        try:
            taken |= {p.name for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".md"}
        except OSError:
            pass
    for root in work_roots:
        try:
            taken |= {f"{p.name}.md" for p in root.iterdir() if p.is_dir() and p.name != "requests"}
        except OSError:
            pass
    return taken
