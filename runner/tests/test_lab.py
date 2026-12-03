"""Phase 2: PROGRESS.md parsing, choosing approved work, protected paths, lab setup and patches."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "hooks"))

import lab                                                     # noqa: E402
from config import DEFAULTS                                    # noqa: E402
from gate import check                                         # noqa: E402
from tasks import Item, Proposal, parse_progress, plan_execute, plan_tasks  # noqa: E402

PROGRESS = """# Progress: Test item
State: ACTIVE
Base: testrepo @ abc123

## Steps
- [x] 01 Add helper: utils.py (about 5% of a window) 2026-12-02
- [ ] 02 Add tests: tests/test_utils.py (about 7% of a window)
- [ ] 3. Update README

## Needs from you
- after step 02: run pytest

## Notes for the next run
- helper done
"""


def prop(name, status, priority=None):
    return Proposal(name, name[:-3].title(), status, "your idea", "", priority)


class ProgressTests(unittest.TestCase):
    def test_parse(self):
        p = parse_progress(PROGRESS)
        self.assertEqual(p.state, "ACTIVE")
        self.assertEqual([(s.n, s.done, s.cost) for s in p.steps], [(1, True, 5.0), (2, False, 7.0), (3, False, None)])

    def test_tolerates_a_date_before_the_number(self):
        p = parse_progress("State: ACTIVE\n- [x] (2026-12-02) 01 Add x (about 3% of a window)\n"
                           "- [x] 2026-12-03: 02 Add y\n- [ ] 03 Add z\n")
        self.assertEqual([(s.n, s.done) for s in p.steps], [(1, True), (2, True), (3, False)])

    def test_blocked_question(self):
        p = parse_progress(PROGRESS.replace("State: ACTIVE", "State: BLOCKED")
                           + "\n## Question for you\nWhich units?\n")
        self.assertEqual((p.state, p.question), ("BLOCKED", "Which units?"))


class PlanExecuteTests(unittest.TestCase):
    cfg = DEFAULTS

    def test_new_approved_item_gets_a_plan_run(self):
        t = plan_execute([prop("a.md", "APPROVED")], {}, {}, {}, self.cfg)
        self.assertEqual((t.data["phase"], t.data["slug"], t.cost), ("plan", "a", self.cfg["costs"]["plan"]))

    def test_next_unticked_step_with_its_own_cost(self):
        items = {"a": Item("a", parse_progress(PROGRESS))}
        t = plan_execute([prop("a.md", "APPROVED")], items, {}, {}, self.cfg)
        self.assertEqual((t.data["phase"], t.data["step"], t.cost), ("step", 2, 7.0))

    def test_all_ticked_means_report_then_nothing(self):
        done = parse_progress(PROGRESS.replace("[ ]", "[x]"))
        t = plan_execute([prop("a.md", "APPROVED")], {"a": Item("a", done)}, {}, {}, self.cfg)
        self.assertEqual(t.data["phase"], "report")
        done.state = "DONE"
        self.assertIsNone(plan_execute([prop("a.md", "APPROVED")], {"a": Item("a", done)}, {}, {}, self.cfg))

    def test_one_active_item_at_a_time_and_blocked_keeps_the_slot(self):
        items = {"a": Item("a", parse_progress(PROGRESS))}
        proposals = [prop("a.md", "APPROVED"), prop("b.md", "APPROVED", priority=1)]
        self.assertEqual(plan_execute(proposals, items, {}, {}, self.cfg).data["slug"], "a")
        items["a"].progress.state = "BLOCKED"
        self.assertIsNone(plan_execute(proposals, items, {}, {}, self.cfg))

    def test_order_priority_then_approval_time(self):
        proposals = [prop("a.md", "APPROVED"), prop("b.md", "APPROVED", priority=1), prop("c.md", "APPROVED")]
        seen = {"a.md": {"since": 200}, "c.md": {"since": 100}}
        self.assertEqual(plan_execute(proposals, {}, seen, {}, self.cfg).data["slug"], "b")
        self.assertEqual(plan_execute(proposals[::2], {}, seen, {}, self.cfg).data["slug"], "c")

    def test_failed_attempts_and_interruption(self):
        items = {"a": Item("a", parse_progress(PROGRESS), interrupted="killed: test")}
        t = plan_execute([prop("a.md", "APPROVED")], items, {}, {}, self.cfg)
        self.assertEqual(t.data["interrupted"], "killed: test")
        self.assertIsNone(plan_execute([prop("a.md", "APPROVED")], items, {}, {"execute:a:step:2": 2}, self.cfg))

    def test_items_planned_without_a_design_get_one_first(self):
        """The user's choice of 2026-12-03: plan in detail once (PLAN.md, Opus xhigh), then follow it."""
        progress = parse_progress("State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n")
        t = plan_execute([prop("a.md", "APPROVED")], {"a": Item("a", progress, needs_detail=True)}, {}, {}, self.cfg)
        self.assertEqual(t.data["phase"], "detail")
        self.assertTrue(t.title.endswith(": detail the plan"))
        t = plan_execute([prop("a.md", "APPROVED")], {"a": Item("a", progress)}, {}, {}, self.cfg)
        self.assertEqual((t.data["phase"], t.data["step"]), ("step", 2))
        done = parse_progress("State: ACTIVE\n- [x] 01 a\n")
        t = plan_execute([prop("a.md", "APPROVED")], {"a": Item("a", done, needs_detail=True)}, {}, {}, self.cfg)
        self.assertEqual(t.data["phase"], "report")                          # nothing left to design

    def test_a_whole_project_build_chains_passes_only_while_it_goes_well(self):
        import idle_runner
        self.assertTrue(idle_runner.chain_needed(3, 3, True, True, False, False))
        for args in ((2, 3, True, True, False, False),     # stopped before the cap: nothing more to do
                     (3, 3, False, True, False, False),    # the last run failed
                     (3, 3, True, False, False, False),    # not a whole-project build
                     (3, 3, True, True, True, False),      # paused
                     (1, 3, True, True, False, True)):     # a manual "Do it now" run
            self.assertFalse(idle_runner.chain_needed(*args), args)

    def test_steps_run_on_sonnet_and_retry_on_opus(self):
        """The user's choice of 2026-12-03: Sonnet (high) follows the plan; a failed step retries on Opus."""
        import idle_runner
        self.assertEqual(idle_runner.execute_model(self.cfg, "execute", 0), "sonnet")
        self.assertEqual(idle_runner.execute_model(self.cfg, "execute", 1), "opus")
        self.assertEqual(idle_runner.execute_model(self.cfg, "plan", 0), "opus")
        self.assertEqual(idle_runner.execute_model(self.cfg, "plan", 1), "opus")
        self.assertEqual(self.cfg["effort"]["execute"], "high")

    def test_plan_and_detail_runs_use_the_plan_settings(self):
        import idle_runner
        self.assertEqual((self.cfg["models"]["plan"], self.cfg["effort"]["plan"]), ("opus", "xhigh"))
        self.assertEqual(idle_runner.cost_key({"kind": "execute", "title": "X: detail the plan"}), "detail")
        for name in ("execute_plan.md", "execute_detail.md"):
            text = idle_runner.render_prompt(name, date="d", slug="s", workdir="app", workdir_note="",
                                             rules="r", plan_format="FORMAT", read_workdir="", base_line="")
            self.assertIn("FORMAT", text)
            self.assertIn("PLAN.md", text)

    def test_whole_project_items_come_first_and_say_so(self):
        active = Item("a", parse_progress("State: ACTIVE\n- [ ] 01 x\n"))
        proposals = [prop("a.md", "APPROVED"), prop("b.md", "APPROVED")]
        t = plan_execute(proposals, {"a": active}, {}, {}, self.cfg)
        self.assertEqual((t.data["slug"], t.data["keep_going"]), ("a", False))
        t = plan_execute(proposals, {"a": active}, {}, {}, self.cfg, keep_going={"b"})
        self.assertEqual((t.data["slug"], t.data["phase"], t.data["keep_going"]), ("b", "plan", True))
        done = Item("b", parse_progress("State: DONE\n- [x] 01 x\n"))
        t = plan_execute(proposals, {"a": active, "b": done}, {}, {}, self.cfg, keep_going={"b"})
        self.assertEqual(t.data["slug"], "a")                                # finished: back to normal

    def test_keep_going_file_drops_finished_and_unapproved_items(self):
        import idle_runner
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "keep_going.json"
            path.write_text('{"a": {}, "b": {}, "c": {}}', encoding="utf-8")
            proposals = [prop("a.md", "APPROVED"), prop("b.md", "APPROVED"), prop("c.md", "REJECTED")]
            items = {"b": Item("b", parse_progress("State: DONE\n"))}
            self.assertEqual(idle_runner.keep_going_slugs(proposals, items, path), {"a"})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"a": {}})

    def test_own_window_bookkeeping(self):
        import idle_runner
        from usage import Reading, Window
        now = 1_800_000_000.0
        r = Reading(Window(2, now + 4 * 3600), None, now)
        meta = {"own_windows": [now - 30 * 24 * 3600]}                    # a month old: dropped
        self.assertFalse(idle_runner.is_own_window(r, meta["own_windows"], now))
        idle_runner.remember_own_window(meta, r, now)
        self.assertEqual(meta["own_windows"], [now + 4 * 3600])
        self.assertTrue(idle_runner.is_own_window(r, meta["own_windows"], now))
        self.assertFalse(idle_runner.is_own_window(r, meta["own_windows"], now + 5 * 3600))   # ended
        q = idle_runner.run_config(self.cfg, True)["quota"]
        self.assertEqual((q["wrap_up_at"], q["hard_stop_at"]), (30, 33))
        self.assertIs(idle_runner.run_config(self.cfg, False), self.cfg)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            self.assertFalse(idle_runner.may_start_windows(path))           # off unless switched on
            path.write_text('{"start_windows": true}', encoding="utf-8")
            self.assertTrue(idle_runner.may_start_windows(path))

    def test_your_ideas_and_revisions_come_before_execution(self):
        """The user's decision of 2026-12-03: their own input first, then building, then Gemini's."""
        approved, revise = prop("a.md", "APPROVED"), prop("r.md", "REVISE")
        tasks = plan_tasks([("your idea", "x")], [approved, revise], {}, {}, None, self.cfg, 0)
        self.assertEqual([t.kind for t in tasks], ["revise", "propose", "execute"])
        tasks = plan_tasks([("Gemini's suggestion", "y")], [approved], {}, {}, None, self.cfg, 0)
        self.assertEqual([t.kind for t in tasks], ["execute", "propose"])
        tasks = plan_tasks([("your idea", "x"), ("Gemini's suggestion", "y")], [approved], {"x": {}}, {},
                           None, self.cfg, 0)
        self.assertEqual([(t.kind, t.data.get("line")) for t in tasks], [("execute", None), ("propose", "y")])

    def test_only_approved_proposals_run(self):
        self.assertIsNone(plan_execute([prop("a.md", "PROPOSED"), prop("b.md", "REJECTED")], {}, {}, {}, self.cfg))


