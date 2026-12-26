"""The switches on About (G5 brief, step 40): what each writes, in what order, and what it does to a run that is going."""
import support  # noqa: F401

import contextlib
import os
import subprocess
import sys
import unittest
from unittest import mock

import journal_gate
from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import activity, lanes
from thinkerer.flows import privacy, rules
from thinkerer.store import apps, files, journal, runs, state, timeline, work as work_store


class Bed(unittest.TestCase):
    """`here` has no folder and no entry in projects.toml; `yours` has both, and a copy. Each has the work `one`."""

    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        (self.root / "ideas").mkdir()
        apps.save_app(self.ctx, {"name": "here", "title": "Here", "kind": "built_here"})
        folder = self.root / "folder"
        folder.mkdir()
        (self.ctx.copies / "yours").mkdir(parents=True)
        apps.save_app(self.ctx, {"name": "yours", "title": "Yours", "kind": "your_folder", "folder": str(folder)})
        files.write_text(self.root / "projects.toml", f"# mine\n[projects.yours]\npath = '{folder}'\n")
        self.ctx.projects = apps.read_projects(self.ctx)
        for app in ("here", "yours"):
            self.work(app, "one", {"internet": "open"})

    def work(self, app, name, own=None):
        made = self.root / "projects" / app / "work" / name
        made.mkdir(parents=True, exist_ok=True)
        files.write_json(made / "item.json", {"id": name, "app": app, "base_session": {"id": "x"}})
        if own is not None:
            files.write_json(made / "rules.json", {"rules": own, "history": []})
        return made

    def json(self, app, *parts):
        return files.read_json(self.root / "projects" / app / os.path.join(*parts), {})

    def settings(self, app):
        return apps.settings_of(self.ctx, app)

    def set(self, app, key, value):
        """A hand-written setting, where the app keeps it."""
        if app == "yours":
            apps.set_project_value(self.ctx, app, key, value)
        else:
            path = self.root / "projects" / app / "rules.json"
            kept = files.read_json(path, {})
            files.write_json(path, {**kept, "rules": {**kept.get("rules", {}), key: value}})

    def on(self, app, switch, on=True):
        ask = privacy.asked(self.ctx, app, switch, on)
        return privacy.set_switch(self.ctx, app, switch, on, confirmed=True, h=ask.h)

    def strict(self, app):
        return privacy.set_switch(self.ctx, app, "strict", True)

    def running(self, app="here", run_id="r1", lane="main", **more):
        """A run that is going on the app, as its current-run file and its own folder say."""
        folder = self.ctx.state / "run-files" / run_id
        folder.mkdir(parents=True, exist_ok=True)
        runs.write_current(self.ctx, lane, {"pid": os.getpid(), "run_id": run_id, "app": app, **more})
        return folder / "stop"

    def failing(self, at):
        """The `at`th write fails (the journal's own don't count)."""
        real, count = files.write_bytes, [0]

        def write(path, data):
            if "actions" not in str(path):
                count[0] += 1
                if count[0] == at:
                    raise OSError("full")
            return real(path, data)

        return mock.patch.object(files, "write_bytes", write)


