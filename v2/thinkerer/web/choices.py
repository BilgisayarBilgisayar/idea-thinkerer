"""The small choices you make on a page: the look of the map, and day or night colours. `ACTIONS` is what a `Site` takes."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

from ..context import Context
from ..engine import quota
from ..store import state
from .site import Action, Done, Fields, Refused
from .views import map as mapview


def theme(ctx: Context, now: float) -> Literal["day", "night"]:
    """Your choice, else your night hours (also for a value it doesn't know)."""
    chosen = ctx.settings.get("appearance")
    if chosen == "day":
        return "day"
    if chosen == "night":
        return "night"
    return "night" if quota.period_at(ctx.settings, now) == "night" else "day"


def appearance(ctx: Context, target: str, fields: Fields) -> Done:
    """The colours you don't see now, from now on."""
    state.update_settings(ctx, {"appearance": "day" if theme(ctx, ctx.clock()) == "night" else "night"})
    return Done("")


def map_look(ctx: Context, target: str, fields: Fields) -> Done:
    if fields.get("look") not in mapview.LOOKS:
        raise Refused(400, "There is no such look.")
    state.update_settings(ctx, {"map_look": fields["look"]})
    return Done("")


ACTIONS: Mapping[str, Action] = {"appearance": appearance, "map.look": map_look}
