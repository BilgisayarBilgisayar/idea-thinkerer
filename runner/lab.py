"""Approved work in lab\\<slug>\\ (SPEC.md section 5.3): setup, commits after each run, patches.

All of this is the runner's own deterministic code; Claude never runs git. Layout:
  lab\\<slug>\\PROPOSAL.md   frozen copy of the approved proposal
  lab\\<slug>\\item.json     runner metadata (kind, project, base commit, step bases, last run)
  lab\\<slug>\\PROGRESS.md   steps and state, written by Claude
  lab\\<slug>\\PLAN.md       the outline of every step, written by the plan (or outline) run
  lab\\<slug>\\steps\\NN-brief.md or NN-MM-brief.md   instructions for one step or a group of steps,
                                   written by a brief run; NN-report.md after each step
  lab\\<slug>\\GUIDE.md      the guide book: the finished product from the user's side
  lab\\<slug>\\GUIDE-CHANGE.md, .guide\\   the discussion of the user's edit; the runner's guide records
  lab\\<slug>\\DESIGN.md, design\\   the look: three looks offered, the mock written from the pick, and
                                   the runner's pictures of them (shots.py)
  lab\\<slug>\\attachments\\  files you attached, with NOTES.md (attachments.py); never changed by runs
  lab\\<slug>\\repo\\ or app\\  the work, its own git repo with a baseline commit
  lab\\<slug>\\patches\\, alt-1\\, alt-2\\, REPORT.md
"""
from __future__ import annotations

import difflib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import time
from pathlib import Path

import attachments
import audits
import council
import maps
import rules
import shots
from common import LAB, NOWIN, PROJECT_DATA, read_json, write_json, write_text
from tasks import STEP_RE, Item, is_look_step, parse_groups, parse_progress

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
    exclude_packages(work)
    git(work, "add", "-A")
    message = f"baseline: {project} @ {item.get('base_commit', '')[:10]}" if project else "baseline: new app"
    git(work, "commit", "-q", "--allow-empty", "-m", message)
    item["baseline"] = head(work)
    # The files you attached to the idea or the proposal (copied: if setup fails they stay where they were).
    attachments.merge(proposal_path.parent.parent / attachments.ATTACH / proposal_path.stem,
                      item_dir / attachments.ATTACH, move=False)
    save_item(item_dir, item)
    ensure_audits(item_dir, item, projects)
    return item


def ensure_audits(item_dir: Path, item: dict, projects: dict) -> bool:
    """Give the lab copy its own .claude_audits\\ (SPEC.md 5.8, part 1). Free, and safe to call on
    every pass, which is how items set up before 2026-12-11 get theirs.
    - A copy of a project with audits gets that project's audits (audits.copy_project_audits), and
      keeps the units you approved for it: item.json "audit_units" lists them.
    - Anything else gets its units by rule ("audit_units": "rule"), and the next catch-up run writes
      them before the next brief.
    The folder's .gitignore holds `*`, so audits never reach the copy's history or its patches.
    Returns True if it set anything up."""
    work = workdir(item_dir, item)
    if (work / audits.AUDITS).is_dir() or not (work / ".git").is_dir():
        return False
    audits.init_folder(work)
    project = projects.get(item.get("project") or "") if item.get("kind") == "repo" else None
    source = Path(project["path"]) if project else None
    if source and audits.read_units(source):
        audits.copy_project_audits(source, item["base_commit"], work, item["baseline"])
        item["audit_units"] = [u.scope for u in audits.read_units(source)]
    else:
        item["audit_units"] = "rule"
    save_item(item_dir, item)
    return True


def audit_todo(item_dir: Path, item: dict) -> dict[str, list[str]]:
    """The copy's audits that need a run (audits.lab_state), by the units it keeps."""
    units = item.get("audit_units")
    return audits.lab_state(workdir(item_dir, item), item.get("baseline"),
                            units if isinstance(units, list) else None)


