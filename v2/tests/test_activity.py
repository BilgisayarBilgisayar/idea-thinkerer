"""The user's activity: engine\\activity.py (G3 brief, step 19). v1's ActivityTests rebuilt on v2's run folders (and
Ubuntu's names for them), plus the brief's extra cases: a v1 lab folder skipped but never touched, the user's own folder
holding the same session id, every kind of bad heartbeat, a name lookup that hangs, and a fake home for `claude.exe`.
No test reads the real home folder, the network or v1's folders."""
import support  # noqa: F401

import logging
import os
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import activity, wsl

NOW = support.NOW
SID = "0f3a9c2e-1111-4222-8333-444455556666"


def context(root: Path, code: Path | None = None) -> Context:
    return Context(data=root / "data", code=code or support.CODE, config=config.load(None, support.CODE),
                   settings={}, projects={})


def with_v1(root: Path) -> tuple[Context, Path]:
    """A context whose code folder has a local.toml naming a v1 folder, and that v1 folder."""
    code = root / "code"
    code.mkdir()
    v1 = root / "v1"
    (code / "local.toml").write_text(f"v1_root = '{v1}'\n", encoding="utf-8")
    return context(root, code), v1


def transcript(folder: Path, name: str, at: float) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.jsonl"
    path.write_text("{}\n", encoding="utf-8")
    os.utime(path, (at, at))
    return path


