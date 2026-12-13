"""Board check, OSC link and the elements common to the tools."""

from __future__ import annotations

import time

from .config import FIRMWARE_NAMES, Config
from .current import GuardedLink, MotorLimit
from .osc import OscLink
from .serialdiag import DiagError, SerialDiag, firmware_name


def serial_diag(cfg: Config) -> SerialDiag:
    return SerialDiag(cfg.serial_port, exclude=cfg.ignore_ports)


def check_serial(diag: SerialDiag, board: str) -> str:
    """'s' must name the firmware of the board kind ("r1" or "proto_r4")."""
    text = diag.status()
    name = firmware_name(text)
    if name != FIRMWARE_NAMES[board]:
        raise DiagError(f"firmware name is {name!r}, expected {FIRMWARE_NAMES[board]}: wrong board or port")
    return text


def open_link(cfg: Config) -> OscLink:
    return OscLink(cfg.board_ip, cfg.board_in_port, cfg.board_out_port, cfg.local_ip, cfg.bound_if)


def connect(link) -> str:
    """/setDestIp and /getVersion; returns the version string."""
    link.set_dest_ip()
    return str(link.request("/getVersion", reply="/version").args[0])


def motor_limit(cfg: Config, shunt: bool) -> MotorLimit:
    m = cfg.section("motor")
    return MotorLimit(vs=cfg.supply_v, r_phase=float(m["r_phase"]), rated_a=float(m["rated_current"]),
                      r_shunt=float(cfg.section("ina240")["r_shunt"]) if shunt else 0.0,
                      r_wire=float(m.get("r_wire", 0.0)))


def usb_limit(cfg: Config) -> MotorLimit:
    """The USB tests send no motor command (all axes stay in HiZ); the limit of [motor]
    only completes the guard."""
    return motor_limit(cfg, shunt=False)


def command_errors(link, since_ns: int) -> list[list]:
    return [[e.address, *e.args] for e in link.entries("rx", since_ns) if e.address.startswith("/error")]
