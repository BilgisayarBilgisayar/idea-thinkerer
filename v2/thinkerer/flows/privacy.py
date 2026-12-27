"""The switches on About (G5 brief, step 40): Strict, and Gemini for building and for checking an app (E36, E41).

Stricter is at once and asks nothing; looser needs the user's yes to what was said (`asked`) and waits while a run is
going on the app. The order of the writes is the point: a switch that stops halfway leaves the app the stricter way, and
what runs on an app made more private is asked to stop once every setting is written. An app's switches stand in its
entry of projects.toml, or for an app without one in its own rules.json.
"""
from __future__ import annotations

import functools
import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine import activity, bases, lanes, queue
from ..store import apps, files, history, journal, runs, state, timeline
from ..store import work as work_store
from . import reads, rules

if TYPE_CHECKING:
    from ..context import Context

SWITCHES = ("strict", "allow_gemini", "gemini_checks")
OFF_WHEN_STRICT = ("allow_gemini", "gemini_checks", "mad_scientist")
ENDED = " What was running on the app was asked to stop."
NEVER = "A rule about this app's code keeps Gemini out of it. It is changed by hand, in projects.toml."
TEXTS = {("strict", True): "Turned Strict on: no open internet, and Gemini only where you allow it.",
         ("strict", False): "Turned Strict off: runs on this app may be given more again.",
         ("allow_gemini", True): "Let Gemini build this app.",
         ("allow_gemini", False): "Stopped Gemini building this app.",
         ("gemini_checks", True): "Let Gemini check this app's plans and code.",
         ("gemini_checks", False): "Stopped Gemini checking this app's plans and code."}

Works = list[tuple[Path, dict[str, Any], dict[str, Any]]]      # (folder, its rules.json, the `rules` table there)


class NeedsYes(rules.RuleError):
    """A looser setting without the user's yes."""


class Busy(rules.RuleError):
    """A looser setting while something is going on the app."""


class Stale(rules.RuleError):
    """The yes was to something else than what is there now."""


class _Nothing(Exception):
    """Another press did it while this one waited: the journal keeps no action."""


@dataclass(frozen=True)
class Asked:
    loosens: bool          # it gives runs more, so it needs the user's yes
    says: list[str]        # what that is, in plain words
    h: str                 # the state this was read from: the yes is to it


@dataclass
class _State:
    name: str
    spelled: str | None                  # the app's name as projects.toml has it; None without an entry
    settings: dict[str, Any]             # its switches, where it keeps them
    kept: dict[str, Any] | None          # what its rules.json holds; None: it can't be read
    own: dict[str, Any]                  # and its `rules` table
    works: Works                         # the work that can be read and written
    bases: list[Path]                    # the work folders that hold a shared start
    unread: bool                         # a work's rules can't be read, or a link on the way leads nowhere
    linked_strict: bool                  # a linked work folder says strict: nothing is written through a link
    has_copy: bool
    marked: bool                         # the copy is to be made again already
    finished: bool                       # the last change of its privacy was Strict on, carried through to its last write


def app_name(ctx: Context, app: str) -> str:
    """The app's own spelling; RuleError when there is none, or projects.toml can't be read."""
    if problem := apps.projects_problem(ctx):
        raise rules.RuleError(problem)
    for known in apps.apps(ctx, sync=False):
        if known.name.casefold() == app.casefold():
            try:
                apps.app_dir(ctx, known.name)
            except apps.AppError as err:
                raise rules.RuleError(str(err)) from err
            return known.name
    raise rules.RuleError(f"There is no app {app}.")


