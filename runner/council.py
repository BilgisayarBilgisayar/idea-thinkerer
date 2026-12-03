"""Gemini review of an approved item's plan, through the council skill's own script.

Your decision of 2026-12-03 (SPEC.md 5.3): for items you tick "Have Gemini review the plan", the
runner sends PLAN.md, the step list and the proposal's "What it is" and "Definition of done" to
Gemini as a read-only reviewer. Then a Claude run revises the plan from the review and writes
COUNCIL.md. Everything goes through ~/.council/scripts/ask_gemini.py, so the council's
deterministic privacy gate checks every brief. Unattended runs never pass --accept-warnings: a
WARN or BLOCK waits for you in the web UI. Projects with privacy "strict" are never sent.

item.json "council": {"state": ..., "note": ..., "session": ..., "at": ...}
  state None or "failed"  ask Gemini (a failure retries, then gives up and builds without review)
        "accepted"        you checked the gate's warnings in the UI: ask with --accept-warnings
        "warn", "blocked" the gate refused: waiting for you
        "reviewed"        Gemini answered (GEMINI-REVIEW.md): a Claude run revises the plan
        "done", "skipped" finished
"""
from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path

from common import NOWIN, python_exe, read_json, write_json, write_text

SCRIPT = Path.home() / ".council" / "scripts" / "ask_gemini.py"
REVIEW = "GEMINI-REVIEW.md"
SYNTHESIS = "COUNCIL.md"
TIMEOUT = 15 * 60


def wanted_file(lab: Path) -> Path:
    """state\\council.json next to lab\\: {slug: {"since": epoch}}, written by the web UI."""
    return lab.parent / "state" / "council.json"


def wanted(lab: Path) -> set[str]:
    data = read_json(wanted_file(lab), {})
    return set(data) if isinstance(data, dict) else set()


def set_wanted(lab: Path, slug: str, on: bool) -> None:
    data = read_json(wanted_file(lab), {})
    data = data if isinstance(data, dict) else {}
    if on:
        data.setdefault(slug, {"since": time.time()})
    else:
        data.pop(slug, None)
    write_json(wanted_file(lab), data)


def phase(item: dict, is_wanted: bool, has_plan: bool, steps_left: bool) -> str:
    """What the review needs next: "" (nothing), "ask", "ask_accept", "revise" or "wait" (for you)."""
    if not (is_wanted and has_plan and steps_left):
        return ""
    state = (item.get("council") or {}).get("state")
    return {"done": "", "skipped": "", "warn": "wait", "blocked": "wait", "reviewed": "revise",
            "accepted": "ask_accept"}.get(state, "ask")


def _section(text: str, heading: str) -> str:
    m = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    return m.group(1).strip() if m else ""


def make_brief(item_dir: Path) -> str:
    """What Gemini receives: the design and the steps, not your notes or the proposal's reasons."""
    proposal = (item_dir / "PROPOSAL.md").read_text(encoding="utf-8")
    progress = (item_dir / "PROGRESS.md").read_text(encoding="utf-8")
    plan = (item_dir / "PLAN.md").read_text(encoding="utf-8")
    steps = "\n".join(line for line in progress.splitlines() if re.match(r"\s*- \[[ xX]\]", line))
    return f"""# Council brief

## Your role
You are an independent reviewer. Another AI model (Claude) wrote the build plan below and will
revise it after reading your review. Think for yourself, disagree freely, and say where you are
unsure. Do not create, modify or delete files, and do not run commands. Everything you need is in
this message; do not look for files.

## Question
Review this plan for building an app before it is built step by step. Each step will be carried
out by a model with less thinking time that follows the plan closely and cannot run any code (the
user runs the tests later). Steps marked [x] are already built. Find:
- design mistakes, and choices that will be hard to change later
- missing pieces, a wrong order, or dependencies between steps that don't work
- steps that are too big (over about 600 new lines) or too vague to follow without redesigning
- security, privacy or legal problems
- simpler ways to get the same result
Refer to step numbers and section names.

## Context and constraints
### What the app is (from the approved proposal)
{_section(proposal, "What it is")}

### Definition of done
{_section(proposal, "Definition of done")}

### Steps
{steps}

### The plan
{plan}

## Answer format
Markdown, at most 1,200 words:
1. **Verdict**: is the plan sound enough to build from, and the three most important changes.
2. **Issues**: one bullet per issue: the step or section, what is wrong, what to do instead, and
   how sure you are.
3. **What is good and should stay.**
4. **Risks and unknowns.**
"""


