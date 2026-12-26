"""Which files a run may read and the last look before it (step 39, flows\\reads.py), beside the acceptance tests.
Every name here is made up, and no run starts."""
from __future__ import annotations

import support  # noqa: F401

import ctypes
import logging
import os
import subprocess
import time
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import claude, lanes, phases, trigger, usage
from thinkerer.engine.decide import Task
from thinkerer.engine.phases import RunResult, RunSpec
from thinkerer.engine.usage import Reading, Window
from thinkerer.flows import learn, proposal, reads, registry, reply, rules, shelf, taste, wishes
from thinkerer.store import apps, files, ideas, timeline

NOW = support.NOW
CANARY = "canary-in-the-data"


def junction(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    target.mkdir(parents=True, exist_ok=True)
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)


class Bed(unittest.TestCase):
    """"hush" is strict and "demo" normal, each with the user's folder (a data file in it) and a copy without it."""

    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.data = self.root / "data"
        self.ctx = Context(data=self.data, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.ctx.config.setdefault("wishes", {})["guesses"] = 0
        (self.data / "ideas" / "proposals").mkdir(parents=True)
        (self.data / "state").mkdir()
        self.yours = self.root / "yours"
        self.hush = self.app("hush", "strict")
        self.demo = self.app("demo", "normal")

    def app(self, name: str, privacy: str, *, record: bool = True, section: bool = True, lines: str = "") -> Path:
        yours, copy = self.yours / name, self.ctx.copies / name
        for folder in (yours, copy):
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "main.py").write_text("print()\n", encoding="utf-8")
        (yours / "log.csv").write_text(CANARY, encoding="utf-8")
        if record:
            apps.save_app(self.ctx, {"name": name, "title": name, "kind": "your_folder", "folder": str(yours)})
        if section:
            self.section(name, f"path = '{yours}'\nprivacy = \"{privacy}\"\nextra_deny = [\"Read(*.csv)\"]\n{lines}")
        return copy

    def section(self, name: str, body: str) -> None:
        old = files.read_text(self.data / "projects.toml", "") or ""
        files.write_text(self.data / "projects.toml", old + f"[projects.{name}]\n{body}")
        self.ctx.projects = apps.read_projects(self.ctx)

    def file(self, path: Path, text: str = "x") -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def work(self, app: str = "hush", work: str = "one", **rules_: Any) -> Path:
        folder = self.data / "projects" / app / "work" / work
        folder.mkdir(parents=True, exist_ok=True)
        if rules_:
            files.write_json(folder / "rules.json", {"rules": rules_, "history": []})
        return folder

    def spec(self, **more: Any) -> RunSpec:
        folder = self.data / "state" / "run"
        folder.mkdir(exist_ok=True)
        base = RunSpec(kind="execute", prompt="x", cwd=folder, tools=["Read"], model="opus", effort=None, writable=[],
                       wrap_up_writable=[], wrap_up_message="x", meta={"player": "claude"})
        return replace(base, **more)

    def on(self, app: str = "hush", **more: Any) -> RunSpec:
        """A run on the app's copy (or with `cwd`, `add_dirs` as given), with every rule it needs."""
        return self.ruled(app, **{"cwd": self.ctx.copies / app, **more})

    def about(self, app: str = "hush", **more: Any) -> RunSpec:
        """A run about the app by its meta only, in an empty folder of the program's."""
        return self.ruled(app, **more)

    def ruled(self, app: str, **more: Any) -> RunSpec:
        spec = self.spec(**{"meta": {"player": "claude", "app": app}, **more})
        if "deny" in more:
            return spec
        tops = [str(top / app).casefold() for top in (self.ctx.copies, self.ctx.projects_dir)]
        folders = [f for f in (spec.cwd, *spec.add_dirs)
                   if any(str(f).casefold() == top or str(f).casefold().startswith(top + os.sep) for top in tops)]
        work = spec.meta.get("work")
        return replace(spec, deny=reads.run_deny(self.ctx, app, work, commands=reads.has_commands(spec), folders=folders))

    def ok(self, spec: RunSpec) -> None:
        self.assertIsNone(reads.guard(self.ctx, spec))

    def no(self, spec: RunSpec, *words: str) -> str:
        why = reads.guard(self.ctx, spec)
        self.assertIsNotNone(why)
        for word in words:
            self.assertIn(word, why)
        return str(why)


class RunDeny(Bed):
    def test_the_apps_rules_and_the_copy(self):
        """X008, X017: the project's own rules as they are and anchored to the copy, and the folder under a bare one."""
        deny = reads.run_deny(self.ctx, "hush", None, commands=False)
        base = claude.rule_path(self.hush)
        self.assertIn("Read(*.csv)", deny)
        self.assertIn(f"Read({base}/**/*.csv)", deny)
        self.assertIn(f"Read({base}/**/*.csv/**)", deny)
        self.assertEqual(len(deny), len(set(deny)))

    def test_publishing_only_with_commands(self):
        """X009: the publishing commands come with a shell and not without."""
        plain = reads.run_deny(self.ctx, "demo", None, commands=False)
        shell = reads.run_deny(self.ctx, "demo", None, commands=True)
        self.assertEqual([r for r in plain if r.startswith("Bash(")], [])
        self.assertEqual(sorted(set(shell) - set(plain)), sorted(rules.PUBLISH_DENY))
        self.assertIs(rules.PUBLISH_DENY, reads.PUBLISH_DENY)

    def test_the_works_never_read(self):
        """X017, X055: this work's, raw and anchored to the copy, the work and its app\\ and repo\\; no other work's."""
        one, _ = self.work(never_read=["notes/"]), self.work(work="two", never_read=["other.txt"])
        deny = reads.run_deny(self.ctx, "hush", "one", commands=False)
        self.assertIn("Read(notes/**)", deny)
        for folder in (self.hush, one, one / "app", one / "repo"):
            self.assertIn(f"Read({claude.rule_path(folder)}/**/notes/**)", deny)
        self.assertEqual([r for r in deny if "other.txt" in r], [])
        self.assertEqual([r for r in reads.run_deny(self.ctx, "hush", None, commands=False) if "notes" in r], [])
        self.assertEqual(reads.run_deny(self.ctx, "hush", "ONE", commands=False), deny)

    def test_the_apps_own_never_read(self):
        """X017: what the app's rules.json never reads holds for every run of it."""
        self.file(self.data / "projects" / "hush" / "rules.json", '{"rules": {"never_read": ["plan/"]}}')
        deny = reads.run_deny(self.ctx, "hush", None, commands=False)
        self.assertIn("Read(plan/**)", deny)
        self.assertIn(f"Read({claude.rule_path(self.hush)}/**/plan/**)", deny)

    def test_a_rule_that_takes_away_is_left_out(self):
        """X008: a `!` in front of a file never read would undo other rules."""
        self.file(self.data / "projects" / "hush" / "rules.json", '{"rules": {"never_read": ["!a/b"]}}')
        deny = reads.run_deny(self.ctx, "hush", None, commands=False)
        self.assertEqual([r for r in deny if r.startswith("Read(!")], [])

    def test_the_folders_given(self):
        """X036: with folders, the anchors are theirs; a rule that names your folder by path holds in them too."""
        yours = self.yours / "demo"
        self.ctx.projects = {}
        files.write_text(self.data / "projects.toml",
                         f"[projects.demo]\npath = '{yours}'\nextra_deny = [\"Read({claude.rule_path(yours)}/raw/**)\"]\n")
        elsewhere = self.data / "elsewhere"
        deny = reads.run_deny(self.ctx, "demo", None, commands=False, folders=[elsewhere])
        self.assertIn(f"Read({claude.rule_path(elsewhere)}/raw/**)", deny)
        self.assertNotIn(f"Read({claude.rule_path(self.demo)}/raw/**)", deny)
        self.assertIn(f"Read({claude.rule_path(self.demo)}/raw/**)",
                      reads.run_deny(self.ctx, "demo", None, commands=False))

    def test_the_audits_config(self):
        """X040: never_read of the folder's .claude_audits\\config.json is denied to runs."""
        self.file(self.yours / "demo" / ".claude_audits" / "config.json", '{"never_read": ["*.bin", " "]}')
        deny = reads.run_deny(self.ctx, "demo", None, commands=False)
        self.assertIn("Read(**/*.bin)", deny)

    def test_rules_that_are_not_all_known(self):
        """S001: a broken rules file, or a work that isn't there, gives no list at all."""
        with self.assertRaises(rules.RulesUnreadable):
            reads.run_deny(self.ctx, "hush", "nowhere", commands=False)
        self.file(self.work() / "rules.json", "{")
        with self.assertRaises(rules.RulesUnreadable):
            reads.run_deny(self.ctx, "hush", None, commands=False)

    def test_a_reply_denies_all_of_it(self):
        """X055: a reply and a build step can't differ in what is denied."""
        self.work(never_read=["notes/"])
        self.file(self.data / "projects" / "hush" / "rules.json", '{"rules": {"never_read": ["plan/"]}}')
        folders, deny = reads.reply_reads(self.ctx, "hush")
        self.assertEqual(set(reads.run_deny(self.ctx, "hush", None, commands=False, folders=folders)) - set(deny), set())


