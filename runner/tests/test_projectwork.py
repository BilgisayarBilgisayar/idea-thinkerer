"""Every project (SPEC.md 5.8, part 5; 5.9): merging an idea's map into the project's, the change run
on a project's page (small: a request; bigger: a short proposal; unclear: a question), the request run
and the commit it puts in the app's copy, your folder taking it or Leave it out, an idea about a
project going into the copy, growing folders, and where all of this sits in the queue. Throwaway repos
and fake runs only."""
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from helpers import wipe  # noqa: E402

import audits                                                    # noqa: E402
import claude_run                                                # noqa: E402
import copies                                                    # noqa: E402
import idle_runner                                               # noqa: E402
import lab                                                       # noqa: E402
import maps                                                      # noqa: E402
import projectwork                                               # noqa: E402
from config import DEFAULTS                                      # noqa: E402
from decide import Task                                          # noqa: E402
from tasks import Proposal, plan_tasks                           # noqa: E402

ID = ["-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=NUL"]
MAP = ("# Map: P\n\n## Parts\n- core: Core | the heart of it\n  code: core/\n- ui: Screens | what you see\n"
       "  code: ui/\n\n## Connections\n- ui -> core: asks\n")

LOOKS = ("What I understood: you want the app to look less plain.\n\n### What it touches\n- Screens: every one\n"
         "### Proposal\nTitle: A new look for P\nCost: about 15% of a 5-hour window over 3 steps\n\nSize: bigger\n"
         "Outcome: looks")


def git(cwd, *args):
    return subprocess.run(["git", *ID, *args], cwd=cwd, capture_output=True, check=True).stdout.decode().strip()


