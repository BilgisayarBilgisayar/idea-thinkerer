"""Step 42: what a plan must have (`store\\plans.problems`) and the two first parts of a build (`flows\\plan.py`): the
form run and the plan run. v1's form and plan cases (`test_lab.py`, PlanExecuteTests and WhatYouGetTests) are ported."""
import support  # noqa: F401

import unittest
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import phases, queue
from thinkerer.engine.decide import Task
from thinkerer.engine.phases import RunResult
from thinkerer.flows import build, plan, reads, work_runs
from thinkerer.store import files, ideas, plans, runs
from thinkerer.store import work as work_store

NOW = support.NOW

PROGRESS = """# Progress: Tuner
State: ACTIVE

## Steps
- [ ] 01 The store: store.py (about 5% of a window)
- [ ] 02 The page: page.py (about 6% of a window)
- [ ] 03 Look: the shared styles (about 4% of a window)

## Needs from you

## Notes for the next run
"""
PLAN = """# Plan: Tuner

## Language
Python: a small tool that reads files.

## Build facts
- Test command: `python3 -m pytest -q`
- Checker: `python3 -m mypy --strict src`
- Start (page): `python3 -m app --port 8123` at http://127.0.0.1:8123/
- Packages: `flask` (the server)
- Internet: packages
- Reach: its own folder; no network
- Keys: none
- Use log: use.jsonl

## Promises
- P1: It shows the note you play.
- P2: It keeps a log of its own use.
- P3: It looks calm. (judged by the user)

## Step 01: The store: store.py
- **Files:** `store.py`
- **Makes:** `Store`
- **Needs:** none
- **Promises:** P2

## Step 02: The page: page.py
- **Files:** `page.py`
- **Makes:** `page.py`
- **Needs:** `.\\store.py` (01), `P2` (step 01)
- **Promises:** P1

## Step 03: Look: the shared styles
- **Makes:** none
- **Needs:** `page.py` (02)
- **Promises:** P3

## Brief groups
- Steps 01–02: one small area
- Step 03: the look
"""


def found(text=PLAN, progress=PROGRESS, *, forms=("page",), strict=False, exists=lambda name: False):
    return plans.problems(text, work_store.parse_progress(progress), forms=forms, strict=strict, exists=exists)


