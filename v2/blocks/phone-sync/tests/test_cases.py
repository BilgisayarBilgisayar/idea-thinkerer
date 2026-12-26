"""The shared cases of `cases.json`: the Python side and the phone's side give the same answers.

A case in `cases`: `readings` is how the meeting folder looks, one time after the other (device name to the whole text of
its file). After each reading every file is read and what is found is applied to one replica of `last_writer`. `order`
is every event's id in order and `state` the replica's state at the end; `problems` is the number of lines left out in
the last reading. A case in `writes`: a device has `journals` at home, then writes with `clock` (seconds since 1970),
and the event has `at` and `seq`.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))       # the block's folder, wherever it was copied to

from reference import journal, reducer  # noqa: E402

CASES = json.loads((Path(__file__).resolve().parent / "cases.json").read_text(encoding="utf-8"))


class SharedCases(unittest.TestCase):
    def setUp(self) -> None:
        hold = tempfile.TemporaryDirectory()
        self.addCleanup(hold.cleanup)
        self.root = Path(hold.name)

    def test_readings(self) -> None:
        """Order, state and the number of broken lines."""
        for number, case in enumerate(CASES["cases"]):
            with self.subTest(case["name"]):
                replica = reducer.Replica(reducer.last_writer)
                seen: list[journal.Event] = []
                problems = 0
                for step, reading in enumerate(case["readings"]):
                    problems = 0
                    folder = self.root / f"{number}-{step}"
                    folder.mkdir()
                    for device, text in reading.items():
                        (folder / f"{device}.jsonl").write_bytes(text.encode("utf-8"))
                        found = journal.read(folder / f"{device}.jsonl")
                        problems += len(found.problems)
                        seen += found.events
                        replica.apply(found.events)
                self.assertEqual([e.id for e in journal.in_order(seen)], case["order"])
                self.assertEqual((replica.state, problems), (case["state"], case["problems"]))

    def test_writes(self) -> None:
        """The time and the number of what is written next."""
        for number, case in enumerate(CASES["writes"]):
            with self.subTest(case["name"]):
                home = self.root / f"write-{number}"
                (home / "devices").mkdir(parents=True)
                for device, text in case["journals"].items():
                    (home / "devices" / f"{device}.jsonl").write_bytes(text.encode("utf-8"))
                clock = float(case["clock"])
                event = journal.Journal(home, case["device"], clock=lambda: clock).write("set")
                self.assertEqual((event.at, event.seq), (case["at"], case["seq"]))


if __name__ == "__main__":
    unittest.main()
