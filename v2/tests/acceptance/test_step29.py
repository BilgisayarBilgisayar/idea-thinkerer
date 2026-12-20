"""Acceptance tests of step 29 (G3 brief, recipe 1.1): v2's hooks.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
The hooks run as processes on a temporary data root; nothing is installed anywhere.
"""
import support  # noqa: F401

import ast
import importlib.util
import json
import os
import subprocess
import sys
import time
import unittest

if not (support.CODE / "steps" / "29-report.md").exists():
    raise unittest.SkipTest("step 29 isn't built yet (no v2\\steps\\29-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import activity, agy, phases  # noqa: E402

HOOKS = support.CODE / "hooks"
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def load(name):
    spec = importlib.util.spec_from_file_location(f"v2_hook_{name}", HOOKS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if k not in ("IDLE_RUNNER", "IDLE_RUNNER_GATE", "THINKERER_DATA")}
    env.update(extra)
    return env


def hook(name, stdin, args=(), env=None):
    return subprocess.run([sys.executable, str(HOOKS / f"{name}.py"), *args], input=stdin.encode(),
                          capture_output=True, timeout=60, env=env or clean_env(), creationflags=NO_WINDOW)


class Files(unittest.TestCase):
    def test_the_hooks_are_v2s_own_and_standalone(self):
        """SPEC 4.6, call 3: four hooks; the gates import nothing of thinkerer; agy's hook has v2's name."""
        for name in ("gate", "agy_gate", "heartbeat", "statusline"):
            self.assertTrue((HOOKS / f"{name}.py").is_file(), name)
        probe = ("import importlib.util, sys; s = importlib.util.spec_from_file_location('h', sys.argv[1]); "
                 "s.loader.exec_module(importlib.util.module_from_spec(s)); "
                 "sys.exit(any(m.split('.')[0] == 'thinkerer' for m in sys.modules))")
        for name in ("gate", "agy_gate"):
            r = subprocess.run([sys.executable, "-I", "-c", probe, str(HOOKS / f"{name}.py")], capture_output=True,
                               timeout=60, env=clean_env(), creationflags=NO_WINDOW)
            self.assertEqual(r.returncode, 0, (name, r.stderr))
            # Loading runs only the top level: an import inside a function or under `if __name__` is found here.
            tree = ast.parse((HOOKS / f"{name}.py").read_text(encoding="utf-8"))
            found = [node.lineno for node in ast.walk(tree)
                     if (isinstance(node, ast.Import) and any(a.name.split(".")[0] == "thinkerer" for a in node.names))
                     or (isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "thinkerer")]
            self.assertEqual(found, [], (name, "imports thinkerer at these lines"))
        self.assertEqual(load("agy_gate").HOOK_NAME, agy.HOOK_NAME)

    def test_the_engine_and_the_gate_match_paths_alike(self):
        """agy.norm and agy.matches agree with hooks\\gate.py's on v1's path cases."""
        gate = load("gate")
        for path in ("C:\\A\\b", "/mnt/c/A/b", "c:/a/../a/b", "/home/u/x", "C:\\a\\b\\"):
            self.assertEqual(agy.norm(path), gate.norm(path), path)
        cases = [("C:\\W\\App\\x.py", ["c:/w/app/*"]), ("C:\\W\\other.py", ["c:/w/app/*"]),
                 ("/mnt/c/w/app/x.py", ["C:\\w\\app\\*"]), ("C:\\w\\item.json", ["C:\\w\\*.md"])]
        for path, patterns in cases:
            self.assertEqual(agy.matches(path, patterns), gate.matches(path, patterns), path)

    def test_audit_commands(self):
        """A019: the audit run's allowed command shapes are v1's list."""
        self.assertTrue(phases.AUDIT_SHELL_ALLOW)
        self.assertTrue(all(isinstance(x, str) for x in phases.AUDIT_SHELL_ALLOW))


class Heartbeat(unittest.TestCase):
    def test_it_writes_the_time_to_the_data_root_given(self):
        """Z18, SPEC 4.6: --data or THINKERER_DATA; the time as v1 writes it; nothing under IDLE_RUNNER."""
        with support.temp_root() as root:
            before = time.time()
            self.assertEqual(hook("heartbeat", "{}", ["--data", str(root)]).returncode, 0)
            beat = float((root / "state" / "heartbeat").read_text(encoding="utf-8").split()[0])
            self.assertLessEqual(abs(beat - before), 120)
        with support.temp_root() as root:
            self.assertEqual(hook("heartbeat", "{}", env=clean_env(THINKERER_DATA=str(root))).returncode, 0)
            self.assertTrue((root / "state" / "heartbeat").is_file())
        with support.temp_root() as root:
            r = hook("heartbeat", "{}", ["--data", str(root)], env=clean_env(IDLE_RUNNER="1"))
            self.assertEqual(r.returncode, 0)
            self.assertFalse((root / "state" / "heartbeat").exists())

    def test_a_bad_data_root_does_nothing(self):
        """Silent question 1: a data root that can't be one makes the hook do nothing, and exit 0."""
        r = hook("heartbeat", "{}", ["--data", str(support.CODE)])
        self.assertEqual(r.returncode, 0)
        self.assertFalse((support.CODE / "state").exists())


class StatusLine(unittest.TestCase):
    def test_the_status_line_shows_and_saves_the_limits(self):
        """Q038: the bar's text, and the reading saved under the data root given."""
        reset = time.time() + 3600
        text = json.dumps({"rate_limits": {"five_hour": {"used_percentage": 42, "resets_at": reset},
                                           "seven_day": {"used_percentage": 12.5, "resets_at": reset + 86400}},
                           "workspace": {"current_dir": "C:\\somewhere"}})
        with support.temp_root() as root:
            r = hook("statusline", text, ["--data", str(root)])
            self.assertEqual(r.returncode, 0)
            out = r.stdout.decode("utf-8")
            self.assertTrue(out.startswith("5-hour 42% (resets "), out)
            self.assertIn("week 12.5%", out)
            self.assertTrue((root / "state" / "usage.json").is_file())
            self.assertNotIn("somewhere", (root / "state" / "usage.json").read_text(encoding="utf-8"))

    def test_broken_input_prints_nothing(self):
        """The status bar never fails."""
        with support.temp_root() as root:
            r = hook("statusline", "{not json", ["--data", str(root)])
            self.assertEqual((r.returncode, r.stdout.strip()), (0, b""))


class Broken(unittest.TestCase):
    def test_a_broken_activity_hook_is_noticed(self):
        """Z18: sessions more than 10 minutes newer than the heartbeat."""
        with support.temp_root() as root:
            ctx = Context(data=root / "data", code=support.CODE, config=config.load(None, support.CODE),
                          settings={}, projects={})
            folder = root / "transcripts" / "C--Users-someone-myproject"
            folder.mkdir(parents=True)
            session = folder / "a.jsonl"
            session.write_text("{}\n", encoding="utf-8")
            os.utime(session, (support.NOW, support.NOW))
            ctx.state.mkdir(parents=True)
            (ctx.state / "heartbeat").write_text(f"{support.NOW - 601:.0f}\n", encoding="utf-8")
            problem = activity.heartbeat_problem(ctx, [root / "transcripts"])
            self.assertTrue(problem.startswith("The activity hook looks broken: Claude Code sessions were active at "))
            (ctx.state / "heartbeat").write_text(f"{support.NOW - 599:.0f}\n", encoding="utf-8")
            self.assertIsNone(activity.heartbeat_problem(ctx, [root / "transcripts"]))
            self.assertEqual(activity.HEARTBEAT_LAG, 600)


if __name__ == "__main__":
    unittest.main()
