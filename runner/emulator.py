"""The Android emulator for the build steps of an Android app (NEXT-PLAN 4b; checks\\FINDINGS.md test 12).

The emulator needs /dev/kvm, which the sandbox doesn't pass through, so the runner starts it and its
adb server in Ubuntu outside the sandbox, just before such a step's run, and stops both after it,
also when the run fails or is killed (running()). The run reaches adb through the forwarder that
buildenv gives it. start() doesn't wait for the boot (about 30 s): the step builds first, and its
`emulator-ready` waits when it gets there. The emulator is started under `timeout`, so it ends by
itself even if the runner never gets to stop it.

The AVD ("thinkerer": a Pixel 7 with the Android 15 x86_64 image setup_builds.sh installs) is made
once, in the Ubuntu user's own ~/.android, and kept.
"""
from __future__ import annotations

import subprocess
from contextlib import contextmanager

import wsl

AVD = "thinkerer"
IMAGE = "system-images;android-35;google_apis;x86_64"
DEVICE = "pixel_7"
LOG = "$HOME/.cache/idea-thinkerer/emulator.log"

SETUP = """. /etc/profile.d/idea-thinkerer-builds.sh 2>/dev/null
export ANDROID_HOME="${ANDROID_HOME:-/opt/android-sdk}"
adb="$ANDROID_HOME/platform-tools/adb"
"""
START = SETUP + """emu="$ANDROID_HOME/emulator/emulator"
[ -x "$emu" ] && [ -x "$adb" ] || { echo "error=the Android emulator isn't installed in Ubuntu (runner/tools/setup_builds.sh)"; exit 0; }
[ -r /dev/kvm ] && [ -w /dev/kvm ] || { echo "error=/dev/kvm can't be used (is the Ubuntu user in the kvm group?)"; exit 0; }
# What a run that was never stopped left behind
pkill -KILL -f -- "-avd {avd}( |$)" 2>/dev/null; pkill -f -- "/adbfwd.py" 2>/dev/null
if [ ! -f "$HOME/.android/avd/{avd}.ini" ]; then
  echo no | avdmanager -s create avd -n {avd} -k "{image}" -d {device} --force >/dev/null 2>&1 \\
    || { echo "error=the AVD couldn't be made (is {image} installed?)"; exit 0; }
  echo created=1
fi
"$adb" start-server >/dev/null 2>&1 || { echo "error=adb's server didn't start"; exit 0; }
mkdir -p "$HOME/.cache/idea-thinkerer"
setsid nohup timeout {seconds} "$emu" -avd {avd} -no-window -no-audio -no-boot-anim -no-snapshot \\
  -gpu swiftshader_indirect >{log} 2>&1 </dev/null &
sleep 3
pgrep -f -- "-avd {avd}( |$)" >/dev/null && echo started=1 || echo "error=it stopped at once: $(tail -2 {log} | tr '\\n' ' ')"
"""
STOP = SETUP + """"$adb" emu kill >/dev/null 2>&1
for i in $(seq 1 10); do pgrep -f -- "-avd {avd}( |$)" >/dev/null || break; sleep 1; done
pkill -KILL -f -- "-avd {avd}( |$)" 2>/dev/null
"$adb" kill-server >/dev/null 2>&1
pkill -f -- "/adbfwd.py" 2>/dev/null
echo stopped=1
"""


def fill(text: str, **values) -> str:
    """{name} -> value (not str.format: the scripts hold the shell's own braces)."""
    for k, v in values.items():
        text = text.replace("{" + k + "}", str(v))
    return text


def start_script(minutes: float) -> str:
    return fill(START, avd=AVD, image=IMAGE, device=DEVICE, log=LOG, seconds=max(60, int(minutes * 60)))


def stop_script() -> str:
    return fill(STOP, avd=AVD)


def start(cfg: dict | None, minutes: float) -> dict:
    """Start the adb server and the emulator in Ubuntu, outside any sandbox, without waiting for the
    boot. It ends by itself after `minutes`. {"ok": bool, "why": the reason it didn't start, "created":
    the AVD was made now}."""
    try:
        p = wsl.wsl_bash(start_script(minutes), cfg, timeout=180)
        found = wsl.parse_check(p.stdout.decode("utf-8", "replace"))
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"ok": False, "why": f"Ubuntu didn't answer: {e}", "created": False}
    ok = found.get("started") == "1"
    return {"ok": ok, "why": "" if ok else (found.get("error") or "no answer from Ubuntu").strip(),
            "created": found.get("created") == "1"}


def stop(cfg: dict | None) -> bool:
    """Stop the emulator, adb's server and any forwarder. True if Ubuntu said so."""
    try:
        p = wsl.wsl_bash(stop_script(), cfg, timeout=90)
        return "stopped=1" in p.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired):
        return False


@contextmanager
def running(cfg: dict | None, wanted: bool, minutes: float):
    """The emulator for the length of a run: started first if wanted, always stopped after, also when
    the run raises. Yields start()'s answer, or None if not wanted."""
    if not wanted:
        yield None
        return
    state = start(cfg, minutes)
    try:
        yield state
    finally:
        stop(cfg)
