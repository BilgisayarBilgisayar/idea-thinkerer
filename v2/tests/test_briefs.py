"""Step 44: briefs (`flows\\briefs.py`) and their part in the queue and the pass. v1's brief and group cases of
`test_lab.py` (BriefGroupTests, PlanExecuteTests) are ported."""
import support  # noqa: F401

import argparse
import shutil
import unittest
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import phases, queue, trigger
from thinkerer.engine.decide import Task
from thinkerer.engine.phases import RunResult
from thinkerer.flows import briefs, build, checks, work_runs
from thinkerer.store import files, ideas, runs
from thinkerer.store import work as work_store

NOW = support.NOW
CUT = "wrap-up: quota"
PLAN = """# Plan: Tuner

## Conventions
Plain Python.

## Step 01: a
- **Makes:** `a.py`
- **Needs:** none

## Step 02: b
- **Makes:** `b.py`
- **Needs:** `a.py` (01)

## Step 03: c
- **Makes:** `c.py`
- **Needs:** none

## Step 04: Look: the styles
- **Makes:** none
- **Needs:** `c.py` (03)

## Brief groups
- Steps 01–02 (effort: xhigh): one area
- Steps 03–04: a v1 plan mixed them
"""


def progress(done=0, state="ACTIVE", more=""):
    names = ("a: a.py", "b: b.py", "c: c.py", "Look: the styles")
    return f"# Progress\nState: {state}\n\n## Steps\n" + "".join(
        f"- [{'x' if n <= done else ' '}] {n:02d} {name} (about 5% of a window)\n"
        for n, name in enumerate(names, 1)) + "\n## Notes for the next run\n" + more


def section(n, questions=briefs.QUESTIONS, extra=""):
    return (f"\n## Step {n:02d}: x\n### Goal\nx\n### Files\nx\n### Interfaces\nx\n### Behaviour\nx{extra}\n### Tests\nx\n"
            "### Silent questions\n" + "".join(f"- {q.capitalize()}: n/a\n" for q in questions)
            + "### Not in this step\nx\n")


def brief(*numbers, extra=""):
    return "# Brief\nRecipe 1.6\n" + "".join(section(n, extra=extra) for n in numbers)


