"""Numbers from the recorded waveforms (pure functions)."""

from __future__ import annotations

import numpy as np


def excursions(v: np.ndarray, rate: float, low: float, high: float, baseline_s: float = 1.0) -> dict:
    """Mean before the event, extremes and the time outside [low, high]."""
    out = (v < low) | (v > high)
    n0 = max(1, min(v.size, int(baseline_s * rate)))
    longest = 0
    if out.any():
        edges = np.flatnonzero(np.diff(np.concatenate(([0], out.view(np.int8), [0]))))
        longest = int(np.max(edges[1::2] - edges[::2]))
    first = int(np.argmax(out)) if out.any() else None
    return {"mean_before_v": round(float(v[:n0].mean()), 4), "min_v": round(float(v.min()), 4),
            "max_v": round(float(v.max()), 4), "min_at_s": round(float(np.argmin(v)) / rate, 7),
            "outside_us": round(float(out.sum()) / rate * 1e6, 2),
            "longest_outside_us": round(longest / rate * 1e6, 2),
            "first_outside_s": None if first is None else round(first / rate, 7)}


def mcu_stop(edges: np.ndarray, t_end: float, gap: float = 0.2, pause: float = 0.02,
             lookback: float = 1.5) -> float | None:
    """Time the loop stopped, from the P0 edges (the loop toggles P0 about every 50 us).

    The last edge before a gap of `gap` s or more. The HardFault handler of the firmware
    waits for the brake and then raises P0 once before the reset: with a pause of `pause`
    s or more shortly before the gap, the stop is the edge before that pause."""
    t = np.asarray(edges, float)
    if t.size < 2:
        return None
    d = np.diff(np.append(t, t_end))
    big = np.flatnonzero(d >= gap)
    if big.size == 0:
        return None
    i = int(big[0])
    earlier = [j for j in np.flatnonzero(d[:i] >= pause) if t[i] - t[j] <= lookback]
    return float(t[earlier[0]] if earlier else t[i])


def pwm_stats(v: np.ndarray, rate: float, threshold: float) -> dict:
    """Duty and frequency of a PWM signal, and its mean."""
    high = v > threshold
    rise = np.flatnonzero(~high[:-1] & high[1:]) + 1
    v = despike(v, rate)
    out = {"mean_v": float(v.mean()), "duty": float(high.mean()), "frequency_hz": None}
    if rise.size >= 2:
        span = high[rise[0]:rise[-1]]
        out["duty"] = float(span.mean())
        out["mean_v"] = float(v[rise[0]:rise[-1]].mean())
        out["frequency_hz"] = float((rise.size - 1) * rate / (rise[-1] - rise[0]))
    return out


def level_stats(v: np.ndarray) -> dict:
    """Level of a DC-like signal: the median (a few-us common-mode spike on the AD2 input,
    all of one sign, pulls the mean off but not the median), with the mean and the
    difference kept as a measure of the noise."""
    p1, p99 = np.percentile(v, [1, 99])
    median, mean = float(np.median(v)), float(v.mean())
    return {"median": median, "mean": mean, "mean_minus_median": mean - median,
            "p1": float(p1), "p99": float(p99)}


def despike(v: np.ndarray, rate: float, spike_us: float = 8.0, low: float = 0.05, high: float = 2.0) -> np.ndarray:
    """Replace the narrow spikes of a PWM waveform by the local level.

    A sample is a spike when it is `low` to `high` volts away from the median of the
    `spike_us` window around it. Real PWM edges and pulses are tens of volts away from
    the window median (`high` leaves them alone), so a narrow real pulse survives. The
    spikes seen on AD2 ch 2 are about 0.2 V high and a few us wide."""
    v = np.asarray(v, float)
    w = max(3, int(round(spike_us * 1e-6 * rate)) | 1)
    if v.size < 2 * w:
        return v.copy()
    half, out, chunk = w // 2, v.copy(), 1 << 18
    for a in range(0, v.size, chunk):
        b = min(v.size, a + chunk)
        lo, hi = max(0, a - half), min(v.size, b + half)
        seg = np.pad(v[lo:hi], half, mode="edge")
        med = np.median(np.lib.stride_tricks.sliding_window_view(seg, w), axis=1)[a - lo + 0:a - lo + (b - a)]
        d = np.abs(v[a:b] - med)
        out[a:b] = np.where((d > low) & (d < high), med, v[a:b])
    return out


def pwm_mean(v: np.ndarray, rate: float) -> dict:
    """Mean of a PWM waveform with the spikes taken out; the raw mean is kept."""
    raw = float(np.mean(v))
    clean = float(np.mean(despike(v, rate)))
    return {"mean_v": clean, "raw_mean_v": raw, "spike_effect_v": raw - clean}


def envelope(v: np.ndarray, rate: float, points: int = 4000):
    """(time, min, max) per bin, for plotting long records without losing spikes."""
    n = max(1, v.size // points)
    m = v.size // n * n
    b = v[:m].reshape(-1, n)
    return np.arange(b.shape[0]) * n / rate, b.min(axis=1), b.max(axis=1)


def digital_envelope(edges: np.ndarray, initial: int, duration: float, points: int = 4000):
    """(time, min, max) per bin of a digital signal given by its edge times."""
    t = np.linspace(0.0, duration, points + 1)
    before = np.searchsorted(edges, t, side="left")
    start = (int(initial) + before[:-1]) % 2
    toggles = np.diff(before) > 0
    lo = np.where(toggles, 0, start).astype(float)
    hi = np.where(toggles, 1, start).astype(float)
    return t[:-1], lo, hi
