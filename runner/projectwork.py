"""Your projects' own work (SPEC.md 5.8, part 5; PRODUCT.md 10.6): what you ask for on a project's
page, and what comes back.

A message on the page, or a change you make on the project's map, goes to the change run, as for an
idea in development (lab.py's change records work on any folder). Its answer says what it understood,
reshapes the parts it touches on the map, and sizes the work:
- small and clear: a request, done by itself in a copy of the project, coming back as a branch;
- bigger: a short proposal with Approve and Not now; Approve makes it approved work about the project;
- unclear: it asks you first.

projects\\<name>\\ holds, next to MAP.md:
  CHANGE.md, .map\\, attachments\\   the discussion, the runner's map records, your files (lab.py)
  .map\\state.json "offer"           a bigger request's proposal, until you approve it or say not now
  .map\\requests\\<id>-map.md         the map before the request's change, for Discard
  requests.json                     the small requests (below)
  reports\\<id>.md                   each request's report, from its run
lab\\<name>-requests\\               the copy the request runs work in, made fresh at the project's HEAD
                                    for each run (item.json "requests": true keeps it off the work lists)

A request: {"id", "at", "understood", "answer", "parts", "size" (% of a 5-hour window or None),
"record" (its discussion in .map\\changes\\), "map" (the map's hash after its change), "state",
and once run: "run", "base" (the project's commit it started from), "branch", "commit", "files",
"tested", "done", "note"}. States: waiting, working, built (on its branch), failed, taken (you merged
it), discarded.
"""
from __future__ import annotations

import io
import os
import re
import shutil
import stat
import tarfile
import time
from pathlib import Path

import attachments
import audits
import branches
import lab
import maps
from common import LAB, PROJECT_DATA, PROPOSALS, read_json, write_json, write_text
from tasks import batch_key, slugify, unique_slug                     # noqa: F401  (batch_key: for the page)

REQUESTS, REPORTS = "requests.json", "reports"
OPEN = ("waiting", "working")                      # not run yet, or running
SIZE_RE = re.compile(r"^\W*Size:\W*(small|bigger)\b([^\n]*)", re.IGNORECASE | re.MULTILINE)
PCT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")
OFFER_RE = re.compile(r"^#+\s*Proposal\s*$(.*?)(?=^#|^\W*Outcome:|\Z)", re.IGNORECASE | re.MULTILINE | re.DOTALL)
OFFER_FIELD_RE = re.compile(r"^\W*(Title|What it is|Cost|Risks)\W*:\s*(.*)$", re.IGNORECASE)
DONE_RE = re.compile(r"^\W*Done:\W*(yes|no)\b", re.IGNORECASE | re.MULTILINE)
TESTED_RE = re.compile(r"^\W*Tested:\W*(yes|no)\b", re.IGNORECASE | re.MULTILINE)


def folder(name: str, data: Path = PROJECT_DATA) -> Path:
    return data / name


def copy_slug(name: str) -> str:
    """The lab folder the project's requests are done in."""
    return f"{name}-requests"


# ---------- the requests ----------

def load(where: Path) -> list[dict]:
    data = read_json(where / REQUESTS, [])
    return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []


def save(where: Path, reqs: list[dict]) -> None:
    write_json(where / REQUESTS, reqs)


def find(reqs: list[dict], rid: int) -> dict | None:
    return next((r for r in reqs if int(r.get("id", 0)) == rid), None)


def update(where: Path, rid: int, **fields) -> dict | None:
    reqs = load(where)
    r = find(reqs, rid)
    if r is not None:
        r.update(fields)
        if "run" in fields:                     # when a run settled it
            r["ran"] = time.time()
        save(where, reqs)
    return r


UNITS = "units.json"         # {"add": [scopes you agreed to add as audit units]} (growing folders)


def added_units(where: Path) -> list[str]:
    data = read_json(where / UNITS, {})
    return [s for s in (data.get("add") or []) if isinstance(s, str)] if isinstance(data, dict) else []


