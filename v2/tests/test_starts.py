"""It starts, and what it reaches (G6 brief, step 123): the parts the acceptance tests don't reach, on made-up folders
with a fake Ubuntu; the program that asks a page runs for real."""
import support  # noqa: F401

import re
import shlex
import socket
import subprocess
import sys
import threading
import unittest
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.flows import form, gates, starts
from thinkerer.store import files, plans
from thinkerer.store import work as work_store

BADGING = """package: name='org.example.tuner' versionCode='1'
launchable-activity: name='org.example.tuner.Main$Inner'  label='Tuner' icon=''
uses-implied-permission: name='android.permission.READ_EXTERNAL_STORAGE' reason='x'
package: org.example.tuner
uses-permission: name='android.permission.RECORD_AUDIO'
uses-permission-sdk-23: name='android.permission.CAMERA' maxSdkVersion='30'
permission: org.example.tuner.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION
"""


class Ubuntu:
    """In place of `wsl.bash`: the first (words, output, exit code or exception) that fits the script, else exit 0."""

    def __init__(self, *answers):
        self.answers, self.scripts = answers, []

    def __call__(self, script, cfg, **_kw):
        self.scripts.append(script)
        out, code = "started=1\nstopped=1", 0
        for words, text, ended in self.answers:
            if words in script:
                if isinstance(ended, BaseException):
                    raise ended
                out, code = text, ended
                break
        marker = re.search(r"printf '\\n%s %s\\n' ([0-9a-f]{32})", script)
        return subprocess.CompletedProcess([], 0, f"{out}\n{marker[1] if marker else ''} {code}\n".encode(), b"")


