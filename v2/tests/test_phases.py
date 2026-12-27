"""Phase descriptors, prompts, the protected list and the run's spec: engine\\phases.py (G3 brief, step 20). v1's prompt
tests (test_commands, test_phase4), `lab_protected`'s cases (test_buildenv, test_lab, test_calls) and the model and
effort cases of test_lab, on v2's own folders. No test starts a run.
"""
import support  # noqa: F401

import dataclasses
import re
import unittest
from pathlib import Path

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import phases
from thinkerer.engine.decide import Task

PROMPTS = support.CODE / "prompts"
PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


def context(root, code=None, cfg=None):
    return Context(data=root / "data", code=code or support.CODE, config=cfg or config.load(None, support.CODE),
                   settings={}, projects={})


def fake_code(root, templates=None, with_rules=True):
    code = root / "code"
    (code / "prompts").mkdir(parents=True)
    if with_rules:
        (code / "prompts" / "rules.md").write_text("  The rules.  \n", encoding="utf-8")
        (code / "prompts" / "proposal_template.md").write_text("The template.\n\n", encoding="utf-8")
        (code / "prompts" / "ui_guide.md").write_text("The UI guide.\n", encoding="utf-8")
    for name, text in (templates or {}).items():
        (code / "prompts" / name).write_text(text, encoding="utf-8")
    return code


def principles(ctx, text):
    ctx.ideas.mkdir(parents=True, exist_ok=True)
    (ctx.ideas / "app-principles.md").write_text(text, encoding="utf-8")