class DataIn(Bed):
    def test_names_for_the_page(self):
        """X023, X024: relative names, any case, a folder pattern covers what is in it, `.git` not looked into."""
        self.file(self.hush / "sub" / "Secret.CSV")
        self.file(self.hush / ".git" / "a.csv")
        self.assertEqual(reads.data_in(self.ctx, "hush", self.hush), ["sub/Secret.CSV"])
        self.assertEqual(reads.data_in(self.ctx, "hush", self.hush / "sub"), ["Secret.CSV"])

    def test_twenty_at_most_and_only_for_a_strict_app(self):
        """X024: the walk stops at the twentieth name; a normal app has none."""
        for n in range(30):
            self.file(self.hush / f"f{n:02}.csv")
            self.file(self.demo / f"f{n:02}.csv")
        self.assertEqual(reads.data_in(self.ctx, "hush", self.hush), [f"f{n:02}.csv" for n in range(20)])
        self.assertEqual(reads.data_in(self.ctx, "demo", self.demo), [])

    def test_the_records(self):
        """X024: the records count by their code folders, not by what is attached or written there."""
        records = self.data / "projects" / "hush"
        for where in ("attachments/a.csv", "proposals/b.csv", "work/one/c.csv", "work/one/repo/d.csv",
                      "work/one/app/e.csv", "work/requests/f.csv"):
            self.file(records / where)
        self.assertEqual(sorted(reads.data_in(self.ctx, "hush", records)),
                         ["work/one/app/e.csv", "work/one/repo/d.csv", "work/requests/f.csv"])

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_link_is_named(self):
        """X024: a link counts as data."""
        junction(self.hush / "away", self.root / "outside")
        self.assertEqual(reads.data_in(self.ctx, "hush", self.hush), ["away"])
        self.assertTrue(reads.holds_data(self.hush, []))


