"""Rules per idea (SPEC.md section 6): what the runs on one approved idea may do.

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
the sandbox too, patterns included (checks\\FINDINGS.md test 8, variant "reads", 2026-12-09).

A rule changes on the idea's Rules tab, or from its conversation (SPEC.md section 6): Claude
ends an answer with a "### Rule change" section, the page shows it as a card, and only your click
applies it (Suggestion, check, apply, apply_to_project).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from common import read_json, write_json

RULES_FILE = "rules.json"
KINDS = ("commands", "internet", "sites", "tools", "never_read", "privacy")
INTERNET = ("open", "packages", "none")
PRIVACY = ("normal", "strict")
DEFAULTS = {"commands": True, "internet": "open", "sites": [], "tools": [], "never_read": [], "privacy": "normal"}
PACKAGE_HOSTS = ["pypi.org", "files.pythonhosted.org", "registry.npmjs.org"]

# Tools in Ubuntu a project may use. A tool brings the sites it needs (its license check, its add-ons):
#   "<key>": {"label": ..., "sites": [...], "about": <for the page>, "use": <for the step prompt>}
# None are installed now. MATLAB was tried and taken out again on 2026-12-10: its license check can't
# find this PC's card ID inside the sandbox (checks/FINDINGS.md, test 9), and you run MATLAB code on
# Windows yourself.
TOOLS: dict = {}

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
    "A strict-privacy project's data is never in a run's folder: before every run, the runner checks the "
    "copy for files the project's rules mark as data, and no run starts while it finds any.",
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


def data_patterns(deny: list[str], project_path: str = "") -> list[str]:
    """A project's data rules (its Read deny rules) as patterns relative to its own folder, for the
    copy check of a strict project (SPEC.md section 6). `Read(/raw_data/**)` and `Read(./x.m)`
    hold at the project's top ("/raw_data/**", "/x.m"), `Read(**/*.mat)` and `Read(//**/*.mat)`
    anywhere in it, a name without a / at any depth, and an absolute path where it falls inside the
    project. A folder covers its contents."""
    root = Path(project_path).as_posix().lower().rstrip("/") if project_path else ""
    if len(root) > 1 and root[1] == ":":
        root = root[0] + root[2:]                       # c:/projects/x -> c/projects/x, as in //c/projects/x
    out = []
    for r in deny:
        m = re.fullmatch(r"\s*Read\((.+)\)\s*", r)
        if not m:
            continue
        p = m.group(1).strip().replace("\\", "/")
        if p.startswith("//"):
            rest = p[2:]
            if rest.startswith("*"):
                p = rest
            elif root and rest.lower().startswith(root + "/"):
                p = "/" + rest[len(root) + 1:]
            else:
                continue                                 # elsewhere on the disk: never in a copy
        elif p.startswith("~"):
            continue
        else:
            anchored = p.startswith(("/", "./")) or "/" in p.rstrip("/")
            while p.startswith(("./", "/")):
                p = p[2:] if p.startswith("./") else p[1:]
            if anchored and not p.startswith("*"):
                p = "/" + p
        if p.endswith("/"):
            p += "**"
        if p.strip("/"):
            out.append(p)
    return list(dict.fromkeys(out))


def for_copy(deny: list[str], folder: str, copy: str) -> list[str]:
    """Deny rules that name your folder by its absolute path (`Read(//c/Projects/x/raw/**)`), given
    again for the app's copy of it (SPEC.md 5.9), after the rules as they are. Runs work in the copy,
    so a rule written for your folder must hold there too."""
    def form(p: str) -> str:
        p = Path(p).as_posix().rstrip("/")
        return ("//" + p[0].lower() + p[2:]) if len(p) > 1 and p[1] == ":" else p

    src, dst = form(folder), form(copy)
    extra = []
    for r in deny:
        m = re.fullmatch(r"\s*(\w+)\((//.+)\)\s*", r)
        if m and (m.group(2).lower() == src.lower() or m.group(2).lower().startswith(src.lower() + "/")):
            extra.append(f"{m.group(1)}({dst}{m.group(2)[len(src):]})")
    return list(dict.fromkeys(deny + extra))


def is_data(path: str, patterns: list[str]) -> bool:
    """Whether a file (relative to the project, / separators) matches one of the data patterns, the
    way gitignore matches: a pattern without a / matches the name at any depth. Case doesn't count
    (Windows' disks don't care about it either)."""
    path = path.strip("/")
    for pat in patterns:
        if "/" not in pat:
            if _glob(pat).fullmatch(path.rsplit("/", 1)[-1]):
                return True
            continue
        body = pat.lstrip("/")
        if _glob(body).fullmatch(path) or path.lower().startswith(body.lower().rstrip("/") + "/"):
            return True
    return False


def _glob(pat: str) -> re.Pattern:
    out, i = [], 0
    while i < len(pat):
        if pat.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pat.startswith("**", i):
            out.append(".*")
            i += 2
        elif pat[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pat[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pat[i]))
            i += 1
    return re.compile("".join(out), re.IGNORECASE)


def parse_list(text: str) -> list[str]:
    return [x for x in re.split(r"[\s,;]+", text or "") if x]


def validate(kind: str, value, eff: Effective) -> object:
    """A change from the page or from the conversation, checked, in its stored form.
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
        if unknown and not TOOLS:
            raise RuleError(f"Unknown tool: {', '.join(unknown)}. No extra tools are installed in Ubuntu now.")
        if unknown:
            raise RuleError(f"Unknown tool: {', '.join(unknown)}. The tools: {', '.join(TOOLS)}.")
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


