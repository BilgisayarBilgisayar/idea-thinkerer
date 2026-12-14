"""Build steps of an Android app or a Windows program (buildenv.py, emulator.py; NEXT-PLAN 4b,
checks\\FINDINGS.md test 12): the forms an idea chose, the sites, the environment every command
sources, the emulator around the run, and what never reaches the copy's history. Throwaway folders and
fake runs only: nothing here starts Ubuntu or Claude."""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from helpers import wipe  # noqa: E402

import buildenv                                                  # noqa: E402
import claude_run                                                # noqa: E402
import emulator                                                  # noqa: E402
import idle_runner                                               # noqa: E402
import lab                                                       # noqa: E402
import rules                                                     # noqa: E402
import wsl                                                       # noqa: E402
from config import DEFAULTS                                      # noqa: E402
from decide import Task                                          # noqa: E402

GIT_BASH = Path(r"C:\Program Files\Git\bin\bash.exe")           # never WSL's bash.exe: that starts Ubuntu


def form(item_dir: Path, data) -> None:
    (item_dir / buildenv.FORM_FILE).write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")


class FormTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="formtest-"))

    def tearDown(self):
        wipe(self.tmp)

    def test_the_chosen_forms(self):
        self.assertEqual(buildenv.chosen_forms(self.tmp), ["page"])                     # no file
        self.assertEqual(buildenv.chosen_forms(self.tmp / "missing"), ["page"])
        for bad in ("{not json", "[]", '"android"', '{"chosen": "android"}', '{"chosen": []}',
                    '{"chosen": ["ios", 3, null]}', '{}'):
            form(self.tmp, bad)
            self.assertEqual(buildenv.chosen_forms(self.tmp), ["page"], bad)
        form(self.tmp, {"chosen": ["android"]})
        self.assertEqual(buildenv.chosen_forms(self.tmp), ["android"])
        form(self.tmp, {"chosen": ["windows", "ios", "page", "windows", "android"]})
        self.assertEqual(buildenv.chosen_forms(self.tmp), ["windows", "page", "android"])
        self.assertEqual(buildenv.builds(["page", "windows", "android"]), ["android", "windows"])
        self.assertEqual(buildenv.builds(["page"]), [])


class NetworkTests(unittest.TestCase):
    def eff(self, **own):
        return rules.effective(None, {"rules": own})

    def test_a_page_gets_the_ideas_rule_as_it_is(self):
        for internet in rules.INTERNET:
            eff = self.eff(internet=internet, sites=["a.org"])
            self.assertEqual(buildenv.network(eff, ["page"]), rules.network(eff))

    def test_package_downloads_take_the_build_sites(self):
        net = buildenv.network(self.eff(internet="packages"), ["page", "android"])
        self.assertTrue(net["strictAllowlist"])
        for host in rules.PACKAGE_HOSTS + buildenv.HOSTS["android"] + ["localhost"]:
            self.assertIn(host, net["allowedDomains"])
        self.assertNotIn("api.nuget.org", net["allowedDomains"])
        net = buildenv.network(self.eff(internet="packages", sites=["a.org"]), ["windows"])
        self.assertEqual(net["allowedDomains"], sorted(set(rules.PACKAGE_HOSTS + buildenv.HOSTS["windows"] + ["a.org"])))
        self.assertNotIn("localhost", net["allowedDomains"])                         # no emulator for Windows

    def test_a_strict_idea_gets_them_too(self):
        eff = rules.effective({"path": "x", "privacy": "strict"})
        self.assertIn("maven.google.com", buildenv.network(eff, ["android"])["allowedDomains"])

    def test_no_internet_stays_none_but_the_emulator_is_reachable(self):
        net = buildenv.network(self.eff(internet="none"), ["android", "windows"])
        self.assertEqual(net, {"allowedDomains": ["localhost"], "strictAllowlist": True})
        self.assertEqual(buildenv.network(self.eff(internet="none"), ["windows"]),
                         {"allowedDomains": [], "strictAllowlist": True})

    def test_the_open_internet(self):
        self.assertEqual(buildenv.network(self.eff(), ["android"]), {"allowedDomains": ["*", "localhost"]})
        self.assertEqual(buildenv.network(self.eff(), ["windows"]), wsl.NETWORK_OPEN)


class EnvTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="envtest-"))
        self.item_dir = self.tmp / "lab" / "a"
        self.work = self.item_dir / "app"
        self.work.mkdir(parents=True)

    def tearDown(self):
        wipe(self.tmp)

    def test_a_page_gets_nothing(self):
        self.assertEqual(buildenv.prepare(self.item_dir, self.work, ["page"]), "")
        self.assertFalse((self.item_dir / buildenv.FOLDER).exists())

    def test_what_an_android_and_windows_run_gets(self):
        path = buildenv.prepare(self.item_dir, self.work, ["page", "android", "windows"])
        folder = self.item_dir / buildenv.FOLDER
        self.assertEqual(path, wsl.to_linux(folder / "env.sh"))
        self.assertTrue(path.startswith("/mnt/"))
        for name in ("env.sh", "adbfwd.py", "bin/adb", "bin/emulator-ready"):
            self.assertNotIn(b"\r\n", (folder / name).read_bytes(), name)                # bash reads them
        env = (folder / "env.sh").read_text(encoding="utf-8")
        cache = wsl.to_linux(self.work / buildenv.CACHE)
        self.assertIn(f"export BUILD_CACHE={cache}", env)
        self.assertIn(wsl.to_linux(folder / "bin"), env)
        for var in ("GRADLE_USER_HOME", "ANDROID_USER_HOME", "JAVA_TOOL_OPTIONS", "TMPDIR", "NUGET_PACKAGES",
                    "DOTNET_CLI_HOME", "GOCACHE", "GOPATH", "GOTOOLCHAIN=local", "XDG_RUNTIME_DIR",
                    "jdk.http.auth.tunneling.disabledSchemes=", "kotlin.compiler.execution.strategy=in-process"):
            self.assertIn(var, env)
        adb = (folder / "bin" / "adb").read_text(encoding="utf-8")
        self.assertIn(wsl.to_linux(folder / "adbfwd.py"), adb)
        self.assertIn("CONNECT localhost:5037", (folder / "adbfwd.py").read_text(encoding="utf-8"))
        compile((folder / "adbfwd.py").read_text(encoding="utf-8"), "adbfwd.py", "exec")

    def test_each_form_gets_only_its_own(self):
        env = buildenv.env_script(self.item_dir, self.work, ["windows"])
        self.assertIn("NUGET_PACKAGES", env)
        self.assertNotIn("JAVA_TOOL_OPTIONS", env)
        buildenv.prepare(self.item_dir, self.work, ["windows"])
        self.assertFalse((self.item_dir / buildenv.FOLDER / "bin" / "adb").exists())  # no emulator
        env = buildenv.env_script(self.item_dir, self.work, ["android"])
        self.assertIn("JAVA_TOOL_OPTIONS", env)
        self.assertNotIn("NUGET_PACKAGES", env)

    @unittest.skipUnless(GIT_BASH.exists(), "needs Git Bash")
    def test_java_gets_the_sandboxs_proxy(self):
        """The env script, run in a bash with the proxy the sandbox sets: Java's settings come out right."""
        work = self.tmp / "w"
        script = buildenv.env_script(self.item_dir, Path("C:/x/app"), ["android", "windows"]).replace(
            wsl.to_linux(Path("C:/x/app") / buildenv.CACHE), work.as_posix())
        (self.tmp / "env.sh").write_bytes(script.encode())
        out = subprocess.run([str(GIT_BASH), "-c", '. "$1"; echo "J=$JAVA_TOOL_OPTIONS"; echo "T=$TMPDIR"; '
                              'cat "$GRADLE_USER_HOME/gradle.properties"', "sh", (self.tmp / "env.sh").as_posix()],
                             env={**os.environ, "HTTPS_PROXY": "http://u1:p%40ss@127.0.0.1:3128"},
                             capture_output=True, timeout=60)
        text = out.stdout.decode()
        for part in ("-Dhttp.proxyHost=127.0.0.1", "-Dhttps.proxyPort=3128", "-Dhttps.proxyUser=u1",
                     "-Dhttps.proxyPassword=p%40ss", "-Djdk.http.auth.tunneling.disabledSchemes= ",
                     f"-Djava.io.tmpdir={work.as_posix()}/tmp"):
            self.assertIn(part, text)
        self.assertIn("org.gradle.daemon=false", text)
        self.assertTrue((work / "tmp").is_dir())
        out = subprocess.run([str(GIT_BASH), "-c", '. "$1"; echo "J=$JAVA_TOOL_OPTIONS"', "sh",
                              (self.tmp / "env.sh").as_posix()],
                             env={k: v for k, v in os.environ.items() if k.lower() != "https_proxy"},
                             capture_output=True, timeout=60)
        self.assertIn(f"J=-Djava.io.tmpdir={work.as_posix()}/tmp", out.stdout.decode())   # no proxy: just that

    def test_the_hook_that_sources_it(self):
        spec = claude_run.RunSpec("execute", "p", self.item_dir, ["Bash"], "sonnet", None, [], [], "w",
                                  ubuntu=True, env_file="/mnt/c/lab/a b/.build-env/env.sh")
        hooks = claude_run.run_settings(spec)["hooks"]
        (hook,) = hooks["SessionStart"][0]["hooks"]
        self.assertEqual(hook["command"], "sh")
        self.assertIn("$CLAUDE_ENV_FILE", hook["args"][1])
        self.assertEqual(hook["args"][3], ". '/mnt/c/lab/a b/.build-env/env.sh'")
        self.assertIn("PreToolUse", hooks)                                             # the gate stays
        spec.env_file = ""
        self.assertNotIn("SessionStart", claude_run.run_settings(spec)["hooks"])
        spec.ubuntu, spec.env_file = False, "/x/env.sh"                                 # never on Windows
        self.assertNotIn("SessionStart", claude_run.run_settings(spec)["hooks"])

    @unittest.skipUnless(GIT_BASH.exists(), "needs Git Bash")
    def test_the_hook_names_the_script(self):
        env_file = self.tmp / "claude-env"
        spec = claude_run.RunSpec("execute", "p", self.item_dir, ["Bash"], "sonnet", None, [], [], "w",
                                  ubuntu=True, env_file="/mnt/c/lab/a b/env.sh")
        hook = claude_run.run_settings(spec)["hooks"]["SessionStart"][0]["hooks"][0]
        subprocess.run([str(GIT_BASH), "-c", hook["args"][1], *hook["args"][2:]], timeout=60,
                       env={**os.environ, "CLAUDE_ENV_FILE": env_file.as_posix()})
        self.assertEqual(env_file.read_text(encoding="utf-8"), ". '/mnt/c/lab/a b/env.sh'\n")


