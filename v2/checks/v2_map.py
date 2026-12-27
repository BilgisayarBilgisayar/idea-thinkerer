"""The map of v2 itself, on the page that shows any app's map: how far each part is.

    python v2/checks/v2_map.py                 # opens http://127.0.0.1:8712 (or double-click v2\\map.cmd)

`MAP.md` holds the parts, the steps of `PLAN.md` in plain words under "## Steps", and one line under "## Now". A step is done
when its report is there (`steps\\<NN>-report.md`), so nobody ticks anything, and an open page follows by itself.

No tokens and no internet. It writes only the look you pick, in `.v2-map\\` beside v2 (git-ignored)."""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Mapping
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "checks")]

import plan_order  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.flows import maps  # noqa: E402
from thinkerer.store import files, state  # noqa: E402
from thinkerer.store.work import Step  # noqa: E402
from thinkerer.web import server, site  # noqa: E402
from thinkerer.web.views import map as mapview  # noqa: E402

PORT = 8712
APP = "idea-thinkerer"
DATA = ROOT.parent / ".v2-map"
GONE = "taken out again"            # what the plan says of a step that was built and removed
_STEP = re.compile(r"^  - (\d+): (.+)$")
_PART = re.compile(r"^- ([a-z0-9-]+)$")


def section(text: str, name: str) -> list[str]:
    found = re.search(rf"^## {name}\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    return [line for line in found[1].splitlines() if line.strip()] if found else []


def titles(text: str) -> dict[int, tuple[str, str]]:
    """(part, plain words) of each step under "## Steps"."""
    out: dict[int, tuple[str, str]] = {}
    part = ""
    for line in section(text, "Steps"):
        if found := _PART.match(line):
            part = found[1]
        elif found := _STEP.match(line):
            out[int(found[1])] = (part, found[2])
    return out


def planned(root: Path = ROOT) -> list[int]:
    """The steps of the plan in the order they are built, without those that were taken out again."""
    text = (root / "PLAN.md").read_text(encoding="utf-8")
    plan = plan_order.read(text)
    gone = {int(n) for n in re.findall(rf"^\| (\d+) [^\n]*{GONE}", text, re.MULTILINE)}
    steps = [int(n) for group in plan.groups.values() for n in group]
    later = [int(n) for n in plan.order]
    return [n for n in [*(s for s in steps if s not in later), *later] if n not in gone]


def steps(text: str, root: Path = ROOT) -> list[Step]:
    said = titles(text)
    return [Step(n, (root / "steps" / f"{n:02d}-report.md").is_file(), f"{said[n][1]} (part: {said[n][0]})", None)
            for n in planned(root) if n in said]


def view(ctx: Context, query: Mapping[str, str]) -> Mapping[str, object]:
    text = (ROOT / "MAP.md").read_text(encoding="utf-8")
    all_steps = steps(text)
    done = sum(step.done for step in all_steps)
    coming = next((maps.strip_tags(step.text) for step in all_steps if not step.done), "nothing, all of it is built")
    now = " ".join(section(text, "Now"))
    return {"map": mapview.map_data(text, all_steps, target=APP, kind="project", look=mapview.look_of(ctx.settings),
                                    subtitle=f"{done} of {len(all_steps)} steps built. {now} Next step: {coming}.")}


def live(ctx: Context) -> str:
    """Changes when a report, the plan or the map does."""
    there = [ROOT / "MAP.md", ROOT / "PLAN.md", ROOT / "steps"]
    return "-".join(str(path.stat().st_mtime_ns) for path in there)


def look(ctx: Context, target: str, fields: Mapping[str, object]) -> site.Done:
    if fields.get("look") in mapview.LOOKS:
        state.update_settings(ctx, {"map_look": fields["look"]})
    return site.Done("")


SITE = site.Site(views={"app": view}, actions={"map.look": look}, attach={}, live=live)


def context(data: Path = DATA) -> Context:
    """A data folder with nothing but the app's name in it, since a page belongs to an app."""
    named = data / "projects" / APP / "app.json"
    if not named.is_file():
        for name in ("ideas", "state"):
            (data / name).mkdir(parents=True, exist_ok=True)
        named.parent.mkdir(parents=True, exist_ok=True)
        files.write_text(named, json.dumps({"name": APP, "title": "Idea thinkerer v2", "kind": "built_here"}))
    return Context.load(str(data), env={})


if __name__ == "__main__":
    raise SystemExit(server.main(context, port=PORT, browser="--no-browser" not in sys.argv, site=SITE,
                                 start=f"app/{APP}?tab=map"))
