"""Audits (SPEC.md sections 5.4 and 5.8): the runner's deterministic side.

- Staleness is checked read-only, the same way audit_status.py does it (`git diff --quiet
  <last_audited_commit> HEAD -- <scope>`), so a check never writes into a project.
- The runner itself runs audit_status.py init, layout, install-hooks and status.
- Claude's audit runs get the audit-update skill through a per-run plugin folder, because
  --restricted runs don't load your own skills (phase0\\FINDINGS.md).
- Audits during a build (the user's decisions of 2026-12-11): a lab copy has its own audits, with
  units chosen by rule (units_by_rule); each step updates the audits of the folders it changed and
  the runner pins them to the step's commit (repin_after_step); a second check against the code
  sets last_verified_commit (verify_due).
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from common import NOWIN, STATE, python_exe, write_text
from tasks import SETUP_KIND                     # noqa: F401  (one definition, in tasks.py)

AUDITS = ".claude_audits"
SCRIPT = Path.home() / ".audit" / "scripts" / "audit_status.py"
SKILL = Path.home() / ".claude" / "skills" / "audit-update" / "SKILL.md"
PLUGIN = STATE / "plugin"

# Shapes of the only shell commands an audit run may use (the skill's own list). The gate
# fullmatches the whole command against these, after rejecting chaining, pipes and redirection.
_SHA = r"[0-9a-fA-F]{7,40}"
_REF = rf"(?:{_SHA}|HEAD)"
_PATH = r'(?:"[\w .+@/-]+"|[\w.+@/-]+)'       # a quoted path may hold spaces ("Piano Edu.py")
_PATHS = rf"{_PATH}(?: {_PATH})*"
SHELL_ALLOW = [
    r"python (?:\$HOME|~)/\.audit/scripts/audit_status\.py status",
    r"git rev-parse HEAD",
    rf"git diff (?:--name-only |--stat )?{_REF} {_REF} -- {_PATHS}",
    rf"git log --oneline {_REF}\.\.{_REF} -- {_PATHS}",
    rf"git status --short(?: -- {_PATHS})?",
    rf'git grep -c "" HEAD(?: -- {_PATHS})?',                 # line counts only, never contents
    rf"git ls-tree --name-only HEAD(?: {_PATH})?",
]
# Permission rules that let those commands through the CLI's own permission check
# (the gate above is what actually narrows them).
SHELL_PERMISSIONS = [
    "Bash(python $HOME/.audit/scripts/audit_status.py status)",
    "Bash(python ~/.audit/scripts/audit_status.py status)",
    "Bash(git rev-parse HEAD)", "Bash(git diff *)", "Bash(git log *)", "Bash(git status *)",
    "Bash(git grep *)", "Bash(git ls-tree *)",
]


@dataclass
class ProjectAudits:
    name: str
    path: Path
    git: bool
    has_audits: bool
    scopes: list[str] = field(default_factory=list)
    stale: list[str] = field(default_factory=list)
    due: list[str] = field(default_factory=list)     # due a second check against the code, longest-waiting first
    has_map: bool | None = None                      # projects\<name>\MAP.md exists (None: not looked at)
    # What you asked for on the project's page (projectwork.py, part 5), filled in by the runner:
    change: str = ""                                 # lab.change_state of projects\<name>\
    change_key: int = 0                              # lab.change_key: which change the tries count for
    batch: list = field(default_factory=list)        # the requests the next run takes (projectwork.batch)
    new_units: list = field(default_factory=list)    # folders you agreed to add as units, without an audit yet


@dataclass
class Unit:
    """One audit: its AUDIT.md and its two pins (the second may be "": never checked)."""
    scope: str
    path: Path
    audited: str
    verified: str
    stale: bool


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, creationflags=NOWIN)


def changed_since(root: Path, sha: str, scope: str) -> bool:
    """Has scope changed between sha and HEAD? An unknown sha or scope counts as changed."""
    return not scope or not sha or _git(root, "diff", "--quiet", sha, "HEAD", "--", scope).returncode != 0


def read_units(root: Path) -> list[Unit]:
    """Every AUDIT.md under root\\.claude_audits, read-only."""
    audits_dir = root / AUDITS
    units = []
    for audit in sorted(audits_dir.rglob("AUDIT.md")) if audits_dir.is_dir() else []:
        fm = parse_frontmatter(audit.read_text(encoding="utf-8", errors="replace"))
        scope, sha = fm.get("scope", ""), fm.get("last_audited_commit", "")
        label = scope or str(audit.parent.relative_to(audits_dir)).replace("\\", "/")
        units.append(Unit(label, audit, sha, fm.get("last_verified_commit", ""),
                          stale=changed_since(root, sha, scope)))
    return units


def commit_time(root: Path, sha: str) -> float | None:
    out = _git(root, "log", "-1", "--format=%ct", sha)
    try:
        return float(out.stdout.decode().strip()) if out.returncode == 0 else None
    except ValueError:
        return None


def verify_due(root: Path, unit: Unit, days: float | None = None, now: float | None = None,
               since: str | None = None) -> bool:
    """Is this audit due its second check against the code?

    - Never checked, or its code changed since the last check. A check of unchanged code finds
      nothing new.
    - days: in your projects, only once that check is also more than `days` old (by its commit's
      date), so each audit is checked about once a month at most (SPEC.md 5.8).
    - since: in a lab copy, only audits whose code the work changed since the copy's baseline; a
      copy of your project doesn't check the parts it never touched."""
    if since and not changed_since(root, since, unit.scope):
        return False
    if not unit.verified:
        return True
    if not changed_since(root, unit.verified, unit.scope):
        return False
    if days is None:
        return True
    when = commit_time(root, unit.verified)
    return when is None or (time.time() if now is None else now) - when >= days * 86400


