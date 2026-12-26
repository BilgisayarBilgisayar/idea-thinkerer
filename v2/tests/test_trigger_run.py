"""The pass, part 2: engine\\trigger.py's runs, its end and its command line (G3 brief, step 28). One task on its player
(the record, the tries, a crash, the environment, Ubuntu, Gemini, a step's shared start), a whole pass (the run limit, the next
pass, the warm pings, STATUS.md, `--status`, `--dry-run`, a crash outside a run, `--calibrate`) and `spawn_pass`.

Nothing real starts: the players, Ubuntu, the probe and the spawn are fakes of `trigger.World`, and the shared start's
transcripts are in a temporary folder. The helpers are those of test_trigger.py (step 27).
"""
import support  # noqa: F401

import contextlib
import io
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from test_trigger import (Fixture, Runner, args, decisions_log, make_phase, never, reading, registry, t, world)
from thinkerer.context import Context
from thinkerer.engine import activity, bases, decide, trigger, usage
from thinkerer.engine.decide import Decision, Task
from thinkerer.engine.phases import Phase, RunResult, RunSetup, RunSpec, Settled
from thinkerer.engine.usage import Reading
from thinkerer.store import files, runs, state
from thinkerer.store import work as work_store

NOW = support.NOW


# ---- one run (step 28) -----------------------------------------------------------------------------------

def sid(n: int) -> str:
    return f"{n:08x}-0000-4000-8000-000000000000"


def old_ids(ctx: Context) -> list[str]:
    return [str(r["id"]) for r in runs.load(ctx)]