class Asking(Bed):
    def test_what_it_says_and_the_hash(self):
        """E36: a loosening names what changes; the hash is of the state it was read from."""
        self.strict("yours")
        ask = privacy.asked(self.ctx, "yours", "strict", False)
        self.assertTrue(ask.loosens)
        self.assertTrue(any("Gemini" in x for x in ask.says), ask.says)
        self.assertTrue(any("data" in x.lower() for x in ask.says), ask.says)
        self.assertEqual(ask.h, privacy.asked(self.ctx, "yours", "strict", False).h)
        self.work("yours", "two", {"never_read": ["*.csv"]})
        self.assertNotEqual(ask.h, privacy.asked(self.ctx, "yours", "strict", False).h)
        with self.assertRaises(privacy.Stale):
            privacy.set_switch(self.ctx, "yours", "strict", False, confirmed=True, h=ask.h)

    def test_the_hash_is_of_this_switch(self):
        """E36: the yes to one switch is no yes to another, and a changed setting asks again."""
        self.strict("here")
        ask = privacy.asked(self.ctx, "here", "allow_gemini", True)
        with self.assertRaises(privacy.Stale):
            privacy.set_switch(self.ctx, "here", "gemini_checks", True, confirmed=True, h=ask.h)
        self.set("here", "commands", False)
        with self.assertRaises(privacy.Stale):
            privacy.set_switch(self.ctx, "here", "allow_gemini", True, confirmed=True, h=ask.h)
        with self.assertRaises(privacy.Stale):
            privacy.set_switch(self.ctx, "here", "allow_gemini", True, confirmed=True)
        self.strict("yours")
        ask = privacy.asked(self.ctx, "yours", "allow_gemini", True)
        self.set("yours", "commands", False)                 # in projects.toml
        with self.assertRaises(privacy.Stale):
            privacy.set_switch(self.ctx, "yours", "allow_gemini", True, confirmed=True, h=ask.h)

    def test_nothing_to_change_writes_nothing(self):
        """E36: strict on twice, and a switch that is off already: no action, no entry, no write."""
        self.strict("yours")
        self.on("yours", "allow_gemini")
        before = (len(journal.actions(self.ctx)), len(timeline.read(self.ctx, app="yours")))
        with mock.patch.object(files, "write_bytes", side_effect=AssertionError("a write")):
            for switch, on in (("strict", True), ("gemini_checks", False), ("allow_gemini", True)):
                self.assertEqual(privacy.set_switch(self.ctx, "yours", switch, on), [], switch)
        self.assertEqual((len(journal.actions(self.ctx)), len(timeline.read(self.ctx, app="yours"))), before)
        self.assertIs(self.settings("yours")["allow_gemini"], True)
        ask = privacy.asked(self.ctx, "here", "strict", False)
        self.assertEqual((ask.loosens, ask.says), (False, []))
        self.assertEqual(privacy.set_switch(self.ctx, "here", "strict", False), [])

    def test_who_and_what(self):
        """E36: no such app, no such switch, a name that could leave the folder."""
        for app in ("nobody", "..", "../here", ""):
            with self.assertRaises(rules.RuleError, msg=app):
                privacy.asked(self.ctx, app, "strict", True)
        with self.assertRaises(rules.RuleError):
            privacy.set_switch(self.ctx, "here", "mad_scientist", True)
        self.strict("YOURS")
        self.assertIs(self.settings("yours")["privacy"] == "strict", True)


