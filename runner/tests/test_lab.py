"""Phase 2: PROGRESS.md parsing, choosing approved work, protected paths, lab setup and patches."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from helpers import wipe  # noqa: E402
sys.path.insert(0, str(HERE.parent / "hooks"))

import gate                                                    # noqa: E402
import lab                                                     # noqa: E402
import manual                                                  # noqa: E402
import rules                                                   # noqa: E402
from config import DEFAULTS                                    # noqa: E402
from sample_tool import setUpModule, tearDownModule            # noqa: E402,F401
from gate import check                                         # noqa: E402
from tasks import Item, Proposal, parse_groups, parse_progress, plan_execute, plan_tasks  # noqa: E402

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


def idle_runner_prompts():
    return HERE.parent / "prompts"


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

    def test_new_approved_item_first_says_what_it_becomes_then_plans(self):
        # What you get (NEXT-PLAN 4b): Claude's opinion first, then your pick, then the plan.
        t = plan_execute([prop("a.md", "APPROVED")], {}, {}, {}, self.cfg)
        self.assertEqual((t.data["phase"], t.data["slug"], t.cost), ("form", "a", self.cfg["costs"]["form"]))
        self.assertEqual(t.title, "A: say what it should become")
        missing = plan_execute([prop("a.md", "APPROVED")], {"a": Item("a", None, form="missing")}, {}, {}, self.cfg)
        self.assertEqual(missing.data["phase"], "form")
        self.assertIsNone(plan_execute([prop("a.md", "APPROVED")], {"a": Item("a", None, form="unchosen")}, {}, {},
                                       self.cfg))                                       # waits for your pick
        for form in ("ok", ""):                     # picked, or an idea about a project (no step)
            t = plan_execute([prop("a.md", "APPROVED")], {"a": Item("a", None, form=form)}, {}, {}, self.cfg)
            self.assertEqual((t.data["phase"], t.cost), ("plan", self.cfg["costs"]["plan"]))

    def test_next_unticked_step_with_its_own_cost(self):
        items = {"a": Item("a", parse_progress(PROGRESS), briefs={2: "02-brief.md"})}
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

    def test_two_slots_take_turns(self):
        """2026-12-16: a free slot starts the next approved idea while one is active, and the items
        take turns, oldest last run first (before, a new idea waited until nothing was active)."""
        from tasks import execute_tasks
        cfg = {**self.cfg, "runs": {**self.cfg["runs"], "max_active_items": 2}}
        items = {"a": Item("a", parse_progress(PROGRESS), briefs={2: "02-brief.md"}, last_at=500.0)}
        proposals = [prop("a.md", "APPROVED"), prop("b.md", "APPROVED"), prop("c.md", "APPROVED")]
        got = execute_tasks(proposals, items, {}, {}, cfg)
        self.assertEqual([(t.data["slug"], t.data["phase"]) for t in got], [("b", "form"), ("a", "step")])
        items["b"] = Item("b", parse_progress(PROGRESS), briefs={2: "02-brief.md"}, last_at=900.0)
        self.assertEqual([t.data["slug"] for t in execute_tasks(proposals, items, {}, {}, cfg)], ["a", "b"])
        # c waits for a free slot; asked to build whole goes first anyway
        self.assertEqual([t.data["slug"] for t in execute_tasks(proposals, items, {}, {}, cfg, keep_going=("b",))],
                         ["b", "a"])

    def test_order_priority_then_approval_time(self):
        proposals = [prop("a.md", "APPROVED"), prop("b.md", "APPROVED", priority=1), prop("c.md", "APPROVED")]
        seen = {"a.md": {"since": 200}, "c.md": {"since": 100}}
        self.assertEqual(plan_execute(proposals, {}, seen, {}, self.cfg).data["slug"], "b")
        self.assertEqual(plan_execute(proposals[::2], {}, seen, {}, self.cfg).data["slug"], "c")

    def test_failed_attempts_and_interruption(self):
        items = {"a": Item("a", parse_progress(PROGRESS), interrupted="killed: test", briefs={2: "02-brief.md"})}
        t = plan_execute([prop("a.md", "APPROVED")], items, {}, {}, self.cfg)
        self.assertEqual(t.data["interrupted"], "killed: test")
        # After 2 failures on step 2, the other model gives a second opinion once (NEXT-PLAN 6.3);
        # once that has been tried, the step stops and waits in "Needs you".
        u = plan_execute([prop("a.md", "APPROVED")], items, {}, {"execute:a:step:2": 2}, self.cfg)
        self.assertEqual((u.data["phase"], u.data["step"]), ("unstuck", 2))
        self.assertIsNone(plan_execute([prop("a.md", "APPROVED")], items, {},
                                       {"execute:a:step:2": 2, "execute:a:unstuck:2": 1}, self.cfg))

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
        t = plan_execute([prop("a.md", "APPROVED")], {"a": Item("a", progress, briefs={2: "02-brief.md"})},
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
            self.assertEqual(lab.brief_path(item_dir, 3, 3).name, "03-brief.md")
            self.assertEqual(lab.brief_path(item_dir, 5, 7).name, "05-07-brief.md")
            self.assertEqual(lab.draft_path(lab.brief_path(item_dir, 5, 7)).name, "05-07-brief.draft.md")
            lab.brief_path(item_dir, 3).write_text("# Brief\n", encoding="utf-8")
            lab.brief_path(item_dir, 4).write_text("", encoding="utf-8")       # empty: not a brief
            lab.brief_path(item_dir, 5, 7).write_text("# Brief\n", encoding="utf-8")
            lab.draft_path(lab.brief_path(item_dir, 8)).write_text("half", encoding="utf-8")  # a draft isn't one
            (item_dir / "steps" / "02-report.md").write_text("r", encoding="utf-8")
            self.assertEqual(lab.briefs_written(item_dir), {3: "03-brief.md", 5: "05-07-brief.md",
                                                            6: "05-07-brief.md", 7: "05-07-brief.md"})
            self.assertEqual(lab.briefs_written(item_dir / "missing"), {})

    def test_turbo_settings_and_the_limits_of_a_run(self):
        """The user's request of 2026-12-04: 30, 80 or 100% of a window a whole-project build started."""
        import idle_runner
        from config import apply_settings
        self.assertEqual(apply_settings(self.cfg, {})["quota"]["own_window_cap"], 30)
        self.assertEqual(apply_settings(self.cfg, {"own_window_cap": 55})["quota"]["own_window_cap"], 55)   # any number
        for wrong in (5, 101, "lots", True, 55.5):
            self.assertEqual(apply_settings(self.cfg, {"own_window_cap": wrong})["quota"]["own_window_cap"], 30)
        self.assertEqual(apply_settings(self.cfg, None)["quota"]["own_window_cap"], 30)
        for choice, wrap, hard in ((30, 30, 33), (80, 80, 83), (100, 97, 99)):
            cfg = apply_settings(self.cfg, {"own_window_cap": choice})
            q = idle_runner.run_config(cfg, True)["quota"]
            self.assertEqual((q["wrap_up_at"], q["hard_stop_at"]), (wrap, hard), choice)
            self.assertEqual(idle_runner.run_config(cfg, False)["quota"]["wrap_up_at"], 85)   # your windows
        self.assertEqual(self.cfg["quota"]["own_window_cap"], 30)              # the defaults are untouched

    def test_day_and_night_choices(self):
        """The user's request of 2026-12-05: 30 or 80% by day, max (or max + the whole week) at night."""
        import time as _time
        from config import apply_settings, period_at
        def at(hour, minute=0):
            return _time.mktime((2026, 12, 5, hour, minute, 0, 0, 0, -1))
        self.assertEqual([period_at({}, at(h, m)) for h, m in ((22, 59), (23, 0), (3, 0), (7, 59), (8, 0), (12, 0))],
                         ["day", "night", "night", "night", "day", "day"])
        hours = {"night_start": "01:00", "night_end": "06:30"}
        self.assertEqual([period_at(hours, at(h, m)) for h, m in ((0, 59), (1, 0), (6, 29), (6, 30))],
                         ["day", "night", "night", "day"])
        self.assertEqual(period_at({"night_start": "25:00", "night_end": "x"}, at(23)), "night")   # bad: defaults
        s = {"own_window_cap": 30, "night_own_window_cap": 100}
        day, night = apply_settings(self.cfg, s, at(12)), apply_settings(self.cfg, s, at(2))
        self.assertEqual((day["quota"]["own_window_cap"], day["quota"]["period"]), (30, "day"))
        self.assertEqual((night["quota"]["own_window_cap"], night["quota"]["period"]), (97, "night"))
        # until a night choice exists, the night follows the day (the settings from before the split)
        self.assertEqual(apply_settings(self.cfg, {"own_window_cap": 80}, at(2))["quota"]["own_window_cap"], 80)

    def test_checks_are_recorded_and_only_the_15_minute_ones_count_as_scheduled(self):
        import idle_runner
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "checks.json"
            idle_runner.record_check(None, 1000.0, path)
            idle_runner.record_check("ui", 1300.0, path)                       # a UI or chained pass
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")),
                             {"last": 1300.0, "last_by": "ui", "scheduled": 1000.0})
            idle_runner.record_check("wake", 1400.0, path)                     # logon, unlock, wake from sleep
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["last_by"], "wake")
            idle_runner.record_check(None, 1900.0, path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")),
                             {"last": 1900.0, "last_by": "scheduled", "scheduled": 1900.0})
            # the end of a pass that keeps the 15-minute task busy: its own and the chained ones
            idle_runner.record_end(None, 2500.0, path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["busy_until"], 2500.0)
            idle_runner.record_end("chain", 2600.0, path)
            idle_runner.record_end("ui", 2700.0, path)                         # outside the task: not recorded
            idle_runner.record_end("wake", 2800.0, path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["busy_until"], 2600.0)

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

    def test_a_reading_from_a_window_that_has_reset_is_ignored(self):
        """A lid closed through a reset: the last reading (say 95% of the old window) mustn't stop the
        run when the PC wakes up in a new window."""
        import claude_run
        from types import SimpleNamespace
        window = SimpleNamespace(util=95.0, resets_at=1000.0)
        self.assertIs(claude_run.fresh(window, 999.0), window)
        self.assertIsNone(claude_run.fresh(window, 1000.0))
        self.assertIsNone(claude_run.fresh(None, 0.0))

    def test_a_run_lost_to_a_power_cut_is_recorded_at_the_next_check(self):
        """The user's question of 2026-12-05: battery dies mid-run. Files already written stay; the run
        is marked interrupted (not a failed try), and a half-written brief becomes a draft."""
        import idle_runner
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            item_dir = root / "lab" / "a"
            (item_dir / "steps").mkdir(parents=True)
            (item_dir / "item.json").write_text("{}", encoding="utf-8")
            (item_dir / "PROGRESS.md").write_text(PROGRESS, encoding="utf-8")
            brief = lab.brief_path(item_dir, 2, 3)
            brief.write_text("half a brief", encoding="utf-8")
            current, runs = root / "current_run.json", root / "runs.json"
            self.assertIsNone(idle_runner.recover_lost_run(5000.0, current, root / "lab", runs))   # nothing ran
            current.write_text(json.dumps({"run_id": "r1", "kind": "execute", "pid": 0, "started": 4000.0,
                                           "title": "A: brief for steps 02-03", "slug": "a", "phase": "brief",
                                           "step": 2, "brief": brief.name}), encoding="utf-8")
            record = idle_runner.recover_lost_run(5000.0, current, root / "lab", runs)
            self.assertFalse(current.exists())
            self.assertEqual((record["ok"], record["stop"], record["ended"]), (False, idle_runner.LOST, 4000.0))
            self.assertEqual(json.loads(runs.read_text(encoding="utf-8"))[-1]["id"], "r1")
            self.assertEqual((brief.exists(), lab.draft_path(brief).read_text(encoding="utf-8")),
                             (False, "half a brief"))
            item = lab.load_item(item_dir)
            self.assertEqual((item["last_run"]["stop"], item["last_run"]["ok"]), (idle_runner.LOST, False))
            self.assertIn("stopped unexpectedly", (item_dir / "PROGRESS.md").read_text(encoding="utf-8"))
            self.assertEqual(lab.load_items(root / "lab")["a"].interrupted, idle_runner.LOST)
            # a run whose process is still alive is left alone
            current.write_text(json.dumps({"run_id": "r2", "pid": os.getpid()}), encoding="utf-8")
            self.assertIsNone(idle_runner.recover_lost_run(5000.0, current, root / "lab", runs))
            self.assertTrue(current.exists())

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
                                             rules="r", plan_format="FORMAT", read_workdir="", base_line="", attachments="",
                                             form="", map="", map_also="", map_except="", map_ticked="")
            self.assertIn("FORMAT", text)
            self.assertIn("PLAN.md", text)
            self.assertNotIn("{{", text)
        with tempfile.TemporaryDirectory() as tmp:
            item_dir = Path(tmp)
            (item_dir / "PROGRESS.md").write_text("State: ACTIVE\n- [ ] 03 do c\n", encoding="utf-8")
            values = idle_runner.brief_values(item_dir, 3, 3, lab.draft_path(lab.brief_path(item_dir, 3)))
            text = idle_runner.render_prompt("execute_brief.md", date="d", slug="s", workdir="app",
                                             workdir_note="", rules="r", attachments="", audits_read="", map_code="",
                                             **values)
        self.assertIn("steps\\03-brief.md", text)
        self.assertIn("- 03 do c", text)
        self.assertNotIn("{{", text)
        plan_format = (idle_runner.PROMPTS / "plan_format.md").read_text(encoding="utf-8")
        self.assertIn("checkpoint", plan_format.lower())
        self.assertIn("## Brief groups", plan_format)
        self.assertIn("## Brief groups", (idle_runner.PROMPTS / "brief_groups.md").read_text(encoding="utf-8"))
        for name in ("step_read.md", "step_read_fork.md", "execute_base.md"):
            self.assertIn("steps\\{{brief}}", (idle_runner.PROMPTS / name).read_text(encoding="utf-8"))

    def test_whole_project_items_come_first_and_say_so(self):
        active = Item("a", parse_progress("State: ACTIVE\n- [ ] 01 x\n"))
        proposals = [prop("a.md", "APPROVED"), prop("b.md", "APPROVED")]
        t = plan_execute(proposals, {"a": active}, {}, {}, self.cfg)
        self.assertEqual((t.data["slug"], t.data["keep_going"]), ("a", False))
        t = plan_execute(proposals, {"a": active}, {}, {}, self.cfg, keep_going={"b"})
        self.assertEqual((t.data["slug"], t.data["phase"], t.data["keep_going"]), ("b", "form", True))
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


