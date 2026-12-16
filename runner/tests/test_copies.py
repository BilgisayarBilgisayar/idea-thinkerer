"""The app's own copy of every project (copies.py; PRODUCT.md section 11, SPEC.md 5.9): made from your
folder, refreshed from what you commit there, a strict project's data left out, and finished work
handed over to a new folder or, later, into that folder, never into your original. Throwaway repos
only."""
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import audits                                                    # noqa: E402
import copies                                                    # noqa: E402
import lab                                                       # noqa: E402
import rules                                                     # noqa: E402
from common import ROOT                                          # noqa: E402
from test_projectwork import git, make_repo                      # noqa: E402


def rmtree(path: Path) -> None:
    copies.remove_tree(path)


class CopyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="copies-"))
        self.addCleanup(rmtree, self.tmp)
        self.folder = self.tmp / "mine"
        make_repo(self.folder)
        self.root = self.tmp / "copies"
        self.toml = self.tmp / "projects.toml"
        self.toml.write_text(f"# mine\n[projects.p]\npath = '{self.folder}'\nextra_deny = []\n", encoding="utf-8")
        self.project = tomllib.loads(self.toml.read_text(encoding="utf-8"))["projects"]["p"]

    def copy(self) -> Path:
        return self.root / "p"

    def commit_in(self, repo: Path, rel: str, text: str) -> str:
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text, encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", f"change {rel}")
        return git(repo, "rev-parse", "HEAD")

    def test_where_and_view(self):
        v = copies.view("p", self.project, self.root)
        self.assertEqual(Path(v["path"]), self.copy())
        self.assertEqual(Path(v["folder"]), self.folder)
        self.assertIs(copies.view("p", v, self.root), v)                       # a view stays as it is
        app = copies.view("_claude", {"path": str(ROOT)}, self.root)
        self.assertEqual(Path(app["path"]), self.root / "_claude")              # NEXT-PLAN 7: _claude gets a copy too
        self.assertTrue(copies.is_app(app))

    def test_make_and_refresh(self):
        before = git(self.folder, "status", "--porcelain", "--untracked-files=all")
        self.assertIn("made the app's copy", copies.make("p", self.project, self.root))
        self.assertEqual((self.copy() / "core" / "x.py").read_text(encoding="utf-8"), "x = 1\n")
        self.assertEqual(copies.make("p", self.project, self.root), "")         # once
        self.assertEqual(copies.refresh("p", self.project, self.root), "")      # nothing new
        new = self.commit_in(self.folder, "core/z.py", "z = 1\n")
        self.assertIn("1 new commit", copies.refresh("p", self.project, self.root))
        self.assertEqual(git(self.copy(), "rev-parse", "HEAD"), new)            # a fast-forward
        self.assertEqual(git(self.folder, "status", "--porcelain", "--untracked-files=all"), before)

    def test_refresh_merges_next_to_work_that_waits(self):
        copies.make("p", self.project, self.root)
        self.commit_in(self.copy(), "ui/y.py", "y = 2\n")                       # the app's finished work
        self.commit_in(self.folder, "core/x.py", "x = 2\n")                     # yours, meanwhile
        self.assertIn("next to the app's work", copies.refresh("p", self.project, self.root))
        self.assertEqual((self.copy() / "core" / "x.py").read_text(encoding="utf-8"), "x = 2\n")
        self.assertEqual((self.copy() / "ui" / "y.py").read_text(encoding="utf-8"), "y = 2\n")
        self.commit_in(self.copy(), "core/x.py", "x = 3\n")
        self.commit_in(self.folder, "core/x.py", "x = 4\n")                     # the same line: refused
        head = git(self.copy(), "rev-parse", "HEAD")
        with self.assertRaises(copies.CopyError):
            copies.refresh("p", self.project, self.root)
        self.assertEqual(git(self.copy(), "rev-parse", "HEAD"), head)            # left as it was
        self.assertEqual(git(self.copy(), "status", "--porcelain"), "")

    def test_ensure_all_says_why_a_copy_is_stuck(self):
        data = self.tmp / "projects"
        self.assertEqual(len(copies.ensure_all({"p": self.project}, data, self.root)), 1)
        self.commit_in(self.copy(), "core/x.py", "x = 3\n")
        self.commit_in(self.folder, "core/x.py", "x = 4\n")
        copies.ensure_all({"p": self.project}, data, self.root)
        self.assertIn("change the same lines", copies.problem(data, "p"))
        git(self.folder, "reset", "-q", "--hard", "HEAD~1")
        copies.ensure_all({"p": self.project}, data, self.root)
        self.assertEqual(copies.problem(data, "p"), "")

    def test_a_strict_projects_data_stays_out(self):
        (self.folder / ".claude").mkdir()
        (self.folder / ".claude" / "settings.json").write_text(
            '{"permissions": {"deny": ["Read(**/*.csv)", "Read(/raw_data/**)"]}}', encoding="utf-8")
        self.commit_in(self.folder, "raw_data/a.txt", "secret\n")
        self.commit_in(self.folder, "core/t.csv", "1,2\n")
        strict = {**self.project, "privacy": "strict"}
        copies.make("p", strict, self.root)
        self.assertTrue((self.copy() / "core" / "x.py").exists())
        self.assertFalse((self.copy() / "raw_data" / "a.txt").exists())
        self.assertFalse((self.copy() / "core" / "t.csv").exists())
        self.assertEqual(git(self.copy(), "status", "--porcelain"), "")         # not seen as deleted
        self.commit_in(self.folder, "raw_data/b.txt", "more\n")
        copies.refresh("p", strict, self.root)
        self.assertFalse((self.copy() / "raw_data" / "b.txt").exists())

    def test_deny_rules_hold_for_the_copy(self):
        folder = "C:\\Projects\\Mine"
        got = rules.for_copy(["Read(//c/projects/mine/raw/**)", "Read(**/*.mat)", "Edit(//c/elsewhere/x)"],
                             folder, "C:\\Projects\\_claude\\copies\\Mine")
        self.assertIn("Read(//c/Projects/_claude/copies/Mine/raw/**)", got)
        self.assertEqual(len(got), 4)
        import claude_run
        rule = f"Read({claude_run.rule_path(self.folder)}/secret/**)"
        deny = lab.project_deny_rules(copies.view("p", {**self.project, "extra_deny": [rule]}, self.root))
        self.assertTrue(any("copies/p/secret/**" in r for r in deny), deny)

    def test_put_it_in_a_new_folder_then_update_it(self):
        copies.make("p", self.project, self.root)
        (self.copy() / audits.AUDITS).mkdir()
        (self.copy() / audits.AUDITS / "AUDIT_INDEX.md").write_text("# index\n", encoding="utf-8")
        work = self.commit_in(self.copy(), "ui/y.py", "y = 2\n")                 # the app's finished work
        self.assertEqual(copies.pending("p", self.project, self.root), 1)
        original_head = git(self.folder, "rev-parse", "HEAD")
        with self.assertRaises(copies.CopyError):                                # never your original
            copies.deliver_update("p", self.project, self.root)
        for bad in (self.folder, ROOT / "copies" / "x", self.tmp / "nope" / "x", Path("relative")):
            with self.assertRaises(copies.CopyError):
                copies.deliver_new("p", self.project, bad, self.toml, self.root)
        new = self.tmp / "mine-2"
        self.assertEqual(Path(copies.deliver_new("p", self.project, new, self.toml, self.root)), new)
        self.assertEqual(git(new, "rev-parse", "HEAD"), work)
        self.assertEqual(git(new, "remote"), "")                                 # no pointer into the app
        self.assertTrue((new / audits.AUDITS / "AUDIT_INDEX.md").exists())
        self.assertEqual(git(self.folder, "rev-parse", "HEAD"), original_head)   # your original: untouched
        reg = tomllib.loads(self.toml.read_text(encoding="utf-8"))["projects"]["p"]
        self.assertEqual((Path(reg["path"]), reg["from_app"], Path(reg["original"])), (new, True, self.folder))
        self.assertTrue(self.toml.read_text(encoding="utf-8").startswith("# mine"))   # the rest kept
        self.assertEqual(copies.pending("p", reg, self.root), 0)
        with self.assertRaises(copies.CopyError):                                # once only
            copies.deliver_new("p", reg, self.tmp / "mine-3", self.toml, self.root)
        # later: your own commit there, the app's next work, then Update my folder
        (new / "notes.db").write_text("yours\n", encoding="utf-8")               # ignored by nothing, untracked
        mine = self.commit_in(new, "core/x.py", "x = 5\n")
        copies.refresh("p", reg, self.root)
        self.assertEqual(git(self.copy(), "rev-parse", "HEAD"), mine)
        later = self.commit_in(self.copy(), "ui/y.py", "y = 3\n")
        (new / "core" / "x.py").write_text("x = 6\n", encoding="utf-8")          # not committed: refused
        with self.assertRaises(copies.CopyError):
            copies.deliver_update("p", reg, self.root)
        git(new, "checkout", "-q", "--", "core/x.py")
        self.assertEqual(Path(copies.deliver_update("p", reg, self.root)), new)
        self.assertEqual(git(new, "rev-parse", "HEAD"), later)
        self.assertEqual((new / "notes.db").read_text(encoding="utf-8"), "yours\n")
        self.assertIn("had all of it", copies.deliver_update("p", reg, self.root))

    def test_audits_in_your_folder_move_into_the_copy(self):
        audit_dir = self.folder / audits.AUDITS / "core"
        audit_dir.mkdir(parents=True)
        head = git(self.folder, "rev-parse", "HEAD")
        (audit_dir / "AUDIT.md").write_text(f"---\nscope: core\nlast_audited_commit: {head}\n---\n# core\n",
                                            encoding="utf-8")
        (self.folder / audits.AUDITS / ".gitignore").write_text("*\n", encoding="utf-8")
        copies.make("p", self.project, self.root)
        self.assertEqual(copies.take_over_audits("p", self.project, self.root), ["core"])
        self.assertEqual(copies.take_over_audits("p", self.project, self.root), [])          # once
        self.assertEqual([u.scope for u in audits.read_units(self.copy())], ["core"])

    def test_an_audit_setup_writes_on_the_copy_only(self):
        """PRODUCT.md 11.2: no audit folder, no git hooks and no CLAUDE.md note in your folder."""
        import time
        from types import SimpleNamespace
        import claude_run
        import idle_runner
        from config import DEFAULTS
        from decide import Task
        view = copies.view("p", self.project, self.root)
        copies.make("p", view, self.root)
        proposals, logs = self.tmp / "ideas" / "proposals", self.tmp / "logs"
        proposals.mkdir(parents=True)
        (proposals / "audit-setup-p.md").write_text("# Audit setup: p\nStatus: APPROVED\nKind: audit setup\nProject: p\n\n"
                                                    "## Audit units\n- `core`: the engine\n- `ui`: the screens\n",
                                                    encoding="utf-8")
        scripts = []

        def run_script(path, command, *args):
            scripts.append((Path(path), command))
            if command == "init":
                audits.init_folder(Path(path))
            return 0, ""

        def fake_run(spec, cfg, reading, **kw):
            head = git(spec.cwd, "rev-parse", "HEAD")
            for scope in ("core", "ui"):
                (spec.cwd / audits.AUDITS / scope).mkdir(parents=True, exist_ok=True)
                (spec.cwd / audits.AUDITS / scope / "AUDIT.md").write_text(
                    f"---\nscope: {scope}\nsummary: s\nlast_audited_commit: {head}\n---\n\n## Purpose\nx\n",
                    encoding="utf-8")
            return claude_run.RunResult("r1", "finished", time.time(), time.time(), exit_code=0)

        saved = (idle_runner.PROPOSALS, idle_runner.LOGS, idle_runner.projects_for, claude_run.run, audits.run_script)
        self.addCleanup(lambda: (setattr(idle_runner, "PROPOSALS", saved[0]), setattr(idle_runner, "LOGS", saved[1]),
                                 setattr(idle_runner, "projects_for", saved[2]), setattr(claude_run, "run", saved[3]),
                                 setattr(audits, "run_script", saved[4])))
        idle_runner.PROPOSALS, idle_runner.LOGS = proposals, logs
        idle_runner.projects_for = lambda opts: {"p": view}
        claude_run.run, audits.run_script = fake_run, run_script
        mine = git(self.folder, "status", "--porcelain", "--untracked-files=all")
        opts = SimpleNamespace(model=None, effort=None, force=True, test_wrap_up_after=None, test_kill_after=None)
        record = idle_runner.run_audit_task(Task("audit_setup", "p: first audits", 3,
                                                 {"project": "p", "proposal": "audit-setup-p.md"}),
                                            DEFAULTS, {"attempts": {}, "meta": {}}, None, opts)
        self.assertTrue(record["ok"], record["note"])
        self.assertEqual(Path(record["file"]), self.copy())
        self.assertEqual({p for p, _ in scripts}, {self.copy()})
        self.assertNotIn("install-hooks", [c for _, c in scripts])
        self.assertEqual([u.scope for u in audits.read_units(self.copy())], ["core", "ui"])
        self.assertEqual(git(self.folder, "status", "--porcelain", "--untracked-files=all"), mine)
        self.assertFalse((self.folder / "CLAUDE.md").exists())
        self.assertFalse((self.folder / audits.AUDITS).exists())

    def test_self_update_and_rollback(self):
        """NEXT-PLAN 7: updating the app itself saves the previous commit and rollback returns to it."""
        from unittest import mock

        rb = self.tmp / "self_rollback.json"
        before = git(self.folder, "rev-parse", "HEAD")
        with mock.patch.object(copies, "ROOT", self.folder):
            self.assertTrue(copies.is_app(self.project))
            copies.make("p", self.project, self.root)
            after = self.commit_in(self.copy(), "core/x.py", "x = 2\n")
            self.assertEqual(copies.pending("p", self.project, self.root), 1)
            copies.deliver_update("p", self.project, self.root, rollback_file=rb)
            self.assertEqual(git(self.folder, "rev-parse", "HEAD"), after)
            self.assertEqual((self.folder / "core" / "x.py").read_text(encoding="utf-8"), "x = 2\n")
            info = copies.rollback_info(rb)
            self.assertEqual(info["commit"], before)
            self.assertEqual(info["to"], after)

            # Dirty working tree refuses rollback
            (self.folder / "core" / "x.py").write_text("x = 99\n", encoding="utf-8")
            with self.assertRaises(copies.CopyError):
                copies.rollback_app(self.folder, rb)
            (self.folder / "core" / "x.py").write_text("x = 2\n", encoding="utf-8")

            # A commit made after the update refuses rollback (it would be thrown away)
            later = self.commit_in(self.folder, "core/y.py", "y = 1\n")
            with self.assertRaises(copies.CopyError):
                copies.rollback_app(self.folder, rb)
            self.assertEqual(git(self.folder, "rev-parse", "HEAD"), later)
            git(self.folder, "reset", "-q", "--hard", after)

            # Clean rollback restores the previous commit and clears rollback_file
            restored = copies.rollback_app(self.folder, rb)
            self.assertEqual(restored, before[:10])
            self.assertEqual(git(self.folder, "rev-parse", "HEAD"), before)
            self.assertEqual((self.folder / "core" / "x.py").read_text(encoding="utf-8"), "x = 1\n")
            self.assertIsNone(copies.rollback_info(rb))


if __name__ == "__main__":
    unittest.main()
