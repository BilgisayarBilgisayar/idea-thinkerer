"""Acceptance tests of step 125 (G6 brief, recipe 1.6): the flow of a build.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import unittest

if not (support.CODE / "steps" / "125-report.md").exists():
    raise unittest.SkipTest("step 125 isn't built yet (no v2\\steps\\125-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import phases, queue  # noqa: E402
from thinkerer.engine.decide import Task  # noqa: E402
from thinkerer.engine.phases import RunResult, Settled  # noqa: E402
from thinkerer.flows import build, registry, work_runs  # noqa: E402
from thinkerer.store import apps, files, ideas, timeline  # noqa: E402

NOW = support.NOW


class Base(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        (self.root / "ideas").mkdir()
        self.parts = support.mock.patch.object(build, "PARTS", [self.part])
        self.parts.start()
        self.addCleanup(self.parts.stop)
        self.says = {}

    def part(self, ctx, cfg, work):
        """In place of the later steps: a run is due, unless `says` has something else for the work."""
        got = self.says.get(work.id, "run")
        if isinstance(got, Exception):
            raise got
        if got != "run":
            return got
        found = next(b for b in work_runs.builds(ctx) if b.work.id == work.id)
        return work_runs.task(ctx, cfg, found, "plan", "plan the steps")

    def add(self, app, stem, *, status="APPROVED", priority="", at=NOW - 100, by_user=True, begun=False, **item):
        records = self.root / "projects" / app
        files.write_json(records / "app.json", {"name": app, "title": app.title(), "kind": "built_here"})
        files.write_text(records / "proposals" / f"{stem}.md",
                         f"# {stem} it\nStatus: {status}\nOrigin: Your ideas\nPriority: {priority}\n\n## What it is\nx\n")
        files.write_json(records / "work" / stem / "item.json", {
            "id": stem, "app": app, "kind": "app", "created": at, "last_run": {"at": at, "ok": True} if begun else None, **item})
        if by_user:
            ideas.add_decisions(self.ctx, [{"proposal": f"{stem}.md", "title": stem, "from": "PROPOSED", "to": status,
                                            "at": at, "learned": False}])

    def names(self):
        return [t.work for t in build.FLOW.tasks(self.ctx, self.ctx.config, NOW)]


class Order(Base):
    def test_only_what_the_user_approved(self):
        """Safety: a word a run wrote into a proposal builds nothing, nor does an app that is still being made; a fresh UI or test approval in the timeline does."""
        self.add("tuner", "a-tuner")
        self.add("demo", "a-demo", by_user=False)
        timeline.append(self.ctx, {"who": "you", "kind": "decision", "text": 'Approved "a-demo".', "approves": "a-demo"},
                        app="demo")
        self.add("radio", "a-radio", by_user=False)
        self.add("clock", "a-clock", status="REJECTED")
        self.add("lamp", "a-lamp")
        files.write_json(self.root / "projects" / "lamp" / "app.json", {"name": "lamp", "title": "Lamp", "kind": "built_here",
                                                                        "approving": {"proposal": "a-lamp"}})
        self.assertEqual(self.names(), ["a-tuner", "a-demo"])

    def test_priority_then_the_time_of_the_yes(self):
        """Q051: the lower number first and none last, then the older yes."""
        self.add("a", "late", at=NOW - 10)
        self.add("b", "early", at=NOW - 90)
        self.add("c", "first", priority="1", at=NOW - 5)
        self.assertEqual([b.work.id for b in work_runs.builds(self.ctx)], ["first", "early", "late"])
        task = build.FLOW.tasks(self.ctx, self.ctx.config, NOW)[0]
        self.assertEqual((task.kind, task.band, task.target, task.app, task.work, task.phase),
                         ("execute", queue.BANDS["builds"], "first", "c", "first", "plan"))

    def test_a_finished_one_gets_nothing(self):
        """`State: DONE` ends it; it is no active work any more."""
        self.add("tuner", "a-tuner", begun=True)
        files.write_text(self.root / "projects" / "tuner" / "work" / "a-tuner" / "PROGRESS.md",
                         "# Progress\nState: DONE\n\n## Steps\n- [x] 01 all of it (about 3%)\n")
        self.assertEqual(self.names(), [])
        self.assertEqual(dict(build.FLOW.active(self.ctx)), {})

    def test_one_whose_approval_isnt_finished(self):
        """Safety: the mark of an approval that a power cut stopped names it, so nothing is built before the next pass."""
        self.add("tuner", "a-tuner")
        self.add("tuner", "b-tuner")
        files.write_json(self.root / "state" / "approval.json", {"app": "tuner", "stem": "b-tuner"})
        self.assertEqual(self.names(), ["a-tuner"])

    def test_a_work_that_names_a_strict_app(self):
        """Safety: the app you have stays as you set it, but this work's runs and checks stay on Claude."""
        apps.save_app(self.ctx, {"name": "quiet", "title": "Quiet Lab", "kind": "your_folder", "folder": None})
        files.write_text(self.root / "projects.toml", '[projects.quiet]\nprivacy = "strict"\n')
        self.ctx.projects = apps.read_projects(self.ctx)
        for name in ("plain", "words", "file"):
            self.add(name, f"a-{name}")
            files.write_text(self.root / "projects" / name / "work" / f"a-{name}" / "PROPOSAL.md",
                             "# x\nStatus: APPROVED\n\nLike Quiet Lab does it.\n" if name == "words" else "# x\nStatus: APPROVED\n")
        files.write_json(self.root / "projects" / "file" / "work" / "a-file" / "attachments" / "index.json",
                         [{"name": "a.png", "kind": "file", "note": "from quiet lab"}])
        got = {t.work: t.privacy for t in build.FLOW.tasks(self.ctx, self.ctx.config, NOW)}
        self.assertEqual(got, {"a-plain": "normal", "a-words": "strict", "a-file": "strict"})
        shown = {t.app: t.private for t in build.FLOW.things(self.ctx)}
        self.assertEqual(shown, {"plain": False, "words": True, "file": True})

    def test_one_that_raises_stops_only_itself(self):
        """The others go on, and the pass isn't stopped."""
        self.add("a", "bad", priority="1")
        self.add("b", "good")
        self.says["bad"] = RuntimeError("x")
        with self.assertLogs("thinkerer", "WARNING"):
            self.assertEqual(self.names(), ["good"])


