"""Acceptance tests of step 45 (G6b brief, recipe 1.6): a step of an app is built.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import unittest

if not (support.CODE / "steps" / "45-report.md").exists():
    raise unittest.SkipTest("step 45 isn't built yet (no v2\\steps\\45-report.md)")

from acceptance.test_step42 import PLAN, PROGRESS  # noqa: E402

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import agy, phases  # noqa: E402
from thinkerer.engine.phases import CantStart, RunResult  # noqa: E402
from thinkerer.flows import acceptance, build, gates, plan, registry, steps  # noqa: E402
from thinkerer.store import files, history, runs  # noqa: E402
from thinkerer.store import work as work_store  # noqa: E402

NOW = support.NOW
CUT = "wrap-up: quota"
GREEN = gates.Verdict((gates.Gate("tests", "passed"), gates.Gate("privacy", "noted", "a key is in what was added", "a.py:3: a key or secret")), 4)
RED = gates.Verdict((gates.Gate("tests", "failed", "1 failed", "E   assert 1 == 2"),))
BROKEN = gates.Verdict((gates.Gate("tests", "broken", "Ubuntu didn't answer"),))
REPORT = "# Step 01\n\n## Built\nThe store.\n\n## Calls I made\n- None\n"


class Base(unittest.TestCase):
    """A new app of three steps; the brief of steps 1 and 2 and their acceptance tests are sealed."""

    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={}, projects={},
                           clock=support.fixed_clock())
        self.records = self.root / "projects" / "tuner"
        self.folder = self.records / "work" / "a-tuner"
        self.code = self.folder / "app"
        self.tests = self.folder / "steps" / "acceptance"
        files.write_json(self.records / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here"})
        files.write_text(self.records / "proposals" / "a-tuner.md", "# Tuner\nStatus: APPROVED\nPriority:\n\n## What it is\nx\n")
        files.write_text(self.folder / "PROPOSAL.md", "# Tuner\n\n## What it is\nx\n")
        files.write_json(self.folder / "form.json", {"chosen": ["page"]})
        files.write_text(self.folder / "PLAN.md", PLAN)
        files.write_text(self.folder / "PROGRESS.md", PROGRESS)
        files.write_text(work_store.brief_path(self.folder, 1, 2), "# Brief\nRecipe 1.6\n")
        files.write_text(self.code / "README.md", "Tuner\n")
        history.output(self.code, "init", "-q")
        history.output(self.code, "add", "-A")
        history.output(self.code, "commit", "-q", "-m", "baseline")
        files.write_json(self.folder / "item.json", {"id": "a-tuner", "app": "tuner", "kind": "app", "created": NOW, "last_run": None,
                                                     "baseline": self.head(), "family": {"01": "claude"},
                                                     "checks": {key: {"at": NOW, "by": "gemini", "run": "r0"} for key in ("plan", "brief-01")}})
        listed = []
        for n, promise in ((1, "P2"), (2, "P1")):
            path = self.tests / f"t{n}.py"
            files.write_text(path, f"def test_{n}():\n    pass\n")
            listed.append({"file": path.name, "step": n, "promises": [promise], "target": f"tests/acceptance/test_{n}.py",
                           "sha256": acceptance.digest(path)})
        files.write_json(self.tests / "MANIFEST.json", {"tests": listed, "run": "python3 -m pytest -q {files}", "sealed": NOW})
        self.verdict, self.asked = GREEN, []
        patch = support.mock.patch.object(gates, "run_all", self.run_all)
        patch.start()
        self.addCleanup(patch.stop)

    def run_all(self, _ctx, _work, **given):
        self.asked.append(given.get("step"))
        return self.verdict

    def head(self):
        return history.output(self.code, "rev-parse", "HEAD").decode().strip()

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def part(self):
        return steps.step_part(self.ctx, self.ctx.config, self.work())

    def progress(self):
        return files.read_text(self.folder / "PROGRESS.md")

    def start(self, player="claude"):
        task = self.part()
        task.player = player
        task.data["ubuntu"] = True
        phase = phases.REGISTRY.get("step")
        return task, phase, phase.setup(self.ctx, task)

    def write(self, *, report=REPORT, progress=None):
        """What a run leaves: a file of the app, its report, and its own idea of PROGRESS.md."""
        files.write_text(self.code / "store.py", "notes = []\n")
        if report is not None:
            files.write_text(work_store.report_path(self.folder, 1), report)
        if progress is not None:
            files.write_text(self.folder / "PROGRESS.md", progress)

    def end(self, task, phase, stop="finished"):
        return phase.settle(self.ctx, task, RunResult(run_id="r1", stop=stop, started=NOW, ended=NOW + 9, player=task.player,
                                                      ubuntu=True, commands=["pytest -q"]))


class Next(Base):
    def test_the_first_step_that_isnt_done(self):
        """B035: with its brief and its own cost; nothing once all are ticked."""
        task = self.part()
        self.assertEqual((task.phase, task.step, task.cost, task.data["brief"]), ("step", 1, 5, "01-02-brief.md"))
        self.assertIn(steps.step_part, build.PARTS[-2:])           # after every part that comes before a step
        files.write_text(self.folder / "PROGRESS.md", self.progress().replace("[ ]", "[x]"))
        self.assertIsNone(self.part())

    def test_after_its_tries_it_waits_for_the_user(self):
        for _ in range(self.ctx.config["runs"]["max_attempts"]):
            task, phase, _ = self.start()
            self.write()
            self.verdict = RED
            self.assertFalse(self.end(task, phase).ok)
            runs.note_try(self.ctx, phase.tries_key(task), "count")
        self.assertEqual(self.part().stage, "failed_twice")

    def test_the_family_that_builds_it(self):
        """E40: a run of the other family doesn't start."""
        with self.assertRaises(CantStart):
            self.start(player="gemini")


