"""Smarter reading (trial X3, `v2\\steps\\PROCESS.md` section 5): what there is to read, and what a builder read.

    python v2/checks/reading.py map v2/thinkerer/flows/rules.py v2/SPEC.md
    python v2/checks/reading.py show rules.effective reads.guard "SPEC.md#5.11"
    python v2/checks/reading.py used <transcript.jsonl> <commit before> <commit after> [--named <file>]

`map` lists every function, class and heading with its lines and first sentence, made from the files as they are, so it is
never out of date. `show` prints just the named ones, with their line numbers. `used` compares what a builder opened with
what its step changed or used. It knows opened text by the text itself, so it doesn't matter which tool showed it.

No tokens, no internet, and nothing is written. `used` reads the transcript it is given and prints counts and the names
of functions, never what was said in it."""

from __future__ import annotations

import argparse
import ast
import io
import json
import re
import subprocess
import sys
import tarfile
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CODE = (".py", ".ts")
READABLE = (*CODE, ".md", ".toml", ".css", ".sh")
NOT_READ = ("v2/web/static/", "v2/web/fixtures/")          # made by programs
SENTENCE = 110                                              # characters of a first sentence
FEW = 20                                                    # files with fewer opened lines are printed as one row
SURE = 20                                                   # a line this long is enough to know its place by


@dataclass(frozen=True)
class Unit:
    """A function, a class, a method or a heading: `first` to `last` are its lines, both counted."""
    name: str
    first: int
    last: int
    says: str = ""
    depth: int = 0


# ---- what there is -------------------------------------------------------------------------------------

def _sentence(text: str | None) -> str:
    said = " ".join((text or "").split())
    end = re.search(r"[.:;](?=\s|$)", said)
    said = said[:end.start()] if end else said
    return said if len(said) <= SENTENCE else said[:SENTENCE - 1] + "\u2026"


def _python(text: str) -> list[Unit]:
    out: list[Unit] = []

    def walk(body: Iterable[ast.stmt], prefix: str, depth: int) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                first = min([node.lineno, *(d.lineno for d in node.decorator_list)])
                out.append(Unit(prefix + node.name, first, node.end_lineno or node.lineno,
                                _sentence(ast.get_docstring(node)), depth))
                if isinstance(node, ast.ClassDef):
                    walk(node.body, f"{prefix}{node.name}.", depth + 1)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)) and depth == 0:
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if isinstance(target, ast.Name) and target.id.isupper():
                        out.append(Unit(target.id, node.lineno, node.end_lineno or node.lineno))

    walk(ast.parse(text).body, "", 0)
    return out


TS = re.compile(r"^(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function\*?|class|interface|type|const|enum)\s+([\w$]+)")
TS_INSIDE = re.compile(r"^  (?:async\s+)?function\s+([\w$]+)")


def _typescript(text: str) -> list[Unit]:
    """By its layout: a declaration starts at the margin and ends before the next one. Functions one step in are listed too."""
    lines = text.splitlines()
    starts: list[tuple[int, str, int]] = []
    for n, line in enumerate(lines, 1):
        if found := TS.match(line):
            starts.append((n, found[1], 0))
        elif found := TS_INSIDE.match(line):
            starts.append((n, found[1], 1))
    out = []
    for i, (n, name, depth) in enumerate(starts):
        after = next((m for m, _, d in starts[i + 1:] if d <= depth), len(lines) + 1)
        last = after - 1
        while last > n and (not lines[last - 1].strip() or lines[last - 1].lstrip().startswith(("//", "/*", "*"))):
            last -= 1
        above = n - 2
        said: list[str] = []
        while above >= 0 and lines[above].lstrip().startswith(("//", "/*", "*")) and "----" not in lines[above]:
            said.insert(0, re.sub(r"^\s*(//|/\*\*?|\*/|\*)\s?|\*/\s*$", "", lines[above]))
            above -= 1
        out.append(Unit(name, n, last, _sentence(" ".join(said)), depth))
    return out


def _markdown(text: str) -> list[Unit]:
    found: list[tuple[int, int, str]] = []
    fenced = False
    lines = text.splitlines()
    for n, line in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced and (head := re.match(r"(#{1,6})\s+(.*)", line)):
            found.append((n, len(head[1]), head[2].strip()))
    return [Unit(name, n, next((m for m, d, _ in found[i + 1:] if d <= depth), len(lines) + 1) - 1, "", depth - 1)
            for i, (n, depth, name) in enumerate(found)]


