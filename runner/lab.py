"""Approved work in lab\\<slug>\\ (SPEC.md section 5.3): setup, commits after each run, patches.

All of this is the runner's own deterministic code; Claude never runs git. Layout:
  lab\\<slug>\\PROPOSAL.md   frozen copy of the approved proposal
  lab\\<slug>\\item.json     runner metadata (kind, project, base commit, step bases, last run)
  lab\\<slug>\\PROGRESS.md   steps and state, written by Claude
  lab\\<slug>\\PLAN.md       the outline of every step, written by the plan (or outline) run
  lab\\<slug>\\steps\\NN-brief.md or NN-MM-brief.md   instructions for one step or a group of steps,
                                   written by a brief run; NN-report.md after each step
  lab\\<slug>\\GUIDE.md      the guide book: the finished product from the user's side, a general
                                   page and a section per part of the map
  lab\\<slug>\\.guide\\      the runner's guide records (state.json: the agreed guide's and map's
                                   hashes, approved and when)
  lab\\<slug>\\MAP.md        the map: the work's parts, what's inside what, connections (maps.py)
  lab\\<slug>\\CHANGE.md, .map\\   the change waiting for an answer (your wish, Claude's answer); the
                                   runner's map records: the answered map, your draft, Undo, What changed
  lab\\<slug>\\DESIGN.md, design\\   the look: three looks offered, the mock written from the pick, and
                                   the runner's pictures of them (shots.py)
  lab\\<slug>\\attachments\\  files you attached, with NOTES.md (attachments.py); never changed by runs
  lab\\<slug>\\repo\\ or app\\  the work, its own git repo with a baseline commit
  lab\\<slug>\\patches\\, alt-1\\, alt-2\\, REPORT.md
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import time
from dataclasses import dataclass
from pathlib import Path

import attachments
import audits
import buildenv
import council
import manual
import maps
import rules
import shots
import taste
from common import LAB, NOWIN, PROJECT_DATA, read_json, write_json, write_text
from copies import remove_tree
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


def setup_item(slug: str, proposal_path: Path, projects: dict, lab: Path = LAB,
               project_data: Path = PROJECT_DATA) -> dict:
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
    # A new look you picked on a project's page waits in that project's own folder (projects\\<name>\\looks\\,
    # the user's wish of 2026-12-16: no shared folder holds one app's things); ideas\\looks\\ before that.
    picked = project_data / project / "looks" / proposal_path.stem if project else None
    take_picked_look(picked if picked and picked.is_dir() else proposal_path.parent.parent / "looks" / proposal_path.stem,
                     item_dir)
    save_item(item_dir, item)
    ensure_audits(item_dir, item, projects)
    return item


# ---------- the other side checks every plan and brief (the user's decision of 2026-12-16) ----------
#
# A plan or a brief is read by the other model before anything is built from it: Claude's by Gemini,
# Gemini's by Claude. Never by the writer's own model (it shares the writer's blind spots): when the
# other can't (Gemini's week spent, a strict project), the check is skipped and recorded as "skipped".
# The checker fixes what's wrong in place and adds "## Checked by ..." at the end.
# item.json "written_by": {"plan": player, "brief-NN": player} (recorded when they are written) and
# "checks": {key: {"at", "by", "run"}}. Plans and briefs written before 2026-12-16 have no record and
# get no check.

def check_key(phase: str, step: int = 0) -> str:
    return "plan" if phase in ("plan", "outline", "plan_check") else f"brief-{step:02d}"


def checks_due(item: dict, progress) -> tuple[str, ...]:
    """The plan or briefs written and not checked yet, before anything is built from them: "plan" while
    no step is done (and no council review revised it), "brief-NN" while its first step isn't done."""
    written, checked = item.get("written_by") or {}, item.get("checks") or {}
    done = {s.n for s in progress.steps if s.done} if progress else set()
    council_done = (item.get("council") or {}).get("state") == "done"
    out = []
    for key in written:
        if key in checked:
            continue
        if key == "plan" and not done and not council_done:
            out.append(key)
        elif key.startswith("brief-") and key[6:].isdigit() and int(key[6:]) not in done:
            out.append(key)
    return tuple(out)


def record_written(item_dir: Path, item: dict, key: str, player: str) -> None:
    """Who wrote a plan or brief, so the other side checks it; a new one needs a new check."""
    item.setdefault("written_by", {})[key] = player
    (item.get("checks") or {}).pop(key, None)
    save_item(item_dir, item)


def record_checked(item_dir: Path, item: dict, key: str, player: str, run: str) -> None:
    item.setdefault("checks", {})[key] = {"at": time.time(), "by": player, "run": run}
    save_item(item_dir, item)


def take_picked_look(picked: Path, item_dir: Path) -> bool:
    """A new look you picked on a project's page (projectwork.pick_look): its pages and pictures go to
    the idea's design\\, and the record says you tried the app and picked it, so its design is written
    from the pick once the Look steps come. Copied: the original stays in projects\\<name>\\looks\\."""
    info = read_json(picked / "pick.json", {}) if picked.is_dir() else {}
    if not isinstance(info, dict) or not int(info.get("pick") or 0):
        return False
    dest = item_dir / shots.DESIGN_DIR
    dest.mkdir(parents=True, exist_ok=True)
    for p in picked.iterdir():
        if p.is_file() and p.name != "pick.json":
            shutil.copy2(p, dest / p.name)
    at = float(info.get("at") or time.time())
    picks = [int(n) for n in info.get("picks") or [info["pick"]]]
    save_design_record(item_dir, {"tried": at, "offered": at, "pick": picks[0], "picks": picks,
                                  "note": str(info.get("note") or ""), "opinions": info.get("opinions") or {},
                                  "picked": at, "from_project": str(info.get("project") or "")})
    return True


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
    project = projects.get(item.get("project") or "") if item.get("kind") == "repo" else None
    source = Path(project["path"]) if project else None
    if (work / audits.AUDITS).is_dir() and item.get("audit_units") == "rule" and not audits.read_units(work) \
            and source and audits.read_units(source):
        # Set up before its project had audits, and none written since (the piano build, 2026-12-11):
        # it takes the audits and the settings you approved for the project after all.
        shutil.rmtree(work / audits.AUDITS)
    if (work / audits.AUDITS).is_dir() or not (work / ".git").is_dir():
        return False
    audits.init_folder(work)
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
                    ".mypy_cache/", ".ruff_cache/", ".tox/", ".coverage", "htmlcov/",
                    # the Android and Windows builds' caches (buildenv.py), and Gradle's and Kotlin's own
                    buildenv.CACHE + "/", ".gradle/", ".kotlin/")
