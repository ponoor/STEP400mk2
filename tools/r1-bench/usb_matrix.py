#!/usr/bin/env python3
"""S2: the unplug conditions of the plan (3.1, 3.2, 3.4 X4), one after another.

Resumes from log_usb.csv: only the runs still missing are done."""

from __future__ import annotations

import sys
from pathlib import Path

from r1bench import bench, conditions, config, runlog, summaries, usbrun
from r1bench.operator import Operator, OperatorAbort
from r1bench.serialdiag import DiagError

BENCH = Path(__file__).resolve().parent


def run_manual(cfg, op, run, condition) -> None:
    values = {v: op.ask(v) for v in condition["values"]}
    run.summary.update(condition=condition, values=values, answers=op.answers)
    run.save()
    runlog.log_usb(cfg, {"run_id": run.id, "date": run.summary["date"], "condition": condition["id"],
                         "board": condition.get("board", "r1"), "supply": f"{cfg.supply_v:g} V",
                         "result": "manual", "note": "; ".join(f"{k}: {v}" for k, v in values.items())})


def run_unplug(cfg, run, condition, state: dict) -> str:
    op = Operator(run.dir)
    heartbeat = condition["judge"] == "osc"
    out: dict = {"condition": condition}
    with bench.open_link(cfg) as link:
        try:
            # A "record" condition needs the network on the Mac only for the setup, and the
            # setup survives unless the board was reset.
            if heartbeat or not state.get("prepared"):
                if not heartbeat:
                    op.ask("for the setup, connect the LAN to the Mac's switch (en9), then press Enter")
                port = usbrun.prepare(cfg, op, link, condition, out)
                state.update(port=port, firmware=out["firmware"])
            else:
                port, out["firmware"] = state["port"], state["firmware"]
                diag = bench.serial_diag(cfg)
                diag.port = port
                with diag:
                    diag.fault_record()
                    out["boot_before"] = state["boot"]
            if not heartbeat:
                op.ask(condition.get("move", "change the LAN connection") + "; press Enter when done")
            usbrun.unplug_once(cfg, op, link, port, condition, out, heartbeat)
            usbrun.read_after(cfg, port, condition, out)
            usbrun.save_osc_log(link, run.dir)
        finally:
            if heartbeat:  # without the LAN on the Mac the state cannot be read
                usbrun.deactivate(cfg, link, out)
    out["answers"] = op.answers
    result = usbrun.finish(cfg, run, condition, out, {})
    # Keep the setup for the next run only if the board did not restart.
    state["prepared"] = not heartbeat and result == "none"
    state["boot"] = (out.get("fault") or {}).get("boot")
    return result


def main(argv=None) -> int:
    ap = config.argument_parser(__doc__)
    ap.add_argument("--conditions", default=str(BENCH / "conditions.example.toml"))
    ap.add_argument("--only", help="comma separated condition ids (default: all)")
    ap.add_argument("--once", action="store_true", help="one run of each selected condition")
    ap.add_argument("--list", action="store_true", help="show the runs left and exit")
    args = ap.parse_args(argv)
    cfg = config.load(args.config)
    _, conds = conditions.load(Path(args.conditions))
    if args.only:
        wanted = args.only.split(",")
        missing = set(wanted) - {c["id"] for c in conds}
        if missing:
            ap.error(f"unknown condition: {', '.join(sorted(missing))}")
        conds = [c for c in conds if c["id"] in wanted]
    log = runlog.results_dir(cfg) / "log_usb.csv"

    def left(c):
        return conditions.remaining(c, conditions.results_of(runlog.read_rows(log), c["id"]))

    if args.list:
        for c in conds:
            print(f"{c['id']:5} left {left(c)}  {c.get('title', '')}")
        return 0
    try:
        for c in conds:
            n = 1 if args.once else left(c)
            if not n:
                continue
            print(f"\n=== {c['id']}: {c.get('title', '')} ===", flush=True)
            if c.get("expect"):
                print(f"expected: {c['expect']}")
            state: dict = {}
            first = runlog.Run(cfg, f"u_{c['id']}_setup")
            Operator(first.dir).confirm(c["setup"] + "\nready?")
            first.summary["condition"] = c
            first.save()
            count = 0
            while count < n:
                run = runlog.Run(cfg, f"u_{c['id']}")
                if c["judge"] == "manual":
                    run_manual(cfg, Operator(run.dir), run, c)
                else:
                    print(f"{c['id']} run: {count + 1} of {n}")
                    print(f"result: {run_unplug(cfg, run, c, state)}   ({run.dir})", flush=True)
                count += 1
                if count == n and not args.once:
                    n += left(c)  # "nothing in the first 5: 5 more"
    except (OperatorAbort, DiagError, KeyboardInterrupt) as ex:
        print(f"stopped: {ex!r}. Finished runs are in {log}; run again to continue.", file=sys.stderr)
        return 1
    finally:
        if log.exists():
            text = summaries.usb_markdown(runlog.read_rows(log))
            (runlog.results_dir(cfg) / "summary_usb.md").write_text(text)
            print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
