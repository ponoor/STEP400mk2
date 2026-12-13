#!/usr/bin/env python3
"""S4: actual duty and mean voltage of the switching output of phase A (OUT1A or OUT2A) with the phase current (T1-4), or the
motor supply at standstill and while turning slowly (T2). AD2 inputs only."""

from __future__ import annotations

import json
import sys
import threading
import time

import numpy as np

from r1bench import bench, config, runlog, scope, torquecalc
from r1bench.ad2 import AD2
from r1bench.current import CurrentLimitError, GuardedLink
from r1bench.motorctl import REST_KVAL, Axis, Ina240, MotorError, confirm_motor
from r1bench.operator import Operator, OperatorAbort
from r1bench.serialdiag import DiagError


def measure_leg(ad2, ina, divider: float, vs: float) -> tuple[dict, dict]:
    stats, amps, raw_means = [], [], []
    last = {}
    for _ in range(20):
        rate, data, ok = ad2.acquire((ina.channel, 2), 10e6, timeout=2.0)
        if not ok:
            raise MotorError("AD2: no acquisition")
        v = data[2] * divider
        stats.append(scope.pwm_stats(v, rate, vs / 2))  # mean_v: spikes taken out
        raw_means.append(float(v.mean()))
        amps.append(torquecalc.amps(data[ina.channel], ina.cal))
        last = {"rate": rate, "out": v, "current": amps[-1]}
    freqs = [s["frequency_hz"] for s in stats if s["frequency_hz"]]
    current = scope.level_stats(np.concatenate(amps))
    return {"duty": float(np.mean([s["duty"] for s in stats])),
            "mean_v": float(np.mean([s["mean_v"] for s in stats])),
            "raw_mean_v": float(np.mean(raw_means)),
            "frequency_hz": float(np.mean(freqs)) if freqs else None,
            "current_a": current["median"], "current_mean_a": current["mean"],
            "mean_minus_median_a": current["mean_minus_median"], "ripple_a": current["p99"] - current["p1"]}, last


