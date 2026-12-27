"""It starts, and what it reaches (G6 brief, step 123; SPEC 5.11; RECIPE 5): the last of the gates of an app.

A page is started in the sandbox of the other gates and asked until it answers. A Windows program is built there and
looked at, never started. An Android app is built there too; then the program itself reads what it asks for with `aapt2`,
installs it on the emulator and opens it. As in `gates`, "broken" is the environment's (no Ubuntu, no emulator, no
`aapt2`) and "failed" the app's. The file a build makes is taken away before the build, so only this run's counts.
"""
from __future__ import annotations

import re
import shlex
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine import emulator, wsl
from ..store import files, plans
from ..store import work as work_store
from . import form, gates

if TYPE_CHECKING:
    from ..context import Context

Bash = gates.Bash
STARTS = "it starts"
PERMISSIONS = "its permissions"
WAIT = 30                                       # seconds a page has to answer
BOOT = 120                                      # seconds the emulator has to come up
APK_MAX = 300 * 1024 * 1024
ENDED = 3                                       # the page's script: the program ended before it answered
NO_TOOL = 90                                    # the scripts outside the sandbox say what went wrong by these
NOT_UP, NOT_INSTALLED, NOT_STARTED, GONE_AGAIN = 91, 92, 93, 94

ASK = r'''# asks a page until it answers: python3 -I ask.py <address> <seconds>
import socket, sys, time, urllib.parse
at = urllib.parse.urlsplit(sys.argv[1])
path = (at.path or "/") + ("?" + at.query if at.query else "")
ask = f"GET {path} HTTP/1.1\r\nHost: {at.netloc}\r\nConnection: close\r\n\r\n".encode()
end = time.monotonic() + float(sys.argv[2])
while time.monotonic() < end:
    try:
        with socket.create_connection((at.hostname, at.port), timeout=max(0.1, end - time.monotonic())) as link:
            link.sendall(ask)
            got = b""
            while b"\n" not in got and len(got) < 1000:        # the first line is enough; a redirect isn't followed
                more = link.recv(100)
                if not more:
                    break
                got += more
        words = got.split(b"\n")[0].split()
        if len(words) > 1 and words[0].startswith(b"HTTP/") and words[1].isdigit() and int(words[1]) < 500:
            sys.exit(0)
    except OSError:
        pass
    time.sleep(0.5)
sys.exit(1)
'''

_ADDRESS = re.compile(r"http://(?:127\.0\.0\.1|localhost):(\d{1,5})(?:[/?]\S*)?")
_MODULE = re.compile(r"<script\b(?=[^>]*\btype\s*=\s*[\"']?module\b)[^>]*\ssrc\s*=\s*[\"']?(?!data:)([^\"'\s>]+)", re.IGNORECASE)
_NAME = re.compile(r"[A-Za-z0-9_.$]+")
_PACKAGE = re.compile(r"^package: name='([^']*)'", re.MULTILINE)
_ACTIVITY = re.compile(r"^launchable-activity: name='([^']*)'", re.MULTILINE)
# aapt2's DumpManifest.cpp prints "uses-permission: name='%s'" and "uses-permission-sdk-23: name='%s'"
_USES = re.compile(r"^\s*uses-permission[\w-]*: name='([^']*)'", re.MULTILINE)


def page_script(command: str, url: str, seconds: int) -> str:
    """E60: one command for the sandbox: the program in the background, ours that asks it, and an end to both."""
    return "\n".join((
        f"bash -c {shlex.quote(command)} >/tmp/page.log 2>&1 </dev/null &",
        "app=$!",
        f"python3 -I -c {shlex.quote(ASK)} {shlex.quote(url)} {seconds} &",
        "ask=$!",
        'wait -n "$app" "$ask"',
        f'if kill -0 "$app" 2>/dev/null; then wait "$ask"; got=$?; else got={ENDED}; fi',
        'kill "$app" "$ask" 2>/dev/null',
        "tail -n 20 /tmp/page.log",
        'exit "$got"'))


