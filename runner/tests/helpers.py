"""Shared bits for the tests."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from copies import remove_tree  # noqa: E402


def wipe(path) -> None:
    """Remove a test's temporary folder, git's read-only objects too; a leftover never fails a test
    (it replaced 23 copies of `cmd /c rmdir /s /q`, Gemini review 12-14)."""
    try:
        remove_tree(Path(path))
    except OSError:
        pass
