"""Condition list of usb_matrix.py and the number of runs each one still needs."""

from __future__ import annotations

import tomllib
from pathlib import Path

from .heartbeat import EVENTS

JUDGES = ("osc", "record", "manual")


def load(path: Path) -> tuple[dict, list[dict]]:
    with open(path, "rb") as f:
        data = tomllib.load(f)
    defaults = data.get("defaults", {})
    out = []
    for c in data.get("condition", []):
        merged = {**defaults, **c, "record": {**defaults.get("record", {}), **c.get("record", {})}}
        if not merged.get("id") or merged.get("judge") not in JUDGES:
            raise ValueError(f"condition {c.get('id')!r}: needs id and judge ({', '.join(JUDGES)})")
        if merged["judge"] == "manual" and not merged.get("values"):
            raise ValueError(f"condition {merged['id']}: a manual condition needs values")
        out.append(merged)
    ids = [c["id"] for c in out]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate condition id")
    return defaults, out


def results_of(rows: list[dict], condition_id: str) -> list[str]:
    """Finished runs of a condition in log_usb.csv (aborted runs write no row)."""
    return [r["result"] for r in rows if r["condition"] == condition_id and r.get("result")
            and not r.get("points")]


def remaining(condition: dict, results: list[str]) -> int:
    """`runs` times; if the first `runs` show nothing, `extra` more (plan 3.2)."""
    runs = int(condition.get("runs", 5))
    extra = int(condition.get("extra", 5))
    if condition["judge"] == "manual":
        return max(0, 1 - len(results))
    target = runs
    if len(results) >= runs and not any(r in EVENTS for r in results[:runs]):
        target += extra
    return max(0, target - len(results))
