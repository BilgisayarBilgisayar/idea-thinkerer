"""What the build steps of an Android app or a Windows program need inside Ubuntu's sandbox
(NEXT-PLAN 4b, SPEC.md section 6; checks\\FINDINGS.md test 12, 2026-12-14).

An idea's chosen forms ("What you get") are in lab\\<slug>\\form.json: {"chosen": ["page", "windows",
"android"]}. A plain page needs nothing here. For "android" and "windows" the runner gives a build
step's run, on top of its usual rules:
- the build sites on its allowlist (network): Google's Maven, Maven Central and the Gradle plugin
  portal for Android; NuGet and Go's module proxy for Windows programs. Only under the "packages"
  internet rule: "open" reaches them anyway, and "none" stays none (the idea's own choice);
- an environment for every Bash command (env_script): the sandbox's proxy given to Java, which
  ignores HTTPS_PROXY; Java's and .NET's temporary folders inside the work folder, since the
  sandbox keeps /tmp and /run/user read-only; every cache in <work>\\.build-cache\\ (lab.PACKAGE_EXCLUDES
  keeps it out of the copy's history and lab.tidy removes it). The runner writes the script before
  each such run and a SessionStart hook names it in $CLAUDE_ENV_FILE, so Claude Code sources it
  ahead of each command, inside the sandbox, where the proxy's address exists
  (claude_run.RunSpec.env_file; checked 2026-12-14);
- for Android, the emulator (emulator.py, started outside the sandbox) and a way to reach it: an
  `adb` on the commands' PATH that first starts a small forwarder carrying adb through the sandbox's
  proxy (CONNECT localhost:5037), with `localhost` on the allowlist for these runs only.
Those files live in lab\\<slug>\\.build-env\\, outside the app's git history, and runs can't change them
(idle_runner.lab_protected).
"""
from __future__ import annotations

import shlex
from pathlib import Path

import rules
import wsl
from common import read_json

FORM_FILE = "form.json"
FORMS = ("page", "windows", "android")
BUILD_FORMS = ("windows", "android")
FOLDER = ".build-env"          # in lab\<slug>\: the env script, the adb wrapper and its forwarder
CACHE = ".build-cache"         # in the work folder: every cache and temp folder of the builds
PROFILE = "/etc/profile.d/idea-thinkerer-builds.sh"      # runner\tools\setup_builds.sh writes it
SDK = "/opt/android-sdk"

# The sites the builds download from (test 12). Go's sites are given with every Windows program:
# a Go build fetches its modules only if the project uses Go.
HOSTS = {
    "android": ["dl.google.com", "maven.google.com", "repo.maven.apache.org", "repo1.maven.org",
                "plugins.gradle.org", "plugins-artifacts.gradle.org"],
    "windows": ["api.nuget.org", "proxy.golang.org", "sum.golang.org"],
}
LOCALHOST = "localhost"        # adb through the sandbox's proxy; reaches any port of Ubuntu's own 127.0.0.1

# Build outputs, kept out of the copy's history for these forms only (a page's bin\ may hold scripts).
# Unlike PACKAGE_EXCLUDES, they stay in the folder: the .apk and the .exe are what you get.
BUILD_EXCLUDES = {
    "android": ["build/", "local.properties", "*.apk", "*.aab", "captures/"],
    "windows": ["bin/", "obj/", "out/", "*.exe"],
}
GRADLE_PROPERTIES = ("org.gradle.daemon=false\n"                 # nothing left running after a command
                     "org.gradle.vfs.watch=false\n"              # no file watching on /mnt/c
                     "kotlin.compiler.execution.strategy=in-process\n")   # its own daemon wrote in /tmp


def chosen_forms(item_dir: Path | str) -> list[str]:
    """The forms chosen for an idea, in the order form.json lists them: "page", "windows", "android".
    A missing or unreadable file, or one that names none of them, means ["page"]."""
    data = read_json(Path(item_dir) / FORM_FILE, None)
    chosen = data.get("chosen") if isinstance(data, dict) else None
    forms = list(dict.fromkeys(f for f in chosen if isinstance(f, str) and f in FORMS)) \
        if isinstance(chosen, list) else []
    return forms or ["page"]