class On(Bed):
    def test_everything_it_takes_away(self):
        """E36, X007, X022, X054: Gemini and Mad Scientist off, an open internet closed in the app and each work, the
        shared starts dropped, the copy marked, the history and one entry."""
        for app in ("here", "yours"):
            for key, value in (("allow_gemini", True), ("gemini_checks", True), ("mad_scientist", True),
                               ("internet", "open")):
                self.set(app, key, value)
            self.work(app, "two", {"internet": "none"})
            with mock.patch.object(activity, "drop_transcript") as dropped:
                got = self.strict(app)
            self.assertEqual([call.args[1] for call in dropped.call_args_list], ["x", "x"], app)
            self.assertEqual(got, ["privacy", "allow_gemini", "gemini_checks", "mad_scientist", "internet"])
            own = self.settings(app)
            self.assertEqual([own[k] for k in got], ["strict", False, False, False, "packages"], app)
            self.assertEqual(self.json(app, "work", "one", "rules.json")["rules"], {"internet": "packages"})
            self.assertEqual(self.json(app, "work", "two", "rules.json")["rules"], {"internet": "none"})
            for name in ("one", "two"):
                self.assertNotIn("base_session", self.json(app, "work", name, "item.json"))
            self.assertEqual(self.json(app, "rules.json")["history"][-1]["rule"], "privacy")
            (entry,) = timeline.read(self.ctx, app=app)
            self.assertEqual((entry["who"], entry["kind"]), ("you", "decision"))
        self.assertIs(self.json("yours", "app.json")["refresh_copy"], True)
        self.assertNotIn("refresh_copy", self.json("here", "app.json"))
        self.assertIn("# mine", (self.root / "projects.toml").read_text(encoding="utf-8"))

    def test_never_stays(self):
        """E41: the text of a rule about the code isn't turned into a plain off."""
        self.set("yours", "gemini_checks", "never")
        self.strict("yours")
        self.assertEqual(self.settings("yours")["gemini_checks"], "never")

    def test_the_first_write_already_keeps_gemini_out(self):
        """E36: a failure after the first write leaves an app Gemini may not read, with an old yes too."""
        for app in ("here", "yours"):
            self.set(app, "allow_gemini", True)
            self.set(app, "gemini_checks", True)
            with self.failing(2), self.assertRaises(OSError):
                self.strict(app)
            own = self.settings(app)
            self.assertEqual((own["privacy"], own["allow_gemini"], own["gemini_checks"]), ("strict", False, False), app)

    def test_a_run_is_stopped_even_when_a_later_write_fails(self):
        """E36: once the app is strict, what is going on it is stopped, whatever fails after."""
        stop = self.running("yours")
        with self.failing(2), self.assertRaises(OSError):
            self.strict("yours")
        self.assertTrue(stop.is_file())

    def test_the_stop_comes_after_the_settings(self):
        """E36: a run that looks once more finds the new settings, never half of them."""
        self.set("yours", "allow_gemini", True)
        stop = self.running("yours")
        seen = []
        real = files.write_bytes

        def write(path, data):
            if path.name == "stop":
                seen.append((self.settings("yours").get("privacy"), self.settings("yours").get("allow_gemini"),
                             self.json("yours", "app.json").get("refresh_copy")))
            return real(path, data)

        with mock.patch.object(files, "write_bytes", write):
            self.strict("yours")
        self.assertEqual(seen, [("strict", False, True)])
        self.assertTrue(stop.read_text(encoding="utf-8").strip())

    def test_which_runs_are_stopped(self):
        """E36: both lanes, by the app or by a folder the run reads; not another app's, not a dead one's."""
        a = self.running("HERE", "a")
        b = self.running(None, "b", "reply", cwd=str(self.root / "ideas"),
                         reads=[str(self.ctx.copies / "Yours" / "src")])
        self.strict("here")
        self.assertEqual((a.is_file(), b.is_file()), (True, False))
        self.strict("yours")
        self.assertTrue(b.is_file())
        with subprocess.Popen([sys.executable, "-c", "pass"]) as ended:
            ended.wait()
        runs.current_path(self.ctx, "reply").unlink()
        e = self.running("yours", "e", pid=ended.pid)
        self.strict("yours")
        self.on("yours", "gemini_checks")                    # a dead run holds nothing
        self.on("yours", "gemini_checks", False)
        self.assertFalse(e.is_file())
        c = self.running("yours", "c", cwd=str(self.root / "projects" / "yours2"))
        d = self.running("other", "d", "reply", cwd=str(self.root / "projects" / "yours2"))
        runs.write_current(self.ctx, "main", {"pid": 0, "run_id": "c", "app": "yours"})
        self.on("yours", "gemini_checks")
        self.on("yours", "gemini_checks", False)
        self.assertEqual((c.is_file(), d.is_file()), (False, False))

    def test_a_run_is_found_by_any_folder_of_the_app(self):
        """E36: the folder it works in or one it reads, its copy or its records, in any spelling."""
        for n, more in enumerate(({"cwd": str(self.root / "projects" / "here" / "work" / "one")},
                                  {"reads": [str(self.ctx.copies / "HERE" / "src")]},
                                  {"cwd": str(self.ctx.copies / "here")})):
            stop = self.running(None, f"f{n}", **more)
            self.set("here", "allow_gemini", True)
            privacy.set_switch(self.ctx, "here", "allow_gemini", False)
            self.assertTrue(stop.is_file(), more)

    def test_one_stop_that_fails_doesnt_keep_the_others_running(self):
        """E36: every run is tried, and the failure is still told."""
        stops = [self.running("here", "a"), self.running("here", "b", "reply")]
        self.set("here", "allow_gemini", True)
        real = files.write_bytes

        def write(path, data):
            if path == stops[0]:
                raise OSError("full")
            return real(path, data)

        with mock.patch.object(files, "write_bytes", write), self.assertRaises(OSError):
            privacy.set_switch(self.ctx, "here", "allow_gemini", False)
        self.assertTrue(stops[1].is_file())

    def test_a_setting_that_cannot_be_written_still_stops_the_run(self):
        """E36: projects.toml has the app in a form that can't be changed safely: an error, and the run is stopped anyway."""
        folder = self.root / "folder"
        for switch, on in (("strict", True), ("allow_gemini", False)):
            files.write_text(self.root / "projects.toml", f"[projects]\nyours = {{path = '{folder}', allow_gemini = true}}\n")
            self.ctx.projects = apps.read_projects(self.ctx)
            stop = self.running("yours")
            with self.assertRaises(rules.RuleError) as caught:
                privacy.set_switch(self.ctx, "yours", switch, on)
            self.assertIn("asked to stop", str(caught.exception))
            self.assertTrue(stop.is_file(), switch)
            stop.unlink()

    def test_a_run_id_that_is_no_folder(self):
        """E36: a current-run file can't make a stop file appear anywhere else."""
        outside = self.root / "outside"
        outside.mkdir()
        (self.ctx.state / "run-files").mkdir(parents=True)
        for run_id in ("../../outside", str(outside), "gone", None, 5):
            self.set("here", "allow_gemini", True)
            runs.write_current(self.ctx, "main", {"pid": os.getpid(), "run_id": run_id, "app": "here"})
            privacy.set_switch(self.ctx, "here", "allow_gemini", False)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertEqual(list((self.ctx.state / "run-files").iterdir()), [])     # nor one for all of them

    def test_a_toml_only_app_with_a_copy_is_marked_too(self):
        """E36: without an app.json the mark would be lost."""
        (self.root / "projects" / "yours" / "app.json").unlink()
        self.strict("yours")
        record = self.json("yours", "app.json")
        self.assertEqual((record["refresh_copy"], record["kind"]), (True, "your_folder"))

    def test_an_unreadable_work_doesnt_hold_it_back(self):
        """E36: the app is made strict and its run stopped; loosening is refused while a rules file can't be read."""
        made = self.work("yours", "two")
        files.write_text(made / "rules.json", "{broken")
        stop = self.running("yours")
        self.strict("yours")
        self.assertTrue(stop.is_file())
        self.assertEqual(self.settings("yours")["privacy"], "strict")
        self.assertEqual(self.json("yours", "work", "one", "rules.json")["rules"], {"internet": "packages"})
        stop.unlink()
        runs.current_path(self.ctx, "main").unlink()
        with self.assertRaises(rules.RuleError):
            self.on("yours", "strict", False)

    def test_an_unreadable_file_of_the_apps_own(self):
        """E36: a registered app's switch stands in projects.toml, so it is still written; an app without an entry has no
        other place, but what runs on it is stopped."""
        for app in ("here", "yours"):
            files.write_text(self.root / "projects" / app / "rules.json", "{broken")
        stop = self.running("yours")
        self.strict("yours")
        self.assertEqual((self.settings("yours")["privacy"], stop.is_file()), ("strict", True))
        stop = self.running("here", "r2")
        with self.assertRaises(rules.RuleError):
            self.strict("here")
        self.assertTrue(stop.is_file())
        self.assertEqual((self.root / "projects" / "here" / "rules.json").read_text(encoding="utf-8"), "{broken")

    def test_a_broken_app_json_is_left(self):
        """E36: it isn't written over; no run starts on the app while it is so."""
        path = self.root / "projects" / "yours" / "app.json"
        files.write_text(path, "{broken")
        self.strict("yours")
        self.assertEqual(path.read_text(encoding="utf-8"), "{broken")
        self.assertEqual(self.settings("yours")["privacy"], "strict")

    def test_a_broken_projects_toml(self):
        """E36: every app counts as strict and no switch works."""
        files.write_text(self.root / "projects.toml", "[projects.yours\n")
        for app in ("here", "yours"):
            with self.assertRaises(rules.RuleError):
                self.strict(app)
        self.assertEqual(journal.actions(self.ctx), [])

    def test_a_linked_work_folder(self):
        """E36: nothing is written through a link; a link that says strict can't be turned off, so nothing is."""
        outside = self.root / "elsewhere"
        outside.mkdir()
        files.write_json(outside / "rules.json", {"rules": {"internet": "open"}, "history": []})
        link = self.root / "projects" / "here" / "work" / "far"
        if os.name != "nt" or subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)],
                                             capture_output=True).returncode:
            self.skipTest("no junctions here")
        self.strict("here")
        self.assertEqual(files.read_json(outside / "rules.json", {})["rules"], {"internet": "open"})
        files.write_json(outside / "rules.json", {"rules": {"privacy": "strict"}, "history": []})
        with self.assertRaises(rules.RuleError):
            self.on("here", "strict", False)
        self.assertEqual(self.settings("here")["privacy"], "strict")


    def test_pressed_again_it_finishes_what_stopped_halfway(self):
        """Group check M7: whichever write or stop failed, the second press does the rest, and the third is nothing."""
        for app, writes in (("here", 5), ("yours", 6)):
            for at in range(1, writes + 1):
                with self.subTest(app=app, at=at):
                    self.setUp()
                    self.set(app, "allow_gemini", True)
                    stop = self.running(app)
                    with self.failing(at), self.assertRaises(OSError):
                        self.strict(app)
                    if stop.is_file():
                        stop.unlink()
                    with mock.patch.object(activity, "drop_transcript"):
                        self.assertIn("privacy", self.strict(app))
                    own = self.settings(app)
                    self.assertEqual((own["privacy"], own["allow_gemini"]), ("strict", False))
                    self.assertEqual(self.json(app, "work", "one", "rules.json")["rules"], {"internet": "packages"})
                    self.assertNotIn("base_session", self.json(app, "work", "one", "item.json"))
                    self.assertEqual(self.json(app, "app.json").get("refresh_copy"), True if app == "yours" else None)
                    self.assertTrue(stop.is_file())
                    self.assertEqual(self.json(app, "rules.json")["history"][-1]["to"], "strict")
                    self.assertEqual(self.strict(app), [])

    def test_an_old_word_in_the_history_is_no_end(self):
        """Fix check NF6: it says strict from before the setting was changed by hand, or before the app got its entry in
        projects.toml. Whichever write fails, the app has no more than before, and the next press does the rest."""
        def by_hand(app):
            self.set(app, "privacy", "normal")

        def registered(app):
            path = self.root / "projects.toml"
            files.write_text(path, files.read_text(path) + f"[projects.{app}]\n")

        for app, how in (("here", by_hand), ("yours", by_hand), ("here", registered)):
            for at in range(1, 8):
                with self.subTest(app=app, how=how.__name__, at=at):
                    self.setUp()
                    if app == "here":
                        (self.ctx.copies / app).mkdir()
                    self.strict(app)
                    how(app)
                    record = self.root / "projects" / app / "app.json"
                    files.write_json(record, {**files.read_json(record, {}), "refresh_copy": False})
                    apps_own = {"allow_gemini": True, "internet": "open"}
                    for key, value in apps_own.items():
                        if how is registered or app == "yours":
                            apps.set_project_value(self.ctx, app, key, value)
                        else:
                            self.set(app, key, value)
                    self.work(app, "one", {"internet": "open"})
                    was, stop = rules.strict_app(self.ctx, app), self.running(app)
                    try:
                        with self.failing(at):
                            self.strict(app)
                    except OSError:
                        self.assertFalse(was and not rules.strict_app(self.ctx, app))
                        if self.settings(app).get("privacy") == "strict":
                            self.assertEqual((self.settings(app)["allow_gemini"], self.settings(app)["internet"]),
                                             (False, "packages"))
                        if stop.is_file():
                            stop.unlink()
                        self.assertIn("privacy", self.strict(app))
                    own = self.settings(app)
                    self.assertEqual((own["privacy"], own["allow_gemini"], own["internet"]), ("strict", False, "packages"))
                    self.assertEqual(self.json(app, "work", "one", "rules.json")["rules"], {"internet": "packages"})
                    self.assertNotIn("base_session", self.json(app, "work", "one", "item.json"))
                    self.assertIs(self.json(app, "app.json")["refresh_copy"], True)
                    self.assertTrue(stop.is_file())
                    self.assertEqual(self.strict(app), [])
                    said = [entry["to"] for entry in self.json(app, "rules.json")["history"] if entry["rule"] == "privacy"]
                    self.assertEqual(said[0::len(said) - 1], ["strict", "strict"])
                    self.assertEqual(said[1], "normal" if how is by_hand else None)

    def test_a_stop_that_failed_is_tried_again(self):
        """Group check M7: the history says it is done only when every run was asked to stop."""
        stop = self.running("yours")
        with mock.patch.object(runs, "stop_live", side_effect=OSError("full")), self.assertRaises(OSError):
            self.strict("yours")
        self.assertFalse(stop.is_file())
        self.assertIn("privacy", self.strict("yours"))
        self.assertTrue(stop.is_file())
        self.assertEqual(self.strict("yours"), [])

    def test_two_presses_at_once(self):
        """Group check S2: the one that waited finds nothing to change: no second action, entry or stop."""
        for app in ("here", "yours"):
            real, first = privacy.reads._lock, [True]

            def lock(ctx, name, app=app, real=real, first=first):
                if first.pop() if first else False:
                    privacy.set_switch(Context(data=ctx.data, code=ctx.code, config=ctx.config, settings={},
                                               projects=ctx.projects, clock=ctx.clock), app, "strict", True)
                    self.running(app)
                return real(ctx, name)

            with mock.patch.object(privacy.reads, "_lock", lock), \
                    mock.patch.object(journal, "action", self.unlocked(journal.action)), \
                    journal_gate.not_watched():         # the first press is made inside the second one's lock here
                self.assertEqual(self.strict(app), [], app)
            self.assertEqual(len([a for a in journal.actions(self.ctx) if a.app == app]), 1, app)
            self.assertEqual(len(timeline.read(self.ctx, app=app)), 1, app)
            self.assertFalse((self.ctx.state / "run-files" / "r1" / "stop").exists(), app)

    def unlocked(self, real):
        """The journal's own lock taken for nobody, so that one press can come between another's two looks."""
        def action(ctx, *args, **kw):
            return real(mock.Mock(wraps=ctx, data=ctx.data, state=ctx.state, clock=ctx.clock, log=ctx.log,
                                  lock=lambda *_a, **_k: contextlib.nullcontext()), *args, **kw)

        return action


