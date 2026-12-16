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


class TempDirs(unittest.TestCase):
    def tmp_dir(self) -> Path:
        """A temporary folder removed after the test."""
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        return Path(d.name)


class FakeProject:
    def __init__(self, name, has_audits, stale=()):
        self.name, self.git, self.has_audits, self.stale = name, True, has_audits, list(stale)


def prop(name, status, kind="", project=""):
    return Proposal(name, name, status, "your idea", "", None, kind, project)


class TaskKeyTests(TempDirs):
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


class PromptTests(TempDirs):
    def test_missing_value_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "no value for line, origin"):
            idle_runner.render_prompt("propose.md", date="d", path="p", decisions="", learn_clause="",
                                      project_note="", attachments="")

    def test_projects_named_needs_backticks(self):
        projects = {"council": {"path": "C:/x"}, "piano-practice": {"path": "C:/p"}}
        self.assertEqual(idle_runner.projects_named("Improve `piano-practice` (my app)", projects),
                         ["piano-practice"])
        self.assertEqual(idle_runner.projects_named("Ask the city council about piano-practice", projects), [])
        note = idle_runner.project_note(["piano-practice"], projects)
        self.assertIn("`piano-practice` at `C:/p`", note)

    def test_full_values_render(self):
        text = idle_runner.render_prompt("propose.md", date="d", path="p", decisions="", learn_clause="",
                                         line="an idea", origin="your idea", project_note="", attachments="")
        self.assertNotIn("{{", text)
        self.assertIn("> an idea", text)

    def test_new_ideas_and_projects_pick_a_picture(self):
        """The user's wish of 2026-12-11: every new idea and project gets a picture of its own, picked by
        the run that writes it up, from the drawings the pages have."""
        for name, values in (("propose.md", {"line": "an idea", "origin": "your idea"}), ("revise.md", {}),
                             ("audit_propose.md", {"file": "f", "layout": "l"}),
                             ("suggest.md", {})):
            text = idle_runner.render_prompt(name, date="d", path="p", decisions="", learn_clause="",
                                             project_note="", attachments="", project="p", **values)
            self.assertNotIn("{{", text, name)
            self.assertIn("Picture: <", text, name)
            self.assertIn("- robot: a robot", text, name)
            self.assertNotIn("- bulb:", text, name)

    def test_a_run_without_internet_is_not_a_failed_try(self):
        """The user's nights without internet (2026-12-06): such a run must not count against the step."""
        from claude_run import DISCONNECTED, UNREACHED, net_stop
        offline = {"is_error": True, "result": "API Error: Connection error."}
        self.assertTrue(net_stop("finished", False, 1, offline, "").startswith(UNREACHED))
        self.assertTrue(net_stop("finished", False, 1, {}, "spawn failed\n").endswith("spawn failed"))
        self.assertTrue(net_stop("finished", True, 1, offline, "").startswith(DISCONNECTED))
        self.assertEqual(net_stop("finished", True, 1, {"is_error": True, "result": "max turns"}, ""), "finished")
        self.assertEqual(net_stop("finished", True, 0, {"result": "done"}, ""), "finished")
        self.assertEqual(net_stop("wrap-up: quota", False, 1, offline, ""), "wrap-up: quota")

    def test_templates_use_only_known_placeholders(self):
        known = {"date", "app", "manual_part", "about_me", "form", "refresh", "sources", "commit", "frame", "line", "origin", "path", "decisions", "learn_clause", "rules", "template", "slug",
                 "workdir", "workdir_note", "step", "step_text", "max_alt", "interrupted", "read_workdir",
                 "base_line", "take", "project", "file", "layout", "scopes", "proposal", "config_rule",
                 "project_note", "plan_format", "groups_format", "steps_label", "step_lines", "previous_report",
                 "draft_note", "brief_file", "context", "brief", "read_first", "changes", "built_note",
                 "guide_draft", "attachments", "attached",
                 "ui_guide", "looks_draft", "task", "report_checks", "internet", "tools", "rule_change",
                 "current_rules", "tool_list", "strict_note",
                 # learning your taste from the looks you pick (taste.py)
                 "notes", "section", "section_title", "taste",
                 # audits during builds (SPEC.md 5.8, part 1)
                 "audits", "audits_read", "audit_format", "missing", "stale", "what", "where",
                 # the map (SPEC.md 5.8, part 2)
                 "map", "map_also", "map_except", "map_ticked", "map_keep", "map_start", "map_format",
                 "read_code",
                 # changing the map, and wishes (SPEC.md 5.8, part 3)
                 "map_code", "built", "map_changes", "wrote", "step_cost", "brief_cost", "ask_above", "map_apply",
                 "tag_rule",
                 # the guide book around the map (SPEC.md 5.8, part 4)
                 "with_map", "read_map", "question_part", "feature_sections", "part_list", "guide_arrange",
                 "small", "requests", "base", "audits_note",
                 # a picture for every new idea and project (2026-12-11)
                 "pictures",
                 # Gemini's final check before the report (NEXT-PLAN 6.3, 2026-12-15)
                 "depth_note", "try_note",
                 # the other side checks every plan and brief (2026-12-16)
                 "checker", "writer", "extra_checks", "read_list", "also"}
        for f in idle_runner.PROMPTS.glob("*.md"):
            used = set(re.findall(r"\{\{(\w+)\}\}", f.read_text(encoding="utf-8")))
            self.assertLessEqual(used, known, f.name)


