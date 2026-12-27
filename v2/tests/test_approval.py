"""flows\\approval.py and the revise run of flows\\proposal.py (step 36), beside the acceptance tests: a half-done or
hand-made approval, what a revision may not do, and the code folder's refusals. No run starts: the tests write what a
run would have written, and settle it. Git runs only in the temporary folder."""
import support  # noqa: F401

import io
import json
import tarfile
import unittest
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import claude, phases, queue
from thinkerer.engine.phases import RunResult
from thinkerer.flows import approval, proposal, reads, registry, rules, stash
from thinkerer.store import apps, files, ideas, journal, runs, timeline

NOW = support.NOW
PIANO = "A piano practice app"
KEY = ideas.idea_key(PIANO)
STEM = "a-piano-practice-app"
WEEK = "The week (project `demo`)"


def text(line=PIANO, status="PROPOSED", title="Piano Practice", origin="Your ideas", notes="- too big"):
    return (f"# {title}\nStatus: {status}\nOrigin: {origin}\nInbox line: \"{line}\"\nPriority:\nBecomes: page\n\n"
            f"## Your notes\n{notes}\n\n## What it is\nAn app.\n")


class Base(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.ctx.config["wishes"]["guesses"] = 0
        (self.root / "ideas" / "proposals").mkdir(parents=True)
        (self.root / "projects").mkdir()
        files.write_text(self.root / "ideas" / "inbox.md", f"# Inbox\n\n## Your ideas\n\n- {PIANO}\n")

    def written(self, **kw):
        """PIANO's proposal, linked and seen as waiting."""
        path = self.root / "ideas" / "proposals" / f"{STEM}.md"
        files.write_text(path, text(**kw))
        ideas.link(self.ctx, PIANO, proposal=path.name)
        proposal.note_decisions(self.ctx)
        return path

    def demo(self, **project):
        """The user's folder (a repository), registered as demo, with a proposal about it, seen as waiting."""
        yours = self.root / "yours" / "demo"
        yours.mkdir(parents=True)
        (yours / "main.py").write_text("main", encoding="utf-8")
        for args in (("init", "-q"), ("add", "-A"), ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")):
            support.git(*args, cwd=yours)
        apps.save_app(self.ctx, {"name": "demo", "title": "Demo", "kind": "your_folder", "folder": str(yours)})
        rows = "".join(f"{k} = {v}\n" for k, v in {"path": f'"{yours.as_posix()}"', **project}.items())
        files.write_text(self.root / "projects.toml", f"[projects.demo]\n{rows}")
        self.ctx.projects = apps.read_projects(self.ctx)
        path = self.root / "projects" / "demo" / "proposals" / "the-week.md"
        files.write_text(path, text(line=WEEK, title="The week"))
        proposal.note_decisions(self.ctx)
        return yours, path

    def status(self, stem=STEM):
        return ideas.find_proposal(self.ctx, stem).status

    def hand(self, path, status):
        files.write_text(path, ideas.set_field(files.read_text(path), "Status", status))

    def upkeep(self):
        for tidy in proposal.FLOW.upkeep:
            tidy(self.ctx)

    def tree(self, *tops):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for top in tops
                for p in (self.root / top).rglob("*") if p.is_file()}

    def decisions_in(self, **owner):
        return [e for e in timeline.read(self.ctx, **owner) if e["kind"] == "decision"]


class NewApp(Base):
    def test_broken_links_stop_it(self):
        """E02: while inbox.json can't be read, no approval begins: the link would start the file anew."""
        self.written()
        files.write_text(self.root / "ideas" / "inbox.json", "{")
        before = self.tree("ideas", "projects")
        with self.assertRaises(ideas.IdeaError) as why:
            proposal.approve(self.ctx, STEM)
        self.assertEqual(str(why.exception), ideas.BROKEN_LINKS)
        self.assertEqual(self.tree("ideas", "projects"), before)

    def test_a_form_that_is_none(self):
        """E42: what the card sends is one of the three, or nothing is written."""
        self.written()
        for forms in ([], ["poem"], ["page", "ios"]):
            with self.assertRaises(ideas.IdeaError):
                proposal.approve(self.ctx, STEM, forms=forms)
        self.assertEqual(list((self.root / "projects").iterdir()), [])
        self.assertEqual(proposal.becomes("# x\nBecomes: android, Page, android\n"), ["android", "page"])
        self.assertEqual(proposal.becomes("# x\n\n## Plan\nBecomes: windows\n"), ["page"])

    def test_a_half_done_approval_is_not_decided_again(self):
        """E02: between the marker and the end, the proposal isn't waiting for anyone; the next pass ends it."""
        self.written()
        with mock.patch.object(timeline, "copy_idea", side_effect=OSError("full")), \
                self.assertRaises(OSError) as why:
            proposal.approve(self.ctx, STEM)
        self.assertEqual(str(why.exception), "The app is being set up; it will be ready at the next check.")
        for decide in (lambda: proposal.approve(self.ctx, STEM), lambda: proposal.reject(self.ctx, STEM),
                       lambda: proposal.ask_changes(self.ctx, STEM, "x")):
            with self.assertRaises(ideas.IdeaError):
                decide()
        files.write_text(self.root / "ideas" / "inbox.json", "{")
        self.assertEqual(proposal.finish(self.ctx), [])          # it waits for the links
        self.assertTrue((self.root / "ideas" / "proposals" / f"{STEM}.md").exists())
        files.write_json(self.root / "ideas" / "inbox.json", {PIANO: {"proposal": f"{STEM}.md", "at": 1, "app": None}})
        self.assertEqual(len(proposal.finish(self.ctx)), 1)
        self.assertEqual(ideas.links(self.ctx)[PIANO]["app"], "piano-practice")
        self.assertFalse((self.root / "ideas" / "proposals" / f"{STEM}.md").exists())
        self.assertEqual(len(self.decisions_in(app="piano-practice")), 1)

    def test_the_name_is_taken_by_another_approval(self):
        """E02: the name is looked at again inside the action; the next one is taken."""
        self.written()
        real = apps.name_from_title
        given = []

        def name(title, ctx):
            given.append(real(title, ctx))
            if len(given) == 1:
                (ctx.projects_dir / given[0]).mkdir()
            return given[-1]

        with mock.patch.object(apps, "name_from_title", name):
            self.assertEqual(proposal.approve(self.ctx, STEM), "piano-practice-2")
        self.assertEqual(list((self.root / "projects" / "piano-practice").iterdir()), [])
        self.assertEqual(len(journal.actions(self.ctx)), 1)

    def test_the_users_hand_approves_a_new_app(self):
        """I012: a status the user set by hand is carried out at the next check, with no action to take back."""
        path = self.written()
        self.hand(path, "APPROVED")
        self.upkeep()
        app = self.root / "projects" / "piano-practice"
        self.assertTrue((app / "work" / STEM / "item.json").exists())
        self.assertNotIn("approving", files.read_json(app / "app.json", {}))
        self.assertFalse(path.exists())
        self.assertEqual(journal.actions(self.ctx), [])

    def test_a_word_nobody_said_goes_back(self):
        """I012: APPROVED without the user's decision is set back, and a hand edit right after still counts."""
        path = self.root / "ideas" / "proposals" / f"{STEM}.md"
        files.write_text(path, text(status="APPROVED"))           # a first sight is no decision
        self.upkeep()
        self.assertEqual(self.status(), "PROPOSED")
        self.assertEqual(list((self.root / "projects").iterdir()), [])
        self.hand(path, "APPROVED")                              # before the next check sees PROPOSED
        self.upkeep()
        self.assertEqual(ideas.find_proposal(self.ctx, STEM).app, "piano-practice")

    def test_the_hooks_of_a_pass(self):
        """I012: what a pass runs before its upkeep notes the user's decisions first."""
        path = self.written()
        self.hand(path, "APPROVED")
        registry.hooks().finish_approvals(self.ctx)
        self.assertEqual(ideas.find_proposal(self.ctx, STEM).app, "piano-practice")
        self.assertEqual(list(proposal.FLOW.upkeep),
                         [proposal.link_found, proposal.note_decisions, proposal.finish])

    def test_an_audit_setup_makes_no_work(self):
        """E02: an audit setup is the audits' (step 49): finish leaves it alone."""
        self.demo()
        path = self.root / "projects" / "demo" / "proposals" / "audits.md"
        files.write_text(path, ideas.set_field(text(line="", status="APPROVED", title="Audits"), "Kind",
                                               "audit setup"))
        self.upkeep()
        self.assertEqual(ideas.find_proposal(self.ctx, "audits").status, "APPROVED")
        self.assertFalse((self.root / "projects" / "demo" / "work").exists())


class InAnApp(Base):
    def test_the_attachments_go_into_the_work(self):
        """E02: an app's proposal keeps what was attached in its work folder, and ideas\\ lets go of it."""
        self.demo()
        folder = self.root / "ideas" / "attachments" / "the-week"
        files.write_bytes(folder / "a.png", b"png")
        files.write_json(folder / "index.json", [{"name": "a.png", "kind": "file", "note": "n", "bytes": 3}])
        proposal.approve(self.ctx, "the-week", note="yes")
        work = self.root / "projects" / "demo" / "work" / "the-week"
        self.assertEqual((work / "attachments" / "a.png").read_bytes(), b"png")
        self.assertIn("## a.png", files.read_text(work / "attachments" / "NOTES.md"))
        self.assertFalse(folder.exists())
        self.assertFalse((work / "form.json").exists())
        self.assertIn("yes", files.read_text(work / "PROPOSAL.md"))
        self.assertEqual(self.status("the-week"), "APPROVED")

    def test_an_error_before_the_status(self):
        """E02: the status is written last: an approval that fails leaves the proposal waiting, and nothing twice."""
        _, path = self.demo()
        before = self.tree("projects")
        real = files.write_bytes

        def fails(target, data):
            if str(target) == str(path):
                raise OSError("full")
            real(target, data)

        with mock.patch.object(files, "write_bytes", fails), self.assertRaises(OSError):
            proposal.approve(self.ctx, "the-week")
        self.assertEqual(self.status("the-week"), "PROPOSED")
        self.assertEqual(self.decisions_in(app="demo"), [])
        self.assertEqual({k: v for k, v in self.tree("projects").items() if not k.endswith(".jsonl")}, before)
        proposal.approve(self.ctx, "the-week")
        self.assertEqual(len(self.decisions_in(app="demo")), 1)

    def test_approve_and_take_it_back(self):
        """I012: the work goes again and the proposal waits, byte for byte."""
        self.demo()
        before = self.tree("projects", "ideas")
        proposal.approve(self.ctx, "the-week")
        self.upkeep()
        act, = journal.actions(self.ctx)
        journal.take_back(self.ctx, act.id)
        self.assertEqual({k: v for k, v in self.tree("projects", "ideas").items() if not k.endswith(".jsonl")}, before)
        self.upkeep()
        self.assertEqual(self.status("the-week"), "PROPOSED")

    def killed(self, module, name):
        """An approval of the week that ends like a power cut in `module.name`: nothing after it runs, no cleanup too."""
        class Kill(BaseException):
            pass

        with mock.patch.object(module, name, side_effect=Kill), \
                mock.patch.object(approval, "_undo", return_value=False), self.assertRaises(Kill):
            proposal.approve(self.ctx, "the-week", note="on Monday first")
        self.assertTrue((self.root / "state" / approval.HALF).exists())

    KILLS = ((approval, "_copy_attachments"), (approval.work_store, "save_item"), (approval, "_entry"),
             (approval, "rewrite"), (approval, "_remove_attachments"))

    def attached(self):
        folder = self.root / "ideas" / "attachments" / "the-week"
        files.write_bytes(folder / "a.png", b"png")
        files.write_json(folder / "index.json", [{"name": "a.png", "kind": "file", "note": "n", "bytes": 3}])
        return folder

    def test_a_power_cut_is_finished_by_the_next_pass(self):
        """Group check S4: wherever it stopped, the approval the user gave is carried out once, with his note, and nothing
        is left of its halves."""
        for module, name in self.KILLS:
            with self.subTest(name):
                self.setUp()
                self.demo()
                folder = self.attached()
                self.killed(module, name)
                self.assertEqual(len(proposal.finish(self.ctx)), 1)
                work = self.root / "projects" / "demo" / "work" / "the-week"
                self.assertEqual(self.status("the-week"), "APPROVED")
                self.assertIn("on Monday first", files.read_text(work / "PROPOSAL.md"))
                self.assertEqual((work / "attachments" / "a.png").read_bytes(), b"png")
                self.assertTrue((work / "item.json").exists())
                entry, = self.decisions_in(app="demo")
                self.assertIn("on Monday first", entry["text"])
                self.assertFalse(folder.exists())
                self.assertFalse((self.root / "state" / approval.HALF).exists())
                self.assertEqual(proposal.finish(self.ctx), [])

    def test_a_power_cut_and_then_another_answer(self):
        """Group check S4: a no, or a yes that is taken back, leaves nothing of the approval before it."""
        for module, name in self.KILLS[:-1]:
            for answer in ("no", "yes"):
                with self.subTest(name, answer=answer):
                    self.setUp()
                    self.demo()
                    self.attached()
                    before = self.tree("projects", "ideas")
                    self.killed(module, name)
                    if answer == "no":
                        proposal.reject(self.ctx, "the-week")
                        self.assertEqual(self.status("the-week"), "REJECTED")
                    else:
                        proposal.approve(self.ctx, "the-week")
                        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
                        now = {k: v for k, v in self.tree("projects", "ideas").items() if not k.endswith(".jsonl")}
                        self.assertEqual(now, before)
                    self.assertFalse((self.root / "projects" / "demo" / "work" / "the-week").exists())
                    self.assertEqual([e for e in self.decisions_in(app="demo") if "approves" in e], [])
                    self.assertFalse((self.root / "state" / approval.HALF).exists())

    def test_a_power_cut_loses_nothing_that_came_after(self):
        """Group check S4: a file attached since stays where it is, and a mark nobody can read stops nothing."""
        self.demo()
        folder = self.attached()
        self.killed(approval, "_remove_attachments")
        files.write_bytes(folder / "new.png", b"new")
        self.assertEqual(len(proposal.finish(self.ctx)), 1)
        self.assertEqual((folder / "new.png").read_bytes(), b"new")
        for broken in ("{", "[]", '{"app": "demo"}', '{"app": "demo", "stem": "../x", "key": "k", "note": "", "made": true, '
                       '"item": false, "after": 0}'):
            files.write_text(self.root / "state" / approval.HALF, broken)
            self.assertEqual(proposal.finish(self.ctx), [], broken)
            self.assertFalse((self.root / "state" / approval.HALF).exists())
        self.assertTrue((self.root / "projects" / "demo" / "work" / "the-week" / "item.json").exists())

    def test_what_cannot_be_taken_away_yet_holds_the_next_one(self):
        """Group check S4: the mark isn't written over while it still says what is left."""
        self.demo()
        self.killed(approval, "_entry")
        with mock.patch.object(approval, "_remove_folder", side_effect=OSError("in use")), \
                self.assertRaises(ideas.IdeaError) as why:
            proposal.approve(self.ctx, "the-week")
        self.assertEqual(str(why.exception), approval.HALF_LEFT)
        self.assertEqual(proposal.approve(self.ctx, "the-week"), "demo")

    def test_an_error_while_it_is_finished(self):
        """Fix check NF1: the user's yes and his note outlive it; the next pass goes on from there, and nothing is there twice."""
        for (module, name), error in zip(self.KILLS, (OSError("in use"), files.Locked("x")) * 2):
            with self.subTest(name):
                self.setUp()
                work = self.root / "projects" / "demo" / "work" / "the-week"
                self.demo()
                self.attached()
                self.killed(approval, "_copy_attachments")
                for _ in range(2):
                    with mock.patch.object(module, name, side_effect=error):
                        self.assertEqual(proposal.finish(self.ctx), [])
                    self.assertEqual(self.status("the-week"), "PROPOSED")
                self.assertEqual(len(proposal.finish(self.ctx)), 1)
                self.assertEqual(self.status("the-week"), "APPROVED")
                for path in (work / "PROPOSAL.md", self.root / "projects" / "demo" / "proposals" / "the-week.md"):
                    self.assertEqual(files.read_text(path).count("on Monday first"), 1)
                entry, = self.decisions_in(app="demo")
                self.assertIn("on Monday first", entry["text"])
                self.assertEqual([p.name for p in work.parent.iterdir()], ["the-week"])
                self.assertEqual([e["name"] for e in files.read_json(work / "attachments" / "index.json", [])], ["a.png"])
                self.assertFalse((self.root / "state" / approval.HALF).exists())
                self.assertEqual(proposal.finish(self.ctx), [])

    def test_one_that_can_never_be_finished_locks_nobody_out(self):
        """Fix check NF1: another proposal can be answered, one that needs the same mark says which holds it up, and an answer
        to the one itself ends it."""
        _, path = self.demo()
        for stem in ("a", "b", "c"):
            files.write_text(path.with_name(f"{stem}.md"), text(line=WEEK, title=stem))
        self.written()
        proposal.note_decisions(self.ctx)
        self.killed(approval, "_entry")
        with mock.patch.object(approval, "_work", side_effect=OSError("in use")):
            self.assertEqual(proposal.finish(self.ctx), [])
            proposal.reject(self.ctx, "a")
            proposal.ask_changes(self.ctx, "b", "smaller")
            with self.assertRaises(ideas.IdeaError) as why:
                proposal.approve(self.ctx, "c")
            self.assertEqual(str(why.exception), approval.HALF_OTHER.format(name="the-week"))
        self.assertEqual([self.status(stem) for stem in ("a", "b", "c", "the-week")],
                         ["REJECTED", "REVISE", "PROPOSED", "PROPOSED"])
        with mock.patch.object(approval, "_into_app", side_effect=OSError("in use")):
            self.assertEqual(proposal.approve(self.ctx, STEM), "piano-practice")            # a new app has a mark of its own
            proposal.reject(self.ctx, "the-week")
        self.assertEqual(proposal.approve(self.ctx, "c"), "demo")
        self.assertEqual(proposal.finish(self.ctx), [])
        self.assertEqual(self.status("the-week"), "REJECTED")

    def test_a_no_while_it_cannot_be_taken_away(self):
        """Fix check NF1: a mark that stayed would approve it after the no, so the no isn't taken until it is gone."""
        self.demo()
        self.killed(approval, "_entry")
        for answer in (lambda: proposal.reject(self.ctx, "the-week"), lambda: proposal.ask_changes(self.ctx, "the-week", "x")):
            with mock.patch.object(approval, "_remove_folder", side_effect=OSError("in use")), \
                    self.assertRaises(ideas.IdeaError) as why:
                answer()
            self.assertEqual(str(why.exception), approval.HALF_LEFT)
            self.assertEqual(self.status("the-week"), "PROPOSED")
        proposal.reject(self.ctx, "the-week")
        self.assertEqual(proposal.finish(self.ctx), [])
        self.assertEqual(self.status("the-week"), "REJECTED")
        self.assertEqual([e for e in self.decisions_in(app="demo") if "approves" in e], [])

    def test_a_no_by_hand_meanwhile(self):
        """Fix check NF1: the status in the file is the user's later word, so his earlier yes isn't carried out."""
        _, path = self.demo()
        self.killed(approval, "_entry")
        self.hand(path, "REJECTED")
        self.upkeep()
        self.assertEqual(self.status("the-week"), "REJECTED")
        self.assertFalse((self.root / "projects" / "demo" / "work" / "the-week").exists())
        self.killed(approval, "_entry")                         # and a yes to a rejected one is finished as any other
        self.assertEqual(len(proposal.finish(self.ctx)), 1)
        self.assertEqual(self.status("the-week"), "APPROVED")

    def test_a_name_in_other_capitals(self):
        """Fix check NF2: Windows finds the same file, so it is the same proposal, and a no to it isn't a yes."""
        for answer, status in ((proposal.reject, "REJECTED"), (lambda ctx, stem: proposal.ask_changes(ctx, stem, "x"), "REVISE"),
                               (proposal.approve, "APPROVED")):
            with self.subTest(status):
                self.setUp()
                self.demo()
                self.killed(approval, "_entry")
                answer(self.ctx, "The-Week")
                self.assertEqual(self.status("the-week"), status)
                work = self.root / "projects" / "demo" / "work" / "the-week"
                self.assertEqual(work.exists(), status == "APPROVED")
                self.assertEqual(len([e for e in self.decisions_in(app="demo")]), 1)
                self.assertNotIn("on Monday first", str(self.decisions_in(app="demo")))
                act, = journal.actions(self.ctx)
                self.assertIn(act.task, (None, {"kind": "revise", "target": "the-week"}, {"kind": "execute", "target": "the-week"}))
                self.assertEqual(proposal.finish(self.ctx), [])
                self.assertEqual(self.status("the-week"), status)
        files.write_text(self.root / "projects" / "demo" / "proposals" / "fix.md", text(line=WEEK, title="a"))
        files.write_text(self.root / "projects" / "other" / "proposals" / "Fix.md", text(line=WEEK, title="b"))
        with self.assertRaises(ideas.IdeaError):                # which of the two isn't known
            proposal.reject(self.ctx, "FIX")
        proposal.reject(self.ctx, "Fix")
        self.assertEqual([self.status("fix"), self.status("Fix")], ["PROPOSED", "REJECTED"])

    def test_by_hand(self):
        """I012: the user's own APPROVED on an app's proposal makes its work."""
        _, path = self.demo()
        self.hand(path, "APPROVED")
        self.upkeep()
        item = files.read_json(self.root / "projects" / "demo" / "work" / "the-week" / "item.json", {})
        self.assertEqual((item["kind"], item["project"], item["app"], item["id"]),
                         ("repo", "demo", "demo", "the-week"))
        self.assertEqual(proposal.finish(self.ctx), [])


class Deciding(Base):
    def test_reject_and_take_it_back(self):
        """E02: a rejection removes the drawings; taking it back brings them and the status back."""
        self.written()
        files.write_bytes(self.root / "ideas" / "wishes" / KEY / "a.png", b"png")
        before = self.tree("ideas")
        proposal.reject(self.ctx, STEM)
        act, = journal.actions(self.ctx)
        self.assertIsNone(act.task)
        journal.take_back(self.ctx, act.id)
        self.assertEqual({k: v for k, v in self.tree("ideas").items() if "/timelines/" not in k}, before)

    def test_asking_for_changes_queues_a_revision(self):
        """I012: the decision's action names the revise run, and no build run exists for what isn't approved."""
        self.written()
        proposal.ask_changes(self.ctx, STEM, "smaller")
        act, = journal.actions(self.ctx)
        self.assertEqual(act.task, {"kind": "revise", "target": STEM})
        self.assertEqual(self.status(), "REVISE")
        self.assertEqual(list((self.root / "projects").iterdir()), [])


class Revising(Base):
    def revise_task(self):
        found = [t for t in proposal.FLOW.tasks(self.ctx, self.ctx.config, NOW) if t.kind == "revise"]
        return found[0] if found else None

    def build(self, task):
        return phases.build_spec(self.ctx, phases.REGISTRY.get("revise"), task, failures=0)

    def settle(self, task):
        return phases.REGISTRY.get("revise").settle(self.ctx, task, RunResult("r", "finished", NOW, NOW + 9))

    def test_what_a_run_may_not_do(self):
        """I012: unchanged or still REVISE is no revision; APPROVED is set back to PROPOSED with the Inbox line."""
        path = self.written()
        proposal.ask_changes(self.ctx, STEM, "smaller")
        task = self.revise_task()
        self.assertEqual((task.phase, task.cost, task.privacy, task.app),
                         ("revise", float(self.ctx.config["costs"]["revise"]), "normal", None))
        self.build(task)
        self.assertEqual(self.settle(task).note, "the run didn't write the proposal")
        files.write_text(path, text(status="REVISE", title="Other", notes=""))
        done = self.settle(task)
        self.assertEqual((done.ok, done.note), (False, "the proposal's status is REVISE, not PROPOSED"))
        self.assertIn("smaller", files.read_text(path))
        files.write_text(path, text(line="another line", status="APPROVED"))
        self.assertFalse(self.settle(task).ok)
        found = ideas.find_proposal(self.ctx, STEM)
        self.assertEqual((found.status, found.inbox_line), ("PROPOSED", PIANO))
        self.upkeep()
        self.assertEqual(self.status(), "PROPOSED")

    def test_a_run_that_ended_before_its_settle(self):
        """I012: the user's REVISE is noted before the run starts, so an APPROVED it leaves is never theirs."""
        path = self.written()
        self.hand(path, "REVISE")                                 # no upkeep has seen it
        self.build(self.revise_task())
        self.hand(path, "APPROVED")
        self.upkeep()
        self.assertEqual(self.status(), "PROPOSED")
        self.assertEqual(list((self.root / "projects").iterdir()), [])
        self.assertEqual([d["to"] for d in ideas.load_decisions(self.ctx)], ["REVISE"])

    def test_tries_and_order(self):
        """Q045: a revision comes before a new proposal; one that used up its tries is left."""
        self.written()
        files.write_text(self.root / "ideas" / "inbox.md", f"## Your ideas\n- {PIANO}\n- A tuner\n")
        proposal.ask_changes(self.ctx, STEM, "smaller")
        tasks = queue.order(proposal.FLOW.tasks(self.ctx, self.ctx.config, NOW))
        self.assertEqual([t.kind for t in tasks], ["revise", "propose"])
        key = phases.REGISTRY.get("revise").tries_key(tasks[0])
        self.assertEqual(key, runs.tries_key("revise", proposal=f"{STEM}.md"))
        for _ in range(self.ctx.config["runs"]["max_attempts"]):
            runs.note_try(self.ctx, key, "count")
        self.assertIsNone(self.revise_task())

    def test_the_notes_are_committed_before_the_run(self):
        """I012: what the user wrote by hand is in the history before a run can touch it."""
        path = self.written(notes="- only by hand")
        support.git("init", "-q", cwd=self.ctx.ideas)
        self.hand(path, "REVISE")
        self.build(self.revise_task())
        shown = support.git("show", f"HEAD:proposals/{STEM}.md", cwd=self.ctx.ideas)
        self.assertIn("- only by hand", shown.stdout)

    def test_a_name_no_lock_can_take(self):
        """I012: a proposal whose file name can't be decided or settled gets no revision run."""
        files.write_text(self.root / "ideas" / "proposals" / "my idea.md", text(line="", status="REVISE"))
        self.assertIsNone(self.revise_task())
        with self.assertRaises(ideas.IdeaError):
            proposal.reject(self.ctx, "my idea")

    def test_a_strict_apps_proposal(self):
        """I012: its revision is a strict run that reads the app's records and copy, never the user's folder."""
        yours, path = self.demo(privacy='"strict"', extra_deny='["Read(*.csv)"]')
        (self.ctx.copies / "demo").mkdir(parents=True)
        proposal.ask_changes(self.ctx, "the-week", "shorter")
        task = self.revise_task()
        self.assertEqual((task.app, task.privacy, task.target), ("demo", "strict", "the-week"))
        spec = self.build(task)
        self.assertEqual(spec.writable[0].lower(), str(path).lower())
        self.assertIn(self.root / "projects" / "demo", spec.add_dirs)
        self.assertIn(self.ctx.copies / "demo", spec.add_dirs)
        self.assertNotIn(yours, spec.add_dirs)
        self.assertTrue(any(r.startswith("Read(") and r.endswith("*.csv)") for r in spec.deny))
        self.assertIn(f"Edit({claude.rule_path(self.ctx.ideas / 'about-me.md')})", spec.deny)


class NamesUsedBefore(Base):
    def test_a_decided_name_is_not_used_again(self):
        """I012: an old decision under a name can never approve a new proposal."""
        path = self.written()
        self.hand(path, "APPROVED")
        proposal.note_decisions(self.ctx)
        path.unlink()
        files.write_json(self.root / "ideas" / "inbox.json", {})
        task, = proposal.FLOW.tasks(self.ctx, self.ctx.config, NOW)
        self.assertEqual(task.data["file"], f"{STEM}-2.md")

    def test_a_deleted_ones_memory_is_dropped(self):
        """I012: a new run's file is unseen, whatever a deleted proposal of that name left behind."""
        path = self.written()
        path.unlink()
        files.write_json(self.root / "ideas" / "inbox.json", {})
        task, = proposal.FLOW.tasks(self.ctx, self.ctx.config, NOW)
        phases.build_spec(self.ctx, phases.REGISTRY.get("propose"), task, failures=0)
        files.write_text(path, text(status="APPROVED"))           # the run ends before its settle
        self.upkeep()
        self.assertEqual(self.status(), "PROPOSED")


class CodeFolder(Base):
    def test_the_copy_is_the_source(self):
        """P035: the app's copy when there is one; a file it tracks though ignored comes too."""
        yours, _ = self.demo()
        copy = self.ctx.copies / "demo"
        copy.mkdir(parents=True)
        (copy / ".gitignore").write_text("*.log\n", encoding="utf-8")
        (copy / "kept.log").write_text("tracked", encoding="utf-8")
        for args in (("init", "-q"), ("add", "-A", "-f"),
                     ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")):
            support.git(*args, cwd=copy)
        proposal.approve(self.ctx, "the-week")
        files.write_text(self.root / "state" / "making" / "left" / "data.csv", "x")
        code = proposal.code_folder(self.ctx, "demo", "the-week")
        self.assertEqual(sorted(p.name for p in code.iterdir()), [".git", ".gitignore", "kept.log"])
        self.assertIn("kept.log", support.git("ls-files", cwd=code).stdout)
        item = files.read_json(code.parent / "item.json", {})
        self.assertEqual(item["base_commit"], support.git("rev-parse", "HEAD", cwd=copy).stdout.strip())
        self.assertEqual(item["baseline"], support.git("rev-parse", "HEAD", cwd=code).stdout.strip())
        self.assertFalse((self.root / "state" / "making").exists())

    def test_covered_files_stay_out_of_it(self):
        """S033: what a project that isn't strict never lets be read isn't in its code folder, nor in any commit of
        it, so runs with commands can start there."""
        yours, _ = self.demo()
        for name in ("notes/private.txt", "vault/a.key", "vault/b.key"):
            files.write_text(yours / name, "mine")
        files.write_text(yours / ".claude_audits" / "config.json", '{"never_read": ["notes/private.txt", "vault"]}')
        for args in (("add", "-A"), ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "y")):
            support.git(*args, cwd=yours)
        proposal.approve(self.ctx, "the-week")
        code = proposal.code_folder(self.ctx, "demo", "the-week")
        self.assertEqual(files.read_json(code.parent / "item.json", {})["left_out"], 3)
        self.assertEqual([p for p in ("notes/private.txt", "vault") if (code / p).exists()], [])
        kept = support.git("log", "--all", "--format=", "--name-only", cwd=code).stdout
        self.assertEqual([w for w in ("private", "vault") if w in kept], [])
        self.assertEqual((yours / "notes" / "private.txt").read_text(), "mine")     # your folder is only read
        with stash.around(self.ctx, self.spec(code.parent)):
            self.assertTrue((code / "main.py").exists())

    def spec(self, folder):
        deny = reads.run_deny(self.ctx, "demo", "the-week", commands=True, folders=[folder])
        return phases.RunSpec(kind="execute", prompt="x", cwd=folder, tools=["Bash"], model="m", effort=None,
                              writable=[], wrap_up_writable=[], wrap_up_message="", deny=deny, shell=True,
                              meta={"app": "demo", "work": "the-week"})

    def test_a_file_in_a_git_folder(self):
        """P035: an archive that would write into the code folder's own git gives nothing, in any spelling Windows takes."""
        for n, name in enumerate((".git/hooks/pre-commit", "sub/.GIT/config", "git~1/config", ".git. /x", ".git::$DATA/x")):
            held = io.BytesIO()
            with tarfile.open(fileobj=held, mode="w:") as tar:
                for part in ("main.py", name):
                    member = tarfile.TarInfo(part)
                    member.size = 1
                    tar.addfile(member, io.BytesIO(b"x"))
            into = self.root / f"into{n}"
            into.mkdir()
            with self.subTest(name), self.assertRaises(ValueError) as why:
                approval._unpack(held.getvalue(), into, "demo")
            self.assertIn(".git folder", str(why.exception))
            self.assertEqual(list(into.iterdir()), [])

    def test_what_stops_it(self):
        """P035: no repository, rules that can't be read, or no such work: ValueError in words, nothing left."""
        yours, _ = self.demo()
        proposal.approve(self.ctx, "the-week")
        work = self.root / "projects" / "demo" / "work" / "the-week"
        with self.assertRaises(ValueError):
            proposal.code_folder(self.ctx, "demo", "nothing")
        files.write_text(work / "rules.json", "{")
        with self.assertRaises(ValueError) as why:
            proposal.code_folder(self.ctx, "demo", "the-week")
        self.assertNotIn("rules.json", str(why.exception))
        (work / "rules.json").unlink()
        files.write_text(self.root / "projects.toml", "[projects.demo\n")
        with self.assertRaises(ValueError):
            proposal.code_folder(self.ctx, "demo", "the-week")
        files.write_text(self.root / "projects.toml", "")
        (self.ctx.copies / "demo").mkdir(parents=True)            # a copy that is no repository
        with self.assertRaises(ValueError) as why:
            proposal.code_folder(self.ctx, "demo", "the-week")
        self.assertIn("demo", str(why.exception))
        self.assertFalse((work / "repo").exists())


class CopiedTimeline(Base):
    def test_the_idea_stays_and_the_copy_is_made_once(self):
        """E01: the app gets the conversation with its numbers; a second copy adds nothing."""
        for n in ("one", "two", "three"):
            timeline.append(self.ctx, {"who": "you", "kind": "message", "text": n}, idea=KEY)
        timeline.remove(self.ctx, {3}, idea=KEY)
        before = self.tree("ideas")
        self.assertEqual(timeline.copy_idea(self.ctx, KEY, "app"), [1, 2])
        self.assertEqual(timeline.copy_idea(self.ctx, KEY, "app"), [1, 2])
        self.assertEqual(self.tree("ideas"), before)
        self.assertEqual(timeline.append(self.ctx, {"who": "you", "kind": "note"}, app="app"), 4)
        self.assertEqual(timeline.copy_idea(self.ctx, "idea-nothing", "other"), [])
        self.assertFalse((self.root / "projects" / "other").exists())


class StrictNamed(Base):
    """A new app whose proposal names a strict app is strict from its first day."""

    def setUp(self):
        super().setUp()
        apps.save_app(self.ctx, {"name": "quiet", "title": "Quiet Lab", "kind": "your_folder", "folder": None})
        files.write_text(self.root / "projects.toml", '[projects.quiet]\nprivacy = "strict"\n')
        self.ctx.projects = apps.read_projects(self.ctx)
        self.app = self.root / "projects" / "piano-practice"

    def record(self):
        return files.read_json(self.app / "app.json", {})

    def test_it_starts_strict(self):
        """E02: its rules say strict and why, app.json keeps the name, and Take it back removes all of it."""
        self.written(notes="- like `Quiet`")
        proposal.approve(self.ctx, STEM, note="yes")
        kept = files.read_json(self.app / "rules.json", {})
        self.assertEqual(kept["rules"], {"privacy": "strict"})
        self.assertEqual(kept["history"], [{"at": self.record()["created"], "rule": "privacy", "from": None,
                                            "to": "strict", "by": "approval"}])
        self.assertEqual((self.record()["strict_from"], "approving" in self.record()), (["quiet"], False))
        self.assertTrue(rules.strict_app(self.ctx, "piano-practice"))
        self.assertTrue(rules.data_rules(self.ctx, "piano-practice")[0])
        entry, = self.decisions_in(app="piano-practice")
        self.assertEqual(entry["text"], 'Approved "Piano Practice". yes\nIt is private like Quiet Lab, because its '
                                        'proposal or conversation names that app; the Strict switch on About changes '
                                        'that.')
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.assertFalse(self.app.exists())

    def test_the_rules_come_first_and_an_old_mark_still_finishes(self):
        """E02: nothing is copied into the app before it is strict; a mark without the names is finished too."""
        self.written(notes="- like `quiet`")
        with mock.patch.object(timeline, "copy_idea", side_effect=OSError("full")), self.assertRaises(OSError):
            proposal.approve(self.ctx, STEM)
        self.assertTrue(rules.strict_app(self.ctx, "piano-practice"))
        self.assertEqual(self.record()["approving"]["strict_from"], ["quiet"])
        self.assertEqual(len(proposal.finish(self.ctx)), 1)
        self.assertEqual(len(files.read_json(self.app / "rules.json", {})["history"]), 1)

        files.write_text(self.root / "ideas" / "inbox.md", "# Inbox\n\n## Your ideas\n\n- Another\n")
        files.write_text(self.root / "ideas" / "proposals" / "other.md", text(line="Another", title="Other"))
        with mock.patch.object(timeline, "copy_idea", side_effect=OSError("full")), self.assertRaises(OSError):
            proposal.approve(self.ctx, "other")
        record = self.root / "projects" / "other" / "app.json"
        old = files.read_json(record, {})
        del old["approving"]["strict_from"]
        files.write_json(record, old)
        self.assertEqual(len(proposal.finish(self.ctx)), 1)
        self.assertNotIn("approving", files.read_json(record, {}))

    def test_named_in_the_idea_and_approved_by_hand(self):
        """I012: the inbox line counts, and so does a hand edit's approval; rules that can't be read count as strict."""
        line = "A timer like `demo`"
        files.write_text(self.root / "ideas" / "inbox.md", f"# Inbox\n\n## Your ideas\n\n- {line}\n")
        apps.save_app(self.ctx, {"name": "demo", "title": "Demo", "kind": "built_here", "folder": None})
        files.write_text(self.root / "projects" / "demo" / "work" / "w1" / "rules.json", "{")
        path = self.root / "ideas" / "proposals" / "timer.md"
        files.write_text(path, text(line=line, title="Timer"))
        ideas.link(self.ctx, line, proposal=path.name)
        proposal.note_decisions(self.ctx)
        self.hand(path, "APPROVED")
        self.upkeep()
        self.assertEqual(files.read_json(self.root / "projects" / "timer" / "app.json", {})["strict_from"], ["demo"])
        self.assertTrue(rules.strict_app(self.ctx, "timer"))

    def test_named_only_in_the_approvals_own_note(self):
        """E02: what the user writes with the yes counts too; nothing else names the app."""
        self.written()
        proposal.approve(self.ctx, STEM, note="Use the data of quiet lab.")
        self.assertEqual(self.record()["strict_from"], ["quiet"])
        self.assertTrue(rules.strict_app(self.ctx, "piano-practice"))

    def test_a_strict_app_known_by_its_rules_alone(self):
        """E02: its app.json is broken or gone, so it is in no list of apps; its name still makes the new app strict."""
        for record in ("{", None):
            with self.subTest(record=record):
                self.setUp()
                folder = self.root / "projects" / "Night-Lab"
                files.write_json(folder / "rules.json", {"rules": {"privacy": "strict"}})
                if record is not None:
                    files.write_text(folder / "app.json", record)
                self.written()
                proposal.approve(self.ctx, STEM, note="Like night-lab, but smaller.")
                self.assertEqual(self.record()["strict_from"], ["Night-Lab"])
                self.assertTrue(rules.strict_app(self.ctx, "piano-practice"))

    def test_nothing_strict_named(self):
        """E02: an app that names none gets no rules and no mark of it; work in an app keeps that app's setting."""
        self.written()
        proposal.approve(self.ctx, STEM)
        self.assertFalse((self.app / "rules.json").exists())
        self.assertNotIn("strict_from", self.record())
        self.assertFalse(rules.strict_app(self.ctx, "piano-practice"))

        _, path = self.demo()
        files.write_text(self.root / "projects.toml",
                         files.read_text(self.root / "projects.toml") + '[projects.quiet]\nprivacy = "strict"\n')
        self.ctx.projects = apps.read_projects(self.ctx)
        files.write_text(path, text(line=WEEK, title="The week", notes="- like `quiet`"))
        proposal.approve(self.ctx, "the-week")
        self.assertFalse((self.root / "projects" / "demo" / "rules.json").exists())
        self.assertFalse(rules.strict_app(self.ctx, "demo"))

    def test_the_apps_rules_file_fails_closed(self):
        """E02: an app's rules.json that can't be read, or says an unknown word, makes it strict; a broken one stops a
        reply."""
        own = self.root / "projects" / "quiet" / "rules.json"
        files.write_text(self.root / "projects.toml", "")
        self.ctx.projects = {}
        self.assertFalse(rules.strict_app(self.ctx, "quiet"))
        for said, strict in (('{"rules": {"privacy": "normal"}}', False), ('{"rules": {"privacy": "strcit"}}', True),
                             ('{"rules": {"privacy": 7}}', True), ("{", True)):
            files.write_text(own, said)
            self.assertEqual(rules.strict_app(self.ctx, "quiet"), strict, said)
        with self.assertRaises(rules.RulesUnreadable):
            rules.reply_reads(self.ctx, "quiet")


class TakenBack(Base):
    """A yes or a no taken back is noted, so it is never the newest word on a proposal that waits."""

    def said(self):
        return [(d["from"], d["to"]) for d in ideas.load_decisions(self.ctx)]

    def test_the_next_propose_run_hears_both(self):
        """I008: approve, then Take it back: both are told, in order."""
        self.written()
        proposal.approve(self.ctx, STEM)
        self.upkeep()
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.upkeep()
        self.upkeep()
        self.assertEqual(self.said(), [("PROPOSED", "APPROVED"), ("APPROVED", "PROPOSED")])
        files.write_text(self.root / "ideas" / "inbox.md", f"# Inbox\n\n## Your ideas\n\n- {PIANO}\n- A tuner\n")
        task, = proposal.FLOW.tasks(self.ctx, self.ctx.config, NOW)
        prompt = phases.build_spec(self.ctx, phases.REGISTRY.get("propose"), task, failures=0).prompt
        first = prompt.index("(Piano Practice): PROPOSED -> APPROVED")
        self.assertLess(first, prompt.index("(Piano Practice): APPROVED -> PROPOSED"))

    def test_a_rejection_taken_back(self):
        """I008: REJECTED back to PROPOSED is an entry too."""
        self.written()
        proposal.reject(self.ctx, STEM)
        self.upkeep()
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.upkeep()
        self.assertEqual(self.said(), [("PROPOSED", "REJECTED"), ("REJECTED", "PROPOSED")])

    def test_the_programs_own_way_back_is_no_entry(self):
        """I008: finish sets a word nobody said back to PROPOSED; that isn't the user's, and nothing is noted."""
        path = self.written()
        self.hand(path, "REVISE")
        self.upkeep()
        self.hand(path, "APPROVED")             # a run's word: it comes after a REVISE
        self.upkeep()
        self.upkeep()
        self.assertEqual((self.status(), self.said()), ("PROPOSED", [("PROPOSED", "REVISE")]))

    def test_a_half_done_approval_is_noted_once(self):
        """I008: while the proposal is in two places, the app's copy counts, pass after pass."""
        self.written()
        with mock.patch.object(ideas, "link", side_effect=OSError("full")):
            with self.assertRaises(OSError):
                proposal.approve(self.ctx, STEM)
            for _ in range(3):
                self.upkeep()
        self.assertTrue((self.root / "ideas" / "proposals" / f"{STEM}.md").exists())
        self.upkeep()
        self.assertEqual(self.said(), [("PROPOSED", "APPROVED")])


class WhatElseGoesIn(Base):
    """Step 39, item 5: what else goes into a new app is searched for a strict app's name too."""

    def setUp(self):
        super().setUp()
        apps.save_app(self.ctx, {"name": "quiet", "title": "Quiet Lab", "kind": "your_folder", "folder": None})
        files.write_text(self.root / "projects.toml", '[projects.quiet]\nprivacy = "strict"\n')
        self.ctx.projects = apps.read_projects(self.ctx)
        self.app = self.root / "projects" / "piano-practice"

    def strict_from(self):
        record = files.read_json(self.app / "app.json", {})
        self.assertNotIn("approving", record)
        self.assertEqual(rules.strict_app(self.ctx, "piano-practice"), bool(record.get("strict_from")))
        return record.get("strict_from", [])

    def test_the_answers_and_points(self):
        """X024: a strict app named only in an answer of the user's, with a line break before it."""
        self.written()
        point = {"id": "p1", "kind": "look", "text": "How?", "options": [], "state": "settled", "visual": False,
                 "pretend": None, "answer": {"text": "as\nquiet does"}, "source": "said"}
        files.write_json(self.root / "ideas" / "wishes" / f"{KEY}.json",
                         {"line": PIANO, "guesses": [], "points": [point], "suggestions": [], "skipped": False,
                          "at": NOW, "lined_up": True})
        proposal.approve(self.ctx, STEM)
        self.assertEqual(self.strict_from(), ["quiet"])

    def test_a_wishes_file_that_cannot_be_read(self):
        """X024: its text is searched as it is."""
        self.written()
        files.write_text(self.root / "ideas" / "wishes" / f"{KEY}.json", "{ like quiet")
        proposal.approve(self.ctx, STEM)
        self.assertEqual(self.strict_from(), ["quiet"])

    def test_the_name_of_an_attached_file(self):
        """X024: in the proposal's own folder of attachments, or in a folder inside it."""
        self.written()
        files.write_bytes(self.root / "ideas" / "attachments" / STEM / "from" / "Quiet-Lab notes.txt", b"x")
        proposal.approve(self.ctx, STEM)
        self.assertEqual(self.strict_from(), ["quiet"])

    def test_what_the_list_of_attached_files_says(self):
        """X024: the user's note on a file and where it came from; a list that can't be read is searched as it is."""
        clean = {"name": "a.png", "kind": "file", "note": "mine", "source": "D:\\pictures"}
        for what, text in (("a note", json.dumps([{**clean, "note": "from Quiet Lab"}])),
                           ("a source", json.dumps([{**clean, "source": "D:\\quiet\\a.png"}])),
                           ("a broken list", '[{"note": "from Quiet Lab"'), ("nothing", json.dumps([clean]))):
            with self.subTest(what):
                self.setUp()
                self.written()
                files.write_text(self.root / "ideas" / "attachments" / KEY / "index.json", text)
                files.write_bytes(self.root / "ideas" / "attachments" / KEY / "a.png", b"x")
                proposal.approve(self.ctx, STEM)
                self.assertEqual(self.strict_from(), [] if what == "nothing" else ["quiet"])

    def test_a_message_written_between_the_start_and_the_copy(self):
        """X024: the app's own conversation is searched once more, and the app is strict there and then."""
        self.written()
        real = timeline.copy_idea

        def copy(ctx, key, app):
            timeline.append(ctx, {"who": "you", "kind": "message", "text": "like Quiet Lab please"}, idea=key)
            return real(ctx, key, app)

        with mock.patch.object(timeline, "copy_idea", copy):
            proposal.approve(self.ctx, STEM)
        self.assertEqual(self.strict_from(), ["quiet"])
        self.assertEqual(files.read_json(self.app / "rules.json", {})["rules"], {"privacy": "strict"})
        entry = next(e for e in timeline.read(self.ctx, app="piano-practice") if e["kind"] == "decision")
        self.assertIn("private like Quiet Lab", entry["text"])

    def test_a_late_message_survives_a_crash_in_the_copy(self):
        """X024: the mark is completed before the rest, so the next pass keeps the app strict."""
        self.written()
        real = timeline.copy_idea

        def copy(ctx, key, app):
            timeline.append(ctx, {"who": "you", "kind": "message", "text": "like quiet"}, idea=key)
            return real(ctx, key, app)

        with mock.patch.object(timeline, "copy_idea", copy), \
                mock.patch.object(timeline, "append", wraps=timeline.append), \
                mock.patch.object(approval, "_entry", side_effect=OSError("full")), self.assertRaises(OSError):
            proposal.approve(self.ctx, STEM)
        record = files.read_json(self.app / "app.json", {})
        self.assertEqual((record["strict_from"], record["approving"]["strict_from"]), (["quiet"], ["quiet"]))
        self.assertTrue(rules.strict_app(self.ctx, "piano-practice"))

    def test_the_start_already_searches_the_files(self):
        """X024: strict from the first write, before anything is copied into the app."""
        self.written()
        files.write_bytes(self.root / "ideas" / "attachments" / STEM / "quiet.txt", b"x")
        with mock.patch.object(timeline, "copy_idea", side_effect=OSError("full")), self.assertRaises(OSError):
            proposal.approve(self.ctx, STEM)
        self.assertEqual(files.read_json(self.app / "app.json", {})["approving"]["strict_from"], ["quiet"])

    def test_the_new_apps_own_name_is_not_one(self):
        """X024: a new app that is strict already isn't private like itself."""
        self.written(notes="- like quiet")
        real = timeline.copy_idea

        def copy(ctx, key, app):
            timeline.append(ctx, {"who": "you", "kind": "message", "text": "Piano Practice, please"}, idea=key)
            return real(ctx, key, app)

        with mock.patch.object(timeline, "copy_idea", copy):
            proposal.approve(self.ctx, STEM)
        self.assertEqual(self.strict_from(), ["quiet"])


class NamedInAnyForm(Base):
    """For a new app's approval, a strict app is known by its name or title however it is written."""

    def strict(self, name, title):
        apps.save_app(self.ctx, {"name": name, "title": title, "kind": "your_folder", "folder": None})
        files.write_text(self.root / "projects.toml", f'[projects.{name}]\nprivacy = "strict"\n')
        self.ctx.projects = apps.read_projects(self.ctx)

    def approved(self):
        """The names the new app keeps as `strict_from` ([] when it starts normal)."""
        name = proposal.approve(self.ctx, STEM)
        found = files.read_json(self.root / "projects" / name / "app.json", {}).get("strict_from", [])
        self.assertEqual(rules.strict_app(self.ctx, name), bool(found))
        return found

    def test_without_backticks(self):
        """E02: the name in plain words, any case."""
        self.strict("quiet", "Night Lab")
        self.written(notes="- like QUIET, but smaller")
        self.assertEqual(self.approved(), ["quiet"])

    def test_a_hyphen_for_an_underscore(self):
        """E02: `_`, `-` and a space count as the same, in the name and in what is read."""
        self.strict("sensor_rig", "Rig")
        self.written(notes="- reads what the Sensor-Rig writes")
        self.assertEqual(self.approved(), ["sensor_rig"])

    def test_its_title(self):
        """E02: the title counts as the name does."""
        self.strict("nl", "Night Lab")
        self.written(notes="- for the night_lab")
        self.assertEqual(self.approved(), ["nl"])

    def test_only_in_the_conversation(self):
        """E02: the idea's conversation is copied into the new app, so a reply that names one counts."""
        self.strict("quiet", "Night Lab")
        self.written()
        timeline.append(self.ctx, {"who": "claude", "kind": "reply", "text": "As quiet does it."}, idea=KEY)
        self.assertEqual(self.approved(), ["quiet"])

    def test_a_longer_word_does_not_count(self):
        """E02: "labels" and "collab" are not the app lab."""
        self.strict("lab", "Lab")
        self.written(notes="- labels, a collab, lab2 and the Labrador")
        timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "Availability labels"}, idea=KEY)
        self.assertEqual(self.approved(), [])


