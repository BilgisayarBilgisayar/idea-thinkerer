"""PreToolUse hook for the idea thinkerer's Gemini (agy) runs: the same gate Claude's runs have.

agy loads hooks only from fixed places (~/.gemini/config/hooks.json, plugins, the workspace), not
from a run's --settings, so this hook is installed once in ~/.gemini/config/hooks.json (Windows) and
in Ubuntu's, and acts only inside a runner's run: agy's environment then has IDLE_RUNNER=1 and
IDLE_RUNNER_GATE=<the run's gate file>. In every other agy session (the user's Antigravity, the
council) it prints nothing.

In a run, with gate.json as for Claude's gate (hooks/gate.py):
  - writes (write_file, edit_file, any tool that names a file to change) only to the job's list,
    never to protected files, and only the wrap-up list once the runner calls a wrap-up
  - commands only for a job that has a shell (agy's sandbox guards them), none during a wrap-up
  - never the browser, subagents, web search, image tools or MCP; reading web pages only when the
    idea's internet rule allows some site
  - fails closed: a gate file that can't be read, or any error, refuses everything but reading
    (agy itself would ignore a crashed hook, so errors are caught and answered with a refusal)

Install: python agy_gate.py --install <hooks.json> [<python command>]  (adds or updates one named
hook, "idea-thinkerer-v2-gate", and keeps every other hook in the file).
"""
from __future__ import annotations

import json
import os
import re
import sys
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
READ_ONLY = "The idle run's gate file is missing or unreadable, so only reading is allowed."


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


def is_write(name: str) -> bool:
    return name in WRITE_TOOLS or (name not in READ_TOOLS and bool(re.search(r"write|edit|delete|move|rename|replace",
                                                                              name, re.IGNORECASE)))


def check(state: dict | None, name: str, args: dict) -> str | None:
    """None to let agy's own checks decide, or the reason for refusing."""
    if NEVER.search(name):
        return f"Idle runs don't use {name}."
    if state is None:
        return None if name in READ_TOOLS else READ_ONLY
    wrap_up = state.get("mode") == "wrap_up"
    stop = state.get("wrap_up_message") or "Quota wrap-up: save your progress and stop."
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
        return None
    if name not in READ_TOOLS and WEB.search(name) and not state.get("network"):
        return "This idea's internet rule allows no sites."
    if wrap_up and name not in READ_TOOLS:
        return stop
    return None


def decide(event: dict, env=None) -> dict | None:
    env = os.environ if env is None else env
    if not env.get("IDLE_RUNNER") or event.get("hookEventName") != "PreToolUse":
        return None
    call = event.get("toolCall") or {}
    name = str(call.get("name") or "")
    args = call.get("args") if isinstance(call.get("args"), dict) else {}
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
