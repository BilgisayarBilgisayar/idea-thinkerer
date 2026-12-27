"""A first report (G6b brief, step 126; RECIPE 4.7, 21.5): once every step of a build is ticked and nothing else is due,
the program writes `REPORT.md` in the work's folder, what nobody checked first, and the build waits for the user to try
the app. No run, no tokens. The final check isn't here yet (step 47). The part only reads."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ..config import Config
from ..store import files, history, journal, plans, timeline
from ..store import work as work_store
from ..store.work import Work
from . import acceptance, briefs, plan, work_runs
from .work_runs import Build, Wait, bytes_of, code_of, rows, table, text_of

if TYPE_CHECKING:
    from ..context import Context

REPORT = "REPORT.md"
SAID = "{title} is built. The report says how to open it and what nobody has checked."
FINAL = "Nobody but its builder has looked at the whole app: the final check isn't built yet."
NO_REPORT = "There is no report yet, so there is nothing to try."
ALREADY = "This is already marked as done."
_NAMES = {"plan": "the check of the plan", "brief": "the check of the instructions for {}",
          "acceptance": "the second check of the tests for {}", "group": "the check of {}",
          "unread": "the second reading of {}", "fix": "the check of the fix for {}",
          "should": "the smaller things the check of {} advised", "settle": "the decision on the check of {}"}
_FORMS = {"page": "web page", "windows": "Windows program", "android": "Android app"}


def _named(key: str, groups: dict[int, str]) -> str:
    """A key of `item.json` ("plan", "brief-03", "step-02") in plain words."""
    kind, _, number = key.partition("-")
    n = int(number) if number.isdigit() else 0
    label = f"step {n:02d}"
    return _NAMES.get(kind, "{}").format(label if kind == "step" else groups.get(n, label))


def _unchecked(ctx: Context, work: Work, planned: str) -> list[str]:
    """Everything nobody checked, a key or secret in the app before all else."""
    item = work.item
    groups = {g.first: briefs._label(g) for g in briefs.groups(work)}
    listed = item.get("noted")                              # "<gate>: <what it found>"
    noted = [str(line).partition(": ")[2] or str(line) for line in (listed if isinstance(listed, list) else [])]
    keys = [line for line in noted if "a key or secret" in line]
    named = {str(r.get("key")) for r in (*rows(item, "owed"), *rows(item, "unchecked"))} | set(table(item, "checks"))
    out = [*keys, FINAL]
    out += [f"Nobody has checked the code of {label}." for n, label in groups.items() if f"group-{n:02d}" not in named]
    for name, said in (("owed", "Still to be done"), ("unchecked", "Never done")):
        out += [f"{said}: {_named(str(r.get('key')), groups)} ({r.get('why')})." for r in rows(item, name)]
    for row in rows(item, "gaps"):
        what = re.sub(r" \(run [^)]*\)$", "", str(row.get("what")))
        out.append(f"Missing in {_named(str(row.get('where')), groups)}: {what}")
    out += [f"Skipped: {_named(key, groups)} ({row.get('run')})." for key, row in table(item, "checks").items()
            if isinstance(row, dict) and row.get("by") == "skipped"]
    texts = {p.id: p.text for p in plans.promises(planned)}
    out += [f"No test for promise {i}: {texts[i]}" for i in acceptance.promises_left(ctx, work)]
    return [f"- {line}" for line in (*out, *(line for line in noted if line not in keys))]


def _open(work: Work, facts: plans.Facts) -> list[str]:
    code = code_of(work)
    page = next((code / s.at for s in facts.starts if plans.one_file(s)), code / "index.html")
    if page.is_file():
        out = [f"Open this file in your browser: `{page}`"]
    else:
        out = [f"- The {_FORMS.get(s.form, s.form)}: in the folder `{code}`, run `{s.command}`"
               + (f"; then open `{s.at}`" if s.at.startswith("http") else f"; it makes `{s.at}`" if s.at else "")
               for s in facts.starts]
    if not out:
        out = [f"There is nothing to start: {facts.start_why}" if facts.start_why
               else "The plan doesn't say how to start it."]
    return [f"First install this: {facts.install}", *out] if facts.install else out


def text(ctx: Context, work: Work, title: str) -> str:
    """REPORT.md."""
    planned = plan.doc(work.dir / plan.PLAN)[0]
    steps = work.progress.steps if work.progress else []
    tests = acceptance.listed(work.dir).get("tests", [])
    promised = []
    for p in plans.promises(planned):
        where = ", ".join(f"`{t['target']}`" for t in tests if p.id in t["promises"])
        how = f"tested by {where}" if where else "for you to judge" if p.judged else "no test"
        promised.append(f"- {p.id}: {p.text} ({how})")
    untested = []
    for step in steps:
        said = text_of(bytes_of(work_store.report_path(work.dir, step.n)))
        untested += [f"### Step {step.n:02d}\n{body}" for head, body in work_store.md_sections(said)
                     if head.strip().lower() == "not tested" and body and not work_store.NONE_RE.fullmatch(body)]
    sections = (
        ("Not checked", _unchecked(ctx, work, planned)),
        ("How to open it", _open(work, plans.facts(planned))),
        ("What was built", [*(f"- Step {s.n:02d}: {work_store.step_title(s.text)}" for s in steps),
                            "", f"The code is in `{code_of(work)}`."]),
        ("What was promised", promised or ["The plan names no promises."]),
        ("Calls I made", [f"- Step {c.step:02d}: {c.text}" for c in work_store.calls_of(work.dir)]),
        ("Not tested", untested))
    return "\n".join([f"# {title}", *(f"\n## {name}\n" + "\n".join(lines or ["none"]) for name, lines in sections), ""])


def write(ctx: Context, build: Build) -> None:
    """The report, the line in the app's conversation that says it is there, and both into the history."""
    app, path = build.work.app, build.work.dir / REPORT
    said = text(ctx, build.work, build.title)
    with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT):
        files.write_text(path, said)
        timeline.append(ctx, {"who": "app", "kind": "report", "text": SAID.format(title=build.title),
                              "ref": f"work/{build.work.id}/{REPORT}"}, app=app)
    history.commit(ctx, "projects", f"Report: {app}", [path, timeline.path(ctx, app=app)])


