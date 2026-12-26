"""A rule change to press Apply on (G5 brief, step 40): v1's card of a "### Rule change" section, and the rule a reply
took from the user's message (E31). Nothing changes before the press, and no line makes an app less private.

The card shows what each line gives the runs that they don't have now, and why a line can't be applied from here. Apply
is for one piece of work, or for the whole app, where a work with its own value follows the same way. A `privacy: strict`
line is the whole Strict switch (`privacy.py`), whichever button was pressed.
"""
from __future__ import annotations

import dataclasses
import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..store import apps, files, journal, timeline
from . import privacy, reads, rules

if TYPE_CHECKING:
    from ..context import Context

LIST_KINDS = ("sites", "tools", "never_read")
NAMES = {"commands": "commands", "command": "commands", "internet": "internet", "sites": "sites",
         "site": "sites", "extra sites": "sites", "tools": "tools", "tool": "tools", "extra tools": "tools",
         "never read": "never_read", "files never read": "never_read", "privacy": "privacy"}
SECTION_RE = re.compile(r"^###[ \t]*Rule change[ \t]*:?[ \t]*\n(.*?)(?=^#{1,3}[ \t]|^\W*(?:Outcome|New look)[ \t]*:|\Z)",
                        re.MULTILINE | re.DOTALL | re.IGNORECASE)
BULLET_RE = re.compile(r"^\s*[-*][ \t]+(.*?)\s*$")
NOTE_RE = re.compile(r"^\s*(?:[-*][ \t]+)?\**(why|risk)\**[ \t]*:\**[ \t]*(.*?)\s*$", re.IGNORECASE)
MAX_LINES, MAX_NOTE, MAX_TEXT = 10, 500, 300
NOT_A_RULE = ("Not a rule that can change here. Only commands, internet, extra sites, extra tools, files never "
              "read and privacy can, and the limits that always hold never do.")


@dataclass
class Line:
    """One line of a suggested rule change."""
    text: str                                        # as Claude wrote it
    kind: str = ""
    op: str = ""                                     # "set", "add" or "remove"
    items: list[Any] = field(default_factory=list)   # set: [the value]; add, remove: what
    before: Any = None                               # check() fills these in
    after: Any = None
    risk: str = ""                                   # what it gives the runs that they don't have now
    error: str = ""                                  # why it can't be applied from here
    same: bool = False                               # it is already so

    @property
    def ok(self) -> bool:
        return bool(self.kind) and not self.error and not self.same


@dataclass
class Suggestion:
    lines: list[Line]
    why: str = ""                                    # Claude's words
    risk: str = ""
    key: str = ""                                    # this section, so the answer to it is remembered
    seq: int | None = None                           # the reply it came with, for one from the conversation

    def ready(self) -> list[Line]:
        return [x for x in self.lines if x.ok]


def _key(text: str) -> str:
    return hashlib.sha256(" ".join(text.split()).encode("utf-8", "replace")).hexdigest()[:16]


def _tool_key(name: str) -> str:
    n = name.strip().lower()
    return n if n in rules.TOOLS else next((k for k, d in rules.TOOLS.items() if d["label"].lower() == n), n)