def parse_frontmatter(text: str) -> dict:
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    fields = {}
    for line in text[3:end].strip("\n").splitlines():
        key, sep, val = line.partition(":")
        if sep:
            fields[key.strip()] = val.strip()
    return fields


def check_project(name: str, project: dict, verify_days: float | None = None) -> ProjectAudits:
    """Read-only: is it a git repo, does it have audits, which are stale, and (given verify_days)
    which are due a second check, never-checked ones first, then the one checked longest ago."""
    path = Path(project["path"])
    git = path.is_dir() and _git(path, "rev-parse", "--is-inside-work-tree").returncode == 0
    result = ProjectAudits(name, path, git, has_audits=False)
    if not git or not (path / AUDITS).is_dir():
        return result
    units = read_units(path)
    result.scopes = [u.scope for u in units]
    result.stale = [u.scope for u in units if u.stale]   # changed, or unknown sha/scope: like the script
    result.has_audits = bool(units)
    if verify_days is not None:
        due = [u for u in units if not u.stale and verify_due(path, u, verify_days)]
        due.sort(key=lambda u: (bool(u.verified), commit_time(path, u.verified) or 0 if u.verified else 0))
        result.due = [u.scope for u in due]
    return result


# ---------- audits inside a lab copy (SPEC.md 5.8, part 1) ----------

# Which files count as code for the unit rule, and folders that never get an audit of their own.
CODE_EXT = {".py", ".pyw", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".vue", ".svelte", ".html",
            ".htm", ".css", ".scss", ".cs", ".c", ".h", ".cpp", ".hpp", ".cc", ".java", ".kt", ".go",
            ".rs", ".rb", ".php", ".swift", ".m", ".ino", ".lua", ".sh", ".ps1", ".bat", ".sql", ".r",
            ".jl", ".dart"}
SKIP_DIRS = {"vendor", "third_party", "dist", "build", "node_modules", "venv", "__pycache__", "fixtures",
             "testdata", "test_data", "__snapshots__", "snapshots"}
UNIT_MIN_MODULES, UNIT_MIN_LINES = 2, 300       # your friend's rule, agreed 2026-12-11
MAX_CODE_BYTES = 2_000_000


