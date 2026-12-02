"""Usage readings: parse rate_limit_event messages, keep the latest one in state\\usage.json."""
from __future__ import annotations

from dataclasses import asdict, dataclass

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


def merge(old: Reading | None, new: Reading) -> Reading:
    """A newer reading wins, but keeps a window it lacks from the older one while still current."""
    if old is None:
        return new
    five = new.five_hour or (old.five_hour if old.five_hour and old.five_hour.resets_at > new.at else None)
    seven = new.seven_day or (old.seven_day if old.seven_day and old.seven_day.resets_at > new.at else None)
    return Reading(five, seven, new.at, new.source)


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


def save_reading(r: Reading) -> None:
    write_json(USAGE_FILE, to_dict(r))
