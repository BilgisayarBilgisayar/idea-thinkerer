"""The engine's face for the web: engine\\api.py (G3 brief, step 30). The queue a dry pass sees, when the spend zone opens,
the runs that live, "Do it now" and a started pass (their command lines), pause and resume.

Nothing real starts: `spawn` is a list-recording fake, the default spawn is tested with a fake `popen`, and every outside
thing a pass reaches is a fake of `trigger.World`. File times are real times; the pass itself uses the injected clock.
"""
import support  # noqa: F401

import argparse
import contextlib
import io
import os
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import api, schedule, trigger, usage
from thinkerer.engine.decide import Task
from thinkerer.engine.usage import Reading, Window
from thinkerer.store import files, runs, state

NOW = support.NOW
DAY = 24 * 3600


def context(root: Path, settings: dict[str, Any] | None = None) -> Context:
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings=settings or {},
                   projects={}, clock=support.fixed_clock())


def never(*_a: Any, **_k: Any) -> Any:
    raise AssertionError("the outside world was reached")


def world() -> trigger.World:
    return trigger.World(online=lambda: True, last_activity=lambda ctx: None, probe=never, claude_run=never,
                         agy_run=never, gemini_read=lambda: None, ubuntu=lambda ctx, now: {"ready": True, "why": ""},
                         find_claude=lambda: Path("C:\\claude.exe"), find_agy=lambda: "C:\\agy.exe",
                         heartbeat_problem=lambda ctx: None, spawn=never)


class Source:
    name = "fake"

    def __init__(self, tasks: list[Task]) -> None:
        self._tasks = tasks

    def tasks(self, ctx: Context, cfg: Any, now: float) -> list[Task]:
        return list(self._tasks)


def dead_pid() -> int:
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


class Fixture(unittest.TestCase):
    def setUp(self) -> None:
        cm = support.temp_root()
        self.root = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.ctx = context(self.root)


class Queue(Fixture):
    def tasks(self) -> list[Task]:
        return [Task("propose", "A proposal", 5.0, band=7), Task("map", "A map", 4.0, band=5),
                Task("execute", "A step", 6.0, band=3)]

    def dry_pass_candidates(self, hooks: trigger.Hooks) -> str:
        """The line a dry pass prints for the tasks it would choose from."""
        args = argparse.Namespace(dry_run=True, force=False, only=None, target=None, soon=None, status=False)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            trigger.run(self.ctx, args, hooks, world())
        return next(line for line in out.getvalue().splitlines() if line.startswith("Candidate tasks: "))

    def test_the_queue_is_the_dry_passs(self) -> None:
        """SPEC 5.3 (finding 10): `api.queue` offers exactly the tasks a dry pass lists, in the same order, paused or not."""
        usage.save(self.ctx.state, Reading(Window(10.0, NOW + 1800), Window(1.0, NOW + 3 * DAY), NOW - 60, "chat"))
        hooks = trigger.Hooks(sources=[Source(self.tasks())])
        for paused in (False, True):
            if paused:
                api.pause(self.ctx)
            with self.subTest(paused=paused):
                got = api.queue(self.ctx, hooks, world(), now=NOW)
                line = "Candidate tasks: " + ("; ".join(f"{t.kind} '{t.title[:60]}' ~{t.cost:g}%" for t in got.tasks) or "none")
                self.assertEqual(self.dry_pass_candidates(hooks), line)
                if not paused:
                    self.assertTrue(got.tasks)

    def test_the_queue_follows_the_users_settings_and_the_hold(self) -> None:
        """SPEC 5.3: the config is the pass's (settings applied, read again), and a task held in hold.json waits."""
        hooks = trigger.Hooks(sources=[Source(self.tasks())])
        before = [t.kind for t in api.queue(self.ctx, hooks, world(), now=NOW).tasks]
        self.assertIn("map", before)
        files.write_json(self.ctx.state / "hold.json", {"map:*": "held for the test"})
        after = api.queue(self.ctx, hooks, world(), now=NOW)
        self.assertNotIn("map", [t.kind for t in after.tasks])
        self.assertTrue(any("held for the test" in line for line in after.held), after.held)

    def test_a_queue_changes_nothing_but_reads_the_settings(self) -> None:
        """SPEC 5.3: building the queue writes no record, no log and no STATUS.md."""
        api.queue(self.ctx, trigger.Hooks(sources=[Source(self.tasks())]), world(), now=NOW)
        self.assertFalse((self.root / "logs").exists())
        self.assertFalse((self.root / "STATUS.md").exists())
        self.assertFalse((self.root / "state" / "runs.json").exists())


