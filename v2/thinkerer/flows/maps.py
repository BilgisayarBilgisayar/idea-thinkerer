"""The map of an app: its parts, what's inside what, and how they connect (v1's maps.py, ported in step 49).

MAP.md is plain text, so runs write and read it cheaply and two versions of it can be compared:

    # Map: Film Shelf

    Any text of the user's own.

    ## Parts
    - library: Library | your films and series
      code: app/library/, app/sync/
    - downloads: Downloads | gets each file to this PC, by your rules
      code: app/downloads/
      - net-rules: Network rules | Wi-Fi only, quiet hours
        code: app/downloads/policy.py
        note: the user's own rules decide this, never a default

    ## Connections
    - downloads -> library: adds each finished file
    - net-rules -> downloads: allows | asked before each start
    - library <-> downloads: keep each other current

A part is "- <id>: <name> | <one line>", two spaces deeper per level inside the part that holds it. Its "code:" line
names the folders or files that build it (relative to the app's folder), which is how a run finds its audits; "note:"
holds a short note. A connection is "- <id> -> <id>: <label>", with " | <note>" when it has one, and "<->" for both
ways. Text under the title and any other section are the user's own and are kept.

Steps name their part at the end of their line in PROGRESS.md: "(part: <id>)". A part's progress is its own steps
and those of the parts inside it, counted whenever it is shown and never stored.

Everything here works only on what it is given: it reads and writes no file.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, TypedDict

if TYPE_CHECKING:
    from ..store.work import Step

MAP = "MAP.md"
MAX_TEXT = 1_000_000          # characters; a longer map isn't read
MAX_DEPTH = 20                # levels of parts, the top one counted
ID_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
# The line patterns are matched on right-trimmed lines. v1's trimmed the end too, which took quadratic time.
PART_RE = re.compile(r"^(?P<indent> *)[-*] +(?P<id>[A-Za-z0-9-]+) *: *(?P<rest>.*)$")
FIELD_RE = re.compile(r"^(?P<indent> *)(?P<key>code|note) *: *(?P<value>.*)$", re.IGNORECASE)
CONN_RE = re.compile(r"^ *[-*] +(?P<a>[A-Za-z0-9-]+) *(?P<arrow><->|->) *(?P<b>[A-Za-z0-9-]+) *(?::(?P<rest>.*))?$")
TAG_RE = re.compile(r"(?<!\s)\s*\(part:\s*([A-Za-z0-9-]+)\s*\)")
SECTION_RE = re.compile(r"^##\s+(.+)$")
FIELDS = ("name", "line", "code", "note", "parent")


class Change(TypedDict):
    text: str                 # what changed, in words
    parts: list[str]          # the ids it concerns


@dataclass
class Part:
    id: str
    name: str
    line: str = ""
    code: list[str] = field(default_factory=list)
    note: str = ""
    parts: list[Part] = field(default_factory=list)       # the parts inside it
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
    intro: str = ""                                       # the text between the title and the first section
    other: str = ""                                       # every other section, with its heading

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
    """An id made from a name: lower case, letters without their marks, words joined by hyphens."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.category(c).startswith("M"))
    words = re.findall(r"[a-z0-9]+", plain.lower().replace("ı", "i"))
    return "-".join(words)[:40].strip("-") or "part"


def _lines(text: str) -> list[str]:
    return re.split(r"\r\n|\r|\n", text)


def _block(lines: list[str]) -> str:
    """The lines as one text, without the blank ones at either end."""
    used = [k for k, line in enumerate(lines) if line.strip()]
    return "\n".join(lines[used[0]:used[-1] + 1]) if used else ""


