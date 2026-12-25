"""Acceptance tests of step 31 (G4 brief, recipe 1.3): stages and Needs you.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import unittest

if not (support.CODE / "steps" / "31-report.md").exists():
    raise unittest.SkipTest("step 31 isn't built yet (no v2\\steps\\31-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import status, trigger  # noqa: E402
from thinkerer.flows import needs, registry  # noqa: E402
from thinkerer.flows.registry import StageKind, Thing  # noqa: E402
from thinkerer.store import runs, state  # noqa: E402

NOW = support.NOW
ASKS = {
    "blocked": StageKind("user", "{title} is blocked: {question}", "/app/{app}?tab=work"),
    "proposal": StageKind("user", "{title} waits for your decision.", "/idea/{idea}"),
    "result_waits": StageKind("user", "{title} is ready for your folder.", "/app/{app}?tab=conversation#result"),
    "request_failed": StageKind("user", "A request on {title} failed.", "/app/{app}?tab=conversation"),
    "copy_stuck": StageKind("user", "The copy of {title} is stuck.", "/app/{app}?tab=about"),
    "request_asks": StageKind("user", "Claude asks you first about your request on {title}.", "/app/{app}?tab=conversation"),
    "folders_grown": StageKind("user", "{title} has grown folders.", "/app/{app}?tab=about"),
    "building": StageKind("app"),
    "done": StageKind("done"),
}


def context(root):
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings={}, projects={},
                   clock=support.fixed_clock())


class Fake:
    """A flow whose things are given: (key, stage name, since)."""

    def __init__(self, name, items=(), stages=None, broken=False):
        self.name, self.items, self.broken = name, list(items), broken
        self.stages = ASKS if stages is None else stages

    def things(self, ctx):
        if self.broken:
            raise OSError("no")
        return [Thing(key, f"T-{key}", app="demo", idea="idea-1") for key, _, _ in self.items]

    def stage(self, ctx, thing):
        name, since = next((n, s) for k, n, s in self.items if k == thing.key)
        return registry.make(self, thing, name, since=since, question="which one?")

    def tasks(self, ctx, cfg, now):
        return []


def problems(**kw):
    given = {"ubuntu": lambda ctx: {"ready": True}, "find_claude": lambda: support.CODE, "heartbeat": lambda ctx: None}
    return needs.Problems(**{**given, **kw})


class Registry(unittest.TestCase):
    def test_every_flow_is_registered(self):
        """E14: the real flows folder has no module left out and no user-waiting stage without its question and place."""
        self.assertEqual(registry.check(registry.flows(), registry.module_names()), [])
        self.assertIn("needs", [f.name for f in registry.flows()])

    def test_what_is_left_out_is_found(self):
        """E14, PLAN 31: a flow, a question, a place or an order left out is a problem line."""
        good = Fake("a")
        self.assertEqual(registry.check([good], ["a"], {}), [])
        self.assertEqual(registry.check([good], ["a", "helper"], {"helper": "only functions"}), [])
        cases = [([good], ["a", "ghost"], {}, "ghost"), ([good, Fake("b")], ["a"], {}, "b"),
                 ([good, Fake("a")], ["a"], {}, "a"), ([good], ["a"], {"gone": "x"}, "gone"),
                 ([good], ["a"], {"a": "also a flow"}, "a")]
        for stage, name in ((StageKind("user", "", "/apps"), "blocked"), (StageKind("user", "What?", ""), "blocked"),
                            (StageKind("user", "What?", "/app/{app}?tab=requests"), "blocked"),
                            (StageKind("user", "What?", "/apps"), "not_in_the_order"), (StageKind("nobody"), "odd")):
            cases.append(([Fake("a", stages={name: stage})], ["a"], {}, name))
        for flows, modules, not_flows, named in cases:
            found = registry.check(flows, modules, not_flows)
            self.assertEqual(len(found), 1, (named, found))
            self.assertIn(named, found[0])

    def test_links_open_a_page_that_exists(self):
        """E14: a page and tab of SPEC 8, an anchor, and nothing else."""
        for link in ("/", "/ideas", "/idea/idea-0123456789", "/apps", "/app/demo", "/app/demo?tab=work#step-3",
                     "/app/demo#m41", "/settings", "/activity"):
            self.assertIsNone(registry.link_problem(link), link)
        for link in ("", "app/demo", "/app", "/work/demo", "/app/demo?tab=requests", "/ideas?tab=work", "//evil.example/",
                     "http://127.0.0.1/", "/app/a\\b", "/app/demo?x=1", "/app/demo?tab=work&x=1", "/app/demo#a b",
                     "/app/demo\n"):
            self.assertIsNotNone(registry.link_problem(link), repr(link))

    def test_a_stage_is_made_from_its_description(self):
        """E14: the question and the place are filled in; a name in a link is encoded."""
        flow = Fake("a")
        got = registry.make(flow, Thing("k", "My app", app="d\u00e9 mo"), "blocked", since=5.0, question="a or b?")
        self.assertEqual((got.name, got.waits_for, got.ask, got.link, got.urgency, got.since, got.app),
                         ("blocked", "user", "My app is blocked: a or b?", "/app/d%C3%A9%20mo?tab=work", 1, 5.0, "d\u00e9 mo"))
        with self.assertRaises(ValueError):
            registry.make(flow, Thing("k", "x", app="demo"), "blocked", since=0.0)          # no question given
        with self.assertRaises(ValueError):
            registry.make(flow, Thing("k", "x", app="demo"), "unknown", since=0.0)

    def test_a_pass_gets_the_flows(self):
        """The one place that fills the pass's hooks."""
        flow = Fake("a", [("p", "proposal", 1.0), ("r", "result_waits", 2.0)])
        hooks = registry.hooks([flow])
        self.assertIsInstance(hooks, trigger.Hooks)
        self.assertEqual(list(hooks.sources), [flow])
        with support.temp_root() as root:
            ctx = context(root)
            sections = hooks.status_sections(ctx)
            self.assertEqual(len(sections), 1)
            self.assertIn("## Waiting for you", sections[0])
            self.assertIn("T-p waits for your decision.", sections[0])
            self.assertIn("T-r is ready for your folder.", sections[0])
            self.assertEqual(needs.status_lines(ctx, [problems(find_claude=lambda: None)]), [])
            self.assertEqual(needs.status_lines(ctx, [Fake("a")]), [])


