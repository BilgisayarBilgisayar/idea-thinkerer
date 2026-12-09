"""Rules per idea (SANDBOX-PLAN.md part 3): what the runs on one approved idea may do.

Three layers; a later one wins where it says something:
  1. the defaults (DEFAULTS),
  2. the project's settings in projects.toml (for work on one of your registered projects): the keys
     privacy, commands, internet, sites and tools, and its deny rules (extra_deny and the project's
     own .claude\\settings.json),
  3. this idea's own changes in lab\\<slug>\\rules.json, made on its page. Runs can't change that
     file (idle_runner.lab_protected).

Some limits hold for every idea and no layer loosens them (FIXED, and clamp()): a run sees only its
own folder, never starts Windows programs, never changes the runner's files, has no keys to publish
with, and an idea is never less private than its project. Strict privacy means no open internet:
package downloads and the sites listed, or nothing.

The rules decide, for each run: whether a build step gets commands (inside Ubuntu's sandbox), its
internet, its extra tools, and which files it never reads. Those are permission deny rules, which
bind the file tools and, inside Ubuntu, commands as well: Claude Code hides the matching files from
the sandbox too, patterns included (phase0 test 8, variant "reads", 2026-12-09).
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from common import read_json, write_json

RULES_FILE = "rules.json"
KINDS = ("commands", "internet", "sites", "tools", "never_read", "privacy")
INTERNET = ("open", "packages", "none")
PRIVACY = ("normal", "strict")
DEFAULTS = {"commands": True, "internet": "open", "sites": [], "tools": [], "never_read": [], "privacy": "normal"}
PACKAGE_HOSTS = ["pypi.org", "files.pythonhosted.org", "registry.npmjs.org"]

# Tools in Ubuntu a project may use. A tool brings the sites it needs (its license check, its add-ons).
TOOLS = {
    "matlab": {"label": "MATLAB", "sites": ["mathworks.com", "*.mathworks.com"],
               "about": "MATLAB for Linux inside Ubuntu, under your license",
               "use": "MATLAB for Linux, run as `matlab -batch \"<code>\"`. Check `command -v matlab` first; if "
                      "it isn't there, write the MATLAB code untested and say so."},
}

# Runs have none of your keys or logins, so they can't publish; these refuse the commands as well.
PUBLISH_DENY = ["Bash(git push)", "Bash(git push *)", "Bash(git remote *)", "Bash(npm publish *)",
                "Bash(npm login *)", "Bash(twine upload *)", "Bash(gh *)"]

FIXED = (
    "A run sees only this idea's own folder: never the rest of your C: drive, your other projects, your "
    "Linux home, your Claude login or your keys.",
    "A run never starts Windows programs.",
    "A run never changes the runner's files here: the proposal, item.json, the guide book and its "
    "discussion, the design, the patches, your attachments, these rules, and the copy's git history.",
    "A run can't publish anything: it has none of your keys or logins, and git push and package uploads "
    "are refused.",
    "An idea is never less private than its project. Strict privacy means no open internet and no "
    "Gemini review of the plan.",
)

LABELS = {"commands": "Commands", "internet": "Internet", "sites": "Extra sites", "tools": "Extra tools",
          "never_read": "Files never read", "privacy": "Privacy"}
SITE_RE = re.compile(r"^(\*\.)?([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
PATTERN_RE = re.compile(r"^[\w.*?\-/\\\[\] ]{1,200}$")
MAX_SITES, MAX_PATTERNS, MAX_HISTORY = 30, 30, 100


class RuleError(ValueError):
    """A change that isn't allowed, with the reason in plain words."""


@dataclass
class Effective:
    values: dict                                       # kind -> value
    source: dict                                       # kind -> "default" | "project" | "idea" | "privacy"
    notes: list = field(default_factory=list)          # where a fixed limit changed what a layer asked for
    project_deny: list = field(default_factory=list)   # the project's own deny rules (an idea can't remove them)
    project_privacy: str = "normal"
    changed: dict = field(default_factory=dict)        # kind -> when this idea last changed it

    @property
    def strict(self) -> bool:
        return self.values["privacy"] == "strict"


def load(item_dir: Path | None) -> dict:
    """This idea's own changes: {"rules": {kind: value}, "history": [...]} ({} if none)."""
    data = read_json(Path(item_dir) / RULES_FILE, {}) if item_dir else {}
    return data if isinstance(data, dict) else {}


def project_layer(project: dict | None) -> dict:
    """What projects.toml says about a project's rules (only the keys it sets, and only valid values)."""
    p = project or {}
    out = {}
    if p.get("privacy") in PRIVACY:
        out["privacy"] = p["privacy"]
    if isinstance(p.get("commands"), bool):
        out["commands"] = p["commands"]
    if p.get("internet") in INTERNET:
        out["internet"] = p["internet"]
    if isinstance(p.get("sites"), list):
        out["sites"] = [s.lower() for s in map(str, p["sites"]) if SITE_RE.match(s.lower())]
    if isinstance(p.get("tools"), list):
        out["tools"] = [str(t) for t in p["tools"]]
    return out


