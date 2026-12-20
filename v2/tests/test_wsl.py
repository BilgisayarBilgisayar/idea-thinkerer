"""Ubuntu: engine\\wsl.py (G3 brief, steps 19 and 24). v1's wsl tests for paths, the command line and where
transcripts are, plus the brief's extra cases: a script goes in on stdin, bad distro or user names are not passed on, and
stopping a run never raises; step 24 adds the readiness check (v1's ReadinessTests on `state\\ubuntu.json`, and the brief's
extra cases: a broken or odd cache, wsl.exe missing or slow). `run` is always a fake: no test starts wsl.exe."""
import support  # noqa: F401

import json
import subprocess
import unittest
from pathlib import Path

from thinkerer import config
from thinkerer.context import Context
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


CHECK_OK = "home=/home/u\nclaude=yes\nbwrap=yes\nsocat=yes\npython3=yes\nlogin=1000\n"


def context(root: Path) -> Context:
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings={}, projects={})


def answering(text: str, calls: list[tuple[list[str], dict[str, object]]] | None = None):
    def run(cmd, **kw):
        if calls is not None:
            calls.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, 0, text.encode(), b"")
    return run


def failing(error: BaseException):
    def run(cmd, **kw):
        raise error
    return run


NOW = support.NOW


class Readiness(unittest.TestCase):
    def verdict(self, text, last=None):
        return wsl.verdict(wsl.parse_check(text), last)

    def test_ready(self):
        """R026: home, claude, bubblewrap, socat, python3 and a login: ready, with no reason."""
        self.assertEqual(self.verdict(CHECK_OK), (True, ""))

    def test_what_is_missing(self):
        """R026: v1's reasons, in v1's order (the first that is missing)."""
        self.assertEqual(self.verdict(""), (False, "Ubuntu didn't start"))
        self.assertEqual(self.verdict("home=relative\n"), (False, "Ubuntu didn't start"))
        self.assertEqual(self.verdict(CHECK_OK.replace("claude=yes\n", "")), (False, "Claude Code isn't installed in Ubuntu"))
        sandbox = (False, "the sandbox's tools (bubblewrap and socat) are missing in Ubuntu")
        self.assertEqual(self.verdict(CHECK_OK.replace("bwrap=yes\n", "")), sandbox)
        self.assertEqual(self.verdict(CHECK_OK.replace("socat=yes\n", "")), sandbox)
        self.assertEqual(self.verdict(CHECK_OK.replace("python3=yes\n", "")),
                         (False, "python3 is missing in Ubuntu (the run gate needs it)"))
        self.assertEqual(self.verdict(CHECK_OK.replace("login=1000\n", "")), (False, "Claude Code in Ubuntu isn't logged in"))
        # the order: no claude and no python3 says claude first
        self.assertEqual(self.verdict(CHECK_OK.replace("claude=yes\n", "").replace("python3=yes\n", ""))[1],
                         "Claude Code isn't installed in Ubuntu")

    def test_an_expired_login_counts_until_you_log_in_again(self):
        """R027: a login at or before the time a run was refused is expired; a newer one is fine."""
        self.assertEqual(self.verdict(CHECK_OK, {"login_failed": 2000}),
                         (False, "Claude Code's login in Ubuntu has expired"))
        self.assertEqual(self.verdict(CHECK_OK, {"login_failed": 1000}),
                         (False, "Claude Code's login in Ubuntu has expired"))
        self.assertEqual(self.verdict(CHECK_OK.replace("login=1000", "login=3000"), {"login_failed": 2000}), (True, ""))

    def test_a_login_or_failure_time_that_is_not_a_finite_time_is_missing(self):
        """R026, R027 (RECIPE 8.1, silent question 1): NaN, infinity, text, zero and a bool are not times."""
        for bad in ("nan", "inf", "-inf", "abc", "", "0", "-5", "1e999"):
            self.assertEqual(self.verdict(CHECK_OK.replace("login=1000", f"login={bad}")),
                             (False, "Claude Code in Ubuntu isn't logged in"), bad)
        for bad in (float("nan"), float("inf"), "x", True, 0, -1, None, [1], 10 ** 400):
            self.assertEqual(self.verdict(CHECK_OK, {"login_failed": bad}), (True, ""), bad)

    def test_parse_check(self):
        """R026: key=value lines; a line without "=" is ignored, the last of a key wins, CRLF is fine, "=" in a value stays."""
        got = wsl.parse_check("home=/h\r\nnoise\nclaude=no\nclaude=yes\nx=a=b\n")
        self.assertEqual(got, {"home": "/h", "claude": "yes", "x": "a=b"})
        self.assertEqual(wsl.parse_check(""), {})