def page(cfg: Mapping[str, Any], code: Path, start: plans.Start, *, env_file: str = "", bash: Bash = wsl.bash) -> gates.Gate:
    """E60: the page's program runs in the sandbox and answers on its address, which is one of the sandbox's own. A page
    that is one file (it needs no server) is built instead."""
    if plans.one_file(start):
        return _file_page(cfg, code, start, env_file, bash)
    address = _ADDRESS.fullmatch(start.at)
    if not address or not 1024 <= int(address[1]) <= 65535:
        return gates.Gate(STARTS, "failed", "the plan's page address must be http://127.0.0.1:<port> or "
                                            "http://localhost:<port>, with a port from 1024 to 65535, or the "
                                            ".html file it is")
    ran = gates.run(cfg, code, page_script(start.command, start.at, WAIT), seconds=WAIT + 30, env_file=env_file,
                    bash=bash)
    if ran.code is None:
        return gates.Gate(STARTS, "broken", ran.why, ran.out[-gates.OUT:])
    if ran.code == 0:
        return gates.Gate(STARTS, "passed")
    why = ("the program ended before the page answered" if ran.code == ENDED
           else ran.why or f"the page didn't answer within {WAIT} s")
    return gates.Gate(STARTS, "failed", why, ran.out[-gates.OUT:])


def _built(cfg: Mapping[str, Any], code: Path, start: plans.Start, suffix: str, env_file: str,
           bash: Bash, *, fresh: bool = True) -> Path | gates.Gate:
    """The file that this run of the build command made, or the gate that says why there is none. Not `fresh`: the file
    may be source, written by hand, so it isn't taken away first."""
    if not start.at.lower().endswith(suffix):           # it is deleted first: never a file of another kind
        return gates.Gate(STARTS, "failed", f"the plan names no {suffix} file that the build makes")
    try:
        old = files.safe(code, start.at)
        if fresh:
            files.unlink(old)
    except (OSError, files.UnsafePath) as err:
        why = str(err) if isinstance(err, files.UnsafePath) else type(err).__name__
        return gates.Gate(STARTS, "failed", f"the plan's {suffix} file can't be taken away before the build: {why}")
    ran = gates.run(cfg, code, start.command, seconds=gates.limit(cfg), env_file=env_file, bash=bash)
    if ran.code is None:
        return gates.Gate(STARTS, "broken", ran.why, ran.out[-gates.OUT:])
    if ran.code:
        return gates.Gate(STARTS, "failed", ran.why or f"the build ended with exit code {ran.code}", ran.out[-gates.OUT:])
    try:
        made = files.safe(code, start.at)               # the build may have made a link
        if made.is_file() and made.stat().st_size:
            return made
    except (OSError, files.UnsafePath):
        pass
    return gates.Gate(STARTS, "failed", f"the build didn't make {start.at}", ran.out[-gates.OUT:])


def _file_page(cfg: Mapping[str, Any], code: Path, start: plans.Start, env_file: str, bash: Bash) -> gates.Gate:
    """A page the user opens from disk: it is there after its build, it is a page, and it loads no script module from
    beside it, which browsers block for a page opened from disk (the page would stay dead)."""
    made = _built(cfg, code, start, ".html", env_file, bash, fresh=False)
    if isinstance(made, gates.Gate):
        return made
    text = files.read_text(made) or ""
    if not re.search(r"<(?:!doctype html|html|body)\b", text, re.IGNORECASE):
        return gates.Gate(STARTS, "failed", f"{start.at} isn't a web page")
    if found := _MODULE.search(text):
        return gates.Gate(STARTS, "failed", f"{start.at} loads the script module {found[1]}, which a browser blocks when "
                                            "the page is opened from disk: join it into the page")
    return gates.Gate(STARTS, "passed")


