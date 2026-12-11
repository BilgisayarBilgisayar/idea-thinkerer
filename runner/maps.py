"""The map of a project: its parts, what's inside what, and how they connect (SPEC.md 5.8, the
user's design of 2026-12-11).

MAP.md is plain text, so runs write and read it cheaply and the runner can compare two versions:

    # Map: Watch Companion

    ## Parts
    - library: Library and Stremio | your films and series, kept in step with Stremio
      code: app/library/, app/stremio/
    - downloads: Downloads | gets each file to this PC, by your rules
      code: app/downloads/
      - net-rules: Network rules | Wi-Fi only, quiet hours
        code: app/downloads/policy.py
        note: the user's own rules decide this, never a default

    ## Connections
    - advice -> library: reads your likes
    - net-rules -> engine: allows | the engine asks before each start
    - library <-> downloads: keep each other current

A part is "- <id>: <name> | <one line>", two spaces deeper per level inside the part that holds it.
Its "code:" line names the folders or files that build it (relative to the project's folder), which
is how a run finds its audits; "note:" holds a short note. A connection is
"- <id> -> <id>: <label>", with " | <note>" when it has one, and "<->" for both ways.

Steps name their part at the end of their line in PROGRESS.md: "(part: <id>)". A part's progress is
its own steps and those of the parts inside it, counted whenever it is shown and never stored.

Here: parse and check MAP.md (parse, problems), write it back (render), read the step tags
(part_tag, strip_tags), count progress per part, and work out which box holds a part at the level
the page shows (shown_at).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MAP = "MAP.md"
ID_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
PART_RE = re.compile(r"^(?P<indent> *)[-*] +(?P<id>[A-Za-z0-9-]+) *: *(?P<rest>.*?) *$")
FIELD_RE = re.compile(r"^(?P<indent> *)(?P<key>code|note) *: *(?P<value>.*?) *$", re.IGNORECASE)
CONN_RE = re.compile(r"^ *[-*] +(?P<a>[A-Za-z0-9-]+) *(?P<arrow><->|->) *(?P<b>[A-Za-z0-9-]+) *(?::(?P<rest>.*))?$")
TAG_RE = re.compile(r"\s*\(part:\s*([A-Za-z0-9-]+)\s*\)")
SECTION_RE = re.compile(r"^##\s+(.+?)\s*$")


@dataclass
class Part:
    id: str
    name: str
    line: str = ""
    code: list[str] = field(default_factory=list)
    note: str = ""
    parts: list["Part"] = field(default_factory=list)     # the parts inside it
    parent: str = ""                                      # the id of the part that holds it; "" at the top


@dataclass
class Connection:
    a: str
    b: str
    label: str = ""
    note: str = ""
    both: bool = False


@dataclass
class Map:
    title: str = ""
    parts: list[Part] = field(default_factory=list)       # the top parts
    connections: list[Connection] = field(default_factory=list)
    index: dict[str, Part] = field(default_factory=dict)  # every part by id

    def children(self, inside: str = "") -> list[Part]:
        """The parts directly inside `inside` ("" = the top)."""
        return self.index[inside].parts if inside else self.parts

    def path(self, pid: str) -> list[Part]:
        """The parts from the top down to pid, pid included."""
        out = []
        while pid:
            part = self.index[pid]
            out.append(part)
            pid = part.parent
        return out[::-1]

    def within(self, pid: str) -> list[str]:
        """pid and the ids of every part inside it, at any depth."""
        out, todo = [], [pid]
        while todo:
            p = todo.pop()
            out.append(p)
            todo.extend(c.id for c in self.index[p].parts)
        return out


class MapError(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def make_id(name: str) -> str:
    """An id made from a name: lower case, words joined by hyphens."""
    return "-".join(re.findall(r"[a-z0-9]+", name.lower()))[:40].strip("-") or "part"


def parse(text: str) -> Map:
    """MAP.md as a Map; MapError lists every problem found (with line numbers)."""
    m, problems = Map(), []
    section = ""
    stack: list[tuple[int, Part]] = []      # (indent, part) of the parts that may hold the next one
    last: tuple[int, Part] | None = None    # the part a "code:" or "note:" line belongs to
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.replace("\t", "    ").rstrip()
        if not line.strip():
            continue
        if line.startswith("# ") and not m.title and not section:
            m.title = re.sub(r"^#\s+(Map\s*:\s*)?", "", line).strip()
            continue
        s = SECTION_RE.match(line)
        if s:
            section = s.group(1).strip().lower()
            last = None
            continue
        if section == "parts":
            f = FIELD_RE.match(line)
            if f and last and len(f.group("indent")) > last[0]:
                key, value = f.group("key").lower(), f.group("value")
                if key == "code":
                    last[1].code = [c.strip() for c in value.split(",") if c.strip()]
                else:
                    last[1].note = value
                continue
            p = PART_RE.match(line)
            if not p:
                problems.append(f"line {n}: not a part (\"- <id>: <name> | <one line>\"): {line.strip()[:60]}")
                continue
            indent = len(p.group("indent"))
            if indent % 2:
                problems.append(f"line {n}: indent parts by two spaces per level")
                continue
            while stack and stack[-1][0] >= indent:
                stack.pop()
            if indent > (stack[-1][0] + 2 if stack else 0):
                problems.append(f"line {n}: \"{p.group('id')}\" is indented deeper than the part above it allows")
                continue
            pid = p.group("id")
            name, _, one = p.group("rest").partition("|")
            part = Part(pid, name.strip(), one.strip(), parent=stack[-1][1].id if stack else "")
            if not ID_RE.fullmatch(pid):
                problems.append(f"line {n}: the id \"{pid}\" must be lower case letters, digits and hyphens")
            elif pid in m.index:
                problems.append(f"line {n}: the id \"{pid}\" is used twice")
            if not part.name:
                problems.append(f"line {n}: \"{pid}\" has no name")
            m.index.setdefault(pid, part)
            (stack[-1][1].parts if stack else m.parts).append(part)
            stack.append((indent, part))
            last = (indent, part)
        elif section == "connections":
            c = CONN_RE.match(line)
            if not c:
                problems.append(f"line {n}: not a connection (\"- <id> -> <id>: <label>\"): {line.strip()[:60]}")
                continue
            label, _, note = (c.group("rest") or "").partition("|")
            m.connections.append(Connection(c.group("a"), c.group("b"), label.strip(), note.strip(),
                                            c.group("arrow") == "<->"))
            for end in (c.group("a"), c.group("b")):
                if end not in m.index:
                    problems.append(f"line {n}: the connection names \"{end}\", which isn't a part")
            if c.group("a") == c.group("b"):
                problems.append(f"line {n}: a part can't connect to itself")
    if not m.parts and not problems:
        problems.append("the map has no parts (a \"## Parts\" section with \"- <id>: <name> | <one line>\" lines)")
    if problems:
        raise MapError(problems)
    return m


def problems(text: str) -> list[str]:
    try:
        parse(text)
        return []
    except MapError as e:
        return e.problems


def render(m: Map) -> str:
    """MAP.md's text for a Map (parse(render(m)) gives the same map)."""
    out = [f"# Map: {m.title}" if m.title else "# Map", "", "## Parts"]

    def walk(parts: list[Part], depth: int) -> None:
        pad = "  " * depth
        for p in parts:
            out.append(f"{pad}- {p.id}: {p.name}" + (f" | {p.line}" if p.line else ""))
            if p.code:
                out.append(f"{pad}  code: {', '.join(p.code)}")
            if p.note:
                out.append(f"{pad}  note: {p.note}")
            walk(p.parts, depth + 1)

    walk(m.parts, 0)
    if m.connections:
        out += ["", "## Connections"]
        for c in m.connections:
            out.append(f"- {c.a} {'<->' if c.both else '->'} {c.b}"
                       + (f": {c.label}" if c.label or c.note else "") + (f" | {c.note}" if c.note else ""))
    return "\n".join(out) + "\n"


