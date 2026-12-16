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
    def test_defaults(self):
        """While the Gemini planning trial runs (6.12), every job defaults to Claude; only the trial
        idea's own players.json uses Gemini. "balanced" stays a choice."""
        for job in players.JOBS:
            self.assertEqual(players.choice(job, DEFAULTS), ("claude", "config"))
        self.assertEqual(players.choice("plan", {}), ("claude", "default"))
        self.assertIn("balanced", players.CHOICES)

    def test_balanced(self):
        day = 86400
        claude = reading(3.0, week_left=6.5 * day)              # half a day into Claude's week, 3% used

        def gem(used, left_days=5.0, five=0.0, started=True):
            return {"at": NOW, "weekly": {"used": used, "resets_at": NOW + left_days * day, "started": started},
                    "five_hour": {"used": five, "resets_at": NOW + 3600, "started": five > 0}}

        cfg = {**DEFAULTS, "players": {**DEFAULTS["players"], "step": "balanced"}}

        def pick(g, **kw):
            return players.pick("step", cfg, {}, None, claude, now=NOW, gemini_reading=g, **kw)

        self.assertEqual(pick(gem(18.0))[0], "gemini")                 # two days in, 18%: further behind
        self.assertIn("behind its pace line", pick(gem(18.0))[1])
        self.assertEqual(pick(gem(60.0))[0], "claude")                 # Gemini ahead of its pace
        self.assertEqual(pick(gem(0.0, started=False))[0], "gemini")   # Gemini's week not started
        self.assertEqual(pick(gem(18.0, five=99.0))[0], "claude")      # at its 5-hour limit
        self.assertEqual(pick(None)[0], "claude")                      # no Gemini reading
        self.assertEqual(pick(gem(18.0), privacy="strict")[0], "claude")
        behind_claude = reading(0.0, week_left=1.0 * day)              # Claude far behind near its reset
        self.assertEqual(players.pick("step", cfg, {}, None, behind_claude, now=NOW,
                                      gemini_reading=gem(18.0))[0], "claude")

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
        self.assertEqual(players.gemini_model(DEFAULTS, "report", "low"), "gemini-4-hydrogen-low")
        self.assertEqual(players.gemini_effort(DEFAULTS, "step"), "high")       # as Claude's steps
        # A failed step is retried on the strong model, as Claude's go from Sonnet to Opus
        self.assertEqual(players.agy_model(DEFAULTS, "gemini", "step", "high", retry=True), "gemini-4-neon-high")
        self.assertEqual(players.agy_model(DEFAULTS, "agy_claude", "step", "high", retry=True), "claude-opus-5-5-high")
        self.assertEqual(players.agy_model(DEFAULTS, "gemini", "report", "low", retry=True), "gemini-4-hydrogen-low")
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

    def test_work_held_by_you(self):
        """state\\hold.json: next steps wait while runs test the app; a job named by hand isn't held."""
        import decide
        import idle_runner
        piano = decide.Task("execute", "Piano: step 03", 5, {"slug": "piano-x", "proposal": "piano-x.md"})
        fea = decide.Task("execute", "FEA: plan", 5, {"slug": "fea", "proposal": "fea.md"})
        verify = decide.Task("audit_verify", "B: check", 3, {"project": "Building_Acc"})
        prop = decide.Task("propose", "Ambient vibration", 4, {"line": "Ambient vibration toolkit"})
        sug = decide.Task("suggest", "one new idea", 3, {})
        hold = {"execute:piano-x": "a next step", "audit_verify:*": "not a test", "propose:*": "later",
                "suggest:*": "later"}
        keep, held = idle_runner.held_by_you([piano, fea, verify, prop, sug], hold)
        self.assertEqual(keep, [fea])
        self.assertEqual(len(held), 4)
        self.assertIn("held, a next step", held[0])
        self.assertEqual(idle_runner.held_by_you([piano], {})[0], [piano])

    def test_the_other_side_does_the_final_check(self):
        """6.10: an app Gemini helped build is checked by Claude in Antigravity, not by Gemini."""
        import decide
        import idle_runner
        import lab
        with tempfile.TemporaryDirectory() as tmp:
            for slug, builders, expected in (("a", ["claude"], "gemini"), ("b", ["claude", "gemini"], "agy_claude"),
                                             ("c", [], "gemini")):
                (Path(tmp) / slug).mkdir()
                lab.save_item(Path(tmp) / slug, {"builders": builders})
                t = decide.Task("execute", "x: final check", 5, {"slug": slug, "phase": "final_check"})
                idle_runner.assign_players([t], DEFAULTS, {}, None, {}, NOW, lab_dir=Path(tmp))
                self.assertEqual(t.data["player"], expected, slug)

    def test_final_check_goes_round_a_spent_gemini_week(self):
        """6.9: a spent week doesn't stop a final check for days; a 5-hour limit is waited out."""
        import decide
        import idle_runner
        from unittest import mock

        week = lambda used: {"used": used, "resets_at": NOW + 3600, "started": True}     # noqa: E731
        five = {"used": 99.0, "resets_at": NOW + 7200, "started": True}

        def check():
            return decide.Task("execute", "Demo: final check", 5, {"slug": "demo", "phase": "final_check",
                                                                    "player": "gemini"})
        cases = [({"at": NOW, "weekly": week(99.0), "claude_group": {"weekly": week(5.0)}}, "agy_claude"),
                 ({"at": NOW, "weekly": week(99.0), "claude_group": {"weekly": week(99.0)}}, "claude")]
        for n, (reading, expected) in enumerate(cases):
            with tempfile.TemporaryDirectory() as tmp, mock.patch.object(idle_runner, "STATE", Path(tmp)):
                t = check()
                keep, held = idle_runner.hold_player_tasks([t], DEFAULTS, {}, NOW, read=lambda: reading)
                self.assertEqual((keep, held), ([t], []), n)
                self.assertEqual(t.data["player"], expected)
                self.assertIn("does the final check", t.data["player_why"])
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(idle_runner, "STATE", Path(tmp)):
            t = check()
            keep, held = idle_runner.hold_player_tasks([t], DEFAULTS, {}, NOW,
                                                       read=lambda: {"at": NOW, "five_hour": five, "weekly": week(5.0)})
            self.assertEqual(keep, [])
            self.assertEqual(t.data["player"], "gemini")


class FinalCheckTests(unittest.TestCase):
    def test_state_and_depth(self):
        import lab
        import rules
        import tasks

        done_small = tasks.Progress("ACTIVE", [tasks.Step(1, True, "s1", None), tasks.Step(2, True, "s2", None)])
        done_big = tasks.Progress("ACTIVE", [tasks.Step(i, True, f"s{i}", None) for i in range(1, 8)])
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
        prog = tasks.Progress("ACTIVE", [tasks.Step(1, True, "s1", None)])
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
        self.assertEqual(players.gemini_effort(DEFAULTS, "step"), "high")       # code: high since 12-16
        self.assertEqual(players.gemini_effort(DEFAULTS, "report"), "low")
        self.assertNotIn("xhigh", DEFAULTS["gemini_effort"].values())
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