def plot(path, wave: dict, leg: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    n = int(200e-6 * wave["rate"])
    t = np.arange(n) / wave["rate"] * 1e6
    fig, (a, b) = plt.subplots(2, 1, sharex=True, figsize=(10, 6))
    a.plot(t, wave["out"][:n], lw=0.7)
    a.set_ylabel(f"{leg} [V]")
    b.plot(t, wave["current"][:n], lw=0.7)
    b.set_ylabel("phase current [A]")
    b.set_xlabel("time [us]")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def main(argv=None) -> int:
    ap = config.argument_parser(__doc__)
    ap.add_argument("--ch2", choices=("out1a", "out2a", "vs"), required=True, help="what AD2 ch 2 is connected to")
    ap.add_argument("--kval", type=int, default=16)
    ap.add_argument("--supply", type=float, help="motor supply now, if not [supply] voltage (e.g. 12)")
    ap.add_argument("--speed", type=float, default=30.0, help="vs: /run speed in full steps/s")
    args = ap.parse_args(argv)
    cfg = config.load(args.config)
    vs = args.supply or cfg.supply_v
    if max(vs, cfg.supply_v) > 24.0:
        ap.error("the scope measurement of OUT1A / OUT2A / VS is for supplies up to 24 V")
    run = runlog.Run(cfg, f"pwm_{args.ch2}")
    op = Operator(run.dir)
    divider = float(cfg.section("ad2").get("out_divider", 1.0))
    on_leg = args.ch2 != "vs"
    el, hint = None, ""
    if on_leg:
        peak = cfg.work_dir / "peak_A.json"
        if peak.exists():
            el = int(json.loads(peak.read_text())["el"])
        leg = None if el is None else torquecalc.pwm_leg("A", el)
        hint = (f" At EL_POS {el} the switching output is {leg}." if leg else
                " Probe whichever of phase A's OUT1A / OUT2A is switching.")
    try:
        confirm_motor(cfg, op, f"The supply is {vs:g} V now, AD2 ch1 = INA240 (phase A), ch2 = {args.ch2.upper()} "
                      "(1- / 2- = GND), and nothing on the shaft?" + hint)
        with AD2(ranges={1: 50.0, 2: 50.0}) as ad2, bench.open_link(cfg) as link, bench.serial_diag(cfg) as diag:
            ina = Ina240(cfg, ad2)
            run.summary["status"] = bench.check_serial(diag, "r1")
            limit = bench.motor_limit(cfg, shunt=True)
            if vs > limit.vs:
                raise MotorError("--supply is above [supply] voltage: change the config first")
            osc = GuardedLink(link, limit)
            run.summary["firmware"] = bench.connect(osc)
            axis = Axis(cfg, link, osc)
            axis.configure("voltage")  # HiZ
            setting = axis.set_kval(args.kval)
            if on_leg:
                ina.take_zero(setting["expected_a"], "pwm_duty")
            axis.energize()
            try:
                if on_leg:
                    if el is not None:
                        axis.goto_el(el)
                    time.sleep(0.5)
                    result, wave = measure_leg(ad2, ina, divider, vs)
                    result["expected_duty"] = args.kval / 256
                    result["phase_v_expected"] = vs * args.kval / 256
                    result["output"] = args.ch2.upper()
                    plot(run.dir / f"{args.ch2}.png", wave, args.ch2.upper())
                    if torquecalc.stuck_leg(result["duty"], result["mean_v"], vs):
                        run.summary.update(setting=setting, result=result)
                        other = "OUT2A" if args.ch2 == "out1a" else "OUT1A"
                        raise MotorError(f"{args.ch2.upper()} does not switch (duty {result['duty']:.3f}, "
                                         f"{result['mean_v']:.3f} V): this is not the PWM leg, move ch 2 to "
                                         f"{other} and run with --ch2 {other.lower()}")
                    if result["frequency_hz"] is None:
                        print(f"WARNING: no PWM seen on {args.ch2.upper()}: check the position and the probe")
                    runlog.log_torque(cfg, {
                        "run_id": run.id, "date": run.summary["date"], "firmware": run.summary["firmware"],
                        "supply": f"{vs:g} V", "test": "t1-4", "mode": "voltage", "kval": args.kval,
                        "expected_a": round(setting["expected_a"], 4), "phase": "A",
                        "current_a": round(result["current_a"], 4), "ripple_a": round(result["ripple_a"], 4),
                        "note": f"{args.ch2.upper()}: duty {result['duty']:.4f}, {result['mean_v']:.3f} V, "
                                f"{result['frequency_hz']} Hz"})
                else:
                    rec = ad2.start_recording(8.0, analog_channels=(2,), analog_rate=200e3)
                    start = threading.Timer(2.0, axis.osc.send, ["/run", axis.axis, float(args.speed)])
                    start.start()
                    time.sleep(6.0)
                    axis.osc.send("/run", axis.axis, 0.0)
                    cap = rec.wait()
                    v = cap.analog[2] * divider
                    r = int(cap.analog_rate)
                    result = {"problems": cap.problems(), "standstill_min_v": float(v[:2 * r].min()),
                              "accel_min_v": float(v[2 * r:3 * r].min()), "run_min_v": float(v[3 * r:6 * r].min()),
                              "mean_v": scope.pwm_mean(v, r)["mean_v"],
                              "raw_mean_v": float(v.mean())}
                    np.savez_compressed(run.dir / "capture.npz", rate=cap.analog_rate, vs=v.astype(np.float32))
                    result["supply_cc"] = op.ask("did the supply show CC (current limit)? (y / n and what you saw)")
                    runlog.log_torque(cfg, {
                        "run_id": run.id, "date": run.summary["date"], "firmware": run.summary["firmware"],
                        "supply": f"{vs:g} V", "vs_measured_v": round(result["mean_v"], 3), "test": "t2",
                        "mode": "voltage", "kval": args.kval,
                        "note": f"min standstill {result['standstill_min_v']:.2f} / accel "
                                f"{result['accel_min_v']:.2f} / run {result['run_min_v']:.2f} V; "
                                f"CC: {result['supply_cc']}"})
                run.summary.update(setting=setting, result=result, ina240=ina.record(),
                                   registers=axis.registers(diag))
                print(result)
            finally:
                axis.set_kval(REST_KVAL)
                axis.configure("voltage")  # HiZ
    except (OperatorAbort, DiagError, MotorError, CurrentLimitError, KeyboardInterrupt) as ex:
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