def head(work: Path) -> str:
    return git(work, "rev-parse", "HEAD").stdout.decode().strip()


def workdir(item_dir: Path, item: dict) -> Path:
    return item_dir / ("repo" if item["kind"] == "repo" else "app")


def data_in_copy(item_dir: Path, item: dict, patterns: list[str]) -> list[str]:
    """The copy check for a strict-privacy project (SPEC.md section 6): files that came from the
    project (the copy's baseline commit) and match the project's data rules (rules.data_patterns).
    They must never be in a run's folder, so no run starts while there are any. A copy that can't
    be read counts as holding data."""
    if not patterns:
        return []
    p = git(workdir(item_dir, item), "ls-tree", "-r", "-z", "--name-only", item.get("baseline") or "-", check=False)
    if p.returncode != 0:
        return ["(the copy's files couldn't be listed)"]
    files = [f for f in p.stdout.decode("utf-8", "replace").split("\0") if f]
    return [f for f in files if rules.is_data(f, patterns)]


# Installed packages, environments and caches: build steps that run commands make these (SPEC.md section 6),
# and they must never reach the copy's history or the patches. Files the project itself tracks stay tracked.
PACKAGE_EXCLUDES = (".venv/", "venv/", "node_modules/", "__pycache__/", "*.pyc", ".pytest_cache/",
                    ".mypy_cache/", ".ruff_cache/", ".tox/", ".coverage", "htmlcov/")
EXCLUDE_MARK = "# idle runner: installed packages and caches (lab.PACKAGE_EXCLUDES)"


def exclude_packages(work: Path) -> None:
    """Add PACKAGE_EXCLUDES to the copy's own exclude list (.git\\info\\exclude), not to the project's
    .gitignore, so the patches don't change it."""
    path = work / ".git" / "info" / "exclude"
    if not (work / ".git").is_dir():
        return
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if EXCLUDE_MARK in text:
        return
    block = EXCLUDE_MARK + "\n" + "\n".join(PACKAGE_EXCLUDES) + "\n"
    write_text(path, text + ("" if not text or text.endswith("\n") else "\n") + block)


def commit(work: Path, message: str) -> bool:
    """Commit everything in the lab copy, except installed packages and caches. False if nothing changed."""
    exclude_packages(work)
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
        building = (progress is not None and progress.state != "DONE" and item.get("kind") in ("app", "repo")
                    and (workdir(item_dir, item) / ".git").is_dir())
        needs_map = (progress is not None and progress.state != "DONE" and bool(progress.steps)
                     and not needs_outline and not (item_dir / maps.MAP).exists() and map_ready(item))
        items[item_dir.name] = Item(item_dir.name, progress, interrupted, needs_outline, review,
                                    briefs_written(item_dir), groups or (),
                                    needs_groups=plan_file.exists() and groups is None,
                                    guide=guide_state(item_dir) if plan_file.exists() else "",
                                    design=look_gate(item_dir, progress) if plan_file.exists() else "",
                                    audits=audit_todo(item_dir, item) if building else {},
                                    needs_map=needs_map)
    return items


# ---------- the map (SPEC.md 5.8, part 2) ----------

def project_map(item: dict, data: Path | None = None) -> Path | None:
    """The map of the registered project a copy of a project works on, if it has one yet."""
    name = item.get("project")
    if item.get("kind") != "repo" or not name:
        return None
    f = (data or PROJECT_DATA) / name / maps.MAP
    return f if f.exists() else None


def map_ready(item: dict, data: Path | None = None) -> bool:
    """Whether this work can have its map: a new app draws its own; a copy of a project starts from
    the project's map, so it waits for that one (drawn from the project's audits) to exist, and the
    ids stay the project's."""
    return item.get("kind") != "repo" or project_map(item, data) is not None


