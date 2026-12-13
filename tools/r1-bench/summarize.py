#!/usr/bin/env python3
"""S5: tables and graphs from log_usb.csv, log_torque.csv and log_speed.csv, as Markdown."""

from __future__ import annotations

import sys

from r1bench import config, runlog, speedcalc, summaries


def plots(out, torque_rows, speed_rows) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    made = []
    t1 = [r for r in torque_rows if r.get("test") == "t1" and r.get("delay_s") == "0.5"]
    if t1:
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.plot([float(r["kval"]) for r in t1], [float(r["current_a"]) for r in t1], "o", label="measured")
        ax.plot([float(r["kval"]) for r in t1], [float(r["expected_a"]) for r in t1], "+", label="expected")
        ax.set_xlabel("KVAL")
        ax.set_ylabel("phase current [A]")
        ax.legend()
        ax.grid(True, alpha=0.3)
        fig.savefig(out / "t1_current.png", dpi=130)
        plt.close(fig)
        made.append("t1_current.png")
    turning = [p for p in summaries.speed_latest(speed_rows) if p["speed"] > 0]
    if turning:
        speedcalc.plot_speed(out / "t3_speed.png", turning, "newest run of each condition and current")
        made.append("t3_speed.png")
    return made


def main(argv=None) -> int:
    args = config.argument_parser(__doc__).parse_args(argv)
    cfg = config.load(args.config)
    out = runlog.results_dir(cfg)
    usb = runlog.read_rows(out / "log_usb.csv")
    torque = runlog.read_rows(out / "log_torque.csv")
    speed = runlog.read_rows(out / "log_speed.csv")
    text = "\n".join([summaries.usb_markdown(usb) if usb else "no USB rows\n",
                      summaries.torque_markdown(torque), summaries.speed_markdown(speed)])
    out.mkdir(parents=True, exist_ok=True)
    text += "".join(f"\n![{n}]({n})\n" for n in plots(out, torque, speed))
    (out / "summary.md").write_text(text)
    print(text)
    print(f"written: {out / 'summary.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
