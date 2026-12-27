"""Which files a run may read and the last look before it (step 39, flows\\reads.py), beside the acceptance tests.
Every name here is made up, and no run starts."""
from __future__ import annotations

import support  # noqa: F401

import ctypes
import logging
import os
import subprocess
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
from thinkerer.flows import proposal, reads, registry, reply, rules, wishes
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

    def test_what_the_apps_own_builds_made(self):
        """X024, and the user on 2026-12-27: a file that a run made and committed since the baseline is none of the user's, nor
        is one of an installed package; one that lies there otherwise is."""
        work = self.work()
        repo = work / "repo"
        self.file(repo / "kept.csv")
        support.git("init", "-q", cwd=repo)
        for message in ("baseline", "step 1"):
            support.git("add", "-A", cwd=repo)
            support.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", message, cwd=repo)
            if message == "baseline":
                base = support.git("rev-parse", "HEAD", cwd=repo).stdout.strip()
                self.file(repo / "tests" / "made-up.csv")
        for place in (".venv/lib", "node_modules/x", ".git"):
            self.file(repo / place / "theirs.csv")
        files.write_json(work / "item.json", {"kind": "repo", "baseline": base})
        self.assertEqual(reads.data_in(self.ctx, "hush", work), ["repo/kept.csv"])          # there before the first run
        self.file(repo / "tests" / "mine.csv")
        self.assertEqual(reads.data_in(self.ctx, "hush", work), ["repo/kept.csv", "repo/tests/mine.csv"])
        for name in ("kept.csv", "tests/mine.csv"):
            (repo / name).unlink()
        self.ok(self.on(cwd=work))


    def test_made_without_a_baseline(self):
        """Work from v1 has no baseline: all of a new app is its runs' own, and of a project only what came after its base
        commit, which is the user's. What a run noted (`made_now`) counts for both."""
        for kind, folder, want in (("app", "app", []), ("repo", "repo", ["repo/kept.csv"])):
            work = self.work(work=kind)
            code = work / folder
            self.file(code / "kept.csv")
            support.git("init", "-q", cwd=code)
            support.git("add", "-A", cwd=code)
            support.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "all", cwd=code)
            base = support.git("rev-parse", "HEAD", cwd=code).stdout.strip()
            files.write_json(work / "item.json", {"kind": kind, **({"base_commit": base} if kind == "repo" else {})})
            self.assertEqual(reads.data_in(self.ctx, "hush", work), want)
            self.file(code / "out" / "test.csv")
            self.assertEqual(reads.made_now(self.ctx, "hush", work), ["kept.csv", "out/test.csv"] if want else ["out/test.csv"])
            files.write_json(work / "item.json", {**files.read_json(work / "item.json", {}), "made": ["out/test.csv"]})
            self.assertEqual(reads.data_in(self.ctx, "hush", work), want)

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_linked_folder_is_not_looked_into(self):
        outside = self.data / "elsewhere"
        self.file(outside / "theirs.csv")
        junction(self.hush / "linked", outside)
        self.assertEqual(list(reads.data_files(self.hush, ["**/*.csv"])), [])


