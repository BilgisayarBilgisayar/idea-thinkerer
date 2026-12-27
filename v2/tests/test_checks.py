"""Step 115: who checks, and the plan check (`flows\\checks.py`, and the queue's part in it). v1's check cases of
`test_lab.py` (CrossCheckTests) are ported."""
import support  # noqa: F401

import unittest
from unittest import mock

from test_plan import PLAN, PROGRESS
from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import phases, queue
from thinkerer.engine.decide import Task
from thinkerer.engine.phases import RunResult
from thinkerer.engine.usage import Reading, Window
from thinkerer.flows import build, checks, plan, privacy, work_runs
from thinkerer.store import files, ideas, journal, runs, timeline
from thinkerer.store import work as work_store

NOW = support.NOW
CHECKED = "\n## Checked by Gemini (2026-12-27)\n- Nothing to change.\n"
NONE = "\n## Questions for the user\nnone\n"
MONEY = "\n## Questions for the user\n- [money] May it use a paid map? I'd say: no, the free one is enough.\n"
BRIEF = "steps/01-02-brief.md"
CUT = "wrap-up: quota"


class Base(unittest.TestCase):
    kind = "repo"               # no map and no form to give: a good plan has no problems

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
                         {"id": "a-tuner", "app": "tuner", "kind": self.kind, "created": NOW, "last_run": None})
        files.write_text(self.folder / "PLAN.md", PLAN)
        files.write_text(self.folder / "PROGRESS.md", PROGRESS)
        files.write_text(self.folder / BRIEF, "# Brief\n")
        (self.folder / "repo").mkdir()
        (self.root / "ideas").mkdir()
        ideas.add_decisions(self.ctx, [{"proposal": "a-tuner.md", "title": "Tuner", "from": "PROPOSED",
                                        "to": "APPROVED", "at": NOW, "learned": False}])
        work_runs.written(self.ctx, self.work(), "plan", "claude")

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def item(self):
        return self.work().item

    def set_item(self, **changes):
        work_store.update_item(self.ctx, "tuner", "a-tuner", changes)

    def next(self, part=checks.plan_check_part):
        return part(self.ctx, self.ctx.config, self.work())

    def start(self, part=checks.plan_check_part, player="gemini"):
        task = self.next(part)
        task.player = player
        phase = phases.REGISTRY.get(task.phase)
        phase.setup(self.ctx, task)
        return task, phase

    def end(self, task, phase, stop="finished"):
        result = RunResult(run_id="r1", stop=stop, started=NOW, ended=NOW + 9, player=task.player)
        return phase.settle(self.ctx, task, result)

    def check(self, text, *, stop="finished", part=checks.plan_check_part, name="PLAN.md"):
        task, phase = self.start(part)
        files.write_text(self.folder / name, text)
        return self.end(task, phase, stop)

    def read(self, name):
        return files.read_text(self.folder / name)


class Due(Base):
    def test_what_is_due_and_when(self):
        """G030, G036: what has a recorded writer and no check; the plan until a step is done, a brief until its first
        step is, a reopened acceptance test of an unticked step; what was never checked for good is left alone."""
        self.assertEqual(checks.due(self.work()), ("plan",))
        for key in ("brief-03", "brief-01", "acceptance-02"):
            work_runs.written(self.ctx, self.work(), key, "claude")
        self.assertEqual(checks.due(self.work()), ("plan", "brief-01", "acceptance-02", "brief-03"))
        files.write_text(self.folder / "PROGRESS.md", PROGRESS.replace("[ ] 01", "[x] 01"))
        self.assertEqual(checks.due(self.work()), ("acceptance-02", "brief-03"))
        self.set_item(unchecked=[{"key": "brief-03", "why": "x"}])
        self.assertEqual(checks.due(self.work()), ("acceptance-02",))
        self.set_item(written_by={})
        self.assertEqual(checks.due(self.work()), ())           # written before records existed: no check

    def test_a_brief_check_is_of_the_brief_that_covers_the_step(self):
        """G031, G035: at the group's first step, with the brief's name, for the cost of a check; none without a file."""
        work_runs.written(self.ctx, self.work(), "brief-01", "gemini")
        task = self.next(checks.brief_check_part)
        self.assertEqual((task.phase, task.step, task.data["brief"], task.cost),
                         ("brief_check", 1, "01-02-brief.md", self.ctx.config["costs"]["check"]))
        (self.folder / BRIEF).unlink()
        self.assertIsNone(self.next(checks.brief_check_part))

    def test_tries_used_up_plan_no_more(self):
        """G031: a check that failed max_attempts times never blocks the build, also when it crashed the last time."""
        runs.set_tries(self.ctx, "execute:a-tuner:plan_check:0", self.ctx.config["runs"]["max_attempts"])
        self.assertIsNone(self.next())
        self.assertFalse(runs.holds_up("execute:a-tuner:plan_check:0"))
        for phase in ("brief_check", "group_check", "fix_check", "final_check", "trial"):
            self.assertFalse(runs.holds_up(f"execute:a-tuner:{phase}:3"), phase)
        self.assertTrue(runs.holds_up("execute:a-tuner:plan:0"))

    def test_the_parts_are_in_the_build(self):
        """G031, B029: the check stands between the plan and what is built from it, and its questions right after it."""
        names = [part.__name__ for part in build.PARTS]
        self.assertEqual(names[:4], ["form_part", "plan_part", "plan_check_part", "questions_part"])