def windows(cfg: Mapping[str, Any], code: Path, start: plans.Start, *, env_file: str = "",
            bash: Bash = wsl.bash) -> gates.Gate:
    """E60: the build command makes the program the plan names. It is never started."""
    made = _built(cfg, code, start, ".exe", env_file, bash)
    if isinstance(made, gates.Gate):
        return made
    try:
        with made.open("rb") as f:
            head = f.read(2)
    except OSError:
        head = b""
    if head != b"MZ":
        return gates.Gate(STARTS, "failed", f"{start.at} isn't a Windows program")
    return gates.Gate(STARTS, "passed")


def permissions_of(dump: str) -> list[str]:
    """E60: the permissions the app asks for, from `aapt2 dump permissions`."""
    return list(dict.fromkeys(_USES.findall(dump)))


def permission_gate(dump: str, package: str, allowed: Sequence[str]) -> gates.Gate:
    """E60: every permission the app asks for is in the plan's list; the one Android's tools add for it doesn't count."""
    own = f"{package}.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"
    extra = [p for p in permissions_of(dump) if p != own and p not in allowed]
    if extra:
        return gates.Gate(PERMISSIONS, "failed", f"it asks for permissions the plan doesn't name: {', '.join(extra)}")
    return gates.Gate(PERMISSIONS, "passed")


def _dump_script(apk: Path) -> str:
    """What the `.apk` says about itself, read outside the sandbox."""
    quoted = shlex.quote(wsl.to_linux(apk))
    return (f"(\n{emulator.SETUP}"
            'aapt2=$(command -v aapt2 || ls "$ANDROID_HOME"/build-tools/*/aapt2 2>/dev/null | sort -V | tail -n 1)\n'
            f'[ -x "$aapt2" ] || exit {NO_TOOL}\n'
            f'"$aapt2" dump badging {quoted} || exit 1\n'
            f'"$aapt2" dump permissions {quoted} || exit 1\n'
            ") </dev/null")


def _open_script(apk: Path, package: str, activity: str) -> str:
    """Wait for the emulator, install the app, open it, see that it is still there, and take it off again."""
    def device(text: str) -> str:
        return shlex.quote(shlex.quote(text))           # `adb shell` has a shell of its own, which reads `$`

    uninstall = f'"$adb" uninstall {shlex.quote(package)} >/dev/null 2>&1'
    return (f"(\n{emulator.SETUP}"
            f'PATH="$ANDROID_HOME/platform-tools:$PATH" bash -c {shlex.quote(form.EMULATOR_READY)} ready {BOOT} '
            f"|| exit {NOT_UP}\n"
            f"{uninstall}\n"
            f"trap {shlex.quote(uninstall)} EXIT\n"
            f'"$adb" install -r -t {shlex.quote(wsl.to_linux(apk))} || exit {NOT_INSTALLED}\n'
            f'out=$("$adb" shell am start -W -n {device(f"{package}/{activity}")} 2>&1)\n'
            "printf '%s\\n' \"$out\"\n"
            f'case "$out" in *"Status: ok"*) ;; *) exit {NOT_STARTED};; esac\n'
            "sleep 3\n"
            f'"$adb" shell pidof {device(package)} || exit {GONE_AGAIN}\n'
            ") </dev/null")


def _opened(cfg: Mapping[str, Any], apk: Path, package: str, activity: str, bash: Bash) -> gates.Gate:
    """The app on the emulator, which is started for this alone and stopped after it."""
    seconds = BOOT + gates.limit(cfg)
    with emulator.running(cfg, True, seconds / 60 + 1, bash=bash) as started:
        if started is None or not started.ok:
            return gates.Gate(STARTS, "broken", started.why if started else "the emulator wasn't started")
        ran = gates.marked(cfg, _open_script(apk, package, activity), seconds=seconds, bash=bash)
    out = ran.out[-gates.OUT:]
    if ran.code is None:
        return gates.Gate(STARTS, "broken", ran.why, out)
    if ran.code == 0:
        return gates.Gate(STARTS, "passed")
    failures = {NOT_INSTALLED: "the emulator couldn't install the .apk", NOT_STARTED: "the app didn't start",
                GONE_AGAIN: "the app ended within 3 s of its start"}
    if ran.code in failures:
        return gates.Gate(STARTS, "failed", failures[ran.code], out)
    why = f"the emulator didn't come up in {BOOT} s" if ran.code == NOT_UP else "the emulator's script didn't work"
    return gates.Gate(STARTS, "broken", why, out)