def units(path: str, text: str) -> list[Unit]:
    """The parts of one file, in order; [] for a kind that has none, or a Python file that can't be parsed."""
    if path.endswith(".py"):
        try:
            return _python(text)
        except (SyntaxError, ValueError):
            return []
    if path.endswith(".ts"):
        return _typescript(text)
    return _markdown(text) if path.endswith(".md") else []


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def map_of(path: str, text: str) -> str:
    """One file's list, as `map` prints it."""
    first = ""
    if path.endswith(".py"):
        try:
            first = _sentence(ast.get_docstring(ast.parse(text)))
        except (SyntaxError, ValueError):
            first = "can't be parsed"
    out = [f"{path} ({len(text.splitlines())} lines)" + (f": {first}" if first else "")]
    out += [f"{'  ' * (u.depth + 1)}{u.first}-{u.last} {u.name}" + (f": {u.says}" if u.says else "")
            for u in units(path, text)]
    return "\n".join(out)


def _files(root: Path) -> list[str]:
    said = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "v2"], cwd=root,
                          capture_output=True, text=True, encoding="utf-8", check=True).stdout.splitlines()
    return [f for f in said if f.endswith(READABLE) and not f.startswith(NOT_READ) and (root / f).is_file()]


def find(root: Path, wanted: str) -> list[tuple[str, Unit]]:
    """Where a name is: `rules.effective`, `flows/rules.effective`, `dom.properties`, `Guessing.things`, `effective`, or for
    a document `SPEC.md#5.11` (a heading that starts so)."""
    out = []
    if "#" in wanted:
        name, _, head = wanted.partition("#")
        for path in _files(root):
            if path.endswith(".md") and f"/{path}".endswith("/" + name):
                out += [(path, u) for u in units(path, _read(root / path)) if u.name.startswith(head)]
        return out[:1]                                      # the first: 5.1 stands before 5.10
    folder, _, dotted = wanted.rpartition("/")
    for path in _files(root):
        if not path.endswith(CODE):
            continue
        stem = Path(path).stem
        if folder and not f"/{Path(path).parent.as_posix()}".endswith("/" + folder):
            continue
        for u in units(path, _read(root / path)):
            if dotted in (f"{stem}.{u.name}", u.name) and (not folder or dotted.startswith(stem + ".")):
                out.append((path, u))
    program = [hit for hit in out if "/tests/" not in hit[0]]
    return program or out


# ---- what was opened -----------------------------------------------------------------------------------

@dataclass
class Talk:
    """A builder's transcript, as far as it is looked at: each tool's result with what was asked, and the tokens."""
    results: list[tuple[str, str]] = field(default_factory=list)
    calls: Counter[str] = field(default_factory=Counter)
    written: int = 0                    # tokens the model wrote
    read: int = 0                       # tokens it took in for the first time
    again: int = 0                      # tokens read again from the cache
    longest: int = 0                    # the largest single request


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b["text"] for b in content if isinstance(b, dict) and isinstance(b.get("text"), str))
    return ""


def _count(usage: dict[str, Any], key: str) -> int:
    value = usage.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def talk(lines: Iterable[str]) -> Talk:
    out = Talk()
    asked: dict[str, str] = {}
    answered: set[str] = set()                              # a transcript can hold the same line twice
    usages: dict[str, dict[str, Any]] = {}                  # a message comes in several lines, each with its usage
    for line in lines:
        try:
            message = json.loads(line).get("message")
        except (ValueError, AttributeError):
            continue
        if not isinstance(message, dict):
            continue
        if isinstance(message.get("usage"), dict) and isinstance(message.get("id"), str):
            usages[message["id"]] = message["usage"]
        content = message.get("content")
        for block in content if isinstance(content, list) else ():
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use" and isinstance(block.get("id"), str):
                if block["id"] not in asked:
                    out.calls[str(block.get("name"))] += 1
                asked[block["id"]] = json.dumps(block.get("input"), ensure_ascii=False)
            elif block.get("type") == "tool_result" and str(block.get("tool_use_id")) not in answered:
                answered.add(str(block.get("tool_use_id")))
                out.results.append((asked.get(str(block.get("tool_use_id")), ""), _text(block.get("content"))))
    for usage in usages.values():
        new = _count(usage, "input_tokens") + _count(usage, "cache_creation_input_tokens")
        cached = _count(usage, "cache_read_input_tokens")
        out.written += _count(usage, "output_tokens")
        out.read += new
        out.again += cached
        out.longest = max(out.longest, new + cached)
    return out


NUMBERED = re.compile(r"^\s*\d+(?:\t|\u2192|[:-])")
FOUND = re.compile(r"^(?:[A-Za-z]:)?[^:\t]{1,200}?[:-]\d+[:-]")


def _spellings(line: str) -> Iterator[str]:
    """A shown line as it may stand in its file: as it is, without a line number, without a search's file and number."""
    line = line.rstrip()
    yield line
    for prefix in (NUMBERED, FOUND):
        if found := prefix.match(line):
            yield line[found.end():]


