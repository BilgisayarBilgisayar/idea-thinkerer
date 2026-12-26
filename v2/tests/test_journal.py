"""The action journal behind "Take it back": store\\journal.py (G2 brief, step 13). Temporary data roots only."""
import support  # noqa: F401

import json
import logging
import os
import shutil
import subprocess
import threading
import time
import types
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from thinkerer.context import Context
from thinkerer.store import files, history, journal, runs, timeline

GIT = shutil.which("git") is not None
NEUTRAL = ["-c", "user.name=test", "-c", "user.email=test@localhost", "-c", "commit.gpgsign=false",
           "-c", "core.hooksPath=NUL"]
INBOX = b"\xef\xbb\xbf[\r\n {\"line\": \"old idea\"}\r\n]\r\n"       # a BOM and CRLF: bytes must come back


def g(cwd: Path, *args: str) -> str:
    out = subprocess.run(["git", *NEUTRAL, *args], cwd=cwd, capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=60)
    assert out.returncode == 0, out.stderr
    return out.stdout


def tree(root: Path) -> dict[str, bytes]:
    """Every file under `root` (but .git and state) with its bytes."""
    out: dict[str, bytes] = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_file() and ".git/" not in rel + "/" and not rel.startswith("state/"):
            out[rel] = p.read_bytes()
    return out


def make_run(**given: Any) -> runs.RunRecord:
    fields: dict[str, Any] = dict(id="20261218-101500-build", kind="build", title="t", target="x",
                                  cost_key="step", lane="main", ok=True, stop="finished",
                                  started=1.0, ended=2.0)
    fields.update(given)
    return runs.record(**fields)


class Base(unittest.TestCase):
    def setUp(self) -> None:
        cm = support.temp_root()
        self.base = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.now = support.NOW
        data = self.base / "data"
        (data / "state").mkdir(parents=True)
        log = logging.getLogger(f"journal-test-{id(self)}")
        log.propagate = False
        self.ctx = Context(data=data, code=self.base / "code" / "v2", config={}, settings={}, projects={},
                           clock=self.clock, log=log)
        (self.ctx.ideas / "proposals").mkdir(parents=True)
        self.ctx.projects_dir.mkdir()
        files.write_bytes(self.ctx.ideas / "inbox.json", INBOX)
        files.write_text(self.ctx.ideas / "proposals" / "x.md", "# X\r\n\r\nText\r\n")
        files.write_text(self.ctx.projects_dir / "README.md", "projects\n")
        timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "first"}, idea="i1")
        if GIT:
            for repo in (self.ctx.ideas, self.ctx.projects_dir):
                g(repo, "init", "-q")
                g(repo, "add", "-A")
                g(repo, "commit", "-q", "-m", "start")

    def clock(self) -> float:
        self.now += 1.0
        return self.now

    def approve(self, kind: str = "approve", label: str = "Approved x") -> journal.Action:
        """A fake approval: changes a file, deletes one, creates a folder with three files and two entries."""
        ctx = self.ctx
        with journal.action(ctx, kind, label, ["ideas/inbox.json", "ideas/proposals/x.md", "projects/x"],
                            app="x", task={"kind": "build", "target": "x"}) as act:
            files.write_bytes(ctx.ideas / "inbox.json", b"[]\n")
            (ctx.ideas / "proposals" / "x.md").unlink(missing_ok=True)
            for name in ("MAP.md", "app.json", "work/1/PROGRESS.md"):
                files.write_text(ctx.projects_dir / "x" / name, f"{name}\n")
            act.appended(timeline.append(ctx, {"who": "you", "kind": "decision", "text": "ok"}, app="x"), app="x")
            act.appended(timeline.append(ctx, {"who": "you", "kind": "message", "text": "go"}, idea="i1"),
                         idea="i1")
        return act

    def commit_both(self, message: str = "Approved") -> None:
        if GIT:
            history.commit(self.ctx, "ideas", message, ["inbox.json", "proposals", "timelines"])
            history.commit(self.ctx, "projects", message, ["x"])