def add_unit(where: Path, scope: str) -> None:
    """You agreed: this folder becomes an audit unit, and the next refresh writes its audit."""
    have = added_units(where)
    if scope not in have:
        write_json(where / UNITS, {"add": have + [scope]})


def size(answer: str) -> tuple[str, float | None]:
    """The change run's size line: ("small", 4.0), ("bigger", None), or ("", None) without one."""
    found = SIZE_RE.findall(answer)
    if not found:
        return "", None
    kind, rest = found[-1]
    m = PCT_RE.search(rest)
    return kind.lower(), float(m.group(1).replace(",", ".")) if m else None


def offer(answer: str) -> dict[str, str]:
    """A bigger request's short proposal, from the answer's "### Proposal" section: title, what it
    is, cost and risks ({} without one)."""
    m = OFFER_RE.search(answer)
    out: dict[str, str] = {}
    key = ""
    for line in (m.group(1) if m else "").splitlines():
        f = OFFER_FIELD_RE.match(line)
        if f:
            key = f.group(1).lower()
            out[key] = f.group(2).strip()
        elif key and line.strip():
            out[key] = (out[key] + "\n" + line.rstrip()).strip()
    return out if out.get("title") or out.get("what it is") else {}


def add_request(where: Path, answer: str, parts: list[str], record: str, pct: float | None,
                map_before: str | None) -> dict:
    """A small, clear request: it waits for the next request run on its project."""
    reqs = load(where)
    rid = max((int(r.get("id", 0)) for r in reqs), default=0) + 1
    if map_before is not None:
        write_text(where / lab.MAP_DIR / "requests" / f"{rid}-map.md", map_before)
    current = where / maps.MAP
    r = {"id": rid, "at": time.time(), "understood": lab.understood(answer), "answer": answer.strip(),
         "parts": parts, "size": pct, "record": record, "state": "waiting",
         "map": lab.guide_hash(current.read_text(encoding="utf-8")) if current.exists() else ""}
    reqs.append(r)
    save(where, reqs)
    return r


def waiting(where: Path) -> list[dict]:
    """Requests not done yet. One still "working" outside a run was in a run that crashed: it is
    taken again."""
    return [r for r in load(where) if r.get("state") in OPEN]


def try_again(where: Path, rid: int) -> bool:
    """A request whose run failed waits again, as a new try."""
    reqs = load(where)
    r = find(reqs, rid)
    if r is None or r.get("state") not in ("failed", "waiting", "working"):
        return False
    r.update(state="waiting", tries=int(r.get("tries") or 0) + 1)
    r.pop("note", None)
    save(where, reqs)
    return True


def batch(where: Path, step_cost: float, per_run: int, max_cost: float) -> list[dict]:
    """The requests the next run takes: in order, as many as fit (at least one)."""
    out, total = [], 0.0
    for r in waiting(where):
        cost = float(r.get("size") or step_cost)
        if out and (len(out) >= per_run or total + cost > max_cost):
            break
        out.append(r)
        total += cost
    return out


def batch_cost(reqs: list[dict], step_cost: float) -> float:
    return max(step_cost, sum(float(r.get("size") or step_cost) for r in reqs))


def discard(where: Path, rid: int, state: str = "discarded") -> str:
    """Discard: the request is dropped, and the map goes back to how it was before its change when
    nothing changed the map since. (Its branch: discard_branch.) Returns a note."""
    r = update(where, rid, state=state, discarded=time.time())
    if r is None:
        return ""
    before = where / lab.MAP_DIR / "requests" / f"{rid}-map.md"
    current = where / maps.MAP
    if not before.exists() or not current.exists():
        return ""
    if lab.guide_hash(current.read_text(encoding="utf-8")) != r.get("map"):
        return "the map has changed since, so it keeps this request's change: change it back on the map if you like"
    write_text(current, before.read_text(encoding="utf-8"))
    lab.keep_answered(where)
    return "the map is back as it was before this request"


# ---------- a bigger request: Approve or Not now ----------

