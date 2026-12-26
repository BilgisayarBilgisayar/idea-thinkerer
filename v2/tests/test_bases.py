"""Shared starts: engine\\bases.py (G3 brief, step 26). v1's `BaseConversationTests` (test_lab) and `base_usable`, rebuilt
on v2's work folders with a fake `run` (a function that returns a `RunResult`) and temporary transcript folders: nothing
real starts, and git is a fake function except in one test that makes its own temporary repository.

File times are real times (a brief's modification time, a base's `created`), so the tests that compare them use
`time.time()` for `now`, as the pass does for its decisions on a run's real life."""
import support  # noqa: F401

import dataclasses
import os
import threading
import time
import unittest
from pathlib import Path
from typing import Any

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import activity, bases, phases, wsl
from thinkerer.engine.decide import Task
from thinkerer.engine.phases import RunResult, RunSpec
from thinkerer.engine.usage import Reading, Window
from thinkerer.store import files, runs
from thinkerer.store import work as work_store

BRIEF = "02-04-brief.md"
PROGRESS = ("State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n- [ ] 03 c\n- [ ] 04 d\n- [ ] 05 e\n\n"
            "## Notes for the next run\n- none\n")
PLAN = "# Plan\n\n## Conventions\nsnake_case\n\n## Step 02: b\n- Goal: b\n"
DENY = ["Read(**/secret.txt)", "Bash(git push *)"]


def sid(n: int) -> str:
    return f"{n:08x}-0000-4000-8000-000000000000"


def done(progress: str, *steps: int) -> str:
    for n in steps:
        progress = progress.replace(f"- [ ] {n:02d}", f"- [x] {n:02d}")
    return progress


class Fixture(unittest.TestCase):
    def setUp(self) -> None:
        cm = support.temp_root()
        self.tmp = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        data = self.tmp / "data"
        data.mkdir()
        cfg = config.load(None, support.CODE)
        self.ctx = Context(data=data, code=support.CODE, config=cfg, settings={}, projects={}, clock=time.time)
        self.cfg = cfg
        self.roots = [self.tmp / "claude" / "projects"]
        self.dir = work_store.work_dir(self.ctx, "demo", "w1")
        (self.dir / "steps").mkdir(parents=True)
        (self.dir / "app").mkdir()
        work_store.save_item(self.dir, {"id": "w1", "app": "demo", "kind": "app", "proposal": "a.md"})
        files.write_text(self.dir / "PROGRESS.md", PROGRESS)
        files.write_text(self.dir / "PLAN.md", PLAN)
        brief = self.dir / "steps" / BRIEF
        files.write_text(brief, "# Brief: steps 02 to 04\n## Read first\n- app\\x.py\n")
        os.utime(brief, (time.time() - 600,) * 2)               # written by an earlier run
        self.specs: list[RunSpec] = []
        self.saved: set[str] = set()
        self.count = 0
        self.stop = "finished"
        self.model_id: str | None = None                        # the model that answers a base's run
        self.ping_session = sid(900)
        self.git_calls: list[list[str]] = []
        self.git_text: dict[str, str] = {"rev-parse": f"{'a' * 40}\n", "diff": ""}

    # -- fakes

    def save(self, session: str) -> None:
        """A transcript Claude Code would have saved for the session, in v2's own run folder."""
        folder = self.roots[0] / activity.transcript_folder(self.dir)
        folder.mkdir(parents=True, exist_ok=True)
        files.write_text(folder / f"{session}.jsonl", "{}\n")
        self.saved.add(session)

    def has(self, session: str) -> bool:
        return bool(activity.saved_transcripts(self.ctx, session, self.roots))

    def fake_run(self, spec: RunSpec) -> RunResult:
        self.specs.append(spec)
        self.count += 1
        end = time.time()
        run_id = f"20261220-{self.count:06d}-{spec.kind}"
        if spec.kind == "base":
            if self.stop == "finished":
                self.save(sid(self.count))
            return RunResult(run_id, self.stop, end - 10, end, exit_code=0, session_id=sid(self.count),
                             usage_before=10.0, usage_after=11.0, reply="ready", model_id=self.model_id)
        return RunResult(run_id, "finished", end - 1, end, exit_code=0, session_id=self.ping_session, reply="ok")

    def git(self, cwd: Path, args: Any) -> str | None:
        self.git_calls.append([str(cwd.name), *args])
        return self.git_text.get(args[0])

    # -- the work

    def load(self) -> work_store.Work:
        found = work_store.load_work(self.ctx, "demo", "w1")
        assert found is not None
        return found

    def item(self) -> dict[str, Any]:
        return work_store.load_item(self.dir) or {}

    def step_spec(self, **kw: Any) -> RunSpec:
        base: dict[str, Any] = dict(
            kind="execute", prompt="the step", cwd=self.dir, tools=["Read", "Glob", "Grep", "Write", "Edit"],
            model="sonnet", effort="high", writable=["app\\*", "steps\\*"], wrap_up_writable=["PROGRESS.md"],
            wrap_up_message="wrap up", deny=list(DENY), protected=[str(self.dir / "item.json")])
        base.update(kw)
        return RunSpec(**base)

    def task(self, step: int = 2, **kw: Any) -> Task:
        return Task("execute", f"A: step {step:02d}", 5.0, app="demo", work="w1", phase="step", step=step,
                    player="claude", **kw)

    def step_base(self, step: int = 2, spec: RunSpec | None = None, brief: str = BRIEF, **kw: Any) -> Any:
        return bases.step_base(self.ctx, self.task(step), self.load(), spec or self.step_spec(), brief, self.cfg,
                               run=self.fake_run, now=time.time(), git=self.git, roots=self.roots, **kw)

    def put_base(self, ago: float = 45 * 60, **kw: Any) -> dict[str, Any]:
        """A saved base last used `ago` seconds ago, whose transcript is there."""
        now = time.time()
        base: dict[str, Any] = {"id": sid(77), "brief": BRIEF, "model": "sonnet", "effort": "high", "commit": "a" * 40,
                                "created": now - 7200, "used": now - ago, "last_step": now - ago, "steps": [],
                                "pings": 0, "deny": list(DENY)}
        base.update(kw)
        work_store.update_item(self.ctx, "demo", "w1", {"base_session": base})
        self.save(sid(77))
        return base


