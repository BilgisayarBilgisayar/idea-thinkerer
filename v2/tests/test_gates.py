"""The gates of an app, its tests and checks (`store\\plans.py`, `flows\\gates.py`; G6 brief, step 113). Throwaway
folders and made-up names only; Ubuntu is never started: a fake takes the script, or Git Bash runs it with a `bwrap` of
the test's own."""
import support  # noqa: F401

import os
import subprocess
import time
import unittest
from pathlib import Path
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import phases, wsl
from thinkerer.flows import form, gates, rules
from thinkerer.store import files, plans
from thinkerer.store import work as work_store

GIT_BASH = Path(r"C:\Program Files\Git\bin\bash.exe")           # never WSL's bash.exe: that starts Ubuntu
PLAN = """# Plan: Tuner

## Language
Python: a small tool that reads files.

## Build facts
- Test command: `python3 -m pytest -q`
- Checker: `python3 -m mypy --strict src`
- Start (page): `python3 -m app --port 8123` at http://127.0.0.1:8123/
- Start (android): `gradle -q assembleDebug` makes dist/app.apk
- Packages: `flask` (the server), `pytest` (its tests)
- Internet: packages (to fetch them)
- Reach: its own folder; permissions: `android.permission.CAMERA`
- Keys: none
- Use log: use.jsonl
"""
NAME = "Ayla Testname"
ADDRESS = "made" + "@" + "up.example"            # in halves, or the repository's own scan finds it

# ---- what the runners print ----------------------------------------------------------------------------------

# printed in this PC's Ubuntu on made-up tests (2026-12-27): Python 3.12, Node 26, Go 1.22
UNITTEST = """UNEXPECTED SUCCESS: test_g (test_x.T.test_g)
----------------------------------------------------------------------
Ran 7 tests in 0.001s

FAILED (failures=1, errors=1, skipped=1, expected failures=1, unexpected successes=1)
"""
NODE_SPEC = """✔ a (0.462503ms)
✖ b (0.879598ms)
ℹ tests 6
ℹ suites 1
ℹ pass 3
ℹ fail 1
ℹ cancelled 0
ℹ skipped 1
ℹ todo 1
ℹ duration_ms 46.234581
"""
NODE_TAP = """1..5
# tests 6
# suites 1
# pass 3
# fail 1
# cancelled 0
# skipped 1
# todo 1
# duration_ms 49.540034
"""
GO = """=== RUN   TestA
--- PASS: TestA (0.00s)
=== RUN   TestB
    x_test.go:6: not here
--- SKIP: TestB (0.00s)
=== RUN   TestC
--- FAIL: TestC (0.00s)
=== RUN   TestD
--- PASS: TestD (0.00s)
    --- PASS: TestD/one (0.00s)
    --- PASS: TestD/two (0.00s)
FAIL
"""
# from their documentation: docs.pytest.org (how-to/output, getting-started), doc.rust-lang.org/book/ch11-01, and for
# dotnet test the line vstest builds from its Resources.resx ("{0} - Failed: {1}, ...", each count padded to 5)
PYTEST = "== 1 failed, 1 passed, 1 skipped, 1 xfailed, 1 xpassed, 1 error in 0.12s ===\n"
PYTEST_Q = ".F   [100%]\n1 failed, 1 passed in 0.12s\n"
CARGO = """test result: ok. 2 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

   Doc-tests adder

test result: FAILED. 1 passed; 1 failed; 1 ignored; 0 measured; 0 filtered out; finished in 0.00s
"""
DOTNET = ("Passed!  - Failed:     0, Passed:     5, Skipped:     1, Total:     6, Duration: 1 s - a.dll (net10.0)\n"
          "Failed!  - Failed:     2, Passed:     1, Skipped:     0, Total:     3, Duration: 1 s - b.dll (net10.0)\n")


