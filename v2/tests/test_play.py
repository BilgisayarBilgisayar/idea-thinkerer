"""flows\\wishes.py (step 110): the pretend user, and playing an app in words. No run starts: the tests settle what the
pretend user would have answered, and Claude's reply to a play is a fake function that writes reply.md. The pinned lines
are E78 (its part at the final check is step 48) and E80."""
import support  # noqa: F401

import json
import unittest
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import lanes, phases, trigger, usage
from thinkerer.engine.phases import RunResult
from thinkerer.engine.usage import Reading, Window
from thinkerer.flows import proposal, reply, wishes
from thinkerer.store import files, ideas, journal, runs, timeline

NOW = support.NOW
PIANO = "A piano practice app"
TUNER = "A guitar tuner"
KEY = ideas.idea_key(PIANO)
ORDINARY = ("What I understood: You want a metronome.\nAnswer: none\nWhat will happen: It gets one.\nOutcome: confirm\n"
            "Do it now: no\nRule: none\n")


def point(kind, text):
    return {"kind": kind, "text": text, "options": [{"text": "so", "guesses": [1, 2, 3]},
                                                    {"text": "not so", "guesses": [4, 5]}]}


def block(value):
    return "```json\n" + json.dumps(value) + "\n```\n"


def right(*marks):
    return [{"right": m, "idea": "i", "at": NOW} for m in marks]