class SharedStart(Fixture):
    def test_the_steps_of_a_group_start_as_copies_of_one_base(self) -> None:
        """R039: a run that reads the brief and its files, saves its session, writes nothing, with the step's model and
        effort and the PLAN.md conventions in its prompt; item.json keeps it as base_session; its record is titled for the group."""
        base, record = self.step_base()
        assert base is not None and record is not None
        (spec,) = self.specs
        self.assertEqual((spec.kind, spec.persist, spec.resume, spec.writable, spec.wrap_up_writable),
                         ("base", True, None, [], []))
        self.assertEqual((spec.model, spec.effort, spec.cwd), ("sonnet", "high", self.dir))
        self.assertIn(f"steps\\{BRIEF}", spec.prompt)
        self.assertIn("snake_case", spec.prompt)                   # PLAN.md's conventions come along
        self.assertIn("steps 02 to 04", spec.prompt)
        self.assertIn("run no commands", spec.prompt)              # the base itself only reads
        self.assertEqual(spec.meta["phase"], "base")
        self.assertEqual(self.item()["base_session"], base)
        self.assertEqual((base["id"], base["brief"], base["model"], base["effort"], base["steps"], base["pings"]),
                         (sid(1), BRIEF, "sonnet", "high", [], 0))
        self.assertEqual(base["commit"], "a" * 40)
        self.assertEqual(base["used"], base["last_step"])
        self.assertLess(base["created"], base["used"])
        self.assertNotIn("ubuntu", base)
        self.assertEqual(base["deny"], DENY)
        self.assertEqual((record.kind, record.cost_key, record.ok, record.title, record.phase),
                         ("base", "base", True, "A: shared start for steps 02-04", "base"))
        self.assertEqual((record.app, record.work, record.lane, record.model, record.effort),
                         ("demo", "w1", "main", "sonnet", "high"))
        self.assertTrue(runs.ID_RE.fullmatch(record.id))
        self.assertEqual(runs.cost_key(record.to_json()), "base")

    def test_the_base_follows_the_rules_a_step_has(self) -> None:
        """R046 (Windows side), silent question 14: the base has the step's deny and protected rules, so it reads only what its
        step may read; the given rules text replaces the default."""
        step = self.step_spec(protected=[str(self.dir / "item.json"), str(self.dir / "rules.json")], allow=["x"])
        self.step_base(spec=step, rules="THE STEP'S OWN RULES")
        (spec,) = self.specs
        self.assertEqual((spec.deny, spec.protected, spec.tools), (step.deny, step.protected, step.tools))
        self.assertIsNot(spec.deny, step.deny)                      # a copy: changing one leaves the other
        self.assertIn("THE STEP'S OWN RULES", spec.prompt)
        self.assertNotIn("Rules for every idle run", spec.prompt)

    def test_the_default_rules_are_the_rules_of_a_build_run(self) -> None:
        self.step_base()
        self.assertIn("Rules for every idle run", self.specs[0].prompt)

    def test_a_base_in_ubuntu_has_the_steps_tools_and_settings_but_no_shell(self) -> None:
        """R046: a step in Ubuntu gets commands (Bash, shell on); its base is made in Ubuntu too with the same tools, network
        and protected list but the shell off; base_session records ubuntu and network, and the next step copies it."""
        step = self.step_spec(ubuntu=True, shell=True, network=dict(wsl.NETWORK_OPEN),
                              tools=["Read", "Glob", "Grep", "Write", "Edit", "Bash"])
        base, _ = self.step_base(spec=step)
        (spec,) = self.specs
        self.assertEqual((spec.ubuntu, spec.shell, spec.network, spec.tools),
                         (True, False, wsl.NETWORK_OPEN, step.tools))
        self.assertIsNot(spec.network, step.network)
        self.assertEqual((base["ubuntu"], base["network"]), (True, wsl.NETWORK_OPEN))
        self.assertEqual(self.item()["base_session"]["network"], wsl.NETWORK_OPEN)
        again, record = self.step_base(step=3, spec=step)
        self.assertEqual((again["id"], record, len(self.specs)), (sid(1), None, 1))      # copied again, no new base

    def test_a_base_made_on_the_other_side_is_not_copied(self) -> None:
        """R047: it is dropped (its transcript too) and a new one is made where the step runs."""
        self.step_base()                                            # on Windows
        ubuntu = self.step_spec(ubuntu=True, shell=True, network=dict(wsl.NETWORK_OPEN))
        base, record = self.step_base(step=3, spec=ubuntu)
        self.assertFalse(self.has(sid(1)))
        self.assertEqual((len(self.specs), base["id"], self.specs[1].ubuntu), (2, sid(2), True))
        self.assertIsNotNone(record)

    def test_a_base_made_under_other_rules_is_made_again(self) -> None:
        self.step_base()
        base, _ = self.step_base(step=3, spec=self.step_spec(deny=[*DENY, "Read(old/**)"]))
        self.assertEqual((len(self.specs), base["id"], base["deny"][-1]), (2, sid(2), "Read(old/**)"))
        self.assertFalse(self.has(sid(1)))

    def test_strict_pressed_as_the_run_ends_drops_the_base(self) -> None:
        """X054: the switch looked for a shared start before this one was saved, so it is dropped here, transcript too."""
        rules = work_store.work_dir(self.ctx, "demo", "w1").parents[1] / "rules.json"
        for before, after, kept in ((None, "strict", False), ("normal", "strict", False), ("strict", "strict", True)):
            with self.subTest(before=before):
                self.specs.clear()
                files.write_json(rules, {"rules": {"privacy": before} if before else {}})

                def pressed(spec: RunSpec, after: str = after) -> RunResult:
                    result = self.fake_run(spec)
                    files.write_json(rules, {"rules": {"privacy": after}})
                    return result

                base, record = bases.step_base(self.ctx, self.task(2), self.load(), self.step_spec(), BRIEF, self.cfg,
                                               run=pressed, now=time.time(), git=self.git, roots=self.roots)
                self.assertEqual((base is not None, "base_session" in self.item(), self.has(sid(self.count))), (kept,) * 3)
                self.assertEqual((record.stop, record.ok, "became strict" in record.note), ("finished", kept, not kept))

    def test_strict_in_any_way_drops_the_base(self) -> None:
        """Fix check NF4: by another work's rules, or because projects.toml, which may say it, can't be read any more."""
        projects = self.ctx.data / "projects.toml"
        ways = {"another work": (work_store.work_dir(self.ctx, "demo", "w2") / "rules.json", '{"rules": {"privacy": "strict"}}'),
                "its rules can't be read": (self.dir / "rules.json", "{"), "projects.toml can't be read": (projects, "[projects")}
        for name, (path, said) in ways.items():
            with self.subTest(name):
                self.specs.clear()
                files.write_text(projects, "[projects.demo]\n")

                def pressed(spec: RunSpec, path: Path = path, said: str = said) -> RunResult:
                    result = self.fake_run(spec)
                    files.write_text(path, said)
                    return result

                base, record = bases.step_base(self.ctx, self.task(2), self.load(), self.step_spec(), BRIEF, self.cfg,
                                               run=pressed, now=time.time(), git=self.git, roots=self.roots)
                self.assertEqual((base, "base_session" in self.item(), self.has(sid(self.count))), (None, False, False))
                self.assertIs(record.ok, False)
                files.unlink(path)

    def test_later_steps_copy_the_same_base(self) -> None:
        """R044: the saved base is reused while its cache lives, with no new run and no record."""
        first, _ = self.step_base()
        again, record = self.step_base(step=3)
        self.assertEqual((again, record, len(self.specs)), (first, None, 1))

    def test_a_base_is_reused_only_for_its_model_effort_and_brief(self) -> None:
        self.step_base()
        self.step_base(step=3, spec=self.step_spec(model="opus"))
        self.assertEqual(len(self.specs), 2)
        self.step_base(step=4, spec=self.step_spec(model="opus", effort="xhigh"))
        self.assertEqual(len(self.specs), 3)

    def answered(self, model_id: str, ubuntu: bool = False) -> None:
        """A run that asked for sonnet and was answered by this model, as `runs.json` keeps it."""
        n = len(runs.load(self.ctx)) + 1
        runs.append(self.ctx, runs.record(id=f"20261221-{n:06d}-execute", kind="execute", title="t", cost_key="step",
                                          lane="main", ok=True, stop="finished", started=1.0, ended=2.0, model="sonnet",
                                          model_id=model_id, ubuntu=ubuntu))

    def test_a_base_is_its_models_and_a_newer_model_makes_its_own(self) -> None:
        """E67, RECIPE 19.4: item.json keeps the model that made the base; once another one answers to the step's model
        name, the cache is of no use to it: the base is dropped and made again."""
        self.model_id = "claude-sonnet-9-1"
        base, _ = self.step_base()
        self.assertEqual((base["model_id"], self.item()["base_session"]["model_id"]), ("claude-sonnet-9-1",) * 2)
        self.answered("claude-sonnet-9-1")
        self.step_base(step=3)
        self.assertEqual(len(self.specs), 1)
        self.answered("claude-sonnet-9-2")
        self.model_id = "claude-sonnet-9-2"
        base, _ = self.step_base(step=3)
        self.assertEqual((len(self.specs), base["id"], base["model_id"]), (2, sid(2), "claude-sonnet-9-2"))
        self.assertFalse(self.has(sid(1)))
        self.model_id = None                                        # a run that names no model says none in its base
        self.answered("claude-sonnet-9-3")
        self.assertNotIn("model_id", self.step_base(step=4)[0])

    def test_the_other_sides_model_does_not_end_a_base(self) -> None:
        """E67: Windows and Ubuntu have a Claude Code each, and one of them may be older: a run on the other side says
        nothing about this side's cache, so no step makes the base again and again."""
        for ubuntu in (True, False):
            with self.subTest(ubuntu=ubuntu):
                spec = self.step_spec(ubuntu=ubuntu, network=dict(wsl.NETWORK_OPEN) if ubuntu else {})
                mine, theirs = ("claude-sonnet-9-1", "claude-sonnet-9-2") if ubuntu else ("claude-sonnet-9-2", "claude-sonnet-9-1")
                self.model_id = mine
                self.step_base(spec=spec)
                made = len(self.specs)
                self.answered(mine, ubuntu)
                self.answered(theirs, not ubuntu)
                self.step_base(step=3, spec=spec)
                self.assertEqual(len(self.specs), made)
                self.answered("claude-sonnet-9-3", ubuntu)
                self.step_base(step=3, spec=spec)
                self.assertEqual(len(self.specs), made + 1)

    def test_an_unused_base_is_rebuilt(self) -> None:
        """R044: unused for base_idle_minutes, its cache is gone: dropped and made again."""
        self.put_base(ago=56 * 60)
        base, record = self.step_base()
        self.assertEqual((base["id"], len(self.specs)), (sid(1), 1))
        self.assertIsNotNone(record)
        self.assertFalse(self.has(sid(77)))

    def test_a_base_older_than_its_brief_is_rebuilt(self) -> None:
        self.put_base(ago=60, created=time.time() - 1200)           # the brief was written 600 s ago
        base, _ = self.step_base()
        self.assertEqual(base["id"], sid(1))

    def test_a_base_whose_transcript_is_gone_is_rebuilt(self) -> None:
        self.put_base(ago=60, created=time.time() - 300)
        for path in activity.saved_transcripts(self.ctx, sid(77), self.roots):
            path.unlink()
        base, _ = self.step_base()
        self.assertEqual(base["id"], sid(1))

    def test_one_step_left_needs_no_base(self) -> None:
        """R045"""
        files.write_text(self.dir / "PROGRESS.md", done(PROGRESS, 2, 3))
        self.assertEqual(self.step_base(step=4), (None, None))
        self.assertEqual(self.specs, [])

    def test_a_saved_base_is_still_copied_for_the_last_step(self) -> None:
        """v1's order: the saved base is looked at first; settling drops it after the last step."""
        self.put_base(ago=60, created=time.time() - 300)
        files.write_text(self.dir / "PROGRESS.md", done(PROGRESS, 2, 3))
        base, record = self.step_base(step=4)
        self.assertEqual((base["id"], record, self.specs), (sid(77), None, []))

    def test_a_base_cut_short_waits_for_the_next_pass(self) -> None:
        """R043: the step doesn't run (None base, the record says why), nothing is saved, the transcript goes."""
        self.stop = "wrap-up: you started using Claude Code"
        base, record = self.step_base()
        assert record is not None
        self.assertIsNone(base)
        self.assertFalse(record.ok)
        self.assertTrue(record.stop.startswith("wrap-up"))
        self.assertEqual(record.note, "cut short; the step waits for the next pass")
        self.assertEqual(record.title, "A: shared start for steps 02-04")
        self.assertNotIn("base_session", self.item())

    def test_a_base_that_saved_no_conversation_lets_the_step_run_without_one(self) -> None:
        self.stop = "finished"
        saved = self.save
        self.save = lambda session: None          # type: ignore[method-assign]
        try:
            base, record = self.step_base()
        finally:
            self.save = saved                      # type: ignore[method-assign]
        assert record is not None
        self.assertIsNone(base)
        self.assertTrue(record.stop.startswith("finished"))
        self.assertEqual(record.note, "no base conversation saved; the step runs without one")
        self.assertNotIn("base_session", self.item())

    def test_only_claude_steps_get_a_shared_start(self) -> None:
        for player in ("gemini", "agy_claude", "skip"):
            task = dataclasses.replace(self.task(), player=player)
            got = bases.step_base(self.ctx, task, self.load(), self.step_spec(), BRIEF, self.cfg, run=self.fake_run,
                                  now=time.time(), git=self.git, roots=self.roots)
            self.assertEqual(got, (None, None), player)
        self.assertEqual(self.specs, [])

    def test_the_setting_can_turn_it_off(self) -> None:
        self.cfg["runs"]["base_conversation"] = False
        self.assertEqual(self.step_base(), (None, None))
        self.assertEqual(self.specs, [])

    def test_a_brief_that_is_not_a_brief_file_gets_no_base(self) -> None:
        """Silent question 2: only a plain brief name; never a path, nor a name with a newline."""
        for name in ("..\\02-04-brief.md", "02-04-brief.md\n", "x.md", "02-04-brief.md/..", "03-brief.md"):
            self.assertEqual(self.step_base(brief=name), (None, None), name)
        self.assertEqual(self.specs, [])

    def test_a_broken_base_session_is_dropped(self) -> None:
        """Silent question 1: not a dict, no id, a used time that isn't a finite number: dropped, and a new base is made."""
        for bad in ("text", ["x"], 5, {"brief": BRIEF, "model": "sonnet"}, {"id": "../../x", "brief": BRIEF,
                    "model": "sonnet", "used": time.time()}, {"id": sid(5), "brief": BRIEF, "model": "sonnet",
                                                              "used": float("nan")}):
            work_store.update_item(self.ctx, "demo", "w1", {"base_session": bad})
            self.specs.clear()
            base, _ = self.step_base()
            self.assertEqual((len(self.specs), base["id"] if base else None), (1, sid(self.count)), bad)
            work_store.update_item(self.ctx, "demo", "w1", {}, drop=["base_session"])

    def test_the_base_of_a_copy_of_a_project_names_it(self) -> None:
        work_store.update_item(self.ctx, "demo", "w1", {"kind": "repo", "project": "piano", "base_commit": "b" * 40})
        (self.dir / "repo").mkdir()
        self.step_base()
        self.assertIn("a copy of piano at commit " + "b" * 10, self.specs[0].prompt)
        self.assertEqual(self.git_calls[0], ["repo", "rev-parse", "HEAD"])

    def test_a_base_without_git_still_works(self) -> None:
        self.git_text["rev-parse"] = ""
        base, _ = self.step_base()
        self.assertEqual(base["commit"], "")
        self.assertEqual(bases.fork_changes(self.load(), base, git=self.git), bases.NO_CHANGES)