class Check(unittest.TestCase):
    def test_the_script_goes_in_on_stdin_to_the_distro_and_the_answer_is_saved(self):
        """R025 (step 24): the check runs `wsl.exe -d <distro> -e bash -s` with the script on stdin and saves its answer
        with the time it was given."""
        calls: list[tuple[list[str], dict[str, object]]] = []
        with support.temp_root() as root:
            ctx = context(root)
            st = wsl.check(ctx, NOW, run=answering(CHECK_OK, calls))
            self.assertEqual(calls[0][0], ["wsl.exe", "-d", "Ubuntu-24.04", "-e", "bash", "-s"])
            self.assertEqual(calls[0][1]["input"], wsl.CHECK_SCRIPT.encode())
            self.assertEqual(st, {"ready": True, "why": "", "checked": NOW, "distro": "Ubuntu-24.04", "home": "/home/u",
                                  "claude": "/home/u/.local/bin/claude", "agy": "", "login": 1000.0})
            self.assertEqual(json.loads((ctx.state / "ubuntu.json").read_text(encoding="utf-8")), st)

    def test_ubuntus_own_agy_is_looked_for_and_saved(self):
        """R025 (G3 check S4): the check also asks whether Ubuntu has agy (`~/.local/bin/agy`, the one an agy run there
        starts) and saves its path, or "" without it; Ubuntu is ready for Claude's runs either way."""
        self.assertIn('[ -x "$HOME/.local/bin/agy" ] && echo agy=yes', wsl.CHECK_SCRIPT)
        with support.temp_root() as root:
            ctx = context(root)
            st = wsl.check(ctx, NOW, run=answering(CHECK_OK + "agy=yes\n"))
            self.assertEqual((st["ready"], st["agy"]), (True, "/home/u/.local/bin/agy"))
            self.assertEqual(wsl.cached(ctx)["agy"], "/home/u/.local/bin/agy")
            st = wsl.check(ctx, NOW, run=answering(CHECK_OK + "agy=no\n"))
            self.assertEqual((st["ready"], st["agy"]), (True, ""))
            self.assertEqual(wsl.check(ctx, NOW, run=answering("agy=yes\n"))["agy"], "")      # no home: no place for it

    def test_a_distro_from_the_config(self):
        """R025 (step 24): `[ubuntu] distro` is the one asked, and the one saved."""
        calls: list[tuple[list[str], dict[str, object]]] = []
        with support.temp_root() as root:
            ctx = context(root)
            ctx.config["ubuntu"] = {"distro": "Debian"}
            st = wsl.check(ctx, NOW, run=answering(CHECK_OK, calls))
            self.assertEqual((calls[0][0][2], st["distro"]), ("Debian", "Debian"))

    def test_what_went_wrong_is_the_reason(self):
        """R026 (step 24): v1's reasons for a wsl.exe that is missing or slow; an error text is added, its last 200
        characters, with no NUL characters (wsl.exe writes UTF-16); nothing raises."""
        with support.temp_root() as root:
            ctx = context(root)
            self.assertEqual(wsl.check(ctx, NOW, run=failing(FileNotFoundError("x")))["why"], "WSL isn't installed")
            self.assertEqual(wsl.check(ctx, NOW, run=failing(subprocess.TimeoutExpired("wsl", 90)))["why"],
                             "Ubuntu didn't start: Ubuntu took too long to start")
            odd = wsl.check(ctx, NOW, run=failing(PermissionError("no")))
            self.assertEqual((odd["ready"], odd["why"]),
                             (False, "Ubuntu didn't start: wsl.exe could not be run (PermissionError)"))

            def noisy(cmd, **kw):
                return subprocess.CompletedProcess(cmd, 1, b"", ("x" * 300 + "no distro").encode("utf-16-le"))
            why = wsl.check(ctx, NOW, run=noisy)["why"]
            self.assertTrue(why.startswith("Ubuntu didn't start: "), why)
            self.assertNotIn("\x00", why)

    def test_a_missing_piece_is_not_ready_and_says_which(self):
        """R026 (step 24): the saved state says what is missing; the login time is None without one."""
        with support.temp_root() as root:
            st = wsl.check(context(root), NOW, run=answering(CHECK_OK.replace("login=1000\n", "")))
            self.assertEqual((st["ready"], st["why"], st["login"]), (False, "Claude Code in Ubuntu isn't logged in", None))

    def test_an_expired_login_is_kept_until_a_newer_login(self):
        """R027 (step 24): the failure time stays in the state while the login is the old one, and is dropped after a
        newer one."""
        with support.temp_root() as root:
            ctx = context(root)
            wsl.check(ctx, NOW, run=answering(CHECK_OK))
            wsl.login_failed(ctx, 2000.0)
            st = wsl.check(ctx, NOW + 1, run=answering(CHECK_OK))
            self.assertEqual((st["ready"], st["why"], st["login_failed"]),
                             (False, "Claude Code's login in Ubuntu has expired", 2000.0))
            st = wsl.check(ctx, NOW + 2, run=answering(CHECK_OK.replace("login=1000", "login=3000")))
            self.assertEqual((st["ready"], "login_failed" in st), (True, False))