class RecordingTests(Base):
    def test_an_action_writes_its_journal_and_lists_newest_first(self):
        """E33: action.json holds the paths, hashes, created folders and entries; actions() is newest first."""
        a = self.approve()
        folder = self.ctx.state / "actions" / a.id
        self.assertTrue((folder / "action.json").is_file())
        self.assertRegex(a.id, r"^\d{8}-\d{6}-approve-[0-9a-f]{4}$")
        self.assertEqual(a.paths, ["ideas/inbox.json", "ideas/proposals/x.md", "projects/x"])
        self.assertEqual(a.before["ideas/inbox.json"], journal._sha(INBOX))
        self.assertIsNone(a.before["projects/x"])
        self.assertEqual(a.after["ideas/proposals/x.md"], None)
        self.assertEqual(sorted(k for k, v in a.after.items() if v and k.startswith("projects/x/")),
                         ["projects/x/MAP.md", "projects/x/app.json", "projects/x/work/1/PROGRESS.md"])
        self.assertNotIn("projects/x/timeline.jsonl", a.after)        # timelines are tracked by seq only
        self.assertEqual(a.created_dirs, ["projects/x", "projects/x/work", "projects/x/work/1"])
        self.assertEqual(a.timeline, [{"app": "x", "seq": 1}, {"idea": "i1", "seq": 2}])
        self.assertEqual(a.task, {"kind": "build", "target": "x"})
        self.assertEqual((folder / "before" / "ideas" / "inbox.json").read_bytes(), INBOX)
        with journal.action(self.ctx, "note", "Noted", ["ideas/inbox.json"]) as b:
            files.write_bytes(self.ctx.ideas / "inbox.json", b"[1]\n")
        self.assertEqual([x.id for x in journal.actions(self.ctx)], [b.id, a.id])
        self.assertEqual(journal.actions(self.ctx)[1], a)

    def test_a_failed_action_leaves_no_journal(self):
        """E33: a body that raises deletes the journal folder and the exception goes on."""
        with self.assertRaises(RuntimeError):
            with journal.action(self.ctx, "approve", "Nope", ["ideas/inbox.json"]):
                files.write_bytes(self.ctx.ideas / "inbox.json", b"[]\n")
                raise RuntimeError("boom")
        self.assertEqual(os.listdir(self.ctx.state / "actions"), [])
        self.assertEqual(journal.actions(self.ctx), [])
        with journal.action(self.ctx, "approve", "Fine", ["ideas/inbox.json"]):
            pass                                                  # the lock was released

    def test_an_unfinished_folder_is_not_listed(self):
        """E33: a folder without a valid action.json (a crash) is skipped."""
        self.approve()
        orphan = self.ctx.state / "actions" / "20261218-000000-x-abcd"
        orphan.mkdir()
        bad = self.ctx.state / "actions" / "20261218-000001-x-abcd"
        bad.mkdir()
        files.write_text(bad / "action.json", "{not json")
        self.assertEqual(len(journal.actions(self.ctx)), 1)

    def test_bad_declared_paths_and_kinds_are_refused(self):
        """E33: a path that leaves the data root, or a kind that isn't a plain word, starts nothing."""
        for bad in ("../x", "..\\x", "C:/x", "/abs"):
            with self.assertRaises(files.UnsafePath):
                with journal.action(self.ctx, "approve", "x", [bad]):
                    self.fail("must not run")
        with self.assertRaises(ValueError):
            with journal.action(self.ctx, "a b", "x", ["ideas/inbox.json"]):
                self.fail("must not run")
        self.assertEqual(os.listdir(self.ctx.state / "actions") if (self.ctx.state / "actions").exists() else [],
                         [])

    def test_absolute_paths_inside_the_data_root_are_taken_as_relative(self):
        """E33: a Path under the data root is stored data-relative with '/'."""
        with journal.action(self.ctx, "note", "n", [self.ctx.ideas / "inbox.json"]) as a:
            pass
        self.assertEqual(a.paths, ["ideas/inbox.json"])

    def test_a_link_inside_a_declared_folder_is_refused(self):
        """E33: the walk never follows a link or junction."""
        target = self.base / "outside"
        target.mkdir()
        link = self.ctx.projects_dir / "lnk"
        try:
            os.symlink(target, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("can't make a symlink here")
        with self.assertRaises(journal.JournalError):
            with journal.action(self.ctx, "note", "n", ["projects"]):
                self.fail("must not run")
        self.assertEqual(journal.actions(self.ctx), [])

    def test_a_nested_action_raises_locked_after_its_timeout(self):
        """E33: actions never nest; a nested one raises Locked once the lock timeout passes (no hang)."""
        old = journal.LOCK_TIMEOUT
        journal.LOCK_TIMEOUT = 0.3
        self.addCleanup(setattr, journal, "LOCK_TIMEOUT", old)
        with journal.action(self.ctx, "approve", "outer", ["ideas/inbox.json"]):
            with self.assertRaises(files.Locked):
                with journal.action(self.ctx, "note", "inner", ["ideas/inbox.json"]):
                    self.fail("must not run")
        self.assertEqual(len(journal.actions(self.ctx)), 1)

    def test_two_threads_record_one_after_the_other(self):
        """E33: concurrent actions are serialised by the journal lock and both finish (real clock, real locks)."""
        real = Context(data=self.ctx.data, code=self.ctx.code, config={}, settings={}, projects={},
                       log=self.ctx.log)
        errors: list[BaseException] = []
        inside = []

        def work(name: str) -> None:
            try:
                with journal.action(real, "note", name, [f"ideas/{name}.md"]):
                    inside.append(name)
                    time.sleep(0.1)
                    files.write_text(real.ideas / f"{name}.md", name)
                    self.assertEqual(len(inside), len(set(inside)))
            except BaseException as err:         # noqa: BLE001 - reported below
                errors.append(err)

        threads = [threading.Thread(target=work, args=(n,)) for n in ("a", "b")]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        self.assertEqual(errors, [])
        self.assertEqual(len(journal.actions(real)), 2)

    def test_timeline_files_are_left_out_of_the_hashes(self):
        """E33: a timeline inside a declared folder is never copied or hashed, even though it changes."""
        timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "m"}, app="x")
        with journal.action(self.ctx, "note", "n", ["projects/x", "ideas"]) as a:
            timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "m2"}, app="x")
            timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "m3"}, idea="i1")
        self.assertFalse(any("timeline" in k for k in {**a.before, **a.after}))
        folder = self.ctx.state / "actions" / a.id / "before"
        self.assertFalse(any("timeline" in p.name for p in folder.rglob("*")))