class Setup(Base):
    def test_what_the_run_gets(self):
        """R051, B016, B031: commands in Ubuntu, its own work only; never the plan or a brief."""
        task, phase, ready = self.start()
        self.assertTrue(ready.shell and ready.ubuntu and "Bash" in ready.tools)
        self.assertEqual((ready.env_file, ready.emulator), ("", False))
        may = phase.writable(self.ctx, task)
        self.assertIn(str(self.code / "*"), may)
        self.assertIn(str(work_store.report_path(self.folder, 1)), may)
        for name in ("PLAN.md", "steps\\01-02-brief.md", "steps\\*", "*"):
            self.assertNotIn(str(self.folder / name), may)
        wrap = phase.wrap_up_writable(self.ctx, task)
        self.assertIn(str(self.folder / "PROGRESS.md"), wrap)
        self.assertIn(str(work_store.report_path(self.folder, 1)), wrap)
        self.assertNotIn(str(self.code / "*"), wrap)
        spec = phases.build_spec(self.ctx, phase, task, failures=0)
        for locked in (self.code / "tests" / "acceptance" / "test_1.py", self.folder / ".tries" / "open.json",
                       self.folder / "PLAN.md", self.folder / "steps" / "01-02-brief.md"):
            self.assertTrue(agy.matches(str(locked), spec.protected), locked)
        self.assertFalse(agy.matches(str(work_store.report_path(self.folder, 1)), spec.protected))

    def test_a_clashing_target_unseals_the_test(self):
        """Rule 3: a clash at activate unseals the step's test and notes the brief's problem, so the brief can fix target."""
        files.write_text(self.code / "tests" / "acceptance" / "test_1.py", "# already there\n")
        with self.assertRaises(CantStart):
            self.start()
        self.assertTrue(self.work().item["problems"]["brief-01"])
        mine = acceptance.listed(self.folder)["tests"][0]
        self.assertNotIn("sha256", mine)
        self.assertEqual(mine.get("reopened"), "needs_fix")

    def test_the_steps_own_tests_are_there(self):
        """E45: this step's, not the next one's; the prompt says where."""
        task, phase, _ = self.start()
        self.assertTrue((self.code / "tests" / "acceptance" / "test_1.py").is_file())
        self.assertFalse((self.code / "tests" / "acceptance" / "test_2.py").exists())
        self.assertIn("tests/acceptance/test_1.py", phase.prompt(self.ctx, task))

    def test_the_setup_twice(self):
        """A shared start makes the setup run twice for one run: what lay there before the run is still known."""
        task, phase, _ = self.start()
        phase.setup(self.ctx, task)
        self.write()
        self.verdict = RED
        self.end(task, phase)
        self.assertEqual(history.output(self.code, "status", "--porcelain").decode(), "")

    def test_a_copy_and_a_fresh_start(self):
        """R042, R051: a copy of the shared start doesn't read the brief again."""
        task, phase, _ = self.start()
        self.assertIn("First read `steps\\01-02-brief.md`", phase.prompt(self.ctx, task))
        task.data.update(base={"id": "b"}, base_changes="Nothing has changed since then.")
        said = phase.prompt(self.ctx, task)
        self.assertIn("The rules for every idle run, above, still apply.", said)
        self.assertIn("Nothing has changed since then.", said)

    def test_the_hook_for_shared_starts(self):
        """R050: a shared start made under other settings isn't kept warm."""
        commands, network, deny = steps.settings(self.ctx, self.work())
        self.assertTrue(commands)
        self.assertEqual((network, deny), (lambda got: (got.network, got.deny))(self.start()[2]))
        self.assertIsNotNone(registry.hooks().base_settings)