def _own(path: Path, name: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """(a rules.json, its `rules` table), or None when it can't be read or a history couldn't be added to it."""
    try:
        kept, own = reads._own_rules(path, name)
    except reads.RulesUnreadable:
        return None
    return (kept, own) if isinstance(kept.get("history") or [], list) else None


def _finished(kept: Mapping[str, Any]) -> bool:
    """Whether the app's history says, as the last about its privacy, that it was made strict (`_make_strict` writes that
    last)."""
    last = next((entry for entry in reversed(kept.get("history") or [])
                 if isinstance(entry, dict) and entry.get("rule") == "privacy"), {})
    return str(last.get("to")).casefold() == "strict"


def _read(ctx: Context, name: str) -> _State:
    projects = apps.read_projects(ctx)
    found = apps.project_section(projects, name)
    if found is None and any(spelled.casefold() == name.casefold() for spelled in projects):
        raise rules.RuleError(f"projects.toml: {name} isn't a table.")
    records = apps.app_dir(ctx, name)
    app = _own(records / reads.RULES_FILE, f"{name}'s {reads.RULES_FILE}")
    works: Works = []
    held: list[Path] = []
    unread = linked_strict = False
    try:
        reads.work_rules(ctx, name)              # what makes the app count as strict, a link that leads nowhere too
    except reads.RulesUnreadable:
        unread = True
    try:
        folders = sorted((records / "work").iterdir())
    except FileNotFoundError:
        folders = []
    except OSError:
        folders = []
    for folder in folders:
        try:
            files.safe(ctx.projects_dir, f"{name}/work/{folder.name}")
        except files.UnsafePath:
            there = _own(folder / reads.RULES_FILE, folder.name)
            linked_strict = linked_strict or there is None or str(there[1].get("privacy")).casefold() == "strict"
            continue
        if not folder.is_dir():
            continue
        if (work_store.load_item(folder) or {}).get(bases.BASE_KEY) is not None:
            held.append(folder)
        if (there := _own(folder / reads.RULES_FILE, folder.name)) is None:
            unread = True                        # also for a history nothing can be added to
        else:
            works.append((folder, *there))
    record = files.read_json(records / "app.json", None)
    return _State(name, found[0] if found else None, dict(found[1]) if found else dict(app[1]) if app else {},
                  app[0] if app else None, app[1] if app else {}, works, held, unread, linked_strict,
                  (ctx.copies / name).is_dir(), isinstance(record, dict) and record.get("refresh_copy") is True,
                  app is not None and _finished(app[0]))


def _is_on(value: Any) -> bool:
    """Whether a switch that is turned off has to be written: not for "never", which says more than off."""
    return value is not None and value is not False and str(value).strip().casefold() != "never"


def _open(own: Mapping[str, Any]) -> bool:
    return bool(rules.said("internet", own.get("internet")) == "open")


def _changes(ctx: Context, st: _State, switch: str, on: bool) -> list[str]:
    """What the switch would change; [] when there is nothing to do. A Strict on that stopped halfway is done again."""
    if switch != "strict":
        differs = st.settings.get(switch) is not True if on else _is_on(st.settings.get(switch))
        return [switch] if differs else []
    if not on:
        return ["privacy"] if reads.strict_app(ctx, st.name) else []
    if str(st.settings.get("privacy")).casefold() == "strict" and st.finished:
        return []
    opened = _open(st.settings) or any(_open(own) for _folder, _kept, own in st.works)
    return ["privacy", *(key for key in OFF_WHEN_STRICT if _is_on(st.settings.get(key))),
            *(["internet"] if opened else [])]


def _paths(ctx: Context, st: _State, switch: str, on: bool) -> list[Path]:
    """The files the switch writes, for its journal entry."""
    records = apps.app_dir(ctx, st.name)
    paths = [records / reads.RULES_FILE]
    if st.spelled is not None:
        paths.append(ctx.data / "projects.toml")
    if switch == "strict":
        if st.has_copy and not st.marked:
            paths.append(records / "app.json")
        paths += [folder / reads.RULES_FILE for folder, _kept, own in st.works if (_open(own) if on else "privacy" in own)]
        if on:
            paths += [folder / work_store.ITEM for folder in st.bases]
    return [path for path in paths if not path.is_symlink()]


def _with(ctx: Context, kept: Mapping[str, Any], own: Mapping[str, Any], key: str, before: Any, after: Any,
          by: str) -> dict[str, Any]:
    """A rules.json with `own` as its rules and the change in its history."""
    entry = {"at": ctx.clock(), "rule": key, "from": before, "to": after, "by": by}
    earlier = kept.get("history") or []
    return {**kept, "rules": dict(own), "history": [*earlier, entry][-rules.MAX_HISTORY:]}


def _set(ctx: Context, st: _State, values: dict[str, Any], by: str, *, ends: bool = False, noted: bool = True) -> None:
    """Write switches where the app keeps them, in one write: all of them or none. `ends`: the caller stops what is
    running on the app also when this fails, and the error says so. `noted`: with its history, where that is the same file."""
    if st.spelled is not None:
        try:
            apps.set_project_values(ctx, st.spelled, values)
        except apps.AppError as err:
            raise rules.RuleError(str(err) + (ENDED if ends else "")) from err
        return
    if st.kept is None:
        raise rules.RuleError(f"{st.name}'s rules.json can't be read, so it can't be changed." + (ENDED if ends else ""))
    key = "privacy" if "privacy" in values else next(iter(values))
    own = {**st.own, **values}
    files.write_json(apps.app_dir(ctx, st.name) / reads.RULES_FILE,
                     _with(ctx, st.kept, own, key, st.settings.get(key), values[key], by) if noted
                     else {**st.kept, "rules": own})


def _note(ctx: Context, st: _State, key: str, value: Any, by: str) -> None:
    """The history entry of a registered app, whose switch itself stands in projects.toml. `key` is taken out of the
    rules.json's own rules, where a "strict" would still count."""
    if st.spelled is not None and st.kept is not None:
        own = {k: v for k, v in st.own.items() if k != key}
        files.write_json(apps.app_dir(ctx, st.name) / reads.RULES_FILE,
                         _with(ctx, st.kept, own, key, st.settings.get(key), value, by))


def _mark_copy(ctx: Context, st: _State) -> None:
    """`refresh_copy` in app.json: the copy is to be made again under the new privacy. Until then `reads.guard` holds the
    runs of an app that became strict, as long as the copy has files that its rules mark as data."""
    if not st.has_copy or st.marked:
        return
    path = apps.app_dir(ctx, st.name) / "app.json"
    with ctx.lock(f"app-{st.name}"):
        record = files.read_json(path, None)
        if not isinstance(record, dict):
            if path.exists():                       # broken: it is left as it is
                return
            record = {"name": st.name, "title": st.name, "kind": "your_folder"}
        files.write_json(path, {**record, "refresh_copy": True})


def _make_strict(ctx: Context, st: _State, by: str) -> None:
    """Strict on. The first write already keeps Gemini out and the internet closed; the last is the history's word that
    all of it is done, and until it is there a second press does the whole again. So an old word of that kind, from before
    the setting was changed by hand, is answered in the history before anything else."""
    if st.spelled is None and st.kept is None:     # no place to write it: the app counts as strict as it is
        runs.stop_live(ctx, st.name, runs.PRIVATE)
        raise rules.RuleError(f"{st.name}'s rules.json can't be read, so it can't be changed. The app counts as strict "
                              "until then, and what was running on it was asked to stop.")
    values: dict[str, Any] = {"privacy": "strict", **{k: False for k in OFF_WHEN_STRICT if _is_on(st.settings.get(k))}}
    if _open(st.settings):
        values["internet"] = "packages"
    try:                                         # whatever fails, what is running ends: it has the looser rules
        if st.finished and st.kept is not None:
            st.kept = _with(ctx, st.kept, st.own, "privacy", "strict", st.settings.get("privacy"), "hand")
            files.write_json(apps.app_dir(ctx, st.name) / reads.RULES_FILE, st.kept)
        _set(ctx, st, values, by, ends=True, noted=False)
        _mark_copy(ctx, st)
        for folder, kept, own in st.works:
            if _open(own):
                files.write_json(folder / reads.RULES_FILE,
                                 _with(ctx, kept, {**own, "internet": "packages"}, "internet", "open", "packages", by))
        for folder in dict.fromkeys([*st.bases, *(folder for folder, _kept, _own in st.works)]):
            held = (work_store.load_item(folder) or {}).get(bases.BASE_KEY)     # as it is now: one may be saved just now
            if held is None:
                continue
            if isinstance(held, dict):           # X054: the conversation itself goes too, not only its name here
                activity.drop_transcript(ctx, str(held.get("id")))
            work_store.update_item(ctx, st.name, folder.name, {}, drop=[bases.BASE_KEY])
    finally:
        runs.stop_live(ctx, st.name, runs.PRIVATE)
    if st.kept is not None:                      # "privacy" stays in a registered app's own rules: only the history
        own = st.own if st.spelled is not None else {**st.own, **values}
        files.write_json(apps.app_dir(ctx, st.name) / reads.RULES_FILE,
                         _with(ctx, st.kept, own, "privacy", st.settings.get("privacy"), "strict", by))


def _entry(ctx: Context, name: str, text: str) -> int:
    return timeline.append(ctx, {"who": "you", "kind": "decision", "text": text}, app=name)


def _put_back(path: Path, was: bytes | None) -> None:
    if was is None:
        files.unlink(path)
    else:
        files.write_bytes(path, was)


def _allow(ctx: Context, st: _State, key: str, value: Any, text: str) -> int:
    """The write that lets a run have more, last of all: the history and the conversation first, both taken back if
    anything fails. The entry's seq."""
    rules_file = apps.app_dir(ctx, st.name) / reads.RULES_FILE
    undo: list[Callable[[], object]] = []
    try:
        if st.spelled is not None:
            was = files.read_bytes(rules_file) if rules_file.exists() else None
            _note(ctx, st, key, value, "page")
            undo.append(functools.partial(_put_back, rules_file, was))
        seq = _entry(ctx, st.name, text)
        undo.append(functools.partial(timeline.remove, ctx, {seq}, app=st.name))
        _set(ctx, st, {key: value}, "page")
    except BaseException:
        for back in reversed(undo):
            try:
                back()
            except (OSError, ValueError, files.Locked) as err:
                ctx.log.warning("%s: a switch that failed left its record (%s)", st.name, type(err).__name__)
        raise
    return seq


def _lift(ctx: Context, st: _State) -> int:
    """Strict off: every place that says strict, the app's own setting last."""
    if st.kept is None or st.unread or st.linked_strict:
        raise rules.RuleError(f"A rules file of {st.name} can't be read, or says strict through a link, so Strict stays "
                              "on.")
    if str(st.settings.get("privacy")).casefold() != "strict":   # only a work said so: the app's own holds it first
        _set(ctx, st, {"privacy": "strict"}, "page", noted=False)
        st = _read(ctx, st.name)
    _mark_copy(ctx, st)
    for folder, kept, own in st.works:
        if "privacy" in own:
            rest = {k: v for k, v in own.items() if k != "privacy"}
            files.write_json(folder / reads.RULES_FILE,
                             _with(ctx, kept, rest, "privacy", own["privacy"], None, "page"))
    return _allow(ctx, st, "privacy", "normal", TEXTS["strict", False])


def _going(ctx: Context, name: str) -> bool:
    """Whether anything is going on the app: a run, the pass's task, or a reply being written. A question that waits for
    the user's answer is nothing going."""
    low = name.casefold()
    holder = (state.lock_holder(ctx) or {}).get("app")
    return (bool(runs.live_on(ctx, name)) or (isinstance(holder, str) and holder.casefold() == low)
            or any(key.casefold() == f"app:{low}" and how == "answering"
                   for key, how in lanes.busy(ctx, ctx.clock()).items()))


def _hash(st: _State, switch: str, on: bool) -> str:
    seen = [st.name, switch, on, st.settings, st.kept is None, st.own,
            [[folder.name, own] for folder, _kept, own in st.works], st.unread, st.linked_strict, st.has_copy]
    return hashlib.sha256(json.dumps(seen, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _says(st: _State, switch: str) -> list[str]:
    """What the user says yes to."""
    if switch == "allow_gemini":
        return ["Gemini may build this app even while it is strict: its plans and code are sent to Google."]
    if switch == "gemini_checks":
        return ["Gemini may check this app even while it is strict: the plans and code it checks are sent to Google."]
    says = ["The app stops being strict, and so does every piece of its work.",
            "A rule about its code still keeps Gemini out." if not queue.checks_allowed(st.settings, "normal") else
            "Gemini may read its plans and code again, and can be chosen to build it.",
            "The open internet can be chosen for it again."]
    if st.has_copy:
        says.append("Its copy is made again, now with the data files that were kept out.")
    return says


def _check(switch: str) -> None:
    if switch not in SWITCHES:
        raise rules.RuleError("There is no such switch.")


def asked(ctx: Context, app: str, switch: str, on: bool) -> Asked:
    """What pressing the switch would mean, for the page to show before it is pressed."""
    _check(switch)
    st = _read(ctx, app_name(ctx, app))
    loosens = (switch == "strict") != on and bool(_changes(ctx, st, switch, on))
    return Asked(loosens, _says(st, switch) if loosens else [], _hash(st, switch, on))


def set_switch(ctx: Context, app: str, switch: str, on: bool, *, confirmed: bool = False,
               h: str | None = None) -> list[str]:
    """Press a switch: the names of what changed, [] (and nothing written) when there was nothing to change. A looser
    setting needs `confirmed` and the `h` of `asked`: NeedsYes, Stale, and Busy while something runs on the app.
    RuleError when it can't be done; an OSError leaves the app the stricter way."""
    _check(switch)
    name = app_name(ctx, app)
    st = _read(ctx, name)
    if on and switch != "strict" and str(st.settings.get("gemini_checks")).strip().casefold() == "never":
        raise rules.RuleError(NEVER)
    if not _changes(ctx, st, switch, on):
        if switch != "strict" and not on:        # off already: a run that couldn't be asked to stop then is asked again
            runs.stop_live(ctx, name, runs.PRIVATE)
        return []
    loosening = (switch == "strict") != on
    label = f"{name}: {TEXTS[switch, on]}"
    # one-way: a switch that made the app more private is not offered to be taken back
    try:
        with journal.action(ctx, "privacy", label, _paths(ctx, st, switch, on), app=name,
                            loosens_back=not loosening) as act:
            with reads._lock(ctx, name):
                st = _read(ctx, name)              # again: it may have changed while the locks were waited for
                changed = _changes(ctx, st, switch, on)
                seq = _press(ctx, st, switch, on, bool(changed), confirmed, h)
            act.appended(seq, app=name)
    except _Nothing:
        return []
    commit(ctx, label, [*_paths(ctx, st, switch, on), timeline.path(ctx, app=name)])
    return changed


def _press(ctx: Context, st: _State, switch: str, on: bool, differs: bool, confirmed: bool, h: str | None) -> int:
    """What `set_switch` does with the locks held; the seq of its entry in the conversation."""
    if (switch == "strict") != on:
        if not confirmed:
            raise NeedsYes("This gives runs on the app more, so it needs your yes.")
        if h != _hash(st, switch, on):
            raise Stale("Something changed since you were asked. Look again.")
        if _going(ctx, st.name):
            raise Busy("Something is running on this app. Try again when it has ended.")
    if not differs:
        raise _Nothing
    if switch == "strict" and on:
        _make_strict(ctx, st, "page")
        return _entry(ctx, st.name, TEXTS[switch, on])
    if switch == "strict":
        return _lift(ctx, st)
    if on:
        return _allow(ctx, st, switch, True, TEXTS[switch, on])
    try:
        _set(ctx, st, {switch: False}, "page", ends=True)
        _note(ctx, st, switch, False, "page")
        return _entry(ctx, st.name, TEXTS[switch, on])
    finally:
        runs.stop_live(ctx, st.name, runs.PRIVATE)


def commit(ctx: Context, message: str, paths: list[Path]) -> None:
    """The change in the projects' own history; projects.toml isn't kept there."""
    history.commit(ctx, "projects", message, [path for path in paths if path.is_relative_to(ctx.projects_dir)])


# ---- for a rule from the conversation (`rule_card.py`), inside the action that is its own ----------------------

def strict_files(ctx: Context, name: str) -> list[Path]:
    """The files `make_strict` would write; [] when the app's own setting is strict already, with nothing left undone."""
    st = _read(ctx, name)
    return _paths(ctx, st, "strict", True) if _changes(ctx, st, "strict", True) else []


def make_strict(ctx: Context, name: str, by: str) -> None:
    """The whole of Strict on, without its conversation entry."""
    with reads._lock(ctx, name):
        st = _read(ctx, name)
        if _changes(ctx, st, "strict", True):
            _make_strict(ctx, st, by)
