"""An agy run: engine\\agy.py (G3 brief, steps 23 and 25). Step 23 (call 7): v1's tests for the rules of a Gemini run's
settings (`test_run_settings_has_findings14_rules`, `test_browser_is_denied`) and the helpers they use. Step 25 (from
`GOOD_LOG` on): v1's `test_gemini_run` cases with a fake `agy` (a small Python script the test writes and runs with
sys.executable; it writes the log lines agy writes and streams its JSON), the hooks file (a temporary one: nothing
touches ~\\.gemini), the command line, the quota readings and the stops. Nothing real starts: no agy, no wsl.exe."""
import support  # noqa: F401

import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import activity, agy, claude, watch, wsl
from thinkerer.engine.phases import RunResult, RunSpec
from thinkerer.store import files, runs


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
        self.assertEqual(agy.translate_deny(["Read(./a/sub/**)"], w, True),
                         [f"read_file({wsl.to_linux(w.resolve() / 'a' / 'sub')})"])
        self.assertEqual(agy.translate_deny(["Read(C:/x/y)", "Read(**/*.env)", "Bash( :*)", "Bash(git push)"], w, False),
                         ["read_file(C:\\x\\y)", "read_file(**/*.env)", "command(git push)"])

    def test_a_rule_from_the_projects_top_is_under_its_folder_on_either_side(self) -> None:
        """R019 (G3 check M2): `Read(/raw_data/**)` is Claude Code's rule for the project's own raw_data folder (a strict
        project's extra_deny); in Ubuntu it is that folder's /mnt path, never Ubuntu's /raw_data, as on Windows it is the
        folder itself. The absolute form (`//c/...`) stays absolute."""
        w = Path("C:\\Projects\\StrictApp")
        self.assertEqual(agy.translate_deny(["Read(/raw_data/**)"], w, False), [f"read_file({(w / 'raw_data').resolve()})"])
        self.assertEqual(agy.translate_deny(["Read(/raw_data/**)", "Read(/outputs/x.csv)"], w, True),
                         [f"read_file({wsl.to_linux((w / 'raw_data').resolve())})",
                          f"read_file({wsl.to_linux((w / 'outputs' / 'x.csv').resolve())})"])
        self.assertEqual(agy.translate_deny(["Read(//c/a/**)"], w, True), ["read_file(/mnt/c/a)"])

    def test_a_name_without_a_slash_in_front_is_denied_at_any_depth(self) -> None:
        """R019 (G4's fix, `safety`): Claude Code holds `Read(secrets/**)` and a bare name at any depth under the run's folder,
        so agy gets the one at the top and one for anywhere. A path of more than one name keeps its one place there."""
        w = Path("C:\\w")
        for ubuntu, top in ((False, "C:\\w\\"), (True, "/mnt/c/w/")):
            for rule in ("secrets/**", "./secrets/**", "secrets/", "secrets"):
                self.assertEqual(agy.translate_deny([f"Read({rule})"], w, ubuntu),
                                 [f"read_file({top}secrets)", "read_file(**/secrets)", "read_file(**/secrets/**)"], rule)
            self.assertEqual(agy.translate_deny(["Read(*.csv)"], w, ubuntu),
                             ["read_file(*.csv)", f"read_file({top}*.csv)", "read_file(**/*.csv)", "read_file(**/*.csv/**)"])
            sub = "a\\" if not ubuntu else "a/"
            self.assertEqual(agy.translate_deny(["Read(a/b/**)", "Read(a/*.csv)", "Read(/secrets/**)", "Read(./**)"], w, ubuntu),
                             [f"read_file({top}{sub}b)", "read_file(a/*.csv)", f"read_file({top}{sub}*.csv)",
                              f"read_file({top}secrets)", f"read_file({top[:-1]})"])

    def test_a_rule_from_the_home_folder_is_under_the_home_on_either_side(self) -> None:
        """R019 (G3 fix check, `safety`): `Read(~/.ssh/**)` is Claude Code's rule for the home folder. It is never a
        folder named "~" under the run's: on Windows it is the user's home; in Ubuntu it is Ubuntu's home and the Windows
        one, as Ubuntu sees it. A file whose name only starts with "~" is not a home rule."""
        w, home = Path("C:\\w"), Path("C:\\Users\\me")
        self.assertEqual(agy.translate_deny(["Read(~/.ssh/**)", "Read(~/keys/*.pem)", "Read(~)"], w, False, home=home),
                         ["read_file(C:\\Users\\me\\.ssh)", "read_file(C:\\Users\\me\\keys\\*.pem)",
                          "read_file(C:\\Users\\me)"])
        self.assertEqual(agy.translate_deny(["Read(~/.ssh/**)", "Read(~/**)"], w, True, home=home, ubuntu_home="/home/u"),
                         ["read_file(/home/u/.ssh)", "read_file(/mnt/c/Users/me/.ssh)",
                          "read_file(/home/u)", "read_file(/mnt/c/Users/me)"])
        self.assertEqual(agy.translate_deny(["Read(/~$draft.docx)"], w, False, home=home), ["read_file(C:\\w\\~$draft.docx)"])

    def test_a_home_rule_without_ubuntus_home_stops_the_run(self) -> None:
        """R019 (G3 fix check, `safety`): when Ubuntu's home isn't known a home rule can't be kept, so there are no
        settings to run with; a run without such a rule is not affected."""
        with support.temp_root() as root:
            for unknown in (None, "", "home/u"):
                with self.assertRaises(ValueError):
                    agy.run_settings(spec(root / "w", ubuntu=True, deny=["Read(~/.ssh/**)"]), home=root, ubuntu_home=unknown)
            self.assertTrue(agy.run_settings(spec(root / "w", ubuntu=True), home=root))

    def test_absolute_and_wildcard_rules_point_where_claude_codes_do(self) -> None:
        """R019 (G3 fix check): `//etc/...` is Ubuntu's `/etc/...`, with one slash; a rule with a wildcard keeps its
        starting point (the project's top, a drive); one that starts nowhere (`**/*.env`) stays as it is."""
        w = Path("C:\\w")
        self.assertEqual(agy.translate_deny(["Read(//etc/ssl/**)", "Read(//etc/*.conf)"], w, True),
                         ["read_file(/etc/ssl)", "read_file(/etc/*.conf)"])
        rules = ["Read(/raw/*.csv)", "Read(./raw/a?.csv)", "Read(C:/x/*.mat)", "Read(**/*.env)"]
        self.assertEqual(agy.translate_deny(rules, w, False),
                         ["read_file(C:\\w\\raw\\*.csv)", "read_file(C:\\w\\raw\\a?.csv)", "read_file(C:\\x\\*.mat)",
                          "read_file(**/*.env)"])
        self.assertEqual(agy.translate_deny(rules, w, True),
                         ["read_file(/mnt/c/w/raw/*.csv)", "read_file(/mnt/c/w/raw/a?.csv)", "read_file(/mnt/c/x/*.mat)",
                          "read_file(**/*.env)"])

    def test_protected_files_as_write_denials(self) -> None:
        """R019: a folder's wildcard stands for the folder; other wildcards are left to the gate; Ubuntu paths in Ubuntu."""
        got = agy.protected_deny(["C:\\w\\a\\*", "C:\\w\\b.md", "C:\\w\\d\\*.png", ""], True)
        self.assertEqual(got, ["write_file(/mnt/c/w/a)", "write_file(/mnt/c/w/b.md)"])
        self.assertEqual(agy.protected_deny(["C:\\w\\b.md", "C:\\w\\b.md"], False),
                         [f"write_file({Path('C:/w/b.md').resolve()})"])