class WhatAPlanMustHave(unittest.TestCase):
    def one(self, got, *words):
        self.assertTrue(any(all(w in line for w in words) for line in got), (words, got))

    def test_the_good_plan(self):
        """E37, E44, E88: `Files:` counts as made, a path is compared without `.\\`, and `Makes: none` is fine."""
        self.assertEqual(found(), [])
        self.assertEqual(found(PLAN.replace("\n", "\r\n")), [])
        self.assertEqual(found("\ufeff" + PLAN), [])

    def test_the_steps(self):
        """E44: active, numbered without a gap or a twin, each sized, each with one section and no other."""
        self.one(found(progress=PROGRESS.replace("State: ACTIVE", "State: DONE")), "ACTIVE")
        self.one(found(progress="State: ACTIVE\n"), "no steps")
        self.one(found(progress=PROGRESS.replace("- [ ] 02", "- [ ] 04")), "numbered")
        self.one(found(progress=PROGRESS.replace("about 6%", "about 12%")), "02", "10%")
        self.one(found(progress=PROGRESS.replace("(about 6% of a window)", "")), "02", "10%")
        self.one(found(PLAN.replace("## Step 02:", "## Part 02:")), "no `## Step 02`")
        self.one(found(PLAN + "\n## Step 07: x\n"), "07", "isn't in PROGRESS.md")
        self.one(found(PLAN + "\n## Step 01: x\n"), "01", "two sections")

    def test_the_facts(self):
        """E37, E44: a reason for the language and for what is left out; a library starts nothing."""
        self.one(found(PLAN.replace("Python: a small tool that reads files.", "Python")), "anguage")
        none = PLAN.replace("`python3 -m mypy --strict src`", "none")
        self.one(found(none), "hecker")
        self.assertEqual(found(PLAN.replace("`python3 -m mypy --strict src`", "none: there is no checker for it")), [])
        library = PLAN.replace("- Start (page): `python3 -m app --port 8123` at http://127.0.0.1:8123/",
                               "- Start: none: it is a library")
        self.assertEqual(found(library), [])
        self.assertEqual(found(library, forms=()), [])
        self.assertEqual(found(forms=()), [])                                  # an app you have: any start will do
        self.assertEqual(found(PLAN.replace("Start (page)", "Start (windows)"), forms=()), [])
        self.one(found(forms=("page", "android")), "start for android")
        for label in ("Packages", "Keys"):
            self.one(found(PLAN.replace(f"- {label}:", "- Other:")), label.lower())
        self.one(found(PLAN.replace("Internet: packages", "Internet: some")), "nternet")
        self.assertEqual(found(PLAN.replace("Internet: packages", "Internet: open: it reads the weather")), [])

    def test_the_use_log(self):
        """E81: a promise a step makes, and a named file; a library without a user says why it has none."""
        self.one(found(PLAN.replace("- Use log: use.jsonl\n", "")), "use log")
        self.one(found(PLAN.replace("- Use log: use.jsonl", "- Use log: none")), "use log")
        self.one(found(PLAN.replace("It keeps a log of its own use.", "It logs.")), "log of its own use")
        unmade = PLAN.replace("It keeps a log of its own use.", "It keeps a log of its own use. (judged by the user)")
        self.one(found(unmade.replace("**Promises:** P2", "**Promises:** none")), "log of its own use")
        self.assertEqual(found(PLAN.replace("- Use log: use.jsonl", "- Use log: none: nobody uses it by hand")
                                   .replace("It keeps a log of its own use.", "It reads files.")), [])

    def test_a_page_that_is_one_file(self):
        """E37: its start is the file it is, without a server."""
        start, = plans.facts("## Build facts\n- Start (page): `node build.js` makes dist/game.html\n").starts
        self.assertEqual((start, plans.one_file(start)), (plans.Start("page", "node build.js", "dist/game.html"), True))
        for other in (plans.Start("page", "serve", "http://127.0.0.1:8123/x.html"), plans.Start("windows", "x", "a.html")):
            self.assertFalse(plans.one_file(other), other)

    def test_the_promises(self):
        """E44: without a gap or a twin, each made by a step or left to your eye, and no step names another."""
        self.one(found(PLAN.replace("- P3:", "- P4:")), "gap or a twin")
        self.one(found(PLAN.replace("- P3:", "- P2:")), "gap or a twin")
        self.one(found(PLAN.replace(" (judged by the user)", "").replace("**Promises:** P3", "**Promises:** none")), "P3")
        self.one(found(PLAN.replace("**Promises:** P1", "**Promises:** P1, P9")), "02", "P9")

    def test_the_groups(self):
        """Every step once, in order, 1 to 10 each, Look steps last and by themselves."""
        groups = "- Steps 01–02: one small area\n- Step 03: the look"
        for said, word in (("- Steps 01–02: a", "03"), ("- Step 03: b\n- Steps 01–02: a", "order"),
                           ("- Steps 01–02: a\n- Steps 02–03: b", "order"), ("- Steps 02–01: a\n- Step 03: b", "backwards"),
                           ("- Steps 01–03: all", "Look")):
            self.one(found(PLAN.replace(groups, said)), word)
        self.one(found(PLAN.split("## Brief groups")[0]), "Brief groups")
        self.one(found(PLAN.replace("## Brief groups", "## Brief Groups")), "Brief groups")    # nothing later finds it
        look_first = PROGRESS.replace("01 The store: store.py", "01 Look: first")
        self.one(found(progress=look_first), "last")
        many = "# P\nState: ACTIVE\n\n## Steps\n" + "".join(f"- [ ] {n:02d} s (about 1%)\n" for n in range(1, 12))
        self.one(found("## Brief groups\n- Steps 01–11: all\n", many), "10 steps")

    def test_needs(self):
        """E88: each in backticks with its step, an earlier one that makes it."""
        given = "`.\\store.py` (01), `P2` (step 01)"
        for said, word in (("`page.py` (03)", "earlier"), ("`page.py` (02)", "earlier"), ("`x.py` (09)", "earlier"),
                           ("`other.py` (01)", "doesn't make"), ("`P1` (01)", "doesn't make"), ("the store", "backticks"),
                           ("`store.py`", "without its step"), ("", "backticks")):
            self.one(found(PLAN.replace(given, said)), "02", word)
        self.assertEqual(found(PLAN.replace(given, "`store.py` (01), and the look of it")), [])
        self.assertEqual(found(PLAN.replace(given, "`store.py` (01),\n  `Store` (01)")), [])
        self.one(found(PLAN.replace(given, "`store.py` (01),\n  `gone` (01)")), "gone")
        self.one(found(PLAN.replace("- **Makes:** `page.py`\n", "")), "02", "no `Makes:` line")
        self.one(found(PLAN.replace("- **Makes:** `page.py`", "- **Makes:** the page")), "02", "backticks")

    def test_what_a_step_says(self):
        made = plans.steps_of(PLAN)
        self.assertEqual(made[1].makes, ("Store", "store.py"))
        self.assertEqual(made[2].needs, (("store.py", "01"), ("P2", "01")))
        self.assertEqual(made[3].promises, ("P3",))
        self.assertEqual(plans.usual(" .\\app\\.\\Store.py "), "app/Store.py")
        self.assertEqual(plans.usual("../x"), "../x")