class ProtectedTests(unittest.TestCase):
    state = {"mode": "open", "writable": ["C:/lab/x/*"], "wrap_up_writable": ["C:/lab/x/PROGRESS.md"],
             "protected": ["C:/lab/x/PROPOSAL.md", "C:/lab/x/repo/.git/*", "C:/lab/x/patches/*"]}

    def test_protected_beats_writable(self):
        self.assertIsNone(check(self.state, "Write", {"file_path": "C:/lab/x/repo/a.py"}))
        self.assertIn("managed by the runner", check(self.state, "Edit", {"file_path": "C:/lab/x/PROPOSAL.md"}))
        self.assertIn("managed by the runner", check(self.state, "Write", {"file_path": "C:/lab/x/repo/.git/config"}))
        self.assertIn("managed by the runner", check(self.state, "Write", {"file_path": "C:/lab/x/patches/all.patch"}))


class LabTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="labtest-"))
        self.src = self.tmp / "src"
        self.src.mkdir()
        (self.src / "a.py").write_text("x = 1\n", encoding="utf-8")
        (self.src / "data.csv").write_text("secret\n", encoding="utf-8")      # untracked: must not be copied
        lab.git(self.src, "init", "-q")
        lab.git(self.src, "add", "a.py")
        lab.git(self.src, "commit", "-q", "-m", "init")
        self.projects = {"srcproj": {"path": str(self.src)}}
        self.lab = self.tmp / "lab"

    def tearDown(self):
        subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", str(self.tmp)], capture_output=True)

    def proposal(self, where):
        p = self.tmp / "t.md"
        p.write_text(f"# T\nStatus: APPROVED\n\n## Where it lives\n{where}\n", encoding="utf-8")
        return p

    def test_where_it_lives(self):
        self.assertEqual(lab.where_it_lives("## Where it lives\nA copy of srcproj in lab", self.projects), "srcproj")
        self.assertIsNone(lab.where_it_lives("## Where it lives\nNew app in lab\\x\\app\\", self.projects))
        self.assertIsNone(lab.where_it_lives("## Plan\nsrcproj\n## Where it lives\nnew app", self.projects))

    def test_repo_item_copies_tracked_files_and_makes_patches(self):
        item = lab.setup_item("t", self.proposal("a copy of srcproj"), self.projects, lab=self.lab)
        work = self.lab / "t" / "repo"
        self.assertEqual(item["kind"], "repo")
        self.assertTrue((work / "a.py").exists())
        self.assertFalse((work / "data.csv").exists())
        self.assertEqual((self.lab / "t" / "PROPOSAL.md").read_text(encoding="utf-8")[:3], "# T")
        item["step_bases"]["1"] = lab.head(work)
        (work / "a.py").write_text("x = 2\n", encoding="utf-8")
        self.assertTrue(lab.commit(work, "step 01"))
        self.assertFalse(lab.commit(work, "nothing"))
        written = lab.export_patches(self.lab / "t", item, 1)
        self.assertEqual(written, ["all.patch", "01.patch"])
        patch = (self.lab / "t" / "patches" / "all.patch").read_text(encoding="utf-8")
        self.assertIn("+x = 2", patch)
        # the patch applies to the source repo
        r = subprocess.run(["git", "apply", "--check", str(self.lab / "t" / "patches" / "all.patch")],
                           cwd=self.src, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_app_item(self):
        item = lab.setup_item("n", self.proposal("New app in lab\\n\\app\\"), self.projects, lab=self.lab)
        self.assertEqual(item["kind"], "app")
        self.assertTrue((self.lab / "n" / "app").is_dir())
        self.assertEqual(lab.export_patches(self.lab / "n", item, 1), [])

    def test_append_note_and_load_items(self):
        lab.setup_item("n", self.proposal("new app"), self.projects, lab=self.lab)
        progress = self.lab / "n" / "PROGRESS.md"
        progress.write_text(PROGRESS + "\n## Extra\ntext\n", encoding="utf-8")
        lab.append_note(progress, "stopped early")
        text = progress.read_text(encoding="utf-8")
        self.assertIn("- helper done\n- stopped early\n", text)
        self.assertTrue(text.rstrip().endswith("text"))
        meta = json.loads((self.lab / "n" / "item.json").read_text(encoding="utf-8"))
        meta["last_run"] = {"stop": "killed: test", "ok": False}
        lab.save_item(self.lab / "n", meta)
        items = lab.load_items(self.lab)
        self.assertEqual(items["n"].interrupted, "killed: test")
        self.assertEqual(items["n"].progress.steps[1].n, 2)


if __name__ == "__main__":
    unittest.main()
