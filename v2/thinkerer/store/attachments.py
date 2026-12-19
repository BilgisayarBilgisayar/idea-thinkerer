"""Files the user attaches to an idea, a proposal, an app or approved work, each with a comment saying
what it is and what to take from it (the user's request of 2026-12-07). Model: v1's `attachments.py`
(SPEC 3.2, 4.2, 13).

Where they live (SPEC 3.2):
  ideas\\attachments\\<idea key or proposal stem>\\     an idea, then its proposal
  projects\\<app>\\attachments\\                       an app (the app's own page)
  projects\\<app>\\work\\<work>\\attachments\\           approved work, copied from the idea's at approval

Each folder has index.json (the list the page keeps) and NOTES.md, written from it, which runs read
first. Runs never change an attachment. Every write goes through `store.files`; each operation that
writes holds the folder's lock (`ctx.lock("attachments-<hash>")`).
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import files
from .apps import read_projects
from .ideas import idea_key  # noqa: F401  (re-exported: the folder name of an idea)

if TYPE_CHECKING:
    from ..context import Context

ATTACH, INDEX, NOTES = "attachments", "index.json", "NOTES.md"
MAX_UPLOAD = 30 * 1024 * 1024        # one upload, all its files together
MAX_FILE = 20 * 1024 * 1024          # one uploaded file
FOLDER_MAX_FILES = 3000              # a copied folder, after skipping
FOLDER_MAX_BYTES = 50 * 1024 * 1024
FOLDER_FILE_LIMIT = 2 * 1024 * 1024  # files bigger than this are skipped when copying a folder
IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", "env", ".tox",
             ".mypy_cache", ".pytest_cache", ".ruff_cache", "bin", "obj", "build", "dist", "out", "target",
             ".vs", ".idea", ".vscode", "packages", ".gradle", ".next", "coverage", ".claude"}
SKIP_SUFFIXES = {".exe", ".dll", ".pdb", ".so", ".dylib", ".o", ".obj", ".lib", ".a", ".class", ".jar",
                 ".pyc", ".pyo", ".zip", ".7z", ".rar", ".tar", ".gz", ".iso", ".msi", ".bin", ".db",
                 ".sqlite", ".sqlite3", ".mdf", ".ldf", ".nupkg", ".whl"}
# Names that usually hold secrets: never copied, since runs send what they read to Claude.
SECRET_RE = re.compile(r"^\.env(\..*)?$|\.(pem|key|pfx|p12|kdbx|keystore|jks)$|^id_(rsa|dsa|ecdsa|ed25519)|"
                       r"credential|secret|^\.(npmrc|pypirc|netrc)$|^\.git-credentials$", re.IGNORECASE)
DEVICES = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(10)), *(f"LPT{i}" for i in range(10))}

Entry = dict[str, Any]


class AttachError(Exception):
    """Refused, with the web page's error code (webui.ERRORS) as the message."""


# ---- where ---------------------------------------------------------------------------------------

def _segment(name: str, what: str) -> str:
    if not isinstance(name, str) or not name.strip() or re.search(r"[\\/]", name):
        raise files.UnsafePath(f"{what} must be one plain name: {name!r}")
    return name


def folder(ctx: "Context", *, idea: str | None = None, app: str | None = None,
           work: str | None = None) -> Path:
    """The attachments folder of an idea (its key, or its proposal's stem), of an app, or of an app's
    work item. Exactly one of `idea` and `app`; `work` only with `app`. A name that isn't a single safe
    path segment raises files.UnsafePath."""
    if (idea is None) == (app is None):
        raise ValueError("give exactly one of idea and app")
    if work is not None and app is None:
        raise ValueError("work needs an app")
    if idea is not None:
        return files.safe(files.safe(ctx.ideas, ATTACH), _segment(idea, "idea"))
    assert app is not None
    base = files.safe(ctx.projects_dir, _segment(app, "app"))
    if work is not None:
        base = files.safe(files.safe(base, "work"), _segment(work, "work"))
    return files.safe(base, ATTACH)


def lock_key(ctx: "Context", path: Path) -> str:
    """`attachments-<sha256 of the folder's data-relative path, 12 hex>` (case ignored on Windows)."""
    try:
        rel = path.resolve().relative_to(ctx.data.resolve()).as_posix()
    except ValueError:
        rel = path.resolve().as_posix()
    digest = hashlib.sha256(os.path.normcase(rel).encode("utf-8")).hexdigest()[:12]
    return f"attachments-{digest}"


def _locked(ctx: "Context", *paths: Path) -> contextlib.ExitStack:
    """The locks of these folders, taken in sorted key order (so opposite merges can't deadlock)."""
    stack = contextlib.ExitStack()
    try:
        for key in sorted({lock_key(ctx, p) for p in paths}):
            stack.enter_context(ctx.lock(key))
    except BaseException:
        stack.close()
        raise
    return stack


