"""What the runs may do (step 38, flows\\rules.py): the layers, the limits, the changes, the rules in words and the
prompts. The cases are v1's runner\\tests\\test_rules.py and test_commands.py; where the G5 brief changes one, a
comment says so. Every name here is made up.
"""
from __future__ import annotations

import support  # noqa: F401

import logging
import shutil
import threading
import unittest
from pathlib import Path
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import bases, phases, queue
from thinkerer.engine.decide import Task
from thinkerer.flows import rules
from thinkerer.store import apps, files

TOOL = {"sampletool": {"label": "Sample Tool", "sites": ["sample.example.org", "*.sample.example.org"],
                       "about": "a made-up tool", "use": "Sample Tool for Linux, run as `sampletool -batch`."}}
HOSTS = ["files.pythonhosted.org", "pypi.org", "registry.npmjs.org"]
# a file of the user's: a BOM, CRLF line ends, comments and keys that are only theirs
TOML = ("\ufeff# my projects\r\n[projects.yours]\r\npath = '{folder}'   # my folder\r\nmy_own = 'keep me'\r\n"
        "extra_deny = []\r\n\r\n# the other one\r\n[projects.other]\r\nsites = [\r\n  \"old.example.org\",\r\n]\r\n")


class Bed(unittest.TestCase):
    """"here" is built here (no folder, no entry); "yours" is registered in projects.toml with a folder."""

    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        (self.root / "ideas").mkdir()
        apps.save_app(self.ctx, {"name": "here", "title": "Here", "kind": "built_here"})
        self.folder = self.root / "folders" / "yours"
        self.folder.mkdir(parents=True)
        apps.save_app(self.ctx, {"name": "yours", "title": "Yours", "kind": "your_folder", "folder": str(self.folder)})
        self.toml(TOML.format(folder=self.folder))

    @property
    def projects_toml(self) -> Path:
        return self.root / "projects.toml"

    def toml(self, text: str) -> None:
        self.projects_toml.write_bytes(text.encode("utf-8"))
        self.ctx.projects = apps.read_projects(self.ctx)

    def keys(self, **lines: str) -> None:
        """Lines added to [projects.yours], each value as TOML writes it."""
        rows = "".join(f"{key} = {value}\r\n" for key, value in lines.items())
        self.toml(TOML.format(folder=self.folder).replace("extra_deny = []\r\n", rows, 1))

    def work(self, app: str, name: str = "one", **own: object) -> Path:
        path = self.root / "projects" / app / "work" / name
        path.mkdir(parents=True, exist_ok=True)
        files.write_json(path / "item.json", {"id": name, "app": app})
        if own:
            files.write_json(path / "rules.json", {"rules": own, "history": []})
        return path

    def own(self, app: str, **kept: object) -> Path:
        path = self.root / "projects" / app / "rules.json"
        files.write_json(path, {"rules": kept, "history": []})
        return path

    def eff(self, app: str = "here", work: str | None = None) -> rules.Effective:
        return rules.effective(self.ctx, app, work)

    def values(self, app: str = "here", work: str | None = None) -> dict:
        return self.eff(app, work).values

    def everything(self) -> dict[str, bytes]:
        """Every file of the data root but the locks."""
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in sorted(self.root.rglob("*"))
                if p.is_file() and "locks" not in p.parts}


class Layers(Bed):
    def test_the_defaults(self):
        """X001, E58: commands on, no sites, tools or files; the internet is the package hosts (v1: open)."""
        eff = self.eff()
        self.assertEqual(eff.values, {"commands": True, "internet": "packages", "sites": [], "tools": [],
                                      "never_read": [], "privacy": "normal", "words": []})
        self.assertEqual(eff.values, rules.DEFAULTS)
        self.assertEqual(set(eff.source.values()), {"default"})
        self.assertEqual((eff.notes, eff.strict, rules.deny_rules(eff)), ([], False, []))
        self.assertEqual(rules.network(eff), {"allowedDomains": HOSTS, "strictAllowlist": True})
        eff.values["sites"].append("x.example.org")                      # a caller can't change the defaults
        self.assertEqual(self.values()["sites"], [])

    def test_a_strict_app_gets_package_downloads(self):
        """X002: no note when nobody asked for open. v1 took "open" away here and said source "privacy"; the default is
        packages now, so nothing is clamped."""
        self.keys(privacy='"strict"')
        eff = self.eff("yours")
        self.assertEqual((eff.values["privacy"], eff.values["internet"], eff.strict), ("strict", "packages", True))
        self.assertEqual((eff.source["privacy"], eff.source["internet"]), ("app", "default"))
        self.assertEqual(eff.notes, [])
        self.assertEqual(rules.network(eff), {"allowedDomains": HOSTS, "strictAllowlist": True})

    def test_the_apps_layer_reads_only_valid_keys(self):
        """X003, X004: sites lowercased and bad ones dropped, other keys ignored, unknown tools dropped. A privacy word
        nobody knows is strict now (v1 ignored it)."""
        with mock.patch.dict(rules.TOOLS, TOOL):
            settings = {"path": "x", "commands": False, "internet": "none",
                        "sites": ["Data.Example.org", "not a site", "a.org\n"], "tools": ["sampletool", "photoshop"],
                        "privacy": "loose", "extra_deny": ["Read(x)"], "never_read": ["x"], "words": ["x"]}
            self.assertEqual(rules.project_layer(settings), {
                "privacy": "strict", "commands": False, "internet": "none", "sites": ["data.example.org"],
                "tools": ["sampletool", "photoshop"]})
            self.keys(commands="false", internet='"none"', sites='["Data.Example.org", "not a site"]',
                      tools='["sampletool", "photoshop"]', never_read='["x.txt"]', words='["x"]')
            eff = self.eff("yours")
            self.assertEqual((eff.values["commands"], eff.values["tools"], eff.values["sites"]),
                             (False, ["sampletool"], ["data.example.org"]))
            self.assertEqual((eff.values["never_read"], eff.values["words"], eff.source["sites"]), ([], [], "app"))
            self.assertEqual(rules.network(eff)["allowedDomains"],
                             sorted(["data.example.org", *TOOL["sampletool"]["sites"]]))

    def test_the_work_wins_over_the_app(self):
        """X005: each rule says where its value came from and when it was last changed."""
        self.own("here", internet="none", sites=["a.org"])
        path = self.work("here", internet="packages", sites=["b.org"]) / "rules.json"
        files.write_json(path, {"rules": {"internet": "packages", "sites": ["b.org"]},
                                "history": [{"at": 5, "rule": "sites"}, "junk", {"rule": "nothing", "at": 9}]})
        eff = self.eff("here", "one")
        self.assertEqual((eff.values["internet"], eff.values["sites"]), ("packages", ["b.org"]))
        self.assertEqual((eff.source["internet"], eff.source["sites"], eff.changed), ("work", "work", {"sites": 5}))
        self.assertEqual((self.values()["internet"], self.eff().source["internet"]), ("none", "app"))
        self.work("here", "two")                                          # no rules.json: the app's rules
        self.assertEqual(self.values("here", "two"), self.values())

    def test_a_value_of_the_wrong_shape_is_ignored_and_said(self):
        """X003: a hand-edited file may hold anything; the layer below holds, and a note says so."""
        self.own("here", internet="everything", commands="yes", sites="a.org", tools="x", words="Always.")
        self.work("here", internet=["open"], commands=0, sites="a.org", tools=[1], words=[5, "## A", "a\nb", "{{x}}", " "])
        for work in (None, "one"):
            with self.subTest(work=work):
                eff = self.eff("here", work)
                self.assertEqual(eff.values, rules.DEFAULTS)
                self.assertEqual(set(eff.source.values()), {"default"})
                self.assertTrue(eff.notes)
        self.work("here", "two", sites=["a.org", "*"], internet="none")      # a list with one that is no site name
        self.assertEqual((self.values("here", "two")["sites"], self.values("here", "two")["internet"]), ([], "none"))
        self.keys(commands='"yes"', internet='"non"')
        eff = self.eff("yours")
        self.assertEqual((eff.values["commands"], eff.values["internet"]), (True, "packages"))
        self.assertEqual(len(eff.notes), 2)

    def test_what_is_never_read_and_said_only_adds_up(self):
        """X005: a work can't take away from the app, not with an empty list either."""
        self.own("here", never_read=["*.csv", "data/"], words=["One.", "Two."])
        self.work("here", never_read=["notes/", "data/"], words=["Three.", "One."])
        self.work("here", "two", never_read=[], words=[])
        eff = self.eff("here", "one")
        self.assertEqual(eff.values["never_read"], ["*.csv", "data/", "notes/"])
        self.assertEqual(eff.values["words"], ["One.", "Two.", "Three."])
        self.assertEqual((eff.source["never_read"], eff.source["words"]), ("work", "work"))
        two = self.eff("here", "two")
        self.assertEqual((two.values["never_read"], two.values["words"]), (["*.csv", "data/"], ["One.", "Two."]))
        self.assertEqual((two.source["never_read"], two.source["words"]), ("app", "app"))

    def test_a_key_in_the_wrong_place_is_ignored(self):
        """X003: an app with an entry has its switches there; in its rules.json only the words, files never read and a
        strict privacy count."""
        self.own("yours", internet="none", commands=False, sites=["a.org"], allow_gemini=True, words=["One."])
        eff = self.eff("yours")
        self.assertEqual((eff.values["internet"], eff.values["commands"], eff.values["sites"]), ("packages", True, []))
        self.assertEqual(eff.values["words"], ["One."])
        self.assertNotIn("allow_gemini", apps.settings_of(self.ctx, "yours"))
        self.own("yours", privacy="strict")
        self.assertEqual((self.eff("yours").values["privacy"], rules.strict_app(self.ctx, "yours")), ("strict", True))


