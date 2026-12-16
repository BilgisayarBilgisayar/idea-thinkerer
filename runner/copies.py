"""The app's own copy of every project you registered (PRODUCT.md section 11; SPEC.md 5.9).

The app never writes in your folder (your decision of 2026-12-11). It keeps a git clone of the folder
in copies\\<name>\\ and does everything there: the audits, the map's reading, your messages and
requests, and the ideas built on the project (their lab copies are made from it). Your folder is only
read: on every pass the copy fetches what you've committed there and moves up to it, by a
fast-forward, or by a merge while the copy holds finished work that waits for your folder. Changes you
haven't committed are never seen.

A strict project's copy leaves out every file its rules mark as data (a sparse checkout; SPEC.md
section 6), and the deny rules written for your folder's path hold for the copy's path too
(rules.for_copy, through lab.project_deny_rules).

Finished work reaches a folder only when you press a button on the project's page:
- Put it in a new folder (deliver_new), the first time: the copy is cloned to a new folder, with its
  audits, which then is the project's folder in projects.toml (`from_app = true`, and `original`
  keeps where it was). Your original folder stays as the old version.
- Update my folder (deliver_update), for a folder that came from the app: a fast-forward to the
  copy's commit, so the old version stays in git and files git ignores (a database, your config)
  stay as they are. It refuses while you have changes there that aren't committed.

The one exception is the app itself (_claude): its own folder is used as it is.
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import time
from pathlib import Path

import audits
import rules
from common import COPIES, NOWIN, ROOT, STATE as STATE_DIR, read_json, write_json

# The app's merges and commits in a copy: a name of its own, no signing, no hooks (as in branches.py).
CFG = ["-c", "user.name=idea thinkerer", "-c", "user.email=idle-runner@localhost", "-c", "commit.gpgsign=false",
       "-c", "core.hooksPath=NUL", "-c", "core.safecrlf=false"]
STATE = "copy.json"                    # projects\<name>\copy.json: {"problem": why the copy is stuck, "at"}
ROLLBACK_FILE = STATE_DIR / "self_rollback.json"   # previous commit before Update my folder on _claude (NEXT-PLAN 7)


class CopyError(RuntimeError):
    """The copy couldn't be made, refreshed or handed over; the message says why, in plain words."""


def _git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    p = subprocess.run(["git", *CFG, *args], cwd=cwd, capture_output=True, creationflags=NOWIN)
    if check and p.returncode != 0:
        raise CopyError(f"git {' '.join(args[:2])} failed: {p.stderr.decode('utf-8', 'replace').strip()[:300]}")
    return p


def _out(p: subprocess.CompletedProcess) -> str:
    return p.stdout.decode("utf-8", "replace").strip()


def _same(a: str | Path, b: str | Path) -> bool:
    return os.path.normcase(os.path.normpath(str(a))) == os.path.normcase(os.path.normpath(str(b)))


# ---------- where things are ----------

def is_app(project: dict) -> bool:
    """Whether this project is the idea thinkerer itself (_claude, NEXT-PLAN 7)."""
    return _same(project.get("folder") or project.get("path", ""), ROOT)


def where(name: str, project: dict, root: Path | None = None) -> Path:
    """The folder the app works in for this project: its copy under copies\\<name>\\ (NEXT-PLAN 7:
    _claude uses a copy too, so changes only reach the running engine on Update my folder)."""
    return (root or COPIES) / name


def view(name: str, project: dict, root: Path | None = None) -> dict:
    """The project as the runner works on it: "path" is the app's copy, "folder" your folder."""
    if "folder" in project:
        return project
    return {**project, "folder": project.get("path", ""), "path": str(where(name, project, root))}


def views(projects: dict, root: Path | None = None) -> dict:
    return {n: view(n, p, root) for n, p in projects.items()}


def folder_of(project: dict) -> Path:
    """Your folder: where the copy is refreshed from and where finished work goes."""
    return Path(project.get("folder") or project.get("path", ""))


def data_patterns(project: dict) -> list[str]:
    """A strict project's data rules, as patterns in the folder ([] for any other project)."""
    import lab                                                    # lab imports this module's neighbours
    if project.get("privacy") != "strict":
        return []
    return rules.data_patterns(lab.project_deny_rules({**project, "path": str(folder_of(project)), "folder": ""}),
                               str(folder_of(project)))


