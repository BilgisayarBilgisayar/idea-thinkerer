"""Acceptance tests of step 123 (G6 brief, recipe 1.6): it starts, and what it reaches.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import http.server
import re
import subprocess
import sys
import threading
import unittest

if not (support.CODE / "steps" / "123-report.md").exists():
    raise unittest.SkipTest("step 123 isn't built yet (no v2\\steps\\123-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.flows import starts  # noqa: E402
from thinkerer.store import files  # noqa: E402
from thinkerer.store.plans import Start  # noqa: E402

DUMP = """package: org.example.tuner
uses-permission: name='android.permission.RECORD_AUDIO'
uses-permission: name='org.example.tuner.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION'
"""


class Ubuntu:
    """In place of `wsl.bash`: each (words in the script, its output, its exit code) in turn; the last one that fits. The code
    comes behind the marker the script itself asks for (step 113)."""

    def __init__(self, *answers):
        self.answers, self.scripts = answers, []

    def __call__(self, script, cfg, **_kw):
        self.scripts.append(script)
        out, code = "started=1\nstopped=1", 0
        for words, text, ended in self.answers:
            if words in script:
                out, code = text, ended
        marker = re.search(r"([0-9a-f]{16,})", script)
        return subprocess.CompletedProcess([], 0, f"{out}\n{marker[1] if marker else ''} {code}\n".encode(), b"")


class Starting(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.code = self.root / "projects" / "tuner" / "work" / "a-tuner" / "app"
        (self.code / "dist").mkdir(parents=True)

    def test_a_page_answers_or_it_doesnt(self):
        """The page's own command ends with 0 only when the page answered; an address elsewhere is never asked."""
        page = Start("page", "python3 -m app", "http://127.0.0.1:8123/")
        self.assertEqual(starts.page({}, self.code, page, bash=Ubuntu(("bwrap", "", 0))).state, "passed")
        self.assertEqual(starts.page({}, self.code, page, bash=Ubuntu(("bwrap", "no answer", 1))).state, "failed")

        def nobody(script, cfg, **_kw):
            raise OSError("no Ubuntu")

        self.assertEqual(starts.page({}, self.code, page, bash=nobody).state, "broken")
        for bad in ("http://example.org/", "http://127.0.0.1:80/", "http://127.0.0.1.example.org:8123/", "file:///etc/passwd"):
            ubuntu = Ubuntu()
            self.assertEqual(starts.page({}, self.code, Start("page", "x", bad), bash=ubuntu).state, "failed", bad)
            self.assertEqual(ubuntu.scripts, [], bad)

    def test_a_windows_program_is_made_by_this_run(self):
        """An old `.exe` doesn't count, nor a file that isn't one; it is never started."""
        exe = self.code / "dist" / "tuner.exe"
        want = Start("windows", "dotnet publish", "dist/tuner.exe")

        def building(content):
            def bash(script, cfg, **kw):
                if content is not None:
                    exe.write_bytes(content)
                return Ubuntu(("bwrap", "", 0))(script, cfg, **kw)
            return bash

        exe.write_bytes(b"MZ old")
        self.assertEqual(starts.windows({}, self.code, want, bash=building(None)).state, "failed")
        self.assertEqual(starts.windows({}, self.code, want, bash=building(b"#!/bin/sh")).state, "failed")
        self.assertEqual(starts.windows({}, self.code, want, bash=building(b"MZ new")).state, "passed")
        for bad in ("../tuner.exe", "C:/tuner.exe"):
            self.assertEqual(starts.windows({}, self.code, Start("windows", "x", bad), bash=building(b"MZ")).state, "failed", bad)

    def test_an_android_app_starts_on_an_emulator_without_a_network(self):
        """It is installed and opened by the program; the emulator is offline whatever the app's rule, and always stopped."""
        apk = self.code / "dist" / "app.apk"
        want = Start("android", "gradle --offline assembleDebug", "dist/app.apk")
        badge = "package: name='org.example.tuner'\nlaunchable-activity: name='org.example.tuner.Main'"

        def ubuntu(badging):
            dumped, going = f"{badging}\n{DUMP}", "Status: ok\n4242"           # in one script or in several
            got = Ubuntu(("aapt2", dumped, 0), ("am start", going, 0), ("pidof", going, 0))

            def bash(script, cfg, **kw):
                if "assembleDebug" in script:
                    apk.write_bytes(b"PK")
                return got(script, cfg, **kw)
            bash.scripts = got.scripts
            return bash

        good = ubuntu(badge)
        got = starts.android(self.ctx, self.code, want, ["android.permission.RECORD_AUDIO"], bash=good)
        self.assertEqual([g.state for g in got], ["passed", "passed"], got)
        started = [s for s in good.scripts if "-avd" in s and "unshare" in s]
        self.assertEqual(len(started), 1)
        self.assertTrue(any("emu kill" in s or "pkill" in s for s in good.scripts[-2:]))
        evil = ubuntu(badge.replace("org.example.tuner'", "org.example;reboot'", 1))
        self.assertIn("failed", [g.state for g in starts.android(self.ctx, self.code, want, [], bash=evil)])
        self.assertFalse(any("reboot" in s for s in evil.scripts))

    def test_a_permission_outside_the_plan(self):
        """E60: every permission is in the plan's list; the one Android's tools add for the app itself doesn't count."""
        self.assertEqual(sorted(starts.permissions_of(DUMP))[0], "android.permission.RECORD_AUDIO")
        self.assertEqual(starts.permission_gate(DUMP, "org.example.tuner", ["android.permission.RECORD_AUDIO"]).state, "passed")
        got = starts.permission_gate(DUMP, "org.example.tuner", [])
        self.assertEqual(got.state, "failed")
        self.assertIn("RECORD_AUDIO", got.why)

    def test_the_little_program_that_asks_the_page(self):
        """Tried for real: `ASK` ends with 0 once the page answers below 500, also with 404, and with 1 when it never does."""
        class Page(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(404)
                self.end_headers()

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Page)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        path = self.root / "ask.py"
        files.write_text(path, starts.ASK)
        port = server.server_address[1]
        ok = subprocess.run([sys.executable, "-I", str(path), f"http://127.0.0.1:{port}/", "5"], timeout=30)
        self.assertEqual(ok.returncode, 0)
        gone = subprocess.run([sys.executable, "-I", str(path), "http://127.0.0.1:9/", "1"], timeout=30)
        self.assertEqual(gone.returncode, 1)


if __name__ == "__main__":
    unittest.main()