def parse(text: str) -> Map:
    """MAP.md as a Map; MapError lists every problem found (with line numbers)."""
    text = text.removeprefix("\ufeff")
    if len(text) > MAX_TEXT:
        raise MapError([f"the map is longer than {MAX_TEXT:,} characters"])
    m = Map()
    problems: list[str] = []
    intro: list[str] = []
    other: list[str] = []
    section, saw_title, too_deep = "", False, False
    stack: list[tuple[int, Part]] = []      # (indent, part) of the parts that may hold the next one
    last: tuple[int, Part] | None = None    # the part a "code:" or "note:" line belongs to
    for n, raw in enumerate(_lines(text), 1):
        line = raw.replace("\t", "    ").rstrip()
        if line.startswith("# ") and not saw_title and not section:
            m.title = re.sub(r"^#\s+(Map\s*(:\s*|$))?", "", line).strip()
            saw_title = True
            continue
        s = SECTION_RE.match(line)
        if s:
            section = s.group(1).strip().lower()
            last = None
        if section not in ("parts", "connections"):
            (other if section else intro).append(raw)
            continue
        if s or not line:
            continue
        if section == "parts":
            f = FIELD_RE.match(line)
            if f and last and len(f.group("indent")) > last[0]:
                key, value = f.group("key").lower(), f.group("value")
                if key == "code":
                    last[1].code += [c.strip() for c in value.split(",") if c.strip()]
                else:                                   # a second line adds to the first: no text is dropped
                    last[1].note = " ".join(x for x in (last[1].note, value) if x)
                continue
            p = PART_RE.match(line)
            if not p:
                problems.append(f"line {n}: not a part (\"- <id>: <name> | <one line>\"): {line.strip()[:60]}")
                continue
            indent, pid = len(p.group("indent")), p.group("id")
            if indent % 2:
                problems.append(f"line {n}: indent parts by two spaces per level")
                continue
            while stack and stack[-1][0] >= indent:
                stack.pop()
            if indent > (stack[-1][0] + 2 if stack else 0):
                problems.append(f"line {n}: \"{pid[:60]}\" is indented deeper than the part above it allows")
                continue
            if len(stack) >= MAX_DEPTH and not too_deep:
                problems.append(f"line {n}: the parts go deeper than {MAX_DEPTH} levels")
                too_deep = True
            name, _, one = p.group("rest").partition("|")
            part = Part(pid, name.strip(), one.strip(), parent=stack[-1][1].id if stack else "")
            if not ID_RE.fullmatch(pid):
                problems.append(f"line {n}: the id \"{pid[:60]}\" must be lower case letters, digits and hyphens")
            elif pid in m.index:
                problems.append(f"line {n}: the id \"{pid[:60]}\" is used twice")
            if not part.name:
                problems.append(f"line {n}: \"{pid[:60]}\" has no name")
            m.index.setdefault(pid, part)
            (stack[-1][1].parts if stack else m.parts).append(part)
            stack.append((indent, part))
            last = (indent, part)
        else:
            c = CONN_RE.match(line)
            if not c:
                problems.append(f"line {n}: not a connection (\"- <id> -> <id>: <label>\"): {line.strip()[:60]}")
                continue
            label, _, note = (c.group("rest") or "").partition("|")
            m.connections.append(Connection(c.group("a"), c.group("b"), label.strip(), note.strip(),
                                            c.group("arrow") == "<->"))
            for end in (c.group("a"), c.group("b")):
                if end not in m.index:
                    problems.append(f"line {n}: the connection names \"{end[:60]}\", which isn't a part")
            if c.group("a") == c.group("b"):
                problems.append(f"line {n}: a part can't connect to itself")
    if not m.parts and not problems:
        problems.append("the map has no parts (a \"## Parts\" section with \"- <id>: <name> | <one line>\" lines)")
    if problems:
        raise MapError(problems)
    m.intro, m.other = _block(intro), _block(other)
    return m


def problems(text: str) -> list[str]:
    try:
        parse(text)
        return []
    except MapError as e:
        return e.problems


