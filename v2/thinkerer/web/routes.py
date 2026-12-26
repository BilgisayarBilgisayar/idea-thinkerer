"""The app's addresses: which are its pages, what each asks for, and which files may go out (S2 brief, step 62).

Every answer comes from names that exist: nothing of a request's text is joined to a path before it has been
decoded segment by segment, matched against what is there, and checked with `files.safe`. Models: v1's
`raw_file` and `Handler.get`. `web/fixtures/ROUTES.json` holds the cases of `address`, for both languages.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qsl, quote, unquote_to_bytes

from ..context import Context
from ..store import apps, attachments, files, ideas, work

PAGES = {"/": "home", "/ideas": "ideas", "/apps": "apps", "/settings": "settings", "/activity": "activity"}
NAMED = {"app": "name", "idea": "key"}       # pages with a name in the path, and the query key it goes in as
MAX_ADDRESS = 2000
BAD_PERCENT = re.compile(r"%(?![0-9A-Fa-f]{2})")
ABOUT_TABS = ("requests", "audits", "rules")          # v1's tabs that are on About now
WORK_TABS = ("proposal", "guide", "progress")


@dataclass(frozen=True)
class Address:
    page: str
    query: Mapping[str, str]


def _control(text: str) -> bool:
    return any(unicodedata.category(c) == "Cc" for c in text)


def segment(raw: str) -> str | None:
    """One segment of a path, percent-decoded strictly as UTF-8; None for what isn't one plain name."""
    if BAD_PERCENT.search(raw):
        return None
    try:
        name = unquote_to_bytes(raw).decode("utf-8")
    except ValueError:
        return None
    if name in ("", ".", "..") or "/" in name or "\\" in name or _control(name):
        return None
    return name


def query_of(text: str) -> dict[str, str]:
    """The first value of each key ("+" is a space, an empty value stays)."""
    found: dict[str, str] = {}
    for key, value in parse_qsl(text, keep_blank_values=True):
        found.setdefault(key, value)
    return found


def address(url: object) -> Address | None:
    """One of the app's own pages, or None."""
    if not isinstance(url, str) or len(url) > MAX_ADDRESS or not url.startswith("/") or url.startswith("//") \
            or "\\" in url or _control(url):
        return None
    path, _, query = url.partition("#")[0].partition("?")
    if path in PAGES:
        return Address(PAGES[path], query_of(query))
    parts = path.split("/")
    if len(parts) != 3 or parts[1] not in NAMED:
        return None
    name = segment(parts[2])
    if name is None:
        return None
    return Address(parts[1], {**query_of(query), NAMED[parts[1]]: name})


def back(url: object) -> str:
    """`url` if it is one of the app's addresses, else "/"."""
    return url if isinstance(url, str) and address(url) is not None else "/"


# ---- what there is ------------------------------------------------------------------------------

def _apps(ctx: Context) -> dict[str, apps.App]:
    """The apps by name. One that is being approved is there from the moment all is copied into it (`flows/approval.py`):
    before that its privacy and its files may be missing, and the idea keeps its own page."""
    return {a.name: a for a in apps.apps(ctx, sync=False)
            if a.approving is None or a.approving.get("copied") is True}


def _app_names(ctx: Context) -> set[str]:
    return set(_apps(ctx))


def _app_page(name: str) -> str:
    return "/app/" + quote(name, safe="")


def _is_idea(ctx: Context, key: str) -> bool:
    """A line of the inbox has this key, or a proposal has this stem: one in ideas\\proposals\\, or one about an app
    (it lies in the app's folder from the start) that isn't approved."""
    return any(ideas.idea_key(line) == key for line in ideas.load_inbox(ctx)) \
        or any(p.stem == key and (p.app is None or p.status != "APPROVED") for p in ideas.load_proposals(ctx))


def _app_of_idea(ctx: Context, key: str) -> str | None:
    """The app an idea became (by its link, its proposal's folder, or an app's `from`), or None. A proposal about an
    app names that app and lies in its folder while it still waits, so what isn't approved has moved nowhere. An
    approval that stopped after the copies still has its link to write and the original, which says PROPOSED, to
    remove: there the app's own mark says it."""
    known = _apps(ctx)
    stems = {key}
    linked: str | None = None
    for line, entry in ideas.links(ctx).items():
        if not isinstance(entry, dict):
            continue
        proposal, app = entry.get("proposal"), entry.get("app")
        stem = proposal.removesuffix(".md") if isinstance(proposal, str) else None
        if ideas.idea_key(line) != key and stem != key:
            continue
        if linked is None and isinstance(app, str) and app in known:
            linked = app
        if stem:
            stems.add(stem)
    for name, a in known.items():
        if a.approving is not None and (a.approving.get("proposal") in stems or a.approving.get("idea_key") == key):
            return name
    proposals = [p for p in ideas.load_proposals(ctx) if p.stem in stems]
    if any(p.status != "APPROVED" for p in proposals):
        return None
    if linked is not None:
        return linked
    for p in proposals:
        if p.app is not None and p.app in known:
            return p.app
    return next((name for name, a in known.items() if stems & set(a.from_)), None)


