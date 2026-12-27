"""What a new app becomes, and what its build runs need inside Ubuntu's sandbox (G6 brief, step 41; SPEC 5.3, 5.11).
Port of v1's `buildenv.py` and the form functions of its `lab.py`.

An app ends as a page on this PC, a Windows program (.exe) or an Android app (.apk), or more than one; the work's
`form.json` says which (`chosen`). A page needs nothing here. For "android" and "windows" a build step's run gets, on top
of its usual rules:
- the build sites on its allowlist (`network`), under the "packages" internet rule only;
- an environment for every Bash command (`env_script`): the sandbox's proxy given to Java, which ignores HTTPS_PROXY;
  Java's and .NET's temporary folders inside the code folder, since the sandbox keeps /tmp and /run/user read-only; every
  cache in the code folder's `.build-cache\\`, which its history never holds. A SessionStart hook names the script in
  $CLAUDE_ENV_FILE, so Claude Code sources it ahead of each command (`RunSpec.env_file`);
- for Android, the emulator (`engine\\emulator.py`, started outside the sandbox) and a way to reach it: an `adb` on the
  commands' PATH that first starts a small forwarder carrying adb through the sandbox's proxy, with `localhost` on the
  allowlist for these runs only.
Those files lie in the work's `.build-env\\`, outside the app's history, and runs can't change them (`phases.protected`).
"""
from __future__ import annotations

import contextlib
import re
import shlex
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine import emulator, phases, wsl
from ..store import files, history, journal, plans
from ..store import work as work_store
from . import rules

if TYPE_CHECKING:
    from ..context import Context
    from ..engine.phases import RunSpec

FORMS: Mapping[str, str] = {"page": "A page on this PC", "windows": "A Windows program (.exe)",
                            "android": "An Android app (.apk) for your phone"}
HOSTS: Mapping[str, Sequence[str]] = {"android": rules.BUILD_HOSTS[:6], "windows": rules.BUILD_HOSTS[6:]}
CACHE = ".build-cache"         # in the code folder: every cache and temp folder of the builds
PROFILE = "/etc/profile.d/idea-thinkerer-builds.sh"      # runner\tools\setup_builds.sh writes it
SDK = "/opt/android-sdk"
LOCALHOST = "localhost"        # adb through the sandbox's proxy; reaches any port of Ubuntu's own 127.0.0.1
GONE = "That piece of work isn't there any more."
PLANNED = "The plan is written for what you chose before, so this can't change now."

# Build outputs, kept out of the history for these forms only (a page's bin\ may hold scripts). Unlike the installed
# packages, they stay in the folder: the .apk and the .exe are what you get.
BUILD_EXCLUDES: Mapping[str, Sequence[str]] = {
    "android": ["build/", "local.properties", "*.apk", "*.aab", "captures/"],
    "windows": ["bin/", "obj/", "out/", "*.exe"],
}
GRADLE_PROPERTIES = ("org.gradle.daemon=false\n"                 # nothing left running after a command
                     "org.gradle.vfs.watch=false\n"              # no file watching on /mnt/c
                     "kotlin.compiler.execution.strategy=in-process\n")   # its own daemon wrote in /tmp

# F013: what FORM.md's "Pick:" line may say
FORM_WORDS = {"page": "page", "web": "page", "windows": "windows", "exe": "windows", "android": "android", "apk": "android"}
PICK_RE = re.compile(r"^\s*\**\s*Pick\s*\**\s*:\s*\**(.+?)\**\s*$", re.IGNORECASE | re.MULTILINE)

# ---- the files a build run gets (B004-B007) ------------------------------------------------------------------

ENV_HEAD = """# Written by the idea thinkerer before each build step (v2\\thinkerer\\flows\\form.py). Claude Code sources it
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
# adb for a build step in the sandbox (v2\\thinkerer\\flows\\form.py). The emulator and its adb server run outside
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
ADBFWD = r"""# adb through the sandbox's proxy (v2\thinkerer\flows\form.py; checks\t12_builds.py): listens on the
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


# ---- the forms and the pick ------------------------------------------------------------------------------

