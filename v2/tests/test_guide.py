"""Step 43: the guide book (`flows\\guide.py`). v1's guide cases of `test_lab.py` (GuideAroundTheMapTests,
GuideBookTests) are ported."""
import support  # noqa: F401

import json
import unittest
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import phases, queue
from thinkerer.engine.phases import RunResult
from thinkerer.flows import build, checks, guide, maps, privacy, registry, rules, work_runs
from thinkerer.store import apps, files, ideas, journal, runs, timeline
from thinkerer.store import work as work_store

NOW = support.NOW
CUT = "wrap-up: quota"
PROGRESS = ("# Progress\nState: ACTIVE\n\n## Steps\n- [ ] 01 x: x.py (part: ear) (about 5% of a window)\n"
            "- [ ] 02 y: y.py (part: eye) (about 5% of a window)\n- [ ] 03 z: z.py (part: eye) (about 5% of a window)\n")
GUIDE = "# Guide: Tuner\n\n## Before you approve\n- No phone app.\n\n## In short\nIt hears.\n\n## Part: ear\nPlay.\n"
MAP = ("# Map: Tuner\n\n## Parts\n- ear: Ear | hears the note\n- eye: Eye | shows it\n- mouth: Mouth | nothing yet\n\n"
       "## Connections\n- ear -> eye: the note\n")


def a_map():
    m = maps.Map(title="A")
    maps.add_part(m, "Engine")
    maps.add_part(m, "Downloads")
    return m


class Reading(unittest.TestCase):
    def test_the_general_page_and_the_parts(self):
        """W010: a section per part; a second one for a part, or one for none, is loose."""
        m = maps.parse("# Map: A\n\n## Parts\n- engine: Download engine | x\n- dl: Downloads | y\n")
        text = ("# Guide: A\n\n## Before you approve\n- No phone app.\n\n## In short\nA thing.\n\n"
                "## Part: engine\nResumes.\n### Its screen\nOne.\n\n## Part: Downloads (dl)\nGets them.\n\n"
                "## Part: Download engine\nTwice.\n\n## Part: gone\nOld.\n")
        for given in (text, "\ufeff" + text.replace("\n", "\r\n")):
            book = guide.split(given, m)
            self.assertEqual(book.parts, {"engine": "Resumes.\n### Its screen\nOne.", "dl": "Gets them."})
            self.assertEqual(book.loose, [("Download engine", "Twice."), ("gone", "Old.")])
            self.assertTrue(book.general.startswith("# Guide: A\n\n## Before you approve\n\n- No phone app."), book.general)
            self.assertIn("## In short\n\nA thing.", book.general)
            self.assertNotIn("Part:", book.general)
        old = guide.split("# Guide: A\n\n## What you'll have\nx\n\n## Every feature\nWhich colour?\n", m)
        self.assertEqual((old.parts, old.loose), ({}, []))
        self.assertIn("Which colour?", old.general)

    def test_how_a_heading_names_its_part(self):
        """W011."""
        m = maps.parse("# Map: A\n\n## Parts\n- engine: Download engine | x\n- ses: Ses Çıkışı | y\n")
        for named in ("engine", "`engine`", "engine: Download engine", "Download engine (engine)", "download engine",
                      "DOWNLOAD ENGINE"):
            self.assertEqual(guide.part_named(named, m), "engine", named)
        self.assertEqual(guide.part_named("ses çıkışı", m), "ses")
        self.assertEqual(guide.part_named("Uploads", m), "")
        self.assertEqual(guide.part_named("engine: x", None), "engine")

    def test_the_hash_is_v1s(self):
        """W013: digit for digit what v1's `guide_hash` gave for these five."""
        for text, digits in (("# Guide\n\nHello\n", "ea28a100d56e3eca"),
                             ("\n\n# Guide: A\r\n\r\n- one  \r\n", "b84186be368a1f6d"),
                             ("", "e3b0c44298fc1c14"),
                             ("# Rehber: Çalgı İşi\n\n  girintili\t\n", "6133b9c939f29c0d"),
                             ("\ufeff# Guide\n\nx", "48bbdbe8059a2008")):
            self.assertEqual(guide.text_hash(text), digits, repr(text))

    def test_step_numbers(self):
        """W015."""
        self.assertEqual(guide.step_numbers([9, 3, 4, 5]), "steps 03–05, 09")
        self.assertEqual(guide.step_numbers([3]), "step 03")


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
        files.write_text(self.folder / "PLAN.md", "# Plan\n")
        files.write_text(self.folder / "PROGRESS.md", PROGRESS)
        (self.root / "ideas").mkdir()
        ideas.add_decisions(self.ctx, [{"proposal": "a-tuner.md", "title": "Tuner", "from": "PROPOSED",
                                        "to": "APPROVED", "at": NOW, "learned": False}])
        if hasattr(guide, "missing"):               # step 116's
            whole = mock.patch.object(guide, "missing", return_value=[])
            whole.start()
            self.addCleanup(whole.stop)

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def item(self):
        return self.work().item

    def set_item(self, **changes):
        work_store.update_item(self.ctx, "tuner", "a-tuner", changes)

    def next(self):
        return guide.guide_part(self.ctx, self.ctx.config, self.work())

    def start(self):
        task = self.next()
        phase = phases.REGISTRY.get("guide")
        return task, phase, phase.setup(self.ctx, task)

    def end(self, task, phase, text, stop="finished"):
        if text is not None:
            files.write_text(self.folder / "GUIDE.md", text)
        return phase.settle(self.ctx, task, RunResult(run_id="r1", stop=stop, started=NOW, ended=NOW + 9))

    def run_it(self, text=GUIDE, stop="finished"):
        task, phase, _ready = self.start()
        return self.end(task, phase, text, stop)

    def prompt(self):
        task, phase, _ready = self.start()
        return phase.prompt(self.ctx, task)

    def record(self):
        return files.read_json(self.folder / ".guide" / "state.json", {})

    def draft(self):
        return self.folder / ".guide" / "draft.md"

    def shown(self):
        return guide.text_hash(files.read_text(self.folder / "GUIDE.md"))

    def approve(self, **more):
        guide.approve(self.ctx, "tuner", "a-tuner", shown=more.pop("shown", None) or self.shown(), **more)