EXCLUDE_MARK = "# idle runner: installed packages and caches (lab.PACKAGE_EXCLUDES)"


def exclude_packages(work: Path, extra: list[str] | tuple = ()) -> None:
    """Keep PACKAGE_EXCLUDES, and the build outputs of the idea's forms (extra, buildenv.git_excludes),
    in the copy's own exclude list (.git\\info\\exclude), not in the project's .gitignore, so the patches
    don't change it. A block written by an older runner is brought up to date."""
    path = work / ".git" / "info" / "exclude"
    if not (work / ".git").is_dir():
        return
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    lines = text.splitlines()
    if EXCLUDE_MARK in lines:                            # the block: the mark and the patterns under it
        at = lines.index(EXCLUDE_MARK)
        end = at + 1
        while end < len(lines) and lines[end].strip() and not lines[end].startswith("#"):
            end += 1
        lines[at:end] = []
    block = [EXCLUDE_MARK, *dict.fromkeys([*PACKAGE_EXCLUDES, *extra])]
    new = "\n".join(lines + block) + "\n"
    if new != text:
        write_text(path, new)


def commit(work: Path, message: str) -> bool:
    """Commit everything in the lab copy, except installed packages and caches, and the build outputs
    of the idea's forms. False if nothing changed."""
    exclude_packages(work, buildenv.git_excludes(buildenv.chosen_forms(work.parent)))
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


FINAL_CHECK = "FINAL-CHECK.md"   # Gemini's check of the finished app against GUIDE.md (NEXT-PLAN 6.3)
FINAL_FIX = "FINAL-FIX.md"       # Claude's answer and fixes before the final report
SMALL_APP_STEPS = 6              # under this many steps with no internet/data: light final check


def second_opinion_off(item_dir: Path) -> bool:
    """Whether PROPOSAL.md explicitly opts out via a 'Second opinion: none|off|skip' line."""
    prop = item_dir / "PROPOSAL.md"
    if not prop.is_file():
        return False
    m = re.search(r"(?im)^Second opinion:\s*(.+)$", prop.read_text(encoding="utf-8"))
    return bool(m and m.group(1).strip().lower() in ("none", "off", "skip", "no"))


def final_check_state(item_dir: Path, item: dict, progress) -> str:
    """What the final check before REPORT.md needs next: 'check', 'fix', or '' (NEXT-PLAN 6.3)."""
    if item.get("kind") != "app" or not (item_dir / GUIDE).is_file():
        return ""
    if not (progress and progress.steps and all(s.done for s in progress.steps) and progress.state != "DONE"):
        return ""
    if second_opinion_off(item_dir):
        return ""
    state = (item.get("final_check") or {}).get("state")
    if state in ("done", "skipped"):
        return ""
    return "fix" if state == "checked" else "check"


def final_check_depth(progress, eff: rules.Effective) -> str:
    """'light' for small apps (< 6 steps, no internet, no never_read data), otherwise 'full'."""
    steps = len(progress.steps) if progress else 0
    if steps < SMALL_APP_STEPS and eff.values["internet"] == "none" and not eff.values["never_read"]:
        return "light"
    return "full"


def load_items(lab: Path = LAB) -> dict[str, Item]:
    """Every lab item, with its parsed PROGRESS.md and whether its last run was cut short."""
    items = {}
    if not lab.exists():
        return items
    reviews = council.wanted(lab)
    for item_dir in sorted(p for p in lab.iterdir() if p.is_dir()):
        item = load_item(item_dir)
        if item is None or item.get("requests"):      # a project's requests' copy (projectwork.py)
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
                                    needs_map=needs_map,
                                    change=change_state(item_dir) if progress is not None and progress.state != "DONE"
                                    else "",
                                    form=form_state(item_dir, item) if progress is None else "",
                                    final_check=final_check_state(item_dir, item, progress),
                                    unstuck_steps=tuple(int(n) for n in (item.get("unstuck_steps") or [])
                                                        if str(n).isdigit()),
                                    last_player=str((item.get("last_run") or {}).get("player") or "claude"),
                                    last_at=float((item.get("last_run") or {}).get("at") or 0),
                                    checks_due=checks_due(item, progress) if building else ())
        if items[item_dir.name].change:
            items[item_dir.name].change_key = change_key(item_dir)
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


PROJECT_BASE = "project-base.md"     # in .map\\: the project's map a copy of a project started from


def start_map(item_dir: Path, item: dict, data: Path | None = None) -> str | None:
    """Before a run that draws this work's map: a copy of a project gets the project's map to start
    from, kept as .map\\project-base.md too, so its changes can go back into the project's map once
    you merge its branch (part 5). Returns MAP.md's text from before (None if there was none), to put
    back if the run fails."""
    target = item_dir / maps.MAP
    before = target.read_text(encoding="utf-8") if target.exists() else None
    source = project_map(item, data)
    if before is None and source is not None:
        text = source.read_text(encoding="utf-8")
        write_text(target, text)
        write_text(item_dir / MAP_DIR / PROJECT_BASE, text)
    return before


