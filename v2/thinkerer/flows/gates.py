"""The gates of an app v2 builds: its tests and checks (G6 brief, step 113; SPEC 5.11; RECIPE 5).

After each step the program runs them itself, and nothing a model says about its own tests counts. Each gate runs once:
what was skipped or silenced without a reason and what holds private data (both read on Windows, of what was added since
the work's baseline), then the plan's test command and checker in Ubuntu, in a sandbox of `bwrap` without Claude Code:
no internet, and nothing of the PC but the code folder and the folder of its build environment.

A gate is "passed", "failed" (the app's), "noted" (there is nothing to run, or something to tell the user, with why: it
stops nothing) or "broken" (the environment: the build waits, and no try is spent). The first broken one stops the rest. A finding names the file, the line and the kind,
never the text: it goes into prompts and logs.
"""
from __future__ import annotations

import os
import posixpath
import re
import secrets
import shlex
import subprocess
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine import phases, wsl
from ..store import files, history, plans
from ..store import work as work_store
from . import form, reads, rules

if TYPE_CHECKING:
    from ..context import Context

Bash = Callable[..., "subprocess.CompletedProcess[bytes]"]

KEEP = 1024 * 1024             # of a command's output, what Ubuntu sends back: its end
OUT = 8000                     # of that, what a gate keeps
MAX_FINDINGS = 30
MAX_TEXT = 1024 * 1024         # a text file over this isn't scanned: a list of packages, or somebody's library
EMPTY_TREE = history.EMPTY_TREE
TESTS, CHECKER, SILENCED, PRIVACY = "its tests", "its checker", "nothing silenced", "privacy"


@dataclass(frozen=True)
class Ran:
    code: int | None           # None: it never ran (`why`): the environment, not the app
    out: str
    why: str = ""


@dataclass(frozen=True)
class Counts:
    passed: int
    failed: int
    skipped: int


@dataclass(frozen=True)
class Gate:
    name: str
    state: str                 # "passed", "failed", "noted" or "broken"
    why: str = ""
    out: str = ""


@dataclass(frozen=True)
class Verdict:
    gates: tuple[Gate, ...]
    passed: int | None = None  # tests that passed, for the next step's `before`

    @property
    def ok(self) -> bool:
        return not any(g.state in ("failed", "broken") for g in self.gates)

    @property
    def broken(self) -> str:
        """Why the environment didn't work, or ""."""
        return next((g.why or g.name for g in self.gates if g.state == "broken"), "")


# ---- the sandbox -------------------------------------------------------------------------------------------

def box(code: Path, command: str, *, seconds: int, env_file: str = "", at: Path | None = None) -> str:
    """The bash script that runs `command` in the sandbox, in the code folder, for `seconds` at most. `env_file` is the
    build environment's script (an Ubuntu path), sourced first; its folder is in there read-only. `at`: where the folder
    seems to be in there, for a copy whose installed programs name the place they were installed in."""
    real, folder = wsl.to_linux(code), wsl.to_linux(at or code)
    words = ["timeout", "-k", "5", str(seconds), "bwrap", "--die-with-parent", "--new-session", "--unshare-all",
             "--ro-bind", "/usr", "/usr", "--ro-bind", "/etc", "/etc", "--ro-bind-try", "/opt", "/opt",
             "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
             "--symlink", "usr/sbin", "/sbin", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
             "--clearenv", "--setenv", "HOME", "/tmp", "--setenv", "LANG", "C.UTF-8",
             "--setenv", "PATH", "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
             "--bind", real, folder, "--ro-bind-try", f"{real}/.git", f"{folder}/.git", "--chdir", folder]
    if env_file:
        env = posixpath.dirname(env_file)
        words += ["--ro-bind", env, env]
        command = f". {shlex.quote(env_file)}\n{command}"
    return shlex.join([*words, "bash", "-c", command]) + " </dev/null"      # stdin is the script itself