class Base(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.records = self.root / "projects" / "tuner"
        self.folder = self.records / "work" / "a-tuner"
        files.write_json(self.records / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here"})
        files.write_text(self.records / "proposals" / "a-tuner.md",
                         "# Tuner\nStatus: APPROVED\nPriority:\n\n## What it is\nx\n")
        files.write_text(self.folder / "PROPOSAL.md", "# Tuner\n\n## What it is\nx\n")
        files.write_json(self.folder / "item.json",
                         {"id": "a-tuner", "app": "tuner", "kind": "app", "created": NOW, "last_run": None})
        files.write_text(self.folder / "PLAN.md", PLAN)
        files.write_text(self.folder / "PROGRESS.md", progress())
        (self.root / "ideas").mkdir()
        (self.root / "state").mkdir()
        ideas.add_decisions(self.ctx, [{"proposal": "a-tuner.md", "title": "Tuner", "from": "PROPOSED",
                                        "to": "APPROVED", "at": NOW, "learned": False}])

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def item(self):
        return self.work().item

    def set_item(self, **changes):
        work_store.update_item(self.ctx, "tuner", "a-tuner", changes)

    def done(self, n, **more):
        files.write_text(self.folder / "PROGRESS.md", progress(n, **more))

    def path(self, name="01-02-brief.md"):
        return self.folder / "steps" / name

    def next(self):
        return briefs.brief_part(self.ctx, self.ctx.config, self.work())

    def start(self, player="claude"):
        task = self.next()
        task.player = player
        phase = phases.REGISTRY.get(task.phase)
        spec = phases.build_spec(self.ctx, phase, task, failures=0)
        return task, phase, spec

    def end(self, task, phase, stop="finished"):
        result = RunResult(run_id="r1", stop=stop, started=NOW, ended=NOW + 9, player=task.player)
        return phase.settle(self.ctx, task, result)

    def run_with(self, text, *, stop="finished", player="claude", name="01-02-brief.md", state=None):
        task, phase, spec = self.start(player)
        if text is not None:
            files.write_text(self.path(name), text)
        if state:
            files.write_text(self.folder / "PROGRESS.md", progress(state=state, more="")
                             + "\n## Question for you\nWhich one?\n")
        return self.end(task, phase, stop)


class Groups(Base):
    def test_the_group_of_a_step(self):
        """B047: the range that holds it, or the step alone."""
        self.assertEqual([(g.first, g.last, g.look) for g in briefs.groups(self.work())],
                         [(1, 2, False), (3, 3, False), (4, 4, True)])
        files.write_text(self.folder / "PLAN.md", "# Plan\n## Brief groups\n- Steps 02–03: x\n")
        self.assertEqual([(g.first, g.last) for g in briefs.groups(self.work())], [(1, 1), (2, 3), (4, 4)])
        files.unlink(self.folder / "PLAN.md")
        self.assertEqual(len(briefs.groups(self.work())), 4)

    def test_a_done_group_is_still_listed_without_steps(self):
        """B050: all of them, for the estimate and the group check, each with the steps that aren't done."""
        self.done(2)
        got = briefs.groups(self.work())
        self.assertEqual([(g.first, g.last, len(g.steps)) for g in got], [(1, 2, 0), (3, 3, 1), (4, 4, 1)])

    def test_the_group_built_before(self):
        self.done(1)
        first = briefs.next_group(self.work())
        self.assertIsNone(briefs.previous(self.work(), first))
        self.done(3)
        look = briefs.next_group(self.work())
        self.assertEqual((briefs.previous(self.work(), look).first, briefs.previous(self.work(), look).last), (3, 3))

    def test_no_plan_of_steps(self):
        files.unlink(self.folder / "PROGRESS.md")
        self.assertIsNone(briefs.next_group(self.work()))
        self.assertEqual(briefs.groups(self.work()), [])
        self.assertIsNone(self.next())


class Due(Base):
    def test_each_step_is_briefed_before_it_runs(self):
        """B038, B049, K020: one brief for the group, priced by its steps; on disk it ends the brief's turn."""
        costs = self.ctx.config["costs"]
        task = self.next()
        self.assertEqual((task.phase, task.step, task.data["brief"]), ("brief", 1, "01-02-brief.md"))
        self.assertEqual(task.cost, costs["brief"] + costs["brief_per_extra_step"])
        self.assertIn("steps 01 to 02", task.title)
        files.write_text(self.path(), brief(1, 2))
        self.assertIsNone(self.next())
        self.done(1)
        self.assertIsNone(self.next())
        self.done(2)
        self.assertEqual((self.next().step, self.next().data["brief"]), (3, "03-brief.md"))

    def test_the_groups_effort(self):
        """R037: the line of PLAN.md's "## Brief groups"; none named: the config's."""
        self.assertEqual(self.next().data["effort"], "xhigh")
        self.done(2)
        self.assertNotIn("effort", self.next().data)

    def test_a_brief_of_steps_waits_for_its_design(self):
        self.done(3)
        self.assertEqual(self.next().stage, "building")
        files.write_text(self.folder / "DESIGN.md", "# Design\n")
        self.assertEqual(self.next().step, 4)

    def test_a_blocked_work_waits_for_the_user(self):
        files.write_text(self.folder / "PROGRESS.md", progress(state="BLOCKED") + "\n## Question for you\nWhich one?\n")
        got = self.next()
        self.assertEqual((got.stage, got.values["question"]), ("blocked", "Which one?"))

    def test_two_tries(self):
        """B038: a brief that failed twice isn't tried again."""
        key = runs.tries_key("execute", work="a-tuner", phase="brief", step=1)
        runs.set_tries(self.ctx, key, self.ctx.config["runs"]["max_attempts"])
        self.set_item(problems={"brief-01": ["step 02 has no section"]})
        got = self.next()
        self.assertEqual(got.stage, "failed_twice")
        self.assertIn("steps 01 to 02", got.values["what"])
        self.assertIn("step 02 has no section", got.values["what"])

    def test_it_is_in_the_build_and_its_check_follows(self):
        self.assertEqual([p.__name__ for p in build.PARTS][-10:],
                         ["guide_part", "begun_part", "group_part", "owed_part", "brief_part", "trial_part",
                          "brief_check_part", "seal_part", "step_part", "report_part"])
        files.write_text(self.path(), brief(1, 2))
        work_runs.written(self.ctx, self.work(), "brief-01", "claude")
        self.assertIsNone(self.next())
        self.assertEqual(checks.brief_check_part(self.ctx, self.ctx.config, self.work()).phase, "brief_check")


class Silent(Base):
    def group(self):
        return briefs.next_group(self.work())

    def test_how_a_question_is_answered(self):
        """E56: a bold name, an answer below it, a number before it; an empty one isn't answered."""
        lines = "".join(f"{i}. **{q.upper()}:** fine\n" for i, q in enumerate(briefs.QUESTIONS, 1))
        text = "## Step 01: a\n### Silent questions\n" + lines + "## Step 02: b\n### Silent questions\n" + lines
        self.assertEqual(briefs.silent(text, self.group()), [])
        lines = "".join(f"- {q}:\n  - fine\n" for q in briefs.QUESTIONS)
        text = "## Shared by these steps\n### Silent questions\n" + lines
        self.assertEqual(briefs.silent(text, self.group()), [])
        lines = "".join(f"- {q}:\n" for q in briefs.QUESTIONS)
        got = briefs.silent("## Shared by these steps\n### Silent questions\n" + lines, self.group())
        self.assertEqual(len(got), 2)
        self.assertIn("broken input", got[0])

    def test_the_longer_name_is_not_the_short_one(self):
        lines = "".join(f"- {q}: n/a\n" for q in briefs.QUESTIONS if q != "time")
        got = briefs.silent("## Shared by these steps\n### Silent questions\n" + lines, self.group())
        self.assertTrue(all(line.endswith(": time") for line in got), got)

    def test_a_look_group_is_not_asked(self):
        self.done(3)
        self.assertEqual(briefs.silent("# x\n", self.group()), [])


class Problems(Base):
    def found(self, text, **more):
        group = briefs.next_group(self.work())
        files.write_text(self.path(**more), text)
        return briefs.problems(self.ctx, self.work(), group)

    def test_a_whole_brief_has_none(self):
        self.assertEqual(self.found(brief(1, 2)), [])
        self.assertEqual(self.found(brief(1, 2).replace("\n", "\r\n")), [])
        self.assertEqual(self.found("\ufeff" + brief(1, 2).replace("Recipe 1.6", "**Recipe 1.6**")), [])

    def test_the_parts_of_a_step(self):
        got = self.found(brief(1, 2).replace("### Tests\nx\n", "", 1))
        self.assertEqual(got, ["step 01 has no `### Tests`"])
        got = self.found(brief(1))
        self.assertEqual(got, ["step 02 has no `## Step 02` section"])

    def test_the_version_is_the_one_the_group_began_with(self):
        """E56: a change to the recipe applies from the next group."""
        self.set_item(recipe={"01": "1.5"})
        self.assertIn("Recipe 1.5", self.found(brief(1, 2))[0])
        self.assertEqual(self.found(brief(1, 2).replace("1.6", "1.5")), [])

    def test_a_web_address_has_its_day(self):
        """E85: on the same line; this PC's own addresses and a code block need none."""
        bad = self.found(brief(1, 2, extra="\nSee https://docs.python.org/3/library/os.html for it."))
        self.assertEqual(len(bad), 2, bad)
        self.assertIn("step 01", bad[0])
        self.assertIn("docs.python.org", bad[0])
        self.assertEqual(self.found(brief(1, 2, extra="\n(2026-12-27) https://docs.python.org/3/")), [])
        self.assertEqual(self.found(brief(1, 2, extra="\nhttp://127.0.0.1:8123/ and http://localhost/x")), [])
        self.assertEqual(self.found(brief(1, 2, extra="\n```xml\nhttp://schemas.android.com/apk/res/android\n```")), [])
        self.assertTrue(self.found(brief(1, 2, extra="\nhttps://x.org/2026-12-27/page")))

    def test_needs_of_a_group_not_built_yet(self):
        files.write_text(self.folder / "PLAN.md", PLAN.replace("`a.py` (01)", "`c.py` (03)"))
        self.assertEqual(self.found(brief(1, 2)), ["step 02 needs `c.py` of step 03, which isn't built yet"])
        self.done(3, more="")
        self.assertEqual(briefs.next_group(self.work()).first, 4)
        files.write_text(self.folder / "DESIGN.md", "x")
        self.assertEqual(self.found("# x\nRecipe 1.6\n" + section(4, ()), name="04-brief.md"), [])

    def test_a_file_that_cannot_be_read(self):
        """A brief of 1 MB, one that isn't UTF-8 and none."""
        self.assertIn("512 KB", self.found(brief(1, 2) + "x" * 600_000)[0])
        files.write_bytes(self.path(), b"\xff\xfe broken")
        group = briefs.next_group(self.work())
        self.assertIn("UTF-8", briefs.problems(self.ctx, self.work(), group)[0])
        files.unlink(self.path())
        self.assertIn("missing", briefs.problems(self.ctx, self.work(), group)[0])


class Runs(Base):
    def test_the_prompt_for_a_group(self):
        """B051, B052, R037: the steps, the file, the report before, a draft note, the context, no `{{` left."""
        task, phase, spec = self.start()
        for word in ("steps 01 to 02", "steps\\01-02-brief.md", "- 01 a: a.py", "Recipe 1.6", "Plain Python.",
                     "### All steps at a glance", "Broken input", "Privacy and reach", "this approved proposal",
                     "not known: take the safer reading"):
            self.assertIn(word, spec.prompt)
        self.assertNotIn("{{", spec.prompt)
        self.assertNotIn("lab\\", spec.prompt)
        self.assertNotIn("## Brief groups", spec.prompt)        # only what the brief needs
        self.done(2)
        files.write_text(self.folder / "steps" / "02-report.md", "x")
        files.write_text(self.folder / "steps" / "03-brief.draft.md", "half")
        spec = self.start()[2]
        for word in ("step 03", "`steps\\02-report.md` (the step before)", "`steps\\03-brief.draft.md`"):
            self.assertIn(word, spec.prompt)

    def test_what_it_may_write(self):
        """Its brief and PROGRESS.md; MAP.md only when there is one."""
        spec = self.start()[2]
        self.assertEqual(spec.writable, [str(self.path()), str(self.folder / "PROGRESS.md")])
        self.assertEqual(spec.writable, spec.wrap_up_writable)
        self.assertIn(str(self.folder / "MAP.md"), spec.protected)
        files.write_text(self.folder / "MAP.md", "# Map: T\n\n## Parts\n- a: A | x\n")
        spec = self.start()[2]
        self.assertIn(str(self.folder / "MAP.md"), spec.writable)
        self.assertNotIn(str(self.folder / "MAP.md"), spec.protected)
        self.assertIn("code:", spec.prompt)

    def test_a_good_brief(self):
        """S034: the draft goes, the writer and the version are kept, and its check is due."""
        files.write_text(self.folder / "steps" / "01-02-brief.draft.md", "half")
        got = self.run_with(brief(1, 2), player="gemini")
        self.assertTrue(got.ok, got.note)
        self.assertFalse((self.folder / "steps" / "01-02-brief.draft.md").exists())
        self.assertEqual(self.item()["written_by"], {"brief-01": "gemini"})
        self.assertEqual(self.item()["recipe"], {"01": "1.6"})
        self.assertNotIn("problems", self.item())
        self.assertIsNone(self.next())
        self.assertEqual(checks.due(self.work()), ("brief-01",))

    def test_not_known_is_counted(self):
        got = self.run_with(brief(1, 2, extra="\nWhether it is safe: not known: take the safer reading."))
        self.assertTrue(got.ok)
        self.assertIn("2 things", got.note)

    def test_the_second_try_gets_only_the_problems(self):
        got = self.run_with(brief(1))
        self.assertFalse(got.ok)
        self.assertEqual(self.item()["problems"]["brief-01"], ["step 02 has no `## Step 02` section"])
        self.assertNotIn("written_by", self.item())
        self.assertTrue(self.path().exists())
        spec = self.start()[2]
        self.assertIn("Change only what these name", spec.prompt)
        self.assertIn("- step 02 has no `## Step 02` section", spec.prompt)
        got = self.run_with(brief(1, 2))
        self.assertTrue(got.ok, got.note)
        self.assertNotIn("problems", self.item())
        self.assertIsNone(self.next())

    def test_a_cut_brief_becomes_the_draft(self):
        """S034."""
        got = self.run_with("# half", stop=CUT)
        self.assertFalse(got.ok)
        self.assertFalse(self.path().exists())
        self.assertEqual(files.read_text(self.folder / "steps" / "01-02-brief.draft.md"), "# half")
        self.assertEqual(self.next().phase, "brief")

    def test_a_cut_fix_run_that_wrote_nothing_keeps_the_brief(self):
        self.run_with(brief(1))
        got = self.run_with(None, stop=CUT)
        self.assertFalse(got.ok)
        self.assertEqual(files.read_text(self.path()), brief(1))

    def test_a_run_that_wrote_nothing(self):
        """S034: an empty leftover goes, and no step follows it."""
        got = self.run_with(None, stop="killed: idle")
        self.assertEqual((got.ok, self.path().exists()), (False, False))
        got = self.run_with("")
        self.assertEqual((got.ok, self.path().exists()), (False, False))

    def test_a_blocked_run_is_a_finished_one(self):
        got = self.run_with(None, state="BLOCKED")
        self.assertTrue(got.ok, got.note)
        self.assertEqual(self.next().stage, "blocked")

    def test_a_blocked_run_with_half_a_brief_has_it_finished_later(self):
        got = self.run_with(brief(1), state="BLOCKED")
        self.assertTrue(got.ok)
        self.assertIn("brief-01", self.item()["problems"])
        self.done(0)
        self.assertIn("Change only what these name", self.start()[2].prompt)

    def test_the_code_lines_of_the_map(self):
        """A brief may add `code:` lines; anything else and the map is put back."""
        before = b"\xef\xbb\xbf# Map: T\r\n\r\n## Parts\r\n- a: A | x\r\n"
        files.write_bytes(self.folder / "MAP.md", before)
        task, phase, _spec = self.start()
        files.write_bytes(self.folder / "MAP.md", before + b"  code: a.py\r\n")
        files.write_text(self.path(), brief(1, 2))
        self.assertTrue(self.end(task, phase).ok)
        self.assertEqual(files.read_bytes(self.folder / "MAP.md"), before + b"  code: a.py\r\n")
        files.unlink(self.path())
        files.write_bytes(self.folder / "MAP.md", before)
        task, phase, _spec = self.start()
        files.write_bytes(self.folder / "MAP.md", before.replace(b"A |", b"B |"))
        files.write_text(self.path(), brief(1, 2))
        got = self.end(task, phase)
        self.assertIn("put back", got.note)
        self.assertEqual(files.read_bytes(self.folder / "MAP.md"), before)

    def test_a_run_that_never_reached_the_model_says_nothing(self):
        got = self.run_with(None, stop=runs.UNREACHED[0] + ": nothing")
        self.assertFalse(got.ok)
        self.assertNotIn("problems", self.item())


class Effort(Base):
    def given(self, player, group, **args):
        task = self.next()
        task.player = player
        if group:
            task.data["effort"] = group
        else:
            task.data.pop("effort", None)
        phase = phases.REGISTRY.get("brief")
        return trigger._model_and_effort(task, phase, self.ctx.config, argparse.Namespace(**args), 0)

    def test_the_groups_effort_for_each_family(self):
        """E39: low counts as medium; a Gemini run has no xhigh or max (v1); --effort wins."""
        self.assertEqual(self.given("claude", "xhigh"), (None, "xhigh"))
        self.assertEqual(self.given("claude", "low"), (None, "medium"))
        self.assertEqual(self.given("claude", "max", effort="high"), (None, "high"))
        self.assertEqual(self.given("claude", None), (None, None))
        for player in ("gemini", "agy_claude"):
            for effort in ("xhigh", "max"):
                model, got = self.given(player, effort)
                self.assertEqual(got, "high", player)
                self.assertTrue(model.endswith("-high"), model)
        model, got = self.given("gemini", "medium")
        self.assertEqual((model.endswith("-medium"), got), (True, "medium"))
        self.assertEqual(self.given("gemini", None)[1], queue.DEFAULT_GEMINI_EFFORT["brief"])


class Family(Base):
    def group(self):
        return briefs.next_group(self.work())

    def family(self, pick="gemini"):
        with mock.patch.object(queue, "pick", return_value=(pick, "")):
            return briefs.family(self.ctx, self.ctx.config, self.work(), self.group())

    def step(self, n=2, privacy="normal"):
        return Task("execute", f"step {n:02d}", 5.0, band=9, app="tuner", work="a-tuner", phase="step", step=n,
                    privacy=privacy)

    def assign(self, task, choice="claude"):
        self.ctx.settings = {"job_players": {"step": choice}}
        queue.assign_players(self.ctx, [task], self.ctx.config, None, NOW, lambda: None)
        return task.player, task.player_why

    def test_chosen_once_and_again_when_it_is_no_family(self):
        self.assertEqual(self.family("agy_claude"), "claude")
        self.assertEqual(self.family(), "claude")
        self.set_item(family={"01": "banana"})
        self.assertEqual(self.family(), "gemini")

    def test_the_key_is_the_briefs_first_step(self):
        """E40: after step 01 the group is still the brief's."""
        files.write_text(self.path(), brief(1, 2))
        self.set_item(family={"01": "gemini"})
        self.done(1)
        self.assertEqual(self.family("claude"), "gemini")
        self.assertEqual(self.item()["family"], {"01": "gemini"})

    def test_the_groups_steps_stay_with_it(self):
        files.write_text(self.path(), brief(1, 2))
        self.set_item(family={"01": "gemini"})
        self.assertEqual(self.assign(self.step()), ("gemini", "the group stays with Gemini: it began there"))
        self.assertEqual(self.assign(self.step(), "gemini")[0], "gemini")
        self.assertNotIn("stays", self.step().player_why)
        self.set_item(family={"01": "claude"})
        self.assertEqual(self.assign(self.step(), "gemini"), ("claude", "the group stays with Claude: it began there"))
        self.assertEqual(self.assign(self.step(), "agy_claude")[0], "agy_claude")      # Claude's own family
        self.assertEqual(self.assign(self.step(3), "gemini")[0], "gemini")             # another group: no family yet

    def test_it_waits_for_that_familys_limits(self):
        files.write_text(self.path(), brief(1, 2))
        self.set_item(family={"01": "gemini"})
        task = self.step()
        self.assign(task)
        full = {"gemini": {"five_hour": {"started": True, "used": 100, "resets_at": NOW + 999}}}
        with mock.patch.object(queue.quota, "fresh_quota", return_value=full), \
                mock.patch.object(queue.quota, "quota_gate", return_value="Gemini's 5-hour usage is at 100%"):
            keep, held = queue.hold_player_tasks(self.ctx, [task], self.ctx.config, NOW, False, lambda: None)
        self.assertEqual(keep, [])
        self.assertIn("waits", held[0])

    def test_claude_takes_it_over_when_the_switch_goes_off(self):
        files.write_text(self.path(), brief(1, 2))
        self.set_item(family={"01": "gemini"})
        files.write_json(self.records / "rules.json", {"rules": {"privacy": "strict"}, "history": []})
        player, why = self.assign(self.step(privacy="strict"), "gemini")
        self.assertEqual(player, "claude")
        self.assertIn("Claude takes the group over", why)
        self.assertEqual(self.family(), "claude")
        self.assertEqual(self.item()["family"], {"01": "claude"})


class Blocks(Base):
    def setUp(self):
        super().setUp()
        code = self.root / "v2"
        shutil.copytree(support.CODE / "prompts", code / "prompts")
        files.write_text(code / "blocks" / "toy" / "prompt.md", "# Toy\nFollow reference\\ in the toy.\n")
        files.write_text(code / "blocks" / "toy" / "reference" / "toy.py", "one\n")
        files.write_text(code / "blocks" / "toy" / "reference" / "__pycache__" / "toy.pyc", "x")
        self.ctx.code = code
        files.write_text(self.folder / "PLAN.md", PLAN + "\n## Blocks\n- toy: the phone\n")

    def test_a_copy_for_the_run(self):
        """The block's files are read in the work's own folder; no run gets a folder of v2."""
        spec = self.start()[2]
        copy = self.folder / "blocks" / "toy"
        self.assertEqual(files.read_text(copy / "reference" / "toy.py"), "one\n")
        self.assertFalse((copy / "reference" / "__pycache__").exists())
        self.assertIn("Follow reference\\ in the toy.", spec.prompt)
        self.assertIn("blocks\\<name>\\", spec.prompt)
        self.assertIn(str(self.folder / "blocks" / "*"), spec.protected)
        for folder in (spec.cwd, *spec.add_dirs):
            self.assertFalse(folder.is_relative_to(self.ctx.code), folder)

    def test_made_again_when_the_block_changed(self):
        self.start()
        files.write_text(self.ctx.code / "blocks" / "toy" / "reference" / "toy.py", "two\n")
        files.write_text(self.folder / "blocks" / "toy" / "extra.py", "x")
        self.start()
        self.assertEqual(files.read_text(self.folder / "blocks" / "toy" / "reference" / "toy.py"), "two\n")
        self.assertFalse((self.folder / "blocks" / "toy" / "extra.py").exists())

    def test_without_a_block_there_is_no_folder(self):
        files.write_text(self.folder / "PLAN.md", PLAN)
        spec = self.start()[2]
        self.assertFalse((self.folder / "blocks").exists())
        self.assertNotIn(str(self.folder / "blocks" / "*"), spec.protected)


if __name__ == "__main__":
    unittest.main()
