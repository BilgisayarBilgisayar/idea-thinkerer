"""Your Claude Code status line, installed in your user settings (statusLine).

Usage: python statusline.py [--data <root>]. Claude Code passes it your plan usage after each reply
(rate_limits: the 5-hour and 7-day windows, percent used and reset time). It saves that to
<data>\\state\\usage.json, so the scheduler and its web UI see your own use as it happens instead of only
when an idle run or probe reads it (the user's request of 2026-12-07). Nothing else from the input is read
or kept: not the folder, the session or the model. Costs no tokens, never fails, and prints a short line for
the status bar. The data root is found as everywhere else (--data, then THINKERER_DATA, then v2\\local.toml);
with none, it prints nothing.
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


def line(text: str, argv: Sequence[str], env: Mapping[str, str]) -> str:
    """Saves the reading in `text` (the status line's input) under the data root and returns the line to show;
    "" when there is no data root or no limits."""
    sys.path.insert(0, str(CODE))
    from thinkerer import context
    from thinkerer.engine import usage
    root = context.data_root(data_arg(argv), env, CODE)
    return usage.status_line(text, root / "state", time.time(), env)


if __name__ == "__main__":
    try:
        shown = line(sys.stdin.buffer.read().decode("utf-8"), sys.argv[1:], os.environ)
    except Exception:
        shown = ""
    sys.stdout.buffer.write((shown + "\n").encode("utf-8"))
    sys.exit(0)