class Slots(Base):
    def test_who_is_active(self):
        """E59: a work that has begun is building, or waiting when it waits for the user; the registry hands it on."""
        self.add("a", "one", begun=True)
        self.add("b", "two", begun=True)
        self.add("c", "three")
        self.says["two"] = work_runs.Wait("blocked", {"question": "Which?"}) if "question" in build.FLOW.stages["blocked"].ask \
            else work_runs.Wait("blocked")
        self.assertEqual(dict(build.FLOW.active(self.ctx)), {"a/one": "building", "b/two": "waiting"})
        self.assertEqual(dict(registry.hooks().active(self.ctx)), {"a/one": "building", "b/two": "waiting"})

    def test_the_next_starts_while_the_first_waits(self):
        """E59, RECIPE 14.5: at most one building and one waiting, never a third."""
        new = [Task("execute", "new", 1.0, band=9, app="c", work="new")]
        self.assertEqual(queue.limit_active(new, {"a/one": "building"}, 2), [])
        self.assertEqual(queue.limit_active(new, {"a/one": "waiting"}, 2), new)
        self.assertEqual(queue.limit_active(new, {"a/one": "waiting", "b/two": "building"}, 2), [])
        self.assertEqual(queue.limit_active(new, {}, 1), new)


class Runs(Base):
    def task(self):
        self.add("tuner", "a-tuner")
        self.folder = self.root / "projects" / "tuner" / "work" / "a-tuner"
        return build.FLOW.tasks(self.ctx, self.ctx.config, NOW)[0]

    def result(self, stop):
        return RunResult(run_id="r1", stop=stop, started=NOW, ended=NOW + 60)

    def test_a_run_gets_its_own_works_folder(self):
        """Safety: the work's folder and nothing round it; its code folder is made; the rules are of these folders."""
        got = work_runs.setup(self.ctx, self.task())
        self.assertEqual((got.cwd, got.add_dirs, got.workdir), (self.folder, [], self.folder / "app"))
        self.assertTrue((self.folder / "app" / ".git").is_dir())
        self.assertEqual(got.work_dir, self.folder)

    def test_an_app_with_no_code_says_so(self):
        """A work on an app that has neither a folder nor a copy: no run, no try, and the reason names the app."""
        task = self.task()
        files.write_json(self.folder / "item.json", {"id": "a-tuner", "app": "tuner", "kind": "repo", "project": "tuner"})
        self.assertTrue(issubclass(work_runs.NotNow, phases.CantStart))
        with self.assertRaises(work_runs.NotNow) as said:
            work_runs.setup(self.ctx, task)
        self.assertIn("tuner", str(said.exception))

    def test_the_end_of_a_run(self):
        """B045: a cut run leaves its note in PROGRESS.md, once; a finished one doesn't; a work that is gone gets nothing."""
        task = self.task()
        path = self.folder / "PROGRESS.md"
        files.write_text(path, "# Progress\nState: ACTIVE\n\n## Notes for the next run\n")
        take = lambda work: Settled(False, "not finished")          # noqa: E731
        work_runs.settle(self.ctx, task, self.result("finished"), "plan", take)
        self.assertNotIn("r1", files.read_text(path))
        work_runs.settle(self.ctx, task, self.result("wrap-up: the quota"), "plan", take)
        self.assertEqual(files.read_text(path).count("r1"), 1)
        (self.folder / "item.json").unlink()
        self.assertFalse(work_runs.settle(self.ctx, task, self.result("finished"), "plan", lambda w: Settled(True)).ok)


if __name__ == "__main__":
    unittest.main()