class NextChance(unittest.TestCase):
    def test_when_the_spend_zone_opens(self) -> None:
        """SPEC 5.7: the reset less the spend zone, now inside it, nothing with no live window; the zone is the config's."""
        cfg = config.load(None, support.CODE)
        self.assertEqual(cfg["quota"]["spend_zone_minutes"], 60)
        for left, want in ((7200.0, NOW + 3600), (3600.0, NOW), (3599.0, NOW), (1.0, NOW), (0.0, None), (-5.0, None)):
            with self.subTest(left=left):
                self.assertEqual(api.next_chance(cfg, Reading(Window(10.0, NOW + left), None, NOW), NOW), want)
        cfg["quota"]["spend_zone_minutes"] = 90
        self.assertEqual(api.next_chance(cfg, Reading(Window(10.0, NOW + 7200), None, NOW), NOW), NOW + 1800)

    def test_no_window_no_chance(self) -> None:
        """SPEC 5.7: no reading, or a reading with no 5-hour window (only the week's), gives None."""
        cfg = config.load(None, support.CODE)
        self.assertIsNone(api.next_chance(cfg, None, NOW))
        self.assertIsNone(api.next_chance(cfg, Reading(None, Window(1.0, NOW + DAY), NOW), NOW))


class NowRunning(Fixture):
    def test_only_live_runs_of_both_lanes(self) -> None:
        """SPEC 5.7: a lane's current file is kept while its pid lives; a dead pid, a broken file or no pid drops the lane."""
        runs.write_current(self.ctx, "main", {"pid": os.getpid(), "run_id": "20270113-120000-execute", "kind": "execute"})
        runs.write_current(self.ctx, "reply", {"pid": os.getpid(), "run_id": "20270113-120100-reply", "kind": "reply"})
        self.assertEqual(list(api.now_running(self.ctx)), ["main", "reply"])
        runs.write_current(self.ctx, "reply", {"pid": dead_pid(), "run_id": "20270113-120100-reply"})
        self.assertEqual(list(api.now_running(self.ctx)), ["main"])
        for pid in (True, "12", None, -1, 0, 1.5):
            runs.write_current(self.ctx, "main", {"pid": pid, "run_id": "20270113-120000-execute"})
            self.assertEqual(api.now_running(self.ctx), {}, pid)
        files.write_text(runs.current_path(self.ctx, "main"), "{ not json")
        self.assertEqual(api.now_running(self.ctx), {})

    def test_nothing_running(self) -> None:
        """SPEC 5.7: no current file is no run."""
        self.assertEqual(api.now_running(self.ctx), {})


