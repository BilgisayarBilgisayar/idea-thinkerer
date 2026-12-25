"""SPEC 12: no personal data in any file of the public repository.

Checks every tracked file and every untracked file that isn't ignored for: a concrete Windows user
folder, a real email address, any text of `[privacy] deny` in v2\\local.toml, and any name of its `[privacy] names`
as a whole word (a name that is also part of an ordinary word belongs there). A failure names the file and the line
number and never prints the matched text.

The conductor's own run sets THINKERER_CONDUCTOR=1: then a list with nothing to look for fails (RECIPE 18.4f), since the
gate would pass without having looked. Builders and copies of the repository without v2\\local.toml still get the
built-in checks.
"""
import support  # noqa: F401

import os
import re
import tomllib
import unittest
from pathlib import Path

PLACEHOLDER_NAMES = {"public", "default", "all users", "you", "me"}
ALLOWED_EMAILS = {"noreply@anthropic.com"}
ALLOWED_EMAIL_DOMAINS = ("example.com", "example.org")

# a drive letter, /mnt/<drive> or /<drive>, then Users, then a name; slashes either way (including JSON-escaped \\)
USER_PATH = re.compile(r"(?:(?<![A-Za-z])[A-Za-z]:[\\/]+|/mnt/[A-Za-z]/|(?<![A-Za-z0-9_])/[A-Za-z]/)"
                       r"Users[\\/]+([^\\/\s\"'`,;)\]>]*)", re.IGNORECASE)
# the domain is dotted and ends in letters, so a proxy address (user:pass@127.0.0.1) isn't an email
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})(?![A-Za-z0-9-])")


def _placeholder(name: str) -> bool:
    return not name or name.lower() in PLACEHOLDER_NAMES or name[0] in "<%${"


def whole_words(names) -> re.Pattern[str] | None:
    """The names as whole words, any case: no letter or digit right beside them (`_`, `\\`, a quote and a space are)."""
    names = [re.escape(n.strip()) for n in names if isinstance(n, str) and n.strip()]
    return re.compile(rf"(?<![^\W_])(?:{'|'.join(names)})(?![^\W_])", re.IGNORECASE) if names else None


def scan_text(text: str, deny=(), names=()) -> list[tuple[int, str]]:
    """[(line number, kind)] for each line with personal data. Never returns the text itself."""
    found = []
    deny = [w.lower() for w in deny if isinstance(w, str) and w.strip()]
    named = whole_words(names)
    for number, line in enumerate(text.splitlines(), 1):
        if any(not _placeholder(m.group(1)) and not line[m.start(1):].lower().startswith("all users")
               for m in USER_PATH.finditer(line)):
            found.append((number, "a user folder"))
        for m in EMAIL.finditer(line):
            whole = m.group(0).lower()
            if whole in ALLOWED_EMAILS or m.group(1).lower().endswith(ALLOWED_EMAIL_DOMAINS):
                continue
            found.append((number, "an email address"))
            break
        lower = line.lower()
        if any(word in lower for word in deny) or (named is not None and named.search(line)):
            found.append((number, "a word of the private deny list"))
    return found


def deny_list(code: Path, key: str = "deny") -> list[str]:
    """`[privacy] deny` of v2\\local.toml (or its `names`); [] when the file or the key is missing or broken."""
    try:
        with open(code / "local.toml", "rb") as f:
            deny = tomllib.load(f).get("privacy", {}).get(key, [])
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError, AttributeError):
        return []
    return [w for w in deny if isinstance(w, str)] if isinstance(deny, list) else []


def nothing_to_look_for(code: Path, env) -> str | None:
    """RECIPE 18.4f: in the conductor's run (THINKERER_CONDUCTOR=1) a private list with no words is a failure."""
    if env.get("THINKERER_CONDUCTOR") != "1":
        return None
    if any(w.strip() for key in ("deny", "names") for w in deny_list(code, key)):
        return None
    return "the private word list is empty: fill in [privacy] deny or names in v2\\local.toml"


def repo_files() -> list[Path] | None:
    """Existing tracked files plus untracked, not-ignored ones; None when git isn't there."""
    if not support.in_repository():
        return None
    names = set()
    for args in (("ls-files", "-z"), ("ls-files", "-z", "--others", "--exclude-standard")):
        result = support.git(*args)
        if result is None or result.returncode != 0:
            return None
        names.update(n for n in result.stdout.split("\0") if n)
    files = [support.REPO / n for n in sorted(names)]
    return [p for p in files if p.is_file()]


