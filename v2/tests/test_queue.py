"""The queue and its players: engine\\queue.py (G3 brief, step 21). v1's players.py, the order of tasks.py's planner, the
slot rule of RECIPE 14.5, the holds and the other family's checks, rebuilt on v2's tasks and work folders.

Nothing here starts a run or asks agy: Gemini's quota comes from a fake `gemini_read` (the text of `agy usage --json`) or
from a saved reading in a temporary state folder.
"""
import support  # noqa: F401

import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import queue
from thinkerer.engine.decide import Task
from thinkerer.engine.usage import Reading, Window
from thinkerer.store import files
from thinkerer.store import work as work_store

NOW = support.NOW
DAY = 86400.0


def cfg(**players):
    c = config.load(None, support.CODE)
    c["players"].update(players)
    return c


def context(root, settings=None, projects=None):
    return Context(data=root, code=support.CODE, config=cfg(), settings=settings or {}, projects=projects or {},
                   clock=support.fixed_clock())


def t(title, band=7, kind="propose", **kw):
    return Task(kind, title, 5.0, band=band, **kw)


def titles(tasks):
    return [x.title for x in tasks]


def reading(week, five=10.0, week_left=3600.0):
    return Reading(Window(five, NOW + 3600), Window(week, NOW + week_left), NOW, "test")


def work_folder(ctx, app="demo", work="w1", item=None):
    folder = work_store.work_dir(ctx, app, work)
    folder.mkdir(parents=True, exist_ok=True)
    if item is not None:
        work_store.save_item(folder, item)
    return folder


def saved_quota(ctx, **groups):
    """A fresh saved reading of agy's usage (state\\gemini_usage.json): weeks used, e.g. weekly=99, claude_weekly=5."""
    def window(used):
        return {"used": used, "resets_at": NOW + groups.get("week_left", 3600), "started": True}
    data = {"at": NOW}
    if "weekly" in groups:
        data["weekly"] = window(groups["weekly"])
    if "five" in groups:
        data["five_hour"] = {"used": groups["five"], "resets_at": NOW + 7200, "started": True}
    if "claude_weekly" in groups:
        data["claude_group"] = {"weekly": window(groups["claude_weekly"])}
    files.write_json(ctx.state / "gemini_usage.json", data)


def agy_text(week_used):
    reset = datetime.fromtimestamp(NOW + 3600, timezone.utc).isoformat()
    bucket = {"window": "weekly", "remaining_fraction": 1 - week_used / 100, "reset_time": reset}
    return json.dumps({"command": {"data": {"groups": [{"name": "Gemini models", "description": "d",
                                                         "buckets": [bucket]}]}}})


class NoRead:
    """A `gemini_read` that counts its calls and gives no text (agy didn't answer)."""

    def __init__(self, text=None):
        self.calls, self.text = 0, text

    def __call__(self):
        self.calls += 1
        return self.text


class Source:
    def __init__(self, name, tasks=None, error=None):
        self.name, self._tasks, self._error = name, tasks or [], error

    def tasks(self, ctx, cfg, now):
        if self._error:
            raise self._error
        return list(self._tasks)


# ---- the order ---------------------------------------------------------------------------------

class Order(unittest.TestCase):
    def test_the_bands_are_specs(self):
        """Q041, Q045, Q046, Q062: SPEC 5.3's bands, in its order (10 is empty: Gemini's lines go to the shelf, D2)."""
        b = queue.BANDS
        self.assertEqual([b[k] for k in ("revise", "work_change", "app_change", "requests", "manual", "taste",
                                         "propose", "audits", "builds", "audit_verify", "suggest")],
                         [1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12])
        self.assertEqual((b["app_looks"], b["maps"]), (3, 8))
        self.assertEqual(sorted(set(b.values())), [1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12])

    def test_the_planners_order(self):
        """Q045, Q046, Q062, Q041: a revision, then your manual, the taste run, your own lines, builds, a suggestion."""
        b = queue.BANDS
        tasks = [t("suggest", b["suggest"], "suggest"), t("build", b["builds"], "execute"),
                 t("own line", b["propose"]), t("taste", b["taste"], "taste"), t("manual", b["manual"], "manual"),
                 t("revise", b["revise"], "revise")]
        self.assertEqual(titles(queue.order(tasks)), ["revise", "manual", "taste", "own line", "build", "suggest"])

    def test_a_bad_band_sorts_last_in_its_own_order(self):
        """Q045: a band that isn't a whole number from 1 to 12 (0, 13, a bool, a float, text) sorts after band 12."""
        tasks = [t("zero", 0), t("one", 1), t("true", True), t("float", 7.0), t("text", "7"), t("big", 13),
                 t("twelve", 12), t("none", None), t("negative", -3)]
        self.assertEqual(titles(queue.order(tasks)),
                         ["one", "twelve", "zero", "true", "float", "text", "big", "none", "negative"])

    def test_the_sort_is_stable_inside_a_band(self):
        """Q041: each source keeps its own order inside a band."""
        tasks = [t(f"p{n}", 7) for n in range(6)] + [t("r", 1)] + [t(f"s{n}", 7) for n in range(3)]
        self.assertEqual(titles(queue.order(tasks)), ["r", *[f"p{n}" for n in range(6)], *[f"s{n}" for n in range(3)]])

    def test_audits_come_before_maps(self):
        """Q062: in band 8, audits first, then maps, whichever source gave them first."""
        tasks = [t("map", 8, "map"), t("audit", 8, "audit"), t("setup", 8, "audit_setup"), t("map 2", 8, "map")]
        self.assertEqual(titles(queue.order(tasks)), ["audit", "setup", "map", "map 2"])

    def test_the_input_is_not_changed(self):
        """Q062: order gives a new list and leaves the given one as it was."""
        tasks = [t("b", 9, "execute"), t("a", 1)]
        queue.order(tasks)
        self.assertEqual(titles(tasks), ["b", "a"])

    def test_builds_take_turns(self):
        """Q062: in band 9 keep-going items first, then the work whose last run is oldest; the rest as given."""
        tasks = [t("recent", 9, "execute", last_at=NOW - 10), t("old", 9, "execute", last_at=NOW - 1000),
                 t("whole", 9, "execute", keep_going=True, last_at=NOW), t("never", 9, "execute"),
                 t("same a", 9, "execute", last_at=NOW - 500), t("same b", 9, "execute", last_at=NOW - 500),
                 t("whole old", 9, "execute", keep_going=True, last_at=NOW - 5000)]
        self.assertEqual(titles(queue.order(tasks)),
                         ["whole old", "whole", "never", "old", "same a", "same b", "recent"])

    def test_a_last_run_that_is_not_a_number_counts_as_never(self):
        """Q062, RECIPE 8.1: a last_at of NaN, infinity or text is read as 0 (never run), not as an error."""
        tasks = [t("nan", 9, "execute", last_at=float("nan")), t("old", 9, "execute", last_at=NOW - 5),
                 t("inf", 9, "execute", last_at=float("inf")), t("text", 9, "execute", last_at="x")]
        self.assertEqual(titles(queue.order(tasks)), ["nan", "inf", "text", "old"])

    def test_targets(self):
        """Q029: what --target can name: target, app, work and app/work, the empty ones left out."""
        self.assertEqual(queue.task_targets(t("x", 9, target="demo", app="demo", work="w1")),
                         {"demo", "w1", "demo/w1"})
        self.assertEqual(queue.task_targets(t("x", 7)), set())
        self.assertEqual(queue.task_targets(t("x", 7, app="demo")), {"demo"})
        self.assertEqual(queue.task_targets(t("x", 7, target="a.md", app="demo", work="")), {"a.md", "demo"})


# ---- the sources -------------------------------------------------------------------------------