class Off(Bed):
    def junction(self, link, target):
        target.mkdir()
        if os.name != "nt" or subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                                             capture_output=True).returncode:
            self.skipTest("no junctions here")

    def test_a_work_link_that_leads_nowhere_keeps_strict_on(self):
        """Group check M2: every run of the app is held while it is so (its rules can't be known), and the switch reads it
        the same way: refused, with nothing written; the link may come back and say strict."""
        for app, link in (("here", "work/far"), ("yours", "work")):
            with self.subTest(link):
                self.strict(app)
                records = self.root / "projects" / app
                if link == "work":
                    (records / "work").rename(records / "worked")
                self.junction(records / link, self.root / f"gone-{app}")
                (self.root / f"gone-{app}").rmdir()
                talk, kept = timeline.read(self.ctx, app=app), self.json(app, "rules.json")
                with self.assertRaises(rules.RuleError):
                    self.on(app, "strict", False)
                self.assertEqual(self.settings(app)["privacy"], "strict")
                self.assertEqual((timeline.read(self.ctx, app=app), self.json(app, "rules.json")), (talk, kept))
                os.rmdir(records / link)

    def test_every_place_and_the_apps_own_last(self):
        """E36, X033: privacy goes out of the works and out of a registered app's rules.json; the app's own says
        normal."""
        for app in ("here", "yours"):
            self.strict(app)
            self.work(app, "two", {"privacy": "strict", "words": ["Use tabs."]})
        path = self.root / "projects" / "yours" / "rules.json"
        kept = files.read_json(path, {})
        files.write_json(path, {**kept, "rules": {"privacy": "strict", "words": ["x"]}})
        for app in ("here", "yours"):
            self.on(app, "strict", False)
            self.assertFalse(rules.strict_app(self.ctx, app))
            self.assertEqual(self.settings(app)["privacy"], "normal")
            self.assertEqual(self.json(app, "work", "two", "rules.json")["rules"], {"words": ["Use tabs."]})
            self.assertEqual(self.json(app, "rules.json")["history"][-1]["to"], "normal")
            self.assertEqual(len(timeline.read(self.ctx, app=app)), 2)
        self.assertEqual(self.json("yours", "rules.json")["rules"], {"words": ["x"]})

    def test_strict_only_by_a_work_file(self):
        """E36: the app's own setting becomes strict first, so a failure after it leaves the app strict."""
        for app in ("here", "yours"):
            self.work(app, "one", {"privacy": "strict"})
            ask = privacy.asked(self.ctx, app, "strict", False)
            with self.failing(2), self.assertRaises(OSError):
                privacy.set_switch(self.ctx, app, "strict", False, confirmed=True, h=ask.h)
            self.assertEqual(self.settings(app)["privacy"], "strict", app)
            self.assertTrue(rules.strict_app(self.ctx, app))
            self.on(app, "strict", False)
            self.assertFalse(rules.strict_app(self.ctx, app))

    def test_a_last_write_that_fails_leaves_no_word_of_it(self):
        """E36: the app is still strict, and neither the conversation nor the history says it isn't."""
        for app in ("here", "yours"):
            self.strict(app)
            history = self.json(app, "rules.json")["history"]
            talk = timeline.read(self.ctx, app=app)
            ask = privacy.asked(self.ctx, app, "strict", False)
            real = files.write_bytes

            def write(path, data, app=app):
                if b'"normal"' in data and path.name in ("rules.json", "projects.toml") \
                        and (app == "here" or path.name == "projects.toml"):
                    raise OSError("full")
                return real(path, data)

            with mock.patch.object(files, "write_bytes", write), self.assertRaises(OSError):
                privacy.set_switch(self.ctx, app, "strict", False, confirmed=True, h=ask.h)
            self.assertTrue(rules.strict_app(self.ctx, app))
            self.assertEqual(timeline.read(self.ctx, app=app), talk, app)
            self.assertEqual(self.json(app, "rules.json")["history"], history, app)

    def test_an_unreadable_file_of_the_apps_own_holds_strict_on(self):
        """X033: a registered app's rules.json that can't be read counts as strict; nothing is loosened around it."""
        self.strict("yours")
        self.work("yours", "two", {"privacy": "strict"})
        files.write_text(self.root / "projects" / "yours" / "rules.json", "{broken")
        with self.assertRaises(rules.RuleError):
            self.on("yours", "strict", False)
        self.assertEqual(self.settings("yours")["privacy"], "strict")
        self.assertEqual(self.json("yours", "work", "two", "rules.json")["rules"], {"privacy": "strict"})

    def test_the_copy_is_marked(self):
        """X035: made again under the new rules before the next run."""
        self.strict("yours")
        path = self.root / "projects" / "yours" / "app.json"
        files.write_json(path, {k: v for k, v in files.read_json(path, {}).items() if k != "refresh_copy"})
        self.on("yours", "strict", False)
        self.assertIs(self.json("yours", "app.json")["refresh_copy"], True)


