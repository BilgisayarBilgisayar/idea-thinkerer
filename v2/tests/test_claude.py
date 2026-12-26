"""A Claude run: engine\\claude.py (G3 brief, steps 23 and 24). Step 23: v1's tests for the settings of a run in Ubuntu and
on Windows, the env hook, the command line and the logged-out test, rebuilt on the per-run files (call 8), plus the brief's
extra cases: a run id that can't leave `run-files`, a second run with the same id, paths with spaces, the gate's keys.
Those start no process. Step 24 (from `STREAM` on): the process, with a fake `claude` (a small Python script the test
writes and runs with sys.executable, or a fake `popen`), v1's B027 and B028 cases, the kill, the probe. Nothing real
starts: no claude, no wsl.exe (`wsl.stop_runs` is replaced where an Ubuntu run is killed)."""
import support  # noqa: F401

import json
import os
import shlex
import subprocess
import sys
import textwrap
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import claude, usage, watch, wsl
from thinkerer.engine.phases import RunResult, RunSpec
from thinkerer.engine.usage import Reading, Window
from thinkerer.store import files, runs

RUN_ID = "20270113-120000-execute"
UBUNTU = {"distro": "Ubuntu-24.04", "claude": "/home/u/.local/bin/claude", "home": "/home/u"}


def context(root: Path) -> Context:
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings={}, projects={})


def spec(cwd: Path, **kw: object) -> RunSpec:
    base: dict[str, object] = dict(
        kind="execute", prompt="p", cwd=cwd, tools=["Read", "Bash"], model="sonnet", effort="high", writable=[],
        wrap_up_writable=[], wrap_up_message="stop",
        protected=[str(cwd / "item.json"), str(cwd / "patches" / "*"), str(cwd / "app" / ".git" / "*"),
                   str(cwd / "GUIDE-CHANGE.md"), str(cwd / "design" / "*.png")])
    base.update(kw)
    return RunSpec(**base)  # type: ignore[arg-type]


class Files(unittest.TestCase):
    def test_a_run_id_that_leaves_the_folder_is_refused(self) -> None:
        """R031 (call 8, silent question 2): a name with .. or a path is a ValueError, and nothing is made."""
        with support.temp_root() as root:
            ctx = context(root)
            for bad in ("..", "../x", "a/b", "C:\\x", "", "..\\x", "con"):
                with self.assertRaises(ValueError, msg=bad):
                    claude.run_files(ctx, bad)
            self.assertEqual(list((ctx.state / "run-files").iterdir()), [])

    def test_two_runs_have_two_folders_and_removing_one_keeps_the_other(self) -> None:
        """R031 (call 8): the two lanes never share a file; a folder already gone is fine to remove again."""
        with support.temp_root() as root:
            ctx = context(root)
            a = claude.run_files(ctx, RUN_ID)
            b = claude.run_files(ctx, "20270113-120001-execute")
            self.assertNotEqual(a.folder, b.folder)
            claude.write_run_files(ctx, spec(root / "w"), a)
            claude.remove_run_files(a)
            claude.remove_run_files(a)
            self.assertFalse(a.folder.exists())
            self.assertTrue(b.folder.is_dir())

    def test_the_files_are_written_and_the_gate_is_open(self) -> None:
        """R031, R032: settings.json and gate.json hold what run_settings and gate_state say."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            sp = spec(root / "w", shell=True, shell_allow=["^git status$"], writable=["x"], wrap_up_writable=["y"])
            claude.write_run_files(ctx, sp, f)
            self.assertEqual(json.loads(f.settings.read_text(encoding="utf-8")), claude.run_settings(ctx, sp, f))
            gate = json.loads(f.gate.read_text(encoding="utf-8"))
            self.assertEqual(gate, {"mode": "open", "writable": ["x"], "wrap_up_writable": ["y"],
                                    "protected": sp.protected, "shell_allow": ["^git status$"],
                                    "wrap_up_message": "stop", "shell": "sandboxed"})
            self.assertNotIn("shell", claude.gate_state(spec(root / "w")))

    def test_hook_python_is_python_exe_when_there_is_one(self) -> None:
        """R032: a Windows run's hook is a .exe that has stdout."""
        exe = Path(claude.hook_python())
        self.assertEqual(exe.parent, Path(sys.executable).parent)
        self.assertTrue(exe.exists())


class Settings(unittest.TestCase):
    def test_the_settings_of_a_run_in_ubuntu(self) -> None:
        """R031: v1's test_the_settings_of_a_run_in_ubuntu with the run's own gate file."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            cwd = root / "lab" / "a"
            s = claude.run_settings(ctx, spec(cwd, ubuntu=True, network=wsl.NETWORK_OPEN), f)
            hook = s["hooks"]["PreToolUse"][0]["hooks"][0]
            self.assertEqual(hook["command"], "python3")
            self.assertEqual(hook["args"], [wsl.to_linux(support.CODE / "hooks" / "gate.py"), wsl.to_linux(f.gate)])
            sb = s["sandbox"]
            self.assertEqual((sb["enabled"], sb["failIfUnavailable"], sb["allowUnsandboxedCommands"]),
                             (True, True, False))
            self.assertEqual(sb["network"], wsl.NETWORK_OPEN)
            self.assertEqual(sb["filesystem"]["denyWrite"], [
                wsl.to_linux(cwd / "item.json"), wsl.to_linux(cwd / "patches"), wsl.to_linux(cwd / "app" / ".git"),
                wsl.to_linux(cwd / "GUIDE-CHANGE.md")])
            self.assertTrue(s["permissions"]["blockReadsOutsideWorkingDirectories"])
            self.assertTrue(s["permissions"]["blockWritesOutsideWorkingDirectories"])

    def test_no_network_rule_means_no_internet(self) -> None:
        """R031: an Ubuntu run with no network rule reaches no site."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            sb = claude.run_settings(ctx, spec(root / "w", ubuntu=True), f)["sandbox"]
            self.assertEqual(sb["network"], {"allowedDomains": [], "strictAllowlist": True})

    def test_a_windows_run_has_no_sandbox_settings(self) -> None:
        """R032: no sandbox block, no outside-folder blocks, no SessionStart hook even with an env file; a .exe hook."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            s = claude.run_settings(ctx, spec(root / "w", env_file="/mnt/c/e.sh"), f)
            self.assertNotIn("sandbox", s)
            self.assertNotIn("blockReadsOutsideWorkingDirectories", s["permissions"])
            self.assertNotIn("SessionStart", s["hooks"])
            self.assertTrue(s["hooks"]["PreToolUse"][0]["hooks"][0]["command"].lower().endswith(".exe"))

    def test_the_hook_that_sources_the_env_file(self) -> None:
        """R006: an Ubuntu run with an env file gets a SessionStart hook; without one, none."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            with_env = claude.run_settings(ctx, spec(root / "w", ubuntu=True, env_file="/mnt/c/a b/env.sh"), f)
            self.assertEqual(with_env["hooks"]["SessionStart"], [{"hooks": [claude.env_hook("/mnt/c/a b/env.sh")]}])
            self.assertIn("PreToolUse", with_env["hooks"])
            without = claude.run_settings(ctx, spec(root / "w", ubuntu=True), f)
            self.assertNotIn("SessionStart", without["hooks"])

    def test_the_hook_names_the_script(self) -> None:
        """R006: the hook appends `. '<env.sh>'` to $CLAUDE_ENV_FILE; a path with a quote or a space stays one word."""
        hook = claude.env_hook("/mnt/c/it's here/env.sh")
        self.assertEqual((hook["type"], hook["command"], hook["timeout"]), ("command", "sh", 10))
        self.assertIn("CLAUDE_ENV_FILE", hook["args"][1])
        self.assertEqual(shlex.split(hook["args"][-1]), [".", "/mnt/c/it's here/env.sh"])

    def test_the_rules_come_from_the_spec_and_are_copies(self) -> None:
        """R031, silent question 2: the deny and allow lists are the spec's, and changing the settings leaves the spec alone."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            sp = spec(root / "w", deny=["Read(//c/x/**)"], allow=["Bash(ls)"])
            s = claude.run_settings(ctx, sp, f)
            s["permissions"]["deny"].append("more")
            self.assertEqual(sp.deny, ["Read(//c/x/**)"])
            self.assertEqual(claude.run_settings(ctx, sp, f)["permissions"],
                             {"deny": ["Read(//c/x/**)"], "allow": ["Bash(ls)"]})

    def test_paths_for_rules(self) -> None:
        """R031: the drive letter in lower case after //; a space stays in the path (no shell)."""
        self.assertEqual(claude.rule_path("C:\\a\\b"), "//c/a/b")
        self.assertEqual(claude.rule_path("D:/x y/z"), "//d/x y/z")

    def test_protected_paths_in_the_sandbox(self) -> None:
        """R031: a folder's wildcard stands for the folder; a pattern with another wildcard is left to the gate; a
        path with spaces is one item."""
        self.assertEqual(claude.sandbox_deny_write(["C:\\w x\\a\\*", "C:\\w x\\b.md", "C:\\w x\\d\\*.png", "C:\\w\\q?"]),
                         ["/mnt/c/w x/a", "/mnt/c/w x/b.md"])
        self.assertEqual(claude.sandbox_deny_write([]), [])


