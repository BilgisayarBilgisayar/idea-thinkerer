"""PreToolUse hook for the idea thinkerer's Gemini (agy) runs: the same gate Claude's runs have.

agy loads hooks only from fixed places (~/.gemini/config/hooks.json, plugins, the workspace), not
from a run's --settings, so this hook is installed once in ~/.gemini/config/hooks.json (Windows) and
in Ubuntu's, and acts only inside a runner's run: agy's environment then has IDLE_RUNNER=1 and
IDLE_RUNNER_GATE=<the run's gate file>. In every other agy session (the user's Antigravity, the
council) it prints nothing.

In a run, with gate.json as for Claude's gate (hooks/gate.py):
  - writes (write_file, edit_file, any tool that names a file to change) only to the job's list,
    never to protected files, and only the wrap-up list once the runner calls a wrap-up
  - no read of a path the run's deny rules cover (gate.json's "never_read"): agy itself ignores a rule with a wildcard.
    The path is looked at as it was asked for and where it really is; one that can't be worked out is refused
  - commands only for a job that has a shell (agy's sandbox guards them), none during a wrap-up, and never one that asks
    to run outside the sandbox (agy offers the model `BypassSandbox`)
  - never the browser, subagents, web search, image tools or MCP; reading web pages only when the
    idea's internet rule allows some site
  - fails closed: a gate file that can't be read, or any error, refuses everything, reading too, since what may never be
    read isn't known then (agy itself would ignore a crashed hook, so errors are caught and answered with a refusal)

Install: python agy_gate.py --install <hooks.json> [<python command>]  (adds or updates one named
hook, "idea-thinkerer-v2-gate", and keeps every other hook in the file).
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate  # noqa: E402

HOOK_NAME = "idea-thinkerer-v2-gate"
WRITE_TOOLS = frozenset({"write_file", "edit_file", "multi_edit", "replace_file_content", "write_to_file",
                         "delete_file", "move_file", "rename_file"})
READ_TOOLS = frozenset({"read_file", "view_file", "list_dir", "list_directory", "find_by_name", "grep_search",
                        "codebase_search", "search_files", "glob", "update_steps"})
NEVER = re.compile(r"browser|subagent|search_web|web_search|image|mcp|execute_url", re.IGNORECASE)
WEB = re.compile(r"url|web|fetch", re.IGNORECASE)
PATH_KEYS = ("Path", "TargetFile", "AbsolutePath", "FilePath", "path", "file_path", "target_file",
             "Source", "Destination")
ONLY_WRITES = frozenset({"write_file", "write_to_file", "delete_file"})        # they show and move nothing of a file
SEARCH = re.compile(r"grep|search", re.IGNORECASE)                             # tools that show lines of many files
NAMES_A_PATH = re.compile(r"path|file|dir|folder|ur[il]|source|destination|target", re.IGNORECASE)
LEAVES_SANDBOX = re.compile(r"bypass|sandbox", re.IGNORECASE)
NOTHING = "(?!)"                    # the engine's expression for a folder in which no rule covers anything
LONGEST = 1000                      # characters of a path: a longer one could keep the expressions busy past agy's timeout
# What names no one file for sure: a control character, a path that starts with two slashes (another PC, a device), `C:x` (from
# that drive's own folder), and a colon anywhere else (`x.csv::$DATA` is x.csv, `file:///...` an address).
UNSURE = re.compile(r"[\x00-\x1f\x7f]|^[\\/]{2}|^[A-Za-z]:(?![\\/])|(?<!^[A-Za-z]):")
NO_GATE = "The idle run's gate file is missing or unreadable, so nothing is allowed."
IN_SANDBOX = "Idle runs never leave the sandbox: run the command without BypassSandbox."


def _value(v):
    """agy sometimes passes a string argument JSON-encoded a second time ("\\"C:\\\\x\\""): undo that."""
    if isinstance(v, str) and len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        try:
            inner = json.loads(v)
            if isinstance(inner, str):
                return inner
        except ValueError:
            pass
    return v


def paths(args: dict) -> list[str]:
    out = []
    for k in PATH_KEYS:
        v = _value(args.get(k))
        if isinstance(v, str) and v.strip():
            out.append(v.strip())
    return out


def texts(value, key: str = "") -> Iterator[tuple[str, object]]:
    """(its keys, the value) for everything in a call's arguments, what is inside a list or a table too."""
    value = _value(value)
    if isinstance(value, dict):
        for k, v in value.items():
            yield from texts(v, f"{key}.{k}")
    elif isinstance(value, list):
        for v in value:
            yield from texts(v, key)
    else:
        yield key, value