def render(m: Map) -> str:
    """MAP.md's text for a Map (parse(render(m)) gives the same map)."""
    out = [f"# Map: {m.title}" if m.title else "# Map"]
    if m.intro:
        out += ["", m.intro]
    out += ["", "## Parts"]

    def down(parts: list[Part], depth: int) -> None:
        pad = "  " * depth
        for p in parts:
            out.append(f"{pad}- {p.id}: {p.name}" + (f" | {p.line}" if p.line else ""))
            if p.code:
                out.append(f"{pad}  code: {', '.join(p.code)}")
            if p.note:
                out.append(f"{pad}  note: {p.note}")
            down(p.parts, depth + 1)

    down(m.parts, 0)
    if m.connections:
        out += ["", "## Connections"]
        for c in m.connections:
            out.append(f"- {c.a} {'<->' if c.both else '->'} {c.b}"
                       + (f": {c.label}" if c.label or c.note else "") + (f" | {c.note}" if c.note else ""))
    if m.other:
        out += ["", m.other]
    return "\n".join(out) + "\n"


# ---------- changing the map ----------

def clean(text: str, width: int = 200) -> str:
    """One line of a map, as typed: no line breaks, control or half characters, no "|" (it separates the fields),
    trimmed."""
    plain = "".join(" " if unicodedata.category(c) in ("Cc", "Cs") else c for c in str(text).replace("|", "/"))
    return " ".join(plain.split())[:width].rstrip()


def unique_id(m: Map, name: str) -> str:
    base = make_id(name)
    pid, n = base, 2
    while pid in m.index:
        pid, n = f"{base}-{n}", n + 1
    return pid


def _part(m: Map, pid: str) -> Part:
    if pid not in m.index:
        raise MapError([f"there is no part \"{pid}\""])
    return m.index[pid]


def _connection(m: Map, k: int) -> Connection:
    if not 0 <= k < len(m.connections):
        raise MapError(["there is no such connection"])
    return m.connections[k]


def _check_depth(levels: int) -> None:
    if levels > MAX_DEPTH:
        raise MapError([f"the parts can't go deeper than {MAX_DEPTH} levels"])


def add_part(m: Map, name: str, line: str = "", inside: str = "", note: str = "") -> str:
    """A new part, last among the parts of `inside` ("" = the top). Returns its id."""
    name = clean(name, 80)
    if not name:
        raise MapError(["a part needs a name"])
    if inside and inside not in m.index:
        raise MapError([f"there is no part \"{inside}\" to put it in"])
    _check_depth(len(m.path(inside)) + 1)
    part = Part(unique_id(m, name), name, clean(line), note=clean(note, 400), parent=inside)
    m.children(inside).append(part)
    m.index[part.id] = part
    return part.id


def edit_part(m: Map, pid: str, name: str, line: str, note: str) -> None:
    part = _part(m, pid)
    name = clean(name, 80)
    if not name:
        raise MapError(["a part needs a name"])
    part.name, part.line, part.note = name, clean(line), clean(note, 400)


def move_part(m: Map, pid: str, inside: str) -> None:
    """Put pid inside another part ("" = the top), with everything inside it."""
    part = _part(m, pid)
    if inside:
        _part(m, inside)
    if inside in m.within(pid):
        raise MapError([f"\"{part.name}\" can't go inside itself or a part inside it"])
    if inside == part.parent:
        return
    below = max(len(m.path(x)) for x in m.within(pid)) - len(m.path(pid))
    _check_depth(len(m.path(inside)) + 1 + below)
    m.children(part.parent).remove(part)
    part.parent = inside
    m.children(inside).append(part)


def remove_part(m: Map, pid: str) -> list[str]:
    """Remove pid, the parts inside it and their connections. Returns the ids removed."""
    part = _part(m, pid)
    if not part.parent and len(m.parts) == 1:
        raise MapError(["a map needs at least one part"])
    gone = m.within(pid)
    m.children(part.parent).remove(part)
    for g in gone:
        del m.index[g]
    m.connections = [c for c in m.connections if c.a not in gone and c.b not in gone]
    return gone


def connect(m: Map, a: str, b: str, label: str = "", note: str = "", both: bool = False) -> None:
    for end in (a, b):
        _part(m, end)
    if a == b:
        raise MapError(["a part can't connect to itself"])
    m.connections.append(Connection(a, b, clean(label, 80), clean(note, 400), both))