class Guard(Bed):
    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_folder_that_is_itself_a_link(self):
        """X024: a code folder that is a link counts, however empty what it leads to."""
        junction(self.work() / "repo", self.root / "empty")
        self.no(self.about(add_dirs=[self.work() / "repo"]), "data")
        self.assertEqual(reads.data_in(self.ctx, "hush", self.work() / "repo"), ["."])

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_link_to_another_apps_records(self):
        """X024: the name the spec used counts too, and records that are a link stop it."""
        records = self.data / "projects" / "hush"
        records.mkdir(parents=True, exist_ok=True)
        link = self.data / "projects" / "odd"
        junction(link, records)
        deny = reads.run_deny(self.ctx, "hush", None, commands=False, folders=[self.hush, link])
        self.no(self.on(add_dirs=[link], deny=deny), "odd")

    def test_only_a_link_or_the_real_name_names_an_app(self):
        """X024: an 8.3 spelling of an app's folder isn't a second app."""
        long = self.ctx.copies / "a-rather-long-app-name"
        long.mkdir()
        buffer = ctypes.create_unicode_buffer(1024)
        if os.name != "nt" or not ctypes.windll.kernel32.GetShortPathNameW(str(long), buffer, 1024) \
                or buffer.value.casefold() == str(long).casefold():
            self.skipTest("this disk gives no short names")
        self.assertEqual(list(reads._owners(self.ctx, self.ctx.copies / Path(buffer.value).name)), [long.name])

    def test_more_places_that_hold_data_or_cannot_be_looked_at(self):
        """X023, X024: deeper in a code folder, a records folder that isn't there, a folder only named attachments."""
        files.write_text(self.data / "projects.toml", "")
        self.section("hush", 'privacy = "strict"\nextra_deny = ["Read(/raw/**)", "Read(*.csv)", "Read(*.md)"]\n')
        records = self.data / "projects" / "hush"
        self.file(self.work() / "repo" / "raw" / "deep" / "a.bin")
        self.no(self.about(add_dirs=[self.work() / "repo" / "raw" / "deep"]), "data")
        self.file(self.work() / "repo" / "sub" / "a.csv")
        self.no(self.about(add_dirs=[self.work() / "repo" / "sub"]), "data")
        self.no(self.about(add_dirs=[records / "not-there"]), "data")
        self.file(self.data / "ideas" / "wishes" / "attachments" / "a.csv")
        self.no(self.about(cwd=self.data / "ideas"), "data")
        self.file(self.data / "elsewhere" / "a.md")
        self.no(self.about(cwd=self.data / "elsewhere"), "data")

    def test_a_rule_about_the_code_keeps_gemini_out_of_any_app(self):
        """E41: `gemini_checks = "never"` holds for an app that isn't strict, whatever the run is for."""
        files.write_text(self.data / "projects.toml", "")
        self.section("demo", 'gemini_checks = "never"\nallow_gemini = true\n')
        self.ok(self.on("demo"))
        for player in ("gemini", "agy_claude", None):
            for phase in ("execute", "plan_check"):
                self.no(self.on("demo", meta={"player": player, "app": "demo", "phase": phase}), "rule about the code")

    def test_a_fault_outside_an_app(self):
        """X024: still a no."""
        with mock.patch.object(reads, "_your_folders", side_effect=OSError("C:/secret-name")):
            why = self.no(self.spec(), "checked")
        self.assertNotIn("secret-name", why)

    def test_which_nos_are_for_every_run(self):
        """Group check S1: what no run gets past is said once, and a no about one app isn't one of them."""
        with mock.patch.object(reads, "_your_folders", side_effect=OSError("x")):
            self.assertIsInstance(reads.guard(self.ctx, self.spec()), phases.EveryRun)
        self.assertNotIsInstance(reads.guard(self.ctx, self.on(deny=[])), phases.EveryRun)
        self.assertNotIsInstance(reads.guard(self.ctx, self.spec(cwd=self.data)), phases.EveryRun)
        kept = files.read_text(self.data / "projects.toml")
        self.section("odd", "path = 'not-whole'\n")
        self.assertIsInstance(reads.guard(self.ctx, self.spec()), phases.EveryRun)
        files.write_text(self.data / "projects.toml", kept + "[projects")
        self.assertIsInstance(reads.guard(self.ctx, self.spec()), phases.EveryRun)

    def test_an_otherwise_right_spec_starts(self):
        """X024: the fixtures below say yes before anything is wrong."""
        self.ok(self.on())
        self.ok(self.on("demo"))
        self.ok(self.spec())
        self.ok(self.about())

    def test_data_in_a_folder_of_the_run(self):
        """X024: in cwd, in add_dirs, a link, a folder that can't be walked or isn't there."""
        self.file(self.hush / "sub" / "secret-name.csv")
        why = self.no(self.on(), "hush", "data")
        self.assertNotIn("secret-name", why)
        self.no(self.about(add_dirs=[self.hush]), "data")
        self.no(self.about(cwd=self.hush / "sub"), "data")
        (self.hush / "sub" / "secret-name.csv").unlink()
        self.ok(self.on())
        self.no(self.about(add_dirs=[self.data / "state" / "not-there"]), "data")

    def test_an_anchored_rule_in_a_folder_of_the_copy(self):
        """X023: a rule anchored at the app's top holds in a folder further down too."""
        files.write_text(self.data / "projects.toml", "")
        self.section("hush", 'privacy = "strict"\nextra_deny = ["Read(/raw/**)"]\n')
        self.file(self.hush / "raw" / "deep" / "a.bin")
        self.no(self.on(cwd=self.hush / "raw" / "deep"), "data")
        self.file(self.hush / "lib" / "raw" / "a.bin")
        self.ok(self.on(cwd=self.hush / "lib"))

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_link_in_the_copy(self):
        """X024: a link counts as data for a strict app, wherever it leads; not for a normal one."""
        junction(self.hush / "away", self.root / "outside")
        junction(self.demo / "away", self.root / "outside")
        self.no(self.on(), "hush", "data")
        self.ok(self.on("demo"))

    def test_a_folder_that_cannot_be_walked(self):
        """X024: what can't be listed may hold anything."""
        (self.hush / "odd").mkdir()
        spec = self.on()
        real = os.scandir

        def scandir(path="."):
            if str(path).endswith("odd"):
                raise PermissionError("no")
            return real(path)

        with mock.patch.object(reads.os, "scandir", scandir):
            self.no(spec, "data")

    def test_a_file_a_run_may_write(self):
        """X024: a data file by its name, also one still to be made; a glob's folder; a folder named as a file."""
        for field in ("writable", "wrap_up_writable"):
            self.ok(self.on(**{field: [str(self.hush / "main.py")]}))
            self.no(self.on(**{field: [str(self.hush / "new.csv")]}), "data")
        cwd = self.data / "state" / "run"
        self.ok(self.about(writable=[str(cwd / "reply.md")]))
        self.no(self.about(writable=[str(self.hush / "new.csv")]), "data")
        self.file(self.hush / "sub" / "a.csv")
        for named in (str(self.hush / "sub" / "*"), str(self.hush / "sub" / "**"), str(self.hush / "sub")):
            self.no(self.about(writable=[named]), "data")

    def test_a_file_to_write_in_the_records_and_elsewhere(self):
        """X024: in a code folder of the records by its name; another app's and the program's documents aren't data."""
        records = self.data / "projects" / "hush"
        self.work()
        for where in ("work/one/repo/a.csv", "work/one/app/sub/a.csv", "work/requests/a.csv"):
            self.no(self.about(writable=[str(records / where)]), "data")
        for where in ("work/one/a.csv", "work/one/PROGRESS.md", "attachments/a.csv"):
            self.ok(self.about(writable=[str(records / where)]))
        self.ok(self.about(writable=[str(self.demo / "a.csv")], deny=[*self.on().deny, *self.on("demo").deny]))
        self.no(self.about(writable=[str(self.data / "elsewhere.csv")]), "data")
        self.no(self.about(writable=[str(self.data / "state" / "run" / "a.csv")]), "data")
        files.write_text(self.data / "projects.toml", "")
        self.section("hush", 'privacy = "strict"\nextra_deny = ["Read(*.md)"]\n')
        self.ok(self.about(writable=[str(self.data / "state" / "run" / "reply.md")]))
        self.no(self.about(writable=[str(self.hush / "reply.md")]), "data")

    def test_a_folder_inside_a_data_folder(self):
        """X023: empty or not, it is one."""
        files.write_text(self.data / "projects.toml", "")
        self.section("hush", 'privacy = "strict"\nextra_deny = ["Read(/raw/**)"]\n')
        (self.hush / "raw" / "empty").mkdir(parents=True)
        self.no(self.on(cwd=self.hush / "raw" / "empty"), "data")

    def test_the_records_of_a_strict_app(self):
        """X024: their code folders only; one that deny closes whole is fine, unless there is a shell."""
        records = self.data / "projects" / "hush"
        repo = self.work() / "repo"
        self.file(records / "attachments" / "a.csv")
        self.file(records / "work" / "one" / "notes.csv")
        self.ok(self.about(add_dirs=[records]))
        for code in (repo, records / "work" / "one" / "app", records / "work" / "requests"):
            with self.subTest(code.name):
                data = self.file(code / "a.csv")
                for given in (records, code, records / "work"):
                    spec = self.on(cwd=given)
                    self.no(spec, "data")
                    closed = [*spec.deny, *(f"Read({form}/**)" for form in reads._forms(code))]
                    self.ok(replace(spec, deny=closed))
                    shell = reads.run_deny(self.ctx, "hush", None, commands=True, folders=[given])
                    self.no(replace(spec, deny=[*shell, *closed], tools=["Read", "Bash"]), "data")
                data.unlink()

    def test_a_reply_that_closes_a_folder_with_data(self):
        """X024: what reply_reads gives for a strict app passes."""
        self.file(self.work() / "repo" / "a.csv")
        given, deny = reads.reply_reads(self.ctx, "hush")
        self.ok(self.spec(add_dirs=given, deny=deny, meta={"player": "claude", "app": "hush"}))

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_work_folder_that_is_a_link(self):
        """X024: a link in the records' code counts, closed whole or not."""
        records = self.data / "projects" / "hush"
        junction(records / "work" / "w1", self.root / "away")
        spec = self.on(cwd=records)
        self.no(spec, "data")
        closed = [*spec.deny, *(f"Read({f}/**)" for f in reads._forms(records / "work" / "w1"))]
        self.no(replace(spec, deny=closed), "a link")                                   # what is in it, and not the link itself
        self.ok(replace(spec, deny=[*closed, f"Read({reads._forms(records / 'work' / 'w1')[0]})"]))

    def test_the_programs_own_folders(self):
        """X024: a data file in ideas\\ counts; its own documents and what the user attached don't."""
        files.write_text(self.data / "projects.toml", "")
        self.section("hush", 'privacy = "strict"\nextra_deny = ["Read(*.json)", "Read(*.md)", "Read(*.csv)"]\n')
        ideas_ = self.data / "ideas"
        self.file(ideas_ / "inbox.json", "{}")
        self.file(ideas_ / "inbox.md")
        self.file(ideas_ / "attachments" / "an-idea" / "a.csv")
        self.ok(self.about(cwd=ideas_))
        self.file(ideas_ / "copied.csv")
        self.no(self.about(cwd=ideas_), "data")

    def test_each_app_by_its_own_rules(self):
        """X024: another app's folder isn't judged by a strict app's rules."""
        self.file(self.demo / "a.csv")
        deny = [*self.on("hush").deny, *self.on("demo").deny]
        self.ok(self.on(deny=deny, add_dirs=[self.demo]))
        self.file(self.hush / "a.csv")
        self.no(self.on(deny=deny, add_dirs=[self.demo]), "data")

    def test_your_folder(self):
        """X024: cwd, add_dirs or a path to write that is your folder, in it or above it."""
        yours = self.yours / "demo"
        (yours / "sub").mkdir()
        for name, place in {"it": yours, "in it": yours / "sub", "above it": self.yours, "the other": self.yours / "hush",
                            "dots": self.data / ".." / "yours" / "demo",
                            "case": Path(str(yours).upper()), "slashes": Path(yours.as_posix()),
                            **({"long form": Path("\\\\?\\" + str(yours))} if os.name == "nt" else {})}.items():
            with self.subTest(name):
                self.no(self.spec(cwd=place), "your own folder")
                self.no(self.spec(add_dirs=[place]), "your own folder")
        for field in ("writable", "wrap_up_writable"):
            for named in (str(yours / "new.py"), str(yours / "sub" / "*"), str(self.yours / "*")):
                with self.subTest(named=named, field=field):
                    self.no(self.spec(**{field: [named]}), "your own folder")
        self.ok(self.spec(cwd=self.data / "state" / "run", add_dirs=[self.data / "ideas"]))

    def test_a_short_name(self):
        """X024: an 8.3 spelling is the same folder."""
        long = self.yours / "a-rather-long-folder-name"
        long.mkdir()
        self.section("long", f"path = '{long}'\n")
        buffer = ctypes.create_unicode_buffer(1024)
        if os.name != "nt" or not ctypes.windll.kernel32.GetShortPathNameW(str(long), buffer, 1024) \
                or buffer.value.casefold() == str(long).casefold():
            self.skipTest("this disk gives no short names")
        self.no(self.spec(cwd=Path(buffer.value)), "your own folder")

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_junction_into_your_folder(self):
        """X024: the folder a link leads to is what counts."""
        link = self.data / "state" / "door"
        junction(link, self.yours / "demo")
        self.no(self.spec(cwd=link), "your own folder")

    def test_your_folder_from_either_place(self):
        """X024: registered in projects.toml alone, or with a folder in app.json alone."""
        only_toml, only_app = self.root / "only-toml", self.root / "only-app"
        for folder in (only_toml, only_app):
            folder.mkdir()
        self.section("toml-only", f"path = '{only_toml}'\n")
        apps.save_app(self.ctx, {"name": "record-only", "title": "r", "kind": "your_folder", "folder": str(only_app)})
        self.no(self.spec(cwd=only_toml), "your own folder")
        self.no(self.spec(cwd=only_app), "your own folder")

    def test_the_thinkerer_itself(self):
        """X024: _claude is used in place."""
        itself = self.root / "itself"
        itself.mkdir()
        self.section("_claude", f"path = '{itself}'\n")
        self.ok(self.spec(cwd=itself))

    def test_folders_that_hold_every_app(self):
        """X024: the data root, copies\\ and projects\\ would give a run every app's files."""
        for place in (self.data, self.ctx.copies, self.ctx.projects_dir):
            with self.subTest(place.name):
                self.no(self.spec(cwd=place), "every app")
                self.no(self.spec(add_dirs=[place]), "every app")

    def test_a_path_that_is_not_whole(self):
        """X024: what can't be placed is a no."""
        self.no(self.spec(cwd=Path("relative")), "full")
        self.no(self.spec(writable=["relative.txt"]), "full")

    def test_a_rule_left_out(self):
        """X008, X055: every rule run_deny gives for the app's folders."""
        spec = self.on()
        self.no(replace(spec, deny=[]), "hush", "lacks")
        for n in range(len(spec.deny)):
            with self.subTest(spec.deny[n]):
                self.no(replace(spec, deny=spec.deny[:n] + spec.deny[n + 1:]), "lacks")

    def test_publishing_left_out(self):
        """X009: a run with a shell needs the publishing commands denied."""
        spec = self.on("demo", tools=["Read", "Bash"])
        self.no(replace(spec, deny=reads.run_deny(self.ctx, "demo", None, commands=False)), "lacks")
        self.ok(spec)

    def test_only_the_apps_folders_are_anchored(self):
        """X055: ideas\\ and a reply's folder ask for no anchors of their own; the app's records do."""
        records = self.data / "projects" / "hush"
        records.mkdir(parents=True, exist_ok=True)
        self.ok(self.on(add_dirs=[self.data / "ideas"]))
        self.ok(self.on(add_dirs=[records]))
        self.no(self.on(add_dirs=[records], deny=self.on().deny), "lacks")

    def test_the_works_rules(self):
        """X055: meta's work brings its never_read."""
        self.work(never_read=["notes/"])
        spec = self.on(meta={"player": "claude", "app": "hush", "work": "one"})
        self.ok(spec)
        self.no(replace(spec, deny=self.on().deny), "lacks")
        self.no(replace(spec, meta={"player": "claude", "app": "hush", "work": "gone"}), "rules")
        self.no(replace(spec, meta={"player": "claude", "app": "hush", "work": 3}), "checked")

    def test_an_app_the_spec_does_not_name(self):
        """X008: the folders say which app a run is about."""
        nobody = {"player": "claude"}
        for name, spec in {"cwd": self.spec(cwd=self.hush, meta=nobody),
                           "add_dirs": self.spec(add_dirs=[self.hush], meta=nobody),
                           "writable": self.spec(writable=[str(self.hush / "main.py")], meta=nobody),
                           "wrap up": self.spec(wrap_up_writable=[str(self.hush / "main.py")], meta=nobody),
                           "records": self.spec(add_dirs=[self.data / "projects" / "hush"], meta=nobody)}.items():
            with self.subTest(name):
                (self.data / "projects" / "hush").mkdir(parents=True, exist_ok=True)
                self.no(spec, "hush", "lacks")
        self.no(self.spec(meta={"player": "claude", "app": "hush"}), "lacks")
        self.no(self.spec(meta={"player": "claude", "app": 7}), "name")

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_records_that_are_a_link(self):
        """X024: an app whose records lead elsewhere is one nobody can check."""
        junction(self.data / "projects" / "odd", self.root / "away")
        self.no(self.spec(add_dirs=[self.data / "projects" / "odd"]), "odd")

    def test_another_family(self):
        """X024: a strict app is Claude's, unless the user said otherwise."""
        for name, meta in {"gemini": {"player": "gemini"}, "agy": {"player": "agy_claude"}, "none": {}}.items():
            with self.subTest(name):
                self.no(self.on(meta={"app": "hush", **meta}), "only Claude")
                self.ok(self.on("demo", meta={"app": "demo", **meta}))

    def test_allow_gemini_and_gemini_checks(self):
        """X024: allow_gemini for the other runs, gemini_checks for the check runs, and only a true yes."""
        def meta(phase):
            return {"player": "gemini", "app": "hush", "phase": phase}

        self.section_key("allow_gemini = true\n")
        self.ok(self.on(meta=meta("execute")))
        for phase in ("plan_check", "brief_check", "final_check"):
            self.no(self.on(meta=meta(phase)), "only Claude")
        self.section_key("gemini_checks = true\n")
        for phase in ("plan_check", "brief_check", "final_check"):
            self.ok(self.on(meta=meta(phase)))
        self.no(self.on(meta=meta("execute")), "only Claude")
        for said, why in (('allow_gemini = true\ngemini_checks = "never"\n', "rule about the code"),
                          ('allow_gemini = "yes"\n', "only Claude"), ("allow_gemini = 1\ngemini_checks = 1\n", "only Claude")):
            self.section_key(said)
            self.no(self.on(meta=meta("execute")), why)
            self.no(self.on(meta=meta("plan_check")), why)

    def section_key(self, lines: str) -> None:
        files.write_text(self.data / "projects.toml", "")
        self.section("hush", f"privacy = \"strict\"\nextra_deny = [\"Read(*.csv)\"]\n{lines}")

    def test_the_switches_of_an_app_without_an_entry(self):
        """X024: its allow_gemini stands in rules.json."""
        files.write_text(self.data / "projects.toml", "")
        records = self.data / "projects" / "hush"
        self.file(records / "rules.json", '{"rules": {"privacy": "strict", "allow_gemini": true}}')
        self.ok(self.about(meta={"player": "gemini", "app": "hush"}))
        self.file(records / "rules.json", '{"rules": {"privacy": "strict"}}')
        self.no(self.about(meta={"player": "gemini", "app": "hush"}), "only Claude")

    def test_the_open_internet(self):
        """X024: no strict run may reach any site."""
        self.no(self.on(network={"allowedDomains": ["*"]}), "hush", "any site")
        self.no(self.on(network={"allowedDomains": ["pypi.org", "*"]}), "any site")
        self.ok(self.on(network={"allowedDomains": ["*.example.com"]}))
        self.ok(self.on("demo", network={"allowedDomains": ["*"]}))
        self.no(self.on(network={"allowedDomains": 5}), "checked")

    def test_a_copy_being_made_again(self):
        """X024: refresh_copy holds every run; an app.json that can't be read holds them too."""
        path = self.data / "projects" / "demo" / "app.json"
        kept = files.read_json(path, {})
        files.write_json(path, {**kept, "refresh_copy": False})
        self.ok(self.on("demo"))
        files.write_json(path, {**kept, "refresh_copy": True})
        self.assertEqual(reads.guard(self.ctx, self.on("demo")),
                         "The copy of demo is being made again under its new privacy.")
        for text in ("{", "[]"):
            path.write_text(text, encoding="utf-8")
            self.no(self.on("demo", deny=["x"]), "demo", "checked")

    def test_rules_that_cannot_be_read(self):
        """S001: no run on that app, whatever the spec says; a run about no app goes on."""
        spec, other = self.on(), self.on("demo")
        self.file(self.data / "projects" / "hush" / "rules.json", "{")
        self.no(spec, "rules of hush")
        self.ok(other)
        self.ok(self.spec())

    def test_projects_toml_that_cannot_be_read(self):
        """S001: then nobody knows your folders, so nothing starts."""
        spec = self.spec()
        files.write_text(self.data / "projects.toml", "[projects")
        self.no(spec, "projects.toml")

    def test_a_folder_in_projects_toml_that_is_no_folder_path(self):
        """S001: a path that isn't text, or isn't whole, or a section that isn't a table."""
        kept = files.read_text(self.data / "projects.toml")
        for body in ("path = 5\n", "path = 'relative'\n", "folder = 5\n"):
            files.write_text(self.data / "projects.toml", kept + f"[projects.odd]\n{body}")
            self.no(self.spec(), "placed")
        files.write_text(self.data / "projects.toml", kept + "[projects]\nodd = 5\n")
        self.no(self.spec(), "projects.toml")

    def test_a_check_that_fails_says_no(self):
        """X024: an error inside the look is a no, without a file in it."""
        with mock.patch.object(reads, "_known", side_effect=KeyError("C:/secret-name")):
            why = self.no(self.spec(meta={"player": "claude", "app": "hush"}), "hush")
        self.assertNotIn("secret-name", why)

    def test_a_refusal_names_no_file(self):
        """X024: the app and the reason, never a file."""
        self.file(self.hush / "secret-name.csv")
        for spec in (self.on(), self.spec(cwd=self.yours / "demo" / "secret-name")):
            self.assertNotIn("secret-name", self.no(spec))


