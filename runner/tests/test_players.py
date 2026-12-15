"""players.py: who does each job, Claude or Gemini (NEXT-PLAN 6.5)."""
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import players  # noqa: E402
from config import DEFAULTS  # noqa: E402
from usage import Reading, Window  # noqa: E402

NOW = time.time()


def reading(week: float, five: float = 10.0, week_left: float = 3600.0) -> Reading:
    return Reading(at=NOW, five_hour=Window(five, NOW + 3600), seven_day=Window(week, NOW + week_left),
                   source="test")


class ChoiceTests(unittest.TestCase):
    def test_every_job_defaults_to_claude(self):
        for job in players.JOBS:
            self.assertEqual(players.choice(job, DEFAULTS), ("claude", "config"))
        self.assertEqual(players.choice("plan", {}), ("claude", "default"))

    def test_idea_beats_settings_beats_config(self):
        cfg = {**DEFAULTS, "players": {**DEFAULTS["players"], "step": "low"}}
        settings = {"job_players": {"step": "gemini", "plan": "nonsense"}}
        self.assertEqual(players.choice("step", cfg), ("low", "config"))
        self.assertEqual(players.choice("step", cfg, settings), ("gemini", "settings"))
        self.assertEqual(players.choice("plan", cfg, settings), ("claude", "config"))   # bad value ignored
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp)
            players.set_idea_choice(item, "step", "claude")
            self.assertEqual(players.choice("step", cfg, settings, item), ("claude", "idea"))
            players.set_idea_choice(item, "step", None)
            self.assertEqual(players.choice("step", cfg, settings, item), ("gemini", "settings"))
            with self.assertRaises(ValueError):
                players.set_idea_choice(item, "audit", "gemini")

    def test_phases_map_to_jobs(self):
        self.assertEqual(players.job_of("outline"), "plan")
        self.assertEqual(players.job_of("council_revise"), "plan")
        self.assertEqual(players.job_of("looks"), "guide")
        self.assertEqual(players.job_of("step"), "step")
        self.assertIsNone(players.job_of("audits"))
        self.assertIsNone(players.job_of("council"))


class PickTests(unittest.TestCase):
    def setUp(self):
        self.cfg = {**DEFAULTS, "players": {**DEFAULTS["players"], "step": "low", "brief": "gemini"}}

    def test_gemini_when_low(self):
        # a week just started (6 days 23 h left): the pace line is near 0, so 50% is above it
        self.assertEqual(players.pick("step", self.cfg, {}, None, reading(50, week_left=6.9 * 86400), now=NOW)[0],
                         "gemini")
        # an hour before the reset the pace line is near the ceiling: 50% is under it
        self.assertEqual(players.pick("step", self.cfg, {}, None, reading(50), now=NOW)[0], "claude")
        self.assertEqual(players.pick("step", self.cfg, {}, None, reading(50, five=90), now=NOW)[0], "gemini")
        self.assertEqual(players.pick("step", self.cfg, {}, None, None, now=NOW)[0], "claude")

    def test_strict_privacy_stays_on_claude(self):
        self.assertEqual(players.pick("brief", self.cfg, {}, None, None)[0], "gemini")
        player, why = players.pick("brief", self.cfg, {}, None, None, privacy="strict", project={"path": "x"})
        self.assertEqual(player, "claude")
        self.assertIn("strict privacy", why)
        self.assertEqual(players.pick("brief", self.cfg, {}, None, None, privacy="strict",
                                      project={"allow_gemini": True})[0], "gemini")
        self.assertEqual(players.pick("brief", self.cfg, {}, None, None, privacy="strict",
                                      project={"allow_gemini": "yes"})[0], "claude")

    def test_unknown_job_is_claude(self):
        self.assertEqual(players.pick(None, self.cfg, {}, None, None), ("claude", ""))


