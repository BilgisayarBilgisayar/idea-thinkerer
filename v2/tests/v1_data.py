"""A made-up v1 folder with every case of SPEC 9.4, for steps 83 to 87 (the S1 brief's table says what is where).

`build(base)` makes `base\\v1` and the user's folders under `base\\folders\\`. Every name and text is invented.
Two builds give the same bytes, but for the places that hold the folder's own path: projects.toml and the
item.json files. Files v1's runner writes have its shapes, with CRLF as it writes them on Windows.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

DATE = "2026-11-02T09:00:00+00:00"          # of every commit
AT = 1_793_610_000.0                        # the same moment, for the times written in the files
NO_COMMIT = "0" * 40                        # where there is no git to ask
UNPROPOSED = "a sundial for the balcony"    # an idea with files and no proposal
PNG = b"\x89PNG\r\n\x1a\nmade up"


def git(cwd: Path, *args: str) -> str:
    """git in `cwd`, deaf to the user's settings and to any GIT_* variable (a hook sets GIT_DIR)."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TEMPLATE_DIR="",
               GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.com", GIT_AUTHOR_DATE=DATE,
               GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.com", GIT_COMMITTER_DATE=DATE)
    settings = ("init.defaultBranch=main", "core.autocrlf=false", f"core.excludesFile={os.devnull}",
                f"core.attributesFile={os.devnull}", "core.fsmonitor=false", "gc.auto=0", "maintenance.auto=false")
    done = subprocess.run(["git", *(x for s in settings for x in ("-c", s)), *args], cwd=cwd, env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    if done.returncode:
        raise RuntimeError(f"git {args[0]} failed: {done.stderr.strip()[:300]}")
    return done.stdout.strip()


def _own_settings(repo: Path) -> None:
    """So that a later commit in it needs nothing of the user's either."""
    for key, value in (("user.name", "Test"), ("user.email", "test@example.com"), ("commit.gpgsign", "false"),
                       ("core.autocrlf", "false")):
        git(repo, "config", key, value)


def _repository(folder: Path) -> None:
    git(folder, "init", "-q")
    _own_settings(folder)
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "as it was")


def _copy(folder: Path, dest: Path, *without: str) -> None:
    """The app's copy of a folder, made as v1's copies.make does it."""
    git(dest.parent, "clone", "-q", "--no-hardlinks", "--no-checkout", str(folder), dest.name)
    _own_settings(dest)
    if without:
        git(dest, "sparse-checkout", "set", "--no-cone", "/*", *(f"!{p}" for p in without))
    git(dest, "checkout", "-q")


def _put(root: Path, rel: str, text: str | bytes, newline: str = "\n") -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text if isinstance(text, bytes) else text.replace("\n", newline).encode("utf-8"))


def _json(root: Path, rel: str, value: object) -> None:
    _put(root, rel, json.dumps(value, indent=1, ensure_ascii=False), "\r\n")


def _hash(text: str) -> str:
    """v1's lab.guide_hash: of the text as the user sees it."""
    norm = "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").split("\n")).strip()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def _attach(folder: Path, name: str, data: bytes, note: str) -> None:
    """One attached file, with the index.json and NOTES.md v1's attachments.save writes."""
    _put(folder, name, data)
    _json(folder, "index.json", [{"name": name, "kind": "file", "note": note, "added": "2026-11-02",
                                  "bytes": len(data)}])
    what = "an image" if name.endswith(".png") else "a file"
    _put(folder, "NOTES.md", "# Attachments\n\nFiles the user attached, each with their comment on what it is and what "
                             "to take from it. Open one when your task needs it (images and PDFs can be read too). "
                             f"Never change them.\n\n## {name}\n({what}; added 2026-11-02)\n\n{note}\n", "\r\n")


# ---------- the texts ----------

