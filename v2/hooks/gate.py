"""PreToolUse hook for idle runs: which tools and paths a run may use, and the quota wrap-up.

Usage (from the run settings, exec form): python gate.py <state\\gate.json>
gate.json: {"mode": "open" | "wrap_up", "writable": [globs], "wrap_up_writable": [globs],
            "protected": [globs, never writable], "shell_allow": [regexes for whole Bash commands],
            "shell": "sandboxed" (optional: any Bash command, for runs inside Ubuntu's sandbox),
            "wrap_up_message": str}
Fails closed: if gate.json can't be read, only reading tools are allowed.

Runs on Windows (python.exe) and inside Ubuntu (python3, for runs in its sandbox). gate.json holds
Windows paths; a run in Ubuntu names the same files /mnt/c/..., so both are compared in one form.
"""
from __future__ import annotations

import fnmatch
import json
import os
import posixpath
import re
import sys

READ_TOOLS = {"Read", "Glob", "Grep"}
WRITE_TOOLS = {"Write", "Edit", "NotebookEdit", "MultiEdit"}
SHELL_TOOLS = {"Bash", "PowerShell"}
DRIVE = re.compile(r"^([A-Za-z]):(/.*)?$")
MOUNT = re.compile(r"^/mnt/([A-Za-z])(/.*)?$")


def norm(path: str) -> str:
    """One form for C:\\a\\B and /mnt/c/a/B: c:/a/b (Windows drives ignore case)."""
    p = path.replace("\\", "/")
    if not (DRIVE.match(p) or p.startswith("/")):            # relative: to the run's folder
        p = os.getcwd().replace("\\", "/").rstrip("/") + "/" + p
    m = MOUNT.match(p)
    if m:
        p = f"{m.group(1)}:{m.group(2) or '/'}"
    if DRIVE.match(p):
        return posixpath.normpath(p).lower()
    return posixpath.normpath(p)


def matches(path: str, patterns: list[str]) -> bool:
    p = norm(path)
    return any(fnmatch.fnmatchcase(p, norm(pat)) for pat in patterns)


FORBIDDEN = (";", "&", "|", ">", "<", "`", "$(", "\n", "\r")


def check_shell(state: dict, tool: str, command: str) -> str | None:
    """Bash only, and only commands that fully match one of the run's allowed shapes.

    There is no sandbox on this machine, so this is the shell's only guard: anything that could
    chain, redirect or substitute is refused before the shapes are even looked at.
    """
    patterns = state.get("shell_allow") or []
    if not patterns:
        return "Idle runs have no shell: there is no sandbox on this machine."
    if tool != "Bash":
        return "Use the Bash tool for the allowed commands; PowerShell is not available in idle runs."
    cmd = command.strip()
    if any(bad in cmd for bad in FORBIDDEN):
        return "Only one plain command per call: no ;, &, |, redirection, backticks or $(...)."
    if any(re.fullmatch(p, cmd) for p in patterns):
        return None
    return ("This command is not on the idle run's list. Allowed: the audit_status.py status command and "
            "git rev-parse HEAD / diff / log --oneline / status --short / grep -c \"\" / ls-tree --name-only, "
            "exactly as the audit-update skill shows them.")


def check(state: dict | None, tool: str, tool_input: dict) -> str | None:
    """None to allow, or the reason for denying."""
    if state is None:
        return None if tool in READ_TOOLS else "The idle run's gate file is missing, so only reading is allowed."
    wrap_up = state.get("mode") == "wrap_up"
    if tool in WRITE_TOOLS:
        path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
        if path and matches(path, state.get("protected", [])):
            return "This file is managed by the runner and can't be changed by an idle run."
        allowed = state.get("wrap_up_writable" if wrap_up else "writable", [])
        if path and matches(path, allowed):
            return None
        if wrap_up:
            return state.get("wrap_up_message") or "Quota wrap-up: save your progress and stop."
        return "This idle run may only write: " + ", ".join(allowed)
    if tool in SHELL_TOOLS:
        if wrap_up:
            return state.get("wrap_up_message") or "Quota wrap-up: save your progress and stop."
        if state.get("shell") == "sandboxed":       # a run inside Ubuntu's sandbox, which guards it
            return None if tool == "Bash" else "Use the Bash tool; PowerShell is not available here."
        return check_shell(state, tool, str(tool_input.get("command", "")))
    if wrap_up:
        return state.get("wrap_up_message") or "Quota wrap-up: save your progress and stop."
    return None


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except ValueError:
        data = {}
    try:
        with open(sys.argv[1], encoding="utf-8") as f:
            state = json.load(f)
    except (IndexError, OSError, ValueError):
        state = None
    reason = check(state, data.get("tool_name", ""), data.get("tool_input") or {})
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