def start_map(item_dir: Path, item: dict, data: Path | None = None) -> str | None:
    """Before a run that draws this work's map: a copy of a project gets the project's map to start
    from. Returns MAP.md's text from before (None if there was none), to put back if the run fails."""
    target = item_dir / maps.MAP
    before = target.read_text(encoding="utf-8") if target.exists() else None
    source = project_map(item, data)
    if before is None and source is not None:
        write_text(target, source.read_text(encoding="utf-8"))
    return before


def settle_map(item_dir: Path, before: str | None) -> str:
    """After a run that may write MAP.md: one that can't be read is put back as it was (or removed),
    so the page never shows a broken map and a map run draws it again. Returns a note, "" if fine."""
    target = item_dir / maps.MAP
    if not target.exists():
        return ""
    found = maps.problems(target.read_text(encoding="utf-8"))
    progress = item_dir / "PROGRESS.md"
    if not found and progress.exists():
        steps = parse_progress(progress.read_text(encoding="utf-8")).steps
        bad = maps.tag_problems(maps.parse(target.read_text(encoding="utf-8")), steps)
        return f"the map is fine, but {bad[0]}" + (f" (and {len(bad) - 1} more)" if len(bad) > 1 else "") if bad else ""
    if before is None:
        target.unlink()
    else:
        write_text(target, before)
    return f"the map it wrote couldn't be read ({found[0]}), so it was {'removed' if before is None else 'put back'}"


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


# ---------- the guide book (the user's request of 2026-12-06; SPEC.md 5.3) ----------
#
# GUIDE.md describes the finished product from the user's side: what they will have, where it runs,
# how they use it. An Opus run writes it after the plan, and nothing is built until the user approves
# it. The user may edit it at any time; building then pauses, an Opus run checks the edit against the
# finished steps and the plan and argues for a better way if it sees one (GUIDE-CHANGE.md), and the
# plan only changes once the user agrees. .guide\ holds the runner's records: state.json, the agreed
# version (agreed.md), a draft cut short, and past discussions.

GUIDE, GUIDE_CHANGE, GUIDE_DIR = "GUIDE.md", "GUIDE-CHANGE.md", ".guide"


def guide_hash(text: str) -> str:
    """Of the text as the user sees it: line endings and trailing spaces don't count as an edit."""
    norm = "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").split("\n")).strip()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def guide_record(item_dir: Path) -> dict:
    data = read_json(item_dir / GUIDE_DIR / "state.json", {})
    return data if isinstance(data, dict) else {}


def save_guide_record(item_dir: Path, data: dict) -> None:
    write_json(item_dir / GUIDE_DIR / "state.json", data)


def guide_state(item_dir: Path) -> str:
    """"missing" (to be written), "unapproved" (waits for your OK), "review" (you edited it, or attached
    files to the planned work: Claude answers next), "waiting_you" (Claude answered your edit),
    "apply" (you agreed: the plan is changed next) or "ok" (approved, unchanged since)."""
    path = item_dir / GUIDE
    if not path.exists() or not path.read_text(encoding="utf-8").strip():
        return "missing"
    g = guide_record(item_dir)
    change = (g.get("change") or {}).get("state")
    if change in ("apply", "waiting_you"):
        return change
    if change == "review" or g.get("attached") or guide_hash(path.read_text(encoding="utf-8")) != g.get("agreed"):
        return "review"
    return "ok" if g.get("approved") else "unapproved"


def guide_agreed(item_dir: Path, approved: bool, clear_attached: bool = True) -> None:
    """GUIDE.md as it stands is agreed: written by a guide run (waits for your OK; files you attached
    meanwhile still wait to be discussed: clear_attached=False) or the result of a change you agreed to
    (approved). Any discussion is archived."""
    text = (item_dir / GUIDE).read_text(encoding="utf-8")
    write_text(item_dir / GUIDE_DIR / "agreed.md", text)
    archive_guide_change(item_dir)
    g = guide_record(item_dir)
    g.update(agreed=guide_hash(text), approved=approved, agreed_at=time.time(), change=None)
    if clear_attached:
        g.pop("attached", None)
    save_guide_record(item_dir, g)


