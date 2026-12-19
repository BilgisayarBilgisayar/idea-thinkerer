"""Acceptance tests of step 28 (G3 brief, recipe 1.1): a pass, part 2.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import argparse
import time
import unittest
from pathlib import Path

if not (support.CODE / "steps" / "28-report.md").exists():
    raise unittest.SkipTest("step 28 isn't built yet (no v2\\steps\\28-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import status, trigger  # noqa: E402

NOW = support.NOW


def context(root):
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings={}, projects={},
                   clock=support.fixed_clock())


class Chaining(unittest.TestCase):
    def test_a_whole_project_build_chains_passes_only_while_it_goes_well(self):
        """Q058: only a pass that stopped at its run limit in a keep-going build that went well chains."""
        self.assertTrue(trigger.chain_needed(3, 3, True, True, False, False))
        for args in ((2, 3, True, True, False, False), (3, 3, False, True, False, False),
                     (3, 3, True, False, False, False), (3, 3, True, True, True, False),
                     (3, 3, True, True, False, True)):
            self.assertFalse(trigger.chain_needed(*args), args)

    def test_the_next_pass_is_started_detached(self):
        """Z15: pythonw -m thinkerer pass --data <root> --soon chain, in v2's folder."""
        seen = []

        def popen(cmd, **kw):
            seen.append((cmd, kw))

        with support.temp_root() as root:
            ctx = context(root)
            trigger.spawn_pass(ctx, popen=popen)
            cmd, kw = seen[0]
            self.assertEqual(cmd[1:], ["-m", "thinkerer", "pass", "--data", str(root), "--soon", "chain"])
            self.assertIn(Path(cmd[0]).name.lower(), ("pythonw.exe", "python.exe"))
            self.assertEqual(Path(kw["cwd"]), support.CODE)
            self.assertNotEqual(kw.get("creationflags", 0), 0)

    def test_steps_in_ubuntu(self):
        """Z09: [ubuntu] build_steps, or --ubuntu with --force."""
        on = {"ubuntu": {"build_steps": True}}
        self.assertTrue(trigger.ubuntu_wanted(on, argparse.Namespace(force=False, ubuntu=False)))
        self.assertTrue(trigger.ubuntu_wanted({}, argparse.Namespace(force=True, ubuntu=True)))
        self.assertFalse(trigger.ubuntu_wanted({}, argparse.Namespace(force=False, ubuntu=True)))


class Status(unittest.TestCase):
    def test_a_crash_writes_its_notice_on_top(self):
        """Z16, PLAN 28: v1's notice above what STATUS.md held."""
        with support.temp_root() as root:
            ctx = context(root)
            status.write(ctx, "# Status\n\nold\n")
            trace = root / "logs" / "x-trigger-crash.txt"
            status.crash_notice(ctx, trace, NOW)
            when = time.strftime("%Y-%m-%d %H:%M", time.localtime(NOW))
            self.assertEqual((root / "STATUS.md").read_text(encoding="utf-8"),
                             f"> **The scheduler crashed at {when}.** Traceback: `{trace}`\n\n# Status\n\nold\n")

    def test_a_crash_with_no_status_yet(self):
        """Z16: the notice alone when there was no STATUS.md."""
        with support.temp_root() as root:
            ctx = context(root)
            status.crash_notice(ctx, root / "t.txt", NOW)
            self.assertTrue((root / "STATUS.md").read_text(encoding="utf-8").startswith("> **The scheduler crashed at "))


if __name__ == "__main__":
    unittest.main()