class Newest(unittest.TestCase):
    def test_only_session_files_count(self):
        """Q043: the newest top-level *.jsonl counts; other files, deeper folders and a folder named like a file
        don't; none when empty or missing."""
        with support.temp_root() as root:
            ctx = context(root)
            tr = root / "transcripts"
            transcript(tr / "proj", "a", 1000)
            transcript(tr / "proj", "b", 2000)
            (tr / "proj" / "c.txt").write_text("x", encoding="utf-8")
            os.utime(tr / "proj" / "c.txt", (9000, 9000))
            transcript(tr / "proj" / "sub", "d", 9000)             # a subagent's: too deep
            (tr / "proj" / "e.jsonl").mkdir()                      # not a file
            os.utime(tr / "proj" / "e.jsonl", (9500, 9500))
            self.assertEqual(activity.newest_transcript(ctx, [tr]), 2000)
            (root / "empty").mkdir()
            self.assertIsNone(activity.newest_transcript(ctx, [root / "empty"]))
            self.assertIsNone(activity.newest_transcript(ctx, [root / "missing"]))
            self.assertIsNone(activity.newest_transcript(ctx, []))

    def test_several_roots_the_newest_of_all(self):
        """Q043: Windows' and Ubuntu's folders are both looked in; one that can't be reached is skipped."""
        with support.temp_root() as root:
            ctx = context(root)
            transcript(root / "win" / "p", "a", 1000)
            transcript(root / "ubu" / "p", "b", 3000)
            self.assertEqual(activity.newest_transcript(ctx, [root / "win", root / "gone", root / "ubu"]), 3000)

    def test_v2s_run_folders_are_not_activity_in_either_name(self):
        """Q044, Q047: base conversations of v2's runs, under Windows' name, Ubuntu's name and any letter case,
        are skipped; the user's own folder that only looks alike is not."""
        with support.temp_root() as root:
            ctx = context(root)
            tr = root / "transcripts"
            transcript(tr / "C--Users-someone-myproject", "a", 1000)
            win = activity.transcript_folder(ctx.projects_dir) + "-demo"
            lin = activity.transcript_folder(wsl.to_linux(ctx.projects_dir)) + "-demo"
            transcript(tr / win, "b", 5000)
            transcript(tr / win.upper(), "c", 6000)
            transcript(tr / lin, "d", 7000)
            self.assertEqual(activity.newest_transcript(ctx, [tr]), 1000)
            near = activity.transcript_folder(ctx.projects_dir)        # no "-": the data folder's own name
            transcript(tr / near, "e", 8000)
            self.assertEqual(activity.newest_transcript(ctx, [tr]), 8000)

    def test_the_folder_name(self):
        """Q044: every character but letters and digits becomes "-", for text and paths alike."""
        self.assertEqual(activity.transcript_folder(Path("C:\\Projects\\_claude\\lab\\movie-app")),
                         "C--Projects--claude-lab-movie-app")
        self.assertEqual(activity.transcript_folder("/mnt/c/a b/c.d"), "-mnt-c-a-b-c-d")

    def test_prefixes(self):
        """Q044, Q047: v2's run prefixes are its projects folder in both names; v1's lab joins only with v1_root."""
        with support.temp_root() as root:
            ctx = context(root)
            own = activity.run_prefixes(ctx)
            self.assertEqual(len(own), 2)
            self.assertEqual(activity.skipped_prefixes(ctx), own)
            self.assertTrue(own[1].startswith("-mnt-"))
            ctx1, v1 = with_v1(root)
            both = activity.skipped_prefixes(ctx1)
            self.assertEqual(both[:2], activity.run_prefixes(ctx1))
            self.assertEqual(both[2:], (activity.transcript_folder(v1 / "lab") + "-",
                                        activity.transcript_folder(wsl.to_linux(v1 / "lab")) + "-"))

    def test_a_broken_local_toml_adds_nothing(self):
        """Q043: a local.toml that is broken, or whose v1_root isn't a text, leaves only v2's own prefixes."""
        with support.temp_root() as root:
            code = root / "code"
            code.mkdir()
            ctx = context(root, code)
            for text in ("v1_root = [", "v1_root = 5\n", "v1_root = '  '\n", "x = 1\n", "\xff\xfe"):
                (code / "local.toml").write_bytes(text.encode("latin-1"))
                self.assertEqual(activity.skipped_prefixes(ctx), activity.run_prefixes(ctx), text)

    def test_v1s_lab_is_activity_without_v1_root_and_skipped_with_it(self):
        """Q043, Q047: v1's lab folders, in Windows' and Ubuntu's names, are skipped only while side by side."""
        with support.temp_root() as root:
            ctx1, v1 = with_v1(root)
            tr = root / "transcripts"
            transcript(tr / "C--Users-someone-myproject", "a", 1000)
            transcript(tr / (activity.transcript_folder(v1 / "lab") + "-demo"), "b", 5000)
            transcript(tr / (activity.transcript_folder(wsl.to_linux(v1 / "lab")) + "-demo"), "c", 6000)
            self.assertEqual(activity.newest_transcript(ctx1, [tr]), 1000)
            self.assertEqual(activity.newest_transcript(context(root, root), [tr]), 6000)

    def test_default_roots(self):
        """Q047: Windows' projects folder in the given home, and Ubuntu's once its home is known; a broken
        ubuntu.json adds nothing. The home is looked up at the call, not at import."""
        with support.temp_root() as root:
            ctx = context(root)
            home = root / "home"
            win = home / ".claude" / "projects"
            self.assertEqual(activity.default_roots(ctx, home=home), [win])
            ctx.state.mkdir(parents=True)
            (ctx.state / "ubuntu.json").write_text("{broken", encoding="utf-8")
            self.assertEqual(activity.default_roots(ctx, home=home), [win])
            (ctx.state / "ubuntu.json").write_text('{"home": "/home/u", "distro": "Other"}', encoding="utf-8")
            self.assertEqual(activity.default_roots(ctx, home=home),
                             [win, Path(r"\\wsl.localhost\Other") / "home" / "u" / ".claude" / "projects"])
            with mock.patch.object(Path, "home", return_value=root / "elsewhere"):
                self.assertEqual(activity.default_roots(ctx)[0], root / "elsewhere" / ".claude" / "projects")

    def test_the_default_roots_are_used_without_roots(self):
        """Q043: with no roots given, the home's transcripts are read (the home faked)."""
        with support.temp_root() as root:
            ctx = context(root)
            transcript(root / "home" / ".claude" / "projects" / "p", "a", 4000)
            with mock.patch.object(Path, "home", return_value=root / "home"):
                self.assertEqual(activity.newest_transcript(ctx), 4000)
                self.assertEqual(activity.last_activity(ctx), 4000)
                self.assertEqual(activity.saved_transcripts(ctx, SID), [])


