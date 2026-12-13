"""Result folders and the two record sheets (plan 3.6), all under the private work folder."""

from __future__ import annotations

import csv
import json
import time
from pathlib import Path

USB_COLUMNS = [
    "run_id", "date", "board", "firmware", "supply", "condition", "ethernet", "cable", "usb",
    "mac_power", "instruments", "points", "result", "gap_s", "reset_cause", "fault_location",
    "flipped_bits", "v33_min_v", "v33_low_us", "gnd_diff_max_v", "note",
]
# log_torque.csv keeps the columns of the torque measurements that are no longer made
# (arm_m ... expected_torque_nm): the sheet has rows from them.
TORQUE_COLUMNS = [
    "run_id", "date", "firmware", "supply", "vs_measured_v", "test", "mode", "kval", "tval",
    "expected_a", "el_pos", "phase", "current_a", "ripple_a", "method", "delay_s", "terminal_v",
    "r_cold_ohm", "r_hot_ohm", "arm_m", "force_max_n", "load_angle_ustep", "torque_max_nm",
    "expected_torque_nm", "ratio", "note",
]

SPEED_COLUMNS = [
    "run_id", "date", "firmware", "supply", "condition", "mode", "target_a", "kval", "tval", "speed",
    "elec_hz_calc", "elec_hz_meas", "half_cycles", "amplitude_a", "standstill_a", "ratio", "kept_turning",
]


def results_dir(cfg) -> Path:
    return cfg.work_dir / "results"


def ad2_check_path(cfg) -> Path:
    return cfg.work_dir / "ad2_check.json"


def ad2_warnings(cfg) -> list[str]:
    """Cautions found by ad2_check.py (channel and range with a gain or common-mode problem)."""
    path = ad2_check_path(cfg)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text())
    except ValueError:
        return ["ad2_check.json is unreadable"]
    return [f"{w} (ad2_check.json, {data.get('date', '?')})" for w in data.get("warnings", [])]


class Run:
    """results/<YYYYmmdd-HHMMSS>_<label>/ with summary.json."""

    def __init__(self, cfg, label: str):
        stamp = time.strftime("%Y%m%d-%H%M%S")
        base = results_dir(cfg)
        path, i = base / f"{stamp}_{label}", 2
        while path.exists():
            path, i = base / f"{stamp}_{label}_{i}", i + 1
        path.mkdir(parents=True)
        self.dir = path
        self.id = path.name
        self.summary: dict = {"run_id": self.id, "date": time.strftime("%Y-%m-%d %H:%M"),
                              "config": cfg.raw}
        notes = ad2_warnings(cfg)
        if notes:
            self.summary["ad2_warnings"] = notes

    def save(self) -> None:
        (self.dir / "summary.json").write_text(
            json.dumps(self.summary, indent=1, ensure_ascii=False, default=str) + "\n")


def append_row(path: Path, columns: list[str], row: dict) -> None:
    unknown = set(row) - set(columns)
    if unknown:
        raise ValueError(f"unknown columns: {sorted(unknown)}")
    new = not path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, columns)
        if new:
            w.writeheader()
        w.writerow({k: ("" if v is None else v) for k, v in row.items()})


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def log_usb(cfg, row: dict) -> None:
    append_row(results_dir(cfg) / "log_usb.csv", USB_COLUMNS, row)


def log_torque(cfg, row: dict) -> None:
    append_row(results_dir(cfg) / "log_torque.csv", TORQUE_COLUMNS, row)


def log_speed(cfg, row: dict) -> None:
    append_row(results_dir(cfg) / "log_speed.csv", SPEED_COLUMNS, row)
