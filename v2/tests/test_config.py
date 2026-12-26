"""The config: defaults, the user's file merged over them, one clamp rule per kind (G1 brief, step 01)."""
import support  # noqa: F401

import copy
import tomllib
import unittest

from thinkerer import config

NAN, INF = float("nan"), float("inf")


def write_config(data, text):
    (data / "config.toml").write_text(text, encoding="utf-8")


def default_config():
    return config.load(None, support.CODE)


class LoadTests(unittest.TestCase):
    def test_defaults_alone(self):
        """No user file: the defaults, with no problems and v1's tracked values."""
        cfg = default_config()
        self.assertEqual(cfg.problems, [])
        self.assertEqual(cfg["runs"]["max_active_items"], 2)
        self.assertEqual(cfg["costs"]["brief"], 5)
        self.assertEqual(cfg["costs"]["brief_per_extra_step"], 1.5)
        self.assertEqual(cfg["costs"]["step"], 4)
        self.assertIs(cfg["ubuntu"]["build_steps"], True)
        self.assertEqual(cfg["models"]["check"], "opus")
        self.assertEqual((cfg["models"]["looks"], cfg["effort"]["looks"]), ("opus", "high"))
        self.assertEqual(cfg["gemini_effort"]["check"], "high")
        self.assertEqual((cfg["costs"]["looks"], cfg["costs"]["design"], cfg["costs"]["reply"]), (20, 6, 2))
        self.assertEqual(cfg["replies"], {"per_window": 10, "past_pace": 1.0, "window_per_week_percent": 7.5})
        self.assertEqual((cfg["models"]["reply"], cfg["effort"]["reply"]), ("opus", "medium"))

    def test_a_missing_user_file_gives_the_defaults(self):
        """Z29: with no config.toml in the data folder the defaults hold."""
        with support.temp_root() as data:
            cfg = config.load(data, support.CODE)
            self.assertEqual(cfg, default_config())
            self.assertEqual(cfg.problems, [])

    def test_one_key_changes_only_that_key(self):
        """Z29: config.toml is merged over the defaults key by key; a missing key keeps its default."""
        with support.temp_root() as data:
            write_config(data, "[runs]\nmax_attempts = 3\n")
            cfg = config.load(data, support.CODE)
            expected = copy.deepcopy(dict(default_config()))
            expected["runs"]["max_attempts"] = 3
            self.assertEqual(dict(cfg), expected)
            self.assertEqual(cfg.problems, [])

    def test_a_broken_file_is_one_problem(self):
        """Z29: a file that isn't valid TOML is one problem and the defaults hold."""
        with support.temp_root() as data:
            write_config(data, "[runs\nmax_attempts = \n")
            cfg = config.load(data, support.CODE)
            self.assertEqual(len(cfg.problems), 1)
            self.assertEqual(dict(cfg), dict(default_config()))
            (data / "config.toml").write_bytes(b"\xff\xfe\x00bad")
            self.assertEqual(len(config.load(data, support.CODE).problems), 1)

    def test_a_section_that_is_not_a_table(self):
        """A known section that isn't a table keeps its default section, with a problem line."""
        with support.temp_root() as data:
            write_config(data, "quota = 5\n[runs]\nmax_attempts = 4\n")
            cfg = config.load(data, support.CODE)
            self.assertEqual(cfg["quota"], default_config()["quota"])
            self.assertEqual(cfg["runs"]["max_attempts"], 4)
            self.assertEqual(len(cfg.problems), 1)
            self.assertIn("quota", cfg.problems[0])

    def test_a_bad_value_falls_back_with_a_line(self):
        """A value that fails its rule falls back to the default and says so."""
        with support.temp_root() as data:
            write_config(data, "[runs]\nmax_attempts = 0\n")
            cfg = config.load(data, support.CODE)
            self.assertEqual(cfg["runs"]["max_attempts"], 2)
            self.assertEqual(cfg.problems, ["`[runs] max_attempts = 0` is out of range; using 2"])

    def test_unknown_sections_and_keys_are_kept_and_noted(self):
        """Unknown sections and keys are kept, and each gets a problem line."""
        with support.temp_root() as data:
            write_config(data, "top = 3\n[runs]\nnew_thing = 1\n[mystery]\nx = 2\n")
            cfg = config.load(data, support.CODE)
            self.assertEqual(cfg["runs"]["new_thing"], 1)
            self.assertEqual(cfg["mystery"], {"x": 2})
            self.assertEqual(cfg["top"], 3)
            self.assertEqual(len(cfg.problems), 3)

    def test_the_dropped_cost_keys_are_noted_not_used(self):
        """costs.outline, group and council_revise are noted as no longer used and not kept."""
        with support.temp_root() as data:
            write_config(data, "[costs]\noutline = 8\ngroup = 3\ncouncil_revise = 6\nplan = 9\n")
            cfg = config.load(data, support.CODE)
            for key in ("outline", "group", "council_revise"):
                self.assertNotIn(key, cfg["costs"])
                self.assertTrue(any(key in p and "no longer used (D1, D6)" in p for p in cfg.problems), key)
            self.assertEqual(cfg["costs"]["plan"], 9)
            self.assertEqual(len(cfg.problems), 3)

    def test_hard_stop_below_wrap_up_is_raised(self):
        """hard_stop_at below wrap_up_at becomes wrap_up_at + 3 (at most 99), with a problem line."""
        with support.temp_root() as data:
            write_config(data, "[quota]\nwrap_up_at = 90\nhard_stop_at = 80\n")
            cfg = config.load(data, support.CODE)
            self.assertEqual(cfg["quota"]["hard_stop_at"], 93)
            self.assertEqual(len(cfg.problems), 1)
            write_config(data, "[quota]\nwrap_up_at = 99\nhard_stop_at = 50\n")
            self.assertEqual(config.load(data, support.CODE)["quota"]["hard_stop_at"], 99)

    def test_the_caps_through_load(self):
        """window_cap 100 becomes 97 and a week ceiling of 99 is refused, as clamp says."""
        with support.temp_root() as data:
            write_config(data, '[quota]\nown_window_cap = 100\nweekly_ceiling = 99\n')
            cfg = config.load(data, support.CODE)
            self.assertEqual(cfg["quota"]["own_window_cap"], 97)
            self.assertEqual(cfg["quota"]["weekly_ceiling"], 98)
            self.assertEqual(len(cfg.problems), 1)

    def test_the_default_file_is_valid_toml_and_matches_limits(self):
        """LIMITS and config.default.toml have the same keys; every default passes its own rule."""
        with open(support.CODE / "config.default.toml", "rb") as f:
            defaults = tomllib.load(f)
        keys = {(s, k) for s, table in defaults.items() for k in table}
        self.assertEqual(keys, set(config.LIMITS))
        for (section, key), kind in config.LIMITS.items():
            value = defaults[section][key]
            self.assertIsNotNone(config.clamp(kind, value), f"[{section}] {key}")
        for gone in ("outline", "group", "council_revise"):
            self.assertNotIn(gone, defaults["costs"])


