"""Step 03: copy-data on a fake v1 root in a temporary folder (never the live data)."""
import support  # noqa: F401
from support import NOW, fixed_clock

import contextlib
import hashlib
import io
import json
import os
import stat
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from thinkerer import __main__ as cli
from thinkerer.migrate import copy_data
from thinkerer.migrate.copy_data import CopyRefused

OLD_TIME = 1_600_000_000_000_000_000        # ns; the files of the fake root get distinct old times


def dead_pid() -> int:
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    return proc.pid


class Crash(BaseException):
    """A hard crash: nothing after it (not even an except OSError) runs."""


class Fake:
    """A fake v1 root: base\\v1 (the source), base\\folders\\a and s (the user's own project folders),
    base\\v2-data (the target, not made)."""

    def __init__(self, base: Path) -> None:
        self.base, self.v1, self.to = base, base / "v1", base / "v2-data"
        self.n = 0
        self.link_ok = False
        self.build()

    def put(self, rel: str, data: bytes | str = b"x", root: Path | None = None) -> Path:
        path = (root or self.v1) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
        self.n += 1
        t = OLD_TIME + self.n * 1_000_000_000
        os.utime(path, ns=(t, t))
        return path

    def js(self, rel: str, value) -> Path:
        return self.put(rel, json.dumps(value))

    def build(self) -> None:
        folders = self.base / "folders"
        a, s = folders / "a", folders / "s"
        self.put(".claude/settings.json", json.dumps({"permissions": {"deny": ["Read(/raw_data/**)"]}}), a)
        self.put(".claude_audits/config.json", json.dumps({"never_read": ["*.csv"]}), a)
        self.put(".claude/settings.json", json.dumps({"permissions": {"deny": ["Read(**/*.pem)"]}}), s)
        self.put(".claude_audits/config.json", json.dumps({"never_read": ["secret/"]}), s)
        self.put("projects.toml",
                 f"[projects.a]\npath = '{a}'\nextra_deny = [\"Read(**/*.key)\"]\n\n"
                 f"[projects.s]\npath = '{s}'\nprivacy = \"strict\"\n")
        self.put("runner/idle_runner.py", "# fake v1\n")
        self.put("runner/other.py")
        self.put("config.toml")
        self.put("PAUSE")
        self.put("extra/x.txt")
        # ideas, with a .git whose object file is read-only
        self.put("ideas/inbox.md", "- an idea\n")
        self.put("ideas/data.mat")
        self.put("ideas/note.tmp")
        self.put("ideas/plain.lock")
        self.put("ideas/.git/HEAD", "ref: refs/heads/main\n")
        self.put("ideas/.git/refs/heads/main", "0" * 40 + "\n")
        self.put("ideas/.git/index.lock")
        self.put("ideas/.git/refs/heads/main.lock")
        obj = self.put("ideas/.git/objects/ab/cdef01", b"\x00object")
        os.chmod(obj, stat.S_IREAD)
        # projects
        self.put("projects/a/MAP.md")
        self.put("projects/a/attachments/att.txt")
        self.put("projects/a/a.key")
        self.put("projects/a/raw_data/r.bin")
        self.put("projects/a/secret.csv")
        self.put("projects/s/MAP.md")
        self.put("projects/s/results.json", "{}")
        self.put("projects/s/attachments/x.pdf")
        self.put("projects/s/c.pem")
        self.put("projects/s/secret/k.txt")
        # lab
        self.js("lab/a-1/item.json", {"project": "a", "kind": "repo"})
        self.js("lab/a-1/rules.json", {"rules": {"never_read": ["private/"], "privacy": "normal"}})
        self.put("lab/a-1/PROGRESS.md")
        self.put("lab/a-1/progress.csv")
        self.put("lab/a-1/repo/src/code.py")
        self.put("lab/a-1/repo/src/k.key")
        self.put("lab/a-1/repo/raw_data/x.bin")
        self.put("lab/a-1/app/private/p.txt")
        self.js("lab/s-1/item.json", {"project": "s", "kind": "repo"})
        self.put("lab/s-1/repo/code.py")
        self.put("lab/s-1/repo/more.py")
        self.js("lab/s-home/item.json", {"home": str(s)})
        self.put("lab/s-home/app/x.py")
        self.put("lab/s-requests/r.json", "{}")
        self.js("lab/own-strict/item.json", {"kind": "app"})
        self.js("lab/own-strict/rules.json", {"rules": {"privacy": "strict"}})
        self.put("lab/own-strict/app/x.py")
        self.js("lab/free/item.json", {"kind": "app"})
        self.put("lab/free/app/code.py")
        self.put("lab/free/app/ok.csv")
        self.put("lab/free/app/x.mat")
        self.put("lab/free/app/y.gcf")
        self.put("lab/free/app/t.tmp")
        self.put("lab/free/app/node_modules/m.js")
        self.put("lab/free/app/node_modules/deep/n.js")
        self.put("lab/free/app/env1/pyvenv.cfg")
        self.put("lab/free/app/env1/lib.py")
        self.put("lab/free/app/__pycache__/c.pyc")
        self.put("lab/free/app/.build-cache/z")
        # copies
        self.put("copies/a/code.py")
        self.put("copies/a/raw_data/q.bin")
        self.put("copies/s/code.py")
        # state and logs
        self.js("state/lock.json", {"pid": dead_pid(), "started": 1})
        for name in ("reply.lock", "current_run.json", "current_reply.json", "gate.json", "agy-gate.json",
                     "gate-1.json", "settings-x.json", "run-settings.json", "agy-run-settings.json",
                     "phone/key", "sub/gate.json", "sub/phone/key", "settings.json", "usage.json", "sub/keep.json"):
            self.put("state/" + name, "{}")
        self.put("logs/run.log", "log\n")
        outside = self.base / "outside"
        self.put("secret.txt", "outside", outside)
        try:
            os.symlink(outside, self.v1 / "ideas" / "linkdir", target_is_directory=True)
            self.link_ok = True
        except (OSError, NotImplementedError, AttributeError):
            if os.name == "nt":                      # no right to make symbolic links: a junction does as well
                made = subprocess.run(["cmd", "/c", "mklink", "/J", str(self.v1 / "ideas" / "linkdir"), str(outside)],
                                      capture_output=True)
                self.link_ok = made.returncode == 0

    def copy(self, **kw):
        return copy_data.run(self.v1, self.to, code=support.CODE, clock=fixed_clock(), **kw)

    def has(self, rel: str) -> bool:
        return os.path.lexists(self.to / rel)

    def text(self, rel: str) -> str:
        return (self.to / rel).read_text(encoding="utf-8")