def leaves_sandbox(args: dict) -> bool:
    """Whether a call asks to run outside agy's sandbox: any value but a plain no."""
    return any(LEAVES_SANDBOX.search(key) and value is not None and value != 0
               and str(value).strip().lower() not in ("", "false", "0", "no", "off", "none", "null")
               for key, value in texts(args))


# ---- what the run may never read ----

def _here(path: str) -> str:
    """A path in this system's own form: /mnt/c/x is C:/x on Windows, and C:/x is /mnt/c/x in Ubuntu."""
    p = path.replace("\\", "/")
    if os.name == "nt":
        m = gate.MOUNT.match(p)
        return f"{m.group(1)}:{m.group(2) or '/'}" if m else p
    m = gate.DRIVE.match(p)
    return f"/mnt/{m.group(1).lower()}{m.group(2) or '/'}" if m else p


def _below(place: str, folder: str) -> str | None:
    """A place's path from a folder ("" for the folder itself), both as `gate.norm` writes them; None when it isn't in it."""
    if place == folder:
        return ""
    top = folder.rstrip("/") + "/"
    return place[len(top):] if place.startswith(top) else None


def _forms(place: str, folders: list[str]) -> list[str]:
    """How the expressions of one entry see a place: from its folder, or (no folder) from the disk's top, in both systems'
    forms."""
    if folders:
        return [rel for rel in (_below(place, folder) for folder in folders) if rel is not None]
    if gate.DRIVE.match(place):
        return [place[0] + place[2:], f"mnt/{place[0]}{place[2:]}"]
    return [place.lstrip("/")]


def _short_name(path: str, roots: list[str]) -> bool:
    """Whether a name on the way (in a folder of the run: below it) is Windows' short form of another one (`LONGNA~1.CSV`):
    its folder doesn't list it. `realpath` undoes these on Windows; in Ubuntu they open a file and nothing says which."""
    p = Path(path)
    for here in (p, *p.parents):
        if gate.norm(str(here)) in roots:
            return False
        if re.search(r"~\d", here.name) and here.name.casefold() not in (n.casefold() for n in os.listdir(here.parent)):
            return True
    return False


def never_read(rules: list[dict], given: str) -> str | None:
    """Why the run may not read the path it gave, or None. A relative path is taken from each of the run's folders."""
    shown = re.sub(r"[\x00-\x1f\x7f]", "?", given.strip())[:200]
    unsure = f"The gate can't tell which file {shown} is, so it is refused."
    if len(given) > LONGEST or UNSURE.search(given.strip()):
        return unsure
    folders = [_here(rule["folder"]) for rule in rules if rule["folder"]]
    entries = [([gate.norm(form) for form in (_here(rule["folder"]), os.path.realpath(_here(rule["folder"])))]
                if rule["folder"] else [], re.compile(rule["paths"], re.IGNORECASE | re.DOTALL)) for rule in rules]
    roots = [root for own, _ in entries for root in own]
    asked = _here(given.strip())
    whole = [gate.norm(asked)] if asked.startswith("/") else []             # as it is, whichever system this is
    for full in dict.fromkeys(os.path.join(base, path) for base in (os.getcwd(), *folders)
                              for path in (_here(given), asked, os.path.expanduser(asked))):
        real = os.path.realpath(full)
        ends = ("", "/") if os.path.isdir(full) else ("",)
        places = [gate.norm(full), gate.norm(real), *whole]
        if any(test.fullmatch(form + end) for own, test in entries for place in places
               for form in _forms(place, own) for end in ends):
            return f"This run may never read {shown}: go on without it."
        inside, really = (any(_below(place, root) is not None for root in roots) for place in places[:2])
        if inside and not really:
            return f"{shown} leads out of this run's folders, so it isn't read."
        if os.path.lexists(full) and _short_name(real, roots):
            return unsure
    return None


def check_read(state: dict, name: str, args: dict) -> str | None:
    """Why a call may not read what it names, or None. A gate file without "never_read" (v1's) has no such rules."""
    rules = state.get("never_read")
    if rules is None:
        return None
    if not isinstance(rules, list) or not all(isinstance(rule, dict) and isinstance(rule.get("folder"), str)
                                              and isinstance(rule.get("paths"), str) for rule in rules):
        return NO_GATE
    if is_write(name):
        given = paths(args)
    else:
        if SEARCH.search(name) and any(rule["folder"] and rule["paths"] != NOTHING for rule in rules):
            return f"{name} could show a file this run may never read: read the files you need one by one."
        given = [v for key, v in texts(args) if NAMES_A_PATH.search(key) and isinstance(v, str) and v.strip()]
        if name not in READ_TOOLS and WEB.search(name):         # a page's address isn't a path; `file:` is one
            given = [v for v in given if not re.match(r"\s*https?://", v, re.IGNORECASE)]
        if not given and name in ("read_file", "view_file"):
            return f"{name} names no file the gate can check, so it is refused."
    return next((why for why in (never_read(rules, v) for v in given) if why), None)