class RunATask(Fixture):
    """`trigger.run_task` with fakes: one task, one phase, one fake player."""

    def setUp(self) -> None:
        super().setUp()
        self.runner = Runner()

    def go(self, task: Task | None = None, *, phase: Phase | None = None, hooks: trigger.Hooks | None = None,
           w: trigger.World | None = None, cfg: Any = None, at: Reading | None = None, now: float = NOW,
           decision: Decision | None = None, waits: list[Decision] | None = None, **kw: Any) -> list[runs.RunRecord]:
        task = task or t("A proposal", target="a.md")
        hooks = hooks or trigger.Hooks(registry=registry(phase or make_phase()))
        cfg = cfg or trigger.load_config(self.ctx, NOW)
        with contextlib.redirect_stdout(io.StringIO()):
            return trigger.run_task(self.ctx, task, args(**kw), hooks, w or world(claude_run=self.runner), cfg,
                                    at if at is not None else reading(), now, decision=decision, waits=waits)

    def tries(self) -> dict[str, int]:
        return runs.attempts(self.ctx)

    def test_a_run_is_one_record_with_what_it_was(self) -> None:
        """E20: the record keeps v1's fields and the phase, the cost type and the player; the reply and the stderr are cut to
        500 characters; the run's own sandbox facts go in the record too. The player is called with the run config, the
        reading before it, and `watch_user` on."""
        self.runner.result = dict(reply="r" * 600, stderr="e" * 600, denials=[1, 2], sandbox_enabled=True, cost_usd=0.5,
                                  log="C:\\logs\\x.log")
        (record,) = self.go()
        flat = record.to_json()
        self.assertEqual((record.kind, record.title, record.target, record.phase, record.cost_key, record.lane),
                         ("propose", "A proposal", "a.md", "propose", "propose", "main"))
        self.assertEqual((record.ok, record.stop, record.player, record.cost_usd, record.log),
                         (True, "finished", "claude", 0.5, "C:\\logs\\x.log"))
        self.assertEqual((record.usage_before, record.usage_after, record.started, record.ended), (10.0, 12.0, NOW, NOW + 30))
        self.assertEqual((flat["sandbox_enabled"], flat["denials"], flat["exit_code"], flat["ubuntu"], flat["base"]),
                         (True, 2, 0, False, ""))
        self.assertEqual((len(flat["reply"]), len(flat["stderr"])), (500, 500))
        self.assertEqual(old_ids(self.ctx), [record.id])
        ((sp, run_cfg, kw),) = self.runner.calls
        self.assertEqual((sp.kind, sp.prompt, sp.meta["title"]), ("propose", "do it", "A proposal"))
        self.assertTrue(kw["watch_user"])
        self.assertEqual(kw["before"], reading())
        self.assertIsNone(kw["ubuntu"])
        self.assertEqual(run_cfg["quota"]["wrap_up_at"], trigger.load_config(self.ctx, NOW)["quota"]["wrap_up_at"])

    def test_the_run_is_noted_and_said(self) -> None:
        """Z06's neighbour: while it runs the pass lock names the task (for "what is it doing now"); the printed lines are
        v1's `Running ...` and `OK: ...`."""
        out = io.StringIO()
        seen: list[Any] = []
        task = t("A proposal", target="a.md")

        def run(ctx: Context, sp: RunSpec, cfg: Any, **kw: Any) -> RunResult:
            holder = state.lock_holder(ctx)
            seen.append(holder and holder.get("task"))
            return self.runner(ctx, sp, cfg, **kw)

        with state.pass_lock(self.ctx), contextlib.redirect_stdout(out):
            trigger.run_task(self.ctx, task, args(), trigger.Hooks(registry=registry(make_phase())), world(claude_run=run),
                             trigger.load_config(self.ctx, NOW), reading(), NOW)
        self.assertEqual(seen, ["A proposal"])
        lines = out.getvalue().splitlines()
        self.assertEqual(lines[0], "Running propose: A proposal ...")
        self.assertEqual(lines[1], "OK: A proposal (finished; 5-hour usage 10.0 -> 12.0)")

    def test_a_try_counts_only_when_the_run_finished_without_its_job(self) -> None:
        """E21: a run that finished without doing its job, or ran away, counts; a wrap-up, a stop by quota and a lost
        connection don't; a good run clears the count; a run that never reached its player is no try."""
        bad = make_phase(settle=lambda ctx, task, result: Settled(False, "nothing written"))
        (record,) = self.go(phase=bad)
        self.assertEqual((record.ok, record.note, self.tries()), (False, "nothing written", {"propose:a.md": 1}))
        for stop, count in (("wrap-up: the 5-hour window nears its end", 1), ("error: the connection to Claude was lost", 1),
                            ("killed: runaway: too long", 2), ("killed: the usage limit was reached", 2)):
            self.runner.stop = stop
            self.go(phase=bad)
            self.assertEqual(self.tries(), {"propose:a.md": count}, stop)
        self.runner.stop = "finished"
        self.go()                                                              # the default settle says ok
        self.assertEqual(self.tries(), {})
        self.runner.stop = runs.UNREACHED[0]
        self.go(phase=bad)
        self.assertEqual(self.tries(), {})

    def test_a_run_that_never_reached_its_player_is_no_last_run(self) -> None:
        """E21 (v1): the work's last_run is written for a run that ran, with who ran it; not for one that never reached
        Claude, which changed nothing."""
        folder = work_store.work_dir(self.ctx, "demo", "w1")
        work_store.save_item(folder, {"id": "w1", "app": "demo", "kind": "app", "proposal": "a.md"})
        task = t("Step", kind="execute", app="demo", work="w1", phase="propose", step=2)
        self.runner.stop = runs.UNREACHED[0]
        self.go(task)
        self.assertNotIn("last_run", work_store.load_item(folder) or {})
        self.runner.stop = "finished"
        self.go(task)
        last = (work_store.load_item(folder) or {})["last_run"]
        self.assertEqual((last["phase"], last["step"], last["stop"], last["ok"], last["at"]), ("propose", 2, "finished", True, NOW))
        self.assertEqual(last["id"], "20270113-120200-execute")

    def test_a_run_that_raises_is_a_crash_record_and_a_try(self) -> None:
        """S024: a phase that raises before its run (here its prompt) is a crash record with the traceback in
        `logs\\<date>\\`, a failed try under the phase's key, and no other record; nothing ran. (G3 check M5 moved the
        settle that raises to the next test: that run did happen, and keeps its own record.)"""
        def broken(ctx: Context, task: Task) -> str:
            raise RuntimeError("prompt broke")

        with self.assertLogs("thinkerer", "ERROR"):
            (record,) = self.go(phase=make_phase(prompt=broken))
        self.assertTrue(record.id.endswith("-propose-crash"), record.id)
        self.assertEqual((record.ok, record.cost_key, record.phase), (False, "propose", "propose"))
        self.assertIn("RuntimeError", record.note)
        assert record.log is not None
        self.assertIn("prompt broke", Path(record.log).read_text(encoding="utf-8"))
        self.assertEqual(Path(record.log).parent.name, time.strftime("%Y-%m-%d", time.localtime(NOW)))
        self.assertEqual(self.tries(), {"propose:a.md": 1})
        self.assertEqual(old_ids(self.ctx), [record.id])
        self.assertEqual(self.runner.calls, [])

    def test_a_settle_that_raises_keeps_the_runs_own_record(self) -> None:
        """E20, E21, S024 (G3 check M5): the run happened, so its record is its own (id, log, usage, cost, model, player),
        failed, with a note naming the crash and its traceback in `logs\\<date>\\`; the crash is one try (SPEC 5.8), and the
        work's `last_run` names the run."""
        def broken(ctx: Context, task: Task, result: RunResult) -> Settled:
            raise RuntimeError("settle broke")

        folder = work_store.work_dir(self.ctx, "demo", "w1")
        work_store.save_item(folder, {"id": "w1", "app": "demo", "kind": "app", "proposal": "a.md"})
        agy = Runner(cost_usd=0.85, usage_before=20.0, usage_after=26.0, log="C:\\logs\\run.jsonl")
        task = t("Step", kind="execute", app="demo", work="w1", target="a.md", phase="propose", player="gemini")
        with self.assertLogs("thinkerer", "ERROR"):
            (record,) = self.go(task, phase=make_phase(settle=broken, job="step"), w=world(agy_run=agy))
        self.assertEqual(record.id, "20270113-120100-execute")
        self.assertEqual((record.ok, record.stop, record.player, record.log, record.cost_usd),
                         (False, "finished", "gemini", "C:\\logs\\run.jsonl", 0.85))
        self.assertEqual((record.usage_before, record.usage_after, record.model), (20.0, 26.0, agy.calls[0][0].model))
        self.assertTrue(record.note.startswith("crashed while settling: RuntimeError: settle broke"), record.note)
        (trace,) = (self.ctx.logs / time.strftime("%Y-%m-%d", time.localtime(NOW))).glob("*settle-crash.txt")
        self.assertIn("settle broke", trace.read_text(encoding="utf-8"))
        self.assertIn(str(trace), record.note)
        self.assertEqual(self.tries(), {"execute:a.md": 1})
        self.assertEqual(old_ids(self.ctx), [record.id])
        last = (work_store.load_item(folder) or {})["last_run"]
        self.assertEqual((last["id"], last["ok"], last["player"]), (record.id, False, "gemini"))
        agy.stop = "wrap-up: the 5-hour window nears its end"
        with self.assertLogs("thinkerer", "ERROR"):
            self.go(task, phase=make_phase(settle=broken, job="step"), w=world(agy_run=agy))
        self.assertEqual(self.tries(), {"execute:a.md": 2})              # a crash counts, whatever stopped the run

    def test_a_task_nobody_registered_cannot_loop(self) -> None:
        """S024: a task whose phase isn't registered is a crash record and a try under the key of its kind, so it is planned
        no more than `max_attempts` times."""
        with self.assertLogs("thinkerer", "ERROR"):
            (record,) = self.go(hooks=trigger.Hooks(registry=registry()))
        self.assertTrue(record.id.endswith("-propose-crash"))
        self.assertIn("KeyError", record.note)
        self.assertEqual(self.tries(), {"propose:a.md": 1})
        self.assertEqual(len(self.runner.calls), 0)

    def test_a_player_nobody_knows_is_a_crash_too(self) -> None:
        """S024: a task for a player that isn't Claude or one of agy's is a crash record, not a run."""
        with self.assertLogs("thinkerer", "ERROR"):
            (record,) = self.go(t("A proposal", target="a.md", player="nobody"))
        self.assertIn("ValueError", record.note)
        self.assertEqual(len(self.runner.calls), 0)

    def test_a_broken_environment_ends_the_run_before_it_starts(self) -> None:
        """E48: no claude.exe: no run, no record and no try; the decision handed back is the skip with the task's wait,
        logged and saved as the last decision; the problem is remembered."""
        waits: list[Decision] = []
        d = Decision("run", ["why it runs"], t("A proposal", target="a.md"))
        out = self.go(w=world(claude_run=self.runner, find_claude=lambda: None), decision=d, waits=waits)
        self.assertEqual((out, self.tries(), len(self.runner.calls), runs.load(self.ctx)), ([], {}, 0, []))
        (waiting,) = waits
        self.assertEqual(waiting.reasons, ["why it runs", "A proposal: waits, No claude.exe found under .vscode\\extensions"])
        self.assertEqual(decisions_log(self.ctx), ["skip: " + "; ".join(waiting.reasons)])
        self.assertTrue((self.ctx.state / "env_checks.json").exists())

    def test_ubuntu_is_wanted_by_the_setting_or_by_force_and_ubuntu(self) -> None:
        """Z09: build steps run in Ubuntu when `[ubuntu] build_steps` is on; with it off only `--force --ubuntu` does, and
        `--ubuntu` alone doesn't. The phase's setup sees the answer in `task.data["ubuntu"]` and the run is given Ubuntu's
        state when its spec asks for it."""
        off = {"ubuntu": {"build_steps": False}}
        on = {"ubuntu": {"build_steps": True}}
        for cfg, ns, want in ((off, args(), False), (off, args(ubuntu=True), False), (off, args(force=True), False),
                              (off, args(force=True, ubuntu=True), True), (on, args(), True), ({}, args(), False)):
            self.assertEqual(trigger.ubuntu_wanted(cfg, ns), want, (cfg, ns))
        seen: list[Any] = []

        def setup(ctx: Context, task: Task) -> RunSetup:
            seen.append(task.data.get("ubuntu"))
            return RunSetup(cwd=ctx.data, tools=["Read"], ubuntu=bool(task.data.get("ubuntu")), shell=True)

        cfg = dict(trigger.load_config(self.ctx, NOW))
        cfg["ubuntu"] = {"build_steps": False}
        w = world(claude_run=self.runner, ubuntu=lambda ctx, now: {"ready": True, "why": "", "home": "x"})
        self.go(phase=make_phase(setup=setup), cfg=cfg, w=w)
        self.assertEqual((seen[-1], self.runner.calls[-1][2]["ubuntu"]), (False, None))
        self.go(phase=make_phase(setup=setup), cfg=cfg, w=w, force=True, ubuntu=True)
        self.assertEqual(seen[-1], True)
        self.assertEqual(self.runner.calls[-1][2]["ubuntu"], {"ready": True, "why": "", "home": "x"})
        self.assertTrue(self.runner.calls[-1][0].ubuntu)

    def test_model_and_effort_given_on_the_command_line(self) -> None:
        """E21's neighbour (v1): `--model` and `--effort` replace the phase's own for a Claude run, and the test timers
        reach the player."""
        self.go(model="opus", effort="low", test_wrap_up_after=5, test_kill_after=9)
        ((sp, _cfg, kw),) = self.runner.calls
        self.assertEqual((sp.model, sp.effort), ("opus", "low"))
        self.assertEqual((kw["test_wrap_after"], kw["test_kill_after"]), (5, 9))

    def test_the_user_is_not_watched_for_a_forced_or_a_keep_going_run(self) -> None:
        """Z04's neighbour (v1): a "Do it now" run and a whole-project build go on while the user is at the PC."""
        self.go(force=True)
        self.go(t("A proposal", target="a.md", keep_going=True))
        self.go()
        self.assertEqual([c[2]["watch_user"] for c in self.runner.calls], [False, False, True])

    def test_the_user_is_not_watched_under_run_now(self) -> None:
        """E12 (G3 check M6, SPEC 5.2): while "Resume, Run now" is in force every task skips the idle wait, so the run doesn't
        wrap up when the user uses Claude Code; once its window has reset the user is watched again."""
        state.set_run_now(self.ctx, NOW + 600, NOW)
        self.go()
        self.go(now=NOW + 600)
        files.unlink(self.ctx.state / "run_now.json")
        state.set_run_now(self.ctx, None, NOW)
        self.go()                                                    # no end yet: `reading()`'s window is active
        self.assertEqual([c[2]["watch_user"] for c in self.runner.calls], [False, True, False])

    def test_the_users_activity_comes_from_the_world(self) -> None:
        """Z04's neighbour (G3 check S7): the run watches the user through `world.last_activity`, so a test's World (and
        anything that replaces it) is the only place the run looks, never the real transcripts."""
        self.go(w=world(claude_run=self.runner, last_activity=lambda ctx: NOW - 5))
        ((_sp, _cfg, kw),) = self.runner.calls
        self.assertEqual(kw["last_activity"](), NOW - 5)

    def test_the_reply_lane(self) -> None:
        """E20: a task of kind `reply` runs in the reply lane, and its record says so."""
        (record,) = self.go(t("Answer", kind="reply", target="q"), phase=make_phase(name="reply", cost_key="reply"))
        self.assertEqual((record.lane, self.runner.calls[0][0].lane), ("reply", "reply"))

    def test_an_own_window_runs_to_its_own_cap(self) -> None:
        """Q040's neighbour (SPEC 5.2): in a window the scheduler started itself the run config wraps up at `own_window_cap`,
        not `wrap_up_at`; `--force` is not that."""
        state.remember_own_window(self.ctx, NOW + 1800, NOW)               # the window of `reading()`, which ends then
        cfg = trigger.load_config(self.ctx, NOW)
        self.go(cfg=cfg)
        self.go(cfg=cfg, force=True)
        own, forced = self.runner.calls[0][1], self.runner.calls[1][1]
        self.assertEqual(own["quota"]["wrap_up_at"], cfg["quota"]["own_window_cap"])
        self.assertEqual(forced["quota"]["wrap_up_at"], cfg["quota"]["wrap_up_at"])

    def test_gemini_runs_through_agy(self) -> None:
        """G026, S017: a Gemini task goes to `agy_run` with the model of its job, Gemini's 5-hour cap and the reading of
        its quota; a try that already failed moves up to the next model; the record names the player; Claude isn't called."""
        agy = Runner()
        task = t("A proposal", target="a.md", player="gemini")
        w = world(agy_run=agy, gemini_read=lambda: None)
        (first,) = self.go(task, w=w, phase=make_phase(job="step"))
        sp, run_cfg, kw = agy.calls[0]
        self.assertEqual((first.player, self.runner.calls), ("gemini", []))
        self.assertEqual(sp.model, "gemini-4-hydrogen-high")
        self.assertEqual((kw["watch_user"], kw["model"], kw["ubuntu"]), (False, sp.model, None))
        self.assertIsInstance(kw["five_cap"], (int, float))
        self.assertIn("before", kw)
        self.assertTrue(callable(kw["read_quota"]))
        runs.set_tries(self.ctx, "propose:a.md", 1)
        self.go(task, w=w, phase=make_phase(job="step"))
        self.assertEqual(agy.calls[1][0].model, "gemini-4-neon-high")

    def test_a_gemini_task_with_no_agy_waits(self) -> None:
        """G028's neighbour (E48): agy missing is the environment's problem, not a failed run."""
        waits: list[Decision] = []
        out = self.go(t("A proposal", target="a.md", player="gemini"), w=world(find_agy=lambda: None), waits=waits)
        self.assertEqual((out, [r.reasons[-1] for r in waits]), ([], ["A proposal: waits, agy isn't installed"]))