class CommandLine(unittest.TestCase):
    def test_a_run_in_ubuntu_starts_through_wsl_with_ubuntu_paths(self) -> None:
        """R029: wsl.exe in the run's folder, the settings file, extra folders and the plugin as Ubuntu paths."""
        with support.temp_root() as root:
            ctx = context(root)
            f = claude.run_files(ctx, RUN_ID)
            sp = spec(root / "w", ubuntu=True, add_dirs=[Path("C:\\x")], plugin_dir=Path("C:\\p q"))
            cmd = claude.command([sys.executable], sp, f, UBUNTU)
            self.assertEqual(cmd[:7], ["wsl.exe", "-d", "Ubuntu-24.04", "--cd", wsl.to_linux(root / "w"), "-e",
                                       "/home/u/.local/bin/claude"])
            self.assertEqual(cmd[cmd.index("--settings") + 1], wsl.to_linux(f.settings))
            self.assertEqual(cmd[cmd.index("--add-dir") + 1], "/mnt/c/x")
            self.assertEqual(cmd[cmd.index("--plugin-dir") + 1], "/mnt/c/p q")
            self.assertIn("--restricted", cmd)
            self.assertNotIn(sys.executable, cmd)

    def test_an_ubuntu_run_without_ubuntus_state_is_an_error(self) -> None:
        """R029: Claude's place in Ubuntu isn't known yet: a ValueError, never a command that can't start."""
        with support.temp_root() as root:
            f = claude.run_files(context(root), RUN_ID)
            with self.assertRaises(ValueError):
                claude.command([sys.executable], spec(root / "w", ubuntu=True), f, None)

    def test_a_windows_run_is_unchanged(self) -> None:
        """R030: the program and its leading arguments, then -p and the run's own settings file."""
        with support.temp_root() as root:
            f = claude.run_files(context(root), RUN_ID)
            cmd = claude.command([r"C:\claude.exe"], spec(root / "w", plugin_dir=root / "pl"), f, None)
            self.assertEqual(cmd[:2], [r"C:\claude.exe", "-p"])
            self.assertEqual(cmd[cmd.index("--settings") + 1], str(f.settings))
            self.assertEqual(cmd[cmd.index("--plugin-dir") + 1], str(root / "pl"))
            self.assertEqual(cmd[cmd.index("--tools") + 1], "Read,Bash")
            self.assertEqual(cmd[cmd.index("--permission-mode") + 1], "acceptEdits")

    def test_a_base_keeps_its_transcript_and_a_copy_forks_it(self) -> None:
        """R024: v1's test: a persisted base drops --no-session-persistence; a copy resumes and forks; base flags stay."""
        with support.temp_root() as root:
            f = claude.run_files(context(root), RUN_ID)
            exe = [r"C:\claude.exe"]
            plain = claude.command(exe, spec(root / "w"), f, None)
            self.assertIn("--no-session-persistence", plain)
            self.assertNotIn("--resume", plain)
            base = claude.command(exe, spec(root / "w", persist=True), f, None)
            self.assertNotIn("--no-session-persistence", base)
            self.assertIn("--restricted", base)
            copy = claude.command(exe, spec(root / "w", resume="abc-1"), f, None)
            self.assertEqual(copy[-3:], ["--resume", "abc-1", "--fork-session"])
            self.assertIn("--no-session-persistence", copy)
            self.assertIn("--no-session-persistence", claude.BASE_FLAGS)     # the shared list is never changed

    def test_no_effort_no_flag(self) -> None:
        """R030: an empty effort adds no --effort."""
        with support.temp_root() as root:
            f = claude.run_files(context(root), RUN_ID)
            self.assertNotIn("--effort", claude.command(["c"], spec(root / "w", effort=None), f, None))
            self.assertNotIn("--effort", claude.command(["c"], spec(root / "w", effort=""), f, None))


class LoggedOut(unittest.TestCase):
    def test_a_logged_out_run_is_recognised(self) -> None:
        """R028: v1's test: a failed run asking for a login; not a run that worked, nor a rate limit."""
        self.assertFalse(claude.logged_out(0, {}, ""))
        self.assertFalse(claude.logged_out(None, {}, "oauth token has expired"))
        self.assertTrue(claude.logged_out(1, {"is_error": True, "result": "Please run /login"}, ""))
        self.assertTrue(claude.logged_out(1, {"is_error": True, "result": "Invalid API key"}, ""))
        self.assertTrue(claude.logged_out(1, {}, "error: OAuth token has expired"))
        self.assertTrue(claude.logged_out(0, {"is_error": True, "result": "Not logged in"}, ""))
        self.assertFalse(claude.logged_out(1, {"is_error": True, "result": "rate limit reached"}, "429"))
        self.assertFalse(claude.logged_out(1, {"is_error": True, "result": "the step failed"}, ""))

    def test_only_the_end_of_stderr_is_read(self) -> None:
        """R028: a login phrase far back in a long stderr (more than 2,000 characters from the end) isn't one."""
        self.assertFalse(claude.logged_out(1, {}, "please run /login" + "x" * 2500))
        self.assertTrue(claude.logged_out(1, {}, "x" * 2500 + "please run /login"))


# ---- step 24: the process ----------------------------------------------------------------------

STREAM = """
import json, os, sys, time
def say(msg):
    print(json.dumps(msg), flush=True)
def begin(sandbox=None):
    init = {"type": "system", "subtype": "init", "session_id": "0123abcd-0000"}
    if sandbox is not None:
        init["sandbox_enabled"] = sandbox
    say(init)
def limits(five=0.42, seven=0.10):
    say({"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {
        "five_hour": {"utilization": five, "resetsAt": time.time() + 3600},
        "seven_day": {"utilization": seven, "resetsAt": time.time() + 3 * 86400}}}})
def finish(**extra):
    say({"type": "result", "subtype": "success", "is_error": False, "result": "done", "session_id": "0123abcd-0000", **extra})
def settings_path():
    args = sys.argv[1:]
    return args[args.index("--settings") + 1]
def state_folder():
    return os.path.dirname(os.path.dirname(os.path.dirname(settings_path())))
def gate_path():
    return json.load(open(settings_path(), encoding="utf-8"))["hooks"]["PreToolUse"][0]["hooks"][0]["args"][1]
def wait_for_wrap_up():
    for _ in range(400):
        try:
            if json.load(open(gate_path(), encoding="utf-8")).get("mode") == "wrap_up":
                return
        except (OSError, ValueError):
            pass
        time.sleep(0.05)
"""


