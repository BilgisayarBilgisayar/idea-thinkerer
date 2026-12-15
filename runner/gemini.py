"""Gemini next to Claude (the user's request of 2026-12-07): your Gemini quota, and what the
runner's Gemini reviews would cost at API prices.

- Quota: `agy usage --json` (the Antigravity CLI the council uses) reports the Gemini models'
  weekly and 5-hour limits as the share remaining, with reset times. It asks Google for your
  account's numbers and sends nothing else, and it costs no tokens. It is read at most every
  QUOTA_EVERY seconds, in the background, and kept in state\\gemini_usage.json.
- What that covers: Gemini through Antigravity (agy and the Antigravity app), your Google AI plan's
  quota for it. The Gemini app (gemini.google.com, the phone app) has daily limits that Google
  doesn't let programs read, so they can't be shown; whether its use also counts here, Google
  doesn't say.
- Cost: the token counts in each review's meta.json (lab\\<slug>\\.council\\<session>\\, written by
  ~/.council/scripts/ask_gemini.py), priced with PRICES. Council sessions in your own projects are
  never read.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

from common import NOWIN, read_json, write_json

# $ per million tokens: input, output (thinking is billed as output), cached input. Gemini API
# standard tier, from price lists that cite Google's page (ai.google.dev/pricing), checked below.
PRICES = {
    "gemini-4-neon": (3.0, 15.0, 0.15),
    "claude-opus-5-5": (4.0, 20.0, 0.20),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10),
}
PRICES_CHECKED = "2026-12-07"
QUOTA_EVERY = 600          # seconds between quota readings
WINDOWS = {"5h": "five_hour", "weekly": "weekly"}


def find_agy() -> str | None:
    """agy.exe, looked for like ask_gemini.resolve_agy: AGY_PATH, PATH, WinGet's links and packages."""
    if os.environ.get("AGY_PATH"):
        return os.environ["AGY_PATH"] if Path(os.environ["AGY_PATH"]).is_file() else None
    found = shutil.which("agy")
    if found:
        return found
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    link = local / "Microsoft" / "WinGet" / "Links" / "agy.exe"
    if link.is_file():
        return str(link)
    packages = local / "Microsoft" / "WinGet" / "Packages"
    for pkg in sorted(packages.glob("Google.AntigravityCLI*")) if packages.is_dir() else []:
        hits = sorted(pkg.rglob("agy.exe"))
        if hits:
            return str(hits[0])
    return None


def epoch(stamp: str) -> float:
    try:
        return datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def parse_group(group: dict) -> dict:
    """One quota group: {"five_hour", "weekly": {"used", "resets_at", "started"}, "models"}. A window
    with nothing used has a reset time that only moves along with the clock: it hasn't started."""
    out = {"models": str(group.get("description", "")).removeprefix("Models within this group: ")}
    for b in group.get("buckets") or []:
        key = WINDOWS.get(b.get("window"))
        if key is None or b.get("remaining_fraction") is None:
            continue
        left = float(b["remaining_fraction"])
        out[key] = {"used": round(100 * (1 - left), 1), "resets_at": epoch(b.get("reset_time")), "started": left < 1}
    return out


def parse_quota(text: str, now: float) -> dict | None:
    """`agy usage --json`: the Gemini group at the top ({"five_hour", "weekly", "models"}, "at"), and
    agy's own "Claude and GPT models" group, a quota of its own (NEXT-PLAN 6.2), as "claude_group"."""
    try:
        data = json.loads(text)
        groups = [g for g in data["command"]["data"]["groups"] if isinstance(g, dict)]
    except (ValueError, KeyError, TypeError):
        return None
    group = next((g for g in groups if str(g.get("name", "")).startswith("Gemini")), None)
    if not group:
        return None
    out = {"at": now, **parse_group(group)}
    if "weekly" not in out and "five_hour" not in out:
        return None
    other = next((g for g in groups if str(g.get("name", "")).startswith("Claude")), None)
    if other:
        claude = parse_group(other)
        if "weekly" in claude or "five_hour" in claude:
            out["claude_group"] = claude
    return out