class WholePaths(unittest.TestCase):
    """R019 (real check R1, `safety`): agy ignores a read rule with a wildcard, so what the rules cover in the run's folders is
    denied by whole paths. Each test has a run folder `w` and an extra one whose name has a space and a bracket."""

    TREE = ("a.mat", "deep/B.MAT", "x.csv", "deep/x.csv", "secrets/one.txt", "secrets/more/two.txt", "deep/secrets/one.txt",
            "keys/a.txt", "keys/b.txt", "deep/keys/a.txt", "top/t.txt", "deep/top/t.txt", "data_1.txt", "deep/data_12.txt",
            "fine/plain.txt", "fine/secrets", ".git/x.csv")

    def setUp(self) -> None:
        cm = support.temp_root()
        self.root = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.w, self.extra = self.root / "w", self.root / "extra [1]"
        for folder in (self.w, self.extra):
            for name in self.TREE:
                (folder / name).parent.mkdir(parents=True, exist_ok=True)
                (folder / name).write_text("x", encoding="utf-8")

    def denied(self, *deny: str, ubuntu: bool = False, **kw: object) -> list[str]:
        """What the run is kept from by whole paths, from the root of the test and with `/`."""
        sp = spec(self.w, deny=list(deny), add_dirs=[self.extra], ubuntu=ubuntu, **kw)
        rules = agy.whole_paths(sp, home=self.root, ubuntu_home="/home/u")
        settings = agy.run_settings(sp, home=self.root, ubuntu_home="/home/u")
        self.assertLessEqual(set(rules), set(settings["permissions"]["deny"]))
        top = f"{wsl.to_linux(self.root)}/" if ubuntu else f"{self.root}\\"
        for rule in rules:
            self.assertTrue(rule.startswith(f"read_file({top}") and rule.endswith(")"), rule)
        return sorted(rule[len("read_file(" + top):-1].replace("\\", "/") for rule in rules)

    def junction(self, link: Path, target: Path) -> None:
        import _winapi
        if not os.path.lexists(target):
            target.mkdir(parents=True)
        link.parent.mkdir(parents=True, exist_ok=True)
        _winapi.CreateJunction(str(target), str(link))
        self.addCleanup(lambda: os.path.isjunction(link) and os.rmdir(link))

    def test_every_form_of_a_rule_in_every_folder_on_both_sides(self) -> None:
        """A file or a folder, at the top or deeper: one rule for a folder that is covered whole, and nothing more than the
        rules cover."""
        w, extra = self.w.as_posix(), self.extra.as_posix()
        both: list[tuple[str, list[str]]] = [
            ("**/*.mat", ["a.mat", "deep/B.MAT"]), ("*.csv", ["x.csv", "deep/x.csv"]),
            ("secrets/**", ["secrets", "deep/secrets"]), ("secrets", ["secrets", "deep/secrets", "fine/secrets"]),
            ("**/secrets/**", ["secrets", "deep/secrets"]), ("./keys/a.txt", ["keys/a.txt", "deep/keys/a.txt"]),
            ("/top/**", ["top"]), ("/top", ["top"]), ("\\top\\**", ["top"]), ("/deep/*/t.txt", ["deep/top/t.txt"]),
            ("**/*.{mat,csv}", ["a.mat", "deep/B.MAT", "x.csv", "deep/x.csv"]), ("data_[0-9].txt", ["data_1.txt"]),
            ("/deep/../top/**", ["top"]), ("//**/*.mat", ["a.mat", "deep/B.MAT"]), ("**/fi?e/**", ["fine"]), ("**", [""]),
            ("nothing/**", [])]
        one: list[tuple[str, list[str]]] = [
            (f"{w}/top/*.txt", ["w/top/t.txt"]), (f"{claude.rule_path(self.w)}/**/a.txt", ["w/deep/keys/a.txt", "w/keys/a.txt"]),
            (f"{extra}/top/*.txt", ["extra [1]/top/t.txt"]), (f"{w}/deep/../k*/**", ["w/keys"]),
            ("~/w/keys/*.txt", ["w/keys/a.txt", "w/keys/b.txt"]), ("../w/top/*.txt", ["w/top/t.txt"]),
            ("../extra [1]/t?p/**", ["extra [1]/top"]), (f"{self.root.as_posix()}/*/top/**", ["extra [1]/top", "w/top"])]
        cases = one + [(rule, [f"{folder}/{name}".rstrip("/") for folder in ("w", "extra [1]") for name in names])
                       for rule, names in both]
        for rule, expected in cases:
            for ubuntu in (False, True):
                with self.subTest(rule, ubuntu=ubuntu):
                    self.assertEqual(self.denied(f"Read({rule})", ubuntu=ubuntu), sorted(expected))
        for rule in (f"/{wsl.to_linux(self.w)}/top/*.txt", f"//*{wsl.to_linux(self.w)[4:]}/top/*.txt"):
            self.assertEqual(self.denied(f"Read({rule})", ubuntu=True), ["w/top/t.txt"], rule)

    def test_a_wildcard_rule_stays_beside_the_whole_paths(self) -> None:
        """A later agy may hold them."""
        deny = agy.run_settings(spec(self.w, deny=["Read(**/*.mat)"]))["permissions"]["deny"]
        self.assertIn("read_file(**/*.mat)", deny)
        self.assertIn(f"read_file({self.w / 'deep' / 'B.MAT'})", deny)

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_links_are_denied_by_their_own_path_and_never_followed(self) -> None:
        """One that leads out of the run's folders, to what a rule covers, to a folder that holds such a thing or such a link,
        or round in a circle. One that stays among the run's folders, where nothing is covered, isn't."""
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "x.mat").write_text("x", encoding="utf-8")
        for name, target in {"w/out": outside, "w/hop/out": outside, "w/to_hop": self.w / "hop", "w/covered": self.w / "secrets",
                             "w/holds": self.w / "deep", "w/other": self.extra / "secrets" / "more", "w/all": self.root,
                             "w/ok": self.w / "fine", "w/ok2": self.extra / "fine", "w/secrets/in": outside,
                             "extra [1]/out": outside}.items():
            self.junction(self.root / name, target)
        spare = self.w / "spare"
        self.junction(self.w / "circle", spare)
        spare.rmdir()
        self.junction(spare, self.w / "circle")
        expected = ["extra [1]/deep/secrets", "extra [1]/out", "extra [1]/secrets", "w/all", "w/circle", "w/covered",
                    "w/deep/secrets", "w/holds", "w/hop/out", "w/other", "w/out", "w/secrets", "w/spare", "w/to_hop"]
        for ubuntu in (False, True):
            self.assertEqual(self.denied("Read(secrets/**)", ubuntu=ubuntu), expected)
        self.assertEqual([name for name in self.denied() if "out" in name], ["extra [1]/out", "w/hop/out", "w/out"])

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_run_folder_that_is_a_link(self) -> None:
        """Denied by both names, whichever of them the rule has."""
        link = self.root / "linked"
        self.junction(link, self.w)
        for rule in (f"{link.as_posix()}/top/*.txt", f"{self.root.as_posix()}/l*/top/*.txt", f"{self.w.as_posix()}/top/*.txt",
                     "/top/*.txt"):
            rules = agy.whole_paths(spec(link, deny=[f"Read({rule})"]))
            self.assertEqual(sorted(rules), [f"read_file({f / 'top' / 't.txt'})" for f in (link, self.w)], rule)
        rules = agy.whole_paths(spec(self.w, deny=[f"Read({link.as_posix()}/top/*.txt)"]))
        self.assertEqual(rules, [f"read_file({self.w / 'top' / 't.txt'})"])
        self.assertEqual(self.denied(f"Read(/{wsl.to_linux(link)}/top/*.txt)", ubuntu=True), ["w/top/t.txt"])

    def test_too_many_for_one_rule_each(self) -> None:
        """More than `MOST_DENIED`: a folder stands for what is in it only where everything in it is covered and the run may
        write nothing; with too many still, there are no settings to run with."""
        for name in ("data/a/1.csv", "data/a/2.csv", "data/b/3.csv", "data/b/4.csv"):
            (self.w / name).parent.mkdir(parents=True, exist_ok=True)
            (self.w / name).write_text("x", encoding="utf-8")
        whole = ["extra [1]/deep/x.csv", "extra [1]/x.csv", "w/data", "w/deep/x.csv", "w/x.csv"]
        single = ["w/data/a/1.csv", "w/data/a/2.csv", "w/data/b/3.csv", "w/data/b/4.csv"]
        with mock.patch.object(agy, "MOST_DENIED", 8):
            self.assertEqual(self.denied("Read(*.csv)"), [*whole[:2], *single, *whole[3:]])
        with mock.patch.object(agy, "MOST_DENIED", 7):
            self.assertEqual(self.denied("Read(*.csv)"), whole)
            part = [*whole[:2], "w/data/a/1.csv", "w/data/a/2.csv", "w/data/b", *whole[3:]]
            for allowed in ("data/a/new.txt", "data/a/*", "data/a*"):
                for key in ("writable", "wrap_up_writable"):
                    self.assertEqual(self.denied("Read(*.csv)", **{key: [str(self.w / allowed)]}), part, allowed)
            (self.w / "data" / "b" / "note.txt").write_text("x", encoding="utf-8")
            self.assertEqual(self.denied("Read(*.csv)"), [*whole[:2], "w/data/a", *single[2:], *whole[3:]])
            with self.assertRaisesRegex(ValueError, "are 8 separate files and folders, and a Gemini run can be kept from 7 at most"):
                self.denied("Read(*.csv)", writable=[str(self.w / "data" / "a" / "x")])
        with mock.patch.object(agy, "MOST_DENIED", 4), self.assertRaisesRegex(ValueError, "are 5 separate"):
            (self.w / "data" / "b" / "note.txt").unlink()
            self.denied("Read(*.csv)")

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_folder_with_a_link_that_may_be_read_is_not_denied_whole(self) -> None:
        (self.w / "data").mkdir()
        for i in range(3):
            (self.w / "data" / f"{i}.csv").write_text("x", encoding="utf-8")
        with mock.patch.object(agy, "MOST_DENIED", 6):
            self.assertIn("w/data", self.denied("Read(*.csv)"))
            self.junction(self.w / "data" / "ok", self.w / "fine")
            with self.assertRaises(ValueError):
                self.denied("Read(*.csv)")

    def test_a_folder_that_cannot_be_looked_through(self) -> None:
        """What isn't seen can't be denied; a folder deleted meanwhile, or one that isn't there yet, holds nothing."""
        real, error, odd = os.scandir, PermissionError("no"), self.extra / "deep" / "secrets"

        def scandir(path: Any = ".") -> Any:
            if os.path.normcase(str(path)) == os.path.normcase(str(odd)):
                raise error
            return real(path)

        with mock.patch.object(agy.os, "scandir", scandir):
            with self.assertRaisesRegex(ValueError, r"^deep/secrets can't be looked through for files it may never read"):
                self.denied("Read(*.mat)")
            self.assertEqual(len(self.denied("Read(secrets/**)")), 4)        # covered whole: nobody needs to look
            error = FileNotFoundError("gone")
            self.assertEqual(len(self.denied("Read(*.mat)")), 4)
        self.assertEqual(agy.whole_paths(spec(self.root / "later", deny=["Read(*.mat)"])), [])

    def test_a_rule_that_cannot_be_understood(self) -> None:
        """Dropped without a word it would protect nothing."""
        for rule in ("Read(/raw/**", "Read()", "Read", " read "):
            with self.assertRaisesRegex(ValueError, "a deny rule can't be understood"):
                self.denied(rule)
        self.assertEqual(self.denied("Bash(rm:*)", "ReadMcpResource", "Edit(x.csv)"), [])


# ---- step 25: the run ------------------------------------------------------------------------------------------------

GOOD_LOG = (
    "I1215 10:00:00.001 1 cli_setting_manager.go:107] CLI settings initialized: "
    "permissions=&{Allow:[] Deny:[read_file(C:\\Temp)] Ask:[] V2Migrated:false}, "
    "toolPermission=proceed-in-sandbox\n"
    "I1215 10:00:00.002 1 session.go:91] Print mode: enabling terminal sandbox for this session\n"
    "I1215 10:00:00.003 1 printmode.go:970] Print mode: applying agent mode accept-edits\n"
    "I1215 10:00:00.004 1 manager.go:2106] SetCycleMode called: accept-edits\n"
)
BAD_LOG = ("I1215 1 cli_setting_manager.go:107] CLI settings initialized: permissions=&{Deny:[x]}, "
           "toolPermission=proceed-in-sandbox\nI1215 1 printmode.go:970] Print mode: applying agent mode accept-edits\n")
V1_ENTRY = {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": "python C:/v1/agy_gate.py",
                                                       "timeout": 10}]}]}

