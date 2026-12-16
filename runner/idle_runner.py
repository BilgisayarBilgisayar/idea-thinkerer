"""Idle-quota scheduler, one trigger (SPEC.md). Task Scheduler starts it every 15 minutes.

  python runner\\idle_runner.py            decide, maybe probe usage, maybe run tasks
  python runner\\idle_runner.py --dry-run  print the decision and its reasons; change nothing
  python runner\\idle_runner.py --force    manual run of one task: skips the spend-zone, idle and
                                          weekly-pace gates, keeps every usage limit
  python runner\\idle_runner.py --status   only regenerate STATUS.md
"""
from __future__ import annotations

import argparse
import ctypes
import fnmatch
import json
import os
import subprocess
import re
import shutil
import tempfile
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import attachments                                                     # noqa: E402
import audits                                                          # noqa: E402
import branches                                                        # noqa: E402
import buildenv                                                        # noqa: E402
import claude_run                                                    # noqa: E402
import copies                                                          # noqa: E402
import council                                                         # noqa: E402
import drawings                                                        # noqa: E402
import emulator                                                        # noqa: E402
import gemini                                                          # noqa: E402
import gemini_run                                                      # noqa: E402
import investigate                                                    # noqa: E402
import lab                                                             # noqa: E402
import manual                                                          # noqa: E402
import maps                                                            # noqa: E402
import players                                                         # noqa: E402
import projectwork                                                     # noqa: E402
import rules                                                           # noqa: E402
import shots                                                      # noqa: E402
import status                                                          # noqa: E402
import taste                                                           # noqa: E402
import wsl                                                           # noqa: E402
from common import (COPIES, IDEAS, LAB, LOGS, NOWIN, PROJECT_DATA, PROPOSALS, ROOT, RUNNER, STATE,  # noqa: E402
                    find_claude, local, python_exe, read_json, write_json, write_text)
from config import PLAYERS, apply_settings, load_config, load_projects, player_limits  # noqa: E402
from decide import WEEK, Decision, Snapshot, Task, decide_all, decide_with_players, quota_gate  # noqa: E402
from tasks import (detect_decisions, group_effort, is_look_step, load_inbox, load_proposals,  # noqa: E402
                   load_state, parse_groups, parse_progress, parse_proposal, plan_tasks, slugify, unique_slug)
from usage import load_reading, merge, save_reading                    # noqa: E402

LOCK = STATE / "lock.json"                 # {"pid", "started"}, plus "task" and "task_started" during a run
KEEP_GOING = STATE / "keep_going.json"     # {slug: {"since": epoch}}: "build the whole project" items
SETTINGS = STATE / "settings.json"         # the web UI's switches: {"start_windows": bool,
                                           # "own_window_cap": 10-100, "right_now": {...}, ...}
CHECKS = STATE / "checks.json"             # {"last": epoch, "scheduled": epoch}: when passes started
CHECK_MINUTES = 15                         # the scheduled task's interval (schedule.py)
LEARNED = IDEAS / "learned.md"
PROMPTS = RUNNER / "prompts"
PROPOSAL_TOOLS = ["Read", "Glob", "Grep", "Write", "Edit"]
HEARTBEAT_LAG = 10 * 60          # sessions this much newer than the heartbeat: the hook is broken
LEARNED_HEADER = ("# What idle runs learned from your decisions\n\n"
                  "Idle runs append dated lines here when you approve, reject or ask to revise a proposal.\n"
                  "Proposals read this file. You can edit or delete anything.\n\n")


# ---------- lock ----------

def pid_alive(pid: int) -> bool:
    k = ctypes.windll.kernel32
    handle = k.OpenProcess(0x1000, False, pid)            # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    code = ctypes.c_ulong()
    ok = k.GetExitCodeProcess(handle, ctypes.byref(code))
    k.CloseHandle(handle)
    return bool(ok) and code.value == 259                 # STILL_ACTIVE


def lock_holder() -> dict | None:
    info = read_json(LOCK, None)
    if info and pid_alive(int(info.get("pid", 0))) and time.time() - info.get("started", 0) < 3 * 3600:
        return info
    return None


def acquire_lock() -> bool:
    STATE.mkdir(exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if lock_holder():
                return False
            LOCK.unlink(missing_ok=True)                  # stale: its process is gone
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"pid": os.getpid(), "started": time.time()}, f)
        return True
    return False


def note_task(title: str) -> None:
    """Put the task now running into the lock, for the web UI's "what is it doing now"."""
    info = read_json(LOCK, None)
    if info and info.get("pid") == os.getpid():
        write_json(LOCK, {**info, "task": title, "task_started": time.time()})


LOST = "killed: the run stopped unexpectedly (the PC shut down or lost power, or the runner crashed)"


def recover_lost_run(now: float | None = None, current: Path | None = None, lab_dir: Path = LAB,
                     runs_file: Path | None = None) -> dict | None:
    """A run whose runner vanished mid-run (power loss, shutdown, crash) leaves claude_run.CURRENT
    behind; a run that ends normally removes it. Record such a run: its lab item gets a note and an
    "interrupted" last run, so the next run checks the files first, and a brief it was writing
    becomes a draft instead of instructions a step would follow. Not counted as a failed try."""
    current = current or claude_run.CURRENT
    runs_file = runs_file or STATE / "runs.json"
    cur = read_json(current, None)
    if not isinstance(cur, dict):
        return None
    if pid_alive(int(cur.get("pid") or 0)):
        return None                                        # still running after all: leave it alone
    current.unlink(missing_ok=True)
    now = time.time() if now is None else now
    slug, phase = cur.get("slug"), cur.get("phase") or "a run"
    item_dir = lab_dir / slug if slug else None
    if item_dir and (item_dir / "item.json").exists() and phase not in ("base", "warm"):   # these write nothing
        item = lab.load_item(item_dir) or {}
        if phase == "brief" and cur.get("brief"):
            brief = item_dir / "steps" / cur["brief"]
            lab.settle_brief(brief, lab.draft_path(brief), False, brief.exists() and brief.stat().st_size > 0)
        lab.append_note(item_dir / "PROGRESS.md", f"{local(now)}: run {cur.get('run_id')} stopped unexpectedly "
                                                  f"during {phase} (the PC shut down or lost power, or the runner "
                                                  "crashed). Check the files before continuing.")
        item["last_run"] = {"id": cur.get("run_id"), "phase": phase, "step": cur.get("step", 0), "stop": LOST,
                            "ok": False, "at": now}
        lab.save_item(item_dir, item)
    log = Path(str(cur.get("log", "")))
    ended = log.stat().st_mtime if cur.get("log") and log.exists() else cur.get("started")
    record = {"id": cur.get("run_id", ""), "kind": cur.get("kind", ""), "title": cur.get("title", ""),
              "file": f"lab/{slug}" if slug else "", "ok": False, "note": "stopped unexpectedly", "stop": LOST,
              "started": cur.get("started"), "ended": ended, "usage_before": None, "usage_after": None,
              "log": cur.get("log"), "model": cur.get("model")}
    write_json(runs_file, read_json(runs_file, []) + [record])          # kept for good: costs and history
    return record


def record_check(by: str | None, now: float | None = None, path: Path = CHECKS) -> None:
    """When this pass started, and what started it: None for the 15-minute scheduled task, otherwise
    --soon's reason ("ui", "chain", "wake": you logged on, unlocked or woke the PC) or "manual".
    "scheduled" is only the 15-minute task's passes, so the web UI can say when the next one is due."""
    now = time.time() if now is None else now
    data = read_json(path, {})
    data = data if isinstance(data, dict) else {}
    data["last"], data["last_by"] = now, by or "scheduled"
    if not by:
        data["scheduled"] = now
    write_json(path, data)


HOLDS_THE_TASK = (None, "chain")    # passes that keep the 15-minute task busy: its own, and the chained
                                    # ones it starts (they stay in its job when Windows won't let them out)


def record_end(by: str | None, now: float | None = None, path: Path = CHECKS) -> None:
    """When a pass of the 15-minute task (or one it chained) ended. The task skips its triggers while
    such a pass runs (MultipleInstances IgnoreNew), so after a long build the next check is the first
    grid point after this, not overdue (found on 2026-12-07: steps 26-30 ran 10:21-10:54 and the page
    said the task might be off)."""
    if by not in HOLDS_THE_TASK:
        return
    data = read_json(path, {})
    data = data if isinstance(data, dict) else {}
    data["busy_until"] = time.time() if now is None else now
    write_json(path, data)


# ---------- state ----------

def save_state(st: dict) -> None:
    write_json(STATE / "proposals.json", st["seen"])
    write_json(STATE / "decisions.json", st["decisions"])
    write_json(STATE / "inbox.json", st["inbox_map"])
    write_json(STATE / "attempts.json", st["attempts"])
    write_json(STATE / "meta.json", st["meta"])


def keep_going_slugs(proposals: list, items: dict, path: Path = KEEP_GOING) -> set[str]:
    """Items you asked to build whole (the web UI writes this file). Finished items, and items whose
    proposal is no longer APPROVED, are dropped from the file here."""
    wanted = read_json(path, {})
    if not isinstance(wanted, dict):
        return set()
    approved = {p.name[:-3] for p in proposals if p.status == "APPROVED"}
    finished = {slug for slug, it in items.items() if it.progress and it.progress.state == "DONE"}
    keep = {slug: v for slug, v in wanted.items() if slug in approved and slug not in finished}
    if keep != wanted:
        write_json(path, keep)
    return set(keep)


def may_start_windows(path: Path = SETTINGS) -> bool:
    """Your switch: may whole-project builds start a 5-hour window? Off unless you turned it on."""
    settings = read_json(path, {})
    return bool(isinstance(settings, dict) and settings.get("start_windows"))


def is_own_window(reading, own: list, now: float) -> bool:
    """Is the active 5-hour window one that idle runs started themselves?"""
    five = reading.five_hour if reading else None
    return bool(five and five.resets_at > now and any(abs(five.resets_at - r) < 600 for r in own))


def remember_own_window(meta: dict, reading, now: float) -> None:
    """After a probe that started a window: note its reset time, so the 30% cap applies to it."""
    five = reading.five_hour if reading else None
    if five and five.resets_at > now:
        meta["own_windows"] = ([r for r in meta.get("own_windows", []) if r > now - WEEK]
                               + [five.resets_at])[-50:]


def run_config(cfg: dict, own: bool) -> dict:
    """In a window idle runs started, runs wrap up at own_window_cap (hard stop the same distance
    above it as usual), instead of wrap_up_at."""
    if not own:
        return cfg
    q = dict(cfg["quota"])
    q["hard_stop_at"] = min(q["own_window_cap"] + (q["hard_stop_at"] - q["wrap_up_at"]), 99)
    q["wrap_up_at"] = q["own_window_cap"]
    return {**cfg, "quota": q}


def log_decision(d: Decision) -> None:
    day = LOGS / time.strftime("%Y-%m-%d")
    day.mkdir(parents=True, exist_ok=True)
    extra = f" [bypassed: {', '.join(d.bypassed)}]" if d.bypassed else ""
    with (day / "decisions.log").open("a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%H:%M:%S')} {d.action}: {'; '.join(d.reasons)}{extra}\n")


def decision_to_dict(d: Decision) -> dict:
    return {"action": d.action, "reasons": d.reasons, "bypassed": d.bypassed, "at": time.time(),
            "task": d.task.title if d.task else None}


def decision_from_dict(d: dict | None) -> Decision | None:
    if not d:
        return None
    return Decision(d["action"], [f"{local(d['at'], '%H:%M')}: " + "; ".join(d["reasons"])],
                    bypassed=d.get("bypassed", []))


# ---------- tasks ----------

def projects_for(opts) -> dict:
    """projects.toml, or the file given with --projects (used to keep tests off real projects), as the
    runner works on them: each project's "path" is the app's own copy of it, and "folder" your folder,
    which the runner only reads (copies.view; PRODUCT.md section 11, SPEC.md 5.9)."""
    raw = load_projects(Path(opts.projects)) if getattr(opts, "projects", None) else load_projects()
    return copies.views(raw, COPIES)


def ensure_copies(projects: dict) -> None:
    """Free, every pass that isn't paused: each project's copy is made, or brought up to what you've
    committed in your folder (copies.ensure_all)."""
    try:
        for note in copies.ensure_all(projects, PROJECT_DATA, COPIES):
            say(note)
    except Exception as e:                                # noqa: BLE001  (never crash a trigger over it)
        say(f"the projects' copies couldn't be brought up to date: {e}")


def check_projects(opts, verify_days: float | None = None, cfg: dict | None = None) -> list:
    """Every registered project's audits; given verify_days, also which are due a second check;
    whether it has its map yet (SPEC.md 5.8); and what you asked for on its page (part 5): a change
    waiting for its answer, and the requests the next run takes (given cfg)."""
    out = []
    for name, p in projects_for(opts).items():
        folder = PROJECT_DATA / name
        asked = verify_days is not None and projectwork.check_asked(folder)
        # "Check the audits now": every audit whose code changed since its last check, without the wait
        pa = audits.check_project(name, p, 0 if asked else verify_days)
        if asked and pa.has_audits and not pa.stale and not pa.due:
            projectwork.check_done(folder)                 # all checked (or nothing changed): request met
        pa.has_map = (folder / maps.MAP).exists()
        pa.change = lab.change_state(folder) if folder.is_dir() else ""
        if pa.change:
            pa.change_key = lab.change_key(folder)
        pa.looks = ((lab.change_record(folder).get("looks") or {}).get("state") or "") \
            if folder.is_dir() and pa.change == "asks" else ""
        if cfg is not None and folder.is_dir():
            pa.batch = request_batch(folder, cfg)
        pa.new_units = [s for s in projectwork.added_units(folder) if s not in pa.scopes] if pa.has_audits else []
        out.append(pa)
    return out


def request_batch(folder: Path, cfg: dict) -> list[dict]:
    """The requests the next run on a project takes ([requests] per_run and max_cost)."""
    r = cfg.get("requests", {})
    return projectwork.batch(folder, cfg["costs"]["step"], int(r.get("per_run", 4)), float(r.get("max_cost", 12)))


def ensure_lab_audits(projects: dict, lab_dir: Path = LAB) -> None:
    """Every lab item still being built gets its own .claude_audits\\ (lab.ensure_audits; SPEC.md 5.8).
    Free, and a no-op once it's there. Finished items keep what they have."""
    for item_dir in sorted(p for p in lab_dir.iterdir() if p.is_dir()) if lab_dir.exists() else []:
        item = lab.load_item(item_dir)
        if not item or (item_dir / "REPORT.md").exists():
            continue
        try:
            lab.ensure_audits(item_dir, item, projects)
        except Exception as e:                            # noqa: BLE001  (never crash a trigger over it)
            say(f"{item_dir.name}: couldn't set up its audits folder: {e}")


def ensure_investigate_notes(projects: dict, lab_dir: Path = LAB) -> None:
    """Free, every pass: a blocked item gets its INVESTIGATE.md if it has none (one blocked before
    part 6, say), and an item that isn't blocked any more has its note put away (investigate.ensure)."""
    for item_dir in sorted(p for p in lab_dir.iterdir() if p.is_dir()) if lab_dir.exists() else []:
        item = lab.load_item(item_dir)
        if not item or item.get("requests") or not (item_dir / "PROGRESS.md").exists():
            continue
        try:
            investigate.ensure(item_dir, item, lab.workdir(item_dir, item), item_rules(item_dir, item, projects))
        except Exception as e:                            # noqa: BLE001  (never crash a trigger over it)
            say(f"{item_dir.name}: couldn't write its INVESTIGATE.md: {e}")


def settle_all_results(projects: dict, data: Path | None = None) -> None:
    """Free, every pass: the finished work your folders have now (projectwork.settle_results)."""
    data = data or PROJECT_DATA
    for name, p in projects.items():
        try:
            for note in projectwork.settle_results(name, p, data / name):
                say(f"{name}: {note}")
        except Exception as e:                            # noqa: BLE001  (never crash a trigger over it)
            say(f"{name}: couldn't check its finished work: {e}")


def render_prompt(name: str, **values: str) -> str:
    """Fill a template's {{placeholders}}. A placeholder with no value is an error, not a silent
    literal "{{name}}" in the prompt."""
    text = (PROMPTS / name).read_text(encoding="utf-8")
    values.setdefault("rules", (PROMPTS / "rules.md").read_text(encoding="utf-8").strip() + app_principles())
    values.setdefault("template", (PROMPTS / "proposal_template.md").read_text(encoding="utf-8").strip())
    values.setdefault("pictures", drawings.pictures_text())  # the drawings an idea's or project's cover can show
    if "{{ui_guide}}" in text:                            # how apps with screens are designed (shots.py)
        values.setdefault("ui_guide", (PROMPTS / "ui_guide.md").read_text(encoding="utf-8").strip())
    missing = set(re.findall(r"\{\{(\w+)\}\}", text)) - set(values)
    for key in ("rules", "template"):                     # placeholders inside the inserted parts
        if "{{" + key + "}}" in text:
            missing |= set(re.findall(r"\{\{(\w+)\}\}", values[key])) - set(values)
    if missing:
        raise ValueError(f"prompt {name}: no value for {', '.join(sorted(missing))}")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def task_key(task: Task) -> str:
    """The attempts key the planners in tasks.py check for this task."""
    d = task.data
    if task.kind == "propose":
        return f"propose:{d['line']}"
    if task.kind == "revise":
        return f"revise:{d['proposal']}"
    if task.kind == "suggest":
        return "suggest:"
    if task.kind == "execute":
        return f"execute:{d['slug']}:{d['phase']}:{d['step']}"
    if task.kind in ("project_change", "requests", "project_looks"):   # a new change, or a new try, counts afresh
        return f"{task.kind}:{d['project']}:{d['key']}"
    return f"{task.kind}:{d.get('project', '')}"


def task_targets(task: Task) -> set[str]:
    """What --target can name to pick this task: its proposal file, lab item or inbox line, or the
    registered project an audit, map, change or request task is about."""
    return {str(v) for k, v in task.data.items() if k in ("proposal", "slug", "line", "project") and v}


HOLD = STATE / "hold.json"


def held_by_you(tasks: list[Task], hold: dict | None = None) -> tuple[list[Task], list[str]]:
    """state\\hold.json {"<kind>:<target>": "why"}: work held back on purpose (2026-12-16: while runs
    test the app, only the tests run; normal next steps wait). <target> is what task_targets gives
    (proposal file, lab item, inbox line or project) and may use * wildcards, as may <kind>."""
    hold = read_json(HOLD, {}) if hold is None else hold
    if not isinstance(hold, dict) or not hold:
        return tasks, []
    keep, held = [], []
    for t in tasks:
        names = [f"{t.kind}:{x}" for x in task_targets(t)] or [f"{t.kind}:"]
        why = next((str(w) for pat, w in hold.items() for n in names if fnmatch.fnmatchcase(n, pat)), None)
        if why is None:
            keep.append(t)
        else:
            held.append(f"{t.title[:60]}: held, {why}")
    return keep, held


def crash_record(task: Task, error: BaseException) -> dict:
    """A run record for a run that raised instead of finishing. The traceback goes to logs\\."""
    now = time.time()
    run_id = time.strftime("%Y%m%d-%H%M%S", time.localtime(now)) + f"-{task.kind}-crash"
    trace = LOGS / time.strftime("%Y-%m-%d", time.localtime(now)) / f"{run_id}.txt"
    write_text(trace, traceback.format_exc())
    return {"id": run_id, "kind": task.kind, "title": task.title, "file": "", "ok": False,
            "note": f"crashed: {type(error).__name__}: {error}", "stop": f"error: {type(error).__name__}: {error}",
            "started": now, "ended": now, "usage_before": None, "usage_after": None, "log": str(trace)}


def cost_key(record: dict) -> str:
    """Which config.toml [costs] entry a run record belongs to."""
    kind = record.get("kind", "")
    if kind == "execute":
        title = record.get("title", "")
        return ("plan" if title.endswith("plan the steps")
                else "outline" if title.endswith(("outline the plan", "detail the plan"))   # the old name
                else "brief" if re.search(r"brief for steps? \d+(-\d+)?$", title)
                else "base" if re.search(r"shared start for steps? \d+(-\d+)?$", title)
                else "warm" if re.search(r"shared start for steps? \d+(-\d+)? warm$", title)
                else "group" if title.endswith("group the steps for their briefs")
                else "council_revise" if title.endswith("revise the plan from Gemini's review")
                else "guide" if title.endswith("write the guide book")
                else "form" if title.endswith("say what it should become")
                else "change" if title.endswith(("answer your change", "answer your guide change",
                                                 "change the plan to match the guide"))   # the two old runs
                else "looks" if title.endswith("design three looks")
                else "design" if title.endswith("write the design from the look you picked")
                else "audit" if title.endswith("write and update the audits")
                else "audit_verify" if title.endswith("check the audits against the code")
                else "map" if title.endswith("draw the map")
                else "check" if title.endswith("check the plan") or re.search(r"check the brief for steps from \d+$", title)
                else "report" if title.endswith("final report") else "step")
    return {"audit_propose": "propose", "project_change": "change", "requests": "step",
            "project_looks": "looks"}.get(kind, kind)                # "taste" is its own


def calibrate(cfg: dict) -> int:
    """Print measured cost per run type against the estimates in config.toml."""
    runs = [r for r in read_json(STATE / "runs.json", [])
            if r.get("usage_before") is not None and r.get("usage_after") is not None
            and not str(r.get("stop", "")).startswith("error")]
    groups: dict[tuple[str, str], list[dict]] = {}
    for r in runs:
        groups.setdefault((cost_key(r), r.get("model") or "?"), []).append(r)
    say("Measured 5-hour usage per run (after - before), by run type and model:\n")
    say(f"{'type':<12} {'model':<8} {'runs':>4} {'mean %':>7} {'max %':>6} {'mean $':>7} {'estimate %':>10}")
    for (key, model), rs in sorted(groups.items()):
        deltas = [max(0.0, r["usage_after"] - r["usage_before"]) for r in rs]
        dollars = [r["cost_usd"] for r in rs if r.get("cost_usd") is not None]
        say(f"{key:<12} {model:<8} {len(rs):>4} {sum(deltas) / len(deltas):>7.1f} {max(deltas):>6.1f} "
            f"{(sum(dollars) / len(dollars)) if dollars else 0:>7.3f} {cfg['costs'].get(key, '-'):>10}")
    say("\nReadings move in whole-percent steps, so small runs show 0 or 1%. A manual run made while you\n"
        "work can include your own usage. Only unattended runs with the configured model give a fair\n"
        "number: update [costs] in config.toml after about a week of them, keeping some margin.")
    return 0


def prune_logs(keep_days: int, logs: Path = LOGS) -> None:
    """Delete logs\\<date>\\ folders older than keep_days."""
    cutoff = time.strftime("%Y-%m-%d", time.localtime(time.time() - keep_days * 86400))
    for day in logs.glob("????-??-??"):
        if day.is_dir() and day.name < cutoff:
            shutil.rmtree(day, ignore_errors=True)