class Plain(Bed):
    """A value written by hand that plainly says what it means is read as that (v1 ignored it)."""

    def places(self, **texts):
        """The same hand-written values in projects.toml, in an app's rules.json and in a work's: (app, work, source)."""
        self.keys(**{k: str(v).lower() if isinstance(v, bool) else f'"{v}"' for k, v in texts.items()})
        self.own("here", **texts)
        yield "yours", None, "app"
        yield "here", None, "app"
        self.own("here")
        self.work("here", **texts)
        yield "here", "one", "work"

    def test_a_no_is_a_no_for_commands_and_the_internet(self):
        """X003: a hand-written "off" is off wherever it stands, without a note."""
        for commands, internet in (("off", False), ("No", "off"), ("FALSE", "No"), ("none", "false"), ("oFf", "NONE")):
            for app, work, source in self.places(commands=commands, internet=internet):
                with self.subTest(commands=commands, app=app, work=work):
                    eff = self.eff(app, work)
                    self.assertEqual((eff.values["commands"], eff.values["internet"], eff.notes), (False, "none", []))
                    self.assertEqual((eff.source["commands"], eff.source["internet"]), (source, source))
                    self.assertEqual(rules.network(eff)["allowedDomains"], [])

    def test_a_yes_and_the_three_words_count_in_any_case(self):
        """X012: "on" and "true" are on; "Open" and "PACKAGES" are the words they spell; under strict still no open."""
        self.own("here", commands=False, internet="none")
        for commands, internet in (("on", "Open"), ("TRUE", "PACKAGES")):
            self.work("here", commands=commands, internet=internet)
            with self.subTest(commands):
                eff = self.eff("here", "one")
                self.assertEqual((eff.values["commands"], eff.values["internet"], eff.notes), (True, internet.lower(), []))
        self.keys(commands='"On"', internet='"OPEN"')
        self.assertEqual((self.values("yours")["commands"], self.values("yours")["internet"]), (True, "open"))
        self.keys(privacy='"strict"', internet='"OPEN"')
        self.assertEqual(self.values("yours")["internet"], "packages")
        self.assertNotIn("*", rules.network(self.eff("yours"))["allowedDomains"])

    def test_every_other_wrong_shape_is_still_ignored(self):
        """X003: only a plain yes or no is read; the rest stays as it was, with its note."""
        for commands, internet in (("yes", True), (0, 0), (1, "non"), ("", ""), (" off", "on"), (["off"], ["off"])):
            self.work("here", commands=commands, internet=internet)
            with self.subTest(commands=commands, internet=internet):
                eff = self.eff("here", "one")
                self.assertEqual((eff.values["commands"], eff.values["internet"]), (True, "packages"))
                self.assertEqual(len(eff.notes), 2)

    def test_a_repeated_change_and_a_reset_see_it_as_set(self):
        """X019, X021: saying again what a hand wrote writes nothing, and it can be taken out."""
        self.keys(commands='"off"', internet="false")
        for app, work, _source in [("yours", None, ""), ("here", None, ""), ("here", "one", "")]:
            if work:
                self.own("here")
                self.work("here", commands="No", internet="OFF")
            elif app == "here":
                self.own("here", commands="false", internet=False)
            with self.subTest(app=app, work=work):
                before = self.everything()
                self.assertFalse(rules.change(self.ctx, app, "commands", "off", work=work))
                self.assertFalse(rules.change(self.ctx, app, "internet", "none", work=work))
                self.assertEqual(self.everything(), before)
                for kind, was in (("commands", False), ("internet", "none")):
                    self.assertTrue(rules.reset(self.ctx, app, kind, work=work))
                    path = self.root / "projects" / app / (f"work/{work}/rules.json" if work else "rules.json")
                    last = files.read_json(path, {})["history"][-1]
                    self.assertEqual((last["rule"], last["from"], last["to"]), (kind, was, None))
                self.assertEqual((self.values(app, work)["commands"], self.values(app, work)["internet"]),
                                 (True, "packages"))

    def test_a_change_to_the_other_value_stores_the_clean_form(self):
        """X018."""
        self.keys(commands='"off"')
        self.assertTrue(rules.change(self.ctx, "yours", "commands", "on"))
        self.assertIs(self.ctx.projects["yours"]["commands"], True)
        self.assertEqual(files.read_json(self.root / "projects/yours/rules.json", {})["history"][-1]["from"], False)

    def test_making_it_strict_closes_an_open_internet_however_it_is_written(self):
        """X022."""
        self.keys(internet='"Open"')
        path = self.work("here", internet="OPEN") / "rules.json"
        rules.change(self.ctx, "yours", "privacy", "strict")
        rules.change(self.ctx, "here", "privacy", "strict", work="one")
        self.assertEqual(self.ctx.projects["yours"]["internet"], "packages")
        self.assertEqual(files.read_json(path, {})["rules"]["internet"], "packages")