class Counting(unittest.TestCase):
    def test_each_runner(self):
        """E60: the summary of each runner the plan format names, on what it really prints or its documentation shows."""
        for out, want in ((UNITTEST, (2, 3, 1)), (NODE_SPEC, (3, 1, 1)), (NODE_TAP, (3, 1, 1)), (GO, (2, 1, 1)),
                          (PYTEST, (1, 2, 1)), (PYTEST_Q, (1, 1, 0)), (CARGO, (3, 1, 1)), (DOTNET, (6, 2, 1)),
                          ("x\r\ntests: 3 passed, 0 failed, 0 skipped\r\n", (3, 0, 0)),
                          ("Test Suites: 1 failed, 1 total\nTests:       1 failed, 2 skipped, 5 passed, 8 total\nTime: 1 s\n", (5, 1, 2)),
                          (" Test Files  1 failed | 1 passed (2)\n      Tests  2 failed | 7 passed | 1 skipped (10)\n", (7, 2, 1)),
                          ("      Tests  7 passed (7)\n", (7, 0, 0)),
                          ("====== 5 passed, 4 subtests passed, 1 warning in 65.00s (0:01:05) ======", (5, 0, 0)),
                          ("Ran 0 tests in 0.000s\n\nNO TESTS RAN\n", (0, 0, 0))):
            got = gates.counts(out)
            self.assertIsNotNone(got, out)
            self.assertEqual((got.passed, got.failed, got.skipped), want, out)

    def test_the_last_summary_counts(self):
        """E60: a summary printed twice counts once, and the last one says."""
        for out, want in (("5 passed in 0.1s\n4 passed in 0.1s", 4), (NODE_TAP + NODE_TAP, 3),
                          ("Ran 2 tests in 0s\n\nOK\nRan 3 tests in 0s\n\nOK", 3),
                          ("5 passed in 0.1s\ntests: 7 passed, 0 failed, 0 skipped", 7)):
            self.assertEqual(gates.counts(out).passed, want, out)
        self.assertEqual(gates.counts(NODE_TAP.replace("cancelled 0", "cancelled 2")).failed, 3)
        for out in ("", "all good", "5 passed", "ok  \tx\t0.002s", "no tests ran in 0.01s"):
            self.assertIsNone(gates.counts(out), out)

    def test_a_drop_by_one(self):
        """E60: fewer passed than before fails, unless the brief removes them; a run that didn't end is the app's."""
        ran = gates.Ran(0, "5 passed in 0.1s")
        self.assertEqual(gates.tests(ran, 6)[0].state, "failed")
        self.assertEqual(gates.tests(ran, 7, removed=2)[0].state, "passed")
        late = gates.tests(gates.Ran(124, "", "it didn't end within 600 s"), None)[0]
        self.assertEqual((late.state, late.why), ("failed", "it didn't end within 600 s"))
        for code in (126, 127):
            self.assertEqual(gates.tests(gates.Ran(code, "not found"), None)[0].state, "failed")

    def test_the_checker_without_a_reason_or_a_run(self):
        """E60: no checker and no reason fails; a late one fails; one that never ran is broken."""
        self.assertEqual(gates.checker(plans.Facts(), None).state, "failed")
        facts = plans.facts(PLAN)
        self.assertEqual(gates.checker(facts, gates.Ran(126, "")).state, "broken")
        own = gates.Ran(127, "bash: line 1: .venv/bin/mypy: No such file or directory\n")      # the builder's to install
        self.assertEqual(gates.checker(facts, own).state, "failed")
        self.assertEqual(gates.checker(facts, gates.Ran(124, "", "late")).state, "failed")
        self.assertEqual(gates.checker(facts, gates.Ran(None, "", "no Ubuntu")).why, "no Ubuntu")


class Plans(unittest.TestCase):
    def test_the_facts(self):
        """E60: every build fact the gates and the start run by."""
        got = plans.facts(PLAN)
        self.assertEqual(got.why, "a small tool that reads files.")
        self.assertEqual([(s.form, s.command, s.at) for s in got.starts][1],
                         ("android", "gradle -q assembleDebug", "dist/app.apk"))
        self.assertEqual((got.internet, got.internet_why), ("packages", "(to fetch them)"))
        self.assertEqual((got.permissions, got.keys, got.use_log), (("android.permission.CAMERA",), "none", "use.jsonl"))
        other = plans.facts("## Build facts\n- Start: none: a library\n- Use log: none: no user\n- Permissions: none\n"
                            "- Reach: e.g. its folder; permissions: none\n- Internet: none\n- Packages: none\n")
        self.assertEqual((other.starts, other.start_why, other.use_log, other.use_log_why), ((), "a library", "", "no user"))
        self.assertEqual((other.permissions, other.packages, other.internet), ((), (), "none"))
        lines = plans.facts("## Build facts\n- Permissions: android.permission.INTERNET, com.a.permission.B\n")
        self.assertEqual(lines.permissions, ("android.permission.INTERNET", "com.a.permission.B"))
        self.assertEqual(plans.facts("\ufeff" + PLAN.replace("\n", "\r\n")), got)

    def test_a_heading_in_a_code_fence_is_none(self):
        """E60: a closed fence hides its headings; an unclosed one hides nothing."""
        text = "## One\n```markdown\n## Build facts\n- Test command: `rm`\n```\nafter\n## Two\n```\n## Three\nx\n"
        self.assertEqual([h for h, _ in work_store.md_sections(text)], ["One", "Two", "Three"])
        self.assertIn("after", work_store.md_sections(text)[0][1])
        self.assertEqual(plans.facts(text).test, "")