class Who(Base):
    def assigned(self, task):
        queue.assign_players(self.ctx, [task], self.ctx.config, None, NOW, lambda: None)
        return task.player

    def test_the_other_family(self):
        """E19, G032: Gemini checks Claude's and Claude in Antigravity's (Claude's family), Claude checks Gemini's."""
        for writer, checker in (("claude", "gemini"), ("agy_claude", "gemini"), ("gemini", "claude")):
            work_runs.written(self.ctx, self.work(), "plan", writer)
            self.assertEqual(self.assigned(self.next()), checker, writer)

    def test_a_strict_app_reaches_no_other_family(self):
        """X063, E19, G033, X046: strict turns the checks off; "skipped" with its reason, and the build goes on."""
        privacy.set_switch(self.ctx, "tuner", "strict", True)
        task = self.next()
        self.assertEqual(self.assigned(task), "skip")
        queue.skip_checks(self.ctx, [task], False)
        row = work_runs.table(self.item(), "checks")["plan"]
        self.assertEqual(row["by"], "skipped")
        self.assertIn("strict privacy", row["run"])
        self.assertIsNone(self.next())

    def test_a_spent_week_of_either_is_owed_once(self):
        """E19, G034 (changed): a spent week of the checking family leaves the check owed, never the writer's to do."""
        spent = Reading(Window(1.0, NOW + 3600), Window(99.0, NOW + 3600), NOW, "test")
        for writer in ("claude", "gemini"):
            work_runs.written(self.ctx, self.work(), "plan", writer)
            for _ in range(2):
                task = self.next()
                if task is None:                               # owed already; written again, so it is due again
                    work_runs.written(self.ctx, self.work(), "plan", writer)
                    task = self.next()
                self.assigned(task)
                with mock.patch.object(queue.quota, "quota_gate", return_value="Gemini's weekly usage is 99%"):
                    tasks, held = queue.hold_player_tasks(self.ctx, [task], self.ctx.config, NOW, False, lambda: None,
                                                          spent)
                self.assertEqual((task.player, held), ("owe", []), writer)
                who = "Claude" if writer == "gemini" else "Gemini"
                self.assertEqual(task.player_why, f"{who}'s week is used up; it is checked as soon as it can")
                keep, skipped = queue.skip_checks(self.ctx, tasks, False)
                self.assertEqual((keep, skipped), ([], [task]))
                self.assertIn("check owed", queue.skip_note(task))
            self.assertEqual([row["key"] for row in work_runs.rows(self.item(), "owed")], ["plan"])
            self.assertEqual(work_runs.table(self.item(), "checks")["plan"]["by"], "owed")

    def test_claudes_check_runs_while_its_week_has_room(self):
        """E19: below the weekly ceiling Claude's check goes on."""
        work_runs.written(self.ctx, self.work(), "plan", "gemini")
        task = self.next()
        self.assigned(task)
        room = Reading(Window(1.0, NOW + 3600), Window(50.0, NOW + 3600), NOW, "test")
        tasks, _ = queue.hold_player_tasks(self.ctx, [task], self.ctx.config, NOW, False, lambda: None, room)
        self.assertEqual((tasks, task.player), ([task], "claude"))

    def test_a_skip_takes_the_owed_row_away(self):
        """G033: an owed check that is later skipped is owed no more; a dry run records nothing."""
        self.set_item(owed=[{"key": "plan", "at": NOW, "why": "x"}, {"key": "brief-01", "at": NOW, "why": "y"}])
        task = Task("execute", "c", 3.0, app="tuner", work="a-tuner", phase="plan_check", player="skip")
        queue.skip_checks(self.ctx, [task], True)
        self.assertEqual(len(work_runs.rows(self.item(), "owed")), 2)
        queue.skip_checks(self.ctx, [task], False)
        self.assertEqual([row["key"] for row in work_runs.rows(self.item(), "owed")], ["brief-01"])