def read_text_file(path: Path) -> str | None:
    """The file as text (UTF-8, or UTF-16 when a BOM says so); None for a binary file (a NUL byte in the first 8 KB)."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    if b"\0" in data[:8192]:
        return None
    return data.decode("utf-8", errors="replace")


class ScanTests(unittest.TestCase):
    """The scanner itself, on strings built here so this file never trips on itself."""

    def test_user_folders(self):
        """SPEC 12: X:\\Users\\<name> in every form is found; placeholders and shared folders aren't."""
        users = "Us" + "ers"
        who = "al" + "ice"
        bad = [f"C:\\{users}\\{who}\\x", f"C:\\\\{users}\\\\{who}\\\\x", f"d:/{users}/{who}",
               f"/mnt/c/{users}/{who}/y", f"/c/{users}/{who}"]
        for text in bad:
            self.assertEqual([k for _, k in scan_text(text)], ["a user folder"], "form not found")
        good = [f"C:\\{users}\\Public", f"C:\\{users}\\you\\x", f"/c/{users}/me", f"C:\\{users}\\<name>",
                f"C:\\{users}\\%USERNAME%", f"C:\\{users}\\$env", f"C:\\{users}\\Default", f"C:\\{users}\\{{x}}",
                f"C:\\{users}\\All {users}", f"C:\\{users}\\All {users}\\x", "plain text"]
        for text in good:
            self.assertEqual(scan_text(text), [], "a placeholder was flagged")

    def test_emails(self):
        """SPEC 12: a real address with a dotted domain is found; local ones and the allowed ones aren't."""
        at = "@"
        self.assertEqual(scan_text("a" + "lice" + at + "mail" + ".test"), [(1, "an email address")])
        for text in ("idle-runner" + at + "localhost", "t" + at + "localhost", "noreply" + at + "anthropic.com",
                     "x" + at + "example.com", "x" + at + "example.org", "x" + at + "sub.example.com",
                     "u1:pw" + at + "127.0.0.1:3128"):
            self.assertEqual(scan_text(text), [], "an allowed address was flagged")

    def test_deny_list_ignores_case_and_gives_line_numbers(self):
        """SPEC 12: a word of the deny list is found in any case, with its line number."""
        word = "Zor" + "bax"
        self.assertEqual(scan_text("fine\nsay " + word.upper() + " here\n", [word.lower()]),
                         [(2, "a word of the private deny list")])
        self.assertEqual(scan_text("nothing", [word]), [])
        self.assertEqual(scan_text("anything", ["", "  "]), [])

    def test_the_report_never_holds_the_matched_text(self):
        """SPEC 12: what the scanner returns is only a line number and a kind."""
        who = "al" + "ice"
        for number, kind in scan_text("C:\\Us" + "ers\\" + who + "\n" + who + "@mail" + ".test", [who]):
            self.assertIsInstance(number, int)
            self.assertNotIn(who, kind)

    def test_binary_files_are_skipped(self):
        """SPEC 12: a file with a NUL byte in its first 8 KB is skipped, unless a UTF-16 BOM marks it as text."""
        with support.temp_root() as root:
            (root / "b.bin").write_bytes(b"ab\0cd")
            (root / "t.txt").write_text("hello", encoding="utf-8")
            (root / "u16.txt").write_bytes("hello".encode("utf-16"))
            self.assertIsNone(read_text_file(root / "b.bin"))
            self.assertEqual(read_text_file(root / "t.txt"), "hello")
            self.assertEqual(read_text_file(root / "u16.txt"), "hello")

    def test_deny_list_file(self):
        """SPEC 12: local.toml's [privacy] deny is read; a missing or broken file gives no words."""
        with support.temp_root() as root:
            self.assertEqual(deny_list(root), [])
            (root / "local.toml").write_text('[privacy]\ndeny = ["a", "b"]\n', encoding="utf-8")
            self.assertEqual(deny_list(root), ["a", "b"])
            self.assertEqual(deny_list(root, "names"), [])
            (root / "local.toml").write_text("not toml [", encoding="utf-8")
            self.assertEqual(deny_list(root), [])


    def test_a_name_is_found_as_a_whole_word_only(self):
        """PROCESS P18: a name that is part of an ordinary word is found beside a separator, not inside the word."""
        name = "Zor" + "ba"
        for text in (f"C:\\x\\{name}\\y", f"/{name.lower()}/", f"'{name}'", f"by {name.upper()}.", f"{name}_1", name):
            self.assertEqual(scan_text(text, (), [name]), [(1, "a word of the private deny list")], "a form not found")
        for text in (f"{name}x", f"un{name.lower()}", f"{name}2", f"\u00e9{name}"):
            self.assertEqual(scan_text(text, (), [name]), [], "a part of a word was flagged")
        self.assertEqual(scan_text("anything", (), ["", " "]), [])

    def test_the_conductor_needs_words_to_look_for(self):
        """RECIPE 18.4f, PROCESS P6: an empty list fails the conductor's run, and only that one."""
        conductor = {"THINKERER_CONDUCTOR": "1"}
        with support.temp_root() as root:
            self.assertIsNone(nothing_to_look_for(root, {}))
            self.assertIsNotNone(nothing_to_look_for(root, conductor))
            for text, empty in (('[privacy]\ndeny = []\n', True), ('[privacy]\ndeny = [" "]\n', True),
                                ('[privacy]\nnames = ["a"]\n', False), ('[privacy]\ndeny = ["a"]\n', False)):
                (root / "local.toml").write_text(text, encoding="utf-8")
                self.assertEqual(nothing_to_look_for(root, conductor) is not None, empty)


class RepositoryTests(unittest.TestCase):
    def test_the_private_list_is_not_empty_when_the_conductor_runs_this(self):
        """RECIPE 18.4f: the conductor's gate must have had names to look for."""
        self.assertIsNone(nothing_to_look_for(support.CODE, os.environ))

    def test_no_personal_data_in_the_repository(self):
        """SPEC 12: no user folder, real email address or private word in any file git would publish."""
        files = repo_files()
        if files is None:
            if os.environ.get("THINKERER_CONDUCTOR") == "1":
                self.fail("git or the repository isn't there (RECIPE 18.4e: an active gate never skips)")
            self.skipTest("git or the repository isn't there")
        deny, names = deny_list(support.CODE), deny_list(support.CODE, "names")
        problems = []
        for path in files:
            text = read_text_file(path)
            if text is None:
                continue
            rel = path.relative_to(support.REPO).as_posix()
            for number, kind in scan_text(text, deny, names):
                problems.append(f"{rel}:{number}: {kind}")
        self.assertEqual(problems, [], "personal data found (text not shown):\n" + "\n".join(problems))


if __name__ == "__main__":
    unittest.main()