def make_repo(root: Path) -> None:
    root.mkdir(parents=True)
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "core.autocrlf", "false")
    (root / "core").mkdir()
    (root / "core" / "x.py").write_text("x = 1\n", encoding="utf-8")
    (root / "ui").mkdir()
    (root / "ui" / "y.py").write_text("y = 1\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "start")


def answer(body: str) -> str:
    return f"# Your change\n\n## Your wish (2026-12-11)\n\nThe totals are wrong.\n\n## My answer (2026-12-11)\n{body}\n"


SMALL = ("What I understood: the totals add the wrong column.\n\n### What it touches\n- Core: the sum\n"
         "### What the run does\nFix core/x.py and add a test.\n\nSize: small (about 3%)\nOutcome: applied")
BIGGER = ("What I understood: you want a whole new report screen.\n\n### What it touches\n- Screens: a new one\n"
          "### Proposal\nTitle: A report screen\nWhat it is: A screen that shows the totals by month.\n"
          "Cost: about 20% of a 5-hour window over 4 steps\nRisks: the old screens move.\n\nSize: bigger\n"
          "Outcome: asks")


class MergeTests(unittest.TestCase):
    def test_the_ideas_changes_go_into_the_projects_map(self):
        base = maps.parse(MAP)
        ours = maps.parse(MAP.replace("the heart of it", "the heart"))           # changed on the project meanwhile
        theirs = maps.parse(MAP.replace("what you see", "every screen").replace(
            "  code: ui/\n", "  code: ui/\n- report: Report | totals by month\n").replace(
            "- ui -> core: asks\n", "- ui -> core: asks\n- report -> core: reads\n"))
        m, conflicts = maps.merge(base, ours, theirs)
        self.assertEqual(conflicts, [])
        self.assertEqual((m.index["core"].line, m.index["ui"].line), ("the heart", "every screen"))
        self.assertIn("report", m.index)
        self.assertEqual([(c.a, c.b) for c in m.connections], [("ui", "core"), ("report", "core")])
        self.assertEqual(maps.problems(maps.render(m)), [])

    def test_both_sides_changed_the_same_thing(self):
        base = maps.parse(MAP)
        m, conflicts = maps.merge(base, maps.parse(MAP.replace("what you see", "mine")),
                                  maps.parse(MAP.replace("what you see", "theirs")))
        self.assertEqual(m.index["ui"].line, "mine")                               # the project's stays
        self.assertEqual(len(conflicts), 1)
        m, conflicts = maps.merge(base, maps.parse(MAP.replace("what you see", "mine")),
                                  maps.parse(MAP.replace("- ui: Screens | what you see\n  code: ui/\n", "")
                                             .replace("- ui -> core: asks\n", "")))
        self.assertIn("ui", m.index)                                               # removed there, changed here
        self.assertIn("removed", conflicts[0])

    def test_a_part_removed_by_the_idea_goes(self):
        theirs = maps.parse(MAP.replace("- ui: Screens | what you see\n  code: ui/\n", "")
                            .replace("\n## Connections\n- ui -> core: asks\n", ""))
        m, conflicts = maps.merge(maps.parse(MAP), maps.parse(MAP), theirs)
        self.assertEqual((list(m.index), m.connections, conflicts), (["core"], [], []))

    def test_moves_that_would_nest_a_part_in_itself_end_at_the_top(self):
        base = maps.parse("# Map\n\n## Parts\n- a: A\n- b: B\n")
        ours = maps.parse("# Map\n\n## Parts\n- a: A\n  - b: B\n")
        theirs = maps.parse("# Map\n\n## Parts\n- b: B\n  - a: A\n")
        m, _ = maps.merge(base, ours, theirs)
        self.assertEqual(maps.problems(maps.render(m)), [])
        self.assertEqual(sorted(m.index), ["a", "b"])


class ParsingTests(unittest.TestCase):
    def test_size_offer_and_parts(self):
        self.assertEqual(projectwork.size(SMALL), ("small", 3.0))
        self.assertEqual(projectwork.size(BIGGER), ("bigger", None))
        self.assertEqual(projectwork.size("Outcome: asks"), ("", None))
        offer = projectwork.offer(BIGGER)
        self.assertEqual(offer["title"], "A report screen")
        self.assertIn("4 steps", offer["cost"])
        self.assertEqual(projectwork.offer(SMALL), {})
        self.assertEqual(projectwork.touched(SMALL, maps.parse(MAP)), ["core"])
        self.assertEqual(projectwork.touched("### What it touches\n- **ui**: x\n", maps.parse(MAP)), ["ui"])


class ProjectChangeRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="projchange-"))
        self.repo = self.tmp / "p"
        make_repo(self.repo)
        self.folder = self.tmp / "projects" / "p"
        self.folder.mkdir(parents=True)
        (self.folder / "MAP.md").write_text(MAP, encoding="utf-8")
        lab.keep_answered(self.folder)
        self.saved = (idle_runner.PROJECT_DATA, idle_runner.projects_for, claude_run.run)
        idle_runner.PROJECT_DATA = self.tmp / "projects"
        idle_runner.projects_for = lambda opts: {"p": {"path": str(self.repo)}}
        claude_run.run = self.fake_run
        self.reply, self.map, self.specs = SMALL, None, []

    def tearDown(self):
        idle_runner.PROJECT_DATA, idle_runner.projects_for, claude_run.run = self.saved
        wipe(self.tmp)

    def fake_run(self, spec, cfg, reading, **kw):
        self.specs.append(spec)
        start = time.time()
        change = self.folder / "CHANGE.md"
        change.write_text(change.read_text(encoding="utf-8") + f"\n## My answer (2026-12-11)\n{self.reply}\n",
                          encoding="utf-8")
        if self.map is not None:
            (self.folder / "MAP.md").write_text(self.map, encoding="utf-8")
        return claude_run.RunResult("r1", "finished", start - 1, time.time(), exit_code=0)

    def run_change(self, attempts=None):
        st = {"attempts": attempts or {}, "meta": {}}
        opts = SimpleNamespace(model=None, effort=None, force=True, test_wrap_up_after=None, test_kill_after=None)
        key = lab.change_key(self.folder)
        task = Task("project_change", "p: answer your request", 6, {"project": "p", "key": key})
        return idle_runner.execute(task, DEFAULTS, st, None, opts), st

    def test_a_small_clear_request_waits_for_its_run(self):
        lab.wish(self.folder, "The totals are wrong.", [], "2026-12-11")
        self.map = MAP.replace("the heart of it", "the heart of it, adding the right column")
        record, st = self.run_change()
        self.assertTrue(record["ok"], record["note"])
        spec = self.specs[0]
        self.assertEqual((spec.cwd, spec.add_dirs), (self.folder, [self.repo]))
        self.assertEqual(spec.writable, [str(self.folder / "CHANGE.md"), str(self.folder / "MAP.md")])
        self.assertNotIn("{{", spec.prompt)
        self.assertIn("the app's own copy of it", spec.prompt)
        (r,) = projectwork.load(self.folder)
        self.assertEqual((r["id"], r["state"], r["size"], r["parts"]), (1, "waiting", 3.0, ["core"]))
        self.assertIn("wrong column", r["understood"])
        self.assertIn("adding the right column", (self.folder / "MAP.md").read_text(encoding="utf-8"))
        self.assertEqual(lab.change_state(self.folder), "")                    # answered and archived
        self.assertEqual(lab.change_history(self.folder)[0]["outcome"], "request")
        self.assertEqual(idle_runner.cost_key(record), "change")
        # Discard puts the map back as it was before the request
        self.assertIn("back as it was", projectwork.discard(self.folder, 1))
        self.assertEqual((self.folder / "MAP.md").read_text(encoding="utf-8"), MAP)

    def test_a_bigger_one_is_a_short_proposal(self):
        lab.wish(self.folder, "I want a report screen.", [], "2026-12-11")
        self.reply = BIGGER
        self.map = MAP + "- report: Report | x\n"                              # it may not change the map
        record, _ = self.run_change()
        self.assertTrue(record["ok"], record["note"])
        self.assertEqual((self.folder / "MAP.md").read_text(encoding="utf-8"), MAP)
        self.assertEqual(lab.change_state(self.folder), "asks")
        self.assertEqual(projectwork.pending_offer(self.folder)["title"], "A report screen")
        self.assertEqual(projectwork.load(self.folder), [])
        proposals = self.tmp / "ideas" / "proposals"
        name = projectwork.approve_offer(self.folder, "p", proposals, "2026-12-11")
        text = (proposals / name).read_text(encoding="utf-8")
        self.assertIn("Status: APPROVED", text)
        self.assertIn("Origin: your request on p", text)
        self.assertIn("I want a report screen.", text)                         # the conversation as notes
        self.assertEqual(lab.where_it_lives(text, {"p": {}}), "p")
        self.assertEqual(lab.change_state(self.folder), "")
        self.assertIsNone(projectwork.pending_offer(self.folder))
        self.assertEqual(lab.change_history(self.folder)[0]["outcome"], "approved")

    def test_a_new_look_is_drawn_not_described(self):
        """The user's request of 2026-12-16: a new look gets no proposal in words; the change run says
        "looks", the next run draws three, every screen with a UI of its own on a page of its own."""
        lab.wish(self.folder, "It looks plain, give it a new look.", [], "2026-12-16")
        self.reply = LOOKS
        record, _ = self.run_change()
        self.assertTrue(record["ok"], record["note"])
        self.assertIn("draws three looks", record["note"])
        self.assertEqual((lab.change_state(self.folder), projectwork.looks_state(self.folder)), ("asks", "draw"))
        self.assertIsNone(projectwork.pending_offer(self.folder))              # nothing to approve in words
        self.assertIn("Outcome: looks", self.specs[0].prompt)
        # the queue: the looks are drawn next
        pa = SimpleNamespace(name="p", git=True, change="asks", looks="draw", change_key=7)
        from tasks import plan_project_changes
        (task,) = plan_project_changes([pa], {}, DEFAULTS)
        self.assertEqual((task.kind, task.data), ("project_looks", {"project": "p", "key": 7}))
        self.assertEqual(plan_project_changes([pa], {"project_looks:p:7": 2}, DEFAULTS), [])   # tried twice
        design = self.folder / "design"
        shots_taken = []

        def draw(spec, cfg, reading, **kw):
            self.specs.append(spec)
            start = time.time()
            design.mkdir(exist_ok=True)
            (design / "looks.md").write_text("## Look 1: A\n## Look 2: B\n## Look 3: C\n", encoding="utf-8")
            for n in (1, 2, 3):
                (design / f"look-{n}.html").write_text("<p>x</p>", encoding="utf-8")
                (design / f"look-{n}-map.html").write_text("<p>map</p>", encoding="utf-8")
            return claude_run.RunResult("r2", "finished", start - 1, time.time(), exit_code=0)

        claude_run.run = draw
        saved = idle_runner.shots.design_shots
        idle_runner.shots.design_shots = lambda folder: shots_taken.append(folder) or "pictures were taken"
        try:
            st = {"attempts": {}, "meta": {}}
            opts = SimpleNamespace(model=None, effort=None, force=True, test_wrap_up_after=None, test_kill_after=None)
            record = idle_runner.execute(task, DEFAULTS, st, None, opts)
        finally:
            idle_runner.shots.design_shots = saved
        self.assertTrue(record["ok"], record["note"])
        spec = self.specs[-1]
        self.assertEqual((spec.cwd, spec.add_dirs, spec.kind), (self.folder, [self.repo], "project_looks"))
        self.assertNotIn("{{", spec.prompt)
        self.assertIn("### Three looks to choose from", spec.prompt)
        self.assertIn("look-<n>-<screen>.html", spec.prompt)
        import gate
        self.assertTrue(gate.matches(str(design / "look-2-map.html"), spec.writable))
        self.assertFalse(gate.matches(str(design / "mock.html"), spec.writable))
        self.assertFalse(gate.matches(str(self.folder / "CHANGE.md"), spec.writable))
        self.assertTrue(gate.matches(str(design / "look-2-map-phone.png"), spec.protected))
        self.assertEqual(shots_taken, [self.folder])
        self.assertEqual(projectwork.looks_state(self.folder), "pick")
        self.assertEqual(idle_runner.cost_key(record), "looks")

    def test_not_now_and_an_unreadable_answer(self):
        lab.wish(self.folder, "I want a report screen.", [], "2026-12-11")
        self.reply = BIGGER.replace("Outcome: asks", "Outcome: applied")      # bigger always waits for you
        self.run_change()
        self.assertEqual(lab.change_state(self.folder), "asks")
        projectwork.not_now(self.folder)
        self.assertEqual(lab.change_history(self.folder)[0]["outcome"], "not now")
        lab.wish(self.folder, "Something else.", [], "2026-12-12")
        self.reply = "What I understood: something."
        record, st = self.run_change()
        self.assertFalse(record["ok"])
        self.assertIn("Outcome line", record["note"])
        self.assertEqual(list(st["attempts"].values()), [1])
        self.assertEqual(lab.change_state(self.folder), "review")              # it waits for the next try


