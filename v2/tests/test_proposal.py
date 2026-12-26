"""flows\\proposal.py and flows\\pictures.py (step 35): v1's cases for the proposal pins, and what v2 adds. No run starts:
the tests write what a run would have written, and settle it."""
import support  # noqa: F401

import json
import unittest
from dataclasses import replace
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import claude, phases
from thinkerer.engine.decide import Task
from thinkerer.engine.phases import RunResult
from thinkerer.flows import approval, needs, pictures, proposal, registry, rules, wishes
from thinkerer.store import apps, files, ideas, journal, runs, timeline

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
        self.ctx.config["wishes"]["guesses"] = 0        # step 109: an idea waits for its guesses before its proposal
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


    def test_a_name_windows_keeps_for_a_device(self):
        """I009: no file can be called con.md, so such an idea gets a number and can be written up."""
        for word in ("Con", "nul", "COM1", "Lpt9"):
            with self.subTest(word):
                self.inbox(f"{word}: a conference planner")
                task, = self.tasks()
                self.assertEqual(task.data["file"], f"{word.lower()}-2.md")
                self.assertIn(task.data["file"], self.spec(task).prompt)

    def test_an_audit_setup_is_not_revised_here(self):
        """Q045: an audit setup the user sent back is the audits'."""
        self.inbox()
        path = self.root / "ideas" / "proposals" / "a.md"
        files.write_text(path, text("x", status="REVISE", extra="Kind: audit setup"))
        self.assertEqual(self.tasks(), [])
        files.write_text(path, text("x", status="REVISE"))
        self.assertEqual([t.kind for t in self.tasks()], ["revise"])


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


    def quiet_lab(self):
        self.app("quiet_lab", privacy="strict")
        apps.save_app(self.ctx, {"name": "quiet_lab", "title": "Night Watch", "kind": "your_folder"})

    def test_a_decision_that_names_a_strict_app(self):
        """I009: by name or title, in any form, in any of its words, whether it is about a new app or an app."""
        self.quiet_lab()
        self.decide("open-one")
        folder = self.root / "ideas" / "proposals"
        for name, words in (("by-title", "Like the night  WATCH."), ("by-name", "It reads quiet-lab's list.")):
            self.decide(name)
            files.write_text(folder / f"{name}.md", text("x", status="REJECTED", title="Plain") + words)
        self.decide("in-demo", app="demo")
        files.write_text(self.root / "projects" / "demo" / "proposals" / "in-demo.md",
                         text("x", status="REJECTED") + "For Night Watch too.")
        self.decide("quiet-lab-helper")
        block, clause = proposal._decisions_block(self.ctx)
        self.assertIn("open-one.md", block)
        self.assertTrue(clause)
        for name in ("by-title", "by-name", "in-demo", "helper"):
            self.assertNotIn(name, block)
        files.write_text(self.root / "ideas" / "learned.md", "- by-title.md and open-one.md: no\n")
        proposal._mark_learned(self.ctx)
        self.assertEqual({n for n, learned in self.learned().items() if learned}, {"open-one.md"})

    def test_a_decision_whose_title_was_changed_since(self):
        """I009: the title it had when the user decided goes into the prompt, so it counts too."""
        self.quiet_lab()
        self.decide("zeta")
        path = self.root / "ideas" / "proposals" / "zeta.md"
        self.assertIn("(Zeta)", proposal._decisions_block(self.ctx)[0])
        decisions = ideas.load_decisions(self.ctx)
        files.write_json(self.ctx.state / "decisions.json", [{**decisions[0], "title": "Like Night Watch"}])
        self.assertNotIn("night", path.read_text(encoding="utf-8").lower())
        self.assertEqual(proposal._decisions_block(self.ctx), ("", ""))

    def test_a_decision_on_a_proposal_with_a_strict_apps_file(self):
        """I009: the file is what the proposal was built on, so the notes on it aren't learned from."""
        self.quiet_lab()
        self.decide("zeta")
        files.write_json(self.root / "ideas" / "attachments" / "zeta" / "index.json",
                         [{"name": "a.png", "kind": "file", "note": "from Night Watch"}])
        self.assertEqual(proposal._decisions_block(self.ctx), ("", ""))

    def test_a_strict_ideas_run_is_not_asked_for_decisions(self):
        """M1: it reads a strict app's records, and learned.md goes to every run; the next ordinary run is asked."""
        with mock.patch.object(proposal, "_pending", return_value=[
                ({"proposal": "a.md", "title": "A", "from": "PROPOSED", "to": "APPROVED", "at": NOW},
                 ideas.parse_proposal("a.md", text(PIANO)), text(PIANO))]):
            for privacy, told in (("strict", False), ("normal", True)):
                task = Task("propose", PIANO, 1.0, privacy=privacy)
                block, clause = proposal._decisions_block(self.ctx, task)
                self.assertEqual(("a.md" in block, "learned.md" in clause), (told, told), privacy)
            task, = [t for t in self.tasks() if t.kind == "propose"]
            for privacy, told in (("strict", False), ("normal", True)):
                asked = proposal._prompt(self.ctx, replace(task, privacy=privacy))
                self.assertEqual("record the user's recent decisions" in asked, told, privacy)

    def test_a_decision_whose_proposal_is_gone(self):
        """I009: nothing says whose it was, so no run is asked to record it, this one or a later one."""
        self.decide("secret-export", app="quiet", strict=True)
        (self.root / "projects" / "quiet" / "proposals" / "secret-export.md").unlink()
        self.decide("mine")
        (self.root / "ideas" / "proposals" / "mine.md").unlink()
        for line in (PIANO, TUNER):
            task = next(t for t in self.tasks() if t.data["line"] == line)
            prompt = self.spec(task).prompt.lower()
            for word in ("secret-export", "mine.md", "append to `learned.md`"):
                self.assertNotIn(word, prompt)
            self.written(task)
            self.assertTrue(self.settle(task).ok)
        self.assertFalse((self.root / "ideas" / "learned.md").exists())

    def test_decisions_wait_while_the_strict_apps_are_unknown(self):
        """I009: with projects.toml broken none is recorded or marked; once it is right again they are."""
        self.decide("zeta")
        files.write_text(self.root / "ideas" / "learned.md", "- zeta.md: too big\n")
        files.write_text(self.root / "projects.toml", "[projects")
        self.assertEqual(proposal._decisions_block(self.ctx), ("", ""))
        proposal._mark_learned(self.ctx)
        self.assertEqual(self.learned(), {"zeta.md": False})
        files.write_text(self.root / "projects.toml", "")
        self.assertIn("zeta.md", proposal._decisions_block(self.ctx)[0])

    def test_a_longer_name_is_another_file(self):
        """I009: `zeta.md-old` in learned.md doesn't say that zeta.md was learned."""
        self.decide("zeta")
        files.write_text(self.root / "ideas" / "learned.md", "- zeta.md-old: x\n")
        proposal._mark_learned(self.ctx)
        self.assertEqual(self.learned(), {"zeta.md": False})


