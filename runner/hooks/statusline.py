"""Your Claude Code status line, installed in your user settings (statusLine).

Claude Code passes it your plan usage after each reply (rate_limits: the 5-hour and 7-day windows,
percent used and reset time). It saves that to state\\usage.json, so the scheduler and its web UI
see your own use as it happens instead of only when an idle run or probe reads it (the user's
request of 2026-12-07). Nothing else from the input is read or kept: not the folder, the session or
the model. Costs no tokens, never fails, and prints a short line for the status bar.
"""
import json
import os
import sys
import time
from pathlib import Path

RUNNER = Path(__file__).resolve().parents[1]
THROTTLE = 30            # seconds: an unchanged reading is saved again at most this often


def window(w):
    """A Window from {"used_percentage", "resets_at"}, or None."""
    from usage import Window
    if not isinstance(w, dict) or w.get("used_percentage") is None or not w.get("resets_at"):
        return None
    return Window(round(float(w["used_percentage"]), 1), float(w["resets_at"]))


def main(text: str, path: Path | None = None, now: float | None = None) -> str:
    """Saves the reading in `text` (the status line's input) to `path` (state\\usage.json);
    returns the line to show."""
    data = json.loads(text or "{}")
    limits = data.get("rate_limits") if isinstance(data, dict) else None
    if not isinstance(limits, dict):
        return ""
    from usage import USAGE_FILE, Reading, from_dict, save_reading
    from common import read_json
    path = path or USAGE_FILE
    five, seven = window(limits.get("five_hour")), window(limits.get("seven_day"))
    if not (five or seven):
        return ""
    now = now or time.time()
    saved = from_dict(read_json(path, None))
    same = saved and now - saved.at < THROTTLE and all(
        (a.util, round(a.resets_at)) == (b.util, round(b.resets_at)) if a and b else a is b
        for a, b in ((saved.five_hour, five), (saved.seven_day, seven)))
    if not same and not os.environ.get("IDLE_RUNNER"):
        path.parent.mkdir(exist_ok=True)
        save_reading(Reading(five, seven, now, "chat"), path)
    parts = ([f"5-hour {five.util:g}% (resets {time.strftime('%H:%M', time.localtime(five.resets_at))})"] if five
             else []) + ([f"week {seven.util:g}%"] if seven else [])
    return " · ".join(parts)


sys.path.insert(0, str(RUNNER))

if __name__ == "__main__":
    try:
        line = main(sys.stdin.buffer.read().decode("utf-8"))
    except Exception:
        line = ""
    sys.stdout.write(line + "\n")
    sys.exit(0)
