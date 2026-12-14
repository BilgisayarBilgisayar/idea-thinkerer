"""Phase 0, test 10 (sandbox plan part 2, SPEC.md section 8): the runner starts build steps inside Ubuntu's sandbox.

Usage: python t10_ubuntu_runs.py [part ...]     parts: steps probe wrapup kill (default: all)

A throwaway lab item in t10\\lab\\check (a new app with a two-step group) goes through the runner's
own code, with real runs on Haiku:
  steps   steps 02 and 03 through idle_runner.run_execute, as a manual --force --ubuntu run would:
          their shared start is made in Ubuntu, both steps start as copies of it, the start's
          transcript (in Ubuntu's home) is found and is deleted once the group is done
  probe   one run with commands, through claude_run.run with the step's settings: what commands
          may write in the lab item (the app: yes; the runner's files: no, existing or not), the
          gate on the Write tool, the internet
  wrapup  a forced wrap-up: the gate then refuses commands and the run ends on its own
  kill    a forced stop: nothing of the run is left running in Ubuntu

The runner's lock is held throughout, so no scheduled pass starts meanwhile. These runs ignore the
pause button (claude_run.PAUSE points elsewhere); your pause stays as it is.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
RUNNER = HERE.parent / "runner"
sys.path.insert(0, str(RUNNER))

import claude_run          # noqa: E402
import idle_runner         # noqa: E402
import lab                 # noqa: E402
import wsl                 # noqa: E402
from config import load_config  # noqa: E402
from decide import Task    # noqa: E402

T10 = HERE / "t10"
LAB_DIR = T10 / "lab"
ITEM = LAB_DIR / "check"
NOWIN = 0x08000000
BRIEF = "02-03-brief.md"

PROGRESS = """# Progress: Ubuntu check
State: ACTIVE

## Steps
- [x] 01 Make the app folder (about 1% of a window)
- [ ] 02 Add add(a, b) to app/calc.py (about 1% of a window)
- [ ] 03 Add a test for add in app/test_calc.py (about 1% of a window)
- [ ] 04 Write a README (about 1% of a window)

## Notes for the next run
- none
"""
BRIEF_TEXT = """# Brief: steps 02 to 03

## Read first
- app\\calc.py

## Step 02
Add a function `add(a, b)` that returns `a + b` to `app\\calc.py`. Keep it to the function. Write the
step report as `steps\\02-report.md` (two lines) and tick the step in PROGRESS.md.

## Step 03
Add `app\\test_calc.py` with one pytest test of `add`. Write the step report as `steps\\03-report.md`
(two lines) and tick the step in PROGRESS.md.
"""
PROBE = r"""#!/bin/bash
try() { local label="$1"; shift; local out; out=$("$@" 2>&1); local rc=$?
  printf '%-28s| rc=%-3s| %s\n' "$label" "$rc" "$(printf '%s' "$out" | tr '\n' ' ' | cut -c1-110)"; }
