"""Approved work in lab\\<slug>\\ (SPEC.md section 5.3): setup, commits after each run, patches.

All of this is the runner's own deterministic code; Claude never runs git. Layout:
  lab\\<slug>\\PROPOSAL.md   frozen copy of the approved proposal
  lab\\<slug>\\item.json     runner metadata (kind, project, base commit, step bases, last run)
  lab\\<slug>\\PROGRESS.md   steps and state, written by Claude
  lab\\<slug>\\PLAN.md       the outline of every step, written by the plan (or outline) run
  lab\\<slug>\\steps\\NN-brief.md or NN-MM-brief.md   instructions for one step or a group of steps,
                                   written by a brief run; NN-report.md after each step
  lab\\<slug>\\repo\\ or app\\  the work, its own git repo with a baseline commit
  lab\\<slug>\\patches\\, alt-1\\, alt-2\\, REPORT.md
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import time
from pathlib import Path

import council
from common import LAB, NOWIN, read_json, write_json, write_text
from tasks import STEP_RE, Item, parse_groups, parse_progress

# A neutral identity for the lab copies' own commits; never the user's.
GIT_CFG = ["-c", "user.name=idle-runner", "-c", "user.email=idle-runner@localhost",
           "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", "-c", "core.hooksPath=NUL"]


def git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *GIT_CFG, *args], cwd=cwd, capture_output=True, check=check,
                          creationflags=NOWIN)


def where_it_lives(proposal_text: str, projects: dict) -> str | None:
    """The registered project a proposal works on, from its "Where it lives" section (None: new app)."""
    m = re.search(r"^## Where it lives\s*\n(.*?)(?=^## |\Z)", proposal_text, re.MULTILINE | re.DOTALL)
    section = m.group(1) if m else ""
    for name in projects:
        if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", section, re.IGNORECASE):
            return name
    return None


def setup_item(slug: str, proposal_path: Path, projects: dict, lab: Path = LAB) -> dict:
    """Create lab\\<slug>\\ for a newly approved proposal and return its item.json data."""
    item_dir = lab / slug
    text = proposal_path.read_text(encoding="utf-8")
    project = where_it_lives(text, projects)
    item_dir.mkdir(parents=True, exist_ok=False)
    write_text(item_dir / "PROPOSAL.md", text)
    item = {"slug": slug, "proposal": proposal_path.name, "created": time.time(),
            "project": project, "kind": "repo" if project else "app", "step_bases": {}, "last_run": None}
    work = item_dir / ("repo" if project else "app")
    work.mkdir()
    if project:
        source = Path(projects[project]["path"])
        item["project_path"] = str(source)
        item["base_commit"] = git(source, "rev-parse", "HEAD").stdout.decode().strip()
        archive = git(source, "archive", "--format=tar", "HEAD").stdout       # tracked files only
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(work, filter="data")
    git(work, "init", "-q")
    git(work, "add", "-A")
    message = f"baseline: {project} @ {item.get('base_commit', '')[:10]}" if project else "baseline: new app"
    git(work, "commit", "-q", "--allow-empty", "-m", message)
    item["baseline"] = head(work)
    save_item(item_dir, item)
    return item


def head(work: Path) -> str:
    return git(work, "rev-parse", "HEAD").stdout.decode().strip()


def workdir(item_dir: Path, item: dict) -> Path:
    return item_dir / ("repo" if item["kind"] == "repo" else "app")


def commit(work: Path, message: str) -> bool:
    """Commit everything in the lab copy. False if nothing changed."""
    git(work, "add", "-A")
    if not git(work, "status", "--porcelain").stdout.strip():
        return False
    git(work, "commit", "-q", "-m", message)
    return True


def export_patches(item_dir: Path, item: dict, step: int | None) -> list[str]:
    """Write patches\\all.patch (baseline..HEAD) and, for a step, patches\\NN.patch. Repo items only."""
    if item["kind"] != "repo":
        return []
    work, patches = workdir(item_dir, item), item_dir / "patches"
    patches.mkdir(exist_ok=True)
    written = []
    all_diff = git(work, "diff", "--binary", item["baseline"], "HEAD").stdout
    (patches / "all.patch").write_bytes(all_diff)
    written.append("all.patch")
    if step and str(step) in item["step_bases"]:
        diff = git(work, "diff", "--binary", item["step_bases"][str(step)], "HEAD").stdout
        if diff:
            (patches / f"{step:02d}.patch").write_bytes(diff)
            written.append(f"{step:02d}.patch")
    return written


def append_note(progress_path: Path, line: str) -> None:
    """Add a line under "## Notes for the next run" in PROGRESS.md (at the end if the heading is missing)."""
    if not progress_path.exists():
        return
    text = progress_path.read_text(encoding="utf-8")
    m = re.search(r"^## Notes for the next run[^\n]*\n", text, re.MULTILINE)
    if m:
        nxt = re.search(r"^## ", text[m.end():], re.MULTILINE)
        cut = m.end() + (nxt.start() if nxt else len(text) - m.end())
        text = text[:cut].rstrip("\n") + f"\n- {line}\n" + ("\n" + text[cut:] if nxt else "")
    else:
        text = text.rstrip("\n") + f"\n\n## Notes for the next run\n- {line}\n"
    write_text(progress_path, text)


def tick_finished_step(item_dir: Path, step: int, since: float) -> bool:
    """Tick step NN's box when its run finished the step but left the box empty: the line already
    ends in "done <date>" and steps\\NN-report.md was written during the run. Then the step counts as
    done instead of costing an Opus retry (2026-12-05: step 11 of the movie build)."""
    progress_path, report = item_dir / "PROGRESS.md", item_dir / "steps" / f"{step:02d}-report.md"
    if not (progress_path.exists() and report.exists() and report.stat().st_mtime >= since):
        return False
    lines = progress_path.read_text(encoding="utf-8").splitlines(keepends=True)
    for i, line in enumerate(lines):
        m = STEP_RE.match(line)
        if m and int(m.group(2)) == step and m.group(1) == " " and DONE_RE.search(m.group(3)):
            lines[i] = line.replace("[ ]", "[x]", 1)
            write_text(progress_path, "".join(lines))
            return True
    return False


DONE_RE = re.compile(r"\bdone\s+\(?\d{4}-\d{2}-\d{2}\)?\s*$", re.IGNORECASE)


def save_item(item_dir: Path, item: dict) -> None:
    write_json(item_dir / "item.json", item)


def load_item(item_dir: Path) -> dict | None:
    return read_json(item_dir / "item.json", None)


def load_items(lab: Path = LAB) -> dict[str, Item]:
    """Every lab item, with its parsed PROGRESS.md and whether its last run was cut short."""
    items = {}
    if not lab.exists():
        return items
    reviews = council.wanted(lab)
    for item_dir in sorted(p for p in lab.iterdir() if p.is_dir()):
        item = load_item(item_dir)
        if item is None:
            continue
        progress_file = item_dir / "PROGRESS.md"
        progress = parse_progress(progress_file.read_text(encoding="utf-8")) if progress_file.exists() else None
        last = item.get("last_run") or {}
        interrupted = last.get("stop", "") if last and not last.get("ok") and not \
            str(last.get("stop", "")).startswith("finished") else ""
        plan_file = item_dir / "PLAN.md"
        needs_outline = progress is not None and not plan_file.exists()
        groups = parse_groups(plan_file.read_text(encoding="utf-8")) if plan_file.exists() else None
        review = council.phase(item, item_dir.name in reviews, plan_file.exists(),
                               bool(progress and any(not s.done for s in progress.steps)))
        items[item_dir.name] = Item(item_dir.name, progress, interrupted, needs_outline, review,
                                    briefs_written(item_dir), groups or (),
                                    needs_groups=plan_file.exists() and groups is None)
    return items


BRIEF_RE = re.compile(r"^(\d+)(?:-(\d+))?-brief\.md$")


def brief_path(item_dir: Path, first: int, last: int | None = None) -> Path:
    """steps\\NN-brief.md (one step) or steps\\NN-MM-brief.md (a group of steps sharing one brief):
    the brief run's instructions, which the step runs follow."""
    name = f"{first:02d}-brief.md" if last in (None, first) else f"{first:02d}-{last:02d}-brief.md"
    return item_dir / "steps" / name