# ---- the list ------------------------------------------------------------------------------------

def load(folder: Path) -> list[Entry]:
    """The attachments in a folder: [{"name", "kind": "file"|"folder", "note", "added", "bytes",
    "files", "skipped"}], in the order they were added."""
    data = files.read_json(folder / INDEX, [])
    return [e for e in data if isinstance(e, dict) and e.get("name")] if isinstance(data, list) else []


def load_for_write(ctx: "Context", folder: Path) -> list[Entry]:
    """`load`, for a caller that is about to `save` (under the folder's lock): an index.json that is there but
    can't be read as a list is never overwritten. It is renamed to `index.json.broken-<epoch>` first, and the
    list starts empty."""
    path = folder / INDEX
    if path.exists():
        try:
            raw = path.read_bytes().decode("utf-8")
            value = json.loads(raw) if raw.strip() else []
        except (OSError, ValueError):
            value = None
        if not isinstance(value, list):
            target = files.set_aside(path, ctx.clock)
            ctx.log.warning("%s could not be read; kept as %s and started anew", path, target.name)
            return []
    return load(folder)


def save(folder: Path, entries: list[Entry]) -> None:
    """index.json, and NOTES.md written from it (or both removed, with the folder if it's empty).
    Not locked: called inside the caller's lock."""
    if not entries:
        for f in (INDEX, NOTES):
            (folder / f).unlink(missing_ok=True)
        if folder.exists() and not any(folder.iterdir()):
            folder.rmdir()
        return
    files.write_json(folder / INDEX, entries)
    files.write_text(folder / NOTES, notes_text(entries))


def notes_text(entries: list[Entry]) -> str:
    out = ["# Attachments", "",
           "Files the user attached, each with their comment on what it is and what to take from it. Open "
           "one when your task needs it (images and PDFs can be read too). Never change them.", ""]
    for e in entries:
        if e.get("kind") == "folder":
            what = f"a copied folder: {e.get('files', 0)} files"
            if e.get("source"):
                what += f", from `{e['source']}`"
        else:
            what = "an image" if Path(e["name"]).suffix.lower() in IMAGES else "a file"
        out += [f"## {e['name']}{'/' if e.get('kind') == 'folder' else ''}",
                f"({what}; added {e.get('added', '')})", "", (e.get("note") or "(no comment)").strip(), ""]
    return "\n".join(out)


def _taken(folder: Path, entries: list[Entry]) -> set[str]:
    return {e["name"] for e in entries} | ({p.name for p in folder.iterdir()} if folder.exists() else set())


# ---- names ---------------------------------------------------------------------------------------

def safe_name(filename: str, taken: set[str]) -> str:
    """A plain file name from an uploaded one (no folders, no odd characters, no Windows device name),
    not yet taken (without regard to case)."""
    base = re.split(r"[\\/]", filename or "")[-1].strip()
    base = re.sub(r"[^\w.\- ()]+", "_", base).strip(" .") or "file"
    base = base[:80].rstrip(" .") or "file"
    first, dot, rest = base.partition(".")
    if first.rstrip(" ").upper() in DEVICES:
        base = f"{first}_{dot}{rest}"
    stem, dot, ext = base.rpartition(".") if "." in base[1:] else (base, "", "")
    name, n = base, 2
    reserved = {INDEX.lower(), NOTES.lower()}
    lowered = {t.lower() for t in taken} | reserved
    while name.lower() in lowered:
        name, n = (f"{stem} ({n}){dot}{ext}" if dot else f"{base} ({n})"), n + 1
    return name


def clean_path(text: str) -> Path:
    """A path typed or pasted into the page: blanks and one pair of matching quotes dropped, `~`
    expanded; attach_path when it is empty or not absolute (T019)."""
    text = (text or "").strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1].strip()
    if not text:
        raise AttachError("attach_path")
    path = Path(text).expanduser()
    if not path.is_absolute():
        raise AttachError("attach_path")
    return path


# ---- adding --------------------------------------------------------------------------------------

def add_files(ctx: "Context", folder: Path, uploads: list[tuple[str, bytes]], note: str,
              today: str | None = None) -> list[str]:
    """Save uploaded files [(filename, data)] with the same comment. Returns their names."""
    uploads = [(f, d) for f, d in uploads if f]
    if not uploads:
        raise AttachError("attach_none")
    if any(len(d) > MAX_FILE for _, d in uploads) or sum(len(d) for _, d in uploads) > MAX_UPLOAD:
        raise AttachError("attach_big")
    with _locked(ctx, folder):
        entries = load_for_write(ctx, folder)
        taken = _taken(folder, entries)
        names = []
        for filename, data in uploads:
            name = safe_name(filename, taken)
            taken.add(name)
            files.write_bytes(files.safe(folder, name), data)
            entries.append({"name": name, "kind": "file", "note": note.strip(),
                            "added": today or time.strftime("%Y-%m-%d"), "bytes": len(data)})
            names.append(name)
        save(folder, entries)
    return names