def save_offer(where: Path, proposal: dict) -> None:
    rec = lab.change_record(where)
    rec["offer"] = proposal
    lab.save_change_record(where, rec)


def pending_offer(where: Path) -> dict | None:
    o = lab.change_record(where).get("offer")
    return o if isinstance(o, dict) and lab.change_state(where) == "asks" else None


def approve_offer(where: Path, name: str, proposals: Path = PROPOSALS, day: str = "") -> str:
    """Approve: the short proposal becomes approved work about this project
    (ideas\\proposals\\<slug>.md, APPROVED), with the conversation as its notes, and takes the normal
    path. The map goes back to how Claude last answered it: the idea's own map starts from the
    project's, and reshapes it there. Returns the proposal's file name."""
    rec = lab.change_record(where)
    o = rec.get("offer") or {}
    change = where / lab.CHANGE
    talk = change.read_text(encoding="utf-8") if change.exists() else ""
    talk = re.sub(r"^# .*\n", "", talk, count=1).strip()
    title = " ".join((o.get("title") or lab.understood(lab.last_answer(where)) or f"A change to {name}").split())[:100]
    proposals.mkdir(parents=True, exist_ok=True)
    taken = {p.name for p in proposals.glob("*.md")}
    file = unique_slug(slugify(title), taken) + ".md"
    shown = lambda s: re.sub(r"(?m)^#", "####", s.strip())          # noqa: E731  (keeps the file's sections)
    text = (f"# {title}\nStatus: APPROVED\nOrigin: your request on {name}\nProject: {name}\nPriority:\n"
            f"Cost estimate: {' '.join((o.get('cost') or 'not estimated').split())}\n\n"
            f"## Your notes\nYou approved this on the page of {name}" + (f" on {day}" if day else "")
            + ". The conversation that led to it:\n\n" + shown(talk) + "\n\n"
            f"## What it is\n{(o.get('what it is') or lab.understood(lab.last_answer(where))).strip()}\n\n"
            f"## Risks\n{(o.get('risks') or 'None named.').strip()}\n\n"
            f"## Where it lives\nA copy of {name} in lab\\{file[:-3]}\\repo\\, delivered as a branch.\n")
    write_text(proposals / file, text)
    attachments.merge(where / attachments.ATTACH, proposals.parent / attachments.ATTACH / file[:-3], move=False,
                      only=lab.pending_attachments(where))       # the files sent with it go with it
    lab.drop_change(where, result="approved", proposal=file)
    rec = lab.change_record(where)
    rec.pop("offer", None)
    lab.save_change_record(where, rec)
    return file


def not_now(where: Path) -> None:
    """Not now: the change is put aside, as dropped, and the map goes back to how Claude last
    answered it."""
    lab.drop_change(where, result="not now")
    rec = lab.change_record(where)
    rec.pop("offer", None)
    lab.save_change_record(where, rec)


# ---------- the copy a request run works in ----------

def remove_tree(path: Path) -> None:
    """Remove a folder, even the read-only files git keeps in .git\\objects."""
    def writable(func, p, _exc) -> None:
        os.chmod(p, stat.S_IWRITE)
        func(p)

    if path.exists():
        shutil.rmtree(path, onexc=writable)


def fresh_copy(name: str, project: dict, projects: dict, lab_dir: Path = LAB) -> tuple[Path, dict]:
    """A fresh copy of the project at its HEAD in lab\\<name>-requests\\repo\\ (tracked files only, with
    the project's audits, as for any copy of a project: lab.setup_item). The reports and the requests
    of an earlier run there are removed first. Returns (the item's folder, its item.json)."""
    item_dir = lab_dir / copy_slug(name)
    for sub in ("repo", "requests", REPORTS, attachments.ATTACH):
        remove_tree(item_dir / sub)
    if (item_dir / "repo").exists():
        raise OSError(f"the old copy in {item_dir / 'repo'} couldn't be removed")
    work = item_dir / "repo"
    work.mkdir(parents=True)
    source = Path(project["path"])
    base = lab.git(source, "rev-parse", "HEAD").stdout.decode().strip()
    archive = lab.git(source, "archive", "--format=tar", "HEAD").stdout       # tracked files only
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(work, filter="data")
    lab.git(work, "init", "-q")
    lab.exclude_packages(work)
    lab.git(work, "add", "-A")
    lab.git(work, "commit", "-q", "--allow-empty", "-m", f"baseline: {name} @ {base[:10]}")
    item = {"slug": item_dir.name, "requests": True, "created": time.time(), "project": name, "kind": "repo",
            "project_path": str(source), "base_commit": base, "baseline": lab.head(work), "step_bases": {},
            "last_run": None}
    lab.save_item(item_dir, item)
    lab.ensure_audits(item_dir, item, projects)
    return item_dir, lab.load_item(item_dir) or item


