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


# ---------- changing the map (part 3) ----------
#
# What you change on the Map tab goes into a draft first (lab.MAP_DIR\draft.md) through these
# operations, which never leave a map that can't be read; Save sends the draft to Claude.

def clean(text: str, width: int = 200) -> str:
    """One line of a map, as typed: no line breaks, no "|" (it separates the fields), trimmed."""
    return " ".join(str(text).replace("|", "/").split())[:width]


def unique_id(m: Map, name: str) -> str:
    base = make_id(name)
    pid, n = base, 2
    while pid in m.index:
        pid, n = f"{base}-{n}", n + 1
    return pid


def add_part(m: Map, name: str, line: str = "", inside: str = "", note: str = "") -> str:
    """A new part, last among the parts of `inside` ("" = the top). Returns its id."""
    name = clean(name, 80)
    if not name:
        raise MapError(["a part needs a name"])
    if inside and inside not in m.index:
        raise MapError([f"there is no part \"{inside}\" to put it in"])
    part = Part(unique_id(m, name), name, clean(line), note=clean(note, 400), parent=inside)
    m.children(inside).append(part)
    m.index[part.id] = part
    return part.id


def edit_part(m: Map, pid: str, name: str, line: str, note: str) -> None:
    part = m.index[pid]
    name = clean(name, 80)
    if not name:
        raise MapError(["a part needs a name"])
    part.name, part.line, part.note = name, clean(line), clean(note, 400)


def move_part(m: Map, pid: str, inside: str) -> None:
    """Put pid inside another part ("" = the top), with everything inside it."""
    part = m.index[pid]
    if inside and inside not in m.index:
        raise MapError([f"there is no part \"{inside}\""])
    if inside in m.within(pid):
        raise MapError([f"\"{part.name}\" can't go inside itself or a part inside it"])
    if inside == part.parent:
        return
    m.children(part.parent).remove(part)
    part.parent = inside
    m.children(inside).append(part)


def remove_part(m: Map, pid: str) -> list[str]:
    """Remove pid, the parts inside it and their connections. Returns the ids removed."""
    gone = m.within(pid)
    part = m.index[pid]
    m.children(part.parent).remove(part)
    for g in gone:
        del m.index[g]
    m.connections = [c for c in m.connections if c.a not in gone and c.b not in gone]
    if not m.parts:
        raise MapError(["a map needs at least one part"])
    return gone


def connect(m: Map, a: str, b: str, label: str = "", note: str = "", both: bool = False) -> None:
    for end in (a, b):
        if end not in m.index:
            raise MapError([f"there is no part \"{end}\""])
    if a == b:
        raise MapError(["a part can't connect to itself"])
    m.connections.append(Connection(a, b, clean(label, 80), clean(note, 400), both))


def edit_connection(m: Map, k: int, label: str, note: str, both: bool) -> None:
    c = m.connections[k]
    c.label, c.note, c.both = clean(label, 80), clean(note, 400), both


def disconnect(m: Map, k: int) -> None:
    del m.connections[k]


def compare(old: Map, new: Map) -> list[dict]:
    """What changed from old to new, by id, in words: [{"text": ..., "parts": [ids it concerns]}].
    The order of parts among their siblings doesn't count. Free: no Claude run."""
    out = []

    def where(m: Map, pid: str) -> str:
        parent = m.index[pid].parent
        return f"inside \"{m.index[parent].name}\"" if parent else "at the top"

    def label(c: Connection) -> str:
        return f"\"{new.index[c.a].name if c.a in new.index else old.index[c.a].name}\" " \
               f"{'<->' if c.both else '->'} \"{new.index[c.b].name if c.b in new.index else old.index[c.b].name}\""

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

    def keyed(m: Map) -> dict:
        return {(c.a, c.b): c for c in m.connections}

    was, now = keyed(old), keyed(new)
    for k, c in now.items():
        if k not in was:
            out.append({"text": f"connected {label(c)}" + (f": {c.label}" if c.label else "")
                                + (f" (note: {c.note})" if c.note else ""), "parts": [c.a, c.b]})
            continue
        o = was[k]
        if (o.label, o.note, o.both) != (c.label, c.note, c.both):
            bits = [f"label \"{o.label}\" -> \"{c.label}\"" if o.label != c.label else "",
                    f"note \"{o.note}\" -> \"{c.note}\"" if o.note != c.note else "",
                    ("now both ways" if c.both else "now one way") if o.both != c.both else ""]
            out.append({"text": f"changed the connection {label(c)}: " + "; ".join(b for b in bits if b),
                        "parts": [c.a, c.b]})
    for k, c in was.items():
        if k not in now and c.a in new.index and c.b in new.index:          # not gone with a removed part
            out.append({"text": f"removed the connection {label(c)}" + (f" ({c.label})" if c.label else ""),
                        "parts": [c.a, c.b]})
    return out


def only_code_changed(old: Map, new: Map) -> bool:
    """Whether new differs from old in its code: lines at most (all a brief run may change)."""
    def bare(m: Map) -> str:
        return "\n".join(f"{p.id}|{p.name}|{p.line}|{p.note}|{p.parent}|{[c.id for c in p.parts]}"
                         for p in m.index.values()) + "\n" + render(Map(m.title, [], m.connections, {}))
    return bare(old) == bare(new)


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