class Collect(unittest.TestCase):
    def test_the_sources_tasks_in_the_sources_order(self):
        """SPEC 5.3: every source's tasks, one list."""
        with support.temp_root() as root:
            tasks, held = queue.collect(context(root), [Source("a", [t("1"), t("2")]), Source("b", [t("3")])],
                                        cfg(), NOW)
            self.assertEqual((titles(tasks), held), (["1", "2", "3"], []))

    def test_a_source_that_raises_gives_a_line_and_no_tasks(self):
        """SPEC 5.3: it is logged with its traceback, says so in `held`, and never stops the pass."""
        with support.temp_root() as root:
            ctx = context(root)
            sources = [Source("ideas", [t("ok")]), Source("broken", error=RuntimeError("boom")),
                       Source("after", [t("later")])]
            with self.assertLogs("thinkerer", "ERROR") as logs:
                tasks, held = queue.collect(ctx, sources, cfg(), NOW)
            self.assertEqual(titles(tasks), ["ok", "later"])
            self.assertEqual(held, ["broken: couldn't plan its tasks (boom)"])
            self.assertIn("Traceback", logs.output[0])
            self.assertIn("RuntimeError: boom", logs.output[0])

    def test_a_source_that_gives_something_else_than_tasks_is_broken_too(self):
        """SPEC 5.3: a source whose list holds a non-task gives none of it."""
        with support.temp_root() as root:
            bad = Source("odd", [t("fine"), "not a task"])
            with self.assertLogs("thinkerer", "ERROR"):
                tasks, held = queue.collect(context(root), [bad], cfg(), NOW)
            self.assertEqual(tasks, [])
            self.assertEqual(len(held), 1)
            self.assertTrue(held[0].startswith("odd: couldn't plan its tasks ("), held)

    def test_a_source_gets_the_context_config_and_now(self):
        """SPEC 5.3: the arguments a flow's planner is called with."""
        seen = []

        class Spy:
            name = "spy"

            def tasks(self, ctx, cfg, now):
                seen.append((ctx, cfg, now))
                return []

        with support.temp_root() as root:
            ctx, c = context(root), cfg()
            queue.collect(ctx, [Spy()], c, NOW)
            self.assertIs(seen[0][0], ctx)
            self.assertIs(seen[0][1], c)
            self.assertEqual(seen[0][2], NOW)


# ---- the slots ---------------------------------------------------------------------------------

class Slots(unittest.TestCase):
    def test_a_waiting_app_keeps_its_slot(self):
        """E59: no new item while max_active items are started; builds of active items always stay."""
        tasks = [t("w1 step", 9, "execute", app="demo", work="w1"), t("w3 step", 9, "execute", app="demo", work="w3"),
                 t("a proposal", 7)]
        active = {"demo/w1": "waiting", "demo/w2": "building"}
        self.assertEqual(titles(queue.limit_active(tasks, active, 2)), ["w1 step", "a proposal"])

    def test_one_new_item_a_pass_keep_going_first(self):
        """E59: with one item waiting, the next may start, at most one a pass, a keep-going one first."""
        tasks = [t("w3 step", 9, "execute", app="demo", work="w3"),
                 t("w4 step", 9, "execute", app="demo", work="w4", keep_going=True)]
        self.assertEqual(titles(queue.limit_active(tasks, {"demo/w1": "waiting"}, 2)), ["w4 step"])
        self.assertEqual(titles(queue.limit_active(tasks[:1] + [t("w5", 9, "execute", app="demo", work="w5")],
                                                   {"demo/w1": "waiting"}, 2)), ["w3 step"])

    def test_nothing_waiting_or_building_lets_one_start(self):
        """E59: with no item started, one new item starts a pass even when max_active is 5."""
        tasks = [t(f"w{n}", 9, "execute", app="demo", work=f"w{n}") for n in range(3)]
        self.assertEqual(titles(queue.limit_active(tasks, {}, 5)), ["w0"])

    def test_all_the_tasks_of_the_chosen_item_stay(self):
        """E59: the chosen new item keeps every task it has in the queue."""
        tasks = [t("w1 a", 9, "execute", app="demo", work="w1"), t("w2 a", 9, "execute", app="demo", work="w2"),
                 t("w1 b", 9, "execute", app="demo", work="w1")]
        self.assertEqual(titles(queue.limit_active(tasks, {}, 2)), ["w1 a", "w1 b"])

    def test_other_kinds_and_work_less_builds_are_not_limited(self):
        """E59: only a build of a named work counts as a new item; proposals, audits and the rest stay."""
        tasks = [t("a", 7), t("audit", 8, "audit", app="demo", work="w9"), t("lone build", 9, "execute"),
                 t("no work", 9, "execute", app="demo")]
        self.assertEqual(titles(queue.limit_active(tasks, {"x/y": "waiting", "x/z": "building"}, 2)),
                         ["a", "audit", "lone build", "no work"])

    def test_a_full_house_starts_nothing_new(self):
        """E59 (RECIPE 14.5): one waiting and one building, no third; max_active 1 allows none beside one."""
        tasks = [t("new", 9, "execute", app="demo", work="w3", keep_going=True)]
        self.assertEqual(queue.limit_active(tasks, {"demo/w1": "waiting", "demo/w2": "building"}, 2), [])
        self.assertEqual(queue.limit_active(tasks, {"demo/w1": "waiting"}, 1), [])
        self.assertEqual(titles(queue.limit_active(tasks, {"demo/w1": "waiting"}, 2)), ["new"])


# ---- hold.json ---------------------------------------------------------------------------------

class Held(unittest.TestCase):
    def hold(self, ctx, hold):
        ctx.state.mkdir(parents=True, exist_ok=True)
        (ctx.state / "hold.json").write_text(json.dumps(hold), encoding="utf-8")

    def test_work_held_by_you(self):
        """Q029: "kind:target" patterns with wildcards, a task with no target is "kind:", the reason shown."""
        with support.temp_root() as root:
            ctx = context(root)
            piano = t("Piano: step 03", 9, "execute", target="piano-x", app="piano", work="x")
            fea = t("FEA: plan", 9, "execute", target="fea", app="fea", work="w")
            verify = t("B: check", 11, "audit_verify", target="Building_Acc", app="Building_Acc")
            prop = t("Ambient vibration", 7, target="Ambient vibration toolkit")
            sug = t("one new idea", 12, "suggest")
            self.hold(ctx, {"execute:piano-x": "a next step", "audit_verify:*": "not a test", "propose:*": "later",
                            "suggest:": "later still"})
            keep, held = queue.held_by_you(ctx, [piano, fea, verify, prop, sug])
            self.assertEqual(keep, [fea])
            self.assertEqual(held, ["Piano: step 03: held, a next step", "B: check: held, not a test",
                                    "Ambient vibration: held, later", "one new idea: held, later still"])

    def test_any_name_of_the_task_can_match(self):
        """Q029: the app, the work or "app/work" matches as the target does."""
        with support.temp_root() as root:
            ctx = context(root)
            self.hold(ctx, {"execute:demo/w1": "its tests run"})
            task = t("x", 9, "execute", app="demo", work="w1")
            self.assertEqual(queue.held_by_you(ctx, [task]), ([], ["x: held, its tests run"]))
            other = t("y", 9, "execute", app="demo", work="w2")
            self.assertEqual(queue.held_by_you(ctx, [other])[0], [other])

    def test_an_empty_or_broken_file_holds_nothing(self):
        """Q029, RECIPE 8.1: no file, an empty one, text and a list hold nothing."""
        with support.temp_root() as root:
            ctx = context(root)
            task = t("x", 9, "execute", app="demo", work="w1")
            self.assertEqual(queue.held_by_you(ctx, [task]), ([task], []))
            for text in ("{}", "{broken", "[]", "5", ""):
                ctx.state.mkdir(parents=True, exist_ok=True)
                (ctx.state / "hold.json").write_text(text, encoding="utf-8")
                self.assertEqual(queue.held_by_you(ctx, [task]), ([task], []), text)

    def test_the_title_is_cut_at_sixty(self):
        """Q029: v1's line, "<title cut at 60>: held, <why>"."""
        with support.temp_root() as root:
            ctx = context(root)
            self.hold(ctx, {"propose:*": "later"})
            _, held = queue.held_by_you(ctx, [t("x" * 100)])
            self.assertEqual(held, ["x" * 60 + ": held, later"])


# ---- build -------------------------------------------------------------------------------------