def code_files(work: Path) -> dict[str, int]:
    """{path: lines} of the tracked code files at HEAD, skipping hidden, vendored and test-data folders."""
    out = _git(work, "ls-files", "-z")
    files = {}
    for f in out.stdout.decode("utf-8", "replace").split("\0") if out.returncode == 0 else []:
        parts = f.split("/")
        if not f or any(p.startswith(".") or p.lower() in SKIP_DIRS for p in parts[:-1]):
            continue
        if Path(f).suffix.lower() not in CODE_EXT:
            continue
        try:
            data = (work / f).read_bytes()[:MAX_CODE_BYTES]
        except OSError:
            continue
        files[f] = data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)
    return files


def units_by_rule(files: dict[str, int]) -> list[str]:
    """The audit units the rule gives: each top folder of code, and a folder inside it once it holds
    two code files and about 300 lines. A folder whose code all sits in one subfolder hands its place
    to that subfolder, so no two units cover the same files. A file at the top with 300 lines or
    more is a unit of its own."""
    def inside(folder: str) -> dict[str, int]:
        return {f: n for f, n in files.items() if f.startswith(folder + "/")}

    def passes_through(folder: str) -> str | None:
        """The one subfolder holding all of folder's code, if folder has no code files of its own."""
        below = inside(folder)
        if not below or any("/" not in f[len(folder) + 1:] for f in below):
            return None
        children = {f[len(folder) + 1:].split("/")[0] for f in below}
        return f"{folder}/{children.pop()}" if len(children) == 1 else None

    units = [f for f, n in sorted(files.items()) if "/" not in f and n >= UNIT_MIN_LINES]
    for top in sorted({f.split("/")[0] for f in files if "/" in f}):
        while (child := passes_through(top)) is not None:
            top = child
        units.append(top)
        folders = {"/".join(f.split("/")[:i]) for f in inside(top) for i in range(top.count("/") + 2,
                                                                                    f.count("/") + 1)}
        for folder in sorted(folders):
            below = inside(folder)
            if (len(below) >= UNIT_MIN_MODULES and sum(below.values()) >= UNIT_MIN_LINES
                    and passes_through(folder) is None):
                units.append(folder)
    return units


def lab_state(work: Path, baseline: str | None, wanted: list[str] | None = None) -> dict[str, list[str]]:
    """What the audits of a lab copy need before the next brief or the hand-over:
    - missing: units with no AUDIT.md yet. wanted: the units of the project a copy came from, which
      you approved; None: the units the rule gives (a new app, or a project without audits)
    - stale: audits whose code changed since they were last updated
    - unverified: audits due their second check (only code the work changed since its baseline)."""
    units = read_units(work)
    have = {u.scope for u in units}
    missing = [s for s in (units_by_rule(code_files(work)) if wanted is None else wanted) if s not in have]
    return {"missing": missing, "stale": [u.scope for u in units if u.stale],
            "unverified": [u.scope for u in units if not u.stale and verify_due(work, u, since=baseline)]}


def init_folder(root: Path) -> None:
    """What `audit_status.py init` makes: .claude_audits\\ with a .gitignore holding `*` (so nothing in
    it is ever committed) and a config.json template. Done here so a lab copy needs no subprocess."""
    folder = root / AUDITS
    folder.mkdir(exist_ok=True)
    if not (folder / ".gitignore").exists():
        write_text(folder / ".gitignore", "*\n")
    if not (folder / "config.json").exists():
        write_text(folder / "config.json", json.dumps({
            "_about": "Per-project settings for /audit-update (tools: ~/.audit/scripts). "
                      "Read by the skill before it touches any audit.",
            "never_read": [], "guidance_files": [], "notes": []}, indent=2) + "\n")


PIN_RE = r"^{key}:[ \t]*.*$"


