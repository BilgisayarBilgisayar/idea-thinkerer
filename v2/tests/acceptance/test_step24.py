"""Acceptance tests of step 24 (G3 brief, recipe 1.1): a Claude run's process, and Ubuntu's readiness.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
A fake `claude` is a small Python script run with sys.executable: nothing real starts.
"""
import support  # noqa: F401

import json
import subprocess
import sys
import textwrap
import unittest

if not (support.CODE / "steps" / "24-report.md").exists():
    raise unittest.SkipTest("step 24 isn't built yet (no v2\\steps\\24-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import claude, usage, wsl  # noqa: E402
from thinkerer.engine.phases import RunSpec  # noqa: E402
from thinkerer.store import runs  # noqa: E402

NOW = support.NOW

STREAM = '''
import json, sys, time
sys.stdin.read()
def say(msg):
    print(json.dumps(msg), flush=True)
say({"type": "system", "subtype": "init", "session_id": "0123abcd-0000"})
say({"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {
    "five_hour": {"utilization": 0.42, "resetsAt": time.time() + 3600},
    "seven_day": {"utilization": 0.10, "resetsAt": time.time() + 3 * 86400}}}})
say({"type": "assistant", "message": {"content": [{"type": "text", "text": "working"}]}})
'''
FINISH = 'say({"type": "result", "subtype": "success", "is_error": False, "result": "done", "session_id": "0123abcd-0000"})\n'
WAIT_FOR_WRAP_UP = '''
args = sys.argv[1:]
settings = json.load(open(args[args.index("--settings") + 1], encoding="utf-8"))
gate = settings["hooks"]["PreToolUse"][0]["hooks"][0]["args"][1]
for _ in range(400):
    try:
        if json.load(open(gate, encoding="utf-8")).get("mode") == "wrap_up":
            break
    except (OSError, ValueError):
        pass
    time.sleep(0.05)
'''
FOREVER = "time.sleep(60)\n"


def context(root):
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings={}, projects={})


def spec(cwd):
    return RunSpec(kind="execute", prompt="do it", cwd=cwd, tools=["Read", "Edit"], model="sonnet", effort="high",
                   writable=[str(cwd / "*")], wrap_up_writable=[str(cwd / "PROGRESS.md")], wrap_up_message="wrap up",
                   meta={"title": "Step 1", "app": "demo", "work": "w1", "cost_key": "step"})


def fake(root, body):
    path = root / "fake_claude.py"
    path.write_text(STREAM + textwrap.dedent(body), encoding="utf-8")
    return [sys.executable, str(path)]


