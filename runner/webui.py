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
is {"own_window_cap": 10–100, "weekly_ceiling": 10–98, "right_now": {...}} (config.right_now)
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
import fnmatch
import time
import tomllib
import traceback
import urllib.request
import webbrowser
from dataclasses import dataclass, field, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, quote, unquote, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

import activity as live                                                # noqa: E402
import attachments                                                     # noqa: E402
import audits                                                        # noqa: E402
import banana                                                        # noqa: E402
import calls                                                           # noqa: E402
import claude_run                                                      # noqa: E402
import conversation                                                    # noqa: E402
import copies                                                          # noqa: E402
import costs                                                           # noqa: E402
import council                                                         # noqa: E402
import drawings                                                        # noqa: E402
import gemini                                                          # noqa: E402
import idle_runner                                                     # noqa: E402
import intake                                                          # noqa: E402
import investigate                                                     # noqa: E402
import lab                                                             # noqa: E402
import maps                                                            # noqa: E402
import mapstage                                                        # noqa: E402
import players                                                         # noqa: E402
import homelooks                                                       # noqa: E402
import manual                                                        # noqa: E402
import mapview                                                         # noqa: E402
import projectwork                                                     # noqa: E402
import rules                                                           # noqa: E402
import shots                                                       # noqa: E402
import taste                                                       # noqa: E402
from common import (NOWIN, ROOT, RUNNER, local, minutes, python_exe, read_json, write_json,  # noqa: E402
                    write_text)
from config import (CAP_MIN, CAP_TOP, HHMM, PLAYERS, WEEK_MIN, WHOLE_WEEK_CEILING, apply_settings,  # noqa: E402
                    cap_value, load_config, load_projects, night_hours, period_at, period_settings,
                    player_limits, right_now, week_value)
from decide import (Snapshot, decide_all, line_end, pace_line, pace_rate,  # noqa: E402
                    pace_reaches, quota_gate)
from tasks import (SECTIONS, SETUP_KIND, is_look_step, load_inbox, load_proposals, parse_inbox,  # noqa: E402
                   parse_progress, parse_proposal, plan_tasks, slugify)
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
EDIT_LOCK = threading.RLock()   # re-entrant: an error page rendered under it may settle a project (Gemini review 12-14)
# The only script is the app's own /static/live.js, and it may only fetch from this app.
CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; script-src 'self'; "
       "connect-src 'self'; form-action 'self'; frame-src 'self'; frame-ancestors 'none'; base-uri 'none'")
# An app's manual (manual.py) is a page Claude wrote: no script at all, nothing from anywhere, in a
# sandbox of its own, whatever it holds.
MANUAL_CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src data:; form-action 'none'; "
              "frame-ancestors 'self'; base-uri 'none'; sandbox allow-popups allow-popups-to-escape-sandbox")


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
        return "/idea/" + quote(parts[2][:-3]) + "?tab=proposal"
    if parts[0] == "lab" and (len(parts) == 2 or (len(parts) == 3 and parts[2] == "PROGRESS.md")):
        return "/idea/" + quote(parts[1]) + ("?tab=progress" if len(parts) == 3 else "")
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


def change_idea(text: str, old: str, new: str, project: str = "", projects=()) -> str:
    """Change an idea's line in inbox.md, or remove it when `new` is empty (the user's request of
    2026-12-14: ideas editable in the app). Only the first "- old" bullet under a known section."""
    lines = text.split("\n")
    origin, at = None, None
    for n, raw in enumerate(lines):
        line = raw.strip()
        if line.startswith("## "):
            origin = line[3:].strip().lower() in SECTIONS
        elif origin and line.startswith("- ") and line[2:].strip() == old:
            at = n
            break
    if at is None:
        raise EditError("That idea isn't in the inbox any more.")
    if not " ".join(new.split()):
        del lines[at]
        return "\n".join(lines)
    add_idea("\n".join(lines[:at] + lines[at + 1:]), new, project, projects)   # the same checks as a new idea
    idea = " ".join(new.split())
    if project and f"`{project}`" not in idea:
        idea += f" (project `{project}`)"
    lines[at] = lines[at][:len(lines[at]) - len(lines[at].lstrip())] + "- " + idea
    return "\n".join(lines)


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
    restart: Callable | None = None       # () -> None: restart the web UI after updating _claude (NEXT-PLAN 7)
    chats: costs.Chats | None = None      # your Claude Code transcripts, priced (costs.py)
    gemini: gemini.Quota | None = None    # your Gemini quota from `agy usage` (gemini.py)
    token: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    launched: float = 0.0                 # when the last "Do it now" run was started

    def __post_init__(self):
        self.root = Path(self.root)
        self.problems = self.problems or idle_runner.status_problems
        self.activity = self.activity or claude_run.last_activity
        self.launch = self.launch or launch_run
        # A copy of the project (the tests' kind) reads no transcripts and asks agy nothing unless
        # it's given them.
        real = self.root.resolve() == ROOT.resolve()
        self.chats = self.chats or (costs.CHATS if real else costs.Chats(self.root / "no-transcripts"))
        self.gemini = self.gemini or gemini.Quota(self.state_dir / "gemini_usage.json",
                                                  gemini.read_quota if real else lambda: None)

    ideas = property(lambda self: self.root / "ideas")
    proposals = property(lambda self: self.root / "ideas" / "proposals")
    inbox = property(lambda self: self.root / "ideas" / "inbox.md")
    lab = property(lambda self: self.root / "lab")
    state_dir = property(lambda self: self.root / "state")
    logs = property(lambda self: self.root / "logs")
    pause = property(lambda self: self.root / "PAUSE")
    projects_file = property(lambda self: self.root / "projects.toml")
    project_data = property(lambda self: self.root / "projects")   # per project: its map (SPEC.md 5.8)
    copies = property(lambda self: self.root / "copies")           # the app's copy of each (SPEC.md 5.9)

    def project(self, name: str) -> dict | None:
        """A registered project as the app works on it: "path" its copy, "folder" your folder."""
        p = load_projects(self.projects_file).get(name)
        return copies.view(name, p, self.copies) if p is not None else None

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


def running_phase(site: Site, st: dict, slug: str) -> str:
    """The phase of the run working on this item right now ("" if none is)."""
    if not run_in_progress(st):
        return ""
    cur = read_json(site.state_dir / "current_run.json", None)
    return str(cur.get("phase") or "") if isinstance(cur, dict) and cur.get("slug") == slug else ""


def project_phase(site: Site, st: dict, name: str) -> str:
    """The phase of the run working for this project's page right now: "change" (answering you) or
    "requests" (doing them); "" if none is."""
    if not run_in_progress(st):
        return ""
    cur = read_json(site.state_dir / "current_run.json", None)
    return str(cur.get("phase") or "") if isinstance(cur, dict) and cur.get("project") == name else ""


def phase_in(site: Site, folder: Path) -> str:
    """The phase of the run working on an idea's lab folder, or for a project's folder, right now."""
    if folder.parent == site.project_data:
        return project_phase(site, site.state(), folder.name)
    return running_phase(site, site.state(), folder.name)


RUNNABLE = ("revise", "propose", "execute", "manual")       # what "Do it now" may start
DO_LABELS = {"revise": "Revise it now", "propose": "Write this proposal now", "execute": "Do it now",
             "manual": "Write it now"}
KIND_NAMES = {"revise": "Revision", "propose": "Next proposal", "execute": "Next build step", "manual": "Manual"}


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
                       seen=st["seen"], projects=[], keep_going=set(keep_going(site)),
                       manuals=manual.asks(site.project_data, site.lab))
    return [t for t in tasks if t.kind in RUNNABLE]


def target_of(task) -> str:
    """The --target that names this task: its lab item, proposal file or inbox line."""
    if task.kind == "manual":
        return str(task.data.get("project") or task.data.get("slug") or "")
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
        return AttachPlace("proposal", key, site.ideas / ATTACH / key[:-3], f"/idea/{quote(key[:-3])}", p.title,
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
    return AttachPlace("work", key, item_dir / ATTACH, f"/idea/{quote(key)}", title, f"lab/{key}/{ATTACH}", use,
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
            if place.item_dir and running_phase(site, site.state(), place.item_dir.name) == "change":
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
    "audits_APPROVED": "Approved. The next idle run writes the first audits, then checks each against the code.",
    "audits_REVISE": "Sent back for changes. An idle run rewrites the audit units from your notes, then they come "
                     "back here.",
    "audits_REJECTED": "No audits for this project. Without them it gets no map; move it back to waiting to "
                       "decide again.",
    "audits_PROPOSED": "Moved back to waiting for your decision.",
    "idea":"Added to your ideas. An idle run turns it into a proposal. To give it files (your code, a picture "
            "of the screen you want), open it below and use its Files tab.",
    "look_auto": "Saved: the pages turn dark when your night hours start and light when they end.",
    "look_day": "Saved: the pages stay light.",
    "look_night": "Saved: the pages stay dark.",
    "attached_idea": "Attached. The run that writes this idea's proposal reads it, with your comment.",
    "attached_proposal": "Attached. A revision reads it (press “Ask for changes” on the proposal and say what to "
                         "take from it), and so does planning once the proposal is approved.",
    "attached_work": "Attached. Planning reads it, with your comment.",
    "attached_review": "Attached, and building pauses: the next run says how it fits what's built and the plan, "
                       "on the Conversation tab, then changes the plan or asks you first.",
    "attach_noted": "Comment saved.",
    "attach_removed": "Removed.",
    "answer": "Answer saved, and the item is active again. The next idle run continues from it.",
    "answer_now": "Answer saved. The build continues right now from where it stopped.",
    "form_chosen": "Saved. The plan is written for what you picked, when the limits allow.",
    "guide_approved": "Guide book approved, and the map with it. Building continues when the limits allow; the look "
                      "comes last.",
    "design_tried": "Thanks. Claude designs three looks for it next, for you to pick from.",
    "design_picked": "Look picked. The next run writes the design from it, for your OK.",
    "design_approved": "Design approved. The styling steps start when the limits allow.",
    "design_change": "Saved. The next run changes the design as you asked, for your OK.",
    "chat_sent": "Sent. Building pauses: the next run says what it understood, then changes the plan or asks you "
                 "first, here.",
    "change_chosen": "Sent. The next run applies the option you chose, then building continues.",
    "call_reversed": "Sent as a change. Building pauses: the next run says what it understood, then changes the plan "
                     "to reverse that call, or asks you first, here.",
    "change_dropped": "Your change is dropped: the map is back as Claude last answered it, and building continues.",
    "change_undone": "Undone: the map, the plan and the guide book are back as they were before that change.",
    "map_edited": "Changed in your draft. Save it to have Claude answer it.",
    "map_saved": "Saved. Building pauses: the next run says what it understood, then changes the plan to match, or "
                 "asks you first.",
    "map_saved_same": "Saved. Only the order of parts changed, so nothing else needs to change.",
    "map_discarded": "Your unsaved changes are discarded.",
    "map_saved_project": "Saved. The next idle run says what it understood: a small change is done by itself in the "
                         "app's copy, a bigger one comes back as a short proposal for you to approve.",
    "request_sent": "Sent. The next idle run says what it understood: a small change or fix is done by itself in the "
                    "app's copy and waits for your folder; a bigger one comes back as a short proposal for you to "
                    "approve.",
    "request_dropped": "Your request is dropped: the map is back as Claude last answered it.",
    "change_chosen_project": "Sent. The next idle run takes it from there.",
    "request_approved": "Approved: it's now approved work about this project, on the Ideas page, with this "
                        "conversation as its notes. It's planned and built like any idea, in the app's copy.",
    "request_not_now": "Put aside: nothing is done, and the map is back as Claude last answered it.",
    "look_picked": "Your pick approves the new look: it is planned and built like any idea, starting from the look "
                   "you picked, and only how the app looks changes.",
    "request_discarded": "Discarded. The map is back as it was before it, unless it changed since.",
    "result_left_out": "Left out: the app's copy undid it, and its requests are dropped. Your folder never had it.",
    "delivered_new": "Done: the work is in its new folder, which is this project's folder from now on. Your old "
                     "folder is as it was. Open the new one in VS Code from the top of this page.",
    "delivered_update": "Done: your folder has the new version. The old one is still in its git history.",
    "delivered_self": "Updated the idea thinkerer and restarting the web UI. Reload in a few seconds; "
                      "you can return to the previous version on this page if anything breaks.",
    "rolled_back_self": "Returned the idea thinkerer to its previous version and restarting the web UI. "
                        "Reload in a few seconds.",
    "request_again": "It waits again: the next idle run tries it afresh.",
    "unit_added": "Added: the next refresh of the project's audits writes its audit.",
    "registered": "Registered: it's one of your projects now, with this page. Write to Claude here to change it.",
    "rules_saved": "Saved. The next run on it gets the new rule.",
    "rules_reset": "Back to the project's setting or the default. The next run on it gets that.",
    "rules_same": "That's the rule it already has, so nothing changed.",
    "rule_change_applied": "Applied to this idea. The next run on it gets the new rules.",
    "rule_change_project": "Applied to all work on its project. The next run on each idea there gets the new rules.",
    "rule_change_declined": "Noted: its rules stay as they are. Claude reads your answer if you write again.",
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
    "audits_check": "Asked: the next idle runs check the audits whose code changed since their last check.",
    "manual_asked": "Asked: the next idle run that has room writes the manual. Or press “Write it now”.",
    "manual_cancelled": "Cancelled: no manual will be written.",
    "idea_changed": "Saved: the idea is changed. Its attached files stay with it.",
    "idea_removed": "Removed from your ideas. Its attached files, if any, stay in ideas\\attachments.",
    "APPROVED_plan": "Approved, and the first run has started: for a new app, Claude says what it should become "
                     "and you pick; then the plan. When the steps are ready (In development), choose to build the "
                     "whole project or one step at a time.",
    "APPROVED_all": "Approved, and building the whole project has started.",
    "APPROVED_queued": "Approved. Building the whole project starts as soon as the run that's working now "
                       "has finished.",
    "APPROVED_busy": "Approved. A run is working right now, so nothing started; press the button under Build "
                     "on this page when it has finished.",
}
# The budget (the user's request of 2026-12-14: any numbers, and "Right now"); "_now" when the change
# started a pass at once.
BUDGET_NOTICES = {
    "cap": "Saved: by day, idle runs now use this much of a window a whole-project build started.",
    "night_cap": "Saved: at night, idle runs now use this much of a window a whole-project build started.",
    "top": "Saved: the weekly pace line now ends at the new limit.",
    "right_now_on": "Right now is on: it applies day and night over your defaults until you go back to them.",
    "right_now_off": "Back to your defaults.",
    "player_limit": "Saved: jobs on that quota now keep to the new limit.",
    "players_saved": "Saved: each job will use the player you picked.",
    "idea_players_saved": "Saved: this idea's jobs will use the player you picked.",
    "taken_in": "Taken in! The app made its own copy (your original folder was not changed), detected how it runs "
                "and tests, and queued its audits, map, and manual.",
    "player_right_now_on": "On: jobs on this quota may use all of it until its weekly reset.",
    "player_right_now_off": "Back to your defaults for this quota.",
}
for _key, _text in BUDGET_NOTICES.items():
    NOTICES[_key] = _text
    NOTICES[_key + "_now"] = (f"{_text} The scheduler is checking right now, so a build that was waiting at the "
                              "old limit goes on.")

ERRORS = {
    "night_hours": "Those night hours weren't valid (two different times, like 23:00 and 08:00). Nothing changed.",
    "stale": "That page was opened before the UI restarted, so nothing changed. Try again.",
    "busy": "A run is already working. Nothing new was started; try again when it has finished.",
    "no_week": "There's no weekly reading yet, so the weekly reset isn't known and “until the weekly reset” "
               "couldn't be set. Untick it, or try again after the next check.",
    "budget": "Those numbers weren't valid: a window takes 10 to 100%, the week 10 to 98%. Nothing changed.",
    "no_player_week": "That quota's week hasn't started (nothing used yet), so its reset isn't known. Nothing "
                      "changed; until something is used, its jobs aren't held back by the week anyway.",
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
                     "with it, write to Claude on the Conversation tab, or attach a new file with your comment.",
    "attach_apply": "Claude is answering your change right now. Attach your files once that run has finished.",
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
               f"and under {q['weekly_ceiling']}% of the week (no pace line right now). ")
            + "Whether it may start a new window when none is active, and how much of it it may use, are in "
            "Settings.")


def settings(site: Site) -> dict:
    """The UI's switches (idle_runner.SETTINGS): {"start_windows": bool, "own_window_cap": 10-100,
    "right_now": {...}, ...}."""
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
        change = lab.change_state(item_dir) if item_dir else ""
        if change == "asks":
            return "Waiting for you: Claude asks you first about your change (Conversation tab)."
        if change == "review":
            return ("Claude couldn't answer your change in two tries. Write to it again on the Conversation tab "
                    "(more detail helps), or drop the change.")
        if item_dir and not (progress_file and progress_file.exists()) and \
                lab.form_state(item_dir, lab.load_item(item_dir) or {}) == "unchosen":
            return "Waiting for you: pick what you get (below). Planning starts after that."
        guide = lab.guide_state(item_dir) if item_dir and (item_dir / "PLAN.md").exists() else ""
        if guide == "unapproved":
            return "Waiting for you: read the guide book (below) and approve it, or ask for a change."
        progress = parse_progress(read_doc(progress_file)[0]) if progress_file and progress_file.exists() else None
        design = lab.look_gate(item_dir, progress) if guide == "ok" else ""
        if design == "try":
            return "Waiting for you: the functions are built. Try the app, then say if it has everything you want."
        if design == "pick":
            return "Waiting for you: pick one of the three looks (Manual tab)."
        if design == "unapproved":
            return "Waiting for you: approve the design written from your pick, or ask for changes (Manual tab)."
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
    """The privacy of a proposal's work: its project's ("" for a new app), or "strict" if you made the
    idea strict on its Rules tab (rules.py: never less private than its project)."""
    path = valid_proposal(site, name)
    if path is None:
        return ""
    projects = load_projects(site.projects_file)
    lives = lab.where_it_lives(read_doc(path)[0], projects)
    project = str(projects.get(lives, {}).get("privacy", "")) if lives else ""
    item_dir = valid_item(site, name[:-3])
    own = (rules.load(item_dir).get("rules") or {}).get("privacy") if item_dir else None
    return "strict" if "strict" in (project, own) else project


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


CAP_LABELS = {30: "30%: leaves 70% for you", 80: "80%: leaves 20%", 100: "All of it"}


def own_cap_choice(site: Site, period: str = "day") -> int:
    choice = cap_value(period_settings(settings(site), period).get("own_window_cap"))
    return choice if choice is not None else 30


def period_hours(s: dict, period: str) -> str:
    start, end = night_hours(s)
    return f"{start}–{end}" if period == "night" else f"{end}–{start}"


def cap_words(n: int) -> str:
    return ("all of it: runs save their work at 97% and stop by 99%, so nothing is left for you until that window "
            "resets" if n >= 100 else f"{n}%, which leaves {100 - n}% of that window for you")


def number_form(site: Site, here: str, key: str, value: int, low: int, high: int, label: str,
                suggestions: dict, **fields: str) -> str:
    """A choice that takes any whole number, with suggestions as buttons (the user's request of 2026-12-14)."""
    buttons = "".join(f'<form method="post" action="/settings" class="do">'
                      f'{hidden(site, key=key, value=str(n), back=here, **fields)}'
                      f'<button class="btn {"main" if n == value else ""}"{" disabled" if n == value else ""}>'
                      f'{esc(text)}{" ✓" if n == value else ""}</button></form>' for n, text in suggestions.items())
    other = (f'<form method="post" action="/settings" class="do num">{hidden(site, key=key, back=here, **fields)}'
             f'<label>{esc(label)} <input type="number" name="value" min="{low}" max="{high}" step="1" '
             f'value="{value}" required>%</label> <button class="btn">Save</button></form>')
    return f'<div class="build">{buttons}{other}</div>'


def cap_row(site: Site, here: str, period: str, current: str) -> str:
    """The window size for the day or the night: any whole number from 10 to 100, with 30, 80 and 100
    as suggestions (the user's requests of 2026-12-05 and 2026-12-14)."""
    s = settings(site)
    choice = own_cap_choice(site, period)
    now_text = cap_words(choice)[0].upper() + cap_words(choice)[1:] + "."
    follows = period == "night" and "night_own_window_cap" not in s
    name = "By day" if period == "day" else "At night"
    return (f"<p><b>{name} ({period_hours(s, period)}){' — now' if period == current else ''}:</b> "
            f"{esc(now_text)}{' (the same as by day until you pick one for the night)' if follows else ''}</p>"
            + number_form(site, here, "own_window_cap", choice, CAP_MIN, 100, "Or any:", CAP_LABELS, period=period))


def right_now_card(site: Site, here: str) -> str:
    """"Right now" (the user's request of 2026-12-14, replacing "Max + the whole week"): limits that apply
    now, day and night, over your defaults, until you go back to them or, if you tick it, the weekly reset."""
    s = settings(site)
    r = right_now(s)
    if r is not None:
        pace = "with the weekly pace line" if r["weekly_pace"] else "without the weekly pace line"
        until = (f"until the weekly reset ({local(r['until'], '%a %H:%M')}), then your defaults come back"
                 if r["until"] else "until you go back to your defaults")
        return card("Right now", f"<p><b>On:</b> idle runs use {esc(cap_words(r['own_window_cap']))} of a window a "
                    f"build started, and the week up to {r['weekly_ceiling']}% {pace}, {esc(until)}.</p>"
                    f'<form method="post" action="/settings" class="do">{hidden(site, key="right_now_off", back=here)}'
                    '<button class="btn ok">Back to my defaults</button></form>', "rightnow")
    q = site.config()["quota"]
    preset = (f'<form method="post" action="/settings" class="do">'
              f'{hidden(site, key="right_now", cap="100", week=str(WHOLE_WEEK_CEILING), nopace="1", reset="1", back=here)}'
              '<button class="btn">Use the whole week</button></form>')
    return card("Right now", "<p class=\"small\">Your defaults above stay as they are. This applies over them, day "
                "and night, until you press Back to my defaults.</p>"
                f'<form method="post" action="/settings" class="do num">{hidden(site, key="right_now", back=here)}'
                f'<label>A window a build started <input type="number" name="cap" min="{CAP_MIN}" max="100" step="1" '
                f'value="{min(q["own_window_cap"] + 3 if q["own_window_cap"] >= CAP_TOP else q["own_window_cap"], 100)}" '
                f'required>%</label> <label>The week up to <input type="number" name="week" min="{WEEK_MIN}" '
                f'max="{WHOLE_WEEK_CEILING}" step="1" value="{q["weekly_ceiling"]}" required>%</label>'
                '<label class="tick"><input type="checkbox" name="nopace" value="1"> Without the pace line</label>'
                '<label class="tick"><input type="checkbox" name="reset" value="1"> Back to my defaults at the weekly '
                'reset</label> <button class="btn ok">Turn on</button></form>'
                f'<div class="build">{preset}</div>'
                f'<p class="muted small">“Use the whole week”: all of a window, the week up to {WHOLE_WEEK_CEILING}% '
                "without the pace line, until the weekly reset. For the days before it.</p>", "rightnow")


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
                f"started, idle runs still stop at {q['wrap_up_at']}%. The weekly pace line applies too, so a bigger "
                "window can't spend the week faster than the line allows. A window that runs from the night into the "
                "day gets the day's choice from then on.</p>") + right_now_card(site, here)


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
            label = {"form": "Say what it should become now", "plan": "Plan only", "outline": "Outline the plan now", "council": "Ask Gemini now",
                     "council_revise": "Revise the plan now", "report": "Write the final report now",
                     "group": "Group the steps for their briefs now",
                     "guide": "Write the guide book now", "change": "Answer my change now",
                     "audits": "Write and update the audits now",
                     "verify": "Check the audits against the code now",
                     "map": "Draw the map now",
                     "looks": "Design the three looks now", "design": "Write the design from my pick now",
                     "brief": f"Write the brief for {steps} now"}.get(
                task.data["phase"], f"Do just step {first:02d}")
            out.append(run_button(site, task, here, label))
    return '<div class="build">' + "".join(out) + f'</div><p class="muted small">{esc(whole_note(site.config()))}</p>'


# ---------- the side panel: on every page, kept up to date by LIVE_JS ----------

WEEK_ROWS = 8          # the side panel's weekly column: this many percents above the open part, each with its time
MENU = (("/", "Home", "home"), ("/ideas", "Ideas", "ideas"), ("/work", "In development", "work"),
        ("/projects", "Projects", "projects"))
APPEARANCES = {"auto": "Follow my night hours", "day": "Always day", "night": "Always night"}


def theme(site: Site, now: float | None = None) -> str:
    """"day" or "night": your choice in Settings, or by default your night hours (the same hours the
    night budget uses), so the page goes dark when your night starts."""
    s = settings(site)
    if s.get("appearance") in ("day", "night"):
        return s["appearance"]
    return period_at(s, now)


def when_text(ts: float, now: float) -> str:
    """A time today as "18:40", on another day as "Wed 09:10"."""
    return hm(ts) if local(ts, "%Y-%m-%d") == local(now, "%Y-%m-%d") else local(ts, "%a %H:%M")


def five_mini(cfg: dict, reading, now: float, own: bool, activity: Callable = lambda: None,
              night: tuple[str, str] = ("23:00", "08:00")) -> str:
    """The 5-hour window on the day's dial: the window as an arc, the part when idle runs may start
    drawn solid, and a line on what happens next.
    activity: () -> your last Claude Code activity, read only when no window is known to be active."""
    q = cfg["quota"]
    five = reading.five_hour if reading else None
    day = local(now, "%A")
    if not (five and five.resets_at > now):
        last = activity() if five else None
        text = (f"The last one ended {hm(five.resets_at)} and you've used Claude since, so a new one has probably "
                f"started. The next usage check, within 15 minutes, measures it."
                if last and last > five.resets_at else "One starts the next time you use Claude.")
        return ('<div class="lbl">5-hour window <b>none</b></div>' + drawings.dial(now, night, label=day)
                + f'<p class="cap">{text}</p>')
    stop = q["own_window_cap"] if own else q["wrap_up_at"]
    start, end = five.resets_at - q["spend_zone_minutes"] * 60, five.resets_at - q["min_minutes_left"] * 60
    window = (five.resets_at - 5 * 3600, five.resets_at)
    runs = (f"A whole-project build started it and may use up to {stop}%." if own else
            f"Idle runs may start now, up to {stop}%." if start <= now < end else
            f"Idle runs may start from {hm(start)}, up to {stop}%." if now < start else
            "Too close to the reset for another run.")
    return (f'<div class="lbl">5-hour window <b>{five.util:g}%</b></div>'
            + drawings.dial(now, night, window, window if own else (start, end), day)
            + f'<p class="cap">Resets at <b>{hm(five.resets_at)}</b>. {runs}</p>')


def week_mini_column(q: dict, used: float, resets_at: float, now: float) -> tuple[str, list[str]]:
    """The compact side-panel vertical bar (.wk) shared by Claude (week_mini) and Gemini (gemini_mini)."""
    ceiling = int(q["weekly_ceiling"])
    whole = not q.get("weekly_pace", True)
    pace = float(ceiling) if whole else pace_line(q, resets_at, now)
    rows = [("used", f"{used:g}%", "used")]                                  # from the bottom up
    if pace > used:
        a, b = int(used) + 1, int(pace)
        rows.append(("open", f"{a}–{b}%" if b > a else f"{a}%" if b == a else f"to {pace:.1f}%",
                     "open now" + (", no pace line" if whole else "")))
    first = int(max(used, pace)) + 1
    last = min(ceiling, first + WEEK_ROWS - 1)
    for p in range(first, last + 1):
        line = p == first and pace >= used
        when = when_text(pace_reaches(q, resets_at, p), now)
        rows.append(("line" if line else "", f"{p}%", f"{when}, the pace line" if line else when))
    if first <= last < ceiling:
        if last < ceiling - 1:
            rows.append(("gap", "", ""))
        rows.append(("cap", f"{ceiling}%", when_text(line_end(q, resets_at), now)))
    elif rows[-1][1] == f"{ceiling}%":
        rows[-1] = ("cap", *rows[-1][1:])
    column = "".join(f'<div class="r {cls}"><i></i><span class="p">{p}</span><span class="t">{label}</span></div>'
                     for cls, p, label in reversed(rows))
    notes = []
    if used >= ceiling:
        notes.append(f"At the top ({ceiling}%): idle runs wait for the reset.")
    elif used > pace:
        notes.append(f"Above the pace line: idle runs wait until "
                     f"{when_text(pace_reaches(q, resets_at, used), now)}.")
    elif whole:
        notes.append("Right now: no pace line.")
    return column, notes


def week_mini(cfg: dict, reading, now: float) -> str:
    """The week as a short column (the user's request of 2026-12-07: knowing when the next
    percentages open is the most useful thing on the page): used, open now, the next few percents
    with the time each opens, then the top of the line."""
    q = cfg["quota"]
    seven = reading.seven_day if reading else None
    if not (seven and seven.resets_at > now):
        return '<div class="lbl">This week <b>–</b></div><p class="cap">No weekly reading yet.</p>'
    used = float(seven.util)
    column, notes = week_mini_column(q, used, seven.resets_at, now)
    notes.append(f'Resets {local(seven.resets_at, "%A")} at {hm(seven.resets_at)}. <a href="/settings#week">The week</a>')
    return (f'<div class="lbl">This week <b>{used:g}%</b></div><div class="wk" title="Each row is one percent of '
            f'the week">{column}</div><p class="foot">{" ".join(notes)}</p>')


def choices_line(site: Site) -> str:
    """The day's and the night's window choice and the new-window switch, as chips (Settings has them)."""
    s = settings(site)

    def one(period: str) -> str:
        n = own_cap_choice(site, period)
        return "Max" if n >= 100 else f"{n}%"

    if right_now(s) is not None:
        r = right_now(s)
        windows = "Builds may start a window" if s.get("start_windows") else "Builds wait for your window"
        return (f'<a class="choice" href="/settings#rightnow" title="Change it in Settings"><span class="chip">Right now: '
                f'{"Max" if r["own_window_cap"] >= 100 else str(r["own_window_cap"]) + "%"}, week {r["weekly_ceiling"]}%'
                f'{"" if r["weekly_pace"] else ", no pace line"}</span><span class="chip">{windows}</span></a>')

    windows = "Builds may start a window" if s.get("start_windows") else "Builds wait for your window"
    return (f'<a class="choice" href="/settings" title="Change these in Settings"><span class="chip">Day: {one("day")}'
            f'</span><span class="chip">Night: {one("night")}</span><span class="chip">{windows}</span></a>')


def player_meters(group: dict, lim: dict, now: float, compact: bool = False) -> str:
    """Visual quota bars for Gemini or Claude-in-Antigravity: 5-hour window (with its cap tick) and
    weekly share (with pace-line and ceiling ticks), matching Claude's meters (NEXT-PLAN 6.8)."""
    five, week = group.get("five_hour") or {}, group.get("weekly") or {}
    five_on = bool(five.get("started") and float(five.get("resets_at") or 0) > now)
    week_on = bool(week.get("started") and float(week.get("resets_at") or 0) > now)
    five_used, week_used = float(five.get("used", 0)), float(week.get("used", 0))
    cap, ceil = int(lim["five_hour_cap"]), int(lim["weekly_ceiling"])
    week_marks = [(ceil, f"Weekly ceiling {ceil}%")]
    pace_val = None
    if week_on and lim.get("weekly_pace", True):
        pace_val = pace_line(lim, float(week["resets_at"]), now)
        week_marks.insert(0, (pace_val, f"Pace line {pace_val:.0f}%"))
    if compact:
        bars = []
        if week_on:
            col, _ = week_mini_column(lim, week_used, float(week["resets_at"]), now)
            bars.append(f'<div class="wk" title="Each row is one percent of the week">{col}</div>')
        else:
            bars.append(meter(week_used, week_marks))
        if five_on:
            bars.append(f'<div class="lbl small" style="margin-top:6px">5-hour window <b>{five_used:g}%</b></div>'
                        + meter(five_used, [(cap, f"5-hour limit {cap}%")]))
        return "".join(bars)
    five_sub = (f"{five_used:g}% used, resets {local(five['resets_at'], '%a %H:%M')}"
                if five_on else "not started")
    week_sub = (f"{week_used:g}% used, resets {local(week['resets_at'], '%a %d %b %H:%M')}"
                if week_on else f"{week_used:g}% used (its week starts with the first use)")
    if pace_val is not None:
        week_sub += f" · pace line {pace_val:.0f}%"
        if week_used > pace_val:
            week_sub += f" (opens {when_text(pace_reaches(lim, float(week['resets_at']), week_used), now)})"
    return (f'<div class="small" style="margin:6px 0 2px"><b>5-hour window:</b> {esc(five_sub)}</div>'
            + meter(five_used if five_on else 0, [(cap, f"5-hour limit {cap}%")])
            + f'<div class="small" style="margin:8px 0 2px"><b>This week:</b> {esc(week_sub)}</div>'
            + meter(week_used, week_marks))


def gemini_mini(site: Site, now: float) -> str:
    """Your Gemini quota (gemini.py, from `agy usage`): visual bars for the week (with pace line
    and ceiling) and active 5-hour window, plus Claude in Antigravity if used (NEXT-PLAN 6.8).
    Empty until the first reading, or without agy."""
    q = site.gemini.get(now)
    if not q:
        return ""
    s, cfg = settings(site), site.config()
    week, five = q.get("weekly") or {}, q.get("five_hour") or {}
    lim = player_limits(cfg, s, "gemini", now)
    parts = [f"5-hour window {five.get('used', 0):g}%, resets {when_text(five['resets_at'], now)}."
             if five.get("started") and float(five.get("resets_at") or 0) > now else "No 5-hour window running."]
    parts.append(f"The week resets {local(week['resets_at'], '%A %H:%M')}."
                 if week.get("started") and float(week.get("resets_at") or 0) > now else "Nothing used this week.")
    if week.get("started") and float(week.get("resets_at") or 0) > now and lim["weekly_pace"]:
        parts.append(f"Its pace line: {pace_line(lim, float(week['resets_at']), now):.0f}%.")
    claude_html = ""
    claude_group = q.get("claude_group") or {}
    claude = claude_group.get("weekly") or {}
    if claude.get("started"):
        c_lim = player_limits(cfg, s, "agy_claude", now)
        parts.append(f"Claude in Antigravity: {float(claude.get('used', 0)):g}% of its week.")
        claude_html = (f'<div class="lbl small" style="margin-top:8px">Claude in Antigravity '
                       f'<b>{float(claude.get("used", 0)):g}%</b></div>'
                       + player_meters(claude_group, c_lim, now, compact=True))
    if now - float(q.get("at") or 0) > 2 * gemini.QUOTA_EVERY:
        parts.append(f"Read {when_text(float(q['at']), now)}.")
    return (f'<div class="lbl">Gemini this week <b>{float(week.get("used", 0)):g}%</b></div>'
            + player_meters(q, lim, now, compact=True)
            + claude_html
            + f'<p class="cap">{" ".join(parts)} <a href="/settings#gemini-limits">Its limits</a></p>')


def cost_mini(site: Site, st: dict, now: float) -> str:
    """This week's work at API prices: idle runs, the runner's Gemini reviews, and your own Claude
    Code use (costs.py, gemini.py)."""
    start, _ = costs.week_bounds(st["reading"], now)
    runs = costs.run_totals(st["runs"], start)["dollars"]
    reviews = gemini.review_costs(site.lab, start)["dollars"]
    chats = site.chats.totals(start)["dollars"]
    return (f'<div class="lbl">Cost this week <b>{costs.dollars(runs + reviews + chats)}</b></div>'
            f'<p class="cap">What it would cost through the API: idle runs {costs.dollars(runs)}'
            + (f", Gemini reviews {costs.dollars(reviews)}" if reviews else "")
            + f', your chats with Claude Code {costs.dollars(chats)}. <a href="/activity#cost">Details</a></p>')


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
            return "<span>Paused<small>No idle runs start until you resume.</small></span>"
        last, due = next_check(site, now)
        nxt = ("No check recorded yet." if last is None else
               "The next check is overdue: is the PC asleep?" if due is None else
               f"Next check at {hm(due)}." if due > now else "Next check any moment.")
        return f"<span>All quiet<small>{nxt}</small></span>"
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
    return (f'<span><b>{esc(short_task(task, "execute"))}</b><small>{line}</small>'
            '<small><a href="/activity">Details</a></small></span>')


def pause_form(site: Site, here: str) -> str:
    paused = site.pause.exists()
    return (f'<form method="post" action="/pause" class="pause">{hidden(site, on="0" if paused else "1", back=here)}'
            + ('<button class="btn sm lamp" title="Idle runs are paused">Paused: resume</button>' if paused else
               '<button class="btn sm" title="Stop idle runs from starting until you resume">Pause</button>')
            + "</form>")


def mob_line(cfg: dict, st: dict, now: float) -> str:
    """The side panel on a phone: one line instead of the dial and the week."""
    r = st["reading"]
    five = r.five_hour if r and r.five_hour and r.five_hour.resets_at > now else None
    seven = r.seven_day if r and r.seven_day and r.seven_day.resets_at > now else None
    parts = ([f"5-hour <b>{five.util:g}%</b>"] if five else []) + ([f"week <b>{seven.util:g}%</b>"] if seven else [])
    return f'<div class="mob">{" · ".join(parts) or "No usage reading yet"}</div>'