class Cache(unittest.TestCase):
    def test_a_ready_answer_is_trusted_for_ten_minutes(self):
        """R025: v1's CHECK_EVERY; the answer is reused until then."""
        calls: list[tuple[list[str], dict[str, object]]] = []
        run = answering(CHECK_OK, calls)
        with support.temp_root() as root:
            ctx = context(root)
            first = wsl.status(ctx, NOW, run=run)
            self.assertEqual(wsl.status(ctx, NOW + 599, run=run), first)
            self.assertEqual(len(calls), 1)
            wsl.status(ctx, NOW + 600, run=run)
            self.assertEqual(len(calls), 2)
            self.assertEqual((wsl.CHECK_EVERY, wsl.RECHECK_NOT_READY), (600, 120))

    def test_a_not_ready_answer_is_looked_at_again_after_two_minutes(self):
        """R025: v1's RECHECK_NOT_READY."""
        calls: list[tuple[list[str], dict[str, object]]] = []
        run = answering("", calls)
        with support.temp_root() as root:
            ctx = context(root)
            self.assertFalse(wsl.status(ctx, NOW, run=run)["ready"])
            wsl.status(ctx, NOW + 119, run=run)
            self.assertEqual(len(calls), 1)
            wsl.status(ctx, NOW + 120, run=run)
            self.assertEqual(len(calls), 2)

    def test_fresh_other_distro_and_odd_times_look_again(self):
        """R025 (step 24): `fresh=True`, a changed distro, a saved time of NaN, in the future or missing, all check."""
        calls: list[tuple[list[str], dict[str, object]]] = []
        run = answering(CHECK_OK, calls)
        with support.temp_root() as root:
            ctx = context(root)
            wsl.status(ctx, NOW, run=run)
            wsl.status(ctx, NOW + 1, fresh=True, run=run)
            self.assertEqual(len(calls), 2)
            ctx.config["ubuntu"] = {"distro": "Other"}
            wsl.status(ctx, NOW + 2, run=run)
            self.assertEqual(len(calls), 3)
            for odd in (float("nan"), float("inf"), "soon", True, NOW + 10_000, None):
                saved = wsl.cached(ctx)
                saved["checked"] = odd
                (ctx.state / "ubuntu.json").write_text(json.dumps(saved), encoding="utf-8")
                before = len(calls)
                wsl.status(ctx, NOW + 3, run=run)
                self.assertEqual(len(calls), before + 1, odd)

    def test_a_broken_file_is_a_missing_reading_and_is_overwritten(self):
        """R025 (call 2): a cache, not a record: broken text, a list, or an empty file read as {} and the next check
        replaces it; nothing is set aside."""
        with support.temp_root() as root:
            ctx = context(root)
            path = ctx.state / "ubuntu.json"
            path.parent.mkdir(parents=True)
            for broken in ("{broken", "[1, 2]", "", "null", '"text"'):
                path.write_text(broken, encoding="utf-8")
                self.assertEqual(wsl.cached(ctx), {}, broken)
                self.assertTrue(wsl.status(ctx, NOW, run=answering(CHECK_OK))["ready"])
                self.assertTrue(json.loads(path.read_text(encoding="utf-8"))["ready"])
            self.assertEqual([p.name for p in ctx.state.iterdir() if p.name.startswith("ubuntu")], ["ubuntu.json"])

    def test_times_in_the_file_that_are_not_finite_are_left_out(self):
        """R027 (call 2, silent question 1): `login`, `checked` and `login_failed` of NaN, infinity, text or a bool are
        missing; good ones and other keys stay."""
        with support.temp_root() as root:
            ctx = context(root)
            (ctx.state).mkdir(parents=True)
            (ctx.state / "ubuntu.json").write_text(
                '{"home": "/h", "login": NaN, "checked": Infinity, "login_failed": "x", "ready": true}', encoding="utf-8")
            self.assertEqual(wsl.cached(ctx), {"home": "/h", "ready": True})
            (ctx.state / "ubuntu.json").write_text(
                '{"login": 5.5, "checked": 6, "login_failed": 7, "ready": false}', encoding="utf-8")
            self.assertEqual(wsl.cached(ctx), {"login": 5.5, "checked": 6, "login_failed": 7, "ready": False})

    def test_a_refused_login_makes_ubuntu_not_ready(self):
        """R027: `login_failed` saves the time, the reason and "not ready" (keeping the rest, and making the file if
        it is missing); the answer is looked at again after two minutes."""
        with support.temp_root() as root:
            ctx = context(root)
            wsl.login_failed(ctx, NOW)
            self.assertEqual(wsl.cached(ctx), {"ready": False, "why": "Claude Code's login in Ubuntu has expired",
                                               "login_failed": NOW, "checked": NOW})
            wsl.check(ctx, NOW + 1, run=answering(CHECK_OK))
            wsl.login_failed(ctx, NOW + 5)
            saved = wsl.cached(ctx)
            self.assertEqual((saved["ready"], saved["home"], saved["login_failed"], saved["checked"]),
                             (False, "/home/u", NOW + 5, NOW + 5))
            self.assertEqual(wsl.LOGIN_HELP[:14], "Log in again: ")


