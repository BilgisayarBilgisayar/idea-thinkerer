"""Rules per idea (rules.py, SPEC.md section 6): every rule, its layers, and the fixed limits."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import rules  # noqa: E402
from rules import RuleError  # noqa: E402
from sample_tool import setUpModule, tearDownModule  # noqa: E402,F401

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


ANSWER = """### What you changed
- Use MATLAB for the filters.
### Questions for you
None.

### Rule change
- tools: add MATLAB
- `sites`: add Data.Example.org, *.example.net
- never_read: add *.csv, raw data/
Why: the filters are MATLAB code, and the
  license check needs MathWorks.
Risk: commands can reach those sites
"""


class DataPatternTests(unittest.TestCase):
    """Part 6: a strict project's data rules, for the copy check."""

    def test_building_accs_kind_of_rules(self):
        deny = ["Read(**/*.mat)", "Read(//**/*.mat)", "Read(**/*.fig)", "Read(/raw_data/**)", "Read(/outputs/**)",
                "Read(/local_paths.m)", "Read(./notes/)", "Read(*.csv)", "Read(//c/Projects/X/secret/**)",
                "Read(//c/Users/me/elsewhere.txt)", "Read(~/.ssh/**)", "Bash(rm *)", "Edit(/a.m)"]
        pats = rules.data_patterns(deny, "C:\\Projects\\X")
        self.assertEqual(pats, ["**/*.mat", "**/*.fig", "/raw_data/**", "/outputs/**", "/local_paths.m", "/notes/**",
                                "*.csv", "/secret/**"])
        yes = ["a.mat", "deep/er/b.MAT", "raw_data/x/y.bin", "outputs/o.png", "local_paths.m", "notes/n.txt",
               "data/c.csv", "secret/k"]
        no = ["a.m", "docs/raw_data.md", "tests/local_paths.m", "matlab.m", "src/outputs.m", "notes.txt"]
        for f in yes:
            self.assertTrue(rules.is_data(f, pats), f)
        for f in no:
            self.assertFalse(rules.is_data(f, pats), f)

    def test_a_folder_rule_without_a_star_covers_its_contents(self):
        self.assertTrue(rules.is_data("raw_data/a/b.txt", rules.data_patterns(["Read(/raw_data)"])))
        self.assertEqual(rules.data_patterns([]), [])


class SuggestionParseTests(unittest.TestCase):
    """Part 5: the "### Rule change" section at the end of Claude's answer."""

    def test_the_lines_and_claudes_words(self):
        s = rules.parse_suggestion(ANSWER)
        self.assertEqual([(x.kind, x.op, x.items) for x in s.lines],
                         [("tools", "add", ["matlab"]), ("sites", "add", ["Data.Example.org", "*.example.net"]),
                          ("never_read", "add", ["*.csv", "raw data/"])])
        self.assertEqual(s.why, "the filters are MATLAB code, and the license check needs MathWorks.")
        self.assertEqual(s.risk, "commands can reach those sites")
        self.assertEqual(len(s.key), 16)

    def test_no_section_is_no_suggestion(self):
        self.assertIsNone(rules.parse_suggestion("### How I'd do it\n- sites: add a.org\n"))
        self.assertIsNone(rules.parse_suggestion(""))

    def test_the_key_follows_the_section_not_its_spacing(self):
        a = rules.parse_suggestion("### Rule change\n- commands: off\n")
        b = rules.parse_suggestion("### Rule change\n\n-   commands: off\n\n")
        c = rules.parse_suggestion("### Rule change\n- commands: on\n")
        self.assertEqual(a.key, rules.parse_suggestion("### Rule change\n- commands: off").key)
        self.assertEqual(a.key, b.key)        # blank lines and spaces don't change it (Gemini 12-14)
        self.assertNotEqual(a.key, c.key)
        self.assertEqual(b.lines[0].items, [False])

    def test_the_last_section_counts_and_ends_at_the_next_heading(self):
        s = rules.parse_suggestion("### Rule change\n- commands: off\n### Rule change\n- internet: none\n"
                                   "## Round 2: your reply\n- privacy: strict\n")
        self.assertEqual([(x.kind, x.items) for x in s.lines], [("internet", ["none"])])

    def test_set_values_in_several_words(self):
        for text, kind, value in [("commands: off", "commands", False), ("Commands: ON.", "commands", True),
                                  ("internet: package downloads only", "internet", "packages"),
                                  ("internet: open", "internet", "open"), ("internet: none", "internet", "none"),
                                  ("privacy: strict", "privacy", "strict"),
                                  ("Extra sites: remove a.org", "sites", ["a.org"]),
                                  ("files never read: add data/", "never_read", ["data/"])]:
            line = rules.parse_line(text)
            self.assertEqual((line.kind, line.error), (kind, ""), text)
            self.assertEqual(line.items if line.op != "set" else line.items[0], value, text)

    def test_what_isnt_a_rule_says_so(self):
        for text in ("folder: read C:/Users", "windows programs: on", "keys: add GITHUB_TOKEN", "just words"):
            self.assertEqual(rules.parse_line(text).error, rules.NOT_A_RULE, text)
        self.assertIn("on or off", rules.parse_line("commands: sometimes").error)
        self.assertIn("add or remove", rules.parse_line("sites: a.org").error)
        self.assertIn("doesn't say which", rules.parse_line("sites: add").error)

    def test_at_most_ten_lines_are_read(self):
        s = rules.parse_suggestion("### Rule change\n" + "".join(f"- sites: add s{n}.org\n" for n in range(14)))
        self.assertEqual(len(s.lines), 11)
        self.assertIn("first 10", s.lines[-1].error)