def remove_tree(path: Path) -> None:
    """Remove a folder, even the read-only files git keeps in .git\\objects."""
    def writable(func, p, _exc) -> None:
        os.chmod(p, stat.S_IWRITE)
        func(p)

    if path.exists():
        shutil.rmtree(path, onexc=writable)


# ---------- making and refreshing the copy ----------

def make(name: str, project: dict, root: Path | None = None) -> str:
    """Clone your folder into the copy, once. A strict project's data files are left out, and checked
    for after: a copy that holds any is removed again (CopyError). Returns a note ("" if there was
    nothing to do)."""
    dest, folder = where(name, project, root), folder_of(project)
    if (dest / ".git").is_dir():
        return ""
    if not (folder / ".git").exists():
        return ""                                    # not a git repository: the page says so
    remove_tree(dest)                                # what a failed attempt left
    dest.parent.mkdir(parents=True, exist_ok=True)
    patterns = data_patterns(project)
    try:
        _git(dest.parent, "clone", "-q", "--no-hardlinks", "--no-checkout", str(folder), dest.name)
        if patterns:
            _git(dest, "sparse-checkout", "set", "--no-cone", "/*", *(f"!{p}" for p in patterns))
        _git(dest, "checkout", "-q")
        held = [f for f in tracked(dest) if rules.is_data(f, patterns) and (dest / f).exists()] if patterns else []
        if held:
            raise CopyError(f"the copy would hold files {name}'s rules mark as data ({', '.join(held[:5])}), "
                            "so it wasn't made")
    except Exception:
        remove_tree(dest)
        raise
    return f"made the app's copy of {folder}"


def tracked(repo: Path) -> list[str]:
    return [f for f in _out(_git(repo, "ls-files", "-z")).split("\0") if f]


def refresh(name: str, project: dict, root: Path | None = None) -> str:
    """Bring the copy up to what you've committed in your folder: a fast-forward, or a merge while the
    copy holds work that waits for your folder. Returns a note ("" if nothing was new). CopyError
    when the two can't be merged; the copy is left as it was."""
    dest, folder = where(name, project, root), folder_of(project)
    if not (dest / ".git").is_dir() or not (folder / ".git").exists():
        return ""
    url = _out(_git(dest, "remote", "get-url", "origin", check=False))
    if not _same(url, folder):                       # the project's folder moved (a hand-over)
        _git(dest, "remote", "set-url", "origin", str(folder))
    _git(dest, "fetch", "-q", "--no-tags", "origin", "HEAD")
    theirs, ours = _out(_git(dest, "rev-parse", "FETCH_HEAD")), _out(_git(dest, "rev-parse", "HEAD"))
    if theirs == ours or contains(dest, theirs, ours):
        return ""
    n = _out(_git(dest, "rev-list", "--count", f"{ours}..{theirs}"))
    if contains(dest, ours, theirs):
        _git(dest, "merge", "-q", "--ff-only", theirs)
        return f"took {n} new commit(s) from your folder"
    p = _git(dest, "merge", "-q", "--no-edit", "-m", "Your folder's new commits, with the app's work that waits for it",
             theirs, check=False)
    if p.returncode != 0:
        _git(dest, "merge", "--abort", check=False)
        raise CopyError("your folder's new commits and the app's work that waits for your folder change the same "
                        "lines, so the copy couldn't take them. Put the app's work in your folder first, or ask "
                        "Claude in a chat to merge them")
    return f"took {n} new commit(s) from your folder, next to the app's work that waits for it"


def contains(repo: Path, commit: str, head: str = "HEAD") -> bool:
    """Whether `head` already holds `commit` (False if the commit isn't known there)."""
    return _git(repo, "merge-base", "--is-ancestor", commit, head, check=False).returncode == 0