def snapshot(root: Path) -> dict:
    """Every name under root; for files (size, st_mtime_ns, sha256), for links their target."""
    out = {}
    for dirpath, dirs, names in os.walk(root):
        for n in dirs:
            out[os.path.relpath(os.path.join(dirpath, n), root)] = "dir"
        for n in names:
            p = os.path.join(dirpath, n)
            rel = os.path.relpath(p, root)
            if os.path.islink(p):
                out[rel] = ("link", os.readlink(p))
                continue
            st = os.stat(p)
            with open(p, "rb") as f:
                out[rel] = (st.st_size, st.st_mtime_ns, hashlib.sha256(f.read()).hexdigest())
    return out


@contextlib.contextmanager
def read_only(root: Path):
    """Make every file under root read-only (and, where it means anything, every folder)."""
    changed = []
    for dirpath, dirs, names in os.walk(root):
        for n in names:
            p = os.path.join(dirpath, n)
            if not os.path.islink(p):
                mode = os.stat(p).st_mode
                os.chmod(p, mode & ~0o222)
                changed.append((p, mode))
        if os.name != "nt":
            for n in dirs:
                p = os.path.join(dirpath, n)
                if not os.path.islink(p):
                    changed.append((p, os.stat(p).st_mode))
    if os.name != "nt":
        for p, mode in list(changed):
            if os.path.isdir(p):
                os.chmod(p, 0o555)
    try:
        yield
    finally:
        for p, mode in reversed(changed):
            os.chmod(p, mode)


class Base(unittest.TestCase):
    def setUp(self):
        manager = support.temp_root()
        self.base = manager.__enter__()
        self.addCleanup(manager.__exit__, None, None, None)
        self.f = Fake(self.base)
        self.to = self.f.to