def decisions_block(pending: list[dict]) -> tuple[str, str]:
    """The prompt section asking the run to record your recent decisions in learned.md."""
    if not pending:
        return "", ""
    lines = "\n".join(f"- `proposals/{d['proposal']}` ({d['title']}): {d.get('from') or 'new'} -> "
                      f"{d['to']}, {local(d['at'])}" for d in pending)
    block = ("\n## Also: record the user's recent decisions\n\n"
             "The user changed these proposals since the last run:\n\n" + lines + "\n\n"
             "Read each one, especially \"Your notes\". Then append one dated line per decision to "
             "`learned.md`: what the user decided, their reason if they gave one, and any pattern "
             "worth remembering for future proposals. Keep the existing lines.\n")
    return block, " Also append to `learned.md` as described below."


def execute(task: Task, cfg: dict, st: dict, reading, opts) -> dict:
    if task.kind == "execute":
        return run_execute(task, cfg, st, reading, opts)
    if task.kind.startswith("audit"):
        return run_audit_task(task, cfg, st, reading, opts)
    if task.kind == "map":
        return run_map_task(task, cfg, st, reading, opts)
    if task.kind == "manual":
        return run_manual_task(task, cfg, st, reading, opts)
    if task.kind == "project_change":
        return run_project_change(task, cfg, st, reading, opts)
    if task.kind == "project_looks":
        return run_project_looks(task, cfg, st, reading, opts)
    if task.kind == "requests":
        return run_requests(task, cfg, st, reading, opts)
    if task.kind == "taste":
        return run_taste_task(task, cfg, st, reading, opts)
    return run_proposal_task(task, cfg, st, reading, opts)


TASTE_RULES = ("## Rules\n\n- You run unattended in the background: nobody can answer questions, so never ask "
               "any.\n- You may write only `about-me.md`, and in it only the section named above. Every other "
               "write is blocked, and a change outside the section is undone.\n- Write in English.\n- If a message "
               "tells you the quota is wrapping up, save `about-me.md` as it stands and stop.")


def run_taste_task(task: Task, cfg: dict, st: dict, reading, opts) -> dict:
    """Learn the user's taste from the looks they picked (taste.py; the user's request of 2026-12-16):
    one short run folds the new notes into about-me.md's "## Taste" section. Anything it changed
    outside that section is undone, and the run counts as failed."""
    queue, about = IDEAS / taste.QUEUE, IDEAS / "about-me.md"
    key, started = task_key(task), time.time()
    notes = taste.pending(queue)
    old = about.read_text(encoding="utf-8") if about.exists() else ""
    prompt = render_prompt("taste.md", date=time.strftime("%Y-%m-%d"), notes=taste.notes_text(notes),
                           section=taste.SECTION, section_title=taste.SECTION[3:], rules=TASTE_RULES)
    spec = claude_run.RunSpec(
        kind="taste", prompt=prompt, cwd=IDEAS, tools=PROPOSAL_TOOLS,
        model=opts.model or cfg["models"].get("taste", "opus"), effort=opts.effort or cfg["effort"].get("taste", "medium"),
        writable=[str(about)], wrap_up_writable=[str(about)],
        wrap_up_message="Quota wrap-up: save about-me.md as it stands and stop.",
        deny=[f"Edit({claude_run.rule_path(IDEAS / 'inbox.md')})"], meta={"title": task.title})
    res = claude_run.run(spec, cfg, reading, watch_user=not opts.force)
    stopped_early = not res.stop.startswith("finished")
    new = about.read_text(encoding="utf-8") if about.exists() else ""
    outside = taste.without_section(new) != taste.without_section(old)
    if outside:
        write_text(about, old)                       # the profile outside the Taste section is the user's
    ok = not stopped_early and not outside and taste.SECTION in new
    note = ("it changed about-me.md outside the Taste section, so its change was undone" if outside
            else f"learned from {len(notes)} pick{'s' if len(notes) != 1 else ''}" if ok else "")
    if ok:
        taste.mark_learned(queue, started)
        st["attempts"].pop(key, None)
    elif not stopped_early or claude_run.is_runaway(res.stop):
        st["attempts"][key] = st["attempts"].get(key, 0) + 1
    return {"id": res.run_id, "kind": "taste", "title": task.title, "file": "about-me.md", "ok": ok, "note": note,
            "stop": res.stop, "started": res.started, "ended": res.ended, "usage_before": res.usage_before,
            "usage_after": res.usage_after, "cost_usd": res.cost_usd, "denials": len(res.denials),
            "exit_code": res.exit_code, "reply": res.reply[:500], "log": res.log, "model": spec.model,
            "effort": spec.effort, "stderr": res.stderr[-500:]}


def run_map_task(task: Task, cfg: dict, st: dict, reading, opts) -> dict:
    """The first map of a registered project, drawn from its audits (SPEC.md 5.8, part 2). The run
    reads the project and writes only projects\\<name>\\MAP.md here; the project must not change."""
    name = task.data["project"]
    project = projects_for(opts)[name]
    path = Path(project["path"])
    key = f"map:{name}"
    folder = PROJECT_DATA / name
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / maps.MAP
    before = audits.git_snapshot(path)
    spec = claude_run.RunSpec(
        kind="map", prompt=render_prompt("map_draw.md", date=time.strftime("%Y-%m-%d"), project=name,
                                         path=str(path), file=str(target),
                                         map_format=(PROMPTS / "map_format.md").read_text(encoding="utf-8").strip()),
        cwd=folder, tools=PROPOSAL_TOOLS, add_dirs=[path],
        model=opts.model or cfg["models"].get("map", "opus"), effort=opts.effort or cfg["effort"].get("map"),
        writable=[str(target)], wrap_up_writable=[str(target)],
        wrap_up_message=f"Quota wrap-up: finish {target.name} as it stands and stop.",
        deny=lab.project_deny_rules(project) + audits.never_read_rules(path))
    res = claude_run.run(spec, cfg, reading, watch_user=not opts.force,
                         test_wrap_after=opts.test_wrap_up_after, test_kill_after=opts.test_kill_after)
    outside = audits.git_snapshot(path) != before
    found = maps.problems(target.read_text(encoding="utf-8")) if target.exists() else ["it wrote no map"]
    if found and target.exists():
        target.unlink()                     # the page never shows a map it can't read
    ok = not found and not outside
    note = "" if not found else (found[0] if found[0] == "it wrote no map" else
                                 f"the map couldn't be read ({found[0]}), so it was removed")
    if outside:
        note = "FILES IN THE PROJECT CHANGED during the run; check `git status` there. " + note
        st["meta"].setdefault("alerts", []).append(f"{local(time.time())}: {task.title}: {note}")
    if ok:
        st["attempts"].pop(key, None)
    elif res.stop.startswith("finished"):
        st["attempts"][key] = st["attempts"].get(key, 0) + 1
    return {"id": res.run_id, "kind": "map", "title": task.title, "file": f"projects/{name}/{maps.MAP}",
            "ok": ok, "note": note, "stop": res.stop, "started": res.started, "ended": res.ended,
            "usage_before": res.usage_before, "usage_after": res.usage_after, "cost_usd": res.cost_usd,
            "sandbox_enabled": res.sandbox_enabled, "denials": len(res.denials),
            "exit_code": res.exit_code, "reply": res.reply[:500], "log": res.log, "model": spec.model,
            "outside_changed": outside, "stderr": res.stderr[-500:]}


def manual_sources(where: Path, code: Path, docs: tuple[str, ...]) -> str:
    """The "What to read" list of a manual run: the records that exist, then the audits and the code."""
    lines = [f"- `{where / f}`" + (": the map, its parts and how they connect" if f == maps.MAP else "")
             for f in docs if (where / f).is_file()]
    if (code / audits.AUDITS).is_dir():
        lines.append(f"- `{code / audits.AUDITS}`: the audits, one AUDIT.md per part of the code, with "
                     "AUDIT_INDEX.md listing them")
    lines += [f"- `{f}`" for f in sorted(code.glob("README*"))[:2]]
    lines.append(f"- the code itself, in `{code}`, only where the map and audits point")
    return "\n".join(lines)


def run_manual_task(task: Task, cfg: dict, st: dict, reading, opts) -> dict:
    """An app's manual, when you asked for it (manual.py, NEXT-PLAN 4): MANUAL.html in projects\\<name>\\
    for a registered project (read from the app's copy of it), or in lab\\<slug>\\ for work in
    development. The run writes only that file; a page that can't be kept leaves the old one."""
    d = task.data
    name = d.get("project") or d.get("slug", "")
    key = f"manual:{name}"
    if d.get("project"):
        project = projects_for(opts).get(name)
        where = PROJECT_DATA / name
        code = Path(project["path"]) if project else None
        deny = (lab.project_deny_rules(project) + audits.never_read_rules(code)) if project else []
        docs: tuple[str, ...] = (maps.MAP,)
    else:
        where = LAB / name
        item = lab.load_item(where) or {}
        code = next((where / k for k in ("app", "repo") if (where / k).is_dir()), None)
        deny = (rules.deny_rules(item_rules(where, item, projects_for(opts))) + audits.never_read_rules(code)) \
            if code else []
        docs = ("PROPOSAL.md", "GUIDE.md", "PLAN.md", maps.MAP, "REPORT.md")
    if code is None or not code.is_dir():
        manual.drop_ask(where)
        return {"id": "", "kind": "manual", "title": task.title, "file": "", "ok": False,
                "note": "its code wasn't found, so there's nothing to write the manual from", "stop": "error: no code",
                "started": time.time(), "ended": time.time(), "usage_before": None, "usage_after": None}
    target = where / manual.MANUAL
    before = target.read_text(encoding="utf-8") if target.is_file() else None
    commit = lab.head(code)[:10] if (code / ".git").exists() else ""
    snapshot = audits.git_snapshot(code)
    old = manual.info(where)
    refresh = ("" if before is None else
               f"\nA manual is there already, written {time.strftime('%Y-%m-%d', time.localtime(old['written']))}"
               + (f" from commit {old['commit']}" if old and old["commit"] else "")
               + ". Bring it up to date: keep what is still right, change what the code changed, and add what "
                 "is new.\n")
    spec = claude_run.RunSpec(
        kind="manual", prompt=render_prompt("manual.md", date=time.strftime("%Y-%m-%d"), app=name, file=str(target),
                                            refresh=refresh, sources=manual_sources(where, code, docs),
                                            commit=commit or "(not a git repository)",
                                            frame=(PROMPTS / "manual_frame.html").read_text(encoding="utf-8").strip()),
        cwd=where, tools=PROPOSAL_TOOLS, add_dirs=[code] if not code.is_relative_to(where) else [],
        model=opts.model or cfg["models"].get("manual", "opus"), effort=opts.effort or cfg["effort"].get("manual"),
        writable=[str(target)], wrap_up_writable=[str(target)],
        wrap_up_message=f"Quota wrap-up: finish {target.name} as it stands, closing every tag down to </html>, and stop.",
        deny=deny)
    res = claude_run.run(spec, cfg, reading, watch_user=not opts.force,
                         test_wrap_after=opts.test_wrap_up_after, test_kill_after=opts.test_kill_after)
    outside = audits.git_snapshot(code) != snapshot
    note = manual.settle(where, before, commit)
    ok = not note and not outside
    if outside:
        note = "FILES IN THE CODE CHANGED during the run; check `git status` there. " + note
        st["meta"].setdefault("alerts", []).append(f"{local(time.time())}: {task.title}: {note}")
    if ok:
        manual.drop_ask(where)
        st["attempts"].pop(key, None)
    elif res.stop.startswith("finished"):
        st["attempts"][key] = st["attempts"].get(key, 0) + 1
        if st["attempts"][key] >= cfg["runs"]["max_attempts"]:
            manual.drop_ask(where)                  # the page says it failed; pressing again tries afresh
            st["attempts"].pop(key, None)
    folder = "projects" if d.get("project") else "lab"
    return {"id": res.run_id, "kind": "manual", "title": task.title, "file": f"{folder}/{name}/{manual.MANUAL}",
            "ok": ok, "note": note, "stop": res.stop, "started": res.started, "ended": res.ended,
            "usage_before": res.usage_before, "usage_after": res.usage_after, "cost_usd": res.cost_usd,
            "sandbox_enabled": res.sandbox_enabled, "denials": len(res.denials),
            "exit_code": res.exit_code, "reply": res.reply[:500], "log": res.log, "model": spec.model,
            "outside_changed": outside, "stderr": res.stderr[-500:]}


NO_MAP_PROJECT = "this project has no map yet (it is drawn from its audits), so leave the map out."


def run_project_change(task: Task, cfg: dict, st: dict, reading, opts) -> dict:
    """Your message, files or map change on a project's page (SPEC.md 5.8, part 5): one run answers
    in projects\\<name>\\CHANGE.md. A small, clear one becomes a request, done next in a copy of the
    project; a bigger one is a short proposal for you to approve; an unclear one asks you first. It
    reads the project and writes only CHANGE.md and MAP.md here; the project must not change."""
    name = task.data["project"]
    project = projects_for(opts)[name]
    path = Path(project["path"])
    folder = PROJECT_DATA / name
    key = task_key(task)
    before = start_change(folder)
    outside_before = audits.git_snapshot(path)
    has_map = (folder / maps.MAP).exists()
    changed = before["map_changes"]
    fmt = lambda x: f"{float(x):g}"                                          # noqa: E731
    prompt = render_prompt(
        "project_change.md", date=time.strftime("%Y-%m-%d"), project=name, path=str(path),
        map_changes=("\n".join(f"- {c['text']}" for c in changed) if changed else
                     "(nothing: the user didn't change the map)" if has_map else "(nothing: the project has no map yet)"),
        wrote=change_wrote(folder),
        attached=attached_note(folder, lab.pending_attachments(folder), PROJECT_ATTACHED),
        audits_read=(f" (`{path}\\.claude_audits\\AUDIT_INDEX.md`, then the `AUDIT.md` of the units their "
                     "`code:` lines name)" if (path / audits.AUDITS).is_dir() else ""),
        step_cost=fmt(cfg["costs"]["step"]), small=fmt(cfg.get("requests", {}).get("small_up_to", 6)),
        map_apply=MAP_APPLY if has_map else NO_MAP_PROJECT,
        map_format=(PROMPTS / "map_format.md").read_text(encoding="utf-8").strip())
    target, change = folder / maps.MAP, folder / lab.CHANGE
    spec = claude_run.RunSpec(
        kind="project_change", prompt=prompt, cwd=folder, tools=PROPOSAL_TOOLS, add_dirs=[path],
        model=opts.model or cfg["models"].get("change", "opus"), effort=opts.effort or cfg["effort"].get("change"),
        writable=[str(change)] + ([str(target)] if has_map else []), wrap_up_writable=[str(change)],
        protected=[str(folder / lab.MAP_DIR / "*"), str(folder / attachments.ATTACH / "*"),
                   str(folder / projectwork.REQUESTS), str(folder / projectwork.RESULTS),
                   str(folder / projectwork.REPORTS / "*")],
        wrap_up_message="Quota wrap-up: finish your answer in CHANGE.md as it stands, with its Outcome line, and stop.",
        deny=lab.project_deny_rules(project) + audits.never_read_rules(path),
        meta={"title": task.title, "project": name, "phase": "change"})
    res = claude_run.run(spec, cfg, reading, watch_user=not opts.force,
                         test_wrap_after=opts.test_wrap_up_after, test_kill_after=opts.test_kill_after)
    stopped_early = not res.stop.startswith("finished")
    outside = audits.git_snapshot(path) != outside_before
    ok, note = settle_project_change(folder, res, stopped_early, before)
    if outside:
        note = "FILES IN THE PROJECT CHANGED during the run; check `git status` there. " + note
        st["meta"].setdefault("alerts", []).append(f"{local(time.time())}: {task.title}: {note}")
    if ok:
        st["attempts"].pop(key, None)
    elif not stopped_early or claude_run.is_runaway(res.stop):
        st["attempts"][key] = st["attempts"].get(key, 0) + 1
    return {"id": res.run_id, "kind": "project_change", "title": task.title, "file": f"projects/{name}/{lab.CHANGE}",
            "ok": ok and not outside, "note": note, "stop": res.stop, "started": res.started, "ended": res.ended,
            "usage_before": res.usage_before, "usage_after": res.usage_after, "cost_usd": res.cost_usd,
            "sandbox_enabled": res.sandbox_enabled, "denials": len(res.denials), "exit_code": res.exit_code,
            "reply": res.reply[:500], "log": res.log, "model": spec.model, "effort": spec.effort,
            "outside_changed": outside, "stderr": res.stderr[-500:]}


def project_looks_rules(folder: Path) -> tuple[list[str], list[str]]:
    """(writable, protected) of a project's looks run: the looks only, never the runner's pictures."""
    design = folder / shots.DESIGN_DIR
    writable = [str(design / p) for p in (shots.LOOKS_NOTE, *shots.LOOK_PAGES)] + \
        [str(design / f"look-[1-{shots.LOOKS}]-*.html")]
    protected = [str(design / g) for g in shots.PICTURE_GLOBS] + \
        [str(folder / lab.MAP_DIR / "*"), str(folder / attachments.ATTACH / "*"), str(folder / lab.CHANGE),
         str(folder / maps.MAP), str(folder / projectwork.REQUESTS), str(folder / projectwork.RESULTS),
         str(folder / projectwork.REPORTS / "*")]
    return writable, protected


def run_project_looks(task: Task, cfg: dict, st: dict, reading, opts) -> dict:
    """A new look asked for on a project's page (the user's request of 2026-12-16): one run draws three
    looks of the app's real screens in projects\\<name>\\design\\, each screen with a UI of its own on a
    page of its own, and the runner photographs them. The user's pick on the page approves the work
    (projectwork.pick_look). The project must not change."""
    name = task.data["project"]
    project = projects_for(opts)[name]
    path = Path(project["path"])
    folder = PROJECT_DATA / name
    key = task_key(task)
    design = folder / shots.DESIGN_DIR
    started = [p for p in shots.pages(design) if p.startswith("look-")] + \
        ([shots.LOOKS_NOTE] if (design / shots.LOOKS_NOTE).exists() else [])
    if started and not st["attempts"].get(key):
        projectwork.put_looks_aside(folder)                  # a new round: the old looks go aside
        started = []
    outside_before = audits.git_snapshot(path)
    prompt = render_prompt(
        "project_looks.md", date=time.strftime("%Y-%m-%d"), project=name, path=str(path),
        taste=taste.looks_note(IDEAS / "about-me.md"),
        audits_read=(f" (`{path}\\.claude_audits\\AUDIT_INDEX.md`, then the `AUDIT.md` of the units that "
                     "hold the screens)" if (path / audits.AUDITS).is_dir() else ""),
        looks_draft=("\n**An earlier run started the looks and was cut short.** It left "
                     + ", ".join(f"`design\\{p}`" for p in started) + ": read them, keep what works and finish "
                     "the rest.\n" if started else ""))
    writable, protected = project_looks_rules(folder)
    design.mkdir(parents=True, exist_ok=True)
    spec = claude_run.RunSpec(
        kind="project_looks", prompt=prompt, cwd=folder, tools=PROPOSAL_TOOLS, add_dirs=[path],
        model=opts.model or cfg["models"].get("looks", "opus"), effort=opts.effort or cfg["effort"].get("looks", "high"),
        writable=writable, wrap_up_writable=writable, protected=protected,
        wrap_up_message="Quota wrap-up: save the look pages as they stand and stop.",
        deny=lab.project_deny_rules(project) + audits.never_read_rules(path),
        meta={"title": task.title, "project": name, "phase": "looks"})
    res = claude_run.run(spec, cfg, reading, watch_user=not opts.force,
                         test_wrap_after=opts.test_wrap_up_after, test_kill_after=opts.test_kill_after)
    stopped_early = not res.stop.startswith("finished")
    outside = audits.git_snapshot(path) != outside_before
    pages = [design / p for p in (shots.LOOKS_NOTE, *shots.LOOK_PAGES)]
    ok = not stopped_early and all(p.is_file() and p.stat().st_size > 0 for p in pages)
    note = ""
    if ok:
        rec = lab.change_record(folder)
        if isinstance(rec.get("looks"), dict):
            rec["looks"].update(state="pick", drawn=time.time())
            lab.save_change_record(folder, rec)
        note = "; ".join(n for n in (f"{shots.LOOKS} looks wait for your pick", shots.design_shots(folder)) if n)
        st["attempts"].pop(key, None)
    elif not stopped_early or claude_run.is_runaway(res.stop):
        st["attempts"][key] = st["attempts"].get(key, 0) + 1
    if outside:
        note = "FILES IN THE PROJECT CHANGED during the run; check `git status` there. " + note
        st["meta"].setdefault("alerts", []).append(f"{local(time.time())}: {task.title}: {note}")
    return {"id": res.run_id, "kind": "project_looks", "title": task.title, "file": f"projects/{name}/{shots.DESIGN_DIR}",
            "ok": ok and not outside, "note": note, "stop": res.stop, "started": res.started, "ended": res.ended,
            "usage_before": res.usage_before, "usage_after": res.usage_after, "cost_usd": res.cost_usd,
            "sandbox_enabled": res.sandbox_enabled, "denials": len(res.denials), "exit_code": res.exit_code,
            "reply": res.reply[:500], "log": res.log, "model": spec.model, "effort": spec.effort,
            "outside_changed": outside, "stderr": res.stderr[-500:]}


