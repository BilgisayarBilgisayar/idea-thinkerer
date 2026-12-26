"""A rule change to press Apply on (G5 brief, step 40): v1's card, and a rule from a message."""
import support  # noqa: F401

import os
import shutil
import subprocess
import unittest
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.flows import rule_card, rules
from thinkerer.store import apps, files, journal, runs, timeline


class Bed(unittest.TestCase):
    """`here` has no folder and no entry in projects.toml; `yours` has both, and a copy. Each has two works."""

    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        (self.root / "ideas").mkdir()
        apps.save_app(self.ctx, {"name": "here", "title": "Here", "kind": "built_here"})
        folder = self.root / "folder"
        folder.mkdir()
        (self.ctx.copies / "yours").mkdir(parents=True)
        apps.save_app(self.ctx, {"name": "yours", "title": "Yours", "kind": "your_folder", "folder": str(folder)})
        files.write_text(self.root / "projects.toml", f"[projects.yours]\npath = '{folder}'\n")
        self.ctx.projects = apps.read_projects(self.ctx)
        for app in ("here", "yours"):
            for work in ("one", "two"):
                made = self.root / "projects" / app / "work" / work
                made.mkdir(parents=True)
                files.write_json(made / "item.json", {"id": work, "app": app})

    def values(self, app, work=None):
        return rules.effective(self.ctx, app, work).values

    def own(self, app, work=None):
        base = self.root / "projects" / app
        path = (base / "work" / work if work else base) / "rules.json"
        return files.read_json(path, {}).get("rules", {})

    def card(self, app, *lines, work=None):
        text = "### Rule change\n" + "".join(f"- {line}\n" for line in lines) + "Outcome: applied\n"
        return rule_card.check(rule_card.parse_suggestion(text), rules.effective(self.ctx, app, work))

    def apply(self, app, *lines, work=None):
        return rule_card.apply(self.ctx, app, self.card(app, *lines, work=work), work=work)

    def replied(self, app, rule, who="claude", kind="reply"):
        entry = {"who": who, "kind": kind, "text": "x"}
        return timeline.append(self.ctx, {**entry, **({"rule": rule} if rule else {})}, app=app)

    def talk(self, app):
        return timeline.read(self.ctx, app=app)


