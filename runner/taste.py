"""Your taste, learned from the looks you pick (the user's request of 2026-12-16).

Every pick of a look (a project's new look on its page, or an idea's look on its Manual tab) leaves a
note in ideas\\taste.json: the app, the three looks drawn (name and description), the ones you ticked,
your note, and what you said you like or don't about each look. A small run (task "taste") reads the
notes that aren't learned yet with ideas\\about-me.md, and folds what is new into about-me's
"## Taste" section: what you like and don't, beyond design too, said in Claude's own words and
checked against what the section already says, never your words copied in. The notes are then
marked learned, and kept.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import shots
from common import read_json, write_json

QUEUE = "taste.json"                 # in ideas\, next to about-me.md
SECTION = "## Taste"
LOOK_RE = re.compile(r"^##\s+Look\s+(\d+)\s*[:.\-–—]?\s*(.*?)\s*$", re.MULTILINE)


def looks_described(folder: Path) -> dict[int, tuple[str, str]]:
    """design\\looks.md: {number: (name, description)}, from its "## Look N: name" sections."""
    note = folder / shots.LOOKS_NOTE
    text = note.read_text(encoding="utf-8", errors="replace") if note.is_file() else ""
    found = list(LOOK_RE.finditer(text))
    return {int(m.group(1)): (m.group(2), text[m.end():found[k + 1].start() if k + 1 < len(found) else len(text)].strip())
            for k, m in enumerate(found)}


def clean_opinions(opinions: dict) -> dict[str, str]:
    """{"1": "what you said about look 1", ...}, without the empty ones."""
    return {str(int(n)): " ".join(str(v).split())[:2000] for n, v in (opinions or {}).items()
            if str(v).strip() and str(n).isdigit()}


def note_pick(queue: Path, app: str, folder: Path, picks: list[int], note: str, opinions: dict) -> None:
    """Leave a note of this pick for the next taste run. folder: the design\\ the looks were drawn in."""
    looks = looks_described(folder)
    notes = read_json(queue, [])
    notes = notes if isinstance(notes, list) else []
    notes.append({"at": time.time(), "app": app, "picks": sorted(set(picks)), "note": note.strip()[:3000],
                  "opinions": clean_opinions(opinions),
                  "looks": {str(n): {"name": name, "about": about[:1500]} for n, (name, about) in sorted(looks.items())}})
    write_json(queue, notes)


def pending(queue: Path) -> list[dict]:
    notes = read_json(queue, [])
    return [n for n in notes if isinstance(n, dict) and not n.get("learned")] if isinstance(notes, list) else []


def mark_learned(queue: Path, upto: float) -> None:
    """The notes left up to `upto` (the run's start) are learned; any left during the run wait for the next."""
    notes = read_json(queue, [])
    if not isinstance(notes, list):
        return
    for n in notes:
        if isinstance(n, dict) and not n.get("learned") and float(n.get("at") or 0) <= upto:
            n["learned"] = time.time()
    write_json(queue, notes)


SECTION_RE = re.compile(r"^## Taste\b.*?(?=^## |^---\s*$|\Z)", re.MULTILINE | re.DOTALL)


def without_section(text: str) -> str:
    """about-me.md without its Taste section: what the taste run must leave as it was."""
    return re.sub(r"\n{3,}", "\n\n", SECTION_RE.sub("", text.replace("\r\n", "\n"))).strip()


def looks_note(about: Path) -> str:
    """For a run that draws three looks: what the user's picks so far say about their taste (about-me's
    Taste section), as leanings. "" while there is none."""
    text = about.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n") if about.is_file() else ""
    m = SECTION_RE.search(text)
    if not m:
        return ""
    body = re.sub(r"^## .*\n", "", m.group(0).strip(), count=1).strip()
    return ("\n**What the user's earlier picks say about their taste** (from `about-me.md`, learned from the looks "
            "they picked for other apps):\n\n" + "\n".join("> " + line for line in body.splitlines()) + "\n\n"
            "Let these lean the looks, weighed by how sure each point is: at least two of the three follow them, "
            "and one may try something else, so the user can still surprise you. The app's own subject comes "
            "first: a leaning never makes two apps look alike.\n")


def notes_text(notes: list[dict]) -> str:
    """The pending notes, for the taste run's prompt."""
    out = []
    for k, n in enumerate(notes, 1):
        picks = [int(p) for p in n.get("picks") or []]
        looks = n.get("looks") or {}
        opinions = n.get("opinions") or {}
        lines = [f"### Pick {k}: {n.get('app') or 'an app'}, on {time.strftime('%Y-%m-%d', time.localtime(n.get('at') or 0))}"]
        for num in sorted(set(looks) | set(opinions), key=lambda s: int(s) if str(s).isdigit() else 0):
            look = looks.get(num) or {}
            mark = "PICKED" if str(num).isdigit() and int(num) in picks else "not picked"
            lines.append(f"- **Look {num}: {look.get('name') or '(no name)'}** ({mark}). {look.get('about') or ''}".rstrip())
            if opinions.get(num):
                lines.append(f"  - The user said: \"{opinions[num]}\"")
        if len(picks) > 1:
            lines.append(f"- The user ticked looks {', '.join(map(str, picks))} to combine them.")
        if n.get("note"):
            lines.append(f"- The user's note with the pick: \"{n['note']}\"")
        out.append("\n".join(lines))
    return "\n\n".join(out)
