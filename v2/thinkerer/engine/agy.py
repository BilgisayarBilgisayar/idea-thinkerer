"""An agy run (Gemini in Antigravity) (G3 brief, steps 23 and 25; SPEC 4.3, 5.7, 6).

The first part (step 23) is the run's settings: agy gets the same limits a Claude run has (v1's checks\\FINDINGS.md 14): its
terminal sandbox pinned on, no browser, no connectors, no access outside the workspace, the run's deny rules and protected
files turned into agy's own rule words, and the temp folder (which agy's file tool otherwise reads without asking) denied.
agy holds a read rule only when it names a whole path and ignores one with a wildcard (real check R1, 2026-12-25). So what
the rules cover in the run's folders is looked up before the run and denied path by path (`whole_paths`), and the gate gets
the rules as regular expressions and refuses a covered path during the run (`gate_state`): neither alone is trusted.
The second part (step 25) is the run itself: the command line and the checks that refuse an unsafe one, the proof in agy's
own log that its sandbox started, the write gate's hook entry, the snapshots that find a change outside the write lists,
and `run`, which starts agy, reads its stream, watches it (`watch.tick`, Gemini's quota, the sandbox proof) and ends with
a `RunResult`. Model: v1's `gemini_run.py`, whose rules, flags and sentences are kept exactly.

A running process is watched with the real clock (its life is real time); files are written through `store.files`.
The program, the process starter, the hooks file and the quota reading are parameters, which the tests replace with a
fake `agy` (a small Python script) and temporary files. Nothing here installs anything on its own: `run` puts v2's own
hook entry in the hooks file it is given.
"""
from __future__ import annotations

import fnmatch
import json
import os
import posixpath
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, TextIO

from ..config import Config
from ..store import files, runs
from . import activity, claude, patterns, quota, usage, watch, wsl
from .phases import RunResult, RunSpec

if TYPE_CHECKING:
    from ..context import Context