def settle_map(item_dir: Path, before: str | None) -> str:
    """After a run that may write MAP.md: one that can't be read is put back as it was (or removed),
    so the page never shows a broken map and a map run draws it again. Returns a note, "" if fine."""
    target = item_dir / maps.MAP
    if not target.exists():
        return ""
    found = maps.problems(target.read_text(encoding="utf-8"))
    progress = item_dir / "PROGRESS.md"
    if not found:                        # a good map stays, with or without PROGRESS.md yet (Gemini 12-14)
        if not progress.exists():
            return ""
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


# ---------- what you get (the user's request of 2026-12-14; NEXT-PLAN 4b, SPEC.md 5.11) ----------
#
# A new app can end as a page on this PC, a Windows program (.exe) or an Android app (.apk) for the
# user's phone, or more than one. Once the proposal is approved (you and Claude agree on the idea), a
# form run writes FORM.md: Claude's opinion, with "Pick:" naming what it would make. You pick on the
# idea's page (form.json, the runner's record; buildenv.chosen_forms reads it) and only then is the
# plan written, for that choice. Ideas about one of your projects keep the project's form: no step.

FORM, FORM_CHOICE = "FORM.md", "form.json"
FORMS = {"page": "A page on this PC", "windows": "A Windows program (.exe)",
         "android": "An Android app (.apk) for your phone"}
FORM_WORDS = {"page": "page", "web": "page", "windows": "windows", "exe": "windows", "android": "android",
              "apk": "android"}
PICK_RE = re.compile(r"^\s*\**\s*Pick\s*\**\s*:\s*\**(.+?)\**\s*$", re.IGNORECASE | re.MULTILINE)


def form_pick(text: str) -> list[str]:
    """The forms FORM.md's "Pick:" line names, in FORMS order ([] if none)."""
    m = PICK_RE.search(text)
    words = set(re.findall(r"[a-z]+", m.group(1).lower())) if m else set()
    found = {FORM_WORDS[w] for w in words if w in FORM_WORDS}
    return [f for f in FORMS if f in found]


def form_choice(item_dir: Path) -> list[str]:
    """What you chose ([] before you chose)."""
    data = read_json(item_dir / FORM_CHOICE, {})
    chosen = data.get("chosen") if isinstance(data, dict) else None
    return [f for f in FORMS if isinstance(chosen, list) and f in chosen]


def form_state(item_dir: Path, item: dict) -> str:
    """"" (no step: an idea about a project), "missing" (the form run writes Claude's opinion),
    "unchosen" (waits for you to pick) or "ok"."""
    if item.get("kind") != "app":
        return ""
    if form_choice(item_dir):
        return "ok"
    path = item_dir / FORM
    return "unchosen" if path.is_file() and form_pick(path.read_text(encoding="utf-8")) else "missing"


def choose_form(item_dir: Path, chosen: list[str]) -> list[str]:
    """Record your choice; returns it as kept (only known forms, in FORMS order)."""
    kept = [f for f in FORMS if f in chosen]
    if kept:
        path = item_dir / FORM
        pick = form_pick(path.read_text(encoding="utf-8")) if path.is_file() else []
        write_json(item_dir / FORM_CHOICE, {"chosen": kept, "claude_picked": pick, "at": time.time()})
    return kept


def forms_text(chosen: list[str]) -> str:
    return ", ".join(FORMS[f].replace(" for your phone", "") for f in chosen)


# ---------- the guide book (the user's request of 2026-12-06; SPEC.md 5.3) ----------
#
# GUIDE.md describes the finished product from the user's side: what they will have, where it runs,
# how they use it. An Opus run writes it after the plan, and nothing is built until the user approves
# it. It changes through the change run below, never by editing its text on the page (PRODUCT.md 3C).
# .guide\ holds the runner's guide records: state.json, the agreed version (agreed.md), a draft cut
# short, the briefs a change made stale, the looks put aside, and the discussions of before
# 2026-12-11 (change-<time>.md, from when the guide book was edited and discussed in GUIDE-CHANGE.md).

GUIDE, GUIDE_DIR = "GUIDE.md", ".guide"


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
    """"missing" (to be written), "unapproved" (waits for your OK) or "ok" (approved)."""
    path = item_dir / GUIDE
    if not path.exists() or not path.read_text(encoding="utf-8").strip():
        return "missing"
    return "ok" if guide_record(item_dir).get("approved") else "unapproved"


def guide_agreed(item_dir: Path, approved: bool) -> None:
    """GUIDE.md as it stands is agreed: written by a guide run (it waits for your OK), or changed by a
    change run (a guide book you had approved stays approved; a first one waits for your OK again).
    The map goes with it: its hash is kept next to the guide's."""
    text = (item_dir / GUIDE).read_text(encoding="utf-8")
    write_text(item_dir / GUIDE_DIR / "agreed.md", text)
    g = guide_record(item_dir)
    g.update(agreed=guide_hash(text), map=map_hash(item_dir), approved=approved, agreed_at=time.time())
    g.pop("change", None)
    g.pop("attached", None)
    save_guide_record(item_dir, g)


# ---------- the guide book around the map (SPEC.md 5.8, part 4; PRODUCT.md 10.4) ----------
#
# GUIDE.md opens with "## Before you approve" (the 3 to 5 points that would surprise you most), then
# the general page (in short, what you'll have, setting it up, your data, when something goes wrong,
# open questions), then one "## Part: <id>" section per part that steps build, in the map's order.
# The page shows the general page on the Guide book tab and each part's section in that part's panel
# on the Map tab. Approving the guide book approves the map with it.

PART_HEAD_RE = re.compile(r"^Part\s*:\s*(.*)$", re.IGNORECASE)


@dataclass
class GuideBook:
    general: str                                   # the title and every section that isn't a part's
    parts: dict[str, str]                          # part id -> its section, without the heading
    loose: list[tuple[str, str]]                   # "## Part:" sections naming no part on the map