def edit_connection(m: Map, k: int, label: str, note: str, both: bool) -> None:
    c = _connection(m, k)
    c.label, c.note, c.both = clean(label, 80), clean(note, 400), both


def disconnect(m: Map, k: int) -> None:
    _connection(m, k)
    del m.connections[k]


# ---------- comparing two maps ----------

Key = tuple[str, str, str, int]                 # a, b, the label when it is needed, and which one of those


def _keyed(*compared: Map) -> list[dict[Key, Connection]]:
    """Each map's connections by what tells them apart: the two parts; also the label where any of the maps has more
    than one from a to b; the order where those are the same too."""
    many = {pair for m in compared for pair, n in Counter((c.a, c.b) for c in m.connections).items() if n > 1}
    out = []
    for m in compared:
        seen: Counter[tuple[str, str, str]] = Counter()
        keys = {}
        for c in m.connections:
            same = (c.a, c.b, c.label if (c.a, c.b) in many else "")
            keys[(*same, seen[same])] = c
            seen[same] += 1
        out.append(keys)
    return out


def _named(c: Connection, *names: Map) -> str:
    """`"A" -> "B"`, each part's name from the first of the maps that has it."""
    a, b = (next(m.index[end].name for m in names if end in m.index) for end in (c.a, c.b))
    return f"\"{a}\" {'<->' if c.both else '->'} \"{b}\""


def compare(old: Map, new: Map) -> list[Change]:
    """What changed from old to new, by id, in words. The order of parts among their siblings doesn't count."""
    out: list[Change] = []

    def where(m: Map, pid: str) -> str:
        parent = m.index[pid].parent
        return f"inside \"{m.index[parent].name}\"" if parent else "at the top"

    for pid, p in new.index.items():
        if pid not in old.index:
            out.append({"text": f"added the part \"{p.name}\" ({pid}) {where(new, pid)}"
                                + (f": {p.line}" if p.line else "") + (f" (note: {p.note})" if p.note else ""),
                        "parts": [pid] + ([p.parent] if p.parent else [])})
            continue
        q = old.index[pid]
        if q.name != p.name:
            out.append({"text": f"renamed \"{q.name}\" ({pid}) to \"{p.name}\"", "parts": [pid]})
        if q.parent != p.parent:
            out.append({"text": f"moved \"{p.name}\" ({pid}) from {where(old, pid)} to {where(new, pid)}",
                        "parts": [pid] + [x for x in (q.parent, p.parent) if x]})
        if q.line != p.line:
            out.append({"text": f"changed what \"{p.name}\" ({pid}) does: \"{q.line}\" -> \"{p.line}\"", "parts": [pid]})
        if q.note != p.note:
            out.append({"text": f"changed the note on \"{p.name}\" ({pid}): \"{q.note}\" -> \"{p.note}\"", "parts": [pid]})
        if q.code != p.code:
            out.append({"text": f"changed where the code of \"{p.name}\" ({pid}) is: "
                                f"{', '.join(q.code) or 'nothing'} -> {', '.join(p.code) or 'nothing'}", "parts": [pid]})
    for pid, q in old.index.items():
        if pid not in new.index and (not q.parent or q.parent in new.index):   # the outermost part removed
            inner = len(old.within(pid)) - 1
            out.append({"text": f"removed the part \"{q.name}\" ({pid})"
                                + (f" and the {inner} part{'s' if inner > 1 else ''} inside it" if inner else ""),
                        "parts": [pid] + ([q.parent] if q.parent else [])})
    was, now = _keyed(old, new)
    for k, c in now.items():
        if k not in was:
            out.append({"text": f"connected {_named(c, new, old)}" + (f": {c.label}" if c.label else "")
                                + (f" (note: {c.note})" if c.note else ""), "parts": [c.a, c.b]})
            continue
        o = was[k]
        if (o.label, o.note, o.both) != (c.label, c.note, c.both):
            bits = [f"label \"{o.label}\" -> \"{c.label}\"" if o.label != c.label else "",
                    f"note \"{o.note}\" -> \"{c.note}\"" if o.note != c.note else "",
                    ("now both ways" if c.both else "now one way") if o.both != c.both else ""]
            out.append({"text": f"changed the connection {_named(c, new, old)}: " + "; ".join(b for b in bits if b),
                        "parts": [c.a, c.b]})
    for k, c in was.items():
        if k not in now and c.a in new.index and c.b in new.index:          # not gone with a removed part
            out.append({"text": f"removed the connection {_named(c, new, old)}" + (f" ({c.label})" if c.label else ""),
                        "parts": [c.a, c.b]})
    if (old.intro, old.other) != (new.intro, new.other):
        out.append({"text": "changed the text around the parts and connections", "parts": []})
    return out