class Settling(Base):
    def test_a_link_made_while_a_button_ends_is_not_taken_back(self):
        """E33: what a run's settle and the upkeep write can't get into the copy an action of the user's compares."""
        for how in ("settle", "upkeep"):
            with self.subTest(how):
                (self.root / "ideas" / "inbox.json").unlink(missing_ok=True)
                self.inbox(TUNER, PIANO)
                files.write_text(self.root / "ideas" / "proposals" / "piano.md", text(PIANO, title=f"Piano {how}"))
                self.assertEqual(proposal.link_found(self.ctx), 1)
                task, = self.tasks()
                self.written(task, title="Tuner")
                other = (lambda: self.settle(task).ok) if how == "settle" else (lambda: proposal.link_found(self.ctx))
                self.assertTrue(support.as_an_action_ends(lambda: proposal.approve(self.ctx, "piano"), other))
                with self.assertRaisesRegex(journal.JournalError, "inbox.json"):
                    journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
                self.assertIn(TUNER, ideas.links(self.ctx))
                (self.root / "ideas" / "proposals" / task.data["file"]).unlink()

    def test_a_settle_that_cannot_have_the_lock_loses_nothing(self):
        """E33: the record says so, and the next upkeep links the proposal the run wrote."""
        task, = self.tasks()
        self.written(task)
        with support.journal_held(self.ctx):
            got = self.settle(task)
            self.assertEqual((got.ok, got.note), (False, registry.BUSY))
            self.assertEqual(proposal.link_found(self.ctx), 0)
        self.assertEqual(ideas.links(self.ctx), {})
        self.assertEqual(self.tasks()[0].data["line"], TUNER)           # it isn't written up again
        self.assertEqual(proposal.link_found(self.ctx), 1)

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