class Gemini(Bed):
    def test_on_and_off(self):
        """E36, E41: each its own key, where the app keeps them; on asks, off doesn't and stops what runs."""
        for app in ("here", "yours"):
            self.strict(app)
            for switch in ("allow_gemini", "gemini_checks"):
                with self.assertRaises(privacy.NeedsYes):
                    privacy.set_switch(self.ctx, app, switch, True)
                self.assertEqual(self.on(app, switch), [switch])
                self.assertIs(self.settings(app)[switch], True)
                stop = self.running(app, "g")
                self.assertEqual(privacy.set_switch(self.ctx, app, switch, False), [switch])
                self.assertIs(self.settings(app)[switch], False)
                self.assertTrue(stop.is_file())
                stop.unlink()
                runs.current_path(self.ctx, "main").unlink()

    def test_off_pressed_again_asks_the_run_again(self):
        """The run couldn't be asked to stop: the setting is off by then, and a second press asks it once more."""
        for switch in ("allow_gemini", "gemini_checks"):
            self.strict("yours")
            self.on("yours", switch)
            stop = self.running("yours", switch)
            with mock.patch.object(runs, "stop_live", side_effect=OSError("full")), self.assertRaises(OSError):
                privacy.set_switch(self.ctx, "yours", switch, False)
            self.assertEqual((self.settings("yours")[switch], stop.is_file()), (False, False))
            before = len(journal.actions(self.ctx))
            self.assertEqual(privacy.set_switch(self.ctx, "yours", switch, False), [])
            self.assertEqual((stop.is_file(), len(journal.actions(self.ctx))), (True, before))
            runs.current_path(self.ctx, "main").unlink()

    def test_off_stops_the_run_even_if_the_history_fails(self):
        """E36: the setting is what counts; what runs is stopped."""
        self.strict("yours")
        self.on("yours", "allow_gemini")
        stop = self.running("yours")
        with self.failing(2), self.assertRaises(OSError):
            privacy.set_switch(self.ctx, "yours", "allow_gemini", False)
        self.assertEqual((self.settings("yours")["allow_gemini"], stop.is_file()), (False, True))

    def test_on_that_fails_stays_off(self):
        """E36: the key is written last, after the history and the conversation."""
        self.strict("yours")
        for at in (1, 2):
            ask = privacy.asked(self.ctx, "yours", "allow_gemini", True)
            with self.failing(at), self.assertRaises(OSError):
                privacy.set_switch(self.ctx, "yours", "allow_gemini", True, confirmed=True, h=ask.h)
            self.assertIsNot(self.settings("yours").get("allow_gemini"), True, at)
            self.assertEqual(len(timeline.read(self.ctx, app="yours")), 1, at)

    def test_a_rule_about_the_code_keeps_the_other_family_out(self):
        """E41: only the text in projects.toml turns it on again; it isn't for the page to ask about."""
        self.strict("yours")
        self.set("yours", "gemini_checks", "Never")
        for switch in ("gemini_checks", "allow_gemini"):
            with self.assertRaises(rules.RuleError, msg=switch):
                self.on("yours", switch)
        self.assertEqual(privacy.set_switch(self.ctx, "yours", "gemini_checks", False), [])