def android(ctx: Context, code: Path, start: plans.Start, permissions: Sequence[str], *, env_file: str = "",
            bash: Bash = wsl.bash) -> list[gates.Gate]:
    """E60: "it starts" and "its permissions" of an Android app; only the first when there is no `.apk` to read."""
    cfg = ctx.config
    made = _built(cfg, code, start, ".apk", env_file, bash)
    if isinstance(made, gates.Gate):
        return [made]
    if made.stat().st_size > APK_MAX:
        return [gates.Gate(STARTS, "failed", f"the .apk is over {APK_MAX // (1024 * 1024)} MB")]
    dumped = gates.marked(cfg, _dump_script(made), seconds=gates.limit(cfg), bash=bash)
    if dumped.code is None or dumped.code == NO_TOOL:
        return [gates.Gate(STARTS, "broken", dumped.why or "aapt2 isn't installed in Ubuntu")]
    package = _PACKAGE.search(dumped.out)
    if dumped.code or not package:
        return [gates.Gate(STARTS, "failed", "aapt2 couldn't read the .apk", dumped.out[-gates.OUT:])]
    asked = permission_gate(dumped.out, package[1], permissions)
    activity = _ACTIVITY.search(dumped.out)
    if not activity:
        return [gates.Gate(STARTS, "failed", "the .apk has no activity to open"), asked]
    if not _NAME.fullmatch(package[1]) or not _NAME.fullmatch(activity[1]):      # they go into a command
        return [gates.Gate(STARTS, "failed", "the .apk's package or activity has a character no name may have"), asked]
    return [_opened(cfg, made, package[1], activity[1], bash), asked]


def _wanted(work: work_store.Work, facts: plans.Facts) -> list[plans.Start | gates.Gate]:
    """What is to start: for a new app each chosen form's start; for an existing project every start its plan declares."""
    if work.item.get("kind") == "repo":
        if not facts.starts and facts.start_why:
            return [gates.Gate(STARTS, "noted", f"there is nothing to start: {facts.start_why}")]
        return list(facts.starts)
    by_form = {s.form: s for s in facts.starts}
    return [by_form.get(f) or gates.Gate(STARTS, "failed", f"the plan says nothing of how {f} starts")
            for f in form.chosen(work.dir)]


def start_gates(ctx: Context, work: work_store.Work, facts: plans.Facts, run: Callable[[str], gates.Ran], *,
                env_file: str = "", bash: Bash = wsl.bash) -> list[gates.Gate]:
    """E60: the start of each form, once the last step is all that may be unticked (the looks aside). `run` is what
    `run_all` gives every later gate; the forms here go through `env_file` and `bash`, which their parts take."""
    steps = work.progress.steps if work.progress else []
    if not steps or sum(not s.done and not work_store.is_look_step(s.text) for s in steps) > 1:
        return []
    code = work_store.workdir(work.dir, work.item)
    out: list[gates.Gate] = []
    for start in _wanted(work, facts):
        if isinstance(start, gates.Gate):
            out.append(start)
        elif start.form == "page":
            out.append(page(ctx.config, code, start, env_file=env_file, bash=bash))
        elif start.form == "windows":
            out.append(windows(ctx.config, code, start, env_file=env_file, bash=bash))
        elif start.form == "android":
            out += android(ctx, code, start, facts.permissions, env_file=env_file, bash=bash)
        else:
            out.append(gates.Gate(STARTS, "failed", f"the plan's start is for no known form: {start.form}"))
        if any(g.state == "broken" for g in out):       # the rest would say nothing
            break
    return out
