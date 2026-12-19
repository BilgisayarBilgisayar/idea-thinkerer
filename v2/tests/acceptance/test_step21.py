"""Acceptance tests of step 21 (G3 brief, recipe 1.1): the queue and its players.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import json
import unittest

if not (support.CODE / "steps" / "21-report.md").exists():
    raise unittest.SkipTest("step 21 isn't built yet (no v2\\steps\\21-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import queue  # noqa: E402
from thinkerer.engine.decide import Task  # noqa: E402
from thinkerer.engine.usage import Reading, Window  # noqa: E402
from thinkerer.store import work as work_store  # noqa: E402

NOW = support.NOW


def cfg():
    return config.load(None, support.CODE)


def context(root, settings=None):
    return Context(data=root, code=support.CODE, config=cfg(), settings=settings or {}, projects={})


def t(title, band, kind="propose", **kw):
    return Task(kind, title, 5.0, band=band, **kw)


class Source:
    def __init__(self, name, tasks=None, error=None):
        self.name, self._tasks, self._error = name, tasks or [], error

    def tasks(self, ctx, cfg, now):
        if self._error:
            raise self._error
        return list(self._tasks)


class Order(unittest.TestCase):
    def test_bands_then_each_sources_order(self):
        """Q041, Q045, Q046: SPEC 5.3's bands, a stable sort inside each band; a bad band sorts last."""
        tasks = [t("propose b", 7), t("revise", 1), t("propose a", 7), t("bad", 0), t("suggest", 12),
                 t("too big", 13), t("manual", 5)]
        self.assertEqual([x.title for x in queue.order(tasks)],
                         ["revise", "manual", "propose b", "propose a", "suggest", "bad", "too big"])

    def test_builds_take_turns(self):
        """Q062: in band 9 keep-going items come first, then the work whose last run is oldest."""
        tasks = [t("recent", 9, "execute", last_at=NOW - 10), t("old", 9, "execute", last_at=NOW - 1000),
                 t("whole", 9, "execute", keep_going=True, last_at=NOW)]
        self.assertEqual([x.title for x in queue.order(tasks)], ["whole", "old", "recent"])

    def test_targets(self):
        """What --target can name: target, app, work and app/work, the empty ones left out."""
        self.assertEqual(queue.task_targets(t("x", 9, target="demo", app="demo", work="w1")),
                         {"demo", "w1", "demo/w1"})
        self.assertEqual(queue.task_targets(t("x", 7)), set())


class Slots(unittest.TestCase):
    def test_a_waiting_app_keeps_its_slot(self):
        """E59: no new item while max_active items are started; builds of active items always stay."""
        tasks = [t("w1 step", 9, "execute", app="demo", work="w1"), t("w3 step", 9, "execute", app="demo", work="w3"),
                 t("a proposal", 7)]
        active = {"demo/w1": "waiting", "demo/w2": "building"}
        self.assertEqual([x.title for x in queue.limit_active(tasks, active, 2)], ["w1 step", "a proposal"])

    def test_one_new_item_a_pass_keep_going_first(self):
        """E59: with one item waiting, the next may start, at most one a pass, a keep-going one first."""
        tasks = [t("w3 step", 9, "execute", app="demo", work="w3"),
                 t("w4 step", 9, "execute", app="demo", work="w4", keep_going=True)]
        self.assertEqual([x.title for x in queue.limit_active(tasks, {"demo/w1": "waiting"}, 2)], ["w4 step"])


class Build(unittest.TestCase):
    def build(self, ctx, sources, **opts):
        return queue.build(ctx, sources, queue.Options(**opts), cfg=cfg(), reading=None, now=NOW,
                           gemini_read=lambda: None, active={})

    def test_one_queue_from_the_sources(self):
        """SPEC 5.3: the sources' tasks in band order; a source that raises gives a line and no tasks."""
        with support.temp_root() as root:
            ctx = context(root)
            sources = [Source("ideas", [t("propose", 7), t("revise", 1, "revise")]),
                       Source("broken", error=RuntimeError("boom"))]
            q = self.build(ctx, sources)
            self.assertEqual([x.title for x in q.tasks], ["revise", "propose"])
            self.assertIn("broken: couldn't plan its tasks (boom)", q.held)
            self.assertEqual([x.player for x in q.tasks], ["claude", "claude"])

    def test_only_target_and_hold(self):
        """Q029, PLAN 21: --only keeps one kind; hold.json holds work, except work named by --target."""
        with support.temp_root() as root:
            ctx = context(root)
            ctx.state.mkdir(parents=True)
            (ctx.state / "hold.json").write_text(json.dumps({"propose:demo": "while its tests run"}),
                                                 encoding="utf-8")
            sources = [Source("s", [t("Demo idea", 7, target="demo"), t("Other idea", 7, target="other"),
                                    t("revise", 1, "revise", target="other")])]
            q = self.build(ctx, sources)
            self.assertEqual([x.title for x in q.tasks], ["revise", "Other idea"])
            self.assertIn("Demo idea: held, while its tests run", q.held)
            self.assertEqual([x.title for x in self.build(ctx, sources, only="revise").tasks], ["revise"])
            self.assertEqual([x.title for x in self.build(ctx, sources, target="demo").tasks], ["Demo idea"])


