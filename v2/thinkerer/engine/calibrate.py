"""`--calibrate`: what each kind of run really cost, next to the estimates in the config (Z07; G3 brief, step 28).
Model: v1's `idle_runner.calibrate`. v1 read each record's kind of cost from its title; v2 reads the stored `cost_key`
(E20), which `store.runs.cost_key` gives (a record from v1's days has none, and its title is read once, as v1 did).
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from ..store import runs

if TYPE_CHECKING:
    from ..context import Context


def _percent(value: Any) -> float | None:
    """A usage reading from a record: a finite number (not a bool) in 0-1000, else None (RECIPE 8.1)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value) if 0 <= value <= 1000 else None


def _dollars(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        return None
    return float(value)


def rows(ctx: Context, cfg: Mapping[str, Any]) -> list[dict[str, Any]]:
    """One row per (kind of cost, model), sorted: `type`, `model`, `runs`, `mean` and `max` (the 5-hour use of a run, after
    minus before, never below 0), `mean_usd` (0 when no run has a cost) and `estimate` (`[costs]`, None when it has none).
    Only runs with both readings and a stop that isn't an error count; a record that isn't made of what it should be is
    left out."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for record in runs.load(ctx):
        before, after = _percent(record.get("usage_before")), _percent(record.get("usage_after"))
        stop = record.get("stop")
        if before is None or after is None or not isinstance(stop, str) or stop.startswith("error"):
            continue
        if not isinstance(record.get("cost_key"), str) and not isinstance(record.get("kind"), str):
            continue                    # a cost type can't be told
        groups.setdefault((runs.cost_key(record), runs.model_name(record)), []).append(record)
    costs = cfg.get("costs")
    out: list[dict[str, Any]] = []
    for (key, model), group in sorted(groups.items()):
        deltas = [max(0.0, (_percent(r["usage_after"]) or 0.0) - (_percent(r["usage_before"]) or 0.0)) for r in group]
        paid = [d for d in (_dollars(r.get("cost_usd")) for r in group) if d is not None]
        estimate = costs.get(key) if isinstance(costs, Mapping) else None
        out.append({"type": key, "model": model, "runs": len(group), "mean": sum(deltas) / len(deltas),
                    "max": max(deltas), "mean_usd": sum(paid) / len(paid) if paid else 0.0,
                    "estimate": estimate if isinstance(estimate, (int, float)) and not isinstance(estimate, bool)
                    and math.isfinite(estimate) else None})
    return out


def main(ctx: Context) -> int:
    """Print the table (v1's words) and return 0. It reads `runs.json` and writes nothing."""
    print("Measured 5-hour usage per run (after - before), by run type and model:\n")
    table = rows(ctx, ctx.config)
    wide = max([8, *(len(r["model"]) for r in table)])                  # E67: full ids are longer than v1's names
    print(f"{'type':<12} {'model':<{wide}} {'runs':>4} {'mean %':>7} {'max %':>6} {'mean $':>7} {'estimate %':>10}")
    for r in table:
        estimate = "-" if r["estimate"] is None else f"{r['estimate']:g}"
        print(f"{r['type']:<12} {r['model']:<{wide}} {r['runs']:>4} {r['mean']:>7.1f} {r['max']:>6.1f} "
              f"{r['mean_usd']:>7.3f} {estimate:>10}")
    print("\nReadings move in whole-percent steps, so small runs show 0 or 1%. A manual run made while you\n"
          "work can include your own usage. Only unattended runs with the configured model give a fair\n"
          "number: update [costs] in config.toml after about a week of them, keeping some margin.")
    return 0