def settle_project_change(folder: Path, res, stopped_early: bool, before: dict) -> tuple[bool, str]:
    """After a project's change run. Its answer must end with what happened:
    - "applied" (small): the map keeps the parts it reshaped, and the request waits for its run.
    - "asks": a question, or with `Size: bigger` a short proposal (Approve or Not now). The map stays
      as it was; so does an "applied" that says bigger.
    - "no change": a question answered.
    Anything else puts the map and the discussion back as they were. Returns (ok, note)."""
    snap, files = before["snapshot"], (maps.MAP, lab.CHANGE)
    change = folder / lab.CHANGE
    answer = lab.last_answer(folder)
    fresh = (change.exists() and change.stat().st_mtime >= res.started - 1 and bool(answer)
             and answer != before["answer"])
    result = lab.outcome(answer) if fresh and not stopped_early else ""

    def undone(note: str) -> tuple[bool, str]:
        lab.restore(folder, snap, files)
        lab.drop_snapshots(folder)
        return False, note

    if not result:
        return undone("" if stopped_early or not fresh else
                      "its answer didn't end with an Outcome line, so nothing was changed")
    kind, pct = projectwork.size(answer)
    if result == "applied" and kind == "bigger":
        result = "asks"                                     # a bigger one waits for your OK first
    rec = lab.change_record(folder)
    rec.pop("looks", None)                                  # an earlier round's looks, if any
    map_parts = {p for c in before["map_changes"] for p in c["parts"]}
    if result == "looks":
        # A new look (the user's request of 2026-12-16): no words about looks; the next run draws three,
        # and the user's pick approves the work (projectwork.pick_look).
        lab.restore(folder, snap, (maps.MAP,))
        lab.drop_snapshots(folder)
        rec.pop("offer", None)
        rec["looks"] = {"state": "draw", "since": time.time(), "offer": projectwork.offer(answer)}
        rec["change"] = {**(rec.get("change") or {}), "state": "asks", "answered": time.time()}
        lab.save_change_record(folder, rec)
        return True, "Claude draws three looks of the app next, for you to pick from"
    if result in ("asks", "no change"):
        lab.restore(folder, snap, (maps.MAP,))
        lab.drop_snapshots(folder)
        rec.pop("offer", None)
        if result == "asks":
            offer = projectwork.offer(answer) if kind == "bigger" else {}
            if offer:
                rec["offer"] = offer
            rec["change"] = {**(rec.get("change") or {}), "state": "asks", "answered": time.time()}
            lab.save_change_record(folder, rec)
            return True, ("Claude offers a short proposal for your request: approve it, or say not now" if offer
                          else "Claude asks you first about your request")
        lab.keep_answered(folder)
        lab.archive_change(folder, "no change", map_changes=[c["text"] for c in before["map_changes"]],
                           parts=sorted(map_parts))
        rec["change"] = None
        rec.pop("attached", None)
        lab.save_change_record(folder, rec)
        return True, "Claude answered you; nothing needed to change"
    map_file = folder / maps.MAP
    new_map = map_file.read_text(encoding="utf-8") if map_file.exists() else None
    if new_map is not None and (found := maps.problems(new_map)):
        return undone(f"the map it wrote couldn't be read ({found[0]}), so nothing was changed")
    m = maps.parse(new_map) if new_map is not None else None
    if before["map"] is not None and m is not None:
        try:
            map_parts |= {p for c in maps.compare(maps.parse(before["map"]), m) for p in c["parts"]}
        except maps.MapError:
            pass
    in_order = projectwork.touched(answer, m) + [p.id for p in maps.walk(m) if p.id in map_parts] if m else []
    parts = list(dict.fromkeys(p for p in in_order if m and p in m.index))
    old = folder / lab.MAP_DIR / snap
    old = old / "answered.md" if (old / "answered.md").is_file() else old / maps.MAP
    record = lab.archive_change(folder, "request", map_changes=[c["text"] for c in before["map_changes"]],
                                parts=parts)
    lab.keep_answered(folder)
    r = projectwork.add_request(folder, answer, parts, record, pct,
                                old.read_text(encoding="utf-8") if old.is_file() else None)
    rec["change"] = None
    rec.pop("attached", None)
    rec.pop("offer", None)
    lab.save_change_record(folder, rec)
    lab.drop_snapshots(folder)
    return True, f"Claude took your request (number {r['id']}); the next run on the project does it"


def change_wrote(item_dir: Path) -> str:
    """For a change run: where the user's words are, and which round this is."""
    n = int((lab.change_record(item_dir).get("change") or {}).get("round") or 1)
    return ("**What the user wrote** is in `CHANGE.md`"
            + (f": this is round {n}, so it also holds your earlier answers. Answer their latest message"
               if n > 1 else "") + ".")


def run_requests(task: Task, cfg: dict, st: dict, reading, opts) -> dict:
    """Small requests on a project (SPEC.md 5.8, part 5): one run takes the waiting ones that fit, in
    a fresh copy of the project, like a build step (Ubuntu's sandbox under the project's rules, Sonnet,
    Opus on a retry, the copy check for a strict project). For each request it writes a test that
    shows it, fixes it, runs the tests, updates the audits and reports. What it did comes back as one
    commit in the app's copy of the project (projectwork.bring_in), ready for your folder."""
    d, now = task.data, time.time()
    name, key = d["project"], task_key(task)
    projects = projects_for(opts)
    project = projects[name]
    folder, repo = PROJECT_DATA / name, Path(project["path"])
    ids = [int(x) for x in d["ids"]]

    def failed(note: str, stop: str, record: str = "") -> dict:
        st["attempts"][key] = st["attempts"].get(key, 0) + 1
        if st["attempts"][key] >= cfg["runs"]["max_attempts"]:     # they wait for you: Try again or Discard
            for rid in ids:
                if (projectwork.find(projectwork.load(folder), rid) or {}).get("state") in projectwork.OPEN:
                    projectwork.update(folder, rid, state="failed", note=note)
            st["attempts"].pop(key, None)
        return {"id": record or time.strftime("%Y%m%d-%H%M%S") + "-requests", "kind": "requests", "title": task.title,
                "file": f"projects/{name}/{projectwork.REQUESTS}", "ok": False, "note": note, "stop": stop,
                "started": now, "ended": time.time(), "usage_before": None, "usage_after": None}

    try:
        item_dir, item = projectwork.fresh_copy(name, project, projects, LAB)
    except Exception as e:                                # noqa: BLE001  (setup must never crash a trigger)
        return failed(f"the copy of {name} couldn't be made: {e}", "error: setup")
    eff = item_rules(item_dir, item, projects)
    found = copy_data(item_dir, item, project, eff)
    if found:                       # a strict project's data must never be in a run's folder (SPEC.md 6)
        st["attempts"][key] = cfg["runs"]["max_attempts"] - 1
        return failed(f"no run started: the copy holds files {name}'s rules mark as data: " + ", ".join(found[:10]),
                      "error: data files in the copy")
    taken = projectwork.start_batch(folder, item_dir, ids)
    if not taken:
        return failed("none of these requests waits any more", "error: nothing to do")
    ids = [r["id"] for r in taken]
    work = lab.workdir(item_dir, item)
    has_audits = (work / audits.AUDITS).is_dir()
    ubuntu = step_ubuntu(cfg, opts) if eff.values["commands"] else None
    tries = st["attempts"].get(key, 0)
    listed = "\n".join(f"- `requests\\{r['id']}.md`: {' '.join(str(r.get('understood') or '').split())[:300]}"
                       for r in taken)
    audit_text = (render_prompt("audit_step.md", workdir=work.name,
                                audit_format=(PROMPTS / "audit_format.md").read_text(encoding="utf-8").strip())
                  if has_audits else "")
    audit_text = re.sub(r"\bsteps\b", "requests", re.sub(r"\bstep\b", "request", audit_text))
    prompt = render_prompt(
        "request.md", date=time.strftime("%Y-%m-%d"), project=name, slug=item_dir.name, base=item["base_commit"][:10],
        requests="\n" + listed + "\n",
        attachments=("\n" + attachments.prompt_note(item_dir / attachments.ATTACH, attachments.ATTACH,
                                                    "Use the ones a request's discussion names.")
                     if (item_dir / attachments.ATTACH).is_dir() else ""),
        audits_note="" if has_audits else " (this project has no audits yet: read the code its brief names)",
        audits=audit_text,
        rules=exec_rules(commands_rule(eff, work.name) if ubuntu else None, "rules_request.md"))
    spec = claude_run.RunSpec(
        kind="execute", prompt=prompt, cwd=item_dir, tools=PROPOSAL_TOOLS + (["Bash"] if ubuntu else []),
        model=opts.model or execute_model(cfg, "execute", tries), effort=opts.effort or cfg["effort"].get("execute"),
        ubuntu=bool(ubuntu), shell=bool(ubuntu), network=rules.network(eff) if ubuntu else {},
        writable=[str(work / "*"), str(item_dir / projectwork.REPORTS / "*")],
        wrap_up_writable=[str(item_dir / projectwork.REPORTS / "*")],
        protected=[str(item_dir / "item.json"), str(item_dir / "requests" / "*"),
                   str(item_dir / attachments.ATTACH / "*"), str(work / ".git" / "*")],
        wrap_up_message=("Quota wrap-up: stop working now. Write the report of the request you are on, saying "
                         "exactly where you stopped, with `Done: no`, then stop."),
        deny=rules.deny_rules(eff, commands=bool(ubuntu)),
        meta={"title": task.title, "project": name, "phase": "requests", "slug": item_dir.name})
    audit_before = audits.snapshot(work) if has_audits else None
    res = claude_run.run(spec, cfg, reading, watch_user=not opts.force,
                         test_wrap_after=opts.test_wrap_up_after, test_kill_after=opts.test_kill_after)
    stopped_early = not res.stop.startswith("finished")
    lab.commit(work, f"requests {', '.join(map(str, ids))}: {res.run_id}")
    ok, note = settle_requests(folder, item_dir, item, repo, taken, res, stopped_early, audit_before, bool(ubuntu))
    if ok:
        st["attempts"].pop(key, None)
    elif not stopped_early or claude_run.is_runaway(res.stop):
        st["attempts"][key] = st["attempts"].get(key, 0) + 1
        if st["attempts"][key] >= cfg["runs"]["max_attempts"]:
            for r in taken:                        # failed twice: they wait for you (Try again or Discard)
                if (projectwork.find(projectwork.load(folder), r["id"]) or {}).get("state") in projectwork.OPEN:
                    projectwork.update(folder, r["id"], state="failed", note=note or "the run failed twice")
            st["attempts"].pop(key, None)
    item["last_run"] = {"id": res.run_id, "stop": res.stop, "ok": ok, "at": time.time(), "requests": ids}
    lab.save_item(item_dir, item)
    return {"id": res.run_id, "kind": "requests", "title": task.title, "file": f"projects/{name}/{projectwork.REQUESTS}",
            "ok": ok, "note": note, "stop": res.stop, "started": res.started, "ended": res.ended,
            "usage_before": res.usage_before, "usage_after": res.usage_after, "cost_usd": res.cost_usd,
            "sandbox_enabled": res.sandbox_enabled, "denials": len(res.denials), "ubuntu": res.ubuntu,
            "rules": rules.summary(eff, bool(ubuntu)), "commands": claude_run.command_record(res.commands),
            "exit_code": res.exit_code, "reply": res.reply[:500], "log": res.log, "model": spec.model,
            "effort": spec.effort, "stderr": res.stderr[-500:]}


def settle_requests(folder: Path, item_dir: Path, item: dict, repo: Path, taken: list[dict], res,
                    stopped_early: bool, audit_before: dict | None, ubuntu: bool) -> tuple[bool, str]:
    """After a request run: each request's report goes to projects\\<name>\\reports\\. The ones done go
    into the app's copy of the project (`repo`) as one commit, with the audits they updated, and wait
    there for your folder (projectwork.bring_in; copies.deliver_new, deliver_update). The ones not done
    are failed, with the report's reason. A run cut short gives every request back to the queue.
    Returns (ok, note)."""
    ids = [r["id"] for r in taken]
    if stopped_early:
        projectwork.back_to_waiting(folder, ids)
        return False, ""
    work = lab.workdir(item_dir, item)
    reports, done, not_done = {}, [], []
    for rid in ids:
        text = projectwork.report_of(item_dir, rid)
        if text:
            write_text(folder / projectwork.REPORTS / f"{rid}.md", text)
        reports[rid] = text
        state = projectwork.report_done(text)
        (done if state else not_done if state is False else []).append(rid)
    for rid in not_done:
        why = [ln.strip() for ln in reports[rid].splitlines() if ln.strip() and not projectwork.DONE_RE.match(ln)
               and not projectwork.TESTED_RE.match(ln)][-1:] or ["it couldn't be done"]
        projectwork.update(folder, rid, state="failed", note=why[0][:300], run=res.run_id)
    unreported = [rid for rid in ids if rid not in done and rid not in not_done]
    projectwork.back_to_waiting(folder, unreported)
    if not done:
        return (not unreported), ("no report for request " + ", ".join(map(str, unreported)) if unreported else
                                  "the run couldn't do " + ("it" if len(ids) == 1 else "them") + ": see the report")
    if audit_before is not None:
        audits.repin_after_step(work, audit_before, lab.head(work))
    reqs = {r["id"]: r for r in projectwork.load(folder)}
    first = reqs.get(done[0]) or {}
    try:
        files = branches.changed_files(work, item["baseline"])
    except branches.BranchError as e:
        files, err = [], str(e)
    else:
        err = "the run changed no file: see its report"
    if not files:
        for rid in done:
            projectwork.update(folder, rid, state="failed", note=err, run=res.run_id)
        return False, err
    try:
        lines = [f"- {' '.join(str(reqs[rid].get('understood') or '').split())[:200]}" for rid in done if rid in reqs]
        message = (f"{(first.get('understood') or 'Your request')[:70]}\n\n"
                   f"Made by the idea thinkerer from your request{'s' if len(done) > 1 else ''} on this project "
                   f"(run {res.run_id}):\n" + "\n".join(lines) + "\n")
        commit = projectwork.bring_in(repo, item["base_commit"], work, item["baseline"], message)
    except branches.BranchError as e:
        for rid in done:
            projectwork.update(folder, rid, state="failed", note=f"it couldn't go into the app's copy: {e}",
                               run=res.run_id)
        return False, f"it couldn't go into the app's copy: {e}"
    b = projectwork.add_result(folder, commit=commit, base=item["base_commit"], **{"from": "requests"},
                               requests=done, title=first.get("understood", ""), files=[p for _, p in files],
                               run=res.run_id)
    with tempfile.TemporaryDirectory(prefix="thinkerer-audits-") as kept:     # the audits it kept current
        audits.keep_changed(work, repo, Path(kept))
        audits.copy_back(Path(kept), repo, commit)
    for rid in done:
        projectwork.update(folder, rid, state="ready", result=b["id"], commit=commit, base=item["base_commit"],
                           run=res.run_id, tested=ubuntu and bool(res.commands) and projectwork.report_tested(reports[rid]))
    left = f"; not done: {', '.join(map(str, not_done))}" if not_done else ""
    return True, (f"request{'s' if len(done) > 1 else ''} {', '.join(map(str, done))} done: in the app's copy, "
                  f"waiting for your folder{left}")


def hand_over_to_copy(item_dir: Path, item: dict, project: dict, data: Path | None = None) -> str:
    """After the final report of an idea about a project: its work goes into the app's copy of the
    project as one commit (projectwork.bring_in), with the audits it kept current, and waits there for
    your folder. Its map changes go into the project's map (projectwork.settle_results). The patches
    are still written. Returns a note."""
    name, repo, data = item["project"], Path(project["path"]), data or PROJECT_DATA
    work = lab.workdir(item_dir, item)
    title = lab.item_title(item_dir, item_dir.name)
    try:
        commit = projectwork.bring_in(repo, item["base_commit"], work, item["baseline"],
                                      f"{title[:70]}\n\nMade by the idea thinkerer: lab\\{item_dir.name}\\REPORT.md "
                                      "says what it does and what to check.\n")
        files = [p for _, p in branches.changed_files(work, item["baseline"])]
    except branches.BranchError as e:
        return f"it couldn't go into the app's copy of {name} ({e}); patches\\all.patch holds it"
    folder = data / name
    b = projectwork.add_result(folder, commit=commit, base=item["base_commit"], **{"from": "idea"},
                               slug=item_dir.name, title=title, files=files, map_pending=True)
    kept = projectwork.result_folder(folder, b["id"])
    with tempfile.TemporaryDirectory(prefix="thinkerer-audits-") as audits_kept:
        audits.keep_changed(work, repo, Path(audits_kept))
        audits.copy_back(Path(audits_kept), repo, commit)
    for src, dest in ((item_dir / maps.MAP, "map.md"), (item_dir / lab.MAP_DIR / lab.PROJECT_BASE, "base-map.md")):
        if src.is_file():
            write_text(kept / dest, src.read_text(encoding="utf-8"))
    projectwork.settle_results(name, project, folder)             # its map changes, unless a change of yours waits
    item["result"] = {"commit": commit, "id": b["id"]}
    lab.save_item(item_dir, item)
    return f"the work went into the app's copy of {name}, waiting for your folder"


def audit_rules(config_writable: bool) -> str:
    """The rules every audit run gets (prompts\\rules_audit.md)."""
    text = (PROMPTS / "rules_audit.md").read_text(encoding="utf-8").strip()
    return text.replace("{{config_rule}}", "" if config_writable else
                        " (but not `config.json`, which holds the project's rules)")


def scope_list(scopes: list[str]) -> str:
    return ", ".join(f"`{s}`" for s in scopes)


def run_audit_task(task: Task, cfg: dict, st: dict, reading, opts) -> dict:
    """audit_propose: write a setup proposal; audit_setup: first audits; audit: refresh stale ones;
    audit_verify: check one against the code (the second check, SPEC.md 5.8)."""
    d, kind = task.data, task.kind
    name = d["project"]
    project = projects_for(opts)[name]
    path = Path(project["path"])
    key = f"{kind}:{name}"
    deny = lab.project_deny_rules(project)
    values = {"date": time.strftime("%Y-%m-%d"), "project": name, "path": str(path)}
    before = audits.git_snapshot(path)
    audits_dir = path / audits.AUDITS
    shell = {"allow": audits.SHELL_PERMISSIONS, "shell_allow": audits.SHELL_ALLOW}

    if kind == "audit_propose":
        _, layout = audits.run_script(path, "layout")
        target = PROPOSALS / d["file"]
        PROPOSALS.mkdir(parents=True, exist_ok=True)
        spec = claude_run.RunSpec(
            kind=kind, prompt=render_prompt("audit_propose.md", **values, file=f"proposals/{target.name}",
                                            layout=layout.strip()),
            cwd=IDEAS, tools=PROPOSAL_TOOLS, add_dirs=[path],
            model=opts.model or cfg["models"]["proposal"], effort=opts.effort or cfg["effort"].get("proposal"),
            writable=[str(target)], wrap_up_writable=[str(target)],
            wrap_up_message=f"Quota wrap-up: finish {target.name} as it stands and stop.",
            deny=deny + [f"Edit({claude_run.rule_path(IDEAS / 'inbox.md')})",
                         f"Edit({claude_run.rule_path(IDEAS / 'about-me.md')})"])
    else:
        if kind == "audit_setup":
            audits.run_script(path, "init")
            prompt = render_prompt("audit_setup.md", **values, rules=audit_rules(True),
                                   proposal=(PROPOSALS / d["proposal"]).read_text(encoding="utf-8"))
            protected = [str(audits_dir / ".gitignore")]
        elif kind == "audit_verify":
            prompt = render_prompt("audit_verify.md", **values, where=f"the project {name}",
                                   rules=audit_rules(False), scopes=scope_list(d["scopes"]))
            protected = [str(audits_dir / ".gitignore"), str(audits_dir / "config.json")]
        else:
            new = list(d.get("missing") or [])           # folders you agreed to add as units (part 5)
            prompt = render_prompt("audit_refresh.md", **values, rules=audit_rules(False),
                                   scopes=scope_list(d["scopes"]) if d["scopes"] else "none",
                                   missing=(f"\n\nThe user also agreed to add these folders as units of their own: "
                                            f"{scope_list(new)}. Write an audit for each, as the skill's Setup mode "
                                            "does in its step 5 (only that step: the folder and its config.json "
                                            "are set up already)." if new else ""))
            protected = [str(audits_dir / ".gitignore"), str(audits_dir / "config.json")]
        spec = claude_run.RunSpec(
            kind=kind, prompt=prompt, cwd=path, tools=PROPOSAL_TOOLS + ["Skill", "Bash"],
            plugin_dir=audits.build_plugin(),
            model=opts.model or cfg["models"]["audit"], effort=opts.effort or cfg["effort"].get("audit"),
            writable=[str(audits_dir / "*")], wrap_up_writable=[], protected=protected,
            wrap_up_message=("Quota wrap-up: stop now. Don't update last_audited_commit in an audit you "
                             "haven't finished."),
            deny=deny + audits.never_read_rules(path), **shell)

    res = claude_run.run(spec, cfg, reading, watch_user=not opts.force,
                         test_wrap_after=opts.test_wrap_up_after, test_kill_after=opts.test_kill_after)

    outside = audits.git_snapshot(path) != before
    note, report = "", None
    if kind == "audit_propose":
        ok = target.exists()
        if ok:
            text = target.read_text(encoding="utf-8")
            p = parse_proposal(target.name, text)
            ok = p.status == "PROPOSED" and p.kind == audits.SETUP_KIND and bool(audits.parse_units(text))
            note = "" if ok else "the setup proposal is missing its status, kind or units"
        else:
            note = "the run didn't write the setup proposal"
    else:
        if kind == "audit_setup" and copies.is_app(project):
            # Only the app's own folder gets hooks: every other project's audits are in the app's copy,
            # which the runner checks itself (PRODUCT.md section 11).
            _, hooks = audits.run_script(path, "install-hooks")
            note = "; ".join(line for line in hooks.splitlines() if line.startswith("SKIPPED"))
        audits.run_script(path, "status")                      # regenerates AUDIT_INDEX.md
        pa = audits.check_project(name, project)
        wanted = audits.parse_units((PROPOSALS / d["proposal"]).read_text(encoding="utf-8")) \
            if kind == "audit_setup" else d["scopes"] + list(d.get("missing") or [])
        missing = [s for s in wanted if s not in pa.scopes]
        unchecked = unverified(path, d["scopes"]) if kind == "audit_verify" else []
        ok = pa.has_audits and not pa.stale and (kind == "audit_verify" or not missing) and not unchecked
        if not ok:
            note = (f"still stale: {', '.join(pa.stale)}" if pa.stale else
                    f"no audit for: {', '.join(missing)}" if missing else
                    f"not checked: {', '.join(unchecked)}" if unchecked else "no audits written")
        report = LOGS / time.strftime("%Y-%m-%d") / f"{res.run_id}-report.md"
        write_text(report, f"# {task.title}\n\n{res.reply}\n")
    if outside:
        ok = False
        note = f"FILES OUTSIDE .claude_audits CHANGED during the run; check `git status` in {path}. " + note
        st["meta"].setdefault("alerts", []).append(f"{local(time.time())}: {task.title}: {note}")
    elif ok and kind == "audit_setup" and copies.is_app(project) and audits.add_claude_note(path):
        # The app's own folder tells its chats to read its audits first. Your folders get nothing: the
        # note goes only with a folder the app hands over (PRODUCT.md section 11.4).
        note = "; ".join(n for n in (note, "added the \"Codebase audits\" note to its CLAUDE.md") if n)
    if ok:
        st["attempts"].pop(key, None)
    elif res.stop.startswith("finished"):
        st["attempts"][key] = st["attempts"].get(key, 0) + 1
    return {"id": res.run_id, "kind": kind, "title": task.title,
            "file": f"proposals/{d['file']}" if kind == "audit_propose" else str(path),
            "ok": ok, "note": note, "stop": res.stop, "started": res.started, "ended": res.ended,
            "usage_before": res.usage_before, "usage_after": res.usage_after, "cost_usd": res.cost_usd,
            "sandbox_enabled": res.sandbox_enabled, "denials": len(res.denials),
            "exit_code": res.exit_code, "reply": res.reply[:500], "log": res.log, "model": spec.model,
            "report": str(report) if report else None, "outside_changed": outside,
            "stderr": res.stderr[-500:]}


