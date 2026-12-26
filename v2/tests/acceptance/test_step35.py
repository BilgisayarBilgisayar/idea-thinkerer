"""Acceptance tests of step 35 (G5 brief, recipe 1.4): an idea becomes a proposal.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
No run starts: the tests write what a run would have written, and settle it.
"""
import support  # noqa: F401

import json
import unittest

if not (support.CODE / "steps" / "35-report.md").exists():
    raise unittest.SkipTest("step 35 isn't built yet (no v2\\steps\\35-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import phases  # noqa: E402
from thinkerer.engine.phases import RunResult  # noqa: E402
from thinkerer.flows import pictures, proposal, registry  # noqa: E402
from thinkerer.store import apps, files, ideas, runs  # noqa: E402

NOW = support.NOW
PIANO = "A piano practice app"
TUNER = "A guitar tuner"


def text(line, status="PROPOSED", title="Piano"):
    return (f"# {title}\nStatus: {status}\nOrigin: Your ideas\nInbox line: \"{line}\"\nPriority:\nPicture: piano\n\n"
            "## Your notes\n\n## What it is\nAn app.\n")


class Proposing(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.ctx.config.setdefault("wishes", {})["guesses"] = 0      # step 109's guesses come before a proposal
        (self.root / "ideas" / "proposals").mkdir(parents=True)
        self.inbox(PIANO, TUNER)

    def inbox(self, *lines):
        files.write_text(self.root / "ideas" / "inbox.md", "# Inbox\n\n## Your ideas\n\n" + "".join(f"- {x}\n" for x in lines))

    def app(self, name, **project):
        """A registered app with a folder of the user's and the app's own copy of it."""
        yours = self.root / "yours" / name
        for folder in (yours, self.ctx.copies / name):
            folder.mkdir(parents=True)
            (folder / "main.py").write_text("print()\n", encoding="utf-8")
        apps.save_app(self.ctx, {"name": name, "title": name, "kind": "your_folder", "folder": str(yours)})
        rows = [f'path = "{yours.as_posix()}"'] + [f'{k} = "{v}"' for k, v in project.items()]
        old = files.read_text(self.root / "projects.toml", "") or ""
        files.write_text(self.root / "projects.toml", old + f"[projects.{name}]\n" + "\n".join(rows) + "\n")
        self.ctx.projects = apps.read_projects(self.ctx)
        return yours

    def tasks(self):
        return [t for t in proposal.FLOW.tasks(self.ctx, self.ctx.config, NOW) if t.kind == "propose"]

    def settle(self, task):
        return phases.REGISTRY.get("propose").settle(self.ctx, task, RunResult("r1", "finished", NOW, NOW + 60))

    def written(self, task, app=None, **kw):
        path = ideas.proposal_path(self.ctx, task.data["file"].removesuffix(".md"), app)
        path.parent.mkdir(parents=True, exist_ok=True)
        files.write_text(path, text(task.data["line"], **kw))
        return path

    def test_a_run_leaves_a_proposal_that_waits_for_the_user(self):
        """The first idea of the inbox, linked, with its attachments moved and one commit."""
        support.git("init", "-q", cwd=self.root / "ideas")
        old = self.root / "ideas" / "attachments" / ideas.idea_key(PIANO)
        old.mkdir(parents=True)
        (old / "notes.txt").write_text("a", encoding="utf-8")
        files.write_json(old / "index.json", [{"name": "notes.txt", "kind": "file", "note": "", "added": NOW, "bytes": 1}])
        task, = self.tasks()
        self.assertEqual((task.data["line"], task.target, task.band), (PIANO, ideas.idea_key(PIANO), 7))
        prompt = phases.build_spec(self.ctx, phases.REGISTRY.get("propose"), task, failures=0).prompt
        self.assertIn("notes.txt", prompt)
        self.written(task)
        self.assertTrue(self.settle(task).ok)
        self.assertEqual(ideas.links(self.ctx)[PIANO]["proposal"], task.data["file"])
        new = self.root / "ideas" / "attachments" / task.data["file"].removesuffix(".md")
        self.assertTrue((new / "notes.txt").exists())
        self.assertFalse((old / "notes.txt").exists())
        log = support.git("log", "--format=%s", cwd=self.root / "ideas").stdout.strip().splitlines()
        self.assertEqual(len(log), 1)
        self.assertEqual(self.tasks()[0].data["line"], TUNER)

    def test_a_run_without_a_proposal_did_not_do_its_job(self):
        """No file, and a file with another status: not ok, and nothing is linked."""
        task, = self.tasks()
        self.assertFalse(self.settle(task).ok)
        self.written(task, status="APPROVED")
        self.assertFalse(self.settle(task).ok)
        self.assertEqual(ideas.links(self.ctx), {})

    def test_a_crash_before_the_link(self):
        """The proposal is there and the link isn't: the next idea is next (asking writes nothing), and the pass links it."""
        task, = self.tasks()
        self.written(task)
        self.assertEqual([t.data["line"] for t in self.tasks()], [TUNER])
        self.assertEqual(ideas.links(self.ctx), {})
        self.assertEqual((proposal.link_found(self.ctx), proposal.link_found(self.ctx)), (1, 0))
        self.assertEqual(ideas.links(self.ctx)[PIANO]["proposal"], task.data["file"])

    def test_a_broken_link_file_stops_all_proposals(self):
        files.write_text(self.root / "ideas" / "proposals" / "a-piano-practice-app.md", text(PIANO))
        (self.root / "ideas" / "inbox.json").write_text("{", encoding="utf-8")
        self.assertEqual(self.tasks(), [])
        self.assertEqual(proposal.link_found(self.ctx), 0)
        self.assertEqual((self.root / "ideas" / "inbox.json").read_text(encoding="utf-8"), "{")
        stages = [proposal.FLOW.stage(self.ctx, t) for t in proposal.FLOW.things(self.ctx)]
        self.assertTrue(any(s.name == "alert" and s.waits_for == "user" and s.urgency == 1 and s.ask == ideas.BROKEN_LINKS
                            for s in stages))

    def test_no_more_than_the_open_ones_allowed_and_no_third_try(self):
        """I009, I010: max_open_proposals holds all; an idea that failed twice is passed over."""
        key = runs.tries_key("propose", line=PIANO)
        for _ in range(self.ctx.config["runs"]["max_attempts"]):
            runs.note_try(self.ctx, key, "count")
        self.assertEqual([t.data["line"] for t in self.tasks()], [TUNER])
        for n in range(self.ctx.config["runs"]["max_open_proposals"]):
            files.write_text(self.root / "ideas" / "proposals" / f"p{n}.md", text(f"idea {n}"))
        self.assertEqual(self.tasks(), [])

    def test_an_app_named_in_an_idea(self):
        """A strict one makes the task strict; the run gets the app's copy, never the user's folder."""
        yours = self.app("demo", privacy="strict")
        self.inbox("Something that reads what `demo` writes")
        task, = self.tasks()
        self.assertEqual(task.privacy, "strict")
        spec = phases.build_spec(self.ctx, phases.REGISTRY.get("propose"), task, failures=0)
        given = [str(p).lower() for p in (spec.cwd, *spec.add_dirs)]
        self.assertIn(str(self.ctx.copies / "demo").lower(), given)
        self.assertFalse([p for p in given if p.startswith(str(yours).lower())])
        self.assertNotIn(str(yours).lower(), spec.prompt.lower().replace("/", "\\"))
        self.assertFalse(spec.shell)
        self.assertFalse(spec.network)
        self.assertEqual({p.lower() for p in spec.writable},
                         {str(self.root / "ideas" / "proposals" / task.data["file"]).lower(),
                          str(self.root / "ideas" / "learned.md").lower()})

    def test_an_idea_for_an_app_goes_into_the_app(self):
        """SPEC 3.3: a line marked for an app gives a proposal in the app's own folder, linked to it."""
        self.app("demo")
        line = "Show the week as well (project `demo`)"
        self.inbox(line)
        task, = self.tasks()
        self.written(task, app="demo", title="The week")
        self.assertTrue(self.settle(task).ok)
        found = ideas.find_proposal(self.ctx, task.data["file"].removesuffix(".md"))
        self.assertEqual(found.app, "demo")
        self.assertEqual(ideas.links(self.ctx)[line]["app"], "demo")
        stage = {t.key: proposal.FLOW.stage(self.ctx, t) for t in proposal.FLOW.things(self.ctx)}
        self.assertEqual([s.name for s in stage.values()], ["app_proposal"])

    def test_a_proposal_is_in_needs_you(self):
        """The stage of a new one, with its place and its link, and the registry is complete with this flow."""
        task, = self.tasks()
        self.written(task)
        self.settle(task)
        stage, = [proposal.FLOW.stage(self.ctx, t) for t in proposal.FLOW.things(self.ctx)]
        self.assertEqual((stage.name, stage.waits_for, stage.urgency), ("proposal", "user", 5))
        self.assertEqual(stage.link, f"/idea/{ideas.idea_key(PIANO)}#decide")
        self.assertIn("Piano", stage.ask)
        self.assertEqual(registry.check(registry.flows(), registry.module_names()), [])

    def test_a_decision_is_noticed_by_a_program(self):
        """note_decisions: one entry for a change of status, none the second time."""
        task, = self.tasks()
        path = self.written(task)
        proposal.note_decisions(self.ctx)
        files.write_text(path, text(PIANO, status="REJECTED"))
        self.assertEqual(proposal.note_decisions(self.ctx), 1)
        self.assertEqual(proposal.note_decisions(self.ctx), 0)
        self.assertEqual([d["to"] for d in json.loads((self.ctx.state / "decisions.json").read_text(encoding="utf-8"))],
                         ["REJECTED"])
        self.assertTrue(registry.hooks().upkeep)

    def test_the_names_of_the_drawings(self):
        """I005: the prompt lists them, and only those count."""
        task, = self.tasks()
        prompt = phases.build_spec(self.ctx, phases.REGISTRY.get("propose"), task, failures=0).prompt
        for name in pictures.PICTURES:
            self.assertIn(f"- {name}:", prompt)
        first = next(iter(pictures.PICTURES))
        self.assertEqual((pictures.picked(first), pictures.picked("a dragon")), (first, ""))


if __name__ == "__main__":
    unittest.main()