class Prompts(unittest.TestCase):
    def test_every_template_renders_when_given_every_value(self):
        """F007, F008: each file of v2\\prompts renders with a value for each of its placeholders and keeps none."""
        with support.temp_root() as root:
            ctx = context(root)
            for f in sorted(PROMPTS.glob("*.md")):
                used = set(PLACEHOLDER.findall(f.read_text(encoding="utf-8")))
                text = phases.render_prompt(ctx, f.name, **{k: "VALUE" for k in used})
                self.assertNotIn("{{", text, f.name)

    def test_missing_values_are_named_sorted(self):
        """F007: v1's test_missing_value_is_an_error, on propose.md (pictures is the caller's, not defaulted)."""
        with support.temp_root() as root:
            ctx = context(root)
            with self.assertRaisesRegex(ValueError, "no value for line, origin"):
                phases.render_prompt(ctx, "propose.md", date="d", path="p", decisions="", learn_clause="",
                                     project_note="", attachments="", pictures="", points="")
            with self.assertRaisesRegex(ValueError, "pictures"):
                phases.render_prompt(ctx, "propose.md", date="d", path="p", decisions="", learn_clause="",
                                     project_note="", attachments="", line="x", origin="y", points="")

    def test_full_values_render(self):
        """F007: v1's test_full_values_render and the cover-picture test, with the pictures given by the caller."""
        with support.temp_root() as root:
            text = phases.render_prompt(context(root), "propose.md", date="d", path="p", decisions="",
                                        learn_clause="", line="an idea", origin="your idea", project_note="",
                                        attachments="", points="", pictures="- robot: a robot\nPicture: <name>")
            self.assertNotIn("{{", text)
            self.assertIn("> an idea", text)
            self.assertIn("- robot: a robot", text)

    def test_the_defaults_are_read_only_when_used(self):
        """F007: rules, template and ui_guide default from their files; a given value wins; an unused default
        (and a missing file for it) is never read."""
        with support.temp_root() as root:
            code = fake_code(root, {"a.md": "{{rules}}|{{template}}|{{ui_guide}}", "b.md": "{{x}}"}, with_rules=False)
            ctx = context(root, code)
            with self.assertRaises(FileNotFoundError) as caught:
                phases.render_prompt(ctx, "a.md")
            self.assertIn("rules.md", str(caught.exception))
            self.assertEqual(phases.render_prompt(ctx, "b.md", x="1"), "1")           # no defaults needed
            self.assertEqual(phases.render_prompt(ctx, "a.md", rules="R", template="T", ui_guide="U"), "R|T|U")
        with support.temp_root() as root:
            ctx = context(root, fake_code(root, {"a.md": "{{rules}}|{{template}}|{{ui_guide}}"}))
            self.assertEqual(phases.render_prompt(ctx, "a.md"), "The rules.|The template.|The UI guide.")
            self.assertEqual(phases.render_prompt(ctx, "a.md", template="mine"), "The rules.|mine|The UI guide.")

    def test_a_missing_template_names_itself(self):
        """Silent question 1: a missing template is a FileNotFoundError naming it."""
        with support.temp_root() as root:
            ctx = context(root, fake_code(root))
            with self.assertRaises(FileNotFoundError) as caught:
                phases.render_prompt(ctx, "nope.md")
            self.assertIn("nope.md", str(caught.exception))

    def test_values_are_inserted_as_text(self):
        """Silent question 2: a value holding {{x}} stays as it is, whichever order the values come in; a value the
        template doesn't use is ignored; defaults holding {{x}} stay too."""
        with support.temp_root() as root:
            code = fake_code(root, {"x.md": "{{a}}{{b}}{{rules}}"})
            (code / "prompts" / "rules.md").write_text("{{b}}", encoding="utf-8")
            ctx = context(root, code)
            self.assertEqual(phases.render_prompt(ctx, "x.md", a="{{b}}", b="2"), "{{b}}2{{b}}")
            self.assertEqual(phases.render_prompt(ctx, "x.md", b="{{a}}", a="1", unused="u"), "1{{a}}{{b}}")

    def test_text_is_utf8_and_kept(self):
        """Silent question 8: prompts are UTF-8; a value's own characters and line ends are kept."""
        with support.temp_root() as root:
            ctx = context(root, fake_code(root, {"x.md": "naïve {{a}}\n"}))
            self.assertEqual(phases.render_prompt(ctx, "x.md", a="ü\r\nİ"), "naïve ü\r\nİ\n")

    def test_the_app_principles_come_after_the_rules(self):
        """F007: v1's app_principles: the first heading goes, the rest are one level down, the lead-in is v1's;
        no file, a blank file or only a heading adds nothing."""
        with support.temp_root() as root:
            ctx = context(root, fake_code(root, {"x.md": "{{rules}}"}))
            self.assertEqual(phases.render_prompt(ctx, "x.md"), "The rules.")            # no file
            principles(ctx, "# Principles\n")
            self.assertEqual(phases.app_principles(ctx), "")
            principles(ctx, "  \n")
            self.assertEqual(phases.app_principles(ctx), "")
            principles(ctx, "# Principles\n\n## Offline first\n\nWorks offline.\n\n## Fast\n\nBe quick.\n")
            text = phases.render_prompt(ctx, "x.md")
            self.assertTrue(text.startswith("The rules.\n\n## How the user's apps work (`app-principles.md`)\n\n"))
            self.assertIn("Follow these in whatever you propose, plan, build or check", text)
            self.assertTrue(text.endswith("### Offline first\n\nWorks offline.\n\n### Fast\n\nBe quick."))
            self.assertEqual(text.count("# Principles"), 0)
            (ctx.ideas / "app-principles.md").write_bytes(b"\xff\xfe broken")
            self.assertEqual(phases.app_principles(ctx), "")                             # not UTF-8: nothing

    def test_the_real_rules_default_has_the_commands_and_no_placeholder(self):
        """F004, F007: rules.md joins the prompt with its rules, the Ubuntu sandbox sentence and no placeholder."""
        with support.temp_root() as root:
            ctx = context(root)
            text = phases.render_prompt(ctx, "execute_step.md", **{
                k: "V" for k in PLACEHOLDER.findall((PROMPTS / "execute_step.md").read_text(encoding="utf-8"))
                if k != "rules"})
            for kept in ("You run unattended", "Write in English, even when", "the quota is wrapping up"):
                self.assertIn(kept, text)
            self.assertNotIn("{{", text)
            self.assertIn("sandbox in Ubuntu", text)
            self.assertNotIn("with no shell", text)

    def test_the_placeholder_list_is_what_the_files_use(self):
        """F008: every placeholder of the list is used by some template, and none is spelled two ways."""
        used: set[str] = set()
        for f in PROMPTS.glob("*.md"):
            used |= set(PLACEHOLDER.findall(f.read_text(encoding="utf-8")))
        self.assertEqual(used, set(phases.PLACEHOLDERS))
        self.assertIsInstance(phases.PLACEHOLDERS, frozenset)


WORK = Path("C:\\data\\projects\\demo\\work\\w1")


