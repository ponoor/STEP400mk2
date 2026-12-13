#!/usr/bin/env python3
"""S1: waveforms of two measuring points while the board's USB cable is unplugged
(plan 3.3). Slow: 1 MS/s record of both channels and P0 / J7 for 10 s. Fast: one
buffer at 50-100 MS/s with a trigger. The AD2 is used as inputs only."""

from __future__ import annotations

import sys
import threading
import time

import numpy as np

from r1bench import analyze, bench, config, heartbeat, scope, usbrun
from r1bench.ad2 import AD2
from r1bench.operator import Operator, OperatorAbort
from r1bench.runlog import Run
from r1bench.serialdiag import DiagError

CHANNELS = (1, 2)


def plot(path, title, points, data, rate, t_ref, span=None, digital=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(len(data) + (1 if digital else 0), 1, sharex=True, figsize=(11, 7))
    axes = np.atleast_1d(axes)
    for ax, (ch, v) in zip(axes, data.items()):
        if span:
            i = slice(max(0, int((t_ref - span) * rate)), int((t_ref + span) * rate))
            ax.plot((np.arange(v.size)[i] / rate - t_ref) * 1e3, v[i], lw=0.6)
        else:
            t, lo, hi = scope.envelope(v, rate)
            ax.fill_between((t - t_ref) * 1e3, lo, hi, step="post", lw=0.5)
        name, p = points[ch]
        ax.set_ylabel(f"{name} [V]")
        ax.set_title(f"ch{ch} {name}: + {p['plus']} / - {p['minus']}", fontsize=9)
        ax.grid(True, alpha=0.3)
    if digital:
        ax = axes[-1]
        for k, (name, e) in enumerate(digital.items()):
            t = np.concatenate(([0.0], e.all, [e.duration]))
            level = (e.initial + np.arange(t.size)) % 2
            if span:
                keep = (t >= t_ref - span - 0.001) & (t <= t_ref + span + 0.001)
                t, level = t[keep], level[keep]
            elif t.size > 4000:  # too many edges to draw: low / high per time bin
                x, lo, hi = scope.digital_envelope(e.all, e.initial, e.duration)
                ax.fill_between((x - t_ref) * 1e3, lo * 0.8 + k, hi * 0.8 + k, step="post", lw=0.7)
                continue
            ax.step((t - t_ref) * 1e3, level * 0.8 + k, where="post", lw=0.7, label=name)
        ax.set_yticks(range(len(digital)), list(digital))
    if span:
        axes[-1].set_xlim(-span * 1e3, span * 1e3)
    axes[-1].set_xlabel("time [ms] from " + ("the MCU stop / trigger" if t_ref else "the start"))
    fig.suptitle(title, fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def log_columns(points, values) -> dict:
    out = {"points": "+".join(name for name, _ in points.values()), "instruments": "AD2"}
    ground = []
    for ch, (name, _) in points.items():
        v = values[ch]
        if name == "A":
            out.update(v33_min_v=v["min_v"], v33_low_us=v["outside_us"])
        if name in "DEF":
            ground.append(f"{name}: {max(abs(v['min_v']), abs(v['max_v'])):.3f}")
    if ground:
        out["gnd_diff_max_v"] = ", ".join(ground)
    return out


def main(argv=None) -> int:
    ap = config.argument_parser(__doc__)
    ap.add_argument("--pair", required=True, help="two points of [points], ch1,ch2 (e.g. A,D)")
    ap.add_argument("--mode", choices=("slow", "fast"), default="slow")
    ap.add_argument("--seconds", type=float, default=10.0, help="slow: record length")
    ap.add_argument("--ask-at", type=float, default=3.0, help="slow: time of the unplug request")
    ap.add_argument("--rate", type=float, default=None, help="samples/s (slow 1e6, fast 1e8)")
    ap.add_argument("--trigger-ch", type=int, choices=CHANNELS, default=1)
    ap.add_argument("--level", type=float, help="fast: trigger level in V")
    ap.add_argument("--slope", choices=("fall", "rise", "either", "window"), default="fall")
    ap.add_argument("--window", type=float, default=0.3, help="slope window: half width in V around --level")
    ap.add_argument("--condition", default="U0", help="condition id written to the record")
    ap.add_argument("--no-unplug", action="store_true", help="wiring check: record only, nothing logged")
    args = ap.parse_args(argv)
    cfg = config.load(args.config)
    names = args.pair.split(",")
    if len(names) != 2 or any(n not in cfg.section("points") for n in names):
        ap.error("--pair needs two names of [points]")
    if args.mode == "fast" and args.level is None:
        ap.error("--mode fast needs --level")
    points = {ch: (n, cfg.section("points")[n]) for ch, n in zip(CHANNELS, names)}
    a = cfg.section("ad2")
    dios = {"P0": int(a["dio_p0"])}  # the brake outputs (J7) are not recorded
    run = Run(cfg, f"scope_{'_'.join(names)}_{args.mode}")
    op = Operator(run.dir)
    condition = {"id": args.condition, "fault_record": True, "record": {"ethernet": "Mac en9", "cable": "UTP",
                 "usb": "direct"}}
    out: dict = {"condition": condition, "mode": args.mode,
                 "points": {ch: {"name": n, **p} for ch, (n, p) in points.items()}}
    title = f"{run.id}  {args.condition}"
    ranges = {ch: float(p["range"]) for ch, (_, p) in points.items()}
    try:
        op.confirm("check the AD2 wiring (one GND wire, to J8-1, silk GND). "
                   + " / ".join(f"ch{ch}: + {p['plus']}, - {p['minus']}" for ch, (_, p) in points.items())
                   + f" / DIO {dios['P0']} = J8-5, silk D38")
        ad2 = AD2(ranges=ranges, configuration=1)  # 16k Scope buffer: no loss at 1 MS/s
        with ad2, bench.open_link(cfg) as link:
            try:
                port = usbrun.prepare(cfg, op, link, condition, out)
                t0 = time.monotonic_ns()
                hb = heartbeat.Heartbeat(link).start()
                try:
                    if args.mode == "slow":
                        rate = args.rate or 1e6
                        rec = ad2.start_recording(args.seconds, digital_rate=1e6,
                                                  sensible_mask=sum(1 << d for d in dios.values()),
                                                  analog_channels=CHANNELS, analog_rate=rate)
                        if not args.no_unplug:
                            timer = threading.Timer(args.ask_at, op.notify, ["unplug the USB cable NOW"])
                            timer.start()
                        cap = rec.wait()
                        rate, data, triggered = cap.analog_rate, cap.analog, True
                        out["capture_problems"] = cap.problems()
                        cap.save(run.dir / "capture.npz")
                    else:
                        rate, data, triggered = ad2.acquire(
                            CHANNELS, args.rate or 1e8, trigger_channel=args.trigger_ch, level=args.level,
                            slope=args.slope, window=args.window, timeout=60.0,
                            on_armed=None if args.no_unplug else lambda: op.notify("unplug the USB cable NOW"))
                        cap = None
                        if triggered:
                            np.savez_compressed(run.dir / "capture.npz", rate=rate,
                                                **{f"scope{c}": v.astype(np.float32) for c, v in data.items()})
                    if not args.no_unplug:
                        if not usbrun.wait_port(port, False, 60.0):
                            raise OperatorAbort("the board's serial port did not go away: no unplug")
                        time.sleep(12.0)  # watchdog period and boot
                finally:
                    hb.stop()
                out["gaps"] = heartbeat.host_gaps(link.entries("rx", t0), t0, (time.monotonic_ns() - t0) / 1e9)
                if not args.no_unplug:
                    op.notify("plug the USB cable back in")
                    if not usbrun.wait_port(port, True, heartbeat.UNPLUG_WAIT_S):
                        raise OperatorAbort("the serial port did not come back")
                    usbrun.read_after(cfg, port, condition, out)
                usbrun.save_osc_log(link, run.dir)
            finally:
                usbrun.deactivate(cfg, link, out)

        values, t_ref, digital = {}, 0.0, None
        out.update(rate=rate, triggered=triggered)
        if triggered:
            baseline = args.ask_at if args.mode == "slow" else 0.3 * len(data[1]) / rate
            for ch, v in data.items():
                values[ch] = scope.excursions(v, rate, *points[ch][1]["threshold"], baseline_s=baseline)
        if cap is not None and cap.digital is not None:
            digital = {n: analyze.bit_edges(cap.digital, d) for n, d in dios.items()}
            stop = scope.mcu_stop(digital["P0"].all, cap.digital.duration)
            out["mcu_stop_s"] = stop
            out["p0_edges"] = int(digital["P0"].all.size)
            if stop is not None:
                t_ref = stop
                for v in values.values():
                    v["min_from_stop_ms"] = round((v["min_at_s"] - stop) * 1e3, 3)
                    if v["first_outside_s"] is not None:
                        v["first_outside_from_stop_ms"] = round((v["first_outside_s"] - stop) * 1e3, 3)
        elif args.mode == "fast" and triggered:
            t_ref = 0.5 * len(data[1]) / rate
        out["values"] = values
        if triggered:
            plot(run.dir / "overview.png", title, points, data, rate, t_ref, digital=digital)
            if args.mode == "slow":
                if not t_ref:
                    t_ref = values[1]["min_at_s"]
                plot(run.dir / "zoom.png", title + "  +-5 ms", points, data, rate, t_ref, span=0.005,
                     digital=digital)
        out["answers"] = op.answers
        if args.no_unplug:
            out["result"] = "wiring check (no unplug)"
            run.summary.update(out)
            run.save()
        else:
            usbrun.finish(cfg, run, condition, out, log_columns(points, values) if values else
                          {"points": "+".join(names), "instruments": "AD2", "note": "no trigger"})
    except (OperatorAbort, DiagError, KeyboardInterrupt) as ex:
        run.summary.update(out, error=repr(ex))
        run.save()
        print(f"stopped: {ex!r}", file=sys.stderr)
        return 1
    for ch, v in values.items():
        print(f"ch{ch} {points[ch][0]}: {v}")
    print(f"result: {out['result']}; MCU stop {out.get('mcu_stop_s')}; problems {out.get('capture_problems')}")
    print(f"results: {run.dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
