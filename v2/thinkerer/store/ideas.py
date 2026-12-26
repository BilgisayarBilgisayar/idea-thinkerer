"""The inbox, the slugs and the proposals (SPEC 3.3; G2 brief, steps 04 and 05).

`inbox.md` is the user's file too: pure text functions here take and return strings, and the functions
that read, change and write take `ctx.lock("inbox")` for the whole of it. Models: v1's `tasks.parse_inbox`,
`slugify`, `unique_slug`, `webui.add_idea`, `change_idea`, `append_to_section`, `post_idea_edit` and
`attachments.idea_key`.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import re
import shutil
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Container, Iterable
from typing import TYPE_CHECKING, Any, Callable

from . import files, timeline

if TYPE_CHECKING:
    from ..context import Context

INBOX_SECTION = "Your ideas"
MAX_TEXT = 8000                      # the longest idea, note or answer accepted (v1's)
BOM = "﻿"
BROKEN_LINKS = ("The list of ideas already written up (inbox.json) can't be read, so I won't change an idea "
                "until it is looked at.")
LINKED = ("Only an idea not written up yet can be changed here. "
          "Ask for changes on its proposal instead.")


class IdeaError(Exception):
    """A refusal, with the sentence the page shows."""


# ---- the text of inbox.md ----------------------------------------------------------------------

def inbox_path(ctx: Context) -> Path:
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


def load_inbox(ctx: Context) -> list[str]:
    text = files.read_text(inbox_path(ctx))
    return parse_inbox(text) if text is not None else []


def idea_key(line: str) -> str:
    return "idea-" + hashlib.sha256(line.strip().encode("utf-8")).hexdigest()[:10]


def fingerprint(text: str) -> str:
    """What makes two one-line texts the same one: the SHA-256 of the text in small letters without signs and spaces
    (the Turkish dotless i counts as i); "" for a text with no letter or digit."""
    low = unicodedata.normalize("NFC", text).casefold().replace("\u0131", "i")
    plain = "".join(c for c in low if c.isalnum())
    return hashlib.sha256(plain.encode("utf-8", "replace")).hexdigest() if plain else ""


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


def _idea_line(idea: str, app: str, apps: Container[str]) -> str:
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


def add_idea(text: str, idea: str, app: str = "", apps: Container[str] = ()) -> str:
    """Add "- idea" at the end of the "## Your ideas" section of inbox.md's text."""
    idea = _idea_line(idea, app, apps)
    if idea in parse_inbox(text):
        raise IdeaError("That idea is already in the inbox.")
    return append_to_section(text, INBOX_SECTION, f"- {idea}")


def change_idea(text: str, old: str, new: str, app: str = "", apps: Container[str] = ()) -> str:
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

def _links_path(ctx: Context) -> Path:
    return ctx.ideas / "inbox.json"


def links(ctx: Context) -> dict[str, Any]:
    """{line: {"proposal": "<stem>.md", "at": epoch, "app": name | None}}; {} if missing or broken."""
    value = files.read_json(_links_path(ctx), {})
    return value if isinstance(value, dict) else {}


def _stored_links(ctx: Context) -> dict[str, Any] | None:
    """inbox.json's dict; {} when there is none (or it is empty); None when it is there but can't be read."""
    path = _links_path(ctx)
    if not path.exists():
        return {}
    try:
        raw = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    if not raw.strip():
        return {}
    try:
        value = json.loads(raw)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def links_problem(ctx: Context) -> str | None:
    """BROKEN_LINKS when inbox.json is there and can't be read as a dict (every idea would look not written up)."""
    return BROKEN_LINKS if _stored_links(ctx) is None else None


def link(ctx: Context, line: str, *, proposal: str | None = None, app: str | None = None) -> None:
    """Record that `line` became `proposal`, or belongs to `app`.

    Setting a proposal sets `at` to now; a call with only `app` keeps the proposal and `at`. A file that
    can't be read is never overwritten: it is renamed to `inbox.json.broken-<epoch>` first (as runs.json is)."""
    with ctx.lock("inbox"):
        stored = _stored_links(ctx)
        if stored is None:
            target = files.set_aside(_links_path(ctx), ctx.clock)
            ctx.log.warning("inbox.json could not be read; kept as %s and started anew", target.name)
            stored = {}
        data = stored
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