class SourceTests(Base):
    def test_the_source_is_never_written_even_when_read_only(self):
        """Step 03: bytes, size, st_mtime_ns and names of the source are the same after, with it read-only."""
        before = snapshot(self.f.v1)
        with read_only(self.f.v1):
            result = self.f.copy()
        self.assertGreater(result.files, 20)
        self.assertEqual(snapshot(self.f.v1), before)

    def test_copied_files_are_byte_for_byte_with_their_times(self):
        """Step 03: what is copied has the same bytes and modification time."""
        self.f.copy()
        for rel in ("ideas/inbox.md", "projects/a/MAP.md", "lab/free/app/ok.csv", "state/settings.json",
                    "logs/run.log", "projects.toml", "ideas/.git/objects/ab/cdef01", "state/sub/keep.json"):
            src, dst = self.f.v1 / rel, self.to / rel
            self.assertEqual(dst.read_bytes(), src.read_bytes(), rel)
            self.assertEqual(os.stat(dst).st_mtime_ns, os.stat(src).st_mtime_ns, rel)

    def test_only_the_listed_top_entries_are_copied(self):
        """Step 03: nothing else at the top (not runner, config.toml, PAUSE of v1, extra); copies only on request."""
        self.f.copy()
        top = {p.name for p in self.to.iterdir()}
        self.assertEqual(top, {"ideas", "projects", "lab", "state", "logs", "projects.toml", "PAUSE", "COPIED.md"})
        self.assertIn("never runs live work", self.f.text("PAUSE"))

    def test_missing_optional_folders_and_projects_toml_are_skipped(self):
        """Step 03: any optional folder or projects.toml missing in --from is simply skipped."""
        for rel in ("logs", "lab", "projects", "state"):
            import shutil
            shutil.rmtree(self.f.v1 / rel, onerror=lambda f, p, e: (os.chmod(p, stat.S_IWRITE), f(p)))
        (self.f.v1 / "projects.toml").unlink()
        result = self.f.copy()
        self.assertEqual({p.name for p in self.to.iterdir()}, {"ideas", "PAUSE", "COPIED.md"})
        self.assertEqual(set(result.rows), {"ideas"})

    def test_git_folders_come_whole(self):
        """Step 03: .git folders are copied whole (a read-only object file too), except git's lock files."""
        self.f.copy()
        self.assertEqual(self.f.text("ideas/.git/HEAD"), "ref: refs/heads/main\n")
        self.assertTrue(self.f.has("ideas/.git/objects/ab/cdef01"))
        self.assertTrue(self.f.has("ideas/.git/refs/heads/main"))

    def test_a_real_git_repository_still_works_in_the_copy(self):
        """Step 03: `git -C <copy>\\ideas log` works, with a git lock file left in the source."""
        probe = support.git("--version")
        if probe is None or probe.returncode != 0:
            self.skipTest("git isn't available")
        ideas = self.f.v1 / "ideas"
        for name in (".git", "inbox.md"):          # start the fake's ideas over with a real repository
            target = ideas / name
            if target.is_dir():
                import shutil
                shutil.rmtree(target, onerror=lambda f, p, e: (os.chmod(p, stat.S_IWRITE), f(p)))
        (ideas / "data.mat").unlink()
        self.assertEqual(support.git("init", "-q", cwd=ideas).returncode, 0)
        (ideas / "inbox.md").write_text("- idea\n", encoding="utf-8")
        support.git("add", "-A", cwd=ideas)
        done = support.git("-c", "user.name=t", "-c", "user.email=t@localhost", "commit", "-q", "-m", "first", cwd=ideas)
        self.assertEqual(done.returncode, 0, done.stderr)
        (ideas / ".git" / "index.lock").write_bytes(b"")
        self.f.copy()
        log = support.git("log", "--oneline", cwd=self.to / "ideas")
        self.assertEqual(log.returncode, 0, log.stderr)
        self.assertIn("first", log.stdout)
        self.assertFalse(self.f.has("ideas/.git/index.lock"))


