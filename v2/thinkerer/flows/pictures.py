"""The names of the drawings an idea's cover can show (I005), for the prompts' {{pictures}} and a "Picture:" line. v1's
`drawings.PICTURES`, `pictures_text` and `picked`, names and words unchanged; the drawings themselves are the pages'."""
from __future__ import annotations

import re
from collections.abc import Mapping

PICTURES: Mapping[str, str] = {
    "film": "a film strip: films, video, TV", "piano": "piano keys: the piano, keyboards",
    "note": "musical notes: music, audio, singing", "cube": "a 3D box: CAD, 3D models, printing",
    "truss": "a loaded truss: structures, frames, FEA", "text": "lines of text: writing, grammar, language",
    "summit": "a mountain: training, endurance, health", "wave": "a fading wave: signals, vibration, sensors",
    "mesh": "a mesh: geometry, meshing", "book": "a book and a magnifier: research, papers, study",
    "ibeam": "an I-beam: steel, structural members", "chart": "a line chart: data, dashboards, statistics",
    "bar": "a pull-up bar: gym, exercise", "shield": "a shield: privacy, security, filtering",
    "curves": "two curves: simulation, models over time", "building": "a building: buildings, monitoring",
    "council": "two speech bubbles: conversation, advice, reviews", "power": "a power switch: control, stopping things",
    "clip": "a paper clip: files, attachments", "gear": "a gear: tools, automation, settings",
    "globe": "a globe: the web, travel, languages", "calendar": "a calendar: plans, schedules, habits",
    "coin": "a stack of coins: money, budgets", "camera": "a camera: photos, images",
    "leaf": "a leaf: plants, food, nature", "game": "a game controller: games, puzzles",
    "pin": "a map pin: places, maps, routes", "robot": "a robot: AI, agents, assistants",
    "folder": "a folder of code: code in general, when nothing else fits",
}


def text() -> str:
    """The drawings a run may pick from, one per line."""
    return "\n".join(f"- {name}: {what}" for name, what in PICTURES.items())


def picked(value: str) -> str:
    """The drawing a "Picture:" line names, if it's one of PICTURES; "" otherwise."""
    value = re.sub(r"[`*_.\s]", "", str(value or "")).lower()
    return value if value in PICTURES else ""
