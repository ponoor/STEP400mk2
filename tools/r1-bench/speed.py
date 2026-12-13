#!/usr/bin/env python3
"""T3 (plan 3.5): amplitude of the phase A current while the unloaded shaft turns.

For every condition (voltage mode with and without BEMF compensation, current mode) and
target current: the amplitude at standstill, then at each speed. Needs find-peak; the KVAL
of the voltage mode comes from the newest t1.
"""

from __future__ import annotations

import json
import sys
import time

from r1bench import bench, config, runlog, speedcalc, torquecalc
from r1bench.ad2 import AD2
from r1bench.current import CurrentLimitError
from r1bench.motorctl import Axis, Ina240, MotorError, confirm_motor
from r1bench.operator import Operator, OperatorAbort
from r1bench.serialdiag import DiagError
from torque import T1_SECONDS, open_axis, peak_file, rest

CONDITIONS = {"bemf": "voltage", "nobemf": "voltage", "current": "current"}  # -> driver mode
SETTLE_AT_SPEED_S = 0.5


def plan_settings(cfg, limit, targets: list[float], line: dict | None) -> dict:
    """Per target: KVAL (voltage mode) and TVAL (current mode) with the currents they give."""
    out = {}
    for a in targets:
        tval = limit.tval_for(a)
        out[a] = {"voltage": speedcalc.kval_from_line(a, line, limit),
                  "current": {"tval": tval, "expected_a": limit.check_tval([tval])}}
    return out


def describe(plan: dict) -> str:
    lines = []
    for a, p in plan.items():
        v, c = p["voltage"], p["current"]
        text = (f"{a:g} A: voltage mode KVAL {v['kval']} ({v['source']}: {v['expected_a']:.2f} A), "
                f"current mode TVAL {c['tval']} ({c['expected_a']:.2f} A)")
        if v["clamped"]:
            text += (f"\n    ! {a:g} A would need KVAL {v['wanted_kval']}: held at {v['kval']} by the current "
                     f"limit, so the voltage mode gets about {v['expected_a']:.2f} A, not {a:g} A")
        lines.append(text)
    return "\n".join("  " + x for x in lines)


class Sweep:
    """The motor commands of one sweep (one condition, one target current)."""

    def __init__(self, cfg, axis: Axis, ad2, ina: Ina240, args):
        self.cfg, self.axis, self.ad2, self.ina, self.args = cfg, axis, ad2, ina, args

    def prepare(self, condition: str) -> None:
        """HiZ, mode and BEMF registers of the condition."""
        self.axis.configure(CONDITIONS[condition])
        if condition == "nobemf":
            int_spd = int(self.cfg.section("motor")["bemf_param"][0])
            self.axis._send("/setBemfParam", self.axis.axis, int_spd, 0, 0, 0)

    def set_current(self, mode: str, setting: dict) -> None:
        if mode == "voltage":
            self.axis.set_kval(setting["kval"])
        else:
            t = setting["tval"]
            self.axis._send("/setTval", self.axis.axis, t, t, t, t)

    def speed_profile(self) -> None:
        """Set while stopped (the driver takes it only then), and read back."""
        top = max(self.args.speeds)
        max_speed = float(int(top * 1.25) + 1)
        a = self.axis.axis
        self.axis._send("/setSpeedProfile", a, float(self.args.acc), float(self.args.acc), max_speed)
        got = float(self.axis.ask("/getSpeedProfile", "/speedProfile")[3])
        if got < top:
            raise MotorError(f"MAX_SPEED is {got:.0f} step/s, below the top speed {top:g}")
        full = float(self.axis.ask("/getFullstepSpeed", "/fullstepSpeed")[1])
        if full <= top:
            raise MotorError(f"the driver switches to full steps at {full:.0f} step/s, below the top speed {top:g}")

    def wait_not_busy(self, seconds: float) -> None:
        deadline = time.monotonic() + seconds
        while int(self.axis.ask("/getBusy", "/busy")[1]):
            if time.monotonic() > deadline:
                raise MotorError("the motor did not reach the speed")
            time.sleep(0.05)

    def run_at(self, speed: float, previous: float) -> float:
        """/run, waits for the constant speed and 0.5 s more. Returns the speed of the driver."""
        self.axis._send("/run", self.axis.axis, float(speed))
        self.wait_not_busy(abs(speed - previous) / self.args.acc + 5.0)
        time.sleep(SETTLE_AT_SPEED_S)
        if int(self.axis.ask("/getHiZ", "/HiZ")[1]):
            raise MotorError("the axis went to HiZ while turning (over current or stall protection?)")
        got = abs(float(self.axis.ask("/getSpeed", "/speed")[1]))
        if abs(got - speed) > 0.05 * speed:
            raise MotorError(f"the driver turns at {got:.1f} step/s, not {speed:g}")
        return got

    def stop(self, speed: float) -> None:
        """Slows down to 0, then HiZ."""
        if speed:
            self.axis._send("/run", self.axis.axis, 0.0)
            self.wait_not_busy(speed / self.args.acc + 5.0)
        self.axis.hiz()

    def record(self, seconds: float, rate: float):
        """(current in A, actual sample rate)"""
        channel = self.ina.channel
        for _ in range(3):
            cap = self.ad2.record(seconds, analog_channels=(channel,), analog_rate=rate)
            if cap.ok:
                return torquecalc.amps(cap.analog[channel], self.ina.cal), cap.analog_rate
        raise MotorError(f"AD2: {cap.problems()}")