def marked(cfg: Mapping[str, Any], command: str, *, seconds: int, bash: Bash = wsl.bash) -> Ran:
    """`command` (a line, or a block of bash) run in Ubuntu: the end of its output, and its exit code behind a mark
    made for this run, so the output can't name one."""
    marker = secrets.token_hex(16)
    script = f"{command} 2>&1 | tail -c {KEEP}\nprintf '\\n%s %s\\n' {marker} \"${{PIPESTATUS[0]}}\"\n"
    try:
        done = bash(script, cfg, timeout=seconds + 30)      # in the sandbox Ubuntu's own `timeout` ends it first
    except (OSError, subprocess.SubprocessError) as err:
        return Ran(None, "", f"Ubuntu didn't answer ({type(err).__name__})")
    out, mark, last = done.stdout.decode("utf-8", errors="replace").rpartition(f"\n{marker} ")
    if not mark or not last.strip().isdigit():
        return Ran(None, "", "Ubuntu gave no result, so nothing ran there")
    return Ran(int(last.strip()), out)


# a program of the whole system that isn't there: only the user can install it. One of the app's own (`.venv/bin/pytest`)
# is the builder's to install, so without it the gate fails.
_MISSING = re.compile(r"bash: line \d+: ([^\s/:]+): command not found$|/usr/(?:local/)?bin/python[\d.]*: No module named (\w+)")

_OF_THE_APP = re.compile(r"bash: line \d+: (?!/)[^\s:]*/[^\s:]*: ")


def absent(ran: Ran) -> bool:
    """Whether the command names a program that Ubuntu lacks; one of the app's own that isn't there is the app's fault."""
    return ran.code in (126, 127) and not _OF_THE_APP.match(ran.out.rstrip().rpartition("\n")[2])


def run(cfg: Mapping[str, Any], code: Path, command: str, *, seconds: int = 600, env_file: str = "",
        at: Path | None = None, bash: Bash = wsl.bash) -> Ran:
    """`command` run once in the sandbox (`box`)."""
    if "\0" in command:
        return Ran(None, "", "the command holds a zero byte")
    script = f"command -v bwrap >/dev/null || exit 1\n{box(code, command, seconds=seconds, env_file=env_file, at=at)}"
    ran = marked(cfg, script, seconds=seconds, bash=bash)
    if ran.code and ran.out.startswith("bwrap: "):          # the sandbox itself couldn't be made
        return Ran(None, ran.out, "the sandbox couldn't be set up in Ubuntu")
    last = ran.out.rstrip().rpartition("\n")[2]
    if ran.code in (1, 127) and (missing := _MISSING.match(last)):
        return Ran(None, ran.out, f"`{missing[1] or missing[2]}` isn't installed in Ubuntu")
    return Ran(ran.code, ran.out, f"it didn't end within {seconds} s") if ran.code == 124 else ran


def limit(cfg: Mapping[str, Any]) -> int:
    """The longest one gate may take, in seconds: `[runs] gate_minutes`, 1 to 30."""
    return int(min(max(cfg.get("runs", {}).get("gate_minutes", 10), 1), 30) * 60)


# ---- the tests and the checker -----------------------------------------------------------------------------

_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_ITEM = r"\d+ [a-z]+(?: [a-z]+)?"
_PYTEST = re.compile(rf"^(?:=+ )?({_ITEM}(?:, {_ITEM})*) in [\d.]+s(?: \([^)\n]*\))?(?: =+)?[ \t]*$", re.MULTILINE)
_UNITTEST = re.compile(r"^Ran (\d+) tests? in [\d.]+s\s+(?:OK|FAILED|NO TESTS RAN)(?: \(([^)\n]*)\))?", re.MULTILINE)
_NODE = re.compile(r"^(?:#|ℹ) (pass|fail|cancelled|skipped) (\d+)[ \t]*$", re.MULTILINE)
_CARGO = re.compile(r"^test result: (?:ok|FAILED)\. (\d+) passed; (\d+) failed; (\d+) ignored", re.MULTILINE)
_DOTNET = re.compile(r"Failed:\s*(\d+), Passed:\s*(\d+), Skipped:\s*(\d+), Total:")
_GO = re.compile(r"^--- (PASS|FAIL|SKIP): ", re.MULTILINE)
_JEST = re.compile(r"^[ \t]*Tests:?[ \t]+(\d+ [a-z]+(?:(?:,| \|) \d+ [a-z]+)*)(?: \(\d+\))?[ \t]*$", re.MULTILINE)      # vitest too
_OWN = re.compile(r"^tests: (\d+) passed, (\d+) failed, (\d+) skipped[ \t]*$", re.MULTILINE)


