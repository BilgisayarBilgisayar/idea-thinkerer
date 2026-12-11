"""Files the user attaches to an idea, a proposal or approved work, each with a comment saying what it
is and what to take from it (the user's request of 2026-12-07: give Claude their own code, or show
what a screen should look like).

Where they live, following the idea:
  ideas\\attachments\\idea-<hash>\\   an inbox idea not yet proposed (hash of its line)
  ideas\\attachments\\<proposal>\\    moved here when the idea's proposal is written
  lab\\<slug>\\attachments\\          copied here when approved work is set up; added to there after

Each folder has index.json (the list the web page keeps) and NOTES.md, written from it, which runs
read first: one section per attachment with the user's comment. Runs open an attachment only when
their task needs it, and may never change one.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import time
from pathlib import Path

from common import read_json, write_json, write_text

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


class AttachError(Exception):
    """Refused, with the web page's error code (webui.ERRORS) as the message."""


def idea_key(line: str) -> str:
    return "idea-" + hashlib.sha256(line.strip().encode("utf-8")).hexdigest()[:10]


def load(folder: Path) -> list[dict]:
    """The attachments in a folder: [{"name", "kind": "file"|"folder", "note", "added", "bytes",
    "files", "skipped"}], in the order they were added."""
    data = read_json(folder / INDEX, [])
    return [e for e in data if isinstance(e, dict) and e.get("name")] if isinstance(data, list) else []


def save(folder: Path, entries: list[dict]) -> None:
    """index.json, and NOTES.md written from it (or both removed, with the folder if it's empty)."""
    if not entries:
        for f in (INDEX, NOTES):
            (folder / f).unlink(missing_ok=True)
        if folder.exists() and not any(folder.iterdir()):
            folder.rmdir()
        return
    folder.mkdir(parents=True, exist_ok=True)
    write_json(folder / INDEX, entries)
    write_text(folder / NOTES, notes_text(entries))


def notes_text(entries: list[dict]) -> str:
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


def safe_name(filename: str, taken: set[str]) -> str:
    """A plain file name from an uploaded one (no folders, no odd characters), not yet taken."""
    base = re.split(r"[\\/]", filename or "")[-1].strip()
    base = re.sub(r"[^\w.\- ()]+", "_", base).strip(" .") or "file"
    base = base[:80]
    stem, dot, ext = base.rpartition(".") if "." in base[1:] else (base, "", "")
    name, n = base, 2
    reserved = {INDEX.lower(), NOTES.lower()}
    while name.lower() in {t.lower() for t in taken} | reserved:
        name, n = (f"{stem} ({n}){dot}{ext}" if dot else f"{base} ({n})"), n + 1
    return name


def add_files(folder: Path, files: list[tuple[str, bytes]], note: str, today: str | None = None) -> list[str]:
    """Save uploaded files [(filename, data)] with the same comment. Returns their names."""
    files = [(f, d) for f, d in files if f]
    if not files:
        raise AttachError("attach_none")
    if any(len(d) > MAX_FILE for _, d in files) or sum(len(d) for _, d in files) > MAX_UPLOAD:
        raise AttachError("attach_big")
    entries = load(folder)
    taken = {e["name"] for e in entries} | ({p.name for p in folder.iterdir()} if folder.exists() else set())
    folder.mkdir(parents=True, exist_ok=True)
    names = []
    for filename, data in files:
        name = safe_name(filename, taken)
        taken.add(name)
        (folder / name).write_bytes(data)
        entries.append({"name": name, "kind": "file", "note": note.strip(), "added": today or time.strftime("%Y-%m-%d"),
                        "bytes": len(data)})
        names.append(name)
    save(folder, entries)
    return names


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


def copy_source(folder: Path, src: Path, note: str, refused: list[tuple[str, Path]],
                today: str | None = None) -> str:
    """Copy a folder (or one file) from this PC, skipping version control, dependencies, build
    output, binaries, big files and files that look like secrets. Returns the attachment's name."""
    src = check_source(src, refused)
    entries = load(folder)
    taken = {e["name"] for e in entries} | ({p.name for p in folder.iterdir()} if folder.exists() else set())
    name = safe_name(src.name, taken)
    if src.is_file():
        size = src.stat().st_size
        if skipped_reason(src, size) == "secrets":
            raise AttachError("attach_secret")
        if size > MAX_FILE:
            raise AttachError("attach_big")
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, folder / name)
        entries.append({"name": name, "kind": "file", "note": note.strip(),
                        "added": today or time.strftime("%Y-%m-%d"), "bytes": size, "source": str(src)})
        save(folder, entries)
        return name
    chosen, skipped, total = [], {}, 0
    for dirpath, dirnames, filenames in os.walk(src):             # doesn't follow links
        dirnames[:] = sorted(d for d in dirnames if d.lower() not in SKIP_DIRS)
        for fn in sorted(filenames):
            path = Path(dirpath) / fn
            if path.is_symlink() or not path.is_file():
                continue
            size = path.stat().st_size
            why = skipped_reason(path, size)
            if why:
                skipped[why] = skipped.get(why, 0) + 1
                continue
            chosen.append((path.relative_to(src), path))
            total += size
            if len(chosen) > FOLDER_MAX_FILES or total > FOLDER_MAX_BYTES:
                raise AttachError("attach_limits")
    if not chosen:
        raise AttachError("attach_empty")
    dest = folder / name
    for rel, path in chosen:
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest / rel)
    entries.append({"name": name, "kind": "folder", "note": note.strip(), "added": today or time.strftime("%Y-%m-%d"),
                    "bytes": total, "files": len(chosen), "skipped": skipped, "source": str(src)})
    save(folder, entries)
    return name


def remove(folder: Path, name: str) -> bool:
    entries = load(folder)
    keep = [e for e in entries if e["name"] != name]
    if len(keep) == len(entries):
        return False
    target = folder / name
    if target.is_dir():
        shutil.rmtree(target)
    else:
        target.unlink(missing_ok=True)
    save(folder, keep)
    return True


def set_note(folder: Path, name: str, note: str) -> bool:
    entries = load(folder)
    for e in entries:
        if e["name"] == name:
            e["note"] = note.strip()
            save(folder, entries)
            return True
    return False


def merge(src: Path, dest: Path, move: bool, only: list[str] | None = None) -> list[str]:
    """Bring src's attachments into dest (renaming any that clash), moving or copying them; only the
    ones named, if `only` is given. Returns the names they have in dest."""
    entries = [e for e in load(src) if only is None or e["name"] in only]
    if not entries:
        return []
    have = load(dest)
    taken = {e["name"] for e in have} | ({p.name for p in dest.iterdir()} if dest.exists() else set())
    dest.mkdir(parents=True, exist_ok=True)
    names = []
    for e in entries:
        source = src / e["name"]
        if not source.exists():
            continue
        name = safe_name(e["name"], taken) if e["name"] in taken else e["name"]
        taken.add(name)
        if move:
            shutil.move(str(source), str(dest / name))
        elif source.is_dir():
            shutil.copytree(source, dest / name)
        else:
            shutil.copy2(source, dest / name)
        have.append({**e, "name": name})
        names.append(name)
    save(dest, have)
    if move and only is not None:
        save(src, [e for e in load(src) if e["name"] not in only])
    elif move:
        for f in (INDEX, NOTES):
            (src / f).unlink(missing_ok=True)
        if src.exists() and not any(src.iterdir()):
            src.rmdir()
    return names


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