class Strict(Bed):
    def test_strict_beats_every_looser_setting(self):
        """X006, X007: wherever it stands, no other layer makes the app less private, and there is no open internet."""
        def app_toml():
            self.keys(privacy='"strict"', internet='"open"')

        def app_rules():
            self.keys(privacy='"normal"', internet='"open"')
            self.own("yours", privacy="strict")

        def another_work():
            self.keys(privacy='"normal"', internet='"open"')
            self.work("yours", "old", privacy="strict")

        for place in (app_toml, app_rules, another_work):
            with self.subTest(place.__name__):
                for path in (self.root / "projects" / "yours" / "work", self.root / "projects" / "yours" / "rules.json"):
                    shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)
                place()
                self.work("yours", "new", privacy="normal", internet="open")
                for work in (None, "new"):
                    eff = self.eff("yours", work)
                    self.assertEqual((eff.values["privacy"], eff.values["internet"]), ("strict", "packages"))
                    self.assertEqual((eff.strict, rules.strict_app(self.ctx, "yours")), (True, True))
                    self.assertTrue(eff.notes)
                    self.assertNotIn("*", rules.network(eff)["allowedDomains"])
                    for kind, value in (("privacy", "normal"), ("internet", "open")):
                        with self.assertRaises(rules.RuleError):
                            rules.validate(kind, value, eff)

    def test_an_open_internet_under_strict_opens_nothing(self):
        """X007: the last thing before the sandbox clamps too, whatever made the rules it is given."""
        eff = self.eff()
        eff.values.update(privacy="strict", internet="open")
        self.assertEqual(rules.network(eff), {"allowedDomains": HOSTS, "strictAllowlist": True})

    def test_a_privacy_word_nobody_knows(self):
        """X016: in projects.toml it is strict and the runs go on; only "normal", in any case, is normal."""
        for said, strict in (('"strcit"', True), ('""', True), ("7", True), ('" normal"', True), ('"STRICT"', True),
                             ('"Normal"', False), ('"normal"', False)):
            with self.subTest(said):
                self.keys(privacy=said)
                self.assertEqual(rules.strict_app(self.ctx, "yours"), strict)
                self.assertEqual(self.values("yours")["privacy"], "strict" if strict else "normal")
                self.assertEqual(rules.data_rules(self.ctx, "yours")[0], strict)

    def test_an_unknown_privacy_word_in_a_rules_file_stops_the_runs(self):
        """X016: in a rules.json nothing starts, and the app counts as strict."""
        for path in (self.own("here"), self.work("here") / "rules.json", self.root / "projects" / "yours" / "rules.json"):
            app = "yours" if "yours" in path.parts else "here"
            files.write_json(path, {"rules": {"privacy": "strcit"}})
            with self.subTest(path.parent.name):
                for look in (self.eff, lambda a: rules.data_rules(self.ctx, a), lambda a: rules.reply_reads(self.ctx, a)):
                    with self.assertRaises(rules.RulesUnreadable):
                        look(app)
                self.assertTrue(rules.strict_app(self.ctx, app))
            path.unlink()
        self.own("here", privacy="NORMAL")
        self.work("here", privacy="Strict")
        self.assertTrue(rules.strict_app(self.ctx, "here"))


class Broken(Bed):
    BAD = ("", "{", "[]", "null", '{"rules": []}', '{"rules": {"privacy": 7}}', '{"rules": {"never_read": "x"}}',
           '{"rules": {"never_read": [1]}}', '{"rules": {"sites": [}}', b"\xff\xfe")

    def stops(self, app: str, work: str | None = None) -> None:
        with self.assertRaises(rules.RulesUnreadable):
            self.eff(app, work)
        self.assertTrue(rules.strict_app(self.ctx, app))
        before = self.everything()
        for act in (lambda: rules.change(self.ctx, app, "internet", "none", work=work),
                    lambda: rules.change(self.ctx, app, "words", ["One."]),
                    lambda: rules.reset(self.ctx, app, "internet")):
            with self.assertRaises(rules.RulesUnreadable):
                act()
        self.assertEqual(self.everything(), before)                     # and nothing was written over it

    def test_a_broken_rules_file(self):
        """X003: v1 read it as no changes, which would drop a strict rule; here nothing of the app runs or changes."""
        for app in ("here", "yours"):
            work = self.work(app) / "rules.json"
            other = self.work(app, "another") / "rules.json"
            for where in (self.root / "projects" / app / "rules.json", work, other):
                for text in self.BAD:
                    where.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
                    with self.subTest(app=app, where=where.parent.name, text=text):
                        self.stops(app, "one")
                    where.unlink()
                where.mkdir()
                with self.subTest(app=app, where=where.parent.name, text="a folder"):
                    self.stops(app, "one")
                where.rmdir()
            self.assertFalse(rules.strict_app(self.ctx, app))

    def test_a_broken_projects_toml(self):
        """X003: then nobody knows which apps are strict or what an app may do."""
        for text in ("[projects.yours\n", "projects = 5\n", "[projects]\nyours = 5\n", b"\xff"):
            self.projects_toml.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
            with self.subTest(text=text):
                self.stops("yours")

    def test_projects_toml_that_breaks_while_it_is_read(self):
        """X003: an app whose entry couldn't be read must not seem to have none: a change would go where nobody looks."""
        real = apps.read_projects

        def broken(ctx):
            self.projects_toml.write_text("[projects.yours\n", encoding="utf-8")
            return real(ctx)

        with mock.patch.object(apps, "read_projects", broken), self.assertRaises(rules.RulesUnreadable):
            rules.change(self.ctx, "yours", "internet", "none")
        self.assertFalse((self.root / "projects" / "yours" / "rules.json").exists())

    def test_a_projects_folder_that_cant_be_read(self):
        """X008: what its own files deny isn't known, so no run gets rules; a tightening is still written."""
        self.folder.rmdir()
        with self.assertRaises(rules.RulesUnreadable):
            self.eff("yours")
        self.assertTrue(rules.change(self.ctx, "yours", "internet", "none"))
        self.assertTrue(rules.change(self.ctx, "yours", "privacy", "strict"))
        self.assertTrue(rules.strict_app(self.ctx, "yours"))

    def test_a_work_that_isnt_there(self):
        """X005: a misspelled work would silently get the app's looser rules."""
        for work in ("nothing", "..", "a/b", ""):
            with self.subTest(work=work):
                with self.assertRaises(rules.RulesUnreadable):
                    self.eff("here", work)
                before = self.everything()
                with self.assertRaises(rules.RulesUnreadable):
                    rules.change(self.ctx, "here", "commands", "off", work=work)
                self.assertEqual(self.everything(), before)

    def test_a_file_saved_with_a_bom(self):
        """X003: an editor's BOM doesn't empty an app's rules."""
        for app, path in (("here", self.root / "projects" / "here" / "rules.json"),):
            path.write_text('{"rules": {"internet": "none", "allow_gemini": true}}', encoding="utf-8-sig")
            self.assertEqual(self.values(app)["internet"], "none")
            self.assertIs(apps.settings_of(self.ctx, app)["allow_gemini"], True)
            self.assertTrue(rules.change(self.ctx, app, "commands", "off"))
            self.assertEqual((self.values(app)["internet"], self.values(app)["commands"]), ("none", False))

    def test_a_file_replaced_while_it_is_read(self):
        """X003: Windows refuses a read for an instant while a file is replaced; an app's entry mustn't seem gone."""
        real, refused = Path.read_bytes, []

        def once(path):
            if path.name in ("projects.toml", "rules.json") and path not in refused:
                refused.append(path)
                raise PermissionError("busy")
            return real(path)

        self.keys(internet='"none"')
        self.own("yours", words=["One."])
        with mock.patch.object(Path, "read_bytes", once):
            self.assertIsNone(apps.projects_problem(self.ctx))
            refused.clear()
            self.assertEqual(apps.read_projects(self.ctx)["yours"]["internet"], "none")
            refused.clear()
            eff = self.eff("yours")
        self.assertEqual((eff.values["internet"], eff.values["words"]), ("none", ["One."]))


