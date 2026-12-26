"""The reply run: flows\\reply.py, flows\\rules.py's deny rules and journal.take_out (G4 brief, step 32). Claude is a fake
function; nothing real starts and every folder is a temporary one."""
import support  # noqa: F401

import json
import os
import subprocess
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import claude, lanes, trigger, usage, watch
from thinkerer.engine.phases import RunResult
from thinkerer.engine.usage import Reading, Window
from thinkerer.flows import needs, reads, registry, reply, rules
from thinkerer.store import apps, files, ideas, journal, runs, timeline

NOW = support.NOW
HOUR = 3600
DEMO = lanes.Owner(app="demo")
CHANGE = "projects/demo/CHANGE.md"
TASK = {"kind": "project_change", "target": "demo"}
FAILED = "I couldn't answer just now. Your message is saved, and the next idle session works on it."
GOOD = ("What I understood: You want a dark page.\nAnswer: none\nWhat will happen: The page gets a dark mode.\n"
        "Outcome: confirm\nDo it now: no\nRule: none\n")
ANSWER = ("What I understood: You ask why step 9 stopped.\nAnswer: The window ended.\nWhat will happen: nothing\n"
          "Outcome: answer\nDo it now: no\nRule: none\n")
QUESTION = ("What I understood: You want another colour.\nAnswer: none\nWhat will happen: Which colour?\n"
            "Outcome: question\nDo it now: no\nRule: none\n")


def reading(five=50.0, left=2 * HOUR, age=0.0):
    return Reading(Window(five, NOW + left), Window(10.0, NOW + 3 * 24 * HOUR), NOW - age)


def dead_pid():
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


class Base(unittest.TestCase):
    def setUp(self):
        folder = support.temp_root()
        self.root = folder.__enter__()
        self.addCleanup(folder.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        apps.save_app(self.ctx, {"name": "demo", "title": "Demo", "kind": "built_here"})
        usage.save(self.ctx.state, reading())
        self.seen, self.started = [], []

    def send(self, text, body=None, owner=DEMO, **kw):
        def wish(act):
            (self.ctx.data / CHANGE).write_text(body, encoding="utf-8")

        given = {"wish": wish, "paths": [CHANGE], "task": TASK} if body is not None else {}
        return reply.send(self.ctx, owner, text, spawn=self.started.append, **{**given, **kw})

    def world(self, text=GOOD, stop="finished", during=None, **kw):
        def claude_run(ctx, spec, cfg, **given):
            self.seen.append((spec, cfg, given))
            if during is not None:
                during(spec)
            if text is not None:
                (spec.cwd / "reply.md").write_bytes(text.encode("utf-8"))
            return RunResult(f"20270115-08000{len(self.seen)}-reply", stop, NOW, NOW + 9, usage_before=50.0,
                             usage_after=51.0, session_id="s")

        base = dict(online=lambda: True, last_activity=lambda ctx: None, probe=lambda ctx: (None, "no"),
                    claude_run=claude_run, gemini_read=lambda: None)
        base.update(kw)
        return trigger.World(**base)

    def answer(self, target="demo", wait=0.0, **kw):
        return reply.run(self.ctx, target, trigger.Hooks(), self.world(**kw), lane_wait=wait)

    def talk(self, **owner):
        return timeline.read(self.ctx, **(owner or {"app": "demo"}))

    def spec(self, owner=DEMO, seqs=None):
        folder = self.root / "state" / "reply" / "0123abcd"
        folder.mkdir(parents=True, exist_ok=True)
        return reply.spec(self.ctx, owner, seqs or [self.send("why?", owner=owner)], self.ctx.config, folder)


class Parsing(unittest.TestCase):
    def test_labels_and_empty_fields(self):
        """E65: a label in any case with spaces before the colon; none and nothing are empty; a rule is one short line."""
        got = reply.parse("Here you go.\nWHAT I UNDERSTOOD : x\nanswer: Nothing.\nWhat will happen:\nNONE\noutcome  : Confirm"
                          "\nDo it now: Yes.\nRule: " + "r" * 400 + "\nmore\n")
        self.assertEqual((got.understood, got.answer, got.will, got.outcome, got.do_now, got.rule),
                         ("x", None, None, "confirm", True, "r" * 300))

    def test_too_long(self):
        """E65: over 20,000 characters is no reply."""
        with self.assertRaises(reply.BadReply):
            reply.parse(GOOD + "x" * 20_000)

    def test_an_answer_outcome_never_does_it_now(self):
        """E65: Do it now counts only with a confirm."""
        self.assertFalse(reply.parse(ANSWER.replace("Do it now: no", "Do it now: yes")).do_now)


class Sending(Base):
    def test_who_a_target_is(self):
        """E09: an app in any case, else an idea with a conversation; a path is nobody."""
        timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "x"}, idea="idea-1")
        self.assertEqual(lanes.owner_of(self.ctx, "DEMO"), DEMO)
        self.assertEqual(lanes.owner_of(self.ctx, "idea-1"), lanes.Owner(idea="idea-1"))
        for target in ("", "nobody", "../demo", "a/b"):
            self.assertIsNone(lanes.owner_of(self.ctx, target), target)

    def test_files_and_a_text_too_long(self):
        """E09: attached files go in the entry; a text over an idea's limit is refused before anything is written."""
        self.send("see this", files=["attachments/a.png"])
        self.assertEqual(self.talk()[-1]["files"], ["attachments/a.png"])
        with self.assertRaises(ValueError):
            self.send("x" * (ideas.MAX_TEXT + 1))
        with self.assertRaises(ValueError):
            self.send("x", task={"kind": "requests", "target": ""})
        self.assertEqual(len(self.talk()), 1)

    def test_a_failed_message_leaves_the_one_before_it_guarded(self):
        """E65: taking a failed message out again never drops the guard of the message before it."""
        self.send("make it dark", "dark")
        before = lanes.entries(self.ctx)

        def broken(act):
            raise OSError("disk full")

        with self.assertRaises(OSError):
            reply.send(self.ctx, DEMO, "and blue", wish=broken, paths=[CHANGE], spawn=self.started.append)
        self.assertEqual(lanes.entries(self.ctx), before)
        self.assertEqual([e["text"] for e in self.talk()], ["make it dark"])

    def test_a_failed_message_keeps_what_a_reply_settled_meanwhile(self):
        """E65: a reply that ends while a newer message is being sent can't let go of its own; when that message fails, its
        question still waits for the user, and a confirmed wish is let go."""
        for text, asks in ((QUESTION, "Which colour?"), (GOOD, None)):
            with self.subTest(asks=asks):
                seq = self.send("another colour", "colour")
                lanes.take(self.ctx, DEMO, os.getpid(), NOW)

                def broken(act):
                    reply.settle(self.ctx, DEMO, [seq], reply.parse(text), run_id="r", when="now", now=NOW)
                    lanes.release(self.ctx, DEMO, seq, asks=asks, now=NOW)
                    raise OSError("disk full")

                with self.assertRaises(OSError):
                    reply.send(self.ctx, DEMO, "and blue", wish=broken, paths=[CHANGE], spawn=self.started.append)
                entry = lanes.entries(self.ctx).get("app:demo")
                self.assertEqual(None if entry is None else (entry["seq"], entry["pid"], entry["asks"], entry["tasks"]),
                                 None if asks is None else (seq, None, asks, [TASK]))

    def test_a_message_that_failed_goes_even_when_the_guard_cannot_be_put_back(self):
        """E65: a failed send leaves no message behind, and raises what failed, not what its cleanup met."""
        def broken(act):
            raise KeyError("wish")

        with mock.patch.object(lanes, "put_back", side_effect=OSError("locked")), \
                self.assertLogs("thinkerer", "WARNING"), self.assertRaises(KeyError):
            reply.send(self.ctx, DEMO, "and blue", wish=broken, paths=[CHANGE], spawn=self.started.append)
        self.assertEqual(self.talk(), [])

    def test_a_reply_that_cannot_start_waits(self):
        """E09, E11: the message stays and a later pass starts the reply."""
        def no(command):
            raise OSError("no pythonw")

        seq = reply.send(self.ctx, DEMO, "hello", spawn=no)
        self.assertEqual([e["seq"] for e in self.talk()], [seq])
        self.assertEqual(lanes.entries(self.ctx)["app:demo"]["waits"], "start")
        self.assertEqual(lanes.next_waiting(self.ctx, NOW), DEMO)

    def test_an_ideas_conversation(self):
        """E09, E65: an idea's message, its reply and its question, with the idea's page as the link."""
        line = "a lamp that follows the sun"
        ideas.inbox_path(self.ctx).parent.mkdir(parents=True, exist_ok=True)
        ideas.inbox_path(self.ctx).write_text(f"## Your ideas\n- {line}\n", encoding="utf-8")
        owner = lanes.Owner(idea=ideas.idea_key(line))
        reply.send(self.ctx, owner, "which sun?", spawn=self.started.append)
        self.assertEqual(self.answer(owner.name, text=QUESTION), 0)
        spec = self.seen[0][0]
        self.assertEqual(spec.add_dirs, [])
        self.assertIn(line, spec.prompt)
        (need,) = needs.waiting(self.ctx, [reply.FLOW])
        self.assertEqual(need.stage.link, f"/idea/{owner.name}#m2")
        self.assertIn(line, need.stage.ask)
        self.assertIsNone(registry.link_problem(need.stage.link))
        self.assertEqual(need.stage.since, self.talk(idea=owner.name)[-1]["at"])