class WhatRunsNow(Bed):
    """E31, E36: a run that is going started with the looser rules, so a stricter one ends it."""

    def going(self, app="here", work="one"):
        folder = self.ctx.state / "run-files" / "r1"
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        runs.write_current(self.ctx, "main", {"pid": os.getpid(), "run_id": "r1", "app": app, "work": work})
        return folder / "stop"

    def test_a_stricter_rule_stops_it_and_a_looser_one_does_not(self):
        tools = mock.patch.dict(rules.TOOLS, {"madeup": {"label": "a made-up tool", "sites": [], "rule": "x"}})
        tools.start()
        self.addCleanup(tools.stop)
        looser = [("internet", "open"), ("sites", ["api.example.org"]), ("tools", ["madeup"]), ("commands", True)]
        stricter = [("internet", "none"), ("sites", []), ("tools", []), ("commands", False)]
        self.assertTrue(rules.change(self.ctx, "here", "commands", False))
        for kind, value in looser:
            stop = self.going()
            self.assertTrue(rules.change(self.ctx, "here", kind, value), kind)
            self.assertFalse(stop.exists(), kind)
        for kind, value in stricter:
            stop = self.going()
            self.assertTrue(rules.change(self.ctx, "here", kind, value), kind)
            self.assertIn("stricter", stop.read_text(encoding="utf-8"), kind)

    def test_files_never_read_and_words(self):
        stop = self.going()
        rules.change(self.ctx, "here", "words", ["Write the tests with pytest."])
        self.assertFalse(stop.exists())
        rules.change(self.ctx, "here", "never_read", ["*.csv"])
        self.assertTrue(stop.exists())
        stop = self.going()
        rules.change(self.ctx, "here", "never_read", [])
        self.assertFalse(stop.exists())

    def test_a_rule_of_one_work_leaves_a_run_on_another(self):
        for going, stopped in (("two", False), ("one", True), ("ONE", True), (None, True)):
            stop = self.going(work=going)
            rules.change(self.ctx, "here", "never_read", ["*.csv"], work="one")
            self.assertEqual(stop.exists(), stopped, going)
            rules.reset(self.ctx, "here", "never_read", work="one")

    def test_an_app_that_keeps_them_in_projects_toml(self):
        stop = self.going(app="yours")
        rules.change(self.ctx, "yours", "commands", False)
        self.assertTrue(stop.exists())

    def test_an_app_whose_folder_is_gone(self):
        """X008: what its files deny isn't known, and a stricter rule is saved and ends the run all the same."""
        (self.root / "folder").rmdir()
        stop = self.going(app="yours")
        self.assertTrue(rules.change(self.ctx, "yours", "internet", "none"))
        self.assertTrue(stop.exists())

    def test_rules_that_cannot_be_read_back_end_it(self):
        stop, real = self.going(), rules._to_change
        with mock.patch.object(rules, "_to_change", side_effect=[real(self.ctx, "here", None), rules.RulesUnreadable("x")]):
            rules.change(self.ctx, "here", "internet", "open")
        self.assertTrue(stop.exists())

    def test_back_to_the_default_counts_too(self):
        rules.change(self.ctx, "here", "internet", "open")
        stop = self.going()
        rules.reset(self.ctx, "here", "internet")
        self.assertTrue(stop.exists())

    def test_a_site_less_while_the_internet_is_open_ends_nothing(self):
        """Group check S3: the sites are not used then; the run could and can reach them all."""
        rules.change(self.ctx, "here", "internet", "open")
        rules.change(self.ctx, "here", "sites", ["api.example.org"])
        stop = self.going()
        self.assertTrue(rules.change(self.ctx, "here", "sites", []))
        self.assertFalse(stop.exists())
        self.assertTrue(rules.takes_away("sites", ["a.org"], []))                  # the internet not known: a stop

    def test_an_open_internet_that_isnt_every_works(self):
        """Fix check NF10: the app's sites count for a work that has an internet of its own, so one less ends its run."""
        rules.change(self.ctx, "here", "internet", "open")
        rules.change(self.ctx, "here", "internet", "packages", work="one")
        rules.change(self.ctx, "here", "sites", ["api.example.org"])
        self.assertEqual(self.values("here", "one")["sites"], ["api.example.org"])
        stop = self.going()
        rules.change(self.ctx, "here", "sites", [])
        self.assertTrue(stop.exists())
        self.apply("here", "sites: add api.example.org")
        stop = self.going()
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.assertTrue(stop.exists())

    def test_strict_for_one_work_ends_the_runs_of_all(self):
        """Group check M8: strict anywhere is strict everywhere."""
        stop = self.going(work="two")
        self.assertTrue(rules.change(self.ctx, "here", "privacy", "strict", work="one"))
        self.assertTrue(stop.exists())

    def test_taking_back_what_forbids_nothing_leaves_the_run(self):
        """Group check S3: rules in words, and a rule that made it stricter; a looser one taken back ends it."""
        for lines, stopped in ((["internet: none"], False), (["never read: add *.csv"], False),
                               (["sites: add a.org"], True), (["internet: none", "sites: add b.org"], True)):
            self.apply("here", *lines)
            stop = self.going()
            journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
            self.assertEqual(stop.exists(), stopped, lines)
        seq = self.replied("here", "Write the tests with pytest.")
        self.assertEqual(rule_card.apply(self.ctx, "here", rule_card.of_reply(self.ctx, "here", seq), work=None), ["words"])
        stop = self.going()
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.assertFalse(stop.exists())
        rules.change(self.ctx, "here", "internet", "open")          # the sites give nothing beside it (fix check NF10)
        for lines, stopped in ((["sites: add c.org"], False), (["internet: none", "sites: add d.org"], False)):
            self.apply("here", *lines)
            stop = self.going()
            journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
            self.assertEqual(stop.exists(), stopped, lines)
        self.assertTrue(rules.change(self.ctx, "here", "internet", "packages"))
        self.apply("here", "internet: open", "sites: add e.org")
        stop = self.going()
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.assertTrue(stop.exists())

    def test_the_card_and_taking_it_back(self):
        """A card's site taken back is a site less; one app's rule leaves a run on another app."""
        stop = self.going()
        self.assertEqual(self.apply("here", "sites: add api.example.org"), ["sites"])
        self.assertFalse(stop.exists())
        (act,) = journal.actions(self.ctx)
        journal.take_back(self.ctx, act.id)
        self.assertTrue(stop.exists())
        stop = self.going(app="yours")
        self.apply("here", "commands: off")
        self.assertFalse(stop.exists())
        stop = self.going()
        self.apply("here", "internet: none")
        self.assertTrue(stop.exists())