# A fake agy: writes the log lines agy writes, streams its JSON, then acts out its mode. Its mode and log are filled in.
FAKE_AGY = r"""
import json, os, sys, time
args = sys.argv[1:]
MODE = @MODE@
LOG = @LOG@
log_file = args[args.index("--log-file") + 1]
raw = sys.stdin.buffer.read().decode("utf-8")
with open(log_file, "w", encoding="utf-8") as f:
    f.write(LOG)
def emit(ev):
    print(json.dumps(ev), flush=True)
def step(i, kind, **kw):
    emit({"event": "step_update", "step_update": {"step_index": i, "step_type": kind, **kw}})
RESULT = {"conversation_id": "conv-123", "status": "SUCCESS", "response": "Done.",
          "usage": {"input_tokens": 10000, "output_tokens": 500, "thinking_tokens": 200, "cache_read_tokens": 4000}}
if MODE == "silent_fail":
    sys.stderr.write("dial tcp: no such host\n")
    sys.exit(1)
emit({"event": "init", "conversation_id": "conv-123"})
if MODE == "ok":
    settings = json.load(open(args[args.index("--settings") + 1], encoding="utf-8"))
    state = os.path.dirname(os.path.dirname(os.path.dirname(args[args.index("--settings") + 1])))
    emit({"event": "echo", "stdin": raw, "args": args, "settings": settings, "cwd": os.getcwd(),
          "env": {k: os.environ.get(k) for k in ("IDLE_RUNNER", "IDLE_RUNNER_GATE", "NO_COLOR", "WSLENV")},
          "gate": json.load(open(os.environ["IDLE_RUNNER_GATE"], encoding="utf-8")),
          "current": [json.load(open(os.path.join(state, n), encoding="utf-8")) for n in
                      ("current_run.json", "current_reply.json") if os.path.exists(os.path.join(state, n))][0]})
if MODE in ("slow", "bad_log_slow"):
    time.sleep(30)
if MODE == "thinking":
    step(1, "agent_response", usage={"thinking_tokens": 70000})
    time.sleep(30)
if MODE == "short":
    time.sleep(0.5)
step(1, "agent_response", usage={"input_tokens": 1000, "output_tokens": 100, "thinking_tokens": 50})
step(2, "tool", state="ACTIVE", tool_name="run_command", tool_info={"parameters": {"CommandLine": "pytest -q"}})
step(2, "tool", state="DONE", tool_name="run_command", tool_info={"parameters": {"CommandLine": "pytest -q"}})
if MODE == "junk":
    print("plain text", flush=True)
    print("[1, 2]", flush=True)
    emit({"event": "step_update", "step_update": "x"})
    emit({"event": "step_update", "step_update": {"step_type": "agent_response", "usage": {"thinking_tokens": True}}})
    emit({"event": "step_update", "step_update": {"step_type": "agent_response", "usage": {"thinking_tokens": -9}}})
    emit({"event": "step_update", "step_update": {"step_type": "agent_response", "usage": "x"}})
    emit({"event": "step_update", "step_update": {"step_index": [1], "tool_name": "run_command"}})
    emit({"event": "init", "conversation_id": 5})
    emit({"event": "init"})
    emit({"event": "result", "result": "not a dict"})
    emit({"event": "init", "conversation_id": "conv-123"})
if MODE == "denied":
    RESULT.update(response="", denied_actions=[{"action": "read_file", "display_name": "Read"}])
elif MODE == "empty":
    RESULT["response"] = "   "
elif MODE == "write_outside":
    open("PROPOSAL.md", "w").write("changed by agy")
elif MODE == "write_allowed":
    open("PROGRESS.md", "w").write("progress")
elif MODE == "lost":
    RESULT.update(status="ERROR", response="", error="read tcp: ECONNRESET")
elif MODE == "exhausted":
    RESULT.update(status="RESOURCE_EXHAUSTED", response="", error="quota exceeded for today")
elif MODE == "failed":
    RESULT.update(status="ERROR", response="", error="the model gave up")
emit({"event": "result", "result": RESULT})
if MODE in ("lost", "exhausted", "failed"):
    sys.exit(3)
"""


def context(root: Path, **kw: object) -> Context:
    base: dict[str, object] = dict(data=root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                                   projects={})
    base.update(kw)
    return Context(**base)  # type: ignore[arg-type]


def run_spec(cwd: Path, **kw: object) -> RunSpec:
    base: dict[str, object] = dict(
        kind="execute", prompt="Build step 01.", cwd=cwd, tools=["Read", "Write"], model="m", effort="high",
        writable=[str(cwd / "PROGRESS.md")], wrap_up_writable=[str(cwd / "PROGRESS.md")], wrap_up_message="Stop now.",
        deny=["Read(//c/secret/raw/**)", "Bash(git push:*)"],
        protected=[str(cwd / "PROPOSAL.md"), str(cwd / ".council" / "*")], shell=True,
        network={"allowedDomains": ["pypi.org"]})
    base.update(kw)
    return RunSpec(**base)  # type: ignore[arg-type]


def fake_exe(root: Path, mode: str, log: str = GOOD_LOG) -> list[str]:
    script = root / "fake_agy.py"
    script.write_text(FAKE_AGY.replace("@MODE@", repr(mode)).replace("@LOG@", repr(log)), encoding="utf-8")
    return [sys.executable, str(script)]


def via_ubuntu(script: list[str], seen: list[tuple[list[str], dict[str, Any]]]) -> Any:
    """A popen that notes the wsl.exe command line and the environment, and starts the fake script with the arguments
    after the program, their /mnt/<drive>/ paths turned back into Windows ones."""
    def popen(cmd: list[str], **kw: Any) -> subprocess.Popen[bytes]:
        seen.append((list(cmd), kw))
        args = [re.sub(r"^/mnt/([a-z])/", lambda m: m.group(1).upper() + ":/", a) for a in cmd[cmd.index("--input-format"):]]
        return subprocess.Popen([*script, *args], **kw)
    return popen


def echo(result: RunResult) -> dict[str, Any]:
    """The fake's "echo" event (what it saw of its start), from the run's log."""
    for line in Path(result.log).read_text(encoding="utf-8").splitlines():
        msg = json.loads(line)["msg"]
        if msg.get("event") == "echo":
            found: dict[str, Any] = msg
            return found
    raise AssertionError("no echo in the log")


class Workspace(unittest.TestCase):
    """The folders in agy's log (a Go list: a space between them, no quotes), told apart in names with spaces."""

    def problem(self, listed: str, sp: RunSpec) -> str | None:
        return agy.workspace_problem(f"I1215 1 x] workspaceDirs=[{listed}] appDataDir=y [z]\n", sp)

    def test_the_runs_own_folders_with_spaces(self) -> None:
        """R021 (G4 check M7): a run whose folder has a space in its name isn't stopped for it, on either side."""
        sp = spec(Path("C:\\My Data\\w 1"), add_dirs=[Path("C:\\My Data\\shared files"), Path("D:\\x")])
        for listed in ("C:\\My Data\\w 1", "C:\\My Data\\w 1 C:\\My Data\\shared files", "D:\\x  c:/my data/W 1/", "",
                       "C:\\My Data\\shared files D:\\x C:\\My Data\\w 1"):
            self.assertIsNone(self.problem(listed, sp), listed)
        sp = spec(Path("C:\\My Data\\w 1"), add_dirs=[Path("C:\\My Data\\shared files")], ubuntu=True)
        for listed in ("/mnt/c/My Data/w 1", "/mnt/c/My Data/w 1 /mnt/c/My Data/shared files"):
            self.assertIsNone(self.problem(listed, sp), listed)

    def test_any_other_folder_is_a_problem(self) -> None:
        """R021 (G4 check M7): also one that starts with an expected folder, an expected one's parent, a name that is no
        whole path, and the disk's top; the words that follow a folder never go unseen."""
        for add, ubuntu, listed, wrong in (
                ([], False, "C:\\data\\w other", "C:\\data\\w other"),
                ([], False, "C:\\data\\w other C:\\data\\w", "C:\\data\\w other"),
                ([], False, "C:\\data\\w C:\\data", "C:\\data"),
                ([], False, "C:\\data\\w D:\\data\\w", "D:\\data\\w"),
                ([], False, "C:\\data\\w2", "C:\\data\\w2"),
                ([], False, "C:\\data\\w\\sub", "C:\\data\\w\\sub"),
                ([], False, "w", "w"),
                ([], False, "other C:\\data\\w", "other"),
                ([], False, "C:\\", "C:\\"),
                ([], False, "/", "/"),
                (["C:\\data\\w other"], False, "C:\\data\\w C:\\data\\w other more", "C:\\data\\w other more"),
                ([], True, "/mnt/c/data/w other", "/mnt/c/data/w other"),
                ([], True, "/mnt/c/data/w /mnt/c/data", "/mnt/c/data"),
                ([], True, "/mnt/c/data/w /", "/"),
                ([], True, "/", "/")):
            with self.subTest(listed):
                sp = spec(Path("C:\\data\\w"), add_dirs=[Path(d) for d in add], ubuntu=ubuntu)
                self.assertEqual(self.problem(listed, sp), f"agy took {wrong} as its workspace")
        for listed in (".", Path.cwd().name, "C:"):                 # never read as seen from the runner's own folder
            self.assertIsNotNone(self.problem(listed, spec(Path.cwd(), add_dirs=[Path.cwd() / Path.cwd().name])), listed)

    def test_a_folder_that_starts_another_ones_name(self) -> None:
        """R021 (G4 check M7): `C:\\data\\w` and `C:\\data\\w other` are both the run's: each is told from the other."""
        both = [Path("C:\\data\\w"), Path("C:\\data\\w other")]
        for cwd, extra in (both, both[::-1]):
            for ubuntu in (False, True):
                sp = spec(cwd, add_dirs=[extra], ubuntu=ubuntu)
                a, b = (wsl.to_linux(d) if ubuntu else str(d) for d in both)
                for listed in (a, b, f"{a} {b}", f"{b} {a}"):
                    self.assertIsNone(self.problem(listed, sp), listed)
                self.assertEqual(self.problem(f"{a} more", sp), f"agy took {a} more as its workspace")

    def test_a_folder_with_a_bracket_in_its_name(self) -> None:
        """R021 (G4 check M7): the list doesn't end at a `]` that is in a name; what stands before one isn't enough."""
        sp = spec(Path("C:\\data\\w [1] x"), add_dirs=[Path("C:\\data\\y]")])
        self.assertIsNone(self.problem("C:\\data\\w [1] x C:\\data\\y]", sp))
        self.assertIsNotNone(self.problem("C:\\data\\w [1]", sp))
        self.assertIsNotNone(self.problem("C:\\data\\w [2] x", sp))


