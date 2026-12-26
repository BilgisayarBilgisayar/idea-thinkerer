"""flows\\shelf.py (step 37): the shelf, Propose this, Take it off, Give me ideas and the suggestion run. No run starts:
the tests write the file a run would have written, and settle it."""
import support  # noqa: F401

import json
import threading
import unittest
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import phases, queue
from thinkerer.engine.phases import RunResult
from thinkerer.flows import registry, shelf
from thinkerer.store import apps, files, ideas, journal, runs, state

NOW = support.NOW
WEEK = 7 * 86400
BOM = "\ufeff"


class Base(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.now = NOW
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=lambda: self.now)
        (self.root / "ideas" / "proposals").mkdir(parents=True)
        self.inbox()
        self.shelf = self.root / "ideas" / "shelf.md"

    def inbox(self, *lines):
        files.write_text(self.root / "ideas" / "inbox.md",
                         "# Inbox\n\n## Your ideas\n\n" + "".join(f"- {x}\n" for x in lines))

    def lines(self):
        return [o.line for o in shelf.offers(self.ctx)]

    def tasks(self):
        return shelf.FLOW.tasks(self.ctx, self.ctx.config, self.now)

    def task(self):
        task, = self.tasks()
        return task

    def run_with(self, body, stop="finished", task=None):
        task = task or self.task()
        phase = phases.REGISTRY.get(task.phase)
        spec = phases.build_spec(self.ctx, phase, task, failures=0)
        if body is not None:
            files.write_text(spec.wrap_up_writable[0], body)
        return spec, phase.settle(self.ctx, task, RunResult("r", stop, self.now, self.now + 9))


class Offers(Base):
    def test_who_and_when(self):
        """E30: "- line (from X, date)"; only that ending at the very end is the shelf's."""
        files.write_text(self.shelf, "# Shelf\n\n- One (from Claude, 2026-12-26)\n- Two (from my shelf)\n"
                                     "- Three (from Gemini, 2026-01-02)\n  - a note\n")
        got = shelf.offers(self.ctx)
        self.assertEqual([(o.line, o.by, o.day) for o in got],
                         [("One", "Claude", "2026-12-26"), ("Two (from my shelf)", "", ""),
                          ("Three", "Gemini", "2026-01-02")])

    def test_missing_empty_and_broken(self):
        """A missing shelf.md is an empty shelf; a broken one is never overwritten and no run starts."""
        self.assertEqual(self.lines(), [])
        self.shelf.write_bytes(b"\xff\xfe- x\n")
        self.assertEqual(self.lines(), [])
        with self.assertRaises(ideas.IdeaError):
            shelf.add(self.ctx, ["A"], "Claude")
        with self.assertRaises(ideas.IdeaError):
            shelf.give_me_ideas(self.ctx, spawn=lambda cmd: None)
        self.assertEqual(self.tasks(), [])
        self.assertEqual(self.shelf.read_bytes(), b"\xff\xfe- x\n")

    def test_add(self):
        """D2: cleaned, one of a kind, Turkish letters kept; a suffix a run wrote itself is not doubled."""
        n = shelf.add(self.ctx, ["  Işık   günlüğü ", "ışık günlüğü!", "- Yağmur sayacı (from Claude, 2020-01-01)",
                                 "", "...", "x" * 301], "Claude")
        self.assertEqual(n, 2)
        self.assertEqual(self.lines(), ["Işık günlüğü", "Yağmur sayacı"])
        self.assertIn("(from Claude, ", files.read_text(self.shelf))
        self.assertEqual(files.read_text(self.shelf).count("2020-01-01"), 0)
        self.assertEqual(shelf.add(self.ctx, ["IŞIK GÜNLÜĞÜ."], "Gemini"), 0)      # İ/ı: compared as Python folds it

    def test_add_keeps_bom_and_crlf(self):
        """F019: the file's own style stays."""
        self.shelf.write_bytes((BOM + "# Shelf\r\n\r\n- A (from Claude, 2026-01-01)\r\n").encode())
        shelf.add(self.ctx, ["B"], "Claude")
        raw = self.shelf.read_bytes()
        self.assertTrue(raw.startswith((BOM + "# Shelf\r\n").encode()))
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))
        self.assertEqual(self.lines(), ["A", "B"])

    def test_bad_by(self):
        for by in ("", "a, b", "a)\n"):
            with self.subTest(by), self.assertRaises(ValueError):
                shelf.add(self.ctx, ["A"], by)

    def test_two_at_once(self):
        """Two adds under the shelf lock lose nothing."""
        threads = [threading.Thread(target=shelf.add, args=(self.ctx, [f"idea {n}"], "Claude")) for n in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(self.lines()), [f"idea {n}" for n in range(8)])


