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
        items = {"a": Item("a", parse_progress(PROGRESS), briefs=frozenset({2}))}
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
        items = {"a": Item("a", parse_progress(PROGRESS), interrupted="killed: test", briefs=frozenset({2}))}
        t = plan_execute([prop("a.md", "APPROVED")], items, {}, {}, self.cfg)
        self.assertEqual(t.data["interrupted"], "killed: test")
        self.assertIsNone(plan_execute([prop("a.md", "APPROVED")], items, {}, {"execute:a:step:2": 2}, self.cfg))

    def test_items_planned_without_an_outline_get_one_first(self):
        progress = parse_progress("State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n")
        t = plan_execute([prop("a.md", "APPROVED")], {"a": Item("a", progress, needs_outline=True)}, {}, {}, self.cfg)
        self.assertEqual((t.data["phase"], t.cost), ("outline", self.cfg["costs"]["outline"]))
        self.assertTrue(t.title.endswith(": outline the plan"))
        t = plan_execute([prop("a.md", "APPROVED")], {"a": Item("a", progress)}, {}, {}, self.cfg)
        self.assertEqual((t.data["phase"], t.data["step"]), ("brief", 2))
        done = parse_progress("State: ACTIVE\n- [x] 01 a\n")
        t = plan_execute([prop("a.md", "APPROVED")], {"a": Item("a", done, needs_outline=True)}, {}, {}, self.cfg)
        self.assertEqual(t.data["phase"], "report")                          # nothing left to outline

    def test_each_step_is_briefed_before_it_runs(self):
        """The user's choice of 2026-12-04: outline the whole project, brief each step, then code it."""
        progress = parse_progress("State: ACTIVE\n- [x] 01 a\n- [ ] 02 b (about 7% of a window)\n- [ ] 03 c\n")
        t = plan_execute([prop("a.md", "APPROVED")], {"a": Item("a", progress)}, {}, {}, self.cfg)
        self.assertEqual((t.data["phase"], t.data["step"], t.data["step_text"], t.cost),
                         ("brief", 2, "b (about 7% of a window)", self.cfg["costs"]["brief"]))
        self.assertTrue(t.title.endswith(": brief for step 02"))
        t = plan_execute([prop("a.md", "APPROVED")], {"a": Item("a", progress, briefs=frozenset({2}))},
                         {}, {}, self.cfg)
        self.assertEqual((t.data["phase"], t.data["step"], t.cost), ("step", 2, 7.0))
        # a brief that failed twice is not retried
        self.assertIsNone(plan_execute([prop("a.md", "APPROVED")], {"a": Item("a", progress)}, {},
                                       {"execute:a:brief:2": 2}, self.cfg))

    def test_briefs_on_disk_are_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            item_dir = Path(tmp)
            (item_dir / "steps").mkdir()
            self.assertEqual(lab.brief_path(item_dir, 3), item_dir / "steps" / "03-brief.md")
            lab.brief_path(item_dir, 3).write_text("# Brief\n", encoding="utf-8")
            lab.brief_path(item_dir, 4).write_text("", encoding="utf-8")       # empty: not a brief
            (item_dir / "steps" / "02-report.md").write_text("r", encoding="utf-8")
            self.assertEqual(lab.briefs_written(item_dir), frozenset({3}))
            self.assertEqual(lab.briefs_written(item_dir / "missing"), frozenset())

    def test_turbo_settings_and_the_limits_of_a_run(self):
        """The user's request of 2026-12-04: 30, 80 or 100% of a window a whole-project build started."""
        import idle_runner
        from config import apply_settings
        self.assertEqual(apply_settings(self.cfg, {})["quota"]["own_window_cap"], 30)
        self.assertEqual(apply_settings(self.cfg, {"own_window_cap": 55})["quota"]["own_window_cap"], 30)
        self.assertEqual(apply_settings(self.cfg, None)["quota"]["own_window_cap"], 30)
        for choice, wrap, hard in ((30, 30, 33), (80, 80, 83), (100, 97, 99)):
            cfg = apply_settings(self.cfg, {"own_window_cap": choice})
            q = idle_runner.run_config(cfg, True)["quota"]
            self.assertEqual((q["wrap_up_at"], q["hard_stop_at"]), (wrap, hard), choice)
            self.assertEqual(idle_runner.run_config(cfg, False)["quota"]["wrap_up_at"], 85)   # your windows
        self.assertEqual(self.cfg["quota"]["own_window_cap"], 30)              # the defaults are untouched

    def test_checks_are_recorded_and_only_the_15_minute_ones_count_as_scheduled(self):
        import idle_runner
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "checks.json"
            idle_runner.record_check(False, 1000.0, path)
            idle_runner.record_check(True, 1300.0, path)                       # a UI or chained pass
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"last": 1300.0, "scheduled": 1000.0})

    def test_the_live_log_summary(self):
        import activity
        events = [{"t": 1, "msg": {"type": "assistant", "message": {"content": [
                      {"type": "tool_use", "name": "Edit", "input": {"file_path": "C:/x/item/PLAN.md"}}]}}},
                  {"t": 2, "msg": {"type": "assistant", "message": {"content": [
                      {"type": "tool_use", "name": "Grep", "input": {"pattern": "def ", "path": "C:\\x\\item\\app"}}]}}},
                  {"t": 3, "msg": {"type": "assistant", "message": {"content": [
                      {"type": "tool_use", "name": "Edit", "input": {"file_path": "C:\\x\\item\\PLAN.md"}}]}}},
                  {"t": 9, "msg": {"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 700}},
                  {"t": 10, "msg": {"type": "result"}}]
        a = activity.summarize(events, "C:\\x\\item")
        self.assertEqual([x[1:] for x in a.actions], [("Edit", "PLAN.md"), ("Grep", "def  in app"),
                                                      ("Edit", "PLAN.md")])
        self.assertEqual((a.written, a.thinking, a.elapsed, a.finished, a.last_action_t),
                         (["PLAN.md"], 700, 10.0, True, 3.0))
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "run.jsonl"
            log.write_text(json.dumps(events[0]) + "\n{not json\n", encoding="utf-8")
            self.assertEqual(len(activity.read_events(log)), 1)
            self.assertEqual(activity.read_events(Path(tmp) / "missing.jsonl"), [])

    def test_a_long_silent_think_is_a_runaway(self):
        """2026-12-04: one Opus think ran to ~128k tokens without writing anything; the usage readings,
        which only come when a request starts, never showed it."""
        import claude_run
        t = 0
        for msg in ({"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 5000},
                    {"type": "rate_limit_event"},
                    {"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 61000}):
            t = claude_run.thinking_after(t, msg)
        self.assertEqual(t, 61000)
        self.assertGreaterEqual(t, self.cfg["runs"]["max_thinking_tokens"])
        self.assertEqual(claude_run.thinking_after(t, {"type": "assistant", "message": {}}), 0)
        self.assertTrue(claude_run.is_runaway("killed: runaway: thought about 61,000 tokens"))
        self.assertFalse(claude_run.is_runaway("killed: 5-hour usage reached 88%"))
        self.assertFalse(claude_run.is_runaway("wrap-up: you paused idle runs"))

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
        self.assertEqual(idle_runner.execute_model(self.cfg, "brief", 1), "opus")
        self.assertEqual(self.cfg["effort"]["execute"], "high")

    def test_plan_outline_and_brief_runs_use_their_settings(self):
        import idle_runner
        self.assertEqual((self.cfg["models"]["plan"], self.cfg["effort"]["plan"]), ("opus", "xhigh"))
        self.assertEqual((self.cfg["models"]["brief"], self.cfg["effort"]["brief"]), ("opus", "high"))
        for title, key in (("X: outline the plan", "outline"), ("X: detail the plan", "outline"),
                           ("X: brief for step 03", "brief"), ("X: step 03", "step")):
            self.assertEqual(idle_runner.cost_key({"kind": "execute", "title": title}), key)
        for name in ("execute_plan.md", "execute_outline.md"):
            text = idle_runner.render_prompt(name, date="d", slug="s", workdir="app", workdir_note="",
                                             rules="r", plan_format="FORMAT", read_workdir="", base_line="")
            self.assertIn("FORMAT", text)
            self.assertIn("PLAN.md", text)
            self.assertNotIn("{{", text)
        text = idle_runner.render_prompt("execute_brief.md", date="d", slug="s", workdir="app",
                                         workdir_note="", rules="r", step="03", step_text="do c")
        self.assertIn("steps\\03-brief.md", text)
        self.assertIn('"do c"', text)
        self.assertNotIn("{{", text)
        self.assertIn("checkpoint", (idle_runner.PROMPTS / "plan_format.md").read_text(encoding="utf-8").lower())
        step = (idle_runner.PROMPTS / "execute_step.md").read_text(encoding="utf-8")
        self.assertIn("steps\\{{step}}-brief.md", step)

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
