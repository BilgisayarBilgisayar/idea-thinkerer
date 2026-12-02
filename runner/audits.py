"""Audits in registered projects (SPEC.md section 5.4): the runner's deterministic side.

- Staleness is checked read-only, the same way audit_status.py does it (`git diff --quiet
  <last_audited_commit> HEAD -- <scope>`), so a check never writes into a project.
- The runner itself runs audit_status.py init, layout, install-hooks and status.
- Claude's audit runs get the audit-update skill through a per-run plugin folder, because
  --restricted runs don't load your own skills (phase0\\FINDINGS.md).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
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
_PATH = r'"?[\w.+@/-]+"?'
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


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, creationflags=NOWIN)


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


def check_project(name: str, project: dict) -> ProjectAudits:
    """Read-only: is it a git repo, does it have audits, which are stale."""
    path = Path(project["path"])
    git = path.is_dir() and _git(path, "rev-parse", "--is-inside-work-tree").returncode == 0
    result = ProjectAudits(name, path, git, has_audits=False)
    audits_dir = path / AUDITS
    if not git or not audits_dir.is_dir():
        return result
    for audit in sorted(audits_dir.rglob("AUDIT.md")):
        fm = parse_frontmatter(audit.read_text(encoding="utf-8", errors="replace"))
        scope, sha = fm.get("scope", ""), fm.get("last_audited_commit", "")
        label = scope or str(audit.parent.relative_to(audits_dir)).replace("\\", "/")
        result.scopes.append(label)
        if not scope or not sha or _git(path, "diff", "--quiet", sha, "HEAD", "--", scope).returncode != 0:
            result.stale.append(label)        # changed, or unknown sha/scope: stale, like the script
    result.has_audits = bool(result.scopes)
    return result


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