class Heartbeat(unittest.TestCase):
    def test_bad_heartbeats_read_as_none(self):
        """Q043: a heartbeat that is empty, broken, not finite, negative, zero, past the latest time, a bool word,
        not UTF-8 or a folder reads as none."""
        with support.temp_root() as root:
            ctx = context(root)
            ctx.state.mkdir(parents=True)
            beat = ctx.state / "heartbeat"
            for raw in (b"", b"  \n", b"nan", b"inf", b"-inf", b"-5", b"0", b"true", b"words", b"1e999", b"1e12",
                        b"\xff\xfe\x00", b"[1]", b"x 5"):
                beat.write_bytes(raw)
                self.assertIsNone(activity.read_heartbeat(ctx), raw)
            beat.unlink()
            beat.mkdir()
            self.assertIsNone(activity.read_heartbeat(ctx))

    def test_good_heartbeats(self):
        """Q043: the first number counts, whatever follows or separates it (a hook's `time pid` line, CRLF)."""
        with support.temp_root() as root:
            ctx = context(root)
            ctx.state.mkdir(parents=True)
            beat = ctx.state / "heartbeat"
            for raw, want in ((f"{NOW}\n", NOW), (f"{int(NOW)} 1234 more\r\n", float(int(NOW))),
                              (f"\n  {NOW - 5.5}\t7", NOW - 5.5)):
                beat.write_text(raw, encoding="utf-8", newline="")
                self.assertEqual(activity.read_heartbeat(ctx), want, raw)

    def test_last_activity_is_the_newer_of_the_two(self):
        """Q043: the heartbeat or the newest transcript, whichever is newer; none when neither."""
        with support.temp_root() as root:
            ctx = context(root)
            tr = root / "transcripts"
            self.assertIsNone(activity.last_activity(ctx, [tr]))
            transcript(tr / "p", "a", NOW - 600)
            self.assertEqual(activity.last_activity(ctx, [tr]), NOW - 600)
            ctx.state.mkdir(parents=True)
            (ctx.state / "heartbeat").write_text(f"{NOW - 700}", encoding="utf-8")
            self.assertEqual(activity.last_activity(ctx, [tr]), NOW - 600)
            (ctx.state / "heartbeat").write_text(f"{NOW - 100}", encoding="utf-8")
            self.assertEqual(activity.last_activity(ctx, [tr]), NOW - 100)
            self.assertEqual(activity.last_activity(ctx, [root / "missing"]), NOW - 100)