class GroupCheck(Bed):
    """M4, M5 and M6 of G5's group check: what `guard` asks beside the folders' data."""

    def normal(self, *deny: str) -> Path:
        """demo with the rules `deny`, one work with files never read; its records."""
        files.write_text(self.data / "projects.toml", "")
        self.section("demo", f"path = '{self.yours / 'demo'}'\nextra_deny = {list(deny)}\n".replace("'Read", '"Read')
                     .replace(")'", ')"'))
        self.work("demo", "w1", never_read=["secret.csv"])
        return self.data / "projects" / "demo"

    def test_the_records_bring_the_rules_of_every_work(self):
        """M4: the records (or their work folder) given whole: each work's never_read, and the app's anchored rules in the
        code folders, those still to come too."""
        records = self.normal("Read(/raw_data/**)")
        for given in (records, records / "work"):
            base = claude.rule_path(records)
            spec = self.on("demo", cwd=self.data / "state" / "run", add_dirs=[given])
            self.ok(spec)
            wanted = ["Read(**/secret.csv)", f"Read({base}/work/w1/repo/**/secret.csv)",
                      f"Read({base}/work/w1/repo/raw_data/**)", f"Read({base}/work/*/app/raw_data/**)",
                      f"Read({base}/work/requests/raw_data/**)"]
            for rule in wanted:
                with self.subTest(rule, given=given.name):
                    self.assertIn(rule, spec.deny)
                    self.no(replace(spec, deny=[r for r in spec.deny if r != rule]), "lacks")

    def test_a_folder_of_one_work_brings_its_rules(self):
        """M4: the path says which work it is, when the run doesn't; a path it may write says it too."""
        repo = self.normal() / "work" / "w1" / "repo"
        repo.mkdir()
        spec = self.on("demo", cwd=repo)
        self.ok(spec)
        for rule in ("Read(**/secret.csv)", f"Read({claude.rule_path(repo)}/**/secret.csv)"):
            self.assertIn(rule, spec.deny)
            self.no(replace(spec, deny=[r for r in spec.deny if r != rule]), "lacks")
        writes = self.on("demo", writable=[str(repo / "main.py")])
        self.no(writes, "lacks")
        self.ok(replace(writes, deny=reads.run_deny(self.ctx, "demo", "w1", commands=False)))

    def test_a_reply_has_all_of_it(self):
        """M4: what the guard asks for the records is no more than a reply is given, for a strict app and a normal one."""
        self.normal("Read(/raw_data/**)", "Read(*.csv)")
        self.section("hush", 'privacy = "strict"\nextra_deny = ["Read(*.csv)", "Read(/raw/**)"]\n')
        self.work(never_read=["notes/"])
        self.file(self.work() / "repo" / "a.csv")
        if os.name == "nt":
            junction(self.data / "projects" / "hush" / "shortcut", self.yours / "hush")
            junction(self.data / "projects" / "hush" / "attachments" / "far", self.root / "away")
        for app in ("demo", "hush"):
            given, deny = reads.reply_reads(self.ctx, app)
            self.assertEqual(len(given), 2)
            self.ok(self.spec(add_dirs=given, deny=deny, meta={"player": "claude", "app": app}))

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_link_anywhere_in_a_strict_apps_records(self):
        """M4: also outside the work folders; closed by a rule for it or a folder around it, it is fine without a shell."""
        records = self.data / "projects" / "hush"
        link = records / "attachments" / "shortcut"
        junction(link, self.yours / "hush")
        spec = self.about(add_dirs=[records])
        self.no(spec, "a link")
        name, around = reads._forms(link)[0], reads._forms(link.parent)[0]
        for one in (f"Read({name})", f"Read({name}/**)", "Read(/**)"):          # a link to a file is itself, one to a folder what is in it
            self.no(replace(spec, deny=[*spec.deny, one]), "a link")
        for closed in ([*spec.deny, f"Read({name})", f"Read({name}/**)"], [*spec.deny, f"Read({around}/**)"]):
            self.ok(replace(spec, deny=closed))
        shell = self.about(add_dirs=[records], tools=["Read", "Bash"])
        self.no(replace(shell, deny=[*shell.deny, *closed]), "a link")
        self.no(self.about(add_dirs=[link.parent]), "a link")
        junction(records / "far", self.root / "elsewhere")
        self.no(self.about(add_dirs=[records / "far"]), "a link")                       # the folder given is one itself
        os.rmdir(records / "far")
        junction(self.data / "projects" / "demo" / "shortcut", self.root / "away")
        self.ok(self.about("demo", add_dirs=[self.data / "projects" / "demo"]))          # a normal app
        os.rmdir(link)
        junction(link, records / "proposals")                 # it stays in the records, where no rule reaches
        files.write_text(self.data / "projects.toml", "")
        self.section("hush", 'privacy = "strict"\nextra_deny = ["Read(/raw/**)"]\n')
        self.ok(self.about(add_dirs=[records]))

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_link_in_what_the_user_attached(self):
        """M4: the files there don't count, a link does, however deep."""
        kept = self.data / "ideas" / "attachments" / "an-idea"
        self.file(kept / "sub" / "a.csv")
        self.ok(self.about(cwd=self.data / "ideas"))
        junction(kept / "sub" / "shortcut", self.yours / "hush")
        self.no(self.about(cwd=self.data / "ideas"), "a link")

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_link_out_of_the_folders_of_another_family(self):
        """Whether its program follows a link isn't known; Claude Code refuses one that leads out of its folders."""
        ideas_, link = self.data / "ideas", self.data / "ideas" / "sub" / "shortcut"
        other = {"player": "gemini"}
        self.ok(self.spec(cwd=ideas_, meta=other))
        for target, fine in ((self.data / "projects" / "hush", False), (self.yours / "demo", False),
                             (self.data / "state", False), (self.data / "state" / "run", False), (self.data, False),
                             (self.yours, False), (ideas_ / "proposals", True), (self.root / "elsewhere", True)):
            with self.subTest(target.name):
                junction(link, target)
                spec = self.spec(cwd=ideas_, meta=other)
                if fine:
                    self.ok(spec)
                else:
                    self.no(spec, "a link")
                self.ok(self.spec(cwd=ideas_, meta={"player": "claude"}))
                os.rmdir(link)
        junction(link, self.ctx.copies / "demo")                                    # to a folder it is given anyway
        self.ok(self.on("demo", cwd=ideas_, add_dirs=[self.ctx.copies / "demo"], meta={**other, "app": "demo"}))
        self.no(self.spec(cwd=ideas_, meta=other), "a link")

    def only(self, *deny: str) -> Path:
        """hush, strict, with the rules `deny` and no others; its records."""
        files.write_text(self.data / "projects.toml", "")
        listed = ", ".join(f'"{rule}"' for rule in deny)
        self.section("hush", f"path = '{self.yours / 'hush'}'\nprivacy = \"strict\"\nextra_deny = [{listed}]\n")
        return self.data / "projects" / "hush"

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_link_to_what_the_run_isnt_given(self):
        """Fix check M4: a link that stays in the records but leads out of the folder the run was given; whether it holds data
        is asked of what is given only, so nobody looked."""
        for deny in (["Read(*.mat)"], ["Read(/raw/**)"], []):
            records = self.only(*deny)
            self.file(records / "work" / "w1" / "repo" / "data.mat")
            for given in (self.work(work="w2"), records / "sub"):
                with self.subTest(given=given.name, deny=deny):
                    junction(given / "shortcut", records / "work" / "w1" / "repo")
                    for tools in (["Read"], ["Read", "Bash"]):
                        spec = self.about(cwd=given, tools=tools)
                        self.no(spec, "a link")
                        closed = reads._link_rules(self.ctx, given, reads._links(given, ()), [given], spec.deny)
                        (self.no if "Bash" in tools else self.ok)(replace(spec, deny=[*spec.deny, *closed]))
                    os.rmdir(given / "shortcut")
                    self.ok(self.about(cwd=given))

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_link_counts_by_the_folders_given(self):
        """Fix check M4: it may lead anywhere in the folder that is given, and in the one around it when that is given too."""
        records = self.only("Read(/raw/**)")
        inside, w2 = records / "proposals", self.work(work="w2")
        junction(w2 / "near", w2 / "notes")
        self.ok(self.about(cwd=w2))
        junction(w2 / "far", inside)
        self.no(self.about(cwd=w2), "a link")
        self.ok(self.about(cwd=w2, add_dirs=[records]))
        self.no(self.about(cwd=w2, add_dirs=[inside]), "a link")            # beside it: closed, as a reply closes one to the copy
        given, deny = reads.reply_reads(self.ctx, "hush")
        self.ok(self.spec(add_dirs=given, deny=deny, meta={"player": "claude", "app": "hush"}))

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_link_to_a_code_folder_that_is_closed(self):
        """Fix check NF7: a code folder with a link in it is closed whole, so a link to that folder is another way in."""
        records = self.only()
        repo = self.work(work="w1") / "repo"
        junction(repo / "away", self.root / "outside")
        junction(records / "attachments" / "shortcut", repo)
        spec = self.about(add_dirs=[records])
        closed = [*spec.deny, *(f"Read({form}/**)" for form in reads._forms(repo))]
        self.no(replace(spec, deny=closed), "a link")
        name = reads._forms(records / "attachments" / "shortcut")[0]
        self.ok(replace(spec, deny=[*closed, f"Read({name})", f"Read({name}/**)"]))
        given, deny = reads.reply_reads(self.ctx, "hush")
        self.ok(self.spec(add_dirs=given, deny=deny, meta={"player": "claude", "app": "hush"}))

    def test_a_shell_by_its_switch_alone(self):
        """Fix check M4: another family has its terminal by `shell`, without a tool named Bash; no Read rule holds it."""
        self.assertEqual([reads.has_commands(self.spec(**more)) for more in
                          ({}, {"shell": True}, {"tools": ["Read", "Bash"]})], [False, True, True])
        records = self.data / "projects" / "hush"
        repo = self.work() / "repo"
        self.file(repo / "a.csv")
        closed = [f"Read({form}/**)" for form in reads._forms(repo)]
        spec = self.about(cwd=records)
        self.ok(replace(spec, deny=[*spec.deny, *closed]))
        shell = self.about(cwd=records, shell=True)
        self.no(replace(shell, deny=[*shell.deny, *closed]), "data")
        plain = reads.run_deny(self.ctx, "demo", None, commands=False)
        self.no(self.on("demo", shell=True, deny=plain), "lacks")
        self.ok(self.on("demo", shell=True))

    def test_the_rules_of_a_work_whose_folder_is_given(self):
        """Fix check M5: a run that only reads in a work, and doesn't say which, follows that work's rules too."""
        self.work("demo", "w1", commands=False, internet="none")
        self.work("demo", "w2")
        rules.change(self.ctx, "demo", "internet", "open")
        records = self.data / "projects" / "demo"
        repo = records / "work" / "w1" / "repo"
        (repo / "sub").mkdir(parents=True)
        shell: dict[str, Any] = {"tools": ["Read", "Bash"], "network": {"allowedDomains": ["*"]}}
        self.ok(self.on("demo", **shell))
        self.ok(self.on("demo", cwd=records / "work" / "w2", **shell))
        places = {"cwd": {"cwd": repo}, "deeper": {"cwd": repo / "sub"}, "add_dirs": {"add_dirs": [repo.parent]},
                  "every work": {"add_dirs": [records / "work"]}, "the records": {"add_dirs": [records]},
                  "another work": {"cwd": records / "work" / "w2", "add_dirs": [repo], "meta": {
                      "player": "claude", "app": "demo", "work": "w2"}}}
        if os.name == "nt":
            junction(self.data / "state" / "door", repo)
            places["a link"] = {"add_dirs": [self.data / "state" / "door"]}
        for name, more in places.items():
            with self.subTest(name):
                deny = reads.run_deny(self.ctx, "demo", more.get("meta", {}).get("work"), commands=True,
                                      folders=[more.get("cwd", self.demo), *more.get("add_dirs", [])])
                self.no(self.on("demo", **{**shell, **more, "deny": deny}), "commands")
                self.ok(self.on("demo", **more, deny=deny))                             # it reads, and that is all
                self.ok(self.on("demo", tools=["Read", "Bash"], shell_allow=phases.AUDIT_SHELL_ALLOW, **more, deny=deny))
        files.write_json(repo.parent / "rules.json", {"rules": {"internet": "none"}})
        other = {"player": "gemini", "app": "demo"}
        sites = {"network": {"allowedDomains": ["api.example.org"]}, "meta": other}
        self.ok(self.on("demo", **sites))
        self.no(self.on("demo", cwd=repo, **sites), "every site")
        self.no(self.on("demo", cwd=repo, **shell), "every site")

    def test_the_apps_own_rules_when_all_of_it_is_given(self):
        """Fix check M5: a work may have more than its app; a run that is given the whole app has the app's."""
        self.work("demo", "w1", commands=True)
        rules.change(self.ctx, "demo", "commands", False)
        records = self.data / "projects" / "demo"
        meta = {"player": "claude", "app": "demo", "work": "w1"}
        self.ok(self.on("demo", cwd=records / "work" / "w1", tools=["Read", "Bash"], meta=meta))
        for given in (records, records / "work"):
            self.no(self.on("demo", cwd=records / "work" / "w1", add_dirs=[given], tools=["Read", "Bash"], meta=meta), "commands")

    def test_the_programs_talks_and_drawings(self):
        """M6: no data of a strict app where the program keeps them; one of the same kind anywhere else in ideas\\ is."""
        files.write_text(self.data / "projects.toml", "")
        self.section("hush", 'privacy = "strict"\nextra_deny = ["Read(*.jsonl)", "Read(*.png)"]\n')
        ideas_ = self.data / "ideas"
        self.file(ideas_ / "timelines" / "an-idea.jsonl")
        self.file(ideas_ / "wishes" / "an-idea" / "a.png")
        self.ok(self.about(cwd=ideas_))
        self.ok(self.about(writable=[str(ideas_ / "wishes" / "an-idea" / "b.png")]))
        for where in ("a.jsonl", "timelines/a.png", "timelines/deep/a.jsonl", "wishes/a.png", "wishes/x/a.jsonl",
                      "wishes/x/y/a.png", "proposals/a.png"):
            with self.subTest(where):
                self.no(self.about(writable=[str(ideas_ / where)]), "data")
                made = self.file(ideas_ / where)
                self.no(self.about(cwd=ideas_), "data")
                made.unlink()

    def test_rules_that_became_stricter_since_the_spec_was_built(self):
        """M5: commands, the internet and the sites as they are now, for a run with commands."""
        for kind, value in (("commands", False), ("internet", "none"), ("sites", [])):
            with self.subTest(kind):
                for where in (None, "one"):
                    self.work("demo", "one")
                    rules.change(self.ctx, "demo", "sites", ["api.example.org"], work=where)
                    network = rules.network(rules.effective(self.ctx, "demo", "one"), rules.BUILD_HOSTS)
                    spec = self.on("demo", tools=["Read", "Bash"], shell=True, ubuntu=True, network=network,
                                   meta={"player": "claude", "app": "demo", "work": "one"})
                    self.ok(spec)
                    rules.change(self.ctx, "demo", kind, value, work=where)
                    self.no(spec, "no longer")
                    for name in (kind, "sites"):
                        rules.reset(self.ctx, "demo", name, work=where)

    def test_the_open_internet_taken_away(self):
        """M5: a run with every site after the app got package downloads only."""
        rules.change(self.ctx, "demo", "internet", "open")
        spec = self.on("demo", tools=["Read", "Bash"], network={"allowedDomains": ["*"]})
        self.ok(spec)
        rules.change(self.ctx, "demo", "internet", "packages")
        self.no(spec, "no longer")

    def test_what_an_ordinary_run_has(self):
        """M5: the hosts of what the app becomes, an address on this PC, an audit's own commands while commands are off,
        and a family whose page tool goes by the same list."""
        shell = {"tools": ["Read", "Bash"], "shell": True}
        packages = rules.network(rules.effective(self.ctx, "demo"), rules.BUILD_HOSTS)
        self.ok(self.on("demo", network=packages, **shell))
        self.ok(self.on("demo", network={"allowedDomains": ["localhost"]}, **shell))
        self.no(self.on("demo", network={"allowedDomains": ["elsewhere.example.org"]}, **shell), "every site")
        other = {"player": "gemini", "app": "demo"}
        self.ok(self.on("demo", network=packages, meta=other))
        self.no(self.on("demo", network={"allowedDomains": ["elsewhere.example.org"]}, meta=other), "every site")
        rules.change(self.ctx, "demo", "commands", False)
        audit = {"tools": ["Read", "Bash"], "shell_allow": phases.AUDIT_SHELL_ALLOW}
        self.ok(self.on("demo", **audit))
        self.no(self.on("demo", **{**audit, "shell_allow": [*phases.AUDIT_SHELL_ALLOW, "make .*"]}), "commands")
        self.no(self.on("demo", tools=["Read", "Bash"]), "commands")
        self.ok(self.on("demo"))