# stem: (title, status, origin, inbox line, where it lives)
PROPOSALS = {
    "film-shelf-for-my-evenings": ("Film shelf for my evenings", "APPROVED", "Your ideas", "a film shelf for my evenings",
                                   "New app in lab\\film-shelf-for-my-evenings\\app\\."),
    "a-new-look-for-film-shelf": ("A new look for the film shelf", "APPROVED", "Your ideas",
                                  "a new look for the film shelf", "film-shelf, worked on in the app's own copy of it."),
    "sort-notes-by-place": ("Sort notes by place", "APPROVED", "Your ideas", "sort my notes by place",
                            "note-keeper, worked on in the app's own copy of it."),
    "rain-watcher": ("Rain watcher", "APPROVED", "Your ideas", "a rain watcher for the balcony",
                     "New app in lab\\rain-watcher\\app\\."),
    "quiet-timer": ("Quiet timer", "PROPOSED", "Your ideas", "a quiet timer for reading",
                    "New app in lab\\quiet-timer\\app\\."),
    "seed-swap-list": ("Seed swap list", "PROPOSED", "Gemini's suggestion", "a seed swap list for the neighbours",
                       "New app in lab\\seed-swap-list\\app\\."),
}


def _proposal(stem: str) -> str:
    title, status, origin, line, where = PROPOSALS[stem]
    return (f"# {title}\nStatus: {status}\nOrigin: {origin}\nInbox line: \"{line}\"\nPriority:\n"
            "Cost estimate: about 1 windows over 2 steps\n\n## Your notes\n\n## What it is\nA made-up app for the tests.\n\n"
            f"## Plan\n1. Start: the files (about 5% of a window)\n\n## Where it lives\n{where}\n")


AUDIT_SETUP = ("# Audit setup: note-keeper\nStatus: PROPOSED\nOrigin: Claude's suggestion\nKind: audit setup\n"
               "Project: note-keeper\nPriority:\n\n## Your notes\n\n## Audit units\n- `places/`: places (2 files, 1 KB)\n")


def _inbox() -> str:
    mine = [p[3] for p in PROPOSALS.values() if p[2] == "Your ideas"]
    return ("# Ideas\n\nOne idea per line.\n\n## Your ideas\n" + "".join(f"- {x}\n" for x in [*mine, UNPROPOSED])
            + "\n## Gemini's suggestions\n- a seed swap list for the neighbours\n- a tide table for the pond\n")


def _map(title: str, one: str, two: str) -> str:
    return (f"# Map: {title}\n\n## Parts\n- {one}: {one.title()} | what you keep\n  code: {one}/\n"
            f"- {two}: {two.title()} | what you see\n\n## Connections\n- {two} -> {one}: reads\n")


def _item(v1: Path, slug: str, item: dict[str, object], state: str, parts: tuple[str, str],
          newline: str = "\n", **guide: object) -> None:
    """A piece of approved work in lab\\<slug>\\, with its guide book approved."""
    title, *_ = PROPOSALS[slug]
    at, done = f"lab/{slug}", state == "DONE"
    _json(v1, f"{at}/item.json", {"slug": slug, "proposal": f"{slug}.md", "created": AT, "step_bases": {},
                                  "last_run": {"at": AT, "ok": True, "stop": "finished", "player": "claude"}, **item})
    _put(v1, f"{at}/PROPOSAL.md", _proposal(slug), "\r\n")
    _put(v1, f"{at}/PLAN.md", f"# Plan: {title}\n\n## Conventions\nPython, plain files.\n\n## Step 01: Start\n- **Goal:** it "
                              "starts.\n\n## Step 02: Screens\n- **Goal:** it shows.\n\n## Brief groups\n- Steps 01-02: one "
                              "working piece\n")
    _put(v1, f"{at}/PROGRESS.md", f"State: {state}\n\n## Steps\n- [x] 01 Start: the files (about 5% of a window)\n"
                                  f"- [{'x' if done else ' '}] 02 Screens: what you see (about 4% of a window)\n\n"
                                  "## Notes for the next run\n")
    map_text = _map(title, *parts)
    book = (f"# Guide: {title}\n\n## Before you approve\n- It runs on this PC only.\n\n## In short\nA made-up app.\n\n"
            + "".join(f"## Part: {p}\nWhat {p} does for you.\n\n" for p in parts))
    _put(v1, f"{at}/MAP.md", map_text, newline)
    _put(v1, f"{at}/GUIDE.md", book, newline)
    _put(v1, f"{at}/.guide/agreed.md", book, newline)
    _json(v1, f"{at}/.guide/state.json", {"agreed": _hash(book), "map": _hash(map_text), "approved": True,
                                          "agreed_at": AT, **guide})


# ---------- the parts of the folder ----------

