"""Rules per idea (rules.py, SANDBOX-PLAN.md part 3): every rule, its layers, and the fixed limits."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import rules  # noqa: E402
from rules import RuleError  # noqa: E402

STRICT = {"path": "C:/p", "privacy": "strict"}


class LayerTests(unittest.TestCase):
    def test_the_defaults(self):
        eff = rules.effective(None)
        self.assertEqual(eff.values, {"commands": True, "internet": "open", "sites": [], "tools": [],
                                      "never_read": [], "privacy": "normal"})
        self.assertEqual(set(eff.source.values()), {"default"})
        self.assertEqual((eff.notes, rules.network(eff)), ([], {"allowedDomains": ["*"]}))
        self.assertEqual(rules.deny_rules(eff), [])

    def test_a_strict_project_gets_package_downloads(self):
        """The second internet rule (2026-12-09): strict-privacy projects get package downloads only."""
        eff = rules.effective(STRICT)
        self.assertEqual((eff.values["privacy"], eff.values["internet"]), ("strict", "packages"))
        self.assertEqual((eff.source["privacy"], eff.source["internet"]), ("project", "privacy"))
        self.assertEqual(eff.notes, [])                       # nobody asked for open: nothing to explain
        self.assertEqual(rules.network(eff), {"allowedDomains": sorted(rules.PACKAGE_HOSTS), "strictAllowlist": True})

    def test_the_project_layer_reads_only_valid_keys(self):
        p = {"path": "x", "commands": False, "internet": "none", "sites": ["Data.Example.org", "not a site"],
             "tools": ["matlab", "photoshop"], "privacy": "loose", "extra_deny": ["Read(x)"]}
        self.assertEqual(rules.project_layer(p), {"commands": False, "internet": "none",
                                                  "sites": ["data.example.org"], "tools": ["matlab", "photoshop"]})
        eff = rules.effective(p)
        self.assertEqual(eff.values["tools"], ["matlab"])     # unknown tools are dropped
        self.assertEqual(eff.values["privacy"], "normal")
        self.assertEqual(rules.network(eff)["allowedDomains"], sorted(["data.example.org", "mathworks.com",
                                                                       "*.mathworks.com"]))

    def test_the_idea_wins_over_the_project(self):
        p = {"path": "x", "internet": "none", "sites": ["a.org"]}
        eff = rules.effective(p, {"rules": {"internet": "packages", "sites": ["b.org"]},
                                  "history": [{"at": 5, "rule": "sites"}]})
        self.assertEqual((eff.values["internet"], eff.values["sites"]), ("packages", ["b.org"]))
        self.assertEqual((eff.source["internet"], eff.source["sites"], eff.changed), ("idea", "idea", {"sites": 5}))

    def test_a_hand_edited_rules_file_cant_break_anything(self):
        eff = rules.effective(STRICT, {"rules": {"internet": "everything", "commands": "yes", "sites": ["*"],
                                                 "tools": "matlab", "privacy": "public"}})
        self.assertEqual(eff.values["internet"], "packages")
        self.assertEqual((eff.values["commands"], eff.values["sites"], eff.values["tools"]), (True, [], []))
        self.assertEqual(eff.values["privacy"], "strict")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / rules.RULES_FILE).write_text("[1, 2]", encoding="utf-8")
            self.assertEqual(rules.load(Path(tmp)), {})
            (Path(tmp) / rules.RULES_FILE).write_text("{not json", encoding="utf-8")
            self.assertEqual(rules.load(Path(tmp)), {})
        self.assertEqual(rules.load(None), {})


class FixedLimitTests(unittest.TestCase):
    def test_an_idea_is_never_less_private_than_its_project(self):
        eff = rules.effective(STRICT, {"rules": {"privacy": "normal", "internet": "open"}})
        self.assertEqual((eff.values["privacy"], eff.values["internet"]), ("strict", "packages"))
        self.assertEqual(len(eff.notes), 2)
        with self.assertRaises(RuleError):
            rules.validate("privacy", "normal", eff)

    def test_strict_privacy_means_no_open_internet(self):
        eff = rules.effective({"path": "x", "privacy": "strict", "internet": "open"})
        self.assertEqual(eff.values["internet"], "packages")
        self.assertIn("no open internet", eff.notes[0])
        with self.assertRaises(RuleError):
            rules.validate("internet", "open", eff)
        self.assertEqual(rules.validate("internet", "none", eff), "none")
        own = rules.effective(None, {"rules": {"privacy": "strict"}})        # strict by the idea's own choice
        self.assertEqual(own.values["internet"], "packages")
        with self.assertRaises(RuleError):
            rules.validate("internet", "open", own)

    def test_the_projects_deny_rules_cant_be_removed(self):
        eff = rules.effective({"path": "x"}, {"rules": {"never_read": []}}, project_deny=["Read(**/*.mat)"])
        self.assertEqual(rules.deny_rules(eff), ["Read(**/*.mat)"])
        eff = rules.effective({"path": "x"}, {"rules": {"never_read": ["*.csv"]}}, project_deny=["Read(**/*.mat)"])
        self.assertEqual(rules.deny_rules(eff), ["Read(**/*.mat)", "Read(**/*.csv)"])

    def test_a_run_with_commands_cant_publish(self):
        eff = rules.effective(None)
        self.assertEqual(rules.deny_rules(eff, commands=True), rules.PUBLISH_DENY)
        self.assertIn("Bash(git push *)", rules.PUBLISH_DENY)
        self.assertIn("Bash(npm publish *)", rules.PUBLISH_DENY)
        self.assertEqual(rules.deny_rules(eff, commands=False), [])

    def test_the_fixed_limits_are_listed(self):
        text = " ".join(rules.FIXED)
        for words in ("own folder", "Windows programs", "runner's files", "publish", "less private"):
            self.assertIn(words, text)


class ValidateTests(unittest.TestCase):
    eff = rules.effective(None)

    def test_commands(self):
        self.assertIs(rules.validate("commands", "on", self.eff), True)
        self.assertIs(rules.validate("commands", "off", self.eff), False)
        with self.assertRaises(RuleError):
            rules.validate("commands", "maybe", self.eff)

    def test_internet(self):
        for v in rules.INTERNET:
            self.assertEqual(rules.validate("internet", v, self.eff), v)
        with self.assertRaises(RuleError):
            rules.validate("internet", "some", self.eff)

    def test_sites(self):
        self.assertEqual(rules.validate("sites", "PyPI.org\n*.mathworks.com, data.gov.uk pypi.org", self.eff),
                         ["pypi.org", "*.mathworks.com", "data.gov.uk"])
        self.assertEqual(rules.validate("sites", "", self.eff), [])
        for bad in ("*", "http://x.org", "x.org/path", "localhost", "x..org", "*.*.org", "a.org:443", "1.2.3.4"):
            with self.assertRaises(RuleError, msg=bad):
                rules.validate("sites", bad, self.eff)
        with self.assertRaises(RuleError):
            rules.validate("sites", " ".join(f"s{n}.org" for n in range(rules.MAX_SITES + 1)), self.eff)

    def test_tools(self):
        self.assertEqual(rules.validate("tools", ["matlab", "matlab"], self.eff), ["matlab"])
        self.assertEqual(rules.validate("tools", [], self.eff), [])
        with self.assertRaises(RuleError):
            rules.validate("tools", ["excel"], self.eff)

    def test_files_never_read(self):
        self.assertEqual(rules.validate("never_read", "*.csv\r\n data/ \n\nnotes\\plan.txt", self.eff),
                         ["*.csv", "data/", "notes\\plan.txt"])
        for bad in ("../outside", "~/.ssh", "//c/Users", "a;rm -rf", "x" * 201):
            with self.assertRaises(RuleError, msg=bad):
                rules.validate("never_read", bad, self.eff)
        with self.assertRaises(RuleError):
            rules.validate("never_read", "\n".join(f"f{n}" for n in range(rules.MAX_PATTERNS + 1)), self.eff)

    def test_privacy_and_unknown_rules(self):
        self.assertEqual(rules.validate("privacy", "strict", self.eff), "strict")
        with self.assertRaises(RuleError):
            rules.validate("privacy", "secret", self.eff)
        with self.assertRaises(RuleError):
            rules.validate("color", "blue", self.eff)

    def test_patterns_become_read_deny_rules_in_the_runs_folder(self):
        self.assertEqual(rules.pattern_rules(["*.csv", "data/", "notes\\plan.txt", "./x.txt", "/y", "**/z", " "]),
                         ["Read(**/*.csv)", "Read(data/**)", "Read(notes/plan.txt)", "Read(**/x.txt)",
                          "Read(**/y)", "Read(**/z)"])


class NetworkTests(unittest.TestCase):
    def test_each_internet_choice(self):
        def net(**own):
            return rules.network(rules.effective(None, {"rules": own}))
        self.assertEqual(net(internet="open", sites=["a.org"]), {"allowedDomains": ["*"]})
        self.assertEqual(net(internet="packages", sites=["a.org"]),
                         {"allowedDomains": sorted(rules.PACKAGE_HOSTS + ["a.org"]), "strictAllowlist": True})
        self.assertEqual(net(internet="none"), {"allowedDomains": [], "strictAllowlist": True})
        self.assertEqual(net(internet="none", tools=["matlab"]),
                         {"allowedDomains": ["*.mathworks.com", "mathworks.com"], "strictAllowlist": True})


class ChangeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def eff(self, project=None):
        return rules.effective(project, rules.load(self.dir))

    def test_a_change_is_saved_with_its_history(self):
        self.assertTrue(rules.change(self.dir, "internet", "packages", self.eff(), now=100))
        self.assertFalse(rules.change(self.dir, "internet", "packages", self.eff(), now=101))   # the same
        self.assertTrue(rules.change(self.dir, "sites", "a.org", self.eff(), now=102))
        data = json.loads((self.dir / rules.RULES_FILE).read_text(encoding="utf-8"))
        self.assertEqual(data["rules"], {"internet": "packages", "sites": ["a.org"]})
        self.assertEqual(data["history"], [
            {"at": 100, "rule": "internet", "from": "open", "to": "packages", "by": "page"},
            {"at": 102, "rule": "sites", "from": [], "to": ["a.org"], "by": "page"}])
        eff = self.eff()
        self.assertEqual((eff.source["internet"], eff.changed["sites"]), ("idea", 102))

    def test_setting_what_the_project_already_says_is_still_kept_as_the_ideas_own(self):
        p = {"path": "x", "internet": "none"}
        self.assertTrue(rules.change(self.dir, "internet", "none", self.eff(p)))
        self.assertEqual(self.eff(p).source["internet"], "idea")
        self.assertFalse(rules.change(self.dir, "internet", "none", self.eff(p)))

    def test_a_refused_change_saves_nothing(self):
        with self.assertRaises(RuleError):
            rules.change(self.dir, "internet", "open", self.eff(STRICT))
        self.assertFalse((self.dir / rules.RULES_FILE).exists())

    def test_reset_goes_back_to_the_project_or_the_default(self):
        p = {"path": "x", "internet": "none"}
        rules.change(self.dir, "internet", "packages", self.eff(p))
        self.assertFalse(rules.reset(self.dir, "sites"))                   # never changed
        self.assertTrue(rules.reset(self.dir, "internet", now=7))
        self.assertEqual((self.eff(p).values["internet"], self.eff(p).source["internet"]), ("none", "project"))
        self.assertEqual(self.eff().values["internet"], "open")
        self.assertEqual(rules.load(self.dir)["history"][-1], {"at": 7, "rule": "internet", "from": "packages",
                                                               "to": None, "by": "page"})

    def test_making_an_idea_strict_takes_its_open_internet_away(self):
        rules.change(self.dir, "internet", "open", self.eff())
        rules.change(self.dir, "privacy", "strict", self.eff())
        self.assertEqual(rules.load(self.dir)["rules"], {"internet": "packages", "privacy": "strict"})
        self.assertTrue(self.eff().strict)

    def test_the_history_is_kept_short(self):
        for n in range(rules.MAX_HISTORY + 5):
            rules.change(self.dir, "commands", "off" if n % 2 == 0 else "on", self.eff())
        self.assertEqual(len(rules.load(self.dir)["history"]), rules.MAX_HISTORY)


class WordsTests(unittest.TestCase):
    def test_each_rule_reads_in_plain_words(self):
        eff = rules.effective({"path": "x", "privacy": "strict", "sites": ["a.org"], "tools": ["matlab"]},
                              {"rules": {"never_read": ["*.csv"]}}, project_deny=["Read(x)"])
        words = {k: rules.describe(k, eff) for k in rules.KINDS}
        self.assertIn("inside Ubuntu", words["commands"])
        self.assertIn("Package downloads", words["internet"])
        self.assertEqual(words["sites"], "a.org")
        self.assertIn("MATLAB", words["tools"])
        self.assertEqual(words["never_read"], "*.csv and the project's own 1 deny rule")
        self.assertIn("Strict", words["privacy"])
        self.assertIn("Not needed", rules.describe("sites", rules.effective(None)))

    def test_what_a_run_record_keeps(self):
        eff = rules.effective(None, {"rules": {"internet": "packages", "sites": ["a.org"], "tools": ["matlab"]}})
        s = rules.summary(eff, commands=True)
        self.assertEqual(s, {"commands": True, "internet": "packages", "sites": ["a.org"], "tools": ["matlab"],
                             "privacy": "normal", "deny_rules": len(rules.PUBLISH_DENY)})
        self.assertEqual(rules.summary_text(s), "commands in Ubuntu; package downloads + 1 site; MATLAB")
        off = rules.summary(rules.effective(STRICT), commands=False)
        self.assertEqual((off["internet"], off["tools"]), ("none", []))
        self.assertEqual(rules.summary_text(off), "no commands; strict privacy")
        self.assertEqual(rules.summary_text(None), "")


if __name__ == "__main__":
    unittest.main()
