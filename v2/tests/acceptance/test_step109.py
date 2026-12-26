"""Acceptance tests of step 109 (G5 brief, recipe 1.4): guesses and open points.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
No run starts: each test settles what a run would have answered. Once step 110 is built the pretend user answers in
between; `through` lets it, unsure of everything, so these tests hold before and after it.
"""
import support  # noqa: F401

import json
import unittest

if not (support.CODE / "steps" / "109-report.md").exists():
    raise unittest.SkipTest("step 109 isn't built yet (no v2\\steps\\109-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import phases  # noqa: E402
from thinkerer.engine.phases import RunResult  # noqa: E402
from thinkerer.flows import proposal, wishes  # noqa: E402
from thinkerer.store import apps, files, ideas, journal, runs, timeline  # noqa: E402

NOW = support.NOW
PIANO = "A piano practice app"
KEY = ideas.idea_key(PIANO)
ALL = [1, 2, 3, 4, 5]


def point(kind, text, *options):
    return {"kind": kind, "text": text, "visual": False, "options": [{"text": t, "guesses": g} for t, g in options]}


OPENS = point("layout", "What opens first?", ("today's list", [1, 2, 3]), ("a calendar", [4, 5]))
SAVES = point("timing", "When does it save?", ("at once", ALL))
COSTS = point("money", "Does it cost anything?", ("nothing", ALL))
LOOPS = point("scope", "Can it loop a hard part?", ("it loops a hard part", [2]))


def lineup(*points):
    return "Here it is.\n\n```json\n" + json.dumps({"points": list(points)}) + "\n```\n"


def guess(n):
    return f"- opens first: today's list\n- remembers: the last piece\n- doesn't do: marker-{n}\n"


class Wishing(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        (self.root / "ideas" / "proposals").mkdir(parents=True)
        self.inbox(PIANO)

    def inbox(self, *lines):
        files.write_text(self.root / "ideas" / "inbox.md", "# Inbox\n\n## Your ideas\n\n" + "".join(f"- {x}\n" for x in lines))

    def tasks(self):
        return wishes.FLOW.tasks(self.ctx, self.ctx.config, NOW)

    def proposing(self):
        return [t.data["line"] for t in proposal.FLOW.tasks(self.ctx, self.ctx.config, NOW) if t.kind == "propose"]

    def spec(self, task):
        return phases.build_spec(self.ctx, phases.REGISTRY.get(task.phase), task, failures=0)

    def settle(self, task, answer, stop="finished"):
        return phases.REGISTRY.get(task.phase).settle(self.ctx, task, RunResult("r", stop, NOW, NOW + 9, reply=answer))

    def through(self, *points, key=KEY):
        """Five guesses, the line-up, and the pretend user when it is there."""
        for n in ALL:
            task, = self.tasks()
            self.assertEqual((task.phase, task.step, task.target), ("guess", n, key))
            self.assertTrue(self.settle(task, guess(n)).ok)
        task, = self.tasks()
        self.assertEqual(task.phase, "lineup")
        self.assertTrue(self.settle(task, lineup(*points)).ok)
        for task in self.tasks():
            self.assertEqual(task.phase, "pretend")
            still = [p.id for p in wishes.load(self.ctx, key).points if p.state == "open"]
            self.assertTrue(self.settle(task, "```json\n" + json.dumps({"answers": [
                {"point": i, "option": "a", "sure": False, "from": "a guess"} for i in still]}) + "\n```").ok)
        return wishes.load(self.ctx, key)

    def test_what_the_program_makes_of_five_guesses(self):
        """E77: all agree: settled; they differ: open; only one had it: a suggestion; money is asked even when all agree."""
        w = self.through(OPENS, SAVES, COSTS, LOOPS)
        self.assertEqual({p.text: p.state for p in w.points if p.text != LOOPS["text"]},
                         {OPENS["text"]: "open", SAVES["text"]: "settled", COSTS["text"]: "open"})
        self.assertEqual(w.suggestions, ("it loops a hard part",))
        self.assertEqual([p.text for p in wishes.asked(w)], [COSTS["text"], OPENS["text"]])
        self.assertEqual(self.proposing(), [])
        self.assertEqual(len(w.guesses), 5)

    def test_a_guess_is_made_alone_and_with_nothing_in_its_hands(self):
        """No tools, nothing to write, no folder; and no guess hears of another one."""
        for n in ALL:
            task, = self.tasks()
            spec = self.spec(task)
            self.assertEqual((spec.tools, spec.writable, spec.add_dirs, spec.shell, spec.network), ([], [], [], False, {}))
            self.assertNotIn("marker-", spec.prompt)
            self.assertIn(PIANO, spec.prompt)
            self.settle(task, guess(n))
        task, = self.tasks()
        spec = self.spec(task)
        self.assertEqual(spec.tools, [])
        for n in ALL:
            self.assertIn(f"marker-{n}", spec.prompt)

    def test_seven_at_most_and_what_is_always_asked_is_never_decided(self):
        """Nine money points: seven are asked, two are left for the guide book. Nine others with money: three are decided."""
        w = self.through(*[point("money", f"Money {n}?", ("a", [1, 2]), ("b", [3, 4, 5])) for n in range(9)])
        self.assertEqual(len(wishes.asked(w)), 7)
        self.assertEqual([p.state for p in w.points].count("later"), 2)
        self.assertFalse([p for p in w.points if p.source == "decided"])
        tuner = "A guitar tuner"
        self.inbox(tuner)
        w2 = self.through(*[point("flow", f"Flow {n}?", ("a", [1, 2]), ("b", [3, 4, 5])) for n in range(9)], COSTS,
                          key=ideas.idea_key(tuner))
        self.assertEqual([p.text for p in wishes.asked(w2)], [COSTS["text"], *(f"Flow {n}?" for n in range(6))])
        self.assertEqual([p.text for p in w2.points if p.source == "decided"], [f"Flow {n}?" for n in range(6, 9)])

    def test_a_line_up_that_cannot_be_right(self):
        """A program decides, so what it can't read it sends back."""
        good = [OPENS, SAVES]
        for name, text in {
                "no block": "nothing", "two blocks": lineup(*good) + lineup(*good), "no points": lineup(),
                "an unknown kind": lineup(point("mood", "How?", ("a", [1, 2]), ("b", [3]))),
                "a guess that isn't there": lineup(point("flow", "How?", ("a", [1, 6]), ("b", [3]))),
                "a guess on both sides": lineup(point("flow", "How?", ("a", [1, 2]), ("b", [2, 3]))),
                "five options": lineup(point("flow", "How?", *[(str(n), [n]) for n in ALL])),
                "no option": lineup(point("flow", "How?")), "an empty text": lineup(point("flow", " ", ("a", [1, 2]))),
                "too long": lineup(point("flow", "x" * 201, ("a", [1, 2])))}.items():
            with self.subTest(name), self.assertRaises(wishes.BadAnswer):
                wishes.parse_lineup(text, 5)

    def test_answering(self):
        """The user's answers and words are kept, the proposal is written with them, and Take it back undoes it."""
        w = self.through(OPENS, SAVES, COSTS)
        ids = {p.text: p.id for p in w.points}
        path = wishes.path(self.ctx, KEY)
        before = path.read_bytes()
        for bad in ({"p99": {"option": "a"}}, {ids[OPENS["text"]]: {"option": "z"}}, {}):
            with self.assertRaises(ValueError):
                wishes.answer(self.ctx, KEY, {**bad})
        self.assertEqual((path.read_bytes(), timeline.read(self.ctx, idea=KEY)), (before, []))
        seq = wishes.answer(self.ctx, KEY, {ids[OPENS["text"]]: {"option": "a"}})
        self.assertEqual([p.text for p in wishes.asked(wishes.load(self.ctx, KEY))], [COSTS["text"]])
        self.assertEqual(self.proposing(), [])
        act = journal.action_of(self.ctx, seq, idea=KEY)
        self.assertEqual(act.task, {"kind": "propose", "target": KEY})
        journal.take_back(self.ctx, act.id)
        self.assertEqual((path.read_bytes(), timeline.read(self.ctx, idea=KEY)), (before, []))
        wishes.answer(self.ctx, KEY, {ids[OPENS["text"]]: {"option": "decide"},
                                      ids[COSTS["text"]]: {"text": "free, and no account"}})
        sources = {p.text: p.source for p in wishes.load(self.ctx, KEY).points}
        self.assertEqual((sources[OPENS["text"]], sources[COSTS["text"]]), ("decided", "said"))
        self.assertEqual(self.proposing(), [PIANO])
        task, = [t for t in proposal.FLOW.tasks(self.ctx, self.ctx.config, NOW) if t.kind == "propose"]
        prompt = self.spec(task).prompt
        self.assertIn("free, and no account", prompt)
        self.assertIn(SAVES["text"], prompt)

    def test_needs_you(self):
        """One stage for the idea, with how many questions there are."""
        self.through(OPENS, SAVES, COSTS)
        stage, = [s for s in (wishes.FLOW.stage(self.ctx, t) for t in wishes.FLOW.things(self.ctx)) if s.waits_for == "user"]
        self.assertEqual((stage.name, stage.urgency, stage.link), ("idea_points", 5, f"/idea/{KEY}#points"))
        self.assertIn("2 questions", stage.ask)

    def test_the_old_way_is_always_open(self):
        """No guesses wanted, Just write it, and two failed tries: the proposal is written as in v1."""
        self.ctx.config["wishes"]["guesses"] = 0
        self.assertEqual((self.tasks(), self.proposing()), ([], [PIANO]))
        self.ctx.config["wishes"]["guesses"] = 5
        task, = self.tasks()
        self.assertFalse(self.settle(task, "I don't know.").ok)
        for _ in range(self.ctx.config["runs"]["max_attempts"]):
            runs.note_try(self.ctx, phases.REGISTRY.get("guess").tries_key(task), "count")
        self.assertEqual((self.tasks(), self.proposing()), ([], [PIANO]))

    def test_just_write_it(self):
        self.through(OPENS, COSTS)
        wishes.just_write(self.ctx, KEY)
        w = wishes.load(self.ctx, KEY)
        self.assertTrue(w.skipped)
        self.assertEqual((wishes.asked(w), self.tasks(), self.proposing()), ([], [], [PIANO]))

    def test_ideas_that_wait_count_as_open(self):
        """Ten ideas don't become seventy questions; and an idea about an app is never guessed at."""
        self.ctx.config["runs"]["max_open_proposals"] = 1
        self.inbox(PIANO, "A guitar tuner")
        self.through(OPENS)
        self.assertEqual((self.tasks(), self.proposing()), ([], []))
        self.ctx.config["runs"]["max_open_proposals"] = 5
        apps.save_app(self.ctx, {"name": "demo", "title": "Demo", "kind": "built_here"})
        self.inbox(PIANO, "Make `demo` faster")
        self.assertEqual((self.tasks(), self.proposing()), ([], ["Make `demo` faster"]))


if __name__ == "__main__":
    unittest.main()