class AStepsSharedStart(Fixture):
    """R039-R043 as the pass sees them: the first try of a step copies the group's shared start."""

    def setUp(self) -> None:
        super().setUp()
        self.dir = work_store.work_dir(self.ctx, "demo", "w1")
        (self.dir / "steps").mkdir(parents=True)
        (self.dir / "app").mkdir()
        work_store.save_item(self.dir, {"id": "w1", "app": "demo", "kind": "app", "proposal": "a.md"})
        files.write_text(self.dir / "PROGRESS.md", "State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n- [ ] 03 c\n- [ ] 04 d\n- [ ] 05 e\n")
        files.write_text(self.dir / "PLAN.md", "# Plan\n\n## Conventions\nsnake_case\n")
        brief = self.dir / "steps" / "02-04-brief.md"
        files.write_text(brief, "# Brief: steps 02 to 04\n## Read first\n- app\\x.py\n")
        os.utime(brief, (time.time() - 600,) * 2)
        self.roots = [self.root / "claude" / "projects"]
        self.prompts: list[str] = []
        self.saved: set[str] = set()
        self.stop = "finished"
        self.calls: list[RunSpec] = []
        for target, fake in ((activity, "default_roots"), (bases, "git_output")):
            patch = mock.patch.object(target, fake, (lambda ctx, **k: self.roots) if fake == "default_roots"
                                      else (lambda cwd, a: None))
            patch.start()
            self.addCleanup(patch.stop)

    def player(self, ctx: Context, sp: RunSpec, cfg: Any, **kw: Any) -> RunResult:
        self.calls.append(sp)
        n = len(self.calls)
        stop = self.stop if sp.kind == "base" else "finished"
        if sp.kind == "base" and stop == "finished":
            folder = self.roots[0] / activity.transcript_folder(self.dir)
            folder.mkdir(parents=True, exist_ok=True)
            files.write_text(folder / f"{sid(n)}.jsonl", "{}\n")
        return RunResult(f"20270113-12{n:02d}00-{sp.kind}", stop, NOW, NOW + 30, exit_code=0, session_id=sid(n),
                         usage_before=10.0, usage_after=12.0, reply="ready")

    def go(self, step: int = 2) -> list[runs.RunRecord]:
        def prompt(ctx: Context, task: Task) -> str:
            self.prompts.append(str(task.data.get("base_changes")))
            return "the step"

        phase = make_phase(name="step", prompt=prompt, setup=lambda ctx, task: RunSetup(cwd=self.dir, tools=["Read"]))
        task = Task("execute", f"A: step {step:02d}", 5.0, app="demo", work="w1", phase="step", step=step, player="claude")
        with contextlib.redirect_stdout(io.StringIO()):
            return trigger.run_task(self.ctx, task, args(), trigger.Hooks(registry=registry(phase)), world(claude_run=self.player),
                                    trigger.load_config(self.ctx, NOW), reading(), NOW)

    def item(self) -> dict[str, Any]:
        return work_store.load_item(self.dir) or {}

    def test_the_first_try_of_a_step_is_a_copy_of_a_new_shared_start(self) -> None:
        """R039: the base run comes first and has its own record; the step is a copy of it (`resume` is the base's
        session), its prompt reads what changed since, its record says it was a copy, and the base is kept for the next
        step of the group with this step noted."""
        base_record, step_record = self.go()
        self.assertEqual((base_record.kind, base_record.cost_key, step_record.kind, step_record.cost_key), ("base", "base", "execute", "propose"))
        self.assertEqual(step_record.to_json()["base"], "copy")
        base_spec, step_spec = self.calls
        self.assertEqual((base_spec.kind, base_spec.resume, step_spec.resume), ("base", None, sid(1)))
        self.assertEqual(step_spec.meta["base"], sid(1))
        self.assertEqual(self.prompts[-1], "Nothing has changed since then.")
        kept = self.item()["base_session"]
        self.assertEqual((kept["id"], kept["steps"]), (sid(1), [step_record.id]))
        self.assertEqual(old_ids(self.ctx), [base_record.id, step_record.id])
        self.assertEqual(runs.attempts(self.ctx), {})

    def test_the_next_step_copies_the_same_start_and_the_last_drops_it(self) -> None:
        """R040, R041: step 3 makes no new base; once no step of the brief is left unticked the start is dropped."""
        self.go(2)
        (second,) = self.go(3)
        self.assertEqual([c.kind for c in self.calls], ["base", "execute", "execute"])
        self.assertEqual(self.calls[2].resume, sid(1))
        self.assertEqual(second.to_json()["base"], "copy")
        files.write_text(self.dir / "PROGRESS.md", "State: ACTIVE\n- [x] 01 a\n- [x] 02 b\n- [x] 03 c\n- [x] 04 d\n- [ ] 05 e\n")
        self.go(4)
        self.assertNotIn("base_session", self.item())
        self.assertFalse(activity.saved_transcripts(self.ctx, sid(1), self.roots))

    def test_a_shared_start_cut_short_means_the_step_waits(self) -> None:
        """R043: a base stopped by the user or quota returns only its own record; the step doesn't run, nothing is
        saved, and it is not a failed try."""
        self.stop = "killed: the user came back"
        (record,) = self.go()
        self.assertEqual((record.kind, record.ok, [c.kind for c in self.calls]), ("base", False, ["base"]))
        self.assertEqual((runs.attempts(self.ctx), "base_session" in self.item()), ({}, False))
        self.assertEqual(old_ids(self.ctx), [record.id])

    def test_a_retry_does_not_use_a_shared_start(self) -> None:
        """R039: only a step's first try is a copy; the retry runs on its own."""
        key = make_phase(name="step").tries_key(Task("execute", "x", 5.0, app="demo", work="w1", phase="step", step=2))
        runs.set_tries(self.ctx, key, 1)
        (record,) = self.go()
        self.assertEqual(([c.kind for c in self.calls], record.to_json()["base"]), (["execute"], ""))