class Parsing(unittest.TestCase):
    def test_the_lines_and_claudes_words(self):
        """V001: the last section's bullets, the Why and Risk notes with their wrapped lines, a 16-character key."""
        s = rule_card.parse_suggestion("### Rule change\n- sites: add a.org\nWhy: the check\n  needs it\n"
                                       "Risk: data can go there\n")
        self.assertEqual([(x.kind, x.op, x.items) for x in s.lines], [("sites", "add", ["a.org"])])
        self.assertEqual((s.why, s.risk, len(s.key)), ("the check needs it", "data can go there", 16))

    def test_no_section_and_the_last_one(self):
        """V002, V004: none without a section; only the last counts, and it ends at the next heading."""
        self.assertIsNone(rule_card.parse_suggestion("fine"))
        self.assertIsNone(rule_card.parse_suggestion(""))
        s = rule_card.parse_suggestion("### Rule change\n- commands: off\n\n### Rule change\n- internet: none\n"
                                       "## Next\n- sites: add b.org\n")
        self.assertEqual([x.kind for x in s.lines], ["internet"])

    def test_the_key_follows_the_section_not_its_spacing(self):
        """V003."""
        a = rule_card.parse_suggestion("### Rule change\n- commands: off\nWhy: x\n")
        b = rule_card.parse_suggestion("### Rule change\n\n-  commands:  off\n\nWhy:  x\n")
        c = rule_card.parse_suggestion("### Rule change\n- commands: on\nWhy: x\n")
        self.assertEqual(a.key, b.key)
        self.assertNotEqual(a.key, c.key)

    def test_names_and_wordings(self):
        """V005."""
        for text, kind, items in (("Extra sites: add a.org, b.org", "sites", ["a.org", "b.org"]),
                                  ("files never read: add *.csv, data/", "never_read", ["*.csv", "data/"]),
                                  ("Commands: ON.", "commands", [True]),
                                  ("`Internet`: package downloads only", "internet", ["packages"])):
            line = rule_card.parse_line(text)
            self.assertEqual((line.kind, line.items, line.error), (kind, items, ""), text)

    def test_what_isnt_a_rule_says_so(self):
        """X025: anything else is refused as not a rule; a bad value says what is expected."""
        self.assertEqual(rule_card.parse_line("folders: add C:\\").error, rule_card.NOT_A_RULE)
        self.assertEqual(rule_card.parse_line("use my keys").error, rule_card.NOT_A_RULE)
        for text, word in (("commands: maybe", "on or off"), ("sites: a.org", "add or remove"),
                           ("internet: some", "packages or none"), ("privacy: none", "normal or strict"),
                           ("tools: add", "which")):
            self.assertIn(word, rule_card.parse_line(text).error, text)

    def test_at_most_ten_lines(self):
        """V006."""
        s = rule_card.parse_suggestion("### Rule change\n" + "- commands: off\n" * 14)
        self.assertEqual(len(s.lines), 11)
        self.assertIn("first 10", s.lines[-1].error)