def _picked(folder: Path) -> list[str]:
    """The known forms `form.json` names, in its order, each once; [] when it says nothing usable."""
    data = files.read_json(folder / phases.FORM_CHOICE, None)
    given = data.get("chosen") if isinstance(data, dict) else None
    return list(dict.fromkeys(f for f in given if isinstance(f, str) and f in FORMS)) if isinstance(given, list) else []


def chosen(folder: Path) -> list[str]:
    """B001: the forms of the work in `form.json`'s order; a page when it is missing, unreadable or names none."""
    return _picked(folder) or ["page"]


def of(work: work_store.Work) -> list[str]:
    """What the work's app is: the forms chosen for a new one; for an existing project, which has no form.json, those its
    plan says it starts."""
    if work.item.get("kind") != "repo":
        return chosen(work.dir)
    return [s.form for s in plans.facts(files.read_text(work.dir / "PLAN.md") or "").starts]


def pick(text: str) -> list[str]:
    """F013: the forms FORM.md's "Pick:" line names, in `FORMS`' order; [] if none."""
    found = PICK_RE.search(text)
    words = set(re.findall(r"[a-z]+", found.group(1).lower())) if found else set()
    named = {FORM_WORDS[w] for w in words if w in FORM_WORDS}
    return [f for f in FORMS if f in named]


def state(folder: Path, item: Mapping[str, Any]) -> str:
    """"" (not a new app), "missing" (the form run writes Claude's opinion), "unchosen" (waits for you to pick) or "ok"."""
    if item.get("kind") != "app":
        return ""
    if _picked(folder):
        return "ok"
    return "unchosen" if pick(files.read_text(folder / phases.FORM) or "") else "missing"


def choose(ctx: Context, app: str, work: str, forms: Sequence[str]) -> list[str]:
    """B041, B070: your pick, kept in `FORMS`' order in `form.json` beside what Claude picked, through the journal; []
    and nothing written when it names no known form. WorkError once the work has a plan, which was written for the old one.
    A `form.json` nobody can read is set aside."""
    kept = [f for f in FORMS if f in forms]
    if not kept:
        return []
    folder = work_store.work_dir(ctx, app, work)
    path = folder / phases.FORM_CHOICE
    with journal.action(ctx, "form", f"What you get: {text(kept)}", [path], app=app):
        if work_store.load_item(folder) is None:
            raise work_store.WorkError(GONE)
        if (folder / "PLAN.md").exists():
            raise work_store.WorkError(PLANNED)
        if path.is_file() and not isinstance(files.read_json(path, None), dict):
            files.set_aside(path, ctx.clock)
        claude = pick(files.read_text(folder / phases.FORM) or "")
        files.write_json(path, {"chosen": kept, "claude_picked": claude, "at": ctx.clock()})
    history.commit(ctx, "projects", f"What you get: {app}", [path])
    return kept


def text(forms: Sequence[str]) -> str:
    """B041: "A page on this PC, An Android app (.apk)"."""
    return ", ".join(FORMS[f].replace(" for your phone", "") for f in forms)


def settle(folder: Path, before: str | None, ok: bool) -> bool:
    """S031: the end of a form run. FORM.md must differ from what stood there before, name a pick, and come from a run that
    wasn't cut short (`ok`); else it is put back as it was, or removed. The caller holds the journal's lock and the work's."""
    path = folder / phases.FORM
    now = files.read_text(path)
    if ok and now is not None and now != before and pick(now):
        return True
    if before is None:
        files.unlink(path)
    else:
        files.write_text(path, before)
    return False


# ---- what a build run gets -------------------------------------------------------------------------------

def builds(forms: Sequence[str]) -> list[str]:
    """B002: the forms among these that are built in the sandbox: Android first, then Windows."""
    return [f for f in ("android", "windows") if f in forms]


