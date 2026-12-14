"""What the work would cost at API prices: the user's request of 2026-12-07 ("I want to see how
much money what we are doing roughly costs"). The subscription is what is actually paid; these
are the same tokens priced per token, for a sense of scale.

Two sources that never overlap:
- Idle runs: each record in state\\runs.json has `cost_usd`, the figure Claude Code itself
  reports for the run (total_cost_usd). Idle runs save no transcript (--no-session-persistence).
- Your own Claude Code use: the transcripts under ~/.claude/projects. Only each reply's id, time,
  model and token counts are read, then priced with PRICES. Two kinds of folder are never opened:
  Building_Acc's (strict privacy: nothing of it is read, not even token counts) and the runner's
  lab folders (a base session kept there is an idle run's, already in runs.json).
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path

from tasks import slugify

# $ per million tokens: input, output, cache write (5-minute), cache write (1-hour), cache read.
# From the claude-api skill's price table (cached 2026-11-03), checked on PRICES_CHECKED. Cache
# writes cost 1.25x input (5 minutes) and 2x input (1 hour); reads are per model.
PRICES = {
    "claude-fable-5-2": (8, 40, 10, 16, 0.20), "claude-mythos-5-2": (8, 40, 10, 16, 0.20),
    "claude-fable-5-1": (10, 50, 12.5, 20, 0.25), "claude-mythos-5-1": (10, 50, 12.5, 20, 0.25),
    "claude-fable-5": (10, 50, 12.5, 20, 1.0), "claude-mythos-5": (10, 50, 12.5, 20, 1.0),
    "claude-opus-5-5": (4, 20, 5, 8, 0.20),
    "claude-opus-5": (5, 25, 6.25, 10, 0.50),
    "claude-opus-4-8": (5, 25, 6.25, 10, 0.50), "claude-opus-4-7": (5, 25, 6.25, 10, 0.50),
    "claude-opus-4-6": (5, 25, 6.25, 10, 0.50),
    "claude-sonnet-5-5": (2, 10, 2.5, 4, 0.10),
    "claude-sonnet-5": (2, 10, 2.5, 4, 0.20),
    "claude-sonnet-4-6": (3, 15, 3.75, 6, 0.30),
    "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.20, 0.01),
    "claude-haiku-4-5": (1, 5, 1.25, 2, 0.10),
}
PRICES_CHECKED = "2026-12-07"
FAST = 2                      # fast mode: twice the standard price
PROJECTS = Path.home() / ".claude" / "projects"
NEVER_OPEN = re.compile(r"^c--projects-building-acc(-|$)|^c--projects--claude-lab(-|$)", re.IGNORECASE)
REFRESH = 30                  # seconds between looks at the transcripts
WEEK = 7 * 86400


def price_of(model: str) -> tuple | None:
    """The price row for a model id as transcripts write it ("claude-opus-5-5", maybe with a
    suffix such as "[1m]" or a date); None for unknown ones ("<synthetic>")."""
    model = re.sub(r"\[.*?\]$", "", str(model or "")).strip()
    if model in PRICES:
        return PRICES[model]
    known = [k for k in PRICES if model.startswith(k + "-")]
    return PRICES[max(known, key=len)] if known else None


def reply_cost(usage: dict, model: str) -> float | None:
    """One reply's cost in dollars, or None if its model has no price."""
    p = price_of(model)
    if p is None:
        return None
    n = lambda k: int(usage.get(k) or 0)                                       # noqa: E731
    split = usage.get("cache_creation") or {}
    if split:
        w5, w1 = int(split.get("ephemeral_5m_input_tokens") or 0), int(split.get("ephemeral_1h_input_tokens") or 0)
    else:
        w5, w1 = n("cache_creation_input_tokens"), 0
    dollars = (n("input_tokens") * p[0] + n("output_tokens") * p[1] + w5 * p[2] + w1 * p[3]
               + n("cache_read_input_tokens") * p[4]) / 1e6
    return dollars * (FAST if usage.get("speed") == "fast" else 1)


def epoch(stamp: str) -> float:
    try:
        return datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def place(folder: str) -> str:
    """A transcript folder as a person would say it: "watch-companion", "your home folder"."""
    m = re.match(r"^[a-z]--projects-(.+)$", folder, re.IGNORECASE)
    if m:
        return m.group(1)
    if re.match(r"^[a-z]--users-[^-]+$", folder, re.IGNORECASE):
        return "your home folder"
    return "apps and temporary folders"