class Base(unittest.TestCase):
    kind, app_json = "app", "built_here"

    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.records = self.root / "projects" / "tuner"
        self.folder = self.records / "work" / "a-tuner"
        files.write_json(self.records / "app.json", {"name": "tuner", "title": "Tuner", "kind": self.app_json})
        files.write_text(self.records / "proposals" / "a-tuner.md", "# Tuner\nStatus: APPROVED\nPriority:\n\n## What it is\nx\n")
        files.write_text(self.folder / "PROPOSAL.md", "# Tuner\nStatus: APPROVED\n\n## What it is\nx\n")
        files.write_json(self.folder / "item.json",
                         {"id": "a-tuner", "app": "tuner", "kind": self.kind, "created": NOW, "last_run": None})
        files.write_json(self.folder / "form.json", {"chosen": ["page"]})
        (self.folder / ("repo" if self.kind == "repo" else "app")).mkdir()
        (self.root / "ideas").mkdir()
        (self.root / "state").mkdir()
        ideas.add_decisions(self.ctx, [{"proposal": "a-tuner.md", "title": "Tuner", "from": "PROPOSED", "to": "APPROVED",
                                        "at": NOW, "learned": False}])

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def next(self, part=None):
        return (part or plan.plan_part)(self.ctx, self.ctx.config, self.work())

    def write(self, text=PLAN, progress=PROGRESS):
        files.write_text(self.folder / "PLAN.md", text)
        files.write_text(self.folder / "PROGRESS.md", progress)

    def phase(self, name="plan"):
        return phases.REGISTRY.get(name)

    def run_it(self, task, *, stop="finished", does=None, name="plan"):
        """One run as the trigger makes it: its spec, what the run does, and its settle."""
        spec = phases.build_spec(self.ctx, self.phase(name), task, failures=0)
        if does:
            does()
        return spec, self.phase(name).settle(self.ctx, task,
                                             RunResult(run_id="r1", stop=stop, started=NOW, ended=NOW + 9))

    def item(self):
        return self.work().item