def v1_list(item, work, allow=(), design=False, map_ok=False, pictures=("*-desktop.png", "*-phone.png")):
    """v1's lab_protected, written out from its source with the folders' names, plus players.json."""
    return ([str(item / "PROPOSAL.md"), str(item / "item.json"), str(item / "rules.json"), str(item / "players.json"),
             str(item / "patches" / "*"), str(work / ".git" / "*"),
             str(item / "GEMINI-REVIEW.md"), str(item / ".council" / "*"),
             str(item / ".guide" / "*"), str(item / "attachments" / "*"),
             str(item / ".map" / "*"), str(item / "INVESTIGATE.md"),
             str(item / "INVESTIGATE-ANSWER.md"), str(item / ".investigate" / "*"),
             str(item / ".build-env" / "*"), str(item / ".tries" / "*"), str(item / "steps" / "acceptance" / "*")]
            + [str(item / f) for f in ("GUIDE.md", "CHANGE.md", "MANUAL.html", "FORM.md") if f not in allow]
            + [str(item / "manual.json"), str(item / "manual_ask.json"), str(item / "form.json")]
            + ([] if map_ok else [str(item / "MAP.md")])
            + ([str(item / "design" / g) for g in pictures] if design else
               [str(item / "DESIGN.md"), str(item / "design" / "*")]))


class Protected(unittest.TestCase):
    def test_it_is_v1s_list_plus_the_players_file(self):
        """S004, S010, S037: the same names in the same order as v1's lab_protected, and players.json."""
        code = WORK / "app"
        self.assertEqual(phases.protected(WORK, code), v1_list(WORK, code))
        self.assertEqual(phases.protected(WORK, code, allow=("GUIDE.md", "CHANGE.md"), map_ok=True),
                         v1_list(WORK, code, allow=("GUIDE.md", "CHANGE.md"), map_ok=True))
        self.assertEqual(phases.protected(WORK, code, design=True), v1_list(WORK, code, design=True))
        got = phases.protected(WORK, code)
        self.assertEqual(len(got), len(set(got)))
        self.assertIn(str(WORK / "players.json"), got)

    def test_the_build_files_are_protected(self):
        """S004: no run changes .build-env\\ (v1's test_runs_never_change_the_build_files)."""
        self.assertIn(str(WORK / ".build-env" / "*"), phases.protected(WORK, WORK / "app"))

    def test_both_investigate_files_and_the_old_ones(self):
        """S010: v1's test_no_run_writes_either_file, whatever a run is allowed."""
        got = phases.protected(WORK, WORK / "app", allow=("GUIDE.md", "CHANGE.md", "MANUAL.html", "FORM.md"),
                               design=True, map_ok=True)
        for name in ("INVESTIGATE.md", "INVESTIGATE-ANSWER.md"):
            self.assertIn(str(WORK / name), got)
        self.assertIn(str(WORK / ".investigate" / "*"), got)

    def test_the_guide_the_change_and_the_design(self):
        """S037: v1's test_other_runs_cannot_touch_the_guide, and the runs that may write each file."""
        code = WORK / "app"
        got = phases.protected(WORK, code)
        for name in ("GUIDE.md", "CHANGE.md", "MAP.md", ".guide\\*", ".map\\*", "attachments\\*", "DESIGN.md",
                     "design\\*"):
            self.assertIn(str(WORK / name), got, name)
        got = phases.protected(WORK, code, allow=("GUIDE.md", "CHANGE.md"), map_ok=True)
        for name in ("GUIDE.md", "CHANGE.md", "MAP.md"):
            self.assertNotIn(str(WORK / name), got, name)
        self.assertIn(str(WORK / ".map" / "*"), got)
        self.assertIn(str(WORK / "MANUAL.html"), got)       # the change run may not write the manual or the form
        self.assertIn(str(WORK / "FORM.md"), got)
        got = phases.protected(WORK, code, design=True)
        self.assertNotIn(str(WORK / "DESIGN.md"), got)
        self.assertNotIn(str(WORK / "design" / "*"), got)
        self.assertIn(str(WORK / "design" / "*-phone.png"), got)
        self.assertIn(str(WORK / "design" / "*-desktop.png"), got)

    def test_an_allowed_name_that_is_not_a_written_one_frees_nothing(self):
        """S037: `allow` frees only the files runs write; item.json, rules.json and players.json stay protected."""
        got = phases.protected(WORK, WORK / "app", allow=("item.json", "players.json", "rules.json", ".git"))
        for name in ("item.json", "players.json", "rules.json"):
            self.assertIn(str(WORK / name), got)
        self.assertIn(str(WORK / "app" / ".git" / "*"), got)

    def test_a_repo_keeps_its_own_git_folder(self):
        """S004: the code folder is the work's app\\ or repo\\; its .git is protected, not the work folder's."""
        got = phases.protected(WORK, WORK / "repo")
        self.assertIn(str(WORK / "repo" / ".git" / "*"), got)
        self.assertNotIn(str(WORK / ".git" / "*"), got)

    def test_paths_with_spaces_and_brackets_stay_whole(self):
        """Silent question 7: one entry per file, the path as given."""
        w = Path("C:\\My Data\\projects\\a [b]\\work\\w 1")
        got = phases.protected(w, w / "app")
        self.assertIn(str(w / "item.json"), got)
        self.assertTrue(all(p.startswith(str(w)) for p in got))


