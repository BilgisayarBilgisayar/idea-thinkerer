"""Ubuntu, the first part: engine\\wsl.py (G3 brief, step 19). v1's wsl tests for paths, the command line and where
transcripts are, plus the brief's extra cases: a script goes in on stdin, bad distro or user names are not passed on, and
stopping a run never raises. `run` is always a fake: no test starts wsl.exe."""
import support  # noqa: F401

import subprocess
import unittest
from pathlib import Path

from thinkerer.engine import wsl

READY = {"ready": True, "distro": "Ubuntu-24.04", "home": "/home/u", "claude": "/home/u/.local/bin/claude"}


class Paths(unittest.TestCase):
    def test_windows_paths_as_ubuntu_sees_them(self):
        """Q047: a drive path becomes /mnt/<letter>/...; any other path is kept (with "/")."""
        self.assertEqual(wsl.to_linux("C:\\a\\b"), "/mnt/c/a/b")
        self.assertEqual(wsl.to_linux(Path("D:/x y/z")), "/mnt/d/x y/z")
        self.assertEqual(wsl.to_linux("c:/lower"), "/mnt/c/lower")
        self.assertEqual(wsl.to_linux("C:"), "/mnt/c")
        self.assertEqual(wsl.to_linux("C:\\"), "/mnt/c/")
        self.assertEqual(wsl.to_linux("/home/x"), "/home/x")
        self.assertEqual(wsl.to_linux("rel\\dir"), "rel/dir")
        self.assertEqual(wsl.to_linux("\\\\server\\share"), "//server/share")
        self.assertEqual(wsl.to_linux("CC:\\a"), "CC:/a")

    def test_transcripts_are_found_where_windows_sees_ubuntu_home(self):
        """Q047: Ubuntu's transcripts are at \\\\wsl.localhost\\<distro>\\home\\<user>\\.claude\\projects; none
        without a home that starts with "/"."""
        self.assertEqual(wsl.transcripts_root(READY),
                         Path(r"\\wsl.localhost\Ubuntu-24.04\home\u\.claude\projects"))
        self.assertEqual(wsl.transcripts_root({"home": "/home/u", "distro": "Other"}),
                         Path(r"\\wsl.localhost\Other") / "home" / "u" / ".claude" / "projects")
        for st in ({}, {"home": ""}, {"home": "home/u"}, {"home": None}, {"home": 5}, {"home": ["/h"]}):
            self.assertIsNone(wsl.transcripts_root(st), st)


class Names(unittest.TestCase):
    def test_the_distro(self):
        """Q047: the config's [ubuntu] distro, else Ubuntu-24.04; a value wsl.exe couldn't take as a name is the default."""
        self.assertEqual(wsl.distro(None), wsl.DEFAULT_DISTRO)
        self.assertEqual(wsl.distro({}), wsl.DEFAULT_DISTRO)
        self.assertEqual(wsl.distro({"ubuntu": {"distro": "Other"}}), "Other")
        self.assertEqual(wsl.distro({"ubuntu": {"distro": " Other "}}), "Other")
        for cfg in ({"ubuntu": "x"}, {"ubuntu": {"distro": ""}}, {"ubuntu": {"distro": "  "}}, {"ubuntu": {"distro": 5}},
                    {"ubuntu": {"distro": "-u"}}, {"ubuntu": {"distro": "a\nb"}}, {"ubuntu": None}, {"ubuntu": {}}):
            self.assertEqual(wsl.distro(cfg), wsl.DEFAULT_DISTRO, cfg)

    def test_the_login_error_words(self):
        """Q047: v1's words for a logged-out Claude Code in Ubuntu are matched in any case."""
        for text in ("Please run /login", "NOT LOGGED IN", "Invalid API key", "OAuth token has expired",
                     "oauth token expired", "authentication_error", "login expired", "Login has expired"):
            self.assertTrue(wsl.LOGIN_ERROR.search(text), text)
        self.assertFalse(wsl.LOGIN_ERROR.search("all fine"))
        self.assertEqual(wsl.NETWORK_OPEN, {"allowedDomains": ["*"]})


class Scripts(unittest.TestCase):
    def test_a_script_goes_in_on_stdin(self):
        """Q047: the script is passed as bytes on stdin, never quoted into the command line; the distro and user
        come from the config and the call; a timeout and no console window are asked for."""
        seen = {}

        def run(cmd, **kw):
            seen.update(cmd=cmd, **kw)
            return subprocess.CompletedProcess(cmd, 0, b"out", b"")

        got = wsl.bash("echo 'hi' \"there\" é", None, user="root", timeout=7, run=run)
        self.assertEqual(got.stdout, b"out")
        self.assertEqual(seen["cmd"], ["wsl.exe", "-d", wsl.DEFAULT_DISTRO, "-u", "root", "-e", "bash", "-s"])
        self.assertEqual(seen["input"], "echo 'hi' \"there\" é".encode("utf-8"))
        self.assertEqual(seen["timeout"], 7)
        self.assertTrue(seen["capture_output"])
        wsl.bash("true", {"ubuntu": {"distro": "Other"}}, run=run)
        self.assertEqual(seen["cmd"], ["wsl.exe", "-d", "Other", "-e", "bash", "-s"])
        self.assertEqual(seen["timeout"], 120)

    def test_a_user_that_looks_like_an_option_is_refused(self):
        """Q047: a user name wsl.exe would read as an option never reaches it."""
        def run(cmd, **kw):
            raise AssertionError("must not run")

        for user in ("-d", "", "a\nb"):
            with self.assertRaises(ValueError):
                wsl.bash("true", None, user=user, run=run)

    def test_the_command_that_starts_claude_in_ubuntu(self):
        """Q047: wsl.exe in the distro, in the folder as Ubuntu sees it, then Claude Code and its arguments;
        Claude Code's place must be known."""
        self.assertEqual(wsl.command(READY, Path("C:\\w\\x"), ["-p", "hi"]),
                         ["wsl.exe", "-d", "Ubuntu-24.04", "--cd", "/mnt/c/w/x", "-e", "/home/u/.local/bin/claude",
                          "-p", "hi"])
        self.assertEqual(wsl.command({"claude": "/usr/bin/claude", "distro": "Other"}, Path("C:\\w"), [])[:3],
                         ["wsl.exe", "-d", "Other"])
        for st in ({}, {"claude": ""}, {"claude": "claude"}, {"claude": None}):
            with self.assertRaises(ValueError):
                wsl.command(st, Path("C:\\w"), [])

    def test_stopping_runs(self):
        """Q047: pkill -f of the marker in the distro; an empty marker does nothing; a missing wsl.exe or a timeout
        is swallowed."""
        seen = []

        def run(cmd, **kw):
            seen.append((cmd, kw))

        wsl.stop_runs({"distro": "Other"}, "C:\\x\\settings.json", run=run)
        self.assertEqual(seen[0][0], ["wsl.exe", "-d", "Other", "-e", "pkill", "-f", "--", "C:\\x\\settings.json"])
        self.assertEqual(seen[0][1]["timeout"], 30)
        wsl.stop_runs({}, "", run=run)
        self.assertEqual(len(seen), 1)

        def missing(cmd, **kw):
            raise FileNotFoundError("wsl.exe")

        def slow(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, 30)

        wsl.stop_runs({}, "m", run=missing)
        wsl.stop_runs({}, "m", run=slow)


if __name__ == "__main__":
    unittest.main()