class TakeBackTests(Base):
    def test_taking_back_a_fake_approval_restores_everything(self):
        """E33: every file is as before byte for byte, the folder and its entries are gone, a later entry
        stays, the journal folder is gone, and each repository has one new commit "Took back: ..."."""
        before_ideas, before_projects = tree(self.ctx.ideas), tree(self.ctx.projects_dir)
        a = self.approve()
        self.commit_both()
        later = timeline.append(self.ctx, {"who": "you", "kind": "note", "text": "later"}, idea="i1")
        counts = {r: int(g(d, "rev-list", "--count", "HEAD")) for r, d in
                  (("ideas", self.ctx.ideas), ("projects", self.ctx.projects_dir))} if GIT else {}
        put = journal.take_back(self.ctx, a.id)
        self.assertIn("ideas/inbox.json", put)
        self.assertEqual((self.ctx.ideas / "inbox.json").read_bytes(), INBOX)
        self.assertEqual((self.ctx.ideas / "proposals" / "x.md").read_bytes(), b"# X\r\n\r\nText\r\n")
        self.assertFalse((self.ctx.projects_dir / "x").exists())
        self.assertEqual([e["seq"] for e in timeline.read(self.ctx, idea="i1")], [1, later])
        self.assertEqual(timeline.read(self.ctx, app="x"), [])
        self.assertFalse((self.ctx.state / "actions" / a.id).exists())
        self.assertEqual({k: v for k, v in tree(self.ctx.ideas).items() if not k.startswith("timelines/")},
                         {k: v for k, v in before_ideas.items() if not k.startswith("timelines/")})
        self.assertEqual(tree(self.ctx.projects_dir), before_projects)
        if GIT:
            for repo, folder in (("ideas", self.ctx.ideas), ("projects", self.ctx.projects_dir)):
                self.assertEqual(int(g(folder, "rev-list", "--count", "HEAD")), counts[repo] + 1)
                self.assertEqual(g(folder, "log", "-1", "--format=%s").strip(), "Took back: Approved x")

    def test_a_reply_added_after_the_action_goes_with_it(self):
        """E33: a reply linked by in_reply_to leaves with its message, and doesn't count as a change since."""
        a = self.approve()
        reply = timeline.append(self.ctx, {"who": "claude", "kind": "reply", "text": "?", "in_reply_to": 1,
                                           "outcome": "question"}, app="x")
        self.assertEqual(reply, 2)
        journal.take_back(self.ctx, a.id)
        self.assertFalse((self.ctx.projects_dir / "x").exists())
        self.assertEqual(timeline.read(self.ctx, app="x"), [])

    def test_a_pre_existing_folder_keeps_its_timeline_and_other_entries(self):
        """E33: in a folder that existed before, the timeline file stays with the entries that aren't the action's."""
        timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "old"}, app="y")
        with journal.action(self.ctx, "message", "Said it", ["projects/y/requests.json"], app="y") as a:
            files.write_text(self.ctx.projects_dir / "y" / "requests.json", "[1]")
            a.appended(timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "new"}, app="y"),
                       app="y")
        journal.take_back(self.ctx, a.id)
        self.assertEqual([e["text"] for e in timeline.read(self.ctx, app="y")], ["old"])
        self.assertFalse((self.ctx.projects_dir / "y" / "requests.json").exists())
        self.assertTrue((self.ctx.projects_dir / "y").is_dir())

    def test_an_action_with_no_task_can_be_taken_back(self):
        """E33: no task means nothing can have started; only a later overlapping action blocks it."""
        with journal.action(self.ctx, "note", "n", ["ideas/inbox.json"]) as a:
            files.write_bytes(self.ctx.ideas / "inbox.json", b"[2]")
        self.assertEqual(journal.can_take_back(self.ctx, a.id), (True, ""))
        journal.take_back(self.ctx, a.id)
        self.assertEqual((self.ctx.ideas / "inbox.json").read_bytes(), INBOX)

    def assertRefused(self, a: journal.Action, words: str) -> None:
        snapshot = (tree(self.ctx.ideas), tree(self.ctx.projects_dir))
        yes, why = journal.can_take_back(self.ctx, a.id)
        self.assertFalse(yes)
        self.assertIn(words, why)
        with self.assertRaises(journal.JournalError) as cm:
            journal.take_back(self.ctx, a.id)
        self.assertIn(words, str(cm.exception))
        self.assertEqual((tree(self.ctx.ideas), tree(self.ctx.projects_dir)), snapshot)
        self.assertTrue((self.ctx.state / "actions" / a.id / "action.json").is_file())

    def test_refused_once_its_run_started(self):
        """E33: a main-lane run of the task's kind and target that started after the action blocks it, and
        the sentence names its time; an earlier run, another target or the reply lane does not."""
        a = self.approve()
        runs.append(self.ctx,
                    make_run(id="20261218-090000-build", started=a.at - 100),
                    make_run(id="20261218-090100-build", target="other", started=a.at + 5),
                    make_run(id="20261218-090200-reply", kind="reply", cost_key="reply", lane="reply",
                             started=a.at + 5))
        self.assertEqual(journal.can_take_back(self.ctx, a.id), (True, ""))
        runs.append(self.ctx, make_run(id="20261218-090300-build", started=a.at + 10))
        stamp = time.strftime("%H:%M", time.localtime(a.at + 10))
        self.assertRefused(a, f"Its work began at {stamp}; write what you want instead")

    def test_refused_while_the_current_run_names_it(self):
        """E33: current_run.json with the task's kind and target, started after the action, blocks it."""
        a = self.approve()
        runs.write_current(self.ctx, "main", {"pid": 1, "run_id": "r", "kind": "build", "target": "x",
                                              "started": a.at - 50})
        self.assertEqual(journal.can_take_back(self.ctx, a.id), (True, ""))
        runs.write_current(self.ctx, "main", {"pid": 1, "run_id": "r", "kind": "build", "target": "x",
                                              "started": a.at + 3})
        self.assertRefused(a, "Its work began at")

    def test_refused_when_a_file_changed_since(self):
        """E33: a changed file is named in the refusal, and nothing is touched."""
        a = self.approve()
        files.write_text(self.ctx.projects_dir / "x" / "MAP.md", "edited by hand\n")
        self.assertEqual(journal.can_take_back(self.ctx, a.id), (True, ""))
        snapshot = (tree(self.ctx.ideas), tree(self.ctx.projects_dir))
        with self.assertRaises(journal.JournalError) as cm:
            journal.take_back(self.ctx, a.id)
        self.assertIn("projects/x/MAP.md", str(cm.exception))
        self.assertEqual((tree(self.ctx.ideas), tree(self.ctx.projects_dir)), snapshot)

    def test_refused_when_a_new_file_appeared_in_a_declared_folder(self):
        """E33: a file nobody recorded under a declared folder refuses it, named."""
        a = self.approve()
        files.write_text(self.ctx.projects_dir / "x" / "extra.md", "new\n")
        with self.assertRaises(journal.JournalError) as cm:
            journal.take_back(self.ctx, a.id)
        self.assertIn("projects/x/extra.md", str(cm.exception))
        self.assertTrue((self.ctx.projects_dir / "x" / "MAP.md").exists())

    def test_refused_when_a_deleted_file_came_back(self):
        """E33: a file the action deleted and something re-created counts as changed."""
        a = self.approve()
        files.write_text(self.ctx.ideas / "proposals" / "x.md", "again")
        with self.assertRaises(journal.JournalError) as cm:
            journal.take_back(self.ctx, a.id)
        self.assertIn("ideas/proposals/x.md", str(cm.exception))

    def test_refused_when_a_later_action_overlaps(self):
        """E33: a later action on the same file, or on a folder around or inside it, blocks it ("A later
        change built on it"); an unrelated one doesn't."""
        a = self.approve()
        with journal.action(self.ctx, "note", "elsewhere", ["ideas/other.md"]):
            files.write_text(self.ctx.ideas / "other.md", "x")
        self.assertEqual(journal.can_take_back(self.ctx, a.id), (True, ""))
        with journal.action(self.ctx, "note", "inside", ["projects/x/MAP.md"]):
            pass
        self.assertRefused(a, "A later change built on it")

    def test_an_ancestor_folder_overlaps_and_names_compare_by_whole_parts(self):
        """E33: 'ideas' overlaps 'ideas/inbox.json'; 'projects/xy' does not overlap 'projects/x'."""
        a = self.approve()
        with journal.action(self.ctx, "note", "near", ["projects/xy"]):
            pass
        self.assertEqual(journal.can_take_back(self.ctx, a.id), (True, ""))
        with journal.action(self.ctx, "note", "wide", ["IDEAS"]):
            pass
        self.assertEqual(journal.can_take_back(self.ctx, a.id)[1], "A later change built on it")

    def test_refused_while_a_reply_is_in_flight(self):
        """E33: a live reply for the same app (or idea) blocks it; a dead pid or another app doesn't."""
        a = self.approve()
        runs.write_current(self.ctx, "reply", {"pid": os.getpid(), "run_id": "r", "kind": "reply", "app": "other",
                                               "target": "other", "started": a.at + 1})
        self.assertEqual(journal.can_take_back(self.ctx, a.id), (True, ""))
        runs.write_current(self.ctx, "reply", {"pid": 2 ** 22 + 12345, "run_id": "r", "kind": "reply",
                                               "app": "x", "target": "x", "started": a.at + 1})
        self.assertEqual(journal.can_take_back(self.ctx, a.id), (True, ""))       # a crashed reply
        runs.write_current(self.ctx, "reply", {"pid": os.getpid(), "run_id": "r", "kind": "reply", "app": "x",
                                               "target": "x", "started": a.at + 1})
        self.assertRefused(a, "A reply is being written; try again in a moment")

    def test_a_reply_for_the_ideas_own_line_blocks_it(self):
        """E33: for an idea's action, the reply run's `target` is the idea."""
        with journal.action(self.ctx, "message", "Said", ["ideas/inbox.json"], idea="i1") as a:
            pass
        runs.write_current(self.ctx, "reply", {"pid": os.getpid(), "run_id": "r", "kind": "reply", "app": None,
                                               "target": "i1", "started": a.at + 1})
        self.assertRefused(a, "A reply is being written")

    def test_a_finished_reply_run_does_not_block(self):
        """E33: a reply run in runs.json (finished) is not the task's work starting."""
        a = self.approve()
        runs.append(self.ctx, make_run(id="20261218-090200-reply", kind="reply", cost_key="reply", lane="reply",
                                       target="x", started=a.at + 5))
        self.assertEqual(journal.can_take_back(self.ctx, a.id), (True, ""))
        journal.take_back(self.ctx, a.id)

    def test_a_missing_or_unsafe_action_id(self):
        """E33: an id that isn't one safe segment, or isn't there, is refused in plain words."""
        for bad in ("../x", "..\\x", "nope", "", "a/b"):
            yes, why = journal.can_take_back(self.ctx, bad)
            self.assertFalse(yes)
            self.assertTrue(why)
            with self.assertRaises(journal.JournalError):
                journal.take_back(self.ctx, bad)

    def test_a_tampered_action_json_is_refused_before_anything_is_touched(self):
        """E33: `..` in a path, a recorded path outside the declared ones, or a bad created folder refuses."""
        edits = (
            lambda d: d["paths"].append("..\\x"),
            lambda d: d["before"].update({"..\\x": None}),
            lambda d: d["after"].update({"ideas/other.md": "0" * 64}),
            lambda d: d["created_dirs"].append("../x"),
            lambda d: d["created_dirs"].append("ideas"),
        )
        a = self.approve()
        path = self.ctx.state / "actions" / a.id / "action.json"
        original = path.read_bytes()
        for n, edit in enumerate(edits):
            with self.subTest(n):
                data = json.loads(original)
                edit(data)
                files.write_json(path, data)
                snap = (tree(self.ctx.ideas), tree(self.ctx.projects_dir))
                with self.assertRaises(journal.JournalError):
                    journal.take_back(self.ctx, a.id)
                self.assertEqual((tree(self.ctx.ideas), tree(self.ctx.projects_dir)), snap)
        files.write_bytes(path, original)
        journal.take_back(self.ctx, a.id)                 # the untouched record still works

    def test_a_tampered_before_copy_is_refused(self):
        """E33: a before copy that no longer matches its recorded hash refuses."""
        a = self.approve()
        copy = self.ctx.state / "actions" / a.id / "before" / "ideas" / "inbox.json"
        files.write_bytes(copy, b"tampered")
        with self.assertRaises(journal.JournalError):
            journal.take_back(self.ctx, a.id)
        self.assertEqual((self.ctx.ideas / "inbox.json").read_bytes(), b"[]\n")

    def test_the_journal_lock_is_held_for_the_whole_take_back(self):
        """E33: take_back and an action share the journal lock (taken in one order, so no deadlock)."""
        a = self.approve()
        old = journal.LOCK_TIMEOUT
        journal.LOCK_TIMEOUT = 0.3
        self.addCleanup(setattr, journal, "LOCK_TIMEOUT", old)
        with self.ctx.lock("journal"):
            with self.assertRaises(files.Locked):
                journal.take_back(self.ctx, a.id)
        journal.take_back(self.ctx, a.id)


