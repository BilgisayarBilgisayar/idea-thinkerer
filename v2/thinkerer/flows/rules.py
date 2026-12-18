"""Rules per idea. Step 03 holds only v1's four pattern functions, copied as they are from
runner\\rules.py (they are the best answer and have v1's tests); steps 38-39 build the rest around them."""
from __future__ import annotations

import re
from pathlib import Path


def pattern_rules(patterns: list[str]) -> list[str]:
    """Files never read, as permission deny rules relative to the run's folder: `*.csv` covers every
    .csv in it, `data/` the whole folder, `notes/plan.txt` that one file."""
    out = []
    for p in patterns:
        p = p.replace("\\", "/").strip()
        while p.startswith(("./", "/")):
            p = p[2:] if p.startswith("./") else p[1:]
        if not p:
            continue
        if p.endswith("/"):
            p += "**"
        out.append(f"Read({p if '/' in p or p.startswith('**') else '**/' + p})")
    return out


def data_patterns(deny: list[str], project_path: str = "") -> list[str]:
    """A project's data rules (its Read deny rules) as patterns relative to its own folder, for the
    copy check of a strict project (SPEC.md section 6). `Read(/raw_data/**)` and `Read(./x.m)`
    hold at the project's top ("/raw_data/**", "/x.m"), `Read(**/*.mat)` and `Read(//**/*.mat)`
    anywhere in it, a name without a / at any depth, and an absolute path where it falls inside the
    project. A folder covers its contents."""
    root = Path(project_path).as_posix().lower().rstrip("/") if project_path else ""
    if len(root) > 1 and root[1] == ":":
        root = root[0] + root[2:]                       # c:/projects/x -> c/projects/x, as in //c/projects/x
    out = []
    for r in deny:
        m = re.fullmatch(r"\s*Read\((.+)\)\s*", r)
        if not m:
            continue
        p = m.group(1).strip().replace("\\", "/")
        if p.startswith("//"):
            rest = p[2:]
            if rest.startswith("*"):
                p = rest
            elif root and rest.lower().startswith(root + "/"):
                p = "/" + rest[len(root) + 1:]
            else:
                continue                                 # elsewhere on the disk: never in a copy
        elif p.startswith("~"):
            continue
        else:
            anchored = p.startswith(("/", "./")) or "/" in p.rstrip("/")
            while p.startswith(("./", "/")):
                p = p[2:] if p.startswith("./") else p[1:]
            if anchored and not p.startswith("*"):
                p = "/" + p
        if p.endswith("/"):
            p += "**"
        if p.strip("/"):
            out.append(p)
    return list(dict.fromkeys(out))


def is_data(path: str, patterns: list[str]) -> bool:
    """Whether a file (relative to the project, / separators) matches one of the data patterns, the
    way gitignore matches: a pattern without a / matches the name at any depth. Case doesn't count
    (Windows' disks don't care about it either)."""
    path = path.strip("/")
    for pat in patterns:
        if "/" not in pat:
            if _glob(pat).fullmatch(path.rsplit("/", 1)[-1]):
                return True
            continue
        body = pat.lstrip("/")
        if _glob(body).fullmatch(path) or path.lower().startswith(body.lower().rstrip("/") + "/"):
            return True
    return False


def _glob(pat: str) -> re.Pattern[str]:
    out, i = [], 0
    while i < len(pat):
        if pat.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pat.startswith("**", i):
            out.append(".*")
            i += 2
        elif pat[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pat[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pat[i]))
            i += 1
    return re.compile("".join(out), re.IGNORECASE)