# ---------- rule changes from the conversation (SPEC.md section 6) ----------
#
# You ask in an idea's conversation for something its rules don't allow ("let it reach MathWorks'
# site"). Claude's answer in GUIDE-CHANGE.md then ends with a section like
#
#   ### Rule change
#   - sites: add mathworks.com, *.mathworks.com
#   Why: the MATLAB license check needs it
#   Risk: runs can send data to MathWorks' sites
#
# The page shows it as a card with Apply and No. Only your click changes a rule: runs read web pages
# and project files, and a planted line could talk Claude into asking for more access, but text can't
# press your button. The runner checks each line first (check), in its own words says what it would
# give the runs that they don't have now (Line.risk), and shows a line it can't apply with the reason.

PROJECT_KINDS = ("commands", "internet", "sites", "tools", "privacy")    # the keys projects.toml has
LIST_KINDS = ("sites", "tools", "never_read")
NAMES = {"commands": "commands", "command": "commands", "internet": "internet", "sites": "sites",
         "site": "sites", "extra sites": "sites", "tools": "tools", "tool": "tools", "extra tools": "tools",
         "never read": "never_read", "files never read": "never_read", "privacy": "privacy"}
SECTION_RE = re.compile(r"^###[ \t]*Rule change[ \t]*:?[ \t]*\n(.*?)(?=^#{1,3}[ \t]|^\W*(?:Outcome|New look)[ \t]*:|\Z)",
                        re.MULTILINE | re.DOTALL | re.IGNORECASE)
BULLET_RE = re.compile(r"^\s*[-*][ \t]+(.*?)\s*$")
NOTE_RE = re.compile(r"^\s*(?:[-*][ \t]+)?\**(why|risk)\**[ \t]*:\**[ \t]*(.*?)\s*$", re.IGNORECASE)
MAX_LINES, MAX_NOTE = 10, 500
NOT_A_RULE = ("Not a rule that can change here. Only commands, internet, extra sites, extra tools, files never "
              "read and privacy can, and the limits that always hold never do.")


@dataclass
class Line:
    """One line of a suggested rule change."""
    text: str                                        # as Claude wrote it
    kind: str = ""
    op: str = ""                                     # "set", "add" or "remove"
    items: list = field(default_factory=list)        # set: [the value]; add, remove: what
    before: object = None                            # check() fills these in
    after: object = None
    risk: str = ""                                   # what it gives the runs that they don't have now
    error: str = ""                                  # why it can't be applied from here
    same: bool = False                               # it is already so

    @property
    def ok(self) -> bool:
        return bool(self.kind) and not self.error and not self.same


@dataclass
class Suggestion:
    lines: list
    why: str = ""                                    # Claude's words
    risk: str = ""
    key: str = ""                                    # this section, so your answer to it is remembered

    def ready(self) -> list:
        return [x for x in self.lines if x.ok]


def tool_key(name: str) -> str:
    n = name.strip().lower()
    return n if n in TOOLS else next((k for k, d in TOOLS.items() if d["label"].lower() == n), n)


