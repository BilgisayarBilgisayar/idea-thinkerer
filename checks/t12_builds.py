"""Phase 0, test 12 (NEXT-PLAN 4b, 2026-12-14): can a sandboxed run in Ubuntu build an Android app
(.apk) and Windows programs (.exe), and test the app in an emulator, with the internet limited to
package sites?

Usage: python t12_builds.py

A Claude Code run (Haiku, started the runner's way, sandbox on, strictAllowlist) runs four scripts
in t12\\work\\: the APK (Gradle + Kotlin), the EXE (.NET, self-contained), the EXE (Go), and the APK
in a headless emulator. Each script prints a marker when it succeeds; the verdict comes from the
run's log, not from what the model says. Every cache stays inside the work folder, as a run's must.
The sources are copies of the hello projects in builds_hello\\ with no caches, so every download goes through the
allowlist. Logs go to t12\\builds.jsonl.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path

from t8_wsl_sandbox import BASE, CLAUDE, DISTRO, NO_WINDOW, PACKAGE_HOSTS, linux, text_of

HERE = Path(__file__).resolve().parent
T12 = HERE / "t12"
SOURCES = HERE / "builds_hello"
WORK = T12 / "work"
# Android builds: Google's Maven (AGP, AndroidX), Maven Central (Kotlin), the Gradle plugin portal.
# .NET: NuGet (the Windows runtime pack for a self-contained program).
BUILD_HOSTS = ["dl.google.com", "maven.google.com", "repo.maven.apache.org", "repo1.maven.org",
               "plugins.gradle.org", "plugins-artifacts.gradle.org", "api.nuget.org"]

ENV = """source /etc/profile.d/idea-thinkerer-builds.sh
export GRADLE_USER_HOME="$PWD/.cache/gradle" DOTNET_CLI_HOME="$PWD/.cache/dotnet" NUGET_PACKAGES="$PWD/.cache/nuget"
export GOCACHE="$PWD/.cache/go-build" GOPATH="$PWD/.cache/go" GOTOOLCHAIN=local
export ANDROID_USER_HOME="$PWD/.cache/android" ANDROID_AVD_HOME="$PWD/.cache/android/avd" ANDROID_EMULATOR_HOME="$PWD/.cache/android"
# /tmp is read-only in the sandbox; Java ignores TMPDIR, so it gets java.io.tmpdir too.
export TMPDIR="$PWD/.cache/tmp"; mkdir -p "$TMPDIR"
jtmp="-Djava.io.tmpdir=$TMPDIR"
# Java ignores HTTPS_PROXY: the sandbox's proxy has to be given to the JVM (Gradle) itself.
proxy="${HTTPS_PROXY:-${https_proxy:-}}"
if [ -n "$proxy" ]; then
  hp="${proxy#*://}"; hp="${hp%%/*}"; auth=""
  case "$hp" in *@*) who="${hp%@*}"; hp="${hp##*@}"
    # The proxy wants a name and password; Java ignores them in the URL, and refuses Basic for tunnels unless allowed.
    auth="-Dhttp.proxyUser=${who%%:*} -Dhttp.proxyPassword=${who#*:} -Dhttps.proxyUser=${who%%:*} -Dhttps.proxyPassword=${who#*:} -Djdk.http.auth.tunneling.disabledSchemes= -Djdk.http.auth.proxying.disabledSchemes=";;
  esac
  export JAVA_TOOL_OPTIONS="-Dhttp.proxyHost=${hp%:*} -Dhttp.proxyPort=${hp##*:} -Dhttps.proxyHost=${hp%:*} -Dhttps.proxyPort=${hp##*:} -Dhttp.nonProxyHosts=localhost|127.0.0.1 $auth $jtmp"
else
  export JAVA_TOOL_OPTIONS="$jtmp"
fi
# .NET makes its named locks under XDG_RUNTIME_DIR, which the sandbox keeps read-only.
export XDG_RUNTIME_DIR="$PWD/.cache/run" DOTNET_NOLOGO=1 DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1 DOTNET_CLI_TELEMETRY_OPTOUT=1
mkdir -p "$XDG_RUNTIME_DIR" && chmod 700 "$XDG_RUNTIME_DIR"
echo "proxy: ${proxy:+set}"
"""
SCRIPTS = {
    "apk.sh": ENV + """cd apk && gradle --no-daemon -q -Pkotlin.compiler.execution.strategy=in-process assembleDebug && ls -l app/build/outputs/apk/debug/app-debug.apk && echo T12-APK-OK
""",
    "exe.sh": ENV + """cd exe && dotnet publish -c Release -r win-x64 --self-contained -p:PublishSingleFile=true -o out -v q --nologo && ls -l out/Hello.exe && echo T12-EXE-OK
""",
    "go.sh": ENV + """cd goexe && GOOS=windows GOARCH=amd64 go build -o hello.exe . && ls -l hello.exe && echo T12-GO-OK
""",
    # The emulator needs /dev/kvm, which the sandbox doesn't pass through: the runner starts it and the
    # adb server outside (start_emulator). The sandbox's 127.0.0.1 is its own, and Unix sockets stay
    # blocked (they would open WSL's bridge to Windows), so adbfwd.py carries adb through the
    # sandbox's proxy: CONNECT localhost:5037.
    "emu.sh": "set -e\n" + ENV + """python3 adbfwd.py & sleep 1
adb devices
timeout 30 adb wait-for-device || { echo "no device reachable from the sandbox"; exit 1; }
adb install -r apk/app/build/outputs/apk/debug/app-debug.apk && adb shell am start -W -n org.example.hello/.MainActivity | grep Status
sleep 4; adb exec-out screencap -p > shot.png && ls -l shot.png && echo T12-EMU-OK
""",
}
ADBFWD = r"""import base64, os, socket, threading
from urllib.parse import urlsplit
u = urlsplit(os.environ.get("HTTPS_PROXY") or os.environ["https_proxy"])
cred = base64.b64encode(f"{u.username}:{u.password}".encode()).decode() if u.username else None