class Going(Bed):
    def test_every_sign_of_a_run_holds_a_loosening(self):
        """E36: a current run of either lane, the pass's lock, or a reply being written; not a question it waits on."""
        self.strict("here")
        ask = privacy.asked(self.ctx, "here", "strict", False)

        def press():
            privacy.set_switch(self.ctx, "here", "strict", False, confirmed=True, h=ask.h)

        for lane in runs.LANES:
            self.running("here", lane=lane)
            with self.assertRaises(privacy.Busy, msg=lane):
                press()
            runs.current_path(self.ctx, lane).unlink()
        with state.pass_lock(self.ctx):
            state.note_task(self.ctx, "a step", app="Here")
            with self.assertRaises(privacy.Busy):
                press()
        owner = lanes.Owner(app="here")
        lanes.mark(self.ctx, owner, 1, self.ctx.clock())
        with self.assertRaises(privacy.Busy):
            press()
        lanes.release(self.ctx, owner, 1, asks="which one?", now=self.ctx.clock())
        self.assertEqual(lanes.busy(self.ctx, self.ctx.clock()), {"app:here": "asks"})
        press()
        self.assertFalse(rules.strict_app(self.ctx, "here"))

    def test_a_run_of_another_app_holds_nothing(self):
        """E36."""
        self.strict("here")
        self.running("yours")
        self.on("here", "strict", False)
        self.assertFalse(rules.strict_app(self.ctx, "here"))