def guide_part(named: str, m: maps.Map | None) -> str:
    """The part a "## Part: ..." heading names: "engine", "engine: Download engine", "Download
    engine (engine)" or "Download engine" all give "engine". "" when it names none on the map."""
    rest = named.strip().strip("`*_ ")
    first = re.match(r"`?([A-Za-z0-9-]+)", rest)
    tries = ([first.group(1).lower()] if first else []) + \
        [x.lower() for x in re.findall(r"[(`]([A-Za-z0-9-]+)[)`]", rest)]
    if m is None:
        return tries[0] if tries else ""
    for t in tries:
        if t in m.index:
            return t
    bare = re.sub(r"\s*\(.*?\)\s*", " ", rest).strip().lower()
    return next((p.id for p in m.index.values() if p.name.lower() in (bare, rest.lower())), "")


def split_guide(text: str, m: maps.Map | None = None) -> GuideBook:
    """GUIDE.md as the general page and a section per part. Without a map, a "## Part:" section is
    filed under the first word of its heading. A guide written before maps is all general page."""
    chunks = re.split(r"^(## +.*?)\s*$", text.replace("\r\n", "\n"), flags=re.MULTILINE)
    general, parts, loose = [chunks[0].strip()], {}, []
    for k in range(1, len(chunks) - 1, 2):
        heading, body = chunks[k][2:].strip(), chunks[k + 1].strip()
        h = PART_HEAD_RE.match(heading)
        if not h:
            general.append(f"{chunks[k].strip()}\n\n{body}".strip())
            continue
        pid = guide_part(h.group(1), m)
        if pid and pid not in parts:
            parts[pid] = body
        else:
            loose.append((h.group(1).strip() or heading, body))
    return GuideBook("\n\n".join(g for g in general if g) + "\n", parts, loose)


def item_map(item_dir: Path) -> maps.Map | None:
    """The item's MAP.md, or None when it has none or it can't be read."""
    f = item_dir / maps.MAP
    try:
        return maps.parse(f.read_text(encoding="utf-8")) if f.exists() else None
    except maps.MapError:
        return None


def map_hash(item_dir: Path) -> str:
    f = item_dir / maps.MAP
    return guide_hash(f.read_text(encoding="utf-8")) if f.exists() else ""


def guide_gaps(item_dir: Path) -> list[str]:
    """The parts that steps build but the guide book has no section for (names), for the run's note."""
    m, guide, progress = item_map(item_dir), item_dir / GUIDE, item_dir / "PROGRESS.md"
    if m is None or not guide.exists() or not progress.exists():
        return []
    book = split_guide(guide.read_text(encoding="utf-8"), m)
    return [p.name for p, _ in maps.built_by(m, parse_progress(progress.read_text(encoding="utf-8")).steps)
            if p.id not in book.parts]


def guide_unarranged(item_dir: Path) -> str | None:
    """A guide book written before maps (no "## Part:" section), which the map run arranges around
    the map it draws: its text, or None."""
    f = item_dir / GUIDE
    text = f.read_text(encoding="utf-8") if f.exists() else ""
    book = split_guide(text)
    return text if text.strip() and not book.parts and not book.loose else None


def approval_waits(item_dir: Path) -> str:
    """Why the guide book can't be approved right now, or "". Approving it approves the map, so a map
    change of yours must be saved and answered first: the answer may change the guide book."""
    if load_draft(item_dir):
        return ("Your changes to the map aren't saved yet. Save them on the Map tab (Claude answers them first) "
                "or discard them, then approve the guide book and the map together.")
    if change_state(item_dir):
        return ("Claude hasn't finished with your change yet, and it may change this guide book. Approve it once "
                "the change is answered.")
    return ""


def approve_guide(item_dir: Path) -> None:
    """You approved the guide book, and the map with it (SPEC.md 5.8, part 4)."""
    g = guide_record(item_dir)
    g.update(approved=True, approved_at=time.time(), map=map_hash(item_dir))
    save_guide_record(item_dir, g)


# ---------- changing the map, and wishes (SPEC.md 5.8, part 3; PRODUCT.md 3C and 10.3) ----------
#
# You change work in development by saving its map or by writing a wish in plain words, with files
# if they help; files attached to planned work count too. You never name parts. One change run
# answers in CHANGE.md, starting with "What I understood:". It applies a straightforward change
# itself (the map, the plan, the guide book; Undo reverses it) or asks you first, with its options as
# buttons, Reply and "Drop my change". Building pauses until then. .map\ holds the runner's records,
# which no run writes:
#   answered.md      the map as Claude last answered it: what you changed is MAP.md against this
#   draft.md         your edits on the Map tab until you save them (draft.json: the map they began from)
#   state.json       {"change": {"state": "review" or "asks", "round", "since", "answered"},
#                     "attached": [files attached for the change], "undo": {the last change applied}}
#   before-<time>\   MAP.md, GUIDE.md, PLAN.md, PROGRESS.md, CHANGE.md and answered.md before a change
#                    run, with the briefs it made stale (briefs\), for Undo
#   changes\<time>.md and .json   each change: the discussion, and what it did (the What changed list)

CHANGE, MAP_DIR = "CHANGE.md", ".map"
CHANGE_FILES = (maps.MAP, GUIDE, "PLAN.md", "PROGRESS.md", CHANGE)
OUTCOME_RE = re.compile(r"^\W*Outcome:\W*(applied|asks|looks|no change)\b", re.IGNORECASE | re.MULTILINE)
UNDERSTOOD_RE = re.compile(r"What I understood:\**\s*(.+?)\s*(?=\n\s*\n|\n#|\Z)", re.IGNORECASE | re.DOTALL)
OPTIONS_RE = re.compile(r"^#+\s*Options\s*$(.*?)(?=^#|^\W*Outcome:|\Z)", re.IGNORECASE | re.MULTILINE | re.DOTALL)
OPTION_RE = re.compile(r"^\s*(?:[-*]|\d+[.)])\s+(.+?)\s*$")
NEW_LOOK_RE = re.compile(r"^\W*New look:\W*yes\b", re.IGNORECASE | re.MULTILINE)
DRAFT, DRAFT_BASE = "draft.md", "draft.json"