class Sandbox:
    """In place of `wsl.bash`: keeps the script and answers behind the marker it asks for."""

    def __init__(self, out="5 passed in 0.1s", code=0):
        self.out, self.code, self.scripts, self.timeouts = out, code, [], []

    def __call__(self, script, cfg, *, timeout=120, **_kw):
        self.scripts.append(script)
        self.timeouts.append(timeout)
        marker = script.split("printf '\\n%s %s\\n' ")[1].split()[0]
        return subprocess.CompletedProcess([], 0, f"{self.out}\n{marker} {self.code}\n".encode(), b"")


class Box(unittest.TestCase):
    CODE = Path(r"C:\data\projects\tuner\work\a tuner\app")

    def test_what_is_in_it(self):
        """Safety: no network, an environment of its own, the code folder and the env folder of the PC and nothing else,
        the history read-only, nothing on stdin."""
        script = gates.box(self.CODE, "ls", seconds=60, env_file="/mnt/c/data/a tuner/.build-env/env.sh")
        for want in ("timeout -k 5 60 bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
                     "--ro-bind /usr /usr", "--ro-bind /etc /etc", "--symlink usr/lib64 /lib64", "--tmpfs /tmp"):
            self.assertIn(want, script)
        self.assertNotIn("--share-net", script)
        code, env = "'/mnt/c/data/projects/tuner/work/a tuner/app'", "'/mnt/c/data/a tuner/.build-env'"
        self.assertIn(f"--bind {code} {code}", script)
        self.assertIn("--ro-bind-try " + f"{code[:-1]}/.git' " * 2, script)
        self.assertIn(f"--ro-bind {env} {env}", script)
        self.assertIn("env.sh", script.split(" bash -c ")[1])
        self.assertTrue(script.endswith(" </dev/null"))
        bare = gates.box(self.CODE, "ls", seconds=60)
        self.assertEqual(bare.count("/mnt/"), bare.count("/mnt/c/data/projects/tuner/work/a tuner/app"))

    def test_ubuntu_that_gives_no_result(self):
        """The environment isn't the app: no marker, the sandbox's own error, a timeout: code None."""
        for bash in (lambda *a, **k: subprocess.CompletedProcess([], 1, b"5 passed\n", b""),
                     Sandbox("bwrap: Creating new namespace failed: Operation not permitted", 1),
                     mock.Mock(side_effect=OSError("no wsl")), mock.Mock(side_effect=subprocess.TimeoutExpired("wsl", 1))):
            got = gates.run({}, self.CODE, "x", bash=bash)
            self.assertIsNone(got.code)
            self.assertTrue(got.why)
        self.assertIsNone(gates.run({}, self.CODE, "x\0", bash=Sandbox()).code)
        late = gates.run({}, self.CODE, "x", seconds=5, bash=Sandbox("", 124))
        self.assertEqual((late.code, late.why), (124, "it didn't end within 5 s"))

    def test_the_marker_is_new_each_time(self):
        """A marker made for this run, so the output can't know it."""
        bash = Sandbox()
        gates.run({}, self.CODE, "x", seconds=60, bash=bash)
        gates.run({}, self.CODE, "x", seconds=60, bash=bash)
        first, second = (s.split("printf '\\n%s %s\\n' ")[1].split()[0] for s in bash.scripts)
        self.assertNotEqual(first, second)
        self.assertEqual((len(first), bash.timeouts), (32, [90, 90]))

    def test_a_program_that_isnt_installed(self):
        """RECIPE 4.4: what only the user can install is the environment's fault and named; the app's own is the builder's."""
        for code, last, name in ((127, "bash: line 1: gradle: command not found", "gradle"),
                                 (1, "/usr/bin/python3: No module named mypy", "mypy"),
                                 (127, "bash: line 1: .venv/bin/pytest: No such file or directory", ""),
                                 (1, "/x/app/.venv/bin/python: No module named mypy", ""),
                                 (1, "ModuleNotFoundError: No module named 'flask'", "")):
            got = gates.run({}, self.CODE, "x", bash=Sandbox(f"some output\n{last}\n", code))
            self.assertEqual((got.code, f"`{name}`" in got.why), (None, True) if name else (code, False), last)

    @unittest.skipUnless(GIT_BASH.exists(), "Git Bash isn't installed")
    def test_the_script_in_a_real_shell(self):
        """Every kind of quote reaches the command as it is, the exit code is its own and not tail's, the output is cut to
        its end, and a command that reads stdin doesn't eat the script."""
        with support.temp_root() as root:
            (root / "bwrap").write_bytes(b'#!/bin/bash\nwhile [ "$1" != bash ]; do shift; done\nexec "$@"\n')
            path = "/" + str(root).replace("\\", "/").replace(":", "", 1)

            def bash(script, cfg, *, timeout=120, **_kw):
                return subprocess.run([str(GIT_BASH), "-s"], input=f'PATH="{path}:$PATH"\n{script}'.encode(),
                                      capture_output=True, timeout=timeout)

            got = gates.run({}, self.CODE, """printf '%s|' "a 'b'" 'c "d" $X' "\\$Y" `echo e`; cat; exit 3""", bash=bash)
            self.assertEqual((got.code, got.out), (3, """a 'b'|c "d" $X|$Y|e|"""), got.why)
            got = gates.run({}, self.CODE, "head -c 1200000 /dev/zero | tr '\\0' x; echo; echo END >&2", bash=bash)
            self.assertEqual((got.code, len(got.out)), (0, gates.KEEP), got.why)
            self.assertTrue(got.out.endswith("x\nEND\n"))