def builds(forms: list[str]) -> list[str]:
    """The forms among these that are built in the sandbox: "android" first, then "windows"."""
    return [f for f in ("android", "windows") if f in forms]


def network(eff: rules.Effective, forms: list[str]) -> dict:
    """The sandbox's internet rule for a build step: rules.network, plus the build sites under the
    "packages" rule, plus localhost for an Android app's emulator (whatever the rule: it isn't the
    internet). A page gets rules.network as it is."""
    net = rules.network(eff)
    extra = [h for f in builds(forms) for h in HOSTS[f]] if eff.values["internet"] == "packages" else []
    if "android" in forms:
        extra.append(LOCALHOST)
    if not extra:
        return net
    if net.get("allowedDomains") == ["*"]:
        return {"allowedDomains": ["*"] + ([LOCALHOST] if LOCALHOST in extra else [])}
    return {**net, "allowedDomains": sorted(set(net["allowedDomains"]) | set(extra))}


def git_excludes(forms: list[str]) -> list[str]:
    """Build outputs the copy's git leaves out for these forms (lab.exclude_packages)."""
    return [p for f in builds(forms) for p in BUILD_EXCLUDES[f]]


# ---------- what the runner writes before a run ----------

ENV_HEAD = """# Written by the idea thinkerer before each build step (runner\\buildenv.py). Claude Code sources it
# ahead of every Bash command, inside the sandbox (a SessionStart hook names it in $CLAUDE_ENV_FILE).
[ -f {profile} ] && . {profile}
export BUILD_CACHE={cache}
export PATH={bin}:"$PATH"
# /tmp is read-only in the sandbox.
export TMPDIR="$BUILD_CACHE/tmp"
mkdir -p "$TMPDIR" 2>/dev/null
"""
ENV_ANDROID = """export GRADLE_USER_HOME="$BUILD_CACHE/gradle" ANDROID_USER_HOME="$BUILD_CACHE/android"
export ANDROID_HOME="${{ANDROID_HOME:-{sdk}}}" ANDROID_SDK_ROOT="${{ANDROID_SDK_ROOT:-{sdk}}}"
_gp="$GRADLE_USER_HOME/gradle.properties"
[ "$(cat "$_gp" 2>/dev/null)" = {props} ] || {{ mkdir -p "$GRADLE_USER_HOME" && printf '%s\\n' {props} > "$_gp"; }} 2>/dev/null
# Java ignores HTTPS_PROXY: the sandbox's proxy goes to the JVM itself. Its name and password (in the
# URL) only as http(s).proxyUser/Password, and Basic login for tunnels only if allowed. Java's own
# temporary folder is not TMPDIR.
_jt="-Djava.io.tmpdir=$TMPDIR"
_px="${{HTTPS_PROXY:-${{https_proxy:-}}}}"
if [ -n "$_px" ]; then
  _hp="${{_px#*://}}"; _hp="${{_hp%%/*}}"; _au=""
  case "$_hp" in *@*) _who="${{_hp%@*}}"; _hp="${{_hp##*@}}"
    _au="-Dhttp.proxyUser=${{_who%%:*}} -Dhttp.proxyPassword=${{_who#*:}} -Dhttps.proxyUser=${{_who%%:*}} -Dhttps.proxyPassword=${{_who#*:}} -Djdk.http.auth.tunneling.disabledSchemes= -Djdk.http.auth.proxying.disabledSchemes=";;
  esac
  export JAVA_TOOL_OPTIONS="-Dhttp.proxyHost=${{_hp%:*}} -Dhttp.proxyPort=${{_hp##*:}} -Dhttps.proxyHost=${{_hp%:*}} -Dhttps.proxyPort=${{_hp##*:}} -Dhttp.nonProxyHosts=localhost|127.0.0.1 $_au $_jt"
else
  export JAVA_TOOL_OPTIONS="$_jt"
fi
unset _gp _jt _px _hp _au _who
"""
ENV_WINDOWS = """export DOTNET_CLI_HOME="$BUILD_CACHE/dotnet" NUGET_PACKAGES="$BUILD_CACHE/nuget"
export DOTNET_NOLOGO=1 DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1 DOTNET_CLI_TELEMETRY_OPTOUT=1
export GOCACHE="$BUILD_CACHE/go-build" GOPATH="$BUILD_CACHE/go" GOTOOLCHAIN=local GOFLAGS=-modcacherw
# .NET makes its named locks under XDG_RUNTIME_DIR, which the sandbox keeps read-only.
export XDG_RUNTIME_DIR="$BUILD_CACHE/run"
mkdir -p "$XDG_RUNTIME_DIR" 2>/dev/null && chmod 700 "$XDG_RUNTIME_DIR" 2>/dev/null
"""