class BrokenProjects(Base):
    """While projects.toml can't be read, which apps are private isn't known."""

    def break_it(self):
        files.write_text(self.root / "projects.toml", "[projects.quiet\n")

    def test_no_new_app_is_approved(self):
        """E02: refused in words, and nothing is written."""
        self.written()
        files.write_bytes(self.root / "ideas" / "wishes" / KEY / "a.png", b"png")
        self.break_it()
        before = self.tree("ideas", "projects")
        with self.assertRaises(ideas.IdeaError) as why:
            proposal.approve(self.ctx, STEM)
        self.assertIn("projects.toml has a mistake", str(why.exception))
        self.assertIn("can't tell which apps are private", str(why.exception))
        self.assertEqual(self.tree("ideas", "projects"), before)
        self.assertEqual(journal.actions(self.ctx), [])

    def test_a_hand_edit_waits(self):
        """I012: the user's APPROVED stays as it is, and is carried out once the file is right."""
        path = self.written()
        self.hand(path, "APPROVED")
        self.break_it()
        self.upkeep()
        self.upkeep()
        self.assertEqual(self.status(), "APPROVED")
        self.assertEqual(list((self.root / "projects").iterdir()), [])
        files.write_text(self.root / "projects.toml", "")
        self.upkeep()
        self.assertEqual(ideas.find_proposal(self.ctx, STEM).app, "piano-practice")

    def test_a_marked_approval_goes_on(self):
        """E02: the mark has all it needs, the strict names too."""
        apps.save_app(self.ctx, {"name": "quiet", "title": "Quiet Lab", "kind": "your_folder", "folder": None})
        files.write_text(self.root / "projects.toml", '[projects.quiet]\nprivacy = "strict"\n')
        self.written(notes="- like quiet")
        with mock.patch.object(timeline, "copy_idea", side_effect=OSError("full")), self.assertRaises(OSError):
            proposal.approve(self.ctx, STEM)
        self.break_it()
        self.assertEqual(len(proposal.finish(self.ctx)), 1)
        record = files.read_json(self.root / "projects" / "piano-practice" / "app.json", {})
        self.assertEqual((record["strict_from"], "approving" in record), (["quiet"], False))

    def test_an_apps_proposal_is_approved_as_before(self):
        """E02: work in an app that is there names no new app, so nothing waits."""
        self.demo()
        self.break_it()
        self.assertEqual(proposal.approve(self.ctx, "the-week"), "demo")


if __name__ == "__main__":
    unittest.main()