class PruneTests(Base):
    def test_prune_removes_only_begun_actions_older_than_thirty_days(self):
        """E33: a journal whose work began more than 30 days ago goes; one whose work never began stays; a
        crash orphan older than an hour goes, a fresh one stays."""
        day = 86400.0
        begun = self.approve("approve", "begun")
        never = self.approve("approve", "never began")
        path = self.ctx.state / "actions" / never.id / "action.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["task"] = {"kind": "build", "target": "never"}
        files.write_json(path, data)
        runs.append(self.ctx, make_run(target="x", started=begun.at + 5))
        now = begun.at + 40 * day
        old_orphan = self.ctx.state / "actions" / "20260101-000000-x-aaaa"
        new_orphan = self.ctx.state / "actions" / "20261218-000000-x-bbbb"
        real = time.time()                                  # folder times are the OS's, never the injected clock
        for orphan, age in ((old_orphan, 2 * 3600), (new_orphan, 60)):
            orphan.mkdir()
            os.utime(orphan, (real - age, real - age))
        self.assertEqual(journal.prune(self.ctx, now), 2)      # the begun one and the old orphan
        left = {p.name for p in (self.ctx.state / "actions").iterdir()}
        self.assertEqual(left, {never.id, new_orphan.name})

    def test_prune_keeps_what_began_within_thirty_days(self):
        """E33: work that began 29 days ago keeps its journal; 31 days ago, it goes."""
        day = 86400.0
        a = self.approve()
        runs.append(self.ctx, make_run(started=a.at + 10))
        self.assertEqual(journal.prune(self.ctx, a.at + 10 + 29 * day), 0)
        self.assertTrue((self.ctx.state / "actions" / a.id).exists())
        self.assertEqual(journal.prune(self.ctx, a.at + 10 + 31 * day), 1)
        self.assertFalse((self.ctx.state / "actions" / a.id).exists())

    def test_prune_ignores_the_reply_lane(self):
        """E33: a reply run is not the work starting, so it never ages a journal out."""
        a = self.approve()
        runs.append(self.ctx, make_run(id="20261218-090200-reply", kind="reply", cost_key="reply", lane="reply",
                                       started=a.at + 10))
        self.assertEqual(journal.prune(self.ctx, a.at + 100 * 86400.0), 0)


