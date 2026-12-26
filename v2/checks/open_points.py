"""What no one has answered (RECIPE 21.1). Run first in each session, and before a group is called closed.

    python v2/checks/open_points.py            # every check and brief in v2\\steps
    python v2/checks/open_points.py <file> ...

It lists every must and should without an answer, every must a fix check insists on without one, and every question for the
user without the user's words after it. A check it can't read this way is listed too, so a new form never hides a finding.

The forms it knows, which every check since G2 has:
- a finding: `### M1. ...`, `- **M1 ...`, `1. M1 ...`, `**M1 and M2:** ...`, `### NF1 [must, ...] ...` or `| **M1** | must | ...`, its weight from its
  own brackets or cell, or from the heading above it. A name that starts a line and gets no weight anywhere is listed as unreadable;
- a ruling of a fix check: `| **M4** ... | **insist** |` or `- **M4: insist.**`;
- an answer: a line that starts with the finding's name, under a heading such as "Claude's answers" or "The fixer's answer";
- a question: an entry under `## Questions for the user`; its answer stands behind it or below: "The user (2026-12-26): ..." or
  "The user's answers (2026-12-26): ..." for all of them, "The user (2026-12-26) on 1 and 3: ..." for those alone;
- a check that found nothing: a line "Nothing to change", "Nothing found" or "No findings".
What stands between ``` lines is an example, and counts for nothing.

No tokens, no internet, and nothing is written. The exit code is 1 when something is open."""

from __future__ import annotations

import re
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

STEPS = Path(__file__).resolve().parents[1] / "steps"
QUESTIONS = "Questions for the user"
OLDER = ("G2-check.md", "G3-check.md")                      # written before a check had that section (20.6)
NAME = r"(?:NF|[MSN])\d{1,2}"                              # S001 to S055 are lines of FEATURES.md
_HEADING = re.compile(r"^(#{2,6}) +(.*)$")
_NAMED = re.compile(rf"^ {{0,3}}(?:(?:#{{3,4}} |[-*+] |\d+[.)] |\| ?)\**|\*\*)({NAME})\b(.*)$")
_ALSO = re.compile(rf"^(?:, | and )({NAME})\b(.*)$")         # "S1 and S2: fixed"
_WEIGHT = re.compile(r"\[(must|should|nit)\b|^[\s*:.\u2014-]*(?:\(|\|[\s*]*)(must|should|nit)\b", re.IGNORECASE)
_CELL = re.compile(r"\|[\s*]*(accept|insist)(?:ed|s)?\b", re.IGNORECASE)               # a verdict in any column of a table
_RULING = re.compile(r"^\**\s*(?:\([^)]*\))?[\s*:|\u2014-]*(?:\((?:[^)]*)\)[\s*:|\u2014-]*)?(?:(?:must|should|nit)\b[^|]*\|[\s*]*)?"
                     r"(accept|insist)", re.IGNORECASE)
_THE_USER = re.compile(r"\bthe user(?:'s (?:own )?(?:answers?|words))?,? *\(20\d\d-\d\d-\d\d", re.IGNORECASE)
_ON = re.compile(r"^[^:]*?\bon (\d+(?:(?:, | and )\d+)*)\b")                                      # "The user (...) on 1 and 3: yes"
_ENTRY = re.compile(r"^(?:(\d+)[.)]|[-*]) +\S")
_CLEAN = re.compile(r"^\W*(?:nothing (?:to change|found)|no findings)\b", re.IGNORECASE)


@dataclass
class Point:
    """A finding, a must that is insisted on, or a question: `what` says which."""
    line: int
    name: str
    what: str
    answered: bool = False
    number: int = 0                                         # a question's, in its section


@dataclass
class Read:
    """What one file holds."""
    points: list[Point] = field(default_factory=list)
    rulings: int = 0
    clean: bool = False                                     # it says that it found nothing
    asks: bool = False                                      # it has the section for the user's questions
    odd: list[str] = field(default_factory=list)


def _names(line: str) -> tuple[list[str], str]:
    """The findings a line starts with, and the rest of the line."""
    found = _NAMED.match(line)
    if not found:
        return [], ""
    names, rest = [found[1]], found[2]
    while more := _ALSO.match(rest):
        names.append(more[1])
        rest = more[2]
    return names, rest


