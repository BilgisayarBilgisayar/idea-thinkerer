"""Acceptance tests of step 38 (G5 brief, recipe 1.4): rules.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import unittest

if not (support.CODE / "steps" / "38-report.md").exists():
    raise unittest.SkipTest("step 38 isn't built yet (no v2\\steps\\38-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.flows import rules  # noqa: E402
from thinkerer.store import apps, files  # noqa: E402

NOW = support.NOW


class Bed(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        (self.root / "ideas").mkdir()
        apps.save_app(self.ctx, {"name": "here", "title": "Here", "kind": "built_here"})       # no folder, no projects.toml
        self.folder("yours")

    def folder(self, name, **keys):
        folder = self.root / "yours" / name
        folder.mkdir(parents=True)
        apps.save_app(self.ctx, {"name": name, "title": name, "kind": "your_folder", "folder": str(folder)})
        old = files.read_text(self.root / "projects.toml", "# mine\n") or ""
        rows = "".join(f"{k} = {v}\n" for k, v in keys.items())
        files.write_text(self.root / "projects.toml", f"{old}\n[projects.{name}]\npath = '{folder}'  # my folder\n{rows}")
        self.ctx.projects = apps.read_projects(self.ctx)

    def work(self, app, name, **own):
        path = self.root / "projects" / app / "work" / name
        path.mkdir(parents=True)
        files.write_json(path / "item.json", {"id": name, "app": app})
        if own:
            files.write_json(path / "rules.json", {"rules": own, "history": []})
        return path

    def values(self, app, work=None):
        return rules.effective(self.ctx, app, work).values


class Layers(Bed):
    def test_the_defaults(self):
        """E58: the package hosts, not any site; and nothing else is stricter or looser than in v1."""
        self.work("here", "one")
        self.assertEqual(self.values("here", "one"), {
            "commands": True, "internet": "packages", "sites": [], "tools": [], "never_read": [], "privacy": "normal", "words": []})
        got = rules.network(rules.effective(self.ctx, "here", "one"))
        self.assertTrue(got["strictAllowlist"])
        self.assertIn("pypi.org", got["allowedDomains"])
        self.assertNotIn("*", got["allowedDomains"])
        more = rules.network(rules.effective(self.ctx, "here", "one"), ["dl.google.com"])
        self.assertEqual(set(more["allowedDomains"]) - set(got["allowedDomains"]), {"dl.google.com"})

    def test_a_rule_of_the_app_holds_for_its_next_piece_of_work(self):
        """With and without a folder; in projects.toml only that line is new."""
        before = files.read_text(self.root / "projects.toml")
        for app in ("here", "yours"):
            with self.subTest(app):
                self.assertTrue(rules.change(self.ctx, app, "internet", "none"))
                self.assertTrue(rules.change(self.ctx, app, "words", ["Always write the tests with pytest."]))
                self.work(app, "later")
                got = self.values(app, "later")
                self.assertEqual((got["internet"], got["words"]), ("none", ["Always write the tests with pytest."]))
                self.assertEqual(rules.network(rules.effective(self.ctx, app, "later"))["allowedDomains"], [])
                kept = files.read_json(self.root / "projects" / app / "rules.json", {})
                self.assertEqual([h["rule"] for h in kept["history"]], ["internet", "words"])
                self.assertFalse(rules.change(self.ctx, app, "internet", "none"))
        after = files.read_text(self.root / "projects.toml")
        self.assertEqual([x for x in after.splitlines() if x not in before.splitlines()], ['internet = "none"'])
        self.assertTrue(all(x in after for x in before.splitlines()))

    def test_the_work_wins_but_only_adds_to_what_is_never_read_or_said(self):
        rules.change(self.ctx, "here", "never_read", ["*.csv"])
        rules.change(self.ctx, "here", "words", ["One."])
        self.work("here", "one", internet="open", never_read=["notes/"], words=["Two."], sites=["example.org"])
        got = rules.effective(self.ctx, "here", "one")
        self.assertEqual((got.values["internet"], set(got.values["never_read"]), got.values["words"]),
                         ("open", {"*.csv", "notes/"}, ["One.", "Two."]))
        self.assertEqual((got.source["internet"], got.source["commands"]), ("work", "default"))
        self.assertEqual(rules.network(got), {"allowedDomains": ["*"]})

    def test_strict_in_one_place_is_strict_in_all(self):
        """The app's, or one work's: no other work is looser, and an open internet becomes the package hosts."""
        self.work("here", "one", privacy="strict")
        self.work("here", "two", internet="open", privacy="normal")
        two = rules.effective(self.ctx, "here", "two")
        self.assertEqual((two.values["privacy"], two.values["internet"]), ("strict", "packages"))
        self.assertTrue(two.notes)
        for kind, value in (("privacy", "normal"), ("internet", "open")):
            with self.subTest(kind), self.assertRaises(rules.RuleError):
                rules.change(self.ctx, "here", kind, value, work="two")
            with self.subTest(kind, whole=True), self.assertRaises(rules.RuleError):
                rules.change(self.ctx, "here", kind, value)
        self.assertTrue(rules.change(self.ctx, "here", "internet", "none", work="two"))

    def test_a_broken_rules_file_stops_the_runs(self):
        """Read as "no changes", it would drop a strict rule. A value of the wrong shape is ignored, but not a private one."""
        path = self.work("here", "one", sites="a", commands="yes") / "rules.json"
        self.assertEqual((self.values("here", "one")["sites"], self.values("here", "one")["commands"]), ([], True))
        own = self.root / "projects" / "here" / "rules.json"
        for where in (path, own):
            for text in ("{", "[]", '{"rules": {"privacy": 7}}', '{"rules": {"privacy": "strcit"}}', '{"rules": {"never_read": "x"}}'):
                where.write_text(text, encoding="utf-8")
                with self.subTest(text, where=where.parent.name), self.assertRaises(rules.RulesUnreadable):
                    rules.effective(self.ctx, "here", "one")
                with self.subTest(text, where=where.parent.name, strict=True):
                    self.assertTrue(rules.strict_app(self.ctx, "here"))
            where.unlink()
        self.assertFalse(rules.strict_app(self.ctx, "here"))

    def test_a_privacy_word_nobody_knows_is_strict(self):
        """A slip in projects.toml must not make an app less private than the user meant."""
        self.folder("slip", privacy='"strcit"')
        self.assertTrue(rules.strict_app(self.ctx, "slip"))
        self.assertEqual(self.values("slip")["privacy"], "strict")
        self.assertFalse(rules.strict_app(self.ctx, "yours"))

    def test_reset_and_a_refused_change(self):
        self.work("here", "one")
        path = self.root / "projects" / "here" / "work" / "one" / "rules.json"
        with self.assertRaises(rules.RuleError):
            rules.change(self.ctx, "here", "sites", ["*"], work="one")
        self.assertFalse(path.exists())
        rules.change(self.ctx, "here", "commands", "off", work="one")
        self.assertIs(self.values("here", "one")["commands"], False)
        self.assertTrue(rules.reset(self.ctx, "here", "commands", work="one"))
        self.assertFalse(rules.reset(self.ctx, "here", "commands", work="one"))
        self.assertIs(self.values("here", "one")["commands"], True)
        self.assertEqual([h["to"] for h in files.read_json(path, {})["history"]], [False, None])


class Words(Bed):
    def test_what_a_rule_in_words_may_be(self):
        eff = rules.effective(self.ctx, "here")
        self.assertEqual(rules.validate("words", ["Never delete a file.", "Never delete a file."], eff), ["Never delete a file."])
        for bad in (["x" * 301], ["a\nb"], ["## Rules"], ["{{rules}}"], [""], [f"rule {n}" for n in range(31)]):
            with self.subTest(str(bad)[:20]), self.assertRaises(rules.RuleError):
                rules.validate("words", bad, eff)

    def test_the_prompts_say_them_once(self):
        """In a build step's rules and in a request's, with the internet as it is and no placeholder left."""
        rules.change(self.ctx, "here", "words", ["Never delete a file."])
        rules.change(self.ctx, "here", "sites", ["api.example.org"])
        eff = rules.effective(self.ctx, "here")
        commands = rules.commands_rule(self.ctx, eff, "app")
        self.assertIn("api.example.org", commands)
        self.assertIn("app/.venv", commands)
        for name in ("rules_exec.md", "rules_request.md"):
            for given in (commands, None):
                text = rules.exec_rules(self.ctx, eff, given, name)
                self.assertEqual(text.count("Never delete a file."), 1)
                self.assertNotIn("{{", text)
                self.assertEqual("You have no shell" in text, given is None)

    def test_what_a_record_says(self):
        """K003, K021."""
        eff = rules.effective(self.ctx, "here")
        self.assertEqual(rules.summary_text(rules.summary(eff, True)), "commands in Ubuntu; package downloads")
        self.assertEqual(rules.summary_text(rules.summary(eff, False)), "no commands")
        self.assertEqual(rules.summary_text(None), "")


if __name__ == "__main__":
    unittest.main()