def pending_attachments(item_dir: Path) -> list[str]:
    """Files you attached to planned work that Claude and you haven't agreed on yet."""
    return [n for n in guide_record(item_dir).get("attached") or [] if isinstance(n, str)]


def attach_pending(item_dir: Path, names: list[str], day: str) -> None:
    """Files you attached to work that is already planned wait, like an edit of the guide book: the
    next run checks them against what's built and the plan and answers you, and the plan changes only
    once you agree. While Claude's answer waits for you, attaching counts as your reply."""
    if not names or not (item_dir / "PLAN.md").exists():
        return
    g = guide_record(item_dir)
    g["attached"] = list(dict.fromkeys([*pending_attachments(item_dir), *names]))
    change = g.get("change") or {}
    if change.get("state") == "waiting_you":
        n = int(change.get("round") or 1)
        path = item_dir / GUIDE_CHANGE
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        listed = ", ".join(f"`{x}`" for x in names)
        write_text(path, text.rstrip("\n") + f"\n\n## Round {n}: your reply ({day})\n\nI attached {listed} "
                   "(my comments are in `attachments\\NOTES.md`).\n")
        g["change"] = {"state": "review", "round": n + 1, "since": time.time()}
    save_guide_record(item_dir, g)


def discuss(item_dir: Path, text: str, names: list[str], day: str) -> None:
    """You wrote to Claude about planned work, from the box on its Conversation tab, maybe with files
    (the user's request of 2026-12-09). Like an edit of the guide book: the next run answers you in
    GUIDE-CHANGE.md, and the plan changes only once you agree. While Claude's answer waits for you,
    your message is your reply; while Claude hasn't answered yet, it adds to what you said."""
    g = guide_record(item_dir)
    change = g.get("change") or {}
    path = item_dir / GUIDE_CHANGE
    old = path.read_text(encoding="utf-8").rstrip("\n") if path.exists() else ""
    files = ("\n\nI attached " + ", ".join(f"`attachments\\{n}`" for n in names)
             + " (my comments are in `attachments\\NOTES.md`).") if names else ""
    if change.get("state") == "waiting_you":
        n = int(change.get("round") or 1)
        write_text(path, f"{old}\n\n## Round {n}: your reply ({day})\n\n{text}{files}\n")
        g["change"] = {"state": "review", "round": n + 1, "since": time.time()}
    else:
        write_text(path, (old or "# Your message") + f"\n\n## Your message ({day})\n\n{text}{files}\n")
        if change.get("state") != "review":
            g["change"] = {"state": "review", "round": 1, "since": time.time(), "chat": True}
    if names:
        g["attached"] = list(dict.fromkeys([*pending_attachments(item_dir), *names]))
    save_guide_record(item_dir, g)


def unattach_pending(item_dir: Path, name: str) -> None:
    """A pending attachment was removed. If nothing else was waiting to be discussed, the guide book
    is back to agreed."""
    g = guide_record(item_dir)
    if name not in (g.get("attached") or []):
        return
    g["attached"] = [n for n in g["attached"] if n != name]
    if not g["attached"]:
        g.pop("attached")
        guide = item_dir / GUIDE
        unchanged = guide.exists() and guide_hash(guide.read_text(encoding="utf-8")) == g.get("agreed")
        if unchanged and (g.get("change") or {}).get("state") == "review" and not (item_dir / GUIDE_CHANGE).exists():
            g["change"] = None
    save_guide_record(item_dir, g)


