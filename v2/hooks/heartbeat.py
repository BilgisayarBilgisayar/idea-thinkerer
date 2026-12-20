"""Activity heartbeat, installed in your user settings (UserPromptSubmit, PostToolUse, Stop).

Usage: python heartbeat.py [--data <root>]. Writes the time of your latest Claude Code activity to
<data>\\state\\heartbeat, so idle runs stay out of your way. The data root is found as everywhere else
(--data, then THINKERER_DATA, then v2\\local.toml). Sessions the runner starts never reach it: they run
with --restricted, which ignores user settings, and they carry IDLE_RUNNER=1 as a second guard. Never
fails and never blocks: a data root that can't be found or written is skipped without a word.
"""
from __future__ import annotations

import os
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path

CODE = Path(__file__).resolve().parent.parent          # v2\ (this file is in v2\hooks\)


def data_arg(argv: Sequence[str]) -> str | None:
    """The value of `--data <root>` or `--data=<root>`, or None; anything else on the line is ignored."""
    for i, word in enumerate(argv):
        if word == "--data":
            return argv[i + 1] if i + 1 < len(argv) else None
        if word.startswith("--data="):
            return word[len("--data="):]
    return None


def beat(argv: Sequence[str], env: Mapping[str, str]) -> None:
    """Write the time to `<data>\\state\\heartbeat`; nothing inside a runner's run (IDLE_RUNNER)."""
    if env.get("IDLE_RUNNER"):
        return
    sys.path.insert(0, str(CODE))
    from thinkerer.context import data_root
    from thinkerer.store import files
    root = data_root(data_arg(argv), env, CODE)
    files.write_text(root / "state" / "heartbeat", f"{time.time():.0f}\n")      # atomic: a temporary file, then a rename


if __name__ == "__main__":
    try:
        beat(sys.argv[1:], os.environ)
    except Exception:
        pass
    sys.exit(0)
