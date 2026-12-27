"""The pass, first part: engine\\trigger.py (G3 brief, step 27). v1's lost-run, prune-logs and lock tests, the decisions of
a pass with fakes (held lock, offline, PAUSE, nothing to do, a probe that merges its reading), an upkeep that raises, and the
environment check with its 24-hour alert.

Nothing real starts: every outside thing a pass reaches (the internet, the user's activity, the probe, Ubuntu, `claude.exe`,
agy) is a fake of `trigger.World`. File times are real times; the pass itself uses the injected clock.
"""
import support  # noqa: F401

import argparse
import contextlib
import io
import json
import os
import subprocess
import sys
import time
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import queue, trigger, usage
from thinkerer.engine.decide import Decision, Task
from thinkerer.engine.phases import EveryRun, Phase, Registry, RunResult, RunSetup, RunSpec, Settled
from thinkerer.engine.usage import Reading, Window
from thinkerer.store import files, runs, state
from thinkerer.store import work as work_store

NOW = support.NOW
DAY = 24 * 3600


def context(root: Path, settings: dict[str, Any] | None = None) -> Context:
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings=settings or {},
                   projects={}, clock=support.fixed_clock())


def args(**kw: Any) -> argparse.Namespace:
    base: dict[str, Any] = dict(dry_run=False, force=False, only=None, target=None, soon=None, status=False)
    base.update(kw)
    return argparse.Namespace(**base)


def never(*_a: Any, **_k: Any) -> Any:
    raise AssertionError("the outside world was reached")


def world(**kw: Any) -> trigger.World:
    """A World where every outside thing is a fake: online, the user away, no probe, Ubuntu ready, both programs there."""
    base: dict[str, Any] = dict(online=lambda: True, last_activity=lambda ctx: None, probe=never, claude_run=never,
                                agy_run=never, gemini_read=lambda: None,
                                ubuntu=lambda ctx, now: {"ready": True, "why": ""},
                                find_claude=lambda: Path("C:\\claude.exe"), find_agy=lambda: "C:\\agy.exe",
                                heartbeat_problem=lambda ctx: None, spawn=never)
    base.update(kw)
    return trigger.World(**base)


def reading(five: float = 10.0, left: float = 1800.0, seven: float = 1.0, week_left: float = 3.5 * DAY,
            at: float = NOW - 60, source: str = "chat") -> Reading:
    """A window 30 minutes from its reset (inside the spend zone), far below the pace line."""
    return Reading(Window(five, NOW + left), Window(seven, NOW + week_left), at, source)


def dead_pid() -> int:
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def decisions_log(ctx: Context) -> list[str]:
    log = ctx.logs / time.strftime("%Y-%m-%d", time.localtime(NOW)) / "decisions.log"
    if not log.exists():
        return []
    stamp = time.strftime("%H:%M:%S", time.localtime(NOW))
    lines = log.read_text(encoding="utf-8").splitlines()
    assert all(line.startswith(stamp + " ") for line in lines), lines
    return [line[len(stamp) + 1:] for line in lines]


def silent(fn: Any, *a: Any, **k: Any) -> Any:
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **k)


class Source:
    name = "fake"

    def __init__(self, tasks: list[Task] | Exception) -> None:
        self._tasks = tasks

    def tasks(self, ctx: Context, cfg: Any, now: float) -> list[Task]:
        if isinstance(self._tasks, Exception):
            raise self._tasks
        return list(self._tasks)


def spec(**kw: Any) -> RunSpec:
    base: dict[str, Any] = dict(kind="execute", prompt="p", cwd=Path("C:\\w"), tools=["Read"], model="sonnet",
                                effort=None, writable=[], wrap_up_writable=[], wrap_up_message="w")
    base.update(kw)
    return RunSpec(**base)


class Fixture(unittest.TestCase):
    def setUp(self) -> None:
        cm = support.temp_root()
        self.root = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.ctx = context(self.root)


# ---- the decisions log -----------------------------------------------------------------------------------

class DecisionsLog(Fixture):
    def test_a_line_is_v1s_format(self) -> None:
        """S026's neighbour in v1: one line per decision, `<time> <action>: <reasons joined by "; ">`, and what a gate was
        bypassed in brackets; lines add to the day's log. (The shadow of SPEC 10 compares it; E48 uses it for a wait.)"""
        trigger.log_decision(self.ctx, Decision("skip", ["a", "b"], bypassed=["spend zone", "you are active"]), NOW)
        trigger.log_decision(self.ctx, Decision("probe", ["c"]), NOW)
        self.assertEqual(decisions_log(self.ctx), ["skip: a; b [bypassed: spend zone, you are active]", "probe: c"])

    def test_a_reason_with_a_line_break_stays_one_line(self) -> None:
        """E48: a task title or problem with a line break can't tear the log into two decisions."""
        trigger.log_decision(self.ctx, Decision("skip", ["first\r\nsecond\nthird"]), NOW)
        self.assertEqual(decisions_log(self.ctx), ["skip: first second third"])

    def test_a_log_that_cannot_be_written_never_stops_the_pass(self) -> None:
        """Z11: logging the held-lock skip must not raise, whatever is in the way."""
        day = self.ctx.logs / time.strftime("%Y-%m-%d", time.localtime(NOW))
        (day / "decisions.log").mkdir(parents=True)               # a folder where the file should be
        with self.assertLogs("thinkerer", "WARNING"):
            trigger.log_decision(self.ctx, Decision("skip", ["x"]), NOW)


# ---- S026 ------------------------------------------------------------------------------------------------

def make_link(link: Path, target: Path) -> bool:
    try:
        os.symlink(target, link, target_is_directory=True)
        return True
    except OSError:
        pass
    try:
        import _winapi  # type: ignore[import-not-found]
        _winapi.CreateJunction(str(target), str(link))
        return True
    except (ImportError, OSError, AttributeError):
        return False


class Prune(Fixture):
    def day(self, days_ago: float) -> str:
        name = time.strftime("%Y-%m-%d", time.localtime(NOW - days_ago * DAY))
        (self.ctx.logs / name).mkdir(parents=True, exist_ok=True)
        files.write_text(self.ctx.logs / name / "decisions.log", "x\n")
        return name

    def names(self) -> list[str]:
        return sorted(p.name for p in self.ctx.logs.iterdir())

    def test_prune_logs_keeps_recent_days(self) -> None:
        """S026: v1's test_prune_logs_keeps_recent_days: a dated log folder older than keep_logs_days goes with what is in
        it; today's, a recent one and one exactly keep_logs_days old stay, and a folder not named by date stays."""
        kept = [self.day(0), self.day(10), self.day(30)]
        self.day(31)
        self.day(400)
        (self.ctx.logs / "notes").mkdir()
        (self.ctx.logs / "2026-13-45").mkdir()                    # looks like a date, isn't one
        self.assertEqual(trigger.prune_logs(self.ctx, 30, NOW), 2)
        self.assertEqual(self.names(), sorted([*kept, "2026-13-45", "notes"]))

    def test_a_file_named_like_a_date_and_a_link_stay(self) -> None:
        """S026: only real folders go; a link is never followed or deleted."""
        old = time.strftime("%Y-%m-%d", time.localtime(NOW - 90 * DAY))
        self.ctx.logs.mkdir(parents=True)
        files.write_text(self.ctx.logs / "2020-01-01", "a file")
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        files.write_text(elsewhere / "keep.txt", "mine")
        if not make_link(self.ctx.logs / old, elsewhere):
            self.skipTest("this PC lets neither a symlink nor a junction be made: nothing to check")
        self.assertEqual(trigger.prune_logs(self.ctx, 30, NOW), 0)
        self.assertTrue((elsewhere / "keep.txt").exists())
        self.assertTrue((self.ctx.logs / "2020-01-01").is_file())
        self.assertEqual(self.names(), sorted([old, "2020-01-01"]))

    def test_a_number_that_is_no_number_of_days_deletes_nothing(self) -> None:
        """S026 (RECIPE 8.1): NaN, infinity, a bool, text and a negative number of days delete nothing."""
        self.day(400)
        for bad in (float("nan"), float("inf"), True, "30", -1, None, 1e300):
            self.assertEqual(trigger.prune_logs(self.ctx, bad, NOW), 0, bad)     # type: ignore[arg-type]
        self.assertEqual(len(self.names()), 1)

    def test_no_logs_folder_is_nothing_to_prune(self) -> None:
        """S026: the first pass of a new data folder has no logs yet."""
        self.assertEqual(trigger.prune_logs(self.ctx, 30, NOW), 0)

    def test_zero_days_keeps_only_today(self) -> None:
        """S026: `keep_logs_days = 0` keeps today's folder only."""
        today, yesterday = self.day(0), self.day(1)
        self.assertEqual(trigger.prune_logs(self.ctx, 0, NOW), 1)
        self.assertEqual(self.names(), [today])
        self.assertNotEqual(today, yesterday)


# ---- S030, Z22 -------------------------------------------------------------------------------------------