# ---------- the look (the user's choices of 2026-12-07 and 2026-12-09; SPEC.md 5.3) ----------
#
# The look comes last, so working out the functions never has the design in mind: the plan builds
# every function with plain, tidy screens and ends with Look steps (tasks.is_look_step). Before the
# first of them, the user tries the app and says it has everything they want; a run designs three
# looks for its real screens, each from the app's own subject and audience (shots.LOOKS); the user
# picks one, with a note if they like; a run writes DESIGN.md and the mock from the pick; and the
# Look steps are built once the user approves that, or asks for changes first. A copy of a project
# keeps its own look and has no Look steps, unless a new look was asked for: then it goes the same way.
# .guide\design.json holds the record: "tried", "offered", "picked", "written", "approved" (times),
# "pick" (the look's number), "note" (the user's note with the pick), "change" (changes asked for).

def design_record(item_dir: Path) -> dict:
    data = read_json(item_dir / GUIDE_DIR / "design.json", {})
    return data if isinstance(data, dict) else {}


def save_design_record(item_dir: Path, data: dict) -> None:
    write_json(item_dir / GUIDE_DIR / "design.json", data)


def design_state(item_dir: Path) -> str:
    """"try" (the functions are built: you try the app first), "looks" (three looks are designed
    next), "pick" (they wait for your choice), "design" (you picked: the design is written from it
    next), "unapproved" (written: waits for your OK) or "ok" (approved; also a product with no
    screens, or a design approved with the guide book before the look came last). Only counts once
    the next step to build is a Look step (look_gate)."""
    d = design_record(item_dir)
    if d.get("approved"):
        return "ok"
    if d.get("written"):
        return "unapproved"
    if d.get("pick") or d.get("change"):
        return "design"
    if d.get("offered"):
        return "pick"
    design = item_dir / shots.DESIGN
    if design.exists() and design.read_text(encoding="utf-8").strip():
        return "ok"
    return "looks" if d.get("tried") else "try"


def look_gate(item_dir: Path, progress) -> str:
    """design_state, once the next step to build is a Look step; "" before then, or with none."""
    nxt = next((s for s in progress.steps if not s.done), None) if progress else None
    return design_state(item_dir) if nxt and is_look_step(nxt.text) else ""


def mark_tried(item_dir: Path) -> None:
    """You tried the app and it has every function you want: its look is designed next."""
    d = design_record(item_dir)
    d["tried"] = time.time()
    save_design_record(item_dir, d)


def looks_offered(item_dir: Path) -> list[int]:
    """The numbers of the looks whose pages exist."""
    folder = item_dir / shots.DESIGN_DIR
    return [n for n, page in enumerate(shots.LOOK_PAGES, 1) if (folder / page).is_file()]


def pick_look(item_dir: Path, n: int, note: str) -> None:
    """You picked look n (again, or another one): the design is written (again) from it."""
    d = design_record(item_dir)
    d.update(pick=n, note=note, picked=time.time(), written=None, approved=None, change=None)
    save_design_record(item_dir, d)


NEW_LOOK_RE = re.compile(r"^\W*New look:\W*yes\b", re.IGNORECASE | re.MULTILINE)


def last_answer(item_dir: Path) -> str:
    """Claude's latest answer in the discussion (GUIDE-CHANGE.md), or ""."""
    path = item_dir / GUIDE_CHANGE
    if not path.exists():
        return ""
    answers = [body for heading, body in md_sections(path.read_text(encoding="utf-8"))
               if re.search(r"my answer", heading, re.IGNORECASE)]
    return answers[-1] if answers else ""


def asks_new_look(item_dir: Path) -> bool:
    """Whether Claude's last answer in the discussion you agreed to settles on a new look: it ends its
    plan with the line "New look: yes" (prompts\\execute_guide_review.md)."""
    return bool(NEW_LOOK_RE.search(last_answer(item_dir)))


