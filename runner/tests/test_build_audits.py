"""Audits during builds (SPEC.md 5.8, part 1, the user's decisions of 2026-12-11): the unit rule, the
two pins, a lab copy's audit state, pinning after a step, the second check, a copy of a project
taking that project's audits, the CLAUDE.md note, and where audit work sits in the queue."""
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import audits                                                    # noqa: E402
import lab                                                       # noqa: E402
from config import DEFAULTS                                      # noqa: E402
from tasks import Item, Proposal, Step, Progress, plan_execute, plan_tasks, plan_verify  # noqa: E402


def lines(n: int) -> str:
    return "".join(f"x{i} = {i}\n" for i in range(n))


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def commit(root: Path, message: str = "c") -> str:
    lab.git(root, "add", "-A")
    lab.git(root, "commit", "-q", "--allow-empty", "-m", message)
    return lab.head(root)


def audit(root: Path, scope: str, sha: str, verified: str | None = None, body: str = "## Purpose\nx\n") -> Path:
    path = root / ".claude_audits" / scope / "AUDIT.md"
    pins = f"last_audited_commit: {sha}\n" + (f"last_verified_commit: {verified}\n" if verified else "")
    write(root, f".claude_audits/{scope}/AUDIT.md", f"---\nscope: {scope}\nsummary: s\n{pins}---\n\n{body}")
    return path


class TempRepo(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="buildaudits-"))
        self.root = self.tmp / "work"
        self.root.mkdir()
        lab.git(self.root, "init", "-q")
        audits.init_folder(self.root)
        self.baseline = commit(self.root, "baseline: new app")       # empty, like a new app's

    def tearDown(self):
        subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", str(self.tmp)], capture_output=True)


class UnitRuleTests(TempRepo):
    def test_top_folders_and_big_inner_folders(self):
        files = {"main.py": 400, "small.py": 20, "pkg/a.py": 100, "pkg/b.py": 100, "pkg/sub/c.py": 200,
                 "pkg/sub/d.py": 150, "pkg/tiny/e.py": 10, "pkg/tiny/f.py": 10, "pkg/one/g.py": 900,
                 "tests/test_a.py": 50}
        # pkg/tiny is too small, pkg/one has a single module; a big top-level file is its own unit
        self.assertEqual(audits.units_by_rule(files), ["main.py", "pkg", "pkg/sub", "tests"])

    def test_a_folder_holding_only_one_subfolder_hands_its_place_down(self):
        files = {"src/app/a.py": 200, "src/app/b.py": 200, "src/app/ui/c.py": 300, "src/app/ui/d.py": 10}
        self.assertEqual(audits.units_by_rule(files), ["src/app", "src/app/ui"])

    def test_code_files_skip_docs_hidden_vendored_and_test_data(self):
        write(self.root, "a.py", "x = 1\ny = 2")                      # no newline at the end: still 2 lines
        write(self.root, "app/x.js", "let a;\n")
        for rel in ("docs/readme.md", ".github/x.py", "vendor/v.js", "tests/fixtures/page.html"):
            write(self.root, rel, "x\n")
        commit(self.root)
        self.assertEqual(audits.code_files(self.root), {"a.py": 2, "app/x.js": 1})


class PinTests(TempRepo):
    def test_set_pins_replaces_and_adds(self):
        path = audit(self.root, "pkg", "old")
        self.assertTrue(audits.set_pins(path, audited="new", verified="v1"))
        fm = audits.parse_frontmatter(path.read_text(encoding="utf-8"))
        self.assertEqual((fm["last_audited_commit"], fm["last_verified_commit"]), ("new", "v1"))
        self.assertIn("## Purpose", path.read_text(encoding="utf-8"))
        write(self.root, "plain.md", "no frontmatter\n")
        self.assertFalse(audits.set_pins(self.root / "plain.md", audited="x"))