def unverified(root: Path, scopes: list[str]) -> list[str]:
    """Of these audits, the ones a second check didn't finish: not pinned as checked at their code's
    current state."""
    units = {u.scope: u for u in audits.read_units(root)}
    return [s for s in scopes if s not in units or audits.changed_since(root, units[s].verified, s)]


def run_lab_audits(task: Task, item_dir: Path, item: dict, work: Path, key: str, eff, cfg: dict,
                   st: dict, reading, opts) -> dict:
    """The audits of a lab copy (the user's decisions of 2026-12-11, SPEC.md 5.8, part 1).
    - "audits": before a brief, or the hand-over, write the missing audits and refresh the stale ones,
      so the brief reads audits instead of the code.
    - "verify": before the report, check the audits of the code the work changed against that code.
    Like a refresh in your projects: the audit-update skill, its fixed git commands only, and writes
    only inside .claude_audits\\ (config.json and .gitignore stay as they are). Nothing is committed:
    the folder is git-ignored."""
    d, slug, phase = task.data, item_dir.name, task.data["phase"]
    lab.ensure_audits(item_dir, item, projects_for(opts))
    audits_dir = work / audits.AUDITS
    what = (f"a copy of the project {item['project']}" if item["kind"] == "repo" else "a new app")
    values = {"date": time.strftime("%Y-%m-%d"), "path": f"lab\\{slug}\\{work.name}", "what": what,
              "rules": audit_rules(False)}
    if phase == "audits":
        missing, stale = list(d.get("missing", [])), list(d.get("stale", []))
        scopes = missing + stale
        prompt = render_prompt(
            "audit_lab.md", **values,
            missing=(f"- **Write these new audits** (the skill's Setup mode, step 5 only): {scope_list(missing)}.\n"
                     if missing else ""),
            stale=(f"- **Refresh these stale audits** (the skill's Refresh mode): {scope_list(stale)}.\n"
                   if stale else ""))
    else:
        scopes = list(d["scopes"])
        prompt = render_prompt("audit_verify.md", **values, project=slug,
                               where=f"the work of an approved idea, {what}, in `{values['path']}`",
                               scopes=scope_list(scopes))
    before = audits.git_snapshot(work)
    spec = claude_run.RunSpec(
        kind="execute", prompt=prompt, cwd=work, tools=PROPOSAL_TOOLS + ["Skill", "Bash"],
        plugin_dir=audits.build_plugin(),
        model=opts.model or cfg["models"]["audit"], effort=opts.effort or cfg["effort"].get("audit"),
        writable=[str(audits_dir / "*")], wrap_up_writable=[],
        protected=[str(audits_dir / ".gitignore"), str(audits_dir / "config.json")],
        wrap_up_message=("Quota wrap-up: stop now. Don't update last_audited_commit or last_verified_commit "
                         "in an audit you haven't finished."),
        deny=rules.deny_rules(eff) + audits.never_read_rules(work),
        allow=audits.SHELL_PERMISSIONS, shell_allow=audits.SHELL_ALLOW,
        meta={"title": task.title, "slug": slug, "phase": phase, "step": d["step"]})
    res = claude_run.run(spec, cfg, reading, watch_user=not (opts.force or d.get("keep_going")),
                         test_wrap_after=opts.test_wrap_up_after, test_kill_after=opts.test_kill_after)
    audits.run_script(work, "status")                          # regenerates AUDIT_INDEX.md
    outside = audits.git_snapshot(work) != before
    units = {u.scope: u for u in audits.read_units(work)}
    left = ([s for s in scopes if s not in units or units[s].stale] if phase == "audits"
            else unverified(work, scopes))
    ok = not left and not outside
    note = ("FILES OUTSIDE .claude_audits CHANGED during the run. " if outside else "") + \
           (f"not done: {', '.join(left)}" if left else "")
    stopped_early = not res.stop.startswith("finished")
    if ok:
        st["attempts"].pop(key, None)
    elif not stopped_early or claude_run.is_runaway(res.stop):
        st["attempts"][key] = st["attempts"].get(key, 0) + 1
    if not res.stop.startswith(claude_run.UNREACHED):
        item["last_run"] = {"id": res.run_id, "phase": phase, "step": d["step"], "stop": res.stop, "ok": ok,
                            "at": time.time()}
    lab.save_item(item_dir, item)
    return {"id": res.run_id, "kind": "execute", "title": task.title, "file": f"lab/{slug}", "ok": ok,
            "note": note.strip(), "stop": res.stop, "started": res.started, "ended": res.ended,
            "usage_before": res.usage_before, "usage_after": res.usage_after, "cost_usd": res.cost_usd,
            "sandbox_enabled": res.sandbox_enabled, "denials": len(res.denials), "exit_code": res.exit_code,
            "reply": res.reply[:500], "log": res.log, "model": spec.model, "effort": spec.effort,
            "outside_changed": outside, "stderr": res.stderr[-500:]}


# What the runs that plan and describe the work do with the files you attached (attachments.py). The
# step runs find the ones they need listed in their brief.
ATTACH_USE = {
    "plan": "Plan with them, and in each step's outline name the attachments that step uses.",
    "outline": "Plan with them, and in each step's outline name the attachments that step uses.",
    "guide": "Where one shapes what the user gets (a screen they drew, their own code reused), say so in "
             "the guide.",
    "change": "In PLAN.md, name in each step's outline the attachments that step uses.",
    "looks": "Where one shows a look, a screen or an app the user likes, let it shape the looks, and say in "
             "`design\\looks.md` which look takes what from it.",
    "design": "Where one shows a look, a screen or an app the user likes, keep what the picked look took "
              "from it.",
    "brief": "List the attachments these steps use under the brief's “Read first”, each with what to take "
             "from it.",
    "form": "Where one shows how the user wants to use the app (a phone screenshot, a sketch, an app they "
            "like), let it shape your pick, and say so.",
}


def ubuntu_wanted(cfg: dict, opts) -> bool:
    """Build steps are to run inside Ubuntu's sandbox: [ubuntu] build_steps is on, or this is a manual
    --force --ubuntu run."""
    return bool(cfg.get("ubuntu", {}).get("build_steps") or (getattr(opts, "force", False)
                                                             and getattr(opts, "ubuntu", False)))


def step_ubuntu(cfg: dict, opts) -> dict | None:
    """wsl.status() if build steps run inside Ubuntu's sandbox now, else None (they run on Windows
    without commands, as before). Only while Ubuntu is ready."""
    if not ubuntu_wanted(cfg, opts):
        return None
    st = wsl.status(cfg)
    return st if st.get("ready") else None


# What a run is told about commands (SPEC.md section 6). A build step with commands gets
# prompts\commands.md in place of the "no shell" rule, and reports what it ran; the outline plans
# checkpoints that run their tests when this idea's steps will have commands.
NO_SHELL_RULE = re.compile(r"^- You have no shell.*?(?=^- )", re.S | re.M)
REPORT_RAN = ("what changed (file by file); what you ran (installs, tests and the app, each with its result, "
              "such as `pytest -q`: 14 passed); what still fails or couldn't be run here; and what the next "
              "step needs to know.")
REPORT_UNRUN = ("what changed (file by file), how you checked it without running anything, what is untested, "
                "and what the next step needs to know.")
CHECKPOINT_UNRUN = ('Under "Needs from you", ask the user to run the tests after each checkpoint, since idle runs '
                    "can't run anything.")
# Briefs read the audits first (the user's decision of 2026-12-11, SPEC.md 5.8): a brief's cost is mostly
# reading the project, and the audits say what the code does and where.
AUDITS_READ = ("Start with the audits: `{work}\\.claude_audits\\AUDIT_INDEX.md`, then the `AUDIT.md` of each "
               "unit these steps use or change. They say what the code does and where, so read code only where "
               "they don't answer: the files these steps change, and the parts of others they call into. ")
CHECKPOINT_RUN = ("Build steps run their tests in a sandbox in Ubuntu (Linux), so a checkpoint runs the tests it "
                  'writes and fixes what fails. Under "Needs from you", list only what can\'t run there: parts '
                  "that need Windows, hardware or real accounts.")
INTERNET_WORDS = {
    "open": "open: any site, for packages and for trying the app's real services where no key is needed. Never "
            "send the project's files or data anywhere.",
    "packages": "package downloads only (PyPI and npm){sites}. Other sites are refused, so test network code "
                "with fakes.",
    "none": "none{sites}. Use what is already installed, and test network code with fakes.",
}


def commands_rule(eff: rules.Effective, workdir: str, forms: list[str] | tuple = ()) -> str:
    """The rules about commands for a build step that has them, from the idea's rules, and for an
    Android app or a Windows program, how it builds and tries them here (buildenv.rule)."""
    v = eff.values
    sites = f", plus {', '.join(v['sites'])}" if v["sites"] else ""
    internet = INTERNET_WORDS[v["internet"]].replace("{sites}", sites)
    tools = "".join(f"\n- Extra tool: {rules.TOOLS[t]['use']}" for t in v["tools"])
    text = (PROMPTS / "commands.md").read_text(encoding="utf-8").strip()
    text = text.replace("{{workdir}}", workdir).replace("{{internet}}", internet).replace("{{tools}}", tools)
    build = buildenv.rule(list(forms), v["internet"], workdir)
    return text + "\n" + build if build else text


def exec_rules(commands: str | None = None, name: str = "rules_exec.md") -> str:
    """rules_exec.md (or the request runs' rules_request.md), with the "no shell" rule replaced by
    `commands` for a run that has them, and how every app works (app_principles)."""
    text = (PROMPTS / name).read_text(encoding="utf-8").strip()
    return (NO_SHELL_RULE.sub(lambda _: commands.rstrip() + "\n", text) if commands else text) + app_principles()


def app_principles() -> str:
    """ideas\\app-principles.md, what every app follows (the user's request of 2026-12-16), for the rules
    of every run that proposes, plans, builds or checks an app. "" while there is no such file."""
    path = IDEAS / "app-principles.md"
    text = path.read_text(encoding="utf-8").strip() if path.is_file() else ""
    body = re.sub(r"^# .*\n", "", text, count=1).strip()
    return ("\n\n## How the user's apps work (`app-principles.md`)\n\nFollow these in whatever you propose, plan, "
            "build or check, unless the idea's own rules narrow them. Where the work can't follow one, say so "
            "and why.\n\n" + re.sub(r"(?m)^## ", "### ", body)) if body else ""


def item_rules(item_dir: Path, item: dict, projects: dict) -> rules.Effective:
    """The rules of the runs on one approved idea: the defaults, its project's settings and deny
    rules (for work on a registered project), and the idea's own changes (rules.py)."""
    name = item.get("project") if item.get("kind") == "repo" else None
    project = projects.get(name) if name else None
    return rules.effective(project, rules.load(item_dir), lab.project_deny_rules(project) if project else [])


def copy_data(item_dir: Path, item: dict, project: dict | None, eff: rules.Effective) -> list[str]:
    """For a strict-privacy idea on a registered project: the files in its copy that the project's
    rules mark as data ([] if none, or if the check doesn't apply). SPEC.md section 6."""
    if item.get("kind") != "repo" or not project or not eff.strict:
        return []
    return lab.data_in_copy(item_dir, item, rules.data_patterns(eff.project_deny, project.get("path", "")))


def copy_data_problems(lab_dir: Path = LAB, projects: dict | None = None) -> list[str]:
    """"Needs you" lines for strict-privacy work whose copy holds the project's data (no run starts
    on it until that's fixed)."""
    out = []
    projects = copies.views(load_projects(), COPIES) if projects is None else projects
    for f in sorted(lab_dir.glob("*/item.json")) if lab_dir.is_dir() else []:
        item = lab.load_item(f.parent)
        if not item or item.get("kind") != "repo":
            continue
        project = projects.get(item.get("project"))
        found = copy_data(f.parent, item, project, item_rules(f.parent, item, projects))
        if found:
            out.append(f"No run starts on `lab\\{f.parent.name}`: its copy of {item.get('project')} holds files the "
                       f"project's rules mark as data ({', '.join(found[:5])}"
                       f"{f' and {len(found) - 5} more' if len(found) > 5 else ''}). Take them out of the "
                       "project's git history, or out of its rules if they aren't data, then ask Claude in a chat "
                       "session to make a fresh copy.")
    return out


MAP_DRAWERS = ("plan", "outline", "map")                          # runs that draw this work's map
MAP_KEEPERS = ("plan", "outline", "council_revise")   # runs whose map the runner checks after
MAP_WRITERS = MAP_DRAWERS + ("council_revise", "change", "brief")   # runs that may write MAP.md
MAP_KEEP = ("\n   Each step line ends with the part it builds, `(part: <id>)`, from `MAP.md`: keep the tags, and give "
            "every new or rewritten step one. If a step builds something no part covers, add that part to "
            "`MAP.md` in its format (`- <id>: <name> | <one line>`, two spaces deeper per level inside another "
            "part) and change nothing else there.")


# Briefs add the folders their steps create to the map (SPEC.md 5.8, part 3), so later runs find
# their audits; the runner checks they changed nothing else there (settle_brief_map).
MAP_CODE = ("\n   If these steps create folders or files that no `code:` line in `MAP.md` names yet, add them to "
            "the `code:` line of the part each step builds (its `(part: <id>)` tag), relative to `{workdir}\\`. "
            "Change nothing else in `MAP.md`.")


def map_values(phase: str, item: dict, drawing: bool, has_map: bool, workdir: str, has_audits: bool) -> dict:
    """The map's parts of the build prompts (SPEC.md 5.8): drawing it (plan, outline, map) and keeping
    the step tags (Gemini's revision), and the code: lines briefs add. Empty where this work has no map."""
    project = item.get("project") if item.get("kind") == "repo" else None
    start = (f"It starts as a copy of the map of {project}, already in `MAP.md`: keep its parts and their ids. "
             "Reshape the parts this work changes (their lines, the parts inside them, their connections), "
             "and add a part only for something new. Tag each step with the part it changes."
             if project and has_map else
             "If `PROPOSAL.md` has a `## Map` section, start from its parts.")
    fmt = (PROMPTS / "map_format.md").read_text(encoding="utf-8").strip()
    read_code = (f"Read the audits first (`{workdir}\\.claude_audits\\AUDIT_INDEX.md` and the `AUDIT.md` files "
                 "it lists); look at code only where they and the reports don't say which part something "
                 "belongs to." if has_audits else
                 f"Look at the code in `{workdir}\\` only as far as you need to say which folders and files "
                 "build each part.")
    on = drawing and phase in ("plan", "outline")
    return {
        "map": render_prompt("map_plan.md", map_start=start, map_format=fmt) if on else "",
        "map_also": ", plus `MAP.md` (\"The map\", below)," if on else "",
        "map_except": " except `MAP.md`" if on or (phase == "council_revise" and has_map) else "",
        "map_ticked": ", except to add their `(part: <id>)` tags (\"The map\", below)" if on else "",
        "map_keep": MAP_KEEP if has_map and phase == "council_revise" else "",
        "map_code": MAP_CODE.format(workdir=workdir) if has_map and phase == "brief" else "",
        "map_start": start, "map_format": fmt, "read_code": read_code,
    }


def settle_brief_map(item_dir: Path, map_before: str | None) -> str:
    """After a brief run: it may only add code: lines to MAP.md. Anything else there, or a map that
    can't be read, is put back as it was. Returns a note, "" if fine."""
    map_file = item_dir / maps.MAP
    if map_before is None or not map_file.exists():
        return ""
    after = map_file.read_text(encoding="utf-8")
    if after == map_before:
        return ""
    try:
        if maps.only_code_changed(maps.parse(map_before), maps.parse(after)):
            return ""
    except maps.MapError:
        pass
    write_text(map_file, map_before)
    return "the brief changed more than code: lines in MAP.md, so the map was put back"


GUIDE_ARRANGE = """4. `GUIDE.md` is the user's guide book, written before maps, feature by feature. Arrange it
   around your map, so that each part's panel on the Map tab shows its part of the guide: give each
   part that steps build a `## Part: <id>` section (the id from `MAP.md`), after the other sections
   and in the map's order, and move into it what the guide says about that part (from "Every
   feature", "Everyday use" and anywhere else), ending with its step numbers. Then add
   `## Before you approve` right under the title: the 3 to 5 points in the guide most likely to
   surprise the user. Keep everything else as it is, in its own words: add no feature, drop
   nothing, decide nothing new. The user has read it already; this only arranges it.
"""


def settle_map_guide(item_dir: Path, before: str | None, ok: bool) -> str:
    """After a map run that arranged the guide book around its map (SPEC.md 5.8, part 4): the guide
    goes back as it was if the map run was undone, if it lost much of its text, or if no section
    names a part on the map. Its approval stands either way. Returns a note, "" if fine."""
    if before is None:
        return ""
    guide = item_dir / lab.GUIDE
    after = guide.read_text(encoding="utf-8") if guide.exists() else ""
    if after == before:
        return "the guide book wasn't arranged around the map" if ok else ""
    problem = ""
    if ok and len(after.strip()) < len(before.strip()) // 2:
        problem = "it lost much of its text"
    elif ok and not lab.split_guide(after, lab.item_map(item_dir)).parts:
        problem = "no section of it names a part on the map"
    if problem or not ok:
        write_text(guide, before)
        return f"the guide book was put back as it was: {problem}" if problem else ""
    lab.guide_agreed(item_dir, approved=bool(lab.guide_record(item_dir).get("approved")))
    return ""


def form_note(item_dir: Path, item: dict) -> str:
    """For the plan run: what the user chose the app becomes (lab.form_choice), and how each is built
    here. "" for an idea about a project (it keeps the project's form) or an item planned before
    2026-12-14 (a page, as then)."""
    chosen = lab.form_choice(item_dir) if item.get("kind") == "app" else []
    if not chosen:
        return ""
    how = {
        "page": "a page on this PC: a small local server and a page in the browser (http://127.0.0.1:<port>).",
        "windows": "a Windows program (.exe), built in Ubuntu: .NET (`dotnet publish -r win-x64 --self-contained "
                   "-p:PublishSingleFile=true`; Avalonia for windows, its logic testable without a screen) or Go "
                   "(`GOOS=windows`) for a small tool; never Python. The .exe can't run here: unit tests check the "
                   "logic, and the user tries the program by hand (list that under \"Needs from you\").",
        "android": "an Android app (.apk) for the user's phone (Android 15 or newer, arm64): Kotlin with Jetpack "
                   "Compose, or a web app wrapped with Capacitor if it is also a page. Gradle with AGP 8.7 and "
                   "compileSdk/targetSdk 35. Unit tests run on the JVM; steps can install the debug APK in an "
                   "Android emulator and take screenshots. The user installs it on the phone by hand.",
    }
    lines = "\n".join(f"- {lab.FORMS[f]}: {how[f]}" for f in chosen)
    return ("\n**What you get** (agreed with the user after the proposal; `FORM.md` has Claude's reasons):\n"
            f"{lines}\nPlan the build for exactly this. Say it in PLAN.md's first lines, so every brief and "
            "step builds for it, and end with a step that puts the finished program where the user takes it "
            "from: the built `.exe`/`.apk` in `dist\\` inside the app, with how to install it in the README.\n")


def about_me_text() -> str:
    """The user's profile (ideas\\about-me.md), for runs that can't read ideas\\ themselves."""
    path = IDEAS / "about-me.md"
    return path.read_text(encoding="utf-8").strip() if path.is_file() else "(no profile written yet)"


def settle_form(item_dir: Path, before: str | None, started: float, stopped_early: bool) -> bool:
    """After a form run: FORM.md must be new and name what Claude would make ("Pick:"). A run cut short
    or a FORM.md without a pick is put back as it was, and the next pass tries again."""
    path = item_dir / lab.FORM
    written = path.is_file() and path.stat().st_mtime >= started - 1
    if written and not stopped_early and lab.form_pick(path.read_text(encoding="utf-8")):
        return True
    if before is None:
        path.unlink(missing_ok=True)
    else:
        write_text(path, before)
    return False


def settle_map_run(item_dir: Path, map_before: str | None, progress_before: str) -> str:
    """After a map run: MAP.md must read as a map, every tag must name one of its parts, and
    PROGRESS.md may differ only by its tags. Otherwise both files go back as they were. "" if fine."""
    map_file, progress_file = item_dir / maps.MAP, item_dir / "PROGRESS.md"
    after = progress_file.read_text(encoding="utf-8") if progress_file.exists() else ""
    if not map_file.exists():
        problem = "it wrote no map"
    elif found := maps.problems(map_file.read_text(encoding="utf-8")):
        problem = f"the map couldn't be read ({found[0]})"
    elif maps.strip_tags(after) != maps.strip_tags(progress_before):
        problem = "it changed PROGRESS.md beyond the step tags"
    elif bad := maps.tag_problems(maps.parse(map_file.read_text(encoding="utf-8")), parse_progress(after).steps):
        problem = bad[0]
    elif not any(maps.part_tag(s.text) for s in parse_progress(after).steps):
        problem = "it tagged no step"
    else:
        return ""
    write_text(progress_file, progress_before)
    if map_before is None:
        map_file.unlink(missing_ok=True)
    else:
        write_text(map_file, map_before)
    return f"the map run was undone: {problem}"


