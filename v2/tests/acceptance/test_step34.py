"""Acceptance tests of step 34 (G4 brief, recipe 1.3): notifications.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
No PowerShell runs and no notification is shown: the sender and the process are fakes.
"""
import support  # noqa: F401

import argparse
import contextlib
import io
import json
import subprocess
import time
import unittest
from xml.etree import ElementTree

if not (support.CODE / "steps" / "34-report.md").exists():
    raise unittest.SkipTest("step 34 isn't built yet (no v2\\steps\\34-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import lanes, notify, trigger, usage  # noqa: E402
from thinkerer.engine.notify import Waiting  # noqa: E402
from thinkerer.engine.phases import RunResult  # noqa: E402
from thinkerer.engine.usage import Reading, Window  # noqa: E402
from thinkerer.flows import needs, registry, reply  # noqa: E402
from thinkerer.flows.registry import StageKind, Thing  # noqa: E402
from thinkerer.store import apps  # noqa: E402

NOW = support.NOW


def hhmm(t):
    return time.strftime("%H:%M", time.localtime(t))


DAY = {"night_start": hhmm(NOW + 7200), "night_end": hhmm(NOW + 10800)}        # NOW is outside the night
NIGHT = {"night_start": hhmm(NOW - 3600), "night_end": hhmm(NOW + 3600)}       # NOW is inside it


def context(root, **settings):
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings={**DAY, **settings},
                   projects={}, clock=support.fixed_clock())


def waits(key, stuck=False):
    return Waiting(key, "Demo", f"{key} asks", "/app/demo?tab=work#q", stuck)


class Check(unittest.TestCase):
    def setUp(self):
        folder = support.temp_root()
        self.root = folder.__enter__()
        self.addCleanup(folder.__exit__, None, None, None)
        self.ctx = context(self.root)
        self.sent = []

    def check(self, *waiting, ok=True, ctx=None):
        def send(title, text, url):
            self.sent.append((title, text, url))
            if ok is None:
                raise OSError("no")
            return ok

        self.sent.clear()
        shown = notify.check(ctx or self.ctx, list(waiting), now=NOW, send=send)
        return shown, len(self.sent)

    def test_one_call_for_each_new_stage(self):
        """E32, PLAN 34: once per waiting stage, with its app, what waits, and the place."""
        self.assertEqual(self.check(waits("a"), waits("b")), (["a", "b"], 2))
        self.assertEqual(self.sent[0], ("Demo", "a asks", "http://127.0.0.1:8711/app/demo?tab=work#q"))
        self.assertEqual(self.check(waits("a"), waits("b")), ([], 0))
        self.assertEqual(self.check(waits("a"), waits("b"), waits("c")), (["c"], 1))

    def test_a_stage_that_comes_back_notifies_again(self):
        """SPEC 5.9: a key that no longer waits is forgotten."""
        self.check(waits("a"))
        self.assertEqual(self.check(), ([], 0))
        self.assertEqual(self.check(waits("a")), (["a"], 1))

    def test_the_night(self):
        """E32: only a stuck step at night; new non-stuck ones wait until morning; already-notified keys stay quiet."""
        self.assertEqual(self.check(waits("seen")), (["seen"], 1))
        self.ctx.settings = dict(NIGHT)
        self.assertEqual(self.check(waits("seen"), waits("a"), waits("s", stuck=True)), (["s"], 1))
        self.assertEqual(self.check(waits("seen"), waits("a"), waits("s", stuck=True)), ([], 0))
        self.ctx.settings = dict(DAY)
        self.assertEqual(self.check(waits("seen"), waits("a"), waits("s", stuck=True)), (["a"], 1))

    def test_switched_off(self):
        """E32: none at all, not even a stuck step; switching it on brings only what is new."""
        self.ctx.settings = {**DAY, "notifications": False}
        self.assertEqual(self.check(waits("a"), waits("s", stuck=True)), ([], 0))
        self.ctx.settings = {**DAY, "notifications": True}
        self.assertEqual(self.check(waits("a"), waits("s", stuck=True), waits("n")), (["n"], 1))

    def test_one_that_could_not_be_shown_is_tried_again(self):
        """SPEC 5.9: at the next check; a sender that raises is the same."""
        for ok in (False, None):
            self.assertEqual(self.check(waits("a"), ok=ok), ([], 1))
        self.assertEqual(self.check(waits("a")), (["a"], 1))

    def test_two_checks_at_once_show_it_once(self):
        """A pass and a web action at the same moment: it is written down before it is sent."""
        inner = []

        def send(title, text, url):
            inner.append(notify.check(self.ctx, [waits("a")], now=NOW, send=lambda *a: True))
            return True

        self.assertEqual(notify.check(self.ctx, [waits("a")], now=NOW, send=send), ["a"])
        self.assertEqual(inner, [[]])

    def test_a_broken_file_is_a_cache(self):
        """Silent question 1: it reads as empty."""
        self.ctx.state.mkdir(parents=True, exist_ok=True)
        (self.ctx.state / "notified.json").write_text("{broken", encoding="utf-8")
        self.assertEqual(self.check(waits("a")), (["a"], 1))