class Build(unittest.TestCase):
    def build(self, ctx, sources, read=None, active=None, rd=None, **opts):
        return queue.build(ctx, sources, queue.Options(**opts), cfg=ctx.config, reading=rd, now=NOW,
                           gemini_read=read or NoRead(), active=active if active is not None else {})

    def test_one_queue_from_the_sources(self):
        """SPEC 5.3: the sources' tasks in band order; a source that raises gives a line and no tasks."""
        with support.temp_root() as root:
            ctx = context(root)
            sources = [Source("ideas", [t("propose", 7), t("revise", 1, "revise")]),
                       Source("broken", error=RuntimeError("boom"))]
            with self.assertLogs("thinkerer", "ERROR"):
                q = self.build(ctx, sources)
            self.assertEqual(titles(q.tasks), ["revise", "propose"])
            self.assertIn("broken: couldn't plan its tasks (boom)", q.held)
            self.assertEqual([x.player for x in q.tasks], ["claude", "claude"])
            self.assertEqual(q.skipped, [])

    def test_only_target_and_hold(self):
        """Q029: --only keeps one kind; hold.json holds work, except work named by --target."""
        with support.temp_root() as root:
            ctx = context(root)
            ctx.state.mkdir(parents=True)
            (ctx.state / "hold.json").write_text(json.dumps({"propose:demo": "while its tests run"}), encoding="utf-8")
            sources = [Source("s", [t("Demo idea", 7, target="demo"), t("Other idea", 7, target="other"),
                                    t("revise", 1, "revise", target="other")])]
            q = self.build(ctx, sources)
            self.assertEqual(titles(q.tasks), ["revise", "Other idea"])
            self.assertEqual(q.held, ["Demo idea: held, while its tests run"])
            self.assertEqual(titles(self.build(ctx, sources, only="revise").tasks), ["revise"])
            named = self.build(ctx, sources, target="demo")
            self.assertEqual(titles(named.tasks), ["Demo idea"])
            self.assertEqual(named.held, [])
            self.assertEqual(titles(self.build(ctx, sources, only="propose", target="demo").tasks), ["Demo idea"])
            self.assertEqual(self.build(ctx, sources, only="revise", target="demo").tasks, [])

    def test_the_target_can_be_the_app_the_work_or_both(self):
        """Q029: a "Do it now" button names an app, a work or "app/work"."""
        with support.temp_root() as root:
            ctx = context(root)
            sources = [Source("s", [t("a", 9, "execute", app="demo", work="w1"),
                                    t("b", 9, "execute", app="other", work="w1")])]
            both = {"demo/w1": "building", "other/w1": "waiting"}
            self.assertEqual(titles(self.build(ctx, sources, active=both, target="demo/w1").tasks), ["a"])
            self.assertEqual(titles(self.build(ctx, sources, active=both, target="other").tasks), ["b"])
            self.assertEqual(titles(self.build(ctx, sources, active=both, target="w1").tasks), ["a", "b"])
            self.assertEqual(self.build(ctx, sources, active=both, target="nothing").tasks, [])

    def test_do_it_now_on_the_second_new_build_runs_it(self):
        """E59, Q029 (G3 check M1): with no item started and two new builds planned, "Do it now" on the second one
        (`--only execute --target appB/w2 --force`) runs it: the slot goes to the build the user named, not to the first
        in the queue."""
        with support.temp_root() as root:
            ctx = context(root)
            sources = [Source("s", [t("A: step", 9, "execute", app="appA", work="w1"),
                                    t("B: step", 9, "execute", app="appB", work="w2")])]
            q = self.build(ctx, sources, only="execute", target="appB/w2", force=True)
            self.assertEqual(titles(q.tasks), ["B: step"])

    def test_a_held_new_build_leaves_the_slot_to_the_next(self):
        """E59, Q029 (G3 check M1): a new build held by hold.json doesn't take the pass's one new slot, so the next new
        build may start; the held one says why it waits."""
        with support.temp_root() as root:
            ctx = context(root)
            ctx.state.mkdir(parents=True)
            (ctx.state / "hold.json").write_text(json.dumps({"execute:appA/w1": "its tests run"}), encoding="utf-8")
            sources = [Source("s", [t("A: step", 9, "execute", app="appA", work="w1"),
                                    t("B: step", 9, "execute", app="appB", work="w2")])]
            q = self.build(ctx, sources)
            self.assertEqual(titles(q.tasks), ["B: step"])
            self.assertEqual(q.held, ["A: step: held, its tests run"])

    def test_full_slots_keep_a_new_build_out_whatever_the_filters(self):
        """E59: with the slots full, a new item's build is not in the queue, whatever its band (and a target naming it
        doesn't make room)."""
        with support.temp_root() as root:
            ctx = context(root)
            sources = [Source("s", [t("new", 9, "execute", app="demo", work="w3"), t("idea", 7)])]
            q = self.build(ctx, sources, active={"demo/w1": "waiting", "demo/w2": "building"})
            self.assertEqual(titles(q.tasks), ["idea"])
            named = self.build(ctx, sources, active={"demo/w1": "waiting", "demo/w2": "building"}, target="demo/w3")
            self.assertEqual(named.tasks, [])

    def test_a_pause_asks_gemini_nothing(self):
        """Q039: while paused no Gemini hold is decided (and agy isn't asked)."""
        with support.temp_root() as root:
            ctx = context(root, {"job_players": {"step": "gemini"}})
            sources = [Source("s", [t("step", 9, "execute", app="demo", work="w1", phase="step")])]
            read = NoRead()
            paused = self.build(ctx, sources, read=read, paused=True)
            self.assertEqual((titles(paused.tasks), paused.held, read.calls), (["step"], [], 0))
            self.assertEqual(paused.tasks[0].player, "gemini")
            running = self.build(ctx, sources, read=read)
            self.assertEqual(running.tasks, [])
            self.assertEqual(running.held, ["step: waits, no Gemini quota reading (agy usage didn't answer)"])
            self.assertEqual(read.calls, 1)

    def test_a_skipped_check_leaves_the_queue_and_is_recorded(self):
        """G032, G034: a check no other family can do is recorded (item.json "checks") and named in `held`."""
        with support.temp_root() as root:
            ctx = context(root)
            work_folder(ctx, item={"id": "w1", "app": "demo", "written_by": {"brief-02": "claude"}})
            check = t("demo: check the brief", 9, "execute", app="demo", work="w1", phase="brief_check", step=2,
                      privacy="strict")
            step = t("demo: step", 9, "execute", app="demo", work="w1", phase="step", step=2)
            q = self.build(ctx, [Source("s", [check, step])])
            self.assertEqual(titles(q.tasks), ["demo: step"])
            self.assertEqual(titles(q.skipped), ["demo: check the brief"])
            self.assertEqual(q.held, ["demo: check the brief: check skipped, strict privacy keeps Gemini out, "
                                      "and Claude checking Claude finds little new"])
            item = work_store.load_item(work_store.work_dir(ctx, "demo", "w1"))
            self.assertEqual(item["checks"]["brief-02"]["by"], "skipped")
            dry = self.build(ctx, [Source("s", [check])], dry_run=True)
            self.assertEqual(titles(dry.skipped), ["demo: check the brief"])


# ---- who does a job ----------------------------------------------------------------------------