def run_execute(task: Task, cfg: dict, st: dict, reading, opts) -> dict:
    """One run on approved work in lab\\<slug>\\: plan the steps, do one step, or write the report."""
    d, now = task.data, time.time()
    slug, phase, step = d["slug"], d["phase"], d["step"]
    item_dir, key = LAB / slug, f"execute:{slug}:{d['phase']}:{d['step']}"
    projects = projects_for(opts)
    if not item_dir.exists():
        try:
            lab.setup_item(slug, PROPOSALS / d["proposal"], projects)
        except Exception as e:                            # noqa: BLE001  (setup must never crash a trigger)
            lab.remove_item(slug)
            st["attempts"][key] = st["attempts"].get(key, 0) + 1
            return {"id": time.strftime("%Y%m%d-%H%M%S") + "-setup", "kind": "execute", "title": task.title,
                    "file": f"lab/{slug}", "ok": False, "note": f"setup failed: {e}", "stop": "error: setup",
                    "started": now, "ended": time.time(), "usage_before": None, "usage_after": None}
    item = lab.load_item(item_dir)
    work, repo = lab.workdir(item_dir, item), item["kind"] == "repo"
    project = projects.get(item["project"]) if repo else None
    eff = item_rules(item_dir, item, projects)
    found = copy_data(item_dir, item, project, eff)
    if found:                       # a strict project's data must never be in a run's folder (part 6)
        st["attempts"][key] = cfg["runs"]["max_attempts"]
        return {"id": time.strftime("%Y%m%d-%H%M%S") + "-data", "kind": "execute", "title": task.title,
                "file": f"lab/{slug}", "ok": False, "stop": "error: data files in the copy",
                "note": f"no run started: the copy holds files {item['project']}'s rules mark as data: "
                        + ", ".join(found[:10]) + (f" and {len(found) - 10} more" if len(found) > 10 else ""),
                "started": now, "ended": time.time(), "usage_before": None, "usage_after": None}
    if phase == "form" and repo:
        # An idea about one of your projects keeps the project's form: set up, nothing to ask (NEXT-PLAN 4b).
        st["attempts"].pop(key, None)
        return {"id": time.strftime("%Y%m%d-%H%M%S") + "-form", "kind": "execute", "title": task.title,
                "file": f"lab/{slug}", "ok": True, "stop": "finished: nothing to ask",
                "note": f"set up; an idea about {item['project']} keeps its form, so the plan comes next",
                "started": now, "ended": time.time(), "usage_before": None, "usage_after": None}
    if phase == "council":
        return run_council_review(task, item_dir, item, st, key, cfg, eff.values["privacy"])
    if phase == "final_check" and not players.gemini_allowed(eff.values["privacy"], project):
        item["final_check"] = {"state": "skipped", "at": time.time(),
                               "note": "strict-privacy project: final check skipped"}
        lab.save_item(item_dir, item)
        st["attempts"].pop(key, None)
        return {"id": time.strftime("%Y%m%d-%H%M%S") + "-final_check", "kind": "execute", "title": task.title,
                "file": f"lab/{slug}", "ok": True, "stop": "finished: skipped",
                "note": "strict-privacy project: final check skipped",
                "started": now, "ended": time.time(), "usage_before": None, "usage_after": None}
    if phase == "unstuck" and d.get("player") == "gemini" and not players.gemini_allowed(eff.values["privacy"], project):
        item["unstuck_steps"] = sorted(set(item.get("unstuck_steps") or []) | {step})
        lab.save_item(item_dir, item)
        st["attempts"].pop(key, None)
        return {"id": time.strftime("%Y%m%d-%H%M%S") + "-unstuck", "kind": "execute", "title": task.title,
                "file": f"lab/{slug}", "ok": True, "stop": "finished: skipped",
                "note": "strict-privacy project: stuck-step review skipped",
                "started": now, "ended": time.time(), "usage_before": None, "usage_after": None}
    if phase in ("audits", "verify"):
        return run_lab_audits(task, item_dir, item, work, key, eff, cfg, st, reading, opts)
    progress_file = item_dir / "PROGRESS.md"
    has_audits = (work / audits.AUDITS).is_dir()
    # A build step inside Ubuntu's sandbox gets commands (Bash), if this idea's rules allow them; its
    # shared start gets the same tools, sandbox settings and rules text, so the step's copy reads it
    # from the cache (only the gate differs). The idea's rules (rules.py) set its internet and the
    # files no run reads, on top of the project's deny rules.
    ubuntu = step_ubuntu(cfg, opts) if phase in ("step", "final_check", "final_fix") and eff.values["commands"] else None
    # An Android app or a Windows program is built in the sandbox (buildenv.py): its build sites, and
    # for Android the emulator's localhost, are on the allowlist of the step and of its shared start.
    forms = buildenv.chosen_forms(item_dir) if ubuntu else []
    network = buildenv.network(eff, forms) if ubuntu else {}
    deny = rules.deny_rules(eff, commands=bool(ubuntu))
    tools = PROPOSAL_TOOLS + (["Bash"] if ubuntu else [])
    values = {
        "date": time.strftime("%Y-%m-%d"), "slug": slug, "workdir": work.name,
        "workdir_note": (f" (a copy of {item['project']} at commit {item['base_commit'][:10]}, tracked "
                         "files only)" if repo else " (a new app)"),
        "rules": exec_rules(commands_rule(eff, work.name, forms) if ubuntu else None),
        "attachments": attachments.prompt_note(item_dir / attachments.ATTACH, attachments.ATTACH,
                                               ATTACH_USE[phase]) if phase in ATTACH_USE else "",
    }
    groups_format =(PROMPTS / "brief_groups.md").read_text(encoding="utf-8").strip()
    plan_format = (PROMPTS / "plan_format.md").read_text(encoding="utf-8").strip() + "\n\n" + groups_format
    if eff.values["commands"] and ubuntu_wanted(cfg, opts):     # its steps will run their tests
        plan_format = plan_format.replace(CHECKPOINT_UNRUN, CHECKPOINT_RUN)
    # The map (SPEC.md 5.8, part 2): planning draws it and tags each step with its part; a copy of a
    # project starts from the project's map. Runs that change the plan keep the tags.
    map_file = item_dir / maps.MAP
    drawing = phase in MAP_DRAWERS and lab.map_ready(item)
    map_before = lab.start_map(item_dir, item) if drawing else (
        map_file.read_text(encoding="utf-8") if map_file.exists() else None)
    values.update(map_values(phase, item, drawing, map_file.exists(), work.name, has_audits))
    # A map run also arranges a guide book written before maps around the map it draws (part 4).
    arrange = lab.guide_unarranged(item_dir) if phase == "map" else None
    allow = {"guide": (lab.GUIDE, manual.MANUAL), "change": (lab.GUIDE, lab.CHANGE), "form": (lab.FORM,),
             "map": (lab.GUIDE,) if arrange is not None else ()}.get(phase, ())
    protected = lab_protected(item_dir, work, allow=allow, design=phase in DESIGN_PHASES,
                              map_ok=phase in MAP_WRITERS)
    watch_user = not (opts.force or d.get("keep_going"))
    # Three phases (the user's choice of 2026-12-04): outline the whole project ([models]/[effort]
    # "plan": Opus, xhigh), brief each group of steps just before it ("brief": Opus), write the code
    # ("execute": Sonnet). Planning runs may write only their own files, never the code.
    role = ("plan" if phase in ("plan", "outline", "council_revise") else "brief" if phase in ("brief", "group")
            else "guide" if phase == "guide" or phase in LOOK_PHASES else "map" if phase == "map"
            else "change" if phase == "change" else "form" if phase == "form"
            else "plan" if phase in ("final_check", "unstuck") else "check" if phase in CHECK_PHASES
            else "execute")
    tries = st["attempts"].get(key, 0)
    settings_now = read_json(SETTINGS, {})
    job = players.job_of(phase)
    player = ((d.get("player") if d.get("player") in ("agy_claude", "claude") else "gemini")
              if phase == "final_check" else "claude" if phase == "final_fix"
              else (d.get("player") or "claude") if phase in CHECK_PHASES
              else d.get("player") or players.pick(
                  job, cfg, settings_now, item_dir, reading, privacy=eff.values["privacy"],
                  project=project, now=now)[0])
    effort = opts.effort or (players.gemini_effort(cfg, job, cfg["effort"].get(role),
                                                   key="unstuck" if phase == "unstuck" else
                                                   "check" if phase in CHECK_PHASES else None)
                             if player == "gemini" else ("medium" if phase == "unstuck" else cfg["effort"].get(role)))
    model = opts.model or (players.agy_model(cfg, player, job, effort,
                                             kind="check" if phase in ("final_check", "unstuck", *CHECK_PHASES)
                                             else None,
                                             retry=tries >= 1)
                           if player != "claude" else execute_model(cfg, role, tries))
    brief = draft = base = base_record = None
    if phase == "plan":
        prompt = render_prompt(
            "execute_plan.md", **values, plan_format=plan_format, form=form_note(item_dir, item),
            read_workdir=(f" and look through `{work.name}\\` to see the existing code" + (
                f", starting with its audits (`{work.name}\\.claude_audits\\AUDIT_INDEX.md` and the "
                "`AUDIT.md` files it lists), which say what the code does and where; read code only "
                "where they don't answer" if has_audits else "")) if repo else "",
            base_line=f"Base: {item['project']} @ {item['base_commit'][:10]}\n" if repo else "")
        label = "plan"
    elif phase == "form":
        prompt, label = render_prompt("execute_form.md", **values, about_me=about_me_text()), "form"
        form_before = (item_dir / lab.FORM).read_text(encoding="utf-8") if (item_dir / lab.FORM).is_file() else None
    elif phase == "outline":
        prompt = render_prompt("execute_outline.md", **values, plan_format=plan_format)
        label = "outline"
    elif phase == "council_revise":
        prompt = render_prompt("execute_council.md", **values, plan_format=plan_format)
        label = "council"
    elif phase == "map":
        prompt = render_prompt("execute_map.md", **values, guide_arrange=GUIDE_ARRANGE if arrange is not None else "")
        label = "map"
        progress_before = progress_file.read_text(encoding="utf-8")
    elif phase == "group":
        prompt = render_prompt("execute_group.md", **values, groups_format=groups_format)
        label = "groups"
    elif phase == "guide":
        prompt, label = guide_prompt(item_dir, values), "guide"
        manual_before = (item_dir / manual.MANUAL).read_text(encoding="utf-8") \
            if (item_dir / manual.MANUAL).is_file() else None
    elif phase == "change":
        # Your change (SPEC.md 5.8, part 3): one run answers it, and applies it or asks you first.
        # The files it may change are kept first, for Undo and in case it fails.
        change_before = start_change(item_dir)
        prompt, label = change_prompt(item_dir, values, eff, cfg, has_audits, work.name), "change"
    elif phase in LOOK_PHASES:
        prompt, label = look_prompt(phase, item_dir, values), phase
        had_design = (item_dir / shots.DESIGN).exists()
    elif phase == "brief":
        last = int(d.get("last") or step)
        brief = lab.brief_path(item_dir, step, last)
        draft = lab.draft_path(brief)
        prompt = render_prompt("execute_brief.md", **values, **brief_values(item_dir, step, last, draft),
                               audits_read=AUDITS_READ.format(work=work.name) if has_audits else "")
        label = f"brief {step:02d}" + (f"-{last:02d}" if last > step else "")
        plan_file = item_dir / "PLAN.md"
        chosen = group_effort(plan_file.read_text(encoding="utf-8"), step) if plan_file.exists() else None
        effort = opts.effort or chosen or effort
        if player != "claude" and not opts.effort and effort in ("xhigh", "max"):
            effort = "high"            # a group's xhigh is Claude's; Gemini's week doesn't stretch that far
        if player != "claude" and not opts.model:
            model = players.agy_model(cfg, player, job, effort)
    elif phase == "step":
        if str(step) not in item["step_bases"]:
            item["step_bases"][str(step)] = lab.head(work)
            lab.save_item(item_dir, item)
        interrupted = (f"\n**The previous run on this item was stopped before it finished "
                       f"({d['interrupted']}).** Check the files and the notes in PROGRESS.md, then "
                       "finish or redo the step.\n" if d.get("interrupted") else "")
        unstuck_file = item_dir / "steps" / f"{step:02d}-unstuck.md"
        if unstuck_file.is_file():
            interrupted += (f"\n**Second opinion:** The other model reviewed why step {step:02d} got stuck and "
                            f"wrote `steps\\{step:02d}-unstuck.md`. Read it first before trying again.\n")
        brief_name = d.get("brief") or lab.brief_path(item_dir, step).name
        if tries == 0 and player == "claude":   # a retry starts fresh; agy steps also start fresh (no Claude cache)
            base, base_record = step_base(task, item_dir, item, work, brief_name, model, effort, values,
                                          cfg, reading, opts, protected, deny, watch_user,
                                          ubuntu=bool(ubuntu), network=network)
            if base is None and base_record and not base_record["stop"].startswith("finished"):
                return base_record        # cut short by quota or by you: the step waits for the next pass
        step_values = {"step": f"{step:02d}", "brief": brief_name}
        if base:
            read_first = render_prompt("step_read_fork.md", **step_values,
                                       changes=lab.fork_changes(item_dir, work, base))
            values["rules"] = "The rules for every idle run, above, still apply."
        else:
            read_first = render_prompt("step_read.md", **step_values)
        prompt = render_prompt("execute_step.md", **values, **step_values, step_text=d["step_text"],
                               read_first=read_first, max_alt=str(cfg["runs"]["max_alternatives_per_step"]),
                               interrupted=interrupted, report_checks=REPORT_RAN if ubuntu else REPORT_UNRUN,
                               audits=render_prompt("audit_step.md", workdir=work.name, audit_format=(
                                   PROMPTS / "audit_format.md").read_text(encoding="utf-8").strip())
                               if has_audits else "")
        label = f"step {step:02d}"
    elif phase == "unstuck":
        brief_name = d.get("brief") or lab.brief_path(item_dir, step).name
        unstuck_path = item_dir / "steps" / f"{step:02d}-unstuck.md"
        prompt = render_prompt("execute_unstuck.md", **values, step=f"{step:02d}", brief=brief_name,
                               step_text=d.get("step_text", ""))
        label = f"unstuck step {step:02d}"
        protected = protected + [str(work / "*")]
    elif phase == "final_check":
        prog_now = parse_progress(progress_file.read_text(encoding="utf-8")) if progress_file.exists() else None
        fc_depth = lab.final_check_depth(prog_now, eff)
        if not opts.effort and player != "claude":
            effort = players.gemini_effort(cfg, None, key=f"final_check_{fc_depth}")
            if not opts.model:
                model = players.agy_model(cfg, player, job, effort, kind="check")
        depth_note = (
            "**Light check** (small app with no internet or user data): do a quick pass against `GUIDE.md` "
            "for obvious crashes, missing promises, or broken wiring." if fc_depth == "light" else
            "**Full check**: test every promise in `GUIDE.md` carefully — screens, flows, edge cases, "
            "user data handling, and error messages."
        )
        try_note = " (run its tests and try starting it in the sandbox)" if ubuntu else ""
        prompt = render_prompt("execute_final_check.md", **values, depth_note=depth_note, try_note=try_note)
        label = f"final check ({fc_depth})"
        protected = protected + [str(work / "*")]       # Gemini reviews read-only; Claude fixes next
    elif phase == "final_fix":
        prompt = render_prompt("execute_final_fix.md", **values)
        label = "final check fixes"
    elif phase in CHECK_PHASES:
        check_file = item_dir / "PLAN.md" if phase == "plan_check" else item_dir / "steps" / str(d.get("brief") or "")
        check_before = check_file.read_text(encoding="utf-8") if check_file.is_file() else ""
        prompt, label = check_prompt(phase, item_dir, item, d, player, values, has_audits, work.name, repo), \
            ("plan check" if phase == "plan_check" else f"brief check {step:02d}")
    else:
        # An idea about a project goes into the app's copy of it once the report is written, and waits
        # there for the user's folder (PRODUCT.md section 11, SPEC.md 5.9).
        take = (f"once this report is written, the runner puts the work into the app's own copy of "
                f"{item['project']}. On the project's page the user then presses \"Put it in a new folder\" (the "
                "first time: their original folder is never changed) or \"Update my folder\" (a folder that "
                "came from the app). `patches\\all.patch` holds the same changes." if repo and project else
                f"apply `patches\\all.patch` to a copy of `{item['project_path']}` with `git apply`. It is based "
                f"on commit {item['base_commit'][:10]}." if repo else
                f"copy `{work.name}\\` to wherever the app should live.")
        prompt = render_prompt("execute_report.md", **values, take=take)
        label = "report"

    design = [str(item_dir / shots.DESIGN), str(item_dir / shots.DESIGN_DIR / shots.MOCK),
              str(item_dir / shots.DESIGN_DIR / "mock-*.html")]           # and a page per screen of its own
    looks = [str(item_dir / shots.DESIGN_DIR / p) for p in (shots.LOOKS_NOTE, *shots.LOOK_PAGES)] + \
        [str(item_dir / shots.DESIGN_DIR / f"look-[1-{shots.LOOKS}]-*.html")]
    writable = ([str(progress_file), str(item_dir / "PLAN.md")] + ([str(map_file)] if drawing else [])
                if phase in ("plan", "outline") else
                [str(progress_file), str(map_file)] + ([str(item_dir / lab.GUIDE)] if arrange is not None else [])
                if phase == "map" else
                [str(item_dir / "PLAN.md")] if phase == "group" else
                [str(item_dir / lab.FORM)] if phase == "form" else
                [str(item_dir / lab.GUIDE), str(item_dir / manual.MANUAL)] if phase == "guide" else
                [str(progress_file), str(item_dir / "PLAN.md"), str(item_dir / lab.GUIDE),
                 str(item_dir / lab.CHANGE), str(map_file)] + design if phase == "change" else
                design + looks if phase == "looks" else
                design if phase == "design" else
                [str(item_dir / lab.FINAL_CHECK)] if phase == "final_check" else
                [str(item_dir / "steps" / f"{step:02d}-unstuck.md")] if phase == "unstuck" else
                [str(item_dir / "PLAN.md"), str(progress_file)] if phase == "plan_check" else
                [str(check_file)] if phase == "brief_check" else
                [str(brief), str(progress_file)] + ([str(map_file)] if map_before is not None else [])
                if brief else [str(item_dir / "*")])
    spec = claude_run.RunSpec(
        kind="execute", prompt=prompt, cwd=item_dir, tools=tools, model=model, effort=effort,
        ubuntu=bool(ubuntu), shell=bool(ubuntu), network=network,
        env_file=buildenv.prepare(item_dir, work, forms) if ubuntu else "",
        writable=writable,
        wrap_up_writable=[str(progress_file), str(item_dir / "PLAN.md"), str(item_dir / council.SYNTHESIS),
                          str(item_dir / "steps" / "*")],
        protected=protected,
        wrap_up_message=("Quota wrap-up: stop working now. Write exactly where you stopped and what is "
                         "half-done under '## Notes for the next run' in PROGRESS.md, then stop."),
        deny=deny, resume=base["id"] if base else None,
        meta={"title": task.title, "slug": slug, "phase": phase, "step": step,
              "brief": brief.name if brief else "", "base": base["id"] if base else ""})
    # Which audits are current before a step, so the runner can pin the ones the step updates.
    audit_before = audits.snapshot(work) if phase == "step" and has_audits else None
    # A "build the whole project" step doesn't wrap up when you start using Claude: you asked it to go on.
    # An Android app's step gets the emulator, started outside the sandbox and stopped after the run.
    with emulator.running(cfg, "android" in forms, cfg["runs"]["max_run_minutes"]
                          + cfg["runs"]["wrap_up_grace_minutes"] + 10) as emu:
        if player != "claude":
            g_before = gemini.fresh_quota(STATE / "gemini_usage.json")
            res = gemini_run.run(spec, cfg, before=g_before, watch_user=False,
                                 test_wrap_after=opts.test_wrap_up_after,
                                 test_kill_after=opts.test_kill_after, player=player,
                                 read_quota=gemini.read_quota,
                                 five_cap=player_limits(cfg, settings_now, player, time.time())["five_hour_cap"])
        else:
            res = claude_run.run(spec, cfg, reading, watch_user=watch_user,
                                 test_wrap_after=opts.test_wrap_up_after, test_kill_after=opts.test_kill_after)

    stopped_early = not res.stop.startswith("finished")
    runaway = claude_run.is_runaway(res.stop)
    copy_failed = bool(base) and not res.session_id    # the base couldn't be copied: not the step's fault
    if phase == "step" and res.started and player not in (item.get("builders") or []):
        # Who worked on the code, so the final check goes to the other side (6.10).
        item["builders"] = sorted(set(item.get("builders") or []) | {player})
        lab.save_item(item_dir, item)
    if phase == "step" and lab.tick_finished_step(item_dir, step, res.started - 1):
        lab.append_note(progress_file, f"{time.strftime('%Y-%m-%d %H:%M')}: the runner ticked step {step:02d}'s box, "
                                       "which its run had marked done and reported but left unticked.")
    if base:
        settle_base(item_dir, item, base, res, copy_failed)
    progress = parse_progress(progress_file.read_text(encoding="utf-8")) if progress_file.exists() else None
    if phase == "plan":
        ok = bool(progress and progress.steps and progress.state == "ACTIVE")
    elif phase == "outline":
        ok = bool(progress and progress.steps and (item_dir / "PLAN.md").exists())
    elif phase == "form":
        ok = settle_form(item_dir, form_before, res.started, stopped_early)
    elif phase == "group":
        plan_file = item_dir / "PLAN.md"
        ok = plan_file.exists() and parse_groups(plan_file.read_text(encoding="utf-8")) is not None
    elif phase == "map":
        map_note = settle_map_run(item_dir, map_before, progress_before)
        ok = not map_note and not stopped_early
        arranged_note = settle_map_guide(item_dir, arrange, ok)
        progress = parse_progress(progress_file.read_text(encoding="utf-8"))
    elif phase == "brief":
        written = brief.exists() and brief.stat().st_size > 0 and brief.stat().st_mtime >= res.started - 1
        ok = bool(progress and (progress.state == "BLOCKED" or (written and not stopped_early)))
        lab.settle_brief(brief, draft, ok, written)
        brief_map_note = settle_brief_map(item_dir, map_before)
    elif phase == "council_revise":
        synthesis = item_dir / council.SYNTHESIS
        ok = bool(progress and progress.steps and synthesis.exists()
                  and synthesis.stat().st_mtime >= res.started - 1)
        if ok:
            council.record(item_dir, item, state="done", note="plan revised from Gemini's review")
    elif phase == "step":
        ok = bool(progress and (progress.state == "BLOCKED"
                                or any(s.n == step and s.done for s in progress.steps)))
    elif phase in ("guide", "change") or phase in LOOK_PHASES:
        ok, guide_note = (settle_guide(item_dir, res, stopped_early) if phase == "guide" else
                          settle_change(item_dir, item, res, stopped_early, change_before) if phase == "change" else
                          settle_look(phase, item_dir, res, stopped_early, had_design))
        if phase == "guide" and ok:                 # the visual manual written with it (SPEC.md 5.10)
            guide_note = "; ".join(n for n in (guide_note, manual.settle(item_dir, manual_before)) if n)
        progress = parse_progress(progress_file.read_text(encoding="utf-8")) if progress_file.exists() else None
        if ok and phase in DESIGN_PHASES:          # pictures of the looks, shown on the Guide book tab
            guide_note = "; ".join(n for n in (guide_note, shots.design_shots(item_dir)) if n)
    elif phase == "unstuck":
        ok = (not stopped_early and unstuck_path.is_file() and unstuck_path.stat().st_size > 0
              and unstuck_path.stat().st_mtime >= res.started - 1)
        if ok:
            item["unstuck_steps"] = sorted(set(item.get("unstuck_steps") or []) | {step})
            st["attempts"][f"execute:{slug}:step:{step}"] = max(0, cfg["runs"]["max_attempts"] - 1)
    elif phase == "final_check":
        fc_file = item_dir / lab.FINAL_CHECK
        ok = (not stopped_early and fc_file.is_file() and fc_file.stat().st_size > 0
              and fc_file.stat().st_mtime >= res.started - 1)
        if ok:
            item["final_check"] = {"state": "checked", "depth": fc_depth, "at": time.time(),
                                   "note": f"Gemini finished the {fc_depth} final check"}
    elif phase in CHECK_PHASES:
        ok = not stopped_early and checked_now(check_file, check_before)
        if ok:
            lab.record_checked(item_dir, item, lab.check_key(phase, step), player, res.run_id)
    elif phase == "final_fix":
        fix_file = item_dir / lab.FINAL_FIX
        ok = (not stopped_early and fix_file.is_file() and fix_file.stat().st_size > 0
              and fix_file.stat().st_mtime >= res.started - 1)
        if ok:
            item["final_check"] = {**(item.get("final_check") or {}), "state": "done", "at": time.time(),
                                   "note": "Claude answered Gemini's final check"}
    else:
        ok = bool(progress and progress.state == "DONE" and (item_dir / "REPORT.md").exists())
    if ok and phase in ("plan", "outline") or ok and phase == "brief" and progress and progress.state != "BLOCKED":
        lab.record_written(item_dir, item, lab.check_key(phase, step), player)   # the other side checks it
    lab.commit(work, f"{label}{'' if ok else ' (unfinished)'}: {res.run_id}")
    patches = lab.export_patches(item_dir, item, step if phase == "step" else None)
    note = "" if ok else f"{label} not finished"
    if phase == "map" and not ok and map_note:
        note = map_note
    elif phase == "map" and arranged_note:
        note = "; ".join(n for n in (note, arranged_note) if n)
    elif phase in MAP_KEEPERS:                   # a broken map is put back; the run's own work stands
        note = "; ".join(n for n in (note, lab.settle_map(item_dir, map_before)) if n)
    elif phase == "brief" and brief_map_note:
        note = "; ".join(n for n in (note, brief_map_note) if n)
    if phase in MAP_KEEPERS + ("map", "brief"):  # the runs' own maps are never a change of yours
        lab.keep_answered(item_dir)
    if audit_before is not None and progress and any(s.n == step and s.done for s in progress.steps):
        # The step kept the audits of the folders it changed (prompts\audit_step.md); they describe the
        # code as just committed. One that was behind before the step stays behind: a catch-up run fixes
        # it before the next brief. (The user's decision of 2026-12-11, SPEC.md 5.8.)
        audits.repin_after_step(work, audit_before, lab.head(work))
        audits.run_script(work, "status")
    if ubuntu and res.commands and progress and any(s.n == step and s.done for s in progress.steps):
        # A step done in Ubuntu tested its own work there; the handoff says which (lab.run_status).
        item["tested_steps"] = sorted(set(item.get("tested_steps") or []) | {step})
    if (phase in ("guide", "change") or phase in LOOK_PHASES) and guide_note:
        note = guide_note
    if copy_failed:
        note = "the step couldn't start as a copy of its base conversation; the next run starts fresh"
    if phase == "report" and ok and repo and project and not item.get("result") and not item.get("branch"):
        note = hand_over_to_copy(item_dir, item, project)
    home = cfg["runs"].get("apps_home")
    if phase == "report" and ok and not repo and home and not item.get("home"):
        try:                               # its own folder, with a CLAUDE.md for the chat that runs it
            note = f"the app was copied to {lab.take_home(item_dir, item, Path(home))}"
        except Exception as e:             # noqa: BLE001  (the report is done either way)
            note = f"the app couldn't be copied to {home}: {e}"
    unreached = (claude_run.UNREACHED, gemini_run.UNREACHED)
    if not ok and stopped_early and not res.stop.startswith(unreached):  # that one did nothing
        lab.append_note(progress_file, f"{time.strftime('%Y-%m-%d %H:%M')}: run {res.run_id} was stopped "
                                       f"({res.stop}) during {label}. Check the files before continuing.")
    if ok:
        st["attempts"].pop(key, None)
    elif (not stopped_early or runaway or gemini_run.is_failure(res.stop)) and not copy_failed:
        st["attempts"][key] = st["attempts"].get(key, 0) + 1   # quota cutting a run short isn't a failure;
                                                               # a runaway or agy's own failure is
    if not res.stop.startswith(unreached):      # a run that never started changed nothing
        item["last_run"] = {"id": res.run_id, "phase": phase, "step": step, "stop": res.stop, "ok": ok,
                            "at": time.time(), "log": res.log, "shell": bool(ubuntu), "last": d.get("last"),
                            **({"player": player} if player != "claude" else {})}
    if progress and progress.state == "BLOCKED":
        # Stuck: what the run knew goes into INVESTIGATE.md, for a chat in VS Code (SPEC.md 5.8, part 6).
        try:
            investigate.write(item_dir, item, work, eff, phase=phase, step=step, last=d.get("last"), log=res.log,
                              had_shell=bool(ubuntu))
        except Exception as e:                            # noqa: BLE001  (the run's record comes first)
            note = "; ".join(n for n in (note, f"INVESTIGATE.md couldn't be written: {e}") if n)
    lab.save_item(item_dir, item)
    return {"id": res.run_id, "kind": "execute", "title": task.title, "file": f"lab/{slug}", "ok": ok,
            "note": note, "stop": res.stop, "started": res.started, "ended": res.ended,
            "usage_before": res.usage_before, "usage_after": res.usage_after, "cost_usd": res.cost_usd,
            "sandbox_enabled": res.sandbox_enabled, "denials": len(res.denials), "ubuntu": res.ubuntu,
            "rules": rules.summary(eff, bool(ubuntu)), "commands": claude_run.command_record(res.commands),
            "exit_code": res.exit_code, "reply": res.reply[:500], "log": res.log, "patches": patches,
            "model": spec.model, "effort": spec.effort, "base": ("copy" if base else "") if phase == "step" else "",
            **({"player": player} if player != "claude" else {}),
            "before": [base_record] if base_record else [],
            "state": progress.state if progress else None, "stderr": res.stderr[-500:],
            **({"forms": forms, "emulator": emu} if forms and forms != ["page"] else {})}