def make_link(link: Path, target: Path) -> bool:
    """A symlink, or failing that a junction (no rights needed); False if neither can be made here."""
    try:
        os.symlink(target, link, target_is_directory=True)
        return True
    except (OSError, NotImplementedError):
        pass
    if os.name == "nt":
        done = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True)
        return done.returncode == 0
    return False


class G2Fixes(Base):
    """The G2 group check's findings on store\\journal.py and its neighbours (v2\\steps\\G2-check.md)."""

    def tamper(self, a: journal.Action, edit: Any) -> None:
        path = self.ctx.state / "actions" / a.id / "action.json"
        data = json.loads(path.read_bytes())
        edit(data)
        files.write_json(path, data)

    def test_m6_a_bad_timeline_owner_or_seq_refuses_before_any_file_is_touched(self):
        """M6, E33: a tampered timeline entry (an owner that leaves projects, one too long for its lock key,
        a bool or zero seq) raises JournalError and the data root is exactly as it was."""
        for n, entry in enumerate(({"app": "../../outside", "seq": 1}, {"app": "a/b", "seq": 1},
                                   {"idea": "..\\x", "seq": 1}, {"app": "x", "seq": True},
                                   {"app": "x", "seq": 0}, {"idea": "a" * 150, "seq": 1},
                                   {"app": "a" * 155, "seq": 1})):
            with self.subTest(n):
                a = self.approve()
                self.tamper(a, lambda d, e=entry: d["timeline"].append(e))
                snap = (tree(self.ctx.ideas), tree(self.ctx.projects_dir))
                with self.assertRaises(journal.JournalError):
                    journal.take_back(self.ctx, a.id)
                self.assertEqual((tree(self.ctx.ideas), tree(self.ctx.projects_dir)), snap)
                journal._rmtree(self.ctx.state / "actions" / a.id)
                self.restore_after_approve()

    def restore_after_approve(self) -> None:
        """Back to the state before approve(), by hand, so the next subtest can approve again."""
        files.write_bytes(self.ctx.ideas / "inbox.json", INBOX)
        files.write_text(self.ctx.ideas / "proposals" / "x.md", "# X\r\n\r\nText\r\n")
        journal._rmtree(self.ctx.projects_dir / "x")
        timeline.remove(self.ctx, {1, 2, 3, 4, 5, 6, 7, 8, 9}, idea="i1")
        timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "first"}, idea="i1")

    def test_m7_a_folder_where_a_deleted_file_was_refuses_and_nothing_is_copied_into_it(self):
        """M7, E33: the action deleted proposals\\x.md; a folder of that name appeared. Take it back refuses."""
        a = self.approve()
        (self.ctx.ideas / "proposals" / "x.md").mkdir()
        with self.assertRaises(journal.JournalError) as cm:
            journal.take_back(self.ctx, a.id)
        self.assertIn("ideas/proposals/x.md", str(cm.exception))
        self.assertEqual(os.listdir(self.ctx.ideas / "proposals" / "x.md"), [])
        self.assertTrue((self.ctx.state / "actions" / a.id / "action.json").is_file())

    def test_m7_a_folder_nobody_made_inside_a_folder_the_action_made_refuses(self):
        """M7, E33: an empty subfolder in a created folder would stop the folder being removed; it refuses
        instead, before the journal is deleted."""
        a = self.approve()
        (self.ctx.projects_dir / "x" / "work" / "mine").mkdir()
        with self.assertRaises(journal.JournalError) as cm:
            journal.take_back(self.ctx, a.id)
        self.assertIn("projects/x/work/mine", str(cm.exception))
        self.assertTrue((self.ctx.projects_dir / "x" / "MAP.md").exists())

    def test_m8_prune_judges_folder_age_by_the_real_clock_not_the_injected_now(self):
        """M8, E33: a just-made crash leftover survives a `now` 31 days ahead; an old one goes whatever `now` is."""
        root = self.ctx.state / "actions"
        fresh, old = root / "20261218-000000-x-aaaa", root / "20261218-000001-x-bbbb"
        for folder in (fresh, old):
            folder.mkdir(parents=True)
        os.utime(old, (time.time() - 7200, time.time() - 7200))
        self.assertEqual(journal.prune(self.ctx, time.time() + 31 * 86400.0), 1)
        self.assertTrue(fresh.exists())
        self.assertFalse(old.exists())
        os.utime(fresh, (time.time() - 7200, time.time() - 7200))
        self.assertEqual(journal.prune(self.ctx, 1.0), 1)                  # a `now` far in the past
        self.assertFalse(fresh.exists())

    def test_m8_a_journal_whose_action_json_cannot_be_read_keeps_its_backups(self):
        """M8, E33: before\\ copies are the user's data: with an unreadable action.json they wait the full
        30 days instead of going after an hour."""
        a = self.approve()
        folder = self.ctx.state / "actions" / a.id
        files.write_text(folder / "action.json", "{not json")
        two_hours = time.time() - 7200
        os.utime(folder, (two_hours, two_hours))
        self.assertEqual(journal.prune(self.ctx, time.time()), 0)
        self.assertTrue((folder / "before" / "ideas" / "inbox.json").is_file())
        long_ago = time.time() - 31 * 86400
        os.utime(folder, (long_ago, long_ago))
        self.assertEqual(journal.prune(self.ctx, time.time()), 1)
        self.assertFalse(folder.exists())

    def test_m8_a_stray_link_in_the_journal_folder_is_skipped(self):
        """M8, E33: a link or junction in state\\actions\\ neither crashes prune nor is followed."""
        root = self.ctx.state / "actions"
        root.mkdir(parents=True, exist_ok=True)
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "keep.txt").write_text("mine", encoding="utf-8")
        os.utime(outside, (time.time() - 7200, time.time() - 7200))        # old, so an unguarded prune would act
        if not make_link(root / "20261218-000000-x-cccc", outside):
            self.skipTest("can't make a link or a junction here")
        old = self.ctx.state / "actions" / "20260101-000000-x-aaaa"
        old.mkdir()
        os.utime(old, (time.time() - 7200, time.time() - 7200))
        self.assertEqual(journal.prune(self.ctx, time.time()), 1)
        self.assertTrue((outside / "keep.txt").is_file())

    def test_m9_actions_in_one_clock_tick_keep_their_order_and_never_share_an_id(self):
        """M9, E33: with a clock that says one time and random ids that sort the wrong way, the later action
        is still the later one (it can be taken back, the earlier can't) and the ids differ."""
        from unittest import mock
        self.ctx.clock = support.fixed_clock()
        picks = iter(["ffff", "ffff", "0001"])          # the second action first draws the first one's id
        fake = types.SimpleNamespace(token_hex=lambda n: next(picks))     # only journal's own draws
        with mock.patch.object(journal, "secrets", fake):
            with journal.action(self.ctx, "note", "first", ["ideas/a.md"]) as first:
                files.write_text(self.ctx.ideas / "a.md", "1")
            with journal.action(self.ctx, "note", "second", ["ideas/a.md"]) as second:
                files.write_text(self.ctx.ideas / "a.md", "2")
        self.assertNotEqual(first.id, second.id)
        self.assertEqual(len(os.listdir(self.ctx.state / "actions")), 2)
        self.assertLess(first.at, second.at)
        self.assertEqual([a.id for a in journal.actions(self.ctx)], [second.id, first.id])
        self.assertEqual(journal.can_take_back(self.ctx, second.id), (True, ""))
        self.assertEqual(journal.can_take_back(self.ctx, first.id), (False, "A later change built on it"))

    def test_m10_the_timeline_file_is_dropped_under_its_lock_and_a_late_entry_saves_it(self):
        """M10, E33: drop_if_empty waits for the timeline's lock; an entry appended while it waited keeps the file."""
        ctx = Context(data=self.ctx.data, code=self.ctx.code, config={}, settings={}, projects={},
                      log=self.ctx.log)                                   # the real clock, real locks
        file = timeline.path(ctx, app="z")
        files.write_text(file, "")
        result: list[bool] = []
        with ctx.lock("timeline-app-z"):
            t = threading.Thread(target=lambda: result.append(timeline.drop_if_empty(ctx, app="z")))
            t.start()
            time.sleep(0.3)
            files.append_line(file, json.dumps({"seq": 1, "at": 1.0, "who": "you", "kind": "message"}))
        t.join(30)
        self.assertEqual(result, [False])
        self.assertTrue(file.is_file())
        timeline.remove(ctx, {1}, app="z")
        self.assertTrue(timeline.drop_if_empty(ctx, app="z"))
        self.assertFalse(file.exists())
        self.assertFalse(timeline.drop_if_empty(ctx, app="z"))             # nothing there: nothing to drop

    def test_s8_a_restore_leaves_no_temporary_copy_and_overwrites_whole(self):
        """S8, E33: files come back through a temporary copy that is renamed over the target, and none is left."""
        a = self.approve()
        journal.take_back(self.ctx, a.id)
        left = [p.name for p in self.ctx.ideas.rglob("*") if p.name.endswith(".restore")]
        self.assertEqual(left, [])
        self.assertEqual((self.ctx.ideas / "inbox.json").read_bytes(), INBOX)

    def test_s8_unlink_retries_a_refusal_windows_makes_for_an_instant(self):
        """S8, E33: a PermissionError on delete is retried, then goes on; a missing file is fine."""
        from unittest import mock
        target = self.ctx.ideas / "gone.txt"
        files.write_text(target, "x")
        real = Path.unlink
        calls: list[int] = []

        def flaky(self: Path, missing_ok: bool = False) -> None:
            if self == target and len(calls) < 2:
                calls.append(1)
                raise PermissionError("in use")
            real(self, missing_ok=missing_ok)

        with mock.patch.object(Path, "unlink", flaky):
            files.unlink(target)
        self.assertEqual(len(calls), 2)
        self.assertFalse(target.exists())
        files.unlink(target)

    def test_s11_a_timeline_owner_is_found_whatever_the_case_of_projects(self):
        """S11, E33: Projects/x/timeline.jsonl belongs to app x, as _is_timeline already says it is a timeline."""
        self.assertTrue(journal._is_timeline("Projects/x/timeline.jsonl"))
        self.assertEqual(journal._timeline_owner("Projects/x/timeline.jsonl"), ("x", None))
        self.assertEqual(journal._timeline_owner("projects/x/timeline.jsonl"), ("x", None))
        self.assertEqual(journal._timeline_owner("ideas/timelines/k.jsonl"), (None, "k"))