class Broken(unittest.TestCase):
    SENTENCE = "The activity hook looks broken: Claude Code sessions were active at "

    def setup(self, root: Path, beat: float | None, session: float | None) -> tuple[Context, list[Path]]:
        ctx = context(root)
        tr = root / "transcripts"
        tr.mkdir()
        if session is not None:
            transcript(tr / "C--Work-myproject", "a", session)
        if beat is not None:
            ctx.state.mkdir(parents=True)
            (ctx.state / "heartbeat").write_text(f"{beat:.0f}\n", encoding="utf-8")
        return ctx, [tr]

    def test_sessions_much_newer_than_the_heartbeat_are_a_problem(self):
        """Z18: sessions more than HEARTBEAT_LAG (10 minutes) newer than the heartbeat: v1's sentence, with both times
        and what to check; exactly at the lag it is not yet one."""
        self.assertEqual(activity.HEARTBEAT_LAG, 600)
        with support.temp_root() as root:
            ctx, roots = self.setup(root, NOW - 601, NOW)
            text = activity.heartbeat_problem(ctx, roots)
            self.assertTrue(text.startswith(self.SENTENCE + time.strftime("%Y-%m-%d %H:%M", time.localtime(NOW))), text)
            self.assertIn(", but the heartbeat last fired at " + time.strftime("%Y-%m-%d %H:%M", time.localtime(NOW - 601)), text)
            self.assertTrue(text.endswith("Check the `hooks` entries in `~/.claude/settings.json` (the Python path in particular), "
                                          "then use Claude Code once and look here again."), text)
            (ctx.state / "heartbeat").write_text(f"{NOW - 600:.0f}\n", encoding="utf-8")
            self.assertIsNone(activity.heartbeat_problem(ctx, roots))

    def test_no_heartbeat_with_a_session_is_a_problem_and_no_session_is_none(self):
        """Z18: a session and no heartbeat (the dash for it) is a problem; no session is never one; a broken heartbeat file
        counts as no heartbeat; a heartbeat newer than the session is fine."""
        with support.temp_root() as root:
            ctx, roots = self.setup(root, None, NOW)
            text = activity.heartbeat_problem(ctx, roots)
            self.assertIn("but the heartbeat last fired at -.", text)
            ctx.state.mkdir(parents=True)
            (ctx.state / "heartbeat").write_text("garbage", encoding="utf-8")
            self.assertIsNotNone(activity.heartbeat_problem(ctx, roots))
            (ctx.state / "heartbeat").write_text(f"{NOW + 5:.0f}\n", encoding="utf-8")
            self.assertIsNone(activity.heartbeat_problem(ctx, roots))
        with support.temp_root() as root:
            ctx, roots = self.setup(root, NOW - 99999, None)
            self.assertIsNone(activity.heartbeat_problem(ctx, roots))

    def test_the_runs_own_folders_are_not_sessions(self):
        """Z18: a transcript in one of v2's own run folders is not the user's session, so it never makes the hook look broken."""
        with support.temp_root() as root:
            ctx, roots = self.setup(root, None, None)
            transcript(roots[0] / (activity.transcript_folder(ctx.projects_dir / "app" / "work") ), "a", NOW)
            self.assertIsNone(activity.heartbeat_problem(ctx, roots))

    def test_a_time_that_cant_be_shown_is_a_dash(self):
        """Z18 (G3 check N2): a session time the PC's local time can't show (a file time far beyond any date, which
        `time.localtime` refuses) is shown as "-", as STATUS.md's other times are, and the sentence is still made."""
        for stamp in (1e20, float("inf"), float("nan")):
            self.assertEqual(activity._at(stamp), "-", stamp)
        with support.temp_root() as root, mock.patch.object(activity, "newest_transcript", return_value=1e20):
            ctx, roots = self.setup(root, NOW, None)
            text = activity.heartbeat_problem(ctx, roots)
            self.assertTrue(text and text.startswith(self.SENTENCE + "-, but"), text)