# On the commands' PATH for an Android app: adb as usual, reaching the emulator outside the sandbox.
ADB = """#!/bin/bash
# adb for a build step in the sandbox (runner\\buildenv.py). The emulator and its adb server run outside
# it; the sandbox's 127.0.0.1 is its own and Unix sockets are blocked, so a forwarder listening on the
# sandbox's port 5037 carries adb through the sandbox's proxy. It is started here when needed.
real="${{ANDROID_HOME:-{sdk}}}/platform-tools/adb"
case "$1" in kill-server|start-server)
  echo "adb $1: the adb server runs outside the sandbox and stays as it is"; exit 0;;
esac
if ! (exec 3<>/dev/tcp/127.0.0.1/5037) 2>/dev/null; then
  log="${{BUILD_CACHE:+$BUILD_CACHE/adbfwd.log}}"
  setsid nohup python3 {fwd} >>"${{log:-/dev/null}}" 2>&1 </dev/null &
  for _ in $(seq 1 30); do (exec 3<>/dev/tcp/127.0.0.1/5037) 2>/dev/null && break; sleep 0.1; done
fi
exec "$real" "$@"
"""
EMULATOR_READY = """#!/bin/bash
# Waits until the emulator (started outside the sandbox for this step) has booted: up to $1 seconds (120).
t="${1:-120}"; start=$SECONDS
while [ $((SECONDS - start)) -lt "$t" ]; do
  [ "$(adb shell getprop sys.boot_completed </dev/null 2>/dev/null | tr -d '\\r')" = 1 ] && { echo "emulator ready"; exit 0; }
  sleep 3
done
echo "the emulator didn't come up in $t s:"; adb devices; exit 1
"""
ADBFWD = r"""# adb through the sandbox's proxy (runner\buildenv.py; checks\t12_builds.py): listens on the
# sandbox's own 127.0.0.1:5037 and opens each connection as CONNECT localhost:5037.
import base64, os, socket, sys, threading
from urllib.parse import urlsplit
u = urlsplit(os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or sys.exit("adbfwd: no proxy"))
cred = base64.b64encode(f"{u.username}:{u.password}".encode()).decode() if u.username else None


def pipe(a, b):
    try:
        while (d := a.recv(65536)):
            b.sendall(d)
    except OSError:
        pass
    for s in (a, b):
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


def serve(c):
    try:
        p = socket.create_connection((u.hostname, u.port))
    except OSError as e:
        print("adbfwd: no proxy:", e, flush=True); c.close(); return
    head = "CONNECT localhost:5037 HTTP/1.1\r\nHost: localhost:5037\r\n"
    if cred:
        head += f"Proxy-Authorization: Basic {cred}\r\n"
    p.sendall((head + "\r\n").encode())
    r = b""
    while b"\r\n\r\n" not in r:
        d = p.recv(4096)
        if not d:
            break
        r += d
    if b" 200" not in r.split(b"\r\n")[0]:
        print("adbfwd: proxy said", r.split(b"\r\n")[0].decode(errors="replace"), flush=True)
        c.close(); p.close(); return
    rest = r.split(b"\r\n\r\n", 1)[1]
    if rest:
        c.sendall(rest)
    threading.Thread(target=pipe, args=(c, p), daemon=True).start()
    pipe(p, c)


s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
try:
    s.bind(("127.0.0.1", 5037))
except OSError:
    sys.exit(0)                   # one is listening already
s.listen()
while True:
    c, _ = s.accept()
    threading.Thread(target=serve, args=(c,), daemon=True).start()
"""


def env_script(item_dir: Path, work: Path, forms: list[str]) -> str:
    """The script every Bash command of a build step sources first (Ubuntu paths, LF line ends)."""
    q = lambda p: shlex.quote(wsl.to_linux(p))         # noqa: E731
    text = ENV_HEAD.format(profile=PROFILE, cache=q(Path(work) / CACHE), bin=q(Path(item_dir) / FOLDER / "bin"))
    if "android" in forms:
        text += ENV_ANDROID.format(sdk=SDK, props=shlex.quote(GRADLE_PROPERTIES.rstrip("\n")))
    if "windows" in forms:
        text += ENV_WINDOWS
    return text