def context(root: Path, clock: Any = time.time) -> Context:
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings={}, projects={},
                   clock=clock)


def fake_exe(root: Path, body: str) -> list[str]:
    script = root / "fake_claude.py"
    script.write_text(STREAM + textwrap.dedent(body), encoding="utf-8")
    return [sys.executable, str(script)]


def via(script: list[str], seen: list[list[str]]) -> Any:
    """A popen that notes the command line it was given and starts the fake script instead."""
    def popen(cmd: list[str], **kw: Any) -> subprocess.Popen[bytes]:
        seen.append(list(cmd))
        return subprocess.Popen(script, **kw)
    return popen


def alive(pid: int) -> bool:
    for _ in range(40):                           # Windows takes a moment to let a killed process go
        if not files.pid_alive(pid):
            return False
        time.sleep(0.05)
    return True


class Go(unittest.TestCase):
    """A run of a fake `claude` in a temporary data folder."""

    def go(self, root: Path, body: str, *, cfg: Any = None, ctx: Context | None = None,
           spec_kw: dict[str, Any] | None = None, **kw: Any) -> tuple[Context, RunResult]:
        ctx = ctx or context(root)
        cwd = root / "w"
        cwd.mkdir(exist_ok=True)
        s = spec(cwd, **{"tools": ["Read", "Edit"], **(spec_kw or {})})
        kw.setdefault("watch_user", False)
        kw.setdefault("last_activity", lambda: None)
        if "exe" not in kw:
            kw["exe"] = fake_exe(root, body)
        before = kw.pop("before", None)
        return ctx, claude.run(ctx, s, ctx.config if cfg is None else cfg, before=before, poll=0.05, **kw)

    def nothing_left(self, ctx: Context, lane: str = "main") -> None:
        self.assertIsNone(runs.read_current(ctx, lane))
        folder = ctx.state / "run-files"
        self.assertEqual(list(folder.glob("*")) if folder.exists() else [], [])