class Settling(Base):
    def test_a_finished_check_is_recorded(self):
        """G035, G031: one more "## Checked by" than before; the checker is recorded and the files are committed."""
        work_store.update_item(self.ctx, "tuner", "a-tuner", {"owed": [{"key": "plan", "at": NOW, "why": "x"}]})
        done = self.check(PLAN + CHECKED + NONE)
        self.assertEqual((done.ok, done.kept), (True, ("PLAN.md", "PROGRESS.md")))
        self.assertEqual(work_runs.table(self.item(), "checks")["plan"], {"at": NOW, "by": "gemini", "run": "r1"})
        self.assertEqual(work_runs.rows(self.item(), "owed"), [])
        self.assertIsNone(self.next())
        self.assertIn("Checked by Gemini", checks.tag(self.read("PLAN.md")))
        self.assertIsNone(checks.tag(PLAN))

    def test_an_unfinished_check_is_put_back(self):
        """G035: cut short or without its section, the plan and the steps are what they were; then it is planned again."""
        for text, stop in ((PLAN + CHECKED + NONE, CUT), (PLAN + "\nchanged\n", "finished")):
            task, phase = self.start()
            files.write_text(self.folder / "PLAN.md", text)
            files.write_text(self.folder / "PROGRESS.md", PROGRESS.replace("The store", "Another"))
            self.assertFalse(self.end(task, phase, stop).ok, stop)
            self.assertEqual(self.read("PLAN.md"), PLAN)
            self.assertEqual(self.read("PROGRESS.md").partition("## Notes")[0], PROGRESS.partition("## Notes")[0])
            self.assertEqual(work_runs.table(self.item(), "checks"), {})
            self.assertIsNotNone(self.next())
        self.assertIn("was stopped (wrap-up: quota) during plan check", self.read("PROGRESS.md"))

    def test_a_check_that_breaks_the_plans_form_is_put_back(self):
        """G035: the form a program reads must still hold after a check."""
        done = self.check(PLAN.replace("## Promises", "## Wishes") + CHECKED + NONE)
        self.assertFalse(done.ok)
        self.assertIn("broke the plan's form", done.note)
        self.assertEqual(self.read("PLAN.md"), PLAN)

    def test_a_plan_with_problems_may_keep_them_but_not_get_more(self):
        """G035: a plan from v1 that lacks something counts when the check adds nothing wrong."""
        old = PLAN.replace("- Keys: none\n", "")
        files.write_text(self.folder / "PLAN.md", old)
        self.assertFalse(self.check(old.replace("## Promises", "## Wishes") + CHECKED + NONE).ok)
        self.assertEqual(self.read("PLAN.md"), old)
        self.assertTrue(self.check(old + CHECKED + NONE).ok)

    def test_the_last_try_leaves_it_unchecked_once(self):
        """G031: after the last try it is named as unchecked and holds nothing up; a run cut by quota counts as none."""
        key = "execute:a-tuner:plan_check:0"
        runs.set_tries(self.ctx, key, self.ctx.config["runs"]["max_attempts"] - 1)
        self.set_item(owed=[{"key": "plan", "at": NOW, "why": "x"}])
        self.check(PLAN, stop=CUT)
        self.assertEqual(work_runs.rows(self.item(), "unchecked"), [])
        for _ in range(2):
            task, phase = self.start() if self.next() else (None, None)
            if task:
                self.end(task, phase)
        self.assertEqual([row["key"] for row in work_runs.rows(self.item(), "unchecked")], ["plan"])
        self.assertEqual(work_runs.rows(self.item(), "owed"), [])
        self.assertIsNone(self.next())

    def test_a_brief_check_fixes_the_brief_and_is_recorded(self):
        """G035, G036: it may write that brief alone; unfinished, the brief is what it was."""
        work_runs.written(self.ctx, self.work(), "brief-01", "claude")
        task, phase = self.start(checks.brief_check_part)
        self.assertEqual(phase.writable(self.ctx, task), [str(self.folder / "steps" / "01-02-brief.md")])
        files.write_text(self.folder / BRIEF, "# Brief, half\n")
        self.assertFalse(self.end(task, phase, CUT).ok)
        self.assertEqual(self.read(BRIEF), "# Brief\n")
        self.assertTrue(self.check("# Brief\n" + CHECKED + NONE, part=checks.brief_check_part, name=BRIEF).ok)
        self.assertEqual(work_runs.table(self.item(), "checks")["brief-01"]["by"], "gemini")
        self.assertIsNone(self.next(checks.brief_check_part))


