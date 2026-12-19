"""Acceptance tests of step 20 (G3 brief, recipe 1.1): phase descriptors and v2's prompts.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import re
import unittest
from pathlib import Path

if not (support.CODE / "steps" / "20-report.md").exists():
    raise unittest.SkipTest("step 20 isn't built yet (no v2\\steps\\20-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import phases  # noqa: E402
from thinkerer.engine.decide import Task  # noqa: E402

PROMPTS = support.CODE / "prompts"
# v1's known list (runner\tests\test_phase4.py: test_templates_use_only_known_placeholders)
KNOWN = {"date", "app", "manual_part", "about_me", "form", "refresh", "sources", "commit", "frame", "line", "origin",
         "path", "decisions", "learn_clause", "rules", "template", "slug", "workdir", "workdir_note", "step",
         "step_text", "max_alt", "interrupted", "read_workdir", "base_line", "take", "project", "file", "layout",
         "scopes", "proposal", "config_rule", "project_note", "plan_format", "groups_format", "steps_label",
         "step_lines", "previous_report", "draft_note", "brief_file", "context", "brief", "read_first", "changes",
         "built_note", "guide_draft", "attachments", "attached", "ui_guide", "looks_draft", "task", "report_checks",
         "internet", "tools", "rule_change", "current_rules", "tool_list", "strict_note", "notes", "section",
         "section_title", "taste", "audits", "audits_read", "audit_format", "missing", "stale", "what", "where",
         "map", "map_also", "map_except", "map_ticked", "map_keep", "map_start", "map_format", "read_code",
         "map_code", "built", "map_changes", "wrote", "step_cost", "brief_cost", "ask_above", "map_apply",
         "tag_rule", "with_map", "read_map", "question_part", "feature_sections", "part_list", "guide_arrange",
         "small", "requests", "base", "audits_note", "pictures", "depth_note", "try_note", "checker", "writer",
         "extra_checks", "read_list", "also"}


def context(root, code=None):
    return Context(data=root / "data", code=code or support.CODE, config=config.load(None, support.CODE),
                   settings={}, projects={})


def fake_code(root, template):
    code = root / "code"
    (code / "prompts").mkdir(parents=True)
    (code / "prompts" / "rules.md").write_text("The rules.\n", encoding="utf-8")
    (code / "prompts" / "proposal_template.md").write_text("The template.\n", encoding="utf-8")
    (code / "prompts" / "x.md").write_text(template, encoding="utf-8")
    return code


class Prompts(unittest.TestCase):
    def test_templates_use_only_known_placeholders(self):
        """F008: every template in v2\\prompts uses only v1's known placeholders."""
        self.assertLessEqual(KNOWN, set(phases.PLACEHOLDERS))
        files = list(PROMPTS.glob("*.md"))
        self.assertGreater(len(files), 20)
        for f in files:
            used = set(re.findall(r"\{\{(\w+)\}\}", f.read_text(encoding="utf-8")))
            self.assertLessEqual(used, set(phases.PLACEHOLDERS), f.name)

    def test_the_swapped_texts_are_in_the_files(self):
        """F004: the checkpoint sentence, {{report_checks}}, and steps' commands in a sandbox in Ubuntu."""
        self.assertIn("checkpoint", (PROMPTS / "plan_format.md").read_text(encoding="utf-8").lower())
        self.assertIn("{{report_checks}}", (PROMPTS / "execute_step.md").read_text(encoding="utf-8"))
        rules = (PROMPTS / "rules.md").read_text(encoding="utf-8")
        self.assertIn("sandbox", rules)
        self.assertIn("Ubuntu", rules)
        self.assertNotIn("with no shell", rules)

    def test_missing_value_is_an_error(self):
        """F007: a placeholder with no value raises ValueError naming the missing ones; all given, none is left."""
        with support.temp_root() as root:
            ctx = context(root, fake_code(root, "{{rules}}\n{{a}} and {{b}} and {{c}}\n"))
            with self.assertRaises(ValueError) as caught:
                phases.render_prompt(ctx, "x.md", a="1")
            self.assertIn("b, c", str(caught.exception))
            text = phases.render_prompt(ctx, "x.md", a="1", b="2", c="3")
            self.assertEqual(text, "The rules.\n1 and 2 and 3\n")

    def test_values_are_not_rendered_again(self):
        """Silent question 2: a value holding {{x}} is inserted as it is."""
        with support.temp_root() as root:
            ctx = context(root, fake_code(root, "{{a}} {{b}}"))
            self.assertEqual(phases.render_prompt(ctx, "x.md", a="{{b}}", b="2"), "{{b}} 2")

    def test_the_app_principles_join_the_rules(self):
        """The rules default to rules.md plus <data>\\ideas\\app-principles.md, as v1."""
        with support.temp_root() as root:
            ctx = context(root, fake_code(root, "{{rules}}"))
            ctx.ideas.mkdir(parents=True)
            (ctx.ideas / "app-principles.md").write_text("# Principles\n\n## Offline first\n\nWorks offline.\n",
                                                         encoding="utf-8")
            text = phases.render_prompt(ctx, "x.md")
            self.assertTrue(text.startswith("The rules."))
            self.assertIn("## How the user's apps work (`app-principles.md`)", text)
            self.assertIn("### Offline first", text)