class Process(Go):
    def test_what_the_run_writes_while_it_runs(self) -> None:
        """Z20: the lane's current file has v1's fields plus lane, cost_key and the spec's meta, the log is `{t, msg}`
        lines under logs\\<date>\\, the prompt goes in on stdin, the environment is marked and the CLI's own marks are
        taken out; afterwards the current file and the run's files are gone."""
        body = """
            prompt = sys.stdin.buffer.read().decode("utf-8")
            begin(); limits()
            home = state_folder()
            seen = {"current": json.load(open(os.path.join(home, "current_run.json"), encoding="utf-8")),
                    "reply_file": os.path.exists(os.path.join(home, "current_reply.json")),
                    "prompt": prompt,
                    "env": {k: os.environ.get(k) for k in ("IDLE_RUNNER", "CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")},
                    "gate": json.load(open(gate_path(), encoding="utf-8"))}
            json.dump(seen, open("seen.json", "w", encoding="utf-8"))
            finish()
        """
        meta = {"title": "Step 1", "app": "demo", "work": "w1", "phase": "execute", "cost_key": "step",
                "pid": "meta never wins"}
        with support.temp_root() as root, mock.patch.dict(os.environ, {"CLAUDECODE": "1", "CLAUDE_CODE_ENTRYPOINT": "cli"}):
            ctx, r = self.go(root, body, spec_kw={"prompt": "héllo\nwrite it", "meta": meta})
            self.assertEqual((r.stop, r.reply, r.exit_code), ("finished", "done", 0))
            seen = json.loads((root / "w" / "seen.json").read_text(encoding="utf-8"))
            cur = seen["current"]
            self.assertEqual((cur["run_id"], cur["kind"], cur["lane"], cur["cost_key"], cur["title"], cur["app"], cur["work"]),
                             (r.run_id, "execute", "main", "step", "Step 1", "demo", "w1"))
            self.assertEqual((cur["model"], cur["effort"], cur["cwd"], cur["max_thinking_tokens"], cur["log"]),
                             ("sonnet", "high", str(root / "w"), 60000, r.log))
            self.assertIsInstance(cur["pid"], int)
            self.assertGreater(cur["started"], 0)
            self.assertEqual(seen["prompt"], "héllo\nwrite it")
            self.assertEqual(seen["env"], {"IDLE_RUNNER": "1", "CLAUDECODE": None, "CLAUDE_CODE_ENTRYPOINT": None})
            self.assertFalse(seen["reply_file"])
            self.assertEqual(seen["gate"]["mode"], "open")
            self.assertEqual(Path(r.log).parent.parent, ctx.logs)
            self.assertRegex(Path(r.log).parent.name, r"^\d{4}-\d{2}-\d{2}$")
            self.assertEqual(Path(r.log).name, f"{r.run_id}.jsonl")
            self.nothing_left(ctx)

    def test_a_reply_has_its_own_lane(self) -> None:
        """Z20 (call 8): a run of the reply lane writes `current_reply.json`, leaves the main lane's file alone, and
        clears only its own."""
        body = """
            begin()
            home = state_folder()
            json.dump({"reply": json.load(open(os.path.join(home, "current_reply.json"), encoding="utf-8")),
                       "main": os.path.exists(os.path.join(home, "current_run.json"))}, open("seen.json", "w"))
            finish()
        """
        with support.temp_root() as root:
            ctx = context(root)
            runs.write_current(ctx, "main", {"run_id": "20270101-000000-plan", "kind": "plan"})
            ctx, r = self.go(root, body, ctx=ctx, spec_kw={"lane": "reply"})
            seen = json.loads((root / "w" / "seen.json").read_text(encoding="utf-8"))
            self.assertEqual((seen["reply"]["lane"], seen["reply"]["run_id"], seen["main"]), ("reply", r.run_id, True))
            self.assertIsNone(runs.read_current(ctx, "reply"))
            self.assertEqual((runs.read_current(ctx, "main") or {})["run_id"], "20270101-000000-plan")

    def test_the_cost_key_is_the_kind_unless_the_meta_says_otherwise(self) -> None:
        """Z20 (call 1): a spec whose meta has no cost key still writes one."""
        body = """
            begin()
            text = open(os.path.join(state_folder(), "current_run.json"), encoding="utf-8").read()
            open("cur.json", "w", encoding="utf-8").write(text)
            finish()
        """
        with support.temp_root() as root:
            self.go(root, body, spec_kw={"meta": {"title": "T"}})
            self.assertEqual(json.loads((root / "w" / "cur.json").read_text(encoding="utf-8"))["cost_key"], "execute")

    def test_the_stream_the_result_and_the_usage(self) -> None:
        """Z20: the result's fields, the session, cost and denials, a first reading as `usage_before`, the last as
        `usage_after`, and the saved reading's source."""
        body = ("begin(sandbox=False); limits(0.42); limits(0.50)\n"
                "finish(total_cost_usd=0.25, permission_denials=[{'tool_name': 'Bash'}])\n")
        with support.temp_root() as root:
            ctx, r = self.go(root, body, before=Reading(Window(10.0, time.time() + 900), None, time.time()))
            self.assertEqual((r.usage_before, r.usage_after), (42.0, 50.0))
            self.assertEqual((r.cost_usd, r.denials, r.sandbox_enabled, r.session_id, r.player, r.ubuntu),
                             (0.25, [{"tool_name": "Bash"}], False, "0123abcd-0000", "claude", False))
            saved = usage.load(ctx.state)
            assert saved is not None and saved.five_hour is not None
            self.assertEqual((saved.five_hour.util, saved.source), (50.0, f"run:{r.run_id}"))
            self.assertGreaterEqual(r.ended, r.started)

    def test_no_reading_in_the_stream_keeps_the_decisions(self) -> None:
        """Z20: a run that reports no usage has the decision's reading as its `usage_before` and `usage_after`."""
        with support.temp_root() as root:
            _, r = self.go(root, "begin()\nfinish()\n", before=Reading(Window(33.0, time.time() + 900), None, time.time()))
            self.assertEqual((r.usage_before, r.usage_after), (33.0, 33.0))
            _, r = self.go(root, "begin()\nfinish()\n")
            self.assertEqual((r.usage_before, r.usage_after), (None, None))

    def test_a_result_without_fields_gives_empty_values(self) -> None:
        """Silent question 1: `{"type": "result"}` alone, or with fields of the wrong kind, never raises."""
        with support.temp_root() as root:
            _, r = self.go(root, 'begin()\nsay({"type": "result"})\n')
            self.assertEqual((r.stop, r.reply, r.denials, r.cost_usd, r.session_id),
                             ("finished", "", [], None, "0123abcd-0000"))
            body = ('say({"type": "result", "result": None, "permission_denials": "x", "total_cost_usd": "x", '
                    '"session_id": 5})\n')
            _, r = self.go(root, body)
            self.assertEqual((r.reply, r.denials, r.cost_usd, r.session_id, r.sandbox_enabled), ("", [], None, "", None))
            _, r = self.go(root, 'say({"type": "result", "total_cost_usd": True})\n')
            self.assertIsNone(r.cost_usd)

    def test_lines_that_are_not_json_objects_are_logged_raw(self) -> None:
        """Silent question 1: text, a JSON list or number, a bad byte and a lone surrogate are all logged, and the
        lines after them are read; blank lines are skipped."""
        body = r"""
            begin()
            print("plain text", flush=True)
            print("[1, 2]", flush=True)
            print("7", flush=True)
            print("", flush=True)
            sys.stdout.buffer.write(b"bad \xff byte\n"); sys.stdout.flush()
            print('{"type": "assistant", "message": {"content": [{"type": "text", "text": "\\ud800 lone"}]}}', flush=True)
            finish()
        """
        with support.temp_root() as root:
            _, r = self.go(root, body)
            lines = [json.loads(x) for x in Path(r.log).read_text(encoding="utf-8").splitlines()]
            msgs = [x["msg"] for x in lines]
            self.assertEqual(msgs[1], {"raw": "plain text"})
            self.assertEqual(msgs[2], {"raw": "[1, 2]"})
            self.assertEqual(msgs[3], {"raw": "7"})
            self.assertEqual(msgs[4], {"raw": "bad � byte"})
            self.assertEqual(msgs[5]["type"], "assistant")
            self.assertEqual(msgs[6]["type"], "result")
            self.assertEqual(len(msgs), 7)
            self.assertEqual(r.reply, "done")

    def test_a_long_line_and_many_lines_are_read_as_they_come(self) -> None:
        """Silent question 2: the stream is read line by line; a 3 MB line and a few thousand lines arrive whole."""
        body = """
            begin()
            say({"type": "assistant", "message": {"content": [{"type": "text", "text": "x" * 3_000_000}]}})
            for i in range(3000):
                say({"type": "assistant", "n": i})
            finish()
        """
        with support.temp_root() as root:
            _, r = self.go(root, body)
            lines = Path(r.log).read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 3003)
            self.assertEqual(len(json.loads(lines[1])["msg"]["message"]["content"][0]["text"]), 3_000_000)
            self.assertEqual(r.stop, "finished")

    def test_stderr_keeps_its_last_2000_characters(self) -> None:
        """Silent question 2: a long stderr is cut to its end."""
        body = """
            begin()
            sys.stderr.write("a" * 50000 + "THE END" + "\\n"); sys.stderr.flush()
            finish()
        """
        with support.temp_root() as root:
            _, r = self.go(root, body)
            self.assertEqual(len(r.stderr), 2000)
            self.assertTrue(r.stderr.rstrip().endswith("THE END"))

    def test_the_bash_commands_of_a_run_with_bash(self) -> None:
        """B027: a run that has Bash lists its commands from its log; one without lists none."""
        body = """
            begin()
            say({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "a", "name": "Bash", "input": {"command": "ls"}}]}})
            say({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "a", "is_error": False}]}})
            finish()
        """
        with support.temp_root() as root:
            _, r = self.go(root, body, spec_kw={"tools": ["Read", "Bash"]})
            self.assertEqual(r.commands, [{"cmd": "ls", "ok": True}])
            _, r = self.go(root, body)
            self.assertEqual(r.commands, [])

    def test_a_process_that_never_answers_is_not_a_try(self) -> None:
        """Z20, S029: v1's net_stop through a real exit: no answer from Claude is "never reached"; an error after one is
        "connection lost"; neither is "finished"."""
        with support.temp_root() as root:
            ctx, r = self.go(root, 'sys.stderr.write("getaddrinfo ENOTFOUND api\\n"); sys.exit(1)\n')
            self.assertTrue(r.stop.startswith(f"{watch.UNREACHED} (no internet, or the CLI couldn't start): "), r.stop)
            self.assertEqual(r.exit_code, 1)
            self.nothing_left(ctx)
            body = ('begin(); limits()\nsay({"type": "result", "is_error": True, "result": "Connection error."})\n'
                    'sys.exit(1)\n')
            _, r = self.go(root, body)
            self.assertEqual(r.stop, f"{watch.DISCONNECTED}: Connection error.")

    def test_the_gate_file_is_the_runs_own_and_goes_to_wrap_up(self) -> None:
        """Z20 (call 8): the settings name this run's gate file; the wrap-up writes "wrap_up" there, with the rest of
        the gate kept, and the stop says why."""
        body = """
            begin(); limits()
            wait_for_wrap_up()
            gate = json.load(open(gate_path(), encoding="utf-8"))
            json.dump({"gate": gate, "path": gate_path()}, open("seen.json", "w"))
            finish()
        """
        with support.temp_root() as root:
            _, r = self.go(root, body, test_wrap_after=0.2)
            seen = json.loads((root / "w" / "seen.json").read_text(encoding="utf-8"))
            self.assertEqual(r.stop, "wrap-up: test: forced wrap-up after 0.2 s")
            self.assertEqual(seen["gate"]["mode"], "wrap_up")
            self.assertEqual(seen["gate"]["wrap_up_message"], "stop")
            self.assertTrue(seen["path"].endswith(f"{r.run_id}\\gate.json"), seen["path"])

    def test_a_run_wraps_up_on_pause_and_on_the_user(self) -> None:
        """S025: PAUSE in the data folder, and the user's Claude Code use after the run started, each wrap the run up with
        v1's sentence; the user is not watched when `watch_user` is False, and an older activity is not use."""
        body = "begin(); limits()\nwait_for_wrap_up()\nfinish()\n"
        quick = "begin(); limits()\ntime.sleep(0.6)\nfinish()\n"
        with support.temp_root() as root:
            (root / "PAUSE").write_text("", encoding="utf-8")
            _, r = self.go(root, body)
            self.assertEqual(r.stop, "wrap-up: you paused idle runs")
            (root / "PAUSE").unlink()
            _, r = self.go(root, body, watch_user=True, last_activity=lambda: time.time() + 100)
            self.assertEqual(r.stop, "wrap-up: you started using Claude Code")
            _, r = self.go(root, quick, watch_user=True, last_activity=lambda: time.time() - 1000)
            self.assertEqual(r.stop, "finished")
            _, r = self.go(root, quick, watch_user=False, last_activity=lambda: time.time() + 100)
            self.assertEqual(r.stop, "finished")

    def test_the_default_activity_is_the_users_last(self) -> None:
        """S025: without `last_activity` the run asks `activity.last_activity(ctx)`."""
        with support.temp_root() as root:
            with mock.patch.object(claude.activity, "last_activity", return_value=time.time() + 100) as asked:
                _, r = self.go(root, "begin(); limits()\nwait_for_wrap_up()\nfinish()\n", watch_user=True,
                               last_activity=None)
            self.assertEqual(r.stop, "wrap-up: you started using Claude Code")
            self.assertTrue(asked.called)

    def test_the_limits_come_from_the_config_the_pass_gives(self) -> None:
        """S029: the hard stop of the given `cfg` (not the context's) kills the run, with v1's sentence; so does a
        runaway think."""
        with support.temp_root() as root:
            _, r = self.go(root, "begin(); limits(0.42)\ntime.sleep(60)\n", cfg={"quota": {"hard_stop_at": 30}})
            self.assertEqual(r.stop, "killed: 5-hour usage reached 42%")
            body = 'begin(); say({"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 500})\ntime.sleep(60)\n'
            _, r = self.go(root, body, cfg={"runs": {"max_thinking_tokens": 100}})
            self.assertEqual(r.stop, "killed: runaway: thought about 500 tokens in one go without doing anything")
            self.assertTrue(watch.is_runaway(r.stop))

    def test_a_run_in_ubuntu_without_a_sandbox_is_killed_there_too(self) -> None:
        """Z21, S029: an init without `sandbox_enabled` for a run with Bash is stopped; `wsl.stop_runs` is given Ubuntu's
        state and the run's settings path (as Ubuntu sees it) as the marker; the command was wsl.exe's."""
        st = {"ready": True, "distro": "Ubuntu-24.04", "home": "/home/u", "claude": "/home/u/.local/bin/claude"}
        cmds: list[list[str]] = []
        body = "begin()\ntime.sleep(60)\n"
        with support.temp_root() as root, mock.patch.object(wsl, "stop_runs") as stop_runs:
            ctx, r = self.go(root, body, ubuntu=st, popen=via(fake_exe(root, body), cmds),
                             spec_kw={"ubuntu": True, "tools": ["Read", "Bash"]})
            self.assertEqual(r.stop, f"killed: {watch.NO_SANDBOX}")
            self.assertTrue(r.ubuntu)
            self.assertEqual(cmds[0][:5], ["wsl.exe", "-d", "Ubuntu-24.04", "--cd", wsl.to_linux(root / "w")])
            (call,) = stop_runs.call_args_list
            self.assertEqual(call.args[0], st)
            self.assertEqual(call.args[1], wsl.to_linux(ctx.state / "run-files" / r.run_id / "settings.json"))
            self.nothing_left(ctx)

    def test_a_run_in_ubuntu_with_a_sandbox_runs(self) -> None:
        """Z20: the sandbox flag is kept in the result and the run finishes."""
        st = {"ready": True, "distro": "Ubuntu-24.04", "home": "/home/u", "claude": "/home/u/.local/bin/claude"}
        body = "begin(sandbox=True); limits()\nfinish()\n"
        with support.temp_root() as root:
            _, r = self.go(root, body, ubuntu=st, popen=via(fake_exe(root, body), []),
                           spec_kw={"ubuntu": True, "tools": ["Read", "Bash"]})
            self.assertEqual((r.stop, r.sandbox_enabled, r.ubuntu), ("finished", True, True))

    def test_a_run_that_counts_as_never_reached_names_no_model(self) -> None:
        """E67: also when an answer came before the login ended; the same end on Windows is an error after an answer."""
        st = {"ready": True, "distro": "Ubuntu-24.04", "home": "/home/u", "claude": "/home/u/.local/bin/claude"}
        body = ('begin()\nsay({"type": "assistant", "message": {"model": "claude-sonnet-9-1", "content": []}})\n'
                'say({"type": "result", "is_error": True, "result": "Please run /login"})\nsys.exit(1)\n')
        with support.temp_root() as root:
            _, r = self.go(root, body, ubuntu=st, popen=via(fake_exe(root, body), []), spec_kw={"ubuntu": True})
            self.assertEqual((r.stop.startswith(runs.UNREACHED), r.model_id), (True, None))
            _, r = self.go(root, body)
            self.assertEqual((r.stop.startswith(runs.UNREACHED), r.model_id), (False, "claude-sonnet-9-1"))

    def test_a_logged_out_ubuntu_run_marks_ubuntu_not_ready(self) -> None:
        """R028, R027: a failed run that asks for a login is v1's stop, and `wsl.login_failed` saves the time of the
        context's clock to `ubuntu.json`."""
        st = {"ready": True, "distro": "Ubuntu-24.04", "home": "/home/u", "claude": "/home/u/.local/bin/claude"}
        body = ('begin(); limits()\nsay({"type": "result", "is_error": True, "result": "Invalid API key - Please run /login"})\n'
                'sys.exit(1)\n')
        with support.temp_root() as root:
            ctx = context(root, support.fixed_clock())
            _, r = self.go(root, body, ctx=ctx, ubuntu=st, popen=via(fake_exe(root, body), []), spec_kw={"ubuntu": True})
            self.assertEqual(r.stop, f"{watch.UNREACHED}: Claude Code's login in Ubuntu has expired. {wsl.LOGIN_HELP}")
            saved = wsl.cached(ctx)
            self.assertEqual((saved["ready"], saved["login_failed"], saved["checked"]), (False, support.NOW, support.NOW))
            _, r = self.go(root, body)                  # not a run in Ubuntu: only a failed run
            self.assertNotIn("login in Ubuntu", r.stop)

    def test_an_ubuntu_that_is_not_ready_is_an_error_before_anything_is_written(self) -> None:
        """Z20: v1's stop; no current file, no run files, no log. A ready Ubuntu without Claude's place is the same."""
        with support.temp_root() as root:
            ctx, r = self.go(root, "finish()\n", ubuntu={"ready": False, "why": "python3 is missing"},
                             spec_kw={"ubuntu": True})
            self.assertEqual(r.stop, f"{watch.UNREACHED}: Ubuntu isn't ready (python3 is missing)")
            self.assertTrue(r.ubuntu)
            self.nothing_left(ctx)
            self.assertEqual(list(ctx.logs.rglob("*.jsonl")) if ctx.logs.exists() else [], [])
            ctx, r = self.go(root, "finish()\n", ubuntu={"ready": True, "distro": "Ubuntu-24.04"}, spec_kw={"ubuntu": True})
            self.assertTrue(r.stop.startswith(f"{watch.UNREACHED}: Ubuntu isn't ready (Claude Code's place"), r.stop)
            self.nothing_left(ctx)
            self.assertEqual(list(ctx.logs.rglob("*.jsonl")), [])

    def test_an_ubuntu_run_asks_the_check_with_the_contexts_clock(self) -> None:
        """Silent question 6: without a given state the run uses `wsl.status(ctx, ctx.clock())`."""
        with support.temp_root() as root:
            ctx = context(root, support.fixed_clock())
            with mock.patch.object(wsl, "status", return_value={"ready": False, "why": "no"}) as asked:
                _, r = self.go(root, "finish()\n", ctx=ctx, spec_kw={"ubuntu": True})
            asked.assert_called_once_with(ctx, support.NOW)
            self.assertIn("Ubuntu isn't ready (no)", r.stop)