def _summaries(text: str) -> Iterator[tuple[int, Counts]]:
    """(where it ends in the output, what it counts) for each runner that left a summary."""
    if found := list(_PYTEST.finditer(text)):
        items = {word: int(n) for n, word in (item.split(" ", 1) for item in found[-1][1].split(", "))}
        yield found[-1].end(), Counts(items.get("passed", 0), items.get("failed", 0) + items.get("error", 0)
                                      + items.get("errors", 0), items.get("skipped", 0))
    if found := list(_UNITTEST.finditer(text)):
        items = {k: int(v) for k, v in re.findall(r"([a-z][a-z ]*)=(\d+)", found[-1][2] or "")}
        failed = items.get("failures", 0) + items.get("errors", 0) + items.get("unexpected successes", 0)
        skipped = items.get("skipped", 0)
        ran = int(found[-1][1]) - failed - skipped - items.get("expected failures", 0)
        yield found[-1].end(), Counts(max(0, ran), failed, skipped)
    if found := list(_NODE.finditer(text)):
        last = {m[1]: int(m[2]) for m in found}
        if "pass" in last:
            yield found[-1].end(), Counts(last["pass"], last.get("fail", 0) + last.get("cancelled", 0),
                                          last.get("skipped", 0))
    if found := list(_JEST.finditer(text)):
        items = {word: int(n) for n, word in re.findall(r"(\d+) ([a-z]+)", found[-1][1])}
        yield found[-1].end(), Counts(items.get("passed", 0), items.get("failed", 0), items.get("skipped", 0))
    # these two print one line for each part, so their lines are added up
    if found := list(_CARGO.finditer(text)):
        yield found[-1].end(), Counts(*(sum(int(m[i]) for m in found) for i in (1, 2, 3)))
    if found := list(_DOTNET.finditer(text)):
        yield found[-1].end(), Counts(*(sum(int(m[i]) for m in found) for i in (2, 1, 3)))
    if found := list(_GO.finditer(text)):
        states = [m[1] for m in found]
        yield found[-1].end(), Counts(states.count("PASS"), states.count("FAIL"), states.count("SKIP"))
    if found := list(_OWN.finditer(text)):
        yield found[-1].end(), Counts(*(int(found[-1][i]) for i in (1, 2, 3)))


def counts(out: str) -> Counts | None:
    """What the last summary in the output counts: pytest, unittest, `node --test`, jest, vitest, cargo, `dotnet test`, `go test -v`,
    or the app's own line `tests: 12 passed, 0 failed, 1 skipped`. None when there is none."""
    text = _ANSI.sub("", out).replace("\r\n", "\n")
    return max(_summaries(text), key=lambda found: found[0], default=(0, None))[1]


def tests(ran: Ran, before: int | None, removed: int = 0) -> tuple[Gate, int | None]:
    """The tests gate, and how many passed. `before`: how many passed after the step before; `removed`: how many of those
    the brief takes out."""
    out = ran.out[-OUT:]
    if ran.code is None:
        return Gate(TESTS, "broken", ran.why, out), None
    got = counts(ran.out)
    if ran.code:
        why = ran.why or f"the test command ended with exit code {ran.code}"
    elif got is None:
        why = "the output names no number of tests"
    elif got.failed:
        why = f"{got.failed} failed"
    elif not got.passed:
        why = "no test passed"
    elif before is not None and got.passed < before - removed:
        why = f"{got.passed} passed, and {before} passed before"
    else:
        return Gate(TESTS, "passed", out=out), got.passed
    return Gate(TESTS, "failed", why, out), got.passed if got else None


def checker(facts: plans.Facts, ran: Ran | None) -> Gate:
    if not facts.checker:
        if facts.checker_why:
            return Gate(CHECKER, "noted", f"there is no checker: {facts.checker_why}")
        return Gate(CHECKER, "failed", "the plan names no checker")
    if ran is None or ran.code is None:
        return Gate(CHECKER, "broken", ran.why if ran else "it wasn't run")
    out = ran.out[-OUT:]
    if absent(ran):
        return Gate(CHECKER, "broken", "the checker isn't installed in Ubuntu", out)
    if ran.code:
        return Gate(CHECKER, "failed", ran.why or f"the checker ended with exit code {ran.code}", out)
    return Gate(CHECKER, "passed", out=out)


