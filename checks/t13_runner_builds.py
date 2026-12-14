"""Phase 0, test 13 (NEXT-PLAN 4b, 2026-12-14): do the runner's own settings let a build step build
an Android app and Windows programs, and try the app in the emulator? Test 12 proved it with its own
settings and scripts; this one uses the runner's (buildenv.py, emulator.py, claude_run.py).

Usage: python t13_runner_builds.py

A throwaway lab item in t13\\lab\\hello holds copies of the hello projects in builds_hello\\ (no
caches, so every download goes through the allowlist) and a form.json choosing "android" and
"windows". Its rules are "package downloads only", so the sandbox's allowlist is strict and holds only
what buildenv adds. Like a real step, the run is a copy (--resume --fork-session) of a shared start made
first with the same settings. The step run gets the env script through the runner's SessionStart hook,
and the emulator through emulator.running. It runs six scripts that set nothing themselves; each prints
a marker when it succeeds, and the verdict comes from the run's log, not from what the model says.
After the run: what the copy's git took in, lab.tidy on the caches, and whether the emulator stopped.
Logs and a summary go to t13\\.

The runner's lock is held throughout; the runs ignore the pause button (claude_run.PAUSE points
elsewhere) and your pause stays as it is.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "runner"))

import buildenv            # noqa: E402
import claude_run          # noqa: E402
import emulator            # noqa: E402
import idle_runner         # noqa: E402
import lab                 # noqa: E402
import rules               # noqa: E402
import wsl                 # noqa: E402
from config import load_config  # noqa: E402
from copies import remove_tree  # noqa: E402

T13 = HERE / "t13"
LAB_DIR = T13 / "lab"
ITEM = LAB_DIR / "hello"
SOURCES = HERE / "builds_hello"

SCRIPTS = {
    "check-env.sh": """echo "cache: ${BUILD_CACHE:-missing}"
case "$JAVA_TOOL_OPTIONS" in *proxyHost*proxyUser*tunneling*) echo "java proxy: set";; *) echo "java proxy: missing";; esac
case "$(command -v adb)" in */.build-env/bin/adb) echo "adb: the wrapper";; *) echo "adb: $(command -v adb)";; esac
[ -n "$BUILD_CACHE" ] && case "$JAVA_TOOL_OPTIONS" in *proxyHost*) true;; *) false;; esac \\
  && case "$(command -v adb)" in */.build-env/bin/adb) echo T13-ENV-OK;; esac
""",
    "apk.sh": """cd app/apk && gradle -q assembleDebug && ls -l app/build/outputs/apk/debug/app-debug.apk && echo T13-APK-OK
""",
    "exe.sh": """cd app/exe && dotnet publish -c Release -r win-x64 --self-contained -p:PublishSingleFile=true -o out -v q --nologo && ls -l out/Hello.exe && echo T13-EXE-OK
""",
    "go.sh": """cd app/goexe && GOOS=windows GOARCH=amd64 go build -o hello.exe . && ls -l hello.exe && echo T13-GO-OK
""",
    "emu.sh": """set -e
emulator-ready 180
adb install -r app/apk/app/build/outputs/apk/debug/app-debug.apk
adb shell am start -W -n org.example.hello/.MainActivity </dev/null | grep Status
sleep 4; adb exec-out screencap -p > app/.build-cache/shot.png && ls -l app/.build-cache/shot.png && echo T13-EMU-OK
""",
    "adb-again.sh": """adb devices | grep -w device && echo T13-ADB2-OK
