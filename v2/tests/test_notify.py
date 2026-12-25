"""engine\\notify.py (step 34): what the acceptance tests leave open.

No PowerShell runs and no notification is shown: every sender and process here is a fake, and `support` closes the way
to the real one.
"""
import support  # noqa: F401

import argparse
import contextlib
import dataclasses
import io
import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import lanes, notify, trigger
from thinkerer.engine.notify import Waiting
from thinkerer.flows import needs, registry, reply, rules
from thinkerer.flows.registry import StageKind, Thing
from thinkerer.store import apps, files, runs, state

NOW = support.NOW
URL = "http://127.0.0.1:8711/ideas"


def context(root, **settings):
    # a night that NOW isn't in: two hours from now on, for one hour
    hours = {"night_start": support.hhmm(NOW + 7200), "night_end": support.hhmm(NOW + 10800)}
    return Context(data=root, code=support.CODE, config=config.load(None, support.CODE), settings={**hours, **settings},
                   projects={}, clock=support.fixed_clock())


def waits(key, link="/ideas"):
    return Waiting(key, "Demo", f"{key} asks", link)


class Fixture(unittest.TestCase):
    def setUp(self):
        folder = support.temp_root()
        self.root = folder.__enter__()
        self.addCleanup(folder.__exit__, None, None, None)
        self.ctx = context(self.root)
        self.sent = []

    def send(self, title, text, url):
        self.sent.append((title, text, url))
        return True

    def written(self):
        return set(json.loads((self.ctx.state / notify.FILE).read_text(encoding="utf-8")))


class Check(Fixture):
    def test_a_key_given_twice_is_shown_once(self):
        """E32: once per waiting stage; the first of the two is the one."""
        first, second = Waiting("a", "First", "x", "/"), Waiting("a", "Second", "y", "/")
        self.assertEqual(notify.check(self.ctx, [first, second], now=NOW, send=self.send, port=9000), ["a"])
        self.assertEqual(self.sent, [("First", "x", "http://127.0.0.1:9000/")])

    def test_the_first_that_cannot_be_shown_ends_the_check(self):
        """E32: a PowerShell that hangs costs 30 seconds once, not once for each; what wasn't shown is tried again. A link
        no page can have is that one's own fault, and the rest is shown."""
        waiting = [waits("bad", "//evil.example"), waits("yes"), waits("no"), waits("later")]
        for how in ("False", "raises"):
            asked = []

            def send(title, text, url):
                asked.append(text)
                if text == "no asks" and how == "raises":
                    raise OSError("no")
                return text != "no asks"

            with self.subTest(how), self.assertLogs("thinkerer", "WARNING"):
                self.assertEqual(notify.check(self.ctx, waiting, now=NOW, send=send), ["yes"])
                self.assertEqual((asked, self.written()), (["yes asks", "no asks"], {"yes"}))
                self.assertEqual(notify.check(self.ctx, waiting, now=NOW, send=self.send), ["no", "later"])
                self.assertEqual(self.written(), {"yes", "no", "later"})
            files.unlink(self.ctx.state / notify.FILE)

    def test_a_flow_that_cannot_be_read_keeps_its_keys(self):
        """E32: its stages are asked for again in a moment, and none is shown twice; another flow's still go."""
        for key in ("reply:demo:asks", "other:x:asks", "replying:x:asks"):
            notify.check(self.ctx, [waits(k) for k in (*self.known(), key)], now=NOW, send=self.send)
        broken = [waits("needs:broken-reply:alert")]
        self.assertEqual(notify.check(self.ctx, broken, now=NOW, send=self.send), ["needs:broken-reply:alert"])
        self.assertEqual(self.written(), {"reply:demo:asks", "needs:broken-reply:alert"})
        self.assertEqual(notify.check(self.ctx, [waits("reply:demo:asks")], now=NOW, send=self.send), [])
        self.assertEqual(self.written(), {"reply:demo:asks"})
        self.assertEqual(notify.check(self.ctx, [], now=NOW, send=self.send), [])
        self.assertEqual(self.written(), set())

    def known(self):
        return self.written() if (self.ctx.state / notify.FILE).exists() else set()

    def test_an_older_list_does_not_forget_a_newer_key(self):
        """E32: what another check wrote down after this one's list was made stays; a time no check can have doesn't."""
        times = {"newer": NOW + 5, "same": NOW, "older": NOW - 5, "ahead": NOW + 3600, "odd": "x", "yes": True, "none": None}
        self.ctx.state.mkdir(parents=True, exist_ok=True)
        (self.ctx.state / notify.FILE).write_text(json.dumps(times), encoding="utf-8")
        notify.check(self.ctx, [], now=NOW + 9, listed=NOW, send=self.send)
        self.assertEqual(self.written(), {"newer"})
        notify.check(self.ctx, [], now=NOW + 9, send=self.send)
        self.assertEqual(self.written(), set())

    def test_each_is_written_down_just_before_it_is_sent(self):
        """E32: a process that dies while it sends loses no toast of the ones it hadn't come to."""
        seen = []

        def send(title, text, url):
            seen.append(self.written())
            if len(seen) == 2:
                raise KeyboardInterrupt
            return True

        with self.assertRaises(KeyboardInterrupt):
            notify.check(self.ctx, [waits("a"), waits("b"), waits("c")], now=NOW, send=send)
        self.assertEqual(seen, [{"a"}, {"a", "b"}])
        self.assertEqual(notify.check(self.ctx, [waits("a"), waits("b"), waits("c")], now=NOW, send=self.send), ["c"])


