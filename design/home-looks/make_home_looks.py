"""Home's looks (runner\\homelooks.py) on made-up sample data: a throwaway copy of the app on another port,
reading a temporary folder, never your ideas or state. With --shots it takes pictures of each look with
headless Edge and stops; without, it serves until Ctrl+C so you can click around.

    python design\\home-looks\\make_home_looks.py                 serve at http://127.0.0.1:8719/
    python design\\home-looks\\make_home_looks.py --shots         pictures of each look, night and day, and a phone
    options: --port N, --paused, --running, --empty, --look loop|tonight, --day, --night 23:00-08:00 (night
    hours, to see Tonight's sky at another part of the day; the pictures then get a "-night-HHMM" tag)
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "runner"))

import homelooks  # noqa: E402
import shots  # noqa: E402
import webui  # noqa: E402

H = 3600


def proposal(root: Path, name: str, title: str, status: str, line: str) -> None:
    (root / "ideas" / "proposals" / f"{name}.md").write_text(
        f'# {title}\nStatus: {status}\nOrigin: test\nInbox line: "{line}"\nPriority:\nCost estimate: about 2 windows\n\n'
        "## Your notes\n\n## What it is\nA sample.\n\n## Plan\n1. Step one\n", encoding="utf-8")


def item(root: Path, slug: str, progress: str) -> None:
    d = root / "lab" / slug
    d.mkdir(parents=True)
    (d / "item.json").write_text(json.dumps({"slug": slug, "proposal": f"{slug}.md", "kind": "app"}), encoding="utf-8")
    (d / "PROGRESS.md").write_text(progress, encoding="utf-8")
    (d / "PLAN.md").write_text("# Plan\n\n## Step 03: c\n", encoding="utf-8")


def sample(root: Path, flags: list[str]) -> webui.Site:
    """A project folder with a few made-up ideas, builds and runs, and a usage reading around now."""
    now, empty = time.time(), "--empty" in flags
    shutil.copy(ROOT / "config.toml", root / "config.toml")
    for d in ("ideas/proposals", "state", "logs"):
        (root / d).mkdir(parents=True, exist_ok=True)
    (root / "ideas" / "inbox.md").write_text(
        "# Inbox\n\n## Your ideas\n\n" + ("" if empty else "- A watering reminder for the balcony plants\n")
        + "\n## Gemini's suggestions\n", encoding="utf-8")
    if not empty:
        proposal(root, "sky-notes", "Sky Notes: a night sky journal for the phone", "PROPOSED", "sky journal")
        for slug, title in (("tide-clock", "Tide Clock: tides for the nearest beach on an e-ink screen"),
                            ("bird-song", "Bird Song Finder: names the bird you hear"),
                            ("metronome", "Pocket Metronome: a metronome that listens")):
            proposal(root, slug, title, "APPROVED", slug)
        item(root, "tide-clock", "# Progress\nState: ACTIVE\n## Steps\n- [x] 01 Tide tables done 2026-12-12\n"
             "- [x] 02 Screen layout done 2026-12-13\n- [ ] 03 Sleep and wake (about 6% of a window)\n- [ ] 04 Battery\n")
        item(root, "bird-song", "# Progress\nState: BLOCKED\n## Steps\n- [x] 01 Recorder done 2026-12-12\n"
             "- [ ] 02 Matching (about 7% of a window)\n\n## Needs from you\n"
             "- after step 01: Which region's birds should it know first?\n")
        item(root, "metronome", "# Progress\nState: DONE\n## Steps\n- [x] 01 Beat done 2026-12-10\n")
        runs = [{"kind": kind, "title": title, "ok": ok, "started": now - ago * H, "ended": now - ago * H + dur * 60,
                 "usage_before": 30, "usage_after": 33}
                for ago, dur, kind, title, ok in (
                    (26, 15, "propose", "Sky Notes: a night sky journal", True),
                    (5.2, 25, "execute", "Tide Clock: tides on e-ink: step 02", True),
                    (4.6, 10, "execute", "Bird Song Finder: names the bird: step 01", True),
                    (3.9, 7, "audit", "piano-practice: audio", False),
                    (1.2, 2, "probe", "usage probe", True))]
        (root / "state" / "runs.json").write_text(json.dumps(runs), encoding="utf-8")
    (root / "state" / "usage.json").write_text(json.dumps({
        "five_hour": {"util": 46.0, "resets_at": now + 95 * 60},
        "seven_day": {"util": 41.0, "resets_at": now + 3.2 * 86400}, "at": now - 300, "source": "test"}),
        encoding="utf-8")
    settings = night_of(flags)
    if "--look" in flags:
        settings["home_look"] = flags[flags.index("--look") + 1]
    if "--day" in flags:
        settings["appearance"] = "day"
    (root / "state" / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    if "--paused" in flags:
        (root / "PAUSE").write_text("", encoding="utf-8")
    if "--running" in flags:                         # "a run": this process, so it counts as alive
        (root / "state" / "lock.json").write_text(json.dumps({
            "started": now - 420, "pid": os.getpid(), "task": "Tide Clock: tides on e-ink: step 03"}), encoding="utf-8")
    problems = ([] if empty else ["The audit of **piano-practice** failed twice; its log says why."])
    return webui.Site(root, problems=lambda st, runs: problems, activity=lambda: None, launch=lambda args: None)


def night_of(flags: list[str]) -> dict:
    """--night 03:00-15:00 as the settings' night hours, or nothing (the app's own default)."""
    if "--night" not in flags:
        return {}
    start, end = flags[flags.index("--night") + 1].split("-")
    return {"night_start": start, "night_end": end}


def take(url: str, out: Path, w: int, h: int) -> None:
    browser = shots.find_browser()
    if not browser:
        sys.exit("No Edge or Chrome found for pictures.")
    with tempfile.TemporaryDirectory(prefix="home-look-", ignore_cleanup_errors=True) as tmp:
        cmd = [str(browser), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
               "--no-default-browser-check", "--disable-extensions", "--disable-sync", "--mute-audio",
               "--no-proxy-server", f"--user-data-dir={tmp}", f"--window-size={w},{h}",
               "--virtual-time-budget=5000", f"--screenshot={out}", url]
        subprocess.run(cmd, capture_output=True, timeout=90)
    print(out.name, "ok" if out.exists() else "MISSING")


def main() -> None:
    flags = sys.argv[1:]
    port = int(flags[flags.index("--port") + 1]) if "--port" in flags else 8719
    with tempfile.TemporaryDirectory(prefix="home-demo-", ignore_cleanup_errors=True) as tmp:
        site = sample(Path(tmp), flags)
        server = webui.Server(site, port)
        url = f"http://127.0.0.1:{port}/"
        if "--shots" not in flags:
            print(f"Home's looks on sample data at {url} (Ctrl+C stops it)")
            try:
                server.serve_forever(poll_interval=0.2)
            except KeyboardInterrupt:
                pass
            finally:
                server.server_close()
            return
        tag = "".join("-" + f[2:] for f in flags if f in ("--paused", "--running", "--empty"))
        night = night_of(flags)                      # another night: every picture, tagged with it
        hours = "-night-" + night["night_start"].replace(":", "") if night else ""
        threads = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        threads.start()
        try:
            for theme in ("night", "day") if not tag else ("night",):
                for look in homelooks.LOOKS:
                    webui.write_json(site.state_dir / "settings.json", {**night, "home_look": look, "appearance": theme})
                    take(url, HERE / f"{look}-{theme}{tag}{hours}.png", 1440, 1000)
            for look in homelooks.LOOKS if not tag else ():
                webui.write_json(site.state_dir / "settings.json", {**night, "home_look": look, "appearance": "night"})
                take(url, HERE / f"{look}-phone{hours}.png", 500, 1100)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    main()