class ActivityTests(TempDirs):
    def test_newest_transcript_reads_only_session_files(self):
        root = self.tmp_dir()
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
        self.assertIsNone(claude_run.newest_transcript(self.tmp_dir()))

    def test_base_conversations_are_not_your_activity(self):
        root = self.tmp_dir()
        lab_folder = claude_run.transcript_folder(claude_run.LAB / "movie-app")
        self.assertTrue(lab_folder.endswith("-lab-movie-app"), lab_folder)
        for folder, t in (("C--Users-me", 1000), (lab_folder, 5000)):
            (root / folder).mkdir()
            path = root / folder / "0f3a9c2e-1111.jsonl"
            path.write_text("x")
            os.utime(path, (t, t))
        self.assertEqual(claude_run.newest_transcript(root), 1000)   # the idle run's base is skipped
        self.assertEqual(claude_run.saved_transcripts("0f3a9c2e-1111", root),
                         [root / lab_folder / "0f3a9c2e-1111.jsonl"])  # only idle folders are searched
        self.assertEqual(claude_run.saved_transcripts("../x", root), [])
        claude_run.drop_transcript("0f3a9c2e-1111", root)
        self.assertFalse((root / lab_folder / "0f3a9c2e-1111.jsonl").exists())
        self.assertTrue((root / "C--Users-me" / "0f3a9c2e-1111.jsonl").exists())   # yours: never touched


class CommandTests(TempDirs):
    def spec(self, **kw):
        return claude_run.RunSpec(kind="execute", prompt="p", cwd=Path("."), tools=["Read"], model="sonnet",
                                  effort="high", writable=[], wrap_up_writable=[], wrap_up_message="", **kw)

    def test_a_base_keeps_its_transcript_and_a_copy_forks_it(self):
        plain = claude_run.command("claude", self.spec())
        self.assertIn("--no-session-persistence", plain)
        self.assertNotIn("--resume", plain)
        base = claude_run.command("claude", self.spec(persist=True))
        self.assertNotIn("--no-session-persistence", base)
        copy = claude_run.command("claude", self.spec(resume="abc-123"))
        self.assertIn("--no-session-persistence", copy)             # the copy itself is not saved
        i = copy.index("--resume")
        self.assertEqual(copy[i:i + 3], ["--resume", "abc-123", "--fork-session"])


class CalibrationAndLogsTests(TempDirs):
    def test_cost_keys(self):
        self.assertEqual(idle_runner.cost_key({"kind": "execute", "title": "X: plan the steps"}), "plan")
        self.assertEqual(idle_runner.cost_key({"kind": "execute", "title": "X: step 02"}), "step")
        self.assertEqual(idle_runner.cost_key({"kind": "execute", "title": "X: final report"}), "report")
        self.assertEqual(idle_runner.cost_key({"kind": "execute", "title": "X: shared start for steps 13-17"}),
                         "base")
        self.assertEqual(idle_runner.cost_key({"kind": "execute", "title": "X: brief for steps 13-17"}), "brief")
        self.assertEqual(idle_runner.cost_key({"kind": "audit_propose"}), "propose")
        self.assertEqual(idle_runner.cost_key({"kind": "audit"}), "audit")
        for key in ("plan", "step", "report", "propose", "audit", "audit_setup", "revise", "suggest"):
            self.assertIn(key, DEFAULTS["costs"])

    def test_prune_logs_keeps_recent_days(self):
        logs = self.tmp_dir()
        old = time.strftime("%Y-%m-%d", time.localtime(time.time() - 40 * 86400))
        new = time.strftime("%Y-%m-%d")
        for d in (old, new, "notes"):
            (logs / d).mkdir()
        idle_runner.prune_logs(30, logs)
        self.assertEqual(sorted(p.name for p in logs.iterdir()), sorted([new, "notes"]))


if __name__ == "__main__":
    unittest.main()
