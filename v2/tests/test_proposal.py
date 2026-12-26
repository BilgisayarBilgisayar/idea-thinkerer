"""flows\\proposal.py and flows\\pictures.py (step 35): v1's cases for the proposal pins, and what v2 adds. No run starts:
the tests write what a run would have written, and settle it."""
import support  # noqa: F401

import json
import unittest

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import claude, phases
from thinkerer.engine.phases import RunResult
from thinkerer.flows import pictures, proposal, registry, rules
from thinkerer.store import apps, files, ideas, runs

NOW = support.NOW
PIANO = "A piano practice app"
TUNER = "A guitar tuner"


def text(line, status="PROPOSED", title="Piano", origin="Your ideas", extra=""):
    return (f"# {title}\nStatus: {status}\nOrigin: {origin}\nInbox line: \"{line}\"\nPriority:\n{extra}\n"
            "## Your notes\n- too big\n\n## What it is\nAn app.\n")


class Base(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        (self.root / "ideas" / "proposals").mkdir(parents=True)
        self.inbox(PIANO, TUNER)

    def inbox(self, *lines):
        files.write_text(self.root / "ideas" / "inbox.md",
                         "# Inbox\n\n## Your ideas\n\n" + "".join(f"- {x}\n" for x in lines))

    def app(self, name, registered=True, **project):
        yours = self.root / "yours" / name
        for folder in (yours, self.ctx.copies / name):
            folder.mkdir(parents=True)
        apps.save_app(self.ctx, {"name": name, "title": name, "kind": "your_folder", "folder": str(yours)})
        if registered:
            rows = [f'path = "{yours.as_posix()}"'] + [f'{k} = "{v}"' for k, v in project.items()]
            old = files.read_text(self.root / "projects.toml", "") or ""
            files.write_text(self.root / "projects.toml", old + f"[projects.{name}]\n" + "\n".join(rows) + "\n")
            self.ctx.projects = apps.read_projects(self.ctx)
        return yours

    def tasks(self):
        return proposal.FLOW.tasks(self.ctx, self.ctx.config, NOW)

    def spec(self, task):
        return phases.build_spec(self.ctx, phases.REGISTRY.get("propose"), task, failures=0)

    def settle(self, task):
        return phases.REGISTRY.get("propose").settle(self.ctx, task, RunResult("r1", "finished", NOW, NOW + 60))

    def written(self, task, app=None, **kw):
        path = ideas.proposal_path(self.ctx, task.data["file"].removesuffix(".md"), app)
        path.parent.mkdir(parents=True, exist_ok=True)
        files.write_text(path, text(task.data["line"], **kw))
        return path


class Next(Base):
    def test_the_first_line_not_written_up(self):
        """I009: the first inbox line without a proposal, with its file name; a taken name gets a number."""
        files.write_text(self.root / "ideas" / "proposals" / "a-piano-practice-app.md", text("another idea"))
        task, = self.tasks()
        self.assertEqual((task.kind, task.title, task.phase, task.cost), ("propose", PIANO, "propose", 4.0))
        self.assertEqual(task.data["file"], "a-piano-practice-app-2.md")
        ideas.link(self.ctx, PIANO, proposal="a-piano-practice-app-2.md")
        self.assertEqual(self.tasks()[0].data["line"], TUNER)
        ideas.link(self.ctx, TUNER, proposal="a-guitar-tuner.md")
        self.assertEqual(self.tasks(), [])

    def test_a_line_that_used_its_tries(self):
        """I009: an idea tried max_attempts times is passed over."""
        for _ in range(self.ctx.config["runs"]["max_attempts"]):
            runs.note_try(self.ctx, runs.tries_key("propose", line=PIANO), "count")
        self.assertEqual(self.tasks()[0].data["line"], TUNER)

    def test_the_open_ones(self):
        """I010: none while max_open_proposals are open; a decided one doesn't count."""
        most = self.ctx.config["runs"]["max_open_proposals"]
        for n in range(most):
            files.write_text(self.root / "ideas" / "proposals" / f"p{n}.md", text(f"idea {n}"))
        self.assertEqual(self.tasks(), [])
        files.write_text(self.root / "ideas" / "proposals" / "p0.md", text("idea 0", status="REJECTED"))
        self.assertEqual(len(self.tasks()), 1)

    def test_an_empty_inbox_gives_nothing(self):
        """I011: the suggestion of Claude's own is step 37's; this flow gives no suggest task."""
        self.inbox()
        self.assertEqual(self.tasks(), [])

    def test_a_line_in_quotes(self):
        """I009: a proposal of a line that begins with quotes is still known as that line's."""
        line = '"Quiet" mode'
        self.inbox(line)
        self.written(self.tasks()[0])
        self.assertEqual(self.tasks(), [])
        self.assertEqual(proposal.link_found(self.ctx), 1)
        self.assertIn(line, ideas.links(self.ctx))


class Run(Base):
    def attach(self, key):
        folder = self.root / "ideas" / "attachments" / key
        folder.mkdir(parents=True)
        (folder / "shot.png").write_bytes(b"x")
        files.write_json(folder / "index.json", [{"name": "shot.png", "kind": "file", "note": "", "added": NOW}])
        return folder

    def test_attachments(self):
        """I002: the prompt names the files and NOTES.md, the run may not write them, and they move to the proposal's."""
        old = self.attach(ideas.idea_key(PIANO))
        task, = self.tasks()
        spec = self.spec(task)
        for part in ("shot.png", "NOTES.md", ideas.idea_key(PIANO), "Build the proposal on them"):
            self.assertIn(part, spec.prompt)
        self.assertFalse([p for p in spec.writable if "attachments" in p])
        self.written(task)
        self.assertTrue(self.settle(task).ok)
        self.assertFalse((old / "shot.png").exists())
        self.assertTrue((self.root / "ideas" / "attachments" / "a-piano-practice-app" / "shot.png").exists())
        self.assertEqual(ideas.links(self.ctx)[PIANO]["proposal"], "a-piano-practice-app.md")

    def test_no_attachments_no_note(self):
        """I003: no note in the prompt and no folder made."""
        task, = self.tasks()
        self.assertNotIn("The user attached files", self.spec(task).prompt)
        self.written(task)
        self.settle(task)
        self.assertFalse((self.root / "ideas" / "attachments").exists())

    def test_the_prompt_and_the_rules(self):
        """I005: the drawings are listed; the run may not edit the inbox or about-me.md."""
        task, = self.tasks()
        spec = self.spec(task)
        self.assertIn(pictures.text(), spec.prompt)
        self.assertIn(PIANO, spec.prompt)
        self.assertIn("proposals/a-piano-practice-app.md", spec.prompt)
        self.assertEqual(spec.cwd, self.ctx.ideas)
        self.assertEqual(spec.tools, list(proposal.TOOLS))
        for name in ("inbox.md", "about-me.md"):
            self.assertIn(f"Edit({claude.rule_path(self.ctx.ideas / name)})", spec.deny)
        self.assertEqual(spec.wrap_up_writable, [str(self.ctx.ideas / "proposals" / "a-piano-practice-app.md")])
        self.assertNotIn("record the user's recent decisions", spec.prompt)
        self.assertIn("finish a-piano-practice-app.md as it stands", spec.wrap_up_message)
        self.assertEqual(phases.REGISTRY.get("propose").tries_key(task), f"propose:{PIANO}")

    def test_the_picture_names(self):
        """I005: a name with the marks a run adds still counts; anything else is none."""
        self.assertEqual((pictures.picked("**Piano**."), pictures.picked(""), pictures.picked("bulb")),
                         ("piano", "", ""))

    def test_a_run_for_an_app(self):
        """I002: a marked line writes into the app's folder; a toml-only app gets the folder made."""
        self.app("Demo")
        (self.ctx.projects_dir / "Demo" / "app.json").unlink()
        (self.ctx.projects_dir / "Demo").rmdir()
        self.inbox("Weeks (project `demo`)")
        task, = self.tasks()
        self.assertEqual(task.app, "Demo")
        spec = self.spec(task)
        path = self.ctx.projects_dir / "Demo" / "proposals" / task.data["file"]
        self.assertTrue(path.parent.is_dir())
        self.assertIn(str(path), spec.writable)
        self.assertIn(str(path), spec.prompt)
        self.assertIn(self.ctx.projects_dir / "Demo", spec.add_dirs)

    def test_the_last_mark_counts(self):
        """I009: the app of a line is the last mark that names a known app."""
        self.app("one")
        self.app("two")
        self.assertEqual(proposal.app_of(self.ctx, "x (project `one`) y (project `TWO`)"), "two")
        self.assertIsNone(proposal.app_of(self.ctx, "x about `one`"))
        self.assertIsNone(proposal.app_of(self.ctx, "x (project `gone`)"))
        self.assertEqual(proposal.apps_named(self.ctx, "like `ONE`, not two"), ["one"])

    def test_a_broken_projects_toml(self):
        """I009: an app named while projects.toml is broken: a strict task, and the setup refuses, naming the app."""
        self.app("demo")
        files.write_text(self.root / "projects.toml", "[projects")
        self.inbox("Read `demo`")
        task, = self.tasks()
        self.assertEqual(task.privacy, "strict")
        with self.assertRaisesRegex(rules.RulesUnreadable, "demo"):
            self.spec(task)
        with self.assertRaises(rules.RulesUnreadable):
            rules.reply_reads(self.ctx, "demo")


class Decisions(Base):
    def decide(self, name, app=None, strict=False, status="REJECTED"):
        if app:
            self.app(app, **({"privacy": "strict"} if strict else {}))
        path = ideas.proposal_path(self.ctx, name, app)
        path.parent.mkdir(parents=True, exist_ok=True)
        files.write_text(path, text(f"line of {name}", status="PROPOSED", title=name.title()))
        proposal.note_decisions(self.ctx)
        files.write_text(path, text(f"line of {name}", status=status, title=name.title()))
        self.assertEqual(proposal.note_decisions(self.ctx), 1)

    def learned(self):
        return {d["proposal"]: d["learned"] for d in ideas.load_decisions(self.ctx)}

    def test_marked_learned_only_when_named(self):
        """I009: the prompt asks to record the decisions; only those learned.md names are marked learned."""
        self.decide("zeta")
        self.decide("eta")
        task, = self.tasks()
        prompt = self.spec(task).prompt
        self.assertIn("`proposals/zeta.md` (Zeta): PROPOSED -> REJECTED", prompt)
        self.assertIn("Also append to `learned.md`", prompt)
        self.written(task)
        files.write_text(self.root / "ideas" / "learned.md", "- 2027-01-15, beta.md and zeta.md: too big\n")
        self.settle(task)
        self.assertEqual(self.learned(), {"zeta.md": True, "eta.md": False})

    def test_an_apps_proposal(self):
        """I009: a decision on an app's proposal brings the user's notes along, but never a strict app's."""
        self.decide("open-one", app="demo")
        self.decide("secret", app="quiet", strict=True)
        task, = self.tasks()
        prompt = self.spec(task).prompt
        self.assertIn("open-one.md", prompt)
        self.assertIn("> - too big", prompt)
        self.assertNotIn("secret.md", prompt.lower())


class Settling(Base):
    def test_history_in_both_repositories(self):
        """I002: an app's proposal is committed in projects, the link in ideas."""
        self.app("demo")
        for repo in ("ideas", "projects"):
            support.git("init", "-q", cwd=self.root / repo)
        self.inbox("Weeks (project `demo`)")
        task, = self.tasks()
        self.written(task, app="demo")
        self.assertTrue(self.settle(task).ok)
        for repo, name in (("ideas", "inbox.json"), ("projects", f"demo/proposals/{task.data['file']}")):
            shown = support.git("show", "--name-only", "--format=", cwd=self.root / repo).stdout.split()
            self.assertEqual(shown, [name], repo)

    def test_the_notes(self):
        """I009: v1's two notes for a run that didn't do its job."""
        task, = self.tasks()
        self.assertEqual(self.settle(task).note, "the run didn't write the proposal")
        self.written(task, status="APPROVED")
        self.assertEqual(self.settle(task).note, "the proposal's status is APPROVED, not PROPOSED")

    def test_the_pass_links_and_moves_what_a_lost_run_left(self):
        """I002: link_found moves the idea's attachments with the link, and commits."""
        support.git("init", "-q", cwd=self.root / "ideas")
        key = ideas.idea_key(PIANO)
        folder = self.root / "ideas" / "attachments" / key
        folder.mkdir(parents=True)
        (folder / "a.txt").write_text("a", encoding="utf-8")
        files.write_json(folder / "index.json", [{"name": "a.txt", "kind": "file", "note": "", "added": NOW}])
        task, = self.tasks()
        self.written(task)
        for fn in registry.hooks().upkeep:
            fn(self.ctx)
        self.assertTrue((self.root / "ideas" / "attachments" / "a-piano-practice-app" / "a.txt").exists())
        self.assertEqual(len(support.git("log", "--format=%s", cwd=self.root / "ideas").stdout.splitlines()), 1)


class Stages(Base):
    def test_stages_by_status(self):
        """I010: a waiting one asks; a decided one doesn't; an audit setup isn't this flow's; since is a good number."""
        folder = self.root / "ideas" / "proposals"
        files.write_text(folder / "a.md", text("", title="A"))
        files.write_text(folder / "b.md", text("b", status="APPROVED"))
        files.write_text(folder / "c.md", text("c", status="REJECTED"))
        files.write_text(folder / "d.md", text("d", extra="Kind: audit setup"))
        self.ctx.state.mkdir(parents=True, exist_ok=True)
        (self.ctx.state / "proposals.json").write_text(json.dumps({"a.md": {"since": "soon"}}), encoding="utf-8")
        found = {t.key: proposal.FLOW.stage(self.ctx, t) for t in proposal.FLOW.things(self.ctx)}
        self.assertEqual({k: s.name for k, s in found.items()}, {"a": "proposal", "b": "app", "c": "done"})
        self.assertEqual((found["a"].link, found["a"].since), ("/idea/a#decide", 0.0))

    def test_an_apps_link(self):
        """I010: the link of a proposal about an app."""
        self.app("demo")
        path = ideas.proposal_path(self.ctx, "x", "demo")
        path.parent.mkdir(parents=True)
        files.write_text(path, text("x", title="X"))
        thing, = proposal.FLOW.things(self.ctx)
        stage = proposal.FLOW.stage(self.ctx, thing)
        self.assertEqual((stage.link, stage.app, stage.urgency), ("/app/demo?tab=work#decide", "demo", 5))


if __name__ == "__main__":
    unittest.main()