class NeedsYou(unittest.TestCase):
    def test_the_most_urgent_first_then_the_oldest(self):
        """E15: by urgency, then oldest first."""
        flows = [Fake("a", [("p", "proposal", 1.0), ("b2", "blocked", 9.0), ("g", "folders_grown", 0.0)]),
                 Fake("b", [("b1", "blocked", 8.0), ("r", "result_waits", 2.0), ("q", "request_asks", 7.0)])]
        with support.temp_root() as root:
            got = needs.waiting(context(root), flows)
        self.assertEqual([n.key for n in got], ["b:b1:blocked", "a:b2:blocked", "b:q:request_asks", "a:p:proposal",
                                                "b:r:result_waits", "a:g:folders_grown"])

    def test_what_v1_missed_is_there_and_what_is_done_is_not(self):
        """E16, N010, N011: finished work waiting, a failed request, a stuck copy, a request that asks; a finished app taken
        home and work in progress are not."""
        wanted = ("result_waits", "request_failed", "copy_stuck", "request_asks", "folders_grown")
        items = [(n, n, 1.0) for n in (*wanted, "building", "done")]
        with support.temp_root() as root:
            got = needs.waiting(context(root), [Fake("a", items)])
        self.assertEqual({n.stage.name for n in got}, set(wanted))
        self.assertTrue(all(n.stage.ask and n.stage.link for n in got))

    def test_a_flow_that_breaks_never_goes_missing_silently(self):
        """E14: the others still show, and a broken or misbehaving flow says so."""
        class BadStage(Fake):
            def stage(self, ctx, thing):
                return registry.Stage("undeclared", "user", None, None, 1, 0.0)

        with support.temp_root() as root:
            ctx = context(root)
            got = needs.waiting(ctx, [Fake("a", broken=True), Fake("b", [("x", "proposal", 1.0)])])
            self.assertEqual([n.key for n in got], ["needs:broken-a:alert", "b:x:proposal"])
            self.assertIn("a", got[0].stage.ask)
            bad = needs.waiting(ctx, [BadStage("c", [("y", "proposal", 1.0)])])
            self.assertEqual([n.key for n in bad], ["needs:broken-c:alert"])