def current(**kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"pid": dead_pid(), "run_id": "20270113-120000-execute", "kind": "execute",
                            "title": "Demo: brief for steps 02-03", "app": "demo", "work": "w1", "phase": "brief",
                            "step": 2, "brief": "02-03-brief.md", "started": NOW - 4000, "cost_key": "brief",
                            "lane": "main"}
    base.update(kw)
    return base


class Lost(Fixture):
    PROGRESS = "State: ACTIVE\n- [ ] 02 b\n\n## Notes for the next run\n- none\n"

    def work(self) -> Path:
        folder = work_store.work_dir(self.ctx, "demo", "w1")
        (folder / "steps").mkdir(parents=True)
        work_store.save_item(folder, {"id": "w1", "app": "demo", "kind": "app", "stage": "build"})
        files.write_text(folder / "PROGRESS.md", self.PROGRESS)
        return folder

    def test_a_run_lost_to_a_power_cut_is_recorded_at_the_next_check(self) -> None:
        """S030: v1's test_a_run_lost_to_a_power_cut_is_recorded_at_the_next_check: the record ends at the log's last write,
        a half-written brief becomes its draft, the note and `last_run` are v1's, a live run is left alone, once."""
        folder = self.work()
        brief = work_store.brief_path(folder, 2, 3)
        files.write_text(brief, "half a brief")
        log = self.root / "run.jsonl"
        files.write_text(log, "{}\n")
        os.utime(log, (NOW - 100, NOW - 100))
        runs.write_current(self.ctx, "main", current(log=str(log)))
        runs.write_current(self.ctx, "reply", {"pid": os.getpid(), "run_id": "20270113-120100-reply", "kind": "reply",
                                              "title": "a reply", "started": NOW - 60, "lane": "reply"})
        got = trigger.recover_lost_runs(self.ctx, NOW)
        self.assertEqual([(r.stop, r.ok, r.ended, r.started, r.id) for r in got],
                         [(runs.LOST, False, NOW - 100, NOW - 4000, "20270113-120000-execute")])
        self.assertEqual([r["id"] for r in runs.load(self.ctx)], ["20270113-120000-execute"])
        self.assertIsNone(runs.read_current(self.ctx, "main"))
        self.assertIsNotNone(runs.read_current(self.ctx, "reply"))
        self.assertFalse(brief.exists())
        self.assertEqual(work_store.draft_path(brief).read_text(encoding="utf-8"), "half a brief")
        text = (folder / "PROGRESS.md").read_text(encoding="utf-8")
        self.assertIn("run 20270113-120000-execute stopped unexpectedly during brief (the PC shut down or lost power, "
                      "or the runner crashed). Check the files before continuing.", text)
        item = work_store.load_item(folder)
        assert item is not None
        self.assertEqual(item["last_run"], {"id": "20270113-120000-execute", "phase": "brief", "step": 2,
                                            "stop": runs.LOST, "ok": False, "at": NOW})
        self.assertEqual((item["id"], item["stage"]), ("w1", "build"))         # the rest of item.json stays
        self.assertEqual(trigger.recover_lost_runs(self.ctx, NOW), [])
        self.assertEqual(len(runs.load(self.ctx)), 1)

    def test_a_lost_run_without_a_log_ends_when_it_started(self) -> None:
        """S030: v1's `ended`: the log's time, else the start."""
        runs.write_current(self.ctx, "main", current(app=None, work=None, log=str(self.root / "gone.jsonl")))
        (got,) = trigger.recover_lost_runs(self.ctx, NOW)
        self.assertEqual((got.started, got.ended), (NOW - 4000, NOW - 4000))

    def test_a_base_or_a_warm_ping_writes_nothing_in_the_work(self) -> None:
        """S030: a lost base or warm run is recorded, but the work item gets no note and no last run."""
        folder = self.work()
        for kind in ("base", "warm"):
            runs.write_current(self.ctx, "main", current(kind=kind, phase=kind, cost_key=kind,
                                                         run_id=f"20270113-120000-{kind}"))
            (got,) = trigger.recover_lost_runs(self.ctx, NOW)
            self.assertEqual((got.kind, got.stop), (kind, runs.LOST))
        self.assertEqual((folder / "PROGRESS.md").read_text(encoding="utf-8"), self.PROGRESS)
        item = work_store.load_item(folder)
        assert item is not None
        self.assertNotIn("last_run", item)
        self.assertEqual(len(runs.load(self.ctx)), 2)

    def test_a_lost_run_that_is_not_on_a_work_item_is_just_recorded(self) -> None:
        """S030: a proposal, audit or map run has no work item: the record only."""
        runs.write_current(self.ctx, "main", current(kind="propose", app=None, work=None, phase=None, cost_key="propose",
                                                     run_id="20270113-120000-propose"))
        (got,) = trigger.recover_lost_runs(self.ctx, NOW)
        self.assertEqual((got.kind, got.stop, got.ok), ("propose", runs.LOST, False))
        self.assertEqual(len(runs.load(self.ctx)), 1)

    def test_a_work_folder_that_is_gone_is_just_recorded(self) -> None:
        """S030: an app or work named by the file that isn't there (or isn't a safe name) costs nothing."""
        for n, (app, work) in enumerate((("demo", "w1"), ("..", "x"), ("demo", "a\\b"))):
            runs.write_current(self.ctx, "main", current(app=app, work=work, run_id=f"20270113-12000{n}-execute"))
            self.assertEqual(len(trigger.recover_lost_runs(self.ctx, NOW)), 1, (app, work))

    def test_a_current_file_that_cannot_be_read_is_recorded_as_lost_too(self) -> None:
        """S030 (silent question 1): a broken file is removed and recorded, on its own lane; the second pass finds none."""
        files.write_text(runs.current_path(self.ctx, "main"), "{broken")
        files.write_text(runs.current_path(self.ctx, "reply"), "[1, 2]")
        got = trigger.recover_lost_runs(self.ctx, NOW)
        self.assertEqual(sorted(r.lane for r in got), ["main", "reply"])
        self.assertTrue(all(r.stop == runs.LOST for r in got))
        self.assertFalse(runs.current_path(self.ctx, "main").exists())
        self.assertFalse(runs.current_path(self.ctx, "reply").exists())
        self.assertEqual(len(runs.load(self.ctx)), 2)
        self.assertEqual(trigger.recover_lost_runs(self.ctx, NOW), [])

    def test_a_pid_that_is_no_process_counts_as_dead(self) -> None:
        """Z22: a missing, text, bool or non-positive `pid` is no live process (RECIPE 8.1)."""
        for n, pid in enumerate((None, "abc", True, 0, -5, 1.5)):
            runs.write_current(self.ctx, "main", current(pid=pid, app=None, work=None,
                                                         run_id=f"20270113-12000{n}-propose", kind="propose",
                                                         cost_key="propose"))
            self.assertEqual(len(trigger.recover_lost_runs(self.ctx, NOW)), 1, pid)

    def test_order_66_is_recovered_like_a_shutdown(self) -> None:
        """Z22: Order 66 kills every agent; what it leaves (a current file, a dead process) is the same case, and the
        reply lane's run too."""
        runs.write_current(self.ctx, "main", current(app=None, work=None, kind="propose", cost_key="propose",
                                                     run_id="20270113-120000-propose"))
        runs.write_current(self.ctx, "reply", current(kind="reply", app=None, work=None, cost_key="reply", lane="reply",
                                                      run_id="20270113-120100-reply"))
        got = trigger.recover_lost_runs(self.ctx, NOW)
        self.assertEqual(sorted((r.lane, r.kind) for r in got), [("main", "propose"), ("reply", "reply")])
        self.assertIsNone(runs.read_current(self.ctx, "reply"))

    def test_a_brief_name_that_leaves_the_steps_folder_changes_nothing(self) -> None:
        """S030 (silent question 2): `brief` is a name in `steps\\`; `..\\PROGRESS.md` isn't one, but the note is still made."""
        folder = self.work()
        runs.write_current(self.ctx, "main", current(brief="..\\PROGRESS.md"))
        self.assertEqual(len(trigger.recover_lost_runs(self.ctx, NOW)), 1)
        text = (folder / "PROGRESS.md").read_text(encoding="utf-8")
        self.assertIn("stopped unexpectedly during brief", text)
        self.assertIn("State: ACTIVE", text)

    def test_a_current_file_that_stays_is_recorded_once(self) -> None:
        """S030 (silent question 4): if the file couldn't be removed last time, the same lost run isn't recorded again."""
        runs.write_current(self.ctx, "main", current(app=None, work=None))
        trigger.recover_lost_runs(self.ctx, NOW)
        runs.write_current(self.ctx, "main", current(app=None, work=None))        # the file is back, as if never removed
        self.assertEqual(trigger.recover_lost_runs(self.ctx, NOW), [])
        self.assertEqual(len(runs.load(self.ctx)), 1)
        self.assertIsNone(runs.read_current(self.ctx, "main"))

    def test_a_file_that_cannot_be_removed_still_settles_the_work_once(self) -> None:
        """S030 (G3 check S6): when the lost run's file can't be removed, the work item still gets its note, its
        `last_run` and its draft brief that pass; the next pass removes the file and settles nothing twice."""
        folder = self.work()
        brief = work_store.brief_path(folder, 2, 3)
        files.write_text(brief, "half a brief")
        runs.write_current(self.ctx, "main", current())
        path = runs.current_path(self.ctx, "main")
        real = files.unlink

        def busy(target: Any, *a: Any, **k: Any) -> Any:
            if Path(target) == path:
                raise PermissionError("in use")
            return real(target, *a, **k)

        with mock.patch.object(files, "unlink", busy), self.assertLogs("thinkerer", "WARNING"):
            trigger.recover_lost_runs(self.ctx, NOW)
        self.assertTrue(path.exists())
        self.assertEqual(work_store.draft_path(brief).read_text(encoding="utf-8"), "half a brief")
        item = work_store.load_item(folder)
        assert item is not None
        self.assertEqual(item["last_run"]["stop"], runs.LOST)
        self.assertEqual(trigger.recover_lost_runs(self.ctx, NOW), [])
        self.assertFalse(path.exists())
        self.assertEqual((folder / "PROGRESS.md").read_text(encoding="utf-8").count("stopped unexpectedly"), 1)
        self.assertEqual(len(runs.load(self.ctx)), 1)

    def test_a_brief_run_made_by_build_spec_is_settled_when_lost(self) -> None:
        """S030, S034 (G3 check M7): the current file a brief run writes (its spec's `meta`, as `claude.run` and `agy.run`
        write it) names the brief, so a brief run lost halfway has its half-written brief turned into the draft."""
        from thinkerer.engine import phases
        folder = self.work()
        brief = work_store.brief_path(folder, 2, 3)
        files.write_text(brief, "half a brief")
        phase = make_phase(name="brief", cost_key="brief",
                           setup=lambda ctx, task: RunSetup(cwd=folder, tools=["Read"], work_dir=folder,
                                                            workdir=folder / "app"))
        task = Task("execute", "Demo: brief for steps 02-03", 5.0, app="demo", work="w1", phase="brief", step=2,
                    data={"brief": brief.name})
        sp = phases.build_spec(self.ctx, phase, task, failures=0)
        runs.write_current(self.ctx, "main", {"cost_key": sp.kind, **sp.meta, "run_id": "20270113-120000-execute",
                                              "kind": sp.kind, "pid": dead_pid(), "started": NOW - 60, "lane": "main"})
        self.assertEqual(len(trigger.recover_lost_runs(self.ctx, NOW)), 1)
        self.assertFalse(brief.exists())
        self.assertEqual(work_store.draft_path(brief).read_text(encoding="utf-8"), "half a brief")

    def test_a_broken_runs_file_is_set_aside_not_overwritten(self) -> None:
        """S030 (G2's rule): when runs.json can't be read, it is kept aside and the lost run starts a new list."""
        files.write_text(runs.runs_path(self.ctx), "{not a list")
        runs.write_current(self.ctx, "main", current(app=None, work=None))
        self.assertEqual(len(trigger.recover_lost_runs(self.ctx, NOW)), 1)
        self.assertEqual(len(list(self.ctx.state.glob("runs.json.broken-*"))), 1)
        self.assertEqual(len(runs.load(self.ctx)), 1)


