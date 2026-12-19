"""An agy run (Gemini in Antigravity), the first part: its settings (G3 brief, step 23, call 7; SPEC 5.7, 6).

The settings give agy the same limits a Claude run has (v1's checks\\FINDINGS.md 14): its terminal sandbox pinned on, no
browser, no connectors, no access outside the workspace, the run's deny rules and protected files turned into agy's own
rule words, and the temp folder (which agy's file tool otherwise reads without asking) denied. Step 25 adds the rest of
the run. Model: v1's `gemini_run.py`, whose rules are kept exactly.

Nothing here starts a process or writes a file.
"""
from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Any

from . import wsl
from .phases import RunSpec


def _rule_path(raw: str, cwd: Path, ubuntu: bool) -> str:
    """Turn a Claude Read(...) path into an agy read_file(...) path (absolute where possible)."""
    p = raw.strip().replace("\\", "/")
    while p.endswith("/**") or p.endswith("/*"):
        p = p[:-3] if p.endswith("/**") else p[:-2]
    m = re.match(r"^//([A-Za-z])(/.*)?$", p)
    if m:
        win = f"{m.group(1).upper()}:{(m.group(2) or '/').replace('/', chr(92))}"
        return wsl.to_linux(win) if ubuntu else win
    if p.startswith("./"):
        p = p[2:]
    if "*" in p or "?" in p:
        return p
    if re.match(r"^[A-Za-z]:/", p):
        win = p.replace("/", "\\")
        return wsl.to_linux(win) if ubuntu else win
    if p.startswith("/"):
        return p if ubuntu else str((cwd / p.lstrip("/")).resolve())
    resolved = (cwd / p).resolve()
    return wsl.to_linux(resolved) if ubuntu else str(resolved)


def translate_deny(deny: list[str], cwd: Path, ubuntu: bool) -> list[str]:
    """Translate Claude permission deny rules (Read(...), Bash(...)) to agy's rules. Any other rule is dropped."""
    out: list[str] = []
    for rule in deny:
        m = re.fullmatch(r"\s*Read\((.+)\)\s*", rule)
        if m:
            out.append(f"read_file({_rule_path(m.group(1), cwd, ubuntu)})")
            continue
        m = re.fullmatch(r"\s*Bash\((.+)\)\s*", rule)
        if m:
            cmd = m.group(1).strip()
            if cmd.endswith(":*"):
                cmd = cmd[:-2].strip()
            if cmd:
                out.append(f"command({cmd})")
    return list(dict.fromkeys(out))


def protected_deny(protected: list[str], ubuntu: bool) -> list[str]:
    """Protected files as agy write_file(...) deny rules. A folder's wildcard stands for the folder; other wildcards
    are left to the gate."""
    out: list[str] = []
    for pat in protected:
        p = pat[:-2] if pat.endswith(("\\*", "/*")) else pat
        if "*" not in p and "?" not in p and p:
            target = wsl.to_linux(Path(p)) if ubuntu else str(Path(p).resolve())
            out.append(f"write_file({target})")
    return list(dict.fromkeys(out))


def temp_deny(ubuntu: bool, temp: Path | None = None) -> list[str]:
    """v1's FINDINGS 14: agy's file tool reads the temp folder without asking unless denied. `temp` is
    `tempfile.gettempdir()` unless given."""
    win_temp = Path(temp if temp is not None else tempfile.gettempdir()).resolve()
    if ubuntu:
        return ["read_file(/tmp)", f"read_file({wsl.to_linux(win_temp)})"]
    return [f"read_file({win_temp})"]


def run_settings(spec: RunSpec) -> dict[str, Any]:
    """Per-run agy settings (`--settings`, never saved to the user's agy settings; R019)."""
    deny = temp_deny(spec.ubuntu) + translate_deny(spec.deny, spec.cwd, spec.ubuntu)
    deny += protected_deny(spec.protected, spec.ubuntu)
    deny += ["unsandboxed(*)", "mcp(*)", "execute_url(*)"]     # execute_url: the browser subagent
    if not spec.shell:
        deny.append("command(*)")
    allow = [f"read_url({d})" for d in (spec.network or {}).get("allowedDomains") or [] if d]
    return {
        "enableTerminalSandbox": True,
        "toolPermission": "proceed-in-sandbox",
        "allowNonWorkspaceAccess": False,
        "permissions": {"allow": list(dict.fromkeys(allow)), "deny": list(dict.fromkeys(deny))},
    }