class ModelTests(unittest.TestCase):
    def test_models(self):
        self.assertEqual(players.gemini_model(DEFAULTS, "plan", "xhigh"), "gemini-4-neon-xhigh")
        self.assertEqual(players.gemini_model(DEFAULTS, "step", "high"), "gemini-4-hydrogen-high")
        self.assertEqual(players.gemini_model(DEFAULTS, "brief", "max"), "gemini-4-neon-xhigh")
        self.assertEqual(players.gemini_model(DEFAULTS, None, None, kind="check"), "gemini-4-neon-high")
        self.assertEqual(players.agy_model(DEFAULTS, "agy_claude", "step", "high"), "claude-sonnet-5-5-high")
        self.assertEqual(players.agy_model(DEFAULTS, "agy_claude", "plan", "xhigh"), "claude-opus-5-5-high")

    def test_agy_claude_fallback(self):
        cfg = {**DEFAULTS, "players": {**DEFAULTS["players"], "step": "agy_claude_low", "brief": "agy_claude"}}
        self.assertEqual(players.pick("brief", cfg, {}, None, None)[0], "agy_claude")
        self.assertEqual(players.pick("brief", cfg, {}, None, None, privacy="strict")[0], "claude")
        self.assertEqual(players.pick("step", cfg, {}, None, reading(50, week_left=6.9 * 86400), now=NOW)[0],
                         "agy_claude")
        self.assertEqual(players.pick("step", cfg, {}, None, reading(50), now=NOW)[0], "claude")


class GateAndRoutingTests(unittest.TestCase):
    def test_gemini_job_leaves_claudes_gates(self):
        import decide

        g = decide.Task("execute", "Demo: plan the steps", 8,
                        {"slug": "demo", "phase": "plan", "player": "gemini", "player_why": "Gemini does plan"})
        c = decide.Task("execute", "Demo: step 01", 4, {"slug": "demo", "phase": "step", "player": "claude"})
        # No active Claude window at all: Claude skips, Gemini still runs
        snap = decide.Snapshot(NOW, reading=None, heartbeat=None, tasks=[c, g])
        d = decide.decide_with_players(snap, DEFAULTS)
        self.assertEqual(d.action, "run")
        self.assertIs(d.task, g)

        # Paused or locked still stops Gemini too
        self.assertEqual(decide.decide_with_players(decide.Snapshot(NOW, None, None, [g], paused=True),
                                                    DEFAULTS).action, "skip")
        self.assertEqual(decide.decide_with_players(decide.Snapshot(NOW, None, None, [g], locked=True),
                                                    DEFAULTS).action, "skip")

    def test_assign_and_hold_player_tasks(self):
        import decide
        import idle_runner
        from unittest import mock

        t = decide.Task("execute", "Demo: brief", 5, {"slug": "demo", "phase": "brief"})
        cfg = {**DEFAULTS, "players": {**DEFAULTS["players"], "brief": "gemini"}}
        with tempfile.TemporaryDirectory() as tmp:
            idle_runner.assign_players([t], cfg, {}, None, {}, NOW, lab_dir=Path(tmp))
            self.assertEqual(t.data["player"], "gemini")

            over = {"at": NOW, "weekly": {"used": 99.0, "resets_at": NOW + 3600, "started": True}}
            ok = {"at": NOW, "weekly": {"used": 5.0, "resets_at": NOW + 3600, "started": True}}
            with mock.patch.object(idle_runner, "STATE", Path(tmp)):
                keep, held = idle_runner.hold_player_tasks([t], cfg, {}, NOW, read=lambda: over)
                self.assertEqual(keep, [])
                self.assertIn("Gemini's weekly usage is 99%", held[0])
            with mock.patch.object(idle_runner, "STATE", Path(tmp) / "s2"):
                keep, held = idle_runner.hold_player_tasks([t], cfg, {}, NOW, read=lambda: ok)
                self.assertEqual((keep, held), ([t], []))