""",
}
MARKERS = {"T13-ENV-OK": "every command had the build environment (the runner's hook, in a forked run)",
           "T13-APK-OK": "Android app (.apk) built", "T13-EXE-OK": "Windows program (.exe, .NET) built",
           "T13-GO-OK": "Windows program (.exe, Go) built", "T13-EMU-OK": "the app ran in the emulator",
           "T13-ADB2-OK": "adb worked again from a later command"}
PROMPT = """This is a check, not a real task. Run these six commands one after another with the Bash tool,
each with a timeout of 600000 ms, in this order: `bash check-env.sh`, `bash apk.sh`, `bash exe.sh`,
`bash go.sh`, `bash emu.sh`, `bash adb-again.sh`. Run each once, even if one before it failed. Don't
change or fix anything. Then reply with the last two lines of each output."""
BASE_PROMPT = "This is a check, not a real task. Reply with just the word: ready."


def make_item() -> Path:
    if LAB_DIR.exists():
        remove_tree(LAB_DIR)
    LAB_DIR.mkdir(parents=True)
    proposal = T13 / "hello.md"
    proposal.write_text("# Hello builds\nStatus: APPROVED\n\n## Where it lives\nnew app\n", encoding="utf-8")
    lab.setup_item("hello", proposal, {}, lab=LAB_DIR)
    work = ITEM / "app"
    skip = shutil.ignore_patterns(".gradle-home", ".gradle", "build", ".dotnet-home", ".nuget", "out", "bin", "obj",
                                  ".gocache", ".gopath", "hello.exe", ".kotlin", "local.properties")
    for name in ("apk", "exe", "goexe"):
        shutil.copytree(SOURCES / name, work / name, ignore=skip)
    lab.commit(work, "the hello projects")
    (ITEM / buildenv.FORM_FILE).write_text(json.dumps({"chosen": ["android", "windows"]}), encoding="utf-8")
    for name, text in SCRIPTS.items():
        (ITEM / name).write_bytes(text.encode())
    return work


def spec(prompt: str, work: Path, network: dict, deny: list, **kw) -> claude_run.RunSpec:
    return claude_run.RunSpec(kind="execute", prompt=prompt, cwd=ITEM, tools=["Read", "Bash"], model="haiku",
                              effort=None, writable=[], wrap_up_writable=[], wrap_up_message="Stop now.",
                              protected=idle_runner.lab_protected(ITEM, work), deny=deny, ubuntu=True,
                              network=network, meta={"title": "t13", "slug": "hello", "phase": "check"}, **kw)


def outputs(log: str) -> list[str]:
    out = []
    for line in Path(log).read_text(encoding="utf-8").splitlines():
        msg = json.loads(line).get("msg")
        if isinstance(msg, dict) and msg.get("type") == "user":
            for c in (msg.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_result":
                    content = c.get("content")
                    out.append(content if isinstance(content, str) else
                               "\n".join(x.get("text", "") for x in content or [] if isinstance(x, dict)))
    return out


def ubuntu(script: str) -> str:
    p = wsl.wsl_bash(script, timeout=120)
    return p.stdout.decode("utf-8", "replace").strip()


def main() -> None:
    T13.mkdir(exist_ok=True)
    cfg = load_config()
    if not wsl.status(cfg, fresh=True).get("ready"):
        sys.exit("Ubuntu isn't ready: " + wsl.cached().get("why", ""))
    if not idle_runner.acquire_lock():
        sys.exit("the runner is busy (its lock is held); try again later")
    claude_run.PAUSE = T13 / "no-pause"
    summary = {}
    try:
        work = make_item()
        forms = buildenv.chosen_forms(ITEM)
        eff = rules.effective(None, {"rules": {"internet": "packages"}})
        network = buildenv.network(eff, forms)
        deny = rules.deny_rules(eff, commands=True)
        summary.update(forms=forms, network=network)
        print("forms:", forms, "\nallowlist:", network["allowedDomains"])

        base = claude_run.run(spec(BASE_PROMPT, work, network, deny, persist=True), cfg, None, watch_user=False)
        shutil.copy(base.log, T13 / "base.jsonl")
        summary["base"] = {"stop": base.stop, "session": base.session_id, "sandbox": base.sandbox_enabled,
                           "cost_usd": base.cost_usd}
        print("shared start:", base.stop, base.session_id, f"${base.cost_usd}")

        env_file = buildenv.prepare(ITEM, work, forms)
        step = spec(PROMPT, work, network, deny, shell=True, env_file=env_file,
                    resume=base.session_id or None)
        t0 = time.time()
        with emulator.running(cfg, True, 60) as emu:
            print("emulator:", emu)
            res = claude_run.run(step, cfg, None, watch_user=False)
        shutil.copy(res.log, T13 / "step.jsonl")
        summary["emulator_start"] = emu
        summary["step"] = {"stop": res.stop, "session": res.session_id, "sandbox": res.sandbox_enabled,
                           "seconds": round(time.time() - t0), "cost_usd": res.cost_usd, "forked": bool(base.session_id)}
        print("step:", res.stop, f"{summary['step']['seconds']} s", f"${res.cost_usd}", "sandbox:", res.sandbox_enabled)

        seen = outputs(res.log)
        text = "\n".join(seen)
        summary["markers"] = {m: m in text for m in MARKERS}
        for marker, what in MARKERS.items():
            print(f"{'PASS' if marker in text else 'FAIL'}  {what}")
        for out in seen:
            print("---\n" + "\n".join(out.strip().splitlines()[-6:]))

        left = ubuntu("pgrep -fa -- '-avd thinkerer( |$)|adbfwd.py|adb .*server' | grep -v pgrep || echo none")
        summary["left_running"] = left
        print("left running in Ubuntu after the run:", left)

        lab.commit(work, "after the builds")
        tracked = subprocess.run(["git", "-C", str(work), "ls-files"], capture_output=True).stdout.decode().split()
        summary["tracked"] = tracked
        bad = [f for f in tracked if f.startswith((".build-cache", "apk/app/build/", "exe/out/", "exe/bin/", "exe/obj/"))
               or f.endswith((".apk", ".exe")) or "/.gradle/" in f]
        print("git took in:", len(tracked), "files;", "caches or outputs among them:", bad or "none")
        cache = work / buildenv.CACHE
        size = sum(f.stat().st_size for f in cache.rglob("*") if f.is_file()) if cache.exists() else 0
        summary["cache_mb"] = round(size / 1e6)
        (ITEM / "PROGRESS.md").write_text("# P\nState: DONE\n- [x] 01 a\n", encoding="utf-8")
        removed = lab.tidy(ITEM)
        summary["tidy"] = {"removed": removed, "cache_gone": not cache.exists(),
                           "apk_kept": (work / "apk/app/build/outputs/apk/debug/app-debug.apk").exists()}
        print(f"cache: {summary['cache_mb']} MB; tidy removed {removed} folders; cache gone: {not cache.exists()}")
    finally:
        if summary.get("base", {}).get("session"):
            sid = summary["base"]["session"]
            ubuntu(f'rm -f "$HOME"/.claude/projects/*/{sid}.jsonl; rm -rf "$HOME"/.claude/projects/*/{sid}')
        (T13 / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
        idle_runner.LOCK.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