# ---- E48 -------------------------------------------------------------------------------------------------

class Environment(Fixture):
    def check(self, sp: RunSpec, player: str = "claude", hooks: trigger.Hooks | None = None, **fakes: Any) -> str | None:
        return trigger.check_environment(self.ctx, sp, player, hooks or trigger.Hooks(), world(**fakes), NOW)

    def test_the_first_problem_before_a_run(self) -> None:
        """E48: Ubuntu not ready, no claude.exe, no agy, then the flows' own checks; the first problem wins, none is None."""
        self.assertIsNone(self.check(spec()))
        self.assertIsNone(self.check(spec(ubuntu=True), find_claude=lambda: None))        # Ubuntu runs need no claude.exe
        self.assertEqual(self.check(spec(ubuntu=True), ubuntu=lambda c, n: {"ready": False, "why": "Ubuntu didn't start"}),
                         "Ubuntu isn't ready: Ubuntu didn't start")
        self.assertEqual(self.check(spec(), find_claude=lambda: None), "No claude.exe found under .vscode\\extensions")
        self.assertEqual(self.check(spec(), "gemini", find_agy=lambda: None), "agy isn't installed")
        self.assertEqual(self.check(spec(), "agy_claude", find_agy=lambda: None), "agy isn't installed")
        self.assertIsNone(self.check(spec(), "gemini", find_claude=lambda: None))           # agy runs need no claude.exe
        first = trigger.Hooks(env_checks=[lambda c, s: None, lambda c, s: "the emulator isn't running",
                                          lambda c, s: "never reached"])
        self.assertEqual(self.check(spec(), hooks=first), "the emulator isn't running")
        both = self.check(spec(ubuntu=True), hooks=first, ubuntu=lambda c, n: {"ready": False, "why": ""})
        self.assertEqual(both, "Ubuntu isn't ready")                                  # no why: no dangling colon

    def test_an_agy_run_in_ubuntu_needs_no_windows_agy(self) -> None:
        """E48 (G3 check S4): an agy run in Ubuntu starts Ubuntu's agy, never Windows' agy.exe, so a missing agy.exe doesn't
        hold it back; Ubuntu not being ready still does."""
        with_agy = {"ready": True, "why": "", "agy": "/home/u/.local/bin/agy"}
        self.assertIsNone(self.check(spec(ubuntu=True), "gemini", find_agy=lambda: None, ubuntu=lambda c, n: with_agy))
        self.assertIsNone(self.check(spec(ubuntu=True), "agy_claude", find_agy=never, ubuntu=lambda c, n: with_agy))
        self.assertEqual(self.check(spec(ubuntu=True), "gemini", find_agy=lambda: None,
                                    ubuntu=lambda c, n: {"ready": False, "why": "x"}), "Ubuntu isn't ready: x")

    def test_an_agy_run_in_ubuntu_needs_ubuntus_agy(self) -> None:
        """E48 (G3 check S4): an agy run in Ubuntu starts `~/.local/bin/agy` there, so an Ubuntu whose check found no agy
        (or a check from before agy was looked for) holds the run back with "agy isn't installed in Ubuntu", a problem of
        its own check, kept a day like the others; a Claude run in the same Ubuntu doesn't need it."""
        for answer in ({"ready": True, "why": ""}, {"ready": True, "why": "", "agy": ""},
                       {"ready": True, "why": "", "agy": "agy"}, {"ready": True, "why": "", "agy": None}):
            got = self.check(spec(ubuntu=True), "gemini", ubuntu=lambda c, n, a=answer: a)   # type: ignore[misc]
            self.assertEqual(got, trigger.NO_UBUNTU_AGY, answer)
            self.assertIsNone(self.check(spec(ubuntu=True), "claude", ubuntu=lambda c, n, a=answer: a), answer)  # type: ignore[misc]
        self.assertEqual(trigger.NO_UBUNTU_AGY, "agy isn't installed in Ubuntu")
        task = Task("execute", "Demo: step 3", 5.0, app="demo", work="w1", player="gemini")
        trigger.environment_wait(self.ctx, Decision("run", [], task), spec(ubuntu=True), trigger.Hooks(),
                                 world(ubuntu=lambda c, n: {"ready": True, "why": ""}), NOW)
        saved = json.loads((self.ctx.state / trigger.ENV_CHECKS).read_text(encoding="utf-8"))
        self.assertEqual(saved[trigger.NO_UBUNTU_AGY]["check"], trigger.CHECK_UBUNTU_AGY)

    def test_ubuntu_must_say_ready_exactly(self) -> None:
        """E48: only `ready: True` is ready; anything else (missing, "yes", 1) is a problem."""
        for answer in ({}, {"ready": "yes"}, {"ready": 1}, {"ready": None}):
            got = self.check(spec(ubuntu=True), ubuntu=lambda c, n, a=answer: a)           # type: ignore[misc]
            self.assertTrue(got and got.startswith("Ubuntu isn't ready"), answer)

    def test_a_check_that_raises_is_a_problem_not_a_crash(self) -> None:
        """E48 (silent question 11): a flow's check that fails is reported by its error type, and the run waits."""
        def broken(ctx: Context, sp: RunSpec) -> str | None:
            raise KeyError("secret detail")

        with self.assertLogs("thinkerer", "ERROR"):
            got = self.check(spec(), hooks=trigger.Hooks(env_checks=[broken]))
        self.assertEqual(got, "an environment check failed (KeyError)")

    def test_the_sentences_of_a_waiting_decision(self) -> None:
        """E48: a problem means the run doesn't start: the decision's reasons get `<task title>: waits, <problem>`, the
        decision is logged and saved as a skip, and the problem is remembered; no problem returns None and clears."""
        task = Task("execute", "Demo: step 3 " + "x" * 80, 5.0, app="demo", work="w1")
        d = Decision("run", ["why it runs"], task, bypassed=["spend zone"])
        waiting = trigger.environment_wait(self.ctx, d, spec(), trigger.Hooks(), world(find_claude=lambda: None), NOW)
        assert waiting is not None
        self.assertEqual((waiting.action, waiting.task, waiting.bypassed), ("skip", None, ["spend zone"]))
        self.assertEqual(waiting.reasons, ["why it runs",
                                           "Demo: step 3 " + "x" * 47 + ": waits, No claude.exe found under .vscode\\extensions"])
        self.assertEqual(decisions_log(self.ctx), ["skip: " + "; ".join(waiting.reasons) + " [bypassed: spend zone]"])
        saved = state.last_decision(self.ctx)
        assert saved is not None
        self.assertEqual((saved["action"], saved["reasons"]), ("skip", waiting.reasons))
        self.assertEqual(list(json.loads((self.ctx.state / "env_checks.json").read_text(encoding="utf-8"))),
                         ["No claude.exe found under .vscode\\extensions"])
        self.assertIsNone(trigger.environment_wait(self.ctx, d, spec(), trigger.Hooks(), world(), NOW + 900))
        self.assertFalse((self.ctx.state / "env_checks.json").exists())
        self.assertEqual(len(decisions_log(self.ctx)), 1)                        # the pass that may run adds no wait

    def wait(self, sp: RunSpec, now: float, hooks: trigger.Hooks | None = None, **fakes: Any) -> Decision | None:
        task = Task("execute", "Demo: step 3", 5.0, app="demo", work="w1")
        return trigger.environment_wait(self.ctx, Decision("run", [], task), sp, hooks or trigger.Hooks(), world(**fakes), now)

    def test_a_run_that_doesnt_check_ubuntu_keeps_its_day(self) -> None:
        """E48 (G3 check M4, case 1): a Windows run that passes its own checks says nothing about Ubuntu: Ubuntu's problem
        keeps the time it was first seen, and after 24 hours it goes to Needs you although other runs went fine in between."""
        broken = {"ubuntu": lambda c, n: {"ready": False, "why": "login expired"}}
        self.assertIsNotNone(self.wait(spec(ubuntu=True), NOW, **broken))
        for later in (900, 3600, 12 * 3600):
            self.assertIsNone(self.wait(spec(), NOW + later, **broken))          # a Windows run starts
        self.assertIsNotNone(self.wait(spec(ubuntu=True), NOW + DAY, **broken))
        (alert,) = state.alerts(self.ctx)
        self.assertTrue(alert.endswith("Ubuntu isn't ready: login expired (for a day now)"), alert)
        self.assertIsNone(self.wait(spec(ubuntu=True), NOW + DAY + 900))         # Ubuntu passes its check: cleared
        self.assertFalse((self.ctx.state / "env_checks.json").exists())

    def test_two_broken_environments_keep_their_own_days(self) -> None:
        """E48 (G3 check M4, case 2): an Android build waiting for the emulator and an Ubuntu build waiting for Ubuntu take
        turns; each problem keeps its own first time, and each goes to Needs you after its 24 hours."""
        emulator = trigger.Hooks(env_checks=[lambda c, s: None if s.ubuntu else "the emulator isn't running"])
        broken = {"ubuntu": lambda c, n: {"ready": False, "why": "login expired"}}
        for at in (0, 900, 6 * 3600, DAY - 900):
            self.assertIsNotNone(self.wait(spec(), NOW + at, emulator, **broken))
            self.assertIsNotNone(self.wait(spec(ubuntu=True), NOW + at + 1, emulator, **broken))
        self.assertEqual(state.alerts(self.ctx), [])
        self.wait(spec(), NOW + DAY, emulator, **broken)
        self.wait(spec(ubuntu=True), NOW + DAY + 1, emulator, **broken)
        self.assertEqual(len(state.alerts(self.ctx)), 2)
        texts = " | ".join(state.alerts(self.ctx))
        self.assertIn("the emulator isn't running (for a day now)", texts)
        self.assertIn("Ubuntu isn't ready: login expired (for a day now)", texts)