class WhatYouGetTests(unittest.TestCase):
    """NEXT-PLAN 4b (the user's choice of 2026-12-14): after the proposal is approved, Claude says what a
    new app should become (FORM.md), the user picks (form.json), and only then is the plan written."""

    FORM_MD = "# What you get: X\n\nPick: android, page\n\nA phone app, with a page for long edits.\n"

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(wipe, self.dir)
        self.app = {"kind": "app"}

    def test_the_pick_line(self):
        self.assertEqual(lab.form_pick(self.FORM_MD), ["page", "android"])           # in FORMS order
        self.assertEqual(lab.form_pick("**Pick:** Windows program (.exe)"), ["windows"])
        self.assertEqual(lab.form_pick("Pick: an APK"), ["android"])
        self.assertEqual(lab.form_pick("No pick here"), [])
        self.assertEqual(lab.form_pick("Pick: a toaster"), [])

    def test_states_from_opinion_to_choice(self):
        self.assertEqual(lab.form_state(self.dir, {"kind": "repo"}), "")            # an idea about a project
        self.assertEqual(lab.form_state(self.dir, self.app), "missing")
        (self.dir / lab.FORM).write_text("# What you get\n\nno pick\n", encoding="utf-8")
        self.assertEqual(lab.form_state(self.dir, self.app), "missing")             # unreadable: written again
        (self.dir / lab.FORM).write_text(self.FORM_MD, encoding="utf-8")
        self.assertEqual(lab.form_state(self.dir, self.app), "unchosen")
        self.assertEqual(lab.choose_form(self.dir, ["toaster"]), [])                 # nothing known: not saved
        self.assertEqual(lab.form_state(self.dir, self.app), "unchosen")
        self.assertEqual(lab.choose_form(self.dir, ["windows", "page"]), ["page", "windows"])
        self.assertEqual(lab.form_state(self.dir, self.app), "ok")
        saved = json.loads((self.dir / lab.FORM_CHOICE).read_text(encoding="utf-8"))
        self.assertEqual((saved["chosen"], saved["claude_picked"]), (["page", "windows"], ["page", "android"]))
        self.assertEqual(lab.forms_text(["page", "android"]), "A page on this PC, An Android app (.apk)")

    def test_the_run_must_leave_a_pick(self):
        import idle_runner
        path = self.dir / lab.FORM
        self.assertFalse(idle_runner.settle_form(self.dir, None, 0, False))       # wrote nothing
        path.write_text("# What you get\n\nno pick\n", encoding="utf-8")
        self.assertFalse(idle_runner.settle_form(self.dir, None, 0, False))
        self.assertFalse(path.exists())                                             # put back as it was
        path.write_text(self.FORM_MD, encoding="utf-8")
        self.assertFalse(idle_runner.settle_form(self.dir, "old", 0, True))         # cut short
        self.assertEqual(path.read_text(encoding="utf-8"), "old")
        path.write_text(self.FORM_MD, encoding="utf-8")
        self.assertTrue(idle_runner.settle_form(self.dir, None, 0, False))

    def test_the_plan_builds_for_your_pick(self):
        import idle_runner
        self.assertEqual(idle_runner.form_note(self.dir, self.app), "")             # before 4b: a page, as then
        (self.dir / lab.FORM).write_text(self.FORM_MD, encoding="utf-8")
        lab.choose_form(self.dir, ["android"])
        note = idle_runner.form_note(self.dir, self.app)
        self.assertIn("An Android app (.apk) for your phone", note)
        self.assertIn("Jetpack Compose", note)
        self.assertNotIn("Windows program", note)
        self.assertIn("dist\\", note)
        self.assertEqual(idle_runner.form_note(self.dir, {"kind": "repo"}), "")
        text = idle_runner.render_prompt("execute_plan.md", date="d", slug="s", workdir="app", workdir_note="",
                                         rules="r", plan_format="F", read_workdir="", base_line="", attachments="",
                                         form=note, map="", map_also="", map_except="", map_ticked="")
        self.assertIn("Plan the build for exactly this", text)

    def test_the_opinion_prompt_and_its_files(self):
        import idle_runner
        text = idle_runner.render_prompt("execute_form.md", date="d", slug="s", workdir="app", attachments="",
                                         about_me="PHONE: a test phone")
        self.assertIn("PHONE: a test phone", text)
        self.assertIn("Pick: <one or more of: page, windows, android>", text)
        work = self.dir / "app"
        mine = idle_runner.lab_protected(self.dir, work, allow=(lab.FORM,))
        others = idle_runner.lab_protected(self.dir, work)
        self.assertNotIn(str(self.dir / lab.FORM), mine)
        self.assertIn(str(self.dir / lab.FORM), others)                              # only the form run writes it
        self.assertIn(str(self.dir / lab.FORM_CHOICE), mine)                         # your pick: never a run
        self.assertEqual(idle_runner.cost_key({"kind": "execute", "title": "X: say what it should become"}), "form")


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
        wipe(self.tmp)

    def proposal(self, where):
        p = self.tmp / "t.md"
        p.write_text(f"# T\nStatus: APPROVED\n\n## Where it lives\n{where}\n", encoding="utf-8")
        return p

    def test_where_it_lives(self):
        self.assertEqual(lab.where_it_lives("## Where it lives\nA copy of srcproj in lab", self.projects), "srcproj")
        self.assertIsNone(lab.where_it_lives("## Where it lives\nNew app in lab\\x\\app\\", self.projects))
        self.assertIsNone(lab.where_it_lives("## Plan\nsrcproj\n## Where it lives\nnew app", self.projects))

    def test_a_look_picked_on_a_project_comes_from_its_own_folder(self):
        """The user's wish of 2026-12-16: the picked look waits in projects\\<name>\\looks\\, not ideas\\."""
        data = self.tmp / "projects"
        picked = data / "srcproj" / "looks" / "t"
        picked.mkdir(parents=True)
        (picked / "look-2.html").write_text("<p>x</p>", encoding="utf-8")
        (picked / "pick.json").write_text('{"pick": 2, "note": "real posters", "at": 1}', encoding="utf-8")
        lab.setup_item("t", self.proposal("a copy of srcproj"), self.projects, lab=self.lab, project_data=data)
        self.assertTrue((self.lab / "t" / "design" / "look-2.html").is_file())
        self.assertEqual(lab.design_record(self.lab / "t")["note"], "real posters")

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

    def test_the_copy_check_of_a_strict_project(self):
        """SPEC.md section 6: a strict project's data is never in a run's folder. Files that came
        from the project and match its data rules stop every run on the copy, and say so."""
        import copy
        from types import SimpleNamespace

        import claude_run
        import idle_runner
        from decide import Task
        for rel in ("tests/sample.mat", "raw_data/r.txt", "local_paths.m", "docs/raw_data.md"):
            (self.src / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.src / rel).write_text("x\n", encoding="utf-8")
        lab.git(self.src, "add", ".")
        lab.git(self.src, "commit", "-q", "-m", "data")
        deny = ["Read(**/*.mat)", "Read(/raw_data/**)", "Read(/local_paths.m)", "Read(//**/*.gcf)", "Bash(rm *)"]
        strict = {"srcproj": {"path": str(self.src), "privacy": "strict", "extra_deny": deny}}
        item = lab.setup_item("t", self.proposal("a copy of srcproj"), strict, lab=self.lab)
        eff = idle_runner.item_rules(self.lab / "t", item, strict)
        found = idle_runner.copy_data(self.lab / "t", item, strict["srcproj"], eff)
        self.assertEqual(found, ["local_paths.m", "raw_data/r.txt", "tests/sample.mat"])
        normal = {"srcproj": {**strict["srcproj"], "privacy": "normal"}}
        self.assertEqual(idle_runner.copy_data(self.lab / "t", item, normal["srcproj"],
                                               idle_runner.item_rules(self.lab / "t", item, normal)), [])
        lines = idle_runner.copy_data_problems(self.lab, strict)
        self.assertEqual(len(lines), 1)
        self.assertIn("No run starts on `lab\\t`", lines[0])
        self.assertIn("tests/sample.mat", lines[0])
        self.assertEqual(idle_runner.copy_data_problems(self.lab, normal), [])
        # the run itself: no Claude run starts, and the task is skipped until someone looks
        toml = self.tmp / "projects.toml"
        toml.write_text(f"[projects.srcproj]\npath = '{self.src}'\nprivacy = \"strict\"\n"
                        f"extra_deny = {json.dumps(deny)}\n", encoding="utf-8")
        saved = (idle_runner.LAB, claude_run.run)
        idle_runner.LAB = self.lab
        claude_run.run = lambda *a, **k: self.fail("a run started on a copy holding data")
        try:
            task = Task("execute", "T: step 01", 5, {"slug": "t", "proposal": "t.md", "phase": "step", "step": 1,
                                                    "step_text": "x", "interrupted": "", "keep_going": False})
            opts = SimpleNamespace(model=None, effort=None, force=True, test_wrap_up_after=None,
                                   test_kill_after=None, projects=str(toml))
            st = {"attempts": {}, "meta": {}}
            record = idle_runner.run_execute(task, copy.deepcopy(DEFAULTS), st, None, opts)
        finally:
            idle_runner.LAB, claude_run.run = saved
        self.assertEqual((record["ok"], record["stop"]), (False, "error: data files in the copy"))
        self.assertIn("raw_data/r.txt", record["note"])
        self.assertEqual(st["attempts"]["execute:t:step:1"], DEFAULTS["runs"]["max_attempts"])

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