class Places:
    """Where each line of the files stands."""

    def __init__(self, texts: dict[str, str]) -> None:
        self.lines = {path: [line.rstrip() for line in text.splitlines()] for path, text in texts.items()}
        self.at: dict[str, list[tuple[str, int]]] = {}
        for path, lines in self.lines.items():
            for n, line in enumerate(lines, 1):
                if line.strip():
                    self.at.setdefault(line, []).append((path, n))

    def opened(self, asked: str, shown: str) -> Iterator[tuple[str, int]]:
        """The lines of the files that stand in a tool's result. A run of lines that fits in two files goes to the one named
        in what was asked; if neither or both are, it is left out."""
        run: list[tuple[str, int]] = []                     # where the run may have started
        length = strong = 0

        def close() -> Iterator[tuple[str, int]]:
            spots = run
            if len(spots) > 1:
                spots = [s for s in spots if Path(s[0]).name in asked]
            if len(spots) == 1 and (strong or length >= 3):
                path, first = spots[0]
                yield from ((path, n) for n in range(first, first + length))

        for line in shown.splitlines():
            ways = list(_spellings(line))
            on = [(p, n) for p, n in run
                  if n + length <= len(self.lines[p]) and self.lines[p][n + length - 1] in ways] if run else []
            if on:
                run, length = on, length + 1
            else:
                yield from close()
                run = next((self.at[way] for way in reversed(ways) if way in self.at), [])
                length, strong = (1, 0) if run else (0, 0)
            if run and max(len(way.strip()) for way in ways) >= SURE:
                strong += 1
        yield from close()


# ---- what was changed or used --------------------------------------------------------------------------

def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          check=True).stdout


def texts_at(root: Path, commit: str) -> dict[str, str]:
    """The readable files of `v2\\` as they were at `commit`."""
    packed = subprocess.run(["git", "-c", "core.autocrlf=false", "archive", "--format=tar", commit, "v2"], cwd=root,
                            capture_output=True, check=True).stdout
    out = {}
    with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
        for member in tar:
            path = member.name
            if member.isfile() and path.endswith(READABLE) and not path.startswith(NOT_READ):
                found = tar.extractfile(member)
                out[path] = found.read().decode("utf-8-sig", errors="replace") if found is not None else ""
    return out


def changes(diff: str) -> tuple[dict[str, set[int]], dict[str, list[str]]]:
    """From `git diff -U0`: the old lines each file lost (or got something beside), and the lines that came in, by file."""
    old: dict[str, set[int]] = {}
    new: dict[str, list[str]] = {}
    was = now = ""
    header = False
    for line in diff.splitlines():
        if line.startswith("diff --git"):
            was = now = ""
            header = True
        elif header and line.startswith("--- "):
            was = line[6:] if line.startswith("--- a/") else ""
        elif header and line.startswith("+++ "):
            now = line[6:] if line.startswith("+++ b/") else ""
        elif found := re.match(r"@@ -(\d+)(?:,(\d+))? ", line):
            header = False
            first, count = int(found[1]), int(found[2] or 1)
            if was:
                old.setdefault(was, set()).update(range(first, first + max(count, 1)))
        elif not header and line.startswith("+") and now:
            new.setdefault(now, []).append(line[1:])
    return old, new


def uses(path: str, name: str, new: dict[str, list[str]]) -> bool:
    """Whether the lines that came in name this function: `module.name`, its import, or the bare name in its own file."""
    stem, last = Path(path).stem, name.rpartition(".")[2]
    dotted = re.compile(rf"\b{re.escape(stem)}\.{re.escape(last)}\b")
    bare = re.compile(rf"(?<![\w.]){re.escape(last)}\b")
    method = re.compile(rf"\.{re.escape(last)}\b") if "." in name else None
    for file, lines in new.items():
        for line in lines:
            if dotted.search(line) or (file == path and (bare.search(line) or (method and method.search(line)))):
                return True
            if bare.search(line) and re.search(rf"\bimport\b.*(?<![\w.]){re.escape(last)}\b", line):
                return True
    return False


@dataclass
class Read_:
    """What was opened of one file: its lines, those in a part the step changed or used, and how often a line came again."""
    lines: int
    useful: int
    again: int
    idle: list[str]                     # the parts that were opened, neither changed nor used


@dataclass
class Report:
    files: dict[str, Read_]
    talk: Talk
    unnamed: list[str]                  # changed or used, and opened, but not named in the brief
    unopened: list[str]                 # named in the brief, never opened


def _inner(parts: Sequence[Unit], n: int) -> Unit | None:
    inside = [u for u in parts if u.first <= n <= u.last]
    return max(inside, key=lambda u: u.depth) if inside else None