def change_record(item_dir: Path) -> dict:
    data = read_json(item_dir / MAP_DIR / "state.json", {})
    return data if isinstance(data, dict) else {}


def save_change_record(item_dir: Path, data: dict) -> None:
    write_json(item_dir / MAP_DIR / "state.json", data)


def answered_map(item_dir: Path) -> str | None:
    """The map as Claude last answered it (None: no map was answered yet)."""
    f = item_dir / MAP_DIR / "answered.md"
    return f.read_text(encoding="utf-8") if f.exists() else None


def keep_answered(item_dir: Path) -> None:
    """MAP.md as it stands is answered: after every run that writes it, so the runs' own maps never
    count as a change of yours."""
    src, dest = item_dir / maps.MAP, item_dir / MAP_DIR / "answered.md"
    if src.exists():
        write_text(dest, src.read_text(encoding="utf-8"))
    else:
        dest.unlink(missing_ok=True)


def map_changes(item_dir: Path) -> list[dict]:
    """What you changed on the map since Claude last answered it (maps.compare: {"text", "parts"}).
    [] when nothing changed, or when either map can't be read."""
    old, f = answered_map(item_dir), item_dir / maps.MAP
    if old is None or not f.exists():
        return []
    try:
        return maps.compare(maps.parse(old), maps.parse(f.read_text(encoding="utf-8")))
    except maps.MapError:
        return []


def change_state(item_dir: Path) -> str:
    """"" (nothing waits), "review" (a wish, files or a map change wait for the change run, and
    building pauses) or "asks" (Claude asked you first: building waits for your answer)."""
    state = (change_record(item_dir).get("change") or {}).get("state")
    if state in ("review", "asks"):
        return state
    return "review" if map_changes(item_dir) else ""


def change_key(item_dir: Path) -> int:
    """Which change the change run's tries count for: anything new you write or save is a new change,
    with fresh tries, so one that failed twice never blocks the next."""
    texts = [(item_dir / f).read_text(encoding="utf-8") if (item_dir / f).exists() else "" for f in (CHANGE, maps.MAP)]
    return int(hashlib.sha256("\0".join(texts).encode("utf-8")).hexdigest()[:7], 16)


def _add_section(item_dir: Path, heading: str, body: str) -> None:
    """Add your part of a discussion to CHANGE.md. A heading's "(YYYY-MM-DD)" gets today's time too
    ("(2026-12-16 21:24)"), so the conversation shows it in the right place among the day's other
    events (the user's report of 2026-12-16: a wish showed above an earlier approval)."""
    heading = re.sub(r"\((\d{4}-\d{2}-\d{2})\)$", lambda m: f"({m.group(1)} {time.strftime('%H:%M')})"
                     if m.group(1) == time.strftime("%Y-%m-%d") else m.group(0), heading)
    path = item_dir / CHANGE
    old = path.read_text(encoding="utf-8").rstrip("\n") if path.exists() else "# Your change"
    write_text(path, f"{old}\n\n## {heading}\n\n{body.strip()}\n")


def _now_waiting(rec: dict) -> None:
    """Your words or your map now wait for the change run. While Claude was asking you, they are your
    reply, and the next answer is a new round."""
    old = rec.get("change") or {}
    asks = old.get("state") == "asks"
    rec["change"] = {"state": "review", "round": int(old.get("round") or 1) + (1 if asks else 0),
                     "since": old.get("since") if old.get("state") == "review" else time.time()}


def _attached_text(names: list[str]) -> str:
    return ("I attached " + ", ".join(f"`attachments\\{n}`" for n in names)
            + " (my comments are in `attachments\\NOTES.md`).")


def wish(item_dir: Path, text: str, names: list[str], day: str) -> None:
    """A wish in plain words from the message box, maybe with files (attachments\\, already added).
    While Claude asks you, it is your reply; before Claude has answered, it adds to what you said."""
    rec = change_record(item_dir)
    asks = (rec.get("change") or {}).get("state") == "asks"
    body = text.strip() + ("\n\n" + _attached_text(names) if names else "")
    _add_section(item_dir, f"{'Your reply' if asks else 'Your wish'} ({day})", body)
    if names:
        rec["attached"] = list(dict.fromkeys([*pending_attachments(item_dir), *names]))
    _now_waiting(rec)
    save_change_record(item_dir, rec)


def attach_pending(item_dir: Path, names: list[str], day: str) -> None:
    """Files you attached to work that is already planned (the Files tab) are a change too: the change
    run says how they fit, and changes the plan or asks you first."""
    if not names or not (item_dir / "PLAN.md").exists():
        return
    wish(item_dir, "", names, day)


def pending_attachments(item_dir: Path) -> list[str]:
    """Files attached for the change that waits, until it is answered."""
    return [n for n in change_record(item_dir).get("attached") or [] if isinstance(n, str)]


def unattach_pending(item_dir: Path, name: str) -> None:
    """A file attached for the change was removed before Claude answered. If attaching files was the
    whole change, nothing waits any more."""
    rec = change_record(item_dir)
    if name not in (rec.get("attached") or []):
        return
    rec["attached"] = [n for n in rec["attached"] if n != name]
    if not rec["attached"]:
        rec.pop("attached")
        path = item_dir / CHANGE
        said = [body for _, body in md_sections(path.read_text(encoding="utf-8"))] if path.exists() else []
        only_files = all(b.startswith("I attached ") for b in said)
        if only_files and (rec.get("change") or {}).get("state") == "review" and int(rec["change"].get("round") or 1) == 1:
            path.unlink(missing_ok=True)
            rec["change"] = None
    save_change_record(item_dir, rec)