class Parts(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.folder = self.root / "projects" / "tuner" / "work" / "a-tuner"
        self.code = self.folder / "app"
        (self.code / "dist").mkdir(parents=True)

    def built(self, ubuntu, name, content=b"PK"):
        """`ubuntu`, whose build ("make-it") leaves the file."""
        def bash(script, cfg, **kw):
            if "make-it" in script:
                (self.code / name).write_bytes(content)
            return ubuntu(script, cfg, **kw)
        return bash

    def android(self, ubuntu, allowed=("android.permission.RECORD_AUDIO", "android.permission.CAMERA")):
        return starts.android(self.ctx, self.code, plans.Start("android", "make-it", "dist/app.apk"), list(allowed),
                              bash=self.built(ubuntu, "dist/app.apk"))

    def test_the_pages_script(self):
        """E60: the command is one quoted word, run in the background, and an early end has a code of its own."""
        command = "cd 'a b' && echo \"$HOME\" ; serve"
        script = starts.page_script(command, "http://localhost:8123/", 30)
        self.assertIn(f"bash -c {shlex.quote(command)} >", script)
        self.assertIn(shlex.quote(starts.ASK), script)
        page = plans.Start("page", "serve", "http://localhost:8123/x?a=1")
        for code, why in ((starts.ENDED, "ended before"), (1, "didn't answer"), (124, "didn't end within")):
            got = starts.page({}, self.code, page, bash=Ubuntu(("bwrap", "Traceback: no flask", code)))
            self.assertEqual((got.state, why in got.why, "no flask" in got.out), ("failed", True, True), got)
        for at in ("", "http://127.0.0.1:65536/", "https://127.0.0.1:8123/", "http://user@127.0.0.1:8123/"):
            self.assertEqual(starts.page({}, self.code, plans.Start("page", "x", at), bash=Ubuntu()).state, "failed", at)

    def test_a_page_that_is_one_file(self):
        """E60: no server: the file is there after the build, it is a page, and a browser will run its scripts from disk."""
        start = plans.Start("page", "make-it", "dist/game.html")
        good = b"<!DOCTYPE html><script type='module'>go()</script><script src='x.js'></script>"
        self.assertEqual(starts.page({}, self.code, start, bash=self.built(Ubuntu(), "dist/game.html", good)).state, "passed")
        for content, why in ((b"console.log(1)", "isn't a web page"),
                             (b'<html><script type="module" src="./ui.js"></script>', "./ui.js"),
                             (b"<html><script src=ui.js type=module></script>", "ui.js")):
            got = starts.page({}, self.code, start, bash=self.built(Ubuntu(), "dist/game.html", content))
            self.assertEqual((got.state, why in got.why), ("failed", True), got)
        got = starts.page({}, self.code, start, bash=Ubuntu(("make-it", "SyntaxError", 1)))
        self.assertEqual((got.state, "SyntaxError" in got.out), ("failed", True))
        self.assertEqual(starts.page({}, self.code, plans.Start("page", "true", "dist/none.html"), bash=Ubuntu()).state, "failed")

    def test_a_page_written_by_hand_is_not_taken_away(self):
        """E60: with nothing to build, the file is source: it stays, whatever the command does."""
        page = self.code / "index.html"
        page.write_bytes(b"<html>mine</html>")
        self.assertEqual(starts.page({}, self.code, plans.Start("page", "true", "index.html"), bash=Ubuntu()).state, "passed")
        starts.page({}, self.code, plans.Start("page", "x", "index.html"), bash=Ubuntu(("bwrap", "", 1)))
        self.assertEqual(page.read_bytes(), b"<html>mine</html>")

    def test_a_build_that_fails_or_makes_nothing(self):
        """E60: a build's own exit code is the app's, a silent Ubuntu isn't; only a `.exe` of the plan is taken away."""
        exe = plans.Start("windows", "make-it", "dist/tuner.exe")
        got = starts.windows({}, self.code, exe, bash=Ubuntu(("make-it", "error CS1002", 1)))
        self.assertEqual((got.state, "CS1002" in got.out), ("failed", True))
        self.assertEqual(starts.windows({}, self.code, exe, bash=Ubuntu(("make-it", "", OSError("no")))).state, "broken")
        self.assertEqual(starts.windows({}, self.code, exe, bash=self.built(Ubuntu(), "dist/tuner.exe", b"")).state, "failed")
        source = self.code / "main.cs"
        source.write_bytes(b"code")
        for at in ("main.cs", "", "dist"):
            bash = Ubuntu()
            got = starts.windows({}, self.code, plans.Start("windows", "make-it", at), bash=bash)
            self.assertEqual((got.state, bash.scripts), ("failed", []), at)
        self.assertEqual(source.read_bytes(), b"code")

    def test_the_apk(self):
        """E60: one of over 300 MB fails before it is read; a silent build leaves no old one to take for its own."""
        with mock.patch.object(starts, "APK_MAX", 1):
            bash = Ubuntu()
            got = self.android(bash)
            self.assertEqual(([g.state for g in got], len(bash.scripts)), (["failed"], 1), got)
        (self.code / "dist" / "app.apk").write_bytes(b"old")
        got = starts.android(self.ctx, self.code, plans.Start("android", "x", "dist/app.apk"), [], bash=Ubuntu())
        self.assertEqual([g.state for g in got], ["failed"])

    def test_what_aapt2_says(self):
        """E60: no `aapt2` is the environment's; an `.apk` it can't read is the app's; nothing passes unread."""
        for text, code, state in (("", starts.NO_TOOL, "broken"), ("bad zip", 1, "failed"), ("nothing", 0, "failed"),
                                  ("", OSError("gone"), "broken")):
            got = self.android(Ubuntu(("aapt2", text, code)))
            self.assertEqual([g.state for g in got], [state], got)

    def test_each_permission_line_counts(self):
        """E60: also `uses-permission-sdk-23`; what Android adds for the app itself or only implies doesn't."""
        self.assertEqual(starts.permissions_of(BADGING),
                         ["android.permission.RECORD_AUDIO", "android.permission.CAMERA"])
        got = starts.permission_gate(BADGING, "org.example.tuner", ["android.permission.RECORD_AUDIO"])
        self.assertEqual((got.state, "CAMERA" in got.why, "RECORD" in got.why), ("failed", True, False), got)
        self.assertEqual(starts.permission_gate("package: a.b\n", "a.b", []).state, "passed")

    def test_on_the_emulator(self):
        """E60: each way it can go on the emulator; a name with `$` is quoted for Android's own shell too."""
        dump = ("aapt2", BADGING, 0)
        for code, state, why in ((0, "passed", ""), (starts.NOT_UP, "broken", "didn't come up"),
                                 (starts.NOT_INSTALLED, "failed", "install"), (starts.NOT_STARTED, "failed", "didn't start"),
                                 (starts.GONE_AGAIN, "failed", "ended"), (1, "broken", "emulator")):
            bash = Ubuntu(dump, ("am start", "Status: ok", code))
            got = self.android(bash)
            self.assertEqual([g.state for g in got], [state, "passed"], got)
            self.assertIn(why, got[0].why)
            self.assertIn("emu kill", bash.scripts[-1])
        run = next(s for s in bash.scripts if "am start" in s)
        self.assertIn(shlex.quote(shlex.quote("org.example.tuner/org.example.tuner.Main$Inner")), run)
        self.assertIn("echo \"emulator ready\"", run)
        self.assertLess(run.index("sys.boot_completed"), run.index(" install -r -t "))
        self.assertEqual(run.count(" uninstall "), 2)

    def test_the_emulator_is_stopped_whatever_happens(self):
        """E60: an install that raises, an emulator that doesn't start, a bug of ours."""
        dump = ("aapt2", BADGING, 0)
        for answer in (("am start", "", OSError("gone")), ("am start", "", RuntimeError("bug")),
                       ("-no-window", "error=no kvm", 0)):
            bash = Ubuntu(dump, answer)
            if isinstance(answer[2], RuntimeError):
                self.assertRaises(RuntimeError, self.android, bash)
            else:
                got = self.android(bash)
                self.assertEqual(got[0].state, "broken", got)
                if answer[0] == "-no-window":
                    self.assertIn("no kvm", got[0].why)
                    self.assertFalse(any("am start" in s for s in bash.scripts))
            self.assertIn("emu kill", bash.scripts[-1])

    def test_a_package_that_is_no_name(self):
        """E60: what comes from the `.apk` stands in no command unless it is a name."""
        for badging in (BADGING.replace("Main$Inner", "Main;reboot"),
                        "\n".join(x for x in BADGING.splitlines() if not x.startswith("launchable"))):
            bash = Ubuntu(("aapt2", badging, 0))
            got = self.android(bash)
            self.assertEqual([g.state for g in got], ["failed", "passed"], got)
            self.assertFalse(any("reboot" in s or "-no-window" in s for s in bash.scripts))


class Whole(unittest.TestCase):
    """`start_gates`, alone and as the last of `run_all`."""

    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.ctx.config.setdefault("privacy", {})["names"] = ["Ayla Testname"]
        self.folder = self.root / "projects" / "tuner" / "work" / "a-tuner"
        self.code = self.folder / "app"
        self.code.mkdir(parents=True)
        files.write_json(self.root / "projects" / "tuner" / "app.json", {"name": "tuner", "kind": "built_here"})
        self.item("app")
        self.progress("- [x] 01 a", "- [ ] 02 b", "- [ ] 03 Look: the screens")

    def item(self, kind):
        files.write_json(self.folder / "item.json", {"id": "a-tuner", "app": "tuner", "kind": kind})

    def progress(self, *lines):
        files.write_text(self.folder / "PROGRESS.md", "\n".join(["State: ACTIVE", *lines]) + "\n")

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def gates(self, facts, bash=None):
        return starts.start_gates(self.ctx, self.work(), facts, None, bash=bash or Ubuntu())

    PAGE = plans.Start("page", "serve", "http://127.0.0.1:8123/")
    EXE = plans.Start("windows", "make-it", "tuner.exe")

    def test_nothing_to_start_yet(self):
        """E60: not while two steps that aren't a look are unticked, nor before there are steps."""
        facts = plans.Facts(starts=(self.PAGE,))
        self.assertEqual([g.state for g in self.gates(facts)], ["passed"])
        self.progress("- [ ] 01 a", "- [ ] 02 b")
        self.assertEqual(self.gates(facts), [])
        (self.folder / "PROGRESS.md").unlink()
        self.assertEqual(self.gates(facts), [])

    def test_a_new_apps_forms(self):
        """E60: each chosen form needs its start; a start of another form is left out."""
        bash = Ubuntu()
        self.assertEqual([g.state for g in self.gates(plans.Facts(starts=(self.EXE,)), bash)], ["failed"])
        self.assertEqual(bash.scripts, [])
        self.assertIn("how page starts", self.gates(plans.Facts(start_why="a library"))[0].why)
        self.assertEqual([g.state for g in self.gates(plans.Facts(starts=(self.PAGE, self.EXE)), bash)], ["passed"])
        self.assertFalse(any("make-it" in s for s in bash.scripts))

    def test_an_existing_projects_starts(self):
        """E60: every start the plan declares, or why there is none; the first broken one stops the rest."""
        self.item("repo")
        got = self.gates(plans.Facts(starts=(self.PAGE, self.EXE)))
        self.assertEqual([g.state for g in got], ["passed", "failed"], got)
        noted = self.gates(plans.Facts(start_why="a library"))
        self.assertEqual([(g.state, "a library" in g.why) for g in noted], [("noted", True)])
        self.assertEqual([g.state for g in self.gates(plans.Facts(starts=(plans.Start("mac", "x"),)))], ["failed"])
        got = self.gates(plans.Facts(starts=(self.PAGE, self.EXE)), Ubuntu(("bwrap", "", OSError("no Ubuntu"))))
        self.assertEqual([g.state for g in got], ["broken"])

    def plan(self, *lines):
        files.write_text(self.folder / "PLAN.md", "## Build facts\n- Test command: `pytest`\n- Checker: `mypy`\n"
                                                  + "".join(f"- {line}\n" for line in lines))

    def run_all(self, bash, kind="app"):
        self.item(kind)
        with mock.patch.object(gates, "silenced", return_value=gates.Gate("silenced", "passed")), \
                mock.patch.object(gates, "privacy", return_value=gates.Gate("privacy", "passed")):
            return gates.run_all(self.ctx, self.work(), before=None, bash=bash)

    def test_the_last_of_all_gates(self):
        """E60: `run_all` asks the start last, and not after a broken gate."""
        self.plan("Start (page): `serve` at http://127.0.0.1:8123/")
        bash = Ubuntu(("page.log", "", 0), ("bwrap", "3 passed in 0.1s", 0))
        got = self.run_all(bash)
        self.assertEqual([g.name for g in got.gates][-3:], ["its tests", "its checker", starts.STARTS], got)
        self.assertTrue(got.ok, got)
        broken = Ubuntu(("page.log", "", 0), ("mypy", "", 127), ("bwrap", "3 passed in 0.1s", 0))
        self.assertNotIn(starts.STARTS, [g.name for g in self.run_all(broken).gates])

    def test_an_existing_projects_build_environment(self):
        """E60: it has no form.json, so the env script is made for the forms its plan's starts name."""
        self.plan("Start (android): `make-it` makes app.apk")
        with mock.patch.object(form, "prepare", return_value="") as prepare:
            self.run_all(Ubuntu(("bwrap", "3 passed in 0.1s", 0)), kind="repo")
            self.run_all(Ubuntu(("bwrap", "3 passed in 0.1s", 0)))
        self.assertEqual([c.args[2] for c in prepare.call_args_list], [["android"], ["page"]])


class Asking(unittest.TestCase):
    """E60: the program that asks a page, run for real against small servers."""

    def server(self, answer):
        """A port where each connection gets `answer` (None: nothing, and it stays open)."""
        sock = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(sock.close)
        held = []
        self.addCleanup(lambda: [c.close() for c in held])

        def serve():
            while True:
                try:
                    conn = sock.accept()[0]
                except OSError:
                    return
                held.append(conn)
                if answer is not None:
                    conn.recv(1000)
                    conn.sendall(answer)
                    conn.close()

        threading.Thread(target=serve, daemon=True).start()
        return sock.getsockname()[1]

    def ask(self, port, seconds="1"):
        return subprocess.run([sys.executable, "-I", "-c", starts.ASK, f"http://localhost:{port}/a?b=1", seconds],
                              timeout=60).returncode

    def test_each_ending(self):
        """E60: below 500 is 0, also on the first line alone; 500, silence and nobody there are 1."""
        self.assertEqual(self.ask(self.server(b"HTTP/1.1 302 Found\r\n"), "10"), 0)
        self.assertEqual(self.ask(self.server(b"HTTP/1.1 500 Oh\r\n\r\n")), 1)
        self.assertEqual(self.ask(self.server(b"hello\n")), 1)
        self.assertEqual(self.ask(self.server(None)), 1)
        self.assertEqual(self.ask(9), 1)


if __name__ == "__main__":
    unittest.main()
