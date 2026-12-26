"""From events to the app's state: a reducer says what one event does, and a Replica folds them all in order.

Every device that knows the same events has the same state, in whatever order they reached it, as long as the
reducer looks at nothing but the two things it is given.
"""
from __future__ import annotations

import copy
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from .journal import Event, in_order

State = dict[str, Any]                                  # the app's state: JSON-like, keyed as the app likes
Reducer = Callable[[State, Event], State]               # gives a new state back and changes neither argument


def last_writer(state: State, event: Event) -> State:
    """The default reducer: the last writer wins, field by field.

    A "set" with `{"thing": "<id>", "fields": {...}}` puts each field on the thing (null is a value); a "remove" with
    `{"thing": "<id>"}` takes the thing out. Any other type or shape leaves the state as it is. Neither argument is
    changed."""
    thing = event.data.get("thing")
    if not isinstance(thing, str):
        return state
    if event.type == "remove" and thing in state:
        return {key: value for key, value in state.items() if key != thing}
    fields = event.data.get("fields")
    if event.type != "set" or not isinstance(fields, Mapping):
        return state
    before = state.get(thing)
    kept = dict(before) if isinstance(before, Mapping) else {}
    return {**state, thing: {**kept, **copy.deepcopy(dict(fields))}}


class Replica:
    """The state that a set of events makes. `state` is what they make of `start`, and `problems` names each event
    the reducer couldn't take. A Replica holds no lock: one thread at a time."""

    state: State
    problems: list[str]

    def __init__(self, reducer: Reducer, *, start: Mapping[str, Any] | None = None) -> None:
        """A replica that has applied nothing. `start` is copied here and never changed."""
        self._reducer = reducer
        self._start: State = copy.deepcopy(dict(start or {}))
        self._events: dict[str, Event] = {}
        self._last: tuple[str, str, int, str] | None = None
        self.state = copy.deepcopy(self._start)
        self.problems = []

    def apply(self, events: Iterable[Event]) -> list[Event]:
        """Take any events, in any order, known ones too, and give back the ones that were new, in order.

        New ones that all sort after what was there are folded onto the state; otherwise the state is folded again
        from `start`, and `problems` then holds that folding's only. Of two events with one id, the one that sorts
        first counts."""
        new: list[Event] = []
        anew = False
        for event in in_order(events):
            old = self._events.get(event.id)
            if old is None:
                new.append(event)
            elif event.key < old.key:
                anew = True
            else:
                continue
            self._events[event.id] = event
        if not new and not anew:
            return []
        if anew or (self._last is not None and new[0].key < self._last):
            self.state = copy.deepcopy(self._start)
            self.problems = []
            todo = in_order(self._events.values())
        else:
            todo = new
        for event in todo:
            self._fold(event)
        self._last = todo[-1].key
        return new

    def _fold(self, event: Event) -> None:
        """One event onto the state; a reducer that can't take it leaves the state as it was."""
        try:
            after: object = self._reducer(self.state, event)
        except Exception as error:                      # the app's own function: whatever it raises
            why = type(error).__name__                  # its message could quote the event
        else:
            if isinstance(after, dict):
                self.state = after
                return
            why = "the reducer gave back no state"
        self.problems.append(f"event {event.id} ({event.type}) is left out: {why}")