class SuggestionCheckTests(unittest.TestCase):
    def checked(self, text, project=None, idea=None, deny=None):
        return rules.check(rules.parse_suggestion("### Rule change\n" + text), rules.effective(project, idea, deny))

    def test_before_after_and_what_it_gives_the_runs(self):
        s = self.checked("- internet: packages\n- sites: add a.org\n- tools: add matlab\n")
        internet, sites, tools = s.lines
        self.assertEqual((internet.before, internet.after, internet.risk), ("open", "packages", ""))  # less access
        self.assertEqual((sites.before, sites.after), ([], ["a.org"]))
        self.assertIn("could reach a.org", sites.risk)
        self.assertIn("MATLAB", tools.risk)
        self.assertIn("mathworks.com", tools.risk)
        self.assertEqual(len(s.ready()), 3)

    def test_sites_while_the_internet_is_open_give_nothing_new(self):
        s = self.checked("- sites: add a.org\n")
        self.assertEqual((s.lines[0].after, s.lines[0].risk), (["a.org"], ""))

    def test_more_access_is_named(self):
        s = self.checked("- internet: open\n- commands: on\n- never_read: remove *.csv\n- privacy: normal\n",
                         idea={"rules": {"internet": "none", "commands": False, "never_read": ["*.csv"],
                                         "privacy": "strict"}})
        self.assertIn("A strict-privacy idea can't have the open internet", s.lines[0].error)
        self.assertIn("run commands", s.lines[1].risk)
        self.assertIn("read *.csv again", s.lines[2].risk)
        self.assertIn("Gemini", s.lines[3].risk)

    def test_order_matters_like_on_the_page(self):
        s = self.checked("- privacy: normal\n- internet: open\n", idea={"rules": {"privacy": "strict"}})
        self.assertEqual([x.ok for x in s.lines], [True, True])
        s = self.checked("- internet: open\n- privacy: strict\n", idea={"rules": {"internet": "none"}})
        self.assertEqual([x.ok for x in s.lines], [True, True])

    def test_a_strict_project_stays_strict(self):
        s = self.checked("- privacy: normal\n- internet: open\n- sites: add mathworks.com\n", project=STRICT)
        self.assertIn("stays strict", s.lines[0].error)
        self.assertIn("open internet", s.lines[1].error)
        self.assertTrue(s.lines[2].ok)
        self.assertIn("could reach mathworks.com", s.lines[2].risk)

    def test_the_projects_deny_rules_cant_be_removed(self):
        s = self.checked("- never_read: remove data/\n", deny=["Read(data/**)"])
        self.assertIn("project's own deny rules can't be removed", s.lines[0].error)

    def test_bad_values_and_what_is_already_so(self):
        s = self.checked("- sites: add not_a site\n- tools: add photoshop\n- commands: on\n"
                         "- sites: remove b.org\n- never_read: add ../up\n")
        self.assertIn("Not a site name", s.lines[0].error)
        self.assertIn("Unknown tool", s.lines[1].error)
        self.assertTrue(s.lines[2].same)
        self.assertTrue(s.lines[3].same)
        self.assertIn("Not a file pattern", s.lines[4].error)
        self.assertEqual(s.ready(), [])


class SuggestionApplyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.toml = self.dir / "projects.toml"
        self.toml.write_bytes(("# Projects\r\n[projects.Building_Acc]\r\npath = 'C:\\Projects\\Building_Acc'\r\n"
                               'privacy = "strict"                 # sensor data must never be read\r\n'
                               "extra_deny = []\r\n\r\n# The piano one.\r\n[projects.piano-practice]\r\n"
                               "path = 'C:\\Projects\\piano-practice'\r\nsites = [\r\n  \"old.org\",\r\n]\r\n"
                               "extra_deny = []\r\n").encode("utf-8"))
        self.item = self.dir / "item"
        self.item.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def project(self, name):
        return rules.read_project(self.toml, name)

    def suggestion(self, text, name=None):
        eff = rules.effective(self.project(name) if name else None, rules.load(self.item), [])
        return rules.check(rules.parse_suggestion("### Rule change\n" + text), eff)

    def test_apply_changes_the_ideas_own_rules_with_history(self):
        s = self.suggestion("- internet: packages\n- sites: add A.org\n- commands: on\n")
        self.assertEqual(rules.apply(self.item, s, None, [], now=7), ["internet", "sites"])
        data = rules.load(self.item)
        self.assertEqual(data["rules"], {"internet": "packages", "sites": ["a.org"]})
        self.assertEqual([(h["rule"], h["by"], h["at"]) for h in data["history"]],
                         [("internet", "conversation", 7), ("sites", "conversation", 7)])

    def test_set_project_value_keeps_the_rest_of_the_file(self):
        rules.set_project_value(self.toml, "Building_Acc", "tools", ["matlab"])
        rules.set_project_value(self.toml, "Building_Acc", "privacy", "strict")
        rules.set_project_value(self.toml, "piano-practice", "sites", ["a.org", "*.b.org"])
        rules.set_project_value(self.toml, "piano-practice", "commands", False)
        raw = self.toml.read_bytes().decode("utf-8")
        self.assertNotIn("\n", raw.replace("\r\n", ""))                        # its line ends are kept
        self.assertIn('privacy = "strict"                 # sensor data must never be read\r\n', raw)
        self.assertIn("# The piano one.", raw)
        self.assertNotIn("old.org", raw)
        self.assertEqual(self.project("Building_Acc")["tools"], ["matlab"])
        self.assertEqual(self.project("piano-practice"),
                         {"path": "C:\\Projects\\piano-practice", "sites": ["a.org", "*.b.org"], "extra_deny": [],
                          "commands": False})

    def test_set_project_value_refuses_an_unknown_project(self):
        before = self.toml.read_bytes()
        with self.assertRaisesRegex(RuleError, "isn't in projects.toml"):
            rules.set_project_value(self.toml, "nope", "commands", False)
        self.assertEqual(self.toml.read_bytes(), before)

    def test_apply_to_project_also_changes_the_ideas_own_value(self):
        rules.change(self.item, "sites", ["mine.org"], rules.effective(self.project("piano-practice")))
        s = self.suggestion("- sites: add new.org\n- internet: packages\n", "piano-practice")
        changed = rules.apply_to_project(self.toml, "piano-practice", s, self.item, [])
        self.assertEqual(changed, ["sites", "internet"])
        self.assertEqual(self.project("piano-practice")["sites"], ["old.org", "new.org"])
        self.assertEqual(self.project("piano-practice")["internet"], "packages")
        self.assertEqual(rules.load(self.item)["rules"]["sites"], ["mine.org", "new.org"])
        self.assertNotIn("internet", rules.load(self.item)["rules"])        # it follows the project there

    def test_apply_to_project_never_lowers_a_projects_privacy(self):
        s = self.suggestion("- tools: add matlab\n", "Building_Acc")
        rules.apply_to_project(self.toml, "Building_Acc", s, self.item, [])
        self.assertEqual(self.project("Building_Acc")["tools"], ["matlab"])
        s.lines.append(rules.Line("privacy: normal", kind="privacy", op="set", items=["normal"]))
        with self.assertRaisesRegex(RuleError, "stays strict"):
            rules.apply_to_project(self.toml, "Building_Acc", s, self.item, [])
        self.assertEqual(self.project("Building_Acc")["privacy"], "strict")

    def test_files_never_read_are_for_this_idea_only(self):
        s = self.suggestion("- never_read: add *.csv\n", "piano-practice")
        with self.assertRaisesRegex(RuleError, "settings.json"):
            rules.apply_to_project(self.toml, "piano-practice", s, self.item, [])


if __name__ == "__main__":
    unittest.main()
