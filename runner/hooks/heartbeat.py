"""Activity heartbeat, installed in your user settings (UserPromptSubmit, PostToolUse, Stop).

Writes the time of your latest Claude Code activity to state\\heartbeat, so idle runs stay out of
your way. Sessions the runner starts never reach it: they run with --restricted, which ignores user
settings, and they carry IDLE_RUNNER=1 as a second guard. Never fails and never blocks.
"""
import os
import sys
import time
from pathlib import Path

if not os.environ.get("IDLE_RUNNER"):
    try:
        state = Path(__file__).resolve().parents[2] / "state"
        state.mkdir(exist_ok=True)
        tmp = state / "heartbeat.tmp"
        tmp.write_text(f"{time.time():.0f}\n", encoding="utf-8")
        os.replace(tmp, state / "heartbeat")
    except Exception:
        pass
sys.exit(0)
