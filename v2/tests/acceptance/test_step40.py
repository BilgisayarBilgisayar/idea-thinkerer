"""Acceptance tests of step 40 (G5 brief, recipe 1.4): a rule from the conversation, and the privacy switches.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import os
import sys
import unittest
from unittest import mock

if not (support.CODE / "steps" / "40-report.md").exists():
    raise unittest.SkipTest("step 40 isn't built yet (no v2\\steps\\40-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import claude, queue, watch  # noqa: E402
from thinkerer.engine.decide import Task  # noqa: E402
from thinkerer.engine.phases import RunSpec  # noqa: E402
from thinkerer.flows import privacy, reads, rule_card, rules  # noqa: E402
from thinkerer.store import apps, files, journal, timeline  # noqa: E402

NOW = support.NOW


class Bed(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.fill()

    def fill(self):
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        (self.root / "ideas").mkdir()
        apps.save_app(self.ctx, {"name": "here", "title": "Here", "kind": "built_here"})
        folder = self.root / "yours"
        folder.mkdir()
        (self.ctx.copies / "yours").mkdir(parents=True)
        apps.save_app(self.ctx, {"name": "yours", "title": "Yours", "kind": "your_folder", "folder": str(folder)})
        files.write_text(self.root / "projects.toml", f"[projects.yours]\npath = '{folder}'\n")
        self.ctx.projects = apps.read_projects(self.ctx)
        for app in ("here", "yours"):
            work = self.root / "projects" / app / "work" / "one"
            work.mkdir(parents=True)
            files.write_json(work / "item.json", {"id": "one", "app": app, "base_session": {"id": "x"}})
            files.write_json(work / "rules.json", {"rules": {"internet": "open"}, "history": []})

    def values(self, app, work="one"):
        return rules.effective(self.ctx, app, work).values

    def settings(self, app):
        return apps.settings_of(self.ctx, app)

    def on(self, app, switch, on=True):
        """The switch pressed, with the yes to what it said."""
        ask = privacy.asked(self.ctx, app, switch, on)
        return privacy.set_switch(self.ctx, app, switch, on, confirmed=True, h=ask.h)


class FromAMessage(Bed):
    def replied(self, app, rule):
        entry = {"who": "claude", "kind": "reply", "outcome": "confirm", "understood": "x", "text": "x"}
        return timeline.append(self.ctx, {**entry, **({"rule": rule} if rule else {})}, app=app)

    def test_a_rule_holds_after_the_press_and_not_before(self):
        """E31: for the whole app, with its history, in the next run's rules; Take it back takes it out."""
        for app in ("here", "yours"):
            with self.subTest(app):
                seq = self.replied(app, "Always write the tests with pytest.")
                card = rule_card.of_reply(self.ctx, app, seq)
                self.assertEqual(self.values(app)["words"], [])
                self.assertEqual(rule_card.apply(self.ctx, app, card, work=None), ["words"])
                text = rules.exec_rules(self.ctx, rules.effective(self.ctx, app, "one"))
                self.assertIn("Always write the tests with pytest.", text)
                kept = files.read_json(self.root / "projects" / app / "rules.json", {})
                self.assertEqual((kept["history"][-1]["rule"], kept["history"][-1]["by"]), ("words", "conversation"))
                last = timeline.read(self.ctx, app=app)[-1]
                self.assertEqual((last["who"], last["kind"], last["rule_of"]), ("you", "decision", seq))
                journal.take_back(self.ctx, journal.action_of(self.ctx, last["seq"], app=app).id)
                self.assertEqual(self.values(app)["words"], [])

    def test_a_line_the_program_knows(self):
        """What the runs may do is that rule itself; about the app itself, it stays in the user's words."""
        rule_card.apply(self.ctx, "here", rule_card.of_reply(self.ctx, "here", self.replied("here", "never_read: add *.csv")), work=None)
        self.assertEqual((self.values("here")["never_read"], self.values("here")["words"]), (["*.csv"], []))
        said = "This app never uses the internet."
        rule_card.apply(self.ctx, "here", rule_card.of_reply(self.ctx, "here", self.replied("here", said)), work=None)
        self.assertEqual(self.values("here")["words"], [said])
        self.assertIsNone(rule_card.of_reply(self.ctx, "here", self.replied("here", None)))

    def test_no_message_makes_an_app_less_private(self):
        """X029, X033, E36: refused, with the reason; what else gives a run more is named before the press."""
        privacy.set_switch(self.ctx, "here", "strict", True)
        for text in ("privacy: normal", "internet: open"):
            with self.subTest(text):
                card = rule_card.of_reply(self.ctx, "here", self.replied("here", text))
                self.assertTrue(card.lines[0].error)
                self.assertEqual(card.ready(), [])
                rule_card.apply(self.ctx, "here", card, work=None)
        self.assertEqual((self.values("here")["privacy"], self.values("here")["internet"]), ("strict", "packages"))
        words = rule_card.of_reply(self.ctx, "here", self.replied("here", "Gemini may read this app."))
        rule_card.apply(self.ctx, "here", words, work=None)
        self.assertFalse(queue.gemini_allowed("strict", self.settings("here")))
        site = rule_card.of_reply(self.ctx, "yours", self.replied("yours", "sites: add api.example.org"))
        self.assertIn("api.example.org", site.lines[0].risk)

    def test_making_it_strict_from_a_message_is_the_whole_switch(self):
        """The line `privacy: strict` does what the switch does, for the whole app; it can't be taken back from there."""
        self.on("yours", "allow_gemini")
        card = rule_card.of_reply(self.ctx, "yours", self.replied("yours", "privacy: strict"))
        self.assertEqual(rule_card.apply(self.ctx, "yours", card, work="one"), ["privacy"])
        self.assertTrue(rules.strict_app(self.ctx, "yours"))
        self.assertFalse(queue.gemini_allowed("strict", self.settings("yours")))
        self.assertIs(files.read_json(self.root / "projects" / "yours" / "app.json", {})["refresh_copy"], True)
        self.assertFalse(journal.can_take_back(self.ctx, journal.actions(self.ctx)[0].id)[0])

    def test_the_card_of_a_change(self):
        """V001, X028: v1's section with its lines, in order; for this piece of work only, or for all of the app's."""
        text = ("Fine.\n\n### Rule change\n- internet: packages\n- sites: add mathworks.com\nWhy: the check needs it\n"
                "Risk: data can go there\n\nOutcome: applied\n")
        card = rule_card.check(rule_card.parse_suggestion(text), rules.effective(self.ctx, "yours", "one"))
        self.assertEqual([(line.kind, bool(line.error)) for line in card.lines], [("internet", False), ("sites", False)])
        self.assertIn("mathworks.com", card.lines[1].risk)
        self.assertEqual(rule_card.apply(self.ctx, "yours", card, work="one"), ["internet", "sites"])
        self.assertEqual(self.values("yours")["sites"], ["mathworks.com"])
        self.assertNotIn("sites", self.settings("yours"))
        rule_card.apply(self.ctx, "yours", card, work=None)
        self.assertEqual(self.settings("yours")["sites"], ["mathworks.com"])
        self.assertIsNone(rule_card.parse_suggestion("no section"))


