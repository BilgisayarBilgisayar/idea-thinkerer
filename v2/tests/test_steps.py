"""Step 45: a step of an app is built (`flows\\steps.py`), beside the planner's acceptance tests, whose app of three steps
these use. Git is real; `gates.run_all` is replaced, and nothing starts Ubuntu or the emulator."""
import support  # noqa: F401

import unittest
from unittest import mock

from acceptance.test_step45 import BROKEN, CUT, GREEN, PLAN, PROGRESS, RED, REPORT, Base

from thinkerer.engine import phases
from thinkerer.flows import acceptance, approval, briefs, build, gates, group_checks, plan, registry, steps, work_runs
from thinkerer.store import files, history, runs
from thinkerer.store import work as work_store

RUNAWAY = runs.RUNAWAY + " the same command again"


class Case(Base):
    def item(self):
        return self.work().item

    def set_item(self, **changes):
        work_store.update_item(self.ctx, "tuner", "a-tuner", changes)

    def rules(self, **values):
        files.write_json(self.records / "rules.json", {"rules": values, "history": []})

    def forms(self, *chosen):
        files.write_json(self.folder / "form.json", {"chosen": list(chosen)})

    def exclude(self):
        return (files.read_text(self.code / ".git" / "info" / "exclude") or "").splitlines()


class Next(Case):
    def test_a_step_without_a_cost(self):
        """B035: its cost is `[costs] step` when its line names none."""
        files.write_text(self.folder / "PROGRESS.md", PROGRESS.replace(" (about 5% of a window)", ""))
        self.assertEqual(self.part().cost, self.ctx.config["costs"]["step"])

    def test_the_groups_effort_is_its_briefs(self):
        """R053: a group that asks for its own brief effort gets it for that group's brief run."""
        files.write_text(self.folder / "PLAN.md", PLAN.replace("Steps 01–02: one small area",
                                                              "Steps 01–02: one small area (effort: medium)"))
        files.unlink(work_store.brief_path(self.folder, 1, 2))
        task = briefs.brief_part(self.ctx, self.ctx.config, self.work())
        self.assertEqual((task.phase, task.data["effort"]), ("brief", "medium"))

    def test_it_waits_with_what_the_last_try_failed_on(self):
        """Rule 1: the tries used up: the step's name and the first line of its problems."""
        self.set_item(problems={"step-01": ["tests: 1 failed\nE   assert 1 == 2"]})
        runs.set_tries(self.ctx, "execute:a-tuner:step:1", self.ctx.config["runs"]["max_attempts"])
        self.assertEqual(self.part().values["what"], "step 01 (The store) (tests: 1 failed)")

    def test_an_owed_check_doesnt_take_a_begun_step_back(self):
        """Rule 1: the fix of an earlier group, due now, waits for the step that has begun."""
        files.write_text(self.folder / "PLAN.md", PLAN.replace("- Steps 01–02: one small area\n- Step 03: the look",
                                                              "- Step 01: the store\n- Steps 02–03: the page"))
        files.unlink(work_store.brief_path(self.folder, 1, 2))
        files.write_text(work_store.brief_path(self.folder, 1, 1), "# Brief\n")
        files.write_text(work_store.brief_path(self.folder, 2, 3), "# Brief\n")
        files.write_text(self.folder / "PROGRESS.md", PROGRESS.replace("[ ] 01", "[x] 01"))
        files.write_text(self.folder / "GUIDE.md", "# Guide\n")
        files.write_json(self.folder / ".guide" / "state.json", {"approved": True})
        task = self.part()
        task.player, task.data["ubuntu"] = "claude", True
        self.set_item(family={"02": "claude"}, checks={"brief-02": {"at": support.NOW, "by": "gemini"}})
        phases.REGISTRY.get("step").setup(self.ctx, task)
        files.write_text(self.folder / "steps" / "01-check.md", "### M1 (must): a.py:1: it loses notes\n\n"
                         "## What I didn't read\nnothing\n\n## Questions for the user\nnone\n")
        self.set_item(checks={"brief-02": {"at": support.NOW, "by": "gemini"},
                              "group-01": {"at": support.NOW, "by": "gemini"}})
        owed = group_checks.group_part(self.ctx, self.ctx.config, self.work())
        self.assertEqual(owed.phase, "group_fix")
        got = next(g for part in build.PARTS if (g := part(self.ctx, self.ctx.config, self.work())) is not None)
        self.assertEqual((got.phase, got.step), ("step", 2))