class SkipRuleTests(Base):
    def test_mat_and_gcf_files(self):
        """Step 03: .mat and .gcf files are skipped everywhere."""
        self.f.copy()
        for rel in ("ideas/data.mat", "lab/free/app/x.mat", "lab/free/app/y.gcf"):
            self.assertFalse(self.f.has(rel), rel)
        self.assertTrue(self.f.has("lab/free/app/ok.csv"))

    def test_virtual_environments_by_pyvenv_cfg(self):
        """Step 03: a folder holding pyvenv.cfg is skipped, whatever its name."""
        self.f.copy()
        self.assertFalse(self.f.has("lab/free/app/env1"))
        self.assertTrue(self.f.has("lab/free/app/code.py"))

    def test_node_modules_build_cache_and_pycache(self):
        """Step 03: node_modules, .build-cache and __pycache__ folders are skipped."""
        self.f.copy()
        for rel in ("node_modules", ".build-cache", "__pycache__"):
            self.assertFalse(self.f.has("lab/free/app/" + rel), rel)

    def test_tmp_files(self):
        """Step 03: *.tmp files are skipped."""
        self.f.copy()
        self.assertFalse(self.f.has("ideas/note.tmp"))
        self.assertFalse(self.f.has("lab/free/app/t.tmp"))

    def test_git_lock_files_only_inside_git(self):
        """Step 03: .git\\index.lock and any *.lock inside .git are skipped; a *.lock elsewhere is copied."""
        self.f.copy()
        self.assertFalse(self.f.has("ideas/.git/index.lock"))
        self.assertFalse(self.f.has("ideas/.git/refs/heads/main.lock"))
        self.assertTrue(self.f.has("ideas/plain.lock"))

    def test_links_are_skipped_not_followed(self):
        """Step 03: symbolic links and junctions are never followed, and listed as skipped."""
        if not self.f.link_ok:
            self.skipTest("can't make symbolic links here")
        self.f.copy()
        self.assertFalse(self.f.has("ideas/linkdir"))
        self.assertIn("ideas\\linkdir", self.f.text("COPIED.md"))
        self.assertNotIn("outside", " ".join(str(p) for p in self.to.rglob("*")))

    def test_state_runtime_files_in_state_and_its_subfolders(self):
        """Step 03: v1's runtime files in state\\ (and subfolders) are skipped; other state files are kept."""
        self.f.copy()
        for name in ("lock.json", "reply.lock", "current_run.json", "current_reply.json", "gate.json",
                     "agy-gate.json", "gate-1.json", "settings-x.json", "run-settings.json",
                     "agy-run-settings.json", "sub/gate.json"):
            self.assertFalse(self.f.has("state/" + name), name)
        for name in ("settings.json", "usage.json", "sub/keep.json"):
            self.assertTrue(self.f.has("state/" + name), name)

    def test_state_stash_folder(self):
        """Step 114: what is moved out of a run's folder is in no copy."""
        for rel in ("state/stash/1-ab/0", "state/stash/1-ab/list.json"):
            (self.f.v1 / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.f.v1 / rel).write_text("mine", encoding="utf-8")
        self.f.copy()
        self.assertFalse(self.f.has("state/stash"))

    def test_state_phone_folder(self):
        """Step 03: the whole state\\phone\\ folder (the pairing key) is skipped."""
        self.f.copy()
        self.assertFalse(self.f.has("state/phone"))
        self.assertFalse(self.f.has("state/sub/phone"))

    def test_project_data_rules_apply_in_projects_and_copies(self):
        """Step 03: a project's extra_deny, its settings.json deny and its audits never_read skip files."""
        self.f.copy(with_copies=True)
        self.assertTrue(self.f.has("projects/a/MAP.md"))
        for rel in ("projects/a/a.key", "projects/a/raw_data/r.bin", "projects/a/secret.csv", "copies/a/raw_data/q.bin"):
            self.assertFalse(self.f.has(rel), rel)
        self.assertTrue(self.f.has("copies/a/code.py"))

    def test_project_rules_hold_in_lab_items_of_that_project_even_under_app_and_repo(self):
        """Step 03: a lab item naming the project gets its rules, rooted at the work folder, app\\ and repo\\."""
        self.f.copy()
        self.assertTrue(self.f.has("lab/a-1/repo/src/code.py"))
        self.assertTrue(self.f.has("lab/a-1/PROGRESS.md"))
        self.assertFalse(self.f.has("lab/a-1/repo/src/k.key"))       # **/*.key
        self.assertFalse(self.f.has("lab/a-1/repo/raw_data/x.bin"))        # /raw_data/** rooted at repo\
        self.assertFalse(self.f.has("lab/a-1/progress.csv"))         # *.csv from the audits

    def test_work_item_never_read_from_rules_json(self):
        """Step 03: the never_read of lab\\<slug>\\rules.json (nested under "rules") skips files in the work folder."""
        self.f.copy()
        self.assertFalse(self.f.has("lab/a-1/app/private/p.txt"))
        self.assertTrue(self.f.has("lab/a-1/rules.json"))

    def test_a_never_read_folder_holds_at_any_depth_and_a_file_in_its_place(self):
        """Step 03 (E09): `private/` is any folder of that name, as in Claude Code; `notes/plan.txt` is that one file."""
        self.f.js("lab/free/rules.json", {"rules": {"never_read": ["private/", "notes/plan.txt"]}})
        for rel in ("src/private/p.txt", "notes/plan.txt", "src/notes/plan.txt"):
            self.f.put(f"lab/free/app/{rel}")
        self.f.copy()
        self.assertEqual([self.f.has(f"lab/free/app/{rel}") for rel in
                          ("src/private/p.txt", "notes/plan.txt", "src/notes/plan.txt")], [False, False, True])

    def test_strict_work_item_is_skipped_whole(self):
        """Step 03: a work item whose rules.json says rules.privacy == "strict" is skipped whole."""
        self.f.copy()
        self.assertFalse(self.f.has("lab/own-strict"))
        self.assertTrue(self.f.has("lab/free"))

    def test_strict_project_work_by_project_and_by_home(self):
        """Step 03: every lab item naming a strict project (by project or by home) is skipped whole."""
        self.f.copy()
        self.assertFalse(self.f.has("lab/s-1"))
        self.assertFalse(self.f.has("lab/s-home"))

    def test_strict_project_requests_and_attachments(self):
        """Step 03: lab\\<name>-requests\\ and projects\\<name>\\attachments\\ of a strict project are skipped."""
        self.f.copy()
        self.assertFalse(self.f.has("lab/s-requests"))
        self.assertFalse(self.f.has("projects/s/attachments"))
        self.assertTrue(self.f.has("projects/a/attachments/att.txt"))

    def test_strict_project_notes_are_copied_with_data_rules_applied(self):
        """Step 03: projects\\<strict>\\ otherwise is copied, with its data rules applied."""
        self.f.copy()
        self.assertTrue(self.f.has("projects/s/MAP.md"))
        self.assertTrue(self.f.has("projects/s/results.json"))
        self.assertFalse(self.f.has("projects/s/c.pem"))
        self.assertFalse(self.f.has("projects/s/secret/k.txt"))

    def test_copies_only_with_the_flag_and_never_a_strict_projects(self):
        """Step 03: --with-copies copies copies\\a\\ but never copies\\s\\; without it copies\\ isn't copied."""
        self.f.copy()
        self.assertFalse(self.f.has("copies"))
        self.assertIn("--with-copies", self.f.text("COPIED.md"))
        self.f.copy(with_copies=True)
        self.assertTrue(self.f.has("copies/a/code.py"))
        self.assertFalse(self.f.has("copies/s"))
        self.assertIn("copies\\s\\", self.f.text("COPIED.md"))

    def test_a_broken_projects_toml_stops_the_copy(self):
        """Step 03: if projects.toml can't be read, strict projects can't be told apart: nothing is copied."""
        self.f.put("projects.toml", "[projects.a\n")
        with self.assertRaises(CopyRefused):
            self.f.copy()
        self.assertFalse(self.to.exists())
        self.assertEqual([p.name for p in self.base.iterdir() if p.name.startswith("v2-data")], [])


