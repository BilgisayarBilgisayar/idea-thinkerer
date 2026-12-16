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
from common import NOWIN, ROOT, write_text

SKIP_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "env", "node_modules", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", "dist", "build", "target",
    "bin", "obj", ".gradle", ".idea", ".vscode", ".next", ".nuxt", "coverage",
}
STRICT_SKIP_EXTS = {
    ".mat", ".gcf", ".fig", ".csv", ".tsv", ".xlsx", ".xls", ".db", ".sqlite",
    ".sqlite3", ".parquet", ".h5", ".hdf5",
}
# Never copied from a plain folder, whatever its privacy (2026-12-16 review): keys and passwords.
SECRET_NAMES = {".env", "credentials.json", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", ".netrc", ".npmrc",
                ".pypirc"}
SECRET_EXTS = {".pem", ".key", ".pfx", ".p12"}
MAX_FILE = 50 * 1024 * 1024            # bigger files stay out of a plain folder's copy
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))}


def strict_deny() -> list[str]:
    """The data rules a strict project taken in gets in projects.toml's extra_deny: its runs may not
    read these files and its copy leaves them out (copies.make, _copy_plain_folder)."""
    return [f"Read(**/*{ext})" for ext in sorted(STRICT_SKIP_EXTS)]


def is_secret(name: str) -> bool:
    low = name.lower()
    return low in SECRET_NAMES or low.startswith(".env.") or Path(low).suffix in SECRET_EXTS


def default_name(folder: Path) -> str:
    """A project name from the folder's name: letters, digits, - and _ only."""
    return re.sub(r"[^A-Za-z0-9_-]+", "-", folder.name).strip("-_")[:64]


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


def _copy_plain_folder(src: Path, dest: Path, patterns: list[str]) -> None:
    """Copy a non-git folder into copies\\<name>\\ (which must not exist yet) and initialize git
    there, leaving src untouched. Left out: build folders, secrets, links, files over MAX_FILE, and
    anything the project's data rules (`patterns`, strict projects only) name."""
    dest.mkdir(parents=True)
    for root, dirs, files in src.walk():
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".claude_")
                   and not (root / d).is_symlink() and not (root / d).is_junction()]
        rel = root.relative_to(src)
        target_dir = dest / rel
        target_dir.mkdir(parents=True, exist_ok=True)
        for fname in files:
            fpath = root / fname
            if is_secret(fname) or fpath.is_symlink() or rules.is_data((rel / fname).as_posix(), patterns):
                continue
            try:
                if fpath.stat().st_size > MAX_FILE:
                    continue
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
                   project_data: Path, privacy: str = "normal", description: str = "",
                   app_root: Path = ROOT) -> dict:
    """Register any folder in projects.toml, make its copy (git or plain), write INTAKE.md, and
    queue its manual so it gets the full make-up (copy, icon, audits, map, manual)."""
    folder = Path(folder).expanduser()
    if not folder.is_absolute():
        raise IntakeError("Give the full folder path, like C:\\Projects\\my-app.")
    if not folder.is_dir():
        raise IntakeError(f"{folder} doesn't exist or isn't a folder.")
    if privacy not in rules.PRIVACY:
        privacy = "normal"
    # Names: letters, digits, - and _ only, so ".." or "." can never point a copy at the app's own
    # folder, and no name differs from another only in case (Windows' disks ignore case). 2026-12-16.
    clean_name = (name or "").strip() or default_name(folder)
    if not NAME_RE.fullmatch(clean_name) or clean_name.lower() in RESERVED:
        raise IntakeError("Give the project a name of letters, digits, - and _ (up to 64), like my-app.")
    if "'" in str(folder) or "\n" in str(folder):
        raise IntakeError("The folder's path has a character projects.toml can't hold here.")
    real = folder.resolve()
    for app in {Path(app_root).resolve(), Path(copies_root).resolve()}:
        if real == app or real.is_relative_to(app) or app.is_relative_to(real):
            raise IntakeError("That folder holds the idea thinkerer itself (or is inside it); pick a project folder.")

    existing = tomllib.loads(projects_file.read_text(encoding="utf-8")).get("projects", {}) \
        if projects_file.exists() else {}
    taken = {n.lower(): n for n in existing}
    if Path(copies_root).is_dir():
        taken.update({d.name.lower(): d.name for d in Path(copies_root).iterdir()})
    if clean_name.lower() in taken:
        raise IntakeError(f"The name {clean_name} is taken (by {taken[clean_name.lower()]}); pick another.")
    for ename, ep in existing.items():
        if copies._same(ep.get("path", ""), folder):
            raise IntakeError(f"This folder is already registered as {ename}.")

    info = detect_stack(folder)
    deny = strict_deny() if privacy == "strict" else []
    text = projects_file.read_text(encoding="utf-8") if projects_file.exists() else ""
    extra = f"privacy = '{privacy}'\n" if privacy == "strict" else ""
    desc = description.strip().replace("\n", " ").replace("'", "")
    if desc:
        extra += f"description = '{desc}'\n"
    new = (text.rstrip("\n") + ("\n\n" if text.strip() else "")
           + f"# Taken in on {time.strftime('%Y-%m-%d')} from the Projects page.\n"
           + f"[projects.{clean_name}]\npath = '{folder}'\n{extra}extra_deny = {json.dumps(deny)}\n")
    try:
        if tomllib.loads(new).get("projects", {}).get(clean_name, {}).get("path") != str(folder):
            raise ValueError("it didn't read back")
    except (tomllib.TOMLDecodeError, ValueError) as e:
        raise IntakeError(f"projects.toml couldn't take it ({e}). Nothing was changed.") from None

    # The copy first, then projects.toml: a copy that fails leaves nothing registered, so you can try
    # again. The copy's folder is new (the name check above), so nothing is ever removed but it.
    proj = {"path": str(folder), "privacy": privacy, "extra_deny": deny}
    dest = copies.where(clean_name, proj, copies_root)
    if dest.resolve().parent != Path(copies_root).resolve():
        raise IntakeError("That name doesn't make a folder of its own under copies\\.")
    try:
        if info["is_git"]:
            copies.make(clean_name, proj, copies_root)
            if not (dest / ".git").is_dir():
                raise copies.CopyError("git couldn't make it (is the repository empty?)")
            copies.take_over_audits(clean_name, proj, copies_root)
        else:
            _copy_plain_folder(folder, dest, copies.data_patterns(proj))
    except (copies.CopyError, subprocess.SubprocessError, OSError) as e:
        copies.remove_tree(dest)
        raise IntakeError(f"Its copy couldn't be made, so nothing was registered: {e}") from None
    write_text(projects_file, new)

    intake_md = project_data / clean_name / "INTAKE.md"
    write_text(intake_md, format_intake_md(clean_name, folder, info))
    manual.ask(project_data / clean_name)
    return {"name": clean_name, "copy": str(dest), "info": info, "intake": str(intake_md)}