class TakingBack(Bed):
    def test_a_loosening_taken_back_stops_what_runs(self):
        """E36: taking it back makes the app more private, so what started looser is stopped."""
        self.strict("here")
        self.on("here", "allow_gemini")
        stop = self.running("here")
        act = journal.actions(self.ctx)[0]
        self.assertFalse(act.loosens_back)
        journal.take_back(self.ctx, act.id)
        self.assertIsNot(self.settings("here").get("allow_gemini"), True)
        self.assertTrue(stop.is_file())

    def test_a_run_that_cant_be_asked_to_stop_is_told(self):
        """E36: the setting is back, and the user hears that the run goes on."""
        self.strict("here")
        self.on("here", "allow_gemini")
        act = journal.actions(self.ctx)[0]
        with mock.patch.object(runs, "stop_live", side_effect=OSError("full")), \
                self.assertRaises(journal.JournalError):
            journal.take_back(self.ctx, act.id)
        self.assertIsNot(self.settings("here").get("allow_gemini"), True)

    def test_a_tightening_is_not_taken_back(self):
        """E36: every one of them, with the sentence that says where to go."""
        self.strict("here")
        self.on("here", "allow_gemini")
        privacy.set_switch(self.ctx, "here", "allow_gemini", False)
        act = journal.actions(self.ctx)[0]
        self.assertEqual(journal.can_take_back(self.ctx, act.id), (False, journal.ASK_AGAIN))