class Gating(Base):
    def test_when_it_is_due(self):
        """W012: a plan and a step left; missing gives the run, unapproved waits, approved lets the build go on."""
        task = self.next()
        self.assertEqual((task.phase, task.cost, task.work), ("guide", self.ctx.config["costs"]["guide"], "a-tuner"))
        files.write_text(self.folder / "GUIDE.md", "  \n")
        self.assertEqual(self.next().phase, "guide")
        files.write_text(self.folder / "GUIDE.md", GUIDE)
        files.write_json(self.folder / ".guide" / "state.json", {"approved": False, "agreed": guide.text_hash(GUIDE)})
        self.assertEqual(self.next().stage, "guide_unapproved")     # v1's record of a guide that waits
        files.write_json(self.folder / ".guide" / "state.json", {"approved": True})
        self.assertIsNone(self.next())
        files.write_text(self.folder / "GUIDE.md", GUIDE + "Changed since.\n")
        self.assertIsNone(self.next())                              # approved stays approved
        files.unlink(self.folder / "GUIDE.md")
        self.assertEqual(self.next().phase, "guide")
        files.write_text(self.folder / "PROGRESS.md", PROGRESS.replace("[ ]", "[x]"))
        self.assertIsNone(self.next())                              # nothing left to build: no guide
        files.unlink(self.folder / "PROGRESS.md")
        self.assertIsNone(self.next())                              # no plan yet: the plan's part has it

    def test_it_is_in_the_build_and_holds_it(self):
        """W012: after the plan's check and its questions; while it waits no build run is planned."""
        self.assertEqual(build.PARTS[3:5], [checks.questions_part, guide.guide_part])
        self.assertEqual([t.phase for t in build.FLOW.tasks(self.ctx, self.ctx.config, NOW)], ["guide"])
        self.run_it()
        self.assertEqual(build.FLOW.tasks(self.ctx, self.ctx.config, NOW), [])
        thing = next(iter(build.FLOW.things(self.ctx)))
        self.assertEqual(build.FLOW.stage(self.ctx, thing).name, "guide_unapproved")

    def test_a_plan_check_out_of_tries_does_not_hold_it(self):
        """W012: an unchecked plan gets its guide."""
        work_runs.written(self.ctx, self.work(), "plan", "claude")
        self.set_item(unchecked=[{"key": "plan", "why": "x"}])
        self.assertEqual([t.phase for t in build.FLOW.tasks(self.ctx, self.ctx.config, NOW)], ["guide"])

    def test_two_tries(self):
        """W012: a guide run that failed twice waits for the user; nothing is built meanwhile."""
        key = runs.tries_key("execute", work="a-tuner", phase="guide", step=0)
        with mock.patch.object(runs, "exhausted", side_effect=lambda _c, k, _n: k == key):
            got = self.next()
        self.assertEqual((got.stage, got.values["what"]), ("failed_twice", "the guide book"))

    def test_a_broken_record_is_not_approved_and_is_set_aside(self):
        """W012: never written over before it is set aside."""
        files.write_text(self.folder / "GUIDE.md", GUIDE)
        files.write_text(self.folder / ".guide" / "state.json", "{broken")
        self.assertEqual(guide.state(self.folder), "unapproved")
        self.assertTrue(self.run_it().ok)                           # nothing says it was finished: written again
        self.assertEqual(guide.state(self.folder), "unapproved")
        kept = list((self.folder / ".guide").glob("state.json.broken-*"))
        self.assertEqual([p.read_text(encoding="utf-8") for p in kept], ["{broken"])

    def test_approved_must_be_true(self):
        files.write_text(self.folder / "GUIDE.md", GUIDE)
        for value in ("yes", 1, None):
            files.write_json(self.folder / ".guide" / "state.json", {"approved": value})
            self.assertEqual(guide.state(self.folder), "unapproved", value)


