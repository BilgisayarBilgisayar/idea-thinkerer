"""Step 126: a first report (`flows\\report.py`), beside the planner's acceptance tests, whose built app these use."""
import support  # noqa: F401

import unittest
from unittest import mock

from acceptance import test_step126 as accept
from acceptance.test_step42 import PROGRESS

from thinkerer.flows import build, gates, needs, registry, report, work_runs
from thinkerer.store import files, history, ideas, journal, timeline
from thinkerer.store import work as work_store

NOW = support.NOW
BUILT = PROGRESS.replace("[ ]", "[x]")


class Case(unittest.TestCase):
    setUp, work, part, keep_up, stage = (accept.Report.setUp, accept.Report.work, accept.Report.part,
                                         accept.Report.keep_up, accept.Report.stage)

    def set_item(self, **changes):
        work_store.update_item(self.ctx, "tuner", "a-tuner", changes)

    def text(self):
        return report.text(self.ctx, self.work(), "Tuner")

    def section(self, name):
        return self.text().partition(f"## {name}\n")[2].partition("\n## ")[0].strip()


class Text(Case):
    def test_every_kind_of_missing_check_in_plain_words(self):
        """Rule 2: each row of what was left unchecked is named, without the program's own names."""
        keys = ("fix-01", "should-01", "settle-01", "unread-01", "acceptance-01", "brief-03")
        self.set_item(unchecked=[{"key": key, "why": "it failed twice"} for key in keys],
                      gaps=[{"where": "plan", "what": "it has no questions section (run r9)", "at": NOW}])
        got = self.section("Not checked")
        for said in ("the check of the fix for steps 01 to 02", "advise", "the second reading of steps 01 to 02",
                     "the second check of the tests for steps 01 to 02", "the check of the instructions for step 03",
                     "it has no questions section", "nobody has checked the code of step 03"):
            self.assertIn(said, got.lower() if said.startswith("nobody") else got)
        for hidden in (*keys, "group-01", "(run", "noted", "gaps", "privacy:", "tests:"):
            self.assertNotIn(hidden, got)

    def test_nothing_left_unchecked(self):
        """Rule 2: with every check made and every promise tested only the final check is named; empty parts say none."""
        self.set_item(owed=[], unchecked=[], gaps=[], noted=[],
                      checks={key: {"at": NOW, "by": "gemini"} for key in ("group-01", "group-03")})
        files.write_json(self.folder / "steps" / "acceptance" / "MANIFEST.json", {"run": "x {files}", "tests": [
            {"file": "one.py", "step": 1, "promises": ["P1", "P2"], "target": "tests/acceptance/test_one.py",
             "sha256": "0" * 64}]})
        files.write_text(work_store.report_path(self.folder, 1), "# Step 01\n\n## Calls I made\n- None\n\n"
                                                                 "## Not tested\nnone\n")
        self.assertEqual(self.section("Not checked"),
                         "- Nobody but its builder has looked at the whole app: the final check isn't built yet.")
        self.assertEqual((self.section("Calls I made"), self.section("Not tested")), ("none", "none"))

    def test_a_plan_from_v1(self):
        """Silent question: no promises, facts or acceptance tests: each section says so in one line."""
        files.write_text(self.folder / "PLAN.md", "# Plan\n")
        files.unlink(self.folder / "steps" / "acceptance" / "MANIFEST.json")
        self.assertEqual(self.section("What was promised"), "The plan names no promises.")
        self.assertEqual(self.section("How to open it"), "The plan doesn't say how to start it.")

    def test_a_program_to_install(self):
        """Rule 2: what to install first is said."""
        files.write_text(self.folder / "PLAN.md", "# Plan\n\n## Build facts\n- Install: Node 22\n"
                                                  "- Start (windows): `dotnet publish` at out/app.exe\n")
        got = self.section("How to open it")
        for said in ("Node 22", "Windows program", "dotnet publish", "out/app.exe"):
            self.assertIn(said, got)

    def test_a_page_that_is_one_file(self):
        """Rule 2: the file the plan names, before an index.html that is only its source; no command to run."""
        files.write_text(self.folder / "PLAN.md", "# Plan\n\n## Build facts\n- Start (page): `node build.js` makes `dist/game.html`\n")
        files.write_text(self.code / "index.html", "<p>source</p>\n")
        files.write_text(self.code / "dist" / "game.html", "<p>x</p>\n")
        self.assertEqual(self.section("How to open it"),
                         f"Open this file in your browser: `{self.code / 'dist' / 'game.html'}`")

    def test_a_key_is_listed_before_the_list_is_cut(self):
        """Rule 2: the privacy gate's list is cut off, so keys and secrets stand first in it."""
        history.output(self.code, "init", "-q")
        mail = "someone" + "@" + "nowhere.org"
        files.write_text(self.code / "a.py", f"{mail}\n" * (gates.MAX_FINDINGS + 5) + "AKIA" + "B" * 16 + "\n")
        got = gates.privacy(self.ctx, self.code, gates.EMPTY_TREE).out.splitlines()
        self.assertIn("a key or secret", got[0])


