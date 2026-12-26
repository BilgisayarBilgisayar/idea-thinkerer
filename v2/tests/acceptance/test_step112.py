"""Acceptance tests of step 112 (G5 brief, recipe 1.4): suggestions.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import json
import unittest

if not (support.CODE / "steps" / "112-report.md").exists():
    raise unittest.SkipTest("step 112 isn't built yet (no v2\\steps\\112-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import lanes, phases, queue  # noqa: E402
from thinkerer.engine.phases import RunResult  # noqa: E402
from thinkerer.flows import learn, registry, shelf, suggestions  # noqa: E402
from thinkerer.store import apps, files, journal, timeline  # noqa: E402

NOW = support.NOW
WEEK = 7 * 86400
CHANGE = "projects/demo/CHANGE.md"
TASK = {"kind": "project_change", "target": "demo"}
REPORT = """# Step 7

## Not tested

none

## Ideas this opened

- Show the week as well (now: about 1%; later: about 2%)
- Print the list: the page has its own print style now (now: about 1%; much dearer later)
  because the layout is fixed in the next group
- A third one
- A fourth one

## Left undone

- not an idea
"""


def found(text, source="use", **more):
    return {"text": text, "source": source, "rests_on": "opened 14 times a week", **more}


class Suggesting(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.now = NOW
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=lambda: self.now)
        self.ctx.config.setdefault("wishes", {})["guesses"] = 0
        (self.root / "ideas" / "proposals").mkdir(parents=True)
        files.write_text(self.root / "ideas" / "inbox.md", "# Inbox\n\n## Your ideas\n\n")
        self.app("demo")

    def app(self, name, privacy="normal"):
        apps.save_app(self.ctx, {"name": name, "title": name.title(), "kind": "built_here"})
        old = files.read_text(self.root / "projects.toml", "") or ""
        files.write_text(self.root / "projects.toml", old + f"[projects.{name}]\nprivacy = \"{privacy}\"\n")
        self.ctx.projects = apps.read_projects(self.ctx)

    def tree(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*")
                if p.is_file() and "/state/" not in p.as_posix()}

    def queued(self):
        self.ctx.config["learn"]["use"] = False
        return [t.kind for t in queue.build(self.ctx, registry.flows(), queue.Options(dry_run=True), cfg=self.ctx.config,
                                            reading=None, now=self.now, gemini_read=lambda: None).tasks if t.kind != "suggest"]

    def open_ids(self):
        return {s.text: s.id for s in suggestions.load(self.ctx, "demo") if s.state == "open"}

    def test_nothing_happens_without_a_yes(self):
        """E84: a new suggestion is a line in the app's list and nothing else; only `yes` is a message with its wish."""
        before, queued = self.tree(), self.queued()
        self.assertEqual(suggestions.add(self.ctx, "demo", [found("Show the week"), found("Print it", "report", dearer=True)]), 2)
        self.assertEqual(self.queued(), queued)
        self.assertEqual({k for k, v in self.tree().items() if before.get(k) != v}, {"projects/demo/suggestions.json"})
        started = []

        def wish(act):
            (self.root / CHANGE).write_text("Show the week", encoding="utf-8")

        kept = (self.root / "projects" / "demo" / "suggestions.json").read_bytes()
        seq = suggestions.yes(self.ctx, "demo", self.open_ids()["Show the week"], wish=wish, paths=[CHANGE], task=TASK,
                              spawn=started.append)
        entry = timeline.read(self.ctx, app="demo")[-1]
        self.assertEqual((entry["who"], entry["kind"], entry["seq"]), ("you", "message", seq))
        self.assertIn("Show the week", entry["text"])
        self.assertEqual((len(started), list(self.open_ids())), (1, ["Print it"]))
        self.assertEqual(lanes.busy(self.ctx, NOW), {"app:demo": "answering"})
        with self.assertRaises(ValueError):
            suggestions.yes(self.ctx, "demo", "s99", spawn=started.append)
        act = journal.action_of(self.ctx, seq, app="demo")
        self.assertEqual(act.task, TASK)
        journal.take_back(self.ctx, act.id)
        self.assertFalse((self.root / CHANGE).exists())
        self.assertEqual((self.root / "projects" / "demo" / "suggestions.json").read_bytes(), kept)

    def test_a_no_is_a_no(self):
        """It isn't offered again, from any source, and `learn` is told why."""
        suggestions.add(self.ctx, "demo", [found("Show the week")])
        suggestions.no(self.ctx, "demo", self.open_ids()["Show the week"], "I only look at today")
        self.assertEqual(suggestions.add(self.ctx, "demo", [found("show the week!", "pretend"), found("Show the WEEK", "report")]), 0)
        self.assertEqual(self.open_ids(), {})
        self.use("demo", "list")
        self.assertIn("I only look at today", self.prompt())

    def test_when_each_is_shown(self):
        """The much dearer ones already when a group ends; all of them when the user tries the app."""
        suggestions.add(self.ctx, "demo", [found("Show the week"), found("Print it", "report", dearer=True)])
        self.assertEqual([s.text for s in suggestions.shown(self.ctx, "demo", "group")], ["Print it"])
        for when in ("try", "report", "about"):
            self.assertEqual(len(suggestions.shown(self.ctx, "demo", when)), 2)
        self.assertEqual(registry.check(registry.flows(), registry.module_names()), [])

    def test_what_a_report_opened(self):
        """RECIPE 20.8: three lines at most, and the ones that get much dearer are marked."""
        got = suggestions.from_report(REPORT)
        self.assertEqual([(g["source"], bool(g.get("dearer"))) for g in got], [("report", False), ("report", True), ("report", False)])
        self.assertTrue(got[1]["text"].startswith("Print the list"))
        self.assertEqual(suggestions.from_report(REPORT.split("## Ideas")[0]), [])
        self.assertEqual(suggestions.from_report("## Ideas this opened\n\nnone\n\n## Left undone\n\n- x\n"), [])
        self.assertEqual(suggestions.add(self.ctx, "demo", got), 3)

    # ---- the weekly run on the use sums (E82)

    def use(self, app, screen):
        files.write_json(self.root / "projects" / app / "use.json", {
            "weeks": {"2027-W02": {"screens": {screen: {"opened": 14, "minutes": 32}}, "controls": {"add": 9}}}, "at": self.now})

    def tasks(self):
        self.ctx.config["learn"]["use"] = True
        return learn.FLOW.tasks(self.ctx, self.ctx.config, self.now)

    def prompt(self):
        task, = self.tasks()
        spec = phases.build_spec(self.ctx, phases.REGISTRY.get("learn"), task, failures=0)
        self.assertEqual((spec.tools, spec.writable, spec.add_dirs), ([], [], []))
        return spec.prompt

    def answered(self, *rows):
        task, = self.tasks()
        text = "```json\n" + json.dumps({"suggestions": [{"app": a, "text": t, "rests_on": "use"} for a, t in rows]}) + "\n```"
        return phases.REGISTRY.get("learn").settle(self.ctx, task, RunResult("r", "finished", self.now, self.now + 9, reply=text))

    def test_the_weekly_run(self):
        """Only when there is something new, once a week; for an app, or for the shelf."""
        self.assertEqual(self.tasks(), [])
        self.use("demo", "loudscreen")
        self.assertIn("loudscreen", self.prompt())
        self.assertTrue(self.answered(("demo", "Open on the list"), (None, "A pocket metronome"), ("nobody", "x")).ok)
        self.assertEqual(list(self.open_ids()), ["Open on the list"])
        self.assertEqual([o.line for o in shelf.offers(self.ctx)], ["A pocket metronome"])
        self.now += WEEK + 60
        self.assertEqual(self.tasks(), [])
        self.use("demo", "otherscreen")
        self.assertEqual(len(self.tasks()), 1)
        self.ctx.config["learn"]["use"] = False
        self.assertEqual(learn.FLOW.tasks(self.ctx, self.ctx.config, self.now), [])

    def test_a_strict_apps_use_reaches_no_other_app(self):
        """Neither its name nor its use is in the prompt, and a suggestion for it is dropped."""
        self.app("hush", "strict")
        self.use("hush", "quietscreen")
        self.assertEqual(self.tasks(), [])
        self.use("demo", "loudscreen")
        prompt = self.prompt()
        for word in ("hush", "Hush", "quietscreen"):
            self.assertNotIn(word, prompt)
        self.answered(("hush", "Open on the list"), ("demo", "Show the week"))
        self.assertEqual((suggestions.load(self.ctx, "hush"), list(self.open_ids())), ([], ["Show the week"]))

    def test_an_answer_it_cannot_read_is_a_failed_try(self):
        self.use("demo", "list")
        task, = self.tasks()
        settle = phases.REGISTRY.get("learn").settle
        for text in ("nothing", "```json\n[]\n```", "```json\n{\"suggestions\": 4}\n```"):
            self.assertFalse(settle(self.ctx, task, RunResult("r", "finished", NOW, NOW + 9, reply=text)).ok)
        self.assertEqual(self.open_ids(), {})


if __name__ == "__main__":
    unittest.main()