class Ends(Base):
    def test_a_green_step(self):
        """E46, S035, B054: one commit, the tick by the program, what was noted."""
        task, phase, _ = self.start()
        before = self.head()
        self.write()
        self.assertTrue(self.end(task, phase).ok)
        self.assertEqual(self.asked[-1], 1)
        self.assertEqual(history.output(self.code, "rev-list", "--count", f"{before}..HEAD").decode().strip(), "1")
        self.assertIn("step 01", history.output(self.code, "log", "-1", "--format=%s").decode())
        self.assertEqual(history.output(self.code, "status", "--porcelain").decode(), "")
        self.assertRegex(self.progress(), r"- \[x\] 01 The store: store\.py \(about 5% of a window\) done \d{4}-\d\d-\d\d")
        self.assertIn("- [ ] 02", self.progress())
        item = self.work().item
        self.assertEqual((item["passed"], item["tested_steps"]), (4, [1]))
        self.assertIn("a.py:3: a key or secret", " ".join(item["noted"]))
        self.assertEqual(self.part().step, 2)

    def test_green_said_but_red(self):
        """E46, RECIPE 4.4: a failed try; the code and the ticks are as before, and the next try is told why."""
        task, phase, _ = self.start()
        self.write(progress=PROGRESS.replace("[ ] 01", "[x] 01"))
        self.verdict = RED
        done = self.end(task, phase)
        self.assertEqual((done.ok, done.counts), (False, True))
        self.assertFalse((self.code / "store.py").exists())
        self.assertFalse(work_store.report_path(self.folder, 1).exists())
        self.assertIn("- [ ] 01", self.progress())
        kept = [p.name for p in (self.folder / ".tries").rglob("*") if p.is_file()]
        self.assertIn("store.py", kept)
        task, phase, _ = self.start()
        said = phase.prompt(self.ctx, task)
        self.assertIn("assert 1 == 2", said)
        self.assertIn(".tries", said)

    def test_what_a_run_may_not_say(self):
        """E46: a tick, the end of the whole work and a step line are the program's."""
        task, phase, _ = self.start()
        wrong = (PROGRESS.replace("ACTIVE", "DONE").replace("[ ]", "[x]").replace("- [x] 03 Look: the shared styles (about 4% of a window)\n", "")
                 + "- the store is a list\n")
        self.write(progress=wrong)
        self.assertTrue(self.end(task, phase).ok)
        now = self.work().progress
        self.assertEqual((now.state, [(s.n, s.done) for s in now.steps]), ("ACTIVE", [(1, True), (2, False), (3, False)]))
        self.assertIn("the store is a list", self.progress())

    def test_neither_a_report_nor_a_tick(self):
        """RECIPE 19.2: with a tick the report is only missed; with neither the run didn't say it is done."""
        task, phase, _ = self.start()
        self.write(report=None)
        self.assertFalse(self.end(task, phase).ok)
        task, phase, _ = self.start()
        self.write(report=None, progress=PROGRESS.replace("[ ] 01", "[x] 01"))
        self.assertTrue(self.end(task, phase).ok)
        self.assertTrue(self.work().item["gaps"])

    def test_cut_short(self):
        """S028, RECIPE 4.4: the work stays, and the next run goes on with it; a failure after that takes all of it back."""
        task, phase, _ = self.start()
        self.write(report=None)
        self.assertFalse(self.end(task, phase, CUT).ok)
        self.assertTrue((self.code / "store.py").is_file())
        work_store.update_item(self.ctx, "tuner", "a-tuner", {"last_run": {"id": "r1", "phase": "step", "step": 1, "stop": CUT, "ok": False}})
        task, phase, _ = self.start()
        self.assertTrue((self.code / "store.py").is_file())
        self.assertIn("stopped before it finished", phase.prompt(self.ctx, task))
        files.write_text(self.code / "more.py", "x = 1\n")
        self.verdict = RED
        files.write_text(work_store.report_path(self.folder, 1), REPORT)
        self.end(task, phase)
        self.assertEqual(sorted(p.name for p in self.code.iterdir() if p.is_file()), ["README.md"])

    def test_a_power_cut(self):
        """E46: nobody settled the run, so its ticks and its DONE don't count; its work does."""
        self.start()
        self.write(progress=PROGRESS.replace("ACTIVE", "DONE").replace("[ ]", "[x]") + "- half of the store\n")
        for keep_up in build.FLOW.upkeep:
            keep_up(self.ctx)
        now = self.work().progress
        self.assertEqual((now.state, [s.done for s in now.steps]), ("ACTIVE", [False] * 3))
        self.assertIn("half of the store", self.progress())
        self.assertEqual(self.part().step, 1)
        task, phase, _ = self.start()
        self.assertTrue((self.code / "store.py").is_file())
        self.assertTrue(self.end(task, phase).ok)
        self.assertIn(b"store.py", history.output(self.code, "show", "--stat", "HEAD"))
        before = self.progress()
        for keep_up in build.FLOW.upkeep:
            keep_up(self.ctx)
        self.assertEqual(self.progress(), before)

    def test_a_step_that_has_begun_goes_first(self):
        """Rule 1: before an owed check, whose fix would take its work back; what its own brief needs comes with it."""
        names = [part.__name__ for part in build.PARTS]
        self.assertLess(names.index("begun_part"), names.index("group_part"))

        def begun():
            return steps.begun_part(self.ctx, self.ctx.config, self.work())

        self.assertIsNone(begun())
        task, phase, _ = self.start()
        self.write(report=None)
        self.end(task, phase, CUT)
        self.assertEqual((begun().phase, begun().step), ("step", 1))
        work_store.update_item(self.ctx, "tuner", "a-tuner", {"problems": {"brief-01": ["its test is wrong"]}})
        self.assertEqual(begun().phase, "brief")

    def test_a_gate_that_cant_judge(self):
        """RECIPE 4.4: the environment's fault is no try, and the work stays; no run starts while it can't."""
        task, phase, _ = self.start()
        self.write()
        self.verdict = BROKEN
        done = self.end(task, phase)
        self.assertEqual((done.ok, done.counts), (False, False))
        self.assertTrue((self.code / "store.py").is_file())
        self.assertTrue((self.folder / ".tries" / "open.json").is_file())
        with self.assertRaises(CantStart):
            self.start()
        self.verdict = GREEN
        task, phase, _ = self.start()
        self.assertTrue(self.end(task, phase).ok)
        self.assertIn(b"store.py", history.output(self.code, "show", "--stat", "HEAD"))

    def test_a_question(self):
        """N004: BLOCKED waits for the user, and the work stays."""
        task, phase, _ = self.start()
        self.write(report=None, progress=PROGRESS.replace("ACTIVE", "BLOCKED") + "\n## Question for you\nWhich key is C?\n")
        self.assertTrue(self.end(task, phase).ok)
        self.assertEqual((self.part().stage, self.part().values["question"]), ("blocked", "Which key is C?"))
        self.assertTrue((self.code / "store.py").is_file())

    def test_a_test_the_builder_calls_wrong(self):
        """RECIPE 6.3: it goes to the planner, once, and not to the user; blocking the brief can't deadlock seal_part."""
        said = PROGRESS.replace("ACTIVE", "BLOCKED") + "\n## Question for you\nFor the planner: t1.py asks for a name the brief lacks.\n"
        task, phase, _ = self.start()
        self.write(report=None, progress=said)
        done = self.end(task, phase)
        self.assertTrue(done.ok)
        self.assertEqual((self.work().progress.state, self.work().progress.question), ("ACTIVE", ""))
        mine = acceptance.listed(self.folder)["tests"][0]
        self.assertNotIn("sha256", mine)
        self.assertIn("a name the brief lacks", str(self.work().item["problems"]["brief-01"]))
        # Even if problems is cleared while reopened stays (as after a BLOCKED brief is answered), brief_part still runs
        work_store.update_item(self.ctx, "tuner", "a-tuner", {}, drop=("problems",))
        self.assertEqual(steps.begun_part(self.ctx, self.ctx.config, self.work()).phase, "brief")

    def test_preexisting_files_stay_after_a_green_step(self):
        """RECIPE 21.4, Rule 6: an untracked or ignored file that lay in code before the run isn't lost on green."""
        files.write_text(self.code / ".gitignore", ".env\n")
        history.output(self.code, "add", ".gitignore")
        history.output(self.code, "commit", "-q", "-m", "gitignore")
        files.write_text(self.code / ".env", "SECRET=keep\n")
        files.write_text(self.code / "my-notes.txt", "keep me\n")
        task, phase, _ = self.start()
        self.write()
        files.write_text(self.code / ".env", "SECRET=wiped\n")
        files.unlink(self.code / "my-notes.txt")
        self.assertTrue(self.end(task, phase).ok)
        self.assertEqual(files.read_text(self.code / ".env"), "SECRET=keep\n")
        self.assertEqual(files.read_text(self.code / "my-notes.txt"), "keep me\n")
        stat = history.output(self.code, "show", "--stat", "HEAD")
        self.assertIn(b"store.py", stat)
        self.assertNotIn(b".env", stat)
        self.assertNotIn(b"my-notes.txt", stat)

    def test_a_run_that_commits_by_itself(self):
        """Rule 6: a run's own WIP commit is folded back on cut-short (for resume/put_back) and on green (one commit)."""
        before = self.head()
        task, phase, _ = self.start()
        self.write(report=None)
        history.output(self.code, "add", "store.py")
        history.output(self.code, "commit", "-q", "-m", "wip")
        self.assertFalse(self.end(task, phase, CUT).ok)
        self.assertEqual(self.head(), before)
        self.assertTrue((self.code / "store.py").is_file())
        task, phase, _ = self.start()
        files.write_text(work_store.report_path(self.folder, 1), REPORT)
        self.verdict = RED
        self.assertFalse(self.end(task, phase).ok)
        self.assertEqual(self.head(), before)
        self.assertFalse((self.code / "store.py").exists())
        task, phase, _ = self.start()
        self.write()
        history.output(self.code, "add", "store.py")
        history.output(self.code, "commit", "-q", "-m", "wip")
        self.verdict = GREEN
        self.assertTrue(self.end(task, phase).ok)
        self.assertEqual(history.output(self.code, "rev-list", "--count", f"{before}..HEAD").decode().strip(), "1")
        self.assertIn("step 01", history.output(self.code, "log", "-1", "--format=%s").decode())