# The runs that design the look once the guide book is approved (lab.design_state), and every run
# that may write the design (DESIGN.md and design\): those two, and the change run.
LOOK_PHASES = ("looks", "design")
DESIGN_PHASES = LOOK_PHASES + ("change",)


def lab_protected(item_dir: Path, work: Path, allow=(), design: bool = False, map_ok: bool = False) -> list[str]:
    """Files in a lab item that no Claude run may change, whatever else it may write. The guide book
    and the change's discussion belong to the user and the runs that write them: allow names those a
    run writes. MAP.md is written only by the runs that may (map_ok); no run writes .map\\, the
    runner's records of your changes (SPEC.md 5.8).
    The design (DESIGN.md and design\\) is agreed with the user: only the runs that write it
    (design=True) may change it, and no run may touch the runner's pictures of it. The user's
    attachments are never changed by any run, nor are the idea's rules (rules.py), nor the note the
    runner writes when a run gets stuck and the answer your chat writes to it (investigate.py).
    The manual (manual.py) is written only by the guide run and the manual run, which has its own."""
    return [str(item_dir / "PROPOSAL.md"), str(item_dir / "item.json"), str(item_dir / rules.RULES_FILE),
            str(item_dir / "patches" / "*"), str(work / ".git" / "*"),
            str(item_dir / council.REVIEW), str(item_dir / ".council" / "*"),
            str(item_dir / lab.GUIDE_DIR / "*"), str(item_dir / attachments.ATTACH / "*"),
            str(item_dir / lab.MAP_DIR / "*"), str(item_dir / investigate.NOTE),
            str(item_dir / investigate.ANSWER), str(item_dir / investigate.OLD / "*"),
            buildenv.protected(item_dir)] + \
        [str(item_dir / f) for f in (lab.GUIDE, lab.CHANGE, manual.MANUAL, lab.FORM) if f not in allow] + \
        [str(item_dir / manual.META), str(item_dir / manual.ASK), str(item_dir / lab.FORM_CHOICE)] + \
        ([] if map_ok else [str(item_dir / maps.MAP)]) + \
        ([str(item_dir / shots.DESIGN_DIR / g) for g in shots.PICTURE_GLOBS] if design else
         [str(item_dir / shots.DESIGN), str(item_dir / shots.DESIGN_DIR / "*")])


def rule_change_note(eff: rules.Effective) -> str:
    """For a guide review: the idea's rules now, and how to suggest a change to them in the answer
    (rules.parse_suggestion; SPEC.md section 6)."""
    current = "\n".join(f"- {rules.LABELS[k]}: {rules.describe(k, eff)}" for k in rules.KINDS)
    tools = ("; ".join(f"`{k}` ({d['label']}: {d['about']})" for k, d in rules.TOOLS.items())
             or "none are installed in Ubuntu now, so there's no tool to add.")
    strict = (" This idea's project is strict, so the idea stays strict and has no open internet."
              if eff.project_privacy == "strict" else
              " This idea is strict, so it has no open internet." if eff.strict else "")
    return render_prompt("rule_change.md", current_rules=current, tool_list=tools, strict_note=strict)


CHECKED_RE = re.compile(r"^##\s+Checked by\b", re.MULTILINE)


def checked_now(path: Path, before: str) -> bool:
    """Whether a check run added its "## Checked by" section to the file (one more than before)."""
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    return len(CHECKED_RE.findall(text)) > len(CHECKED_RE.findall(before))


def check_prompt(phase: str, item_dir: Path, item: dict, d: dict, player: str, values: dict, has_audits: bool,
                 workdir: str, repo: bool) -> str:
    """The prompt of a check run: the other side reads a plan or brief before anything is built from it."""
    key = lab.check_key(phase, int(d.get("step") or 0))
    writer = PLAYERS.get(str((item.get("written_by") or {}).get(key) or "claude"), "Claude")
    checker = PLAYERS.get(player, "Claude")
    if writer == checker:
        writer = f"another {writer} run"
    audits_note = (f", and the audits (`{workdir}\\.claude_audits\\AUDIT_INDEX.md` and the `AUDIT.md` files it "
                   "lists), which say what the code does and where" if has_audits else "")
    if phase == "plan_check":
        return render_prompt(
            "execute_check.md", **values, what="plan", writer=writer, checker=checker, file="PLAN.md",
            also=", and in `PROGRESS.md` when a step's line changes (the same numbers and format)",
            read_list=("`PROPOSAL.md` (the user's lines under \"Your notes\" override the rest), `FORM.md` if "
                       "there is one, then `PLAN.md` and `PROGRESS.md`" + (f"; look through `{workdir}\\` for the "
                       f"existing code it changes{audits_note}" if repo else "")),
            extra_checks=("- **steps too big for one run** (over about 600 new lines with tests): split them, "
                          "keeping the numbering of `PROGRESS.md` in step; a missing checkpoint;\n"))
    return render_prompt(
        "execute_check.md", **values, what="brief", writer=writer, checker=checker,
        file=f"steps\\{d.get('brief')}", also="",
        read_list=(f"`PLAN.md` (its conventions, shared design and the sections of the steps this brief covers), "
                   f"`GUIDE.md`, the code in `{workdir}\\` these steps build on{audits_note}, then "
                   f"`steps\\{d.get('brief')}`"),
        extra_checks="- **tests** that don't try to break the step (hostile input, failure paths);\n")


def look_prompt(phase: str, item_dir: Path, values: dict) -> str:
    """The prompt of a look run: design three looks, or write the design from the one you picked."""
    folder = item_dir / shots.DESIGN_DIR
    if phase == "looks":
        started = [p for p in (shots.LOOKS_NOTE, *shots.LOOK_PAGES) if (folder / p).exists()]
        return render_prompt("execute_looks.md", **values, taste=taste.looks_note(IDEAS / "about-me.md"), looks_draft=(
            "\n**An earlier run started the looks and was cut short.** It left "
            + ", ".join(f"`design\\{p}`" for p in started) + ": read them, keep what works and finish the "
            "rest.\n" if started else ""))
    d = lab.design_record(item_dir)
    picks = lab.picked_looks(d) or [0]
    n = picks[0]

    def quoted(text) -> str:
        return "\n".join("> " + line.strip() for line in str(text or "").strip()[:3000].splitlines())

    said = "".join(f"\n- About look {k}: “{v}”" for k, v in sorted((d.get("opinions") or {}).items()) if str(v).strip())
    said = (f"\n\nWhat the user said they like or don't about each look:{said}\n\nKeep what they liked, wherever it "
            "came from, and leave out what they didn't." if said else "")
    if d.get("change"):
        task = ("You wrote `DESIGN.md` and `design\\mock.html` earlier. The user looked at the pictures of the "
                f"mock and asks for these changes:\n\n{quoted(d['change'])}\n\nChange them, and the "
                "`design\\mock-<screen>.html` pages, to match, keeping "
                "the rest of the design as it is.")
    else:
        if len(picks) > 1:
            names = ", ".join(f"`design\\look-{k}.html`" for k in picks)
            task = (f"The user ticked **looks {', '.join(map(str, picks[:-1]))} and {picks[-1]}** ({names}) "
                    "to combine them into one look"
                    + (f", and wrote:\n\n{quoted(d.get('note'))}\n\nThe note says how to combine them; do what it asks."
                       if str(d.get("note") or "").strip() else
                       ". They wrote no note on how, so take from each what makes it good, and say in `DESIGN.md` "
                       "what came from which look."))
        else:
            task = (f"The user picked **look {n}** (`design\\look-{n}.html`)"
                    + (f", and wrote:\n\n{quoted(d.get('note'))}\n\nDo what the note asks; where it takes something "
                       "from another look, read that look too." if str(d.get("note") or "").strip() else "."))
        task += (said + f"\n\nWrite `DESIGN.md` and `design\\mock.html` from it, starting the mock from a copy of "
                 f"`design\\look-{n}.html`, and a `design\\mock-<screen>.html` from each of its other screens "
                 f"(`design\\look-{n}-<screen>.html`), so every screen with a UI of its own has its mock.")
    return render_prompt("execute_design.md", **values, task=task)


def settle_look(phase: str, item_dir: Path, res, stopped_early: bool, had_design: bool) -> tuple[bool, str]:
    """After a look run: record what it settled. Returns (ok, note)."""
    folder, design = item_dir / shots.DESIGN_DIR, item_dir / shots.DESIGN
    d = lab.design_record(item_dir)

    def fresh(p: Path) -> bool:
        return p.is_file() and p.stat().st_size > 0 and p.stat().st_mtime >= res.started - 1

    if phase == "design":
        if not stopped_early and design.is_file() and (folder / shots.MOCK).is_file() and \
                (fresh(design) or fresh(folder / shots.MOCK)):
            d["written"] = time.time()
            lab.save_design_record(item_dir, d)
            return True, "the design is written from your pick and waits for your OK"
        return False, ""
    pages = [folder / p for p in (shots.LOOKS_NOTE, *shots.LOOK_PAGES)]
    if not stopped_early and all(p.is_file() and p.stat().st_size > 0 for p in pages):
        if fresh(design) and not had_design:     # the design is written from your pick, not before it
            design.unlink()
        d["offered"] = time.time()
        lab.save_design_record(item_dir, d)
        return True, f"{shots.LOOKS} looks wait for your pick"
    if not stopped_early and fresh(design):
        if "## No screens" in design.read_text(encoding="utf-8"):
            d["approved"] = time.time()           # nothing to look at: building goes on
            lab.save_design_record(item_dir, d)
            return True, "no screens, so there is no look to pick"
        d["written"] = time.time()                # a copy of a project, in its own look: for your OK
        lab.save_design_record(item_dir, d)
        return True, "the design is written in the project's own look and waits for your OK"
    if fresh(design) and not had_design:          # cut short: a half-written design must not count
        (item_dir / lab.GUIDE_DIR).mkdir(parents=True, exist_ok=True)
        os.replace(design, item_dir / lab.GUIDE_DIR / "draft-design.md")
    return False, ""


GUIDE_PARTS = """
## Part: <id>
What this part does for you; how you use it, as walkthroughs from your side; what its screens show
and what each is for; and its steps ("steps 12–16"). One section for each part listed below."""
GUIDE_FEATURES = """
## Every feature
Each feature: what it does, where you find it, how you use it, and its step numbers ("steps 12–16")."""
GUIDE_PART_LIST = """
The `## Part:` sections come last, one for each of these parts, in this order, each headed exactly
`## Part: <id>` with the id from `MAP.md`. The user reads each one in its part's panel on the Map
tab, beside its steps, so it must make sense on its own. A part that holds others may get a short
section of its own too, if there is something to say about it as a whole.
{parts}
"""


def step_numbers(numbers: list[int]) -> str:
    """[3, 4, 5, 9] -> "steps 03–05, 09"."""
    spans: list[list[int]] = []
    for n in sorted(numbers):
        if spans and n == spans[-1][1] + 1:
            spans[-1][1] = n
        else:
            spans.append([n, n])
    return ("step " if len(numbers) == 1 else "steps ") + ", ".join(
        f"{a:02d}" if a == b else f"{a:02d}–{b:02d}" for a, b in spans)


def guide_prompt(item_dir: Path, values: dict) -> str:
    """The prompt of the run that writes the guide book: around the map when there is one (SPEC.md
    5.8, part 4), with a section per part that steps build."""
    progress_file = item_dir / "PROGRESS.md"
    steps = parse_progress(progress_file.read_text(encoding="utf-8")).steps if progress_file.exists() else []
    built = sum(s.done for s in steps)
    draft = item_dir / lab.GUIDE_DIR / "draft.md"
    m = lab.item_map(item_dir)
    parts = maps.built_by(m, steps) if m else []
    return render_prompt(
        "execute_guide.md", **values,
        with_map=" with its map (the parts the user sees on the Map tab)" if parts else "",
        read_map="`MAP.md` (the product's parts, as the user sees them on the Map tab), " if m else "",
        question_part=", naming the part it is about" if parts else "",
        feature_sections=GUIDE_PARTS if parts else GUIDE_FEATURES,
        part_list=GUIDE_PART_LIST.format(parts="\n".join(f"- `{p.id}` ({p.name}): {step_numbers(ns)}"
                                                         for p, ns in parts)) if parts else "",
        built_note=(f"{built} of the {len(steps)} steps are already built: where the guide describes "
                    "something they built, read their reports in `steps\\` so you describe it as it was "
                    "actually built. " if built else ""),
        manual_part=render_prompt("guide_manual.md", file=manual.MANUAL, date=time.strftime("%Y-%m-%d"),
                                  frame=(PROMPTS / "manual_frame.html").read_text(encoding="utf-8").strip()),
        guide_draft=(f"\n**An earlier run started this guide and was cut short.** Its draft is "
                     f"`{lab.GUIDE_DIR}\\draft.md`: read it and finish it as `GUIDE.md` rather than "
                     "starting again.\n" if draft.exists() else ""))


def settle_guide(item_dir: Path, res, stopped_early: bool) -> tuple[bool, str]:
    """After the guide run: a finished guide book waits for your OK; one cut short is kept as a draft
    for the next run to finish, never as a guide to approve. Returns (ok, note)."""
    guide = item_dir / lab.GUIDE
    draft = item_dir / lab.GUIDE_DIR / "draft.md"
    written = guide.exists() and guide.stat().st_size > 0 and guide.stat().st_mtime >= res.started - 1
    if written and not stopped_early:
        lab.guide_agreed(item_dir, approved=False)
        draft.unlink(missing_ok=True)
        gaps = lab.guide_gaps(item_dir)
        return True, "the guide book is written and waits for your OK" + (
            f"; it has no section for {', '.join(gaps)}" if gaps else "")
    if written:
        draft.parent.mkdir(parents=True, exist_ok=True)
        os.replace(guide, draft)
    return False, ""


ITEM_ATTACHED = ("Say how each fits what is already built and the plan: which steps use it and how, what it "
                 "changes, and anything that conflicts with finished steps.")
PROJECT_ATTACHED = ("A screenshot often shows the problem itself. Say how each fits the project, and name in "
                    "\"What the run does\" the ones the run needs.")


def attached_note(item_dir: Path, pending: list[str], how: str = ITEM_ATTACHED) -> str:
    """For the change run: the files the user attached for this change, with their comments."""
    if not pending:
        return ""
    notes = {e["name"]: e.get("note", "") for e in attachments.load(item_dir / attachments.ATTACH)}
    lines = "\n".join(f"- `attachments\\{n}`: {' '.join((notes.get(n) or '(no comment)').split())[:1500]}"
                      for n in pending)
    return ("\n\n**The user attached files for this change** (with their comments):\n"
            f"{lines}\n\nOpen them (images and PDFs can be read too). {how} Never change the attachments.")


# The change run (SPEC.md 5.8, part 3; PRODUCT.md 3C and 10.3). It answers a map you saved, a wish,
# files you attached, or your reply, and applies the change itself or asks you first.
MAP_APPLY = ("reshape every part the change touches: its one line, the parts inside it, its connections "
             "and notes. Keep every id, even when a part is renamed. Add a part only for something new the "
             "change brings, never as a container for the change itself. Keep the user's own map changes, "
             "and name in `code:` lines the folders and files the changed steps will build where you know "
             "them. Write it in the format under \"The map\", below.")
NO_MAP = ("this work has no map yet (it gets one later), so leave the map out, and tag no step.")
TAG_RULE = (" Each step line ends with the part it builds, `(part: <id>)`, from `MAP.md`: give every new "
            "or rewritten step one; a step that reworks a part names that part, and a step for the whole "
            "project names none. A finished step's tag may change only when the part it built was removed "
            "or merged into another.")


def start_change(item_dir: Path) -> dict:
    """Before the change run: what you changed on the map goes into CHANGE.md with your words (so the
    discussion keeps it), and the files the run may change are kept (lab.snapshot), for Undo and in
    case it fails. Any earlier Undo ends here: Undo is for the last change, until anything else
    happens."""
    rec = lab.change_record(item_dir)
    if rec.pop("undo", None) is not None:
        lab.save_change_record(item_dir, rec)
    lab.drop_snapshots(item_dir)
    snap = lab.snapshot(item_dir)              # before the note, so a failed try leaves everything as it was
    changed = lab.map_changes(item_dir)
    lab.note_map_changes(item_dir, changed, time.strftime("%Y-%m-%d"))
    map_file = item_dir / maps.MAP
    return {"snapshot": snap, "plan": lab.plan_steps(item_dir), "map_changes": changed,
            "map": map_file.read_text(encoding="utf-8") if map_file.exists() else None,
            "answer": lab.last_answer(item_dir)}


def change_prompt(item_dir: Path, values: dict, eff: rules.Effective, cfg: dict, has_audits: bool,
                  workdir: str) -> str:
    """The change run's prompt: your map changes, your words (CHANGE.md), the files you attached, and
    when it must ask you first."""
    changed = lab.map_changes(item_dir)
    has_map = (item_dir / maps.MAP).exists()
    progress_file = item_dir / "PROGRESS.md"
    steps = parse_progress(progress_file.read_text(encoding="utf-8")).steps if progress_file.exists() else []
    built = sum(s.done for s in steps)
    costs = cfg["costs"]

    def pct(x) -> str:
        return f"{float(x):g}"

    return render_prompt(
        "execute_change.md", **{**values, "map_format": (PROMPTS / "map_format.md").read_text(encoding="utf-8").strip()
                                if has_map else ""},
        built=f"{built} of its {len(steps)} steps are built." if steps else "",
        map_changes=("\n".join(f"- {c['text']}" for c in changed) if changed else
                     "(nothing: the user didn't change the map)" if has_map else "(nothing: this work has no map yet)"),
        wrote=change_wrote(item_dir),
        attached=attached_note(item_dir, lab.pending_attachments(item_dir)),
        audits_read=(f" (`{workdir}\\.claude_audits\\AUDIT_INDEX.md`, then the `AUDIT.md` of the units their "
                     "`code:` lines name)" if has_audits else ""),
        step_cost=pct(costs["step"]), brief_cost=pct(costs["brief"]),
        ask_above=pct(cfg.get("change", {}).get("ask_above", 75)),
        map_apply=MAP_APPLY if has_map else NO_MAP,
        tag_rule=TAG_RULE if has_map else "",
        rule_change=rule_change_note(eff))


