"""Acceptance tests of step 19 (G3 brief, recipe 1.1): the user's activity, and Ubuntu's first part.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import os
import unittest
from pathlib import Path

if not (support.CODE / "steps" / "19-report.md").exists():
    raise unittest.SkipTest("step 19 isn't built yet (no v2\\steps\\19-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import activity, wsl  # noqa: E402

NOW = support.NOW
SID = "0123abcd-4567-89ef-0123-456789abcdef"


def context(root, code=None):
    return Context(data=root / "data", code=code or support.CODE, config=config.load(None, support.CODE),
                   settings={}, projects={})


def transcript(folder, name, at):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.jsonl"
    path.write_text("{}\n", encoding="utf-8")
    os.utime(path, (at, at))
    return path


class Transcripts(unittest.TestCase):
    def test_the_folder_name_is_claude_codes(self):
        """Every character but letters and digits becomes "-" (v1)."""
        self.assertEqual(activity.transcript_folder("C:\\Projects\\_claude\\lab"), "C--Projects--claude-lab")

    def test_v2s_runs_are_not_your_activity(self):
        """Q043, Q047: the newest transcript outside v2's own run folders, on Windows' and Ubuntu's names."""
        with support.temp_root() as root:
            ctx = context(root)
            tr = root / "transcripts"
            transcript(tr / "C--Users-someone-myproject", "a", NOW - 600)
            win = activity.transcript_folder(ctx.projects_dir) + "-demo-work-w1"
            lin = activity.transcript_folder(wsl.to_linux(ctx.projects_dir)) + "-demo-work-w1"
            transcript(tr / win, "b", NOW - 60)
            transcript(tr / win.lower(), "c", NOW - 50)
            transcript(tr / lin, "d", NOW - 40)
            self.assertEqual(activity.newest_transcript(ctx, [tr]), NOW - 600)
            self.assertIsNone(activity.newest_transcript(ctx, [root / "missing"]))
            self.assertTrue(all(p.endswith("-") for p in activity.run_prefixes(ctx)))

    def test_v1s_lab_is_skipped_while_side_by_side(self):
        """Q043: with v1_root in local.toml, v1's lab runs aren't activity either; without it they are."""
        with support.temp_root() as root:
            code = root / "code"
            code.mkdir()
            v1 = root / "v1"
            (code / "local.toml").write_text(f"v1_root = '{v1}'\n", encoding="utf-8")
            tr = root / "transcripts"
            transcript(tr / "C--Users-someone-myproject", "a", NOW - 600)
            transcript(tr / (activity.transcript_folder(v1 / "lab") + "-demo"), "b", NOW - 60)
            self.assertEqual(activity.newest_transcript(context(root, code), [tr]), NOW - 600)
            self.assertEqual(activity.newest_transcript(context(root, root / "other"), [tr]), NOW - 60)

    def test_only_v2s_own_transcripts_are_dropped(self):
        """Q044, call 5: a base conversation is found and dropped only in v2's run folders, with its extras."""
        with support.temp_root() as root:
            code = root / "code"
            code.mkdir()
            v1 = root / "v1"
            (code / "local.toml").write_text(f"v1_root = '{v1}'\n", encoding="utf-8")
            ctx = context(root, code)
            tr = root / "transcripts"
            ours = transcript(tr / (activity.transcript_folder(ctx.projects_dir) + "-demo"), SID, NOW)
            (ours.with_suffix("") / "subagents").mkdir(parents=True)
            users = transcript(tr / "C--Users-someone-myproject", SID, NOW)
            v1s = transcript(tr / (activity.transcript_folder(v1 / "lab") + "-demo"), SID, NOW)
            self.assertEqual(activity.saved_transcripts(ctx, SID, [tr]), [ours])
            self.assertEqual(activity.saved_transcripts(ctx, "../x", [tr]), [])
            activity.drop_transcript(ctx, SID, [tr])
            self.assertFalse(ours.exists())
            self.assertFalse(ours.with_suffix("").exists())
            self.assertTrue(users.exists() and v1s.exists())
            activity.drop_transcript(ctx, SID, [tr])          # already gone: nothing happens


