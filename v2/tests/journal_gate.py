"""A gate (RECIPE 21.3): a file the journal follows is written only under the journal's lock.

`support` switches it on for every test. A write between an action's last word and its hash would look like the action's own,
and Take it back would then wipe it out without a word (G5's group check, M5 and M7). So while the tests run:
- a write or a delete of such a file by the program, in a thread that doesn't hold the journal's lock, fails the test;
- an action that names a file `FOLLOWED` doesn't know fails it too, so the list can't fall behind.
What was seen is said again when the test ends, since the program may catch the error on its way.

What a test writes itself, also by calling `store` directly, is its own setup and counts for nothing. An exception stands in
`UNDER_THE_LOCK` or `APART` with its reason; a step doesn't add one by itself, it goes to the conductor (RECIPE 5.3)."""
from __future__ import annotations

import contextlib
import inspect
import os
import re
import shutil
import sys
import threading
import unittest
from pathlib import Path

from thinkerer.store import files, journal

PROGRAM = os.path.normcase(str(Path(files.__file__).resolve().parents[1])) + os.sep
STORE = PROGRAM + "store" + os.sep
LOCK = ("state", "locks", "journal.lock")

# what actions name, below the data folder; a timeline has a way of its own (`Action.appended`)
FOLLOWED = re.compile(r"ideas/(?:inbox\.(?:md|json)|shelf\.md|about-me\.md|known\.json|(?:proposals|wishes|attachments)/.+)"
                      r"|projects/[^/]+/.+|projects\.toml|state/(?:shelf|learn)\.json", re.IGNORECASE)
# a build's own files, below the folder of its work: no action names one, and runs write them all the time (G6's check, S1)
BUILT = re.compile(r"projects/[^/]+/work/[^/]+/(?:app|repo|\.build-env|\.build-cache|\.trial|\.check|\.tries)/.+", re.IGNORECASE)
TIMELINE = re.compile(r"(?:^|/)(?:timeline\.jsonl|timelines/[^/]+)$", re.IGNORECASE)

# functions whose caller holds the lock: a test may call them by themselves, the program may not
UNDER_THE_LOCK: dict[str, str] = {
    "flows.about_me.put": "a kept note and the taste run hold it",
    "flows.checks.checked": "a check's settle holds it, and the work's (its docstring asks for it)",
    "flows.checks.take_questions": "the same settle",
    "flows.form.settle": "step 42's settle of a form run holds it, and the work's (its docstring asks for it)",
    "flows.guide.agreed": "a settle holds it, and the work's (its docstring asks for it)",
    "flows.reads.start_strict": "the action that makes a strict app holds it",
    "flows.rules.change": "a card's Apply holds it; so must the page's own action (step 68)",
    "flows.rules.reset": "the same page action as change",
    "flows.shelf.add": "its docstring asks for it",
    "flows.wishes._save": "every caller in the module holds it",
    "flows.work_runs.written": "a settle holds it, and the work's (its docstring asks for it)",
    "engine.queue.set_idea_choice": "the page's action holds it (step 70)",
}
# writes that need no lock: "module.function" -> why
APART: dict[str, str] = {
    **{f"engine.bases.{name}": "a shared start's name and pings in item.json: one that is lost is made again, and one whose "
                               "conversation is gone isn't used" for name in ("step_base", "settle_base", "warm_base", "_drop")},
    "store.files.set_aside": "a file nobody can read is moved away whole",
    "engine.queue._record_skip": "that a check was skipped, in item.json: lost, the next pass says it again",
    "migrate.copy_data.run": "a new copy of the data folder, which nobody works in yet",
    "flows.learn.sum_use": "the sum of an app's use log, made again from the log each week",
}

_held = threading.local()
_off = threading.local()
_seen: list[str] = []
_real: dict[str, object] = {}


def _depth() -> dict[str, int]:
    if not hasattr(_held, "locks"):
        _held.locks = {}
    return _held.locks