class RuleTests(unittest.TestCase):
    def test_the_step_is_told_how_to_build(self):
        page = idle_runner.commands_rule(rules.effective(None), "app")
        self.assertEqual(idle_runner.commands_rule(rules.effective(None), "app", ["page"]), page)
        packages = rules.effective(None, {"rules": {"internet": "packages"}})
        both = idle_runner.commands_rule(packages, "app", ["page", "android", "windows"])
        self.assertTrue(both.startswith(idle_runner.commands_rule(packages, "app") + "\n- This idea becomes"))
        for words in ("an Android app (.apk) and a Windows program (.exe)", "`app/.build-cache/`", "`gradle",
                      "dotnet publish", "GOOS=windows", "Google's Maven", "NuGet", "`emulator-ready`",
                      "adb install -r", "am start -W", "screencap"):
            self.assertIn(words, both)
        win = idle_runner.commands_rule(rules.effective(None, {"rules": {"internet": "none"}}), "repo", ["windows"])
        self.assertIn("can't download anything", win)
        self.assertNotIn("emulator", win)
        self.assertNotIn("{", buildenv.rule(["android", "windows"], "packages", "app"))
        text = idle_runner.exec_rules(both)
        self.assertNotIn("You have no shell", text)
        self.assertIn("`emulator-ready`", text)