class FinishTests(Base):
    def test_pause_and_copied_md_are_written(self):
        """Step 03: PAUSE (dry runs only) and COPIED.md are written."""
        self.f.copy()
        self.assertIn("never runs live work", self.f.text("PAUSE"))
        self.assertTrue(self.f.has("COPIED.md"))

    def test_copied_md_names_each_skip_with_its_reason(self):
        """Step 03: COPIED.md lists each skip with its reason, relative to the copy, one line per folder."""
        self.f.copy()
        text = self.f.text("COPIED.md")
        self.assertIn("with copies: no", text)
        self.assertNotIn(str(self.base), text)
        for expected in ("lab\\s-1\\  (strict project s", "lab\\s-home\\  (strict project s",
                         "lab\\s-requests\\  (strict project s", "projects\\s\\attachments\\  (strict project s",
                         "lab\\own-strict\\  (strict work item",
                         "projects\\a\\a.key  (data rule **/*.key of project a)",
                         "projects\\a\\secret.csv", "lab\\a-1\\app\\private\\p.txt  (data rule /private/** of this work item)",
                         "lab\\free\\app\\x.mat", "(.mat files are never copied)", "ideas\\data.mat",
                         "state\\lock.json  (v1 runtime file (lock.json))", "state\\phone\\  (state\\phone holds",
                         "lab\\free\\app\\node_modules\\  (node_modules, never copied; 2 files)",
                         "lab\\free\\app\\env1\\  (a virtual environment", "__pycache__", ".build-cache",
                         "ideas\\.git\\index.lock  (git's own lock file)", "ideas\\note.tmp  (*.tmp)"):
            self.assertIn(expected, text)
        self.assertEqual(sum("node_modules" in line for line in text.splitlines()), 1)
        self.assertFalse(any("s-1\\repo" in line for line in text.splitlines()))       # a folder is one line
        self.assertIn("| ideas\\ |", text)
        self.assertIn("| projects.toml |", text)

    def test_second_run_replaces_the_copy(self):
        """Step 03: running twice replaces the copy: a file gone from the source is gone from the copy."""
        self.f.copy()
        self.assertTrue(self.f.has("ideas/inbox.md"))
        (self.f.v1 / "ideas" / "inbox.md").unlink()
        self.f.put("ideas/new.md", "new")
        (self.to / "stray.txt").write_text("not in the source", encoding="utf-8")
        result = self.f.copy()
        self.assertFalse(self.f.has("ideas/inbox.md"))
        self.assertFalse(self.f.has("stray.txt"))
        self.assertEqual(self.f.text("ideas/new.md"), "new")
        self.assertEqual(sorted(p.name for p in self.base.iterdir()), ["folders", "outside", "v1", "v2-data"])
        self.assertIn("copied", result.summary())

    def test_an_empty_existing_target_is_accepted(self):
        """Step 03: --to may be an empty folder."""
        self.to.mkdir()
        self.f.copy()
        self.assertTrue(self.f.has("COPIED.md"))

    def test_a_crash_during_the_copy_leaves_the_earlier_copy(self):
        """Step 03: a crash during the copy (patched copy2) leaves the earlier copy exactly as it was."""
        self.f.copy()
        before = snapshot(self.to)
        self.f.put("ideas/new.md", "new")
        real, calls = copy_data.shutil.copy2, []

        def flaky(src, dst, **kw):
            calls.append(src)
            if len(calls) == 6:
                raise RuntimeError("disk on fire")
            return real(src, dst, **kw)

        with mock.patch("shutil.copy2", side_effect=flaky), self.assertRaises(RuntimeError):
            self.f.copy()
        self.assertEqual(snapshot(self.to), before)
        self.assertEqual(sorted(p.name for p in self.base.iterdir()), ["folders", "outside", "v1", "v2-data"])

    def test_an_os_error_during_the_copy_is_a_refusal_with_the_earlier_copy_kept(self):
        """Step 03: a file that can't be read stops the copy with a message; the earlier copy stays."""
        self.f.copy()
        before = snapshot(self.to)
        with mock.patch("shutil.copy2", side_effect=PermissionError("locked")), self.assertRaises(CopyRefused) as c:
            self.f.copy()
        self.assertIn("earlier copy is untouched", str(c.exception))
        self.assertEqual(snapshot(self.to), before)

    def _rename_that(self, fail_on: int, error):
        real, calls = os.rename, []

        def rename(src, dst, *a, **kw):
            calls.append((src, dst))
            if len(calls) == fail_on:
                raise error
            return real(src, dst, *a, **kw)

        return mock.patch("os.rename", side_effect=rename)

    def test_a_crash_between_the_two_renames_leaves_old_alone_and_the_next_run_recovers(self):
        """Step 03: a crash after to -> to.old leaves only to.old; the next run renames it back first and succeeds."""
        self.f.copy()
        self.f.put("ideas/new.md", "new")
        old = self.to.with_name("v2-data.old")
        with self._rename_that(2, Crash()), self.assertRaises(Crash):
            self.f.copy()
        self.assertFalse(self.to.exists())
        self.assertTrue((old / "COPIED.md").is_file())
        self.assertTrue((old / "ideas" / "inbox.md").is_file())
        self.assertFalse((old / "ideas" / "new.md").exists())
        result = self.f.copy()
        self.assertTrue(self.f.has("ideas/new.md"))
        self.assertFalse(old.exists())
        self.assertFalse(self.to.with_name("v2-data.partial").exists())
        self.assertGreater(result.files, 10)

    def test_a_crash_with_to_old_and_a_failing_copy_still_restores_the_earlier_copy(self):
        """Step 03: after that crash, a next run whose copy fails leaves the earlier copy back under --to."""
        self.f.copy()
        before = snapshot(self.to)
        with self._rename_that(2, Crash()), self.assertRaises(Crash):
            self.f.copy()
        with mock.patch("shutil.copy2", side_effect=RuntimeError("boom")), self.assertRaises(RuntimeError):
            self.f.copy()
        self.assertEqual(snapshot(self.to), before)

    def test_a_failed_second_rename_puts_the_earlier_copy_back(self):
        """Step 03: if partial -> to fails, to.old is renamed back to --to, and the run is refused."""
        self.f.copy()
        before = snapshot(self.to)
        with self._rename_that(2, PermissionError("busy")), self.assertRaises(CopyRefused):
            self.f.copy()
        self.assertEqual(snapshot(self.to), before)
        self.assertEqual(sorted(p.name for p in self.base.iterdir()), ["folders", "outside", "v1", "v2-data"])

    def test_a_locked_target_fails_before_anything_is_deleted(self):
        """Step 03: if to can't be renamed to to.old (a file in it is locked), nothing is lost."""
        self.f.copy()
        before = snapshot(self.to)
        with self._rename_that(1, PermissionError("locked")), self.assertRaises(CopyRefused):
            self.f.copy()
        self.assertEqual(snapshot(self.to), before)
        self.assertEqual(sorted(p.name for p in self.base.iterdir()), ["folders", "outside", "v1", "v2-data"])

    def test_leftover_partial_and_old_are_removed(self):
        """Step 03: a leftover .partial (or .old beside a whole --to) is removed before the copy."""
        self.f.copy()
        partial, old = self.to.with_name("v2-data.partial"), self.to.with_name("v2-data.old")
        for folder in (partial, old):
            (folder / "x").mkdir(parents=True)
            (folder / "x" / "f.txt").write_text("x", encoding="utf-8")
        self.f.copy()
        self.assertFalse(partial.exists())
        self.assertFalse(old.exists())