class LabStateTests(TempRepo):
    def test_missing_by_rule_then_current_then_stale(self):
        write(self.root, "pkg/a.py", lines(200))
        write(self.root, "pkg/b.py", lines(200))
        head = commit(self.root, "step 01")
        self.assertEqual(audits.lab_state(self.root, self.baseline)["missing"], ["pkg"])
        audit(self.root, "pkg", head)
        self.assertEqual(audits.lab_state(self.root, self.baseline),
                         {"missing": [], "stale": [], "unverified": ["pkg"]})   # new code: never checked
        write(self.root, "pkg/a.py", lines(210))
        commit(self.root, "step 02")
        state = audits.lab_state(self.root, self.baseline)
        self.assertEqual((state["stale"], state["unverified"]), (["pkg"], []))  # refreshed before it's checked
        self.assertEqual(audits.lab_state(self.root, self.baseline, wanted=["pkg", "lib"])["missing"], ["lib"])

    def test_a_step_gets_the_audits_it_updated_pinned_but_not_one_already_behind(self):
        write(self.root, "pkg/a.py", lines(300))
        write(self.root, "tests/t.py", lines(10))
        head = commit(self.root, "step 01")
        audit(self.root, "pkg", head)
        audit(self.root, "tests", head)
        write(self.root, "tests/t.py", lines(20))
        commit(self.root, "step 02: tests changed, its audit not updated")
        before = audits.snapshot(self.root)
        # step 03 changes pkg and both audits, and starts a new folder with its audit
        write(self.root, "pkg/a.py", lines(320))
        audit(self.root, "pkg", head, body="## Purpose\nupdated\n")
        audit(self.root, "tests", head, body="## Purpose\nupdated too\n")
        write(self.root, "lib/x.py", lines(5))
        audit(self.root, "lib", "pending")
        new = commit(self.root, "step 03")
        self.assertEqual(sorted(audits.repin_after_step(self.root, before, new)), ["lib", "pkg"])
        stale = {u.scope: u.stale for u in audits.read_units(self.root)}
        self.assertEqual(stale, {"lib": False, "pkg": False, "tests": True})

    def test_verify_due(self):
        write(self.root, "pkg/a.py", lines(300))
        head = commit(self.root)
        unit = audits.Unit("pkg", Path("x"), head, "", False)
        self.assertTrue(audits.verify_due(self.root, unit))                       # never checked
        unit.verified = head
        self.assertFalse(audits.verify_due(self.root, unit))                      # checked, unchanged since
        write(self.root, "pkg/a.py", lines(310))
        commit(self.root)
        self.assertTrue(audits.verify_due(self.root, unit))                       # changed since its check
        self.assertFalse(audits.verify_due(self.root, unit, days=30))             # ...but checked recently
        self.assertTrue(audits.verify_due(self.root, unit, days=30, now=time.time() + 31 * 86400))
        self.assertFalse(audits.verify_due(self.root, audits.Unit("pkg", Path("x"), head, "", False),
                                           since=lab.head(self.root)))            # the work never touched it

    def test_check_project_lists_never_checked_first(self):
        write(self.root, "a/x.py", lines(10))
        write(self.root, "b/y.py", lines(10))
        head = commit(self.root)
        audit(self.root, "a", head, verified=head)
        audit(self.root, "b", head)
        write(self.root, "a/x.py", lines(12))
        head2 = commit(self.root)
        audits.set_pins(self.root / ".claude_audits" / "a" / "AUDIT.md", audited=head2)
        pa = audits.check_project("p", {"path": str(self.root)}, verify_days=0)
        self.assertEqual((pa.stale, pa.due), ([], ["b", "a"]))
        self.assertEqual(audits.check_project("p", {"path": str(self.root)}).due, [])   # not asked


class CopyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="buildaudits-"))
        self.project = self.tmp / "proj"
        self.project.mkdir()
        lab.git(self.project, "init", "-q")
        write(self.project, "pkg/a.py", lines(300))
        write(self.project, "tests/t.py", lines(10))
        head = commit(self.project)
        audits.init_folder(self.project)
        write(self.project, ".claude_audits/config.json", '{"never_read": ["data/**"]}')
        audit(self.project, "pkg", head, verified=head)
        audit(self.project, "tests", head)
        write(self.project, "tests/t.py", lines(20))
        commit(self.project)                                              # tests' audit is now behind
        self.projects = {"proj": {"path": str(self.project)}}

    def tearDown(self):
        subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", str(self.tmp)], capture_output=True)

    def proposal(self, where: str) -> Path:
        path = self.tmp / "ideas" / "proposals" / "x.md"
        write(self.tmp, "ideas/proposals/x.md", f"# X\nStatus: APPROVED\n\n## Where it lives\n{where}\n")
        return path

    def test_a_copy_of_a_project_takes_its_current_audits(self):
        item = lab.setup_item("x", self.proposal("A copy of proj delivered as a patch."), self.projects,
                              lab=self.tmp / "lab")
        work = self.tmp / "lab" / "x" / "repo"
        self.assertEqual(item["audit_units"], ["pkg", "tests"])
        fm = audits.parse_frontmatter((work / ".claude_audits" / "pkg" / "AUDIT.md").read_text(encoding="utf-8"))
        self.assertEqual(fm["last_audited_commit"], item["baseline"])
        self.assertNotIn("last_verified_commit", fm)                     # the copy's own history starts here
        self.assertFalse((work / ".claude_audits" / "tests" / "AUDIT.md").exists())   # was behind: rewritten
        self.assertIn("data/**", (work / ".claude_audits" / "config.json").read_text(encoding="utf-8"))
        todo = lab.audit_todo(self.tmp / "lab" / "x", item)
        self.assertEqual((todo["missing"], todo["stale"]), (["tests"], []))
        self.assertEqual(lab.git(work, "status", "--porcelain").stdout.strip(), b"")   # never committed

    def test_a_copy_set_up_before_its_project_had_audits_takes_them_later(self):
        """The piano build of 2026-12-11: its copy was made a minute before the project's audits, so it
        had units by rule and none written. The next pass gives it the project's audits after all."""
        kept = self.tmp / "kept"
        (self.project / ".claude_audits").rename(kept)
        item = lab.setup_item("x", self.proposal("A copy of proj delivered as a patch."), self.projects,
                              lab=self.tmp / "lab")
        self.assertEqual(item["audit_units"], "rule")
        kept.rename(self.project / ".claude_audits")
        self.assertTrue(lab.ensure_audits(self.tmp / "lab" / "x", item, self.projects))
        self.assertEqual(item["audit_units"], ["pkg", "tests"])
        self.assertIn("data/**", (self.tmp / "lab" / "x" / "repo" / ".claude_audits" / "config.json")
                      .read_text(encoding="utf-8"))
        self.assertFalse(lab.ensure_audits(self.tmp / "lab" / "x", item, self.projects))   # once only

    def test_a_new_app_gets_units_by_rule_and_setup_is_idempotent(self):
        item = lab.setup_item("x", self.proposal("A new app in lab."), self.projects, lab=self.tmp / "lab")
        work = self.tmp / "lab" / "x" / "app"
        self.assertEqual(item["audit_units"], "rule")
        self.assertEqual((work / ".claude_audits" / ".gitignore").read_text(encoding="utf-8"), "*\n")
        self.assertFalse(lab.ensure_audits(self.tmp / "lab" / "x", item, self.projects))


class NoteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="buildaudits-"))

    def tearDown(self):
        subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", str(self.tmp)], capture_output=True)

    def test_claude_note_is_added_once(self):
        self.assertTrue(audits.add_claude_note(self.tmp))
        self.assertEqual((self.tmp / "CLAUDE.md").read_text(encoding="utf-8"), audits.CLAUDE_NOTE)
        self.assertFalse(audits.add_claude_note(self.tmp))
        other = self.tmp / "other"
        write(other, "CLAUDE.md", "# Mine\n\nMy rules.\n")
        self.assertTrue(audits.add_claude_note(other))
        self.assertEqual((other / "CLAUDE.md").read_text(encoding="utf-8"), "# Mine\n\nMy rules.\n\n" + audits.CLAUDE_NOTE)

    def test_handoff_carries_the_note_when_the_app_has_audits(self):
        item_dir, dest = self.tmp / "lab" / "x", self.tmp / "home" / "x"
        write(item_dir, "PROPOSAL.md", "# X\n")
        dest.mkdir(parents=True)
        self.assertNotIn("## Codebase audits", lab.handoff_text(item_dir, {"slug": "x"}, dest, "d"))
        audits.init_folder(dest)
        text = lab.handoff_text(item_dir, {"slug": "x"}, dest, "d")
        self.assertIn(audits.CLAUDE_NOTE, text)
        self.assertIn('keeping the "Codebase audits" section', text)
        write(dest, "CLAUDE.md", "# Own\n\n" + audits.CLAUDE_NOTE)
        lab.write_handoff(item_dir, {"slug": "x"}, dest)
        self.assertEqual((dest / "CLAUDE.md").read_text(encoding="utf-8").count("## Codebase audits"), 1)


