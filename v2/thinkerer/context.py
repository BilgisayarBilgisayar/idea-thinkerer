"""Context: the data root and everything a function needs from outside (SPEC 3.1).

Nothing here is read at import time. The data root has no default: a missing setting is an error, never
a fall-back onto the live data of v1.
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping

from . import config as config_module
from .store import files

LOCK_KEY = re.compile(r"[A-Za-z0-9_.-]{1,160}")

V1_FOLDERS = ("ideas", "projects", "lab", "state", "logs", "copies", "runner")   # v1's, under a v1 root
NO_ROOT = "No data folder: give --data, set THINKERER_DATA, or put data_root in v2\\local.toml"


class DataRootError(Exception):
    """The base of the two errors below, for callers that report either."""


class NoDataRoot(DataRootError):
    """No data root was given anywhere."""


class BadDataRoot(DataRootError):
    """A root v2 must never use (the code, a v1 root or one of v1's folders)."""


def _parts(path: Path) -> tuple[str, ...]:
    return tuple(os.path.normcase(p) for p in path.parts)       # case ignored on Windows


def _inside(child: Path, parent: Path) -> bool:
    """child is parent or under it, compared by whole path parts (so root-old isn't inside root)."""
    a, b = _parts(child), _parts(parent)
    return a[:len(b)] == b


def _is_v1_root(path: Path) -> bool:
    return (path / "runner" / "idle_runner.py").is_file()


def check_data_root(path: Path, code: Path) -> Path:
    """The resolved `path`, or BadDataRoot saying why it can't be a data root."""
    root, code = Path(path).resolve(), Path(code).resolve()
    if _inside(root, code):
        raise BadDataRoot(f"{root} is the code folder or inside it")
    if _inside(code, root):
        raise BadDataRoot(f"{root} contains the code folder")
    if _is_v1_root(root):
        raise BadDataRoot(f"{root} is a v1 folder (it holds runner\\idle_runner.py)")
    names = {n.lower() for n in V1_FOLDERS}
    for folder in (root, *root.parents):
        if folder.name.lower() in names and _is_v1_root(folder.parent):
            raise BadDataRoot(f"{root} is v1's {folder.name} folder or inside it")
    return root


def _local_root(code: Path) -> tuple[str | None, str | None]:
    """(data_root from <code>\\local.toml or None, why the file is broken or None)."""
    try:
        with open(code / "local.toml", "rb") as f:
            value = tomllib.load(f).get("data_root")
    except FileNotFoundError:
        return None, None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError, OSError) as err:
        return None, f"{type(err).__name__}"
    return (value if isinstance(value, str) and value.strip() else None), None


def data_root(arg: str | None, env: Mapping[str, str], code: Path) -> Path:
    """The data root: --data, then THINKERER_DATA, then data_root in <code>\\local.toml; no default."""
    code = Path(code).resolve()
    broken = None
    chosen = None
    if arg and arg.strip():
        chosen = Path(arg)
    elif env.get("THINKERER_DATA", "").strip():
        chosen = Path(env["THINKERER_DATA"])
    else:
        value, broken = _local_root(code)
        if value:
            chosen = Path(value)
            if not chosen.is_absolute():
                chosen = code / chosen
    if chosen is None:
        raise NoDataRoot(NO_ROOT + (f" (v2\\local.toml is broken: {broken})" if broken else ""))
    return check_data_root(chosen, code)


def _read_json_dict(path: Path) -> dict[str, Any]:
    # Step 11 moves this to store.state.
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _read_projects(path: Path) -> dict[str, Any]:
    # Step 06 moves this to store.apps.
    try:
        with open(path, "rb") as f:
            value = tomllib.load(f).get("projects", {})
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


@dataclass
class Context:
    data: Path            # the data root
    code: Path            # v2\
    config: dict[str, Any]          # config.load(...)
    settings: dict[str, Any]        # <data>\state\settings.json, {} if missing or broken
    projects: dict[str, Any]        # the [projects] table of <data>\projects.toml, {} if missing or broken
    clock: Callable[[], float] = time.time
    log: logging.Logger = field(default_factory=lambda: logging.getLogger("thinkerer"))

    @property
    def ideas(self) -> Path:
        return self.data / "ideas"

    @property
    def projects_dir(self) -> Path:
        return self.data / "projects"

    @property
    def state(self) -> Path:
        return self.data / "state"

    @property
    def logs(self) -> Path:
        return self.data / "logs"

    @property
    def copies(self) -> Path:
        return self.data / "copies"

    def lock(self, key: str, *, timeout: float = 10.0, stale_after: float = 600.0) -> contextlib.AbstractContextManager[None]:
        """A small lock for one read-modify-write, kept in <data>\\state\\locks\\<key>.lock (SPEC 5.6).

        Not re-entrant. A bad key raises ValueError at once."""
        if not LOCK_KEY.fullmatch(key) or key.startswith("."):
            raise ValueError(f"bad lock key: {key!r}")
        locks = self.state / "locks"
        locks.mkdir(parents=True, exist_ok=True)     # first, so safe() sees one real folder (no race)
        try:
            path = files.safe(locks, f"{key}.lock")
        except files.UnsafePath as err:
            raise ValueError(f"bad lock key: {key!r} ({err})") from err
        return files.lock(path, stale_after=stale_after, timeout=timeout, clock=self.clock)

    @classmethod
    def load(cls, data_arg: str | None = None, *, env: Mapping[str, str] | None = None,
             code: Path | None = None, clock: Callable[[], float] = time.time) -> "Context":
        code = Path(code).resolve() if code is not None else Path(__file__).resolve().parent.parent
        data = data_root(data_arg, os.environ if env is None else env, code)
        return cls(data=data, code=code, config=config_module.load(data, code),
                   settings=_read_json_dict(data / "state" / "settings.json"),
                   projects=_read_projects(data / "projects.toml"), clock=clock)
