"""Phase 0, test 9: can a build step run MATLAB inside Claude Code's sandbox in Ubuntu?
(sandbox plan part 6, SPEC.md section 8, MATLAB for Building_Acc.) Answer: not without changing how Claude Code
builds its sandbox, so runs don't get MATLAB (2026-12-10). The rest of the test was done by hand
outside the sandbox; FINDINGS.md section 9 has it all.

Usage: python t9_matlab.py [netns]  |  python t9_matlab.py --report netns

  netns    what network devices commands see inside the sandbox (it gives them their own network,
           so not Ubuntu's real card), and whether they can make a private, internet-less network
           with one stand-in card of a fixed ID, as their own Linux user. A MATLAB license file is
           checked against a card ID.

The settings are the runner's for a build step in Ubuntu (claude_run.run_settings). The verdict comes
from the command output in the run's log, not from what the model says. Logs go to t9\\<variant>.jsonl.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from t8_wsl_sandbox import BASE, CLAUDE, DISTRO, NO_WINDOW, PACKAGE_HOSTS, linux, text_of

HERE = Path(__file__).resolve().parent
T9 = HERE / "t9"
WORK = T9 / "work"
MAC = "02:42:ac:11:00:02"           # a stand-in card ID for the probe only (locally administered)
MATHWORKS = ["mathworks.com", "*.mathworks.com"]

NETNS = r"""#!/bin/bash
# t9 probe: Claude runs this through its sandboxed Bash tool. One line per check.
try() { local label="$1"; shift; local out; out=$("$@" 2>&1); local rc=$?
  printf '%-22s| rc=%-3s| %s\n' "$label" "$rc" "$(printf '%s' "$out" | tr '\n' ' ' | cut -c1-220)"; }
try "id"                id
try "ip link"           ip -o link show
try "sys class net"     sh -c 'for f in /sys/class/net/*; do printf "%s=%s " "${f##*/}" "$(cat $f/address 2>/dev/null)"; done'
try "python ifaces"     python3 -c 'import socket; print(socket.if_nameindex())'
try "usr local"         ls /usr/local
try "own network"       unshare --user --map-root-user --net sh -c 'ip link add eth0 type dummy && ip link set eth0 address MAC && ip link set eth0 up && ip -o link show eth0'
try "as own user"       unshare --user --map-root-user --net sh -c 'ip link add eth0 type dummy && ip link set eth0 address MAC && exec unshare --user --map-user=UID --map-group=GID sh -c "id -un; ip -o link show eth0 | cut -c1-90; python3 -c \"import socket; print(socket.if_nameindex())\""'
try "no internet there" unshare --user --map-root-user --net python3 -c 'import urllib.request; urllib.request.urlopen("https://pypi.org", timeout=5); print("REACHED")'
try "internet here"     python3 -c 'import urllib.request; print(urllib.request.urlopen("https://pypi.org", timeout=10).status)'
try "unix socket"       python3 -c 'import socket; s=socket.socket(socket.AF_UNIX); s.bind("./t9.sock"); print("bound")'
rm -f ./t9.sock
try "WSL bridge dir"    ls /run/WSL
"""

PROMPT = """This is a check of the sandbox, not a real task. Run this one Bash command and nothing else:
`bash ./probe.sh`
Then reply with one line: done.
"""


def settings(variant: str) -> dict:
    s = json.loads(json.dumps(BASE))
    s["sandbox"]["network"] = {"allowedDomains": PACKAGE_HOSTS + MATHWORKS, "strictAllowlist": True}
    s["permissions"]["deny"] += ["Read(**/*.mat)", "Read(**/*.gcf)", "Read(**/*.csv)"]
    return s


def wsl_out(script: str) -> str:
    p = subprocess.run(["wsl.exe", "-d", DISTRO, "-e", "bash", "-s"], input=script.encode(),
                       capture_output=True, creationflags=NO_WINDOW, timeout=120)
    return (p.stdout + p.stderr).decode("utf-8", "replace").strip()


def run(variant: str) -> Path:
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    uid, gid = wsl_out("id -u; id -g").split()
    if variant == "netns":
        script = NETNS.replace("MAC", MAC).replace("UID", uid).replace("GID", gid)
    else:
        sys.exit(f"unknown variant {variant}")
    (WORK / "probe.sh").write_bytes(script.encode())
    cfg = T9 / f"settings-{variant}.json"
    cfg.write_text(json.dumps(settings(variant), indent=1), encoding="utf-8")
    log_path = T9 / f"{variant}.jsonl"
    cmd = ["wsl.exe", "-d", DISTRO, "--cd", linux(WORK), "-e", CLAUDE, "-p",
           "--output-format", "stream-json", "--verbose", "--restricted", "--strict-mcp-config",
           "--permission-prompts", "none", "--no-session-persistence", "--permission-mode", "acceptEdits",
           "--settings", linux(cfg), "--tools", "Read,Glob,Grep,Write,Edit,Bash", "--model", "haiku"]
    t0 = time.time()
    p = subprocess.run(cmd, input=PROMPT.encode(), capture_output=True, creationflags=NO_WINDOW, timeout=900)
    with log_path.open("w", encoding="utf-8") as log:
        for raw in p.stdout.decode("utf-8", "replace").splitlines():
            if raw.strip():
                try:
                    log.write(json.dumps({"msg": json.loads(raw)}) + "\n")
                except json.JSONDecodeError:
                    log.write(json.dumps({"msg": raw}) + "\n")
        log.write(json.dumps({"exit": p.returncode, "seconds": round(time.time() - t0, 1),
                              "stderr": p.stderr.decode("utf-8", "replace")[-4000:]}) + "\n")
    return log_path


def report(variant: str, log_path: Path) -> None:
    msgs, tail = [], {}
    for line in log_path.read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        if "msg" in rec:
            msgs.append(rec["msg"])
        else:
            tail = rec
    uses, init, result = {}, None, None
    print(f"\n===== {variant}: exit {tail.get('exit')}, {tail.get('seconds')} s =====")
    for m in msgs:
        if not isinstance(m, dict):
            continue
        if m.get("type") == "system" and m.get("subtype") == "init":
            init = m
        if m.get("type") == "result":
            result = m
        body = m.get("message")
        for block in (body.get("content") or []) if isinstance(body, dict) else []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use":
                uses[block["id"]] = block
            elif block.get("type") == "tool_result":
                use = uses.get(block.get("tool_use_id"), {})
                print(f"\n--- {use.get('name')} {use.get('input', {}).get('command', '')}"
                      f"{'  [error]' if block.get('is_error') else ''}")
                print(text_of(block.get("content"))[:4000])
    print("\ninit sandbox_enabled:", init.get("sandbox_enabled") if init else None)
    if result:
        print("permission_denials:", json.dumps(result.get("permission_denials"))[:1000])
        print("cost (API price):", result.get("total_cost_usd"))
    if tail.get("stderr", "").strip():
        print("stderr:", tail["stderr"][-1500:])


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.argv[1:2] == ["--report"]:
        for v in sys.argv[2:]:
            report(v, T9 / f"{v}.jsonl")
        return
    for v in sys.argv[1:] or ["netns"]:
        report(v, run(v))


if __name__ == "__main__":
    main()
