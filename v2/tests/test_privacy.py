"""SPEC 12: no personal data in any file of the public repository.

Checks every tracked file and every untracked file that isn't ignored for: a concrete Windows user
folder, a real email address, and any word of `[privacy] deny` in v2\\local.toml. A failure names the
file and the line number and never prints the matched text.
"""
import support  # noqa: F401

import re
import tomllib
import unittest
from pathlib import Path

PLACEHOLDER_NAMES = {"public", "default", "all users", "you", "me"}
ALLOWED_EMAILS = {"noreply@anthropic.com"}
ALLOWED_EMAIL_DOMAINS = ("example.com", "example.org")

# a drive letter, /mnt/<drive> or /<drive>, then Users, then a name; slashes either way
USER_PATH = re.compile(r"(?:(?<![A-Za-z])[A-Za-z]:[\\/]|/mnt/[A-Za-z]/|(?<![A-Za-z0-9_])/[A-Za-z]/)"
                       r"Users[\\/]([^\\/\s\"'`,;)\]>]*)", re.IGNORECASE)
# the domain is dotted and ends in letters, so a proxy address (user:pass@127.0.0.1) isn't an email
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})(?![A-Za-z0-9-])")


def _placeholder(name: str) -> bool:
    return not name or name.lower() in PLACEHOLDER_NAMES or name[0] in "<%${"


def scan_text(text: str, deny=()) -> list[tuple[int, str]]:
    """[(line number, kind)] for each line with personal data. Never returns the text itself."""
    found = []
    deny = [w.lower() for w in deny if isinstance(w, str) and w.strip()]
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
        if any(word in lower for word in deny):
            found.append((number, "a word of the private deny list"))
    return found


def deny_list(code: Path) -> list[str]:
    try:
        with open(code / "local.toml", "rb") as f:
            deny = tomllib.load(f).get("privacy", {}).get("deny", [])
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError, AttributeError):
        return []
    return [w for w in deny if isinstance(w, str)] if isinstance(deny, list) else []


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
    """The file as text; None for a binary file (a NUL byte in the first 8 KB)."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:8192]:
        return None
    return data.decode("utf-8", errors="replace")


class ScanTests(unittest.TestCase):
    """The scanner itself, on strings built here so this file never trips on itself."""

    def test_user_folders(self):
        """SPEC 12: X:\\Users\\<name> in every form is found; placeholders and shared folders aren't."""
        users = "Us" + "ers"
        who = "al" + "ice"
        bad = [f"C:\\{users}\\{who}\\x", f"d:/{users}/{who}", f"/mnt/c/{users}/{who}/y", f"/c/{users}/{who}"]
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
        """SPEC 12: a file with a NUL byte in its first 8 KB is not read as text."""
        with support.temp_root() as root:
            (root / "b.bin").write_bytes(b"ab\0cd")
            (root / "t.txt").write_text("hello", encoding="utf-8")
            self.assertIsNone(read_text_file(root / "b.bin"))
            self.assertEqual(read_text_file(root / "t.txt"), "hello")

    def test_deny_list_file(self):
        """SPEC 12: local.toml's [privacy] deny is read; a missing or broken file gives no words."""
        with support.temp_root() as root:
            self.assertEqual(deny_list(root), [])
            (root / "local.toml").write_text('[privacy]\ndeny = ["a", "b"]\n', encoding="utf-8")
            self.assertEqual(deny_list(root), ["a", "b"])
            (root / "local.toml").write_text("not toml [", encoding="utf-8")
            self.assertEqual(deny_list(root), [])


class RepositoryTests(unittest.TestCase):
    def test_no_personal_data_in_the_repository(self):
        """SPEC 12: no user folder, real email address or private word in any file git would publish."""
        files = repo_files()
        if files is None:
            self.skipTest("git or the repository isn't there")
        deny = deny_list(support.CODE)
        problems = []
        for path in files:
            text = read_text_file(path)
            if text is None:
                continue
            rel = path.relative_to(support.REPO).as_posix()
            for number, kind in scan_text(text, deny):
                problems.append(f"{rel}:{number}: {kind}")
        self.assertEqual(problems, [], "personal data found (text not shown):\n" + "\n".join(problems))


if __name__ == "__main__":
    unittest.main()