class EmulatorTests(unittest.TestCase):
    def setUp(self):
        self.saved = wsl.wsl_bash
        self.scripts = []

    def tearDown(self):
        wsl.wsl_bash = self.saved

    def answer(self, out: str):
        def fake(script, cfg=None, user=None, timeout=120):
            self.scripts.append(script)
            return subprocess.CompletedProcess([], 0, out.encode(), b"")
        wsl.wsl_bash = fake

    def test_the_scripts(self):
        start = emulator.start_script(40)
        for part in ("-avd thinkerer", "avdmanager -s create avd -n thinkerer", emulator.IMAGE, "adb\" start-server",
                     "setsid nohup timeout 2400 ", "-no-window", "/dev/kvm", "</dev/null &"):
            self.assertIn(part, start)
        self.assertNotIn("{", start.replace("${", "").replace("{ ", ""))
        self.assertNotIn("adb wait-for-device", start)                    # it doesn't wait for the boot
        stop = emulator.stop_script()
        for part in ("emu kill", "kill-server", "adbfwd.py", "-avd thinkerer"):
            self.assertIn(part, stop)

    def test_start_and_stop(self):
        self.answer("created=1\nstarted=1\n")
        self.assertEqual(emulator.start(None, 30), {"ok": True, "why": "", "created": True})
        self.answer("error=/dev/kvm can't be used\n")
        self.assertEqual(emulator.start(None, 30), {"ok": False, "why": "/dev/kvm can't be used", "created": False})

        def broken(*a, **k):
            raise subprocess.TimeoutExpired("wsl", 180)
        wsl.wsl_bash = broken
        self.assertFalse(emulator.start(None, 30)["ok"])
        self.assertFalse(emulator.stop(None))

    def test_it_is_stopped_after_the_run_even_when_it_fails(self):
        self.answer("started=1\nstopped=1\n")
        with self.assertRaises(RuntimeError):
            with emulator.running(None, True, 30) as st:
                self.assertTrue(st["ok"])
                raise RuntimeError("the run broke")
        self.assertEqual(len(self.scripts), 2)
        self.assertIn("emu kill", self.scripts[1])
        self.scripts.clear()
        with emulator.running(None, False, 30) as st:
            self.assertIsNone(st)
        self.assertEqual(self.scripts, [])