class Deny(Bed):
    def test_the_projects_deny_rules_cant_be_removed(self):
        """X008: the project's own rules stay whatever a layer says about files never read."""
        self.keys(extra_deny='["Read(**/*.mat)"]')
        self.work("yours", never_read=[])
        self.assertEqual(rules.deny_rules(self.eff("yours", "one")), ["Read(**/*.mat)"])
        self.work("yours", never_read=["*.csv", "!keep", "!a/b"])
        self.assertEqual(rules.deny_rules(self.eff("yours", "one")),
                         ["Read(**/*.mat)", "Read(**/*.csv)", "Read(**/!keep)"])          # no rule that takes away
        self.assertIn("deny rule", rules.describe("never_read", self.eff("yours", "one")))

    def test_a_run_with_commands_cant_publish(self):
        """X009."""
        eff = self.eff()
        self.assertEqual(rules.deny_rules(eff, commands=True), list(rules.PUBLISH_DENY))
        self.assertIn("Bash(git push *)", rules.PUBLISH_DENY)
        self.assertIn("Bash(npm publish *)", rules.PUBLISH_DENY)
        self.assertEqual(rules.deny_rules(eff, commands=False), [])

    def test_the_fixed_limits_are_listed(self):
        """X010."""
        text = " ".join(rules.FIXED)
        for words in ("own folder", "Windows programs", "runner's files", "publish", "less private"):
            self.assertIn(words, text)

    def test_an_apps_own_never_read_holds_for_replies_and_the_copy_check(self):
        """X015: what the whole app never reads is denied to a reply and counts as data."""
        self.own("here", never_read=["secret/", "*.csv"])
        (self.root / "copies" / "here").mkdir(parents=True)
        given, deny = rules.reply_reads(self.ctx, "here")
        records, copy = (rules.claude.rule_path(self.root / part / "here") for part in ("projects", "copies"))
        for rule in ("Read(secret/**)", "Read(**/*.csv)", f"Read({records}/**/*.csv)", f"Read({copy}/**/secret/**)",
                     f"Read({records}/work/*/repo/**/*.csv)"):
            self.assertIn(rule, deny)
        patterns = rules.data_rules(self.ctx, "here")[1]
        self.assertTrue(rules.is_data("a/b.csv", patterns))
        self.assertTrue(rules.is_data("src/secret/k", patterns))
        self.assertFalse(rules.is_data("src/main.py", patterns))


class Network(Bed):
    def test_each_internet_choice(self):
        """R001."""
        def net(extra=(), **own):
            self.work("here", "net", **own)
            return rules.network(self.eff("here", "net"), extra)

        allow = lambda *hosts: {"allowedDomains": sorted(hosts), "strictAllowlist": True}
        self.assertEqual(net(internet="open", sites=["a.org"]), {"allowedDomains": ["*"]})
        self.assertEqual(net(internet="packages", sites=["a.org"]), allow(*HOSTS, "a.org"))
        self.assertEqual(net(internet="none", sites=["a.org"]), allow("a.org"))
        self.assertEqual(net(internet="none", sites=[]), allow())
        with mock.patch.dict(rules.TOOLS, TOOL):
            self.assertEqual(net(internet="none", tools=["sampletool"]), allow(*TOOL["sampletool"]["sites"]))

    def test_the_hosts_of_what_it_becomes(self):
        """E58: added to the package hosts only, and never a way to open everything."""
        eff = self.eff()
        extra = ["dl.google.com", "localhost", "*", "*.*", "a b", "", "*.plugins.example.org"]
        self.assertEqual(rules.network(eff, extra)["allowedDomains"],
                         sorted([*HOSTS, "dl.google.com", "localhost", "*.plugins.example.org"]))
        eff.values["internet"] = "none"
        self.assertEqual(rules.network(eff, extra)["allowedDomains"], [])