def ensure_all(projects: dict, data: Path, root: Path | None = None) -> list[str]:
    """Every pass: make the copies that are missing (each starting from the audits in your folder, if
    it has any) and refresh the others (free: git only). A copy that is stuck says why in
    projects\\<name>\\copy.json, for its page. Returns notes."""
    notes = []
    for name, p in projects.items():
        problem = ""
        try:
            made = make(name, p, root)
            if made:                                 # a new copy starts from the audits in your folder
                taken = take_over_audits(name, p, root)
                notes.append(f"{name}: {made}" + (f", with your folder's {len(taken)} audits" if taken else ""))
            note = refresh(name, p, root)
            if note:
                notes.append(f"{name}: {note}")
        except (CopyError, OSError) as e:
            problem = str(e)
            notes.append(f"{name}: {problem}")
        state_file = data / name / STATE
        if problem or state_file.exists():
            if problem:
                write_json(state_file, {"problem": problem})
            else:
                state_file.unlink()
    return notes


def problem(data: Path, name: str) -> str:
    return str(read_json(data / name / STATE, {}).get("problem") or "")


# ---------- handing finished work over ----------

def pending(name: str, project: dict, root: Path | None = None) -> int:
    """How many of the copy's commits your folder doesn't have yet (0 if it has them all)."""
    dest, folder = where(name, project, root), folder_of(project)
    if not (dest / ".git").is_dir():
        return 0
    head = _out(_git(dest, "rev-parse", "HEAD"))
    if (folder / ".git").exists() and contains(folder, head):
        return 0
    known = _out(_git(dest, "rev-parse", "--verify", "--quiet", "FETCH_HEAD", check=False))
    if known and contains(dest, known):
        return int(_out(_git(dest, "rev-list", "--count", f"{known}..HEAD")) or 0)
    return int(_out(_git(dest, "rev-list", "--count", "HEAD", "--not", "--remotes")) or 0)


def suggested_folder(name: str, project: dict) -> Path:
    """Where Put it in a new folder suggests: next to your folder, <its name>-2 (or -3, ...)."""
    folder = folder_of(project)
    base = folder.parent / f"{folder.name}-2"
    n = 3
    while base.exists():
        base, n = folder.parent / f"{folder.name}-{n}", n + 1
    return base


def deliver_new(name: str, project: dict, dest: Path, projects_file: Path, root: Path | None = None) -> str:
    """Put it in a new folder: the copy, with its history and its audits, cloned to `dest` (a folder
    that doesn't exist yet, or is empty), which then becomes the project's folder. Your original is
    left as it is. Returns a note; CopyError when it can't."""
    copy, folder = where(name, project, root), folder_of(project)
    if is_app(project) or not (copy / ".git").is_dir():
        raise CopyError("the app has no copy of this project yet")
    if project.get("from_app"):
        raise CopyError("this project's folder already came from the app: update it instead")
    dest = Path(dest)
    if not dest.is_absolute():
        raise CopyError("give the whole path of the new folder, like C:\\Projects\\my-app-2")
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        raise CopyError(f"{dest} already exists and isn't empty: choose another folder")
    if _same(dest, folder) or str(dest).lower().startswith(str(ROOT).lower()):
        raise CopyError("choose a folder outside the app, other than your original")
    if not dest.parent.is_dir():
        raise CopyError(f"{dest.parent} doesn't exist")
    try:                     # path first: from_app never stands next to your original's path
        _git(dest.parent, "clone", "-q", "--no-hardlinks", str(copy), dest.name)
        _git(dest, "remote", "remove", "origin")         # your folder doesn't point into the app
        copy_audits(copy, dest)
        if (dest / audits.AUDITS).is_dir():
            audits.run_script(dest, "install-hooks")      # they flag stale audits for your own chats there
        rules.set_project_value(projects_file, name, "path", str(dest))
        rules.set_project_value(projects_file, name, "from_app", True)
        rules.set_project_value(projects_file, name, "original", str(folder))
    except (CopyError, OSError, rules.RuleError) as e:
        if (dest / ".git").is_dir() and not _same(_registered_path(projects_file, name), dest):
            remove_tree(dest)                             # half done: nothing of it is kept
        raise CopyError(f"it couldn't be put in {dest}: {e}") from None
    _git(copy, "remote", "set-url", "origin", str(dest))
    return str(dest)


def _registered_path(projects_file: Path, name: str) -> str:
    try:
        return str(rules.read_project(projects_file, name).get("path", ""))
    except (OSError, AttributeError, ValueError):
        return ""


