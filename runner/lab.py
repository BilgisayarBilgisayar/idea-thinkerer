"""Approved work in lab\\<slug>\\ (SPEC.md section 5.3): setup, commits after each run, patches.

All of this is the runner's own deterministic code; Claude never runs git. Layout:
  lab\\<slug>\\PROPOSAL.md   frozen copy of the approved proposal
  lab\\<slug>\\item.json     runner metadata (kind, project, base commit, step bases, last run)
  lab\\<slug>\\PROGRESS.md   steps and state, written by Claude
  lab\\<slug>\\PLAN.md       the outline of every step, written by the plan (or outline) run
  lab\\<slug>\\steps\\NN-brief.md   one step's instructions, written by its brief run; NN-report.md
  lab\\<slug>\\repo\\ or app\\  the work, its own git repo with a baseline commit
  lab\\<slug>\\patches\\, alt-1\\, alt-2\\, REPORT.md
"""
from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import tarfile
import time
from pathlib import Path

import council
from common import LAB, NOWIN, read_json, write_json, write_text
from tasks import Item, parse_progress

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
        needs_outline = progress is not None and not (item_dir / "PLAN.md").exists()
        review = council.phase(item, item_dir.name in reviews, (item_dir / "PLAN.md").exists(),
                               bool(progress and any(not s.done for s in progress.steps)))
        items[item_dir.name] = Item(item_dir.name, progress, interrupted, needs_outline, review,
                                    briefs_written(item_dir))
    return items


def brief_path(item_dir: Path, step: int) -> Path:
    """steps\\NN-brief.md: the brief run's instructions for step NN, which the step run follows."""
    return item_dir / "steps" / f"{step:02d}-brief.md"


def briefs_written(item_dir: Path) -> frozenset:
    found = set()
    for path in (item_dir / "steps").glob("*-brief.md"):
        number = path.name.split("-", 1)[0]
        if number.isdigit() and path.stat().st_size > 0:
            found.add(int(number))
    return frozenset(found)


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
