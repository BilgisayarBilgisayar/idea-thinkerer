"""Your projects' own work (SPEC.md 5.8, part 5; PRODUCT.md 10.6): what you ask for on a project's
page, and what comes back.

A message on the page, or a change you make on the project's map, goes to the change run, as for an
idea in development (lab.py's change records work on any folder). Its answer says what it understood,
reshapes the parts it touches on the map, and sizes the work:
- small and clear: a request, done by itself in a lab copy made from the app's copy of the project
  (copies.py), its result going into the app's copy to wait for your folder (results, below);
- bigger: a short proposal with Approve and Not now; Approve makes it approved work about the project;
- unclear: it asks you first.

projects\\<name>\\ holds, next to MAP.md:
  CHANGE.md, .map\\, attachments\\   the discussion, the runner's map records, your files (lab.py)
  .map\\state.json "offer"           a bigger request's proposal, until you approve it or say not now
  .map\\requests\\<id>-map.md         the map before the request's change, for Discard
  requests.json                     the small requests (below)
  results.json, .map\\results\\       finished work in the app's copy, waiting for your folder (below)
  reports\\<id>.md                   each request's report, from its run
lab\\<name>-requests\\               the copy the request runs work in, made fresh from the app's copy
                                    for each run (item.json "requests": true keeps it off the work lists)

A request: {"id", "at", "understood", "answer", "parts", "size" (% of a 5-hour window or None),
"record" (its discussion in .map\\changes\\), "map" (the map's hash after its change), "state",
and once run: "run", "base" (the copy's commit it started from), "result", "commit", "files",
"tested", "done", "note"}. States: waiting, working, ready (done, in the app's copy, waiting for your
folder), failed, delivered (your folder has it), discarded.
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
import shots
import taste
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


CHECK_NOW = "audit_check.json"     # you pressed "Check the audits now" (the user's request of 2026-12-14)


def ask_check(where: Path) -> None:
    where.mkdir(parents=True, exist_ok=True)
    write_json(where / CHECK_NOW, {"asked": time.time()})


def check_asked(where: Path) -> bool:
    return (where / CHECK_NOW).is_file()


def check_done(where: Path) -> None:
    (where / CHECK_NOW).unlink(missing_ok=True)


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


def discard(where: Path, rid: int, state: str = "discarded") -> str:
    """Discard: the request is dropped, and the map goes back to how it was before its change when
    nothing changed the map since. (One done already: leave_out.) Returns a note."""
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

def pending_offer(where: Path) -> dict | None:
    o = lab.change_record(where).get("offer")
    return o if isinstance(o, dict) and lab.change_state(where) == "asks" else None


def _approve(where: Path, name: str, title: str, cost: str, what: str, risks: str, proposals: Path,
             day: str, extra: str = "") -> str:
    """Write the approved proposal about this project (ideas\\proposals\\<slug>.md), with the
    conversation as its notes, take its files along and close the discussion. Returns its file name."""
    change = where / lab.CHANGE
    talk = change.read_text(encoding="utf-8") if change.exists() else ""
    talk = re.sub(r"^# .*\n", "", talk, count=1).strip()
    title = " ".join(title.split())[:100]
    proposals.mkdir(parents=True, exist_ok=True)
    taken = {p.name for p in proposals.glob("*.md")}
    file = unique_slug(slugify(title), taken) + ".md"
    shown = lambda s: re.sub(r"(?m)^#", "####", s.strip())          # noqa: E731  (keeps the file's sections)
    text = (f"# {title}\nStatus: APPROVED\nOrigin: your request on {name}\nProject: {name}\nPriority:\n"
            f"Cost estimate: {' '.join((cost or 'not estimated').split())}\n\n"
            f"## Your notes\nYou approved this on the page of {name}" + (f" on {day}" if day else "")
            + ". The conversation that led to it:\n\n" + shown(talk) + "\n\n" + extra
            + f"## What it is\n{what.strip()}\n\n"
            f"## Risks\n{(risks or 'None named.').strip()}\n\n"
            f"## Where it lives\nA copy of {name} in lab\\{file[:-3]}\\repo\\; the finished work goes into the "
            f"app's copy of {name}, and into your folder when you say.\n")
    write_text(proposals / file, text)
    attachments.merge(where / attachments.ATTACH, proposals.parent / attachments.ATTACH / file[:-3], move=False,
                      only=lab.pending_attachments(where))       # the files sent with it go with it
    lab.drop_change(where, result="approved", proposal=file)
    rec = lab.change_record(where)
    rec.pop("offer", None)
    rec.pop("looks", None)
    lab.save_change_record(where, rec)
    return file


def approve_offer(where: Path, name: str, proposals: Path = PROPOSALS, day: str = "") -> str:
    """Approve: the short proposal becomes approved work about this project
    (ideas\\proposals\\<slug>.md, APPROVED), with the conversation as its notes, and takes the normal
    path. The map goes back to how Claude last answered it: the idea's own map starts from the
    project's, and reshapes it there. Returns the proposal's file name."""
    o = lab.change_record(where).get("offer") or {}
    understood = lab.understood(lab.last_answer(where))
    return _approve(where, name, o.get("title") or understood or f"A change to {name}", o.get("cost") or "",
                    o.get("what it is") or understood, o.get("risks") or "", proposals, day)


# ---------- a new look: three drawn, your pick approves it (the user's request of 2026-12-16) ----------
#
# A request for a new look gets no proposal in words: the change run answers "Outcome: looks", a run
# draws three looks of the app's real screens in projects\<name>\design\ (shots.py photographs each
# screen), and your pick on the page is the approval. The picked look's pages and pictures go to
# projects\<name>\looks\<proposal>\ (the project's own folder) with pick.json; lab.setup_item puts them in the new idea's design\ with the
# pick recorded, so its design is written from your pick before its Look steps style every screen.

LOOKS_DIR = "looks"


def looks_state(where: Path) -> str:
    """"draw" (three looks are drawn next), "pick" (they wait for your pick) or ""."""
    looks = lab.change_record(where).get("looks")
    return str(looks.get("state") or "") if isinstance(looks, dict) and lab.change_state(where) == "asks" else ""


def put_looks_aside(where: Path) -> str:
    """An earlier round's looks and their pictures go to .map\\old-looks\\<time>\\. Returns the folder."""
    folder = where / shots.DESIGN_DIR
    files = [p for p in folder.iterdir() if p.is_file()] if folder.is_dir() else []
    if not files:
        return ""
    dest = where / lab.MAP_DIR / "old-looks" / time.strftime("%Y%m%d-%H%M%S")
    dest.mkdir(parents=True, exist_ok=True)
    for p in files:
        os.replace(p, dest / p.name)
    return str(dest)


