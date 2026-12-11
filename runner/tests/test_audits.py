"""Phase 3: the audit shell validator, audit planning, staleness and setup-proposal parsing."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "hooks"))

import audits                                                    # noqa: E402
import lab                                                       # noqa: E402
from config import DEFAULTS                                      # noqa: E402
from gate import check                                           # noqa: E402
from tasks import Proposal, detect_decisions, parse_proposal, plan_audits, plan_execute  # noqa: E402

SHA = "619db474a201f02b7ed8203214280d0d07555b8d"
STATE = {"mode": "open", "writable": ["C:/p/.claude_audits/*"], "shell_allow": audits.SHELL_ALLOW,
         "protected": ["C:/p/.claude_audits/config.json"]}


def bash(cmd):
    return check(STATE, "Bash", {"command": cmd})


class ShellValidatorTests(unittest.TestCase):
    def test_skill_commands_pass(self):
        for cmd in [
            "python $HOME/.audit/scripts/audit_status.py status",
            "python ~/.audit/scripts/audit_status.py status",
            "git rev-parse HEAD",
            f"git diff --name-only {SHA} HEAD -- src/core",
            f"git diff {SHA[:7]} HEAD -- +bacc/io tests",
            f"git log --oneline {SHA}..HEAD -- src/core",
            "git status --short -- src/core",
            'git grep -c "" HEAD -- src/core',
            "git ls-tree --name-only HEAD src/",
            'git grep -c "" HEAD',                       # whole repo: still line counts only
            "git status --short",
            "git ls-tree --name-only HEAD",
            '  git diff --name-only HEAD HEAD -- "src/my dir"'.replace("my dir", "my_dir"),
            f'git diff {SHA} HEAD -- "Piano Edu.py"',            # a unit file with spaces in its name
            'git grep -c "" HEAD -- "Video Analysis Dashboard.py" tests',
        ]:
            self.assertIsNone(bash(cmd), cmd)

    def test_everything_else_is_refused(self):
        for cmd in [
            "rm -rf src",
            "git diff --output=C:/x.txt HEAD HEAD -- src",
            f"git diff --ext-diff {SHA} HEAD -- src",
            "git -c core.pager=evil log --oneline HEAD..HEAD -- src",
            "git rev-parse HEAD; rm -rf src",
            "git rev-parse HEAD && echo hi",
            "git status --short -- src | tee out.txt",
            "git rev-parse HEAD > out.txt",
            "git ls-tree --name-only HEAD $(whoami)",
            "git ls-tree --name-only HEAD `whoami`",
            "python $HOME/.audit/scripts/audit_status.py install-hooks",
            "python $HOME/.audit/scripts/audit_status.py init",
            "python other.py",
            "git checkout -- src",
            "git log --oneline HEAD..HEAD -- src\nrm x",
            "git diff HEAD HEAD -- src --output=x.txt",
            "git diff HEAD HEAD -- src C:\\Windows",
            'git diff HEAD HEAD -- "src',                         # quotes must pair
            'git diff HEAD HEAD -- "a b" "c$d"',
        ]:
            self.assertIsNotNone(bash(cmd), cmd)

    def test_powershell_and_runs_without_a_shell_list(self):
        self.assertIn("Bash", check(STATE, "PowerShell", {"command": "git rev-parse HEAD"}))
        no_shell = dict(STATE, shell_allow=[])
        self.assertIn("no shell", check(no_shell, "Bash", {"command": "git rev-parse HEAD"}))

    def test_wrap_up_stops_the_shell_too(self):
        self.assertIsNotNone(check(dict(STATE, mode="wrap_up"), "Bash", {"command": "git rev-parse HEAD"}))

    def test_config_is_protected(self):
        self.assertIsNone(check(STATE, "Edit", {"file_path": "C:/p/.claude_audits/src/AUDIT.md"}))
        self.assertIn("managed by the runner", check(STATE, "Edit", {"file_path": "C:/p/.claude_audits/config.json"}))
        self.assertIn("may only write", check(STATE, "Write", {"file_path": "C:/p/src/a.py"}))


class FakeProject:
    def __init__(self, name, git=True, has_audits=False, stale=()):
        self.name, self.git, self.has_audits, self.stale = name, git, has_audits, list(stale)


SETUP = """# Audit setup: proj
Status: {status}
Origin: Claude's suggestion
Kind: audit setup
Project: proj

## Audit units
- `src/core`: the core (3 files, 4 KB)
- `tests`: the test suite
not a unit line
- plain bullet without backticks