class Choices(unittest.TestCase):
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

    def test_idea_beats_settings_beats_config(self):
        """G005, G046: invalid values are ignored; clearing the idea's choice falls back to Settings'."""
        c = cfg(step="balanced")
        s = {"job_players": {"step": "gemini", "plan": "nonsense", "audit": "gemini", "brief": ["x"]}}
        self.assertEqual(queue.choice("step", c), ("balanced", "config"))
        self.assertEqual(queue.choice("step", c, s), ("gemini", "settings"))
        self.assertEqual(queue.choice("plan", c, s), ("low", "config"))               # a bad value is ignored
        self.assertEqual(queue.choice("brief", c, s), ("low", "config"))
        self.assertEqual(queue.settings_choices(s), {"step": "gemini"})
        for settings in (None, [], "x", {"job_players": "x"}, {"job_players": []}):
            self.assertEqual(queue.settings_choices(settings), {})
        self.assertEqual(queue.config_choices({"players": {"step": "gemini", "outline": "gemini", "plan": "x"}}),
                         {"step": "gemini"})
        self.assertEqual(queue.config_choices({"players": 5}), {})
        with support.temp_root() as root:
            ctx = context(root)
            folder = work_folder(ctx)
            queue.set_idea_choice(ctx, "demo", "w1", "step", "claude")
            self.assertEqual(queue.choice("step", c, s, folder), ("claude", "idea"))
            queue.set_idea_choice(ctx, "demo", "w1", "step", None)
            self.assertEqual(queue.choice("step", c, s, folder), ("gemini", "settings"))

    def test_valid(self):
        """G005: only the six names are choices; anything else, unhashable values included, is none."""
        for good in queue.CHOICES:
            self.assertEqual(queue.valid(good), good)
        for bad in ("", "Claude", "nonsense", None, 5, ["claude"], {"a": 1}, True):
            self.assertIsNone(queue.valid(bad))

    def test_an_items_choices(self):
        """G047: an item's choices are its work folder's players.json; an unknown job is refused."""
        with support.temp_root() as root:
            ctx = context(root)
            folder = work_folder(ctx)
            queue.set_idea_choice(ctx, "demo", "w1", "step", "gemini")
            self.assertEqual(queue.idea_choices(folder), {"step": "gemini"})
            queue.set_idea_choice(ctx, "demo", "w1", "plan", "balanced")
            queue.set_idea_choice(ctx, "demo", "w1", "step", "nonsense")        # an invalid choice removes the job
            self.assertEqual(queue.idea_choices(folder), {"plan": "balanced"})
            queue.set_idea_choice(ctx, "demo", "w1", "plan", "")
            self.assertEqual(queue.idea_choices(folder), {})
            for job in ("outline", "council_revise", "group", "audit", ""):
                with self.assertRaises(ValueError, msg=job):
                    queue.set_idea_choice(ctx, "demo", "w1", job, "gemini")
            self.assertEqual(queue.idea_choices(None), {})

    def test_a_broken_choice_file_gives_none_and_is_set_aside_not_overwritten(self):
        """G047, RECIPE 8.1: broken players.json reads as {}; a new choice keeps the broken file beside it."""
        with support.temp_root() as root:
            ctx = context(root)
            folder = work_folder(ctx)
            for text in ("{broken", "[]", "5", '"x"', ""):
                (folder / "players.json").write_text(text, encoding="utf-8")
                self.assertEqual(queue.idea_choices(folder), {}, text)
            (folder / "players.json").write_text("{broken", encoding="utf-8")
            queue.set_idea_choice(ctx, "demo", "w1", "step", "gemini")
            self.assertEqual(queue.idea_choices(folder), {"step": "gemini"})
            aside = [p for p in folder.iterdir() if p.name.startswith("players.json.broken-")]
            self.assertEqual(len(aside), 1)
            self.assertEqual(aside[0].read_text(encoding="utf-8"), "{broken")

    def test_a_choice_keeps_what_else_the_file_holds(self):
        """G047: a job's choice is replaced alone; the file's other keys stay."""
        with support.temp_root() as root:
            ctx = context(root)
            folder = work_folder(ctx)
            (folder / "players.json").write_text(json.dumps({"plan": "gemini", "note": "mine"}), encoding="utf-8")
            queue.set_idea_choice(ctx, "demo", "w1", "step", "claude")
            self.assertEqual(json.loads((folder / "players.json").read_text(encoding="utf-8")),
                             {"plan": "gemini", "note": "mine", "step": "claude"})

    def test_a_choice_for_no_such_work_is_refused(self):
        """G047: nothing is made for a work that isn't there; names with a path in them are refused."""
        with support.temp_root() as root:
            ctx = context(root)
            with self.assertRaises(FileNotFoundError):
                queue.set_idea_choice(ctx, "demo", "nope", "step", "gemini")
            self.assertFalse((ctx.projects_dir / "demo").exists())
            with self.assertRaises(ValueError):
                queue.set_idea_choice(ctx, "demo", "..", "step", "gemini")

    def test_job_names(self):
        """G006: looks and design are the guide's job; outline, council_revise and group are gone."""
        for phase, job in (("plan", "plan"), ("brief", "brief"), ("guide", "guide"), ("looks", "guide"),
                           ("design", "guide"), ("change", "change"), ("map", "map"), ("form", "form"),
                           ("step", "step"), ("report", "report"), ("outline", None), ("council_revise", None),
                           ("group", None), ("council", None), ("audit", None), ("audits", None),
                           ("plan_check", None), ("brief_check", None), ("final_check", None), (None, None)):
            self.assertEqual(queue.job_of(phase), job, phase)
        self.assertEqual(sorted(queue.JOBS), ["brief", "change", "form", "guide", "map", "plan", "report", "step"])
        self.assertEqual(queue.PHASE_JOB["design"], "guide")

    def test_every_job_is_in_the_config(self):
        """E39: config.default.toml names exactly the jobs, each "low"."""
        self.assertEqual(sorted(cfg()["players"]), sorted(queue.JOBS))
        self.assertEqual(set(cfg()["players"].values()), {"low"})


class Pick(unittest.TestCase):
    def test_who_does_a_job(self):
        """G008, G012, X037: the choice, kept on Claude for strict privacy unless allow_gemini is exactly true."""
        c = cfg()
        s = {"job_players": {"step": "gemini", "plan": "agy_claude"}}

        def pick(job, settings, rd=None, **kw):
            return queue.pick(job, c, settings, None, rd, now=NOW, **kw)

        self.assertEqual(pick(None, s), ("claude", ""))
        self.assertEqual(pick("step", s), ("gemini", "Gemini does step (settings's choice)"))
        self.assertEqual(pick("plan", s), ("agy_claude", "Claude in Antigravity does plan (settings's choice)"))
        self.assertEqual(pick("step", s, privacy="strict"), ("claude", "strict privacy keeps it on Claude"))
        for allow in ("true", "yes", 1, None, "True", [True]):
            self.assertEqual(pick("step", s, privacy="strict", project={"allow_gemini": allow})[0], "claude", allow)
        self.assertEqual(pick("step", s, privacy="strict", project={"allow_gemini": True})[0], "gemini")
        self.assertEqual(pick("step", {}), ("claude", ""))                  # low, and Claude isn't low
        week_full = Reading(None, Window(98.0, NOW + 3 * DAY), NOW)
        self.assertEqual(pick("step", {}, week_full),
                         ("gemini", "Gemini does step: Claude's week is at 98%, its ceiling"))

    def test_gemini_when_claude_is_low(self):
        """G003, G007: "low" goes to Gemini when the week is above its pace line or the window at the wrap-up point."""
        c = cfg(step="low", brief="gemini")
        # a week just started (6.9 days left): the pace line is near 0, so 50% is above it
        self.assertEqual(queue.pick("step", c, {}, None, reading(50, week_left=6.9 * DAY), now=NOW)[0], "gemini")
        self.assertEqual(queue.pick("step", c, {}, None, reading(50), now=NOW)[0], "claude")   # near the reset: under it
        self.assertEqual(queue.pick("step", c, {}, None, reading(50, five=90), now=NOW)[0], "gemini")
        self.assertEqual(queue.pick("step", c, {}, None, None, now=NOW)[0], "claude")          # no reading
        self.assertIn("above its pace line",
                      queue.pick("step", c, {}, None, reading(50, week_left=6.9 * DAY), now=NOW)[1])

    def test_agy_claude_choices(self):
        """G012: "agy_claude" sends the job to Claude in Antigravity, "agy_claude_low" only when Claude is low."""
        c = cfg(step="agy_claude_low", brief="agy_claude")
        self.assertEqual(queue.pick("brief", c, {}, None, None, now=NOW)[0], "agy_claude")
        self.assertEqual(queue.pick("brief", c, {}, None, None, now=NOW, privacy="strict")[0], "claude")
        self.assertEqual(queue.pick("step", c, {}, None, reading(50, week_left=6.9 * DAY), now=NOW)[0], "agy_claude")
        self.assertEqual(queue.pick("step", c, {}, None, reading(50), now=NOW)[0], "claude")

    def test_strict_privacy_stays_on_claude(self):
        """X037: strict privacy keeps a job on Claude unless the project allows Gemini, exactly true."""
        c = cfg(brief="gemini")
        self.assertEqual(queue.pick("brief", c, {}, None, None, now=NOW)[0], "gemini")
        player, why = queue.pick("brief", c, {}, None, None, privacy="strict", project={"path": "x"}, now=NOW)
        self.assertEqual(player, "claude")
        self.assertIn("strict privacy", why)
        self.assertTrue(queue.gemini_allowed("normal", None))
        self.assertFalse(queue.gemini_allowed("strict", None))
        self.assertFalse(queue.gemini_allowed("strict", {}))
        self.assertTrue(queue.gemini_allowed("strict", {"allow_gemini": True}))
        self.assertFalse(queue.gemini_allowed("strict", {"allow_gemini": 1}))
        for never in ("never", "Never "):              # a rule about the code keeps Gemini from building it too (E41)
            for privacy in ("normal", "strict"):
                self.assertFalse(queue.gemini_allowed(privacy, {"allow_gemini": True, "gemini_checks": never}))

    def test_balanced(self):
        """G004: the job goes to whichever of Claude and Gemini is further below its own pace line."""
        claude = reading(3.0, week_left=6.5 * DAY)              # half a day into Claude's week, 3% used

        def gem(used, left_days=5.0, five=0.0, started=True):
            return {"at": NOW, "weekly": {"used": used, "resets_at": NOW + left_days * DAY, "started": started},
                    "five_hour": {"used": five, "resets_at": NOW + 3600, "started": five > 0}}

        c = cfg(step="balanced")

        def pick(g, rd=claude, **kw):
            return queue.pick("step", c, {}, None, rd, now=NOW, gemini=g, **kw)

        self.assertEqual(pick(gem(18.0))[0], "gemini")                 # two days in, 18%: further behind
        self.assertIn("behind its pace line", pick(gem(18.0))[1])
        self.assertIn(", Claude's ", pick(gem(18.0))[1])
        self.assertEqual(pick(gem(60.0))[0], "claude")                 # Gemini ahead of its pace
        self.assertEqual(pick(gem(0.0, started=False))[0], "gemini")   # Gemini's week not started: all of it left
        self.assertEqual(pick(gem(18.0, five=99.0))[0], "claude")      # at its 5-hour limit
        self.assertEqual(pick(None)[0], "claude")                      # no Gemini reading
        self.assertEqual(pick({})[0], "claude")
        self.assertEqual(pick(gem(18.0), privacy="strict")[0], "claude")
        self.assertEqual(pick(gem(18.0), rd=reading(0.0, week_left=1.0 * DAY))[0], "claude")    # Claude far behind
        self.assertEqual(pick(gem(18.0), rd=None)[0], "gemini")        # no Claude reading: Claude's own gates decide
        self.assertNotIn("Claude's", pick(gem(18.0), rd=None)[1])
        past = gem(18.0, left_days=-1.0)
        self.assertEqual(pick(past)[0], "claude")                       # its week has reset: nothing to compare

    def test_balanced_ignores_a_gemini_reading_with_bad_numbers(self):
        """G004, RECIPE 8.1: NaN, infinity, a bool or text in a saved reading counts as no such window."""
        c = cfg(step="balanced")
        claude = reading(3.0, week_left=6.5 * DAY)
        for bad in (float("nan"), float("inf"), True, "x", None):
            g = {"at": NOW, "weekly": {"used": bad, "resets_at": NOW + 5 * DAY, "started": True}}
            self.assertEqual(queue.pick("step", c, {}, None, claude, now=NOW, gemini=g)[0], "claude", bad)
            g = {"at": NOW, "weekly": {"used": 18.0, "resets_at": bad, "started": True}}
            self.assertEqual(queue.pick("step", c, {}, None, claude, now=NOW, gemini=g)[0], "claude", bad)

    def test_an_items_choice_beats_settings(self):
        """G005: pick reads the work folder's players.json."""
        with support.temp_root() as root:
            (root / "players.json").write_text(json.dumps({"step": "gemini"}), encoding="utf-8")
            c = cfg()
            self.assertEqual(queue.pick("step", c, {"job_players": {"step": "claude"}}, root, None, now=NOW),
                             ("gemini", "Gemini does step (idea's choice)"))