class RefusalTests(Base):
    def refused(self, source=None, to=None, **kw):
        before = sorted(p.name for p in self.base.iterdir())
        snap = snapshot(self.f.v1)
        with self.assertRaises(CopyRefused) as c:
            copy_data.run(source or self.f.v1, to or self.to, code=support.CODE, clock=fixed_clock(), **kw)
        self.assertEqual(sorted(p.name for p in self.base.iterdir()), before)      # nothing written
        self.assertEqual(snapshot(self.f.v1), snap)
        return str(c.exception)

    def test_to_a_non_empty_folder_without_copied_md(self):
        """Step 03: --to non-empty without COPIED.md is refused and left alone."""
        self.to.mkdir()
        (self.to / "precious.txt").write_text("mine", encoding="utf-8")
        self.assertIn("COPIED.md", self.refused())
        self.assertEqual((self.to / "precious.txt").read_text(encoding="utf-8"), "mine")

    def test_to_a_file(self):
        """Step 03: --to that is a file is refused."""
        self.to.write_text("a file", encoding="utf-8")
        self.refused()

    def test_to_the_source_or_inside_it(self):
        """Step 03: --to the source, one of its data folders, or elsewhere inside it is refused."""
        for to in (self.f.v1, self.f.v1 / "ideas", self.f.v1 / "state" / "x", self.f.v1 / "runner",
                   self.f.v1 / "other" / "data", self.f.v1 / "v2-data" / "deeper"):
            with self.subTest(to=to):
                self.refused(to=to)

    def test_to_v2_data_inside_the_source_is_accepted(self):
        """Step 03: <from>\\v2-data is the one place inside --from that is allowed."""
        target = self.f.v1 / "v2-data"
        copy_data.run(self.f.v1, target, code=support.CODE, clock=fixed_clock())
        self.assertTrue((target / "COPIED.md").is_file())

    def test_from_inside_to(self):
        """Step 03: --from inside --to is refused."""
        self.refused(to=self.base)

    def test_to_the_code_folder(self):
        """Step 03: --to the code folder (or inside it) can't be a data folder."""
        self.refused(to=support.CODE)
        self.refused(to=support.CODE / "x")

    def test_from_without_runner_or_ideas(self):
        """Step 03: --from must hold runner\\idle_runner.py and ideas\\."""
        plain = self.base / "plain"
        (plain / "ideas").mkdir(parents=True)
        self.assertIn("v1's folder", self.refused(source=plain))
        (self.f.v1 / "runner" / "idle_runner.py").unlink()
        self.assertIn("v1's folder", self.refused())
        self.assertIn("v1's folder", self.refused(source=self.base / "missing"))

    def test_v1_lock_held_by_a_live_process(self):
        """Step 03: v1's state\\lock.json with a live PID younger than 3 hours is refused."""
        self.f.js("state/lock.json", {"pid": os.getpid(), "started": NOW - 60})
        self.assertIn("v1 is running a pass", self.refused())

    def test_an_old_or_dead_lock_is_not_a_reason_to_refuse(self):
        """Step 03: a lock older than 3 hours, or with a dead PID, doesn't stop the copy."""
        self.f.js("state/lock.json", {"pid": os.getpid(), "started": NOW - 4 * 3600})
        self.f.copy()
        self.f.js("state/lock.json", {"pid": dead_pid(), "started": NOW - 60})
        self.f.copy()
        self.f.put("state/lock.json", "garbage")
        self.f.copy()


