"""Acceptance tests of step 110 (G5 brief, recipe 1.4): the pretend user, and playing an app in words.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
Claude is a fake function that writes reply.md; nothing real starts.
"""
import support  # noqa: F401

import json
import unittest

if not (support.CODE / "steps" / "110-report.md").exists():
    raise unittest.SkipTest("step 110 isn't built yet (no v2\\steps\\110-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import lanes, phases, trigger, usage  # noqa: E402
from thinkerer.engine.phases import RunResult  # noqa: E402
from thinkerer.engine.usage import Reading, Window  # noqa: E402
from thinkerer.flows import reply, wishes  # noqa: E402
from thinkerer.store import files, ideas, journal, timeline  # noqa: E402

NOW = support.NOW
PIANO = "A piano practice app"
KEY = ideas.idea_key(PIANO)
ALL = [1, 2, 3, 4, 5]
LAYOUT, COLOUR, MONEY = "What opens first?", "How are the keys marked?", "Does it cost anything?"
ORDINARY = ("What I understood: You want a metronome.\nAnswer: none\nWhat will happen: It gets one.\nOutcome: confirm\n"
            "Do it now: no\nRule: none\n")


def right(*marks):
    return [{"right": m, "idea": f"i{n}", "at": NOW - 100 + n} for n, m in enumerate(marks)]


class Pretending(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        (self.root / "ideas" / "proposals").mkdir(parents=True)
        files.write_text(self.root / "ideas" / "inbox.md", f"# Inbox\n\n## Your ideas\n\n- {PIANO}\n")
        usage.save(self.ctx.state, Reading(Window(50.0, NOW + 7200, ""), Window(10.0, NOW + 300_000), NOW))

    def settle(self, answer):
        task, = wishes.FLOW.tasks(self.ctx, self.ctx.config, NOW)
        done = phases.REGISTRY.get(task.phase).settle(self.ctx, task, RunResult("r", "finished", NOW, NOW + 9, reply=answer))
        return task, done

    def lined_up(self):
        for n in ALL:
            self.settle(f"- opens first: a list\n- remembers: the last piece\n- doesn't do: number {n}\n")
        points = [{"kind": k, "text": t, "options": [{"text": "yes, so", "guesses": [1, 2, 3]}, {"text": "no, so", "guesses": [4, 5]}]}
                  for k, t in (("layout", LAYOUT), ("looks", COLOUR), ("money", MONEY))]
        self.settle("```json\n" + json.dumps({"points": points}) + "\n```")
        return {p.text: p.id for p in wishes.load(self.ctx, KEY).points}

    def pretended(self, sure=True, option="b"):
        ids = self.lined_up()
        self.assertEqual(wishes.asked(wishes.load(self.ctx, KEY)), [])
        task, done = self.settle("```json\n" + json.dumps({"answers": [
            {"point": i, "option": option, "sure": sure, "from": "you picked it twice"} for i in ids.values()]}) + "\n```")
        self.assertEqual((task.phase, done.ok), ("pretend", True))
        return ids

    def known(self, **kinds):
        files.write_json(self.root / "ideas" / "known.json", kinds)

    def state(self, text):
        return next(p for p in wishes.load(self.ctx, KEY).points if p.text == text)

    def test_when_it_may_answer_alone(self):
        """E78: nine of the last ten, ten at least, and never what is always asked."""
        yes, no = [True], [False]
        for name, marks, may in (("nine of ten", yes * 9 + no, True), ("eight of ten", yes * 8 + no * 2, False),
                                 ("nine in all", yes * 9, False), ("old mistakes", no * 5 + yes * 10, True),
                                 ("new mistakes", yes * 18 + no * 2, False)):
            with self.subTest(name):
                self.assertIs(wishes.may_answer({"layout": right(*marks)}, "layout"), may)
        for kind in (*wishes.ALWAYS_ASKED, "weather"):
            self.assertIs(wishes.may_answer({kind: right(*yes * 20)}, kind), False)

    def test_a_sure_answer_in_a_kind_it_knows_settles_the_point(self):
        """The others are asked, with its answer written down; its answer is there before the user is asked anything."""
        self.known(layout=right(*[True] * 10), money=right(*[True] * 20))
        self.pretended()
        point = self.state(LAYOUT)
        self.assertEqual((point.source, point.answer["option"], point.pretend["from"]), ("knew", "b", "you picked it twice"))
        asked = wishes.asked(wishes.load(self.ctx, KEY))
        self.assertEqual([(p.text, p.pretend["option"]) for p in asked], [(MONEY, "b"), (COLOUR, "b")])

    def test_an_unsure_one_settles_nothing(self):
        self.known(layout=right(*[True] * 10))
        self.pretended(sure=False)
        self.assertEqual(len(wishes.asked(wishes.load(self.ctx, KEY))), 3)

    def test_it_must_answer_every_open_point(self):
        ids = self.lined_up()
        _task, done = self.settle("```json\n" + json.dumps({"answers": [
            {"point": ids[LAYOUT], "option": "a", "sure": True, "from": "x"}]}) + "\n```")
        self.assertFalse(done.ok)
        self.assertEqual(wishes.asked(wishes.load(self.ctx, KEY)), [])

    def test_what_counts_as_right(self):
        """The user's own choice counts, "You decide" doesn't, their own words are a miss; Take it back takes the count back."""
        ids = self.pretended()
        seq = wishes.answer(self.ctx, KEY, {ids[LAYOUT]: {"option": "b"}, ids[COLOUR]: {"text": "by colour"},
                                            ids[MONEY]: {"option": "decide"}})
        self.assertEqual({k: [e["right"] for e in v] for k, v in wishes.load_known(self.ctx).items() if v},
                         {"layout": [True], "looks": [False]})
        journal.take_back(self.ctx, journal.action_of(self.ctx, seq, idea=KEY).id)
        self.assertFalse(any(wishes.load_known(self.ctx).values()))
        self.assertEqual(len(wishes.asked(wishes.load(self.ctx, KEY))), 3)

    def test_what_it_knew_can_be_set_right(self):
        """A later change is one miss, once."""
        self.known(layout=right(*[True] * 10))
        ids = self.pretended()
        wishes.change_answer(self.ctx, KEY, ids[LAYOUT], {"option": "a"})
        self.assertEqual((self.state(LAYOUT).source, self.state(LAYOUT).answer["option"]), ("said", "a"))
        self.assertEqual([e["right"] for e in wishes.load_known(self.ctx)["layout"]], [True] * 10 + [False])
        wishes.change_answer(self.ctx, KEY, ids[LAYOUT], {"option": "b"})
        self.assertEqual(len(wishes.load_known(self.ctx)["layout"]), 11)

    def test_a_broken_file_knows_nothing(self):
        (self.root / "ideas" / "known.json").write_text("{", encoding="utf-8")
        self.assertFalse(any(wishes.load_known(self.ctx).values()))
        self.pretended()
        self.assertEqual(len(wishes.asked(wishes.load(self.ctx, KEY))), 3)

    # ---- playing it in words (E80)

    def answered_with(self, text):
        self.specs = []

        def claude_run(ctx, spec, cfg, **kw):
            self.specs.append(spec)
            (spec.cwd / "reply.md").write_text(text, encoding="utf-8")
            return RunResult("20270115-080001-reply", "finished", NOW, NOW + 9, exit_code=0, usage_before=50.0,
                             usage_after=51.0, session_id="s")

        world = trigger.World(online=lambda: True, last_activity=lambda ctx: None, probe=lambda ctx: (None, "no"),
                              claude_run=claude_run, gemini_read=lambda: None, ubuntu=lambda ctx, now: {},
                              find_claude=lambda: None, heartbeat_problem=lambda ctx: None, find_agy=lambda: None,
                              ubuntu_cached=lambda ctx: {}, spawn=lambda ctx: None, start_reply=lambda ctx, target: None)
        reply.run(self.ctx, KEY, trigger.Hooks(), world, lane_wait=0.0)
        return timeline.read(self.ctx, idea=KEY)[-1]

    def test_playing_settles_what_the_user_said(self):
        """An answer to an open point, and a new wish; what is always asked still is; the run can only write its reply."""
        ids = self.pretended()
        wishes.play(self.ctx, KEY, "I open it and see my pieces, and it costs nothing", spawn=lambda command: None)
        last = self.answered_with(f"What you see: Your pieces, newest first.\nAnswers:\n- {ids[LAYOUT]}: a\n- {ids[MONEY]}: a\n"
                                  "- p99: a\nNoted:\n- wording: pieces are called songs\n")
        self.assertIn("Your pieces, newest first.", last["text"])
        self.assertEqual((self.state(LAYOUT).source, self.state(LAYOUT).answer["option"]), ("said", "a"))
        self.assertEqual([p.text for p in wishes.asked(wishes.load(self.ctx, KEY))], [MONEY, COLOUR])
        self.assertIn("pieces are called songs", wishes.points_text(wishes.load(self.ctx, KEY)))
        self.assertFalse(any(wishes.load_known(self.ctx).values()))
        spec, = self.specs
        self.assertEqual(([str(spec.cwd / "reply.md")], [], False), (spec.writable, spec.add_dirs, spec.shell))

    def test_an_ordinary_message_among_them_is_answered_as_one(self):
        """A wish is never lost in a play."""
        self.pretended()
        wishes.play(self.ctx, KEY, "I press play", spawn=lambda command: None)
        reply.send(self.ctx, lanes.Owner(idea=KEY), "And it needs a metronome", spawn=lambda command: None)
        last = self.answered_with(ORDINARY)
        self.assertEqual((last["kind"], last["outcome"]), ("reply", "confirm"))


if __name__ == "__main__":
    unittest.main()