def walk(m: Map) -> list[Part]:
    """Every part in the map's order: each part, then the parts inside it."""
    out: list[Part] = []

    def down(parts: list[Part]) -> None:
        for p in parts:
            out.append(p)
            down(p.parts)
    down(m.parts)
    return out


def built_by(m: Map, steps) -> list[tuple[Part, list[int]]]:
    """The parts that steps name themselves (not through a part inside them), in the map's order,
    each with the numbers of its steps: the parts the guide book has a section for (part 4)."""
    own: dict[str, list[int]] = {}
    for s in steps:
        tag = part_tag(s.text)
        if tag in m.index:
            own.setdefault(tag, []).append(s.n)
    return [(p, own[p.id]) for p in walk(m) if p.id in own]


# ---------- a proposal's rough map (part 4) ----------
#
# A proposal's "## Map" section holds its 3 to 7 top parts in the map's own lines, and how they work
# together, in any order, with prose around them if the run wrote some:
#     - library: Library | your films and what you've watched
#     - downloads: Downloads | gets each film to this PC
#     - library -> downloads: asks for a film
# The plan run starts its MAP.md from these parts (prompts\map_plan.md).

def rough_text(section: str, title: str = "") -> str:
    """MAP.md's text for a proposal's "## Map" section: its part lines under "## Parts" and its
    connection lines under "## Connections". Lines that are neither (prose) are left out."""
    parts, conns = [], []
    for raw in section.splitlines():
        line = raw.replace("\t", "    ").rstrip()
        if CONN_RE.match(line):
            conns.append(line.strip())
        elif PART_RE.match(line) or (FIELD_RE.match(line) and parts):
            parts.append(line)
    if parts:                                   # the section may be indented as a whole
        cut = min(len(p) - len(p.lstrip(" ")) for p in parts if PART_RE.match(p))
        parts = [p[cut:] if p[:cut].strip() == "" else p.lstrip() for p in parts]
    return (f"# Map: {title}\n\n## Parts\n" + "\n".join(parts)
            + ("\n\n## Connections\n" + "\n".join(conns) if conns else "") + "\n")


# ---------- merging two maps (part 5) ----------
#
# An idea about one of your projects starts from the project's map and reshapes it. When you merge its
# branch, the project's map takes those changes, part by part (by id), against the map the idea
# started from, so changes made to the project's map meanwhile stay.

FIELDS = ("name", "line", "code", "note", "parent")


def merge(base: Map, ours: Map, theirs: Map) -> tuple[Map, list[str]]:
    """Three-way merge by id: what `theirs` changed against `base` goes into `ours`. Where both changed
    the same thing differently, ours stays, and the conflict is listed in words. Returns (the merged
    map, the conflicts). Free: no Claude run."""
    conflicts: list[str] = []
    rec = lambda m, pid: {f: list(getattr(m.index[pid], f)) if f == "code" else getattr(m.index[pid], f)  # noqa: E731
                          for f in FIELDS}
    merged: dict[str, dict] = {}
    order = [p.id for p in walk(ours)] + [p.id for p in walk(theirs) if p.id not in ours.index]
    for pid in order:
        b = rec(base, pid) if pid in base.index else None
        o = rec(ours, pid) if pid in ours.index else None
        t = rec(theirs, pid) if pid in theirs.index else None
        if b is None:                                   # new on one side, or on both
            merged[pid] = o or t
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
    m = Map(ours.title or theirs.title)
    for pid, r in merged.items():
        m.index[pid] = Part(pid, r["name"], r["line"], list(r["code"]), r["note"], parent=r["parent"])
    for pid, p in m.index.items():                      # a part whose holder is gone, or that would hold
        seen, up = {pid}, p.parent                      # itself, goes to the top
        while up and up in m.index and up not in seen:
            seen.add(up)
            up = m.index[up].parent
        if p.parent not in m.index or up in seen:
            p.parent = ""
    for pid in merged:
        m.children(m.index[pid].parent).append(m.index[pid])

    def keyed(x: Map) -> dict:
        return {(c.a, c.b): c for c in x.connections}

    cb, co, ct = keyed(base), keyed(ours), keyed(theirs)
    conns: dict = {}
    for k in list(co) + [k for k in ct if k not in co]:
        b, o, t = cb.get(k), co.get(k), ct.get(k)
        val = lambda c: (c.label, c.note, c.both) if c else None      # noqa: E731
        if o is None and b is not None:
            continue                                    # removed from the project's map
        if t is None and b is not None and val(o) == val(b):
            continue                                    # the idea removed it
        if t is not None and val(t) != val(b) and val(o) == val(b):
            conns[k] = t
        else:
            conns[k] = o or t
    m.connections = [Connection(c.a, c.b, c.label, c.note, c.both) for c in conns.values()
                     if c.a in m.index and c.b in m.index]
    if not m.parts:
        raise MapError(["the merged map has no parts"])
    return m, conflicts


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
