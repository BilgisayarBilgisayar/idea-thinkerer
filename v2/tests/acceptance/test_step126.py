"""Acceptance tests of step 126 (G6b brief, recipe 1.6): a first report.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import unittest

if not (support.CODE / "steps" / "126-report.md").exists():
    raise unittest.SkipTest("step 126 isn't built yet (no v2\\steps\\126-report.md)")

from acceptance.test_step42 import PLAN, PROGRESS  # noqa: E402

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.flows import build, report  # noqa: E402
from thinkerer.store import files, ideas, timeline  # noqa: E402
from thinkerer.store import work as work_store  # noqa: E402

NOW = support.NOW
STEP = """# Step 01

## Built
The store.

## Calls I made
- a list instead of a set: the order matters

## Not tested
The sound of a real string.
"""


class Report(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={}, projects={},
                           clock=support.fixed_clock())
        self.records = self.root / "projects" / "tuner"
        self.folder = self.records / "work" / "a-tuner"
        self.code = self.folder / "app"
        files.write_json(self.records / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here"})
        files.write_text(self.records / "proposals" / "a-tuner.md", "# Tuner\nStatus: APPROVED\nPriority:\n\n## What it is\nx\n")
        files.write_text(self.folder / "PROPOSAL.md", "# Tuner\n\n## What it is\nx\n")
        files.write_json(self.folder / "form.json", {"chosen": ["page"]})
        files.write_json(self.folder / "item.json", {
            "id": "a-tuner", "app": "tuner", "kind": "app", "created": NOW, "last_run": {"id": "r1", "phase": "step"},
            "owed": [{"key": "group-01", "at": NOW, "why": "Gemini's week is used up"}],
            "unchecked": [{"key": "plan", "why": "it failed twice"}],
            "gaps": [{"where": "step-02", "what": "no report", "at": NOW}],
            "checks": {"brief-01": {"at": NOW, "by": "skipped", "run": "no other model can check it"}},
            "noted": ["tests: no test command", "privacy: a key is in what was added", "privacy: store.py:3: a key or secret in the file's name"]})
        files.write_text(self.folder / "PLAN.md", PLAN)
        files.write_text(self.folder / "PROGRESS.md", PROGRESS.replace("[ ]", "[x]"))
        files.write_text(work_store.report_path(self.folder, 1), STEP)
        files.write_text(self.code / "page.py", "x\n")
        files.write_json(self.folder / "steps" / "acceptance" / "MANIFEST.json", {"run": "x {files}", "sealed": NOW, "tests": [
            {"file": "one.py", "step": 1, "promises": ["P2"], "target": "tests/acceptance/test_one.py", "sha256": "0" * 64}]})
        (self.root / "ideas").mkdir()
        ideas.add_decisions(self.ctx, [{"proposal": "a-tuner.md", "title": "Tuner", "from": "PROPOSED", "to": "APPROVED", "at": NOW,
                                        "learned": False}])

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def part(self):
        return report.report_part(self.ctx, self.ctx.config, self.work())

    def keep_up(self):
        """A pass begins, and no other part of the build has something to do."""
        with support.mock.patch.object(build, "PARTS", [report.report_part]):
            for fn in build.FLOW.upkeep:
                fn(self.ctx)

    def stage(self):
        with support.mock.patch.object(build, "PARTS", [report.report_part]):
            return next(build.FLOW.stage(self.ctx, t) for t in build.FLOW.things(self.ctx))

    def test_what_nobody_checked_comes_first(self):
        """RECIPE 4.7, 21.5: a key before all else, then every check that never ran."""
        got = report.text(self.ctx, self.work(), "Tuner")
        self.assertLess(got.index("## Not checked"), got.index("## How to open it"))
        top = got[got.index("## Not checked"):got.index("## How to open it")]
        for said in ("store.py:3: a key or secret", "no other model can check it", "final check", "Gemini's week is used up", "failed twice", "no report", "no test command", "P1"):
            self.assertIn(said, top)
        self.assertLess(top.index("a key or secret"), top.index("final check"))
        self.assertNotIn("group-01", got)

    def test_the_promises_and_the_calls(self):
        """RECIPE 6.4: each promise with its test, or that it is the user's to judge."""
        got = report.text(self.ctx, self.work(), "Tuner")
        promised = got[got.index("## What was promised"):]
        lines = {n: next(line for line in promised.splitlines() if n in line) for n in ("P1", "P2", "P3")}
        self.assertIn("no test", lines["P1"])
        self.assertIn("test_one.py", lines["P2"])
        self.assertIn("for you to judge", lines["P3"])
        self.assertIn("a list instead of a set", got)
        self.assertIn("The sound of a real string.", got)

    def test_how_to_open_it(self):
        """A page that needs its program: the folder, the command, the address; one that doesn't: its file."""
        got = report.text(self.ctx, self.work(), "Tuner")
        for said in (str(self.code), "python3 -m app --port 8123", "http://127.0.0.1:8123/"):
            self.assertIn(said, got)
        files.write_text(self.code / "index.html", "<p>x</p>\n")
        self.assertIn(str(self.code / "index.html"), report.text(self.ctx, self.work(), "Tuner"))

    def test_it_is_written_once_and_waits_to_be_tried(self):
        """Step 126: only when every step is ticked; the conversation says it is there."""
        files.write_text(self.folder / "PROGRESS.md", PROGRESS)
        self.keep_up()
        self.assertFalse((self.folder / "REPORT.md").exists())
        self.assertIsNone(self.part())
        files.write_text(self.folder / "PROGRESS.md", PROGRESS.replace("[ ]", "[x]"))
        self.assertEqual(self.part().stage, "building")
        self.assertIs(build.PARTS[-1], report.report_part)
        busy = support.mock.Mock(return_value=build.Wait("building"))
        with support.mock.patch.object(build, "PARTS", [busy, report.report_part]):         # an owed check, or a fix
            for fn in build.FLOW.upkeep:
                fn(self.ctx)
        self.assertFalse((self.folder / "REPORT.md").exists())
        self.keep_up()
        files.write_text(self.folder / "REPORT.md", "mine\n")
        self.keep_up()
        self.assertEqual(files.read_text(self.folder / "REPORT.md"), "mine\n")
        self.assertEqual([e["kind"] for e in timeline.read(self.ctx, app="tuner")], ["report"])
        self.assertEqual(self.part().stage, "to_try")
        stage = self.stage()
        self.assertEqual((stage.name, stage.waits_for), ("to_try", "user"))
        self.assertIn("REPORT.md", stage.ask)

    def test_tried(self):
        """B036: the user tried it, so the work is done and gets nothing more."""
        with self.assertRaises(work_store.WorkError):
            report.tried(self.ctx, "tuner", "a-tuner")
        self.keep_up()
        report.tried(self.ctx, "tuner", "a-tuner", "the buttons are too small")
        self.assertEqual(self.work().progress.state, "DONE")
        said = timeline.read(self.ctx, app="tuner")[-1]
        self.assertEqual((said["who"], "too small" in said["text"]), ("you", True))
        self.assertEqual((self.stage().name, build.FLOW.tasks(self.ctx, self.ctx.config, NOW)), ("done", []))
        with self.assertRaises(work_store.WorkError):
            report.tried(self.ctx, "tuner", "a-tuner")


if __name__ == "__main__":
    unittest.main()