class Moving(Base):
    def setUp(self):
        super().setUp()
        shelf.add(self.ctx, ["A walk map", "Bir şey"], "Claude")

    def test_propose_this(self):
        """E30: the line goes to the end of Your ideas and off the shelf; nothing else is written up."""
        self.inbox("Mine")
        key = shelf.propose_this(self.ctx, "Bir şey")
        self.assertEqual(ideas.load_inbox(self.ctx), ["Mine", "Bir şey"])
        self.assertEqual((key, self.lines()), (ideas.idea_key("Bir şey"), ["A walk map"]))
        act = journal.actions(self.ctx)[0]
        self.assertEqual(act.task, {"kind": "propose", "target": key})

    def test_propose_this_refuses_what_is_not_there(self):
        with self.assertRaises(ideas.IdeaError):
            shelf.propose_this(self.ctx, "Nothing")
        with self.assertRaises(ideas.IdeaError):
            shelf.take_off(self.ctx, "Nothing")
        self.assertEqual(journal.actions(self.ctx), [])

    def test_crash_between_the_writes(self):
        """A crash after the inbox was written: a second press finishes it, with the line there once."""
        real = files.write_bytes
        calls = []

        def flaky(path, data):
            if str(path).endswith("shelf.md") and not calls:
                calls.append(1)
                raise OSError("disk")
            return real(path, data)

        with mock.patch.object(files, "write_bytes", flaky), self.assertRaises(OSError):
            shelf.propose_this(self.ctx, "A walk map")
        self.assertEqual(ideas.load_inbox(self.ctx), ["A walk map"])
        shelf.propose_this(self.ctx, "A walk map")
        self.assertEqual((ideas.load_inbox(self.ctx), self.lines()), (["A walk map"], ["Bir şey"]))

    def test_crash_while_taking_off(self):
        """What is taken off is remembered first: a crash leaves the line there, and a second press finishes."""
        real = files.write_bytes

        def flaky(path, data):
            if str(path).endswith("shelf.md"):
                raise OSError("disk")
            return real(path, data)

        with mock.patch.object(files, "write_bytes", flaky), self.assertRaises(OSError):
            shelf.take_off(self.ctx, "A walk map")
        self.assertIn("A walk map", self.lines())
        shelf.take_off(self.ctx, "A walk map")
        self.assertEqual(self.lines(), ["Bir şey"])

    def test_take_off_and_back(self):
        """E30: taken off, not offered again; Take it back brings the line and forgets that."""
        before = self.shelf.read_bytes()
        shelf.take_off(self.ctx, "A walk map")
        self.assertEqual((self.lines(), shelf.add(self.ctx, ["a walk map."], "Claude")), (["Bir şey"], 0))
        state.set_meta(self.ctx, "last_suggestion", NOW)        # a background write of meta doesn't matter
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.assertEqual(self.shelf.read_bytes(), before)
        self.assertEqual(files.read_json(self.root / "state" / "shelf.json", None), None)

    def test_a_proposed_line_is_not_offered_again(self):
        shelf.propose_this(self.ctx, "A walk map")
        self.inbox()
        self.assertEqual(shelf.add(self.ctx, ["A walk map"], "Claude"), 0)

    def test_what_is_written_up_is_not_offered_again(self):
        """E30: a proposal's idea, by its line or its title, also when the line has left the inbox."""
        for folder, line, title in ((self.root / "ideas" / "proposals", "A tea timer", "Kettle"),
                                    (self.root / "projects" / "demo" / "proposals", "Week view", "Weeks")):
            files.write_text(folder / f"{title.lower()}.md", f'# {title}\nStatus: APPROVED\nInbox line: "{line}"\n')
        self.assertEqual(shelf.add(self.ctx, ["a tea timer.", "Kettle", "week view", "WEEKS", "New"], "Claude"), 1)
        self.assertEqual(self.lines()[-1], "New")

    def test_a_broken_taken_off_list_is_kept_aside(self):
        path = self.root / "state" / "shelf.json"
        files.write_text(path, "{")
        shelf.take_off(self.ctx, "A walk map")
        self.assertTrue(list((self.root / "state").glob("shelf.json.broken-*")))
        self.assertEqual(shelf.add(self.ctx, ["A walk map"], "Claude"), 0)


