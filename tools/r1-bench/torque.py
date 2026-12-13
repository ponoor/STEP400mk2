#!/usr/bin/env python3
"""S3: phase current at standstill (plan 3.5). The current while turning is in speed.py.

cal           T1-0 (optional check): INA240 gain against a multimeter / the shunt
find-peak     electrical position of the positive current peak of a phase
t1            standstill current against KVAL
"""

from __future__ import annotations

import argparse
import json
import sys
import time

import numpy as np

from r1bench import bench, config, runlog, torquecalc
from r1bench.ad2 import AD2
from r1bench.current import CurrentLimitError, GuardedLink
from r1bench.motorctl import REST_KVAL, Axis, Ina240, MotorError, confirm_motor
from r1bench.operator import Operator, OperatorAbort
from r1bench.serialdiag import DiagError

def ad2_inputs():
    return AD2(ranges={1: 50.0, 2: 50.0})


def row(cfg, run, test: str, **values) -> None:
    runlog.log_torque(cfg, {"run_id": run.id, "date": run.summary["date"], "supply": f"{cfg.supply_v:g} V",
                            "test": test, "firmware": run.summary.get("firmware"), **values})


# --- T1-0 ------------------------------------------------------------------------------

SHUNT_CHANNEL = 2
TERMINAL_CHANNEL = 2  # t1: across the motor's phase (differential, +-25 V)
T1_SECONDS = 0.2  # 1 MS/s on two channels: about 46 PWM periods at 23 kHz
SHUNT_MAX_A = 2.5  # the INA240 module is used up to about 2.4 A