class Models(unittest.TestCase):
    def test_models(self):
        """G009, G010, G011: Neon for thinking, Hydrogen for steps; a retried step moves up; agy's Claude levels."""
        c = cfg()
        self.assertEqual(queue.gemini_model(c, "plan", "high"), "gemini-4-neon-high")
        self.assertEqual(queue.gemini_model(c, "step", "high"), "gemini-4-hydrogen-high")
        self.assertEqual(queue.gemini_model(c, "step", "max"), "gemini-4-hydrogen-xhigh")
        self.assertEqual(queue.gemini_model(c, "plan", "xhigh"), "gemini-4-neon-xhigh")
        self.assertEqual(queue.gemini_model(c, "report", "medium"), "gemini-4-hydrogen-medium")
        self.assertEqual(queue.gemini_model(c, "brief", "max"), "gemini-4-neon-xhigh")
        self.assertEqual(queue.gemini_model(c, None, None, kind="check"), "gemini-4-neon-high")
        self.assertEqual(queue.gemini_model(c, None, None), "gemini-4-neon-high")
        self.assertEqual(queue.gemini_model(c, "step", "bogus"), "gemini-4-hydrogen-high")
        self.assertEqual(queue.agy_model(c, "gemini", "step", "high", retry=True), "gemini-4-neon-high")
        self.assertEqual(queue.agy_model(c, "gemini", "step", "high"), "gemini-4-hydrogen-high")
        self.assertEqual(queue.agy_model(c, "gemini", "report", "medium", retry=True), "gemini-4-hydrogen-medium")
        self.assertEqual(queue.agy_model(c, "agy_claude", "step", "high"), "claude-sonnet-5-5-high")
        self.assertEqual(queue.agy_model(c, "agy_claude", "step", "max", retry=True), "claude-opus-5-5-high")
        self.assertEqual(queue.agy_model(c, "agy_claude", "plan", "xhigh"), "claude-opus-5-5-high")
        self.assertEqual(queue.agy_model(c, "agy_claude", "step", "low"), "claude-sonnet-5-5-low")

    def test_the_configs_model_names_win(self):
        """G009: [gemini_models] names the models; a config that isn't a table changes nothing."""
        c = cfg()
        c["gemini_models"] = {"thinking": "gemini-9-x", "steps": "gemini-9-y"}
        self.assertEqual(queue.gemini_model(c, "plan", "high"), "gemini-9-x-high")
        self.assertEqual(queue.gemini_model(c, "step", "high"), "gemini-9-y-high")
        self.assertEqual(queue.gemini_model({"gemini_models": 5}, "plan", "high"), "gemini-4-neon-high")

    def test_no_job_runs_on_low_effort(self):
        """E39, K004: the report is medium; no default or fallback is low; the user's own low stays theirs."""
        c = cfg()
        self.assertEqual(c["gemini_effort"]["report"], "medium")
        self.assertEqual(queue.DEFAULT_GEMINI_EFFORT["report"], "medium")
        self.assertNotIn("low", queue.DEFAULT_GEMINI_EFFORT.values())
        for job in queue.JOBS:
            self.assertNotEqual(queue.gemini_effort(c, job), "low", job)
            self.assertNotEqual(queue.gemini_effort({}, job), "low", job)
        self.assertNotEqual(queue.gemini_effort({}, None, fallback="low"), "low")
        self.assertEqual(queue.gemini_effort({}, None, fallback="xhigh"), "medium")
        self.assertEqual(queue.gemini_effort({}, None, fallback="max"), "medium")
        self.assertEqual(queue.gemini_effort({}, None, fallback="high"), "high")
        self.assertEqual(queue.gemini_effort({}, None), "medium")
        self.assertEqual(queue.gemini_effort({"gemini_effort": {"report": "low"}}, "report"), "low")

    def test_efforts_avoid_xhigh(self):
        """K004: plan high, step high, full final check high, light final check and stuck-step review medium."""
        c = cfg()
        self.assertEqual(queue.gemini_effort(c, "plan"), "high")
        self.assertEqual(queue.gemini_effort(c, "step"), "high")
        self.assertNotIn("xhigh", c["gemini_effort"].values())
        self.assertNotIn("xhigh", queue.DEFAULT_GEMINI_EFFORT.values())
        self.assertEqual(queue.gemini_effort(c, None, key="final_check_light"), "medium")
        self.assertEqual(queue.gemini_effort(c, None, key="final_check_full"), "high")
        self.assertEqual(queue.gemini_effort(c, None, key="unstuck"), "medium")
        self.assertEqual(queue.gemini_effort(c, None, key="check"), "high")

    def test_a_bad_effort_in_the_config_falls_back_to_the_default(self):
        """K004, RECIPE 8.1: a value that isn't an effort level is ignored."""
        for bad in ("bogus", 5, None, ["high"], True):
            self.assertEqual(queue.gemini_effort({"gemini_effort": {"step": bad}}, "step"), "high", bad)
        self.assertEqual(queue.gemini_effort({"gemini_effort": "x"}, "step"), "high")