# ---- what was added since the baseline ---------------------------------------------------------------------

_HUNK = re.compile(r"^@@ -\S+ \+(\d+)")


@dataclass(frozen=True)
class _Added:
    name: str                                       # as git names it, from the code folder
    added: tuple[tuple[int, str], ...] = ()         # (line number, line) of each new line
    lines: tuple[str, ...] = ()                     # the whole file, for what stands around a new line


def _git(code: Path, *args: str) -> str:
    return history.output(code, *args).decode("utf-8", errors="replace")


def _status(code: Path, since: str) -> dict[str, str]:
    """name -> git's letter, of every file that differs from `since`, the ones git doesn't know yet included."""
    if not (code / ".git").exists():                # git would take a repository above it
        raise OSError("it has none of its own")
    parts = _git(code, "diff", "--name-status", "-z", "--no-renames", since, "--").split("\0")
    found = dict(zip(parts[1::2], parts[0::2]))
    for name in _git(code, "ls-files", "-z", "--others", "--exclude-standard").split("\0"):
        if name:
            found[name] = "A"
    return found


def _linked(code: Path, name: str) -> bool:
    """Whether a part of `name` is a link."""
    parts = name.rstrip("/").split("/")
    return any(files.is_link(code.joinpath(*parts[:n])) for n in range(1, len(parts) + 1))


def _patch(code: Path, since: str, name: str) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    number = 0
    out = _git(code, "diff", "--unified=0", "--no-ext-diff", "--no-textconv", "--no-renames", "--text", since, "--",
               f":(literal){name}")
    for line in out.split("\n"):
        if hunk := _HUNK.match(line):
            number = int(hunk[1])
        elif line.startswith("diff --git "):
            number = 0
        elif number and line.startswith("+"):
            found.append((number, line[1:].rstrip("\r")))
            number += 1
    return found


def _added(code: Path, since: str) -> list[_Added]:
    """Each file with something new in it since `since`. No link is followed. OSError when git or a file can't be read."""
    out: dict[str, _Added] = {}
    for name, letter in _status(code, since).items():
        if letter == "D" or _linked(code, name):
            continue
        path = code / name
        if not path.is_file():                      # a repository inside this one: only its name
            out[name] = _Added(name)
            continue
        with open(path, "rb") as f:
            data = f.read(MAX_TEXT + 1)
        wide = data[:2] in (b"\xff\xfe", b"\xfe\xff")
        if len(data) > MAX_TEXT or (not wide and b"\0" in data[:8192]):
            out[name] = _Added(name)
        else:
            text = data.decode("utf-16" if wide else "utf-8", errors="replace")
            lines = tuple(line.rstrip("\r") for line in text.removeprefix("\ufeff").split("\n"))
            new = list(enumerate(lines, 1)) if letter == "A" or wide else _patch(code, since, name)
            out[name] = _Added(name, tuple(new), lines)
    return [out[name] for name in sorted(out)]


def _unread(gate: str, err: OSError) -> Gate:
    return Gate(gate, "broken", f"what was added to the code folder can't be read ({err.strerror or err})")


def _findings(gate: str, found: Sequence[str], why: str, state: str = "failed") -> Gate:
    if not found:
        return Gate(gate, "passed")
    more = [f"and {len(found) - MAX_FINDINGS} more"] if len(found) > MAX_FINDINGS else []
    return Gate(gate, state, why, "\n".join([*found[:MAX_FINDINGS], *more]))


# ---- nothing is silenced without a reason ------------------------------------------------------------------

