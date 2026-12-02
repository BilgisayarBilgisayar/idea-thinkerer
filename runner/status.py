"""Render STATUS.md: what needs you, usage, the last decision, recent runs, proposals, inbox."""
from __future__ import annotations

import time

from common import ROOT, local, minutes, write_text
from decide import WEEK, Decision
from tasks import Proposal
from usage import Reading


def render(cfg: dict, reading: Reading | None, decision: Decision | None, runs: list[dict],
           proposals: list[Proposal], inbox: list[tuple[str, str]], inbox_map: dict,
           attempts: dict, problems: list[str], paused: bool, now: float | None = None,
           work: list[dict] | None = None, projects: list | None = None) -> str:
    """work: one dict per lab item: slug, title, state, done, total, question, where.
    projects: audits.ProjectAudits records for the registered projects."""
    work, projects = work or [], projects or []
    now = now or time.time()
    q, max_attempts = cfg["quota"], cfg["runs"]["max_attempts"]
    out = ["# Idle scheduler status", "",
           f"Updated {local(now)}." + (" **Paused:** delete the `PAUSE` file to resume." if paused else ""),
           "", "## Needs you", ""]

    needs = list(problems)
    for w in work:
        if w["state"] == "BLOCKED":
            needs.append(f"**{w['title']}** is blocked and needs your answer: {w['question'] or '(see PROGRESS.md)'} "
                         f"Answer in [lab/{w['slug']}/PROGRESS.md](lab/{w['slug']}/PROGRESS.md), then set "
                         "`State: ACTIVE` there.")
        elif w["state"] == "DONE":
            needs.append(f"**{w['title']}** is finished and ready for your review: "
                         f"[lab/{w['slug']}/REPORT.md](lab/{w['slug']}/REPORT.md)")
    waiting = [p for p in proposals if p.status == "PROPOSED"]
    if waiting:
        needs.append(f"{len(waiting)} proposal(s) waiting for your review: "
                     + ", ".join(f"[{p.title}](ideas/proposals/{p.name})" for p in waiting))
    for key, n in attempts.items():
        if n >= max_attempts:
            kind, _, what = key.partition(":")
            needs.append(f"The {kind} task for \"{what[:80]}\" failed {n} times and is skipped until "
                         "you look at it (see the latest log in `logs\\`).")
    if any(r.get("sandbox_enabled") for r in runs[-5:]):
        needs.append("Claude Code now reports a working sandbox. Allowing a shell in idle runs is "
                     "your decision (SPEC.md section 6).")
    out += [f"- {n}" for n in needs] or ["Nothing."]

    out += ["", "## Usage", ""]
    if reading is None:
        out.append("No reading yet.")
    else:
        five, seven = reading.five_hour, reading.seven_day
        if five:
            when = (f"resets {local(five.resets_at, '%H:%M')}, in {minutes(five.resets_at - now)}"
                    if five.resets_at > now else f"window ended {local(five.resets_at, '%H:%M')}")
            out.append(f"- 5-hour window: **{five.util:g}%** used ({when})")
        if seven:
            fraction = min(1.0, max(0.0, 1 - (seven.resets_at - now) / WEEK))
            out.append(f"- 7-day window: **{seven.util:g}%** used (resets {local(seven.resets_at, '%a %H:%M')}; "
                       f"pace line now {q['weekly_ceiling'] * fraction:.0f}%)")
        out.append(f"- Reading taken {local(reading.at, '%H:%M')} ({reading.source}).")

    out += ["", "## Last decision", ""]
    if decision:
        line = f"**{decision.action}**: " + "; ".join(decision.reasons)
        if decision.bypassed:
            line += f" (manual run, bypassed: {', '.join(decision.bypassed)})"
        out.append(line)
    else:
        out.append("None yet.")

    out += ["", "## Recent runs", ""]
    if runs:
        out += ["| Started | Task | Result | 5-hour usage | Log |", "|---|---|---|---|---|"]
        for r in reversed(runs[-10:]):
            used = (f"{r['usage_before']:g}% → {r['usage_after']:g}%"
                    if r.get("usage_before") is not None and r.get("usage_after") is not None else "-")
            result = ("ok" if r.get("ok") else "FAILED") + f" ({r.get('stop', '')})"
            out.append(f"| {local(r['started'])} | {r['kind']}: {r['title'][:60]} | {result} | {used} "
                       f"| `{r.get('log', '').replace(str(ROOT) + chr(92), '')}` |")
    else:
        out.append("None yet.")

    out += ["", "## Approved work", ""]
    if work:
        out += ["| Item | State | Steps done | Where |", "|---|---|---|---|"]
        for w in work:
            out.append(f"| [{w['title']}](lab/{w['slug']}/PROGRESS.md) | {w['state'] or 'setting up'} "
                       f"| {w['done']} of {w['total']} | {w['where']} |")
    else:
        out.append("None yet.")

    out += ["", "## Projects and audits", ""]
    if projects:
        out += ["| Project | Audits | Note |", "|---|---|---|"]
        for pa in projects:
            if not pa.git:
                state, note = "-", "not a git repository; audits need `git init` and a first commit"
            elif not pa.has_audits:
                state, note = "none yet", "an audit-setup proposal comes first"
            else:
                state = f"{len(pa.scopes)} ({len(pa.stale)} stale)" if pa.stale else f"{len(pa.scopes)}, all current"
                note = ""
            out.append(f"| {pa.name} | {state} | {note} |")
    else:
        out.append("No projects registered in `projects.toml`.")

    out += ["", "## Proposals", ""]
    if proposals:
        out += ["| Proposal | Status | Origin | Priority |", "|---|---|---|---|"]
        for p in proposals:
            out.append(f"| [{p.title}](ideas/proposals/{p.name}) | {p.status} | {p.origin} "
                       f"| {p.priority or ''} |")
    else:
        out.append("None yet.")

    pending = [line for _, line in inbox if line not in inbox_map]
    out += ["", "## Inbox", "",
            f"{len(pending)} of {len(inbox)} idea(s) have no proposal yet."
            + (f" Next: \"{pending[0][:100]}\"" if pending else ""), ""]
    return "\n".join(out)


def write_status(text: str) -> None:
    write_text(ROOT / "STATUS.md", text)
