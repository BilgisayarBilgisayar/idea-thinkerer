"""What there is to do: inbox ideas, proposals and your decisions on them (SPEC.md section 5)."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from common import IDEAS, PROPOSALS, STATE, read_json
from decide import Task

SECTIONS = {"your ideas": "your idea", "gemini's suggestions": "Gemini's suggestion"}
USER_STATUSES = {"APPROVED", "REJECTED", "REVISE"}       # statuses only you set
WEEK = 7 * 24 * 3600


# ---------- parsing ----------

def parse_inbox(text: str) -> list[tuple[str, str]]:
    """(origin, line) for every "- " bullet under a known section: your ideas first, then Gemini's."""
    found: dict[str, list[str]] = {origin: [] for origin in SECTIONS.values()}
    origin = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            origin = SECTIONS.get(line[3:].strip().lower())
        elif origin and line.startswith("- ") and line[2:].strip():
            found[origin].append(line[2:].strip())
    return [(o, line) for o in SECTIONS.values() for line in found[o]]


@dataclass
class Proposal:
    name: str            # file name, e.g. "fea-teaching-sandbox.md"
    title: str
    status: str
    origin: str
    inbox_line: str
    priority: int | None
    kind: str = ""       # "" for idea proposals, "audit setup" for audit-setup proposals
    project: str = ""    # the project an audit-setup proposal is for


SETUP_KIND = "audit setup"


def _field(text: str, name: str) -> str:
    m = re.search(rf"^{name}:[ \t]*(.*)$", text, re.MULTILINE)
    return m.group(1).strip() if m else ""


def parse_proposal(name: str, text: str) -> Proposal:
    title = re.search(r"^# (.+)$", text, re.MULTILINE)
    status = (_field(text, "Status").split() or ["?"])[0].upper()
    priority = re.match(r"\d+", _field(text, "Priority"))
    return Proposal(name, title.group(1).strip() if title else name, status, _field(text, "Origin"),
                    _field(text, "Inbox line").strip('"'), int(priority.group()) if priority else None,
                    _field(text, "Kind").lower(), _field(text, "Project"))


def slugify(text: str) -> str:
    head = text.split(":")[0] if ":" in text[:80] else " ".join(text.split()[:6])
    head = re.sub(r"\(.*?\)", "", head).replace("ı", "i").replace("İ", "I")
    head = unicodedata.normalize("NFKD", head).encode("ascii", "ignore").decode()   # ç->c, ş->s, ğ->g
    slug = re.sub(r"[^a-z0-9]+", "-", head.lower()).strip("-")
    return slug[:50].rstrip("-") or "idea"


def unique_slug(slug: str, taken: set[str]) -> str:
    name, n = slug, 2
    while f"{name}.md" in taken:
        name, n = f"{slug}-{n}", n + 1
    return name


# ---------- decisions ----------

def is_test(p: Proposal) -> bool:
    """Throwaway test items (Origin: test ...) are never recorded as your decisions."""
    return p.origin.lower().startswith("test")


def teaches_nothing(p: Proposal) -> bool:
    """Decisions that say nothing about which ideas you like: test items and audit setups."""
    return is_test(p) or p.kind == SETUP_KIND


def detect_decisions(proposals: list[Proposal], seen: dict, now: float) -> tuple[dict, list[dict]]:
    """Compare statuses with the last scan. Returns the new 'seen' map and new decision records."""
    new_seen, decisions = {}, []
    for p in proposals:
        old = seen.get(p.name, {})
        entry = {"status": p.status, "since": old.get("since", now)}
        if old.get("status") != p.status:
            entry["since"] = now
            if p.status in USER_STATUSES and not teaches_nothing(p):
                decisions.append({"proposal": p.name, "title": p.title, "from": old.get("status"),
                                  "to": p.status, "at": now, "learned": False})
        new_seen[p.name] = entry
    return new_seen, decisions


# ---------- approved items in lab\ ----------

@dataclass
class Step:
    n: int
    done: bool
    text: str
    cost: float | None


@dataclass
class Progress:
    state: str                     # ACTIVE, BLOCKED or DONE
    steps: list[Step]
    question: str = ""