def prepare(item_dir: Path, work: Path, forms: list[str]) -> str:
    """Write lab\\<slug>\\.build-env\\ for a build step of these forms and return the env script's
    Ubuntu path ("" for forms that build nothing, and then nothing is written)."""
    if not builds(forms):
        return ""
    folder = Path(item_dir) / FOLDER
    (folder / "bin").mkdir(parents=True, exist_ok=True)
    files = {folder / "env.sh": env_script(item_dir, work, forms)}
    if "android" in forms:
        files[folder / "adbfwd.py"] = ADBFWD
        files[folder / "bin" / "adb"] = ADB.format(sdk=SDK, fwd=shlex.quote(wsl.to_linux(folder / "adbfwd.py")))
        files[folder / "bin" / "emulator-ready"] = EMULATOR_READY
    for path, text in files.items():
        path.write_bytes(text.encode("utf-8"))           # LF only: bash reads them
    return wsl.to_linux(folder / "env.sh")


def protected(item_dir: Path) -> str:
    """The folder as one of the run's protected paths (idle_runner.lab_protected)."""
    return str(Path(item_dir) / FOLDER / "*")


# ---------- what the step is told (idle_runner.commands_rule) ----------

def rule(forms: list[str], internet: str, workdir: str) -> str:
    """The lines a build step's commands rule gets for these forms ("" for a page)."""
    made = builds(forms)
    if not made:
        return ""
    what = " and ".join({"android": "an Android app (.apk)", "windows": "a Windows program (.exe)"}[f] for f in made)
    cache = f"`{workdir}/{CACHE}/`"
    lines = [f"- This idea becomes {what}, built here. Every command already has what the builds need set: "
             f"the proxy for Java, and every cache and temporary folder in {cache}, which never reaches the "
             "project's history. Leave those settings as they are, and give each build a timeout of 600000 ms."]
    if "android" in made:
        lines.append("- Android: JDK 17, the Android SDK (platforms 35 and 36, build tools 35 and 36) and Gradle 8.14 "
                     "are installed. Build with the installed `gradle` (such as `gradle -q assembleDebug`), not "
                     "`./gradlew`, which would download Gradle again. The first build downloads for several "
                     "minutes; later ones take about a minute. Use the Android Gradle plugin 8.7 or newer, "
                     "`compileSdk` 35 or 36.")
    if "windows" in made:
        lines.append("- Windows programs: .NET 10 (`dotnet`) and Go (`go`) are installed. Build the .exe with "
                     "`dotnet publish -c Release -r win-x64 --self-contained -p:PublishSingleFile=true -o out` or "
                     "`GOOS=windows GOARCH=amd64 go build -o app.exe .`. An .exe can't run here: test the logic "
                     "with `dotnet test` or `go test` on Linux, and say in the step report how the user tries "
                     "the .exe on Windows.")
    if internet == "packages":
        sites = (["Google's Maven", "Maven Central", "the Gradle plugin portal"] if "android" in made else []) + \
                (["NuGet", "Go's module proxy"] if "windows" in made else [])
        lines.append(f"- The build sites are allowed too: {', '.join(sites[:-1])} and {sites[-1]}.")
    elif internet == "none":
        lines.append(f"- This idea has no internet, so builds can't download anything: they work only with what "
                     f"{cache} already holds. If a build needs a download, say so in the step report.")
    if "android" in made:
        lines.append(f"- An Android emulator runs for this step, outside the sandbox (it boots in about 30 s). "
                     "Run `emulator-ready` before the first use; it waits until the emulator is up. Then use "
                     "`adb` as usual: `adb install -r <the .apk>`, `adb shell am start -W -n <package>/<activity> "
                     f"</dev/null` (`Status: ok` means it started), and `adb exec-out screencap -p > "
                     f"{workdir}/{CACHE}/shot.png` to look at the screen with the Read tool. `adb` reaches the "
                     "emulator through a forwarder it starts by itself; the emulator is stopped after this run.")
    return "\n".join(lines)