class TheRun(Base):
    def test_it_writes_the_guide_alone(self):
        """W013: Opus at high, no commands, GUIDE.md alone to write; the map, the manual and the records stay closed."""
        task, phase, ready = self.start()
        spec = phases.build_spec(self.ctx, phase, task, failures=0)
        self.assertEqual((spec.model, spec.effort, spec.shell), ("opus", "high", False))
        self.assertEqual(spec.writable, [str(self.folder / "GUIDE.md")])
        self.assertEqual(spec.wrap_up_writable, spec.writable)
        self.assertIn("GUIDE.md", spec.wrap_up_message)
        self.assertNotIn("PROGRESS.md", spec.wrap_up_message)
        self.assertNotIn(str(self.folder / "GUIDE.md"), spec.protected)
        for name in ("MAP.md", "MANUAL.html", "CHANGE.md", "DESIGN.md", ".guide\\*", "PROPOSAL.md"):
            self.assertIn(str(self.folder / name), spec.protected, name)

    def test_around_the_map(self):
        """W015: a section per part that steps build, in the map's order with their steps; the note names those without."""
        files.write_text(self.folder / "MAP.md", MAP)
        prompt = self.prompt()
        self.assertIn("`MAP.md` (the product's parts", prompt)
        self.assertIn("## Before you approve", prompt)
        self.assertIn("## Part: <id>", prompt)
        self.assertNotIn("## Every feature", prompt)
        self.assertIn("- `ear` (Ear): step 01\n- `eye` (Eye): steps 02–03\n", prompt)
        self.assertNotIn("`mouth`", prompt)
        self.assertNotIn("{{", prompt)
        done = self.run_it()
        self.assertTrue(done.ok)
        self.assertIn("it has no section for Eye", done.note)
        self.assertEqual(guide.gaps(self.folder), ["Eye"])
        self.assertEqual(self.record()["map"], guide.text_hash(MAP))

    def test_without_a_map(self):
        """W015: feature by feature; no manual part (step 48); what is built is said, and the notes are to be read."""
        files.write_text(self.folder / "PROGRESS.md", PROGRESS.replace("[ ] 01", "[x] 01"))
        prompt = self.prompt()
        self.assertIn("## Every feature", prompt)
        self.assertNotIn("## Part: <id>", prompt)
        self.assertNotIn("MAP.md", prompt)
        self.assertIn("1 of the 3 steps are already built", prompt)
        self.assertIn("Notes for the next run", prompt)
        self.assertNotIn("visual manual", prompt)
        self.assertEqual(guide.gaps(self.folder), [])

    def test_a_named_block_is_given_whole(self):
        with mock.patch.object(guide.plan, "blocks_text", return_value="BLOCK TEXT"):
            self.assertIn("BLOCK TEXT", self.prompt())

    def test_a_finished_guide_waits(self):
        """W013: agreed.md holds it and the record its hash; line ends and trailing spaces don't count."""
        done = self.run_it()
        self.assertEqual((done.ok, guide.state(self.folder)), (True, "unapproved"))
        self.assertEqual(files.read_text(self.folder / ".guide" / "agreed.md"), GUIDE)
        got = self.record()
        self.assertEqual((got["approved"], got["agreed"], got["agreed_at"]), (False, guide.text_hash(GUIDE), NOW))
        self.approve(shown=guide.text_hash(GUIDE.replace("\n", "  \r\n")))
        self.assertEqual(guide.state(self.folder), "ok")

    def test_a_guide_cut_short_is_a_draft(self):
        """S036: nothing to approve; the next run is told to finish it, and the draft goes."""
        self.assertFalse(self.run_it("# Guide: A\n\n## In short\n", stop=CUT).ok)
        self.assertEqual(guide.state(self.folder), "missing")
        self.assertTrue(self.draft().exists())
        self.assertIn(".guide\\draft.md", self.prompt())
        self.assertTrue(self.run_it().ok)
        self.assertFalse(self.draft().exists())
        self.assertEqual(guide.state(self.folder), "unapproved")

    def test_nothing_written_and_a_file_too_long_or_not_text(self):
        """S036: what stood there before isn't this run's; a file that can't be read as a guide goes to the draft."""
        self.assertFalse(self.run_it(None).ok)
        self.assertFalse(self.draft().exists())
        done = self.run_it("x" * (guide.MAX_DOC + 1))
        self.assertFalse(done.ok)
        self.assertEqual((guide.state(self.folder), self.draft().exists()), ("missing", True))
        task, phase, _ready = self.start()
        (self.folder / "GUIDE.md").write_bytes(b"\xff\xfe\xfa")
        self.assertFalse(self.end(task, phase, None).ok)
        self.assertEqual((self.folder / "GUIDE.md").exists(), False)

    def test_half_a_guide_is_never_one_to_approve(self):
        """S036: a file no run's end agreed (the run is still writing it, or a power cut ended it) isn't the user's to
        approve; the next run finishes it."""
        files.write_text(self.folder / "GUIDE.md", "# Guide: A\n\n## In")
        for last in (None, {"phase": "plan", "ok": True}, {"phase": "guide", "stop": runs.LOST, "ok": False}):
            self.set_item(last_run=last)
            self.assertEqual(self.next().phase, "guide", last)
            self.assertEqual(guide.waits(self.ctx, "tuner", "a-tuner"), guide.UNFINISHED, last)
        with self.assertRaisesRegex(work_store.WorkError, "isn't finished"):
            self.approve()
        self.assertIn(".guide\\draft.md", self.prompt())
        self.assertEqual(files.read_text(self.draft()), "# Guide: A\n\n## In")
        self.assertFalse((self.folder / "GUIDE.md").exists())
        self.assertTrue(self.run_it().ok)

    def test_a_later_failed_run_leaves_an_agreed_guide_alone(self):
        """Only a text nothing agreed counts as half."""
        self.run_it()
        self.set_item(last_run={"id": "r2", "phase": "guide", "step": 0, "stop": CUT, "ok": False, "at": NOW})
        self.assertEqual(self.next().stage, "guide_unapproved")

    def test_what_comes_after_the_guide(self):
        """The hook step 48 uses: what each says is added to the note."""
        with mock.patch.object(guide, "after_guide", [lambda ctx, work, before: f"and {work.id} {before}"]):
            self.assertTrue(self.run_it().note.endswith("; and a-tuner None"))

    def test_busy(self):
        """The draft is moved under the journal's lock; when it can't be had there is no run."""
        files.write_text(self.folder / "GUIDE.md", "half")
        (self.folder / "app").mkdir()                              # so that only the draft needs the lock
        task = self.next()
        with mock.patch.object(journal, "LOCK_TIMEOUT", 0.1), self.ctx.lock("journal"):
            with self.assertRaisesRegex(work_runs.NotNow, registry.BUSY):
                phases.REGISTRY.get("guide").setup(self.ctx, task)
        self.assertEqual(files.read_text(self.folder / "GUIDE.md"), "half")