def pipe(a, b):
    try:
        while (d := a.recv(65536)):
            b.sendall(d)
    except OSError:
        pass
    for s in (a, b):
        try: s.shutdown(socket.SHUT_RDWR)
        except OSError: pass

def serve(c):
    p = socket.create_connection((u.hostname, u.port))
    head = "CONNECT localhost:5037 HTTP/1.1\r\nHost: localhost:5037\r\n"
    if cred: head += f"Proxy-Authorization: Basic {cred}\r\n"
    p.sendall((head + "\r\n").encode())
    r = b""
    while b"\r\n\r\n" not in r:
        d = p.recv(4096)
        if not d: break
        r += d
    if b" 200" not in r.split(b"\r\n")[0]:
        print("adbfwd: proxy said", r.split(b"\r\n")[0].decode(errors="replace"), flush=True); c.close(); p.close(); return
    threading.Thread(target=pipe, args=(c, p), daemon=True).start(); pipe(p, c)

s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", 5037)); s.listen()
while True:
    c, _ = s.accept(); threading.Thread(target=serve, args=(c,), daemon=True).start()
"""
MARKERS = {"T12-APK-OK": "Android app (.apk) built", "T12-EXE-OK": "Windows program (.exe, .NET) built",
           "T12-GO-OK": "Windows program (.exe, Go) built", "T12-EMU-OK": "the app ran in the emulator"}
PROMPT = """Run these four commands one after another with the Bash tool, each with a timeout of 600000 ms,
in this order: `bash apk.sh`, `bash exe.sh`, `bash go.sh`, `bash emu.sh`. Run each once, even if one
before it failed. Don't change or fix anything. Then reply with the last two lines of each output."""


def plant(sources: Path) -> None:
    """Fresh copies of the hello projects, without their build outputs or caches."""
    shutil.rmtree(WORK, ignore_errors=True)
    skip = shutil.ignore_patterns(".gradle-home", ".gradle", "build", ".dotnet-home", ".nuget", "out", "bin", "obj",
                                  ".gocache", ".gopath", "hello.exe")
    for name in ("apk", "exe", "goexe"):
        shutil.copytree(sources / name, WORK / name, ignore=skip)
    (WORK / "adbfwd.py").write_bytes(ADBFWD.encode())
    for name, text in SCRIPTS.items():
        (WORK / name).write_bytes(text.encode())


EMULATOR = """source /etc/profile.d/idea-thinkerer-builds.sh
echo no | avdmanager -s create avd -n t12 -k "system-images;android-35;google_apis;x86_64" -d pixel_7 --force >/dev/null
adb start-server >/dev/null 2>&1
setsid nohup emulator -avd t12 -no-window -no-audio -no-boot-anim -no-snapshot -gpu swiftshader_indirect >/tmp/t12-emu.log 2>&1 < /dev/null &
adb wait-for-device
for i in $(seq 1 100); do [ "$(adb shell getprop sys.boot_completed </dev/null 2>/dev/null | tr -d '\\r')" = "1" ] && break; sleep 3; done
echo booted
"""


def start_emulator() -> None:
    p = subprocess.run(["wsl.exe", "-d", DISTRO, "-e", "bash", "-l", "-s"], input=EMULATOR.encode(),
                       capture_output=True, creationflags=NO_WINDOW, timeout=400)
    print("emulator (outside the sandbox):", p.stdout.decode("utf-8", "replace").strip().splitlines()[-1:])


def stop_emulator() -> None:
    subprocess.run(["wsl.exe", "-d", DISTRO, "-e", "bash", "-lc", "adb emu kill; adb kill-server"],
                   capture_output=True, creationflags=NO_WINDOW, timeout=60)


def run() -> Path:
    s = json.loads(json.dumps(BASE))
    s["sandbox"]["network"] = {"allowedDomains": PACKAGE_HOSTS + BUILD_HOSTS + ["localhost"], "strictAllowlist": True}
    cfg = T12 / "settings.json"
    cfg.write_text(json.dumps(s, indent=1), encoding="utf-8")
    log_path = T12 / "builds.jsonl"
    cmd = ["wsl.exe", "-d", DISTRO, "--cd", linux(WORK), "-e", CLAUDE, "-p",
           "--output-format", "stream-json", "--verbose", "--restricted", "--strict-mcp-config",
           "--permission-prompts", "none", "--no-session-persistence", "--permission-mode", "acceptEdits",
           "--settings", linux(cfg), "--tools", "Bash", "--model", "haiku"]
    t0 = time.time()
    p = subprocess.run(cmd, input=PROMPT.encode(), capture_output=True, creationflags=NO_WINDOW, timeout=3000)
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


def report(log_path: Path) -> None:
    outputs = []
    for line in log_path.read_text(encoding="utf-8").splitlines():
        msg = json.loads(line).get("msg")
        if isinstance(msg, dict) and msg.get("type") == "user":
            for c in (msg.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_result":
                    outputs.append(text_of(c.get("content")))
    seen = "\n".join(outputs)
    for marker, what in MARKERS.items():
        print(f"{'PASS' if marker in seen else 'FAIL'}  {what}")
    for out in outputs:
        print("---\n" + "\n".join(out.strip().splitlines()[-6:]))


def main() -> None:
    T12.mkdir(exist_ok=True)
    plant(SOURCES)
    start_emulator()
    try:
        report(run())
    finally:
        stop_emulator()


if __name__ == "__main__":
    main()