## Config
- never_read: `data/**`
"""


class PlanAuditTests(unittest.TestCase):
    cfg = DEFAULTS

    def setup_proposal(self, status):
        return parse_proposal("audit-setup-proj.md", SETUP.format(status=status))

    def test_parse_setup_proposal(self):
        p = self.setup_proposal("PROPOSED")
        self.assertEqual((p.kind, p.project), ("audit setup", "proj"))
        self.assertEqual(audits.parse_units(SETUP), ["src/core", "tests"])

    def test_no_audits_means_propose_then_setup_after_approval(self):
        projects = [FakeProject("proj")]
        t = plan_audits(projects, [], {}, self.cfg, 0)
        self.assertEqual((t[0].kind, t[0].data["file"]), ("audit_propose", "audit-setup-proj.md"))
        self.assertEqual(plan_audits(projects, [self.setup_proposal("PROPOSED")], {}, self.cfg, 1), [])
        t = plan_audits(projects, [self.setup_proposal("APPROVED")], {}, self.cfg, 0)
        self.assertEqual(t[0].kind, "audit_setup")
        self.assertEqual(plan_audits(projects, [self.setup_proposal("REJECTED")], {}, self.cfg, 0), [])

    def test_stale_audits_are_refreshed(self):
        t = plan_audits([FakeProject("proj", has_audits=True, stale=["src"])], [], {}, self.cfg, 0)
        self.assertEqual((t[0].kind, t[0].data["scopes"]), ("audit", ["src"]))
        self.assertEqual(plan_audits([FakeProject("proj", has_audits=True)], [], {}, self.cfg, 0), [])
        self.assertEqual(plan_audits([FakeProject("proj", has_audits=True, stale=["src"])], [],
                                     {"audit:proj": 2}, self.cfg, 0), [])

    def test_non_git_projects_and_the_proposal_cap(self):
        self.assertEqual(plan_audits([FakeProject("x", git=False)], [], {}, self.cfg, 0), [])
        self.assertEqual(plan_audits([FakeProject("proj")], [], {}, self.cfg, 5), [])

    def test_setup_proposals_are_not_lab_work_or_decisions(self):
        approved = self.setup_proposal("APPROVED")
        self.assertIsNone(plan_execute([approved], {}, {}, {}, self.cfg))
        seen, _ = detect_decisions([self.setup_proposal("PROPOSED")], {}, 1)
        _, decisions = detect_decisions([approved], seen, 2)
        self.assertEqual(decisions, [])


class StalenessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="audittest-"))
        (self.tmp / "src").mkdir()
        (self.tmp / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
        (self.tmp / "doc.md").write_text("doc\n", encoding="utf-8")
        lab.git(self.tmp, "init", "-q")
        lab.git(self.tmp, "add", "-A")
        lab.git(self.tmp, "commit", "-q", "-m", "one")
        self.sha = lab.head(self.tmp)
        audit = self.tmp / ".claude_audits" / "src" / "AUDIT.md"
        audit.parent.mkdir(parents=True)
        audit.write_text(f"---\nscope: src\nsummary: s\nlast_audited_commit: {self.sha}\n---\n", encoding="utf-8")
        (self.tmp / ".claude_audits" / ".gitignore").write_text("*\n", encoding="utf-8")
        (self.tmp / ".claude_audits" / "config.json").write_text('{"never_read": ["data/**", ""]}', encoding="utf-8")

    def tearDown(self):
        subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", str(self.tmp)], capture_output=True)

    def test_current_then_stale_only_when_the_scope_changes(self):
        pa = audits.check_project("t", {"path": str(self.tmp)})
        self.assertEqual((pa.git, pa.has_audits, pa.scopes, pa.stale), (True, True, ["src"], []))
        (self.tmp / "doc.md").write_text("changed\n", encoding="utf-8")
        lab.git(self.tmp, "commit", "-q", "-am", "doc only")
        self.assertEqual(audits.check_project("t", {"path": str(self.tmp)}).stale, [])
        (self.tmp / "src" / "a.py").write_text("x = 2\n", encoding="utf-8")
        lab.git(self.tmp, "commit", "-q", "-am", "src")
        self.assertEqual(audits.check_project("t", {"path": str(self.tmp)}).stale, ["src"])

    def test_snapshot_ignores_the_audits_folder(self):
        before = audits.git_snapshot(self.tmp)
        (self.tmp / ".claude_audits" / "src" / "AUDIT.md").write_text("edited", encoding="utf-8")
        self.assertEqual(audits.git_snapshot(self.tmp), before)
        (self.tmp / "src" / "a.py").write_text("x = 3\n", encoding="utf-8")
        self.assertNotEqual(audits.git_snapshot(self.tmp), before)

    def test_never_read_rules_and_non_git_folder(self):
        self.assertEqual(audits.never_read_rules(self.tmp), ["Read(data/**)"])
        plain = self.tmp / "src"
        self.assertFalse(audits.check_project("p", {"path": str(self.tmp.parent / "no-such-dir")}).git)
        self.assertTrue(audits.check_project("p", {"path": str(plain)}).git)    # inside the repo


if __name__ == "__main__":
    unittest.main()