class Models(unittest.TestCase):
    cfg = config.load(None, support.CODE)

    def test_steps_run_on_sonnet_and_retry_on_opus(self):
        """R035: v1's execute_model cases, and a step retried again stays on the retry model."""
        for failures, model in ((0, "sonnet"), (1, "opus"), (2, "opus"), (7, "opus")):
            self.assertEqual(phases.model_for(self.cfg, "execute", failures), model)
        for role in ("plan", "brief"):
            self.assertEqual([phases.model_for(self.cfg, role, n) for n in (0, 1, 3)], ["opus"] * 3)

    def test_other_roles_keep_their_model(self):
        """R035: every other role keeps its model whatever the tries; a role the config lacks runs as a step."""
        cfg = {"models": {"execute": "sonnet", "execute_retry": "opus", "guide": "g", "check": "c"}}
        self.assertEqual(phases.model_for(cfg, "guide", 5), "g")
        self.assertEqual(phases.model_for(cfg, "check", 1), "c")
        self.assertEqual(phases.model_for(cfg, "no-such-role", 0), "sonnet")
        self.assertEqual(phases.model_for(cfg, "no-such-role", 1), "sonnet")
        self.assertEqual(phases.model_for({"models": {"execute": "sonnet"}}, "execute", 3), "sonnet")
        self.assertEqual(phases.model_for({"models": {"execute": "sonnet", "execute_retry": ""}}, "execute", 3),
                         "sonnet")

    def test_efforts(self):
        """R036: v1's settings (plan xhigh, brief high, steps high); a role with none, or a bad value, is None."""
        self.assertEqual([phases.effort_for(self.cfg, r) for r in ("plan", "brief", "execute")],
                         ["xhigh", "high", "high"])
        self.assertIsNone(phases.effort_for(self.cfg, "no-such-role"))
        self.assertIsNone(phases.effort_for({}, "plan"))
        self.assertIsNone(phases.effort_for({"effort": "high"}, "plan"))
        self.assertIsNone(phases.effort_for({"effort": {"plan": 5, "brief": "  "}}, "plan"))
        self.assertIsNone(phases.effort_for({"effort": {"plan": 5, "brief": "  "}}, "brief"))


def fake_phase(name="fake", **kw):
    def setup(ctx, task):
        w = WORK
        return phases.RunSetup(cwd=w, tools=["Read", "Edit"], work_dir=w, workdir=w / "app")
    base = dict(
        name=name, flow="test", job="step", role="execute", cost_key="step", setup=setup,
        prompt=lambda ctx, task: f"build step {task.step}",
        writable=lambda ctx, task: [str(WORK / "app" / "*")],
        wrap_up_writable=lambda ctx, task: [str(WORK / "PROGRESS.md")],
        settle=lambda ctx, task, result: phases.Settled(True),
        tries_key=lambda task: f"fake:{task.step}")
    base.update(kw)
    return phases.Phase(**base)


TASK = Task("execute", "Step 3", 5.0, app="demo", work="w1", phase="fake", step=3, player="gemini")