def refused_sources(ctx: "Context") -> list[tuple[str, Path]]:
    """What can't be attached by path (X039; SPEC 4.2, 13): every registered project's folder, and the
    scheduler's own (tagged "_claude"): the code, the data root, and the repository holding the code
    when it is one."""
    out: list[tuple[str, Path]] = []
    for name, p in read_projects(ctx).items():
        if isinstance(p, dict) and isinstance(p.get("path"), str) and p["path"].strip():
            out.append((name, Path(p["path"])))
    out += [("_claude", ctx.code), ("_claude", ctx.data)]
    parent = ctx.code.parent
    if (parent / ".git").exists() or (parent / "runner" / "idle_runner.py").is_file():
        out.append(("_claude", parent))
    return out


def check_source(src: Path, refused: list[tuple[str, Path]]) -> Path:
    """The folder or file to copy, resolved, or AttachError: it must exist, not be a whole drive or
    your whole user folder, and not be inside a registered project or the scheduler's own folder
    (refused: [(name, path)]). A registered project is read where it is, with its own privacy rules,
    by choosing it for the idea."""
    try:
        src = src.expanduser().resolve(strict=True)
    except (OSError, RuntimeError):
        raise AttachError("attach_path") from None
    if src.parent == src or src == Path.home().resolve() or src == Path.home().resolve().parent:
        raise AttachError("attach_broad")
    for name, root in refused:
        root = root.resolve()
        if src == root or src.is_relative_to(root) or root.is_relative_to(src):
            raise AttachError("attach_scheduler" if name == "_claude" else "attach_project")
    return src


def skipped_reason(path: Path, size: int) -> str | None:
    if SECRET_RE.search(path.name):
        return "secrets"
    if path.suffix.lower() in SKIP_SUFFIXES:
        return "binaries"
    if size > FOLDER_FILE_LIMIT:
        return "large files"
    return None


def _is_link(path: str) -> bool:
    return os.path.islink(path) or os.path.isjunction(path)


def copy_source(ctx: "Context", folder: Path, src: Path, note: str, refused: list[tuple[str, Path]],
                today: str | None = None) -> str:
    """Copy a folder (or one file) from this PC, skipping version control, dependencies, build
    output, binaries, big files and files that look like secrets. Links and junctions are not followed.
    Returns the attachment's name."""
    src = check_source(src, refused)
    with _locked(ctx, folder):
        entries = load_for_write(ctx, folder)
        name = safe_name(src.name, _taken(folder, entries))
        stamp = today or time.strftime("%Y-%m-%d")
        if src.is_file():
            size = src.stat().st_size
            if skipped_reason(src, size) == "secrets":
                raise AttachError("attach_secret")
            if size > MAX_FILE:
                raise AttachError("attach_big")
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, files.safe(folder, name))
            entries.append({"name": name, "kind": "file", "note": note.strip(), "added": stamp,
                            "bytes": size, "source": str(src)})
            save(folder, entries)
            return name
        dest = files.safe(folder, name)
        chosen: list[tuple[Path, Path]] = []
        skipped: dict[str, int] = {}
        total = 0
        for dirpath, dirnames, filenames in os.walk(src):             # doesn't follow links
            dirnames[:] = sorted(d for d in dirnames
                                 if d.lower() not in SKIP_DIRS and not _is_link(os.path.join(dirpath, d)))
            for fn in sorted(filenames):
                path = Path(dirpath) / fn
                if path.is_symlink() or not path.is_file():
                    continue
                rel = path.relative_to(src)
                try:
                    files.safe(dest, rel.as_posix())
                except files.UnsafePath:
                    skipped["unsafe names"] = skipped.get("unsafe names", 0) + 1
                    continue
                size = path.stat().st_size
                why = skipped_reason(path, size)
                if why:
                    skipped[why] = skipped.get(why, 0) + 1
                    continue
                chosen.append((rel, path))
                total += size
                if len(chosen) > FOLDER_MAX_FILES or total > FOLDER_MAX_BYTES:
                    raise AttachError("attach_limits")
        if not chosen:
            raise AttachError("attach_empty")
        try:
            for rel, path in chosen:
                target = dest / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
        except BaseException:
            shutil.rmtree(dest, ignore_errors=True)         # nothing half-copied
            save(folder, entries)                           # drops the folder again if it is empty
            raise
        entries.append({"name": name, "kind": "folder", "note": note.strip(), "added": stamp,
                        "bytes": total, "files": len(chosen), "skipped": skipped, "source": str(src)})
        save(folder, entries)
        return name