class CopyTests(unittest.TestCase):
    """Caches never reach the copy's history and go once the build is done; the .apk and .exe aren't
    committed but stay in the folder."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="buildcopy-"))
        proposal = self.tmp / "a.md"
        proposal.write_text("# A\nStatus: APPROVED\n\n## Where it lives\nnew app\n", encoding="utf-8")
        lab.setup_item("a", proposal, {}, lab=self.tmp / "lab")
        self.item_dir = self.tmp / "lab" / "a"
        self.work = self.item_dir / "app"

    def tearDown(self):
        wipe(self.tmp)

    def put(self, *names):
        for n in names:
            (self.work / n).parent.mkdir(parents=True, exist_ok=True)
            (self.work / n).write_text("x", encoding="utf-8")

    def tracked(self):
        out = subprocess.run(["git", "-C", str(self.work), "ls-files"], capture_output=True)
        return out.stdout.decode().split()

    def test_caches_and_build_outputs_stay_out_of_history(self):
        form(self.item_dir, {"chosen": ["android", "windows"]})
        self.put(".build-cache/gradle/caches/x.jar", ".gradle/8.14/x.bin", ".kotlin/s.bin", "app/build/outputs/a.apk",
                 "app/src/main/Main.kt", "local.properties", "Hello/bin/Release/x.dll", "Hello/obj/x.json",
                 "out/Hello.exe", "hello.exe", "go.mod")
        lab.commit(self.work, "step")
        self.assertEqual(sorted(self.tracked()), ["app/src/main/Main.kt", "go.mod"])

    def test_a_page_keeps_its_bin_folder(self):
        self.put("bin/run.sh", ".build-cache/tmp/x")
        lab.commit(self.work, "step")
        self.assertEqual(self.tracked(), ["bin/run.sh"])

    def test_an_older_exclude_block_is_brought_up_to_date(self):
        exclude = self.work / ".git" / "info" / "exclude"
        old = exclude.read_text(encoding="utf-8")
        start = old.index(lab.EXCLUDE_MARK)
        exclude.write_text(old[:start] + lab.EXCLUDE_MARK + "\n.venv/\nnode_modules/\n", encoding="utf-8")
        lab.exclude_packages(self.work, ["build/"])
        text = exclude.read_text(encoding="utf-8")
        self.assertEqual(text.count(lab.EXCLUDE_MARK), 1)
        self.assertTrue(text.startswith(old[:start]))                                  # git's own lines stay
        for p in (".build-cache/", ".gradle/", "build/", "htmlcov/"):
            self.assertIn("\n" + p + "\n", text)
        lab.exclude_packages(self.work)                                                 # the form went away
        self.assertNotIn("\nbuild/\n", exclude.read_text(encoding="utf-8"))
        before = exclude.stat().st_mtime_ns
        lab.exclude_packages(self.work)
        self.assertEqual(exclude.stat().st_mtime_ns, before)                            # unchanged: not written

    def test_tidy_removes_the_caches_read_only_ones_too(self):
        self.put(".build-cache/go/pkg/mod/m@v1/a.go", ".gradle/x", "app/build/outputs/a.apk", "src/a.kt")
        ro = self.work / ".build-cache" / "go" / "pkg" / "mod" / "m@v1" / "a.go"
        os.chmod(ro, stat.S_IREAD)
        (self.item_dir / "PROGRESS.md").write_text("# P\nState: DONE\n- [x] 01 a\n", encoding="utf-8")
        self.assertEqual(lab.tidy(self.item_dir), 2)
        self.assertFalse((self.work / ".build-cache").exists())
        self.assertFalse((self.work / ".gradle").exists())
        self.assertTrue((self.work / "app" / "build" / "outputs" / "a.apk").exists())   # what you get stays

    def test_tidy_removes_caches_deeper_than_windows_paths_go(self):
        """Gradle's and NuGet's caches hold paths past 260 characters (test 13)."""
        deep = lab.long_path(self.work / ".build-cache" / "gradle" / "caches") / ("d" * 60) / ("e" * 60) / ("f" * 60)
        deep.mkdir(parents=True)
        (deep / ("x" * 80 + ".jar")).write_text("x", encoding="utf-8")
        self.assertGreater(len(str(deep)), 260)
        (self.item_dir / "PROGRESS.md").write_text("# P\nState: DONE\n- [x] 01 a\n", encoding="utf-8")
        self.assertEqual(lab.tidy(self.item_dir), 1)
        self.assertFalse((self.work / ".build-cache").exists())

    def test_the_home_copy_leaves_the_caches_behind(self):
        self.put(".build-cache/nuget/x.nupkg", "app/build/outputs/a.apk", "src/a.kt")
        dest = lab.take_home(self.item_dir, {"slug": "a"}, self.tmp / "home")
        self.assertFalse((dest / ".build-cache").exists())
        self.assertTrue((dest / "app" / "build" / "outputs" / "a.apk").exists())

    def test_runs_never_change_the_build_files(self):
        protected = idle_runner.lab_protected(self.item_dir, self.work)
        self.assertIn(str(self.item_dir / buildenv.FOLDER / "*"), protected)
        self.assertIn(wsl.to_linux(self.item_dir / buildenv.FOLDER), claude_run.sandbox_deny_write(protected))


class StepRunTests(unittest.TestCase):
    """run_execute for a build step in Ubuntu: what the run gets for each form."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="buildstep-"))
        proposal = self.tmp / "a.md"
        proposal.write_text("# A\nStatus: APPROVED\n\n## Where it lives\nnew app\n", encoding="utf-8")
        self.lab_dir = self.tmp / "lab"
        lab.setup_item("a", proposal, {}, lab=self.lab_dir)
        self.item_dir = self.lab_dir / "a"
        (self.item_dir / "steps").mkdir()
        (self.item_dir / "steps" / "02-brief.md").write_text("# Brief: step 02\n", encoding="utf-8")
        (self.item_dir / "PROGRESS.md").write_text("State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n- [ ] 03 c\n\n"
                                                   "## Notes for the next run\n- none\n", encoding="utf-8")
        (self.tmp / "projects.toml").write_text("", encoding="utf-8")
        self.specs, self.events = [], []
        self.saved = (idle_runner.LAB, claude_run.run, idle_runner.step_ubuntu, emulator.start, emulator.stop)
        idle_runner.LAB = self.lab_dir
        claude_run.run = self.fake_run
        idle_runner.step_ubuntu = lambda cfg, opts: {"ready": True, "distro": "Ubuntu-24.04",
                                                     "claude": "/home/u/.local/bin/claude"}
        emulator.start = lambda cfg, minutes: (self.events.append(("start", minutes)) or
                                               {"ok": True, "why": "", "created": False})
        emulator.stop = lambda cfg: self.events.append(("stop",)) or True
        self.fail_run = False

    def tearDown(self):
        (idle_runner.LAB, claude_run.run, idle_runner.step_ubuntu, emulator.start, emulator.stop) = self.saved
        wipe(self.tmp)

    def fake_run(self, spec, cfg, reading, **kw):
        self.specs.append(spec)
        self.events.append(("run",))
        if self.fail_run:
            raise RuntimeError("the run broke")
        progress = self.item_dir / "PROGRESS.md"
        progress.write_text(progress.read_text(encoding="utf-8").replace("- [ ] 02", "- [x] 02"), encoding="utf-8")
        return claude_run.RunResult("r1", "finished", time.time(), time.time(), exit_code=0, session_id="s1")

    def step(self):
        task = Task("execute", "A: step 02", 5, {"slug": "a", "proposal": "a.md", "phase": "step", "step": 2,
                                                 "step_text": "x", "interrupted": "", "keep_going": False,
                                                 "brief": "02-brief.md"})
        opts = SimpleNamespace(model=None, effort=None, force=True, test_wrap_up_after=None,
                               test_kill_after=None, projects=str(self.tmp / "projects.toml"))
        return idle_runner.run_execute(task, DEFAULTS, {"attempts": {}, "meta": {}}, None, opts)

    def test_a_page_runs_as_before(self):
        record = self.step()
        (spec,) = self.specs
        self.assertEqual(spec.env_file, "")
        self.assertEqual(spec.network, wsl.NETWORK_OPEN)
        self.assertNotIn("emulator", spec.prompt)
        self.assertEqual(self.events, [("run",)])
        self.assertNotIn("forms", record)
        self.assertFalse((self.item_dir / buildenv.FOLDER).exists())

    def test_an_android_app_gets_its_environment_and_the_emulator(self):
        form(self.item_dir, {"chosen": ["page", "android"]})
        record = self.step()
        (spec,) = self.specs
        self.assertEqual(spec.env_file, wsl.to_linux(self.item_dir / buildenv.FOLDER / "env.sh"))
        self.assertTrue((self.item_dir / buildenv.FOLDER / "bin" / "adb").exists())
        self.assertEqual(spec.network, {"allowedDomains": ["*", "localhost"]})
        self.assertIn("`emulator-ready`", spec.prompt)
        self.assertIn("SessionStart", claude_run.run_settings(spec)["hooks"])
        self.assertEqual([e[0] for e in self.events], ["start", "run", "stop"])
        self.assertGreater(self.events[0][1], DEFAULTS["runs"]["max_run_minutes"])      # outlives the run, not more
        self.assertEqual(record["forms"], ["page", "android"])
        self.assertTrue(record["emulator"]["ok"])
        self.assertTrue(record["ok"])

    def test_a_windows_program_gets_no_emulator(self):
        form(self.item_dir, {"chosen": ["windows"]})
        rules.change(self.item_dir, "internet", "packages", rules.effective(None))
        self.step()
        (spec,) = self.specs
        self.assertTrue(spec.env_file)
        self.assertIn("api.nuget.org", spec.network["allowedDomains"])
        self.assertNotIn("localhost", spec.network["allowedDomains"])
        self.assertEqual(self.events, [("run",)])

    def test_the_emulator_stops_when_the_run_breaks(self):
        form(self.item_dir, {"chosen": ["android"]})
        self.fail_run = True
        with self.assertRaises(RuntimeError):
            self.step()
        self.assertEqual([e[0] for e in self.events], ["start", "run", "stop"])

    def test_no_commands_no_builds(self):
        form(self.item_dir, {"chosen": ["android"]})
        rules.change(self.item_dir, "commands", "off", rules.effective(None))
        self.step()
        (spec,) = self.specs
        self.assertFalse(spec.ubuntu or spec.env_file)
        self.assertEqual(self.events, [("run",)])


if __name__ == "__main__":
    unittest.main()