class TheFormRun(Base):
    def setUp(self):
        super().setUp()
        (self.folder / "form.json").unlink()

    def test_the_order(self):
        """B033, B034: the order of a build's parts, and what each says."""
        self.assertEqual(build.PARTS[:2], [plan.form_part, plan.plan_part])
        task = self.next(plan.form_part)
        self.assertEqual((task.phase, task.cost, task.title),
                         ("form", self.ctx.config["costs"]["form"], "Tuner: say what it should become"))
        files.write_text(self.folder / "FORM.md", "Pick: page\n")
        self.assertEqual(self.next(plan.form_part).stage, "form_unchosen")
        self.assertEqual([t.phase for t in build.FLOW.tasks(self.ctx, self.ctx.config, NOW)], [])

    def test_an_app_that_is_there_and_a_planned_one_get_none(self):
        """B040: a work on an existing app keeps its form; one planned before the choice existed is left alone."""
        self.write()
        self.assertIsNone(self.next(plan.form_part))
        (self.folder / "PROGRESS.md").unlink()
        files.write_json(self.folder / "item.json", {"id": "a-tuner", "app": "tuner", "kind": "repo", "created": NOW})
        self.assertIsNone(self.next(plan.form_part))

    def test_the_prompt_and_what_it_may_write(self):
        """B043: the profile, the required pick, and FORM.md alone."""
        files.write_text(self.ctx.ideas / "about-me.md", "I have a Pixel.\n")
        task = self.next(plan.form_part)
        spec, _ = self.run_it(task, name="form")
        self.assertEqual([p.rsplit("\\", 1)[-1] for p in spec.writable], ["FORM.md"])
        self.assertEqual(spec.wrap_up_writable, spec.writable)
        self.assertNotIn(str(self.folder / "FORM.md"), spec.protected)
        self.assertIn(str(self.folder / "form.json"), spec.protected)
        self.assertFalse(spec.shell)
        for want in ("I have a Pixel.", "Pick:", "folder of this approved proposal"):
            self.assertIn(want, spec.prompt)
        self.assertNotIn("lab\\", spec.prompt)
        self.assertNotIn("{{", spec.prompt)

    def test_the_end_of_a_run(self):
        """S031, B045: a pick is kept; a run that was cut short or named none leaves nothing."""
        task = self.next(plan.form_part)
        pick = lambda: files.write_text(self.folder / "FORM.md", "# What you get\n\nPick: page\n")
        _, done = self.run_it(task, stop="wrap-up: the quota", does=pick, name="form")
        self.assertFalse(done.ok)
        self.assertFalse((self.folder / "FORM.md").exists())
        _, done = self.run_it(task, does=lambda: files.write_text(self.folder / "FORM.md", "no pick\n"), name="form")
        self.assertFalse(done.ok)
        _, done = self.run_it(task, does=pick, name="form")
        self.assertTrue(done.ok)
        self.assertEqual(self.next(plan.form_part).stage, "form_unchosen")

    def test_after_two_tries_it_waits_for_you(self):
        files.write_json(self.ctx.state / "attempts.json", {"execute:a-tuner:form:0": 2})
        said = self.next(plan.form_part)
        self.assertEqual(said.stage, "failed_twice")
        self.assertIn("what it should become", said.values["what"])

    def test_a_strict_apps_form_run_is_never_geminis(self):
        """Safety: it gets your profile, so a strict app's stays on Claude even where Gemini may work on the app."""
        self.ctx.settings["job_players"] = {"form": "gemini"}
        task = self.next(plan.form_part)
        queue.assign_players(self.ctx, [task], self.ctx.config, None, NOW, lambda: None)
        self.assertEqual(task.player, "gemini")                             # what the choice does for another app
        self.ctx.projects["tuner"] = {"privacy": "strict", "allow_gemini": True}
        files.write_json(self.records / "rules.json", {"rules": {"privacy": "strict"}})
        task = self.next(plan.form_part)
        queue.assign_players(self.ctx, [task], self.ctx.config, None, NOW, lambda: None)
        self.assertEqual((task.privacy, task.player), ("strict", "claude"))