class Toast(unittest.TestCase):
    URL = "http://127.0.0.1:8711/app/demo?tab=work#q"

    def test_only_pages_of_this_app(self):
        """SPEC 5.9: a validated 127.0.0.1 address."""
        self.assertEqual(notify.page_url("/app/demo?tab=work#q"), self.URL)
        self.assertEqual(notify.page_url("/", 9000), "http://127.0.0.1:9000/")
        for link in ("", "app", "//evil.example", "http://evil.example/", "/a\\b", "/a b", "/a\nb", "/a\x00"):
            with self.assertRaises(ValueError, msg=repr(link)):
                notify.page_url(link)
        for port in (0, 65536, True, "80"):
            with self.assertRaises(ValueError, msg=port):
                notify.page_url("/", port)

    def test_every_text_is_escaped(self):
        """SPEC 5.9: whatever a title holds, the XML reads back as the same text."""
        title, text = "a <b> & \"c\" 'd' \u00e9\u4e2d", "</text><x/> $(calc) `n %PATH%"
        root = ElementTree.fromstring(notify.toast_xml(title + "\x07", text, self.URL + "&x=1"))
        self.assertEqual([e.text for e in root.iter("text")], [title, text])
        (action,) = root.iter("action")
        self.assertEqual((action.get("content"), action.get("activationType"), action.get("arguments")),
                         ("Open", "protocol", self.URL + "&x=1"))
        self.assertEqual((root.get("launch"), root.get("activationType")), (self.URL + "&x=1", "protocol"))

    def test_the_command_never_holds_our_text(self):
        """SPEC 5.9, 13: the same command line for every notification; the text goes in through the environment."""
        calls = []

        def run(cmd, **kw):
            calls.append((cmd, kw))
            return subprocess.CompletedProcess(cmd, 0, b"", b"")

        self.assertTrue(notify.toast("One", "$(calc)", self.URL, run=run))
        self.assertTrue(notify.toast("Two", "'; calc; '", self.URL, run=run))
        self.assertEqual(calls[0][0], calls[1][0])
        self.assertEqual(calls[0][0][0], "powershell.exe")
        self.assertNotIn("calc", " ".join(calls[0][0]))
        self.assertIn("$(calc)", calls[0][1]["env"]["THINKERER_TOAST"])

    def test_a_toast_that_fails_is_false(self):
        """SPEC 5.9: never an exception."""
        def gone(cmd, **kw):
            raise FileNotFoundError("powershell.exe")

        def slow(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, 30)

        for run in (gone, slow, lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, b"", b"no")):
            self.assertFalse(notify.toast("t", "x", self.URL, run=run))


class Fake:
    name = "fake"
    stages = {"blocked": StageKind("user", "**{title}** asks: `a` or [b](/x)?\nTell me.", "/app/{app}?tab=work"),
              "proposal": StageKind("user", "{title} waits.", "/ideas")}

    def things(self, ctx):
        return [Thing("one", "My app", app="demo"), Thing("two", "An idea")]

    def stage(self, ctx, thing):
        return registry.make(self, thing, "blocked" if thing.app else "proposal", since=1.0)

    def tasks(self, ctx, cfg, now):
        return []