class Chats:
    """Your Claude Code replies, read once and then only as transcripts grow. Each reply is kept
    as (time, dollars or None, folder), under its message id: a reply appears in several lines of
    one transcript, and a resumed session copies earlier ones into a new file."""

    def __init__(self, root: Path = PROJECTS):
        self.root = root
        self.lock = threading.Lock()
        self.files: dict[str, dict] = {}       # path -> {"size", "mtime", "offset", "replies": {id: entry}}
        self.checked = 0.0

    def scan(self, force: bool = False) -> None:
        with self.lock:
            if not force and time.time() - self.checked < REFRESH:
                return
            seen = set()
            try:
                closed = never_open()
                folders = sorted((e for e in os.scandir(self.root)
                                  if e.is_dir() and not NEVER_OPEN.search(e.name) and not shut(e.name, closed)),
                                 key=lambda e: e.name)
            except OSError:
                folders = []
            for folder in folders:
                for path in sorted(Path(folder.path).rglob("*.jsonl")):
                    seen.add(str(path))
                    self.read(path, folder.name)
            for gone in set(self.files) - seen:
                del self.files[gone]
            self.checked = time.time()

    def read(self, path: Path, folder: str) -> None:
        try:
            st = path.stat()
        except OSError:
            return
        known = self.files.get(str(path))
        if known and known["size"] == st.st_size and known["mtime"] == st.st_mtime:
            return
        if not known or st.st_size < known["offset"]:
            known = {"replies": {}, "offset": 0}
        try:
            with open(path, "rb") as f:
                f.seek(known["offset"])
                data = f.read()
        except OSError:
            return
        end = data.rfind(b"\n") + 1               # a line still being written waits for the next look
        for raw in data[:end].splitlines():
            if b'"usage"' not in raw:
                continue
            try:
                e = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(e, dict) or e.get("type") != "assistant":
                continue
            msg = e.get("message")
            if not isinstance(msg, dict) or not isinstance(msg.get("usage"), dict):
                continue
            key = msg.get("id") or e.get("requestId") or e.get("uuid")
            if key and key not in known["replies"]:
                known["replies"][key] = (epoch(e.get("timestamp")), reply_cost(msg["usage"], msg.get("model")), folder)
        known.update(size=st.st_size, mtime=st.st_mtime, offset=known["offset"] + end)
        self.files[str(path)] = known

    def totals(self, since: float, until: float | None = None, folders: set[str] | None = None) -> dict:
        """{"dollars", "by_place": {place: dollars}, "unpriced": replies with no price, "replies"}.
        folders: only these transcript folders (lower case, as chat_folder gives them)."""
        self.scan()
        until = until or float("inf")
        replies: dict[str, tuple] = {}
        with self.lock:
            for f in self.files.values():
                for key, entry in f["replies"].items():
                    replies.setdefault(key, entry)
        out = {"dollars": 0.0, "by_place": {}, "unpriced": 0, "replies": 0}
        for at, dollars, folder in replies.values():
            if not since <= at < until or (folders is not None and folder.lower() not in folders):
                continue
            out["replies"] += 1
            if dollars is None:
                out["unpriced"] += 1
                continue
            out["dollars"] += dollars
            where = place(folder)
            out["by_place"][where] = out["by_place"].get(where, 0.0) + dollars
        return out


CHATS = Chats()


def run_totals(runs: list[dict], since: float, until: float | None = None, key=None) -> dict:
    """Idle runs started in [since, until): {"dollars", "by_kind": {kind: dollars}, "runs"}.
    key: run record -> the name it is summed under (default: its kind)."""
    until = until or float("inf")
    out = {"dollars": 0.0, "by_kind": {}, "runs": 0}
    for r in runs:
        cost = r.get("cost_usd")
        if not isinstance(cost, (int, float)) or not since <= float(r.get("started") or 0) < until:
            continue
        out["runs"] += 1
        out["dollars"] += cost
        kind = key(r) if key else str(r.get("kind") or "other")
        out["by_kind"][kind] = out["by_kind"].get(kind, 0.0) + cost
    return out