_STRING = re.compile(r""""(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`""")
_WORDS = re.compile(r"[^\W\d_]{2}")
_PY_TYPE = re.compile(r"#\s*type:\s*ignore(\[[^\]]+\])?(.*)")
_PY_NOQA = re.compile(r"#\s*noqa(?!:\s*[A-Z]+\d)", re.IGNORECASE)
_PY_SKIP = re.compile(r"\bpytest\.mark\.(?:skip|skipif|xfail)\b|\bpytest\.skip\(|@unittest\.skip\w*")
_PY_REASON = re.compile(rf"\breason\s*=\s*[rfu]?({_STRING.pattern})")
_TS = re.compile(r"@ts-(?:ignore|expect-error|nocheck)(.*)")
_ESLINT = re.compile(r"eslint-disable(?:-next-line|-line)?(.*)")
_JS_SKIP = re.compile(r"(?<![\w.])(?:test|it|describe)\.(?:skip|only)\b|\bskip\s*:\s*true\b")
_SKIPPED = re.compile(r"@(?:Ignore|Disabled)\b|\[\s*Ignore\b")
_SKIP_TEXT = re.compile(rf"[@\[]\s*\w+\s*\(\s*(?:\w+\s*=\s*)?({_STRING.pattern})")
_SKIP_EMPTY = re.compile(r'\bSkip\s*=\s*"([^"]*)"')
_QUIETED = re.compile(r"@Suppress(?:Warnings)?\b|#pragma\s+warning\s+disable")
_COMMENT = re.compile(r"(?://|/\*|^\s*\*).*[^\W\d_]{2}")
_RS_SKIP = re.compile(r'#!?\[\s*ignore\b(?!\s*=\s*"[^"]*[^\W\d_])')
_RS_ALLOW = re.compile(r"#!?\[\s*allow\s*\(")
_M = re.compile(r"%#ok(?!<[^>]+>)")


def _said(text: str) -> bool:
    """A text of at least 5 letters."""
    return sum(c.isalpha() for c in text) >= 5


def _call(lines: Sequence[str], i: int, start: int) -> str:
    """From `start` in line `i` on, with the lines that follow while a bracket is open (10 at most)."""
    text = lines[i][start:]
    for more in lines[i + 1:i + 11]:
        bare = _STRING.sub("", text)
        if bare.count("(") <= bare.count(")"):
            break
        text += " " + more.strip()
    return text


def _commented(lines: Sequence[str], i: int) -> bool:
    return any(_COMMENT.search(_STRING.sub("", line)) for line in lines[max(0, i - 1):i + 1])


def _python(lines: Sequence[str], i: int) -> Iterator[str]:
    line = lines[i]
    if (found := _PY_TYPE.search(line)) and not (found[1] and _WORDS.search(found[2])):
        yield "a type check is silenced without its code and a reason"
    if _PY_NOQA.search(line):
        yield "a check is silenced without its code"
    if found := _PY_SKIP.search(line):
        call = _call(lines, i, found.start())
        reason = _PY_REASON.search(call)
        texts = [reason[1]] if reason else _STRING.findall(call)
        if not texts or not _said(texts[-1]):
            yield "a test is skipped without a reason"


def _script(lines: Sequence[str], i: int) -> Iterator[str]:
    line = lines[i]
    if (found := _TS.search(line)) and not _WORDS.search(found[1]):
        yield "a type check is silenced without a reason"
    if (found := _ESLINT.search(line)) and not re.search(r"\s--\s.*[^\W\d_]{2}", found[1]):
        yield "a check is silenced without a reason after --"
    if _JS_SKIP.search(line):
        yield "a test is skipped, or all but one are"


def _jvm(lines: Sequence[str], i: int) -> Iterator[str]:
    line = lines[i]
    for found in _SKIPPED.finditer(line):
        text = _SKIP_TEXT.match(_call(lines, i, found.start()))
        if not text or not _said(text[1]):
            yield "a test is skipped without a text"
    if any(not _said(text) for text in _SKIP_EMPTY.findall(line)):
        yield "a test is skipped without a text"
    if _QUIETED.search(line) and not _commented(lines, i):
        yield "a warning is silenced without a comment"


def _rust(lines: Sequence[str], i: int) -> Iterator[str]:
    if _RS_SKIP.search(lines[i]):
        yield "a test is skipped without a reason"
    if _RS_ALLOW.search(lines[i]) and not _commented(lines, i):
        yield "a warning is silenced without a comment"


def _matlab(lines: Sequence[str], i: int) -> Iterator[str]:
    if _M.search(lines[i]):
        yield "a warning is silenced without its ID"


