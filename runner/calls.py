"""Calls a step made on its own (SPEC.md 5.8, part 6; PRODUCT.md 10.7).

Each step report ends with `## Calls I made`: one line per choice the run made by itself that you
might want the other way, `- <what it chose> instead of <the other option>: <why>`, or `- None`.
The runner reads them for free. The page shows them in the conversation and on their part's panel,
each with "Reverse this", which sends a wish to the change run (lab.wish). The calls you asked to
reverse are kept in .map\\reversed.json, which only the page writes.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from pathlib import Path

import lab
from common import read_json, write_json

HEADING_RE = re.compile(r"^#{2,4}[ \t]*Calls I made[ \t]*:?[ \t]*$", re.IGNORECASE | re.MULTILINE)
NEXT_RE = re.compile(r"^#{1,4} ", re.MULTILINE)
BULLET_RE = re.compile(r"^\s*[-*]\s+(.*)$")
INSTEAD_RE = re.compile(r"\s+instead of\s+", re.IGNORECASE)
NONE_RE = re.compile(r"^\W*(none|no calls?|nothing)\b\W*", re.IGNORECASE)
REPORT_RE = re.compile(r"^(\d+)-report\.md$")
REVERSED = "reversed.json"
MAX_CALLS = 12                       # a report with more lists the first ones only


@dataclass
class Call:
    step: int
    n: int                           # its place in the report, from 1
    text: str                        # the line as written
    chose: str
    other: str                       # "" when the line doesn't say "instead of"
    why: str

    @property
    def key(self) -> str:
        return f"{self.step:02d}.{self.n}"


def section(report: str) -> str:
    """The text of the report's `## Calls I made` section ("" without one)."""
    m = HEADING_RE.search(report)
    if not m:
        return ""
    rest = report[m.end():]
    end = NEXT_RE.search(rest)
    return rest[:end.start()] if end else rest


def parse(report: str, step: int = 0) -> list[Call]:
    """The calls in one step report, in order. "None" and an empty section give []."""
    lines: list[str] = []
    for raw in section(report).splitlines():
        b = BULLET_RE.match(raw)
        if b:
            lines.append(b.group(1).strip())
        elif raw.strip() and lines:                  # a line that goes on from the one above
            lines[-1] += " " + raw.strip()
    out = []
    for text in lines:
        if not text or NONE_RE.fullmatch(text) or (NONE_RE.match(text) and len(text) < 40):
            continue
        parts = INSTEAD_RE.split(text, maxsplit=1)
        chose, other, why = text, "", ""
        if len(parts) == 2:
            chose, rest = parts
            other, _, why = rest.partition(": ")
        out.append(Call(step, len(out) + 1, text, chose.strip(), other.strip().rstrip("."), why.strip()))
        if len(out) >= MAX_CALLS:
            break
    return out


def of_item(item_dir: Path) -> list[Call]:
    """Every call in an item's step reports (steps\\NN-report.md), by step."""
    out: list[Call] = []
    folder = item_dir / "steps"
    reports = []
    for f in folder.glob("*-report.md") if folder.is_dir() else []:
        m = REPORT_RE.match(f.name)
        if m:
            reports.append((int(m.group(1)), f))
    for step, f in sorted(reports):
        try:
            out += parse(f.read_text(encoding="utf-8", errors="replace"), step)
        except OSError:
            continue
    return out


def reversed_calls(item_dir: Path) -> dict[str, float]:
    """The calls you asked to reverse: {key: when}."""
    data = read_json(item_dir / lab.MAP_DIR / REVERSED, {})
    return {k: float(v) for k, v in data.items() if isinstance(v, (int, float))} if isinstance(data, dict) else {}


def mark_reversed(item_dir: Path, key: str, now: float | None = None) -> None:
    data = reversed_calls(item_dir)
    data[key] = now or time.time()
    write_json(item_dir / lab.MAP_DIR / REVERSED, data)


def wish_text(c: Call) -> str:
    """Your wish when you press "Reverse this": the change run answers it like any other."""
    if c.other:
        return (f"Reverse a call step {c.step:02d} made on its own: it chose {c.chose} instead of {c.other}"
                + (f", because {c.why.rstrip('.')}" if c.why else "") + f". I'd rather have {c.other}.")
    return f"Reverse a call step {c.step:02d} made on its own: {c.text.rstrip('.')}. I'd rather have it the other way."