def note_map_changes(item_dir: Path, changed: list[dict], day: str) -> None:
    """Before the change run: what you changed on the map goes into CHANGE.md as your words, so the
    discussion and What changed keep it. Not again when the last list there says the same."""
    if not changed:
        return
    body = "\n".join(f"- {c['text']}" for c in changed)
    path = item_dir / CHANGE
    said = [b for h, b in md_sections(path.read_text(encoding="utf-8"))
            if h.lower().startswith("your map changes")] if path.exists() else []
    if not said or said[-1].strip() != body.strip():
        _add_section(item_dir, f"Your map changes ({day})", body)


def choose_option(item_dir: Path, n: int, day: str, words: str = "") -> str:
    """You pressed one of the options Claude offered (with words of yours, if you wrote any): the
    change run applies it next. Returns the option's text ("" if there is no such option)."""
    offered = options(last_answer(item_dir))
    if (change_record(item_dir).get("change") or {}).get("state") != "asks" or not 1 <= n <= len(offered):
        return ""
    wish(item_dir, f"I choose option {n}: {offered[n - 1]}" + (f"\n\n{words.strip()}" if words.strip() else ""),
         [], day)
    return offered[n - 1]


# --- the map's draft, while you edit it on the Map tab ---

def load_draft(item_dir: Path) -> tuple[str, str] | None:
    """Your unsaved edits of the map: (the draft's text, the hash of the map it began from)."""
    f = item_dir / MAP_DIR / DRAFT
    if not f.exists():
        return None
    base = read_json(item_dir / MAP_DIR / DRAFT_BASE, {})
    return f.read_text(encoding="utf-8"), str(base.get("base", "") if isinstance(base, dict) else "")


def save_draft(item_dir: Path, text: str) -> None:
    """Keep an edit of the map as a draft. The first edit notes the map it began from, so saving can
    tell whether a run changed the map meanwhile."""
    if not (item_dir / MAP_DIR / DRAFT).exists():
        current = item_dir / maps.MAP
        write_json(item_dir / MAP_DIR / DRAFT_BASE,
                   {"base": guide_hash(current.read_text(encoding="utf-8")) if current.exists() else "",
                    "since": time.time()})
    write_text(item_dir / MAP_DIR / DRAFT, text)


def discard_draft(item_dir: Path) -> None:
    for name in (DRAFT, DRAFT_BASE):
        (item_dir / MAP_DIR / name).unlink(missing_ok=True)


class DraftError(ValueError):
    """Your draft can't be saved; the message says why."""


def save_map(item_dir: Path, day: str) -> list[dict]:
    """Save: your draft becomes MAP.md. While Claude asks you, saving is your reply. Returns what you
    changed since Claude last answered the map ([]: nothing that needs an answer). Raises DraftError."""
    d = load_draft(item_dir)
    if d is None:
        raise DraftError("There is nothing to save: you haven't changed the map.")
    text, base = d
    f = item_dir / maps.MAP
    current = f.read_text(encoding="utf-8") if f.exists() else ""
    if guide_hash(current) != base:
        raise DraftError("The map changed while you were editing it (a run updated it). Your edits are "
                         "kept as a draft: discard them and make them again on the new map.")
    found = maps.problems(text)
    if found:
        raise DraftError("Your map can't be read: " + "; ".join(found[:3]))
    if answered_map(item_dir) is None and current:
        keep_answered(item_dir)                   # the first change on a map from before part 3
    write_text(f, text.rstrip("\n") + "\n")
    discard_draft(item_dir)
    changed = map_changes(item_dir)
    rec = change_record(item_dir)
    if (rec.get("change") or {}).get("state") == "asks":
        _add_section(item_dir, f"Your reply ({day})", "I changed the map again: the list of map changes "
                     "now shows everything I changed since your last answer.")
        _now_waiting(rec)
        save_change_record(item_dir, rec)
    return changed


# --- Claude's answer ---

def last_answer(item_dir: Path, text: str | None = None) -> str:
    """Claude's latest answer in the discussion (CHANGE.md, or the text given), or ""."""
    if text is None:
        path = item_dir / CHANGE
        text = path.read_text(encoding="utf-8") if path.exists() else ""
    answers = [body for heading, body in md_sections(text) if re.search(r"my answer", heading, re.IGNORECASE)]
    return answers[-1] if answers else ""


def outcome(answer: str) -> str:
    """"applied", "asks", "looks" (a project's new look: three are drawn to pick from), "no change",
    or "" when the answer doesn't say."""
    found = OUTCOME_RE.findall(answer)
    return found[-1].lower() if found else ""


def understood(answer: str) -> str:
    m = UNDERSTOOD_RE.search(answer)
    return " ".join(m.group(1).split()) if m else ""


def options(answer: str) -> list[str]:
    """The options Claude offers when it asks you first: one button each."""
    m = OPTIONS_RE.search(answer)
    lines = [OPTION_RE.match(line) for line in m.group(1).splitlines()] if m else []
    return [x.group(1).strip("* ") for x in lines if x][:6]


def asks_new_look(answer: str) -> bool:
    """Whether the change settles on a new look: the answer has the line "New look: yes"
    (prompts\\execute_change.md)."""
    return bool(NEW_LOOK_RE.search(answer))


# --- Undo, Drop my change, and What changed ---

def snapshot(item_dir: Path) -> str:
    """Before a change run: the files it may change, and the answered map, in .map\\before-<time>\\.
    Returns the folder's name."""
    name = "before-" + time.strftime("%Y%m%d-%H%M%S")
    folder = item_dir / MAP_DIR / name
    n = 2
    while folder.exists():
        folder = item_dir / MAP_DIR / f"{name}-{n}"
        n += 1
    folder.mkdir(parents=True)
    for f in CHANGE_FILES:
        if (item_dir / f).is_file():
            shutil.copy2(item_dir / f, folder / f)
    if (item_dir / MAP_DIR / "answered.md").is_file():
        shutil.copy2(item_dir / MAP_DIR / "answered.md", folder / "answered.md")
    return folder.name