def only_code_changed(old: Map, new: Map) -> bool:
    """Whether new differs from old in its code: lines at most (all a brief run may change)."""
    def bare(m: Map) -> tuple[object, ...]:
        parts = [(p.id, p.name, p.line, p.note, p.parent, [c.id for c in p.parts]) for p in m.index.values()]
        return m.title, parts, m.connections, m.intro, m.other
    return bare(old) == bare(new)


def settle_code_lines(before: str | None, after: str | None) -> tuple[str | None, str]:
    """After a brief run, which may only add code: lines to MAP.md (None: no file): the text the map should have, and
    a note when that is the old one again ("" if fine)."""
    if before is None or after == before:
        return after, ""
    if after is not None:
        try:
            if only_code_changed(parse(before), parse(after)):
                return after, ""
        except MapError:
            pass
    return before, "the brief changed more than code: lines in MAP.md, so the map was put back"


# ---------- steps and progress ----------

def part_tag(step_text: str) -> str:
    """The part a step line names, "(part: engine)" -> "engine"; "" if none."""
    tags: list[str] = TAG_RE.findall(step_text)
    return tags[-1] if tags else ""


def strip_tags(text: str) -> str:
    """Text without its "(part: ...)" tags: what a map run may add to PROGRESS.md and nothing else."""
    return TAG_RE.sub("", text)


def tag_problems(m: Map, steps: Iterable[Step]) -> list[str]:
    """Steps that name a part the map doesn't have."""
    return [f"step {s.n:02d} names the part \"{tag}\", which isn't on the map"
            for s in steps if (tag := part_tag(s.text)) and tag not in m.index]


def progress(m: Map, steps: Iterable[Step]) -> dict[str, tuple[int, int]]:
    """(done, total) per part id, counting the steps of the parts inside it too; "" holds the steps
    for the app as a whole (no part, or a part the map doesn't have)."""
    own: dict[str, list[Step]] = {}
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


def steps_of(m: Map, pid: str, steps: Iterable[Step]) -> list[Step]:
    """The steps of pid and of the parts inside it, in plan order."""
    _part(m, pid)
    ids = set(m.within(pid))
    return [s for s in steps if part_tag(s.text) in ids]


def walk(m: Map) -> list[Part]:
    """Every part in the map's order: each part, then the parts inside it."""
    out: list[Part] = []

    def down(parts: list[Part]) -> None:
        for p in parts:
            out.append(p)
            down(p.parts)
    down(m.parts)
    return out


def built_by(m: Map, steps: Iterable[Step]) -> list[tuple[Part, list[int]]]:
    """The parts that steps name themselves (not through a part inside them), in the map's order,
    each with the numbers of its steps: the parts the guide book has a section for."""
    own: dict[str, list[int]] = {}
    for s in steps:
        tag = part_tag(s.text)
        if tag in m.index:
            own.setdefault(tag, []).append(s.n)
    return [(p, own[p.id]) for p in walk(m) if p.id in own]


# ---------- a proposal's rough map ----------
#
# A proposal's "## Map" section holds its 3 to 7 top parts in the map's own lines, and how they work
# together, in any order, with prose around them if the run wrote some:
#     - library: Library | your films and what you've watched
#     - downloads: Downloads | gets each film to this PC
#     - library -> downloads: asks for a film
# The plan run starts its MAP.md from these parts.

