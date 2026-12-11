"""When runs make their own calls or get stuck (SPEC.md 5.8, part 6): "Calls I made" in step reports,
and the INVESTIGATE.md note the runner writes for a blocked item. Throwaway folders and fake runs only."""
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import calls                                                     # noqa: E402
import claude_run                                                # noqa: E402
import idle_runner                                               # noqa: E402
import investigate                                               # noqa: E402
import lab                                                       # noqa: E402
import rules                                                     # noqa: E402
from config import DEFAULTS                                      # noqa: E402
from decide import Task                                          # noqa: E402

REPORT = """# Step 05 report

Changed app/library.py.

## Calls I made
- Used SQLite instead of a JSON file: the library grows past 10,000 films.
- Kept the old list screen instead of the new layout the brief drew: the new one broke two tests,
  which I noted for the next step.
- Retried three times before giving up

## Next
Nothing.
"""


def log_with(*cmds) -> list[str]:
    """A run's log (claude_run's jsonl) with Bash commands: (command, failed)."""
    lines = []
    for n, (cmd, failed) in enumerate(cmds):
        lines.append(json.dumps({"t": n, "msg": {"message": {"content": [
            {"type": "tool_use", "name": "Bash", "id": f"u{n}", "input": {"command": cmd}}]}}}))
        lines.append(json.dumps({"t": n, "msg": {"message": {"content": [
            {"type": "tool_result", "tool_use_id": f"u{n}", "is_error": failed}]}}}))
    return lines


class CallsTests(unittest.TestCase):
    def test_a_reports_calls(self):
        found = calls.parse(REPORT, 5)
        self.assertEqual([c.key for c in found], ["05.1", "05.2", "05.3"])
        self.assertEqual((found[0].chose, found[0].other, found[0].why),
                         ("Used SQLite", "a JSON file", "the library grows past 10,000 films."))
        self.assertTrue(found[1].why.endswith("which I noted for the next step."))     # its second line joined
        self.assertEqual((found[2].chose, found[2].other), ("Retried three times before giving up", ""))
        for none in ("## Calls I made\n- None\n", "## Calls I made\n- None.\n\n## x\n", "### Calls I made:\n- none made\n",
                     "# Report\nno section\n", "## Calls I made\n\n"):
            self.assertEqual(calls.parse(none, 1), [], none)

    def test_the_wish_reversing_one(self):
        c = calls.parse(REPORT, 5)
        self.assertEqual(calls.wish_text(c[0]), "Reverse a call step 05 made on its own: it chose Used SQLite instead "
                                                "of a JSON file, because the library grows past 10,000 films. I'd "
                                                "rather have a JSON file.")
        self.assertIn("I'd rather have it the other way.", calls.wish_text(c[2]))

    def test_an_items_calls_and_those_you_reversed(self):
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp)
            (item / "steps").mkdir()
            (item / "steps" / "12-report.md").write_text("## Calls I made\n- A instead of B: c\n", encoding="utf-8")
            (item / "steps" / "05-report.md").write_text(REPORT, encoding="utf-8")
            (item / "steps" / "05-brief.md").write_text("## Calls I made\n- X instead of Y: z\n", encoding="utf-8")
            self.assertEqual([c.key for c in calls.of_item(item)], ["05.1", "05.2", "05.3", "12.1"])
            self.assertEqual(calls.reversed_calls(item), {})
            calls.mark_reversed(item, "12.1", now=5.0)
            self.assertEqual(calls.reversed_calls(item), {"12.1": 5.0})
            self.assertEqual(calls.of_item(Path(tmp) / "nowhere"), [])


class InvestigateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="investigate-"))
        self.item = self.tmp / "plant-pal"
        self.work = self.item / "app"
        (self.work / "engine").mkdir(parents=True)
        (self.item / "steps").mkdir()
        (self.item / "PROPOSAL.md").write_text("# Plant pal\nStatus: APPROVED\n", encoding="utf-8")
        (self.item / "PROGRESS.md").write_text(
            "# Progress: Plant pal\nState: BLOCKED\n## Steps\n- [x] 04 Setup done 2026-12-10\n"
            "- [ ] 05 Watering engine: the schedule (part: engine)\n\n## Notes for the next run\n- the sensor "
            "library needs a licence key\n\n## Question for you\nWhich licence should I use?\n", encoding="utf-8")
        (self.item / "steps" / "05-06-brief.md").write_text("# Brief\n", encoding="utf-8")
        (self.item / "MAP.md").write_text("# Map: Plant pal\n\n## Parts\n- engine: Watering engine | the schedule\n"
                                          "  code: engine/\n- ui: Screens | what you see\n", encoding="utf-8")
        (self.work / ".claude_audits" / "engine").mkdir(parents=True)
        (self.work / ".claude_audits" / "engine" / "AUDIT.md").write_text(
            "---\nscope: engine\nlast_audited_commit: abc1234\n---\n# engine\n", encoding="utf-8")
        (self.item / "alt-1").mkdir()
        (self.item / "alt-1" / "WHY.md").write_text("The free sensor library needs no key, but it can't read "
                                                    "humidity.", encoding="utf-8")
        self.log = self.tmp / "run.jsonl"
        self.log.write_text("\n".join(log_with(("pip install sensorlib", True), ("pytest -q", False),
                                                ("python -m sensorlib --key", True))) + "\n", encoding="utf-8")
        self.eff = rules.effective({"privacy": "strict"}, None, ["Read(//c/Projects/Garden/data/**)"])

    def tearDown(self):
        subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", str(self.tmp)], capture_output=True)

    def test_the_note_holds_what_the_run_knew(self):
        f = investigate.write(self.item, {"kind": "repo", "project": "Garden", "project_path": "C:\\Garden",
                                          "base_commit": "0123456789abcdef"}, self.work, self.eff,
                              phase="step", step=5, log=self.log, had_shell=True)
        text = f.read_text(encoding="utf-8")
        for want in ("# Investigate: Plant pal", "Which licence should I use?", "At step 05, Watering engine",
                     "the sensor library needs a licence key", "3 commands ran; the last 2 that failed",
                     "`pip install sensorlib`", "`python -m sensorlib --key`", "can't read humidity",
                     "05-06-brief.md", "- engine: Watering engine | the schedule", "AUDIT.md` (out of date)",
                     "Garden is private (strict)", "Read(//c/Projects/Garden/data/**)",
                     "a copy of Garden made from commit 0123456789", str(self.item / investigate.ANSWER)):
            self.assertIn(want, text)
        self.assertNotIn("`pytest -q`", text)                                   # it passed
        self.assertNotIn("- ui: Screens", text)                                # not this step's part

    def test_the_chats_answer_and_putting_it_away(self):
        investigate.write(self.item, {"kind": "app"}, self.work, self.eff)
        self.assertIsNone(investigate.answer(self.item))
        (self.item / investigate.ANSWER).write_text("Use the free library; skip humidity.\n", encoding="utf-8")
        self.assertEqual(investigate.answer(self.item)[0], "Use the free library; skip humidity.")
        investigate.put_away(self.item, now=time.mktime((2026, 12, 11, 9, 30, 0, 0, 0, -1)))
        kept = self.item / investigate.OLD / "2026-12-11-093000"
        self.assertEqual(sorted(p.name for p in kept.iterdir()), sorted([investigate.NOTE, investigate.ANSWER]))
        self.assertFalse((self.item / investigate.NOTE).exists())

    def test_every_pass_catches_up(self):
        """An item blocked before part 6 gets its note from its last run; one no longer blocked has it put away."""
        item = {"kind": "app", "last_run": {"phase": "step", "step": 5, "log": str(self.log), "shell": True}}
        investigate.ensure(self.item, item, self.work, self.eff)
        self.assertIn("`pip install sensorlib`", (self.item / investigate.NOTE).read_text(encoding="utf-8"))
        investigate.ensure(self.item, item, self.work, self.eff)               # there: left alone
        progress = self.item / "PROGRESS.md"
        progress.write_text(progress.read_text(encoding="utf-8").replace("State: BLOCKED", "State: ACTIVE"),
                            encoding="utf-8")
        investigate.ensure(self.item, item, self.work, self.eff)
        self.assertFalse((self.item / investigate.NOTE).exists())
        self.assertIsNone(investigate.write(self.item, item, self.work, self.eff))   # not blocked: no note

    def test_no_run_writes_either_file(self):
        protected = idle_runner.lab_protected(self.item, self.work)
        for name in (investigate.NOTE, investigate.ANSWER):
            self.assertIn(str(self.item / name), protected)
        self.assertIn(str(self.item / investigate.OLD / "*"), protected)


