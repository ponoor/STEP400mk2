"""Calculations of the torque tests (pure functions)."""

from __future__ import annotations

import statistics

EL_CYCLE = 512  # microsteps (1/128) of one electrical cycle: 4 full steps


class CalibrationError(Exception):
    pass


def fit_ina240(points: list[tuple[float, float]], nominal_v_per_a: float = 2.0) -> dict:
    """points: (amps of the multimeter, volts of the INA240 output)."""
    if len(points) < 2 or len({a for a, _ in points}) < 2:
        raise CalibrationError("need at least two different currents")
    amps = [a for a, _ in points]
    volts = [v for _, v in points]
    fit = statistics.linear_regression(volts, amps)
    if fit.slope <= 0:
        raise CalibrationError("the output does not rise with the current")
    v_per_a = 1.0 / fit.slope
    return {"gain_a_per_v": fit.slope, "zero_v": -fit.intercept / fit.slope, "v_per_a": v_per_a,
            "gain_error": v_per_a / nominal_v_per_a - 1.0,
            "residual_a": [round(a - (fit.intercept + fit.slope * v), 5) for a, v in points]}


INA240_GAIN_PER_OHM = 20.0  # INA240A1: 20 V/V, so the gain in V/A is 20 * R_shunt
RECOMMENDED_SHUNT = 0.1  # ohm: the nominal gain is trusted only with this shunt


def nominal_gain(r_shunt: float) -> float:
    """INA240A1 module gain [V/A] = 20 * shunt."""
    return INA240_GAIN_PER_OHM * r_shunt


def uses_nominal_gain(r_shunt: float) -> bool:
    """False for any other shunt (e.g. 0.05 ohm: the solder resistance is a few percent of it):
    measurements are then allowed only with a calibration."""
    return abs(r_shunt - RECOMMENDED_SHUNT) < 1e-9


def classify_zero(volts: float, gnd_tol: float = 0.05, mid_v: float = 2.5, mid_tol: float = 0.25) -> str:
    """Zero of the INA240 output at 0 A: "gnd" (REF = GND) or "mid" (REF = midpoint).
    Anything else is a wiring or REF problem."""
    if abs(volts) <= gnd_tol:
        return "gnd"
    if abs(volts - mid_v) <= mid_tol:
        return "mid"
    raise CalibrationError(f"INA240 output at 0 A is {volts:.3f} V: neither 0 V (REF = GND, +-{gnd_tol} V) "
                           f"nor {mid_v} V (REF = midpoint, +-{mid_tol} V): check REF, the 5 V supply and the wiring")


def max_current(zero_v: float, gain_v_per_a: float, out_max_v: float) -> float:
    """Largest current whose output stays below out_max_v (the output saturates above it)."""
    return (out_max_v - zero_v) / gain_v_per_a


def check_range(zero_v: float, gain_v_per_a: float, out_max_v: float, need_a: float) -> float:
    limit = max_current(zero_v, gain_v_per_a, out_max_v)
    if need_a > limit + 1e-9:
        raise CalibrationError(f"{need_a:.2f} A is out of range: with the zero at {zero_v:.2f} V the output "
                               f"saturates above {limit:.2f} A. Set REF of the INA240 to GND (0 to about 2.4 A)")
    return limit


def amps(volts, cal: dict):
    return (volts - cal["zero_v"]) * cal["gain_a_per_v"]