class NoteEnvironment(Fixture):
    PROBLEM = "agy isn't installed"

    def entries(self) -> Any:
        return json.loads((self.ctx.state / "env_checks.json").read_text(encoding="utf-8"))

    def test_a_problem_for_a_day_is_one_alert(self) -> None:
        """E48: state\\env_checks.json remembers when a problem was first seen; 24 hours make one alert, later passes add no
        more, a passing check clears it, and the next problem starts the day afresh."""
        trigger.note_environment(self.ctx, self.PROBLEM, NOW)
        self.assertEqual(self.entries(), {self.PROBLEM: {"first": NOW, "alerted": False}})
        trigger.note_environment(self.ctx, self.PROBLEM, NOW + DAY - 1)
        self.assertEqual(state.alerts(self.ctx), [])
        trigger.note_environment(self.ctx, self.PROBLEM, NOW + DAY)
        self.assertEqual(self.entries(), {self.PROBLEM: {"first": NOW, "alerted": True}})
        for later in (900, 3 * 3600, 50 * 3600):
            trigger.note_environment(self.ctx, self.PROBLEM, NOW + DAY + later)
        (alert,) = state.alerts(self.ctx)
        self.assertTrue(alert.endswith("agy isn't installed (for a day now)"), alert)
        trigger.note_environment(self.ctx, None, NOW + 3 * DAY)
        self.assertFalse((self.ctx.state / "env_checks.json").exists())
        trigger.note_environment(self.ctx, self.PROBLEM, NOW + 3 * DAY + 900)
        trigger.note_environment(self.ctx, self.PROBLEM, NOW + 4 * DAY + 899)
        self.assertEqual(len(state.alerts(self.ctx)), 1)
        trigger.note_environment(self.ctx, self.PROBLEM, NOW + 4 * DAY + 900)
        self.assertEqual(len(state.alerts(self.ctx)), 2)

    def test_clearing_when_nothing_is_remembered_is_fine(self) -> None:
        """E48: the check passes on a clean data folder: nothing to clear, nothing made."""
        trigger.note_environment(self.ctx, None, NOW)
        self.assertFalse((self.ctx.state / "env_checks.json").exists())

    def test_another_problem_starts_its_own_day(self) -> None:
        """E48 (G3 check M4 changed this test: it pinned "only the problem seen now is kept"): each problem keeps its own
        day, so another problem seen in between neither restarts it nor lends it its time; a problem cleared by its check
        passing (here, everything cleared) starts again at its new time."""
        trigger.note_environment(self.ctx, "Ubuntu isn't ready: x", NOW)
        trigger.note_environment(self.ctx, self.PROBLEM, NOW + DAY - 10)
        self.assertEqual(sorted(self.entries()), sorted(["Ubuntu isn't ready: x", self.PROBLEM]))
        trigger.note_environment(self.ctx, self.PROBLEM, NOW + DAY + 10)
        self.assertEqual(state.alerts(self.ctx), [])                      # a new day, not the first problem's
        trigger.note_environment(self.ctx, "Ubuntu isn't ready: x", NOW + DAY + 20)
        (alert,) = state.alerts(self.ctx)                                 # Ubuntu's day was never restarted
        self.assertTrue(alert.endswith("Ubuntu isn't ready: x (for a day now)"), alert)
        trigger.note_environment(self.ctx, None, NOW + DAY + 30)
        trigger.note_environment(self.ctx, "Ubuntu isn't ready: x", NOW + 2 * DAY)
        self.assertEqual(self.entries(), {"Ubuntu isn't ready: x": {"first": NOW + 2 * DAY, "alerted": False}})

    def test_a_check_that_passes_clears_only_its_own_problem(self) -> None:
        """E48 (G3 check M4): the problems are remembered with the check that found them; a check that passed clears its
        own, a check that finds a new problem drops its old one, and the others stay."""
        trigger.note_environment(self.ctx, "Ubuntu isn't ready: x", NOW, check="ubuntu")
        trigger.note_environment(self.ctx, self.PROBLEM, NOW + 1, check="agy", passed=["claude.exe"])
        self.assertEqual(sorted(self.entries()), sorted(["Ubuntu isn't ready: x", self.PROBLEM]))
        trigger.note_environment(self.ctx, None, NOW + 2, passed=["agy"])
        self.assertEqual(self.entries(), {"Ubuntu isn't ready: x": {"first": NOW, "alerted": False, "check": "ubuntu"}})
        trigger.note_environment(self.ctx, "Ubuntu isn't ready: y", NOW + 3, check="ubuntu")
        self.assertEqual(list(self.entries()), ["Ubuntu isn't ready: y"])
        trigger.note_environment(self.ctx, None, NOW + 4, passed=["ubuntu"])
        self.assertFalse((self.ctx.state / "env_checks.json").exists())

    def test_one_problem_of_two_tasks_has_two_days_and_one_alert(self) -> None:
        """Group check S1: the second task's same words don't take the first's place, so when the second passes, the first's
        day goes on; Needs you says the words once."""
        one, two = "flow check 1: step a/x", "flow check 1: step a/y"
        trigger.note_environment(self.ctx, self.PROBLEM, NOW, check=one)
        trigger.note_environment(self.ctx, self.PROBLEM, NOW + 10, check=two)
        self.assertEqual(sorted((e["first"], e["check"]) for e in self.entries().values()), [(NOW, one), (NOW + 10, two)])
        trigger.note_environment(self.ctx, self.PROBLEM, NOW + 20, check=two)
        self.assertEqual(len(self.entries()), 2)
        for check in (one, two):
            trigger.note_environment(self.ctx, self.PROBLEM, NOW + DAY + 20, check=check)
        self.assertEqual(len(state.alerts(self.ctx)), 1)
        trigger.note_environment(self.ctx, None, NOW + DAY + 30, passed=[one])
        self.assertEqual([(e["first"], e["check"]) for e in self.entries().values()], [(NOW + 10, two)])
        trigger.note_environment(self.ctx, "something else", NOW + DAY + 40, check=two)
        self.assertEqual(list(self.entries()), ["something else"])

    def test_only_so_many_are_remembered(self) -> None:
        """Tasks that are gone never pass: the oldest leave."""
        for n in range(trigger.MOST_NOTED + 5):
            files.write_json(self.ctx.state / "env_checks.json",
                             {**(self.entries() if n else {}), f"p{n}": {"first": NOW + n, "alerted": False}})
        trigger.note_environment(self.ctx, "p", NOW + 1000)
        self.assertEqual((len(self.entries()), "p0" in self.entries(), "p" in self.entries()), (trigger.MOST_NOTED, False, True))

    def test_a_broken_file_or_entry_reads_as_nothing(self) -> None:
        """E48 (call 2, RECIPE 8.1): the file is a cache: broken JSON, a list, an entry that isn't a dict, and a `first` that
        is NaN, infinite, a bool, text, zero or in the future all start the day afresh, and the next write replaces them."""
        path = self.ctx.state / "env_checks.json"
        for raw in ("{broken", "[1]", '"text"', json.dumps({self.PROBLEM: "x"}),
                    '{"%s": {"first": NaN, "alerted": true}}' % self.PROBLEM,
                    '{"%s": {"first": Infinity, "alerted": true}}' % self.PROBLEM,
                    json.dumps({self.PROBLEM: {"first": True, "alerted": True}}),
                    json.dumps({self.PROBLEM: {"first": "yesterday", "alerted": True}}),
                    json.dumps({self.PROBLEM: {"first": 0, "alerted": True}}),
                    json.dumps({self.PROBLEM: {"first": NOW + 5 * DAY, "alerted": True}}),
                    json.dumps({self.PROBLEM: {"alerted": True}})):
            files.write_text(path, raw)
            trigger.note_environment(self.ctx, self.PROBLEM, NOW + 3 * DAY)
            self.assertEqual(self.entries(), {self.PROBLEM: {"first": NOW + 3 * DAY, "alerted": False}}, raw)
        self.assertEqual(state.alerts(self.ctx), [])

    def test_alerted_must_be_exactly_true(self) -> None:
        """E48: `alerted` that isn't `true` (1, "yes") doesn't silence the alert."""
        files.write_text(self.ctx.state / "env_checks.json",
                         json.dumps({self.PROBLEM: {"first": NOW, "alerted": "yes"}}))
        trigger.note_environment(self.ctx, self.PROBLEM, NOW + DAY)
        self.assertEqual(len(state.alerts(self.ctx)), 1)

    def test_a_file_that_cannot_be_written_is_a_warning(self) -> None:
        """E48 (silent question 11): a state folder that fails never stops the pass."""
        (self.ctx.state / "env_checks.json").mkdir(parents=True)             # a folder where the file belongs
        with self.assertLogs("thinkerer", "WARNING"):
            trigger.note_environment(self.ctx, self.PROBLEM, NOW)