class CannotStart(Go):
    def test_a_missing_program_is_an_error_and_nothing_is_written(self) -> None:
        """Z20: an explicit program that isn't there, an empty one, a blank one and no bundled claude.exe all give
        v1's stop."""
        with support.temp_root() as root:
            for exe in ([str(root / "missing.exe")], [], [""]):
                ctx, r = self.go(root, "", exe=exe)
                self.assertEqual(r.stop, "error: no claude.exe under .vscode\\extensions")
                self.nothing_left(ctx)
            with mock.patch.object(claude.activity, "find_claude", return_value=None):
                ctx, r = self.go(root, "", exe=None)
            self.assertEqual(r.stop, claude.NO_CLAUDE)
            self.assertIsNone(r.usage_before)

    def test_the_bundled_program_is_used_when_none_is_given(self) -> None:
        """Z20: `exe=None` is the newest bundled claude.exe (found by `activity.find_claude`); `exe` is the program and
        its leading arguments."""
        with support.temp_root() as root:
            cmds: list[list[str]] = []
            fake = root / "claude.exe"
            fake.write_text("", encoding="utf-8")
            script = fake_exe(root, "finish()\n")
            with mock.patch.object(claude.activity, "find_claude", return_value=fake):
                self.go(root, "", exe=None, popen=via(script, cmds))
            self.assertEqual(cmds[0][:2], [str(fake), "-p"])
            cmds.clear()
            self.go(root, "", exe=[sys.executable, "-X", "utf8"], popen=via(script, cmds))
            self.assertEqual(cmds[0][:4], [sys.executable, "-X", "utf8", "-p"])

    def test_a_process_that_cannot_start_is_an_error(self) -> None:
        """Z20: an OSError from `popen` (a missing folder, a refusal) is an error stop; the run's files and log are
        removed; no current file."""
        for error in (FileNotFoundError(2, "The system cannot find the file"), PermissionError("denied")):
            def refuse(cmd: list[str], **kw: Any) -> subprocess.Popen[bytes]:
                raise error
            with support.temp_root() as root:
                ctx, r = self.go(root, "", popen=refuse, exe=[sys.executable])
                self.assertTrue(r.stop.startswith("error: Claude Code could not be started ("), r.stop)
                self.nothing_left(ctx)
                self.assertEqual(list(ctx.logs.rglob("*.jsonl")), [])
                self.assertIsNone(r.exit_code)

    def test_a_run_that_cannot_make_its_files_is_an_error(self) -> None:
        """Z20: a run id that can't be a folder name (a kind with a slash) is an error stop, nothing left behind."""
        with support.temp_root() as root:
            ctx, r = self.go(root, "finish()\n", spec_kw={"kind": "a/b"})
            self.assertTrue(r.stop.startswith("error: bad run id"), r.stop)
            self.nothing_left(ctx)

    def test_a_clashing_run_id_waits_for_the_next_second(self) -> None:
        """Call 14: a run whose id's folder exists takes the next second's id; the other run's folder is not touched, and
        the log of the new id is its own. Repeated: the second may roll over between the lines."""
        with support.temp_root() as root:
            ctx = context(root)
            for _ in range(3):
                clash = claude.run_files(ctx, claude.make_run_id(time.time(), "execute"))
                _, r = self.go(root, "begin()\nfinish()\n", ctx=ctx)
                self.assertEqual(r.stop, "finished")
                self.assertNotEqual(r.run_id, clash.folder.name)
                self.assertTrue(clash.folder.is_dir())
                self.assertTrue(Path(r.log).is_file())
                claude.remove_run_files(clash)

    def test_three_clashes_are_an_error_not_a_try(self) -> None:
        """Call 14: an existing log is a clash like an existing folder; after the first id and two more (three in all)
        the stop is an `error:` and nothing of the run is left (the other runs' files stay)."""
        with support.temp_root() as root:
            ctx = context(root)
            base = int(time.time())
            made: list[Path] = []
            for second in range(base, base + 6):
                run_id = claude.make_run_id(second, "execute")
                log = ctx.logs / time.strftime("%Y-%m-%d", time.localtime(second)) / f"{run_id}.jsonl"
                if second % 2:
                    made.append(claude.run_files(ctx, run_id).folder)
                else:
                    files.open_log(log).close()
                    made.append(log)
            began = time.time()
            _, r = self.go(root, "begin()\nfinish()\n", ctx=ctx)
            self.assertEqual(r.stop, claude.NO_ID)
            self.assertGreaterEqual(time.time() - began, 0.95)     # what is left of this second, and one whole one
            self.assertTrue(all(p.exists() for p in made))
            self.assertEqual(sorted(p.name for p in (ctx.state / "run-files").iterdir()),
                             sorted(p.name for p in made if p.is_dir()))
            self.assertIsNone(runs.read_current(ctx, "main"))


