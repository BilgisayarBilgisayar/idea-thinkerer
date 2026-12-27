"""Every test of v2, several processes at a time: `python v2\\tests\\run_all.py [workers]` (P29 of the process log).

`python -m unittest` runs the same tests one after another in minutes, and its last lines can hide whether they passed.
Names after the workers run only the parts that start with them, and the last line says PART: that is no run before a commit.
Here a file is one part, a slow file one part for each class, and a slow class several. The number of tests that ran is
compared with what the loader finds, so a part that was lost is a failure. Exit code 0 only when every test ran and none failed.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
import unittest
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TESTS = Path(__file__).resolve().parent
REPO = TESTS.parents[1]
BY_CLASS = ("test_journal", "test_agy", "test_claude", "test_copy_data", "test_history", "test_reply", "test_trigger",
            "test_gates", "test_approval", "test_group_checks", "test_proposal", "test_guide", "test_privacy_switches")
IN_PARTS = {"test_journal.TakeBackTests": 4, "test_journal.G2Fixes": 2, "test_claude.Process": 3, "test_history.CommitTests": 3,
            "test_group_checks.FixRuns": 5}
WORKERS = max(2, min(8, (os.cpu_count() or 4) // 2))       # half the processors, so that the PC stays usable
SKIPPED = "unittest.loader.ModuleSkipped."                 # how the loader names a file that skips itself
LONGEST = 300                                              # seconds a part may take


def ids(suite: unittest.TestSuite) -> Iterator[str]:
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from ids(test)
        else:
            yield test.id()


def parts(found: list[str]) -> dict[str, list[str]]:
    """The parts, by name: what one process is given to run. The slow ones come first, so none of them ends up last."""
    out: dict[str, list[str]] = {}
    seen: dict[str, int] = {}
    for test in found:
        if test.startswith(SKIPPED):                       # skipped as a whole when it was imported: nothing to run
            continue
        module, _, rest = test.partition(".")
        if module == "acceptance":                         # a folder of test files
            module, rest = f"acceptance.{rest.partition('.')[0]}", rest.partition(".")[2]
        if module == "unittest":                           # a file that can't be imported: the loader's own failing test
            module, rest = rest.rsplit(".", 1)[-1], ""
        name = f"{module}.{rest.rpartition('.')[0]}" if module in BY_CLASS and rest else module
        if name in IN_PARTS:
            seen[name] = seen.get(name, -1) + 1
            name = f"{name} {seen[name] % IN_PARTS[name] + 1}"
        out.setdefault(name, []).append(test if rest else module)
    return dict(sorted(out.items(), key=lambda part: (part[0].partition(".")[0] not in BY_CLASS, " " not in part[0], -len(part[1]))))


def run(name: str, tests: list[str]) -> tuple[str, int, int, float, str]:
    """(the part, tests that ran, tests skipped, seconds, what went wrong: "" when nothing did)."""
    began = time.monotonic()
    given = sorted(set(tests)) if " " in name else [name]
    try:
        done = subprocess.run([sys.executable, "-m", "unittest", *given], cwd=REPO, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=LONGEST, env={**os.environ, "PYTHONPATH": str(TESTS)})
        said, bad = done.stderr, done.returncode != 0
    except subprocess.TimeoutExpired:
        said, bad = f"stopped after {LONGEST} seconds", True
    ran, skipped = re.search(r"^Ran (\d+) test", said, re.M), re.search(r"skipped=(\d+)", said)
    return name, int(ran[1]) if ran else 0, int(skipped[1]) if skipped else 0, time.monotonic() - began, said[-3000:] if bad else ""


def main() -> int:
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else WORKERS
    began = time.monotonic()
    sys.path.insert(0, str(TESTS))
    found = list(ids(unittest.defaultTestLoader.discover(str(TESTS))))
    only = tuple(sys.argv[2:])
    todo = {name: tests for name, tests in parts(found).items() if name.startswith(only or "")}
    if only:
        found = [test for test in found if not test.startswith(SKIPPED) and test.startswith(tuple(p.partition(" ")[0] for p in todo))]
    with ThreadPoolExecutor(workers) as pool:
        done = list(pool.map(lambda part: run(*part), todo.items()))
    failed = [d for d in done if d[4]]
    waiting = sum(test.startswith(SKIPPED) for test in found)
    ran = sum(d[1] for d in done) + waiting
    for name, *_, said in failed:
        print("=" * 20, name, "\n" + said)
    slowest = ", ".join(f"{d[0]} {d[3]:.0f} s" for d in sorted(done, key=lambda d: -d[3])[:4])
    print(f"slowest: {slowest}")
    print(f"{'FAILED' if failed or ran != len(found) else 'PART' if only else 'OK'}: {ran} of {len(found)} tests ran, {sum(d[2] for d in done) + waiting} skipped, "
          f"{len(failed)} of {len(done)} parts failed, {time.monotonic() - began:.0f} s")
    return 1 if failed or ran != len(found) else 0


if __name__ == "__main__":
    raise SystemExit(main())