class Protected(unittest.TestCase):
    def setUp(self):
        self.w = Path("C:\\data\\projects\\demo\\work\\w1")
        self.code = self.w / "app"

    def names(self, **kw):
        return phases.protected(self.w, self.code, **kw)

    def test_the_runner_and_user_files(self):
        """S004, S010, S037, call 6: no run changes these, players.json included."""
        got = self.names()
        for rel in ("players.json", "item.json", "rules.json", ".build-env\\*", "INVESTIGATE.md",
                    "INVESTIGATE-ANSWER.md", ".investigate\\*", "GUIDE.md", "CHANGE.md", "MAP.md", ".guide\\*",
                    ".map\\*", "attachments\\*", "DESIGN.md", "design\\*", "GEMINI-REVIEW.md", ".council\\*"):
            self.assertIn(str(self.w / rel), got, rel)
        self.assertIn(str(self.code / ".git" / "*"), got)

    def test_what_a_run_may_write(self):
        """S037: allow and map_ok free GUIDE.md, CHANGE.md and MAP.md but never .map\\; design frees DESIGN.md."""
        got = self.names(allow=("GUIDE.md", "CHANGE.md"), map_ok=True)
        for rel in ("GUIDE.md", "CHANGE.md", "MAP.md"):
            self.assertNotIn(str(self.w / rel), got, rel)
        self.assertIn(str(self.w / ".map" / "*"), got)
        got = self.names(design=True)
        self.assertNotIn(str(self.w / "DESIGN.md"), got)
        self.assertNotIn(str(self.w / "design" / "*"), got)
        self.assertTrue(any(p.startswith(str(self.w / "design") + "\\") and p.endswith(".png") for p in got))


class Models(unittest.TestCase):
    def test_steps_run_on_sonnet_and_retry_on_opus(self):
        """R035: a failed step is retried on Opus; plan and brief stay Opus."""
        cfg = config.load(None, support.CODE)
        self.assertEqual(phases.model_for(cfg, "execute", 0), "sonnet")
        self.assertEqual(phases.model_for(cfg, "execute", 1), "opus")
        self.assertEqual(phases.model_for(cfg, "plan", 0), "opus")
        self.assertEqual(phases.model_for(cfg, "brief", 1), "opus")

    def test_efforts(self):
        """R036: plan xhigh, brief high, steps high; a role with none is None."""
        cfg = config.load(None, support.CODE)
        self.assertEqual([phases.effort_for(cfg, r) for r in ("plan", "brief", "execute")], ["xhigh", "high", "high"])
        self.assertIsNone(phases.effort_for(cfg, "no-such-role"))


def fake_phase(name="fake", work_dir=None):
    return phases.Phase(
        name=name, flow="test", job="step", role="execute", cost_key="step",
        setup=lambda ctx, task: phases.RunSetup(cwd=work_dir, tools=["Read", "Edit"], work_dir=work_dir,
                                                workdir=work_dir / "app"),
        prompt=lambda ctx, task: f"build step {task.step}",
        writable=lambda ctx, task: [str(work_dir / "app" / "*")],
        wrap_up_writable=lambda ctx, task: [str(work_dir / "PROGRESS.md")],
        settle=lambda ctx, task, result: phases.Settled(True),
        tries_key=lambda task: f"fake:{task.step}")


class Specs(unittest.TestCase):
    def test_the_registry(self):
        """A name registers once; an unknown name is a KeyError."""
        reg = phases.Registry()
        reg.register(fake_phase("a", Path("C:\\w")))
        with self.assertRaises(ValueError):
            reg.register(fake_phase("a", Path("C:\\w")))
        with self.assertRaises(KeyError):
            reg.get("b")
        self.assertEqual(reg.names(), ["a"])
        self.assertEqual(reg.get("a").name, "a")

    def test_a_fake_phase_gives_v1s_protected_list(self):
        """PLAN 20: build_spec makes the run's spec in one place, with the work folder's protected list."""
        with support.temp_root() as root:
            w = root / "data" / "projects" / "demo" / "work" / "w1"
            task = Task("execute", "Step 3", 5.0, app="demo", work="w1", phase="fake", step=3)
            spec = phases.build_spec(context(root), fake_phase("fake", w), task, failures=1)
            self.assertEqual((spec.kind, spec.prompt, spec.model, spec.effort, spec.lane),
                             ("execute", "build step 3", "opus", "high", "main"))
            self.assertEqual(spec.writable, [str(w / "app" / "*")])
            self.assertEqual(spec.wrap_up_writable, [str(w / "PROGRESS.md")])
            self.assertEqual(spec.protected, phases.protected(w, w / "app"))
            self.assertEqual(spec.wrap_up_message, phases.WRAP_UP_MESSAGE)
            for key, value in (("title", "Step 3"), ("app", "demo"), ("work", "w1"), ("phase", "fake"),
                               ("step", 3), ("cost_key", "step")):
                self.assertEqual(spec.meta[key], value, key)
            spec = phases.build_spec(context(root), fake_phase("fake", w), task, failures=0, model="haiku",
                                     effort="low", lane="reply")
            self.assertEqual((spec.model, spec.effort, spec.lane), ("haiku", "low", "reply"))


if __name__ == "__main__":
    unittest.main()