def restore(item_dir: Path, name: str, files=CHANGE_FILES) -> None:
    """Put the files back as the snapshot has them; one the snapshot doesn't hold didn't exist."""
    folder = item_dir / MAP_DIR / name
    for f in files:
        if (folder / f).is_file():
            shutil.copy2(folder / f, item_dir / f)
        else:
            (item_dir / f).unlink(missing_ok=True)


def drop_snapshots(item_dir: Path, keep: str = "") -> None:
    folder = item_dir / MAP_DIR
    for p in folder.glob("before-*") if folder.is_dir() else []:
        if p.is_dir() and p.name != keep:
            shutil.rmtree(p, ignore_errors=True)


def archive_change(item_dir: Path, result: str, **facts) -> str:
    """The change is settled ("applied", "no change" or "dropped"): CHANGE.md goes to What changed as
    .map\\changes\\<time>.md, next to a record of what the change did. Returns the record's name."""
    folder = item_dir / MAP_DIR / "changes"
    folder.mkdir(parents=True, exist_ok=True)
    name, n = time.strftime("%Y%m%d-%H%M%S"), 2
    while (folder / f"{name}.json").exists():
        name, n = f"{time.strftime('%Y%m%d-%H%M%S')}-{n}", n + 1
    path = item_dir / CHANGE
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if path.exists():
        os.replace(path, folder / f"{name}.md")
    write_json(folder / f"{name}.json", {"at": time.time(), "outcome": result,
                                         "understood": understood(last_answer(item_dir, text)), **facts})
    return name


def change_history(item_dir: Path) -> list[dict]:
    """What changed, newest first: each record with its "name" (and its discussion in <name>.md)."""
    folder = item_dir / MAP_DIR / "changes"
    out = []
    for f in folder.glob("*.json") if folder.is_dir() else []:
        rec = read_json(f, {})
        if isinstance(rec, dict):
            out.append({**rec, "name": f.stem})
    return sorted(out, key=lambda r: (float(r.get("at") or 0), r["name"]), reverse=True)


def done_count(item_dir: Path) -> int:
    progress = item_dir / "PROGRESS.md"
    return sum(s.done for s in parse_progress(progress.read_text(encoding="utf-8")).steps) if progress.exists() else 0


def can_undo(item_dir: Path) -> bool:
    """Undo is offered for the last change Claude applied, as long as no step was built since and no
    other change waits."""
    u = change_record(item_dir).get("undo")
    return (isinstance(u, dict) and (item_dir / MAP_DIR / str(u.get("snapshot", "-"))).is_dir()
            and change_state(item_dir) == "" and done_count(item_dir) == int(u.get("done", -1)))


def undo_change(item_dir: Path) -> list[str]:
    """Undo the last change Claude applied: the map goes back to how it was before your change, the
    guide book, the plan and the steps to how they were before the run, and the briefs it put aside
    come back. Briefs written since for the steps it changed are put aside. Returns those."""
    rec = change_record(item_dir)
    u = rec["undo"]
    folder = item_dir / MAP_DIR / u["snapshot"]
    before = plan_steps(item_dir)
    restore(item_dir, u["snapshot"], (GUIDE, "PLAN.md", "PROGRESS.md"))
    old_map = folder / "answered.md" if (folder / "answered.md").is_file() else folder / maps.MAP
    if old_map.is_file():
        write_text(item_dir / maps.MAP, old_map.read_text(encoding="utf-8"))
    else:
        (item_dir / maps.MAP).unlink(missing_ok=True)
    keep_answered(item_dir)
    moved = drop_stale_briefs(item_dir, before)
    for brief in sorted((folder / "briefs").glob("*.md")) if (folder / "briefs").is_dir() else []:
        (item_dir / "steps").mkdir(exist_ok=True)
        shutil.copy2(brief, item_dir / "steps" / brief.name)
    if u.get("look"):
        undo_new_look(item_dir, Path(u["look"]))
    if (item_dir / GUIDE).exists():
        guide_agreed(item_dir, approved=bool(guide_record(item_dir).get("approved")))
    record = item_dir / MAP_DIR / "changes" / f"{u.get('record')}.json"
    if record.exists():
        data = read_json(record, {})
        write_json(record, {**(data if isinstance(data, dict) else {}), "undone": time.time()})
    rec.pop("undo")
    save_change_record(item_dir, rec)
    drop_snapshots(item_dir)
    return moved


def undo_new_look(item_dir: Path, aside: Path) -> None:
    """Undo of a change that started the look again: the design it put aside comes back."""
    if not aside.is_dir():
        return
    earlier = design_record(item_dir).get("earlier") or []
    folder = item_dir / shots.DESIGN_DIR
    if (item_dir / shots.DESIGN).exists() or any(folder.iterdir() if folder.is_dir() else []):
        new_look(item_dir, keep_tried=True)       # anything made since goes aside in turn
    folder.mkdir(exist_ok=True)
    for p in sorted(aside.iterdir()):
        os.replace(p, item_dir / shots.DESIGN if p.name == shots.DESIGN else folder / p.name)
    if earlier:
        record = dict(earlier[-1])
        if earlier[:-1]:
            record["earlier"] = earlier[:-1]
        save_design_record(item_dir, record)


def drop_change(item_dir: Path, result: str = "dropped", **facts) -> None:
    """Drop my change: the map goes back to the version Claude last answered, the files you attached
    for it are removed, and the discussion goes to What changed as dropped (or as `result`: on a
    project's page, a bigger request you approved, or put off with Not now)."""
    rec = change_record(item_dir)
    changed = map_changes(item_dir)
    old = answered_map(item_dir)
    if old is not None:
        write_text(item_dir / maps.MAP, old)
    for name in pending_attachments(item_dir):
        attachments.remove(item_dir / attachments.ATTACH, name)
    if (item_dir / CHANGE).exists() or changed:
        archive_change(item_dir, result, map_changes=[c["text"] for c in changed],
                       parts=sorted({p for c in changed for p in c["parts"]}), **facts)
    rec.pop("attached", None)
    rec["change"] = None
    save_change_record(item_dir, rec)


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
# "pick" (the look's number), "picks" (all the looks ticked, to combine), "note" (the user's note with
# the pick), "opinions" ({n: what the user likes or doesn't about look n}), "change" (changes asked for).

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