def el_delta(target: int, current: int) -> int:
    """Shortest move in 1/128 microsteps from current to target electrical position."""
    return (target - current + EL_CYCLE // 2) % EL_CYCLE - EL_CYCLE // 2


def kval_points(low: int, high: int, n: int = 12) -> list[int]:
    if high <= low:
        return [high]
    return sorted({round(low + (high - low) * i / (n - 1)) for i in range(n)})


def linear_deviation(pairs: list[tuple[int, float]], fit_from: float = 0.5) -> dict:
    """I = a * KVAL + b fitted to the upper part of the KVAL range; the deviation of
    every point shows the loss at low duty."""
    pairs = sorted(pairs)
    upper = [p for p in pairs if p[0] >= pairs[0][0] + fit_from * (pairs[-1][0] - pairs[0][0])]
    if len(upper) < 2:
        upper = pairs
    fit = statistics.linear_regression([k for k, _ in upper], [i for _, i in upper])
    return {"a_per_kval": fit.slope, "offset_a": fit.intercept, "fitted_from_kval": upper[0][0],
            "deviation_a": {k: round(i - (fit.intercept + fit.slope * k), 4) for k, i in pairs}}


GAIN_TOLERANCE = 0.05


def shunt_check(raw: list[tuple[float, float, float]], r_shunt: float, nominal: float,
                psu: list[float | None] | None = None) -> dict:
    """The shunt check of the INA240 gain. raw: (target A, INA240 output V, voltage V read at the
    INA240 IN+/IN- pins); the 0 A row removes both offsets. Returns the table rows, the gain from the
    shunt voltage and the decision: "nominal" within +-5 % of the nominal gain, else "calibrated"."""
    zero = next((r for r in raw if r[0] == 0), None)
    if zero is None:
        raise CalibrationError("the 0 A point is needed (it removes the offsets)")
    psu = psu or [None] * len(raw)
    rows = []
    for (target, out_v, v_in), shown in zip(raw, psu):
        a_shunt = (v_in - zero[2]) / r_shunt
        a_ina = (out_v - zero[1]) / nominal
        row = {"target_a": target, "ina240_v": out_v, "shunt_v": v_in, "i_ina240_nominal_a": a_ina,
               "i_shunt_a": a_shunt, "i_psu_a": shown}
        if target:
            row["diff_ina240_pct"] = (a_ina / a_shunt - 1.0) * 100 if a_shunt else None
            row["diff_psu_pct"] = (shown / a_shunt - 1.0) * 100 if shown and a_shunt else None
        rows.append(row)
    points = [(r["i_shunt_a"], r["ina240_v"]) for r in rows]
    fit = fit_ina240(points, nominal)
    return {"rows": rows, "points": points, "fit": fit,
            "decision": "nominal" if abs(fit["gain_error"]) <= GAIN_TOLERANCE else "calibrated"}


AGREEMENT_TOLERANCE = 0.03


def odd_one_out(i_ina240: float, i_shunt: float, i_psu: float | None, tol: float = AGREEMENT_TOLERANCE) -> dict | None:
    """Three currents of one point: the INA240 (nominal gain), the voltage over the shunt, the
    supply's display. If two agree within +-tol of each other and the third does not, name the third.
    Returns None if all three agree, if fewer than three are known, or if no pair agrees."""
    if i_psu is None or not (i_ina240 and i_shunt and i_psu):
        return None
    values = {"ina240": i_ina240, "shunt": i_shunt, "psu": i_psu}
    names = list(values)
    close = {(a, b): abs(values[a] / values[b] - 1.0) <= tol for i, a in enumerate(names) for b in names[i + 1:]}
    agreeing = [pair for pair, ok in close.items() if ok]
    if len(agreeing) == 3 or len(agreeing) != 1:
        return None
    odd = next(n for n in names if n not in agreeing[0])
    others = [values[n] for n in agreeing[0]]
    return {"odd": odd, "value_a": values[odd], "others_a": others,
            "off_pct": (values[odd] / (sum(others) / 2) - 1.0) * 100}


def resistance(terminal_v: float | None, current_a: float, min_a: float = 0.05) -> float | None:
    """R = terminal voltage / current (the shunt is outside the terminals)."""
    if terminal_v is None or current_a <= min_a:
        return None
    return round(terminal_v / current_a, 4)


def resistance_deviation(pairs: list[tuple[int, float | None]], r_phase: float) -> dict:
    """R at every KVAL, its mean, and how far V = R * I plus an offset (a straight line in
    I) departs: reported as the difference of each R from the mean and from the rated value."""
    rs = [(k, r) for k, r in pairs if r is not None]
    if not rs:
        return {"mean_ohm": None, "rated_ohm": r_phase, "per_kval": {}}
    mean = statistics.fmean(r for _, r in rs)
    return {"mean_ohm": round(mean, 4), "rated_ohm": r_phase, "mean_vs_rated_pct": round((mean / r_phase - 1) * 100, 2),
            "per_kval": {k: {"r_ohm": r, "from_mean_pct": round((r / mean - 1) * 100, 2)} for k, r in rs}}


def terminal_line(points: list[tuple[float, float]]) -> dict:
    """V = R * I + offset over (current A, terminal V): R is the slope, and each point's
    distance from the line [V] shows what is not a plain resistance (low duty, dead time)."""
    fit = statistics.linear_regression([i for i, _ in points], [v for _, v in points])
    return {"r_slope_ohm": round(fit.slope, 4), "offset_v": round(fit.intercept, 4),
            "residual_v": [round(v - (fit.intercept + fit.slope * i), 4) for i, v in points]}


# --- find-peak -------------------------------------------------------------------------

PEAK_MIN_RATIO = 0.10  # below this share of the expected current: a wiring error
SPAN_LIMITS = (0.25, 0.60)  # share of one cycle with current (REF = GND shows the positive half only)
FLAT_TOP = 0.98


def find_peak(samples: list[tuple[int, float]], expected_a: float, noise_a: float) -> dict:
    """samples: (EL_POS, current above the zero) over one electrical cycle, evenly spaced.

    A low duty takes current away (that is what T1 looks at), so only what a wiring error
    would look like stops the run: almost no current, or current over much less or much more
    than about half a cycle. The peak is the middle of the flat top (>= 98 % of the maximum),
    which may wrap around the end of the cycle."""
    s = sorted((int(e) % EL_CYCLE, float(a)) for e, a in samples)
    top = max(a for _, a in s)
    threshold = max(3 * noise_a, 0.02 * expected_a)  # the floor covers a zero with no visible noise
    span = sum(a > threshold for _, a in s) / len(s)
    out = {"peak_a": top, "ratio": top / expected_a, "span_fraction": round(span, 4),
           "threshold_a": round(threshold, 5)}
    if top < PEAK_MIN_RATIO * expected_a:
        raise CalibrationError(f"largest reading {top:.3f} A is below {PEAK_MIN_RATIO:.0%} of the expected "
                               f"{expected_a:.2f} A: check which phase the INA240 is in and its orientation")
    if not SPAN_LIMITS[0] <= span <= SPAN_LIMITS[1]:
        raise CalibrationError(f"current flows over {span:.0%} of the cycle, expected {SPAN_LIMITS[0]:.0%} to "
                               f"{SPAN_LIMITS[1]:.0%}: check the INA240 wiring and REF")
    n = len(s)
    high = [a >= FLAT_TOP * top for _, a in s]
    runs = []
    for i in range(n):
        if high[i] and not high[i - 1]:  # i - 1 = -1 is the other end of the cycle
            length = 1
            while high[(i + length) % n]:
                length += 1
            runs.append([(i + k) % n for k in range(length)])
    best = max(runs, key=lambda r: (len(r), max(s[j][1] for j in r)))
    first, last = s[best[0]][0], s[best[-1]][0]
    out["el"] = (first + ((last - first) % EL_CYCLE) // 2) % EL_CYCLE
    out["flat_top_el"] = [first, last]
    return out


def pwm_leg(phase: str, el: int) -> str | None:
    """Which output of the phase is switching (high side) at this EL_POS, or None if unknown.

    The driver decides this from EL_POS alone. Phase A current is zero at 0 and 256 and peaks
    at 128 and 384 with opposite signs. Measured 2026-12-12 at 384: OUT1A held low (duty 0),
    so OUT2A switches there and OUT1A at 128. Nothing is known for phase B."""
    if phase != "A":
        return None
    if abs(el_delta(384, el)) <= 64:
        return "OUT2A"
    if abs(el_delta(128, el)) <= 64:
        return "OUT1A"
    return None


# --- the wiring of AD2 ch 2 ------------------------------------------------------------

def check_terminal_wiring(points: list[tuple[float, float]], r_phase: float, r_shunt: float) -> None:
    """points: (current A, terminal V) of the first KVALs. Raises if ch 2 cannot be across the
    winding. The slope between the two points is looked at too: an offset of a few tens of mV
    hides the shunt in V / I at low currents (2026-12-12: V / I -0.06 ohm, slope 0.10 ohm)."""
    ratios = [v / i for i, v in points if i > 0.05]
    if not ratios or all(r >= 0.5 * r_phase for r in ratios):
        return
    seen = list(ratios)
    if len(points) >= 2 and abs(points[-1][0] - points[0][0]) > 0.02:
        seen.append((points[-1][1] - points[0][1]) / (points[-1][0] - points[0][0]))
    text = ", ".join(f"{r:.3f}" for r in ratios)
    if any(abs(abs(r) - r_shunt) <= 0.3 * r_shunt for r in seen):
        raise CalibrationError(f"ch 2 is on the shunt ({r_shunt} ohm), not across the winding: V / I = {text} ohm"
                               + (f", slope {seen[-1]:.3f} ohm" if len(seen) > len(ratios) else ""))
    if all(r <= -0.5 * r_phase for r in ratios):
        raise CalibrationError(f"V / I = {text} ohm is negative: ch 2+ and ch 2- are swapped")
    raise CalibrationError(f"ch 2 is not across the winding (V / I = {text} ohm, below half of {r_phase} ohm): "
                           "it may be on the shunt or on one node")


def stuck_leg(duty: float, mean_v: float, vs: float) -> bool:
    """The probed output does not switch: held at the ground or at the supply."""
    tol = max(0.5, 0.03 * vs)
    return (duty <= 0.001 or duty >= 0.999) and (abs(mean_v) <= tol or abs(mean_v - vs) <= tol)