class Go(unittest.TestCase):
    """A run of a fake `agy` in a temporary data folder."""

    def go(self, root: Path, mode: str = "ok", *, ctx: Context | None = None, spec_kw: dict[str, Any] | None = None,
           log: str = GOOD_LOG, cfg: Any = None, **kw: Any) -> tuple[Context, RunResult]:
        ctx = ctx or context(root)
        cwd = root / "work"
        cwd.mkdir(exist_ok=True)
        if "exe" not in kw:
            kw["exe"] = fake_exe(root, mode, log)
        kw.setdefault("hooks_file", root / "hooks.json")
        kw.setdefault("before", None)
        kw.setdefault("model", "gemini-4-neon-high")
        kw.setdefault("poll", 0.05)
        return ctx, agy.run(ctx, run_spec(cwd, **(spec_kw or {})), ctx.config if cfg is None else cfg, **kw)

    def nothing_left(self, ctx: Context, lane: str = "main") -> None:
        self.assertIsNone(runs.read_current(ctx, lane))
        folder = ctx.state / "run-files"
        self.assertEqual(list(folder.glob("*")) if folder.exists() else [], [])


class Good(Go):
    def test_a_good_run_finishes_with_the_sandbox_confirmed(self) -> None:
        """G026: v1's good run: the reply, the conversation id, the sandbox proven, 5-hour use before and after, the
        commands from its run_command steps and the cost priced from its usage; the run's files are removed after it."""
        before = {"five_hour": {"started": True, "used": 10.0}}
        after = {"five_hour": {"started": True, "used": 12.5}}
        with support.temp_root() as root:
            ctx, r = self.go(root, before=before, read_quota=lambda: after)
            self.assertEqual((r.stop, r.sandbox_enabled, r.reply, r.session_id, r.exit_code),
                             ("finished", True, "Done.", "conv-123", 0))
            self.assertEqual((r.usage_before, r.usage_after), (10.0, 12.5))
            self.assertEqual(r.commands, [{"cmd": "pytest -q", "ok": True}])
            self.assertAlmostEqual(r.cost_usd or 0, agy.call_cost(
                {"input_tokens": 10000, "output_tokens": 500, "thinking_tokens": 200, "cache_read_tokens": 4000},
                "gemini-4-neon-high"))
            self.assertEqual((r.player, r.ubuntu), ("gemini", False))
            self.assertTrue(runs.ID_RE.fullmatch(r.run_id), r.run_id)
            self.assertTrue(r.run_id.endswith("-execute"))
            self.assertEqual(Path(r.log).name, f"{r.run_id}.jsonl")
            self.assertTrue(Path(r.log).with_suffix(".agy.log").is_file())
            self.nothing_left(ctx)

    def test_what_agy_is_started_with(self) -> None:
        """S012, S016, R023: the command line, the prompt on stdin, the environment, the run's own settings and gate, and
        the lane's current file, all as the fake saw them while it ran; v2's hook is in the hooks file."""
        with support.temp_root() as root:
            _, r = self.go(root, spec_kw={"meta": {"title": "T", "player": "gemini"}})
            e = echo(r)
            args = e["args"]
            for flag, value in (("--mode", "accept-edits"), ("--model", "gemini-4-neon-high"),
                                ("--input-format", "stream-json"), ("--print-timeout", "50m")):
                self.assertEqual(args[args.index(flag) + 1], value)
            self.assertIn("--sandbox", args)
            self.assertIn("--disable-slash-commands", args)
            self.assertEqual(Path(args[args.index("--settings") + 1]).name, "settings.json")
            self.assertEqual(Path(args[args.index("--settings") + 1]).parent.name, r.run_id)
            self.assertEqual(Path(args[args.index("--log-file") + 1]), Path(r.log).with_suffix(".agy.log"))
            prompt = json.loads(e["stdin"])
            self.assertEqual(prompt["event"], "user")
            self.assertEqual(prompt["message"]["content"], agy.preamble(run_spec(root / "work")) + "Build step 01.")
            env = e["env"]
            self.assertEqual((env["IDLE_RUNNER"], env["NO_COLOR"]), ("1", "1"))
            self.assertEqual(Path(env["IDLE_RUNNER_GATE"]).name, "gate.json")
            self.assertEqual(e["gate"], agy.gate_state(run_spec(root / "work")))
            self.assertEqual(e["gate"]["mode"], "open")
            self.assertEqual(e["settings"], agy.run_settings(run_spec(root / "work")))
            self.assertEqual(Path(e["cwd"]).resolve(), (root / "work").resolve())
            cur = e["current"]
            self.assertEqual((cur["run_id"], cur["kind"], cur["player"], cur["lane"], cur["cost_key"], cur["title"]),
                             (r.run_id, "execute", "gemini", "main", "execute", "T"))
            self.assertEqual(cur["model"], "gemini-4-neon-high")
            self.assertEqual(Path(cur["log"]), Path(r.log))
            hooks = json.loads((root / "hooks.json").read_text(encoding="utf-8"))
            self.assertEqual(hooks[agy.HOOK_NAME], agy.hook_entry(support.CODE, claude.hook_python()))

    def test_a_home_rule_reaches_agy_as_the_home_folder(self) -> None:
        """R019 (G3 fix check, `safety`): the settings agy is started with deny the home folder a `~` rule names; in Ubuntu
        without a known home such a run never starts, and leaves nothing."""
        with support.temp_root() as root:
            kw = {"deny": ["Read(~/.ssh/**)"]}
            _, r = self.go(root, spec_kw=kw, home=root / "me")
            self.assertIn(f"read_file({(root / 'me').resolve() / '.ssh'})", echo(r)["settings"]["permissions"]["deny"])
            ctx, r = self.go(root, spec_kw={**kw, "ubuntu": True}, ubuntu={"ready": True}, home=root / "me")
            self.assertEqual(r.stop, f"{agy.UNREACHED}: a deny rule names the home folder, and Ubuntu's isn't known")
            self.nothing_left(ctx)

    def test_what_may_never_be_read_reaches_agy_and_the_gate(self) -> None:
        """R019 (real check R1, `safety`): the run starts with the whole paths among its rules and with the rules in the gate's
        file, a `~` rule by the home it was given; in Ubuntu with Ubuntu's paths and home."""
        with support.temp_root() as root:
            (root / "work" / "deep").mkdir(parents=True)
            secret = root / "work" / "deep" / "x.csv"
            secret.write_text("x", encoding="utf-8")
            kw = {"deny": ["Read(*.csv)", "Read(~/keys/*.pem)"]}
            _, r = self.go(root, spec_kw=kw, home=root / "me")
            self.assertIn(f"read_file({secret})", echo(r)["settings"]["permissions"]["deny"])
            self.assertEqual(echo(r)["gate"], agy.gate_state(run_spec(root / "work", **kw), home=root / "me"))
            self.assertNotEqual(echo(r)["gate"], agy.gate_state(run_spec(root / "work", **kw)))
            kw["ubuntu"] = True
            state = {"ready": True, "distro": "Ubuntu-24.04", "home": "/home/u"}
            _, r = self.go(root, spec_kw=kw, ubuntu=state, exe=None, popen=via_ubuntu(fake_exe(root, "ok"), []), home=root / "me")
            self.assertIn(f"read_file({wsl.to_linux(secret)})", echo(r)["settings"]["permissions"]["deny"])
            held = agy.gate_state(run_spec(root / "work", **kw), home=root / "me", ubuntu_home="/home/u")
            self.assertEqual(echo(r)["gate"], held)
            self.assertEqual([entry["folder"] for entry in held["never_read"]], [wsl.to_linux(root / "work"), ""])
            self.assertIn("home/u/keys/", held["never_read"][1]["paths"])

    def test_the_log_holds_every_line_of_the_stream(self) -> None:
        """G026: each line of the stream is logged as {"t", "msg"}, the first is agy's init."""
        with support.temp_root() as root:
            _, r = self.go(root)
            lines = [json.loads(x) for x in Path(r.log).read_text(encoding="utf-8").splitlines()]
            self.assertEqual(lines[0]["msg"]["event"], "init")
            self.assertEqual(lines[-1]["msg"]["event"], "result")
            self.assertTrue(all(isinstance(x["t"], float) for x in lines))

    def test_odd_stream_lines_are_data_and_never_stop_the_run(self) -> None:
        """Silent question 2: text, a JSON list, a step that isn't an object, thinking counts that aren't numbers, a result
        that isn't an object, a step index that can't be a key: all logged or skipped; the run still ends right."""
        with support.temp_root() as root:
            _, r = self.go(root, "junk")
            self.assertEqual((r.stop, r.reply, r.session_id), ("finished", "Done.", "conv-123"))
            raw = [json.loads(x)["msg"] for x in Path(r.log).read_text(encoding="utf-8").splitlines()]
            self.assertIn({"raw": "plain text"}, raw)
            self.assertIn({"raw": "[1, 2]"}, raw)
            self.assertEqual(r.commands, [{"cmd": "pytest -q", "ok": True}])

    def test_a_reading_after_the_run_is_saved_for_the_next_job(self) -> None:
        """G026: the quota read after the run (only when the decision had one) goes to state\\gemini_usage.json, once it
        has a good `at`; one without is not saved; a reader that fails is no reading and never the run's end."""
        reading = {"at": time.time(), "five_hour": {"started": True, "used": 33.0}}
        with support.temp_root() as root:
            ctx, r = self.go(root, before={}, read_quota=lambda: reading)
            self.assertEqual(r.usage_after, 33.0)
            self.assertEqual(json.loads((ctx.state / "gemini_usage.json").read_text(encoding="utf-8")), reading)
            other = root / "b"
            other.mkdir()
            ctx, r = self.go(other, before={}, read_quota=lambda: {"five_hour": {"started": True, "used": 5.0}})
            self.assertEqual(r.usage_after, 5.0)
            self.assertFalse((ctx.state / "gemini_usage.json").exists())
            other = root / "c"
            other.mkdir()
            with self.assertLogs("thinkerer", "WARNING"):
                ctx, r = self.go(other, before={"five_hour": {"started": True, "used": 10.0}}, read_quota=lambda: 1 / 0)
            self.assertEqual((r.stop, r.usage_before, r.usage_after), ("finished", 10.0, 10.0))
            other = root / "d"
            other.mkdir()
            ctx, r = self.go(other, read_quota=lambda: {"at": time.time(), "five_hour": {"started": True, "used": 50.0}})
            self.assertIsNone(r.usage_after)            # no decision reading: none is asked for
            self.assertFalse((ctx.state / "gemini_usage.json").exists())

    def test_a_newer_saved_reading_is_kept(self) -> None:
        """G026 (G3 check S8): when two lanes end close together, the reading taken earlier never replaces a newer one
        already saved; one as new or newer replaces it, and so does one saved from far ahead (the clock went back)."""
        now = time.time()
        mine = {"at": now, "five_hour": {"started": True, "used": 33.0}}
        with support.temp_root() as root:
            ctx = context(root)
            saved = ctx.state / "gemini_usage.json"
            newer = {"at": now + 60, "five_hour": {"started": True, "used": 40.0}}
            files.write_json(saved, newer)
            _, r = self.go(root, ctx=ctx, before={}, read_quota=lambda: mine)
            self.assertEqual(r.usage_after, 33.0)
            self.assertEqual(json.loads(saved.read_text(encoding="utf-8")), newer)
            for other in ({"at": now, "five_hour": {"started": True, "used": 1.0}},
                          {"at": now + 2 * agy.quota.QUOTA_EVERY, "five_hour": {"started": True, "used": 1.0}},
                          {"at": "x"}, [1]):
                files.write_json(saved, other)
                self.go(root, ctx=ctx, before={}, read_quota=lambda: mine)
                self.assertEqual(json.loads(saved.read_text(encoding="utf-8")), mine, other)

    def test_another_player_uses_its_own_group_and_lane(self) -> None:
        """G026, call (player): `spec.meta["player"]` names the player; its quota group is the one read, the result and the
        lane's current file say who ran it, and the reply lane writes its own file."""
        before = {"five_hour": {"started": True, "used": 80.0},
                  "claude_group": {"five_hour": {"started": True, "used": 7.0}}}
        with support.temp_root() as root:
            ctx, r = self.go(root, before=before, spec_kw={"meta": {"player": "agy_claude"}, "lane": "reply"})
            self.assertEqual((r.player, r.usage_before), ("agy_claude", 7.0))
            self.assertEqual((echo(r)["current"]["player"], echo(r)["current"]["lane"]), ("agy_claude", "reply"))
            self.nothing_left(ctx, "reply")