class Validate(Bed):
    def check(self, kind, value, app="here", work=None):
        return rules.validate(kind, value, self.eff(app, work))

    def refused(self, kind, *values, app="here", work=None):
        for value in values:
            with self.subTest(kind=kind, value=str(value)[:30]), self.assertRaises(rules.RuleError):
                self.check(kind, value, app, work)

    def test_commands(self):
        """X011."""
        self.assertIs(self.check("commands", "on"), True)
        self.assertIs(self.check("commands", "off"), False)
        self.assertIs(self.check("commands", False), False)
        self.refused("commands", "maybe", 1, 0, None, ["on"])

    def test_internet(self):
        """X012."""
        for value in rules.INTERNET:
            self.assertEqual(self.check("internet", value), value)
        self.refused("internet", "some", None, ["open"])

    def test_sites(self):
        """X013."""
        self.assertEqual(self.check("sites", "PyPI.org\n*.example.com, data.gov.uk pypi.org"),
                         ["pypi.org", "*.example.com", "data.gov.uk"])
        self.assertEqual(self.check("sites", ""), [])
        self.assertEqual(self.check("sites", ["A.org "]), ["a.org"])
        self.refused("sites", "*", "http://x.org", "x.org/path", "localhost", "x..org", "*.*.org", "a.org:443", "1.2.3.4",
                     " ".join(f"s{n}.org" for n in range(rules.MAX_SITES + 1)), None, 5, [5])

    def test_tools(self):
        """X014."""
        with mock.patch.dict(rules.TOOLS, TOOL):
            self.assertEqual(self.check("tools", ["sampletool", "sampletool"]), ["sampletool"])
            self.assertEqual(self.check("tools", []), [])
            self.refused("tools", ["excel"], None, 5)
        with self.assertRaisesRegex(rules.RuleError, "No extra tools are installed"):
            self.check("tools", ["sampletool"])

    def test_files_never_read(self):
        """X015. For a whole app only without a folder: with one, v1's words."""
        self.assertEqual(self.check("never_read", "*.csv\r\n data/ \n\nnotes\\plan.txt"),
                         ["*.csv", "data/", "notes\\plan.txt"])
        self.refused("never_read", "../outside", "~/.ssh", "//c/elsewhere", "a;rm -rf", "x" * 201, "!a",
                     "\n".join(f"f{n}" for n in range(rules.MAX_PATTERNS + 1)), None, [5], ["a\nb"])
        with self.assertRaisesRegex(rules.RuleError, "settings.json"):
            self.check("never_read", ["*.csv"], app="yours")
        self.work("yours")
        self.assertEqual(self.check("never_read", ["*.csv"], app="yours", work="one"), ["*.csv"])

    def test_privacy_and_unknown_rules(self):
        """X016. A strict app goes back to normal by the switch on About only (v1 let the rules form do it)."""
        self.assertEqual(self.check("privacy", "strict"), "strict")
        self.assertEqual(self.check("privacy", "normal"), "normal")
        self.refused("privacy", "secret", None)
        self.refused("color", "blue")
        self.own("here", privacy="strict")
        with self.assertRaisesRegex(rules.RuleError, "^Only the Strict switch on About makes an app less private.$"):
            self.check("privacy", "normal")

    def test_rules_in_words(self):
        """E31: one line, 300 characters, 30 of them, the same one once."""
        self.assertEqual(self.check("words", ["  Never delete a file. ", "Never delete a file.", "Ask: a\ttab."]),
                         ["Never delete a file.", "Ask: a tab."])
        self.assertEqual(self.check("words", "One.\n\nTwo.\n"), ["One.", "Two."])
        self.assertEqual(self.check("words", []), [])
        self.assertEqual(len(self.check("words", [f"rule {n}" for n in range(30)])), 30)
        self.assertEqual(self.check("words", ["x" * 300]), ["x" * 300])
        self.refused("words", ["x" * 301], ["a\nb"], ["a\rb"], ["a\u2028b"], ["a\x00"], ["a\ud800"], ["## Rules"],
                     ["  # x"], ["{{rules}}"], [""], ["  "], [5], None, 5, [f"rule {n}" for n in range(31)])