def cmd_cal(cfg, args, run, op) -> None:
    targets = [float(x) for x in args.points.split(",")]
    shunt = args.reference == "shunt"
    ina_cfg = cfg.section("ina240")
    r_shunt = float(ina_cfg["r_shunt"])
    out_ch = int(ina_cfg["scope_channel"])
    psu = None
    if args.psu_amps:
        psu = [float(x) for x in args.psu_amps.split(",")]
        if len(psu) != len(targets):
            raise MotorError("--psu-amps needs one value per point (0 for the 0 A point)")
    if shunt:
        if 0 not in targets:
            raise MotorError("--reference shunt needs the 0 A point (it removes the AD2 offset)")
        op.confirm("bench supply -> resistor -> INA240 shunt -> back to the supply (no multimeter) in series; "
                   f"INA240 output to AD2 ch{out_ch} (+ = output, - = GND); AD2 ch{SHUNT_CHANNEL}+ / ch{SHUNT_CHANNEL}- "
                   "on the INA240 IN+ / IN- pins (or the module's IN+ / IN- pins), NOT on the shunt's terminals "
                   f"(contact drops: -10 % on 2026-12-12); ch{SHUNT_CHANNEL}+ on IN+ (the side the current comes in). "
                   "Done?")
    else:
        op.confirm("bench supply -> resistor -> INA240 shunt -> multimeter (current range) in series; INA240 output "
                   f"to AD2 ch{out_ch} (1+ = output, 1- = GND). Done?")
    points, raw, shown, v_means = [], [], [], []
    ranges = {1: 50.0, 2: 50.0}
    if shunt:
        ranges[SHUNT_CHANNEL] = 5.0  # +-2.5 V: 0.1 V at 1 A is far above the 3 mV step of +-25 V
    with AD2(ranges=ranges) as ad2:
        ina = Ina240(cfg, ad2, gain_free=True)
        for n, target in enumerate(targets):
            text = "switch the current off (0 A)" if target == 0 else f"set about {target:g} A"
            if shunt:
                op.ask(f"{text}, wait a few seconds, then press Enter")
                cap = ad2.record(1.0, analog_channels=(out_ch, SHUNT_CHANNEL), analog_rate=100e3)
                if not cap.ok:
                    raise MotorError(f"AD2 record problem: {cap.problems()}")
                # medians: a few-us positive common-mode spike on ch 2 biased the mean by 13-19 %
                volts, v_shunt = float(np.median(cap.analog[out_ch])), float(np.median(cap.analog[SHUNT_CHANNEL]))
                v_means.append({"target": target, "out_mean_v": float(cap.analog[out_ch].mean()),
                                "shunt_mean_v": float(cap.analog[SHUNT_CHANNEL].mean())})
                raw.append((target, volts, v_shunt))
                if target == 0:
                    shown.append(None)
                elif psu:
                    shown.append(psu[n])
                else:
                    shown.append(op.number("power supply current display [A] (all digits shown)", optional=True))
                print(f"  INA240 {volts:.4f} V, IN+/IN- {v_shunt * 1e3:.2f} mV")
                if target and 0 in targets[:n] and abs(v_shunt - raw[targets.index(0)][2]) / r_shunt > SHUNT_MAX_A:
                    raise MotorError(f"the shunt voltage means more than {SHUNT_MAX_A} A: reduce the current")
            else:
                amps = op.number(f"{text}; multimeter reading [A]")
                volts = float(np.median(ina.volts(1.0, 100e3)))
                points.append((amps, volts))
                print(f"  {amps:.4f} A  {volts:.4f} V")
    nominal = ina.nominal
    decision = "nominal" if not shunt else None
    if shunt:
        check = torquecalc.shunt_check(raw, r_shunt, nominal, shown)
        points, fit, decision = check["points"], check["fit"], check["decision"]
        print_shunt_table(check["rows"])
        run.summary["odd_one_out"] = report_odd_ones(check["rows"], out_ch)
        run.summary["reference"] = (f"AD2 ch{SHUNT_CHANNEL} across the INA240 IN+ / IN- pins, r_shunt {r_shunt} ohm as "
                                    "configured (not measured: the shunt tolerance is not in the calibration)")
        for m, (_, vo, vs_) in zip(v_means, raw):
            m["out_mean_minus_median_v"] = round(m["out_mean_v"] - vo, 6)
            m["shunt_mean_minus_median_v"] = round(m["shunt_mean_v"] - vs_, 6)
        run.summary.update(raw=raw, raw_means=v_means, value="median (the means and their differences are in raw_means)",
                           table=check["rows"], decision=decision,
                           psu_display_digits=[None if v is None else repr(v) for v in shown])
    else:
        fit = torquecalc.fit_ina240(points, nominal)
    run.summary.update(points=points, fit=fit)
    print(f"gain {fit['v_per_a']:.4f} V/A ({fit['gain_error'] * 100:+.1f} %), zero {fit['zero_v'] * 1e3:.1f} mV, "
          f"residual {fit['residual_a']} A")
    name = cfg.section("ina240")["cal"]
    cal_path, check_path = cfg.file(name), cfg.file(name.replace(".json", "_check.json"))
    body = {"date": run.summary["date"], "points": points, "fit": fit,
            "reference": run.summary.get("reference", "multimeter")}
    if shunt:
        body["table"] = run.summary["table"]
        body["psu_display_digits"] = run.summary["psu_display_digits"]
        if decision == "nominal":
            check_path.write_text(json.dumps({**body, "decision": "nominal"}, indent=1) + "\n")
            if cal_path.exists():  # an old calibration must not stay marked as the default
                old = json.loads(cal_path.read_text())
                old["use_by_default"] = False
                cal_path.write_text(json.dumps(old, indent=1) + "\n")
            print(f"within +-5 % of the nominal {nominal} V/A: the nominal gain is used. saved: {check_path}")
        else:
            cal_path.write_text(json.dumps({**body, "decision": "calibrated", "use_by_default": False}, indent=1) + "\n")
            print(f"{fit['gain_error'] * 100:+.1f} % from the nominal gain. Saved as a record only "
                  f"(use_by_default false): {cal_path}. find-peak / t1 keep the nominal gain; use --use-cal to "
                  "use it. Find out which of the three readings is off before trusting it (see ad2_check.py).")
        return
    if abs(fit["gain_error"]) >= 0.05:
        raise MotorError(f"gain differs from {nominal} V/A by 5 % or more: not saved; check the wiring and report")
    partial = len(targets) < 4
    path = check_path if partial else cal_path
    path.write_text(json.dumps(body, indent=1) + "\n")
    print(f"saved: {path}" + ("  (fewer than 4 points: a check only)" if partial else ""))


ODD_NAMES = {"ina240": "INA240 output (AD2 ch {out})", "shunt": "the shunt voltage (AD2 ch {sh})",
             "psu": "the supply's display"}


