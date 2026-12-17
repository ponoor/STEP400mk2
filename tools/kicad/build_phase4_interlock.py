#!/usr/bin/env python3
"""Build the Phase 4 interlock test bench schematic (hardware/phase4_interlock/).

The bench is a breadboard: W5500-EVB-Pico2 + 2 x X-NUCLEO-IHM03A1 + the interlock
logic of docs/architecture/safety_interlock.md built from DIP 74HC parts.
Wiring follows docs/findings/phase4_test_plan.md (1.1 to 1.4).

Every pin gets a short wire and a net label (or a power symbol / no-connect flag),
so the netlist is fully defined by the NETS tables below; the drawing can be
rearranged by hand in KiCad afterwards. Symbols come from KiCad's official
libraries (embedded into the schematic) and, for the two evaluation boards that
have no official symbol, from phase4_interlock.kicad_sym written by this script.

Usage:
  python3 tools/kicad/build_phase4_interlock.py [--kicad-symbols DIR] [--out-dir DIR]

  DIR (symbols): KiCad 10 official symbol libraries (*.kicad_sym files),
                 default /Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols
  DIR (out):     default hardware/phase4_interlock
  --kicad-cli:   default /Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli

After writing, the script runs kicad-cli: "sch upgrade" (KiCad rewrites the file in its
own format), "sch erc" (report: erc.rpt) and "sch export pdf" (phase4_interlock.pdf).
"""
import argparse
import subprocess
import math
import re
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_step_series import find_block, props, set_prop, symbol_block  # noqa: E402

PROJECT = "phase4_interlock"
DEFAULT_SYMBOLS = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols"
NS = uuid.UUID("6d1f3c3e-5a0b-4f7e-9a51-6c1d2b8e4f00")
POWER_NETS = {"+3V3": "power:+3V3", "GND": "power:GND", "+24V": "power:+24V"}
STUB = 2.54
ROOT_UUID = str(uuid.uuid5(NS, "root"))


def uid(*parts):
    return str(uuid.uuid5(NS, "/".join(str(p) for p in parts)))


def fmt(v):
    v = round(v, 4)
    return ("%.4f" % v).rstrip("0").rstrip(".") if v != int(v) else str(int(v))


def esc(v):
    return v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


# ---------------------------------------------------------------------------
# Custom symbols for the evaluation boards (no official symbol exists).
# Pin numbers are "<connector>-<pin>" as printed in UM1910 (Table 1, Figure 3).
# ---------------------------------------------------------------------------
IHM03A1_PINS = [
    # (number, name, type, side, slot)  side L = left, R = right; slot counts down from the top
    ("CN5-1", "D8 STBY/RST", "input", "L", 0),
    ("CN5-2", "D9 STCK", "input", "L", 1),
    ("CN5-3", "D10 CS", "input", "L", 2),
    ("CN5-4", "D11 SDI", "input", "L", 3),
    ("CN5-5", "D12 SDO", "output", "L", 4),
    ("CN5-6", "D13 CK", "input", "L", 5),
    ("CN9-3", "D2 FLAG", "open_collector", "L", 7),
    ("CN9-5", "D4 BUSY/SYNC", "open_collector", "L", 8),
    ("TP1", "SW (TP1)", "input", "L", 10),
    ("CN5-7", "GND", "power_in", "L", 12),
    ("CN6-6", "GND", "power_in", "L", 13),
    ("CN6-7", "GND", "power_in", "L", 14),
    ("CN6-2", "IOREF (VDD)", "power_in", "R", 0),
    ("CN1-3", "Vin (VS)", "power_in", "R", 2),
    ("CN1-4", "GND", "power_in", "R", 3),
    ("CN1-6", "A+", "passive", "R", 5),
    ("CN1-1", "A-", "passive", "R", 6),
    ("CN1-5", "B+", "passive", "R", 7),
    ("CN1-2", "B-", "passive", "R", 8),
]


