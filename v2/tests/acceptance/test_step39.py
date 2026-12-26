"""Acceptance tests of step 39 (G5 brief, recipe 1.4): privacy and data rules.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import unittest
from dataclasses import replace

if not (support.CODE / "steps" / "39-report.md").exists():
    raise unittest.SkipTest("step 39 isn't built yet (no v2\\steps\\39-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import lanes, phases, trigger, usage  # noqa: E402
from thinkerer.engine.phases import RunSpec  # noqa: E402
from thinkerer.engine.usage import Reading, Window  # noqa: E402
from thinkerer.flows import reads, registry, reply, rules  # noqa: E402
from thinkerer.store import apps, files, ideas, timeline  # noqa: E402

NOW = support.NOW
CANARY = "canary-in-the-data"


class Guarding(unittest.TestCase):
    def setUp(self):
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
        self.app("hush", "strict")
        self.app("demo", "normal")

    def app(self, name, privacy):
        """The user's folder with a data file, and the app's copy without it."""
        yours, copy = self.yours / name, self.ctx.copies / name
        for folder in (yours, copy):
            folder.mkdir(parents=True)
            (folder / "main.py").write_text("print()\n", encoding="utf-8")
        (yours / "log.csv").write_text(CANARY, encoding="utf-8")
        apps.save_app(self.ctx, {"name": name, "title": name, "kind": "your_folder", "folder": str(yours)})
        old = files.read_text(self.data / "projects.toml", "") or ""
        files.write_text(self.data / "projects.toml", old + f"[projects.{name}]\npath = '{yours}'\nprivacy = \"{privacy}\"\n"
                                                            "extra_deny = [\"Read(*.csv)\"]\n")
        self.ctx.projects = apps.read_projects(self.ctx)

    def spec(self, **more):
        folder = self.data / "state" / "run"
        folder.mkdir(exist_ok=True)
        base = RunSpec(kind="execute", prompt="x", cwd=folder, tools=["Read"], model="opus", effort=None, writable=[],
                       wrap_up_writable=[], wrap_up_message="x", meta={"player": "claude"})
        return replace(base, **more)

    def on(self, app, **more):
        """A run on the app's copy, with every rule it needs."""
        return self.spec(**{"cwd": self.ctx.copies / app, "deny": reads.run_deny(self.ctx, app, None, commands=False),
                            "meta": {"player": "claude", "app": app}, **more})

    def test_every_run_there_is_so_far(self):
        """The real spec of a proposal and of a reply on a strict app passes the guard, and can't lead to its data."""
        files.write_text(self.data / "ideas" / "inbox.md", "# Inbox\n\n## Your ideas\n\n- What `hush` could show\n")
        from thinkerer.flows import proposal
        task, = [t for t in proposal.FLOW.tasks(self.ctx, self.ctx.config, NOW) if t.kind == "propose"]
        first = phases.build_spec(self.ctx, phases.REGISTRY.get("propose"), task, failures=0)
        owner = lanes.Owner(app="hush")
        seq = timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "hello"}, app="hush")
        folder = self.data / "state" / "reply" / "x"
        folder.mkdir(parents=True)
        for spec in (first, reply.spec(self.ctx, owner, [seq], self.ctx.config, folder)):
            self.assertIsNone(reads.guard(self.ctx, spec))
            self.assertNotIn(CANARY, spec.prompt)
            for place in (spec.cwd, *spec.add_dirs):
                self.assertFalse(str(place).lower().startswith(str(self.yours).lower()))
                self.assertEqual([p for p in place.rglob("*") if p.is_file() and CANARY in p.read_text(errors="replace")], [])
        self.assertEqual(ideas.load_proposals(self.ctx), [])

    def test_the_guard_says_no(self):
        """Data in a folder of the run, the user's own folder, a rule left out, another family on a strict app."""
        self.assertIsNone(reads.guard(self.ctx, self.on("hush")))
        self.assertIsNone(reads.guard(self.ctx, self.on("demo", meta={"player": "gemini", "app": "demo"})))
        self.assertIsNone(reads.guard(self.ctx, self.spec()))
        self.assertIsNone(reads.guard(self.ctx, self.on("demo", network={"allowedDomains": ["*"]})))
        self.assertIsNone(reads.guard(self.ctx, self.on("hush", network={"allowedDomains": ["pypi.org"]})))
        other = self.data / "state" / "run"
        other.mkdir(exist_ok=True)
        deny = reads.run_deny(self.ctx, "hush", None, commands=False)
        for name, spec in {
                "the user's folder": self.on("demo", cwd=self.yours / "demo"),
                "a folder in it": self.on("demo", cwd=other, add_dirs=[self.yours / "demo"]),
                "a folder above it": self.on("demo", cwd=other, add_dirs=[self.yours]),
                "no rules": self.on("hush", deny=[]), "a rule left out": self.on("hush", deny=deny[1:]),
                "any site on a strict app": self.on("hush", network={"allowedDomains": ["*"]}),
                "another family": self.on("hush", meta={"player": "gemini", "app": "hush"}),
                "an app the spec doesn't name": self.on("hush", deny=[], meta={"player": "claude"})}.items():
            with self.subTest(name):
                self.assertTrue(reads.guard(self.ctx, spec))
        (self.ctx.copies / "hush" / "sub").mkdir()
        (self.ctx.copies / "hush" / "sub" / "secret-name.csv").write_text(CANARY, encoding="utf-8")
        why = reads.guard(self.ctx, self.on("hush"))
        self.assertIn("hush", why)
        self.assertNotIn("secret-name", why)
        self.assertEqual(reads.data_in(self.ctx, "hush", self.ctx.copies / "hush"), ["sub/secret-name.csv"])
        (self.ctx.copies / "demo" / "log.csv").write_text(CANARY, encoding="utf-8")
        self.assertIsNone(reads.guard(self.ctx, self.on("demo")))

    def test_a_pass_asks_the_guard(self):
        """It is one of the checks before every run, so its no is no try (E48)."""
        hooks = registry.hooks()
        bad = self.on("hush", deny=[])
        world = trigger.World(find_claude=lambda: self.root)
        self.assertIsNone(trigger.check_environment(self.ctx, self.on("hush"), "claude", hooks, world, NOW))
        self.assertTrue(trigger.check_environment(self.ctx, bad, "claude", hooks, world, NOW))

    def test_a_reply_asks_the_same(self):
        """The checks of the hooks it was given; a no: Claude isn't started, and the conversation says so."""
        started = []

        def claude_run(ctx, spec, cfg, **given):
            started.append(spec)
            raise OSError("no run in this test")

        world = trigger.World(online=lambda: True, last_activity=lambda ctx: None, probe=lambda ctx: (None, "no"),
                              claude_run=claude_run, gemini_read=lambda: None)
        usage.save(self.ctx.state, Reading(Window(50.0, NOW + 7200), Window(10.0, NOW + 260_000), NOW))
        owner = lanes.Owner(app="demo")
        for asked, no in ((1, "no"), (2, None)):
            reply.send(self.ctx, owner, f"hello {asked}", spawn=lambda *a: None)
            checked = []
            hooks = trigger.Hooks(env_checks=[lambda ctx, spec: checked.append(spec) or no])
            reply.run(self.ctx, "demo", hooks, world, lane_wait=0.0)
            with self.subTest(no=no):
                self.assertEqual((len(checked), len(started)), (1, 0 if no else 1))
        self.assertIn(reply.FAILED, [e.get("text") for e in timeline.read(self.ctx, app="demo")])

    def test_the_rules_of_a_run(self):
        """X008, X009, X055: the app's, the work's, anchored to the copy; publishing only with commands."""
        work = self.data / "projects" / "hush" / "work" / "one"
        work.mkdir(parents=True)
        files.write_json(work / "rules.json", {"rules": {"never_read": ["notes/"]}, "history": []})
        plain = reads.run_deny(self.ctx, "hush", "one", commands=False)
        shell = reads.run_deny(self.ctx, "hush", "one", commands=True)
        self.assertIn("Read(*.csv)", plain)
        self.assertTrue([r for r in plain if "notes/" in r])
        self.assertEqual([r for r in plain if r.startswith("Bash(")], [])
        self.assertIn("Bash(git push *)", shell)
        self.assertEqual(set(plain) - set(shell), set())
        folders, deny = rules.reply_reads(self.ctx, "hush")
        self.assertEqual((folders, deny), reads.reply_reads(self.ctx, "hush"))
        self.assertIn("Read(*.csv)", deny)

    def test_rules_that_cannot_be_read(self):
        """No run at all, whatever its spec says."""
        spec = self.on("hush")
        work = self.data / "projects" / "hush" / "work" / "one"
        work.mkdir(parents=True)
        (work / "rules.json").write_text("{", encoding="utf-8")
        self.assertTrue(reads.guard(self.ctx, spec))


if __name__ == "__main__":
    unittest.main()