class OnlyTheUserDecides(Base):
    def decisions(self):
        return [(d["from"], d["to"]) for d in ideas.load_decisions(self.ctx)]

    def upkeep(self):
        for fn in registry.hooks().upkeep:
            fn(self.ctx)

    def test_a_status_a_lost_run_wrote_is_not_the_users(self):
        """I008: the upkeep links what a run left, sets it to PROPOSED first, and records no decision."""
        for status in ("APPROVED", "REJECTED", ""):
            with self.subTest(status):
                path = self.root / "ideas" / "proposals" / "a.md"
                files.write_bytes(path, text(PIANO, status=status).replace("\n", "\r\n").encode("utf-8"))
                for name in (self.ctx.state / "proposals.json", self.root / "ideas" / "inbox.json"):
                    name.unlink(missing_ok=True)
                self.upkeep()
                self.assertIn(b"Status: PROPOSED\r\n", path.read_bytes())
                self.assertEqual(ideas.load_seen(self.ctx)["a.md"]["status"], "PROPOSED")
                self.assertIn(PIANO, ideas.links(self.ctx))
                self.assertEqual(self.decisions(), [])

    def test_a_settled_run_that_wrote_a_status(self):
        """I008: it fails with v1's note and no link; after one upkeep the proposal waits for the user, undecided."""
        task, = self.tasks()
        path = self.written(task, status="APPROVED")
        files.write_text(path, text(TUNER, status="APPROVED"))
        got = self.settle(task)
        self.assertEqual((got.ok, got.note), (False, "the proposal's status is APPROVED, not PROPOSED"))
        self.assertEqual(ideas.links(self.ctx), {})
        self.assertEqual(ideas.load_seen(self.ctx)[path.name]["status"], "PROPOSED")
        self.upkeep()
        self.assertEqual(ideas.links(self.ctx)[PIANO]["proposal"], path.name)
        self.assertEqual(ideas.find_proposal(self.ctx, path.stem).status, "PROPOSED")
        thing, = proposal.FLOW.things(self.ctx)
        self.assertEqual(proposal.FLOW.stage(self.ctx, thing).waits_for, "user")
        self.assertEqual(self.decisions(), [])

    def test_an_answer_is_never_overwritten(self):
        """I008: with inbox.json gone, a proposal that was seen is linked as it is, and nothing is decided twice."""
        folder = self.root / "ideas" / "proposals"
        for name, line in (("a.md", PIANO), ("b.md", TUNER)):
            files.write_text(folder / name, text(line))
        self.upkeep()
        files.write_text(folder / "a.md", text(PIANO, status="APPROVED"))
        files.write_text(folder / "b.md", text(TUNER, status="REJECTED"))
        self.upkeep()
        (self.root / "ideas" / "inbox.json").unlink()
        self.upkeep()
        # by name: since step 36 the approved one has moved into its app, and apps' proposals are listed last
        self.assertEqual({p.name: p.status for p in ideas.load_proposals(self.ctx)},
                         {"a.md": "APPROVED", "b.md": "REJECTED"})
        self.assertEqual(set(ideas.links(self.ctx)), {PIANO, TUNER})
        self.assertEqual(self.decisions(), [("PROPOSED", "APPROVED"), ("PROPOSED", "REJECTED")])

    def test_an_answer_before_the_next_pass(self):
        """I008: a settled proposal is seen as PROPOSED at once, so the answer counts."""
        task, = self.tasks()
        path = self.written(task)
        self.assertTrue(self.settle(task).ok)
        files.write_text(path, text(PIANO, status="APPROVED"))
        self.upkeep()
        self.assertEqual(self.decisions(), [("PROPOSED", "APPROVED")])
        self.assertEqual(ideas.find_proposal(self.ctx, "a-piano-practice-app").status, "APPROVED")

    def test_which_changes_are_decisions(self):
        """I008: from PROPOSED, REJECTED or APPROVED; not a first sight, not from REVISE: that is asked again."""
        path = self.root / "ideas" / "proposals" / "a.md"
        for status, expected in (("APPROVED", 0), ("REJECTED", 1), ("APPROVED", 2), ("REVISE", 3),
                                 ("REJECTED", 3), ("APPROVED", 4)):
            files.write_text(path, text("x", status=status))
            proposal.note_decisions(self.ctx)
            self.assertEqual(len(self.decisions()), expected, status)
            self.assertEqual(ideas.load_seen(self.ctx)["a.md"]["status"], "PROPOSED" if expected == 3
                             and status == "REJECTED" else status)

    def sent_back(self):
        """A waiting proposal the user sent back with the button, and its revision's run started."""
        path = self.root / "ideas" / "proposals" / "a.md"
        files.write_text(path, text(PIANO))
        self.upkeep()
        proposal.ask_changes(self.ctx, "a", "make it simpler")
        task = next(t for t in self.tasks() if t.kind == "revise")
        phases.build_spec(self.ctx, phases.REGISTRY.get("revise"), task, failures=0)
        self.assertEqual(ideas.load_seen(self.ctx)["a.md"]["status"], "REVISE")
        return path

    def test_a_word_a_dead_revision_left_is_not_the_users(self):
        """I008: whatever the run wrote over REVISE before it died, the user is asked again and nothing is decided."""
        support.git("init", "-q", cwd=self.root / "ideas")
        for status in ("REJECTED", "APPROVED", "DONE", ""):
            with self.subTest(status):
                for path in (*self.ctx.state.glob("*.json"), self.root / "ideas" / "inbox.json"):
                    path.unlink(missing_ok=True)
                path = self.sent_back()
                files.write_text(path, text(PIANO, status=status))
                self.upkeep()
                self.assertEqual(ideas.find_proposal(self.ctx, "a").status, "PROPOSED")
                thing, = proposal.FLOW.things(self.ctx)
                self.assertEqual(proposal.FLOW.stage(self.ctx, thing).waits_for, "user")
                self.assertEqual(self.decisions(), [("PROPOSED", "REVISE")])
                self.assertEqual(apps.apps(self.ctx, sync=False), [])
                self.assertEqual(support.git("status", "--porcelain", "--", "proposals", cwd=self.root / "ideas").stdout, "")

    def test_a_word_that_could_not_be_set_back_yet(self):
        """I008: while the journal is held the proposal stays as it is, and the next pass sets it back."""
        path = self.sent_back()
        files.write_text(path, text(PIANO, status="REJECTED"))
        with support.journal_held(self.ctx):
            proposal.note_decisions(self.ctx)
        self.assertEqual(ideas.load_seen(self.ctx)["a.md"]["status"], "REVISE")
        proposal.note_decisions(self.ctx)
        self.assertEqual(ideas.find_proposal(self.ctx, "a").status, "PROPOSED")

    def test_a_button_after_a_revise_that_was_taken_back(self):
        """I008: the last pass saw REVISE, but a button wrote what stands there now, so it is the user's."""
        self.sent_back()
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        proposal.reject(self.ctx, "a", note="no")
        self.upkeep()
        self.assertEqual(ideas.find_proposal(self.ctx, "a").status, "REJECTED")
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        seen = ideas.load_seen(self.ctx)
        ideas.save_seen(self.ctx, {**seen, "a.md": {"status": "REVISE", "since": NOW}})
        name = proposal.approve(self.ctx, "a")
        self.upkeep()
        found = ideas.find_proposal(self.ctx, "a")
        self.assertEqual((found.app, found.status), (name, "APPROVED"))

    def later(self):
        """The clock goes on: from here on it is an hour later each time this is called."""
        at = self.ctx.clock() + 3600
        self.ctx.clock = lambda: at

    def in_demo(self, status="PROPOSED"):
        """A waiting proposal about the app demo, seen by a pass."""
        if not (self.root / "projects" / "demo").exists():
            self.app("demo")
        path = self.root / "projects" / "demo" / "proposals" / "a.md"
        files.write_text(path, text("x", status="PROPOSED"))
        proposal.note_decisions(self.ctx)
        if status != "PROPOSED":
            files.write_text(path, text("x", status=status))
            proposal.note_decisions(self.ctx)
        return path

    def revise(self):
        """The revision of a.md begins."""
        task, = [t for t in self.tasks() if t.kind == "revise"]
        phases.build_spec(self.ctx, phases.REGISTRY.get("revise"), task, failures=0)
        return task

    def test_a_power_cut_in_an_approval_after_a_revise(self):
        """I008, I012: the last pass saw REVISE, which was taken back, or whose run died with its work done. The approval
        after it counts wherever the power went: at its mark, or with no mark and no action left. It is finished once."""
        class Kill(BaseException):
            pass

        for app, module, name in (("demo", approval, "_drop_sources"), ("demo", journal, "_record_after"),
                                  (None, journal, "_record_after"), (None, journal, "_write")):
            for ran in (False, True):
                with self.subTest(app=app, at=name, ran=ran):
                    self.setUp()
                    path = self.in_demo() if app else self.root / "ideas" / "proposals" / "a.md"
                    files.write_text(path, text("x"))
                    proposal.note_decisions(self.ctx)
                    proposal.ask_changes(self.ctx, "a", "make it simpler")
                    proposal.note_decisions(self.ctx)
                    self.later()
                    if ran:
                        self.revise()
                        self.later()
                        files.write_text(path, text("x", title="Simpler"))
                    else:
                        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
                    with mock.patch.object(module, name, side_effect=Kill), self.assertRaises(Kill):
                        proposal.approve(self.ctx, "a", note="on Monday first")
                    self.later()
                    for _ in range(2):
                        proposal.FLOW.finish_approvals(self.ctx)
                        self.upkeep()
                    found, = ideas.load_proposals(self.ctx)
                    self.assertEqual((found.status, found.app is not None), ("APPROVED", True))
                    folder = self.root / "projects" / found.app
                    for file in (folder / "proposals" / "a.md", folder / "work" / "a" / "PROPOSAL.md"):
                        self.assertEqual(files.read_text(file).count("on Monday first"), 1)
                    self.assertTrue((folder / "work" / "a" / "item.json").exists())
                    self.assertEqual(sum(e.get("approves") == "a" for e in timeline.read(self.ctx, app=found.app)), 1)
                    self.assertFalse((self.ctx.state / approval.HALF).exists())

    def test_a_dead_revision_cannot_put_an_old_answer_back(self):
        """I008: the user's own answer, their REVISE typed over it, and a run that writes the old text again, byte for byte:
        neither the old button's action nor the work it made says that it is theirs."""
        for button, word in ((proposal.approve, "APPROVED"), (proposal.reject, "REJECTED")):
            for journal_kept, seen in ((True, True), (False, True), (True, False)):
                with self.subTest(word, journal_kept=journal_kept, seen=seen):
                    self.setUp()
                    path = self.in_demo("PROPOSED" if seen else "REVISE")
                    self.later()
                    files.write_text(path, text("x"))
                    button(self.ctx, "a")
                    if seen:                                    # else the last pass saw the REVISE before it
                        proposal.note_decisions(self.ctx)
                    old = path.read_bytes()
                    self.assertIn(word.encode(), old)
                    self.later()
                    files.write_bytes(path, old.replace(word.encode(), b"REVISE"))
                    if not journal_kept:
                        for act in journal.actions(self.ctx):
                            journal._rmtree(self.ctx.state / "actions" / act.id)
                    self.revise()
                    files.write_bytes(path, old)
                    self.upkeep()
                    self.assertEqual(ideas.find_proposal(self.ctx, "a").status, "PROPOSED")

    def test_the_marks_of_other_approvals(self):
        """I008: only a mark that names this very proposal says that its APPROVED is an approval's, in any case."""
        self.app("demo")
        record = self.root / "projects" / "demo" / "app.json"
        for theirs, half, status in (("other", None, "PROPOSED"), (None, ("demo", "other"), "PROPOSED"),
                                     (None, ("other", "a"), "PROPOSED"), ("A", None, "APPROVED"),
                                     (None, ("Demo", "A"), "APPROVED")):
            with self.subTest(theirs=theirs, half=half):
                self.in_demo("REVISE")
                data = files.read_json(record, {})
                files.write_json(record, {**data, "approving": {"proposal": theirs} if theirs else None})
                if half:
                    files.write_json(self.ctx.state / approval.HALF, {"app": half[0], "stem": half[1]})
                path = self.root / "projects" / "demo" / "proposals" / "a.md"
                files.write_text(path, text("x", status="APPROVED"))
                proposal.note_decisions(self.ctx)
                self.assertEqual(ideas.find_proposal(self.ctx, "a").status, status)
                (self.ctx.state / approval.HALF).unlink(missing_ok=True)

    def test_no_revision_while_the_mark_of_an_approval_names_it(self):
        """I008: such a mark says whose an APPROVED is, so no run may have the file while it is there."""
        self.inbox()
        self.in_demo("REVISE")
        self.assertEqual([t.kind for t in self.tasks()], ["revise"])
        files.write_json(self.ctx.state / approval.HALF, {"app": "demo", "stem": "a"})
        self.assertEqual(self.tasks(), [])

    def test_a_revision_that_was_taken_back_since_it_was_planned(self):
        """I008: it doesn't begin. What it wrote over a waiting proposal would pass for the user's answer."""
        self.in_demo()
        proposal.ask_changes(self.ctx, "a", "make it simpler")
        task, = [t for t in self.tasks() if t.kind == "revise"]
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        with self.assertRaises(ValueError) as why:
            phases.build_spec(self.ctx, phases.REGISTRY.get("revise"), task, failures=0)
        self.assertEqual(str(why.exception), proposal.CHANGED)
        self.assertNotIn(proposal.RUN, ideas.load_seen(self.ctx)["a.md"])

    def test_an_action_that_is_no_answer(self):
        """I008: only the user's approve or reject says that a word is theirs, not any action that left the file so."""
        path = self.in_demo("REVISE")
        self.later()
        with journal.action(self.ctx, "changes", "x", [path]):
            files.write_text(path, text("x", status="REJECTED"))
        proposal.note_decisions(self.ctx)
        self.assertEqual(ideas.find_proposal(self.ctx, "a").status, "PROPOSED")

    def test_an_audit_setup_keeps_its_word(self):
        """Q045: an audit setup is the audits', so its answer after a REVISE stays; but a revision's run can't make its own
        proposal into one, to have its word stay."""
        setup = text("x", status="APPROVED", extra="Kind: audit setup\n")
        for ran, status in ((False, "APPROVED"), (True, "PROPOSED")):
            with self.subTest(ran=ran):
                path = self.in_demo("REVISE")
                if ran:
                    self.revise()
                    proposal.note_decisions(self.ctx)           # another pass, the run's record still going
                files.write_text(path, setup)
                proposal.note_decisions(self.ctx)
                self.assertEqual(ideas.find_proposal(self.ctx, "a").status, status)

    def test_an_answer_given_before_the_runs_end_was_seen(self):
        """I008: the page shows a proposal as soon as its file is there. An answer given then is the user's, whether the
        run is settled after it or died."""
        self.app("demo")
        self.inbox("Sharper (project `demo`)")
        for died in (False, True):
            for button, word in ((proposal.approve, "APPROVED"), (proposal.reject, "REJECTED")):
                with self.subTest(word, died=died):
                    for path in (*self.ctx.state.glob("*.json"), self.root / "ideas" / "inbox.json"):
                        path.unlink(missing_ok=True)
                    journal._rmtree(self.root / "projects" / "demo" / "work")
                    journal._rmtree(self.root / "projects" / "demo" / "proposals")
                    task, = self.tasks()
                    self.spec(task)
                    path = self.written(task, app="demo")
                    button(self.ctx, path.stem, note="so be it")
                    if not died:
                        self.assertTrue(self.settle(task).ok)
                    self.upkeep()
                    self.assertEqual(ideas.find_proposal(self.ctx, path.stem).status, word)
                    self.assertEqual(self.decisions(), [("PROPOSED", word)])
                    self.assertEqual(ideas.links(self.ctx)[task.data["line"]]["proposal"], path.name)

    def test_an_answer_given_while_a_revision_ends(self):
        """I008: the same for a revision that is settled after it."""
        for button, word in ((proposal.approve, "APPROVED"), (proposal.reject, "REJECTED")):
            with self.subTest(word):
                self.setUp()
                path = self.in_demo()
                proposal.ask_changes(self.ctx, "a", "make it simpler")
                task = self.revise()
                self.later()
                files.write_text(path, text("x", title="Simpler"))
                button(self.ctx, "a")
                self.assertTrue(phases.REGISTRY.get("revise").settle(
                    self.ctx, task, RunResult("r1", "finished", NOW, NOW + 60)).ok)
                self.upkeep()
                self.assertEqual(ideas.find_proposal(self.ctx, "a").status, word)
                self.assertEqual(self.decisions(), [("PROPOSED", "REVISE"), ("PROPOSED", word)])

    def test_an_approval_that_is_not_finished_stays_one(self):
        """I008: an approval cut short once its copies were made left no journal; it is finished, not asked again."""
        self.sent_back()
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        with mock.patch.object(approval.ideas, "link", side_effect=OSError("the power went")), \
                self.assertRaises(approval.SettingUp):
            proposal.approve(self.ctx, "a")
        self.upkeep()
        found = ideas.find_proposal(self.ctx, "a")
        self.assertEqual((found.app is not None, found.status), (True, "APPROVED"))
        self.assertTrue((self.root / "projects" / found.app / "work" / "a" / "item.json").exists())

    def test_a_wrong_inbox_line_is_set_right(self):
        """I009: the settled file names the task's line, in the template's form; the run's other lines stay."""
        task, = self.tasks()
        path = self.written(task)
        files.write_text(path, text(TUNER))
        self.assertTrue(self.settle(task).ok)
        self.assertIn(f'Inbox line: "{PIANO}"\n', path.read_text(encoding="utf-8"))
        self.assertEqual(self.tasks()[0].data["line"], TUNER)

    def test_attachments_move_before_the_link(self):
        """I002: a crash at the link leaves no link, and the next upkeep completes it."""
        folder = self.root / "ideas" / "attachments" / ideas.idea_key(PIANO)
        folder.mkdir(parents=True)
        (folder / "a.txt").write_text("a", encoding="utf-8")
        files.write_json(folder / "index.json", [{"name": "a.txt", "kind": "file", "note": "", "added": NOW}])
        moved = self.root / "ideas" / "attachments" / "a-piano-practice-app" / "a.txt"
        task, = self.tasks()
        self.written(task)
        for call in (lambda: self.settle(task), lambda: proposal.link_found(self.ctx)):
            with mock.patch.object(ideas, "link", side_effect=OSError("crash")), self.assertRaises(OSError):
                call()
            self.assertTrue(moved.exists())
            self.assertEqual(ideas.links(self.ctx), {})
        self.assertEqual(proposal.link_found(self.ctx), 1)

    def test_broken_records_are_kept(self):
        """I008: an unreadable decisions.json or proposals.json is set aside, never written over."""
        self.ctx.state.mkdir(parents=True, exist_ok=True)
        for name in ("decisions.json", "proposals.json"):
            (self.ctx.state / name).write_text("{", encoding="utf-8")
        ideas.add_decisions(self.ctx, [{"proposal": "a.md"}])
        ideas.save_seen(self.ctx, {})
        for name in ("decisions.json", "proposals.json"):
            kept, = self.ctx.state.glob(f"{name}.broken-*")
            self.assertEqual(kept.read_text(encoding="utf-8"), "{")
        self.assertEqual(len(ideas.load_decisions(self.ctx)), 1)

    def test_an_idea_that_names_a_strict_app_stays_out_of_notifications(self):
        """E32: the notification of such a new-app proposal says only that an idea asks something."""
        self.app("quiet", privacy="strict")
        files.write_text(self.root / "ideas" / "proposals" / "a.md", text("Read `quiet`", title="Secret thing"))
        files.write_text(self.root / "ideas" / "proposals" / "b.md", text("Read more", title="Open thing"))
        told = {w.title: w.text for w in needs.for_notify(self.ctx, [proposal.FLOW])}
        self.assertEqual(told["An idea"], needs.STRICT_TEXT)
        self.assertIn("Open thing", told["Open thing"])
        self.assertNotIn("Secret", str(told))

    def test_a_strict_apps_name_or_title_in_any_form_stays_out_of_notifications(self):
        """E32: no backticks are needed, it holds for an app's proposal too, and for all while the apps are unknown."""
        self.app("quiet_lab", privacy="strict")
        apps.save_app(self.ctx, {"name": "quiet_lab", "title": "Night Watch", "kind": "your_folder"})
        self.app("demo")
        folder = self.root / "ideas" / "proposals"
        files.write_text(folder / "a.md", text("x", title="Night  watch dashboard"))
        files.write_text(folder / "b.md", text("Read quiet-lab's list", title="Canary"))
        files.write_text(folder / "c.md", text("y", title="Open thing"))
        theirs = self.root / "projects" / "demo" / "proposals"
        theirs.mkdir()
        files.write_text(theirs / "d.md", text("z", title="Like Quiet Lab"))
        told = str([(w.title, w.text) for w in needs.for_notify(self.ctx, [proposal.FLOW])]).lower()
        self.assertIn("open thing", told)
        for word in ("night", "canary", "quiet"):
            self.assertNotIn(word, told)
        files.write_text(self.root / "projects.toml", "[projects")
        self.assertNotIn("open thing", str(needs.for_notify(self.ctx, [proposal.FLOW])).lower())

    def test_an_idea_that_names_a_strict_app_without_backticks_is_a_strict_task(self):
        """E32: the task of a new proposal and of a revision."""
        self.app("quiet", privacy="strict")
        self.inbox("A page for Quiet")
        files.write_text(self.root / "ideas" / "proposals" / "a.md", text("x", status="REVISE") + "Like Quiet.")
        self.assertEqual([(t.kind, t.privacy) for t in self.tasks()], [("revise", "strict"), ("propose", "strict")])

    def test_what_makes_an_idea_or_a_proposal_a_strict_task(self):
        """E32: all that a run is told of it counts, not its line alone; and what can't be read counts as private."""
        self.app("quiet_lab", privacy="strict")
        apps.save_app(self.ctx, {"name": "quiet_lab", "title": "Night Watch", "kind": "your_folder"})
        key = ideas.idea_key(PIANO)
        proposed = self.root / "ideas" / "proposals" / "a.md"

        def attach(where, folder=None, **entry):
            place = self.root / "ideas" / "attachments" / where
            if folder:
                files.write_text(place / "old" / folder, "x")
            files.write_json(place / "index.json", [{"name": "old", "kind": "folder", "note": "", **entry}])

        def wish(**changes):
            point = wishes.Point("n1", "layout", "one page", (), "settled", answer={"text": "one page"}, source="said")
            wishes._save(self.ctx, key, wishes.Wishes(PIANO, ("- a",), (replace(point, **changes),), (), False, NOW))

        def broken(path):
            files.write_text(self.root / "ideas" / path, "{")

        about = {
            "nothing": (lambda where: None, "normal"),
            "a clean file": (lambda where: attach(where, "notes.txt", note="mine"), "normal"),
            "a file's name": (lambda where: attach(where, name="night-watch-export.png"), "strict"),
            "a note": (lambda where: attach(where, note="from Night Watch"), "strict"),
            "a source": (lambda where: attach(where, source="D:\\old\\quiet_lab\\list"), "strict"),
            "a name in a folder": (lambda where: attach(where, "src/quiet-lab.txt"), "strict"),
            "a list that can't be read": (lambda where: broken(f"attachments/{where}/index.json"), "strict"),
            "a clean wish": (lambda where: wish(), "normal"),
            "a point": (lambda where: wish(text="Match Night Watch"), "strict"),
            "an answer": (lambda where: wish(answer={"text": "as Quiet Lab does"}), "strict"),
            "an option": (lambda where: wish(options=(wishes.Option("a", "Night Watch's", (1,)),)), "strict"),
            "wishes that can't be read": (lambda where: broken(f"wishes/{key}.json"), "strict"),
        }
        for what, (put, privacy) in about.items():
            for kind, where in (("propose", key), ("revise", "a"), ("revise", key)):
                with self.subTest(what, kind=kind, where=where):
                    for name in ("attachments", "wishes"):
                        journal._rmtree(self.root / "ideas" / name)
                    proposed.unlink(missing_ok=True)
                    self.inbox(PIANO)
                    if kind == "revise":
                        files.write_text(proposed, text(PIANO, status="REVISE"))
                    put(where)
                    task, = self.tasks()
                    self.assertEqual((task.kind, task.privacy), (kind, privacy))

    def test_a_file_attached_since_the_task_was_made(self):
        """E32: it is looked at again when the run is made, and a run about a private idea isn't asked for decisions."""
        self.app("quiet_lab", privacy="strict")
        for name in ("z", "a"):
            files.write_text(self.root / "ideas" / "proposals" / f"{name}.md", text(name))
        proposal.note_decisions(self.ctx)
        files.write_text(self.root / "ideas" / "proposals" / "z.md", text("z", status="REJECTED"))
        files.write_text(self.root / "ideas" / "proposals" / "a.md", text("a", status="REVISE"))
        proposal.note_decisions(self.ctx)
        for task in self.tasks():
            with self.subTest(task.kind):
                self.assertEqual(task.privacy, "normal")
                self.assertIn("z.md", self.spec_of(task).prompt)
                key = "a" if task.kind == "revise" else ideas.idea_key(PIANO)
                files.write_json(self.root / "ideas" / "attachments" / key / "index.json",
                                 [{"name": "quiet lab.png", "kind": "file", "note": ""}])
                self.assertNotIn("z.md", self.spec_of(task).prompt)
                self.assertEqual(task.privacy, "strict")

    def test_a_strict_run_cannot_write_the_notes(self):
        """The fix check's answer: learned.md is told to every later run, so the lock on writing keeps it out, not a word."""
        self.app("quiet_lab", privacy="strict")
        files.write_text(self.root / "ideas" / "proposals" / "a.md", text("a", status="REVISE"))
        learned = str(self.root / "ideas" / "learned.md")
        for task in self.tasks():
            with self.subTest(task.kind):
                self.assertIn(learned, self.spec_of(task).writable)
                key = "a" if task.kind == "revise" else ideas.idea_key(PIANO)
                files.write_json(self.root / "ideas" / "attachments" / key / "index.json",
                                 [{"name": "quiet lab.png", "kind": "file", "note": ""}])
                spec = self.spec_of(task)
                self.assertEqual([p.replace("\\", "/").rpartition("/")[2] for p in spec.writable], [task.data["file"]])
                self.assertNotIn(learned, spec.wrap_up_writable)

    def spec_of(self, task):
        return phases.build_spec(self.ctx, phases.REGISTRY.get(task.phase), task, failures=0)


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

    def test_the_link_of_an_idea_in_quotes(self):
        """I010: the field gives such a line back without its quotes; the link still leads to the idea."""
        line = '"Quiet" mode'
        self.inbox(line)
        files.write_text(self.root / "ideas" / "proposals" / "a.md", text(line))
        thing, = proposal.FLOW.things(self.ctx)
        self.assertEqual(thing.idea, ideas.idea_key(line))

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
