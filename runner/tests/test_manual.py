"""An app's manual (manual.py, NEXT-PLAN 4): what a page must be to be kept, asking for one, where it
sits in the queue, and the run that writes it for a project or for work in development."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from helpers import wipe  # noqa: E402

import claude_run                                                # noqa: E402
import idle_runner                                               # noqa: E402
import lab                                                       # noqa: E402
import manual                                                    # noqa: E402
from config import DEFAULTS                                      # noqa: E402
from decide import Task                                          # noqa: E402
from tasks import plan_tasks                                     # noqa: E402

GOOD = ("<!DOCTYPE html><html><head><style>body{color:red}</style></head><body><h1>M</h1>"
        "<svg viewBox='0 0 10 10' role='img' aria-label='x'><circle r='3'/></svg>"
        "<math display='block'><mi>x</mi></math><a href='https://en.wikipedia.org/wiki/SVD'>more</a>"
        "<img src='data:image/png;base64,AA=='></body></html>")


class PageTests(unittest.TestCase):
    def test_a_good_page_is_kept(self):
        self.assertEqual(manual.problems(GOOD), [])

    def test_what_a_page_may_not_hold(self):
        for bad, why in ((GOOD.replace("</body>", "<script>x()</script></body>"), "script"),
                         (GOOD.replace("<h1>", '<h1 onclick="x()">'), "event handler"),
                         (GOOD.replace("data:image/png;base64,AA==", "https://x.org/a.png"), "internet"),
                         (GOOD.replace("<style>", "<style>@import 'https://f.org/a.css';"), "internet"),
                         (GOOD.replace("<h1>M</h1>", "<iframe src='x.html'></iframe>"), "internet"),
                         (GOOD.replace("<a href='https", "<a href='javascript:x()' title='https"), "script"),
                         (GOOD[:200], "whole page")):
            found = manual.problems(bad)
            self.assertTrue(found, bad)
            self.assertIn(why, found[0], bad)

    def test_settle_keeps_a_good_page_and_puts_back_a_bad_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            where = Path(tmp)
            self.assertEqual(manual.settle(where, None), "it wrote no manual")
            (where / manual.MANUAL).write_text(GOOD, encoding="utf-8")
            self.assertEqual(manual.settle(where, None, "abc123", now=5.0), "")
            self.assertEqual(manual.info(where), {"written": 5.0, "commit": "abc123"})
            (where / manual.MANUAL).write_text(GOOD.replace("</body>", "<script></script></body>"), encoding="utf-8")
            self.assertIn("put back", manual.settle(where, GOOD, "def"))
            self.assertEqual((where / manual.MANUAL).read_text(encoding="utf-8"), GOOD)
            self.assertEqual(manual.info(where)["commit"], "abc123")           # the kept one's record stays
            (where / manual.MANUAL).write_text("<html>", encoding="utf-8")
            self.assertIn("removed", manual.settle(where, None))
            self.assertIsNone(manual.info(where))

    def test_asks_oldest_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder, at in (("projects/p", 30), ("lab/a", 10), ("projects/q", 20)):
                (root / folder).mkdir(parents=True)
                (root / folder / manual.ASK).write_text(json.dumps({"asked": at}), encoding="utf-8")
            self.assertEqual(manual.asks(root / "projects", root / "lab"),
                             [{"slug": "a"}, {"project": "q"}, {"project": "p"}])
            manual.drop_ask(root / "lab" / "a")
            self.assertEqual(manual.asks(root / "projects", root / "nowhere"), [{"project": "q"}, {"project": "p"}])


class QueueTests(unittest.TestCase):
    def test_your_manual_comes_before_new_proposals(self):
        tasks = plan_tasks([("your idea", "an idea")], [], {}, {}, None, DEFAULTS, time.time(),
                           manuals=[{"project": "p"}, {"slug": "a"}])
        self.assertEqual([(t.kind, t.title) for t in tasks][:3],
                         [("manual", "p: write the manual"), ("manual", "a: write the manual"), ("propose", "an idea")])
        self.assertEqual(tasks[0].cost, DEFAULTS["costs"]["manual"])
        self.assertEqual(idle_runner.task_targets(tasks[0]), {"p"})
        done = plan_tasks([], [], {}, {"manual:p": 3}, None, DEFAULTS, time.time(), manuals=[{"project": "p"}])
        self.assertEqual([t for t in done if t.kind == "manual"], [])       # tried enough


class RunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="manual-"))
        self.repo = self.tmp / "p"
        self.repo.mkdir()
        lab.git(self.repo, "init", "-q")
        (self.repo / "core.py").write_text("x = 1\n", encoding="utf-8")
        (self.repo / ".claude_audits").mkdir()
        lab.git(self.repo, "add", "-A")
        lab.git(self.repo, "commit", "-q", "-m", "c")
        self.saved = (idle_runner.PROJECT_DATA, idle_runner.LAB, idle_runner.projects_for, claude_run.run)
        self.addCleanup(self.restore)
        idle_runner.PROJECT_DATA, idle_runner.LAB = self.tmp / "projects", self.tmp / "lab"
        idle_runner.projects_for = lambda opts: {"p": {"path": str(self.repo)}}
        claude_run.run = self.fake_run
        self.write, self.specs = GOOD, []

    def restore(self):
        idle_runner.PROJECT_DATA, idle_runner.LAB, idle_runner.projects_for, claude_run.run = self.saved
        wipe(self.tmp)

    def fake_run(self, spec, cfg, reading, **kw):
        self.specs.append(spec)
        if self.write is not None:
            Path(spec.writable[0]).write_text(self.write, encoding="utf-8")
        return claude_run.RunResult("r1", "finished", time.time(), time.time(), exit_code=0)

    def run_task(self, data, attempts=None):
        st = {"attempts": attempts or {}, "meta": {}}
        opts = SimpleNamespace(model=None, effort=None, force=True, test_wrap_up_after=None, test_kill_after=None)
        name = data.get("project") or data.get("slug")
        return idle_runner.execute(Task("manual", f"{name}: write the manual", 8, data), DEFAULTS, st, None, opts), st

    def test_a_projects_manual_is_written_beside_its_map(self):
        where = self.tmp / "projects" / "p"
        manual.ask(where)
        (where / "MAP.md").write_text("# Map: P\n", encoding="utf-8")
        record, st = self.run_task({"project": "p"}, {"manual:p": 1})
        self.assertTrue(record["ok"], record["note"])
        self.assertEqual((where / manual.MANUAL).read_text(encoding="utf-8"), GOOD)
        self.assertFalse(manual.asked(where))
        self.assertEqual(st["attempts"], {})
        self.assertEqual(manual.info(where)["commit"], lab.head(self.repo)[:10])
        spec = self.specs[0]
        self.assertEqual((spec.cwd, spec.add_dirs, spec.writable), (where, [self.repo], [str(where / manual.MANUAL)]))
        self.assertEqual((spec.model, spec.effort), ("opus", "high"))
        for text in ("MAP.md", ".claude_audits", "class=\"hero\"", lab.head(self.repo)[:10]):
            self.assertIn(text, spec.prompt)
        self.assertNotIn("{{", spec.prompt)
        self.assertNotIn("A manual is there already", spec.prompt)
        self.run_task({"project": "p"})                                      # a refresh says so
        self.assertIn("A manual is there already", self.specs[1].prompt)

    def test_a_page_that_cant_be_kept_leaves_the_old_one(self):
        where = self.tmp / "projects" / "p"
        manual.ask(where)
        (where / manual.MANUAL).write_text(GOOD, encoding="utf-8")
        self.write = GOOD.replace("</body>", "<script>x()</script></body>")
        record, st = self.run_task({"project": "p"})
        self.assertFalse(record["ok"])
        self.assertIn("it has a script", record["note"])
        self.assertEqual((where / manual.MANUAL).read_text(encoding="utf-8"), GOOD)
        self.assertTrue(manual.asked(where))                                 # tried again later
        self.assertEqual(st["attempts"], {"manual:p": 1})
        record, st = self.run_task({"project": "p"}, {"manual:p": 2})         # the last try: the ask ends
        self.assertFalse(manual.asked(where))
        self.assertEqual(st["attempts"], {})

    def test_work_in_development_reads_its_own_records(self):
        item = self.tmp / "lab" / "a"
        (item / "app").mkdir(parents=True)
        (item / "item.json").write_text(json.dumps({"slug": "a", "kind": "app"}), encoding="utf-8")
        (item / "GUIDE.md").write_text("# Guide\n", encoding="utf-8")
        record, _ = self.run_task({"slug": "a"})
        self.assertTrue(record["ok"], record["note"])
        spec = self.specs[0]
        self.assertEqual((spec.cwd, spec.add_dirs), (item, []))              # its code is inside its folder
        self.assertIn("GUIDE.md", spec.prompt)
        self.assertNotIn("PROPOSAL.md", spec.prompt)                         # only the records that exist
        self.assertEqual(record["file"], "lab/a/MANUAL.html")

    def test_no_code_no_run(self):
        manual.ask(self.tmp / "lab" / "b")
        record, _ = self.run_task({"slug": "b"})
        self.assertFalse(record["ok"])
        self.assertEqual(self.specs, [])
        self.assertFalse(manual.asked(self.tmp / "lab" / "b"))


if __name__ == "__main__":
    unittest.main()