def edit_idea(ctx: Context, key: str, new: str, app: str = "", apps: Container[str] | None = None) -> str | None:
    """Change (or, with `new` empty, remove) the inbox idea whose key is `key`.

    Only an idea not written up yet: a line that is missing or linked to a proposal is refused.
    Returns the new line, or None when removed. Attachments and the timeline follow the new key."""
    from . import attachments        # here: attachments imports this module
    apps = ctx.projects if apps is None else apps
    with ctx.lock("inbox"):
        path = inbox_path(ctx)
        try:
            text, newline = files.read_doc(path)
        except (OSError, UnicodeDecodeError):
            raise IdeaError(LINKED) from None
        stored = _stored_links(ctx)
        if stored is None:
            raise IdeaError(BROKEN_LINKS)
        line = next((l for l in parse_inbox(text) if idea_key(l) == key), None)
        if line is None or stored.get(line):
            raise IdeaError(LINKED)
        changed = change_idea(text, line, new, app, apps)
        if not " ".join(new.split()):
            if changed != text:
                files.write_doc(path, changed, newline)
            _drop_wishes(ctx, key)
            return None
        result = _idea_line(new, app, apps)
        new_key = idea_key(result)
        moved: list[Callable[[], bool]] = []                 # how to undo each move, if a later step fails
        try:
            if new_key != key:
                if attachments.move_idea_folder(ctx, key, new_key):
                    moved.append(lambda: attachments.move_idea_folder(ctx, new_key, key))
                if timeline.move_idea(ctx, key, new_key):
                    moved.append(lambda: timeline.move_idea(ctx, new_key, key))
            if changed != text:
                files.write_doc(path, changed, newline)
        except BaseException:
            for undo in reversed(moved):
                with contextlib.suppress(Exception):
                    undo()
            raise
        if new_key != key:
            _drop_wishes(ctx, key)
        return result


def _drop_wishes(ctx: Context, key: str) -> None:
    """The guesses and answers kept for the idea `key` were about other words than it has now: `ideas\\wishes\\<key>.json`
    and `<key>\\` go (step 109). What can't be removed is left and logged: the edit itself is made."""
    try:
        with ctx.lock(f"wishes-{key}"):
            files.unlink(files.safe(ctx.data, f"ideas/wishes/{key}.json"))
            folder = files.safe(ctx.data, f"ideas/wishes/{key}")
            if folder.is_dir():
                shutil.rmtree(folder)
    except (OSError, ValueError, files.Locked) as err:
        ctx.log.warning("an edited idea's wishes were not removed (%s: %s)", type(err).__name__, err)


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


def taken_stems(ctx: Context) -> set[str]:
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


# ---- proposals (step 05) -------------------------------------------------------------------------
# A proposal is a Markdown file the user edits too: read with files.read_doc, written with
# files.write_doc, so CRLF and a BOM stay. The text functions are v1's (tasks.py, webui.py,
# audits.parse_units, idle_runner), copied, with the BOM fix: "\ufeff# Title" is still the title.

SETUP_KIND = "audit setup"
USER_STATUSES = {"APPROVED", "REJECTED", "REVISE"}       # statuses only the user sets
ACTIONS = {"APPROVED": "approved", "REJECTED": "rejected", "REVISE": "asked for changes",
           "PROPOSED": "moved back to waiting"}
FIELD_RE = re.compile(r"^[A-Z][A-Za-z ]{0,30}:(\s|$)")
TITLE_RE = re.compile(r"^\ufeff?# (.+)$", re.MULTILINE)
LEARNED_HEADER = ("# What idle runs learned from your decisions\n\n"
                  "Idle runs append dated lines here when you approve, reject or ask to revise a proposal.\n"
                  "Proposals read this file. You can edit or delete anything.\n\n")


@dataclass(frozen=True)
class Proposal:
    name: str            # "x.md"
    stem: str            # "x"
    app: str | None      # the app whose proposals\ holds it; None in ideas\proposals\
    title: str
    status: str          # first word of Status, upper case; "?" when missing
    origin: str
    inbox_line: str      # quotes stripped
    priority: int | None
    kind: str            # "" or "audit setup"
    project: str         # the Project: field (audit setups)


def _field(text: str, name: str) -> str:
    m = re.search(rf"^{name}:[ \t]*(.*)$", text, re.MULTILINE)
    return m.group(1).strip() if m else ""


def parse_proposal(name: str, text: str, app: str | None = None) -> Proposal:
    title = TITLE_RE.search(text)
    status = (_field(text, "Status").split() or ["?"])[0].upper()
    priority = re.match(r"\d+", _field(text, "Priority"))
    stem = name[:-3] if name.lower().endswith(".md") else name
    return Proposal(name, stem, app, title.group(1).strip() if title else name, status,
                    _field(text, "Origin"), _field(text, "Inbox line").strip('"'),
                    int(priority.group()) if priority else None, _field(text, "Kind").lower(),
                    _field(text, "Project"))


