# Copied from step-series-unified-firmware: tools/hil/hil/diag.py (commit 8d5b298).
# Changes after the copy:
# - only the read-only commands s, c, T and the fault record H can be sent
# - find_port() skips the configured other ports
# - added firmware_name() and boot_info() parsing
"""USB serial diagnosis commands of the firmware (src/diagnosis.cpp):
s (status), c (config), T (status as JSON, has resetCause) and, in HIL_PROBE builds,
H (fault record: prints and clears it)."""

from __future__ import annotations

import glob
import json
import re
import termios
import time

import serial

ALLOWED = "scTH"
SERIAL_ERRORS = (serial.SerialException, OSError, termios.error)


class DiagError(Exception):
    pass


def list_ports(exclude: tuple[str, ...] = (), pattern: str = "/dev/cu.usbmodem*") -> list[str]:
    return sorted(p for p in glob.glob(pattern) if p not in exclude)


def find_port(exclude: tuple[str, ...] = ()) -> str:
    ports = list_ports(exclude)
    if not ports:
        raise DiagError("no /dev/cu.usbmodem* port; is the board connected?")
    if len(ports) > 1:
        raise DiagError(f"several ports: {', '.join(ports)}; set serial.port / serial.ignore_ports")
    return ports[0]


def firmware_name(status_text: str) -> str | None:
    m = re.search(r"Firmware name : (\S+)", status_text)
    return m.group(1) if m else None


def parse_status_json(text: str) -> dict:
    """The "board" object of 'T' (resetCause, linkStatus, ...); {} if it cannot be read."""
    for line in text.splitlines():
        if line.startswith('{"board"'):
            try:
                return json.loads(line)["board"]
            except (ValueError, KeyError):
                return {}
    return {}


class SerialDiag:
    def __init__(self, port: str = "", exclude: tuple[str, ...] = ()):
        self.port = port or find_port(exclude)
        self._ser: serial.Serial | None = None

    def open(self) -> "SerialDiag":
        self._ser = serial.Serial(self.port, 115200, timeout=0.05)
        return self

    def close(self) -> None:
        if self._ser is not None:
            try:
                self._ser.close()
            except SERIAL_ERRORS:  # the port is gone after an unplug
                pass
            self._ser = None

    def __enter__(self) -> "SerialDiag":
        return self.open()

    def __exit__(self, *exc) -> None:
        self.close()

    def read_available(self, idle: float = 0.3, until: str | None = None, timeout: float = 5.0) -> str:
        buf = bytearray()
        start = last = time.monotonic()
        pattern = re.compile(until) if until else None
        while True:
            chunk = self._ser.read(4096)
            now = time.monotonic()
            if chunk:
                buf += chunk
                last = now
                if pattern and pattern.search(buf.decode(errors="replace")):
                    break
            elif not pattern and now - last >= idle:
                break
            if now - start >= timeout:
                if pattern:
                    raise DiagError(f"timeout waiting for {until!r}; got {buf.decode(errors='replace')[-200:]!r}")
                break
        return buf.decode(errors="replace")

    def command(self, ch: str, **kwargs) -> str:
        if ch not in ALLOWED or len(ch) != 1:
            raise DiagError(f"refusing to send {ch!r}: only {', '.join(ALLOWED)} are used by these tools")
        self._ser.reset_input_buffer()
        self._ser.write(ch.encode())
        self._ser.flush()
        return self.read_available(**kwargs)

    def status(self) -> str:
        return self.command("s", idle=0.5)

    def configuration(self) -> str:
        return self.command("c", idle=0.5)

    def status_json(self) -> dict:
        return parse_status_json(self.command("T", idle=0.5))

    def fault_record(self) -> str | None:
        """'H' (HIL_PROBE builds): prints and clears the record. None without an answer."""
        try:
            return self.command("H", until=r"HIL record done", timeout=3.0)
        except DiagError:
            return None

    def reconnect(self, timeout: float = 15.0) -> str:
        self.close()
        deadline = time.monotonic() + timeout
        time.sleep(0.5)
        while time.monotonic() < deadline:
            try:
                self.open()
                return self.read_available(idle=1.0, timeout=3.0)
            except SERIAL_ERRORS:
                self._ser = None
                time.sleep(0.2)
        raise DiagError(f"{self.port} did not come back within {timeout} s")