def rough_text(section: str, title: str = "") -> str:
    """MAP.md's text for a proposal's "## Map" section: its part lines under "## Parts" and its
    connection lines under "## Connections". Lines that are neither (prose) are left out."""
    parts: list[str] = []
    conns: list[str] = []
    for raw in _lines(section):
        line = raw.replace("\t", "    ").rstrip()
        if CONN_RE.match(line):
            conns.append(line.strip())
        elif PART_RE.match(line) or (FIELD_RE.match(line) and parts):
            parts.append(line)
    if parts:                                   # the section may be indented as a whole
        cut = min(len(p) - len(p.lstrip(" ")) for p in parts if PART_RE.match(p))
        parts = [p[cut:] if p[:cut].strip() == "" else p.lstrip() for p in parts]
    return (f"# Map: {clean(title)}\n\n## Parts\n" + "\n".join(parts)
            + ("\n\n## Connections\n" + "\n".join(conns) if conns else "") + "\n")


# ---------- merging two maps ----------
#
# An idea about one of your apps starts from the app's map and reshapes it. When the idea is taken in, the app's
# map takes those changes, part by part (by id), against the map the idea started from, so changes made to the
# app's map meanwhile stay.

def merge(base: Map, ours: Map, theirs: Map) -> tuple[Map, list[str]]:
    """Three-way merge: what `theirs` changed against `base` goes into `ours`. Where both changed the same thing
    differently, ours stays. Returns (the merged map, what clashed or had to move, in words)."""
    m, conflicts = _merge_parts(base, ours, theirs)
    _merge_connections(m, base, ours, theirs, conflicts)
    clash = False
    for f in ("intro", "other"):
        was, mine, idea = (getattr(x, f) for x in (base, ours, theirs))
        setattr(m, f, idea if idea != was and mine == was else mine)
        clash = clash or (idea != was and mine != was and mine != idea)
    if clash:
        conflicts.append("the text around the parts and connections changed on both sides; the project's stays")
    if not m.parts:
        raise MapError(["the merged map has no parts"])
    return m, conflicts


def _record(m: Map, pid: str) -> dict[str, Any] | None:
    if pid not in m.index:
        return None
    return {f: list(m.index[pid].code) if f == "code" else getattr(m.index[pid], f) for f in FIELDS}


def _merge_parts(base: Map, ours: Map, theirs: Map) -> tuple[Map, list[str]]:
    conflicts: list[str] = []
    merged: dict[str, dict[str, Any]] = {}
    order = [p.id for p in walk(ours)] + [p.id for p in walk(theirs) if p.id not in ours.index]
    for pid in order:
        b, o, t = _record(base, pid), _record(ours, pid), _record(theirs, pid)
        if b is None:                                   # new on one side, or on both
            new = o or t
            assert new is not None
            merged[pid] = new
            if o and t and o != t:
                conflicts.append(f"\"{o['name']}\" ({pid}) was added on both sides; the project's version stays")
            continue
        if o is None:                                   # removed from the project's map: stays removed
            if t is not None and t != b:
                conflicts.append(f"\"{b['name']}\" ({pid}) was removed from the project's map, so the idea's "
                                 "changes to it were left out")
            continue
        if t is None:                                   # the idea removed it
            if o == b:
                continue
            conflicts.append(f"the idea removed \"{b['name']}\" ({pid}), but it changed on the project's map "
                             "meanwhile, so it stays")
            merged[pid] = o
            continue
        out = dict(o)
        for f in FIELDS:
            if t[f] != b[f] and o[f] == b[f]:
                out[f] = t[f]
            elif t[f] != b[f] and o[f] != t[f]:
                conflicts.append(f"\"{o['name']}\" ({pid}): its {f} changed on both sides; the project's stays")
        merged[pid] = out
    m = Map(ours.title)
    for pid, r in merged.items():
        m.index[pid] = Part(pid, r["name"], r["line"], list(r["code"]), r["note"], parent=r["parent"])
    _settle_holders(m, conflicts)
    return m, conflicts