class Ends(Go):
    def test_a_run_is_killed_with_everything_it_started(self) -> None:
        """Z21: the kill ends the process and the process it started (the tree); repeated, since a process's end is
        real time."""
        body = """
            import subprocess
            begin(); limits()
            child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
            json.dump({"me": os.getpid(), "child": child.pid}, open("pids.json", "w"))
            time.sleep(60)
        """
        for _ in range(3):
            with support.temp_root() as root:
                ctx, r = self.go(root, body, test_kill_after=1.5)
                self.assertEqual(r.stop, "killed: test: forced kill after 1.5 s")
                pids = json.loads((root / "w" / "pids.json").read_text(encoding="utf-8"))
                self.assertFalse(alive(pids["me"]))
                self.assertFalse(alive(pids["child"]))
                self.nothing_left(ctx)

    def test_a_prompt_nobody_reads_does_not_hold_the_run(self) -> None:
        """Z21: a 2 MB prompt to a process that never reads stdin is fed from its own thread, so the watcher still kills
        the process on time."""
        with support.temp_root() as root:
            began = time.time()
            _, r = self.go(root, "begin()\ntime.sleep(60)\n", test_kill_after=0.4, spec_kw={"prompt": "x" * 2_000_000})
            self.assertEqual(r.stop, "killed: test: forced kill after 0.4 s")
            self.assertLess(time.time() - began, 20)

    def test_a_crash_of_the_runner_leaves_the_current_file_and_stops_the_process(self) -> None:
        """Silent question 11: an exception while running leaves the lane's current file for recovery (step 27), kills
        the process, removes the run's own files and closes the log."""
        with support.temp_root() as root:
            ctx = context(root)
            (root / "w").mkdir()
            with mock.patch.object(watch, "tick", side_effect=RuntimeError("boom")):
                with self.assertRaises(RuntimeError):
                    claude.run(ctx, spec(root / "w", tools=["Read"]), ctx.config, before=None, watch_user=False,
                               poll=0.05, last_activity=lambda: None, exe=fake_exe(root, "begin()\ntime.sleep(60)\n"))
            cur = runs.read_current(ctx, "main")
            assert cur is not None
            self.assertFalse(alive(cur["pid"]))
            self.assertEqual(list((ctx.state / "run-files").iterdir()), [])
            files.unlink(cur["log"])                  # a log that was left open couldn't be deleted on Windows

    def test_a_crash_before_the_process_is_watched_stops_it(self) -> None:
        """Silent question 11: a current file that can't be written (a meta that isn't JSON) kills the process and leaves
        nothing of the run."""
        with support.temp_root() as root:
            ctx = context(root)
            (root / "w").mkdir()
            started: list[int] = []

            def popen(cmd: list[str], **kw: Any) -> subprocess.Popen[bytes]:
                proc = subprocess.Popen(fake_exe(root, "begin()\ntime.sleep(60)\n"), **kw)
                started.append(proc.pid)
                return proc

            with self.assertRaises(TypeError):
                claude.run(ctx, spec(root / "w", tools=["Read"], meta={"bad": object()}), ctx.config, before=None,
                           poll=0.05, watch_user=False, last_activity=lambda: None, exe=[sys.executable], popen=popen)
            self.assertFalse(alive(started[0]))
            self.assertEqual(list((ctx.state / "run-files").iterdir()), [])
            self.assertIsNone(runs.read_current(ctx, "main"))
            for log in ctx.logs.rglob("*.jsonl"):
                log.unlink()                           # closed: deletable

    def test_a_reading_that_cannot_be_saved_does_not_stop_the_stream(self) -> None:
        """Silent question 5: a usage lock that is held, or a disk that refuses, is logged; the run goes on and its
        log is complete."""
        with support.temp_root() as root, mock.patch.object(usage, "save", side_effect=files.Locked("usage.lock")), \
                self.assertLogs("thinkerer", "WARNING"):
            _, r = self.go(root, "begin(); limits()\nfinish()\n")
            self.assertEqual((r.stop, r.reply, r.usage_after), ("finished", "done", 42.0))
            self.assertEqual(len(Path(r.log).read_text(encoding="utf-8").splitlines()), 3)


