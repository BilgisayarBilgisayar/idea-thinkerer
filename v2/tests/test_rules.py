"""v1's pattern functions, copied into flows\\rules.py in step 03, with v1's own test cases."""
import support  # noqa: F401

import unittest

from thinkerer.flows import rules


class PatternRuleTests(unittest.TestCase):
    def test_patterns_become_read_deny_rules_in_the_runs_folder(self):
        """v1: pattern_rules turns files-never-read patterns into Read deny rules."""
        self.assertEqual(rules.pattern_rules(["*.csv", "data/", "notes\\plan.txt", "./x.txt", "/y", "**/z", " "]),
                         ["Read(**/*.csv)", "Read(data/**)", "Read(notes/plan.txt)", "Read(**/x.txt)",
                          "Read(**/y)", "Read(**/z)"])


class DataPatternTests(unittest.TestCase):
    """A strict project's data rules, for the copy check (v1 test_rules, part 6)."""

    def test_building_accs_kind_of_rules(self):
        """v1: data_patterns and is_data on a project's deny rules."""
        deny = ["Read(**/*.mat)", "Read(//**/*.mat)", "Read(**/*.fig)", "Read(/raw_data/**)", "Read(/outputs/**)",
                "Read(/local_paths.m)", "Read(./notes/)", "Read(*.csv)", "Read(//c/Projects/X/secret/**)",
                "Read(//c/Users/me/elsewhere.txt)", "Read(~/.ssh/**)", "Bash(rm *)", "Edit(/a.m)"]
        pats = rules.data_patterns(deny, "C:\\Projects\\X")
        self.assertEqual(pats, ["**/*.mat", "**/*.fig", "/raw_data/**", "/outputs/**", "/local_paths.m", "/notes/**",
                                "**/notes/**", "*.csv", "/secret/**"])
        yes = ["a.mat", "deep/er/b.MAT", "raw_data/x/y.bin", "outputs/o.png", "local_paths.m", "notes/n.txt",
               "data/c.csv", "secret/k"]
        no = ["a.m", "docs/raw_data.md", "tests/local_paths.m", "matlab.m", "src/outputs.m", "notes.txt"]
        for f in yes:
            self.assertTrue(rules.is_data(f, pats), f)
        for f in no:
            self.assertFalse(rules.is_data(f, pats), f)

    def test_a_folder_rule_without_a_star_covers_its_contents(self):
        """v1: a folder rule covers its contents; no rules, no patterns."""
        self.assertTrue(rules.is_data("raw_data/a/b.txt", rules.data_patterns(["Read(/raw_data)"])))
        self.assertEqual(rules.data_patterns([]), [])

    def test_a_rule_without_a_slash_in_front_holds_at_any_depth(self):
        """E09: `Read(secrets/**)` is a folder of that name anywhere, as in Claude Code; only `/`, `//` and `~/` name one
        place."""
        demo = "C:\\Projects\\demo"
        for rule, found in (("secrets/**", True), ("./secrets/**", True), ("secrets/", True), ("./secrets", True),
                            ("secrets", True), ("secrets/x", True), (".\\secrets\\**", True), ("{a,secrets}/**", True),
                            ("sub/../secrets/**", True), ("/secrets/**", False), ("/./secrets/x", False),
                            ("//c/Projects/demo/secrets/**", False), ("../demo/secrets/**", False)):
            with self.subTest(rule):
                patterns = rules.data_patterns([f"Read({rule})"], demo)
                self.assertTrue(rules.is_data("secrets/x", patterns))
                self.assertEqual(rules.is_data("src/lib/secrets/x", patterns), found)
                self.assertFalse(rules.is_data("src/xsecrets/x", patterns))
        self.assertTrue(rules.is_data("a/~x/k", rules.data_patterns(["Read(~x/**)"], demo)))      # only `~/` is your home
        self.assertTrue(rules.is_data("src/a/b/k", rules.data_patterns(["Read(a/b/**)"], demo)))

    def test_a_never_read_keeps_the_one_file_it_names(self):
        """E09: `notes/plan.txt` is that file, `data/` a folder of that name anywhere, `*.csv` any such file."""
        patterns = rules.data_patterns(rules.pattern_rules(["notes/plan.txt", "a/b/", "data/", "*.csv"]), never_read=True)
        for path in ("notes/plan.txt", "a/b/k", "data/k", "src/data/k", "x.csv", "src/x.csv"):
            self.assertTrue(rules.is_data(path, patterns), path)
        for path in ("src/notes/plan.txt", "src/a/b/k", "notes/plan2.txt"):
            self.assertFalse(rules.is_data(path, patterns), path)

    def test_a_pattern_that_matches_a_folder_covers_what_is_in_it(self):
        """E09: also when it isn't spelled letter by letter."""
        for pattern in ("priv*", "**/priv?te", "/src/*/x", "[p]rivate"):
            path = "src/a/x/deep/k" if pattern.startswith("/") else "src/private/deep/k"
            self.assertTrue(rules.is_data(path, [pattern]), pattern)
        self.assertFalse(rules.is_data("src/a/xy/k", ["/src/*/x"]))


class GlobTests(unittest.TestCase):
    def test_glob_forms(self):
        """_glob: ** crosses folders, * and ? stay in one name, case is ignored."""
        self.assertTrue(rules._glob("**/*.mat").fullmatch("a/b/C.MAT"))
        self.assertTrue(rules._glob("**/*.mat").fullmatch("c.mat"))
        self.assertFalse(rules._glob("*.mat").fullmatch("a/c.mat"))
        self.assertTrue(rules._glob("a?c").fullmatch("abc"))
        self.assertFalse(rules._glob("a?c").fullmatch("a/c"))


if __name__ == "__main__":
    unittest.main()
