"""The program of RECIPE 21.2 (`v2\\checks\\plan_order.py`), and v2's own plan held to it."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "checks" / "plan_order.py"
spec = importlib.util.spec_from_file_location("plan_order_for_test", HERE)
assert spec is not None and spec.loader is not None
order = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = order
spec.loader.exec_module(order)

PLAN = """# A plan

### G1. First (steps 01-02)

| Step | What | Done when | Lines | % |
|---|---|---|---|---|
| 01 Files | `store\\files.py` and more | it works | 2 | 4 |
| 03 Gates | `flows\\gates.py`, on `flows.reads` | it works | 2 | 4 |
| 02 Pages | the pages | they open | 2 | 4 |

### G2. Second (step 04)

| Step | What | Done when | Lines | % |
|---|---|---|---|---|
| 04 Last | `flows\\last.py` | it works | 2 | 4 |
| 05 After it | the rest | it works | 2 | 4 |

## Appendix: which lines each step pins

| Step | Lines |
|---|---|
| 01 Files | X001 |

## Appendix: what each step needs

**Built in this order:** G1, G2, 05.

| Step | Needs |
|---|---|
| 03 Gates | 01, `flows.reads` |
| 02 Pages | 03, `flows.gates` |
| 04 Last | 02, `store.files` |
| 05 After it | 04 |

## Something else

| 09 Not a step | 77 |
"""


def problems(text: str) -> list[str]:
    found: list[str] = order.problems(order.read(text), lambda module: module == "flows.reads", lambda step: step == "01")
    return found


class PlanOrder(unittest.TestCase):
    """E88 is the app's own; this is v2's plan (RECIPE 21.2)."""

    def test_a_plan_in_order(self) -> None:
        plan = order.read(PLAN)
        self.assertEqual(plan.order, ["01", "03", "02", "04", "05"])
        self.assertEqual(plan.makes["03"], {"flows.gates"})
        self.assertEqual(problems(PLAN), [])

    def test_what_is_made_later_or_never(self) -> None:
        self.assertEqual(problems(PLAN.replace("| 03 Gates | 01,", "| 03 Gates | 04,")), ["step 03 needs step 04, which is built later"])
        self.assertEqual(problems(PLAN.replace("| 03 Gates | 01, `flows.reads`", "| 03 Gates | `flows.last`")),
                         ["step 03 needs flows.last, which isn't there and no earlier step makes"])
        self.assertEqual(problems(PLAN.replace("| 05 After it | 04 |", "| 05 After it | 12 |")), ["step 05 needs step 12, which isn't in the plan"])
        self.assertEqual(problems(PLAN.replace("| 04 Last | 02,", "| 04 Last | the pages,")),
                         ["step 04 needs 'the pages', which is no step and no module"])

    def test_what_g9_needs_to_say(self) -> None:
        """Gemini's check of recipe 1.6, S3: the views, a step that needs nothing, and a plain hyphen."""
        text = PLAN.replace("`flows\\last.py`", "`views\\home.py`").replace("| 05 After it | 04 |", "| 05 After it | `web.views.home` |")
        self.assertEqual(order.read(text).makes["04"], {"web.views.home"})
        self.assertEqual(problems(text), [])
        self.assertEqual(problems(PLAN.replace("| 05 After it | 04 |", "| 05 After it | none |")), [])
        self.assertEqual(order.read(PLAN.replace("G1, G2, 05.", "G1, 04-05.")).order, ["01", "03", "02", "04", "05"])

    def test_a_step_left_out(self) -> None:
        self.assertEqual(problems(PLAN.replace("| 04 Last | 02, `store.files` |\n", "")), ["step 04 has no row of what it needs"])
        self.assertEqual(problems(PLAN.replace("G1, G2, 05.", "G1, 05.")),
                         ["step 04 isn't built and isn't in the order", "step 05 needs step 04, which is built later"])
        self.assertIn("no order of building was found", problems(PLAN.replace("**Built in this order:**", "Built:")))
        self.assertIn("the order names G7, which is no group and no step", problems(PLAN.replace("G1, G2,", "G1, G7, G2,")))
        self.assertEqual(problems(PLAN.replace("| 02 Pages | 03,", "| 02 Paces | 03,")), ["step 02 has another name in the table of needs"])

    def test_v2s_own_plan(self) -> None:
        """Every step that isn't built yet finds what it needs, or the plan is changed first."""
        self.assertEqual(order.problems(order.read((order.ROOT / "PLAN.md").read_text(encoding="utf-8"))), [])


if __name__ == "__main__":
    unittest.main()