def picked_looks(d: dict) -> list[int]:
    """The looks you picked: one, or several to combine (the user's request of 2026-12-16)."""
    picks = [int(n) for n in d.get("picks") or [] if str(n).isdigit()]
    return picks or ([int(d["pick"])] if d.get("pick") else [])


def pick_look(item_dir: Path, picks, note: str, opinions: dict | None = None, taste_queue: Path | None = None,
              app: str = "") -> None:
    """You picked a look, or ticked several to combine (again, or others): the design is written (again)
    from them. opinions ({n: what you like or don't about look n}) go to the design run, and with
    taste_queue as a note for the taste run (taste.py)."""
    picks = sorted({int(n) for n in ([picks] if isinstance(picks, int) else picks)})
    said = taste.clean_opinions(opinions or {})
    d = design_record(item_dir)
    d.update(pick=picks[0], picks=picks, note=note, opinions=said, picked=time.time(), written=None,
             approved=None, change=None)
    save_design_record(item_dir, d)
    if taste_queue is not None:
        taste.note_pick(taste_queue, app or item_dir.name, item_dir / shots.DESIGN_DIR, picks, note, said)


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
    """After a change to the plan (or its Undo): move aside every brief that covers a step whose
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
    """A plan change may not untick, drop or reword a finished step. Its part tag may change, when
    the part it built was renamed into another or removed (SPEC.md 5.8)."""
    def line(t: str) -> str:
        return maps.strip_tags(t.split("\n", 1)[0]).strip()
    done = {n: line(t) for n, t in before.items() if t.startswith("x ")}
    return all(after.get(n, "").startswith("x ") and line(after[n]) == text for n, text in done.items())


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
    if (dest / HOME_DOCS / maps.MAP).is_file():
        record.append(f"- `{HOME_DOCS}\\{maps.MAP}` (copied here): the app's map: its parts, what each does, the "
                      "code that makes it up and how the parts connect. Start here to find your way around.")
    if (dest / HOME_DOCS / GUIDE).is_file():
        record.append(f"- `{HOME_DOCS}\\{GUIDE}` (copied here): the guide book, the app from the user's side.")
    if (dest / HOME_DOCS / manual.MANUAL).is_file():
        record.append(f"- `{HOME_DOCS}\\{manual.MANUAL}` (copied here): the app's manual, a page with pictures of "
                      "how it works and the methods behind it. Open it in a browser.")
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


HOME_DOCS = "docs\\idea-thinkerer"       # where a finished app's map and guide book go in its own folder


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
    # Its map and guide book go with it too, so chats in the new folder have them (the user's request of
    # 2026-12-14). The audits the steps kept are inside app\ already.
    kept = [f for f in (maps.MAP, GUIDE, manual.MANUAL) if (item_dir / f).is_file()]
    if kept:
        (dest / HOME_DOCS).mkdir(parents=True, exist_ok=True)
        for f in kept:
            shutil.copy2(item_dir / f, dest / HOME_DOCS / f)
    write_handoff(item_dir, item, dest)
    item["home"] = str(dest)
    tidy(item_dir)
    return dest


PACKAGE_DIRS = {p.rstrip("/") for p in PACKAGE_EXCLUDES if p.endswith("/")}


def long_path(path: Path) -> Path:
    """A path Windows takes past 260 characters (\\\\?\\C:\\...): Gradle's and NuGet's caches go deeper
    than that, and Windows then can't find the files to delete (checks\\t13, 2026-12-14)."""
    p = str(Path(path).resolve())
    return Path(p if os.name != "nt" or p.startswith("\\\\") else "\\\\?\\" + p)


def tidy(item_dir: Path) -> int:
    """Once a finished build is in your folder: delete the installed packages and caches in its lab
    folder (app\\ and repo\\), keeping its records (NEXT-PLAN 3.4, 2026-12-14). They are Linux ones from
    the build steps, of no use on Windows, and a build that goes on installs them again. Returns the
    number of folders removed; an unfinished build is left alone."""
    progress = item_dir / "PROGRESS.md"
    if not progress.exists() or parse_progress(progress.read_text(encoding="utf-8")).state != "DONE":
        return 0
    removed = 0
    for top in (item_dir / "app", item_dir / "repo"):
        if not top.is_dir():
            continue
        for folder, dirs, _ in os.walk(top):
            for d in [d for d in dirs if d in PACKAGE_DIRS or d == ".git"]:
                dirs.remove(d)                           # never into .git, nor into what goes
                if d != ".git":
                    try:                                 # read-only files too (Go's module cache)
                        remove_tree(long_path(Path(folder) / d))
                    except OSError:
                        shutil.rmtree(long_path(Path(folder) / d), ignore_errors=True)
                    removed += 1
    return removed


def remove_item(slug: str, lab: Path = LAB) -> None:
    shutil.rmtree(lab / slug, ignore_errors=True)


def project_deny_rules(project: dict) -> list[str]:
    """The deny rules in the project's own .claude\\settings.json, plus projects.toml's extra_deny.
    They are read in your folder (a copy may lack an untracked settings file); for the app's copy of
    it (copies.view), the rules naming your folder's path are given for the copy's path too."""
    found = list(project.get("extra_deny", []))
    folder = project.get("folder") or project["path"]
    settings = Path(folder) / ".claude" / "settings.json"
    try:
        found += json.loads(settings.read_text(encoding="utf-8")).get("permissions", {}).get("deny", [])
    except (OSError, ValueError):
        pass
    if project.get("folder") and project["folder"] != project["path"]:
        found = rules.for_copy(found, project["folder"], project["path"])
    return found