class Switches(Bed):
    def test_stricter_is_at_once(self):
        """E36, X007, X054: no question; an open internet and Gemini go, and the shared start of every work."""
        for app in ("here", "yours"):
            with self.subTest(app):
                self.on(app, "allow_gemini")
                privacy.set_switch(self.ctx, app, "strict", True)
                self.assertTrue(rules.strict_app(self.ctx, app))
                self.assertEqual((self.values(app)["privacy"], self.values(app)["internet"]), ("strict", "packages"))
                self.assertFalse(queue.gemini_allowed("strict", self.settings(app)))
                item = files.read_json(self.root / "projects" / app / "work" / "one" / "item.json", {})
                self.assertNotIn("base_session", item)
                self.assertEqual(timeline.read(self.ctx, app=app)[-1]["kind"], "decision")
                (self.root / "projects" / app / "work" / "next").mkdir()
                self.assertEqual(self.values(app, "next")["privacy"], "strict")
        self.assertIs(files.read_json(self.root / "projects" / "yours" / "app.json", {})["refresh_copy"], True)

    def test_looser_only_with_the_users_yes(self):
        """The yes is to what the page said: without it, or when something changed since, nothing happens."""
        for app in ("here", "yours"):
            privacy.set_switch(self.ctx, app, "strict", True)
            for switch, on in (("strict", False), ("allow_gemini", True), ("gemini_checks", True)):
                with self.subTest(app=app, switch=switch):
                    ask = privacy.asked(self.ctx, app, switch, on)
                    self.assertTrue(ask.loosens)
                    self.assertTrue(ask.says)
                    before = dict(self.settings(app))
                    with self.assertRaises(privacy.NeedsYes):
                        privacy.set_switch(self.ctx, app, switch, on, h=ask.h)
                    with self.assertRaises(privacy.Stale):
                        privacy.set_switch(self.ctx, app, switch, on, confirmed=True, h="0" * 64)
                    self.assertEqual(self.settings(app), before)
            self.assertFalse(privacy.asked(self.ctx, app, "allow_gemini", False).loosens)
            self.on(app, "allow_gemini")
            self.assertTrue(queue.gemini_allowed("strict", self.settings(app)))
            self.on(app, "strict", False)
            self.assertFalse(rules.strict_app(self.ctx, app))

    def test_while_a_run_is_going_on_the_app(self):
        """Looser waits; stricter never does, and stops the run that is going."""
        run_dir = self.ctx.state / "run-files" / "r"
        run_dir.mkdir(parents=True)
        files.write_json(self.ctx.state / "current_run.json", {"pid": os.getpid(), "run_id": "r", "app": "here", "work": "one"})
        privacy.set_switch(self.ctx, "here", "strict", True)
        self.assertTrue(rules.strict_app(self.ctx, "here"))
        self.assertTrue((run_dir / "stop").is_file())
        w = watch.Watch(started=NOW)
        self.assertEqual(watch.tick(watch.limits(self.ctx.config), w, NOW + 1, user_active=False, paused=False,
                                    stop_reason=(run_dir / "stop").read_text(encoding="utf-8").strip()), "kill")
        self.assertTrue(w.stop.startswith(watch.KILLED))
        ask = privacy.asked(self.ctx, "here", "strict", False)
        with self.assertRaises(privacy.Busy):
            privacy.set_switch(self.ctx, "here", "strict", False, confirmed=True, h=ask.h)
        (self.ctx.state / "current_run.json").unlink()
        privacy.set_switch(self.ctx, "here", "strict", False, confirmed=True, h=ask.h)
        self.assertFalse(rules.strict_app(self.ctx, "here"))

    def test_a_run_on_its_way_is_asked_once_more_and_stops_at_the_file(self):
        """Made private between the first look and the start: the prompt is never given. While it works: the file ends it."""
        script, heard = self.root / "fake_claude.py", self.root / "heard.txt"
        script.write_text("import pathlib, sys, time\n"
                          "text = sys.stdin.read()\n"
                          f"pathlib.Path({str(heard)!r}).write_text(text)\n"
                          "time.sleep(60)\n", encoding="utf-8")
        spec = RunSpec(kind="execute", prompt="do it", cwd=self.root / "ideas", tools=["Read"], model="sonnet", effort="medium",
                       writable=[], wrap_up_writable=[], wrap_up_message="wrap up", meta={"title": "Step 1", "app": "here", "work": "one"})
        asked = []

        def still():
            """By now the page can see the run, so a switch pressed from here on finds it."""
            asked.append(files.read_json(self.ctx.state / "current_run.json", {}).get("app"))
            return "you made its app more private" if len(asked) == 1 else None

        def last_activity():
            if heard.exists() and heard.read_text() and not rules.strict_app(self.ctx, "here"):
                privacy.set_switch(self.ctx, "here", "strict", True)
            return None

        for n, given in enumerate(("", "do it"), 1):
            r = claude.run(self.ctx, spec, self.ctx.config, before=None, exe=[sys.executable, str(script)], poll=0.05,
                           last_activity=last_activity, still=still)
            with self.subTest(n):
                self.assertTrue(r.stop.startswith(watch.KILLED), r.stop)
                self.assertLess(r.ended - r.started, 30)
                self.assertEqual(heard.read_text() if heard.exists() else "", given)
                self.assertFalse((self.ctx.state / "current_run.json").exists())
        self.assertEqual(asked, ["here", "here"])
        self.assertTrue(rules.strict_app(self.ctx, "here"))

    def test_a_switch_that_stops_halfway_leaves_the_app_strict(self):
        """Each write fails once, both ways: from its first step on, the app is strict."""
        real = files.write_bytes
        for on in (True, False):
            done = False
            for stop_at in range(1, 40):
                with support.temp_root() as self.root:
                    self.fill()
                    if not on:
                        privacy.set_switch(self.ctx, "yours", "strict", True)
                    ask = privacy.asked(self.ctx, "yours", "strict", on)
                    count = [0]

                    def failing(path, data, count=count, stop_at=stop_at):
                        if "actions" not in str(path):
                            count[0] += 1
                            if count[0] == stop_at:
                                raise OSError("the disk is full")
                        return real(path, data)

                    with mock.patch.object(files, "write_bytes", failing):
                        try:
                            privacy.set_switch(self.ctx, "yours", "strict", on, confirmed=True, h=ask.h)
                        except OSError:
                            pass
                    done = count[0] < stop_at
                    strict = rules.strict_app(self.ctx, "yours")
                    if done:
                        self.assertIs(strict, on)
                        break
                    if on and stop_at > 1 or not on:
                        self.assertTrue(strict, f"on={on}, stopped at write {stop_at}")
            self.assertTrue(done)

    def test_take_it_back_never_loosens(self):
        """Loosening can be taken back; tightening only through the switch and its question."""
        privacy.set_switch(self.ctx, "here", "strict", True)
        act = journal.actions(self.ctx)[0]
        self.assertFalse(journal.can_take_back(self.ctx, act.id)[0])
        with self.assertRaises(journal.JournalError):
            journal.take_back(self.ctx, act.id)
        self.on("here", "strict", False)
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.assertTrue(rules.strict_app(self.ctx, "here"))

    def test_checks_have_their_own_switch(self):
        """E41: a strict app's plan is checked by Gemini only with it; its building never goes there."""
        privacy.set_switch(self.ctx, "yours", "strict", True)

        def players():
            tasks = [Task("execute", "x", 1, app="yours", work="one", phase=phase, privacy="strict") for phase in ("plan_check", "step")]
            self.ctx.settings = {"players": {"step": "gemini"}}
            queue.assign_players(self.ctx, tasks, self.ctx.config, None, NOW, lambda: None)
            return [t.player for t in tasks]

        self.assertEqual(players(), ["skip", "claude"])
        self.on("yours", "gemini_checks")
        self.assertEqual(players(), ["gemini", "claude"])
        apps.set_project_value(self.ctx, "yours", "gemini_checks", "never")
        self.ctx.projects = apps.read_projects(self.ctx)
        self.assertEqual(players(), ["skip", "claude"])
        with self.assertRaises(ValueError):
            self.on("yours", "gemini_checks")

    def test_no_run_while_the_copy_holds_data(self):
        """The guard holds a strict app's runs while its copy still has files from the looser rules, and no longer."""
        privacy.set_switch(self.ctx, "yours", "strict", True)
        from thinkerer.engine.phases import RunSpec
        files.write_text(self.root / "projects" / "yours" / "rules.json", '{"rules": {"never_read": ["*.csv"]}}')
        old = self.ctx.copies / "yours" / "old.csv"
        files.write_text(old, "1,2")
        spec = RunSpec(kind="execute", prompt="x", cwd=self.ctx.copies / "yours", tools=["Read"], model="opus", effort=None,
                       writable=[], wrap_up_writable=[], wrap_up_message="x", meta={"player": "claude", "app": "yours"},
                       deny=reads.run_deny(self.ctx, "yours", None, commands=False))
        self.assertTrue(reads.guard(self.ctx, spec))
        files.unlink(old)
        self.assertIsNone(reads.guard(self.ctx, spec))


if __name__ == "__main__":
    unittest.main()