class Prompts(Base):
    def prompt(self, part=checks.plan_check_part, player="gemini"):
        task, phase = self.start(part, player)
        return phase.prompt(self.ctx, task)

    def test_a_plan_checks_prompt(self):
        """G035, E87, E89: the writer, the heading it asks for, the questions, what a must is, E85 and the plan's form."""
        text = self.prompt()
        for part in ("check the plan Claude wrote", "## Checked by Gemini (", "## Questions for the user",
                     "[money]", checks.WEIGHT, "tried out or quoted", "**Makes:**", "**Needs:**", "Promises",
                     "keeping the numbering", "PROGRESS.md"):
            self.assertIn(part, text)
        for part in ("lab\\", "{{", "A program found these"):
            self.assertNotIn(part, text)
        for part in ("ordinary use", "other people will use the app too", "A guard can be the mistake", "data of a strict app leaves the PC"):
            self.assertIn(part, checks.WEIGHT)

    def test_what_is_wrong_in_the_plan_is_listed(self):
        """G035: what a program found is in the prompt, for the check to fix."""
        files.write_text(self.folder / "PLAN.md", PLAN.replace("- Keys: none\n", ""))
        text = self.prompt()
        self.assertIn("A program found these", text)
        self.assertIn("no keys line", text.partition("A program found these")[2])

    def test_a_brief_checks_prompt(self):
        """G035: the brief, what it builds on, its own writer."""
        work_runs.written(self.ctx, self.work(), "brief-01", "gemini")
        (self.folder / "repo" / ".claude_audits").mkdir()
        text = self.prompt(checks.brief_check_part, "claude")
        for part in ("check the brief Gemini wrote", "steps\\01-02-brief.md", "GUIDE.md", "AUDIT_INDEX.md",
                     "## Checked by Claude ("):
            self.assertIn(part, text)
        self.assertNotIn("**Makes:**", text)

    def test_no_prompt_holds_another_apps_notes(self):
        """G019, G020, G021, G022, G037, G038, G039, G040, X044, X045: no card, no council and no review of its own; an
        old work's review is left alone, and only this work's folder is read."""
        files.write_text(self.root / "projects" / "other" / "proposals" / "b.md",
                         "# B\nStatus: APPROVED\n\n## Your notes\nSECRET-NOTE\n")
        files.write_text(self.folder / "GEMINI-REVIEW.md", "SECRET-REVIEW")
        self.set_item(council={"state": "done"})
        task, phase = self.start()
        spec = phases.build_spec(self.ctx, phase, task, failures=0)
        self.assertEqual(spec.add_dirs, [])
        self.assertNotIn("SECRET", spec.prompt)
        self.assertEqual(spec.writable, [str(self.folder / "PLAN.md"), str(self.folder / "PROGRESS.md")])
        self.assertNotIn("Bash", spec.tools)
        self.assertIn("put back", spec.wrap_up_message)


class Asking(unittest.TestCase):
    def test_the_last_section_of_questions(self):
        """E87: the last one counts, whatever stands after it; wrapped lines belong to their question."""
        text = (MONEY + CHECKED + "\n## Questions for the user\n\n- **[Privacy]** Send the\n  names out? "
                "I’d say: no.\n\n## Notes\n- x\n")
        self.assertEqual(checks.asked(text), [checks.Asked("privacy", "Send the names out?", "no.")])
        self.assertEqual(checks.asked("## Questions for the user\n- [deleting] Drop the old file?\n"),
                         [checks.Asked("deleting", "Drop the old file?", "")])

    def test_none_and_nothing(self):
        """E87: none is an empty list; no section, or one only in a code fence, is None."""
        for said in ("none", "- none.", "`none`", "None: nothing is yours to decide."):
            self.assertEqual(checks.asked(f"## Questions for the user\n{said}\n"), [], said)
        self.assertIsNone(checks.asked("# x\n"))
        self.assertIsNone(checks.asked("```\n## Questions for the user\nnone\n```\n"))