def side_live(site: Site, here: str) -> str:
    """The part of the side panel that changes by itself: the dial, the week, the cost, Now and Pause.
    It also carries the page's theme, so the page turns dark when your night starts."""
    cfg, st, now = site.config(), site.state(), time.time()
    own = idle_runner.is_own_window(st["reading"], st["meta"].get("own_windows", []), now)
    return (f'<i hidden data-theme="{theme(site, now)}"></i>' + mob_line(cfg, st, now)
            + '<div class="blk">' + five_mini(cfg, st["reading"], now, own, site.activity, night_hours(settings(site)))
            + "</div>"
            '<div class="blk">' + week_mini(cfg, st["reading"], now) + choices_line(site) + "</div>"
            + (f'<div class="blk">{g}</div>' if (g := gemini_mini(site, now)) else "")
            + '<div class="blk">' + cost_mini(site, st, now) + "</div>"
            '<div class="blk now">' + now_mini(site, st, now) + pause_form(site, here) + "</div>")


def side_panel(site: Site, here: str, active: str) -> str:
    try:
        cfg, st = site.config(), site.state()
        proposals = load_proposals(site.proposals)
        needs = len(needs_list(site, cfg, st, proposals, idle_runner.work_items(proposals, site.lab)))
        waiting = sum(1 for p in proposals if p.status == "PROPOSED" and not setup_project(site, p))
    except OSError:
        needs = waiting = 0
    counts = {"home": needs, "ideas": waiting}

    def link(href: str, label: str, key: str) -> str:
        n = counts.get(key)
        return (f'<a href="{href}"' + (' class="on" aria-current="page"' if key == active else "") + f"><span>{label}</span>"
                + (f'<span class="cnt">{n}</span>' if n else "") + "</a>")

    menu = "".join(link(*m) for m in MENU)
    minor = link("/activity", "Activity", "activity") + link("/settings", "Settings", "settings")
    return (f'<a class="brand" href="/"><span class="ic">{drawings.svg("bulb")}</span>Idea thinkerer</a>'
            f'<nav class="menu" aria-label="Main">{menu}<span class="gap"></span>{minor}</nav>'
            '<div class="banner warn small offline-note">Not connected, so this page stopped updating. The app '
            "closes after 3 hours unused: start it again from the desktop shortcut.</div>"
            f'<div data-live="side">{side_live(site, here)}</div>')