class Code(unittest.TestCase):
    """A work folder whose code folder has a history with one baseline commit."""

    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        (self.root / "state").mkdir()
        cfg = config.load(None, support.CODE)
        cfg["privacy"]["names"] = [NAME, "ab"]
        self.ctx = Context(data=self.root, code=support.CODE, config=cfg, settings={}, projects={},
                           clock=support.fixed_clock())
        for target, value in (("_home_name", "Madeupuser"), ("_git_identity", ["Made Up", ADDRESS])):
            patch = mock.patch.object(gates, target, return_value=value)
            patch.start()
            self.addCleanup(patch.stop)
        self.folder = self.root / "projects" / "tuner" / "work" / "a-tuner"
        self.code = self.folder / "app"
        self.code.mkdir(parents=True)
        files.write_json(self.root / "projects" / "tuner" / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here"})
        files.write_text(self.folder / "PLAN.md", PLAN)
        self.git("init", "-q")
        self.base = self.commit()
        files.write_json(self.folder / "item.json", {"id": "a-tuner", "app": "tuner", "kind": "app", "baseline": self.base})

    def git(self, *args):
        got = support.git("-c", "user.name=t", "-c", "user.email=t@local", "-c", "core.autocrlf=false", *args, cwd=self.code)
        self.assertEqual(got.returncode, 0, got.stderr)
        return got.stdout.strip()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "x")
        return self.git("rev-parse", "HEAD")

    def put(self, name, text):
        path = self.code / name
        path.parent.mkdir(parents=True, exist_ok=True)
        files.write_bytes(path, text if isinstance(text, bytes) else text.encode("utf-8"))