def compare(texts: dict[str, str], diff: str, said: Talk, named: str | None = None) -> Report:
    places = Places(texts)
    seen: dict[str, Counter[int]] = {}
    for asked, shown in said.results:
        for path, n in places.opened(asked, shown):
            seen.setdefault(path, Counter())[n] += 1
    old, new = changes(diff)
    out: dict[str, Read_] = {}
    unnamed, unopened = [], []
    for path, text in texts.items():
        if path not in seen and named is None:
            continue
        parts = units(path, text)
        lines = seen.get(path, Counter())
        opened: Counter[Unit | None] = Counter(_inner(parts, n) for n in lines)
        needed: dict[Unit | None, bool] = {}
        for unit in opened:
            touched = old.get(path, set())
            needed[unit] = (any(unit.first <= n <= unit.last for n in touched) or uses(path, unit.name, new)
                            if unit is not None else path in new)
        if lines:
            out[path] = Read_(len(lines), sum(c for u, c in opened.items() if needed[u]),
                              sum(c - 1 for c in lines.values()),
                              [u.name for u in opened if u is not None and not needed[u]])
        if named is not None and path.endswith(CODE) and "/tests/" not in path:
            stem = Path(path).stem
            for unit in parts:
                spelled = re.search(rf"\b{re.escape(stem)}(?:\.py|\.ts)?[.:]{re.escape(unit.name)}\b", named) is not None
                if spelled and unit not in opened:
                    unopened.append(f"{stem}.{unit.name}")
                elif not spelled and needed.get(unit):
                    unnamed.append(f"{stem}.{unit.name}")
    return Report(out, said, unnamed, unopened)


def printed(report: Report) -> str:
    """The comparison, for the process log: code first, then the documents, whose use can't be told from a change."""
    out = []
    for title, wanted in (("Code", True), ("Documents and settings", False)):
        rows = [(p, r) for p, r in report.files.items() if p.endswith(CODE) == wanted]
        lines, useful, again = (sum(getattr(r, k) for _, r in rows) for k in ("lines", "useful", "again"))
        share = f", {useful} of them ({useful * 100 // max(lines, 1)}%) in parts the step changed or used" if wanted else ""
        out.append(f"{title}: {len(rows)} files, {lines} lines opened{share}; {again} lines opened again")
        few = [r for _, r in rows if r.lines < FEW]
        for path, r in sorted(rows, key=lambda row: -row[1].lines):
            if r.lines < FEW:
                continue
            note = "" if not wanted else f", useful {r.useful}" if r.useful else ", nothing of it changed or used"
            out.append(f"  {r.lines:5} {path}{note}" + (f", again {r.again}" if r.again else ""))
        if few:
            out.append(f"  {sum(r.lines for r in few):5} in {len(few)} files with fewer than {FEW} lines each")
    if report.unnamed:
        out.append("Used, but not named in the brief: " + ", ".join(report.unnamed))
    if report.unopened:
        out.append("Named in the brief, never opened: " + ", ".join(report.unopened))
    t = report.talk
    out.append(f"Tokens: {t.read:,} read the first time, {t.again:,} again from the cache, {t.written:,} written; "
               f"the longest request {t.longest:,}. Tool calls: {sum(t.calls.values())}")
    return "\n".join(out)


# ---- the command line ----------------------------------------------------------------------------------

def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="What there is to read, and what a builder read.")
    sub = parser.add_subparsers(dest="do", required=True)
    sub.add_parser("map").add_argument("paths", nargs="+")
    sub.add_parser("show").add_argument("names", nargs="+")
    used = sub.add_parser("used")
    used.add_argument("transcript", type=Path)
    used.add_argument("before")
    used.add_argument("after")
    used.add_argument("--named", type=Path)
    args = parser.parse_args(argv)
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8")
    if args.do == "map":
        for name in args.paths:
            path = (ROOT / name).resolve()
            for file in sorted(path.rglob("*")) if path.is_dir() else [path]:
                if file.is_file() and file.suffix in READABLE:
                    print(map_of(file.relative_to(ROOT).as_posix(), _read(file)))
        return 0
    if args.do == "show":
        missing = 0
        for name in args.names:
            hits = find(ROOT, name)
            if not hits:
                missing += 1
                print(f"{name}: not found")
            for path, unit in hits:
                print(f"== {path}:{unit.first}-{unit.last} {unit.name}")
                lines = _read(ROOT / path).splitlines()
                print("\n".join(f"{n}\t{lines[n - 1]}" for n in range(unit.first, unit.last + 1)))
        return 1 if missing else 0
    with args.transcript.open(encoding="utf-8", errors="replace") as lines_:
        said = talk(lines_)
    diff = _git(ROOT, "diff", "-U0", args.before, args.after, "--", "v2")
    print(printed(compare(texts_at(ROOT, args.before), diff, said, _read(args.named) if args.named else None)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