def report_part(ctx: Context, cfg: Config, work: Work) -> Wait | None:
    """Every step ticked: the report is due (`build`'s upkeep writes it), then the user tries the app."""
    progress = work.progress
    if progress is None or not progress.steps or progress.state == "DONE" or not all(s.done for s in progress.steps):
        return None
    if progress.state == "BLOCKED":
        return Wait("blocked", {"question": progress.question})
    path = work.dir / REPORT
    return Wait("to_try", {"path": str(path)}) if path.is_file() else Wait("building", {"report": "due"})


def tried(ctx: Context, app: str, work: str, said: str = "") -> str:
    """The user tried the app: the work is done and gets no more runs (B036). One action, so it can be taken back; what
    they said is their message in the conversation. WorkError with no report yet, or when it is done already."""
    folder = work_store.work_dir(ctx, app, work)
    progress, said = folder / work_store.PROGRESS, said.strip()
    with journal.action(ctx, "tried", f"Tried {app}", [progress], app=app) as act:
        with ctx.lock(work_store.lock_key(app, work)):
            if not (folder / REPORT).is_file():
                raise work_store.WorkError(NO_REPORT)
            before, newline = files.read_doc(progress)
            if work_store.parse_progress(before).state == "DONE":
                raise work_store.WorkError(ALREADY)
            files.write_doc(progress, work_store.set_state(before, "DONE"), newline)
        if said:
            act.appended(timeline.append(ctx, {"who": "you", "kind": "message", "text": said}, app=app), app=app)
    history.commit(ctx, "projects", f"Tried: {app}", [progress, timeline.path(ctx, app=app)])
    return "Marked as done."