SILENCED = {
    "a.py": (["x = 1  # type: ignore", "x = 1  # type: ignore[misc]", "x = 1  # type: ignore  # no stubs",
              "x = 1  # noqa", "@pytest.mark.skip", '@pytest.mark.skip("no")', '@pytest.mark.skipif(sys.platform == "win32")',
              "@pytest.mark.xfail(raises=ValueError)", "    pytest.skip()", "@unittest.skip", "@unittest.skipIf(True, '')"],
             ["x = 1  # type: ignore[misc]  # the stubs are wrong", "x = 1  # noqa: E501", '@pytest.mark.skip("needs a camera")',
              '@pytest.mark.skipif(\n    sys.platform == "win32",\n    reason="no sockets there",\n)',
              '@pytest.mark.xfail(reason="the server rounds it")', '    pytest.skip("no screen here")',
              '@unittest.skip("needs a camera")', 'pytest.importorskip("numpy")']),
    "a.ts": (["// @ts-ignore", "/* @ts-expect-error */", "// @ts-nocheck", "// eslint-disable",
              "// eslint-disable-next-line no-console", "test.skip('x', f)", "it.skip('x', f)", "describe.skip('x', f)",
              "test.only('x', f)", "test('x', { skip: true }, f)"],
             ["// @ts-ignore: the library has no types", "// eslint-disable-next-line no-console -- the only output",
              "test('x', { skip: 'no screen' }, f)", "unit.skip(1)"]),
    "a.kt": (["@Ignore", '@Disabled("")', "[Ignore]", '[Fact(Skip = "")]', '@Suppress("UNCHECKED_CAST")',
              "#pragma warning disable CS8618", 'val u = "http://x"; @Suppress("x")'],
             ['@Ignore("needs a camera")', '[Ignore("needs a camera")]', '[Fact(Skip = "needs a camera")]',
              '// the cast is checked above\n@Suppress("UNCHECKED_CAST")', "#pragma warning disable CS8618 // set by the loader"]),
    "a.rs": (["#[ignore]", "#[allow(dead_code)]", '#[ignore = ""]'],
             ['#[ignore = "needs a camera"]', "#[allow(dead_code)] // used by the tests", "// for the tests\n#[allow(dead_code)]"]),
    "a.m": (["x = 1 %#ok"], ["x = 1 %#ok<NASGU>"]),
}


