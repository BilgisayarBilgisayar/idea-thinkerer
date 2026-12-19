"""Acceptance tests of step 26 (G3 brief, recipe 1.1): shared starts.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import unittest

if not (support.CODE / "steps" / "26-report.md").exists():
    raise unittest.SkipTest("step 26 isn't built yet (no v2\\steps\\26-report.md)")

from thinkerer.engine import bases  # noqa: E402

NOW = support.NOW
BRIEF = "steps\\01-03-brief.md"


def base(**kw):
    b = {"id": "0123abcd-4567-89ef-0123-456789abcdef", "brief": BRIEF, "model": "sonnet", "effort": "high",
         "created": NOW - 600, "used": NOW - 60, "ubuntu": True, "network": {}, "deny": ["Read(//c/x/**)"]}
    b.update(kw)
    return b


class Usable(unittest.TestCase):
    def test_a_base_serves_its_own_brief_model_and_effort_while_its_cache_lives(self):
        """R044: same brief, model and effort; unused for less than the idle minutes; not older than its brief."""
        self.assertTrue(bases.base_usable(base(), BRIEF, "sonnet", "high", NOW, 55))
        self.assertFalse(bases.base_usable(None, BRIEF, "sonnet", "high", NOW, 55))
        self.assertFalse(bases.base_usable(base(), "steps\\04-06-brief.md", "sonnet", "high", NOW, 55))
        self.assertFalse(bases.base_usable(base(), BRIEF, "opus", "high", NOW, 55))
        self.assertFalse(bases.base_usable(base(), BRIEF, "sonnet", "xhigh", NOW, 55))
        self.assertFalse(bases.base_usable(base(used=NOW - 55 * 60), BRIEF, "sonnet", "high", NOW, 55))
        self.assertTrue(bases.base_usable(base(used=NOW - 55 * 60 + 1), BRIEF, "sonnet", "high", NOW, 55))
        self.assertFalse(bases.base_usable(base(), BRIEF, "sonnet", "high", NOW, 55, brief_changed=NOW - 300))
        self.assertTrue(bases.base_usable(base(), BRIEF, "sonnet", "high", NOW, 55, brief_changed=NOW - 900))

    def test_a_broken_base_is_not_usable(self):
        """Silent question 1: not a dict, no id, or a used time that isn't a finite number."""
        for bad in ("text", [], base(id=None), base(used=float("nan")), base(used="soon"), base(used=True),
                    {k: v for k, v in base().items() if k != "id"}):
            self.assertFalse(bases.base_usable(bad, BRIEF, "sonnet", "high", NOW, 55), bad)

    def test_a_base_is_copied_only_under_its_own_settings(self):
        """R047: the same side, internet and deny rules."""
        b = base()
        self.assertTrue(bases.same_settings(b, True, {}, ["Read(//c/x/**)"]))
        self.assertTrue(bases.same_settings(b, True, None, ["Read(//c/x/**)"]))
        self.assertFalse(bases.same_settings(b, False, {}, ["Read(//c/x/**)"]))
        self.assertFalse(bases.same_settings(b, True, {"allowedDomains": ["*"]}, ["Read(//c/x/**)"]))
        self.assertFalse(bases.same_settings(b, True, {}, []))

    def test_the_ping(self):
        """R048: v1's ping, which reads and writes nothing."""
        self.assertEqual(bases.WARM_PROMPT, "Reply with just the word ok. Don't read or write anything.")


if __name__ == "__main__":
    unittest.main()
