# Copied from step-series-unified-firmware: tools/hil/hil/usb.py (commit 4fad084): Heartbeat,
# wait_heartbeat_lost, heartbeat_gaps, booted_causes, classify_gap, host_gaps,
# parse_fault_record (the judgement of `hil.py usb --no-ad2`).
# Changes after the copy:
# - added judge(): one outcome per unplug from the gaps, the fault record and the boot count
# - parse_fault_record() also reads the boot of the fault and the registers
"""/getVersion every 100 ms: gaps in the replies and /booted resetCause."""

from __future__ import annotations

import re
import threading
import time

import numpy as np

HEARTBEAT_S = 0.1
HEARTBEAT_GAP_S = 0.3
UNPLUG_WAIT_S = 120.0
BOOTED_WAIT_S = 10.0
WATCHDOG_STOP_MIN_S = 3.0
RESET_CAUSES = {0: "unknown", 1: "power-on", 2: "brown-out", 3: "external", 4: "watchdog", 5: "software",
                6: "CPU fault"}

# Outcomes of one unplug (log_usb.csv "result").
NONE = "none"
HARDFAULT = "hardfault"
BOD = "bod"
EXTERNAL = "external"
STOPPED = "stopped_no_booted"
OTHER = "other_reset"
EVENTS = (HARDFAULT, BOD, EXTERNAL, STOPPED, OTHER)


class Heartbeat:
    def __init__(self, link, period: float = HEARTBEAT_S):
        self.link, self.period = link, period
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="heartbeat", daemon=True)

    def start(self) -> "Heartbeat":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(2.0)

    def _run(self) -> None:
        nxt = time.monotonic()
        while not self._stop.is_set():
            try:
                self.link.send("/getVersion")
            except OSError:  # no route while the board restarts
                pass
            nxt += self.period
            self._stop.wait(max(0.0, nxt - time.monotonic()))


def wait_heartbeat_lost(link, since_ns: int, timeout: float, gap: float = HEARTBEAT_GAP_S) -> int | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        rx = [e.t_ns for e in link.entries("rx", since_ns) if e.address == "/version"]
        if rx and time.monotonic_ns() - rx[-1] >= gap * 1e9:
            return rx[-1]
        time.sleep(0.05)
    return None


def heartbeat_gaps(rx_s, gap: float = HEARTBEAT_GAP_S) -> list[tuple[float, float]]:
    t = np.sort(np.asarray(rx_s, float))
    if t.size < 2:
        return []
    d = np.diff(t)
    return [(float(t[i]), float(t[i + 1])) for i in np.flatnonzero(d >= gap)]


def booted_causes(rx: list) -> list[dict]:
    return [{"t_ns": e.t_ns, "id": e.args[0] if e.args else None,
             "resetCause": e.args[1] if len(e.args) > 1 else None} for e in rx if e.address == "/booted"]


def classify_gap(gap_s: float | None, booted: bool, reset_cause) -> str:
    if gap_s is None:
        return "no stop (no gap in the replies)"
    if not booted:
        return "replies stopped, no /booted"
    if reset_cause is None:
        return "restart, /booted without resetCause (main)"
    if reset_cause == 6:
        return "CPU fault reset (HardFault handler)"
    if reset_cause == 4:
        return ("stop, watchdog reset (HardFault or hang)" if gap_s >= WATCHDOG_STOP_MIN_S
                else "watchdog reset (short stop)")
    return f"{RESET_CAUSES.get(reset_cause, reset_cause)} reset"