class Refused(Go):
    def test_no_agy_is_never_reached(self) -> None:
        """G028: v1's: no agy found stops with 'error: the run never reached Gemini', and nothing is left behind."""
        with support.temp_root() as root:
            with mock.patch.object(agy, "find_agy", return_value=None):
                ctx, r = self.go(root, exe=None)
            self.assertEqual(r.stop, f"{agy.UNREACHED}: agy.exe not found")
            self.assertFalse(agy.is_failure(r.stop))
            self.nothing_left(ctx)
            for bad in ([], [""], ["no-such-agy-program-xyz"]):
                _, r = self.go(root, exe=bad)
                self.assertEqual(r.stop, f"{agy.UNREACHED}: agy.exe not found", bad)
            self.assertFalse((root / "hooks.json").exists())

    def test_a_hooks_file_that_cant_be_changed_stops_the_run_before_it_starts(self) -> None:
        """R023, silent question 1: the run is refused with the problem, agy is never started, and the file is as it was."""
        def popen(*a: Any, **k: Any) -> Any:
            raise AssertionError("agy must not start")

        with support.temp_root() as root:
            (root / "hooks.json").write_text("{broken", encoding="utf-8")
            ctx, r = self.go(root, popen=popen)
            self.assertTrue(r.stop.startswith(f"{agy.UNREACHED}: couldn't install the write gate in "), r.stop)
            self.assertFalse(agy.is_failure(r.stop))
            self.assertEqual((root / "hooks.json").read_text(encoding="utf-8"), "{broken")
            self.nothing_left(ctx)

    def test_a_rule_that_cannot_be_kept_stops_the_run_with_a_plain_sentence(self) -> None:
        """R019 (real check R1, `safety`): too many covered files, a folder that can't be listed or a rule that can't be
        read: agy never starts, nothing is left, and the stop says why. It is no failure of agy's."""
        def popen(*a: Any, **k: Any) -> Any:
            raise AssertionError("agy must not start")

        with support.temp_root() as root:
            (root / "work").mkdir()
            for i in range(3):
                (root / "work" / f"{i}.csv").write_text("x", encoding="utf-8")
            (root / "work" / "plan.md").write_text("x", encoding="utf-8")
            for deny, most, why in (
                    ("Read(*.csv)", 2, "the files it may never read are 3 separate files and folders, and a Gemini run can be "
                                       "kept from 2 at most (a rule for a whole folder counts as one)"),
                    ("Read(/raw/**", 500, "a deny rule can't be understood: Read(/raw/**")):
                with mock.patch.object(agy, "MOST_DENIED", most):
                    ctx, r = self.go(root, popen=popen, spec_kw={"deny": [deny]})
                self.assertEqual(r.stop, f"{agy.UNREACHED}: {why}")
                self.assertFalse(agy.is_failure(r.stop))
                self.nothing_left(ctx)
            with mock.patch.object(agy.os, "scandir", side_effect=PermissionError("no")):
                ctx, r = self.go(root, popen=popen)
            self.assertEqual(r.stop, f"{agy.UNREACHED}: work can't be looked through for files it may never read (PermissionError)")
            self.nothing_left(ctx)

    def test_without_the_runner_mark_nothing_starts(self) -> None:
        """S016: v1's test: a start without IDLE_RUNNER is a RuntimeError, after the run's files are removed."""
        def popen(*a: Any, **k: Any) -> Any:
            raise AssertionError("agy must not start")

        with support.temp_root() as root:
            ctx = context(root)
            with mock.patch.object(agy, "child_env", return_value={}):
                with self.assertRaises(RuntimeError):
                    self.go(root, ctx=ctx, popen=popen)
            self.nothing_left(ctx)
            self.assertEqual(list((ctx.logs).rglob("*.jsonl")), [])

    def test_an_unsafe_command_is_never_started(self) -> None:
        """S012: if the command or settings fail the safety check the run raises, and nothing of it is left."""
        with support.temp_root() as root:
            ctx = context(root)
            with mock.patch.object(agy, "run_settings", return_value={"toolPermission": "ask"}):
                with self.assertRaises(RuntimeError):
                    self.go(root, ctx=ctx)
            self.nothing_left(ctx)

    def test_a_process_that_wont_start_is_an_error_not_a_try(self) -> None:
        """G028: popen failing leaves no files and is not agy's failure."""
        def popen(*a: Any, **k: Any) -> Any:
            raise OSError(2, "No such file")

        with support.temp_root() as root:
            ctx, r = self.go(root, popen=popen)
            self.assertEqual(r.stop, "error: agy could not be started (No such file)")
            self.assertFalse(agy.is_failure(r.stop))
            self.nothing_left(ctx)
            self.assertEqual(list(ctx.logs.rglob("*.jsonl")), [])

    def test_ubuntu_not_ready_is_never_reached(self) -> None:
        """G028: v1's: a run for Ubuntu while it isn't ready never starts."""
        def popen(*a: Any, **k: Any) -> Any:
            raise AssertionError("agy must not start")

        with support.temp_root() as root:
            _, r = self.go(root, spec_kw={"ubuntu": True}, ubuntu={"ready": False, "why": "no distro"}, popen=popen)
            self.assertEqual((r.stop, r.ubuntu), (f"{agy.UNREACHED}: Ubuntu isn't ready (no distro)", True))

    def test_a_run_in_ubuntu_starts_agy_there_with_its_own_hook(self) -> None:
        """S012, R023: wsl.exe starts Ubuntu's agy in the run's folder with Ubuntu paths and WSLENV naming the mark and the
        gate; Ubuntu's hooks file gets python3 and the code's /mnt path; an Ubuntu without a known home has no hook."""
        state = {"ready": True, "distro": "Ubuntu-24.04", "home": "/home/u"}
        with support.temp_root() as root:
            seen: list[tuple[list[str], dict[str, Any]]] = []
            ctx = context(root)
            fake = fake_exe(root, "ok")
            _, r = self.go(root, ctx=ctx, spec_kw={"ubuntu": True}, ubuntu=state, exe=None,
                           popen=via_ubuntu(fake, seen))
            cmd, kw = seen[0]
            self.assertEqual(cmd[:7], ["wsl.exe", "-d", "Ubuntu-24.04", "--cd", wsl.to_linux(root / "work"), "-e",
                                       "/home/u/.local/bin/agy"])
            self.assertEqual(cmd[cmd.index("--settings") + 1], wsl.to_linux(ctx.state / "run-files" / r.run_id / "settings.json"))
            self.assertEqual(kw["env"]["WSLENV"], ":".join(x for x in (os.environ.get("WSLENV", ""), "IDLE_RUNNER",
                                                                   "IDLE_RUNNER_GATE/p") if x))
            self.assertEqual((r.stop, r.ubuntu), ("finished", True))
            hooks = json.loads((root / "hooks.json").read_text(encoding="utf-8"))
            self.assertEqual(hooks[agy.HOOK_NAME]["PreToolUse"][0]["hooks"][0]["command"],
                             "python3 " + wsl.to_linux(support.CODE / "hooks" / "agy_gate.py"))
            _, r = self.go(root, spec_kw={"ubuntu": True}, ubuntu={"ready": True}, hooks_file=None)
            self.assertEqual(r.stop, f"{agy.UNREACHED}: Ubuntu's home isn't known, so the write gate can't be installed there")


