"""An idea's whole story as a conversation (PRODUCT.md section 4), built only from files that already
exist: the idea line, the proposal and your notes in it, the runs that worked on it, the plan, the
guide book and every discussion of a change to it, the steps as they were built and the calls they
made on their own, questions and your answers, files you attached, and the final report. Nothing new is stored to show it.

Most of these carry only a date, so messages are ordered by day, and within a day by how an idea
moves along (an idea comes before its proposal, a note before the revision it asked for).
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from pathlib import Path

import calls
import lab
from tasks import parse_progress

# Within one day, in the order an idea moves along.
RANK = {"idea": 0, "attached": 1, "proposal": 2, "note": 3, "revision": 4, "decision": 5, "plan": 6,
        "guide": 7, "change": 8, "guide_ok": 9, "question": 10, "answer": 11, "built": 12, "done": 13}
NOTE_RE = re.compile(r"^- (\d{4}-\d{2}-\d{2}), ([a-z ]+?): (.*)$")
DONE_RE = re.compile(r"\bdone\s+\(?(\d{4}-\d{2}-\d{2})\)?\s*$", re.IGNORECASE)
VERBS = {"approved": "Approved", "rejected": "Rejected", "asked for changes": "Asked for changes",
         "moved back to waiting": "Moved it back to waiting"}


@dataclass
class Message:
    who: str                                  # "you" or "claude"
    day: str                                  # "2026-12-03", or "" when unknown
    kind: str                                 # a key of RANK
    text: str                                 # Markdown, one paragraph (several when block is True)
    link: tuple[str, str] | None = None       # (label, the tab it opens)
    steps: tuple[int, int, int] | None = None  # built steps (first, last, of how many)
    block: bool = False                       # text is a whole Markdown block (questions, discussion rounds)
    at: float = 0.0                           # the exact time, when known
    calls: tuple = ()                         # calls.Call: the calls a step made on its own (part 6)

    def key(self) -> tuple:
        return (self.day or "0000", RANK.get(self.kind, 99), self.at)


def day_of(ts: float | None) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ts)) if ts else ""


def created(path: Path) -> float:
    """When a file was first written (on Windows st_ctime is the creation time)."""
    try:
        return path.stat().st_ctime
    except OSError:
        return 0.0


def section(text: str, heading: str) -> str:
    m = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL | re.IGNORECASE)
    return m.group(1).strip() if m else ""


def first_paragraph(text: str, n: int = 320) -> str:
    para = next((p.strip() for p in re.split(r"\n\s*\n", text) if p.strip() and not p.lstrip().startswith(("#", "|"))), "")
    para = " ".join(para.split())
    return para if len(para) <= n else para[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def notes(text: str) -> list[tuple[str, str, str]]:
    """Your dated notes in a proposal: [(day, verb, text)], continuation lines joined."""
    out: list[list[str]] = []
    for line in section(text, "Your notes").splitlines():
        m = NOTE_RE.match(line)
        if m:
            out.append([m.group(1), m.group(2), m.group(3)])
        elif out and line.startswith("  "):
            out[-1][2] += "\n" + line.strip()
    return [tuple(x) for x in out]


def step_ranges(numbers: list[int]) -> list[tuple[int, int]]:
    out: list[list[int]] = []
    for n in sorted(numbers):
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return [(a, b) for a, b in out]


def names(titles: list[str], n: int = 4) -> str:
    """Step names as written (many start with a name: "Stremio account adapter"), without the checkpoints."""
    real = [t for t in titles if not t.lower().startswith("checkpoint")] or titles
    shown = real[:n]
    more = len(real) - len(shown)
    return ", ".join(shown) + (f" and {more} more" if more > 0 else "")


def discussion(path: Path) -> list[Message]:
    """The discussion of a change, one message per section: CHANGE.md, one kept in What changed
    (.map\\changes\\<time>.md), or one from before 2026-12-11 (.guide\\change-*.md, GUIDE-CHANGE.md)."""
    text = path.read_text(encoding="utf-8")
    day = day_of(created(path))
    out = []
    sections = [(h, b) for h, b in lab.md_sections(text)]
    for k, (heading, body) in enumerate(sections):
        mine = re.search(r"your reply|your message|your answer|you agreed|your wish|your map changes", heading,
                         re.IGNORECASE)
        if not mine:                     # "Outcome: asks" and "New look: yes" are for the runner
            body = re.sub(r"^\W*(?:Outcome|New look)[ \t]*:.*\n?", "", body, flags=re.MULTILINE | re.IGNORECASE).strip()
        if not body:
            continue
        d = re.search(r"\((\d{4}-\d{2}-\d{2})(?:[ T](\d{1,2}):(\d{2}))?\)", heading)
        at = 0.0
        if d and d.group(2):             # the exact time, written with your part since 2026-12-16
            at = time.mktime(time.strptime(f"{d.group(1)} {d.group(2)}:{d.group(3)}", "%Y-%m-%d %H:%M"))
        elif out and out[-1].at:         # after the part before it; the last part was written last
            at = out[-1].at + 1
            if k == len(sections) - 1:
                try:
                    at = max(at, path.stat().st_mtime)
                except OSError:
                    pass
        out.append(Message("you" if mine else "claude", d.group(1) if d else day, "change", body, block=True, at=at))
    return out


def in_order(msgs: list[Message]) -> list[Message]:
    """Oldest first: by day, and within a day by how an idea moves along (most messages carry only a day);
    then the messages whose exact time is known are put in time order among the places they hold, so a
    wish sent after an approval shows after it."""
    msgs = sorted(msgs, key=Message.key)
    by_day: dict[str, list[int]] = {}
    for i, m in enumerate(msgs):
        if m.at:
            by_day.setdefault(m.day, []).append(i)
    for places in by_day.values():
        timed = sorted((msgs[i] for i in places), key=lambda m: m.at)
        for i, m in zip(places, timed):
            msgs[i] = m
    return msgs


def build(*, idea: str = "", proposal: Path | None = None, written: float | None = None,
          decided: dict | None = None, runs: list[dict] = (), item_dir: Path | None = None,
          attached: list[dict] = (), home: str = "") -> list[Message]:
    """The conversation, oldest first.
    idea: the idea line; proposal: its proposal file; written: when the proposal was written
    (state inbox.json); decided: the scheduler's record of its status ({"status", "since"});
    runs: this item's runs from runs.json; item_dir: its lab folder once approved; attached: its
    attachment records; home: where a finished app was copied."""
    msgs: list[Message] = []
    ptext = proposal.read_text(encoding="utf-8") if proposal and proposal.exists() else ""
    if ptext and not idea:
        m = re.search(r'^Inbox line: "?(.*?)"?\s*$', ptext, re.MULTILINE)
        idea = m.group(1) if m else ""
    first_write = written or (created(proposal) if ptext else 0)
    if idea:
        msgs.append(Message("you", day_of(first_write) if first_write else "", "idea", idea))
    for a in attached:
        what = f"`{a.get('name', '')}`" + (f": {a['note']}" if a.get("note") else "")
        msgs.append(Message("you", str(a.get("added") or ""), "attached", f"Attached {what}"))
    if ptext:
        what = first_paragraph(section(ptext, "What it is"))
        cost = re.search(r"^Cost estimate:\s*(.+)$", ptext, re.MULTILINE)
        text = "Wrote the proposal" + (f": {what}" if what else ".")
        if cost:
            text += f" It should take {cost.group(1).strip().rstrip('.')}."
        msgs.append(Message("claude", day_of(first_write), "proposal", text, ("Read the proposal", "proposal"),
                            at=first_write))
        verbs = set()
        for day, verb, note in notes(ptext):
            verbs.add(verb)
            kind = "note" if verb == "asked for changes" else "decision"
            msgs.append(Message("you", day, kind, f"**{VERBS.get(verb, verb.capitalize())}.** {note}"))
        for r in runs:
            if r.get("kind") == "revise" and r.get("ok"):
                at = float(r.get("ended") or r.get("started") or 0)
                msgs.append(Message("claude", day_of(at), "revision", "Rewrote the proposal from your notes.",
                                    ("Read it", "proposal"), at=at))
        status = (re.search(r"^Status:\s*(\w+)", ptext, re.MULTILINE) or [None, ""])[1]
        word = {"APPROVED": "approved", "REJECTED": "rejected"}.get(status)
        if word and word not in verbs:
            since = (decided or {}).get("since") if (decided or {}).get("status") == status else None
            when = since or (lab.load_item(item_dir) or {}).get("created") if item_dir else since
            msgs.append(Message("you", day_of(when), "decision", f"{VERBS[word]}.", at=float(when or 0)))
    if item_dir and item_dir.exists():
        msgs += _work(item_dir, runs, home)
    return in_order(msgs)


def changes(item_dir: Path) -> list[Message]:
    """Your changes and Claude's answers (SPEC.md 5.8, part 3): the discussions kept in What changed,
    the one going on (CHANGE.md), map changes Claude hasn't seen yet, and the ones you dropped or undid.
    Discussions of the guide book from before 2026-12-11 too."""
    msgs: list[Message] = []
    for old in sorted((item_dir / lab.GUIDE_DIR).glob("change-*.md")):
        msgs += discussion(old)
    if (item_dir / "GUIDE-CHANGE.md").exists():
        msgs += discussion(item_dir / "GUIDE-CHANGE.md")
    folder = item_dir / lab.MAP_DIR / "changes"
    for r in sorted(lab.change_history(item_dir), key=lambda r: float(r.get("at") or 0)):
        f = folder / f"{r['name']}.md"
        if f.exists():
            msgs += discussion(f)
        at = float(r.get("at") or 0)
        if r.get("outcome") == "dropped":
            msgs.append(Message("you", day_of(at), "change", "**Dropped my change.**", at=at))
        if r.get("undone"):
            msgs.append(Message("you", day_of(r["undone"]), "change", "**Undid that change.**",
                                at=float(r["undone"])))
    if (item_dir / lab.CHANGE).exists():
        msgs += discussion(item_dir / lab.CHANGE)
    waiting = lab.map_changes(item_dir)
    said = (item_dir / lab.CHANGE).read_text(encoding="utf-8") if (item_dir / lab.CHANGE).exists() else ""
    if waiting and not all(c["text"] in said for c in waiting):
        at = created(item_dir / "MAP.md")
        msgs.append(Message("you", day_of(at), "change", "**Changed the map.**\n\n"
                            + "\n".join(f"- {c['text']}" for c in waiting), ("See the map", "map"), block=True, at=at))
    return msgs


OUTCOME_WORDS = {"not now": "**Not now.**", "approved": "**Approved it as an idea about this project.**"}


def project(folder: Path, requests: list[dict], results: list[dict]) -> list[Message]:
    """A project's page (SPEC.md 5.8, part 5; 5.9): your requests and Claude's answers, then what came
    of them: each request done (in the app's copy) or not, the work ideas about the project brought
    into the copy, and what went into your folder or was left out. Oldest first."""
    msgs = changes(folder)
    for r in lab.change_history(folder):
        words = OUTCOME_WORDS.get(r.get("outcome"))
        if words:
            at = float(r.get("at") or 0)
            msgs.append(Message("you", day_of(at), "change", words + (
                f" Its proposal is `{r['proposal']}`, on the Ideas page." if r.get("proposal") else ""), at=at))
    for r in requests:
        rid, run_at = r.get("id"), float(r.get("ran") or r.get("at") or 0)
        if r.get("state") in ("ready", "delivered"):
            msgs.append(Message("claude", day_of(run_at), "built",
                                f"Did request {rid}" + (", tested" if r.get("tested") else ", not tested here")
                                + ". It's in the app's copy of the project, waiting for your folder.",
                                ("See it", "requests"), at=run_at))
        elif r.get("state") == "failed":
            msgs.append(Message("claude", day_of(run_at), "built",
                                f"Couldn't do request {rid}: {r.get('note') or 'see its report'}.",
                                ("See it", "requests"), at=run_at))
        if r.get("state") == "discarded":
            at = float(r.get("discarded") or 0)
            msgs.append(Message("you", day_of(at), "change", f"**Discarded request {rid}.**", at=at))
    for b in results:
        if b.get("from") == "idea":
            made = float(b.get("at") or 0)
            msgs.append(Message("claude", day_of(made), "done", f"“{b.get('title', '')}” is finished: it's in the "
                                "app's copy of the project, waiting for your folder."
                                + (" Its map changes are in the project's map now." if b.get("map_merged") else ""),
                                ("See it", "requests"), at=made))
        if b.get("state") == "delivered":
            at = float(b.get("delivered") or 0)
            msgs.append(Message("you", day_of(at), "done", f"**Put “{b.get('title', '')}” in your folder**, "
                                f"`{b.get('folder', '')}`.", at=at))
        elif b.get("state") == "left_out":
            at = float(b.get("settled") or 0)
            msgs.append(Message("you", day_of(at), "change", f"**Left out “{b.get('title', '')}”:** the app's "
                                "copy undid it.", at=at))
    return in_order(msgs)


def _work(item_dir: Path, runs: list[dict], home: str) -> list[Message]:
    msgs: list[Message] = []
    ptext = (item_dir / "PROGRESS.md").read_text(encoding="utf-8") if (item_dir / "PROGRESS.md").exists() else ""
    progress = parse_progress(ptext) if ptext else None
    steps = progress.steps if progress else []
    if steps:
        # PLAN.md and PROGRESS.md are rewritten when a change is agreed: the first run on the item dates the plan.
        first = [float(r.get("ended") or r.get("started") or 0) for r in runs if r.get("kind") == "execute"]
        at = min([t for t in first if t], default=0) or created(item_dir / "PROGRESS.md")
        msgs.append(Message("claude", day_of(at), "plan", f"Planned it in {len(steps)} steps.",
                            ("See the steps", "progress"), at=at))
    guide = item_dir / lab.GUIDE
    if guide.exists() and guide.read_text(encoding="utf-8").strip():
        at = created(item_dir / lab.GUIDE_DIR) or created(guide)        # the folder is made once; its files are replaced
        short = first_paragraph(section(guide.read_text(encoding="utf-8"), "In short"), 220)
        msgs.append(Message("claude", day_of(at), "guide", "The guide book is ready: what you'll have and how you'll "
                            "use it, from your side." + (f" In short: {short}" if short else ""),
                            ("Read the guide book", "guide"), at=at))
        g = lab.guide_record(item_dir)
        if g.get("approved") and g.get("approved_at"):
            msgs.append(Message("you", day_of(g["approved_at"]), "guide_ok", "**Approved the guide book.**",
                                at=float(g["approved_at"])))
    msgs += changes(item_dir)
    by_day: dict[str, list] = {}
    for s in steps:
        m = DONE_RE.search(s.text)
        if s.done and m:
            by_day.setdefault(m.group(1), []).append(s)
    for day, done in sorted(by_day.items()):
        for a, b in step_ranges([s.n for s in done]):
            titles = [lab.step_title(s.text, 60) for s in done if a <= s.n <= b]
            which = f"step {a:02d}" if a == b else f"steps {a:02d} to {b:02d}"
            msgs.append(Message("claude", day, "built", f"Built {which}: {names(titles)}.", steps=(a, b, len(steps))))
    done_on = {s.n: m.group(1) for s in steps if s.done and (m := DONE_RE.search(s.text))}
    made: dict[int, list] = {}
    for c in calls.of_item(item_dir):
        made.setdefault(c.step, []).append(c)
    for n, cs in sorted(made.items()):
        report = item_dir / "steps" / f"{n:02d}-report.md"
        at = created(report)
        msgs.append(Message("claude", done_on.get(n) or day_of(at), "built",
                            f"Step {n:02d} made {len(cs)} call{'s' if len(cs) != 1 else ''} on its own:",
                            calls=tuple(cs), at=at))
    for heading, body in lab.md_sections(ptext):
        m = re.match(r"Answered question \((\d{4}-\d{2}-\d{2})\)", heading)
        if m:
            question, _, answer = body.partition("**Your answer:**")
            msgs.append(Message("claude", m.group(1), "question", question.strip(), block=True))
            answer = "\n".join(line[1:].strip() if line.startswith(">") else line for line in answer.strip().splitlines())
            msgs.append(Message("you", m.group(1), "answer", answer.strip(), block=True))
    if progress and progress.state == "BLOCKED" and progress.question:
        at = created(item_dir / "PROGRESS.md")
        last = max((float(r.get("ended") or 0) for r in runs), default=0) or at
        msgs.append(Message("claude", day_of(last), "question", progress.question, block=True, at=last))
    report = item_dir / "REPORT.md"
    if progress and progress.state == "DONE" and report.exists():
        at = created(report)
        where = f" The app is in your Projects folder as `{Path(home).name}`." if home else ""
        msgs.append(Message("claude", day_of(at), "done", f"Finished. The report says what to try first.{where}",
                            ("Read the report", "progress"), at=at))
    return msgs