def _folders(base: Path) -> dict[str, Path]:
    """The user's own folders of the three registered projects."""
    contents = {
        "film-shelf": {"shelf.py": "FILMS = ['The Paper Lantern']\n", "README.md": "# Film shelf\n"},
        "note-keeper": {"notes.py": "NOTES = []\n", "places/home.py": "PLACE = 'home'\n"},
        "lab-notes": {"main.py": "print('made up')\n", "readings/garden.csv": "day,value\n1,17\n",
                      ".claude_audits/config.json": '{"never_read": ["readings/"]}\n'},
    }
    for name, texts in contents.items():
        for rel, text in texts.items():
            _put(base / "folders" / name, rel, text)
    return {name: base / "folders" / name for name in contents}


def _projects_toml(v1: Path, folders: dict[str, Path]) -> None:
    def path(folder: Path) -> str:
        return f"path = {json.dumps(str(folder), ensure_ascii=False)}\n"

    _put(v1, "projects.toml", "# The registered projects (made up).\n"
         + f"[projects.film-shelf]\n{path(folders['film-shelf'])}\n"
         + f"[projects.note-keeper]\n{path(folders['note-keeper'])}\n"
         + f"[projects.lab-notes]\n{path(folders['lab-notes'])}privacy = \"strict\"\n"
         + "extra_deny = [\"Read(readings/)\"]\n\n"
         + f"[projects._claude]\n{path(v1)}")


def _ideas(v1: Path) -> None:
    _put(v1, "ideas/.gitignore", "attachments/\n")
    _put(v1, "ideas/inbox.md", _inbox())
    for stem in PROPOSALS:
        _put(v1, f"ideas/proposals/{stem}.md", _proposal(stem))
    _put(v1, "ideas/proposals/audit-setup-note-keeper.md", AUDIT_SETUP)
    _put(v1, "ideas/about-me.md", "# About me (made up)\nI like small calm apps.\n\n## Taste\n- Large type.\n")
    _put(v1, "ideas/learned.md", "# What idle runs learned from your decisions\n\n- 2026-11-02: approved Rain watcher.\n")
    _json(v1, "ideas/taste.json", [{"at": AT, "app": "film-shelf", "picks": [2], "note": "calmer", "opinions": {},
                                    "looks": {"2": {"name": "Paper", "about": "Warm and plain."}}}])
    _json(v1, "ideas/looks/a-new-look-for-film-shelf/pick.json",
          {"pick": 2, "picks": [2], "note": "calmer", "opinions": {}, "at": AT, "project": "film-shelf"})
    _put(v1, "ideas/looks/a-new-look-for-film-shelf/look-2.html", "<h1>Paper</h1>\n")
    key = "idea-" + hashlib.sha256(UNPROPOSED.encode("utf-8")).hexdigest()[:10]
    _attach(v1 / "ideas" / "attachments" / "quiet-timer", "sounds.txt", b"rain\nfire\n", "Sounds I would like.")
    _attach(v1 / "ideas" / "attachments" / key, "sketch.png", PNG, "Where the shadow falls.")


def _lab(v1: Path, folders: dict[str, Path], commits: dict[str, str]) -> None:
    def copied(name: str) -> dict[str, object]:
        """What item.json says of a copy of a project."""
        return {"project": name, "kind": "repo", "project_path": str(v1 / "copies" / name),
                "base_commit": commits.get(name, NO_COMMIT), "baseline": NO_COMMIT}

    app: dict[str, object] = {"project": None, "kind": "app", "baseline": NO_COMMIT}
    _item(v1, "film-shelf-for-my-evenings", {**app, "home": str(folders["film-shelf"])}, "DONE", ("shelf", "picks"))

    _item(v1, "a-new-look-for-film-shelf", copied("film-shelf"), "ACTIVE", ("shelf", "screens"))
    _json(v1, "lab/a-new-look-for-film-shelf/.guide/design.json",
          {"tried": AT, "offered": AT, "pick": 2, "picks": [2], "note": "calmer", "opinions": {}, "picked": AT})

    at = "lab/sort-notes-by-place"
    _item(v1, "sort-notes-by-place", copied("note-keeper"), "ACTIVE", ("notes", "places"), newline="\r\n",
          change={"state": "asks", "round": 1, "since": AT}, attached=["map.png"])
    _put(v1, f"{at}/.guide/change-20261101-0900.md", "You: group them by town.\n\nWhat I understood: by town.\n")
    _put(v1, f"{at}/GUIDE-CHANGE.md", "Group the notes by town, not by street.\n")
    _attach(v1 / at / "attachments", "map.png", PNG, "My own sketch of the places.")

    _item(v1, "rain-watcher", {**app, "base_session": {"id": "made-up-session", "at": AT}}, "ACTIVE", ("rain", "alerts"))

    _json(v1, "lab/note-keeper-requests/item.json",
          {"slug": "note-keeper-requests", "requests": True, "created": AT, "step_bases": {}, "last_run": None,
           **copied("note-keeper")})
    _put(v1, "lab/note-keeper-requests/requests/1.md", "Make the search ignore capitals.\n")