def host_gaps(rx: list, t0_ns: int, t_end_s: float | None = None, gap: float = HEARTBEAT_GAP_S,
              booted_within: float = 3.0) -> list[dict]:
    s = lambda t_ns: (t_ns - t0_ns) / 1e9  # noqa: E731
    hb = np.sort(np.array([s(e.t_ns) for e in rx if e.address == "/version"]))
    boots = booted_causes(rx)
    spans = [(a, b, False) for a, b in heartbeat_gaps(hb, gap)]
    if t_end_s is not None and hb.size and t_end_s - hb[-1] >= gap:
        spans.append((float(hb[-1]), float(t_end_s), True))
    out = []
    for a, b, open_end in spans:
        bt = [x for x in boots if a < s(x["t_ns"]) <= b + booted_within]
        cause = bt[0]["resetCause"] if bt else None
        out.append({"last_reply_s": round(a, 3), "gap_s": round(b - a, 3), "open": open_end,
                    "booted_after_last_reply_s": round(s(bt[0]["t_ns"]) - a, 3) if bt else None,
                    "resetCause": cause, "kind": classify_gap(b - a, bool(bt), cause)
                    + (" (replies did not come back)" if open_end else "")})
    return out


def downtime(gap: dict | None) -> float | None:
    """The time to write in the log. After a reset the replies do not come back (the
    destination IP is lost), so an open gap only measures how long we watched: use the
    time to /booted, or nothing without it."""
    if gap is None:
        return None
    return gap["booted_after_last_reply_s"] if gap["open"] else gap["gap_s"]


FAULT_LINE = re.compile(r"HIL (hardfault|early warning): pc 0x([0-9A-Fa-f]+) lr 0x([0-9A-Fa-f]+) xpsr 0x([0-9A-Fa-f]+)")
RECORD_LINE = re.compile(r"HIL record: boot (\d+) flags 0x([0-9A-Fa-f]+)(?:.*recorded in boot (\d+))?")
REGISTER = re.compile(r"\b(r0|r1|r2|r3|r12)\s+0x([0-9A-Fa-f]+)")


def parse_fault_record(text: str | None) -> dict | None:
    if not text or text.startswith("error"):
        return None
    m = RECORD_LINE.search(text)
    if not m:
        return None
    out: dict = {"boot": int(m.group(1)), "flags": int(m.group(2), 16),
                 "boot_of_fault": int(m.group(3)) if m.group(3) else None}
    for kind, pc, lr, xpsr in FAULT_LINE.findall(text):
        out[kind.replace(" ", "_")] = {"pc": f"0x{pc}", "lr": f"0x{lr}", "xpsr": f"0x{xpsr}"}
    source = "hardfault" if "hardfault" in out else "early warning"
    lines = "\n".join(l for l in text.splitlines() if l.startswith(f"HIL {source}:"))
    out["registers"] = {name: f"0x{v}" for name, v in REGISTER.findall(lines)}
    return out


def judge(gaps: list[dict] | None, fault: dict | None, boot_before: int | None = None,
          reset_cause: int | None = None) -> str:
    """One outcome of one unplug.

    gaps: host_gaps() of the heartbeat, None when the network was not connected to the
    Mac ("record" conditions). fault: the record read after the plug-in. boot_before:
    the boot count before the unplug; reset_cause: resetCause of 'T' after the plug-in."""
    hardfault_recorded = bool(fault and fault.get("flags", 0) & 1)
    if gaps is not None:
        # A short pause that ends without /booted is the network, not the board.
        gaps = [g for g in gaps if g["booted_after_last_reply_s"] is not None or g["open"]
                or g["gap_s"] >= WATCHDOG_STOP_MIN_S]
        if not gaps:
            return HARDFAULT if hardfault_recorded else NONE
        g = max(gaps, key=lambda x: x["gap_s"])
        cause = g["resetCause"]
        if hardfault_recorded or cause == 6 or (cause == 4 and g["gap_s"] >= WATCHDOG_STOP_MIN_S):
            return HARDFAULT
        if g["booted_after_last_reply_s"] is None:
            return STOPPED
        return {2: BOD, 3: EXTERNAL}.get(cause, OTHER)
    if hardfault_recorded:
        return HARDFAULT
    if fault is None or boot_before is None:
        raise ValueError("a record condition needs the fault record and the boot count")
    if fault["boot"] == boot_before:
        return NONE
    if reset_cause == 6:
        return HARDFAULT
    return {1: BOD, 2: BOD, 3: EXTERNAL}.get(reset_cause, OTHER)
