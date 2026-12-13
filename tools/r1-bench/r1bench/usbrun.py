"""One unplug of the board's USB cable (plan 3.1, 3.2), shared by usb_matrix.py and
usb_scope.py. The unplug and the plug-in are detected from the board's serial port."""

from __future__ import annotations

import sys
import time
from pathlib import Path

from . import bench, faultinfo, runlog
from .config import Config
from .current import GuardedLink
from .heartbeat import (BOOTED_WAIT_S, UNPLUG_WAIT_S, Heartbeat, downtime, host_gaps, judge,
                        parse_fault_record, wait_heartbeat_lost)
from .operator import Operator, OperatorAbort
from .serialdiag import list_ports


AXES = (1, 2, 3, 4)


def hiz_states(link) -> dict[int, int]:
    """/getHiZ of every axis (1 = high impedance)."""
    return {a: int(link.request("/getHiZ", a, reply="/HiZ", predicate=lambda args, a=a: int(args[0]) == a).args[1])
            for a in AXES}


def ensure_hiz(link) -> dict[int, int]:
    """No motor and no brake in the USB tests: all axes stay in HiZ (REPORT_usb_unplug P1
    shows the fault in this state). Sends /hardHiZ to all axes and reads the state back."""
    link.send("/hardHiZ", 255)
    time.sleep(0.3)
    return hiz_states(link)


def check_hiz(link, out: dict, key: str) -> None:
    """Records the HiZ states in out[key]; raises if an axis is not in HiZ."""
    states = ensure_hiz(link)
    out[key] = states
    if not all(states.values()):
        raise OperatorAbort(f"not all axes are in HiZ ({key}: {states}): switch the 24 V off and check the board")


def deactivate(cfg: Config, link, out: dict | None = None) -> None:
    """End of a run: confirm that all axes are in HiZ (replaces the old /activate 0)."""
    try:
        link.set_dest_ip()  # the board may have restarted
        check_hiz(GuardedLink(link, bench.usb_limit(cfg)), out if out is not None else {}, "hiz_end")
    except Exception as ex:  # the run's own error matters more; the operator is told
        print(f"WARNING: could not confirm HiZ at the end: {ex!r}", file=sys.stderr)


def wait_port(port: str, present: bool, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if (port in list_ports(pattern=port)) == present:
            return True
        time.sleep(0.05)
    return False


def prepare(cfg: Config, op: Operator, link, condition: dict, out: dict) -> str:
    """Board check, fault record cleared, all axes in HiZ. Returns the serial port, closed."""
    diag = bench.serial_diag(cfg).open()
    try:
        out["status"] = bench.check_serial(diag, condition.get("board", "r1"))
        osc = GuardedLink(link, bench.usb_limit(cfg))
        out["firmware"] = bench.connect(osc)
        t = time.monotonic_ns()
        osc.send("/reportError", 1)
        check_hiz(osc, out, "hiz_start")
        out["setup_errors"] = bench.command_errors(link, t)
        if condition.get("fault_record", True):
            diag.fault_record()  # prints and clears: nothing older is left
            after = parse_fault_record(diag.fault_record())
            if after is None:
                raise OperatorAbort("no answer to 'H': not a HIL_PROBE firmware?")
            out["boot_before"] = after["boot"]
        return diag.port
    finally:
        diag.close()
        time.sleep(1.0)


def read_after(cfg: Config, port: str, condition: dict, out: dict) -> None:
    diag = bench.serial_diag(cfg)
    diag.port = port
    try:
        diag.reconnect(30.0)
        if condition.get("fault_record", True):
            out["fault_record"] = diag.fault_record()
            out["fault"] = parse_fault_record(out["fault_record"])
        out["status_after"] = diag.status_json()
    finally:
        diag.close()


def unplug_once(cfg: Config, op: Operator, link, port: str, condition: dict, out: dict,
                heartbeat: bool) -> None:
    """Requests the unplug and waits for its effect. Fills out["gaps"] with a heartbeat."""
    by_port = condition.get("unplug_detect", "port") == "port"
    t0 = time.monotonic_ns()
    hb = Heartbeat(link).start() if heartbeat else None
    try:
        time.sleep(1.0)
        t_ask = time.monotonic_ns()
        action = condition.get("action", "unplug the board's USB cable (leave the AD2 USB connected)")
        if by_port:
            op.notify(action)
            if not wait_port(port, False, UNPLUG_WAIT_S):
                raise OperatorAbort("the board's serial port did not go away: no unplug")
        else:
            op.ask(f"{action}; press Enter when done")
        if heartbeat:
            t_lost = wait_heartbeat_lost(link, t_ask, 2.0)
            if t_lost is not None:
                link.wait_for("/booted", BOOTED_WAIT_S, t_lost)
            time.sleep(3.0)
    finally:
        if hb:
            hb.stop()
    if heartbeat:
        out["gaps"] = host_gaps(link.entries("rx", t0), t0, (time.monotonic_ns() - t0) / 1e9)
    else:
        time.sleep(float(condition.get("settle_s", 10.0)))
    if by_port:
        op.notify(condition.get("replug", "plug the USB cable back in"))
        if not wait_port(port, True, UNPLUG_WAIT_S):
            raise OperatorAbort("the serial port did not come back")
    else:
        op.ask(condition.get("replug", "put it back") + "; press Enter when done")


def finish(cfg: Config, run, condition: dict, out: dict, columns: dict) -> str:
    """Judges, writes summary.json and appends the log_usb.csv row."""
    heartbeat = "gaps" in out
    result = judge(out.get("gaps"), out.get("fault"), out.get("boot_before"),
                   out.get("status_after", {}).get("resetCause"))
    elf = condition.get("elf") or cfg.raw.get("firmware", {}).get("elf")
    where, bits = faultinfo.describe(out.get("fault"), cfg.file(elf) if elf else None)
    gap = max(out["gaps"], key=lambda g: g["gap_s"]) if heartbeat and out["gaps"] else None
    out["result"] = result
    run.summary.update(out)
    run.save()
    record = condition.get("record", {})
    row = {"run_id": run.id, "date": run.summary["date"], "board": condition.get("board", "r1"),
           "firmware": out.get("firmware"), "supply": f"{cfg.supply_v:g} V",
           "condition": condition["id"], "result": result,
           "gap_s": downtime(gap),
           "reset_cause": gap["resetCause"] if gap else out.get("status_after", {}).get("resetCause"),
           "fault_location": where, "flipped_bits": bits,
           **{k: record[k] for k in ("ethernet", "cable", "usb", "mac_power", "instruments") if k in record},
           **columns}
    runlog.log_usb(cfg, row)
    return result


def save_osc_log(link, path: Path) -> None:
    link.save_log(path / "osc_log.jsonl")