class Waiting(Base):
    def ask(self, text=MONEY):
        checks.take_questions(self.ctx, self.work(), "plan", text, "r1")

    def test_questions_and_gaps(self):
        """E87: each gets an id counted over the whole work; a kind that isn't the user's, a line that can't be read and
        more than seven are gaps; a question asked before isn't asked again."""
        many = "## Questions for the user\n" + "".join(f"- [feature] Add {n}? I'd say: no.\n" for n in range(9))
        self.ask(MONEY + "- [colour] Red? I'd say: yes.\nand more\n\nsomething else\n")
        self.ask(MONEY)
        self.ask(many)
        checks.take_questions(self.ctx, self.work(), "brief-01", "# x\n", "r2")
        got = checks.open_questions(self.work())
        self.assertEqual([q["id"] for q in got], ["plan-1"] + [f"plan-{n}" for n in range(2, 9)])
        self.assertEqual(got[0]["check"], "plan")
        said = [(g["where"], g["what"]) for g in work_runs.rows(self.item(), "gaps")]
        self.assertEqual(sorted(where for where, _ in said), ["brief-01", "plan", "plan", "plan"])
        self.assertTrue(any("Red" in what for _, what in said))
        self.assertTrue(any("2 more" in what for _, what in said))
        self.assertTrue(any("no \"## Questions for the user\"" in what for _, what in said))

    def test_it_waits_as_asks_with_the_checks_name(self):
        """E87: the stage names the check, the question and the advice, and holds the work's slot."""
        for check, what in (("plan", "plan"), ("brief-01", "brief"), ("acceptance-02", "brief"),
                            ("group-01", "group check"), ("fix-01", "group check"), ("guide", "guide book")):
            self.set_item(questions=[{"id": "x-1", "check": check, "kind": "money", "text": "Q?", "advice": "A.",
                                      "at": NOW, "answered": None}])
            got = self.next(checks.questions_part)
            self.assertEqual((got.stage, dict(got.values), got.since),
                             ("asks", {"what": what, "question": "Q?", "advice": "A."}, NOW), check)
        checks.checked(self.ctx, self.work(), "plan", "gemini", "r0")          # the plan's check comes first
        thing = next(iter(build.FLOW.things(self.ctx)))
        self.assertEqual(build.FLOW.stage(self.ctx, thing).ask,
                         "The check of Tuner's guide book asks: Q? Advised: A.")

    def test_the_answer(self):
        """E87: one action: the question, the notes, the conversation; it can be taken back."""
        self.ask()
        key = checks.open_questions(self.work())[0]["id"]
        for said in ("", "  ", "x" * 2001):
            with self.assertRaises(work_store.WorkError):
                checks.answer(self.ctx, "tuner", "a-tuner", key, said)
        with self.assertRaisesRegex(work_store.WorkError, "isn't there"):
            checks.answer(self.ctx, "tuner", "a-tuner", "plan-9", "yes")
        with self.assertRaises(work_store.WorkError):
            checks.answer(self.ctx, "tuner", "no-such", key, "yes")
        self.assertEqual(journal.actions(self.ctx), [])
        checks.answer(self.ctx, "tuner", "a-tuner", key, "What you advise,\nthe free one.")
        self.assertEqual(checks.open_questions(self.work()), [])
        self.assertIn("The user, on May it use a paid map?: What you advise, the free one.", self.read("PROGRESS.md"))
        said = [e for e in timeline.read(self.ctx, app="tuner") if e.get("who") == "you"]
        self.assertEqual((said[-1]["kind"], journal.actions(self.ctx)[0].kind), ("answer", "answer"))
        self.assertIn("the free one.", said[-1]["text"])
        with self.assertRaisesRegex(work_store.WorkError, "has its answer already"):
            checks.answer(self.ctx, "tuner", "a-tuner", key, "no")
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.assertEqual([q["id"] for q in checks.open_questions(self.work())], [key])
        self.assertNotIn("the free one.", self.read("PROGRESS.md"))


class TheFormOfAPlanCheck(Base):
    def test_problems_are_asked_before_the_run_and_after(self):
        """G035: a new problem is what counts, whatever was wrong before."""
        task, phase = self.start()
        with mock.patch.object(plan, "problems", return_value=["a new one"]):
            files.write_text(self.folder / "PLAN.md", PLAN + CHECKED + NONE)
            done = self.end(task, phase)
        self.assertEqual((done.ok, done.note), (False, "it broke the plan's form: a new one"))


if __name__ == "__main__":
    unittest.main()
