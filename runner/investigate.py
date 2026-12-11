"""When a run gets stuck (SPEC.md 5.8, part 6; PRODUCT.md 10.7, "Investigate this with Claude").

When an item becomes BLOCKED, the runner writes lab\\<slug>\\INVESTIGATE.md itself, with no Claude
run: the question, the run's notes, the commands that failed (from its log), the approaches it tried
(alt-*\\WHY.md), where the brief is, the rules in effect, the part's lines of MAP.md with its audits,
and where the work is. A chat you open in VS Code reads it, so you don't explain the problem from
scratch. Once the problem is solved or decided there, that chat writes the answer to the run's
question into INVESTIGATE-ANSWER.md, and the page offers it as your answer. No run may write either
file (idle_runner.lab_protected). When you answer, both move to .investigate\\<time>\\.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path

import audits
import claude_run
import lab
import maps
import rules
from common import write_text
from conversation import section
from tasks import parse_progress

NOTE = "INVESTIGATE.md"
ANSWER = "INVESTIGATE-ANSWER.md"
OLD = ".investigate"
MAX_COMMANDS = 8
MAX_WHY = 3000
MAX_ANSWER = 20000


def blocked(item_dir: Path) -> bool:
    f = item_dir / "PROGRESS.md"
    return f.exists() and parse_progress(f.read_text(encoding="utf-8")).state == "BLOCKED"


def line(item_dir: Path) -> str:
    """What you paste into a new chat in VS Code, opened on the item's folder."""
    return (f"Read {item_dir / NOTE} and help me with the problem it describes. When it's solved or decided, "
            f"write the answer to its question into {item_dir / ANSWER}.")


def answer(item_dir: Path) -> tuple[str, float] | None:
    """The answer your chat wrote (text, when), while the item still waits for one."""
    f = item_dir / ANSWER
    if not f.is_file() or not blocked(item_dir):
        return None
    text = f.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").strip()
    return (text[:MAX_ANSWER], f.stat().st_mtime) if text else None


def put_away(item_dir: Path, now: float | None = None) -> None:
    """The question is answered: its note and the chat's answer move to .investigate\\<time>\\."""
    files = [item_dir / n for n in (NOTE, ANSWER) if (item_dir / n).exists()]
    if not files:
        return
    dest = item_dir / OLD / time.strftime("%Y-%m-%d-%H%M%S", time.localtime(now))
    dest.mkdir(parents=True, exist_ok=True)
    for f in files:
        shutil.move(str(f), str(dest / f.name))


def where_it_stopped(progress, phase: str, step: int | None, last: int | None = None) -> str:
    texts = {s.n: lab.step_title(s.text, 120) for s in progress.steps}
    if phase == "step" and step:
        return f"step {step:02d}" + (f", {texts[step]}" if step in texts else "")
    if phase == "brief" and step:
        return f"the brief for step {step:02d}" + (f" to {last:02d}" if last and last > step else "")
    return {"plan": "planning", "outline": "planning", "map": "drawing the map", "report": "the final report",
            "change": "answering a change", "guide": "writing the guide book"}.get(phase, phase or "a run")


def failed_commands(log: str | Path | None, had_shell: bool) -> str:
    if not log or not Path(log).exists():
        return "The run's log isn't known, so its commands can't be listed."
    cmds = claude_run.bash_commands(log)
    if not cmds:
        return ("The run had no shell: it wrote code without running it." if not had_shell else
                "The run ran no commands.")
    bad = [c for c in cmds if c["ok"] is False][-MAX_COMMANDS:]
    head = f"From the run's log (`{log}`), {len(cmds)} commands ran"
    if not bad:
        return head + ", and none failed."
    return (head + f"; the last {len(bad)} that failed, oldest first:\n\n"
            + "\n".join("- `" + " ".join(c["cmd"].split())[:300].replace("`", "'") + "`" for c in bad))


def tried(item_dir: Path, work: Path) -> str:
    out = []
    for f in sorted({*item_dir.glob("alt-*/WHY.md"), *work.glob("alt-*/WHY.md")}):
        text = f.read_text(encoding="utf-8", errors="replace").strip()
        cut = text if len(text) <= MAX_WHY else text[:MAX_WHY].rsplit("\n", 1)[0] + "\n\n(cut short)"
        out.append(f"### `{f.parent.relative_to(item_dir) if f.is_relative_to(item_dir) else f.parent}`\n\n{cut}")
    return "\n\n".join(out) or "None: it stopped before trying another way."