@contextlib.contextmanager
def _lock(path, **given):
    with _real["lock"](path, **given) as token:
        key = os.path.normcase(str(Path(path)))
        locks = _depth()
        locks[key] = locks.get(key, 0) + 1
        try:
            yield token
        finally:
            locks[key] -= 1


def _callers() -> list[str]:
    """The program's functions from the write outward ("flows.shelf.add"), up to the first that isn't the program's."""
    out = []
    frame = sys._getframe(2)
    while frame is not None:
        name = os.path.normcase(frame.f_code.co_filename)
        if name.startswith(PROGRAM):
            module = name[len(PROGRAM):].removesuffix(".py").replace(os.sep, ".")
            out.append(f"{module}.{frame.f_code.co_qualname}")
        elif os.path.basename(name) not in ("journal_gate.py", "contextlib.py", "mock.py"):
            break
        frame = frame.f_back
    return out


def _followed(path) -> Path | None:
    """The data folder a followed file is in, or None. The journal's own copies (`state\\actions\\<id>\\before\\`) look like one."""
    parts = Path(path).parts
    for n in range(len(parts) - 1, 0, -1):
        if parts[max(0, n - 4):n][:2] == ("state", "actions"):
            continue
        rel = "/".join(parts[n:])
        if FOLLOWED.fullmatch(rel) and not TIMELINE.search(rel) and not BUILT.fullmatch(rel) and Path(*parts[:n], "state").is_dir():
            return Path(*parts[:n])
    return None


def _fail(why: str) -> None:
    _seen.append(why)
    raise AssertionError(why)


@contextlib.contextmanager
def not_watched():
    """For a test that takes the journal's lock away on purpose, in its own thread; it says why beside it."""
    before, _off.now = getattr(_off, "now", False), True
    try:
        yield
    finally:
        _off.now = before


def _look(path) -> None:
    root = None if getattr(_off, "now", False) else _followed(path)
    if root is None or _depth().get(os.path.normcase(str(root.joinpath(*LOCK)))):
        return
    callers = _callers()
    outside = [c for c in callers if not c.startswith("store.")]
    if not outside or outside[-1] in UNDER_THE_LOCK or any(c in APART for c in callers):
        return
    _fail(f"{Path(path).name} is followed by the journal, and was written without its lock by " + " < ".join(callers))


def _guarded(name, places, module=files):
    real = getattr(module, name)
    _real[name] = real
    shape = inspect.signature(real)

    def write(*args, **given):
        said = list(shape.bind(*args, **given).arguments.values())
        for place in places:
            _look(said[place])
        return real(*args, **given)

    write.__name__ = name
    write.__dict__.update(real.__dict__)                    # `shutil.rmtree` carries a flag of its own
    setattr(module, name, write)


def _action(ctx, kind, label, paths, **given):
    for path in paths:
        rel = journal._rel(ctx, path)
        if not (FOLLOWED.fullmatch(rel) or FOLLOWED.fullmatch(rel + "/x")) and _callers():
            _fail(f"an action names {rel}, which the gate's list FOLLOWED doesn't know")
    return _real["action"](ctx, kind, label, paths, **given)


def _run(test, result=None):
    """A test's own run; what the gate saw meanwhile fails it, whoever caught the error."""
    del _seen[:]
    out = _real["run"](test, result)
    found = result if result is not None else out
    if _seen and found is not None and not any(test is t for t, _why in [*found.failures, *found.errors]):
        try:
            raise AssertionError("\n".join(dict.fromkeys(_seen)))
        except AssertionError:
            found.addFailure(test, sys.exc_info())
    return out


def install() -> None:
    """Once, from `support`: before any test runs."""
    if _real:
        return
    _real.update(lock=files.lock, action=journal.action, run=unittest.TestCase.run)
    unittest.TestCase.run = _run
    files.lock = _lock
    journal.action = _action
    for name, places in (("write_bytes", (0,)), ("append_line", (0,)), ("unlink", (0,)), ("rename", (0, 1))):
        _guarded(name, places)
    for name, places in (("copy2", (1,)), ("copytree", (1,)), ("rmtree", (0,))):
        _guarded(name, places, shutil)
