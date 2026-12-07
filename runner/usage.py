"""Usage readings: parse rate_limit_event messages, keep the latest one in state\\usage.json."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from common import STATE, read_json, write_json

USAGE_FILE = STATE / "usage.json"


@dataclass
class Window:
    util: float          # percent used, 0-100
    resets_at: float     # epoch seconds
    status: str = ""


@dataclass
class Reading:
    five_hour: Window | None
    seven_day: Window | None
    at: float            # when the reading was taken (epoch seconds)
    source: str = ""     # "probe" or "run:<id>"


def parse_event(msg: dict, at: float, source: str) -> Reading | None:
    """Turn one stream-json rate_limit_event into a Reading (None if it holds no windows)."""
    if not isinstance(msg, dict) or msg.get("type") != "rate_limit_event":
        return None
    windows = (msg.get("rate_limit_info") or {}).get("unifiedWindows") or {}

    def window(key: str) -> Window | None:
        w = windows.get(key)
        if not isinstance(w, dict) or w.get("utilization") is None:
            return None
        return Window(round(float(w["utilization"]) * 100, 1), float(w.get("resetsAt") or 0),
                      str(w.get("status") or ""))

    five, seven = window("five_hour"), window("seven_day")
    if five is None and seven is None:
        return None
    return Reading(five, seven, at, source)


SAME = 120       # seconds: two readings of one window may differ this much in its reset time


def _window(old: Window | None, new: Window | None, at: float) -> Window | None:
    if new is None:
        return old if old and old.resets_at > at else None
    if old is None or new.resets_at > old.resets_at + SAME:
        return new                                          # a later window
    if old.resets_at > new.resets_at + SAME:
        return old                                          # the new reading is from an earlier window
    if new.util >= old.util:                                # one window: its usage only grows, so an
        return new                                          # older chat's lower number never wins
    return Window(old.util, new.resets_at, new.status or old.status)


def merge(old: Reading | None, new: Reading) -> Reading:
    """Two readings combined: per window, a later window wins, and within one window the higher
    usage wins (readings come from idle runs, probes, and your chats' status line, in any order).
    A window the new reading lacks is kept while it is still current."""
    if old is None:
        return new
    at = max(old.at, new.at)
    return Reading(_window(old.five_hour, new.five_hour, at), _window(old.seven_day, new.seven_day, at),
                   at, new.source)


def to_dict(r: Reading) -> dict:
    return asdict(r)


def from_dict(d: dict | None) -> Reading | None:
    if not d:
        return None
    try:
        five = Window(**d["five_hour"]) if d.get("five_hour") else None
        seven = Window(**d["seven_day"]) if d.get("seven_day") else None
        return Reading(five, seven, float(d["at"]), d.get("source", ""))
    except (KeyError, TypeError, ValueError):
        return None


def load_reading() -> Reading | None:
    return from_dict(read_json(USAGE_FILE, None))


def save_reading(r: Reading, path: Path = USAGE_FILE) -> Reading:
    """Saves a reading combined with the one already saved (another process may have written it:
    the status line writes your chats' readings while a run works). Returns what was saved."""
    r = merge(from_dict(read_json(path, None)), r)
    write_json(path, to_dict(r))
    return r
