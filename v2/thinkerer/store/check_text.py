"""Reading a check that another model wrote (`steps\\NN-MM-check.md`; SPEC 5.5): its findings, the answers to them, what
the fix check rules and the planner settles. Pure: text in, no file is read."""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace

from .work import BOM

NAME = r"(?:NF|[MSN])\d{1,2}"

_NAMED = re.compile(rf"^ {{0,3}}(?:(?:#{{3,4}} |[-*+] |\d+[.)] |\| ?)\**|\*\*)({NAME})\b(.*)$")
_ALSO = re.compile(rf"^(?:, | and )({NAME})\b(.*)$")
_TAG = re.compile(r"^[\s*.]*(?:\(([^()]*)\)|\[([^\[\]]*)\])")
_WEIGHT = re.compile(r"\b(must|should|nit)\b")
_VERDICT = re.compile(r"^[\s*:.\u2014|-]*(?:\([^)]*\)[\s*:.\u2014-]*)?(fixed|applied|not a problem)\b(.*)$", re.I | re.S)
_RULING = re.compile(r"^[\s*:.\u2014|-]*(?:\([^)]*\)[\s*:.\u2014|-]*)*(accept|insist)", re.I)
_CELL = re.compile(r"\|[\s*]*(accept|insist)(?:ed|s)?\b", re.I)
_SETTLED = re.compile(r"^[\s*:.\u2014|-]*(stays|to change)\b", re.I)
_CLEAN = re.compile(r"^\W*(?:nothing (?:to change|found)|no findings)\b", re.I)
_WHERE = re.compile(r"^[\s*:\u2014\u2013-]*`?([^\s`:]*[\\/.][^\s`]*?:\d+(?:[-\u2013,]\d+)*)`?[`*\s:]*(.*)$", re.S)

Section = tuple[str, list[str]]                      # (the "## " heading, casefolded; its lines)
Block = tuple[list[str], str, str, list[str]]        # (the names a line starts with, the rest, the line, the lines below)


@dataclass(frozen=True)
class Finding:
    id: str
    weight: str                                      # "must", "should" or "nit"
    safety: bool
    where: str
    text: str


@dataclass(frozen=True)
class Answer:
    id: str
    how: str                                         # "fixed" or "not_a_problem"
    text: str


def sections_of(text: str) -> list[Section]:
    """The "## " sections outside fenced blocks, the lines before the first under ""."""
    out: list[Section] = [("", [])]
    fenced = False
    for line in text.removeprefix(BOM).replace("\r\n", "\n").split("\n"):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif fenced:
            continue
        elif line.startswith("## "):
            out.append((line[3:].strip().casefold().replace("\u2019", "'"), []))
        else:
            out[-1][1].append(line)
    return out


def kind_of(head: str) -> str:
    if "answer" in head and "question" not in head:
        return "answers"
    for start, kind in (("fix check", "fix"), ("settled", "settled"), ("what i didn't read", "unread"),
                        ("questions for the user", "questions")):
        if head.startswith(start):
            return kind
    return ""


def since(sections: list[Section], kind: str, last: bool = False) -> list[Section]:
    """The sections from the first (or last) of this kind on; none without one."""
    found = [n for n, (head, _lines) in enumerate(sections) if kind_of(head) == kind]
    return sections[found[-1 if last else 0]:] if found else []


def _named(line: str) -> tuple[list[str], str]:
    found = _NAMED.match(line)
    if not found:
        return [], ""
    names, rest = [found[1]], found[2]
    while more := _ALSO.match(rest):
        names.append(more[1])
        rest = more[2]
    return names, rest


def _blocks(lines: Sequence[str], keep: Callable[[str, str], bool] = lambda line, rest: True) -> list[Block]:
    """Each line that starts with a finding's name and is kept, with the lines up to the next or to a heading."""
    out: list[Block] = []
    open_: list[str] | None = None
    for line in lines:
        names, rest = _named(line)
        if names and keep(line, rest):
            open_ = []
            out.append((names, rest, line, open_))
        elif line.startswith("#"):
            open_ = None
        elif open_ is not None:
            open_.append(line)
    return out


def _tags(rest: str) -> tuple[str, str]:
    """(the words in the brackets right after a name, what follows them)."""
    words: list[str] = []
    while found := _TAG.match(rest):
        words.append(found[1] or found[2] or "")
        rest = rest[found.end():]
    return " ".join(words).casefold(), rest


def answer_line(rest: str) -> re.Match[str] | None:
    """The verdict of a line that answers; a title whose brackets give a weight is a finding."""
    return None if _WEIGHT.search(_tags(rest)[0]) else _VERDICT.match(rest)