# ---- Z13 -------------------------------------------------------------------------------------------------

class Settings(Fixture):
    def test_the_config_of_a_pass(self) -> None:
        """Z13: the config with the user's settings applied for this moment, and `ctx.settings` read again."""
        files.write_json(self.ctx.state / "settings.json", {"own_window_cap": 80})
        self.assertEqual(self.ctx.settings, {})
        cfg = trigger.load_config(self.ctx, NOW)
        self.assertEqual(cfg["quota"]["own_window_cap"], 80)
        self.assertIn(cfg["quota"]["period"], ("day", "night"))
        self.assertEqual(self.ctx.settings, {"own_window_cap": 80})

    def test_a_setting_changed_between_two_runs_applies_to_the_next(self) -> None:
        """Z13: the page changes a limit during a pass; the next call sees it, and "Right now" applies over it."""
        self.assertEqual(trigger.load_config(self.ctx, NOW)["quota"]["own_window_cap"], 30)
        state.update_settings(self.ctx, {"own_window_cap": 50})
        self.assertEqual(trigger.load_config(self.ctx, NOW)["quota"]["own_window_cap"], 50)
        state.update_settings(self.ctx, {"right_now": {"own_window_cap": 90, "weekly_ceiling": 90, "until": NOW + 60}})
        now_cfg = trigger.load_config(self.ctx, NOW)
        self.assertEqual((now_cfg["quota"]["own_window_cap"], now_cfg["quota"].get("right_now")), (90, True))
        self.assertEqual(trigger.load_config(self.ctx, NOW + 61)["quota"]["own_window_cap"], 50)

    def test_the_context_sees_the_config_file_of_this_turn(self) -> None:
        """Z13 (G3 check S3): `config.toml` changed during a pass reaches `ctx.config` too, which the run's spec (models,
        efforts), the probe and Ubuntu read, so they agree with the config the gates use."""
        files.write_text(self.ctx.data / "config.toml", '[models]\nexecute = "haiku"\n')
        files.write_json(self.ctx.state / "settings.json", {"own_window_cap": 80})
        cfg = trigger.load_config(self.ctx, NOW)
        self.assertEqual((cfg["models"]["execute"], self.ctx.config["models"]["execute"]), ("haiku", "haiku"))
        self.assertEqual((cfg["quota"]["own_window_cap"], self.ctx.config["quota"]["own_window_cap"]), (80, 30))
        files.write_text(self.ctx.data / "config.toml", '[models]\nexecute = "sonnet"\n')
        trigger.load_config(self.ctx, NOW)
        self.assertEqual(self.ctx.config["models"]["execute"], "sonnet")

    def test_a_broken_settings_file_is_the_defaults(self) -> None:
        """Z13: settings.json that can't be read gives the config's own values, never an error."""
        files.write_text(self.ctx.state / "settings.json", "{broken")
        cfg = trigger.load_config(self.ctx, NOW)
        self.assertEqual(cfg["quota"]["own_window_cap"], 30)
        self.assertEqual(self.ctx.settings, {})


# ---- the queue -------------------------------------------------------------------------------------------

def t(title: str, band: int = 7, kind: str = "propose", **kw: Any) -> Task:
    return Task(kind, title, 5.0, band=band, **kw)


class Plan(Fixture):
    def plan(self, hooks: trigger.Hooks, **kw: Any) -> queue.Queue:
        cfg = trigger.load_config(self.ctx, NOW)
        return trigger.plan(self.ctx, args(**kw), hooks, world(), cfg, None, NOW)

    def test_the_queue_is_the_sources_in_band_order(self) -> None:
        """Z14's neighbour (SPEC 5.1 part 4.3): the pass asks the queue; sources' tasks come in SPEC 5.3's order, and
        `--only` and `--target` narrow them."""
        hooks = trigger.Hooks(sources=[Source([t("late", 9, "execute"), t("early", 1, "revise", target="a.md")]),
                                       Source([t("middle", 7)])])
        self.assertEqual([x.title for x in self.plan(hooks).tasks], ["early", "middle", "late"])
        self.assertEqual([x.title for x in self.plan(hooks, only="revise").tasks], ["early"])
        self.assertEqual([x.title for x in self.plan(hooks, target="a.md").tasks], ["early"])

    def test_a_source_that_cannot_plan_is_a_held_line(self) -> None:
        """Z14's neighbour: a flow that raises gives no tasks and a line saying so; the others plan."""
        hooks = trigger.Hooks(sources=[Source(RuntimeError("boom")), Source([t("fine")])])
        with self.assertLogs("thinkerer", "ERROR"):
            q = self.plan(hooks)
        self.assertEqual([x.title for x in q.tasks], ["fine"])
        self.assertEqual(q.held, ["fake: couldn't plan its tasks (boom)"])

    def test_the_slots_come_from_the_flows(self) -> None:
        """E59 (via `hooks.active`): works already started keep going; a new one waits while two are active."""
        tasks = [t(f"step of {w}", 9, "execute", app="a", work=w) for w in ("x", "y", "z")]
        hooks = trigger.Hooks(sources=[Source(tasks)], active=lambda ctx: {"a/x": "building", "a/y": "waiting"})
        self.assertEqual([x.work for x in self.plan(hooks).tasks], ["x", "y"])
        free = trigger.Hooks(sources=[Source(tasks)], active=lambda ctx: {})
        self.assertEqual([x.work for x in self.plan(free).tasks], ["x"])         # one new item a pass

    def test_flows_that_cannot_say_which_are_active_do_not_stop_the_queue(self) -> None:
        """E59 (silent question 11): `hooks.active` that raises is logged; the queue is still made."""
        def broken(ctx: Context) -> dict[str, str]:
            raise RuntimeError("no")

        with self.assertLogs("thinkerer", "ERROR"):
            q = self.plan(trigger.Hooks(sources=[Source([t("x")])], active=broken))
        self.assertEqual([x.title for x in q.tasks], ["x"])

    def test_a_hold_keeps_a_task_out(self) -> None:
        """Z14's neighbour: `state\\hold.json` holds work back on purpose, and the line says why."""
        files.write_json(self.ctx.state / "hold.json", {"propose:*": "the tests are running"})
        q = self.plan(trigger.Hooks(sources=[Source([t("one")])]))
        self.assertEqual((q.tasks, q.held), ([], ["one: held, the tests are running"]))


