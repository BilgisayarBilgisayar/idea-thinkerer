"""`--calibrate`: engine\\calibrate.py (G3 brief, step 28). v1's table of measured use per kind of run next to the `[costs]`
estimates, but each run's kind of cost is the stored `cost_key` (E20), not a guess from its title (Z07).

Everything is in a temporary data folder; nothing outside it is read.
"""
import support  # noqa: F401

import contextlib
import io
import unittest
from pathlib import Path
from typing import Any

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import calibrate
from thinkerer.store import files, runs

NOW = support.NOW


class Fixture(unittest.TestCase):
    def setUp(self) -> None:
        cm = support.temp_root()
        self.root = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.n = 0

    def add(self, kind: str = "propose", cost_key: str | None = "propose", *, before: Any = 10.0, after: Any = 14.0,
            model: str | None = "sonnet", cost: float | None = None, stop: str = "finished", title: str = "T") -> None:
        self.n += 1
        extra: dict[str, Any] = {}
        if cost is not None:
            extra["cost_usd"] = cost
        runs.append(self.ctx, runs.record(id=f"20270113-12{self.n:02d}00-{kind}", kind=kind, title=title,
                                          cost_key=cost_key or "step", lane="main", ok=True, stop=stop, started=NOW,
                                          ended=NOW + 5, usage_before=before, usage_after=after, model=model, **extra))

    def rows(self) -> list[dict[str, Any]]:
        return calibrate.rows(self.ctx, self.ctx.config)


class Rows(Fixture):
    def test_runs_group_by_their_stored_cost_type_and_model(self) -> None:
        """Z07, E20: one row per stored cost type and model with the runs counted and the mean and largest use; an
        unstuck review stored as `check` is not counted as a step, which v1 did from the title."""
        self.add("execute", "step", before=10.0, after=12.0, title="A: step 03", cost=0.25)
        self.add("execute", "step", before=20.0, after=26.0, title="A: step 04", cost=0.75)
        self.add("execute", "check", before=30.0, after=31.0, title="A: step 04, stuck: review it")
        self.add("propose", "propose", model="opus")
        rows = {(r["type"], r["model"]): r for r in self.rows()}
        self.assertEqual(sorted(rows), [("check", "sonnet"), ("propose", "opus"), ("step", "sonnet")])
        step = rows[("step", "sonnet")]
        self.assertEqual((step["runs"], step["mean"], step["max"], step["mean_usd"]), (2, 4.0, 6.0, 0.5))
        self.assertEqual(rows[("check", "sonnet")]["runs"], 1)
        self.assertEqual(rows[("step", "sonnet")]["estimate"], self.ctx.config["costs"]["step"])

    def test_a_type_with_no_estimate_has_none(self) -> None:
        """Z07: `[costs]` without the key gives no estimate, printed as a dash."""
        self.add("probe", "probe")
        (row,) = self.rows()
        self.assertEqual((row["type"], row["estimate"]), ("probe", self.ctx.config["costs"].get("probe")))

    def test_an_estimate_that_is_not_a_finite_number_is_none(self) -> None:
        """Z07 (G3 check N3, RECIPE 8.1): TOML allows nan and inf; such an estimate is none, printed as a dash."""
        self.add("execute", "step")
        for bad in (float("nan"), float("inf"), -float("inf")):
            (row,) = calibrate.rows(self.ctx, {"costs": {"step": bad}})
            self.assertIsNone(row["estimate"], bad)

    def test_a_record_from_v1_has_its_title_read_once(self) -> None:
        """Z07, E20: a record with no stored cost type (v1's) is typed by `runs.cost_key`'s title reading; a record that
        has neither a cost type nor a kind is left out."""
        files.write_json(runs.runs_path(self.ctx), [
            {"kind": "execute", "title": "A: shared start for steps 02-04", "stop": "finished", "usage_before": 1.0,
             "usage_after": 3.0, "model": "sonnet"},
            {"title": "nothing", "stop": "finished", "usage_before": 1.0, "usage_after": 3.0}])
        (row,) = self.rows()
        self.assertEqual((row["type"], row["runs"], row["mean"]), ("base", 1, 2.0))

    def test_only_runs_with_both_readings_and_no_error_count(self) -> None:
        """Z07: a stop that is an error, a missing reading, one that isn't a finite number (or is a bool or out of range)
        and a fall in use (counted as 0) are dealt with as v1 dealt with them."""
        self.add(stop="error: the run never reached Claude")
        self.add(before=None)
        self.add(after=float("nan"))
        self.add(after=True)
        self.add(after=5000.0)
        self.add(before=50.0, after=40.0)                     # the window reset in between: 0
        self.add(before=1.0, after=2.0, stop="wrap-up: the cap")
        (row,) = self.rows()
        self.assertEqual((row["runs"], row["mean"], row["max"]), (2, 0.5, 1.0))

    def test_no_runs_no_rows(self) -> None:
        self.assertEqual(self.rows(), [])


class Main(Fixture):
    def test_the_table_is_printed_with_v1s_words(self) -> None:
        """Z07: the heading, the column names, one line per row (estimate or "-") and the closing advice; the code is 0
        and no file is written."""
        self.add("execute", "step", before=10.0, after=12.0, cost=0.25)
        self.add("probe", "probe", model=None)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = calibrate.main(self.ctx)
        lines = out.getvalue().splitlines()
        self.assertEqual(code, 0)
        self.assertEqual(lines[0], "Measured 5-hour usage per run (after - before), by run type and model:")
        self.assertEqual(lines[2].split(), ["type", "model", "runs", "mean", "%", "max", "%", "mean", "$", "estimate", "%"])
        step = [ln for ln in lines if ln.startswith("step")][0].split()
        self.assertEqual(step[:5], ["step", "sonnet", "1", "2.0", "2.0"])
        self.assertEqual(step[5], "0.250")
        self.assertEqual([ln for ln in lines if ln.startswith("probe")][0].split()[1], "?")
        self.assertIn("update [costs] in config.toml after about a week", out.getvalue())
        self.assertEqual([p.name for p in Path(self.root).iterdir()], ["state"])


if __name__ == "__main__":
    unittest.main()