def looks_said(looks: dict[int, str], picks: list[int]) -> str:
    """'look 2 (Listings)', or 'looks 1 (Late show) and 3 (Ink)' to combine."""
    each = [f"{n}" + (f" ({looks[n]})" if looks.get(n) else "") for n in picks]
    return ("look " + each[0]) if len(each) == 1 else "looks " + ", ".join(each[:-1]) + " and " + each[-1]


def pick_look(where: Path, name: str, picks, note: str = "", proposals: Path = PROPOSALS, day: str = "",
              opinions: dict | None = None) -> str:
    """You picked one of the three looks drawn for this project, or ticked several to combine: that
    approves the new look. The work becomes an approved proposal about the project, and the picked
    looks go with it. opinions: what you said you like or don't about each look ({n: text}); they
    go to the design run and, as a note for the taste run, to about-me (taste.py). Returns the
    proposal's file name."""
    folder = where / shots.DESIGN_DIR
    picks = sorted({int(n) for n in ([picks] if isinstance(picks, int) else picks)})
    if looks_state(where) != "pick" or not picks or any(not (folder / f"look-{n}.html").is_file() for n in picks):
        raise ValueError("there is no such look to pick")
    said = taste.clean_opinions(opinions or {})
    rec = lab.change_record(where)
    o = (rec.get("looks") or {}).get("offer") or {}
    looks = shots.look_names(folder)
    which = looks_said(looks, picks)
    understood = lab.understood(lab.last_answer(where))
    title = o.get("title") or f"A new look for {name}"
    what = (f"A new look for every screen of {name}, in {which}"
            + (", which you picked from the three drawn for it" if len(picks) == 1
               else ", which you ticked from the three drawn for it to combine them")
            + (f", with your note: {note.strip()}" if note.strip() else "") + ". Only how it looks changes, never "
            "what it does: the plan has Look steps only, and its design is written from your pick. If your note "
            "or what you said about a look asks for something the app doesn't do yet (real pictures where it "
            "has none, say), the plan adds that as a function step before the Look steps, and nothing more."
            + (f"\n\nWhat Claude understood: {understood}" if understood else ""))
    extra = (f"## The look you picked\n{which[0].upper() + which[1:]}, drawn on the page of "
             f"{name} on {day or time.strftime('%Y-%m-%d')}." + (f" Your note: {note.strip()}" if note.strip() else "")
             + "".join(f"\n- About look {n}" + (f" ({looks[int(n)]})" if looks.get(int(n)) else "") + f": {t}"
                       for n, t in sorted(said.items()))
             + "\n\n")
    file = _approve(where, name, title, o.get("cost") or "", what, o.get("risks") or "", proposals, day, extra)
    dest = where / LOOKS_DIR / file[:-3]            # in the project's own folder, never a shared one (2026-12-16)
    dest.mkdir(parents=True, exist_ok=True)
    for p in folder.iterdir():
        if p.is_file() and (p.name == shots.LOOKS_NOTE or any(p.stem == f"look-{n}" or p.stem.startswith(f"look-{n}-")
                                                              for n in picks)):
            shutil.copy2(p, dest / p.name)
    write_json(dest / "pick.json", {"pick": picks[0], "picks": picks, "note": note.strip(), "opinions": said,
                                    "at": time.time(), "project": name})
    taste.note_pick(proposals.parent / taste.QUEUE, name, folder, picks, note, said)
    put_looks_aside(where)
    return file