class Starts(Fixture):
    BASE = ["-m", "thinkerer", "pass", "--data"]

    def test_do_it_now_is_one_list_never_a_shell_line(self) -> None:
        """SPEC 5.7: the target stays one list item whatever it holds (quotes, spaces, a leading dash with a space)."""
        seen: list[list[str]] = []
        for target in ("demo/w1", "a b 'c' \"d\" & e | f > g", "- an inbox line", "%PATH% $(x) `y`"):
            api.start_task(self.ctx, "execute", target, spawn=seen.append)
            self.assertEqual(seen[-1][1:], [*self.BASE, str(self.root), "--soon", "ui", "--force", "--only", "execute",
                                            "--target", target])

    def test_every_kind_of_the_command_line_is_accepted(self) -> None:
        """SPEC 5.7: each of v1's 14 kinds and v2's wishes and learn starts a pass; the reply lane is not started this way."""
        from thinkerer import __main__ as cli
        seen: list[list[str]] = []
        for kind in cli.TASK_KINDS:
            api.start_task(self.ctx, kind, "x", spawn=seen.append)
        self.assertEqual(len(seen), 16)
        with self.assertRaises(ValueError):
            api.start_task(self.ctx, "reply", "x", spawn=seen.append)

    def test_what_is_started_passes_the_command_line_check(self) -> None:
        """SPEC 5.7: the command line `start_task` and `start_pass` make is one `pass` accepts."""
        from thinkerer import __main__ as cli
        seen: list[list[str]] = []
        api.start_task(self.ctx, "audit", "demo", spawn=seen.append)
        api.start_pass(self.ctx, "wake", spawn=seen.append)
        for command in seen:
            args = cli.build_parser().parse_args(command[3:])
            self.assertIsNone(cli.check_pass(args), command)

    def test_bad_requests_start_nothing(self) -> None:
        """SPEC 5.7: an unknown kind, a target that isn't text, is empty or runs past one line, or an unknown reason."""
        seen: list[list[str]] = []
        for kind, target in (("", "x"), ("EXECUTE", "x"), ("execute;x", "x"), ("execute", ""), ("execute", "  "),
                             ("execute", "a\nb"), ("execute", "a\r\nb"), ("execute", "a\x00b"), ("execute", "x" * 401),
                             ("execute", None), ("execute", 5), (None, "x")):
            with self.subTest(kind=kind, target=target):
                with self.assertRaises(ValueError):
                    api.start_task(self.ctx, kind, target, spawn=seen.append)         # type: ignore[arg-type]
        for why in ("", "later", "UI", "ui; rm", None):
            with self.subTest(why=why):
                with self.assertRaises(ValueError):
                    api.start_pass(self.ctx, why, spawn=seen.append)                   # type: ignore[arg-type]
        self.assertEqual(seen, [])

    def test_a_pass_for_each_reason(self) -> None:
        """SPEC 5.7: `start_pass` starts `pass --data <root> --soon <why>`, `ui` by default."""
        seen: list[list[str]] = []
        api.start_pass(self.ctx, spawn=seen.append)
        for why in ("now", "ui", "chain", "wake", "message"):
            api.start_pass(self.ctx, why, spawn=seen.append)
        self.assertEqual(seen[0][1:], [*self.BASE, str(self.root), "--soon", "ui"])
        self.assertEqual([c[-1] for c in seen], ["ui", "now", "ui", "chain", "wake", "message"])

    def test_the_default_spawn_is_detached_from_v2s_folder(self) -> None:
        """SPEC 5.7: with no `spawn`, a detached process without a window starts in v2's folder, with no console streams;
        a refused breakaway flag is tried again without it, and two refusals raise."""
        calls: list[dict[str, Any]] = []

        def popen(command: list[str], **kw: Any) -> None:
            calls.append({"command": command, **kw})
            if kw["creationflags"] & trigger.BREAKAWAY:
                raise OSError("no breakaway")

        api.detach(self.ctx, ["x", "y"], popen=popen)
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[0]["creationflags"] & trigger.BREAKAWAY)
        self.assertFalse(calls[1]["creationflags"] & trigger.BREAKAWAY)
        for call in calls:
            self.assertEqual(call["command"], ["x", "y"])
            self.assertEqual(call["cwd"], str(support.CODE))
            self.assertEqual((call["stdin"], call["stdout"], call["stderr"]), (subprocess.DEVNULL,) * 3)
            self.assertTrue(call["creationflags"] & trigger.NO_WINDOW and call["creationflags"] & trigger.DETACHED)

        def refuse(command: list[str], **kw: Any) -> None:
            raise OSError("no")

        with self.assertRaises(OSError):
            api.detach(self.ctx, ["x"], popen=refuse)

    def test_the_program_is_pythonw_beside_python(self) -> None:
        """SPEC 5.7: the command starts with pythonw.exe beside the running Python when it is there, else the Python itself."""
        seen: list[list[str]] = []
        api.start_pass(self.ctx, spawn=seen.append)
        pythonw = schedule.default_pythonw()
        self.assertEqual(seen[0][0], str(pythonw) if pythonw.exists() else sys.executable)


class Pause(Fixture):
    def test_pause_writes_one_file_and_ends_run_now(self) -> None:
        """SPEC 5.7: pause writes PAUSE and clears Run now; paused is whether the file exists; pausing twice is fine."""
        state.set_run_now(self.ctx, None, NOW)
        self.assertFalse(api.paused(self.ctx))
        api.pause(self.ctx)
        api.pause(self.ctx)
        self.assertEqual(sorted(p.name for p in self.root.iterdir() if p.is_file()), ["PAUSE"])
        self.assertTrue(api.paused(self.ctx))
        self.assertIsNone(state.run_now(self.ctx))
        self.assertTrue(trigger.is_paused(self.ctx))

    def test_resume_removes_only_the_pause_file(self) -> None:
        """SPEC 5.7: resume removes PAUSE and leaves Run now's file and the rest alone; with no PAUSE it does nothing."""
        api.resume(self.ctx)
        state.set_run_now(self.ctx, NOW + 3600, NOW)
        api.pause(self.ctx)
        state.set_run_now(self.ctx, NOW + 3600, NOW)
        api.resume(self.ctx)
        self.assertFalse(api.paused(self.ctx))
        self.assertIsNotNone(state.run_now(self.ctx))

    def test_a_broken_pause_file_is_still_a_pause(self) -> None:
        """SPEC 5.7 (silent question 1): whatever PAUSE holds, it exists, so it pauses; resume removes it."""
        for content in ("", "\x00\x01 not text", "{ not json", "paused " * 5000):
            with self.subTest(content=content[:10]):
                (self.root / "PAUSE").write_bytes(content.encode("utf-8"))
                self.assertTrue(api.paused(self.ctx))
                self.assertTrue(trigger.is_paused(self.ctx))
                api.resume(self.ctx)
                self.assertFalse(api.paused(self.ctx))

    def test_a_pause_stops_the_queue_like_the_pass(self) -> None:
        """SPEC 5.7: the pause the page writes is the one the pass reads."""
        api.pause(self.ctx)
        self.assertTrue(trigger.is_paused(self.ctx))


if __name__ == "__main__":
    unittest.main()