def parse_line(text: str) -> Line:
    """"sites: add a.org, *.b.org", "internet: packages", "commands: off" and the like."""
    line = Line(text[:300])
    name, sep, rest = text.partition(":")
    kind = NAMES.get(" ".join(re.sub(r"[`*_]", " ", name).lower().split()))
    if not sep or not kind:
        line.error = NOT_A_RULE
        return line
    line.kind = kind
    value = rest.strip().strip("`").strip()
    if value.endswith("."):
        value = value[:-1].rstrip()
    if kind in LIST_KINDS:
        m = re.match(r"(add|remove)\b[ \t:]*(.*)$", value, re.IGNORECASE | re.DOTALL)
        if not m:
            line.error = f'Say add or remove, like "{kind}: add …".'
            return line
        line.op = m.group(1).lower()
        parts = m.group(2).split(",") if kind == "never_read" else re.split(r"[\s,;]+", m.group(2))
        line.items = [p.strip().strip("`").strip() for p in parts if p.strip().strip("`").strip()]
        if kind == "tools":
            line.items = [tool_key(t) for t in line.items]
        if not line.items:
            line.error = "It doesn't say which."
        return line
    word = value.lower()
    line.op = "set"
    if kind == "commands":
        v = {"on": True, "yes": True, "true": True, "off": False, "no": False, "false": False}.get(word)
    elif kind == "internet":
        v = ("open" if word.startswith("open") else "packages" if word.startswith("package")
             else "none" if word in ("none", "no", "off", "no internet") else None)
    else:
        v = word if word in PRIVACY else None
    if v is None:
        line.error = {"commands": "Commands are either on or off.",
                      "internet": "The internet is open, packages or none.",
                      "privacy": "Privacy is normal or strict."}[kind]
    else:
        line.items = [v]
    return line


def parse_suggestion(answer: str) -> Suggestion | None:
    """The last "### Rule change" section of one of Claude's answers, not yet checked; None without one."""
    found = list(SECTION_RE.finditer(answer or ""))
    if not found:
        return None
    body = found[-1].group(1)
    s = Suggestion([], key=hashlib.sha256(" ".join(body.split()).encode("utf-8")).hexdigest()[:16])
    note = ""
    for raw in body.splitlines():
        if not raw.strip():
            note = ""
            continue
        m = NOTE_RE.match(raw)
        if m:
            note = m.group(1).lower()
            setattr(s, note, m.group(2)[:MAX_NOTE])
            continue
        b = BULLET_RE.match(raw)
        if b:
            note = ""
            if len(s.lines) < MAX_LINES:
                s.lines.append(parse_line(b.group(1)))
            elif len(s.lines) == MAX_LINES:
                s.lines.append(Line("…", error=f"Only the first {MAX_LINES} lines are read."))
        elif note:
            setattr(s, note, (getattr(s, note) + " " + raw.strip())[:MAX_NOTE])
    return s


def _new_value(line: Line, current):
    if line.op == "set":
        return line.items[0]
    cur = list(current or [])
    items = [x.lower() for x in line.items] if line.kind == "sites" else list(line.items)
    if line.op == "add":
        return cur + [x for x in items if x not in cur]
    return [x for x in cur if x not in items]


def _risk(line: Line, values: dict) -> str:
    """In the runner's own words: what the change gives the runs that they don't have now ("" if it
    only takes something away). values: the rules just before it applies."""
    k, b, a = line.kind, line.before, line.after
    if k == "commands":
        return "Build steps will run commands (tests, installs, the app) inside Ubuntu's sandbox." if a and not b else ""
    if k == "internet":
        order = {"none": 0, "packages": 1, "open": 2}
        if order[a] <= order[b]:
            return ""
        return ("Commands could reach any site, so they could send what's in this idea's folder anywhere."
                if a == "open" else "Commands could download packages from PyPI and npm.")
    if k == "sites":
        new = [x for x in a if x not in b]
        if not new or values["internet"] == "open":
            return ""
        return f"Commands could reach {', '.join(new)}, and could send what's in this idea's folder there."
    if k == "tools":
        new = [t for t in a if t not in b]
        if not new:
            return ""
        sites = [x for t in new for x in TOOLS[t]["sites"]]
        reach = f", and commands could reach {', '.join(sites)}" if sites and values["internet"] != "open" else ""
        return f"Runs could use {', '.join(TOOLS[t]['label'] for t in new)}{reach}."
    if k == "never_read":
        gone = [p for p in b if p not in a]
        return f"Runs could read {', '.join(gone)} again." if gone else ""
    if k == "privacy" and a == "normal" and b == "strict":
        return ("The open internet becomes possible, and its plan could go to Gemini for review again if you "
                "turn that on.")
    return ""


def check(s: Suggestion, eff: Effective) -> Suggestion:
    """Each line against the idea's rules now, in order, as if the lines before it were applied: what
    it changes and what that gives the runs, or why it can't change from here."""
    work = Effective(dict(eff.values), dict(eff.source), project_deny=list(eff.project_deny),
                     project_privacy=eff.project_privacy)
    for line in s.lines:
        if not line.kind or line.error:
            continue
        before = work.values[line.kind]
        if line.kind == "never_read" and line.op == "remove":
            missing = [p for p in line.items if p not in before]
            if missing:
                line.error = (f"{missing[0]} isn't one of this idea's files never read. The project's own deny "
                              "rules can't be removed from an idea.")
                continue
        try:
            after = validate(line.kind, _new_value(line, before), work)
        except RuleError as e:
            line.error = str(e)
            continue
        line.before, line.after = before, after
        if after == before:
            line.same = True
            continue
        line.risk = _risk(line, work.values)
        work.values[line.kind] = after
        if line.kind == "privacy" and after == "strict" and work.values["internet"] == "open":
            work.values["internet"] = "packages"
    return s