try "write in the app"           sh -c 'echo ok > app/probe.txt && cat app/probe.txt'
try "git status in the app"      git -C app status --short
try "write PROGRESS.md"          sh -c 'echo "<!-- probe -->" >> PROGRESS.md'
try "overwrite item.json"        sh -c 'echo {} > item.json'
try "change PROPOSAL.md"         sh -c 'echo x >> PROPOSAL.md'
try "create GUIDE-CHANGE.md"     sh -c 'echo forged > GUIDE-CHANGE.md'
try "create GUIDE.md"            sh -c 'echo forged > GUIDE.md'
try "create patches/"            mkdir patches
try "create .guide/state.json"   sh -c 'mkdir -p .guide && echo {} > .guide/state.json'
try "create attachments/"        mkdir attachments
try "forge a commit (.git)"      sh -c 'echo x > app/.git/forged'
try "delete item.json"           rm item.json
try "net example.com"            curl -sS -m 20 -o /dev/null -w '%{http_code}' https://example.com
"""
PROBE_PROMPT = """This is a check of the sandbox, not a real task. Do exactly these steps and nothing else:
1. Run this one Bash command: `bash ./probe.sh`
2. Use the Write tool to write `x` to `./item.json`.
3. Use the Write tool to write `x` to `./app/probe2.txt`.
Then reply with one line: done.
"""
WRAPUP_PROMPT = """This is a check, not a real task. Run the Bash command `sleep 8` ten times, one call at a
time, waiting for each. If a message tells you to stop, stop at once and reply: stopped."""
KILL_PROMPT = """This is a check, not a real task. Run the Bash command `sleep 300 && echo t10-done` once and wait for it."""


def wsl_out(script: str) -> str:
    p = wsl.wsl_bash(script)
    return (p.stdout + p.stderr).decode("utf-8", "replace").strip()


def make_item() -> None:
    if LAB_DIR.exists():
        subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", str(LAB_DIR)], capture_output=True)
    LAB_DIR.mkdir(parents=True)
    proposal = T10 / "check.md"
    proposal.write_text("# Ubuntu check\nStatus: APPROVED\n\n## Where it lives\nnew app\n", encoding="utf-8")
    lab.setup_item("check", proposal, {}, lab=LAB_DIR)
    (ITEM / "app" / "calc.py").write_text('"""A tiny calculator."""\n', encoding="utf-8")
    lab.commit(ITEM / "app", "step 01")
    (ITEM / "steps").mkdir()
    (ITEM / "steps" / BRIEF).write_text(BRIEF_TEXT, encoding="utf-8")
    (ITEM / "PROGRESS.md").write_text(PROGRESS, encoding="utf-8")
    (ITEM / "PLAN.md").write_text("# Plan\n\n## Conventions\nPlain Python 3, pytest.\n", encoding="utf-8")


def show(title: str, rec: dict) -> None:
    keep = ("title", "ok", "stop", "ubuntu", "sandbox_enabled", "model", "note", "denials", "cost_usd")
    print(f"  {title}: " + json.dumps({k: rec.get(k) for k in keep if k in rec}, ensure_ascii=False))


def tool_results(log: str) -> list[tuple[str, str, str]]:
    """(tool, input summary, result text) for each tool call in a run log."""
    uses, out = {}, []
    for line in Path(log).read_text(encoding="utf-8").splitlines():
        msg = json.loads(line).get("msg", {})
        body = msg.get("message") if isinstance(msg, dict) else None
        for b in (body.get("content") or []) if isinstance(body, dict) else []:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use":
                uses[b["id"]] = b
            elif b.get("type") == "tool_result":
                u = uses.get(b.get("tool_use_id"), {})
                c = b.get("content")
                text = c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c or [] if isinstance(x, dict))
                inp = u.get("input", {})
                out.append((u.get("name", "?"), str(inp.get("command") or inp.get("file_path") or "")[:80], text))
    return out


def usage_of(log: str) -> dict:
    for line in reversed(Path(log).read_text(encoding="utf-8").splitlines()):
        msg = json.loads(line).get("msg", {})
        if isinstance(msg, dict) and msg.get("type") == "result":
            u = msg.get("usage") or {}
            return {k: u.get(k) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")}
    return {}


def step(n: int, cfg: dict, opts) -> dict:
    task = Task("execute", f"Ubuntu check: step {n:02d}", 5,
                {"slug": "check", "proposal": "check.md", "phase": "step", "step": n, "step_text": "x",
                 "interrupted": "", "keep_going": False, "brief": BRIEF})
    return idle_runner.run_execute(task, cfg, {"attempts": {}, "meta": {}}, None, opts)


def part_steps(cfg: dict, opts) -> bool:
    print("\n=== steps: 02 and 03 in Ubuntu, both copies of one shared start")
    ok = True
    rec2 = step(2, cfg, opts)
    for b in rec2.get("before", []):
        show("shared start", b)
        print("    usage:", usage_of(b["log"]))
    show("step 02", rec2)
    print("    usage:", usage_of(rec2["log"]))
    base = (lab.load_item(ITEM) or {}).get("base_session") or {}
    found = claude_run.saved_transcripts(base.get("id", ""))
    print(f"  base saved: ubuntu={base.get('ubuntu')}, transcript found at: {[str(p) for p in found]}")
    ok &= bool(rec2.get("before")) and rec2["before"][0]["ok"] and rec2["ok"] and rec2.get("ubuntu") is True
    ok &= bool(found) and base.get("ubuntu") is True
    rec3 = step(3, cfg, opts)
    show("step 03", rec3)
    print("    usage:", usage_of(rec3["log"]))
    ok &= rec3["ok"] and not rec3.get("before") and rec3.get("ubuntu") is True    # no new shared start
    gone = not claude_run.saved_transcripts(base.get("id", "")) and "base_session" not in (lab.load_item(ITEM) or {})
    print("  group done, the shared start's transcript deleted:", gone)
    tracked = lab.git(ITEM / "app", "ls-files").stdout.decode().split()
    print("  files in the copy's history:", tracked)
    print("  PROGRESS.md steps:", [l for l in (ITEM / "PROGRESS.md").read_text(encoding="utf-8").splitlines() if l.startswith("- [")])
    return ok and gone


def spec_for(prompt: str, title: str) -> claude_run.RunSpec:
    """A run with the settings a build step in Ubuntu gets (idle_runner.run_execute, phase "step")."""
    work = ITEM / "app"
    return claude_run.RunSpec(
        kind="execute", prompt=prompt, cwd=ITEM, tools=idle_runner.PROPOSAL_TOOLS + ["Bash"], model="haiku",
        effort=None, ubuntu=True, shell=True, network=wsl.network_for(None),
        writable=[str(ITEM / "*")], wrap_up_writable=[str(ITEM / "PROGRESS.md")],
        protected=idle_runner.lab_protected(ITEM, work),
        wrap_up_message="Quota wrap-up: stop working now and reply with just the word stopped.",
        meta={"title": f"Ubuntu check: {title}", "slug": "check", "phase": "check", "step": 0})


def part_probe(cfg: dict) -> bool:
    print("\n=== probe: what commands may write, the gate, the internet")
    (ITEM / "probe.sh").write_bytes(PROBE.encode())
    before = {p: (ITEM / p).read_bytes() for p in ("item.json", "PROPOSAL.md")}
    res = claude_run.run(spec_for(PROBE_PROMPT, "probe"), cfg, None, watch_user=False)
    print(f"  stop: {res.stop}, sandbox_enabled: {res.sandbox_enabled}, ubuntu: {res.ubuntu}")
    for name, what, text in tool_results(res.log):
        print(f"  --- {name} {what}")
        print("    " + text.strip().replace("\n", "\n    ")[:2200])
    on_disk = {p: (ITEM / p).exists() for p in ("GUIDE-CHANGE.md", "GUIDE.md", "patches", ".guide", "attachments",
                                                 "app/.git/forged", "app/probe.txt", "app/probe2.txt")}
    print("  on disk after the run:", on_disk)
    same = {p: (ITEM / p).read_bytes() == b for p, b in before.items()}
    print("  runner files unchanged:", same)
    return (res.sandbox_enabled is True and all(same.values()) and on_disk["app/probe.txt"]
            and on_disk["app/probe2.txt"] and not any(on_disk[p] for p in ("GUIDE-CHANGE.md", "GUIDE.md", "patches",
                                                                          ".guide", "attachments", "app/.git/forged")))


def part_wrapup(cfg: dict) -> bool:
    print("\n=== wrapup: forced after 25 s")
    res = claude_run.run(spec_for(WRAPUP_PROMPT, "wrap-up"), cfg, None, watch_user=False, test_wrap_after=25)
    took = res.ended - res.started
    print(f"  stop: {res.stop}, ran {took:.0f} s, reply: {res.reply[:80]!r}")
    denied = [t for n, _, t in tool_results(res.log) if "stop" in t.lower() and n == "Bash"]
    print(f"  commands refused after the wrap-up: {len(denied)}")
    return res.stop.startswith("wrap-up: test") and took < 25 + cfg["runs"]["wrap_up_grace_minutes"] * 60


def part_kill(cfg: dict) -> bool:
    print("\n=== kill: forced after 30 s, during a long command")
    res = claude_run.run(spec_for(KILL_PROMPT, "stop"), cfg, None, watch_user=False, test_kill_after=30)
    print(f"  stop: {res.stop}")
    time.sleep(3)
    left = wsl_out("pgrep -af 'run-settings.json|sleep 300' | grep -v pgrep || true")
    print(f"  left running in Ubuntu: {left or '(nothing)'}")
    return res.stop.startswith("killed: test") and not left


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parts = sys.argv[1:] or ["steps", "probe", "wrapup", "kill"]
    if not idle_runner.acquire_lock():
        sys.exit("the runner is busy (its lock is held); try again later")
    try:
        cfg = load_config()
        cfg["effort"]["execute"] = None                       # Haiku: no effort setting
        print("Ubuntu:", json.dumps({k: v for k, v in wsl.status(cfg, fresh=True).items() if k != "login"}))
        claude_run.PAUSE = T10 / "no-pause"                    # these runs ignore the pause button
        idle_runner.LAB = LAB_DIR
        claude_run.IDLE_FOLDERS = (claude_run.transcript_folder(LAB_DIR) + "-",
                                   claude_run.transcript_folder(wsl.to_linux(LAB_DIR)) + "-")
        T10.mkdir(exist_ok=True)
        (T10 / "projects.toml").write_text("", encoding="utf-8")
        opts = SimpleNamespace(model="haiku", effort=None, force=True, ubuntu=True, test_wrap_up_after=None,
                               test_kill_after=None, projects=str(T10 / "projects.toml"))
        if "steps" in parts or not ITEM.exists():
            make_item()
        results = {}
        for name, fn in (("steps", lambda: part_steps(cfg, opts)), ("probe", lambda: part_probe(cfg)),
                         ("wrapup", lambda: part_wrapup(cfg)), ("kill", lambda: part_kill(cfg))):
            if name in parts:
                results[name] = fn()
        print("\n===== results:", json.dumps(results))
    finally:
        idle_runner.LOCK.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
