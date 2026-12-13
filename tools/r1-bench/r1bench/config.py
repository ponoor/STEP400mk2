# Partly copied from step-series-unified-firmware: tools/hil/hil/config.py (commit b6565a3):
# the address defaults of the firmware (fw_ip_for_id, fw_out_port_for_id).
# Changes after the copy:
# - one TOML file (r1bench.toml) instead of bench.toml over the examples; new keys
"""Configuration: work/r1_measurement/r1bench.toml (private), see r1bench.example.toml."""

from __future__ import annotations

import argparse
import ipaddress
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

BENCH_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BENCH_DIR.parent.parent
DEFAULT_CONFIG = REPO_DIR / "work" / "r1_measurement" / "r1bench.toml"

FW_IP_BASE = "10.0.0.100"
FW_IN_PORT = 50000
FW_OUT_PORT_BASE = 50100

# FIRMWARE_NAME of src/boardsDef.h ('s': "Firmware name : ...")
FIRMWARE_NAMES = {"r1": "STEP400_R1_UNIVERSAL", "proto_r4": "STEP400_PROTO_R4_UNIVERSAL"}


def fw_ip_for_id(board_id: int, base: str = FW_IP_BASE) -> str:
    b = ipaddress.IPv4Address(base).packed
    last = b[3] + board_id
    return str(ipaddress.IPv4Address(bytes(b[:3]) + bytes([last if last <= 254 else b[3]])))


def fw_out_port_for_id(board_id: int, base: int = FW_OUT_PORT_BASE) -> int:
    return base + board_id if base + board_id <= 0xFFFF else base


class ConfigError(Exception):
    pass


@dataclass
class Config:
    raw: dict[str, Any]
    path: Path

    def section(self, name: str) -> dict:
        if name not in self.raw:
            raise ConfigError(f"[{name}] is missing in {self.path}")
        return self.raw[name]

    @property
    def work_dir(self) -> Path:
        """Private folder of the config file: results and calibration files go here."""
        return self.path.parent

    @property
    def board_id(self) -> int:
        return int(self.section("board").get("id", 0))

    @property
    def board_ip(self) -> str:
        return str(self.section("board").get("ip") or fw_ip_for_id(self.board_id))

    @property
    def board_in_port(self) -> int:
        return int(self.section("board").get("in_port", FW_IN_PORT))

    @property
    def board_out_port(self) -> int:
        return int(self.section("board").get("out_port") or fw_out_port_for_id(self.board_id))

    @property
    def local_ip(self) -> str:
        return str(self.raw.get("network", {}).get("local_ip", "0.0.0.0"))

    @property
    def bound_if(self) -> str:
        return str(self.raw.get("network", {}).get("bound_if", ""))

    @property
    def serial_port(self) -> str:
        return str(self.raw.get("serial", {}).get("port", ""))

    @property
    def ignore_ports(self) -> tuple[str, ...]:
        """Other usbmodem devices on the Mac, never taken for the board."""
        return tuple(str(p) for p in self.raw.get("serial", {}).get("ignore_ports", []))

    @property
    def supply_v(self) -> float:
        return float(self.section("supply")["voltage"])

    def file(self, value: str) -> Path:
        p = Path(value).expanduser()
        return p if p.is_absolute() else self.work_dir / p


def load(path: str | Path | None = None) -> Config:
    p = Path(path) if path else DEFAULT_CONFIG
    if not p.exists():
        raise ConfigError(f"config file not found: {p} (copy r1bench.example.toml)")
    p = p.resolve()
    if p.is_relative_to(BENCH_DIR) and p.name != "r1bench.example.toml":
        raise ConfigError("keep the real config outside tools/r1-bench: results are written next to it")
    with open(p, "rb") as f:
        return Config(tomllib.load(f), p)


def argument_parser(description: str) -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--config", default=None, help=f"default: {DEFAULT_CONFIG}")
    return ap