class Running(Base):
    def test_a_message_sent_while_a_reply_runs_gets_its_own(self):
        """E65: the first reply is written after the second message, which is still answered."""
        self.send("why?", "why?")
        second = []

        def during(spec):
            second.append(self.send("and when?"))

        self.answer(text=ANSWER, during=during)
        self.assertEqual(lanes.entries(self.ctx)["app:demo"]["seq"], second[0])
        self.answer(text=ANSWER)
        self.assertEqual(len(self.seen), 2)
        self.assertEqual(self.talk()[-1]["answers"], second)
        self.assertIn("and when?", self.seen[1][0].prompt)
        self.assertEqual(lanes.entries(self.ctx), {})

    def test_two_messages_one_reply(self):
        """E65: both are answered and two plain questions leave nothing queued."""
        first = self.send("why?", "one")
        second = self.send("and when?", "two")
        self.answer(text=ANSWER)
        self.assertEqual((self.talk()[-1]["answers"], self.talk()[-1]["in_reply_to"]), ([first, second], second))
        self.assertEqual(journal.actions(self.ctx), [])
        self.assertFalse((self.ctx.data / CHANGE).exists())

    def test_the_prompt_keeps_a_wish_among_questions(self):
        """E65: one reply for several messages is `answer` only when none of them wants anything changed."""
        self.send("make it dark", "dark")
        self.send("and why is it slow?")
        self.answer()
        prompt = " ".join(self.seen[0][0].prompt.split())
        self.assertIn("choose it only when **none** of them wants anything changed", prompt)
        for message in ("Message 1: > make it dark", "Message 2: > and why is it slow?"):         # both, each quoted whole
            self.assertIn(message, prompt)

    def test_a_failed_message_isnt_answered_with_a_later_one(self):
        """E65, SPEC 5.6: one try for a message, also when a newer one comes; and for a note from before it was marked."""
        self.send("make it dark", "dark")
        self.answer(text="Sure!")
        self.assertIs(self.talk()[-1]["failed_reply"], True)
        third = self.send("and why is it slow?")
        with mock.patch.object(reply, "spec", side_effect=reply.spec) as spec:
            self.answer(text=ANSWER)
        self.assertEqual(spec.call_args.args[2], [third])
        self.assertEqual(self.talk()[-1]["answers"], [third])
        self.assertTrue((self.ctx.data / CHANGE).exists())              # what the first one queued isn't the answer's to undo
        old = [{"seq": 1, "who": "you", "kind": "message"}, {"seq": 2, "who": "you", "kind": "message"},
               {"seq": 3, "who": "app", "kind": "note", "in_reply_to": 1, "text": FAILED},
               {"seq": 4, "who": "app", "kind": "note", "in_reply_to": 2, "text": "I'll answer when you resume."}]
        self.assertEqual(reply.unanswered(old), [2])
        self.assertEqual(reply.unanswered([*old[:3], {**old[3], "text": "Other words.", "failed_reply": True}]), [])

    def test_a_reply_that_died_is_tried_once_more(self):
        """E11, SPEC 5.8: a killed reply isn't a try; a second death is said in the conversation, and nothing runs again."""
        self.send("why?", "why?")
        lanes.take(self.ctx, DEMO, dead_pid(), NOW)
        self.assertEqual(lanes.next_waiting(self.ctx, NOW), DEMO)
        self.answer(text=ANSWER)
        self.assertEqual((len(self.seen), self.talk()[-1]["kind"], lanes.entries(self.ctx)), (1, "reply", {}))
        self.send("and when?")
        for _ in range(lanes.TRIES):
            lanes.take(self.ctx, DEMO, dead_pid(), NOW)
        self.assertEqual(lanes.next_waiting(self.ctx, NOW), DEMO)
        self.answer(text=ANSWER)
        self.assertEqual((len(self.seen), self.talk()[-1]["text"]), (1, FAILED))
        self.assertEqual((lanes.entries(self.ctx), lanes.next_waiting(self.ctx, NOW)), ({}, None))
        self.answer(text=ANSWER)
        self.assertEqual(len(self.seen), 1)

    def test_a_reply_that_died_right_after_its_note_says_no_more(self):
        """E11: the message was told that it failed: no second try, and no note that it waits."""
        seq = self.send("why?")
        lanes.take(self.ctx, DEMO, dead_pid(), NOW)
        reply._note(self.ctx, DEMO, seq, FAILED, failed_reply=True)
        before = self.talk()
        self.answer(online=lambda: False)
        self.assertEqual((self.seen, self.talk(), lanes.entries(self.ctx)), ([], before, {}))

    def test_a_message_two_replies_died_on_never_holds_up_the_next(self):
        """E11: the message before it is told so once, and the newer one gets its own reply."""
        first = self.send("why?")
        for _ in range(lanes.TRIES):
            lanes.take(self.ctx, DEMO, dead_pid(), NOW)
        second = self.send("and when?")
        self.answer(text=ANSWER)
        self.assertEqual([(e["kind"], e.get("in_reply_to")) for e in self.talk()[2:]], [("note", first), ("reply", second)])
        self.assertEqual((self.talk()[2]["text"], self.talk()[3]["answers"]), (FAILED, [second]))

    def test_a_reply_settled_before_its_process_died_is_only_finished(self):
        """E65: nothing is answered twice, with or without internet: a question still waits for the user, and what a plain
        question queued is taken out."""
        for text, asks in ((QUESTION, "Which colour?"), (ANSWER, None), (GOOD, None)):
            with self.subTest(text[:40]):
                seq = self.send("colour?", "colour")
                lanes.take(self.ctx, DEMO, dead_pid(), NOW)
                with mock.patch.object(reply, "_take_out"):                      # it died before this
                    reply.settle(self.ctx, DEMO, [seq], reply.parse(text), run_id="r", when="now", now=NOW)
                before = self.talk()
                self.assertEqual(self.answer(online=lambda: False), 0)
                self.assertEqual((self.seen, self.talk()), ([], before))
                left = {k: v["asks"] for k, v in lanes.entries(self.ctx).items()}
                self.assertEqual(left, {"app:demo": asks} if asks else {})
                self.assertEqual(journal.action_of(self.ctx, seq, app="demo") is None, text is ANSWER)

    def test_a_message_that_goes_before_its_turn(self):
        """E65: taken back, or followed by a newer one, after the process took it and before it has the lane: no run."""
        first = self.send("why?")
        self.answer(online=lambda: lanes.unmark(self.ctx, DEMO, first) or True)
        self.assertEqual((self.seen, len(self.talk())), ([], 1))
        self.send("and when?")
        newer = []

        def online():
            newer.append(self.send("and where?"))
            return True

        self.answer(online=online)
        self.assertEqual((self.seen, lanes.entries(self.ctx)["app:demo"]["seq"]), ([], newer[0]))

    def test_a_reply_over_100_kb_isnt_opened(self):
        """E65: its size is looked at before it is read, whatever is in it."""
        path = self.root / "reply.md"
        path.write_bytes(b"x" * (reply.MAX_BYTES + 1))
        with mock.patch.object(Path, "read_bytes") as read, self.assertRaises(reply.BadReply):
            reply._read_reply(self.root)
        read.assert_not_called()
        path.write_bytes(b"x" * reply.MAX_BYTES)
        self.assertEqual(len(reply._read_reply(self.root)), reply.MAX_BYTES)

    def test_a_busy_lane_waits(self):
        """E11: another reply still being written holds this one, and says so."""
        self.send("why?")
        with lanes.lane(self.ctx, wait=0.0):
            self.assertEqual(self.answer(), 0)
        self.assertEqual(self.seen, [])
        self.assertEqual(self.talk()[-1]["text"],
                         "I'll answer in the next idle session: another reply is still being written.")
        self.assertEqual(lanes.entries(self.ctx)["app:demo"]["waits"], "busy")

    def test_a_long_run_config_never_outlives_the_lock(self):
        """E09: whatever config.toml says, the run and its grace end before the lane's lock is taken over."""
        self.ctx.data.joinpath("config.toml").write_text("[runs]\nmax_run_minutes = 90\nwrap_up_grace_minutes = 60\n",
                                                         encoding="utf-8")
        self.send("why?")
        self.answer()
        cfg = self.seen[0][1]
        self.assertEqual((cfg["runs"]["max_run_minutes"], cfg["runs"]["wrap_up_grace_minutes"]), (10, 5))

    def test_a_crash_is_a_record_a_note_and_no_folder(self):
        """E11: a run that raises is noted, not tried again, and its folder is removed."""
        self.send("why?")

        def during(spec):
            (spec.cwd / "sub").mkdir()
            raise RuntimeError("boom")

        with self.assertLogs("thinkerer", "ERROR"):
            self.assertEqual(self.answer(during=during), 0)
        self.assertEqual(self.talk()[-1]["text"], FAILED)
        self.assertEqual([(r["lane"], r["ok"], r["cost_key"]) for r in runs.load(self.ctx)], [("reply", False, "reply")])
        self.assertFalse(self.seen[0][0].cwd.exists())
        self.assertEqual(lanes.entries(self.ctx), {})

    def test_a_run_cut_short_or_with_a_huge_reply_is_no_answer(self):
        """E65: a wrap-up isn't a finished run; a reply.md over 100 KB isn't read."""
        for text, stop in ((GOOD, "wrap-up: the window ends"), (GOOD + " " * 102_400, "finished"), (None, "finished")):
            self.send("why?")
            self.answer(text=text, stop=stop)
            self.assertEqual(self.talk()[-1]["text"], FAILED, stop)
        self.assertEqual([r["ok"] for r in runs.load(self.ctx)], [False, False, False])

    def test_a_message_taken_back_while_it_was_answered(self):
        """E65: no reply is left hanging on a message that is gone."""
        seq = self.send("why?", "why?")
        action = journal.action_of(self.ctx, seq, app="demo")

        def during(spec):
            with mock.patch.object(journal.runs, "read_current", return_value=None):
                journal.take_back(self.ctx, action.id)

        self.answer(text=ANSWER, during=during)
        self.assertEqual(self.talk(), [])

    def test_a_probe_opens_a_window(self):
        """E11, E09: the look at the usage, once, and the window it started is remembered."""
        files.unlink(usage.path(self.ctx.state))
        self.ctx.state.joinpath("settings.json").write_text('{"start_windows": true}', encoding="utf-8")
        probes = []

        def probe(ctx):
            probes.append(1)
            return reading(five=1.0, left=5 * HOUR), ""

        self.send("why?")
        self.answer(probe=probe)
        self.assertEqual((len(probes), len(self.seen)), (1, 1))
        self.assertEqual(self.ctx.state.joinpath("meta.json").read_text(encoding="utf-8").count(str(int(NOW + 5 * HOUR))), 1)

    def test_an_unknown_target_never_starves_behind_a_reply_that_never_started(self):
        """E11: a reply nobody took over for a gone app moves to the back too."""
        lanes.mark(self.ctx, lanes.Owner(app="gone"), 1, NOW - 3600)
        lanes.mark(self.ctx, DEMO, 1, NOW - 60)
        self.assertEqual(lanes.next_waiting(self.ctx, NOW).name, "gone")
        self.assertEqual(reply.run(self.ctx, "gone", world=self.world()), 0)
        self.assertEqual(lanes.next_waiting(self.ctx, NOW), DEMO)

    def test_an_unknown_target_never_starves_a_waiting_reply(self):
        """E11: a waiting reply whose owner isn't found moves to the back."""
        gone = lanes.Owner(app="gone")
        for owner, at in ((gone, NOW - 100), (DEMO, NOW - 50)):
            lanes.mark(self.ctx, owner, 1, at)
            lanes.release(self.ctx, owner, 1, waits="pace", now=at)
        self.assertEqual(self.answer("gone"), 0)
        self.assertEqual(lanes.next_waiting(self.ctx, NOW), DEMO)
        self.assertEqual(lanes.entries(self.ctx)["app:gone"]["waits"], "pace")


