"""Acceptance tests of step 37 (G5 brief, recipe 1.4): the shelf and taste.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
No run starts: the tests write the file a run would have written, and settle it.
"""
import support  # noqa: F401

import unittest

if not (support.CODE / "steps" / "37-report.md").exists():
    raise unittest.SkipTest("step 37 isn't built yet (no v2\\steps\\37-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import phases, queue  # noqa: E402
from thinkerer.engine.phases import RunResult  # noqa: E402
from thinkerer.flows import about_me, proposal, shelf, taste  # noqa: E402
from thinkerer.store import files, ideas, journal  # noqa: E402

NOW = support.NOW
WEEK = 7 * 86400
ABOUT = ("# About me\n\n## Work\n- I play the piano.\n\n## Taste\n- old line\n\n## How proposals use this profile\nShort.\n")
OFFERS = "- A metronome that listens\n- A map of my walks\n- A log of what I read\n"


class Bed(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.now = NOW
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=lambda: self.now)
        self.ctx.config.setdefault("wishes", {})["guesses"] = 0
        (self.root / "ideas" / "proposals").mkdir(parents=True)
        self.inbox()
        self.about = self.root / "ideas" / "about-me.md"
        files.write_text(self.about, ABOUT)

    def inbox(self, *lines):
        files.write_text(self.root / "ideas" / "inbox.md", "# Inbox\n\n## Your ideas\n\n" + "".join(f"- {x}\n" for x in lines))

    def run_of(self, flow, kind, body):
        """The task of this kind, run by a fake that writes the one file it may write."""
        task, = [t for t in flow.tasks(self.ctx, self.ctx.config, self.now) if t.kind == kind]
        phase = phases.REGISTRY.get(task.phase)
        spec = phases.build_spec(self.ctx, phase, task, failures=0)
        self.assertEqual(len(spec.wrap_up_writable), 1)
        self.assertNotIn(str(self.about).lower(), [p.lower() for p in spec.writable])
        if body is not None:
            files.write_text(spec.wrap_up_writable[0], body)
        return spec, phase.settle(self.ctx, task, RunResult("r", "finished", self.now, self.now + 9))


class Shelf(Bed):
    def lines(self):
        return [o.line for o in shelf.offers(self.ctx)]

    def due(self):
        return [t.kind for t in shelf.FLOW.tasks(self.ctx, self.ctx.config, self.now)]

    def test_a_weeks_run_fills_the_shelf_and_proposes_nothing(self):
        """D2, I011: three offers with who and when; nothing in the inbox, no proposal; the next one in a week."""
        spec, done = self.run_of(shelf.FLOW, "suggest", OFFERS)
        self.assertTrue(done.ok)
        self.assertEqual(self.lines(), ["A metronome that listens", "A map of my walks", "A log of what I read"])
        first = shelf.offers(self.ctx)[0]
        self.assertEqual((first.by, len(first.day)), ("Claude", 10))
        self.assertEqual((ideas.load_inbox(self.ctx), ideas.load_proposals(self.ctx)), ([], []))
        self.assertEqual(self.due(), [])
        self.now += WEEK + 60
        self.assertEqual(self.due(), ["suggest"])

    def test_only_when_every_idea_is_written_up(self):
        self.inbox("A piano practice app")
        self.assertEqual(self.due(), [])

    def test_propose_this_and_take_it_back(self):
        """E30: the line moves to your ideas and goes the way of any idea; Take it back moves it back."""
        shelf.add(self.ctx, ["A map of my walks", "A log (from my shelf)"], "Claude")
        before = (self.root / "ideas" / "shelf.md").read_bytes()
        key = shelf.propose_this(self.ctx, "A map of my walks")
        self.assertEqual((ideas.load_inbox(self.ctx), self.lines()), (["A map of my walks"], ["A log (from my shelf)"]))
        self.assertEqual(key, ideas.idea_key("A map of my walks"))
        self.assertEqual([t.kind for t in proposal.FLOW.tasks(self.ctx, self.ctx.config, self.now)], ["propose"])
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.assertEqual((ideas.load_inbox(self.ctx), (self.root / "ideas" / "shelf.md").read_bytes()), ([], before))

    def test_what_was_taken_off_or_is_there_isnt_offered_again(self):
        self.assertEqual(shelf.add(self.ctx, ["One", "Two", "one."], "Claude"), 2)
        shelf.take_off(self.ctx, "One")
        self.inbox("Three")
        ideas.link(self.ctx, "Three", proposal="three.md")
        self.assertEqual(shelf.add(self.ctx, ["ONE", "Two", "Three", "Four"], "Claude"), 1)
        self.assertEqual(self.lines(), ["Two", "Four"])
        _spec, done = self.run_of(shelf.FLOW, "suggest", "- Two\n- One\n")
        self.assertFalse(done.ok)

    def test_give_me_ideas(self):
        """Asked for: one run, also inside the week. A hold keeps the weekly one back, never one asked for by hand (Q029)."""
        def planned():
            return [t.kind for t in queue.build(self.ctx, [shelf.FLOW], queue.Options(), cfg=self.ctx.config, reading=None,
                                                now=self.now, gemini_read=lambda: None).tasks]

        files.write_json(self.ctx.state / "hold.json", {"suggest:": "not this month"})
        self.assertEqual((self.due(), planned()), (["suggest"], []))
        self.run_of(shelf.FLOW, "suggest", OFFERS)
        started = []
        shelf.give_me_ideas(self.ctx, spawn=started.append)
        self.assertEqual(len(started), 1)
        self.assertIn("suggest", started[0])
        self.assertEqual(planned(), ["suggest"])
        self.run_of(shelf.FLOW, "suggest", "- A fourth idea\n")
        self.assertEqual(self.due(), [])

    def test_a_full_shelf_waits(self):
        shelf.add(self.ctx, [f"idea number {n}" for n in range(12)], "Claude")
        self.assertEqual(self.due(), [])


class Taste(Bed):
    def pick(self):
        taste.note_pick(self.ctx, "demo", self.root / "projects" / "demo" / "work" / "x", [2], "the quiet one", {})

    def test_the_section_is_all_that_changes(self):
        """S027, stronger: the run can't write about-me.md; a change the user makes meanwhile is still there."""
        self.assertEqual([t.kind for t in taste.FLOW.tasks(self.ctx, self.ctx.config, self.now)], [])
        self.pick()
        self.assertEqual(len(taste.pending(self.ctx)), 1)
        files.write_text(self.about, ABOUT.replace("I play", "I also play"))
        _spec, done = self.run_of(taste.FLOW, "taste", "- likes quiet pages\n")
        self.assertTrue(done.ok)
        self.assertEqual(files.read_text(self.about),
                         ABOUT.replace("I play", "I also play").replace("- old line", "- likes quiet pages"))
        self.assertEqual(taste.pending(self.ctx), [])
        self.assertEqual(taste.FLOW.tasks(self.ctx, self.ctx.config, self.now), [])

    def test_a_body_that_isnt_a_section_is_a_failed_try(self):
        """Empty, far too long, or with a heading of its own: nothing changes and the notes wait."""
        self.pick()
        for body in (None, " \n", "x" * 12_001, "- a\n## Work\n- I don't play\n", "# About me\n"):
            with self.subTest(str(body)[:20]):
                _spec, done = self.run_of(taste.FLOW, "taste", body)
                self.assertFalse(done.ok)
                self.assertEqual(files.read_text(self.about), ABOUT)
        self.assertEqual(len(taste.pending(self.ctx)), 1)

    def test_a_section_is_put_in_its_place(self):
        """A missing one goes above the last section; line ends stay; a missing file is made."""
        self.about.write_bytes(ABOUT.replace("\n", "\r\n").encode())
        about_me.put(self.ctx, "What your chats show", "- short answers")
        raw = self.about.read_bytes()
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))
        now = files.read_text(self.about).replace("\r\n", "\n")
        self.assertLess(now.index("## Taste"), now.index("## What your chats show"))
        self.assertLess(now.index("## What your chats show"), now.index("## How proposals use this profile"))
        self.assertEqual(about_me.section(now, "What your chats show").strip(), "- short answers")
        self.assertEqual(about_me.without(now, "What your chats show").split(), ABOUT.split())
        self.about.unlink()
        about_me.put(self.ctx, "Taste", "- quiet")
        self.assertEqual(about_me.section(files.read_text(self.about), "Taste").strip(), "- quiet")


if __name__ == "__main__":
    unittest.main()
