"""Step 125: the flow of a build (`flows\\work_runs.py`, `flows\\build.py`): which works are built, whose turn it is,
what waits for the user, and what every build run's start and end are. v1's slot and turn cases (`test_lab.py`,
PlanExecuteTests) are ported."""
import support  # noqa: F401

import unittest
from unittest import mock

import journal_gate
from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import phases, queue
from thinkerer.engine.decide import Task
from thinkerer.engine.phases import RunResult, Settled
from thinkerer.flows import approval, build, needs, reads, registry, rules, work_runs
from thinkerer.store import apps, files, ideas, state, timeline
from thinkerer.store import work as work_store

NOW = support.NOW
STEPS = "# Progress\nState: ACTIVE\n\n## Steps\n- [ ] 01 x (about 3%)\n\n## Notes for the next run\n"


class Base(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        (self.root / "ideas").mkdir()
        (self.root / "state").mkdir()
        parts = mock.patch.object(build, "PARTS", [self.part])
        parts.start()
        self.addCleanup(parts.stop)
        self.says = {}

    def part(self, ctx, cfg, work):
        got = self.says.get(work.id, "run")
        if isinstance(got, Exception):
            raise got
        if got != "run":
            return got
        found = next(b for b in work_runs.builds(ctx) if b.work.id == work.id)
        return work_runs.task(ctx, cfg, found, "plan", "plan the steps")

    def add(self, app, stem, *, status="APPROVED", priority="", at=NOW - 100, begun=False, to="APPROVED", **item):
        records = self.root / "projects" / app
        files.write_json(records / "app.json", {"name": app, "title": app.title(), "kind": "built_here"})
        files.write_text(records / "proposals" / f"{stem}.md",
                         f"# {stem} it\nStatus: {status}\nOrigin: Your ideas\nPriority: {priority}\n\n## What it is\nx\n")
        files.write_json(records / "work" / stem / "item.json", {
            "id": stem, "app": app, "kind": "app", "created": at,
            "last_run": {"at": begun if begun is not True else at, "ok": True} if begun else None, **item})
        if to:
            ideas.add_decisions(self.ctx, [{"proposal": f"{stem}.md", "title": stem, "from": "PROPOSED", "to": to,
                                            "at": at, "learned": False}])
        return records / "work" / stem

    def said_yes(self, app, stem, at):
        timeline.append(self.ctx, {"who": "you", "kind": "decision", "text": "Approved.", "approves": stem}, app=app, at=at)

    def ids(self):
        return [b.work.id for b in work_runs.builds(self.ctx)]

    def queued(self, *, max_active=2):
        """The pass's queue of builds, as the trigger asks for it."""
        cfg = {**self.ctx.config, "runs": {**self.ctx.config["runs"], "max_active_items": max_active}}
        got = queue.build(self.ctx, [build.FLOW], queue.Options(), cfg=cfg, reading=None, now=NOW,
                          gemini_read=lambda: None, active=build.FLOW.active(self.ctx))
        return [t.work for t in got.tasks]

    def things(self):
        return {t.key: build.FLOW.stage(self.ctx, t) for t in build.FLOW.things(self.ctx)}


class WhichAreBuilt(Base):
    def test_the_word_alone_builds_nothing(self):
        """Safety: APPROVED needs a decision noted or a yes in the app's conversation; a later no beats the yes."""
        self.add("a", "noted")
        self.add("b", "none", to="")
        self.add("c", "clicked", to="")
        self.said_yes("c", "clicked", NOW - 50)
        self.add("d", "taken", to="REJECTED", at=NOW - 10)
        self.said_yes("d", "taken", NOW - 50)
        self.add("e", "again", to="REJECTED", at=NOW - 90)
        self.said_yes("e", "again", NOW - 50)
        self.assertEqual(sorted(self.ids()), ["again", "clicked", "noted"])

    def test_an_origin_test_item_is_built_on_the_yes_of_the_page(self):
        """A test item is never noted in decisions.json, so the conversation's entry is its yes."""
        path = self.root / "projects" / "a" / "proposals" / "t.md"
        self.add("a", "t", to="")
        files.write_text(path, files.read_text(path).replace("Your ideas", "Test"))
        self.said_yes("a", "t", NOW - 50)
        self.assertEqual(self.ids(), ["t"])

    def test_the_time_of_the_yes(self):
        """Q051: `approved` is the noted decision's time, else that of the conversation's entry."""
        self.add("a", "one", at=NOW - 70)
        self.add("b", "two", at=NOW - 80, to="")
        self.said_yes("b", "two", NOW - 5)
        self.assertEqual({b.work.id: b.approved for b in work_runs.builds(self.ctx)}, {"one": NOW - 70, "two": NOW - 5})

    def test_audit_setups_and_an_unreadable_projects_toml(self):
        """An audit setup gets no build; while projects.toml can't be read nothing is built."""
        self.add("a", "setup")
        path = self.root / "projects" / "a" / "proposals" / "setup.md"
        files.write_text(path, "# x\nStatus: APPROVED\nKind: audit setup\n")
        self.add("b", "one")
        self.assertEqual(self.ids(), ["one"])
        files.write_text(self.root / "projects.toml", "[projects.b\n")
        self.assertEqual(self.ids(), [])
        self.assertEqual(self.things(), {})

    def test_one_id_in_two_apps_is_built_in_neither(self):
        """They would share their tries: each gets a line that says so."""
        self.add("a", "same")
        self.add("b", "same", to="")
        self.said_yes("b", "same", NOW - 50)
        self.assertEqual(self.ids(), [])
        got = self.things()
        self.assertEqual({k: (s.name, s.waits_for) for k, s in got.items()},
                         {"a/same": ("alert", "user"), "b/same": ("alert", "user")})
        self.assertIn("another app", got["a/same"].ask)

    def test_a_broken_item_json_is_shown(self):
        """An approved work whose item.json can't be read is said, not dropped."""
        folder = self.add("a", "one")
        files.write_text(folder / "item.json", "{")
        got = self.things()["a/one"]
        self.assertEqual((got.name, got.link), ("alert", "/app/a?tab=work#one"))
        self.assertIn("item.json", got.ask)
        files.write_json(self.root / "projects" / "a" / "app.json", {"name": "a", "title": "A", "kind": "built_here",
                                                                     "approving": {"proposal": "one"}})
        self.assertEqual(self.things(), {})              # half approved: the next pass writes it

    def test_the_order(self):
        """Q051: priority (none last), then the time of the yes, then the name."""
        self.add("a", "b-same", at=NOW - 10)
        self.add("b", "a-same", at=NOW - 10)
        self.add("c", "zero", priority="0", at=NOW - 1)
        self.add("d", "second", priority="2", at=NOW - 500)
        self.add("e", "old", at=NOW - 90)
        self.add("f", "future", at=NOW + 999)                       # a time that can't be: 0
        self.assertEqual(self.ids(), ["zero", "second", "future", "old", "a-same", "b-same"])


class SlotsAndTurns(Base):
    def test_one_slot_and_the_blocked_keeps_it(self):
        """Q048, v1: with one slot nothing else starts, also while the first waits for an answer."""
        self.add("a", "one", begun=True)
        self.add("b", "two", priority="1")
        self.assertEqual(self.queued(max_active=1), ["one"])
        self.says["one"] = work_runs.Wait("blocked", {"question": "Which?"})
        self.assertEqual(self.queued(max_active=1), [])

    def test_the_second_starts_only_while_the_first_waits_and_never_a_third(self):
        """E59: at most one building and one waiting."""
        self.add("a", "one", begun=True)
        self.add("b", "two", priority="1")
        self.add("c", "three")
        self.assertEqual(self.queued(), ["one"])
        self.says["one"] = work_runs.Wait("blocked", {"question": "Which?"})
        self.assertEqual(self.queued(), ["two"])
        self.says["two"] = "run"
        self.add("b", "two", begun=True, priority="1", to="")
        self.assertEqual(self.queued(), ["two"])

    def test_two_take_turns_the_oldest_run_first(self):
        """Q049, v1: both active ones run, the one whose last run is oldest first; a third waits."""
        self.add("a", "one", begun=NOW - 100)
        self.add("b", "two", begun=NOW - 500)
        self.add("c", "three", priority="1")
        self.assertEqual(self.queued(), ["two", "one"])
        self.add("b", "two", begun=NOW - 10, to="")
        self.assertEqual(self.queued(), ["one", "two"])

    def test_keep_going_goes_first_and_takes_the_free_slot(self):
        """Q050: asked to be built whole goes first and takes the free slot, never past a full house; a finished one's
        wish is dropped."""
        self.add("a", "one", begun=True)
        self.add("b", "two")
        self.add("c", "three")
        state.want_keep_going(self.ctx, "three", True, NOW)
        self.says["one"] = work_runs.Wait("blocked", {"question": "Which?"})
        self.assertEqual(self.queued(), ["three"])
        self.add("d", "four", begun=True)
        self.assertEqual(self.queued(), ["four"])
        folder = self.add("e", "five", begun=True)
        files.write_text(folder / "PROGRESS.md", "# Progress\nState: DONE\n")
        state.want_keep_going(self.ctx, "five", True, NOW)
        self.queued()
        self.assertEqual(sorted(files.read_json(self.ctx.state / "keep_going.json", {})), ["three"])

    def test_the_stages_of_those_that_dont_wait(self):
        """`building` once begun, `setting_up` for the one that starts next, `queued` without a slot, `done`."""
        self.add("a", "one", begun=True)
        self.add("b", "two", priority="1")
        self.add("c", "three")
        folder = self.add("d", "four", begun=True)
        files.write_text(folder / "PROGRESS.md", "# Progress\nState: DONE\n")
        self.says["one"] = work_runs.Wait("failed_twice", {"what": "step 01"})
        self.assertEqual({k: s.name for k, s in self.things().items()},
                         {"a/one": "failed_twice", "b/two": "setting_up", "c/three": "queued", "d/four": "done"})
        self.says["one"] = None
        self.assertEqual({k: s.name for k, s in self.things().items()},
                         {"a/one": "building", "b/two": "queued", "c/three": "queued", "d/four": "done"})

    def test_no_parts_no_run(self):
        """With `PARTS` empty no run is planned at all."""
        self.add("a", "one")
        with mock.patch.object(build, "PARTS", []):
            self.assertEqual(build.FLOW.tasks(self.ctx, self.ctx.config, NOW), [])
            self.assertEqual([s.name for s in self.things().values()], ["queued"])


class WhatWaits(Base):
    def test_every_user_stage_has_its_sentence_and_link(self):
        """E14: each waiting stage fills its placeholders and names the work's tab."""
        values = {"blocked": {"question": "Which {one}?"}, "asks": {"what": "The plan", "question": "Q?", "advice": "A."},
                  "failed_twice": {"what": "step 01"}, "alert": {"what": "KeyError"}, "form_unchosen": {},
                  "guide_unapproved": {}, "to_try": {"path": "the report"}}
        self.assertEqual(sorted(values), sorted(n for n, k in build.FLOW.stages.items() if k.waits_for == "user"))
        self.add("a", "one")
        for name, given in values.items():
            self.says["one"] = work_runs.Wait(name, given, since=5.0)
            got = self.things()["a/one"]
            self.assertEqual((got.link, got.since), ("/app/a?tab=work#one", 5.0), name)
            self.assertIn("one it", got.ask, name)
            for value in given.values():
                self.assertIn(value, got.ask, name)
        self.assertEqual(registry.check([build.FLOW], ["build"], {}), [])

    def test_a_part_that_raises_is_said(self):
        """It is logged with the work's name, shown as an alert, and keeps its slot as a waiting one."""
        self.add("a", "bad", begun=True)
        self.says["bad"] = KeyError("x")
        with self.assertLogs("thinkerer", "WARNING") as logged:
            got = self.things()["a/bad"]
            self.assertEqual(dict(build.FLOW.active(self.ctx)), {"a/bad": "waiting"})
        self.assertIn("KeyError", got.ask)
        self.assertIn("a/bad", logged.output[0])

    def test_needs_you_and_status_show_them(self):
        """The waiting ones reach Needs you and STATUS.md."""
        self.add("a", "one")
        self.says["one"] = work_runs.Wait("form_unchosen")
        self.assertIn("build:a/one:form_unchosen", [n.key for n in needs.waiting(self.ctx, [build.FLOW])])
        self.assertIn("one it", "\n".join(needs.status_lines(self.ctx, [build.FLOW])))

    def test_the_hooks_hand_on_active_and_titles(self):
        """The queue gets who is active, a kept-warm start its title."""
        self.add("a", "one", begun=True)
        hooks = registry.hooks()
        self.assertEqual(dict(hooks.active(self.ctx)), {"a/one": "building"})
        self.assertEqual(dict(hooks.titles(self.ctx)), {"one.md": "one it", "one": "one it"})


class Private(Base):
    def setUp(self):
        super().setUp()
        apps.save_app(self.ctx, {"name": "quiet", "title": "Quiet Lab", "kind": "your_folder", "folder": None})
        files.write_text(self.root / "projects.toml", '[projects.quiet]\nprivacy = "strict"\n')
        self.ctx.projects = apps.read_projects(self.ctx)

    def of(self, app, stem):
        return work_runs.private(self.ctx, work_store.load_work(self.ctx, app, stem))

    def test_what_keeps_a_work_on_claude(self):
        """Safety: a strict app, rules that can't be read, a proposal or an attached file's note or name that names a
        strict app; a normal one stays as it is."""
        for app in ("plain", "words", "note", "name", "odd", "own"):
            folder = self.add(app, f"w-{app}")
            files.write_text(folder / "PROPOSAL.md", "# x\n" + ("Like Quiet Lab.\n" if app == "words" else "Ours.\n"))
        work = self.root / "projects"
        files.write_json(work / "note" / "work" / "w-note" / "attachments" / "index.json",
                         [{"name": "a.png", "kind": "file", "note": "from quiet"}])
        files.write_text(work / "name" / "work" / "w-name" / "attachments" / "Quiet Lab.png", "x")
        files.write_text(work / "odd" / "rules.json", "{")
        files.write_json(work / "own" / "rules.json", {"rules": {"privacy": "strict"}, "history": []})
        self.assertEqual({app: self.of(app, f"w-{app}") for app in ("plain", "words", "note", "name", "odd", "own")},
                         {"plain": False, "words": True, "note": True, "name": True, "odd": True, "own": True})


class Numbers(Base):
    def test_table_and_rows(self):
        """A value of the wrong shape counts as missing."""
        item = {"a": {"x": 1}, "b": [{"y": 1}, 2, None], "c": "no"}
        self.assertEqual((work_runs.table(item, "a"), work_runs.table(item, "b"), work_runs.table(item, "z")),
                         ({"x": 1}, {}, {}))
        self.assertEqual((work_runs.rows(item, "b"), work_runs.rows(item, "a"), work_runs.rows(item, "c")),
                         ([{"y": 1}], [], []))

    def test_tries(self):
        """A phase that has had its tries isn't planned again; in a settle this try counts already."""
        self.add("a", "one")
        work = work_store.load_work(self.ctx, "a", "one")
        task = Task("execute", "t", 1.0, app="a", work="one", phase="step", step=2)
        cfg = self.ctx.config
        self.assertEqual((work_runs.used_up(self.ctx, cfg, work, "step", 2), work_runs.last_try(self.ctx, cfg, task)),
                         (False, False))
        files.write_json(self.ctx.state / "attempts.json", {"execute:one:step:2": 1})
        self.assertEqual((work_runs.used_up(self.ctx, cfg, work, "step", 2), work_runs.last_try(self.ctx, cfg, task)),
                         (False, True))
        files.write_json(self.ctx.state / "attempts.json", {"execute:one:step:2": 2})
        self.assertTrue(work_runs.used_up(self.ctx, cfg, work, "step", 2))
        self.assertFalse(work_runs.used_up(self.ctx, cfg, work, "step", 3))

    def test_a_task(self):
        """Its title, cost, step and data are the build's and the phase's."""
        self.add("a", "one", begun=NOW - 7)
        found = work_runs.builds(self.ctx)[0]
        got = work_runs.task(self.ctx, self.ctx.config, found, "brief", "brief step 02", step=2, cost=4.5, extra="e")
        self.assertEqual((got.title, got.cost, got.step, got.data, got.last_at), ("one it: brief step 02", 4.5, 2,
                                                                                  {"extra": "e"}, NOW - 7))
        self.assertEqual(work_runs.task(self.ctx, self.ctx.config, found, "plan", "plan").cost,
                         float(self.ctx.config["costs"]["plan"]))


class Runs(Base):
    def setUp(self):
        super().setUp()
        self.folder = self.add("tuner", "a-tuner")
        self.task = build.FLOW.tasks(self.ctx, self.ctx.config, NOW)[0]

    def work(self):
        return work_runs.now(self.ctx, self.task)

    def test_the_code_folder_is_made_under_the_journals_lock(self):
        """The gate's exception for `code_folder` is taken away here: its last two writes hold the lock themselves."""
        self.assertNotIn("flows.approval.code_folder", journal_gate.UNDER_THE_LOCK)      # so the gate looks at it
        approval.code_folder(self.ctx, "tuner", "a-tuner")
        self.assertTrue((self.folder / "app" / ".git").is_dir())

    def test_without_commands(self):
        """A run without commands has no shell, no network; the folders to read join its deny rules."""
        other = self.root / "projects" / "tuner" / "looks"
        other.mkdir()
        got = work_runs.setup(self.ctx, self.task, may_write=("GUIDE.md",), map_ok=True, design=True, read=[other])
        self.assertEqual((got.tools, got.shell, got.ubuntu, got.network, got.env_file, got.emulator),
                         (["Read", "Glob", "Grep", "Write", "Edit"], False, False, {}, "", False))
        self.assertEqual((got.add_dirs, got.may_write, got.map_ok, got.design), ([other], ("GUIDE.md",), True, True))

    def test_commands_only_inside_ubuntu(self):
        """Safety: a shell only in Ubuntu's sandbox, and only when the rules give commands."""
        got = work_runs.setup(self.ctx, self.task, commands=True)
        self.assertEqual((got.tools[-1], got.shell), ("Edit", False))
        self.task.data["ubuntu"] = True
        got = work_runs.setup(self.ctx, self.task, commands=True)
        self.assertEqual((got.tools[-1], got.shell, got.ubuntu, got.env_file, got.emulator), ("Bash", True, True, "", False))
        self.assertEqual(got.network, rules.network(rules.effective(self.ctx, "tuner", "a-tuner")))
        self.assertIn("Bash(git push)", got.deny)
        files.write_json(self.root / "projects" / "tuner" / "rules.json", {"rules": {"commands": False}, "history": []})
        got = work_runs.setup(self.ctx, self.task, commands=True)
        self.assertEqual((got.tools[-1], got.shell, got.ubuntu), ("Edit", False, False))

    def test_the_last_look_lets_its_spec_through(self):
        """What `setup` gives passes `reads.guard`, with commands and without."""
        self.task.data["ubuntu"] = True
        for commands in (False, True):
            got = work_runs.setup(self.ctx, self.task, commands=commands)
            spec = phases.RunSpec(
                kind="execute", prompt="x", cwd=got.cwd, tools=got.tools, model="sonnet", effort=None,
                writable=[str(got.cwd / "PLAN.md")], wrap_up_writable=[], wrap_up_message="x", deny=got.deny,
                add_dirs=got.add_dirs, meta={"app": "tuner", "player": "claude"}, ubuntu=got.ubuntu, shell=got.shell,
                network=got.network)
            self.assertIsNone(reads.guard(self.ctx, spec))

    def test_an_android_app_gets_its_environment_and_emulator(self):
        """B003: the build environment of the chosen form, the emulator with it."""
        files.write_json(self.folder / "form.json", {"chosen": ["android"]})
        self.task.data["ubuntu"] = True
        got = work_runs.setup(self.ctx, self.task, commands=True)
        self.assertTrue(got.env_file.endswith("/.build-env/env.sh"))
        self.assertTrue(got.emulator)
        self.assertIn("localhost", got.network["allowedDomains"])
        said = work_runs.values(self.ctx, self.task, self.work())
        self.assertIn("emulator-ready", said["rules"])

    def test_what_cant_be_built_now_says_why(self):
        """NotNow, a CantStart: rules that can't be read, no code to start from, a work that is gone."""
        files.write_text(self.folder / "rules.json", "{")
        with self.assertRaises(work_runs.NotNow) as said:
            work_runs.setup(self.ctx, self.task)
        self.assertNotIn("rules.json", str(said.exception))
        (self.folder / "rules.json").unlink()
        files.write_json(self.folder / "item.json", {"id": "a-tuner", "app": "tuner", "kind": "repo"})
        with self.assertRaises(work_runs.NotNow) as said:
            work_runs.setup(self.ctx, self.task)
        self.assertEqual(str(said.exception), "tuner has no folder and no copy yet, so there is nothing to build on; "
                                              "put it in a folder first (its About page)")
        (self.folder / "item.json").unlink()
        with self.assertRaises(work_runs.NotNow):
            work_runs.now(self.ctx, self.task)

    def test_values(self):
        """The date, the work, the rules; what is kept from a run with commands is said; attachments when asked."""
        work_runs.setup(self.ctx, self.task)
        said = work_runs.values(self.ctx, self.task, self.work())
        self.assertEqual((said["slug"], said["workdir"], said["workdir_note"], said["attachments"]),
                         ("a-tuner", "app", " (a new app)", ""))
        self.assertIn("You have no shell", said["rules"])
        self.assertNotIn("kept", said["rules"].split("## ")[-1])
        files.write_json(self.folder / "attachments" / "index.json", [{"name": "a.png", "kind": "file", "note": "n"}])
        self.assertEqual(work_runs.values(self.ctx, self.task, self.work())["attachments"], "")
        self.assertIn("Draw from it.", work_runs.values(self.ctx, self.task, self.work(), attached="Draw from it.")["attachments"])
        self.task.data["ubuntu"] = True
        work_runs.setup(self.ctx, self.task, commands=True)
        said = work_runs.values(self.ctx, self.task, self.work())
        self.assertIn("Files this app's rules keep from you were left out of the folder.", said["rules"])
        self.assertNotIn("You have no shell", said["rules"])

    def test_values_of_a_copy(self):
        item = {"id": "a-tuner", "app": "tuner", "kind": "repo", "project": "tuner", "base_commit": "0123456789abcdef"}
        files.write_json(self.folder / "item.json", item)
        said = work_runs.values(self.ctx, self.task, self.work())
        self.assertEqual((said["workdir"], said["workdir_note"]),
                         ("repo", " (a copy of tuner at commit 0123456789, tracked files only)"))

    def test_who_wrote_it(self):
        """v1's record_written: the writer is kept and the old check goes."""
        files.write_json(self.folder / "item.json", {"id": "a-tuner", "app": "tuner", "written_by": {"brief-01": "claude"},
                                                     "checks": {"plan": {"by": "gemini"}, "brief-01": {"by": "gemini"}}})
        work_runs.written(self.ctx, self.work(), "plan", "gemini")
        item = self.work().item
        self.assertEqual(item["written_by"], {"brief-01": "claude", "plan": "gemini"})
        self.assertEqual(sorted(item["checks"]), ["brief-01"])


class TheEnd(Base):
    def setUp(self):
        super().setUp()
        self.folder = self.add("tuner", "a-tuner")
        self.task = build.FLOW.tasks(self.ctx, self.ctx.config, NOW)[0]
        self.task.player = "gemini"
        self.records = self.root / "projects"
        support.git("init", "-q", cwd=self.records)
        for name, value in (("user.name", "t"), ("user.email", "t@t")):
            support.git("config", name, value, cwd=self.records)
        files.write_text(self.folder / "PROGRESS.md", STEPS)

    def settle(self, stop="finished", take=lambda work: Settled(True), **kw):
        result = RunResult(run_id="r7", stop=stop, started=NOW, ended=NOW + 60)
        return work_runs.settle(self.ctx, self.task, result, "plan the steps", take, **kw)

    def committed(self):
        return sorted(support.git("show", "--name-only", "--format=", "HEAD", cwd=self.records).stdout.split())

    def test_it_commits_only_the_named_files(self):
        """What the phase names and what `take` kept, with the work's title; nothing else."""
        def take(work):
            files.write_text(work.dir / "PLAN.md", "plan")
            files.write_text(work.dir / "MAP.md", "map")
            files.write_text(work.dir / "OTHER.md", "other")
            return Settled(True, kept=(str(work.dir / "MAP.md"),))

        self.assertTrue(self.settle(take=take, written=("PLAN.md",)).ok)
        self.assertEqual(self.committed(), ["tuner/work/a-tuner/MAP.md", "tuner/work/a-tuner/PLAN.md"])
        self.assertEqual(support.git("log", "-1", "--format=%s", cwd=self.records).stdout.strip(),
                         "plan the steps: a-tuner it")
        self.assertNotIn("r7", files.read_text(self.folder / "PROGRESS.md"))

    def test_a_cut_run_leaves_a_note_and_commits_it(self):
        """B045: v1's note, in the commit."""
        self.assertFalse(self.settle("wrap-up: the quota", lambda work: Settled(False)).ok)
        self.assertIn("run r7 was stopped (wrap-up: the quota) during plan the steps. Check the files before continuing.",
                      files.read_text(self.folder / "PROGRESS.md"))
        self.assertEqual(self.committed(), ["tuner/work/a-tuner/PROGRESS.md"])

    def test_a_run_that_never_reached_the_model_leaves_no_note(self):
        """v1: it did nothing."""
        self.settle("error: the run never reached Claude (no internet)", lambda work: Settled(False))
        self.assertNotIn("r7", files.read_text(self.folder / "PROGRESS.md"))

    def test_both_locks_are_held_the_journals_first(self):
        held = []
        self.settle(take=lambda work: held.extend(p.name for p in (self.ctx.state / "locks").iterdir()) or Settled(True))
        self.assertEqual(sorted(held), ["journal.lock", "work-tuner-a-tuner.lock"])

    def test_no_lock_or_no_work(self):
        """Busy, or gone: nothing is written and `take` isn't called."""
        never = mock.Mock()
        with self.ctx.lock("journal"), mock.patch.object(work_runs.journal, "LOCK_TIMEOUT", 0.05):
            self.assertEqual(self.settle(take=never), Settled(False, registry.BUSY))
        (self.folder / "item.json").unlink()
        self.assertEqual(self.settle("wrap-up: x", never), Settled(False, "its work folder is gone"))
        never.assert_not_called()
        self.assertNotIn("r7", files.read_text(self.folder / "PROGRESS.md"))


if __name__ == "__main__":
    unittest.main()