class Change(Bed):
    def history(self, path: Path) -> list:
        return files.read_json(path, {}).get("history")

    def test_a_change_is_saved_with_its_history(self):
        """X018: in the work's rules.json, or the app's; the same value again writes nothing."""
        path = self.work("here") / "rules.json"
        self.assertTrue(rules.change(self.ctx, "here", "internet", "none", work="one"))
        self.assertTrue(rules.change(self.ctx, "here", "sites", "a.org", work="one", by="conversation"))
        before = self.everything()
        self.assertFalse(rules.change(self.ctx, "here", "internet", "none", work="one"))
        self.assertEqual(self.everything(), before)
        self.assertEqual(files.read_json(path, {})["rules"], {"internet": "none", "sites": ["a.org"]})
        self.assertEqual(self.history(path), [
            {"at": support.NOW, "rule": "internet", "from": "packages", "to": "none", "by": "page"},
            {"at": support.NOW, "rule": "sites", "from": [], "to": ["a.org"], "by": "conversation"}])
        self.assertFalse((self.root / "projects" / "here" / "rules.json").exists())

    def test_what_the_app_already_says_is_still_kept_as_the_works_own(self):
        """X019: once; so that a later change of the app doesn't move this work."""
        self.own("here", internet="none")
        self.work("here")
        self.assertTrue(rules.change(self.ctx, "here", "internet", "none", work="one"))
        self.assertFalse(rules.change(self.ctx, "here", "internet", "none", work="one"))
        rules.change(self.ctx, "here", "internet", "open")
        self.assertEqual(self.values("here", "one")["internet"], "none")

    def test_a_refused_change_writes_nothing(self):
        """X020."""
        self.work("here")
        self.work("yours")
        self.keys(privacy='"strict"')
        self.own("here", privacy="strict")
        before = self.everything()
        for app, kind, value, work in (("yours", "internet", "open", None), ("yours", "privacy", "normal", None),
                                       ("yours", "never_read", ["*.csv"], None), ("yours", "words", ["a\nb"], None),
                                       ("here", "internet", "open", "one"), ("here", "sites", ["*"], None),
                                       ("here", "color", "blue", None), ("nothing", "commands", "off", None),
                                       ("..", "commands", "off", None), ("a/b", "commands", "off", None)):
            with self.subTest(app=app, kind=kind), self.assertRaises((rules.RuleError, rules.RulesUnreadable)):
                rules.change(self.ctx, app, kind, value, work=work)
        with self.assertRaises(rules.RuleError):
            rules.reset(self.ctx, "here", "color")
        self.assertEqual(self.everything(), before)

    def test_an_app_that_isnt_there_gets_no_folder(self):
        """X020: a slip in a name must not make an app."""
        with self.assertRaises(rules.RuleError):
            rules.change(self.ctx, "heer", "commands", "off")
        self.assertFalse((self.root / "projects" / "heer").exists())

    def test_reset_goes_back(self):
        """X021: to the app's setting or the default, with a history entry to nothing."""
        self.own("here", internet="none")
        path = self.work("here") / "rules.json"
        rules.change(self.ctx, "here", "internet", "open", work="one")
        before = self.everything()
        self.assertFalse(rules.reset(self.ctx, "here", "sites", work="one"))          # never changed
        self.assertEqual(self.everything(), before)
        self.assertTrue(rules.reset(self.ctx, "here", "internet", work="one", by="conversation"))
        self.assertEqual((self.values("here", "one")["internet"], self.eff("here", "one").source["internet"]),
                         ("none", "app"))
        self.assertEqual(self.history(path)[-1], {"at": support.NOW, "rule": "internet", "from": "open", "to": None,
                                                  "by": "conversation"})
        self.assertTrue(rules.reset(self.ctx, "here", "internet"))
        self.assertEqual(self.values()["internet"], "packages")

    def test_reset_never_lifts_a_strict_privacy(self):
        """X021, X006: not of the app's entry, its rules.json or a work's; an own "normal" may go."""
        refused = "^Only the Strict switch on About makes an app less private.$"
        self.work("here", privacy="strict")
        self.work("here", "two", privacy="normal")
        self.own("here", privacy="strict")
        for said in ('"strict"', '"strcit"'):
            self.keys(privacy=said)
            before = self.everything()
            for app, work in (("yours", None), ("here", None), ("here", "one")):
                with self.subTest(app=app, work=work), self.assertRaisesRegex(rules.RuleError, refused):
                    rules.reset(self.ctx, app, "privacy", work=work)
            self.assertEqual(self.everything(), before)
        self.assertTrue(rules.reset(self.ctx, "here", "privacy", work="two"))
        self.assertTrue(rules.strict_app(self.ctx, "here"))

    def test_making_an_app_strict_takes_its_open_internet_away(self):
        """X022: in the work, in the app's rules.json and in projects.toml."""
        work = self.work("here")
        rules.change(self.ctx, "here", "internet", "open", work="one")
        rules.change(self.ctx, "here", "privacy", "strict", work="one")
        self.assertEqual(files.read_json(work / "rules.json", {})["rules"], {"internet": "packages", "privacy": "strict"})
        shutil.rmtree(work)                                            # it made the whole app strict
        for app in ("here", "yours"):
            with self.subTest(app):
                rules.change(self.ctx, app, "internet", "open")
                self.assertTrue(rules.change(self.ctx, app, "privacy", "strict"))
                self.assertEqual(apps.settings_of(self.ctx, app)["internet"], "packages")
                self.assertEqual(apps.settings_of(self.ctx, app)["privacy"], "strict")
                self.assertFalse(rules.change(self.ctx, app, "privacy", "strict"))

    def test_the_privacy_is_written_before_the_internet(self):
        """X022: a crash between the two leaves the app strict."""
        rules.change(self.ctx, "yours", "internet", "open")
        real, seen = apps.set_project_value, []

        def once(ctx, name, key, value):
            if seen:
                raise OSError("full")
            seen.append(key)
            real(ctx, name, key, value)

        with mock.patch.object(apps, "set_project_value", once), self.assertRaises(OSError):
            rules.change(self.ctx, "yours", "privacy", "strict")
        self.assertEqual(seen, ["privacy"])
        self.assertTrue(rules.strict_app(self.ctx, "yours"))

    def test_the_history_is_kept_short(self):
        """F001."""
        path = self.work("here") / "rules.json"
        for n in range(rules.MAX_HISTORY + 5):
            rules.change(self.ctx, "here", "commands", "off" if n % 2 == 0 else "on", work="one")
        self.assertEqual(len(self.history(path)), rules.MAX_HISTORY)

    def test_what_else_a_rules_file_holds_stays(self):
        """X018: keys a change doesn't know are kept; a history that isn't a list is never written over."""
        path = self.work("here") / "rules.json"
        files.write_json(path, {"rules": {"mine": 1}, "note": "keep"})
        rules.change(self.ctx, "here", "commands", "off", work="one")
        kept = files.read_json(path, {})
        self.assertEqual((kept["rules"], kept["note"]), ({"mine": 1, "commands": False}, "keep"))
        for app, work, where in (("here", "one", path), ("yours", None, self.root / "projects/yours/rules.json")):
            files.write_json(where, {"rules": {"commands": True}, "history": "a text"})
            before = self.everything()
            with self.subTest(app), self.assertRaises(rules.RulesUnreadable):
                rules.change(self.ctx, app, "commands", "off", work=work)
            with self.subTest(app, act="reset"), self.assertRaises(rules.RulesUnreadable):
                rules.reset(self.ctx, "here", "commands", work="one") if work else \
                    (self.keys(commands="false"), rules.reset(self.ctx, app, "commands"))
            if work:
                self.assertEqual(self.everything(), before)

    def test_an_apps_switches_stand_in_projects_toml(self):
        """X003, X019: only that line changes, comments, BOM, CRLF and the user's own keys stay; reset takes it out."""
        original = self.projects_toml.read_bytes()
        for kind, value, line in (("commands", "off", "commands = false"), ("internet", "none", 'internet = "none"'),
                                  ("sites", ["a.org"], 'sites = ["a.org"]'), ("privacy", "strict", 'privacy = "strict"')):
            before = self.projects_toml.read_bytes()
            with self.subTest(kind):
                self.assertTrue(rules.change(self.ctx, "yours", kind, value))
                self.assertEqual(self.projects_toml.read_bytes(),
                                 before.replace(b"extra_deny = []\r\n", f"extra_deny = []\r\n{line}\r\n".encode())
                                 if kind == "commands" else self.projects_toml.read_bytes())
                self.assertEqual(sorted(self.projects_toml.read_bytes().split(b"\r\n")),
                                 sorted([*before.split(b"\r\n"), line.encode()]))
                self.assertEqual(self.ctx.projects["yours"][kind], apps.read_projects(self.ctx)["yours"][kind])
        rules.change(self.ctx, "yours", "words", ["One."])
        kept = files.read_json(self.root / "projects/yours/rules.json", {})
        self.assertEqual(kept["rules"], {"words": ["One."]})
        self.assertEqual([h["rule"] for h in kept["history"]], ["commands", "internet", "sites", "privacy", "words"])
        for kind in ("commands", "internet", "sites"):
            self.assertTrue(rules.reset(self.ctx, "yours", kind))
            self.assertFalse(rules.reset(self.ctx, "yours", kind))
        self.assertEqual(self.projects_toml.read_bytes(),
                         original.replace(b"extra_deny = []\r\n", b'extra_deny = []\r\nprivacy = "strict"\r\n'))

    def test_the_spelling_of_projects_toml(self):
        """X018: an app asked for in another case changes its own entry."""
        self.toml(TOML.format(folder=self.folder).replace("[projects.yours]", "[projects.Yours]"))
        self.assertTrue(rules.change(self.ctx, "yours", "internet", "none"))
        self.assertEqual(self.ctx.projects["Yours"]["internet"], "none")
        self.assertEqual(list(self.ctx.projects), ["Yours", "other"])

    def test_an_entry_that_cant_be_changed_safely(self):
        """X020: nothing is written, not the history either."""
        self.toml(f"projects.yours = {{ path = '{self.folder}' }}\n")
        before = self.everything()
        with self.assertRaises(rules.RuleError):
            rules.change(self.ctx, "yours", "internet", "none")
        self.assertEqual(self.everything(), before)

    def test_an_app_that_starts_strict_whatever_its_rules_file_holds(self):
        """X006: a rule changed while the app was half made must not leave it normal; what says so already stays."""
        rules.change(self.ctx, "here", "words", ["One."])
        rules.start_strict(self.ctx, "here", 5.0, "approval")
        kept = files.read_json(self.root / "projects" / "here" / "rules.json", {})
        self.assertEqual(kept["rules"], {"words": ["One."], "privacy": "strict"})
        self.assertEqual([h["rule"] for h in kept["history"]], ["words", "privacy"])
        before = self.everything()
        rules.start_strict(self.ctx, "here", 6.0, "approval")
        self.assertEqual(self.everything(), before)
        (self.root / "projects" / "here" / "rules.json").write_text("{", encoding="utf-8")
        before = self.everything()
        rules.start_strict(self.ctx, "here", 7.0, "approval")           # broken: left as it is, and strict by that
        self.assertEqual((self.everything(), rules.strict_app(self.ctx, "here")), (before, True))

    def test_two_changes_at_once(self):
        """X018: each is one read and write under the app's lock, so neither loses the other's."""
        self.work("here")
        asked = [("here", "commands", "off"), ("here", "internet", "none"), ("here", "sites", ["a.org"]),
                 ("here", "words", ["One."]), ("yours", "commands", "off"), ("yours", "internet", "none"),
                 ("yours", "sites", ["a.org"]), ("yours", "words", ["One."])]
        errors: list[BaseException] = []
        ready = threading.Barrier(len(asked))

        def go(app, kind, value):
            try:
                ready.wait(10)
                rules.change(self.ctx, app, kind, value)
            except BaseException as err:        # noqa: B036 (shown by the test)
                errors.append(err)

        threads = [threading.Thread(target=go, args=a) for a in asked]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        self.assertEqual(errors, [])
        for app in ("here", "yours"):
            values = self.values(app)
            self.assertEqual((values["commands"], values["internet"], values["sites"], values["words"]),
                             (False, "none", ["a.org"], ["One."]))
            self.assertEqual(len(self.history(self.root / "projects" / app / "rules.json")), 4)

    def test_the_second_change_is_checked_against_the_rules_as_they_are_then(self):
        """X020: two pages open; the first made the app strict."""
        rules.change(self.ctx, "here", "privacy", "strict")
        with self.assertRaises(rules.RuleError):
            rules.change(self.ctx, "here", "internet", "open")