def parse_line(text: str) -> Line:
    """"sites: add a.org, *.b.org", "internet: packages", "commands: off" and the like."""
    line = Line(text[:MAX_TEXT])
    name, sep, rest = text.partition(":")
    kind = NAMES.get(" ".join(re.sub(r"[`*_]", " ", name).lower().split()))
    if not sep or not kind:
        line.error = NOT_A_RULE
        return line
    line.kind = kind
    value = rest.strip().strip("`").strip()
    if value.endswith("."):
        value = value[:-1].rstrip()
    if kind in LIST_KINDS:
        m = re.match(r"(add|remove)\b[ \t:]*(.*)$", value, re.IGNORECASE | re.DOTALL)
        if not m:
            line.error = f'Say add or remove, like "{kind}: add ...".'
            return line
        line.op = m.group(1).lower()
        parts = m.group(2).split(",") if kind == "never_read" else re.split(r"[\s,;]+", m.group(2))
        line.items = [p.strip().strip("`").strip() for p in parts if p.strip().strip("`").strip()]
        if kind == "tools":
            line.items = [_tool_key(t) for t in line.items]
        if not line.items:
            line.error = "It doesn't say which."
        return line
    word = value.lower()
    line.op = "set"
    found: Any
    if kind == "commands":
        found = {"on": True, "yes": True, "true": True, "off": False, "no": False, "false": False}.get(word)
    elif kind == "internet":
        found = ("open" if word.startswith("open") else "packages" if word.startswith("package")
                 else "none" if word in ("none", "no", "off", "no internet") else None)
    else:
        found = word if word in reads.PRIVACY else None
    if found is None:
        line.error = {"commands": "Commands are either on or off.",
                      "internet": "The internet is open, packages or none.",
                      "privacy": "Privacy is normal or strict."}[kind]
    else:
        line.items = [found]
    return line


def parse_suggestion(answer: str) -> Suggestion | None:
    """The last "### Rule change" section of one of Claude's answers, not yet checked; None without one."""
    found = list(SECTION_RE.finditer(answer or ""))
    if not found:
        return None
    body = found[-1].group(1)
    s = Suggestion([], key=_key(body))
    note = ""
    for raw in body.splitlines():
        if not raw.strip():
            note = ""
            continue
        m = NOTE_RE.match(raw)
        if m:
            note = m.group(1).lower()
            setattr(s, note, m.group(2)[:MAX_NOTE])
            continue
        b = BULLET_RE.match(raw)
        if b:
            note = ""
            if len(s.lines) < MAX_LINES:
                s.lines.append(parse_line(b.group(1)))
            elif len(s.lines) == MAX_LINES:
                s.lines.append(Line("...", error=f"Only the first {MAX_LINES} lines are read."))
        elif note:
            setattr(s, note, (getattr(s, note) + " " + raw.strip())[:MAX_NOTE])
    return s


def _new_value(line: Line, current: Any) -> Any:
    if line.op == "set":
        return line.items[0]
    cur = list(current or [])
    items = [x.lower() for x in line.items] if line.kind == "sites" else list(line.items)
    if line.op == "add":
        return cur + [x for x in items if x not in cur]
    return [x for x in cur if x not in items]


def _risk(kind: str, before: Any, after: Any, values: dict[str, Any]) -> str:
    """In the program's own words: what the change gives the runs that they don't have now ("" if it only takes
    something away). `values`: the rules just before it applies."""
    if kind == "commands":
        return ("Build steps will run commands (tests, installs, the app) inside Ubuntu's sandbox."
                if after and not before else "")
    if kind == "internet":
        order = {"none": 0, "packages": 1, "open": 2}
        if order[after] <= order[before]:
            return ""
        return ("Commands could reach any site, so they could send what's in this app's folder anywhere."
                if after == "open" else "Commands could download packages from PyPI and npm.")
    if kind == "sites":
        new = [x for x in after if x not in before]
        if not new or values["internet"] == "open":
            return ""
        return f"Commands could reach {', '.join(new)}, and could send what's in this app's folder there."
    if kind == "tools":
        new = [t for t in after if t not in before]
        if not new:
            return ""
        sites = [x for t in new for x in rules.TOOLS[t]["sites"]]
        reach = f", and commands could reach {', '.join(sites)}" if sites and values["internet"] != "open" else ""
        return f"Runs could use {', '.join(rules.TOOLS[t]['label'] for t in new)}{reach}."
    if kind == "never_read":
        gone = [p for p in before if p not in after]
        return f"Runs could read {', '.join(gone)} again." if gone else ""
    return ""


def _strictly(line: Line) -> bool:
    return line.kind == "privacy" and line.items == ["strict"]


def _copy(eff: rules.Effective) -> rules.Effective:
    return dataclasses.replace(eff, values=dict(eff.values), source=dict(eff.source), notes=[])