def audit_units(text: str) -> list[str]:
    """Scopes from the "## Audit units" section: bullets that start with a `backticked/path`."""
    m = re.search(r"^## Audit units\s*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    return re.findall(r"^\s*- `([^`]+)`", m.group(1), re.MULTILINE) if m else []


def split_head(text: str) -> tuple[str, dict[str, str], str]:
    """(title, fields, body): the "# title" line, the "Name: value" lines under it, and the rest
    from the first "## " heading on."""
    text = text.replace("\r\n", "\n").removeprefix(BOM)
    m = re.search(r"^## ", text, re.MULTILINE)
    head, body = (text[:m.start()], text[m.start():]) if m else (text, "")
    title, fields = "", {}
    for line in head.splitlines():
        if line.startswith("# ") and not title:
            title = line[2:].strip()
        elif FIELD_RE.match(line):
            key, _, value = line.partition(":")
            fields[key.strip()] = value.strip()
    return title, fields, body


def set_field(text: str, name: str, value: str) -> str:
    """Set the first "Name: value" line, or add one under the title (after a BOM, never before it)."""
    if "\n" in value or "\r" in value:
        raise IdeaError("A field holds one line.")
    bom, text = _split_bom(text)                      # a field on the first line is still found, and the BOM stays first
    line = f"{name}: {value}".rstrip()
    m = re.search(rf"^{re.escape(name)}:([^\r\n]*)", text, re.MULTILINE)
    if m:
        if m.group(1).strip() == value.strip():
            return bom + text
        return bom + text[:m.start()] + line + text[m.end():]
    title = re.search(r"^# [^\r\n]*(\r?\n)?", text, re.MULTILINE)
    if title is None:
        return bom + line + "\n" + text
    nl = title.group(1) or "\n"
    return bom + text[:title.end()] + ("" if title.group(1) else nl) + line + nl + text[title.end():]


def note_block(note: str, day: str, verb: str) -> str:
    """A dated list item; later lines are indented so they stay part of it."""
    lines = [line.strip() for line in note.strip().splitlines() if line.strip()]
    return "\n".join([f"- {day}, {verb}: {lines[0]}"] + [f"  {line}" for line in lines[1:]])


def decide(text: str, action: str, note: str, day: str) -> str:
    """Set Status and add the user's note under "Your notes" (v1's decide_proposal, no priority)."""
    if action not in ACTIONS:
        raise IdeaError("Unknown decision.")
    note = note.strip()
    if len(note) > MAX_TEXT:
        raise IdeaError(f"The note is too long (over {MAX_TEXT} characters).")
    if action == "REVISE" and not note:
        raise IdeaError("Write what should change: the revision works from your note.")
    text = set_field(text, "Status", action)
    if note:
        text = append_to_section(text, "Your notes", note_block(note, day, ACTIONS[action]))
    return text


def set_priority(text: str, priority: int | None) -> str:
    """Priority 1 (built first) to 99; None removes the line (and leaves the text alone if absent)."""
    if priority is None:
        return re.sub(r"^Priority:[^\r\n]*(\r?\n|$)", "", text, count=1, flags=re.MULTILINE)
    if isinstance(priority, bool) or not isinstance(priority, int) or not 1 <= priority <= 99:
        raise IdeaError("Priority is a whole number from 1 (built first) to 99.")
    return set_field(text, "Priority", str(priority))


# ---- finding and editing the files ---------------------------------------------------------------

def _segment(name: str, what: str) -> str:
    """`name` as one safe path segment, or IdeaError."""
    if not isinstance(name, str) or not name or "/" in name or "\\" in name or name in (".", ".."):
        raise IdeaError(f"Not a valid {what}.")
    return name


def _proposals_dir(ctx: Context, app: str | None) -> Path:
    if app is None:
        return ctx.ideas / "proposals"
    try:
        return files.safe(ctx.projects_dir, _segment(app, "app name")) / "proposals"
    except files.UnsafePath as err:
        raise IdeaError("Not a valid app name.") from err


def proposal_path(ctx: Context, stem: str, app: str | None = None) -> Path:
    """<proposals folder>\\<stem>.md; stem and app must each be one safe path segment."""
    folder = _proposals_dir(ctx, app)
    try:
        return files.safe(folder, _segment(stem, "proposal name") + ".md")
    except files.UnsafePath as err:
        raise IdeaError("Not a valid proposal name.") from err


def _read_folder(folder: Path, app: str | None) -> list[Proposal]:
    found = []
    try:
        names = sorted(p.name for p in folder.iterdir()
                       if p.is_file() and p.suffix.lower() == ".md" and not p.name.startswith("_"))
    except OSError:
        return []
    for name in names:
        text = files.read_text(folder / name)
        if text is not None:
            found.append(parse_proposal(name, text, app))
    return found


def load_proposals(ctx: Context) -> list[Proposal]:
    """ideas\\proposals\\*.md, then each app's proposals\\ (apps in name order); "_*" files skipped."""
    found = _read_folder(ctx.ideas / "proposals", None)
    try:
        apps = sorted(p.name for p in ctx.projects_dir.iterdir() if p.is_dir())
    except OSError:
        apps = []
    for app in apps:
        found += _read_folder(ctx.projects_dir / app / "proposals", app)
    return found


def find_proposal(ctx: Context, stem: str) -> Proposal | None:
    return next((p for p in load_proposals(ctx) if p.stem == stem), None)


def edit_proposal(ctx: Context, stem: str, change: Callable[[str], str]) -> None:
    """Read the proposal, apply `change` to its text (line ends as \\n) and write it back in the
    file's own style, under the proposal's lock. Nothing is written when the text is unchanged."""
    found = find_proposal(ctx, stem)
    if found is None:
        raise IdeaError("That proposal isn't there any more.")
    path = proposal_path(ctx, stem, found.app)
    try:
        lock = ctx.lock(f"proposal-{stem}")
    except ValueError:
        raise IdeaError("That proposal's name can't be edited here.") from None
    with lock:
        try:
            text, newline = files.read_doc(path)
        except (OSError, UnicodeDecodeError):
            raise IdeaError("That proposal isn't there any more.") from None
        changed = change(text)
        if changed != text:
            files.write_doc(path, changed, newline)


# ---- the user's decisions (state\proposals.json, state\decisions.json, learned.md) ----------------

def is_test(p: Proposal) -> bool:
    """Throwaway test items (Origin: test ...) are never recorded as the user's decisions."""
    return p.origin.lower().startswith("test")


def teaches_nothing(p: Proposal) -> bool:
    """Decisions that say nothing about which ideas the user likes: test items and audit setups."""
    return is_test(p) or p.kind == SETUP_KIND


def detect_decisions(proposals: Iterable[Proposal], seen: dict[str, Any],
                     now: float) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Compare statuses with the last scan. Returns the new 'seen' map and new decision records: a change to one of
    `USER_STATUSES`, and one from APPROVED or REJECTED back to PROPOSED (the user took it back)."""
    new_seen, decisions = {}, []
    for p in proposals:
        old = seen.get(p.name, {})
        entry = {"status": p.status, "since": old.get("since", now)}
        if old.get("status") != p.status:
            entry["since"] = now
            back = p.status == "PROPOSED" and old.get("status") in ("APPROVED", "REJECTED")
            if (p.status in USER_STATUSES or back) and not teaches_nothing(p):
                decisions.append({"proposal": p.name, "title": p.title, "from": old.get("status"),
                                  "to": p.status, "at": now, "learned": False})
        new_seen[p.name] = entry
    return new_seen, decisions


# Only the main pass writes these, under the pass lock (step 11), so they take no ctx.lock.

def load_seen(ctx: Context) -> dict[str, Any]:
    value = files.read_json(ctx.state / "proposals.json", {})
    return value if isinstance(value, dict) else {}


def _keep_unreadable(ctx: Context, path: Path, kind: type) -> None:
    """A record that is there and can't be read as a `kind` is set aside before a new one is written over its name."""
    if not path.exists():
        return
    try:
        raw = path.read_bytes().decode("utf-8")
        value = json.loads(raw) if raw.strip() else kind()
    except (OSError, ValueError):
        value = None
    if not isinstance(value, kind):
        target = files.set_aside(path, ctx.clock)
        ctx.log.warning("%s could not be read; kept as %s and started anew", path.name, target.name)


def save_seen(ctx: Context, seen: dict[str, Any]) -> None:
    _keep_unreadable(ctx, ctx.state / "proposals.json", dict)
    files.write_json(ctx.state / "proposals.json", seen)


def load_decisions(ctx: Context) -> list[dict[str, Any]]:
    value = files.read_json(ctx.state / "decisions.json", [])
    return value if isinstance(value, list) else []


def add_decisions(ctx: Context, new: list[dict[str, Any]]) -> None:
    if new:
        _keep_unreadable(ctx, ctx.state / "decisions.json", list)
        files.write_json(ctx.state / "decisions.json", load_decisions(ctx) + list(new))


def mark_learned(ctx: Context, names: Iterable[str]) -> None:
    """Set learned: true on the pending decisions of the proposals `names` (file names)."""
    names, decisions = set(names), load_decisions(ctx)
    hit = [d for d in decisions if isinstance(d, dict) and not d.get("learned") and d.get("proposal") in names]
    for d in hit:
        d["learned"] = True
    if hit:
        files.write_json(ctx.state / "decisions.json", decisions)


def learned_path(ctx: Context) -> Path:
    return ctx.ideas / "learned.md"


def ensure_learned(ctx: Context) -> None:
    """Write the header of learned.md when the file is missing. Runs append to it themselves."""
    if not learned_path(ctx).exists():
        files.write_text(learned_path(ctx), LEARNED_HEADER)