class Checking(Bed):
    def test_before_after_and_what_it_gives(self):
        """X026: before, after, and the program's own words for what more it gives; nothing for less."""
        card = self.card("here", "internet: none", "sites: add a.org", "commands: off")
        self.assertEqual([(x.before, x.after) for x in card.lines][0], ("packages", "none"))
        self.assertEqual(card.lines[0].risk, "")
        self.assertIn("a.org", card.lines[1].risk)
        self.assertEqual(card.lines[2].risk, "")
        self.assertIn("commands", self.card("here", "internet: open").ready()[0].risk.lower())
        self.assertEqual(len(card.ready()), 3)

    def test_sites_while_the_internet_is_open(self):
        """X027: nothing new, so no risk; and in order (X028) the same line after the opening says nothing."""
        card = self.card("here", "internet: open", "sites: add a.org")
        self.assertEqual(card.lines[1].risk, "")
        card = self.card("here", "sites: add a.org", "internet: open")
        self.assertIn("a.org", card.lines[0].risk)

    def test_bad_values_and_already_so(self):
        """X030: a bad value is refused with its reason, a line that changes nothing is marked; neither applies."""
        card = self.card("here", "internet: packages", "sites: add not a site")
        self.assertTrue(card.lines[0].same)
        self.assertIn("Not a site name", card.lines[1].error)
        self.assertEqual(card.ready(), [])

    def test_fixed_limits(self):
        """X029, X006: a strict app stays strict and gets no open internet, in whatever order the lines come."""
        for lines in (("privacy: strict", "internet: open"), ("internet: open", "privacy: strict")):
            card = self.card("here", *lines)
            found = {x.kind: x for x in card.lines}
            self.assertTrue(found["internet"].error, lines)
            self.assertEqual([x.kind for x in card.ready()], ["privacy"], lines)
        self.assertIn("Strict switch", self.card("here", "privacy: strict", "privacy: normal").lines[1].error)
        self.assertTrue(self.card("here", "privacy: normal").lines[0].same)

    def test_never_read_can_only_lose_what_it_has(self):
        """X029: the project's own deny rules can't be removed."""
        card = self.card("here", "never_read: remove *.csv", work="one")
        self.assertIn("own deny", card.lines[0].error)

    def test_files_never_read_for_a_whole_app_with_a_folder(self):
        """X034: shown as an error and left out, the rest applies (X073)."""
        card = self.card("yours", "never_read: add *.csv", "sites: add a.org")
        self.assertTrue(card.lines[0].error)
        self.assertEqual(rule_card.apply(self.ctx, "yours", card, work=None), ["sites"])
        self.assertEqual(apps.settings_of(self.ctx, "yours")["sites"], ["a.org"])
        self.assertEqual(self.values("yours")["never_read"], [])