class ProblemStages(unittest.TestCase):
    def names(self, ctx, flow):
        return [n.stage.name for n in needs.waiting(ctx, [flow])]

    def test_ubuntu_only_while_build_steps_are_on(self):
        """N006: why Ubuntu isn't ready, only while build steps are on and it isn't."""
        not_ready = {"ready": False, "why": "Claude Code in Ubuntu isn't logged in", "checked": NOW - 60}
        with support.temp_root() as root:
            ctx = context(root)
            for on, last, shown in ((True, not_ready, True), (False, not_ready, False), (True, {"ready": True}, False)):
                ctx.config["ubuntu"]["build_steps"] = on
                got = needs.waiting(ctx, [problems(ubuntu=lambda c, last=last: last)])
                self.assertEqual([n.stage.name for n in got], ["ubuntu"] if shown else [])
                if shown:
                    self.assertEqual(got[0].stage.ask, status.ubuntu_problem(ctx.config, last))
                    self.assertEqual((got[0].stage.since, got[0].stage.urgency), (NOW - 60, 1))

    def test_the_problems_that_stop_all_runs(self):
        """N009: an alert, a broken activity hook, no claude.exe, a last run that failed to start; none when all is well."""
        with support.temp_root() as root:
            ctx = context(root)
            self.assertEqual(self.names(ctx, problems()), [])
            self.assertEqual(self.names(ctx, problems(find_claude=lambda: None)), ["no_claude"])
            self.assertEqual(self.names(ctx, problems(heartbeat=lambda c: "The hook looks broken.")), ["hook_broken"])
            runs.append(ctx, runs.record(id="20270115-080000-execute", kind="execute", title="t", cost_key="step", lane="main",
                                         ok=False, stop="error: no", started=NOW - 90, ended=NOW - 80))
            got_err = needs.waiting(ctx, [problems()])
            self.assertEqual([(n.stage.name, n.stage.since) for n in got_err], [("start_failed", NOW - 80)])
            state.add_alert(ctx, "something odd", NOW)
            state.add_alert(ctx, "something else", NOW)
            got = needs.waiting(ctx, [problems()])
            self.assertEqual(sorted(n.stage.name for n in got), ["alert", "alert", "start_failed"])
            self.assertEqual(len({n.key for n in got}), 3)
            runs.append(ctx, runs.record(id="20270115-080500-execute", kind="execute", title="t", cost_key="step", lane="main",
                                         ok=True, stop="finished", started=NOW - 20, ended=NOW - 10))
            self.assertEqual(sorted(n.stage.name for n in needs.waiting(ctx, [problems()])), ["alert", "alert"])

    def test_a_strict_copy_with_data_in_it(self):
        """N008: the app, the copy, the first five files and how to fix it."""
        found = needs.CopyData("demo", "copies\\demo", tuple(f"raw/{i}.mat" for i in range(7)))
        with support.temp_root() as root:
            got = needs.waiting(context(root), [problems(copy_data=lambda c: [found])])
        self.assertEqual([(n.stage.name, n.stage.link) for n in got], [("data_in_copy", "/app/demo?tab=about")])
        self.assertTrue(got[0].stage.ask.startswith(
            "No run starts on `copies\\demo`: it holds files that demo's rules mark as data "
            "(raw/0.mat, raw/1.mat, raw/2.mat, raw/3.mat, raw/4.mat and 2 more)."), got[0].stage.ask)

    def test_a_task_that_failed_twice(self):
        """E16: at the limit of tries, not before."""
        with support.temp_root() as root:
            ctx = context(root)
            runs.set_tries(ctx, "change:demo", 1)
            self.assertEqual(self.names(ctx, problems()), [])
            runs.set_tries(ctx, "change:demo", 2)
            got = needs.waiting(ctx, [problems()])
        self.assertEqual([(n.stage.name, n.stage.urgency) for n in got], [("failed_twice", 6)])
        self.assertEqual(got[0].stage.ask, "The change task for \u201cdemo\u201d failed 2 times and is skipped until someone "
                                           "looks at it (logs in `logs\\`).")


if __name__ == "__main__":
    unittest.main()