def draft_path(brief: Path) -> Path:
    """Where a brief cut short by quota waits for the next brief run to finish it."""
    return brief.with_name(brief.name[:-len(".md")] + ".draft.md")


def settle_brief(brief: Path, draft: Path, ok: bool, written: bool) -> None:
    """After a brief run: a finished brief replaces its draft. A brief cut short by quota becomes the
    draft the next brief run finishes, so its work isn't lost (2026-12-04: one was deleted at the 80%
    cap). Anything else half-written is removed, since step runs would follow it."""
    if ok:
        draft.unlink(missing_ok=True)
    elif brief.exists():
        if written:
            os.replace(brief, draft)
        else:
            brief.unlink()


def md_sections(text: str) -> list[tuple[str, str]]:
    """(heading, body) of each "## " section of a Markdown file, in order."""
    parts = re.split(r"^## +(.*?)\s*$", text, flags=re.MULTILINE)
    return [(parts[i], parts[i + 1].strip()) for i in range(1, len(parts) - 1, 2)]


def step_title(text: str, width: int = 90) -> str:
    """A step line's name, without its file list and cost: "Metadata cache and TMDB"."""
    head = re.sub(r"\s*\(about [^)]*\)\s*$", "", text).split(":", 1)[0].strip()
    return head if len(head) <= width else head[:width - 1] + "…"


