"""Acceptance tests of step 36 (G5 brief, recipe 1.4): decide and approve.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
"""
import support  # noqa: F401

import unittest
from unittest import mock

if not (support.CODE / "steps" / "36-report.md").exists():
    raise unittest.SkipTest("step 36 isn't built yet (no v2\\steps\\36-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import phases  # noqa: E402
from thinkerer.engine.phases import RunResult  # noqa: E402
from thinkerer.flows import proposal, registry  # noqa: E402
from thinkerer.store import apps, files, ideas, journal, timeline  # noqa: E402

NOW = support.NOW
PIANO = "A piano practice app"
KEY = ideas.idea_key(PIANO)
STEM = "a-piano-practice-app"
NOTES = "- 2026-12-20, you: keep it small\n- 2026-12-21, you: no account"


def text(line=PIANO, status="PROPOSED", title="Piano Practice", becomes="windows", notes=NOTES):
    return (f"# {title}\nStatus: {status}\nOrigin: Your ideas\nInbox line: \"{line}\"\nPriority:\nBecomes: {becomes}\n\n"
            f"## Your notes\n{notes}\n\n## What it is\nAn app.\n")


class Deciding(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.ctx.config.setdefault("wishes", {})["guesses"] = 0
        for folder in ("ideas/proposals", "projects"):
            (self.root / folder).mkdir(parents=True)
        self.fill()

    def fill(self):
        """An idea with a proposal, a message, an attachment, its wishes and a drawing."""
        here = self.root / "ideas"
        files.write_text(here / "inbox.md", f"# Inbox\n\n## Your ideas\n\n- {PIANO}\n")
        files.write_text(here / "proposals" / f"{STEM}.md", text())
        ideas.link(self.ctx, PIANO, proposal=f"{STEM}.md")
        timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "for my digital piano"}, idea=KEY)
        for folder in (here / "attachments" / STEM, here / "wishes" / KEY):
            folder.mkdir(parents=True)
            (folder / "a.png").write_bytes(b"png")
        files.write_json(here / "attachments" / STEM / "index.json",
                         [{"name": "a.png", "kind": "file", "note": "my piano", "added": NOW, "bytes": 3}])
        files.write_json(here / "wishes" / f"{KEY}.json", {
            "line": PIANO, "guesses": [], "points": [], "suggestions": ["it loops a hard part"], "skipped": False, "at": NOW})

    def tree(self, *tops):
        """Every file under these folders, with what is in it."""
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for top in tops
                for p in (self.root / top).rglob("*") if p.is_file()}

    def act(self, kind="decision"):
        return next(a for a in journal.actions(self.ctx) if any(e for e in a.timeline))

    # ---- a new app

    def test_an_idea_becomes_an_app(self):
        """SPEC 3.3: all of it is in the app, and the inbox line, its link and the timeline are what is left of the idea."""
        name = proposal.approve(self.ctx, STEM, note="go")
        self.assertEqual(name, "piano-practice")
        app = self.root / "projects" / name
        work = app / "work" / STEM
        data = files.read_json(app / "app.json", {})
        self.assertEqual((data["title"], data["kind"], data["from"], "approving" in data),
                         ("Piano Practice", "built_here", [STEM], False))
        self.assertEqual(ideas.find_proposal(self.ctx, STEM).status, "APPROVED")
        self.assertEqual(ideas.find_proposal(self.ctx, STEM).app, name)
        self.assertIn("go", files.read_text(app / "proposals" / f"{STEM}.md"))
        self.assertEqual(files.read_json(work / "form.json", {})["chosen"], ["windows"])
        item = files.read_json(work / "item.json", {})
        self.assertEqual((item["id"], item["app"]), (STEM, name))
        self.assertTrue((work / "PROPOSAL.md").exists())
        self.assertTrue((app / "attachments" / "a.png").exists())
        self.assertTrue((app / "wishes.json").exists())
        idea, = files.read_json(app / "suggestions.json", [])
        self.assertEqual((idea["text"], idea["source"], idea["state"]), ("it loops a hard part", "guess", "open"))
        self.assertEqual([(e["kind"], e.get("text")) for e in timeline.read(self.ctx, app=name)][0], ("message", "for my digital piano"))
        self.assertEqual(timeline.read(self.ctx, app=name)[-1]["kind"], "decision")
        self.assertEqual(ideas.links(self.ctx)[PIANO]["app"], name)
        left = {p for p in self.tree("ideas") if "/timelines/" not in p}
        self.assertEqual({p for p in left if not p.endswith("index.json")}, {"ideas/inbox.md", "ideas/inbox.json"})
        self.assertFalse((work / "app").exists())

    def test_what_it_becomes_can_be_changed_on_the_card(self):
        """E42: the planner's pick, unless the user picks; nothing usable is a page (B001)."""
        self.assertEqual(proposal.becomes(text(becomes="Windows, android")), ["windows", "android"])
        self.assertEqual((proposal.becomes(text(becomes="a poem")), proposal.becomes("# x\n")), (["page"], ["page"]))
        name = proposal.approve(self.ctx, STEM, forms=["page", "android"])
        self.assertEqual(files.read_json(self.root / "projects" / name / "work" / STEM / "form.json", {})["chosen"],
                         ["page", "android"])

    def test_a_crash_at_any_write_is_finished_by_the_next_pass(self):
        """Each write, removal and rename of an approval fails once; `finish` then ends in the same files, or the approval
        never began and nothing of it is left."""
        proposal.approve(self.ctx, STEM)
        whole = {k: v for k, v in self.tree("ideas", "projects").items() if not k.endswith(".lock")}
        real = {name: getattr(files, name) for name in ("write_bytes", "unlink")}
        done = began = 0
        for stop_at in range(1, 200):
            with support.temp_root() as root:
                self.root, self.ctx.data = root, root
                for folder in ("ideas/proposals", "projects"):
                    (root / folder).mkdir(parents=True)
                self.fill()
                before = self.tree("ideas", "projects")
                count = [0]

                def failing(name, count=count, stop_at=stop_at):
                    def call(path, *a, **kw):
                        if "state" not in str(path):
                            count[0] += 1
                            if count[0] >= stop_at:
                                raise OSError("the power went")
                        return real[name](path, *a, **kw)
                    return call

                with mock.patch.object(files, "write_bytes", failing("write_bytes")), \
                        mock.patch.object(files, "unlink", failing("unlink")):
                    try:
                        proposal.approve(self.ctx, STEM)
                    except OSError:
                        pass
                    else:
                        if count[0] < stop_at:
                            done = stop_at
                proposal.finish(self.ctx)
                after = self.tree("ideas", "projects")
                if after != before:
                    began += 1
                    self.assertEqual(sorted(after), sorted(whole), f"stopped at write {stop_at}")
                    self.assertEqual({k for k in after if after[k] != whole[k] and not k.endswith(".jsonl")}, set())
                self.assertEqual(proposal.finish(self.ctx), [])
            if done:
                break
        self.assertGreater(done, 8)
        self.assertGreater(began, 5)

    def test_take_it_back(self):
        """E33: also after a pass; `ideas\\` is byte for byte as it was, and the app is gone."""
        before = self.tree("ideas")
        name = proposal.approve(self.ctx, STEM)
        proposal.finish(self.ctx)
        for tidy in (proposal.note_decisions, proposal.link_found):
            tidy(self.ctx)
        self.assertEqual(self.act().task, {"kind": "execute", "target": STEM})
        journal.take_back(self.ctx, self.act().id)
        self.assertEqual(self.tree("ideas"), before)
        self.assertFalse((self.root / "projects" / name).exists())

    def test_only_what_waits_can_be_decided(self):
        proposal.reject(self.ctx, STEM, note="not now")
        self.assertEqual(ideas.find_proposal(self.ctx, STEM).status, "REJECTED")
        self.assertFalse((self.root / "ideas" / "wishes" / KEY).exists())
        self.assertEqual(timeline.read(self.ctx, idea=KEY)[-1]["kind"], "decision")
        proposal.approve(self.ctx, STEM)
        for again in (lambda: proposal.approve(self.ctx, STEM), lambda: proposal.reject(self.ctx, STEM),
                      lambda: proposal.ask_changes(self.ctx, STEM, "smaller")):
            with self.assertRaises(ideas.IdeaError):
                again()
        self.assertTrue(registry.hooks().finish_approvals)

    # ---- a revision

    def test_a_revision_keeps_the_users_notes(self):
        """Asked for with a note; a run that drops a line of the notes gets it put back; it waits for the user again."""
        with self.assertRaises(ideas.IdeaError):
            proposal.ask_changes(self.ctx, STEM, "  ")
        proposal.ask_changes(self.ctx, STEM, "make it smaller")
        task, = [t for t in proposal.FLOW.tasks(self.ctx, self.ctx.config, NOW) if t.kind == "revise"]
        self.assertEqual((task.target, task.band), (STEM, 1))
        phase = phases.REGISTRY.get("revise")
        spec = phases.build_spec(self.ctx, phase, task, failures=0)
        path = self.root / "ideas" / "proposals" / f"{STEM}.md"
        self.assertEqual([p.lower() for p in spec.wrap_up_writable], [str(path).lower()])
        files.write_text(path, text(title="Small Piano", notes="- 2026-12-20, you: keep it small"))
        self.assertTrue(phase.settle(self.ctx, task, RunResult("r", "finished", NOW, NOW + 9)).ok)
        now = files.read_text(path)
        self.assertEqual(ideas.parse_proposal(path.name, now).status, "PROPOSED")
        for line in ("keep it small", "no account", "make it smaller"):
            self.assertEqual(now.count(line), 1, line)
        self.assertLess(now.index("no account"), now.index("## What it is"))

    # ---- a proposal about an app

    def demo(self, **project):
        """The user's folder, a repository with one tracked and one untracked file, registered."""
        yours = self.root / "yours" / "demo"
        yours.mkdir(parents=True)
        for name in ("main.py", "secret.csv", "loose.txt"):
            (yours / name).write_text(name, encoding="utf-8")
        for args in (("init", "-q"), ("add", "main.py", "secret.csv"),
                     ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")):
            support.git(*args, cwd=yours)
        apps.save_app(self.ctx, {"name": "demo", "title": "Demo", "kind": "your_folder", "folder": str(yours)})
        rows = "".join(f"{k} = {v}\n" for k, v in {"path": f'"{yours.as_posix()}"', **project}.items())
        files.write_text(self.root / "projects.toml", f"[projects.demo]\n{rows}")
        self.ctx.projects = apps.read_projects(self.ctx)
        files.write_text(self.root / "projects" / "demo" / "proposals" / "the-week.md", text(line="The week (project `demo`)", title="The week"))
        return yours

    def test_a_proposal_about_an_app_works_in_that_app(self):
        """P035: no new app; its code folder has the tracked files only, a history of its own, and yours is only read."""
        yours = self.demo()
        listed = self.tree("yours")
        self.assertEqual(proposal.approve(self.ctx, "the-week"), "demo")
        self.assertEqual([a.name for a in apps.apps(self.ctx)], ["demo"])
        item = files.read_json(self.root / "projects" / "demo" / "work" / "the-week" / "item.json", {})
        self.assertEqual((item["kind"], item["project"]), ("repo", "demo"))
        code = proposal.code_folder(self.ctx, "demo", "the-week")
        self.assertEqual(sorted(p.name for p in code.iterdir() if p.name != ".git"), ["main.py", "secret.csv"])
        self.assertEqual(len(support.git("log", "--format=%h", cwd=code).stdout.split()), 1)
        self.assertEqual(self.tree("yours"), listed)
        self.assertIn("loose.txt", support.git("status", "--porcelain", cwd=yours).stdout)
        (code / "main.py").write_text("mine", encoding="utf-8")
        self.assertEqual((proposal.code_folder(self.ctx, "demo", "the-week") / "main.py").read_text(encoding="utf-8"), "mine")

    def test_a_strict_apps_data_never_gets_there(self):
        """The folder with a data file in it goes again, and the reason names no file."""
        self.demo(privacy='"strict"', extra_deny='["Read(*.csv)"]')
        proposal.approve(self.ctx, "the-week")
        with self.assertRaises(ValueError) as why:
            proposal.code_folder(self.ctx, "demo", "the-week")
        self.assertIn("demo", str(why.exception))
        self.assertNotIn("secret", str(why.exception))
        self.assertEqual([p for p in (self.root / "projects").rglob("*.csv")], [])

    def test_a_link_in_the_history_is_refused(self):
        """Unpacked, a link to a file inside would be a second copy of it under a name no rule knows."""
        yours = self.demo()
        blob = support.git("rev-parse", "HEAD:secret.csv", cwd=yours).stdout.strip()
        support.git("update-index", "--add", "--cacheinfo", f"120000,{blob},link.txt", cwd=yours)
        support.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "a link", cwd=yours)
        self.assertIn("120000", support.git("ls-tree", "HEAD", "link.txt", cwd=yours).stdout)
        proposal.approve(self.ctx, "the-week")
        with self.assertRaises(ValueError) as why:
            proposal.code_folder(self.ctx, "demo", "the-week")
        self.assertIn("demo", str(why.exception))
        self.assertNotIn("link.txt", str(why.exception))
        work = self.root / "projects" / "demo" / "work" / "the-week"
        self.assertEqual([p.name for p in work.iterdir() if p.is_dir() and p.name != "attachments"], [])

    def test_a_new_app_gets_an_empty_folder(self):
        name = proposal.approve(self.ctx, STEM)
        code = proposal.code_folder(self.ctx, name, STEM)
        self.assertEqual((code.name, [p.name for p in code.iterdir()]), ("app", [".git"]))


if __name__ == "__main__":
    unittest.main()