# ---- changing ------------------------------------------------------------------------------------

def remove(ctx: "Context", folder: Path, name: str) -> bool:
    """Remove an attachment (file or folder); False for an unknown or unsafe name. The last one takes
    the attachments folder with it."""
    with _locked(ctx, folder):
        entries = load_for_write(ctx, folder)
        keep = [e for e in entries if e["name"] != name]
        if len(keep) == len(entries):
            return False
        try:
            target = files.safe(folder, name)
        except files.UnsafePath:
            return False
        if target.is_dir() and not target.is_symlink() and not target.is_junction():
            shutil.rmtree(target)
        else:
            target.unlink(missing_ok=True)
        save(folder, keep)
        return True


def set_note(ctx: "Context", folder: Path, name: str, note: str) -> bool:
    with _locked(ctx, folder):
        entries = load_for_write(ctx, folder)
        for e in entries:
            if e["name"] == name:
                e["note"] = note.strip()
                save(folder, entries)
                return True
        return False


def merge(ctx: "Context", src: Path, dest: Path, move: bool, only: list[str] | None = None) -> list[str]:
    """Bring src's attachments into dest (renaming any that clash, without regard to case), moving or
    copying them; only the ones named, if `only` is given. Returns the names they have in dest. The
    same folder twice does nothing. Both folders are locked, in sorted order."""
    if src.resolve() == dest.resolve():
        return []
    with _locked(ctx, src, dest):
        entries = [e for e in load_for_write(ctx, src) if only is None or e["name"] in only]
        if not entries:
            return []
        have = load_for_write(ctx, dest)
        taken = _taken(dest, have)
        lowered = {t.lower() for t in taken}
        dest.mkdir(parents=True, exist_ok=True)
        names: list[str] = []
        copied: list[tuple[Path, Path]] = []                 # (source, its copy in dest)
        try:
            for e in entries:
                try:
                    source = files.safe(src, e["name"])
                    if not source.exists() or _is_link(str(source)):    # a link is never followed out
                        continue
                    name = safe_name(e["name"], taken) if e["name"].lower() in lowered else e["name"]
                    target = files.safe(dest, name)
                except files.UnsafePath:
                    continue
                taken.add(name)
                lowered.add(name.lower())
                if source.is_dir():                            # links and junctions inside are left out
                    shutil.copytree(source, target, ignore=_without_links)
                else:
                    shutil.copy2(source, target)
                copied.append((source, target))
                have.append({**e, "name": name})
                names.append(name)
        except BaseException:
            for _source, target in copied:                     # nothing half-merged: the copies go, src is whole
                _remove(target)
            raise
        save(dest, have)                                       # dest first: a move never loses what it holds
        if move:
            for source, _target in copied:
                _remove(source)
            gone = {e["name"] for e in entries}
            save(src, [e for e in load_for_write(ctx, src) if e["name"] not in gone])
        return names


def _without_links(folder: str, names: list[str]) -> list[str]:
    """`shutil.copytree`'s ignore: the links and junctions in one folder."""
    return [n for n in names if _is_link(os.path.join(folder, n))]


def _remove(path: Path) -> None:
    if path.is_dir() and not _is_link(str(path)):
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)


def move_idea_folder(ctx: "Context", old: str, new: str) -> bool:
    """An idea's key changed (it was edited): move `ideas\\attachments\\<old>\\` to `<new>\\`, under both
    folders' locks. Only when the old one is there and the new one isn't; True if moved."""
    src, dst = folder(ctx, idea=old), folder(ctx, idea=new)
    with _locked(ctx, src, dst):
        if not src.exists() or dst.exists():
            return False
        dst.parent.mkdir(parents=True, exist_ok=True)
        files.rename(src, dst)
        return True


# ---- for a run's prompt ---------------------------------------------------------------------------

def prompt_note(folder: Path, shown_as: str, use: str = "") -> str:
    """For a run's prompt: where the user's attachments are and how to use them; "" if there are none.
    shown_as: the folder as the run sees it from its working folder, e.g. "attachments"."""
    entries = load(folder)
    if not entries:
        return ""
    names = ", ".join(f"`{e['name']}{'/' if e.get('kind') == 'folder' else ''}`" for e in entries[:12])
    more = f" and {len(entries) - 12} more" if len(entries) > 12 else ""
    return (f"\n**The user attached files** ({names}{more}). They are in `{shown_as}\\`, and "
            f"`{shown_as}\\{NOTES}` lists each with the user's comment on what it is and what to take from "
            "it: read that first, then open an attachment when your task needs it (images and PDFs can be "
            f"read too). Never change them.{(' ' + use) if use else ''}\n")