def app_copy(tmp: Path, repo: Path, name: str = "p") -> dict:
    """The project as the runner works on it, with the app's copy made (SPEC.md 5.9)."""
    view = copies.view(name, {"path": str(repo)}, tmp / "copies")
    copies.make(name, view, tmp / "copies")
    return view


class RequestRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="requests-"))
        self.repo = self.tmp / "p"                                     # your folder
        make_repo(self.repo)
        self.view = app_copy(self.tmp, self.repo)
        self.copy = Path(self.view["path"])
        self.folder = self.tmp / "projects" / "p"
        self.folder.mkdir(parents=True)
        self.saved = (idle_runner.PROJECT_DATA, idle_runner.projects_for, claude_run.run, idle_runner.LAB)
        idle_runner.PROJECT_DATA, idle_runner.LAB = self.tmp / "projects", self.tmp / "lab"
        idle_runner.projects_for = lambda opts: {"p": self.view}
        claude_run.run = self.fake_run
        self.done, self.specs = {1: "yes"}, []

    def tearDown(self):
        idle_runner.PROJECT_DATA, idle_runner.projects_for, claude_run.run, idle_runner.LAB = self.saved
        wipe(self.tmp)

    def fake_run(self, spec, cfg, reading, **kw):
        self.specs.append(spec)
        work = spec.cwd / "repo"
        (work / "core" / "x.py").write_text("x = 2\n", encoding="utf-8")
        (work / "core" / "test_x.py").write_text("def test_x(): pass\n", encoding="utf-8")
        (spec.cwd / "reports").mkdir(exist_ok=True)
        for rid, done in self.done.items():
            (spec.cwd / "reports" / f"{rid}.md").write_text(f"Changed core/x.py.\nNot possible here.\nTested: no\n"
                                                            f"Done: {done}\n", encoding="utf-8")
        return claude_run.RunResult("r2", "finished", time.time(), time.time(), exit_code=0)

    def run_requests(self, ids, attempts=None):
        st = {"attempts": attempts or {}, "meta": {}}
        opts = SimpleNamespace(model=None, effort=None, force=True, test_wrap_up_after=None, test_kill_after=None)
        reqs = [projectwork.find(projectwork.load(self.folder), i) for i in ids]
        task = Task("requests", "p: do your request", 4, {"project": "p", "ids": ids,
                                                         "key": projectwork.batch_key(reqs)})
        return idle_runner.execute(task, DEFAULTS, st, None, opts), st

    def test_a_request_goes_into_the_apps_copy(self):
        before = git(self.repo, "for-each-ref"), git(self.repo, "status", "--porcelain")
        projectwork.add_request(self.folder, SMALL, ["core"], "rec", 3.0, None)
        record, st = self.run_requests([1])
        self.assertTrue(record["ok"], record["note"])
        spec = self.specs[0]
        self.assertEqual(spec.cwd, self.tmp / "lab" / "p-requests")
        self.assertNotIn("{{", spec.prompt)
        self.assertIn("requests\\1.md", spec.prompt)
        self.assertEqual(spec.model, "sonnet")
        (r,) = projectwork.load(self.folder)
        self.assertEqual((r["state"], r["result"]), ("ready", 1))
        self.assertTrue((self.folder / "reports" / "1.md").exists())
        self.assertEqual(git(self.copy, "show", "HEAD:core/x.py"), "x = 2")                  # in the copy
        self.assertEqual((self.copy / "core" / "x.py").read_text(encoding="utf-8"), "x = 2\n")
        self.assertEqual((self.repo / "core" / "x.py").read_text(encoding="utf-8"), "x = 1\n")   # yours untouched
        self.assertEqual((git(self.repo, "for-each-ref"), git(self.repo, "status", "--porcelain")), before)
        (b,) = projectwork.load_results(self.folder)
        self.assertEqual((b["from"], b["requests"], b["state"]), ("requests", [1], "ready"))
        self.assertEqual(lab.load_items(self.tmp / "lab"), {})                  # never on the work lists
        # your folder takes it (Update my folder, or a pull of your own): the runner sees it
        git(self.repo, "pull", "-q", "--ff-only", str(self.copy), "main")
        self.assertEqual(projectwork.settle_results("p", self.view, self.folder), [f"your folder has “{b['title']}” now"])
        self.assertEqual(projectwork.load(self.folder)[0]["state"], "delivered")
        self.assertEqual(idle_runner.cost_key(record), "step")

    def test_not_done_and_leave_out(self):
        projectwork.add_request(self.folder, SMALL, ["core"], "rec", 3.0, None)
        projectwork.add_request(self.folder, SMALL, [], "rec2", None, None)
        self.done = {1: "yes", 2: "no"}
        record, _ = self.run_requests([1, 2])
        self.assertTrue(record["ok"], record["note"])
        one, two = projectwork.load(self.folder)
        self.assertEqual((one["state"], two["state"]), ("ready", "failed"))
        self.assertIn("Not possible here", two["note"])
        self.assertEqual(projectwork.leave_out(self.folder, self.view, 1), "")
        self.assertEqual((self.copy / "core" / "x.py").read_text(encoding="utf-8"), "x = 1\n")   # undone in the copy
        self.assertEqual(projectwork.load_results(self.folder)[0]["state"], "left_out")
        self.assertEqual(projectwork.load(self.folder)[0]["state"], "discarded")
        self.assertIn("isn't waiting", projectwork.leave_out(self.folder, self.view, 1))
        self.assertTrue(projectwork.try_again(self.folder, 2))
        self.assertEqual(projectwork.load(self.folder)[1]["tries"], 1)

    def test_no_report_twice_fails_the_request(self):
        projectwork.add_request(self.folder, SMALL, ["core"], "rec", 3.0, None)
        self.done = {}
        record, st = self.run_requests([1])
        self.assertFalse(record["ok"])
        self.assertEqual(projectwork.load(self.folder)[0]["state"], "waiting")
        record, st = self.run_requests([1], st["attempts"])
        self.assertEqual(projectwork.load(self.folder)[0]["state"], "failed")
        self.assertEqual(st["attempts"], {})


class IdeaResultTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="idearesult-"))
        self.repo = self.tmp / "p"
        make_repo(self.repo)
        props = self.tmp / "ideas" / "proposals"
        props.mkdir(parents=True)
        (props / "a.md").write_text("# A\nStatus: APPROVED\n\n## Where it lives\nA copy of p.\n", encoding="utf-8")
        self.projects = {"p": app_copy(self.tmp, self.repo)}
        self.copy = Path(self.projects["p"]["path"])
        self.item = lab.setup_item("a", props / "a.md", self.projects, lab=self.tmp / "lab")
        self.item_dir = self.tmp / "lab" / "a"
        self.data = self.tmp / "projects"
        (self.data / "p").mkdir(parents=True)
        (self.data / "p" / "MAP.md").write_text(MAP, encoding="utf-8")
        lab.start_map(self.item_dir, self.item, self.data)

    def tearDown(self):
        wipe(self.tmp)

    def test_the_hand_over_goes_into_the_copy_and_the_map_takes_its_parts(self):
        self.assertEqual(self.item["project_path"], str(self.copy))           # built from the app's copy
        self.assertTrue((self.item_dir / ".map" / lab.PROJECT_BASE).exists())
        (self.item_dir / "MAP.md").write_text(MAP.replace("  code: ui/\n", "  code: ui/\n- report: Report | totals by "
                                                          "month\n"), encoding="utf-8")
        (self.item_dir / "PROGRESS.md").write_text("# P\nState: DONE\n\n## Steps\n- [x] 01 Report (part: report) "
                                                   "done 2026-12-11\n", encoding="utf-8")
        work = lab.workdir(self.item_dir, self.item)
        (work / "report.py").write_text("r = 1\n", encoding="utf-8")
        lab.commit(work, "step 01")
        lab.save_item(self.item_dir, self.item)
        (self.data / "p" / "MAP.md").write_text(MAP.replace("the heart of it", "the heart"), encoding="utf-8")
        lab.keep_answered(self.data / "p")                                     # yours, changed meanwhile
        refs = git(self.repo, "for-each-ref")
        note = idle_runner.hand_over_to_copy(self.item_dir, self.item, self.projects["p"], self.data)
        self.assertIn("app's copy of p", note)
        (b,) = projectwork.load_results(self.data / "p")
        self.assertEqual((b["from"], b["slug"], b["files"], b["state"]), ("idea", "a", ["report.py"], "ready"))
        self.assertEqual(self.item["result"], {"commit": b["commit"], "id": 1})
        self.assertEqual(git(self.copy, "show", "HEAD:report.py"), "r = 1")
        self.assertFalse((self.repo / "report.py").exists())                   # your folder: nothing yet
        self.assertEqual(git(self.repo, "for-each-ref"), refs)
        merged = maps.parse((self.data / "p" / "MAP.md").read_text(encoding="utf-8"))
        self.assertIn("report", merged.index)
        self.assertEqual(merged.index["core"].line, "the heart")               # yours stays
        self.assertEqual(lab.map_changes(self.data / "p"), [])                 # not a change of yours
        self.assertNotIn("map_pending", projectwork.load_results(self.data / "p")[0])