def report_odd_ones(rows, out_ch: int) -> list[dict]:
    """Per point with a supply display: if two of the three currents agree within +-3 % and one does not, say which."""
    found = []
    for r in rows:
        if not r["target_a"]:
            continue
        odd = torquecalc.odd_one_out(r["i_ina240_nominal_a"], r["i_shunt_a"], r["i_psu_a"])
        if odd:
            what = ODD_NAMES[odd["odd"]].format(out=out_ch, sh=SHUNT_CHANNEL)
            print(f"  ! at {r['target_a']:g} A, {what} is off: {odd['value_a']:.4f} A against "
                  f"{odd['others_a'][0]:.4f} / {odd['others_a'][1]:.4f} A from the other two ({odd['off_pct']:+.1f} %)")
            found.append({"target_a": r["target_a"], **odd})
    return found


def print_shunt_table(rows) -> None:
    def f(v, spec):
        return "-" if v is None else format(v, spec)
    print("  target A | INA240 (nominal) A | IN+/IN- V / r_shunt A | supply display A | INA240 vs shunt % | supply vs shunt %")
    for r in rows:
        print(f"  {r['target_a']:8g} | {r['i_ina240_nominal_a']:18.4f} | {r['i_shunt_a']:21.4f} | "
              f"{f(r['i_psu_a'], '.4f'):>16} | {f(r.get('diff_ina240_pct'), '+.2f'):>17} | "
              f"{f(r.get('diff_psu_pct'), '+.2f'):>17}")


# --- find-peak and T1 ------------------------------------------------------------------

def peak_file(cfg, phase: str):
    return cfg.work_dir / f"peak_{phase}.json"


def open_axis(cfg, link, diag, run) -> Axis:
    run.summary["status"] = bench.check_serial(diag, "r1")
    osc = GuardedLink(link, bench.motor_limit(cfg, shunt=True))
    run.summary["firmware"] = bench.connect(osc)
    return Axis(cfg, link, osc)


def rest(axis: Axis, hiz: bool) -> None:
    """KVAL back to the bench value, voltage mode."""
    try:
        if axis.mode == "current":
            axis.set_current(0.5)
        axis.set_kval(REST_KVAL)
        if hiz:
            axis.configure("voltage")
    except Exception as ex:  # report, the first error matters more
        print(f"WARNING: could not restore the settings: {ex!r}", file=sys.stderr)


def ch2_may_be_on_shunt(cfg) -> bool:
    """A shunt check of the INA240 (ch 2 on IN+ / IN-) ran after the last t1 that passed its
    wiring check."""
    last_cal = last_t1 = ""
    for path in sorted(runlog.results_dir(cfg).glob("*_torque_*/summary.json")):
        try:
            s = json.loads(path.read_text())
        except ValueError:
            continue
        name = path.parent.name
        if "_torque_cal" in name and "IN+ / IN-" in str(s.get("reference", "")):
            last_cal = name
        elif "_torque_t1" in name and s.get("wiring_ok"):
            last_t1 = name
    return last_cal > last_t1