class Silenced(Code):
    def test_each_line_with_and_without_its_reason(self):
        """E60: a skip or a silenced check needs its reason."""
        for name, (bad, good) in SILENCED.items():
            numbers, text = [], ""
            for line in bad:
                numbers.append(text.count("\n") + 1)
                text += line + "\n\n"
            self.put(name, text)
            out = gates.silenced(self.code, self.base).out
            for number, line in zip(numbers, bad):
                self.assertIn(f"{name}:{number}:", out, line)
            self.put(name, "\n\n".join(good) + "\n")
            got = gates.silenced(self.code, self.base)
            self.assertEqual(got.state, "passed", got.out)
            (self.code / name).unlink()

    def test_only_what_was_added_since(self):
        """E60: a line of the baseline isn't looked at; an added one is named by its line, and a name with spaces too."""
        self.put("old one.py", "import a  # noqa\nb = 1\n")
        base = self.commit()
        self.assertEqual(gates.silenced(self.code, base).state, "passed")
        self.put("old one.py", "import a  # noqa\nb = 2\nc = 3  # noqa\n")
        self.assertEqual(gates.silenced(self.code, base).out, "old one.py:3: a check is silenced without its code")
        self.put("x.txt", "# noqa\n")
        self.assertEqual(len(gates.silenced(self.code, base).out.splitlines()), 1)

    def test_a_changed_gate_file_once_a_step_is_done(self):
        """RECIPE 5.3: what a done step set up is changed by a later one only with a comment that says why, and never
        deleted; creating one is no change."""
        self.put("mypy.ini", "[mypy]\nstrict = True\n")
        self.put("pyproject.toml", '[project]\nname = "a"\n\n[tool.mypy]\nstrict = true\n')
        self.put("web/tsconfig.json", '{"strict": true}\n')
        self.assertEqual(gates.silenced(self.code, self.base, lock_gates=True).state, "passed")     # not committed yet
        self.commit()
        self.put("pyproject.toml", '[project]\nname = "b"\n\n[tool.mypy]\nstrict = true\n')
        self.assertEqual(gates.silenced(self.code, self.base, lock_gates=True).state, "passed")     # nothing of a tool's
        for name, change in (("mypy.ini", "[mypy]\n"), ("web/tsconfig.json", "{}\n"),
                             ("pyproject.toml", '[project]\nname = "b"\n\n[tool.mypy]\nstrict = false\n')):
            was = (self.code / name).read_bytes()
            self.put(name, change)
            self.assertIn(f"{name}: changed without a comment", gates.silenced(self.code, self.base, lock_gates=True).out)
            self.assertEqual(gates.silenced(self.code, self.base).state, "passed", name)
            why = "// this library brings no types" if name.endswith(".json") else "# this library brings no types"
            self.put(name, f"{why}\n{change}")
            self.assertEqual(gates.silenced(self.code, self.base, lock_gates=True).state, "passed", name)
            self.put(name, was)
        (self.code / "mypy.ini").unlink()
        self.assertEqual(gates.silenced(self.code, self.base, lock_gates=True).state, "failed")
        self.commit()                                                                  # a run that commits it itself
        self.assertEqual(gates.silenced(self.code, self.base, lock_gates=True).state, "failed")

    def test_one_steps_reason_is_not_the_next_ones(self):
        """RECIPE 5.3: each change needs a comment of its own, and an address is no comment."""
        self.put("mypy.ini", "[mypy]\nstrict = True\n")
        self.put("tsconfig.json", '{"strict": true}\n')
        self.commit()
        self.put("mypy.ini", "# this library brings no types\n[mypy]\nstrict = True\n[mypy-x]\nignore_missing_imports = True\n")
        self.assertEqual(gates.silenced(self.code, self.base, lock_gates=True).state, "passed")
        self.commit()
        self.assertEqual(gates.silenced(self.code, self.base, lock_gates=True).state, "passed")
        self.put("mypy.ini", "# this library brings no types\n[mypy]\nstrict = False\n")
        self.put("tsconfig.json", '{"$schema": "https://json.schemastore.org/tsconfig", "strict": false}\n')
        out = gates.silenced(self.code, self.base, lock_gates=True).out
        self.assertIn("mypy.ini: changed", out)
        self.assertIn("tsconfig.json: changed", out)

    def test_a_gate_file_of_the_baseline(self):
        """RECIPE 5.3: a project's own gate file is compared with the baseline."""
        self.put("pytest.ini", "[pytest]\n")
        base = self.commit()
        self.put("pytest.ini", "[pytest]\naddopts = -k x\n")
        self.commit()
        self.assertEqual(gates.silenced(self.code, base, lock_gates=True).state, "failed")

    def test_no_history_is_broken(self):
        """A code folder without a history of its own, or an unknown commit: the environment, not the app."""
        self.assertEqual(gates.silenced(self.folder, self.base).state, "broken")
        self.assertEqual(gates.silenced(self.code, "0" * 40).state, "broken")
        self.assertEqual(gates.silenced(self.code, gates.EMPTY_TREE).state, "passed")