class AuditsBackTests(unittest.TestCase):
    def test_the_audits_the_work_updated_come_back_pinned_to_its_commit(self):
        tmp = Path(tempfile.mkdtemp(prefix="auditsback-"))
        try:
            project, work = tmp / "p", tmp / "copy"
            make_repo(project)
            make_repo(work)
            for root, text in ((project, "old"), (work, "new")):
                a = root / ".claude_audits" / "core" / "AUDIT.md"
                a.parent.mkdir(parents=True)
                a.write_text(f"---\nscope: core\nlast_audited_commit: {git(root, 'rev-parse', 'HEAD')}\n"
                             f"last_verified_commit: {git(root, 'rev-parse', 'HEAD')}\n---\n{text}\n", encoding="utf-8")
            kept = tmp / "kept"
            self.assertEqual(audits.keep_changed(work, project, kept), ["core"])
            self.assertEqual(audits.copy_back(kept, project, "abc1234"), ["core"])
            text = (project / ".claude_audits" / "core" / "AUDIT.md").read_text(encoding="utf-8")
            self.assertIn("last_audited_commit: abc1234", text)
            self.assertNotIn("last_verified_commit", text)
            self.assertIn("new", text)
        finally:
            wipe(tmp)


class QueueTests(unittest.TestCase):
    class P:
        def __init__(self, name, change="", batch=(), new_units=()):
            self.name, self.git, self.has_audits, self.stale, self.due, self.has_map = name, True, True, [], [], True
            self.change, self.change_key, self.batch, self.new_units = change, 7, list(batch), list(new_units)

    def test_requests_come_right_after_changes(self):
        projects = [self.P("p", "review", [{"id": 1, "size": 3.0}, {"id": 2}]), self.P("q", new_units=["src/big"])]
        props = [Proposal("r.md", "R", "REVISE", "your idea", "", None), Proposal("a.md", "A", "APPROVED", "", "", None)]
        tasks = plan_tasks([("your idea", "x")], props, {}, {}, 0, DEFAULTS, 0, projects=projects)
        self.assertEqual([t.kind for t in tasks][:5], ["revise", "project_change", "requests", "propose", "audit"])
        change, reqs = tasks[1], tasks[2]
        self.assertEqual(idle_runner.task_key(change), "project_change:p:7")
        self.assertEqual(reqs.data["ids"], [1, 2])
        self.assertEqual(reqs.cost, 3.0 + DEFAULTS["costs"]["step"])
        self.assertEqual(idle_runner.task_key(reqs), "requests:p:1.0,2.0")
        self.assertEqual(tasks[4].data["missing"], ["src/big"])               # a growing folder you added
        tried = plan_tasks([], [], {}, {"requests:p:1.0,2.0": 2, "project_change:p:7": 2}, 0, DEFAULTS, 0,
                           projects=projects[:1])
        self.assertEqual(tried, [])

    def test_a_batch_takes_what_fits(self):
        tmp = Path(tempfile.mkdtemp(prefix="batch-"))
        try:
            for size in (5, 5, 5, None):
                projectwork.add_request(tmp, "What I understood: x", [], "r", size, None)
            self.assertEqual([r["id"] for r in projectwork.batch(tmp, 4, 4, 12)], [1, 2])
            self.assertEqual([r["id"] for r in projectwork.batch(tmp, 4, 1, 100)], [1])
            projectwork.update(tmp, 1, state="built")
            self.assertEqual([r["id"] for r in projectwork.batch(tmp, 4, 4, 100)], [2, 3, 4])
            self.assertEqual(json.loads((tmp / "requests.json").read_text(encoding="utf-8"))[0]["state"], "built")
        finally:
            wipe(tmp)


if __name__ == "__main__":
    unittest.main()
