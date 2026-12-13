#!/usr/bin/env python3
"""Which is it: the range gain or the common mode? Checks the AD2 channels step by step.

Step 1 (no current): ch 1 and ch 2 on the same DC point, both ranges (+-2.5 V and +-25 V):
  a battery (about 1.5 V), the battery through a divider (about 0.1 V), and 0 V.
  No bench supply, no R1, no motor is connected in this step.
Step 2 (about 1 A, the wiring of the current check): both inputs of one channel on the INA240
  IN-, +-2.5 V range; median, mean, maximum. Ch 2 first, then ch 1.

Result: work/r1_measurement/ad2_check.json; the channels and ranges to be careful with are
added to the summary.json of every later run. The AD2 outputs nothing.
"""

from __future__ import annotations

import json
import sys

import numpy as np

from r1bench import ad2check, config, runlog
from r1bench.ad2 import AD2
from r1bench.motorctl import MotorError
from r1bench.operator import Operator, OperatorAbort

POINTS = [
    ("battery", "a battery (about 1.5 V), nothing else on it"),
    ("divided", "the battery through a divider (e.g. 1.5 kohm from + and 100 ohm to -): measure across the 100 ohm, "
                "about 0.1 V"),
    ("zero", "0 V: ch + and ch - on the same point"),
]
SECONDS = 1.0
RATE = 100e3


def read(ad2: AD2, channels: tuple[int, ...]) -> dict:
    for _ in range(3):
        cap = ad2.record(SECONDS, analog_channels=channels, analog_rate=RATE)
        if cap.ok:
            return {ch: {"median_v": float(np.median(cap.analog[ch])), "mean_v": float(np.mean(cap.analog[ch])),
                         "max_v": float(np.max(cap.analog[ch])), "min_v": float(np.min(cap.analog[ch]))}
                    for ch in channels}
    raise MotorError(f"AD2 record problem: {cap.problems()}")


def step_gain(op: Operator) -> list[dict]:
    op.confirm("STEP 1 (no current): disconnect the bench supply, R1 and the motor. Only the AD2 and the DC source "
               "below are connected. AD2 ch 1+ and ch 2+ to the + point, ch 1- and ch 2- (and GND) to the - point. Ready?")
    points = []
    for name, how in POINTS:
        op.confirm(f"point '{name}': set up {how}. Connected to both channels?")
        tester = 0.0 if name == "zero" else op.number(f"new multimeter, DC V across the same two points [V] (all digits)")
        readings = {}
        for rng in ad2check.RANGES:
            with AD2(ranges={1: rng, 2: rng}) as ad2:
                for ch, r in read(ad2, (1, 2)).items():
                    readings[(ch, rng)] = r
        points.append({"name": name, "tester_v": tester, "readings": readings})
        for (ch, rng), r in readings.items():
            print(f"  ch {ch} {ad2check.range_label(rng)}: median {r['median_v'] * 1e3:.2f} mV, mean {r['mean_v'] * 1e3:.2f} mV")
    return points


def step_common(op: Operator, channel: int) -> dict:
    op.confirm(f"STEP 2 (about 1 A): same circuit as the current check, set about 1 A and wait a few seconds. "
               f"AD2 ch {channel}+ AND ch {channel}- both on the INA240 IN- pin (the other channel's inputs "
               "not on the board). Ready?")
    with AD2(ranges={1: 5.0, 2: 5.0}) as ad2:
        r = read(ad2, (channel,))[channel]
    print(f"  ch {channel} (+-2.5 V): median {r['median_v'] * 1e3:+.2f} mV, mean {r['mean_v'] * 1e3:+.2f} mV, "
          f"max {r['max_v'] * 1e3:+.2f} mV, min {r['min_v'] * 1e3:+.2f} mV")
    return r


def evaluate(points: list[dict], commons: dict[int, dict]) -> dict:
    rows = ad2check.gain_rows(points)
    verdicts = [ad2check.judge(ch, rows, commons.get(ch)) for ch in (1, 2)]
    return {"rows": rows, "common": commons, "verdicts": verdicts, "warnings": ad2check.warnings(rows, commons)}


def print_result(result: dict) -> None:
    print("\nchannel | range  | tester V | median mV | mean mV | ratio (offset removed)")
    for r in result["rows"]:
        ratio = f"{r['ratio_offset_removed']:.4f}" if "ratio_offset_removed" in r else f"offset {r['offset_v'] * 1e3:+.2f} mV"
        print(f"  ch {r['channel']}  | {r['range']:7s}| {r['tester_v']:8.4f} | {r['median_v'] * 1e3:9.2f} | "
              f"{r['mean_v'] * 1e3:7.2f} | {ratio}")
    for ch, c in sorted(result["common"].items()):
        print(f"  common mode ch {ch} (+-2.5 V, both on IN-, ~1 A): median {c['median_v'] * 1e3:+.2f} mV, "
              f"mean {c['mean_v'] * 1e3:+.2f} mV, max {c['max_v'] * 1e3:+.2f} mV")
    for v in result["verdicts"]:
        print(f"ch {v['channel']}: {v['text']}")
    for w in result["warnings"]:
        print(f"CAUTION: {w}")


def main(argv=None) -> int:
    ap = config.argument_parser(__doc__)
    ap.add_argument("--skip-gain", action="store_true", help="only step 2 (keeps the gain rows out)")
    args = ap.parse_args(argv)
    cfg = config.load(args.config)
    run = runlog.Run(cfg, "ad2_check")
    op = Operator(run.dir)
    try:
        points = [] if args.skip_gain else step_gain(op)
        commons = {ch: step_common(op, ch) for ch in (2, 1)}
        result = evaluate(points, commons)
        print_result(result)
        body = {"date": run.summary["date"], "run_id": run.id, **result}
        runlog.ad2_check_path(cfg).write_text(json.dumps(body, indent=1, default=str) + "\n")
        run.summary.update(result=result)
        print(f"saved: {runlog.ad2_check_path(cfg)}")
    except (OperatorAbort, MotorError, KeyboardInterrupt) as ex:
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