def new_session(item_dir: Path) -> Path:
    base = item_dir / ".council" / f"{time.strftime('%Y-%m-%d')}-plan-review"
    session, n = base, 2
    while session.exists():
        session, n = base.with_name(f"{base.name}-{n}"), n + 1
    return session


def ask(item_dir: Path, session: Path, accept_warnings: bool = False) -> tuple[int, str]:
    """Run the council script once. Returns (exit code, its message). 0: the review is in
    session/01-gemini.md; 1: agy failed; 2: refused (privacy gate or setup); 3: too large."""
    if not SCRIPT.exists():
        return 2, f"the council script isn't installed ({SCRIPT.name} not found)"
    council_dir = item_dir / ".council"
    council_dir.mkdir(parents=True, exist_ok=True)
    if not (council_dir / ".gitignore").exists():
        write_text(council_dir / ".gitignore", "*\n")
    session.mkdir(parents=True, exist_ok=True)
    write_text(session / "00-brief.md", make_brief(item_dir))
    args = [python_exe(), str(SCRIPT), "ask", "--session", str(session.relative_to(item_dir)),
            "--prompt-file", str((session / "00-brief.md").relative_to(item_dir)), "--out", "01-gemini.md"]
    if accept_warnings:
        args.append("--accept-warnings")
    env = {**os.environ, "COUNCIL_PROJECT_ROOT": str(item_dir)}
    try:
        res = subprocess.run(args, cwd=item_dir, env=env, capture_output=True, timeout=TIMEOUT,
                             creationflags=NOWIN)
    except subprocess.TimeoutExpired:
        return 1, f"Gemini didn't answer within {TIMEOUT // 60} minutes"
    message = (res.stderr.decode("utf-8", "replace") or res.stdout.decode("utf-8", "replace")).strip()
    return res.returncode, message[-1500:]


def gate(session: Path) -> dict:
    """The privacy gate's record for the review request ({} if the gate didn't run)."""
    return read_json(session / "gate-01-gemini.json", {}) or {}


def record(item_dir: Path, item: dict, **fields) -> None:
    """Update item.json's "council" entry."""
    item["council"] = {**(item.get("council") or {}), **fields, "at": time.time()}
    write_json(item_dir / "item.json", item)


def run_review(item_dir: Path, item: dict, accept_warnings: bool, privacy: str, attempts_left: int) -> tuple[bool, str]:
    """Ask Gemini to review PLAN.md and record the outcome in item.json. Returns (ok, note)."""
    if privacy == "strict":
        record(item_dir, item, state="skipped", note="strict-privacy project: the plan is never sent")
        return True, "skipped: strict-privacy project"
    session = new_session(item_dir)
    code, message = ask(item_dir, session, accept_warnings)
    rel = session.relative_to(item_dir).as_posix()
    if code == 0 and (session / "01-gemini.md").exists():
        write_text(item_dir / REVIEW, (session / "01-gemini.md").read_text(encoding="utf-8"))
        meta = read_json(session / "meta.json", {})
        record(item_dir, item, state="reviewed", session=rel, model=meta.get("model", ""),
               note="Gemini reviewed the plan")
        return True, "Gemini reviewed the plan"
    verdict = gate(session).get("verdict")
    if code == 2 and verdict in ("WARN", "BLOCK"):
        record(item_dir, item, state="warn" if verdict == "WARN" else "blocked", session=rel,
               findings=gate(session).get("findings", [])[:20],
               note=f"the privacy gate said {verdict}; nothing was sent")
        return False, f"privacy gate {verdict}: waiting for you"
    if attempts_left <= 1:
        record(item_dir, item, state="skipped", session=rel,
               note=f"Gemini failed twice ({message[:300]}); building goes on without the review")
        return True, "Gemini failed twice: skipped"
    record(item_dir, item, state="failed", session=rel, note=message[:500])
    return False, f"Gemini failed: {message[:200]}"