class Usable(unittest.TestCase):
    def test_the_idle_limit_is_exclusive_and_in_minutes(self) -> None:
        """R044"""
        base = {"id": sid(1), "brief": BRIEF, "model": "m", "effort": None, "created": 100.0, "used": 1000.0}
        self.assertTrue(bases.base_usable(base, BRIEF, "m", None, 1000 + 54 * 60, 55))
        self.assertFalse(bases.base_usable(base, BRIEF, "m", None, 1000 + 55 * 60, 55))
        self.assertFalse(bases.base_usable(base, BRIEF, "m", "high", 1000.0, 55))        # effort None versus high
        self.assertFalse(bases.base_usable(base, BRIEF, "m", None, 1000.0, 55, brief_changed=200.0))
        self.assertTrue(bases.base_usable(base, BRIEF, "m", None, 1000.0, 55, brief_changed=100.0))

    def test_numbers_that_are_not_times_make_it_unusable(self) -> None:
        """Silent question 1 (RECIPE 8.1): NaN, infinity, a bool or far out of range."""
        for used in (float("inf"), float("-inf"), True, 0, -5, 1e30, None):
            base = {"id": sid(1), "brief": BRIEF, "model": "m", "used": used}
            self.assertFalse(bases.base_usable(base, BRIEF, "m", None, 1000.0, 55), used)
        base = {"id": sid(1), "brief": BRIEF, "model": "m", "used": 1000.0, "created": float("nan")}
        self.assertFalse(bases.base_usable(base, BRIEF, "m", None, 1000.0, 55, brief_changed=5.0))   # created counts as 0

    def test_a_whole_number_too_big_for_a_float_is_not_a_time(self) -> None:
        """R044 (G3 check S10, RECIPE 8.1): a `used` of 10**400 in item.json makes the base unusable and a `created` of
        10**400 counts as no time, never an OverflowError."""
        base = {"id": sid(1), "brief": BRIEF, "model": "m", "used": 10 ** 400}
        self.assertFalse(bases.well_formed(base))
        self.assertFalse(bases.base_usable(base, BRIEF, "m", None, 1000.0, 55))
        base = {"id": sid(1), "brief": BRIEF, "model": "m", "used": 1000.0, "created": 10 ** 400}
        self.assertFalse(bases.base_usable(base, BRIEF, "m", None, 1000.0, 55, brief_changed=5.0))
        self.assertTrue(bases.base_usable(base, BRIEF, "m", None, 1000.0, 55))

    def test_an_id_that_is_not_a_session_id_is_not_usable(self) -> None:
        """Silent question 2: the id ends up in a path."""
        for ident in ("../x", "base-1", "", "..", "a/b/c/d/e/f/g/h", sid(1) + "\n"):
            base = {"id": ident, "brief": BRIEF, "model": "m", "used": 1000.0}
            self.assertFalse(bases.base_usable(base, BRIEF, "m", None, 1000.0, 55), ident)


