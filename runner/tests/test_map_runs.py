"""The map in the build (SPEC.md 5.8, part 2): where map runs sit in the queue, a copy of a project
starting from the project's map, the checks after a run that draws or keeps the map, the prompts,
and the run that draws a registered project's map from its audits."""
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import claude_run                                                # noqa: E402
import idle_runner                                               # noqa: E402
import lab                                                       # noqa: E402
from config import DEFAULTS                                      # noqa: E402
from tasks import Item, Progress, Proposal, Step, plan_execute, plan_tasks  # noqa: E402

MAP = "# Map: T\n\n## Parts\n- core: Core | the heart of it\n  code: core/\n- ui: Screens | what you see\n"
PROGRESS = ("# Progress: T\nState: ACTIVE\n\n## Steps\n- [x] 01 Set up (about 3% of a window)\n"
            "- [ ] 02 Core logic (about 5% of a window)\n- [ ] 03 Screens (about 5% of a window)\n\n"
            "## Notes for the next run\n- none\n")
TAGGED = PROGRESS.replace("Core logic (about 5% of a window)", "Core logic (about 5% of a window) (part: core)") \
                 .replace("Screens (about 5% of a window)", "Screens (about 5% of a window) (part: ui)")


def approved(name="a.md"):
    return Proposal(name, "A", "APPROVED", "your idea", "", None)


def progress(done: int, total: int) -> Progress:
    return Progress("ACTIVE", [Step(n, n <= done, f"step {n}", None) for n in range(1, total + 1)])


class FakeProject:
    def __init__(self, name, stale=(), has_map=False):
        self.name, self.git, self.has_audits, self.stale, self.due = name, True, True, list(stale), []
        self.has_map = has_map


class QueueTests(unittest.TestCase):
    cfg = DEFAULTS

    def test_an_item_planned_before_maps_gets_a_map_run_between_groups(self):
        t = plan_execute([approved()], {"a": Item("a", progress(1, 3), needs_map=True)}, {}, {}, self.cfg)
        self.assertEqual((t.data["phase"], t.cost, t.title), ("map", self.cfg["costs"]["map"], "A: draw the map"))
        mid_group = Item("a", progress(1, 3), briefs={2: "02-03-brief.md"}, needs_map=True)
        self.assertEqual(plan_execute([approved()], {"a": mid_group}, {}, {}, self.cfg).data["phase"], "step")
        tried = plan_execute([approved()], {"a": Item("a", progress(1, 3), needs_map=True)}, {},
                             {"execute:a:map:0": 2}, self.cfg)
        self.assertEqual(tried.data["phase"], "brief")                    # never holds the build up
        self.assertEqual(idle_runner.cost_key({"kind": "execute", "title": "A: draw the map"}), "map")

    def test_a_project_map_comes_after_its_audits_are_current(self):
        items = {"a": Item("a", progress(1, 3), briefs={2: "02-brief.md"})}
        tasks = plan_tasks([], [approved()], {}, {}, 0, self.cfg, 0, items=items,   # a suggestion just made
                           projects=[FakeProject("p", stale=["src"]), FakeProject("q"),
                                     FakeProject("r", has_map=True), FakeProject("s", has_map=None)])
        self.assertEqual([(t.kind, t.data.get("project")) for t in tasks],
                         [("audit", "p"), ("map", "q"), ("execute", None)])
        self.assertEqual(tasks[1].title, "q: draw the map")
        tasks = plan_tasks([], [], {}, {"map:q": 2}, 0, self.cfg, 0, projects=[FakeProject("q")])
        self.assertEqual(tasks, [])


class LabMapTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="maptest-"))
        self.data = self.tmp / "projects"
        self.item_dir = self.tmp / "lab" / "a"
        self.item_dir.mkdir(parents=True)

    def tearDown(self):
        subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", str(self.tmp)], capture_output=True)

    def test_a_copy_of_a_project_starts_from_the_projects_map(self):
        repo = {"kind": "repo", "project": "p"}
        self.assertTrue(lab.map_ready({"kind": "app"}, self.data))
        self.assertFalse(lab.map_ready(repo, self.data))                  # waits for the project's map
        (self.data / "p").mkdir(parents=True)
        (self.data / "p" / "MAP.md").write_text(MAP, encoding="utf-8")
        self.assertTrue(lab.map_ready(repo, self.data))
        self.assertIsNone(lab.start_map(self.item_dir, repo, self.data))
        self.assertEqual((self.item_dir / "MAP.md").read_text(encoding="utf-8"), MAP)
        (self.item_dir / "MAP.md").write_text(MAP + "- more: More | x\n", encoding="utf-8")
        self.assertEqual(lab.start_map(self.item_dir, repo, self.data), MAP + "- more: More | x\n")  # never overwritten

    def test_a_good_map_stays_before_the_plan(self):
        """A plan run cut short after writing MAP.md, before PROGRESS.md: the map stays (Gemini 12-14)."""
        (self.item_dir / "MAP.md").write_text(MAP, encoding="utf-8")
        self.assertEqual(lab.settle_map(self.item_dir, None), "")
        self.assertEqual((self.item_dir / "MAP.md").read_text(encoding="utf-8"), MAP)

    def test_a_broken_map_is_put_back(self):
        (self.item_dir / "PROGRESS.md").write_text(TAGGED, encoding="utf-8")
        self.assertEqual(lab.settle_map(self.item_dir, None), "")         # no map: nothing to check
        (self.item_dir / "MAP.md").write_text(MAP, encoding="utf-8")
        self.assertEqual(lab.settle_map(self.item_dir, None), "")
        (self.item_dir / "MAP.md").write_text("# Map: T\n\n## Parts\nprose\n", encoding="utf-8")
        self.assertIn("so it was removed", lab.settle_map(self.item_dir, None))
        self.assertFalse((self.item_dir / "MAP.md").exists())
        (self.item_dir / "MAP.md").write_text("## Parts\n- Bad Id\n", encoding="utf-8")
        self.assertIn("so it was put back", lab.settle_map(self.item_dir, MAP))
        self.assertEqual((self.item_dir / "MAP.md").read_text(encoding="utf-8"), MAP)
        (self.item_dir / "PROGRESS.md").write_text(TAGGED.replace("(part: ui)", "(part: gone)"), encoding="utf-8")
        self.assertIn("step 03 names the part \"gone\"", lab.settle_map(self.item_dir, MAP))   # noted, kept


class SettleMapRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="maprun-"))
        (self.tmp / "PROGRESS.md").write_text(PROGRESS, encoding="utf-8")

    def tearDown(self):
        subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", str(self.tmp)], capture_output=True)

    def after(self, progress_text: str, map_text: str | None = MAP) -> str:
        (self.tmp / "PROGRESS.md").write_text(progress_text, encoding="utf-8")
        if map_text is not None:
            (self.tmp / "MAP.md").write_text(map_text, encoding="utf-8")
        return idle_runner.settle_map_run(self.tmp, None, PROGRESS)

    def assert_undone(self, note: str, why: str):
        self.assertIn(why, note)
        self.assertEqual((self.tmp / "PROGRESS.md").read_text(encoding="utf-8"), PROGRESS)
        self.assertFalse((self.tmp / "MAP.md").exists())

    def test_tags_only(self):
        self.assertEqual(self.after(TAGGED), "")
        self.assertEqual((self.tmp / "PROGRESS.md").read_text(encoding="utf-8"), TAGGED)

    def test_anything_else_undoes_the_run(self):
        self.assert_undone(self.after(TAGGED.replace("Screens", "Pretty screens")), "beyond the step tags")
        self.assert_undone(self.after(TAGGED.replace("(part: ui)", "(part: gone)")), "names the part \"gone\"")
        self.assert_undone(self.after(PROGRESS), "it tagged no step")
        self.assert_undone(self.after(TAGGED, "## Parts\nnothing\n"), "the map couldn't be read")
        (self.tmp / "MAP.md").unlink(missing_ok=True)
        self.assert_undone(self.after(TAGGED, None), "it wrote no map")