class Due(Base):
    def test_when(self):
        """I011: only with every idea written up, the weekly number allowing and under 12 offers."""
        task = self.task()
        self.assertEqual((task.kind, task.target, task.phase, task.cost, task.band), ("suggest", "", "suggest", 4.0, 12))
        self.inbox("A")
        self.assertEqual(self.tasks(), [])
        ideas.link(self.ctx, "A", proposal="a.md")
        self.assertEqual(len(self.tasks()), 1)
        self.ctx.config["runs"]["claude_suggestions_per_week"] = 0
        self.assertEqual(self.tasks(), [])
        self.ctx.config["runs"]["claude_suggestions_per_week"] = 7
        state.set_meta(self.ctx, "last_suggestion", NOW - 86400 + 5)
        self.assertEqual(self.tasks(), [])
        state.set_meta(self.ctx, "last_suggestion", NOW - 86400)
        self.assertEqual(len(self.tasks()), 1)

    def test_a_clock_that_was_wrong_or_a_broken_time(self):
        for bad in (NOW + 10 * WEEK, "x", True, float("nan"), -1):
            with self.subTest(str(bad)):
                state.set_meta(self.ctx, "last_suggestion", bad)
                self.assertEqual(len(self.tasks()), 1)

    def test_no_run_while_the_links_cannot_be_read(self):
        files.write_text(self.root / "ideas" / "inbox.json", "{")
        self.assertEqual(self.tasks(), [])

    def test_tries(self):
        """I011: not after its tries run out; an asked run counts its own, and Give me ideas resets them."""
        self.assertEqual(self.task().phase, "suggest")
        phase = phases.REGISTRY.get("suggest")
        runs.set_tries(self.ctx, phase.tries_key(self.task()), 2)
        self.assertEqual(self.tasks(), [])
        runs.set_tries(self.ctx, "suggest:asked", 2)
        state.set_meta(self.ctx, "ideas_asked", NOW)
        self.assertEqual(self.tasks(), [])
        shelf.give_me_ideas(self.ctx, spawn=lambda cmd: None)
        task = self.task()
        self.assertEqual((task.target, phase.tries_key(task)), ("asked", "suggest:asked"))

    def test_pressed_twice_is_one_run(self):
        """Q029: asked for by name, so no hold keeps it back."""
        started = []
        shelf.give_me_ideas(self.ctx, spawn=started.append)
        shelf.give_me_ideas(self.ctx, spawn=started.append)
        self.assertEqual(len(self.tasks()), 1)
        self.assertEqual(started[0][-4:], ["--only", "suggest", "--target", "asked"])
        files.write_json(self.ctx.state / "hold.json", {"suggest:": "no"})
        got = queue.build(self.ctx, [shelf.FLOW], queue.Options(only="suggest", target="asked"), cfg=self.ctx.config,
                          reading=None, now=NOW, gemini_read=lambda: None)
        self.assertEqual(len(got.tasks), 1)