def settle_change(item_dir: Path, item: dict, res, stopped_early: bool, before: dict) -> tuple[bool, str]:
    """After the change run. Its answer must end with what happened:
    - "applied": it keeps the files it changed, if no finished step was touched and the map reads.
      The briefs of changed steps go aside, the answer goes to What changed, and Undo is offered.
    - "asks": only its answer counts; building waits for yours.
    - "no change": only its answer counts (a question answered); your map changes stand.
    Anything else puts every file back as it was, and the try counts as failed. Returns (ok, note)."""
    snap = before["snapshot"]
    change = item_dir / lab.CHANGE
    answer = lab.last_answer(item_dir)
    fresh = (change.exists() and change.stat().st_mtime >= res.started - 1 and bool(answer)
             and answer != before["answer"])
    result = lab.outcome(answer) if fresh and not stopped_early else ""
    plan_files = (maps.MAP, lab.GUIDE, "PLAN.md", "PROGRESS.md")

    def undone(note: str) -> tuple[bool, str]:
        lab.restore(item_dir, snap)
        lab.drop_snapshots(item_dir)
        return False, note

    if not result:
        return undone("" if stopped_early or not fresh else
                      "its answer didn't end with an Outcome line, so nothing was changed")
    rec = lab.change_record(item_dir)
    map_parts = {p for c in before["map_changes"] for p in c["parts"]}
    if result in ("asks", "no change"):
        lab.restore(item_dir, snap, plan_files)            # asking first, or answering, changes nothing else
        lab.drop_snapshots(item_dir)
        if result == "asks":
            rec["change"] = {**(rec.get("change") or {}), "state": "asks", "answered": time.time()}
            lab.save_change_record(item_dir, rec)
            return True, "Claude asks you first about your change; building waits for your answer"
        lab.keep_answered(item_dir)
        lab.archive_change(item_dir, "no change", map_changes=[c["text"] for c in before["map_changes"]],
                           parts=sorted(map_parts))
        rec["change"] = None
        rec.pop("attached", None)
        lab.save_change_record(item_dir, rec)
        return True, "Claude answered you; nothing in the plan needed to change"
    after = lab.plan_steps(item_dir)
    progress = item_dir / "PROGRESS.md"
    steps = parse_progress(progress.read_text(encoding="utf-8")).steps if progress.exists() else []
    if not steps or not lab.finished_steps_kept(before["plan"], after):
        return undone("the change would have altered finished steps, so it was undone")
    map_file = item_dir / maps.MAP
    new_map = map_file.read_text(encoding="utf-8") if map_file.exists() else None
    if new_map is not None and (found := maps.problems(new_map)):
        return undone(f"the map it wrote couldn't be read ({found[0]}), so the change was undone")
    notes = []
    if new_map is not None:
        bad = maps.tag_problems(maps.parse(new_map), steps)
        if bad:
            notes.append(bad[0] + (f" (and {len(bad) - 1} more)" if len(bad) > 1 else ""))
        if before["map"] is not None:
            try:
                map_parts |= {p for c in maps.compare(maps.parse(before["map"]), maps.parse(new_map)) for p in c["parts"]}
            except maps.MapError:
                pass
    first = {n: t.split("\n", 1)[0] for n, t in after.items()}
    rewritten = [n for n in sorted(after) if before["plan"].get(n) != after[n]]
    step_parts = {maps.part_tag(first[n]) for n in rewritten} - {""}
    lines = [f"{n:02d} {first[n][2:]}" for n in rewritten if before["plan"].get(n, "").split("\n", 1)[0] != first[n]]
    new_look = lab.asks_new_look(answer)
    moved = lab.drop_stale_briefs(item_dir, before["plan"])
    for name in moved:                                      # kept with the snapshot, for Undo
        dest = item_dir / lab.MAP_DIR / snap / "briefs" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item_dir / lab.GUIDE_DIR / "old-briefs" / name, dest)
    base = item.get("base_session")
    if base and base.get("brief") in moved:
        claude_run.drop_transcript(base.get("id", ""))
        item.pop("base_session", None)
    if (item_dir / lab.GUIDE).exists():
        lab.guide_agreed(item_dir, approved=bool(lab.guide_record(item_dir).get("approved")))
    note = "Claude applied your change" + (f"; briefs to rewrite: {', '.join(moved)}" if moved else "")
    look = ""
    if new_look:                     # a new look: three new ones, as the first time
        functions = any(not s.done and not is_look_step(s.text) for s in steps)
        look = lab.new_look(item_dir, keep_tried=not functions)
        note += "; the look starts again: three new looks " + (
            "once the new functions are built and you've tried them" if functions else "next")
    name = lab.archive_change(item_dir, "applied", map_changes=[c["text"] for c in before["map_changes"]],
                              parts=sorted(map_parts | step_parts), steps=lines[:40], briefs=moved,
                              new_look=bool(new_look))
    lab.keep_answered(item_dir)
    folder = item_dir / lab.MAP_DIR / snap
    changed_files = any(((item_dir / f).read_bytes() if (item_dir / f).is_file() else None)
                        != ((folder / f).read_bytes() if (folder / f).is_file() else None) for f in plan_files)
    rec["change"] = None
    rec.pop("attached", None)
    if changed_files or look:
        rec["undo"] = {"snapshot": snap, "record": name, "done": lab.done_count(item_dir), "look": look}
    lab.save_change_record(item_dir, rec)
    lab.drop_snapshots(item_dir, keep=snap if changed_files or look else "")
    return True, "; ".join([note, *notes])


WARM_PROMPT = "Reply with just the word ok. Don't read or write anything."


def keep_bases_warm(cfg: dict, reading, opts, titles: dict, now: float | None = None,
                    lab_dir: Path | None = None) -> list[dict]:
    """Keep each saved shared start's cache alive while its group waits (the user's choice of
    2026-12-06; SPEC.md 5.3). On the night of 2026-12-05 the pace line split the work into bursts
    about 2 hours apart, longer than the cache lives, so 6 shared starts were built for 11 steps and
    saved nothing. A copy that only replies "ok" reads the whole base from the cache, which renews it
    for another hour, for a few hundredths of a percent of a 5-hour window instead of the ~1.5% a
    rebuild costs. It goes out in the pass before the base would expire, only inside an active 5-hour
    window (a ping must never open one), and only for [runs] base_keep_warm_hours after the group's
    last step. Returns the run records of the pings sent."""
    runs_cfg, q = cfg["runs"], cfg["quota"]
    lab_dir = lab_dir or LAB
    now = time.time() if now is None else now
    five = claude_run.fresh(reading.five_hour if reading else None, now)
    seven = claude_run.fresh(reading.seven_day if reading else None, now)
    if (not runs_cfg.get("base_conversation", True) or not five or five.resets_at - now < 5 * 60
            or five.util >= q["wrap_up_at"] or (seven and seven.util >= q["weekly_ceiling"])):
        return []
    idle = runs_cfg["base_idle_minutes"] * 60
    records = []
    for item_dir in sorted(p for p in lab_dir.iterdir() if p.is_dir()) if lab_dir.exists() else []:
        item = lab.load_item(item_dir) or {}
        base = item.get("base_session")
        if not base:
            continue
        age = now - base.get("used", 0)
        if not idle - 20 * 60 <= age < idle:          # passes are 15 minutes apart: the last one in time
            continue
        if now - base.get("last_step", base.get("created", 0)) > runs_cfg["base_keep_warm_hours"] * 3600:
            continue
        progress_file = item_dir / "PROGRESS.md"
        progress = parse_progress(progress_file.read_text(encoding="utf-8")) if progress_file.exists() else None
        if not progress or progress.state != "ACTIVE" or not lab.steps_of_brief(item_dir, base["brief"]):
            continue
        eff = item_rules(item_dir, item, projects_for(opts))
        ubuntu = bool(base.get("ubuntu")) and eff.values["commands"]
        network = buildenv.network(eff, buildenv.chosen_forms(item_dir)) if ubuntu else {}
        if not same_settings(base, ubuntu, network, rules.deny_rules(eff, ubuntu)):
            claude_run.drop_transcript(base["id"])         # the idea's rules changed: no use keeping it
            item.pop("base_session", None)
            lab.save_item(item_dir, item)
            continue
        records.append(warm_base(item_dir, item, base, cfg, reading, opts,
                                 titles.get(item.get("proposal"), item_dir.name)))
    return records


def warm_base(item_dir: Path, item: dict, base: dict, cfg: dict, reading, opts, title: str) -> dict:
    """One keep-warm copy of a shared start. If it can't start, the base is dropped and rebuilt later."""
    work = lab.workdir(item_dir, item)
    m = lab.BRIEF_RE.match(base["brief"])
    first, last = (int(m.group(1)), int(m.group(2) or m.group(1))) if m else (0, 0)
    title = f"{title}: keep the shared start for steps {first:02d}-{last:02d} warm"
    ubuntu = bool(base.get("ubuntu"))     # a copy runs where its base was made, with the same settings
    spec = claude_run.RunSpec(
        kind="execute", prompt=WARM_PROMPT, cwd=item_dir, tools=PROPOSAL_TOOLS + (["Bash"] if ubuntu else []),
        model=base["model"], ubuntu=ubuntu, network=base.get("network") or {},
        effort=base.get("effort"), writable=[], wrap_up_writable=[], protected=lab_protected(item_dir, work),
        deny=list(base.get("deny") or []), resume=base["id"],
        wrap_up_message="Stop now.",
        meta={"title": title, "slug": item_dir.name, "phase": "warm", "step": first, "brief": base["brief"]})
    res = claude_run.run(spec, cfg, reading, watch_user=False)
    ok = res.stop == "finished" and bool(res.session_id)
    if ok:
        base["used"] = res.ended
        base["pings"] = base.get("pings", 0) + 1
        item["base_session"] = base
    else:
        claude_run.drop_transcript(base["id"])
        item.pop("base_session", None)
    lab.save_item(item_dir, item)
    return {"id": res.run_id, "kind": "execute", "title": title, "file": f"lab/{item_dir.name}", "ok": ok,
            "note": "" if ok else "the shared start couldn't be copied; it will be rebuilt",
            "stop": res.stop, "started": res.started, "ended": res.ended,
            "usage_before": res.usage_before, "usage_after": res.usage_after, "cost_usd": res.cost_usd,
            "exit_code": res.exit_code, "reply": res.reply[:100], "log": res.log, "model": spec.model,
            "stderr": res.stderr[-300:]}


def same_settings(base: dict, ubuntu: bool, network: dict | None, deny: list[str]) -> bool:
    """A base is copied only under the settings it was made with: the same side (Windows or Ubuntu),
    internet and deny rules. A base made before this idea's rules changed may hold what the new rules
    forbid (a file it may no longer read), so it is made again."""
    return (bool(base.get("ubuntu")) == ubuntu and (base.get("network") or {}) == (network or {})
            and list(base.get("deny") or []) == list(deny or []))


def step_base(task: Task, item_dir: Path, item: dict, work: Path, brief_name: str, model: str,
              effort: str | None, values: dict, cfg: dict, reading, opts, protected: list[str],
              deny: list[str], watch_user: bool, ubuntu: bool = False,
              network: dict | None = None) -> tuple[dict | None, dict | None]:
    """The base conversation a step starts as a copy of (SPEC.md 5.3): the saved one while its cache
    lives, else a new short run that reads the brief and its "Read first" files and replies "ready".
    The steps of the group then each fork it, so they read those files from the cache instead of
    writing them into it again: the user's idea of 2026-12-05. Returns (base or None, the base run's
    record if one ran). No base for a brief with one step left, or when [runs] base_conversation is off.
    ubuntu: the step runs inside Ubuntu's sandbox, so its base must be made there too, with the same
    tools and sandbox settings; a base made on the other side can't be copied (its transcript lives there)."""
    runs_cfg = cfg["runs"]
    brief_file = item_dir / "steps" / brief_name
    m = lab.BRIEF_RE.match(brief_name)
    if not runs_cfg.get("base_conversation", True) or not brief_file.exists() or not m:
        return None, None
    old = item.get("base_session")
    if (lab.base_usable(old, brief_name, model, effort, time.time(), runs_cfg["base_idle_minutes"],
                        brief_file.stat().st_mtime) and same_settings(old, ubuntu, network, deny)
            and claude_run.saved_transcripts(old["id"])):
        return old, None
    if old:
        claude_run.drop_transcript(old.get("id", ""))
        item.pop("base_session", None)
        lab.save_item(item_dir, item)
    if len(lab.steps_of_brief(item_dir, brief_name)) < 2:
        return None, None
    first, last = int(m.group(1)), int(m.group(2) or m.group(1))
    steps_label = f"steps {first:02d} to {last:02d}" if last > first else f"step {first:02d}"
    title = task.title.rsplit(": ", 1)[0] + f": shared start for steps {first:02d}-{last:02d}"
    commit = lab.head(work)
    spec = claude_run.RunSpec(
        kind="execute", cwd=item_dir, tools=PROPOSAL_TOOLS + (["Bash"] if ubuntu else []), model=model,
        effort=effort, ubuntu=ubuntu, network=network or {},       # shell stays off: the base only reads
        prompt=render_prompt("execute_base.md", **values, brief=brief_name, steps_label=steps_label,
                             context=lab.brief_context(item_dir, first, last)),
        writable=[], wrap_up_writable=[], protected=protected, deny=deny, persist=True,
        wrap_up_message="Quota wrap-up: stop now and reply with just the word stopped.",
        meta={"title": title, "slug": item_dir.name, "phase": "base", "step": first, "brief": brief_name})
    res = claude_run.run(spec, cfg, reading, watch_user=watch_user,
                         test_wrap_after=opts.test_wrap_up_after, test_kill_after=opts.test_kill_after)
    ok = (res.stop == "finished" and res.exit_code == 0 and bool(res.session_id)
          and bool(claude_run.saved_transcripts(res.session_id)))
    base = None
    if ok:
        base = {"id": res.session_id, "brief": brief_name, "model": model, "effort": effort, "commit": commit,
                "created": res.started, "used": res.ended, "last_step": res.ended, "steps": [], "pings": 0}
        if ubuntu:
            base.update(ubuntu=True, network=network or {})
        if deny:
            base["deny"] = list(deny)
        item["base_session"] = base
        lab.save_item(item_dir, item)
    else:
        claude_run.drop_transcript(res.session_id)
    note = "" if ok else ("cut short; the step waits for the next pass" if not res.stop.startswith("finished")
                          else "no base conversation saved; the step runs without one")
    return base, {"id": res.run_id, "kind": "execute", "title": title, "file": f"lab/{item_dir.name}",
                  "ok": ok, "note": note, "stop": res.stop, "started": res.started, "ended": res.ended,
                  "usage_before": res.usage_before, "usage_after": res.usage_after, "cost_usd": res.cost_usd,
                  "sandbox_enabled": res.sandbox_enabled, "denials": len(res.denials), "ubuntu": res.ubuntu,
                  "exit_code": res.exit_code, "reply": res.reply[:200], "log": res.log, "model": model,
                  "stderr": res.stderr[-500:]}


def settle_base(item_dir: Path, item: dict, base: dict, res, copy_failed: bool) -> None:
    """After a step that copied the base: its cache was just used, so the base lives on, unless the
    copy failed or no step of its brief is left."""
    if copy_failed or not lab.steps_of_brief(item_dir, base["brief"]):
        claude_run.drop_transcript(base["id"])
        item.pop("base_session", None)
    else:
        base["used"] = base["last_step"] = res.ended
        base["steps"] = base.get("steps", []) + [res.run_id]
        item["base_session"] = base
    lab.save_item(item_dir, item)


def brief_values(item_dir: Path, first: int, last: int, draft: Path) -> dict:
    """The parts of execute_brief.md that depend on the steps it briefs (one step or a group)."""
    progress_file = item_dir / "PROGRESS.md"
    steps = parse_progress(progress_file.read_text(encoding="utf-8")).steps if progress_file.exists() else []
    mine = [s for s in steps if first <= s.n <= last]
    previous = max((s.n for s in steps if s.n < first and (item_dir / "steps" / f"{s.n:02d}-report.md").exists()),
                   default=None)
    return {
        "steps_label": f"step {first:02d}" if last == first else f"steps {first:02d} to {last:02d}",
        "brief_file": f"steps\\{lab.brief_path(item_dir, first, last).name}",
        "step_lines": "\n".join(f"- {s.n:02d} {s.text}" for s in mine) or f"- {first:02d}",
        "previous_report": f"`steps\\{previous:02d}-report.md` (the step before) " if previous else "",
        "draft_note": (f"\n**An earlier run started this brief and was cut short.** Its draft is "
                       f"`steps\\{draft.name}`: read it first and finish it rather than starting again.\n"
                       if draft.exists() else ""),
        "context": lab.brief_context(item_dir, first, last),
    }


def projects_named(text: str, projects: dict) -> list[str]:
    """Registered projects a text names in backticks (`piano-practice`). Backticks only, so an idea
    that merely uses a common word like "council" doesn't pull in a project of that name."""
    return [name for name in projects if f"`{name.lower()}`" in text.lower()]


def project_note(named: list[str], projects: dict) -> str:
    return "".join(
        f"\n**Your code for this idea:** the registered project `{n}` at `{projects[n]['path']}`. Read "
        "it before proposing (you can read it but not change it), so the plan builds on what exists. "
        "Approved work runs in the app's own copy of it, and the user puts the result in their folder "
        "from the project's page, so say that under \"Where it lives\".\n" for n in named)


def execute_model(cfg: dict, role: str, failures: int) -> str:
    """The model for a run on approved work, by role: "plan", "brief" or "execute". Steps run on
    [models] execute (Sonnet); a step that already failed once is retried on [models] execute_retry
    (Opus): the user's choice of 2026-12-03. A run cut short by quota isn't a failure, so it
    continues on the same model."""
    models = cfg["models"]
    if role == "execute" and failures >= 1 and models.get("execute_retry"):
        return models["execute_retry"]
    return models.get(role, models["execute"])


def run_council_review(task: Task, item_dir: Path, item: dict, st: dict, key: str, cfg: dict,
                       privacy: str) -> dict:
    """The "council" phase: Gemini reviews PLAN.md through the council script (no Claude quota).
    privacy: the idea's (rules.py), which is never less strict than its project's."""
    started = time.time()
    left = cfg["runs"]["max_attempts"] - st["attempts"].get(key, 0)
    ok, note = council.run_review(item_dir, item, bool(task.data.get("accept_warnings")), privacy, left)
    state = (item.get("council") or {}).get("state")
    if state == "failed":
        st["attempts"][key] = st["attempts"].get(key, 0) + 1
    else:
        st["attempts"].pop(key, None)
    run_id = time.strftime("%Y%m%d-%H%M%S", time.localtime(started)) + "-council"
    item["last_run"] = {"id": run_id, "phase": "council", "step": 0, "stop": f"finished: {state}", "ok": ok,
                        "at": time.time()}
    lab.save_item(item_dir, item)
    return {"id": run_id, "kind": "execute", "title": task.title, "file": f"lab/{task.data['slug']}", "ok": ok,
            "note": note, "stop": f"finished: {state}", "started": started, "ended": time.time(),
            "usage_before": None, "usage_after": None, "model": "gemini (council)"}


PROPOSAL_ATTACH_USE = ("Build the proposal on them: where one shapes it (their code to start from, a screen "
                       "to match), say so in the section it shapes and name the file.")


def run_proposal_task(task: Task, cfg: dict, st: dict, reading, opts) -> dict:
    now = time.time()
    pending = [d for d in st["decisions"] if not d.get("learned")]
    block, clause = decisions_block(pending)
    projects = projects_for(opts)
    if task.kind == "propose":
        named = projects_named(task.data["line"], projects)
    elif task.kind == "revise":
        text = (PROPOSALS / task.data["proposal"]).read_text(encoding="utf-8")
        named = projects_named(text, projects)
        lives = lab.where_it_lives(text, projects)
        named += [lives] if lives and lives not in named else []
    else:
        named = []
    values = {"date": time.strftime("%Y-%m-%d"), "decisions": block, "learn_clause": clause,
              "project_note": project_note(named, projects)}
    PROPOSALS.mkdir(parents=True, exist_ok=True)
    attached = IDEAS / attachments.ATTACH
    if task.kind == "propose":
        target = PROPOSALS / task.data["file"]
        own = attachments.idea_key(task.data["line"])
        prompt = render_prompt("propose.md", line=task.data["line"], origin=task.data["origin"],
                               path=f"proposals/{target.name}", **values,
                               attachments=attachments.prompt_note(attached / own, f"{attachments.ATTACH}\\{own}",
                                                                   PROPOSAL_ATTACH_USE))
        key = f"propose:{task.data['line']}"
    elif task.kind == "revise":
        target = PROPOSALS / task.data["proposal"]
        prompt = render_prompt("revise.md", path=f"proposals/{target.name}", **values,
                               attachments=attachments.prompt_note(
                                   attached / target.stem, f"{attachments.ATTACH}\\{target.stem}",
                                   PROPOSAL_ATTACH_USE))
        key = f"revise:{target.name}"
    elif task.kind == "suggest":
        target = PROPOSALS / "_new-suggestion.md"
        target.unlink(missing_ok=True)
        prompt = render_prompt("suggest.md", path=f"proposals/{target.name}", **values)
        key = "suggest:"
    else:
        raise ValueError(f"unknown task kind {task.kind}")

    before = target.stat().st_mtime if target.exists() else None
    learned_before = LEARNED.stat().st_mtime if LEARNED.exists() else None
    spec = claude_run.RunSpec(
        kind=task.kind, prompt=prompt, cwd=IDEAS, tools=PROPOSAL_TOOLS,
        model=opts.model or cfg["models"]["proposal"], effort=opts.effort or cfg["effort"].get("proposal"),
        writable=[str(target), str(LEARNED)], wrap_up_writable=[str(target)],
        wrap_up_message=(f"Quota wrap-up: finish {target.name} as it stands (mark unfinished sections "
                         "'TODO: unfinished, quota ran out') and stop. Write nothing else."),
        add_dirs=[Path(projects[n]["path"]) for n in named],
        deny=[f"Edit({claude_run.rule_path(IDEAS / 'inbox.md')})",
              f"Edit({claude_run.rule_path(IDEAS / 'about-me.md')})"]
             + [rule for n in named for rule in lab.project_deny_rules(projects[n])])
    res = claude_run.run(spec, cfg, reading, watch_user=not opts.force)

    ok, note = False, ""
    if target.exists() and target.stat().st_mtime != before:
        proposal = parse_proposal(target.name, target.read_text(encoding="utf-8"))
        ok = proposal.status == "PROPOSED"
        note = "" if ok else f"the proposal's status is {proposal.status}, not PROPOSED"
        if ok and task.kind == "suggest":
            final = PROPOSALS / (unique_slug(slugify(proposal.title), {p.name for p in load_proposals()}) + ".md")
            os.replace(target, final)
            target = final
            st["meta"]["last_suggestion"] = now
    else:
        note = "the run didn't write the proposal"
    if ok and task.kind == "propose":
        st["inbox_map"][task.data["line"]] = {"proposal": target.name, "at": now}
        # The idea's attachments now belong to its proposal (and go with it to approved work).
        attachments.merge(attached / attachments.idea_key(task.data["line"]), attached / target.stem, move=True)
    if ok:
        st["attempts"].pop(key, None)
    else:
        st["attempts"][key] = st["attempts"].get(key, 0) + 1
    if pending and LEARNED.exists() and LEARNED.stat().st_mtime != learned_before:
        for d in pending:
            d["learned"] = True
    return {"id": res.run_id, "kind": task.kind, "title": task.title, "file": target.name, "ok": ok,
            "note": note, "stop": res.stop, "started": res.started, "ended": res.ended,
            "usage_before": res.usage_before, "usage_after": res.usage_after, "cost_usd": res.cost_usd,
            "sandbox_enabled": res.sandbox_enabled, "denials": len(res.denials),
            "exit_code": res.exit_code, "reply": res.reply[:500], "log": res.log, "model": spec.model,
            "stderr": res.stderr[-500:]}


