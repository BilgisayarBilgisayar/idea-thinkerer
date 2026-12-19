"""Acceptance tests of step 25 (G3 brief, recipe 1.1): an agy (Gemini) run's checks and its hook entry.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
Nothing here touches the real ~\\.gemini: the hooks file is a temporary one.
"""
import support  # noqa: F401

import json
import sys
import unittest
from pathlib import Path

if not (support.CODE / "steps" / "25-report.md").exists():
    raise unittest.SkipTest("step 25 isn't built yet (no v2\\steps\\25-report.md)")

from thinkerer.engine import agy  # noqa: E402
from thinkerer.engine.phases import RunSpec  # noqa: E402

V1_ENTRY = {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command",
                                                       "command": "python C:/v1/runner/hooks/agy_gate.py",
                                                       "timeout": 10}]}]}
LOG_OK = ("Print mode: enabling terminal sandbox for this session\n"
          "Print mode: applying agent mode accept-edits\n"
          "settings: toolPermission=proceed-in-sandbox\n")


def spec(cwd, **kw):
    base = dict(kind="execute", prompt="p", cwd=cwd, tools=["Read"], model="m", effort=None,
                writable=[str(cwd / "app" / "*"), str(cwd / "item.json")], wrap_up_writable=[str(cwd / "PROGRESS.md")],
                wrap_up_message="w", protected=[str(cwd / "item.json")])
    base.update(kw)
    return RunSpec(**base)


class Stops(unittest.TestCase):
    def test_which_stops_are_agys_failures(self):
        """S017: agy's own failures count as a try; quota and the network don't."""
        self.assertEqual(agy.HOOK_NAME, "idea-thinkerer-v2-gate")
        for stop in ("error: agy refused an action: write_file", "error: agy returned an empty response",
                     "killed: " + agy.NO_SANDBOX, agy.WROTE_OUTSIDE):
            self.assertTrue(agy.is_failure(stop), stop)
        for stop in ("error: agy ended with RESOURCE_EXHAUSTED quota", "finished", agy.UNREACHED,
                     "wrap-up: Gemini's 5-hour usage reached 90%"):
            self.assertFalse(agy.is_failure(stop), stop)


class SafeCommand(unittest.TestCase):
    def test_the_safety_flags_are_required(self):
        """S012: agy starts only with accept-edits, the sandbox, its settings and its log, and v1's settings."""
        with support.temp_root() as root:
            settings = agy.run_settings(spec(root))
            ok = ["agy", "--mode", "accept-edits", "--sandbox", "--settings", "s.json", "--log-file", "l.log"]
            agy.assert_safe_command(ok, settings)
            bad_cmds = [ok + ["--dangerously-skip-permissions"], ok + ["-c"], ok + ["--continue"],
                        [x for x in ok if x != "--sandbox"], ok[:1] + ["--mode", "plan"] + ok[3:],
                        ok[:4] + ok[6:], ok[:6]]
            for cmd in bad_cmds:
                with self.assertRaises(RuntimeError, msg=cmd):
                    agy.assert_safe_command(cmd, settings)
            for key, value in (("toolPermission", "ask"), ("enableTerminalSandbox", False),
                               ("allowNonWorkspaceAccess", True)):
                with self.assertRaises(RuntimeError, msg=key):
                    agy.assert_safe_command(ok, {**settings, key: value})
            with self.assertRaises(RuntimeError):
                agy.assert_safe_command(ok, {**settings, "permissions": {"deny": []}})


class Logs(unittest.TestCase):
    def test_the_log_proves_the_sandbox(self):
        """R020: the three lines must be there, and no rule-less permissions."""
        self.assertEqual(agy.check_agy_log(LOG_OK), [])
        self.assertEqual(agy.check_agy_log(LOG_OK.replace("accept-edits", "default")),
                         ["missing 'Print mode: applying agent mode accept-edits'"])
        self.assertEqual(agy.check_agy_log(LOG_OK + "permissions=<nil>\n"), ["found 'permissions=<nil>'"])

    def test_the_workspace_is_the_runs_own(self):
        """R021: agy's workspace must be the run's folders (case and slashes ignored)."""
        sp = spec(Path("C:\\data\\w"), add_dirs=[Path("C:\\data\\shared")])
        self.assertIsNone(agy.workspace_problem("nothing yet", sp))
        self.assertIsNone(agy.workspace_problem("workspaceDirs=[c:/DATA/w C:\\data\\shared]", sp))
        self.assertEqual(agy.workspace_problem("workspaceDirs=[C:\\data]", sp), "agy took C:\\data as its workspace")