# ---- tagging the tasks -------------------------------------------------------------------------

def run_task(title="demo: step", phase="step", step=1, app="demo", work="w1", **kw):
    return Task("execute", title, 4.0, band=9, app=app, work=work, phase=phase, step=step, **kw)


class Assign(unittest.TestCase):
    def assign(self, ctx, tasks, rd=None, read=None, c=None):
        queue.assign_players(ctx, tasks, c or ctx.config, rd, NOW, read or NoRead())

    def test_each_task_is_tagged_from_the_choices(self):
        """G014: a build task's player comes from its job's choice; other kinds and jobless phases stay Claude."""
        with support.temp_root() as root:
            ctx = context(root, {"job_players": {"brief": "gemini", "plan": "agy_claude"}})
            brief, plan, step = run_task(phase="brief"), run_task(phase="plan"), run_task(phase="step")
            audit = run_task(phase="audit")
            proposal = t("propose", 7, phase="plan")
            self.assign(ctx, [brief, plan, step, audit, proposal])
            self.assertEqual([x.player for x in (brief, plan, step, audit, proposal)],
                             ["gemini", "agy_claude", "claude", "claude", "claude"])
            self.assertEqual(brief.player_why, "Gemini does brief (settings's choice)")
            self.assertEqual(step.player_why, "")

    def test_an_items_own_choice_is_read_from_its_folder(self):
        """G005, G014: the work's players.json beats Settings."""
        with support.temp_root() as root:
            ctx = context(root, {"job_players": {"step": "claude"}})
            folder = work_folder(ctx)
            (folder / "players.json").write_text(json.dumps({"step": "gemini"}), encoding="utf-8")
            task = run_task()
            other = run_task(work="w2")
            self.assign(ctx, [task, other])
            self.assertEqual((task.player, other.player), ("gemini", "claude"))

    def test_strict_privacy_keeps_a_job_on_claude_unless_allowed(self):
        """X037, G014: the task's privacy and the app's projects.toml section decide."""
        with support.temp_root() as root:
            ctx = context(root, {"job_players": {"step": "gemini"}},
                          projects={"demo": {"path": "x", "allow_gemini": True}, "other": {"path": "y"}})
            allowed = run_task(privacy="strict")
            kept = run_task(app="other", privacy="strict")
            plain = run_task(app="other")
            self.assign(ctx, [allowed, kept, plain])
            self.assertEqual([x.player for x in (allowed, kept, plain)], ["gemini", "claude", "gemini"])
            self.assertEqual(kept.player_why, "strict privacy keeps it on Claude")

    def test_geminis_quota_is_read_only_for_balanced(self):
        """G004, Q039: agy is asked once, and only when a job is "balanced"."""
        with support.temp_root() as root:
            ctx = context(root, {"job_players": {"step": "gemini"}})
            read = NoRead()
            self.assign(ctx, [run_task(), run_task(phase="brief")], read=read)
            self.assertEqual(read.calls, 0)
            ctx = context(root, {"job_players": {"step": "balanced", "brief": "balanced"}})
            self.assign(ctx, [run_task(), run_task(phase="brief")], read=read)
            self.assertEqual(read.calls, 1)

    def test_balanced_uses_the_reading_agy_gave(self):
        """G004: a Gemini week not behind Claude's goes to Claude; far behind, to Gemini."""
        with support.temp_root() as root:
            ctx = context(root, {"job_players": {"step": "balanced"}})
            task = run_task()
            self.assign(ctx, [task], rd=reading(3.0, week_left=6.5 * DAY), read=NoRead(agy_text(0.0)))
            self.assertEqual(task.player, "gemini")
            self.assertIn("behind its pace line", task.player_why)

    def test_the_other_side_does_the_final_check(self):
        """G016, E19: an app Gemini helped build is checked by Claude in Antigravity, not by Gemini."""
        with support.temp_root() as root:
            ctx = context(root)
            for work, builders, expected in (("a", ["claude"], "gemini"), ("b", ["claude", "gemini"], "agy_claude"),
                                             ("c", [], "gemini"), ("d", ["gemini"], "agy_claude"),
                                             ("e", "gemini", "gemini"), ("f", None, "gemini")):
                work_folder(ctx, work=work, item={"id": work, "app": "demo", "builders": builders})
                task = run_task("x: final check", "final_check", 0, work=work)
                self.assign(ctx, [task])
                self.assertEqual(task.player, expected, work)
            lone = run_task("x: final check", "final_check", 0, work="missing")      # no item.json at all
            self.assign(ctx, [lone])
            self.assertEqual(lone.player, "gemini")

    def test_a_final_check_is_never_on_the_writers_family_for_strict_privacy(self):
        """E19, E41: when Gemini may not check the app, its final check is skipped, not given to Claude; letting Gemini
        work on it is not letting it check."""
        with support.temp_root() as root:
            ctx = context(root, projects={"demo": {"path": "x", "allow_gemini": True},
                                          "ok": {"path": "y", "gemini_checks": True}})
            work_folder(ctx, item={"id": "w1", "app": "demo", "builders": ["claude"]})
            work_folder(ctx, app="ok", item={"id": "w1", "app": "ok", "builders": ["claude"]})
            strict, allowed = run_task("a", "final_check", 0, privacy="strict"), \
                run_task("b", "final_check", 0, app="ok", privacy="strict")
            self.assign(ctx, [strict, allowed])
            self.assertEqual((strict.player, allowed.player), ("skip", "gemini"))
            self.assertIn("strict privacy keeps Gemini out", strict.player_why)

    def test_the_other_side_checks(self):
        """G032: Claude checks what Gemini wrote and Gemini what Claude wrote, with the reason recorded."""
        with support.temp_root() as root:
            ctx = context(root)
            work_folder(ctx, item={"id": "w1", "app": "demo",
                                   "written_by": {"brief-02": "gemini", "brief-03": "claude", "plan": "gemini",
                                                  "brief-04": "agy_claude", "brief-05": "odd"}})
            cases = (("brief_check", 2, "claude", "Claude checks what Gemini wrote"),
                     ("brief_check", 3, "gemini", "Gemini checks what Claude wrote"),
                     ("plan_check", 0, "claude", "Claude checks what Gemini wrote"),
                     ("brief_check", 4, "gemini", "Gemini checks what Claude in Antigravity wrote"),
                     ("brief_check", 5, "gemini", "Gemini checks what Claude wrote"),      # unknown writer: as no record
                     ("brief_check", 9, "gemini", "Gemini checks what Claude wrote"))
            for phase, step, player, why in cases:
                task = run_task("demo: check", phase, step)
                self.assign(ctx, [task])
                self.assertEqual((task.player, task.player_why), (player, why), (phase, step))

    def test_a_check_with_no_item_is_checked_by_gemini(self):
        """G032: no item.json means no record of a writer, so Claude is taken to have written it."""
        with support.temp_root() as root:
            ctx = context(root)
            task = run_task("demo: check", "plan_check", 0, work="none")
            self.assign(ctx, [task])
            self.assertEqual(task.player, "gemini")

    def test_a_strict_check_is_skipped(self):
        """G032, E41: Gemini checks a strict app only with gemini_checks (allow_gemini alone doesn't do it), and Claude
        never checks Claude."""
        with support.temp_root() as root:
            ctx = context(root, projects={"demo": {"path": "x", "allow_gemini": True},
                                          "ok": {"path": "y", "gemini_checks": True}})
            work_folder(ctx, item={"id": "w1", "app": "demo", "written_by": {"brief-02": "claude"}})
            work_folder(ctx, app="ok", item={"id": "w1", "app": "ok", "written_by": {"brief-02": "claude"}})
            work_folder(ctx, work="g", item={"id": "g", "app": "demo", "written_by": {"brief-02": "gemini"}})
            strict = run_task("a", "brief_check", 2, privacy="strict")
            allowed = run_task("b", "brief_check", 2, app="ok", privacy="strict")
            by_gemini = run_task("c", "brief_check", 2, work="g", privacy="strict")
            self.assign(ctx, [strict, allowed, by_gemini])
            self.assertEqual((strict.player, allowed.player, by_gemini.player), ("skip", "gemini", "claude"))
            self.assertEqual(strict.player_why, "strict privacy keeps Gemini out, and Claude checking Claude finds "
                                                "little new")

    def test_a_bad_item_is_no_item(self):
        """RECIPE 8.1: an item.json that is broken or of the wrong shape gives the defaults; nothing raises."""
        with support.temp_root() as root:
            ctx = context(root)
            folder = work_folder(ctx)
            for text in ("{broken", "[]", '{"written_by": 5, "builders": 5}', '{"written_by": {"plan": ["x"]}}'):
                (folder / "item.json").write_text(text, encoding="utf-8")
                check, final = run_task("c", "plan_check", 0), run_task("f", "final_check", 0)
                self.assign(ctx, [check, final])
                self.assertEqual((check.player, final.player), ("gemini", "gemini"), text)

    def test_a_task_with_an_unsafe_name_is_still_tagged(self):
        """RECIPE 8.8 (outside input): an app or work name with a path in it reads as no folder, not an error."""
        with support.temp_root() as root:
            ctx = context(root, {"job_players": {"step": "gemini"}})
            task = run_task(work="..\\..\\x")
            self.assign(ctx, [task])
            self.assertEqual(task.player, "gemini")

    def test_other_kinds_are_left_alone(self):
        """G014: only a build task ("execute") is tagged."""
        with support.temp_root() as root:
            ctx = context(root, {"job_players": {"step": "gemini", "change": "gemini"}})
            tasks = [Task("project_change", "c", 4.0, app="demo", work="w1", phase="change"),
                     Task("map", "m", 4.0, app="demo", phase="map")]
            self.assign(ctx, tasks)
            self.assertEqual([x.player for x in tasks], ["claude", "claude"])


