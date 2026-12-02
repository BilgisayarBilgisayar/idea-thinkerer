"""Phase 0, question 1b: when does an open headless session emit rate_limit_event?

Keeps one session open (stream-json input), sends it "Reply OK" every ROUND seconds, and runs a
separate fresh probe each round for comparison. Stops when the fresh probe's 5-hour utilization
has moved from the first reading and one more turn has been sent after that, or after MAX_MIN.
Writes everything to persist.log.
"""
from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from pathlib import Path

from run_claude import find_claude

ROUND = 120
MAX_MIN = 35
HERE = Path(__file__).parent
LOG = HERE / "persist.log"
CWD = HERE / "t1"
CLAUDE = str(find_claude())
ENV = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
BASE = ["--output-format", "stream-json", "--verbose", "--model", "haiku", "--tools", "",
        "--strict-mcp-config", "--no-session-persistence"]
t0 = time.time()


def log(line: str) -> None:
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"[{time.time() - t0:7.1f}s] {line}\n")


def five_hour(msg: dict) -> float | None:
    w = msg.get("rate_limit_info", {}).get("unifiedWindows", {}).get("five_hour", {})
    return w.get("utilization")


def fresh_probe() -> float | None:
    out = subprocess.run([CLAUDE, "-p", "Reply with just OK.", *BASE], cwd=CWD, env=ENV,
                         capture_output=True, creationflags=NOWIN, timeout=120)
    for raw in out.stdout.decode("utf-8", "replace").splitlines():
        if '"rate_limit_event"' in raw:
            return five_hour(json.loads(raw))
    return None


def main() -> None:
    LOG.write_text("", encoding="utf-8")
    proc = subprocess.Popen([CLAUDE, "-p", "--input-format", "stream-json", *BASE], cwd=CWD,
                            env=ENV, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, creationflags=NOWIN)
    turn_done = threading.Event()

    def reader() -> None:
        for raw in proc.stdout:
            text = raw.decode("utf-8", "replace").strip()
            if not text:
                continue
            try:
                msg = json.loads(text)
            except json.JSONDecodeError:
                continue
            if msg.get("type") == "rate_limit_event":
                log(f"SESSION rate_limit_event five_hour={five_hour(msg)}")
            elif msg.get("type") == "result":
                log("SESSION turn finished")
                turn_done.set()

    threading.Thread(target=reader, daemon=True).start()
    first = None
    moved_at_round = None
    rnd = 0
    while time.time() - t0 < MAX_MIN * 60:
        rnd += 1
        turn_done.clear()
        log(f"round {rnd}: sending a turn to the open session")
        msg = {"type": "user", "message": {"role": "user", "content": "Reply with just OK."}}
        proc.stdin.write((json.dumps(msg) + "\n").encode())
        proc.stdin.flush()
        turn_done.wait(120)
        fresh = fresh_probe()
        log(f"round {rnd}: FRESH probe five_hour={fresh}")
        if first is None:
            first = fresh
        elif moved_at_round is None and fresh is not None and fresh != first:
            moved_at_round = rnd
        if moved_at_round is not None and rnd > moved_at_round:
            log("utilization moved and a later turn was sent: done")
            break
        time.sleep(ROUND)
    proc.stdin.close()
    proc.wait(30)
    log("finished")


if __name__ == "__main__":
    main()