class Endings(Go):
    def test_refused_actions_fail_even_with_exit_zero(self) -> None:
        """G027: v1's: denied actions fail the run, with their names; the denials are kept."""
        with support.temp_root() as root:
            _, r = self.go(root, "denied")
            self.assertEqual((r.exit_code, r.stop, len(r.denials)), (0, "error: agy refused an action (Read)", 1))
            self.assertTrue(agy.is_failure(r.stop))

    def test_an_empty_response_fails_even_with_exit_zero(self) -> None:
        """G027: v1's: a blank reply is an error."""
        with support.temp_root() as root:
            _, r = self.go(root, "empty")
            self.assertEqual((r.exit_code, r.stop), (0, "error: agy returned an empty response"))
            self.assertTrue(agy.is_failure(r.stop))

    def test_a_log_that_doesnt_prove_the_sandbox_fails_the_run(self) -> None:
        """S014: v1's: a log without the proof, found when the run ends (its log never says its settings started, so
        the run is not killed earlier), is 'killed: <NO_SANDBOX> (problems)'."""
        with support.temp_root() as root:
            _, r = self.go(root, log="I1215 1 x] nothing useful here\n")
            self.assertFalse(r.sandbox_enabled)
            self.assertTrue(r.stop.startswith("killed: " + agy.NO_SANDBOX + " (missing "), r.stop)
            self.assertIn("missing 'Print mode: enabling terminal sandbox for this session'", r.stop)
            self.assertTrue(agy.is_failure(r.stop))

    def test_a_run_whose_log_shows_no_sandbox_is_killed_while_it_runs(self) -> None:
        """S014: once agy's init is out and its log says its settings started, a missing proof (or a wider workspace) kills
        it at once, saying what: the sandbox line only, or the workspace too."""
        with support.temp_root() as root:
            began = time.time()
            _, r = self.go(root, "bad_log_slow", log=BAD_LOG)
            self.assertLess(time.time() - began, 15)
            self.assertEqual(r.stop, "killed: " + agy.NO_SANDBOX)
            wide = BAD_LOG + "I1215 1 x] workspaceDirs=[C:\\] appDataDir=y\n"
            _, r = self.go(root, "bad_log_slow", log=wide)
            self.assertEqual(r.stop, "killed: " + agy.NO_SANDBOX + " (agy took C:\\ as its workspace)")

    def test_a_write_outside_the_list_fails_the_run(self) -> None:
        """S015, S017: v1's second check: a protected file agy changed is named; a write on the list is fine."""
        with support.temp_root() as root:
            _, r = self.go(root, "write_outside")
            self.assertEqual(r.stop, f"{agy.WROTE_OUTSIDE} (PROPOSAL.md)")
            self.assertTrue(agy.is_failure(r.stop))
            _, r = self.go(root, "write_allowed")
            self.assertEqual(r.stop, "finished")

    @unittest.skipUnless(os.name == "nt", "only Windows paths can be on another drive, with no path between them")
    def test_a_change_on_another_drive_is_named_in_full(self) -> None:
        """S015 (G3 check S9): a file changed outside the list in an extra folder on another drive than the run's has no
        path relative to the run's folder (Windows' relpath raises ValueError); it is named in full and the run ends with
        its stop, nothing left behind."""
        elsewhere = "D:\\shared\\notes.txt"
        with support.temp_root() as root, mock.patch.object(agy, "outside_changes", return_value=[elsewhere]):
            ctx, r = self.go(root)
            self.assertEqual(r.stop, f"{agy.WROTE_OUTSIDE} ({elsewhere})")
            self.assertTrue(agy.is_failure(r.stop))
            self.nothing_left(ctx)

    def test_the_stop_when_agy_ends_with_an_error(self) -> None:
        """S017, G028: no answer at all is 'never reached' (not a try), an error after one is a lost connection (not a try),
        a quota error is not a try, any other error is agy's own failure (a try)."""
        with support.temp_root() as root:
            _, r = self.go(root, "silent_fail")
            self.assertTrue(r.stop.startswith(f"{agy.UNREACHED} (no internet, or agy couldn't start): "), r.stop)
            self.assertFalse(agy.is_failure(r.stop))
            _, r = self.go(root, "lost")
            self.assertEqual(r.stop, f"{agy.DISCONNECTED}: read tcp: ECONNRESET")
            self.assertFalse(agy.is_failure(r.stop))
            _, r = self.go(root, "exhausted")
            self.assertEqual(r.stop, "error: agy ended with RESOURCE_EXHAUSTED: quota exceeded for today")
            self.assertFalse(agy.is_failure(r.stop))
            _, r = self.go(root, "failed")
            self.assertEqual(r.stop, "error: agy ended with ERROR: the model gave up")
            self.assertTrue(agy.is_failure(r.stop))


class Watching(Go):
    def test_the_test_timers_force_a_wrap_up_or_a_kill(self) -> None:
        """R022: v1's: the timers end the run with 'wrap-up: test: ...' and 'killed: test: ...'; a wrap-up ends the process
        at once, and nothing is left running or behind."""
        with support.temp_root() as root:
            ctx, r = self.go(root, "slow", test_wrap_after=0.1)
            self.assertEqual(r.stop, "wrap-up: test: forced wrap-up after 0.1 s")
            self.nothing_left(ctx)
            self.assertFalse(agy.is_failure(r.stop))
            ctx, r = self.go(root, "slow", test_kill_after=0.1)
            self.assertEqual(r.stop, "killed: test: forced kill after 0.1 s")
            self.nothing_left(ctx)

    def test_the_run_wraps_up_at_the_five_hour_limit(self) -> None:
        """Q040: v1's: with a reader, the quota is read every QUOTA_CHECK_EVERY seconds and the run wraps up at the cap,
        which is not a failure."""
        with support.temp_root() as root, mock.patch.object(agy, "QUOTA_CHECK_EVERY", 0):
            _, r = self.go(root, "slow", read_quota=lambda: {"five_hour": {"started": True, "used": 91.0}}, five_cap=90)
            self.assertEqual(r.stop, "wrap-up: Gemini's 5-hour usage reached 91% (limit 90%)")
            self.assertFalse(agy.is_failure(r.stop))
            _, r = self.go(root, "slow", five_cap=90, spec_kw={"meta": {"player": "agy_claude"}},
                           read_quota=lambda: {"claude_group": {"five_hour": {"started": True, "used": 91.0}}})
            self.assertEqual(r.stop, "wrap-up: Claude in Antigravity's 5-hour usage reached 91% (limit 90%)")

    def test_the_cap_comes_from_the_settings_unless_given(self) -> None:
        """Q040 (the brief): `five_cap` defaults to the player's limit in the settings; a reading below the cap, or one
        without a started window, doesn't wrap the run up."""
        settings = {"players": {"gemini": {"five_hour_cap": 30}}}
        with support.temp_root() as root, mock.patch.object(agy, "QUOTA_CHECK_EVERY", 0):
            _, r = self.go(root, "slow", ctx=context(root, settings=settings),
                           read_quota=lambda: {"five_hour": {"started": True, "used": 35.0}})
            self.assertEqual(r.stop, "wrap-up: Gemini's 5-hour usage reached 35% (limit 30%)")
            _, r = self.go(root, "short", ctx=context(root, settings=settings),
                           read_quota=lambda: {"five_hour": {"started": True, "used": 25.0}})
            self.assertEqual(r.stop, "finished")
            _, r = self.go(root, "short", ctx=context(root, settings=settings),
                           read_quota=lambda: {"five_hour": {"started": False, "used": 99.0}})
            self.assertEqual(r.stop, "finished")

    def test_a_think_with_no_end_is_killed(self) -> None:
        """S014 (v1's runaway rule, agy's sentence): 'killed: runaway: thought about N tokens in one go'."""
        with support.temp_root() as root:
            _, r = self.go(root, "thinking")
            self.assertEqual(r.stop, "killed: runaway: thought about 70,000 tokens in one go")
            self.assertTrue(watch.is_runaway(r.stop))

    def test_the_length_of_the_run_and_the_pause_file_wrap_it_up(self) -> None:
        """R022: the run's length and PAUSE end a run the way v1's loop did, with v1's words."""
        with support.temp_root() as root:
            cfg = copy.deepcopy(config.load(None, support.CODE))
            cfg["runs"]["max_run_minutes"] = 0.01
            _, r = self.go(root, "slow", cfg=cfg)
            self.assertEqual(r.stop, "wrap-up: the run reached 0.01 minutes")
            ctx = context(root)
            files.write_text(ctx.data / "PAUSE", "")
            _, r = self.go(root, "slow", ctx=ctx)
            self.assertEqual(r.stop, "wrap-up: you paused idle runs")

    def test_the_users_own_use_wraps_up_only_when_asked_to_watch(self) -> None:
        """R022 (call): `watch_user` makes the user's use of Claude Code a reason to wrap up; by default it is ignored, as
        v1 ignored it for Gemini."""
        with support.temp_root() as root, mock.patch.object(activity, "last_activity", return_value=time.time() + 100):
            _, r = self.go(root, "slow", watch_user=True)
            self.assertEqual(r.stop, "wrap-up: you started using Claude Code")
            _, r = self.go(root, "short")
            self.assertEqual(r.stop, "finished")

    def test_the_users_activity_can_be_given(self) -> None:
        """R022 (G3 check S7): `last_activity` gives the user's last use of Claude Code, as it does for a Claude run;
        with it the run never looks at Claude Code's own files (`activity.last_activity`)."""
        with support.temp_root() as root, \
                mock.patch.object(activity, "last_activity", side_effect=AssertionError("~\\.claude was read")):
            _, r = self.go(root, "slow", watch_user=True, last_activity=lambda: time.time() + 100)
            self.assertEqual(r.stop, "wrap-up: you started using Claude Code")
            _, r = self.go(root, "short", watch_user=True, last_activity=lambda: None)
            self.assertEqual(r.stop, "finished")

    def test_killing_in_ubuntu_stops_what_runs_there(self) -> None:
        """Z21: a killed run in Ubuntu also has its processes there stopped, by the run's settings path."""
        state = {"ready": True, "distro": "Ubuntu-24.04", "home": "/home/u"}
        with support.temp_root() as root, mock.patch.object(wsl, "stop_runs") as stop:
            ctx = context(root)
            _, r = self.go(root, "slow", ctx=ctx, spec_kw={"ubuntu": True}, ubuntu=state, exe=None, test_kill_after=0.1,
                           popen=via_ubuntu(fake_exe(root, "slow"), []))
            self.assertEqual(r.stop, "killed: test: forced kill after 0.1 s")
            marker = stop.call_args.args[1]
            self.assertTrue(marker.startswith("/mnt/") and marker.endswith(f"/run-files/{r.run_id}/settings.json"), marker)