# ---- the whole pass (step 28) ----------------------------------------------------------------------------

class Pool:
    """A source whose tasks stay planned until their run is settled (so a pass can run several in a row)."""
    name = "pool"

    def __init__(self, *tasks: Task) -> None:
        self.left = list(tasks)

    def tasks(self, ctx: Context, cfg: Any, now: float) -> list[Task]:
        return list(self.left)

    def settle(self, ctx: Context, task: Task, result: RunResult) -> Settled:
        self.left = [x for x in self.left if x.title != task.title]
        return Settled(True)


def warm_record(title: str = "Demo", ok: bool = True) -> runs.RunRecord:
    return runs.record(id="20270113-120000-warm", kind="warm", title=title, cost_key="warm", lane="main", ok=ok,
                       note="" if ok else "no copy", stop="finished", started=NOW, ended=NOW + 5)


class WholePass(Fixture):
    def setUp(self) -> None:
        super().setUp()
        usage.save(self.ctx.state, reading())
        self.runner = Runner()
        self.spawned: list[bool] = []

    def spawn(self, ctx: Context) -> None:
        self.spawned.append(state.lock_holder(ctx) is None)             # the lock is released first

    def pool(self, n: int = 5, **kw: Any) -> tuple[Pool, trigger.Hooks]:
        pool = Pool(*[t(f"Proposal {i}", target=f"p{i}.md", **kw) for i in range(n)])
        return pool, trigger.Hooks(sources=[pool], registry=registry(make_phase(settle=pool.settle)))

    def go(self, hooks: trigger.Hooks, w: trigger.World | None = None, main: bool = False, **kw: Any) -> int:
        w = w or world(claude_run=self.runner, spawn=self.spawn)
        with contextlib.redirect_stdout(io.StringIO()):
            return (trigger.main if main else trigger.run)(self.ctx, args(**kw), hooks, w)

    def titles(self) -> list[str]:
        return [str(r["title"]) for r in runs.load(self.ctx)]

    def status_text(self) -> str:
        return (self.ctx.data / "STATUS.md").read_text(encoding="utf-8")

    # -- the loop

    def test_a_pass_stops_at_its_run_limit(self) -> None:
        """Z13 (SPEC 5.1 part 4): the loop goes round after a good run until `max_runs_per_trigger` (3) runs are done."""
        _pool, hooks = self.pool()
        self.go(hooks)
        self.assertEqual(self.titles(), ["Proposal 0", "Proposal 1", "Proposal 2"])
        self.assertEqual(self.spawned, [])                              # not a keep-going build

    def test_a_failed_run_ends_the_pass(self) -> None:
        """E21's neighbour: a run that didn't do its job ends the pass; the next check tries again."""
        pool = Pool(t("A", target="a.md"), t("B", target="b.md"))
        hooks = trigger.Hooks(sources=[pool], registry=registry(make_phase(settle=lambda c, k, r: Settled(False, "no"))))
        self.go(hooks)
        self.assertEqual(self.titles(), ["A"])

    def test_run_now_with_no_end_is_pinned_to_the_window_the_pass_sees(self) -> None:
        """E12 (G3 check S5, SPEC 5.7): "Run now" pressed with no window running has no end; the first pass that sees an
        active window pins it to that window's reset, so it ends there. A set end is never changed; a dry run writes
        nothing."""
        state.set_run_now(self.ctx, None, NOW - 100)
        self.go(trigger.Hooks(), dry_run=True)
        self.assertEqual(state.run_now(self.ctx), {"until": None, "at": NOW - 100})
        self.go(trigger.Hooks())
        self.assertEqual(state.run_now(self.ctx), {"until": NOW + 1800, "at": NOW - 100})     # `reading()`'s reset
        state.set_run_now(self.ctx, NOW + 99, NOW)
        self.go(trigger.Hooks())
        self.assertEqual(state.run_now(self.ctx), {"until": NOW + 99, "at": NOW})

    def test_run_now_with_no_window_stays_unpinned(self) -> None:
        """E12 (SPEC 5.7): with no active window seen (no reading), "Run now" keeps waiting for one."""
        files.unlink(self.ctx.state / "usage.json")
        state.set_run_now(self.ctx, None, NOW - 100)
        self.go(trigger.Hooks())
        self.assertEqual(state.run_now(self.ctx), {"until": None, "at": NOW - 100})

    def test_a_forced_pass_runs_one_task(self) -> None:
        """Z09's neighbour: a "Do it now" pass does one run."""
        _pool, hooks = self.pool()
        self.go(hooks, force=True)
        self.assertEqual(self.titles(), ["Proposal 0"])

    def test_the_decision_after_a_wait_is_the_wait(self) -> None:
        """E48: with no claude.exe the pass logs the run decision, then the wait, saves the wait as the last decision, and
        ends without a try; STATUS.md names the problem."""
        _pool, hooks = self.pool()
        self.go(hooks, w=world(claude_run=never, find_claude=lambda: None))
        lines = decisions_log(self.ctx)
        self.assertEqual(len(lines), 2, lines)
        self.assertTrue(lines[0].startswith("run: "), lines[0])
        self.assertTrue(lines[1].startswith("skip: ") and lines[1].endswith("Proposal 0: waits, No claude.exe found under .vscode\\extensions"), lines[1])
        saved = state.last_decision(self.ctx)
        assert saved is not None
        self.assertEqual(saved["action"], "skip")
        self.assertEqual((runs.load(self.ctx), runs.attempts(self.ctx)), ([], {}))
        self.assertIn("No `claude.exe` found", self.status_text())

    # -- the next pass (Q058, Z15)

    def test_chain_needed(self) -> None:
        """Q058: only a whole-project build that stopped at its limit with the last run fine, not paused, not forced."""
        self.assertTrue(trigger.chain_needed(3, 3, True, True, False, False))
        self.assertFalse(trigger.chain_needed(2, 3, True, True, False, False))         # under the limit
        self.assertFalse(trigger.chain_needed(3, 3, False, True, False, False))        # the last run failed
        self.assertFalse(trigger.chain_needed(3, 3, True, False, False, False))        # not a whole-project build
        self.assertFalse(trigger.chain_needed(3, 3, True, True, True, False))          # paused
        self.assertFalse(trigger.chain_needed(3, 3, True, True, False, True))          # a manual run
        self.assertTrue(trigger.chain_needed(4, 3, True, True, False, False))

    def test_a_keep_going_build_at_its_limit_starts_the_next_pass_after_the_lock_is_released(self) -> None:
        """Q058, Z15: three good keep-going runs: the next pass is started once, after this pass released its lock; a
        run limit not reached, a plain task, a failure, or `--force` start none."""
        _pool, hooks = self.pool(5, keep_going=True)
        self.go(hooks)
        self.assertEqual(self.spawned, [True])
        self.go(self.pool(5, keep_going=True)[1], force=True)
        self.assertEqual(len(self.spawned), 1)
        self.go(self.pool(2, keep_going=True)[1])
        self.go(self.pool(5)[1])
        failing = Pool(*[t(f"F{i}", target=f"f{i}.md", keep_going=True) for i in range(5)])
        self.go(trigger.Hooks(sources=[failing], registry=registry(make_phase(settle=lambda c, k, r: Settled(False)))))
        self.assertEqual(len(self.spawned), 1)

    def test_a_chained_pass_that_cannot_start_is_not_a_crash(self) -> None:
        """Z15: a failing `world.spawn` is logged; the pass still returns 0."""
        _pool, hooks = self.pool(5, keep_going=True)
        with self.assertLogs("thinkerer", "ERROR"):
            code = self.go(hooks, w=world(claude_run=self.runner, spawn=lambda ctx: (_ for _ in ()).throw(OSError("no"))))
        self.assertEqual(code, 0)

    def test_spawn_pass_is_detached_and_never_raises(self) -> None:
        """Z15: `pythonw -m thinkerer pass --data <root> --soon chain` in v2's folder, detached, with no window and no
        streams; when the system refuses the breakaway flag it tries again without it, and when it refuses that it only logs."""
        calls: list[tuple[list[str], dict[str, Any]]] = []

        def popen(command: list[str], **kw: Any) -> None:
            calls.append((command, kw))

        trigger.spawn_pass(self.ctx, popen=popen)
        ((command, kw),) = calls
        self.assertEqual(command[1:], ["-m", "thinkerer", "pass", "--data", str(self.ctx.data), "--soon", "chain"])
        self.assertEqual(Path(command[0]).stem.lower() in ("pythonw", Path(sys.executable).stem.lower()), True)
        self.assertEqual(kw["cwd"], str(self.ctx.code))
        flags = kw["creationflags"]
        self.assertEqual(flags & (trigger.DETACHED | trigger.NEW_GROUP | trigger.NO_WINDOW | trigger.BREAKAWAY),
                         trigger.DETACHED | trigger.NEW_GROUP | trigger.NO_WINDOW | trigger.BREAKAWAY)
        self.assertEqual((kw["stdin"], kw["stdout"], kw["stderr"]), (subprocess.DEVNULL,) * 3)
        tried: list[int] = []

        def refuses_breakaway(command: list[str], **kw: Any) -> None:
            tried.append(kw["creationflags"])
            if kw["creationflags"] & trigger.BREAKAWAY:
                raise OSError("access denied")

        trigger.spawn_pass(self.ctx, popen=refuses_breakaway)
        self.assertEqual([bool(f & trigger.BREAKAWAY) for f in tried], [True, False])

        def refuses(command: list[str], **kw: Any) -> None:
            raise OSError("no")

        with self.assertLogs("thinkerer", "WARNING"):
            trigger.spawn_pass(self.ctx, popen=refuses)

    # -- keeping the shared starts warm (Q064)

    def test_the_shared_starts_are_kept_warm_after_the_runs(self) -> None:
        """Q064: after the loop the warm pings run; one line in the decisions log says which were kept, and their records
        are in runs.json. Not for a forced pass or a PAUSEd one, and not offline."""
        with mock.patch.object(bases, "keep_warm", return_value=[warm_record(), warm_record("Other", ok=False)]) as keep:
            self.go(trigger.Hooks())
            self.assertEqual(keep.call_count, 1)
            self.assertEqual(decisions_log(self.ctx)[-1], "warm: kept warm: Demo; kept warm: Other (no copy)")
            self.assertEqual(len(runs.load(self.ctx)), 2)
            self.go(trigger.Hooks(), force=True)
            files.write_text(self.ctx.data / "PAUSE", "")
            self.go(trigger.Hooks())
            files.unlink(self.ctx.data / "PAUSE")
            self.go(trigger.Hooks(), w=world(online=lambda: False))
            self.assertEqual(keep.call_count, 1)

    def test_a_warm_ping_that_raises_is_a_problem_not_the_end(self) -> None:
        """Q064: the pass still writes STATUS.md and says what failed."""
        with mock.patch.object(bases, "keep_warm", side_effect=RuntimeError("no")), self.assertLogs("thinkerer", "ERROR"):
            self.go(trigger.Hooks())
        self.assertTrue((self.ctx.data / "STATUS.md").exists())

    # -- STATUS.md (Z06)

    def test_status_is_rewritten_after_every_pass(self) -> None:
        """Z06: after a pass STATUS.md names the usage, the decision and the runs; the flows' parts come after; a part that
        raises is one line of Needs you and the rest of the page is still there."""
        _pool, hooks = self.pool(1)
        hooks.status_sections = lambda ctx: ["## Proposals\n\nnone"]
        self.go(hooks)
        text = self.status_text()
        self.assertIn("## Last decision", text)
        self.assertIn("Proposal 0", text)
        self.assertTrue(text.rstrip().endswith("## Proposals\n\nnone"), text[-80:])
        (self.ctx.data / "STATUS.md").unlink()

        def broken(ctx: Context) -> list[str]:
            raise RuntimeError("part broke")

        hooks.status_sections = broken
        with self.assertLogs("thinkerer", "ERROR"):
            self.go(hooks)
        self.assertIn("The flows' parts of this page failed: RuntimeError: part broke", self.status_text())

    def test_the_activity_hooks_problem_is_on_the_page(self) -> None:
        """Z18: STATUS.md lists the activity hook's sentence among the problems; a check that raises is logged, and the page
        is still written."""
        _pool, hooks = self.pool(1)
        sentence = "The activity hook looks broken: Claude Code sessions were active at X, but the heartbeat last fired at -."
        self.go(hooks, world(claude_run=self.runner, spawn=self.spawn, heartbeat_problem=lambda ctx: sentence))
        text = self.status_text()
        self.assertIn(f"- {sentence}", text.split("## Usage")[0])

        def raises(ctx: Context) -> str | None:
            raise OSError("no transcripts")

        (self.ctx.data / "STATUS.md").unlink()
        with self.assertLogs("thinkerer", "ERROR"):
            self.go(hooks, world(claude_run=self.runner, spawn=self.spawn, heartbeat_problem=raises))
        self.assertNotIn("activity hook", self.status_text())

    def test_a_dry_run_writes_nothing(self) -> None:
        """Z04: `--dry-run` prints the decision and the candidates and changes no file: no STATUS.md, no check, no log, no
        saved decision, no runs."""
        _pool, hooks = self.pool(2)
        out = io.StringIO()
        before = sorted(p.name for p in self.ctx.state.iterdir())
        with contextlib.redirect_stdout(out):
            trigger.main(self.ctx, args(dry_run=True), hooks, world(claude_run=never))
        self.assertIn("Candidate tasks: propose 'Proposal 0' ~5%; propose 'Proposal 1' ~5%", out.getvalue())
        self.assertFalse((self.ctx.data / "STATUS.md").exists())
        self.assertEqual(sorted(p.name for p in self.ctx.state.iterdir()), before)
        self.assertEqual((decisions_log(self.ctx), runs.load(self.ctx)), ([], []))

    def test_status_only_rewrites_status(self) -> None:
        """Z05: `--status` writes STATUS.md from the last decision and the saved reading, and starts nothing: no lock, no
        check, no run, no log."""
        state.save_decision(self.ctx, decide.to_dict(Decision("skip", ["nothing to do"])))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = trigger.main(self.ctx, args(status=True), trigger.Hooks(), world(online=never, claude_run=never, probe=never))
        self.assertEqual((code, out.getvalue().strip()), (0, "STATUS.md updated."))
        self.assertIn("**skip**: nothing to do", self.status_text())
        self.assertIn("5-hour window: **10%**", self.status_text())
        self.assertFalse((self.ctx.state / "checks.json").exists())
        self.assertEqual(decisions_log(self.ctx), [])

    def test_a_pass_records_its_check_and_its_end(self) -> None:
        """Q056, Q057 (via `main`): a scheduled pass notes when it started and when it ended; a pass another held out
        notes its start but not its end; a dry run notes neither."""
        self.go(trigger.Hooks(), main=True)
        checks = state.checks(self.ctx)
        self.assertEqual((checks["last"], checks["last_by"], checks["busy_until"]), (NOW, "scheduled", NOW))
        files.unlink(self.ctx.state / "checks.json")
        with state.pass_lock(self.ctx):
            self.go(trigger.Hooks(), main=True, soon="chain")
        self.assertEqual(state.checks(self.ctx).get("last_by"), "chain")
        self.assertNotIn("busy_until", state.checks(self.ctx))
        files.unlink(self.ctx.state / "checks.json")
        self.go(trigger.Hooks(), main=True, dry_run=True)
        self.assertFalse((self.ctx.state / "checks.json").exists())

    # -- a crash outside a run (Z16)

    def test_a_crash_outside_a_run_leaves_a_traceback_a_notice_and_exit_1(self) -> None:
        """Z16: the traceback is written to `logs\\<date>\\<stamp>-trigger-crash.txt`, STATUS.md starts with v1's notice
        (the page that was there stays under it), the code is 1 and the lock is released."""
        files.write_text(self.ctx.data / "STATUS.md", "# Idle scheduler status\n")
        broken = world(online=lambda: (_ for _ in ()).throw(RuntimeError("no network card")))
        with self.assertLogs("thinkerer", "ERROR"):
            code = self.go(trigger.Hooks(), w=broken, main=True)
        self.assertEqual(code, 1)
        day = self.ctx.logs / time.strftime("%Y-%m-%d", time.localtime(NOW))
        (trace,) = day.glob("*-trigger-crash.txt")
        self.assertIn("no network card", trace.read_text(encoding="utf-8"))
        head, _, rest = self.status_text().partition("\n\n")
        self.assertEqual(head, f"> **The scheduler crashed at {time.strftime('%Y-%m-%d %H:%M', time.localtime(NOW))}.** Traceback: `{trace}`")
        self.assertEqual(rest, "# Idle scheduler status\n")
        self.assertIsNone(state.lock_holder(self.ctx))

    def test_a_crash_with_nowhere_to_write_is_still_exit_1(self) -> None:
        """Z16: each part is tried on its own; the code is 1 even when no file can be written."""
        with mock.patch.object(files, "write_text", side_effect=OSError("disk full")), self.assertLogs("thinkerer"):
            self.assertEqual(trigger.crashed(self.ctx, RuntimeError("x")), 1)

    def test_calibrate_prints_the_table_and_runs_nothing(self) -> None:
        """Z07: `--calibrate` reads the stored cost type of the runs (E20) and prints the measured use next to the estimate."""
        runs.append(self.ctx, runs.record(id="20270113-120000-propose", kind="propose", title="A", cost_key="propose",
                                          lane="main", ok=True, stop="finished", started=NOW, ended=NOW + 30,
                                          usage_before=10.0, usage_after=14.0, model="sonnet"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = trigger.main(self.ctx, args(calibrate=True), trigger.Hooks(), world(online=never, claude_run=never))
        self.assertEqual(code, 0)
        self.assertIn("propose", out.getvalue())
        self.assertFalse((self.ctx.state / "checks.json").exists())

    def test_a_run_ended_by_the_last_look_doesnt_loop(self) -> None:
        """E36: the pass ends with it; it is no try, and the next pass waits at the check, going on with the others."""
        private: list[bool] = []

        def check(ctx: Context, spec: RunSpec) -> str | None:
            return "private" if private and spec.meta["title"] == "Proposal 0" else None

        def run(ctx: Context, spec: RunSpec, cfg: Any, **kw: Any) -> RunResult:
            self.runner(ctx, spec, cfg, **kw)
            private.append(True)
            why = kw["still"]()
            return RunResult(f"20270113-13{len(self.runner.calls):02d}00-propose",
                             f"killed: {why}" if why else "finished", NOW, NOW + 1)

        pool = Pool(t("Proposal 0", target="p0.md"), t("Proposal 1", target="p1.md"))
        hooks = trigger.Hooks(sources=[pool], env_checks=[check], registry=registry(make_phase(
            settle=lambda c, k, r: Settled(False, "stopped") if r.stop != "finished" else pool.settle(c, k, r))))
        self.go(hooks, world(claude_run=run, spawn=self.spawn))
        self.assertEqual((self.titles(), runs.attempts(self.ctx)), (["Proposal 0"], {}))
        self.go(hooks, world(claude_run=run, spawn=self.spawn))
        self.assertEqual(self.titles(), ["Proposal 0", "Proposal 1"])

    def test_a_warm_copy_is_asked_once_more_too(self) -> None:
        """E36: the keep-warm runs start through the same door."""
        seen: list[Any] = []

        def keep_warm(ctx: Context, cfg: Any, rd: Any, *, run: Any, **kw: Any) -> list[runs.RunRecord]:
            run(RunSpec(kind="warm", prompt="ok", cwd=self.ctx.data, tools=[], model="m", effort=None, writable=[],
                        wrap_up_writable=[], wrap_up_message=""))
            return []

        def claude_run(ctx: Context, spec: RunSpec, cfg: Any, **kw: Any) -> RunResult:
            seen.append(kw["still"]())
            return RunResult("20270113-130000-warm", "finished", NOW, NOW + 1)

        hooks = trigger.Hooks(env_checks=[lambda c, s: "private" if s.kind == "warm" else None])
        with mock.patch.object(bases, "keep_warm", keep_warm):
            self.go(hooks, world(claude_run=claude_run, spawn=self.spawn))
        self.assertEqual(seen, ["private"])


class AskedOnceMore(Fixture):
    """G5 step 40: the run about to start is given the flows' checks to ask again."""

    def go(self, runner: Any, check: Any) -> list[runs.RunRecord]:
        phase = make_phase(settle=lambda c, k, r: Settled(r.stop == "finished", "stopped"))
        hooks = trigger.Hooks(registry=registry(phase), env_checks=[check])
        with contextlib.redirect_stdout(io.StringIO()):
            return trigger.run_task(self.ctx, t("A proposal", target="a.md"), args(), hooks, world(claude_run=runner),
                                    trigger.load_config(self.ctx, NOW), reading(), NOW)

    def test_the_run_gets_the_same_checks(self) -> None:
        """E36: `still` asks what was asked before the run, on the run's own spec."""
        found: list[str] = []
        seen: list[Any] = []

        def check(ctx: Context, spec: RunSpec) -> str | None:
            return found[0] if found else None

        def run(ctx: Context, spec: RunSpec, cfg: Any, **kw: Any) -> RunResult:
            seen.append(kw["still"]())
            found.append("private now")
            seen.append(kw["still"]())
            return RunResult("20270113-120100-propose", "killed: private now", NOW, NOW + 1)

        (record,) = self.go(run, check)
        self.assertEqual(seen, [None, "private now"])
        self.assertEqual((record.ok, record.stop, runs.attempts(self.ctx)), (False, "killed: private now", {}))

    def test_a_gemini_run_gets_them_too(self) -> None:
        """E36: agy's runs start through the same door."""
        seen: list[Any] = []

        def run(ctx: Context, spec: RunSpec, cfg: Any, **kw: Any) -> RunResult:
            seen.append(kw["still"]())
            return RunResult("20270113-120100-propose", "finished", NOW, NOW + 1)

        hooks = trigger.Hooks(registry=registry(make_phase()), env_checks=[lambda c, s: None])
        task = t("A proposal", target="a.md")
        task.player = "gemini"
        with contextlib.redirect_stdout(io.StringIO()):
            trigger.run_task(self.ctx, task, args(), hooks, world(agy_run=run), trigger.load_config(self.ctx, NOW),
                             reading(), NOW)
        self.assertEqual(seen, [None])


if __name__ == "__main__":
    unittest.main()
