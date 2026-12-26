"""The reducer: the default of the last writer, and a replica that folds events in whatever order they come."""
import copy
import sys
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))       # the block's folder, wherever it was copied to

from reference import journal, reducer  # noqa: E402


def uid(n: int) -> str:
    return f"01{n:024d}"


def event(n: int, kind: str = "set", data: dict[str, Any] | None = None, hour: int = 7) -> journal.Event:
    return journal.Event(uid(n), "pc-1", n, f"2027-01-15T{hour:02d}:00:00Z", kind,
                         {"thing": "a", "fields": {"v": n}} if data is None else data)


def seen(state: reducer.State, one: journal.Event) -> reducer.State:
    return {**state, "seen": [*state.get("seen", []), one.id]}


class LastWriter(unittest.TestCase):
    def test_set_and_remove(self) -> None:
        """Each field goes on the thing, null is a value, and neither argument changes."""
        state = {"a": {"x": 1}, "b": {"y": 2}}
        kept = copy.deepcopy(state)
        one = event(1, data={"thing": "a", "fields": {"x": None, "list": [1]}})
        after = reducer.last_writer(state, one)
        self.assertEqual(after, {"a": {"x": None, "list": [1]}, "b": {"y": 2}})
        self.assertEqual(state, kept)
        after["a"]["list"].append(2)
        self.assertEqual(one.data["fields"]["list"], [1])
        self.assertEqual(reducer.last_writer(state, event(2, "remove", {"thing": "a"})), {"b": {"y": 2}})
        self.assertEqual(state, kept)
        self.assertEqual(reducer.last_writer({}, event(3, data={"thing": "n", "fields": {}})), {"n": {}})

    def test_a_thing_that_was_something_else(self) -> None:
        """A value that isn't a mapping is replaced by the thing's fields."""
        for before in (5, "x", [1], None):
            self.assertEqual(reducer.last_writer({"a": before}, event(1)), {"a": {"v": 1}}, before)

    def test_what_leaves_the_state_as_it_is(self) -> None:
        """Any other type, and any other shape."""
        state = {"a": {"x": 1}}
        for kind, data in (("other", {"thing": "a"}), ("set", {}), ("set", {"thing": "a"}), ("set", {"fields": {}}),
                           ("set", {"thing": 1, "fields": {}}), ("set", {"thing": "b", "fields": None}),
                           ("set", {"thing": "b", "fields": [1]}), ("remove", {}), ("remove", {"thing": ["a"]}),
                           ("remove", {"thing": "b"})):
            self.assertEqual(reducer.last_writer(state, event(1, kind, data)), state, (kind, data))


class Replicas(unittest.TestCase):
    def test_new_ones_are_given_back_in_order(self) -> None:
        """Known events change nothing; the new ones come back sorted."""
        replica = reducer.Replica(seen)
        self.assertEqual(replica.apply([event(3), event(2), event(3)]), [event(2), event(3)])
        self.assertEqual(replica.apply(iter([event(2), event(3)])), [])
        self.assertEqual(replica.apply([]), [])
        self.assertEqual(replica.state, {"seen": [uid(2), uid(3)]})

    def test_a_later_one_is_folded_on_and_an_earlier_one_folds_anew(self) -> None:
        """Only an event that doesn't sort after all makes the reducer run again from the start."""
        called: list[str] = []

        def counted(state: reducer.State, one: journal.Event) -> reducer.State:
            called.append(one.id)
            return seen(state, one)
        replica = reducer.Replica(counted)
        replica.apply([event(2), event(3)])
        replica.apply([event(4)])
        self.assertEqual(called, [uid(2), uid(3), uid(4)])
        replica.apply([event(1)])
        self.assertEqual(called[3:], [uid(1), uid(2), uid(3), uid(4)])
        self.assertEqual(replica.state, {"seen": [uid(1), uid(2), uid(3), uid(4)]})

    def test_one_id_for_two_events(self) -> None:
        """The one that sorts first counts, whichever came first."""
        first, second = event(1, hour=6), event(1, data={"thing": "a", "fields": {"v": 2}})
        for order in ((first, second), (second, first)):
            replica = reducer.Replica(reducer.last_writer)
            self.assertEqual(len(replica.apply([order[0]])), 1)
            self.assertEqual(replica.apply([order[1]]), [])
            self.assertEqual(replica.state, {"a": {"v": 1}})

    def test_the_start_is_never_changed(self) -> None:
        """A reducer that changes what it is given still can't reach `start`."""
        start = {"list": [0]}

        def careless(state: reducer.State, one: journal.Event) -> reducer.State:
            state["list"].append(one.seq)
            return state
        replica = reducer.Replica(careless, start=start)
        start["list"].append(9)
        replica.apply([event(2)])
        replica.apply([event(1)])
        self.assertEqual((replica.state, start), ({"list": [0, 1, 2]}, {"list": [0, 9]}))

    def test_an_event_the_reducer_cant_take(self) -> None:
        """Left out and named, by what was raised and not by what it said; problems are of the last folding."""
        def picky(state: reducer.State, one: journal.Event) -> Any:
            if one.type == "raises":
                raise KeyError("secret")
            if one.type == "gives-none":
                return None
            return seen(state, one)
        replica = reducer.Replica(picky)
        replica.apply([event(2, "raises"), event(3, "gives-none"), event(4)])
        self.assertEqual(replica.state, {"seen": [uid(4)]})
        self.assertEqual(replica.problems, [f"event {uid(2)} (raises) is left out: KeyError",
                                            f"event {uid(3)} (gives-none) is left out: the reducer gave back no state"])
        replica.apply([event(5, "raises")])
        self.assertEqual(len(replica.problems), 3)
        replica.apply([event(1)])
        self.assertEqual(len(replica.problems), 3)
        self.assertEqual(replica.state, {"seen": [uid(1), uid(4)]})


if __name__ == "__main__":
    unittest.main()