class FromTheFlows(unittest.TestCase):
    def test_what_a_need_says(self):
        """E32: the app's name, or the thing's; the ask as plain text; long texts cut; a blocked step is stuck."""
        class Long(Fake):
            stages = {"proposal": StageKind("user", "x" * 250, "/ideas")}

            def things(self, ctx):
                return [Thing("long", "T" * 100)]

            def stage(self, ctx, thing):
                return registry.make(self, thing, "proposal", since=1.0)

        with support.temp_root() as root:
            got = needs.for_notify(context(root), [Fake()])
            cut = needs.for_notify(context(root), [Long()])
        self.assertEqual([(w.key, w.title, w.text, w.link, w.stuck) for w in got],
                         [("fake:one:blocked", "demo", "My app asks: a or b? Tell me.", "/app/demo?tab=work", True),
                          ("fake:two:proposal", "An idea", "An idea waits.", "/ideas", False)])
        self.assertEqual(len(cut[0].title), notify.MAX_TITLE)
        self.assertTrue(cut[0].title.endswith("\u2026"))
        self.assertEqual(len(cut[0].text), notify.MAX_TEXT)
        self.assertTrue(cut[0].text.endswith("\u2026"))

    def test_a_strict_apps_question_stays_out(self):
        """Privacy: every stage of a strict app (projects.toml or work rules.json) hides private details from toasts."""
        class StrictCopy(Fake):
            stages = {"data_in_copy": StageKind("user", "No run starts: secret.mat", "/app/{app}?tab=about"),
                      "blocked": StageKind("user", "Secret question?", "/app/{app}?tab=work")}

            def things(self, ctx):
                return [Thing("d", "Demo", app="demo"), Thing("o", "Other", app="other")]

            def stage(self, ctx, thing):
                return registry.make(self, thing, "data_in_copy" if thing.app == "demo" else "blocked", since=1.0)

        with support.temp_root() as root:
            ctx = context(root)
            ctx.projects = {"demo": {"path": str(root), "privacy": "strict"}}
            (root / "projects.toml").write_text(f"[projects.demo]\npath = '{root}'\nprivacy = \"strict\"\n", encoding="utf-8")
            work = root / "projects" / "other" / "work" / "w1"
            work.mkdir(parents=True)
            (work / "rules.json").write_text('{"rules": {"privacy": "strict"}}', encoding="utf-8")
            got = needs.for_notify(ctx, [Fake()])
            strict_got = needs.for_notify(ctx, [StrictCopy()])
        self.assertEqual((got[0].title, got[0].text), ("demo", "asks you something"))
        self.assertEqual([(w.title, w.text) for w in strict_got],
                         [("demo", "asks you something"), ("other", "asks you something")])

    def test_a_pass_and_a_reply_notify_and_a_dry_run_does_not(self):
        """SPEC 5.1 part 6, 5.9: after a pass and a reply, through the world's sender; registry.hooks wires waiting."""
        self.assertIsNotNone(registry.hooks().waiting)
        sent = []
        world = trigger.World(online=lambda: True, last_activity=lambda ctx: None, probe=lambda ctx: (None, "no"),
                              gemini_read=lambda: None, ubuntu=lambda ctx, now: {}, find_claude=lambda: None,
                              heartbeat_problem=lambda ctx: None, find_agy=lambda: None, ubuntu_cached=lambda ctx: {},
                              spawn=lambda ctx: None, start_reply=lambda ctx, target: None,
                              notify=lambda title, text, url: sent.append(title) or True)
        with support.temp_root() as root:
            ctx = context(root)
            (root / "state").mkdir()
            (root / "state" / "settings.json").write_text(json.dumps(DAY), encoding="utf-8")
            hooks = trigger.Hooks(waiting=lambda c: [waits("a")])
            for dry, count in ((True, 0), (False, 1), (False, 1)):
                args = argparse.Namespace(dry_run=dry, force=False, only=None, target=None, soon=None)
                with contextlib.redirect_stdout(io.StringIO()):
                    trigger.run(ctx, args, hooks, world)
                self.assertEqual(len(sent), count)
            apps.save_app(ctx, {"name": "demo", "title": "Demo", "kind": "built_here"})
            usage.save(ctx.state, Reading(Window(50.0, NOW + 7200), Window(10.0, NOW + 84 * 3600), NOW))
            reply.send(ctx, lanes.Owner(app="demo"), "make it blue", spawn=lambda cmd: None)

            def ask(c, spec, cfg, **kw):
                (spec.cwd / "reply.md").write_text("What I understood: x\nAnswer: none\nWhat will happen: Which blue?\n"
                                                   "Outcome: question\nDo it now: no\nRule: none\n", encoding="utf-8")
                return RunResult("20270115-080001-reply", "finished", NOW, NOW + 5, exit_code=0, session_id="s")

            world.claude_run = ask
            reply.run(ctx, "demo", trigger.Hooks(waiting=lambda c: needs.for_notify(c, [reply.FLOW])), world, lane_wait=0.0)
            self.assertEqual(len(sent), 2)


if __name__ == "__main__":
    unittest.main()