class SourceTests(unittest.TestCase):
    def test_the_module_calls_no_git_verb_but_through_history(self):
        """E33: the journal never runs git itself; commits go through store.history."""
        text = (support.CODE / "thinkerer" / "store" / "journal.py").read_text(encoding="utf-8")
        self.assertNotIn("subprocess", text)
        self.assertIn("history.commit", text)


class OneWay(Base):
    """G5 step 40: an action that made an app more private."""

    def change(self, **kw: Any) -> journal.Action:
        files.write_text(self.ctx.data / "a.txt", "before")
        with journal.action(self.ctx, "privacy", "x", ["a.txt"], **kw) as act:
            files.write_text(self.ctx.data / "a.txt", "after")
        return journal.actions(self.ctx)[0]

    def test_it_isnt_taken_back_or_out(self) -> None:
        """E36: refused in both ways, with where to go instead."""
        act = self.change(loosens_back=True)
        self.assertEqual(journal.can_take_back(self.ctx, act.id), (False, journal.ASK_AGAIN))
        with self.assertRaises(journal.JournalError):
            journal.take_back(self.ctx, act.id)
        self.assertEqual(journal.take_out(self.ctx, act.id), ([], journal.ASK_AGAIN))
        self.assertEqual((self.ctx.data / "a.txt").read_text(encoding="utf-8"), "after")

    def test_missing_is_false_and_anything_odd_is_not(self) -> None:
        """E36: an older journal has no such field; a damaged one is never read as free to loosen."""
        act = self.change()
        path = self.ctx.state / "actions" / act.id / "action.json"
        kept = files.read_json(path, {})
        self.assertIs(kept["loosens_back"], False)
        del kept["loosens_back"]
        files.write_json(path, kept)
        self.assertTrue(journal.can_take_back(self.ctx, act.id)[0])
        for odd in ("true", 1, None, "no"):
            files.write_json(path, {**kept, "loosens_back": odd})
            self.assertFalse(journal.can_take_back(self.ctx, act.id)[0], odd)

    def test_which_ones_end_what_runs(self) -> None:
        """Group check S3: a rule that says taking it back forbids nothing leaves the runs; anything else ends them."""
        for kind, kept, stops in (("rule", False, False), ("rule", True, True), ("rule", None, True), ("rule", "no", True),
                                  ("rule", "false", True), ("privacy", False, True), ("message", True, False)):
            with journal.action(self.ctx, kind, "x", [], app="demo", tightens_back=True):
                pass
            act = journal.actions(self.ctx)[0]
            path = self.ctx.state / "actions" / act.id / "action.json"
            raw = files.read_json(path, {})
            if kept is None:
                del raw["tightens_back"]
            else:
                raw["tightens_back"] = kept
            files.write_json(path, raw)
            with mock.patch.object(runs, "stop_live") as stop:
                journal.take_back(self.ctx, act.id)
            self.assertEqual(stop.called, stops, (kind, kept))


if __name__ == "__main__":
    unittest.main()
