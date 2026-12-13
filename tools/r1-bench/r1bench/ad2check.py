"""Judgement of the AD2 channel check (pure functions; see ad2_check.py).

Two candidate causes of ch 2 reading +17 % in a current check (2026-12-12):
  (a) a common-mode disturbance that exists only while current flows, turned into a
      differential signal;
  (b) a gain error of the sensitive (+-2.5 V) range.
"""

from __future__ import annotations

GAIN_TOLERANCE = 0.01  # ratio AD2 / multimeter further than this from 1: a gain problem
CM_MEDIAN_V = 0.010  # median with both inputs on one point at about 1 A: this much or more is (a)
CM_WARN_V = 0.005  # more than this offset: noted in later summary.json files
RANGES = {5.0: "+-2.5 V", 50.0: "+-25 V"}  # AD2 range (peak to peak) -> label


def range_label(rng: float) -> str:
    return RANGES.get(rng, f"{rng:g} Vpp")


def gain_rows(points: list[dict]) -> list[dict]:
    """points: [{"tester_v", "readings": {(channel, range): {"median_v", "mean_v"}}}]. A point with
    tester_v == 0 gives the offset of each channel and range; the other points give the ratio
    AD2 / multimeter, raw and with that offset removed. The judgement uses the offset-removed ratio
    (an offset of a few mV is 3-5 % of a 0.1 V point). Without a 0 V point the raw ratio is used."""
    zero = next((p for p in points if p["tester_v"] == 0), None)
    rows = []
    for p in points:
        for (ch, rng), r in p["readings"].items():
            off = zero["readings"][(ch, rng)]["median_v"] if zero and (ch, rng) in zero["readings"] else 0.0
            row = {"tester_v": p["tester_v"], "channel": ch, "range": range_label(rng), "range_vpp": rng,
                   "median_v": r["median_v"], "mean_v": r["mean_v"]}
            if p["tester_v"] == 0:
                row["offset_v"] = r["median_v"]
            else:
                row["ratio_median"] = r["median_v"] / p["tester_v"]
                row["ratio_mean"] = r["mean_v"] / p["tester_v"]
                row["ratio_offset_removed"] = (r["median_v"] - off) / p["tester_v"]
            rows.append(row)
    return rows


def gain_bad(rows: list[dict]) -> dict[tuple[int, float], float]:
    """(channel, range) -> the worst deviation of the ratio from 1 [fraction], for those beyond 1 %."""
    worst: dict[tuple[int, float], float] = {}
    for r in rows:
        if "ratio_offset_removed" not in r:
            continue
        dev = r["ratio_offset_removed"] - 1.0
        key = (r["channel"], r["range_vpp"])
        if abs(dev) > abs(worst.get(key, 0.0)):
            worst[key] = dev
    return {k: v for k, v in worst.items() if abs(v) > GAIN_TOLERANCE}


def judge(channel: int, rows: list[dict], common: dict | None, gain_range: float = 5.0) -> dict:
    """The cause for one channel at the +-2.5 V range (the one used in the current check).
    common: {"median_v", "mean_v", "max_v"} with both inputs on IN- at about 1 A, or None."""
    bad = gain_bad(rows)
    gain_dev = bad.get((channel, gain_range))
    cm = common["median_v"] if common else None
    if gain_dev is not None:
        verdict, text = "b", f"(b) range gain: ratio {gain_dev * 100:+.1f} % from 1 at {range_label(gain_range)}"
    elif cm is not None and cm >= CM_MEDIAN_V:
        verdict, text = "a", f"(a) common mode: median {cm * 1e3:+.1f} mV with both inputs on one point at about 1 A"
    else:
        verdict = "unresolved"
        text = "unresolved: neither the gain nor the common mode explains it (both values are in the table)"
    return {"channel": channel, "verdict": verdict, "text": text,
            "gain_deviation": gain_dev, "common_median_v": cm}


def warnings(rows: list[dict], commons: dict[int, dict]) -> list[str]:
    """Channel / range with a gain beyond 1 % or a common-mode offset beyond 5 mV (the latter
    was measured at +-2.5 V only)."""
    out = [f"AD2 ch {ch} {range_label(rng)}: gain off by {dev * 100:+.1f} % against the multimeter"
           for (ch, rng), dev in sorted(gain_bad(rows).items())]
    for ch, c in sorted(commons.items()):
        if abs(c["median_v"]) > CM_WARN_V:
            out.append(f"AD2 ch {ch} {range_label(5.0)}: {c['median_v'] * 1e3:+.1f} mV offset with both inputs on one "
                       "point at about 1 A (common mode)")
    return out