def new_look(item_dir: Path, keep_tried: bool) -> str:
    """You agreed to a new look (the user's request of 2026-12-09): the design so far, its looks and
    their pictures are put aside in .guide\\old-looks\\<time>\\, and the look stage starts again with
    three new looks. keep_tried: the change added no functions, so you needn't try the app again.
    Returns the folder they went to ("" if there was nothing to put aside)."""
    old = design_record(item_dir)
    dest = item_dir / GUIDE_DIR / "old-looks" / time.strftime("%Y%m%d-%H%M%S")
    folder = item_dir / shots.DESIGN_DIR
    files = [item_dir / shots.DESIGN] + (sorted(folder.iterdir()) if folder.is_dir() else [])
    for p in files:
        if p.is_file():
            dest.mkdir(parents=True, exist_ok=True)
            os.replace(p, dest / p.name)
    earlier = [*(old.get("earlier") or []), {k: v for k, v in old.items() if k != "earlier"}] if old else []
    record = {"earlier": earlier} if earlier else {}
    if keep_tried and old.get("tried"):
        record["tried"] = old["tried"]
    save_design_record(item_dir, record)
    return str(dest) if dest.exists() else ""


def ask_design_change(item_dir: Path, note: str) -> None:
    """You looked at the design written for you and want changes: it is written again with them."""
    d = design_record(item_dir)
    d.update(change=note, asked=time.time(), written=None, approved=None)
    save_design_record(item_dir, d)


def approve_design(item_dir: Path) -> None:
    d = design_record(item_dir)
    d["approved"] = time.time()
    save_design_record(item_dir, d)


def archive_guide_change(item_dir: Path) -> None:
    change = item_dir / GUIDE_CHANGE
    if change.exists():
        dest = item_dir / GUIDE_DIR / f"change-{time.strftime('%Y%m%d-%H%M%S')}.md"
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.replace(change, dest)


def guide_diff(item_dir: Path) -> str:
    """Your edit: the agreed guide against GUIDE.md now, as a unified diff."""
    agreed = item_dir / GUIDE_DIR / "agreed.md"
    old = agreed.read_text(encoding="utf-8").splitlines() if agreed.exists() else []
    new = (item_dir / GUIDE).read_text(encoding="utf-8").splitlines()
    return "\n".join(difflib.unified_diff(old, new, "agreed GUIDE.md", "GUIDE.md now", lineterm="", n=2))


def plan_steps(item_dir: Path) -> dict[int, str]:
    """{step: its line in PROGRESS.md and its section in PLAN.md}, to see which steps a change touched."""
    out: dict[int, str] = {}
    progress, plan = item_dir / "PROGRESS.md", item_dir / "PLAN.md"
    for s in parse_progress(progress.read_text(encoding="utf-8")).steps if progress.exists() else []:
        out[s.n] = ("x " if s.done else "  ") + s.text
    for heading, body in md_sections(plan.read_text(encoding="utf-8")) if plan.exists() else []:
        m = re.match(r"Step (\d+)", heading)
        if m:
            out[int(m.group(1))] = out.get(int(m.group(1)), "") + "\n" + heading + "\n" + body
    return out


def drop_stale_briefs(item_dir: Path, before: dict[int, str]) -> list[str]:
    """After the plan changed to match the guide: move aside every brief that covers a step whose
    line or outline changed, so a new brief is written for it. Returns the briefs moved."""
    after = plan_steps(item_dir)
    changed = {n for n in set(before) | set(after) if before.get(n) != after.get(n)}
    moved = []
    for name in sorted(set(briefs_written(item_dir).values())):
        m = BRIEF_RE.match(name)
        first, last = int(m.group(1)), int(m.group(2) or m.group(1))
        if any(first <= n <= last for n in changed):
            dest = item_dir / GUIDE_DIR / "old-briefs" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.replace(item_dir / "steps" / name, dest)
            moved.append(name)
    return moved


def finished_steps_kept(before: dict[int, str], after: dict[int, str]) -> bool:
    """A plan change may not untick, drop or reword a finished step."""
    done = {n: t.split("\n", 1)[0] for n, t in before.items() if t.startswith("x ")}
    return all(after.get(n, "").split("\n", 1)[0] == line for n, line in done.items())