class Launch(unittest.TestCase):
    def test_a_program_in_ubuntu_and_a_place_under_its_home(self):
        """Q047, step 25: `launch` starts any program there (agy's run uses it); `home_path` is Ubuntu's home as Windows
        sees it (the hooks file of agy's run), and `transcripts_root` stays what it was."""
        cwd = Path("C:\\w x")
        self.assertEqual(wsl.launch(READY, cwd, "/home/u/.local/bin/agy", ["--a"]),
                         ["wsl.exe", "-d", "Ubuntu-24.04", "--cd", "/mnt/c/w x", "-e", "/home/u/.local/bin/agy", "--a"])
        self.assertEqual(wsl.launch({"distro": "-bad"}, cwd, "agy", [])[2], wsl.DEFAULT_DISTRO)
        self.assertEqual(wsl.home_path(READY, ".gemini", "config", "hooks.json"),
                         Path(r"\\wsl.localhost\Ubuntu-24.04\home\u\.gemini\config\hooks.json"))
        self.assertEqual(wsl.transcripts_root(READY), wsl.home_path(READY, ".claude", "projects"))
        for st in ({}, {"home": "home/u"}, {"home": 5}):
            self.assertIsNone(wsl.home_path(st, "x"))


if __name__ == "__main__":
    unittest.main()