class Hook(unittest.TestCase):
    def test_v2s_entry_is_added_beside_v1s(self):
        """R023, call 3: v2's entry is added once; v1's and any other hook stay as they were."""
        with support.temp_root() as root:
            hooks = root / "hooks.json"
            hooks.write_text(json.dumps({"idea-thinkerer-gate": V1_ENTRY, "other": {"x": 1}}), encoding="utf-8")
            self.assertIsNone(agy.ensure_gate_hook(support.CODE, hooks, "python"))
            data = json.loads(hooks.read_text(encoding="utf-8"))
            self.assertEqual(data["idea-thinkerer-gate"], V1_ENTRY)
            self.assertEqual(data["other"], {"x": 1})
            self.assertEqual(data[agy.HOOK_NAME], agy.hook_entry(support.CODE, "python"))
            self.assertEqual(data[agy.HOOK_NAME]["PreToolUse"][0]["hooks"][0]["command"],
                             "python " + (support.CODE / "hooks" / "agy_gate.py").as_posix())
            before = hooks.read_bytes()
            self.assertIsNone(agy.ensure_gate_hook(support.CODE, hooks, "python"))
            self.assertEqual(hooks.read_bytes(), before)

    def test_a_file_it_cant_read_is_left_alone(self):
        """R023: a hooks file that isn't a JSON object stops the run and is never overwritten."""
        with support.temp_root() as root:
            for text in ("{broken", "[1, 2]"):
                hooks = root / "hooks.json"
                hooks.write_text(text, encoding="utf-8")
                problem = agy.ensure_gate_hook(support.CODE, hooks, "python")
                self.assertIsInstance(problem, str)
                self.assertEqual(hooks.read_text(encoding="utf-8"), text)
            fresh = root / "new" / "hooks.json"
            self.assertIsNone(agy.ensure_gate_hook(support.CODE, fresh, "python"))
            self.assertEqual(list(json.loads(fresh.read_text(encoding="utf-8"))), [agy.HOOK_NAME])


class Guards(unittest.TestCase):
    def test_the_child_environment(self):
        """S016: IDLE_RUNNER=1 and the run's gate, so either version's hook guards the run."""
        env = agy.child_env({"PATH": "p", "IDLE_RUNNER": "0"}, Path("C:\\s\\gate.json"))
        self.assertEqual((env["IDLE_RUNNER"], env["IDLE_RUNNER_GATE"], env["PATH"]), ("1", "C:\\s\\gate.json", "p"))

    def test_changes_outside_the_list(self):
        """S013: files made, changed or deleted outside the write lists, or protected, fail the run."""
        with support.temp_root() as w:
            (w / "app").mkdir()
            (w / ".git").mkdir()
            for name, text in (("app/a.py", "a"), ("item.json", "{}"), ("old.txt", "o"), (".git/x", "g"),
                               ("PROGRESS.md", "p")):
                (w / name).write_text(text, encoding="utf-8")
            before = agy.snapshot([w])
            self.assertNotIn(str(w / ".git" / "x"), before)
            (w / "app" / "a.py").write_text("changed", encoding="utf-8")
            (w / "PROGRESS.md").write_text("more progress", encoding="utf-8")
            (w / "item.json").write_text('{"x": 1}', encoding="utf-8")
            (w / "evil.txt").write_text("e", encoding="utf-8")
            (w / "old.txt").unlink()
            got = agy.outside_changes(before, agy.snapshot([w]), spec(w))
            self.assertEqual(got, sorted([str(w / "evil.txt"), str(w / "item.json"), str(w / "old.txt")]))

    def test_the_gate_rules(self):
        """The copies of v1's gate.norm and gate.matches: drives ignore case, slashes are one."""
        self.assertEqual(agy.norm("C:\\A\\b"), "c:/a/b")
        self.assertEqual(agy.norm("/mnt/c/A/b"), "c:/a/b")
        self.assertTrue(agy.matches("C:\\W\\App\\x.py", ["c:/w/app/*"]))
        self.assertFalse(agy.matches("C:\\W\\other.py", ["c:/w/app/*"]))

    def test_usage_text(self):
        """agy usage --json's stdout, or None when agy fails."""
        class Done:
            def __init__(self, code, out):
                self.returncode, self.stdout = code, out

        self.assertEqual(agy.usage_text(exe=[sys.executable], run=lambda *a, **k: Done(0, "{}")), "{}")
        self.assertIsNone(agy.usage_text(exe=[sys.executable], run=lambda *a, **k: Done(1, "")))

        def missing(*a, **k):
            raise FileNotFoundError("agy")

        self.assertIsNone(agy.usage_text(exe=[sys.executable], run=missing))


if __name__ == "__main__":
    unittest.main()