class Players(unittest.TestCase):
    def test_low_is_the_default(self):
        """E39, G003, G005: every job is "low" by default; an idea's choice, then Settings', then the config's."""
        c = cfg()
        for job in queue.JOBS:
            self.assertEqual(queue.choice(job, c), ("low", "config"), job)
        self.assertEqual(queue.choice("step", {}), ("low", "default"))
        self.assertIn("balanced", queue.CHOICES)
        s = {"job_players": {"step": "claude"}}
        self.assertEqual(queue.choice("step", c, s), ("claude", "settings"))
        with support.temp_root() as root:
            (root / "players.json").write_text(json.dumps({"step": "gemini", "nope": "gemini"}), encoding="utf-8")
            self.assertEqual(queue.choice("step", c, s, root), ("gemini", "idea"))
            self.assertEqual(queue.idea_choices(root), {"step": "gemini"})

    def test_an_items_choices(self):
        """G047: an item's choices are its work folder's players.json; an unknown job is refused."""
        with support.temp_root() as root:
            ctx = context(root)
            folder = work_store.work_dir(ctx, "demo", "w1")
            folder.mkdir(parents=True)
            queue.set_idea_choice(ctx, "demo", "w1", "step", "gemini")
            self.assertEqual(queue.idea_choices(folder), {"step": "gemini"})
            queue.set_idea_choice(ctx, "demo", "w1", "step", None)
            self.assertEqual(queue.idea_choices(folder), {})
            with self.assertRaises(ValueError):
                queue.set_idea_choice(ctx, "demo", "w1", "outline", "gemini")
            (folder / "players.json").write_text("{broken", encoding="utf-8")
            self.assertEqual(queue.idea_choices(folder), {})

    def test_job_names(self):
        """G006: looks and design are the guide's job; outline, council_revise and group are gone."""
        for phase, job in (("plan", "plan"), ("brief", "brief"), ("guide", "guide"), ("looks", "guide"),
                           ("design", "guide"), ("step", "step"), ("report", "report"), ("outline", None),
                           ("council_revise", None), ("group", None), ("audit", None), (None, None)):
            self.assertEqual(queue.job_of(phase), job, phase)
        self.assertEqual(sorted(queue.JOBS), ["brief", "change", "form", "guide", "map", "plan", "report", "step"])

    def test_no_job_runs_on_low_effort(self):
        """E39, K004: the report is medium; no default or fallback is low; the user's own low stays theirs."""
        c = cfg()
        self.assertEqual(c["gemini_effort"]["report"], "medium")
        self.assertEqual(queue.DEFAULT_GEMINI_EFFORT["report"], "medium")
        for job in queue.JOBS:
            self.assertNotEqual(queue.gemini_effort(c, job), "low", job)
        self.assertNotEqual(queue.gemini_effort({}, None, fallback="low"), "low")
        self.assertEqual(queue.gemini_effort({}, None, fallback="xhigh"), "medium")
        self.assertEqual(queue.gemini_effort({"gemini_effort": {"report": "low"}}, "report"), "low")

    def test_models(self):
        """G009-G011: Neon for thinking, Hydrogen for steps; a retried step moves up; agy's Claude levels."""
        c = cfg()
        self.assertEqual(queue.gemini_model(c, "plan", "high"), "gemini-4-neon-high")
        self.assertEqual(queue.gemini_model(c, "step", "max"), "gemini-4-hydrogen-xhigh")
        self.assertEqual(queue.agy_model(c, "gemini", "step", "high", retry=True), "gemini-4-neon-high")
        self.assertEqual(queue.agy_model(c, "agy_claude", "step", "high"), "claude-sonnet-5-5-high")
        self.assertEqual(queue.agy_model(c, "agy_claude", "step", "max", retry=True), "claude-opus-5-5-high")

    def test_who_does_a_job(self):
        """G008, G012, X037: the choice, kept on Claude for strict privacy unless allow_gemini is exactly true."""
        c = cfg()
        s = {"job_players": {"step": "gemini", "plan": "agy_claude"}}

        def pick(job, settings, reading=None, **kw):
            return queue.pick(job, c, settings, None, reading, now=NOW, **kw)

        self.assertEqual(pick(None, s), ("claude", ""))
        self.assertEqual(pick("step", s), ("gemini", "Gemini does step (settings's choice)"))
        self.assertEqual(pick("plan", s), ("agy_claude", "Claude in Antigravity does plan (settings's choice)"))
        self.assertEqual(pick("step", s, privacy="strict"), ("claude", "strict privacy keeps it on Claude"))
        self.assertEqual(pick("step", s, privacy="strict", project={"allow_gemini": "true"})[0], "claude")
        self.assertEqual(pick("step", s, privacy="strict", project={"allow_gemini": True})[0], "gemini")
        self.assertEqual(pick("step", {}), ("claude", ""))               # low, and Claude isn't low
        week_full = Reading(None, Window(98.0, NOW + 3 * 24 * 3600), NOW)
        self.assertEqual(pick("step", {}, week_full), ("gemini", "Gemini does step: Claude's week is at 98%, its ceiling"))


if __name__ == "__main__":
    unittest.main()
