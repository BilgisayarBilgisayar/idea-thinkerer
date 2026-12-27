"""Step 118: the group check and its fix (`flows\\group_checks.py`, and the queue's and the pass's part in it). The shapes
of the parsing tests are those of this repository's own G5 checks, with made-up names."""
import support  # noqa: F401

import argparse
import os
import shutil
import unittest
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import phases, queue, trigger
from thinkerer.engine.decide import Task
from thinkerer.engine.phases import RunResult
from thinkerer.engine.usage import Reading, Window
from thinkerer.flows import build, checks, gates, group_checks, putback, reads, work_runs
from thinkerer.store import files, history, ideas, runs, timeline
from thinkerer.store import work as work_store

NOW = support.NOW
CUT = "wrap-up: quota"
NAME = "steps/01-02-check.md"

G5 = """# Group check: the store

## Scope and summary
- **Summary:** 2 must, 2 should, 1 nit.

## Findings

### Must

- **M1 [safety] (Step 05) — `flows\\shop.py:12-14` (`save`):** A second save writes over the first.
  - *Why:* the name has no number.
- **M2 (`safety`) — Step 06 (`flows\\list.py:40`): a link is followed**

### Should

- **S1 (Step 05) — `flows\\shop.py:80`:** no test for an empty list.

### M3. Saving a long note loses its end

- **S2 [safety] (Step 06) — `flows\\list.py:9` (`add`):** the name is shown.

### Nit

- **N1 (Step 05) — `flows\\shop.py:3`:** a name.

## Rulings on doubts
- *`a doubt`* accepted.

## Questions for the user

none

## Claude's answers (2026-12-26)

By the fixer. M1 and M2 are **fixed**.

### M1: fixed
- **What changed:** each save gets a number.
- **Tests** (`test_shop.py`): `test_two_saves_keep_both`.

### S1: fixed, with tests only
- **Tests:** `test_an_empty_list`.

### N1: not changed
"""

FIXCHECK = """
## Fix check by Gemini (2026-12-27)

| Finding | Ruling | Why |
|---|---|---|
| **M1** (`safety`, `shop.py`) | **Accept** | Seen. |
| **M2** (`safety`, `list.py`) | **Insist** | A junction still gets through. |

### NF1 (`safety`) — `flows/shop.py:20`: the number can repeat
### NF2 (should): flows/shop.py:30: a slow loop
### NF3 (nit): flows/shop.py:31: a name
"""


class Parsing(unittest.TestCase):
    def test_the_forms_of_our_own_checks(self):
        """RECIPE 7.1: the bullets, headings and brackets of the G5 checks, and the letter of an id for its weight."""
        got = group_checks.findings(G5.replace("### M3. Saving", "- **M3. Saving"))
        self.assertEqual([(f.id, f.weight, f.safety) for f in got],
                         [("M1", "must", True), ("M2", "must", True), ("S1", "should", False), ("M3", "must", False),
                          ("S2", "should", True), ("N1", "nit", False)])
        self.assertEqual(got[0].where, "flows\\shop.py:12-14")
        self.assertIn("the name has no number", got[0].text)

    def test_headings_alone_when_there_are_any(self):
        """A bullet in a finding's case that names another finding is no finding of its own."""
        text = ("### M1 (must): a.py:1: x\n- M2 does the same elsewhere\n## What I didn't read\nnothing\n")
        self.assertEqual([f.id for f in group_checks.findings(text)], ["M1"])

    def test_two_findings_with_one_id(self):
        text = "### M1 (must): a.py:1: x\n### M1 (must): a.py:2: y\n## Questions for the user\nnone\n"
        self.assertEqual([f.id for f in group_checks.findings(text)], ["M1", "M1b"])

    def test_not_a_check(self):
        """A file with findings and neither heading isn't finished; nor one with headings and nothing to say."""
        self.assertIsNone(group_checks.findings("### M1 (must): a.py:1: x\n"))
        self.assertIsNone(group_checks.findings("## What I didn't read\nnothing\n"))

    def test_the_answers_of_our_own_checks(self):
        got = group_checks.answers(G5)
        self.assertEqual([(a.id, a.how) for a in got], [("M1", "fixed"), ("S1", "fixed")])
        self.assertIn("test_two_saves_keep_both", got[0].text)

    def test_a_title_that_says_fixed_is_no_answer(self):
        self.assertEqual(group_checks.answers("### S2 (should): fixed width columns\n"), [])

    def test_a_table_of_rulings_and_new_findings(self):
        """E51, RECIPE 7.4: what it insists on keeps its weight; a nit of the fix is left to the list."""
        got = group_checks.insisted(G5 + FIXCHECK)
        self.assertEqual([(f.id, f.weight, f.safety) for f in got],
                         [("M2", "must", True), ("NF1", "must", True), ("NF2", "should", False)])

    def test_what_it_didnt_read(self):
        self.assertEqual(group_checks.unread("## What I didn't read\n- Nothing; I read it all.\n"), "")
        self.assertEqual(group_checks.unread("## What I didn't read\nnone\n## Questions for the user\nnone\n"), "")
        self.assertIn("web", group_checks.unread("## What I didn't read\n- the web part\n"))