# ---- fakes for a run (step 28) ---------------------------------------------------------------------------

def ok_settle(ctx: Context, task: Task, result: RunResult) -> Settled:
    return Settled(True)


def make_phase(name: str = "propose", *, settle: Any = None, cost_key: str = "propose", role: str = "proposal",
               job: str | None = None, checks: str | None = None, setup: Any = None, prompt: Any = None,
               tries_key: Any = None) -> Phase:
    """A phase of the fake flow: writes nothing, its settle says what the test wants, its tries key is `<kind>:<target>`."""
    def default_setup(ctx: Context, task: Task) -> RunSetup:
        return RunSetup(cwd=ctx.data, tools=["Read"])

    return Phase(name=name, flow="test", job=job, role=role, cost_key=cost_key, setup=setup or default_setup,
                 prompt=prompt or (lambda ctx, task: "do it"), writable=lambda ctx, task: [],
                 wrap_up_writable=lambda ctx, task: [], settle=settle or ok_settle,
                 tries_key=tries_key or (lambda task: f"{task.kind}:{task.target}"), checks=checks)


def registry(*items: Phase) -> Registry:
    found = Registry()
    for item in items:
        found.register(item)
    return found


class Runner:
    """A fake `claude_run` or `agy_run`: remembers each call (spec, config, keywords) and answers with a `RunResult`."""

    def __init__(self, stop: str = "finished", **result: Any) -> None:
        self.calls: list[tuple[RunSpec, Any, dict[str, Any]]] = []
        self.stop = stop
        self.result = result

    def __call__(self, ctx: Context, spec: RunSpec, cfg: Any, **kw: Any) -> RunResult:
        self.calls.append((spec, cfg, kw))
        n = len(self.calls)
        fields: dict[str, Any] = dict(run_id=f"20270113-12{n:02d}00-{spec.kind}", stop=self.stop, started=NOW, ended=NOW + 30,
                                      exit_code=0, usage_before=10.0, usage_after=12.0, reply="done")
        fields.update(self.result)
        return RunResult(**fields)


class Once:
    """A task source that gives its tasks to the first turn only (as a task that is done is no longer planned)."""
    name = "once"

    def __init__(self, *tasks: Task) -> None:
        self._tasks = list(tasks)

    def tasks(self, ctx: Context, cfg: Any, now: float) -> list[Task]:
        found, self._tasks = self._tasks, []
        return found


# ---- the pass (Z11, Z13, Z14, Z17) -----------------------------------------------------------------------