class Setup(Case):
    def test_a_page(self):
        """B016: a page's step: no env file, no emulator, none in its prompt."""
        task, phase, ready = self.start()
        self.assertEqual((ready.env_file, ready.emulator), ("", False))
        self.assertNotIn("emulator", phase.prompt(self.ctx, task))
        self.assertNotIn("bin/", self.exclude())            # B012: a page keeps its bin\ in its history

    def test_an_android_app(self):
        """B017: its env file, the emulator, localhost, and the build outputs out of the history (B012)."""
        self.forms("android")
        task, phase, ready = self.start()
        self.assertTrue(ready.env_file.endswith(".build-env/env.sh"), ready.env_file)
        self.assertTrue(ready.emulator)
        self.assertIn("localhost", ready.network["allowedDomains"])
        self.assertIn("emulator-ready", phase.prompt(self.ctx, task))
        self.assertIn("*.apk", self.exclude())
        phase.setup(self.ctx, task)
        self.assertEqual(self.exclude().count("*.apk"), 1)
        self.assertEqual(steps.settings(self.ctx, self.work()), (True, ready.network, ready.deny))

    def test_a_windows_program(self):
        """B018: its env file and NuGet, but no localhost and no emulator."""
        self.forms("windows")
        _, _, ready = self.start()
        self.assertTrue(ready.env_file)
        self.assertEqual((ready.emulator, "localhost" in ready.network["allowedDomains"]), (False, False))
        self.assertTrue([host for host in ready.network["allowedDomains"] if "nuget" in host])
        self.assertIn("bin/", self.exclude())

    def test_no_commands_no_builds(self):
        """B019, B031, R052: with commands off there is no shell, env file or emulator, and the report says it ran
        nothing."""
        self.forms("android")
        self.rules(commands=False)
        task, phase, ready = self.start()
        self.assertEqual((ready.shell, ready.ubuntu, ready.env_file, ready.emulator), (False, False, "", False))
        said = phase.prompt(self.ctx, task)
        self.assertIn("You have no shell", said)
        self.assertIn(steps.REPORT_UNRUN, said)
        self.assertEqual(steps.settings(self.ctx, self.work()), (False, {}, ready.deny))

    def test_the_report_of_a_run_with_commands(self):
        """R051: what ran and what came out; the program ticks the step, and the report's sections are named."""
        task, phase, _ = self.start()
        said = phase.prompt(self.ctx, task)
        self.assertIn(steps.REPORT_RAN, said)
        for section in ("Built", "Calls I made", "Doubts", "Caught before green", "Not tested", "Ideas this opened",
                        "Left undone", "Tools"):
            self.assertIn(f"`## {section}`", said)
        self.assertNotIn("tick the step's box", said)

    def test_a_retry_starts_fresh(self):
        """R042: the prompt of a run that is no copy of a shared start says to read the brief first."""
        task, phase, _ = self.start()
        self.write()
        self.verdict = RED
        self.end(task, phase)
        task, phase, _ = self.start()
        self.assertIn("First read `steps\\01-02-brief.md`", phase.prompt(self.ctx, task))

    def test_the_blocks_the_plan_names(self):
        """Rule 3: their files are copied for the run, which gets their prompts."""
        files.write_text(self.folder / "PLAN.md", PLAN + "\n## Blocks\n- phone-sync: the two keep each other's notes\n")
        task, phase, _ = self.start()
        self.assertTrue((self.folder / "blocks" / "phone-sync" / "prompt.md").is_file())
        self.assertIn(plan.blocks_text(self.ctx, self.work()), phase.prompt(self.ctx, task))

    def test_the_audits(self):
        """Rule 9: a code folder with audits has the run keep them current."""
        task, phase, _ = self.start()
        self.assertNotIn("Keep the audits current", phase.prompt(self.ctx, task))
        files.write_text(self.code / ".claude_audits" / "AUDIT_INDEX.md", "x\n")
        self.assertIn("Keep the audits current", phase.prompt(self.ctx, task))

    def test_only_the_last_run_of_this_step_was_cut_short(self):
        """S028: the prompt says to check the files only when this step's last run didn't finish."""
        self.set_item(last_run={"id": "r0", "phase": "brief", "step": 1, "stop": CUT, "ok": False})
        task, phase, _ = self.start()
        self.assertNotIn("stopped before it finished", phase.prompt(self.ctx, task))

    def test_the_gates_are_asked_once_for_a_shared_start(self):
        """Rule 3: the setup runs twice for one run, and the whole suite doesn't."""
        self.set_item(gates_broken=True)
        task, phase, _ = self.start()
        phase.setup(self.ctx, task)
        self.assertEqual(self.asked, [None])

    def test_a_clash_before_the_run_leaves_nothing_begun(self):
        """Rule 3: nothing of a run is there, so the step hasn't begun, and the user's file stays."""
        files.write_text(self.code / "tests" / "acceptance" / "test_1.py", "# mine\n")
        with self.assertRaises(phases.CantStart):
            self.start()
        self.assertIsNone(steps.begun_part(self.ctx, self.ctx.config, self.work()))
        self.assertFalse((self.folder / ".tries" / "open.json").exists())
        self.assertEqual(files.read_text(self.code / "tests" / "acceptance" / "test_1.py"), "# mine\n")