class CommandLineTests(Base):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = cli.main(list(argv))
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue(), err.getvalue()

    def test_success_prints_one_line_with_counts_and_exits_0(self):
        """Step 03: a good copy exits 0 and prints one line of counts."""
        code, out, err = self.run_cli("copy-data", "--from", str(self.f.v1), "--to", str(self.to))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(len(out.strip().splitlines()), 1)
        self.assertRegex(out, r"copied \d+ files \(")
        self.assertTrue(self.f.has("COPIED.md"))

    def test_a_refusal_prints_why_to_stderr_and_exits_1(self):
        """Step 03: a refusal prints why to stderr, exits 1 and writes nothing."""
        self.to.mkdir()
        (self.to / "keep.txt").write_text("x", encoding="utf-8")
        code, out, err = self.run_cli("copy-data", "--from", str(self.f.v1), "--to", str(self.to))
        self.assertEqual((code, out), (1, ""))
        self.assertIn("COPIED.md", err)

    def test_a_live_lock_refuses_through_the_command(self):
        """Step 03: v1's live lock refuses through the command line too."""
        import time
        self.f.js("state/lock.json", {"pid": os.getpid(), "started": time.time() - 60})
        code, _out, err = self.run_cli("copy-data", "--from", str(self.f.v1), "--to", str(self.to))
        self.assertEqual(code, 1)
        self.assertIn("running a pass", err)
        self.assertFalse(self.to.exists())

    def test_with_copies_flag(self):
        """Step 03: --with-copies reaches the copy."""
        self.run_cli("copy-data", "--from", str(self.f.v1), "--to", str(self.to), "--with-copies")
        self.assertTrue(self.f.has("copies/a/code.py"))
        self.assertFalse(self.f.has("copies/s"))


class SizeTests(unittest.TestCase):
    def test_the_modules_are_small(self):
        """Step 03: copy_data.py stays well under the 1,500-line limit."""
        path = Path(copy_data.__file__)
        self.assertLess(len(path.read_text(encoding="utf-8").splitlines()), 450)


if __name__ == "__main__":
    unittest.main()