class EveryRun(Bed):
    """The real spec of each kind of run there is so far, on a strict fixture app, passes."""

    def setUp(self):
        super().setUp()
        self.file(self.data / "projects" / "hush" / "work" / "one" / "rules.json", '{"rules": {"never_read": ["n/"]}}')
        files.write_text(self.data / "ideas" / "inbox.md", "# Inbox\n\n## Your ideas\n\n- What `hush` could show\n")

    def built(self, task: Task) -> RunSpec:
        spec = phases.build_spec(self.ctx, phases.REGISTRY.get(task.phase), task, failures=0)
        self.assertIsNone(reads.guard(self.ctx, spec))
        self.assertNotIn(CANARY, spec.prompt)
        return spec

    def test_propose(self):
        """X024: a proposal whose line names the strict app."""
        task, = [t for t in proposal.FLOW.tasks(self.ctx, self.ctx.config, NOW) if t.kind == "propose"]
        self.assertIn(self.hush, self.built(task).add_dirs)

    def test_revise(self):
        """X024: a revision of an app's own proposal."""
        path = self.data / "projects" / "hush" / "proposals" / "the-week.md"
        files.write_text(path, "# The week\nStatus: REVISE\nOrigin: Your ideas\nInbox line: \"The week\"\n"
                               "Priority:\nBecomes: page\n\n## Your notes\n- smaller\n")
        task, = [t for t in proposal.FLOW.tasks(self.ctx, self.ctx.config, NOW) if t.kind == "revise"]
        self.assertEqual(self.built(task).meta["app"], "hush")

    def test_the_guesses_and_the_pretend_user(self):
        """X024: guess, line-up and pretend run without folders."""
        for run, step in (("guess", 1), ("lineup", 0), ("pretend", 0)):
            with self.subTest(run):
                self.built(Task("wishes", "a line", 1.0, target="k", phase=run, step=step, data={"line": "a line"}))

    def test_suggest(self):
        """X024: ideas for the shelf."""
        self.built(Task("suggest", "ideas", 1.0, target="asked", phase="suggest"))

    def test_taste(self):
        """X024: the taste run."""
        self.built(Task("taste", "taste", 1.0, phase="taste", data={"upto": NOW, "section": ""}))

    def test_learn(self):
        """X024: learning from use, which is about no strict app."""
        self.built(Task("learn", "learn", 1.0, phase="learn", data={"sums": []}))

    def test_reply_and_play(self):
        """X024: a reply on the strict app, and playing an idea's app."""
        folder = self.data / "state" / "reply" / "x"
        folder.mkdir(parents=True)
        seq = timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "hello"}, app="hush")
        spec = reply.spec(self.ctx, lanes.Owner(app="hush"), [seq], self.ctx.config, folder)
        self.assertEqual(spec.meta["player"], "claude")
        self.assertIsNone(reads.guard(self.ctx, spec))
        key = ideas.idea_key("a game")
        files.write_text(self.data / "ideas" / "inbox.md", "# Inbox\n\n## Your ideas\n\n- a game\n")
        asked = timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "go", "way": "play"}, idea=key)
        play = wishes._play_spec(self.ctx, lanes.Owner(idea=key), [asked], self.ctx.config, folder)
        self.assertEqual(play.meta["player"], "claude")
        self.assertIsNone(reads.guard(self.ctx, play))