class TakeOut(Base):
    def action(self, seq):
        return journal.action_of(self.ctx, seq, app="demo")

    def test_a_missing_or_tampered_action_is_a_reason_not_an_error(self):
        """E65: take_out answers ([], why) and removes no timeline entry."""
        out, why = journal.take_out(self.ctx, "20270115-080000-message-0000")
        self.assertEqual(out, [])
        self.assertTrue(why)
        act = self.action(self.send("why?", "one"))
        (self.ctx.state / "actions" / act.id / "before").rmdir()
        path = self.ctx.state / "actions" / act.id / "action.json"
        raw = json.loads(path.read_text(encoding="utf-8"))
        raw["paths"] = ["projects/demo/OTHER.md"]
        path.write_text(json.dumps(raw), encoding="utf-8")
        out, why = journal.take_out(self.ctx, act.id)
        self.assertEqual(out, [])
        self.assertTrue(why)
        self.assertEqual(len(self.talk()), 1)

    def test_a_message_that_queued_nothing_only_leaves_the_journal(self):
        """E65: no files of its own: the message stays."""
        act = self.action(self.send("why?"))
        self.assertEqual(journal.take_out(self.ctx, act.id), ([act.id], ""))
        self.assertEqual(journal.actions(self.ctx), [])
        self.assertEqual(len(self.talk()), 1)
        out, why = journal.take_out(self.ctx, act.id)
        self.assertEqual(out, [])
        self.assertTrue(why)

    def test_the_mark_survives_reading_and_old_records_have_none(self):
        """E65: `answered` is written when a later action built on it, and read as False when it isn't there."""
        first = self.action(self.send("why?", "one"))
        self.send("and when?", "two")
        journal.take_out(self.ctx, first.id)
        self.assertTrue(journal._find(self.ctx, first.id).answered)
        path = self.ctx.state / "actions" / first.id / "action.json"
        raw = json.loads(path.read_text(encoding="utf-8"))
        del raw["answered"]
        path.write_text(json.dumps(raw), encoding="utf-8")
        self.assertFalse(journal._find(self.ctx, first.id).answered)