class Approving(Base):
    def setUp(self):
        super().setUp()
        files.write_text(self.folder / "MAP.md", MAP)
        self.run_it()

    def test_one_action_with_a_line_and_the_maps_hash(self):
        """W029: the hash of the guide and of the map as they are now."""
        files.write_text(self.folder / "MAP.md", MAP + "\n## Notes\nLater.\n")
        self.approve()
        got = self.record()
        self.assertEqual((got["approved"], got["approved_at"], got["agreed"]), (True, NOW, guide.text_hash(GUIDE)))
        self.assertEqual(got["map"], guide.text_hash(MAP + "\n## Notes\nLater.\n"))
        [action] = journal.actions(self.ctx)
        self.assertEqual((action.kind, action.app, action.task), ("guide", "tuner", {"kind": "execute", "target": "a-tuner"}))
        [line] = timeline.read(self.ctx, app="tuner")
        self.assertEqual((line["who"], line["kind"]), ("you", "guide"))
        self.assertIn("guide book and the map", line["text"])
        with self.assertRaisesRegex(work_store.WorkError, guide.APPROVED_ALREADY):
            self.approve()
        self.assertEqual(len(journal.actions(self.ctx)), 1)
        journal.take_back(self.ctx, action.id)
        self.assertEqual(guide.state(self.folder), "unapproved")
        self.assertEqual(timeline.read(self.ctx, app="tuner"), [])

    def test_no_take_back_once_the_build_has_gone_on(self):
        """W029: the journal's task rule."""
        self.approve()
        files.write_json(self.ctx.state / "runs.json", {"runs": []})
        action = journal.actions(self.ctx)[0]
        with mock.patch.object(runs, "load", return_value=[{"kind": "execute", "target": "a-tuner", "started": NOW + 60}]):
            with self.assertRaisesRegex(journal.JournalError, "work began"):
                journal.take_back(self.ctx, action.id)

    def test_only_what_the_user_read(self):
        old = self.shown()
        files.write_text(self.folder / "GUIDE.md", GUIDE + "It costs money.\n")
        with self.assertRaisesRegex(work_store.WorkError, "has changed since you opened it"):
            self.approve(shown=old)
        self.assertEqual((guide.state(self.folder), journal.actions(self.ctx)), ("unapproved", []))

    def test_each_reason_to_wait(self):
        """W031, E87: an open question; a guide that isn't there; a work that is gone."""
        self.assertEqual(guide.waits(self.ctx, "tuner", "a-tuner"), "")
        self.set_item(questions=[{"id": "plan-1", "check": "plan", "kind": "money", "text": "Paid?", "answered": None}])
        self.assertEqual(guide.waits(self.ctx, "tuner", "a-tuner"), guide.ASKED)
        with self.assertRaisesRegex(work_store.WorkError, "question"):
            self.approve()
        self.set_item(questions=[{"id": "plan-1", "answered": NOW}])
        self.assertEqual(guide.waits(self.ctx, "tuner", "a-tuner"), "")
        self.assertEqual(guide.waits(self.ctx, "tuner", "no-such"), work_runs.GONE)
        files.unlink(self.folder / "GUIDE.md")
        with self.assertRaisesRegex(work_store.WorkError, "no guide book"):
            self.approve(shown="x")