_LANGUAGES: Mapping[tuple[str, ...], Callable[[Sequence[str], int], Iterator[str]]] = {
    (".py", ".pyi"): _python,
    (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs"): _script,
    (".kt", ".kts", ".java", ".cs"): _jvm,
    (".rs",): _rust,
    (".m",): _matlab,
}

_GATE_FILE = re.compile(r"(?:^|/)(?:mypy\.ini|setup\.cfg|pytest\.ini|tsconfig[^/]*\.json|pyproject\.toml)$")
_TABLE = re.compile(r"\[\[?[\w .\"'-]+\]\]?\s*(?:#.*)?")
_TOOL = re.compile(r"\[\[?\s*tool\.(?:mypy|pytest|ruff)\b")


def _tools(data: bytes) -> list[str]:
    """The lines of pyproject.toml's tables for mypy, pytest and ruff."""
    out: list[str] = []
    ours = False
    for line in data.decode("utf-8", errors="replace").split("\n"):
        line = line.strip()
        if _TABLE.fullmatch(line):
            ours = bool(_TOOL.match(line))
        if ours and line and not line.startswith("#"):
            out.append(line)
    return out


def _reasons(data: bytes) -> set[str]:
    """The comments of a gate file that say something."""
    lines = (line.strip() for line in data.decode("utf-8", errors="replace").split("\n"))
    return {found[0] for line in lines if (found := re.search(r"(?:#|;|(?<!:)//).*", line)) and _said(found[0])}


def _loosened(name: str, was: bytes, now: bytes | None) -> bool:
    """Whether a gate file isn't as it was, and no new comment in it says why."""
    if now is None:
        return True
    if name.endswith("pyproject.toml"):
        changed = _tools(was) != _tools(now)
    else:
        changed = was.replace(b"\r\n", b"\n") != now.replace(b"\r\n", b"\n")
    return changed and not _reasons(now) - _reasons(was)


def _changed_gates(code: Path, since: str) -> Iterator[str]:
    """The gate files that were changed without a word why: a later step may need a setting (a package without types), and
    says so in a comment beside it. They are compared with what the work got (as at `since`, else as the first commit after
    it that added them), and with the last commit, so that one step's reason isn't the next one's too. One that no commit
    holds yet is new, and nothing to compare with."""
    commits = "HEAD" if since == EMPTY_TREE else f"{since}..HEAD"
    touched = _git(code, "log", "-z", "--format=", "--name-only", "--no-renames", commits, "--").split("\0")
    for name in sorted({*_status(code, since), *(n.strip("\n") for n in touched)}):
        if not _GATE_FILE.search(name) or _linked(code, name):
            continue
        if _git(code, "ls-tree", "--name-only", since, "--", f":(literal){name}"):
            first = since
        else:
            added = _git(code, "log", "--format=%H", "--diff-filter=A", commits, "--", f":(literal){name}").split()
            if not added:
                continue
            first = added[-1]
        now = (code / name).read_bytes() if (code / name).is_file() else None
        held = {first, "HEAD"} if _git(code, "ls-tree", "--name-only", "HEAD", "--", f":(literal){name}") else {first}
        if any(_loosened(name, history.output(code, "show", f"{commit}:{name}"), now) for commit in held):
            yield name


def silenced(code: Path, since: str, *, lock_gates: bool = False) -> Gate:
    """What is skipped or silenced without a reason in the lines added since `since`. `lock_gates`: a step is done, so a
    gate file that was changed without a reason fails too."""
    found: list[str] = []
    try:
        for file in _added(code, since):
            rule = next((r for ends, r in _LANGUAGES.items() if file.name.casefold().endswith(ends)), None)
            if rule:
                found += [f"{file.name}:{n}: {why}" for n, _ in file.added for why in rule(file.lines, n - 1)]
        if lock_gates:
            found += [f"{name}: changed without a comment that says why" for name in _changed_gates(code, since)]
    except OSError as err:
        return _unread(SILENCED, err)
    return _findings(SILENCED, found, "something is skipped, silenced or changed in a gate file without a reason")


# ---- the privacy gate --------------------------------------------------------------------------------------

# the two of tests\test_privacy.py, without its lists of allowed addresses and names
USER_PATH = re.compile(r"(?:(?<![A-Za-z])[A-Za-z]:[\\/]+|/mnt/[A-Za-z]/|(?<![A-Za-z0-9_])/[A-Za-z]/)"
                       r"Users[\\/]+([^\\/\s\"'`,;)\]>]*)", re.IGNORECASE)
# (a match starts where its run of characters starts, or a long line, as an embedded blob, takes minutes)
EMAIL = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})(?![A-Za-z0-9-])")
_KEYS = (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----"),
         re.compile(r"(?<![A-Za-z0-9])(?:AKIA[0-9A-Z]{16}|AIza[\w-]{30,}|ghp_[A-Za-z0-9]{30,}|github_pat_\w{20,}"
                    r"|sk-[\w-]{20,}|xoxb-[A-Za-z0-9-]{10,})"),
         re.compile(r"eyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]{8,}"))