class FinalCheckTests(unittest.TestCase):
    def test_state_and_depth(self):
        import lab
        import rules
        import tasks

        done_small = tasks.Progress("ACTIVE", [tasks.Step(True, 1, "s1", None), tasks.Step(True, 2, "s2", None)])
        done_big = tasks.Progress("ACTIVE", [tasks.Step(True, i, f"s{i}", None) for i in range(1, 8)])
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "GUIDE.md").write_text("# Guide\n", encoding="utf-8")
            item = {"kind": "app"}
            self.assertEqual(lab.final_check_state(d, item, done_small), "check")
            self.assertEqual(lab.final_check_state(d, {"kind": "repo"}, done_small), "")
            self.assertEqual(lab.final_check_state(d, {**item, "final_check": {"state": "checked"}}, done_small), "fix")
            self.assertEqual(lab.final_check_state(d, {**item, "final_check": {"state": "done"}}, done_small), "")
            (d / "PROPOSAL.md").write_text("# Idea\n\nSecond opinion: none\n", encoding="utf-8")
            self.assertEqual(lab.final_check_state(d, item, done_small), "")

        no_net = rules.effective({"internet": "none"})
        open_net = rules.effective({"internet": "open"})
        self.assertEqual(lab.final_check_depth(done_small, no_net), "light")
        self.assertEqual(lab.final_check_depth(done_small, open_net), "full")
        self.assertEqual(lab.final_check_depth(done_big, no_net), "full")

    def test_plan_execute_schedules_final_check_then_fix_then_report(self):
        import idle_runner
        import tasks

        prop = tasks.Proposal(name="demo.md", title="Demo", status="APPROVED", origin="test",
                              inbox_line="demo", priority=1)
        prog = tasks.Progress("ACTIVE", [tasks.Step(True, 1, "s1", None)])
        item_check = tasks.Item("demo", prog, guide="ok", final_check="check")
        t1 = tasks.plan_execute([prop], {"demo": item_check}, {}, {}, DEFAULTS)
        self.assertEqual(t1.data["phase"], "final_check")
        self.assertEqual(t1.cost, 0)
        idle_runner.assign_players([t1], DEFAULTS, {}, None, {}, NOW)
        self.assertEqual(t1.data["player"], "gemini")

        item_fix = tasks.Item("demo", prog, guide="ok", final_check="fix")
        t2 = tasks.plan_execute([prop], {"demo": item_fix}, {}, {}, DEFAULTS)
        self.assertEqual(t2.data["phase"], "final_fix")

        # After max_attempts failures on final_check, falls through to report
        t3 = tasks.plan_execute([prop], {"demo": item_check}, {}, {"execute:demo:final_check:0": 2}, DEFAULTS)
        self.assertEqual(t3.data["phase"], "report")

    def test_gemini_effort_defaults_avoid_xhigh(self):
        self.assertEqual(players.gemini_effort(DEFAULTS, "plan"), "high")
        self.assertEqual(players.gemini_effort(DEFAULTS, "step"), "medium")
        self.assertEqual(players.gemini_effort(DEFAULTS, "report"), "low")
        self.assertEqual(players.gemini_effort(DEFAULTS, None, key="final_check_light"), "medium")
        self.assertEqual(players.gemini_effort(DEFAULTS, None, key="final_check_full"), "high")
        self.assertEqual(players.gemini_effort(DEFAULTS, None, key="unstuck"), "medium")

    def test_two_way_stuck_step_review(self):
        import tasks

        prop = tasks.Proposal(name="demo.md", title="Demo", status="APPROVED", origin="test",
                              inbox_line="demo", priority=1)
        prog = tasks.Progress("ACTIVE", [tasks.Step(1, False, "Build core", None)])
        # Stuck on Claude -> Gemini reviews (cost 0)
        item_c = tasks.Item("demo", prog, guide="ok", briefs={1: "01-brief.md"}, last_player="claude")
        t1 = tasks.plan_execute([prop], {"demo": item_c}, {}, {"execute:demo:step:1": 2}, DEFAULTS)
        self.assertEqual(t1.data["phase"], "unstuck")
        self.assertEqual(t1.data["player"], "gemini")
        self.assertEqual(t1.cost, 0)

        # Stuck on Gemini -> Claude reviews (costs Claude quota)
        item_g = tasks.Item("demo", prog, guide="ok", briefs={1: "01-brief.md"}, last_player="gemini")
        t2 = tasks.plan_execute([prop], {"demo": item_g}, {}, {"execute:demo:step:1": 2}, DEFAULTS)
        self.assertEqual(t2.data["phase"], "unstuck")
        self.assertEqual(t2.data["player"], "claude")
        self.assertGreater(t2.cost, 0)

        # Already unstuck once -> stops (None) so it waits in "Needs you"
        item_done = tasks.Item("demo", prog, guide="ok", briefs={1: "01-brief.md"},
                               unstuck_steps=(1,), last_player="claude")
        t3 = tasks.plan_execute([prop], {"demo": item_done}, {}, {"execute:demo:step:1": 2}, DEFAULTS)
        self.assertIsNone(t3)


if __name__ == "__main__":
    unittest.main()
