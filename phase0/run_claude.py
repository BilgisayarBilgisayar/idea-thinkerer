"""Phase 0 harness: run the bundled Claude CLI headless and log its stream-json output.

Usage: python run_claude.py <log.jsonl> <cwd> -- <claude args...>

Each log line is {"t": seconds since start, "msg": <parsed stream-json message or raw text>}.
Prints a summary: message types, every rate-limit-related message, and the final result's usage.
The CLAUDECODE / CLAUDE_CODE_ENTRYPOINT variables are removed so the run looks like one the
scheduler would start, not a nested session.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path


def find_claude() -> Path:
    base = Path.home() / ".vscode" / "extensions"
    best = None
    for exe in base.glob("anthropic.claude-code-*-win32-x64/resources/native-binary/claude.exe"):
        m = re.search(r"claude-code-(\d+)\.(\d+)\.(\d+)", str(exe))
        if m:
            ver = tuple(int(x) for x in m.groups())
            if best is None or ver > best[0]:
                best = (ver, exe)
    if best is None:
        sys.exit("no bundled claude.exe found")
    return best[1]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sep = sys.argv.index("--")
    log_path, cwd = Path(sys.argv[1]), sys.argv[2]
    args = sys.argv[sep + 1:]
    claude = find_claude()
    env = dict(os.environ)
    env.pop("CLAUDECODE", None)
    env.pop("CLAUDE_CODE_ENTRYPOINT", None)
    t0 = time.time()
    proc = subprocess.Popen(
        [str(claude), *args], cwd=cwd, env=env,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    types: Counter[str] = Counter()
    rate_msgs = []
    result = None
    with log_path.open("w", encoding="utf-8") as log:
        for raw in proc.stdout:
            text = raw.decode("utf-8", "replace").rstrip("\r\n")
            if not text:
                continue
            t = round(time.time() - t0, 2)
            try:
                msg = json.loads(text)
            except json.JSONDecodeError:
                msg = text
            log.write(json.dumps({"t": t, "msg": msg}) + "\n")
            if isinstance(msg, dict):
                key = msg.get("type", "?") + ("/" + msg["subtype"] if "subtype" in msg else "")
                types[key] += 1
                if "rate_limit" in text:
                    rate_msgs.append((t, msg))
                if msg.get("type") == "result":
                    result = msg
    err = proc.stderr.read().decode("utf-8", "replace")
    proc.wait()
    print(f"claude: {claude}")
    print(f"exit code: {proc.returncode}, {round(time.time() - t0, 1)} s")
    print("message types:", dict(types))
    print(f"rate-limit messages: {len(rate_msgs)}")
    for t, m in rate_msgs:
        print(f"  t={t}: {json.dumps(m)[:1500]}")
    if result:
        keep = {k: result.get(k) for k in ("subtype", "is_error", "num_turns", "total_cost_usd", "usage", "result", "permission_denials")}
        print("result:", json.dumps(keep, indent=1)[:3000])
    if err.strip():
        print("stderr:", err[:2000])


if __name__ == "__main__":
    main()