def item_of(run: dict) -> str:
    """The item a run worked on, by its proposal's file stem: "lab/<slug>" for building, the
    proposal file for proposals and revisions; "" for others (audits, probes)."""
    f = str(run.get("file") or "").replace("\\", "/")
    if f.startswith("lab/"):
        return f[4:].split("/")[0]
    if f.endswith(".md") and str(run.get("kind")) in ("propose", "revise"):
        return f.rsplit("/", 1)[-1][:-3]
    return ""


def item_cost(runs: list[dict], slug: str) -> tuple[float, int]:
    """(dollars, runs) spent on one item so far."""
    mine = [r for r in runs if item_of(r) == slug and isinstance(r.get("cost_usd"), (int, float))]
    return sum(r["cost_usd"] for r in mine), len(mine)


def chat_folder(path) -> str:
    """The folder under ~/.claude/projects that holds Claude Code chats started in `path`, lower case:
    every character but a letter or digit becomes "-" (C:\\Projects\\x -> c--projects-x)."""
    return re.sub(r"[^a-z0-9]", "-", str(path).rstrip("\\/").lower())


def never_open() -> list[str]:
    """Chat folders of every strict-privacy project in projects.toml (your folder and the app's copy of
    it), on top of NEVER_OPEN: a project marked strict later is skipped too (Gemini review 12-14)."""
    from common import COPIES
    from config import load_projects
    try:
        projects = load_projects()
    except Exception:                                     # noqa: BLE001  (a broken file: NEVER_OPEN still holds)
        return []
    return [chat_folder(where) for name, p in projects.items() if isinstance(p, dict)
            and p.get("privacy") == "strict" for where in (p.get("path", ""), COPIES / name) if str(where)]


def shut(folder: str, closed: list[str]) -> bool:
    """Whether a chat folder is one of `closed` or a folder inside one."""
    folder = folder.lower()
    return any(folder == c or folder.startswith(c + "-") for c in closed)


def same_folder(a, b) -> bool:
    return bool(a and b) and os.path.normcase(os.path.normpath(str(a))) == os.path.normcase(os.path.normpath(str(b)))


AUDIT_KINDS = ("audit_setup", "audit", "audit_verify")


def project_share(run: dict, name: str, folders, ideas) -> str:
    """Which part of a project's cost a run is (the user's request of 2026-12-12, "what would building
    it have cost"): "built" for the ideas that built or changed it (`ideas`: their lab slugs and
    proposal file stems), "kept" for the project's own upkeep (audits, its map, your changes and
    requests on its page), "" for a run on something else. `folders`: the project's folders, yours
    and the app's copy, as audit runs name them."""
    item = item_of(run)
    if item:
        return "built" if item in ideas else ""
    f = str(run.get("file") or "").replace("\\", "/")
    if f.startswith(f"projects/{name}/") or f == f"proposals/audit-setup-{slugify(name)}.md":
        return "kept"
    if run.get("kind") in AUDIT_KINDS and any(same_folder(f, x) for x in folders):
        return "kept"
    return ""


def project_cost(runs: list[dict], name: str, folders, ideas, reviews: dict, chats: Chats) -> dict:
    """What one project would have cost at API prices, all time: {"built", "kept", "reviews", "chats",
    "runs", "total"} in dollars (runs: how many idle runs). `reviews`: gemini.review_costs()["by_item"];
    chats are those started in any of `folders`."""
    out = {"built": 0.0, "kept": 0.0, "reviews": 0.0, "chats": 0.0, "runs": 0}
    for r in runs:
        cost = r.get("cost_usd")
        share = project_share(r, name, folders, ideas) if isinstance(cost, (int, float)) else ""
        if share:
            out[share] += cost
            out["runs"] += 1
    out["reviews"] = sum(d for slug, d in reviews.items() if slug in ideas)
    out["chats"] = chats.totals(0, folders={chat_folder(f) for f in folders if f})["dollars"]
    out["total"] = out["built"] + out["kept"] + out["reviews"] + out["chats"]
    return out


def week_bounds(reading, now: float) -> tuple[float, float]:
    """The current usage week, from the weekly reading's reset; the last 7 days without one."""
    seven = getattr(reading, "seven_day", None) if reading else None
    if seven and seven.resets_at > now:
        return seven.resets_at - WEEK, seven.resets_at
    return now - WEEK, now


def dollars(x: float) -> str:
    return f"${x:,.0f}" if x >= 100 else f"${x:,.2f}"