class Settle(Fixture):
    def test_the_group_s_last_step_drops_the_base(self) -> None:
        """R041: after the last step the base's transcript is dropped and base_session removed."""
        base = self.put_base(ago=60)
        files.write_text(self.dir / "PROGRESS.md", done(PROGRESS, 2, 3, 4))
        result = RunResult("20261220-100000-step", "finished", time.time() - 3, time.time(), session_id=sid(5))
        bases.settle_base(self.ctx, self.load(), base, result, False, roots=self.roots)
        self.assertNotIn("base_session", self.item())
        self.assertFalse(self.has(sid(77)))

    def test_a_step_that_leaves_more_renews_the_base(self) -> None:
        """R041: its cache was just used: used and last_step are the step's end, and its run is listed once, however often
        it is settled (silent question 4)."""
        base = self.put_base(ago=60)
        files.write_text(self.dir / "PROGRESS.md", done(PROGRESS, 2))
        result = RunResult("20261220-100000-step", "finished", time.time() - 3, time.time(), session_id=sid(5))
        for _ in range(2):
            bases.settle_base(self.ctx, self.load(), dict(self.item()["base_session"]), result, False, roots=self.roots)
        kept = self.item()["base_session"]
        self.assertEqual((kept["used"], kept["last_step"], kept["steps"]), (result.ended, result.ended, [result.run_id]))
        self.assertEqual((kept["id"], kept["created"], kept["pings"]), (sid(77), base["created"], 0))
        self.assertTrue(self.has(sid(77)))
        more = RunResult("20261220-100100-step", "finished", time.time() - 3, time.time() + 1, session_id=sid(6))
        bases.settle_base(self.ctx, self.load(), dict(kept), more, False, roots=self.roots)
        self.assertEqual(self.item()["base_session"]["steps"], [result.run_id, more.run_id])

    def test_a_copy_that_failed_drops_the_base(self) -> None:
        """The base couldn't be copied: not the step's fault, so the base goes and the next step makes a new one."""
        base = self.put_base(ago=60)
        result = RunResult("20261220-100000-step", "finished", time.time() - 3, time.time())
        bases.settle_base(self.ctx, self.load(), base, result, True, roots=self.roots)
        self.assertNotIn("base_session", self.item())
        self.assertFalse(self.has(sid(77)))

    def test_a_base_with_no_brief_is_dropped(self) -> None:
        result = RunResult("20261220-100000-step", "finished", time.time() - 3, time.time())
        bases.settle_base(self.ctx, self.load(), {"id": sid(77)}, result, False, roots=self.roots)
        self.assertNotIn("base_session", self.item())

    def test_item_json_keeps_its_other_keys(self) -> None:
        work_store.update_item(self.ctx, "demo", "w1", {"builders": ["claude"]})
        base = self.put_base(ago=60)
        files.write_text(self.dir / "PROGRESS.md", done(PROGRESS, 2))
        bases.settle_base(self.ctx, self.load(), base, RunResult("20261220-100000-step", "finished", 5.0, time.time()), True,
                          roots=self.roots)
        self.assertEqual(self.item()["builders"], ["claude"])

    def test_settling_from_threads_loses_nothing(self) -> None:
        """Silent question 5: item.json goes through update_item's lock."""
        base = self.put_base(ago=60)
        files.write_text(self.dir / "PROGRESS.md", done(PROGRESS, 2))

        def settle(n: int) -> None:
            result = RunResult(f"20261220-1000{n:02d}-step", "finished", time.time() - 3, time.time())
            bases.settle_base(self.ctx, self.load(), dict(base), result, False, roots=self.roots)
            work_store.update_item(self.ctx, "demo", "w1", {f"k{n}": True})

        threads = [threading.Thread(target=settle, args=(n,)) for n in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        item = self.item()
        self.assertTrue(all(item.get(f"k{n}") for n in range(4)))
        self.assertIn("base_session", item)


class Forks(Fixture):
    def test_nothing_changed(self) -> None:
        """R040"""
        base, _ = self.step_base()
        self.assertEqual(bases.fork_changes(self.load(), base, git=self.git), "Nothing has changed since then.")
        self.assertEqual(self.git_calls[-1], ["app", "diff", "--name-only", "a" * 40, "HEAD"])

    def test_reports_and_files_since_the_base(self) -> None:
        """R040: the reports written and the files changed since, from the work folder."""
        base, _ = self.step_base()
        report = self.dir / "steps" / "02-report.md"
        files.write_text(report, "r")
        os.utime(report, (time.time() + 5,) * 2)
        old = self.dir / "steps" / "01-report.md"
        files.write_text(old, "r")
        os.utime(old, (time.time() - 5000,) * 2)
        self.git_text["diff"] = "src/x.py\nREADME.md\n\n"
        text = bases.fork_changes(self.load(), base, git=self.git)
        self.assertIn("`steps\\02-report.md`", text)
        self.assertNotIn("01-report", text)
        self.assertIn("`app\\src\\x.py`, `app\\README.md`.", text)
        self.assertTrue(text.startswith("Steps were done since then: read their reports first ("))

    def test_a_long_list_is_cut(self) -> None:
        base, _ = self.step_base()
        self.git_text["diff"] = "\n".join(f"f{i}.py" for i in range(45))
        text = bases.fork_changes(self.load(), base, git=self.git)
        self.assertIn("`app\\f39.py`, and 5 more (see the reports).", text)
        self.assertNotIn("f40.py", text)

    def test_a_name_cannot_close_the_backticks(self) -> None:
        """Silent question 2: file names come from git into a prompt."""
        base, _ = self.step_base()
        self.git_text["diff"] = "a`b.py\n"
        self.assertIn("`app\\a'b.py`", bases.fork_changes(self.load(), base, git=self.git))

    def test_a_commit_that_is_not_a_commit_is_not_given_to_git(self) -> None:
        """Silent question 2: base_session comes from a file; a commit like `--output=x` must not become an option."""
        base, _ = self.step_base()
        for commit in ("--output=x", "", None, 5, "HEAD~1", "a" * 65):
            self.git_calls.clear()
            self.assertEqual(bases.fork_changes(self.load(), {**base, "commit": commit}, git=self.git), bases.NO_CHANGES)
            self.assertEqual(self.git_calls, [], commit)

    def test_git_failing_means_no_files(self) -> None:
        base, _ = self.step_base()
        self.git_text.pop("diff")
        self.assertEqual(bases.fork_changes(self.load(), base, git=self.git), bases.NO_CHANGES)

    def test_a_missing_folder_is_not_an_error(self) -> None:
        self.assertIsNone(bases.git_output(self.tmp / "nowhere", ["status"]))

    def test_the_real_git(self) -> None:
        """The default git runs in the code folder: a file changed after the base's commit is listed."""
        code = self.dir / "app"
        done_ = support.git("init", "-q", cwd=code)
        if done_ is None or done_.returncode != 0:
            self.skipTest("git isn't installed here, so the real git isn't tried")
        ident = ["-c", "user.name=t", "-c", "user.email=nobody", "-c", "commit.gpgsign=false"]
        files.write_text(code / "x.py", "x = 1\n")
        support.git("add", "-A", cwd=code)
        support.git(*ident, "commit", "-q", "-m", "one", cwd=code)
        head = bases.git_output(code, ["rev-parse", "HEAD"])
        assert head is not None
        base = {"id": sid(1), "brief": BRIEF, "model": "m", "created": time.time() + 100, "commit": head.strip()}
        self.assertEqual(bases.fork_changes(self.load(), base), bases.NO_CHANGES)
        files.write_text(code / "y.py", "y = 2\n")
        support.git("add", "-A", cwd=code)
        support.git(*ident, "commit", "-q", "-m", "two", cwd=code)
        self.assertIn("`app\\y.py`", bases.fork_changes(self.load(), base))


class Context_(unittest.TestCase):
    def test_what_a_brief_needs_from_the_plan_and_progress(self) -> None:
        """Model: v1's brief_context: the conventions, the shared design, the steps' own outline, all steps, the notes."""
        with support.temp_root() as tmp:
            files.write_text(tmp / "PLAN.md", PLAN + "\n## Step 05: e\n- Goal: e\n\n## Shared design\nround\n")
            files.write_text(tmp / "PROGRESS.md", PROGRESS)
            text = bases.brief_context(tmp, 2, 4)
            self.assertIn("### From PLAN.md: Conventions", text)
            self.assertIn("### From PLAN.md: Step 02: b", text)
            self.assertIn("### From PLAN.md: Shared design", text)
            self.assertNotIn("Step 05", text.split("### All steps")[0])
            self.assertIn("- [x] 01 a", text)
            self.assertIn("### From PROGRESS.md: Notes for the next run", text)
            self.assertEqual(bases.brief_context(tmp / "nowhere", 2, 4),
                             "(PLAN.md and PROGRESS.md are missing; read the files in this folder.)")


def reading(five: float = 30.0, resets_in: float = 3600.0, week: float = 50.0) -> Reading:
    now = time.time()
    return Reading(Window(five, now + resets_in), Window(week, now + 86400), now)


class KeepWarm(Fixture):
    def warm(self, rd: Reading | None | str = "default", **kw: Any) -> list[runs.RunRecord]:
        chosen = reading() if rd == "default" else rd
        assert not isinstance(chosen, str)
        return bases.keep_warm(self.ctx, self.cfg, chosen, run=self.fake_run, now=time.time(),
                               titles=kw.pop("titles", {"a.md": "A"}), roots=self.roots, **kw)

    def test_a_waiting_base_is_kept_warm_before_its_cache_expires(self) -> None:
        """R048: a copy that only replies ok (no writes, same model and effort), titled for the group, cost key warm; it
        counts pings and renews used but not last_step."""
        before = self.put_base(ago=45 * 60)
        (record,) = self.warm()
        (spec,) = self.specs
        self.assertEqual((spec.kind, spec.resume, spec.writable, spec.model, spec.effort, spec.prompt),
                         ("warm", sid(77), [], "sonnet", "high", bases.WARM_PROMPT))
        self.assertEqual((spec.ubuntu, spec.shell, spec.persist, spec.tools), (False, False, False,
                                                                                  ["Read", "Glob", "Grep", "Write", "Edit"]))
        self.assertEqual(spec.deny, DENY)
        self.assertEqual(record.title, "A: keep the shared start for steps 02-04 warm")
        self.assertEqual((record.kind, record.cost_key, record.ok, record.phase), ("warm", "warm", True, "warm"))
        self.assertEqual(runs.cost_key(record.to_json()), "warm")
        kept = self.item()["base_session"]
        self.assertEqual(kept["pings"], 1)
        self.assertGreater(kept["used"], before["used"])
        self.assertEqual(kept["last_step"], before["last_step"])
        self.assertTrue(self.has(sid(77)))

    def test_a_ping_that_cannot_be_set_up_is_not_sent(self) -> None:
        """S003: a CantStart around a keep-warm ping is caught, so it doesn't stop the other works' pings; the start stays."""
        before = self.put_base(ago=45 * 60)

        def cannot(spec: RunSpec) -> RunResult:
            raise phases.CantStart("no emulator")

        self.assertEqual(bases.keep_warm(self.ctx, self.cfg, reading(), run=cannot, now=time.time(), titles={},
                                         roots=self.roots), [])
        self.assertEqual(self.item()["base_session"], before)

    def test_a_base_runs_without_the_emulator(self) -> None:
        """S003: the shared start of a step that wants the Android emulator runs without it."""
        self.step_base(spec=self.step_spec(emulator=True))
        self.assertEqual([spec.emulator for spec in self.specs], [False])

    def test_a_refused_ping_is_not_sent_and_the_start_stays(self) -> None:
        """X024: the check before every run is asked of a ping too (step 39)."""
        before = self.put_base(ago=45 * 60)
        self.assertEqual(self.warm(check=lambda spec: "no"), [])
        self.assertEqual(self.specs, [])
        self.assertEqual(self.item()["base_session"], before)

    def test_no_ping_when_not_needed_or_not_allowed(self) -> None:
        """Q064: not when the next pass is in time, nor when the cache is gone, outside an active window, at the wrap-up
        level, or more than base_keep_warm_hours after the last step."""
        self.put_base(ago=20 * 60)
        self.assertEqual(self.warm(), [])                           # the next pass is still in time
        self.put_base(ago=58 * 60)
        self.assertEqual(self.warm(), [])                           # too late: the cache is gone
        self.put_base(ago=45 * 60)
        self.assertEqual(self.warm(reading(resets_in=-60)), [])      # no 5-hour window: never open one
        self.assertEqual(self.warm(reading(resets_in=200)), [])      # it resets in under five minutes
        self.assertEqual(self.warm(reading(five=90.0)), [])          # at the wrap-up level
        self.assertEqual(self.warm(reading(week=99.0)), [])          # at the weekly ceiling
        self.assertEqual(self.warm(None), [])                        # no reading
        self.put_base(ago=45 * 60, last_step=time.time() - 5 * 3600)
        self.assertEqual(self.warm(), [])                           # waiting too long
        self.assertEqual(self.specs, [])
        self.assertIn("base_session", self.item())                  # none of these drops it

    def test_the_limits_are_exact(self) -> None:
        """Silent question 3: 35 minutes is in, 55 is out (unused for less than base_idle_minutes); the idle time is
        base_idle_minutes, in minutes."""
        self.put_base(ago=35 * 60 + 1)
        self.assertEqual(len(self.warm()), 1)
        self.put_base(ago=55 * 60 - 1)
        self.assertEqual(len(self.warm()), 1)
        self.put_base(ago=55 * 60)
        self.assertEqual(len(self.warm()), 0)

    def test_the_setting_can_turn_it_off(self) -> None:
        self.put_base(ago=45 * 60)
        self.cfg["runs"]["base_conversation"] = False
        self.assertEqual(self.warm(), [])

    def test_a_ping_that_cannot_start_drops_the_base(self) -> None:
        """R049"""
        self.put_base(ago=45 * 60)
        self.ping_session = ""
        (record,) = self.warm()
        self.assertFalse(record.ok)
        self.assertEqual(record.note, "the shared start couldn't be copied; it will be rebuilt")
        self.assertNotIn("base_session", self.item())
        self.assertFalse(self.has(sid(77)))

    def test_a_group_with_no_steps_left_or_not_active_is_left_alone(self) -> None:
        self.put_base(ago=45 * 60)
        files.write_text(self.dir / "PROGRESS.md", done(PROGRESS, 2, 3, 4))
        self.assertEqual(self.warm(), [])
        files.write_text(self.dir / "PROGRESS.md", PROGRESS.replace("ACTIVE", "BLOCKED"))
        self.assertEqual(self.warm(), [])
        (self.dir / "PROGRESS.md").unlink()
        self.assertEqual(self.warm(), [])
        self.assertEqual(self.specs, [])

    def test_a_base_made_in_ubuntu_is_kept_warm_there_with_its_settings(self) -> None:
        """R050: Ubuntu's side, its network and deny rules, Bash among the tools, the shell off."""
        net = {"allowedDomains": ["pypi.org"], "strictAllowlist": True}
        self.put_base(ago=45 * 60, ubuntu=True, network=net, deny=["Bash(git push *)"])
        self.warm(settings_of=lambda ctx, work: (True, dict(net), ["Bash(git push *)"]))
        (spec,) = self.specs
        self.assertEqual((spec.ubuntu, spec.shell, spec.network, spec.deny), (True, False, net, ["Bash(git push *)"]))
        self.assertIn("Bash", spec.tools)

    def test_a_base_made_before_the_rules_changed_is_dropped_not_kept_warm(self) -> None:
        """R050: it may hold what the new rules forbid, such as a file the work may no longer read."""
        self.put_base(ago=45 * 60, deny=list(DENY))
        self.assertEqual(self.warm(settings_of=lambda ctx, work: (False, {}, [*DENY, "Read(old/**)"])), [])
        self.assertEqual(self.specs, [])
        self.assertNotIn("base_session", self.item())
        self.assertFalse(self.has(sid(77)))

    def test_commands_turned_off_drops_an_ubuntu_base(self) -> None:
        self.put_base(ago=45 * 60, ubuntu=True, network={}, deny=[])
        self.assertEqual(self.warm(settings_of=lambda ctx, work: (False, {}, [])), [])
        self.assertNotIn("base_session", self.item())

    def test_unchanged_rules_keep_it(self) -> None:
        self.put_base(ago=45 * 60, deny=list(DENY))
        got = self.warm(settings_of=lambda ctx, work: (False, {"ignored": 1}, list(DENY)))
        self.assertEqual(len(got), 1)          # a Windows base has no network to compare

    def test_a_broken_base_is_dropped(self) -> None:
        """Silent question 1."""
        for bad in ("text", {"brief": BRIEF}, {"id": sid(1), "brief": BRIEF, "model": "m", "used": float("inf")}):
            work_store.update_item(self.ctx, "demo", "w1", {"base_session": bad})
            self.assertEqual(self.warm(), [])
            self.assertNotIn("base_session", self.item(), bad)

    def test_the_title_comes_from_the_proposal_then_the_work_then_the_app(self) -> None:
        self.put_base(ago=45 * 60)
        (a,) = self.warm(titles={"a.md": "Proposal title", "w1": "Work title"})
        self.assertTrue(a.title.startswith("Proposal title: "))
        self.put_base(ago=45 * 60)
        (b,) = self.warm(titles={"w1": "Work title", "demo": "App"})
        self.assertTrue(b.title.startswith("Work title: "))
        self.put_base(ago=45 * 60)
        (c,) = self.warm(titles={"demo": "App"})
        self.assertTrue(c.title.startswith("App: "))
        self.put_base(ago=45 * 60)
        (d,) = self.warm(titles={})
        self.assertTrue(d.title.startswith("w1: "))

    def test_every_work_with_a_base_is_looked_at(self) -> None:
        self.put_base(ago=45 * 60)
        other = work_store.work_dir(self.ctx, "other", "w2")
        other.mkdir(parents=True)
        work_store.save_item(other, {"id": "w2", "app": "other", "kind": "app"})
        self.assertEqual(len(self.warm()), 1)

    def test_a_reading_from_before_the_reset_counts_as_no_window(self) -> None:
        self.put_base(ago=45 * 60)
        now = time.time()
        stale = Reading(Window(30.0, now - 10), Window(50.0, now + 86400), now - 7200)
        self.assertEqual(self.warm(stale), [])


class Pieces(unittest.TestCase):
    def test_the_ping(self) -> None:
        """R048: v1's words."""
        self.assertEqual(bases.WARM_PROMPT, "Reply with just the word ok. Don't read or write anything.")
        self.assertEqual(bases.BASE_WRAP_UP, "Quota wrap-up: stop now and reply with just the word stopped.")
        self.assertEqual(bases.WARM_WRAP_UP, "Stop now.")

    def test_same_settings_treats_missing_and_empty_alike(self) -> None:
        """R047: a Windows base has no network or deny keys."""
        self.assertTrue(bases.same_settings({}, False, None, []))
        self.assertTrue(bases.same_settings({"network": None, "deny": None}, False, {}, []))
        self.assertFalse(bases.same_settings({}, True, {}, []))
        self.assertFalse(bases.same_settings({"deny": ["a"]}, False, {}, ["b"]))
        self.assertFalse(bases.same_settings({"deny": ["a", "b"]}, False, {}, ["b", "a"]))      # the order is part of it


class Dropped(Fixture):
    """G5 step 40: a shared start the switch dropped is never written back."""

    def test_a_step_that_was_going_doesnt_bring_it_back(self) -> None:
        """X054: the item holds no base any more, or another one: settling writes nothing."""
        base = self.put_base(ago=60)
        files.write_text(self.dir / "PROGRESS.md", done(PROGRESS, 2))
        work_store.update_item(self.ctx, "demo", "w1", {}, drop=["base_session"])
        result = RunResult("20261220-100000-step", "killed: private", time.time() - 3, time.time(), session_id=sid(5))
        bases.settle_base(self.ctx, self.load(), dict(base), result, False, roots=self.roots)
        self.assertNotIn("base_session", self.item())
        self.assertFalse(self.has(sid(77)))
        work_store.update_item(self.ctx, "demo", "w1", {"base_session": {"id": sid(8)}})
        bases.settle_base(self.ctx, self.load(), dict(base), result, False, roots=self.roots)
        self.assertEqual(self.item()["base_session"], {"id": sid(8)})

    def test_a_warm_copy_that_ran_over_the_switch_doesnt_bring_it_back(self) -> None:
        """X054."""
        base = self.put_base(ago=60)

        def run(spec: RunSpec) -> RunResult:
            work_store.update_item(self.ctx, "demo", "w1", {}, drop=["base_session"])
            return RunResult("20261220-100000-warm", "finished", time.time() - 3, time.time(), session_id=sid(5),
                             exit_code=0)

        bases.warm_base(self.ctx, self.load(), base, self.ctx.config, run=run, title="t", roots=self.roots)
        self.assertNotIn("base_session", self.item())


if __name__ == "__main__":
    unittest.main()