class ThePlanRun(Base):
    def test_when_it_is_due(self):
        """The plan is due without steps, without PLAN.md, with problems, or when a plan run didn't finish."""
        self.assertIsInstance(self.next(), Task)
        self.write()
        self.assertIsNone(self.next())
        (self.folder / "PLAN.md").write_bytes(b"")
        self.assertIsInstance(self.next(), Task)
        self.write()
        last = {"at": NOW, "ok": False, "phase": "plan", "stop": "killed: LOST"}
        work_store.update_item(self.ctx, "tuner", "a-tuner", {"last_run": last})
        self.assertIsInstance(self.next(), Task)                            # a power cut after PROGRESS.md
        work_store.update_item(self.ctx, "tuner", "a-tuner", {"written_by": {"plan": "claude"}})
        self.assertIsNone(self.next())
        work_store.update_item(self.ctx, "tuner", "a-tuner", {"problems": {"plan": ["x is missing"]}})
        self.assertIsInstance(self.next(), Task)
        work_store.update_item(self.ctx, "tuner", "a-tuner", {"problems": {"plan": "x"}})   # another shape: missing
        self.assertIsNone(self.next())

    def test_what_is_wrong_is_read_from_the_files(self):
        self.write()
        self.assertEqual(plan.problems(self.ctx, self.work()), ["MAP.md is missing"])
        files.write_text(self.folder / "MAP.md", "# Map: Tuner\n\n## Parts\n- store: Store | keeps notes\n")
        self.assertEqual(plan.problems(self.ctx, self.work()), [])
        self.write(progress=PROGRESS.replace("(about 5% of a window)", "(about 5% of a window) (part: gone)"))
        self.assertIn("gone", plan.problems(self.ctx, self.work())[0])
        files.write_text(self.folder / "MAP.md", "## Parts\nnot a part\n")
        self.assertTrue(all(line.startswith("MAP.md: ") for line in plan.problems(self.ctx, self.work())))

    def test_a_plan_that_cant_be_read(self):
        self.assertEqual(plan.problems(self.ctx, self.work()), ["PLAN.md is missing", "PROGRESS.md is missing"])
        self.write()
        (self.folder / "PLAN.md").write_bytes(b"\xff\xfe\x00")
        self.assertEqual(plan.problems(self.ctx, self.work()), ["PLAN.md can't be read as UTF-8 text"])
        files.write_text(self.folder / "PLAN.md", "x" * (plan.MAX_DOC + 1))
        self.assertEqual(plan.problems(self.ctx, self.work()), ["PLAN.md is over 512 KB"])

    def test_the_blocks(self):
        """SPEC 11: the prompt lists them, a plan names them, and later runs get their whole text."""
        self.write(PLAN + "\n## Blocks\n- phone-sync: the phone\n- `nothing`: why\n")
        files.write_text(self.folder / "MAP.md", "## Parts\n- a: A | x\n")
        self.assertEqual(plan.problems(self.ctx, self.work()), ["PLAN.md names a building block that isn't there: nothing"])
        text = plan.blocks_text(self.ctx, self.work())
        self.assertIn((support.CODE / "blocks" / "phone-sync" / "prompt.md").read_text(encoding="utf-8").strip(), text)
        self.write()
        self.assertEqual(plan.blocks_text(self.ctx, self.work()), "")
        (self.folder / "PLAN.md").unlink()
        self.assertEqual(plan.blocks_text(self.ctx, self.work()), "")
        prompt = self.phase().prompt(self.ctx, self.next())
        self.assertIn("phone-sync: The phone-sync block", prompt)
        with mock.patch.object(plan, "_blocks", lambda ctx: {}):
            self.assertNotIn("Building blocks", self.phase().prompt(self.ctx, self.next()))

    def test_the_run(self):
        """B042, B055: it writes its three files, has no shell, and is told how checkpoints run."""
        task = self.next()
        spec, _ = self.run_it(task)
        self.assertEqual({p.rsplit("\\", 1)[-1] for p in spec.writable}, {"PLAN.md", "PROGRESS.md", "MAP.md"})
        self.assertFalse(spec.shell)
        self.assertNotIn(str(self.folder / "MAP.md"), spec.protected)
        for want in ("Plan the build for exactly this", "## The map", "**Makes:**", "idle runs can't run anything"):
            self.assertIn(want, spec.prompt)
        self.assertNotIn("Your plan is there", spec.prompt)
        task.data["ubuntu"] = True
        prompt = self.phase().prompt(self.ctx, task)
        self.assertNotIn("idle runs can't run anything", prompt)
        self.assertIn("Build steps run their tests in a sandbox", prompt)
        files.write_json(self.records / "rules.json", {"rules": {"commands": False}})
        self.assertIn("idle runs can't run anything", self.phase().prompt(self.ctx, task))

    def test_a_good_plan_ends_it(self):
        """E88: who wrote it is noted, so the other family checks it."""
        task = self.next()
        def does():
            self.write()
            files.write_text(self.folder / "MAP.md", "## Parts\n- a: A | x\n")
        _, done = self.run_it(task, does=does)
        self.assertTrue(done.ok, done.note)
        self.assertEqual(self.item()["written_by"], {"plan": "claude"})
        self.assertNotIn("problems", self.item())
        self.assertIsNone(self.next())

    def test_a_cut_run_is_no_try_and_keeps_its_files(self):
        task = self.next()
        _, done = self.run_it(task, stop="wrap-up: the quota", does=lambda: files.write_text(self.folder / "PROGRESS.md", PROGRESS))
        self.assertFalse(done.ok)
        self.assertEqual(runs.try_verdict(done.ok, "wrap-up: the quota"), "keep")
        self.assertIn("PLAN.md is missing", self.item()["problems"]["plan"])
        self.assertIn("stopped", (self.folder / "PROGRESS.md").read_text(encoding="utf-8"))
        self.assertIn("Your plan is there", self.phase().prompt(self.ctx, self.next()))

    def test_a_cut_run_with_a_whole_plan_runs_again(self):
        task = self.next()
        def does():
            self.write()
            files.write_text(self.folder / "MAP.md", "## Parts\n- a: A | x\n")
        _, done = self.run_it(task, stop="killed: the reset", does=does)
        self.assertFalse(done.ok)
        self.assertNotIn("written_by", self.item())
        self.assertNotIn("problems", self.item())

    def test_a_run_that_never_reached_the_model_says_nothing(self):
        task = self.next()
        _, done = self.run_it(task, stop=runs.UNREACHED[0])
        self.assertFalse(done.ok)
        self.assertNotIn("problems", self.item())

    def test_the_second_try_and_then_you(self):
        """RECIPE 4.1: the list, once; after two tries the plan waits for you and says what it lacks."""
        task = self.next()
        def does():
            self.write(PLAN.replace("- Keys: none\n", ""))
            files.write_text(self.folder / "MAP.md", "## Parts\n- a: A | x\n")
        _, done = self.run_it(task, does=does)
        self.assertEqual(done.note, "1 thing is missing in the plan: Build facts have no keys line (`none` if it has none)")
        prompt = self.phase().prompt(self.ctx, self.next())
        self.assertIn("Your plan is there. Change only what these name", prompt)
        self.assertEqual(prompt.count("## Build facts"), 1)
        files.write_json(self.ctx.state / "attempts.json", {"execute:a-tuner:plan:0": 2})
        said = self.next()
        self.assertEqual(said.stage, "failed_twice")
        self.assertIn("keys line", said.values["what"])


