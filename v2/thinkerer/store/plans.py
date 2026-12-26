"""PLAN.md's facts and promises (G6 brief, step 113): what the program's gates and the start of an app run by.

Pure: every function takes the plan's text and reads no file. Sections are found with `work.md_sections`, headings in any
case. A value a line doesn't give is empty; the plan's check (step 42) says what is missing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import work as work_store

# "- Test command: `...`", also with the label in bold
_FACT = re.compile(r"^[-*][ \t]+\**([^:\n*]+?)\**[ \t]*:\**[ \t]*(.*?)[ \t]*$", re.MULTILINE)
_TICKED = re.compile(r"`([^`\n]+)`")
_NONE = re.compile(r"none\b[\s:,.;–—-]*(.*)", re.IGNORECASE)
_START = re.compile(r"start \(([a-z]+)\)")
_AT = re.compile(r"\b(?:at|makes)\s+`?([^\s`]+)")
_PERMISSIONS = re.compile(r"\bpermissions?\s*:([^;\n]*)", re.IGNORECASE)
_PERMISSION = re.compile(r"[A-Za-z]\w*(?:\.\w+){2,}")          # a full name: android.permission.CAMERA
_PROMISE = re.compile(r"^[-*][ \t]+\**(P\d+)\**[ \t]*:\**[ \t]*(.*?)[ \t]*$", re.MULTILINE)
_JUDGED = re.compile(r"\(\s*judged by the user\s*\)", re.IGNORECASE)


@dataclass(frozen=True)
class Start:
    form: str                  # "page", "windows" or "android"
    command: str               # what to run
    at: str = ""               # the address it answers on, or the file it makes


@dataclass(frozen=True)
class Facts:
    language: str = ""
    why: str = ""
    test: str = ""
    checker: str = ""
    checker_why: str = ""      # checker "" with a reason: "none: <why>"
    starts: tuple[Start, ...] = ()
    start_why: str = ""
    packages: tuple[str, ...] = ()
    internet: str = ""
    internet_why: str = ""
    reach: str = ""
    permissions: tuple[str, ...] = ()
    keys: str = ""
    use_log: str = ""
    use_log_why: str = ""


@dataclass(frozen=True)
class Promise:
    id: str
    text: str
    judged: bool = False


def _section(plan: str, name: str) -> str:
    return next((body for heading, body in work_store.md_sections(plan) if heading.casefold() == name.casefold()), "")


def _ticked(value: str) -> str:
    found = _TICKED.search(value)
    return found[1].strip() if found else ""


def _none(value: str) -> str | None:
    """The reason of a "none: <why>"; None when the value is something else."""
    found = _NONE.match(value)
    return found[1].strip() if found else None


def facts(plan: str) -> Facts:
    lines: dict[str, str] = {}
    for label, value in _FACT.findall(_section(plan, "Build facts")):
        lines.setdefault(" ".join(label.casefold().split()), value)
    language, _, why = _section(plan, "Language").partition("\n")[0].lstrip("-* ").partition(":")

    checker = lines.get("checker", "")
    no_checker = _none(checker)
    starts: list[Start] = []
    for label, value in lines.items():
        form, command = _START.fullmatch(label), _TICKED.search(value)
        if form and command:
            at = _AT.search(value, command.end())
            starts.append(Start(form[1], command[1].strip(), at[1].rstrip(".,;)") if at else ""))

    internet, rest = "", lines.get("internet", "")
    if word := re.match(r"[A-Za-z]+", rest):
        internet, rest = word[0].lower(), rest[word.end():]
    reach = lines.get("reach", "")
    asked = lines.get("permissions", "") + " " + " ".join(_PERMISSIONS.findall(reach))

    use_log = lines.get("use log", "")
    no_log = _none(use_log)
    if no_log is None:
        use_log = _ticked(use_log) or (use_log.split() or [""])[0]
    return Facts(language=language.strip(), why=why.strip(), test=_ticked(lines.get("test command", "")),
                 checker="" if no_checker is not None else _ticked(checker), checker_why=no_checker or "",
                 starts=tuple(starts), start_why=_none(lines.get("start", "")) or "",
                 packages=tuple(_TICKED.findall(lines.get("packages", ""))), internet=internet,
                 internet_why=rest.lstrip(" :,;–—-"), reach=reach,
                 permissions=tuple(dict.fromkeys(_PERMISSION.findall(asked))), keys=lines.get("keys", ""),
                 use_log="" if no_log is not None else use_log, use_log_why=no_log or "")


def promises(plan: str) -> list[Promise]:
    """`## Promises`: "- P1: ..." lines, in order."""
    return [Promise(name, _JUDGED.sub("", text).strip(), bool(_JUDGED.search(text)))
            for name, text in _PROMISE.findall(_section(plan, "Promises"))]