# ---- the answer ----

def is_write(name: str) -> bool:
    return name in WRITE_TOOLS or (name not in READ_TOOLS and bool(re.search(r"write|edit|delete|move|rename|replace",
                                                                              name, re.IGNORECASE)))


def check(state: dict | None, name: str, args: dict) -> str | None:
    """None to let agy's own checks decide, or the reason for refusing."""
    if NEVER.search(name):
        return f"Idle runs don't use {name}."
    if state is None:
        return NO_GATE
    wrap_up = state.get("mode") == "wrap_up"
    stop = state.get("wrap_up_message") or "Quota wrap-up: save your progress and stop."
    if leaves_sandbox(args):
        return IN_SANDBOX
    if name == "run_command":
        if wrap_up:
            return stop
        return None if state.get("shell") == "sandboxed" else "This job has no terminal."
    if is_write(name):
        targets = paths(args)
        if not targets:
            return f"{name} names no file the gate can check, so it is refused."
        allowed = state.get("wrap_up_writable" if wrap_up else "writable", [])
        for t in targets:
            if gate.matches(t, state.get("protected", [])):
                return "This file is managed by the runner and can't be changed by an idle run."
            if not gate.matches(t, allowed):
                return stop if wrap_up else "This idle run may only write: " + ", ".join(allowed)
        return None if name in ONLY_WRITES else check_read(state, name, args)
    if name not in READ_TOOLS and WEB.search(name) and not state.get("network"):
        return "This idea's internet rule allows no sites."
    if wrap_up and name not in READ_TOOLS:
        return stop
    return check_read(state, name, args)


def decide(event: dict, env=None) -> dict | None:
    env = os.environ if env is None else env
    if not env.get("IDLE_RUNNER") or event.get("hookEventName") != "PreToolUse":
        return None
    call = event.get("toolCall") or {}
    name = str(call.get("name") or "")
    args = {} if call.get("args") is None else call["args"]
    if not name or not isinstance(args, dict):
        return {"decision": "deny", "reason": "The gate can't read this call, so it is refused."}
    try:
        with open(env.get("IDLE_RUNNER_GATE") or "", encoding="utf-8") as f:
            state = json.load(f)
        if not isinstance(state, dict):
            state = None
    except (OSError, ValueError):
        state = None
    reason = check(state, name, args)
    return {"decision": "deny", "reason": reason} if reason else None


def _word(text: str) -> str:
    """A word of the hook's command, in double quotes when it holds a space: agy hands the command to cmd.exe (Ubuntu: its
    shell) as written, and skips a hook that fails, so an unquoted path with a space would leave runs ungated. The same
    rule as the engine's `agy.command_word` (this hook imports nothing of the engine)."""
    return f'"{text}"' if any(c.isspace() for c in text) else text


def install(hooks_file: Path, python: str) -> bool:
    """Add or update this hook in an agy hooks.json; True if the file changed."""
    try:
        data = json.loads(hooks_file.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("not an object")
    except FileNotFoundError:
        data = {}
    command = f"{_word(python)} {_word(Path(__file__).resolve().as_posix())}"
    entry = {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": command, "timeout": 10}]}]}
    if data.get(HOOK_NAME) == entry:
        return False
    data[HOOK_NAME] = entry
    hooks_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = hooks_file.with_name(hooks_file.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, hooks_file)
    return True


def installed(hooks_text: str) -> bool:
    try:
        data = json.loads(hooks_text)
    except ValueError:
        return False
    return isinstance(data, dict) and "agy_gate.py" in json.dumps(data.get(HOOK_NAME) or "")


def main() -> int:
    if len(sys.argv) >= 3 and sys.argv[1] == "--install":
        python = sys.argv[3] if len(sys.argv) > 3 else Path(sys.executable).as_posix()
        print("changed" if install(Path(os.path.expanduser(sys.argv[2])), python) else "unchanged")
        return 0
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        out = decide(event)
    except Exception:  # fail closed inside a run; stay silent outside one
        out = {"decision": "deny", "reason": "The idle run's gate failed; refused to be safe."} \
            if os.environ.get("IDLE_RUNNER") else None
    if out:
        sys.stdout.write(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
