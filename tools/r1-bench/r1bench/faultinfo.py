"""Where a HardFault was (addr2line) and which flash words may have been read wrong.

The bit list is a heuristic: a register of the fault frame that is not a usable RAM
address is compared with the RAM addresses stored in the flash image (literal pools); a
word that gives the register value by setting up to three bits is a candidate. Confirm a
candidate in the disassembly before using it."""

from __future__ import annotations

import glob
import struct
import subprocess
from pathlib import Path

RAM_START, RAM_END = 0x20000000, 0x20008000
ADDR2LINE = "~/.platformio/packages/toolchain-gccarmnoneeabi*/bin/arm-none-eabi-addr2line"


def flip_candidates(registers: dict[str, str], image: bytes, max_bits: int = 3) -> list[str]:
    n = len(image) // 4
    words = {w for w in struct.unpack(f"<{n}I", image[: 4 * n]) if RAM_START <= w < RAM_END}
    out = []
    for name, text in registers.items():
        v = int(text, 16)
        in_ram = RAM_START <= v < RAM_END
        if v >> 28 != 0x2 or (in_ram and v % 4 == 0):
            continue
        found = []
        for w in words:
            diff = v ^ w
            if v & w == w and 0 < bin(diff).count("1") <= max_bits:
                bits = ",".join(str(i) for i in range(32) if diff >> i & 1)
                found.append((bin(diff).count("1"), w, f"{name} {text} = 0x{w:08X} + bit {bits}"))
        out += [s for _, _, s in sorted(found)[:3]]
    return out


def location(elf: Path | None, pc: str) -> str:
    tools = sorted(glob.glob(str(Path(ADDR2LINE).expanduser())))
    if elf is None or not elf.exists() or not tools:
        return pc
    r = subprocess.run([tools[-1], "-f", "-C", "-e", str(elf), pc], capture_output=True, text=True)
    lines = r.stdout.split()
    if r.returncode or not lines or lines[0] == "??":
        return pc
    parts = r.stdout.splitlines()
    return f"{pc} {parts[0]} ({Path(parts[1]).name})" if len(parts) > 1 else pc


def describe(fault: dict | None, elf: Path | None) -> tuple[str, str]:
    """(fault location, flipped bit candidates) for the record sheet."""
    if not fault or "hardfault" not in fault:
        return "", ""
    where = location(elf, fault["hardfault"]["pc"])
    binfile = elf.with_suffix(".bin") if elf else None
    if not binfile or not binfile.exists():
        return where, ""
    return where, "; ".join(flip_candidates(fault.get("registers", {}), binfile.read_bytes()))