# ---- holding the other players' jobs -----------------------------------------------------------

class CheckSwitch(unittest.TestCase):
    """G5 step 40: the checks of a strict app have their own switch."""

    def test_who_may_be_checked(self):
        """E41: a normal app; a strict one only with exactly true; never with the text of a rule about its code."""
        self.assertTrue(queue.checks_allowed(None, "normal"))
        self.assertTrue(queue.checks_allowed({"gemini_checks": False}, "normal"))
        for settings in (None, {}, {"allow_gemini": True}, {"gemini_checks": 1}, {"gemini_checks": "true"}):
            self.assertFalse(queue.checks_allowed(settings, "strict"), settings)
        self.assertTrue(queue.checks_allowed({"gemini_checks": True}, "strict"))
        for never in ("never", "Never", "NEVER "):
            for privacy in ("normal", "strict"):
                self.assertFalse(queue.checks_allowed({"gemini_checks": never}, privacy), (never, privacy))

    def test_never_skips_both_checks_with_its_reason(self):
        """E41: the check is skipped, not owed, and says which rule."""
        with support.temp_root() as root:
            ctx = context(root, projects={"demo": {"path": "x", "gemini_checks": "never"}})
            work_folder(ctx, item={"id": "w1", "app": "demo", "builders": ["claude"]})
            plan, final = run_task("a", "plan_check", 0), run_task("b", "final_check", 0)
            queue.assign_players(ctx, [plan, final], ctx.config, None, NOW, NoRead())
            why = "a rule about this app's code keeps the other family out"
            self.assertEqual([(x.player, x.player_why) for x in (plan, final)], [("skip", why)] * 2)


class Hold(unittest.TestCase):
    def hold(self, ctx, tasks, force=False, read=None, c=None):
        return queue.hold_player_tasks(ctx, tasks, c or ctx.config, NOW, force, read or NoRead())

    def test_gemini_jobs_wait_over_geminis_limits(self):
        """Q039, G015: a Gemini job waits while Gemini's quota is over its limits; Claude's jobs never ask agy."""
        with support.temp_root() as root:
            ctx = context(root)
            claude = run_task("X: step 03")
            gem = run_task("X: brief", "brief", player="gemini")
            read = NoRead(agy_text(99.0))
            self.assertEqual(self.hold(ctx, [claude], read=read), ([claude], []))
            self.assertEqual(read.calls, 0)
            keep, held = self.hold(ctx, [claude, gem], read=read)
            self.assertEqual(keep, [claude])
            self.assertEqual(len(held), 1)
            self.assertIn("X: brief: waits, Gemini's weekly usage is 99%", held[0])

    def test_a_job_under_the_limits_goes_on(self):
        """G015: under the limits, nothing is held and agy is asked once for any number of jobs."""
        with support.temp_root() as root:
            ctx = context(root)
            jobs = [run_task("a", "brief", player="gemini"), run_task("b", "step", player="gemini")]
            read = NoRead(agy_text(10.0))
            self.assertEqual(self.hold(ctx, jobs, read=read), (jobs, []))
            self.assertEqual(read.calls, 1)

    def test_no_reading_holds_the_job(self):
        """Q039: with no reading (agy gave nothing, and none is saved) a Gemini job waits."""
        with support.temp_root() as root:
            ctx = context(root)
            job = run_task("a", "brief", player="gemini")
            keep, held = self.hold(ctx, [job])
            self.assertEqual(keep, [])
            self.assertEqual(held, ["a: waits, no Gemini quota reading (agy usage didn't answer)"])

    def test_a_saved_reading_is_used_while_agy_is_silent(self):
        """Q039, G015: a recent saved reading stands in when agy gives nothing."""
        with support.temp_root() as root:
            ctx = context(root)
            saved_quota(ctx, weekly=5.0)
            job = run_task("a", "brief", player="gemini")
            read = NoRead()
            self.assertEqual(self.hold(ctx, [job], read=read), ([job], []))
            self.assertEqual(read.calls, 0)

    def test_agy_claudes_jobs_use_its_own_group(self):
        """G015: a job of Claude in Antigravity is gated by agy's Claude group, not Gemini's."""
        with support.temp_root() as root:
            ctx = context(root)
            saved_quota(ctx, weekly=5.0, claude_weekly=99.0)
            job = run_task("a", "brief", player="agy_claude")
            keep, held = self.hold(ctx, [job])
            self.assertEqual(keep, [])
            self.assertIn("Claude in Antigravity's weekly usage is 99%", held[0])
            saved_quota(ctx, weekly=99.0, claude_weekly=5.0)
            self.assertEqual(self.hold(ctx, [job]), ([job], []))

    def test_a_forced_run_skips_only_the_pace_line(self):
        """G015: a run by hand ignores the pace line; the ceiling and the 5-hour limit still hold."""
        with support.temp_root() as root:
            ctx = context(root)
            job = run_task("a", "brief", player="gemini")
            saved_quota(ctx, weekly=60.0, week_left=6.9 * DAY)       # above the pace line of a week just begun
            self.assertEqual(len(self.hold(ctx, [job])[1]), 1)
            self.assertEqual(self.hold(ctx, [job], force=True), ([job], []))
            saved_quota(ctx, weekly=99.0, week_left=6.9 * DAY)
            self.assertEqual(len(self.hold(ctx, [job], force=True)[1]), 1)

    def test_skip_and_claude_pass_through(self):
        """G015: a "skip" and a "claude" task are never held here."""
        with support.temp_root() as root:
            ctx = context(root)
            tasks = [run_task("a", "plan_check", player="skip"), run_task("b")]
            read = NoRead()
            self.assertEqual(self.hold(ctx, tasks, read=read), (tasks, []))
            self.assertEqual(read.calls, 0)

    def test_a_spent_gemini_week_skips_the_check(self):
        """G034: a Gemini check whose weekly quota is spent is skipped, not held; a 5-hour limit is waited out."""
        with support.temp_root() as root:
            ctx = context(root)
            saved_quota(ctx, weekly=99.0)
            for phase in ("plan_check", "brief_check"):
                task = run_task("A: check", phase, 2, player="gemini")
                keep, held = self.hold(ctx, [task])
                self.assertEqual((keep, held, task.player), ([task], [], "skip"), phase)
                self.assertIn("Gemini's weekly usage is 99%", task.player_why)
                self.assertTrue(task.player_why.endswith("and Claude checking Claude finds little new"))
            saved_quota(ctx, weekly=5.0, five=99.0)
            task = run_task("A: check", "brief_check", 2, player="gemini")
            keep, held = self.hold(ctx, [task])
            self.assertEqual((keep, task.player), ([], "gemini"))
            self.assertIn("5-hour usage is 99%", held[0])

    def test_a_spent_week_never_moves_a_check_to_the_writers_family(self):
        """G017, E19: a Claude-built app's final check is skipped, never given to Claude or Claude in Antigravity."""
        with support.temp_root() as root:
            ctx = context(root)
            for claude_week in (5.0, 99.0):
                saved_quota(ctx, weekly=99.0, claude_weekly=claude_week)
                task = run_task("Demo: final check", "final_check", 0, player="gemini")
                keep, held = self.hold(ctx, [task])
                self.assertEqual((keep, held, task.player), ([task], [], "skip"), claude_week)
                self.assertIn("Gemini's weekly usage is 99%", task.player_why)

    def test_a_gemini_built_apps_final_check_falls_back_to_claude(self):
        """G017: a spent week of Claude in Antigravity moves the final check to Claude, still the other family."""
        with support.temp_root() as root:
            ctx = context(root)
            saved_quota(ctx, weekly=5.0, claude_weekly=99.0)
            task = run_task("Demo: final check", "final_check", 0, player="agy_claude")
            keep, held = self.hold(ctx, [task])
            self.assertEqual((keep, held, task.player), ([task], [], "claude"))
            self.assertIn("does the final check", task.player_why)
            self.assertEqual(task.player_why, "Claude in Antigravity's weekly usage is 99%, at or above its ceiling "
                                              "(98%), so Claude does the final check")

    def test_a_five_hour_limit_holds_a_final_check(self):
        """G017: a 5-hour limit is waited out (hours), whichever family checks."""
        with support.temp_root() as root:
            ctx = context(root)
            saved_quota(ctx, weekly=5.0, five=99.0)
            task = run_task("Demo: final check", "final_check", 0, player="gemini")
            keep, held = self.hold(ctx, [task])
            self.assertEqual((keep, task.player), ([], "gemini"))
            self.assertIn("waits, Gemini's 5-hour usage is 99%", held[0])

    def test_a_spent_week_holds_a_plain_job(self):
        """G015: only checks go round a spent week; a brief on Gemini waits for it."""
        with support.temp_root() as root:
            ctx = context(root)
            saved_quota(ctx, weekly=99.0)
            task = run_task("a", "brief", player="gemini")
            keep, held = self.hold(ctx, [task])
            self.assertEqual((keep, task.player), ([], "gemini"))
            self.assertEqual(len(held), 1)