class Runs(unittest.TestCase):
    def go(self, root, body, **kw):
        ctx = context(root)
        (root / "w").mkdir()
        result = claude.run(ctx, spec(root / "w"), ctx.config, before=None, exe=fake(root, body), watch_user=False,
                            poll=0.05, last_activity=lambda: None, **kw)
        return ctx, result

    def test_a_run_streams_and_finishes(self):
        """Z20: the log is kept, the reading saved, the lane's current file and the run's files are gone."""
        with support.temp_root() as root:
            ctx, r = self.go(root, FINISH)
            self.assertEqual((r.stop, r.reply, r.session_id), ("finished", "done", "0123abcd-0000"))
            self.assertRegex(r.run_id, r"^\d{8}-\d{6}-execute$")
            logs = list(ctx.logs.glob(f"*/{r.run_id}.jsonl"))
            self.assertEqual(len(logs), 1)
            first = json.loads(logs[0].read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(set(first), {"t", "msg"})
            saved = usage.load(ctx.state)
            self.assertEqual((saved.five_hour.util, saved.seven_day.util), (42.0, 10.0))
            self.assertIsNone(runs.read_current(ctx, "main"))
            self.assertFalse((ctx.state / "run-files" / r.run_id).exists())

    def test_a_run_is_wrapped_up(self):
        """The wrap-up test timer sets the gate to wrap_up; the run ends with a wrap-up stop."""
        with support.temp_root() as root:
            ctx, r = self.go(root, WAIT_FOR_WRAP_UP + FINISH, test_wrap_after=0.3)
            self.assertEqual(r.stop, "wrap-up: test: forced wrap-up after 0.3 s")
            self.assertIsNone(runs.read_current(ctx, "main"))

    def test_a_run_is_killed(self):
        """Z21: the kill test timer ends the process tree; nothing of the run is left behind."""
        with support.temp_root() as root:
            ctx, r = self.go(root, FOREVER, test_kill_after=0.3)
            self.assertEqual(r.stop, "killed: test: forced kill after 0.3 s")
            self.assertIsNone(runs.read_current(ctx, "main"))
            self.assertFalse((ctx.state / "run-files" / r.run_id).exists())

    def test_no_claude(self):
        """A missing program is an error stop before anything is written, never a try."""
        with support.temp_root() as root:
            ctx = context(root)
            (root / "w").mkdir()
            r = claude.run(ctx, spec(root / "w"), ctx.config, before=None, exe=[str(root / "missing.exe")],
                           watch_user=False, poll=0.05, last_activity=lambda: None)
            self.assertTrue(r.stop.startswith("error: "), r.stop)
            self.assertIsNone(runs.read_current(ctx, "main"))


class Commands(unittest.TestCase):
    def test_what_a_run_ran(self):
        """B027, B028: the Bash commands from the log, with how they ended; the record keeps the last 30."""
        with support.temp_root() as root:
            log = root / "run.jsonl"
            lines = [{"t": 1, "msg": {"type": "assistant", "message": {"content": [
                         {"type": "tool_use", "id": "a", "name": "Bash", "input": {"command": "pytest"}},
                         {"type": "tool_use", "id": "b", "name": "Bash", "input": {"command": "ls"}},
                         {"type": "tool_use", "id": "c", "name": "Read", "input": {"file_path": "x"}}]}}},
                     {"t": 2, "msg": {"type": "user", "message": {"content": [
                         {"type": "tool_result", "tool_use_id": "a", "is_error": True},
                         {"type": "tool_result", "tool_use_id": "b"}]}}}]
            log.write_text("\n".join(json.dumps(x) for x in lines) + "\nnot json\n", encoding="utf-8")
            got = claude.bash_commands(log)
            self.assertEqual(got, [{"cmd": "pytest", "ok": False}, {"cmd": "ls", "ok": True}])
            self.assertEqual(claude.bash_commands(root / "missing.jsonl"), [])
        rec = claude.command_record([{"cmd": "x" * 300, "ok": True}] + [{"cmd": f"c{i}", "ok": False} for i in range(40)])
        self.assertEqual((rec["ran"], rec["failed"], len(rec["last"])), (41, 40, 30))
        self.assertEqual(rec["last"][-1], {"cmd": "c39", "ok": False})
        short = claude.command_record([{"cmd": "x" * 300, "ok": None}])["last"][0]["cmd"]
        self.assertEqual((len(short), short[-1]), (200, "…"))
        self.assertIsNone(claude.command_record([]))


ANSWER = b"home=/home/u\nclaude=yes\nbwrap=yes\nsocat=yes\npython3=yes\nlogin=1800000000\n"


class Readiness(unittest.TestCase):
    def test_the_verdicts(self):
        """R026, R027: v1's reasons, in v1's order; an expired login stays expired until a new one."""
        ok = wsl.parse_check(ANSWER.decode())
        self.assertEqual(wsl.verdict(ok), (True, ""))
        self.assertEqual(wsl.verdict({}), (False, "Ubuntu didn't start"))
        self.assertEqual(wsl.verdict({**ok, "claude": "no"}), (False, "Claude Code isn't installed in Ubuntu"))
        self.assertEqual(wsl.verdict({**ok, "socat": "no"}),
                         (False, "the sandbox's tools (bubblewrap and socat) are missing in Ubuntu"))
        self.assertEqual(wsl.verdict({**ok, "python3": "no"}), (False, "python3 is missing in Ubuntu (the run gate needs it)"))
        no_login = {k: v for k, v in ok.items() if k != "login"}
        self.assertEqual(wsl.verdict(no_login), (False, "Claude Code in Ubuntu isn't logged in"))
        self.assertEqual(wsl.verdict(ok, {"login_failed": 1800000000}), (False, "Claude Code's login in Ubuntu has expired"))
        self.assertEqual(wsl.verdict(ok, {"login_failed": 1700000000}), (True, ""))

    def test_the_check_is_saved_and_reused(self):
        """R025: the answer goes to state\\ubuntu.json and is trusted for 10 minutes when ready."""
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, ANSWER, b"")

        with support.temp_root() as root:
            ctx = context(root)
            st = wsl.check(ctx, NOW, run=run)
            self.assertEqual((st["ready"], st["home"], st["claude"], st["checked"]),
                             (True, "/home/u", "/home/u/.local/bin/claude", NOW))
            self.assertEqual(wsl.cached(ctx)["home"], "/home/u")
            wsl.status(ctx, NOW + 599, run=run)
            self.assertEqual(len(calls), 1)
            wsl.status(ctx, NOW + 600, run=run)
            self.assertEqual(len(calls), 2)
            wsl.login_failed(ctx, NOW + 700)
            self.assertEqual(wsl.cached(ctx)["why"], "Claude Code's login in Ubuntu has expired")
            self.assertFalse(wsl.cached(ctx)["ready"])
            (ctx.state / "ubuntu.json").write_text("{broken", encoding="utf-8")
            self.assertEqual(wsl.cached(ctx), {})


if __name__ == "__main__":
    unittest.main()