def effective(project: dict | None, idea: dict | None = None, project_deny: list | None = None) -> Effective:
    """The rules a run on this idea gets: the three layers, then the fixed limits (clamp)."""
    values, source = dict(DEFAULTS), {k: "default" for k in KINDS}
    proj = project_layer(project)
    for k, v in proj.items():
        values[k], source[k] = v, "project"
    own = (idea or {}).get("rules") or {}
    for k in KINDS:
        if k in own and sane(k, own[k]):
            values[k], source[k] = own[k], "idea"
    changed = {}
    for h in (idea or {}).get("history") or []:
        if isinstance(h, dict) and h.get("rule") in KINDS:
            changed[h["rule"]] = h.get("at")
    eff = Effective(values, source, project_deny=list(project_deny or []),
                    project_privacy=proj.get("privacy", "normal"), changed=changed)
    clamp(eff)
    return eff


def sane(kind: str, value) -> bool:
    """A stored value of the right shape (a hand-edited rules.json may hold anything; what isn't is
    ignored, so the project's setting or the default holds)."""
    if kind == "commands":
        return isinstance(value, bool)
    if kind == "internet":
        return value in INTERNET
    if kind == "privacy":
        return value in PRIVACY
    if kind == "sites":
        return isinstance(value, list) and all(isinstance(s, str) and SITE_RE.match(s) for s in value)
    return isinstance(value, list) and all(isinstance(s, str) for s in value)


def clamp(eff: Effective) -> None:
    """The fixed limits no layer can loosen."""
    v = eff.values
    if eff.project_privacy == "strict" and v["privacy"] != "strict":
        v["privacy"], eff.source["privacy"] = "strict", "project"
        eff.notes.append("This idea works on a strict-privacy project, so it stays strict.")
    if v["privacy"] == "strict" and v["internet"] == "open":
        v["internet"] = "packages"
        if eff.source["internet"] != "default":
            eff.notes.append("Strict privacy means no open internet, so runs get package downloads and the "
                             "sites listed instead.")
        eff.source["internet"] = "privacy"
    v["tools"] = [t for t in v["tools"] if t in TOOLS]
    v["commands"] = bool(v["commands"])


def network(eff: Effective) -> dict:
    """The sandbox's internet rule for a run with commands (claude_run.RunSpec.network)."""
    v = eff.values
    if v["internet"] == "open":
        return {"allowedDomains": ["*"]}
    hosts = (PACKAGE_HOSTS if v["internet"] == "packages" else []) + list(v["sites"])
    for t in v["tools"]:
        hosts += TOOLS[t]["sites"]
    return {"allowedDomains": sorted(set(hosts)), "strictAllowlist": True}


def pattern_rules(patterns: list[str]) -> list[str]:
    """Files never read, as permission deny rules relative to the run's folder: `*.csv` covers every
    .csv in it, `data/` the whole folder, `notes/plan.txt` that one file."""
    out = []
    for p in patterns:
        p = p.replace("\\", "/").strip()
        while p.startswith(("./", "/")):
            p = p[2:] if p.startswith("./") else p[1:]
        if not p:
            continue
        if p.endswith("/"):
            p += "**"
        out.append(f"Read({p if '/' in p or p.startswith('**') else '**/' + p})")
    return out


def deny_rules(eff: Effective, commands: bool = False) -> list[str]:
    """Every deny rule of a run: the project's own, this idea's files never read, and for a run with
    commands, the publishing commands."""
    out = list(eff.project_deny) + pattern_rules(eff.values["never_read"])
    if commands:
        out += PUBLISH_DENY
    return list(dict.fromkeys(out))


def parse_list(text: str) -> list[str]:
    return [x for x in re.split(r"[\s,;]+", text or "") if x]


def validate(kind: str, value, eff: Effective) -> object:
    """A change from the page (or, later, from the conversation), checked, in its stored form.
    Raises RuleError with the reason when it isn't allowed."""
    if kind == "commands":
        if value not in ("on", "off", True, False):
            raise RuleError("Commands are either on or off.")
        return value in ("on", True)
    if kind == "internet":
        if value not in INTERNET:
            raise RuleError("The internet is open, package downloads only, or none.")
        if value == "open" and eff.strict:
            raise RuleError("A strict-privacy idea can't have the open internet. Choose package downloads "
                            "only or none, and list the sites it needs.")
        return value
    if kind == "sites":
        sites = [s.lower().strip() for s in (parse_list(value) if isinstance(value, str) else value)]
        sites = [s for s in sites if s]
        bad = [s for s in sites if not SITE_RE.match(s)]
        if bad:
            raise RuleError(f"Not a site name: {', '.join(bad[:3])}. Write names like pypi.org or "
                            "*.mathworks.com (the star covers the site's subdomains).")
        if len(sites) > MAX_SITES:
            raise RuleError(f"At most {MAX_SITES} sites; for more, open the internet.")
        return list(dict.fromkeys(sites))
    if kind == "tools":
        tools = [str(t) for t in value] if isinstance(value, (list, tuple)) else parse_list(value)
        unknown = [t for t in tools if t not in TOOLS]
        if unknown:
            raise RuleError(f"Unknown tool: {', '.join(unknown)}.")
        return list(dict.fromkeys(tools))
    if kind == "never_read":
        pats = [p.strip() for p in (value.splitlines() if isinstance(value, str) else value) if p.strip()]
        bad = [p for p in pats if not PATTERN_RE.match(p) or ".." in p or p.startswith(("~", "//"))]
        if bad:
            raise RuleError(f"Not a file pattern: {bad[0][:60]}. Write one per line, inside this idea's "
                            "folder: *.csv, data/ or notes/plan.txt.")
        if len(pats) > MAX_PATTERNS:
            raise RuleError(f"At most {MAX_PATTERNS} patterns.")
        return list(dict.fromkeys(pats))
    if kind == "privacy":
        if value not in PRIVACY:
            raise RuleError("Privacy is normal or strict.")
        if value == "normal" and eff.project_privacy == "strict":
            raise RuleError("This idea works on a strict-privacy project, so it stays strict. To change "
                            "that, change the project's privacy in projects.toml.")
        return value
    raise RuleError("Unknown rule.")