# ---------- taking a finished new app home ----------
# The user's request of 2026-12-07: what was done by hand for the movie app (copy app\ to its own
# folder under C:\Projects with its history, and leave the next chat what it needs) happens by itself.
# A chat opened in that folder loads its CLAUDE.md, not this scheduler's notes, so that's where the
# handoff goes.

FOLDER_RE = re.compile(r"^Folder name:\s*`?([a-z0-9][a-z0-9-]{1,48})`?\s*$", re.MULTILINE | re.IGNORECASE)


def home_name(item_dir: Path, slug: str) -> str:
    """The folder name the report chose for a new app, or the slug cut to about 30 characters."""
    report = item_dir / "REPORT.md"
    m = FOLDER_RE.search(report.read_text(encoding="utf-8")) if report.exists() else None
    if m and m.group(1).strip("-"):
        return m.group(1).lower().strip("-")
    name = ""
    for word in slug.split("-"):
        if name and len(name) + len(word) + 1 > 30:
            break
        name = f"{name}-{word}" if name else word
    return name[:40] or "app"


def item_title(item_dir: Path, fallback: str) -> str:
    proposal = item_dir / "PROPOSAL.md"
    text = proposal.read_text(encoding="utf-8") if proposal.exists() else ""
    m = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
    return m.group(1).strip() if m else fallback


def handoff_text(item_dir: Path, item: dict, dest: Path, day: str | None = None) -> str:
    """CLAUDE.md for a finished new app's own folder: where it came from, what was tested (run_status),
    and the first steps for the chat that gets it running on Windows."""
    name = dest.name
    record = [f"- `{item_dir}\\REPORT.md`: the final report. Read its definition of done (the "
              "\"needs you:\" lines), how to take the result, and what is untested or weak, before "
              "changing anything.",
              f"- `{item_dir}\\PROPOSAL.md`: what the user approved, with their notes."]
    if (item_dir / GUIDE).exists():
        record.append(f"- `{item_dir}\\{GUIDE}`: the guide book the user approved: the finished app "
                      "from their side.")
    record.append(f"- `{item_dir}\\steps\\`: each step's brief and report. The app's own git history has "
                  "one commit per step.")
    designed = (item_dir / "DESIGN.md").exists()
    look = ("""
## How it should look
`DESIGN.md` and `design\\` here are the look the user approved with the guide book: the design, a
mock of the main screen, and pictures of it at laptop and phone size. Idle runs never saw the real
app, so once it runs, check it:
1. Take a picture of each page with headless Edge, for example
   `msedge --headless=new --window-size=1440,900 --screenshot=<file>.png <url>`, and look at them.
   For a phone: headless Edge won't lay a page out narrower than about 500 px, so open a local
   wrapper file holding `<iframe src="<url>" style="border:0;width:390px;height:844px;zoom:2">`
   with `--window-size=780,1688` (if the app forbids being framed, allow it while you check).
2. Compare them with `DESIGN.md` and the mock pictures. List what differs, worst first, and fix it
   with the user (the frontend-design skill helps). Take the pictures again after each fix.
""" if designed else "")
    if designed:
        record.append("- `DESIGN.md` and `design\\` (copied here): the look the user approved.")
    # The audits the steps kept travel with the app (the user's decision of 2026-12-11, SPEC.md 5.8).
    note = ("\n" + audits.CLAUDE_NOTE if (dest / audits.AUDITS).is_dir() else "")
    keep = ', keeping the "Codebase audits" section' if note else ""
    return f"""# {item_title(item_dir, item.get('slug', name))}

Built by the idea thinkerer (the idle-quota scheduler in `C:\\Projects\\_claude`) from a proposal
the user approved, then copied here on {day or time.strftime('%Y-%m-%d')} with its git history.

## Where its story is
{chr(10).join(record)}

That folder is the scheduler's record: read it, never change it.

{run_status(item_dir, item)}

## First steps, with the user
1. Check what is installed (for Python, `py -0`) and set the app up as the report's "How to take
   the result" says, adapting versions to what this PC has.
2. Run its tests and fix what fails, a few at a time. Commit the fixes.
3. Then the real services and the report's "needs you:" checks, together with the user. The user
   types passwords, keys and logins into the terminal or the app themselves, never into the chat.
4. Once the tests pass and the user agrees, register the app in `C:\\Projects\\_claude\\projects.toml`
   (`[projects.{name}]`, `path = '{dest}'`), so it gets audits and future ideas can improve it.
{look}{note}
When the app runs, replace this file with notes on how to work on it{keep}.
"""