GOOD = [
    ("window_cap", 80, 80), ("window_cap", "80", 80), ("window_cap", "80%", 80), ("window_cap", 80.0, 80),
    ("window_cap", 10, 10), ("window_cap", 100, 97), ("window_cap", 97, 97),
    ("week_ceiling", 98, 98), ("week_ceiling", 10, 10), ("week_ceiling", "90%", 90),
    ("percent", 0, 0), ("percent", 85.5, 85.5), ("percent", 99, 99),
    ("window_percent", 75, 75), ("window_percent", 1000, 1000), ("window_percent", 0, 0),
    ("minutes", 0, 0), ("minutes", 12.5, 12.5), ("hours", 4, 4), ("days", 30, 30),
    ("count", 0, 0), ("count", 5, 5), ("count", 5.0, 5), ("positive_count", 1, 1),
    ("cost", 0, 0), ("cost", 1.5, 1.5),
    ("count_to_9", 0, 0), ("count_to_9", 9, 9), ("count_to_9", 5.0, 5),
    ("period", "day", "day"), ("period", "night", "night"),
    ("model", "opus", "opus"), ("model", "haiku", "haiku"), ("model", "sonnet", "sonnet"),
    ("model", "claude-opus-4-5", "claude-opus-4-5"),
    ("effort", "low", "low"), ("effort", "xhigh", "xhigh"), ("effort", "max", "max"),
    ("player", "claude", "claude"), ("player", "balanced", "balanced"), ("player", "agy_claude_low", "agy_claude_low"),
    ("gemini_model", "gemini-4-neon", "gemini-4-neon"),
    ("switch", True, True), ("switch", False, False),
    ("week_percent", 0, 0), ("week_percent", 1.0, 1.0), ("week_percent", 100, 100),
    ("positive_number", 7.5, 7.5), ("positive_number", 100, 100),
    ("text", "", ""), ("text", "Ubuntu-24.04", "Ubuntu-24.04"),
    ("texts", [], []), ("texts", ["a", ""], ["a", ""]),
]