# a value that looks drawn by lot (a digit, a small and a capital letter), so not `STORAGE_KEY = "my-app-settings-v1"`
_ASSIGNED = re.compile(r"""(?i:key|token|secret|password)(?![a-z])\w*["'\]]?\s*(?::\s*[\w.\[\]]+\s*)?(?:=>|:=|[=:])"""
                       r"""\s*(["'`])((?=[^"'`]*\d)(?=[^"'`]*[a-z])(?=[^"'`]*[A-Z])[^\s"'`]{16,})\1""")
_PLACEHOLDER = re.compile(r"example|your|xxx|<|\$|\{|test", re.IGNORECASE)
_MADE_UP = re.compile(r"(?:^|\.)example\.(?:com|org|net)$|\.(?:example|test|invalid)$", re.IGNORECASE)     # nobody's address


def _home_name() -> str:
    """The name of the Windows user folder."""
    return Path(os.environ.get("USERPROFILE") or "").name


def _git_identity() -> list[str]:
    """git's own `user.name` and `user.email` on this PC."""
    found: list[str] = []
    for key in ("user.name", "user.email"):
        try:
            done = subprocess.run(["git", "config", "--global", "--get", key], capture_output=True, timeout=30,
                                  stdin=subprocess.DEVNULL, creationflags=history.NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            continue
        found.append(done.stdout.decode("utf-8", errors="replace").strip())
    return found


def names(ctx: Context) -> list[str]:
    """What the privacy gate looks for: the Windows user folder's name, git's name and address, and `[privacy] names`;
    those of 3 letters or more."""
    table = ctx.config.get("privacy")
    more = table.get("names") if isinstance(table, Mapping) else None
    found = [_home_name(), *_git_identity(), *(more if isinstance(more, list) else [])]
    return list(dict.fromkeys(n.strip() for n in found if isinstance(n, str) and len(n.strip()) >= 3))


def _hidden(text: str, named: re.Pattern[str]) -> Iterator[tuple[str, tuple[int, int]]]:
    """(kind, where) for each thing in the text that must not be in an app."""
    for found in USER_PATH.finditer(text):
        if found[1] and found[1][0] not in "<%${":          # a placeholder or a variable is no folder
            yield "a user folder", found.span()
    for found in EMAIL.finditer(text):
        if not _MADE_UP.search(found[1]):
            yield "an email address", found.span()
    for found in named.finditer(text):
        yield "a private word", found.span()
    for pattern in _KEYS:
        for found in pattern.finditer(text):
            yield "a key or secret", found.span()
    for found in _ASSIGNED.finditer(text):
        if not _PLACEHOLDER.search(found[2]):
            yield "a key or secret", found.span(2)


def privacy(ctx: Context, code: Path, since: str) -> Gate:
    """What looks private in the lines added since `since` and in the names of the files. It is noted, for the report:
    the app stays on the user's PC, and their name or address in it may be just what they asked for."""
    words = "|".join(re.escape(n) for n in names(ctx)) or "(?!)"
    named = re.compile(rf"(?<![^\W_])(?:{words})(?![^\W_])", re.IGNORECASE)       # whole words
    found: list[str] = []
    try:
        for file in _added(code, since):
            in_name = sorted(_hidden(file.name, named), key=lambda f: f[1], reverse=True)
            shown = file.name
            for _, (start, end) in in_name:                      # the finding must not hold it either
                shown = shown[:start] + "\u2026" + shown[end:]
            found += [f"{shown}: {kind} in the file's name" for kind in dict.fromkeys(k for k, _ in in_name)]
            for n, line in file.added:
                found += [f"{shown}:{n}: {kind}" for kind in dict.fromkeys(k for k, _ in _hidden(line, named))]
    except OSError as err:
        return _unread(PRIVACY, err)
    found.sort(key=lambda line: ": a key or secret" not in line)     # the list is cut off: these stay
    return _findings(PRIVACY, found, "a name, an address, a folder of yours or a key is in what was added", "noted")


# ---- all of them -------------------------------------------------------------------------------------------

def since_of(item: Mapping[str, Any]) -> str:
    """Where the scans start: the work's baseline; for work from v1 without one, its base commit or no files at all."""
    for value in (item.get("baseline"), item.get("base_commit") if item.get("kind") == "repo" else None):
        if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40,64}", value):
            return value
    return EMPTY_TREE