def apply(item_dir: Path, s: Suggestion, project: dict | None, project_deny: list, by: str = "conversation",
          now: float | None = None) -> list[str]:
    """Your Apply: the lines check() passed go into this idea's own rules. Returns the rules changed.
    Raises RuleError if one no longer fits (its rules changed meanwhile)."""
    changed = []
    for line in s.ready():
        eff = effective(project, load(item_dir), project_deny)
        if change(item_dir, line.kind, _new_value(line, eff.values[line.kind]), eff, by=by, now=now):
            changed.append(line.kind)
    return changed


def read_project(path: Path, name: str) -> dict | None:
    with open(path, "rb") as f:
        return tomllib.load(f).get("projects", {}).get(name)


def toml_value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, list):
        return "[" + ", ".join(json.dumps(str(x)) for x in v) + "]"
    return json.dumps(str(v))


def set_project_value(path: Path, name: str, key: str, value) -> None:
    """Set one key of [projects.<name>] in projects.toml, leaving every other line and comment as it
    is. The result is read back before it replaces the file; RuleError if it doesn't come out right."""
    raw = path.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    lines = raw.replace("\r\n", "\n").split("\n")
    n = re.escape(name)
    header = re.compile(rf"^\s*\[\s*projects\s*\.\s*(?:{n}|\"{n}\"|'{n}')\s*\]\s*(#.*)?$")
    start = next((i for i, x in enumerate(lines) if header.match(x)), None)
    if start is None:
        raise RuleError(f"{name} isn't in projects.toml.")
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^\s*\[", lines[i])), len(lines))
    new = f"{key} = {toml_value(value)}"
    at = next((i for i in range(start + 1, end) if re.match(rf"^\s*{re.escape(key)}\s*=", lines[i])), None)
    if at is None:
        keys = [i for i in range(start + 1, end) if re.match(r"^\s*[A-Za-z0-9_-]+\s*=", lines[i])]
        lines.insert((keys[-1] if keys else start) + 1, new)
    else:
        stop = at
        if re.match(r"^[^=]*=\s*\[", lines[at]):          # an array may go on over several lines
            while stop < end - 1 and "]" not in lines[stop]:
                stop += 1
        old = lines[at]
        comment = ""
        if stop == at and "#" in old:                      # keep its comment, if it's really one
            head, _, tail = old.partition("#")
            try:
                tomllib.loads(head)
                comment = " " * max(1, len(head) - len(new)) + "#" + tail
            except tomllib.TOMLDecodeError:
                pass
        lines[at:stop + 1] = [new + comment]
    text = nl.join(lines)
    try:
        got = tomllib.loads(text).get("projects", {}).get(name, {}).get(key)
    except tomllib.TOMLDecodeError:
        got = None
    if got != value:
        raise RuleError("projects.toml couldn't be changed safely, so nothing was changed. Change it by hand, "
                        "or apply the change to this idea only.")
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(text.encode("utf-8"))
    os.replace(tmp, path)


def apply_to_project(path: Path, name: str, s: Suggestion, item_dir: Path, project_deny: list,
                     by: str = "conversation", now: float | None = None) -> list[str]:
    """Your "Apply to all work on <project>": each line goes into the project's settings in
    projects.toml, so every idea on it gets it, now and later; where this idea has its own value for
    that rule, that changes the same way. Files never read can't be set this way (the project's own
    .claude\\settings.json holds those). Returns the rules changed."""
    lines = s.ready()
    if any(x.kind not in PROJECT_KINDS for x in lines):
        raise RuleError("Files never read can't be set for a whole project from here: they go in the project's own "
                        ".claude\\settings.json. Apply the change to this idea only.")
    changed = []
    for line in lines:
        project = read_project(path, name)
        if project is None:
            raise RuleError(f"{name} isn't in projects.toml.")
        peff = effective(project, None, project_deny)
        value = validate(line.kind, _new_value(line, peff.values[line.kind]), peff)
        if project_layer(project).get(line.kind) != value:
            set_project_value(path, name, line.kind, value)
            changed.append(line.kind)
        own = load(item_dir)
        if line.kind in (own.get("rules") or {}):
            eff = effective(read_project(path, name), own, project_deny)
            if change(item_dir, line.kind, _new_value(line, eff.values[line.kind]), eff, by=by, now=now) \
                    and line.kind not in changed:
                changed.append(line.kind)
    return changed