class WhoMayCheck(Base):
    """Rule 6, safety: nothing gives a strict app's data to the other family without the user's own yes."""

    def setUp(self):
        super().setUp()
        self.strict(strict_from=["quiet"])
        self.run_it()

    def strict(self, *, strict_from=(), privacy_="strict", **own):
        record = {"name": "tuner", "title": "Tuner", "kind": "built_here"}
        if strict_from:
            record["strict_from"] = list(strict_from)
        files.write_json(self.records / "app.json", record)
        files.write_json(self.records / "rules.json", {"rules": {"privacy": privacy_, **own}, "history": []})

    def switch(self):
        return apps.settings_of(self.ctx, "tuner").get("gemini_checks")

    def yes(self):
        return privacy.asked(self.ctx, "tuner", "gemini_checks", True).h

    def skipped(self):
        work_runs.written(self.ctx, self.work(), "plan", "claude")
        self.set_item(checks={"plan": {"at": NOW, "by": "skipped", "run": "strict privacy keeps Gemini out"}})

    def nothing_given(self):
        self.assertIsNot(self.switch(), True)
        self.assertEqual(work_runs.rows(self.item(), "owed"), [])

    def refused(self, error=(rules.RuleError, work_store.WorkError), **more):
        with self.assertRaises(error):
            self.approve(**more)
        self.assertEqual(guide.state(self.folder), "unapproved")
        self.nothing_given()

    def test_no_choice(self):
        """Strict because of another app's data: nothing is chosen for the user."""
        self.skipped()
        self.refused(work_store.WorkError)
        self.refused(work_store.WorkError, h=self.yes())            # a hash alone is no yes

    def test_a_no(self):
        self.skipped()
        self.approve(checks=False, h=self.yes())
        self.assertEqual(guide.state(self.folder), "ok")
        self.nothing_given()
        self.assertEqual(work_runs.table(self.item(), "checks")["plan"]["by"], "skipped")

    def test_a_no_leaves_a_running_build_alone(self):
        with mock.patch.object(runs, "stop_live") as stop:
            self.approve(checks=False)
        stop.assert_not_called()

    def test_a_no_takes_an_earlier_yes_back(self):
        self.strict(strict_from=["quiet"], gemini_checks=True)
        self.approve(checks=False)
        self.assertIsNot(self.switch(), True)

    def test_a_yes_without_the_hash_or_with_another(self):
        """A yes counts only to what was shown: not without it, not to another switch, not to what has changed."""
        self.skipped()
        self.refused(privacy.Stale, checks=True)
        self.refused(privacy.Stale, checks=True, h="0" * 64)
        self.refused(privacy.Stale, checks=True, h=privacy.asked(self.ctx, "tuner", "allow_gemini", True).h)
        old = self.yes()
        self.strict(strict_from=["quiet"], commands=False)
        self.refused(privacy.Stale, checks=True, h=old)

    def test_a_yes_that_is_no_bool_is_a_no(self):
        for value in ("false", "on", 1):
            self.approve(checks=value, h=self.yes())
            self.nothing_given()
            journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)

    def test_while_something_runs(self):
        with mock.patch.object(privacy, "_going", return_value=True):
            self.refused(privacy.Busy, checks=True, h=self.yes())

    def test_a_rule_that_keeps_the_other_family_out(self):
        self.strict(strict_from=["quiet"], gemini_checks="never")
        self.refused(rules.RuleError, checks=True, h=self.yes())
        self.approve(checks=False)
        self.assertEqual(self.switch(), "never")

    def test_an_approval_that_is_refused_presses_nothing(self):
        """An old hash of the guide, an open question, a half guide: the switch isn't touched."""
        h = self.yes()
        self.refused(work_store.WorkError, checks=True, h=h, shown="0" * 16)
        self.set_item(questions=[{"id": "plan-1", "answered": None}])
        self.refused(work_store.WorkError, checks=True, h=h)
        self.set_item(questions=[])
        files.write_text(self.folder / "GUIDE.md", GUIDE + "half")
        self.refused(work_store.WorkError, checks=True, h=h)
        self.assertEqual(journal.actions(self.ctx), [])

    def test_approved_already_presses_nothing(self):
        self.approve(checks=False)
        with self.assertRaises(work_store.WorkError):
            self.approve(checks=True, h=self.yes())
        self.nothing_given()

    def test_a_yes(self):
        """The switch is privacy's, with its own line and Take it back; the skipped plan check is owed, and no check
        rewrites the plan the user has just approved."""
        self.skipped()
        self.approve(checks=True, h=self.yes())
        self.assertEqual((guide.state(self.folder), self.switch()), ("ok", True))
        self.assertEqual([row["key"] for row in work_runs.rows(self.item(), "owed")], ["plan"])
        self.assertEqual(work_runs.table(self.item(), "checks")["plan"]["by"], "owed")
        self.assertEqual([a.kind for a in journal.actions(self.ctx)], ["guide", "privacy"])
        texts = [e["text"] for e in timeline.read(self.ctx, app="tuner")]
        self.assertEqual(len(texts), 2)
        self.assertIn("Gemini", texts[0])
        self.assertEqual([t.phase for t in build.FLOW.tasks(self.ctx, self.ctx.config, NOW)], ["brief"])
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.assertEqual(work_runs.table(self.item(), "checks")["plan"]["by"], "skipped")
        self.assertEqual(work_runs.rows(self.item(), "owed"), [])

    def test_a_checked_plan_is_not_owed(self):
        self.set_item(checks={"plan": {"at": NOW, "by": "claude", "run": "r0"}})
        self.approve(checks=True, h=self.yes())
        self.assertEqual(work_runs.rows(self.item(), "owed"), [])
        self.assertEqual(work_runs.table(self.item(), "checks")["plan"]["by"], "claude")

    def test_strict_by_the_users_own_choice(self):
        """No `strict_from`: approving without a choice goes through and sets nothing."""
        self.strict()
        self.skipped()
        self.approve()
        self.assertEqual(guide.state(self.folder), "ok")
        self.nothing_given()

    def test_an_app_that_is_not_strict_has_no_such_switch(self):
        self.strict(strict_from=["quiet"], privacy_="normal")
        self.skipped()
        self.approve(checks=True)
        self.assertEqual(guide.state(self.folder), "ok")
        self.nothing_given()
        self.assertFalse(queue.checks_allowed(apps.settings_of(self.ctx, "tuner"), "strict"))


if __name__ == "__main__":
    unittest.main()