@dataclass
class Item:
    slug: str
    progress: Progress | None      # None until the plan run has written PROGRESS.md
    interrupted: str = ""          # why the last run on it stopped early, if it did
    needs_outline: bool = False    # planned before PLAN.md existed: an "outline" run writes it first
    council: str = ""              # Gemini review of the plan (council.phase): "", "ask", "ask_accept",
                                   # "revise" or "wait" (the privacy gate wants your OK)
    briefs: dict = field(default_factory=dict)   # step -> the brief file covering it (lab.briefs_written)
    groups: tuple = ()             # (first, last) step ranges that share one brief (PLAN.md "Brief groups")
    needs_groups: bool = False     # PLAN.md has no "Brief groups" yet: a "group" run adds them first
    guide: str = ""                # GUIDE.md (lab.guide_state): "missing", "unapproved", "ok"; "" before
                                   # the plan exists
    design: str = ""               # the look (lab.look_gate), once the next step to build is a Look step:
                                   # "try", "looks", "pick", "design", "unapproved" or "ok"; "" before
    audits: dict = field(default_factory=dict)   # the copy's audits (audits.lab_state): lists of scopes
                                   # "missing", "stale" and "unverified"; empty for finished items
    needs_map: bool = False        # planned before maps: a "map" run draws MAP.md and tags the steps
    change: str = ""               # your change (lab.change_state): "review" (the change run answers it
                                   # next), "asks" (Claude asked you first) or "" (nothing waits)
    change_key: int = 0            # which change its tries count for (lab.change_key)
    form: str = ""                 # what you get (lab.form_state), before the plan: "missing" (Claude's
                                   # opinion to write), "unchosen" (waits for your pick), "ok"; "" otherwise
    final_check: str = ""          # Gemini's final check before the report (lab.final_check_state):
                                   # "check", "fix", or "" (NEXT-PLAN 6.3)
    unstuck_steps: tuple = ()      # step numbers that already got a cross-model second opinion (NEXT-PLAN 6.3)
    last_player: str = "claude"    # who ran the last attempt ("claude", "gemini", or "agy_claude")
    last_at: float = 0.0           # when its last run was (item.json last_run.at): items take turns
    checks_due: tuple = ()         # the plan or briefs the other model checks next (lab.checks_due):
                                   # "plan", "brief-NN"

    def group_of(self, n: int) -> tuple[int, int]:
        """The steps that share a brief with step n: its group from PLAN.md, or just n."""
        return next(((a, b) for a, b in self.groups if a <= n <= b), (n, n))


# "- [x] 01 text", also tolerating a date or note before the number: "- [x] (2026-12-02) 01 text"
STEP_RE = re.compile(r"^\s*- \[([ xX])\]\s*(?:\([^)]*\)\s*|\d{4}-\d{2}-\d{2}:?\s+)?(\d+)\.?\s+(.+?)\s*$")
COST_RE = re.compile(r"about\s+(\d+(?:\.\d+)?)\s*%")


