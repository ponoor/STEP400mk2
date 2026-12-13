"""Phase current while turning (T3): amplitude of the recorded waveform, KVAL from the T1
line, the record of each speed and the graphs."""

from __future__ import annotations

import json
import math

import numpy as np

from .current import MotorLimit

PWM_HZ = 23400.0  # measured in T1-4
STALL_RATIO = 0.10  # below this share of the standstill amplitude: faster speeds are skipped
MIN_AMPLITUDE_A = 0.02  # below this no half cycle is looked for
CYCLES = 25  # electrical cycles per record (20 or more complete ones after dropping the ends)


def electrical_hz(speed: float) -> float:
    """One electrical cycle is 4 full steps."""
    return speed / 4.0


def record_plan(speed: float, max_rate: float = 1e6, max_points: float = 1e6, min_s: float = 0.2):
    """(seconds, sample rate): CYCLES cycles, 1 MS/s unless that is more than max_points."""
    seconds = max(min_s, CYCLES / electrical_hz(speed))
    return seconds, min(max_rate, max_points / seconds)


def blocks(current: np.ndarray, rate: float, pwm_hz: float = PWM_HZ):
    """(values, rate): the median of every PWM period, which takes out the ripple and the
    few-us spikes."""
    n = max(1, int(round(rate / pwm_hz)))
    m = current.size // n * n
    return np.median(np.asarray(current[:m], float).reshape(-1, n), axis=1), rate / n


def amplitude(current: np.ndarray, rate: float, pwm_hz: float = PWM_HZ) -> dict:
    """Amplitude from the positive half cycles (with REF = GND the negative ones read 0): per
    complete half cycle the median of its top 5 %, averaged."""
    y, yrate = blocks(current, rate, pwm_hz)
    top = float(np.percentile(y, 99)) if y.size else 0.0
    out = {"amplitude_a": max(top, 0.0), "half_cycles": 0, "measured_hz": None}
    if top < MIN_AMPLITUDE_A:
        return out
    above = np.concatenate(([False], y > 0.2 * top, [False]))
    edges = np.flatnonzero(above[1:] != above[:-1])
    peaks, centers = [], []
    for a, b in zip(edges[::2], edges[1::2]):
        if a == 0 or b == y.size or y[a:b].max() <= 0.5 * top:  # cut by the record, or noise
            continue
        run = np.sort(y[a:b])
        peaks.append(float(np.median(run[-max(1, math.ceil(0.05 * run.size)):])))
        centers.append((a + b - 1) / 2 / yrate)
    if peaks:
        out.update(amplitude_a=float(np.mean(peaks)), half_cycles=len(peaks))
    if len(centers) >= 2:
        out["measured_hz"] = (len(centers) - 1) / (centers[-1] - centers[0])
    return out


def stalled(amplitude_a: float, standstill_a: float) -> bool:
    return amplitude_a < STALL_RATIO * standstill_a


def kval_from_line(target_a: float, line: dict | None, limit: MotorLimit) -> dict:
    """KVAL for the target current from the measured line of T1 (I = a * KVAL + b), else from
    VS * KVAL / 256 / R. Never above the KVAL the current limit allows, whatever the line says."""
    top = limit.kval_for(limit.rated_a)
    if line:
        wanted = math.floor((target_a - line["offset_a"]) / line["a_per_kval"])
        source = "T1 line"
    else:
        wanted = math.floor(min(target_a, limit.rated_a) * 256.0 * limit.r_total / limit.vs)
        source = "formula"
    kval = max(0, min(top, wanted))
    expected = line["a_per_kval"] * kval + line["offset_a"] if line else limit.voltage_current(kval)
    return {"kval": kval, "expected_a": expected, "wanted_kval": wanted, "clamped": wanted > top,
            "source": source}


def latest_t1_line(results, motor: str, supply_v: float) -> dict | None:
    """The "linear" fit of the newest torque_t1 run of this motor and supply."""
    for path in sorted(results.glob("*_torque_t1*/summary.json"), reverse=True):
        try:
            s = json.loads(path.read_text())
            line, config = s["linear"], s["config"]
            if (config["motor"]["name"] == motor and float(config["supply"]["voltage"]) == supply_v
                    and line["a_per_kval"] > 0):
                return {**line, "run_id": path.parent.name}
        except (ValueError, KeyError, TypeError):
            continue
    return None


def plot_wave(path, current: np.ndarray, rate: float, hz: float, title: str, cycles: int = 4) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    n = min(current.size, int(cycles / hz * rate))
    y, yrate = blocks(current[:n], rate)
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(np.arange(n) / rate * 1e3, current[:n], lw=0.4, label="samples")
    ax.plot((np.arange(y.size) + 0.5) / yrate * 1e3, y, lw=0.9, label="median per PWM period")
    ax.set_xlabel("time [ms]")
    ax.set_ylabel("phase A current [A]")
    ax.set_title(title, fontsize=10)
    ax.legend(loc="upper right")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def plot_speed(path, points: list[dict], title: str) -> None:
    """points: condition, target_a, speed, amplitude_a. One line per condition and target."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    conditions = list(dict.fromkeys(p["condition"] for p in points))
    targets = sorted({p["target_a"] for p in points})
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in dict.fromkeys((p["condition"], p["target_a"]) for p in points):
        line = sorted((p["speed"], p["amplitude_a"]) for p in points if (p["condition"], p["target_a"]) == key)
        ax.plot([x for x, _ in line], [y for _, y in line], color=f"C{conditions.index(key[0])}",
                linestyle=("-", "--", ":", "-.")[targets.index(key[1]) % 4], marker="o", ms=4,
                label=f"{key[0]} {key[1]:g} A")
    ax.set_xscale("log")
    speeds = sorted({p["speed"] for p in points})
    ax.set_xticks(speeds, [f"{s:g}" for s in speeds])
    ax.set_xlabel("speed [full steps/s]")
    ax.set_ylabel("phase current amplitude [A]")
    ax.set_ylim(bottom=0)
    ax.set_title(title, fontsize=10)
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