# Keeps the parts of a page marked data-live up to date without reloading it, so nothing you are typing
# is lost (agreed 2026-12-07). It talks only to this app: the Content-Security-Policy allows nothing else.
# The side panel also says whether it's day or night, so the page changes theme when your night starts.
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
          var t = el.querySelector("[data-theme]");
          if (t) document.documentElement.classList.toggle("day", t.getAttribute("data-theme") === "day");
        })
        .catch(function () { document.body.classList.add("offline"); });
    });
  }
  setInterval(tick, %d);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) tick(); });
})();
""" % (10 * 1000)
# A switch between views of one list (the Projects page: covers, rows or tiles): it changes the view in
# place, without reloading, and saves your choice in the background with the form it belongs to.
LIVE_JS += """(function () {
  document.addEventListener("change", function (e) {
    var f = e.target;
    if (!f.matches || !f.matches(".clip input[type=file]")) return;
    var n = f.parentNode.querySelector(".n");
    if (n) n.textContent = f.files.length ? String(f.files.length) : "";
    f.parentNode.title = Array.prototype.map.call(f.files, function (x) { return x.name; }).join(", ") || "Attach files";
  });
})();
"""
LIVE_JS += """(function () {
  document.addEventListener("click", function (e) {
    var b = e.target.closest("form[data-views] button");
    if (!b) return;
    var form = b.form, box = document.getElementById(form.getAttribute("data-views"));
    if (!box) return;
    e.preventDefault();
    box.setAttribute("data-view", b.value);
    form.querySelectorAll("button").forEach(function (x) {
      x.classList.toggle("on", x === b); x.setAttribute("aria-pressed", x === b ? "true" : "false");
    });
    var data = new URLSearchParams(new FormData(form));
    data.set("value", b.value);
    fetch(form.action, {method: "POST", body: data, redirect: "manual"}).catch(function () {});
  });
})();
"""


# The look chosen on 2026-12-07 ("night shift with covers", design\\DESIGN.md): night colours on :root,
# day colours on :root.day; Sitka for headings and what people wrote, Segoe UI Variable for the rest.
CSS = """
:root{--bg:#131D33;--side:#0E1629;--card:#192540;--card2:#1F2C4A;--line:#28375A;--text:#E8ECF4;--mist:#9AA6BE;--dim:#6E7B95;
--lamp:#F2C46D;--lamptext:#F2C46D;--onlamp:#1D1A12;--tide:#7FCFC6;--bad:#FF968B;--act-bg:#ffffff14;--act-fg:#E8ECF4;
--dial-track:#1B2742;--dial-night:#34488A;--star:#C9D4F0;--moon-disc:#131D33;--moon-ring:#B9C4DC;--moon-lit:#F4E3B8;
--used:#7C8AA8;--future:#223050;--dot-on:#F2C46D;--dot-was:#57647F;--dot-off:#26355A;--cover-filter:brightness(.94) saturate(.95);
--glow:drop-shadow(0 0 9px #f2c46d80);--quilt-base:#AEBBDD;--code:#0F182E;color-scheme:dark}
:root.day{--bg:#ECEEF4;--side:#FFFFFF;--card:#FFFFFF;--card2:#F4F5F9;--line:#DCE0EA;--text:#181B2A;--mist:#596078;--dim:#858CA2;
--lamp:#FFC21A;--lamptext:#8A5F00;--onlamp:#181B2A;--tide:#0E8F7E;--bad:#B3261E;--act-bg:#181B2A;--act-fg:#FFFFFF;
--dial-track:#E8EBF2;--dial-night:#C5CEEE;--star:#5D6B99;--moon-disc:#FFFFFF;--moon-ring:#8F98AE;--moon-lit:#FFC21A;
--used:#181B2A;--future:#DDE1EA;--dot-on:#2F54EB;--dot-was:#B9C6F8;--dot-off:#E3E6EF;--cover-filter:none;
--glow:drop-shadow(0 0 7px #ffc21a99);--quilt-base:#F4F5F9;--code:#EEF0F5;color-scheme:light}
*{box-sizing:border-box}html,body{margin:0}
body{background:var(--bg);color:var(--text);font:15px/1.5 "Segoe UI Variable Text","Segoe UI",system-ui,sans-serif}
h1,h2,h3{font-family:"Sitka Heading","Sitka Text",Georgia,serif;font-weight:500}
a{color:var(--tide)}
button,input,select,textarea{font:inherit;color:inherit}
:focus-visible{outline:2px solid var(--lamp);outline-offset:3px}
.m{display:block}.m .fill{fill:currentColor}.m .dash{stroke-dasharray:2.5 3}.m .thin{stroke-width:.9}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
/* the frame */
.app{display:grid;grid-template-columns:292px minmax(0,1fr);min-height:100vh}
.side{position:sticky;top:0;height:100vh;overflow:auto;padding:14px 0 14px 14px}
.sheet{background:var(--side);border-radius:26px;padding:20px 20px 22px;min-height:calc(100vh - 28px)}
:root:not(.day) .sheet{box-shadow:inset 0 0 0 1px #1f2c4a}
.brand{display:flex;align-items:center;gap:11px;font-family:"Sitka Heading",Georgia,serif;font-size:21px;font-style:italic;color:var(--text);text-decoration:none}
.brand .ic{width:34px;height:34px;border-radius:11px;background:var(--lamp);color:var(--onlamp);display:grid;place-items:center;flex:none}
.brand .m{width:22px;height:22px;stroke-width:2.1}
.menu{display:flex;flex-direction:column;gap:1px;margin:18px 0 6px}.menu .gap{height:8px}
.menu a{display:flex;justify-content:space-between;align-items:center;padding:8px 12px;border-radius:13px;text-decoration:none;color:var(--mist);transition:background .15s}
.menu a:hover{background:var(--card2);color:var(--text)}.menu a.on{background:var(--act-bg);color:var(--act-fg)}
.cnt{min-width:22px;height:22px;border-radius:11px;background:var(--lamp);color:var(--onlamp);font-size:12px;font-weight:700;display:inline-grid;place-items:center;padding:0 6px;font-family:"Segoe UI Variable Text","Segoe UI",sans-serif}
.blk{border-top:1px solid var(--line);padding-top:14px;margin-top:14px}
.dial{width:172px;height:172px;display:block;margin:4px auto 0;font-family:"Segoe UI Variable Small","Segoe UI",sans-serif}
.dial .track{fill:none;stroke:var(--dial-track);stroke-width:12}.dial .night{fill:none;stroke:var(--dial-night);stroke-width:12}
.dial .tk{stroke:var(--dim);stroke-width:1}.dial text{fill:var(--dim);font-size:9.5px}.dial .st{fill:var(--star);opacity:.8}
.dial .win{fill:none;stroke:var(--lamp);stroke-width:3;stroke-dasharray:2 4;stroke-linecap:round}
.dial .last{fill:none;stroke:var(--lamp);stroke-width:5;stroke-linecap:round}
.dial .reset{stroke:var(--text);stroke-width:1.6}.dial .halo{fill:var(--lamp);opacity:.22}.dial .now{fill:var(--lamp)}
.dial .big{font-family:"Sitka Heading",Georgia,serif;font-size:27px;fill:var(--text);font-variant-numeric:oldstyle-nums}
.dial .small{font-size:10.5px;fill:var(--mist)}
.cap{font-size:12.5px;color:var(--mist);margin:6px 0 0;line-height:1.45}.cap b{color:var(--text);font-weight:600}
.lbl{display:flex;justify-content:space-between;align-items:baseline;color:var(--mist);font-size:13px}
.lbl b{font-family:"Sitka Heading",Georgia,serif;font-size:23px;color:var(--text);font-weight:500;font-variant-numeric:oldstyle-nums}
.side .wk{margin-top:6px;font-variant-numeric:oldstyle-nums}
.side .wk .r{display:grid;grid-template-columns:12px 62px 1fr;gap:8px;align-items:center;min-height:17px;font-size:12.5px;color:var(--dim)}
.side .wk .r i{align-self:stretch;width:7px;justify-self:center;background:var(--future)}
.side .wk .r:first-child i{border-radius:4px 4px 0 0}.side .wk .r.gap i{background:none;border-left:1px dotted var(--dim);width:0}
.side .wk .r.line{color:var(--lamptext);font-weight:600}
.side .wk .r.line i{background:linear-gradient(var(--lamp),var(--lamp)) top/100% 3px no-repeat,var(--future);width:13px}
.side .wk .r.open{min-height:28px;color:var(--tide);font-weight:600}.side .wk .r.open i{background:var(--tide)}
.side .wk .r.used{min-height:40px;color:var(--text);font-weight:600}.side .wk .r.used i{background:var(--used);border-radius:0 0 4px 4px}
.side .wk .p{font-family:"Sitka Text",Georgia,serif;font-size:13.5px}
.foot{font-size:12.5px;color:var(--mist);margin:8px 0 0}
.choice{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px;text-decoration:none}
.chip{font-size:12px;border-radius:999px;padding:2px 9px;border:1px solid var(--line);color:var(--mist)}.choice:hover .chip{color:var(--text)}
.now{display:flex;align-items:center;justify-content:space-between;gap:8px;font-size:14px}
.now>span{min-width:0;overflow-wrap:anywhere}.now small{display:block;color:var(--mist);font-size:12.5px}
.now code{font-size:11.5px}.warnt{color:var(--lamptext);font-weight:600}
form.pause{margin:0;flex:none}
.offline-note{display:none;margin:12px 0 0} body.offline .offline-note{display:block}
.mob{display:none;margin-top:10px;font-size:13px;color:var(--mist)}.mob b{color:var(--text)}
main{min-width:0;padding:28px 38px 64px;max-width:1560px}
h1{font-family:"Sitka Display","Sitka Heading",Georgia,serif;font-size:50px;line-height:1.04;margin:0 0 4px;letter-spacing:-.01em}
.lede{font-family:"Sitka Text",Georgia,serif;font-size:18px;color:var(--mist);margin:6px 0 22px;max-width:66ch}
h2{font-size:24px;margin:0 0 10px;line-height:1.15}
.sec{display:flex;align-items:baseline;flex-wrap:wrap;gap:6px 12px;margin:30px 0 14px}.sec h2{margin:0}.sec small{color:var(--mist);font-size:14px}
/* cards and text */
.card{background:var(--card);border-radius:22px;padding:18px 20px;margin:0 0 16px;overflow-wrap:anywhere}
.card h2{font-size:21px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px;margin-bottom:16px}.grid>.card{margin:0}
.muted{color:var(--mist)}.small{font-size:13px}
.banner{border-radius:16px;padding:10px 16px;margin:0 0 14px;background:var(--card2)}
.banner.ok{background:color-mix(in srgb,var(--tide) 20%,var(--card))}
.banner.warn{background:color-mix(in srgb,var(--lamp) 22%,var(--card))}
.banner.bad{background:color-mix(in srgb,var(--bad) 22%,var(--card))}
.badge{display:inline-block;font:600 12px/1.6 "Segoe UI Variable Text","Segoe UI",sans-serif;border-radius:999px;padding:0 9px;vertical-align:middle;white-space:nowrap;background:var(--card2);color:var(--mist)}
.s-proposed,.s-active,.s-revise,.s-blocked{background:color-mix(in srgb,var(--lamp) 22%,transparent);color:var(--lamptext)}
.s-approved,.s-done,.s-ok{background:color-mix(in srgb,var(--tide) 22%,transparent);color:var(--tide)}
.s-rejected,.s-failed{background:color-mix(in srgb,var(--bad) 20%,transparent);color:var(--bad)}
ul.needs{list-style:none;margin:0;padding:0}
ul.needs li{background:var(--card2);border-radius:14px;padding:10px 14px;margin:0 0 8px;border-left:4px solid var(--lamp)}
ul.needs li.bad{border-color:var(--bad)} ul.needs li.ok{border-color:var(--tide)}
.metric{display:flex;justify-content:space-between;align-items:baseline;margin:4px 0}.metric b{font-size:20px}
.meter{position:relative;height:8px;background:var(--future);border-radius:6px;margin:6px 0 8px}
.meter b{display:block;height:100%;border-radius:6px;background:var(--lamp)}
.meter i{position:absolute;top:-3px;bottom:-3px;width:2px;background:var(--text);opacity:.55}
.week{display:flex;gap:24px;align-items:flex-start;flex-wrap:wrap}
.week .wk{flex:0 0 auto;min-width:260px}
.week .wk>div{display:flex;align-items:center;height:16px;font-size:12px;line-height:16px;color:var(--mist)}
.week .wk>div>b{flex:0 0 72px;align-self:stretch;margin-right:10px;background:var(--future);border-bottom:1px solid var(--card)}
.week .wk>div.used>b{background:var(--used)} .week .wk>div.open>b{background:var(--tide)} .week .wk>div.open{color:var(--tide)}
.week .wk>div.five span{color:var(--text)}
.week .wk>div.kept,.week .wk>div.rest{height:30px}
.week .wk span{white-space:nowrap} .week .wk.compact>div:not(.kept):not(.rest){height:9px}
.week .wk>div.kept>b{background:repeating-linear-gradient(45deg,var(--future) 0 4px,var(--card) 4px 8px)}
.week .wk>div.pace>b{box-shadow:inset 0 3px 0 var(--lamp)} .week .wk em{font-style:normal;color:var(--lamptext);margin-left:4px}
.week .wk>div:first-child>b{border-radius:8px 8px 0 0} .week .wk>div:last-child>b{border-radius:0 0 8px 8px}
.wkside{flex:1 1 260px;max-width:560px}
.table{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}th{color:var(--mist);font-weight:600}
.md table{width:auto}.md td,.md th{border:1px solid var(--line)}
code{background:var(--code);border-radius:6px;padding:1px 5px;font-size:.9em;font-family:"Cascadia Mono",Consolas,monospace}
pre{background:var(--code);border-radius:12px;padding:10px 12px;overflow:auto;font-size:13px}pre code{background:none;padding:0}
blockquote{margin:8px 0;padding:2px 14px;border-left:3px solid var(--line);color:var(--mist)}
.md{line-height:1.6}.md h1{font-size:30px}.md h2{font-size:22px;margin-top:24px;padding-top:8px;border-top:1px solid var(--line)}.md h3{font-size:18px}
li.task{list-style:none;margin-left:-1.4em}li.task input{margin:0 6px 0 0;vertical-align:middle;accent-color:var(--tide)}
dl.fields{display:grid;grid-template-columns:max-content 1fr;gap:2px 14px;margin:6px 0 10px}
dl.fields div{display:contents} dl.fields dt{color:var(--mist)} dl.fields dd{margin:0}
label{font-weight:600;display:block;margin:10px 0 4px}
textarea,input[type=text],input[type=number],input[type=time],select{font:inherit;color:var(--text);background:var(--card2);border:1px solid var(--line);border-radius:14px;padding:9px 12px}
textarea,input[type=text],select{width:100%}
textarea{min-height:120px;resize:vertical;font-family:"Sitka Text",Georgia,serif;font-size:16px}
input.narrow{width:90px}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.buttons{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:12px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:8px 17px;border-radius:999px;border:1.5px solid var(--line);
color:var(--text);text-decoration:none;font-size:14px;font-weight:600;background:transparent;cursor:pointer;transition:background .2s;line-height:1.35}
.btn:hover{background:var(--card2)}.btn.sm{padding:5px 12px;font-size:13px}
.btn.main,.btn.ok,.btn.lamp{background:var(--lamp);border-color:var(--lamp);color:var(--onlamp)}.btn.main:hover,.btn.ok:hover,.btn.lamp:hover{filter:brightness(1.06)}
.btn.warn{border-color:color-mix(in srgb,var(--lamp) 70%,transparent);color:var(--lamptext)}
.btn.bad{border-color:color-mix(in srgb,var(--bad) 55%,transparent);color:var(--bad)}
.btn[disabled]{cursor:default;filter:none}
.btn.white{background:#fff;border-color:#fff;color:#181B2A}.btn.ghost{border-color:#ffffffa6;color:#fff}.btn.ghost:hover{background:#ffffff1a}
form.do{margin:8px 0 4px}
label.check{font-weight:400;display:flex;gap:8px;align-items:center;margin:12px 0 2px}label.check input{width:auto;margin:0;accent-color:var(--lamp)}
.build{display:flex;gap:4px 12px;flex-wrap:wrap;align-items:center}
form.num{display:flex;flex-wrap:wrap;align-items:center;gap:6px 14px}form.num input[type=number]{width:5.5em;margin:0 4px}form.num .tick{display:flex;align-items:center;gap:6px;font-size:14px}
ul.list>li{margin:0 0 12px}
ol.queue{margin:0;padding-left:22px} ol.queue>li{margin:0 0 8px} ol.queue form.do{margin:6px 0 2px}
ul.plain{list-style:none;margin:0;padding:0} ul.plain li{margin:3px 0}
h2.part{font-size:26px;margin:34px 0 12px}
.crumbs{margin:0;color:var(--mist);font-size:14px}
details>summary{cursor:pointer}details.card>summary{font-weight:600}
.discussion{border-left:3px solid var(--lamp);padding:2px 0 2px 14px;margin:10px 0;max-height:70vh;overflow:auto}
.list a.title{font-weight:600}
.log li{font-family:"Cascadia Mono",Consolas,monospace;font-size:12.5px;margin:2px 0}
.thumb{display:block;max-width:240px;max-height:180px;border-radius:12px;margin:4px 0 6px}
.att .note{white-space:pre-wrap;margin:4px 0}
.mock{display:flex;gap:16px;align-items:flex-start;flex-wrap:wrap;margin:8px 0 14px}
.mock figure{margin:0} .mock figure.desk{flex:1 1 460px;max-width:820px} .mock figure.phone{flex:0 0 190px}
.mock img{display:block;width:100%;border:1px solid var(--line);border-radius:14px}
.mock figcaption{font-size:13px;color:var(--mist);margin-top:4px}
.look{display:block;border:1px solid var(--line);border-radius:14px;padding:12px 14px 4px;margin:0 0 12px;font-weight:400}
.look label.look-head{cursor:pointer;margin:0}
.look textarea.why{width:100%;margin:6px 0 10px;font-size:15px}
.look .mock{flex-wrap:nowrap;gap:10px;margin:8px 0 4px} .look .mock figure.desk{flex:1 1 auto;min-width:0} .look .mock figure.phone{flex:0 0 22%}
.look .md{display:block;font-size:15px}
.look:has(.look-head input:checked){border-color:var(--lamp);box-shadow:0 0 0 1px var(--lamp)}
.look-head{display:flex;gap:8px;align-items:center;font-size:17px}
.look-head input{width:20px;height:20px;margin:0}
input[type=file]{font:inherit;max-width:100%}
/* a new idea */
.compose{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,200px) auto;gap:10px;align-items:center;margin:0 0 8px;
background:var(--card);border:1px solid var(--line);border-radius:30px;padding:8px 8px 8px 22px}
.compose textarea{min-height:0;border:0;background:none;padding:6px 0;resize:none;field-sizing:content;max-height:12lh}
.compose textarea::placeholder{font-style:italic;color:var(--dim)}
.compose textarea:focus-visible{outline:none}.compose:focus-within{border-color:var(--lamp)}
.compose select{border-radius:999px;padding:6px 12px;font-size:13.5px;color:var(--mist)}
/* covers */
.covers{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:18px}
.cover{position:relative;display:flex;flex-direction:column;justify-content:space-between;aspect-ratio:4/5;border-radius:22px;padding:18px;
background:var(--c);color:var(--f);text-decoration:none;overflow:hidden;filter:var(--cover-filter);transition:transform .25s cubic-bezier(.3,.7,.4,1)}
.cover:hover{transform:translateY(-4px) rotate(-.6deg)}
.cover>.m{width:112px;height:112px;stroke-width:1.5;margin:-2px 0 0 -6px}
.cover .big{position:absolute;right:-34px;top:-30px;width:170px;height:170px;opacity:.17;stroke-width:1.2}
.cover h3,.wide h3{font-family:"Sitka Display","Sitka Heading",Georgia,serif;font-weight:700;font-size:27px;line-height:1.02;margin:0}
.cover p{margin:7px 0 10px;font-size:13.5px;line-height:1.35;opacity:.92;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.tags{display:flex;gap:6px;flex-wrap:wrap}.tags span,.tags a{font-size:12px;font-weight:600;border-radius:999px;padding:2px 9px;background:color-mix(in srgb,var(--f) 17%,transparent)}
.phase{position:absolute;top:14px;right:14px;width:30px;height:30px;border-radius:50%;background:#0000002e;display:grid;place-items:center}
.phase .moon .disc{fill:none;stroke:#FFF6DE;stroke-width:1.6}.phase .moon .lit{fill:#FFF1C9}
.row2{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:18px;align-items:start}
.wide{position:relative;display:grid;grid-template-columns:auto minmax(0,1fr);gap:18px;align-items:center;border-radius:22px;padding:20px 22px;
background:var(--c);color:var(--f);filter:var(--cover-filter);text-decoration:none}
.wide>.m{width:110px;height:90px;stroke-width:1.8}
.wide h3{font-size:24px;line-height:1.05;padding-right:30px}.wide p{margin:6px 0 10px;font-size:13.5px;opacity:.93}
.wide small{display:block;font-size:12px;opacity:.88;margin-top:6px}.wide form.do{margin:4px 0 0}.wide .muted{color:inherit;opacity:.85}
.wide a{color:inherit}.wide .btn.main{background:#fff;border-color:#fff;color:#181B2A}
.wide h3 a{text-decoration:none}.wide h3 a:hover{text-decoration:underline}
.wide form.do{display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px}
details.sec-more>summary{list-style:none}details.sec-more>summary::-webkit-details-marker{display:none}
details.sec-more>summary .sec h2::after{content:" ›";color:var(--dim)}details.sec-more[open]>summary .sec h2::after{content:" ⌄"}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
table.costs{max-width:640px}table.costs small{color:var(--mist);font-weight:400}
table.costs tr.sum td{font-weight:700;font-size:15.5px}table.costs tr.head td{font-weight:600;padding-top:12px}
table.costs tr.sub td{color:var(--mist);border-bottom-style:dashed}table.costs tr.sub td:first-child{padding-left:24px}
.shelfbox{background:var(--card);border-radius:22px;padding:18px}
.shelf{display:grid;grid-template-columns:repeat(auto-fill,minmax(96px,1fr));gap:14px 12px}
.shelf a{text-decoration:none;font-size:12.5px;line-height:1.25;color:var(--text)}
.shelf .t{display:grid;place-items:center;aspect-ratio:1;border-radius:14px;background:var(--c);color:var(--f);margin-bottom:6px;filter:var(--cover-filter);transition:transform .2s}
.shelf a:hover .t{transform:scale(1.04)}.shelf .m{width:42px;height:42px;stroke-width:2}
.shelf .gone .t{opacity:.45}
/* In development */
.devs{display:flex;flex-direction:column;gap:12px}
.dev{display:grid;grid-template-columns:96px minmax(0,1fr);gap:18px;align-items:center;background:var(--card);border-radius:22px;padding:12px;text-decoration:none;color:var(--text)}
.dev:hover{background:var(--card2)}
.dev .t{display:grid;place-items:center;aspect-ratio:1;border-radius:16px;background:var(--c);color:var(--f);filter:var(--cover-filter)}
.dev .t .m{width:54px;height:54px;stroke-width:1.8}
.dev h3{font-size:23px;margin:0;line-height:1.1}.dev p{margin:3px 0 0;color:var(--mist);font-size:14px}
.dev .dots{margin-top:7px}
.dev h3 a{color:inherit;text-decoration:none}.dev h3 a:hover{text-decoration:underline}
.dev .chips{display:flex;gap:6px;flex-wrap:wrap;margin-top:7px}
.dev .chips span{font-size:12px;font-weight:600;border-radius:999px;padding:1px 9px;background:var(--card2);color:var(--mist)}
/* the Projects page: covers, rows or tiles */
.headrow{display:flex;justify-content:space-between;align-items:center;gap:12px 20px;flex-wrap:wrap}
.seg2.views{margin:0}
.seg2 button{border:0;background:none;padding:7px 16px;border-radius:999px;font-size:14px;color:var(--mist);cursor:pointer;white-space:nowrap}
.seg2 button:hover{color:var(--text)}.seg2 button.on{background:var(--act-bg);color:var(--act-fg)}
.pviews[data-view=covers]>.pv:not(.pv-covers),.pviews[data-view=rows]>.pv:not(.pv-rows),
.pviews[data-view=tiles]>.pv:not(.pv-tiles){display:none}
/* one idea's page */
.hero{position:relative;border-radius:28px;background:var(--c);color:var(--f);padding:24px 30px 26px;overflow:hidden;min-height:232px;filter:var(--cover-filter)}
.hero .art{position:absolute;right:-24px;top:-46px;width:380px;height:380px;stroke-width:1.1;opacity:.95}
.hero .art .fill{fill:#FFC21A}
.hero .art rect,.hero .art path,.hero .art circle,.hero .art ellipse{stroke-dasharray:240;stroke-dashoffset:240;animation:draw 1.4s .15s cubic-bezier(.4,0,.2,1) forwards}
@keyframes draw{to{stroke-dashoffset:0}}
.crumb{position:relative;font-size:13.5px;opacity:.88}.crumb a{color:inherit}
.hero h1{position:relative;font-size:60px;margin-top:6px;font-weight:600;max-width:15ch}
.hero p{position:relative;max-width:52ch;margin:8px 0 14px;font-size:16.5px;opacity:.94;font-family:"Sitka Text",Georgia,serif}
.hero .tags{position:relative}.hero .tags a{color:inherit;text-decoration:none}.hero .tags a:hover{text-decoration:underline}.hero .tags span,.hero .tags a{background:color-mix(in srgb,var(--f) 18%,transparent);font-size:12.5px;padding:3px 11px}
.hero .acts{position:relative;display:flex;gap:10px;flex-wrap:wrap;margin-top:16px}
.hero .acts .btn.ghost{border-color:color-mix(in srgb,var(--f) 65%,transparent);color:var(--f)}
.phases{display:grid;grid-template-columns:repeat(5,1fr);margin:24px 0 4px;position:relative}
.phases::before{content:"";position:absolute;left:10%;right:10%;top:17px;border-top:1px solid var(--line)}
.ph{display:flex;flex-direction:column;align-items:center;gap:6px;position:relative;text-align:center}
.moon .disc{fill:var(--moon-disc);stroke:var(--moon-ring);stroke-width:1.2}.moon .lit{fill:var(--moon-lit)}
.ph.cur .moon{filter:var(--glow)}.ph.todo{opacity:.55}
.ph b{font-family:"Sitka Heading",Georgia,serif;font-weight:500;font-size:17px}.ph small{color:var(--mist);font-size:12.5px;margin-top:-4px}
.ph.cur b{color:var(--lamptext)}
.seg2{display:flex;gap:4px;background:var(--card);border-radius:999px;padding:4px;width:max-content;max-width:100%;overflow:auto;margin:22px 0 16px;border:1px solid var(--line)}
.seg2 a{padding:7px 16px;border-radius:999px;text-decoration:none;font-size:14px;color:var(--mist);white-space:nowrap}
.seg2 a:hover{color:var(--text)}.seg2 a.on{background:var(--act-bg);color:var(--act-fg)}.seg2 small{opacity:.7;margin-left:4px}
.cols{display:grid;grid-template-columns:minmax(0,1fr) 320px;gap:24px;align-items:start}
.chat{display:flex;flex-direction:column;gap:10px}
.b{max-width:80%;border-radius:20px;padding:11px 16px}
.b .meta{display:block;font-size:12px;opacity:.72;margin-bottom:2px}
.b p,.b .md{margin:0;font-family:"Sitka Text",Georgia,serif;font-size:16px;line-height:1.5}
.b .md p{margin:0 0 8px}.b .md>:last-child{margin-bottom:0}
.b.you{align-self:flex-end;background:var(--c);color:var(--f);border-bottom-right-radius:6px;filter:var(--cover-filter)}
.b.you a,.b.you code{color:inherit}.b.you code{background:color-mix(in srgb,var(--f) 15%,transparent)}
.b.claude{align-self:flex-start;background:var(--card);border-bottom-left-radius:6px}
.b a.more{display:inline-block;margin-top:6px;font-weight:600;color:var(--tide);text-decoration:none;font-size:14px}
.b .u{display:inline-block;background:color-mix(in srgb,var(--lamp) 20%,transparent);color:var(--lamptext);border-radius:9px;padding:2px 10px;margin:2px 0 6px;font-weight:600;font-size:13.5px}
.b.done{background:color-mix(in srgb,var(--tide) 22%,var(--card))}
.dots{display:flex;flex-wrap:wrap;gap:4px;margin-top:9px}.dots i{width:7px;height:7px;border-radius:50%;background:var(--dot-off)}
.dots i.was{background:var(--dot-was)}.dots i.on{background:var(--dot-on)}
:root:not(.day) .dots i.on{box-shadow:0 0 5px #f2c46d99}
.reply{margin-top:16px}.reply h2{font-size:21px}
.manual-view{margin:0 0 16px}.manual-view iframe{width:100%;height:78vh;border:1px solid var(--line);border-radius:16px;background:var(--card);display:block}.manual-view p{margin:8px 2px 0}
.composer{margin-top:16px;border:1px solid var(--line);border-radius:16px;background:var(--card);padding:6px 8px 6px 14px}
.composer .crow{display:flex;gap:8px;align-items:flex-end}
.composer textarea{flex:1;field-sizing:content;min-height:38px;max-height:45vh;resize:none;border:0;background:transparent;padding:8px 0;outline:none}
.composer:focus-within{border-color:var(--lamp)}
.composer .clip{position:relative;cursor:pointer;font-size:19px;padding:6px 4px;line-height:1}
.composer .clip input{position:absolute;inset:0;opacity:0;cursor:pointer;width:100%}
.composer .clip .n{font-size:12px;color:var(--lamptext);margin-left:2px}
.composer .cbtn{display:flex;gap:6px;flex-wrap:wrap}.composer .cbtn .btn{margin:0}
.composer .how summary{font-size:12px;color:var(--dim);cursor:pointer;margin:2px 0}
.composer .cnote{margin:6px 0}.composer .options{margin:6px 0}
.rail{display:flex;flex-direction:column;gap:14px}.rail .card{margin:0}
.rail .card p{color:var(--mist);font-size:14px;margin:6px 0 12px}.rail .card .banner{color:var(--text)}
.stack{display:flex;flex-direction:column;gap:9px;align-items:stretch}.stack form.do{margin:0}.stack .btn{width:100%}
.quilt{display:grid;grid-template-columns:repeat(7,1fr);gap:5px;margin-top:12px}.quilt i{aspect-ratio:1;border-radius:6px}
.legend{display:flex;flex-wrap:wrap;gap:4px 12px;margin-top:10px;font-size:12px;color:var(--mist)}
.legend i{display:inline-block;width:9px;height:9px;border-radius:3px;margin-right:5px}
.cost{font-family:"Sitka Heading",Georgia,serif;font-size:30px;line-height:1.1}
@media (max-width:1100px){.cols{grid-template-columns:minmax(0,1fr)}.row2{grid-template-columns:minmax(0,1fr)}}
@media (max-width:860px){
.app{grid-template-columns:minmax(0,1fr)}
.side{position:static;height:auto;padding:10px 10px 0}.sheet{min-height:0;padding:14px 14px 12px;border-radius:22px}
.side .blk{display:none}.side .blk.now{display:flex}.mob{display:block}
.menu{flex-direction:row;overflow:auto;gap:6px;margin:12px 0 0}.menu .gap{display:none}
.menu a{white-space:nowrap;background:var(--card2);padding:6px 12px;gap:6px;font-size:14px}
main{padding:16px 12px 40px}h1{font-size:38px}
.hero{padding:20px 18px 104px;min-height:0}.hero h1{font-size:40px}.hero .art{width:170px;height:170px;right:-18px;top:auto;bottom:-50px}
.phases .ph b{font-size:13px}.phases .ph small{font-size:11px}
.covers{grid-template-columns:1fr 1fr;gap:10px}.cover{padding:14px;border-radius:18px}.cover>.m{width:76px;height:76px}.cover h3{font-size:21px}
.cover p{-webkit-line-clamp:2}
.b{max-width:92%}.compose{grid-template-columns:minmax(0,1fr) auto;border-radius:22px}.compose select{grid-column:1/-1;grid-row:2}
.dev{grid-template-columns:64px minmax(0,1fr);gap:12px}.dev .t .m{width:38px;height:38px}.dev h3{font-size:19px}
.week .wk{min-width:0}
}
"""
CSS += mapview.CSS
CSS += mapstage.css()
CSS += homelooks.css()
CSS += (".mp-tools details{margin-bottom:6px}.mp-note{margin:0 0 10px}"
        ".mp-edit{margin-top:14px}.mp-edit form{margin:6px 0 10px}.stack.options{margin:10px 0}\n")
MAP_JS = mapstage.script()           # served as /static/map.js, on the pages that show a map


def render(site: Site, view: View, here: str = "/", notice: str = "", error: str = "") -> str:
    """The full page: the side panel (menu, dial, week, cost, Now, Pause), then the view's body."""
    banners = (f'<div class="banner ok">{esc(NOTICES[notice])}</div>' if notice in NOTICES else "") + error_box(error)
    refresh = f'<meta http-equiv="refresh" content="{view.refresh}">' if view.refresh else ""
    day = ' class="day"' if theme(site) == "day" else ""
    return (f'<!doctype html><html lang="en"{day}><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">{refresh}'
            f"<title>{esc(view.title)} · Idea thinkerer</title><style>{CSS}</style>"
            '<script src="/static/live.js" defer></script>'
            + ('<script src="/static/map.js" defer></script>' if 'class="mp-stage' in view.body else "")
            + (f'<script type="module" src="/static/home/{homelooks.SCRIPT}"></script>'
               if view.body.startswith('<div class="hl"') else "")
            + '</head><body><div class="app">'
            f'<aside class="side"><div class="sheet">{side_panel(site, here, view.active)}</div></aside>'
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
        home = setup_project(site, p)
        if p.status == "PROPOSED" and home:
            needs.append(("", f'Audit units for <a href="/project/{quote(home)}?tab=audits"><b>{esc(home)}</b></a> '
                              "wait for your OK."))
        elif p.status == "PROPOSED":
            needs.append(("", f'Proposal waiting for your review: <a href="/idea/{quote(p.name[:-3])}" '
                              f'title="{esc(p.title)}"><b>{esc(short_task(p.title, "propose"))}</b></a>'))
    projects = load_projects(site.projects_file)
    registered = {os.path.normcase(os.path.normpath(str(p.get("path") or ""))) for p in projects.values()}
    # Your registered apps too (the user's report of 2026-12-17: Watch Companion's question and gramirli's
    # grown folder showed only on their own pages): a question on a request, looks to pick, a folder to add.
    for name in projects:
        p = project_ref(site, name)
        if p is None:
            continue
        link = f'<a href="/project/{quote(name)}?tab=conversation#chat"><b>{esc(name)}</b></a>'
        if projectwork.looks_state(p.item_dir) == "pick":
            needs.append(("warn", f"Three new looks for {link} wait for your pick."))
        elif p.change == "asks":
            needs.append(("warn", f"Claude asks you first about your request on {link}."))
        try:
            grown = [s for s in growing_folders_cached(p) if s not in set(projectwork.added_units(p.item_dir))]
        except Exception:                                  # noqa: BLE001  (a page must still show)
            grown = []
        if grown:
            where = f'<a href="/project/{quote(name)}?tab=audits"><b>{esc(name)}</b></a>'
            many = len(grown) > 1
            head = (f"{where}: {len(grown)} folders have grown into units of their own" if many else
                    f"{where}: a folder has grown into a unit of its own")
            needs.append(("", head + f" ({', '.join(f'<code>{esc(s)}</code>' for s in grown[:3])}). Add "
                              f"{'them' if many else 'it'} to its audits, or leave {'them' if many else 'it'}."))
    for w in work:
        link = (f'<a href="/idea/{quote(w["slug"])}" title="{esc(w["title"])}">'
                f'<b>{esc(short_task(w["title"], "propose"))}</b></a>')
        home = os.path.normcase(os.path.normpath(w["home"])) if w.get("home") else ""
        if w["state"] == "BLOCKED":
            needs.append(("warn", f"{link} is blocked and needs your answer: "
                                  f"{inline(w['question'][:300] or 'see the item')}"))
        elif w["state"] == "DONE" and home in registered:
            pass        # taken home and registered: it lives on as a project, and new work on it is its own (2026-12-16)
        elif w["state"] == "DONE":
            needs.append(("ok", f"{link} is finished. Read its report and try it out."))
        if w.get("change") == "asks":
            needs.append(("warn", f"Claude asks you first about your change to {link}. Building waits for your "
                                  "answer."))
        elif w.get("form") == "unchosen":
            needs.append(("warn", f"Claude says what {link} should become (a page, a Windows program, an Android "
                                  "app). Pick what you get; planning waits for you."))
        elif w.get("guide") == "unapproved":
            needs.append(("warn", f"Read the guide book for {link} and approve it (or ask for a change). Nothing "
                                  "more is built until you do."))
        elif w.get("design") == "try":
            needs.append(("warn", f"Every function of {link} is built. Try it and say if it has everything you "
                                  "want; then its look is designed."))
        elif w.get("design") == "pick":
            needs.append(("warn", f"Pick one of the three looks for {link}. Building waits for the look."))
        elif w.get("design") == "unapproved":
            needs.append(("warn", f"The design for {link} is written from your pick. Approve it or ask for "
                                  "changes; building waits."))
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
    if not cfg.get("ubuntu", {}).get("build_steps") and any(r.get("sandbox_enabled") for r in st["runs"][-5:]):
        needs.append(("warn", "Claude Code now reports a working sandbox. Allowing a shell in idle runs "
                              "is your decision (SPEC.md section 6)."))
    return needs


def needs_card(site: Site, cfg: dict, st: dict, proposals: list, work: list[dict]) -> str:
    needs = needs_list(site, cfg, st, proposals, work)
    if not needs:
        return card("Needs you", '<p class="muted">Nothing right now.</p>')
    items = "".join(f'<li class="{cls}">{text}</li>' for cls, text in needs)
    return card("Needs you", f'<ul class="needs">{items}</ul>')


WEEK_LABELS = {90: "90%: keeps the last 10% for you", 98: "98%: nearly all of it"}


def week_choice(site: Site, here: str) -> str:
    """Where the pace line ends: any whole number from 10 to 98, with 90 and 98 as suggestions (the
    user's requests of 2026-12-07 and 2026-12-14). The pace line rises evenly up to it."""
    s = settings(site)
    current = week_value(s.get("weekly_ceiling")) or site.config()["quota"]["weekly_ceiling"]
    note = (' <span class="muted">Right now is on, so its limit applies for now.</span>'
            if right_now(s) is not None else "")
    return ('<p class="small"><b>How much of the week idle runs may use:</b> the pace line rises evenly through '
            f'the week up to this.{note}</p>'
            + number_form(site, here, "weekly_ceiling", current, WEEK_MIN, WHOLE_WEEK_CEILING, "Or any:", WEEK_LABELS))


def week_bar_html(q: dict, used: float, resets_at: float, measured_at: float, now: float,
                  subject: str = "Claude", extra: str = "") -> str:
    """The tall vertical weekly bar (one row per percent, striped reserve cap, golden pace line,
    green open rows, grey future rows with opening times) used for Claude, Gemini, and Claude in
    Antigravity."""
    ceiling = int(q["weekly_ceiling"])
    whole = not q.get("weekly_pace", True)
    pace = pace_line(q, resets_at, now)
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
            label = plain = f"{p}% opens {local(pace_reaches(q, resets_at, p), '%a %H:%M')}"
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
        summary = (f"<p><b>Right now is on:</b> idle runs may use the week up to {ceiling}% now, with no pace "
                   "line, until you go back to your defaults in Settings.</p>")
    elif used > pace:
        resume = pace_reaches(q, resets_at, used)
        summary = (f"<p>You're at <b>{used:g}%</b>, above the pace line ({pace:.1f}%). Idle runs wait until the "
                   f"line reaches {used:g}%, at <b>{local(resume, '%a %H:%M')}</b> (in {minutes(resume - now)}).</p>")
    else:
        summary = (f"<p>You're at <b>{used:g}%</b>, under the pace line ({pace:.1f}%), so idle runs may run "
                   "now when the other conditions allow.</p>")
    end, reset = line_end(q, resets_at), local(resets_at, '%a %H:%M')
    when = (f"at the reset, <b>{reset}</b>, when the week starts again at 0%" if end >= resets_at else
            f"at <b>{local(end, '%a %H:%M')}</b>, as your night begins, so the last points open while you're "
            f"usually still online. The week starts again at 0% at the reset, {reset}")
    side = (summary + f"<p>The pace line rises about {pace_rate(q, resets_at):.2f} points an hour and "
            f"reaches {ceiling}% {when}. Each row is one percent: dark is used, green is open to idle runs now, "
            f"grey opens at the time shown.</p><p class=\"muted small\">Your own {esc(subject)} use counts toward "
            "the week too. A run that is already going may finish a point or two past the line; the check is made "
            f"before each run starts. Measured {local(measured_at, '%a %H:%M')}.</p>" + extra)
    return f'<div class="week"><div class="wk{" compact" if compact else ""}">{"".join(rows)}</div><div class="wkside">{side}</div></div>'


def week_card(cfg: dict, reading, now: float, choice: str = "") -> str:
    """The week as a tall bar, one row per percent from just below your usage up to the ceiling:
    what is used, what idle runs may use now, and when each further percent opens as the pace line
    rises (the user's request of 2026-12-06). `choice`: week_choice's buttons."""
    q = cfg["quota"]
    seven = reading.seven_day if reading else None
    if not seven or seven.resets_at <= now:
        return card("This week", '<p class="muted">No weekly reading yet. One comes with the next idle run '
                                 "or probe.</p>" + choice)
    return card("This week", week_bar_html(q, float(seven.util), seven.resets_at, reading.at, now,
                                           subject="Claude", extra=choice))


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


def commands_text(rec) -> str:
    """"12 commands, 2 ended with an error" for a run that had commands."""
    if not isinstance(rec, dict) or not rec.get("ran"):
        return ""
    n, bad = int(rec["ran"]), int(rec.get("failed") or 0)
    return f"{n} command{'s' if n != 1 else ''}" + (f", {bad} ended with an error" if bad else "")


def commands_card(runs: list[dict]) -> str:
    """The commands of the last build step that had any, as the runner saw them in its log."""
    r = next((r for r in reversed(runs) if isinstance(r.get("commands"), dict) and r["commands"].get("last")), None)
    if not r:
        return ""
    rec = r["commands"]
    mark = {True: ("✓", "ok"), False: ("✗", "ended with an error"), None: ("·", "didn't finish")}
    rows = "".join(f'<li><span title="{mark[c.get("ok")][1]}">{mark[c.get("ok")][0]}</span> '
                   f"<code>{esc(c.get('cmd', ''))}</code></li>" for c in rec["last"] if c.get("ok") in mark)
    more = (f'<p class="muted small">The last {len(rec["last"])} of {rec["ran"]}.</p>'
            if rec["ran"] > len(rec["last"]) else "")
    return card("Commands its last build step ran",
                f'<p class="small">{esc(short_task(r.get("title", ""), "execute"))}, '
                f'{local(r.get("started"), "%d %b %H:%M")}: {esc(commands_text(rec))}. From the run\'s log, not '
                "from what it says it did. An error is often a failing test it then fixed.</p>"
                f'<ul class="cmds">{rows}</ul>{more}')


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
        ran = "; ".join(t for t in (rules.summary_text(r.get("rules")), commands_text(r.get("commands"))) if t)
        rows.append(f"<tr><td>{local(r.get('started'), '%m-%d %H:%M')}</td>"
                    f"<td>{esc(RUN_KINDS.get(kind, kind))}: {esc(short_task(r.get('title', ''), kind))}"
                    + (f"<br><span class='muted small'>{esc(ran)}</span>" if ran else "") + "</td>"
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
               f"weekly usage under {q['weekly_ceiling']}% (Right now is on without the pace line).</li>")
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
             "audit_verify": "Audit check", "map": "Map", "manual": "Manual",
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


def home_data(site: Site, cfg: dict, st: dict, needs: list[tuple[str, str]], here: str, now: float) -> dict:
    """What Home's looks draw (homelooks.py), the same things its cards show: what needs you, what runs
    next (with "Do it now" as the cards have it), what ran lately, and when idle runs can next start, with
    the times behind that sentence: the 5-hour window, the week and your night hours."""
    tasks = next_tasks(site, cfg, st)
    working = busy(site, st)
    q, reading = cfg["quota"], st["reading"]
    five = reading.five_hour if reading else None
    seven = reading.seven_day if reading else None
    own = idle_runner.is_own_window(reading, st["meta"].get("own_windows", []), now)
    window = None
    if five and five.resets_at > now:
        window = {"util": five.util, "start": five.resets_at - 5 * 3600, "reset": five.resets_at,
                  "zoneStart": five.resets_at - q["spend_zone_minutes"] * 60,
                  "zoneEnd": five.resets_at - q["min_minutes_left"] * 60,
                  "stop": q["own_window_cap"] if own else q["wrap_up_at"], "own": own}
    week = None
    if seven and seven.resets_at > now:
        whole = not q.get("weekly_pace", True)
        week = {"used": seven.util, "ceiling": int(q["weekly_ceiling"]), "whole": whole, "reset": seven.resets_at,
                "pace": float(q["weekly_ceiling"]) if whole else round(pace_line(q, seven.resets_at, now), 1)}
    run = run_in_progress(st)
    current = read_json(site.state_dir / "current_run.json", None) if run else None
    current = current if isinstance(current, dict) else {}
    recent = []
    for r in reversed(st["runs"][-6:]):
        kind = str(r.get("kind", ""))
        started = float(r.get("started") or 0)
        recent.append({"at": started, "end": float(r.get("ended") or started), "when": local(started, "%a %H:%M"),
                       "kind": kind, "name": RUN_KINDS.get(kind, kind), "ok": bool(r.get("ok")),
                       "title": short_task(r.get("title", ""), kind), "stage": homelooks.task_stage(kind)})
    return {
        "now": now // 60 * 60, "date": local(now, "%A %d %B"), "time": local(now, "%H:%M"), "hour": int(local(now, "%H")),
        "paused": site.pause.exists(), "chance": next_chance(cfg, reading, now),
        "needs": [{"cls": c, "html": h, "stage": homelooks.need_stage(c)} for c, h in needs],
        "tasks": [{"kind": t.kind, "name": KIND_NAMES[t.kind], "title": short_task(t.title, t.kind), "full": t.title,
                   "cost": t.cost, "stage": homelooks.task_stage(t.kind)} for t in tasks[:6]],
        "run": run_button(site, tasks[0], here) if tasks and not working else "",
        "working": working, "doNote": DO_NOTE, "recent": recent,
        "running": {"html": now_mini(site, st, now), "stage": homelooks.task_stage(str(current.get("kind", "")))}
        if run else None,
        "window": window, "week": week, "night": list(night_hours(settings(site))),
    }


def home_live(site: Site, here: str) -> str:
    """Home's changing part: Paused, Needs you, Next up, Recently, and the same as data for Home's looks."""
    cfg, st, now = site.config(), site.state(), time.time()
    proposals = load_proposals(site.proposals)
    work = idle_runner.work_items(proposals, site.lab)
    paused = ('<div class="banner warn"><b>Paused.</b> No idle runs start until you press “Paused: resume” in the '
              "side panel.</div>" if site.pause.exists() else "")
    needs = needs_list(site, cfg, st, proposals, work)
    n = len(needs)
    lede = ("Nothing needs you right now." if not n else "One thing needs you." if n == 1
            else f"{n} things need you.")
    return (f'<p class="lede">{lede} {esc(next_chance(cfg, st["reading"], now))}</p>' + paused
            + needs_card(site, cfg, st, proposals, work) + next_up_card(site, cfg, st, here)
            + card("Recently", recent_lines(st["runs"]))
            + homelooks.data_block(home_data(site, cfg, st, needs, here, now)))


def page_home(site: Site) -> View:
    look = homelooks.look_of(settings(site))
    compose = (section_head("A new idea", note="tie it to a project or attach files from its page")
               + compose_form(site, projects=list(load_projects(site.projects_file))))
    return View("Home", homelooks.page(look, homelooks.dock(look, hidden(site, key="home_look", back="/")),
                                       f'<div data-live="home">{home_live(site, "/")}</div>', compose), "home")


def activity_live(site: Site, here: str) -> str:
    """The Activity page: the run in progress, the scheduler's checks, and recent runs."""
    st = site.state()
    now_card = activity_card(site, st) or card(
        "What it's doing now", f'<p class="muted">Nothing is running. '
                               f'{esc(next_chance(site.config(), st["reading"], time.time()))}</p>')
    return (now_card + scheduler_card(site, st) + cost_card_week(site, st, time.time())
            + gemini_card(site, time.time()) + card("Recent runs", runs_table(st["runs"], 20)))


COST_GROUPS = (("Writing and revising proposals", {"propose", "revise"}),
               ("Planning and step briefs", {"plan", "outline", "group", "brief", "base", "warm", "council_revise"}),
               ("Guide books", {"guide"}), ("Your changes", {"change", "guide_review", "guide_apply"}),
               ("Looks and designs", {"looks", "design"}),
               ("Building steps and reports", {"step", "report"}),
               ("Audits", {"audit", "audit_verify"}), ("Maps", {"map"}), ("Usage checks", {"probe"}))


def cost_group(run: dict) -> str:
    key = idle_runner.cost_key(run)
    return next((name for name, keys in COST_GROUPS if key in keys), "Other runs")


def cost_card_week(site: Site, st: dict, now: float) -> str:
    """The cost tracker's details (the side panel's "Cost this week" links here): this week and last
    week at API prices, idle runs by kind of work and your chats by folder, and each item so far."""
    start, _ = costs.week_bounds(st["reading"], now)
    weeks = [(start, None), (start - costs.WEEK, start)]
    runs = [costs.run_totals(st["runs"], a, b, key=cost_group) for a, b in weeks]
    reviews = [gemini.review_costs(site.lab, a, b) for a, b in weeks]
    chats = [site.chats.totals(a, b) for a, b in weeks]

    def row(label: str, values: list[float], cls: str = "") -> str:
        cells = "".join(f'<td class="num">{costs.dollars(v) if v else "–"}</td>' for v in values)
        return f'<tr class="{cls}"><td>{label}</td>{cells}</tr>'

    rows = [row("<b>All together</b>", [r["dollars"] + g["dollars"] + c["dollars"]
                                        for r, g, c in zip(runs, reviews, chats)], "sum"),
            row(f"Idle runs <small>({runs[0]['runs']} this week)</small>", [r["dollars"] for r in runs], "head")]
    groups = [name for name, _ in COST_GROUPS] + ["Other runs"]
    rows += [row(esc(g), [r["by_kind"].get(g, 0.0) for r in runs], "sub") for g in groups
             if any(r["by_kind"].get(g) for r in runs)]
    rows.append(row(f"Gemini reviews of plans <small>({reviews[0]['calls']} this week)</small>",
                    [g["dollars"] for g in reviews], "head"))
    rows.append(row("Your chats with Claude Code", [c["dollars"] for c in chats], "head"))
    places = sorted({p for c in chats for p in c["by_place"]}, key=lambda p: -chats[0]["by_place"].get(p, 0.0))
    rows += [row(esc(p), [c["by_place"].get(p, 0.0) for c in chats], "sub") for p in places]
    since = local(start, "%a %d %b %H:%M")
    table = (f'<div class="table"><table class="costs"><thead><tr><th></th><th class="num">This week<br><small>since '
             f'{since}</small></th><th class="num">Last week</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>')
    items: dict[str, float] = {}
    for r in st["runs"]:
        slug = costs.item_of(r)
        if slug and isinstance(r.get("cost_usd"), (int, float)):
            items[slug] = items.get(slug, 0.0) + r["cost_usd"]
    for slug, d in gemini.review_costs(site.lab, 0)["by_item"].items():
        items[slug] = items.get(slug, 0.0) + d
    top = sorted(items.items(), key=lambda kv: -kv[1])[:6]
    names = {i.slug: i.name for i in load_ideas(site, st)} if top else {}
    so_far = ("<p class=\"small\"><b>Each item so far</b>, idle runs and Gemini reviews: " + ", ".join(
        (f'<a href="/idea/{quote(s)}">{esc(names[s])}</a>' if s in names else esc(s)) + f" {costs.dollars(d)}"
        for s, d in top) + ".</p>") if top else ""
    unpriced = chats[0]["unpriced"] + chats[1]["unpriced"]
    note = (f"<p class=\"muted small\">These are API prices (checked {costs.PRICES_CHECKED}), not what you pay: "
            "your subscription covers this use. They show what the same tokens would cost bought one by one. Idle "
            "runs use the cost Claude Code reports for each run. Your chats are priced from each reply's token counts "
            "in Claude Code's transcripts on this PC; the Building_Acc folder is never opened, so its chats are not "
            "counted. Claude Code deletes transcripts after 30 days by default, so older weeks can't be counted."
            + (f" {unpriced} replies used a model with no price here and are left out." if unpriced else "")
            + f" Gemini reviews are priced from their token counts at Gemini 4 Neon's price, ${gemini.PRICES['gemini-4-neon'][0]:g} "
            f"per million tokens in and ${gemini.PRICES['gemini-4-neon'][1]:g} out, thinking included (from price lists "
            f"citing Google's, checked {gemini.PRICES_CHECKED}).</p>")
    return (f'<section class="card" id="cost"><h2>What this would cost through the API</h2>{table}{so_far}{note}'
            "</section>")


def gemini_card(site: Site, now: float) -> str:
    """Your Gemini quota in full, and what it does and doesn't cover."""
    q = site.gemini.get(now)
    if q:
        s, cfg = settings(site), site.config()
        measured = float(q.get("at") or now)

        def group_block(title: str, grp: dict, player_key: str) -> str:
            lim = player_limits(cfg, s, player_key, now)
            wk = grp.get("weekly") or {}
            fv = grp.get("five_hour") or {}
            fv_on = bool(fv.get("started") and float(fv.get("resets_at") or 0) > now)
            fv_sub = (f"{float(fv.get('used', 0)):g}% used, resets {local(fv['resets_at'], '%a %H:%M')}"
                      if fv_on else "not started")
            fv_html = (f'<div class="small" style="margin:6px 0 2px"><b>5-hour window:</b> {esc(fv_sub)}</div>'
                       + meter(float(fv.get("used", 0)) if fv_on else 0,
                               [(int(lim["five_hour_cap"]), f"5-hour limit {int(lim['five_hour_cap'])}%")]))
            if wk.get("started") and float(wk.get("resets_at") or 0) > now:
                return f"<h3>{esc(title)}</h3>" + week_bar_html(
                    lim, float(wk.get("used", 0)), float(wk["resets_at"]), measured, now,
                    subject=title, extra=fv_html)
            return f"<h3>{esc(title)}</h3>{player_meters(grp, lim, now)}"

        blocks = [group_block("Gemini", q, "gemini")]
        claude = q.get("claude_group") or {}
        if claude:
            blocks.append(group_block("Claude in Antigravity", claude, "agy_claude"))
        top = ("".join(blocks)
               + f'<p class="small" style="margin-top:10px">Read {when_text(measured, now)}, about every '
               f'{gemini.QUOTA_EVERY // 60} minutes while this page is open. It covers {esc(q.get("models") or "the Gemini models")}. '
               f'<a href="/settings#gemini-limits">Change limits</a></p>')
    else:
        top = ('<p class="muted">No reading yet. It comes from <code>agy usage</code> (the Antigravity CLI), which is '
               "asked about every 10 minutes while this page is open.</p>")
    return (f'<section class="card" id="gemini"><h2>Gemini</h2>{top}<p class="muted small">This is your Google AI '
            "plan's quota for Gemini in Antigravity: the CLI that writes the plan reviews, and the Antigravity app. "
            "Asking for it sends Google nothing but the request and costs no tokens. The Gemini app "
            "(gemini.google.com and the phone app) has its own daily limits, which Google doesn't let programs "
            "read, so they can't be shown here; whether its use also counts in these numbers, Google doesn't "
            "say.</p></section>")


PLAYER_CAP_LABELS = {85: "85%: like Claude's", 100: "All of it"}


def player_card(site: Site, player: str, here: str, now: float) -> str:
    """The limits of a quota other than your Claude plan's (NEXT-PLAN 6.4): where it stands, its 5-hour
    limit, its weekly ceiling with the pace line, and "Use its whole week" until its reset. Jobs on it
    wait while it's over them (idle_runner.hold_player_tasks)."""
    s = settings(site)
    lim = player_limits(site.config(), s, player, now)
    name = PLAYERS[player]
    reading = site.gemini.get(now)
    group = gemini.group_of(reading, player)
    r = (s.get("players") or {}).get(player, {}) if isinstance(s.get("players"), dict) else {}
    if lim["right_now"]:
        rn = (f'<p><b>Right now:</b> all of it, the week up to {lim["weekly_ceiling"]}% without the pace line, until '
              f'{local(lim["until"], "%a %H:%M") if lim.get("until") else "you go back"}.</p>'
              f'<form method="post" action="/settings" class="do">{hidden(site, key="player_right_now_off", player=player, back=here)}'
              '<button class="btn ok">Back to my defaults</button></form>')
    else:
        rn = (f'<form method="post" action="/settings" class="do">{hidden(site, key="player_right_now", player=player, back=here)}'
              f'<button class="btn">Use its whole week</button></form>'
              f'<p class="muted small">All of a window and the week up to {WHOLE_WEEK_CEILING}% without the pace line, '
              "until its weekly reset. For the days before it.</p>")
    q = site.config()["quota"]                      # your defaults: what applies when Right now is off
    r = r if isinstance(r, dict) else {}
    cap_now = cap_value(r.get("five_hour_cap"))
    week_now = week_value(r.get("weekly_ceiling"))
    cap_now = cap_now if cap_now is not None else q["wrap_up_at"]
    week_now = week_now if week_now is not None else q["weekly_ceiling"]
    controls = (
        "<p class=\"small\"><b>How much of a 5-hour window its jobs may use:</b></p>"
        + number_form(site, here, "player_limit", cap_now, CAP_MIN, 100, "Or any:", PLAYER_CAP_LABELS,
                      player=player, field="five_hour_cap")
        + "<p class=\"small\"><b>How much of its week:</b> the pace line rises evenly through its week up to "
        "this.</p>"
        + number_form(site, here, "player_limit", week_now, WEEK_MIN, WHOLE_WEEK_CEILING, "Or any:",
                      WEEK_LABELS, player=player, field="weekly_ceiling")
        + rn
        + '<p class="muted small">The same rules as Claude\'s runs: a job doesn\'t start over these, nor '
        f'within {lim["min_minutes_left"]} minutes of the 5-hour reset. Unlike Claude\'s, a job may start a '
        "5-hour window of this quota (at night, say), since you rarely use it yourself.</p>"
    )
    if group:
        five, week = group.get("five_hour") or {}, group.get("weekly") or {}
        five_on = bool(five.get("started") and float(five.get("resets_at") or 0) > now)
        week_on = bool(week.get("started") and float(week.get("resets_at") or 0) > now)
        why = quota_gate(group, lim, now, name)
        jobs_line = f'<p class="small" style="margin-top:8px"><b>Jobs on it now:</b> {"wait: " + esc(why) if why else "may start"}.</p>'
        five_sub = (f"{float(five.get('used', 0)):g}% used, resets {local(five['resets_at'], '%a %H:%M')}"
                    if five_on else "not started")
        five_bar = (f'<div class="small" style="margin:8px 0 2px"><b>5-hour window:</b> {esc(five_sub)}</div>'
                    + meter(float(five.get("used", 0)) if five_on else 0,
                            [(int(lim["five_hour_cap"]), f"5-hour limit {int(lim['five_hour_cap'])}%")]))
        if week_on:
            measured = float((reading or {}).get("at") or now)
            body = week_bar_html(lim, float(week.get("used", 0)), float(week["resets_at"]), measured, now,
                                 subject=name, extra=five_bar + jobs_line + controls)
        else:
            body = player_meters(group, lim, now) + jobs_line + controls
    else:
        body = '<p class="muted">No reading yet (it comes from <code>agy usage</code>).</p>' + controls
    return card(f"{name}: its limits", body, f"player-{player}")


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
    names = {"proposal": "Proposals", "plan": "Planning", "brief": "Step briefs", "guide": "Guide book and look",
             "change": "Answering your changes", "execute": "Coding a step", "execute_retry": "Retrying a failed step",
             "audit": "Audits", "map": "Drawing maps", "form": "What a new app becomes", "manual": "Manuals",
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


def appearance_card(site: Site) -> str:
    """Light or dark pages: by default they follow your night hours (the night budget's hours)."""
    s = settings(site)
    current = s.get("appearance") if s.get("appearance") in APPEARANCES else "auto"
    start, end = night_hours(s)
    buttons = "".join(
        f'<form method="post" action="/settings" class="do">{hidden(site, key="appearance", value=k, back="/settings")}'
        f'<button class="btn {"main" if k == current else ""}"{" disabled" if k == current else ""}>{esc(label)}'
        f'{" ✓" if k == current else ""}</button></form>' for k, label in APPEARANCES.items())
    return card("Appearance", f'<p class="muted small">Following your night hours, the pages are dark from {start} to '
                              f'{end} and light the rest of the day. Change the hours under Budget.</p>'
                              f'<div class="build">{buttons}</div>', "")


def job_players_card(site: Site) -> str:
    """Who does each job: Claude, Gemini, or Gemini when Claude's quota is low (NEXT-PLAN 6.5)."""
    cfg, s = site.config(), settings(site)
    rows = []
    for job, (label, _, kind) in players.JOBS.items():
        cur, _ = players.choice(job, cfg, s)
        model_label = "Gemini 4 Neon" if kind == "thinking" else "Gemini 4 Hydrogen"
        opts = "".join(
            f'<option value="{esc(k)}"{" selected" if k == cur else ""}>{esc(v)}</option>'
            for k, v in players.CHOICES.items())
        rows.append(f'<tr><td>{esc(label)}</td><td class="muted small">{esc(model_label)}</td>'
                    f'<td><select name="job_{esc(job)}">{opts}</select></td></tr>')
    return card("Who does each job",
                '<p class="muted small">Gemini jobs use Gemini\'s own quota and limits above, and do not '
                'need an active Claude window. Strict-privacy projects stay on Claude unless '
                '<code>allow_gemini = true</code> is set for them in <code>projects.toml</code>.</p>'
                f'<form method="post" action="/settings">{hidden(site, key="job_players", back="/settings")}'
                '<div class="table"><table><thead><tr><th>Job</th><th>Gemini model</th><th>Player</th></tr></thead>'
                f'<tbody>{"".join(rows)}</tbody></table></div>'
                '<div class="buttons"><button class="btn ok">Save players</button></div></form>', "")


def page_settings(site: Site, error: str = "", about: str | None = None, status: int = 200) -> View:
    cfg, st, now = site.config(), site.state(), time.time()
    out = ["<h1>Settings</h1>", '<h2 class="part">Budget</h2>', windows_switch(site, "/settings"),
           f'<div id="week">{week_card(cfg, st["reading"], now, week_choice(site, "/settings"))}</div>',
           '<h2 class="part" id="gemini-limits">Gemini and Antigravity</h2>',
           *(player_card(site, p, "/settings", now) for p in PLAYERS),
           job_players_card(site),
           '<h2 class="part" id="you">You</h2>', appearance_card(site), about_card(site, error, about)]
    learned = site.ideas / "learned.md"
    if learned.exists():
        text = re.sub(r"\A\s*# [^\n]*\n", "", read_doc(learned)[0])     # the card has its own heading
        out.append(card("What it learned from your decisions", f'<div class="md">{md(text, "ideas")}</div>'))
    out += ['<h2 class="part" id="help">How it works</h2>', models_card(cfg), how_card(cfg)]
    return View("Settings", "".join(out), "settings", status)


# ---------- everything you started, from idea to project (PRODUCT.md sections 1 and 4) ----------

STAGE_NAMES = [name for name, _ in drawings.STAGES]


def title_parts(title: str) -> tuple[str, str, list[str]]:
    """("Watch Companion", "Stremio-linked recommender …", ["Python"]) from a proposal's title: the
    name before its first colon, the rest, and the technology in brackets at the end ("patch to …"
    is left out: the page says which project it improves)."""
    name, _, rest = str(title).partition(": ")
    if not rest:
        return clip(name, 70), "", []
    tech = []
    m = re.search(r"\s*\(([^()]*)\)\s*$", rest)
    if m:
        rest = rest[:m.start()]
        tech = [t.strip() for t in m.group(1).split(",") if t.strip() and not t.strip().lower().startswith("patch to")]
    return clip(name.strip(), 70), rest.strip(), tech


@dataclass
class Idea:
    """One thing you started: an idea line, then its proposal, then its lab folder once approved."""
    slug: str                      # the proposal's file stem; the idea's key (attachments.idea_key) before that
    title: str                     # the proposal's title, or the idea line
    idea: str                      # the idea line
    origin: str                    # "your idea" or "Gemini's suggestion"
    proposal: object = None        # tasks.Proposal, once written
    fields: dict = field(default_factory=dict)      # the proposal's "Name: value" lines
    item_dir: Path | None = None   # lab\<slug>, once approved and set up
    progress: object = None        # tasks.Progress, once planned
    guide: str = ""                # lab.guide_state, once planned
    design: str = ""               # lab.design_state, once the guide book is approved and while it's built
    change: str = ""               # lab.change_state while it's built: "review", "asks" or ""
    form: str = ""                 # lab.form_state before the plan: "missing", "unchosen", "ok" or ""
    meta: dict = field(default_factory=dict)        # lab\<slug>\item.json
    queue: str = ""                # not yet written: "next", "waiting" or "failed"
    since: float = 0.0             # when its proposal's status last changed

    is_project = False
    name = property(lambda self: title_parts(self.title)[0])
    line = property(lambda self: title_parts(self.title)[1])
    tech = property(lambda self: title_parts(self.title)[2])
    href = property(lambda self: f"/idea/{quote(self.slug)}")
    post = property(lambda self: f"/work/{quote(self.slug)}")      # where its forms go
    motif = property(lambda self: "folder" if self.proposal and self.proposal.kind == "audit setup"
                     else drawings.idea_motif(self.fields.get("Picture", ""), self.name, self.title, self.idea))
    hue = property(lambda self: drawings.hue(self.motif, self.slug))
    style = property(lambda self: drawings.cover_style(self.hue))
    status = property(lambda self: self.proposal.status if self.proposal else "")
    done = property(lambda self: sum(s.done for s in self.progress.steps) if self.progress else 0)
    total = property(lambda self: len(self.progress.steps) if self.progress else 0)
    finished = property(lambda self: bool(self.progress and self.progress.state == "DONE"))

    @property
    def project(self) -> str:
        """The project it improves, if it's about one."""
        m = re.search(r"project `([^`]+)`", self.idea)
        return self.fields.get("Project") or self.meta.get("project") or (m.group(1) if m else "")

    @property
    def stage(self) -> float:
        """How far it has come, as the moon's phase: drawings.STAGES."""
        if not self.proposal:
            return 0.0
        if self.status != "APPROVED":
            return 0.25
        if self.finished:
            return 1.0
        return 0.78 if self.done else 0.5

    def state(self) -> str:
        """Where it is, in a few words."""
        if not self.proposal:
            return {"next": "next to be written", "failed": "failed twice; see the logs"}.get(self.queue,
                                                                                             "waiting to be written")
        if self.status != "APPROVED":
            return {"PROPOSED": "waiting for your decision", "REVISE": "being revised from your notes",
                    "REJECTED": "rejected"}.get(self.status, self.status.lower())
        p = self.progress
        if not p:
            return {"missing": "approved: Claude says what it should become next",
                    "unchosen": "pick what you get"}.get(self.form, "approved: planning comes next")
        if p.state == "DONE":
            return "finished"
        if p.state == "BLOCKED":
            return "a question for you"
        change = {"review": "Claude answers your change next", "asks": "Claude asks you about your change"}.get(self.change)
        if change:
            return change
        if self.guide == "unapproved":
            return "the guide book is waiting for your OK"
        design = DESIGN_SHORT.get(self.design)
        if design:
            return design
        if not self.done:
            return f"planned in {self.total} steps" + (": the guide book comes next" if self.guide == "missing" else "")
        return f"building: {self.done} of {self.total} steps"


def idea_of(site: Site, st: dict, p) -> Idea:
    stem = p.name[:-3]
    path = site.proposals / p.name
    fields = split_head(read_doc(path)[0])[1] if path.exists() else {}
    i = Idea(stem, p.title, p.inbox_line, p.origin, p, fields,
             since=float((st["seen"].get(p.name) or {}).get("since") or 0))
    item_dir = valid_item(site, stem)
    if item_dir and p.status == "APPROVED":
        i.item_dir, i.meta = item_dir, lab.load_item(item_dir) or {}
        f = item_dir / "PROGRESS.md"
        i.progress = parse_progress(read_doc(f)[0]) if f.exists() else None
        i.guide = lab.guide_state(item_dir) if (item_dir / "PLAN.md").exists() else ""
        i.form = lab.form_state(item_dir, i.meta) if i.progress is None else ""
        i.change = lab.change_state(item_dir) if i.progress and i.progress.state != "DONE" else ""
        if i.guide == "ok" and i.progress and i.progress.state not in ("DONE", "BLOCKED"):
            i.design = lab.look_gate(item_dir, i.progress)
    return i


def load_ideas(site: Site, st: dict) -> list[Idea]:
    """Every proposal, then the ideas not written up yet, in the order they'll be written."""
    out = [idea_of(site, st, p) for p in load_proposals(site.proposals) if not p.name.startswith("_")]
    max_attempts = site.config()["runs"]["max_attempts"]
    next_seen = False
    for origin, line in load_inbox(site.inbox):
        if st["inbox_map"].get(line):                 # written (its file may have been removed since)
            continue
        if st["attempts"].get(f"propose:{line}", 0) >= max_attempts:
            queue = "failed"
        elif not next_seen:
            queue, next_seen = "next", True
        else:
            queue = "waiting"
        out.append(Idea(attachments.idea_key(line), line, line, origin, queue=queue))
    return out


def find_idea(site: Site, st: dict, slug: str) -> Idea | None:
    path = valid_proposal(site, f"{slug}.md")
    if path:
        return idea_of(site, st, parse_proposal(path.name, read_doc(path)[0]))
    if re.fullmatch(r"idea-[0-9a-f]{10}", slug):
        for i in load_ideas(site, st):
            if i.slug == slug:
                return i
        for line, entry in st["inbox_map"].items():   # written meanwhile: its proposal's page
            if attachments.idea_key(line) == slug and isinstance(entry, dict) and entry.get("proposal"):
                found = valid_proposal(site, entry["proposal"])
                return idea_of(site, st, parse_proposal(found.name, read_doc(found)[0])) if found else None
    return None


def day_label(day: str) -> str:
    """"Dec 3" from "2026-12-03"."""
    try:
        t = time.strptime(day, "%Y-%m-%d")
    except ValueError:
        return ""
    return f"{time.strftime('%b', t)} {t.tm_mday}"


def days_since(ts: float, now: float) -> int:
    return max(0, int((now - ts) // 86400)) if ts else 0


def origin_label(i: Idea) -> str:
    if i.project:
        return f"Improves {i.project}"
    return {"your idea": "Your idea", "Gemini's suggestion": "Gemini's suggestion"}.get(i.origin, i.origin.capitalize())


def cover(i: Idea, tags: list[str]) -> str:
    chips = "".join(f"<span>{esc(t)}</span>" for t in tags if t)
    stage = STAGE_NAMES[[f for _, f in drawings.STAGES].index(i.stage)]
    return (f'<a class="cover" href="{i.href}" style="{i.style}" title="{esc(i.title)}">{drawings.svg(i.motif, "m big")}'
            f'<span class="phase" title="{stage}">{drawings.moon(i.stage, 24)}</span>{drawings.svg(i.motif)}<div>'
            f'<h3>{esc(i.name)}</h3><p>{esc(i.line or i.idea)}</p><div class="tags">{chips}</div></div></a>')


def tile(i: Idea, cls: str = "") -> str:
    return (f'<a class="{cls}" href="{i.href}" title="{esc(i.title)}"><span class="t" style="{i.style}">'
            f'{drawings.svg(i.motif)}</span>{esc(i.name)}</a>')


def section_head(title: str, count: int = 0, note: str = "", right: str = "") -> str:
    return (f'<div class="sec"><h2>{title}</h2>' + (f'<span class="cnt">{count}</span>' if count else "")
            + (f"<small>{note}</small>" if note else "") + right + "</div>")


def steps_of(i: Idea) -> str:
    m = re.search(r"over (\d+) steps", i.fields.get("Cost estimate", ""))
    return f"{m.group(1)} steps" if m else ""


def compose_form(site: Site, idea: str = "", project: str = "", projects=()) -> str:
    """A new idea: one line is enough. It can be about one of your projects (the proposal then reads its code)."""
    options = "".join(f'<option value="{esc(n)}"' + (" selected" if n == project else "") + f">About {esc(n)}</option>"
                      for n in projects)
    return (f'<form class="compose" method="post" action="/ideas">{hidden(site)}'
            '<textarea name="idea" rows="1" aria-label="A new idea" placeholder="A new idea. A rough line is enough, in '
            f'Turkish or English…">{esc(idea)}</textarea>'
            f'<select name="project" aria-label="Is it about one of your projects?"><option value="">A new app</option>'
            f'{options}</select><button class="btn lamp">Add idea</button></form>')


def page_ideas(site: Site, error: str = "", idea: str = "", project: str = "", status: int = 200) -> View:
    cfg, st, now = site.config(), site.state(), time.time()
    # A project's audit setup is decided on that project's Audits tab (the user's request of 2026-12-11).
    items = [i for i in load_ideas(site, st) if not setup_project(site, i.proposal)]
    waiting = [i for i in items if i.status == "PROPOSED"]
    revising = [i for i in items if i.status == "REVISE"]
    rejected = [i for i in items if i.status == "REJECTED"]
    unwritten = [i for i in items if not i.proposal]
    cap = cfg["runs"]["max_open_proposals"]
    n = len(waiting)
    lede = ((f"{n} proposals are waiting for you. " if n > 1 else "One proposal is waiting for you. " if n
             else "No proposals are waiting for you. ") + "New ones are written in the last hour of a 5-hour window.")
    out = ["<h1>Ideas</h1>", f'<p class="lede">{lede}</p>', error_box(error),
           compose_form(site, idea, project, list(load_projects(site.projects_file)))]
    if n >= cap:
        out.append(f'<div class="banner warn">New proposals are on hold: {n} are waiting for your review (the limit is '
                   f"{cap}). Decide on some to make room.</div>")
    if waiting:
        out.append(section_head("Waiting for your decision", n, "approve, ask for changes, or reject"))
        out.append('<div class="covers">' + "".join(
            cover(i, [steps_of(i), f"Waiting {days_since(i.since, now)} days" if days_since(i.since, now) > 1 else
                      origin_label(i)]) for i in waiting) + "</div>")
    if revising:
        out.append(section_head("Being revised", len(revising), "from your notes"))
        out.append('<div class="covers">' + "".join(cover(i, [origin_label(i), steps_of(i)]) for i in revising) + "</div>")
    task = None if busy(site, st) or n >= cap else task_for(next_tasks(site, cfg, st), "propose")
    nxt = next((i for i in unwritten if task and i.idea == task.data.get("line")), None) or \
        next((i for i in unwritten if i.queue == "next"), None)
    left = right = ""
    if nxt:
        go = (run_button(site, task, "/ideas") if task and task.data.get("line") == nxt.idea else
              f'<small>{esc(next_chance(cfg, st["reading"], now))}</small>')
        left = (section_head("Next to be written")
                + f'<div class="wide" style="{nxt.style}"><span class="phase">{drawings.moon(0, 24)}</span>'
                  f'{drawings.svg(nxt.motif)}<div><h3><a href="{nxt.href}">{esc(nxt.name)}</a></h3>'
                  f"<p>{esc(clip(nxt.line or nxt.idea, 220))}</p>{go}<small>{esc(origin_label(nxt))}</small></div></div>")
    rest = [i for i in unwritten if i is not nxt]
    if rest:
        right = (section_head("Waiting to be written", len(rest), "in this order")
                 + '<div class="shelfbox"><div class="shelf">'
                 + "".join(tile(i, "gone" if i.queue == "failed" else "") for i in rest) + "</div></div>")
    if left or right:
        out.append(f'<div class="row2"><div>{left}</div><div>{right}</div></div>')
    if not items:
        out.append(card("", '<p class="muted">No ideas yet. Write one above: a rough line is enough.</p>'))
    if rejected:
        out.append(f'<details class="sec-more"><summary>{section_head("Rejected", len(rejected))}</summary>'
                   '<div class="shelfbox"><div class="shelf">' + "".join(tile(i) for i in rejected) + "</div></div></details>")
    out.append(f'<p class="muted small">Your ideas are kept in <a href="/file/ideas/inbox.md">inbox.md</a>. To change '
               "or remove one not written up yet, open it; once it has a proposal, ask for changes there.</p>")
    return View("Ideas", "".join(out), "ideas", status)


def dots(a: int, b: int, total: int) -> str:
    cells = "".join(f'<i class="{"on" if a <= n <= b else "was" if n < a else ""}"></i>' for n in range(1, total + 1))
    return f'<span class="dots" role="img" aria-label="steps {a} to {b} of {total}">{cells}</span>'


def work_live(site: Site, here: str) -> str:
    """The In development list: each approved idea with where it is."""
    st, cfg = site.state(), site.config()
    items = [i for i in load_ideas(site, st) if i.status == "APPROVED" and not i.finished
             and not (i.proposal and i.proposal.kind == SETUP_KIND)]          # audits live on the project's page
    if not items:
        return card("", '<p class="muted">Nothing approved yet. Approve a proposal on the <a href="/ideas">Ideas</a> '
                        "page and it is planned and built here.</p>")
    whole = keep_going(site)
    rows = []
    for i in items:
        flag = ""
        if i.slug in whole:
            status = waiting_reason(site, cfg, st, i.slug)
            flag = (' <span class="badge s-approved">building the whole project</span>'
                    + (f'<br><span class="small">{esc(status)}</span>' if status else ""))
        rows.append(f'<a class="dev" href="{i.href}" style="{i.style}"><span class="t">{drawings.svg(i.motif)}</span>'
                    f'<div><h3>{esc(i.name)}</h3><p>{esc(i.state()[:1].upper() + i.state()[1:])}.{flag}</p>'
                    + (dots(1, i.done, i.total) if i.total else "") + "</div></a>")
    return f'<div class="devs">{"".join(rows)}</div>'


def page_work(site: Site) -> View:
    return View("In development", '<h1>In development</h1><p class="lede">Approved ideas: planned, agreed with you in '
                "a guide book, then built step by step in a sandbox folder.</p>"
                f'<div data-live="work">{work_live(site, "/work")}</div>', "work")


# ---------- one idea's page ----------

TABS = (("conversation", "Conversation"), ("map", "Map"), ("proposal", "Proposal"), ("guide", "Manual"),
        ("progress", "Progress"), ("files", "Files"), ("rules", "Rules"))


def bubble(m, base: str, call_html: Callable | None = None) -> str:
    """One message. call_html draws a call a step made with its "Reverse this" (part 6); without it
    the calls are listed plainly."""
    who = "You" if m.who == "you" else "Claude"
    when = day_label(m.day)
    body = f'<div class="md">{md(m.text, base)}</div>' if m.block else f"<p>{inline(m.text, base)}</p>"
    if m.kind == "change" and m.who == "claude":
        body = '<span class="u">About your change</span>' + body
    if m.calls:
        body += '<ul class="calls">' + "".join(call_html(c) if call_html else f"<li>{call_line(c, base)}</li>"
                                               for c in m.calls) + "</ul>"
    if m.steps:
        body += dots(*m.steps)
    if m.link:
        body += f'<a class="more" href="?tab={m.link[1]}">{esc(m.link[0])}</a>'
    cls = f"b {m.who}" + (" done" if m.kind == "done" else "")
    return f'<div class="{cls}"><span class="meta">{who}{", " + when if when else ""}</span>{body}</div>'


def phases(i: Idea, msgs: list) -> str:
    """The five stages as moons, each with its date."""
    days = lambda kinds: [m.day for m in msgs if m.kind in kinds and m.day]          # noqa: E731
    built = days({"built"})
    span = ""
    if built:
        a, b = built[0], built[-1]
        span = day_label(a) if a == b else (f"{day_label(a)} to {int(b[8:])}" if a[:7] == b[:7] else
                                            f"{day_label(a)} to {day_label(b)}")
    # The guide book's date is the day it was written: the plan's date there read as "the guide is ready".
    dates = [(days({"idea"}) or [""])[0], (days({"proposal"}) or [""])[0], (days({"guide"}) or [""])[0], "",
             (days({"done"}) or [""])[0]]
    current = [f for _, f in drawings.STAGES].index(i.stage)
    out = []
    for n, ((name, f), day) in enumerate(zip(drawings.STAGES, dates)):
        label = span if n == 3 else day_label(day)
        cls = "ph cur" if n == current else "ph todo" if n > current else "ph"
        out.append(f'<div class="{cls}">{drawings.moon(f)}<b>{name}</b><small>{label or "&nbsp;"}</small></div>')
    return f'<div class="phases" aria-label="Now at: {STAGE_NAMES[current]}">{"".join(out)}</div>'


def quilt(i: Idea) -> str:
    """The steps as squares, coloured by the day each was built."""
    if not i.progress:
        return ""
    when = []
    for s in i.progress.steps:
        m = conversation.DONE_RE.search(s.text)
        when.append(m.group(1) if s.done and m else "")
    days = sorted({d for d in when if d})
    if not days:
        return ""
    tint = {d: 30 + round(70 * (n + 1) / len(days)) if len(days) > 1 else 100 for n, d in enumerate(days)}
    color = lambda d: f"color-mix(in srgb,var(--c) {tint[d]}%,var(--quilt-base))"          # noqa: E731
    cells = "".join(f'<i style="background:{color(d)}" title="step {s.n:02d}, {day_label(d)}"></i>' if d else
                    f'<i style="background:var(--future)" title="step {s.n:02d}, not built yet"></i>'
                    for s, d in zip(i.progress.steps, when))
    legend = "".join(f'<span><i style="background:{color(d)}"></i>{day_label(d)}: {when.count(d)}</span>' for d in days)
    head = (f"{i.total} steps in {len(days)} day{'s' if len(days) > 1 else ''}" if i.done == i.total else
            f"{i.done} of {i.total} steps so far")
    return card(head, f'<div class="quilt" role="img" aria-label="{head}">{cells}</div><div class="legend">{legend}</div>')


def decision_form(site: Site, i: Idea, text: str, note: str, priority: str) -> str:
    name = i.proposal.name
    priority = priority or (str(i.proposal.priority) if i.proposal.priority else "")
    audit = i.proposal.kind == "audit setup"
    return (f'<form method="post" action="/proposals/{quote(name)}">{hidden(site, h=text_hash(text))}'
            '<label for="note">Your notes for Claude</label>'
            + ('<textarea id="note" name="note" placeholder="Approve: say anything about the units, e.g. “the '
               'dashboard is a small helper, merge it”.\nAsk for changes: say what to change.\nReject: say why.">'
               if audit else
               '<textarea id="note" name="note" placeholder="Approve: answer the questions under “Needs from you” '
               'here, e.g. “2D only is fine; SI units”.\nAsk for changes: say what to change.\nReject: say why; '
               'future proposals learn from it.">')
            + f"{esc(note)}</textarea>"
            + ('<div class="row"><label for="priority" style="margin:8px 0">Priority</label>'
               f'<input class="narrow" type="number" min="1" max="99" id="priority" name="priority" '
               f'value="{esc(priority)}"><span class="muted small">optional; when several are approved, 1 is '
               "built first</span></div>" if not audit else "")
            + ('<label for="then">After approving</label><select id="then" name="then">'
               '<option value="wait">Wait for idle time (the last hour before a reset)</option>'
               '<option value="plan">Start now: what it becomes, the plan, then let me choose</option>'
               '<option value="all">Build the whole project now, step after step</option></select>'
               if not audit else "")
            + ('<label class="check"><input type="checkbox" name="council" value="1"'
               + (" checked" if i.slug in council.wanted(site.lab) else "")
               + f'> Have Gemini review the plan before building</label><p class="muted small">{esc(COUNCIL_NOTE)}</p>'
               if not audit and privacy_of(site, name) != "strict" else "")
            + '<div class="buttons">'
            '<button class="btn ok" name="action" value="APPROVED">Approve</button>'
            '<button class="btn warn" name="action" value="REVISE">Ask for changes</button>'
            '<button class="btn bad" name="action" value="REJECTED">Reject</button>'
            + ('<button class="btn" name="action" value="PROPOSED">Back to waiting</button>'
               if i.status != "PROPOSED" else "")
            + "</div></form>")


def proposal_tab(site: Site, i: Idea, ptext: str, note: str, priority: str, opened: bool = False) -> str:
    """The Proposal tab (SPEC.md 5.8, part 4; PRODUCT.md 10.4): the rough map, what it is and "Before
    you decide" first, the whole proposal one click away, then your decision. A proposal written
    before maps shows whole, as it always did."""
    if not ptext:
        return card("", "<p class=\"muted\">The proposal isn't written yet. It says what would be built, why it "
                        "fits you, the plan, the risks, and what it needs from you.</p>")
    title, fields, body = split_head(ptext)
    meta = "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>"
                   for k in ("Origin", "Cost estimate", "Priority", "Kind", "Project") if (v := fields.get(k)))
    head = f'<dl class="fields">{meta}</dl>' if meta else ""
    whole = f'<div class="md">{md(body, "ideas/proposals")}</div>'
    form = decision_form(site, i, ptext, note, priority)
    decide = (f'<section class="card reply" id="reply"><h2>Your decision</h2>{form}</section>' if i.status == "PROPOSED"
              else card("", f'<details{" open" if opened else ""}><summary>Change your decision</summary>{form}</details>'))
    rough, what = conversation.section(ptext, "Map"), conversation.section(ptext, "What it is")
    before = conversation.section(ptext, "Before you decide")
    if not rough and not before:
        return card(esc(title), head + whole) + decide
    picture, drawn = "", rough_map(ptext)
    if drawn:                                    # a click opens the part on the Map tab
        link = lambda inside, pid: "?tab=map" + (f"&part={quote(pid)}" if pid else "")         # noqa: E731
        picture = f'<div class="mp">{mapview.svg(maps.parse(drawn), "", "", None, link)}</div>'
    elif rough:
        picture = f'<div class="md">{md(rough, "ideas/proposals")}</div>'
    return (card(esc(title), head + picture + (f'<div class="md">{md(what, "ideas/proposals")}</div>' if what else ""))
            + (card("Before you decide", f'<div class="md">{md(before, "ideas/proposals")}</div>') if before else "")
            + card("", f"<details><summary>The whole proposal</summary>{whole}</details>")
            + decide)


def composer(site: Site, action: str, ctext: str, text: str, top: str, note: str, buttons: str,
             folded: bool) -> str:
    """The message box, small (the user's request of 2026-12-14: it took a lot of space): one line that
    grows as you write, files behind 📎, the buttons beside it. `note` explains what happens; it is
    folded away (`folded`) when nothing waits, and shown while Claude asks or is about to answer."""
    how = (f'<details class="how"><summary>How this works</summary><p class="small">{note}</p></details>' if folded
           else f'<p class="small cnote">{note}</p>')
    return (f'<section class="composer" id="chat">'
            f'<form method="post" action="{action}" enctype="multipart/form-data">{hidden(site, h=text_hash(ctext))}'
            f'{"" if folded else how}{top}<div class="crow">'
            f'<textarea id="chat-text" name="text" rows="1" placeholder="Write to Claude…" '
            f'aria-label="Your message">{esc(text)}</textarea>'
            '<label class="clip" title="Attach files (pictures, documents, code)">📎<span class="n"></span>'
            '<input type="file" id="chat-files" name="files" multiple aria-label="Attach files"></label>'
            f'<div class="cbtn">{buttons}</div></div>{how if folded else ""}</form></section>')


def chat_card(site: Site, i: Idea, text: str = "") -> str:
    """The message box at the end of the conversation of work in development (PRODUCT.md 3C): a wish in
    plain words, with files. Claude says what it understood, then changes the plan itself or asks you
    first. While it asks, its options are buttons, next to Reply and "Drop my change"."""
    if not i.item_dir or i.status != "APPROVED" or i.finished or (i.progress and i.progress.state == "BLOCKED"):
        return ""                        # finished: its own folder; a question: the answer form
    if not i.progress:
        return ('<p class="muted small" id="chat">You can write to Claude about it here once it is planned, by the '
                "next run on it.</p>")
    change = i.item_dir / lab.CHANGE
    ctext = read_doc(change)[0] if change.exists() else ""
    action = f"/work/{quote(i.slug)}/chat"
    if running_phase(site, site.state(), i.slug) == "change":
        return ('<p class="muted small" id="chat">Claude is answering your change right now. You can write again '
                "once it has.</p>")
    offered = lab.options(lab.last_answer(i.item_dir)) if i.change == "asks" else []
    if i.change == "asks":
        note = ("Claude asks you first (its answer is above). Pick one of its options, or reply in your own words. "
                "Building waits for your answer.")
        picks = "".join(f'<button class="btn{" ok" if n == 1 else ""}" name="action" value="option-{n}">{esc(o)}</button>'
                        for n, o in enumerate(offered, 1))
        buttons = ('<button class="btn" name="action" value="send">Reply</button>'
                   '<button class="btn warn" name="action" value="drop">Drop my change</button>')
        top = (f'<div class="stack options">{picks}</div><p class="small muted">Or reply below.</p>' if picks else "")
    elif i.change == "review":
        note = ("Claude answers your change in the next run on it, before anything more is built. You can add to "
                "what you said meanwhile.")
        buttons = ('<button class="btn ok" name="action" value="send">Send</button>'
                   '<button class="btn warn" name="action" value="drop">Drop my change</button>')
        top = ""
    else:
        note = ("Ask for a change in your own words, in Turkish or English, with files if they help. Claude says "
                "what it understood, then changes the plan, the map and the guide book itself, or asks you first "
                "if the change would redo finished steps, cost a lot, or can be read more than one way.")
        buttons = '<button class="btn ok" name="action" value="send">Send</button>'
        top = ""
        if lab.can_undo(i.item_dir):
            last = (lab.change_history(i.item_dir)[:1] or [{}])[0]
            note += (" Undo reverses Claude's last change" + (f" ({esc(last['understood'])})"
                                                              if last.get("understood") else "")
                     + ", until the next step is built.")
            buttons += '<button class="btn warn" name="action" value="undo">Undo the last change</button>'
    return composer(site, action, ctext, text, top, note, buttons, i.change == "")


def chat_action(site: Site, item_dir: Path, form: dict, files: list) -> str:
    """A message from the conversation's box, one of Claude's options, "Drop my change" or Undo, under
    EDIT_LOCK. Returns the notice key, or raises EditError (or AttachError for files)."""
    action, state = form.get("action", "send"), lab.change_state(item_dir)
    text = form.get("text", "").replace("\r\n", "\n").strip()
    uploads = [(f, d) for field_, f, d in files if field_ == "files" and f]
    if not (item_dir / "PROGRESS.md").exists():
        raise EditError("You can write here once it is planned.")
    if running_phase(site, site.state(), item_dir.name) == "change":
        raise EditError("Claude is answering your change right now. Write again once it has; your message is kept.")
    change = item_dir / lab.CHANGE
    fresh = form.get("h") == text_hash(read_doc(change)[0] if change.exists() else "")
    if action != "send" and uploads:
        raise EditError("Files go with a message: press Send or Reply to send them.")
    if action.startswith("option-"):
        if state != "asks" or not fresh:
            raise EditError("Claude's answer changed after you opened this page. Read it again; your message is kept.")
        try:
            n = int(action[len("option-"):])
        except ValueError:
            raise EditError("Unknown action.") from None
        if not lab.choose_option(item_dir, n, today(), text):
            raise EditError("That option isn't offered any more. Read Claude's answer again.")
        return "change_chosen"
    if action == "drop":
        if state == "":
            raise EditError("There is no change of yours waiting.")
        lab.drop_change(item_dir)
        return "change_dropped"
    if action == "undo":
        if running_phase(site, site.state(), item_dir.name):
            raise EditError("A run is working on it right now. Undo once it has finished.")
        if not lab.can_undo(item_dir):
            raise EditError("There is nothing to undo now: a step was built since that change, or another change waits.")
        lab.undo_change(item_dir)
        return "change_undone"
    if action == "reverse":
        return reverse_call(item_dir, form.get("call", ""))
    if action != "send":
        raise EditError("Unknown action.")
    if not text:
        raise EditError("Write your message first" + (": say what the files are for." if uploads else "."))
    if len(text) > MAX_TEXT:
        raise EditError(f"That's longer than {MAX_TEXT} characters. Shorten it, or attach it as a file.")
    if state == "asks" and not fresh:
        raise EditError("Claude's answer changed after you opened this page. Read it again; your message is kept.")
    names = attachments.add_files(item_dir / ATTACH, uploads, text, today()) if uploads else []
    lab.wish(item_dir, text, names, today())
    return "chat_sent"


# ---------- when runs make their own calls or get stuck (SPEC.md 5.8, part 6) ----------

def call_line(c, base: str = "") -> str:
    """A call a step made, in words: what it chose, instead of what, and why."""
    if c.other:
        return (f"<b>{inline(c.chose, base)}</b> instead of {inline(c.other, base)}"
                + (f": {inline(c.why, base)}" if c.why else ""))
    return inline(c.text, base)


def can_reverse(i) -> bool:
    """Whether "Reverse this" can send a wish now: work in development that takes wishes, while Claude
    isn't asking you about another change."""
    return bool(i.item_dir and not i.is_project and i.status == "APPROVED" and not i.finished and i.progress
                and i.progress.state not in ("BLOCKED", "DONE") and i.change != "asks")


def call_item(site: Site, i, c, done: dict, with_step: bool = False) -> str:
    """A call with "Reverse this", or the day you asked to reverse it."""
    text = (f"Step {c.step:02d}: " if with_step else "") + call_line(c)
    if c.key in done:
        tail = f' <span class="muted small">You asked to reverse it on {day_label(conversation.day_of(done[c.key]))}.</span>'
    elif can_reverse(i):
        tail = (f' <form method="post" action="/work/{quote(i.slug)}/chat" style="display:inline">'
                f'{hidden(site, action="reverse", call=c.key)}<button class="btn sm">Reverse this</button></form>')
    else:
        tail = ""
    return f"<li>{text}{tail}</li>"


def part_calls(site: Site, i, m: maps.Map, part: str, made: list, done: dict) -> str:
    """On a part's card: the calls its steps made on their own. made: the work's calls, and done the
    ones reversed, read once for the whole map."""
    if i.is_project or not i.progress or not made:
        return ""
    mine = {s.n for s in maps.steps_of(m, part, i.progress.steps)}
    found = [c for c in made if c.step in mine]
    if not found:
        return ""
    return ('<h3>Calls made here</h3><ul class="calls">' + "".join(call_item(site, i, c, done, True) for c in found)
            + "</ul>")


def reverse_call(item_dir: Path, key: str) -> str:
    """ "Reverse this": the call becomes a wish for the change run. Under EDIT_LOCK; raises EditError."""
    progress = parse_progress(read_doc(item_dir / "PROGRESS.md")[0])
    if progress.state in ("BLOCKED", "DONE"):
        raise EditError("This work isn't taking changes now." if progress.state == "DONE" else
                        "A run asked you something first: answer it, then reverse the call.")
    if lab.change_state(item_dir) == "asks":
        raise EditError("Claude is asking you about another change first: answer it, then reverse this call.")
    c = next((c for c in calls.of_item(item_dir) if c.key == key), None)
    if c is None:
        raise EditError("That call isn't in the step reports any more.")
    if key in calls.reversed_calls(item_dir):
        raise EditError("You asked to reverse that call already.")
    lab.wish(item_dir, calls.wish_text(c), [], today())
    calls.mark_reversed(item_dir, key)
    return "call_reversed"


def investigate_card(i: Idea) -> str:
    """Beside a blocked item's question: work the problem out with Claude in VS Code, starting from
    the note the runner wrote (investigate.py)."""
    if not i.item_dir or not (i.item_dir / investigate.NOTE).exists():
        return ""
    return card("Investigate this with Claude",
                "<p class=\"small\">For a problem a run can't reach: a licence, setting up your PC, hardware, an "
                "account, or a tool that won't run in the sandbox. The runner wrote what the run knew into "
                "<code>INVESTIGATE.md</code>. Open the folder in VS Code, start a new Claude chat there, and paste:</p>"
                f'<textarea readonly rows="3" aria-label="What to paste">{esc(investigate.line(i.item_dir))}</textarea>'
                f'<div class="stack" style="margin-top:10px"><a class="btn" href="{esc(vscode_link(str(i.item_dir)))}">'
                "Open it in VS Code</a></div>"
                '<p class="small muted">When the chat has solved or decided it, it writes its answer next to the note, '
                "and the answer shows up in the box above for you to send.</p>")


def answer_form(site: Site, i: Idea, answer: str) -> str:
    text = read_doc(i.item_dir / "PROGRESS.md")[0]
    found = investigate.answer(i.item_dir)
    note = ""
    if found and not answer:
        answer = found[0]
        when = time.strftime("%b %d, %H:%M", time.localtime(found[1])).replace(" 0", " ")
        note = (f'<p class="small">Your chat in VS Code wrote this answer ({when}, in '
                "<code>INVESTIGATE-ANSWER.md</code>). Read it, change it if you like, and send it.</p>")
    return (f'{note}<form method="post" action="/work/{quote(i.slug)}">{hidden(site, h=text_hash(text))}'
            f'<label for="answer">Your answer</label><textarea id="answer" name="answer">{esc(answer)}</textarea>'
            '<div class="buttons"><button class="btn ok">Send answer and continue</button></div>'
            '<p class="muted small">Your answer goes into PROGRESS.md, and building continues.</p></form>')


def idea_edit_card(site: Site, i: Idea) -> str:
    """Change or remove an idea not written up yet (the user's request of 2026-12-14). Its attached
    files stay with it."""
    return card("Change this idea",
                f'<form method="post" action="/ideas/edit" class="do">{hidden(site, key=i.slug)}'
                f'<textarea name="idea" rows="3" aria-label="The idea">{esc(i.idea)}</textarea>'
                '<div class="buttons"><button class="btn ok" name="action" value="save">Save</button>'
                '<button class="btn warn" name="action" value="remove">Remove it</button></div></form>')


def status_card(site: Site, cfg: dict, st: dict, i: Idea, here: str) -> str:
    """The top of the rail: where it is and what you can do now."""
    now = time.time()
    working = busy(site, st)
    if not i.proposal:
        if i.queue == "failed":
            return card("Couldn't be written", "<p>Writing its proposal failed twice, so it's skipped until someone "
                                               "looks at the logs.</p>") + idea_edit_card(site, i)
        task = None if working else task_for(next_tasks(site, cfg, st), "propose", line=i.idea)
        if i.queue == "next" or task:
            return card("Next to be written", (run_button(site, task, here) if task else "")
                        + f"<p>{esc(next_chance(cfg, st['reading'], now))}</p>") + idea_edit_card(site, i)
        return card("Waiting to be written", "<p>Proposals are written one at a time, in the order on the Ideas "
                                             "page: your ideas first, then Gemini's.</p>") + idea_edit_card(site, i)
    status = i.status
    if status == "PROPOSED":
        waited = days_since(i.since, now)
        return card("Ready for you", f"<p>The proposal is waiting for your decision"
                    + (f" since {day_label(time.strftime('%Y-%m-%d', time.localtime(i.since)))}" if waited > 1 else "")
                    + '.</p><div class="stack"><a class="btn lamp" href="?tab=proposal#reply">Decide</a></div>')
    if status == "REVISE":
        task = None if working else task_for(next_tasks(site, cfg, st), "revise", proposal=i.proposal.name)
        return card("Being revised", "<p>An idle run rewrites it from your notes; then it comes back to you.</p>"
                    + (run_button(site, task, here) if task else f"<p>{esc(next_chance(cfg, st['reading'], now))}</p>"))
    if status == "REJECTED":
        return card("Rejected", '<p>Future proposals learn from your reason.</p><div class="stack">'
                                '<a class="btn" href="?tab=proposal">Change your decision</a></div>')
    if i.finished:
        return take_card(i)
    if i.form == "unchosen":
        return card("Ready for you", '<p>Claude says what it should become. Pick what you get; planning '
                                     'waits for you.</p><div class="stack"><a class="btn lamp" href="#form">'
                                     "Pick what you get</a></div>")
    if not i.item_dir or not i.progress:
        text = ("Approved. First Claude says what it should become (a page, a Windows program, an Android app) "
                "and you pick; then the plan, then a guide book for you to agree to." if i.form in ("missing", "")
                and not (i.meta and i.meta.get("kind") == "repo") else
                "Approved. Planning comes first: the steps, then a guide book for you to agree to.")
        if i.slug not in keep_going(site):
            text += " " + next_chance(cfg, st["reading"], now)
        return card("Approved", f"<p>{esc(text)}</p>")
    if i.progress.state == "BLOCKED":
        return card("A question for you", '<p>Building waits for your answer.</p><div class="stack">'
                                          '<a class="btn lamp" href="?tab=conversation#reply">Answer it</a></div>')
    if i.change == "asks":
        return card("Ready for you", '<p>Claude asks you first about your change. Building waits for your '
                                     'answer.</p><div class="stack"><a class="btn lamp" href="?tab=conversation#chat">'
                                     "Answer it</a></div>")
    if i.change == "review":
        task = None if working else task_for(next_tasks(site, cfg, st), "execute", slug=i.slug, phase="change")
        tries = (st["attempts"].get(f"execute:{i.slug}:change:{lab.change_key(i.item_dir)}", 0)
                 >= cfg["runs"]["max_attempts"])
        return card("Your change", ("<p>Claude couldn't answer it in two tries. Write to it again on the "
                                    "Conversation tab (more detail helps), or drop the change.</p>" if tries and not task else
                                    "<p>Claude answers it in the next run on it, before anything more is built.</p>")
                    + (run_button(site, task, here) if task else ""))
    if i.guide == "unapproved":
        return card("Ready for you", "<p>Read the guide book. Nothing more is built until "
                                     'you approve it.</p><div class="stack"><a class="btn lamp" href="?tab=guide">'
                                     "Read the guide book</a></div>")
    if i.design in ("try", "pick", "unapproved"):
        text, button = {"try": ("Every function is built. Try the app: does it have everything you want?", "Try it"),
                        "pick": ("Three looks for it are ready. Pick the one you like.", "See the three looks"),
                        "unapproved": ("The design is written from your pick. Approve it or ask for changes.",
                                       "See the design")}[i.design]
        return card("Ready for you", f"<p>{text} The look is built after that.</p>"
                                     f'<div class="stack"><a class="btn lamp" href="?tab=guide#look">{button}</a></div>')
    if i.design in ("looks", "design"):
        return card("The look", f"<p>{DESIGN_STATES[i.design]}</p>")
    return card("Building", f"<p>{i.done} of {i.total} steps done.</p>" + meter(100 * i.done / i.total if i.total else 0))


def cost_card(st: dict, i: Idea) -> str:
    spent, n = costs.item_cost(st["runs"], i.slug)
    if not n:
        return ""
    return card("Cost so far", f'<div class="cost">{costs.dollars(spent)}</div><p>At API prices, over {n} '
                               f'run{"s" if n > 1 else ""}: writing, planning and building. <a href="/activity#cost">'
                               "All costs</a></p>")


def files_card(i: Idea) -> str:
    if not i.item_dir:
        if not i.proposal:
            return ""
        return card("Files", f'<ul><li><a href="/file/ideas/proposals/{quote(i.proposal.name)}">The proposal</a></li></ul>')
    base = f"lab/{i.slug}"
    links = [f'<li><a href="/file/{quote(base)}/PROPOSAL.md">The approved proposal</a> (frozen copy)</li>']
    if (i.item_dir / "PLAN.md").exists():
        links.append(f'<li><a href="/file/{quote(base)}/PLAN.md">The outline</a> (what each step builds)</li>')
    for f, label in ((council.REVIEW, "Gemini's review of the plan"), (council.SYNTHESIS, "What changed after it")):
        if (i.item_dir / f).exists():
            links.append(f'<li><a href="/file/{quote(base)}/{f}">{label}</a></li>')
    for sub, label in (("steps", "Step briefs and reports"), ("patches", "Patches for your project"),
                       ("app", "The app's files"), ("repo", "The project copy's files"),
                       ("alt-1", "Alternative attempt 1"), ("alt-2", "Alternative attempt 2")):
        if (i.item_dir / sub).exists():
            links.append(f'<li><a href="/file/{quote(base)}/{sub}">{label}</a></li>')
    return card("Files", f'<ul>{"".join(links)}</ul><p class="muted small">The whole folder: '
                         f'<a href="/file/{quote(base)}">lab\\{esc(i.slug)}</a></p>')


def attach_of(site: Site, i: Idea) -> tuple[AttachPlace | None, list[dict]]:
    """Where its attachments are, and what's there."""
    if not i.proposal:
        place = attach_place(site, "idea", i.slug)
    elif i.item_dir:
        place = attach_place(site, "work", i.slug)
    else:
        place = attach_place(site, "proposal", i.proposal.name)
    return place, (attachments.load(place.folder) if place else [])


# ---------- an idea's rules (rules.py; SPEC.md section 6) ----------

RULE_HELP = {
    "commands": "Whether its build steps may run commands (tests, installs, the app itself) inside Ubuntu's "
                "sandbox, or only write code.",
    "internet": "What commands may reach. Package downloads only lets them install Python and npm packages.",
    "sites": "Sites commands may reach on top of that, such as a data source or a license server.",
    "tools": "Programs installed in Ubuntu that its runs may use. A tool brings the sites it needs.",
    "never_read": "Files in its folder no run reads, with the file tools or with commands.",
    "privacy": "Strict means no open internet and no Gemini review of the plan.",
}


def idea_rules(site: Site, i: Idea) -> rules.Effective:
    """The rules its runs get now (or would get, before its folder is set up)."""
    projects = load_projects(site.projects_file)
    if i.item_dir:
        return idle_runner.item_rules(i.item_dir, i.meta, projects)
    p = projects.get(i.project) if i.project else None
    return rules.effective(p, {}, lab.project_deny_rules(p) if p else [])


def rules_hash(item_dir: Path | None) -> str:
    f = item_dir / rules.RULES_FILE if item_dir else None
    return text_hash(f.read_text(encoding="utf-8") if f and f.is_file() else "")


def rule_source(eff: rules.Effective, kind: str, project: str) -> str:
    s = eff.source[kind]
    if s == "idea":
        when = eff.changed.get(kind)
        return "changed by you" + (f", {day_label(local(when, '%Y-%m-%d'))}" if when else "")
    if s == "project":
        return f"from {project}'s settings" if project else "from the project's settings"
    if s == "privacy":
        return "set by its strict privacy"
    return "the default"


def rule_value_text(kind: str, value) -> str:
    """A value as the history shows it."""
    if value is None:
        return "the project's setting or the default"
    if isinstance(value, bool):
        return "on" if value else "off"
    if kind == "internet":
        return {"open": "open", "packages": "package downloads only", "none": "none"}.get(value, str(value))
    if kind == "tools":
        value = [rules.TOOLS.get(t, {}).get("label", t) for t in value]
    if isinstance(value, list):
        return ", ".join(map(str, value)) or "none"
    return str(value)


def radios(kind: str, choices: list, current: str, off: set = frozenset()) -> str:
    return "".join(f'<label class="check"><input type="radio" name="value" value="{esc(v)}"'
                   + (" checked" if v == current else "") + (" disabled" if v in off else "")
                   + f"> {esc(label)}</label>" for v, label in choices)


def rule_input(kind: str, eff: rules.Effective, draft) -> str:
    """The form fields that change one rule (draft: what you sent, if it was refused)."""
    v = eff.values[kind] if draft is None else draft
    if kind == "commands":
        return radios(kind, [("on", "On"), ("off", "Off")], "on" if v in (True, "on") else "off")
    if kind == "internet":
        return (radios(kind, [("open", "Open: any site"), ("packages", "Package downloads only (PyPI and npm)"),
                              ("none", "None")], v, {"open"} if eff.strict else set())
                + ('<p class="muted small">Open isn\'t possible: its privacy is strict.</p>' if eff.strict else ""))
    if kind in ("sites", "never_read"):
        text = v if isinstance(v, str) else "\n".join(v)
        hint = ("One per line, like pypi.org, or *.mathworks.com for a site and its subdomains."
                if kind == "sites" else "One per line, inside its folder: *.csv for every .csv file, data/ for a "
                                        "whole folder, notes/plan.txt for one file.")
        return (f'<label for="r-{kind}" class="small">{hint}</label>'
                f'<textarea id="r-{kind}" name="value" rows="4">{esc(text)}</textarea>')
    if kind == "tools":
        chosen = v if isinstance(v, list) else []
        return "".join(f'<label class="check"><input type="checkbox" name="tool_{esc(t)}" value="1"'
                       + (" checked" if t in chosen else "") + f"> {esc(d['label'])}: {esc(d['about'])}</label>"
                       for t, d in rules.TOOLS.items()) or '<p class="muted small">No extra tools are installed in Ubuntu now.</p>'
    if kind == "privacy":
        return radios(kind, [("normal", "Normal"), ("strict", "Strict")], v)
    return ""


def rule_value(kind: str, form: dict):
    """What a rule's form sent, in the shape rules.validate takes."""
    if kind == "tools":
        return [t for t in rules.TOOLS if form.get(f"tool_{t}") == "1"]
    return form.get("value", "").replace("\r\n", "\n")


def rules_tab(site: Site, cfg: dict, i: Idea, runs: list, draft: dict) -> str:
    """The Rules tab: what its runs may do, where each rule comes from, and a change form for each."""
    eff = idea_rules(site, i)
    editable = bool(i.item_dir) and i.status == "APPROVED" and not i.finished
    project = i.meta.get("project") if i.meta.get("kind") == "repo" else i.project
    if editable:
        intro = ("What the runs on this idea may do. A change applies from the next run; a run that's working "
                 "now keeps the rules it started with.")
    elif i.finished:
        intro = "It's finished, so no runs use these any more."
    elif i.status == "APPROVED":
        intro = ("These are the rules its runs will get. You can change them once the first run on it has set up "
                 "its folder.")
    else:
        intro = ("These are the rules its runs would get. You can change them once it's approved and the first "
                 "run on it has set up its folder.")
    out = [f"<p>{intro}</p>"]
    suggested, answered = rule_suggestion(site, i)
    if suggested and suggested.ready() and not answered:
        out.append('<div class="banner info">Claude suggests a rule change in the conversation. '
                   '<a href="?tab=conversation#rule-change">See it</a></div>')
    out += [f'<div class="banner info">{esc(n)}</div>' for n in eff.notes]
    last = next((r for r in reversed(runs) if r.get("rules")), None)
    if last:
        out.append(f'<p class="small">The last run on it ({local(last.get("started"), "%d %b %H:%M")}): '
                   f"{esc(rules.summary_text(last['rules']))}.</p>")
    h = rules_hash(i.item_dir)
    projects = load_projects(site.projects_file)
    from_project = rules.project_layer(projects.get(project) if project else None)
    for kind in rules.KINDS:
        body = [f'<h3 id="rule-{kind}">{rules.LABELS[kind]}</h3>',
                f'<p>{esc(rules.describe(kind, eff))} <span class="muted small">({esc(rule_source(eff, kind, project))})</span></p>']
        if kind == "commands" and not cfg.get("ubuntu", {}).get("build_steps"):
            body.append('<p class="muted small">Not in use yet: no run gets commands until building inside '
                        "Ubuntu is switched on.</p>")
        if kind == "never_read" and eff.project_deny:
            body.append(f"<details><summary>The project's own deny rules ({len(eff.project_deny)})</summary><ul>"
                        + "".join(f"<li><code>{esc(r)}</code></li>" for r in eff.project_deny)
                        + "</ul><p class=\"muted small\">From the project's .claude\\settings.json and "
                          "projects.toml. An idea can add to them, never remove them.</p></details>")
        locked = kind == "privacy" and eff.project_privacy == "strict"
        if editable and not locked:
            reset = ""
            if eff.source[kind] == "idea":
                back = "the project's setting" if kind in from_project else "the default"
                reset = f'<button class="btn" name="action" value="reset">Back to {back}</button>'
            body.append(f'<details{" open" if kind in draft else ""}><summary>Change</summary>'
                        f'<p class="muted small">{esc(RULE_HELP[kind])}</p>'
                        f'<form method="post" action="/work/{quote(i.slug)}/rules">{hidden(site, rule=kind, h=h)}'
                        f"{rule_input(kind, eff, draft.get(kind))}"
                        f'<div class="buttons"><button class="btn ok" name="action" value="change">Save</button>'
                        f"{reset}</div></form></details>")
        elif locked:
            body.append('<p class="muted small">Its project is strict, so this idea stays strict.</p>')
        out.append("".join(body))
    history = (rules.load(i.item_dir).get("history") or []) if i.item_dir else []
    cards = [card("Rules for its runs", "".join(out))]
    if i.item_dir and i.status == "APPROVED" and not i.finished:
        cards.append(idea_players_card(site, i, eff))
    cards.append(card("Limits that always hold", "<ul>" + "".join(f"<li>{esc(t)}</li>" for t in rules.FIXED)
                      + "</ul><p class=\"muted small\">No rule above can loosen these.</p>"))
    if history:
        rows = "".join(f"<li>{local(e.get('at'), '%d %b %H:%M')}: {esc(rules.LABELS.get(e.get('rule'), e.get('rule')))} "
                       f"from {esc(rule_value_text(e.get('rule'), e.get('from')))} to "
                       f"{esc(rule_value_text(e.get('rule'), e.get('to')))}</li>"
                       for e in reversed(history[-20:]) if isinstance(e, dict))
        cards.append(card("Changes", f"<ul>{rows}</ul>"))
    return "".join(cards)


def idea_players_card(site: Site, i: Idea, eff: rules.Effective) -> str:
    """Per-idea override of who does each job (lab\\<slug>\\players.json, NEXT-PLAN 6.5)."""
    cfg, s = site.config(), settings(site)
    own = players.idea_choices(i.item_dir)
    proj = load_projects(site.projects_file).get(i.meta.get("project")) if i.meta.get("kind") == "repo" else None
    blocked = not players.gemini_allowed(eff.values["privacy"], proj)
    note = ('<p class="muted small">Strict privacy keeps this idea on Claude (unless '
            '<code>allow_gemini = true</code> is set for its project in <code>projects.toml</code>).</p>'
            if blocked else
            '<p class="muted small">Leave on Settings to follow your defaults, or pick Claude / Gemini '
            'for this idea alone.</p>')
    rows = []
    for job, (label, _, _) in players.JOBS.items():
        base, _ = players.choice(job, cfg, s)
        cur = own.get(job, "")
        opts = f'<option value=""{" selected" if not cur else ""}>Settings ({esc(players.CHOICES[base])})</option>'
        opts += "".join(f'<option value="{esc(k)}"{" selected" if k == cur else ""}>{esc(v)}</option>'
                        for k, v in players.CHOICES.items())
        rows.append(f'<tr><td>{esc(label)}</td><td><select name="job_{esc(job)}"'
                    f'{" disabled" if blocked else ""}>{opts}</select></td></tr>')
    btn = '' if blocked else '<div class="buttons"><button class="btn ok">Save players</button></div>'
    return card("Who does each job",
                note + f'<form method="post" action="/work/{quote(i.slug)}/players">{hidden(site)}'
                f'<div class="table"><table><thead><tr><th>Job</th><th>Player</th></tr></thead>'
                f'<tbody>{"".join(rows)}</tbody></table></div>{btn}</form>')


def rules_action(site: Site, slug: str, item_dir: Path, form: dict) -> str:
    """A change on the Rules tab, under EDIT_LOCK. Returns the notice key, or raises EditError or
    rules.RuleError with the reason."""
    kind, action = form.get("rule", ""), form.get("action", "change")
    if kind not in rules.KINDS:
        raise EditError("Unknown rule.")
    if form.get("h") != rules_hash(item_dir):
        raise EditError("Its rules changed after you opened this page. Check them below and change them again.")
    st = site.state()
    i = find_idea(site, st, slug)
    if i is None or i.status != "APPROVED" or i.finished:
        raise EditError("Only the rules of approved work that isn't finished can change.")
    eff = idea_rules(site, i)
    if action == "reset":
        changed = rules.reset(item_dir, kind)
    elif action == "change":
        changed = rules.change(item_dir, kind, rule_value(kind, form), eff)
    else:
        raise EditError("Unknown action.")
    if changed and idea_rules(site, find_idea(site, site.state(), slug)).strict:
        council.set_wanted(site.lab, slug, False)        # strict: the plan is never sent to Gemini
    return ("rules_reset" if action == "reset" else "rules_saved") if changed else "rules_same"


# ---------- a rule change Claude suggests in the conversation (SPEC.md section 6) ----------

def rule_project(i: Idea) -> str:
    """The registered project an idea works on, whose settings "Apply to all work on it" changes."""
    return i.meta.get("project", "") if i.meta.get("kind") == "repo" else ""


def rule_suggestion(site: Site, i: Idea) -> tuple[rules.Suggestion | None, dict]:
    """The rule change in Claude's answer to your change, checked against the idea's rules now, and
    what you answered to it ({} if nothing yet). While Claude asks you, its answer's; after a change it
    answered, the last one's, until you answer it."""
    if not i.item_dir or i.status != "APPROVED" or i.finished or i.change == "review":
        return None, {}
    if i.change == "asks":
        answer = lab.last_answer(i.item_dir)
    else:
        last = lab.change_history(i.item_dir)[:1]
        f = i.item_dir / lab.MAP_DIR / "changes" / f"{last[0]['name']}.md" if last else None
        answer = lab.last_answer(i.item_dir, read_doc(f)[0]) if f is not None and f.exists() else ""
    s = rules.parse_suggestion(answer)
    if s is None:
        return None, {}
    rules.check(s, idea_rules(site, i))
    done = lab.guide_record(i.item_dir).get("rule_change") or {}
    done = done if isinstance(done, dict) and done.get("key") == s.key else {}
    return (None, {}) if done and i.change != "asks" else (s, done)


def rule_line_text(line: rules.Line) -> str:
    return (f"{rules.LABELS[line.kind]} from {rule_value_text(line.kind, line.before)} to "
            f"{rule_value_text(line.kind, line.after)}")


RULE_ANSWERS = {"apply": "You applied it to this idea", "project": "You applied it to all work on {project}",
                "no": "You said no: its rules stay as they are"}


def rule_change_card(site: Site, i: Idea) -> str:
    """Claude's suggested rule change as a card: what Apply would do, in the runner's words and
    checked against the idea's rules, what it gives the runs, and the buttons. Only a click applies it."""
    s, done = rule_suggestion(site, i)
    if s is None:
        return ""
    project = rule_project(i)
    if done:
        said = RULE_ANSWERS.get(done.get("decision"), "You answered it").format(project=project)
        lines = "".join(f"<li>{esc(t)}</li>" for t in done.get("lines") or [])
        body = (f'<p>{esc(said)} ({local(done.get("at"), "%d %b %H:%M")}).</p>'
                + (f"<ul>{lines}</ul>" if lines and done.get("decision") != "no" else ""))
        return f'<div id="rule-change">{card("Rule change", body, "reply")}</div>'
    ready = s.ready()
    rows = []
    for line in s.lines:
        if line.error:
            rows.append(f'<li class="muted">Can\'t change from here: <code>{esc(line.text)}</code>. '
                        f"{esc(line.error)}</li>")
        elif line.same:
            rows.append(f"<li>{esc(rules.LABELS[line.kind])}: already "
                        f"{esc(rule_value_text(line.kind, line.after))}, so nothing changes.</li>")
        else:
            rows.append(f"<li><b>{esc(rule_line_text(line))}</b>"
                        + (f'<br><span class="small">{esc(line.risk)}</span>' if line.risk else "") + "</li>")
    out = ["<p>Claude suggests changing this idea's rules. Only your click changes them. This is what Apply "
           "does, checked against its rules now:</p>", f"<ul>{''.join(rows)}</ul>"]
    if any(x.risk for x in ready):
        out.append('<div class="banner warn">This gives its runs more than they have now (the lines above say '
                   "what).</div>")
    if s.why:
        out.append(f'<p class="small">Claude\'s reason: {esc(s.why)}</p>')
    if s.risk:
        out.append(f'<p class="small">Claude on the risk: {esc(s.risk)}</p>')
    if ready:
        buttons = ['<button class="btn ok" name="action" value="apply">Apply to this idea</button>']
        if project and all(x.kind in rules.PROJECT_KINDS for x in ready):
            buttons.append(f'<button class="btn" name="action" value="project">Apply to all work on '
                           f"{esc(project)}</button>")
        buttons.append('<button class="btn warn" name="action" value="no">No</button>')
        out.append(f'<form method="post" action="/work/{quote(i.slug)}/rule-change">'
                   f'{hidden(site, k=s.key, r=rules_hash(i.item_dir))}<div class="buttons">{"".join(buttons)}</div>'
                   "</form>")
        if project and len(buttons) == 3:
            out.append(f'<p class="muted small">All work on {esc(project)}: written to its settings in projects.toml, '
                       "so every idea on it gets the change, now and later.</p>")
    else:
        out.append('<p class="muted small">Nothing in it can be applied from here. Reply to Claude if you still '
                   "want it.</p>")
    return f'<div id="rule-change">{card("Rule change", "".join(out), "reply")}</div>'


def rule_change_action(site: Site, slug: str, item_dir: Path, form: dict) -> str:
    """Your answer to the suggested rule change, under EDIT_LOCK. Returns the notice key, or raises
    EditError or rules.RuleError with the reason."""
    action = form.get("action", "")
    if action not in RULE_ANSWERS:
        raise EditError("Unknown action.")
    i = find_idea(site, site.state(), slug)
    if i is None or i.status != "APPROVED" or i.finished:
        raise EditError("Only the rules of approved work that isn't finished can change.")
    s, done = rule_suggestion(site, i)
    if s is None or s.key != form.get("k"):
        raise EditError("That rule change isn't waiting for you any more. Read the conversation again.")
    if done:
        raise EditError("You already answered that rule change.")
    if form.get("r") != rules_hash(item_dir):
        raise EditError("Its rules changed after you opened this page. Check the card again.")
    ready = s.ready()
    if action != "no" and not ready:
        raise EditError("Nothing in that rule change can be applied from here.")
    project = rule_project(i)
    eff = idea_rules(site, i)
    texts = [rule_line_text(x) for x in ready]
    if action == "apply":
        p = load_projects(site.projects_file).get(project) if project else None
        rules.apply(item_dir, s, p, eff.project_deny)
        said = "Applied to this idea: " + "; ".join(texts) + "."
    elif action == "project":
        if not project or project not in load_projects(site.projects_file):
            raise EditError("This idea doesn't work on one of your registered projects.")
        rules.apply_to_project(site.projects_file, project, s, item_dir, eff.project_deny)
        said = f"Applied to all work on {project}: " + "; ".join(texts) + "."
    else:
        said = "No: keep the rules as they are."
    if action != "no" and idea_rules(site, find_idea(site, site.state(), slug)).strict:
        council.set_wanted(site.lab, slug, False)        # strict: the plan is never sent to Gemini
    g = lab.guide_record(item_dir)
    g["rule_change"] = {"key": s.key, "decision": action, "at": time.time(), "lines": texts}
    lab.save_guide_record(item_dir, g)
    change = item_dir / lab.CHANGE                       # so Claude reads your answer in the next round
    if change.exists():
        ctext, newline = read_doc(change)
        write_doc(change, ctext.rstrip("\n") + f"\n\n## Your answer to the rule change ({today()})\n\n{said}\n",
                  newline)
    return {"apply": "rule_change_applied", "project": "rule_change_project", "no": "rule_change_declined"}[action]


def page_idea(site: Site, slug: str, tab: str = "", error: str = "", note: str = "", priority: str = "",
              answer: str = "", reply: str = "", status: int = 200, chat: str = "",
              draft: dict | None = None, at: str = "", part: str = "", mode: str = "",
              map_text: str | None = None) -> View | None:
    st, cfg = site.state(), site.config()
    i = find_idea(site, st, slug)
    if i is None:
        return None
    here = i.href
    path = site.proposals / i.proposal.name if i.proposal else None
    ptext = read_doc(path)[0] if path and path.exists() else ""
    # Being built on a registered project: this is that project's page while it lasts (PRODUCT.md 11.2).
    home = i.meta.get("project") or "" if i.meta.get("kind") == "repo" and not i.finished else ""
    pref = project_ref(site, home) if home else None
    if pref is not None and (active_build(site, st, home) or i).slug != i.slug:
        pref = None
    tabs = TABS if pref is None else TABS[:2] + (("requests", "Requests"), ("audits", "Audits")) + TABS[2:]
    # A proposal's page opens on the proposal: its rough map, what it is, "Before you decide" (part 4).
    tab = tab if tab in dict(tabs) else "proposal" if ptext and i.status in ("PROPOSED", "REVISE") else "conversation"
    base = f"lab/{i.slug}" if i.item_dir else "ideas/proposals"
    place, attached = attach_of(site, i)
    written = next((float(e.get("at") or 0) for e in st["inbox_map"].values()
                    if isinstance(e, dict) and i.proposal and e.get("proposal") == i.proposal.name), None)
    runs = [r for r in st["runs"] if costs.item_of(r) == i.slug]
    msgs = conversation.build(idea=i.idea, proposal=path, written=written,
                              decided=st["seen"].get(i.proposal.name) if i.proposal else None, runs=runs,
                              item_dir=i.item_dir, attached=attached, home=i.meta.get("home", ""))
    working = busy(site, st)
    stage_tab = ("/projects", "Projects") if i.finished else ("/work", "In development") if i.status == "APPROVED" \
        else ("/ideas", "Ideas")
    tags = [origin_label(i), "New app" if not i.project else "", *i.tech, i.state()[:1].upper() + i.state()[1:]]
    acts = []
    if i.finished and i.meta.get("home"):
        acts.append(f'<a class="btn white" href="{esc(vscode_link(i.meta["home"]))}">Open in VS Code</a>')
    if i.finished and (i.item_dir / "REPORT.md").exists():
        acts.append('<a class="btn ghost" href="?tab=progress">Read the report</a>')
    hero = (f'<div class="hero">{drawings.svg(i.motif, "art m")}<div class="crumb"><a href="{stage_tab[0]}">'
            f'{stage_tab[1]}</a></div><h1>{esc(i.name)}</h1>'
            + (f"<p>{esc(i.line)}</p>" if i.line else f"<p>{esc(clip(i.idea, 260))}</p>" if i.idea != i.name else "")
            + '<div class="tags">' + "".join(
                (f'<a href="/project/{quote(i.project)}" title="Open the page of {esc(i.project)}: its audits, map and '
                 f'requests">{esc(t)} →</a>') if t == origin_label(i) and i.project and site.project(i.project)
                else f"<span>{esc(t)}</span>" for t in tags if t) + "</div>"
            + (f'<div class="acts">{"".join(acts)}</div>' if acts else "") + "</div>")
    counts = {"progress": f"{i.done}/{i.total}" if i.total else "", "files": str(len(attached)) if attached else ""}
    if pref is not None:
        project = site.project(home)
        settle(site, pref, project)
        reqs, results = projectwork.load(pref.item_dir), projectwork.load_results(pref.item_dir)
        ready = [b for b in results if b.get("state") == "ready"]
        waiting = [r for r in reqs if r.get("state") in projectwork.OPEN]
        setup = setup_of(site, home)
        setup_waits = setup is not None and setup.status == "PROPOSED"
        counts |= {"requests": str(len(ready) + len(waiting)) if ready or waiting else "",
                   "audits": "1" if setup_waits else ""}
        hero = project_hero(site, home, project, pref, building=i)       # it opens the coloured wrapper
    nav = "".join(f'<a href="?tab={k}"' + (' class="on" aria-current="page"' if k == tab else "") + f">{label}"
                  + (f"<small>{counts[k]}</small>" if counts.get(k) else "") + "</a>" for k, label in tabs)
    out = [hero, phases(i, msgs), error_box(error)] if pref is not None else \
        [f'<div style="{i.style}">', hero, phases(i, msgs), error_box(error)]
    if working:
        out.append('<div class="banner info">A run is working right now; the side panel shows what it is doing '
                   '(<a href="/activity">details</a>). This page refreshes by itself.</div>')
    wide, rest = map_tab(site, i, at, part, mode, map_text) if tab == "map" else ("", "")
    out.append(f'<nav class="seg2" aria-label="This idea">{nav}</nav>{wide}<div class="cols"><div>')
    if i.form == "unchosen" and tab != "map":      # your pick of what you get comes before anything else
        out.append(form_card(site, i))
    if tab == "conversation":
        reversed_ = calls.reversed_calls(i.item_dir) if i.item_dir else {}
        before = ""                              # the project's page: what came before this idea
        if pref is not None:
            before = "".join(build_bubbles(site, st, b) for b in project_ideas(site, st, home, pref.folder))
            before += "".join(bubble(m, "") for m in conversation.project(pref.item_dir, reqs, results)) \
                if pref.item_dir.is_dir() else ""
        out.append('<div class="chat">' + before + "".join(bubble(m, base, lambda c: call_item(site, i, c, reversed_))
                                                           for m in msgs) + "</div>")
        if i.status == "PROPOSED" or (i.proposal and (error or note) and not answer and not reply):
            out.append(f'<section class="card reply" id="reply"><h2>Your decision</h2>'
                       f"{decision_form(site, i, ptext, note, priority)}</section>")
        elif i.progress and i.progress.state == "BLOCKED":
            out.append(f'<section class="card reply" id="reply"><h2>Your answer</h2>{answer_form(site, i, answer)}</section>')
            out.append(investigate_card(i))
        else:
            out.append(rule_change_card(site, i))
            out.append(chat_card(site, i, chat or reply))
    elif tab == "map":
        out.append(rest)
    elif tab == "requests":
        out.append(requests_tab(site, st, pref, project, reqs, results))
    elif tab == "audits":
        out.append(project_audits_tab(site, pref, project, note, priority))
    elif tab == "proposal":
        out.append(proposal_tab(site, i, ptext, note, priority, opened=bool(error or note)))
    elif tab == "guide":
        if i.guide == "missing" and running_phase(site, st, i.slug) == "guide":
            out.append(card("", f"<p>{GUIDE_WRITING}</p>"))
        else:
            out.append(manual_view(site, "idea", i.slug) + guide_card(site, i.item_dir, i.slug) + design_card(site, i)
                       if i.item_dir and (i.item_dir / "PLAN.md").exists()
                       else card("", f'<p class="muted">{GUIDE_STATES["missing"]}</p>'))
    elif tab == "progress":
        report = i.item_dir / "REPORT.md" if i.item_dir else None
        if report and report.exists():
            out.append(card("Final report", f'<div class="md">{md(read_doc(report)[0], base)}</div>'))
        if i.item_dir:
            for fname, heading in ((lab.FINAL_CHECK, "Gemini's final check"),
                                   (lab.FINAL_FIX, "Claude's fixes from the final check")):
                fpath = i.item_dir / fname
                if fpath.is_file():
                    out.append(card(heading, f'<div class="md">{md(read_doc(fpath)[0], base)}</div>'))
        progress = i.item_dir / "PROGRESS.md" if i.item_dir else None
        out.append(commands_card(runs))
        if progress and progress.exists():
            out.append(card("Progress", f'<div class="md">{md(split_head(read_doc(progress)[0])[2], base)}</div>'))
        elif not (report and report.exists()):
            out.append(card("", '<p class="muted">Not planned yet. Once you approve the proposal, the first run on it '
                                "writes the step plan.</p>"))
    elif tab == "files":
        out.append(attachments_summary(site, place) or "")
        out.append(files_card(i) or card("", '<p class="muted">No files yet.</p>'))
    else:
        out.append(rules_tab(site, cfg, i, runs, draft or {}))
    out.append('</div><div class="rail">')
    out.append(status_card(site, cfg, st, i, here))
    if pref is not None:
        out.append(project_status_card(site, pref, project_phase(site, st, home), reqs, ready, setup_waits))
    out.append(register_card(site, i))
    if i.status == "APPROVED" and not i.finished and i.proposal.kind != "audit setup":
        controls = build_controls(site, st, i.proposal.name, here)
        if controls:
            out.append(card("Build", controls))
        out.append(council_card(site, st, i.proposal.name, here))
    if i.form != "unchosen":
        out.append(form_card(site, i))
    if pref is not None:                               # the project's page while it's being built
        out.append(manual_card(site, "project", home, here))
    elif i.item_dir is not None:
        out.append(manual_card(site, "idea", i.slug, here))
    out.append(cost_card(st, i))
    if pref is not None:
        out.append(project_cost_card(site, st, home, site.project(home) or {}, pref,
                                     project_ideas(site, st, home, pref.folder) + [i]))
    out.append(quilt(i))
    if place and tab != "files" and (attached or not place.closed):
        out.append(card("", f'<p class="small" style="margin:0">📎 <a href="?tab=files">'
                            + (f"{len(attached)} attached" if attached else "Attach files") + "</a></p>"))
    out.append("</div></div></div>")
    # Never reload a page while it may hold something you're typing.
    typing = (i.status == "PROPOSED" or i.change == "asks" or i.form == "unchosen" or i.design in ("try", "pick", "design", "unapproved")
              or tab == "map"
              or (tab == "conversation" and i.status == "APPROVED" and not i.finished)
              or bool(i.progress and i.progress.state == "BLOCKED")
              or (tab == "proposal" and bool(i.proposal)) or tab in ("rules", "audits"))
    refresh = 0 if typing else 20 if working else 60 if i.slug in keep_going(site) else 0
    active = "projects" if i.finished else "work" if i.status == "APPROVED" else "ideas"
    return View(home if pref is not None else i.name, "".join(out), active, status, refresh=refresh)


GUIDE_WRITING = ("The guide book is being written right now, by the run that's working on it (see Now in the side "
                 "panel). It shows here when that run has finished, usually within 15 minutes.")
GUIDE_STATES = {
    "missing": "The guide book is written by the next run on this item, before anything more is built. It "
               "describes the finished product from your side: what you'll have, where it runs, how you use it. "
               "How it looks comes last, once every function is built and you've tried it.",
    "unapproved": "Read the guide book below: first what would surprise you, then the whole product, then each "
                  "part. <b>Nothing more is built until you approve it.</b> If something isn't what you want, say "
                  "so on the Conversation tab or change the map: Claude says what it understood, then changes the "
                  "plan and this guide book, or asks you first. How it looks comes last: once every function is "
                  "built and you've tried it, you pick one of three looks.",
    "ok": "Approved: this is what gets built. To change something, write to Claude on the Conversation tab or "
          "change the map. Claude says what it understood, then changes the plan and this guide book, or asks "
          "you first.",
}


def form_card(site: Site, i) -> str:
    """What you get (NEXT-PLAN 4b): before the plan, Claude's opinion (FORM.md) and your pick, its
    choice ticked; after, one line saying what was picked. "" for an idea about a project."""
    if not i.item_dir or i.form == "":
        chosen = lab.form_choice(i.item_dir) if i.item_dir and i.meta.get("kind") == "app" else []
        return (card("What you get", f"<p>{esc(lab.forms_text(chosen))}.</p><p class=\"small\">To change it, "
                     "ask in the Conversation tab's message box.</p>") if chosen and i.progress else "")
    if i.form == "missing":
        return card("What you get", "<p>Before the plan, Claude says what this should become: a page on this PC, "
                                    "a Windows program or an Android app for your phone, and why. You pick.</p>")
    if i.form == "ok":
        return card("What you get", f"<p>{esc(lab.forms_text(lab.form_choice(i.item_dir)))}. The plan is "
                                    "written for it next.</p>")
    text = read_doc(i.item_dir / lab.FORM)[0]
    pick = lab.form_pick(text)
    boxes = "".join(f'<label class="check"><input type="checkbox" name="form_{f}" value="1"'
                    f'{" checked" if f in pick else ""}> {esc(label)}'
                    f'{" <span class=\"small\">(Claude\'s pick)</span>" if f in pick else ""}</label>'
                    for f, label in lab.FORMS.items())
    body = re.sub(r"^\s*\**\s*Pick\s*\**\s*:.*$", "", text, count=1, flags=re.IGNORECASE | re.MULTILINE)
    return card("What you get", f'<div id="form" class="doc">{md(body)}</div>'
                f'<form method="post" action="{i.post}/form">{hidden(site, h=text_hash(text))}'
                f'<div class="stack">{boxes}</div><div class="buttons"><button class="btn ok" name="action" '
                'value="choose">Build it as this</button><a class="btn" href="?tab=conversation#chat">Talk it over '
                "first</a></div></form>")


def form_action(item_dir: Path, form: dict) -> str:
    """Your pick of what you get, under EDIT_LOCK. Returns the notice key, or raises EditError."""
    if form.get("action") != "choose" or lab.form_state(item_dir, lab.load_item(item_dir) or {}) != "unchosen":
        raise EditError("There is nothing to pick here now.")
    if form.get("h") != text_hash(read_doc(item_dir / lab.FORM)[0]):
        raise EditError("Claude's opinion changed after you opened this page. Read it again before you pick.")
    chosen = [f for f in lab.FORMS if form.get(f"form_{f}")]
    if not chosen:
        raise EditError("Tick at least one: a page, a Windows program or an Android app.")
    lab.choose_form(item_dir, chosen)
    return "form_chosen"


def guide_card(site: Site, item_dir: Path, slug: str) -> str:
    """The guide book on an item's page, around the map (SPEC.md 5.8, part 4): its state, Approve
    while it waits for your OK (which approves the map too), the general page, then part by part."""
    if not (item_dir / "PLAN.md").exists():
        return ""
    state = lab.guide_state(item_dir)
    base, path, map_file = f"lab/{slug}", item_dir / lab.GUIDE, item_dir / maps.MAP
    text = read_doc(path)[0] if path.exists() else ""
    m = lab.item_map(item_dir)
    out = [f'<p>{GUIDE_STATES[state]}</p>']
    if state == "unapproved":
        waits = lab.approval_waits(item_dir)
        if waits:
            out.append(f'<div class="banner info">{esc(waits)}</div>')
        else:
            seen = text_hash(read_doc(map_file)[0]) if map_file.exists() else ""
            out.append(f'<form method="post" action="/work/{quote(slug)}/guide">{hidden(site, h=text_hash(text), m=seen)}'
                       '<div class="buttons"><button class="btn ok" name="action" value="approve">Approve: build it '
                       'like this</button><a class="btn" href="?tab=conversation#chat">Ask for a change</a></div></form>')
        if m is not None:
            out.append('<p class="small">Approving it approves <a href="?tab=map">the map</a> too: the parts, and '
                       "which steps build each.</p>")
    elif state == "ok" and lab.guide_record(item_dir).get("approved_at"):
        g = lab.guide_record(item_dir)
        out.append(f'<p class="small muted">You approved it on {local(g["approved_at"], "%d %b")}'
                   + (", with the map" if g.get("map") else "") + ".</p>")
    if text:
        book = lab.split_guide(text, m)
        opened = " open" if state == "unapproved" else ""
        out.append(f'<details{opened}><summary>The guide book</summary><div class="md">{md(book.general, base)}</div>'
                   f"{guide_parts(book, m, base)}</details>")
    return card("Guide book", "".join(out))


def guide_parts(book, m: maps.Map | None, base: str) -> str:
    """The guide book's section for each part, in the map's order, each with a way to its part on the
    map; then sections naming no part on the map, as written."""
    rows = []
    order = [p for p in maps.walk(m) if p.id in book.parts] if m else []
    for p in order:
        where = "?tab=map" + (f"&in={quote(p.parent)}" if p.parent else "") + f"&part={quote(p.id)}"
        rows.append(f"<details><summary><b>{esc(p.name)}</b>"
                    + (f' <span class="muted">· {esc(p.line)}</span>' if p.line else "")
                    + f'</summary><div class="md">{md(book.parts[p.id], base)}</div>'
                    f'<p class="small"><a href="{esc(where)}">See it on the map</a></p></details>')
    shown = {p.id for p in order}
    rest = [(pid, body) for pid, body in book.parts.items() if pid not in shown] + list(book.loose)
    rows += [f'<details><summary><b>{esc(heading)}</b></summary><div class="md">{md(body, base)}</div></details>'
             for heading, body in rest]
    return "<h3>Part by part</h3>" + "".join(rows) if rows else ""


def one_page_pictures(item_dir: Path, page: str, link: bool, raw: str, what: str) -> str:
    """The runner's pictures of one design page (shots.py), at laptop and phone size. raw: the
    page's folder under /raw/ (lab/<slug>, projects/<name>)."""
    shots_dir = item_dir / shots.DESIGN_DIR
    figures = []
    for size, label, cls in (("desktop", "On a laptop", "desk"), ("phone", "On a phone", "phone")):
        path = shots_dir / shots.picture(page, size)
        if path.is_file():
            src = f"/raw/{raw}/{shots.DESIGN_DIR}/{path.name}?v={int(path.stat().st_mtime)}"
            img = f'<img src="{src}" alt="{label}: how {esc(what)} would look" loading="lazy">'
            cap = label if link else f'<a href="{src}" target="_blank">{label}, full size</a>'
            pic = f'<a href="{src}">{img}</a>' if link else img
            figures.append(f'<figure class="{cls}">{pic}<figcaption>{cap}</figcaption></figure>')
    return f'<div class="mock">{"".join(figures)}</div>' if figures else ""


def mock_pictures(item_dir: Path, slug: str, page: str = shots.MOCK, link: bool = True, raw: str = "") -> str:
    """The pictures of a design page and of each other screen drawn with it (shots.screens: the user's
    request of 2026-12-16), each screen under its name. link: each opens full size (not inside a
    choice, where a click picks)."""
    raw = raw or f"lab/{quote(slug)}"
    folder = item_dir / shots.DESIGN_DIR
    names = shots.screen_names(folder)
    found = shots.screens(folder, Path(page).stem) or [(page, "")]
    if len(found) == 1:
        return one_page_pictures(item_dir, found[0][0], link, raw, "the main screen")
    out = []
    for p, screen in found:
        title = "The main screen" if not screen else names.get(screen, screen.replace("-", " ").capitalize())
        title = re.split(r",\s+and why\b|\s+[—–]\s+", title)[0]       # the name, not why it has a page
        pics = one_page_pictures(item_dir, p, link, raw, title.lower() if not screen else title)
        if pics:
            out.append(f'<div class="screen"><p class="small"><b>{esc(title)}</b></p>{pics}</div>')
    return "".join(out)


DESIGN_STATES = {
    "": "The look comes last, so the functions are worked out without it: every function is built first with "
        "plain screens. Then you try the app, Claude designs three looks for its real screens, you pick one, "
        "and the last steps style every screen.",
    "looks": "Next, Claude designs three looks for its real screens, each from the app's own subject and the "
             "people it's for. You pick one; the styling steps wait for that.",
    "design": "Claude writes the full design from your pick next: the rulebook the styling steps follow and a "
              "mock of the main screen. Then you approve it, or ask for changes.",
}
DESIGN_SHORT = {"try": "built: waiting for you to try it", "looks": "the look is designed next",
                "pick": "three looks wait for your pick", "design": "writing the design from your pick",
                "unapproved": "the design waits for your OK"}
LOOK_RE = re.compile(r"^##\s+Look\s+(\d+)\s*[:.\-–—]?\s*(.*?)\s*$", re.MULTILINE)


def parse_looks(text: str) -> dict[int, tuple[str, str]]:
    """design\\looks.md: {number: (name, description)}, from its "## Look N: name" sections."""
    found = list(LOOK_RE.finditer(text))
    return {int(m.group(1)): (m.group(2), text[m.end():found[k + 1].start() if k + 1 < len(found) else len(text)].strip())
            for k, m in enumerate(found)}


def one_look(n: int, name: str, pictures: str, ticked: bool = False, said: str = "", about: str = "") -> str:
    """One look in a picker: tick it (tick several to combine them), its pictures, and a box for what you
    like or don't about it (the user's request of 2026-12-16: it is learned into About you)."""
    return (f'<div class="look"><label class="look-head"><input type="checkbox" name="look_{n}" value="1"'
            f'{" checked" if ticked else ""}> <b>Look {n}{": " + esc(name) if name else ""}</b></label>{pictures}'
            + (f'<span class="md">{about}</span>' if about else "")
            + f'<textarea class="why" name="why_{n}" rows="2" aria-label="What you like or don\'t about look {n}" '
              f'placeholder="What you like or don\'t about this look (optional)">{esc(said)}</textarea></div>')


def ticked_looks(form: dict, offered) -> tuple[list[int], dict[int, str]]:
    """The looks ticked in a picker, and what was said about each (any look, ticked or not)."""
    picks = [n for n in offered if form.get(f"look_{n}")]
    if not picks and str(form.get("look", "")).isdigit() and int(form["look"]) in offered:
        picks = [int(form["look"])]                        # a page opened before the boxes came
    said = {n: form.get(f"why_{n}", "").replace("\r\n", "\n").strip()[:2000] for n in offered}
    return picks, {n: t for n, t in said.items() if t}


PICK_HINT = ('<p class="small muted">Tick one look, or several to combine them; the note says how. '
             "What you say about each look shapes the design, and Claude learns your taste from it "
             '(in <a href="/settings#you">About you</a>).</p>')


def looks_picker(site: Site, i, chosen=(), note: str = "", said: dict | None = None) -> str:
    """The three looks, with their pictures, to pick one or combine several (with a note), or pick again."""
    item_dir, slug = i.item_dir, i.slug
    note_file = item_dir / shots.DESIGN_DIR / shots.LOOKS_NOTE
    looks = parse_looks(read_doc(note_file)[0]) if note_file.exists() else {}
    chosen, said = ([chosen] if isinstance(chosen, int) else list(chosen)), (said or {})
    rows = []
    for n in lab.looks_offered(item_dir):
        name, about = looks.get(n, ("", ""))
        rows.append(one_look(n, name, mock_pictures(item_dir, slug, shots.LOOK_PAGES[n - 1], link=False),
                             n in chosen, str(said.get(str(n)) or said.get(n) or ""), md(about, f"lab/{slug}")))
    return (f'<form method="post" action="/work/{quote(slug)}/guide">{hidden(site)}{PICK_HINT}{"".join(rows)}'
            '<label for="look-note">Anything to change or mix in (optional)</label>'
            f'<textarea id="look-note" name="note" rows="3" placeholder="For example: look 2, with the colours '
            f'of look 3">{esc(note)}</textarea><div class="buttons">'
            '<button class="btn ok" name="action" value="pick">Use the looks I ticked</button></div></form>')


def project_looks_picker(folder: Path, name: str) -> str:
    """The three looks drawn for a project's new look, every screen of each (inside the page's message
    form: the pick is its "look" field, the box its note)."""
    design = folder / shots.DESIGN_DIR
    names = shots.look_names(design)
    rows = []
    for n, page in enumerate(shots.LOOK_PAGES, 1):
        if not (design / page).is_file():
            continue
        rows.append(one_look(n, names.get(n, ""), mock_pictures(folder, "", page, link=False,
                                                                 raw="projects/" + quote(name))))
    if not rows:
        return '<p class="muted">The looks are missing: reply below to have them drawn again.</p>'
    return (PICK_HINT + "".join(rows) + '<div class="stack options"><button class="btn ok" name="action" value="look">'
            'Use the looks I ticked</button><button class="btn" name="action" value="notnow">Not now</button></div>')


def design_card(site: Site, i) -> str:
    """The look on an item's Manual tab (below the guide book), once the guide book is approved: the three looks to pick
    from, then the design written from the pick, for your OK (lab.design_state)."""
    item_dir, slug, state = i.item_dir, i.slug, i.design
    d = lab.design_record(item_dir)
    action = f"/work/{quote(slug)}/guide"
    details = (f'<p class="small"><a href="/file/lab/{quote(slug)}/{shots.DESIGN}">The design in detail</a></p>'
               if (item_dir / shots.DESIGN).exists() else "")
    picks, note, said = lab.picked_looks(d), str(d.get("note") or ""), d.get("opinions") or {}
    pick = picks[0] if picks else 0
    which = (f"look {pick}" if len(picks) <= 1 else "looks " + ", ".join(map(str, picks[:-1])) + f" and {picks[-1]}, "
             "to combine them")
    picked = (f"<p>You picked <b>{which}</b>" + (f", with your note: “{esc(note)}”" if note.strip() else "")
              + ".</p>" if pick else "")
    out = []
    if not state:
        pictures = mock_pictures(item_dir, slug)
        if pictures:
            out += ['<p class="small">A mock of the main screen, with sample content.</p>', pictures, details]
        elif i.progress and any(is_look_step(s.text) and not s.done for s in i.progress.steps):
            out.append(f'<p class="muted">{DESIGN_STATES[""]}</p>')
        else:
            return ""
    elif state == "try":
        work = lab.workdir(item_dir, i.meta) if i.meta.get("kind") else item_dir
        out += ["<p>Every function is built. <b>Try the app</b> before its look is designed: the last step "
                f'reports (on the <a href="?tab=progress">Progress</a> tab) say how to start it. It is in '
                f"<code>{esc(str(work))}</code>.</p>"
                "<p>If something is missing or works the wrong way, tell Claude in the "
                '<a href="?tab=conversation#chat">conversation</a>: it is added before the look. If it has '
                "everything you want, say so and its look is designed next.</p>",
                f'<form method="post" action="{action}">{hidden(site)}<div class="buttons">'
                '<button class="btn ok" name="action" value="tried">It has everything: design the look</button>'
                "</div></form>"]
    elif state in ("looks", "design"):
        out += [picked, f"<p>{DESIGN_STATES[state]}</p>"]
        if state == "design" and lab.looks_offered(item_dir):
            out.append(f"<details><summary>Pick another look</summary>{looks_picker(site, i, picks, note, said)}"
                       "</details>")
    elif state == "pick":
        out += ["<p>Three looks for it, each from the app's own subject and the people it's for. Pick the one you "
                "like, or tick several to combine them; you can ask for changes in the note. <b>The styling steps "
                "wait for the look to be settled.</b></p>", looks_picker(site, i)]
    elif state == "unapproved":
        asked = str(d.get("change") or "").strip()
        out += [picked, (f"<p>You asked for: “{esc(asked)}”</p>" if asked else ""),
                "<p>Here is the design written from it, as a mock of the main screen with sample content. Approve "
                "it and the styling steps start, or say what to change.</p>",
                mock_pictures(item_dir, slug), details,
                f'<form method="post" action="{action}">{hidden(site)}<div class="buttons">'
                '<button class="btn ok" name="action" value="design_ok">Approve: build it in this look</button>'
                f'</div></form><form method="post" action="{action}">{hidden(site)}'
                '<label for="design-change">What to change</label>'
                '<textarea id="design-change" name="note" rows="3"></textarea><div class="buttons">'
                '<button class="btn" name="action" value="design_change">Ask for changes</button></div></form>']
        if lab.looks_offered(item_dir):
            out.append(f"<details><summary>Pick another look</summary>{looks_picker(site, i, picks, '', said)}"
                       "</details>")
    else:                                                # ok
        out += [mock_pictures(item_dir, slug), details]
        if lab.looks_offered(item_dir) and pick:
            out.append(f'<p class="small">Built in {which}, which you picked from three. To change the look '
                       "now, ask for it in the Conversation tab's message box.</p>")
    return f'<div id="look">{card("How it looks", "".join(out))}</div>'


def design_action(item_dir: Path, action: str, form: dict, guide: str, ideas: Path | None = None,
                  app: str = "") -> str:
    """Pick a look, approve the design written from it, or ask for changes. Returns the notice key."""
    progress = item_dir / "PROGRESS.md"
    design = (lab.look_gate(item_dir, parse_progress(read_doc(progress)[0]) if progress.exists() else None)
              if guide == "ok" else "")
    note = form.get("note", "").replace("\r\n", "\n").strip()[:3000]
    if action == "tried":
        if design != "try":
            raise EditError("The app isn't waiting for you to try it right now.")
        lab.mark_tried(item_dir)
        return "design_tried"
    if action == "pick":
        if design not in ("pick", "design", "unapproved"):
            raise EditError("There are no looks to pick from right now.")
        picks, said = ticked_looks(form, lab.looks_offered(item_dir))
        if not picks:
            raise EditError("Tick one of the looks first, or several to combine them.")
        lab.pick_look(item_dir, picks, note, said, ideas / taste.QUEUE if ideas else None, app)
        return "design_picked"
    if design != "unapproved":
        raise EditError("There is no design waiting for your OK right now.")
    if action == "design_ok":
        lab.approve_design(item_dir)
        return "design_approved"
    if not note:
        raise EditError("Write what to change first.")
    lab.ask_design_change(item_dir, note)
    return "design_change"


def guide_action(site: Site, item_dir: Path, form: dict) -> str:
    """Approve the guide book, or one of the look's actions, under EDIT_LOCK. Returns the notice key,
    or raises EditError. Changes to the guide book come through the change run (chat_action)."""
    action, state = form.get("action", ""), lab.guide_state(item_dir)
    path = item_dir / lab.GUIDE
    if action == "approve":                      # the guide book, and the map with it (part 4)
        if state != "unapproved" or form.get("h") != text_hash(read_doc(path)[0]):
            raise EditError("The guide book changed after you opened this page. Read it again before approving.")
        map_file = item_dir / maps.MAP
        if form.get("m", "") != (text_hash(read_doc(map_file)[0]) if map_file.exists() else ""):
            raise EditError("The map changed after you opened this page. Look at it again before approving.")
        waits = lab.approval_waits(item_dir)
        if waits:
            raise EditError(waits)
        lab.approve_guide(item_dir)
        return "guide_approved"
    if action in ("tried", "pick", "design_ok", "design_change"):
        return design_action(item_dir, action, form, state, site.ideas,
                             str((lab.load_item(item_dir) or {}).get("title") or item_dir.name))
    raise EditError("Unknown action.")


def vscode_link(folder: str) -> str:
    """Opens the folder in VS Code (its vscode:// link; the browser asks first)."""
    return "vscode://file/" + quote(folder.replace("\\", "/"), safe="/:")


def take_card(i: Idea) -> str:
    """For finished work: where the result is, and how to start the chat that gets it running."""
    meta, item_dir, title = i.meta, i.item_dir, i.name
    if meta.get("project") and meta.get("result"):   # SPEC.md 5.9: in the app's copy, waiting for your folder
        page = f"/project/{quote(meta['project'])}?tab=requests"
        return card("Ready for you",
                    f"<p>It's in the app's copy of <b>{esc(meta['project'])}</b>, waiting for your folder; your folder "
                    f'hasn\'t changed. On <a href="{page}">the project\'s page</a>, press <b>Put it in a new folder</b> '
                    "(the first time: your original stays as it is) or <b>Update my folder</b>.</p>"
                    f'<div class="stack"><a class="btn lamp" href="{page}">Put it in your folder</a>'
                    '<a class="btn" href="?tab=progress">Read the report</a></div>')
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
        intro = (f"The app was copied to your Projects folder as <b>{esc(Path(where).name)}</b>, with its history and "
                 "a <code>CLAUDE.md</code> that tells a new chat everything it needs. Open it in VS Code, start a "
                 "new Claude chat there, and paste:")
        prompt = f"Let's get {title} running for the first time. Read CLAUDE.md and follow its first steps."
    else:
        return card("Ready for you", f'<p>The app is in <a href="/file/lab/{quote(i.slug)}/app">its build folder</a>. '
                                     'The final report says how to take it.</p><div class="stack">'
                                     '<a class="btn lamp" href="?tab=progress">Read the report</a></div>')
    return card("Ready for you",
                f"<p>{intro}</p><textarea readonly rows=\"4\" aria-label=\"What to paste\">{esc(prompt)}</textarea>"
                f'<div class="stack" style="margin-top:10px"><a class="btn lamp" href="{esc(vscode_link(where))}">Open '
                f'{esc(Path(where).name)} in VS Code</a><a class="btn" href="?tab=progress">Read the report</a></div>')


def take_in_card(site: Site, error: str = "", form: dict | None = None) -> str:
    """Take in any existing folder on the Projects page (NEXT-PLAN 8)."""
    f = form or {}
    priv = f.get("privacy", "normal")
    return card("Take in any folder",
                '<details' + (' open' if error else '') + '><summary>Add an existing folder from this PC</summary>'
                + error_box(error)
                + '<p class="muted small">Give the app any code folder (git or plain). Your original folder is never '
                'changed: the app makes its own copy, detects how it runs and tests, and queues its audits, map, '
                'and manual so it gets the full project page.</p>'
                f'<form method="post" action="/projects/take-in">{hidden(site)}'
                '<label for="intake-path">Folder path</label>'
                f'<input id="intake-path" name="path" placeholder="C:\\Projects\\my-app" value="{esc(f.get("path", ""))}">'
                '<label for="intake-name">Project name <span class="muted small">(optional; defaults to folder name)</span></label>'
                f'<input id="intake-name" name="name" placeholder="my-app" value="{esc(f.get("name", ""))}">'
                '<label for="intake-desc">One-line description <span class="muted small">(optional; picks its cover icon)</span></label>'
                f'<input id="intake-desc" name="description" placeholder="e.g. music player, data tool, note app" value="{esc(f.get("description", ""))}">'
                '<label for="intake-priv">Privacy</label>'
                f'<select id="intake-priv" name="privacy">'
                f'<option value="normal"{" selected" if priv != "strict" else ""}>Normal</option>'
                f'<option value="strict"{" selected" if priv == "strict" else ""}>Strict (no open internet, no Gemini, skips data files)</option>'
                '</select>'
                '<div class="buttons"><button class="btn ok">Take in folder</button></div></form></details>')


def page_projects(site: Site, error: str = "", form: dict | None = None, status: int = 200) -> View:
    st = site.state()
    ideas = load_ideas(site, st)
    projects = load_projects(site.projects_file)
    building: dict[str, Idea] = {}
    for i in ideas:                              # active_build's choice, for every project at once
        if i.item_dir and not i.finished and i.meta.get("kind") == "repo":
            building.setdefault(i.meta.get("project") or "", i)
    # An app with a project's page is found under its project (one page per app, PRODUCT.md 11.2).
    finished = [i for i in ideas if i.finished and not (i.meta.get("kind") == "repo" and i.meta.get("project") in projects)
                and not home_project(site, i.meta.get("home", ""))]
    view = settings(site).get("projects_view")
    view = view if view in PROJECT_VIEWS else "covers"
    out = [f'<div class="headrow"><h1>Projects</h1>{views_switch(site, view)}</div>',
           '<p class="lede">Your projects, and the apps finished here. Each has a page of its own.</p>']
    if not projects and not finished:
        out.append(card("", '<p class="muted">No projects yet. Register one in <code>projects.toml</code>.</p>'))
    covers, rows, tiles = [], [], []
    setups = {s.project: s.status for s in load_proposals(site.proposals) if s.kind == SETUP_KIND}
    for name, p in projects.items():
        pa = audits.check_project(name, copies.view(name, p, site.copies))      # the app's copy (SPEC.md 5.9)
        if not pa.git:
            state = ("not a git repository" if not (copies.folder_of(p) / ".git").exists() else
                     "the app's copy of it is made in the next idle pass")
        elif not pa.has_audits:
            state = {"PROPOSED": "no audits yet: audit units wait for your OK on its Audits tab",
                     "APPROVED": "no audits yet: you approved the units, the next run writes them",
                     "REVISE": "no audits yet: the audit units are being revised from your notes",
                     "REJECTED": "no audits: you said no to them"}.get(
                setups.get(name, ""), "no audits yet: Claude proposes audit units first")
        elif pa.stale:
            n = len(pa.scopes)
            state = f"{n} audit{'s' if n != 1 else ''}, {len(pa.stale)} out of date (idle runs refresh them)"
        else:
            n = len(pa.scopes)
            state = f"{n} audit{'s' if n != 1 else ''}, all up to date"
        built = project_built(p, ideas)
        motif = drawings.project_motif(name, str(p.get("description", "")), built.motif if built else "",
                                       copies.is_app(p), setup_picture(site, name))
        said = [f"Being built: {building[name].name}" if name in building else "", page_counts(site, name), state]
        line = ". ".join(x[:1].upper() + x[1:] for x in said if x) + "."
        tags = ["The app itself" if copies.is_app(p) else "Built here" if built else "Your code",
                f"privacy: {p['privacy']}" if p.get("privacy") else ""]
        covers.append(project_cover(name, motif, line, tags))
        rows.append(project_row(name, motif, line, tags, str(copies.folder_of(p))))
        tiles.append(project_tile(f"/project/{quote(name)}", name, motif, drawings.hue(motif, name), line))
    tags = lambda i: [origin_label(i),                                                          # noqa: E731
                      f"Finished {day_label(conversation.day_of(conversation.created(i.item_dir / 'REPORT.md')))}"]
    for i in finished:
        covers.append(cover(i, tags(i)))
        rows.append(f'<a class="dev" href="{i.href}" style="{i.style}"><span class="t">{drawings.svg(i.motif)}</span>'
                    f'<div><h3>{esc(i.name)}</h3><p>{esc(i.line or i.idea)}</p>'
                    f'<div class="chips">{"".join(f"<span>{esc(t)}</span>" for t in tags(i) if t)}</div></div></a>')
        tiles.append(project_tile(i.href, i.name, i.motif, i.hue, i.line or i.idea))
    # The three ways to see them (the user's wish, 2026-12-11), all on the page: the switch only shows one.
    out.append(f'<div class="pviews" id="pviews" data-view="{view}">'
               f'<div class="pv pv-covers covers">{"".join(covers)}</div>'
               f'<div class="pv pv-rows devs">{"".join(rows)}</div>'
               f'<div class="pv pv-tiles shelfbox"><div class="shelf">{"".join(tiles)}</div></div></div>')
    out.append(take_in_card(site, error, form))
    out.append('<p class="muted small" style="margin-top:22px">The app never changes your folders. It works on its own '
               "copy of each, refreshed from what you commit there, and finished work goes into a folder only when you "
               "press the button on the project's page: a new folder the first time, and later that same folder.</p>")
    return View("Projects", "".join(out), "projects", status)


PROJECT_VIEWS = {"covers": "Covers", "rows": "Rows", "tiles": "Tiles"}


def views_switch(site: Site, view: str) -> str:
    """Covers, Rows or Tiles for the Projects page. Without the page's script each is a form button;
    live.js switches in place and saves the choice in the background."""
    buttons = "".join(f'<button type="submit" name="value" value="{k}" class="{"on" if k == view else ""}" '
                      f'aria-pressed="{"true" if k == view else "false"}">{label}</button>'
                      for k, label in PROJECT_VIEWS.items())
    return (f'<form class="seg2 views" method="post" action="/settings" data-views="pviews" aria-label="Show them as">'
            f'{hidden(site, key="projects_view", back="/projects")}{buttons}</form>')


def project_cover(name: str, motif: str, line: str, tags: list[str]) -> str:
    """A project on the Projects page, drawn like an idea's cover: its drawing on a colour of its own."""
    chips = "".join(f"<span>{esc(t)}</span>" for t in tags if t)
    style = drawings.cover_style(drawings.hue(motif, name))
    return (f'<a class="cover" href="/project/{quote(name)}" style="{style}" title="{esc(name)}">'
            f'{drawings.svg(motif, "m big")}{drawings.svg(motif)}<div><h3>{esc(name)}</h3><p>{esc(line)}</p>'
            f'<div class="tags">{chips}</div></div></a>')


def project_row(name: str, motif: str, line: str, tags: list[str], folder: str) -> str:
    """A project as a row, as the page used to show them, with its drawing and two buttons."""
    style = drawings.cover_style(drawings.hue(motif, name))
    chips = "".join(f"<span>{esc(t)}</span>" for t in tags if t)
    buttons = (f'<a class="btn sm" href="/project/{quote(name)}">Open its page</a>'
               + (f'<a class="btn sm" href="{esc(vscode_link(folder))}" title="{esc(folder)}">Open in VS Code</a>'
                  if folder else ""))
    return (f'<div class="dev" style="{style}"><a class="t" href="/project/{quote(name)}" tabindex="-1" aria-hidden="true">'
            f'{drawings.svg(motif)}</a><div><h3><a href="/project/{quote(name)}">{esc(name)}</a></h3><p>{esc(line)}</p>'
            f'<div class="chips">{chips}</div><div class="buttons" style="margin-top:8px">{buttons}</div></div></div>')


def project_tile(href: str, name: str, motif: str, hue: str, line: str) -> str:
    """A project as a small square, for when there are many."""
    return (f'<a href="{href}" title="{esc(line)}"><span class="t" style="{drawings.cover_style(hue)}">'
            f'{drawings.svg(motif)}</span>{esc(name)}</a>')


def setup_picture(site: Site, name: str) -> str:
    """The drawing a project's audit setup picked for it ("Picture:"), or ""."""
    path = site.proposals / f"audit-setup-{slugify(name)}.md"
    return split_head(read_doc(path)[0])[1].get("Picture", "") if path.is_file() else ""


def project_built(project: dict, ideas: list[Idea]) -> Idea | None:
    """The finished new app this project's folder came from (Watch Companion), if any: its drawing is
    the project's."""
    want = {os.path.normcase(os.path.normpath(str(x)))
            for x in (copies.folder_of(project), project.get("original")) if x}
    return next((i for i in ideas if i.finished and i.meta.get("home")
                 and os.path.normcase(os.path.normpath(i.meta["home"])) in want), None)


def project_motif(site: Site, name: str, project: dict, ideas: list[Idea] | None = None) -> str:
    """A project's drawing, for its page's top (drawings.project_motif)."""
    built = project_built(project, load_ideas(site, site.state()) if ideas is None else ideas)
    return drawings.project_motif(name, str(project.get("description", "")), built.motif if built else "",
                                  copies.is_app(project), setup_picture(site, name))


def page_counts(site: Site, name: str) -> str:
    """On the Projects page: what waits on a project's page, in a few words ("" if nothing)."""
    folder = site.project_data / name
    if not folder.is_dir():
        return ""
    reqs = projectwork.load(folder)
    bits = []
    state = lab.change_state(folder)
    if state == "asks":
        bits.append("Claude asks you something")
    elif state == "review":
        bits.append("Claude answers your message next")
    if projectwork.ready(folder):
        bits.append("finished work waits for your folder")
    todo = sum(r.get("state") in projectwork.OPEN for r in reqs)
    if todo:
        bits.append(f"{todo} request{'s' if todo != 1 else ''} to do")
    return "; ".join(bits)


def map_units(root: Path | None) -> dict | None:
    """A folder's audits by scope, for a map's panel; None when it has none."""
    if root is None or not (root / audits.AUDITS).is_dir():
        return None
    return {u.scope: u for u in audits.read_units(root)}


def home_project(site: Site, home: str) -> str:
    """The registered project a finished app was handed over to, by its folder; "" if none."""
    if not home:
        return ""
    want = os.path.normcase(os.path.normpath(home))
    return next((name for name, p in load_projects(site.projects_file).items()
                 if os.path.normcase(os.path.normpath(str(p.get("path", "")))) == want), "")


def map_tab(site: Site, i, at: str, part: str, mode: str = "", text: str | None = None) -> tuple[str, str]:
    """The Map tab of one idea or project (SPEC.md 5.8): the map in the look you picked (part 7), with
    progress per part counted from the plan, and each part's card. Work in development can change its
    map here (part 3): your edits go into a draft, and Save has Claude answer them. Returns (what spans
    the page above its columns: the map, and what belongs right above it; what goes in the main column
    under it). at and part are where the page opens when the script isn't there to read the address."""
    own = i.item_dir / maps.MAP if i.item_dir else None
    project = i.project
    if own is not None and own.exists():
        work = (i.path if i.is_project else
                lab.workdir(i.item_dir, i.meta) if i.meta.get("kind") in ("app", "repo") else None)
        editable = map_editable(i)
        draft = lab.load_draft(i.item_dir) if editable else None
        current = read_doc(own)[0]
        shown = draft[0] if draft else current
        try:
            m = maps.parse(shown)
        except maps.MapError as e:
            m, problems = None, e.problems
        at = at if m and at in m.index else ""
        steps = i.progress.steps if i.progress else None if i.is_project else []     # a project has no plan
        history = lab.change_history(i.item_dir)
        wide, rest = [], []
        if i.guide == "unapproved":
            wide.append('<div class="banner info">This map waits for your OK with the guide book: approving the guide '
                        'book approves the map too. <a href="?tab=guide">Read the guide book</a></div>')
        if draft:
            wide.append(draft_bar(site, i, current, shown, at, part if m and part in m.index else ""))
        if m is None:
            items = "".join(f"<li>{esc(p)}</li>" for p in problems[:8])
            wide.append(card("", f'<p>This map can\'t be read:</p><ul class="small">{items}</ul>'
                                 + (f'<p class="small"><a href="{i.href}?tab=map&amp;edit=text">Edit the map as text</a>'
                                    "</p>" if editable else "")))
            if editable and mode == "text":
                wide.append(map_text_card(site, i, shown if text is None else text, "", ""))
        else:
            if editable and mode == "text":
                wide.append(map_text_card(site, i, shown if text is None else text, at, part))
            guide = guide_sections(i, m)
            made = calls.of_item(i.item_dir) if i.progress and not i.is_project else []
            reversed_ = calls.reversed_calls(i.item_dir) if made else {}

            def extra(pid: str) -> str:
                out = (f'<h3>In the guide book</h3><div class="md">{guide[pid]}</div>' if guide.get(pid) else "")
                out += last_changed(m, pid, history) + part_calls(site, i, m, pid, made, reversed_)
                return out + (part_forms(site, i, m, shown, pid, m.index[pid].parent) if editable else "")
            title = m.title or i.name
            wide.append(map_stage(site, i, m, steps, title, i.name if title != i.name else "",
                                  map_units(work), "project" if steps is None else "build", extra))
            rest.append(level_card(site, i, m, shown, at, steps, editable))
        rest.append(changes_card(site, i, history, m))
        return "".join(wide), "".join(rest)
    home = home_project(site, i.meta.get("home", "")) if i.finished else ""
    theirs = site.project_data / home / maps.MAP if home else None
    if theirs is not None and theirs.exists():
        path = Path(site.project(home).get("path", ""))                     # the app's copy: its audits
        return other_map(site, i, read_doc(theirs)[0], home, map_units(path), "project",
                         f"The map of {esc(home)}, drawn from its audits.")
    rough = rough_map(read_doc(site.proposals / i.proposal.name)[0]) \
        if i.proposal and not i.progress and (site.proposals / i.proposal.name).exists() else ""
    if rough:                                   # a proposal's rough map, until planning draws the full one
        later = "Once you approve it, the planning run" if i.status != "APPROVED" else "The planning run"
        return other_map(site, i, rough, i.name, None, "rough",
                         "A rough map from the proposal: its big parts and how they work together. "
                         f"{later} draws the full map from these parts, and names the part each step builds.")
    if i.status != "APPROVED":
        why = ("Once you approve it, the planning run draws its map: its parts, and which step builds "
               "which.")
    elif not i.progress:
        why = "The planning run draws it, with the plan."
    elif i.finished:
        why = ("It was built before maps. Once its folder is registered as a project and has audits, its "
               "map is drawn from them.")
    elif i.meta.get("kind") == "repo" and not (site.project_data / project / maps.MAP).exists():
        why = (f"This work's map starts from the map of {esc(project)}, which is drawn from its audits once "
               "they are current. Until then it is built without one.")
    else:
        # Planned before maps: a map run comes before the next brief, so steps a brief already covers
        # are built first (the brief was written without a map, and a map mustn't change under it).
        covered = lab.briefs_written(i.item_dir)
        ahead = [s.n for s in i.progress.steps if not s.done]
        first = next((n for n in ahead if n not in covered), None)
        built_first = [n for n in ahead if n in covered and (first is None or n < first)]
        when = (f"Step{'s' if len(built_first) > 1 else ''} {', '.join(f'{n:02d}' for n in built_first)} "
                f"{'are' if len(built_first) > 1 else 'is'} built first, from the brief already written for "
                f"{'them' if len(built_first) > 1 else 'it'}. Then, before the next brief, a run puts this work "
                "on the map" if built_first else "The next run on it, before its next brief, draws the map")
        theirs = site.project_data / project / maps.MAP if i.meta.get("kind") == "repo" and project else None
        if theirs is not None and theirs.exists():           # meanwhile: the project's own map
            path = Path((site.project(project) or {}).get("path", ""))
            return other_map(site, i, read_doc(theirs)[0], project, map_units(path), "project",
                             f"This work has no map of its own yet. This is the map of {esc(project)}. {when}: "
                             "it names the part each step builds, and adds parts only for what's new.")
        why = f"It was planned before maps. {when} and names the part each step builds."
    return "", card("", f'<p class="muted">No map yet. {why}</p>')


def map_stage(site: Site, i, m: maps.Map, steps, title: str, subtitle: str, units: dict | None, kind: str,
              extra: Callable[[str], str] | None = None) -> str:
    """The map on the page's stage, in the look you picked, with each part's card: what mapstage writes,
    and what this page adds to a part (its audits, and `extra`)."""
    link = lambda inside, pid: (f"{i.href}?tab=map" + (f"&in={quote(inside)}" if inside else "")    # noqa: E731
                                + (f"&part={quote(pid)}" if pid else ""))
    d = mapstage.data(m, steps, title, subtitle)
    sheets = {}
    for p in maps.walk(m):
        more = ""
        if p.code and units is not None:
            found = maps.code_units(p.code, list(units))
            more = ('<p class="note">Audits: ' + ", ".join(
                f"<code>{esc(s)}</code> {'out of date' if units[s].stale else 'current'}" for s in found) + "</p>"
                    if found else '<p class="note">No audit covers this code yet.</p>')
        sheets[p.id] = mapstage.sheet(d, p.id, link, kind, more + (extra(p.id) if extra else ""))
    look = settings(site).get("map_look")
    look = look if look in mapstage.LOOKS else mapstage.DEFAULT_LOOK
    return mapstage.stage(d, sheets, look, mapstage.dock(look, hidden(site, key="map_look", back=i.href)),
                          key=i.href, label=f"The map of {title}")


def other_map(site: Site, i, text: str, title: str, units: dict | None, kind: str, note: str) -> tuple[str, str]:
    """A map that isn't this idea's own (its project's, or the proposal's rough one): to look at, not change."""
    try:
        m = maps.parse(text)
    except maps.MapError as e:
        items = "".join(f"<li>{esc(p)}</li>" for p in e.problems[:8])
        return "", card("", f'<p>This map can\'t be read:</p><ul class="small">{items}</ul>')
    return (f'<p class="small muted mp-note">{note}</p>'
            + map_stage(site, i, m, None, m.title or title, "", units, kind)), ""


def guide_sections(i, m: maps.Map) -> dict[str, str]:
    """The guide book's section for each part, as HTML for its card (part 4)."""
    path = i.item_dir / lab.GUIDE if i.item_dir else None
    if path is None or not path.exists():
        return {}
    return {pid: md(body, f"lab/{i.slug}") for pid, body in lab.split_guide(read_doc(path)[0], m).parts.items()
            if body and pid in m.index}


def rough_map(ptext: str) -> str:
    """A proposal's rough map (its "## Map" section) as MAP.md's text; "" when it has none, or none
    that can be read."""
    section = conversation.section(ptext, "Map")
    if not section:
        return ""
    text = maps.rough_text(section, split_head(ptext)[0])
    return "" if maps.problems(text) else text


def map_editable(i) -> bool:
    """Work in development with a map of its own can change it on the page (SPEC.md 5.8, part 3),
    and so can a registered git project that has its map (part 5)."""
    if i.is_project:
        return bool(i.git and (i.item_dir / maps.MAP).exists())
    return bool(i.item_dir and i.status == "APPROVED" and not i.finished and i.progress
                and (i.item_dir / maps.MAP).exists())


def map_busy(site: Site, i) -> bool:
    """A run may change this map right now, so Save waits: any run on an idea, the change run on a
    project (its request runs never touch the map)."""
    phase = phase_in(site, i.item_dir)
    return phase == "change" if i.is_project else bool(phase)


def map_form(site: Site, i, shown: str, at: str, part: str, inner: str) -> str:
    """A form that changes the map you see (your draft, or the map), sent with its hash."""
    return (f'<form method="post" action="{i.post}/map">'
            f"{hidden(site, h=text_hash(shown), at=at, part=part)}{inner}</form>")


def draft_bar(site: Site, i, current: str, shown: str, at: str, part: str) -> str:
    """Your edits not saved yet: what they change, Save and Discard."""
    try:
        changed = maps.compare(maps.parse(current), maps.parse(shown))
    except maps.MapError:
        changed = []
    listed = ("<ul>" + "".join(f"<li>{esc(c['text'])}</li>" for c in changed) + "</ul>" if changed else
              '<p class="small">Only the order of parts changed: saving changes nothing else.</p>')
    working = map_busy(site, i)
    after = ("Saving sends them to Claude. The next run says what it understood, then takes a small change as a "
             "request, offers a short proposal for a bigger one, or asks you first." if i.is_project else
             "Saving pauses building. The next run says what it understood, then changes the plan and the guide "
             "book to match, or asks you first.")
    return card("Your changes, not saved yet", listed
                + f'<p class="small">{after}</p>'
                + (f'<div class="banner info">A run is working on it right now. Save once it has finished; your '
                   "changes stay here meanwhile.</div>" if working else "")
                + map_form(site, i, shown, at, part,
                           '<div class="buttons"><button class="btn ok" name="action" value="save"'
                           + (" disabled" if working else "") + '>Save: Claude answers it</button>'
                           '<button class="btn warn" name="action" value="discard">Discard my changes</button></div>'),
                "reply")


def part_choices(m: maps.Map, skip: set[str] = frozenset(), selected: str = "", top: str = "") -> str:
    """<option>s for every part, indented by depth, leaving out `skip`; `top` adds the top level first."""
    out = [f'<option value="">{esc(top)}</option>'] if top else []

    def walk(parts: list, depth: int) -> None:
        for p in parts:
            if p.id not in skip:
                sel = " selected" if p.id == selected else ""
                out.append(f'<option value="{esc(p.id)}"{sel}>{"&nbsp;&nbsp;" * depth}{esc(p.name)}</option>')
            walk(p.parts, depth + 1)
    walk(m.parts, 0)
    return "".join(out)


def level_card(site: Site, i, m: maps.Map, shown: str, at: str, steps, editable: bool) -> str:
    """Under the map: + Part at the level you're at, the map as text, and the steps for the whole work.
    The level follows you as you move around the map (map.js fills in [data-mp-level])."""
    out = []
    if editable:
        where = f" inside {esc(m.index[at].name)}" if at else ""
        add = map_form(site, i, shown, at, "",
                       f'<input type="hidden" name="inside" value="{esc(at)}">'
                       '<label for="mp-name">Name</label><input type="text" id="mp-name" name="name" maxlength="80" required>'
                       '<label for="mp-line">One line: what it is</label><input type="text" id="mp-line" name="line" maxlength="200">'
                       '<div class="buttons"><button class="btn" name="action" value="add">Add it</button></div>')
        text_link = f'{i.href}?tab=map' + (f"&in={quote(at)}" if at else "") + "&edit=text"
        out.append(f'<div class="mp-tools" data-mp-level><details><summary>+ Part<span data-mp-level-name>{where}</span>'
                   f'</summary>{add}</details>'
                   f'<p class="small muted">Open a part on the map to change it, connect it, move it or remove it. '
                   f'<a data-mp-edit href="{esc(text_link)}">Edit the map as text</a></p></div>')
    whole = [s for s in steps or [] if maps.part_tag(s.text) not in m.index]
    if whole:
        done = sum(1 for s in whole if s.done)
        out.append(f"<h3>For the whole work · {done} of {len(whole)} built</h3>" + mapview.step_list(whole))
    return card("", "".join(out)) if out else ""


def part_forms(site: Site, i, m: maps.Map, shown: str, pid: str, at: str) -> str:
    """In the panel of the part you clicked: change it, move it, remove it, connect it."""
    p = m.index[pid]
    inner = len(m.within(pid)) - 1
    edit = map_form(site, i, shown, at, pid,
                    f'<label for="ed-name">Name</label><input type="text" id="ed-name" name="name" value="{esc(p.name)}" maxlength="80">'
                    f'<label for="ed-line">One line</label><input type="text" id="ed-line" name="line" value="{esc(p.line)}" maxlength="200">'
                    f'<label for="ed-note">Note</label><textarea id="ed-note" name="note" rows="2">{esc(p.note)}</textarea>'
                    '<div class="buttons"><button class="btn" name="action" value="edit">Change it</button></div>')
    move = map_form(site, i, shown, at, pid,
                    '<label for="ed-inside">Put it inside</label><select id="ed-inside" name="inside">'
                    + part_choices(m, set(m.within(pid)), p.parent, "Nothing: at the top") + "</select>"
                    '<div class="buttons"><button class="btn" name="action" value="move">Move it</button></div>')
    remove = map_form(site, i, shown, at, pid,
                      '<div class="buttons"><button class="btn warn" name="action" value="remove">Remove it'
                      + (f", with the {inner} part{'s' if inner != 1 else ''} inside it" if inner else "")
                      + "</button></div>")
    rows = [map_form(site, i, shown, at, pid,
                     f'<input type="hidden" name="k" value="{k}"><p class="small" style="margin:8px 0 0">'
                     f'{esc(m.index[c.a].name)} {"↔" if c.both else "→"} {esc(m.index[c.b].name)}</p>'
                     f'<input type="text" name="label" value="{esc(c.label)}" aria-label="What the line says" maxlength="80">'
                     f'<input type="text" name="note" value="{esc(c.note)}" aria-label="Note" placeholder="Note" maxlength="400">'
                     f'<label class="small"><input type="checkbox" name="both"{" checked" if c.both else ""}> Both ways</label>'
                     '<div class="buttons"><button class="btn" name="action" value="edit-conn">Change it</button>'
                     '<button class="btn warn" name="action" value="disconnect">Remove it</button></div>')
            for k, c in enumerate(m.connections) if pid in (c.a, c.b)]
    connect = map_form(site, i, shown, at, pid,
                       '<label for="ed-to">Connect it to</label><select id="ed-to" name="b">'
                       + part_choices(m, {pid}) + "</select>"
                       '<label for="ed-label">What the line says</label><input type="text" id="ed-label" name="label" maxlength="80">'
                       '<label for="ed-cnote">Note (optional)</label><input type="text" id="ed-cnote" name="note" maxlength="400">'
                       '<label class="small"><input type="checkbox" name="both"> Both ways</label>'
                       '<div class="buttons"><button class="btn" name="action" value="connect">Connect</button></div>')
    return (f'<details class="mp-edit"><summary>Change this part</summary>{edit}{move}{remove}</details>'
            f'<details class="mp-edit"><summary>Connections</summary>{"".join(rows)}{connect}</details>')


def map_text_card(site: Site, i, text: str, at: str, part: str) -> str:
    return card("The map as text", '<p class="small">Each part is <code>- id: Name | one line</code>, two spaces '
                                   "deeper inside the part that holds it. Keep the ids: they tie the steps to their "
                                   "parts. A new part needs a new id.</p>"
                + map_form(site, i, text, at, part,
                           f'<textarea name="text" rows="24" spellcheck="false">{esc(text)}</textarea>'
                           '<div class="buttons"><button class="btn" name="action" value="text">Keep as my draft</button>'
                           f'<a class="btn" href="{esc(i.href)}?tab=map">Cancel</a></div>'))


CHANGE_WORDS = {"applied": "", "no change": "Answered: nothing needed to change.", "dropped": "You dropped it."}


def last_changed(m: maps.Map, pid: str, history: list[dict]) -> str:
    """The part's panel: when a change last touched it (or a part inside it), and why."""
    inside = set(m.within(pid))
    r = next((r for r in history if r.get("outcome") == "applied" and not r.get("undone")
              and inside & set(r.get("parts") or [])), None)
    if r is None:
        return ""
    return (f'<p class="small">Last changed {local(r.get("at"), "%d %b")}'
            + (f": {esc(r['understood'])}" if r.get("understood") else "") + "</p>")


def changes_card(site: Site, i, history: list[dict], m: maps.Map | None) -> str:
    """What changed: each change with its date, what Claude understood, and the parts it touched;
    Undo for the last one Claude applied, while it can still be undone."""
    undo = lab.can_undo(i.item_dir)
    if not history:
        return ""
    names = (lambda ids: ", ".join(m.index[x].name if m and x in m.index else x for x in ids))  # noqa: E731
    rows = []
    for k, r in enumerate(history[:12]):
        said = (r.get("understood") or "").strip()
        state = "Undone." if r.get("undone") else CHANGE_WORDS.get(r.get("outcome"), "")
        parts = names(r.get("parts") or [])
        steps = len(r.get("steps") or [])
        rows.append(f'<li><b>{local(r.get("at"), "%d %b")}</b> {esc(said or "(no summary)")}'
                    + (f' <span class="muted">{esc(state)}</span>' if state else "")
                    + (f'<br><span class="small muted">Parts: {esc(parts)}'
                       + (f" · {steps} step{'s' if steps != 1 else ''} changed or added" if steps else "") + "</span>"
                       if parts or steps else "")
                    + (f'<form method="post" action="{i.post}/chat">{hidden(site, action="undo")}'
                       '<div class="buttons"><button class="btn warn">Undo this change</button></div></form>'
                       if undo and k == 0 and r.get("outcome") == "applied" and not r.get("undone")
                       and not i.is_project else "")
                    + "</li>")
    return card("What changed", f'<ul class="plain">{"".join(rows)}</ul>'
                                '<p class="small muted">The whole discussion of each change is on the Conversation '
                                "tab.</p>")


def map_action(site: Site, i, form: dict) -> tuple[str, str, str]:
    """One change from the Map tab, under EDIT_LOCK: an edit of your draft, Save or Discard. Returns
    (the notice key, the level to show, the part to show), or raises EditError."""
    item_dir, action = i.item_dir, form.get("action", "")
    at, pid = form.get("at", ""), form.get("part", "")
    if not map_editable(i):
        raise EditError("This map can't be changed here.")
    if action == "discard":
        lab.discard_draft(item_dir)
        return "map_discarded", at, pid
    if action == "save":
        if map_busy(site, i):
            raise EditError("A run is working on it right now. Save once it has finished; your changes stay as a draft.")
        try:
            changed = lab.save_map(item_dir, today())
        except lab.DraftError as e:
            raise EditError(str(e)) from None
        return ("map_saved" if changed or lab.change_state(item_dir) else "map_saved_same"), at, pid
    draft = lab.load_draft(item_dir)
    current = read_doc(item_dir / maps.MAP)[0]
    shown = draft[0] if draft else current
    if form.get("h") != text_hash(shown):
        raise EditError("The map changed after you opened this page. Look at it again: nothing was changed.")
    if action == "text":
        new = form.get("text", "").replace("\r\n", "\n").strip() + "\n"
        found = maps.problems(new)
        if found:
            raise EditError("Your map can't be read, so it wasn't kept: " + "; ".join(found[:3]))
        m = maps.parse(new)
    else:
        m = maps.parse(shown)
        if action != "add" and pid not in m.index:
            raise EditError("That part isn't on the map any more.")
        label, note, both = form.get("label", ""), form.get("note", ""), bool(form.get("both"))
        try:
            if action == "add":
                pid = maps.add_part(m, form.get("name", ""), form.get("line", ""), form.get("inside", ""))
            elif action == "edit":
                maps.edit_part(m, pid, form.get("name", ""), form.get("line", ""), note)
            elif action == "move":
                maps.move_part(m, pid, form.get("inside", ""))
            elif action == "remove":
                maps.remove_part(m, pid)
                pid = ""
            elif action in ("connect", "edit-conn", "disconnect"):
                if action == "connect":
                    maps.connect(m, pid, form.get("b", ""), label, note, both)
                else:
                    k = int(form.get("k", "-1"))
                    if not 0 <= k < len(m.connections) or pid not in (m.connections[k].a, m.connections[k].b):
                        raise EditError("That connection isn't on the map any more.")
                    if action == "edit-conn":
                        maps.edit_connection(m, k, label, note, both)
                    else:
                        maps.disconnect(m, k)
            else:
                raise EditError("Unknown action.")
        except EditError:
            raise
        except (maps.MapError, ValueError) as e:
            raise EditError(str(e)[:1].upper() + str(e)[1:] + ".") from None
    new = maps.render(m)
    if new == maps.render(maps.parse(current)):
        lab.discard_draft(item_dir)                  # back to the saved map: nothing to save
    else:
        lab.save_draft(item_dir, new)
    return "map_edited", at if at in m.index else "", pid if pid in m.index else ""


@dataclass
class ProjectRef:
    """A registered project, as its page, its map tab and its message box see it (SPEC.md 5.8, part 5).
    It answers the questions map_tab asks of an idea, so both pages share the map's code."""
    name: str
    path: Path                     # the app's copy of the project, where it reads and works (SPEC.md 5.9)
    item_dir: Path                 # projects\<name>\: its map, the discussion, requests and results
    git: bool                      # your folder is a git repository, and the app's copy of it is made
    change: str = ""               # lab.change_state: "review", "asks" or ""
    meta: dict = field(default_factory=dict)
    folder: Path = Path()          # your folder: only read, and where finished work goes when you say
    is_project = True
    progress = None
    proposal = None
    status = "APPROVED"
    finished = False
    guide = ""
    slug = property(lambda self: self.name)
    href = property(lambda self: f"/project/{quote(self.name)}")
    post = property(lambda self: f"/project/{quote(self.name)}")
    project = property(lambda self: self.name)


def project_ref(site: Site, name: str) -> ProjectRef | None:
    p = site.project(name)
    if p is None:
        return None
    path, mine = Path(str(p.get("path", ""))), copies.folder_of(p)
    folder = site.project_data / name
    return ProjectRef(name, path, folder, (path / ".git").exists() and (mine / ".git").exists(),
                      lab.change_state(folder) if folder.is_dir() else "", folder=mine)


def idea_home(site: Site, slug: str, tab: str = "") -> str:
    """The registered project whose page is this idea's page, for /idea/<slug> ("" if none; PRODUCT.md
    11.2): an idea being built on a project is that project's page while it lasts. A finished one,
    and a finished app you registered, lead there too, unless a tab of their own is asked for (the
    report, the steps)."""
    if valid_proposal(site, f"{slug}.md") is None or valid_item(site, slug) is None:
        return ""
    st = site.state()
    i = find_idea(site, st, slug)
    if i is None or i.item_dir is None:
        return ""
    name = i.meta.get("project") or "" if i.meta.get("kind") == "repo" else ""
    if name and name in load_projects(site.projects_file):
        if not i.finished:
            b = active_build(site, st, name)
            return name if b is not None and b.slug == i.slug else ""
        return "" if tab else name
    return home_project(site, i.meta.get("home", "")) if i.finished and not tab else ""


def active_build(site: Site, st: dict, name: str) -> Idea | None:
    """The idea being built on this project now (the first, if there are two): while it lasts, the
    project's page is its page too, with its Proposal, Guide book, Progress and Files."""
    return next((i for i in load_ideas(site, st) if i.item_dir and not i.finished
                 and i.meta.get("kind") == "repo" and i.meta.get("project") == name), None)


def register_card(site: Site, i: Idea) -> str:
    """For a finished app you took home: make it one of your projects, with one click (part 5)."""
    home = i.meta.get("home", "") if i.finished else ""
    if not home or home_project(site, home) or not (Path(home) / ".git").exists():
        return ""
    return card("Make it one of your projects",
                "<p class=\"small\">Then it gets a page like your other projects: you ask for changes or report "
                "problems there. The app works on its own copy, and puts finished work in this folder when you "
                "press Update my folder. Its map and audits come along.</p>"
                f'<form method="post" action="{i.post}/register">{hidden(site)}'
                '<div class="buttons"><button class="btn ok">Register it</button></div></form>')


def register_app(site: Site, i: Idea) -> str:
    """Register a finished app's folder in projects.toml (`from_app`: the folder came from the app, so
    later versions go into it when you say), install its audit hooks, make the app's copy of it with
    its audits, and give it the map it was built with. Returns the project's name; raises EditError."""
    home = Path(i.meta["home"])
    if home_project(site, str(home)):
        raise EditError("It is registered already.")
    if not (home / ".git").exists():
        raise EditError(f"{home} isn't a git repository, so it can't be registered.")
    name = home.name
    if name in load_projects(site.projects_file):
        raise EditError(f"A project named {name} is registered already, at another folder. Rename one of the folders "
                        "first.")
    if "'" in str(home) or "\n" in str(home):
        raise EditError("Its folder's path has a character projects.toml can't hold here. Register it by hand.")
    key = name if re.fullmatch(r"[A-Za-z0-9_-]+", name) else json.dumps(name)
    text = site.projects_file.read_text(encoding="utf-8") if site.projects_file.exists() else ""
    new = (text.rstrip("\n") + "\n\n" + f"# Built here ({i.name}) and taken home; registered on {today()} from its "
           f"page.\n[projects.{key}]\npath = '{home}'\nextra_deny = []\nfrom_app = true\n")
    try:
        if tomllib.loads(new).get("projects", {}).get(name, {}).get("path") != str(home):
            raise ValueError("it didn't read back")
    except (tomllib.TOMLDecodeError, ValueError) as e:
        raise EditError(f"projects.toml couldn't take it ({e}). Nothing was changed.") from None
    write_text(site.projects_file, new)
    if (home / audits.AUDITS).is_dir():
        audits.run_script(home, "install-hooks")
    try:                                         # the app's copy now, so its page works at once
        view = site.project(name)
        copies.make(name, view, site.copies)
        copies.take_over_audits(name, view, site.copies)
    except (copies.CopyError, OSError):
        pass                                     # the next idle pass makes it, and says so if it can't
    built = i.item_dir / maps.MAP if i.item_dir else None
    folder = site.project_data / name
    if built is not None and built.exists() and not (folder / maps.MAP).exists():
        write_text(folder / maps.MAP, read_doc(built)[0])
        lab.keep_answered(folder)
    return name


def project_ideas(site: Site, st: dict, name: str, path: Path) -> list[Idea]:
    """The finished ideas behind this project's page (one page): the new app handed over to its folder
    and registered, and every idea finished on it since; in the Ideas page's order."""
    want = os.path.normcase(os.path.normpath(str(path)))
    out = []
    for i in load_ideas(site, st):
        home = i.meta.get("home", "")
        if i.finished and ((home and os.path.normcase(os.path.normpath(home)) == want)
                           or (i.meta.get("kind") == "repo" and i.meta.get("project") == name)):
            out.append(i)
    return out


PROJECT_TABS = (("conversation", "Conversation"), ("map", "Map"), ("requests", "Requests"), ("audits", "Audits"),
                ("rules", "Rules"))


def page_project(site: Site, name: str, tab: str = "", error: str = "", at: str = "", part: str = "",
                 mode: str = "", map_text: str | None = None, chat: str = "", status: int = 200,
                 note: str = "", priority: str = "") -> View | None:
    """A registered project's page (SPEC.md 5.8, part 5; 5.9; PRODUCT.md 10.6, 11): the conversation
    with its message box, the map (which you can change), the requests and the finished work waiting
    for your folder, the audits and the rules. A finished app handed over here shares this page with
    its idea; an idea being built on the project is this page while it lasts (active_build)."""
    st = site.state()
    p = project_ref(site, name)
    if p is None:
        return None
    b = active_build(site, st, name)
    if b is not None:
        return page_idea(site, b.slug, tab, error=error, note=note, priority=priority, status=status, chat=chat,
                         at=at, part=part, mode=mode, map_text=map_text)
    project = site.project(name)
    settle(site, p, project)
    tab = tab if tab in dict(PROJECT_TABS) else "conversation"
    reqs = projectwork.load(p.item_dir)
    results = projectwork.load_results(p.item_dir)
    built = project_ideas(site, st, name, p.folder)
    working = project_phase(site, st, name)
    ready = [b for b in results if b.get("state") == "ready"]
    waiting = [r for r in reqs if r.get("state") in projectwork.OPEN]
    setup = setup_of(site, name)
    setup_waits = setup is not None and setup.status == "PROPOSED"
    counts = {"requests": str(len(ready) + len(waiting)) if ready or waiting else "",
              "audits": "1" if setup_waits else ""}
    nav = "".join(f'<a href="?tab={k}"' + (' class="on" aria-current="page"' if k == tab else "") + f">{label}"
                  + (f"<small>{counts[k]}</small>" if counts.get(k) else "") + "</a>" for k, label in PROJECT_TABS)
    out = [project_hero(site, name, project, p), error_box(error)]
    if working:
        out.append('<div class="banner info">' + ("Claude is answering you right now." if working == "change" else
                                                  "Claude is doing your requests right now.")
                   + ' <a href="/activity">Details</a>. This page refreshes by itself.</div>')
    wide, rest = map_tab(site, p, at, part, mode, map_text) if tab == "map" and (p.item_dir / maps.MAP).exists() \
        else ("", "")
    out.append(f'<nav class="seg2" aria-label="This project">{nav}</nav>{wide}<div class="cols"><div>')
    if tab == "conversation":
        bubbles = "".join(build_bubbles(site, st, i) for i in built)    # how it was built, then what you asked
        msgs = conversation.project(p.item_dir, reqs, results) if p.item_dir.is_dir() else []
        bubbles += "".join(bubble(m, "") for m in msgs)
        out.append(f'<div class="chat">{bubbles}</div>' if bubbles else
                   card("", '<p class="muted">Nothing here yet. Write to Claude below: a change you want or a problem '
                            "you found, in your own words.</p>"))
        out.append(project_chat_card(site, p, chat))
    elif tab == "map":
        if (p.item_dir / maps.MAP).exists():
            out.append(rest)
        else:
            out.append(card("", '<p class="muted">No map yet. It is drawn from the project\'s audits once they are '
                                "current. You can still write to Claude on the Conversation tab.</p>"))
    elif tab == "requests":
        out.append(requests_tab(site, st, p, project, reqs, results))
    elif tab == "audits":
        out.append(project_audits_tab(site, p, project, note, priority))
    else:
        out.append(project_rules_tab(p, project))
    out.append('</div><div class="rail">')
    out.append(project_status_card(site, p, working, reqs, ready, setup_waits))
    out.append(manual_card(site, "project", name, f"/project/{quote(name)}"))
    out.append(project_cost_card(site, st, name, project, p, built))
    if built:
        out.append(card("", "".join(f'<p class="small" style="margin:0">Built here as <a href="{i.href}?tab=progress">'
                                    f"{esc(i.name)}</a>: its report and its steps.</p>" for i in built)))
    out.append("</div></div></div>")
    typing = tab == "map" or (tab == "conversation" and p.git)
    return View(name, "".join(out), "projects", status, refresh=0 if typing else 20 if working else 0)


def manual_place(site: Site, kind: str, name: str) -> tuple[Path, Path] | None:
    """(where the manual lives, the code it is written from) for a registered project ("project") or
    an idea's lab folder ("idea"), or None if there's no such thing or no code yet."""
    if kind == "project":
        project = site.project(name)
        if project is None:
            return None
        where, code = site.project_data / name, Path(project["path"])
    elif kind == "idea":
        where = valid_item(site, name)
        code = next((where / k for k in ("app", "repo") if (where / k).is_dir()), None) if where else None
        if where is None or code is None:
            return None
    else:
        return None
    return (where, code) if code.is_dir() else None


def manual_file(site: Site, kind: str, name: str) -> Path | None:
    """The manual page to show, if there is one: a registered project's, or one an idea's lab folder holds
    (the guide run writes one before any code exists)."""
    if kind == "project":
        where = site.project_data / name if site.project(name) is not None else None
    else:
        where = valid_item(site, name) if kind == "idea" else None
    page = where / manual.MANUAL if where else None
    return page if page and page.is_file() else None


def manual_view(site: Site, kind: str, name: str) -> str:
    """The manual in the page, above the guide book (the user's choice of 2026-12-14: a summary with
    pictures, and the guide book with the detail). It runs in a sandboxed frame under MANUAL_CSP."""
    if manual_file(site, kind, name) is None:
        return ""
    url = f"/manual/{kind}/{quote(name)}"
    return (f'<div class="manual-view"><iframe src="{url}" title="The manual" loading="lazy" '
            'sandbox="allow-popups allow-popups-to-escape-sandbox"></iframe>'
            f'<p class="small"><a href="{url}" target="_blank" rel="noopener">Open the manual in its own tab</a> · '
            "the guide book below has the detail, part by part.</p></div>")


def manual_card(site: Site, kind: str, name: str, here: str) -> str:
    """The app's manual (manual.py, NEXT-PLAN 4): open it, or ask for it to be written or refreshed.
    Written only when you ask, since a manual costs a run."""
    place = manual_place(site, kind, name)
    if place is None:
        return ""
    where, code = place
    url = f"/manual/{kind}/{quote(name)}"
    cost = site.config()["costs"].get("manual", 8)
    task = task_for(next_tasks(site, site.config(), site.state()), "manual", **{"project" if kind == "project" else "slug": name})
    info = manual.info(where)
    out = []
    if info:
        when = time.strftime("%d %b %Y", time.localtime(info["written"])).lstrip("0")
        since = ""
        if info["commit"] and (code / ".git").exists():
            n = lab.git(code, "rev-list", "--count", f"{info['commit']}..HEAD", check=False).stdout.decode().strip()
            since = (f"; the code has {n} commit{'s' if n != '1' else ''} since" if n.isdigit() and n != "0"
                     else "; the code hasn't changed since")
        out.append(f'<p><a class="btn main" href="{url}" target="_blank" rel="noopener">Open the manual</a></p>'
                   f'<p class="muted small">Written {esc(when)}{esc(since)}.</p>')
    else:
        out.append('<p class="small">A visual manual of how it works: a picture of the whole, the principles with '
                   "their formulas and examples, the science behind them, logic maps and its limits. Written from "
                   "its map and audits.</p>")
    if manual.asked(where):
        out.append('<p class="small"><b>Asked.</b> The next idle run that has room writes it.</p>')
        if task is not None:
            out.append(run_button(site, task, here))
        out.append(f'<form method="post" action="{url}">{hidden(site, back=here)}'
                   '<button class="btn sm" name="action" value="cancel">Cancel</button></form>')
    else:
        label = "Refresh it" if info else "Write the manual"
        out.append(f'<form method="post" action="{url}" class="do">{hidden(site, back=here)}'
                   f'<button class="btn" name="action" value="ask">{label}</button> '
                   f'<span class="muted small">about {cost:g}% of a 5-hour window</span></form>')
    return card("The manual", "".join(out))


def manual_action(site: Site, kind: str, name: str, form: dict) -> str | None:
    """Ask for a manual, or cancel the ask, under EDIT_LOCK. Returns the query string, None if unknown."""
    place = manual_place(site, kind, name)
    if place is None or form.get("action") not in ("ask", "cancel"):
        return None
    if form["action"] == "ask":
        manual.ask(place[0])
        return "done=manual_asked"
    manual.drop_ask(place[0])
    return "done=manual_cancelled"


def project_cost_card(site: Site, st: dict, name: str, project: dict, p: ProjectRef, built: list[Idea]) -> str:
    """What this project would have cost at API prices, for fun (the user's request of 2026-12-12):
    the ideas that built or changed it, its upkeep, Gemini's reviews and your chats in its folder."""
    ideas = {i.slug for i in built} | {i.item_dir.name for i in built if i.item_dir}
    folders = [f for f in (p.path, p.folder, project.get("original")) if f]
    c = costs.project_cost(st["runs"], name, folders, ideas, gemini.review_costs(site.lab, 0)["by_item"], site.chats)
    if not c["total"]:
        return ""
    lines = [("Building it, and the ideas that changed it", c["built"]),
             ("Gemini's reviews of its plans", c["reviews"]),
             ("Looking after it: audits, its map, your requests", c["kept"]),
             ("Your own chats with Claude Code in its folder", c["chats"])]
    rows = "".join(f'<tr><td>{label}</td><td class="num">{costs.dollars(d)}</td></tr>'
                   for label, d in lines if d)
    return card("If you had paid for it", f'<div class="cost">{costs.dollars(c["total"])}</div>'
                f'<div class="table"><table class="costs"><tbody>{rows}</tbody></table></div>'
                + (f'<p class="small">{c["runs"]} run{"s" if c["runs"] != 1 else ""} by the app.</p>' if c["runs"] else "")
                + '<p class="muted small">At API prices, token by token. Your subscription covers all of it: this is '
                'what the same work would cost bought one token at a time. <a href="/activity#cost">All costs</a></p>')


def settle(site: Site, p: ProjectRef, project: dict) -> None:
    """What your folder has now shows at once: finished work it took counts as delivered (git only)."""
    if p.item_dir.is_dir() and p.git:
        with EDIT_LOCK:
            projectwork.settle_results(p.name, project, p.item_dir)


def build_bubbles(site: Site, st: dict, i: Idea) -> str:
    """A finished idea's conversation, as its project's page shows it before what you asked since."""
    msgs = conversation.build(idea=i.idea, proposal=site.proposals / i.proposal.name, runs=[
        r for r in st["runs"] if costs.item_of(r) == i.slug], item_dir=i.item_dir, home=i.meta.get("home", ""))
    return "".join(bubble(m, f"lab/{i.slug}") for m in msgs)


def project_hero(site: Site, name: str, project: dict, p: ProjectRef, building: Idea | None = None) -> str:
    """The top of a project's page: its name, your folder (which the app only reads), and Open in VS
    Code for that folder; while an idea is built on it, that idea's name too. The coloured wrapper it
    opens is closed by the page."""
    ideas = load_ideas(site, site.state())
    motif, built = project_motif(site, name, project, ideas), project_built(project, ideas)
    tags = ["The app itself" if copies.is_app(project) else "Built here" if built else "Your code",
            f"privacy: {project['privacy']}" if project.get("privacy") else "", "being built" if building else "",
            "" if (p.folder / ".git").exists() else "not a git repository"]
    crumb = ' · <a href="/work">In development</a>' if building else ""
    now = (f"<p>Being built now: <b>{esc(building.name)}</b>" + (f". {esc(building.line)}" if building.line else "")
           + "</p>") if building else ""
    return (f'<div style="{drawings.cover_style(drawings.hue(motif, name))}">'
            f'<div class="hero">{drawings.svg(motif, "art m")}<div class="crumb"><a href="/projects">Projects</a>'
            f"{crumb}</div><h1>{esc(name)}</h1>{now}<p>{esc(str(p.folder))}</p>"
            + '<div class="tags">' + "".join(f"<span>{esc(t)}</span>" for t in tags if t) + "</div>"
            + f'<div class="acts"><a class="btn white" href="{esc(vscode_link(str(p.folder)))}">Open in VS Code</a></div>'
            + "</div>")


def project_status_card(site: Site, p: ProjectRef, working: str, reqs: list[dict], ready: list[dict],
                        setup_waits: bool = False) -> str:
    """The top of the rail: what waits, and for whom."""
    lines = []
    if working:
        lines.append("Claude is working on it right now.")
    stuck = copies.problem(site.project_data, p.name)
    if stuck:
        lines.append(f"The app's copy is stuck: {esc(stuck)}.")
    if setup_waits:
        lines.append('Audit units wait for your OK: <a href="?tab=audits">Audits</a>.')
    if p.change == "asks":
        lines.append('Claude asks you first: <a href="?tab=conversation#chat">answer it</a>.')
    elif p.change == "review":
        lines.append("Claude answers your message in the next idle run.")
    n = sum(r.get("state") in projectwork.OPEN for r in reqs)
    if n:
        lines.append(f"{n} request{'s' if n != 1 else ''} to do, by the next idle runs.")
    if ready:
        lines.append('Finished work waits for your folder: <a href="?tab=requests">Requests</a>.')
    failed = sum(r.get("state") == "failed" for r in reqs)
    if failed:
        lines.append(f'{failed} request{"s" if failed != 1 else ""} couldn\'t be done: <a href="?tab=requests">see why</a>.')
    if not (p.folder / ".git").exists():
        lines.append("Your folder isn't a git repository, so the app can't make its copy of it. Run "
                     "<code>git init</code> there and commit to change that.")
    elif not p.git:
        lines.append("The app makes its copy of your folder in the next idle pass. Then you can write to Claude here.")
    lines.append('<span class="muted small">The app works on its own copy and never changes your folder.</span>')
    return card("Now", "".join(f"<p>{x}</p>" for x in lines))


def project_chat_card(site: Site, p: ProjectRef, text: str = "") -> str:
    """The message box on a project's page (PRODUCT.md 10.6): a change you want or a problem you found,
    in plain words, with files. Claude says what it understood; a small one becomes a request, a bigger
    one a short proposal with Approve and Not now, an unclear one a question with its readings as
    buttons."""
    if not p.git:
        return ""
    folder = p.item_dir
    if project_phase(site, site.state(), p.name) == "change":
        return ('<p class="muted small" id="chat">Claude is answering your message right now. You can write again '
                "once it has.</p>")
    change = folder / lab.CHANGE
    ctext = read_doc(change)[0] if change.exists() else ""
    offer = projectwork.pending_offer(folder) if p.change == "asks" else None
    looks = projectwork.looks_state(folder) if p.change == "asks" else ""
    top = ""
    if looks == "draw":
        note = ("You asked for a new look. Claude draws three looks of the app's real screens next, every screen with "
                "a UI of its own on a page of its own, and you pick one here: your pick approves the new look. Or "
                "reply below, or say not now.")
        top = ('<p><b>Three looks are drawn next.</b></p><div class="stack options">'
               '<button class="btn" name="action" value="notnow">Not now</button></div>')
        buttons = '<button class="btn" name="action" value="send">Reply</button>'
    elif looks == "pick":
        note = ("Pick the look you like: your pick approves the new look, which is then planned and built like any "
                "idea, changing only how the app looks. To change or mix in something, write it in the box before "
                "you pick. Or reply to ask for other looks, or say not now.")
        top = project_looks_picker(folder, p.name)
        buttons = '<button class="btn" name="action" value="send">Reply</button>'
    elif offer:
        note = ("Claude finds this bigger than a small request, and offers the short proposal above. Approve makes "
                "it approved work about this project, planned and built like any idea, with this conversation as its "
                "notes. Or reply to make it smaller, or say not now.")
        top = (f'<div class="md">{md("**" + offer.get("title", "") + "**  " + chr(10) + offer.get("cost", ""), "")}</div>'
               '<div class="stack options"><button class="btn ok" name="action" value="approve">Approve</button>'
               '<button class="btn" name="action" value="notnow">Not now</button></div>'
               '<p class="small muted">Or reply below.</p>')
        buttons = '<button class="btn" name="action" value="send">Reply</button>'
    elif p.change == "asks":
        offered = lab.options(lab.last_answer(folder))
        note = "Claude asks you first (its answer is above). Pick one of its options, or reply in your own words."
        picks = "".join(f'<button class="btn{" ok" if n == 1 else ""}" name="action" value="option-{n}">{esc(o)}</button>'
                        for n, o in enumerate(offered, 1))
        top = f'<div class="stack options">{picks}</div><p class="small muted">Or reply below.</p>' if picks else ""
        buttons = ('<button class="btn" name="action" value="send">Reply</button>'
                   '<button class="btn warn" name="action" value="drop">Drop my request</button>')
    elif p.change == "review":
        note = "Claude answers your message in the next idle run. You can add to what you said meanwhile."
        buttons = ('<button class="btn ok" name="action" value="send">Send</button>'
                   '<button class="btn warn" name="action" value="drop">Drop my request</button>')
    else:
        note = ("Ask for a change, or tell Claude about a problem, in your own words, in Turkish or English, with "
                "files such as a screenshot. Claude says what it understood first. A small one is done by itself in "
                "the app's copy of the project and waits on the Requests tab, for your folder or to be discarded; "
                "a bigger one comes back as a short proposal for you to approve; an unclear one gets a question.")
        buttons = '<button class="btn ok" name="action" value="send">Send</button>'
    return composer(site, f"{p.post}/chat", ctext, text, top, note, buttons, p.change == "")


def project_chat_action(site: Site, p: ProjectRef, form: dict, files: list) -> str:
    """A message from a project's box, one of Claude's options, Drop, Approve or Not now, under
    EDIT_LOCK. Returns the notice key, or raises EditError (or AttachError for files)."""
    folder, action = p.item_dir, form.get("action", "send")
    if not p.git:
        raise EditError("This project isn't a git repository, so requests can't come back to it.")
    if project_phase(site, site.state(), p.name) == "change":
        raise EditError("Claude is answering your message right now. Write again once it has; your message is kept.")
    change = folder / lab.CHANGE
    fresh = form.get("h") == text_hash(read_doc(change)[0] if change.exists() else "")
    uploads = [(f, d) for field_, f, d in files if field_ == "files" and f]
    if action != "send" and uploads:
        raise EditError("Files go with a message: press Send or Reply to send them.")
    if action == "look" or (action == "notnow" and projectwork.looks_state(folder)):
        if not projectwork.looks_state(folder) or not fresh:
            raise EditError("Claude's answer changed after you opened this page. Read it again.")
        if action == "notnow":
            projectwork.not_now(folder)
            return "request_not_now"
        offered = [n for n, page in enumerate(shots.LOOK_PAGES, 1) if (folder / shots.DESIGN_DIR / page).is_file()]
        picks, said = ticked_looks(form, offered)
        if not picks:
            raise EditError("Tick one of the looks first, or several to combine them.")
        try:
            projectwork.pick_look(folder, p.name, picks, form.get("text", "").strip(), site.proposals, today(), said)
        except ValueError:
            raise EditError("Tick one of the looks first, or several to combine them.") from None
        return "look_picked"
    if action in ("approve", "notnow"):
        if projectwork.pending_offer(folder) is None or not fresh:
            raise EditError("Claude's answer changed after you opened this page. Read it again.")
        if action == "notnow":
            projectwork.not_now(folder)
            return "request_not_now"
        projectwork.approve_offer(folder, p.name, site.proposals, today())
        return "request_approved"
    if action.startswith("option-") or action == "drop":
        folder.mkdir(parents=True, exist_ok=True)
        rec = lab.change_record(folder)
        rec.pop("offer", None)
        lab.save_change_record(folder, rec)
        if action == "drop":
            if lab.change_state(folder) == "":
                raise EditError("There is no request of yours waiting.")
            lab.drop_change(folder)
            return "request_dropped"
        if lab.change_state(folder) != "asks" or not fresh:
            raise EditError("Claude's answer changed after you opened this page. Read it again; your message is kept.")
        try:
            n = int(action[len("option-"):])
        except ValueError:
            raise EditError("Unknown action.") from None
        if not lab.choose_option(folder, n, today(), form.get("text", "").strip()):
            raise EditError("That option isn't offered any more. Read Claude's answer again.")
        return "change_chosen_project"
    if action != "send":
        raise EditError("Unknown action.")
    text = form.get("text", "").replace("\r\n", "\n").strip()
    if not text:
        raise EditError("Write your message first" + (": say what the files are for." if uploads else "."))
    if len(text) > MAX_TEXT:
        raise EditError(f"That's longer than {MAX_TEXT} characters. Shorten it, or attach it as a file.")
    if lab.change_state(folder) == "asks" and not fresh:
        raise EditError("Claude's answer changed after you opened this page. Read it again; your message is kept.")
    folder.mkdir(parents=True, exist_ok=True)
    names = attachments.add_files(folder / ATTACH, uploads, text, today()) if uploads else []
    rec = lab.change_record(folder)
    if rec.pop("offer", None) is not None:       # a reply to the proposal: Claude answers it again
        lab.save_change_record(folder, rec)
    lab.wish(folder, text, names, today())
    return "request_sent"


REQUEST_STATES = {"waiting": "waiting for the next idle run", "working": "being done right now",
                  "ready": "done: waiting for your folder", "failed": "couldn't be done",
                  "delivered": "in your folder", "discarded": "discarded"}


def requests_tab(site: Site, st: dict, p: ProjectRef, project: dict, reqs: list[dict], results: list[dict]) -> str:
    """What you asked for and what came of it (part 5; SPEC.md 5.9): the finished work waiting in the
    app's copy for your folder, with Leave it out and the hand-over button; the requests still to do;
    those that couldn't be done; and what's settled."""
    out = []
    by_id = {int(r.get("id", 0)): r for r in reqs}
    folder = p.item_dir

    def report(rid: int) -> str:
        f = folder / projectwork.REPORTS / f"{rid}.md"
        return (f'<details><summary>The report of request {rid}</summary><div class="md">'
                f'{md(read_doc(f)[0], "")}</div></details>' if f.exists() else "")

    def form(action: str, label: str, cls: str = "btn", **values) -> str:
        return (f'<form method="post" action="{p.post}/requests" style="display:inline">'
                f'{hidden(site, action=action, **{k: str(v) for k, v in values.items()})}'
                f'<button class="{cls}">{esc(label)}</button></form>')

    ready = [x for x in results if x.get("state") == "ready"]
    for b in ready:
        held = [by_id[int(x)] for x in b.get("requests") or [] if int(x) in by_id]
        what = ("".join(f"<li><b>Request {r['id']}</b>: {esc(r.get('understood') or '')}"
                        + (' <span class="badge s-ok">tested</span>' if r.get("tested") else
                           ' <span class="badge s-blocked">not tested here</span>') + "</li>" for r in held)
                if held else f'<li>{esc(b.get("title", ""))}: <a href="/idea/{quote(b.get("slug", ""))}?tab=progress">'
                             "its report</a></li>")
        files = b.get("files") or []
        out.append(card(esc(b.get("title", "")[:80]) or "Finished work",
                        f'<ul class="plain">{what}</ul>'
                        + (f'<p class="small muted">Changes {len(files)} file{"s" if len(files) != 1 else ""}: '
                           + esc(", ".join(files[:12])) + (" and more" if len(files) > 12 else "") + "</p>" if files else "")
                        + "".join(report(r["id"]) for r in held)
                        + '<div class="buttons">' + form("leave-out", "Leave it out", "btn warn", result=b["id"])
                        + "</div>"))
    if ready:
        out.append(handover_card(site, p, project))
    if copies.is_app(project):
        rb = rollback_card(site, p)
        if rb:
            out.append(rb)
    todo = [r for r in reqs if r.get("state") in projectwork.OPEN]
    if todo:
        key = f"requests:{p.name}:{projectwork.batch_key(todo[:1])}"
        stuck = st["attempts"].get(key, 0) >= site.config()["runs"]["max_attempts"]
        rows = "".join(f"<li><b>Request {r['id']}</b>: {esc(r.get('understood') or '')} "
                       f'<span class="muted small">({REQUEST_STATES.get(r.get("state"), "")}'
                       + (f", about {float(r['size']):g}% of a window" if r.get("size") else "") + ")</span> "
                       + (form("discard", "Discard", "btn sm warn", request=r["id"]) if r.get("state") == "waiting" else "")
                       + "</li>" for r in todo)
        out.append(card("To do", f'<ul class="plain">{rows}</ul>'
                        + ('<p class="small">The run on these failed twice; the logs say why. Try again, or discard '
                           "them.</p>" + form("again", "Try again", "btn", request=todo[0]["id"]) if stuck else
                           '<p class="small muted">Done in a fresh copy of the project, like a build step: a test that '
                           "shows it, the fix, the tests. Then they wait here for your folder.</p>")))
    failed = [r for r in reqs if r.get("state") == "failed"]
    if failed:
        out.append(card("Couldn't be done", "".join(
            f'<div class="small"><p><b>Request {r["id"]}</b>: {esc(r.get("understood") or "")}<br>'
            f'<span class="muted">{esc(r.get("note") or "")}</span></p>{report(int(r["id"]))}'
            f'<div class="buttons">{form("again", "Try again", "btn", request=r["id"])}'
            f'{form("discard", "Discard", "btn warn", request=r["id"])}</div></div>' for r in failed)))
    settled = sorted([r for r in reqs if r.get("state") in ("delivered", "discarded")],
                     key=lambda r: -float(r.get("delivered") or r.get("discarded") or r.get("at") or 0))[:15]
    ideas = [b for b in results if b.get("from") == "idea" and b.get("state") != "ready"]
    if settled or ideas:
        rows = [f"<li>Request {r['id']}: {esc(r.get('understood') or '')} "
                f'<span class="muted small">({REQUEST_STATES.get(r.get("state"), "")})</span></li>' for r in settled]
        rows += [f"<li>{esc(b.get('title', ''))} "
                 f'<span class="muted small">({"in your folder" if b.get("state") == "delivered" else "left out"})'
                 + (" · " + esc("; ".join(b["map_conflicts"][:3])) if b.get("map_conflicts") else "")
                 + "</span></li>" for b in ideas]
        out.append(card("Done", f'<ul class="plain">{"".join(rows)}</ul>'))
    if not out:
        out.append(card("", '<p class="muted">No requests yet. Write to Claude on the Conversation tab, or change the '
                            "map: a small change or fix is done by itself in the app's copy, and waits here for your "
                            "folder.</p>"))
    return "".join(out)


def rollback_card(site: Site, p: ProjectRef) -> str:
    """Return _claude to the commit saved before its last self-update (NEXT-PLAN 7)."""
    info = copies.rollback_info(site.state_dir / "self_rollback.json")
    if not info:
        return ""
    when = local(info.get("at"), "%d %b %H:%M")
    short = str(info.get("commit", ""))[:10]
    return card("Previous version",
                f'<p class="small">Before the update on {esc(when)}, the idea thinkerer was at commit '
                f'<code>{esc(short)}</code>. If anything broke, return to it and restart.</p>'
                f'<form method="post" action="{p.post}/deliver">{hidden(site, action="rollback")}'
                '<div class="buttons"><button class="btn warn">Return to previous version</button></div></form>')


def handover_card(site: Site, p: ProjectRef, project: dict) -> str:
    """Put it in a new folder, the first time, or Update my folder, for a folder that came from the app
    (PRODUCT.md 11.2; copies.deliver_new, deliver_update)."""
    action = f'<form method="post" action="{p.post}/deliver">'
    if copies.is_app(project):
        return card("Update the idea thinkerer",
                    f"<p class=\"small\">Updates <code>{esc(str(p.folder))}</code> to this version and restarts the "
                    "web UI. The previous commit is saved so you can return to it here if anything breaks. "
                    "If you have uncommitted changes, commit them first.</p>"
                    + action + hidden(site, action="update")
                    + '<div class="buttons"><button class="btn ok">Update my folder (and restart)</button></div></form>')
    if project.get("from_app"):
        return card("Put it in your folder",
                    f"<p class=\"small\">Updates <code>{esc(str(p.folder))}</code> to this version. It's a git commit "
                    "there, so the old version stays in git, and files git ignores (a database, your config) stay as "
                    "they are. If you have changes there you haven't committed, commit them first.</p>"
                    + action + hidden(site, action="update")
                    + '<div class="buttons"><button class="btn ok">Update my folder</button></div></form>')
    return card("Put it in your folder",
                f"<p class=\"small\">Your folder <code>{esc(str(p.folder))}</code> is never changed: it stays as the old "
                "version. The work goes to a new folder, which from then on is this project's folder. The app "
                "refreshes its copy from it, and later work goes into it when you press Update my folder.</p>"
                "<p class=\"small muted\">If you still change your old folder by hand, switch to the new one after "
                "this; otherwise the two drift apart.</p>"
                + action + hidden(site, action="new")
                + '<label for="dest">The new folder</label>'
                f'<input id="dest" name="dest" value="{esc(str(copies.suggested_folder(p.name, project)))}">'
                '<div class="buttons"><button class="btn ok">Put it in a new folder</button></div></form>')


def deliver(site: Site, p: ProjectRef, form: dict) -> str:
    """The hand-over button, under EDIT_LOCK. Returns the notice key, or raises EditError."""
    project = site.project(p.name)
    if project_phase(site, site.state(), p.name):
        raise EditError("Claude is working on this project right now. Press again once it has finished.")
    rb_file = site.state_dir / "self_rollback.json"
    if form.get("action") == "rollback":
        if not copies.is_app(project):
            raise EditError("Rollback is only for the idea thinkerer itself.")
        try:
            copies.rollback_app(p.folder, rb_file)
        except copies.CopyError as e:
            raise EditError(f"Nothing was changed: {e}.") from None
        if site.restart:
            site.restart()
        return "rolled_back_self"
    if not projectwork.ready(p.item_dir):
        raise EditError("Nothing waits for your folder.")
    try:
        if form.get("action") == "new":
            copies.deliver_new(p.name, project, Path(form.get("dest", "").strip().strip('"')), site.projects_file,
                               site.copies)
            note = "delivered_new"
        elif form.get("action") == "update":
            copies.deliver_update(p.name, project, site.copies, rollback_file=rb_file)
            note = "delivered_self" if copies.is_app(project) else "delivered_update"
        else:
            raise EditError("Unknown action.")
    except copies.CopyError as e:
        raise EditError(f"Nothing was changed: {e}.") from None
    projectwork.settle_results(p.name, site.project(p.name), p.item_dir)
    for item_dir in site.lab.glob("*/"):                  # its finished builds keep their records only
        item = read_json(item_dir / "item.json", {})
        if isinstance(item, dict) and item.get("project") == p.name:
            lab.tidy(item_dir)
    if note == "delivered_self" and site.restart:
        site.restart()
    return note


def request_action(site: Site, p: ProjectRef, form: dict) -> str:
    """Discard a request, leave out finished work, or try a failed request again, under EDIT_LOCK.
    Returns the notice key, or raises EditError."""
    project = site.project(p.name)
    action = form.get("action", "")
    try:
        n = int(form.get("result") or form.get("request") or "0")
    except ValueError:
        raise EditError("Unknown request.") from None
    if action == "leave-out":
        if project_phase(site, site.state(), p.name):
            raise EditError("Claude is working on this project right now. Try again once it has finished.")
        why = projectwork.leave_out(p.item_dir, project, n)
        if why:
            raise EditError(f"It was kept: {why}.")
        return "result_left_out"
    r = projectwork.find(projectwork.load(p.item_dir), n)
    if r is None:
        raise EditError("That request isn't there any more.")
    if action == "again":
        if project_phase(site, site.state(), p.name) == "requests":
            raise EditError("A run is doing your requests right now. Try again once it has finished.")
        if not projectwork.try_again(p.item_dir, n):
            raise EditError("That request can't be tried again.")
        return "request_again"
    if action == "discard":
        if r.get("state") not in ("waiting", "failed"):
            raise EditError("Only a request still waiting, or one that couldn't be done, can be discarded here; one "
                            "done is left out with its finished work.")
        projectwork.discard(p.item_dir, n)
        return "request_discarded"
    raise EditError("Unknown action.")


def setup_of(site: Site, name: str):
    """The audit-setup proposal about a registered project, if there is one (tasks.SETUP_KIND)."""
    return next((s for s in load_proposals(site.proposals) if s.kind == SETUP_KIND and s.project == name), None)


def setup_project(site: Site, proposal) -> str:
    """The registered project an audit-setup proposal is about ("" if it isn't one, or the project
    isn't registered any more): its decision lives on that project's Audits tab."""
    if proposal is None or proposal.kind != SETUP_KIND or not proposal.project:
        return ""
    return proposal.project if proposal.project in load_projects(site.projects_file) else ""


SETUP_STATES = {"PROPOSED": "Claude proposes these audit units. Approve them, change them, or say no.",
                "REVISE": "Being revised from your notes. It comes back here for your decision.",
                "REJECTED": "You said no audits for this project. Move it back to waiting to decide again.",
                "APPROVED": "Approved. The next run writes the first audits, then checks each against the code."}


def setup_card(site: Site, setup, note: str = "", priority: str = "") -> str:
    """On a project's Audits tab (the user's request of 2026-12-11): the audit units Claude proposes,
    what stays out, what to check, and your decision, here rather than among your ideas."""
    path = site.proposals / setup.name
    text = read_doc(path)[0] if path.exists() else ""
    i = idea_of(site, site.state(), setup)
    sections = dict(lab.md_sections(text))
    notes = re.sub(r"^\(For the user:.*\)\s*$", "", conversation.section(text, "Your notes"), flags=re.MULTILINE)
    notes = re.sub(r"^Suggestions to check:\s*$", "", notes, flags=re.MULTILINE).strip()
    shown = [("The units", sections.get("Audit units", "")), ("Left out", sections.get("Left out", "")),
             ("Things to check", notes)]
    body = (f'<p class="small">{SETUP_STATES.get(setup.status, "")}</p>'
            + (f'<div class="md">{md(sections.get("What it is", ""), "")}</div>' if sections.get("What it is") else "")
            + "".join(f'<h3>{h}</h3><div class="md">{md(t, "")}</div>' for h, t in shown if t.strip())
            + f'<details><summary>The whole proposal</summary><div class="md">{md(text, "")}</div></details>')
    form = "" if setup.status == "APPROVED" else decision_form(site, i, text, note, priority)
    return card("Audit units for this project", body + form)


def project_audits_tab(site: Site, p: ProjectRef, project: dict, note: str = "", priority: str = "") -> str:
    """The project's audits: each unit, whether it's current and when it was last checked against the
    code; folders that have grown into units of their own, which you can add (part 5); and, before
    there are any, the audit units Claude proposes, with your decision."""
    units = audits.read_units(p.path) if (p.path / audits.AUDITS).is_dir() else []
    intake_file = p.item_dir / "INTAKE.md"
    intake_card = (card("How it runs and tests", f'<div class="md">{md(read_doc(intake_file)[0], "")}</div>')
                   if intake_file.is_file() else "")
    setup = setup_of(site, p.name)
    if not units:
        if setup is not None:
            return intake_card + setup_card(site, setup, note, priority)
        return intake_card + card("", '<p class="muted">No audits yet. Idle runs propose audit units first, here; once you approve '
                                  "them, the first audits are written.</p>")
    rows = "".join(f"<li><code>{esc(u.scope)}</code> "
                   + ('<span class="badge s-blocked">out of date</span>' if u.stale else
                      '<span class="badge s-ok">current</span>')
                   + (' <span class="muted small">checked against the code</span>' if u.verified else
                      ' <span class="muted small">not checked against the code yet</span>') + "</li>" for u in units)
    check = (f'<p class="small">Asked: the next idle runs check every audit whose code changed since its last '
             f'check, one audit per run.</p>' if projectwork.check_asked(p.item_dir) else
             f'<form method="post" action="{p.post}/audits" class="do">{hidden(site, action="check")}'
             '<button class="btn">Check the audits now</button> <span class="muted small">without waiting the usual '
             "30 days; about 3% of a window per audit whose code changed</span></form>")
    out = [card(f"{len(units)} audits", f'<ul class="plain">{rows}</ul><p class="small muted">Idle runs refresh the '
                                        "ones out of date and check each against its code now and then.</p>" + check)]
    grown = growing_folders(p)
    if grown:
        asked = set(projectwork.added_units(p.item_dir))
        items = "".join(f"<li><code>{esc(s)}</code> "
                        + ('<span class="muted small">added: its audit is written by the next refresh</span>'
                           if s in asked else
                           f'<form method="post" action="{p.post}/audits" style="display:inline">'
                           f'{hidden(site, unit=s)}<button class="btn sm">Add it</button></form>') + "</li>"
                        for s in grown)
        out.append(card("Grown into units of their own", f'<ul class="plain">{items}</ul><p class="small muted">These '
                        "folders now hold at least two code files and about 300 lines, the rule for a unit of its own. "
                        "Adding one has the next refresh write its audit.</p>"))
    return "".join(out)


def growing_folders(p: ProjectRef) -> list[str]:
    """Folders the unit rule now gives that no audit covers yet (audits.units_by_rule), for a
    project whose units you approved. Free: git ls-files only."""
    have = {u.scope for u in audits.read_units(p.path)}
    if not have or not p.git:
        return []
    files = audits.code_files(p.path)

    def under(scope: str) -> set[str]:
        return {f for f in files if not scope or f == scope or f.startswith(scope + "/")}

    out = []
    for s in audits.units_by_rule(files):
        if s in have:
            continue
        holder = max((h for h in have if not h or s.startswith(h + "/")), key=len, default=None)
        if holder is not None and under(holder) == under(s):
            continue                       # the same code as the unit that holds it: nothing new
        inside = [h for h in have if h.startswith(s + "/")]
        if inside and all(any(f.startswith(h + "/") or f == h or fnmatch.fnmatchcase(f, h) for h in inside)
                          for f in under(s)):
            continue                       # a parent whose code the units inside it already cover (2026-12-17)
        out.append(s)
    return out[:12]


_GROWN: dict[str, tuple[float, list[str]]] = {}


def growing_folders_cached(p: ProjectRef, ttl: float = 300) -> list[str]:
    """growing_folders, kept for five minutes: Needs you asks it for every project on each refresh."""
    hit = _GROWN.get(p.name)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    found = growing_folders(p)
    _GROWN[p.name] = (time.time(), found)
    return found


def project_rules_tab(p: ProjectRef, project: dict) -> str:
    """The rules every run on the project works under, read-only: they come from projects.toml and the
    project's own .claude\\settings.json."""
    deny = lab.project_deny_rules(project)
    eff = rules.effective(project, None, deny)
    rows = "".join(f"<div><dt>{esc(rules.LABELS[k])}</dt><dd>{esc(rules.describe(k, eff))}</dd></div>"
                   for k in rules.KINDS)
    return card("Rules for runs on it", f'<dl class="fields">{rows}</dl>'
                + (f'<details><summary>{len(deny)} files and folders no run reads</summary><ul class="plain small">'
                   + "".join(f"<li><code>{esc(d)}</code></li>" for d in deny[:60]) + "</ul></details>" if deny else "")
                + '<p class="small muted">From <code>projects.toml</code> and the project\'s own '
                  "<code>.claude\\settings.json</code>. A strict project never gets the open internet, and its "
                  "requests never go to Gemini.</p>")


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
    """A file /raw/ may send as it is: one you attached, or a picture of a planned look (of a lab item,
    or drawn for a project's look request: projects\\ is otherwise not browsable)."""
    bits = [p for p in rel.replace("\\", "/").split("/") if p]
    if len(bits) == 4 and bits[0] == "projects" and bits[2] == shots.DESIGN_DIR and shots.is_picture(bits[3]) \
            and re.fullmatch(r"[\w.\-]+", bits[1]) and not bits[1].startswith("."):
        path = (site.root / "projects" / bits[1] / shots.DESIGN_DIR / bits[3]).resolve()
        return path if path.is_file() and path.is_relative_to((site.root / "projects").resolve()) else None
    path = resolve_file(site, rel)
    if path is None or not path.is_file():
        return None
    parts = path.relative_to(site.root.resolve()).parts
    if len(parts) >= 4 and (parts[:2] == ("ideas", ATTACH) or (parts[0] == "lab" and parts[2] == ATTACH)):
        return path
    if len(parts) == 4 and parts[0] == "lab" and parts[2] == shots.DESIGN_DIR and shots.is_picture(parts[3]):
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
            state = (' <span class="badge s-revise">waiting for Claude\'s answer</span>' if name in pending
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
    applying = place.item_dir is not None and running_phase(site, site.state(), place.item_dir.name) == "change"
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
    """The window size for the day or the night (form "period"), where the week ends, "Right now" on or
    off, or the night hours. Returns the query for the page it goes back to, or None for a key that
    doesn't exist. A change that raises the limits in effect now starts a pass, for a build waiting on them."""
    key, night = form.get("key"), form.get("period") == "night"
    prefix = "night_" if night else ""
    before = site.config()["quota"]
    with EDIT_LOCK:
        s = settings(site)
        if key == "own_window_cap":
            cap = cap_value(form.get("value", ""))
            if cap is None:
                return "err=budget"
            s[prefix + "own_window_cap"] = cap
            done = f"{prefix}cap"
        elif key == "weekly_ceiling":                               # one choice for day and night
            top = week_value(form.get("value", ""))
            if top is None:
                return "err=budget"
            s["weekly_ceiling"] = top
            done = "top"
        elif key == "right_now":
            cap, top = cap_value(form.get("cap", "")), week_value(form.get("week", ""))
            if cap is None or top is None:
                return "err=budget"
            until = None
            if form.get("reset") == "1":
                reading = site.state()["reading"]
                seven = reading.seven_day if reading else None
                if not (seven and seven.resets_at > time.time()):
                    return "err=no_week"
                until = seven.resets_at
            s["right_now"] = {"own_window_cap": cap, "weekly_ceiling": top,
                              "weekly_pace": form.get("nopace") != "1", "until": until}
            done = "right_now_on"
        elif key == "right_now_off":
            s.pop("right_now", None)
            done = "right_now_off"
        elif key in ("player_limit", "player_right_now", "player_right_now_off"):
            player = form.get("player", "")
            if player not in PLAYERS:
                return "err=budget"
            players = s["players"] if isinstance(s.get("players"), dict) else {}
            own = players[player] if isinstance(players.get(player), dict) else {}
            if key == "player_limit":
                field = form.get("field", "")
                value = (cap_value if field == "five_hour_cap" else week_value if field == "weekly_ceiling"
                         else lambda _: None)(form.get("value", ""))
                if value is None:
                    return "err=budget"
                own[field] = value
                done = "player_limit"
            elif key == "player_right_now":                # "Use its whole week", until its weekly reset
                week = (gemini.group_of(site.gemini.get(), player) or {}).get("weekly") or {}
                if not (week.get("started") and float(week.get("resets_at") or 0) > time.time()):
                    return "err=no_player_week"
                own["right_now"] = {"five_hour_cap": 100, "weekly_ceiling": WHOLE_WEEK_CEILING,
                                    "weekly_pace": False, "until": float(week["resets_at"])}
                done = "player_right_now_on"
            else:
                own.pop("right_now", None)
                done = "player_right_now_off"
            players[player] = own
            s["players"] = players
        elif key == "night_hours":
            start, end = form.get("start", ""), form.get("end", "")
            if not (HHMM.match(start) and HHMM.match(end)) or start == end:
                return "err=night_hours"
            s["night_start"], s["night_end"] = start, end
            done = "night_hours"
        else:
            return None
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
    """"Plan it now" right after approving: one manual run of what comes first, if it's next: Claude's
    opinion of what a new app becomes (NEXT-PLAN 4b), or the plan."""
    with EDIT_LOCK:
        st = site.state()
        if busy(site, st):
            return False
        task = task_for(next_tasks(site, site.config(), st), "execute", proposal=name)
        if not task or task.data["phase"] not in ("form", "plan"):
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

    def send_bytes(self, status: int, data: bytes, ctype: str, extra: dict | None = None, csp: str = CSP) -> None:
        self.send_response(status)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", csp)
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
        page = banana.wear(render(site, view, here, notice=query.get("done", ""), error=error))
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
        pages = {"/": page_home, "/ideas": page_ideas, "/work": page_work,
                 "/projects": page_projects, "/activity": page_activity, "/settings": page_settings}
        if path in pages:
            return self.send_view(site, pages[path](site), path, query)
        if path == "/profile":                                 # the old Profile tab is part of Settings now
            return self.redirect("/settings#you")
        if path == "/proposals":                               # proposals are on the Ideas page now
            return self.redirect("/ideas")
        m = re.fullmatch(r"/(proposals|work)/([^/]+?)(\.md)?", path)   # one page per idea now (PRODUCT.md 4)
        if m and (m.group(1) == "proposals") == bool(m.group(3)):
            rest = {k: v for k, v in query.items() if k in ("done", "err")}
            return self.redirect(f"/idea/{quote(m.group(2))}" + (f"?{urlencode(rest)}" if rest else ""))
        m = re.fullmatch(r"/idea/([^/]+)", path)
        if m:
            home = idea_home(site, m.group(1), query.get("tab", ""))
            if home:                     # an app and the work on it are one page: its project's (PRODUCT.md 11.2)
                rest = {k: v for k, v in query.items() if k in ("tab", "in", "part", "edit", "done", "err")}
                return self.redirect(f"/project/{quote(home)}" + (f"?{urlencode(rest)}" if rest else ""))
            setup = valid_proposal(site, f"{m.group(1)}.md")
            home = setup_project(site, parse_proposal(setup.name, read_doc(setup)[0])) if setup else ""
            if home:                     # a project's audit setup is decided on its Audits tab
                return self.redirect(f"/project/{quote(home)}?tab=audits")
            return self.send_view(site, page_idea(site, m.group(1), query.get("tab", ""), at=query.get("in", ""),
                                                  part=query.get("part", ""), mode=query.get("edit", "")), path, query)
        m = re.fullmatch(r"/project/([^/]+)", path)
        if m:
            return self.send_view(site, page_project(site, unquote(m.group(1)), query.get("tab", ""),
                                                     at=query.get("in", ""), part=query.get("part", ""),
                                                     mode=query.get("edit", "")), path, query)
        m = re.fullmatch(r"/manual/(project|idea)/([^/]+)", path)
        if m:
            page = manual_file(site, m.group(1), unquote(m.group(2)))
            if page is None:
                return self.send_view(site, None, path)
            return self.send_bytes(200, page.read_bytes(), "text/html; charset=utf-8", csp=MANUAL_CSP)
        if path == "/static/live.js":
            return self.send_bytes(200, LIVE_JS.encode("utf-8"), "text/javascript; charset=utf-8")
        if path == "/static/map.js":
            return self.send_bytes(200, MAP_JS.encode("utf-8"), "text/javascript; charset=utf-8")
        if path.startswith("/static/home/"):                  # Home's looks, compiled from runner\web
            js = homelooks.script_file(path[len("/static/home/"):])
            if js is None:
                return self.send_view(site, None, path)
            return self.send_bytes(200, js.read_bytes(), "text/javascript; charset=utf-8")
        m = re.fullmatch(r"/live/([a-z]+)", path)
        if m and m.group(1) in LIVE:
            here = query.get("here", "/")
            here = here if here.startswith("/") and not here.startswith("//") else "/"
            return self.send_bytes(200, LIVE[m.group(1)](site, here).encode("utf-8"), "text/html; charset=utf-8")
        m = re.fullmatch(r"/work/([^/]+)/guide", path)        # the guide book's editor is gone (PRODUCT.md 3C)
        if m:
            return self.redirect(f"/idea/{quote(m.group(1))}?tab=guide")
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
            if form.get("key") in ("own_window_cap", "right_now", "right_now_off", "night_hours", "weekly_ceiling",
                                   "player_limit", "player_right_now", "player_right_now_off"):
                query = change_limits(site, form)
                return self.send_view(site, None, path) if query is None else self.redirect(f"{target}?{query}")
            if form.get("key") == "job_players":
                picked = {j: form.get(f"job_{j}", "") for j in players.JOBS
                          if players.valid(form.get(f"job_{j}", ""))}
                with EDIT_LOCK:
                    write_json(site.state_dir / "settings.json", {**settings(site), "job_players": picked})
                return self.redirect(f"{target}?done=players_saved")
            if form.get("key") == "appearance":
                look = form.get("value", "")
                if look not in APPEARANCES:
                    return self.send_view(site, None, path)
                with EDIT_LOCK:
                    write_json(site.state_dir / "settings.json", {**settings(site), "appearance": look})
                return self.redirect(f"{target}?done=look_{look}")
            if form.get("key") == "projects_view":
                view = form.get("value", "")
                if view not in PROJECT_VIEWS:
                    return self.send_view(site, None, path)
                with EDIT_LOCK:
                    write_json(site.state_dir / "settings.json", {**settings(site), "projects_view": view})
                return self.redirect(target)
            if form.get("key") == "map_look":             # the look of the map, picked on its dock (part 7)
                look = form.get("value", "")
                if look not in mapstage.LOOKS:
                    return self.send_view(site, None, path)
                with EDIT_LOCK:
                    write_json(site.state_dir / "settings.json", {**settings(site), "map_look": look})
                return self.redirect(f"{target}?tab=map")
            if form.get("key") == "home_look":            # Home's look, picked on its dock (homelooks.py)
                look = form.get("value", "")
                if look not in homelooks.LOOKS:
                    return self.send_view(site, None, path)
                with EDIT_LOCK:
                    write_json(site.state_dir / "settings.json", {**settings(site), "home_look": look})
                return self.redirect(target)
            if form.get("key") != "start_windows":
                return self.send_view(site, None, path)
            on = form.get("on") == "1"
            with EDIT_LOCK:
                write_json(site.state_dir / "settings.json", {**settings(site), "start_windows": on})
            started = on and kick(site)
            return self.redirect(f"{target}?done=windows_{'on_now' if started else 'on' if on else 'off'}")
        if path == "/council":
            return self.redirect(f"{target}?{council_action(site, form, fresh)}")
        m = re.fullmatch(r"/manual/(project|idea)/([^/]+)", path)
        if m:
            if not fresh:
                return self.redirect(f"{target}?err=stale")
            with EDIT_LOCK:
                query = manual_action(site, m.group(1), unquote(m.group(2)), form)
            return self.send_view(site, None, path) if query is None else self.redirect(f"{target}?{query}")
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
        m = re.fullmatch(r"/work/([^/]+)/form", path)
        if m:
            return self.post_form(site, m.group(1), form, fresh, path)
        m = re.fullmatch(r"/work/([^/]+)/chat", path)
        if m:
            return self.post_chat(site, m.group(1), form, fresh, path)
        m = re.fullmatch(r"/work/([^/]+)/map", path)
        if m:
            return self.post_map(site, m.group(1), form, fresh, path)
        m = re.fullmatch(r"/work/([^/]+)/rules", path)
        if m:
            return self.post_rules(site, m.group(1), form, fresh, path)
        m = re.fullmatch(r"/work/([^/]+)/players", path)
        if m:
            return self.post_players(site, m.group(1), form, fresh, path)
        m = re.fullmatch(r"/work/([^/]+)/rule-change", path)
        if m:
            return self.post_rule_change(site, m.group(1), form, fresh, path)
        m = re.fullmatch(r"/work/([^/]+)/register", path)
        if m:
            return self.post_register(site, m.group(1), fresh, path)
        m = re.fullmatch(r"/project/([^/]+)/(chat|map|requests|audits|deliver)", path)
        if m:
            return self.post_project(site, unquote(m.group(1)), m.group(2), form, fresh, path)
        m = re.fullmatch(r"/work/([^/]+)", path)
        if m:
            return self.post_answer(site, m.group(1), form, fresh, path)
        if path == "/projects/take-in":
            return self.post_take_in(site, form, fresh)
        if path == "/ideas":
            return self.post_idea(site, form, fresh, path)
        if path == "/ideas/edit":
            return self.post_idea_edit(site, form, fresh)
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
        home = setup_project(site, parse_proposal(name, read_doc(file)[0])) if file is not None else ""

        def again(error: str, status: int) -> None:
            if home:                             # a project's audit setup is decided on its Audits tab
                return self.send_view(site, page_project(site, home, "audits", error, status=status, note=note,
                                                         priority=priority), here)
            self.send_view(site, page_idea(site, name[:-3], "", error, note, priority, status=status), here)

        if file is None:
            return self.send_view(site, None, here)
        if not fresh:
            return again(STALE, 403)
        error = ""
        with EDIT_LOCK:                          # the page is drawn after: a project's page takes the lock too
            text, newline = read_doc(file)
            if form.get("h") != text_hash(text):
                error, code = ("This proposal changed after you opened it, probably because an idle run revised "
                               "it. Read the new version below; your note is kept.", 409)
            else:
                try:
                    write_doc(file, decide_proposal(text, action, note, priority, today()), newline)
                except EditError as e:
                    error, code = str(e), 400
        if error:
            return again(error, code)
        if home:
            return self.redirect(f"/project/{quote(home)}?tab=audits&done=audits_{action}")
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
        self.redirect(f"/idea/{quote(name[:-3])}?done={notice}")

    def post_answer(self, site: Site, slug: str, form: dict, fresh: bool, here: str) -> None:
        item_dir = valid_item(site, slug)
        answer = form.get("answer", "")

        def again(error: str, status: int) -> None:
            self.send_view(site, page_idea(site, slug, "", error, answer=answer, status=status), here)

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
            investigate.put_away(item_dir)       # answered: its note and your chat's answer are kept aside
        self.redirect(f"/idea/{quote(slug)}?done=" + ("answer_now" if kick(site, slug) else "answer"))

    def post_chat(self, site: Site, slug: str, form: dict, fresh: bool, here: str) -> None:
        item_dir = valid_item(site, slug)
        if item_dir is None or not (item_dir / "PROGRESS.md").exists():
            return self.send_view(site, None, here)

        def again(error: str, status: int) -> None:
            self.send_view(site, page_idea(site, slug, "conversation", error, chat=form.get("text", ""),
                                           status=status), here)

        if form.get("_too_large"):
            return again(ERRORS["attach_big"], 413)
        if not fresh:
            return again(STALE, 403)
        with EDIT_LOCK:
            try:
                notice = chat_action(site, item_dir, form, self.files)
            except EditError as e:
                return again(str(e), 409)
            except AttachError as e:
                return again(ERRORS.get(str(e), str(e)), 400)
        if notice != "change_undone":
            kick(site, slug)
        self.redirect(f"/idea/{quote(slug)}?done={notice}#chat")

    def post_map(self, site: Site, slug: str, form: dict, fresh: bool, here: str) -> None:
        """A change on the Map tab: an edit of your draft, Save or Discard (SPEC.md 5.8, part 3)."""
        st = site.state()
        i = find_idea(site, st, slug)
        if i is None or not i.item_dir:
            return self.send_view(site, None, here)

        def again(error: str, status: int) -> None:
            text = form.get("text") if form.get("action") == "text" else None
            self.send_view(site, page_idea(site, slug, "map", error, status=status, at=form.get("at", ""),
                                           part=form.get("part", ""), mode="text" if text is not None else "",
                                           map_text=text), here)

        if not fresh:
            return again(STALE, 403)
        with EDIT_LOCK:
            try:
                notice, at, part = map_action(site, i, form)
            except EditError as e:
                return again(str(e), 409)
        if notice == "map_saved":
            kick(site, slug)
        self.redirect(f"/idea/{quote(slug)}?tab=map" + (f"&in={quote(at)}" if at else "")
                      + (f"&part={quote(part)}" if part else "") + f"&done={notice}")

    def post_project(self, site: Site, name: str, what: str, form: dict, fresh: bool, here: str) -> None:
        """A message, a map change, a request's Discard or Try again, Leave it out, the hand-over
        button, or a unit to add, on a project's page (SPEC.md 5.8, part 5; 5.9)."""
        p = project_ref(site, name)
        if p is None:
            return self.send_view(site, None, here)
        tab = {"chat": "conversation", "map": "map", "requests": "requests", "audits": "audits",
               "deliver": "requests"}[what]

        def again(error: str, status: int) -> None:
            text = form.get("text") if what == "map" and form.get("action") == "text" else None
            self.send_view(site, page_project(site, name, tab, error, at=form.get("at", ""), part=form.get("part", ""),
                                              mode="text" if text is not None else "", map_text=text,
                                              chat=form.get("text", "") if what == "chat" else "", status=status), here)

        if form.get("_too_large"):
            return again(ERRORS["attach_big"], 413)
        if not fresh:
            return again(STALE, 403)
        at = part = error = ""
        with EDIT_LOCK:                          # the page is drawn after: drawing it takes the lock too
            try:
                if what == "chat":
                    notice = project_chat_action(site, p, form, self.files)
                elif what == "map":
                    p.item_dir.mkdir(parents=True, exist_ok=True)
                    notice, at, part = map_action(site, p, form)
                elif what == "requests":
                    notice = request_action(site, p, form)
                elif what == "deliver":
                    notice = deliver(site, p, form)
                elif form.get("action") == "check":
                    projectwork.ask_check(p.item_dir)
                    notice = "audits_check"
                else:
                    unit = form.get("unit", "")
                    if unit not in growing_folders(p):
                        raise EditError("That folder isn't one to add any more.")
                    projectwork.add_unit(p.item_dir, unit)
                    notice = "unit_added"
            except EditError as e:
                error, code = str(e), 409
            except AttachError as e:
                error, code = ERRORS.get(str(e), str(e)), 400
        if error:
            return again(error, code)
        if notice == "map_saved":
            notice = "map_saved_project"
        self.redirect(f"/project/{quote(name)}?tab={tab}" + (f"&in={quote(at)}" if at else "")
                      + (f"&part={quote(part)}" if part else "") + f"&done={notice}"
                      + ("#chat" if what == "chat" else ""))

    def post_register(self, site: Site, slug: str, fresh: bool, here: str) -> None:
        """Register a finished app you took home as one of your projects (part 5)."""
        st = site.state()
        i = find_idea(site, st, slug)
        if i is None or not i.finished or not i.meta.get("home"):
            return self.send_view(site, None, here)
        if not fresh:
            return self.send_view(site, page_idea(site, slug, "conversation", STALE, status=403), here)
        with EDIT_LOCK:
            try:
                name = register_app(site, i)
            except EditError as e:
                return self.send_view(site, page_idea(site, slug, "conversation", str(e), status=409), here)
        self.redirect(f"/project/{quote(name)}?done=registered")

    def post_players(self, site: Site, slug: str, form: dict, fresh: bool, here: str) -> None:
        item_dir = valid_item(site, slug)
        if item_dir is None:
            return self.send_view(site, None, here)
        if not fresh:
            return self.redirect(f"/idea/{quote(slug)}?tab=rules&err=stale")
        with EDIT_LOCK:
            for job in players.JOBS:
                raw = form.get(f"job_{job}", "")
                players.set_idea_choice(item_dir, job, raw if players.valid(raw) else None)
        self.redirect(f"/idea/{quote(slug)}?tab=rules&done=idea_players_saved")

    def post_rules(self, site: Site, slug: str, form: dict, fresh: bool, here: str) -> None:
        item_dir = valid_item(site, slug)
        if item_dir is None:
            return self.send_view(site, None, here)
        kind = form.get("rule", "")
        draft = {kind: rule_value(kind, form)} if kind in rules.KINDS else {}

        def again(error: str, status: int) -> None:
            self.send_view(site, page_idea(site, slug, "rules", error, status=status, draft=draft), here)

        if not fresh:
            return again(STALE, 403)
        with EDIT_LOCK:
            try:
                notice = rules_action(site, slug, item_dir, form)
            except EditError as e:
                return again(str(e), 409)
            except rules.RuleError as e:
                return again(str(e), 400)
        self.redirect(f"/idea/{quote(slug)}?tab=rules&done={notice}#rule-{kind}")

    def post_rule_change(self, site: Site, slug: str, form: dict, fresh: bool, here: str) -> None:
        """Apply, Apply to all work on the project, or No, on a rule change Claude suggested."""
        item_dir = valid_item(site, slug)
        if item_dir is None:
            return self.send_view(site, None, here)

        def again(error: str, status: int) -> None:
            self.send_view(site, page_idea(site, slug, "conversation", error, status=status), here)

        if not fresh:
            return again(STALE, 403)
        with EDIT_LOCK:
            try:
                notice = rule_change_action(site, slug, item_dir, form)
            except EditError as e:
                return again(str(e), 409)
            except rules.RuleError as e:
                return again(str(e), 400)
        self.redirect(f"/idea/{quote(slug)}?done={notice}#rule-change")

    def post_form(self, site: Site, slug: str, form: dict, fresh: bool, here: str) -> None:
        item_dir = valid_item(site, slug)
        if item_dir is None or not (item_dir / lab.FORM).exists():
            return self.send_view(site, None, here)

        def again(error: str, status: int) -> None:
            self.send_view(site, page_idea(site, slug, "", error, status=status), here)

        if not fresh:
            return again(STALE, 403)
        with EDIT_LOCK:
            try:
                notice = form_action(item_dir, form)
            except EditError as e:
                return again(str(e), 409)
        kick(site, slug)
        self.redirect(f"/idea/{quote(slug)}?done={notice}")

    def post_guide(self, site: Site, slug: str, form: dict, fresh: bool, here: str) -> None:
        item_dir = valid_item(site, slug)
        if item_dir is None or not (item_dir / lab.GUIDE).exists():
            return self.send_view(site, None, here)

        def again(error: str, status: int) -> None:
            self.send_view(site, page_idea(site, slug, "guide", error, status=status), here)

        if not fresh:
            return again(STALE, 403)
        with EDIT_LOCK:
            try:
                notice = guide_action(site, item_dir, form)
            except EditError as e:
                return again(str(e), 409)
        kick(site, slug)
        self.redirect(f"/idea/{quote(slug)}?tab=guide&done={notice}")

    def post_take_in(self, site: Site, form: dict, fresh: bool) -> None:
        if not fresh:
            return self.send_view(site, page_projects(site, STALE, form, 403), "/projects")
        raw_path = form.get("path", "").strip().strip('"')
        with EDIT_LOCK:
            try:
                res = intake.take_in_folder(
                    Path(raw_path), form.get("name", ""), site.projects_file, site.copies,
                    site.project_data, privacy=form.get("privacy", "normal"),
                    description=form.get("description", ""),
                )
            except intake.IntakeError as e:
                return self.send_view(site, page_projects(site, str(e), form, 400), "/projects")
        self.redirect(f"/project/{quote(res['name'])}?done=taken_in")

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


    def post_idea_edit(self, site: Site, form: dict, fresh: bool) -> None:
        """Change or remove an idea not written up yet. Its attachments move to the changed line's key."""
        key, remove = form.get("key", ""), form.get("action") == "remove"
        here = f"/idea/{quote(key)}"
        if not fresh:
            return self.redirect(f"{here}?err=stale")
        with EDIT_LOCK:
            st = site.state()
            line = next((l for _, l in load_inbox(site.inbox) if attachments.idea_key(l) == key), None)
            if line is None or st["inbox_map"].get(line):
                return self.send_view(site, page_idea(site, key, error="Only an idea not written up yet can be "
                                                      "changed here. Ask for changes on its proposal instead.",
                                                      status=409), here)
            text, newline = read_doc(site.inbox)
            try:
                text = change_idea(text, line, "" if remove else form.get("idea", ""), "",
                                   list(load_projects(site.projects_file)))
            except EditError as e:
                return self.send_view(site, page_idea(site, key, error=str(e), status=400), here)
            new = None if remove else next((l for _, l in parse_inbox(text)
                                            if l not in {x for _, x in load_inbox(site.inbox)}), None)
            write_doc(site.inbox, text, newline)
            old_files = site.ideas / ATTACH / key
            if new and old_files.is_dir() and not (site.ideas / ATTACH / attachments.idea_key(new)).exists():
                old_files.rename(site.ideas / ATTACH / attachments.idea_key(new))
        if remove:
            return self.redirect("/ideas?done=idea_removed")
        self.redirect(f"/idea/{quote(attachments.idea_key(new))}?done=idea_changed" if new else f"{here}?done=idea_changed")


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
    if site.restart is None:
        def _restart_self() -> None:
            def _go() -> None:
                time.sleep(1.2)
                exe = Path(python_exe()).with_name("pythonw.exe")
                exe = exe if exe.exists() else Path(python_exe())
                flags = 0x00000008 | 0x00000200 | NOWIN
                subprocess.Popen([str(exe), str(RUNNER / "webui.py"), "--port", str(port), "--no-browser"],
                                 cwd=str(site.root), close_fds=True, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
                server.shutdown()
            threading.Thread(target=_go, daemon=True).start()
        site.restart = _restart_self
    threading.Thread(target=watchdog, args=(server,), daemon=True).start()
    banana.start()                           # SPEC.md 5.12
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