class Progress(unittest.TestCase):
    def test_what_is_taken_from_a_run(self):
        """E46: its notes and its question; an empty question is none."""
        after = PROGRESS.replace("ACTIVE", "BLOCKED").replace("[ ] 02", "[x] 02") + "- mind the tempo\n"
        got = steps.progress_after(PROGRESS, after)
        self.assertEqual(work_store.parse_progress(got).state, "ACTIVE")
        self.assertIn("mind the tempo", got)
        self.assertNotIn("[x]", got)
        got = steps.progress_after(PROGRESS, after + "\n## Question for you\nWhich?\n", done=0)
        self.assertEqual((work_store.parse_progress(got).state, work_store.parse_progress(got).question), ("BLOCKED", "Which?"))
        self.assertEqual(steps.progress_after(PROGRESS, "").count("- [ ]"), 3)
        self.assertIn("- [x] 02 The page: page.py (about 6% of a window) done 2026-12-27",
                      steps.progress_after(PROGRESS, PROGRESS, done=2, day="2026-12-27"))

    def test_ordinary_mistakes_in_progress(self):
        """Rule 5: duplicate sections, emptied file (with or without a lost-run note), extra headings, and CRLF."""
        before = PROGRESS + "- earlier user answer\n"
        # Duplicate Notes sections: both kept under one heading
        dup_notes = before + "\n## Notes for the next run\n- new note\n"
        got = steps.progress_after(before, dup_notes)
        self.assertIn("earlier user answer", got)
        self.assertIn("new note", got)
        self.assertEqual(got.count("## Notes for the next run"), 1)
        # Empty first Question section doesn't hide a second non-empty one
        dup_q = before.replace("ACTIVE", "BLOCKED") + "\n## Question for you\n\n## Question for you\nWhich key?\n"
        got = steps.progress_after(before, dup_q)
        self.assertEqual((work_store.parse_progress(got).state, work_store.parse_progress(got).question),
                         ("BLOCKED", "Which key?"))
        # Emptied file keeps before's notes; emptied + lost-run note keeps both
        self.assertIn("earlier user answer", steps.progress_after(before, ""))
        lost = steps.progress_after(before, "\n\n## Notes for the next run\n- lost run\n")
        self.assertIn("earlier user answer", lost)
        self.assertIn("lost run", lost)
        # Run's own heading drops without losing before's sections; CRLF keeps clean line endings
        crlf = before.replace("\n", "\r\n")
        got = steps.progress_after(crlf, crlf + "\r\n## Extra\r\nnoise\r\n", done=1, day="2026-12-27")
        self.assertIn("done 2026-12-27\r\n", got)
        self.assertNotIn("\r done", got)
        self.assertIn("## Needs from you", got)