class Privacy(Code):
    def test_each_kind(self):
        """E60, E64: each kind of key, a user folder, an address and a name is noted, and the finding holds none of it."""
        secret = "Qz8" * 8
        bad = ["-----BEGIN RSA PRIVATE KEY-----", "AKIA" + "B" * 16, "AIza" + "c" * 35, "gh" + "p_" + "d" * 36,
               "github" + "_pat_" + "e" * 30, "s" + "k-" + "f" * 30, "xox" + "b-1234567890-abcdef",
               "eyJ" + "a" * 12 + ".eyJ" + "b" * 12 + "." + "c" * 12,
               f'API_KEY = "{secret}"', f"  token: '{secret}',", f'"client_secret": "{secret}"',
               f'val password: String = "{secret}"', f'apiKey := "{secret}"',
               "d:/Us" + "ers/" + "somebody/x", "who@" + "mail.net", "by ayla testname.", "Madeupuser_1"]
        self.put("bad.txt", "\n".join(bad) + "\n")
        got = gates.privacy(self.ctx, self.code, self.base)
        self.assertEqual((got.state, gates.Verdict((got,)).ok), ("noted", True))
        for number, line in enumerate(bad, 1):
            self.assertIn(f"bad.txt:{number}: ", got.out, line)
            self.assertNotIn(line.split()[-1], got.why + got.out)
        self.assertNotIn(secret, got.why + got.out)

    def test_what_is_none(self):
        """E60: placeholders, a short value, a name that is no secret, a made-up address and a short name aren't findings."""
        for line in ('KEY = "your-key-here-please"', 'token = "${TOKEN_FROM_ENVIRONMENT}"', 'secret = "test-value-0123456789"',
                     'password = "xxxxxxxxxxxxxxxxxxxx"', 'key = "short"', 'keyboard = "turkish-q-extended-layout"',
                     'keys = "see the settings of the app"', 'const STORAGE_KEY = "my-app-settings-v1"',
                     "you@" + "example.com", "a@" + "b.test", "C:\\Us" + "ers\\<name>\\x", "ab", "task-" + "a" * 30):
            self.put("ok.txt", line + "\n")
            self.assertEqual(gates.privacy(self.ctx, self.code, self.base).state, "passed", line)

    def test_a_long_line_is_scanned_in_time(self):
        """An embedded blob of most of a megabyte on one line doesn't hold the build."""
        self.put("blob.js", "const x = '" + "Qk9+" * 200_000 + "'\n")
        start = time.monotonic()
        self.assertEqual(gates.privacy(self.ctx, self.code, self.base).state, "passed")
        self.assertLess(time.monotonic() - start, 30)

    def test_the_names_of_the_files(self):
        """A file's name is looked at, a binary one's too, and a name in it is left out of the finding."""
        self.put(f"notes of {NAME}.bin", b"\0" * 10 + b"AKIA" + b"B" * 16)
        got = gates.privacy(self.ctx, self.code, self.base)
        self.assertEqual(got.out, "notes of \u2026.bin: a private word in the file's name")

    def test_a_binary_and_a_huge_file(self):
        """A binary file, and a text over 1 MB, only by its name."""
        self.put("icon.png", b"\x89PNG\0" + b"x" * 2_000_000 + NAME.encode())
        self.put("package-lock.json", f"{NAME}\n" * 200_000)
        self.assertEqual(gates.privacy(self.ctx, self.code, self.base).state, "passed")

    def test_utf16(self):
        """A UTF-16 file is read as text."""
        self.put("w.txt", f"by {NAME}\n".encode("utf-16"))
        self.assertIn("w.txt:1: a private word", gates.privacy(self.ctx, self.code, self.base).out)

    @unittest.skipUnless(os.name == "nt", "a junction is Windows'")
    def test_a_link_is_not_followed(self):
        """Nothing behind a new link is read."""
        import _winapi
        away = self.root / "away"
        away.mkdir()
        files.write_text(away / "a.py", "x  # noqa\nAKIA" + "B" * 16 + "\n")
        _winapi.CreateJunction(str(away), str(self.code / "shortcut"))
        self.addCleanup(os.rmdir, self.code / "shortcut")
        self.assertEqual(gates.privacy(self.ctx, self.code, self.base).state, "passed")
        self.assertEqual(gates.silenced(self.code, self.base).state, "passed")

    def test_the_baseline_is_left_alone(self):
        """What the app held before isn't looked at."""
        self.put("old.txt", f"by {NAME}\n")
        base = self.commit()
        self.assertEqual(gates.privacy(self.ctx, self.code, base).state, "passed")
        self.put("old.txt", f"by {NAME}\nmore\n")
        self.assertEqual(gates.privacy(self.ctx, self.code, base).state, "passed")

    def test_the_names(self):
        """E64: the user folder, git's name and address and the config's, 3 letters or more; with none the rest is looked for."""
        self.assertEqual(gates.names(self.ctx), ["Madeupuser", "Made Up", ADDRESS, NAME])
        self.ctx.config["privacy"]["names"] = []
        with mock.patch.object(gates, "_home_name", return_value=""), mock.patch.object(gates, "_git_identity", return_value=[]):
            self.assertEqual(gates.names(self.ctx), [])
            self.put("a.txt", "Madeupuser\n")
            self.assertEqual(gates.privacy(self.ctx, self.code, self.base).state, "passed")
            self.put("a.txt", "AKIA" + "B" * 16 + "\n")
            self.assertEqual(gates.privacy(self.ctx, self.code, self.base).state, "noted")


