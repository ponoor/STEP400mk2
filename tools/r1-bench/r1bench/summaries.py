"""Markdown tables from log_usb.csv and log_torque.csv (pure functions of the rows)."""

from __future__ import annotations

from collections import Counter

from .heartbeat import EVENTS
from .torquecalc import linear_deviation


def table(header: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join("" if v is None else str(v).replace("|", "/") for v in r) + " |" for r in rows]
    return "\n".join(lines) + "\n"


def _num(text) -> float | None:
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _span(values: list[float], fmt: str = "{:.2f}") -> str:
    if not values:
        return ""
    lo, hi = fmt.format(min(values)), fmt.format(max(values))
    return lo if lo == hi else f"{lo}-{hi}"


def usb_counts(rows: list[dict]) -> dict:
    """Per condition (and measuring points): runs, outcomes, gaps, faults."""
    out: dict = {}
    for r in rows:
        if r.get("result") in ("", None, "manual"):
            continue
        key = (r["condition"], r.get("points") or "")
        c = out.setdefault(key, {"runs": 0, "events": 0, "outcomes": Counter(), "gaps": [], "faults": Counter(),
                                 "v33_min": [], "gnd": []})
        c["runs"] += 1
        c["outcomes"][r["result"]] += 1
        if r["result"] in EVENTS:
            c["events"] += 1
        if _num(r.get("gap_s")) is not None:
            c["gaps"].append(_num(r["gap_s"]))
        if r.get("fault_location") or r.get("flipped_bits"):
            c["faults"][f"{r.get('fault_location', '')} [{r.get('flipped_bits', '')}]"] += 1
        if _num(r.get("v33_min_v")) is not None:
            c["v33_min"].append(_num(r["v33_min_v"]))
        if r.get("gnd_diff_max_v"):
            c["gnd"].append(r["gnd_diff_max_v"])
    return out


def pattern(counts: dict) -> str:
    """Which row of the table in plan 3.2 the E1 / E2 / V1 results match."""
    seen = {}
    for cond in ("E1", "E2", "V1"):
        c = counts.get((cond, ""))
        if not c:
            return f"E1 / E2 / V1: not all measured ({cond} missing)"
        seen[cond] = c["events"] > 0
    rows = {(True, False, False): "H2 (power step with the W5500 load)",
            (False, False, True): "H1 (ground path through the capacitance)",
            (False, False, False): "H3, or both the loop and the power step are needed"}
    word = {True: "happens", False: "does not"}
    key = (seen["E1"], seen["E2"], seen["V1"])
    return (", ".join(f"{k} {word[v]}" for k, v in seen.items()) + ": "
            + rows.get(key, "no row of the table; interpret again"))


def usb_markdown(rows: list[dict]) -> str:
    counts = usb_counts(rows)
    out = ["## USB unplug\n", table(
        ["condition", "points", "events / runs", "outcomes", "gap [s]", "3.3 V min [V]", "GND diff max [V]"],
        [[cond, pts, f"{c['events']} / {c['runs']}",
          ", ".join(f"{k} {v}" for k, v in sorted(c["outcomes"].items())), _span(c["gaps"]),
          _span(c["v33_min"]), "; ".join(c["gnd"])] for (cond, pts), c in counts.items()])]
    faults = [[cond, name, n] for (cond, _), c in counts.items() for name, n in c["faults"].items()]
    if faults:
        out += ["\nFault locations and flipped bit candidates (heuristic):\n",
                table(["condition", "location [bits]", "count"], faults)]
    manual = [[r["condition"], r.get("note")] for r in rows if r.get("result") == "manual"]
    if manual:
        out += ["\n", table(["condition", "values"], manual)]
    out.append(f"\n{pattern(counts)}\n")
    return "\n".join(out)


def t1_table(rows: list[dict]) -> list[list]:
    return [[r.get("run_id"), r.get("phase"), r.get("kval"), r.get("delay_s"), r.get("expected_a"),
             r.get("current_a"), r.get("ratio"), r.get("r_hot_ohm")] for r in rows if r.get("test") == "t1"]


def t1_fits(rows: list[dict]) -> list[list]:
    """Per t1 run: the line of current against KVAL (immediate values) and measured / expected
    at the lowest and highest KVAL."""
    runs: dict = {}
    for r in rows:
        if r.get("test") == "t1" and _num(r.get("delay_s")) == 0.5:
            values = [_num(r.get(k)) for k in ("kval", "current_a", "expected_a")]
            if None not in values:
                runs.setdefault((r.get("run_id"), r.get("phase")), []).append(values)
    out = []
    for (run_id, phase), v in runs.items():
        v.sort()
        if len({k for k, _, _ in v}) < 2:
            continue
        fit = linear_deviation([(k, i) for k, i, _ in v])
        out.append([run_id, phase, round(fit["a_per_kval"], 5), round(fit["offset_a"], 3),
                    f"{v[0][1] / v[0][2]:.0%} (KVAL {v[0][0]:g})", f"{v[-1][1] / v[-1][2]:.0%} (KVAL {v[-1][0]:g})"])
    return out


def speed_latest(rows: list[dict]) -> list[dict]:
    """Per condition and target current, the rows of its newest run, as numbers."""
    newest: dict = {}
    for r in rows:
        key = (r.get("condition"), _num(r.get("target_a")))
        newest[key] = max(newest.get(key, ""), r.get("run_id", ""))
    out = []
    for r in rows:
        key = (r.get("condition"), _num(r.get("target_a")))
        speed, amps = _num(r.get("speed")), _num(r.get("amplitude_a"))
        if r.get("run_id", "") == newest[key] and speed is not None and amps is not None:
            out.append({**r, "target_a": key[1], "speed": speed, "amplitude_a": amps,
                        "ratio": _num(r.get("ratio"))})
    return out


def speed_markdown(rows: list[dict]) -> str:
    points = speed_latest(rows)
    if not points:
        return "no speed rows\n"
    speeds = sorted({p["speed"] for p in points if p["speed"] > 0})
    body = []
    for key in dict.fromkeys((p["condition"], p["target_a"]) for p in points):
        group = {p["speed"]: p for p in points if (p["condition"], p["target_a"]) == key}
        still = group.get(0.0)
        body.append([key[0], f"{key[1]:g}", None if still is None else f"{still['amplitude_a']:.3f}",
                     *[f"{group[s]['ratio']:.2f}" if s in group and group[s]["ratio"] is not None else ""
                       for s in speeds],
                     next(iter(group.values())).get("kept_turning"), next(iter(group.values())).get("run_id")])
    header = ["condition", "target [A]", "standstill [A]", *[f"{s:g}" for s in speeds], "kept turning", "run"]
    return ("## T3: phase current amplitude while turning (ratio to standstill; columns: full steps/s)\n\n"
            + table(header, body))


def torque_markdown(rows: list[dict]) -> str:
    """T1 only: rows of the static torque (t3) from earlier records are left out."""
    out = []
    t1 = t1_table(rows)
    if t1:
        out += ["## T1: standstill current\n", table(
            ["run", "phase", "KVAL", "after [s]", "expected [A]", "measured [A]", "ratio", "R = V/I [ohm]"], t1)]
    fits = t1_fits(rows)
    if fits:
        out += ["\n## T1: current = a x KVAL + b\n", table(
            ["run", "phase", "a [A/KVAL]", "b [A]", "measured / expected, lowest", "highest"], fits)]
    return "\n".join(out) if out else "no torque rows\n"