class Fakes:
    """A `Popen` of a probe: one answer, or a timeout first."""

    def __init__(self, out: bytes, err: bytes = b"", code: int = 0, slow: bool = False) -> None:
        self.out, self.err, self.returncode, self.slow, self.pid = out, err, code, slow, 0
        self.killed = False

    def communicate(self, timeout: float | None = None) -> tuple[bytes, bytes]:
        if self.slow and not self.killed:
            raise subprocess.TimeoutExpired("claude", timeout or 0)
        return self.out, self.err

    def kill(self) -> None:
        self.killed = True


class Probe(unittest.TestCase):
    EVENT = json.dumps({"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {
        "five_hour": {"utilization": 0.3, "resetsAt": 1_900_000_000},
        "seven_day": {"utilization": 0.1, "resetsAt": 1_900_500_000}}}})

    def probe(self, popen: Any, exe: list[str] | None = None) -> tuple[Reading | None, str]:
        with support.temp_root() as root:
            return claude.probe(context(root, support.fixed_clock()), exe=exe or [sys.executable], popen=popen)

    def test_a_reading_comes_from_the_stream(self) -> None:
        """Q035: one small Haiku request without tools; the reading is the stream's, taken at the context's time, source
        "probe"; lines that aren't JSON are skipped."""
        seen: dict[str, Any] = {}

        def popen(cmd: list[str], **kw: Any) -> Fakes:
            seen.update(cmd=cmd, kw=kw)
            return Fakes(b"not json\n" + self.EVENT.encode() + b"\n")

        reading, error = self.probe(popen)
        assert reading is not None and reading.five_hour is not None
        self.assertEqual((error, reading.five_hour.util, reading.source, reading.at), ("", 30.0, "probe", support.NOW))
        cmd = seen["cmd"]
        self.assertEqual((cmd[0], cmd[1], cmd[2]), (sys.executable, "-p", "Reply with just OK."))
        self.assertEqual((cmd[cmd.index("--model") + 1], cmd[cmd.index("--tools") + 1]), ("haiku", ""))
        for flag in claude.BASE_FLAGS:
            self.assertIn(flag, cmd)
        self.assertEqual(seen["kw"]["env"]["IDLE_RUNNER"], "1")

    def test_no_reading_says_why(self) -> None:
        """Q035: no usage reading in the answer: the exit code and the end of stderr; a timeout, a program that can't
        start and no program each say so."""
        reading, error = self.probe(lambda cmd, **kw: Fakes(b"", b"boom\n", 3))
        self.assertEqual((reading, error), (None, "the probe returned no usage reading (exit 3): boom"))
        self.assertEqual(self.probe(lambda cmd, **kw: Fakes(b"{}\n"))[1], "the probe returned no usage reading (exit 0)")
        slow = Fakes(b"", slow=True)
        self.assertEqual(self.probe(lambda cmd, **kw: slow), (None, "the probe timed out"))
        self.assertTrue(slow.killed)

        def refuse(cmd: list[str], **kw: Any) -> Fakes:
            raise PermissionError(13, "Access is denied")

        self.assertEqual(self.probe(refuse), (None, "the probe could not be started (Access is denied)"))
        with support.temp_root() as root:
            self.assertEqual(claude.probe(context(root), exe=[str(root / "no.exe")]),
                             (None, "no claude.exe under .vscode\\extensions"))