def run_status(item_dir: Path, item: dict) -> str:
    """The handoff's status section. Build steps that had commands ran in Ubuntu's sandbox and tested
    their own work there (SPEC.md section 6); each records itself in item.json "tested_steps"."""
    progress = item_dir / "PROGRESS.md"
    steps = [s.n for s in parse_progress(progress.read_text(encoding="utf-8")).steps] if progress.exists() else []
    tested = sorted(set(item.get("tested_steps") or []))
    if not tested:
        return """## Status: never run
Its build steps had no commands, so nothing in this app has ever been run: no install, no test, no
call to a real service. Expect a round of fixes.
"""
    untested = [n for n in steps if n not in tested]
    which = (f"All {len(steps)} of its build steps" if steps and not untested else
             f"{len(tested)} of its {max(len(steps), len(tested))} build steps")
    rest = (f" Steps {', '.join(f'{n:02d}' for n in untested)} ran no commands, so their code was never run."
            if len(untested) > 1 else
            f" Step {untested[0]:02d} ran no commands, so its code was never run." if untested else "")
    return f"""## Status: tested on Linux, never run on Windows
{which} ran in a sandbox in Ubuntu (Linux, under WSL): they installed what they needed
there and ran their tests until they passed.{rest} Each step's report says what ran and what
couldn't be run there. Nothing has run on Windows yet, and nothing has called a real service: the
sandbox had no keys or logins, so online services were tested with fakes. The packages it installed
were Linux ones and stayed behind. Expect a smaller round of fixes.
"""


def write_handoff(item_dir: Path, item: dict, dest: Path) -> None:
    """Write the handoff as dest\\CLAUDE.md, or add it to one the app already has."""
    text = handoff_text(item_dir, item, dest)
    claude_md = dest / "CLAUDE.md"
    if claude_md.exists():
        own = claude_md.read_text(encoding="utf-8").rstrip("\n")
        if "## Codebase audits" in own:                 # it has the audits note already
            text = text.replace("\n" + audits.CLAUDE_NOTE, "")
        text = own + "\n\n" + re.sub(r"^# .*", "# Handoff from the idea thinkerer", text, count=1)
    write_text(claude_md, text)


def take_home(item_dir: Path, item: dict, home: Path) -> Path:
    """Copy a finished new app to home\\<its folder name> (never over an existing folder), with its
    git history and the handoff CLAUDE.md. Records and returns the new folder. Installed packages and
    caches stay behind: the build steps' are Linux ones, of no use on Windows."""
    name = home_name(item_dir, item["slug"])
    dest, n = home / name, 2
    while dest.exists():
        dest, n = home / f"{name}-{n}", n + 1
    shutil.copytree(item_dir / "app", dest, ignore=shutil.ignore_patterns(*(p.rstrip("/") for p in PACKAGE_EXCLUDES)))
    if (item_dir / "DESIGN.md").exists():                # the approved look goes with it
        shutil.copy2(item_dir / "DESIGN.md", dest / "DESIGN.md")
        if (item_dir / "design").is_dir():
            shutil.copytree(item_dir / "design", dest / "design", dirs_exist_ok=True)
    write_handoff(item_dir, item, dest)
    item["home"] = str(dest)
    return dest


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