class ThePass(Fixture):
    def run_pass(self, hooks: trigger.Hooks | None = None, w: trigger.World | None = None, **kw: Any) -> trigger.Pass:
        ns = args(**kw)
        with contextlib.redirect_stdout(io.StringIO()):
            return trigger.body(self.ctx, ns, hooks or trigger.Hooks(), w or world(), locked=False)

    def saved(self, **kw: Any) -> Reading:
        return usage.save(self.ctx.state, reading(**kw))

    def test_a_held_lock_is_a_skip(self) -> None:
        """Z11: another pass holds the lock: v1's sentence is logged, `args.locked_out` is set, nothing else is touched
        (the holder's lock stays), and the pass returns 0."""
        ns = args()
        with state.pass_lock(self.ctx):
            self.assertEqual(trigger.run(self.ctx, ns, trigger.Hooks(), world(online=never, last_activity=never)), 0)
            self.assertTrue(ns.locked_out)
            holder = state.lock_holder(self.ctx)
            assert holder is not None
            self.assertEqual(holder["pid"], os.getpid())                 # still the holder's
        self.assertEqual(decisions_log(self.ctx), ["skip: another idle run is in progress"])
        self.assertIsNone(state.lock_holder(self.ctx))
        self.assertFalse((self.ctx.ideas / "learned.md").exists())      # no part of the pass ran

    def test_a_lock_over_three_hours_old_or_of_a_dead_process_is_taken_over(self) -> None:
        """Z11: a lock is stale when its process is dead or it is over 3 hours old; just under 3 hours it still holds."""
        path = self.ctx.state / "lock.json"
        offline = world(online=lambda: False)
        for pid, age, taken in ((os.getpid(), 3 * 3600 + 1, True), (dead_pid(), 60, True), (os.getpid(), 3 * 3600 - 60, False)):
            files.write_json(path, {"pid": pid, "started": NOW - age, "token": "other"})
            ns = args()
            trigger.run(self.ctx, ns, trigger.Hooks(), offline)
            self.assertEqual(getattr(ns, "locked_out", False), not taken, (pid, age))
            self.assertEqual(decisions_log(self.ctx)[-1], "skip: " + (trigger.OFFLINE if taken else trigger.LOCKED))
            path.unlink(missing_ok=True)

    def test_the_lock_is_released_at_the_end(self) -> None:
        """Z11: a pass that ends, whatever it did, leaves no lock behind."""
        self.saved()
        silent(trigger.run, self.ctx, args(), trigger.Hooks(), world())
        self.assertFalse((self.ctx.state / "lock.json").exists())

    def test_the_lock_is_released_when_the_pass_raises(self) -> None:
        """Z11: an exception inside the pass still releases the lock."""
        with self.assertRaises(RuntimeError):
            trigger.run(self.ctx, args(), trigger.Hooks(), world(online=lambda: (_ for _ in ()).throw(RuntimeError("x"))))
        self.assertFalse((self.ctx.state / "lock.json").exists())

    def test_offline_is_a_skip(self) -> None:
        """Z11's neighbour (SPEC 5.1 part 3): no internet logs v1's skip, saves it as the last decision, and stops before
        any reading, upkeep or probe."""
        hooks = trigger.Hooks(upkeep=[never])
        p = self.run_pass(hooks, world(online=lambda: False, probe=never, last_activity=never))
        self.assertEqual(decisions_log(self.ctx), ["skip: no internet connection: idle runs wait until it's back"])
        last = state.last_decision(self.ctx)
        assert last is not None
        self.assertEqual((last["action"], last["reasons"]), ("skip", [trigger.OFFLINE]))
        assert p.decision is not None
        self.assertEqual(p.decision.action, "skip")

    def test_pause_is_a_skip_and_upkeep_waits(self) -> None:
        """Z14: while the PAUSE file exists the gates say so, and the free upkeep is not done."""
        self.saved()
        files.write_text(self.ctx.data / "PAUSE", "")
        self.run_pass(trigger.Hooks(upkeep=[never]))
        self.assertEqual(decisions_log(self.ctx), ["skip: the PAUSE file exists"])

    def test_nothing_to_do(self) -> None:
        """Z13: a window inside the spend zone, usage far below the pace line and no tasks: v1's "nothing to do"."""
        self.saved()
        p = self.run_pass()
        self.assertEqual(decisions_log(self.ctx), ["skip: nothing to do"])
        assert p.decision is not None
        self.assertEqual(p.problems, [])

    def test_the_reading_missing_is_no_window(self) -> None:
        """Z13: no reading at all (a new data folder): the gates' own sentence, and no probe unless the user is active."""
        self.run_pass()
        self.assertEqual(decisions_log(self.ctx), ["skip: no active 5-hour window (idle runs never start one)"])

    def test_a_probe_that_merges_its_reading(self) -> None:
        """Z13: a reading too old gives a probe; the probe's reading is merged with the saved one (the higher use wins in
        one window), saved, and the next decision is made with it."""
        self.saved(five=40.0, at=NOW - 3 * 3600, source="chat")
        new = Reading(Window(12.0, NOW + 1800), Window(1.5, NOW + 3.5 * DAY), NOW, "probe")
        calls: list[Context] = []
        p = self.run_pass(w=world(probe=lambda ctx: (calls.append(ctx), (new, ""))[1]))
        self.assertEqual(decisions_log(self.ctx), ["probe: the usage reading is 3 h 0 min old", "skip: nothing to do"])
        self.assertEqual(len(calls), 1)
        got = usage.load(self.ctx.state)
        assert got is not None and got.five_hour is not None and got.seven_day is not None
        self.assertEqual((got.five_hour.util, got.seven_day.util, got.at, got.source), (40.0, 1.5, NOW, "probe"))
        self.assertEqual(p.reading, got)
        self.assertTrue(p.probed)

    def test_a_probe_that_gives_nothing_ends_the_loop_with_a_problem(self) -> None:
        """Z13: a failed probe is a problem of the pass (v1's sentence) and the loop ends; it probes once."""
        self.saved(at=NOW - 3 * 3600)
        calls: list[int] = []
        p = self.run_pass(w=world(probe=lambda ctx: (calls.append(1), (None, "the probe timed out"))[1]))
        self.assertEqual(p.problems, ["Usage probe failed: the probe timed out"])
        self.assertEqual(calls, [1])
        self.assertEqual(decisions_log(self.ctx), ["probe: the usage reading is 3 h 0 min old"])

    def test_a_probe_that_started_a_window_remembers_it(self) -> None:
        """Z13: after a probe that started a window its reset is kept in meta.json, so its cap applies."""
        new = Reading(Window(0.0, NOW + 5 * 3600), None, NOW, "probe")
        ctx = self.ctx
        p = trigger.Pass(ctx, args(), trigger.Hooks(), world(probe=lambda c: (new, "")), False,
                         cfg=trigger.load_config(ctx, NOW))
        self.assertTrue(trigger.probe(p, Decision("probe", ["x"], starts_window=True), NOW))
        self.assertEqual(state.meta(ctx)["own_windows"], [NOW + 5 * 3600])
        p2 = trigger.Pass(ctx, args(), trigger.Hooks(), world(probe=lambda c: (new, "")), False,
                          cfg=trigger.load_config(ctx, NOW))
        self.assertTrue(trigger.probe(p2, Decision("probe", ["x"]), NOW))            # not a started window: nothing added
        self.assertEqual(state.meta(ctx)["own_windows"], [NOW + 5 * 3600])

    def test_the_own_window_rule_and_run_now_reach_the_gates(self) -> None:
        """Z13: the snapshot carries the own-window rule (meta.json) and Run now (run_now.json): the cap of a window the
        runs started, and Run now's bypass of the spend zone, appear in the decisions."""
        self.saved(five=35.0)
        state.remember_own_window(self.ctx, NOW + 1800, NOW)
        self.run_pass()
        self.assertIn("5-hour usage is 35%, at or above the cap for a window idle runs started (30%)",
                      decisions_log(self.ctx)[0])
        (self.ctx.state / "meta.json").unlink()
        files.write_json(self.ctx.state / "usage.json", usage.to_dict(reading(left=3 * 3600, at=NOW - 60)))
        state.set_run_now(self.ctx, NOW + 3600, NOW)
        self.run_pass()
        self.assertEqual(decisions_log(self.ctx)[-1], "skip: nothing to do [bypassed: Run now: spend zone]")

    def test_the_users_activity_and_the_switch_reach_the_gates(self) -> None:
        """Z13: `world.last_activity` is the heartbeat the gates see: the user active 5 minutes ago waits the run."""
        self.saved()
        self.run_pass(trigger.Hooks(sources=[Source([t("a task")])]), world(last_activity=lambda ctx: NOW - 300))
        self.assertEqual(decisions_log(self.ctx), ["skip: you used Claude Code 5 min ago"])

    def test_a_decision_to_run_is_logged_saved_and_run(self) -> None:
        """Z13: the task that fits is logged with v1's reasons and saved as the last decision, and then it runs (step 28):
        one record, and the loop asks again, which finds nothing more to do."""
        self.saved()
        runner = Runner()
        p = self.run_pass(trigger.Hooks(sources=[Once(t("A proposal"))], registry=registry(make_phase())),
                          world(claude_run=runner))
        lines = decisions_log(self.ctx)
        self.assertTrue(lines[0].startswith("run: 5-hour usage 10% (resets in 30 min), 7-day 1% (pace line "), lines[0])
        self.assertTrue(lines[0].endswith("headroom 75%; propose: A proposal (about 5%)"), lines[0])
        self.assertEqual(lines[1:], ["skip: nothing to do"])
        self.assertEqual(len(runner.calls), 1)
        self.assertEqual([r["title"] for r in runs.load(self.ctx)], ["A proposal"])
        assert p.decision is not None
        self.assertEqual((p.runs_done, p.last_ok, p.decision.action), (1, True, "skip"))
        saved = state.last_decision(self.ctx)
        assert saved is not None
        self.assertEqual(saved["action"], "skip")

    def refused(self, *tasks: Task, no: Any, **kw: Any) -> tuple[trigger.Pass, list[str]]:
        """A pass over `tasks`, planned again each turn until they ran, with a flow check that refuses those of `no`."""
        done: list[str] = []

        def settle(ctx: Context, task: Task, result: RunResult) -> Settled:
            done.append(task.title)
            return Settled(True)

        class Left:
            name = "left"

            def tasks(self, ctx: Context, cfg: Any, now: float) -> list[Task]:
                return [replace(task, data={}) for task in tasks if task.title not in done]

        hooks = trigger.Hooks(sources=[Left()], registry=registry(make_phase(settle=settle)),
                              env_checks=[lambda c, s: None, lambda c, s: f"no run on {s.meta.get('app')}"
                                          if s.meta.get("app") in no else None])
        return self.run_pass(hooks, world(claude_run=Runner()), **kw), done

    def test_a_refused_app_does_not_hold_up_the_others(self) -> None:
        """E48 (step 39's doubt): a flow check that refuses a run is about that task alone, so the pass goes on with the
        next one; the refused one isn't asked again in this pass, isn't a try, and its wait stays in the last decision."""
        self.saved()
        p, done = self.refused(t("A", app="a", target="a"), t("A2", app="a", target="a2"), t("B", app="b", target="b"), no={"a"})
        self.assertEqual((done, p.runs_done), (["B"], 1))
        said = [line for line in decisions_log(self.ctx) if "waits, no run on a" in line]
        self.assertEqual([line.count("A: waits") + line.count("A2: waits") for line in said], [1, 1, 2])
        self.assertEqual(runs.attempts(self.ctx).get("propose:a", 0), 0)
        last = state.last_decision(self.ctx)
        assert last is not None
        self.assertEqual((last["action"], last["reasons"][-2:]), ("skip", ["A: waits, no run on a", "A2: waits, no run on a"]))

    def test_what_the_environment_did_is_no_try(self) -> None:
        """RECIPE 4.4: a settle that says the run couldn't be judged leaves the count as it was."""
        self.saved()
        for counts, tries in ((False, 0), (True, 1)):
            runner = Runner()
            settled = Settled(False, "Ubuntu didn't answer", counts=counts)
            self.run_pass(trigger.Hooks(sources=[Once(t("A", target="a"))],
                                        registry=registry(make_phase(settle=lambda ctx, task, result: settled))),
                          world(claude_run=runner))
            self.assertEqual((len(runner.calls), runs.attempts(self.ctx).get("propose:a", 0)), (1, tries))

    def test_a_no_to_every_run_ends_the_pass(self) -> None:
        """Group check S1: what holds for every run isn't asked for each task; it keeps one day, and any task the check gets
        further with clears it."""
        self.saved()
        asked: list[Any] = []
        why: list[str | None] = [EveryRun("no run at all")]

        def check(c: Context, s: Any) -> str | None:
            asked.append(s.meta.get("app"))
            return why[0]

        hooks = trigger.Hooks(sources=[Source([t("A", app="a", target="a"), t("B", app="b", target="b")])],
                              registry=registry(make_phase()), env_checks=[check])
        p = self.run_pass(hooks, world(claude_run=never))
        assert p.decision is not None
        self.assertEqual((asked, p.decision.reasons[-1]), (["a"], "A: waits, no run at all"))
        entries = json.loads((self.ctx.state / "env_checks.json").read_text(encoding="utf-8"))
        self.assertEqual(entries, {"no run at all": {"first": NOW, "alerted": False, "check": "flow check 1"}})
        why[0] = "not this one"
        self.run_pass(hooks, world(claude_run=never))
        self.assertNotIn("no run at all", json.loads((self.ctx.state / "env_checks.json").read_text(encoding="utf-8")))

    def test_a_wait_is_not_hidden_by_the_run_after_it(self) -> None:
        """Group check S1: the pass's last decision is a run, and still says why the refused task waits."""
        self.saved()
        others = [t(name, app="b", target=name.lower()) for name in "BCD"]               # as many as one pass runs
        p, done = self.refused(t("A", app="a", target="a"), *others, no={"a"})
        last = state.last_decision(self.ctx)
        assert last is not None and p.decision is not None
        self.assertEqual((done, last["action"], last["reasons"][-1]), (["B", "C", "D"], "run", "A: waits, no run on a"))
        self.assertEqual(p.decision.reasons[-1], "A: waits, no run on a")

    def test_a_forced_run_that_is_refused_ends_the_pass(self) -> None:
        """E48: Do it now names its task: refused, nothing else runs in its place."""
        self.saved()
        p, done = self.refused(t("A", app="a", target="a"), t("B", app="b", target="b"), no={"a"}, force=True)
        self.assertEqual((done, p.runs_done), ([], 0))

    def test_a_broken_pc_still_ends_the_pass(self) -> None:
        """E48: no claude.exe is about every run, so the pass ends at the first one."""
        self.saved()
        hooks = trigger.Hooks(sources=[Source([t("A", target="a"), t("B", target="b")])], registry=registry(make_phase()))
        self.run_pass(hooks, world(claude_run=never, find_claude=lambda: None))
        self.assertEqual(len([line for line in decisions_log(self.ctx) if "No claude.exe" in line]), 1)

    def test_a_pass_refuses_only_so_many(self) -> None:
        """A pass that is refused over and over ends, whatever the flows plan."""
        self.saved()
        asked: list[int] = []

        class New:
            name = "new"

            def tasks(self, ctx: Context, cfg: Any, now: float) -> list[Task]:
                asked.append(1)
                return [t("N", app="a", target=f"n{len(asked)}")]

        hooks = trigger.Hooks(sources=[New()], registry=registry(make_phase()), env_checks=[lambda c, s: "no"])
        self.run_pass(hooks, world(claude_run=never))
        self.assertEqual(len(asked), trigger.MOST_REFUSED)

    def test_the_day_of_a_refused_app_goes_on_while_others_run(self) -> None:
        """E48: the same check passing for another task doesn't clear the refused one's day, so its alert comes; passing for
        the task itself does."""
        self.saved()
        a, b = t("A", app="a", target="a"), t("B", app="b", target="b")
        self.refused(a, b, no={"a"})
        entries = json.loads((self.ctx.state / "env_checks.json").read_text(encoding="utf-8"))
        self.assertEqual(list(entries), ["no run on a"])
        self.assertEqual(entries["no run on a"]["first"], NOW)
        self.refused(a, no=set())
        self.assertFalse((self.ctx.state / "env_checks.json").exists())

    def test_held_lines_follow_a_skip(self) -> None:
        """Z14's neighbour: why other tasks wait is added to the reasons of a skip, as v1's."""
        self.saved()
        files.write_json(self.ctx.state / "hold.json", {"propose:*": "the tests are running"})
        self.run_pass(trigger.Hooks(sources=[Source([t("one")])]))
        self.assertEqual(decisions_log(self.ctx), ["skip: nothing to do; one: held, the tests are running"])

    def test_an_upkeep_that_raises_is_a_problem_and_the_rest_run(self) -> None:
        """Z14: each upkeep callable in turn; one that raises is logged and listed in the problems, and the pass goes on."""
        self.saved()
        done: list[str] = []

        def refresh_copies(ctx: Context) -> None:
            raise RuntimeError("the disk is full")

        def audits(ctx: Context) -> None:
            done.append("audits")

        def investigate(ctx: Context) -> None:
            done.append("investigate")

        with self.assertLogs("thinkerer", "ERROR"):
            p = self.run_pass(trigger.Hooks(upkeep=[refresh_copies, audits, investigate]))
        self.assertEqual(done, ["audits", "investigate"])
        self.assertEqual(p.problems, ["Upkeep refresh_copies failed: RuntimeError: the disk is full"])
        self.assertEqual(decisions_log(self.ctx), ["skip: nothing to do"])

    def test_upkeep_is_done_each_turn_not_while_paused_or_dry(self) -> None:
        """Z14: free upkeep at the start of every turn of the loop (a probe makes a second), not while paused and not in a
        dry run."""
        self.saved(at=NOW - 3 * 3600)
        count: list[int] = []
        new = Reading(Window(12.0, NOW + 1800), Window(1.5, NOW + 3.5 * DAY), NOW, "probe")
        self.run_pass(trigger.Hooks(upkeep=[lambda ctx: count.append(1)]), world(probe=lambda ctx: (new, "")))
        self.assertEqual(len(count), 2)
        self.run_pass(trigger.Hooks(upkeep=[never]), dry_run=True)

    def test_a_check_that_was_skipped_plans_again_once(self) -> None:
        """Z14's neighbour (SPEC 5.1 part 4.3): checks that can't run are recorded as skipped and the queue is made again
        once, so the step behind the check comes next; a second skip does not loop."""
        self.saved()
        skipped = queue.Queue([], [], [t("Demo: check the plan", 9, "execute")])
        with mock.patch.object(trigger, "plan", side_effect=[skipped, skipped, skipped]) as planned:
            self.run_pass()
        self.assertEqual(planned.call_count, 2)
        self.assertEqual(decisions_log(self.ctx), ["skip: nothing to do"])

    def test_learned_md_is_made_when_missing(self) -> None:
        """Z17: `ideas\\learned.md` is created with its header when missing, and an existing one is left as it is."""
        self.saved()
        self.run_pass()
        text = (self.ctx.ideas / "learned.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# What idle runs learned from your decisions"), text)
        files.write_text(self.ctx.ideas / "learned.md", "my own lines\n")
        self.run_pass()
        self.assertEqual((self.ctx.ideas / "learned.md").read_text(encoding="utf-8"), "my own lines\n")

    def test_the_start_of_a_pass_recovers_prunes_and_finishes_approvals(self) -> None:
        """S030, S026, Z22: after the lock a pass records lost runs, finishes half-done approvals and prunes old logs; each
        part that fails is a problem and the others still happen."""
        self.saved()
        runs.write_current(self.ctx, "main", current(app=None, work=None, kind="propose", cost_key="propose",
                                                     run_id="20270113-120000-propose"))
        old = self.ctx.logs / time.strftime("%Y-%m-%d", time.localtime(NOW - 60 * DAY))
        old.mkdir(parents=True)
        approvals: list[Context] = []

        def finish(ctx: Context) -> None:
            approvals.append(ctx)

        p = self.run_pass(trigger.Hooks(finish_approvals=finish))
        self.assertEqual([r["stop"] for r in runs.load(self.ctx)], [runs.LOST])
        self.assertFalse(old.exists())
        self.assertEqual(approvals, [self.ctx])
        self.assertEqual(p.problems, [])

        def broken(ctx: Context) -> None:
            raise OSError("half the files are locked")

        runs.write_current(self.ctx, "main", current(app=None, work=None, kind="propose", cost_key="propose",
                                                     run_id="20270113-120500-propose"))
        with self.assertLogs("thinkerer", "ERROR"):
            p = self.run_pass(trigger.Hooks(finish_approvals=broken))
        self.assertEqual(p.problems, ["Finishing a half-done approval failed: OSError: half the files are locked"])
        self.assertEqual(len(runs.load(self.ctx)), 2)                  # the lost run was still recorded

    def test_a_dry_run_takes_no_lock_and_writes_nothing(self) -> None:
        """Z11, Z17: a dry run prints the decision and changes nothing: no lock, no log, no last decision, no learned.md,
        no recovery, no pruning, no upkeep, no probe; a held lock shows as `another idle run is in progress`."""
        self.saved(at=NOW - 3 * 3600)
        runs.write_current(self.ctx, "main", current(app=None, work=None))
        before = sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(trigger.run(self.ctx, args(dry_run=True), trigger.Hooks(upkeep=[never]),
                                         world(online=never, probe=never)), 0)
        self.assertEqual(sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*")), before)
        lines = out.getvalue().splitlines()
        self.assertEqual(lines[0], "PROBE: the usage reading is 3 h 0 min old")
        self.assertEqual(lines[1], "Candidate tasks: none")
        self.assertTrue(lines[2].startswith("Usage reading from "), lines)
        with state.pass_lock(self.ctx):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                trigger.run(self.ctx, args(dry_run=True), trigger.Hooks(), world(online=never))
        self.assertEqual(out.getvalue().splitlines()[0], "SKIP: another idle run is in progress")
        self.assertFalse(hasattr(args(), "locked_out"))

    def test_the_pass_only_logs_to_its_own_day(self) -> None:
        """S026: this pass's own log folder is today's, so pruning never deletes it."""
        self.saved()
        silent(trigger.run, self.ctx, args(), trigger.Hooks(), world())
        self.assertEqual([p.name for p in self.ctx.logs.iterdir()], [time.strftime("%Y-%m-%d", time.localtime(NOW))])


class Words(unittest.TestCase):
    def test_v1_words_are_kept(self) -> None:
        """Z11, E48: the sentences the shadow of SPEC 10 and the pages read."""
        self.assertEqual(trigger.LOCKED, "another idle run is in progress")
        self.assertEqual(trigger.OFFLINE, "no internet connection: idle runs wait until it's back")
        self.assertEqual(trigger.NO_CLAUDE_EXE, "No claude.exe found under .vscode\\extensions")
        self.assertEqual(trigger.NO_AGY, "agy isn't installed")


if __name__ == "__main__":
    unittest.main()
