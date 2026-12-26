"""STATUS.md: engine\\status.py (G3 brief, step 28). v1's page for what the engine knows (what needs the user, usage, the last
decision, the last ten runs), its problem lines, and the notice a crash puts at the top (Z06).

Everything is in a temporary data folder. The Ubuntu check and `claude.exe` are parameters, so nothing outside is looked at.
File times are not used; the page's own time is the context's clock.
"""
import support  # noqa: F401

import copy
import unittest
from pathlib import Path
from typing import Any

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import status
from thinkerer.engine.decide import Decision
from thinkerer.engine.usage import Reading, Window
from thinkerer.store import files, runs, state

NOW = support.NOW
DAY = 24 * 3600


class Fixture(unittest.TestCase):
    def setUp(self) -> None:
        cm = support.temp_root()
        self.root = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.cfg = config.load(None, support.CODE)
        self.ctx = Context(data=self.root, code=support.CODE, config=self.cfg, settings={}, projects={},
                           clock=support.fixed_clock())
        self.n = 0

    def add(self, ok: bool = True, stop: str = "finished", title: str = "A: step 02", **kw: Any) -> None:
        self.n += 1
        runs.append(self.ctx, runs.record(id=f"20270113-12{self.n:02d}00-execute", kind="execute", title=title,
                                          cost_key="step", lane="main", ok=ok, stop=stop, started=NOW - 600,
                                          ended=NOW - 500, usage_before=10.0, usage_after=12.0, **kw))

    def page(self, reading: Reading | None = None, decision: Decision | None = None, found: list[str] | None = None,
             paused: bool = False, sections: list[str] | None = None, cfg: config.Config | None = None) -> str:
        return status.render(self.ctx, cfg or self.cfg, reading, decision, found or [], paused, sections or [])


class Problems(Fixture):
    def problems(self, found: list[str] | None = None, ubuntu: dict[str, Any] | None = None, claude: bool = True) -> list[str]:
        return status.problems(self.ctx, self.cfg, found or [], ubuntu=ubuntu, claude_found=claude)

    def test_alerts_come_first_then_the_passs_own_problems(self) -> None:
        """Z06: Needs you lists the alerts of `meta.json` (in bold), then what the pass found."""
        state.add_alert(self.ctx, "The weekly pace is high", NOW)
        alert, probe = self.problems(["Usage probe failed: x"])
        self.assertTrue(alert.startswith("**Alert:** ") and alert.endswith(": The weekly pace is high"), alert)
        self.assertEqual(probe, "Usage probe failed: x")

    def test_a_broken_activity_hook_is_listed_after_ubuntu_and_before_claude(self) -> None:
        """Z18: the activity hook's sentence is one of the problems, after Ubuntu's and before the missing `claude.exe`."""
        on = copy.deepcopy(self.cfg)
        on["ubuntu"]["build_steps"] = True
        sentence = "The activity hook looks broken: Claude Code sessions were active at 2027-01-13 12:00, but the heartbeat last fired at -."
        listed = status.problems(self.ctx, on, ["found"], ubuntu={"ready": False, "why": "no wsl"}, claude_found=False,
                                 heartbeat=sentence)
        self.assertEqual([listed[0], listed[2], listed[3]], ["found", sentence, status.NO_CLAUDE])
        self.assertTrue(listed[1].startswith("Build steps wait because Ubuntu isn't ready"))
        self.assertNotIn(sentence, self.problems())
        self.assertEqual(self.page(found=[sentence]).count(sentence), 1)

    def test_a_missing_claude_exe_and_a_last_run_that_failed_to_start(self) -> None:
        """Z06: v1's two health lines."""
        self.add(ok=False, stop="error: the run never reached Claude")
        self.assertEqual(self.problems(claude=False), [status.NO_CLAUDE, "The last run failed to start: error: the run never reached Claude"])
        self.assertEqual(self.problems(), ["The last run failed to start: error: the run never reached Claude"])
        self.add()
        self.assertEqual(self.problems(), [])

    def test_ubuntu_is_a_problem_only_while_build_steps_need_it(self) -> None:
        """Z09, E48: with `[ubuntu] build_steps` on and Ubuntu not ready the page says the steps wait and why; ready, never
        checked (nothing known) or the setting off say nothing."""
        self.assertEqual(self.cfg["ubuntu"]["build_steps"], True)
        (line,) = self.problems(ubuntu={"ready": False, "why": "Ubuntu didn't start"})
        self.assertEqual(line, "Build steps wait because Ubuntu isn't ready: Ubuntu didn't start. Tell Claude in a chat session what this says.")
        (login,) = self.problems(ubuntu={"ready": False, "why": "Claude isn't logged in to Ubuntu"})
        self.assertIn("Claude isn't logged in to Ubuntu. ", login)
        self.assertNotIn("Tell Claude", login)
        (unknown,) = self.problems(ubuntu={"ready": False})
        self.assertIn("it hasn't been checked yet", unknown)
        self.assertEqual(self.problems(ubuntu={"ready": True}), [])
        self.assertEqual(self.problems(ubuntu=None), [])
        self.assertEqual(self.problems(ubuntu={}), [])
        self.assertIsNone(status.ubuntu_problem({"ubuntu": {"build_steps": False}}, {"ready": False, "why": "x"}))
        self.assertIsNone(status.ubuntu_problem({}, {"ready": False, "why": "x"}))