class PromptTests(unittest.TestCase):
    def test_step_and_lab_audit_prompts_fill_in(self):
        import idle_runner
        upkeep = idle_runner.render_prompt("audit_step.md", workdir="app", audit_format=(
            idle_runner.PROMPTS / "audit_format.md").read_text(encoding="utf-8").strip())
        self.assertIn("app\\.claude_audits\\", upkeep)
        self.assertIn("last_audited_commit: pending", upkeep)
        step = idle_runner.render_prompt("execute_step.md", date="d", slug="a", workdir="app", workdir_note="",
                                         step="03", step_text="c", max_alt="2", interrupted="", read_first="",
                                         report_checks="r", audits=upkeep)
        self.assertIn("Keep the audits current", step)
        catch_up = idle_runner.render_prompt("audit_lab.md", date="d", path="lab\\a\\app", what="a new app",
                                             missing="- **Write these new audits**: `pkg`.\n", stale="",
                                             rules=idle_runner.audit_rules(False))
        self.assertIn("`pkg`", catch_up)
        self.assertIn("but not `config.json`", catch_up)
        check = idle_runner.render_prompt("audit_verify.md", date="d", where="the project p", scopes="`lib`",
                                          rules=idle_runner.audit_rules(False))
        self.assertIn("**Verify** mode for these audits only: `lib`", check)


class FakeProject:
    def __init__(self, name, stale=(), due=()):
        self.name, self.git, self.has_audits, self.stale, self.due = name, True, True, list(stale), list(due)


def approved(name="a.md"):
    return Proposal(name, "A", "APPROVED", "your idea", "", None)


def progress(done: int, total: int) -> Progress:
    return Progress("ACTIVE", [Step(n, n <= done, f"step {n}", None) for n in range(1, total + 1)])


class QueueTests(unittest.TestCase):
    cfg = DEFAULTS

    def test_audit_work_comes_before_builds_and_second_checks_after(self):
        items = {"a": Item("a", progress(1, 3), briefs={2: "02-brief.md"})}
        tasks = plan_tasks([("Gemini's suggestion", "g")], [approved()], {}, {}, None, self.cfg, 0, items=items,
                           projects=[FakeProject("p", stale=["src"]), FakeProject("q", due=["lib", "core"])])
        self.assertEqual([t.kind for t in tasks], ["audit", "execute", "propose", "audit_verify"])
        self.assertEqual(tasks[-1].data["scopes"], ["lib"])               # one audit per run

    def test_second_checks_stop_after_two_failed_tries(self):
        self.assertEqual(plan_verify([FakeProject("q", due=["lib"])], {"audit_verify:q": 2}, self.cfg), [])

    def test_a_catch_up_run_comes_before_a_brief_not_inside_a_group(self):
        todo = {"missing": ["pkg", "lib", "ui", "web", "x"], "stale": ["tests"], "unverified": []}
        t = plan_execute([approved()], {"a": Item("a", progress(1, 3), audits=todo)}, {}, {}, self.cfg)
        self.assertEqual((t.data["phase"], t.data["step"]), ("audits", 2))
        self.assertEqual((t.data["missing"], t.data["stale"]), (["pkg", "lib", "ui", "web"], ["tests"]))
        self.assertEqual(t.cost, self.cfg["costs"]["audit"] + 4 * self.cfg["costs"]["audit_verify"])
        mid_group = Item("a", progress(1, 3), briefs={2: "02-03-brief.md"}, audits=todo)
        self.assertEqual(plan_execute([approved()], {"a": mid_group}, {}, {}, self.cfg).data["phase"], "step")
        tried = plan_execute([approved()], {"a": Item("a", progress(1, 3), audits=todo)}, {},
                             {"execute:a:audits:2": 2}, self.cfg)
        self.assertEqual(tried.data["phase"], "brief")                    # never holds the build up

    def test_the_second_check_comes_before_the_report(self):
        todo = {"missing": [], "stale": [], "unverified": ["a", "b", "c", "d", "e"]}
        t = plan_execute([approved()], {"a": Item("a", progress(3, 3), audits=todo)}, {}, {}, self.cfg)
        self.assertEqual((t.data["phase"], t.data["scopes"]), ("verify", ["a", "b", "c", "d"]))
        tried = plan_execute([approved()], {"a": Item("a", progress(3, 3), audits=todo)}, {},
                             {"execute:a:verify:0": 2}, self.cfg)
        self.assertEqual(tried.data["phase"], "report")
        behind = {"missing": [], "stale": ["a"], "unverified": ["b"]}
        t = plan_execute([approved()], {"a": Item("a", progress(3, 3), audits=behind)}, {}, {}, self.cfg)
        self.assertEqual(t.data["phase"], "audits")                       # caught up first, then checked


if __name__ == "__main__":
    unittest.main()