# ---------- steps and progress ----------

def part_tag(step_text: str) -> str:
    """The part a step line names, "(part: engine)" -> "engine"; "" if none."""
    tags = TAG_RE.findall(step_text)
    return tags[-1] if tags else ""


def strip_tags(text: str) -> str:
    """Text without its "(part: ...)" tags: what a map run may add to PROGRESS.md and nothing else."""
    return TAG_RE.sub("", text)


def tag_problems(m: Map, steps) -> list[str]:
    """Steps that name a part the map doesn't have."""
    return [f"step {s.n:02d} names the part \"{tag}\", which isn't on the map"
            for s in steps if (tag := part_tag(s.text)) and tag not in m.index]


def progress(m: Map, steps) -> dict[str, tuple[int, int]]:
    """(done, total) per part id, counting the steps of the parts inside it too; "" holds the steps
    for the project as a whole (no part, or a part the map doesn't have)."""
    own: dict[str, list] = {}
    for s in steps:
        tag = part_tag(s.text)
        own.setdefault(tag if tag in m.index else "", []).append(s)
    out = {}
    for pid in m.index:
        mine = [s for p in m.within(pid) for s in own.get(p, [])]
        out[pid] = (sum(s.done for s in mine), len(mine))
    whole = own.get("", [])
    out[""] = (sum(s.done for s in whole), len(whole))
    return out


def steps_of(m: Map, pid: str, steps) -> list:
    """The steps of pid and of the parts inside it, in plan order."""
    ids = set(m.within(pid))
    return [s for s in steps if part_tag(s.text) in ids]


def shown_at(m: Map, pid: str, inside: str = "") -> str:
    """The box that stands for pid when the page shows the parts inside `inside`: pid itself, or the
    part at that level that holds it. "" when pid is outside what's shown (or is `inside` itself)."""
    level = {p.id for p in m.children(inside)}
    while pid:
        if pid in level:
            return pid
        pid = m.index[pid].parent if pid in m.index else ""
    return ""


def code_units(code: list[str], scopes) -> list[str]:
    """The audit units (scopes, "a/b") that cover a part's code paths: a unit inside one of its paths,
    or one that holds a path."""
    out = []
    for c in code:
        c = c.replace("\\", "/").strip("/")
        c = "" if c == "." else c                   # the whole project
        for s in scopes:
            if s not in out and (s == c or s.startswith(c + "/") or c.startswith(s + "/") or not c):
                out.append(s)
    return out