class Render(Fixture):
    def reading(self) -> Reading:
        return Reading(Window(42.0, NOW + 1800), Window(30.0, NOW + 3 * DAY), NOW - 60, "chat")

    def test_the_page_has_v1s_four_parts_in_order(self) -> None:
        """Z06: the title and time, Needs you, Usage, Last decision and Recent runs, with "Nothing." / "No reading yet." /
        "None yet." where there is nothing."""
        text = self.page()
        heads = [ln for ln in text.splitlines() if ln.startswith("#")]
        self.assertEqual(heads, ["# Idle scheduler status", "## Needs you", "## Usage", "## Last decision", "## Recent runs"])
        for empty in ("Nothing.", "No reading yet.", "None yet."):
            self.assertIn(empty, text)
        self.assertTrue(text.endswith("\n") and not text.endswith("\n\n"))
        self.assertIn("Updated " + status._local(NOW) + ".", text)

    def test_usage_and_the_decision_and_the_pause(self) -> None:
        """Z06: both windows with their reset and the pace line; the decision with its reasons and what a manual run
        bypassed; the pause line."""
        text = self.page(self.reading(), Decision("run", ["a", "b"], bypassed=["spend zone"]), paused=True)
        self.assertIn("- 5-hour window: **42%** used (resets ", text)
        self.assertIn("in 30 min)", text)
        self.assertIn("- 7-day window: **30%** used (resets ", text)
        self.assertIn("**run**: a; b (manual run, bypassed: spend zone)", text)
        self.assertIn("**Paused:** delete the `PAUSE` file to resume.", text)
        self.assertNotIn("**Paused:**", self.page())

    def test_the_table_shows_the_last_ten_runs_newest_first_and_cuts_titles(self) -> None:
        """Z06: only ten runs, the newest at the top; a title is cut at 60 characters; a bar, a line break in a title
        or a result can't break the table; the log is shown relative to the data folder."""
        for i in range(12):
            self.add(title=f"Run {i:02d}")
        self.add(title="x" * 70 + "|a\nb", log=str(self.root / "logs" / "d" / "r.log"))
        text = self.page()
        rows = [ln for ln in text.splitlines() if ln.startswith("| ") and not ln.startswith("| Started")]
        self.assertEqual(len(rows), 10)
        self.assertIn("execute: " + "x" * 60 + " |", rows[0])
        self.assertIn("`logs\\d\\r.log`", rows[0])
        self.assertIn("Run 11", rows[1])
        self.assertNotIn("Run 02", text)
        self.assertEqual({row.count(" | ") for row in rows}, {4})
        self.add(title="a|b\nc")
        self.assertIn("execute: a\\|b c", self.page())

    def test_a_task_that_failed_its_tries_is_in_needs_you(self) -> None:
        """S024, E21: a task whose count reached `max_attempts` is named, with where to look."""
        runs.set_tries(self.ctx, "propose:a.md", self.cfg["runs"]["max_attempts"])
        runs.set_tries(self.ctx, "propose:b.md", 1)
        text = self.page()
        self.assertIn(f"- The propose task for \"a.md\" failed {self.cfg['runs']['max_attempts']} times and is skipped", text)
        self.assertNotIn("b.md", text)

    def test_a_failed_run_of_v2s_own_says_what_failed(self) -> None:
        """S024, E21: the runs about no app name no empty task, in the same words as Needs you."""
        said = ("Learning your taste", "Looking at how you use your apps", "Looking for new ideas for the shelf",
                "Getting the ideas you asked for")
        for key in ("taste:", "learn:", "suggest:", "suggest:asked"):
            runs.set_tries(self.ctx, key, 2)
        text = self.page()
        for words in said:
            self.assertIn(f"- {words} failed twice. It is skipped until you look at it (see the latest log in `logs\\`).",
                          text)
        self.assertNotIn(" task for ", text)

    def test_guesses_that_failed_are_not_named(self) -> None:
        """E77: an idea whose guesses used up their tries goes on without them, so no line says it is skipped."""
        runs.set_tries(self.ctx, "wishes:idea-0123456789", self.cfg["runs"]["max_attempts"])
        self.assertNotIn("idea-0123456789", self.page())

    def test_the_flows_parts_are_added_as_they_are(self) -> None:
        """Z06: each section the flows give follows the engine's parts, blank line between."""
        text = self.page(sections=["## Approved work\n\n- one\n", "## Inbox\n\nnone"])
        self.assertTrue(text.endswith("## Recent runs\n\nNone yet.\n\n## Approved work\n\n- one\n\n## Inbox\n\nnone\n"), text[-120:])

    def test_a_sandbox_that_works_is_noted_while_shell_stays_off(self) -> None:
        """Z06 (v1): when a recent run reported a working sandbox and Ubuntu steps are off, the user is told it is their
        decision; with Ubuntu steps on it is not said."""
        self.add(sandbox_enabled=True)
        self.assertNotIn("working sandbox", self.page())
        off = copy.copy(self.cfg)
        off["ubuntu"] = {"build_steps": False}
        self.assertIn("Claude Code now reports a working sandbox.", self.page(cfg=off))