class All(Code):
    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def run_all(self, bash=None, **kw):
        return gates.run_all(self.ctx, self.work(), before=kw.pop("before", None), bash=bash or Sandbox(), **kw)

    def test_the_order_and_the_time(self):
        """E60: silenced, privacy, the tests, the checker, each run once, within `gate_minutes` (1 to 30)."""
        bash = Sandbox()
        got = self.run_all(bash)
        self.assertEqual([g.state for g in got.gates], ["passed"] * 4, got)
        self.assertEqual((got.ok, got.passed, len(bash.scripts), bash.timeouts), (True, 5, 2, [630, 630]))
        self.assertIn("pytest", bash.scripts[0])
        self.assertIn("mypy", bash.scripts[1])
        for minutes, want in ((0, 90), (500, 1830)):
            self.ctx.config["runs"]["gate_minutes"] = minutes
            bash = Sandbox()
            self.run_all(bash)
            self.assertEqual(bash.timeouts, [want, want])

    def test_a_broken_one_stops_the_rest(self):
        """E60: the rest would say nothing."""
        bash = mock.Mock(side_effect=OSError("no Ubuntu"))
        got = self.run_all(bash)
        self.assertEqual((bash.call_count, [g.state for g in got.gates][-1]), (1, "broken"))
        self.assertTrue(got.broken)
        files.write_json(self.folder / "item.json", {"id": "a-tuner", "app": "tuner", "kind": "app", "baseline": "0" * 40})
        bash = Sandbox()
        self.assertEqual((self.run_all(bash).broken != "", bash.scripts), (True, []))

    def test_no_plan_or_no_test_command(self):
        """E60: without a plan one failed gate; one from v1 that names no test command is said, and stops nothing."""
        files.write_text(self.folder / "PLAN.md", "# Plan\n")
        got = self.run_all()
        self.assertEqual((got.ok, got.passed), (True, None))
        self.assertIn("names no test command", next(g for g in got.gates if g.state == "noted").why)
        (self.folder / "PLAN.md").unlink()
        got = self.run_all()
        self.assertEqual((len(got.gates), got.ok, got.broken), (1, False, ""))

    def test_commands_off(self):
        """An app whose rules allow no commands: the two scans and a note, and nothing runs."""
        files.write_json(self.folder / "rules.json", {"rules": {"commands": False}})
        bash = Sandbox()
        got = self.run_all(bash)
        self.assertEqual(([g.state for g in got.gates], bash.scripts), (["passed", "passed", "noted"], []))
        self.assertIn("allow no commands", got.gates[-1].why)

    def test_rules_or_environment_that_cant_be_had(self):
        """`CantStart` and `RulesUnreadable` make the verdict broken."""
        for target, error in ((rules, rules.RulesUnreadable("no rules")), (form, phases.CantStart("no env"))):
            with mock.patch.object(target, "effective" if target is rules else "prepare", side_effect=error):
                self.assertEqual(self.run_all().broken, str(error))

    def test_the_env_script_of_the_forms(self):
        """E60: the tests run with the build environment of what the app becomes."""
        files.write_json(self.folder / "form.json", {"chosen": ["android"]})
        bash = Sandbox()
        self.run_all(bash)
        self.assertIn(wsl.to_linux(self.folder / ".build-env" / "env.sh"), bash.scripts[0])

    def test_gates_are_locked_once_a_step_is_done(self):
        """RECIPE 5.3: `run_all` locks the gate files when a step of the work is ticked."""
        self.put("mypy.ini", "[mypy]\n")
        self.commit()
        self.put("mypy.ini", "[mypy]\nstrict = False\n")
        self.assertTrue(self.run_all().ok)
        files.write_text(self.folder / "PROGRESS.md", "State: ACTIVE\n- [x] 01 a (about 2%)\n")
        self.assertFalse(self.run_all().ok)

    def test_the_start_of_the_scans(self):
        """A migrated work without a baseline: its base commit, or for a new app the empty tree."""
        self.assertEqual(gates.since_of({"baseline": "a" * 40, "kind": "repo", "base_commit": "b" * 40}), "a" * 40)
        self.assertEqual(gates.since_of({"kind": "repo", "base_commit": "b" * 40}), "b" * 40)
        for item in ({}, {"kind": "app", "base_commit": "b" * 40}, {"baseline": "--output=x"}, {"baseline": 5}):
            self.assertEqual(gates.since_of(item), gates.EMPTY_TREE, item)


if __name__ == "__main__":
    unittest.main()