def _answers(heading: str) -> bool:
    low = heading.lower()
    return "answer" in low and "question" not in low and any(who in low for who in ("claude", "fixer", "conductor"))


def read(text: str) -> Read:
    """The findings, rulings, answers and questions of one check."""
    out = Read()
    answers = asking = fenced = ruled = False
    weight, level, asked = "", 0, 0
    bare: dict[str, int] = {}                               # names that start a line and have no weight there
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        if fenced:
            continue
        out.clean = out.clean or bool(_CLEAN.match(line))
        if heading := _HEADING.match(line):
            depth, words = len(heading[1]), heading[2]
            if depth == 2:
                asking = words.strip().lower() == QUESTIONS.lower()
                asked = 0
                ruled = "ruling" in words.lower()               # words on an answer, not a finding of its own
                out.asks = out.asks or asking
                answers = False
            answers = answers or _answers(words)
            if depth <= 3 and not re.match(rf"\**{NAME}\b", words):
                said = re.search(r"\b(must|should|nit)s?\b", words, re.IGNORECASE)
                if said or depth <= level:
                    weight, level = (said[1].lower() if said else ""), depth
        entry = _ENTRY.match(line) if asking and line.strip("-*. ").lower() != "none" else None
        said = _THE_USER.search(line, line.rfind("?") + 1 if entry else 0)        # before a "?" it is a part of the question
        if said and not (entry and "?" in line):
            on = _ON.match(line[said.end():])
            which = [int(n) for n in re.findall(r"\d+", on[1])] if on else []
            for point in out.points:
                point.answered = point.answered or (point.what == "question" and (not which or point.number in which))
        if asking:
            if entry and not (said and "?" not in line):
                asked = int(entry[1]) if entry[1] else asked + 1
                out.points.append(Point(number, " ".join(line.split())[:70], "question", bool(said), asked))
            continue
        names, rest = _names(line)
        if not names:
            continue
        row = line.lstrip().startswith("|")
        if ruling := _RULING.match(rest) or (_CELL.search(rest) if row else None):
            out.rulings += 1
            if ruling[1].lower() == "insist":
                out.points += [Point(number, name, "must, insisted on") for name in names]
        elif answers:
            for point in out.points:
                point.answered = point.answered or point.name in names
        else:
            own = _WEIGHT.search(rest)
            what = (own[1] or own[2]).lower() if own else "" if row else weight
            for name in names:
                if what:
                    out.points.append(Point(number, name, what))
                elif not ruled:
                    bare.setdefault(name, number)
    known = {point.name for point in out.points}
    out.odd += [f"line {number}: {name} has no weight" for name, number in bare.items() if name not in known]
    return out


def open_in(name: str, text: str) -> list[str]:
    """What is open in one file, a line each. Of a brief only the questions count: its check fixes what it finds (7.1)."""
    found = read(text)
    brief = name.endswith("-brief.md")
    out = [f"{name}:{p.line}: {'a question for the user' if p.what == 'question' else p.name + ' (' + p.what + ')'}"
           f" has no answer{': ' + p.name if p.what == 'question' else ''}"
           for p in found.points if not p.answered and p.what != "nit" and (p.what == "question" or not brief)]
    if brief:
        return out
    out += [f"{name}: can't be read this way: {odd}" for odd in found.odd]
    if not found.points and not found.rulings and not found.clean:
        out.append(f"{name}: can't be read this way: no finding and no ruling was found in it")
    if not found.asks and name not in OLDER:
        out.append(f"{name}: has no section \"{QUESTIONS}\" (RECIPE 20.6)")
    return out


def checks(folder: Path) -> list[Path]:
    """The checks and briefs of a folder, not the prompts they were asked with."""
    return sorted(p for p in folder.glob("*.md") if re.search(r"-check(-\w+)?\.md$|-brief\.md$", p.name)
                  and not p.name.endswith("-prompts.md"))


def look(paths: Iterable[Path]) -> list[str]:
    out = []
    for path in paths:
        try:
            out += open_in(path.name, path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError) as err:
            out.append(f"{path.name}: can't be read ({type(err).__name__})")
    return out


def main(argv: Sequence[str]) -> int:
    paths = [Path(a) for a in argv] or checks(STEPS)
    found = look(paths)
    print("\n".join(found) if found else f"Nothing is open in {len(paths)} files.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")                # type: ignore[union-attr]  # the console may not be UTF-8
    sys.exit(main(sys.argv[1:]))