class FromAMessage(Bed):
    def test_only_a_reply_has_a_rule(self):
        """E31: none without one, none in the user's entry or in another kind."""
        for seq in (self.replied("here", None), self.replied("here", "x", who="you"),
                    self.replied("here", "x", kind="note"), 999):
            self.assertIsNone(rule_card.of_reply(self.ctx, "here", seq), seq)

    def test_words_or_a_rule_of_the_program(self):
        """X031, E31: a line the program knows is that rule; anything else is the user's words; a bad value is an error."""
        card = rule_card.of_reply(self.ctx, "here", self.replied("here", "This app never uses the internet."))
        self.assertEqual([(x.kind, x.risk, x.error) for x in card.lines], [("words", "", "")])
        card = rule_card.of_reply(self.ctx, "here", self.replied("here", "internet: none"))
        self.assertEqual(card.lines[0].kind, "internet")
        card = rule_card.of_reply(self.ctx, "here", self.replied("here", "internet: a bit"))
        self.assertEqual((card.lines[0].kind, bool(card.lines[0].error)), ("internet", True))

    def test_applied_once(self):
        """E31: a second press changes nothing and adds no second entry, in any project spelling."""
        card = rule_card.of_reply(self.ctx, "here", self.replied("here", "Use tabs."))
        self.assertEqual(rule_card.apply(self.ctx, "HERE", card, work=None), ["words"])
        entries, actions = len(self.talk("here")), len(journal.actions(self.ctx))
        self.assertEqual(rule_card.apply(self.ctx, "here", card, work=None), [])
        self.assertEqual((len(self.talk("here")), len(journal.actions(self.ctx))), (entries, actions))
        self.assertIn("Use tabs.", self.talk("here")[-1]["text"])

    def test_the_words_of_a_work_are_added_to_its_own_only(self):
        """X031: a work's rules hold its own words; the app's stay where they are."""
        self.apply("here", "never_read: add a.txt")
        rule_card.apply(self.ctx, "here", rule_card.of_reply(self.ctx, "here", self.replied("here", "Use tabs.")),
                        work="one")
        rule_card.apply(self.ctx, "here", self.card("here", "never_read: add b.txt", work="one"), work="one")
        self.assertEqual(self.own("here", "one"), {"words": ["Use tabs."], "never_read": ["b.txt"]})
        self.assertEqual(self.values("here", "one")["never_read"], ["a.txt", "b.txt"])

    def test_a_work_cannot_take_away_an_apps_pattern(self):
        """X029: refused at the press, and nothing is written."""
        self.apply("here", "never_read: add a.txt")
        card = self.card("here", "sites: add a.org", "never_read: remove a.txt", work="one")
        before = len(self.talk("here"))
        with self.assertRaises(rules.RuleError):
            rule_card.apply(self.ctx, "here", card, work="one")
        self.assertEqual((self.own("here", "one"), len(self.talk("here"))), ({}, before))