def sweep_one(sweep: Sweep, run, condition: str, target: float, setting: dict, el: int, points: list) -> None:
    """Appends one dict per measured point to points (speed 0: standstill)."""
    mode = CONDITIONS[condition]
    axis, ina, args = sweep.axis, sweep.ina, sweep.args
    rated = axis.osc.limit.rated_a
    sweep.prepare(condition)
    ina.take_zero(setting["expected_a"], f"{condition} {target:g} A")
    sweep.set_current(mode, setting)
    axis.energize()
    speed = 0.0
    try:
        axis.goto_el(el)
        time.sleep(0.5)
        standstill = ina.current(T1_SECONDS)["current_a"]
        if standstill <= speedcalc.MIN_AMPLITUDE_A:
            raise MotorError(f"standstill current {standstill:.3f} A at EL_POS {el}: run find-peak again")
        base = {"condition": condition, "mode": mode, "target_a": target, "standstill_a": standstill,
                "kval": setting.get("kval"), "tval": setting.get("tval")}
        points.append({**base, "speed": 0.0, "amplitude_a": standstill, "ratio": 1.0})
        print(f"{condition} {target:g} A: standstill {standstill:.3f} A")
        sweep.speed_profile()
        for target_speed in args.speeds:
            sweep.run_at(target_speed, speed)
            speed = target_speed
            seconds, rate = speedcalc.record_plan(speed)
            current, rate = sweep.record(seconds, rate)
            m = speedcalc.amplitude(current, rate)
            hz = speedcalc.electrical_hz(speed)
            point = {**base, "speed": speed, "amplitude_a": round(m["amplitude_a"], 4),
                     "ratio": round(m["amplitude_a"] / standstill, 4), "half_cycles": m["half_cycles"],
                     "elec_hz_calc": hz,
                     "elec_hz_meas": None if m["measured_hz"] is None else round(m["measured_hz"], 2)}
            points.append(point)
            speedcalc.plot_wave(run.dir / f"wave_{condition}_{target:g}A_{speed:g}.png", current, rate, hz,
                                f"{condition} {target:g} A, {speed:g} full steps/s")
            print(f"  {speed:6g} step/s: {point['amplitude_a']:.3f} A (ratio {point['ratio']:.2f}), "
                  f"{m['half_cycles']} half cycles, {point['elec_hz_meas']} Hz (expected {hz:g})")
            run.save()
            if m["amplitude_a"] > rated:
                raise MotorError(f"amplitude {m['amplitude_a']:.2f} A is above the rating {rated} A: stopped")
            if speedcalc.stalled(m["amplitude_a"], standstill):
                print(f"  below {speedcalc.STALL_RATIO:.0%} of the standstill amplitude: faster speeds skipped")
                break
        sweep.stop(speed)
    except BaseException:
        axis.hiz()  # at once, without the ramp
        raise


def ask_kept_turning(op: Operator, condition: str, currents: list[float]) -> str:
    text = (f"{condition} ({', '.join(f'{a:g}' for a in currents)} A): did the motor keep turning at every speed "
            "(no stall noise, no stop)? [y / n / speed where it failed]")
    while True:
        a = op.ask(text).strip().lower()
        if a in ("y", "n") or a.replace(".", "", 1).isdigit() or not op.tty:
            return a
        print("y, n or a speed")