def set_pins(audit: Path, audited: str | None = None, verified: str | None = None) -> bool:
    """Set last_audited_commit and/or last_verified_commit in an AUDIT.md's frontmatter, adding the
    line if it's missing. False if the file has no frontmatter to put them in."""
    text = audit.read_text(encoding="utf-8")
    if not text.startswith("---") or (end := text.find("\n---", 3)) == -1:
        return False
    head, rest = text[:end], text[end:]
    for key, sha in (("last_audited_commit", audited), ("last_verified_commit", verified)):
        if sha is None:
            continue
        if re.search(PIN_RE.format(key=key), head, re.MULTILINE):
            head = re.sub(PIN_RE.format(key=key), f"{key}: {sha}", head, count=1, flags=re.MULTILINE)
        else:
            head = head.rstrip("\n") + f"\n{key}: {sha}"
    write_text(audit, head + rest)
    return True


def snapshot(work: Path) -> dict[str, tuple[str, bool]]:
    """{AUDIT.md path: (hash of its text, stale?)} before a step, for repin_after_step."""
    return {str(u.path): (hashlib.sha256(u.path.read_bytes()).hexdigest(), u.stale) for u in read_units(work)}


def repin_after_step(work: Path, before: dict[str, tuple[str, bool]], head: str) -> list[str]:
    """After a finished step is committed: pin to that commit every audit the step wrote or updated,
    if it was current before the step (a new one counts). An audit that was already behind keeps its
    old pin, so it shows stale and the next catch-up run fixes it properly. Returns the scopes pinned."""
    pinned = []
    for u in read_units(work):
        prev = before.get(str(u.path))
        changed = prev is None or prev[0] != hashlib.sha256(u.path.read_bytes()).hexdigest()
        if changed and (prev is None or not prev[1]) and set_pins(u.path, audited=head):
            pinned.append(u.scope)
    return pinned


def copy_project_audits(project: Path, base_commit: str, work: Path, baseline: str) -> list[str]:
    """Give a copy of a project that project's audits (SPEC.md 5.8): config.json, and each AUDIT.md
    that was current at the commit the copy was made from, pinned to the copy's baseline commit.
    One that wasn't current is left out, and the copy writes it afresh. Returns the scopes copied."""
    src = project / AUDITS
    copied = []
    if (src / "config.json").exists():
        shutil.copy2(src / "config.json", work / AUDITS / "config.json")
    for u in read_units(project):
        rel = u.path.relative_to(src)
        if not u.audited or _git(project, "diff", "--quiet", u.audited, base_commit, "--", u.scope).returncode != 0:
            continue
        dest = work / AUDITS / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(u.path, dest)
        text = dest.read_text(encoding="utf-8")
        write_text(dest, re.sub(PIN_RE.format(key="last_verified_commit") + r"\n?", "", text, flags=re.MULTILINE))
        set_pins(dest, audited=baseline)
        copied.append(u.scope)
    return copied


def _unpinned(text: str) -> str:
    for key in ("last_audited_commit", "last_verified_commit"):
        text = re.sub(PIN_RE.format(key=key) + r"\n?", "", text, flags=re.MULTILINE)
    return text