class Guard(Bed):
    def test_only_a_link_or_the_real_name_names_an_app(self):
        """X024: an 8.3 spelling of an app's folder isn't a second app."""
        long = self.ctx.copies / "a-rather-long-app-name"
        long.mkdir()
        buffer = ctypes.create_unicode_buffer(1024)
        if os.name != "nt" or not ctypes.windll.kernel32.GetShortPathNameW(str(long), buffer, 1024) \
                or buffer.value.casefold() == str(long).casefold():
            self.skipTest("this disk gives no short names")
        self.assertEqual(list(reads._owners(self.ctx, self.ctx.copies / Path(buffer.value).name)), [long.name])

    def test_more_places_that_hold_data(self):
        """X023, X024: deeper in a code folder."""
        files.write_text(self.data / "projects.toml", "")
        self.section("hush", 'privacy = "strict"\nextra_deny = ["Read(/raw/**)", "Read(*.csv)", "Read(*.md)"]\n')
        self.file(self.work() / "repo" / "raw" / "deep" / "a.bin")
        self.no(self.about(add_dirs=[self.work() / "repo" / "raw" / "deep"]), "data")
        self.file(self.work() / "repo" / "sub" / "a.csv")
        self.no(self.about(add_dirs=[self.work() / "repo" / "sub"]), "data")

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
        """X024: in cwd and in add_dirs."""
        self.file(self.hush / "sub" / "secret-name.csv")
        why = self.no(self.on(), "hush", "data")
        self.assertNotIn("secret-name", why)
        self.no(self.about(add_dirs=[self.hush]), "data")
        self.no(self.about(cwd=self.hush / "sub"), "data")
        (self.hush / "sub" / "secret-name.csv").unlink()
        self.ok(self.on())

    def test_an_anchored_rule_in_a_folder_of_the_copy(self):
        """X023: a rule anchored at the app's top holds in a folder further down too."""
        files.write_text(self.data / "projects.toml", "")
        self.section("hush", 'privacy = "strict"\nextra_deny = ["Read(/raw/**)"]\n')
        self.file(self.hush / "raw" / "deep" / "a.bin")
        self.no(self.on(cwd=self.hush / "raw" / "deep"), "data")
        self.file(self.hush / "lib" / "raw" / "a.bin")
        self.ok(self.on(cwd=self.hush / "lib"))

    def test_the_records_of_a_strict_app(self):
        """X024: the code folders of the works a folder is in or holds; closed whole they are fine, unless there is a shell."""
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
                    closed = [*spec.deny, *(f"Read({form}/**)" for w in reads.work_rules(self.ctx, "hush")
                                            for place in reads._code_folders(w.folder) for form in reads._forms(place))]
                    self.ok(replace(spec, deny=closed))
                    shell = reads.run_deny(self.ctx, "hush", None, commands=True, folders=[given])
                    self.no(replace(spec, deny=[*shell, *closed], tools=["Read", "Bash"]), "data")
                data.unlink()

    def test_a_reply_that_closes_a_folder_with_data(self):
        """X024: what reply_reads gives for a strict app passes."""
        self.file(self.work() / "repo" / "a.csv")
        given, deny = reads.reply_reads(self.ctx, "hush")
        self.ok(self.spec(add_dirs=given, deny=deny, meta={"player": "claude", "app": "hush"}))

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
        """M4: the path says which work it is, when the run doesn't."""
        repo = self.normal() / "work" / "w1" / "repo"
        repo.mkdir()
        spec = self.on("demo", cwd=repo)
        self.ok(spec)
        for rule in ("Read(**/secret.csv)", f"Read({claude.rule_path(repo)}/**/secret.csv)"):
            self.assertIn(rule, spec.deny)
            self.no(replace(spec, deny=[r for r in spec.deny if r != rule]), "lacks")

    def test_a_reply_has_all_of_it(self):
        """M4: what the guard asks for the records is no more than a reply is given, for a strict app and a normal one."""
        self.normal("Read(/raw_data/**)", "Read(*.csv)")
        self.section("hush", 'privacy = "strict"\nextra_deny = ["Read(*.csv)", "Read(/raw/**)"]\n')
        self.work(never_read=["notes/"])
        self.file(self.work() / "repo" / "a.csv")
        for app in ("demo", "hush"):
            given, deny = reads.reply_reads(self.ctx, app)
            self.assertEqual(len(given), 2)
            self.ok(self.spec(add_dirs=given, deny=deny, meta={"player": "claude", "app": app}))

    def test_a_shell_by_its_switch_alone(self):
        """Fix check M4: another family has its terminal by `shell`, without a tool named Bash; no Read rule holds it."""
        self.assertEqual([reads.has_commands(self.spec(**more)) for more in
                          ({}, {"shell": True}, {"tools": ["Read", "Bash"]})], [False, True, True])
        records = self.data / "projects" / "hush"
        repo = self.work() / "repo"
        self.file(repo / "a.csv")
        closed = [f"Read({form}/**)" for place in reads._code_folders(repo.parent) for form in reads._forms(place)]
        spec = self.about(cwd=records)
        self.ok(replace(spec, deny=[*spec.deny, *closed]))
        shell = self.about(cwd=records, shell=True)
        self.no(replace(shell, deny=[*shell.deny, *closed]), "data")
        plain = reads.run_deny(self.ctx, "demo", None, commands=False)
        self.no(self.on("demo", shell=True, deny=plain), "lacks")
        self.ok(self.on("demo", shell=True))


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
        self.file(self.data / "projects" / "demo" / "rules.json", "{")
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