def deliver_update(name: str, project: dict, root: Path | None = None,
                   rollback_file: Path = ROLLBACK_FILE) -> str:
    """Update my folder, for a folder that came from the app (or the app itself, NEXT-PLAN 7): a
    fast-forward to the copy's commit, then the copy's audits. For the app itself, records the
    previous commit in rollback_file so you can return to it. Returns a note; CopyError when it can't."""
    copy, folder = where(name, project, root), folder_of(project)
    if not (copy / ".git").is_dir():
        raise CopyError("the app has no copy of this project yet")
    self_app = is_app(project)
    if not self_app and (not project.get("from_app") or _same(folder, project.get("original") or "?")):
        raise CopyError("your original folder is never changed: put the work in a new folder instead")
    if not (folder / ".git").exists():
        raise CopyError(f"{folder} isn't a git repository any more")
    if _out(_git(folder, "status", "--porcelain", "--untracked-files=no")):
        raise CopyError(f"{folder} has changes you haven't committed: commit them first, then press again")
    refresh(name, project, root)                          # your newest commits first, so it's a fast-forward
    head = _out(_git(copy, "rev-parse", "HEAD"))
    if contains(folder, head):
        return "your folder had all of it already"
    prev = _out(_git(folder, "rev-parse", "HEAD"))
    _git(folder, "fetch", "-q", "--no-tags", str(copy), "HEAD")
    p = _git(folder, "merge", "-q", "--ff-only", "FETCH_HEAD", check=False)
    if p.returncode != 0:
        raise CopyError("your folder has moved on since the app last looked; press again in a minute")
    copy_audits(copy, folder)
    if self_app:
        write_json(rollback_file, {"commit": prev, "to": head, "at": time.time(), "project": name})
    return str(folder)


def rollback_info(rollback_file: Path = ROLLBACK_FILE) -> dict | None:
    """The saved commit before the last self-update of _claude, or None."""
    data = read_json(rollback_file, None)
    if isinstance(data, dict) and isinstance(data.get("commit"), str) and len(data["commit"]) >= 7:
        return data
    return None


def rollback_app(folder: Path = ROOT, rollback_file: Path = ROLLBACK_FILE) -> str:
    """Return the app's own folder to the commit saved before the last self-update (NEXT-PLAN 7)."""
    info = rollback_info(rollback_file)
    if not info:
        raise CopyError("no previous version is saved to return to")
    if not (folder / ".git").exists():
        raise CopyError(f"{folder} isn't a git repository")
    if _out(_git(folder, "status", "--porcelain", "--untracked-files=no")):
        raise CopyError(f"{folder} has uncommitted changes: commit or revert them first")
    commit = info["commit"]
    head = _out(_git(folder, "rev-parse", "HEAD"))
    if info.get("to") and head != info["to"]:            # review 2026-12-16: a reset would drop those commits
        raise CopyError(f"{folder} has moved on since the update (it is at {head[:10]}, the update was "
                        f"{str(info['to'])[:10]}), so returning would throw that work away; revert by hand")
    if _git(folder, "rev-parse", "--verify", f"{commit}^{{commit}}", check=False).returncode != 0:
        raise CopyError(f"saved commit {commit[:10]} is no longer in git")
    _git(folder, "reset", "-q", "--hard", commit)
    rollback_file.unlink(missing_ok=True)
    return commit[:10]


def copy_audits(src: Path, dest: Path) -> None:
    """The audits of `src` into `dest`'s .claude_audits\\ (their pins name commits both have)."""
    if not (src / audits.AUDITS).is_dir():
        return
    shutil.copytree(src / audits.AUDITS, dest / audits.AUDITS, dirs_exist_ok=True)


# ---------- audits already in your folder ----------


def take_over_audits(name: str, project: dict, root: Path | None = None) -> list[str]:
    """Give the copy the audits in your folder, if it has none yet. Returns the scopes copied."""
    copy, folder = where(name, project, root), folder_of(project)
    if not (copy / ".git").is_dir() or not (folder / audits.AUDITS).is_dir():
        return []
    if audits.read_units(copy):
        return []
    copy_audits(folder, copy)
    return [u.scope for u in audits.read_units(copy)]