def group_of(reading: dict | None, player: str) -> dict | None:
    """The quota group a player spends: "gemini" the Gemini group, "agy_claude" agy's Claude group."""
    if not isinstance(reading, dict):
        return None
    return reading.get("claude_group") if player == "agy_claude" else reading


def fresh_quota(path: Path, now: float | None = None, read=None) -> dict | None:
    """For the runner before a Gemini job: the saved reading if younger than QUOTA_EVERY, else a new one
    (saved). None if agy can't be asked: then a job that needs the reading waits."""
    now = now or time.time()
    saved = read_json(path, None)
    if isinstance(saved, dict) and now - float(saved.get("at") or 0) < QUOTA_EVERY:
        return saved
    q = (read or read_quota)()
    if q:
        path.parent.mkdir(exist_ok=True)
        write_json(path, q)
    return q


def read_quota(now: float | None = None, run=subprocess.run) -> dict | None:
    agy = find_agy()
    if not agy:
        return None
    try:
        res = run([agy, "usage", "--json"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                  timeout=45, creationflags=NOWIN, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_quota(res.stdout, now or time.time()) if res.returncode == 0 else None


class Quota:
    """The latest quota reading, refreshed in the background so a page never waits for agy."""

    def __init__(self, path: Path, read=read_quota):
        self.path, self.read = path, read
        self.lock = threading.Lock()
        self.busy = False
        self.tried = 0.0

    def get(self, now: float | None = None) -> dict | None:
        now = now or time.time()
        saved = read_json(self.path, None)
        fresh = isinstance(saved, dict) and now - float(saved.get("at") or 0) < QUOTA_EVERY
        with self.lock:
            if not fresh and not self.busy and now - self.tried >= QUOTA_EVERY / 4:
                self.busy, self.tried = True, now
                threading.Thread(target=self.refresh, daemon=True).start()
        return saved if isinstance(saved, dict) else None

    def refresh(self) -> None:
        try:
            q = self.read()
            if q:
                self.path.parent.mkdir(exist_ok=True)
                write_json(self.path, q)
        finally:
            self.busy = False


def call_cost(usage: dict, model: str) -> float:
    """One Gemini call's cost in dollars (an unknown model is priced as Neon, the council's).

    agy counts cache reads apart from input: in checks\\t14 cache reads were larger than input in
    most runs, and total_tokens = input + output. So input is priced whole and cache reads are
    added at the cached price (FINDINGS 14). Thinking is billed as output, as Gemini's API bills it."""
    p = next((v for k, v in PRICES.items() if str(model).startswith(k)), PRICES["gemini-4-neon"])
    n = lambda k: int((usage or {}).get(k) or 0)                                  # noqa: E731
    return (n("input_tokens") * p[0] + (n("output_tokens") + n("thinking_tokens")) * p[1]
            + n("cache_read_tokens") * p[2]) / 1e6


def review_costs(lab: Path, since: float, until: float | None = None) -> dict:
    """The runner's Gemini reviews in [since, until): {"dollars", "calls", "by_item": {slug: dollars}}."""
    until = until or float("inf")
    out = {"dollars": 0.0, "calls": 0, "by_item": {}}
    for meta in sorted(lab.glob("*/.council/*/meta.json")) if lab.is_dir() else []:
        data = read_json(meta, {})
        for call in data.get("calls", []) if isinstance(data, dict) else []:
            at = epoch(call.get("time", ""))
            if not (since <= at < until) or not isinstance(call.get("usage"), dict):
                continue
            dollars = call_cost(call["usage"], call.get("model", ""))
            slug = meta.parents[2].name
            out["dollars"] += dollars
            out["calls"] += 1
            out["by_item"][slug] = out["by_item"].get(slug, 0.0) + dollars
    return out