def log_points(cfg, run, points: list[dict], answer: str) -> None:
    for p in points:
        runlog.log_speed(cfg, {
            "run_id": run.id, "date": run.summary["date"], "firmware": run.summary.get("firmware"),
            "supply": f"{cfg.supply_v:g} V", **{k: v for k, v in p.items() if k in runlog.SPEED_COLUMNS},
            "kept_turning": answer})


def main(argv=None) -> int:
    ap = config.argument_parser(__doc__)
    ap.add_argument("--conditions", default=",".join(CONDITIONS))
    ap.add_argument("--currents", default="1.0,1.9", help="target currents, A")
    ap.add_argument("--speeds", default="50,100,200,400,800,1600", help="full steps/s")
    ap.add_argument("--acc", type=float, default=200.0, help="acceleration and deceleration, full steps/s^2")
    ap.add_argument("--use-cal", action="store_true", help="use the gain of ina240_cal.json")
    args = ap.parse_args(argv)
    conditions = args.conditions.split(",")
    if set(conditions) - set(CONDITIONS):
        ap.error(f"--conditions: {', '.join(CONDITIONS)}")
    currents = [float(x) for x in args.currents.split(",")]
    args.speeds = sorted(float(x) for x in args.speeds.split(","))
    if args.speeds[0] <= 0 or args.acc <= 0 or min(currents) <= 0:
        ap.error("speeds, currents and --acc must be above 0")
    cfg = config.load(args.config)
    run = runlog.Run(cfg, "speed")
    op = Operator(run.dir)
    points, logged, answers = [], 0, {}
    try:
        path = peak_file(cfg, "A")
        if not path.exists():
            raise MotorError("run torque.py find-peak --phase A first")
        el = int(json.loads(path.read_text())["el"])
        line = speedcalc.latest_t1_line(runlog.results_dir(cfg), cfg.section("motor")["name"], cfg.supply_v)
        print(f"T1 line: {line['a_per_kval']:.5f} A/KVAL {line['offset_a']:+.3f} A ({line['run_id']})" if line else
              "no T1 record for this motor and supply: KVAL from VS * KVAL / 256 / R (the current will be lower)")
        plan = plan_settings(cfg, bench.motor_limit(cfg, shunt=True), currents, line)
        print(describe(plan))
        confirm_motor(cfg, op, "INA240 in phase A (REF = GND, ch1), NOTHING attached to the shaft, and safe for it "
                      f"to spin up to {args.speeds[-1] / 200:g} rev/s (1.8 deg motor)?")
        run.summary.update(el=el, t1_line=line, plan=plan, speeds=args.speeds, acc=args.acc, points=points,
                           answers_kept_turning=answers)
        with AD2(ranges={1: 50.0, 2: 50.0}, configuration=1) as ad2, bench.open_link(cfg) as link, \
                bench.serial_diag(cfg) as diag:
            ina = Ina240(cfg, ad2, use_cal=args.use_cal)
            axis = open_axis(cfg, link, diag, run)
            sweep = Sweep(cfg, axis, ad2, ina, args)
            try:
                for condition in conditions:
                    for target in currents:
                        sweep_one(sweep, run, condition, target, plan[target][CONDITIONS[condition]], el, points)
                        run.summary["ina240"] = ina.record()
                        run.save()
                    answers[condition] = ask_kept_turning(op, condition, currents)
                    log_points(cfg, run, points[logged:], answers[condition])
                    logged = len(points)
                run.summary["registers"] = axis.registers(diag)
            finally:
                rest(axis, hiz=True)
    except (OperatorAbort, DiagError, MotorError, CurrentLimitError, torquecalc.CalibrationError,
            KeyboardInterrupt) as ex:
        run.summary["error"] = repr(ex)
        print(f"stopped: {ex}", file=sys.stderr)
        return 1
    finally:
        log_points(cfg, run, points[logged:], "")  # what was measured before a stop
        if points:
            speedcalc.plot_speed(run.dir / "speed_all.png", points_turning(points), run.id)
            for condition in dict.fromkeys(p["condition"] for p in points):
                speedcalc.plot_speed(run.dir / f"speed_{condition}.png",
                                     points_turning([p for p in points if p["condition"] == condition]),
                                     f"{run.id} {condition}")
        run.summary["answers"] = op.answers
        run.save()
    print(f"results: {run.dir}")
    return 0


def points_turning(points: list[dict]) -> list[dict]:
    """Without the standstill points (no place on a logarithmic speed axis)."""
    return [p for p in points if p["speed"] > 0]


if __name__ == "__main__":
    sys.exit(main())