def _save(item_dir: Path, own: dict, history: list, entry: dict) -> None:
    write_json(Path(item_dir) / RULES_FILE, {"rules": own, "history": (history + [entry])[-MAX_HISTORY:]})


def change(item_dir: Path, kind: str, value, eff: Effective, by: str = "page", now: float | None = None) -> bool:
    """Save one of this idea's rules (validated first) with its history; False if nothing changed.
    Making privacy strict also takes away an open internet this idea had asked for."""
    value = validate(kind, value, eff)
    data = load(item_dir)
    own, history = dict(data.get("rules") or {}), list(data.get("history") or [])
    before = eff.values.get(kind)
    if before == value and own.get(kind) == value:
        return False
    own[kind] = value
    if kind == "privacy" and value == "strict" and own.get("internet") == "open":
        own["internet"] = "packages"
    _save(item_dir, own, history, {"at": time.time() if now is None else now, "rule": kind,
                                   "from": before, "to": value, "by": by})
    return True


def reset(item_dir: Path, kind: str, by: str = "page", now: float | None = None) -> bool:
    """Back to the project's setting or the default; False if this idea hadn't changed it."""
    data = load(item_dir)
    own, history = dict(data.get("rules") or {}), list(data.get("history") or [])
    if kind not in own:
        return False
    before = own.pop(kind)
    _save(item_dir, own, history, {"at": time.time() if now is None else now, "rule": kind,
                                   "from": before, "to": None, "by": by})
    return True


def describe(kind: str, eff: Effective) -> str:
    """A rule's value in plain words."""
    v = eff.values[kind]
    if kind == "commands":
        return ("On: build steps run tests, installs and the app inside Ubuntu's sandbox." if v else
                "Off: build steps write code without running it.")
    if kind == "internet":
        return {"open": "Open: any site.",
                "packages": "Package downloads only (PyPI and npm), and the extra sites.",
                "none": "None, apart from the extra sites."}[v]
    if kind == "sites":
        if eff.values["internet"] == "open":
            return "Not needed while the internet is open." + (f" Listed for later: {', '.join(v)}." if v else "")
        return ", ".join(v) if v else "None."
    if kind == "tools":
        return "; ".join(f"{TOOLS[t]['label']} ({TOOLS[t]['about']})" for t in v) if v else "None."
    if kind == "never_read":
        parts = [", ".join(v)] if v else []
        if eff.project_deny:
            n = len(eff.project_deny)
            parts.append(f"{'and ' if v else ''}the project's own {n} deny rule{'s' if n != 1 else ''}")
        return " ".join(parts) if parts else "None beyond the fixed limits."
    if kind == "privacy":
        return "Strict: no open internet, no Gemini review." if v == "strict" else "Normal."
    return str(v)


def summary(eff: Effective, commands: bool) -> dict:
    """What a run's record keeps about the rules it ran with (commands: it actually had them)."""
    v = eff.values
    return {"commands": bool(commands), "internet": v["internet"] if commands else "none",
            "sites": list(v["sites"]) if commands and v["internet"] != "open" else [],
            "tools": list(v["tools"]) if commands else [], "privacy": v["privacy"],
            "deny_rules": len(deny_rules(eff, commands))}


def summary_text(s) -> str:
    """One line for a run's record on the page."""
    if not isinstance(s, dict):
        return ""
    if not s.get("commands"):
        parts = ["no commands"]
    else:
        internet = {"open": "open internet", "packages": "package downloads", "none": "no internet"}.get(
            s.get("internet"), str(s.get("internet")))
        if s.get("sites"):
            internet += f" + {len(s['sites'])} site{'s' if len(s['sites']) != 1 else ''}"
        parts = ["commands in Ubuntu", internet]
        if s.get("tools"):
            parts.append(", ".join(TOOLS.get(t, {}).get("label", t) for t in s["tools"]))
    if s.get("privacy") == "strict":
        parts.append("strict privacy")
    return "; ".join(parts)