class Odds(unittest.TestCase):
    def test_kill_tree_asks_taskkill_and_never_raises(self) -> None:
        """Z21: `taskkill /T /F /PID <pid>`; a missing taskkill, a timeout and a bad pid change nothing."""
        calls: list[list[str]] = []
        claude.kill_tree(4321, run=lambda cmd, **kw: calls.append(cmd))
        self.assertEqual(calls, [["taskkill", "/T", "/F", "/PID", "4321"]])

        def missing(cmd: list[str], **kw: Any) -> None:
            raise FileNotFoundError("taskkill")

        def slow(cmd: list[str], **kw: Any) -> None:
            raise subprocess.TimeoutExpired(cmd, 30)

        claude.kill_tree(5, run=missing)
        claude.kill_tree(5, run=slow)
        for bad in (0, -3, True, "7", None):
            claude.kill_tree(bad, run=lambda cmd, **kw: calls.append(cmd))      # type: ignore[arg-type]
        self.assertEqual(len(calls), 1)

    def test_kill_tree_has_no_window(self) -> None:
        """Z21 (silent question 7): the call has the no-window flag and the pid is its own list item."""
        seen: dict[str, Any] = {}
        claude.kill_tree(9, run=lambda cmd, **kw: seen.update(kw))
        self.assertEqual(seen["creationflags"], getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def test_the_environment_of_a_run(self) -> None:
        """Z20: the nested-run marks are removed and IDLE_RUNNER is set; the given environment is not changed."""
        env = {"PATH": "p", "CLAUDECODE": "1", "CLAUDE_CODE_ENTRYPOINT": "cli", "IDLE_RUNNER": "0"}
        self.assertEqual(claude.child_env(env), {"PATH": "p", "IDLE_RUNNER": "1"})
        self.assertEqual(env["CLAUDECODE"], "1")
        self.assertEqual(claude.child_env({})["IDLE_RUNNER"], "1")


class Commands(unittest.TestCase):
    """v1's `test_commands: CommandRecordTests`, and the brief's extra cases."""

    @staticmethod
    def use(i: Any, name: str, **inp: Any) -> dict[str, Any]:
        return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": i, "name": name, "input": inp}]}}

    @staticmethod
    def result(i: Any, error: bool = False) -> dict[str, Any]:
        return {"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": i, "is_error": error, "content": "out"}]}}

    def log(self, root: Path, *msgs: Any, tail: bytes = b"not json\n") -> Path:
        path = root / "run.jsonl"
        text = "\n".join(json.dumps({"t": n, "msg": m}) for n, m in enumerate(msgs)).encode()
        path.write_bytes(text + b"\n" + tail)
        return path

    def test_the_commands_come_from_the_log(self) -> None:
        """B027: v1's case: ok from the result, None when it never finished; other tools, plain-string messages and
        bad lines are ignored; a missing log gives none."""
        with support.temp_root() as root:
            f = self.log(root, {"type": "system", "subtype": "init"},
                         self.use("a", "Bash", command="python3 -m venv .venv"), self.result("a"),
                         self.use("b", "Read", file_path="x"), self.result("b", error=True),
                         self.use("c", "Bash", command=".venv/bin/python -m pytest -q"), self.result("c", error=True),
                         {"type": "user", "message": {"content": "a plain string"}},
                         self.use("d", "Bash", command="sleep 999"))
            self.assertEqual(claude.bash_commands(f), [
                {"cmd": "python3 -m venv .venv", "ok": True},
                {"cmd": ".venv/bin/python -m pytest -q", "ok": False},
                {"cmd": "sleep 999", "ok": None}])
            self.assertEqual(claude.bash_commands(root / "missing.jsonl"), [])

    def test_odd_lines_are_ignored(self) -> None:
        """B027 (silent question 1): a tool use whose input isn't an object, ids that aren't text, results of unknown
        calls, entries that aren't objects, a bad byte and a log that ends in a torn line never raise."""
        with support.temp_root() as root:
            odd_use = {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": ["x"], "name": "Bash", "input": "ls"}]}}
            mixed = {"type": "assistant", "message": {"content": [
                5, None, {"type": "tool_use", "name": "Bash", "input": {}}]}}
            odd_results = {"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": ["x"]}, {"type": "tool_result", "tool_use_id": "nope"}]}}
            f = self.log(root, [1, 2], "text", None, {"msg": 5}, odd_use, mixed, odd_results,
                         self.use("e", "Bash", command="echo é"), self.result("e"),
                         tail=b'\xff garbage\n{"torn": ')
            self.assertEqual(claude.bash_commands(f), [{"cmd": "", "ok": None}, {"cmd": "", "ok": None},
                                                       {"cmd": "echo é", "ok": True}])

    def test_what_a_run_record_keeps(self) -> None:
        """B028: v1's case: how many ran, how many failed (None is not a failure), the last 30, each cut to 200 as 199
        and "…"; none when nothing ran."""
        self.assertIsNone(claude.command_record([]))
        cmds = [{"cmd": f"c{n}", "ok": n % 3 != 0} for n in range(40)] + [{"cmd": "x" * 300, "ok": None}]
        rec = claude.command_record(cmds)
        assert rec is not None
        self.assertEqual((rec["ran"], rec["failed"], len(rec["last"])), (41, 14, 30))
        self.assertEqual(rec["last"][-1], {"cmd": "x" * 199 + "…", "ok": None})
        self.assertEqual(rec["last"][0]["cmd"], "c11")

    def test_the_edges_of_a_record(self) -> None:
        """B028: exactly `width` characters are kept whole; `keep` and `width` are the caller's; commands without a text
        or an ok are tolerated."""
        rec = claude.command_record([{"cmd": "y" * 200, "ok": True}, {"ok": False}, {"cmd": "z" * 5}], keep=2, width=3)
        self.assertEqual(rec, {"ran": 3, "failed": 1, "last": [{"cmd": "", "ok": False}, {"cmd": "zz…", "ok": None}]})
        whole = claude.command_record([{"cmd": "y" * 200, "ok": True}])
        assert whole is not None
        self.assertEqual(whole["last"][0]["cmd"], "y" * 200)
        none = claude.command_record([{"cmd": "a", "ok": True}], keep=0)
        assert none is not None
        self.assertEqual(none["last"], [])


class Stopped(Go):
    """G5 step 40: the run that is just starting, and the one the switch stops."""

    WAITS = """
        text = sys.stdin.read()
        open(os.path.join(os.getcwd(), "heard.txt"), "w").write(text)
        time.sleep(30)
    """

    def heard(self, root: Path) -> str:
        path = root / "w" / "heard.txt"
        return path.read_text() if path.exists() else ""

    def test_still_is_asked_once_and_the_prompt_is_never_given(self) -> None:
        """E36: asked after the current file is written; a reason ends the run before a word of the prompt."""
        with support.temp_root() as root:
            ctx = context(root)
            asked: list[Any] = []

            def still() -> str | None:
                current = runs.read_current(ctx, "main") or {}
                asked.append((current.get("cwd"), current.get("reads")))
                return "it is private now"

            _ctx, r = self.go(root, self.WAITS, ctx=ctx, still=still,
                              spec_kw={"add_dirs": [root / "more"]})
            self.assertEqual(r.stop, "killed: it is private now")
            self.assertEqual(self.heard(root), "")
            self.assertEqual(asked, [(str(root / "w"), [str(root / "w"), str(root / "more")])])
            self.assertLess(r.ended - r.started, 25)
            self.nothing_left(ctx)

    def test_no_reason_gives_the_prompt(self) -> None:
        """E36."""
        with support.temp_root() as root:
            _ctx, r = self.go(root, "print(len(sys.stdin.read()), file=sys.stderr)\nfinish()", still=lambda: None)
            self.assertEqual(r.stop, "finished")
            self.assertNotEqual(r.stderr.strip(), "0")

    def test_the_stop_file_ends_a_working_run(self) -> None:
        """E36: what it says is the stop; one that can't be read is a stop too."""
        for content, said in ((b"you made its app more private", "you made its app more private"),
                              (b"\xff\xfe\x00", claude.STOP_UNREADABLE), (b"", claude.STOP_UNSAID)):
            with self.subTest(said), support.temp_root() as root:
                ctx = context(root)

                def activity_of(ctx: Context = ctx, content: bytes = content, root: Path = root) -> float | None:
                    if self.heard(root):
                        for folder in (ctx.state / "run-files").iterdir():
                            (folder / "stop").write_bytes(content)
                    return None

                _ctx, r = self.go(root, self.WAITS, ctx=ctx, watch_user=True, last_activity=activity_of)
                self.assertEqual(r.stop, "killed: " + said)
                self.assertLess(r.ended - r.started, 25)
                self.nothing_left(ctx)

    def leave(self, ctx: Context) -> None:
        for folder in (ctx.state / "run-files").iterdir():
            (folder / "stop").write_text("you made its app more private", encoding="utf-8")

    def test_a_stop_left_before_the_prompt_holds_it_back(self) -> None:
        """Group check M3: written after the run went on record and before its prompt, it is seen before the prompt."""
        with support.temp_root() as root:
            ctx = context(root)

            def still() -> str | None:
                self.leave(ctx)
                return None

            _ctx, r = self.go(root, self.WAITS, ctx=ctx, still=still)
            self.assertEqual(r.stop, "killed: you made its app more private")
            self.assertEqual(self.heard(root), "")
            self.nothing_left(ctx)

    def test_a_stop_left_while_the_run_ends_still_counts(self) -> None:
        """Group check M3: up to the moment the run is off the record, whoever stops it finds it and leaves the file."""
        with support.temp_root() as root:
            ctx = context(root)
            real = runs.clear_current

            def clear(*args: Any) -> None:
                self.leave(ctx)
                real(*args)

            with mock.patch.object(claude.runs, "clear_current", clear):
                _ctx, r = self.go(root, "finish()", ctx=ctx)
            self.assertEqual(r.stop, "killed: you made its app more private")
            self.nothing_left(ctx)


if __name__ == "__main__":
    unittest.main()