BAD = [
    ("window_cap", 9), ("window_cap", 101), ("window_cap", 55.5), ("window_cap", True), ("window_cap", NAN),
    ("window_cap", INF), ("window_cap", "x"), ("window_cap", -1), ("window_cap", 0), ("window_cap", None),
    ("week_ceiling", 99), ("week_ceiling", 100), ("week_ceiling", 9), ("week_ceiling", True),
    ("week_ceiling", 55.5), ("week_ceiling", NAN),
    ("percent", -1), ("percent", 100), ("percent", True), ("percent", NAN), ("percent", INF), ("percent", "5"),
    ("window_percent", -1), ("window_percent", 1001), ("window_percent", False), ("window_percent", INF),
    ("minutes", -1), ("minutes", NAN), ("minutes", INF), ("minutes", True), ("minutes", "5"),
    ("hours", -0.5), ("days", -1), ("days", NAN),
    ("count", -1), ("count", 1.5), ("count", True), ("count", NAN), ("count", INF), ("count", "3"),
    ("positive_count", 0), ("positive_count", -1), ("positive_count", True), ("positive_count", 2.5),
    ("cost", -1), ("cost", NAN), ("cost", INF), ("cost", True),
    ("period", "dusk"), ("period", 1), ("model", "gpt"), ("model", ""), ("model", 5), ("model", "Opus"),
    ("effort", "huge"), ("effort", True), ("player", "agy"), ("player", 1),
    ("gemini_model", "claude-opus"), ("gemini_model", 3),
    ("switch", 1), ("switch", "true"), ("switch", None), ("text", 5), ("text", None),
    ("week_percent", -1), ("week_percent", 101), ("week_percent", True), ("week_percent", NAN), ("week_percent", "1"),
    ("positive_number", 0), ("positive_number", -1), ("positive_number", 101), ("positive_number", True),
    ("positive_number", INF),
    ("count_to_9", -1), ("count_to_9", 10), ("count_to_9", True), ("count_to_9", 1.5), ("count_to_9", "3"),
    ("texts", "a"), ("texts", [1]), ("texts", ["a", None]), ("texts", None), ("texts", {}),
    ("nonsense kind", 1),
]


class ClampTests(unittest.TestCase):
    def test_good_values(self):
        """Z29: each kind accepts what the brief says and returns what it becomes."""
        for kind, value, expected in GOOD:
            with self.subTest(kind=kind, value=value):
                got = config.clamp(kind, value)
                self.assertEqual(got, expected)
                self.assertIs(type(got) is bool, type(expected) is bool)

    def test_bad_values(self):
        """Z29: bools, nan, inf, 55.5, out-of-range numbers and wrong types are refused (None)."""
        for kind, value in BAD:
            with self.subTest(kind=kind, value=value):
                self.assertIsNone(config.clamp(kind, value))

    def test_whole_is_v1s_parser(self):
        """whole() takes whole numbers in range in the forms 80, "80", "80%" and 80.0 and nothing else."""
        self.assertEqual([config.whole(v, 10, 100) for v in (80, "80", " 80% ", 80.0, 100, 10)],
                         [80, 80, 80, 80, 100, 10])
        for bad in (9, 101, 55.5, True, "5x", None, NAN, INF, [], "-5"):
            self.assertIsNone(config.whole(bad, 10, 100), repr(bad))

    def test_every_limit_names_a_known_kind(self):
        """Every (section, key) in LIMITS has a kind clamp knows (a bad value of it gives None, not an error)."""
        kinds = {kind for kind in config.LIMITS.values()}
        for kind in kinds:
            self.assertTrue(any(k == kind for k, _, _ in GOOD), kind)
            self.assertTrue(any(k == kind for k, _ in BAD), kind)


if __name__ == "__main__":
    unittest.main()