class Base(unittest.TestCase):
    """A work of three steps in two groups, the first built; its code folder has git."""
    kind = "repo"

    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.records = self.root / "projects" / "tuner"
        self.folder = self.records / "work" / "a-tuner"
        self.code = self.folder / "repo"
        files.write_json(self.records / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here"})
        files.write_text(self.records / "proposals" / "a-tuner.md",
                         "# Tuner\nStatus: APPROVED\nPriority:\n\n## What it is\nx\n")
        files.write_text(self.folder / "PROPOSAL.md", "# Tuner\n\n## What it is\nx\n")
        files.write_json(self.folder / "item.json", {"id": "a-tuner", "app": "tuner", "kind": self.kind, "created": NOW,
                                                     "last_run": None, "family": {"01": "claude"}})
        self.plan("- Steps 01–02: a\n- Step 03: b\n")
        files.write_text(work_store.brief_path(self.folder, 1, 2), "# Brief\nRecipe 1.6\n")
        for n in (1, 2):
            files.write_text(work_store.report_path(self.folder, n), "# Report\n\n## Calls I made\n- a list instead of a set: order\n")
        (self.root / "ideas").mkdir()
        ideas.add_decisions(self.ctx, [{"proposal": "a-tuner.md", "title": "Tuner", "from": "PROPOSED",
                                        "to": "APPROVED", "at": NOW, "learned": False}])
        files.write_text(self.code / "store.py", "old = 1\n")
        files.write_text(self.code / "test_store.py", "def test_a_name_outside():\n    pass\n")
        files.write_text(self.code / ".gitignore", "*.local\n")
        history.output(self.code, "init", "-q")
        history.output(self.code, "add", "-A")
        history.output(self.code, "commit", "-q", "-m", "baseline")
        self.baseline = self.head()
        self.set_item(baseline=self.baseline)
        files.write_text(self.code / "store.py", "old = 2\n")
        history.output(self.code, "commit", "-q", "-am", "step 2")

    def head(self):
        return history.output(self.code, "rev-parse", "HEAD").decode().strip()

    def plan(self, groups):
        files.write_text(self.folder / "PLAN.md",
                         f"# Plan\n\n- **Test:** `python -m unittest`\n\n## Step 01: a\n## Step 02: b\n## Step 03: c\n\n"
                         f"## Brief groups\n{groups}")
        files.write_text(self.folder / "PROGRESS.md",
                         "# Progress\nState: ACTIVE\n\n## Steps\n- [x] 01 a: a.py (about 5% of a window)\n"
                         "- [x] 02 b: b.py (about 5% of a window)\n- [ ] 03 c: c.py (about 5% of a window)\n")

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def item(self):
        return self.work().item

    def set_item(self, **changes):
        work_store.update_item(self.ctx, "tuner", "a-tuner", changes)

    def part(self, part=group_checks.group_part):
        return part(self.ctx, self.ctx.config, self.work())

    def phase_of(self, part=group_checks.group_part):
        got = self.part(part)
        return getattr(got, "phase", getattr(got, "stage", None))

    def write(self, text):
        files.write_text(self.folder / NAME, text)

    def read(self, name=NAME):
        return files.read_text(self.folder / name)

    def made(self, by="gemini", **more):
        self.set_item(checks={"group-01": {"at": NOW, "by": by, "run": "r1", **more}})

    def start(self, part=group_checks.group_part, player="gemini"):
        task = self.part(part)
        task.player = player
        task.data["ubuntu"] = True
        phase = phases.REGISTRY.get(task.phase)
        phase.setup(self.ctx, task)
        return task, phase

    def end(self, task, phase, stop="finished", **more):
        result = RunResult(run_id="r1", stop=stop, started=NOW, ended=NOW + 9, player=task.player)
        return phase.settle(self.ctx, task, result, **more)


FINDINGS = """# Group check: steps 01 to 02

### M1 (must, safety): store.py:1: it writes outside its folder
With `..` in a name the file lands beside it.

### S1 (should): store.py:1: no test for an empty list

## What I didn't read
nothing

## Questions for the user
none
"""
ANSWERED = """
## Answers (Claude, 2026-12-27)
- M1: fixed: a name with `..` is refused, test_a_name_outside
- S1: not a problem, because the list is never empty.
"""


class Turns(Base):
    def test_a_look_group_and_the_group_before_the_last(self):
        """E38: a Look group is checked with the final check; a later group's check is the final one."""
        files.write_text(self.folder / "PROGRESS.md",
                         "# Progress\nState: ACTIVE\n\n## Steps\n- [x] 01 a\n- [ ] 02 Look: b\n- [ ] 03 c\n")
        files.write_text(self.folder / "PLAN.md", "# Plan\n\n## Brief groups\n- Step 01: a\n- Step 02: b\n- Step 03: c\n")
        files.unlink(work_store.brief_path(self.folder, 1, 2))
        files.write_text(work_store.brief_path(self.folder, 1, 1), "# Brief\n")
        self.assertEqual(self.phase_of(), "group_check")            # of step 01, before the Look group's brief
        files.write_text(self.folder / "PROGRESS.md",
                         "# Progress\nState: ACTIVE\n\n## Steps\n- [x] 01 a\n- [x] 02 Look: b\n- [ ] 03 c\n")
        self.assertIsNone(self.part())

    def test_the_brief_of_the_next_group_is_not_checked_again(self):
        """The group built last is checked before the next brief, not once that brief is written."""
        files.write_text(work_store.brief_path(self.folder, 3, 3), "# Brief\n")
        self.assertIsNone(self.part())

    def test_a_blocked_work_waits(self):
        files.write_text(self.folder / "PROGRESS.md",
                         self.read("PROGRESS.md").replace("ACTIVE", "BLOCKED") + "\n## Question for you\nWhich?\n")
        self.assertIsNone(self.part())

    def test_a_skipped_or_failed_check_holds_nothing_up(self):
        for item in ({"checks": {"group-01": {"by": "skipped"}}}, {"unchecked": [{"key": "group-01", "why": "x"}]}):
            self.set_item(checks={}, unchecked=[])
            self.set_item(**item)
            self.assertIsNone(self.part(), item)

    def test_a_check_that_used_up_its_tries_holds_nothing_up(self):
        runs.set_tries(self.ctx, "execute:a-tuner:group_check:1", self.ctx.config["runs"]["max_attempts"])
        self.assertIsNone(self.part())

    def test_a_must_that_cant_be_fixed_holds_the_next_brief(self):
        """E51: after the last try the user is asked, with the finding's text."""
        self.made()
        self.write(FINDINGS)
        runs.set_tries(self.ctx, "execute:a-tuner:group_fix:1", self.ctx.config["runs"]["max_attempts"])
        got = self.part()
        self.assertEqual(got.stage, "failed_twice")
        self.assertIn("outside its folder", got.values["what"])

    def test_a_safety_fix_that_cant_be_made_is_said(self):
        self.made()
        self.write(FINDINGS + ANSWERED + "\n## Fix check by Gemini (2026-12-27)\n- M1: insisted, because a drive letter\n")
        runs.set_tries(self.ctx, "execute:a-tuner:safety_fix:1", self.ctx.config["runs"]["max_attempts"])
        got = self.part()
        self.assertEqual(got.stage, "failed_twice")
        self.assertIn("drive letter", got.values["what"])

    def test_the_planner_settles_and_one_more_fix_is_made(self):
        """RECIPE 7.4: "to change" gets one more fix run; "stays" ends it."""
        self.made()
        said = (FINDINGS.replace("(must, safety)", "(must)") + ANSWERED
                + "\n## Fix check by Gemini (2026-12-27)\n- M1: insisted, because it still does\n")
        for settled, want in (("stays as it is, because the brief says so", None), ("to change: refuse `..`", "group_fix")):
            self.write(said + f"\n## Settled by the planner (2026-12-28)\n- M1: {settled}\n")
            self.assertEqual(self.phase_of(), want, settled)
        self.write(said + "\n## Settled by the planner (2026-12-28)\n- M1: to change: x\n"
                          "\n## Answers (Claude, 2026-12-28)\n- M1: fixed: done, test_a_name_outside\n")
        self.assertIsNone(self.part())

    def test_a_follow_up_for_what_wasnt_read_comes_once(self):
        """RECIPE 7.2."""
        self.made()
        self.write(FINDINGS.replace("nothing", "- the web part"))
        task = self.part()
        self.assertEqual((task.phase, task.data["unread"]), ("group_check", True))
        self.made(unread_done=True)
        self.assertEqual(self.phase_of(), "group_fix")

    def test_the_builders_family_and_a_strict_app(self):
        """E40: a Gemini-built group is checked by Claude and fixed by Gemini, but by Claude where Gemini may not build."""
        self.set_item(family={"01": "gemini"})
        task = self.part()
        queue.assign_players(self.ctx, [task], self.ctx.config, None, NOW, lambda: None)
        self.assertEqual(task.player, "claude")
        self.made("claude")
        self.write(FINDINGS)
        for rules_, want in ({"privacy": "normal"}, "gemini"), ({"privacy": "strict"}, "claude"):
            files.write_json(self.records / "rules.json", {"rules": rules_, "history": []})
            task = self.part()
            queue.assign_players(self.ctx, [task], self.ctx.config, None, NOW, lambda: None)
            self.assertEqual(task.player, want, rules_)

    def test_the_keys_and_the_checks_of_the_engine(self):
        """A fix check never overwrites the group's check; strict apps with the switch on aren't refused."""
        self.assertEqual([queue.check_key(p, 3) for p in ("group_check", "fix_check")], ["group-03", "fix-03"])
        self.assertEqual(queue.check_key("group_check", 3, True), "unread-03")
        for phase in ("group_check", "fix_check"):
            self.assertIn(phase, queue.CHECK_PHASES)
            self.assertIn(phase, reads.CHECK_PHASES)
        phase = phases.REGISTRY.get("group_check")
        task = Task("execute", "x", 1.0, phase="group_check", player="gemini")
        self.assertEqual(trigger._model_and_effort(task, phase, self.ctx.config, argparse.Namespace(), 0)[1], "high")
        for name in ("group_check", "group_fix", "fix_check"):
            self.assertGreater(self.ctx.config["costs"][name], 0)
        self.assertEqual([phases.REGISTRY.get(n).checks for n in ("group_fix", "safety_fix", "settle_calls")], [None] * 3)

    def test_the_parts_are_in_the_build(self):
        names = [part.__name__ for part in build.PARTS]
        self.assertEqual(names[names.index("guide_part"):names.index("brief_part") + 1],
                         ["guide_part", "begun_part", "group_part", "owed_part", "brief_part"])
        self.assertIn(group_checks.upkeep, build.FLOW.upkeep)


class Owed(Base):
    def owe(self, *keys, **more):
        self.set_item(owed=[{"key": k, "at": NOW, "why": "weekly usage"} for k in keys], **more)

    def spent(self, weekly):
        files.write_json(self.ctx.state / "gemini_usage.json", {
            "at": NOW, "five_hour": {"started": True, "used": 1, "resets_at": NOW + 3600},
            "weekly": {"started": True, "used": weekly, "resets_at": NOW + 86400 * 3}})

    def test_it_waits_while_the_week_is_spent(self):
        """RECIPE 7.5: by the saved reading; no program is asked."""
        self.owe("group-01", checks={"group-01": {"by": "owed"}})
        self.spent(99)
        self.assertIsNone(self.part(group_checks.owed_part))
        self.spent(1)
        self.assertEqual(self.phase_of(group_checks.owed_part), "group_check")

    def test_claudes_week(self):
        self.owe("group-01", checks={"group-01": {"by": "owed"}}, family={"01": "gemini"})
        for util, want in ((99.0, None), (10.0, "group_check")):
            reading = Reading(Window(1.0, NOW + 3600), Window(util, NOW + 3600), NOW, "test")
            with mock.patch.object(group_checks.usage, "load", return_value=reading):
                self.assertEqual(self.phase_of(group_checks.owed_part), want)

    def test_an_owed_plan_runs_only_before_the_guide_is_approved(self):
        files.write_text(self.folder / "PROGRESS.md", self.read("PROGRESS.md").replace("[x]", "[ ]"))
        files.unlink(work_store.brief_path(self.folder, 1, 2))
        self.owe("plan", checks={"plan": {"by": "owed"}}, written_by={"plan": "claude"})
        self.spent(1)
        self.assertEqual(self.phase_of(group_checks.owed_part), "plan_check")
        self.assertEqual(self.phase_of(checks.plan_check_part), "plan_check")
        files.write_text(self.folder / "GUIDE.md", "# Guide\n")
        files.write_json(self.folder / ".guide" / "state.json", {"approved": True})
        self.assertIsNone(self.part(group_checks.owed_part))

    def test_an_owed_fix_check_and_follow_up(self):
        self.spent(1)
        self.owe("fix-01", checks={"group-01": {"by": "gemini"}, "fix-01": {"by": "owed"}})
        self.write(FINDINGS + ANSWERED)
        self.assertEqual(self.phase_of(group_checks.owed_part), "fix_check")
        self.owe("unread-01", checks={"group-01": {"by": "gemini"}, "unread-01": {"by": "owed"}})
        self.write(FINDINGS.replace("nothing", "- the web part"))
        task = self.part(group_checks.owed_part)
        self.assertEqual((task.phase, task.data["unread"]), ("group_check", True))


class CheckRuns(Base):
    def test_what_the_checker_gets(self):
        """E38: the commits and the diff since the last check."""
        task, phase = self.start()
        diff, log = self.read(".check/diff.patch"), self.read(".check/log.txt")
        self.assertIn("old = 2", diff)
        self.assertIn("step 2", log)
        prompt = phase.prompt(self.ctx, task)
        for want in ("a list instead of a set", "steps\\01-02-brief.md", ".check\\diff.patch", "a must is"):
            self.assertIn(want.casefold(), prompt.casefold(), want)
        self.assertEqual(phase.writable(self.ctx, task), [str(self.folder / "steps" / "01-02-check.md")])

    def test_a_long_diff_is_cut_and_the_follow_up_gets_the_rest(self):
        """At most 400 KB; the rest is named."""
        for name in ("big1.py", "big2.py", "big3.py"):
            files.write_text(self.code / name, f"# {name}\n" + "x = 1\n" * 30000)
        history.output(self.code, "add", "-A")
        history.output(self.code, "commit", "-q", "-m", "big")
        task, phase = self.start()
        diff = files.read_bytes(self.folder / ".check" / "diff.patch")
        self.assertLessEqual(len(diff), group_checks.BUDGET + 1000)
        self.assertIn(b"Not in this file", diff)
        self.write(FINDINGS.replace("nothing", "- big3.py"))
        self.made()
        task, phase = self.start()
        self.assertIn(b"big3.py", files.read_bytes(self.folder / ".check" / "diff.patch"))

    def test_a_finished_check_is_recorded(self):
        """E38, E87: with its commit, its questions; the owed checks it covered are gone."""
        self.set_item(owed=[{"key": "plan", "at": NOW, "why": "x"}, {"key": "brief-03", "at": NOW, "why": "x"}],
                      written_by={"plan": "claude", "brief-03": "claude"})
        task, phase = self.start()
        self.write(FINDINGS.replace("## Questions for the user\nnone",
                                    "## Questions for the user\n- [money] Pay for a map? I'd say: no."))
        done = self.end(task, phase)
        self.assertTrue(done.ok, done.note)
        entry = work_runs.table(self.item(), "checks")["group-01"]
        self.assertEqual((entry["by"], entry["commit"]), ("gemini", self.head()))
        self.assertEqual(work_runs.table(self.item(), "checks")["plan"]["by"], "gemini")
        self.assertEqual([r["key"] for r in work_runs.rows(self.item(), "owed")], ["brief-03"])   # not built yet
        self.assertEqual([q["kind"] for q in work_runs.rows(self.item(), "questions")], ["money"])

    def test_nothing_found_closes_it(self):
        task, phase = self.start()
        self.write("# Group check\n\nNothing found.\n\n## What I didn't read\nnothing\n\n## Questions for the user\nnone\n")
        self.assertTrue(self.end(task, phase).ok)
        self.assertTrue(work_runs.table(self.item(), "checks")["group-01"]["done"])
        self.assertIsNone(self.part())

    def test_an_unfinished_check_is_put_back_and_then_named(self):
        """G035: twice, then `unchecked`, and the build goes on."""
        for stop, n in ((CUT, 0), ("finished", 1), ("finished", 1)):
            task, phase = self.start()
            self.write("half")
            self.assertFalse(self.end(task, phase, stop).ok)
            self.assertFalse((self.folder / NAME).exists())
            if n:
                runs.note_try(self.ctx, phase.tries_key(task), "count")
        self.assertEqual([r["key"] for r in work_runs.rows(self.item(), "unchecked")], ["group-01"])
        self.assertIsNone(self.part())

    def test_a_follow_up_keeps_what_was_found(self):
        """What is still unread is named as unchecked."""
        self.made(commit=self.head())
        first = FINDINGS.replace("nothing", "- the web part")
        self.write(first)
        task, phase = self.start()
        self.write("## What I didn't read\nnothing\n\n## Questions for the user\nnone\n")
        self.assertFalse(self.end(task, phase).ok)
        self.assertEqual(self.read(), first)
        task, phase = self.start()
        self.write(first + "\n## Follow-up\n### M2 (must): web.py:1: x\n\n## What I didn't read\n- the images\n"
                           "\n## Questions for the user\nnone\n")
        self.assertTrue(self.end(task, phase).ok)
        self.assertEqual([r["key"] for r in work_runs.rows(self.item(), "unchecked")], ["unread-01"])
        self.assertEqual([f.id for f in group_checks.unanswered(self.folder, 1)], ["M1", "S1", "M2"])
        self.assertEqual(self.phase_of(), "group_fix")

    def test_the_fix_check(self):
        self.made(commit=self.baseline)                      # what changed since that check is the fix's diff
        self.write(FINDINGS + ANSWERED)
        task, phase = self.start()
        self.assertIn("old = 2", self.read(".check/fix.patch"))
        self.write(FINDINGS + ANSWERED + "\n## Fix check by Gemini (2026-12-27)\n- S1: accepted\n")
        self.assertFalse(self.end(task, phase).ok)                       # the must has no ruling
        self.assertEqual(self.read(), FINDINGS + ANSWERED)
        task, phase = self.start()
        self.write(FINDINGS + ANSWERED + "\n## Fix check by Gemini (2026-12-27)\n- M1: accepted\n")
        self.assertTrue(self.end(task, phase).ok)
        self.assertEqual(work_runs.table(self.item(), "checks")["fix-01"]["by"], "gemini")
        self.assertIsNone(self.part())

    def test_the_planners_call_is_in_the_conversation(self):
        """E51: the user sees it and can reverse it."""
        said = (FINDINGS.replace("(must, safety)", "(must)") + ANSWERED
                + "\n## Fix check by Gemini (2026-12-27)\n- M1: insisted, because it still does\n")
        self.made()
        self.write(said)
        task, phase = self.start(player="claude")
        self.assertEqual(task.phase, "settle_calls")
        self.write(said + "\n## Settled by the planner (2026-12-28)\n- M1: stays as it is, because of the brief\n")
        self.assertTrue(self.end(task, phase).ok)
        texts = [e["text"] for e in timeline.read(self.ctx, app="tuner")]
        self.assertEqual(len(texts), 1)
        self.assertIn("M1 stays as it is, because of the brief", texts[0])
        self.assertIsNone(self.part())


    def test_a_check_that_was_cut_short_doesnt_count(self):
        """RECIPE 7.2: its text may be whole by chance; the file goes back as it was."""
        insisted = FINDINGS.replace("(must, safety)", "(must)") + ANSWERED + "\n## Fix check by Gemini (2026-12-27)\n- M1: insisted\n"
        for player, was, more in (("gemini", FINDINGS + ANSWERED, "\n## Fix check by Gemini (2026-12-27)\n- M1: accepted\n"),
                                  ("claude", insisted, "\n## Settled by the planner (2026-12-28)\n- M1: stays, because of the brief\n")):
            self.made()
            self.write(was)
            task, phase = self.start(player=player)
            self.write(was + more)
            self.assertFalse(self.end(task, phase, CUT).ok, task.phase)
            self.assertEqual(self.read(), was)

    def test_an_owed_check_of_an_earlier_group_is_made_with_it(self):
        """E52: the later check reads everything since; the earlier one isn't started again. Not by the family that built it."""
        self.plan("- Step 01: a\n- Step 02: b\n- Step 03: c\n")
        files.rename(work_store.brief_path(self.folder, 1, 2), work_store.brief_path(self.folder, 1, 1))
        files.write_text(work_store.brief_path(self.folder, 2, 2), "# Brief\nRecipe 1.6\n")
        for builder, over in (("claude", True), ("gemini", False)):
            self.set_item(checks={"group-01": {"by": "owed", "done": True}}, family={"01": builder, "02": "claude"},
                          owed=[{"key": "group-01", "at": NOW, "why": "weekly usage"}])
            task, phase = self.start()
            self.assertEqual((task.phase, task.step), ("group_check", 2))
            files.write_text(self.folder / "steps" / task.data["check"], FINDINGS + "\n" * over)
            done = self.end(task, phase)
            self.assertTrue(done.ok, done.note)
            self.assertEqual([r["key"] for r in work_runs.rows(self.item(), "owed")], [] if over else ["group-01"])
            if over:
                self.assertTrue(work_runs.table(self.item(), "checks")["group-01"]["done"])
            task = self.part()
            self.assertEqual((task.phase, task.step), ("group_fix", 2))


class FixRuns(Base):
    def setUp(self):
        super().setUp()
        self.made(commit=self.head())
        self.write(FINDINGS)
        self.gates = gates.Verdict((gates.Gate("tests", "passed"),), 4)
        self.asked = []

        def run_all(*_args, before, **_kw):
            self.asked.append(before)
            return self.gates() if callable(self.gates) else self.gates

        patch = mock.patch.object(gates, "run_all", run_all)
        patch.start()
        self.addCleanup(patch.stop)

    def users_files(self):
        """What lies there before the run: tracked and changed, not tracked, and ignored."""
        files.write_text(self.code / "test_store.py", "def test_a_name_outside():\n    pass  # the user's line\n")
        files.write_text(self.code / "notes.txt", "my notes\n")
        files.write_text(self.code / "my.local", "my settings\n")

    def run_it(self):
        """A run that changes, adds and deletes, the user's files among them."""
        files.write_text(self.code / "store.py", "old = 3\n")
        files.write_text(self.code / "test_new.py", "def test_new():\n    pass\n")
        files.write_text(self.code / "sub" / "made.py", "x\n")
        files.write_text(self.code / "test_store.py", "broken by the run\n")
        files.write_text(self.code / "notes.txt", "overwritten\n")
        files.unlink(self.code / "my.local")
        files.write_text(self.code / "run.local", "a cache of the run\n")
        files.write_text(self.folder / NAME, FINDINGS + ANSWERED)

    def assert_users_files(self):
        self.assertEqual(files.read_text(self.code / "test_store.py"),
                         "def test_a_name_outside():\n    pass  # the user's line\n")
        self.assertEqual(files.read_text(self.code / "notes.txt"), "my notes\n")
        self.assertEqual(files.read_text(self.code / "my.local"), "my settings\n")

    def test_a_new_file_the_rules_cover_is_kept_aside(self):
        """Like any file the run made: it goes from the code folder, and a copy stays in `.tries`."""
        files.write_text(self.records / "rules.json", '{"rules": {"never_read": ["*.mat"]}}')
        task, phase = self.start(player="claude")
        self.run_it()
        files.write_text(self.code / "new.mat", "1 2 3\n")
        self.gates = gates.Verdict((gates.Gate("tests", "failed", "1 failed"),))
        self.assertFalse(self.end(task, phase).ok)
        self.assertFalse((self.code / "new.mat").exists())
        self.assertEqual([p.read_text() for p in (self.folder / ".tries").rglob("new.mat")], ["1 2 3\n"])

    def test_a_fix_that_isnt_green_puts_the_code_back(self):
        """Rule 4: only what the run made goes; the user's files are as they were; the diff is kept."""
        self.users_files()
        task, phase = self.start(player="claude")
        head = self.head()
        self.run_it()
        self.gates = gates.Verdict((gates.Gate("tests", "failed", "1 failed"),))
        done = self.end(task, phase)
        self.assertFalse(done.ok)
        self.assertIn("1 failed", done.note)
        self.assert_users_files()
        self.assertEqual(files.read_text(self.code / "store.py"), "old = 2\n")
        self.assertFalse((self.code / "test_new.py").exists())
        self.assertFalse((self.code / "sub" / "made.py").exists())
        self.assertEqual(self.head(), head)
        self.assertEqual(self.read(), FINDINGS)
        kept = list((self.folder / ".tries").iterdir())
        self.assertEqual(len(kept), 1)
        self.assertIn(b"old = 3", files.read_bytes(kept[0] / "changes.patch"))
        self.assertTrue((kept[0] / "new" / "test_new.py").is_file())

    def test_a_cut_run_puts_the_code_back_too(self):
        self.users_files()
        task, phase = self.start(player="claude")
        self.run_it()
        self.assertFalse(self.end(task, phase, CUT).ok)
        self.assert_users_files()
        self.assertEqual(files.read_text(self.code / "store.py"), "old = 2\n")
        self.assertEqual(work_runs.rows(self.item(), "unchecked"), [])

    def test_a_green_fix_is_one_commit_of_what_the_run_made(self):
        self.users_files()
        task, phase = self.start(player="claude")
        head = self.head()
        self.run_it()
        files.write_text(self.code / "test_store.py", "def test_a_name_outside():\n    pass  # the run's line\n")
        done = self.end(task, phase)
        self.assertTrue(done.ok, done.note)
        changed = history.output(self.code, "diff", "--name-only", head, "HEAD").decode().split()
        self.assertEqual(sorted(changed), ["store.py", "sub/made.py", "test_new.py", "test_store.py"])
        self.assertEqual(self.item()["passed"], 4)
        self.assertEqual(files.read_text(self.code / "my.local"), None)       # the run's own doing, on a green run
        self.assertEqual(files.read_text(self.code / "notes.txt"), "overwritten\n")

    def test_answers_without_a_test_go_back_once(self):
        """E51: a try; on the last one a should waits for nobody and a must holds the next brief."""
        task, phase = self.start(player="claude")
        self.write(FINDINGS + ANSWERED.replace(", test_a_name_outside", "").replace("not a problem, because the list is never empty.",
                                                                                   "not a problem"))
        done = self.end(task, phase)
        self.assertFalse(done.ok)
        self.assertIn("2", done.note)
        task = self.part()
        self.assertEqual((task.phase, [f.id for f in group_checks.unanswered(self.folder, 1)]), ("group_fix", ["M1", "S1"]))

    def test_a_should_left_on_the_last_try_goes_on(self):
        runs.set_tries(self.ctx, "execute:a-tuner:group_fix:1", self.ctx.config["runs"]["max_attempts"] - 1)
        task, phase = self.start(player="claude")
        self.write(FINDINGS + ANSWERED.replace("not a problem, because the list is never empty.", "not a problem"))
        self.assertFalse(self.end(task, phase).ok)
        self.assertEqual([r["key"] for r in work_runs.rows(self.item(), "unchecked")], ["should-01"])
        self.assertEqual(self.phase_of(), "fix_check")

    def test_a_broken_gate_is_no_commit(self):
        task, phase = self.start(player="claude")
        self.run_it()
        self.gates = gates.Verdict((gates.Gate("the environment", "broken", "no sandbox"),))
        runs.set_tries(self.ctx, "execute:a-tuner:group_fix:1", self.ctx.config["runs"]["max_attempts"] - 1)
        done = self.end(task, phase)
        self.assertEqual((done.ok, done.counts), (False, False))                 # RECIPE 4.4: the environment's fault is no try
        self.assertEqual(files.read_text(self.code / "store.py"), "old = 2\n")
        self.assertEqual(work_runs.rows(self.item(), "unchecked"), [])
        with self.assertRaisesRegex(phases.CantStart, "no sandbox"):              # no run while they still can't judge
            self.start(player="claude")
        good, bad = gates.Verdict((gates.Gate("tests", "passed"),), 4), self.gates
        self.gates = good
        task, phase = self.start(player="claude")
        self.run_it()
        self.gates = bad                                                          # they could a moment ago: it was the fix
        self.assertTrue(self.end(task, phase).counts)
        self.gates = good
        task, phase = self.start(player="claude")
        self.run_it()
        self.assertTrue(self.end(task, phase).counts)
        self.assertNotIn(gates.BROKEN, self.item())

    def test_the_count_of_tests_may_not_drop(self):
        """E60: the gates get what passed before."""
        self.set_item(passed=7)
        task, phase = self.start(player="claude")
        self.run_it()
        self.end(task, phase)
        self.assertEqual(self.asked, [7])

    def test_what_the_gates_noted_is_kept_for_the_report(self):
        """RECIPE 21.5: a key that a fix adds after the last step stands in the report too."""
        self.set_item(noted=["privacy: from the step before"])
        self.gates = gates.Verdict((gates.Gate("tests", "passed"), gates.Gate("privacy", "noted", "a key", "a.py:3: a key or secret\n")), 4)
        task, phase = self.start(player="claude")
        self.run_it()
        files.write_text(self.code / "test_store.py", "def test_a_name_outside():\n    pass\n")
        self.assertTrue(self.end(task, phase).ok)
        self.assertEqual((self.item()["noted"], self.item()["passed"]), (["privacy: a key", "privacy: a.py:3: a key or secret"], 4))

    def test_a_power_cut_during_a_fix(self):
        """What the lost run did goes back before the next one, so that what is committed is what the gates tested."""
        self.users_files()
        self.start(player="claude")
        self.run_it()                                                             # and then nobody settles it
        self.assertEqual(self.phase_of(), "building")                             # no answer of it counts
        group_checks.upkeep(self.ctx)
        self.assertEqual((self.read(), self.phase_of()), (FINDINGS, "group_fix"))
        task, phase = self.start(player="claude")
        self.assert_users_files()
        self.assertEqual(files.read_text(self.code / "store.py"), "old = 2\n")
        self.assertFalse((self.code / "test_new.py").exists())
        self.assertEqual([p.name.partition("-")[0] for p in (self.folder / ".tries").iterdir() if p.is_dir()], ["lost"])
        self.write(FINDINGS + ANSWERED)
        files.write_text(self.code / "sub" / "b.py", "b\n")
        self.assertTrue(self.end(task, phase).ok)
        self.assertEqual(history.output(self.code, "diff", "--name-only", "HEAD").decode().split(), ["test_store.py"])
        self.assertEqual([p.name for p in (self.folder / ".tries").iterdir() if p.is_file()], [])

    def test_a_power_cut_after_the_commit(self):
        """The fix is in already, so nothing of it goes back."""
        task, _phase = self.start(player="claude")
        self.run_it()
        putback.commit(self.work(), self.code, putback.changed(self.code, task.data["was"]), "fix")
        putback.recover(self.ctx, self.work(), self.code)
        self.assertEqual(files.read_text(self.code / "store.py"), "old = 3\n")
        self.assertTrue((self.code / "test_new.py").exists())

    def test_a_power_cut_after_the_commit_of_a_strict_app(self):
        """The file its tests wrote is known as theirs, or no later run would start."""
        files.write_text(self.records / "rules.json", '{"rules": {"privacy": "strict", "never_read": ["*.csv"]}}')
        task, _phase = self.start(player="claude")
        files.write_text(self.code / "store.py", "old = 3\n")
        done = putback.changed(self.code, task.data["was"])
        files.write_text(self.code / "out_test.csv", "1,2\n")
        putback.commit(self.work(), self.code, done, "fix")
        group_checks.upkeep(self.ctx)
        self.assertEqual((putback.owner(self.work()), self.item()["made"]), ("", ["out_test.csv"]))

    def test_a_put_back_that_fails_is_named_and_nothing_goes_on(self):
        self.start(player="claude")
        self.run_it()
        with mock.patch.object(putback, "put_back", side_effect=PermissionError("in use")):
            with self.assertRaises(PermissionError):
                group_checks.upkeep(self.ctx)
        self.assertEqual(self.phase_of(), "building")

    def test_a_kept_state_that_is_cut_short_overwrites_nothing(self):
        self.users_files()
        self.start(player="claude")
        kept = self.folder / ".tries" / "open.bin"
        files.write_bytes(kept, files.read_bytes(kept)[:3])
        putback.recover(self.ctx, self.work(), self.code)
        self.assert_users_files()

    def test_what_a_failed_run_only_staged(self):
        """`git add -A` takes in a file too big to be kept, and a link from Ubuntu: neither was the run's, so both stay."""
        files.write_text(self.code / "big.bin", "a lot of data\n")
        if os.name == "nt":
            support.ubuntu_link(self.code / "docs" / "latest", "v1")
        self.gates = gates.Verdict((gates.Gate("tests", "failed", "1 failed"),))
        with mock.patch.object(putback, "MOST_SAVED", 5):
            task, phase = self.start(player="claude")
        files.write_text(self.code / "store.py", "old = 3\n")
        history.output(self.code, "add", "store.py", "big.bin")
        if os.name == "nt":                                   # as git in Ubuntu writes it
            blob = history.output(self.code, "hash-object", "-w", "store.py").decode().strip()
            history.output(self.code, "update-index", "--add", "--cacheinfo", f"120000,{blob},docs/latest")
        self.assertFalse(self.end(task, phase).ok)
        self.assertEqual(files.read_text(self.code / "store.py"), "old = 2\n")
        self.assertEqual(files.read_text(self.code / "big.bin"), "a lot of data\n")
        self.assertEqual(files.is_link(self.code / "docs" / "latest"), os.name == "nt")
        self.assertEqual(history.output(self.code, "diff", "--cached", "--name-only"), b"")

    def test_a_commit_of_what_lay_there_before(self):
        """A failed run that changed nothing, but committed your line, leaves no commit."""
        self.users_files()
        head = self.head()
        task, phase = self.start(player="claude")
        history.output(self.code, "commit", "-q", "-m", "by itself", "test_store.py")
        self.end(task, phase, stop="quota")
        self.assertEqual(self.head(), head)
        self.assert_users_files()

    def test_a_folder_where_a_file_was(self):
        self.users_files()
        self.gates = gates.Verdict((gates.Gate("tests", "failed", "1 failed"),))
        task, phase = self.start(player="claude")
        files.unlink(self.code / "test_store.py")
        files.write_text(self.code / "test_store.py" / "sub.txt", "x\n")
        self.end(task, phase)
        self.assert_users_files()

    def test_the_gates_asked_first_on_a_strict_app(self):
        """A data file its tests write then stops no later run either."""
        files.write_text(self.records / "rules.json", '{"rules": {"privacy": "strict", "never_read": ["*.csv"]}}')
        self.set_item(gates_broken=True)

        def tested():
            files.write_text(self.code / "out_test.csv", "1,2\n")
            return gates.Verdict((gates.Gate("tests", "passed"), gates.Gate("the checker", "broken", "no mypy")))

        self.gates = tested
        with self.assertRaisesRegex(phases.CantStart, "no mypy"):
            self.start(player="claude")
        self.assertEqual(reads.data_in(self.ctx, "tuner", self.folder), [])

    @unittest.skipUnless(os.name == "nt", "Windows' marks")
    def test_links_that_were_made_in_ubuntu(self):
        """Windows can't open them: they stop no fix, one the run made goes with it, and a commit leaves it out. (git doesn't
        see one to a folder at all, so that one stays; it holds nothing.)"""
        support.ubuntu_link(self.code / "docs" / "latest", "v1")
        for green in (False, True):
            self.gates = gates.Verdict((gates.Gate("tests", "passed" if green else "failed", "1 failed"),), 4)
            task, phase = self.start(player="claude")
            self.write(FINDINGS + ANSWERED)
            files.write_text(self.code / "store.py", "old = 3\n")
            support.ubuntu_link(self.code / "env" / "python3", "/usr/bin/python3")
            if not green:
                support.ubuntu_link(self.code / "env" / "lib64", "lib", folder=True)
            self.assertEqual(self.end(task, phase).ok, green)
            self.assertEqual(files.read_text(self.code / "store.py"), "old = 3\n" if green else "old = 2\n")
            self.assertTrue(files.is_link(self.code / "docs" / "latest"))
            self.assertEqual(files.is_link(self.code / "env" / "python3"), green)
        self.assertEqual(history.output(self.code, "show", "--name-only", "--format=", "HEAD").decode().split(), ["store.py"])

    def test_what_a_failed_run_staged_or_committed(self):
        """git's index is as it was too, and a commit the run made by itself is none."""
        head = self.head()
        task, phase = self.start(player="claude")
        self.run_it()
        history.output(self.code, "add", "store.py")
        history.output(self.code, "commit", "-q", "-m", "by itself")
        history.output(self.code, "add", "test_new.py", "test_store.py")
        self.gates = gates.Verdict((gates.Gate("tests", "failed", "1 failed"),))
        self.assertFalse(self.end(task, phase).ok)
        self.assertEqual(self.head(), head)
        self.assertEqual(history.output(self.code, "status", "--porcelain").decode(), "")

    def test_data_that_a_test_writes_stops_no_later_run(self):
        """The user on 2026-12-27: ordinary work goes on. A strict app's tests write a small file, and git ignores it or not."""
        files.write_text(self.records / "rules.json", '{"rules": {"privacy": "strict", "never_read": ["*.csv", "*.local"]}}')

        def tested():
            files.write_text(self.code / "out_test.csv", "1,2\n")
            files.write_text(self.code / "out.local", "1,2\n")
            return gates.Verdict((gates.Gate("tests", "passed"),), 4)

        self.gates = tested
        task, phase = self.start(player="claude")
        self.run_it()
        files.write_text(self.code / "test_store.py", "def test_a_name_outside():\n    pass\n")
        done = self.end(task, phase)
        self.assertTrue(done.ok, done.note)
        self.assertEqual(reads.data_in(self.ctx, "tuner", self.folder), [])
        files.write_text(self.code / "mine.csv", "the user's\n")
        self.assertEqual(reads.data_in(self.ctx, "tuner", self.folder), ["repo/mine.csv"])

    def test_a_safety_fix_needs_a_test(self):
        """E51: "fixed" without one, or "not a problem", leaves it open; so does an answer to what the planner settled."""
        said = FINDINGS + ANSWERED + "\n## Fix check by Gemini (2026-12-27)\n- M1: insisted, a link still gets out\n"
        self.write(said)
        for answer, ok in (("fixed: patched it", False), ("not a problem, because nobody does that", False),
                           ("fixed: refused too, test_a_name_outside", True)):
            task, phase = self.start(player="claude")
            self.assertEqual(task.phase, "safety_fix")
            self.write(said + f"\n## Answers (Claude, 2026-12-28)\n- M1: {answer}\n")
            self.assertEqual(self.end(task, phase).ok, ok, answer)
        self.assertIsNone(self.part())
        self.made(commit=self.head())
        self.write(said)
        task, phase = self.start(player="claude")            # two answers, and neither is a good one
        self.write(said + "\n## Answers (Claude, 2026-12-28)\n- M1: not a problem, because nobody does that\n"
                          "- M1: fixed: patched it\n")
        self.assertFalse(self.end(task, phase).ok)
        said = said.replace("(must, safety)", "(must)") + "\n## Settled by the planner (2026-12-28)\n- M1: to change: refuse links\n"
        self.write(said + "\n## Answers (Claude, 2026-12-29)\n- M1: fixed: patched it\n")
        self.assertEqual(self.phase_of(), "group_fix")
        self.write(said + "\n## Answers (Claude, 2026-12-29)\n- M1: fixed, test_a_name_outside\n")
        self.assertIsNone(self.part())

    def test_the_prompt_quotes_the_findings(self):
        """RECIPE 19.5 and E85."""
        task, phase = self.start(player="claude")
        prompt = phase.prompt(self.ctx, task)
        for want in ("> ### M1", "> With `..`", "not a problem, because", "the same mistake elsewhere",
                     "not known: take the safer reading", "## Answers (Claude,"):
            self.assertIn(want, prompt)
        self.assertEqual(phase.writable(self.ctx, task),
                         [str(self.code / "*"), str(self.folder / "steps" / "01-02-check.md")])

    def test_without_git_no_fix_runs(self):
        """A code folder without its own history is never put back by git (the parent's would be)."""
        shutil.rmtree(self.code / ".git", onexc=files.unstick)
        with self.assertRaises(work_runs.NotNow):
            self.start(player="claude")


if __name__ == "__main__":
    unittest.main()