class Specs(unittest.TestCase):
    def ctx(self, root):
        return context(root)

    def test_run_records_have_v1s_fields_and_two_more(self):
        """The brief: RunSpec and RunResult are v1's fields in v1's order, plus lane and player, and E67's model_id and program."""
        spec = [f.name for f in dataclasses.fields(phases.RunSpec)]
        self.assertEqual(spec, ["kind", "prompt", "cwd", "tools", "model", "effort", "writable", "wrap_up_writable",
                                "wrap_up_message", "deny", "protected", "allow", "shell_allow", "add_dirs",
                                "plugin_dir", "meta", "persist", "resume", "ubuntu", "shell", "network", "env_file",
                                "lane", "emulator"])
        result = [f.name for f in dataclasses.fields(phases.RunResult)]
        self.assertEqual(result, ["run_id", "stop", "started", "ended", "exit_code", "usage_before", "usage_after",
                                  "reply", "denials", "log", "sandbox_enabled", "cost_usd", "stderr", "session_id",
                                  "ubuntu", "commands", "player", "model_id", "program"])
        s = phases.RunSpec("k", "p", Path("C:\\w"), [], "m", None, [], [], "w")
        self.assertEqual((s.lane, s.persist, s.resume, s.meta, s.deny), ("main", False, None, {}, []))
        t = phases.RunSpec("k", "p", Path("C:\\w"), [], "m", None, [], [], "w")
        t.deny.append("x")
        self.assertEqual(s.deny, [])                          # no list is shared between specs
        r = phases.RunResult("id", "finished", 1.0, 2.0)
        self.assertEqual((r.player, r.denials, r.commands, r.session_id), ("claude", [], [], ""))

    def test_settled_is_frozen_with_defaults(self):
        s = phases.Settled(True)
        self.assertEqual((s.note, s.stage, s.kept), ("", None, ()))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            s.ok = False  # type: ignore[misc]  # the test is that a frozen record refuses this

    def test_the_registry_keeps_order_and_refuses_repeats(self):
        """Silent question 4: a name registers once, in order; an unknown name is a KeyError; registries are apart."""
        reg = phases.Registry()
        for n in ("b", "a", "c"):
            reg.register(fake_phase(n))
        self.assertEqual(reg.names(), ["b", "a", "c"])
        with self.assertRaises(ValueError):
            reg.register(fake_phase("a"))
        self.assertEqual(reg.names(), ["b", "a", "c"])
        with self.assertRaises(KeyError):
            reg.get("zzz")
        self.assertEqual(phases.Registry().names(), [])
        self.assertIsInstance(phases.REGISTRY, phases.Registry)

    def test_a_spec_gets_everything_from_the_phase_and_its_setup(self):
        """The brief's build_spec: kind from the task; prompt, cwd, tools and rules from the phase and its setup;
        the protected list from the setup's work folder; meta with the task and phase."""
        def setup(ctx, task):
            return phases.RunSetup(
                cwd=WORK, tools=["Read", "Bash"], deny=["Read(//c/x/**)"], allow=["Bash(git status)"],
                shell_allow=["^ls$"], add_dirs=[Path("C:\\more")], shell=True, ubuntu=True,
                network={"allowedDomains": ["a.org"]}, env_file="/mnt/c/env.sh", plugin_dir=Path("C:\\plug"),
                work_dir=WORK, workdir=WORK / "repo", may_write=("GUIDE.md",), design=True, map_ok=True)
        with support.temp_root() as root:
            spec = phases.build_spec(self.ctx(root), fake_phase(setup=setup, cost_key="guide"), TASK, failures=0)
            self.assertEqual((spec.kind, spec.prompt, spec.cwd, spec.tools), ("execute", "build step 3", WORK,
                                                                                ["Read", "Bash"]))
            self.assertEqual((spec.deny, spec.allow, spec.shell_allow, spec.add_dirs),
                             (["Read(//c/x/**)"], ["Bash(git status)"], ["^ls$"], [Path("C:\\more")]))
            self.assertEqual((spec.shell, spec.ubuntu, spec.network, spec.env_file, spec.plugin_dir),
                             (True, True, {"allowedDomains": ["a.org"]}, "/mnt/c/env.sh", Path("C:\\plug")))
            self.assertEqual(spec.protected, phases.protected(WORK, WORK / "repo", allow=("GUIDE.md",), design=True,
                                                              map_ok=True))
            self.assertEqual((spec.model, spec.effort), ("sonnet", "high"))
            self.assertEqual(spec.meta, {"title": "Step 3", "app": "demo", "work": "w1", "phase": "fake", "step": 3,
                                         "cost_key": "guide", "player": "gemini"})
            self.assertEqual((spec.persist, spec.resume, spec.lane), (False, None, "main"))

    def test_the_tries_choose_the_model_and_given_ones_win(self):
        """R035, R036: a failed step moves to Opus; --model and --effort win; empty ones don't."""
        with support.temp_root() as root:
            ctx = self.ctx(root)
            phase = fake_phase()
            self.assertEqual(phases.build_spec(ctx, phase, TASK, failures=2).model, "opus")
            self.assertEqual(phases.build_spec(ctx, phase, TASK, failures=0, model="haiku", effort="max").model,
                             "haiku")
            spec = phases.build_spec(ctx, phase, TASK, failures=0, model="", effort="", lane="reply")
            self.assertEqual((spec.model, spec.effort, spec.lane), ("sonnet", "high", "reply"))
            plan = phases.build_spec(ctx, fake_phase(role="plan"), TASK, failures=3)
            self.assertEqual((plan.model, plan.effort), ("opus", "xhigh"))
            nothing = phases.build_spec(context(root, cfg={"models": {"execute": "s"}}), phase, TASK, failures=0)
            self.assertEqual((nothing.model, nothing.effort), ("s", None))

    def test_the_brief_a_run_writes_is_in_its_meta(self):
        """S034, S030 (G3 check M7): a task that names its brief (`task.data["brief"]`) puts it in `meta`, which the run's
        current file holds, so a brief run lost halfway can be settled; a name that isn't text, or is empty, is left out."""
        with support.temp_root() as root:
            named = dataclasses.replace(TASK, data={"brief": "04-06-brief.md"})
            self.assertEqual(phases.build_spec(self.ctx(root), fake_phase(), named, failures=0).meta["brief"],
                             "04-06-brief.md")
            for bad in ("", 4, None, ["x"]):
                odd = dataclasses.replace(TASK, data={"brief": bad})
                self.assertNotIn("brief", phases.build_spec(self.ctx(root), fake_phase(), odd, failures=0).meta, bad)

    def test_no_work_folder_protects_nothing(self):
        """S004: a phase with no work item (a proposal, an audit) has no protected list from here."""
        def setup(ctx, task):
            return phases.RunSetup(cwd=Path("C:\\somewhere"), tools=["Read"])
        with support.temp_root() as root:
            spec = phases.build_spec(self.ctx(root), fake_phase(setup=setup), Task("propose", "An idea", 4.0),
                                     failures=0)
            self.assertEqual(spec.protected, [])
            self.assertEqual((spec.meta["app"], spec.meta["work"], spec.meta["step"]), (None, None, 0))

    def test_a_work_folder_needs_its_code_folder(self):
        """S004: without workdir the code folder's .git can't be protected: the flow's mistake is an error."""
        def setup(ctx, task):
            return phases.RunSetup(cwd=WORK, tools=["Read"], work_dir=WORK)
        with support.temp_root() as root:
            with self.assertRaises(ValueError):
                phases.build_spec(self.ctx(root), fake_phase(setup=setup), TASK, failures=0)

    def test_the_spec_shares_no_list_with_the_setup(self):
        """Silent question 5: two specs from one setup don't change each other (the lanes run at once)."""
        tools = ["Read"]
        deny = ["a"]
        writable = ["w"]
        phase = fake_phase(setup=lambda ctx, task: phases.RunSetup(cwd=WORK, tools=tools, deny=deny),
                           writable=lambda ctx, task: writable)
        with support.temp_root() as root:
            one = phases.build_spec(self.ctx(root), phase, TASK, failures=0)
            two = phases.build_spec(self.ctx(root), phase, TASK, failures=0)
        one.tools.append("Edit")
        one.deny.append("b")
        one.writable.append("v")
        self.assertEqual((two.tools, two.deny, two.writable, tools, deny, writable),
                         (["Read"], ["a"], ["w"], ["Read"], ["a"], ["w"]))

    def test_the_wrap_up_message_is_v1s(self):
        """The wrap-up of a step tells where to write what is half-done (v1's words)."""
        self.assertEqual(phases.WRAP_UP_MESSAGE,
                         "Quota wrap-up: stop working now. Write exactly where you stopped and what is half-done "
                         "under '## Notes for the next run' in PROGRESS.md, then stop.")


if __name__ == "__main__":
    unittest.main()