class Base(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        (self.root / "ideas" / "proposals").mkdir(parents=True)
        self.inbox(PIANO)
        usage.save(self.ctx.state, Reading(Window(50.0, NOW + 7200, ""), Window(10.0, NOW + 300_000), NOW))
        self.specs = []

    def inbox(self, *lines):
        files.write_text(self.root / "ideas" / "inbox.md",
                         "# Inbox\n\n## Your ideas\n\n" + "".join(f"- {x}\n" for x in lines))

    def tasks(self):
        return wishes.FLOW.tasks(self.ctx, self.ctx.config, NOW)

    def spec(self, task):
        return phases.build_spec(self.ctx, phases.REGISTRY.get(task.phase), task, failures=0)

    def settle(self, task, answer):
        return phases.REGISTRY.get(task.phase).settle(self.ctx, task,
                                                      RunResult("r", "finished", NOW, NOW + 9, reply=answer))

    def lined_up(self, *kinds, key=KEY):
        """Five guesses and a line-up of open points named after their kinds: {text: id}."""
        for n in range(1, 6):
            self.assertTrue(self.settle(self.tasks()[0], f"- a: 1\n- b: 2\n- c: {n}\n").ok)
        kinds = kinds or ("layout", "looks", "money")
        self.assertTrue(self.settle(self.tasks()[0], block({"points": [
            point(kind, f"{kind} {n}?") for n, kind in enumerate(kinds)]})).ok)
        return {p.text: p.id for p in self.stored(key).points}

    def answers(self, ids, option="b", sure=True):
        return block({"answers": [{"point": i, "option": option, "sure": sure, "from": "twice"} for i in ids]})

    def pretended(self, *kinds, sure=False, key=KEY):
        ids = self.lined_up(*kinds, key=key)
        task, = self.tasks()
        self.assertTrue(self.settle(task, self.answers(ids.values(), sure=sure)).ok)
        return ids

    def known(self, **kinds):
        files.write_json(self.root / "ideas" / "known.json", kinds)

    def stored(self, key=KEY):
        return wishes.load(self.ctx, key)

    def point(self, ident):
        return next(p for p in self.stored().points if p.id == ident)

    def use_up(self):
        runs.set_tries(self.ctx, f"wishes:{KEY}", self.ctx.config["runs"]["max_attempts"])


class Knowing(Base):
    def test_the_file(self):
        """E78: the last 20 of a kind are kept, only the guessable kinds; a broken file is set aside and knows nothing."""
        self.known(layout=right(*[True] * 30) + [{"right": "yes"}, 5, {"right": True, "idea": "i", "at": True}],
                   money=right(True))
        found = wishes.load_known(self.ctx)
        self.assertEqual((list(found), len(found["layout"])), (["layout"], wishes.KEPT))
        self.assertNotIn(True, [e["at"] is True for e in found["layout"]])
        for broken in ("{", "[]"):
            files.write_text(self.root / "ideas" / "known.json", broken)
            self.assertEqual(wishes.load_known(self.ctx), {})
        self.assertEqual(len(list((self.root / "ideas").glob("known.json.broken-*"))), 2)

    def test_what_is_refused(self):
        """E78: a point left out or answered twice, a wrong option, sure not a bool, a long `from`; others are ignored."""
        self.lined_up("layout")
        points = list(self.stored().points)
        good = {"point": "p1", "option": "a", "sure": True, "from": "x"}
        for name, answers in {"none": [], "twice": [good, good], "option": [dict(good, option="c")],
                              "sure": [dict(good, sure="yes")], "from": [dict(good, **{"from": "x" * 201})],
                              "no from": [{k: v for k, v in good.items() if k != "from"}], "not one": [1, good]}.items():
            with self.subTest(name), self.assertRaises(wishes.BadAnswer):
                wishes.parse_pretend(block({"answers": answers}), points)
        for text in ("no block", block([good]), block({"answers": [good]}) * 2):
            with self.subTest(text=text), self.assertRaises(wishes.BadAnswer):
                wishes.parse_pretend(text, points)
        self.assertEqual(wishes.parse_pretend(block({"answers": [dict(good, point="p9"), good]}), points),
                         {"p1": {"option": "a", "sure": True, "from": "x"}})


class Pretending(Base):
    def test_the_run(self):
        """E78: after the line-up one fast run with no tools gets the open points and what is known."""
        files.write_text(self.root / "ideas" / "about-me.md", "I like quiet pages.\n")
        self.lined_up()
        task, = self.tasks()
        spec = self.spec(task)
        self.assertEqual((task.phase, task.cost, task.band, spec.model, spec.tools, spec.writable),
                         ("pretend", 0.5, 7, "sonnet", [], []))
        for part in ("layout 0?", "money 2?", "not so", "I like quiet pages."):
            self.assertIn(part, spec.prompt)
        self.assertEqual(wishes.asked(self.stored()), [])
        self.assertEqual(list(wishes.FLOW.things(self.ctx)), [])
        self.assertTrue(proposal.waits_for_answers(self.ctx, KEY))

    def test_what_it_knew_does_not_crowd_out_what_is_asked(self):
        """E78: the cap of seven is put on after the sure answers, so seven points are still asked."""
        self.known(layout=right(*[True] * 10))
        self.pretended("layout", "layout", *["looks"] * 8, sure=True)
        self.assertEqual([p.source for p in self.stored().points if p.kind == "layout"], ["knew", "knew"])
        self.assertEqual(len(wishes.asked(self.stored())), 7)
        self.assertEqual([p.source for p in self.stored().points[-1:]], ["decided"])

    def test_given_up_the_points_are_asked_without_it(self):
        """E78: used-up tries make no run; seven are asked, the rest capped, and nothing is recorded for them."""
        ids = self.lined_up(*["looks"] * 8, "money")
        self.use_up()
        self.assertEqual(self.tasks(), [])
        thing, = wishes.FLOW.things(self.ctx)
        self.assertIn("7 questions", wishes.FLOW.stage(self.ctx, thing).ask)
        asked = wishes.asked(wishes.for_user(self.ctx, KEY))            # what the page shows is what Needs you counts
        self.assertEqual([p.text for p in asked], ["money 8?", *(f"looks {n}?" for n in range(6))])
        self.assertEqual(wishes.asked(self.stored()), [])
        first = ids["looks 0?"]
        wishes.answer(self.ctx, KEY, {first: {"option": "a"}})
        self.assertEqual([p.source for p in self.stored().points[6:8]], ["decided", "decided"])
        self.assertEqual(wishes.load_known(self.ctx), {})
        self.assertFalse((self.root / "ideas" / "known.json").exists())
        runs.set_tries(self.ctx, f"wishes:{KEY}", 0)         # what was asked stays asked, and no answer comes after it
        self.assertEqual((self.tasks(), len(wishes.asked(self.stored()))), ([], 6))

    def test_only_a_choice_among_the_guessable_is_counted(self):
        """E78: "You decide", a money point and Just write it record nothing; the file is left alone."""
        ids = self.pretended()
        wishes.answer(self.ctx, KEY, {ids["money 2?"]: {"option": "a"}, ids["looks 1?"]: {"option": "decide"}})
        wishes.just_write(self.ctx, KEY)
        self.assertFalse((self.root / "ideas" / "known.json").exists())

    def test_an_answer_with_nothing_to_record_leaves_the_others_to_take_back(self):
        """E78: known.json is one file for all ideas, so an action names it only when it writes it."""
        ids = self.pretended()
        seq = wishes.answer(self.ctx, KEY, {ids["layout 0?"]: {"option": "a"}})
        self.inbox(PIANO, TUNER)
        other = ideas.idea_key(TUNER)
        theirs = self.pretended(key=other)
        wishes.answer(self.ctx, other, {theirs["money 2?"]: {"option": "a"}})
        journal.take_back(self.ctx, journal.action_of(self.ctx, seq, idea=KEY).id)
        self.assertEqual(wishes.load_known(self.ctx), {})

    def test_you_decide_leaves_the_others_to_take_back(self):
        """E78: "You decide" on a point the pretend user answered records nothing, so known.json isn't in its action."""
        ids = self.pretended()
        seq = wishes.answer(self.ctx, KEY, {ids["layout 0?"]: {"option": "a"}})
        self.inbox(PIANO, TUNER)
        other = ideas.idea_key(TUNER)
        theirs = self.pretended(key=other)
        wishes.answer(self.ctx, other, {theirs["layout 0?"]: {"option": "decide"}})
        journal.take_back(self.ctx, journal.action_of(self.ctx, seq, idea=KEY).id)
        self.assertEqual(wishes.load_known(self.ctx), {})

    def test_changing_an_answer(self):
        """E78: only a settled point, never "You decide"; a knew point gives one miss, and Take it back undoes it."""
        self.known(layout=right(*[True] * 10))
        ids = self.pretended(sure=True)
        knew, open_ = ids["layout 0?"], ids["looks 1?"]
        for name, ident, given in (("unknown", "p9", {"option": "a"}), ("open", open_, {"option": "a"}),
                                   ("option", knew, {"option": "z"}), ("decide", knew, {"option": "decide"}),
                                   ("blank", knew, {"text": " "}), ("the same", knew, {"option": "b"})):
            with self.subTest(name), self.assertRaises(ValueError):
                wishes.change_answer(self.ctx, KEY, ident, given)
        self.assertEqual(len(wishes.load_known(self.ctx)["layout"]), 10)
        seq = wishes.change_answer(self.ctx, KEY, knew, {"text": "my pieces"})
        self.assertEqual([e["right"] for e in wishes.load_known(self.ctx)["layout"][-2:]], [True, False])
        journal.take_back(self.ctx, journal.action_of(self.ctx, seq, idea=KEY).id)
        self.assertEqual((self.point(knew).source, len(wishes.load_known(self.ctx)["layout"])), ("knew", 10))


class Playing(Base):
    def world(self, text):
        def claude_run(ctx, spec, cfg, **kw):
            self.specs.append(spec)
            (spec.cwd / "reply.md").write_text(text, encoding="utf-8")
            return RunResult(f"20270115-08000{len(self.specs)}-reply", "finished", NOW, NOW + 9, exit_code=0,
                             usage_before=50.0, usage_after=51.0, session_id="s")

        return trigger.World(online=lambda: True, last_activity=lambda ctx: None, probe=lambda ctx: (None, "no"),
                             claude_run=claude_run, gemini_read=lambda: None, ubuntu=lambda ctx, now: {},
                             find_claude=lambda: None, heartbeat_problem=lambda ctx: None, find_agy=lambda: None,
                             ubuntu_cached=lambda ctx: {}, spawn=lambda ctx: None,
                             start_reply=lambda ctx, target: None)

    def played(self, message, text="What you see: A list.\nAnswers: none\nNoted: none\n"):
        seq = wishes.play(self.ctx, KEY, message, spawn=lambda command: None)
        reply.run(self.ctx, KEY, trigger.Hooks(), self.world(text), lane_wait=0.0)
        self.assertEqual(self.talk()[seq - 1]["way"], "play")
        return self.talk()[-1]

    def talk(self):
        return timeline.read(self.ctx, idea=KEY)

    def test_what_is_read(self):
        """E80: what you see is needed; an unknown id, option or kind, and a point that is always asked, are dropped."""
        self.lined_up()
        points = list(self.stored().points)
        for text in ("Answers: none", "What you see:\nAnswers: none", "What you see: a\nWhat you see: b"):
            with self.subTest(text=text), self.assertRaises(reply.BadReply):
                wishes.parse_play(text, points)
        got = wishes.parse_play("What you see: One.\nTwo.\nAnswers:\n- p1: B.\n- p2: z\n- p3: a\n- p9: a\n"
                                "Noted:\n- layout: stays open\n- weather: rain\n- looks:\n- privacy: nothing leaves\n",
                                points)
        self.assertEqual((got.seen, got.answers), ("One.\nTwo.", {"p1": "b"}))
        self.assertEqual(got.noted, (("layout", "stays open"), ("privacy", "nothing leaves")))

    def test_the_run(self):
        """E80: the idea, the points and the play so far; it can write its reply and read nothing."""
        self.pretended()
        self.played("I open it", "What you see: An empty list.\n")
        for n in range(12):
            timeline.append(self.ctx, {"who": "claude", "kind": "reply", "way": "play", "text": f"line-{n:02d}"},
                            idea=KEY)
        self.played("I press play")
        spec = self.specs[-1]
        self.assertEqual((spec.tools, spec.add_dirs, spec.lane, spec.kind, spec.shell, spec.network),
                         (["Write"], [], "reply", "reply", False, {}))
        for part in (PIANO, "layout 0?", "I press play", "line-11", "An empty list."):
            self.assertIn(part, spec.prompt)

    def test_only_the_last_twenty_lines(self):
        """E80: the play so far is cut to its last 20 lines."""
        for n in range(25):
            timeline.append(self.ctx, {"who": "claude", "kind": "reply", "way": "play", "text": f"line-{n:02d}"},
                            idea=KEY)
        self.played("next")
        self.assertNotIn("line-04", self.specs[0].prompt)
        self.assertIn("line-05", self.specs[0].prompt)

    def test_what_was_said_is_shown_and_can_be_taken_back(self):
        """E80: the reply names what was taken as said; Take it back on it restores the points and removes it."""
        self.pretended()
        before = wishes.path(self.ctx, KEY).read_bytes()
        last = self.played("I see my pieces", "What you see: Pieces.\nAnswers:\n- p1: a\nNoted:\n"
                                              "- wording: pieces are songs\n- money: it is free\n")
        self.assertIn("pieces are songs", last["text"])
        self.assertIn("layout 0?", last["text"])
        self.assertEqual([(p.id, p.state, p.source) for p in self.stored().points],
                         [("p1", "settled", "said"), ("p2", "open", None), ("p3", "open", None),
                          ("n1", "settled", "said"), ("n2", "later", None)])
        told = wishes.points_text(self.stored())
        self.assertEqual(told.count("pieces are songs"), 1)
        self.assertGreater(told.index("it is free"), told.index("not asked yet"))
        journal.take_back(self.ctx, journal.action_of(self.ctx, last["seq"], idea=KEY).id)
        self.assertEqual(wishes.path(self.ctx, KEY).read_bytes(), before)
        self.assertEqual([e["kind"] for e in self.talk()], ["message"])

    def test_noted_lines_have_limits(self):
        """E80: 5 a turn and 30 an idea, each once."""
        noted = "What you see: a\nNoted:\n" + "".join(f"- flow: wish {n}\n" for n in range(9))
        self.played("one", noted)
        self.assertEqual([p.id for p in self.stored().points], ["n1", "n2", "n3", "n4", "n5"])
        self.played("two", noted)
        self.assertEqual(len(self.stored().points), 9)
        for turn in range(6):
            self.played(f"more {turn}", noted.replace("wish", f"wish {turn} "))
        self.assertEqual(len(self.stored().points), 30)

    def test_before_the_line_up(self):
        """E80: what is said early is kept, holds no place, and the line-up is told of it."""
        self.ctx.config["runs"]["max_open_proposals"] = 1
        self.played("songs", "What you see: a\nNoted:\n- wording: pieces are songs\n")
        for n in range(1, 6):
            self.settle(self.tasks()[0], f"- a: 1\n- b: 2\n- c: {n}\n")
        task, = self.tasks()
        self.assertEqual(task.phase, "lineup")
        self.assertIn("pieces are songs", self.spec(task).prompt)
        self.assertTrue(self.settle(task, block({"points": [point("looks", "Colour?")]})).ok)
        self.assertEqual([p.id for p in self.stored().points], ["n1", "p1"])

    def test_two_plays_are_one_play(self):
        """E80: every message it answers is played: it is answered as the app."""
        wishes.play(self.ctx, KEY, "first", spawn=lambda command: None)
        last = self.played("second")
        self.assertEqual((last["way"], last["answers"]), ("play", [1, 2]))

    def test_once_there_is_a_proposal_it_is_an_ordinary_message(self):
        """E80: playing is only possible while the idea has no proposal."""
        files.write_text(self.root / "ideas" / "proposals" / "piano.md",
                         f"# Piano\n\nStatus: PROPOSED\nInbox line: {PIANO}\n")
        last = self.played("I press play", ORDINARY)
        self.assertEqual((last["outcome"], "way" in last), ("confirm", False))
        self.assertIsNone(self.stored())

    def test_an_idea_in_quotes_with_a_proposal_is_not_played(self):
        """E80: the proposal's field gives such a line back without its quotes; the link counts too."""
        line = '"Quiet" mode'
        self.inbox(line)
        owner = lanes.Owner(idea=ideas.idea_key(line))
        self.assertTrue(wishes._playable(self.ctx, owner))
        proposal_file = self.root / "ideas" / "proposals" / "quiet.md"
        files.write_text(proposal_file, f'# Q\nStatus: PROPOSED\nInbox line: "{line}"\n')
        self.assertFalse(wishes._playable(self.ctx, owner))
        self.assertEqual(reply._idea_line(self.ctx, owner.idea)[1].name, "quiet.md")
        proposal_file.unlink()
        ideas.link(self.ctx, line, proposal="quiet.md")
        self.assertFalse(wishes._playable(self.ctx, owner))

    def test_just_write_it_during_a_play(self):
        """E80: nothing is taken from a play that comes back after it, so it can still be taken back; the answer says so."""
        self.pretended()
        before = wishes.path(self.ctx, KEY).read_bytes()
        wishes.play(self.ctx, KEY, "I open it", spawn=lambda command: None)
        seq = wishes.just_write(self.ctx, KEY)
        kept = wishes.path(self.ctx, KEY).read_bytes()
        reply.run(self.ctx, KEY, trigger.Hooks(),
                  self.world("What you see: A list.\nAnswers:\n- p1: a\nNoted:\n- flow: one page\n"), lane_wait=0.0)
        last = self.talk()[-1]
        self.assertEqual(last["way"], "play")
        self.assertIn("nothing was taken", last["text"])
        self.assertNotIn("Taken as", last["text"])
        self.assertEqual(wishes.path(self.ctx, KEY).read_bytes(), kept)
        journal.take_back(self.ctx, journal.action_of(self.ctx, seq, idea=KEY).id)
        self.assertEqual(wishes.path(self.ctx, KEY).read_bytes(), before)

    def test_just_write_it_says_so_whatever_the_play_said(self):
        """E80: an answer among the options is something said too; an answer that says nothing has nothing to tell."""
        for said, told in (("Answers:\n- p1: a\nNoted: none\n", True), ("Answers: none\nNoted:\n- flow: one page\n", True),
                           ("Answers: none\nNoted: none\n", False), ("Answers:\n- p9: a\n", False)):
            with self.subTest(said=said):
                if self.stored() is None:
                    self.pretended()
                    wishes.just_write(self.ctx, KEY)
                self.assertEqual("nothing was taken" in self.played("I open it", "What you see: A list.\n" + said)["text"], told)

    def between(self, *steps):
        """Each step happens once: after a play's answer was looked at and before its action has the journal's lock."""
        real, left = journal.action, list(steps)

        def action(ctx, kind, *rest, **more):
            if kind == "play" and left:
                left.pop(0)()
            return real(ctx, kind, *rest, **more)

        return mock.patch.object(journal, "action", action)

    def test_pressed_while_the_answer_goes_in(self):
        """E80: Just write it pressed after the answer was looked at takes nothing in either, and can be taken back; taken
        back at such a moment, what was said is taken in."""
        self.pretended()
        path = wishes.path(self.ctx, KEY)
        before = path.read_bytes()
        said = "What you see: A list.\nAnswers:\n- p1: a\nNoted:\n- flow: one page\n"
        done = []
        with self.between(lambda: done.append((wishes.just_write(self.ctx, KEY), path.read_bytes()))):
            last = self.played("I open it", said)
        (seq, kept), = done
        self.assertEqual(path.read_bytes(), kept)
        self.assertIn("nothing was taken", last["text"])
        self.assertNotIn("Taken as", last["text"])
        skip = journal.action_of(self.ctx, seq, idea=KEY).id
        self.assertEqual(journal.can_take_back(self.ctx, skip), (True, ""))
        with self.between(lambda: journal.take_back(self.ctx, skip)):
            last = self.played("again", said)
        self.assertIn("Taken as what you want:", last["text"])
        self.assertEqual({p.id for p in self.stored().points if p.source == "said"}, {"p1", "n1"})
        journal.take_back(self.ctx, journal.action_of(self.ctx, last["seq"], idea=KEY).id)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual([a.kind for a in journal.actions(self.ctx)].count("play"), 1)      # none for the looks in vain

    def test_a_play_that_changes_nothing_leaves_the_others_to_take_back(self):
        """E80: a reply with nothing taken in doesn't name the idea's file in its action."""
        ids = self.pretended()
        seq = wishes.answer(self.ctx, KEY, {ids["money 2?"]: {"option": "a"}})
        self.played("I open it")
        journal.take_back(self.ctx, journal.action_of(self.ctx, seq, idea=KEY).id)
        self.assertEqual(self.point(ids["money 2?"]).state, "open")

    def test_what_is_known_already_is_not_taken_in_again(self):
        """E80: an answer that only repeats what was said writes nothing, so what was said can still be taken back."""
        said = "What you see: a\nNoted:\n- wording: pieces are songs\n"
        first = self.played("one", said)
        kept = wishes.path(self.ctx, KEY).read_bytes()
        self.assertNotIn("Taken as", self.played("two", said)["text"])
        self.assertEqual(wishes.path(self.ctx, KEY).read_bytes(), kept)
        journal.take_back(self.ctx, journal.action_of(self.ctx, first["seq"], idea=KEY).id)
        self.assertIsNone(self.stored())

    def test_a_play_is_shown_what_the_user_is_asked(self):
        """E80: with the pretend user given up, the points over the cap are decided in the prompt as on the page."""
        ids = self.lined_up(*["looks"] * 9)
        self.use_up()
        self.played("I open it", f"What you see: a\nAnswers:\n- {ids['looks 8?']}: b\n")
        prompt = self.specs[-1].prompt
        listed = prompt[prompt.index("looks 7?"):]
        self.assertEqual((prompt.count("answered: "), listed.count("answered: ")), (2, 2))
        self.assertNotIn("Taken as", self.talk()[-1]["text"])

    def test_a_reply_without_what_you_see_gives_the_note(self):
        """E80: one try, as any reply."""
        self.pretended()
        before = wishes.path(self.ctx, KEY).read_bytes()
        last = self.played("I open it", "Answers:\n- p1: a\n")
        self.assertEqual((last["who"], last.get("failed_reply")), ("app", True))
        self.assertEqual(wishes.path(self.ctx, KEY).read_bytes(), before)

    def test_an_idea_that_is_gone(self):
        """E80: no such idea can't be played; one removed while the run was going gets no points."""
        with self.assertRaises(ValueError):
            wishes.play(self.ctx, "idea-0000000000", "hello", spawn=lambda command: None)
        wishes.play(self.ctx, KEY, "hello", spawn=lambda command: None)
        self.inbox(TUNER)
        reply.run(self.ctx, KEY, trigger.Hooks(),
                  self.world("What you see: a\nNoted:\n- flow: x\n"), lane_wait=0.0)
        self.assertIsNone(self.stored())


if __name__ == "__main__":
    unittest.main()
