"""E06: no module is longer than 1,500 lines."""
import support  # noqa: F401

import unittest

MAX_LINES = 1500
SKIP = {"__pycache__", "node_modules"}


def too_long(root, limit=MAX_LINES):
    """[(relative path, line count)] of .py and .ts files over `limit` lines."""
    out = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if path.suffix not in (".py", ".ts") or not path.is_file():
            continue
        if SKIP & set(rel.parts) or rel.parts[:2] == ("web", "static"):
            continue
        with open(path, "rb") as f:
            lines = sum(1 for _ in f)
        if lines > limit:
            out.append((rel.as_posix(), lines))
    return out


class SizeTests(unittest.TestCase):
    def test_no_module_is_over_1500_lines(self):
        """E06: no module is longer than about 1,500 lines (the limit is hard here)."""
        over = too_long(support.CODE)
        self.assertEqual(over, [], "files over %d lines: %s"
                         % (MAX_LINES, ", ".join(f"{n} ({c})" for n, c in over)))

    def test_the_check_finds_a_long_file(self):
        """E06: the check itself works (a file of 1,501 lines is named, with its count)."""
        with support.temp_root() as root:
            (root / "big.py").write_text("x = 1\n" * 1501, encoding="utf-8")
            (root / "ok.py").write_text("x = 1\n" * 1500, encoding="utf-8")
            (root / "node_modules").mkdir()
            (root / "node_modules" / "skip.ts").write_text("x\n" * 2000, encoding="utf-8")
            (root / "web" / "static").mkdir(parents=True)
            (root / "web" / "static" / "skip.ts").write_text("x\n" * 2000, encoding="utf-8")
            self.assertEqual(too_long(root), [("big.py", 1501)])


if __name__ == "__main__":
    unittest.main()