def _findings(blocks: Iterable[Block]) -> list[Finding]:
    out = []
    for names, rest, _line, below in blocks:
        words, after = _tags(rest)
        said = _WEIGHT.search(words)
        where = _WHERE.match(after)
        head = where[2] if where else after.lstrip(" \t:.*\u2014\u2013-")
        body = "\n".join([head.strip(), *below]).strip()
        for name in names:
            weight = said[1] if said else {"S": "should", "N": "nit"}.get(name[0], "must")
            if name.startswith("NF") and not said:
                weight = "must"
            out.append(Finding(name, weight, "safety" in words, where[1] if where else "", body))
    return out


def findings(text: str) -> list[Finding] | None:
    """The findings of a check, a second one with the same id as "M1b"; None for a file that can't be read as a check:
    it has neither a "Nothing found" line nor findings with one of the sections every check ends with."""
    sections = sections_of(text)
    mine = [(head, lines) for head, lines in sections if kind_of(head) not in ("answers", "fix", "settled")]
    blocks: list[Block] = []
    for head, lines in mine:
        heads_only = kind_of(head) in ("unread", "questions")
        blocks += _blocks(lines, lambda line, rest: not answer_line(rest) and (line.startswith("#") or not heads_only))
    if any(line.startswith("#") for _n, _r, line, _b in blocks):    # a bullet below a heading is part of its case
        blocks = [b for b in blocks if b[2].startswith("#")]
    out: list[Finding] = []
    seen: set[str] = set()
    for found in _findings(blocks):
        name = found.id
        while name in seen:
            name += "b"
        seen.add(name)
        out.append(replace(found, id=name))
    clean = any(_CLEAN.match(line) for _head, lines in mine for line in lines)
    ends = any(kind_of(head) in ("unread", "questions") for head, _lines in sections)
    return out if clean or (out and ends) else None


def answers_in(sections: Sequence[Section]) -> list[Answer]:
    out = []
    for _head, lines in sections:
        for names, rest, _line, below in _blocks(lines):
            found = answer_line(rest)
            if found:
                how = "not_a_problem" if found[1].casefold() == "not a problem" else "fixed"
                out += [Answer(name, how, "\n".join([rest, *below]).strip()) for name in names]
    return out


def answers(text: str) -> list[Answer]:
    return answers_in(sections_of(text))


def rulings(sections: Sequence[Section]) -> list[tuple[Block, str]]:
    """Each line of the fix check that accepts or insists."""
    out = []
    for head, lines in sections:
        if kind_of(head) != "fix":
            continue
        for block in _blocks(lines):
            found = _RULING.match(block[1]) or (_CELL.search(block[1]) if block[2].lstrip().startswith("|") else None)
            if found:
                out.append((block, found[1].casefold()))
    return out


def insisted(text: str) -> list[Finding]:
    """What the fix check still asks for: the findings it insists on, and what it found in the fix itself (no nit)."""
    original = {f.id: f for f in findings(text) or []}
    sections = sections_of(text)
    ruled = {block[2]: word for block, word in rulings(sections)}
    out: list[Finding] = []
    for head, lines in sections:
        if kind_of(head) != "fix":
            continue
        for names, rest, line, below in _blocks(lines):
            if line in ruled:
                if ruled[line] != "insist":
                    continue
                said = _findings([(names, rest, line, below)])
                for name, new in zip(names, said):
                    old = original.get(name)
                    out.append(Finding(name, old.weight if old else new.weight, new.safety or bool(old and old.safety),
                                       old.where if old else "", "\n".join([rest, *below]).strip(" |*:\n")))
            elif not answer_line(rest):
                out += [f for f in _findings([(names, rest, line, below)]) if f.id not in original and f.weight != "nit"]
    return out


def settled(sections: Sequence[Section]) -> dict[str, tuple[bool, str]]:
    """{id: (whether the planner says to change it, its line)} of the planner's decisions."""
    out = {}
    for head, lines in sections:
        if kind_of(head) != "settled":
            continue
        for names, rest, _line, below in _blocks(lines):
            if found := _SETTLED.match(rest):
                said = " ".join([rest, *below]).strip(" :*-\u2014")
                for name in names:
                    out[name] = (found[1].casefold() == "to change", said)
    return out


def unread(text: str) -> str:
    """What the last "What I didn't read" names, "" for nothing."""
    found = [lines for head, lines in sections_of(text) if kind_of(head) == "unread"]
    said = []
    for line in found[-1] if found else []:
        if line.startswith("#"):
            break
        line = line.strip().lstrip("-*+ ")
        if line and not re.match(r"(?:nothing|none|n/a)\b", line, re.I):
            said.append(line)
    return " ".join(said)[:500]