class AnAppYouHave(Base):
    kind = "repo"

    def test_there_already_and_the_map(self):
        """E88: a need of a file that is there; its app's map is where the plan starts from."""
        files.write_text(self.folder / "repo" / "old.py", "x")
        need = PLAN.replace("- **Needs:** none", "- **Needs:** `old.py` (there already)")
        self.write(need)
        self.assertEqual(plan.problems(self.ctx, self.work()), [])        # no map to start from: none is asked
        for bad in ("gone.py", "../item.json", "old.py/x", str(self.folder / "item.json")):
            self.write(need.replace("`old.py` (there", f"`{bad}` (there"))
            self.assertIn("there already", plan.problems(self.ctx, self.work())[0], bad)
        files.write_text(self.records / "MAP.md", "# Map: Tuner\n\n## Parts\n- a: A | x\n")
        self.write(need)
        self.assertEqual(plan.problems(self.ctx, self.work()), ["MAP.md is missing"])
        (self.folder / "PLAN.md").unlink()
        self.assertNotIn("AUDIT_INDEX", self.phase().prompt(self.ctx, self.next()))
        task = self.next()
        spec, _ = self.run_it(task)
        self.assertEqual((self.folder / "MAP.md").read_bytes(), (self.records / "MAP.md").read_bytes())
        self.assertEqual((self.folder / ".map" / "project-base.md").read_bytes(), (self.records / "MAP.md").read_bytes())
        for want in ("a copy of the map of tuner", "look through `repo\\`"):
            self.assertIn(want, spec.prompt)

    def test_a_link_is_not_there(self):
        outside = self.root / "outside"
        outside.mkdir()
        files.write_text(outside / "old.py", "x")
        try:
            import _winapi
            _winapi.CreateJunction(str(outside), str(self.folder / "repo" / "linked"))
        except (ImportError, OSError):
            self.skipTest("no junction here")
        self.write(PLAN.replace("- **Needs:** none", "- **Needs:** `linked/old.py` (there already)"))
        self.assertIn("there already", plan.problems(self.ctx, self.work())[0])


class AStrictApp(Base):
    def test_the_open_internet_is_a_problem(self):
        """Safety: a strict app's plan that asks for the open internet goes back."""
        self.write(PLAN.replace("Internet: packages", "Internet: open"))
        files.write_text(self.folder / "MAP.md", "## Parts\n- a: A | x\n")
        self.assertEqual(plan.problems(self.ctx, self.work()), [])
        files.write_json(self.records / "rules.json", {"rules": {"privacy": "strict"}})
        self.assertTrue(reads.strict_app(self.ctx, "tuner"))
        self.assertIn("strict", plan.problems(self.ctx, self.work())[0])


if __name__ == "__main__":
    unittest.main()