def custom_symbol(name, pins, ref, desc, half_w=15.24, slots=15):
    top = (slots - 1) * 2.54 / 2
    top = math.ceil(top / 2.54) * 2.54
    body_top, body_bot = top + 2.54, top - (slots - 1) * 2.54 - 2.54
    out = ['(symbol "%s"' % name, "(exclude_from_sim no) (in_bom no) (on_board no)"]
    for i, (k, v, hide) in enumerate([("Reference", ref, False), ("Value", name, False),
                                       ("Footprint", "", True), ("Datasheet", "", True),
                                       ("Description", desc, True)]):
        y = body_top + 2.54 if k == "Reference" else (body_bot - 2.54 if k == "Value" else 0)
        out.append('(property "%s" "%s" (at %s %s 0)%s (effects (font (size 1.27 1.27)) (justify left)))'
                   % (k, esc(v), fmt(-half_w), fmt(y), " (hide yes)" if hide else ""))
    out.append('(symbol "%s_0_1" (rectangle (start %s %s) (end %s %s) (stroke (width 0.254) (type default)) '
               '(fill (type background))))' % (name, fmt(-half_w), fmt(body_top), fmt(half_w), fmt(body_bot)))
    out.append('(symbol "%s_1_1"' % name)
    for num, pname, ptype, side, slot in pins:
        y = top - slot * 2.54
        x, rot = (-half_w - 7.62, 0) if side == "L" else (half_w + 7.62, 180)
        out.append('(pin %s line (at %s %s %d) (length 7.62) (name "%s" (effects (font (size 1.27 1.27)))) '
                   '(number "%s" (effects (font (size 1.27 1.27)))))' % (ptype, fmt(x), fmt(y), rot, esc(pname), num))
    out.append(")")
    out.append("(embedded_fonts no))")
    return "\n".join(out)


CUSTOM = {
    "X-NUCLEO-IHM03A1": custom_symbol(
        "X-NUCLEO-IHM03A1", IHM03A1_PINS, "A",
        "PowerSTEP01 evaluation board (UM1910 Rev 1). Arduino UNO headers, used unstacked with jumper wires"),
}


# ---------------------------------------------------------------------------
# Library access
# ---------------------------------------------------------------------------
class Library:
    def __init__(self, libdir):
        self.libdir = Path(libdir)
        self.cache = {}
        self.blocks = {}  # lib_id -> embedded block text
        self.pins = {}    # lib_id -> list of (unit, style, number, name, type, x, y, rot)

    def _text(self, lib):
        if lib not in self.cache:
            self.cache[lib] = (self.libdir / (lib + ".kicad_sym")).read_text()
        return self.cache[lib]

    def _flat(self, lib, name):
        """Symbol block with "extends" resolved: (block, name used in its sub-symbols)."""
        blk = symbol_block(self._text(lib), name)
        m = re.search(r'\(extends "([^"]+)"\)', blk)
        if not m:
            return blk, name
        base, base_name = self._flat(lib, m.group(1))
        for k, (s, e, v) in props(blk).items():
            base = set_prop(base, k, v, hidden=k not in ("Reference", "Value"))
        return base, base_name

    def get(self, lib_id):
        if lib_id in self.blocks:
            return
        lib, name = lib_id.split(":")
        if lib == PROJECT:
            blk, base = CUSTOM[name], name
        else:
            blk, base = self._flat(lib, name)
        # top-level name gets the library prefix; sub-symbols carry the bare symbol name
        blk = blk.replace('(symbol "%s"' % base, '(symbol "%s"' % lib_id, 1)
        blk = re.sub(r'\(symbol "%s_(\d+_\d+)"' % re.escape(base),
                     lambda m: '(symbol "%s_%s"' % (name, m.group(1)), blk)
        self.blocks[lib_id] = blk
        pins = []
        for m in re.finditer(r'\(symbol "%s_(\d+)_(\d+)"' % re.escape(name), blk):
            unit, style = int(m.group(1)), int(m.group(2))
            sub = blk[m.start():find_block(blk, m.start())]
            for p in re.finditer(r'\(pin (\w+) \w+\s*\(at ([-\d.]+) ([-\d.]+) (\d+)\)', sub):
                pe = find_block(sub, p.start())
                body = sub[p.start():pe]
                num = re.search(r'\(number "([^"]*)"', body).group(1)
                pname = re.search(r'\(name "([^"]*)"', body).group(1)
                pins.append((unit, style, num, pname, p.group(1),
                             float(p.group(2)), float(p.group(3)), int(p.group(4))))
        self.pins[lib_id] = pins

    def unit_pins(self, lib_id, unit):
        self.get(lib_id)
        return [p for p in self.pins[lib_id] if p[0] in (0, unit) and p[1] in (0, 1)]


# ---------------------------------------------------------------------------
# Schematic writer
# ---------------------------------------------------------------------------
def rot_vec(x, y, rot):
    """Rotate a screen vector (y down) counter-clockwise by rot degrees."""
    c, s = round(math.cos(math.radians(rot))), round(math.sin(math.radians(rot)))
    return x * c + y * s, -x * s + y * c


DIR_ANGLE = {(1, 0): 0, (0, -1): 90, (-1, 0): 180, (0, 1): 270}
PWR_ROT = {  # power symbol rotation so that its body points along the stub
    "power:+3V3": {90: 0, 180: 90, 270: 180, 0: 270},
    "power:+24V": {90: 0, 180: 90, 270: 180, 0: 270},
    "power:GND": {270: 0, 0: 90, 90: 180, 180: 270},
}


