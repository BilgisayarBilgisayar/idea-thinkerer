"""Phase 4: crash bookkeeping (task_key), prompt placeholders, activity signals, calibration, logs."""
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import claude_run                                              # noqa: E402
import idle_runner                                             # noqa: E402
from config import DEFAULTS                                    # noqa: E402
from tasks import Item, Proposal, parse_progress, plan_tasks   # noqa: E402

PROGRESS = "State: ACTIVE\n- [x] 01 a\n- [ ] 02 b (about 5% of a window)\n"


class FakeProject:
    def __init__(self, name, has_audits, stale=()):
        self.name, self.git, self.has_audits, self.stale = name, True, has_audits, list(stale)


def prop(name, status, kind="", project=""):
    return Proposal(name, name, status, "your idea", "", None, kind, project)


class TaskKeyTests(unittest.TestCase):
    """A crashed task is recorded under task_key(); the planners must then skip it."""
    cfg = DEFAULTS

    def plan(self, attempts, inbox=(), proposals=(), items=None, projects=(), inbox_map=None):
        return plan_tasks(list(inbox), list(proposals), inbox_map or {}, attempts, None, self.cfg, 0,
                          items=items or {}, projects=list(projects))

    def assert_key_blocks(self, **scenario):
        tasks = self.plan({}, **scenario)
        self.assertTrue(tasks, scenario)
        first = tasks[0]
        blocked = {idle_runner.task_key(first): self.cfg["runs"]["max_attempts"]}
        again = self.plan(blocked, **scenario)
        self.assertFalse(any(t.kind == first.kind and t.title == first.title for t in again),
                         f"{first.kind} still planned after {idle_runner.task_key(first)} hit max attempts")

    def test_every_task_kind(self):
        self.assert_key_blocks(inbox=[("your idea", "An idea")])                              # propose
        self.assert_key_blocks(proposals=[prop("r.md", "REVISE")])                            # revise
        self.assert_key_blocks(inbox=[("your idea", "x")], inbox_map={"x": {}})               # suggest
        self.assert_key_blocks(proposals=[prop("a.md", "APPROVED")])                          # execute plan
        self.assert_key_blocks(proposals=[prop("a.md", "APPROVED")],
                               items={"a": Item("a", parse_progress(PROGRESS))})              # execute step
        self.assert_key_blocks(projects=[FakeProject("p", True, ["src"])])                    # audit
        self.assert_key_blocks(projects=[FakeProject("p", False)])                            # audit_propose
        self.assert_key_blocks(projects=[FakeProject("p", False)],
                               proposals=[prop("s.md", "APPROVED", "audit setup", "p")])      # audit_setup


class PromptTests(unittest.TestCase):
    def test_missing_value_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "no value for line, origin"):
            idle_runner.render_prompt("propose.md", date="d", path="p", decisions="", learn_clause="",
                                      project_note="")

    def test_projects_named_needs_backticks(self):
        projects = {"council": {"path": "C:/x"}, "piano-practice": {"path": "C:/p"}}
        self.assertEqual(idle_runner.projects_named("Improve `piano-practice` (my app)", projects),
                         ["piano-practice"])
        self.assertEqual(idle_runner.projects_named("Ask the city council about piano-practice", projects), [])
        note = idle_runner.project_note(["piano-practice"], projects)
        self.assertIn("`piano-practice` at `C:/p`", note)

    def test_full_values_render(self):
        text = idle_runner.render_prompt("propose.md", date="d", path="p", decisions="", learn_clause="",
                                         line="an idea", origin="your idea", project_note="")
        self.assertNotIn("{{", text)
        self.assertIn("> an idea", text)

    def test_templates_use_only_known_placeholders(self):
        known = {"date", "line", "origin", "path", "decisions", "learn_clause", "rules", "template", "slug",
                 "workdir", "workdir_note", "step", "step_text", "max_alt", "interrupted", "read_workdir",
                 "base_line", "take", "project", "file", "layout", "scopes", "proposal", "config_rule",
                 "project_note", "plan_format", "groups_format", "steps_label", "step_lines", "previous_report",
                 "draft_note", "brief_file", "context", "brief"}
        for f in idle_runner.PROMPTS.glob("*.md"):
            used = set(re.findall(r"\{\{(\w+)\}\}", f.read_text(encoding="utf-8")))
            self.assertLessEqual(used, known, f.name)


class ActivityTests(unittest.TestCase):
    def test_newest_transcript_reads_only_session_files(self):
        root = Path(tempfile.mkdtemp())
        (root / "proj").mkdir()
        a, b = root / "proj" / "a.jsonl", root / "proj" / "b.jsonl"
        a.write_text("x")
        b.write_text("x")
        os.utime(a, (1000, 1000))
        os.utime(b, (2000, 2000))
        (root / "proj" / "c.txt").write_text("x")      # newest file, but not a transcript: ignored
        (root / "proj" / "sub").mkdir()
        (root / "proj" / "sub" / "d.jsonl").write_text("x")   # too deep (a subagent's): ignored
        self.assertEqual(claude_run.newest_transcript(root), 2000)
        self.assertIsNone(claude_run.newest_transcript(Path(tempfile.mkdtemp())))


class CalibrationAndLogsTests(unittest.TestCase):
    def test_cost_keys(self):
        self.assertEqual(idle_runner.cost_key({"kind": "execute", "title": "X: plan the steps"}), "plan")
        self.assertEqual(idle_runner.cost_key({"kind": "execute", "title": "X: step 02"}), "step")
        self.assertEqual(idle_runner.cost_key({"kind": "execute", "title": "X: final report"}), "report")
        self.assertEqual(idle_runner.cost_key({"kind": "audit_propose"}), "propose")
        self.assertEqual(idle_runner.cost_key({"kind": "audit"}), "audit")
        for key in ("plan", "step", "report", "propose", "audit", "audit_setup", "revise", "suggest"):
            self.assertIn(key, DEFAULTS["costs"])

    def test_prune_logs_keeps_recent_days(self):
        logs = Path(tempfile.mkdtemp())
        old = time.strftime("%Y-%m-%d", time.localtime(time.time() - 40 * 86400))
        new = time.strftime("%Y-%m-%d")
        for d in (old, new, "notes"):
            (logs / d).mkdir()
        idle_runner.prune_logs(30, logs)
        self.assertEqual(sorted(p.name for p in logs.iterdir()), sorted([new, "notes"]))


if __name__ == "__main__":
    unittest.main()