class Applying(Bed):
    def test_a_line_that_no_longer_fits_writes_nothing(self):
        """X031: the rules changed meanwhile: RuleError before the first write."""
        card = self.card("here", "sites: add a.org", "internet: open")
        rules.change(self.ctx, "here", "sites", [f"s{n}.org" for n in range(30)])
        with self.assertRaises(rules.RuleError):
            rule_card.apply(self.ctx, "here", card, work=None)
        self.assertEqual((self.values("here")["internet"], len(self.talk("here"))), ("packages", 0))

    def test_the_whole_app_and_the_works_own_values(self):
        """X032, X073: the app's setting changes, and a work with its own value changes the same way."""
        rules.change(self.ctx, "yours", "sites", ["mine.org"], work="one")
        self.apply("yours", "sites: add a.org")
        self.assertEqual(apps.settings_of(self.ctx, "yours")["sites"], ["a.org"])
        self.assertEqual(self.own("yours", "one")["sites"], ["mine.org", "a.org"])
        self.assertEqual(self.own("yours", "two"), {})
        self.assertEqual(self.values("yours", "two")["sites"], ["a.org"])

    def test_a_work_with_a_stricter_value_keeps_it_unless_the_card_named_the_risk(self):
        """X026: nothing gives a work more than the card said it would."""
        rules.change(self.ctx, "here", "internet", "open")
        rules.change(self.ctx, "here", "internet", "none", work="one")
        rules.change(self.ctx, "here", "internet", "open", work="two")
        self.apply("here", "internet: packages")          # a tightening for the app: no risk shown
        self.assertEqual((self.own("here", "one")["internet"], self.own("here", "two")["internet"]),
                         ("none", "packages"))
        rules.change(self.ctx, "here", "internet", "none")
        self.apply("here", "internet: packages")          # the card says commands could download
        self.assertEqual(self.own("here", "one")["internet"], "packages")

    def test_a_line_the_app_has_already_still_reaches_a_work(self):
        """X032: the card was checked for a work; the app has the value, the other work's own is put right."""
        rules.change(self.ctx, "here", "commands", True, work="two")
        rules.change(self.ctx, "here", "commands", False)
        card = self.card("here", "commands: off", work="two")
        self.assertEqual(rule_card.apply(self.ctx, "here", card, work=None), ["commands"])
        self.assertFalse(self.own("here", "two")["commands"])

    def test_strict_from_a_card(self):
        """X029, E36: privacy first, as the switch does it; the other lines go where the button says; one action that
        can't be taken back from there."""
        apps.set_project_value(self.ctx, "yours", "allow_gemini", True)
        got = self.apply("yours", "commands: off", "privacy: strict", work="one")
        self.assertEqual(got, ["privacy", "commands"])
        self.assertTrue(rules.strict_app(self.ctx, "yours"))
        self.assertIs(apps.settings_of(self.ctx, "yours")["allow_gemini"], False)
        self.assertEqual(self.own("yours", "one"), {"commands": False})
        self.assertNotIn("commands", apps.settings_of(self.ctx, "yours"))
        (act,) = journal.actions(self.ctx)
        self.assertTrue(act.loosens_back)

    def test_a_strict_line_finishes_a_switch_that_stopped_halfway(self):
        """Group check M7: "it is already so" isn't all of it while the switch left something undone."""
        real = files.write_bytes

        def write(path, data):
            if path.name == "rules.json":
                raise OSError("full")
            return real(path, data)

        with mock.patch.object(files, "write_bytes", write), self.assertRaises(OSError):
            self.apply("yours", "privacy: strict")
        self.assertEqual(self.apply("yours", "privacy: strict"), ["privacy"])
        self.assertEqual(self.talk("yours")[-1]["text"], "Made a rule: privacy: strict")          # fix check NF8
        self.assertIn("privacy: strict", journal.actions(self.ctx)[0].label)
        self.assertEqual(self.apply("yours", "privacy: strict"), [])
        self.apply("yours", "privacy: strict", "commands: off")
        self.assertEqual(self.talk("yours")[-1]["text"], "Made a rule: commands: off")            # strict it was, and done

    def test_only_privacy_makes_an_action_one_way(self):
        """E31: another tightening can be taken back at once."""
        self.apply("here", "internet: none")
        (act,) = journal.actions(self.ctx)
        self.assertFalse(act.loosens_back)
        journal.take_back(self.ctx, act.id)
        self.assertEqual(self.values("here")["internet"], "packages")

    def test_a_card_that_was_never_checked_writes_nothing(self):
        """X029: the press checks the lines itself, before the first write."""
        card = rule_card.parse_suggestion("### Rule change\n- privacy: strict\n- internet: open\n")
        with self.assertRaises(rules.RuleError):
            rule_card.apply(self.ctx, "here", card, work=None)
        self.assertFalse(rules.strict_app(self.ctx, "here"))
        self.assertEqual((journal.actions(self.ctx), self.talk("here")), ([], []))

    def test_the_risk_beside_a_strict_line(self):
        """X027: a strict app has no open internet, so a site beside the line is something more."""
        rules.change(self.ctx, "here", "internet", "open")
        card = self.card("here", "sites: add a.org", "privacy: strict")
        self.assertIn("a.org", card.lines[0].risk)

    def test_a_linked_work_is_left(self):
        """E36: nothing is written through a link."""
        outside = self.root / "elsewhere"
        outside.mkdir()
        files.write_json(outside / "rules.json", {"rules": {"sites": ["b.org"]}, "history": []})
        link = self.root / "projects" / "here" / "work" / "far"
        if os.name != "nt" or subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)],
                                             capture_output=True).returncode:
            self.skipTest("no junctions here")
        self.assertEqual(self.apply("here", "sites: add a.org"), ["sites"])
        self.assertEqual(files.read_json(outside / "rules.json", {})["rules"], {"sites": ["b.org"]})

    def test_nothing_to_apply(self):
        """X030: no action, no entry."""
        self.assertEqual(self.apply("here", "internet: packages"), [])
        self.assertEqual((journal.actions(self.ctx), self.talk("here")), ([], []))

    def test_a_write_that_fails_leaves_the_tightening_first(self):
        """X029: the privacy line is written before any line that gives more."""
        card = self.card("here", "sites: add a.org", "privacy: strict")
        with mock.patch.object(rules, "change", side_effect=OSError("full")), self.assertRaises(OSError):
            rule_card.apply(self.ctx, "here", card, work=None)
        self.assertTrue(rules.strict_app(self.ctx, "here"))


if __name__ == "__main__":
    unittest.main()