class Prompts(Bed):
    def test_the_commands_section_replaces_only_the_no_shell_rule(self):
        """B025."""
        eff = self.eff()
        commands = rules.commands_rule(self.ctx, eff, "app")
        for name in ("rules_exec.md", "rules_request.md"):
            with self.subTest(name):
                plain = rules.exec_rules(self.ctx, eff, name=name)
                text = rules.exec_rules(self.ctx, eff, commands, name)
                self.assertIn("You have no shell", plain)
                self.assertNotIn("You have no shell", text)
                self.assertIn("You have **commands**", text)
                self.assertNotIn("{{", text)
                kept = [line for line in plain.splitlines() if line not in text.splitlines()]
                self.assertEqual(len(kept), 3, kept)
                self.assertEqual(len(text.splitlines()), len(plain.splitlines()) - 3 + len(commands.splitlines()))

    def test_the_internet_and_tools_come_from_the_rules(self):
        """X041: v1's words; the default is package downloads now, and open is only ever set."""
        def words(app="here", **own):
            self.work("here", "p", **own)
            return rules.commands_rule(self.ctx, self.eff(app, "p" if app == "here" else None), "repo")

        self.assertIn("Internet: package downloads only (PyPI and npm). Other sites are refused", words())
        self.assertIn("`repo/.venv`", words())
        self.assertIn("Internet: open: any site", words(internet="open"))
        self.assertIn("Internet: none, plus a.org, b.org. Use what is already installed",
                      words(internet="none", sites=["a.org", "b.org"]))
        self.assertNotIn("Extra tool", words())
        with mock.patch.dict(rules.TOOLS, TOOL):
            self.assertIn("- Extra tool: Sample Tool for Linux, run as `sampletool -batch`", words(tools=["sampletool"]))
        self.keys(privacy='"strict"', internet='"open"')
        self.assertIn("package downloads only", words("yours"))

    def test_with_no_tools(self):
        """B026: no Extra tool line, and how to hand over what needs a program that isn't here."""
        text = rules.commands_rule(self.ctx, self.eff(), "app")
        self.assertEqual(rules.TOOLS, {})
        self.assertNotIn("Extra tool", text)
        self.assertNotIn("{{", text)
        self.assertIn("a program that isn't installed\n  here", text)
        self.assertIn("how the user checks it on Windows", text)

    def test_how_it_builds_comes_after(self):
        """B026: the rule of what it becomes (step 41) is added as it is given."""
        eff = self.eff()
        plain = rules.commands_rule(self.ctx, eff, "app")
        self.assertEqual(rules.commands_rule(self.ctx, eff, "app", "- Build: like this."), plain + "\n- Build: like this.")

    def test_the_users_rules_end_every_runs_rules(self):
        """E31: after how every app works, the app's first, each once; they loosen nothing."""
        files.write_text(self.root / "ideas" / "app-principles.md", "# Apps\n\n## One\nSay so.\n")
        self.own("here", words=["Write tests.", "Gemini may read this app."])
        self.work("here", words=["Use tabs.", "Write tests."])
        eff = self.eff("here", "one")
        text = rules.exec_rules(self.ctx, eff, rules.commands_rule(self.ctx, eff, "app"))
        self.assertIn("### One", text)
        self.assertTrue(text.endswith("## The user's rules for this app\n\nThey never loosen a rule above.\n\n"
                                      "- Write tests.\n- Gemini may read this app.\n- Use tabs."), text[-300:])
        self.assertEqual(text.count("Write tests."), 1)
        self.assertNotIn("The user's rules", rules.exec_rules(self.ctx, self.eff("yours")))
        self.assertFalse(rules.strict_app(self.ctx, "here"))

    def test_each_rule_reads_in_plain_words(self):
        """U001, X010's page words: each rule in one line."""
        with mock.patch.dict(rules.TOOLS, TOOL):
            self.keys(privacy='"strict"', sites='["a.org"]', tools='["sampletool"]', extra_deny='["Read(x)"]')
            self.own("yours", never_read=["*.csv"], words=["One.", "Two."])
            eff = self.eff("yours")
            said = {kind: rules.describe(kind, eff) for kind in rules.KINDS}
        self.assertEqual(set(rules.LABELS), set(rules.KINDS))
        self.assertIn("inside Ubuntu", said["commands"])
        self.assertIn("Package downloads", said["internet"])
        self.assertEqual(said["sites"], "a.org")
        self.assertIn("Sample Tool", said["tools"])
        self.assertEqual(said["never_read"], "*.csv and the project's own 1 deny rule")
        self.assertIn("Strict", said["privacy"])
        self.assertIn("One.", said["words"])
        self.assertEqual(rules.describe("words", self.eff()), "None.")
        rules.change(self.ctx, "here", "internet", "open")
        self.assertIn("Not needed", rules.describe("sites", self.eff()))

    def test_what_a_run_record_keeps(self):
        """K003, K021."""
        with mock.patch.dict(rules.TOOLS, TOOL):
            self.work("here", sites=["a.org"], tools=["sampletool"])
            kept = rules.summary(self.eff("here", "one"), commands=True)
            self.assertEqual(kept, {"commands": True, "internet": "packages", "sites": ["a.org"],
                                    "tools": ["sampletool"], "privacy": "normal", "deny_rules": len(rules.PUBLISH_DENY)})
            self.assertEqual(rules.summary_text(kept), "commands in Ubuntu; package downloads + 1 site; Sample Tool")
        self.keys(privacy='"strict"')
        off = rules.summary(self.eff("yours"), commands=False)
        self.assertEqual((off["internet"], off["sites"], off["tools"], off["deny_rules"]), ("none", [], [], 0))
        self.assertEqual(rules.summary_text(off), "no commands; strict privacy")
        self.assertEqual(rules.summary_text(None), "")
        self.assertEqual(rules.summary_text({"commands": True, "internet": [1], "sites": 3, "tools": 4}),
                         "commands in Ubuntu; [1]")