class TheRun(Base):
    def test_what_it_may(self):
        """D2: Claude only, one file of its own, no shell; inbox and about-me can't be changed."""
        phase = phases.REGISTRY.get("suggest")
        self.assertIsNone(phase.job)
        spec, _done = self.run_with("- One\n")
        self.assertEqual(spec.writable, spec.wrap_up_writable)
        self.assertEqual(sorted(spec.tools), ["Glob", "Grep", "Read", "Write"])
        self.assertEqual(spec.cwd, self.ctx.ideas)
        self.assertEqual(spec.kind, "suggest")
        self.assertIn(spec.writable[0], spec.prompt)
        self.assertNotIn("{{", spec.prompt)
        for name in ("inbox.md", "about-me.md", "shelf.md"):
            self.assertTrue([d for d in spec.deny if d.startswith("Edit(") and d.endswith(f"/ideas/{name})")], name)

    def test_nothing_that_names_a_strict_app(self):
        """E32: by name or title, in any form; and nothing at all while which apps are strict isn't known."""
        apps.save_app(self.ctx, {"name": "quiet_lab", "title": "Night Watch", "kind": "built_here"})
        files.write_text(self.root / "projects.toml", "[projects.quiet_lab]\nprivacy = \"strict\"\n")
        body = "- A page for quiet-lab\n- Like the night  WATCH\n- Plain\n"
        self.run_with(body)
        self.assertEqual(self.lines(), ["Plain"])
        self.now += 8 * 86400
        files.write_text(self.root / "projects.toml", "[projects")
        self.assertFalse(self.run_with("- Other\n")[1].ok)
        self.assertEqual(self.lines(), ["Plain"])

    def test_ideas_added_while_an_action_ends(self):
        """E33: Take it back on Take off never takes the run's new line away."""
        shelf.add(self.ctx, ["Old one"], "Claude")
        task = self.task()
        done = support.as_an_action_ends(lambda: shelf.take_off(self.ctx, "Old one"),
                                         lambda: self.run_with("- Brand new\n", task=task)[1])
        self.assertTrue(done.ok)
        with self.assertRaises(journal.JournalError):
            journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.assertEqual(self.lines(), ["Brand new"])

    def test_a_settle_that_cannot_have_the_lock(self):
        """The record says so, and the run is still due."""
        task = self.task()
        with support.journal_held(self.ctx):
            _spec, done = self.run_with("- One\n", task=task)
        self.assertEqual((done.ok, done.note, self.lines()), (False, registry.BUSY, []))
        self.assertEqual(len(self.tasks()), 1)

    def test_three_at_most(self):
        _spec, done = self.run_with("Here:\n- One\n- Two\n- Three\n- Four\n")
        self.assertTrue(done.ok)
        self.assertEqual(self.lines(), ["One", "Two", "Three"])
        self.assertEqual(state.meta(self.ctx)["last_suggestion"], NOW)

    def test_nothing_new_is_a_failed_try(self):
        for body in (None, "", "no bullets", "- " + "x" * 301):
            with self.subTest(str(body)[:10]):
                _spec, done = self.run_with(body)
                self.assertFalse(done.ok)
                self.assertNotIn("last_suggestion", state.meta(self.ctx))

    def test_a_stale_file_is_removed(self):
        spec, _done = self.run_with(None)
        files.write_text(spec.writable[0], "- stale\n")
        _spec, done = self.run_with(None)
        self.assertFalse(done.ok)
        self.assertEqual(self.lines(), [])

    def test_cut_short_adds_nothing_and_a_wrap_up_counts(self):
        _spec, done = self.run_with("- One\n", stop="killed: quota")
        self.assertFalse(done.ok)
        self.assertEqual(self.lines(), [])
        _spec, done = self.run_with("- One\n", stop="wrap-up: quota")
        self.assertTrue(done.ok)

    def test_asked_leaves_the_weekly_time_alone(self):
        state.set_meta(self.ctx, "last_suggestion", NOW - 100)
        shelf.give_me_ideas(self.ctx, spawn=lambda cmd: None)
        _spec, done = self.run_with("- One\n")
        self.assertTrue(done.ok)
        meta = state.meta(self.ctx)
        self.assertEqual((meta["last_suggestion"], "ideas_asked" in meta), (NOW - 100, False))

    def test_a_failed_asked_run_stays_asked(self):
        shelf.give_me_ideas(self.ctx, spawn=lambda cmd: None)
        self.run_with("")
        self.assertIn("ideas_asked", state.meta(self.ctx))

    def test_the_flow_is_registered_without_a_stage(self):
        self.assertIn(shelf.FLOW, registry.flows())
        self.assertEqual((dict(shelf.FLOW.stages), list(shelf.FLOW.things(self.ctx))), ({}, []))


if __name__ == "__main__":
    unittest.main()