class Rules(Base):
    """Safety: what a reply may never read."""

    def project(self, toml="", strict=True, path=None):
        self.home = self.root / "home"
        (self.home / ".claude").mkdir(parents=True, exist_ok=True)
        (self.root / "projects.toml").write_text(
            f"[projects.demo]\npath = '{path or self.home}'\n" + ('privacy = "strict"\n' if strict else "") + toml,
            encoding="utf-8")
        self.copy = self.root / "copies" / "demo"
        self.copy.mkdir(parents=True, exist_ok=True)
        (self.copy / "main.py").write_text("x", encoding="utf-8")

    def junction(self, link, target):
        import _winapi
        if not os.path.lexists(target):
            target.mkdir(parents=True)
        link.parent.mkdir(parents=True, exist_ok=True)
        _winapi.CreateJunction(str(target), str(link))
        self.addCleanup(lambda: os.path.isjunction(link) and os.rmdir(link))

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_copy_that_is_a_link_is_not_given(self):
        """E09: a strict app's or any app's copy that is a junction is withheld and denied."""
        for strict in (True, False):
            with self.subTest(strict=strict):
                self.project(strict=strict)
                files.unlink(self.copy / "main.py")
                self.copy.rmdir()
                self.junction(self.copy, self.root / f"elsewhere{int(strict)}")
                spec = self.spec()
                self.assertEqual(spec.add_dirs, [self.root / "projects" / "demo"])
                self.assertIn(f"Read({claude.rule_path(self.root / 'copies')}/demo/**)", spec.deny)
                os.rmdir(self.copy)

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_link_inside_a_strict_copy_or_repo(self):
        """E09: a junction inside a strict app's copy withholds it; a work folder's repo with one is denied."""
        self.project()
        self.junction(self.copy / "linked", self.root / "outside")
        repo = self.root / "projects" / "demo" / "work" / "w1" / "repo"
        self.junction(repo / "linked", self.root / "outside2")
        spec = self.spec()
        self.assertEqual(spec.add_dirs, [self.root / "projects" / "demo"])
        self.assertIn(f"Read({claude.rule_path(repo)}/**)", spec.deny)

    def test_a_copy_or_a_folder_that_cannot_be_walked(self):
        """E09: what can't be looked through counts as holding data."""
        self.project()
        requests = self.root / "projects" / "demo" / "work" / "requests"
        requests.mkdir(parents=True)
        real = os.scandir

        def scandir(path="."):
            if os.path.normcase(str(path)) in (os.path.normcase(str(self.copy)), os.path.normcase(str(requests))):
                raise PermissionError("no")
            return real(path)

        seq = self.send("why?")
        with mock.patch.object(rules.os, "scandir", scandir):
            spec = self.spec(seqs=[seq])
        self.assertEqual(spec.add_dirs, [self.root / "projects" / "demo"])
        self.assertIn(f"Read({claude.rule_path(requests)}/**)", spec.deny)

    def test_a_folder_rule_without_a_slash_is_seen_in_a_copy(self):
        """E09: a rule naming a folder covers what is in it."""
        self.project('extra_deny = ["Read(private)"]\n')
        (self.copy / "a" / "private").mkdir(parents=True)
        (self.copy / "a" / "private" / "x.txt").write_text("x", encoding="utf-8")
        self.assertEqual(self.spec().add_dirs, [self.root / "projects" / "demo"])

    def test_every_rules_file_that_cannot_be_read_stops_it(self):
        """E09: a malformed extra_deny, settings.json, config.json or rules.json, a section that isn't a table, or a
        project folder that isn't there."""
        seq = self.send("why?")
        self.project('extra_deny = "Read(/raw_data/**)"\n')
        self.refused(seq)
        self.project("extra_deny = [1]\n")
        self.refused(seq)
        self.project(path=self.root / "not-there")
        self.refused(seq)
        (self.root / "projects.toml").write_text("[projects]\ndemo = 5\n", encoding="utf-8")
        self.refused(seq)
        self.project()
        settings = self.home / ".claude" / "settings.json"
        for bad in ("[]", '{"permissions": []}', '{"permissions": {"deny": "x"}}', '{"permissions": {"deny": [1]}}'):
            settings.write_text(bad, encoding="utf-8")
            self.refused(seq, bad)
        files.unlink(settings)
        audits = self.home / ".claude_audits" / "config.json"
        audits.parent.mkdir()
        for bad in ("{broken", '{"never_read": "x"}'):
            audits.write_text(bad, encoding="utf-8")
            self.refused(seq, bad)
        files.unlink(audits)
        rule = self.root / "projects" / "demo" / "work" / "w1" / "rules.json"
        rule.parent.mkdir(parents=True)
        for bad in ("[]", '{"rules": []}', '{"rules": {"never_read": "x"}}', '{"rules": {"never_read": [1]}}'):
            rule.write_text(bad, encoding="utf-8")
            self.refused(seq, bad)
        files.unlink(rule)
        rule.mkdir()
        self.refused(seq, "a folder")

    def refused(self, seq, what=""):
        with self.assertRaises(rules.RulesUnreadable, msg=what):
            self.spec(seqs=[seq])

    def test_the_rules_of_every_source(self):
        """E09: extra_deny, settings.json and never_read, anchored to the copy and to work folders still to come."""
        self.project('extra_deny = ["Read(//c/elsewhere/**)"]\n', strict=False)
        (self.home / ".claude" / "settings.json").write_text(
            json.dumps({"permissions": {"deny": ["Read(~/.ssh/**)", "Read(**/*.mat)"]}}), encoding="utf-8-sig")
        (self.home / ".claude_audits").mkdir()
        (self.home / ".claude_audits" / "config.json").write_text('{"never_read": ["keys.txt"]}', encoding="utf-8")
        spec = self.spec()
        copy, work = claude.rule_path(self.copy), claude.rule_path(self.root / "projects" / "demo" / "work")
        for rule in ("Read(//c/elsewhere/**)", "Read(~/.ssh/**)", "Read(**/*.mat)", f"Read({copy}/**/*.mat)",
                     f"Read({copy}/**/keys.txt)", f"Read({work}/requests/**/*.mat)", f"Read({work}/*/repo/**/*.mat)",
                     f"Read({work}/*/app/**/keys.txt)", f"Read({work}/*/**/*.mat)"):
            self.assertIn(rule, spec.deny)
        self.assertEqual(spec.add_dirs, [self.root / "projects" / "demo", self.copy])

    def test_is_an_app_strict(self):
        """E09: projects.toml or any work item says so; what can't be read counts as strict."""
        self.assertFalse(rules.strict_app(self.ctx, "demo"))
        self.project(strict=False)
        self.assertFalse(rules.strict_app(self.ctx, "Demo"))
        self.project()
        self.assertTrue(rules.strict_app(self.ctx, "Demo"))
        self.project(strict=False)
        rule = self.root / "projects" / "demo" / "work" / "w1" / "rules.json"
        rule.parent.mkdir(parents=True)
        rule.write_text('{"rules": {"privacy": "strict"}}', encoding="utf-8")
        self.assertTrue(rules.strict_app(self.ctx, "demo"))
        rule.write_text("{broken", encoding="utf-8")
        self.assertTrue(rules.strict_app(self.ctx, "demo"))
        files.unlink(rule)
        (self.root / "projects.toml").write_text("[projects.demo\n", encoding="utf-8")
        self.assertTrue(rules.strict_app(self.ctx, "demo"))

    def test_the_copy_check_still_reads_what_it_can(self):
        """E09: copy-data keeps leaving a broken rules file out, where a reply stops."""
        entry = {"path": str(self.root / "not-there"), "extra_deny": ["Read(a)", 5]}
        self.assertEqual(rules.project_deny(entry, lenient=True), ["Read(a)"])
        with self.assertRaises(rules.RulesUnreadable):
            rules.project_deny(entry)

    def test_a_rule_from_outside_that_reaches_the_project_is_a_pattern(self):
        """E09: an absolute rule that covers or reaches into the project's folder is never skipped."""
        for rule, expected in (
                ("Read(//c/Projects/*/raw/**)", ["/raw/**"]),
                ("Read(C:/Projects/*/raw/**)", ["/raw/**"]),
                ("Read(//c/projects/D?mo/priv/)", ["/priv/**"]),
                ("Read(//c/Projects/**)", ["/**"]),
                ("Read(//c/Projects)", ["/**"]),
                ("Read(//c/**)", ["/**"]),
                ("Read(//c/**/secret/**)", ["**/secret/**"]),
                ("Read(//c/**/demo/keys.txt)", ["/keys.txt", "**/demo/keys.txt"]),     # both ways ** can match
                ("Read(//c/Projects/other/**)", []),
                ("Read(//d/Projects/**)", []),
                ("Read(//c/*.mat)", [])):
            with self.subTest(rule):
                self.assertCountEqual(rules.data_patterns([rule], "C:\\Projects\\demo"), expected)
        found = rules.data_patterns(["Read(//c/**/secret/**)"], "C:\\Projects\\demo")
        self.assertTrue(rules.is_data("secret/k", found) and rules.is_data("a/b/secret/k", found))
        self.assertFalse(rules.is_data("a/k", found))

    def test_a_home_rule_that_reaches_the_project_is_a_pattern(self):
        """E09: `~/` is the user's home folder."""
        project = "C:\\home\\work\\demo"
        for rule, expected in (("Read(~/work/demo/priv/**)", ["/priv/**"]), ("Read(~/work/*/raw/**)", ["/raw/**"]),
                               ("Read(~/**)", ["/**"]), ("Read(~)", ["/**"]), ("Read(~/.ssh/**)", [])):
            with self.subTest(rule):
                self.assertEqual(rules.data_patterns([rule], project, home="C:\\home"), expected)

    def test_the_local_settings_rules_count_too(self):
        """E09: `.claude\\settings.local.json` is gathered as `settings.json` is."""
        self.project(strict=False)
        (self.home / ".claude").mkdir(exist_ok=True)
        local = self.home / ".claude" / "settings.local.json"
        local.write_text(json.dumps({"permissions": {"deny": ["Read(/local/**)"]}}), encoding="utf-8")
        entry = {"path": str(self.home)}
        self.assertEqual(rules.project_deny(entry), ["Read(/local/**)"])
        self.assertEqual(rules.project_deny(entry, lenient=True), ["Read(/local/**)"])
        local.write_text("{broken", encoding="utf-8")
        self.assertEqual(rules.project_deny(entry, lenient=True), [])
        with self.assertRaises(rules.RulesUnreadable):
            rules.project_deny(entry)

    def test_a_named_folder_covers_what_is_in_it(self):
        """E09: a reply's rules never rest on how a bare name is read: each also denies what is under it."""
        self.project('extra_deny = ["Read(private)", "Read(/priv)"]\n', strict=False)
        rule = self.root / "projects" / "demo" / "work" / "w1" / "rules.json"
        rule.parent.mkdir(parents=True)
        rule.write_text('{"rules": {"never_read": ["keys"]}}', encoding="utf-8")
        deny = self.spec().deny
        copy, work = claude.rule_path(self.copy), claude.rule_path(rule.parent)
        for base in (f"{copy}/**/private", f"{copy}/priv", f"{copy}/**/keys", f"{work}/repo/**/keys"):
            self.assertIn(f"Read({base})", deny)
            self.assertIn(f"Read({base}/**)", deny)
        self.assertFalse([r for r in deny if r.endswith("/**/**)")])

    def test_a_work_items_absolute_never_read_reaches_the_copy(self):
        """E09: a `never_read` that names a folder of your project by its whole path is not skipped."""
        self.project(strict=False)
        rule = self.root / "projects" / "demo" / "work" / "w1" / "rules.json"
        rule.parent.mkdir(parents=True)
        rule.write_text(json.dumps({"rules": {"never_read": [str(self.home / "priv")]}}), encoding="utf-8")
        self.assertIn(f"Read({claude.rule_path(self.copy)}/priv/**)", self.spec().deny)

    def test_a_rule_that_goes_up_reaches_the_project(self):
        """E09: `..` in a rule or in the project's own path never hides a folder from the rule."""
        demo = "C:\\Projects\\demo"
        for rule, path, expected in (
                ("Read(//c/Projects/other/../demo/raw/**)", demo, ["/raw/**"]),
                ("Read(C:/Projects/demo/sub/../raw/**)", demo, ["/raw/**"]),
                ("Read(/sub/../raw/**)", demo, ["/raw/**"]),
                ("Read(./sub/./../raw/)", demo, ["/raw/**", "**/raw/**"]),         # no `/` in front: at any depth
                ("Read(//c/Projects/demo/raw/**)", "C:\\Projects\\a\\..\\demo", ["/raw/**"]),
                ("Read(../demo/raw/**)", demo, ["/raw/**"]),
                ("Read(../*/raw/**)", demo, ["/raw/**"]),
                ("Read(..)", demo, ["/**"]),
                ("Read(../other/raw/**)", demo, []),
                ("Read(../demo/raw/**)", "", ["/raw/**"]),                        # its name isn't known: it may be this one
                ("Read(//c/Projects/*/../demo/raw/**)", demo, ["/raw/**"]),
                ("Read(//c/Projects/x/**/../../demo/raw/**)", demo, ["/raw/**"]),
                ("Read(/a/**/../raw)", demo, ["/a/**/raw", "/raw"]),             # both ways ** can be read
                ("Read(a/**/../raw)", demo, ["/a/**/raw", "**/a/**/raw", "/raw", "raw"]),
                ("Read(//c/../../Projects/demo/raw/**)", "C:\\..\\Projects\\demo", ["/raw/**"])):
            with self.subTest(rule, path=path):
                self.assertCountEqual(rules.data_patterns([rule], path), expected)
        home = rules.data_patterns(["Read(~/a/../work/demo/raw/**)"], "C:\\home\\work\\demo", home="C:\\home")
        self.assertEqual(home, ["/raw/**"])
        self.assertTrue(rules.is_data("raw/a.mat", rules.data_patterns(["Read(/sub/../raw/**)"], demo)))

    def test_a_rule_without_a_slash_in_front_holds_in_a_folder_further_down(self):
        """E09: `Read(secrets/**)` also covers `src/secrets/`: a strict copy that holds one is withheld, and the run's
        rules say it for each folder. A work item's `never_read` keeps the one file it names."""
        self.project('extra_deny = ["Read(secrets/**)", "Read(./keys/a.txt)"]\n')
        rule = self.root / "projects" / "demo" / "work" / "w1" / "rules.json"
        rule.parent.mkdir(parents=True)
        rule.write_text('{"rules": {"never_read": ["data/", "notes/plan.txt"]}}', encoding="utf-8")
        copy, work = claude.rule_path(self.copy), claude.rule_path(rule.parent)
        seq = self.send("why?")
        spec = self.spec(seqs=[seq])
        self.assertIn(self.copy, spec.add_dirs)
        for base in (copy, work, f"{work}/repo"):
            for wanted in ("secrets/**", "**/secrets/**", "keys/a.txt", "**/keys/a.txt", "data/**", "**/data/**",
                           "notes/plan.txt"):
                self.assertIn(f"Read({base}/{wanted})", spec.deny)
            self.assertNotIn(f"Read({base}/**/notes/plan.txt)", spec.deny)
        for name, given in (("src/secrets/x", False), ("a/b/keys/a.txt", False), ("src/data/x", False),
                            ("src/notes/plan.txt", True), ("notes/plan.txt", False)):
            with self.subTest(name):
                path = self.copy / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("x", encoding="utf-8")
                self.assertEqual(self.copy in self.spec(seqs=[seq]).add_dirs, given)
                files.unlink(path)

    def test_classes_and_braces_in_a_rule(self):
        """E09: `[...]` is one character, as in gitignore, `{a,b}` each of its words; both also count as they are written."""
        demo = "C:\\Projects\\demo"
        for rule in ("Read(//c/Projects/[Dd]emo/raw/**)", "Read(C:/Projects/[!x]emo/raw/**)",
                     "Read(//c/Projects/{demo,other}/raw/**)", "Read(//c/{Projects/{x,demo},y}/raw/**)"):
            with self.subTest(rule):
                self.assertEqual(rules.data_patterns([rule], demo), ["/raw/**"])
        self.assertEqual(rules.data_patterns(["Read(//c/Projects/[!d]emo/raw/**)"], demo), [])
        self.assertEqual(rules.data_patterns(["Read(//c/Projects/[demo]/raw/**)"], "C:\\Projects\\[demo]"), ["/raw/**"])
        for pattern, yes, no in (
                ("data_[0-9].csv", ["data_1.csv", "a/data_9.csv", "data_[0-9].csv"], ["data_x.csv", "data_12.csv"]),
                ("[^a]b", ["xb"], ["ab", "/b"]),
                ("**/*.{mat,gcf}", ["a.mat", "x/y.GCF", "x.{mat,gcf}"], ["a.m", "a.csv"]),
                ("/raw{,_data}/{a,b{1,2}}.txt", ["raw/a.txt", "raw_data/b2.txt"], ["raw/b.txt", "raw_dat/a.txt"]),
                ("part{1..9}.csv", ["part3.csv", "part12.csv"], ["art3.csv"]),
                ("[z-a].csv", ["m.csv", "[z-a].csv"], ["mm.csv"]),                # not a range: any one character
                ("n[[:digit:]].csv", ["n1.csv"], ["n12.csv"]),
                ("data[1.csv", ["data[1.csv"], ["data1.csv"]),                    # never closed: a bracket in the name
                ("{a,b.txt", ["{a,b.txt"], ["a", "b.txt"])):
            for path in yes:
                self.assertTrue(rules.is_data(path, [pattern]), (path, pattern))
                self.assertTrue(rules.is_data(path, rules.data_patterns([f"Read({pattern})"], demo)), (path, pattern))
            for path in no:
                self.assertFalse(rules.is_data(path, [pattern]), (path, pattern))
        self.assertIn("raw?old?.csv", rules.data_patterns(["Read(raw\\[old\\].csv)"], demo))       # gitignore's own escape

    def test_a_rule_with_too_many_words_covers_its_folder(self):
        """E09: a rule that can't be spelled out protects more, never less, and no rule takes for ever."""
        many = "{a,b}" * 12
        for rule, path in ((f"Read(/data/x{many}/y)", "data/x/z"), ("Read(/data/" + "{" * 5000 + ")", "data/z"),
                           (f"Read({many})", "any/thing"), ("Read(" + "**/../a/b/" * 900 + "x)", "any/thing"),
                           ("Read(/" + "".join(f"{i}/**/../" for i in range(40)) + "x)", "any/thing")):
            with self.subTest(rule[:30]):
                self.assertTrue(rules.is_data(path, rules.data_patterns([rule], "C:\\Projects\\demo")))

    def test_every_way_to_write_a_rule_holds_in_the_run(self):
        """E09: `..`, `[...]` and `{...}` withhold a strict copy that holds what they name, and are written out in the
        run's rules, since Claude Code knows no `{a,b}`; the rule as it was written stays."""
        self.project()
        home = self.home.as_posix()
        up = f"{self.home.parent.as_posix()}/x/../{self.home.name}"
        for rule, data in ((f"Read({up}/raw/**)", "raw/a.bin"), ("Read(/sub/../raw/**)", "raw/a.bin"),
                           (f"Read({home[:-1]}[{home[-1]}]/raw/**)", "raw/a.bin"), ("Read(data_[0-9].csv)", "sub/data_1.csv"),
                           (f"Read({home}/{{raw,x}}/**)", "raw/a.bin"), ("Read(**/*.{mat,gcf})", "sub/a.gcf")):
            with self.subTest(rule):
                self.project(f"extra_deny = ['{rule}']\n")
                seq = self.send("why?")
                spec = self.spec(seqs=[seq])
                self.assertIn(self.copy, spec.add_dirs)
                self.assertIn(rule, spec.deny)
                held = [r[7:-1].split("/", 1)[1] for r in spec.deny if r.startswith(f"Read({claude.rule_path(self.copy)}/")]
                there = f"{claude.rule_path(self.copy)[2:]}/{data}".split("/", 1)[1]
                self.assertTrue(rules.is_data(there, [r for r in held if "{" not in r]), held)
                path = self.copy / data
                path.parent.mkdir(exist_ok=True)
                path.write_text("x", encoding="utf-8")
                self.assertNotIn(self.copy, self.spec(seqs=[seq]).add_dirs)
                files.unlink(path)
        self.project("extra_deny = ['Read(~/{.ssh,.aws/../keys}/**)']\n")
        for name in (".ssh", "keys"):
            self.assertIn(f"Read({claude.rule_path(Path.home())}/{name}/**)", self.spec().deny)
        self.project("extra_deny = ['Read(/raw/**']\n")                          # no closing bracket: not a rule at all
        self.refused(self.send("why?"))

    def test_a_folder_with_a_bracket_in_its_name(self):
        """E09: a rule under a folder such as `x [1]` holds there: `[1]` alone would mean the one character 1."""
        folder = self.root / "x [1]"
        folder.mkdir()
        (rule,) = rules.anchored(["Read(/raw/**)"], "C:\\Projects\\demo", folder)
        self.assertEqual(rule, f"Read({claude.rule_path(self.root)}/x ?1?/raw/**)")

    def test_never_read_with_a_whole_path(self):
        """E09: `//c/...`, `C:/...` and `~` in a never_read keep their meaning, in the project and outside it."""
        self.assertEqual(rules.pattern_rules(["//c/Projects/demo/priv/**", "//data/", "~/.ssh/**", "~", "C:\\Other\\"]),
                         ["Read(//c/Projects/demo/priv/**)", "Read(c/Projects/demo/priv/**)", "Read(//data/**)",
                          "Read(data/**)", "Read(~/.ssh/**)", "Read(~/**)", "Read(**/~)", "Read(C:/Other/**)"])
        self.project(strict=False)
        rule = self.root / "projects" / "demo" / "work" / "w1" / "rules.json"
        rule.parent.mkdir(parents=True)
        inside = claude.rule_path(self.home) + "/priv/**"
        rule.write_text(json.dumps({"rules": {"never_read": [inside, "~/.ssh/**", "C:/Other/**", "*.key", "!a/b.txt"]}}),
                        encoding="utf-8")
        deny = self.spec().deny
        for wanted in (f"Read({inside})", f"Read({claude.rule_path(self.copy)}/priv/**)", "Read(~/.ssh/**)",
                       "Read(C:/Other/**)", "Read(//c/Other/**)", "Read(**/*.key)"):
            self.assertIn(wanted, deny)
        self.assertFalse([r for r in deny if r.startswith("Read(!")])             # it would take away from another rule

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_project_folder_that_is_a_link(self):
        """E09: a rule may name your project's folder by the link or by the real place, whichever projects.toml has."""
        real, link = self.root / "real", self.root / "linked"
        self.junction(link, real)
        for path, named in ((link, real), (real, link)):
            with self.subTest(path.name):
                self.project(f"extra_deny = ['Read({named.as_posix()}/secret/**)']\n", path=path)
                seq = self.send("why?")
                self.assertIn(f"Read({claude.rule_path(self.copy)}/secret/**)", self.spec(seqs=[seq]).deny)
                secret = self.copy / "secret" / "a.mat"
                secret.parent.mkdir()
                secret.write_text("x", encoding="utf-8")
                self.assertEqual(self.spec(seqs=[seq]).add_dirs, [self.root / "projects" / "demo"])
                files.unlink(secret)
                secret.parent.rmdir()

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_links_in_the_records(self):
        """E09: for every app, a link in its records that leads out of them, to a place a rule covers, or round in a circle
        is denied by name, and the place outside too; one that stays inside isn't. `.git` isn't looked into."""
        records = self.root / "projects" / "demo"
        outside = self.root / "outside [1]"
        for strict in (False, True):
            with self.subTest(strict=strict):
                self.project('extra_deny = ["Read(/raw/**)"]\n', strict=strict)
                links = {"attachments/link": outside, "work/w1/repo": self.root / "outside2", "notes/data": records / "raw",
                         "notes/fine": records / "plans", "notes/copy": self.copy, "notes/all": self.root,
                         ".git/link": outside}
                for name, target in links.items():
                    self.junction(records / name, target)
                spare = records / "spare"
                self.junction(records / "circle", spare)
                spare.rmdir()
                self.junction(spare, records / "circle")
                deny = self.spec().deny
                base = claude.rule_path(records)
                for name in ("attachments/link", "work/w1/repo", "notes/data", "notes/copy", "notes/all", "circle"):
                    self.assertIn(f"Read({base}/{name}/**)", deny, name)
                self.assertIn(f"Read({claude.rule_path(self.root)}/outside ?1?/**)", deny)
                for name in ("notes/fine", ".git/link"):
                    self.assertNotIn(f"Read({base}/{name}/**)", deny, name)
                for folder in (self.copy, self.root):               # the reply works in these: only the link is shut
                    self.assertNotIn(f"Read({claude.rule_path(folder)}/**)", deny)
                for name in (*links, "circle", "spare"):
                    os.rmdir(records / name)

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_folder_full_of_links_is_denied_whole(self):
        """E09: one rule for it, not hundreds; and never more than `FEW_RULES` places in all."""
        self.project(strict=False)
        records = self.root / "projects" / "demo"
        for i in range(rules.FEW_LINKS + 1):
            self.junction(records / "many" / f"l{i}", self.root / "outside")
        for i in range(rules.FEW_LINKS):
            self.junction(records / "few" / f"l{i}", self.root / "outside")
        self.junction(records / "in" / "l0", records / "plans")                 # stays inside: fine, unless there are too many
        base = claude.rule_path(records)
        seq = self.send("why?")
        deny = self.spec(seqs=[seq]).deny
        self.assertIn(f"Read({base}/many/**)", deny)
        self.assertNotIn(f"Read({base}/many/l0/**)", deny)
        self.assertIn(f"Read({base}/few/l0/**)", deny)
        for name in ("few", "in", "in/l0"):
            self.assertNotIn(f"Read({base}/{name}/**)", deny)
        with mock.patch.object(reads, "FEW_RULES", 10):                          # by their folders then, looked at or not
            deny = self.spec(seqs=[seq]).deny
        for name in ("few", "in"):
            self.assertIn(f"Read({base}/{name}/**)", deny)
        self.assertNotIn(f"Read({base}/**)", deny)

    def test_records_that_cannot_be_looked_through(self):
        """E09: a folder that can't be listed may hold any link, so the rules aren't known; one deleted meanwhile doesn't."""
        self.project(strict=False)
        seq = self.send("why?")
        odd = self.root / "projects" / "demo" / "work" / "w1" / "odd"
        odd.mkdir(parents=True)
        real, error = os.scandir, PermissionError("no")

        def scandir(path="."):
            if os.path.normcase(str(path)) == os.path.normcase(str(odd)):
                raise error
            return real(path)

        with mock.patch.object(rules.os, "scandir", scandir):
            self.refused(seq)
            error = FileNotFoundError("gone")
            self.assertEqual(self.spec(seqs=[seq]).add_dirs[0], self.root / "projects" / "demo")

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_links_in_the_copy(self):
        """E09: the app's copy is looked through for links as its records are, for an app that isn't strict too."""
        self.project('extra_deny = ["Read(/raw/**)"]\n', strict=False)
        records, outside = self.root / "projects" / "demo", self.root / "outside"
        links = {"src/link": outside, "src/data": self.copy / "raw", "src/fine": self.copy / "lib", "src/all": self.root,
                 "src/records": records, ".git/link": outside}
        for name, target in links.items():
            self.junction(self.copy / name, target)
        spec = self.spec()
        self.assertIn(self.copy, spec.add_dirs)
        base = claude.rule_path(self.copy)
        for name in ("src/link", "src/data", "src/all", "src/records"):
            for rule in (f"Read({base}/{name})", f"Read({base}/{name}/**)"):
                self.assertIn(rule, spec.deny)
        self.assertIn(f"Read({claude.rule_path(outside)}/**)", spec.deny)
        for name in ("src/fine", ".git/link"):
            self.assertNotIn(f"Read({base}/{name}/**)", spec.deny)
        for folder in (self.copy, self.root, records):
            self.assertNotIn(f"Read({claude.rule_path(folder)}/**)", spec.deny)

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_link_to_a_folder_that_holds_a_denied_link(self):
        """E09: it opens the denied one by another path, however many links are in between, in the copy and in the records."""
        self.project(strict=False)
        records = self.root / "projects" / "demo"
        for folder in (self.copy, records):
            for name, target in {"sub/all": self.root, "sub/state": self.ctx.state, "shortcut": folder / "sub",
                                 "deep/second": folder / "Sub", "first": folder / "deep", "here": folder,
                                 "fine": folder / "lib", "lib/fine": folder / "lib2"}.items():
                self.junction(folder / name, target)
        (self.ctx.state / "phone").mkdir(parents=True, exist_ok=True)
        self.junction(self.copy / "phone", self.ctx.state / "phone")
        spec = self.spec()
        for folder in (self.copy, records):
            base = claude.rule_path(folder)
            for name in ("sub/all", "sub/state", "shortcut", "deep/second", "first", "here"):
                for rule in (f"Read({base}/{name})", f"Read({base}/{name}/**)"):
                    self.assertIn(rule, spec.deny)
            for name in ("fine", "lib/fine"):
                self.assertNotIn(f"Read({base}/{name}/**)", spec.deny)
        # where a link leads is denied too, but never a folder the reply itself works in
        self.assertIn(f"Read({claude.rule_path(self.ctx.state / 'phone')}/**)", spec.deny)
        for folder in (self.root, self.ctx.state, self.copy, records):
            self.assertNotIn(f"Read({claude.rule_path(folder)}/**)", spec.deny)

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_copy_full_of_links(self):
        """E09: a folder of links in the copy is one rule, and no copy makes more than `FEW_RULES` places."""
        self.project(strict=False)
        packages = self.copy / "node_modules"
        for i in range(rules.FEW_LINKS + 1):
            self.junction(packages / f"l{i}", self.root / "outside")
        for i in range(12):
            self.junction(packages / ".store" / f"p{i}" / "l", self.root / "outside")
        base = claude.rule_path(packages)
        seq = self.send("why?")
        deny = self.spec(seqs=[seq]).deny
        self.assertIn(f"Read({base}/**)", deny)
        self.assertIn(f"Read({base}/.store/p0/l/**)", deny)
        self.assertNotIn(f"Read({base}/l0/**)", deny)
        with mock.patch.object(reads, "FEW_RULES", 10):
            deny = self.spec(seqs=[seq]).deny
        self.assertIn(f"Read({base}/.store/**)", deny)
        self.assertFalse([rule for rule in deny if "/.store/p" in rule])

    def test_a_copy_that_cannot_be_looked_through(self):
        """E09: a folder in it that can't be listed may hold any link, so the reply goes on without the copy, strict or
        not."""
        self.project(strict=False)
        odd = self.copy / "src" / "odd"
        odd.mkdir(parents=True)
        real = os.scandir

        def scandir(path="."):
            if os.path.normcase(str(path)) == os.path.normcase(str(odd)):
                raise PermissionError("no")
            return real(path)

        seq = self.send("why?")
        with mock.patch.object(rules.os, "scandir", scandir):
            spec = self.spec(seqs=[seq])
        self.assertEqual(spec.add_dirs, [self.root / "projects" / "demo"])
        self.assertIn(f"Read({claude.rule_path(self.copy)}/**)", spec.deny)
        self.assertIn(self.copy, self.spec(seqs=[seq]).add_dirs)

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_work_folder_that_is_a_link(self):
        """E09: its rules still count and it is denied whole; one that leads nowhere, or records that are a link, stop it."""
        self.project(strict=False)
        records, away = self.root / "projects" / "demo", self.root / "away"
        self.junction(records / "work" / "w1", away)
        (away / "rules.json").write_text('{"rules": {"never_read": ["priv/"], "privacy": "strict"}}', encoding="utf-8")
        seq = self.send("why?")
        deny = self.spec(seqs=[seq]).deny
        self.assertTrue(rules.strict_app(self.ctx, "demo"))
        for rule in (f"Read({claude.rule_path(records)}/work/w1/**)", f"Read({claude.rule_path(away)}/**)",
                     f"Read({claude.rule_path(self.copy)}/priv/**)"):
            self.assertIn(rule, deny)
        files.unlink(away / "rules.json")
        away.rmdir()
        self.refused(seq, "a link that leads nowhere")
        self.assertTrue(rules.strict_app(self.ctx, "demo"))
        self.junction(self.root / "projects" / "other", self.root / "elsewhere")
        with self.assertRaises(rules.RulesUnreadable):
            rules.reply_reads(self.ctx, "other")

    def test_the_idea_thinkerer_itself_by_kind_or_by_name(self):
        """E09: either one alone keeps its copy from a reply."""
        apps.save_app(self.ctx, {"name": "helper", "title": "Helper", "kind": "itself"})
        (self.root / "projects" / apps.SELF).mkdir()
        for name in ("helper", apps.SELF, apps.SELF.upper()):
            with self.subTest(name):
                (self.root / "copies" / name).mkdir(parents=True, exist_ok=True)
                given, deny = rules.reply_reads(self.ctx, name)
                self.assertEqual(given, [self.root / "projects" / name])
                self.assertIn(f"Read({claude.rule_path(self.root / 'copies')}/{name}/**)", deny)

    def test_a_drive_letter_rule_is_a_project_rule(self):
        """E09: `C:/...` counts as `//c/...` does, the project's own folder included."""
        self.assertEqual(rules.data_patterns(["Read(C:/Projects/X/raw/**)", "Read(c:\\projects\\x\\a.txt)",
                                              "Read(D:/other/**)", "Read(//c/Projects/X)"], "C:\\Projects\\X"),
                         ["/raw/**", "/a.txt", "/**"])


