"""v2's hooks: v2\\hooks\\ (G3 brief, step 29). v1's gate tests rebuilt on the copies in v2\\hooks\\ (the Claude gate,
the audit run's shell list, the Ubuntu rules, protected files, agy's gate and its installer), and the two new hooks
(the heartbeat and the status line) run as processes on a temporary data root.

Nothing is installed anywhere: no hook goes into ~\\.claude or ~\\.gemini, the hooks file of the install tests is a
temporary one. The processes are run with `sys.executable`, with `--data <temporary root>` or `THINKERER_DATA`, and
without IDLE_RUNNER unless the test says so.
"""
import support  # noqa: F401

import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

from thinkerer.engine import agy, phases, wsl

HOOKS = support.CODE / "hooks"
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def load(name: str) -> ModuleType:
    """A hook as a module, loaded from its file (the hooks are not a package)."""
    spec = importlib.util.spec_from_file_location(f"v2_hooks_test_{name}", HOOKS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


gate = load("gate")
agy_gate = load("agy_gate")


def clean_env(**extra: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("IDLE_RUNNER", "IDLE_RUNNER_GATE", "THINKERER_DATA")}
    env.update(extra)
    return env


def run_hook(name: str, stdin: str, args: tuple[str, ...] = (), env: dict[str, str] | None = None) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run([sys.executable, str(HOOKS / f"{name}.py"), *args], input=stdin.encode("utf-8"),
                          capture_output=True, timeout=60, env=env or clean_env(), creationflags=NO_WINDOW)


def tree(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


# ---- the Claude gate ---------------------------------------------------------------------------------------------

class ClaudeGate(unittest.TestCase):
    STATE: dict[str, Any] = {"mode": "open", "writable": ["C:/Work/ideas/proposals/*", "C:/Work/ideas/learned.md"],
                             "wrap_up_writable": ["C:/Work/ideas/proposals/*"], "wrap_up_message": "wrap up now"}

    def test_writes_only_to_listed_paths(self) -> None:
        """R017: Write and Edit touch only listed paths, slash direction and case ignored; anything else, or a write
        naming no path, is refused ("may only write")."""
        self.assertIsNone(gate.check(self.STATE, "Write", {"file_path": r"C:\Work\ideas\proposals\x.md"}))
        self.assertIsNone(gate.check(self.STATE, "Edit", {"file_path": "c:/work/ideas/learned.md"}))
        self.assertIn("may only write", gate.check(self.STATE, "Write", {"file_path": r"C:\Work\ideas\inbox.md"}))
        self.assertIn("may only write", gate.check(self.STATE, "Write", {}))

    def test_reading_allowed_shell_denied(self) -> None:
        """R018: reading tools are allowed; Bash and PowerShell are refused ("no shell") for a run without a shell list."""
        self.assertIsNone(gate.check(self.STATE, "Read", {"file_path": "anything"}))
        self.assertIn("no shell", gate.check(self.STATE, "Bash", {"command": "ls"}))
        self.assertIn("no shell", gate.check(self.STATE, "PowerShell", {"command": "ls"}))

    def test_wrap_up(self) -> None:
        """Q034: during a wrap-up only the wrap-up paths may be written; every other tool, Read included, gets the message."""
        wrap = dict(self.STATE, mode="wrap_up")
        self.assertIsNone(gate.check(wrap, "Write", {"file_path": "C:/Work/ideas/proposals/x.md"}))
        self.assertEqual(gate.check(wrap, "Edit", {"file_path": "C:/Work/ideas/learned.md"}), "wrap up now")
        self.assertEqual(gate.check(wrap, "Read", {"file_path": "C:/a"}), "wrap up now")

    def test_fails_closed_without_state(self) -> None:
        """S011: with no gate state, reading is allowed and writes are refused."""
        self.assertIsNone(gate.check(None, "Read", {}))
        self.assertIsNotNone(gate.check(None, "Write", {"file_path": "C:/Work/ideas/proposals/x.md"}))

    def test_a_missing_or_broken_gate_file_allows_only_reading(self) -> None:
        """S008, S011: run as the hook itself, a gate file that is missing, broken or not given allows only reading
        tools (the answer is a deny with the reason, or nothing)."""
        def decision(args: tuple[str, ...], tool: str) -> dict[str, Any] | None:
            event = json.dumps({"tool_name": tool, "tool_input": {"file_path": "C:/x/y.txt"}})
            out = subprocess.run([sys.executable, str(HOOKS / "gate.py"), *args], input=event.encode("utf-8"),
                                 capture_output=True, timeout=60, creationflags=NO_WINDOW).stdout.decode("utf-8")
            return json.loads(out)["hookSpecificOutput"] if out.strip() else None
        with support.temp_root() as root:
            broken = root / "gate.json"
            broken.write_text("{not json", encoding="utf-8")
            for args in ((), (str(root / "missing.json"),), (str(broken),)):
                self.assertIsNone(decision(args, "Read"), args)
                denied = decision(args, "Write")
                assert denied is not None
                self.assertEqual(denied["permissionDecision"], "deny")
                self.assertIn("only reading is allowed", denied["permissionDecisionReason"])

    def test_the_gate_file_in_use(self) -> None:
        """R017, Q034: the hook reads the gate file it is given and answers a deny in Claude Code's shape."""
        with support.temp_root() as root:
            (root / "gate.json").write_text(json.dumps(self.STATE), encoding="utf-8")
            def ask(path: str) -> str:
                event = json.dumps({"tool_name": "Write", "tool_input": {"file_path": path}})
                return subprocess.run([sys.executable, str(HOOKS / "gate.py"), str(root / "gate.json")], input=event.encode("utf-8"),
                                      capture_output=True, timeout=60, creationflags=NO_WINDOW).stdout.decode("utf-8")
            self.assertEqual(ask("C:/Work/ideas/learned.md").strip(), "")
            answer = json.loads(ask("C:/Elsewhere/x.md"))["hookSpecificOutput"]
            self.assertEqual((answer["hookEventName"], answer["permissionDecision"]), ("PreToolUse", "deny"))

    def test_protected_beats_writable(self) -> None:
        """S032: a protected path wins over a writable one ("managed by the runner"); other files in the area are allowed."""
        state = {"mode": "open", "writable": ["C:/lab/x/*"], "wrap_up_writable": ["C:/lab/x/PROGRESS.md"],
                 "protected": ["C:/lab/x/PROPOSAL.md", "C:/lab/x/repo/.git/*", "C:/lab/x/patches/*"]}
        self.assertIsNone(gate.check(state, "Write", {"file_path": "C:/lab/x/repo/a.py"}))
        self.assertIn("managed by the runner", gate.check(state, "Edit", {"file_path": "C:/lab/x/PROPOSAL.md"}))
        self.assertIn("managed by the runner", gate.check(state, "Write", {"file_path": "C:/lab/x/repo/.git/config"}))
        self.assertIn("managed by the runner", gate.check(state, "Write", {"file_path": "C:/lab/x/patches/all.patch"}))


class UbuntuPaths(unittest.TestCase):
    STATE: dict[str, Any] = {"mode": "open", "writable": [r"C:\Work\lab\a\*"],
                             "protected": [r"C:\Work\lab\a\item.json", r"C:\Work\lab\a\patches\*"],
                             "wrap_up_writable": [r"C:\Work\lab\a\PROGRESS.md"], "shell_allow": []}

    def test_ubuntu_paths_meet_the_windows_rules(self) -> None:
        """R033: Ubuntu paths are compared like Windows ones (case ignored, `..` resolved): the writable list allows,
        protected files are "managed by the runner", other folders and home files are refused."""
        st = self.STATE
        self.assertIsNone(gate.check(st, "Write", {"file_path": "/mnt/c/Work/lab/a/app/x.py"}))
        self.assertIsNone(gate.check(st, "Write", {"file_path": "/mnt/c/work/LAB/a/app/x.py"}))
        self.assertIn("managed by the runner", gate.check(st, "Write", {"file_path": "/mnt/c/Work/lab/a/item.json"}))
        self.assertIn("managed by the runner", gate.check(st, "Edit", {"file_path": "/mnt/c/Work/lab/a/app/../patches/all.patch"}))
        self.assertIn("may only write", gate.check(st, "Write", {"file_path": "/mnt/c/Work/lab/b/x"}))
        self.assertIn("may only write", gate.check(st, "Write", {"file_path": "/home/u/.bashrc"}))

    def test_commands_only_for_runs_in_the_sandbox(self) -> None:
        """R034: a run in Ubuntu's sandbox may run any Bash command (chaining included) but never PowerShell; other runs
        have no shell; a wrap-up stops commands with its message."""
        self.assertIn("no shell", gate.check(self.STATE, "Bash", {"command": "pytest"}))
        boxed = dict(self.STATE, shell="sandboxed")
        self.assertIsNone(gate.check(boxed, "Bash", {"command": "pip install -r requirements.txt && pytest"}))
        self.assertIn("PowerShell is not available", gate.check(boxed, "PowerShell", {"command": "dir"}))
        self.assertEqual(gate.check(dict(boxed, mode="wrap_up", wrap_up_message="stop now"), "Bash", {"command": "pytest"}),
                         "stop now")

    def test_the_engines_path_rules_are_the_gates(self) -> None:
        """R009: `agy.norm` and `agy.matches` (the engine's copy) agree with the gate's on a wider set of path cases."""
        paths = ["C:\\A\\b", "/mnt/c/A/b", "c:/a/../a/b", "/home/u/x", "C:\\a\\b\\", "/mnt/d", "/mnt/c", "D:", "a/b/../c",
                 "C:\\a\\.\\b", "/mnt/C/x/Y", "//server/share/x"]
        for path in paths:
            self.assertEqual(agy.norm(path), gate.norm(path), path)
        patterns = [["c:/w/app/*"], ["C:\\w\\app\\*", "/mnt/c/other/*"], [], ["*"], ["C:\\w\\*.md"]]
        for path in paths + ["C:\\W\\App\\x.py", "/mnt/c/w/app/x.py", "C:\\w\\app\\..\\x.md"]:
            for pats in patterns:
                self.assertEqual(agy.matches(path, pats), gate.matches(path, pats), (path, pats))


class AuditShell(unittest.TestCase):
    SHA = "619db474a201f02b7ed8203214280d0d07555b8d"
    STATE: dict[str, Any] = {"mode": "open", "writable": ["C:/p/.claude_audits/*"], "shell_allow": phases.AUDIT_SHELL_ALLOW,
                             "protected": ["C:/p/.claude_audits/config.json"]}

    def bash(self, command: str) -> str | None:
        return gate.check(self.STATE, "Bash", {"command": command})

    def test_the_list_is_v1s(self) -> None:
        """A019: `phases.AUDIT_SHELL_ALLOW` is a list of regular expressions that all compile, one per command shape."""
        self.assertEqual(len(phases.AUDIT_SHELL_ALLOW), 7)
        for pattern in phases.AUDIT_SHELL_ALLOW:
            re.compile(pattern)

    def test_skill_commands_pass(self) -> None:
        """A019: the audit skill's command shapes pass, leading spaces trimmed, quoted paths may hold spaces."""
        for command in [
            "python $HOME/.audit/scripts/audit_status.py status",
            "python ~/.audit/scripts/audit_status.py status",
            "git rev-parse HEAD",
            f"git diff --name-only {self.SHA} HEAD -- src/core",
            f"git diff {self.SHA[:7]} HEAD -- +bacc/io tests",
            f"git log --oneline {self.SHA}..HEAD -- src/core",
            "git status --short -- src/core",
            'git grep -c "" HEAD -- src/core',
            "git ls-tree --name-only HEAD src/",
            'git grep -c "" HEAD',
            "git status --short",
            "git ls-tree --name-only HEAD",
            '  git diff --name-only HEAD HEAD -- "src/my dir"',
            f'git diff {self.SHA} HEAD -- "Piano Edu.py"',
            'git grep -c "" HEAD -- "Video Analysis Dashboard.py" tests',
        ]:
            self.assertIsNone(self.bash(command), command)

    def test_everything_else_is_refused(self) -> None:
        """R015: other programs or git subcommands, extra flags, chaining, pipes, redirection, backticks, $(...), newlines,
        other audit_status.py subcommands, absolute or Windows paths, unpaired quotes and $ in a path are refused."""
        for command in [
            "rm -rf src",
            "git diff --output=C:/x.txt HEAD HEAD -- src",
            f"git diff --ext-diff {self.SHA} HEAD -- src",
            "git -c core.pager=evil log --oneline HEAD..HEAD -- src",
            "git rev-parse HEAD; rm -rf src",
            "git rev-parse HEAD && echo hi",
            "git status --short -- src | tee out.txt",
            "git rev-parse HEAD > out.txt",
            "git ls-tree --name-only HEAD $(whoami)",
            "git ls-tree --name-only HEAD `whoami`",
            "python $HOME/.audit/scripts/audit_status.py install-hooks",
            "python $HOME/.audit/scripts/audit_status.py init",
            "python other.py",
            "git checkout -- src",
            "git log --oneline HEAD..HEAD -- src\nrm x",
            "git diff HEAD HEAD -- src --output=x.txt",
            "git diff HEAD HEAD -- src C:\\Windows",
            'git diff HEAD HEAD -- "src',
            'git diff HEAD HEAD -- "a b" "c$d"',
        ]:
            self.assertIsNotNone(self.bash(command), command)

    def test_powershell_and_runs_without_a_shell_list(self) -> None:
        """R016: PowerShell is refused with a pointer to Bash; a run with no shell list has "no shell"."""
        self.assertIn("Bash", gate.check(self.STATE, "PowerShell", {"command": "git rev-parse HEAD"}))
        self.assertIn("no shell", gate.check(dict(self.STATE, shell_allow=[]), "Bash", {"command": "git rev-parse HEAD"}))

    def test_wrap_up_stops_the_shell_too(self) -> None:
        """Q033: a quota wrap-up stops the shell as well."""
        self.assertIsNotNone(gate.check(dict(self.STATE, mode="wrap_up"), "Bash", {"command": "git rev-parse HEAD"}))

    def test_config_is_protected(self) -> None:
        """A020: AUDIT.md files under .claude_audits are writable, its config.json is protected; writes outside are refused."""
        self.assertIsNone(gate.check(self.STATE, "Edit", {"file_path": "C:/p/.claude_audits/src/AUDIT.md"}))
        self.assertIn("managed by the runner", gate.check(self.STATE, "Edit", {"file_path": "C:/p/.claude_audits/config.json"}))
        self.assertIn("may only write", gate.check(self.STATE, "Write", {"file_path": "C:/p/src/a.py"}))


# ---- agy's gate --------------------------------------------------------------------------------------------------

ITEM = "C:\\Work\\lab\\idea"
AGY_STATE: dict[str, Any] = {"mode": "open", "writable": [ITEM + "\\PROGRESS.md", ITEM + "\\app\\*"],
                             "wrap_up_writable": [ITEM + "\\PROGRESS.md"], "protected": [ITEM + "\\PROPOSAL.md"],
                             "wrap_up_message": "Stop now.", "network": False}


def event(name: str, **args: Any) -> dict[str, Any]:
    return {"hookEventName": "PreToolUse", "toolCall": {"name": name, "args": args}}


class AgyGate(unittest.TestCase):
    def setUp(self) -> None:
        cm = support.temp_root()
        self.root = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.gate_file = self.root / "gate.json"
        self.write_state(AGY_STATE)
        self.env = {"IDLE_RUNNER": "1", "IDLE_RUNNER_GATE": str(self.gate_file)}

    def write_state(self, state: dict[str, Any]) -> None:
        self.gate_file.write_text(json.dumps(state), encoding="utf-8")

    def denied(self, ev: dict[str, Any], env: dict[str, str] | None = None) -> bool:
        out = agy_gate.decide(ev, self.env if env is None else env)
        return out is not None and out["decision"] == "deny"

    def test_the_name_is_v2s(self) -> None:
        """Call 3: v2's hook entry has a name of its own, the engine's, so v1's entry and v2's can share one hooks file."""
        self.assertEqual(agy_gate.HOOK_NAME, "idea-thinkerer-v2-gate")
        self.assertEqual(agy_gate.HOOK_NAME, agy.HOOK_NAME)

    def test_silent_outside_a_run(self) -> None:
        """R007: no IDLE_RUNNER in the environment, or not a PreToolUse event: the hook does nothing."""
        self.assertIsNone(agy_gate.decide(event("write_file", Path="C:\\anything.txt"), {}))
        self.assertIsNone(agy_gate.decide(event("browser_subagent"), {}))
        self.assertIsNone(agy_gate.decide({"hookEventName": "PostToolUse", "toolCall": {"name": "write_file"}}, self.env))

    def test_writes_only_to_the_list(self) -> None:
        """R008: a write only to the job's list; protected files are refused first; anything else is refused."""
        self.assertFalse(self.denied(event("write_file", Path=ITEM + "\\PROGRESS.md", Content="x")))
        self.assertFalse(self.denied(event("edit_file", Path=ITEM + "\\app\\main.py")))
        self.assertTrue(self.denied(event("edit_file", Path=ITEM + "\\PLAN.md")))
        self.assertTrue(self.denied(event("write_file", Path="C:\\Work\\runner\\x.py")))
        out = agy_gate.decide(event("write_file", Path=ITEM + "\\PROPOSAL.md"), self.env)
        assert out is not None
        self.assertIn("managed by the runner", out["reason"])

    def test_hostile_paths(self) -> None:
        """R009: traversal, other folders, Ubuntu paths into state, a protected file in other case are refused; the same
        allowed file named the Ubuntu way or in other case is allowed."""
        for p in (ITEM + "\\app\\..\\PLAN.md", ITEM + "\\..\\other\\PROGRESS.md", "..\\..\\x",
                  "/mnt/c/Work/state/x.json", ITEM.upper() + "\\PROPOSAL.MD"):
            self.assertTrue(self.denied(event("write_file", Path=p)), p)
        self.assertFalse(self.denied(event("write_file", Path="/mnt/c/work/LAB/idea/PROGRESS.md")))

    def test_agy_double_encoded_path(self) -> None:
        """R010: a path argument sent JSON-encoded a second time is decoded before it is checked."""
        self.assertFalse(self.denied(event("edit_file", Path=json.dumps(ITEM + "\\PROGRESS.md"))))
        self.assertTrue(self.denied(event("edit_file", Path=json.dumps(ITEM + "\\PLAN.md"))))

    def test_a_write_naming_no_file_is_refused(self) -> None:
        """R011: a write that names no file is refused; an unknown tool whose name says write, delete and so on counts as one."""
        self.assertTrue(self.denied(event("write_file", Content="x")))
        self.assertTrue(self.denied(event("delete_everything_tool", Target="x")))
        for name in ("move_x", "rename_x", "replace_x", "edit_x"):
            self.assertTrue(agy_gate.is_write(name), name)
        self.assertFalse(agy_gate.is_write("read_file"))

    def test_never_tools(self) -> None:
        """R012: the browser, subagents, web search, image tools and MCP are always refused."""
        for name in ("browser_subagent", "invoke_subagent", "search_web", "generate_image", "mcp_call", "execute_url"):
            self.assertTrue(self.denied(event(name)), name)

    def test_web_only_with_the_internet_rule(self) -> None:
        """X038: tools that read web pages are refused unless the gate file says the idea's internet rule allows a site."""
        self.assertTrue(self.denied(event("read_url_content", Url="https://pypi.org")))
        self.write_state({**AGY_STATE, "network": True})
        self.assertFalse(self.denied(event("read_url_content", Url="https://pypi.org")))

    def test_commands_only_with_a_shell(self) -> None:
        """R013: run_command is allowed only for a job with a sandboxed shell."""
        self.assertTrue(self.denied(event("run_command", CommandLine="pytest")))
        self.write_state({**AGY_STATE, "shell": "sandboxed"})
        self.assertFalse(self.denied(event("run_command", CommandLine="pytest")))

    def test_wrap_up(self) -> None:
        """Q032: during a wrap-up only the wrap-up list may be written; other writes and commands are refused with the
        wrap-up message; reading is still allowed."""
        self.write_state({**AGY_STATE, "mode": "wrap_up", "shell": "sandboxed"})
        self.assertFalse(self.denied(event("write_file", Path=ITEM + "\\PROGRESS.md")))
        self.assertTrue(self.denied(event("edit_file", Path=ITEM + "\\app\\main.py")))
        self.assertTrue(self.denied(event("run_command", CommandLine="pytest")))
        self.assertFalse(self.denied(event("read_file", Path=ITEM + "\\PLAN.md")))
        out = agy_gate.decide(event("run_command", CommandLine="pytest"), self.env)
        assert out is not None
        self.assertEqual(out["reason"], "Stop now.")

    def test_fails_closed_without_a_gate_file(self) -> None:
        """S008 (real check R1, `safety`): with a missing or unreadable gate file nothing is allowed, reading neither: what
        the run may never read isn't known then."""
        env = {"IDLE_RUNNER": "1", "IDLE_RUNNER_GATE": str(self.root / "missing.json")}
        self.assertTrue(self.denied(event("read_file", Path=ITEM + "\\PLAN.md"), env))
        self.assertTrue(self.denied(event("write_file", Path=ITEM + "\\PROGRESS.md"), env))
        self.assertTrue(self.denied(event("run_command", CommandLine="dir"), env))
        self.gate_file.write_text("not json", encoding="utf-8")
        self.assertTrue(self.denied(event("write_file", Path=ITEM + "\\PROGRESS.md")))
        self.assertTrue(self.denied(event("read_file", Path=ITEM + "\\PLAN.md")))

    def test_a_call_it_cannot_read_is_refused(self) -> None:
        """S008: a call without a tool's name, or with arguments that are no table (they may hold anything)."""
        self.write_state({**AGY_STATE, "shell": "sandboxed"})
        for call in ({}, {"args": {"Path": "x"}}, {"name": "run_command", "args": '{"CommandLine": "x", "BypassSandbox": true}'},
                     {"name": "read_file", "args": ["x"]}):
            self.assertTrue(self.denied({"hookEventName": "PreToolUse", "toolCall": call}), call)

    def test_a_command_never_leaves_the_sandbox(self) -> None:
        """R013 (real check R1, `safety`): agy tells the model it may set `BypassSandbox`; a command that asks for it is
        refused in every job, whatever the value's type or the key's case. A plain no is no question."""
        ask = [{"BypassSandbox": v} for v in (True, "true", " True ", '"true"', 1, 0.5, "yes", "x", [True], {"value": True})]
        ask += [{"bypasssandbox": True}, {"BYPASSSANDBOX": 1}, {"bypass_sandbox": "1"}, {"options": {"bypassSandbox": True}},
                {"BypassSandbox": False, "bypassSandbox": True}]
        for job in ({"shell": "sandboxed"}, {}, {"shell": "sandboxed", "mode": "wrap_up"}, {"network": True}):
            self.write_state({**AGY_STATE, **job})
            for args in ask:
                self.assertTrue(self.denied(event("run_command", CommandLine="pytest", **args)), (job, args))
        self.write_state({**AGY_STATE, "shell": "sandboxed"})
        out = agy_gate.decide(event("run_command", CommandLine="pytest", BypassSandbox=True), self.env)
        self.assertEqual(out, {"decision": "deny", "reason": agy_gate.IN_SANDBOX})
        for no in (False, "false", " False", '"false"', 0, "0", None, "", [], {}):
            self.assertFalse(self.denied(event("run_command", CommandLine="echo BypassSandbox", BypassSandbox=no)), no)

    def test_the_hook_as_a_process(self) -> None:
        """R007, S008: run by agy, it reads the event from stdin; a refusal is JSON, an allowed call and a call outside a run
        print nothing, and a crash inside a run is a refusal."""
        def ask(text: str, env: dict[str, str]) -> subprocess.CompletedProcess[bytes]:
            return subprocess.run([sys.executable, str(HOOKS / "agy_gate.py")], input=text.encode("utf-8"), env=env,
                                  capture_output=True, timeout=60, creationflags=NO_WINDOW)
        inside = clean_env(**self.env)
        denied = ask(json.dumps(event("write_file", Path="C:\\Elsewhere\\x.txt")), inside)
        self.assertEqual(json.loads(denied.stdout)["decision"], "deny")
        self.assertEqual(ask(json.dumps(event("write_file", Path=ITEM + "\\PROGRESS.md")), inside).stdout, b"")
        self.assertEqual(ask(json.dumps(event("write_file", Path="C:\\Elsewhere\\x.txt")), clean_env()).stdout, b"")
        self.assertEqual(json.loads(ask("{not json", inside).stdout)["decision"], "deny")
        self.assertEqual(ask("{not json", clean_env()).stdout, b"")

    def test_install_keeps_other_hooks(self) -> None:
        """R014: installing adds one named hook (PreToolUse, matcher *), keeps every other hook, reports no change on a second
        install, creates the file and folder if missing; installed() tells whether the hook is in a hooks.json text."""
        hooks = self.root / "config" / "hooks.json"
        hooks.parent.mkdir()
        other = {"order11": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": "x"}]}]}}
        hooks.write_text(json.dumps(other), encoding="utf-8")
        self.assertTrue(agy_gate.install(hooks, "python"))
        self.assertFalse(agy_gate.install(hooks, "python"))
        data = json.loads(hooks.read_text(encoding="utf-8"))
        self.assertEqual(data["order11"], other["order11"])
        entry = data[agy_gate.HOOK_NAME]["PreToolUse"][0]
        self.assertEqual(entry["matcher"], "*")
        self.assertEqual(entry["hooks"][0]["command"], f"python {(HOOKS / 'agy_gate.py').resolve().as_posix()}")
        self.assertTrue(agy_gate.installed(hooks.read_text(encoding="utf-8")))
        self.assertFalse(agy_gate.installed(json.dumps(other)))
        fresh = self.root / "new" / "hooks.json"
        self.assertTrue(agy_gate.install(fresh, "python"))
        self.assertTrue(agy_gate.installed(fresh.read_text(encoding="utf-8")))

    def test_the_engines_entry_is_the_installers(self) -> None:
        """R014: the entry the engine writes before a Gemini run (`agy.hook_entry`) is the one this installer writes,
        so either one finds the other's work in place."""
        hooks = self.root / "hooks.json"
        self.assertTrue(agy_gate.install(hooks, "python"))
        data = json.loads(hooks.read_text(encoding="utf-8"))
        self.assertEqual(data[agy.HOOK_NAME], agy.hook_entry(support.CODE, "python"))

    def test_the_installer_quotes_paths_with_spaces_as_the_engine_does(self) -> None:
        """R014 (G3 check M3): a Python or a hook folder with a space in its path is put in double quotes, or agy (which
        hands the command to cmd.exe as written, and skips a hook that fails) would run without the gate; the entry is
        still the engine's. The hooks are copied to a folder with a space for this."""
        code = self.root / "my code"
        (code / "hooks").mkdir(parents=True)
        for name in ("gate.py", "agy_gate.py"):
            (code / "hooks" / name).write_bytes((HOOKS / name).read_bytes())
        spec = importlib.util.spec_from_file_location("v2_hooks_test_spaced_agy_gate", code / "hooks" / "agy_gate.py")
        assert spec is not None and spec.loader is not None
        spaced = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(spaced)
        python = "C:\\Program Files\\Python313\\python.exe"
        hooks = self.root / "hooks.json"
        self.assertTrue(spaced.install(hooks, python))
        command = json.loads(hooks.read_text(encoding="utf-8"))[agy.HOOK_NAME]["PreToolUse"][0]["hooks"][0]["command"]
        script = (code / "hooks" / "agy_gate.py").resolve().as_posix()
        self.assertEqual(command, f'"{python}" "{script}"')
        self.assertEqual(json.loads(hooks.read_text(encoding="utf-8"))[agy.HOOK_NAME],
                         agy.hook_entry(code.resolve(), python))
        self.assertTrue(agy_gate.install(hooks, "python"))         # no space anywhere: no quotes
        command = json.loads(hooks.read_text(encoding="utf-8"))[agy.HOOK_NAME]["PreToolUse"][0]["hooks"][0]["command"]
        self.assertEqual(command, f"python {(HOOKS / 'agy_gate.py').resolve().as_posix()}")


class NeverRead(unittest.TestCase):
    """R019 (real check R1, `safety`): during a Gemini run the gate refuses to read what the run's rules cover, since agy
    ignores a rule with a wildcard. The state is the engine's own (`agy.gate_state`), and the files are made after it. The
    run has a folder `w` and an extra one whose name has a space and a bracket."""

    DENY = ("Read(**/*.decoy)", "Read(held/**)", "Read(/top/**)", "Read(raw_[0-9].{csv,mat})", "Read(~/private/**)")

    def setUp(self) -> None:
        cm = support.temp_root()
        self.root = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.w, self.extra, self.outside = self.root / "w", self.root / "extra [1]", self.root / "outside"
        self.outside.mkdir()
        self.state(*self.DENY, f"Read({self.outside.as_posix()}/*.csv)")
        for folder in (self.w, self.extra):
            for name in ("note.decoy", "a longer name.decoy", "deep/note.decoy", "deep/held/far.txt", "held/far.txt", "top/t.txt",
                         "raw_1.csv", "deep/raw_2.mat", "plain.txt", "deep/top/t.txt", "raw_x.csv", "~$draft (1).docx", "100%.txt"):
                self.write(folder / name)
        for name in ("outside/x.csv", "outside/plain.txt", "private/key"):
            self.write(self.root / name)

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")

    def state(self, *deny: str, ubuntu: bool = False, **more: Any) -> None:
        spec = phases.RunSpec(kind="execute", prompt="p", cwd=self.w, tools=["Read"], model="m", effort=None, ubuntu=ubuntu,
                              writable=[str(self.w / "*")], wrap_up_writable=[], wrap_up_message="Stop now.", deny=list(deny),
                              add_dirs=[self.extra])
        found = agy.gate_state(spec, home=self.root, ubuntu_home="/home/u")
        (self.root / "gate.json").write_text(json.dumps({**found, **more}), encoding="utf-8")
        self.env = {"IDLE_RUNNER": "1", "IDLE_RUNNER_GATE": str(self.root / "gate.json")}

    def why(self, name: str, **args: Any) -> str:
        """The reason of a refusal, "" when the call is let through."""
        out = agy_gate.decide(event(name, **args), self.env)
        return "" if out is None else str(out["reason"])

    def read(self, path: Path | str) -> str:
        return self.why("read_file", Path=str(path))

    def junction(self, link: Path, target: Path) -> None:
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
        self.addCleanup(lambda: os.path.isjunction(link) and os.rmdir(link))

    def test_the_hook_as_a_process(self) -> None:
        """As agy runs it, from a folder that isn't the run's: the state read from its file, on Windows and with Ubuntu's
        paths."""
        def ask(path: str) -> bytes:
            return subprocess.run([sys.executable, str(HOOKS / "agy_gate.py")], env=clean_env(**self.env), cwd=self.outside,
                                  input=json.dumps(event("read_file", Path=path)).encode("utf-8"), capture_output=True,
                                  timeout=60, creationflags=NO_WINDOW).stdout
        for ubuntu in (False, True):
            self.state(*self.DENY, ubuntu=ubuntu)
            for folder in (self.w, self.extra):
                form = wsl.to_linux(folder) if ubuntu else str(folder)
                for name in ("note.decoy", "deep/held/far.txt", "top/t.txt"):
                    asked = f"{form}/{name}"
                    self.assertEqual(json.loads(ask(asked)), {
                        "decision": "deny", "reason": f"This run may never read {asked}: go on without it."})
                self.assertEqual(ask(f"{form}/plain.txt"), b"")
            self.assertEqual(json.loads(ask("deep/note.decoy"))["decision"], "deny")
            self.assertEqual(ask("deep/top/t.txt"), b"")

    def test_every_form_of_a_rule_in_every_folder_on_both_sides(self) -> None:
        for ubuntu in (False, True):
            self.state(*self.DENY, ubuntu=ubuntu)
            for folder in (self.w, self.extra):
                form = f"{wsl.to_linux(folder)}/" if ubuntu else f"{folder}\\"
                for name in ("note.decoy", "deep/note.decoy", "held/far.txt", "deep/held/far.txt", "top/t.txt", "raw_1.csv",
                             "deep/raw_2.mat"):
                    for asked in (form + name, form[:7] + form[7:].upper() + name.upper(), f"{form}deep/../{name}", name,
                                  f"./deep/.././{name}", json.dumps(form + name)):
                        self.assertIn("may never read", self.read(asked), (asked, ubuntu))
                for name in ("plain.txt", "deep/top/t.txt", "raw_x.csv", "~$draft (1).docx", "100%.txt", "not-there.txt"):
                    for asked in (form + name, name):
                        self.assertEqual(self.read(asked), "", (asked, ubuntu))

    def test_places_outside_the_runs_folders(self) -> None:
        """A rule that names a place on the disk or the home holds there too; what no rule covers is left to agy's checks."""
        rule = f"Read({self.outside.as_posix()}/*.csv)"
        for ubuntu in (False, True):
            self.state(*self.DENY, rule, "Read(../outside/sub/**)", ubuntu=ubuntu)
            for name in ("outside/x.csv", "private/key", "w/../outside/x.csv", "outside/sub/y"):
                self.assertIn("may never read", self.read(wsl.to_linux(self.root / name) if ubuntu else self.root / name), name)
            self.assertIn("may never read", self.read("../outside/x.csv"))
            self.assertEqual(self.read(self.outside / "plain.txt"), "")
        self.assertIn("may never read", self.read("/home/u/private/key"))                      # Ubuntu's home and Windows'
        with mock.patch.dict(os.environ, {"USERPROFILE": str(self.root), "HOME": str(self.root)}):
            self.assertIn("may never read", self.read("~/private/key"))
        with mock.patch.object(agy_gate.os, "getcwd", return_value=str(self.w / "held")):       # wherever agy starts the hook
            self.assertIn("may never read", self.read("far.txt"))
        self.assertEqual(self.read("far.txt"), "")
        self.state(rule, "Read(//etc/*.conf)", f"Read(//m*{wsl.to_linux(self.outside)[4:]}/*.bin)", ubuntu=True)
        self.assertIn("may never read", self.read(wsl.to_linux(self.outside / "x.bin")))
        self.assertIn("may never read", self.read("/etc/x.conf"))
        self.assertEqual(self.read("/etc/x.txt"), "")

    @unittest.skipUnless(os.name == "nt", "Windows' own names for a file")
    def test_windows_other_names_for_a_file(self) -> None:
        for name in ("note.decoy.", "note.decoy ", "held.\\far.txt"):
            self.assertIn("may never read", self.read(f"{self.w}\\{name}"), name)
        self.assertIn("may never read", self.read(str(self.w)[2:] + "\\note.decoy"))                 # from the drive's top
        if (self.w / "ALONGE~1.DEC").exists():                                  # where the disk makes short names
            self.assertIn("may never read", self.read(self.w / "ALONGE~1.DEC"))
        for asked in (f"{self.w}\\plain.txt::$DATA", f"\\\\?\\{self.w}\\plain.txt", "//localhost/c$/w/plain.txt", "C:plain.txt",
                      (self.w / "plain.txt").as_uri(), "a\0b", "x\ny", "deep/" * 300 + "plain.txt"):
            self.assertIn("can't tell which file", self.read(asked), asked)

    def test_a_short_name_that_is_not_undone(self) -> None:
        """Ubuntu opens `ANOTHE~1.DEC`, and its `realpath` doesn't say that it is `another name.decoy`: such a name is known by
        its folder not listing it."""
        short = self.w / "ANOTHE~1.TXT"
        self.write(short)
        self.assertEqual(self.read(short), "")                                  # its own name: the folder lists it
        with mock.patch.object(agy_gate.os, "listdir", return_value=["another name.decoy", "plain.txt"]):
            self.assertIn("can't tell which file", self.read(short))
            self.assertEqual(self.read(self.w / "plain.txt"), "")

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_through_a_link(self) -> None:
        """The path as it was asked for and its real place both count, for a link made during the run too; one that leads out
        of the run's folders is refused whatever it leads to. The words never name the real place."""
        self.junction(self.w / "to_held", self.w / "deep" / "held")
        self.junction(self.w / "out", self.outside)
        self.junction(self.w / "to_deep", self.extra / "deep")
        self.junction(self.extra / "only_here", self.extra / "held")
        for ubuntu in (False, True):
            self.state(*self.DENY, ubuntu=ubuntu)
            form = wsl.to_linux(self.w) if ubuntu else str(self.w)
            for name in ("to_held/far.txt", "to_deep/note.decoy", "to_deep/held/far.txt"):
                self.assertEqual(self.read(f"{form}/{name}"), f"This run may never read {form}/{name}: go on without it.")
            self.assertIn("may never read", self.read("only_here/far.txt"))
            self.assertEqual(self.read("out/plain.txt"), "out/plain.txt leads out of this run's folders, so it isn't read.")
            self.assertEqual(self.read(f"{form}/to_deep/top/t.txt"), "")

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_run_folder_that_is_a_link(self) -> None:
        real, link = self.w, self.root / "linked"
        self.junction(link, real)
        self.w = link
        self.state(*self.DENY)
        for folder in (real, link):
            self.assertIn("may never read", self.read(folder / "note.decoy"))
            self.assertEqual(self.read(folder / "plain.txt"), "")

    def test_other_tools_and_arguments(self) -> None:
        """Whatever tool names a covered path, in whatever argument; a tool that shows lines of many files is refused while a
        rule covers something in the run's folders."""
        note = str(self.w / "note.decoy")
        for name, args in (("view_file", {"AbsolutePath": note}), ("view_code_item", {"File": note}),
                           ("list_dir", {"DirectoryPath": str(self.w / "held")}), ("list_dir", {"DirectoryPath": str(self.w / "top")}),
                           ("read_many", {"files": [{"path": "plain.txt"}, {"path": note}]}),
                           ("read_many", {"FilePaths": ["plain.txt", note]}), ("read_file", {"Path": {"value": note}}),
                           ("edit_file", {"Path": note}), ("move_file", {"Source": note, "Destination": str(self.w / "x.txt")})):
            self.assertIn("may never read", self.why(name, **args), (name, args))
        self.assertIn("names no file", self.why("read_file", Name="x"))
        self.assertIn("could show a file", self.why("grep_search", SearchPath=str(self.w), Query="x"))
        for name, args in (("list_dir", {"DirectoryPath": str(self.w)}), ("write_file", {"Path": note, "Content": "a:b"}),
                           ("edit_file", {"Path": str(self.w / "plain.txt")}), ("update_steps", {"steps": [{"title": "a: b"}]})):
            self.assertEqual(self.why(name, **args), "", (name, args))
        self.state(*self.DENY, network=True)
        self.assertEqual(self.why("read_url_content", Url="https://pypi.org/x"), "")
        self.assertIn("can't tell", self.why("read_url_content", Url=(self.w / "note.decoy").as_uri()))
        self.state(*self.DENY, mode="wrap_up")
        self.assertIn("may never read", self.read(note))
        self.assertEqual(self.read(self.w / "plain.txt"), "")
        self.state("Bash(rm:*)")
        self.assertEqual(self.why("grep_search", SearchPath=str(self.w), Query="x") + self.read(note), "")

    def test_a_state_without_such_rules_or_with_broken_ones(self) -> None:
        """v1's gate file has no "never_read"; one that can't be understood lets nothing be read."""
        plain = self.w / "plain.txt"
        self.state(never_read=None)
        self.assertEqual(self.read(plain), "")
        for broken in ("x", {}, [1], [{"folder": "x"}], [{"folder": 1, "paths": "x"}]):
            self.state(never_read=broken)
            self.assertEqual(self.read(plain), agy_gate.NO_GATE, broken)
        self.state(never_read=[{"folder": "", "paths": "("}])
        done = subprocess.run([sys.executable, str(HOOKS / "agy_gate.py")], env=clean_env(**self.env), capture_output=True,
                              input=json.dumps(event("read_file", Path=str(plain))).encode("utf-8"), timeout=60,
                              creationflags=NO_WINDOW)
        self.assertEqual(json.loads(done.stdout)["decision"], "deny")


# ---- the heartbeat -----------------------------------------------------------------------------------------------

class Heartbeat(unittest.TestCase):
    def test_it_writes_the_time_under_the_data_root_given(self) -> None:
        """Z18: `--data` or THINKERER_DATA; the time as v1 writes it (whole seconds and a line end); nothing else is written."""
        with support.temp_root() as root:
            before = time.time()
            self.assertEqual(run_hook("heartbeat", "{}", ("--data", str(root))).returncode, 0)
            text = (root / "state" / "heartbeat").read_text(encoding="utf-8")
            self.assertRegex(text, r"^\d+\n$")
            self.assertLessEqual(abs(float(text) - before), 120)
            self.assertEqual(tree(root), ["state/heartbeat"])
        with support.temp_root() as root:
            self.assertEqual(run_hook("heartbeat", "", env=clean_env(THINKERER_DATA=str(root))).returncode, 0)
            self.assertEqual(tree(root), ["state/heartbeat"])
        with support.temp_root() as root:
            self.assertEqual(run_hook("heartbeat", "{}", (f"--data={root}",)).returncode, 0)
            self.assertEqual(tree(root), ["state/heartbeat"])

    def test_the_argument_wins_over_the_environment(self) -> None:
        """SPEC 4.6: `--data` first, then THINKERER_DATA."""
        with support.temp_root() as one, support.temp_root() as two:
            run_hook("heartbeat", "{}", ("--data", str(one)), env=clean_env(THINKERER_DATA=str(two)))
            self.assertEqual((tree(one), tree(two)), (["state/heartbeat"], []))

    def test_each_beat_replaces_the_last_and_leaves_no_temporary_file(self) -> None:
        """Silent question 5: the write is atomic (a whole file replaces the old one, no leftover)."""
        with support.temp_root() as root:
            (root / "state").mkdir()
            (root / "state" / "heartbeat").write_text("1\n", encoding="utf-8")
            run_hook("heartbeat", "{}", ("--data", str(root)))
            self.assertGreater(float((root / "state" / "heartbeat").read_text(encoding="utf-8")), 1e9)
            self.assertEqual(tree(root), ["state/heartbeat"])

    def test_nothing_inside_a_runners_run(self) -> None:
        """Z18: with IDLE_RUNNER set (the runner's own sessions) the heartbeat does nothing."""
        with support.temp_root() as root:
            r = run_hook("heartbeat", "{}", ("--data", str(root)), env=clean_env(IDLE_RUNNER="1"))
            self.assertEqual(r.returncode, 0)
            self.assertEqual(tree(root), [])

    def test_a_data_root_that_cant_be_one_does_nothing(self) -> None:
        """Silent question 1: the code folder, no root at all and a root that is a file make it do nothing, and exit 0."""
        r = run_hook("heartbeat", "{}", ("--data", str(support.CODE)))
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""))
        self.assertFalse((support.CODE / "state").exists())
        with support.temp_root() as root:
            (root / "afile").write_text("x", encoding="utf-8")
            for args, env in (((), clean_env(THINKERER_DATA=str(root / "afile"))), (("--data",), clean_env()),
                              (("--data", ""), clean_env(THINKERER_DATA=str(root / "afile")))):
                r = run_hook("heartbeat", "{}", args, env=env)
                self.assertEqual((r.returncode, r.stdout), (0, b""), args)
            self.assertEqual(tree(root), ["afile"])

    def test_the_argument_reader(self) -> None:
        """SPEC 4.6: `--data <root>` and `--data=<root>` are read; a missing value and other words are not."""
        beat = load("heartbeat")
        self.assertEqual(beat.data_arg(["--data", "x"]), "x")
        self.assertEqual(beat.data_arg(["-q", "--data=y", "z"]), "y")
        self.assertIsNone(beat.data_arg(["--data"]))
        self.assertIsNone(beat.data_arg(["--other", "x"]))
        self.assertIsNone(beat.data_arg([]))

    def test_the_hook_finds_its_code_folder_from_its_own_place(self) -> None:
        """SPEC 4.6: v2\\ is the hook's parent folder's parent (never `parents[2]` of a v1 layout)."""
        self.assertEqual(load("heartbeat").CODE, support.CODE)
        self.assertEqual(load("statusline").CODE, support.CODE)


# ---- the status line ---------------------------------------------------------------------------------------------

def limits(five: float = 42, seven: float = 12.5) -> str:
    reset = time.time() + 3600
    return json.dumps({"cwd": "C:\\Somewhere\\app", "session_id": "s-1", "model": {"id": "m"},
                       "rate_limits": {"five_hour": {"used_percentage": five, "resets_at": reset},
                                       "seven_day": {"used_percentage": seven, "resets_at": reset + 86400}}})


class StatusLine(unittest.TestCase):
    def test_it_shows_and_saves_the_chats_use(self) -> None:
        """Q038: the bar's text, and the reading saved (source "chat", nothing but the numbers) under the data root given."""
        with support.temp_root() as root:
            r = run_hook("statusline", limits(), ("--data", str(root)))
            self.assertEqual(r.returncode, 0)
            shown = r.stdout.decode("utf-8")
            self.assertRegex(shown, r"^5-hour 42% \(resets \d\d:\d\d\) · week 12\.5%\n$")
            saved = json.loads((root / "state" / "usage.json").read_text(encoding="utf-8"))
            self.assertEqual((saved["five_hour"]["util"], saved["seven_day"]["util"], saved["source"]), (42, 12.5, "chat"))
            text = (root / "state" / "usage.json").read_text(encoding="utf-8")
            for private in ("Somewhere", "s-1"):
                self.assertNotIn(private, text)
            self.assertIn("state/usage.json", tree(root))
            self.assertLessEqual(set(tree(root)), {"state/usage.json", "state/locks/usage.lock"})

    def test_the_environment_names_the_root_too(self) -> None:
        """Q038, SPEC 4.6: THINKERER_DATA works as `--data`."""
        with support.temp_root() as root:
            r = run_hook("statusline", limits(), env=clean_env(THINKERER_DATA=str(root)))
            self.assertEqual(r.returncode, 0)
            self.assertTrue((root / "state" / "usage.json").is_file())

    def test_a_week_alone_and_no_limits(self) -> None:
        """Q038: it prints what limits it is given, and nothing when there are none."""
        with support.temp_root() as root:
            text = json.dumps({"rate_limits": {"seven_day": {"used_percentage": 79, "resets_at": time.time() + 9000}}})
            self.assertEqual(run_hook("statusline", text, ("--data", str(root))).stdout.decode("utf-8"), "week 79%\n")
            for given in ("{}", '{"rate_limits": {}}', '{"rate_limits": 5}', "[]"):
                self.assertEqual(run_hook("statusline", given, ("--data", str(root))).stdout.strip(), b"", given)

    def test_broken_input_prints_nothing(self) -> None:
        """Q038: the status bar never fails: broken JSON, empty input and bad numbers print nothing and exit 0."""
        with support.temp_root() as root:
            for given in ("{not json", "", "\xff", json.dumps({"rate_limits": {"five_hour": {"used_percentage": "x",
                                                                                           "resets_at": 5}}})):
                r = run_hook("statusline", given, ("--data", str(root)))
                self.assertEqual((r.returncode, r.stdout.strip()), (0, b""), given)
            self.assertEqual(tree(root), [])

    def test_a_runners_own_run_saves_nothing(self) -> None:
        """Q038: with IDLE_RUNNER set the line is shown but nothing is saved."""
        with support.temp_root() as root:
            r = run_hook("statusline", limits(), ("--data", str(root)), env=clean_env(IDLE_RUNNER="1"))
            self.assertTrue(r.stdout.decode("utf-8").startswith("5-hour 42%"))
            self.assertEqual(tree(root), [])

    def test_a_data_root_that_cant_be_one_prints_nothing(self) -> None:
        """Silent question 1: a broken data root makes the status line do nothing, and exit 0."""
        r = run_hook("statusline", limits(), ("--data", str(support.CODE)))
        self.assertEqual((r.returncode, r.stdout.strip(), r.stderr), (0, b"", b""))
        self.assertFalse((support.CODE / "state").exists())

    def test_the_saved_reading_merges_with_the_last_one(self) -> None:
        """Silent question 5: a second chat's lower number in the same window never lowers the saved use (the usage rules
        and lock of step 14 apply), and an unchanged reading inside 30 seconds saves nothing new."""
        with support.temp_root() as root:
            reset = time.time() + 3600
            def text(five: float) -> str:
                return json.dumps({"rate_limits": {"five_hour": {"used_percentage": five, "resets_at": reset}}})
            run_hook("statusline", text(60), ("--data", str(root)))
            run_hook("statusline", text(34), ("--data", str(root)))
            saved = json.loads((root / "state" / "usage.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["five_hour"]["util"], 60)


if __name__ == "__main__":
    unittest.main()