def check(s: Suggestion, eff: rules.Effective) -> Suggestion:
    """Each line against the rules now, in order, as if the lines before it were applied: what it changes and what that
    gives the runs, or why it can't change from here. A line that makes the app strict counts first, wherever it
    stands: nothing beside it gets what a strict app can't have."""
    work = _copy(eff)
    for line in sorted(s.lines, key=lambda x: not _strictly(x)):
        if not line.kind or line.error:
            continue
        before = work.values[line.kind]
        if line.kind == "never_read" and line.op == "remove":
            missing = [p for p in line.items if p not in before]
            if missing:
                line.error = (f"{missing[0]} isn't one of this app's files never read. The project's own deny rules "
                              "can't be removed here.")
                continue
        try:
            if line.kind in rules.ADDS and line.op == "add":       # the limits are each layer's: the new ones only
                new = rules.validate(line.kind, line.items, work)
                after = [*before, *(x for x in new if x not in before)]
            else:
                after = rules.validate(line.kind, _new_value(line, before), work)
        except rules.RuleError as err:
            line.error = str(err)
            continue
        line.before, line.after = before, after
        if after == before:
            line.same = True
            continue
        line.risk = _risk(line.kind, before, after, work.values)
        work.values[line.kind] = after
        if _strictly(line) and work.values["internet"] == "open":
            work.values["internet"] = "packages"
    return s


def of_reply(ctx: Context, app: str, seq: int) -> Suggestion | None:
    """The card of the rule a reply took from the user's message, checked for the whole app; None when the entry `seq`
    of the app's conversation is no reply with a rule. A rule the program knows is that rule; any other is kept in the
    user's words."""
    name = privacy.app_name(ctx, app)
    entry = next((e for e in timeline.read(ctx, app=name) if e.get("seq") == seq), None)
    if entry is None or entry.get("kind") != "reply" or entry.get("who") not in ("claude", "gemini"):
        return None
    text = entry.get("rule")
    if not isinstance(text, str) or not text.strip():
        return None
    text = text.strip()
    line = parse_line(text)
    if not line.kind:
        line = Line(text[:MAX_TEXT], "words", "add", [text])
    return check(Suggestion([line], key=_key(text), seq=seq), rules.effective(ctx, name))


# ---- Apply ------------------------------------------------------------------------------------------------------

Write = tuple[str | None, str, Any]                  # (the work, or None for the app; the rule; its new value)


def _rules_file(ctx: Context, name: str, work: str | None) -> Path:
    records = apps.app_dir(ctx, name)
    return (records / "work" / work if work else records) / reads.RULES_FILE


def _own(ctx: Context, name: str, work: str | None) -> dict[str, Any]:
    return reads._own_rules(_rules_file(ctx, name, work), reads.RULES_FILE)[1]


def _works(ctx: Context, name: str) -> list[str]:
    """The app's work that can be written: nothing is written through a link."""
    try:
        folders = sorted((apps.app_dir(ctx, name) / "work").iterdir())
    except FileNotFoundError:
        return []
    found = []
    for folder in folders:
        try:
            files.safe(ctx.projects_dir, f"{name}/work/{folder.name}")
        except files.UnsafePath:
            continue
        if folder.is_dir():
            found.append(folder.name)
    return found


def _for_target(ctx: Context, name: str, work: str | None, lines: Sequence[Line]) -> list[Write]:
    """What the lines write where Apply was pressed. RuleError when one doesn't fit the rules there as they are now."""
    eff = rules.effective(ctx, name, work)
    checked = check(Suggestion([Line(x.text, x.kind, x.op, list(x.items)) for x in lines]), eff)
    if wrong := next((x for x in checked.lines if x.error), None):
        raise rules.RuleError(wrong.error)
    own, now = _own(ctx, name, work), _copy(eff)
    out: dict[str, Any] = {}
    for line in lines:
        if line.kind == "privacy":
            continue
        if line.kind in rules.ADDS:                  # a layer's list: what it adds itself
            base = out.get(line.kind, own.get(line.kind) or [])
            if line.op == "remove" and (missing := [x for x in line.items if x not in base]):
                raise rules.RuleError(f"{missing[0]} isn't a rule of this place, so it can't be removed here.")
        else:
            base = now.values[line.kind]
        after = rules.validate(line.kind, _new_value(line, base), now)
        if after != base:
            out[line.kind] = after
            if line.kind not in rules.ADDS:
                now.values[line.kind] = after
    return [(work, kind, value) for kind, value in out.items()]