class Flow(Base):
    def test_only_what_waits_on_this_one_is_told(self):
        """E09: an idea whose key begins like another's isn't it, and an app's spelling doesn't count."""
        for name in ("idea-1", "idea-10"):
            timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "x"}, idea=name)
        for owner, question in ((lanes.Owner(idea="idea-10"), "Which lamp?"), (lanes.Owner(app="DEMO"), "Which page?")):
            lanes.mark(self.ctx, owner, 1, NOW)
            lanes.release(self.ctx, owner, 1, asks=question, now=NOW)
        self.assertNotIn("Which", reply._standing(self.ctx, lanes.Owner(idea="idea-1")))
        self.assertIn("Which lamp?", reply._standing(self.ctx, lanes.Owner(idea="idea-10")))
        work = types.SimpleNamespace(app="Demo", id="w1", progress=None)
        with mock.patch.object(reply.work_store, "all_work", return_value=[work]):
            said = reply._standing(self.ctx, DEMO)
        self.assertIn("Which page?", said)
        self.assertIn("- work w1: not planned yet", said)
        self.assertNotIn("lamp", said)

    def test_the_reply_flow(self):
        """E65: a flow of the registry, with one stage and no tasks."""
        self.assertIn(reply.FLOW, registry.flows())
        self.assertEqual(sorted(reply.FLOW.stages), ["reply_asks"])
        self.assertEqual(registry.check(registry.flows(), registry.module_names()), [])
        self.assertEqual(reply.FLOW.tasks(self.ctx, self.ctx.config, NOW), [])

    def test_a_question_that_names_a_strict_app_stays_out_of_notifications(self):
        """E32: by the idea's line, its proposal's title or the question itself, without backticks; and all of them while
        which apps are strict isn't known."""
        apps.save_app(self.ctx, {"name": "quiet_lab", "title": "Night Watch", "kind": "built_here"})
        toml = self.root / "projects.toml"
        files.write_text(toml, "[projects.quiet_lab]\nprivacy = \"strict\"\n")
        lines = ["A page for Night Watch", "A lamp", "A clock"]
        files.write_text(self.root / "ideas" / "inbox.md", "## Your ideas\n\n" + "".join(f"- {x}\n" for x in lines))
        for line, question in zip(lines, ("Which page?", "As in quiet-lab?", "Which clock?")):
            owner = lanes.Owner(idea=ideas.idea_key(line))
            timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "x"}, idea=owner.idea)
            lanes.mark(self.ctx, owner, 1, NOW)
            lanes.release(self.ctx, owner, 1, asks=question, now=NOW)
        told = needs.for_notify(self.ctx, [reply.FLOW])
        self.assertEqual([t.text for t in told].count(needs.STRICT_TEXT), 2)
        shown = str([(t.title, t.text) for t in told])
        self.assertIn("Which clock?", shown)
        for word in ("Night", "quiet", "lamp"):
            self.assertNotIn(word, shown)
        files.write_text(toml, "[projects")
        self.assertEqual({t.text for t in needs.for_notify(self.ctx, [reply.FLOW])}, {needs.STRICT_TEXT})

    def test_the_prompt_says_where_the_work_stands(self):
        """E09: the history before the message, cut, and what waits for the user on this app."""
        timeline.append(self.ctx, {"who": "claude", "kind": "change", "text": "o" * 2000}, app="demo")
        work = self.root / "projects" / "demo" / "work" / "w1"
        work.mkdir(parents=True)
        (work / "item.json").write_text("{}", encoding="utf-8")
        (work / "PROGRESS.md").write_text("State: BLOCKED\n", encoding="utf-8")
        prompt = self.spec().prompt
        self.assertIn("o" * 1499, prompt)
        self.assertNotIn("o" * 1600, prompt)
        self.assertIn("w1", prompt)
        self.assertIn("BLOCKED", prompt)


class AskedOnceMore(Base):
    """G5 step 40: the reply about to start is given the checks to ask again."""

    def test_the_run_gets_the_same_checks(self):
        """E36."""
        private: list = []
        seen: list = []

        def claude_run(ctx, spec, cfg, **given):
            seen.append(given["still"]())
            private.append(True)
            seen.append(given["still"]())
            return RunResult("20270115-090000-reply", "killed: private", NOW, NOW + 1)

        self.send("why?")
        hooks = trigger.Hooks(env_checks=[lambda c, s: "private" if private else None])
        reply.run(self.ctx, "demo", hooks, self.world(claude_run=claude_run), lane_wait=0.0)
        self.assertEqual(seen, [None, "private"])
        self.assertTrue(self.talk()[-1].get("failed_reply"))


if __name__ == "__main__":
    unittest.main()