def parse_progress(text: str) -> Progress:
    state = (_field(text, "State").split() or ["ACTIVE"])[0].upper()
    steps = []
    for line in text.splitlines():
        m = STEP_RE.match(line)
        if m:
            cost = COST_RE.search(m.group(3))
            steps.append(Step(int(m.group(2)), m.group(1) != " ", m.group(3),
                              float(cost.group(1)) if cost else None))
    q = re.search(r"^## Question for you\s*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    return Progress(state, steps, q.group(1).strip() if q else "")


# The steps that style the app, last in the plan: "- [ ] 14 Look: the library and detail screens". The
# functions are built first, plainly; the user tries the app, picks one of three looks, approves the
# design, and only then are these built (the user's choice of 2026-12-09; SPEC.md 5.3).
LOOK_STEP_RE = re.compile(r"^\s*Look\s*[:\-–—]", re.IGNORECASE)


def brief_first(name: str) -> int:
    """The first step a brief covers, from its name (steps\\NN-brief.md, NN-MM-brief.md); 0 if none."""
    m = re.match(r"(\d+)(?:-\d+)?-brief\.md$", name or "")
    return int(m.group(1)) if m else 0


def is_look_step(text: str) -> bool:
    return bool(LOOK_STEP_RE.match(text))


GROUP_RE = re.compile(r"^\s*[-*]\s*\**\s*Steps?\s+(\d+)(?:\s*(?:-|–|—|to)\s*(\d+))?", re.IGNORECASE)


def parse_groups(plan_text: str) -> tuple[tuple[int, int], ...] | None:
    """PLAN.md's "## Brief groups": lines like "- Steps 03–05: why" or "- Step 06: why".
    None if the section is missing. Overlapping or backwards ranges are dropped."""
    m = re.search(r"^## Brief groups\s*\n(.*?)(?=^## |\Z)", plan_text, re.MULTILINE | re.DOTALL)
    if not m:
        return None
    groups: list[tuple[int, int]] = []
    for line in m.group(1).splitlines():
        g = GROUP_RE.match(line)
        if not g:
            continue
        a = int(g.group(1))
        b = int(g.group(2)) if g.group(2) else a
        if b >= a and all(b < x or a > y for x, y in groups):
            groups.append((a, b))
    return tuple(sorted(groups))


EFFORT_RE = re.compile(r"\(\s*effort\s*:?\s*(low|medium|high|xhigh|max)\s*\)", re.IGNORECASE)


def group_effort(plan_text: str, step: int) -> str | None:
    """The effort for the brief of step's group, if its "## Brief groups" line names one:
    "- Steps 26–32 (effort: medium): why". None: the [effort] brief setting applies.
    (The user's test of 2026-12-06: Opus medium for a group of easy steps.)"""
    m = re.search(r"^## Brief groups\s*\n(.*?)(?=^## |\Z)", plan_text, re.MULTILINE | re.DOTALL)
    for line in m.group(1).splitlines() if m else []:
        g = GROUP_RE.match(line)
        if g and int(g.group(1)) <= step <= int(g.group(2) or g.group(1)):
            e = EFFORT_RE.search(line)
            return e.group(1).lower() if e else None
    return None


def brief_cost(costs: dict, size: int) -> float:
    return costs["brief"] + costs["brief_per_extra_step"] * (size - 1)


def plan_execute(proposals: list[Proposal], items: dict[str, Item], seen: dict, attempts: dict,
                 cfg: dict, keep_going=()) -> Task | None:
    """The first of execute_tasks (one item's next run), or None."""
    found = execute_tasks(proposals, items, seen, attempts, cfg, keep_going)
    return found[0] if found else None


def execute_tasks(proposals: list[Proposal], items: dict[str, Item], seen: dict, attempts: dict,
                  cfg: dict, keep_going=()) -> list[Task]:
    """The next run of each active item, in turn order: items you asked to build whole first, then
    the one whose last run is oldest (2026-12-16: two items, say a build and a trial, take turns
    instead of the first starving the second). For each: plan the steps, brief the next step, do it,
    or write the report.

    Three phases (the user's choice of 2026-12-04): the plan run sees the whole project, writes a
    short outline of every step and groups the steps; before each group a brief run details just
    those steps (one brief for a group of easy steps, its own brief for a hard one: the user's
    choice of 2026-12-05); then each step run writes the code from its brief.

    Only max_active_items items are worked on at a time; a blocked item keeps its slot until you
    answer its question, so items get finished rather than just started. Items you asked to build
    whole (keep_going: slugs) come first, even beyond that limit, and their tasks say so in
    data["keep_going"] so the decision lets them run outside the last hour before the reset.
    """
    costs, runs = cfg["costs"], cfg["runs"]
    approved = sorted((p for p in proposals if p.status == "APPROVED" and p.kind != SETUP_KIND),
                      key=lambda p: (p.priority or 999, seen.get(p.name, {}).get("since", 0), p.name))

    def done(p: Proposal) -> bool:
        item = items.get(p.name[:-3])
        return bool(item and item.progress and item.progress.state == "DONE")

    active = [p for p in approved if p.name[:-3] in items and not done(p)]
    # A free slot (max_active_items above the items already started) takes the next approved idea
    # (2026-12-16: before, a new idea started only when nothing was active, whatever the limit).
    slots = max(1, runs["max_active_items"])
    candidates = active[:slots] + [p for p in approved if p.name[:-3] not in items][:max(0, slots - len(active))]
    wanted = [p for p in approved if p.name[:-3] in keep_going and not done(p)]
    candidates = wanted + [p for p in candidates if p not in wanted]
    found: list[Task] = []
    for p in candidates:
        slug = p.name[:-3]
        item = items.get(slug)
        progress = item.progress if item else None
        step_text, extra = "", {}
        # What you get (the user's choice of 2026-12-14): once you and Claude agree on the idea, Claude
        # says what it should become (a page, a Windows program, an Android app) and you pick; the plan
        # waits for your pick. Not yet set up: the form run sets it up, and skips itself for an idea
        # about one of your projects, which keeps the project's form.
        if progress is None and (item is None or item.form == "missing"):
            phase, cost, step, label = "form", costs["form"], 0, "say what it should become"
        elif progress is None and item.form == "unchosen":
            continue                               # waits for you to pick what you get
        elif progress is None:
            phase, cost, step, label = "plan", costs["plan"], 0, "plan the steps"
        elif progress.state == "BLOCKED":
            continue
        elif item.needs_outline and any(not s.done for s in progress.steps):
            phase, cost, step, label = "outline", costs["outline"], 0, "outline the plan"
        elif item.change:
            continue                               # your change is answered first (plan_changes), or waits for you
        elif item.council == "wait":
            continue                               # the privacy gate wants your OK first
        elif item.council in ("ask", "ask_accept"):
            # Gemini's review uses Google's quota, not Claude's
            phase, cost, step, label = "council", 0, 0, "Gemini reviews the plan"
        elif item.council == "revise":
            phase, cost, step, label = "council_revise", costs["council_revise"], 0, "revise the plan from Gemini's review"
        # The other model checks the plan before the guide book is written from it (2026-12-16).
        elif ("plan" in item.checks_due
              and attempts.get(f"execute:{slug}:plan_check:0", 0) < runs["max_attempts"]):
            phase, cost, step, label = "plan_check", costs.get("check", 3), 0, "check the plan"
        # The guide book (the user's choice of 2026-12-06): nothing is built before you approve it.
        elif item.guide == "missing" and any(not s.done for s in progress.steps):
            phase, cost, step, label = "guide", costs["guide"], 0, "write the guide book"
        elif item.guide == "unapproved":
            continue                               # waits for you to read and approve it
        # The look (the user's choice of 2026-12-09): the functions are built first; before the first
        # Look step, the user tries the app, picks one of three looks and approves the design.
        elif item.design == "looks":
            phase, cost, step, label = "looks", costs["looks"], 0, "design three looks"
        elif item.design == "design":
            phase, cost, step, label = "design", costs["design"], 0, "write the design from the look you picked"
        elif item.design in ("try", "pick", "unapproved"):
            continue                               # waits for you to try the app, pick a look or approve
        else:
            nxt = next((s for s in progress.steps if not s.done), None)
            unticked = sum(not s.done for s in progress.steps)
            # if grouping keeps failing, every step simply gets its own brief
            group_failed = attempts.get(f"execute:{slug}:group:0", 0) >= runs["max_attempts"]
            # Audits during the build (the user's decisions of 2026-12-11, SPEC.md 5.8): briefs read the
            # audits, so before each brief, and before the hand-over, a catch-up run writes the missing
            # ones and refreshes the stale ones. Before the report, a second check reads the code the work
            # changed and confirms what its audits say. Neither may hold the build up: after two failed
            # tries the build goes on without it.
            todo = item.audits or {}
            per_run = cfg.get("audits", {}).get("verify_units_per_run", 4)
            catch_up = ((todo.get("missing") or todo.get("stale"))
                        and attempts.get(f"execute:{slug}:audits:{nxt.n if nxt else 0}", 0) < runs["max_attempts"])
            verify = (todo.get("unverified") and not catch_up
                      and attempts.get(f"execute:{slug}:verify:0", 0) < runs["max_attempts"])
            if nxt and nxt.n not in item.briefs and item.needs_groups and unticked >= 2 and not group_failed:
                phase, cost, step, label = "group", costs["group"], 0, "group the steps for their briefs"
            elif catch_up and (nxt is None or nxt.n not in item.briefs):
                new = todo.get("missing", [])[:per_run]
                phase, step, label = "audits", nxt.n if nxt else 0, "write and update the audits"
                cost = costs["audit"] + costs.get("audit_verify", 3) * len(new)
                extra.update(missing=new, stale=list(todo.get("stale", [])))
            elif (item.needs_map and nxt and nxt.n not in item.briefs
                  and attempts.get(f"execute:{slug}:map:0", 0) < runs["max_attempts"]):
                # Planned before maps (SPEC.md 5.8): one run draws MAP.md and tags the steps, between
                # groups. If it keeps failing, the build goes on without a map.
                phase, cost, step, label = "map", costs.get("map", 5), 0, "draw the map"
            elif nxt and nxt.n not in item.briefs:
                first, (_, last) = nxt.n, item.group_of(nxt.n)   # steps of the group already done need no brief
                look = is_look_step(nxt.text)      # a brief never reaches past the functions into the look
                last = max((s.n for s in progress.steps if first <= s.n <= last and not s.done
                            and is_look_step(s.text) == look), default=first)
                phase, cost, step, step_text = "brief", brief_cost(costs, last - first + 1), first, nxt.text
                label = f"brief for step {first:02d}" if last == first else f"brief for steps {first:02d}-{last:02d}"
                extra["last"] = last
            elif (nxt and f"brief-{brief_first(item.briefs.get(nxt.n, '')):02d}" in item.checks_due
                  and attempts.get(f"execute:{slug}:brief_check:{brief_first(item.briefs[nxt.n])}", 0)
                  < runs["max_attempts"]):
                # the other model checks the brief before its steps are built from it (2026-12-16)
                first = brief_first(item.briefs[nxt.n])
                phase, cost, step, label = "brief_check", costs.get("check", 3), first, \
                    f"check the brief for steps from {first:02d}"
                extra["brief"] = item.briefs[nxt.n]
            elif nxt:
                step_key = f"execute:{slug}:step:{nxt.n}"
                if (attempts.get(step_key, 0) >= runs["max_attempts"]
                        and nxt.n not in item.unstuck_steps
                        and attempts.get(f"execute:{slug}:unstuck:{nxt.n}", 0) < 1):
                    # Two-way stuck-step review (NEXT-PLAN 6.3, 2026-12-15): the other model inspects
                    # why the step failed twice and writes steps\NN-unstuck.md before one fresh retry.
                    helper = "claude" if item.last_player != "claude" else "gemini"
                    phase, step, step_text = "unstuck", nxt.n, nxt.text
                    cost = 0 if helper == "gemini" else costs.get("unstuck", 4)
                    extra["brief"] = item.briefs[nxt.n]
                    extra["player"] = helper
                    extra["player_why"] = (f"{'Gemini' if helper == 'gemini' else 'Claude'} reviews stuck "
                                           f"step {nxt.n:02d}")
                    label = f"second opinion on stuck step {nxt.n:02d}"
                else:
                    phase, cost, step, step_text = "step", nxt.cost or costs["step"], nxt.n, nxt.text
                    extra["brief"] = item.briefs[nxt.n]
                    label = f"step {nxt.n:02d}"
            elif verify:
                scopes = list(todo["unverified"])[:per_run]
                phase, step, label = "verify", 0, "check the audits against the code"
                cost = costs.get("audit_verify", 3) * len(scopes)
                extra["scopes"] = scopes
            elif (item.final_check == "check"
                  and attempts.get(f"execute:{slug}:final_check:0", 0) < runs["max_attempts"]):
                # Gemini tries the finished app against GUIDE.md before the report (NEXT-PLAN 6.3).
                phase, cost, step, label = "final_check", 0, 0, "Gemini checks the finished app"
            elif (item.final_check == "fix"
                  and attempts.get(f"execute:{slug}:final_fix:0", 0) < runs["max_attempts"]):
                phase, cost, step, label = "final_fix", costs.get("final_fix", 5), 0, "answer Gemini's final check"
            else:
                phase, cost, step, label = "report", costs["report"], 0, "final report"
        if attempts.get(f"execute:{slug}:{phase}:{step}", 0) >= runs["max_attempts"]:
            continue
        found.append(Task("execute", f"{p.title}: {label}", cost,
                          {"slug": slug, "proposal": p.name, "phase": phase, "step": step,
                           "step_text": step_text, "interrupted": item.interrupted if item else "",
                           "keep_going": slug in keep_going,
                           "accept_warnings": bool(item and item.council == "ask_accept"), **extra}))
    found.sort(key=lambda t: (not t.data["keep_going"],
                              items[t.data["slug"]].last_at if t.data["slug"] in items else 0.0))
    return found


def plan_changes(proposals: list[Proposal], items: dict[str, Item], attempts: dict, cfg: dict,
                 keep_going=()) -> list[Task]:
    """The change run for each change of yours that waits: a map you saved, a wish, files attached to
    planned work, or your reply (SPEC.md 5.8, part 3). It comes right after revisions, ahead of every
    build step, so a change never waits for a build to finish; the item's building pauses until then
    (plan_execute). After two failed tries it waits for you: anything new you write or save is a new
    change, with fresh tries (lab.change_key), or you drop it."""
    out = []
    for p in proposals:
        item = items.get(p.name[:-3])
        if (p.status != "APPROVED" or p.kind == SETUP_KIND or not item or item.change != "review"
                or not item.progress or item.progress.state == "DONE" or item.needs_outline):
            continue
        slug, key = item.slug, item.change_key
        if attempts.get(f"execute:{slug}:change:{key}", 0) >= cfg["runs"]["max_attempts"]:
            continue
        out.append(Task("execute", f"{p.title}: answer your change", cfg["costs"].get("change", 6),
                        {"slug": slug, "proposal": p.name, "phase": "change", "step": key, "step_text": "",
                         "interrupted": item.interrupted, "keep_going": slug in keep_going,
                         "accept_warnings": False}))
    return out


def plan_project_changes(projects: list, attempts: dict, cfg: dict) -> list[Task]:
    """The change run for what you wrote, attached or changed on a project's page (SPEC.md 5.8, part
    5), right after the changes to your ideas: requests don't wait (the user's correction of
    2026-12-11). Tries count per change, as for ideas (lab.change_key)."""
    out = []
    for pa in projects:
        key = getattr(pa, "change_key", 0)
        if (pa.git and getattr(pa, "change", "") == "review"
                and attempts.get(f"project_change:{pa.name}:{key}", 0) < cfg["runs"]["max_attempts"]):
            out.append(Task("project_change", f"{pa.name}: answer your request", cfg["costs"].get("change", 6),
                            {"project": pa.name, "key": key}))
        elif (pa.git and getattr(pa, "looks", "") == "draw"
              and attempts.get(f"project_looks:{pa.name}:{key}", 0) < cfg["runs"]["max_attempts"]):
            # a new look (the user's request of 2026-12-16): three are drawn for you to pick from
            out.append(Task("project_looks", f"{pa.name}: draw three looks", cfg["costs"].get("looks", 8),
                            {"project": pa.name, "key": key}))
    return out


def batch_key(reqs: list[dict]) -> str:
    """Which requests a run's tries count for (projectwork.py): Try again on a failed one makes it a
    new try."""
    return ",".join(f"{r['id']}.{int(r.get('tries') or 0)}" for r in reqs)


def plan_manuals(asks, attempts: dict, cfg: dict) -> list[Task]:
    """The manuals you asked for (manual.asks: {"project": name} or {"slug": slug}), oldest first.
    Your own request, so it comes with the others, ahead of new proposals and builds."""
    tasks = []
    for d in asks:
        name = d.get("project") or d.get("slug")
        if not name or attempts.get(f"manual:{name}", 0) >= cfg["runs"]["max_attempts"]:
            continue
        tasks.append(Task("manual", f"{name}: write the manual", cfg["costs"].get("manual", 8), dict(d)))
    return tasks


def plan_requests(projects: list, attempts: dict, cfg: dict) -> list[Task]:
    """One run for the small requests waiting on a project, as many as fit (pa.batch), ahead of
    proposals and builds. Its cost is what the change run sized them at (a build step each, if it
    didn't say)."""
    out = []
    step = cfg["costs"]["step"]
    for pa in projects:
        batch = getattr(pa, "batch", None) or []
        if not pa.git or not batch:
            continue
        key = batch_key(batch)
        if attempts.get(f"requests:{pa.name}:{key}", 0) >= cfg["runs"]["max_attempts"]:
            continue
        cost = max(step, sum(float(r.get("size") or step) for r in batch))
        what = "your request" if len(batch) == 1 else f"your {len(batch)} requests"
        out.append(Task("requests", f"{pa.name}: do {what}", cost,
                        {"project": pa.name, "ids": [r["id"] for r in batch], "key": key}))
    return out


def plan_audits(projects: list, proposals: list[Proposal], attempts: dict, cfg: dict,
                open_count: int) -> list[Task]:
    """Audit work for registered git projects (projects: audits.ProjectAudits records).

    - Audits exist and some are stale: refresh them.
    - No audits yet: propose audit units first (an audit-setup proposal); once you approve it,
      write the first audits. A rejected setup proposal means no audits for that project.
    Projects that aren't git repositories get nothing here; STATUS.md lists them.
    """
    costs, max_attempts = cfg["costs"], cfg["runs"]["max_attempts"]
    setups = {p.project: p for p in proposals if p.kind == SETUP_KIND}
    tasks = []
    for pa in projects:
        if not pa.git:
            continue
        if pa.has_audits:
            new = list(getattr(pa, "new_units", None) or [])     # growing folders you agreed to add (part 5)
            if (pa.stale or new) and attempts.get(f"audit:{pa.name}", 0) < max_attempts:
                what = ", ".join(x for x in (f"refresh {len(pa.stale)} stale audit(s)" if pa.stale else "",
                                             f"write {len(new)} new one(s)" if new else "") if x)
                tasks.append(Task("audit", f"{pa.name}: {what}",
                                  costs["audit"] + costs.get("audit_verify", 3) * len(new),
                                  {"project": pa.name, "scopes": list(pa.stale), "missing": new}))
            continue
        setup = setups.get(pa.name)
        if setup is None:
            if (open_count < cfg["runs"]["max_open_proposals"]
                    and attempts.get(f"audit_propose:{pa.name}", 0) < max_attempts):
                tasks.append(Task("audit_propose", f"{pa.name}: propose audit units", costs["propose"],
                                  {"project": pa.name, "file": f"audit-setup-{slugify(pa.name)}.md"}))
        elif setup.status == "APPROVED" and attempts.get(f"audit_setup:{pa.name}", 0) < max_attempts:
            tasks.append(Task("audit_setup", f"{pa.name}: write the first audits", costs["audit_setup"],
                              {"project": pa.name, "proposal": setup.name}))
    # The first map of a project, once its audits are current, after every other audit task (SPEC.md
    # 5.8): the map run reads the audits, so it waits for them. has_map is None when nobody looked.
    for pa in projects:
        if (pa.git and pa.has_audits and not pa.stale and getattr(pa, "has_map", None) is False
                and attempts.get(f"map:{pa.name}", 0) < max_attempts):
            tasks.append(Task("map", f"{pa.name}: draw the map", costs.get("map", 5), {"project": pa.name}))
    return tasks


def plan_verify(projects: list, attempts: dict, cfg: dict) -> list[Task]:
    """Second checks of your projects' audits (SPEC.md 5.8): one audit per run, the one that has
    waited longest (audits.check_project orders them), in idle time after everything else but
    Claude's suggestions."""
    max_attempts = cfg["runs"]["max_attempts"]
    tasks = []
    for pa in projects:
        due = getattr(pa, "due", [])
        if pa.git and pa.has_audits and due and attempts.get(f"audit_verify:{pa.name}", 0) < max_attempts:
            tasks.append(Task("audit_verify", f"{pa.name}: check the {due[0]} audit against the code",
                              cfg["costs"].get("audit_verify", 3), {"project": pa.name, "scopes": [due[0]]}))
    return tasks


# ---------- planning ----------

def plan_tasks(inbox: list[tuple[str, str]], proposals: list[Proposal], inbox_map: dict,
               attempts: dict, last_suggestion: float | None, cfg: dict, now: float,
               items: dict[str, Item] | None = None, seen: dict | None = None,
               projects: list | None = None, keep_going=(), manuals=(), taste_due: bool = False) -> list[Task]:
    """Candidate tasks in priority order (the user's decision of 2026-12-03: their own input first;
    and of 2026-12-11: audit work ahead of builds, SPEC.md 5.8):

    1. revise: proposals you asked to change
    2. change: answer a change of yours to work in development (a map you saved, a wish, files), then
       what you asked for on a project's page (project_change)
    2b. requests: the small requests on your projects (part 5: requests don't wait)
    2c. manual: the manuals you asked for (NEXT-PLAN 4)
    2d. taste: learn your taste from the looks you picked, into about-me.md (taste.py; cheap)
    3. propose, when the next inbox line is one of *your* ideas
    4. audits on your projects: approved setups, setup proposals, stale refreshes, then the first
       map of a project whose audits are current
    5. execute: the next run on approved work (which keeps its own audits)
    6. propose, when the next inbox line is Gemini's
    7. audit_verify: a second check of one of your projects' audits
    8. suggest
    Proposals are cheap (a few %) and builds are long, so your new ideas aren't stuck behind a build.
    Audits came after builds until 2026-12-11 and never once ran, since a build always had a next step.
    """
    runs, costs = cfg["runs"], cfg["costs"]
    tasks: list[Task] = []

    for p in proposals:
        if p.status == "REVISE" and attempts.get(f"revise:{p.name}", 0) < runs["max_attempts"]:
            tasks.append(Task("revise", p.title, costs["revise"], {"proposal": p.name}))
    tasks += plan_changes(proposals, items or {}, attempts, cfg, keep_going)
    tasks += plan_project_changes(projects or [], attempts, cfg)
    tasks += plan_requests(projects or [], attempts, cfg)
    tasks += plan_manuals(manuals, attempts, cfg)
    if taste_due and attempts.get("taste:", 0) < runs["max_attempts"]:
        tasks.append(Task("taste", "learn your taste from the looks you picked", costs.get("taste", 2), {}))

    open_count = sum(1 for p in proposals if p.status == "PROPOSED")
    pending = [(o, line) for o, line in inbox if line not in inbox_map]
    propose = None
    if open_count < runs["max_open_proposals"]:
        taken = {p.name for p in proposals}
        for origin, line in pending:
            if attempts.get(f"propose:{line}", 0) >= runs["max_attempts"]:
                continue
            slug = unique_slug(slugify(line), taken)
            propose = Task("propose", line, costs["propose"],
                           {"line": line, "origin": origin, "file": f"{slug}.md"})
            break                                  # one idea at a time, in inbox order

    work = execute_tasks(proposals, items or {}, seen or {}, attempts, cfg, keep_going)
    yours_first = propose is not None and propose.data["origin"] == SECTIONS["your ideas"]
    if yours_first:
        tasks.append(propose)
    tasks += plan_audits(projects or [], proposals, attempts, cfg, open_count)
    tasks += work + ([propose] if propose and not yours_first else [])
    tasks += plan_verify(projects or [], attempts, cfg)
    if open_count < runs["max_open_proposals"]:
        per_week = runs["claude_suggestions_per_week"]
        if (not pending and per_week > 0 and attempts.get("suggest:", 0) < runs["max_attempts"]
                and (last_suggestion is None or now - last_suggestion >= WEEK / per_week)):
            tasks.append(Task("suggest", "one new idea of Claude's own", costs["suggest"], {}))
    return tasks


# ---------- file access ----------

def load_proposals(folder: Path = PROPOSALS) -> list[Proposal]:
    if not folder.exists():
        return []
    return [parse_proposal(p.name, p.read_text(encoding="utf-8"))
            for p in sorted(folder.glob("*.md")) if not p.name.startswith("_")]


def load_inbox(path: Path = IDEAS / "inbox.md") -> list[tuple[str, str]]:
    try:
        return parse_inbox(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []


def load_state() -> dict:
    return {
        "seen": read_json(STATE / "proposals.json", {}),
        "decisions": read_json(STATE / "decisions.json", []),
        "inbox_map": read_json(STATE / "inbox.json", {}),
        "attempts": read_json(STATE / "attempts.json", {}),
        "meta": read_json(STATE / "meta.json", {}),
    }