class Toast(unittest.TestCase):
    def test_how_powershell_is_started(self):
        """E32: no window, 30 seconds, no input, the PC's own environment and the XML beside it."""
        calls = []

        def run(cmd, **kw):
            calls.append((cmd, kw))
            return subprocess.CompletedProcess(cmd, 0)

        self.assertTrue(notify.toast("\u00e9\u4e2d", "x", URL, run=run))
        (cmd, kw), = calls
        self.assertEqual(cmd[:4], ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command"])
        self.assertEqual(len(cmd), 5)
        for part in (notify.APP_ID, "LoadXml($env:THINKERER_TOAST)", "$ErrorActionPreference = 'Stop'"):
            self.assertIn(part, cmd[4])
        self.assertNotIn('"', cmd[4])                        # nothing for the command line's quoting to change
        self.assertEqual((kw["timeout"], kw["stdin"]), (30, subprocess.DEVNULL))
        self.assertEqual(kw["creationflags"], getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.assertEqual(kw["env"]["THINKERER_TOAST"], notify.toast_xml("\u00e9\u4e2d", "x", URL))
        self.assertEqual({k: v for k, v in kw["env"].items() if k != "THINKERER_TOAST"},
                         {k: v for k, v in os.environ.items() if k != "THINKERER_TOAST"})

    def test_no_test_reaches_the_real_sender(self):
        """E32: with no `run` given, as `World` and `check` have it, the tests' stand-in refuses."""
        self.assertIs(trigger.World().notify, notify.toast)
        self.assertIs(notify.toast.__kwdefaults__["run"], support.no_toast)
        self.assertFalse(notify.toast("t", "x", URL))


class Plain(unittest.TestCase):
    stages = {"blocked": StageKind("user", "**Alert:** see ![a picture](x.png), [this](http://e.example/?q=1) and "
                                   "`code`.\r\n\r\n**Then** say.", "/app/{app}"),
              "proposal": StageKind("user", "{title} waits.", "/ideas")}

    def flow(self, *things):
        stages = self.stages

        class Flow:
            name = "fake"

            def things(self, ctx):
                return list(things)

            def stage(self, ctx, thing):
                return registry.make(self, thing, "blocked" if thing.app else "proposal", since=1.0)

            def tasks(self, ctx, cfg, now):
                return []

        Flow.stages = stages
        return Flow()

    def test_the_marks_are_taken_off(self):
        """E32: one line of plain text; a link's address is not in it."""
        with support.temp_root() as root:
            got, = needs.for_notify(context(root), [self.flow(Thing("k", "t", app="demo"))])
        self.assertEqual(got.text, "Alert: see a picture, this and code. Then say.")

    def test_a_strictness_that_cannot_be_told_counts_as_strict(self):
        """E32: a broken rules file, or a check that raises, keeps the question out of the toast."""
        flow = self.flow(Thing("k", "t", app="demo"))
        with support.temp_root() as root:
            ctx = context(root)
            (root / "projects.toml").write_text("[projects.demo\n", encoding="utf-8")
            self.assertEqual(needs.for_notify(ctx, [flow])[0].text, "asks you something")
            (root / "projects.toml").unlink()
            with mock.patch.object(rules, "strict_app", side_effect=RuntimeError("x")), \
                    self.assertLogs("thinkerer", "ERROR"):
                self.assertEqual(needs.for_notify(ctx, [flow])[0].text, "asks you something")

    def test_a_problem_without_an_app_keeps_its_details_out(self):
        """SPEC 5.9, Privacy: an error, an alert or a task's name could hold a strict app's file name, and carries no app
        to look its rules up by; the list itself still says it all."""
        with support.temp_root() as root:
            ctx = context(root)
            state.add_alert(ctx, "secret.mat was seen", NOW)
            runs.append(ctx, runs.record(id="20270115-000000-execute", kind="execute", title="t", cost_key="step",
                                         lane="main", ok=False, stop="error: no such file: secret.mat", started=1.0, ended=2.0))
            runs.set_tries(ctx, "execute:hidden/secret-work", ctx.config["runs"]["max_attempts"])
            flow = needs.Problems(ubuntu=lambda c: {}, find_claude=lambda: Path("claude"), heartbeat=lambda c: None)
            names = [n.stage.name for n in needs.waiting(ctx, [flow])]
            told = needs.for_notify(ctx, [flow])
            listed = " ".join(n.stage.ask for n in needs.waiting(ctx, [flow]))
        self.assertEqual(sorted(names), ["alert", "failed_twice", "start_failed"])
        self.assertEqual({w.title for w in told}, {"Idea thinkerer"})
        self.assertEqual({w.text for w in told}, set(needs.NOTICES.values()))
        self.assertIn("secret.mat", listed)
        self.assertIn("secret-work", listed)

    def test_a_pass_gets_the_needs_of_the_flows_it_was_given(self):
        """E32: registry.hooks wires the same flows into `waiting`."""
        with support.temp_root() as root:
            got = registry.hooks([self.flow(Thing("k", "An idea"))]).waiting(context(root))
        self.assertEqual([w.key for w in got], ["fake:k:proposal"])


    def test_an_address_with_brackets_is_taken_out_whole(self):
        """E32: a pair of brackets in a link's address, as Wikipedia has them, leaves nothing behind."""
        for ask, wanted in (("See [Lamp](http://e.example/Lamp_(light)) now.", "See Lamp now."),
                            ("![a](x_(1)_(2).png) (and this)", "a (and this)"),
                            ("[a](b) and [c](d(e)f)", "a and c"), ("[a](never closed", "[a](never closed")):
            self.assertEqual(needs._plain(ask), wanted)

    def test_an_app_without_a_name_is_none(self):
        """E32: "" as a stage's app is no app: nobody's rules are looked up, and an alert still gets its own sentence."""
        class Problems(needs.Problems):
            def things(self, ctx):
                return [dataclasses.replace(thing, app="") for thing in super().things(ctx)]

        with support.temp_root() as root:
            ctx = context(root)
            state.add_alert(ctx, "secret.mat was seen", NOW)
            flow = Problems(ubuntu=lambda c: {}, find_claude=lambda: Path("claude"), heartbeat=lambda c: None)
            with mock.patch.object(rules, "strict_app", side_effect=AssertionError("asked")):
                told, = needs.for_notify(ctx, [flow])
        self.assertEqual((told.title, told.text), ("Idea thinkerer", needs.NOTICES["alert"]))


class AfterAPassAndAReply(Fixture):
    def world(self, **kw):
        base = dict(online=lambda: True, last_activity=lambda ctx: None, probe=lambda ctx: (None, "no"),
                    gemini_read=lambda: None, ubuntu=lambda ctx, now: {}, find_claude=lambda: None,
                    heartbeat_problem=lambda ctx: None, ubuntu_cached=lambda ctx: {}, spawn=lambda ctx: None,
                    start_reply=lambda ctx, target: None, notify=self.send)
        return trigger.World(**{**base, **kw})

    def run_pass(self, hooks, force=False, **kw):
        args = argparse.Namespace(dry_run=False, force=force, only=None, target=None, soon=None)
        with contextlib.redirect_stdout(io.StringIO()):
            return trigger.run(self.ctx, args, hooks, self.world(**kw))

    def settings(self, **more):
        self.ctx.state.mkdir(parents=True, exist_ok=True)
        (self.ctx.state / "settings.json").write_text(json.dumps({**self.ctx.settings, **more}), encoding="utf-8")

    def test_a_fault_is_logged_and_never_ends_the_pass(self):
        """E32: flows that can't be asked, or a list that is broken, cost only the notifications."""
        self.settings()

        def broken(ctx):
            raise RuntimeError("no list")

        with self.assertLogs("thinkerer", "ERROR"):
            self.assertEqual(self.run_pass(trigger.Hooks(waiting=broken)), 0)
        self.assertEqual(self.sent, [])
        self.assertTrue((self.root / "STATUS.md").exists())

    def test_an_offline_or_paused_pass_notifies_too(self):
        """E32: a toast needs no connection, and a pause stops runs, not the news of what waits."""
        self.settings()
        self.run_pass(trigger.Hooks(waiting=lambda c: [waits("a")]), online=lambda: False)
        (self.root / "PAUSE").write_text("", encoding="utf-8")
        self.run_pass(trigger.Hooks(waiting=lambda c: [waits("a"), waits("b")]))
        self.assertEqual([text for _title, text, _url in self.sent], ["a asks", "b asks"])

    def test_the_pass_is_over_when_they_are_shown(self):
        """E32: its lock is free and the next pass is started, so a PowerShell that hangs holds nothing up; and whatever
        goes wrong there, the pass ended as it did."""
        self.settings()
        seen = []

        def send(title, text, url):
            seen.append((state.lock_holder(self.ctx), (self.root / "STATUS.md").exists(), list(spawned)))
            raise OSError("no")

        spawned = []
        hooks = trigger.Hooks(waiting=lambda c: [waits("a"), waits("b")])
        with mock.patch.object(trigger, "chain_needed", return_value=True), self.assertLogs("thinkerer", "ERROR"):
            self.assertEqual(self.run_pass(hooks, notify=send, spawn=lambda ctx: spawned.append("next")), 0)
        self.assertEqual(seen, [(None, True, ["next"])])
        self.assertEqual(self.written(), set())

    def test_a_forced_pass_notifies_and_a_locked_out_one_does_not(self):
        """E32: the pass that holds the lock shows them at its own end."""
        self.settings()
        hooks = trigger.Hooks(waiting=lambda c: [waits("a")])
        with state.pass_lock(self.ctx):
            self.run_pass(hooks)
        self.assertEqual(self.sent, [])
        self.run_pass(hooks, force=True)
        self.assertEqual(len(self.sent), 1)

    def test_a_list_made_before_another_check_forgets_nothing_of_it(self):
        """E32: the time is taken before the flows are asked, so a key written down while they are read is newer."""
        self.settings()
        clock = [NOW]
        self.ctx.clock = lambda: clock[0]

        def waiting(ctx):
            clock[0] += 3
            notify.check(ctx, [waits("b")], now=clock[0], send=self.send)            # a reply that ends meanwhile
            clock[0] += 3
            return [waits("a")]

        trigger.check_notifications(self.ctx, trigger.Hooks(waiting=waiting), self.world())
        self.assertEqual(self.written(), {"a", "b"})

    def test_a_flow_that_breaks_for_a_moment_shows_nothing_twice(self):
        """E32: from the flows to the toast: a question, its flow broken, and the same question again."""
        self.settings()
        broken = []

        class Flow:
            name = "fake"
            stages = {"asks": StageKind("user", "{title}?", "/ideas")}

            def things(self, ctx):
                if broken:
                    raise OSError("busy")
                return [Thing("k", "Which one")]

            def stage(self, ctx, thing):
                return registry.make(self, thing, "asks", since=1.0)

            def tasks(self, ctx, cfg, now):
                return []

        hooks = trigger.Hooks(waiting=lambda c: needs.for_notify(c, [Flow()]))
        self.run_pass(hooks)
        broken.append(True)
        with self.assertLogs("thinkerer", "ERROR"):
            self.run_pass(hooks)
        broken.clear()
        self.run_pass(hooks)
        self.assertEqual([text for _title, text, _url in self.sent],
                         ["Which one?", needs.NOTICES["alert"]])

    def test_the_switch_is_read_again_before_the_check(self):
        """E32: switched off while a run was going, nothing is shown at its end."""
        self.settings(notifications=False)
        trigger.check_notifications(self.ctx, trigger.Hooks(waiting=lambda c: [waits("a")]), self.world())
        self.assertEqual((self.sent, self.written()), ([], {"a"}))

    def test_a_reply_a_gate_holds_checks_at_its_end(self):
        """E32: whatever became of the reply, what waits is looked at once it is over."""
        self.settings()
        apps.save_app(self.ctx, {"name": "demo", "title": "Demo", "kind": "built_here"})
        reply.send(self.ctx, lanes.Owner(app="demo"), "why?", spawn=lambda cmd: None)
        hooks = trigger.Hooks(waiting=lambda c: [waits("a")])
        reply.run(self.ctx, "demo", hooks, self.world(online=lambda: False), lane_wait=0.0)
        self.assertEqual(len(self.sent), 1)


if __name__ == "__main__":
    unittest.main()