def network(eff: rules.Effective, forms: Sequence[str]) -> dict[str, Any]:
    """R002-R005: the sandbox's internet rule for a build run: `rules.network`, with the build sites under the "packages"
    rule and localhost for an Android app's emulator under every rule (it isn't the internet). A page gets it as it is."""
    extra = [h for f in builds(forms) for h in HOSTS[f]] if eff.values["internet"] == "packages" else []
    net = rules.network(eff, extra)
    if "android" not in forms:
        return net
    if net["allowedDomains"] == ["*"]:
        return {"allowedDomains": ["*", LOCALHOST]}
    return {**net, "allowedDomains": sorted({*net["allowedDomains"], LOCALHOST})}


def git_excludes(forms: Sequence[str]) -> list[str]:
    """The build outputs the history leaves out for these forms."""
    return [p for f in builds(forms) for p in BUILD_EXCLUDES[f]]


def env_script(folder: Path, code: Path, forms: Sequence[str]) -> str:
    """B004, B006, B007: the script every Bash command of a build run sources first (Ubuntu paths, LF line ends)."""
    def quoted(path: Path) -> str:
        return shlex.quote(wsl.to_linux(path))

    script = ENV_HEAD.format(profile=PROFILE, cache=quoted(code / CACHE), bin=quoted(folder / phases.BUILD_ENV / "bin"))
    if "android" in forms:
        script += ENV_ANDROID.format(sdk=SDK, props=shlex.quote(GRADLE_PROPERTIES.rstrip("\n")))
    if "windows" in forms:
        script += ENV_WINDOWS
    return script


def prepare(folder: Path, code: Path, forms: Sequence[str]) -> str:
    """B003, B004: write the work's `.build-env\\` for a build run of these forms and give the env script's Ubuntu path;
    "" for forms that build nothing, and then nothing is written. CantStart when it can't be written, or would be written
    through a link."""
    if not builds(forms):
        return ""
    env = folder / phases.BUILD_ENV
    made = {"env.sh": env_script(folder, code, forms)}
    if "android" in forms:
        made["adbfwd.py"] = ADBFWD
        made["bin/adb"] = ADB.format(sdk=SDK, fwd=shlex.quote(wsl.to_linux(env / "adbfwd.py")))
        made["bin/emulator-ready"] = EMULATOR_READY
    try:
        for name, content in made.items():                      # LF only: bash reads them
            files.write_bytes(files.safe(folder, f"{phases.BUILD_ENV}/{name}"), content.encode("utf-8"))
    except (OSError, files.UnsafePath) as err:
        raise phases.CantStart(f"the build environment couldn't be written ({type(err).__name__})") from err
    return wsl.to_linux(env / "env.sh")


def rule(forms: Sequence[str], internet: str, workdir: str) -> str:
    """B008: the lines a build step's commands rule gets for these forms (`rules.commands_rule`'s `build`); "" for a page."""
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
        lines.append("- This idea has no internet, so builds can't download anything: they work only with what "
                     f"{cache} already holds. If a build needs a download, say so in the step report.")
    if "android" in made:
        lines.append("- An Android emulator runs for this step, outside the sandbox (it boots in about 30 s). "
                     "Run `emulator-ready` before the first use; it waits until the emulator is up. Then use "
                     "`adb` as usual: `adb install -r <the .apk>`, `adb shell am start -W -n <package>/<activity> "
                     "</dev/null` (`Status: ok` means it started), and `adb exec-out screencap -p > "
                     f"{workdir}/{CACHE}/shot.png` to look at the screen with the Read tool. `adb` reaches the "
                     "emulator through a forwarder it starts by itself; the emulator is stopped after this run.")
    return "\n".join(lines)


@contextlib.contextmanager
def emulator_for(ctx: Context, spec: RunSpec, *, bash: emulator.Bash = wsl.bash) -> Iterator[object]:
    """One of `Hooks.around` (B009, S003): the Android emulator for a run that wants it. One that doesn't start stops the
    run, and it is stopped after every run that wanted it, also one that never started."""
    if not spec.emulator:
        yield None
        return
    limits = ctx.config["runs"]
    minutes = limits["max_run_minutes"] + limits["wrap_up_grace_minutes"] + 5
    with emulator.running(ctx.config, True, minutes, bash=bash) as started:
        assert started is not None
        if not started.ok:
            raise phases.CantStart(f"the Android emulator didn't start: {started.why}")
        yield started