def start_batch(where: Path, item_dir: Path, ids: list[int]) -> list[dict]:
    """Before a request run: the requests it takes are working, each with its discussion in
    requests\\<id>.md, and the project's attachments are copied in. Returns them."""
    reqs = load(where)
    taken = []
    for r in reqs:
        if int(r.get("id", 0)) in ids and r.get("state") in OPEN:
            r["state"] = "working"
            talk = where / lab.MAP_DIR / "changes" / f"{r.get('record')}.md"
            body = talk.read_text(encoding="utf-8") if talk.exists() else r.get("answer", "")
            write_text(item_dir / "requests" / f"{r['id']}.md", body)
            taken.append(r)
    save(where, reqs)
    if (where / attachments.ATTACH).is_dir():
        shutil.copytree(where / attachments.ATTACH, item_dir / attachments.ATTACH, dirs_exist_ok=True)
    return taken


def back_to_waiting(where: Path, ids: list[int]) -> None:
    """A run cut short (by quota or by you) did nothing that counts: its requests wait again."""
    reqs = load(where)
    for r in reqs:
        if int(r.get("id", 0)) in ids and r.get("state") == "working":
            r["state"] = "waiting"
    save(where, reqs)


def report_of(item_dir: Path, rid: int) -> str:
    f = item_dir / REPORTS / f"{rid}.md"
    return f.read_text(encoding="utf-8") if f.exists() else ""


def report_done(text: str) -> bool | None:
    """The report's last "Done: yes|no" line (None: it has none)."""
    found = DONE_RE.findall(text)
    return found[-1].lower() == "yes" if found else None


def report_tested(text: str) -> bool:
    found = TESTED_RE.findall(text)
    return bool(found) and found[-1].lower() == "yes"


TOUCH_RE = re.compile(r"^#+\s*What it touches\s*$(.*?)(?=^#|^\W*(?:Size|Outcome):|\Z)",
                      re.IGNORECASE | re.MULTILINE | re.DOTALL)


def touched(answer: str, m: maps.Map | None) -> list[str]:
    """The parts the answer's "What it touches" names, by name or id, in its order."""
    sec = TOUCH_RE.search(answer)
    if not sec or m is None:
        return []
    names = {p.name.lower(): p.id for p in maps.walk(m)}
    out = []
    for line in sec.group(1).splitlines():
        x = re.match(r"^\s*[-*]\s*\**`?(.+?)`?\**\s*:", line)
        key = x.group(1).strip().lower() if x else ""
        pid = names.get(key) or (key if key in m.index else "")
        if pid and pid not in out:
            out.append(pid)
    return out


# ---------- branches (branches.py): what came back, and what you did with it ----------
#
# projects\<name>\branches.json lists every branch the runner made in the project: {"id", "name",
# "commit", "base", "at", "from": "requests" or "idea", "requests": [ids] or "slug": the idea, "title",
# "files", "state": open, taken (you merged it), discarded (Discard), gone (you deleted it)}. Next to it,
# .map\branches\<id>\ keeps what the runner needs once you merge: the audits the work updated
# (audits\), and for an idea its map and the project's map it started from (map.md, base-map.md).

BRANCHES = "branches.json"