class Waiting(Case):
    def test_blocked_by_hand(self):
        """Rule 3: a work the user set to BLOCKED waits with its question, and gets no report."""
        files.write_text(self.folder / "PROGRESS.md", BUILT.replace("ACTIVE", "BLOCKED"))
        self.keep_up()
        self.assertEqual((self.part().stage, (self.folder / "REPORT.md").exists()), ("blocked", False))

    def test_a_report_that_raises_stops_no_other(self):
        """Rule 1: one work whose report can't be written doesn't stop the next one's."""
        files.write_json(self.root / "projects" / "amp" / "app.json", {"name": "amp", "kind": "built_here"})
        files.write_text(self.root / "projects" / "amp" / "proposals" / "b-amp.md", "# Amp\nStatus: APPROVED\n")
        other = self.root / "projects" / "amp" / "work" / "b-amp"
        files.write_json(other / "item.json", {"id": "b-amp", "app": "amp", "kind": "app", "created": NOW})
        files.write_text(other / "PROGRESS.md", BUILT)
        ideas.add_decisions(self.ctx, [{"proposal": "b-amp.md", "title": "Amp", "from": "PROPOSED", "to": "APPROVED",
                                        "at": NOW, "learned": False}])
        real = report.write

        def write(ctx, got):
            if got.work.app == "amp":
                raise OSError("no room")
            real(ctx, got)

        with mock.patch.object(report, "write", write), self.assertLogs("thinkerer", "ERROR"):
            self.keep_up()
        self.assertEqual(((self.folder / "REPORT.md").exists(), (other / "REPORT.md").exists()), (True, False))

    def test_the_conversation_points_at_the_report(self):
        """Rule 1: the entry's `ref` is the report, below the app's folder."""
        self.keep_up()
        entry = timeline.read(self.ctx, app="tuner")[0]
        self.assertEqual((entry["who"], (self.records / entry["ref"]).is_file()), ("app", True))

    def test_the_stage_of_a_built_app(self):
        """Rule 3: the sentence names the app and the report's full path; the stage is one the registry accepts."""
        self.keep_up()
        stage = self.stage()
        self.assertEqual(stage.ask, f'"Tuner" is built: try it. How to open it: {self.folder / "REPORT.md"}')
        self.assertEqual(registry.URGENCY["to_try"], registry.URGENCY["try_app"])
        self.assertIsInstance(self.part(), work_runs.Wait)

    def test_a_strict_apps_notification(self):
        """Silent question: a strict app's notification says neither the title nor the path."""
        files.write_text(self.root / "projects.toml", '[projects.tuner]\nprivacy = "strict"\n')
        self.keep_up()
        with mock.patch.object(build, "PARTS", [report.report_part]):
            said = needs.for_notify(self.ctx, [build.FLOW])
        self.assertEqual([(n.title, n.text) for n in said], [("tuner", needs.STRICT_TEXT)])


class Tried(Case):
    def test_it_can_be_taken_back(self):
        """Rule 4: an action in the journal; taking it back makes the work active again, without the message."""
        self.keep_up()
        report.tried(self.ctx, "tuner", "a-tuner", "fine")
        done = next(a for a in journal.actions(self.ctx) if a.kind == "tried")
        journal.take_back(self.ctx, done.id)
        self.assertEqual(self.work().progress.state, "ACTIVE")
        self.assertEqual([e["who"] for e in timeline.read(self.ctx, app="tuner")], ["app"])
        self.assertEqual(self.part().stage, "to_try")

    def test_nothing_said(self):
        """Rule 4: with nothing said the work is done and no message is made up."""
        self.keep_up()
        report.tried(self.ctx, "tuner", "a-tuner", "  ")
        self.assertEqual(self.work().progress.state, "DONE")
        self.assertEqual([e["kind"] for e in timeline.read(self.ctx, app="tuner")], ["report"])


if __name__ == "__main__":
    unittest.main()