class Asked(Bed):
    def world(self, started: list[RunSpec]) -> trigger.World:
        def claude_run(ctx, spec, cfg, **given):
            started.append(spec)
            raise OSError("no run in this test")

        usage.save(self.ctx.state, Reading(Window(50.0, NOW + 7200), Window(10.0, NOW + 260_000), NOW))
        return trigger.World(online=lambda: True, last_activity=lambda ctx: None, probe=lambda ctx: (None, "no"),
                             claude_run=claude_run, gemini_read=lambda: None, notify=lambda *a: True)

    def test_the_pass_has_the_guard(self):
        """X024: it is one of the checks before every run."""
        self.assertIn(reads.guard, registry.hooks().env_checks)

    def test_a_check_that_raises_is_a_no(self):
        """X024: a fault in a check is a problem."""
        def bad(ctx, spec):
            raise KeyError("x")

        found = [p for _n, p in trigger.flow_checks(self.ctx, self.spec(), trigger.Hooks(env_checks=[bad]))]
        self.assertEqual(len(found), 1)
        self.assertIn("KeyError", found[0])

    def test_a_reply_without_hooks_takes_the_registrys(self):
        """X024: there is no way to start a reply without the last look."""
        started: list[RunSpec] = []
        world = self.world(started)
        checked: list[RunSpec] = []
        hooks = trigger.Hooks(env_checks=[lambda ctx, spec: checked.append(spec) or "no"])
        reply.send(self.ctx, lanes.Owner(app="demo"), "hello", spawn=lambda *a: None)
        with mock.patch.object(registry, "hooks", return_value=hooks):
            reply.run(self.ctx, "demo", None, world, lane_wait=0.0)
        self.assertEqual((len(checked), len(started)), (1, 0))
        self.assertEqual([p for p in (self.data / "state" / "reply").iterdir()], [])

    def test_a_reply_whose_rules_the_guard_cannot_read(self):
        """S001: the real guard stops it, and the conversation says so."""
        started: list[RunSpec] = []
        reply.send(self.ctx, lanes.Owner(app="demo"), "hello", spawn=lambda *a: None)
        path = self.data / "projects" / "demo" / "app.json"
        files.write_json(path, {**files.read_json(path, {}), "refresh_copy": True})
        reply.run(self.ctx, "demo", None, self.world(started), lane_wait=0.0)
        self.assertEqual(started, [])
        self.assertIn(reply.FAILED, [e.get("text") for e in timeline.read(self.ctx, app="demo")])


