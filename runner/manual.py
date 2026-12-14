"""The manual of an app (NEXT-PLAN 4, the user's request of 2026-12-12/14): like MATLAB's publish, but
about ideas, not code. One self-contained page, MANUAL.html, beside the app's other records: a
picture of the whole, the principles with their formulas and worked examples, the technical
background as a textbook would explain it and then how this app uses it, logic maps of its
decisions, a walkthrough, and its limits and choices.

It is written by a "manual" run, only when you ask for it ("Write the manual" / "Refresh it" on
the app's page): from the map and the audits first, reading code only where they point. Where it
lives: projects\\<name>\\ for a registered project, lab\\<slug>\\ for work in development.

The page is checked before it is kept (problems()): no script, no event handlers, nothing loaded
from the internet, finished to </html>. The web UI serves it under a policy that would block all of
that anyway (webui.MANUAL_CSP).
"""
from __future__ import annotations

import re
import time
from pathlib import Path

from common import read_json, write_json, write_text

MANUAL = "MANUAL.html"
ASK = "manual_ask.json"       # you pressed "Write the manual" / "Refresh it": {"asked": epoch}
META = "manual.json"          # {"written": epoch, "commit": the code's commit it was written from}
MAX_BYTES = 2_000_000

SCRIPT = re.compile(r"<\s*script\b|javascript\s*:", re.IGNORECASE)
HANDLER = re.compile(r"<[^>]*\son[a-z]+\s*=", re.IGNORECASE)
REMOTE = re.compile(r"""\b(?:src|srcset|poster|data)\s*=\s*["']?\s*(?:https?:)?//|<\s*link\b[^>]*\bhref\s*=\s*["']?\s*(?:https?:)?//"""
                    r"""|@import|url\(\s*["']?\s*(?:https?:)?//|<\s*(?:iframe|object|embed|base|form|meta\s+http-equiv)\b""",
                    re.IGNORECASE)


def ask(where: Path) -> None:
    where.mkdir(parents=True, exist_ok=True)
    write_json(where / ASK, {"asked": time.time()})


def asked(where: Path) -> bool:
    return (where / ASK).is_file()


def drop_ask(where: Path) -> None:
    (where / ASK).unlink(missing_ok=True)


def asks(project_data: Path, lab: Path) -> list[dict]:
    """Every manual you asked for and haven't got yet: {"project": name} or {"slug": slug}, oldest first."""
    found = []
    for root, key in ((project_data, "project"), (lab, "slug")):
        if not root.is_dir():
            continue
        for f in root.glob(f"*/{ASK}"):
            at = read_json(f, {})
            found.append((float(at.get("asked") or 0) if isinstance(at, dict) else 0.0, {key: f.parent.name}))
    return [d for _, d in sorted(found, key=lambda x: x[0])]


def info(where: Path) -> dict | None:
    """The manual that's there: {"written": epoch, "commit": str}, or None without one."""
    if not (where / MANUAL).is_file():
        return None
    meta = read_json(where / META, {})
    meta = meta if isinstance(meta, dict) else {}
    return {"written": float(meta.get("written") or (where / MANUAL).stat().st_mtime),
            "commit": str(meta.get("commit") or "")}


def problems(text: str) -> list[str]:
    """Why a manual can't be kept ([] if it can)."""
    out = []
    if len(text.encode("utf-8")) > MAX_BYTES:
        out.append(f"it is larger than {MAX_BYTES // 1_000_000} MB")
    low = text.lower()
    if "<html" not in low or "</html>" not in low:
        out.append("it isn't a whole page (it must run from <html> to </html>)")
    if SCRIPT.search(text):
        out.append("it has a script")
    if HANDLER.search(text):
        out.append("it has an event handler (on...=)")
    if REMOTE.search(text):
        out.append("it loads something from the internet or embeds another page")
    return out


def settle(where: Path, before: str | None, commit: str = "", now: float | None = None) -> str:
    """After a manual run: keep a good page (and record when and from which commit), or put back the
    one before (or remove it) and say why. Returns a note, "" if it was kept."""
    target = where / MANUAL
    if not target.is_file():
        return "it wrote no manual"
    found = problems(target.read_text(encoding="utf-8", errors="replace"))
    if found:
        if before is None:
            target.unlink()
        else:
            write_text(target, before)
        return f"the manual it wrote couldn't be kept ({found[0]}), so it was {'removed' if before is None else 'put back'}"
    write_json(where / META, {"written": time.time() if now is None else now, "commit": commit})
    return ""