class Schematic:
    def __init__(self, lib):
        self.lib = lib
        self.items = []
        self.used = set()
        self.npwr = 0
        self.nets = {}  # net -> list of "REF.pin"

    def _symbol(self, lib_id, ref, value, x, y, rot, unit, key, fields=None, hide_ref=False, hide_val=False,
                ref_at=None, val_at=None, in_bom=True):
        self.lib.get(lib_id)
        self.used.add(lib_id)
        u = uid("sym", key)
        ref_at = ref_at or (x, y - 5.08)
        val_at = val_at or (x, y + 5.08)
        lines = ['(symbol (lib_id "%s") (at %s %s %d) (unit %d) (exclude_from_sim no) (in_bom %s) (on_board %s) '
                 '(dnp no) (uuid "%s")' % (lib_id, fmt(x), fmt(y), rot, unit, "yes" if in_bom else "no",
                                           "yes" if in_bom else "no", u)]
        allf = [("Reference", ref, ref_at, hide_ref), ("Value", value, val_at, hide_val),
                ("Footprint", "", (x, y), True), ("Datasheet", "", (x, y), True)]
        for k, v in (fields or {}).items():
            allf.append((k, v, (x, y), True))
        for k, v, (px, py), hide in allf:
            lines.append('(property "%s" "%s" (at %s %s %d)%s (effects (font (size 1.27 1.27))))'
                         % (k, esc(v), fmt(px), fmt(py), rot if rot in (90, 270) else 0,
                            " (hide yes)" if hide else ""))
        lines.append('(instances (project "%s" (path "/%s" (reference "%s") (unit %d))))'
                     % (PROJECT, ROOT_UUID, ref, unit))
        lines.append(")")
        self.items.append("\n".join(lines))

    def place(self, lib_id, ref, value, x, y, nets, rot=0, unit=1, fields=None, **kw):
        """Place one unit and terminate every pin according to nets {pin number: net}.

        net: name -> wire + label; "+3V3"/"GND"/"+24V" -> wire + power symbol;
        None -> no-connect flag; "=" -> nothing (the pin touches another pin).
        """
        self._symbol(lib_id, ref, value, x, y, rot, unit, (ref, unit), fields, **kw)
        pins = self.lib.unit_pins(lib_id, unit)
        missing = sorted({p[2] for p in pins} - set(nets))
        extra = sorted(set(nets) - {p[2] for p in pins})
        if missing or extra:
            sys.exit("%s unit %d: pins without a net %s, unknown pins %s" % (ref, unit, missing, extra))
        done = {}
        for _, _, num, _, _, px, py, prot in pins:
            net = nets[num]
            self.nets.setdefault(net, []).append("%s.%s" % (ref, num))
            dx, dy = rot_vec(px, -py, rot)
            ax, ay = x + dx, y + dy
            key = (round(ax, 3), round(ay, 3))
            if key in done:
                if done[key] != net:
                    sys.exit("%s: stacked pins on different nets" % ref)
                continue
            done[key] = net
            if net == "=":
                continue
            if net is None:
                self.items.append('(no_connect (at %s %s) (uuid "%s"))' % (fmt(ax), fmt(ay), uid("nc", ref, num)))
                continue
            ox, oy = rot_vec(-math.cos(math.radians(prot)), math.sin(math.radians(prot)), rot)
            d = (int(round(ox)), int(round(oy)))
            bx, by = ax + d[0] * STUB, ay + d[1] * STUB
            self.wire(ax, ay, bx, by, ("w", ref, unit, num))
            self.terminate(net, bx, by, DIR_ANGLE[d], ("t", ref, unit, num))

    def wire(self, x1, y1, x2, y2, key):
        self.items.append('(wire (pts (xy %s %s) (xy %s %s)) (stroke (width 0) (type default)) (uuid "%s"))'
                          % (fmt(x1), fmt(y1), fmt(x2), fmt(y2), uid(*key)))

    def terminate(self, net, x, y, angle, key):
        if net in POWER_NETS:
            self.power(POWER_NETS[net], x, y, PWR_ROT[POWER_NETS[net]][angle], key)
        else:
            self.label(net, x, y, angle, key)

    def label(self, net, x, y, angle, key):
        just = "left" if angle in (0, 90) else "right"
        self.items.append('(label "%s" (at %s %s %d) (effects (font (size 1.27 1.27)) (justify %s bottom)) '
                          '(uuid "%s"))' % (esc(net), fmt(x), fmt(y), angle, just, uid("l", *key)))

    def power(self, lib_id, x, y, rot, key):
        self.npwr += 1
        flag = lib_id == "power:PWR_FLAG"
        ref = "#FLG%02d" % self.npwr if flag else "#PWR%03d" % self.npwr
        value = lib_id.split(":")[1]
        vx, vy = rot_vec(0, 5.08 if lib_id == "power:GND" else -5.08, rot)
        if flag:
            vx, vy = 0, -3.81
        self._symbol(lib_id, ref, value, x, y, rot, 1, ("p",) + tuple(key), hide_ref=True,
                     val_at=(x + vx, y + vy), in_bom=False)

    def text(self, s, x, y, size=1.27, key=None):
        self.items.append('(text "%s" (exclude_from_sim no) (at %s %s 0) (effects (font (size %s %s)) '
                          '(justify left top)) (uuid "%s"))' % (esc(s), fmt(x), fmt(y), fmt(size), fmt(size),
                                                                 uid("txt", key or s[:40])))

    def write(self, path, title, paper="A2"):
        libs = "\n".join(self.lib.blocks[k] for k in sorted(self.used))
        out = ['(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0")',
               '(uuid "%s")' % ROOT_UUID, '(paper "%s")' % paper,
               '(title_block (title "%s") (date "") (rev "") (company "Ponoor Experiments Inc.") '
               '(comment 1 "Generated by tools/kicad/build_phase4_interlock.py - edit the script, not this file"))'
               % esc(title),
               "(lib_symbols\n%s\n)" % libs]
        out += self.items
        out.append('(sheet_instances (path "/" (page "1")))')
        out.append("(embedded_fonts no))")
        Path(path).write_text("\n".join(out) + "\n")