class Ends(Case):
    def fail(self, stop="finished", verdict=RED):
        task, phase, _ = self.start()
        self.write()
        self.verdict = verdict
        return self.end(task, phase, stop)

    def test_what_lands_in_tries(self):
        """E46, RECIPE 4.4: the patch, the run's files, its report and the gates' output, and the problems name the
        folder."""
        task, phase, _ = self.start()
        self.write()
        files.write_text(self.code / "README.md", "changed\n")
        self.verdict = RED
        self.end(task, phase)
        kept = self.folder / ".tries" / "step-01-r1"
        self.assertIn("changed", files.read_text(kept / "changes.patch"))
        self.assertEqual(files.read_text(kept / "new" / "store.py"), "notes = []\n")
        self.assertEqual(files.read_text(kept / "report.md"), REPORT)
        self.assertIn("assert 1 == 2", files.read_text(kept / "checks.txt"))
        self.assertIn(".tries\\step-01-r1", self.item()["problems"]["step-01"][-1])
        self.assertEqual(files.read_text(self.code / "README.md"), "Tuner\n")

    def test_a_stop_that_counts_as_a_try(self):
        """Rule 6: a runaway is a failed try: put back, and PROGRESS.md as before, its question too."""
        task, phase, _ = self.start()
        self.write(progress=PROGRESS.replace("ACTIVE", "BLOCKED") + "\n## Question for you\nWhich?\n")
        done = self.end(task, phase, RUNAWAY)
        self.assertEqual((done.ok, done.counts), (False, True))
        self.assertFalse((self.code / "store.py").exists())
        self.assertNotIn("Which?", self.progress())
        self.assertEqual(self.asked, [])

    def test_a_broken_gate_after_the_gates_could(self):
        """Rule 6: they could judge right before the run, so what broke is the run's doing."""
        self.set_item(gates_broken=True)
        task, phase, _ = self.start()
        self.write()
        self.verdict = BROKEN
        done = self.end(task, phase)
        self.assertEqual((done.ok, done.counts), (False, True))
        self.assertFalse((self.code / "store.py").exists())

    def test_gates_that_raise_cant_judge(self):
        """Rule 6: no try, the work stays, and `gates_broken` is noted for the next setup."""
        task, phase, _ = self.start()
        self.write()
        with mock.patch.object(gates, "run_all", side_effect=OSError("x")):
            done = self.end(task, phase)
        self.assertEqual((done.ok, done.counts), (False, False))
        self.assertTrue((self.code / "store.py").is_file())
        self.assertTrue(self.item()["gates_broken"])
        self.assertIn("couldn't run", self.item()["problems"]["step-01"][0])

    def test_a_green_step_clears_what_failed(self):
        """Rule 6, B054: `problems` of the step go; a run that ran no command tested nothing."""
        self.fail()
        task, phase, _ = self.start()
        self.write()
        self.verdict = GREEN
        result = phases.RunResult(run_id="r2", stop="finished", started=support.NOW, ended=support.NOW + 9,
                                  ubuntu=True, commands=[])
        self.assertTrue(phase.settle(self.ctx, task, result).ok)
        self.assertNotIn("problems", self.item())
        self.assertNotIn("tested_steps", self.item())
        self.assertNotIn("gaps", self.item())

    def test_packages_never_reach_the_history(self):
        """B032: installed packages of a code folder as the approval makes it stay out of the step's commit."""
        files.write_text(self.code / ".git" / "info" / "exclude", "\n".join(approval.PACKAGE_EXCLUDES) + "\n")
        task, phase, _ = self.start()
        self.write()
        files.write_text(self.code / ".venv" / "lib.py", "x = 1\n")
        self.assertTrue(self.end(task, phase).ok)
        self.assertNotIn(b".venv", history.output(self.code, "show", "--stat", "HEAD"))
        self.assertTrue((self.code / ".venv" / "lib.py").is_file())

    def test_what_a_build_made_stays(self):
        """RECIPE 21.5: a build output of an earlier step that the run made again isn't put back as it was."""
        self.forms("android")
        files.write_text(self.code / ".git" / "info" / "exclude", "*.apk\nbuild/\n")
        files.write_text(self.code / "out.apk", "old")
        files.write_text(self.code / "build" / "x.txt", "old")
        task, phase, _ = self.start()
        self.write()
        files.write_text(self.code / "out.apk", "new")
        files.write_text(self.code / "build" / "x.txt", "new")
        self.assertTrue(self.end(task, phase).ok)
        self.assertEqual([files.read_text(self.code / n) for n in ("out.apk", "build/x.txt")], ["new", "new"])

    def test_a_second_for_the_planner_is_the_users(self):
        """Rule 8: the tests of a step are taken back once; after that the user is asked."""
        said = PROGRESS.replace("ACTIVE", "BLOCKED") + "\n## Question for you\n**For the planner:** t1.py is wrong.\n"
        task, phase, _ = self.start()
        self.write(report=None, progress=said)
        self.end(task, phase)
        data = files.read_json(self.tests / "MANIFEST.json", {})
        for test in data["tests"]:                      # the planner's fix is in and sealed again
            test.pop("reopened", None)
            test["sha256"] = acceptance.digest(self.tests / test["file"])
        files.write_json(self.tests / "MANIFEST.json", data)
        task, phase, _ = self.start()
        self.write(report=None, progress=said)
        self.assertTrue(self.end(task, phase).ok)
        self.assertEqual(self.part().stage, "blocked")
        self.assertIn("t1.py is wrong", self.part().values["question"])

    def test_a_cut_run_may_ask(self):
        """Rule 6: a question of a run that was cut short waits for the user, and its work stays."""
        task, phase, _ = self.start()
        self.write(report=None, progress=PROGRESS.replace("ACTIVE", "BLOCKED") + "\n## Question for you\nWhich?\n")
        self.assertFalse(self.end(task, phase, CUT).ok)
        self.assertEqual(self.part().stage, "blocked")
        self.assertTrue((self.code / "store.py").is_file())

    def test_a_busy_lock_leaves_it_to_the_next_pass(self):
        """Rule 5: the run's ticks don't count; the upkeep of a later pass takes its notes."""
        task, phase, _ = self.start()
        self.write(progress=PROGRESS.replace("[ ]", "[x]") + "- half\n")
        with support.journal_held(self.ctx):
            self.assertEqual(self.end(task, phase), phases.Settled(False, registry.BUSY, counts=False))
            steps.upkeep(self.ctx)
        self.assertTrue((self.folder / ".tries" / "progress.md").is_file())
        steps.upkeep(self.ctx)
        self.assertNotIn("[x]", self.progress())
        self.assertIn("- half", self.progress())

    def test_a_group_fix_looks_at_the_ticked_steps(self):
        """Rule 7: a fix asks the gates with step 0."""
        self.assertEqual(group_checks._gate(self.ctx, self.work(), None)[0], "")
        self.assertEqual(self.asked, [0])

    def test_the_parts_and_the_modules(self):
        """Rule 1: the begun step before the group check, the step before the report alone; `steps` is no flow."""
        names = [part.__name__ for part in build.PARTS]
        self.assertEqual((names[names.index("group_part") - 1], names[-2]), ("begun_part", "step_part"))
        self.assertIn(steps.upkeep, build.FLOW.upkeep)
        self.assertIn("steps", registry.NOT_FLOWS)
        self.assertEqual(phases.REGISTRY.get("step").tries_key, work_runs.tries_key)


if __name__ == "__main__":
    unittest.main()