class Command(unittest.TestCase):
    def test_the_command_line(self) -> None:
        """S012: v1's command: the flags, the run's settings and log, the timeout of the run plus its grace in whole
        minutes (at least 1), the extra folders; checked before it is returned; the model is the one given."""
        with support.temp_root() as root:
            sp = run_spec(root / "w", add_dirs=[root / "shared"])
            settings = agy.run_settings(sp)
            cfg = config.load(None, support.CODE)
            cmd = agy.command(["agy.exe"], sp, root / "a.log", cfg, settings, root / "s.json", model="neon")
            self.assertEqual(cmd[0], "agy.exe")
            self.assertEqual(cmd[cmd.index("--model") + 1], "neon")
            self.assertEqual(cmd[cmd.index("--settings") + 1], str(root / "s.json"))
            self.assertEqual(cmd[cmd.index("--add-dir") + 1], str(root / "shared"))
            self.assertEqual(cmd[cmd.index("--print-timeout") + 1], "50m")
            tiny = copy.deepcopy(cfg)
            tiny["runs"].update(max_run_minutes=0, wrap_up_grace_minutes=0)
            cmd = agy.command(["a", "b"], sp, root / "a.log", tiny, settings, root / "s.json", model="neon")
            self.assertEqual((cmd[:2], cmd[cmd.index("--print-timeout") + 1]), (["a", "b"], "1m"))
            with self.assertRaises(RuntimeError):
                agy.command(["agy"], sp, root / "a.log", cfg, {**settings, "toolPermission": "ask"}, root / "s.json",
                            model="neon")

    def test_the_command_line_in_ubuntu(self) -> None:
        """S012: in Ubuntu agy is Ubuntu's own (or the one on its PATH when its home isn't known), every path in Ubuntu's
        form; the temp-folder denial is Ubuntu's too."""
        with support.temp_root() as root:
            sp = run_spec(root / "w", ubuntu=True, add_dirs=[root / "shared"])
            settings = agy.run_settings(sp)
            cfg = config.load(None, support.CODE)
            cmd = agy.command(["agy.exe"], sp, root / "a.log", cfg, settings, root / "s.json", model="n",
                              ubuntu={"home": "/home/u", "distro": "Ubuntu-24.04"})
            self.assertEqual(cmd[:7], ["wsl.exe", "-d", "Ubuntu-24.04", "--cd", wsl.to_linux(root / "w"), "-e",
                                       "/home/u/.local/bin/agy"])
            self.assertEqual(cmd[cmd.index("--log-file") + 1], wsl.to_linux(root / "a.log"))
            self.assertEqual(cmd[cmd.index("--add-dir") + 1], wsl.to_linux(root / "shared"))
            self.assertEqual(agy.command([], sp, root / "a.log", cfg, settings, root / "s.json", model="n")[6], "agy")

    def test_the_safety_check_in_odd_cases(self) -> None:
        """S012: v1's refusals, and a --mode that is the last word is a refusal too (no IndexError)."""
        with support.temp_root() as root:
            settings = agy.run_settings(run_spec(root))
            ok = ["agy", "--mode", "accept-edits", "--sandbox", "--settings", "s", "--log-file", "l"]
            agy.assert_safe_command(ok, settings)
            for bad in (ok + ["--mode=auto"], ok + ["--dangerously-allow"], ["agy", "--sandbox", "--settings", "s",
                        "--log-file", "l", "--mode"], ["agy"], [x for x in ok if x != "--log-file"]):
                with self.assertRaises(RuntimeError, msg=bad):
                    agy.assert_safe_command(bad, settings)
            for broken in ({**settings, "permissions": "x"}, {**settings, "permissions": {"deny": "x"}},
                           {k: v for k, v in settings.items() if k != "permissions"}):
                with self.assertRaises(RuntimeError):
                    agy.assert_safe_command(ok, broken)
            ubuntu = agy.run_settings(run_spec(root, ubuntu=True))
            agy.assert_safe_command(ok, ubuntu, ubuntu=True)
            with self.assertRaises(RuntimeError):
                agy.assert_safe_command(ok, settings, ubuntu=True)