@unittest.skipUnless(support.git("--version"), "no git")
class History(Bed):
    def test_a_switch_is_committed(self):
        """E36: the rules' change is in the projects' own history."""
        repo = self.root / "projects"
        for args in (["init", "-q"], ["config", "user.email", "test@localhost"], ["config", "user.name", "test"],
                     ["config", "commit.gpgsign", "false"]):
            support.git(*args, cwd=repo)
        self.strict("here")
        found = support.git("show", "--name-only", "--format=%s", "HEAD", cwd=repo).stdout
        self.assertIn("here/rules.json", found)
        self.assertIn("here/timeline.jsonl", found)


class Items(Bed):
    def test_a_shared_start_saved_after_the_first_look(self):
        """X054: it was looked for before the app was strict; it is looked for again after that."""
        folder = self.root / "projects" / "here" / "work" / "one"
        files.write_json(folder / "item.json", {"id": "one", "app": "here"})
        real = privacy._set

        def then_saved(ctx, *args, **kw):
            real(ctx, *args, **kw)
            work_store.update_item(ctx, "here", "one", {"base_session": {"id": "s"}})

        with mock.patch.object(privacy, "_set", then_saved), \
                mock.patch.object(privacy.activity, "drop_transcript") as dropped:
            self.strict("here")
        self.assertNotIn("base_session", work_store.load_item(folder))
        self.assertEqual(dropped.call_args.args[1], "s")

    def test_an_item_that_cant_be_read_is_left(self):
        """X054: the switch goes on."""
        files.write_text(self.root / "projects" / "here" / "work" / "one" / "item.json", "{broken")
        self.strict("here")
        self.assertEqual(self.settings("here")["privacy"], "strict")
        self.assertIsNone(work_store.load_item(self.root / "projects" / "here" / "work" / "one"))


if __name__ == "__main__":
    unittest.main()
