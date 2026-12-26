"""The Android emulator for the runs that try an Android app (G6 brief, step 41; SPEC 5.3). Port of v1's `emulator.py`
(checks\\FINDINGS.md test 12).

The emulator needs /dev/kvm, which the sandbox doesn't pass through, so it and its adb server start in Ubuntu outside the
sandbox, just before a run that wants them, and both are stopped after it, also when the run fails (`running`). The run
reaches adb through the forwarder `flows\\form.py` gives it. `start` doesn't wait for the boot (about 30 s): the step builds
first, and its `emulator-ready` waits when it gets there. The emulator runs under `timeout`, so it ends by itself even if
it is never stopped. The AVD "thinkerer" (a Pixel 7 with the Android 15 x86_64 image `runner\\tools\\setup_builds.sh`
installs) is made once, in the Ubuntu user's own ~/.android, and kept.

Nothing here is called by the tests for real: `bash` is a parameter, replaced by a fake.
"""
from __future__ import annotations

import contextlib
import logging
import subprocess
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from . import wsl

Bash = Callable[..., "subprocess.CompletedProcess[bytes]"]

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


def _fill(text: str, **values: object) -> str:
    """{name} -> value (not str.format: the scripts hold the shell's own braces)."""
    for name, value in values.items():
        text = text.replace("{" + name + "}", str(value))
    return text


def start_script(minutes: float) -> str:
    """The script that starts adb's server and the emulator, which ends by itself after `minutes` (at least one)."""
    return _fill(START, avd=AVD, image=IMAGE, device=DEVICE, log=LOG, seconds=max(60, int(minutes * 60)))


def stop_script() -> str:
    """The script that stops the emulator, adb's server and any forwarder."""
    return _fill(STOP, avd=AVD)


@dataclass(frozen=True)
class Started:
    ok: bool
    why: str = ""                   # why it didn't start
    created: bool = False           # the AVD was made now


def start(cfg: Mapping[str, Any], minutes: float, *, bash: Bash = wsl.bash) -> Started:
    """Start the adb server and the emulator in Ubuntu, outside any sandbox, without waiting for the boot. Never raises
    for an Ubuntu that doesn't answer."""
    try:
        done = bash(start_script(minutes), cfg, timeout=180)
    except (OSError, subprocess.SubprocessError) as err:
        return Started(False, f"Ubuntu didn't answer: {err}")
    found = wsl.parse_check(done.stdout.decode("utf-8", "replace"))
    ok = found.get("started") == "1"
    return Started(ok, "" if ok else (found.get("error") or "no answer from Ubuntu").strip(), found.get("created") == "1")


def stop(cfg: Mapping[str, Any], *, bash: Bash = wsl.bash) -> bool:
    """Stop the emulator, adb's server and any forwarder. True if Ubuntu said so."""
    try:
        done = bash(stop_script(), cfg, timeout=90)
    except (OSError, subprocess.SubprocessError):
        return False
    return "stopped=1" in done.stdout.decode("utf-8", "replace")


@contextlib.contextmanager
def running(cfg: Mapping[str, Any], wanted: bool, minutes: float, *, bash: Bash = wsl.bash) -> Iterator[Started | None]:
    """The emulator for the length of a run: started first if wanted, always stopped after, also when the run raises.
    Yields `start`'s answer, or None if not wanted."""
    if not wanted:
        yield None
        return
    state = start(cfg, minutes, bash=bash)
    try:
        yield state
    finally:
        if not stop(cfg, bash=bash):
            logging.getLogger("thinkerer").warning("the Android emulator may still be running; it ends by itself")