class StuckRunTests(unittest.TestCase):
    """A step that blocks: the runner writes INVESTIGATE.md right after it."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="stuck-"))
        proposal = self.tmp / "a.md"
        proposal.write_text("# A garden app\nStatus: APPROVED\n\n## Where it lives\nnew app\n", encoding="utf-8")
        self.lab_dir = self.tmp / "lab"
        lab.setup_item("a", proposal, {}, lab=self.lab_dir)
        self.item_dir = self.lab_dir / "a"
        (self.item_dir / "steps").mkdir()
        (self.item_dir / "steps" / "02-brief.md").write_text("# Brief: step 02\n", encoding="utf-8")
        (self.item_dir / "PROGRESS.md").write_text("State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n\n"
                                                   "## Notes for the next run\n- none\n", encoding="utf-8")
        (self.tmp / "projects.toml").write_text("", encoding="utf-8")
        self.saved = (idle_runner.LAB, claude_run.run)
        idle_runner.LAB = self.lab_dir
        claude_run.run = self.fake_run

    def tearDown(self):
        idle_runner.LAB, claude_run.run = self.saved
        subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", str(self.tmp)], capture_output=True)

    def fake_run(self, spec, cfg, reading, **kw):
        progress = self.item_dir / "PROGRESS.md"
        progress.write_text(progress.read_text(encoding="utf-8").replace("State: ACTIVE", "State: BLOCKED")
                            + "\n## Question for you\nThe sensor needs a licence: which one?\n", encoding="utf-8")
        log = self.tmp / "step.jsonl"
        log.write_text("\n".join(log_with(("pip install sensorlib", True))) + "\n", encoding="utf-8")
        return claude_run.RunResult("r1", "finished", time.time() - 5, time.time(), exit_code=0, log=str(log),
                                    session_id="s1")

    def test_a_blocked_step_leaves_a_note(self):
        task = Task("execute", "A: step 02", 5, {"slug": "a", "proposal": "a.md", "phase": "step", "step": 2,
                                                  "step_text": "b", "interrupted": "", "keep_going": False,
                                                  "brief": "02-brief.md"})
        opts = SimpleNamespace(model=None, effort=None, force=True, test_wrap_up_after=None, test_kill_after=None,
                               projects=str(self.tmp / "projects.toml"))
        st = {"attempts": {"execute:a:step:2": 1}, "meta": {}}          # a retry: no shared start
        record = idle_runner.run_execute(task, DEFAULTS, st, None, opts)
        self.assertTrue(record["ok"])                                    # a question is a finished run
        text = (self.item_dir / investigate.NOTE).read_text(encoding="utf-8")
        self.assertIn("# Investigate: A garden app", text)
        self.assertIn("The sensor needs a licence: which one?", text)
        self.assertIn("`pip install sensorlib`", text)
        self.assertIn("steps\\02-brief.md", text)
        self.assertEqual(lab.load_item(self.item_dir)["last_run"]["log"], str(self.tmp / "step.jsonl"))


if __name__ == "__main__":
    unittest.main()