def load_branches(where: Path) -> list[dict]:
    data = read_json(where / BRANCHES, [])
    return [b for b in data if isinstance(b, dict)] if isinstance(data, list) else []


def save_branches(where: Path, items: list[dict]) -> None:
    write_json(where / BRANCHES, items)


def branch_folder(where: Path, bid: int) -> Path:
    return where / lab.MAP_DIR / "branches" / str(bid)


def add_branch(where: Path, **fields) -> dict:
    items = load_branches(where)
    b = {"id": max((int(x.get("id", 0)) for x in items), default=0) + 1, "at": time.time(), "state": "open", **fields}
    items.append(b)
    save_branches(where, items)
    return b


def branch_name(repo: Path, parts: list[str], words: str) -> str:
    """thinkerer/<the first part it touches>, or a few words of what it does."""
    return branches.free_name(repo, parts[0] if parts else " ".join(re.findall(r"[A-Za-z0-9]+", words)[:4]))


def settle_branches(name: str, project: dict, where: Path) -> list[str]:
    """Which of the project's open branches you merged or deleted (free: git only). Every pass, and
    when you open the project's page. Merged: the audits the work updated go into the project, its
    requests are taken, and an idea's map changes go into the project's map. Deleted: its requests
    count as discarded. Returns a note for each branch settled."""
    repo = Path(project.get("path", ""))
    items = load_branches(where)
    if not items or not (repo / ".git").exists():
        return []
    notes, changed = [], False
    for b in items:
        if b.get("state") == "open":
            try:
                now = branches.state(repo, b["name"], b["commit"])
            except branches.BranchError:
                continue
            if now == "open":
                continue
            b.update(state=now, settled=time.time())
            changed = True
            if now == "taken":
                b["audits"] = audits.copy_back(branch_folder(where, b["id"]) / "audits", repo, b["commit"])
                if b.get("from") == "idea":
                    b["map_pending"] = True
                notes.append(f"you merged {b['name']}")
            else:
                notes.append(f"{b['name']} was deleted in your project")
            for rid in b.get("requests") or []:
                if now == "taken":
                    update(where, int(rid), state="taken", taken=time.time())
                else:
                    discard(where, int(rid), state="gone")
        if b.get("map_pending") and _merge_idea_map(where, b):
            changed = True
    if changed:
        save_branches(where, items)
    return notes


def _merge_idea_map(where: Path, b: dict) -> bool:
    """An idea's branch was merged: its map changes go into the project's map (maps.merge), once no
    change of yours waits there. False while it has to wait."""
    current = where / maps.MAP
    if lab.change_state(where) or lab.load_draft(where) is not None:
        return False
    b.pop("map_pending", None)
    folder = branch_folder(where, b["id"])
    base, theirs = folder / "base-map.md", folder / "map.md"
    if not current.exists() or not theirs.exists() or not base.exists():
        return True
    try:
        merged, conflicts = maps.merge(maps.parse(base.read_text(encoding="utf-8")),
                                       maps.parse(current.read_text(encoding="utf-8")),
                                       maps.parse(theirs.read_text(encoding="utf-8")))
    except maps.MapError as e:
        b["map_note"] = f"the idea's map couldn't be merged into the project's ({e})"
        return True
    write_text(current, maps.render(merged))
    lab.keep_answered(where)
    b["map_merged"] = time.time()
    if conflicts:
        b["map_conflicts"] = conflicts[:20]
    return True


def discard_branch(where: Path, project: dict, bid: int) -> str:
    """Discard on the page: the branch is deleted (branches.delete) and its requests are dropped.
    Returns "" when done, or why the branch was kept."""
    items = load_branches(where)
    b = next((x for x in items if int(x.get("id", 0)) == bid), None)
    if b is None or b.get("state") != "open":
        return "that branch isn't open any more"
    why = branches.delete(Path(project["path"]), b["name"], b["commit"])
    if why:
        return why
    b.update(state="discarded", settled=time.time())
    save_branches(where, items)
    for rid in b.get("requests") or []:
        discard(where, int(rid))
    return ""