def _settle_holders(m: Map, conflicts: list[str]) -> None:
    """Hang each part under its holder; one that can't be there goes to the top, and that is said."""
    for pid, p in m.index.items():
        if p.parent and p.parent not in m.index:
            conflicts.append(f"\"{p.name}\" ({pid}) is at the top now, since the part that held it is gone")
            p.parent = ""
            continue
        seen: set[str] = set()
        up = p.parent
        while up in m.index and up != pid and up not in seen:
            seen.add(up)
            up = m.index[up].parent
        if up == pid:                                   # pid is in the cycle itself, not only under it
            conflicts.append(f"\"{p.name}\" ({pid}) would be inside itself, so it is at the top")
            p.parent = ""
    for p in m.index.values():
        m.children(p.parent).append(p)

    def cut(p: Part, level: int) -> None:
        if level < MAX_DEPTH:
            for child in p.parts:
                cut(child, level + 1)
            return
        for child in p.parts:
            conflicts.append(f"\"{child.name}\" ({child.id}) is at the top now, since it was more than "
                             f"{MAX_DEPTH} levels deep")
            child.parent = ""
            m.parts.append(child)
        p.parts = []

    for p in m.parts:                                   # grows as parts move to the top
        cut(p, 1)


def _merge_connections(m: Map, base: Map, ours: Map, theirs: Map, conflicts: list[str]) -> None:
    """The parts' rules, for the connections: label, note and direction are merged one by one."""
    cb, co, ct = _keyed(base, ours, theirs)
    for k in list(co) + [k for k in ct if k not in co]:
        b, o, t = cb.get(k), co.get(k), ct.get(k)
        mine, idea = (x is not None and x != b for x in (o, t))         # that side added or changed it
        c = o or t
        assert c is not None
        name = _named(c, m, ours, theirs, base)
        if c.a not in m.index or c.b not in m.index:
            if mine or idea:
                conflicts.append(f"the connection {name} was left out, since one of its parts is gone")
            continue
        if o is None:
            if b is None:
                m.connections.append(Connection(c.a, c.b, c.label, c.note, c.both))
            elif idea:
                conflicts.append(f"the connection {name} was removed from the project's map, so the idea's changes "
                                 "to it were left out")
            continue
        out = Connection(o.a, o.b, o.label, o.note, o.both)
        if t is None:
            if b is not None:                                           # the idea removed it
                if not mine:
                    continue
                conflicts.append(f"the idea removed the connection {name}, but it changed on the project's map "
                                 "meanwhile, so it stays")
        elif b is None:
            if o != t:
                conflicts.append(f"the connection {name} was added on both sides; the project's version stays")
        else:
            clash = False
            for f in ("label", "note", "both"):
                was, kept, new = getattr(b, f), getattr(o, f), getattr(t, f)
                if new != was and kept == was:
                    setattr(out, f, new)
                clash = clash or (new != was and kept != was and kept != new)
            if clash:
                conflicts.append(f"the connection {_named(out, m)} changed on both sides; the project's stays")
        m.connections.append(out)


def shown_at(m: Map, pid: str, inside: str = "") -> str:
    """The box that stands for pid when the page shows the parts inside `inside`: pid itself, or the
    part at that level that holds it. "" when pid is outside what's shown (or is `inside` itself)."""
    level = {p.id for p in m.children(inside)}
    while pid:
        if pid in level:
            return pid
        pid = m.index[pid].parent if pid in m.index else ""
    return ""


def _path(text: str) -> str:
    path = text.replace("\\", "/").casefold().removeprefix("./").strip("/")
    return "" if path == "." else path              # the whole app


def code_units(code: list[str], scopes: Iterable[str]) -> list[str]:
    """The audit units (scopes, "a/b") that cover a part's code paths: a unit inside one of its paths,
    or one that holds a path (the whole app holds every one)."""
    units = [(s, _path(s)) for s in scopes]
    out: list[str] = []
    for c in (_path(c) for c in code if c):
        for given, s in units:
            if given not in out and (s == c or s.startswith(c + "/") or c.startswith(s + "/") or not c or not s):
                out.append(given)
    return out