class OwnTests(Base):
    def test_a_fix_isnt_held_up_by_a_step_that_goes(self):
        """Rule 7: a group fix looks at the tests of ticked steps, a step at its own as well."""
        self.start()
        ran = []

        def run(command):
            ran.append(command)
            return gates.Ran(0, "1 passed in 0.1s")

        facts = plan.plans.facts(PLAN)
        self.assertIsNone(acceptance.gate(self.ctx, self.work(), facts, run, step=0))
        self.assertEqual(ran, [])
        self.assertEqual(acceptance.gate(self.ctx, self.work(), facts, run, step=1).state, "passed")
        files.unlink(self.code / "tests" / "acceptance" / "test_1.py")
        self.assertIsNone(acceptance.gate(self.ctx, self.work(), facts, run, step=0))
        self.assertEqual(acceptance.gate(self.ctx, self.work(), facts, run).state, "failed")

    def test_the_tests_of_a_step_that_failed(self):
        """Rule 7: they went away with its code, and the fix of an earlier group is judged without them."""
        for n in (1, 2):
            self.assertEqual(acceptance.activate(self.ctx, self.work(), n), [])
        files.unlink(self.code / "tests" / "acceptance" / "test_2.py")
        files.write_text(self.folder / "PROGRESS.md", PROGRESS.replace("[ ] 01", "[x] 01"))
        got = acceptance.gate(self.ctx, self.work(), plan.plans.facts(PLAN), lambda c: gates.Ran(0, "1 passed in 0.1s"), step=0)
        self.assertEqual((got.state, got.why), ("passed", ""))


if __name__ == "__main__":
    unittest.main()