# ---- recording skipped checks ------------------------------------------------------------------

class Skip(unittest.TestCase):
    def item(self, ctx, work="w1"):
        return work_store.load_item(work_store.work_dir(ctx, "demo", work))

    def skipped(self, phase="brief_check", step=2, why="a reason", **kw):
        return run_task("A: check", phase, step, player="skip", player_why=why, **kw)

    def test_a_skipped_check_is_recorded_in_the_items_checks(self):
        """G032, G034: v1's record_checked: item.json "checks"[key] = {at, by: "skipped", run: why}."""
        with support.temp_root() as root:
            ctx = context(root)
            work_folder(ctx, item={"id": "w1", "app": "demo", "kind": "app", "checks": {"plan": {"at": 1, "by": "gemini"}}})
            other = run_task("A: step", "step", 2)
            keep, skipped = queue.skip_checks(ctx, [self.skipped(), other], False)
            self.assertEqual((keep, titles(skipped)), ([other], ["A: check"]))
            item = self.item(ctx)
            self.assertEqual(item["kind"], "app")
            self.assertEqual(item["checks"]["plan"], {"at": 1, "by": "gemini"})
            self.assertEqual(item["checks"]["brief-02"], {"at": NOW, "by": "skipped", "run": "a reason"})
            self.assertNotIn("checked", item)

    def test_the_keys(self):
        """G032: "plan" for a plan check, "brief-NN" for a brief's, "final_check" for the final check."""
        self.assertEqual(queue.check_key("plan_check", 0), "plan")
        self.assertEqual(queue.check_key("plan", 3), "plan")
        self.assertEqual(queue.check_key("brief_check", 2), "brief-02")
        self.assertEqual(queue.check_key("brief_check", 12), "brief-12")
        self.assertEqual(queue.check_key("final_check", 0), "final_check")
        with support.temp_root() as root:
            ctx = context(root)
            work_folder(ctx, item={"id": "w1", "app": "demo"})
            queue.skip_checks(ctx, [self.skipped("plan_check", 0), self.skipped("final_check", 0, "weekly")], False)
            self.assertEqual(sorted(self.item(ctx)["checks"]), ["final_check", "plan"])

    def test_a_dry_run_records_nothing(self):
        """G032: --dry-run leaves item.json as it was; the task is still taken out and reported."""
        with support.temp_root() as root:
            ctx = context(root)
            work_folder(ctx, item={"id": "w1", "app": "demo"})
            before = (work_store.work_dir(ctx, "demo", "w1") / "item.json").read_bytes()
            keep, skipped = queue.skip_checks(ctx, [self.skipped()], True)
            self.assertEqual((keep, len(skipped)), ([], 1))
            self.assertEqual((work_store.work_dir(ctx, "demo", "w1") / "item.json").read_bytes(), before)

    def test_what_cannot_be_recorded_is_logged_not_raised(self):
        """E19, silent question 11: no item.json, a broken one, no work, or an unsafe name: logged, the check is planned again."""
        with support.temp_root() as root:
            ctx = context(root)
            folder = work_folder(ctx)
            (folder / "item.json").write_text("{broken", encoding="utf-8")
            tasks = [self.skipped(), self.skipped(work="missing"), self.skipped(work="..\\x"),
                     Task("execute", "no work", 1.0, phase="brief_check", step=2, player="skip")]
            with self.assertLogs("thinkerer", "WARNING"):
                keep, skipped = queue.skip_checks(ctx, tasks, False)
            self.assertEqual((keep, len(skipped)), ([], 4))
            self.assertEqual((folder / "item.json").read_text(encoding="utf-8"), "{broken")

    def test_the_why_has_a_default(self):
        """G032: a skip with no reason says "no other model can check it"."""
        with support.temp_root() as root:
            ctx = context(root)
            work_folder(ctx, item={"id": "w1", "app": "demo"})
            queue.skip_checks(ctx, [self.skipped(why="")], False)
            self.assertEqual(self.item(ctx)["checks"]["brief-02"]["run"], "no other model can check it")
            self.assertEqual(queue.skip_note(self.skipped(why="")),
                             "A: check: check skipped, no other model can check it")

    def test_a_check_waits_out_nothing_it_is_recorded_once_per_key(self):
        """G034: skipping the same check twice leaves one entry (the later one replaces the earlier)."""
        with support.temp_root() as root:
            ctx = context(root)
            work_folder(ctx, item={"id": "w1", "app": "demo"})
            queue.skip_checks(ctx, [self.skipped(why="first")], False)
            queue.skip_checks(ctx, [self.skipped(why="second")], False)
            self.assertEqual(self.item(ctx)["checks"]["brief-02"]["run"], "second")
            self.assertEqual(len(self.item(ctx)["checks"]), 1)

    def test_two_skips_at_once_both_land(self):
        """Silent question 5: item.json is changed under the work's lock, so two threads lose nothing."""
        import threading
        with support.temp_root() as root:
            ctx = context(root)
            work_folder(ctx, item={"id": "w1", "app": "demo"})
            errors = []

            def go(step):
                try:
                    queue.skip_checks(ctx, [self.skipped(step=step)], False)
                except Exception as err:        # pragma: no cover
                    errors.append(err)

            threads = [threading.Thread(target=go, args=(n,)) for n in range(2, 8)]
            for th in threads:
                th.start()
            for th in threads:
                th.join(30)
            self.assertEqual(errors, [])
            self.assertEqual(sorted(self.item(ctx)["checks"]), [f"brief-{n:02d}" for n in range(2, 8)])


class Reads(unittest.TestCase):
    def test_the_queue_reads_with_the_real_clock_nowhere(self):
        """RECIPE 8.6: the decisions take `now`; a run of the whole queue never calls the clock of the context."""
        with support.temp_root() as root:
            ctx = context(root)
            ctx.clock = lambda: (_ for _ in ()).throw(AssertionError("the clock was read"))
            q = queue.build(ctx, [Source("s", [t("a", 7), t("b", 1, "revise")])], queue.Options(), cfg=ctx.config,
                            reading=None, now=NOW, gemini_read=NoRead(), active={})
            self.assertEqual(titles(q.tasks), ["b", "a"])


if __name__ == "__main__":
    unittest.main()