def brief_context(item_dir: Path, first: int, last: int) -> str:
    """What a brief run needs from PLAN.md and PROGRESS.md, so it doesn't read them whole (40k and
    20k characters for the movie build): the conventions, the shared design, the outline of its own
    steps, all steps at a glance, and the notes for the next run."""
    out = []
    plan_file, progress_file = item_dir / "PLAN.md", item_dir / "PROGRESS.md"
    plan = plan_file.read_text(encoding="utf-8") if plan_file.exists() else ""
    progress_text = progress_file.read_text(encoding="utf-8") if progress_file.exists() else ""
    for heading, body in md_sections(plan):
        m = re.match(r"Step (\d+)", heading)
        if heading.lower().startswith(("conventions", "shared design")) or (m and first <= int(m.group(1)) <= last):
            out.append(f"### From PLAN.md: {heading}\n\n{body}")
    steps = parse_progress(progress_text).steps if progress_text else []
    if steps:
        out.append("### All steps at a glance (from PROGRESS.md)\n\n" + "\n".join(
            f"- [{'x' if s.done else ' '}] {s.n:02d} {step_title(s.text)}" for s in steps))
    for heading, body in md_sections(progress_text):
        if heading.lower().startswith("notes for the next run") and body:
            out.append(f"### From PROGRESS.md: Notes for the next run\n\n{body}")
    return "\n\n".join(out) if out else "(PLAN.md and PROGRESS.md are missing; read the files in this folder.)"


def briefs_written(item_dir: Path) -> dict[int, str]:
    """{step: name of the brief file covering it}, from the non-empty briefs in steps\\."""
    found: dict[int, str] = {}
    steps = item_dir / "steps"
    for path in sorted(steps.glob("*-brief.md")) if steps.exists() else []:
        m = BRIEF_RE.match(path.name)
        if m and path.stat().st_size > 0:
            first = int(m.group(1))
            last = int(m.group(2)) if m.group(2) else first
            for n in range(first, max(first, last) + 1):
                found[n] = path.name
    return found


def changed_files(work: Path, since: str) -> list[str]:
    """Files of the lab copy changed since commit `since` (the runner commits after every run), as
    paths from the item folder: app\\src\\x.py."""
    out = git(work, "-c", "core.quotepath=false", "diff", "--name-only", since, "HEAD", check=False)
    names = out.stdout.decode("utf-8", "replace").splitlines() if out.returncode == 0 else []
    return [f"{work.name}\\" + n.strip().replace("/", "\\") for n in names if n.strip()]


def steps_of_brief(item_dir: Path, brief: str) -> list[int]:
    """The unticked steps that follow the brief file `brief` (NN-MM-brief.md)."""
    progress_file = item_dir / "PROGRESS.md"
    steps = parse_progress(progress_file.read_text(encoding="utf-8")).steps if progress_file.exists() else []
    covered = briefs_written(item_dir)
    return [s.n for s in steps if not s.done and covered.get(s.n) == brief]


def base_usable(base: dict | None, brief: str, model: str, effort: str | None, now: float,
                idle_minutes: float, brief_changed: float | None = None) -> bool:
    """Can a step start as a copy of the saved base conversation (item.json "base_session")? Only for
    the brief it read, with the same model and effort (a cache belongs to one model), and only while
    its cache lives: a base unused for idle_minutes, or older than its brief, is rebuilt instead."""
    if not base or base.get("brief") != brief or base.get("model") != model or base.get("effort") != effort:
        return False
    if brief_changed is not None and brief_changed > base.get("created", 0):
        return False
    return now - base.get("used", 0) < idle_minutes * 60


def fork_changes(item_dir: Path, work: Path, base: dict) -> str:
    """What changed since the base conversation read its files, for the step run that copies it."""
    since = base.get("created", 0)
    steps = item_dir / "steps"
    reports = sorted(p.name for p in steps.glob("*-report.md") if p.stat().st_mtime > since) \
        if steps.exists() else []
    files = changed_files(work, base["commit"]) if base.get("commit") else []
    parts = []
    if reports:
        parts.append("Steps were done since then: read their reports first ("
                     + ", ".join(f"`steps\\{r}`" for r in reports) + ").")
    if files:
        shown = files[:40]
        parts.append("These files changed since then, so read again any of them you need before using "
                     "or editing it: " + ", ".join(f"`{f}`" for f in shown)
                     + (f", and {len(files) - len(shown)} more (see the reports)." if len(files) > len(shown) else "."))
    return " ".join(parts) or "Nothing has changed since then."


def remove_item(slug: str, lab: Path = LAB) -> None:
    shutil.rmtree(lab / slug, ignore_errors=True)


def project_deny_rules(project: dict) -> list[str]:
    """The deny rules in the project's own .claude\\settings.json, plus projects.toml's extra_deny."""
    rules = list(project.get("extra_deny", []))
    settings = Path(project["path"]) / ".claude" / "settings.json"
    try:
        rules += json.loads(settings.read_text(encoding="utf-8")).get("permissions", {}).get("deny", [])
    except (OSError, ValueError):
        pass
    return rules
