"""Does every step of the plan find what it needs (RECIPE 21.2)?

    python v2/checks/plan_order.py             # v2\\PLAN.md

Reads the groups' tables, the line "Built in this order" and the table of what each step needs. A step may need a step built
before it, or a module (`flows.reads`) that is there already or that an earlier step makes. A step makes the modules its row
names as files (`flows\\form.py`).

No tokens, no internet, and nothing is written. The exit code is 1 when something is wrong."""

from __future__ import annotations

import re
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLACES = ("flows", "engine", "store", "migrate", "web", "shadow")
_GROUP = re.compile(r"^### (G\d+[a-z]?)\. ")
_ROW = re.compile(r"^\| (\d{2,3}) ([^|]+)\|([^|]*)\|(.*)$")
_FILE = re.compile(rf"\b((?:{'|'.join(PLACES)}|views)(?:\\\w+)+)\.py\b")          # `flows\form.py`; G9 writes `views\home.py` for web's
_MODULE = re.compile(rf"(?:{'|'.join(PLACES)})(?:\.\w+)+")               # `flows.reads`, `web.views.home`
_NONE = ("none", "-", "\u2014")
_ORDER = re.compile(r"^\*\*Built in this order:\*\* (.+?)\.?$", re.MULTILINE)
_NEEDS = "## Appendix: what each step needs"


@dataclass
class Plan:
    groups: dict[str, list[str]] = field(default_factory=dict)          # the steps of each group, as the table has them
    names: dict[str, str] = field(default_factory=dict)
    makes: dict[str, set[str]] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)                      # the steps still to be built
    needs: dict[str, list[str]] = field(default_factory=dict)
    odd: list[str] = field(default_factory=list)


def read(text: str) -> Plan:
    plan = Plan()
    before, _, after = text.partition(_NEEDS)
    group = ""
    for line in before.splitlines():
        if line.startswith("## "):                                      # the next part: its tables are others
            group = ""
        elif found := _GROUP.match(line):
            group = found[1]
        elif group and (row := _ROW.match(line)):
            plan.groups.setdefault(group, []).append(row[1])
            plan.names[row[1]] = row[2].strip()
            made = {name.replace("\\", ".") for name in _FILE.findall(row[3])}
            plan.makes[row[1]] = {f"web.{name}" if name.startswith("views.") else name for name in made}
    said = _ORDER.search(after)
    for part in re.split(r"[,\s]+", said[1]) if said else []:
        first, _, last = part.replace("-", "\u2013").partition("\u2013")
        steps = plan.groups.get(part) or [n for n in plan.names if last and int(first) <= int(n) <= int(last)] \
            or ([part] if part in plan.names else [])
        if not steps:
            plan.odd.append(f"the order names {part}, which is no group and no step")
        elif part.startswith("G"):                                      # a step the order names by itself isn't meant here
            alone = {n for other in re.findall(r"(?<![G\d])\d+(?:[\u2013-]\d+)?", said[1] if said else "") for n in _span(other)}
            steps = [n for n in steps if n not in alone]
        plan.order += steps
    for line in after.split("\n## ", 1)[0].splitlines():
        if row := re.match(r"^\| (\d{2,3}) ([^|]+)\|([^|]*)\|$", line):
            plan.needs[row[1]] = [x.strip(" `") for x in row[3].split(",") if x.strip() and x.strip().lower() not in _NONE]
            if row[2].strip() != plan.names.get(row[1]):
                plan.odd.append(f"step {row[1]} has another name in the table of needs")
    return plan


def _span(part: str) -> list[str]:
    first, _, last = part.replace("-", "\u2013").partition("\u2013")
    return [f"{n:02d}" for n in range(int(first), int(last or first) + 1)]


def _there(module: str) -> bool:
    return (ROOT / "thinkerer" / (module.replace(".", "/") + ".py")).is_file()


def _built(step: str) -> bool:
    return (ROOT / "steps" / f"{step}-report.md").is_file()


def problems(plan: Plan, there: Callable[[str], bool] = _there, built: Callable[[str], bool] = _built) -> list[str]:
    """What is wrong with the order, a line each. A step is built once its report is there."""
    out = list(plan.odd)
    if not plan.order:
        out.append("no order of building was found")
    out += [f"step {n} stands twice in the order" for n in sorted({n for n in plan.order if plan.order.count(n) > 1})]
    out += [f"step {n} isn't built and isn't in the order" for n in plan.names if n not in plan.order and not built(n)]
    out += [f"step {n} has a row of needs, but isn't in the plan" for n in plan.needs if n not in plan.names]
    done = {n for n in plan.names if built(n)}
    made = {m for n in done for m in plan.makes[n]}
    for step in plan.order:
        if step not in plan.needs and step not in done:
            out.append(f"step {step} has no row of what it needs")
        for need in plan.needs.get(step, []):
            if need.isdigit():
                if need not in plan.names:
                    out.append(f"step {step} needs step {need}, which isn't in the plan")
                elif need not in done:
                    out.append(f"step {step} needs step {need}, which is built later")
            elif not _MODULE.fullmatch(need):
                out.append(f"step {step} needs {need!r}, which is no step and no module")
            elif need not in made and not there(need):
                out.append(f"step {step} needs {need}, which isn't there and no earlier step makes")
        done.add(step)
        made |= plan.makes[step]
    return out


def main(argv: Sequence[str]) -> int:
    plan = read((Path(argv[0]) if argv else ROOT / "PLAN.md").read_text(encoding="utf-8-sig"))
    found = problems(plan)
    print("\n".join(found) if found else f"{len(plan.order)} steps, and each finds what it needs.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")                # type: ignore[union-attr]  # the console may not be UTF-8
    sys.exit(main(sys.argv[1:]))
