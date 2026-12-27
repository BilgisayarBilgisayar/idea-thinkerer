"""flows\\registry.py (step 31): the flows, their stages as data, the links and the hooks of a pass."""
import support  # noqa: F401

import argparse
import unittest
from unittest import mock

from thinkerer import __main__ as cli
from thinkerer.context import Context
from thinkerer.engine import trigger
from thinkerer.flows import needs, registry
from thinkerer.flows.registry import Stage, StageKind, Thing


class Fake:
    def __init__(self, name="a", stages=None):
        self.name = name
        self.stages = {"blocked": StageKind("user", "{title}: {question}", "/app/{app}?tab=work#{anchor}"),
                       "proposal": StageKind("user", "{idea}?", "/idea/{idea}"),
                       "building": StageKind("app")} if stages is None else stages

    def things(self, ctx):
        return []

    def stage(self, ctx, thing):
        raise NotImplementedError

    def tasks(self, ctx, cfg, now):
        return []


class MakeTests(unittest.TestCase):
    def test_values_are_encoded_in_the_link_only(self):
        """E14: braces and slashes in a value are text in the question and percent-encoded in the link."""
        got = registry.make(Fake(), Thing("k", "T {x}", app="a/b?c"), "blocked", since=2.0,
                            question="{app} or <b>?", anchor="s-1")
        self.assertEqual(got.ask, "T {x}: {app} or <b>?")
        self.assertEqual(got.link, "/app/a%2Fb%3Fc?tab=work#s-1")
        self.assertEqual(got.app, "a/b?c")

    def test_a_stage_that_waits_for_the_app(self):
        """E14: no question and no link; no place in the order."""
        got = registry.make(Fake(), Thing("k", "T"), "building", since=1.0)
        self.assertEqual(got, Stage("building", "app", None, None, 0, 1.0, None))

    def test_refusals(self):
        """E14, E15: an unknown name, a missing value, a bad link, a user stage with no place in the order."""
        with self.assertRaises(ValueError):
            registry.make(Fake(), Thing("k", "T"), "proposal", since=0.0)                    # no idea
        with self.assertRaises(ValueError):
            registry.make(Fake(), Thing("k", "T", app=".."), "blocked", since=0.0, question="q", anchor="a")
        with self.assertRaises(ValueError):
            registry.make(Fake(), Thing("k", "T", app="d"), "blocked", since=0.0, question="q", anchor="a b")
        with self.assertRaises(ValueError):
            registry.make(Fake(stages={"odd": StageKind("user", "?", "/apps")}), Thing("k", "T"), "odd", since=0.0)

    def test_a_value_never_stands_in_for_the_things_own(self):
        """E14: the app, the title, the work and the idea are the thing's; a flow that gives one of them is told so, not
        passed over, whether the thing has it or not."""
        flow = Fake(stages={"odd": StageKind("user", "{title} of {app}?", "/ideas"), "runs": StageKind("app")})
        for name in ("app", "title", "work", "idea"):
            for thing in (Thing("k", "t", app="demo", work="w1", idea="i"), Thing("k", "t")):
                for stage in ("odd", "runs"):
                    with self.subTest(name, thing=thing, stage=stage), self.assertRaisesRegex(ValueError, "the thing's own"):
                        registry.make(flow, thing, stage, since=0, **{name: "other"})


class LinkTests(unittest.TestCase):
    def test_bad_links(self):
        """E14: dot segments, empty parts, hosts and characters a page address can't have."""
        for link in ("/app/.", "/app/..", "/app/%2e%2E", "/idea/", "/app/", "/app/demo/x", "/app/demo?tab=",
                     "/app/demo#", "/app/demo#a#b", "/apps?", "/settings/x", "/app/a b", "/app/a\u2028", "/app/a\x7f",
                     "https:/app/a", "/idea/k?tab=work"):
            self.assertIsNotNone(registry.link_problem(link), repr(link))


class FlowsTests(unittest.TestCase):
    def test_the_folder(self):
        """E14: the module names come from the folder; needs is a flow and registry and rules are not."""
        names = registry.module_names()
        self.assertEqual(names, sorted(names))
        self.assertTrue({"needs", "registry", "rules"} <= set(names))
        self.assertNotIn("__init__", names)
        self.assertEqual(sorted(registry.NOT_FLOWS), ["about_me", "acceptance", "approval", "briefs", "checks", "form", "gates", "group_checks", "guide", "guide_asks", "maps", "pictures", "plan",
                                                      "privacy", "putback", "reads", "registry", "report", "rule_card", "rules", "starts", "steps",
                                                      "suggestions", "work_runs"])
        self.assertIn(needs.FLOW, registry.flows())

    def test_an_import_that_fails_is_raised(self):
        """E14: a broken flow module is a bug the tests show."""
        with mock.patch.object(registry, "module_names", return_value=["no_such_flow"]):
            with self.assertRaises(ImportError):
                registry.flows()

    def test_a_stage_gives_one_line(self):
        """E14: a stage with several faults gives its first one only."""
        found = registry.check([Fake(stages={"odd": StageKind("user")})], ["a"], {})
        self.assertEqual(len(found), 1, found)
        self.assertIn("odd", found[0])


class PassTests(unittest.TestCase):
    def test_hooks_take_every_flow(self):
        """E14: with no list given, a pass gets every registered flow."""
        hooks = registry.hooks()
        self.assertEqual(list(hooks.sources), registry.flows())
        self.assertIsNotNone(hooks.status_sections)

    def test_the_command_line_gives_a_pass_the_hooks(self):
        """E14: `pass` runs with the registry's hooks."""
        hooks = trigger.Hooks()
        with support.temp_root() as root:
            ctx = Context.load(str(root), env={}, code=support.CODE)
            args = argparse.Namespace(data=str(root), projects=None)
            with mock.patch.object(Context, "load", return_value=ctx), \
                    mock.patch.object(registry, "hooks", return_value=hooks), \
                    mock.patch.object(trigger, "main", return_value=7) as main:
                self.assertEqual(cli.run_pass(args), 7)
        main.assert_called_once_with(ctx, args, hooks)


if __name__ == "__main__":
    unittest.main()