class HooksFile(unittest.TestCase):
    def test_the_entry_is_updated_beside_others_and_left_alone_when_right(self) -> None:
        """R023: an out-of-date entry of v2's is replaced; v1's and the others keep their values; a second call writes
        nothing; a BOM at the start of the file is read through; a missing folder is made."""
        with support.temp_root() as root:
            hooks = root / "a" / "hooks.json"
            hooks.parent.mkdir()
            old = {"PreToolUse": []}
            hooks.write_bytes(b"\xef\xbb\xbf" + json.dumps({agy.HOOK_NAME: old, "idea-thinkerer-gate": V1_ENTRY,
                                                          "n": [1, {"b": None}]}).encode("utf-8"))
            self.assertIsNone(agy.ensure_gate_hook(support.CODE, hooks, "py"))
            data = json.loads(hooks.read_text(encoding="utf-8"))
            self.assertEqual(data[agy.HOOK_NAME], agy.hook_entry(support.CODE, "py"))
            self.assertEqual((data["idea-thinkerer-gate"], data["n"]), (V1_ENTRY, [1, {"b": None}]))
            self.assertIsNone(agy.ensure_gate_hook(support.CODE, hooks, "py"))
            changed = agy.ensure_gate_hook(support.CODE, hooks, "other-python")
            self.assertIsNone(changed)
            self.assertIn("other-python ", hooks.read_text(encoding="utf-8"))
            deep = root / "x" / "y" / "hooks.json"
            self.assertIsNone(agy.ensure_gate_hook(support.CODE, deep, "py"))
            self.assertTrue(deep.is_file())

    def test_files_that_cant_be_read_stay_as_they_are(self) -> None:
        """R023, silent question 1: an empty file, a folder in its place and a file that isn't UTF-8 each give a problem
        and are not changed; the sentence names the file."""
        with support.temp_root() as root:
            empty = root / "empty.json"
            empty.write_text("", encoding="utf-8")
            problem = agy.ensure_gate_hook(support.CODE, empty, "py")
            self.assertTrue(problem is not None and problem.startswith(f"couldn't install the write gate in {empty} "))
            self.assertEqual(empty.read_bytes(), b"")
            folder = root / "folder.json"
            folder.mkdir()
            self.assertIn("can't be read", agy.ensure_gate_hook(support.CODE, folder, "py") or "")
            binary = root / "bin.json"
            binary.write_bytes(b"\xff\xfe{}")
            self.assertIsNotNone(agy.ensure_gate_hook(support.CODE, binary, "py"))
            self.assertEqual(binary.read_bytes(), b"\xff\xfe{}")

    def test_a_path_with_spaces_is_quoted_so_the_gate_still_starts(self) -> None:
        """R023 (G3 check M3): agy hands the hook's command to cmd.exe (or Ubuntu's shell) as it is written, so a Python
        or a code folder with a space in its path would start nothing, and agy, which skips a hook that fails, would run
        without its write gate. Each part with a space is put in double quotes; without spaces the command stays
        `<python> <script>`."""
        def command(code: Path, python: str) -> str:
            found: str = agy.hook_entry(code, python)["PreToolUse"][0]["hooks"][0]["command"]
            return found

        spaced, plain = Path("C:\\My Projects\\thinkerer\\v2"), Path("C:\\x\\v2")
        python = "C:\\Program Files\\Python313\\python.exe"
        self.assertEqual(command(spaced, python),
                         '"C:\\Program Files\\Python313\\python.exe" "C:/My Projects/thinkerer/v2/hooks/agy_gate.py"')
        self.assertEqual(command(plain, python), '"C:\\Program Files\\Python313\\python.exe" C:/x/v2/hooks/agy_gate.py')
        self.assertEqual(command(Path("/mnt/c/My Projects/v2"), "python3"),
                         'python3 "/mnt/c/My Projects/v2/hooks/agy_gate.py"')
        self.assertEqual(command(plain, "py"), "py C:/x/v2/hooks/agy_gate.py")
        with support.temp_root() as root:
            hooks = root / "hooks.json"
            self.assertIsNone(agy.ensure_gate_hook(spaced, hooks, python))
            self.assertEqual(json.loads(hooks.read_text(encoding="utf-8"))[agy.HOOK_NAME], agy.hook_entry(spaced, python))

    def test_two_lanes_installing_at_once_leave_one_good_entry(self) -> None:
        """R023, silent question 5: the file is replaced whole each time, so threads installing together never leave it
        half written; repeated."""
        with support.temp_root() as root:
            hooks = root / "hooks.json"
            hooks.write_text(json.dumps({"other": {"x": 1}}), encoding="utf-8")
            for _ in range(5):
                hooks.write_text(json.dumps({"other": {"x": 1}}), encoding="utf-8")
                results: list[str | None] = []
                threads = [threading.Thread(target=lambda: results.append(agy.ensure_gate_hook(support.CODE, hooks, "py")))
                           for _ in range(4)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
                data = json.loads(hooks.read_text(encoding="utf-8"))
                self.assertEqual(data, {"other": {"x": 1}, agy.HOOK_NAME: agy.hook_entry(support.CODE, "py")})
                self.assertEqual(results, [None] * 4)


class Finding(unittest.TestCase):
    def test_find_agy(self) -> None:
        """G028: v1's lookup: AGY_PATH (a file, or nothing), PATH, WinGet's link, WinGet's packages; none."""
        with support.temp_root() as root:
            exe = root / "my-agy.exe"
            exe.write_text("x", encoding="utf-8")
            with mock.patch.dict(os.environ, {"AGY_PATH": str(exe)}), mock.patch.object(agy.shutil, "which", return_value="p"):
                self.assertEqual(agy.find_agy(root), str(exe))
            with mock.patch.dict(os.environ, {"AGY_PATH": str(root / "missing.exe")}), \
                    mock.patch.object(agy.shutil, "which", return_value="p"):
                self.assertIsNone(agy.find_agy(root))
            with mock.patch.dict(os.environ):
                os.environ.pop("AGY_PATH", None)
                with mock.patch.object(agy.shutil, "which", return_value="C:\\bin\\agy.exe"):
                    self.assertEqual(agy.find_agy(root), "C:\\bin\\agy.exe")
                with mock.patch.object(agy.shutil, "which", return_value=None):
                    self.assertIsNone(agy.find_agy(root))
                    winget = root / "AppData" / "Local" / "Microsoft" / "WinGet"
                    pkg = winget / "Packages" / "Google.AntigravityCLI_x" / "bin"
                    pkg.mkdir(parents=True)
                    (pkg / "agy.exe").write_text("x", encoding="utf-8")
                    self.assertEqual(agy.find_agy(root), str(pkg / "agy.exe"))
                    (winget / "Links").mkdir()
                    (winget / "Links" / "agy.exe").write_text("x", encoding="utf-8")
                    self.assertEqual(agy.find_agy(root), str(winget / "Links" / "agy.exe"))

    def test_usage_text_asks_for_json_without_a_window(self) -> None:
        """G026 (for quota.fresh_quota): `agy usage --json`, UTF-8 with replacement, no window, a timeout and no stdin;
        a timeout and a missing agy give None; a non-text answer too."""
        seen: list[tuple[list[str], dict[str, Any]]] = []

        class Done:
            returncode, stdout = 0, "{}"

        def run(cmd: list[str], **kw: Any) -> Done:
            seen.append((cmd, kw))
            return Done()

        self.assertEqual(agy.usage_text(exe=["agy", "--x"], run=run, timeout=7), "{}")
        cmd, kw = seen[0]
        self.assertEqual(cmd, ["agy", "--x", "usage", "--json"])
        self.assertEqual((kw["timeout"], kw["encoding"], kw["errors"], kw["text"], kw["stdin"]),
                         (7, "utf-8", "replace", True, subprocess.DEVNULL))
        self.assertEqual(kw["creationflags"], claude.NO_WINDOW)

        def slow(*a: Any, **k: Any) -> Done:
            raise subprocess.TimeoutExpired("agy", 7)

        self.assertIsNone(agy.usage_text(exe=["agy"], run=slow))
        Done.stdout = b"bytes"      # type: ignore[assignment]
        self.assertIsNone(agy.usage_text(exe=["agy"], run=run))
        with mock.patch.object(agy, "find_agy", return_value=None):
            self.assertIsNone(agy.usage_text())
        with mock.patch.object(agy, "find_agy", return_value="agy.exe"):
            Done.stdout = "ok"
            self.assertEqual(agy.usage_text(run=run), "ok")
            self.assertEqual(seen[-1][0], ["agy.exe", "usage", "--json"])


class Reading(unittest.TestCase):
    def test_what_a_gemini_call_costs(self) -> None:
        """G026: v1's pricing: input whole, thinking as output, cache reads at the cached price; an unknown model is Neon;
        counts that aren't good numbers are 0."""
        used = {"input_tokens": 10000, "output_tokens": 500, "thinking_tokens": 200, "cache_read_tokens": 4000}
        self.assertAlmostEqual(agy.call_cost(used, "gemini-4-neon-high"), (30000 + 700 * 15 + 600) / 1e6)
        self.assertAlmostEqual(agy.call_cost(used, "claude-sonnet-5-5"), (20000 + 700 * 10 + 400) / 1e6)
        self.assertEqual(agy.call_cost(used, "something-new"), agy.call_cost(used, "gemini-4-neon"))
        bad = {"input_tokens": float("nan"), "output_tokens": True, "thinking_tokens": -5, "cache_read_tokens": "x"}
        self.assertEqual((agy.call_cost(bad, "m"), agy.call_cost({}, "m"), agy.call_cost(None, "m")), (0, 0, 0))

    def test_five_hour_use_from_a_reading(self) -> None:
        """Q040: the player's group, only a started window, only a good number."""
        g = {"five_hour": {"started": True, "used": 12.5}}
        both = {**g, "claude_group": {"five_hour": {"started": True, "used": 3.0}}}
        self.assertEqual((agy.five_used(g), agy.five_used(both, "agy_claude")), (12.5, 3.0))
        self.assertIsNone(agy.five_used(g, "agy_claude"))
        self.assertIsNone(agy.five_used(None))
        self.assertIsNone(agy.five_used({"five_hour": {"started": False, "used": 9.0}}))
        self.assertIsNone(agy.five_used({"five_hour": {"started": True}}))
        for used in (float("nan"), float("inf"), True, "9", -1, 5000):
            self.assertIsNone(agy.five_used({"five_hour": {"started": True, "used": used}}), used)
        self.assertIsNone(agy.five_used({"five_hour": "x"}))

    def test_commands_from_a_stream_log(self) -> None:
        """G026: v1's: the run_command steps in order, finished or failed or never finished; lines that aren't steps and
        steps with odd fields are ignored; a missing log gives none."""
        def line(msg: Any) -> str:
            return json.dumps({"t": 0, "msg": msg})

        def cmd(i: Any, state: str | None, text: str | None, name: str = "run_command") -> str:
            su: dict[str, Any] = {"step_index": i, "tool_name": name}
            if state:
                su["state"] = state
            if text is not None:
                su["tool_info"] = {"parameters": {"CommandLine": text}}
            return line({"event": "step_update", "step_update": su})

        with support.temp_root() as root:
            log = root / "x.jsonl"
            log.write_text("\n".join([
                cmd(1, "ACTIVE", "ls"), cmd(1, "DONE", "ls"), cmd(2, "ACTIVE", None), cmd(2, "ERROR", "make"),
                cmd(3, "ACTIVE", "sleep 9"), cmd(4, "CANCELLED", "x"), cmd(5, "DONE", "y", name="read_file"),
                cmd([1], "DONE", "z"), line({"event": "result"}), line("text"), "not json", "[1]",
                line({"event": "step_update", "step_update": "x"}),
                line({"event": "step_update", "step_update": {"tool_name": "run_command", "tool_info": "x"}})]),
                encoding="utf-8")
            self.assertEqual(agy.agy_commands(log), [
                {"cmd": "ls", "ok": True}, {"cmd": "make", "ok": False}, {"cmd": "sleep 9", "ok": None},
                {"cmd": "x", "ok": False}])
            self.assertEqual(agy.agy_commands(root / "missing.jsonl"), [])

    def test_a_step_index_that_is_true_is_not_step_1(self) -> None:
        """G026 (G3 check N4): `true` and `false` as a step index are not 1 and 0 (a bool hashes as one); such a step is
        skipped, as a list or a dict is."""
        with support.temp_root() as root:
            log = root / "x.jsonl"
            steps = [{"step_index": 1, "tool_name": "run_command", "state": "DONE",
                      "tool_info": {"parameters": {"CommandLine": "ls"}}},
                     {"step_index": True, "tool_name": "run_command", "state": "ERROR",
                      "tool_info": {"parameters": {"CommandLine": "rm"}}},
                     {"step_index": False, "tool_name": "run_command", "state": "DONE",
                      "tool_info": {"parameters": {"CommandLine": "x"}}}]
            log.write_text("\n".join(json.dumps({"t": 0, "msg": {"event": "step_update", "step_update": s}})
                                     for s in steps), encoding="utf-8")
            self.assertEqual(agy.agy_commands(log), [{"cmd": "ls", "ok": True}])

    def test_the_stop_of_a_run_that_ended_with_an_error(self) -> None:
        """S017: v1's `_net_stop` sentences; a stop that isn't "finished", or a success, is kept; a quota word anywhere in
        the stop makes it not agy's failure."""
        ok: dict[str, Any] = {"status": "SUCCESS"}
        self.assertEqual(agy.net_stop("wrap-up: x", False, 1, {}, ""), "wrap-up: x")
        self.assertEqual(agy.net_stop("finished", True, 0, ok, ""), "finished")
        self.assertEqual(agy.net_stop("finished", True, None, {}, ""), "finished")
        self.assertEqual(agy.net_stop("finished", False, 1, {}, "boom\ndial tcp\n"),
                         f"{agy.UNREACHED} (no internet, or agy couldn't start): dial tcp")
        self.assertEqual(agy.net_stop("finished", False, 1, {}, ""), f"{agy.UNREACHED} (no internet, or agy couldn't start)")
        self.assertEqual(agy.net_stop("finished", True, 1, {}, "getaddrinfo ENOTFOUND x"),
                         f"{agy.DISCONNECTED}: getaddrinfo ENOTFOUND x")
        self.assertEqual(agy.net_stop("finished", True, 2, {}, ""), "error: agy ended with exit 2")
        self.assertEqual(agy.net_stop("finished", True, 0, {"status": "error", "error": "a\nb" + "c" * 400}, "")[:40],
                         "error: agy ended with ERROR: a b" + "c" * 8)
        self.assertEqual(len(agy.net_stop("finished", True, 0, {"status": "X", "error": "c" * 400}, "")),
                         len("error: agy ended with X: ") + 150)
        self.assertFalse(agy.is_failure("error: agy ended with 429"))
        self.assertFalse(agy.is_failure("error: agy refused an action (rate-limit)"))


class Stopped(Go):
    """G5 step 40: agy's runs are asked and stopped as Claude's are."""

    def test_still_is_asked_and_the_prompt_is_never_given(self) -> None:
        """E36: after the current file is written; a reason ends the run before the prompt."""
        with support.temp_root() as root:
            asked: list[Any] = []
            ctx = context(root)

            def still() -> str | None:
                asked.append((runs.read_current(ctx, "main") or {}).get("reads"))
                return "it is private now"

            _ctx, r = self.go(root, "ok", ctx=ctx, still=still)
            self.assertEqual(r.stop, "killed: it is private now")
            self.assertEqual((r.reply, r.session_id in ("", "conv-123")), ("", True))
            self.assertEqual(asked, [[str(root / "work")]])
            self.nothing_left(ctx)

    def test_no_reason_runs_as_ever(self) -> None:
        """E36."""
        with support.temp_root() as root:
            _ctx, r = self.go(root, "ok", still=lambda: None)
            self.assertEqual((r.stop, r.reply), ("finished", "Done."))

    def test_the_stop_file_ends_a_working_run(self) -> None:
        """E36."""
        with support.temp_root() as root:
            ctx = context(root)

            def activity_of() -> float | None:
                for folder in (ctx.state / "run-files").iterdir():
                    (folder / "stop").write_text("you made its app more private", encoding="utf-8")
                return None

            _ctx, r = self.go(root, "slow", ctx=ctx, watch_user=True, last_activity=activity_of)
            self.assertEqual(r.stop, "killed: you made its app more private")
            self.assertLess(r.ended - r.started, 25)
            self.nothing_left(ctx)

    def leave(self, ctx: Context) -> None:
        for folder in (ctx.state / "run-files").iterdir():
            (folder / "stop").write_text("you made its app more private", encoding="utf-8")

    def test_a_stop_left_before_the_prompt_holds_it_back(self) -> None:
        """Group check M3: seen before the prompt is given, so nothing of the app is sent."""
        with support.temp_root() as root:
            ctx = context(root)

            def still() -> str | None:
                self.leave(ctx)
                return None

            with mock.patch.object(agy.claude, "feed") as feed:
                _ctx, r = self.go(root, "ok", ctx=ctx, still=still)
            self.assertEqual((r.stop, r.reply), ("killed: you made its app more private", ""))
            feed.assert_not_called()
            self.nothing_left(ctx)

    def test_a_stop_left_while_the_run_ends_still_counts(self) -> None:
        """Group check M3."""
        with support.temp_root() as root:
            ctx = context(root)
            real = runs.clear_current

            def clear(*args: Any) -> None:
                self.leave(ctx)
                real(*args)

            with mock.patch.object(agy.runs, "clear_current", clear):
                _ctx, r = self.go(root, "ok", ctx=ctx)
            self.assertEqual(r.stop, "killed: you made its app more private")
            self.nothing_left(ctx)


if __name__ == "__main__":
    unittest.main()
