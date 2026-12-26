"""What a new app becomes (`flows\\form.py`; G6 brief, step 41): the forms, their build environment, the hosts, the
pick and the end of a form run. v1's `test_buildenv.py` and the form cases of `test_lab.py`, ported. Throwaway folders only."""
import support  # noqa: F401

import os
import subprocess
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import phases, wsl
from thinkerer.flows import form, reads, rules
from thinkerer.store import files, journal
from thinkerer.store import work as work_store

GIT_BASH = Path(r"C:\Program Files\Git\bin\bash.exe")           # never WSL's bash.exe: that starts Ubuntu
FORM_MD = "# What you get: X\n\nPick: android, page\n\nA phone app, with a page for long edits.\n"


class Base(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        (self.root / "state").mkdir()
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.work = self.root / "projects" / "tuner" / "work" / "a-tuner"
        self.work.mkdir(parents=True)
        self.code = self.work / "app"
        self.code.mkdir()
        files.write_json(self.work.parent.parent / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here"})
        files.write_json(self.work / "item.json", {"id": "a-tuner", "app": "tuner", "kind": "app"})

    def eff(self, internet=None, privacy=None):
        eff = rules.effective(self.ctx, "tuner", "a-tuner")
        if internet:
            eff.values["internet"] = internet
        if privacy:
            eff.values["privacy"] = privacy
        return eff


class Network(Base):
    def test_a_page_gets_the_rules_as_they_are(self):
        """R002: a page's build step gets the internet rule unchanged."""
        for internet in rules.INTERNET:
            eff = self.eff(internet)
            eff.values["sites"] = ["a.org"]
            self.assertEqual(form.network(eff, ["page"]), rules.network(eff), internet)

    def test_package_downloads_take_the_build_sites(self):
        """R003: under "packages" an Android app reaches Google's Maven, Maven Central and Gradle's sites, a Windows program
        NuGet and Go's proxy; a strict app (packages) gets them too."""
        net = form.network(self.eff("packages"), ["page", "android"])
        self.assertTrue(net["strictAllowlist"])
        for host in [*rules.PACKAGE_HOSTS, *form.HOSTS["android"], "localhost"]:
            self.assertIn(host, net["allowedDomains"])
        self.assertNotIn("api.nuget.org", net["allowedDomains"])
        eff = self.eff("packages")
        eff.values["sites"] = ["a.org"]
        self.assertEqual(form.network(eff, ["windows"])["allowedDomains"],
                         sorted({*rules.PACKAGE_HOSTS, *form.HOSTS["windows"], "a.org"}))
        self.assertIn("maven.google.com", form.network(self.eff("packages", "strict"), ["android"])["allowedDomains"])
        self.assertEqual(form.HOSTS["android"][:2], ["dl.google.com", "maven.google.com"])
        self.assertEqual(form.HOSTS["windows"], ["api.nuget.org", "proxy.golang.org", "sum.golang.org"])

    def test_localhost_is_the_emulators_under_every_rule(self):
        """R004, R005: localhost for Android under every rule, never for Windows alone; none stays none, open stays open."""
        self.assertEqual(form.network(self.eff("none"), ["android", "windows"]),
                         {"allowedDomains": ["localhost"], "strictAllowlist": True})
        self.assertEqual(form.network(self.eff("none"), ["windows"]), {"allowedDomains": [], "strictAllowlist": True})
        self.assertEqual(form.network(self.eff("open"), ["android"]), {"allowedDomains": ["*", "localhost"]})
        self.assertEqual(form.network(self.eff("open"), ["windows"]), wsl.NETWORK_OPEN)
        self.assertNotIn("localhost", form.network(self.eff("packages"), ["windows"])["allowedDomains"])

    def test_a_step_of_an_android_app_passes_the_guard(self):
        """R003: the sites a build step of an Android app asks for are sites the last look (`reads.guard`) allows."""
        network = form.network(self.eff("packages"), ["android"])
        spec = phases.RunSpec("execute", "p", self.work, ["Read", "Bash"], "sonnet", None, [], [], "w", shell=True, ubuntu=True,
                              network=network, meta={"player": "claude", "app": "tuner", "work": "a-tuner"},
                              deny=reads.run_deny(self.ctx, "tuner", "a-tuner", commands=True, folders=[self.work]))
        self.assertIsNone(reads.guard(self.ctx, spec))
        self.assertIsNotNone(reads.guard(self.ctx, replace(spec, network={"allowedDomains": ["evil.example.org"]})))


class Env(Base):
    def test_a_page_gets_nothing(self):
        """B003: a page gets no build environment: no folder, no env file."""
        self.assertEqual(form.prepare(self.work, self.code, ["page"]), "")
        self.assertFalse((self.work / ".build-env").exists())

    def test_what_an_android_and_windows_run_gets(self):
        """B004, B005: the env script, the adb wrapper, emulator-ready and the forwarder, with LF line ends; every cache is in the
        code folder's .build-cache; env.sh's Ubuntu path comes back."""
        path = form.prepare(self.work, self.code, ["page", "android", "windows"])
        folder = self.work / ".build-env"
        self.assertEqual(path, wsl.to_linux(folder / "env.sh"))
        self.assertTrue(path.startswith("/mnt/"))
        for name in ("env.sh", "adbfwd.py", "bin/adb", "bin/emulator-ready"):
            self.assertNotIn(b"\r\n", (folder / name).read_bytes(), name)
        env = (folder / "env.sh").read_text(encoding="utf-8")
        self.assertIn(f"export BUILD_CACHE={wsl.to_linux(self.code / form.CACHE)}", env)
        self.assertIn(wsl.to_linux(folder / "bin"), env)
        for var in ("GRADLE_USER_HOME", "ANDROID_USER_HOME", "JAVA_TOOL_OPTIONS", "TMPDIR", "NUGET_PACKAGES",
                    "DOTNET_CLI_HOME", "GOCACHE", "GOPATH", "GOTOOLCHAIN=local", "XDG_RUNTIME_DIR",
                    "jdk.http.auth.tunneling.disabledSchemes=", "kotlin.compiler.execution.strategy=in-process"):
            self.assertIn(var, env)
        self.assertIn(wsl.to_linux(folder / "adbfwd.py"), (folder / "bin" / "adb").read_text(encoding="utf-8"))
        forwarder = (folder / "adbfwd.py").read_text(encoding="utf-8")
        self.assertIn("CONNECT localhost:5037", forwarder)
        compile(forwarder, "adbfwd.py", "exec")

    def test_the_setup_scripts_names_are_kept(self):
        """Z25: the env script and the emulator's script both read the profile the Ubuntu setup script writes."""
        setup = support.REPO / "runner" / "tools" / "setup_builds.sh"
        self.assertIn(form.PROFILE, setup.read_text(encoding="utf-8"))
        self.assertIn(f". {form.PROFILE}", form.env_script(self.work, self.code, ["android"]))

    def test_each_form_gets_only_its_own(self):
        """B006: .NET and NuGet for Windows, Java and Gradle for Android; a Windows-only build gets no adb."""
        env = form.env_script(self.work, self.code, ["windows"])
        self.assertIn("NUGET_PACKAGES", env)
        self.assertNotIn("JAVA_TOOL_OPTIONS", env)
        form.prepare(self.work, self.code, ["windows"])
        self.assertFalse((self.work / ".build-env" / "bin" / "adb").exists())
        env = form.env_script(self.work, self.code, ["android"])
        self.assertIn("JAVA_TOOL_OPTIONS", env)
        self.assertNotIn("NUGET_PACKAGES", env)

    def test_a_build_env_that_cannot_be_written_stops_the_run(self):
        """B004: a link where .build-env would be, or a write that fails, is a CantStart (no run, no try), never a crash."""
        with mock.patch.object(files, "safe", side_effect=files.UnsafePath("link in path")):
            with self.assertRaises(phases.CantStart):
                form.prepare(self.work, self.code, ["android"])
        (self.work / ".build-env").write_text("a file where the folder goes", encoding="utf-8")
        with self.assertRaises(phases.CantStart):
            form.prepare(self.work, self.code, ["windows"])

    @unittest.skipUnless(GIT_BASH.exists(), "needs Git Bash")
    def test_java_gets_the_sandboxs_proxy(self):
        """B007: sourcing env.sh gives Java the sandbox's HTTPS proxy, its temp folder in the cache and the daemon off; with
        no proxy only the temp folder."""
        work = self.root / "w"
        script = form.env_script(self.work, Path("C:/x/app"), ["android", "windows"]).replace(
            wsl.to_linux(Path("C:/x/app") / form.CACHE), work.as_posix())
        (self.root / "env.sh").write_bytes(script.encode())
        out = subprocess.run([str(GIT_BASH), "-c", '. "$1"; echo "J=$JAVA_TOOL_OPTIONS"; echo "T=$TMPDIR"; '
                              'cat "$GRADLE_USER_HOME/gradle.properties"', "sh", (self.root / "env.sh").as_posix()],
                             env={**os.environ, "HTTPS_PROXY": "http://u1:p%40ss@127.0.0.1:3128"}, capture_output=True, timeout=60)
        text = out.stdout.decode()
        for part in ("-Dhttp.proxyHost=127.0.0.1", "-Dhttps.proxyPort=3128", "-Dhttps.proxyUser=u1",
                     "-Dhttps.proxyPassword=p%40ss", "-Djdk.http.auth.tunneling.disabledSchemes= ",
                     f"-Djava.io.tmpdir={work.as_posix()}/tmp", "org.gradle.daemon=false"):
            self.assertIn(part, text)
        self.assertTrue((work / "tmp").is_dir())
        out = subprocess.run([str(GIT_BASH), "-c", '. "$1"; echo "J=$JAVA_TOOL_OPTIONS"', "sh",
                              (self.root / "env.sh").as_posix()],
                             env={k: v for k, v in os.environ.items() if k.lower() != "https_proxy"},
                             capture_output=True, timeout=60)
        self.assertIn(f"J=-Djava.io.tmpdir={work.as_posix()}/tmp", out.stdout.decode())

    def test_build_outputs_stay_out_of_history(self):
        """B002: only Android and Windows build; their outputs are left out of the history, a page's bin\\ isn't."""
        self.assertEqual(form.builds(["page"]), [])
        self.assertEqual(form.git_excludes(["page"]), [])
        both = form.git_excludes(["windows", "page", "android"])
        for pattern in ("build/", "*.apk", "bin/", "*.exe"):
            self.assertIn(pattern, both)


class BuildRule(Base):
    def test_the_step_is_told_how_to_build(self):
        """B008, Z26: how each chosen form is built and tried; a page's rules are unchanged; with commands never "no shell"."""
        eff = self.eff("packages")
        page = rules.commands_rule(self.ctx, eff, "app")
        self.assertEqual(rules.commands_rule(self.ctx, eff, "app", form.rule(["page"], "packages", "app")), page)
        both = rules.commands_rule(self.ctx, eff, "app", form.rule(["page", "android", "windows"], "packages", "app"))
        self.assertTrue(both.startswith(page + "\n- This idea becomes"))
        for words in ("an Android app (.apk) and a Windows program (.exe)", "`app/.build-cache/`", "`gradle",
                      "dotnet publish", "GOOS=windows", "Google's Maven", "NuGet", "`emulator-ready`", "adb install -r",
                      "am start -W", "screencap"):
            self.assertIn(words, both)
        win = form.rule(["windows"], "none", "repo")
        self.assertIn("can't download anything", win)
        self.assertNotIn("emulator", win)
        self.assertNotIn("{", form.rule(["android", "windows"], "packages", "app"))
        text = rules.exec_rules(self.ctx, eff, both)
        self.assertNotIn("You have no shell", text)
        self.assertIn("`emulator-ready`", text)


class Forms(Base):
    def test_the_chosen_forms(self):
        """B001: the forms of form.json in its order, unknown names and repeats dropped; anything unusable is a page."""
        self.assertEqual(form.chosen(self.work), ["page"])
        self.assertEqual(form.chosen(self.work / "missing"), ["page"])
        for bad in ("{not json", "[]", '"android"', '{"chosen": "android"}', '{"chosen": []}', '{"chosen": ["ios", 3, null]}', "{}"):
            files.write_text(self.work / "form.json", bad)
            self.assertEqual(form.chosen(self.work), ["page"], bad)
        files.write_json(self.work / "form.json", {"chosen": ["windows", "ios", "page", "windows", "android"]})
        self.assertEqual(form.chosen(self.work), ["windows", "page", "android"])

    def test_the_pick_line(self):
        """F013: FORM.md's "Pick:" line, bold markers tolerated, in the fixed order; unknown words give none."""
        self.assertEqual(form.pick(FORM_MD), ["page", "android"])
        self.assertEqual(form.pick("**Pick:** Windows program (.exe)"), ["windows"])
        self.assertEqual(form.pick("Pick: an APK"), ["android"])
        self.assertEqual(form.pick("Pick: a web page"), ["page"])
        self.assertEqual(form.pick("No pick here"), [])
        self.assertEqual(form.pick("Pick: a toaster"), [])

    def test_states_from_opinion_to_choice(self):
        """B041: "" for an idea about a project, then missing, unchosen and ok; a choice with no known form is not saved."""
        app = {"kind": "app"}
        self.assertEqual(form.state(self.work, {"kind": "repo"}), "")
        self.assertEqual(form.state(self.work, app), "missing")
        files.write_text(self.work / "FORM.md", "# What you get\n\nno pick\n")
        self.assertEqual(form.state(self.work, app), "missing")
        (self.work / "FORM.md").write_bytes(b"\xff\xfe broken")
        self.assertEqual(form.state(self.work, app), "missing")
        files.write_text(self.work / "FORM.md", FORM_MD)
        self.assertEqual(form.state(self.work, app), "unchosen")
        self.assertEqual(form.choose(self.ctx, "tuner", "a-tuner", ["toaster"]), [])
        self.assertEqual(journal.actions(self.ctx), [])
        self.assertEqual(form.state(self.work, app), "unchosen")
        self.assertEqual(form.choose(self.ctx, "tuner", "a-tuner", ["windows", "page"]), ["page", "windows"])
        self.assertEqual(form.state(self.work, app), "ok")

    def test_the_pick_is_kept_and_can_be_taken_back(self):
        """B041, B070: saved in a fixed order with Claude's own pick, through the journal; a broken form.json is set aside."""
        files.write_text(self.work / "FORM.md", FORM_MD)
        files.write_text(self.work / "form.json", "{not json")
        self.assertEqual(form.choose(self.ctx, "tuner", "a-tuner", ["android", "windows", "page"]), ["page", "windows", "android"])
        saved = files.read_json(self.work / "form.json", {})
        self.assertEqual((saved["chosen"], saved["claude_picked"], saved["at"]),
                         (["page", "windows", "android"], ["page", "android"], support.NOW))
        self.assertEqual(len(list(self.work.glob("form.json.broken-*"))), 1)
        (action,) = journal.actions(self.ctx)
        self.assertEqual((action.kind, action.app), ("form", "tuner"))
        self.assertEqual(form.text(["page", "android"]), "A page on this PC, An Android app (.apk)")
        journal.take_back(self.ctx, action.id)
        self.assertEqual(form.chosen(self.work), ["page"])

    def test_a_pick_after_the_plan_is_refused(self):
        """B041: the plan was written for the forms chosen before; a work that isn't there gets no pick either."""
        files.write_text(self.work / "PLAN.md", "# Plan\n")
        with self.assertRaises(work_store.WorkError):
            form.choose(self.ctx, "tuner", "a-tuner", ["android"])
        self.assertFalse((self.work / "form.json").exists())
        with self.assertRaises(work_store.WorkError):
            form.choose(self.ctx, "tuner", "gone", ["android"])
        self.assertFalse((self.work.parent / "gone").exists())
        self.assertEqual(journal.actions(self.ctx), [])

    def test_the_run_must_leave_a_pick(self):
        """S031: FORM.md must have changed, name a pick and come from a run that wasn't cut short, else it is put back."""
        path = self.work / "FORM.md"
        with self.ctx.lock("journal"):
            self.assertFalse(form.settle(self.work, None, True))          # wrote nothing
            files.write_text(path, "# What you get\n\nno pick\n")
            self.assertFalse(form.settle(self.work, None, True))
            self.assertFalse(path.exists())
            files.write_text(path, FORM_MD)
            self.assertFalse(form.settle(self.work, "old\r\n", False))    # cut short
            self.assertEqual(path.read_bytes(), b"old\r\n")
            files.write_text(path, FORM_MD)
            self.assertFalse(form.settle(self.work, FORM_MD, True))       # as it was before
            files.write_text(path, FORM_MD)
            self.assertTrue(form.settle(self.work, None, True))


if __name__ == "__main__":
    unittest.main()