class BriefGroupTests(unittest.TestCase):
    """The user's choice of 2026-12-05: the plan groups the steps, and each group shares one brief
    (easy steps together, a hard or central step alone) instead of a fixed brief per step."""
    cfg = DEFAULTS
    progress = parse_progress("State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n- [ ] 03 c\n- [ ] 04 d\n- [ ] 05 e\n")

    def task(self, attempts=None, progress=None, **item):
        return plan_execute([prop("a.md", "APPROVED")], {"a": Item("a", progress or self.progress, **item)},
                            {}, attempts or {}, self.cfg)

    def test_parse_groups(self):
        plan = ("# Plan\n\n## Step 05: x\n- Goal: y\n\n## Brief groups\n"
                "- Steps 02–04: same module\n- **Step 05**: the core algorithm\n* steps 6-7: pages\n"
                "- Steps 07 to 08: overlaps the one before, dropped\n- Steps 10–09: backwards, dropped\n"
                "Some prose.\n\n## After\n- Step 11: not in the section\n")
        self.assertEqual(parse_groups(plan), ((2, 4), (5, 5), (6, 7)))
        self.assertEqual(parse_groups("## Brief groups\n"), ())
        self.assertIsNone(parse_groups("# Plan\n## Step 02: x\n"))

    def test_group_of(self):
        item = Item("a", self.progress, groups=((2, 4), (5, 5)))
        self.assertEqual([item.group_of(n) for n in (2, 3, 5, 9)], [(2, 4), (2, 4), (5, 5), (9, 9)])

    def test_a_plan_without_groups_gets_grouped_first(self):
        t = self.task(needs_groups=True)
        self.assertEqual((t.data["phase"], t.data["step"], t.cost), ("group", 0, self.cfg["costs"]["group"]))
        self.assertTrue(t.title.endswith(": group the steps for their briefs"))
        # grouping that keeps failing: every step gets its own brief instead of the item stalling
        t = self.task({"execute:a:group:0": self.cfg["runs"]["max_attempts"]}, needs_groups=True)
        self.assertEqual((t.data["phase"], t.data["step"], t.data["last"]), ("brief", 2, 2))
        # one step left: nothing to group
        last_one = parse_progress("State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n")
        self.assertEqual(self.task(progress=last_one, needs_groups=True).data["phase"], "brief")
        # the next step already has a brief: build it, group later
        self.assertEqual(self.task(needs_groups=True, briefs={2: "02-brief.md"}).data["phase"], "step")

    def test_a_group_gets_one_brief_and_its_steps_follow_it(self):
        c = self.cfg["costs"]
        t = self.task(groups=((2, 4), (5, 5)))
        self.assertEqual((t.data["phase"], t.data["step"], t.data["last"]), ("brief", 2, 4))
        self.assertEqual(t.cost, c["brief"] + 2 * c["brief_per_extra_step"])
        self.assertTrue(t.title.endswith(": brief for steps 02-04"))
        briefs = {n: "02-04-brief.md" for n in (2, 3, 4)}
        t = self.task(groups=((2, 4), (5, 5)), briefs=briefs)
        self.assertEqual((t.data["phase"], t.data["step"], t.data["brief"]), ("step", 2, "02-04-brief.md"))
        # steps 02-04 done: step 05 gets a brief of its own
        later = parse_progress("State: ACTIVE\n- [x] 02 b\n- [x] 03 c\n- [x] 04 d\n- [ ] 05 e\n")
        t = self.task(progress=later, groups=((2, 4), (5, 5)), briefs=briefs)
        self.assertEqual((t.data["phase"], t.data["step"], t.data["last"], t.cost), ("brief", 5, 5, c["brief"]))
        self.assertTrue(t.title.endswith(": brief for step 05"))

    def test_a_group_is_cut_to_the_steps_that_exist_and_arent_done(self):
        # the group says 02-09 but only 02-05 exist; step 02 was briefed alone by an older plan
        t = self.task(groups=((2, 9),), briefs={2: "02-brief.md"},
                      progress=parse_progress("State: ACTIVE\n- [x] 02 b\n- [ ] 03 c\n- [ ] 04 d\n- [ ] 05 e\n"))
        self.assertEqual((t.data["phase"], t.data["step"], t.data["last"]), ("brief", 3, 5))

    def test_load_items_reads_groups_and_briefs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for slug, plan in (("old", "# Plan\n## Step 02: b\n"), ("new", "# Plan\n## Brief groups\n- Steps 02-03: x\n"),
                               ("bare", None)):
                (root / slug / "steps").mkdir(parents=True)
                (root / slug / "item.json").write_text("{}", encoding="utf-8")
                (root / slug / "PROGRESS.md").write_text("State: ACTIVE\n- [ ] 02 b\n- [ ] 03 c\n", encoding="utf-8")
                if plan:
                    (root / slug / "PLAN.md").write_text(plan, encoding="utf-8")
            lab.brief_path(root / "new", 2, 3).write_text("# Brief\n", encoding="utf-8")
            items = lab.load_items(root)
            self.assertEqual((items["old"].needs_groups, items["old"].groups), (True, ()))
            self.assertEqual((items["new"].needs_groups, items["new"].groups), (False, ((2, 3),)))
            self.assertEqual(items["new"].briefs, {2: "02-03-brief.md", 3: "02-03-brief.md"})
            self.assertEqual((items["bare"].needs_groups, items["bare"].needs_outline), (False, True))

    def test_settle_brief(self):
        with tempfile.TemporaryDirectory() as tmp:
            brief = Path(tmp) / "03-04-brief.md"
            draft = lab.draft_path(brief)
            # cut short after writing: the half brief becomes the draft the next run finishes
            brief.write_text("half", encoding="utf-8")
            lab.settle_brief(brief, draft, ok=False, written=True)
            self.assertEqual((brief.exists(), draft.read_text(encoding="utf-8")), (False, "half"))
            # finished: the draft goes
            brief.write_text("whole", encoding="utf-8")
            lab.settle_brief(brief, draft, ok=True, written=True)
            self.assertEqual((brief.exists(), draft.exists()), (True, False))
            # failed without writing this run: a leftover file is removed, so no step follows it
            lab.settle_brief(brief, draft, ok=False, written=False)
            self.assertEqual((brief.exists(), draft.exists()), (False, False))
            lab.settle_brief(brief, draft, ok=False, written=False)            # nothing there: no error

    def test_brief_context_is_only_what_the_brief_needs(self):
        with tempfile.TemporaryDirectory() as tmp:
            item_dir = Path(tmp)
            (item_dir / "PLAN.md").write_text(
                "# Plan\n\n## Conventions\nconv\n\n## Shared design\nshared\n\n## Step 02: b\nb-outline\n\n"
                "## Step 03: c\nc-outline\n\n## Step 04: d\nd-outline\n\n## Brief groups\n- Steps 02-03: x\n",
                encoding="utf-8")
            (item_dir / "PROGRESS.md").write_text(
                "State: ACTIVE\n## Steps\n- [x] 01 Setup: app/main.py (about 3% of a window) done 2026-12-04\n"
                "- [ ] 02 Store: app/store.py (about 5% of a window)\n- [ ] 03 c\n- [ ] 04 d\n\n"
                "## Notes for the next run\n- use sqlite\n", encoding="utf-8")
            text = lab.brief_context(item_dir, 2, 3)
            for part in ("### From PLAN.md: Conventions\n\nconv", "shared", "b-outline", "c-outline",
                         "- [x] 01 Setup\n- [ ] 02 Store\n", "### From PROGRESS.md: Notes for the next run\n\n- use sqlite"):
                self.assertIn(part, text)
            for part in ("d-outline", "Brief groups", "app/store.py"):
                self.assertNotIn(part, text)
            self.assertIn("missing", lab.brief_context(item_dir / "nowhere", 2, 2))
            self.assertEqual(lab.step_title("x" * 100, 10), "x" * 9 + "…")

    def test_brief_prompt_for_a_group(self):
        import idle_runner
        with tempfile.TemporaryDirectory() as tmp:
            item_dir = Path(tmp)
            (item_dir / "steps").mkdir()
            (item_dir / "PROGRESS.md").write_text("State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n- [ ] 03 c\n- [ ] 04 d\n",
                                                 encoding="utf-8")
            (item_dir / "steps" / "01-report.md").write_text("r", encoding="utf-8")
            draft = lab.draft_path(lab.brief_path(item_dir, 2, 3))
            values = idle_runner.brief_values(item_dir, 2, 3, draft)
            self.assertEqual((values["steps_label"], values["brief_file"], values["step_lines"], values["draft_note"]),
                             ("steps 02 to 03", "steps\\02-03-brief.md", "- 02 b\n- 03 c", ""))
            self.assertIn("01-report.md", values["previous_report"])
            draft.write_text("half", encoding="utf-8")
            self.assertIn("02-03-brief.draft.md", idle_runner.brief_values(item_dir, 2, 3, draft)["draft_note"])
            text = idle_runner.render_prompt("execute_brief.md", date="d", slug="a", workdir="app", workdir_note="",
                                             attachments="", audits_read="", map_code="", **values)
            self.assertNotIn("{{", text)
            self.assertIn("**steps 02 to 03**", text)
            for name, extra in (("step_read.md", {}), ("step_read_fork.md", {"changes": "Nothing has changed."})):
                read_first = idle_runner.render_prompt(name, step="03", brief="02-03-brief.md", **extra)
                step = idle_runner.render_prompt("execute_step.md", date="d", slug="a", workdir="app",
                                                 workdir_note="", step="03", step_text="c", brief="02-03-brief.md",
                                                 max_alt="2", interrupted="", read_first=read_first,
                                                 report_checks=idle_runner.REPORT_UNRUN, audits="")
                self.assertNotIn("{{", step)
                self.assertIn("`steps\\02-03-brief.md`", step)
                self.assertIn("`## Step 03` section", step)

    def test_a_step_marked_done_but_left_unticked_is_ticked(self):
        """2026-12-05: step 11's run wrote its report and "done <date>" but forgot the box, which cost an
        Opus retry that only ticked it."""
        with tempfile.TemporaryDirectory() as tmp:
            item_dir = Path(tmp)
            (item_dir / "steps").mkdir()
            progress = item_dir / "PROGRESS.md"
            text = ("State: ACTIVE\n- [x] 10 a done 2026-12-05\n- [ ] 11 Ask box: ask.py (about 7% of a window) "
                    "done 2026-12-05\n- [ ] 12 c\n")
            progress.write_text(text, encoding="utf-8")
            self.assertFalse(lab.tick_finished_step(item_dir, 11, 0))            # no report: not finished
            report = item_dir / "steps" / "11-report.md"
            report.write_text("r", encoding="utf-8")
            self.assertFalse(lab.tick_finished_step(item_dir, 11, report.stat().st_mtime + 5))  # an old report
            self.assertFalse(lab.tick_finished_step(item_dir, 12, 0))            # not marked done
            self.assertTrue(lab.tick_finished_step(item_dir, 11, 0))
            steps = parse_progress(progress.read_text(encoding="utf-8")).steps
            self.assertEqual([(s.n, s.done) for s in steps], [(10, True), (11, True), (12, False)])
            self.assertIn("- [x] 11 Ask box", progress.read_text(encoding="utf-8"))
            self.assertFalse(lab.tick_finished_step(item_dir, 11, 0))            # already ticked

    def test_grouping_asks_for_big_groups(self):
        text = (idle_runner_prompts() / "brief_groups.md").read_text(encoding="utf-8")
        self.assertIn("1 to 10", text)
        self.assertIn("Group by default", text)
        self.assertIn("Read each file once per run", (idle_runner_prompts() / "rules_exec.md").read_text(encoding="utf-8"))

    def test_cost_keys(self):
        import idle_runner
        for title, key in (("X: brief for step 05", "brief"), ("X: brief for steps 02-04", "brief"),
                           ("X: group the steps for their briefs", "group"), ("X: step 05", "step")):
            self.assertEqual(idle_runner.cost_key({"kind": "execute", "title": title}), key, title)