class Write(Fixture):
    def test_write_and_the_crash_notice(self) -> None:
        """Z06: the page is `<data>\\STATUS.md`; a crash puts one notice above what was there (and a second above that);
        with no page the notice stands alone."""
        status.crash_notice(self.ctx, Path("logs") / "t.txt", NOW)
        path = self.root / "STATUS.md"
        notice = f"> **The scheduler crashed at {status._local(NOW)}.** Traceback: `logs\\t.txt`\n\n"
        self.assertEqual(path.read_text(encoding="utf-8"), notice)
        status.write(self.ctx, "# Idle scheduler status\n")
        status.crash_notice(self.ctx, "x.txt", NOW)
        self.assertEqual(path.read_text(encoding="utf-8").splitlines()[0],
                         f"> **The scheduler crashed at {status._local(NOW)}.** Traceback: `x.txt`")
        self.assertTrue(path.read_text(encoding="utf-8").endswith("# Idle scheduler status\n"))
        self.assertEqual((files.read_text(path, "") or "").count("crashed at"), 1)

    def test_the_next_page_replaces_the_notice(self) -> None:
        """Z06: the notice isn't permanent; the next pass writes the page afresh."""
        status.crash_notice(self.ctx, "x.txt", NOW)
        status.write(self.ctx, "# new\n")
        self.assertEqual((self.root / "STATUS.md").read_text(encoding="utf-8"), "# new\n")


if __name__ == "__main__":
    unittest.main()
