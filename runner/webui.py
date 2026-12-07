"""Idea thinkerer: a local web page for the idle scheduler.

  python runner\\webui.py              start it (if it isn't running) and open it in your browser
  python runner\\webui.py --no-browser
  python runner\\webui.py shortcut     put an "Idea thinkerer" shortcut on your desktop

It listens on 127.0.0.1 only, so nothing outside this PC can reach it. It never calls Claude itself.
Everything it changes is a small edit you could also make by hand:
- a proposal's `Status:` and `Priority:` lines, plus a dated line under "Your notes"
- a new line under "Your ideas" in ideas\\inbox.md
- a blocked lab item's PROGRESS.md (your answer, then `State: ACTIVE`)
- the PAUSE file
- files you attach, with your comments, under ideas\\attachments\\ or lab\\<slug>\\attachments\\
  (attachments.py); attaching to planned work also marks it for discussion in .guide\\state.json
Its "Do it now" buttons start `idle_runner.py --force --only <kind> --target <name>`, exactly as you
could from a terminal, and only for a revision, proposal or build step the scheduler would pick next.
"Build the whole project" adds the item to state\\keep_going.json (SPEC.md 5.3) and starts an
ordinary scheduler pass; Stop removes it. The switch "Whole-project builds may start a new 5-hour
window" is state\\settings.json {"start_windows": ...}, and how much of such a window they may use
is {"own_window_cap": 30 | 80 | 100}; "Max + the whole week" adds {"whole_week_until": <weekly reset>}
(no weekly pace line until then). "What it's doing now" reads the live log of the run in
progress (state\\current_run.json), showing tool names and file paths only.
It stops by itself after 3 hours without a page view; the shortcut starts it again.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import html
import json
import os
import posixpath
import re
import secrets
import socket
import socketserver
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from dataclasses import dataclass, field, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, quote, unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

import activity as live                                                # noqa: E402
import attachments                                                     # noqa: E402
import audits                                                        # noqa: E402
import claude_run                                                      # noqa: E402
import council                                                         # noqa: E402
import idle_runner                                                     # noqa: E402
import lab                                                             # noqa: E402
import shots                                                           # noqa: E402
from common import (NOWIN, ROOT, RUNNER, local, minutes, python_exe, read_json, write_json,  # noqa: E402
                    write_text)
from config import (CAP_CHOICES, HHMM, WEEK_CHOICES, WHOLE_WEEK_CEILING,  # noqa: E402
                    apply_settings, load_config, load_projects, night_hours, period_settings,
                    whole_week_until)
from decide import (Snapshot, decide_all, line_end, pace_line, pace_rate,  # noqa: E402
                    pace_reaches)
from tasks import (load_inbox, load_proposals, parse_inbox, parse_progress, parse_proposal,  # noqa: E402
                   plan_tasks)
from usage import from_dict                                            # noqa: E402
from attachments import ATTACH, AttachError                            # noqa: E402

PORT = 8710
APP = "idea-thinkerer"
IDLE_EXIT = 3 * 3600                 # stop after this long without a page view
MAX_TEXT = 8000                      # longest note, answer or idea accepted
MAX_ABOUT = 40000                    # longest "About you" accepted
DOCS = {"STATUS.md", "SPEC.md", "DESIGN-NOTES.md", "CLAUDE.md", "config.toml", "projects.toml"}
BROWSABLE = {"ideas", "lab"}         # folders the file viewer may show, besides DOCS
MAX_BODY = attachments.MAX_UPLOAD + 2 * 1024 * 1024    # an upload form, files and fields together
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
               ".webp": "image/webp", ".bmp": "image/bmp"}
EDIT_LOCK = threading.Lock()
# The only script is the app's own /static/live.js, and it may only fetch from this app.
CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; script-src 'self'; "
       "connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")


# ---------- Markdown ----------

LINK_RE = re.compile(r"\[([^\]\n]+)\]\(([^)\s]+)\)")
LIST_RE = re.compile(r"^( *)([-*+]|\d+[.)])\s+(.*)$")
FIELD_RE = re.compile(r"^[A-Z][A-Za-z ]{0,30}:(\s|$)")
HEAD_RE = re.compile(r"^(#{1,6})\s+(.*)$")
TABLE_SEP_RE = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def route_for(rel: str) -> str:
    """The UI page for a path relative to the project root."""
    parts = rel.split("/")
    if (len(parts) == 3 and parts[:2] == ["ideas", "proposals"] and parts[2].endswith(".md")
            and not parts[2].startswith("_")):
        return "/proposals/" + quote(parts[2])
    if parts[0] == "lab" and (len(parts) == 2 or (len(parts) == 3 and parts[2] == "PROGRESS.md")):
        return "/work/" + quote(parts[1])
    return "/file/" + quote(rel)


def ui_link(href: str, base: str = "") -> str | None:
    """Where a link in a Markdown file goes in the UI; None shows the text without a link.

    base is the folder of the file the link is in, relative to the project root."""
    if re.match(r"(?i)https?://", href):
        return href
    if re.match(r"(?i)[a-z][a-z0-9+.-]*:", href) or href.startswith(("/", "\\", "#")):
        return None                       # javascript:, file:, C:\..., absolute paths, anchors
    path = unquote(href.partition("#")[0]).replace("\\", "/")
    rel = posixpath.normpath(posixpath.join(base, path))
    if rel in (".", "..") or rel.startswith("../"):
        return None
    return route_for(rel)


def _emph(s: str) -> str:
    """Bold and italics, in text that is already escaped."""
    s = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])", r"<em>\1</em>", s)
    return re.sub(r"(?<!\w)_(?=\S)(.+?)(?<=\S)_(?!\w)", r"<em>\1</em>", s)


def _spans(text: str) -> str:
    out = []
    for part in re.split(r"(`[^`\n]+`)", text):
        if len(part) > 1 and part[0] == part[-1] == "`":
            out.append(f"<code>{esc(part[1:-1])}</code>")
        else:
            out.append(_emph(esc(part)))
    return "".join(out)


def inline(text: str, base: str = "") -> str:
    out, pos = [], 0
    for m in LINK_RE.finditer(text):
        out.append(_spans(text[pos:m.start()]))
        label, href = _spans(m.group(1)), ui_link(m.group(2), base)
        if href is None:
            out.append(label)
        else:
            ext = ' target="_blank" rel="noopener noreferrer"' if href.startswith("http") else ""
            out.append(f'<a href="{esc(href)}"{ext}>{label}</a>')
        pos = m.end()
    out.append(_spans(text[pos:]))
    return "".join(out)


def _li(text: str, base: str) -> str:
    m = re.match(r"\[([ xX])\]\s+(.*)", text)
    if m:
        box = '<input type="checkbox" disabled' + (" checked" if m.group(1) != " " else "") + ">"
        return f'<li class="task">{box} {inline(m.group(2), base)}</li>'
    return f"<li>{inline(text, base)}</li>"


def _list(items: list, i: int, base: str) -> tuple[str, int]:
    """items: [indent, ordered, marker, text]. Renders one level starting at items[i]."""
    indent, ordered = items[i][0], items[i][1]
    tag, start = ("ol", int(re.match(r"\d+", items[i][2]).group())) if ordered else ("ul", 1)
    parts = [f"<{tag}" + (f' start="{start}"' if start != 1 else "") + ">"]
    while i < len(items) and items[i][0] >= indent:
        if items[i][0] == indent and items[i][1] != ordered:
            break                                    # bullets <-> numbers: a new list starts
        if items[i][0] > indent:
            sub, i = _list(items, i, base)
            if parts[-1].endswith("</li>"):
                parts[-1] = parts[-1][:-5] + sub + "</li>"
            else:
                parts.append(f"<li>{sub}</li>")
            continue
        parts.append(_li(items[i][3], base))
        i += 1
    parts.append(f"</{tag}>")
    return "".join(parts), i


def _cells(row: str) -> list[str]:
    row = row.strip()
    row = row[1:] if row.startswith("|") else row
    row = row[:-1] if row.endswith("|") else row
    return [c.strip() for c in re.split(r"(?<!\\)\|", row)]


def md(text: str, base: str = "") -> str:
    """A small Markdown renderer for the files this project writes: headings, paragraphs, "Name:
    value" field lines, lists with checkboxes, tables, code blocks and quotes. Everything is escaped,
    so no HTML from a file ever reaches the page."""
    lines = text.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    para: list[str] = []

    def flush() -> None:
        if not para:
            return
        if all(FIELD_RE.match(p) for p in para):
            rows = "".join(f"<div><dt>{esc(k)}</dt><dd>{inline(v.strip(), base)}</dd></div>"
                           for k, _, v in (p.partition(":") for p in para))
            out.append(f'<dl class="fields">{rows}</dl>')
        else:
            out.append("<p>" + inline(" ".join(para), base) + "</p>")
        para.clear()

    i = 0
    while i < len(lines):
        raw, s = lines[i], lines[i].strip()
        if s.startswith("```"):
            flush()
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            out.append("<pre><code>" + esc("\n".join(lines[i + 1:j])) + "</code></pre>")
            i = j + 1
            continue
        if not s:
            flush()
            i += 1
            continue
        head = HEAD_RE.match(s)
        if head and not raw.startswith("    "):
            flush()
            n, words = len(head.group(1)), re.sub(r"\s+#+\s*$", "", head.group(2))
            out.append(f"<h{n}>{inline(words, base)}</h{n}>")
            i += 1
            continue
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", s):
            flush()
            out.append("<hr>")
            i += 1
            continue
        if s.startswith("|") and i + 1 < len(lines) and TABLE_SEP_RE.match(lines[i + 1].strip()):
            flush()
            j = i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                j += 1
            th = "".join(f"<th>{inline(c, base)}</th>" for c in _cells(raw))
            rows = "".join("<tr>" + "".join(f"<td>{inline(c, base)}</td>" for c in _cells(r)) + "</tr>"
                           for r in lines[i + 2:j])
            out.append(f'<div class="table"><table><thead><tr>{th}</tr></thead><tbody>{rows}</tbody></table></div>')
            i = j
            continue
        if s.startswith(">"):
            flush()
            j, quoted = i, []
            while j < len(lines) and lines[j].strip().startswith(">"):
                quoted.append(re.sub(r"^\s*>\s?", "", lines[j]))
                j += 1
            out.append("<blockquote>" + md("\n".join(quoted), base) + "</blockquote>")
            i = j
            continue
        if LIST_RE.match(raw):
            flush()
            items: list = []
            j = i
            while j < len(lines):
                line = lines[j]
                if not line.strip():
                    k = j + 1
                    while k < len(lines) and not lines[k].strip():
                        k += 1
                    if k < len(lines) and (LIST_RE.match(lines[k]) or lines[k].startswith("  ")):
                        j = k
                        continue
                    break
                m = LIST_RE.match(line)
                if m:
                    items.append([len(m.group(1)), m.group(2)[0].isdigit(), m.group(2), m.group(3)])
                elif line.startswith(" "):
                    items[-1][3] += " " + line.strip()
                else:
                    break
                j += 1
            k = 0
            while k < len(items):
                html_list, k = _list(items, k, base)
                out.append(html_list)
            i = j
            continue
        para.append(s)
        i += 1
    flush()
    return "\n".join(out)


def split_head(text: str) -> tuple[str, dict, str]:
    """(title, fields, body): the "# title" line, the "Name: value" lines under it, and the rest
    from the first "## " heading on."""
    text = text.replace("\r\n", "\n")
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


# ---------- the edits the UI makes ----------

class EditError(Exception):
    """A change the UI refuses, with the reason shown on the page."""


ACTIONS = {"APPROVED": "approved", "REJECTED": "rejected", "REVISE": "asked for changes",
           "PROPOSED": "moved back to waiting"}


def today() -> str:
    return time.strftime("%Y-%m-%d")


def text_hash(text: str) -> str:
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()[:16]


def read_doc(path: Path) -> tuple[str, str]:
    """(text with \\n line ends, the file's own line end), so a save keeps the file's style."""
    raw = path.read_bytes().decode("utf-8")
    return raw.replace("\r\n", "\n"), "\r\n" if "\r\n" in raw else "\n"


def write_doc(path: Path, text: str, newline: str = "\n") -> None:
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(text.replace("\n", newline), encoding="utf-8", newline="")
        os.replace(tmp, path)
    except OSError as e:
        raise EditError(f"Couldn't save {path.name}: {e}") from e


def set_field(text: str, name: str, value: str) -> str:
    """Set the first "Name: value" line, or add one under the title."""
    line = f"{name}: {value}".rstrip()
    pattern = re.compile(rf"^{re.escape(name)}:[^\n]*$", re.MULTILINE)
    if pattern.search(text):
        return pattern.sub(lambda _: line, text, count=1)
    title = re.search(r"^# [^\n]*\n", text, re.MULTILINE)
    cut = title.end() if title else 0
    return text[:cut] + line + "\n" + text[cut:]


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
    bounds = section_bounds(text, heading)
    if bounds is None:
        first = re.search(r"^## ", text, re.MULTILINE)
        cut = first.start() if first else len(text)
        return (text[:cut].rstrip("\n") + f"\n\n## {heading}\n{block}\n"
                + ("\n" + text[cut:] if first else ""))
    start, end = bounds
    rest = text[end:]
    return text[:start] + text[start:end].rstrip("\n") + "\n" + block + "\n" + ("\n" + rest if rest else "")


def note_block(note: str, day: str, verb: str) -> str:
    """A dated list item; later lines are indented so they stay part of it."""
    lines = [line.strip() for line in note.strip().splitlines() if line.strip()]
    return "\n".join([f"- {day}, {verb}: {lines[0]}"] + [f"  {line}" for line in lines[1:]])


def decide_proposal(text: str, action: str, note: str, priority: str, day: str) -> str:
    """Set Status (and Priority), and add your note under "Your notes"."""
    if action not in ACTIONS:
        raise EditError("Unknown decision.")
    note, priority = note.strip(), priority.strip()
    if len(note) > MAX_TEXT:
        raise EditError(f"The note is too long (over {MAX_TEXT} characters).")
    if action == "REVISE" and not note:
        raise EditError("Write what should change: the revision works from your note.")
    if priority and not (priority.isdigit() and 1 <= int(priority) <= 99):
        raise EditError("Priority is a whole number from 1 (built first) to 99, or empty.")
    text = set_field(text, "Status", action)
    if priority:
        text = set_field(text, "Priority", str(int(priority)))
    if note:
        text = append_to_section(text, "Your notes", note_block(note, day, ACTIONS[action]))
    return text


def add_idea(text: str, idea: str, project: str = "", projects=()) -> str:
    """Add "- idea" at the end of the "## Your ideas" section of inbox.md."""
    idea = " ".join(idea.split())
    if not idea:
        raise EditError("Write the idea first.")
    if len(idea) > MAX_TEXT:
        raise EditError(f"That's too long for one idea (over {MAX_TEXT} characters).")
    if project:
        if project not in projects:
            raise EditError("Unknown project.")
        if f"`{project}`" not in idea:
            idea += f" (project `{project}`)"
    if idea in {line for _, line in parse_inbox(text)}:
        raise EditError("That idea is already in the inbox.")
    return append_to_section(text, "Your ideas", f"- {idea}")


def answer_question(text: str, answer: str, day: str) -> str:
    """Record your answer to a blocked item's question and make it active again.

    The question's heading becomes "Answered question (date)", so a later question isn't confused
    with this one, and the answer also goes under "Notes for the next run"."""
    answer = answer.strip()
    if not answer:
        raise EditError("Write your answer first.")
    if len(answer) > MAX_TEXT:
        raise EditError(f"The answer is too long (over {MAX_TEXT} characters).")
    if parse_progress(text).state != "BLOCKED":
        raise EditError("This item isn't waiting for an answer any more.")
    bounds = section_bounds(text, "Question for you")
    if bounds:
        start, end = bounds
        quoted = "\n".join(f"> {line}" if line.strip() else ">" for line in answer.splitlines())
        section = re.sub(r"^## Question for you[^\n]*", f"## Answered question ({day})",
                         text[start:end].rstrip("\n"), count=1, flags=re.IGNORECASE)
        rest = text[end:]
        text = text[:start] + section + f"\n\n**Your answer:**\n\n{quoted}\n" + ("\n" + rest if rest else "")
    text = append_to_section(text, "Notes for the next run",
                             f"- {day}: the user answered the blocked question: {' '.join(answer.split())}")
    return set_field(text, "State", "ACTIVE")


# ---------- where the data comes from ----------

def launch_run(args: list[str]) -> None:
    """Start idle_runner.py in the background, detached and windowless.

    ["--force", "--only", kind, "--target", name]: one manual run ("Do it now"). Like `--force` from
    a terminal it skips the spend-zone, idle and weekly-pace gates, but still keeps the 5-hour window
    under the wrap-up point and the week under its ceiling.
    PASS: an ordinary scheduler pass, which starts "build the whole project" work right away."""
    exe = Path(python_exe()).with_name("pythonw.exe")
    exe = exe if exe.exists() else Path(python_exe())
    subprocess.Popen([str(exe), str(RUNNER / "idle_runner.py"), *args],
                     cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True,
                     creationflags=0x00000008 | 0x00000200 | NOWIN)   # DETACHED, NEW_PROCESS_GROUP


def one_run(kind: str, target: str) -> list[str]:
    return ["--force", "--only", kind, "--target", target]


PASS = ["--soon", "ui"]   # a scheduler pass started now, not by the 15-minute task (recorded as such)


@dataclass
class Site:
    """The project folder the UI shows. Tests point it at a temporary copy."""
    root: Path = ROOT
    problems: Callable | None = None      # (st, runs) -> list of Markdown lines for "Needs you"
    activity: Callable | None = None      # () -> your last Claude Code activity (epoch) or None
    launch: Callable | None = None        # (idle_runner arguments) -> None: starts a run
    token: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    launched: float = 0.0                 # when the last "Do it now" run was started

    def __post_init__(self):
        self.root = Path(self.root)
        self.problems = self.problems or idle_runner.status_problems
        self.activity = self.activity or claude_run.last_activity
        self.launch = self.launch or launch_run

    ideas = property(lambda self: self.root / "ideas")
    proposals = property(lambda self: self.root / "ideas" / "proposals")
    inbox = property(lambda self: self.root / "ideas" / "inbox.md")
    lab = property(lambda self: self.root / "lab")
    state_dir = property(lambda self: self.root / "state")
    logs = property(lambda self: self.root / "logs")
    pause = property(lambda self: self.root / "PAUSE")
    projects_file = property(lambda self: self.root / "projects.toml")

    def config(self) -> dict:
        return apply_settings(load_config(self.root / "config.toml"), settings(self))

    def state(self) -> dict:
        s = self.state_dir
        return {"meta": read_json(s / "meta.json", {}), "attempts": read_json(s / "attempts.json", {}),
                "inbox_map": read_json(s / "inbox.json", {}), "runs": read_json(s / "runs.json", []),
                "seen": read_json(s / "proposals.json", {}),
                "last_decision": read_json(s / "last_decision.json", None),
                "reading": from_dict(read_json(s / "usage.json", None)),
                "lock": read_json(s / "lock.json", None)}


def run_in_progress(st: dict) -> dict | None:
    info = st.get("lock")
    try:
        if info and time.time() - float(info.get("started", 0)) < 3 * 3600 \
                and idle_runner.pid_alive(int(info.get("pid", 0))):
            return info
    except (TypeError, ValueError):
        pass
    return None


def busy(site: Site, st: dict) -> bool:
    """A run is working, or a "Do it now" run was started moments ago and hasn't locked yet."""
    return bool(run_in_progress(st)) or time.time() - site.launched < 20


RUNNABLE = ("revise", "propose", "execute")       # what "Do it now" may start
DO_LABELS = {"revise": "Revise it now", "propose": "Write this proposal now", "execute": "Do it now"}
KIND_NAMES = {"revise": "Revision", "propose": "Next proposal", "execute": "Next build step"}


def keep_going(site: Site) -> dict:
    """Items you asked to build whole: {slug: {"since": epoch}} (idle_runner.KEEP_GOING)."""
    data = read_json(site.state_dir / "keep_going.json", {})
    return data if isinstance(data, dict) else {}


def set_keep_going(site: Site, slug: str, on: bool) -> None:
    data = keep_going(site)
    if on:
        data.setdefault(slug, {"since": time.time()})
    else:
        data.pop(slug, None)
    write_json(site.state_dir / "keep_going.json", data)


def next_tasks(site: Site, cfg: dict, st: dict) -> list:
    """The tasks the scheduler would pick next, in its own order (tasks.plan_tasks), limited to the
    kinds "Do it now" offers. Audits are left to idle runs."""
    tasks = plan_tasks(load_inbox(site.inbox), load_proposals(site.proposals), st["inbox_map"], st["attempts"],
                       st["meta"].get("last_suggestion"), cfg, time.time(), items=lab.load_items(site.lab),
                       seen=st["seen"], projects=[], keep_going=set(keep_going(site)))
    return [t for t in tasks if t.kind in RUNNABLE]


def target_of(task) -> str:
    """The --target that names this task: its lab item, proposal file or inbox line."""
    key = {"execute": "slug", "revise": "proposal", "propose": "line"}[task.kind]
    return str(task.data.get(key, ""))


def recent_checks(logs: Path, n: int = 8) -> list[str]:
    """The scheduler's last n decisions from logs\\<day>\\decisions.log, newest first."""
    lines: list[str] = []
    for day in sorted((p for p in logs.glob("????-??-??") if p.is_dir()), reverse=True)[:3]:
        try:
            got = (day / "decisions.log").read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        lines = [f"{day.name[5:]} {line}" for line in got if line.strip()] + lines
        if len(lines) >= n:
            break
    return list(reversed(lines[-n:]))


def resolve_file(site: Site, rel: str) -> Path | None:
    """A file or folder the viewer may show: under ideas\\ or lab\\, or one of the root docs."""
    parts = [p for p in rel.replace("\\", "/").split("/") if p]
    if not parts or any(p in (".", "..") or p.lower().startswith(".git") or ":" in p for p in parts):
        return None
    if not (parts[0] in BROWSABLE or (len(parts) == 1 and parts[0] in DOCS)):
        return None
    root = site.root.resolve()
    path = root.joinpath(*parts).resolve()
    if not path.is_relative_to(root) or not path.exists():
        return None
    return path


def valid_proposal(site: Site, name: str) -> Path | None:
    if not re.fullmatch(r"[\w.\-]+\.md", name) or name.startswith(("_", ".")):
        return None
    path = site.proposals / name
    return path if path.is_file() else None


def valid_item(site: Site, slug: str) -> Path | None:
    if not re.fullmatch(r"[\w.\-]+", slug) or not slug.strip("."):
        return None
    item_dir = site.lab / slug
    return item_dir if (item_dir / "item.json").is_file() else None


# ---------- attachments ----------

@dataclass
class AttachPlace:
    """Where an idea's, a proposal's or a work item's attachments live, and what may change there."""
    kind: str                  # "idea", "proposal" or "work"
    key: str                   # the idea's key, the proposal's file name or the item's slug
    folder: Path
    page: str                  # the page they belong to
    label: str                 # its title, for the way back
    shown: str                 # the folder relative to the root, for links
    use: str                   # who reads them
    item_dir: Path | None = None   # planned work: additions wait for Claude and you to agree
    closed: str = ""           # an ERRORS key when nothing may change here

    here = property(lambda self: f"/attach/{self.kind}/{quote(self.key)}")


def attach_place(site: Site, kind: str, key: str) -> AttachPlace | None:
    """Attachments follow the idea: an inbox idea's go to its proposal when it's written, and a
    proposal's to its work item when building starts."""
    if kind == "idea":
        if not re.fullmatch(r"idea-[0-9a-f]{10}", key):
            return None
        inbox_map = read_json(site.state_dir / "inbox.json", {})
        for _, line in load_inbox(site.inbox):
            if attachments.idea_key(line) != key:
                continue
            entry = inbox_map.get(line) if isinstance(inbox_map, dict) else None
            name = entry.get("proposal") if isinstance(entry, dict) else None
            if name and valid_proposal(site, name):
                return attach_place(site, "proposal", name)
            return AttachPlace("idea", key, site.ideas / ATTACH / key, "/ideas", "Ideas", f"ideas/{ATTACH}/{key}",
                               "The run that turns this idea into a proposal reads them, with your comments, and "
                               "they stay with it after that.")
        return None
    if kind == "proposal":
        path = valid_proposal(site, key)
        if path is None:
            return None
        if valid_item(site, key[:-3]):                # being built: they're with the work now
            return attach_place(site, "work", key[:-3])
        p = parse_proposal(key, read_doc(path)[0])
        use = {"PROPOSED": "To have the proposal rewritten with them, press “Ask for changes” on it and say what "
                           "to take from them. If you approve it, planning reads them too.",
               "REVISE": "The run that revises the proposal reads them, with your comments, and so does planning "
                         "once you approve it.",
               "APPROVED": "Planning reads them, with your comments, when it starts.",
               }.get(p.status, "They stay with the proposal in case you change your decision.")
        return AttachPlace("proposal", key, site.ideas / ATTACH / key[:-3], f"/proposals/{quote(key)}", p.title,
                           f"ideas/{ATTACH}/{key[:-3]}", use)
    item_dir = valid_item(site, key) if kind == "work" else None
    if item_dir is None:
        return None
    proposal = item_dir / "PROPOSAL.md"
    title = parse_proposal(proposal.name, read_doc(proposal)[0]).title if proposal.exists() else key
    progress = item_dir / "PROGRESS.md"
    done = progress.exists() and parse_progress(read_doc(progress)[0]).state == "DONE"
    planned = (item_dir / "PLAN.md").exists()
    use = ("Files you add now pause building: the next run checks how they fit what's built and the plan and "
           "answers you under “Guide book” on the work page, and the plan changes only once you agree. Files "
           "that are part of the agreed plan stay as they are." if planned else
           "Planning reads them, with your comments.")
    return AttachPlace("work", key, item_dir / ATTACH, f"/work/{quote(key)}", title, f"lab/{key}/{ATTACH}", use,
                       item_dir=item_dir if planned else None, closed="attach_done" if done else "")


def refused_sources(site: Site) -> list[tuple[str, Path]]:
    """Folders that can't be copied in: the scheduler's own, and every registered project (read
    where it is, under its own privacy rules, by choosing it for an idea)."""
    out = [("_claude", site.root), ("_claude", ROOT)]
    for name, p in load_projects(site.projects_file).items():
        if p.get("path"):
            out.append((name, Path(p["path"])))
    return out


def attach_action(site: Site, place: AttachPlace, form: dict, files: list) -> str:
    """One change from the attachments page, under EDIT_LOCK. Returns the query for the page."""
    action, note, name = form.get("action", ""), form.get("note", "").strip(), form.get("name", "")
    try:
        if place.closed:
            raise AttachError(place.closed)
        if action in ("upload", "folder"):
            if place.item_dir and lab.guide_state(place.item_dir) == "apply":
                raise AttachError("attach_apply")
            if not note:
                raise AttachError("attach_note")
            if len(note) > MAX_TEXT:
                raise AttachError("attach_long")
            if action == "upload":
                names = attachments.add_files(place.folder, [(f, d) for field_, f, d in files if field_ == "files"],
                                              note, today())
            else:
                src = Path(form.get("path", "").strip().strip('"').strip()).expanduser()
                if not src.is_absolute():
                    raise AttachError("attach_path")
                names = [attachments.copy_source(place.folder, src, note, refused_sources(site), today())]
            if place.item_dir:
                lab.attach_pending(place.item_dir, names, today())
                return "done=attached_review"
            return f"done=attached_{place.kind}"
        if place.item_dir and name not in lab.pending_attachments(place.item_dir):
            raise AttachError("attach_locked" if any(e["name"] == name for e in attachments.load(place.folder))
                              else "attach_gone")
        if action == "note":
            if not note:
                raise AttachError("attach_note")
            if len(note) > MAX_TEXT:
                raise AttachError("attach_long")
            return "done=attach_noted" if attachments.set_note(place.folder, name, note) else "err=attach_gone"
        if action == "remove":
            if not attachments.remove(place.folder, name):
                return "err=attach_gone"
            if place.item_dir:
                lab.unattach_pending(place.item_dir, name)
            return "done=attach_removed"
    except AttachError as e:
        return f"err={e}"
    return "err=attach_gone"


def parse_multipart(body: bytes, ctype: str) -> tuple[dict, list[tuple[str, str, bytes]]]:
    """A multipart/form-data body (Python 3.13 has no cgi module): its fields, and its files as
    [(field, filename, data)]. File inputs left empty are dropped."""
    m = re.search(r'boundary=(?:"([^"]+)"|([^;\s]+))', ctype, re.IGNORECASE)
    if not m:
        return {}, []
    delimiter = b"--" + (m.group(1) or m.group(2)).encode("latin-1")
    form: dict = {}
    files: list[tuple[str, str, bytes]] = []
    for part in body.split(delimiter)[1:]:
        if part.startswith(b"--"):                     # the closing delimiter
            break
        head, sep, data = part.removeprefix(b"\r\n").partition(b"\r\n\r\n")
        if not sep:
            continue
        data = data.removesuffix(b"\r\n")
        disposition = re.search(r"(?im)^content-disposition:(.*)$", head.decode("utf-8", "replace"))
        name = re.search(r'\bname="([^"]*)"', disposition.group(1)) if disposition else None
        if not name:
            continue
        filename = re.search(r'\bfilename="([^"]*)"', disposition.group(1))
        if filename is None:
            form.setdefault(name.group(1), data.decode("utf-8", "replace"))
        elif filename.group(1):
            files.append((name.group(1), filename.group(1), data))
    return form, files


# ---------- page pieces ----------

LABELS = {"PROPOSED": "waiting for you", "APPROVED": "approved", "REVISE": "being revised",
          "REJECTED": "rejected", "ACTIVE": "in progress", "BLOCKED": "needs your answer",
          "DONE": "finished", "SETUP": "not planned yet"}
NOTICES = {
    "APPROVED": "Approved. Idle runs start building it when there's room before a reset.",
    "REJECTED": "Rejected. Future proposals learn from your reason.",
    "REVISE": "Sent back for changes. An idle run rewrites it from your notes (see below for when), then it "
              "comes back to you.",
    "PROPOSED": "Moved back to waiting for your review.",
    "idea": "Added to your ideas. An idle run turns it into a proposal. To give it files (your code, a picture "
            "of the screen you want), use “📎 attach files” under it.",
    "attached_idea": "Attached. The run that writes this idea's proposal reads it, with your comment.",
    "attached_proposal": "Attached. A revision reads it (press “Ask for changes” on the proposal and say what to "
                         "take from it), and so does planning once the proposal is approved.",
    "attached_work": "Attached. Planning reads it, with your comment.",
    "attached_review": "Attached, and building is paused: the next run checks how it fits what's built and the "
                       "plan, and answers you under “Guide book” on the work page. The plan changes only once "
                       "you agree.",
    "attach_noted": "Comment saved.",
    "attach_removed": "Removed.",
    "answer": "Answer saved, and the item is active again. The next idle run continues from it.",
    "answer_now": "Answer saved. The build continues right now from where it stopped.",
    "guide_approved": "Guide book approved. Building continues when the limits allow.",
    "guide_saved": "Your change is saved and building is paused. The next run checks it against what's built and "
                   "the plan, and answers you on this page.",
    "guide_same": "Saved. Nothing differs from the agreed guide book, so nothing changes.",
    "guide_replied": "Reply sent. The next run answers it on this page.",
    "guide_agreed": "Agreed. The next run changes the plan to match the guide book, then building continues.",
    "guide_undone": "Your edit is undone: the guide book is back to the agreed version.",
    "windows_on_now": "On, and the scheduler is checking right now, so a waiting whole-project build can start "
                      "a new 5-hour window if it needs one.",
    "paused": "Paused. No idle runs start until you resume.",
    "paused_running": "Paused. The step that was running is wrapping up now (it saves where it stopped); "
                      "nothing new starts until you resume.",
    "resumed": "Resumed. A run is already working; the scheduler goes on from there.",
    "resumed_now": "Resumed. The scheduler is checking right now and starts whatever is due.",
    "started": "Started. It usually takes 2 to 10 minutes; the side panel shows it under Now.",
    "about": "Saved. The next proposal reads it.",
    "building": "Building the whole project. Steps follow one after another until it's finished, it has a "
                "question for you, or you press Stop.",
    "queued": "Building the whole project. It starts as soon as the run that's working now has finished.",
    "stopped": "Stopped. A step that's already running finishes; no new step starts until you continue.",
    "council_on": "Gemini review on: Gemini reviews the plan, then Claude revises it, before the next step.",
    "council_off": "Gemini review off.",
    "council_accept": "OK: the plan goes to Gemini at the next run, with the flagged items as they are.",
    "council_retry": "The review will be tried again at the next run.",
    "council_skip": "Review skipped: building goes on with the plan as it is.",
    "windows_on": "On: whole-project builds may now start a new 5-hour window when none is active.",
    "windows_off": "Off: whole-project builds now wait for a 5-hour window you started.",
    "night_hours": "Saved: the night choice now applies between the new hours.",
    "top_90": "Saved: the weekly pace line now ends at 90%, so the last 10% of the week is kept for you.",
    "top_98": "Saved: the weekly pace line now ends at 98%, so idle runs may use nearly all of the week.",
    "top_98_now": "Saved: the weekly pace line now ends at 98%, so idle runs may use nearly all of the week. "
                  "The scheduler is checking right now, so a build that was waiting at the old line goes on.",
    "APPROVED_plan": "Approved, and planning has started. When the steps are ready (In development), choose to build "
                     "the whole project or one step at a time.",
    "APPROVED_all": "Approved, and building the whole project has started.",
    "APPROVED_queued": "Approved. Building the whole project starts as soon as the run that's working now "
                       "has finished.",
    "APPROVED_busy": "Approved. A run is working right now, so planning didn't start; press “Plan only” on "
                     "this page when it has finished.",
}
# The window-size choices, for the day ("cap_80") and the night ("night_cap_80"); "_now" when the
# change started a pass at once.
CAP_NOTICES = {
    "cap_30": "normal: in a window a whole-project build started, idle runs stop at 30%.",
    "cap_80": "turbo: in a window a whole-project build started, idle runs now go up to 80%.",
    "cap_100": "max: in a window a whole-project build started, idle runs now use all of it (they save their "
               "work at 97%).",
    "week_on": "max + the whole week: until the weekly reset, idle runs may use all of a window a build "
               "started and the rest of the week up to 98%, without the pace line. Then it switches itself off.",
}
for _key, _text in CAP_NOTICES.items():
    for _prefix, _when in (("", "By day"), ("night_", "At night")):
        NOTICES[_prefix + _key] = f"{_when}, {_text}"
        NOTICES[_prefix + _key + "_now"] = (f"{_when}, {_text} The scheduler is checking right now, so a build "
                                            "that was waiting at the old limit goes on.")

ERRORS = {
    "night_hours": "Those night hours weren't valid (two different times, like 23:00 and 08:00). Nothing changed.",
    "stale": "That page was opened before the UI restarted, so nothing changed. Try again.",
    "busy": "A run is already working. Nothing new was started; try again when it has finished.",
    "no_week": "There's no weekly reading yet, so the weekly reset isn't known and “the whole week” wasn't "
               "turned on. Try again after the next check.",
    "gone": "That task isn't next any more (it may have just run, or something else comes first). Nothing "
            "was started.",
    "notapproved": "Only an approved proposal can be built. Nothing was started.",
    "strict": "This works on a strict-privacy project, so its plan is never sent to Gemini.",
    "attach_none": "Choose at least one file first. Nothing was attached.",
    "attach_big": "Too large: one upload may hold up to 30 MB, and one file up to 20 MB. Nothing was attached. "
                  "For a bigger app, copy its folder from this PC instead (dependencies and build output are "
                  "skipped).",
    "attach_note": "Write a comment: what it is and what Claude should take from it. Nothing was saved.",
    "attach_long": f"That comment is too long (over {MAX_TEXT} characters). Nothing was saved.",
    "attach_path": "That path wasn't found. Paste the full path of a folder or file on this PC, like "
                   "C:\\Users\\you\\code\\my-app. Nothing was copied.",
    "attach_broad": "That's a whole drive or your whole user folder. Choose the folder of one app instead.",
    "attach_project": "That folder is, contains or is inside one of your registered projects (Projects tab). "
                      "Runs read those where they are, under their own privacy rules, so they can't be copied. "
                      "To use one, choose it under “About one of your projects?” when you add an idea.",
    "attach_scheduler": "That's the scheduler's own folder, which can't be attached.",
    "attach_secret": "That file looks like it holds keys or passwords, so it wasn't copied.",
    "attach_limits": "That folder is too big, even without dependencies and build output (up to 3,000 files and "
                     "50 MB). Choose a smaller part of it, such as its src folder. Nothing was copied.",
    "attach_empty": "Nothing in that folder could be copied: it held only dependencies, build output, "
                    "binaries, big files or files that look like secrets.",
    "attach_locked": "That file is part of the agreed plan, so it stays as it is. To change what the build does "
                     "with it, edit the guide book, or attach a new file with your comment.",
    "attach_apply": "The plan is being changed to match what you agreed right now. Attach your files after that "
                    "run has finished.",
    "attach_done": "This work is finished, so its attachments can't change any more.",
    "attach_gone": "That attachment isn't there any more. Nothing changed.",
}
STALE = ("This page was opened before the UI restarted, so nothing was saved. "
         "Your text is kept below: send it again.")


@dataclass
class View:
    title: str
    body: str
    active: str = ""
    status: int = 200
    refresh: int = 0


def hm(ts: float | None) -> str:
    return local(ts, "%H:%M")


def badge(status: str | None) -> str:
    s = (status or "SETUP").upper()
    return f'<span class="badge s-{esc(s.lower())}">{esc(LABELS.get(s, s.lower()))}</span>'


def card(title: str, inner: str, cls: str = "") -> str:
    return f'<section class="card {cls}">' + (f"<h2>{title}</h2>" if title else "") + inner + "</section>"


def error_box(error: str) -> str:
    return f'<div class="banner bad">{esc(error)}</div>' if error else ""


def meter(value: float, marks=()) -> str:
    v = max(0.0, min(100.0, float(value)))
    level = "bad" if v >= 85 else "warn" if v >= 60 else ""
    ticks = "".join(f'<i style="left:{max(0.0, min(100.0, x)):.1f}%" title="{esc(label)}"></i>'
                    for x, label in marks)
    return f'<div class="meter"><b class="{level}" style="width:{v:.1f}%"></b>{ticks}</div>'


def hidden(site: Site, **values: str) -> str:
    values = {"t": site.token, **values}
    return "".join(f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">' for k, v in values.items())


def run_button(site: Site, task, here: str, label: str = "") -> str:
    """A "Do it now" button for one task the scheduler would pick next."""
    return (f'<form method="post" action="/run" class="do">{hidden(site, kind=task.kind, target=target_of(task), back=here)}'
            f'<button class="btn main">{esc(label or DO_LABELS[task.kind])}</button> '
            f'<span class="muted small">about {task.cost:g}% of your 5-hour window</span></form>')


DO_NOTE = ("“Do it now” runs the task straight away instead of waiting for the last hour before the reset. "
           "It uses your current 5-hour window (or starts one), even while you're using Claude, but still "
           "stops at the usual limits.")


def task_for(tasks: list, kind: str, **data: str):
    return next((t for t in tasks if t.kind == kind and all(t.data.get(k) == v for k, v in data.items())), None)


def whole_note(cfg: dict) -> str:
    q = cfg["quota"]
    return ("“Build the whole project” goes on step after step, at any time of day and even while you use "
            f"Claude, until it's finished, it has a question for you, or you press Stop. It stops at "
            f"{q['wrap_up_at']}% of a 5-hour window you started ({q['own_window_cap']}% of one it started itself) "
            + ("and stays under the weekly pace line. " if q.get("weekly_pace", True) else
               f"and under {q['weekly_ceiling']}% of the week (“the whole week” is on). ")
            + "Whether it may start a new window when none is active, and how much of it it may use, are in "
            "Settings.")


def settings(site: Site) -> dict:
    """The UI's switches (idle_runner.SETTINGS): {"start_windows": bool, "own_window_cap": 30|80|100,
    "whole_week_until": epoch}."""
    data = read_json(site.state_dir / "settings.json", {})
    return data if isinstance(data, dict) else {}


def ago(seconds: float) -> str:
    return "just now" if seconds < 60 else f"{minutes(seconds)} ago"


def next_check(site: Site, now: float, running: bool = False) -> tuple[float | None, float | None]:
    """(when the 15-minute scheduled task last checked, when its next check is due). The task repeats
    on a fixed 15-minute grid. While its own pass is still running it skips its triggers, so during a
    run the next check is the next grid point. Otherwise a check more than 3 minutes late means the
    PC was asleep or the task is off, and None is returned for the next one."""
    checks = read_json(site.state_dir / "checks.json", {})
    checks = checks if isinstance(checks, dict) else {}
    last = checks.get("scheduled")
    if not isinstance(last, (int, float)):
        return None, None
    step = idle_runner.CHECK_MINUTES * 60
    next_grid = last + step * max(1, -(-(now - last) // step))
    if running:
        return last, next_grid
    due = last + step
    # A pass of the task (or one it chained) that ran past the due time made the task skip its
    # triggers until it ended: the next check is the first grid point after that.
    busy = checks.get("busy_until")
    if isinstance(busy, (int, float)) and busy > due:
        due = last + step * -(-(busy - last) // step)
    if now - due > 3 * 60:
        # A wake check since then (logon, unlock, wake from sleep) means the PC was asleep or off, not
        # that the task is off: the 15-minute checks go on from the next point of their grid.
        woke = checks.get("last_by") == "wake" and isinstance(checks.get("last"), (int, float)) \
            and checks["last"] > due
        return last, next_grid if woke else None
    return last, due


def checks_text(site: Site, now: float, running: bool = False) -> str:
    """For example "the last check was at 15:12 (7 min ago); the next is due at about 15:27 (in 8 min)"."""
    last, due = next_check(site, now, running)
    if last is None:
        return "no scheduled check is recorded yet"
    text = f"the last check was at {hm(last)} ({ago(now - last)})"
    checks = read_json(site.state_dir / "checks.json", {})
    woke = checks.get("last") if isinstance(checks, dict) and checks.get("last_by") == "wake" else None
    if isinstance(woke, (int, float)) and woke > last:
        text += (f", and an extra check ran at {hm(woke)} ({ago(now - woke)}) when you logged on, unlocked "
                 "or woke the PC")
    if due is None:
        return text + ("; the next one is overdue: the PC may have been asleep, or the scheduled task is "
                       "off (Settings, “How idle runs decide”)")
    return text + (f"; the next is due at about {hm(due)} (in {minutes(max(0, due - now))})" if due > now
                   else "; the next is due any moment now")


def resume_estimate(cfg: dict, reading, now: float, cost: float, own: bool) -> float | None:
    """Roughly when the limits that stop a whole-project step lift: the window's reset if the step
    doesn't fit in it, and the moment the weekly pace line passes current weekly usage."""
    q = cfg["quota"]
    five = reading.five_hour if reading else None
    seven = reading.seven_day if reading else None
    times = []
    if five and five.resets_at > now:
        limit = q["own_window_cap"] if own else q["wrap_up_at"]
        if five.util + cost > limit or five.resets_at - now < q["min_minutes_left"] * 60:
            times.append(five.resets_at)
    if seven and seven.resets_at > now:
        if seven.util >= q["weekly_ceiling"]:
            times.append(seven.resets_at)
        elif seven.util >= pace_line(q, seven.resets_at, now):
            times.append(pace_reaches(q, seven.resets_at, seven.util))
    return max(times) if times else None


def waiting_reason(site: Site, cfg: dict, st: dict, slug: str) -> str:
    """For a whole-project build: what it's doing or waiting for, in one or two sentences, using the
    scheduler's own decision (decide_all) on the current state."""
    now = time.time()
    if site.pause.exists():
        return "Waiting: you paused idle runs. Press “Paused: resume” in the side panel to continue."
    if busy(site, st):
        return "A step is running right now."
    task = task_for(next_tasks(site, cfg, st), "execute", slug=slug)
    if task is None:
        item_dir = valid_item(site, slug)
        progress_file = item_dir / "PROGRESS.md" if item_dir else None
        if progress_file and progress_file.exists() and parse_progress(read_doc(progress_file)[0]).state == "BLOCKED":
            return "Waiting for your answer to its question (below)."
        guide = lab.guide_state(item_dir) if item_dir and (item_dir / "PLAN.md").exists() else ""
        if guide == "unapproved":
            return "Waiting for you: read the guide book (below) and approve it, or edit it."
        if guide == "waiting_you":
            return "Waiting for you: Claude answered your change to the guide book (below)."
        review = ((lab.load_item(item_dir) or {}).get("council") or {}).get("state") if item_dir else None
        if review in ("warn", "blocked") and slug in council.wanted(site.lab):
            return ("Waiting for you: the privacy check flagged something before sending the plan to Gemini "
                    "(see “Gemini review of the plan” below).")
        failed = [k for k, n in st["attempts"].items()
                  if k.startswith(f"execute:{slug}:") and n >= cfg["runs"]["max_attempts"]]
        if failed:
            return "Waiting: a step failed twice and needs someone to look at it (logs in logs\\)."
        return ""
    own = idle_runner.is_own_window(st["reading"], st["meta"].get("own_windows", []), now)
    may_start = bool(settings(site).get("start_windows"))
    reading = replace(st["reading"], at=now) if st["reading"] else None    # judge by the latest numbers
    d = decide_all(Snapshot(now, reading, site.activity(), [task], may_start_window=may_start,
                            own_window=own), cfg)
    checks = checks_text(site, now)
    if d.action == "probe" and d.starts_window:
        return (f"Ready: the scheduler's next check starts a new 5-hour window for it and stops at "
                f"{cfg['quota']['own_window_cap']}% of that window. The scheduler checks every "
                f"{idle_runner.CHECK_MINUTES} minutes: {checks}.")
    if d.action != "skip":
        return (f"Ready: the scheduler's next check starts the next step. It checks every "
                f"{idle_runner.CHECK_MINUTES} minutes: {checks}.")
    whole = [r[len("whole project: "):] for r in d.reasons if r.startswith("whole project: ")]
    reason = "; ".join(whole or d.reasons)
    text = f"Waiting: {reason[:1].lower() + reason[1:]}."
    eta = resume_estimate(cfg, st["reading"], now, task.cost, own)
    five = st["reading"].five_hour if st["reading"] else None
    window_needed = not (five and five.resets_at > now) or (eta is not None and five and eta >= five.resets_at)
    when = local(eta, "%H:%M" if eta and eta - now < 20 * 3600 else "%a %H:%M") if eta else ""
    if window_needed and not may_start:
        text += (f" It continues after {when}, " if when else " It continues ") + \
            "the next time you use Claude (starting new windows is switched off)."
    elif when:
        text += f" It should continue at about {when}."
    return text


COUNCIL_NOTE = ("Sends the plan, the step list and the proposal's description (not your notes, files or data) "
                "to Google under your Google account, through the council's privacy check. Gemini's part uses "
                "Google's quota; Claude's revision afterwards costs about 6% of a 5-hour window.")


def privacy_of(site: Site, name: str) -> str:
    """The privacy setting of the registered project a proposal works on ("" for a new app)."""
    path = valid_proposal(site, name)
    if path is None:
        return ""
    projects = load_projects(site.projects_file)
    lives = lab.where_it_lives(read_doc(path)[0], projects)
    return str(projects.get(lives, {}).get("privacy", "")) if lives else ""


def council_card(site: Site, st: dict, name: str, here: str) -> str:
    """Gemini review of an approved item's plan: its state, and what you can do about it."""
    slug = name[:-3]
    if privacy_of(site, name) == "strict":
        return card("Gemini review of the plan", '<p class="muted">Not available: this works on a strict-privacy '
                                                 "project, so its plan is never sent anywhere.</p>")
    item_dir = valid_item(site, slug)
    item = (lab.load_item(item_dir) or {}) if item_dir else {}
    c = item.get("council") or {}
    state, on = c.get("state"), slug in council.wanted(site.lab)

    def button(action: str, label: str, style: str = "") -> str:
        return (f'<form method="post" action="/council" class="do">{hidden(site, slug=slug, action=action, back=here)}'
                f'<button class="btn {style}">{esc(label)}</button></form>')

    def files() -> str:
        links = [f'<a href="/file/lab/{quote(slug)}/{f}">{label}</a>' for f, label in
                 ((council.REVIEW, "Gemini's review"), (council.SYNTHESIS, "what changed (COUNCIL.md)"))
                 if item_dir and (item_dir / f).exists()]
        return f'<p class="small">{" · ".join(links)}</p>' if links else ""

    def findings() -> str:
        rows = "".join(f"<li>line {esc(f.get('line', '?'))}: <b>{esc(f.get('category', ''))}</b>: "
                       f"<code>{esc(str(f.get('excerpt', ''))[:120])}</code> ({esc(f.get('reason', ''))})</li>"
                       for f in c.get("findings", []))
        return f"<ul>{rows}</ul>" if rows else ""

    if not on and state not in ("done",):
        body = (f"<p><b>Off.</b> {esc(COUNCIL_NOTE)}</p>" + button("on", "Have Gemini review the plan", "main"))
    elif state == "warn":
        body = ("<p><b>Waiting for you.</b> Before sending, the privacy check flagged these. Nothing was sent. "
                "If every item is harmless, send it anyway; otherwise skip the review or edit PLAN.md "
                "and try again.</p>" + findings()
                + '<div class="build">' + button("accept", "Send anyway: I checked these", "warn")
                + button("retry", "Try again (after editing)") + button("skip", "Skip the review") + "</div>")
    elif state == "blocked":
        body = ("<p><b>Waiting for you.</b> The privacy check blocked sending, because of these. Nothing was "
                "sent. Edit PLAN.md to remove or generalise them, then try again, or skip the review.</p>"
                + findings() + '<div class="build">' + button("retry", "Try again (after editing)")
                + button("skip", "Skip the review") + "</div>")
    elif state == "reviewed":
        body = "<p><b>Gemini's review is in.</b> A Claude run revises the plan from it next.</p>" + files()
    elif state == "done":
        body = ("<p><b>Done.</b> Gemini reviewed the plan and Claude revised it.</p>" + files()
                + button("on" if not on else "retry", "Review the plan again"))
    elif state == "skipped":
        body = (f"<p><b>Skipped.</b> {esc(c.get('note', ''))}</p>" + files()
                + '<div class="build">' + button("retry", "Try again") + button("off", "Turn off") + "</div>")
    else:
        waiting = "as soon as the plan is written" if not (item_dir and (item_dir / "PLAN.md").exists()) \
            else "before the next step"
        failed = f" The last try failed: {esc(c.get('note', ''))[:300]}" if state == "failed" else ""
        body = (f"<p><b>On.</b> Gemini reviews the plan {waiting}, then Claude revises it.{failed}</p>"
                f'<p class="muted small">{esc(COUNCIL_NOTE)}</p>' + button("off", "Turn off"))
    return card("Gemini review of the plan", body)


CAP_LABELS = {30: ("Normal: 30%", "leaves 70% of that window for you"),
              80: ("Turbo: 80%", "leaves 20% for you"),
              100: ("Max: all of it", "runs save their work at 97% and stop by 99%; nothing is left for you "
                                      "until that window resets")}


def own_cap_choice(site: Site, period: str = "day") -> int:
    choice = period_settings(settings(site), period).get("own_window_cap")
    return choice if choice in CAP_CHOICES else 30


def period_hours(s: dict, period: str) -> str:
    start, end = night_hours(s)
    return f"{start}–{end}" if period == "night" else f"{end}–{start}"


def cap_row(site: Site, here: str, period: str, current: str) -> str:
    """The four choices for the day or the night (the user's request of 2026-12-05: 30 or 80% by day,
    max at night): normal, turbo, max, max + the whole week."""
    s = settings(site)
    chosen = period_settings(s, period)
    choice, week = own_cap_choice(site, period), whole_week_until(chosen)

    def button(label: str, active: bool, **fields: str) -> str:
        return (f'<form method="post" action="/settings" class="do">{hidden(site, **fields, period=period, back=here)}'
                f'<button class="btn {"main" if active else ""}"{" disabled" if active else ""}>'
                f'{esc(label)}{" ✓" if active else ""}</button></form>')

    buttons = "".join(button(label, n == choice and week is None, key="own_window_cap", value=str(n))
                      for n, (label, _) in CAP_LABELS.items())
    buttons += button("Max + the whole week", week is not None, key="whole_week", on="1")
    now_text = (f"Max + the whole week, until the weekly reset ({local(week, '%a %H:%M')}): all of a window it "
                f"started, no weekly pace line, and weekly usage up to {WHOLE_WEEK_CEILING}%. Then it switches "
                f"itself off and goes back to {CAP_LABELS[choice][0]}." if week is not None else
                f"{CAP_LABELS[choice][0]}, which {CAP_LABELS[choice][1]}.")
    follows = period == "night" and "night_own_window_cap" not in s and "night_whole_week_until" not in s
    name = "By day" if period == "day" else "At night"
    return (f"<p><b>{name} ({period_hours(s, period)}){' — now' if period == current else ''}:</b> "
            f"{esc(now_text)}{' (the same as by day until you pick one for the night)' if follows else ''}</p>"
            f'<div class="build">{buttons}</div>')


def windows_switch(site: Site, here: str) -> str:
    """Your switches: may whole-project builds start a new 5-hour window when none is active, and how
    much of such a window may they use by day and at night (normal 30%, turbo 80%, max 100%, max + the
    whole week)?"""
    q = site.config()["quota"]
    s = settings(site)
    on, cap = bool(s.get("start_windows")), q["own_window_cap"]
    start, end = night_hours(s)
    text = (f"<b>On.</b> When no 5-hour window is active (at night, for example), a whole-project build starts "
            f"one and uses at most {cap}% of it now. Turn it off on days you'll use Claude a lot." if on else
            "<b>Off.</b> Whole-project builds wait for a 5-hour window you started. Turn it on to let them "
            f"start one themselves (at night, for example), using at most {cap}% of it now.")
    hours = (f'<form method="post" action="/settings" class="do">{hidden(site, key="night_hours", back=here)}'
             f'Night is from <input type="time" name="start" value="{start}" required> to '
             f'<input type="time" name="end" value="{end}" required> '
             '<button class="btn">Save the hours</button></form>')
    return card("Whole-project builds may start a new 5-hour window",
                f"<p>{text}</p>"
                f'<form method="post" action="/settings" class="do">{hidden(site, key="start_windows", on="0" if on else "1", back=here)}'
                f'<button class="btn {"bad" if on else "ok"}">{"Turn off" if on else "Turn on"}</button></form>'
                "<p><b>How much of a window it started may it use?</b> One choice for the day and one for the "
                "night; the one for the time a run starts applies.</p>"
                + cap_row(site, here, "day", q.get("period", "day"))
                + cap_row(site, here, "night", q.get("period", "day"))
                + hours
                + '<p class="muted small">Only for windows a whole-project build started itself; in a window you '
                f"started, idle runs still stop at {q['wrap_up_at']}%. With the first three, the weekly pace line "
                "applies too, so a faster window can't spend the week faster than the pace line allows. “Max + the "
                "whole week” is for the days before the weekly reset: it lifts the pace line until that reset, "
                f"so idle runs may use what's left of the week (up to {WHOLE_WEEK_CEILING}%). To use it, also turn on "
                "the switch above and build a project whole. A window that runs from the night into the day "
                "gets the day's choice from then on.</p>")


def build_controls(site: Site, st: dict, name: str, here: str) -> str:
    """For an approved proposal: plan only / do one step / build the whole project, or Stop."""
    slug = name[:-3]
    item_dir = valid_item(site, slug)
    progress_file = item_dir / "PROGRESS.md" if item_dir else None
    progress = parse_progress(read_doc(progress_file)[0]) if progress_file and progress_file.exists() else None
    if progress and progress.state == "DONE":
        return ""
    def stop_or_go(on: str, style: str, label: str) -> str:
        return (f'<form method="post" action="/keep-going" class="do">{hidden(site, slug=slug, back=here, on=on)}'
                f'<button class="btn {style}">{esc(label)}</button></form>')

    if slug in keep_going(site):
        status = waiting_reason(site, site.config(), st, slug)
        return ('<div class="banner ok"><b>Building the whole project.</b> Steps follow one after another until '
                "it's finished, it has a question for you, or you press Stop.</div>"
                + (f"<p><b>Now:</b> {esc(status)}</p>" if status else "")
                + stop_or_go("0", "bad", "Stop after the current step"))
    out = [stop_or_go("1", "ok", "Build the rest" if progress else "Build the whole project")]
    if not busy(site, st):
        task = task_for(next_tasks(site, site.config(), st), "execute", slug=slug)
        if task:
            first, last = task.data["step"], task.data.get("last") or task.data["step"]
            steps = f"step {first:02d}" if last == first else f"steps {first:02d}–{last:02d}"
            label = {"plan": "Plan only", "outline": "Outline the plan now", "council": "Ask Gemini now",
                     "council_revise": "Revise the plan now", "report": "Write the final report now",
                     "group": "Group the steps for their briefs now",
                     "guide": "Write the guide book now", "guide_review": "Answer my guide change now",
                     "guide_apply": "Change the plan to match the guide now",
                     "brief": f"Write the brief for {steps} now"}.get(
                task.data["phase"], f"Do just step {first:02d}")
            out.append(run_button(site, task, here, label))
    return '<div class="build">' + "".join(out) + f'</div><p class="muted small">{esc(whole_note(site.config()))}</p>'


# ---------- the side panel: on every page, kept up to date by LIVE_JS ----------

CAP_SHORT = {30: "Normal", 80: "Turbo", 100: "Max"}
WEEK_ROWS = 8          # the side panel's weekly bar: this many percents above the open part, each with its time
MENU = (("/", "Home", "home"), ("/ideas", "Ideas", "ideas"), ("/proposals", "Proposals", "proposals"),
        ("/work", "In development", "work"), ("/projects", "Projects", "projects"))


def when_text(ts: float, now: float) -> str:
    """A time today as "18:40", on another day as "Wed 09:10"."""
    return hm(ts) if local(ts, "%Y-%m-%d") == local(now, "%Y-%m-%d") else local(ts, "%a %H:%M")


def five_mini(cfg: dict, reading, now: float, own: bool, activity: Callable = lambda: None) -> str:
    """The 5-hour window in a few lines: used, where idle runs stop, the reset, when runs may start.
    activity: () -> your last Claude Code activity, read only when no window is known to be active."""
    q = cfg["quota"]
    five = reading.five_hour if reading else None
    if not (five and five.resets_at > now):
        last = activity() if five else None
        text = (f"The last one ended {hm(five.resets_at)} and you've used Claude since, so a new one has probably "
                f"started. It's measured once you've been away {q['user_idle_minutes']} minutes."
                if last and last > five.resets_at else "One starts the next time you use Claude.")
        return f'<h3>5-hour window <b>none</b></h3><p class="small muted">{text}</p>'
    stop = q["own_window_cap"] if own else q["wrap_up_at"]
    start, end = five.resets_at - q["spend_zone_minutes"] * 60, five.resets_at - q["min_minutes_left"] * 60
    runs = ("a whole-project build started it" if own else "idle runs may start now" if start <= now < end
            else f"idle runs may start from {hm(start)}" if now < start else "too close to the reset for a run")
    return (f'<h3>5-hour window <b>{five.util:g}%</b></h3>' + meter(five.util, [(stop, f"idle runs stop at {stop}%")])
            + f'<p class="small muted">resets {hm(five.resets_at)} · runs stop at {stop}%<br>{runs}</p>')


def week_mini(cfg: dict, reading, now: float) -> str:
    """The week as a short vertical bar (the user's request of 2026-12-07: knowing when the next
    percentages open is the most useful thing on the page): used, open now, the next few percents
    with the time each opens, then the top of the line."""
    q = cfg["quota"]
    seven = reading.seven_day if reading else None
    if not (seven and seven.resets_at > now):
        return '<h3>This week <b>–</b></h3><p class="small muted">No weekly reading yet.</p>'
    ceiling, used = int(q["weekly_ceiling"]), float(seven.util)
    whole = not q.get("weekly_pace", True)
    pace = float(ceiling) if whole else pace_line(q, seven.resets_at, now)
    rows = [("used", f"<strong>{used:g}% used</strong>")]                    # from the bottom up
    if pace > used:
        a, b = int(used) + 1, int(pace)
        rows.append(("open", (f"{a}–{b}% open now" if b > a else f"{a}% open now" if b == a
                              else f"open now up to {pace:.1f}%") + (", the whole week" if whole else "")))
    first = int(max(used, pace)) + 1
    last = min(ceiling, first + WEEK_ROWS - 1)
    for p in range(first, last + 1):
        line = p == first and pace >= used
        rows.append(("pace" if line else "",
                     f"{p}% · {when_text(pace_reaches(q, seven.resets_at, p), now)}" + (" ← line" if line else "")))
    if first <= last < ceiling:
        if last < ceiling - 1:
            rows.append(("gap", "⋮"))
        rows.append(("", f"{ceiling}% · {when_text(line_end(q, seven.resets_at), now)}"))
    bar = "".join(f'<div class="{cls}"><b></b><span>{label}</span></div>' for cls, label in reversed(rows))
    notes = []
    if used >= ceiling:
        notes.append(f"At the top ({ceiling}%): idle runs wait for the reset.")
    elif used > pace:
        notes.append(f"Above the pace line: idle runs wait until "
                     f"{when_text(pace_reaches(q, seven.resets_at, used), now)}.")
    elif whole:
        notes.append("The whole week is on until the reset.")
    notes.append(f'resets {when_text(seven.resets_at, now)} · <a href="/settings#week">the week ›</a>')
    return (f'<h3>This week <b>{used:g}%</b></h3><div class="wm" title="Each row is one percent of the week">'
            f'{bar}</div><p class="small muted">{"<br>".join(notes)}</p>')


def choices_line(site: Site) -> str:
    """The day's and the night's window choice and the new-window switch, in one line (Settings has them)."""
    s = settings(site)

    def one(period: str) -> str:
        if whole_week_until(period_settings(s, period)) is not None:
            return "Max + week"
        return CAP_SHORT[own_cap_choice(site, period)]

    windows = "on" if s.get("start_windows") else "off"
    return (f'<p class="small"><a class="quiet" href="/settings" title="Change these in Settings">Day: {one("day")} · '
            f'Night: {one("night")}<br>Builds may start a window: {windows}</a></p>')


def run_view(site: Site, run: dict):
    """(what the run in progress is doing, from its live log: activity.Activity, and current_run.json),
    or None while the scheduler is still deciding or probing."""
    cur = read_json(site.state_dir / "current_run.json", None)
    if not isinstance(cur, dict) or float(cur.get("started", 0)) < float(run.get("started", 0)) - 5:
        return None
    return live.summarize(live.read_events(Path(str(cur.get("log", "")))), str(cur.get("cwd", ""))), cur


def now_mini(site: Site, st: dict, now: float) -> str:
    """What is running, in two lines, or when the next check is."""
    run = run_in_progress(st)
    if not run:
        if site.pause.exists():
            return '<h3>Now</h3><p class="small">Paused: no idle runs start.</p>'
        last, due = next_check(site, now)
        nxt = ("no check recorded yet" if last is None else
               "the next check is overdue: is the PC asleep?" if due is None else
               f"next check {hm(due)}" if due > now else "next check any moment")
        return f'<h3>Now</h3><p class="small">Nothing running · {nxt}</p>'
    task = str(run.get("task") or "An idle run")
    seen = run_view(site, run)
    if seen is None:
        line = "deciding what to do next"
    else:
        a, cur = seen
        running_for = now - float(cur["started"])
        if a.finished:
            line = "finishing"
        elif running_for - a.elapsed > QUIET_WARN:
            line = f'<span class="warnt">no sign of life for {minutes(running_for - a.elapsed)}</span>'
        elif a.thinking:
            line = f"thinking ({a.thinking:,} tokens)"
        elif a.actions:
            _, tool, target = a.actions[-1]
            line = f"{esc(tool)} <code>{esc(target[-40:])}</code>"
        else:
            line = "starting up"
        line += f" · {minutes(running_for)}"
    return (f'<h3>Now</h3><p class="small"><b>{esc(task[:100])}</b><br>{line}<br>'
            '<a href="/activity">Details ›</a></p>')


def pause_form(site: Site, here: str) -> str:
    paused = site.pause.exists()
    return (f'<form method="post" action="/pause" class="pause">{hidden(site, on="0" if paused else "1", back=here)}'
            + ('<button class="pill paused" title="Idle runs are paused">Paused: resume</button>' if paused else
               '<button class="pill" title="Stop idle runs from starting until you resume">Pause idle runs</button>')
            + "</form>")


def side_live(site: Site, here: str) -> str:
    """The part of the side panel that changes by itself: the budget, Now, and Pause."""
    cfg, st, now = site.config(), site.state(), time.time()
    own = idle_runner.is_own_window(st["reading"], st["meta"].get("own_windows", []), now)
    return ('<div class="sec">' + five_mini(cfg, st["reading"], now, own, site.activity) + "</div>"
            '<div class="sec">' + week_mini(cfg, st["reading"], now) + choices_line(site) + "</div>"
            '<div class="sec">' + now_mini(site, st, now) + pause_form(site, here) + "</div>")


def side_panel(site: Site, here: str, active: str) -> str:
    try:
        cfg, st = site.config(), site.state()
        proposals = load_proposals(site.proposals)
        needs = len(needs_list(site, cfg, st, proposals, idle_runner.work_items(proposals, site.lab)))
        waiting = sum(1 for p in proposals if p.status == "PROPOSED")
    except OSError:
        needs = waiting = 0
    counts = {"home": needs, "proposals": waiting}

    def link(href: str, label: str, key: str) -> str:
        n = counts.get(key)
        return (f'<a href="{href}"' + (' class="on"' if key == active else "") + f"><span>{label}</span>"
                + (f'<span class="count">{n}</span>' if n else "") + "</a>")

    menu = "".join(link(*m) for m in MENU)
    minor = link("/activity", "Activity", "activity") + link("/settings", "Settings", "settings")
    return (f'<a class="brand" href="/">💡 Idea thinkerer</a><nav class="menu">{menu}'
            f'<div class="minor">{minor}</div></nav>'
            '<div class="banner warn small offline-note">Not connected, so this page stopped updating. The app '
            "closes after 3 hours unused: start it again from the desktop shortcut.</div>"
            f'<div data-live="side">{side_live(site, here)}</div>')


# Keeps the parts of a page marked data-live up to date without reloading it, so nothing you are typing
# is lost (agreed 2026-12-07). It talks only to this app: the Content-Security-Policy allows nothing else.
LIVE_JS = """(function () {
  var parts = document.querySelectorAll("[data-live]");
  if (!parts.length) return;
  function typing(el) {
    var a = document.activeElement;
    return a && el.contains(a) && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName);
  }
  function tick() {
    if (document.hidden) return;
    parts.forEach(function (el) {
      if (typing(el)) return;
      fetch("/live/" + el.getAttribute("data-live") + "?here=" + encodeURIComponent(location.pathname),
            {cache: "no-store"})
        .then(function (r) { if (!r.ok) throw new Error(String(r.status)); return r.text(); })
        .then(function (html) {
          document.body.classList.remove("offline");
          if (html !== el._last) { el.innerHTML = html; el._last = html; }
        })
        .catch(function () { document.body.classList.add("offline"); });
    });
  }
  setInterval(tick, %d);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) tick(); });
})();
""" % (10 * 1000)


CSS = """
:root{--bg:#f5f6f8;--card:#fff;--text:#1c2230;--muted:#5f6878;--line:#e1e4ea;--accent:#2f56d0;
--accent-soft:#e7ecfb;--ok:#1d7a4c;--ok-soft:#e2f3e9;--warn:#985800;--warn-soft:#fcf0da;--bad:#b3261e;
--bad-soft:#fce8e6;--code:#eef0f4;--mark:#1c2230}
@media (prefers-color-scheme:dark){:root{--bg:#111419;--card:#1a1e26;--text:#e5e8ee;--muted:#9ba3b1;
--line:#2b313c;--accent:#86a0ff;--accent-soft:#222b44;--ok:#62c992;--ok-soft:#173025;--warn:#f0b65a;
--warn-soft:#342814;--bad:#ff8b80;--bad-soft:#3a1c1a;--code:#242933;--mark:#e5e8ee}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--accent)}
.app{display:grid;grid-template-columns:264px minmax(0,1fr);min-height:100vh}
aside.side{position:sticky;top:0;height:100vh;overflow-y:auto;background:var(--card);border-right:1px solid var(--line);padding:16px 14px 20px}
.brand{display:block;font-weight:700;font-size:16px;color:var(--text);text-decoration:none;padding:0 8px 12px;white-space:nowrap}
nav.menu{display:flex;flex-direction:column;gap:1px}
nav.menu a{display:flex;justify-content:space-between;align-items:center;color:var(--text);text-decoration:none;padding:6px 10px;border-radius:8px;white-space:nowrap}
nav.menu a.on,nav.menu a:hover{background:var(--accent-soft);color:var(--accent)}
nav.menu .minor{display:flex;gap:2px;margin-top:4px} nav.menu .minor a{color:var(--muted);font-size:14px}
.count{display:inline-block;background:var(--accent);color:#fff;border-radius:10px;padding:0 7px;font-size:12px;margin-left:5px;line-height:18px}
.side .sec{border-top:1px solid var(--line);margin-top:12px;padding:12px 8px 0}
.side h3{display:flex;justify-content:space-between;align-items:baseline;margin:0 0 4px;font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.side h3 b{font-size:16px;letter-spacing:0;color:var(--text)}
.side p{margin:4px 0} .side .meter{margin:6px 0}
.side code{font-size:12px} a.quiet{color:inherit;text-decoration:none} a.quiet:hover{color:var(--accent)}
.warnt{color:var(--warn);font-weight:600}
.wm{margin:8px 0 6px}
.wm>div{display:flex;align-items:center;gap:8px;min-height:15px;font-size:12px;line-height:14px;color:var(--muted)}
.wm>div>b{flex:0 0 26px;align-self:stretch;background:var(--code);border-bottom:1px solid var(--card)}
.wm>div.used{min-height:30px;color:var(--text)} .wm>div.used>b{background:var(--accent)}
.wm>div.open{min-height:20px;color:var(--ok)} .wm>div.open>b{background:var(--ok)}
.wm>div.pace{color:var(--text)} .wm>div.pace>b{box-shadow:inset 0 -3px 0 var(--warn)}
.wm>div.gap>b{background:repeating-linear-gradient(180deg,var(--code) 0 3px,var(--card) 3px 5px)}
.wm>div:first-child>b{border-radius:6px 6px 0 0} .wm>div:last-child>b{border-radius:0 0 6px 6px}
.offline-note{display:none;margin:12px 0 0} body.offline .offline-note{display:block}
main{padding:22px 28px 64px;max-width:1240px;width:100%}
@media (max-width:860px){.app{display:block} aside.side{position:static;height:auto;border-right:0;border-bottom:1px solid var(--line)}
nav.menu{flex-direction:row;flex-wrap:wrap} nav.menu .minor{margin-top:0} .wm{display:none} main{padding:16px 14px 48px}
[data-live=side]{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:0 16px}}
h1{font-size:24px;line-height:1.25;margin:4px 0 10px}
h2{font-size:17px;margin:0 0 10px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin:0 0 16px;overflow-wrap:anywhere}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px}
.grid>.card{margin:0}
.grid{margin-bottom:16px}
.muted{color:var(--muted)}
.small{font-size:13px}
.banner{border-radius:10px;padding:10px 14px;margin:0 0 14px;border:1px solid transparent}
.banner.ok{background:var(--ok-soft);color:var(--ok)}
.banner.info{background:var(--accent-soft);color:var(--accent)}
.banner.warn{background:var(--warn-soft);color:var(--warn)}
.banner.bad{background:var(--bad-soft);color:var(--bad)}
.badge{display:inline-block;font-size:12px;font-weight:600;border-radius:999px;padding:1px 9px;vertical-align:middle;white-space:nowrap;background:var(--code);color:var(--muted)}
.s-proposed,.s-active{background:var(--accent-soft);color:var(--accent)}
.s-approved,.s-done,.s-ok{background:var(--ok-soft);color:var(--ok)}
.s-revise,.s-blocked{background:var(--warn-soft);color:var(--warn)}
.s-rejected,.s-failed{background:var(--bad-soft);color:var(--bad)}
ul.needs{list-style:none;margin:0;padding:0}
ul.needs li{border-left:4px solid var(--accent);background:var(--bg);border-radius:6px;padding:8px 12px;margin:0 0 8px}
ul.needs li.bad{border-color:var(--bad)} ul.needs li.warn{border-color:var(--warn)} ul.needs li.ok{border-color:var(--ok)}
.metric{display:flex;justify-content:space-between;align-items:baseline;margin:4px 0}
.metric b{font-size:20px}
.meter{position:relative;height:10px;background:var(--code);border-radius:6px;margin:4px 0 8px}
.meter b{display:block;height:100%;border-radius:6px;background:var(--accent)}
.meter b.warn{background:var(--warn)} .meter b.bad{background:var(--bad)}
.meter i{position:absolute;top:-3px;bottom:-3px;width:2px;background:var(--mark);opacity:.55}
.week{display:flex;gap:24px;align-items:flex-start;flex-wrap:wrap}
.wk{flex:0 0 auto;min-width:260px}
.wk>div{display:flex;align-items:center;height:16px;font-size:12px;line-height:16px;color:var(--muted)}
.wk>div>b{flex:0 0 72px;align-self:stretch;margin-right:10px;background:var(--code);border-bottom:1px solid var(--card)}
.wk>div.used>b{background:var(--accent)} .wk>div.open>b{background:var(--ok)} .wk>div.open{color:var(--ok)}
.wk>div.five span{color:var(--text)}
.wk>div.kept,.wk>div.rest{height:30px}
.wk span{white-space:nowrap} .wk.compact>div:not(.kept):not(.rest){height:9px}
.wk>div.kept>b{background:repeating-linear-gradient(45deg,var(--code) 0 4px,var(--card) 4px 8px)}
.wk>div.pace>b{box-shadow:inset 0 3px 0 var(--warn)} .wk em{font-style:normal;color:var(--warn);margin-left:4px}
.wk>div:first-child>b{border-radius:8px 8px 0 0} .wk>div:last-child>b{border-radius:0 0 8px 8px}
.wkside{flex:1 1 260px;max-width:540px}
.table{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:600}
.md table{width:auto}
.md td,.md th{border:1px solid var(--line)}
code{background:var(--code);border-radius:5px;padding:1px 5px;font-size:.92em;font-family:ui-monospace,Consolas,monospace}
pre{background:var(--code);border-radius:8px;padding:10px 12px;overflow:auto;font-size:13px}
pre code{background:none;padding:0}
blockquote{margin:8px 0;padding:2px 14px;border-left:3px solid var(--line);color:var(--muted)}
.md h1{font-size:22px} .md h2{font-size:18px;margin-top:22px;padding-top:6px;border-top:1px solid var(--line)}
.md h3{font-size:16px}
li.task{list-style:none;margin-left:-1.4em}
li.task input{margin:0 6px 0 0;vertical-align:middle}
dl.fields{display:grid;grid-template-columns:max-content 1fr;gap:2px 14px;margin:6px 0 10px}
dl.fields div{display:contents} dl.fields dt{color:var(--muted)} dl.fields dd{margin:0}
label{font-weight:600;display:block;margin:10px 0 4px}
textarea,input[type=text],input[type=number],select{width:100%;font:inherit;color:var(--text);background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:8px 10px}
textarea{min-height:120px;resize:vertical}
input.narrow{width:90px}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.buttons{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
.btn{font:inherit;font-weight:600;border:1px solid var(--line);border-radius:9px;padding:8px 16px;cursor:pointer;background:var(--card);color:var(--text)}
.btn.ok{background:var(--ok);border-color:var(--ok);color:#fff}
.btn.warn{background:var(--warn-soft);border-color:var(--warn);color:var(--warn)}
.btn.bad{background:var(--bad-soft);border-color:var(--bad);color:var(--bad)}
.btn.main{background:var(--accent);border-color:var(--accent);color:#fff}
form.pause{margin:0}
form.do{margin:8px 0 4px}
label.check{font-weight:400;display:flex;gap:8px;align-items:center;margin:12px 0 2px}
label.check input{width:auto;margin:0}
.build{display:flex;gap:4px 14px;flex-wrap:wrap;align-items:center}
ul.list>li{margin:0 0 12px}
ol.queue{margin:0;padding-left:22px} ol.queue>li{margin:0 0 8px} ol.queue form.do{margin:6px 0 2px}
ul.plain{list-style:none;margin:0;padding:0} ul.plain li{margin:3px 0}
h2.part{font-size:12px;text-transform:uppercase;letter-spacing:.07em;color:var(--muted);margin:28px 0 10px}
.pill{font:inherit;font-size:13px;font-weight:600;border-radius:999px;padding:4px 12px;cursor:pointer;border:1px solid var(--line);background:var(--card);color:var(--muted);white-space:nowrap}
.pill.paused{background:var(--warn-soft);color:var(--warn);border-color:var(--warn)}
.crumbs{margin:0;color:var(--muted);font-size:14px}
details>summary{cursor:pointer}
details.card>summary{font-weight:600}
.discussion{border-left:3px solid var(--accent);padding:2px 0 2px 14px;margin:10px 0;max-height:70vh;overflow:auto}
.list a.title{font-weight:600}
.log li{font-family:ui-monospace,Consolas,monospace;font-size:13px;margin:2px 0}
.thumb{display:block;max-width:240px;max-height:180px;border:1px solid var(--line);border-radius:8px;margin:4px 0 6px}
.att .note{white-space:pre-wrap;margin:4px 0}
.mock{display:flex;gap:16px;align-items:flex-start;flex-wrap:wrap;margin:8px 0 14px}
.mock figure{margin:0} .mock figure.desk{flex:1 1 460px;max-width:820px} .mock figure.phone{flex:0 0 190px}
.mock img{display:block;width:100%;border:1px solid var(--line);border-radius:10px}
.mock figcaption{font-size:13px;color:var(--muted);margin-top:4px}
input[type=file]{font:inherit;max-width:100%}
"""


def render(site: Site, view: View, here: str = "/", notice: str = "", error: str = "") -> str:
    """The full page: the side panel (menu, budget, Now, Pause), then the view's body."""
    banners = (f'<div class="banner ok">{esc(NOTICES[notice])}</div>' if notice in NOTICES else "") + error_box(error)
    refresh = f'<meta http-equiv="refresh" content="{view.refresh}">' if view.refresh else ""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">{refresh}'
            f"<title>{esc(view.title)} · Idea thinkerer</title><style>{CSS}</style>"
            '<script src="/static/live.js" defer></script></head><body><div class="app">'
            f'<aside class="side">{side_panel(site, here, view.active)}</aside>'
            f"<main>{banners}{view.body}</main></div></body></html>")


# ---------- pages ----------

def next_chance(cfg: dict, reading, now: float) -> str:
    """When idle runs can next start, in one sentence (they never start a window themselves)."""
    q = cfg["quota"]
    five = reading.five_hour if reading else None
    away = f"once you've been away from Claude Code for {q['user_idle_minutes']} minutes and the laptop is awake"
    if five and five.resets_at > now:
        start = five.resets_at - q["spend_zone_minutes"] * 60
        end = five.resets_at - q["min_minutes_left"] * 60
        if now < start:
            return (f"The next chance is between {hm(start)} and {hm(end)}, the last hour before your 5-hour "
                    f"window resets at {hm(five.resets_at)}, {away}.")
        if now < end:
            return f"Idle runs can start now, until {hm(end)}, {away}."
        return (f"This window is too close to its reset at {hm(five.resets_at)}; the next chance is in the last "
                "hour of your next 5-hour window.")
    return ("The next chance is in the last hour of your next 5-hour window, which starts when you next use "
            "Claude.")


def needs_list(site: Site, cfg: dict, st: dict, proposals: list, work: list[dict]) -> list[tuple[str, str]]:
    """What needs you, as (class, HTML) pairs: problems first, then decisions, answers and results."""
    needs: list[tuple[str, str]] = [("bad", inline(p)) for p in site.problems(st, st["runs"])]
    for p in proposals:
        if p.status == "PROPOSED":
            needs.append(("", f'Proposal waiting for your review: <a href="/proposals/{quote(p.name)}" '
                              f'title="{esc(p.title)}"><b>{esc(short_task(p.title, "propose"))}</b></a>'))
    for w in work:
        link = (f'<a href="/work/{quote(w["slug"])}" title="{esc(w["title"])}">'
                f'<b>{esc(short_task(w["title"], "propose"))}</b></a>')
        if w["state"] == "BLOCKED":
            needs.append(("warn", f"{link} is blocked and needs your answer: "
                                  f"{inline(w['question'][:300] or 'see the item')}"))
        elif w["state"] == "DONE":
            needs.append(("ok", f"{link} is finished. Read its report and try it out."))
        if w.get("guide") == "unapproved":
            needs.append(("warn", f"Read the guide book for {link} and approve it (or edit it). Nothing more "
                                  "is built until you do."))
        elif w.get("guide") == "waiting_you":
            needs.append(("warn", f"Claude answered your change to {link}'s guide book. Reply, agree or undo; "
                                  "building waits."))
        review = ((lab.load_item(site.lab / w["slug"]) or {}).get("council") or {}).get("state")
        if review in ("warn", "blocked") and w["slug"] in council.wanted(site.lab):
            needs.append(("warn", f"The Gemini review of {link}'s plan is waiting for your OK: the privacy "
                                  "check flagged something before sending."))
    max_attempts = cfg["runs"]["max_attempts"]
    for key, n in st["attempts"].items():
        if n >= max_attempts:
            kind, _, what = key.partition(":")
            needs.append(("bad", f"The {esc(kind)} task for “{esc(what[:80])}” failed {n} times and is "
                                 "skipped until someone looks at it (logs in <code>logs\\</code>)."))
    if any(r.get("sandbox_enabled") for r in st["runs"][-5:]):
        needs.append(("warn", "Claude Code now reports a working sandbox. Allowing a shell in idle runs "
                              "is your decision (SPEC.md section 6)."))
    return needs


def needs_card(site: Site, cfg: dict, st: dict, proposals: list, work: list[dict]) -> str:
    needs = needs_list(site, cfg, st, proposals, work)
    if not needs:
        return card("Needs you", '<p class="muted">Nothing right now.</p>')
    items = "".join(f'<li class="{cls}">{text}</li>' for cls, text in needs)
    return card("Needs you", f'<ul class="needs">{items}</ul>')


WEEK_LABELS = {90: "Up to 90%", 98: "Up to 98%"}


def week_choice(site: Site, here: str) -> str:
    """Where the pace line ends: 98% (the default since the user's request of 2026-12-07: the 10% kept
    at the end went unused, since it opens late at night) or 90%, which keeps more for you."""
    s = settings(site)
    current = s.get("weekly_ceiling") if s.get("weekly_ceiling") in WEEK_CHOICES else None
    current = current or site.config()["quota"]["weekly_ceiling"]
    buttons = "".join(
        f'<form method="post" action="/settings" class="do">'
        f'{hidden(site, key="weekly_ceiling", value=str(n), back=here)}'
        f'<button class="btn {"main" if n == current else ""}"{" disabled" if n == current else ""}>'
        f'{esc(label)}{" ✓" if n == current else ""}</button></form>' for n, label in WEEK_LABELS.items())
    return ('<p class="small"><b>Where the pace line ends:</b> 98% uses nearly all of the week; 90% keeps the '
            f'last 10% for you.</p><div class="build">{buttons}</div>')


def week_card(cfg: dict, reading, now: float, choice: str = "") -> str:
    """The week as a tall bar, one row per percent from just below your usage up to the ceiling:
    what is used, what idle runs may use now, and when each further percent opens as the pace line
    rises (the user's request of 2026-12-06). `choice`: week_choice's buttons."""
    q = cfg["quota"]
    seven = reading.seven_day if reading else None
    if not seven or seven.resets_at <= now:
        return card("This week", '<p class="muted">No weekly reading yet. One comes with the next idle run '
                                 "or probe.</p>" + choice)
    ceiling, used = int(q["weekly_ceiling"]), float(seven.util)
    whole = not q.get("weekly_pace", True)
    pace = pace_line(q, seven.resets_at, now)
    low = max(1, int(min(used, ceiling if whole else pace)) - 3)     # the pace line's row is always shown
    entries = []                                   # (percent, classes, label, plain text, special)
    for p in range(ceiling, low - 1, -1):
        cls, label, plain, special = ["five"] if p % 5 == 0 else [], "", f"{p}%", False
        if p <= used:
            cls.append("used")
            plain += " used"
            if p == int(used):
                label, special = f"<strong>you are here: {used:g}% used</strong>", True
        elif whole or p <= pace:
            cls.append("open")
            label = plain = f"{p}% open now"
        else:
            label = plain = f"{p}% opens {local(pace_reaches(q, seven.resets_at, p), '%a %H:%M')}"
        if not whole and p - 1 < pace <= p:
            cls.append("pace")
            label += f' <em>← pace line now ({pace:.1f}%)</em>'
            special = True
        entries.append((p, cls, label, plain, special))
    # Early in a week the bar has up to 90 rows: they get thinner, and only every fifth row and the
    # rows of your usage and the pace line keep a label (each row's time shows on hover).
    compact = len(entries) > 50
    specials = [p for p, _, _, _, s in entries if s]
    rows = []
    if ceiling < 100:
        rows.append(f'<div class="kept"><b></b><span>{ceiling + 1}–100%: idle runs never use this; it is '
                    "yours</span></div>")
    for p, cls, label, plain, special in entries:
        if compact and not special and (p % 5 or any(abs(p - s) <= 2 for s in specials)):
            label = ""
        rows.append(f'<div class="{" ".join(cls)}" title="{esc(plain)}"><b></b><span>{label}</span></div>')
    if low > 1:
        rows.append(f'<div class="rest used"><b></b><span>0–{low - 1}%: used</span></div>')
    elif used < 1:
        rows.append(f'<div class="rest"><b></b><span><strong>you are here: {used:g}% used</strong>, the '
                    "week has just begun</span></div>")
    if whole:
        summary = (f"<p><b>The whole week is on:</b> idle runs may use the week up to {ceiling}% now, with no pace "
                   "line, until the reset.</p>")
    elif used > pace:
        resume = pace_reaches(q, seven.resets_at, used)
        summary = (f"<p>You're at <b>{used:g}%</b>, above the pace line ({pace:.1f}%). Idle runs wait until the "
                   f"line reaches {used:g}%, at <b>{local(resume, '%a %H:%M')}</b> (in {minutes(resume - now)}).</p>")
    else:
        summary = (f"<p>You're at <b>{used:g}%</b>, under the pace line ({pace:.1f}%), so idle runs may run "
                   "now when the other conditions allow.</p>")
    end, reset = line_end(q, seven.resets_at), local(seven.resets_at, '%a %H:%M')
    when = (f"at the reset, <b>{reset}</b>, when the week starts again at 0%" if end >= seven.resets_at else
            f"at <b>{local(end, '%a %H:%M')}</b>, as your night begins, so the last points open while you're "
            f"usually still online. The week starts again at 0% at the reset, {reset}")
    side = (summary + f"<p>The pace line rises about {pace_rate(q, seven.resets_at):.2f} points an hour and "
            f"reaches {ceiling}% {when}. Each row is one percent: dark is used, green is open to idle runs now, "
            "grey opens at the time shown.</p><p class=\"muted small\">Your own Claude use counts toward the week "
            "too. A run that is already going may finish a point or two past the line; the check is made before "
            f"each run starts. Measured {local(reading.at, '%a %H:%M')}.</p>" + choice)
    return card("This week", f'<div class="week"><div class="wk{" compact" if compact else ""}">{"".join(rows)}</div>'
                             f'<div class="wkside">{side}</div></div>')


QUIET_WARN = 3 * 60        # no event at all for this long: say it may be stuck


def activity_card(site: Site, st: dict) -> str:
    """While an idle run works: what it is doing now, read from its live log. Answers "is it really
    working?" without asking Claude. Empty when nothing runs."""
    run = run_in_progress(st)
    if not run:
        return ""
    now = time.time()
    task = str(run.get("task") or "")
    again = '<p class="muted small">This updates by itself every few seconds.</p>'
    seen = run_view(site, run)
    if seen is None:
        body = ("<p>The scheduler is deciding what to do next, or measuring usage with a tiny probe. "
                "This takes a few seconds.</p>")
        return card("What it's doing now", body + again)
    a, cur = seen
    started = float(cur["started"])
    running_for = now - started
    quiet = max(0.0, running_for - a.elapsed)
    limit = int(cur.get("max_thinking_tokens") or site.config()["runs"]["max_thinking_tokens"])
    effort = f", {cur['effort']} effort" if cur.get("effort") else ""
    out = [f"<p><b>{esc(task or 'An idle run')}</b><br><span class='muted small'>{esc(str(cur.get('model', '')))}"
           f"{esc(effort)} · running for {minutes(running_for)} · {a.events} events so far</span></p>"]
    since_action = running_for - a.last_action_t if a.last_action_t is not None else running_for
    if a.finished:
        out.append('<p class="banner ok"><b>Finishing.</b> Claude is done; the runner is saving the results.</p>')
    elif quiet > QUIET_WARN:
        out.append(f'<p class="banner warn"><b>No sign of life for {minutes(quiet)}.</b> A working run reports '
                   "something every few seconds, even while it thinks. If this goes on, “Pause idle runs” in "
                   "the side panel stops it.</p>")
    elif a.thinking:
        warn = (f" It is stopped automatically at {limit:,} tokens without an action."
                if a.thinking >= limit // 2 else "")
        out.append(f'<p class="banner {"warn" if warn else "info"}"><b>Thinking:</b> about {a.thinking:,} tokens '
                   f"in this stretch, {minutes(since_action)} since its last action.{warn}</p>")
    elif a.actions:
        _, tool, target = a.actions[-1]
        out.append(f'<p class="banner info"><b>Now:</b> {esc(tool)} <code>{esc(target)}</code> '
                   f"({ago(running_for - a.actions[-1][0])}).</p>")
    else:
        out.append('<p class="banner info"><b>Starting up.</b></p>')
    if a.note:
        out.append(f"<p><b>Its last note</b> ({ago(running_for - (a.note_t or 0))}): “{esc(a.note)}”</p>")
    if a.actions:
        rows = "".join(f"<li>{local(started + t, '%H:%M:%S')} <b>{esc(tool)}</b> <code>{esc(target)}</code></li>"
                       for t, tool, target in reversed(a.actions))
        out.append(f'<p class="muted small">Recent actions, newest first:</p><ul class="log">{rows}</ul>')
    if a.written:
        out.append("<p><b>Files written so far:</b> " + ", ".join(f"<code>{esc(f)}</code>" for f in a.written)
                   + "</p>")
    if a.usage is not None:
        out.append(f'<p class="muted small">5-hour usage at its last reading: {a.usage:g}% '
                   f"({local(started + (a.usage_t or 0), '%H:%M')}). Readings arrive only when Claude sends a new "
                   "request, so a long think doesn't move this number.</p>")
    return card("What it's doing now", "".join(out) + again)


def scheduler_card(site: Site, st: dict) -> str:
    now = time.time()
    text = checks_text(site, now, bool(run_in_progress(st)))
    out = [f"<p><b>Every {idle_runner.CHECK_MINUTES} minutes:</b> {esc(text[:1].upper() + text[1:])}.</p>"]
    d = st["last_decision"]
    if d:
        out.append(f"<p><b>Last check, {hm(d.get('at'))}:</b> {esc(d.get('action', ''))}: "
                   f"{esc('; '.join(d.get('reasons', [])))}</p>")
    checks = recent_checks(site.logs)
    if checks:
        rows = []
        for line in checks:
            m = re.match(r"(\d\d-\d\d) (\d\d:\d\d):\d\d (\S+?): (.*)", line)
            rows.append(f"<li>{esc(m.group(1))} {esc(m.group(2))} <b>{esc(m.group(3))}</b> {esc(m.group(4))}</li>"
                        if m else f"<li>{esc(line)}</li>")
        out.append('<p class="muted small">Recent checks (every 15 minutes while the PC is awake):</p>'
                   f'<ul class="log">{"".join(rows)}</ul>')
    if not out:
        out.append('<p class="muted">No checks logged yet.</p>')
    return card("Scheduler", "".join(out))


def runs_table(runs: list[dict], n: int = 8) -> str:
    if not runs:
        return '<p class="muted">No runs yet.</p>'
    rows = []
    for r in reversed(runs[-n:]):
        before, after = r.get("usage_before"), r.get("usage_after")
        used = f"{before:g}% → {after:g}%" if before is not None and after is not None else "–"
        took = minutes(r["ended"] - r["started"]) if r.get("ended") and r.get("started") else ""
        result = badge("ok") if r.get("ok") else '<span class="badge s-failed">failed</span>'
        kind = str(r.get("kind", ""))
        rows.append(f"<tr><td>{local(r.get('started'), '%m-%d %H:%M')}</td>"
                    f"<td>{esc(RUN_KINDS.get(kind, kind))}: {esc(short_task(r.get('title', ''), kind))}</td>"
                    f"<td>{result} <span class='muted small'>{esc(r.get('stop', ''))}</span></td>"
                    f"<td>{used}</td><td>{took}</td></tr>")
    return ('<div class="table"><table><thead><tr><th>Started</th><th>Task</th><th>Result</th>'
            f'<th>5-hour usage</th><th>Took</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def how_card(cfg: dict) -> str:
    q, r = cfg["quota"], cfg["runs"]
    return (f'<details class="card"><summary>How idle runs decide</summary><ul>'
            "<li>They only use a 5-hour window you already started. The one exception is a whole-project build "
            f"while your switch is on: it may start a window, and idle runs then stop at {q['own_window_cap']}% "
            "of it.</li>"
            f"<li>They start in the last {q['spend_zone_minutes']} minutes before the window resets, but not in "
            f"the last {q['min_minutes_left']}.</li>"
            f"<li>Only after you've been away from Claude Code for {q['user_idle_minutes']} minutes. When you "
            "come back, the running task wraps up.</li>"
            f"<li>They wrap up at {q['wrap_up_at']}% of the window (hard stop at {q['hard_stop_at']}%) and keep "
            + (f"weekly usage under the pace line (up to {q['weekly_ceiling']}% by the end of the week).</li>"
               if q.get("weekly_pace", True) else
               f"weekly usage under {q['weekly_ceiling']}% (“Max + the whole week” is on until the weekly reset, so "
               "there's no pace line).</li>")
            + "<li>Order: revisions you asked for and proposals for your own ideas first, then building approved "
            "work, then proposals for Gemini's ideas, then audit refreshes, then one idea of Claude's own per "
            "week.</li>"
            f"<li>At most {r['max_open_proposals']} proposals wait for you at once; new ones pause until you "
            "review some.</li>"
            "<li>The PC has to be on and awake. The scheduler checks every 15 minutes and never wakes it. "
            "It also checks about a minute after you log on, unlock the PC or wake it from sleep, as if the PC "
            "had just been turned on.</li>"
            "</ul></details>")


RUN_KINDS = {"execute": "Build", "propose": "Proposal", "revise": "Revision", "audit": "Audit",
             "suggest": "Suggestions", "probe": "Usage probe"}


def clip(text: str, n: int) -> str:
    """text cut to about n characters at a word boundary."""
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def short_task(title: str, kind: str) -> str:
    """A task's or run's title in a few words: "Watch Companion · step 31" from "Watch Companion:
    <its description>: step 31"; an idea or proposal by its name, the part before its first colon."""
    parts = str(title).split(": ")
    if kind == "execute" and len(parts) >= 3:
        return f"{clip(parts[0], 80)} · {clip(parts[-1], 60)}"
    return clip(parts[0] if len(parts) > 1 else str(title), 120)


def next_up_card(site: Site, cfg: dict, st: dict, here: str) -> str:
    """The scheduler's queue in its own order, with "Do it now" on the first task. This replaces the
    separate "Do it now" cards of Home, Ideas and the proposal pages (PRODUCT.md 3F)."""
    tasks = next_tasks(site, cfg, st)
    if not tasks:
        return card("Next up", '<p class="muted">Nothing waiting. Add an idea below, or approve a proposal.</p>')
    working = busy(site, st)
    rows = []
    for i, t in enumerate(tasks[:6]):
        go = (run_button(site, t, here) if i == 0 and not working else
              f'<span class="muted small"> · about {t.cost:g}% of a 5-hour window</span>')
        rows.append(f'<li><b>{KIND_NAMES[t.kind]}:</b> <span title="{esc(t.title)}">'
                    f"{esc(short_task(t.title, t.kind))}</span>{go}</li>")
    note = ("A run is working right now; “Do it now” comes back when it has finished." if working else
            f"{next_chance(cfg, st['reading'], time.time())} {DO_NOTE}")
    return card("Next up", f'<ol class="queue">{"".join(rows)}</ol><p class="muted small">{esc(note)}</p>')


def recent_lines(runs: list[dict], n: int = 3) -> str:
    if not runs:
        return '<p class="muted">No runs yet.</p>'
    items = []
    for r in reversed(runs[-n:]):
        failed = "" if r.get("ok") else ' <span class="badge s-failed">failed</span>'
        kind = str(r.get("kind", ""))
        items.append(f'<li><span class="muted">{local(r.get("started"), "%a %H:%M")}</span> '
                     f'{esc(RUN_KINDS.get(kind, kind))}: {esc(short_task(r.get("title", ""), kind))}{failed}</li>')
    return f'<ul class="plain">{"".join(items)}</ul><p class="small"><a href="/activity">All activity ›</a></p>'


def home_live(site: Site, here: str) -> str:
    """Home's changing part: Paused, Needs you, Next up, Recently."""
    cfg, st = site.config(), site.state()
    proposals = load_proposals(site.proposals)
    work = idle_runner.work_items(proposals, site.lab)
    paused = ('<div class="banner warn"><b>Paused.</b> No idle runs start until you press “Paused: resume” in the '
              "side panel.</div>" if site.pause.exists() else "")
    return (paused + needs_card(site, cfg, st, proposals, work) + next_up_card(site, cfg, st, here)
            + card("Recently", recent_lines(st["runs"])))


def page_home(site: Site) -> View:
    form = (f'<form method="post" action="/ideas">{hidden(site)}'
            '<textarea name="idea" placeholder="Plant watering reminder: an app that ..." style="min-height:70px">'
            '</textarea><div class="buttons"><button class="btn main">Add</button><span class="muted small">A rough '
            'line is enough, in Turkish or English. To tie it to one of your projects or attach files, use '
            '<a href="/ideas">Ideas</a>.</span></div></form>')
    return View("Home", f'<h1>Home</h1><div data-live="home">{home_live(site, "/")}</div>'
                + card("New idea", form), "home")


def activity_live(site: Site, here: str) -> str:
    """The Activity page: the run in progress, the scheduler's checks, and recent runs."""
    st = site.state()
    now_card = activity_card(site, st) or card(
        "What it's doing now", f'<p class="muted">Nothing is running. '
                               f'{esc(next_chance(site.config(), st["reading"], time.time()))}</p>')
    return now_card + scheduler_card(site, st) + card("Recent runs", runs_table(st["runs"], 20))


def page_activity(site: Site) -> View:
    return View("Activity", f'<h1>Activity</h1><div data-live="activity">{activity_live(site, "/activity")}</div>',
                "activity")


def about_card(site: Site, error: str = "", text: str | None = None) -> str:
    """About you (ideas\\about-me.md): what proposals know about you, editable here (PRODUCT.md 3H)."""
    path = site.ideas / "about-me.md"
    current = read_doc(path)[0] if path.exists() else ""
    return card("About you",
                '<p class="muted small">Every proposal reads this: your background, tools, and what you like to '
                "build. Change it whenever it's out of date.</p>" + error_box(error)
                + f'<form method="post" action="/settings">{hidden(site, key="about", h=text_hash(current))}'
                f'<textarea name="text" style="min-height:220px">{esc(current if text is None else text)}</textarea>'
                '<div class="buttons"><button class="btn main">Save</button></div></form>')


def models_card(cfg: dict) -> str:
    names = {"proposal": "Proposals", "plan": "Planning", "brief": "Step briefs", "guide": "Guide book",
             "execute": "Coding a step", "execute_retry": "Retrying a failed step", "audit": "Audits",
             "probe": "Usage probe"}
    models, effort = cfg.get("models", {}), cfg.get("effort", {})
    rows = "".join(f"<tr><td>{label}</td><td>{esc(str(models.get(k, '')))}</td>"
                   f"<td>{esc(str(effort.get(k, '')))}</td></tr>" for k, label in names.items() if k in models)
    home = cfg["runs"].get("apps_home") or ""
    where = (f"<p>A finished new app is copied to <code>{esc(home)}</code>, into a folder of its own, with a "
             "<code>CLAUDE.md</code> for the chat that gets it running.</p>" if home else
             "<p>Finished new apps stay in the build folder.</p>")
    return card("Models and folders",
                where + '<div class="table"><table><thead><tr><th>Work</th><th>Model</th><th>Effort</th></tr></thead>'
                f'<tbody>{rows}</tbody></table></div><p class="muted small">Set in <code>config.toml</code>.</p>')


def page_settings(site: Site, error: str = "", about: str | None = None, status: int = 200) -> View:
    cfg, st, now = site.config(), site.state(), time.time()
    out = ["<h1>Settings</h1>", '<h2 class="part">Budget</h2>', windows_switch(site, "/settings"),
           f'<div id="week">{week_card(cfg, st["reading"], now, week_choice(site, "/settings"))}</div>',
           '<h2 class="part" id="you">You</h2>', about_card(site, error, about)]
    learned = site.ideas / "learned.md"
    if learned.exists():
        text = re.sub(r"\A\s*# [^\n]*\n", "", read_doc(learned)[0])     # the card has its own heading
        out.append(card("What it learned from your decisions", f'<div class="md">{md(text, "ideas")}</div>'))
    out += ['<h2 class="part" id="help">How it works</h2>', models_card(cfg), how_card(cfg)]
    return View("Settings", "".join(out), "settings", status)


GROUPS = [("Waiting for your review", ("PROPOSED",)), ("Being revised", ("REVISE",)),
          ("Approved", ("APPROVED",)), ("Rejected", ("REJECTED",))]


def page_proposals(site: Site) -> View:
    rows: dict[str, list[str]] = {}
    for path in sorted(site.proposals.glob("*.md")) if site.proposals.exists() else []:
        if path.name.startswith("_"):
            continue
        text = read_doc(path)[0]
        p, fields = parse_proposal(path.name, text), split_head(text)[1]
        group = next((g for g, statuses in GROUPS if p.status in statuses), "Other")
        extra = " · ".join(esc(x) for x in (p.origin, fields.get("Cost estimate", ""),
                                            f"priority {p.priority}" if p.priority else "") if x)
        rows.setdefault(group, []).append(
            f'<li><a class="title" href="/proposals/{quote(p.name)}">{esc(p.title)}</a> {badge(p.status)}'
            f'<br><span class="muted small">{extra} · {local(path.stat().st_mtime, "%b %d")}</span></li>')
    if not rows:
        return View("Proposals", card("Proposals", '<p class="muted">No proposals yet. Ideas from your inbox '
                                                   "become proposals during idle runs.</p>"), "proposals")
    body = ["<h1>Proposals</h1>"]
    for group in [g for g, _ in GROUPS] + ["Other"]:
        if group in rows:
            body.append(card(esc(group), f'<ul class="list">{"".join(rows[group])}</ul>'))
    return View("Proposals", "".join(body), "proposals")


def page_proposal(site: Site, name: str, error: str = "", note: str = "", priority: str = "",
                  status: int = 200) -> View | None:
    path = valid_proposal(site, name)
    if path is None:
        return None
    text = read_doc(path)[0]
    p = parse_proposal(name, text)
    title, fields, body = split_head(text)
    st = site.state()
    slug = name[:-3]
    priority = priority or (str(p.priority) if p.priority else "")
    meta_rows = [(k, fields[k]) for k in ("Origin", "Cost estimate", "Priority", "Kind", "Project") if fields.get(k)]
    meta = "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in meta_rows)
    out = [f'<p class="crumbs"><a href="/proposals">Proposals</a> /</p>',
           f"<h1>{esc(title or name)} {badge(p.status)}</h1>",
           f'<dl class="fields">{meta}</dl>' if meta else "",
           f'<blockquote>From the inbox: {inline(p.inbox_line)}</blockquote>' if p.inbox_line else "",
           error_box(error)]
    working = busy(site, st)
    if working:
        out.append('<div class="banner info">A run is working right now. If it is working on this proposal, '
                   "wait for it to finish, then reload this page.</div>")
    explain = {
        "APPROVED": "Approved. Idle runs build it step by step in a sandbox folder, one approved item at a time.",
        "REVISE": "Waiting for an idle run to rewrite it from your notes. Then it comes back for review.",
        "REJECTED": "Rejected. Future proposals learn from your reason.",
    }.get(p.status, "")
    item = valid_item(site, slug)
    do_now = ""
    if p.status == "APPROVED" and p.kind != "audit setup":
        do_now = build_controls(site, st, name, f"/proposals/{name}")
    elif p.status == "REVISE" and not working:
        task = task_for(next_tasks(site, site.config(), st), "revise", proposal=name)
        do_now = run_button(site, task, f"/proposals/{name}") if task else ""
    if p.status in ("APPROVED", "REVISE") and not item and slug not in keep_going(site):
        explain += " " + esc(next_chance(site.config(), st["reading"], time.time()))
    if item:
        explain += f' <a href="/work/{quote(slug)}">See its progress →</a>'
    form = (f'<form method="post" action="/proposals/{quote(name)}">{hidden(site, h=text_hash(text))}'
            '<label for="note">Your notes for Claude</label>'
            '<textarea id="note" name="note" placeholder="Approve: answer the questions under “Needs from you” '
            'here, e.g. “2D only is fine; SI units”.\nAsk for changes: say what to change.\nReject: say why; '
            f'future proposals learn from it.">{esc(note)}</textarea>'
            '<div class="row"><label for="priority" style="margin:8px 0">Priority</label>'
            f'<input class="narrow" type="number" min="1" max="99" id="priority" name="priority" '
            f'value="{esc(priority)}"><span class="muted small">optional; when several are approved, 1 is '
            "built first</span></div>"
            + ('<label for="then">After approving</label><select id="then" name="then">'
               '<option value="wait">Wait for idle time (the last hour before a reset)</option>'
               '<option value="plan">Plan it now, then let me choose</option>'
               '<option value="all">Build the whole project now, step after step</option></select>'
               if p.kind != "audit setup" else "")
            + ('<label class="check"><input type="checkbox" name="council" value="1"'
               + (" checked" if slug in council.wanted(site.lab) else "")
               + f'> Have Gemini review the plan before building</label><p class="muted small">{esc(COUNCIL_NOTE)}</p>'
               if p.kind != "audit setup" and privacy_of(site, name) != "strict" else "")
            + '<div class="buttons">'
            '<button class="btn ok" name="action" value="APPROVED">Approve</button>'
            '<button class="btn warn" name="action" value="REVISE">Ask for changes</button>'
            '<button class="btn bad" name="action" value="REJECTED">Reject</button>'
            + ('<button class="btn" name="action" value="PROPOSED">Back to waiting</button>'
               if p.status != "PROPOSED" else "")
            + "</div></form>")
    if p.status == "PROPOSED" or error or note:
        out.append(card("Your decision", form))
    else:
        out.append(card("", f"<p>{explain}</p>{do_now}<details><summary>Change your decision</summary>{form}</details>"))
        if p.status == "APPROVED" and p.kind != "audit setup":
            out.append(council_card(site, st, name, f"/proposals/{name}"))
    if p.kind != "audit setup":
        out.append(attachments_summary(site, attach_place(site, "proposal", name)))
    out.append(card("", f'<div class="md">{md(body, "ideas/proposals")}</div>'))
    out.append(f'<p class="muted small">File: <code>{esc(str(path))}</code>. You can also edit it by hand.</p>')
    return View(title or name, "".join(out), "proposals", status)


def page_ideas(site: Site, error: str = "", idea: str = "", project: str = "", status: int = 200) -> View:
    cfg, st = site.config(), site.state()
    inbox = load_inbox(site.inbox)
    proposals = {p.name: p for p in load_proposals(site.proposals)}
    projects = list(load_projects(site.projects_file))
    waiting = sum(1 for p in proposals.values() if p.status == "PROPOSED")
    cap, max_attempts = cfg["runs"]["max_open_proposals"], cfg["runs"]["max_attempts"]
    options = "".join(f'<option value="{esc(n)}"' + (" selected" if n == project else "") + f">{esc(n)}</option>"
                      for n in projects)
    out = ["<h1>Ideas</h1>", error_box(error),
           card("Add an idea",
                f'<form method="post" action="/ideas">{hidden(site)}'
                '<textarea name="idea" placeholder="Plant watering reminder: an app that ..." '
                f'style="min-height:90px">{esc(idea)}</textarea>'
                '<p class="muted small">One idea, in Turkish or English; a rough line is enough. Start with a short '
                "name and a colon: it becomes the proposal's file name.</p>"
                '<label for="project">About one of your projects? (lets the proposal read its code)</label>'
                f'<select id="project" name="project"><option value="">No, a new idea</option>{options}</select>'
                '<div class="buttons"><button class="btn main">Add to inbox</button></div></form>')]
    if waiting >= cap:
        out.append(f'<div class="banner warn">New proposals are on hold: {waiting} are waiting for your review '
                   f"(the limit is {cap}). Review some to make room.</div>")
    elif not busy(site, st):
        task = task_for(next_tasks(site, cfg, st), "propose")
        if task:
            out.append(card("Next proposal", f"<p>{inline(task.title[:300])}</p>{run_button(site, task, '/ideas')}"
                                             f'<p class="muted small">{esc(next_chance(cfg, st["reading"], time.time()))} '
                                             f"{esc(DO_NOTE)}</p>"))
    next_seen = False
    sections: dict[str, list[str]] = {}
    for origin, line in inbox:
        entry = st["inbox_map"].get(line)
        p = proposals.get(entry.get("proposal")) if isinstance(entry, dict) else None
        if p:
            state = f'<a href="/proposals/{quote(p.name)}">proposal</a> {badge(p.status)}'
        elif entry:
            state = '<span class="muted">its proposal file was removed</span>'
        elif st["attempts"].get(f"propose:{line}", 0) >= max_attempts:
            state = '<span class="badge s-failed">failed twice; see logs</span>'
        elif not next_seen:
            next_seen = True
            state = '<span class="badge s-active">next to be proposed</span>'
        else:
            state = '<span class="muted small">waiting</span>'
        if not p:
            key = attachments.idea_key(line)
            n = len(attachments.load(site.ideas / ATTACH / key))
            state += (f' · <a class="small" href="/attach/idea/{key}">📎 '
                      + (f"{n} attached" if n else "attach files") + "</a>")
        sections.setdefault(origin, []).append(f"<li>{inline(line)}<br>{state}</li>")
    for origin, heading in (("your idea", "Your ideas"), ("Gemini's suggestion", "Gemini's suggestions")):
        items = sections.get(origin)
        out.append(card(heading, f'<ul class="list">{"".join(items)}</ul>' if items
                        else '<p class="muted">None yet.</p>'))
    out.append(f'<p class="muted small">From <code>{esc(str(site.inbox))}</code>. To edit or remove an idea, edit '
               "that file; a changed line counts as a new idea.</p>")
    return View("Ideas", "".join(out), "ideas", status)


def work_live(site: Site, here: str) -> str:
    """The In development list: each approved idea with its progress."""
    proposals = load_proposals(site.proposals)
    work = idle_runner.work_items(proposals, site.lab)
    if not work:
        return card("", '<p class="muted">Nothing approved yet. Approved proposals are built here, one at a time.</p>')
    rows, whole, st, cfg = [], keep_going(site), site.state(), site.config()
    for w in work:
        progress = meter(100 * w["done"] / w["total"]) if w["total"] else ""
        flag = ""
        if w["slug"] in whole:
            status = waiting_reason(site, cfg, st, w["slug"])
            flag = (' <span class="badge s-approved">building the whole project</span>'
                    + (f'<br><span class="small">{esc(status)}</span>' if status else ""))
        rows.append(f'<li><a class="title" href="/work/{quote(w["slug"])}">{esc(w["title"])}</a> {badge(w["state"])}{flag}'
                    f'<br><span class="muted small">{w["done"]} of {w["total"]} steps · {esc(w["where"])}</span>'
                    f"{progress}</li>")
    return card("", f'<ul class="list">{"".join(rows)}</ul>')


def page_work(site: Site) -> View:
    return View("In development", f'<h1>In development</h1><div data-live="work">{work_live(site, "/work")}</div>',
                "work")


GUIDE_STATES = {
    "missing": "The guide book is written by the next run on this item, before anything more is built. It "
               "describes the finished product from your side: what you'll have, where it runs, how you use it, "
               "and, for an app with screens, how it looks, with pictures.",
    "unapproved": "Read the guide book below and look at the pictures of how it will look. <b>Nothing more is "
                  "built until you approve it.</b> If something isn't what you want, edit it (the look too, under "
                  "“How it looks”): Claude then checks your change against what's already built and the "
                  "plan, says if it sees a better way, and the plan only changes once you both agree.",
    "review": "You changed the guide book (or attached files to this work), so building is paused. The next run "
              "checks your change against the finished steps and the plan and answers you here.",
    "waiting_you": "Claude answered your change (below). Reply to discuss it further, agree to have the plan "
                   "changed, or undo your edit (which also removes the files you attached for it). Building waits "
                   "until then.",
    "apply": "You agreed. The next run changes the plan to match the guide book, then building continues.",
    "ok": "Approved: this is what gets built. You can edit it at any time; building then pauses until you and "
          "Claude agree on the change.",
}


def guide_card(site: Site, item_dir: Path, slug: str, reply: str = "") -> str:
    """The guide book on an item's page: its state, the discussion of your edit, and the actions."""
    if not (item_dir / "PLAN.md").exists():
        return ""
    state = lab.guide_state(item_dir)
    base, path, change = f"lab/{slug}", item_dir / lab.GUIDE, item_dir / lab.GUIDE_CHANGE
    text = read_doc(path)[0] if path.exists() else ""
    action = f"/work/{quote(slug)}/guide"
    out = [f'<p>{GUIDE_STATES[state]}</p>']
    pending = lab.pending_attachments(item_dir)
    if pending:
        out.append('<p class="small">Files you attached, part of this change: '
                   + ", ".join(f"<code>{esc(n)}</code>" for n in pending)
                   + f' (<a href="/attach/work/{quote(slug)}">see them</a>)</p>')
    if state in ("review", "waiting_you", "apply") and change.exists():
        out.append(f'<div class="md discussion">{md(read_doc(change)[0], base)}</div>')
    if state == "waiting_you":
        ctext = read_doc(change)[0] if change.exists() else ""
        out.append(f'<form method="post" action="{action}">{hidden(site, h=text_hash(ctext))}'
                   f'<label for="reply">Your reply (needed to discuss more; optional when you agree)</label>'
                   f'<textarea id="reply" name="reply" rows="6">{esc(reply)}</textarea><div class="buttons">'
                   '<button class="btn" name="action" value="reply">Reply: discuss more</button>'
                   '<button class="btn ok" name="action" value="agree">Agree: change the plan</button>'
                   '<button class="btn warn" name="action" value="undo">Undo my edit</button></div></form>')
    if state == "unapproved":
        out.append(f'<form method="post" action="{action}">{hidden(site, h=text_hash(text))}<div class="buttons">'
                   '<button class="btn ok" name="action" value="approve">Approve: build it like this</button>'
                   f'<a class="btn" href="{action}">Edit the guide book</a></div></form>')
    elif state == "review":
        out.append(f'<form method="post" action="{action}">{hidden(site)}<div class="buttons">'
                   f'<a class="btn" href="{action}">Edit the guide book</a>'
                   '<button class="btn warn" name="action" value="undo">Undo my edit</button></div></form>')
    elif state in ("ok", "waiting_you"):
        out.append(f'<div class="buttons"><a class="btn" href="{action}">Edit the guide book</a></div>')
    out.append(mock_pictures(item_dir, slug))
    if text:
        opened = " open" if state == "unapproved" else ""
        out.append(f'<details{opened}><summary>The guide book</summary><div class="md">{md(text, base)}</div></details>')
    return card("Guide book", "".join(out))


def mock_pictures(item_dir: Path, slug: str) -> str:
    """The runner's pictures of the planned look (shots.py), at laptop and phone size."""
    shots_dir = item_dir / shots.DESIGN_DIR
    figures = []
    for name, label, cls in (("mock-desktop.png", "On a laptop", "desk"), ("mock-phone.png", "On a phone", "phone")):
        path = shots_dir / name
        if path.is_file():
            src = f"/raw/lab/{quote(slug)}/{shots.DESIGN_DIR}/{name}?v={int(path.stat().st_mtime)}"
            figures.append(f'<figure class="{cls}"><a href="{src}"><img src="{src}" alt="{label}: how the main '
                           f'screen will look" loading="lazy"></a><figcaption>{label}</figcaption></figure>')
    if not figures:
        return ""
    design = (f' <a href="/file/lab/{quote(slug)}/{shots.DESIGN}">The design in detail</a>'
              if (item_dir / shots.DESIGN).exists() else "")
    return (f'<p class="small"><b>How it will look</b>: a mock of the main screen, with sample content.{design}</p>'
            f'<div class="mock">{"".join(figures)}</div>')


def page_guide_edit(site: Site, slug: str, error: str = "", text: str | None = None, status: int = 200) -> View | None:
    item_dir = valid_item(site, slug)
    path = item_dir / lab.GUIDE if item_dir else None
    if path is None or not path.exists():
        return None
    current = read_doc(path)[0]
    body = [f'<p class="crumbs"><a href="/work">Work</a> / <a href="/work/{quote(slug)}">{esc(slug)}</a> /</p>',
            "<h1>Edit the guide book</h1>", error_box(error),
            card("", "<p>Change anything: what it should do, how you want to use it, answers to the open "
                     "questions. Saving pauses building. The next run checks your change against what's "
                     "already built and the plan, tells you what it means and whether it sees a better way, "
                     "and nothing in the plan changes until you agree.</p>"
                     f'<form method="post" action="/work/{quote(slug)}/guide">{hidden(site, h=text_hash(current))}'
                     f'<textarea name="text" rows="32" spellcheck="true">{esc(current if text is None else text)}'
                     '</textarea><div class="buttons"><button class="btn ok" name="action" value="save">Save my '
                     f'changes</button><a class="btn" href="/work/{quote(slug)}">Cancel</a></div></form>')]
    return View("Edit the guide book", "".join(body), "work", status)


def guide_action(site: Site, item_dir: Path, form: dict) -> str:
    """One guide action from the UI, under EDIT_LOCK. Returns the notice key, or raises EditError."""
    action, state = form.get("action", ""), lab.guide_state(item_dir)
    path, change = item_dir / lab.GUIDE, item_dir / lab.GUIDE_CHANGE
    g = lab.guide_record(item_dir)
    if action == "save":
        text, newline = read_doc(path)
        if form.get("h") != text_hash(text):
            raise EditError("The guide book changed after you opened it (a run may have updated it). Your text "
                            "is below; copy what you need and open the editor again.")
        new = form.get("text", "").replace("\r\n", "\n")
        if not new.strip():
            raise EditError("The guide book can't be empty.")
        write_doc(path, new.rstrip("\n") + "\n", newline)
        if state == "waiting_you" and lab.guide_hash(new) != lab.guide_hash(text):
            # Editing again while Claude's answer waits counts as your reply: Claude answers the new edit.
            change_text, cnl = read_doc(change) if change.exists() else ("", "\n")
            n = int((g.get("change") or {}).get("round") or 1)
            write_doc(change, change_text.rstrip("\n") + f"\n\n## Round {n}: your reply ({today()})\n\n"
                      "(You edited the guide book again instead of replying: the diff now shows all your "
                      "changes.)\n", cnl)
            g["change"] = {"state": "review", "round": n + 1, "since": time.time()}
            lab.save_guide_record(item_dir, g)
        return "guide_saved" if lab.guide_state(item_dir) in ("review", "waiting_you") else "guide_same"
    if action == "approve":
        if state != "unapproved" or form.get("h") != text_hash(read_doc(path)[0]):
            raise EditError("The guide book changed after you opened this page. Read it again before approving.")
        g["approved"], g["approved_at"] = True, time.time()
        lab.save_guide_record(item_dir, g)
        return "guide_approved"
    if action in ("reply", "agree", "undo"):
        if state != "waiting_you" and not (action == "undo" and state == "review"):
            raise EditError("There is no answer from Claude waiting for you right now.")
        ctext, newline = read_doc(change) if change.exists() else ("", "\n")
        if action != "undo" and form.get("h") != text_hash(ctext):
            raise EditError("The discussion changed after you opened this page. Read it again; your reply is kept.")
        reply = form.get("reply", "").strip()
        n = int((g.get("change") or {}).get("round") or 1)
        if action == "reply":
            if not reply:
                raise EditError("Write your reply first.")
            write_doc(change, ctext.rstrip("\n") + f"\n\n## Round {n}: your reply ({today()})\n\n{reply}\n", newline)
            g["change"] = {"state": "review", "round": n + 1, "since": time.time()}
        elif action == "agree":
            if reply:
                write_doc(change, ctext.rstrip("\n") + f"\n\n## You agreed ({today()})\n\n{reply}\n", newline)
            g["change"] = {**(g.get("change") or {}), "state": "apply", "agreed": time.time()}
        else:
            agreed = item_dir / lab.GUIDE_DIR / "agreed.md"
            if agreed.exists():
                write_doc(path, agreed.read_text(encoding="utf-8"), read_doc(path)[1] if path.exists() else "\n")
            else:
                path.unlink(missing_ok=True)
            lab.archive_guide_change(item_dir)
            for name in lab.pending_attachments(item_dir):        # attached for this change: gone with it
                attachments.remove(item_dir / ATTACH, name)
            g.pop("attached", None)
            g["change"] = None
        lab.save_guide_record(item_dir, g)
        return {"reply": "guide_replied", "agree": "guide_agreed", "undo": "guide_undone"}[action]
    raise EditError("Unknown action.")


def vscode_link(folder: str) -> str:
    """Opens the folder in VS Code (its vscode:// link; the browser asks first)."""
    return "vscode://file/" + quote(folder.replace("\\", "/"), safe="/:")


def take_card(meta: dict, item_dir: Path, title: str, progress) -> str:
    """For finished work: where the result is, and how to start the chat that gets it running."""
    if not (progress and progress.state == "DONE"):
        return ""
    if meta.get("project"):
        where = meta.get("project_path", "")
        intro = (f"Its changes are a patch for <b>{esc(meta['project'])}</b>; your project itself hasn't been "
                 "changed. Open the project in VS Code, start a new Claude chat there, and paste:")
        prompt = (f"The idea thinkerer finished “{title}” for this project as a patch, never run yet. Read "
                  f"{item_dir}\\REPORT.md first (read-only: {item_dir}). Then apply {item_dir}\\patches\\all.patch "
                  f"on a new branch (it is based on commit {meta.get('base_commit', '')[:10]}), run the tests "
                  "and fix what fails. I type any passwords or keys myself.")
    elif meta.get("home"):
        where = meta["home"]
        intro = (f"The app was copied to <code>{esc(where)}</code> with its history, and a <code>CLAUDE.md</code> "
                 "there tells a new chat everything it needs. Open the folder in VS Code, start a new Claude chat "
                 "there, and paste:")
        prompt = f"Let's get {title} running for the first time. Read CLAUDE.md and follow its first steps."
    else:
        return card("Take the result", f"<p>The app is in <code>{esc(str(item_dir / 'app'))}</code>. The final "
                                       "report below says how to take it.</p>")
    return card("Take the result",
                f"<p>{intro}</p><textarea readonly rows=\"3\">{esc(prompt)}</textarea>"
                f'<div class="buttons"><a class="btn main" href="{esc(vscode_link(where))}">Open '
                f"{esc(Path(where).name)} in VS Code</a></div>")


def page_work_item(site: Site, slug: str, error: str = "", answer: str = "", status: int = 200) -> View | None:
    item_dir = valid_item(site, slug)
    if item_dir is None:
        return None
    meta = lab.load_item(item_dir) or {}
    proposals = {p.name: p for p in load_proposals(site.proposals)}
    prop = proposals.get(meta.get("proposal"))
    title = prop.title if prop else slug
    progress_path = item_dir / "PROGRESS.md"
    text = read_doc(progress_path)[0] if progress_path.exists() else ""
    progress = parse_progress(text) if text else None
    steps = progress.steps if progress else []
    done = sum(s.done for s in steps)
    base = f"lab/{slug}"
    where = (f"Works on a copy of <b>{esc(meta['project'])}</b>; your real project is never changed. Changes come out "
             f"as patches in <code>lab\\{esc(slug)}\\patches\\</code>." if meta.get("project")
             else f"A new app in <code>lab\\{esc(slug)}\\app\\</code>.")
    out = ['<p class="crumbs"><a href="/work">In development</a> /</p>',
           f"<h1>{esc(title)} {badge(progress.state if progress else None)}</h1>",
           f'<p class="muted">{where}</p>', error_box(error)]
    if steps:
        out.append(meter(100 * done / len(steps)) + f'<p class="muted small">{done} of {len(steps)} steps done.</p>')
    elif progress is None:
        out.append("<p>Not planned yet. The first idle run on it writes the step plan.</p>")
    st = site.state()
    working = busy(site, st)
    if working:
        out.append('<div class="banner info">A run is working right now; the side panel shows what it is doing '
                   '(<a href="/activity">details</a>). This page refreshes by itself.</div>')
    if prop and prop.status == "APPROVED":
        controls = build_controls(site, st, prop.name, f"/work/{slug}")
        if controls:
            out.append(card("", controls))
        if not (progress and progress.state == "DONE"):
            out.append(council_card(site, st, prop.name, f"/work/{slug}"))
    out.append(guide_card(site, item_dir, slug, answer if status != 200 else ""))
    out.append(attachments_summary(site, attach_place(site, "work", slug)))
    if progress and progress.state == "BLOCKED":
        out.append(card("Question for you",
                        f'<div class="md">{md(progress.question or "(see PROGRESS.md below)", base)}</div>'
                        f'<form method="post" action="/work/{quote(slug)}">{hidden(site, h=text_hash(text))}'
                        f'<label for="answer">Your answer</label><textarea id="answer" name="answer">{esc(answer)}'
                        '</textarea><div class="buttons"><button class="btn ok">Send answer and continue</button></div>'
                        '<p class="muted small">Your answer goes into PROGRESS.md, and the item becomes active again.'
                        "</p></form>"))
    out.append(take_card(meta, item_dir, title, progress))
    report = item_dir / "REPORT.md"
    if report.exists():
        out.append(card("Final report", f'<div class="md">{md(read_doc(report)[0], base)}</div>'))
    if text:
        out.append(card("Progress", f'<div class="md">{md(split_head(text)[2], base)}</div>'))
    links = [f'<li><a href="/file/{quote(base)}/PROPOSAL.md">The approved proposal</a> (frozen copy)</li>']
    if (item_dir / "PLAN.md").exists():
        links.append(f'<li><a href="/file/{quote(base)}/PLAN.md">The outline</a> (PLAN.md: what each step builds)</li>')
    for f, label in ((council.REVIEW, "Gemini's review of the plan"), (council.SYNTHESIS, "What changed after it")):
        if (item_dir / f).exists():
            links.append(f'<li><a href="/file/{quote(base)}/{f}">{label}</a></li>')
    for sub, label in (("steps", "Step briefs and reports"), ("patches", "Patches for your project"),
                       ("app", "The app's files"), ("repo", "The project copy's files"),
                       ("alt-1", "Alternative attempt 1"), ("alt-2", "Alternative attempt 2")):
        if (item_dir / sub).exists():
            links.append(f'<li><a href="/file/{quote(base)}/{sub}">{label}</a></li>')
    out.append(card("Files", f'<ul>{"".join(links)}</ul><p class="muted small">Folder: '
                             f"<code>{esc(str(item_dir))}</code></p>"))
    blocked = bool(progress and progress.state == "BLOCKED")
    refresh = 20 if working else 60 if slug in keep_going(site) else 0
    return View(title, "".join(out), "work", status, refresh=0 if blocked else refresh)


def page_projects(site: Site) -> View:
    projects = load_projects(site.projects_file)
    if not projects:
        return View("Projects", "<h1>Projects</h1>" + card("", '<p class="muted">No projects registered in '
                                                             "<code>projects.toml</code>.</p>"), "projects")
    rows = []
    for name, p in projects.items():
        pa = audits.check_project(name, p)
        if not pa.git:
            state = '<span class="muted">not a git repository</span>'
        elif not pa.has_audits:
            state = '<span class="muted">none yet; an audit-setup proposal comes first</span>'
        elif pa.stale:
            state = f"{len(pa.scopes)} audits, {len(pa.stale)} stale (idle runs refresh them)"
        else:
            state = f"{len(pa.scopes)} audits, all current"
        privacy = f' <span class="badge s-blocked">privacy: {esc(p["privacy"])}</span>' if p.get("privacy") else ""
        rows.append(f"<tr><td><b>{esc(name)}</b>{privacy}</td><td><code>{esc(p.get('path', ''))}</code></td>"
                    f"<td>{state}</td></tr>")
    table = ('<div class="table"><table><thead><tr><th>Project</th><th>Folder</th><th>Audits</th></tr></thead>'
             f'<tbody>{"".join(rows)}</tbody></table></div>')
    note = ('<p class="muted small">Registered in <code>projects.toml</code>. Idle runs never change these folders, '
            "except audit files under <code>.claude_audits\\</code>. Work on a project happens in a copy under "
            "<code>lab\\</code>.</p>")
    return View("Projects", "<h1>Projects</h1>" + card("", table + note), "projects")


def page_file(site: Site, rel: str) -> View | None:
    path = resolve_file(site, rel)
    if path is None:
        return None
    root = site.root.resolve()
    relp = path.relative_to(root).as_posix()
    parts = relp.split("/")
    crumbs = " / ".join(f'<a href="/file/{quote("/".join(parts[:i + 1]))}">{esc(p)}</a>'
                        for i, p in enumerate(parts[:-1]))
    out = [f'<p class="crumbs">{crumbs}{" /" if crumbs else ""}</p>', f"<h1>{esc(parts[-1])}</h1>"]
    if path.is_dir():
        entries = sorted((p for p in path.iterdir() if not p.name.lower().startswith(".git")),
                         key=lambda p: (p.is_file(), p.name.lower()))
        rows = []
        for p in entries:
            child = f"{relp}/{p.name}"
            href = "/file/" + quote(child) if p.is_dir() else route_for(child)
            size = "folder" if p.is_dir() else f"{max(1, round(p.stat().st_size / 1024))} KB"
            rows.append(f'<li><a href="{esc(href)}">{esc(p.name)}{"/" if p.is_dir() else ""}</a> '
                        f'<span class="muted small">{size}</span></li>')
        out.append(card("", f'<ul>{"".join(rows)}</ul>' if rows else '<p class="muted">Empty folder.</p>'))
    else:
        size = path.stat().st_size
        raw = path.read_bytes()[:2_000_000]
        if size > 2_000_000:
            out.append(card("", f'<p class="muted">Too large to show here ({size // 1024} KB).</p>'))
        elif b"\0" in raw[:8192]:
            out.append(card("", f'<p class="muted">A binary file ({max(1, size // 1024)} KB).</p>'))
        else:
            text = raw.decode("utf-8", "replace").replace("\r\n", "\n")
            if path.suffix.lower() == ".md":
                out.append(card("", f'<div class="md">{md(text, posixpath.dirname(relp))}</div>'))
            else:
                out.append(card("", f"<pre><code>{esc(text)}</code></pre>"))
        if raw_file(site, relp):
            out.append(f'<p><a class="btn" href="/raw/{quote(relp)}">Open or download the file</a></p>')
    out.append(f'<p class="muted small"><code>{esc(str(path))}</code></p>')
    return View(parts[-1], "".join(out))


def raw_file(site: Site, rel: str) -> Path | None:
    """A file /raw/ may send as it is: one you attached, or a picture of a planned look."""
    path = resolve_file(site, rel)
    if path is None or not path.is_file():
        return None
    parts = path.relative_to(site.root.resolve()).parts
    if len(parts) >= 4 and (parts[:2] == ("ideas", ATTACH) or (parts[0] == "lab" and parts[2] == ATTACH)):
        return path
    if len(parts) == 4 and parts[0] == "lab" and parts[2] == shots.DESIGN_DIR and parts[3] in shots.SIZES:
        return path                                       # the runner's pictures of a planned look
    return None


def size_text(n: int) -> str:
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(1, round(n / 1024))} KB"


def attachment_rows(site: Site, place: AttachPlace, controls: bool) -> str:
    """The attachments as a list: a thumbnail for images, the comment, and (controls) the forms to
    change the comment or remove one."""
    pending = set(lab.pending_attachments(place.item_dir)) if place.item_dir else None
    rows = []
    for e in attachments.load(place.folder):
        name, folder = e["name"], e.get("kind") == "folder"
        rel = f"{place.shown}/{name}"
        image = not folder and Path(name).suffix.lower() in IMAGE_TYPES
        href = f"/raw/{quote(rel)}" if image else f"/file/{quote(rel)}"
        thumb = f'<a href="{href}"><img class="thumb" src="/raw/{quote(rel)}" alt=""></a>' if image else ""
        size = (f"{e.get('files', 0)} files, " if folder else "") + size_text(int(e.get("bytes") or 0))
        skipped = e.get("skipped") or {}
        if skipped:
            size += "; skipped " + ", ".join(f"{n} {why}" for why, n in skipped.items())
        state = ""
        if pending is not None:
            state = (' <span class="badge s-revise">waiting for Claude and you to agree</span>' if name in pending
                     else ' <span class="badge s-ok">in the agreed plan</span>')
        row = (f'<li>{thumb}<a class="title" href="{href}">{esc(name)}{"/" if folder else ""}</a>{state} '
               f'<span class="muted small">{esc(size)} · added {esc(e.get("added", ""))}</span>'
               f'<div class="note">{esc(e.get("note") or "(no comment)")}</div>')
        if controls and not place.closed and (pending is None or name in pending):
            row += (f'<details><summary class="small">Edit the comment or remove it</summary>'
                    f'<form method="post" action="{place.here}">{hidden(site, name=name)}'
                    f'<textarea name="note" required>{esc(e.get("note", ""))}</textarea><div class="buttons">'
                    '<button class="btn" name="action" value="note">Save the comment</button>'
                    '<button class="btn bad" name="action" value="remove" formnovalidate>Remove it</button>'
                    "</div></form></details>")
        rows.append(row + "</li>")
    return f'<ul class="list att">{"".join(rows)}</ul>' if rows else ""


def attachments_summary(site: Site, place: AttachPlace | None) -> str:
    """The card on a proposal's or a work item's page: the attachments, and the way to add more."""
    if place is None:
        return ""
    rows = attachment_rows(site, place, controls=False)
    if not rows:
        return "" if place.closed else card("", f'<p class="muted small">📎 <a href="{place.here}">Attach files</a>: '
                                                "your own code, a picture of the screen you want, notes, each with "
                                                "your comment on what to take from it.</p>")
    label = "See the files" if place.closed else "Add or change files"
    return card("📎 Your attachments", rows + f'<div class="buttons"><a class="btn" href="{place.here}">{label}</a></div>')


ATTACH_NOTE = ("They stay on this PC. Claude sees them only when a run opens one, like the rest of the idea; "
               "they are never sent to Gemini, and no run may change them.")


def page_attach(site: Site, kind: str, key: str) -> View | None:
    place = attach_place(site, kind, key)
    if place is None:
        return None
    out = [f'<p class="crumbs"><a href="{place.page}">{esc(place.label)}</a> /</p>', "<h1>📎 Attachments</h1>"]
    if place.kind == "idea":
        line = next((ln for _, ln in load_inbox(site.inbox) if attachments.idea_key(ln) == place.key), "")
        out.append(f"<blockquote>{inline(line)}</blockquote>")
    out.append(card("", f"<p>{esc(place.use)}</p><p class=\"muted small\">{esc(ATTACH_NOTE)}</p>"))
    rows = attachment_rows(site, place, controls=True)
    if rows:
        out.append(card("Attached", rows))
    applying = place.item_dir is not None and lab.guide_state(place.item_dir) == "apply"
    if place.closed or applying:
        out.append(error_box(ERRORS["attach_apply" if applying else place.closed]))
        return View("Attachments", "".join(out), {"idea": "ideas", "proposal": "proposals"}.get(place.kind, "work"))
    example = ("What it is and what to take from it, e.g. “my current parser: keep its date handling” or "
               "“the main screen should look like this, but darker”.")
    upload = (f'<form method="post" action="{place.here}" enctype="multipart/form-data">{hidden(site, action="upload")}'
              '<label for="files">Files</label><input type="file" id="files" name="files" multiple required>'
              '<label for="unote">Your comment</label>'
              f'<textarea id="unote" name="note" required placeholder="{esc(example)}"></textarea>'
              '<p class="muted small">Up to 20 MB a file and 30 MB at once. Files sent together share the comment; '
              "you can change each one's afterwards.</p>"
              '<div class="buttons"><button class="btn main">Attach</button></div></form>')
    copy = ('<details><summary>Or copy a folder (or a file) from this PC</summary>'
            f'<form method="post" action="{place.here}">{hidden(site, action="folder")}'
            '<label for="path">Its full path</label>'
            '<input type="text" id="path" name="path" required placeholder="C:\\Users\\you\\code\\my-app">'
            '<label for="fnote">Your comment</label>'
            f'<textarea id="fnote" name="note" required placeholder="{esc(example)}"></textarea>'
            '<p class="muted small">A snapshot is copied, so later changes to the original aren\'t seen. Skipped: '
            "version control, dependencies (node_modules, venv), build output, binaries, files over 2 MB and "
            "anything that looks like a key or password. Up to 3,000 files and 50 MB. Your registered projects "
            "can't be copied: choose the project when you add an idea, so runs read it where it is, under its "
            "own privacy rules.</p>"
            '<div class="buttons"><button class="btn">Copy it</button></div></form></details>')
    out.append(card("Attach more" if rows else "Attach files", upload + copy))
    return View("Attachments", "".join(out), {"idea": "ideas", "proposal": "proposals"}.get(place.kind, "work"))


# ---------- HTTP ----------

def log_error(site: Site) -> None:
    try:
        site.logs.mkdir(parents=True, exist_ok=True)
        with (site.logs / "webui-errors.log").open("a", encoding="utf-8") as f:
            f.write(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')}\n{traceback.format_exc()}\n")
    except OSError:
        pass


def start_whole(site: Site, slug: str) -> bool | None:
    """Turn on "build the whole project" for an approved proposal and start a scheduler pass now.
    True: started; False: a run is working, so the flag waits for it; None: not approved."""
    with EDIT_LOCK:
        name = f"{slug}.md"
        path = valid_proposal(site, name)
        if path is None or parse_proposal(name, read_doc(path)[0]).status != "APPROVED":
            return None
        set_keep_going(site, slug, True)
        if busy(site, site.state()):
            return False
        site.launch(PASS)
        site.launched = time.time()
        return True


def kick(site: Site, slug: str | None = None) -> bool:
    """Start a scheduler pass now if a whole-project build (this one, or any) may be waiting on what
    you just did, instead of leaving it for the next 15-minute check. True if a pass was started."""
    builds = keep_going(site)
    with EDIT_LOCK:
        if not builds or (slug is not None and slug not in builds) or site.pause.exists() \
                or busy(site, site.state()):
            return False
        site.launch(PASS)
        site.launched = time.time()
        return True


def change_limits(site: Site, form: dict) -> str | None:
    """The window-size choice for the day or the night (form "period"), "Max + the whole week", or the
    night hours. Returns the query for the page it goes back to, or None for a choice that doesn't
    exist. A change that raises the limits in effect now starts a pass, for a build waiting on them."""
    key, night = form.get("key"), form.get("period") == "night"
    prefix = "night_" if night else ""
    before = site.config()["quota"]
    with EDIT_LOCK:
        s = settings(site)
        if key == "own_window_cap":
            try:
                cap = int(form.get("value", ""))
            except ValueError:
                return None
            if cap not in CAP_CHOICES:
                return None
            s.pop(prefix + "whole_week_until", None)               # picking a size ends "the whole week"
            s[prefix + "own_window_cap"] = cap
            done = f"{prefix}cap_{cap}"
        elif key == "whole_week":
            # Lasts until the weekly reset it was turned on in, so it can't be forgotten into next week.
            reading = site.state()["reading"]
            seven = reading.seven_day if reading else None
            if not (seven and seven.resets_at > time.time()):
                return "err=no_week"
            if night and "night_own_window_cap" not in s and "night_whole_week_until" not in s:
                s["night_own_window_cap"] = own_cap_choice(site, "night")   # what the night goes back to
            s[prefix + "whole_week_until"] = seven.resets_at
            done = f"{prefix}week_on"
        elif key == "weekly_ceiling":                               # one choice for day and night
            try:
                top = int(form.get("value", ""))
            except ValueError:
                return None
            if top not in WEEK_CHOICES:
                return None
            s["weekly_ceiling"] = top
            done = f"top_{top}"
        else:
            start, end = form.get("start", ""), form.get("end", "")
            if not (HHMM.match(start) and HHMM.match(end)) or start == end:
                return "err=night_hours"
            s["night_start"], s["night_end"] = start, end
            done = "night_hours"
        write_json(site.state_dir / "settings.json", s)
    after = site.config()["quota"]
    raised = after["own_window_cap"] > before["own_window_cap"] or \
        after["weekly_ceiling"] > before["weekly_ceiling"] or \
        (before.get("weekly_pace", True) and not after.get("weekly_pace", True))
    started = raised and kick(site)
    return f"done={done}{'_now' if started and done != 'night_hours' else ''}"


def council_action(site: Site, form: dict, fresh: bool) -> str:
    """A button on the "Gemini review of the plan" card. Returns the query for the page it goes back to."""
    if not fresh:
        return "err=stale"
    slug, action = form.get("slug", ""), form.get("action", "")
    name = f"{slug}.md"
    path = valid_proposal(site, name)
    if path is None or parse_proposal(name, read_doc(path)[0]).status != "APPROVED":
        return "err=notapproved"
    if action in ("on", "retry") and privacy_of(site, name) == "strict":
        return "err=strict"
    with EDIT_LOCK:
        st = site.state()
        if busy(site, st):
            return "err=busy"                    # a run may be writing item.json right now
        item_dir = valid_item(site, slug)
        item = (lab.load_item(item_dir) or {}) if item_dir else {}
        state = (item.get("council") or {}).get("state")
        if action == "on":
            council.set_wanted(site.lab, slug, True)
            if item_dir and state in ("done", "skipped", "failed"):
                council.record(item_dir, item, state=None, note="")
        elif action == "off":
            council.set_wanted(site.lab, slug, False)
        elif action == "accept" and item_dir and state == "warn":
            council.record(item_dir, item, state="accepted", note="you checked the flagged items")
        elif action == "retry" and item_dir:
            council.set_wanted(site.lab, slug, True)
            council.record(item_dir, item, state=None, note="")
        elif action == "skip" and item_dir:
            council.record(item_dir, item, state="skipped", note="you skipped the review")
        else:
            return "err=gone"
        if slug in keep_going(site) and action in ("accept", "retry", "skip", "on"):
            site.launch(PASS)                       # a whole-project build goes on right away
            site.launched = time.time()
    return f"done=council_{action}"


def start_plan(site: Site, name: str) -> bool:
    """"Plan only" right after approving: one manual run of the plan phase, if it's next."""
    with EDIT_LOCK:
        st = site.state()
        if busy(site, st):
            return False
        task = task_for(next_tasks(site, site.config(), st), "execute", proposal=name)
        if not task or task.data["phase"] != "plan":
            return False
        site.launch(one_run("execute", target_of(task)))
        site.launched = time.time()
        return True


# The parts of pages that LIVE_JS keeps up to date: /live/<name>?here=<the page's path> returns the
# part's HTML, made as when the page was loaded.
LIVE: dict[str, Callable[[Site, str], str]] = {"side": side_live, "home": home_live, "activity": activity_live,
                                               "work": work_live}


class Handler(BaseHTTPRequestHandler):
    server_version = "IdeaThinkerer/1"

    def log_message(self, format, *args):                 # noqa: A002  (no console under pythonw)
        pass

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    # --- plumbing ---

    def dispatch(self, method: str) -> None:
        self.server.last_request = time.time()
        site, port = self.server.site, self.server.server_address[1]
        hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
        if self.headers.get("Host", "") not in hosts:      # refuses DNS-rebinding tricks
            return self.send_text(400, "Unexpected Host header.")
        url = urlsplit(self.path)
        path = unquote(url.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if method == "GET":
                return self.get(site, path, query)
            origin = self.headers.get("Origin")
            form = self.read_form()       # read before any refusal: Windows resets a socket closed unread
            if origin and origin not in tuple(f"http://{h}" for h in hosts):
                return self.send_text(403, f"Refused: this request came from {origin}, not from the Idea "
                                           "thinkerer page. Nothing was changed. Go back, reload the page "
                                           "and try again.")
            return self.post(site, path, form)
        except Exception:                                  # noqa: BLE001
            log_error(site)
            self.send_view(site, View("Error", error_box("Something went wrong. The details are in "
                                                         "logs\\webui-errors.log."), status=500), path)

    def read_form(self) -> dict:
        """The posted fields; an upload's files go to self.files as [(field, filename, data)]."""
        n = int(self.headers.get("Content-Length") or 0)
        ctype = self.headers.get("Content-Type", "")
        self.files: list = []
        if ctype.lower().startswith("multipart/form-data"):
            if n > MAX_BODY:                  # read it all anyway: Windows resets a socket closed unread
                while n > 0:
                    chunk = self.rfile.read(min(n, 1 << 20))
                    if not chunk:
                        break
                    n -= len(chunk)
                return {"_too_large": "1"}
            form, self.files = parse_multipart(self.rfile.read(n), ctype)
            return form
        data = self.rfile.read(min(n, 256_000)).decode("utf-8", "replace")
        return {k: v[0] for k, v in parse_qs(data, keep_blank_values=True).items()}

    def send_raw(self, site: Site, rel: str) -> None:
        """An attached file as it is: images to show, anything else to download (never run as a page)."""
        path = raw_file(site, rel)
        if path is None:
            return self.send_view(site, None, "/raw/" + rel)
        ctype = IMAGE_TYPES.get(path.suffix.lower())
        how = "inline" if ctype else "attachment"
        self.send_bytes(200, path.read_bytes(), ctype or "application/octet-stream",
                        {"Content-Disposition": f"{how}; filename*=UTF-8''{quote(path.name)}"})

    def send_bytes(self, status: int, data: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(status)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        # Not "no-referrer": with it, browsers send "Origin: null" on form posts, which the origin
        # check below then refuses. "same-origin" keeps the real origin on our own forms only.
        self.send_header("Referrer-Policy", "same-origin")
        self.end_headers()
        self.wfile.write(data)

    def send_text(self, status: int, text: str) -> None:
        self.send_bytes(status, text.encode("utf-8"), "text/plain; charset=utf-8")

    def send_view(self, site: Site, view: View | None, here: str, query: dict | None = None) -> None:
        query = query or {}
        if view is None:
            view = View("Not found", "<h1>Not found</h1>" + card("", '<p>Nothing here. <a href="/">Home</a></p>'),
                        status=404)
        error = ERRORS.get(query.get("err", ""), "")
        page = render(site, view, here, notice=query.get("done", ""), error=error)
        self.send_bytes(view.status, page.encode("utf-8"), "text/html; charset=utf-8")

    def redirect(self, location: str) -> None:
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    # --- routes ---

    def get(self, site: Site, path: str, query: dict) -> None:
        if path == "/health":
            return self.send_bytes(200, json.dumps({"app": APP}).encode(), "application/json")
        pages = {"/": page_home, "/proposals": page_proposals, "/ideas": page_ideas, "/work": page_work,
                 "/projects": page_projects, "/activity": page_activity, "/settings": page_settings}
        if path in pages:
            return self.send_view(site, pages[path](site), path, query)
        if path == "/profile":                                 # the old Profile tab is part of Settings now
            return self.redirect("/settings#you")
        if path == "/static/live.js":
            return self.send_bytes(200, LIVE_JS.encode("utf-8"), "text/javascript; charset=utf-8")
        m = re.fullmatch(r"/live/([a-z]+)", path)
        if m and m.group(1) in LIVE:
            here = query.get("here", "/")
            here = here if here.startswith("/") and not here.startswith("//") else "/"
            return self.send_bytes(200, LIVE[m.group(1)](site, here).encode("utf-8"), "text/html; charset=utf-8")
        m = re.fullmatch(r"/work/([^/]+)/guide", path)
        if m:
            return self.send_view(site, page_guide_edit(site, m.group(1)), path, query)
        m = re.fullmatch(r"/(proposals|work)/([^/]+)", path)
        if m:
            view = (page_proposal if m.group(1) == "proposals" else page_work_item)(site, m.group(2))
            return self.send_view(site, view, path, query)
        m = re.fullmatch(r"/attach/(idea|proposal|work)/([^/]+)", path)
        if m:
            return self.send_view(site, page_attach(site, m.group(1), m.group(2)), path, query)
        if path.startswith("/file/"):
            return self.send_view(site, page_file(site, path[len("/file/"):]), path, query)
        if path.startswith("/raw/"):
            return self.send_raw(site, path[len("/raw/"):])
        return self.send_view(site, None, path)

    def post(self, site: Site, path: str, form: dict) -> None:
        fresh = secrets.compare_digest(form.get("t", ""), site.token)
        back = form.get("back", "/")
        back = back if back.startswith("/") and not back.startswith("//") else "/"
        target = quote(back.split("?")[0])
        if path == "/run":
            return self.redirect(f"{target}?{self.start_run(site, form, fresh)}")
        if path == "/settings":
            if form.get("key") == "about":
                return self.post_about(site, form, fresh)
            if not fresh:
                return self.redirect(f"{target}?err=stale")
            if form.get("key") in ("own_window_cap", "whole_week", "night_hours", "weekly_ceiling"):
                query = change_limits(site, form)
                return self.send_view(site, None, path) if query is None else self.redirect(f"{target}?{query}")
            if form.get("key") != "start_windows":
                return self.send_view(site, None, path)
            on = form.get("on") == "1"
            with EDIT_LOCK:
                write_json(site.state_dir / "settings.json", {**settings(site), "start_windows": on})
            started = on and kick(site)
            return self.redirect(f"{target}?done=windows_{'on_now' if started else 'on' if on else 'off'}")
        if path == "/council":
            return self.redirect(f"{target}?{council_action(site, form, fresh)}")
        if path == "/keep-going":
            if not fresh:
                return self.redirect(f"{target}?err=stale")
            slug = form.get("slug", "")
            if form.get("on") != "1":
                with EDIT_LOCK:
                    set_keep_going(site, slug, False)
                return self.redirect(f"{target}?done=stopped")
            started = start_whole(site, slug)
            return self.redirect(f"{target}?" + ("err=notapproved" if started is None
                                                 else "done=building" if started else "done=queued"))
        if path == "/pause":
            if not fresh:
                return self.redirect(f"{target}?err=stale")
            on = form.get("on") == "1"
            with EDIT_LOCK:
                if on:
                    # A running step sees this within seconds and wraps up (claude_run.PAUSE).
                    write_text(site.pause, f"Paused from the web UI on {time.strftime('%Y-%m-%d %H:%M')}. "
                                           "Delete this file, or press resume in the UI, to resume.\n")
                    notice = "paused_running" if run_in_progress(site.state()) else "paused"
                else:
                    site.pause.unlink(missing_ok=True)
                    notice = "resumed"
                    if not busy(site, site.state()):  # start a pass now instead of at the next check
                        site.launch(PASS)
                        site.launched = time.time()
                        notice = "resumed_now"
            return self.redirect(f"{target}?done={notice}")
        m = re.fullmatch(r"/proposals/([^/]+)", path)
        if m:
            return self.post_proposal(site, m.group(1), form, fresh, path)
        m = re.fullmatch(r"/work/([^/]+)/guide", path)
        if m:
            return self.post_guide(site, m.group(1), form, fresh, path)
        m = re.fullmatch(r"/work/([^/]+)", path)
        if m:
            return self.post_answer(site, m.group(1), form, fresh, path)
        if path == "/ideas":
            return self.post_idea(site, form, fresh, path)
        m = re.fullmatch(r"/attach/(idea|proposal|work)/([^/]+)", path)
        if m:
            return self.post_attach(site, m.group(1), m.group(2), form, fresh)
        return self.send_view(site, None, path)

    def post_about(self, site: Site, form: dict, fresh: bool) -> None:
        """Saves "About you" (ideas\\about-me.md), unless it changed since the page was opened."""
        text = form.get("text", "").replace("\r\n", "\n")

        def again(error: str, status: int) -> None:
            self.send_view(site, page_settings(site, error, text, status), "/settings")

        if not fresh:
            return again(STALE, 403)
        if len(text) > MAX_ABOUT:
            return again(f"That's longer than {MAX_ABOUT:,} characters. Shorten it a little.", 400)
        path = site.ideas / "about-me.md"
        with EDIT_LOCK:
            current, newline = read_doc(path) if path.exists() else ("", "\n")
            if form.get("h") != text_hash(current):
                return again("About you changed after you opened this page. Your text is kept below; save it "
                             "again to replace the newer version.", 409)
            try:
                write_doc(path, text.rstrip() + "\n", newline)
            except EditError as e:
                return again(str(e), 500)
        self.redirect("/settings?done=about#you")

    def post_attach(self, site: Site, kind: str, key: str, form: dict, fresh: bool) -> None:
        place = attach_place(site, kind, key)
        if place is None:
            return self.send_view(site, None, f"/attach/{kind}/{key}")
        if form.get("_too_large"):
            return self.redirect(f"{place.here}?err=attach_big")
        if not fresh:
            return self.redirect(f"{place.here}?err=stale")
        with EDIT_LOCK:
            query = attach_action(site, place, form, self.files)
        if query == "done=attached_review":
            kick(site, place.key)             # a whole-project build waiting on the guide answers it now
        self.redirect(f"{place.here}?{query}")

    def start_run(self, site: Site, form: dict, fresh: bool) -> str:
        """A "Do it now" click. Only a task the scheduler would pick next can be started, and only one
        at a time. Returns the query string for the page it goes back to."""
        if not fresh:
            return "err=stale"
        with EDIT_LOCK:
            st = site.state()
            if busy(site, st):
                return "err=busy"
            kind, target = form.get("kind", ""), form.get("target", "")
            if not any(t.kind == kind and target_of(t) == target for t in next_tasks(site, site.config(), st)):
                return "err=gone"
            site.launch(one_run(kind, target))
            site.launched = time.time()
        return "done=started"

    def post_proposal(self, site: Site, name: str, form: dict, fresh: bool, here: str) -> None:
        file = valid_proposal(site, name)
        note, priority, action = form.get("note", ""), form.get("priority", ""), form.get("action", "")

        def again(error: str, status: int) -> None:
            self.send_view(site, page_proposal(site, name, error, note, priority, status), here)

        if file is None:
            return self.send_view(site, None, here)
        if not fresh:
            return again(STALE, 403)
        with EDIT_LOCK:
            text, newline = read_doc(file)
            if form.get("h") != text_hash(text):
                return again("This proposal changed after you opened it, probably because an idle run revised "
                             "it. Read the new version below; your note is kept.", 409)
            try:
                write_doc(file, decide_proposal(text, action, note, priority, today()), newline)
            except EditError as e:
                return again(str(e), 400)
        notice = action
        if action == "APPROVED":
            with EDIT_LOCK:
                council.set_wanted(site.lab, name[:-3],
                                   form.get("council") == "1" and privacy_of(site, name) != "strict")
        then = form.get("then", "wait")
        if action == "APPROVED" and then == "all":
            notice = "APPROVED_" + ("all" if start_whole(site, name[:-3]) else "queued")
        elif action == "APPROVED" and then == "plan":
            notice = "APPROVED_" + ("plan" if start_plan(site, name) else "busy")
        self.redirect(f"/proposals/{quote(name)}?done={notice}")

    def post_answer(self, site: Site, slug: str, form: dict, fresh: bool, here: str) -> None:
        item_dir = valid_item(site, slug)
        answer = form.get("answer", "")

        def again(error: str, status: int) -> None:
            self.send_view(site, page_work_item(site, slug, error, answer, status), here)

        if item_dir is None or not (item_dir / "PROGRESS.md").exists():
            return self.send_view(site, None, here)
        if not fresh:
            return again(STALE, 403)
        with EDIT_LOCK:
            text, newline = read_doc(item_dir / "PROGRESS.md")
            if form.get("h") != text_hash(text):
                return again("PROGRESS.md changed after you opened this page. Check it below; your answer is "
                             "kept.", 409)
            try:
                write_doc(item_dir / "PROGRESS.md", answer_question(text, answer, today()), newline)
            except EditError as e:
                return again(str(e), 400)
        self.redirect(f"/work/{quote(slug)}?done=" + ("answer_now" if kick(site, slug) else "answer"))

    def post_guide(self, site: Site, slug: str, form: dict, fresh: bool, here: str) -> None:
        item_dir = valid_item(site, slug)
        if item_dir is None or not (item_dir / lab.GUIDE).exists():
            return self.send_view(site, None, here)

        def again(error: str, status: int) -> None:
            if form.get("action") == "save":
                return self.send_view(site, page_guide_edit(site, slug, error, form.get("text", ""), status), here)
            self.send_view(site, page_work_item(site, slug, error, form.get("reply", ""), status), here)

        if not fresh:
            return again(STALE, 403)
        with EDIT_LOCK:
            try:
                notice = guide_action(site, item_dir, form)
            except EditError as e:
                return again(str(e), 409)
        if notice in ("guide_saved", "guide_approved", "guide_replied", "guide_agreed", "guide_undone"):
            kick(site, slug)
        self.redirect(f"/work/{quote(slug)}?done={notice}")

    def post_idea(self, site: Site, form: dict, fresh: bool, here: str) -> None:
        idea, project = form.get("idea", ""), form.get("project", "")

        def again(error: str, status: int) -> None:
            self.send_view(site, page_ideas(site, error, idea, project, status), here)

        if not fresh:
            return again(STALE, 403)
        with EDIT_LOCK:
            try:
                text, newline = read_doc(site.inbox)
            except FileNotFoundError:
                text, newline = "# Inbox\n\n## Your ideas\n", "\n"
            try:
                write_doc(site.inbox, add_idea(text, idea, project, list(load_projects(site.projects_file))),
                          newline)
            except EditError as e:
                return again(str(e), 400)
        self.redirect("/ideas?done=idea")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False      # on Windows, reuse would let a second server share the port

    def __init__(self, site: Site, port: int = PORT):
        self.site = site
        self.last_request = time.time()
        super().__init__(("127.0.0.1", port), Handler)

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)        # skips HTTPServer's slow reverse DNS lookup
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]

    def handle_error(self, request, client_address):
        log_error(self.site)


# ---------- starting it ----------

def say(text: str) -> None:
    if sys.stdout:
        print(text)


def tell(text: str) -> None:
    """A message the user sees even under pythonw.exe, which has no console."""
    if sys.stdout:
        print(text)
    else:
        ctypes.windll.user32.MessageBoxW(None, text, "Idea thinkerer", 0x10)


def already_running(port: int) -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://127.0.0.1:{port}/health", timeout=3) as r:
            return json.loads(r.read()).get("app") == APP
    except (OSError, ValueError):
        return False


def watchdog(server: Server, idle_exit: float = IDLE_EXIT) -> None:
    while True:
        time.sleep(30)
        if time.time() - server.last_request > idle_exit:
            server.shutdown()
            return


def serve(site: Site, port: int, open_browser: bool) -> int:
    url = f"http://127.0.0.1:{port}/"
    try:
        server = Server(site, port)
    except OSError:
        if already_running(port):
            if open_browser:
                webbrowser.open(url)
            say(f"Already running at {url}")
            return 0
        tell(f"Port {port} is in use by another program. Start the UI with --port and another number.")
        return 1
    threading.Thread(target=watchdog, args=(server,), daemon=True).start()
    if open_browser:
        webbrowser.open(url)
    say(f"Idea thinkerer at {url}. It stops after 3 hours without a page view; Ctrl+C stops it now.")
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def make_shortcut() -> int:
    from schedule import ps, q                       # PowerShell helpers
    pythonw = Path(python_exe()).with_name("pythonw.exe")
    script = f"""
$d = [Environment]::GetFolderPath('Desktop')
$p = Join-Path $d 'Idea thinkerer.lnk'
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($p)
$s.TargetPath = {q(pythonw)}
$s.Arguments = {q('"' + str(RUNNER / 'webui.py') + '"')}
$s.WorkingDirectory = {q(ROOT)}
$s.Description = 'Open the idea thinkerer page (idle scheduler)'
$s.Save()
$p
"""
    out = ps(script)
    if out.returncode != 0:
        print(out.stderr.strip())
        return 1
    print(f"Shortcut created: {out.stdout.strip()}")
    return 0


def main() -> int:
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", nargs="?", choices=["serve", "shortcut"], default="serve")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    a = parser.parse_args()
    if a.command == "shortcut":
        return make_shortcut()
    return serve(Site(), a.port, not a.no_browser)


if __name__ == "__main__":
    sys.exit(main())
