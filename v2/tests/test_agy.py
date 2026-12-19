"""agy's settings: engine\\agy.py, the first part (G3 brief, step 23, call 7). v1's tests for the rules of a Gemini run's
settings (`test_run_settings_has_findings14_rules`, `test_browser_is_denied`) and the helpers they use. No test starts agy."""
import support  # noqa: F401

import tempfile
import unittest
from pathlib import Path

from thinkerer.engine import agy, wsl
from thinkerer.engine.phases import RunSpec


def spec(cwd: Path, **kw: object) -> RunSpec:
    base: dict[str, object] = dict(
        kind="execute", prompt="p", cwd=cwd, tools=["Read"], model="m", effort=None, writable=[], wrap_up_writable=[],
        wrap_up_message="stop", deny=["Read(//c/secret/**)", "Bash(curl:*)"],
        protected=[str(cwd / "item.json"), str(cwd / "attachments" / "*"), str(cwd / "design" / "*.png")])
    base.update(kw)
    return RunSpec(**base)  # type: ignore[arg-type]


class Settings(unittest.TestCase):
    def test_run_settings_has_findings14_rules(self) -> None:
        """R019: the sandbox pinned, no outside access, nothing unsandboxed, no connectors, no browser, no command without a shell."""
        with support.temp_root() as root:
            s = agy.run_settings(spec(root / "w"))
            self.assertEqual((s["enableTerminalSandbox"], s["toolPermission"], s["allowNonWorkspaceAccess"]),
                             (True, "proceed-in-sandbox", False))
            deny = s["permissions"]["deny"]
            for rule in ("unsandboxed(*)", "mcp(*)", "execute_url(*)", "command(*)"):
                self.assertIn(rule, deny)
            self.assertEqual(deny[0], f"read_file({Path(tempfile.gettempdir()).resolve()})")
            self.assertEqual(s["permissions"]["allow"], [])

    def test_a_job_with_a_shell_may_run_commands_and_reach_its_sites(self) -> None:
        """R019: command(*) is denied only without a shell; allowed domains become read_url(...), once each, blanks dropped."""
        with support.temp_root() as root:
            sp = spec(root / "w", shell=True, network={"allowedDomains": ["pypi.org", "", "pypi.org", "x.io"]})
            s = agy.run_settings(sp)
            self.assertNotIn("command(*)", s["permissions"]["deny"])
            self.assertEqual(s["permissions"]["allow"], ["read_url(pypi.org)", "read_url(x.io)"])
            self.assertEqual(agy.run_settings(spec(root / "w", network={"allowedDomains": None}))
                             ["permissions"]["allow"], [])

    def test_browser_is_denied(self) -> None:
        """R019: v1's test: the browser subagent (execute_url) is denied."""
        with support.temp_root() as root:
            self.assertIn("execute_url(*)", agy.run_settings(spec(root / "w"))["permissions"]["deny"])

    def test_settings_never_repeat_a_rule_and_never_change_the_spec(self) -> None:
        """R019: each rule once, and the spec's lists are left as they were."""
        with support.temp_root() as root:
            sp = spec(root / "w", deny=["Bash(curl:*)", "Bash(curl:*)"], protected=[str(root / "w" / "a")] * 2)
            before = (list(sp.deny), list(sp.protected))
            deny = agy.run_settings(sp)["permissions"]["deny"]
            self.assertEqual(len(deny), len(set(deny)))
            self.assertEqual((sp.deny, sp.protected), before)


class Rules(unittest.TestCase):
    def test_the_temp_folder(self) -> None:
        """R019: agy's file tool reads the temp folder unless denied, on either side; the default is the real one."""
        self.assertEqual(agy.temp_deny(True, Path("C:\\t")), ["read_file(/tmp)", "read_file(/mnt/c/t)"])
        self.assertEqual(agy.temp_deny(False, Path("C:\\t")), [f"read_file({Path('C:/t').resolve()})"])
        real = str(Path(tempfile.gettempdir()).resolve())
        self.assertEqual(agy.temp_deny(False), [f"read_file({real})"])
        self.assertEqual(agy.temp_deny(True)[1], f"read_file({wsl.to_linux(real)})")

    def test_claude_rules_become_agys(self) -> None:
        """R019: Read(...) becomes read_file(...) and Bash(...) command(...); other rules are dropped; each once."""
        w = Path("C:\\w")
        self.assertEqual(agy.translate_deny(["Read(//c/a/**)", "Bash(rm:*)", "Edit(x)"], w, True),
                         ["read_file(/mnt/c/a)", "command(rm)"])
        self.assertEqual(agy.translate_deny(["Read(//c/a/**)", "Read(//c/a/*)"], w, False), ["read_file(C:\\a)"])
        self.assertEqual(agy.translate_deny(["Read(./sub/**)"], w, True), [f"read_file({wsl.to_linux(w.resolve() / 'sub')})"])
        self.assertEqual(agy.translate_deny(["Read(C:/x/y)", "Read(**/*.env)", "Bash( :*)", "Bash(git push)"], w, False),
                         ["read_file(C:\\x\\y)", "read_file(**/*.env)", "command(git push)"])

    def test_protected_files_as_write_denials(self) -> None:
        """R019: a folder's wildcard stands for the folder; other wildcards are left to the gate; Ubuntu paths in Ubuntu."""
        got = agy.protected_deny(["C:\\w\\a\\*", "C:\\w\\b.md", "C:\\w\\d\\*.png", ""], True)
        self.assertEqual(got, ["write_file(/mnt/c/w/a)", "write_file(/mnt/c/w/b.md)"])
        self.assertEqual(agy.protected_deny(["C:\\w\\b.md", "C:\\w\\b.md"], False),
                         [f"write_file({Path('C:/w/b.md').resolve()})"])


if __name__ == "__main__":
    unittest.main()