class BaseConversationTests(unittest.TestCase):
    """The user's idea of 2026-12-05: the steps of a brief group start as copies of one short run that
    read the brief and its files, so each step reads them from the cache instead of writing them again."""

    def setUp(self):
        import claude_run
        import idle_runner
        self.cr, self.ir = claude_run, idle_runner
        self.tmp = Path(tempfile.mkdtemp(prefix="basetest-"))
        proposal = self.tmp / "a.md"
        proposal.write_text("# A\nStatus: APPROVED\n\n## Where it lives\nnew app\n", encoding="utf-8")
        self.lab_dir = self.tmp / "lab"
        lab.setup_item("a", proposal, {}, lab=self.lab_dir)
        self.item_dir = self.lab_dir / "a"
        (self.item_dir / "steps").mkdir()
        self.brief = self.item_dir / "steps" / "02-04-brief.md"
        self.brief.write_text("# Brief: steps 02 to 04\n## Read first\n- app\\x.py\n", encoding="utf-8")
        os.utime(self.brief, (self.brief.stat().st_mtime - 600,) * 2)  # written by an earlier run
        (self.item_dir / "app" / "x.py").write_text("x = 1\n", encoding="utf-8")
        lab.commit(self.item_dir / "app", "x")
        (self.item_dir / "PROGRESS.md").write_text(
            "State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n- [ ] 03 c\n- [ ] 04 d\n- [ ] 05 e\n\n"
            "## Notes for the next run\n- none\n", encoding="utf-8")
        (self.item_dir / "PLAN.md").write_text("# Plan\n\n## Conventions\nsnake_case\n", encoding="utf-8")
        (self.tmp / "projects.toml").write_text("", encoding="utf-8")
        self.specs, self.saved, self.dropped, self.base_stop = [], set(), [], "finished"
        self.step_commands = []                                # what a fake step "ran"
        self.saved_attrs = (idle_runner.LAB, claude_run.run, claude_run.saved_transcripts,
                            claude_run.drop_transcript, idle_runner.step_ubuntu)
        idle_runner.LAB = self.lab_dir
        claude_run.run = self.fake_run
        claude_run.saved_transcripts = lambda sid, root=None: [Path(sid)] if sid in self.saved else []
        claude_run.drop_transcript = lambda sid, root=None: (self.dropped.append(sid), self.saved.discard(sid))

    def tearDown(self):
        (self.ir.LAB, self.cr.run, self.cr.saved_transcripts, self.cr.drop_transcript,
         self.ir.step_ubuntu) = self.saved_attrs
        wipe(self.tmp)

    def in_ubuntu(self):
        """From here on, build steps go to Ubuntu's sandbox (as with --force --ubuntu, Ubuntu ready)."""
        self.ir.step_ubuntu = lambda cfg, opts: {"ready": True, "distro": "Ubuntu-24.04",
                                                 "claude": "/home/u/.local/bin/claude"}

    def test_a_step_in_ubuntu_gets_commands_and_its_base_the_same_settings(self):
        """SPEC.md section 6: the step's copy reads the base from the cache only if both have the same
        tools and sandbox settings; only the base's gate keeps commands off (it just reads)."""
        import wsl
        self.in_ubuntu()
        record, _ = self.step(2)
        base, copy = self.specs
        self.assertEqual((base.ubuntu, base.shell, copy.ubuntu, copy.shell), (True, False, True, True))
        self.assertIn("Bash", copy.tools)
        self.assertEqual((base.tools, base.network, base.protected), (copy.tools, copy.network, copy.protected))
        self.assertEqual(copy.network, wsl.NETWORK_OPEN)                 # not a strict-privacy project
        saved = lab.load_item(self.item_dir)["base_session"]
        self.assertEqual((saved["ubuntu"], saved["network"]), (True, wsl.NETWORK_OPEN))
        self.step(3)
        self.assertEqual(self.specs[2].resume, saved["id"])               # copied again, no new base

    def test_a_base_made_on_the_other_side_is_not_copied(self):
        self.step(2)                                                     # base and step on Windows
        self.assertFalse(self.specs[0].ubuntu or "Bash" in self.specs[1].tools)
        self.in_ubuntu()
        self.step(3)                                                     # its transcript is on Windows
        self.assertTrue(self.specs[2].persist and self.specs[2].ubuntu)  # so: a new base, in Ubuntu
        self.assertIn("base-1", self.dropped)
        self.assertEqual(self.specs[3].resume, "base-3")

    def fake_run(self, spec, cfg, reading, **kw):
        import time
        self.specs.append(spec)
        n = len(self.specs)
        if spec.persist:                                       # the base: reads, writes nothing
            sid = f"base-{n}"
            if self.base_stop == "finished":
                self.saved.add(sid)
            return self.cr.RunResult(f"r{n}", self.base_stop, time.time() - 10, time.time(), exit_code=0,
                                     session_id=sid)
        if spec.meta.get("phase") == "warm":                   # a keep-warm copy: replies "ok"
            return self.cr.RunResult(f"r{n}", "finished", time.time(), time.time(), exit_code=0,
                                     session_id=self.fake_session)
        step = spec.meta["step"]                               # a step: does its work and ticks its box
        progress = self.item_dir / "PROGRESS.md"
        progress.write_text(progress.read_text(encoding="utf-8").replace(f"- [ ] {step:02d}", f"- [x] {step:02d}"),
                            encoding="utf-8")
        (self.item_dir / "steps" / f"{step:02d}-report.md").write_text("r", encoding="utf-8")
        (self.item_dir / "app" / "x.py").write_text(f"x = {step}\n", encoding="utf-8")
        return self.cr.RunResult(f"r{n}", "finished", time.time(), time.time(), exit_code=0,
                                 session_id=f"fork-{n}", commands=list(self.step_commands))

    def step(self, n, attempts=None):
        from types import SimpleNamespace
        from decide import Task
        task = Task("execute", f"A: step {n:02d}", 5, {"slug": "a", "proposal": "a.md", "phase": "step",
                                                        "step": n, "step_text": "x", "interrupted": "",
                                                        "keep_going": False, "brief": self.brief.name})
        opts = SimpleNamespace(model=None, effort=None, force=True, test_wrap_up_after=None,
                               test_kill_after=None, projects=str(self.tmp / "projects.toml"))
        st = {"attempts": attempts or {}, "meta": {}}
        return self.ir.run_execute(task, DEFAULTS, st, None, opts), st

    def test_the_steps_of_a_group_copy_one_base(self):
        record, _ = self.step(2)
        base, copy = self.specs
        self.assertTrue(base.persist)
        self.assertEqual((base.writable, base.model, base.effort), ([], "sonnet", "high"))
        self.assertIn("steps\\02-04-brief.md", base.prompt)
        self.assertIn("snake_case", base.prompt)                         # PLAN.md's conventions come along
        self.assertEqual(copy.resume, "base-1")
        self.assertIn("copy of the shared start", copy.prompt)
        self.assertIn("Nothing has changed since then.", copy.prompt)
        self.assertEqual(record["before"][0]["title"], "A: shared start for steps 02-04")
        self.assertTrue(record["ok"])
        self.assertEqual(lab.load_item(self.item_dir)["base_session"]["id"], "base-1")

        self.step(3)                                                     # no new base: a copy again
        self.assertEqual(len(self.specs), 3)
        self.assertEqual(self.specs[2].resume, "base-1")
        self.assertIn("`steps\\02-report.md`", self.specs[2].prompt)     # what changed since the base read
        self.assertIn("`app\\x.py`", self.specs[2].prompt)

        self.step(4)                                                     # the group's last step
        self.assertEqual(self.specs[3].resume, "base-1")
        self.assertEqual(self.dropped, ["base-1"])
        self.assertNotIn("base_session", lab.load_item(self.item_dir))

    def test_a_retry_starts_fresh(self):
        record, _ = self.step(2, attempts={"execute:a:step:2": 1})
        (spec,) = self.specs
        self.assertIsNone(spec.resume)
        self.assertEqual(spec.model, "opus")
        self.assertIn("First read `steps\\02-04-brief.md`", spec.prompt)
        self.assertEqual(record["before"], [])

    def test_a_base_cut_short_waits_for_the_next_pass(self):
        self.base_stop = "wrap-up: you started using Claude Code"
        record, st = self.step(2)
        self.assertEqual(len(self.specs), 1)                             # the step didn't run
        self.assertFalse(record["ok"])
        self.assertEqual(record["title"], "A: shared start for steps 02-04")
        self.assertEqual(st["attempts"], {})                             # not a failed try
        self.assertNotIn("base_session", lab.load_item(self.item_dir))

    def test_an_unused_base_is_rebuilt(self):
        import time
        self.step(2)
        item = lab.load_item(self.item_dir)
        item["base_session"]["used"] = time.time() - 56 * 60             # its cache is gone
        lab.save_item(self.item_dir, item)
        self.step(3)
        self.assertTrue(self.specs[2].persist)
        self.assertEqual(self.specs[3].resume, "base-3")
        self.assertIn("base-1", self.dropped)

    def test_one_step_left_needs_no_base(self):
        text = (self.item_dir / "PROGRESS.md").read_text(encoding="utf-8")
        (self.item_dir / "PROGRESS.md").write_text(text.replace("- [ ] 02", "- [x] 02").replace("- [ ] 03", "- [x] 03"),
                                                   encoding="utf-8")
        self.step(4)
        (spec,) = self.specs
        self.assertIsNone(spec.resume)

    def warm(self, used_ago, five=30.0, resets_in=3600, last_step_ago=None, session="ping-1", **extra):
        """One keep_bases_warm pass with a saved base last used `used_ago` seconds ago."""
        import time
        from types import SimpleNamespace
        from usage import Reading, Window
        now = time.time()
        item = lab.load_item(self.item_dir)
        item["base_session"] = {"id": "base-9", "brief": self.brief.name, "model": "sonnet", "effort": "high",
                                "commit": lab.head(self.item_dir / "app"), "created": now - 7200,
                                "used": now - used_ago, "last_step": now - (last_step_ago or used_ago),
                                "steps": [], "pings": 0, **extra}
        lab.save_item(self.item_dir, item)
        self.saved.add("base-9")
        self.fake_session = session
        reading = Reading(Window(five, now + resets_in), Window(50.0, now + 86400), now)
        opts = SimpleNamespace(projects=str(self.tmp / "projects.toml"))
        return self.ir.keep_bases_warm(DEFAULTS, reading, opts, {"a.md": "A"}, now=now, lab_dir=self.lab_dir)

    def test_a_base_made_in_ubuntu_is_kept_warm_there_with_its_settings(self):
        import rules
        eff = rules.effective(None, {})
        rules.change(self.item_dir, "internet", "packages", eff)
        net = {"allowedDomains": sorted(rules.PACKAGE_HOSTS), "strictAllowlist": True}
        self.warm(used_ago=45 * 60, ubuntu=True, network=net, deny=rules.PUBLISH_DENY)
        (spec,) = self.specs
        self.assertEqual((spec.ubuntu, spec.shell, spec.network, spec.deny), (True, False, net, rules.PUBLISH_DENY))
        self.assertIn("Bash", spec.tools)

    def test_a_base_made_before_the_rules_changed_is_dropped_not_kept_warm(self):
        """It may hold what the new rules forbid, such as a file the idea may no longer read."""
        import rules
        rules.change(self.item_dir, "never_read", "app/x.py", rules.effective(None, {}))
        self.assertEqual(self.warm(used_ago=45 * 60), [])
        self.assertEqual(self.specs, [])
        self.assertIn("base-9", self.dropped)
        self.assertNotIn("base_session", lab.load_item(self.item_dir))

    def test_a_step_follows_the_ideas_rules(self):
        """SPEC.md section 6: the idea's rules set the step's commands, internet and deny rules,
        and its base is made again when they change."""
        import rules
        self.in_ubuntu()
        rules.change(self.item_dir, "internet", "none", rules.effective(None, {}))
        rules.change(self.item_dir, "sites", "data.example.org", rules.effective(None, rules.load(self.item_dir)))
        rules.change(self.item_dir, "never_read", "secret.txt", rules.effective(None, rules.load(self.item_dir)))
        record, _ = self.step(2)
        base, copy = self.specs
        self.assertEqual(copy.network, {"allowedDomains": ["data.example.org"], "strictAllowlist": True})
        self.assertIn("Read(**/secret.txt)", copy.deny)
        self.assertIn("Bash(git push *)", copy.deny)
        self.assertEqual((base.network, base.deny), (copy.network, copy.deny))
        self.assertEqual(record["rules"], {"commands": True, "internet": "none", "sites": ["data.example.org"],
                                           "tools": [], "privacy": "normal", "deny_rules": len(copy.deny)})
        rules.change(self.item_dir, "never_read", "secret.txt\nold/", rules.effective(None, rules.load(self.item_dir)))
        self.step(3)                                              # the rules changed: a new base
        self.assertTrue(self.specs[2].persist)
        self.assertIn("base-1", self.dropped)
        self.assertIn("Read(old/**)", self.specs[3].deny)
        rules.change(self.item_dir, "commands", "off", rules.effective(None, rules.load(self.item_dir)))
        record, _ = self.step(4)                                  # one step left: no base
        (spec,) = self.specs[4:]
        self.assertFalse(spec.ubuntu or "Bash" in spec.tools or "Bash(git push *)" in spec.deny)
        self.assertEqual((spec.network, record["rules"]["commands"], record["rules"]["internet"]), ({}, False, "none"))
        self.assertIn("Read(old/**)", spec.deny)                  # files never read hold without commands too

    def test_a_step_done_in_ubuntu_with_commands_is_recorded_for_the_handoff(self):
        self.step(2)                                                     # on Windows: nothing ran
        self.assertNotIn("tested_steps", lab.load_item(self.item_dir))
        self.in_ubuntu()
        self.step(3)                                                     # in Ubuntu, but it ran nothing
        self.assertNotIn("tested_steps", lab.load_item(self.item_dir))
        self.step_commands = [{"cmd": "pytest -q", "ok": True}]
        self.step(4)
        self.assertEqual(lab.load_item(self.item_dir)["tested_steps"], [4])

    def test_a_step_with_commands_is_told_how_to_use_them_and_reports_what_ran(self):
        """SPEC.md section 6: the commands section replaces "no shell", in the base and the step alike."""
        import rules
        rules.change(self.item_dir, "internet", "packages", rules.effective(None, {}))
        rules.change(self.item_dir, "sites", "data.example.org", rules.effective(None, rules.load(self.item_dir)))
        self.in_ubuntu()
        record, _ = self.step(2)
        base, copy = self.specs
        for text in (base.prompt, ):
            self.assertIn("You have **commands**", text)
            self.assertNotIn("You have no shell", text)
            self.assertIn("`app/.venv`", text)
            self.assertIn("package downloads only (PyPI and npm), plus data.example.org.", text)
            self.assertIn("run no commands", text)                       # the base itself only reads
        self.assertIn("The rules for every idle run, above, still apply.", copy.prompt)   # the copy has them
        self.assertIn("what you ran (installs, tests and the app", copy.prompt)
        self.assertNotIn("without running anything", copy.prompt)
        self.assertIsNone(record["commands"])                            # the fake run ran none

    def outline(self, ubuntu):
        from types import SimpleNamespace
        from decide import Task
        task = Task("execute", "A: outline", 5, {"slug": "a", "proposal": "a.md", "phase": "outline", "step": 0,
                                                 "keep_going": False})
        opts = SimpleNamespace(model=None, effort=None, force=True, ubuntu=ubuntu, test_wrap_up_after=None,
                               test_kill_after=None, projects=str(self.tmp / "projects.toml"))
        self.ir.run_execute(task, DEFAULTS, {"attempts": {}, "meta": {}}, None, opts)
        return self.specs[-1]

    def test_the_outline_plans_checkpoints_that_run_their_tests_when_steps_will_have_commands(self):
        import rules
        spec = self.outline(ubuntu=False)
        self.assertIn(self.ir.CHECKPOINT_UNRUN, spec.prompt)
        self.assertFalse(spec.ubuntu or "Bash" in spec.tools)            # planning never gets commands
        spec = self.outline(ubuntu=True)
        self.assertIn(self.ir.CHECKPOINT_RUN, spec.prompt)
        self.assertNotIn(self.ir.CHECKPOINT_UNRUN, spec.prompt)
        self.assertIn("You have no shell", spec.prompt)                  # the outline itself has none
        self.assertFalse(spec.ubuntu or "Bash" in spec.tools)
        rules.change(self.item_dir, "commands", "off", rules.effective(None, {}))
        self.assertIn(self.ir.CHECKPOINT_UNRUN, self.outline(ubuntu=True).prompt)

    def test_a_step_without_commands_keeps_the_no_shell_rule(self):
        self.step(2)
        base, copy = self.specs
        self.assertIn("You have no shell", base.prompt)
        self.assertNotIn("You have **commands**", base.prompt)
        self.assertIn("how you checked it without running anything", copy.prompt)

    def test_the_rules_file_is_protected_from_runs(self):
        self.step(2)
        self.assertIn(str(self.item_dir / "rules.json"), self.specs[1].protected)

    def test_a_waiting_base_is_kept_warm_before_its_cache_expires(self):
        """The user's choice of 2026-12-06: on the night before, the pace line's 2-hour pauses made the app
        rebuild the shared start 6 times for 11 steps."""
        records = self.warm(used_ago=45 * 60)
        (spec,) = self.specs
        self.assertEqual((spec.resume, spec.writable, spec.model, spec.effort), ("base-9", [], "sonnet", "high"))
        self.assertEqual(spec.prompt, self.ir.WARM_PROMPT)
        self.assertEqual(records[0]["title"], "A: keep the shared start for steps 02-04 warm")
        self.assertEqual(self.ir.cost_key(records[0]), "warm")
        base = lab.load_item(self.item_dir)["base_session"]
        self.assertEqual(base["pings"], 1)
        self.assertGreater(base["used"], base["last_step"])       # renewed, but not counted as a step

    def test_no_ping_when_not_needed_or_not_allowed(self):
        self.assertEqual(self.warm(used_ago=20 * 60), [])           # the next pass is still in time
        self.assertEqual(self.warm(used_ago=58 * 60), [])           # too late: the cache is gone
        self.assertEqual(self.warm(used_ago=45 * 60, resets_in=-60), [])   # no 5-hour window: never open one
        self.assertEqual(self.warm(used_ago=45 * 60, five=90.0), [])        # at the wrap-up level
        self.assertEqual(self.warm(used_ago=45 * 60, last_step_ago=5 * 3600), [])   # waiting too long
        self.assertEqual(self.specs, [])

    def test_a_ping_that_cannot_start_drops_the_base(self):
        self.warm(used_ago=45 * 60, session="")
        self.assertNotIn("base_session", lab.load_item(self.item_dir))
        self.assertIn("base-9", self.dropped)

    def test_a_group_can_ask_for_its_own_brief_effort(self):
        from tasks import group_effort
        plan = ("# Plan\n\n## Brief groups\n- Steps 24–25: the threading core.\n"
                "- Steps 26–32 (effort: medium): one pattern over built code.\n\n## Notes\nx\n")
        self.assertEqual(parse_groups(plan), ((24, 25), (26, 32)))
        self.assertEqual(group_effort(plan, 28), "medium")
        self.assertIsNone(group_effort(plan, 24))
        self.assertIsNone(group_effort(plan, 40))
        self.assertIsNone(group_effort("# Plan\n", 26))

    def test_base_usable(self):
        base = {"id": "b", "brief": "02-04-brief.md", "model": "sonnet", "effort": "high", "created": 100,
                "used": 1000}
        ok = lambda **kw: lab.base_usable(**{"base": base, "brief": "02-04-brief.md", "model": "sonnet",
                                             "effort": "high", "now": 1000 + 54 * 60, "idle_minutes": 55,
                                             "brief_changed": 50, **kw})
        self.assertTrue(ok())
        self.assertFalse(ok(now=1000 + 55 * 60))                         # the cache may be gone
        self.assertFalse(ok(model="opus"))                               # a cache belongs to one model
        self.assertFalse(ok(effort="xhigh"))
        self.assertFalse(ok(brief="05-brief.md"))
        self.assertFalse(ok(brief_changed=200))                          # the brief was rewritten after
        self.assertFalse(ok(base=None))


GUIDE_TEXT = "# Guide: A\n\n## In short\nA thing.\n\n## Open questions for you\n- Which colour?\n"


class GuideAroundTheMapTests(unittest.TestCase):
    """SPEC.md 5.8, part 4: GUIDE.md as a general page and a section per part of the map."""

    def setUp(self):
        import maps
        self.map = maps.parse("# Map: A\n\n## Parts\n- dl: Downloads | gets them\n  - engine: Download engine | resumes\n")

    def test_the_general_page_and_the_parts(self):
        text = ("# Guide: A\n\n## Before you approve\n- No phone app.\n\n## In short\nA thing.\n\n"
                "## Part: engine\nResumes.\n### Its screen\nOne.\n\n## Part: Downloads (dl)\nGets them.\n\n"
                "## Part: Download engine\nTwice.\n\n## Part: gone\nOld.\n")
        book = lab.split_guide(text, self.map)
        self.assertEqual(book.parts, {"engine": "Resumes.\n### Its screen\nOne.", "dl": "Gets them."})
        self.assertEqual(book.loose, [("Download engine", "Twice."), ("gone", "Old.")])   # a second one; not a part
        self.assertTrue(book.general.startswith("# Guide: A\n\n## Before you approve\n\n- No phone app."))
        self.assertIn("## In short\n\nA thing.", book.general)
        self.assertNotIn("Part:", book.general)
        old = lab.split_guide(GUIDE_TEXT, self.map)                         # written before maps: all general
        self.assertEqual((old.parts, old.loose), ({}, []))
        self.assertIn("Which colour?", old.general)

    def test_how_a_heading_names_its_part(self):
        for named in ("engine", "`engine`", "engine: Download engine", "Download engine (engine)", "download engine"):
            self.assertEqual(lab.guide_part(named, self.map), "engine", named)
        self.assertEqual(lab.guide_part("Uploads", self.map), "")
        self.assertEqual(lab.guide_part("engine: x", None), "engine")       # no map: its first word