class Warm(Bed):
    def test_the_passs_ping_asks_the_flows_checks(self):
        """X024: the pass hands its checks to the keeping warm."""
        from thinkerer.engine import bases
        seen: list[Any] = []
        hooks = trigger.Hooks(env_checks=[lambda ctx, spec: None, lambda ctx, spec: "no"])
        p = trigger.Pass(self.ctx, None, hooks, trigger.World(), False, cfg=self.ctx.config)
        with mock.patch.object(bases, "keep_warm", side_effect=lambda *a, **kw: seen.append(kw["check"]) or []):
            trigger._warm(p, NOW)
        self.assertEqual(seen[0](self.spec()), "no")

    def test_a_ping_that_is_refused_is_not_sent(self):
        """X024: keeping a shared start warm is a run too; refused, nothing is sent and the start stays."""
        from thinkerer.engine import bases
        from thinkerer.store import work as work_store
        folder = self.work("demo")
        files.write_json(folder / "item.json", {"id": "one", "app": "demo", "kind": "app", "proposal": "one.md"})
        work = work_store.load_work(self.ctx, "demo", "one")
        base = {"id": "1", "model": "sonnet", "brief": "steps-01-02", "used": NOW, "created": NOW}
        sent: list[RunSpec] = []

        def run(spec: RunSpec) -> RunResult:
            sent.append(spec)
            return RunResult("20261220-000001-warm", "finished", NOW, NOW + 1, session_id="2")

        got = bases.warm_base(self.ctx, work, base, self.ctx.config, run=run, title="t",
                              check=lambda spec: "no")
        self.assertIsNone(got)
        self.assertEqual(sent, [])
        self.assertIsNotNone(bases.warm_base(self.ctx, work, base, self.ctx.config, run=run, title="t"))


if __name__ == "__main__":
    unittest.main()