def run_all(ctx: Context, work: work_store.Work, *, before: int | None, removed: int = 0,
            bash: Bash = wsl.bash, step: int | None = None) -> Verdict:
    """E60: every gate of the work, each once. `before` and `removed`: see `tests`; `step`: see `acceptance.gate`."""
    plan = files.read_text(work.dir / "PLAN.md")
    facts = plans.facts(plan or "")
    if plan is None:
        return Verdict((Gate("the plan", "failed", "there is no PLAN.md"),))
    code = work_store.workdir(work.dir, work.item)
    try:
        commands = rules.effective(ctx, work.app, work.id).values["commands"]
        env = form.prepare(work.dir, code, form.of(work)) if commands else ""
    except (phases.CantStart, rules.RulesUnreadable) as err:
        return Verdict((Gate("the environment", "broken", str(err)),))

    since = since_of(work.item)
    done = bool(work.progress and any(s.done for s in work.progress.steps))
    gates = [silenced(code, since, lock_gates=done), privacy(ctx, code, since)]
    if Verdict(tuple(gates)).broken:
        return Verdict(tuple(gates))
    if not commands:
        gates.append(Gate(TESTS, "noted", "this app's rules allow no commands, so its tests weren't run"))
        return Verdict(tuple(gates))
    if not facts.test:                              # a plan from v1; a new one can't leave it out (`plans.problems`)
        gates.append(Gate(TESTS, "noted", "PLAN.md names no test command, so no tests were run"))
        return Verdict(tuple(gates))

    seconds = limit(ctx.config)

    def in_box(command: str) -> Ran:
        return run(ctx.config, code, command, seconds=seconds, env_file=env, bash=bash)

    gate, passed = tests(in_box(facts.test), before, removed)
    gates.append(gate)
    if gate.state != "broken":
        gates.append(checker(facts, in_box(facts.checker) if facts.checker else None))
    if not Verdict(tuple(gates)).broken:
        from . import acceptance, starts                    # they use this module
        if tried := acceptance.gate(ctx, work, facts, in_box, step):
            gates.append(tried)
        if not Verdict(tuple(gates)).broken:
            gates += starts.start_gates(ctx, work, facts, in_box, env_file=env, bash=bash)
    return Verdict(tuple(gates), passed)


# ---- a run that the gates judge ----------------------------------------------------------------------------

BROKEN = "gates_broken"        # in item.json: the gates couldn't judge the last run


def ready(ctx: Context, work: work_store.Work) -> bool:
    """In such a run's setup. When the gates couldn't judge the last one, they are asked first, on the code as it is:
    CantStart while they still can't, so that no run is made for nothing (RECIPE 4.4). True when they were asked and could:
    what goes wrong after this run is then the run's own doing."""
    if not work.item.get(BROKEN):
        return False
    why = run_all(ctx, work, before=None).broken
    reads.note_made(ctx, work.app, work.id, work.dir)          # a data file that the tests wrote stops no later run
    if why:
        raise phases.CantStart(why)
    return True


def note(ctx: Context, work: work_store.Work, green: Verdict | None, broken: bool) -> None:
    """After such a run, in `item.json`: of a `green` one how many tests passed and what was only noted, for the report;
    whether the gates couldn't judge; the data files that the run or its tests made. The caller holds the journal's lock
    and the work's."""
    item = work_store.load_item(work.dir) or {}
    new = {key: value for key, value in item.items() if key != BROKEN}
    if broken:
        new[BROKEN] = True
    if green is not None:
        new["noted"] = [f"{g.name}: {line}" for g in green.gates if g.state == "noted"
                        for line in (g.why, *g.out.splitlines()) if line.strip()]
        if green.passed is not None:
            new["passed"] = green.passed
    if made := reads.made_now(ctx, work.app, work.dir):
        new["made"] = made
    if new != item:
        work_store.save_item(work.dir, new)