def cmd_find_peak(cfg, args, run, op) -> None:
    confirm_motor(cfg, op, f"INA240 in series with phase {args.phase} (REF to GND), no load on the shaft?")
    with ad2_inputs() as ad2, bench.open_link(cfg) as link, bench.serial_diag(cfg) as diag:
        ina = Ina240(cfg, ad2, use_cal=args.use_cal)
        axis = open_axis(cfg, link, diag, run)
        axis.configure("voltage")  # HiZ
        setting = axis.set_current(0.5)
        ina.take_zero(setting["expected_a"], "find-peak")
        axis.energize()
        try:
            samples = []
            for _ in range(torquecalc.EL_CYCLE // 16):
                time.sleep(0.2)
                samples.append((axis.el_pos(), ina.current(0.2)["current_a"]))
                axis.move(16)
            run.summary.update(setting=setting, samples=samples, phase=args.phase, ina240=ina.record())
            found = torquecalc.find_peak(samples, setting["expected_a"], ina.noise_a)
            el, peak = found["el"], found["peak_a"]
            leg = torquecalc.pwm_leg(args.phase, el)
            run.summary.update(peak_el=el, peak_a=peak, peak=found, pwm_leg=leg)
            # EL_POS is the driver's electrical angle (it alone sets the phase currents), so the
            # result holds as long as the wiring direction and the microstep setting are the
            # same, also after a restart of the board.
            peak_file(cfg, args.phase).write_text(json.dumps(
                {"date": run.summary["date"], "el": el, "current_a": peak, "kval": setting["kval"],
                 "ratio": round(found["ratio"], 4), "pwm_leg": leg or "unknown"}) + "\n")
            print(f"phase {args.phase}: positive peak {peak:.3f} A ({found['ratio']:.0%} of the expected "
                  f"{setting['expected_a']:.2f} A) at EL_POS {el} (full step {el // 128}, microstep {el % 128}), "
                  f"PWM leg {leg or 'unknown'}. Valid while the wiring direction and the microstep setting "
                  "are unchanged.")
        finally:
            rest(axis, hiz=True)


def cmd_t1(cfg, args, run, op) -> None:
    path = peak_file(cfg, args.phase)
    if not path.exists():
        raise MotorError(f"run find-peak --phase {args.phase} first")
    el = int(json.loads(path.read_text())["el"])
    confirm_motor(cfg, op, f"INA240 in phase {args.phase} (REF = GND); AD2 ch{TERMINAL_CHANNEL}+ / ch{TERMINAL_CHANNEL}- "
                           f"across the motor's phase {args.phase} terminals (the winding only, not the INA240 shunt)"
                           + (", multimeter (DC V) across them too" if args.tester else "") + "?")
    if ch2_may_be_on_shunt(cfg):
        op.confirm(f"After the shunt check: did you MOVE ch{TERMINAL_CHANNEL}+ / ch{TERMINAL_CHANNEL}- from the "
                   f"INA240 IN+ / IN- pins to the two ends of the winding of phase {args.phase}?")
    cold = (op.number("cold winding resistance [ohm] (2-wire reading minus the shorted leads)", optional=True)
            if args.tester else None)
    with ad2_inputs() as ad2, bench.open_link(cfg) as link, bench.serial_diag(cfg) as diag:
        ina = Ina240(cfg, ad2, use_cal=args.use_cal)
        axis = open_axis(cfg, link, diag, run)
        limit = axis.osc.limit
        axis.configure("voltage")  # HiZ
        axis.set_kval(args.low)
        kvals = torquecalc.kval_points(args.low, limit.kval_for(limit.rated_a), args.points)
        ina.take_zero(limit.voltage_current(max(kvals)), "t1")
        axis.energize()
        results = []
        try:
            axis.goto_el(el)
            # Two quick points first: a wrong ch 2 wiring shows before the long waits.
            first_two = []
            for k in kvals[:2]:
                axis.set_kval(k)
                time.sleep(0.5)
                m = ina.current(T1_SECONDS, other=TERMINAL_CHANNEL)
                first_two.append((m["current_a"], m["other_v"]))
            run.summary["wiring_check"] = first_two
            torquecalc.check_terminal_wiring(first_two, float(cfg.section("motor")["r_phase"]), ina.r_shunt)
            run.summary["wiring_ok"] = True
            long_one = min(kvals, key=lambda k: abs(limit.voltage_current(k) - args.long_current))
            run.summary.update(el_target=el, kvals=kvals, long_point=long_one, r_cold_ohm=cold, results=results,
                               ina240=ina.record())
            for k in kvals:
                setting = axis.set_kval(k)
                start = time.monotonic()
                delays = [0.5] + [60.0] * (not args.quick) + [300.0] * (k == long_one and not args.quick)
                for delay in delays:
                    time.sleep(max(0.0, start + delay - time.monotonic()))
                    m = ina.current(T1_SECONDS, other=TERMINAL_CHANNEL)  # current and terminal V together
                    volts = m.pop("other_v")
                    tester = (op.number(f"KVAL {k} ({delay:g} s): multimeter terminal voltage [V]", optional=True)
                              if args.tester else None)
                    r = {"kval": k, "delay_s": delay, **setting, **m, "terminal_v": volts, "terminal_v_tester": tester,
                         "r_hot_ohm": torquecalc.resistance(volts, m["current_a"]), "el_pos": axis.el_pos()}
                    r["ratio"] = round(m["current_a"] / setting["expected_a"], 4)
                    results.append(r)
                    print(f"KVAL {k:3d} +{delay:5.1f} s: {m['current_a']:.3f} A (expected "
                          f"{setting['expected_a']:.3f}, ratio {r['ratio']:.3f}), ripple {m['ripple_a']:.3f} A, "
                          f"terminal {volts:.3f} V, R {r['r_hot_ohm'] if r['r_hot_ohm'] is not None else '-'} ohm")
                    row(cfg, run, "t1", mode="voltage", kval=k, expected_a=round(setting["expected_a"], 4),
                        el_pos=r["el_pos"], phase=args.phase, current_a=m["current_a"], ripple_a=m["ripple_a"],
                        method=ina.method, delay_s=delay, terminal_v=volts, r_cold_ohm=cold,
                        r_hot_ohm=r["r_hot_ohm"], ratio=r["ratio"],
                        note=None if tester is None else f"multimeter {tester} V")
                    run.save()
            first = [(r["kval"], r["current_a"]) for r in results if r["delay_s"] == 0.5]
            if len(first) >= 2:
                run.summary["linear"] = torquecalc.linear_deviation(first)
                print(f"fit: {run.summary['linear']}")
            first_r = [(r["kval"], r["r_hot_ohm"]) for r in results if r["delay_s"] == 0.5]
            run.summary["r_deviation"] = torquecalc.resistance_deviation(first_r, float(cfg.section("motor")["r_phase"]))
            print(f"R = terminal V / current: {run.summary['r_deviation']}")
            vi = [(r["current_a"], r["terminal_v"]) for r in results if r["delay_s"] == 0.5 and r["current_a"] > 0.05]
            if len(vi) >= 2:
                run.summary["terminal_line"] = torquecalc.terminal_line(vi)
                print(f"V = R I + offset: {run.summary['terminal_line']}")
            run.summary["registers"] = axis.registers(diag)
        finally:
            rest(axis, hiz=True)


def main(argv=None) -> int:
    ap = config.argument_parser(__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("cal")
    p.add_argument("--points", default="0,1.0")
    p.add_argument("--reference", choices=("multimeter", "shunt"), default="multimeter",
                   help="current reference: the multimeter in series (typed in), or the shunt voltage "
                        "read by the AD2 (ch2; needs the 0 A point)")
    p.add_argument("--psu-amps", default="", help="power supply current display per point, e.g. 0,1.02 "
                   "(asked at each point if not given)")
    use_cal = dict(action=argparse.BooleanOptionalAction, default=None,
                   help="use the gain of ina240_cal.json instead of the nominal 20 * r_shunt. Default: the "
                        "nominal gain (a cal result is never the default; a shunt other than 0.1 ohm needs this)")
    p = sub.add_parser("find-peak")
    p.add_argument("--phase", choices=("A", "B"), default="A")
    p.add_argument("--use-cal", **use_cal)
    p = sub.add_parser("t1")
    p.add_argument("--phase", choices=("A", "B"), default="A")
    p.add_argument("--use-cal", **use_cal)
    p.add_argument("--low", type=int, default=8)
    p.add_argument("--points", type=int, default=12)
    p.add_argument("--long-current", type=float, default=1.9, help="the point also measured after 5 min")
    p.add_argument("--quick", action="store_true", help="immediate values only")
    p.add_argument("--tester", action="store_true", help="also ask for the multimeter readings (cold R, terminal V)")
    args = ap.parse_args(argv)
    cfg = config.load(args.config)
    run = runlog.Run(cfg, f"torque_{args.command}")
    op = Operator(run.dir)
    command = {"cal": cmd_cal, "find-peak": cmd_find_peak, "t1": cmd_t1}[args.command]
    try:
        command(cfg, args, run, op)
    except (OperatorAbort, DiagError, MotorError, CurrentLimitError,
            torquecalc.CalibrationError, KeyboardInterrupt) as ex:
        run.summary["error"] = repr(ex)
        print(f"stopped: {ex}", file=sys.stderr)
        return 1
    finally:
        run.summary["answers"] = op.answers
        run.save()
    print(f"results: {run.dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
