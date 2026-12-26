"""flows\\needs.py (step 31): the one Needs-you list and the flow of the PC's and the app's own problems."""
import support  # noqa: F401

import hashlib
import json
import logging
import unittest

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import status
from thinkerer.flows import needs, registry
from thinkerer.flows.registry import StageKind, Thing
from thinkerer.store import files, runs, state

NOW = support.NOW
STAGES = {"result_waits": StageKind("user", "{title} is ready.", "/app/{app}?tab=conversation#result"),
          "done": StageKind("done")}


def context(root):
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings={}, projects={},
                   clock=support.fixed_clock())


def problems(**kw):
    given = {"ubuntu": lambda c: {"ready": True}, "find_claude": lambda: support.CODE, "heartbeat": lambda c: None}
    return needs.Problems(**{**given, **kw})


class Apps:
    """One thing per (key, stage)."""

    def __init__(self, name, *items):
        self.name, self.items, self.stages = name, dict(items), STAGES

    def things(self, ctx):
        return [Thing(k, k, app=k) for k in self.items]

    def stage(self, ctx, thing):
        return registry.make(self, thing, self.items[thing.key], since=0.0)

    def tasks(self, ctx, cfg, now):
        return []


class Ctx(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        root = support.temp_root()
        self.ctx = context(root.__enter__())
        self.addCleanup(root.__exit__, None, None, None)


class ListTests(Ctx):
    def test_a_finished_app_taken_home_leaves(self):
        """N010, E16: v1's case: taken home is done and gone; one not taken home still waits."""
        got = needs.waiting(self.ctx, [Apps("a", ("w", "done"), ("v", "result_waits"))])
        self.assertEqual([(n.key, n.flow, n.title) for n in got], [("a:v:result_waits", "a", "v")])

    def test_ties_go_by_key(self):
        """E15: the same urgency and time: by key, whatever order the flows come in."""
        got = needs.waiting(self.ctx, [Apps("b", ("y", "result_waits")), Apps("a", ("x", "result_waits"))])
        self.assertEqual([n.key for n in got], ["a:x:result_waits", "b:y:result_waits"])

    def test_the_status_section(self):
        """E14: one section, one line per need, a question with line breaks on one line; a broken flow shows too."""
        class Lines(Apps):
            def stage(self, ctx, thing):
                return registry.make(self, Thing(thing.key, "one\n\n- two", app="d"), "result_waits", since=0.0)

        class Broken(Apps):
            def things(self, ctx):
                raise OSError("no")

        got = needs.status_lines(self.ctx, [Lines("a", ("x", "result_waits")), Broken("b"),
                                            problems(find_claude=lambda: None)])
        self.assertEqual(got, ["## Waiting for you\n\n- The b part of this list couldn't be read.\n"
                               "- one - two is ready."])

    def test_a_flow_that_needs_nothing(self):
        """E14: no needs, no section."""
        self.assertEqual(needs.status_lines(self.ctx, [Apps("a", ("w", "done"))]), [])


class ProblemTests(Ctx):
    def test_the_flow_is_one_the_registry_accepts(self):
        """E14: every stage of the problems has its question and place."""
        self.assertEqual(registry.check([needs.FLOW], ["needs"], {}), [])
        self.assertEqual(needs.FLOW.tasks(self.ctx, self.ctx.config, NOW), [])
        self.assertEqual(list(needs.FLOW.copy_data(self.ctx)), [])

    def test_an_alert(self):
        """N009: the alert as STATUS.md writes it, keyed by its text; the same text twice is one."""
        files.write_json(self.ctx.state / "meta.json", {"alerts": ["x {y}", "x {y}"]})
        (got,) = needs.waiting(self.ctx, [problems()])
        self.assertEqual(got.stage.ask, "**Alert:** x {y}")
        self.assertEqual(got.key, f"needs:alert-{hashlib.sha256(b'x {y}').hexdigest()[:10]}:alert")
        self.assertEqual((got.stage.link, got.stage.since), ("/activity", 0.0))

    def test_the_sentences_of_status(self):
        """N009: v1's sentences for no claude.exe, the hook and a run that failed to start."""
        runs.append(self.ctx, runs.record(id="20270115-080000-execute", kind="execute", title="t", cost_key="step",
                                          lane="main", ok=False, stop="error: boom", started=NOW, ended=NOW))
        got = needs.waiting(self.ctx, [problems(find_claude=lambda: None, heartbeat=lambda c: "Hook.")])
        self.assertEqual(sorted(n.stage.ask for n in got),
                         sorted(["Hook.", status.NO_CLAUDE, "The last run failed to start: error: boom"]))

    def test_times_that_are_no_times(self):
        """N006: a `checked` or `ended` that isn't a good time is 0; a broken runs file says nothing."""
        self.ctx.config["ubuntu"]["build_steps"] = True
        for bad in (True, "1", float("nan"), -5.0, 1e300, None):
            (got,) = needs.waiting(self.ctx, [problems(ubuntu=lambda c, bad=bad: {"ready": False, "checked": bad})])
            self.assertEqual(got.stage.since, 0.0, repr(bad))
        self.ctx.config["ubuntu"]["build_steps"] = False
        files.write_text(runs.runs_path(self.ctx), json.dumps([{"stop": "error: x", "ended": "soon"}]))
        (got,) = needs.waiting(self.ctx, [problems()])
        self.assertEqual(got.stage.since, 0.0)
        files.write_text(runs.runs_path(self.ctx), "{")
        self.assertEqual(needs.waiting(self.ctx, [problems()]), [])

    def test_the_copy_check(self):
        """N008: v1's case: one line per copy that holds data, naming it and the files; none for none."""
        found = [needs.CopyData("srcproj", "copies\\srcproj", ("local_paths.m", "raw_data/r.txt")),
                 needs.CopyData("other", "copies\\other", ("a.mat",))]
        got = needs.waiting(self.ctx, [problems(copy_data=lambda c: found)])
        self.assertEqual(len(got), 2)
        self.assertEqual(got[1].stage.ask,
                         "No run starts on `copies\\srcproj`: it holds files that srcproj's rules mark as data "
                         "(local_paths.m, raw_data/r.txt). Take them out of the project's git history, or out of its "
                         "rules if they aren't data; then the app makes a fresh copy.")
        self.assertEqual(needs.waiting(self.ctx, [problems(copy_data=lambda c: [])]), [])

    def test_guesses_that_failed_are_not_listed(self):
        """E77: an idea whose guesses used up their tries goes on without them, so nothing of it waits for a look."""
        runs.set_tries(self.ctx, "wishes:idea-0123456789", 3)
        self.assertEqual(needs.waiting(self.ctx, [problems()]), [])

    def test_failed_tasks(self):
        """E16: a change that failed twice; a long name is cut at 80 characters."""
        runs.set_tries(self.ctx, "execute:" + "n" * 200, 3)
        state.add_alert(self.ctx, "a", NOW)
        got = needs.waiting(self.ctx, [problems()])
        self.assertIn("The execute task for \u201c" + "n" * 80 + "\u201d failed 3 times", got[1].stage.ask)


if __name__ == "__main__":
    unittest.main()