class PromptTests(unittest.TestCase):
    def test_planning_draws_the_map(self):
        v = idle_runner.map_values("plan", {"kind": "app"}, True, False, "app", False)
        self.assertIn("## The map", v["map"])
        self.assertIn("(part: <id>)", v["map"])
        self.assertIn("- <id>: <name> | <one line>", v["map"])           # the format comes along
        self.assertIn("MAP.md", v["map_also"])
        self.assertEqual(v["map_keep"], "")
        text = idle_runner.render_prompt("execute_plan.md", date="d", slug="s", workdir="app", workdir_note="",
                                         rules="r", plan_format="F", read_workdir="", base_line="", attachments="",
                                         **v)
        self.assertNotIn("{{", text)
        self.assertIn("write two files, plus `MAP.md`", text)
        nothing = idle_runner.map_values("plan", {"kind": "repo", "project": "p"}, False, False, "repo", False)
        self.assertEqual((nothing["map"], nothing["map_also"], nothing["map_ticked"]), ("", "", ""))

    def test_a_copy_of_a_project_reshapes_the_projects_map(self):
        v = idle_runner.map_values("outline", {"kind": "repo", "project": "p"}, True, True, "repo", True)
        self.assertIn("It starts as a copy of the map of p", v["map"])
        self.assertIn("except to add their `(part: <id>)` tags", v["map_ticked"])
        self.assertIn(".claude_audits", v["read_code"])
        text = idle_runner.render_prompt("execute_map.md", date="d", slug="s", workdir="repo", workdir_note="",
                                         guide_arrange="", **v)
        self.assertNotIn("{{", text)
        self.assertIn("It starts as a copy of the map of p", text)

    def test_runs_that_change_the_plan_keep_the_tags(self):
        v = idle_runner.map_values("council_revise", {"kind": "app"}, False, True, "app", False)
        self.assertIn("keep the tags", v["map_keep"])
        self.assertEqual(v["map_except"], " except `MAP.md`")
        self.assertEqual(idle_runner.map_values("change", {"kind": "app"}, False, True, "app", False)["map_keep"], "")


class ProjectMapRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="projmap-"))
        self.repo = self.tmp / "p"
        self.repo.mkdir()
        lab.git(self.repo, "init", "-q")
        (self.repo / "core").mkdir()
        (self.repo / "core" / "x.py").write_text("x = 1\n", encoding="utf-8")
        lab.git(self.repo, "add", "-A")
        lab.git(self.repo, "commit", "-q", "-m", "c")
        self.saved = (idle_runner.PROJECT_DATA, idle_runner.projects_for, claude_run.run)
        idle_runner.PROJECT_DATA = self.tmp / "projects"
        idle_runner.projects_for = lambda opts: {"p": {"path": str(self.repo)}}
        claude_run.run = self.fake_run
        self.write, self.specs = MAP, []

    def tearDown(self):
        idle_runner.PROJECT_DATA, idle_runner.projects_for, claude_run.run = self.saved
        subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", str(self.tmp)], capture_output=True)

    def fake_run(self, spec, cfg, reading, **kw):
        self.specs.append(spec)
        if self.write is not None:
            Path(spec.writable[0]).write_text(self.write, encoding="utf-8")
        return claude_run.RunResult("r1", "finished", time.time(), time.time(), exit_code=0)

    def run_task(self, attempts=None):
        from decide import Task
        st = {"attempts": attempts or {}, "meta": {}}
        opts = SimpleNamespace(model=None, effort=None, force=True, test_wrap_up_after=None, test_kill_after=None)
        return idle_runner.execute(Task("map", "p: draw the map", 5, {"project": "p"}), DEFAULTS, st, None, opts), st

    def test_the_map_is_drawn_from_the_audits_into_this_folder(self):
        record, st = self.run_task({"map:p": 1})
        target = self.tmp / "projects" / "p" / "MAP.md"
        self.assertTrue(record["ok"], record["note"])
        self.assertEqual(target.read_text(encoding="utf-8"), MAP)
        spec = self.specs[0]
        self.assertEqual((spec.cwd, spec.add_dirs, spec.writable), (target.parent, [self.repo], [str(target)]))
        self.assertEqual((spec.model, spec.effort), ("opus", "high"))
        self.assertIn("AUDIT_INDEX.md", spec.prompt)
        self.assertNotIn("{{", spec.prompt)
        self.assertEqual(st["attempts"], {})

    def test_a_map_it_cant_read_is_removed(self):
        self.write = "# Map\n\nnothing here\n"
        record, st = self.run_task()
        self.assertFalse(record["ok"])
        self.assertIn("no parts", record["note"])
        self.assertFalse((self.tmp / "projects" / "p" / "MAP.md").exists())
        self.assertEqual(st["attempts"], {"map:p": 1})


if __name__ == "__main__":
    unittest.main()