class Dropping(unittest.TestCase):
    def test_only_v2s_own_folders_are_searched(self):
        """Q044: a saved base conversation is found in v2's run folders only, never the user's or v1's; a bad id
        (path pieces, short, a trailing newline, not text) finds nothing."""
        with support.temp_root() as root:
            ctx1, v1 = with_v1(root)
            tr = root / "transcripts"
            ours = transcript(tr / (activity.transcript_folder(ctx1.projects_dir) + "-demo"), SID, NOW)
            lin = transcript(tr / (activity.transcript_folder(wsl.to_linux(ctx1.projects_dir)) + "-demo"), SID, NOW)
            transcript(tr / "C--Users-someone-myproject", SID, NOW)
            transcript(tr / (activity.transcript_folder(v1 / "lab") + "-demo"), SID, NOW)
            found = activity.saved_transcripts(ctx1, SID, [tr])
            self.assertEqual(sorted(found), sorted([ours, lin]))
            for bad in ("../x", "..", "", "abc", SID + "\n", SID + "/..", "a/b/c/d/e/f/g/h", "g" * 20, None, 5):
                self.assertEqual(activity.saved_transcripts(ctx1, bad, [tr]), [], bad)   # type: ignore[arg-type]
            self.assertEqual(activity.saved_transcripts(ctx1, SID, [root / "gone"]), [])

    def test_dropping_takes_the_extras_and_nothing_else(self):
        """Q044: the file and its folder of extras go; the user's and v1's transcripts of the same id stay; a
        second drop does nothing."""
        with support.temp_root() as root:
            ctx1, v1 = with_v1(root)
            tr = root / "transcripts"
            folder = tr / (activity.transcript_folder(ctx1.projects_dir) + "-demo")
            ours = transcript(folder, SID, NOW)
            transcript(folder, "ffffffff-0000", NOW)                     # another base: stays
            (folder / SID / "subagents").mkdir(parents=True)
            (folder / SID / "subagents" / "x.jsonl").write_text("{}", encoding="utf-8")
            users = transcript(tr / "C--Users-someone-myproject", SID, NOW)
            (tr / "C--Users-someone-myproject" / SID).mkdir()
            v1s = transcript(tr / (activity.transcript_folder(v1 / "lab") + "-demo"), SID, NOW)
            activity.drop_transcript(ctx1, SID, [tr])
            self.assertFalse(ours.exists() or (folder / SID).exists())
            self.assertTrue((folder / "ffffffff-0000.jsonl").exists())
            self.assertTrue(users.exists() and (tr / "C--Users-someone-myproject" / SID).is_dir())
            self.assertTrue(v1s.exists())
            activity.drop_transcript(ctx1, SID, [tr])
            activity.drop_transcript(ctx1, "../x", [tr])
            self.assertTrue(users.exists())

    def test_a_failed_delete_leaves_the_file_and_the_next_try_succeeds(self):
        """Q044: a delete Windows refuses leaves the file and its extras, raises nothing and logs; the next call
        deletes."""
        with support.temp_root() as root:
            ctx = context(root)
            ctx.log = logging.getLogger("test-activity")
            tr = root / "transcripts"
            folder = tr / (activity.transcript_folder(ctx.projects_dir) + "-demo")
            ours = transcript(folder, SID, NOW)
            (folder / SID).mkdir()
            with mock.patch.object(activity.files, "unlink", side_effect=PermissionError("locked")):
                with self.assertLogs("test-activity", "WARNING"):
                    activity.drop_transcript(ctx, SID, [tr])
            self.assertTrue(ours.exists() and (folder / SID).exists())
            activity.drop_transcript(ctx, SID, [tr])
            self.assertFalse(ours.exists() or (folder / SID).exists())

    def test_a_link_is_not_followed(self):
        """Q044: extras that are a link are left alone (what the link points at stays), as the file goes."""
        with support.temp_root() as root:
            ctx = context(root)
            tr = root / "transcripts"
            folder = tr / (activity.transcript_folder(ctx.projects_dir) + "-demo")
            ours = transcript(folder, SID, NOW)
            target = root / "precious"
            target.mkdir()
            (target / "keep.txt").write_text("x", encoding="utf-8")
            try:
                os.symlink(target, folder / SID, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("this account can't make symbolic links")
            activity.drop_transcript(ctx, SID, [tr])
            self.assertFalse(ours.exists())
            self.assertTrue((target / "keep.txt").exists())

    def test_a_run_folder_that_is_a_link_is_not_searched(self):
        """Q044 (G3 check N2): a folder named like one of v2's run folders that is a link (a symlink or a junction) is
        never searched, so dropping a base conversation can't delete a file the link points at."""
        with support.temp_root() as root:
            ctx = context(root)
            tr = root / "transcripts"
            tr.mkdir()
            target = root / "precious"
            kept = transcript(target, SID, NOW)
            linked = tr / (activity.transcript_folder(ctx.projects_dir) + "-demo")
            made = False
            try:
                os.symlink(target, linked, target_is_directory=True)
                made = True
            except (OSError, NotImplementedError):
                try:
                    import _winapi  # type: ignore[import-not-found]
                    _winapi.CreateJunction(str(target), str(linked))
                    made = True
                except (ImportError, OSError, AttributeError):
                    pass
            if not made:
                self.skipTest("this PC lets neither a symlink nor a junction be made: nothing to check")
            self.assertEqual(activity.saved_transcripts(ctx, SID, [tr]), [])
            activity.drop_transcript(ctx, SID, [tr])
            self.assertTrue(kept.exists())


class Outside(unittest.TestCase):
    def test_proxies_count_as_online(self):
        """Z12: a proxy under either spelling is online without any connection; an empty one is not a proxy."""
        def never(address, timeout=None):
            raise AssertionError("no connection should be tried")

        self.assertTrue(activity.online(env={"https_proxy": "http://p:1"}, connect=never))
        self.assertTrue(activity.online(env={"HTTPS_PROXY": "http://p:1"}, connect=never))

        def refused(address, timeout=None):
            raise OSError("refused")

        self.assertFalse(activity.online(env={"HTTPS_PROXY": "  ", "https_proxy": ""}, connect=refused))

    def test_one_connection_with_the_timeout(self):
        """Z12: one TCP connection to the API with the given timeout, closed at once; a refusal or any error is offline."""
        seen = []

        class Conn:
            def close(self):
                seen.append("closed")

        def ok(address, timeout=None):
            seen.append((address, timeout))
            return Conn()

        self.assertTrue(activity.online(2.5, env={}, connect=ok))
        self.assertEqual(seen, [(("api.anthropic.com", 443), 2.5), "closed"])
        for error in (OSError("down"), TimeoutError(), UnicodeError("name"), RuntimeError("odd")):
            def failing(address, timeout=None, error=error):
                raise error
            self.assertFalse(activity.online(env={}, connect=failing), error)

    def test_a_hanging_lookup_still_answers_in_time(self):
        """Z12: offline within the timeout even when the connection never returns (repeated: it uses a thread)."""
        for _ in range(3):
            release = threading.Event()

            def hangs(address, timeout=None):
                release.wait(10)
                raise OSError("late")

            try:
                started = time.time()
                self.assertFalse(activity.online(0.2, env={}, connect=hangs))
                self.assertLess(time.time() - started, 3)
            finally:
                release.set()

    def test_the_environment_is_read_at_the_call(self):
        """Z12: with no env given, the process environment is used (faked here), read now, not at import."""
        with mock.patch.dict(os.environ, {"HTTPS_PROXY": "http://p:1"}):
            self.assertTrue(activity.online(env=None, connect=mock.Mock(side_effect=AssertionError)))

    def test_find_claude_takes_the_newest_version_by_number(self):
        """Z19: the newest claude.exe of the VS Code extension, by version number (2.1.10 beats 2.1.9), in the home
        given; other builds, a bare folder, a name with extra text and none at all are not found."""
        with support.temp_root() as home:
            self.assertIsNone(activity.find_claude(home))
            ext = home / ".vscode" / "extensions"

            def make(name: str) -> Path:
                exe = ext / name / "resources" / "native-binary" / "claude.exe"
                exe.parent.mkdir(parents=True)
                exe.write_bytes(b"")
                return exe

            make("anthropic.claude-code-9.0.0-linux-x64")
            make("anthropic.claude-code-9.0.0-win32-x64-extra")
            make("other.claude-code-9.0.0-win32-x64")
            self.assertIsNone(activity.find_claude(home))
            make("anthropic.claude-code-2.1.9-win32-x64")
            want = make("anthropic.claude-code-2.1.10-win32-x64")
            (ext / "anthropic.claude-code-3.0.0-win32-x64" / "resources" / "native-binary").mkdir(parents=True)   # no exe
            self.assertEqual(activity.find_claude(home), want)

    def test_find_claude_looks_in_the_home_at_the_call(self):
        """Z19: with no home given, Path.home() (faked here) is looked in at the call."""
        with support.temp_root() as home:
            exe = home / ".vscode" / "extensions" / "anthropic.claude-code-1.0.0-win32-x64" / "resources" / "native-binary" / "claude.exe"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"")
            with mock.patch.object(Path, "home", return_value=home):
                self.assertEqual(activity.find_claude(), exe)

    def test_a_version_in_the_home_folders_name_is_not_read(self):
        """Z19: only the extension folder's own name gives the version, not a path above it."""
        with support.temp_root() as root:
            home = root / "anthropic.claude-code-9.9.9-home"
            exe = home / ".vscode" / "extensions" / "anthropic.claude-code-1.0.0-win32-x64" / "resources" / "native-binary" / "claude.exe"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"")
            self.assertEqual(activity.find_claude(home), exe)


if __name__ == "__main__":
    unittest.main()