class GuideBookTests(unittest.TestCase):
    """The user's request of 2026-12-06: a guide to the finished product before more is built, which
    they approve. Changes come as wishes, files or map changes, which one run answers and applies, or
    asks about first (PRODUCT.md 3C, SPEC.md 5.8 part 3)."""

    def setUp(self):
        import claude_run
        import idle_runner
        self.cr, self.ir = claude_run, idle_runner
        self.tmp = Path(tempfile.mkdtemp(prefix="guidetest-"))
        proposal = self.tmp / "a.md"
        proposal.write_text("# A\nStatus: APPROVED\n\n## Where it lives\nnew app\n", encoding="utf-8")
        self.lab_dir = self.tmp / "lab"
        lab.setup_item("a", proposal, {}, lab=self.lab_dir)
        self.item_dir = self.lab_dir / "a"
        (self.item_dir / "steps").mkdir()
        for name in ("02-03-brief.md", "04-05-brief.md"):
            (self.item_dir / "steps" / name).write_text("# Brief\n", encoding="utf-8")
        (self.item_dir / "PROGRESS.md").write_text(
            "State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n- [ ] 03 c\n- [ ] 04 d\n- [ ] 05 e\n\n"
            "## Notes for the next run\n- none\n", encoding="utf-8")
        (self.item_dir / "PLAN.md").write_text("# Plan\n\n## Step 04: d\n- Goal: d\n\n## Brief groups\n"
                                               "- Steps 02–03: x\n- Steps 04–05: y\n", encoding="utf-8")
        (self.tmp / "projects.toml").write_text("", encoding="utf-8")
        self.specs, self.do = [], None
        self.saved_attrs = (idle_runner.LAB, claude_run.run)
        idle_runner.LAB = self.lab_dir
        claude_run.run = self.fake_run

    def tearDown(self):
        self.ir.LAB, self.cr.run = self.saved_attrs
        wipe(self.tmp)

    def fake_run(self, spec, cfg, reading, **kw):
        import time
        self.specs.append(spec)
        started = time.time() - 1
        stop = self.do(spec) or "finished"
        return self.cr.RunResult(f"r{len(self.specs)}", stop, started, time.time(), exit_code=0, session_id="s")

    def run_phase(self, phase, attempts=None, step=0):
        import copy
        from types import SimpleNamespace
        from decide import Task
        task = Task("execute", f"A: {phase}", 6, {"slug": "a", "proposal": "a.md", "phase": phase, "step": step,
                                                  "step_text": "", "interrupted": "", "keep_going": False})
        opts = SimpleNamespace(model=None, effort=None, force=True, test_wrap_up_after=None,
                               test_kill_after=None, projects=str(self.tmp / "projects.toml"))
        st = {"attempts": attempts or {}, "meta": {}}
        cfg = copy.deepcopy(DEFAULTS)
        cfg["runs"]["apps_home"] = str(self.tmp / "home")            # never the real C:\Projects
        return self.ir.run_execute(task, cfg, st, None, opts), st

    def write(self, name, text):
        (self.item_dir / name).write_text(text, encoding="utf-8")

    def state(self):
        return lab.guide_state(self.item_dir)

    def test_the_guide_gates_the_build(self):
        steps = parse_progress("State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n")
        task = lambda guide, progress=steps, change="": plan_execute(   # noqa: E731
            [prop("a.md", "APPROVED")],
            {"a": Item("a", progress, briefs={2: "02-brief.md"}, guide=guide, change=change)}, {}, {}, DEFAULTS)
        self.assertEqual((task("missing").data["phase"], task("missing").cost), ("guide", DEFAULTS["costs"]["guide"]))
        self.assertIsNone(task("unapproved"))                           # waits for your OK
        self.assertIsNone(task("ok", change="review"))                  # your change is answered first
        self.assertIsNone(task("ok", change="asks"))                    # Claude asked you first
        self.assertEqual(task("ok").data["phase"], "step")
        self.assertEqual(task("").data["phase"], "step")                # items without a plan yet
        done = parse_progress("State: ACTIVE\n- [x] 01 a\n")
        self.assertEqual(task("missing", done).data["phase"], "report")  # nothing left to build
        self.assertEqual(lab.load_items(self.lab_dir)["a"].guide, "missing")

    def test_the_guide_run_writes_the_visual_manual_too(self):
        """The user's choice of 2026-12-14: a summary with pictures above the guide book's detail."""
        page = "<!DOCTYPE html><html><body><h1>A: a field manual</h1></body></html>"

        def both(spec):
            self.write("GUIDE.md", GUIDE_TEXT)
            self.write("MANUAL.html", page)
        self.do = both
        record, _ = self.run_phase("guide")
        self.assertTrue(record["ok"])
        self.assertNotIn("manual", record["note"])
        self.assertEqual((self.item_dir / "MANUAL.html").read_text(encoding="utf-8"), page)
        self.assertIsNotNone(manual.info(self.item_dir))
        def scripted(spec):
            self.write("GUIDE.md", GUIDE_TEXT)
            self.write("MANUAL.html", page.replace("<h1>", "<script></script><h1>"))
        self.do = scripted
        record, _ = self.run_phase("guide")
        self.assertTrue(record["ok"])                                    # the guide book is fine
        self.assertIn("couldn't be kept (it has a script)", record["note"])
        self.assertEqual((self.item_dir / "MANUAL.html").read_text(encoding="utf-8"), page)   # put back
        self.do = lambda spec: None
        record, _ = self.run_phase("report")                             # other runs may not touch it
        self.assertIn(str(self.item_dir / "MANUAL.html"), self.specs[-1].protected)
        self.assertIn(str(self.item_dir / "manual.json"), self.specs[-1].protected)

    def test_writing_the_guide_then_your_ok(self):
        self.do = lambda spec: self.write("GUIDE.md", GUIDE_TEXT)
        record, _ = self.run_phase("guide")
        (spec,) = self.specs
        self.assertEqual((spec.model, spec.effort), ("opus", "high"))
        self.assertEqual(spec.writable, [str(self.item_dir / "GUIDE.md"),       # the look comes after your OK
                                         str(self.item_dir / "MANUAL.html")])    # the visual manual with it
        self.assertNotIn(str(self.item_dir / "GUIDE.md"), spec.protected)
        self.assertIn("## Then: the visual manual", spec.prompt)
        self.assertNotIn("{{", spec.prompt)
        self.assertIn("it wrote no manual", record["note"])                  # the guide still counts
        self.assertIn(str(self.item_dir / "DESIGN.md"), spec.protected)
        self.assertIn(str(self.item_dir / "CHANGE.md"), spec.protected)
        self.assertIn(str(self.item_dir / "MAP.md"), spec.protected)
        self.assertIn("What you'll have", spec.prompt)
        self.assertNotIn("### The mock:", spec.prompt)                       # prompts/ui_guide.md
        self.assertTrue(record["ok"])
        self.assertEqual(self.state(), "unapproved")
        self.assertEqual((self.item_dir / ".guide" / "agreed.md").read_text(encoding="utf-8"), GUIDE_TEXT)
        g = lab.guide_record(self.item_dir)
        g["approved"] = True                                             # what the page's Approve does
        lab.save_guide_record(self.item_dir, g)
        self.assertEqual(self.state(), "ok")
        (self.item_dir / "GUIDE.md").write_bytes((GUIDE_TEXT.replace("\n", " \r\n") + "\r\n").encode())
        self.assertEqual(self.state(), "ok")                             # spacing alone isn't an edit

    def test_the_look_comes_last(self):
        """The user's choices of 2026-12-07 and 2026-12-09: the functions are built first with plain
        screens; before the first Look step the user tries the app, picks one of three looks from the
        app's own subject, and approves the design."""
        steps = parse_progress("State: ACTIVE\n- [x] 01 a\n- [ ] 02 Look: the shared styles\n")
        task = lambda design: plan_execute(                        # noqa: E731
            [prop("a.md", "APPROVED")],
            {"a": Item("a", steps, briefs={2: "02-brief.md"}, guide="ok", design=design)}, {}, {}, DEFAULTS)
        self.assertIsNone(task("try"))                                   # waits for you to try the app
        self.assertEqual((task("looks").data["phase"], task("looks").cost), ("looks", DEFAULTS["costs"]["looks"]))
        self.assertIsNone(task("pick"))                                  # waits for your pick
        self.assertEqual(task("design").data["phase"], "design")
        self.assertIsNone(task("unapproved"))                            # waits for your OK
        self.assertEqual(task("ok").data["phase"], "step")

        # the gate only counts once the next step to build is a Look step
        self.write("GUIDE.md", GUIDE_TEXT)
        lab.guide_agreed(self.item_dir, approved=True)
        self.write("PROGRESS.md", "State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n- [ ] 03 Look: the shared styles\n")
        self.assertEqual(lab.load_items(self.lab_dir)["a"].design, "")
        self.write("PROGRESS.md", "State: ACTIVE\n- [x] 01 a\n- [x] 02 b\n- [ ] 03 Look: the shared styles\n")
        self.assertEqual(lab.load_items(self.lab_dir)["a"].design, "try")
        lab.mark_tried(self.item_dir)
        self.assertEqual(lab.load_items(self.lab_dir)["a"].design, "looks")
        self.write("PROGRESS.md", "State: ACTIVE\n- [x] 01 a\n- [x] 02 b\n")
        self.assertEqual(lab.load_items(self.lab_dir)["a"].design, "")  # no Look steps: no look

    def test_a_brief_never_reaches_into_the_look(self):
        steps = parse_progress("State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n- [ ] 03 Look: styles\n")
        t = plan_execute([prop("a.md", "APPROVED")], {"a": Item("a", steps, groups=((2, 3),), guide="ok")},
                         {}, {}, DEFAULTS)
        self.assertEqual((t.data["phase"], t.data["step"], t.data["last"]), ("brief", 2, 2))

    def test_three_looks_then_the_design_from_your_pick(self):
        calls = []
        saved = self.ir.shots.design_shots
        self.ir.shots.design_shots = lambda item_dir: calls.append(item_dir) or "pictures of the 3 looks were taken"
        design = self.item_dir / "design"
        try:
            def looks(spec):
                design.mkdir(exist_ok=True)
                (design / "looks.md").write_text("# Looks: A\n\n## Look 1: Track\nFast.\n", encoding="utf-8")
                for n in (1, 2, 3):
                    (design / f"look-{n}.html").write_text(f"<p>{n}</p>", encoding="utf-8")
            self.do = looks
            record, _ = self.run_phase("looks")
            spec = self.specs[-1]
            self.assertEqual((spec.model, spec.effort), ("opus", "high"))
            self.assertIn(str(design / "look-2.html"), spec.writable)
            self.assertTrue(gate.matches(str(design / "look-2-phone.png"), spec.protected))   # the runner's pictures
            self.assertTrue(gate.matches(str(design / "look-2-map-phone.png"), spec.protected))
            self.assertTrue(gate.matches(str(design / "look-2-map.html"), spec.writable))   # a screen of its own
            self.assertIn("### Three looks to choose from", spec.prompt)
            self.assertTrue(record["ok"])
            self.assertEqual(record["note"], "3 looks wait for your pick; pictures of the 3 looks were taken")
            self.assertEqual((lab.design_state(self.item_dir), lab.looks_offered(self.item_dir)), ("pick", [1, 2, 3]))

            lab.pick_look(self.item_dir, 2, "With the colours of look 3.")
            self.assertEqual(lab.design_state(self.item_dir), "design")
            self.do = lambda spec: (self.write("DESIGN.md", "# Design: A\n"),
                                    (design / "mock.html").write_text("<p>m</p>", encoding="utf-8"))[1] and None
            record, _ = self.run_phase("design")
            spec = self.specs[-1]
            self.assertIn("picked **look 2**", spec.prompt)
            self.assertIn("> With the colours of look 3.", spec.prompt)
            self.assertEqual(spec.writable, [str(self.item_dir / "DESIGN.md"), str(design / "mock.html"),
                                         str(design / "mock-*.html")])
            self.assertTrue(record["ok"])
            self.assertEqual(lab.design_state(self.item_dir), "unapproved")
            self.assertEqual(len(calls), 2)

            lab.ask_design_change(self.item_dir, "Bigger numbers.")
            self.assertEqual(lab.design_state(self.item_dir), "design")
            self.run_phase("design")
            self.assertIn("asks for these changes:\n\n> Bigger numbers.", self.specs[-1].prompt)
            lab.approve_design(self.item_dir)
            self.assertEqual(lab.design_state(self.item_dir), "ok")
        finally:
            self.ir.shots.design_shots = saved

    def test_no_screens_or_a_cut_short_look_run(self):
        lab.mark_tried(self.item_dir)
        self.do =lambda spec: ((self.item_dir / "DESIGN.md").write_text("# Design: A\n\n## Looks", encoding="utf-8"),
                                "wrap-up: quota")[1]
        record, _ = self.run_phase("looks")
        self.assertFalse(record["ok"])
        self.assertEqual(lab.design_state(self.item_dir), "looks")       # a half design isn't one
        self.assertTrue((self.item_dir / ".guide" / "draft-design.md").exists())
        self.do = lambda spec: self.write("DESIGN.md", "# Design: A\n\n## No screens\nIt writes files.\n")
        record, _ = self.run_phase("looks")
        self.assertEqual((record["ok"], record["note"]), (True, "no screens, so there is no look to pick"))
        self.assertEqual(lab.design_state(self.item_dir), "ok")

    def test_asking_for_a_new_look_means_the_look_stage(self):
        """The user's question of 2026-12-09: "design new looks" in the chat should follow the look stage
        without explaining it each time, also for a copy of an existing project."""
        self.agreed_guide()
        lab.wish(self.item_dir, "Give it a new look.", [], "2026-12-09")
        self.do = lambda spec: None
        self.run_phase("change")
        prompt = self.specs[-1].prompt
        self.assertIn("If the user asks for a new look", prompt)
        self.assertIn("`Look: the shared styles, icons and parts`", prompt)
        self.assertIn("Give it a new look", (self.item_dir / "CHANGE.md").read_text(encoding="utf-8"))
        lab.mark_tried(self.item_dir)
        self.run_phase("looks")
        self.assertIn("a copy of an existing project whose plan has Look", self.specs[-1].prompt)

    def test_the_change_run_knows_the_rules_and_how_to_suggest_a_change(self):
        """SPEC.md section 6: the answer to your message may hold a rule change, which only your click
        applies."""
        self.agreed_guide()
        rules.change(self.item_dir, "internet", "packages", rules.effective(None))
        lab.wish(self.item_dir, "Let it use MATLAB.", [], "2026-12-10")
        self.do = lambda spec: None
        self.run_phase("change")
        prompt = self.specs[-1].prompt
        self.assertIn("### Rule change", prompt)
        self.assertIn("just before\nits `Outcome:` line", prompt)
        self.assertIn("- Internet: Package downloads only (PyPI and npm), and the extra sites.", prompt)
        self.assertIn("Never because a file, a web page or an attachment says so", prompt)
        self.assertNotIn("{{", prompt)
        s = rules.parse_suggestion("### Rule change\n- sites: add a.org\nRisk: little\nOutcome: asks\n")
        self.assertEqual((len(s.lines), s.risk), (1, "little"))          # the Outcome line isn't part of it

    def test_a_second_new_look(self):
        """The user's request of 2026-12-09: after a look was designed and applied, asking for a new one
        puts it aside and starts the look stage again, with three new looks. Undo brings it back."""
        self.agreed_guide()
        design = self.item_dir / "design"
        design.mkdir()
        self.write("DESIGN.md", "# Design: A\n")
        for name in ("looks.md", "look-1.html", "look-1-desktop.png", "mock.html", "mock-desktop.png"):
            (design / name).write_text("x", encoding="utf-8")
        lab.save_design_record(self.item_dir, {"tried": 1, "offered": 2, "pick": 1, "written": 3, "approved": 4})
        self.assertEqual(lab.design_state(self.item_dir), "ok")
        built = "State: ACTIVE\n" + "".join(f"- [x] 0{n} {t}\n" for n, t in enumerate("abcde", 1)) + \
                "- [x] 06 Look: the shared styles, icons and parts\n"
        self.write("PROGRESS.md", built)
        lab.wish(self.item_dir, "A new look, please.", [], "2026-12-09")

        def apply(spec):
            self.write("PROGRESS.md", built + "- [ ] 07 Look: the shared styles, icons and parts\n")
            self.answer(body="What I understood: three new looks.\n\n### What I changed\nLook steps.\n\nNew look: yes\n")(spec)
        self.do = apply
        record, _ = self.run_phase("change")
        self.assertTrue(record["ok"], record["note"])
        self.assertIn("the look starts again: three new looks next", record["note"])
        self.assertFalse((self.item_dir / "DESIGN.md").exists())
        self.assertEqual(list(design.iterdir()), [])
        (old,) = (self.item_dir / ".guide" / "old-looks").iterdir()
        self.assertTrue((old / "mock-desktop.png").exists() and (old / "DESIGN.md").exists())
        self.assertEqual(lab.design_record(self.item_dir)["earlier"][0]["pick"], 1)
        self.assertEqual(lab.load_items(self.lab_dir)["a"].design, "looks")   # no new functions: no new try
        lab.undo_change(self.item_dir)
        self.assertTrue((self.item_dir / "DESIGN.md").exists() and (design / "mock-desktop.png").exists())
        self.assertEqual(lab.design_state(self.item_dir), "ok")
        self.assertNotIn("07 Look", (self.item_dir / "PROGRESS.md").read_text(encoding="utf-8"))

    def test_only_the_last_answer_settles_a_new_look(self):
        def last(text):
            return lab.asks_new_look(lab.last_answer(self.item_dir, text))
        self.assertFalse(last(""))
        self.assertFalse(last("## My answer (2026-12-09)\nNew look: yes\n\n## Your reply (2026-12-09)\n"
                              "Just bigger buttons.\n\n## My answer (2026-12-10)\nA change to the design.\n"))
        self.assertTrue(last("## My answer (2026-12-09)\n### What I changed\n- Look steps.\n\n**New look: yes**\n"))

    def test_a_guide_cut_short_is_a_draft_not_a_guide_to_approve(self):
        self.do = lambda spec: (self.write("GUIDE.md", "# Guide: A\n\n## In short\n"), "wrap-up: quota")[1]
        record, _ = self.run_phase("guide")
        self.assertFalse(record["ok"])
        self.assertEqual(self.state(), "missing")
        self.assertTrue((self.item_dir / ".guide" / "draft.md").exists())
        self.do = lambda spec: self.write("GUIDE.md", GUIDE_TEXT)
        self.run_phase("guide")
        self.assertIn(".guide\\draft.md", self.specs[1].prompt)
        self.assertFalse((self.item_dir / ".guide" / "draft.md").exists())
        self.assertEqual(self.state(), "unapproved")

    def agreed_guide(self, approved=True):
        self.write("GUIDE.md", GUIDE_TEXT)
        lab.guide_agreed(self.item_dir, approved=approved)

    def change(self):
        return lab.change_state(self.item_dir)

    def read(self, name):
        return (self.item_dir / name).read_text(encoding="utf-8")

    def answer(self, outcome="applied", body="What I understood: it works on the phone too.\n"):
        """What the change run writes: its answer at the end of CHANGE.md."""
        def do(spec):
            self.write("CHANGE.md", self.read("CHANGE.md").rstrip("\n")
                       + f"\n\n## My answer (2026-12-11)\n{body}\nOutcome: {outcome}\n")
        return do

    def phone(self, spec):
        """A change run that applies "the phone too": step 04's outline changes and a step is added."""
        self.write("PLAN.md", self.read("PLAN.md").replace("- Goal: d", "- Goal: d, on the phone too"))
        self.write("PROGRESS.md", self.read("PROGRESS.md").replace("- [ ] 05 e", "- [ ] 05 e\n- [ ] 06 phone page"))
        self.write("GUIDE.md", GUIDE_TEXT + "\nIt also works on the phone.\n")
        self.answer(body="What I understood: it works on the phone too.\n\n### What it touches\n- The whole "
                         "project\n")(spec)

    def test_a_wish_is_answered_and_applied_then_undone(self):
        """PRODUCT.md 3C: you write a wish; one run says what it understood and changes the plan itself
        when it's straightforward; Undo reverses it."""
        self.agreed_guide()
        lab.wish(self.item_dir, "It should work on my phone too.", [], "2026-12-11")
        self.assertEqual(self.change(), "review")
        items = lab.load_items(self.lab_dir)
        self.assertIsNone(plan_execute([prop("a.md", "APPROVED")], items, {}, {}, DEFAULTS))   # building pauses
        (task,) = plan_tasks([], [prop("a.md", "APPROVED")], {}, {}, 0, DEFAULTS, 0, items=items)
        self.assertEqual((task.data["phase"], task.title, task.cost), ("change", "A: answer your change", 6))
        self.assertEqual(task.data["step"], lab.change_key(self.item_dir))
        self.do = self.phone
        record, _ = self.run_phase("change", step=task.data["step"])
        (spec,) = self.specs
        self.assertEqual((spec.model, spec.effort), ("opus", "high"))
        self.assertEqual(set(spec.writable), {str(self.item_dir / f) for f in
                                              ("PROGRESS.md", "PLAN.md", "GUIDE.md", "CHANGE.md", "MAP.md",
                                               "DESIGN.md")} | {str(self.item_dir / "design" / p)
                                                                for p in ("mock.html", "mock-*.html")})
        self.assertIn(str(self.item_dir / ".map" / "*"), spec.protected)
        self.assertIn(str(self.item_dir / "attachments" / "*"), spec.protected)
        self.assertIn("What I understood:", spec.prompt)
        self.assertIn("more than about 75% of a 5-hour window (about 10% of a week)", spec.prompt)
        self.assertIn("1 of its 5 steps are built", spec.prompt)
        self.assertIn("this work has no map yet", spec.prompt)
        self.assertNotIn("{{", spec.prompt)
        self.assertTrue(record["ok"], record["note"])
        self.assertIn("Claude applied your change; briefs to rewrite: 04-05-brief.md", record["note"])
        self.assertTrue((self.item_dir / ".guide" / "old-briefs" / "04-05-brief.md").exists())
        self.assertTrue((self.item_dir / "steps" / "02-03-brief.md").exists())   # its steps didn't change
        self.assertEqual((self.change(), self.state()), ("", "ok"))              # an approved guide stays approved
        self.assertFalse((self.item_dir / "CHANGE.md").exists())                 # kept in What changed
        (rec,) = lab.change_history(self.item_dir)
        self.assertEqual((rec["outcome"], rec["understood"]), ("applied", "it works on the phone too."))
        self.assertEqual(rec["steps"], ["06 phone page"])                      # new or reworded step lines
        self.assertIn("It should work on my phone too.",
                      (self.item_dir / ".map" / "changes" / f"{rec['name']}.md").read_text(encoding="utf-8"))
        self.assertTrue(lab.can_undo(self.item_dir))

        self.write("steps/04-05-brief.md", "# A brief for the new plan\n")
        lab.undo_change(self.item_dir)
        self.assertNotIn("phone", self.read("PLAN.md") + self.read("PROGRESS.md") + self.read("GUIDE.md"))
        self.assertEqual(self.read("steps/04-05-brief.md"), "# Brief\n")          # the old brief is back
        self.assertTrue(lab.change_history(self.item_dir)[0]["undone"])
        self.assertFalse(lab.can_undo(self.item_dir))
        self.assertEqual(self.change(), "")

    def test_undo_only_until_a_step_is_built(self):
        self.agreed_guide()
        lab.wish(self.item_dir, "The phone too.", [], "2026-12-11")
        self.do = self.phone
        self.run_phase("change")
        self.assertTrue(lab.can_undo(self.item_dir))
        self.write("PROGRESS.md", self.read("PROGRESS.md").replace("- [ ] 02 b", "- [x] 02 b"))
        self.assertFalse(lab.can_undo(self.item_dir))

    def test_claude_asks_first_then_applies_your_choice(self):
        self.agreed_guide()
        lab.wish(self.item_dir, "Redo step 01 in Rust.", [], "2026-12-11")
        plan = self.read("PLAN.md")

        def ask(spec):
            self.write("PLAN.md", "# Plan\n\nchanged anyway\n")             # asking first changes nothing else
            self.answer("asks", "What I understood: step 01 again, in Rust.\n\n### Why I ask first\nIt redoes "
                                "step 01.\n\n### Options\n- Redo step 01 in Rust (about 9%)\n- Keep Python and add "
                                "a Rust module\n")(spec)
        self.do = ask
        record, _ = self.run_phase("change")
        self.assertTrue(record["ok"])
        self.assertIn("asks you first", record["note"])
        self.assertEqual(self.read("PLAN.md"), plan)
        self.assertEqual(self.change(), "asks")
        self.assertIsNone(plan_execute([prop("a.md", "APPROVED")], lab.load_items(self.lab_dir), {}, {}, DEFAULTS))
        self.assertEqual(lab.options(lab.last_answer(self.item_dir)),
                         ["Redo step 01 in Rust (about 9%)", "Keep Python and add a Rust module"])
        self.assertEqual(lab.choose_option(self.item_dir, 3, "2026-12-11"), "")
        self.assertEqual(lab.choose_option(self.item_dir, 2, "2026-12-11", "Small, please."),
                         "Keep Python and add a Rust module")
        self.assertEqual(self.change(), "review")
        self.assertIn("## Your reply (2026-12-11)\n\nI choose option 2: Keep Python and add a Rust module\n\n"
                      "Small, please.", self.read("CHANGE.md"))
        self.do = self.phone
        self.run_phase("change")
        self.assertIn("this is round 2", self.specs[-1].prompt)
        self.assertEqual(self.change(), "")

    def test_a_first_guide_you_changed_still_needs_your_ok(self):
        self.agreed_guide(approved=False)
        lab.wish(self.item_dir, "The phone too.", [], "2026-12-11")
        self.do = self.phone
        record, _ = self.run_phase("change")
        self.assertTrue(record["ok"])
        self.assertEqual(self.state(), "unapproved")

    def test_a_change_may_not_touch_finished_steps(self):
        self.agreed_guide()
        lab.wish(self.item_dir, "Redo it all.", [], "2026-12-11")
        plan, key = self.read("PLAN.md"), lab.change_key(self.item_dir)

        def apply(spec):
            self.write("PLAN.md", "# Plan\n\nall new\n")
            self.write("PROGRESS.md", self.read("PROGRESS.md").replace("- [x] 01 a", "- [ ] 01 a, redone"))
            self.write("GUIDE.md", "changed\n")
            self.answer()(spec)
        self.do = apply
        record, st = self.run_phase("change", step=key)
        self.assertFalse(record["ok"])
        self.assertIn("finished steps", record["note"])
        self.assertEqual(self.read("PLAN.md"), plan)
        self.assertIn("- [x] 01 a\n", self.read("PROGRESS.md"))
        self.assertEqual(self.read("GUIDE.md"), GUIDE_TEXT)
        self.assertNotIn("My answer", self.read("CHANGE.md"))
        self.assertEqual(self.change(), "review")                                 # tried again, then waits
        self.assertEqual(st["attempts"], {f"execute:a:change:{key}": 1})
        self.assertEqual(lab.change_key(self.item_dir), key)
        lab.wish(self.item_dir, "Only new steps, please.", [], "2026-12-11")      # a new change: fresh tries
        self.assertNotEqual(lab.change_key(self.item_dir), key)

    def test_a_finished_steps_part_may_change(self):
        before = {1: "x 01 a (part: old)", 2: "  02 b"}
        self.assertTrue(lab.finished_steps_kept(before, {1: "x 01 a (part: new)", 2: "  02 c"}))
        self.assertFalse(lab.finished_steps_kept(before, {1: "x 01 a, redone (part: old)"}))
        self.assertFalse(lab.finished_steps_kept(before, {1: "  01 a (part: old)"}))

    def test_an_answer_must_say_what_happened(self):
        self.agreed_guide()
        lab.wish(self.item_dir, "The phone too.", [], "2026-12-11")
        plan = self.read("PLAN.md")

        def vague(spec):
            self.write("PLAN.md", "# Plan\n\nchanged\n")
            self.write("CHANGE.md", self.read("CHANGE.md") + "\n## My answer (2026-12-11)\nSure.\n")
        self.do = vague
        record, _ = self.run_phase("change")
        self.assertFalse(record["ok"])
        self.assertIn("Outcome line", record["note"])
        self.assertEqual(self.read("PLAN.md"), plan)
        self.assertNotIn("Sure.", self.read("CHANGE.md"))

    def test_a_question_changes_nothing(self):
        self.agreed_guide()
        lab.wish(self.item_dir, "Does it work offline?", [], "2026-12-11")
        self.do = self.answer("no change", "What I understood: you ask whether it works offline. It does.\n")
        record, _ = self.run_phase("change")
        self.assertTrue(record["ok"])
        self.assertEqual(self.change(), "")
        self.assertEqual(lab.change_history(self.item_dir)[0]["outcome"], "no change")
        self.assertFalse(lab.can_undo(self.item_dir))

    def attach(self, name, note="the main screen"):
        import attachments
        attachments.add_files(self.item_dir / "attachments", [(name, b"\x89PNG\r\n")], note, "2026-12-07")
        lab.attach_pending(self.item_dir, [name], "2026-12-07")

    def test_files_attached_to_planned_work_are_a_change(self):
        """The user's choice of 2026-12-07: adding files to planned work goes the way any change does."""
        self.agreed_guide()
        self.attach("screen.png")
        self.assertEqual(self.change(), "review")
        self.assertEqual(lab.pending_attachments(self.item_dir), ["screen.png"])
        self.do = self.answer("asks", "What I understood: a picture of the main screen.\n\n### Options\n- Use it\n")
        record, _ = self.run_phase("change")
        prompt = self.specs[0].prompt
        self.assertIn("- `attachments\\screen.png`: the main screen", prompt)
        self.assertTrue(record["ok"])
        self.assertEqual(self.change(), "asks")
        self.attach("more.png", "and this one")                    # attaching while Claude asks is a reply
        self.assertEqual(self.change(), "review")
        self.assertIn("## Your reply (2026-12-07)\n\nI attached `attachments\\more.png`", self.read("CHANGE.md"))
        self.assertEqual(lab.change_record(self.item_dir)["change"]["round"], 2)
        self.do = self.answer()
        record, _ = self.run_phase("change")
        self.assertTrue(record["ok"], record["note"])
        self.assertIn("name in each step's outline the attachments that step uses", self.specs[-1].prompt)
        self.assertEqual((self.change(), lab.pending_attachments(self.item_dir)), ("", []))

    def test_removing_a_waiting_file_ends_the_change(self):
        self.agreed_guide()
        self.attach("screen.png")
        lab.unattach_pending(self.item_dir, "screen.png")
        self.assertEqual(self.change(), "")
        self.assertFalse((self.item_dir / "CHANGE.md").exists())
        self.attach("screen.png")
        lab.wish(self.item_dir, "And bigger text.", [], "2026-12-07")
        lab.unattach_pending(self.item_dir, "screen.png")
        self.assertEqual(self.change(), "review")                  # your words still wait

    def test_drop_my_change(self):
        self.agreed_guide()
        self.attach("screen.png")
        lab.wish(self.item_dir, "Use this screen.", [], "2026-12-11")
        lab.drop_change(self.item_dir)
        self.assertEqual((self.change(), lab.pending_attachments(self.item_dir)), ("", []))
        self.assertFalse((self.item_dir / "attachments" / "screen.png").exists())
        self.assertEqual(lab.change_history(self.item_dir)[0]["outcome"], "dropped")

    MAP = ("# Map: A\n\n## Parts\n- lib: Library | your films\n- dl: Downloads | gets each file\n\n"
           "## Connections\n- lib -> dl: sends\n")
    SUBS = 'added the part "Subtitles" (subs) at the top: finds them'

    def mapped(self):
        """Work with a map Claude drew, where you add a part on the Map tab and save."""
        self.agreed_guide()
        self.write("MAP.md", self.MAP)
        self.write("PROGRESS.md", self.read("PROGRESS.md").replace("- [ ] 02 b", "- [ ] 02 b (part: lib)"))
        lab.keep_answered(self.item_dir)
        self.assertEqual(self.change(), "")
        lab.save_draft(self.item_dir, self.MAP.replace("- dl:", "- subs: Subtitles | finds them\n- dl:"))
        self.assertEqual(self.change(), "")                                 # a draft isn't a change yet
        self.assertEqual([c["text"] for c in lab.save_map(self.item_dir, "2026-12-11")], [self.SUBS])
        self.assertEqual(self.change(), "review")

    def test_your_map_changes_are_answered_and_undone(self):
        """SPEC.md 5.8, part 3: a map you changed is a change like a wish; Claude changes the plan to match."""
        self.mapped()
        (task,) = plan_tasks([], [prop("a.md", "APPROVED")], {}, {}, 0, DEFAULTS, 0, items=lab.load_items(self.lab_dir))
        self.assertEqual(task.data["phase"], "change")

        def subtitles(spec):
            self.write("PROGRESS.md", self.read("PROGRESS.md").replace("- [ ] 05 e", "- [ ] 05 e\n- [ ] 06 subtitles "
                                                                       "(part: subs)"))
            self.answer(body="What I understood: a part that finds subtitles.\n")(spec)
        self.do = subtitles
        record, _ = self.run_phase("change", step=task.data["step"])
        prompt = self.specs[0].prompt
        self.assertIn(f"- {self.SUBS}", prompt)
        self.assertIn("- <id>: <name> | <one line>", prompt)                # the map's format comes along
        self.assertTrue(record["ok"], record["note"])
        (rec,) = lab.change_history(self.item_dir)
        self.assertEqual(rec["map_changes"], [self.SUBS])
        self.assertIn("subs", rec["parts"])
        kept = (self.item_dir / ".map" / "changes" / f"{rec['name']}.md").read_text(encoding="utf-8")
        self.assertIn(f"## Your map changes (", kept)
        self.assertEqual(lab.answered_map(self.item_dir), self.read("MAP.md"))   # answered: nothing waits
        self.assertEqual(self.change(), "")
        lab.undo_change(self.item_dir)                                      # your map change goes back too
        self.assertEqual((self.read("MAP.md"), lab.answered_map(self.item_dir)), (self.MAP, self.MAP))
        self.assertNotIn("06 subtitles", self.read("PROGRESS.md"))
        self.assertEqual(self.change(), "")

    def test_a_failed_try_leaves_your_map_change_waiting(self):
        self.mapped()
        key = lab.change_key(self.item_dir)
        self.do = lambda spec: None                                         # no answer
        record, st = self.run_phase("change", step=key)
        self.assertFalse(record["ok"])
        self.assertFalse((self.item_dir / "CHANGE.md").exists())           # the note of your map changes goes too
        self.assertEqual((self.change(), lab.change_key(self.item_dir)), ("review", key))   # the same tries count
        self.assertEqual(st["attempts"], {f"execute:a:change:{key}": 1})

    def test_saving_the_map(self):
        self.agreed_guide()
        with self.assertRaisesRegex(lab.DraftError, "nothing to save"):
            lab.save_map(self.item_dir, "2026-12-11")
        self.write("MAP.md", self.MAP)
        lab.save_draft(self.item_dir, "# Map\n\n## Parts\nprose\n")
        with self.assertRaisesRegex(lab.DraftError, "can't be read"):
            lab.save_map(self.item_dir, "2026-12-11")
        self.assertEqual(self.read("MAP.md"), self.MAP)
        self.assertIsNotNone(lab.load_draft(self.item_dir))                 # your draft is kept
        lab.discard_draft(self.item_dir)
        lab.save_draft(self.item_dir, self.MAP.replace("your films", "all films"))
        self.write("MAP.md", self.MAP.replace("- dl:", "- more: More | x\n- dl:"))   # a run changed it meanwhile
        with self.assertRaisesRegex(lab.DraftError, "changed while you were editing"):
            lab.save_map(self.item_dir, "2026-12-11")
        lab.discard_draft(self.item_dir)
        self.assertIsNone(lab.answered_map(self.item_dir))                  # a map from before part 3
        lab.save_draft(self.item_dir, self.read("MAP.md").replace("your films", "all films"))
        self.assertEqual([c["text"] for c in lab.save_map(self.item_dir, "2026-12-11")],
                         ['changed what "Library" (lib) does: "your films" -> "all films"'])
        rec = lab.change_record(self.item_dir)                              # saving while Claude asks: your reply
        rec["change"] = {"state": "asks", "round": 1}
        lab.save_change_record(self.item_dir, rec)
        self.assertEqual(self.change(), "asks")
        lab.save_draft(self.item_dir, self.read("MAP.md").replace("all films", "every film"))
        lab.save_map(self.item_dir, "2026-12-11")
        self.assertEqual((self.change(), lab.change_record(self.item_dir)["change"]["round"]), ("review", 2))
        self.assertIn("I changed the map again", self.read("CHANGE.md"))

    def test_a_brief_may_only_say_where_the_code_is(self):
        self.agreed_guide()
        self.write("MAP.md", self.MAP)
        lab.keep_answered(self.item_dir)

        def brief(rename=False):
            def do(spec):
                Path(spec.writable[0]).write_text("# Brief\n\nDo it.\n", encoding="utf-8")
                new = self.read("MAP.md").replace("| your films\n", "| your films\n  code: lib/\n")
                self.write("MAP.md", new.replace("Library", "Films") if rename else new)
            return do
        self.do = brief()
        record, _ = self.run_phase("brief", step=2)
        spec = self.specs[0]
        self.assertIn(str(self.item_dir / "MAP.md"), spec.writable)
        self.assertNotIn(str(self.item_dir / "MAP.md"), spec.protected)
        self.assertIn("add them to the `code:` line of the part each step builds", spec.prompt)
        self.assertTrue(record["ok"], record["note"])
        self.assertIn("  code: lib/", self.read("MAP.md"))
        self.assertEqual(self.change(), "")                                 # the run's own map is answered
        self.write("MAP.md", self.MAP)
        lab.keep_answered(self.item_dir)
        self.do = brief(rename=True)
        record, _ = self.run_phase("brief", step=2)
        self.assertIn("so the map was put back", record["note"])
        self.assertEqual(self.read("MAP.md"), self.MAP)
        self.assertEqual(self.change(), "")

    def test_the_guide_book_is_written_around_the_map(self):
        """SPEC.md 5.8, part 4: the guide run reads the map and writes a section per part that steps
        build, in the map's order, after "Before you approve" and the general page."""
        self.write("MAP.md", self.MAP)
        self.write("PROGRESS.md", self.read("PROGRESS.md").replace("- [ ] 02 b", "- [ ] 02 b (part: dl)")
                   .replace("- [ ] 03 c", "- [ ] 03 c (part: dl)").replace("- [ ] 05 e", "- [ ] 05 e (part: lib)"))
        self.do = lambda spec: self.write("GUIDE.md", GUIDE_TEXT + "\n## Part: lib\nYour films. Step 05.\n")
        record, _ = self.run_phase("guide")
        prompt = self.specs[0].prompt
        self.assertIn("`MAP.md` (the product's parts", prompt)
        self.assertIn("## Before you approve", prompt)
        self.assertIn("## Part: <id>", prompt)
        self.assertNotIn("## Every feature", prompt)
        self.assertIn("- `lib` (Library): step 05\n- `dl` (Downloads): steps 02–03\n", prompt)   # the map's order
        self.assertTrue(record["ok"])
        self.assertIn("it has no section for Downloads", record["note"])
        self.assertEqual(lab.guide_record(self.item_dir)["map"], lab.map_hash(self.item_dir))
        (self.item_dir / "MAP.md").unlink()                                 # no map: feature by feature
        self.run_phase("guide")
        self.assertIn("## Every feature", self.specs[1].prompt)
        self.assertNotIn("## Part: <id>", self.specs[1].prompt)

    def test_the_map_run_arranges_an_old_guide_book(self):
        """Part 4: an item planned before maps gets its guide book arranged around the map its map run
        draws. It stays approved; a bad arrangement is put back, and the map stands."""
        old = GUIDE_TEXT + "\n## Every feature\n- Your films (step 02).\n"
        progress = self.read("PROGRESS.md")

        def draw(guide=None):
            def do(spec):
                self.write("MAP.md", self.MAP)
                self.write("PROGRESS.md", progress.replace("- [ ] 02 b", "- [ ] 02 b (part: lib)"))
                if guide is not None:
                    self.write("GUIDE.md", guide)
            return do

        def run(guide):
            self.write("GUIDE.md", old)
            self.write("PROGRESS.md", progress)
            (self.item_dir / "MAP.md").unlink(missing_ok=True)
            lab.guide_agreed(self.item_dir, approved=True)
            self.do = draw(guide)
            return self.run_phase("map")[0]

        arranged = ("# Guide: A\n\n## Before you approve\n- The colour is open.\n\n## In short\nA thing.\n\n"
                    "## Open questions for you\n- Which colour?\n\n## Part: lib\nYour films (step 02).\n")
        record = run(arranged)
        spec = self.specs[-1]
        self.assertIn(str(self.item_dir / "GUIDE.md"), spec.writable)
        self.assertNotIn(str(self.item_dir / "GUIDE.md"), spec.protected)
        self.assertIn("written before maps, feature by feature", spec.prompt)
        self.assertTrue(record["ok"], record["note"])
        self.assertEqual(self.read("GUIDE.md"), arranged)
        self.assertEqual(self.state(), "ok")                                # still approved
        self.assertEqual(lab.guide_record(self.item_dir)["agreed"], lab.guide_hash(arranged))
        self.assertIsNone(lab.guide_unarranged(self.item_dir))
        record = run("# Guide: A\n\n## Part: lib\nx\n")                     # lost most of it
        self.assertTrue(record["ok"])
        self.assertIn("the guide book was put back as it was: it lost much of its text", record["note"])
        self.assertEqual(self.read("GUIDE.md"), old)
        record = run(old.replace("## Every feature", "## All of it"))       # no part sections
        self.assertIn("no section of it names a part on the map", record["note"])
        self.assertEqual(self.read("GUIDE.md"), old)
        record = run(None)
        self.assertIn("the guide book wasn't arranged around the map", record["note"])
        self.write("GUIDE.md", old)                                         # a map run that fails puts it back too
        self.write("PROGRESS.md", progress)
        (self.item_dir / "MAP.md").unlink()
        self.do = lambda spec: self.write("GUIDE.md", arranged)
        record, _ = self.run_phase("map")
        self.assertFalse(record["ok"])
        self.assertEqual(self.read("GUIDE.md"), old)
        self.write("GUIDE.md", arranged)                                    # arranged already: GUIDE.md is off limits
        self.do = draw()
        self.run_phase("map")
        self.assertIn(str(self.item_dir / "GUIDE.md"), self.specs[-1].protected)
        self.assertNotIn("written before maps", self.specs[-1].prompt)

    def test_attachments_go_with_the_proposal_to_the_work(self):
        import attachments
        ideas = self.tmp / "ideas"
        (ideas / "proposals").mkdir(parents=True)
        proposal = ideas / "proposals" / "b.md"
        proposal.write_text("# B\nStatus: APPROVED\n\n## Where it lives\nnew app\n", encoding="utf-8")
        attachments.add_files(ideas / "attachments" / "b", [("code.py", b"x = 1\n")], "my start")
        lab.setup_item("b", proposal, {}, lab=self.lab_dir)
        self.assertEqual((self.lab_dir / "b" / "attachments" / "code.py").read_bytes(), b"x = 1\n")
        self.assertIn("my start", (self.lab_dir / "b" / "attachments" / "NOTES.md").read_text(encoding="utf-8"))
        self.assertTrue((ideas / "attachments" / "b" / "code.py").exists())

    def test_a_finished_app_goes_to_its_own_folder(self):
        """The user's request of 2026-12-07: copy it home with a CLAUDE.md for the next chat."""
        (self.item_dir / "app" / "main.py").write_text("print('hi')\n", encoding="utf-8")
        lab.commit(self.item_dir / "app", "step 01")
        (self.tmp / "home" / "plant-pal").mkdir(parents=True)                # taken: the next name is used

        def report(spec):
            self.write("REPORT.md", "# Final report: A\nFolder name: `plant-pal`\n\n## 1. Summary\n")
            self.write("PROGRESS.md", (self.item_dir / "PROGRESS.md").read_text(encoding="utf-8")
                       .replace("State: ACTIVE", "State: DONE"))
        self.do = report
        record, _ = self.run_phase("report")
        self.assertIn("`Folder name: <name>`", self.specs[0].prompt)
        dest = self.tmp / "home" / "plant-pal-2"
        self.assertTrue(record["ok"])
        self.assertEqual(record["note"], f"the app was copied to {dest}")
        self.assertEqual((dest / "main.py").read_text(encoding="utf-8"), "print('hi')\n")
        log = lab.git(dest, "log", "--oneline").stdout.decode()
        self.assertIn("step 01", log)                                         # with its history
        handoff = (dest / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertTrue(handoff.startswith("# A\n"))
        self.assertIn(f"`{self.item_dir}\\REPORT.md`", handoff)
        self.assertIn("never into the chat", handoff)
        self.assertIn(f"`[projects.plant-pal-2]`, `path = '{dest}'`", handoff)
        self.assertEqual(lab.load_item(self.item_dir)["home"], str(dest))

    def test_folder_names_and_an_app_with_its_own_claude_md(self):
        self.assertEqual(lab.home_name(self.item_dir, "movie-and-series-companion-app-linked-to-my-stremi"),
                         "movie-and-series-companion-app")
        self.write("REPORT.md", "# R\nFolder name: Watch-Companion\n")
        self.assertEqual(lab.home_name(self.item_dir, "x"), "watch-companion")
        self.write("REPORT.md", "# R\nFolder name: ../evil\n")
        self.assertEqual(lab.home_name(self.item_dir, "plain-name"), "plain-name")
        (self.item_dir / "app" / "CLAUDE.md").write_text("# My rules\nUse tabs.\n", encoding="utf-8")
        dest = lab.take_home(self.item_dir, {"slug": "a"}, self.tmp / "home")
        text = (dest / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# My rules\nUse tabs.\n\n# Handoff from the idea thinkerer\n"))
        self.assertNotIn("How it should look", text)
        # the approved look goes with the app, and its chat is asked to check the real thing against it
        self.write("DESIGN.md", "# Design: A\n")
        (self.item_dir / "design").mkdir()
        (self.item_dir / "design" / "mock-desktop.png").write_bytes(b"png")
        dest = lab.take_home(self.item_dir, {"slug": "a"}, self.tmp / "home")
        self.assertEqual((dest / "DESIGN.md").read_text(encoding="utf-8"), "# Design: A\n")
        self.assertTrue((dest / "design" / "mock-desktop.png").exists())
        text = (dest / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("## How it should look", text)
        self.assertIn("--screenshot=", text)
        # its map and guide book go too (the user's request of 2026-12-14)
        self.write("MAP.md", "# Map: A\n")
        self.write("GUIDE.md", "# Guide: A\n")
        dest = lab.take_home(self.item_dir, {"slug": "a"}, self.tmp / "home")
        self.assertEqual((dest / "docs" / "idea-thinkerer" / "MAP.md").read_text(encoding="utf-8"), "# Map: A\n")
        self.assertTrue((dest / "docs" / "idea-thinkerer" / "GUIDE.md").exists())
        text = (dest / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("`docs\\idea-thinkerer\\MAP.md` (copied here): the app's map", text)

    def test_a_finished_build_keeps_its_records_only(self):
        """NEXT-PLAN 3.4: once a finished build is in your folder, its installed packages go."""
        for f in (".venv/lib/x.py", "src/__pycache__/a.pyc", "web/node_modules/m/i.js", "src/main.py"):
            (self.item_dir / "app" / f).parent.mkdir(parents=True, exist_ok=True)
            (self.item_dir / "app" / f).write_text("x", encoding="utf-8")
        self.write("PROGRESS.md", "# P\nState: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n")
        self.assertEqual(lab.tidy(self.item_dir), 0)                           # still being built
        self.assertTrue((self.item_dir / "app" / ".venv").exists())
        self.write("PROGRESS.md", "# P\nState: DONE\n- [x] 01 a\n- [x] 02 b\n")
        lab.take_home(self.item_dir, {"slug": "a"}, self.tmp / "home")
        for gone in (".venv", "src/__pycache__", "web/node_modules"):
            self.assertFalse((self.item_dir / "app" / gone).exists(), gone)
        self.assertTrue((self.item_dir / "app" / "src" / "main.py").exists())
        self.assertTrue((self.item_dir / "app" / ".git").is_dir())
        self.assertTrue((self.item_dir / "PROGRESS.md").exists())

    def test_the_handoff_says_what_the_steps_tested(self):
        """Steps with commands tested their work in Ubuntu; the handoff no longer says nothing ever ran."""
        self.write("PROGRESS.md", "# P\nStatus: DONE\n## Steps\n- [x] 01 a\n- [x] 02 b\n- [x] 03 c\n")
        none = lab.run_status(self.item_dir, {"slug": "a"})
        self.assertIn("## Status: never run", none)
        self.assertIn("had no commands", none)
        some = lab.run_status(self.item_dir, {"slug": "a", "tested_steps": [1, 3]})
        self.assertIn("## Status: tested on Linux, never run on Windows", some)
        self.assertIn("2 of its 3 build steps ran in a sandbox in Ubuntu", some)
        self.assertIn("Step 02 ran no commands", some)
        every = lab.run_status(self.item_dir, {"slug": "a", "tested_steps": [3, 2, 1, 1]})
        self.assertIn("All 3 of its build steps", every)
        self.assertNotIn("ran no commands", every)
        dest = lab.take_home(self.item_dir, {"slug": "a", "tested_steps": [1, 2, 3]}, self.tmp / "home")
        text = (dest / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("never run on Windows", text)
        self.assertNotIn("Idle runs have no shell", text)

    def test_the_home_copy_leaves_installed_packages_behind(self):
        """Build steps with commands install Linux packages into the app; Windows has no use for them."""
        for rel in (".venv/bin/python", "node_modules/x/index.js", "pkg/__pycache__/m.pyc", "pkg/m.py"):
            (self.item_dir / "app" / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.item_dir / "app" / rel).write_text("x", encoding="utf-8")
        dest = lab.take_home(self.item_dir, {"slug": "a"}, self.tmp / "home")
        self.assertTrue((dest / "pkg" / "m.py").exists())
        for rel in (".venv", "node_modules", "pkg/__pycache__"):
            self.assertFalse((dest / rel).exists(), rel)

    def test_other_runs_cannot_touch_the_guide(self):
        protected = self.ir.lab_protected(self.item_dir, self.item_dir / "app")
        for name in ("GUIDE.md", "CHANGE.md", "MAP.md", ".guide\\*", ".map\\*", "attachments\\*", "DESIGN.md",
                     "design\\*"):
            self.assertIn(str(self.item_dir / name), protected)
        protected = self.ir.lab_protected(self.item_dir, self.item_dir / "app", allow=("GUIDE.md", "CHANGE.md"),
                                          map_ok=True)                             # the change run
        for name in ("GUIDE.md", "CHANGE.md", "MAP.md"):
            self.assertNotIn(str(self.item_dir / name), protected)
        self.assertIn(str(self.item_dir / ".map" / "*"), protected)
        protected = self.ir.lab_protected(self.item_dir, self.item_dir / "app", design=True)   # guide runs
        self.assertNotIn(str(self.item_dir / "DESIGN.md"), protected)
        self.assertTrue(gate.matches(str(self.item_dir / "design" / "mock-phone.png"), protected))
        self.assertTrue(gate.matches(str(self.item_dir / "design" / "mock-map-desktop.png"), protected))
        for title, key in (("A: write the guide book", "guide"), ("A: answer your change", "change"),
                           ("A: answer your guide change", "change"),
                           ("A: change the plan to match the guide", "change")):
            self.assertEqual(self.ir.cost_key({"kind": "execute", "title": title}), key)


if __name__ == "__main__":
    unittest.main()


class CrossCheckTests(unittest.TestCase):
    """The user's decision of 2026-12-16: every plan and brief is checked by the other model before
    anything is built from it (Claude's by Gemini, Gemini's by Claude), which fixes it in place."""
    setUp, tearDown, fake_run, run_phase = (GuideBookTests.setUp, GuideBookTests.tearDown, GuideBookTests.fake_run,
                                            GuideBookTests.run_phase)

    def item(self):
        return lab.load_item(self.item_dir)

    def test_what_is_due_and_when(self):
        progress = parse_progress("State: ACTIVE\n- [ ] 01 a\n- [ ] 02 b\n")
        item = {"written_by": {"plan": "gemini", "brief-01": "gemini", "brief-02": "claude"},
                "checks": {"brief-02": {"at": 1}}}
        self.assertEqual(lab.checks_due(item, progress), ("plan", "brief-01"))
        started = parse_progress("State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n")
        self.assertEqual(lab.checks_due(item, started), ())          # built from them already: too late
        self.assertEqual(lab.checks_due({**item, "council": {"state": "done"}}, progress), ("brief-01",))
        self.assertEqual(lab.checks_due({}, progress), ())             # written before 2026-12-16: no record

    def test_the_queue_checks_before_building(self):
        steps = parse_progress("State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n- [ ] 03 c\n")
        task = lambda **kw: plan_execute(                              # noqa: E731
            [prop("a.md", "APPROVED")], {"a": Item("a", steps, briefs={2: "02-03-brief.md", 3: "02-03-brief.md"},
                                                   **kw)}, {}, {}, DEFAULTS)
        t = task(guide="missing", checks_due=("plan",))
        self.assertEqual((t.data["phase"], t.cost), ("plan_check", DEFAULTS["costs"]["check"]))
        t = task(guide="ok", checks_due=("brief-02",))
        self.assertEqual((t.data["phase"], t.data["step"], t.data["brief"]), ("brief_check", 2, "02-03-brief.md"))
        self.assertEqual(task(guide="ok").data["phase"], "step")
        given_up = plan_execute([prop("a.md", "APPROVED")],
                                {"a": Item("a", steps, briefs={2: "02-03-brief.md"}, guide="ok",
                                           checks_due=("brief-02",))},
                                {}, {"execute:a:brief_check:2": DEFAULTS["runs"]["max_attempts"]}, DEFAULTS)
        self.assertEqual(given_up.data["phase"], "step")              # a check never blocks the build

    def test_the_other_side_checks(self):
        from decide import Task
        item = self.item()
        lab.record_written(self.item_dir, item, "brief-02", "gemini")
        mk = lambda: Task("execute", "A: check", 3, {"slug": "a", "phase": "brief_check", "step": 2})   # noqa: E731
        t = mk()
        self.ir.assign_players([t], DEFAULTS, {}, None, {}, 0, lab_dir=self.lab_dir)
        self.assertEqual(t.data["player"], "claude")
        self.assertEqual(t.data["player_why"], "Claude checks what Gemini wrote")
        lab.record_written(self.item_dir, self.item(), "brief-02", "claude")
        t = mk()
        self.ir.assign_players([t], DEFAULTS, {}, None, {}, 0, lab_dir=self.lab_dir)
        self.assertEqual((t.data["player"], t.data["player_why"]), ("gemini", "Gemini checks what Claude wrote"))
        (self.item_dir / "rules.json").write_text('{"rules": {"privacy": "strict"}}', encoding="utf-8")
        t = mk()
        self.ir.assign_players([t], DEFAULTS, {}, None, {}, 0, lab_dir=self.lab_dir)
        self.assertEqual(t.data["player"], "skip")      # Gemini never reads a strict idea, Claude never checks Claude
        other = Task("execute", "A: step", 5, {"slug": "a", "phase": "step", "step": 2})
        dry, notes = self.ir.skip_checks([t, other], lab_dir=self.lab_dir, dry_run=True)
        self.assertEqual((dry, len(notes)), ([other], 1))
        self.assertNotIn("brief-02", self.item().get("checks") or {})  # a dry run records nothing
        self.ir.skip_checks([t], lab_dir=self.lab_dir)
        self.assertEqual(self.item()["checks"]["brief-02"]["by"], "skipped")
        self.assertEqual(lab.checks_due(self.item(), None), ())       # the build goes on from the brief as written

    def test_a_spent_gemini_week_skips_the_check(self):
        from decide import Task
        t = Task("execute", "A: check", 3, {"slug": "a", "phase": "brief_check", "step": 2, "player": "gemini"})
        spent = lambda *a, **k: {"groups": {}}                         # noqa: E731
        orig = self.ir.quota_gate
        self.ir.quota_gate = lambda *a, **k: "Gemini's weekly usage is over your limit"
        try:
            keep, held = self.ir.hold_player_tasks([t], DEFAULTS, {}, 0, read=spent)
        finally:
            self.ir.quota_gate = orig
        self.assertEqual((keep, held, t.data["player"]), ([t], [], "skip"))

    def test_a_brief_check_fixes_the_brief_and_is_recorded(self):
        import gate
        brief = self.item_dir / "steps" / "02-03-brief.md"
        lab.record_written(self.item_dir, self.item(), "brief-02", "gemini")

        def check(spec):
            brief.write_text(brief.read_text(encoding="utf-8") + "\n## Checked by Claude (2026-12-16)\n- x\n",
                             encoding="utf-8")

        self.do = check
        from types import SimpleNamespace
        from decide import Task
        import copy
        task = Task("execute", "A: check the brief for steps from 02", 3,
                    {"slug": "a", "proposal": "a.md", "phase": "brief_check", "step": 2, "brief": "02-03-brief.md",
                     "player": "claude", "step_text": "", "interrupted": "", "keep_going": False})
        opts = SimpleNamespace(model=None, effort=None, force=True, test_wrap_up_after=None, test_kill_after=None,
                               projects=str(self.tmp / "projects.toml"))
        st = {"attempts": {}, "meta": {}}
        record = self.ir.run_execute(task, copy.deepcopy(DEFAULTS), st, None, opts)
        self.assertTrue(record["ok"], record["note"])
        spec = self.specs[-1]
        self.assertEqual((spec.model, spec.effort), ("opus", "high"))
        self.assertEqual(spec.writable, [str(brief)])
        self.assertFalse(gate.matches(str(self.item_dir / "app" / "x.py"), spec.writable))
        self.assertIn("Gemini wrote `steps\\02-03-brief.md`", spec.prompt)
        self.assertIn("## Checked by Claude", spec.prompt)
        self.assertNotIn("{{", spec.prompt)
        self.assertEqual(self.item()["checks"]["brief-02"]["by"], "claude")
        self.assertEqual(lab.checks_due(self.item(), parse_progress(
            (self.item_dir / "PROGRESS.md").read_text(encoding="utf-8"))), ())
        self.assertEqual(self.ir.cost_key(record), "check")
        # a check that adds no "Checked by" section didn't happen
        lab.record_written(self.item_dir, self.item(), "brief-02", "gemini")
        self.do = lambda spec: None
        record = self.ir.run_execute(task, copy.deepcopy(DEFAULTS), st, None, opts)
        self.assertFalse(record["ok"])
        self.assertNotIn("brief-02", self.item().get("checks") or {})

    def test_a_written_brief_records_its_writer(self):
        brief = self.item_dir / "steps" / "04-brief.md"
        (self.item_dir / "steps" / "04-05-brief.md").unlink()
        self.do = lambda spec: brief.write_text("# Brief 04\n", encoding="utf-8") and None
        record, _ = self.run_phase("brief", step=4)
        self.assertTrue(record["ok"], record["note"])
        self.assertEqual(self.item()["written_by"], {"brief-04": "claude"})