class Heartbeat(unittest.TestCase):
    def test_the_heartbeat_and_last_activity(self):
        """Q043: the heartbeat's first number; a broken or non-finite one is none; the newer of the two wins."""
        with support.temp_root() as root:
            ctx = context(root)
            self.assertIsNone(activity.read_heartbeat(ctx))
            ctx.state.mkdir(parents=True)
            beat = ctx.state / "heartbeat"
            for text in ("", "nan", "inf", "-5", "true", "words"):
                beat.write_text(text, encoding="utf-8")
                self.assertIsNone(activity.read_heartbeat(ctx), text)
            beat.write_text(f"{NOW - 100} extra\n", encoding="utf-8")
            self.assertEqual(activity.read_heartbeat(ctx), NOW - 100)
            tr = root / "transcripts"
            transcript(tr / "C--Users-someone-myproject", "a", NOW - 600)
            self.assertEqual(activity.last_activity(ctx, [tr]), NOW - 100)
            beat.unlink()
            self.assertEqual(activity.last_activity(ctx, [tr]), NOW - 600)


class Outside(unittest.TestCase):
    def test_online(self):
        """Z12: a proxy counts as online; else one TCP connection to the API, nothing sent."""
        calls = []

        class Conn:
            def close(self):
                calls.append("closed")

        def ok(address, timeout=None):
            calls.append(address)
            return Conn()

        def refused(address, timeout=None):
            raise OSError("refused")

        self.assertTrue(activity.online(env={"HTTPS_PROXY": "http://proxy:8080"}, connect=refused))
        self.assertTrue(activity.online(env={}, connect=ok))
        self.assertEqual(calls, [("api.anthropic.com", 443), "closed"])
        self.assertFalse(activity.online(env={}, connect=refused))

    def test_find_claude_in_a_fake_home(self):
        """Z19: the newest claude.exe of the VS Code extension; none without one."""
        with support.temp_root() as home:
            self.assertIsNone(activity.find_claude(home))
            ext = home / ".vscode" / "extensions"
            for ver in ("2.1.3", "2.1.10"):
                exe = ext / f"anthropic.claude-code-{ver}-win32-x64" / "resources" / "native-binary" / "claude.exe"
                exe.parent.mkdir(parents=True)
                exe.write_bytes(b"")
            self.assertIn("2.1.10", str(activity.find_claude(home)))


class Ubuntu(unittest.TestCase):
    def test_paths(self):
        """Q047: Windows paths as Ubuntu sees them, and where Ubuntu's transcripts are."""
        self.assertEqual(wsl.to_linux("C:\\a\\b"), "/mnt/c/a/b")
        self.assertEqual(wsl.to_linux("/home/x"), "/home/x")
        self.assertEqual(wsl.transcripts_root({"home": "/home/u", "distro": "Ubuntu-24.04"}),
                         Path(r"\\wsl.localhost\Ubuntu-24.04") / "home" / "u" / ".claude" / "projects")
        self.assertIsNone(wsl.transcripts_root({"home": ""}))
        self.assertEqual(wsl.distro(None), wsl.DEFAULT_DISTRO)
        self.assertEqual(wsl.distro({"ubuntu": {"distro": "Other"}}), "Other")

    def test_scripts_go_in_on_stdin(self):
        """A script is passed on stdin, never quoted into the command line."""
        seen = {}

        def run(cmd, **kw):
            seen.update(cmd=cmd, input=kw.get("input"))
            return None

        wsl.bash("echo 'hi'", None, user="root", run=run)
        self.assertEqual(seen["cmd"], ["wsl.exe", "-d", wsl.DEFAULT_DISTRO, "-u", "root", "-e", "bash", "-s"])
        self.assertEqual(seen["input"], b"echo 'hi'")
        self.assertEqual(wsl.command({"claude": "/usr/bin/claude"}, Path("C:\\w"), ["-p"]),
                         ["wsl.exe", "-d", wsl.DEFAULT_DISTRO, "--cd", "/mnt/c/w", "-e", "/usr/bin/claude", "-p"])


if __name__ == "__main__":
    unittest.main()