# ---------------------------------------------------------------------------
# The circuit
# ---------------------------------------------------------------------------
def build(sch):
    P = sch.place
    G, V = "GND", "+3V3"

    # --- W5500-EVB-Pico2 (Pico 2 pinout; official RaspberryPi_Pico symbol) -------------
    pico = {
        "1": "UART_TX", "2": "UART_RX", "3": G, "8": G, "13": G, "18": G, "23": G, "28": G, "38": G,
        "4": "STCK1_GP", "5": "STCK2_GP", "6": "DBG0", "7": "DBG1", "9": "FLAG1", "10": "FLAG2",
        "11": "BUSY1", "12": "BUSY2", "14": "SPI_SCK", "15": "SPI_MOSI", "16": "SPI_MISO", "17": "SPI_CS",
        "19": "STBY_MCU_GP", "20": "HEARTBEAT_GP",
        "21": None, "22": None, "24": None, "25": None, "26": None, "27": None,  # W5500 on the EVB
        "29": "FLT_CLR_GP", "30": "RUN", "31": "EM1_GP", "32": "EM2_GP", "33": None,  # AGND: GND pins suffice
        "34": "MON",
        "35": None, "36": V, "37": None, "39": None, "40": None,
    }
    P("MCU_Module:RaspberryPi_Pico", "U1", "W5500-EVB-Pico2", 76.2, 139.7, pico,
      ref_at=(86.36, 99.06), val_at=(86.36, 101.6))

    # Debug Probe UART, test points, RUN button, MON jumper
    P("Connector_Generic:Conn_01x03", "J1", "Debug Probe UART", 38.1, 205.74,
      {"1": "UART_TX", "2": "UART_RX", "3": G}, rot=180, ref_at=(35.56, 198.12), val_at=(35.56, 213.36))
    P("Connector:TestPoint", "TP1", "DBG0", 63.5, 200.66, {"1": "DBG0"}, ref_at=(66.04, 196.85), val_at=(66.04, 199.39))
    P("Connector:TestPoint", "TP2", "DBG1", 80.01, 200.66, {"1": "DBG1"}, ref_at=(82.55, 196.85), val_at=(82.55, 199.39))
    P("Switch:SW_Push", "SW3", "RUN (reset)", 106.68, 205.74, {"1": "RUN", "2": G},
      ref_at=(106.68, 200.66), val_at=(106.68, 210.82))
    P("Jumper:Jumper_3_Bridged12", "JP1", "MON select", 76.2, 226.06, {"1": "HB_OK", "2": "MON", "3": "BRK1"},
      ref_at=(76.2, 220.98), val_at=(76.2, 223.52))
    sch.text("JP1: 1-2 = HB_OK readback (default), 2-3 = header EM1 readback (T7 #12)", 50.8, 236.22)

    # --- Series resistors (Pico GPIO -> logic, wiring-error protection) -----------------
    series = [("R1", "STCK1_GP", "STCK1"), ("R2", "STCK2_GP", "STCK2"), ("R3", "STBY_MCU_GP", "STBY_MCU"),
              ("R4", "HEARTBEAT_GP", "HEARTBEAT"), ("R5", "FLT_CLR_GP", "FLT_CLR"),
              ("R6", "EM1_GP", "EM1"), ("R7", "EM2_GP", "EM2")]
    for i, (ref, a, b) in enumerate(series):
        y = 63.5 + i * 7.62
        P("Device:R", ref, "330", 160.02, y, {"1": a, "2": b}, rot=90,
          ref_at=(160.02, y - 2.54), val_at=(160.02, y + 2.54))
    sch.text("Series 330 ohm: Pico GPIO -> logic", 139.7, 53.34)

    # --- Pull-downs 100k (safe state while the Pico is in reset / unpowered) --------------
    pulls = [("R8", "STBY_MCU"), ("R9", "HEARTBEAT"), ("R10", "FLT_CLR"), ("R11", "EM1"), ("R12", "EM2"),
             ("R13", "BRK1"), ("R14", "BRK2"), ("R15", "STBY_DRV")]
    for i, (ref, n) in enumerate(pulls):
        x = 142.24 + (i % 4) * 17.78
        y = 132.08 + (i // 4) * 25.4
        P("Device:R", ref, "100k", x, y, {"1": n, "2": G}, ref_at=(x + 2.54, y - 1.27), val_at=(x + 2.54, y + 1.27))
    sch.text("Pull-downs 100k", 139.7, 116.84)

    # --- Interlock logic -----------------------------------------------------------------
    # U2 74HC08: PRE_n = FLAG_n AND RUN (x2), SYS_OK = STBY_MCU AND HB_OK, 1 spare
    P("74xx:74LS08", "U2", "74HC08", 241.3, 45.72, {"1": "FLAG1", "2": "RUN", "3": "PRE1_N"}, unit=1)
    P("74xx:74LS08", "U2", "74HC08", 241.3, 71.12, {"4": "FLAG2", "5": "RUN", "6": "PRE2_N"}, unit=2)
    P("74xx:74LS08", "U2", "74HC08", 241.3, 165.1, {"9": "STBY_MCU", "10": "HB_OK", "8": "SYS_OK"}, unit=3)
    P("74xx:74LS08", "U2", "74HC08", 241.3, 279.4, {"12": G, "13": G, "11": None}, unit=4)

    # U3 74HC74: fault latch per axis. Set (Q = 1 = fault) by PRE_n, cleared by FLT_CLR rising (D = 0)
    P("74xx:74HC74", "U3", "74HC74", 314.96, 48.26,
      {"1": V, "2": G, "3": "FLT_CLR", "4": "PRE1_N", "5": "LATCH1", "6": "LATCH1_N"}, unit=1,
      ref_at=(320.04, 38.1), val_at=(320.04, 58.42))
    P("74xx:74HC74", "U3", "74HC74", 314.96, 86.36,
      {"13": V, "12": G, "11": "FLT_CLR", "10": "PRE2_N", "9": "LATCH2", "8": "LATCH2_N"}, unit=2,
      ref_at=(320.04, 76.2), val_at=(320.04, 96.52))

    # U4 74HC123: HB_OK = retriggerable one-shot on HEARTBEAT rising edges (T_hb)
    P("74xx:74HC123", "U4", "74HC123", 314.96, 132.08,
      {"1": G, "2": "HEARTBEAT", "3": V, "13": "HB_OK", "4": None, "14": "HB_CX", "15": "HB_RCX"}, unit=1,
      ref_at=(322.58, 119.38), val_at=(322.58, 121.92))
    P("74xx:74HC123", "U4", "74HC123", 314.96, 279.4,
      {"9": V, "10": G, "11": G, "5": None, "12": None, "6": None, "7": None}, unit=2,
      ref_at=(322.58, 266.7), val_at=(322.58, 269.24))

    # U5 74HC11: brake release_n = EM_n AND NOT LATCH_n AND SYS_OK
    P("74xx:74LS11", "U5", "74HC11", 393.7, 45.72, {"1": "EM1", "2": "LATCH1_N", "13": "SYS_OK", "12": "BRK1"}, unit=1)
    P("74xx:74LS11", "U5", "74HC11", 393.7, 71.12, {"3": "EM2", "4": "LATCH2_N", "5": "SYS_OK", "6": "BRK2"}, unit=2)
    P("74xx:74LS11", "U5", "74HC11", 393.7, 279.4, {"9": G, "10": G, "11": G, "8": None}, unit=3)

    # U6 74HC08: STCK_DRV_n = STCK_n AND HB_OK, 2 spares
    P("74xx:74LS08", "U6", "74HC08", 393.7, 116.84, {"1": "STCK1", "2": "HB_OK", "3": "STCK1_DRV"}, unit=1)
    P("74xx:74LS08", "U6", "74HC08", 393.7, 142.24, {"4": "STCK2", "5": "HB_OK", "6": "STCK2_DRV"}, unit=2)
    P("74xx:74LS08", "U6", "74HC08", 241.3, 304.8, {"9": G, "10": G, "8": None}, unit=3)
    P("74xx:74LS08", "U6", "74HC08", 241.3, 330.2, {"12": G, "13": G, "11": None}, unit=4)

    # STBY_DRV: SYS_OK -> RC that delays only the falling edge (T_d) -> 74HC14 x 2 (non-inverting)
    P("74xx:74HC14", "U7", "74HC14", 393.7, 190.5, {"1": "STBY_RC", "2": "STBY_RC_N"}, unit=1,
      ref_at=(393.7, 185.42), val_at=(393.7, 195.58))
    P("74xx:74HC14", "U7", "74HC14", 393.7, 205.74, {"3": "STBY_RC_N", "4": "STBY_DRV"}, unit=2,
      ref_at=(393.7, 200.66), val_at=(393.7, 210.82))
    for u, (i, o) in zip(range(3, 7), [("5", "6"), ("9", "8"), ("11", "10"), ("13", "12")]):
        x, y = 444.5, 254.0 + (u - 3) * 15.24
        P("74xx:74HC14", "U7", "74HC14", x, y, {i: G, o: None}, unit=u,
          ref_at=(x, y - 5.08), val_at=(x, y + 5.08))

    # --- Timing networks -------------------------------------------------------------------
    # T_hb: Rext = 10k + 200k trimmer from VCC to RCext, Cext = 100 nF (pulse ~ K x R x C)
    P("Device:R", "R16", "10k", 271.78, 116.84, {"1": V, "2": "HB_R"}, ref_at=(274.32, 115.57), val_at=(274.32, 118.11))
    P("Device:R_Potentiometer_Trim", "RV1", "200k", 271.78, 132.08, {"1": "HB_R", "2": "HB_RCX", "3": "HB_RCX"},
      ref_at=(264.16, 130.81), val_at=(264.16, 133.35))
    P("Device:C", "C1", "100n", 289.56, 147.32, {"1": "HB_RCX", "2": "HB_CX"},
      ref_at=(292.1, 146.05), val_at=(292.1, 148.59))
    sch.text("T_hb (5-10 ms) = K x (10k + RV1) x C1\nK of 74HC123 at 3.3 V: to be checked\n"
             "(about 0.45 assumed -> 0.45-9.5 ms)", 259.08, 157.48, key="thb")

    # T_d: R = 47k + 500k trimmer, C = 220 nF; 1N4148 across R makes the rising edge fast
    P("Device:R", "R17", "47k", 444.5, 162.56, {"1": "SYS_OK", "2": "TD_R"}, rot=90,
      ref_at=(444.5, 160.02), val_at=(444.5, 165.1))
    P("Device:R_Potentiometer_Trim", "RV2", "500k", 462.28, 162.56, {"1": "TD_R", "2": "STBY_RC", "3": "STBY_RC"},
      rot=90, ref_at=(462.28, 157.48), val_at=(469.9, 157.48))
    P("Diode:1N4148", "D1", "1N4148", 452.12, 175.26, {"2": "SYS_OK", "1": "STBY_RC"},
      ref_at=(452.12, 171.45), val_at=(452.12, 179.07))
    P("Device:C", "C2", "220n", 480.06, 182.88, {"1": "STBY_RC", "2": G},
      ref_at=(482.6, 181.61), val_at=(482.6, 184.15))
    sch.text("T_d (50-100 ms): falling edge of SYS_OK delayed by (47k + RV2) x C2\n"
             "-> 10-120 ms (tau). Rising edge fast through D1.\nC2 = 1 uF also in the kit (longer T_d)",
             431.8, 195.58, key="td")

    # STBY_DRV -> 330 ohm to each board (C6 100 nF on each board's STBY/RST)
    P("Device:R", "R18", "330", 444.5, 213.36, {"1": "STBY_DRV", "2": "STBY1"}, rot=90,
      ref_at=(444.5, 210.82), val_at=(444.5, 215.9))
    P("Device:R", "R19", "330", 444.5, 223.52, {"1": "STBY_DRV", "2": "STBY2"}, rot=90,
      ref_at=(444.5, 220.98), val_at=(444.5, 226.06))

    # --- Status LEDs: signal -> 1k -> LED -> GND ------------------------------------------------
    leds = [("LATCH1", "red"), ("LATCH2", "red"), ("HB_OK", "green"), ("SYS_OK", "green"),
            ("BRK1", "green"), ("BRK2", "green"), ("STBY_DRV", "green")]
    for i, (n, col) in enumerate(leds):
        y = 190.5 + i * 7.62
        x = 154.94
        P("Device:R", "R%d" % (20 + i), "1k", x, y, {"1": n, "2": "="}, rot=90,
          ref_at=(x, y - 2.54), val_at=(x, y + 2.54), hide_val=False)
        P("Device:LED", "D%d" % (2 + i), "LED " + col, x + 7.62, y, {"2": "=", "1": G}, rot=180,
          ref_at=(x + 7.62, y - 2.54), val_at=(x + 16.51, y + 2.54))
    sch.text("Status LEDs", 139.7, 182.88)

    # --- Manual fault switches -------------------------------------------------------------
    P("Switch:SW_Push", "SW1", "FLAG1 fault", 241.3, 213.36, {"1": "FLAG1", "2": G},
      ref_at=(241.3, 208.28), val_at=(241.3, 218.44))
    P("Switch:SW_Push", "SW2", "FLAG2 fault", 241.3, 233.68, {"1": "FLAG2", "2": G},
      ref_at=(241.3, 228.6), val_at=(241.3, 238.76))
    sch.text("SW1/SW2 pull FLAG low (simulated driver fault, T7 #1)", 223.52, 246.38)

    # --- Decoupling and power units ---------------------------------------------------------
    pw = [("U2", "74LS08", 5, "7", "14"), ("U3", "74HC74", 3, "7", "14"), ("U4", "74HC123", 3, "8", "16"),
          ("U5", "74LS11", 4, "7", "14"), ("U6", "74LS08", 5, "7", "14"), ("U7", "74HC14", 7, "7", "14")]
    for i, (ref, sym, unit, g, vcc) in enumerate(pw):
        x = 236.22 + i * 30.48
        y = 375.92
        P("74xx:" + sym, ref, {"74LS08": "74HC08", "74LS11": "74HC11"}.get(sym, sym), x, y, {g: G, vcc: V},
          unit=unit, ref_at=(x + 2.54, y - 2.54), val_at=(x + 2.54, y + 2.54))
        P("Device:C", "C%d" % (3 + i), "100n", x + 12.7, y, {"1": V, "2": G},
          ref_at=(x + 15.24, y - 1.27), val_at=(x + 15.24, y + 1.27))
    sch.text("Logic supply 3.3 V from the Pico 3V3(OUT); 100 nF at each IC", 231.14, 355.6)

    # --- X-NUCLEO-IHM03A1 x 2 ------------------------------------------------------------------
    for n, x, sdi, sdo in [(1, 76.2, "SPI_MOSI", "SPI_DAISY"), (2, 76.2 + 0, "SPI_DAISY", "SPI_MISO")]:
        y = 287.02 if n == 1 else 360.68
        nets = {"CN5-1": "STBY%d" % n, "CN5-2": "STCK%d_DRV" % n, "CN5-3": "SPI_CS", "CN5-4": sdi,
                "CN5-5": sdo, "CN5-6": "SPI_SCK", "CN9-3": "FLAG%d" % n, "CN9-5": "BUSY%d" % n,
                "TP1": None, "CN5-7": G, "CN6-6": G, "CN6-7": G, "CN6-2": V, "CN1-3": "+24V", "CN1-4": G,
                "CN1-6": "M%d_A+" % n, "CN1-1": "M%d_A-" % n, "CN1-5": "M%d_B+" % n, "CN1-2": "M%d_B-" % n}
        P(PROJECT + ":X-NUCLEO-IHM03A1", "A%d" % n, "X-NUCLEO-IHM03A1 #%d" % n, x, y, nets,
          ref_at=(x - 22.86, y - 25.4), val_at=(x + 2.54, y - 25.4))
        P("Connector_Generic:Conn_01x04", "J%d" % (2 + n), "Motor %d" % n, x + 55.88, y - 7.62,
          {"1": "M%d_A+" % n, "2": "M%d_A-" % n, "3": "M%d_B+" % n, "4": "M%d_B-" % n},
          ref_at=(x + 55.88, y - 15.24), val_at=(x + 55.88, y + 1.27))
    sch.text("Boards unstacked, jumper wires (test plan 0). R3/R8 fitted as shipped (SINGLE MOTOR).\n"
             "Daisy chain: Pico MOSI -> #1 SDI, #1 SDO -> #2 SDI, #2 SDO -> Pico MISO.\n"
             "FLAG/BUSY: 39k pull-up and LED on each board; no external pull-up.\n"
             "TP1 (SW) left open; T4 adds a push switch to GND there.", 30.48, 392.43, key="ihm")

    # --- 24 V input and Brake Board header ------------------------------------------------------
    P("Connector_Generic:Conn_01x02", "J2", "24 V in (VS)", 172.72, 287.02, {"1": "+24V", "2": G},
      ref_at=(172.72, 281.94), val_at=(172.72, 293.37))
    sch.power("power:PWR_FLAG", 185.42, 274.32, 0, ("flag24",))
    sch.power("power:+24V", 185.42, 274.32, 0, ("flag24v",))
    sch.text("VS: separate wires to each board's CN1", 160.02, 297.18)

    P("Connector_Generic:Conn_01x06", "J5", "Brake Board J7", 482.6, 50.8,
      {"1": "BRK1", "2": "BRK2", "3": G, "4": G, "5": None, "6": G},
      ref_at=(482.6, 40.64), val_at=(482.6, 60.96))
    sch.text("Brake Board J7 (brakeBoard.sch): 1-4 = IN1-4, 6 = GND, 5 not connected.\n"
             "IN3/IN4 tied low (unused axes). Connect only after #1-#12 pass on the breadboard.",
             464.82, 66.04, key="brk")

    # --- Notes -----------------------------------------------------------------------------------
    sch.text("Phase 4 interlock test bench (2 axes)", 30.48, 22.86, size=2.54, key="title")
    sch.text("Logic (docs/architecture/safety_interlock.md 1):\n"
             "  LATCH_n  set by PRE_n = FLAG_n AND RUN, cleared by FLT_CLR rising (set wins)\n"
             "  HB_OK    = one-shot retriggered by HEARTBEAT within T_hb\n"
             "  SYS_OK   = STBY_MCU AND HB_OK\n"
             "  BRK_n    = EM_n AND NOT LATCH_n AND SYS_OK   (to Brake Board, 100k pull-down)\n"
             "  STCK_DRV_n = STCK_n AND HB_OK\n"
             "  STBY_DRV = SYS_OK with the falling edge delayed by T_d (100k pull-down)\n"
             "Wiring: docs/findings/phase4_test_plan.md 1.1-1.4. All logic at 3.3 V.\n"
             "Unused gate inputs tied to GND.", 30.48, 30.48, key="logic")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kicad-symbols", default=DEFAULT_SYMBOLS)
    ap.add_argument("--kicad-cli", default="/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli")
    ap.add_argument("--out-dir", default=str(Path(__file__).resolve().parents[2] / "hardware" / PROJECT))
    a = ap.parse_args()
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    lib = Library(a.kicad_symbols)
    sch = Schematic(lib)
    build(sch)
    sch.write(out / (PROJECT + ".kicad_sch"), "Phase 4 interlock test bench")
    (out / (PROJECT + ".kicad_sym")).write_text(
        '(kicad_symbol_lib (version 20241209) (generator "build_phase4_interlock")\n%s\n)\n'
        % "\n".join(CUSTOM.values()))
    (out / "sym-lib-table").write_text(
        '(sym_lib_table\n\t(version 7)\n\t(lib (name "%s") (type "KiCad") (uri "${KIPRJMOD}/%s.kicad_sym") '
        '(options "") (descr "Phase 4 test bench boards"))\n)\n' % (PROJECT, PROJECT))
    pro = out / (PROJECT + ".kicad_pro")
    if not pro.exists():
        pro.write_text('{\n  "meta": {\n    "filename": "%s.kicad_pro",\n    "version": 3\n  }\n}\n' % PROJECT)
    single = sorted(n for n, refs in sch.nets.items()
                    if n not in (None, "=") and n not in POWER_NETS and len(refs) < 2)
    if single:
        sys.exit("nets with one pin: %s" % single)
    sch_file = out / (PROJECT + ".kicad_sch")
    print("wrote %s (%d nets)" % (sch_file, len(sch.nets)))
    for cmd in (["sch", "upgrade", "--force", sch_file.name],
                ["sch", "erc", "-o", "erc.rpt", sch_file.name],
                ["sch", "export", "pdf", "-o", PROJECT + ".pdf", sch_file.name]):
        r = subprocess.run([a.kicad_cli] + cmd, cwd=out, capture_output=True, text=True)
        print(" ".join(cmd[:2]) + ": " + r.stdout.strip().replace("\n", " / "))
        if r.returncode:
            sys.exit("kicad-cli failed: %s" % r.stderr.strip())


if __name__ == "__main__":
    main()