def on_the_map(item_dir: Path, work: Path, progress, steps: list[int]) -> str:
    f = item_dir / maps.MAP
    if not f.exists():
        return "This work has no map."
    try:
        m = maps.parse(f.read_text(encoding="utf-8"))
    except maps.MapError:
        return f"Its map, `{f}`, can't be read."
    ids = [maps.part_tag(s.text) for s in progress.steps if s.n in steps]
    ids = list(dict.fromkeys(p for p in ids if p in m.index))
    if not ids:
        return f"The step names no part on the map (`{f}`)."
    units = {u.scope: u for u in audits.read_units(work)} if (work / audits.AUDITS).is_dir() else {}
    out = []
    for pid in ids:
        p = m.index[pid]
        lines = [f"- {p.id}: {p.name}" + (f" | {p.line}" if p.line else "")]
        if p.code:
            lines.append(f"  code: {', '.join(p.code)}")
        if p.note:
            lines.append(f"  note: {p.note}")
        found = maps.code_units(p.code, list(units))
        audit = ("Its audits: " + ", ".join(f"`{units[s].path}` ({'out of date' if units[s].stale else 'current'})"
                                            for s in found) if found else
                 "No audit covers its code yet." if units else "The work has no audits.")
        out.append("```\n" + "\n".join(lines) + "\n```\n\n" + audit)
    return f"From `{f}`:\n\n" + "\n\n".join(out)


def rules_text(eff: rules.Effective, item: dict) -> str:
    out = [f"- {rules.LABELS[k]}: {rules.describe(k, eff)}" for k in rules.KINDS]
    if eff.strict:
        pats = list(eff.values["never_read"]) + list(eff.project_deny)
        out.append(f"\n**{item.get('project') or 'This project'} is private (strict).** Don't read its data files, "
                   "and don't send anything from it to a website or another AI service. The files no run reads:\n"
                   + "\n".join(f"- `{p}`" for p in pats[:60]))
    return "\n".join(out)


def write(item_dir: Path, item: dict, work: Path, eff: rules.Effective, *, phase: str = "",
          step: int | None = None, last: int | None = None, log: str | Path | None = None,
          had_shell: bool = False, now: float | None = None) -> Path | None:
    """INVESTIGATE.md for an item that is BLOCKED (None if it isn't). A note and an answer left from
    an earlier question are put away first."""
    progress_file = item_dir / "PROGRESS.md"
    text = progress_file.read_text(encoding="utf-8") if progress_file.exists() else ""
    progress = parse_progress(text)
    if progress.state != "BLOCKED":
        return None
    put_away(item_dir, now)
    proposal = item_dir / "PROPOSAL.md"
    heading = proposal.read_text(encoding="utf-8").splitlines()[:1] if proposal.exists() else []
    title = (heading[0].lstrip("# ").strip() if heading and heading[0].startswith("#") else
             item.get("slug") or item_dir.name)
    steps = list(range(step, (last or step) + 1)) if step else []
    brief = lab.briefs_written(item_dir).get(step) if step else None
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(now))
    if item.get("kind") == "repo":
        place = (f"- The code: `{work}`, a copy of {item.get('project', 'the project')} made from commit "
                 f"{str(item.get('base_commit', ''))[:10]}, as a git repository with one commit per step. The "
                 f"real project, `{item.get('project_path', '')}`, isn't changed by the runs.")
    else:
        place = f"- The code: `{work}`, a git repository with one commit per step."
    body = f"""# Investigate: {title}

The idea thinkerer's run on this work got stuck and asked the user a question. The runner wrote this
note on {when}, from what that run left behind, so this chat starts from there. Help the user solve
the problem or decide it. Change files here only when the user asks you to.

## The question

{progress.question.strip() or "(The run set BLOCKED without a question: see its notes below.)"}

## Where it stopped

At {where_it_stopped(progress, phase, step, last)}.

## What the run noted

{section(text, "Notes for the next run") or "Nothing."}

## Commands that failed

{failed_commands(log, had_shell)}

## Approaches it tried

{tried(item_dir, work)}

## The brief

{f"`{item_dir / 'steps' / brief}`, and the step's section in `{item_dir / 'PLAN.md'}`." if brief else
 f"No brief covers it; the plan is `{item_dir / 'PLAN.md'}`."}

## On the map

{on_the_map(item_dir, work, progress, steps)}

## The rules runs work under

{rules_text(eff, item)}

Runs work in a sandbox: they see only this folder and can't start Windows programs. A problem
outside that (a licence, setting up the PC, hardware, an account, a tool that won't run there) is
what this chat is for.

## Where the work is

{place}
- The plan and progress: `{item_dir / 'PLAN.md'}`, `{progress_file}`; each step's report in
  `{item_dir / 'steps'}`.

## When it's solved or decided

Write the answer to the question above into `{item_dir / ANSWER}`: what the next run should do now,
in a few lines, as the user would answer it. The user sees it on the idea's page and sends it with
one click. Don't edit `PROGRESS.md` yourself.
"""
    write_text(item_dir / NOTE, body)
    return item_dir / NOTE


def ensure(item_dir: Path, item: dict, work: Path, eff: rules.Effective) -> None:
    """Every pass, for free: a BLOCKED item without its note gets one (from its last run), and an item
    no longer blocked has its note put away."""
    if blocked(item_dir):
        if not (item_dir / NOTE).exists():
            last = item.get("last_run") or {}
            write(item_dir, item, work, eff, phase=last.get("phase", ""), step=last.get("step"),
                  last=last.get("last"), log=last.get("log"), had_shell=bool(last.get("shell")))
    elif (item_dir / NOTE).exists() or (item_dir / ANSWER).exists():
        put_away(item_dir)