def keep_changed(work: Path, project: Path, kept: Path) -> list[str]:
    """When work on a copy of a project becomes a branch (SPEC.md 5.8, part 5): the audits it wrote or
    updated are kept in `kept` (mirroring .claude_audits\\) for copy_back once you merge, since the
    copy may be gone by then. Only audits current in the copy and different from the project's are
    kept. Returns their scopes."""
    src, ours = work / AUDITS, project / AUDITS
    if not ours.is_dir():
        return []
    out = []
    for u in read_units(work):
        if u.stale or not u.audited:
            continue
        rel = u.path.relative_to(src)
        text = u.path.read_text(encoding="utf-8")
        if (ours / rel).exists() and _unpinned((ours / rel).read_text(encoding="utf-8")) == _unpinned(text):
            continue
        (kept / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(u.path, kept / rel)
        out.append(u.scope)
    return out


def copy_back(kept: Path, project: Path, commit: str) -> list[str]:
    """Once you merged the branch: the kept audits go into the project, pinned to the branch's commit,
    which is now in your history. So each is current while your project still has that code, and the
    next refresh catches up if it changed since. Their second-check pin is dropped: that check was of
    the copy. Returns the scopes copied."""
    dest_root = project / AUDITS
    if not dest_root.is_dir() or not kept.is_dir():
        return []
    copied = []
    for f in sorted(kept.rglob("AUDIT.md")):
        dest = dest_root / f.relative_to(kept)
        dest.parent.mkdir(parents=True, exist_ok=True)
        text = f.read_text(encoding="utf-8")
        write_text(dest, re.sub(PIN_RE.format(key="last_verified_commit") + r"\n?", "", text, flags=re.MULTILINE))
        if set_pins(dest, audited=commit):
            copied.append(parse_frontmatter(text).get("scope") or str(f.parent.relative_to(kept)).replace("\\", "/"))
    return copied


# The note every project with audits gets in its CLAUDE.md (the user's decision of 2026-12-11; D3).
CLAUDE_NOTE = """## Codebase audits
Before reading source to understand structure, check `.claude_audits/AUDIT_INDEX.md` first.
It indexes per-module `AUDIT.md` files (under `.claude_audits/`, mirroring source paths) that
summarize purpose, key files, interfaces, dependencies, and known issues. Git hooks flag stale
audits after pulls and checkouts (no LLM calls). Use the `audit-update` skill to refresh.
"""


def add_claude_note(folder: Path) -> bool:
    """Add the audits note to folder\\CLAUDE.md, or write a CLAUDE.md holding only the note. False if
    the note (or another pointer to AUDIT_INDEX.md) is already there."""
    path = folder / "CLAUDE.md"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if "## Codebase audits" in text or "AUDIT_INDEX.md" in text:
        return False
    write_text(path, (text.rstrip("\n") + "\n\n" if text.strip() else "") + CLAUDE_NOTE)
    return True


def run_script(path: Path, *args: str) -> tuple[int, str]:
    out = subprocess.run([python_exe(), str(SCRIPT), *args], cwd=path, capture_output=True,
                         creationflags=NOWIN)
    return out.returncode, (out.stdout + out.stderr).decode("utf-8", "replace")


def git_snapshot(path: Path) -> str:
    """Everything git sees as changed or untracked. An audit run must leave this unchanged."""
    return _git(path, "status", "--porcelain", "--untracked-files=all").stdout.decode("utf-8", "replace")


def parse_units(proposal_text: str) -> list[str]:
    """Scopes from the "## Audit units" section: bullets that start with a `backticked/path`."""
    m = re.search(r"^## Audit units\s*\n(.*?)(?=^## |\Z)", proposal_text, re.MULTILINE | re.DOTALL)
    return re.findall(r"^\s*- `([^`]+)`", m.group(1), re.MULTILINE) if m else []


def never_read_rules(path: Path) -> list[str]:
    """config.json never_read globs as Read deny rules, so they are enforced, not only obeyed."""
    try:
        cfg = json.loads((path / AUDITS / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [f"Read({g})" for g in cfg.get("never_read", []) if isinstance(g, str) and g.strip()]


def build_plugin() -> Path:
    """A one-skill plugin holding a fresh copy of your audit-update skill (loads as idle:audit-update)."""
    shutil.rmtree(PLUGIN, ignore_errors=True)
    (PLUGIN / ".claude-plugin").mkdir(parents=True)
    write_text(PLUGIN / ".claude-plugin" / "plugin.json",
               json.dumps({"name": "idle", "version": "1.0.0",
                           "description": "Skills for idle-scheduler runs (copied before each run)"}))
    (PLUGIN / "skills" / "audit-update").mkdir(parents=True)
    shutil.copy2(SKILL, PLUGIN / "skills" / "audit-update" / "SKILL.md")
    return PLUGIN
