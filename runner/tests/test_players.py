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


if __name__ == "__main__":
    unittest.main()