# ---------- trigger ----------

def ubuntu_problem(cfg: dict | None, ubuntu: dict | None = None) -> str | None:
    """While build steps are meant to run in Ubuntu (SPEC.md section 6) but it isn't ready, they run on
    Windows without commands: say why and what to do. Uses the last check; never starts Ubuntu itself."""
    if not (cfg or {}).get("ubuntu", {}).get("build_steps"):
        return None
    ubuntu = wsl.cached() if ubuntu is None else ubuntu
    if not ubuntu or ubuntu.get("ready"):
        return None
    why = ubuntu.get("why") or "it hasn't been checked yet"
    fix = wsl.LOGIN_HELP if "log" in why else "Tell Claude in a chat session what this says."
    return (f"Build steps run without commands (they can't test their work) because Ubuntu isn't ready: "
            f"{why}. {fix}")


def status_problems(st: dict, runs: list[dict], problems: list[str] = (), cfg: dict | None = None) -> list[str]:
    """Alerts and health problems for "Needs you" (STATUS.md and the web UI), alerts first."""
    problems = [f"**Alert:** {a}" for a in st["meta"].get("alerts", [])] + list(problems)
    ubuntu = ubuntu_problem(cfg)
    if ubuntu:
        problems.append(ubuntu)
    try:
        problems += copy_data_problems()
    except Exception as e:                  # noqa: BLE001  (a health check must never break the page)
        problems.append(f"The copy check of strict-privacy work failed: {e}")
    beat, sessions = claude_run.read_heartbeat(), claude_run.newest_transcript()
    if sessions and (beat is None or sessions - beat > HEARTBEAT_LAG):
        problems.append(
            f"The activity hook looks broken: Claude Code sessions were active at {local(sessions)}, but "
            f"the heartbeat last fired at {local(beat)}. Idle runs still see your activity through the "
            "session files. Check the `hooks` entries in `~/.claude/settings.json` (the Python path in "
            "particular), then use Claude Code once and look here again.")
    if find_claude() is None:
        problems = problems + ["No `claude.exe` found under `.vscode\\extensions`. Is the VS Code extension installed?"]
    if runs and str(runs[-1].get("stop", "")).startswith("error"):
        problems = problems + [f"The last run failed to start: {runs[-1]['stop']}"]
    return problems


def work_items(proposals: list, lab_dir: Path = LAB) -> list[dict]:
    """One dict per lab item: slug, proposal, title, state, done, total, question, where."""
    titles = {p.name: p.title for p in proposals}
    work = []
    for slug, it in lab.load_items(lab_dir).items():
        meta = lab.load_item(lab_dir / slug) or {}
        steps = it.progress.steps if it.progress else []
        work.append({"slug": slug, "proposal": meta.get("proposal"),
                     "title": titles.get(meta.get("proposal"), slug),
                     "state": it.progress.state if it.progress else None,
                     "done": sum(s.done for s in steps), "total": len(steps),
                     "question": it.progress.question if it.progress else "",
                     "where": f"copy of {meta['project']}" if meta.get("project") else "new app",
                     "guide": it.guide, "design": it.design if it.guide == "ok" else "", "change": it.change,
                     "form": it.form, "home": meta.get("home") or ""})
    return work


def write_status(cfg: dict, st: dict, decision: Decision | None, problems: list[str], paused: bool,
                 opts=None) -> None:
    runs = read_json(STATE / "runs.json", [])
    proposals = load_proposals()
    status.write_status(status.render(cfg, load_reading(), decision, runs, proposals, load_inbox(),
                                      st["inbox_map"], st["attempts"], status_problems(st, runs, problems, cfg),
                                      paused, work=work_items(proposals), projects=check_projects(opts)))


def say(text: str) -> None:
    print(text)                                            # a no-op under pythonw.exe


def trigger(args) -> int:
    cfg = apply_settings(load_config(), read_json(SETTINGS, {}))
    paused = (ROOT / "PAUSE").exists()
    st = load_state()
    if args.status:
        write_status(cfg, st, decision_from_dict(read_json(STATE / "last_decision.json", None)), [], paused,
                     args)
        say("STATUS.md updated.")
        return 0
    if args.dry_run:
        locked = lock_holder() is not None
    else:
        record_check(args.soon or ("manual" if args.force else None))
        if not acquire_lock():
            log_decision(Decision("skip", ["another idle run is in progress"]))
            args.locked_out = True                # main() then leaves busy_until to the pass that runs
            return 0
        locked = False
        recover_lost_run()
        if not LEARNED.exists():
            write_text(LEARNED, LEARNED_HEADER)
        prune_logs(cfg["runs"]["keep_logs_days"])
    problems: list[str] = []
    decision = None
    runs_done, last_ok, last_keep_going = 0, False, False
    try:
        if not args.dry_run and not claude_run.online():
            # No internet (the user's nights): nothing can run, and a run that tried would only fail.
            # The pace line keeps rising meanwhile, so the week's share waits for the next pass online.
            decision = Decision("skip", ["no internet connection: idle runs wait until it's back"])
            log_decision(decision)
            write_json(STATE / "last_decision.json", decision_to_dict(decision))
            write_status(cfg, st, decision, problems, paused, args)
            return 0
        reading = load_reading()
        proposals, inbox = load_proposals(), load_inbox()
        seen, new_decisions = detect_decisions(proposals, st["seen"], time.time())
        if not args.dry_run:
            st["seen"], st["decisions"] = seen, st["decisions"] + new_decisions
            save_state(st)
        probed, runs_done, replanned = False, 0, False
        while True:
            paused = (ROOT / "PAUSE").exists()       # re-read: the UI's pause button acts between runs too
            # Settings too: a limit changed in the UI, "Right now" ending or night starting during a
            # long pass applies to its next run (Gemini review 12-14).
            cfg = apply_settings(load_config(), read_json(SETTINGS, {}))
            if not args.dry_run and not paused:
                ensure_copies(projects_for(args))
                ensure_lab_audits(projects_for(args))
                ensure_investigate_notes(projects_for(args))
                settle_all_results(projects_for(args))
            items = lab.load_items()
            keep_going = keep_going_slugs(proposals, items) if not args.dry_run else \
                {s for s in read_json(KEEP_GOING, {}) if isinstance(s, str)}
            tasks = plan_tasks(inbox, proposals, st["inbox_map"], st["attempts"],
                               st["meta"].get("last_suggestion"), cfg, time.time(),
                               items=items, seen=st["seen"],
                               projects=check_projects(args, cfg.get("audits", {}).get("verify_days", 30), cfg),
                               keep_going=keep_going, manuals=manual.asks(PROJECT_DATA, LAB),
                               taste_due=bool(taste.pending(IDEAS / taste.QUEUE)))
            if args.only:
                tasks = [t for t in tasks if t.kind == args.only]
            if args.target:
                tasks = [t for t in tasks if args.target in task_targets(t)]
            else:                                   # a job you name by hand is never held
                tasks, held_now = held_by_you(tasks)
            settings_now = read_json(SETTINGS, {})
            now = time.time()
            assign_players(tasks, cfg, settings_now, reading, projects_for(args), now)
            held: list[str] = [] if args.target else held_now
            if not paused:
                tasks, more = hold_player_tasks(tasks, cfg, settings_now, now, args.force)
                held += more
            tasks, skipped = skip_checks(tasks, dry_run=args.dry_run)
            for note in skipped:
                say(note)
            if skipped and not args.dry_run and not replanned:
                replanned = True                    # plan again (once a pass): the step behind the check comes next
                continue
            held += skipped
            own = is_own_window(reading, st["meta"].get("own_windows", []), now)
            decision = decide_with_players(Snapshot(now, reading, claude_run.last_activity(), tasks, paused,
                                                    locked, probed, args.force, may_start_window=may_start_windows(),
                                                    own_window=own), cfg)
            if held and decision.action == "skip":
                decision.reasons += held
            say(f"{decision.action.upper()}: " + "; ".join(decision.reasons)
                + (f"  [bypassed: {', '.join(decision.bypassed)}]" if decision.bypassed else ""))
            if args.dry_run:
                say("Candidate tasks: " + ("; ".join(f"{t.kind} '{t.title[:60]}' ~{t.cost:g}%"
                                                     for t in tasks) or "none"))
                if reading:
                    say(f"Usage reading from {local(reading.at)} ({reading.source}).")
                break
            log_decision(decision)
            write_json(STATE / "last_decision.json", decision_to_dict(decision))
            if decision.action == "probe":
                probed = True
                new, err = claude_run.probe(cfg)
                if new is None:
                    problems.append("Usage probe failed: " + err)
                    break
                reading = merge(reading, new)
                save_reading(reading)
                if decision.starts_window:
                    remember_own_window(st["meta"], reading, time.time())
                    save_state(st)
                continue
            if decision.action == "run":
                say(f"Running {decision.task.kind}: {decision.task.title[:80]} ...")
                note_task(decision.task.title)
                try:
                    record = execute(decision.task, run_config(cfg, own and not args.force), st, reading, args)
                except Exception as e:                    # noqa: BLE001  (record it; never lose a trigger)
                    record = crash_record(decision.task, e)
                    key = task_key(decision.task)
                    st["attempts"][key] = st["attempts"].get(key, 0) + 1
                runs = read_json(STATE / "runs.json", [])
                before = record.pop("before", None) or []          # a base conversation built for a step
                write_json(STATE / "runs.json", runs + before + [record])        # kept for good (costs, history)
                reading = load_reading() or reading
                proposals, inbox = load_proposals(), load_inbox()
                st["seen"], new_decisions = detect_decisions(proposals, st["seen"], time.time())
                st["decisions"] = st["decisions"] + new_decisions   # what you decided while it ran
                save_state(st)
                say(f"{'OK' if record['ok'] else 'FAILED'}: {record['file']} ({record['stop']}; "
                    f"5-hour usage {record['usage_before']} -> {record['usage_after']}){' ' + record['note'] if record['note'] else ''}")
                runs_done += 1
                last_ok, last_keep_going = record["ok"], bool(decision.task.data.get("keep_going"))
                if args.force or not record["ok"] or runs_done >= cfg["runs"]["max_runs_per_trigger"]:
                    break
                continue
            break
        if not args.dry_run and not args.force and not (ROOT / "PAUSE").exists():
            warmed = keep_bases_warm(cfg, load_reading() or reading, args,
                                     {p.name: p.title for p in proposals})
            if warmed:
                write_json(STATE / "runs.json", read_json(STATE / "runs.json", []) + warmed)
                log_decision(Decision("warm", [f"kept warm: {r['title']}" + ("" if r["ok"] else f" ({r['note']})")
                                               for r in warmed]))
        if not args.dry_run:
            write_status(cfg, st, decision, problems, paused, args)
    finally:
        if not args.dry_run:
            LOCK.unlink(missing_ok=True)
    if not args.dry_run and chain_needed(runs_done, cfg["runs"]["max_runs_per_trigger"], last_ok,
                                         last_keep_going, (ROOT / "PAUSE").exists(), args.force):
        spawn_pass()
    return 0


PLAYER_PHASES = {"council": "gemini", "final_check": "gemini"}  # jobs another quota always pays for (NEXT-PLAN 6.4/6.3)
CHECK_PHASES = ("plan_check", "brief_check")   # the other side checks a plan or a brief (2026-12-16)


def assign_players(tasks: list[Task], cfg: dict, settings: dict, reading, projects: dict,
                   now: float, lab_dir: Path = LAB, read=None) -> None:
    """Tag each task with who will run it ("claude" or "gemini", NEXT-PLAN 6.5). Gemini's quota is
    read only when a job is "balanced" (6.10)."""
    g_reading = None
    for t in tasks:
        if t.kind != "execute":
            continue
        phase = t.data.get("phase")
        if phase == "final_check":
            # The other side checks (6.10): an app Gemini helped build is checked by Claude in
            # Antigravity (Claude if its quota is spent), not by Gemini itself.
            slug = t.data.get("slug") or ""
            item = lab.load_item(lab_dir / slug) if slug and (lab_dir / slug).exists() else {}
            t.data["player"] = "agy_claude" if "gemini" in (item.get("builders") or []) else "gemini"
            continue
        if phase in PLAYER_PHASES:
            t.data["player"] = PLAYER_PHASES[phase]
            continue
        if phase in CHECK_PHASES:
            # The other side checks a plan or brief (2026-12-16): Claude's by Gemini, Gemini's by Claude.
            # Never the writer's own model: it shares its blind spots and finds little new (the user,
            # 2026-12-16), so when Gemini may not read this project the check is skipped (skip_checks).
            slug = t.data.get("slug") or ""
            item_dir = lab_dir / slug if slug else None
            item = lab.load_item(item_dir) if item_dir and item_dir.exists() else {}
            project = projects.get(item.get("project")) if item.get("kind") == "repo" else None
            eff = item_rules(item_dir, item, projects) if item else rules.effective(None)
            key = lab.check_key(phase, int(t.data.get("step") or 0))
            writer = str((item.get("written_by") or {}).get(key) or "claude")
            other = "gemini" if writer == "claude" else "claude"
            if other == "gemini" and not players.gemini_allowed(eff.values["privacy"], project):
                other, why = "skip", "strict privacy keeps Gemini out, and Claude checking Claude finds little new"
            else:
                why = f"{PLAYERS.get(other, 'Claude')} checks what {PLAYERS.get(writer, 'Claude')} wrote"
            t.data.update(player=other, player_why=why)
            continue
        job = players.job_of(phase)
        if not job:
            continue
        slug = t.data.get("slug") or ""
        item_dir = lab_dir / slug if slug else None
        item = lab.load_item(item_dir) if item_dir and item_dir.exists() else {}
        project = projects.get(item.get("project")) if item.get("kind") == "repo" else None
        eff = item_rules(item_dir, item, projects) if item else rules.effective(None)
        here = item_dir if item_dir and item_dir.exists() else None
        if g_reading is None and players.choice(job, cfg, settings, here)[0] == "balanced":
            g_reading = gemini.fresh_quota(STATE / "gemini_usage.json", now, read) or {}
        player, why = players.pick(job, cfg, settings, here, reading, privacy=eff.values["privacy"],
                                   project=project, now=now, gemini_reading=g_reading or None)
        t.data["player"] = player
        if why:
            t.data["player_why"] = why


def hold_player_tasks(tasks: list[Task], cfg: dict, settings: dict, now: float, force: bool = False,
                      read=None) -> tuple[list[Task], list[str]]:
    """The tasks that may go on, and why the rest wait: a Gemini job waits while Gemini's quota is over
    the limits you set for it (Settings, "Gemini's limits"), as Claude's runs do for Claude's. agy is
    asked for the quota only when such a job is in the list (it costs no tokens)."""
    keep, held, reading = [], [], None
    for t in tasks:
        player = t.data.get("player")
        if not player or player == "claude":
            player = PLAYER_PHASES.get(t.data.get("phase"))
        if not player or player in ("claude", "skip"):
            keep.append(t)
            continue
        if reading is None:
            reading = gemini.fresh_quota(STATE / "gemini_usage.json", now, read) or {}
        why = quota_gate(gemini.group_of(reading, player), player_limits(cfg, settings, player, now), now,
                         PLAYERS[player], force)
        if why and t.data.get("phase") in CHECK_PHASES and "weekly usage" in why:
            # A check waits out a 5-hour limit, but not Gemini's week: it is skipped, since Claude
            # checking Claude finds little new (the user, 2026-12-16).
            t.data.update(player="skip", player_why=f"{why}, and Claude checking Claude finds little new")
            keep.append(t)
        elif why and t.data.get("phase") == "final_check" and "weekly usage" in why:
            # NEXT-PLAN 6.9: a final check doesn't wait days for Gemini's week. A 5-hour limit is
            # waited out (hours); a spent week goes to Claude in Antigravity, then to Claude, who
            # still checks read-only as a reviewer.
            other = "agy_claude" if player != "agy_claude" else None
            if other and not quota_gate(gemini.group_of(reading, other), player_limits(cfg, settings, other, now),
                                        now, PLAYERS[other], force):
                t.data["player"] = other
            else:
                t.data["player"] = "claude"
            t.data["player_why"] = f"{why}, so {PLAYERS.get(t.data['player'], 'Claude')} does the final check"
            keep.append(t)
        elif why:
            held.append(f"{t.title[:60]}: waits, {why}")
        else:
            keep.append(t)
    return keep, held


def skip_checks(tasks: list[Task], lab_dir: Path = LAB, dry_run: bool = False) -> tuple[list[Task], list[str]]:
    """The checks no other model can do (assign_players or hold_player_tasks made them "skip") are recorded
    as skipped, so the build goes on from the plan or brief as written. Returns (the other tasks, notes)."""
    keep, notes = [], []
    for t in tasks:
        if t.data.get("player") != "skip":
            keep.append(t)
            continue
        why = str(t.data.get("player_why") or "no other model can check it")
        notes.append(f"{t.title[:60]}: check skipped, {why}")
        slug = t.data.get("slug") or ""
        if not dry_run and slug and (lab_dir / slug).exists():
            item_dir = lab_dir / slug
            lab.record_checked(item_dir, lab.load_item(item_dir), lab.check_key(t.data["phase"], int(t.data.get("step") or 0)),
                               "skipped", why)
    return keep, notes


def chain_needed(runs_done: int, max_runs: int, last_ok: bool, last_keep_going: bool, paused: bool,
                 force: bool) -> bool:
    """Start the next pass right away? Only when this pass stopped because of its run limit, in the
    middle of a whole-project build that is going well (the user's request of 2026-12-03). Any other
    stop (a limit, a failure, a pause, nothing to do) waits for the next 15-minute check as before."""
    return (not force and not paused and last_ok and last_keep_going and runs_done >= max_runs)


def spawn_pass() -> None:
    """A new scheduler pass, detached and windowless, outside the scheduled task's job when allowed."""
    exe = Path(python_exe()).with_name("pythonw.exe")
    exe = exe if exe.exists() else Path(python_exe())
    flags = 0x00000008 | 0x00000200 | NOWIN                    # DETACHED, NEW_PROCESS_GROUP, NO_WINDOW
    for extra in (0x01000000, 0):                              # CREATE_BREAKAWAY_FROM_JOB, if the job allows
        try:
            subprocess.Popen([str(exe), str(RUNNER / "idle_runner.py"), "--soon", "chain"], cwd=str(ROOT),
                             close_fds=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=flags | extra)
            return
        except OSError:
            continue


def main() -> int:
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--once", action="store_true", help="one trigger (the default)")
    parser.add_argument("--dry-run", action="store_true", help="print the decision; change nothing")
    parser.add_argument("--force", action="store_true", help="manual run of one task")
    parser.add_argument("--status", action="store_true", help="only regenerate STATUS.md")
    parser.add_argument("--soon", nargs="?", const="now", metavar="WHY",
                        help="a pass started at once, not by the 15-minute scheduled task: WHY is ui (the "
                             "web UI), chain (a chained pass) or wake (logon, unlock or wake from sleep: "
                             "schedule.py's second task). Only changes how the check is recorded")
    manual = parser.add_argument_group("manual runs and testing (with --force)")
    manual.add_argument("--model", help="model for this run instead of config.toml's")
    manual.add_argument("--effort", help="effort for this run instead of config.toml's")
    manual.add_argument("--test-wrap-up-after", type=float, metavar="SECONDS",
                        help="force a quota wrap-up this many seconds into the run")
    manual.add_argument("--test-kill-after", type=float, metavar="SECONDS",
                        help="force a hard stop this many seconds into the run")
    manual.add_argument("--only", metavar="KIND",
                        help="consider only tasks of this kind (execute, revise, propose, suggest, "
                             "audit_propose, audit_setup, audit, audit_verify, map)")
    manual.add_argument("--projects", metavar="FILE",
                        help="a projects file to use instead of projects.toml (keeps tests off real projects)")
    manual.add_argument("--ubuntu", action="store_true",
                        help="a build step runs inside Ubuntu's sandbox with commands, even while "
                             "[ubuntu] build_steps is off (SPEC.md section 6)")
    manual.add_argument("--target", metavar="NAME",
                        help="only the task for this proposal file, lab item or inbox line (the web UI's "
                             "\"Do it now\" buttons)")
    parser.add_argument("--calibrate", action="store_true",
                        help="compare the cost estimates in config.toml with what runs actually used")
    args = parser.parse_args()
    if (args.model or args.effort or args.test_wrap_up_after or args.test_kill_after or args.only
            or args.projects or args.target) and not (args.force or args.dry_run):
        parser.error("--model, --effort, --only, --projects, --target and the --test options need --force "
                     "or --dry-run")
    if args.calibrate:
        return calibrate(load_config())
    try:
        code = trigger(args)
        if not (args.status or args.dry_run or getattr(args, "locked_out", False)):
            record_end(args.soon or ("manual" if args.force else None))
        return code
    except Exception:                                     # noqa: BLE001  (pythonw has no console)
        trace = LOGS / time.strftime("%Y-%m-%d") / f"{time.strftime('%Y%m%d-%H%M%S')}-trigger-crash.txt"
        write_text(trace, traceback.format_exc())
        try:
            text = (ROOT / "STATUS.md").read_text(encoding="utf-8") if (ROOT / "STATUS.md").exists() else ""
            write_text(ROOT / "STATUS.md", f"> **The scheduler crashed at {local(time.time())}.** "
                                           f"Traceback: `{trace}`\n\n" + text)
        except OSError:
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
