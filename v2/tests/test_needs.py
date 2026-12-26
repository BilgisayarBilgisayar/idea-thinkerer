"""flows\\needs.py (step 31): the one Needs-you list and the flow of the PC's and the app's own problems."""
import support  # noqa: F401

import hashlib
import json
import logging
import unittest
from pathlib import Path
from unittest import mock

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

    def test_a_failed_run_of_v2s_own_says_what_failed(self):
        """E16: the runs about no app name no empty task."""
        most = self.ctx.config["runs"]["max_attempts"]
        for key, said in (("taste:", "Learning your taste"), ("learn:", "Looking at how you use your apps"),
                          ("suggest:", "Looking for new ideas for the shelf"),
                          ("suggest:asked", "Getting the ideas you asked for")):
            with self.subTest(key):
                runs.set_tries(self.ctx, key, most)
                got, = needs.waiting(self.ctx, [problems()])
                times = "twice" if most == 2 else f"{most} times"
                self.assertEqual(got.stage.ask, f"{said} failed {times}. It is skipped until someone looks at it "
                                                "(logs in `logs\\`).")
                self.assertEqual(got.title, said)
                runs.set_tries(self.ctx, key, 0)
        runs.set_tries(self.ctx, "taste:", 2)
        with mock.patch.dict(self.ctx.config["runs"], {"max_attempts": 2}):
            got, = needs.waiting(self.ctx, [problems()])
        self.assertTrue(got.stage.ask.startswith("Learning your taste failed twice."), got.stage.ask)

    def test_a_broken_projects_toml_is_shown(self):
        """N009: what is wrong and what waits for it, in STATUS.md too; the notification names no app."""
        (self.ctx.data / "projects.toml").write_text("[projects.quiet-lab]\n[projects.quiet-lab]\n", encoding="utf-8")
        got, = needs.waiting(self.ctx, [problems()])
        self.assertEqual((got.stage.name, got.stage.app, got.stage.waits_for), ("alert", None, "user"))
        self.assertIn("projects.toml has a mistake", got.stage.ask)
        self.assertIn("Until it is fixed, no new app is made and nothing runs on your apps.", got.stage.ask)
        self.assertIn("projects.toml has a mistake", "\n".join(needs.status_lines(self.ctx, [problems()])))
        note, = needs.for_notify(self.ctx, [problems()])
        self.assertEqual((note.title, note.text), ("Idea thinkerer", "Something needs a look."))
        (self.ctx.data / "projects.toml").write_text("[projects.quiet-lab]\n", encoding="utf-8")
        self.assertEqual(needs.waiting(self.ctx, [problems()]), [])

    def broken_rules(self):
        """Four apps whose rules can't be read, each in another place, and one that is fine."""
        root = self.ctx.data
        work = root / "projects" / "quiet-lab" / "work" / "w1"
        work.mkdir(parents=True)
        (work / "rules.json").write_text("{", encoding="utf-8")
        files.write_json(root / "projects" / "quiet-lab" / "rules.json", {"rules": []})     # two faults: one alert
        files.write_json(root / "projects" / "timer" / "rules.json", {"rules": {"privacy": "strcit"}})
        files.write_json(root / "projects" / "fine" / "rules.json", {"rules": {"privacy": "strict", "internet": "non"}})
        files.write_json(root / "projects" / "fine" / "work" / "w1" / "rules.json", {"rules": {}})
        (root / "projects.toml").write_text("[projects]\nflat = 5\n[projects.odd]\nextra_deny = 'x'\n", encoding="utf-8")
        return work / "rules.json"

    def test_a_rules_file_that_cant_be_read_is_shown(self):
        """N009: the app, the file and why, in STATUS.md too; the notification names no app."""
        self.broken_rules()
        got = needs.waiting(self.ctx, [problems()])
        asks = sorted(n.stage.ask for n in got)
        for ask, app, why in zip(asks, ("flat", "odd", "quiet-lab", "timer"),
                                 ("projects.toml: flat isn't a table", "projects.toml: odd's extra_deny isn't a list",
                                  "projects\\quiet-lab\\rules.json: rules isn't a table",
                                  "projects\\timer\\rules.json: privacy isn't normal or strict"), strict=True):
            self.assertTrue(ask.startswith(f"**Alert:** The rules of {app} can't be read: "), ask)
            self.assertIn(why, ask)
            self.assertTrue(ask.endswith(". Nothing runs on it until this is fixed."), ask)
        self.assertEqual({(n.stage.name, n.stage.app, n.stage.waits_for) for n in got}, {("alert", None, "user")})
        page = "\n".join(needs.status_lines(self.ctx, [problems()]))
        self.assertEqual([app for app in ("flat", "odd", "quiet-lab", "timer") if f"rules of {app} " in page],
                         ["flat", "odd", "quiet-lab", "timer"])
        notes = needs.for_notify(self.ctx, [problems()])
        self.assertEqual({(n.title, n.text) for n in notes}, {("Idea thinkerer", "Something needs a look.")})
        self.assertEqual(len(notes), 4)
        self.assertNotIn("quiet", " ".join(n.key + n.title + n.text for n in notes))

    def test_a_works_broken_rules_file_is_named(self):
        """N009: and it goes once the file is mended."""
        path = self.broken_rules()
        files.unlink(self.ctx.data / "projects" / "quiet-lab" / "rules.json")
        files.unlink(self.ctx.data / "projects" / "timer" / "rules.json")
        files.unlink(self.ctx.data / "projects.toml")
        got, = needs.waiting(self.ctx, [problems()])
        self.assertIn("The rules of quiet-lab can't be read: ", got.stage.ask)
        self.assertIn(str(path), got.stage.ask)
        path.write_text("{}", encoding="utf-8")
        self.assertEqual(needs.waiting(self.ctx, [problems()]), [])

    def test_a_broken_projects_toml_is_the_only_alert(self):
        """N009: nothing of any app can be told then, so one alert says it."""
        self.broken_rules()
        (self.ctx.data / "projects.toml").write_text("[projects.flat\n", encoding="utf-8")
        got, = needs.waiting(self.ctx, [problems()])
        self.assertIn("projects.toml has a mistake", got.stage.ask)

    def test_every_fault_of_a_section_is_said(self):
        """N009: whatever in an app's section of projects.toml stops its runs."""
        (self.ctx.data / "projects.toml").write_text(
            "[projects.a]\npath = 5\n[projects.b]\nfolder = true\n[projects.c]\nextra_deny = ['Read(']\n",
            encoding="utf-8")
        asks = sorted(n.stage.ask for n in needs.waiting(self.ctx, [problems()]))
        for ask, why in zip(asks, ("a's path isn't text", "b's folder isn't text",
                                   "a deny rule in c's extra_deny can't be understood"), strict=True):
            self.assertIn(f"projects.toml: {why}. Nothing runs on it", ask)

    def test_an_app_is_one_alert_and_only_a_folder_of_projects_is_looked_in(self):
        """N009: two spellings are one app, under projects.toml's; a name that would leave projects\\ is never followed."""
        files.write_json(self.ctx.data / "projects" / "timer" / "rules.json", {"rules": []})
        files.write_json(self.ctx.data / "rules.json", {"rules": []})
        (self.ctx.data / "projects.toml").write_text("[projects.Timer]\n[projects.'..']\n", encoding="utf-8")
        got, = needs.waiting(self.ctx, [problems()])
        self.assertIn("The rules of Timer can't be read: ", got.stage.ask)

    def test_each_rules_file_is_read_once(self):
        """N009: looking for broken rules reads no file twice."""
        self.broken_rules()
        for path in (self.ctx.data / "projects").rglob("rules.json"):
            files.write_json(path, {"rules": {}})
        real, read = Path.read_bytes, []

        def counted(path):
            if path.name == "rules.json":
                read.append(path)
            return real(path)

        with mock.patch.object(Path, "read_bytes", counted):
            list(problems().things(self.ctx))
        self.assertEqual(sorted(read), sorted((self.ctx.data / "projects").rglob("rules.json")))


if __name__ == "__main__":
    unittest.main()