class Elsewhere(Bed):
    def test_a_shared_start_made_before_a_rule_changed_is_dropped(self):
        """X054 (its rule part): a base is copied only under the internet and deny rules it was made with."""
        self.work("here")
        eff = self.eff("here", "one")
        base = {"ubuntu": True, "network": rules.network(eff), "deny": rules.deny_rules(eff, True)}
        for kind, value in (("internet", "none"), ("never_read", ["*.csv"]), ("sites", ["a.org"])):
            with self.subTest(kind):
                rules.change(self.ctx, "here", kind, value, work="one")
                now = self.eff("here", "one")
                self.assertFalse(bases.same_settings(base, True, rules.network(now), rules.deny_rules(now, True)))
                rules.reset(self.ctx, "here", kind, work="one")

    def test_the_rules_file_is_protected_from_runs(self):
        """X056."""
        work = self.work("here")
        self.assertEqual(rules.RULES_FILE, "rules.json")
        self.assertIn(str(work / rules.RULES_FILE), phases.protected(work, work / "app", allow=(rules.RULES_FILE,)))

    def test_the_settings_of_an_app(self):
        """X003: from its entry, or from its rules.json; nothing from what can't be read."""
        self.own("here", privacy="strict", allow_gemini=True, gemini_checks="never", words=["One."], never_read=["x"])
        self.assertEqual(apps.settings_of(self.ctx, "here"),
                         {"privacy": "strict", "allow_gemini": True, "gemini_checks": "never"})
        self.assertEqual(apps.settings_of(self.ctx, "yours")["my_own"], "keep me")
        self.assertEqual(apps.settings_of(self.ctx, "nothing"), {})
        self.assertEqual(apps.settings_of(self.ctx, ".."), {})
        self.assertEqual(apps.settings_of(self.ctx, "here", {"here": {"allow_gemini": False}}), {"allow_gemini": False})
        self.assertEqual(apps.settings_of(self.ctx, "here", {"here": 5}), {})
        (self.root / "projects" / "here" / "rules.json").write_text("{", encoding="utf-8")
        self.assertEqual(apps.settings_of(self.ctx, "here"), {})
        self.own("yours", allow_gemini=True)
        self.projects_toml.write_text("[projects.yours\n", encoding="utf-8")
        self.assertEqual(apps.settings_of(self.ctx, "yours"), {})       # not from the file it doesn't stand in

    def test_the_queue_asks_the_same_place(self):
        """X037: Gemini may work on a strict app without an entry when its rules.json says so."""
        def allowed():
            task = Task("execute", "a step", 1.0, app="here", work="one", phase="step", privacy="strict")
            return queue.gemini_allowed(task.privacy, queue._project(self.ctx, task))

        self.assertFalse(allowed())
        self.own("here", privacy="strict", allow_gemini=True)
        self.assertTrue(allowed())
        self.own("here", privacy="strict", allow_gemini="yes")
        self.assertFalse(allowed())

    def test_a_key_is_taken_out_of_projects_toml(self):
        """X021: that key of that app only; its comment stays, and so does every other byte."""
        self.assertFalse(apps.drop_project_value(self.ctx, "yours", "internet"))
        original = self.projects_toml.read_bytes()
        self.assertTrue(apps.drop_project_value(self.ctx, "yours", "my_own"))
        self.assertEqual(self.projects_toml.read_bytes(), original.replace(b"my_own = 'keep me'\r\n", b""))
        self.assertNotIn("my_own", self.ctx.projects["yours"])
        self.assertTrue(apps.drop_project_value(self.ctx, "yours", "path"))
        self.assertEqual(self.projects_toml.read_bytes(), original.replace(b"my_own = 'keep me'\r\n", b"").replace(
            f"path = '{self.folder}'   # my folder".encode(), b"# my folder"))
        self.assertTrue(apps.drop_project_value(self.ctx, "other", "sites"))        # an array over several lines
        self.assertTrue(self.projects_toml.read_bytes().endswith(b"[projects.other]\r\n"))

    def test_a_key_that_cant_be_taken_out_safely(self):
        """X020: nothing is written."""
        for text in ('[projects.yours]\n"internet" = "none"\n', 'projects.yours = { internet = "none" }\n',
                     '[projects.yours]\nsites = [\n "a.org", # ]\n "b.org",\n]\n'):
            self.toml(text)
            key = "sites" if "sites" in text else "internet"
            with self.subTest(text), self.assertRaises(apps.AppError):
                apps.drop_project_value(self.ctx, "yours", key)
            self.assertEqual(self.projects_toml.read_bytes(), text.encode())
        with self.assertRaises(apps.AppError):
            apps.drop_project_value(self.ctx, "nothing", "internet")

    def test_mixed_line_ends_stay(self):
        """X021: a file two editors wrote keeps each line's own end."""
        self.toml('[projects.yours]\r\ninternet = "none"\ncommands = false\r\n')
        self.assertTrue(apps.drop_project_value(self.ctx, "yours", "internet"))
        self.assertEqual(self.projects_toml.read_bytes(), b"[projects.yours]\r\ncommands = false\r\n")


if __name__ == "__main__":
    unittest.main()