def moved(ctx: Context, at: Address) -> str | None:
    """Where an idea's page leads once the idea is an app."""
    if at.page != "idea":
        return None
    app = _app_of_idea(ctx, at.query.get("key", ""))
    return None if app is None else _app_page(app)


def there(ctx: Context, at: Address) -> bool:
    """The app or idea the address names exists (other pages always do)."""
    if at.page == "app":
        return at.query.get("name") in _app_names(ctx)
    if at.page == "idea":
        return _is_idea(ctx, at.query.get("key", ""))
    return True


# ---- v1's addresses -----------------------------------------------------------------------------

def _tab(query: Mapping[str, str], fallback: str) -> str:
    """The query of the new app page for a v1 page's `tab` ("" for none), "?" included."""
    tab = query.get("tab", "")
    if tab == "map":
        kept = "".join(f"&{k}={quote(query[k], safe='')}" for k in ("in", "part") if k in query)
        return "?tab=map" + kept
    new = "about" if tab in ABOUT_TABS else "work" if tab in WORK_TABS else fallback
    return f"?tab={new}" if new else ""


def old(ctx: Context, path: str, query: Mapping[str, str]) -> str | None:
    """Where v1's `/project/<name>`, `/work/<slug>` and `/idea/<slug>` lead now, or None."""
    parts = path.split("/")
    if len(parts) != 3 or parts[0] or parts[1] not in ("project", "work", "idea"):
        return None
    name = segment(parts[2])
    if name is None:
        return None
    known = _app_names(ctx)
    if parts[1] == "project":
        return _app_page(name) + _tab(query, "") if name in known else None
    for item in work.all_work(ctx):
        if item.id == name and item.app in known:
            return _app_page(item.app) + _tab(query, "work")
    if parts[1] == "idea":
        return None                              # an idea or proposal is rule 1's and `moved`'s
    app = _app_of_idea(ctx, name)
    if app is not None:
        return _app_page(app) + _tab(query, "")
    return "/idea/" + quote(name, safe="") if _is_idea(ctx, name) else None


# ---- files that may go out ----------------------------------------------------------------------

def _file(root: Path, parts: list[str]) -> Path | None:
    """`root` and the parts, when that is a real file reached without a link (files.safe)."""
    if any(p.endswith((".", " ")) for p in parts):       # Windows drops these: another name for the same file
        return None
    try:
        path = files.safe(root, "/".join(parts))
        return path if path.is_file() else None
    except (files.UnsafePath, OSError):
        return None


def _picture_only(parts: list[str]) -> bool:
    return parts[-1].lower().endswith(".png")


def _of_an_app(parts: list[str]) -> bool:
    """The shapes of an app's files that may go out: attachments, and the .png pictures of looks."""
    if len(parts) >= 2 and parts[0] == attachments.ATTACH:
        return True
    if len(parts) >= 4 and parts[0] == "work" and parts[2] == attachments.ATTACH:
        return True
    if len(parts) >= 3 and parts[0] == "looks":
        return _picture_only(parts)
    return len(parts) >= 4 and parts[0] == "work" and parts[2] == "design" and _picture_only(parts)


def file_of(ctx: Context, path: str) -> Path | None:
    """The file of `/app/<name>/file/<path>` or `/idea/<key>/file/<path>`, or None."""
    raw = path.split("/")
    if len(raw) < 5 or raw[0] or raw[1] not in NAMED or raw[3] != "file":
        return None
    decoded = [segment(s) for s in (raw[2], *raw[4:])]
    names = [s for s in decoded if s is not None]
    if len(names) != len(decoded):
        return None
    owner, parts = names[0], names[1:]
    if raw[1] == "app":
        if owner not in _app_names(ctx) or not _of_an_app(parts):
            return None
        return _file(ctx.projects_dir, [owner, *parts])
    at = Address("idea", {"key": owner})
    if len(parts) < 2 or parts[0] not in (attachments.ATTACH, "wishes") \
            or (parts[0] == "wishes" and not _picture_only(parts)) or not there(ctx, at) or moved(ctx, at):
        return None
    return _file(ctx.ideas, [parts[0], owner, *parts[1:]])


def manual_of(ctx: Context, path: str) -> Path | None:
    """The MANUAL.html of `/manual/<app>` or `/manual/thinkerer`, or None."""
    raw = path.split("/")
    if len(raw) != 3 or raw[0] or raw[1] != "manual":
        return None
    name = segment(raw[2])
    known = _app_names(ctx)
    if name == "thinkerer" and name not in known:
        name = apps.SELF
    if name is None or name not in known:
        return None
    return _file(ctx.projects_dir, [name, "MANUAL.html"])