def not_now(where: Path) -> None:
    """Not now: the change is put aside, as dropped, and the map goes back to how Claude last
    answered it."""
    lab.drop_change(where, result="not now")
    rec = lab.change_record(where)
    rec.pop("offer", None)
    rec.pop("looks", None)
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
    the project's audits, as for any copy of a project: lab.setup_item). `project` is the app's copy
    of it (copies.view), never your folder. The reports and the requests of an earlier run there are
    removed first. Returns (the item's folder, its item.json)."""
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


# ---------- results: finished work in the app's copy, waiting for your folder ----------
#
# The app never writes in your folder (PRODUCT.md section 11, SPEC.md 5.9). Finished work (a batch of
# requests, or an idea about the project) goes into the app's copy of the project as one commit
# (bring_in), and waits there until you press Put it in a new folder or Update my folder
# (copies.deliver_new, deliver_update). projects\<name>\results.json lists them: {"id", "at",
# "from": "requests" or "idea", "requests": [ids] or "slug": the idea, "title", "files", "commit",
# "base", "state": ready (in the copy), delivered (your folder has it), left_out (Leave it out undid
# it in the copy)}. .map\results\<id>\ keeps, for an idea, its map and the project's map it started
# from (map.md, base-map.md), for merging its map changes into the project's.

RESULTS = "results.json"


def load_results(where: Path) -> list[dict]:
    data = read_json(where / RESULTS, [])
    return [b for b in data if isinstance(b, dict)] if isinstance(data, list) else []


def save_results(where: Path, items: list[dict]) -> None:
    write_json(where / RESULTS, items)


def result_folder(where: Path, rid: int) -> Path:
    return where / lab.MAP_DIR / "results" / str(rid)


def add_result(where: Path, **fields) -> dict:
    items = load_results(where)
    b = {"id": max((int(x.get("id", 0)) for x in items), default=0) + 1, "at": time.time(), "state": "ready", **fields}
    items.append(b)
    save_results(where, items)
    return b


def ready(where: Path) -> list[dict]:
    return [b for b in load_results(where) if b.get("state") == "ready"]


def bring_in(copy: Path, base: str, work: Path, since: str, message: str) -> str:
    """What changed in the lab copy `work` since its commit `since`, as one commit on `base`, taken
    into the app's copy of the project: a fast-forward when the copy is still at `base`, else a merge.
    Returns the commit. BranchError when it can't; the copy is then left as it was."""
    commit = branches.make_commit(copy, base, work, since, message)
    head = branches._out(branches._git(copy, "rev-parse", "HEAD"))
    if head == base:
        branches._git(copy, "merge", "-q", "--ff-only", commit)
        return commit
    p = branches._git(copy, "merge", "-q", "--no-edit", "-m", f"{message.splitlines()[0][:70]} (with newer work)",
                      commit, check=False)
    if p.returncode != 0:
        branches._git(copy, "merge", "--abort", check=False)
        raise branches.BranchError("it clashes with newer changes in the project (yours, or the app's work that "
                                   "waits for your folder)")
    return commit


def settle_results(name: str, project: dict, where: Path) -> list[str]:
    """Free, every pass and when you open the project's page: the results your folder now has are
    delivered (you pressed the button, or pulled them yourself), with their requests; an idea's map
    changes go into the project's map once no change of yours waits there. Returns notes."""
    import copies
    items = load_results(where)
    if not items:
        return []
    folder = copies.folder_of(project)
    notes, changed = [], False
    for b in items:
        if b.get("state") == "ready" and (folder / ".git").exists() and copies.contains(folder, b.get("commit", "")):
            b.update(state="delivered", delivered=time.time(), folder=str(folder))
            changed = True
            notes.append(f"your folder has “{b.get('title', '')}” now")
            for rid in b.get("requests") or []:
                update(where, int(rid), state="delivered", delivered=time.time())
        if b.get("map_pending") and _merge_idea_map(where, b):
            changed = True
    if changed:
        save_results(where, items)
    return notes


def leave_out(where: Path, project: dict, rid: int) -> str:
    """Leave it out, before it reaches your folder: the app's copy undoes the result (git revert), and
    its requests are dropped. Returns "" when done, or why it was kept."""
    items = load_results(where)
    b = next((x for x in items if int(x.get("id", 0)) == rid), None)
    if b is None or b.get("state") != "ready":
        return "it isn't waiting for your folder any more"
    copy = Path(project["path"])
    p = branches._git(copy, "revert", "--no-edit", b["commit"], check=False)
    if p.returncode != 0:
        branches._git(copy, "revert", "--abort", check=False)
        return "later work builds on it, so it can't be undone by itself: ask for the change you want instead"
    b.update(state="left_out", settled=time.time())
    save_results(where, items)
    for r in b.get("requests") or []:
        discard(where, int(r))
    return ""


def _merge_idea_map(where: Path, b: dict) -> bool:
    """An idea's work came into the app's copy: its map changes go into the project's map (maps.merge),
    once no change of yours waits there. False while it has to wait."""
    current = where / maps.MAP
    if lab.change_state(where) or lab.load_draft(where) is not None:
        return False
    b.pop("map_pending", None)
    folder = result_folder(where, b["id"])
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
