"""Take in any existing folder as a project (NEXT-PLAN 8, 2026-12-15).

Give the app any folder (git repository or plain folder):
  - detects its language(s), entry files, and likely run/test commands without touching the folder
  - registers it in projects.toml
  - makes the app's copy under copies\\<name>\\ (cloning if it's git, or copying source files and
    initializing git inside the copy so the user's original folder is never modified)
  - writes projects\\<name>\\INTAKE.md with the detected stack and run/test hints so audit setup,
    the map run, and future changes immediately know how the code runs and tests itself.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
import tomllib
from pathlib import Path

import copies
import manual
import rules
from common import NOWIN, write_text

SKIP_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "env", "node_modules", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", "dist", "build", "target",
    "bin", "obj", ".gradle", ".idea", ".vscode", ".next", ".nuxt", "coverage",
}
STRICT_SKIP_EXTS = {
    ".mat", ".gcf", ".fig", ".csv", ".tsv", ".xlsx", ".xls", ".db", ".sqlite",
    ".sqlite3", ".parquet", ".h5", ".hdf5", ".env", ".pem", ".key",
}


class IntakeError(Exception):
    pass


def detect_stack(folder: Path) -> dict:
    """Inspect a folder's top-level manifest files to guess its languages, run commands and test
    commands. Never reads user data files."""
    folder = Path(folder)
    if not folder.is_dir():
        return {"languages": [], "run_hints": [], "test_hints": [], "entry_files": [], "is_git": False}

    top = {p.name.lower(): p for p in folder.iterdir()} if folder.is_dir() else {}
    langs, run_hints, test_hints, entries = [], [], [], []

    for name in ("readme.md", "claude.md", "pyproject.toml", "requirements.txt", "setup.py",
                 "package.json", "tsconfig.json", "go.mod", "cargo.toml", "makefile",
                 "cmakelists.txt", "build.gradle", "build.gradle.kts", "pom.xml"):
        if name in top:
            entries.append(top[name].name)

    # Python
    if any(k in top for k in ("pyproject.toml", "requirements.txt", "setup.py")) or any(folder.glob("*.py")):
        langs.append("Python")
        if (folder / "tests").is_dir() or (folder / "test").is_dir() or any(folder.glob("test_*.py")):
            test_hints.append("pytest  (or: python -m unittest discover)")
        else:
            test_hints.append("python -m unittest discover")
        for main_name in ("main.py", "app.py", "run.py", "cli.py", "server.py"):
            if main_name in top:
                run_hints.append(f"python {top[main_name].name}")
                break

    # Node / JS / TS
    if "package.json" in top:
        langs.append("TypeScript" if "tsconfig.json" in top else "JavaScript / Node")
        try:
            pkg = json.loads(top["package.json"].read_text(encoding="utf-8", errors="replace"))
            scripts = pkg.get("scripts") if isinstance(pkg, dict) else {}
            if isinstance(scripts, dict):
                for s in ("dev", "start", "serve"):
                    if s in scripts:
                        run_hints.append(f"npm run {s}")
                        break
                if "test" in scripts:
                    test_hints.append("npm test")
                if "build" in scripts:
                    run_hints.append("npm run build")
        except (OSError, ValueError):
            pass

    # .NET / C#
    if any(folder.glob("*.csproj")) or any(folder.glob("*.sln")):
        langs.append(".NET / C#")
        run_hints.append("dotnet run")
        test_hints.append("dotnet test")

    # Go
    if "go.mod" in top:
        langs.append("Go")
        run_hints.append("go run .")
        test_hints.append("go test ./...")

    # Rust
    if "cargo.toml" in top:
        langs.append("Rust")
        run_hints.append("cargo run")
        test_hints.append("cargo test")

    # Gradle / Maven (Java / Kotlin / Android)
    if "build.gradle" in top or "build.gradle.kts" in top:
        langs.append("Gradle (Java / Kotlin / Android)")
        test_hints.append("./gradlew test")
    elif "pom.xml" in top:
        langs.append("Maven (Java)")
        test_hints.append("mvn test")

    # MATLAB
    if any(folder.glob("*.m")):
        langs.append("MATLAB")
        test_hints.append("matlab -batch \"runtests\"")

    # C / C++
    if "cmakelists.txt" in top:
        langs.append("C / C++ (CMake)")
        run_hints.append("cmake -B build && cmake --build build")
        test_hints.append("ctest --test-dir build")
    elif "makefile" in top and not langs:
        langs.append("Make")
        run_hints.append("make")
        test_hints.append("make test")

    return {
        "languages": list(dict.fromkeys(langs)),
        "run_hints": list(dict.fromkeys(run_hints)),
        "test_hints": list(dict.fromkeys(test_hints)),
        "entry_files": list(dict.fromkeys(entries)),
        "is_git": (folder / ".git").exists(),
    }


def format_intake_md(name: str, folder: Path, info: dict) -> str:
    """Markdown summary written to projects\\<name>\\INTAKE.md."""
    langs = ", ".join(info["languages"]) or "unknown (check the files in the copy)"
    entries = ", ".join(f"`{e}`" for e in info["entry_files"]) or "none found at top level"
    runs = "\n".join(f"- `{c}`" for c in info["run_hints"]) or "- (not detected yet — check README or source files)"
    tests = "\n".join(f"- `{c}`" for c in info["test_hints"]) or "- (not detected yet — check README or source files)"
    git_note = ("cloned from its git repository" if info["is_git"]
                else "copied from a plain folder and initialized as git inside the app's copy (your original folder was not changed)")
    return (
        f"# How {name} runs and tests\n\n"
        f"Taken in on {time.strftime('%Y-%m-%d')} from `{folder}` ({git_note}).\n\n"
        f"- **Languages / tools:** {langs}\n"
        f"- **Key files:** {entries}\n\n"
        f"## Likely run commands\n{runs}\n\n"
        f"## Likely test commands\n{tests}\n"
    )


def _copy_plain_folder(src: Path, dest: Path, strict: bool) -> None:
    """Copy a non-git folder into copies\\<name>\\ and initialize git there (leaving src untouched)."""
    copies.remove_tree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for root, dirs, files in src.walk():
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".claude_")]
        rel = root.relative_to(src)
        target_dir = dest / rel
        target_dir.mkdir(parents=True, exist_ok=True)
        for fname in files:
            fpath = root / fname
            if strict and fpath.suffix.lower() in STRICT_SKIP_EXTS:
                continue
            try:
                shutil.copy2(fpath, target_dir / fname)
            except OSError:
                continue
    git = lambda *a: subprocess.run(["git", *copies.CFG, *a], cwd=str(dest), capture_output=True,  # noqa: E731
                                    creationflags=NOWIN, check=True)
    git("init", "-q")
    git("add", "-A")
    # Allow an empty commit if the folder had no copyable files yet
    git("commit", "-q", "--allow-empty", "-m", "Initial import into idea thinkerer copy")


def take_in_folder(folder: Path, name: str, projects_file: Path, copies_root: Path,
                   project_data: Path, privacy: str = "normal", description: str = "") -> dict:
    """Register any folder in projects.toml, make its copy (git or plain), write INTAKE.md, and
    queue its manual so it gets the full make-up (copy, icon, audits, map, manual)."""
    folder = Path(folder).expanduser()
    if not folder.is_absolute():
        raise IntakeError("Give the full folder path, like C:\\Projects\\my-app.")
    if not folder.is_dir():
        raise IntakeError(f"{folder} doesn't exist or isn't a folder.")
    if privacy not in rules.PRIVACY:
        privacy = "normal"
    clean_name = (name or folder.name).strip()
    if not clean_name or any(c in clean_name for c in '/\\:*?"<>|\n\r'):
        raise IntakeError("Project name can't be empty or contain path characters.")
    if "'" in str(folder) or "\n" in str(folder):
        raise IntakeError("The folder's path has a character projects.toml can't hold here.")

    existing = tomllib.loads(projects_file.read_text(encoding="utf-8")).get("projects", {}) \
        if projects_file.exists() else {}
    if clean_name in existing:
        raise IntakeError(f"A project named {clean_name} is already registered.")
    for ename, ep in existing.items():
        if copies._same(ep.get("path", ""), folder):
            raise IntakeError(f"This folder is already registered as {ename}.")

    info = detect_stack(folder)
    key = clean_name if re.fullmatch(r"[A-Za-z0-9_-]+", clean_name) else json.dumps(clean_name)
    text = projects_file.read_text(encoding="utf-8") if projects_file.exists() else ""
    extra = f"privacy = '{privacy}'\n" if privacy == "strict" else ""
    desc = description.strip().replace("\n", " ").replace("'", "")
    if desc:
        extra += f"description = '{desc}'\n"
    new = (text.rstrip("\n") + ("\n\n" if text.strip() else "")
           + f"# Taken in on {time.strftime('%Y-%m-%d')} from the Projects page.\n"
           + f"[projects.{key}]\npath = '{folder}'\n{extra}extra_deny = []\n")
    try:
        if tomllib.loads(new).get("projects", {}).get(clean_name, {}).get("path") != str(folder):
            raise ValueError("it didn't read back")
    except (tomllib.TOMLDecodeError, ValueError) as e:
        raise IntakeError(f"projects.toml couldn't take it ({e}). Nothing was changed.") from None

    write_text(projects_file, new)
    proj = {"path": str(folder), "privacy": privacy, "extra_deny": []}
    dest = copies.where(clean_name, proj, copies_root)
    try:
        if info["is_git"]:
            copies.make(clean_name, proj, copies_root)
            copies.take_over_audits(clean_name, proj, copies_root)
        else:
            _copy_plain_folder(folder, dest, strict=(privacy == "strict"))
    except (copies.CopyError, subprocess.SubprocessError, OSError) as e:
        raise IntakeError(f"Registered in projects.toml, but its copy couldn't be made: {e}") from None

    intake_md = project_data / clean_name / "INTAKE.md"
    write_text(intake_md, format_intake_md(clean_name, folder, info))
    manual.ask(project_data / clean_name)
    return {"name": clean_name, "copy": str(dest), "info": info, "intake": str(intake_md)}
