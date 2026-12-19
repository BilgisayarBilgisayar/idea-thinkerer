"""Acceptance tests of step 30 (G3 brief, recipe 1.1): the engine's API and the Windows tasks.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
No PowerShell runs: `ps` is a fake that records the scripts and registers nothing.
"""
import support  # noqa: F401

import os
import subprocess
import sys
import unittest

if not (support.CODE / "steps" / "30-report.md").exists():
    raise unittest.SkipTest("step 30 isn't built yet (no v2\\steps\\30-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import api, schedule  # noqa: E402
from thinkerer.engine.usage import Reading, Window  # noqa: E402
from thinkerer.store import runs, state  # noqa: E402

NOW = support.NOW


def context(root):
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings={}, projects={},
                   clock=support.fixed_clock())


class Starts(unittest.TestCase):
    def test_do_it_now_starts_a_forced_pass(self):
        """SPEC 5.7: pass --data <root> --soon ui --force --only <kind> --target <target>, as list items."""
        seen = []
        with support.temp_root() as root:
            ctx = context(root)
            api.start_task(ctx, "execute", "demo/w1 it's 'quoted'", spawn=seen.append)
            self.assertEqual(seen[0][1:], ["-m", "thinkerer", "pass", "--data", str(root), "--soon", "ui", "--force",
                                           "--only", "execute", "--target", "demo/w1 it's 'quoted'"])
            api.start_pass(ctx, "ui", spawn=seen.append)
            self.assertEqual(seen[1][1:], ["-m", "thinkerer", "pass", "--data", str(root), "--soon", "ui"])

    def test_bad_requests_are_refused(self):
        """Silent questions 2 and 3: a known kind; the target one line of at most 400 characters."""
        seen = []
        with support.temp_root() as root:
            ctx = context(root)
            for kind, target in (("nonsense", "x"), ("execute", "a\nb"), ("execute", "a\rb"), ("execute", "a\0b"),
                                 ("execute", "x" * 401)):
                with self.assertRaises(ValueError, msg=repr(target)):
                    api.start_task(ctx, kind, target, spawn=seen.append)
            api.start_task(ctx, "execute", "x" * 400, spawn=seen.append)
            self.assertEqual(len(seen), 1)

    def test_pause_and_resume(self):
        """Pause writes PAUSE and ends Run now; resume removes PAUSE."""
        with support.temp_root() as root:
            ctx = context(root)
            state.set_run_now(ctx, None, NOW)
            api.pause(ctx)
            self.assertTrue((root / "PAUSE").exists())
            self.assertTrue(api.paused(ctx))
            self.assertIsNone(state.run_now(ctx))
            api.resume(ctx)
            self.assertFalse((root / "PAUSE").exists())
            self.assertFalse(api.paused(ctx))
            api.resume(ctx)


class Views(unittest.TestCase):
    def test_the_next_chance(self):
        """When the spend zone opens: the reset less 60 minutes, now inside it, None with no window."""
        cfg = config.load(None, support.CODE)
        self.assertEqual(api.next_chance(cfg, Reading(Window(10.0, NOW + 7200), None, NOW), NOW), NOW + 3600)
        self.assertEqual(api.next_chance(cfg, Reading(Window(10.0, NOW + 1800), None, NOW), NOW), NOW)
        self.assertIsNone(api.next_chance(cfg, Reading(Window(10.0, NOW - 60), None, NOW), NOW))
        self.assertIsNone(api.next_chance(cfg, None, NOW))

    def test_now_running_keeps_live_runs_only(self):
        """Both lanes' current files, kept only while their pid lives."""
        p = subprocess.Popen([sys.executable, "-c", "pass"])
        p.wait()
        with support.temp_root() as root:
            ctx = context(root)
            runs.write_current(ctx, "main", {"pid": os.getpid(), "run_id": "20270113-120000-execute", "kind": "execute"})
            runs.write_current(ctx, "reply", {"pid": p.pid, "run_id": "20270113-120100-reply", "kind": "reply"})
            got = api.now_running(ctx)
            self.assertEqual(list(got), ["main"])
            self.assertEqual(got["main"]["run_id"], "20270113-120000-execute")


class Tasks(unittest.TestCase):
    def fake_ps(self):
        scripts = []

        def ps(script):
            scripts.append(script)
            return subprocess.CompletedProcess(["powershell"], 0, "", "")

        return scripts, ps

    def test_the_time_limit(self):
        """Z01: every run a pass may chain, each with its grace, plus half an hour."""
        self.assertEqual(schedule.time_limit({"max_runs_per_trigger": 3, "max_run_minutes": 45,
                                              "wrap_up_grace_minutes": 5}), 180)
        self.assertEqual(schedule.quote("it's"), "'it''s'")

    def test_install_registers_v2s_own_tasks(self):
        """Z01, Z02, call 3: v2's names, every 15 minutes, IgnoreNew, limited rights, pass --data <root>."""
        scripts, ps = self.fake_ps()
        with support.temp_root() as root:
            ctx = context(root)
            self.assertEqual(schedule.install(ctx, ps=ps, pythonw=root / "pythonw.exe"), 0)
            text = "\n".join(scripts)
            self.assertIn(schedule.quote("Idea thinkerer v2"), text)
            self.assertIn(schedule.quote("Idea thinkerer v2 (wake)"), text)
            self.assertNotIn("Claude idle scheduler", text)
            for part in ("-m thinkerer pass --data", "IgnoreNew", "New-TimeSpan -Minutes 15", "-RunLevel Limited",
                         "-LogonType Interactive"):
                self.assertIn(part, text)
            self.assertIn(str(root), text)

    def test_the_shortcut(self):
        """Z24: "Idea thinkerer v2.lnk", running the web page from v2's folder."""
        scripts, ps = self.fake_ps()
        with support.temp_root() as root:
            ctx = context(root)
            self.assertEqual(schedule.make_shortcut(ctx, ps=ps, pythonw=root / "pythonw.exe"), 0)
            text = "\n".join(scripts)
            self.assertIn("Idea thinkerer v2.lnk", text)
            self.assertIn("-m thinkerer web", text)
            self.assertIn(str(support.CODE), text)

    def test_a_failed_call_is_exit_code_1(self):
        """Silent question 11."""
        def ps(script):
            return subprocess.CompletedProcess(["powershell"], 1, "", "access denied")

        with support.temp_root() as root:
            self.assertEqual(schedule.start(context(root), ps=ps), 1)


if __name__ == "__main__":
    unittest.main()