def _project_pages(v1: Path) -> None:
    """projects\\<name>\\: what v1 keeps for a registered project."""
    _put(v1, "projects/.gitignore", "attachments/\n")
    _put(v1, "projects/film-shelf/MAP.md", _map("Film shelf", "shelf", "picks"))
    keeper = v1 / "projects" / "note-keeper"
    text = _map("Note keeper", "notes", "places")
    _put(keeper, "MAP.md", text)
    _json(keeper, "requests.json",
          [{"id": 1, "at": AT, "understood": "The search ignores capitals.", "answer": "Done.", "parts": ["notes"],
            "size": 3, "record": "", "map": _hash(text), "state": "ready", "result": 1}])
    _json(keeper, "results.json",                     # its commits are made up: they must not differ between builds
          [{"id": 1, "at": AT, "state": "ready", "from": "requests", "requests": [1], "title": "The search",
            "files": ["notes.py"], "commit": "1" * 40, "base": "2" * 40}])
    _json(keeper, "units.json", {"add": ["places/"]})


def _state(v1: Path) -> None:
    lines = {p[3]: {"proposal": f"{stem}.md", "at": AT} for stem, p in PROPOSALS.items()}
    _json(v1, "state/inbox.json", lines)
    _json(v1, "state/proposals.json", {f"{stem}.md": {"status": p[1], "since": AT} for stem, p in PROPOSALS.items()})
    _json(v1, "state/decisions.json", [{"proposal": "rain-watcher.md", "title": "Rain watcher", "from": "PROPOSED",
                                        "to": "APPROVED", "at": AT, "learned": True}])
    _json(v1, "state/attempts.json", {"execute:sort-notes-by-place:step:2": 1})
    _json(v1, "state/settings.json", {"start_windows": False, "own_window_cap": 60, "home_look": "loop"})
    _json(v1, "state/keep_going.json", {"sort-notes-by-place": {"since": AT}})
    _json(v1, "state/hold.json", {"execute:rain-watcher": "waiting for the gauge"})
    _json(v1, "state/meta.json", {"alerts": [], "own_windows": [], "last_suggestion": AT})
    _json(v1, "state/council.json", {})
    titles = ["Film shelf for my evenings: detail the plan", "Sort notes by place: answer your guide change",
              "Sort notes by place: change the plan to match the guide", "Rain watcher: write the plan"]
    _json(v1, "state/runs.json",
          [{"id": f"20261102-09000{n}-execute", "kind": "execute", "title": title, "file": "", "ok": True, "note": "",
            "stop": "finished", "started": AT + n, "ended": AT + n + 60, "usage_before": 10, "usage_after": 14,
            "cost_usd": 0.5, "model": "opus"} for n, title in enumerate(titles)])
    _put(v1, "logs/2026-11-02.log", "09:00 a made-up pass\n")
    _put(v1, "logs/2026-11-02/20261102-090000-execute.txt", "made-up run\n")
    _put(v1, "PAUSE", "paused for the tests\n")


def build(base: Path, *, with_git: bool = True) -> Path:
    """Make `base\\v1` (returned) and `base\\folders\\<name>`."""
    base = Path(base).resolve()
    v1 = base / "v1"
    v1.mkdir(parents=True)
    folders = _folders(base)
    commits: dict[str, str] = {}
    if with_git:
        (v1 / "copies").mkdir()
        for name, folder in folders.items():
            _repository(folder)
            _copy(folder, v1 / "copies" / name, *(("readings/",) if name == "lab-notes" else ()))
            commits[name] = git(v1 / "copies" / name, "rev-parse", "HEAD")
    _projects_toml(v1, folders)
    _ideas(v1)
    _lab(v1, folders, commits)
    _project_pages(v1)
    _state(v1)
    if with_git:
        _repository(v1 / "ideas")
        _repository(v1 / "projects")
    return v1