def _for_work(ctx: Context, name: str, work: str, lines: Sequence[Line]) -> list[Write]:
    """For "all of the app's": a work with its own value of a rule changes the same way, but never gets more by it than
    the card said."""
    own = _own(ctx, name, work)
    mine = [x for x in lines if x.kind in own and x.kind not in (*rules.ADDS, "privacy")]
    if not mine:
        return []
    now = _copy(rules.effective(ctx, name, work))
    out: dict[str, Any] = {}
    for line in mine:
        base = now.values[line.kind]
        try:
            after = rules.validate(line.kind, _new_value(line, base), now)
        except rules.RuleError:
            continue
        if after == base or (not line.risk and _risk(line.kind, base, after, now.values)):
            continue
        now.values[line.kind] = out[line.kind] = after
    return [(work, kind, value) for kind, value in out.items()]


def _tightens_back(ctx: Context, name: str, writes: Sequence[Write]) -> bool:
    """Whether taking the writes back would forbid a run something it may do after them. Asked before they are written, so
    the internet is the one that comes back with them."""
    for where, kind, value in writes:
        now = rules.effective(ctx, name, where)
        was = _own(ctx, name, where).get(kind) or [] if kind in rules.ADDS else now.values[kind]
        if rules.takes_away(kind, value, was, internet=rules.one_internet(ctx, name, where, now)):
            return True
    return False


def apply(ctx: Context, app: str, s: Suggestion, *, work: str | None, by: str = "conversation") -> list[str]:
    """The user's Apply: the lines the card can apply go into the rules of `work`, or of the whole app (`work` None).
    The names of the rules changed; [] writes nothing. RuleError, before the first write, when a line no longer fits.
    One entry in the conversation, and one action to take it back with, unless it made the app strict."""
    name = privacy.app_name(ctx, app)
    lines = s.ready()
    # a line that is so already counts too: Strict on may have stopped halfway, and is finished then
    strict = privacy.strict_files(ctx, name) if any(_strictly(x) and not x.error for x in s.lines) else []
    writes = _for_target(ctx, name, work, lines)
    if work is None:
        for other in _works(ctx, name):
            writes += _for_work(ctx, name, other, lines)
    if not strict and not writes:
        return []
    registered = apps.project_section(apps.read_projects(ctx), name) is not None
    paths = [*strict, *(_rules_file(ctx, name, where) for where, _kind, _value in writes)]
    if registered and any(where is None and kind in rules.ENTRY_KINDS for where, kind, _value in writes):
        paths.append(ctx.data / "projects.toml")
    said = "; ".join(x.text for x in s.lines if x.ok or (strict and _strictly(x) and not x.error))
    text = f"Made a rule{f' for {work}' if work else ''}: {said}"
    changed: list[str] = []
    with journal.action(ctx, "rule", f"{name}: {text[:120]}", paths, app=name, loosens_back=bool(strict),
                        tightens_back=bool(strict) or _tightens_back(ctx, name, writes)) as act:
        if strict:                                  # first: what follows is checked against it
            privacy.make_strict(ctx, name, by)
            changed.append("privacy")
        for where, kind, value in writes:
            if rules.change(ctx, name, kind, value, work=where, by=by) and kind not in changed:
                changed.append(kind)
        entry: dict[str, Any] = {"who": "you", "kind": "decision", "text": text}
        if s.seq is not None:
            entry["rule_of"] = s.seq
        act.appended(timeline.append(ctx, entry, app=name), app=name)
    privacy.commit(ctx, f"{name}: {text[:120]}", [*paths, timeline.path(ctx, app=name)])
    return changed