HOOK_NAME = "idea-thinkerer-v2-gate"     # v1's is "idea-thinkerer-gate" (call 3): both can sit in one hooks file
HOOK_TIMEOUT = 10
HOOK_LOCK_STALE = 60             # seconds: a lock on the hooks file is taken over after this
QUOTA_CHECK_EVERY = 300          # seconds between quota readings during a run
MOST_DENIED = 500                # files and folders a run is kept from by their whole paths; with more it doesn't start
SKIP_DIRS = frozenset({".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".gradle"})
WORKSPACE = re.compile(r"workspaceDirs=\[([^\]]*(?:\][^\]\r\n]*)*)\]")      # up to the line's last `]`
_NEXT_FOLDER = re.compile(r"\s+(?=[A-Za-z]:[\\/]|[\\/])")        # what stands between two whole paths, never inside one
FORBIDDEN_FLAGS = ("--dangerously-skip-permissions", "--continue", "-c")
# What agy's --log-file must say (FINDINGS 14; checked during and after the run).
LOG_REQUIRED = (
    "Print mode: enabling terminal sandbox for this session",
    "Print mode: applying agent mode accept-edits",
    "toolPermission=proceed-in-sandbox",
)
LOG_FORBIDDEN = ("permissions=<nil>",)
UNREACHED = "error: the run never reached Gemini"
DISCONNECTED = "error: the connection to Gemini was lost"
NO_SANDBOX = "agy's sandbox, mode or rules didn't start (checked in its log)"
# Stops that are agy's own failure, not quota or the network: they count as a try, or a phase that always fails this
# way (a refused write in the final check, say) would run again every pass and never reach its report (review 2026-12-16).
WROTE_OUTSIDE = "error: agy changed files outside its list"
FAILED = ("error: agy refused an action", "error: agy returned an empty response", "error: agy ended with",
          "killed: " + NO_SANDBOX, WROTE_OUTSIDE)
QUOTA_WORDS = re.compile(r"quota|exhaust|429|rate.?limit", re.I)

# Dollars per million tokens: (input, output, cache read). An unknown model is priced as Neon, the council's.
PRICES = {
    "gemini-4-neon": (3.0, 15.0, 0.15),
    "claude-opus-5-5": (4.0, 20.0, 0.20),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10),
}
PRICES_CHECKED = "2026-12-07"

NO_WINDOW = claude.NO_WINDOW
_DRIVE = re.compile(r"^([A-Za-z]):(/.*)?$")
_MOUNT = re.compile(r"^/mnt/([A-Za-z])(/.*)?$")


def is_failure(stop: str) -> bool:
    """Whether a stop is agy's own failure, which counts as a try (S017): quota and network stops never do."""
    return stop.startswith(FAILED) and not QUOTA_WORDS.search(stop)


def find_agy(home: Path | None = None) -> str | None:
    """agy.exe: AGY_PATH (which must be a file), PATH, then WinGet's links and packages under the local app-data folder
    (`home`'s, or LOCALAPPDATA, or the home folder's). None when it isn't found."""
    given = os.environ.get("AGY_PATH")
    if given:
        return given if Path(given).is_file() else None
    found = shutil.which("agy")
    if found:
        return found
    if home is not None:
        local = home / "AppData" / "Local"
    else:
        env = os.environ.get("LOCALAPPDATA")
        local = Path(env) if env else Path.home() / "AppData" / "Local"
    try:
        link = local / "Microsoft" / "WinGet" / "Links" / "agy.exe"
        if link.is_file():
            return str(link)
        packages = local / "Microsoft" / "WinGet" / "Packages"
        for pkg in sorted(packages.glob("Google.AntigravityCLI*")) if packages.is_dir() else []:
            hits = sorted(pkg.rglob("agy.exe"))
            if hits:
                return str(hits[0])
    except OSError:
        return None
    return None


_VERSIONS: dict[tuple[Callable[..., Any], tuple[str, ...]], str] = {}       # (how it is started, program) -> its version


def version(*, exe: Sequence[str] | None = None, run: Callable[..., Any] = subprocess.run) -> str | None:
    """`agy --version`: its first line, at most 100 characters (no window, 20 seconds, no quota); None when agy is
    missing, fails or doesn't answer. An answer is kept for the process's life; after none it is asked again."""
    if exe is None:
        found = find_agy()
        if found is None:
            return None
        exe = [found]
    key = (run, tuple(exe))
    if key not in _VERSIONS:
        try:
            done = run([*exe, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=20, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
            lines = done.stdout.strip().splitlines() if done.returncode == 0 and isinstance(done.stdout, str) else []
        except (OSError, subprocess.SubprocessError):
            lines = []
        said = runs.label(lines[0].strip()[:runs.LABEL_MAX]) if lines else None
        if said is None:
            return None
        _VERSIONS[key] = said
    return _VERSIONS[key]


def _under(base: Path, rel: str) -> Path:
    """`rel` under `base`. The base is resolved; a path with a wildcard names no one place, so it isn't resolved further."""
    whole = base.resolve() / rel.lstrip("/")
    return whole if "*" in rel or "?" in rel else whole.resolve()


def _rule_paths(raw: str, cwd: Path, ubuntu: bool, home: Path | None, ubuntu_home: str | None) -> list[str]:
    """Turn a Claude Read(...) path into agy read_file(...) paths (absolute where possible). One path, but for a home rule
    in Ubuntu (Ubuntu's home and the Windows one, as Ubuntu sees it) and a name without a `/` in front (`secrets/**`,
    `keys.txt`), which Claude Code holds at any depth: the top, then anywhere. `home` is the user's Windows home unless given. A
    home rule in Ubuntu without a known `ubuntu_home` is a ValueError: a run never starts with a rule it can't keep."""
    path: Callable[[Path | str], str] = wsl.to_linux if ubuntu else str
    p = raw.strip().replace("\\", "/")
    while p.endswith("/**") or p.endswith("/*"):
        p = p[:-3] if p.endswith("/**") else p[:-2]
    if p == "~" or p.startswith("~/"):          # v1 made it "<run folder>/~/...", which protected nothing (G3 fix check)
        windows = path(_under(home if home is not None else Path.home(), p[1:]))
        if not ubuntu:
            return [windows]
        if not isinstance(ubuntu_home, str) or not ubuntu_home.startswith("/"):
            raise ValueError("a deny rule names the home folder, and Ubuntu's isn't known")
        return [ubuntu_home.rstrip("/") + p[1:], windows]
    m = re.match(r"^//([A-Za-z])(/.*)?$", p) or re.match(r"^([A-Za-z]):(/.*)$", p)
    if m:
        return [path(f"{m.group(1).upper()}:{(m.group(2) or '/').replace('/', chr(92))}")]
    if not p.startswith("/"):
        name = p.removeprefix("./").rstrip("/")
        if name.startswith("**"):
            return [p]                          # `**/*.env`: anywhere, so it has no starting point to spell out
        as_written = [p] if not p.startswith("./") and ("*" in p or "?" in p) else []
        anywhere = [] if "/" in name or name in ("", ".", "..") else [f"**/{name}", f"**/{name}/**"]
        return [*as_written, path(_under(cwd, name)), *anywhere]
    if p.startswith("//") and ubuntu:
        return ["/" + p.lstrip("/")]
    # One leading "/" is Claude Code's "from the project's top" (`Read(/raw_data/**)`), on either side: in Ubuntu it is
    # the run's folder's /mnt path, never Ubuntu's root (G3 check M2; v1 kept "/raw_data", which protected nothing).
    return [path(_under(cwd, p))]


def translate_deny(deny: list[str], cwd: Path, ubuntu: bool, *, home: Path | None = None,
                   ubuntu_home: str | None = None) -> list[str]:
    """Translate Claude permission deny rules (Read(...), Bash(...)) to agy's rules. Any other rule is dropped."""
    out: list[str] = []
    for rule in deny:
        m = re.fullmatch(r"\s*Read\((.+)\)\s*", rule)
        if m:
            out += [f"read_file({p})" for p in _rule_paths(m.group(1), cwd, ubuntu, home, ubuntu_home)]
            continue
        m = re.fullmatch(r"\s*Bash\((.+)\)\s*", rule)
        if m:
            cmd = m.group(1).strip()
            if cmd.endswith(":*"):
                cmd = cmd[:-2].strip()
            if cmd:
                out.append(f"command({cmd})")
    return list(dict.fromkeys(out))


# ---- what a run may never read, looked up before it starts ---------------------------------------------------------

@dataclass(frozen=True)
class RunFolder:
    """A folder of the run, as it is given and where it really is, and what the Read rules cover in it: the paths from the
    folder that `never` matches whole (`patterns.expression`)."""
    given: Path
    real: Path
    never: re.Pattern[str]

    def covers(self, name: str, is_folder: bool) -> bool:
        return self.never.fullmatch(name) is not None or (is_folder and self.never.fullmatch(name + "/") is not None)


def run_folders(spec: RunSpec, home: Path | None = None,
                ubuntu_home: str | None = None) -> tuple[list[RunFolder], list[str]]:
    """(the run's folders with what its Read rules cover in each, the paths of the rules that name a place on the disk).
    Every rule counts from each folder, as for a reply (`flows\\rules.py`). A rule that can't be kept is a ValueError."""
    for rule in spec.deny:
        if re.match(r"\s*read\s*(\(|$)", rule, re.IGNORECASE) and not patterns.understood(rule):
            raise ValueError(f"a deny rule can't be understood: {rule[:80]}")
    deny = list(spec.deny)
    if spec.ubuntu:                                     # `//mnt/c/x` is `//c/x` there, for a link on its way to be seen
        deny += [re.sub(r"^(\s*Read\()//mnt/([A-Za-z])(?=[/)])", r"\1//\2", rule) for rule in deny if "//mnt/" in rule]
    homes: list[str | Path | None] = [home]             # None: the user's, looked up only for a rule that names it
    if spec.ubuntu and ubuntu_home:
        homes.append(ubuntu_home)
    try:
        given = [Path(os.path.abspath(folder)) for folder in dict.fromkeys([spec.cwd, *spec.add_dirs])]
        places = [(folder, folder.resolve()) for folder in given]
        both = list(dict.fromkeys(form for place in places for form in place))
        disk = list(dict.fromkeys(path for where in homes for path in patterns.disk_paths(deny, where, both)))
    except (OSError, ValueError) as err:
        raise ValueError(f"the place a deny rule names can't be looked up ({type(err).__name__})") from err
    deny += [f"Read(//{path})" for path in disk]
    found = []
    for folder, real in places:
        roots = [str(folder), str(real), *([wsl.to_linux(folder), wsl.to_linux(real)] if spec.ubuntu else [])]
        covered = [p for root in dict.fromkeys(roots) for p in patterns.data_patterns(deny, root, home=homes[0])]
        found.append(RunFolder(folder, real, re.compile(patterns.expression(covered), re.IGNORECASE | re.DOTALL)))
    return found, disk


def _look_through(folder: RunFolder) -> tuple[list[str], list[str], set[str]]:
    """(what the rules cover in the folder, the other links in it, the folders in it that hold something else), as paths
    from the folder. What is covered whole isn't looked into, nor are `.git` and installed packages (`patterns.PACKAGES`), and
    no link is followed. A link that was made in Ubuntu is a file to Windows, which can't say where it leads: in Ubuntu the
    gate does. ValueError when a folder can't be listed: what isn't seen can't be denied."""
    if folder.covers("", False):
        return [""], [], set()
    covered: list[str] = []
    links: list[str] = []
    mixed: set[str] = set()
    stack = [""]
    while stack:
        here = stack.pop()
        try:
            with os.scandir(folder.real / here) as entries:
                for entry in entries:
                    name = f"{here}/{entry.name}" if here else entry.name
                    link = entry.is_symlink() or entry.is_junction()
                    is_folder = link or (entry.is_dir(follow_symlinks=False) and not files.is_link(entry))
                    if folder.covers(name, is_folder):
                        covered.append(name)
                    elif link:
                        links.append(name)
                    elif is_folder and entry.name.casefold() not in (".git", *patterns.PACKAGES):
                        stack.append(name)
                    else:
                        mixed.add(here)
        except OSError as err:
            # not there (yet), or deleted meanwhile; a path too long for Windows says "not found" too
            if isinstance(err, FileNotFoundError) and len(str(folder.real / here)) < 240:
                continue
            raise ValueError(f"{here or folder.given.name} can't be looked through for files it may never read "
                             f"({type(err).__name__})") from err
    return covered, links, mixed


def _leads_to(link: Path) -> Path | None:
    """Where a link leads in the end, or None when that isn't sure (one that goes round in a circle)."""
    try:
        target = link.resolve()
        return None if target.is_symlink() or target.is_junction() else target
    except (OSError, RuntimeError, ValueError):
        return None


def _parents(names: Iterable[str]) -> set[str]:
    """Every folder around the names, up to "" (the folder they count from)."""
    found: set[str] = set()
    for name in names:
        while name:
            name = name.rpartition("/")[0]
            if name in found:
                break
            found.add(name)
    return found


def _shut_links(folders: Sequence[RunFolder], covered: Sequence[Sequence[str]],
                links: Sequence[Sequence[str]]) -> list[list[str]]:
    """The links of each folder that are denied by their own path: one that leads out of the run's folders, to a place a rule
    covers or that holds one (a denied link too), or nowhere sure."""
    shut: list[list[str]] = [[] for _ in folders]
    waiting: list[tuple[int, str, list[tuple[int, str]]]] = []         # a link, and where it leads in the run's folders
    for i, names in enumerate(links):
        for name in names:
            target = _leads_to(folders[i].real / name)
            places = [] if target is None else [
                (j, "" if target == folder.real else target.relative_to(folder.real).as_posix())
                for j, folder in enumerate(folders) if target.is_relative_to(folder.real)]
            is_folder = target is not None and target.is_dir()
            if not places or any(folders[j].covers(there, is_folder) for j, there in places):
                shut[i].append(name)
            else:
                waiting.append((i, name, places))
    while True:
        around = [{f.casefold() for f in _parents([*covered[j], *shut[j]])} for j in range(len(folders))]
        left = [link for link in waiting if not any(there.casefold() in around[j] for j, there in link[2])]
        if len(left) == len(waiting):
            return shut
        kept = {(i, name) for i, name, _ in left}
        for i, name, _ in waiting:
            if (i, name) not in kept:
                shut[i].append(name)
        waiting = left


def _gathered(folder: RunFolder, names: Iterable[str], mixed: Iterable[str], writable: Sequence[str]) -> list[str]:
    """The names, with a folder in place of what is in it where everything in it is denied and the run may write nothing."""
    held = set(mixed)
    held |= _parents(held)
    starts = [re.split(r"[*?\[]", norm(pattern), maxsplit=1)[0] for pattern in writable]
    free: dict[str, bool] = {}

    def is_free(name: str) -> bool:
        if name not in free:
            forms = [norm(str(root / name)).rstrip("/") + "/" for root in (folder.given, folder.real)]
            free[name] = name not in held and not any(s.startswith(f) or f.startswith(s) for s in starts for f in forms)
        return free[name]

    out: dict[str, None] = {}
    for name in names:
        while name and is_free(name.rpartition("/")[0]):
            name = name.rpartition("/")[0]
        out[name] = None
    return list(out)


def whole_paths(spec: RunSpec, home: Path | None = None, ubuntu_home: str | None = None) -> list[str]:
    """A `read_file(...)` rule by its whole path for each file and folder that the Read rules cover in the run's folders, as
    they are now, and for the links in them that lead somewhere the run may not read. A ValueError when a folder can't be
    looked through, or there are more than `MOST_DENIED`: a run never starts with a rule it can't keep."""
    folders, _ = run_folders(spec, home, ubuntu_home)
    seen = [_look_through(folder) for folder in folders]
    shut = _shut_links(folders, [covered for covered, _, _ in seen], [links for _, links, _ in seen])
    denied = [sorted([*covered, *closed]) for (covered, _, _), closed in zip(seen, shut, strict=True)]
    if sum(map(len, denied)) > MOST_DENIED:
        for i, (_, links, mixed) in enumerate(seen):
            left = {name.rpartition("/")[0] for name in set(links) - set(shut[i])}
            denied[i] = _gathered(folders[i], denied[i], mixed | left, [*spec.writable, *spec.wrap_up_writable])
    count = sum(map(len, denied))
    if count > MOST_DENIED:
        raise ValueError(f"the files it may never read are {count:,} separate files and folders, and a Gemini run can be "
                         f"kept from {MOST_DENIED} at most (a rule for a whole folder counts as one)")
    path: Callable[[Path | str], str] = wsl.to_linux if spec.ubuntu else str
    return list(dict.fromkeys(f"read_file({path(root / name)})" for folder, names in zip(folders, denied, strict=True)
                              for name in names for root in (folder.given, folder.real)))


def protected_deny(protected: list[str], ubuntu: bool) -> list[str]:
    """Protected files as agy write_file(...) deny rules. A folder's wildcard stands for the folder; other wildcards
    are left to the gate."""
    out: list[str] = []
    for pat in protected:
        p = pat[:-2] if pat.endswith(("\\*", "/*")) else pat
        if "*" not in p and "?" not in p and p:
            target = wsl.to_linux(Path(p)) if ubuntu else str(Path(p).resolve())
            out.append(f"write_file({target})")
    return list(dict.fromkeys(out))


def temp_deny(ubuntu: bool, temp: Path | None = None) -> list[str]:
    """v1's FINDINGS 14: agy's file tool reads the temp folder without asking unless denied. `temp` is
    `tempfile.gettempdir()` unless given."""
    win_temp = Path(temp if temp is not None else tempfile.gettempdir()).resolve()
    if ubuntu:
        return ["read_file(/tmp)", f"read_file({wsl.to_linux(win_temp)})"]
    return [f"read_file({win_temp})"]


def run_settings(spec: RunSpec, *, home: Path | None = None, ubuntu_home: str | None = None) -> dict[str, Any]:
    """Per-run agy settings (`--settings`, never saved to the user's agy settings; R019). `home` (the user's, unless
    given) and `ubuntu_home` are what a deny rule's `~` stands for."""
    deny = temp_deny(spec.ubuntu) + translate_deny(spec.deny, spec.cwd, spec.ubuntu, home=home, ubuntu_home=ubuntu_home)
    deny += whole_paths(spec, home, ubuntu_home)
    deny += protected_deny(spec.protected, spec.ubuntu)
    # agy says `unsandboxed(*)` is invalid and ignores it (real check R1): what keeps a command in the sandbox is the gate,
    # which refuses one that asks to bypass it. execute_url: the browser subagent.
    deny += ["unsandboxed(*)", "mcp(*)", "execute_url(*)"]
    if not spec.shell:
        deny.append("command(*)")
    allow = [f"read_url({d})" for d in (spec.network or {}).get("allowedDomains") or [] if d]
    return {
        "enableTerminalSandbox": True,
        "toolPermission": "proceed-in-sandbox",
        "allowNonWorkspaceAccess": False,
        "permissions": {"allow": list(dict.fromkeys(allow)), "deny": list(dict.fromkeys(deny))},
    }


# ---- the command line (step 25) ----------------------------------------------------------------

def assert_safe_command(cmd: list[str], settings: Mapping[str, Any], ubuntu: bool = False) -> None:
    """Refuse to start agy without every FINDINGS 14 safety flag and setting (S012). A RuntimeError names what is wrong."""
    for arg in cmd[1:]:
        if arg in FORBIDDEN_FLAGS or arg.startswith("--dangerously") or arg.startswith("--mode="):
            raise RuntimeError(f"refusing to run agy with {arg}")
    at = cmd.index("--mode") if "--mode" in cmd else -1
    if at < 0 or at + 1 >= len(cmd) or cmd[at + 1] != "accept-edits":
        raise RuntimeError("agy must run with --mode accept-edits")
    if "--sandbox" not in cmd:
        raise RuntimeError("agy must run with --sandbox")
    if "--settings" not in cmd:
        raise RuntimeError("agy must run with --settings")
    if "--log-file" not in cmd:
        raise RuntimeError("agy must run with --log-file to prove the sandbox started")
    if settings.get("toolPermission") != "proceed-in-sandbox":
        raise RuntimeError("agy's --settings must pin toolPermission to proceed-in-sandbox")
    if settings.get("enableTerminalSandbox") is not True:
        raise RuntimeError("agy's --settings must enable the terminal sandbox")
    if settings.get("allowNonWorkspaceAccess") is not False:
        raise RuntimeError("agy's --settings must disable non-workspace access")
    permissions = settings.get("permissions")
    deny = permissions.get("deny") if isinstance(permissions, Mapping) else None
    deny = deny if isinstance(deny, list) else []
    for req in temp_deny(ubuntu):
        if req not in deny:
            raise RuntimeError(f"agy's --settings must deny the temp folder ({req})")


def command(exe: Sequence[str], spec: RunSpec, log: Path, cfg: Mapping[str, Any], settings: Mapping[str, Any],
            settings_path: Path, *, model: str, ubuntu: Mapping[str, Any] | None = None) -> list[str]:
    """The agy command line for a run (the prompt goes in on stdin as stream-json). `exe` is the program and any leading
    arguments; a run in Ubuntu starts agy there instead (`ubuntu` is Ubuntu's saved state), with its paths in Ubuntu's
    form. The line is checked by `assert_safe_command` before it is returned."""
    path = wsl.to_linux if spec.ubuntu else str
    lim = watch.limits(cfg)
    timeout_min = max(1, int(lim.max_run_minutes + lim.wrap_up_grace_minutes))
    args = [
        "--input-format", "stream-json", "--output-format", "stream-json",
        "--model", model, "--mode", "accept-edits", "--sandbox",
        "--settings", path(settings_path), "--log-file", path(log),
        "--print-timeout", f"{timeout_min}m", "--disable-slash-commands",
    ]
    for d in spec.add_dirs:
        args += ["--add-dir", path(d)]
    cmd: list[str]
    if spec.ubuntu:
        st = ubuntu or {}
        home = st.get("home")
        cmd = wsl.launch(st, spec.cwd, f"{home}/.local/bin/agy" if isinstance(home, str) and home.startswith("/")
                         else "agy", args)
    else:
        cmd = [*exe, *args]
    assert_safe_command(cmd, settings, ubuntu=spec.ubuntu)
    return cmd


# ---- what agy's log proves ---------------------------------------------------------------------

def check_agy_log(text: str) -> list[str]:
    """Problems found in agy's --log-file, or [] if the sandbox, mode and rules were proven active (R020)."""
    problems = [f"missing '{req}'" for req in LOG_REQUIRED if req not in text]
    problems += [f"found '{bad}'" for bad in LOG_FORBIDDEN if bad in text]
    return problems


def _same_dir(a: str, b: str) -> bool:
    """Whether `a`, as agy wrote it, is the folder `b`; a name that isn't a whole path never is."""
    return re.match(r"[A-Za-z]:|[\\/]", a) is not None and norm(a) == norm(b)


def workspace_problem(text: str, spec: RunSpec) -> str | None:
    """agy must take only the run's own folders as its workspace (FINDINGS 14 feared it may widen to a git root, which
    would open the whole app). None while the log doesn't say yet, or if it is right (R021).

    agy writes the folders with a space between them and no quotes, so a name with a space in it is told apart by where
    the next whole path starts. Each folder must be one of the run's, whole: `C:\\w other` isn't `C:\\w`. A name may hold a
    `]` too, so the list is right when it is up to any `]` of its line."""
    m = WORKSPACE.search(text)
    if not m:
        return None
    path = wsl.to_linux if spec.ubuntu else str
    expected = [path(spec.cwd)] + [path(d) for d in spec.add_dirs]
    listed = m.group(1)
    wrong: list[str] = []
    for end in (i for i, c in enumerate(listed + "]") if c == "]"):
        folders = _NEXT_FOLDER.split(listed[:end].strip())
        odd = next((d for d in folders if d and not any(_same_dir(d, e) for e in expected)), None)
        if odd is None:
            return None
        wrong.append(odd)
    return f"agy took {wrong[0]} as its workspace"


# ---- the write gate's hook ---------------------------------------------------------------------

def command_word(text: str) -> str:
    """One word of the hook's command: in double quotes when it holds a space. agy hands the command to cmd.exe (Ubuntu:
    its shell) as written, so an unquoted `C:\\Program Files\\...` would start nothing, and agy skips a hook that fails,
    which would leave the run without its gate (G3 check M3). A word without a space stays as it is."""
    return f'"{text}"' if any(c.isspace() for c in text) else text


def hook_entry(code: Path, python: str) -> dict[str, Any]:
    """v2's entry for agy's hooks file: the gate (`<code>/hooks/agy_gate.py`) before every tool call."""
    script = (code / "hooks" / "agy_gate.py").as_posix()
    return {"PreToolUse": [{"matcher": "*", "hooks": [
        {"type": "command", "command": f"{command_word(python)} {command_word(script)}", "timeout": HOOK_TIMEOUT}]}]}


def _hooks_data(hooks_file: Path, where: str) -> tuple[dict[str, Any], str | None]:
    """The hooks file as a dict ({} when it isn't there), or the problem: it can't be read, or isn't a JSON object."""
    text = files.read_text(hooks_file, None)
    if text is None:
        return {}, (f"{where} (it can't be read)" if hooks_file.exists() else None)
    try:
        data = json.loads(text.lstrip("\ufeff"))
    except (ValueError, RecursionError):
        return {}, f"{where} (it isn't valid JSON)"
    if not isinstance(data, dict):
        return {}, f"{where} (it isn't a JSON object)"
    return data, None


def ensure_gate_hook(code: Path, hooks_file: Path, python: str) -> str | None:
    """Put v2's gate hook (`HOOK_NAME`) in agy's hooks file, which agy reads only from fixed places. Only that entry is
    added or updated; every other key keeps its value (v1's own entry included). Written atomically, and not at all when
    the entry is already there (R023). None when the entry is in place; otherwise the problem in one sentence, and the
    run must not start. A file that can't be read as a JSON object is left exactly as it is. Two lanes installing at
    once take turns (a lock file beside the hooks file, there only while one writes)."""
    where = f"couldn't install the write gate in {hooks_file}"
    entry = hook_entry(code, python)
    data, problem = _hooks_data(hooks_file, where)
    if problem is not None:
        return problem
    if data.get(HOOK_NAME) == entry:
        return None
    try:
        with files.lock(hooks_file.with_name(hooks_file.name + ".lock"), stale_after=HOOK_LOCK_STALE):
            data, problem = _hooks_data(hooks_file, where)          # again: another lane may have written meanwhile
            if problem is not None:
                return problem
            if data.get(HOOK_NAME) != entry:
                data[HOOK_NAME] = entry
                files.write_json(hooks_file, data)
    except files.Locked:
        return f"{where} (another run is changing it)"
    except OSError as err:
        return f"{where} ({type(err).__name__})"
    return None


# ---- the gate's own path rules (copied from hooks\gate.py, which stays standalone: step 29) ----

def norm(path: str) -> str:
    """One form for C:\\a\\B and /mnt/c/a/B: c:/a/b (Windows drives ignore case)."""
    p = path.replace("\\", "/")
    if not (_DRIVE.match(p) or p.startswith("/")):            # relative: to the run's folder
        p = os.getcwd().replace("\\", "/").rstrip("/") + "/" + p
    m = _MOUNT.match(p)
    if m:
        p = f"{m.group(1)}:{m.group(2) or '/'}"
    if _DRIVE.match(p):
        return posixpath.normpath(p).lower()
    return posixpath.normpath(p)


def matches(path: str, patterns: list[str]) -> bool:
    p = norm(path)
    return any(fnmatch.fnmatchcase(p, norm(pat)) for pat in patterns)


# ---- the second check: what changed in the run's folders ---------------------------------------

def snapshot(dirs: list[Path]) -> dict[str, tuple[int, int]]:
    """{file: (size, mtime_ns)} under the run's folders, skipping tool folders (.git, venvs, caches) (S013)."""
    out: dict[str, tuple[int, int]] = {}
    for root in dirs:
        for here, subdirs, names in os.walk(root):
            subdirs[:] = [d for d in subdirs if d not in SKIP_DIRS]
            for name in names:
                p = os.path.join(here, name)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                out[p] = (st.st_size, st.st_mtime_ns)
    return out


def outside_changes(before: Mapping[str, tuple[int, int]], after: Mapping[str, tuple[int, int]],
                    spec: RunSpec) -> list[str]:
    """Files created, changed or deleted that the job's write lists don't allow, or that are protected (S013)."""
    allowed = list(spec.writable) + list(spec.wrap_up_writable)
    changed = [p for p in after if before.get(p) != after[p]] + [p for p in before if p not in after]
    return sorted(p for p in changed if not matches(p, allowed) or matches(p, spec.protected))


def child_env(base: Mapping[str, str], gate: Path) -> dict[str, str]:
    """agy's environment: `base` plus the runner mark and the run's gate file. Without them agy's hook, and Order 11's,
    would not guard the run (S016); the names stay v1's, so either version's hook guards either version's runs."""
    env = dict(base)
    env["IDLE_RUNNER"] = "1"
    env["IDLE_RUNNER_GATE"] = str(gate)
    return env


def gate_state(spec: RunSpec, *, home: Path | None = None, ubuntu_home: str | None = None) -> dict[str, Any]:
    """gate.json for agy_gate.py: the same fields as Claude's gate, plus the internet rule and what the run may never read:
    `paths`, an expression (`patterns.expression`) for each of its folders, and with "" as the folder one for the paths
    from the disk's top. The hook imports nothing of the engine. A rule that can't be kept is a ValueError."""
    path: Callable[[Path | str], str] = wsl.to_linux if spec.ubuntu else str
    folders, disk = run_folders(spec, home, ubuntu_home)
    state: dict[str, Any] = {
        "mode": "open", "writable": list(spec.writable), "wrap_up_writable": list(spec.wrap_up_writable),
        "protected": list(spec.protected), "wrap_up_message": spec.wrap_up_message,
        "network": bool((spec.network or {}).get("allowedDomains")),
        "never_read": [*({"folder": path(folder.given), "paths": folder.never.pattern} for folder in folders),
                       {"folder": "", "paths": patterns.expression([f"/{p}" for p in disk])}]}
    if spec.shell:
        state["shell"] = "sandboxed"
    return state


def preamble(spec: RunSpec) -> str:
    """Short Gemini-specific preamble kept separate from the shared prompts (NEXT-PLAN 6.5)."""
    writable = ", ".join(Path(p).name if not p.endswith(("*", "\\*", "/*")) else p for p in spec.writable)
    shell_line = ("You have a sandboxed terminal tool (`run_command`); use it where the instructions say Bash."
                  if spec.shell else "Terminal commands are disabled for this job; use only file tools.")
    return (
        "You are running headless as Gemini through `agy` in a sandboxed workspace.\n"
        "- Where the instructions name Claude tools (`Read`, `Write`, `Edit`, `Glob`, `Grep`, `Bash`), "
        "use your built-in file, search and terminal tools.\n"
        f"- {shell_line}\n"
        f"- Only write files allowed for this job ({writable or 'inside this folder'}); never modify protected files.\n"
        "- End your turn with a short, plain summary line of what you did (never leave the final reply empty).\n\n"
    )


# ---- reading agy ---------------------------------------------------------------------------------

def usage_text(*, exe: Sequence[str] | None = None, run: Callable[..., Any] = subprocess.run,
               timeout: float = 60) -> str | None:
    """The text of `agy usage --json` (no window; UTF-8, bad bytes replaced), or None when agy is missing, fails (a
    non-zero exit) or doesn't answer within `timeout` seconds. The pass gives it to `quota.fresh_quota`."""
    if exe is None:
        found = find_agy()
        if found is None:
            return None
        exe = [found]
    try:
        done = run([*exe, "usage", "--json"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                   timeout=timeout, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    out = done.stdout
    return out if done.returncode == 0 and isinstance(out, str) else None


def call_cost(used: Mapping[str, Any] | None, model: str) -> float:
    """One Gemini call's cost in dollars (an unknown model is priced as Neon, the council's).

    agy counts cache reads apart from input: in v1's checks\\t14 cache reads were larger than input in most runs, and
    total_tokens = input + output. So input is priced whole and cache reads are added at the cached price (FINDINGS 14).
    Thinking is billed as output, as Gemini's API bills it. A count that isn't a finite number of at least 0 is 0."""
    price = next((v for k, v in PRICES.items() if str(model).startswith(k)), PRICES["gemini-4-neon"])

    def n(key: str) -> int:
        got = claude.number((used or {}).get(key))
        return int(got) if got is not None and got > 0 else 0

    return (n("input_tokens") * price[0] + (n("output_tokens") + n("thinking_tokens")) * price[1]
            + n("cache_read_tokens") * price[2]) / 1e6


def agy_commands(log_path: Path | str) -> list[dict[str, Any]]:
    """The terminal commands a Gemini run ran, from its stream log: [{"cmd": ..., "ok": True|False|None}]."""
    try:
        lines = Path(log_path).read_bytes().decode("utf-8", "replace").splitlines()
    except OSError:
        return []
    by_step: dict[Any, dict[str, Any]] = {}
    order: list[dict[str, Any]] = []
    for line in lines:
        try:
            entry = json.loads(line)
        except (ValueError, RecursionError):
            continue
        msg = entry.get("msg") if isinstance(entry, dict) else None
        if not isinstance(msg, dict) or msg.get("event") != "step_update":
            continue
        su = msg.get("step_update")
        if not isinstance(su, dict) or su.get("tool_name") != "run_command":
            continue
        idx = su.get("step_index")
        info = su.get("tool_info")
        params = info.get("parameters") if isinstance(info, dict) else None
        cmd = str(params.get("CommandLine") or "") if isinstance(params, dict) else ""
        if isinstance(idx, bool) or not isinstance(idx, (int, str)):    # can't be a key (a list); a bool would be 1 or 0
            continue
        if idx not in by_step:
            by_step[idx] = {"cmd": cmd, "ok": None}
            order.append(by_step[idx])
        elif cmd and not by_step[idx]["cmd"]:
            by_step[idx]["cmd"] = cmd
        state = su.get("state")
        if state == "DONE":
            by_step[idx]["ok"] = True
        elif state in ("ERROR", "CANCELLED"):
            by_step[idx]["ok"] = False
    return order


def five_used(reading: dict[str, Any] | None, player: str = "gemini") -> float | None:
    """The player's 5-hour use (percent) in a quota reading, when that window has started and the number is good."""
    group = quota.group_of(reading, player)
    five = group.get("five_hour") if group is not None else None
    if not isinstance(five, dict) or not five.get("started"):
        return None
    used = claude.number(five.get("used"))
    return used if used is not None and 0 <= used <= usage.MAX_UTIL else None


def net_stop(stop: str, reached: bool, returncode: int | None, result: Mapping[str, Any], stderr: str) -> str:
    """The stop of a run that ended on its own with an error: UNREACHED if nothing came from Gemini, DISCONNECTED if the
    error was the connection, else "error: agy ended with ..." (an agy failure; quota words make it not one)."""
    status = str(result.get("status") or "").upper()
    failed = returncode not in (0, None) or bool(status and status != "SUCCESS")
    if stop != "finished" or not failed:
        return stop
    lines = stderr.strip().splitlines()
    detail = (str(result.get("error") or result.get("response") or "").strip()
              or (lines[-1] if lines else "")).replace("\n", " ")
    cut = watch.DETAIL_CUT
    if not reached:
        return f"{UNREACHED} (no internet, or agy couldn't start): {detail[:cut]}".rstrip(": ")
    if watch.NET_ERROR.search(detail) or watch.NET_ERROR.search(stderr[-watch.STDERR_TAIL:]):
        return f"{DISCONNECTED}: {detail[:cut]}".rstrip(": ")
    return f"error: agy ended with {status or f'exit {returncode}'}: {detail[:cut]}".rstrip(": ")


class AgyStream(claude.Stream):
    """What the reader threads see of agy's stream: its init, its steps (the thinking in a step, whether a step reached
    Gemini) and its result. The lines and the log are read as a Claude run's are (`claude.Stream`)."""

    def __init__(self, ctx: Context, spec: RunSpec, run_id: str, started: float, log: TextIO, w: watch.Watch,
                 lock: threading.Lock) -> None:
        super().__init__(ctx, spec, run_id, started, log, w, lock)
        self.init_seen = False
        self.model: str | None = None   # E67: the init event's, with the effort in its name
        self.thinking = 0               # tokens of the last agent response, 0 after a tool step

    def note(self, msg: dict[str, Any], t: float) -> None:
        event = msg.get("event")
        if event == "init":
            conversation = msg.get("conversation_id")
            with self.lock:
                self.init_seen = True
                self.session = str(conversation) if conversation else ""
                init = msg.get("init")
                named = runs.label(init.get("model")) if isinstance(init, dict) else None
                self.model = named or runs.label(msg.get("model")) or self.model
        elif event == "step_update":
            su = msg.get("step_update")
            if isinstance(su, dict) and su.get("step_type") in ("agent_response", "tool"):
                tokens = 0
                if su.get("step_type") == "agent_response":
                    used = su.get("usage")
                    got = claude.number(used.get("thinking_tokens")) if isinstance(used, dict) else None
                    tokens = int(got) if got is not None and got > 0 else 0
                with self.lock:
                    self.reached = True
                    self.thinking = tokens
        elif event == "result":
            result = msg.get("result")
            with self.lock:
                self.result = result if isinstance(result, dict) else {}
                self.reached = True


def _read_text(path: Path) -> str:
    return files.read_text(path, "") or ""


def _shown(path: str, cwd: Path) -> str:
    """A changed file as the stop names it: from the run's folder, or whole when there is no way there (an extra folder
    on another drive, where Windows' relpath raises ValueError; G3 check S9)."""
    try:
        return os.path.relpath(path, cwd)
    except ValueError:
        return path


def _save_reading(ctx: Context, reading: Mapping[str, Any]) -> None:
    """The reading taken after a run goes to `state\\gemini_usage.json`, so the next job sees what this run spent
    (only a reading with a good `at`, as `quota.fresh_quota` writes them). A newer reading already saved (another lane's,
    up to `quota.QUOTA_EVERY` seconds newer) is kept: this one was taken before it (G3 check S8). One from further ahead
    is from a clock that went back, and is replaced."""
    at = claude.number(reading.get("at"))
    if at is None or not 0 < at <= runs.LATEST:
        return
    path = ctx.state / "gemini_usage.json"
    try:
        with ctx.lock("gemini-usage", stale_after=quota.QUOTA_LOCK_STALE):
            saved = files.read_json(path, None)
            saved_at = claude.number(saved.get("at")) if isinstance(saved, dict) else None
            if saved_at is not None and at < saved_at <= at + quota.QUOTA_EVERY:
                return
            files.write_json(path, reading)
    except (files.Locked, OSError) as err:
        ctx.log.warning("a quota reading was not saved: %s", type(err).__name__)


def _reading(ctx: Context, read: Callable[[], dict[str, Any] | None] | None) -> dict[str, Any] | None:
    """One quota reading from the caller's reader; a reader that fails is no reading, never the run's end."""
    if read is None:
        return None
    try:
        got = read()
    except Exception as err:                        # the reader is the caller's: whatever it raises, the run goes on
        ctx.log.warning("a quota reading failed: %s", type(err).__name__)
        return None
    return got if isinstance(got, dict) else None


def _program(exe: Sequence[str] | None) -> list[str] | None:
    """The program and its leading arguments to start agy on Windows: `exe` when given (its first word must be a file or
    on PATH), else `find_agy()`; None when there is none."""
    if exe is None:
        found = find_agy()
        return None if found is None else [found]
    if not exe or not exe[0]:
        return None
    return list(exe) if Path(exe[0]).is_file() or shutil.which(exe[0]) else None


def _hook_problem(ctx: Context, spec: RunSpec, state: Mapping[str, Any] | None, hooks_file: Path | None) -> str | None:
    """Put the write gate in agy's hooks file before agy starts; None when it is in place, else why not. A run in Ubuntu
    uses Ubuntu's own file (reached through the distribution's share), python3 and the code's /mnt path."""
    if spec.ubuntu:
        target = hooks_file or wsl.home_path(state or {}, ".gemini", "config", "hooks.json")
        if target is None:
            return "Ubuntu's home isn't known, so the write gate can't be installed there"
        return ensure_gate_hook(Path(wsl.to_linux(ctx.code)), target, "python3")
    return ensure_gate_hook(ctx.code, hooks_file or Path.home() / ".gemini" / "config" / "hooks.json",
                            claude.hook_python())


# ---- the run -----------------------------------------------------------------------------------

def run(ctx: Context, spec: RunSpec, cfg: Mapping[str, Any], *, before: dict[str, Any] | None, model: str,
        exe: Sequence[str] | None = None, ubuntu: Mapping[str, Any] | None = None,
        hooks_file: Path | None = None, watch_user: bool = False, five_cap: float | None = None,
        test_wrap_after: float | None = None, test_kill_after: float | None = None,
        popen: Callable[..., subprocess.Popen[bytes]] = subprocess.Popen, poll: float = 2.0,
        read_quota: Callable[[], dict[str, Any] | None] | None = None,
        last_activity: Callable[[], float | None] | None = None, home: Path | None = None,
        still: Callable[[], str | None] | None = None) -> RunResult:
    """Run agy and watch it (v1's `gemini_run.run`): the same contract as `claude.run`. `before` is the quota reading the
    decision used; `five_cap` the player's 5-hour limit (percent), which is the settings' for `spec.meta["player"]`
    (Gemini unless said) when not given. With `read_quota` the quota is read every `QUOTA_CHECK_EVERY` seconds, and the run
    wraps up at the cap. Unlike a Claude run, a wrap-up ends the process at once (v1). `watch_user` (v1 ignored it: Gemini's
    quota isn't Claude's) makes the user's use of Claude Code a reason to wrap up, as for a Claude run; `last_activity`
    gives that use (default: `activity.last_activity`, as `claude.run`'s; G3 check S7). `home` is what `~` in a deny
    rule stands for on Windows (the user's, unless given). `still` and the stop file are `claude.run`'s.

    A run that can't start (no agy, Ubuntu not ready, a hooks file that can't be changed, no free run id, a process that
    won't start) ends with an "error:" stop and leaves nothing behind; those are not tries of the task. A start without
    the runner mark is a RuntimeError (S016), after the run's files are removed."""
    started = time.time()
    player = str(spec.meta.get("player") or "gemini")
    activity_of = last_activity if last_activity is not None else (lambda: activity.last_activity(ctx))
    if five_cap is None:
        five_cap = quota.player_limits(Config(cfg), ctx.settings, player, started)["five_hour_cap"]
    five_before = five_used(before, player)

    def refused(why: str, run_id: str) -> RunResult:
        return RunResult(run_id, why, started, time.time(), usage_before=five_before, ubuntu=spec.ubuntu, player=player)

    first_id = claude.make_run_id(started, spec.kind)
    state: Mapping[str, Any] | None = None
    exe_list: list[str] = []
    if spec.ubuntu:
        state = ubuntu if ubuntu is not None else wsl.status(ctx, ctx.clock())
        if state.get("ready") is not True:
            return refused(f"{UNREACHED}: Ubuntu isn't ready ({state.get('why')})", first_id)
    else:
        found = _program(exe)
        if found is None:
            return refused(f"{UNREACHED}: agy.exe not found", first_id)
        exe_list = found
    problem = _hook_problem(ctx, spec, state, hooks_file)
    if problem:
        return refused(f"{UNREACHED}: {problem}", first_id)
    ubuntu_home = (state or {}).get("home")
    try:
        settings = run_settings(spec, home=home, ubuntu_home=ubuntu_home)
        gate = gate_state(spec, home=home, ubuntu_home=ubuntu_home)
    except ValueError as err:                       # a deny rule that can't be kept: no run
        return refused(f"{UNREACHED}: {err}", first_id)

    try:
        claimed = claude.claim_run(ctx, spec.kind, started)
    except claude.Refused as err:
        return refused(err.stop, err.run_id)
    started, run_id, log_path, rf, log = claimed.started, claimed.run_id, claimed.log_path, claimed.files, claimed.log
    agy_log = log_path.with_suffix(".agy.log")

    def abandon() -> None:
        log.close()
        try:
            files.unlink(log_path)
        except OSError:
            pass
        claude.remove_run_files(rf)

    try:
        files.write_json(rf.settings, settings)
        files.write_json(rf.gate, gate)
        cmd = command(exe_list, spec, agy_log, cfg, settings, rf.settings, model=model, ubuntu=state)
        env = child_env(claude.child_env(), rf.gate)
        if env.get("IDLE_RUNNER") != "1" or not env.get("IDLE_RUNNER_GATE"):
            raise RuntimeError("agy must run with IDLE_RUNNER=1, or Order 11's hook would approve its prompts")
        env["NO_COLOR"] = "1"
        if spec.ubuntu:                 # Windows variables reach Ubuntu only when WSLENV names them
            env["WSLENV"] = ":".join(x for x in (env.get("WSLENV", ""), "IDLE_RUNNER", "IDLE_RUNNER_GATE/p") if x)
        files_before = snapshot([spec.cwd, *spec.add_dirs])
    except OSError as err:
        abandon()
        return refused(f"error: the run's files could not be written ({type(err).__name__})", run_id)
    except BaseException:
        abandon()
        raise
    try:
        proc = popen(cmd, cwd=spec.cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE, creationflags=NO_WINDOW)
    except OSError as err:
        abandon()
        return refused(f"error: agy could not be started ({err.strerror or type(err).__name__})", run_id)
    out, err_pipe = proc.stdout, proc.stderr
    if out is None or err_pipe is None:
        claude.kill_tree(proc.pid)
        abandon()
        return refused("error: agy could not be started (no pipes)", run_id)

    lim = watch.limits(cfg)
    w = watch.Watch(started=started)
    lock = threading.Lock()
    stream = AgyStream(ctx, spec, run_id, started, log, w, lock)
    prompt = json.dumps({"event": "user", "message": {"content": preamble(spec) + spec.prompt}},
                        ensure_ascii=False) + "\n"
    threads = [threading.Thread(target=stream.read_stdout, args=(out,), daemon=True),
               threading.Thread(target=stream.read_stderr, args=(err_pipe,), daemon=True)]
    sandbox_checked, last_quota = False, started

    def stop_now() -> None:
        claude.kill_tree(proc.pid)
        if state is not None:
            wsl.stop_runs(state, wsl.to_linux(rf.settings))

    try:
        runs.write_current(ctx, spec.lane, {
            "cost_key": spec.kind, **spec.meta, "run_id": run_id, "kind": spec.kind, "log": str(log_path),
            "started": started, "cwd": str(spec.cwd), "reads": [str(spec.cwd), *map(str, spec.add_dirs)],
            "model": model, "effort": spec.effort, "pid": proc.pid,
            "player": player, "max_thinking_tokens": lim.max_thinking_tokens, "lane": spec.lane})
        why = still() if still is not None else None
        why = claude.asked_to_stop(rf) if why is None else why
        if why is None:
            threads.append(threading.Thread(target=claude.feed, args=(proc, prompt), daemon=True))
        else:
            w.stop = watch.KILLED + why
            stop_now()
        for thread in threads:
            thread.start()
        while why is None:
            try:
                proc.wait(timeout=poll)
                break
            except subprocess.TimeoutExpired:
                pass
            now = time.time()
            with lock:
                thinking, got_init = stream.thinking, stream.init_seen
            kill: str | None = None
            if got_init and not sandbox_checked:       # agy's log proves the sandbox once it has read its settings
                log_text = _read_text(agy_log)
                if "CLI settings initialized" in log_text or "SetCycleMode called" in log_text:
                    sandbox_checked = True
                    ws = workspace_problem(log_text, spec)
                    if check_agy_log(log_text) or ws:
                        kill = NO_SANDBOX + (f" ({ws})" if ws else "")
            if kill is None and thinking >= lim.max_thinking_tokens:
                kill = f"{watch.RUNAWAY} thought about {thinking:,} tokens in one go"
            action: str | None = None
            if kill is not None:
                w.stop, action = watch.KILLED + kill, "kill"
            else:
                active = False
                if watch_user:
                    try:
                        active = (activity_of() or 0) > started
                    except OSError:
                        active = False
                asked = claude.asked_to_stop(rf)
                with lock:
                    action = watch.tick(lim, w, now, user_active=active, paused=(ctx.data / "PAUSE").exists(),
                                        test_wrap_after=test_wrap_after, test_kill_after=test_kill_after,
                                        stop_reason=asked)
                if (action is None and read_quota is not None and five_cap is not None
                        and now - last_quota >= QUOTA_CHECK_EVERY):
                    last_quota = now
                    used = five_used(_reading(ctx, read_quota), player)
                    if used is not None and used >= five_cap:
                        name = quota.PLAYER_NAMES.get(player, player)
                        w.stop = f"{watch.WRAP_UP}{name}'s 5-hour usage reached {used:g}% (limit {five_cap:g}%)"
                        action = "wrap"
            if action is not None:
                stop_now()
                break
        claude.stop_process(proc)
        for thread in threads:
            thread.join(timeout=10)
        runs.clear_current(ctx, spec.lane, run_id)
        with lock:
            w.stop = claude.stopped_late(rf, w.stop)
    finally:
        if threads[0].ident is None:
            log.close()                             # the reader never started: nobody else will
        if proc.poll() is None:                     # a crash of the runner: nothing of the run may go on
            claude.kill_tree(proc.pid)
            try:
                proc.kill()
            except OSError:
                pass
        for pipe in (proc.stdin, out, err_pipe):     # a pipe a thread still reads is left to it
            if pipe is not None and not any(th.is_alive() for th in threads):
                try:
                    pipe.close()
                except OSError:
                    pass
        claude.remove_run_files(rf)

    with lock:
        stop, result, reached, session = w.stop, stream.result or {}, stream.reached, stream.session
    stderr = stream.stderr.decode("utf-8", "replace")
    log_text = _read_text(agy_log)
    log_problems = check_agy_log(log_text)
    ws = workspace_problem(log_text, spec)
    if ws:
        log_problems.append(ws)
    sandbox_ok = not log_problems
    reply = str(result.get("response") or "")
    given = result.get("denied_actions")
    denials: list[Any] = list(given) if isinstance(given, list) else []
    used_tokens = result.get("usage")
    cost = call_cost(used_tokens, model) if isinstance(used_tokens, dict) and used_tokens else None

    if stop == "finished":
        if not sandbox_ok and reached:
            stop = f"killed: {NO_SANDBOX} ({'; '.join(log_problems)})"
        else:
            stop = net_stop(stop, reached, proc.returncode, result, stderr)
            if stop == "finished" and denials:
                names = ", ".join(str(d.get("display_name") or d.get("action") or "action")
                                  for d in denials[:5] if isinstance(d, dict))
                stop = f"error: agy refused an action ({names or len(denials)})"
            elif stop == "finished" and not reply.strip():
                stop = "error: agy returned an empty response"
    # The second check: whatever the gate let through, nothing outside the write lists may change.
    outside = outside_changes(files_before, snapshot([spec.cwd, *spec.add_dirs]), spec)
    if outside:
        shown = ", ".join(_shown(p, spec.cwd) for p in outside[:5])
        stop = f"{WROTE_OUTSIDE} ({shown}{', ...' if len(outside) > 5 else ''})"

    number = (state or {}).get("agy_version") if spec.ubuntu else version(exe=exe_list)
    after = _reading(ctx, read_quota) if before is not None else None
    if after is not None and player in ("gemini", "agy_claude"):
        _save_reading(ctx, after)                   # the next job sees what this run spent
    five_after = five_used(after, player) if after is not None else five_before
    return RunResult(
        run_id=run_id, stop=stop, started=started, ended=time.time(), exit_code=proc.returncode,
        usage_before=five_before, usage_after=five_after, reply=reply, denials=denials, log=str(log_path),
        sandbox_enabled=sandbox_ok, cost_usd=cost, stderr=stderr[-claude.STDERR_KEPT:],
        session_id=str(result.get("conversation_id") or session or ""), ubuntu=spec.ubuntu,
        commands=agy_commands(log_path) if spec.shell else [], player=player,
        model_id=stream.model if reached and not stop.startswith(UNREACHED) else None,
        program=runs.program("agy", number))
