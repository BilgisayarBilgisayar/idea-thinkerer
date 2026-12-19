"""Acceptance tests of step 27 (G3 brief, recipe 1.1): a pass, part 1.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

if not (support.CODE / "steps" / "27-report.md").exists():
    raise unittest.SkipTest("step 27 isn't built yet (no v2\\steps\\27-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import trigger  # noqa: E402
from thinkerer.engine.decide import Decision  # noqa: E402
from thinkerer.engine.phases import RunSpec  # noqa: E402
from thinkerer.store import runs, state  # noqa: E402

NOW = support.NOW
DAY = 24 * 3600


def context(root):
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings={}, projects={},
                   clock=support.fixed_clock())


def dead_pid():
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def spec(**kw):
    base = dict(kind="execute", prompt="p", cwd=Path("C:\\w"), tools=["Read"], model="sonnet", effort=None,
                writable=[], wrap_up_writable=[], wrap_up_message="w")
    base.update(kw)
    return RunSpec(**base)


class Logs(unittest.TestCase):
    def test_prune_logs_keeps_recent_days(self):
        """S026: dated log folders older than keep_logs_days go; recent ones and others stay."""
        with support.temp_root() as root:
            ctx = context(root)
            names = {}
            for days in (0, 10, 31, 40):
                name = time.strftime("%Y-%m-%d", time.localtime(NOW - days * DAY))
                (ctx.logs / name).mkdir(parents=True)
                names[days] = name
            (ctx.logs / "notes").mkdir()
            self.assertEqual(trigger.prune_logs(ctx, 30, NOW), 2)
            self.assertEqual(sorted(p.name for p in ctx.logs.iterdir()), sorted([names[0], names[10], "notes"]))

    def test_decisions_are_logged_as_v1_logs_them(self):
        """SPEC 10's shadow reads logs\\<date>\\decisions.log: v1's line format."""
        with support.temp_root() as root:
            ctx = context(root)
            trigger.log_decision(ctx, Decision("skip", ["a", "b"], bypassed=["spend zone"]), NOW)
            trigger.log_decision(ctx, Decision("probe", ["c"]), NOW)
            log = ctx.logs / time.strftime("%Y-%m-%d", time.localtime(NOW)) / "decisions.log"
            stamp = time.strftime("%H:%M:%S", time.localtime(NOW))
            self.assertEqual(log.read_text(encoding="utf-8"),
                             f"{stamp} skip: a; b [bypassed: spend zone]\n{stamp} probe: c\n")


class LostRuns(unittest.TestCase):
    def test_a_run_lost_to_a_power_cut_is_recorded_at_the_next_check(self):
        """S030, Z22: a current file whose pid is dead becomes a LOST record, once; a live one is left alone."""
        with support.temp_root() as root:
            ctx = context(root)
            runs.write_current(ctx, "main", {"pid": dead_pid(), "run_id": "20270113-120000-warm", "kind": "warm",
                                             "title": "keeping the base warm", "started": NOW - 600,
                                             "cost_key": "warm", "lane": "main"})
            runs.write_current(ctx, "reply", {"pid": os.getpid(), "run_id": "20270113-120100-reply", "kind": "reply",
                                              "title": "a reply", "started": NOW - 60, "lane": "reply"})
            got = trigger.recover_lost_runs(ctx, NOW)
            self.assertEqual(len(got), 1)
            self.assertEqual(got[0].stop, runs.LOST)
            self.assertEqual([r["stop"] for r in runs.load(ctx)], [runs.LOST])
            self.assertIsNone(runs.read_current(ctx, "main"))
            self.assertIsNotNone(runs.read_current(ctx, "reply"))
            self.assertEqual(trigger.recover_lost_runs(ctx, NOW), [])
            self.assertEqual(len(runs.load(ctx)), 1)


class Environment(unittest.TestCase):
    def check(self, sp, player="claude", hooks=None, **world):
        with support.temp_root() as root:
            w = trigger.World(**{"ubuntu": lambda ctx, now: {"ready": True, "why": ""},
                                 "find_claude": lambda: Path("C:\\claude.exe"), "find_agy": lambda: "C:\\agy.exe",
                                 **world})
            return trigger.check_environment(context(root), sp, player, hooks or trigger.Hooks(), w, NOW)

    def test_the_first_problem_before_a_run(self):
        """E48: Ubuntu not ready, no claude.exe, no agy, then the flows' own checks; all fine is None."""
        self.assertIsNone(self.check(spec()))
        self.assertEqual(self.check(spec(ubuntu=True), ubuntu=lambda ctx, now: {"ready": False, "why": "Ubuntu didn't start"}),
                         "Ubuntu isn't ready: Ubuntu didn't start")
        self.assertEqual(self.check(spec(), find_claude=lambda: None), "No claude.exe found under .vscode\\extensions")
        self.assertEqual(self.check(spec(), "gemini", find_agy=lambda: None), "agy isn't installed")
        emulator = trigger.Hooks(env_checks=[lambda ctx, sp: None, lambda ctx, sp: "the emulator isn't running"])
        self.assertEqual(self.check(spec(), hooks=emulator), "the emulator isn't running")

    def test_a_problem_for_a_day_is_one_alert(self):
        """E48: state\\env_checks.json remembers when a problem was first seen; 24 hours make one alert."""
        with support.temp_root() as root:
            ctx = context(root)
            trigger.note_environment(ctx, "agy isn't installed", NOW)
            trigger.note_environment(ctx, "agy isn't installed", NOW + DAY - 1)
            self.assertEqual(state.alerts(ctx), [])
            trigger.note_environment(ctx, "agy isn't installed", NOW + DAY)
            trigger.note_environment(ctx, "agy isn't installed", NOW + DAY + 900)
            self.assertEqual(len(state.alerts(ctx)), 1)
            self.assertTrue(state.alerts(ctx)[0].endswith("agy isn't installed (for a day now)"))
            trigger.note_environment(ctx, None, NOW + DAY + 1800)
            trigger.note_environment(ctx, "agy isn't installed", NOW + DAY + 2700)
            trigger.note_environment(ctx, "agy isn't installed", NOW + 2 * DAY)
            self.assertEqual(len(state.alerts(ctx)), 1)
            (ctx.state / "env_checks.json").write_text("{broken", encoding="utf-8")
            trigger.note_environment(ctx, "agy isn't installed", NOW + 3 * DAY)


class Settings(unittest.TestCase):
    def test_the_config_of_a_pass(self):
        """Z13: the config with the user's settings applied for this moment."""
        with support.temp_root() as root:
            ctx = context(root)
            state.update_settings(ctx, {"own_window_cap": 80})
            cfg = trigger.load_config(ctx, NOW)
            self.assertEqual(cfg["quota"]["own_window_cap"], 80)
            self.assertIn(cfg["quota"]["period"], ("day", "night"))


if __name__ == "__main__":
    unittest.main()
