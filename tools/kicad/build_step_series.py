#!/usr/bin/env python3
"""Build hardware/lib/step_series.kicad_sym from KiCad's official symbols and the R1 import.

Each part becomes a standalone symbol (no "extends"), renamed to the part we order,
with the fields the project needs: Footprint, Datasheet, Description, LCSC, MPN,
Manufacturer. Footprints point at KiCad's official footprint libraries, except
PowerSTEP01, which uses the reviewed copy in step_series.pretty.

Usage:
  python3 tools/kicad/build_step_series.py --kicad-symbols DIR --r1-sym FILE --out FILE

  DIR  : KiCad 10 official symbol libraries (folders *.kicad_symdir), e.g.
         /Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols on macOS,
         or a clone of https://gitlab.com/kicad/libraries/kicad-symbols
  FILE : ../STEP400_git/hardware/step400_r1/step400_r1-eagle-import.kicad_sym

The parts table (PARTS) is the single place to add or change a part.
"""
import argparse
import re
import sys
from pathlib import Path

# name: new symbol name in step_series
# src: (library, symbol) in the official libraries, or ("R1", symbol) for the R1 import
PARTS = [
    dict(name="RP2354B", src=("MCU_RaspberryPi", "RP2354B"),
         fp="Package_DFN_QFN:QFN-80-1EP_10x10mm_P0.4mm_EP3.4x3.4mm",
         mpn="RP2354B", mfr="Raspberry Pi", lcsc="C39843328"),
    dict(name="W5500", src=("Interface_Ethernet", "W5500"),
         fp="Package_QFP:LQFP-48_7x7mm_P0.5mm",
         mpn="W5500", mfr="WIZnet", lcsc="C32843"),
    dict(name="LM5164DDAR", src=("Regulator_Switching", "LM5164DDA"),
         fp=None, mpn="LM5164DDAR", mfr="Texas Instruments", lcsc="C477928"),
    dict(name="TPS2116DRLR", src=("Power_Management", "TPS2116DRL"),
         fp=None, mpn="TPS2116DRLR", mfr="Texas Instruments", lcsc="C3235557"),
    dict(name="SN74LVC1G123DCUR", src=("74xGxx", "74LVC1G123"),
         fp="Package_SO:VSSOP-8_2.3x2mm_P0.5mm",
         mpn="SN74LVC1G123DCUR", mfr="Texas Instruments", lcsc="C352969",
         ds="https://www.ti.com/lit/ds/symlink/sn74lvc1g123.pdf"),
    dict(name="SN74LVC1G14DBVR", src=("74xGxx", "SN74LVC1G14DBV"),
         fp=None, mpn="SN74LVC1G14DBVR", mfr="Texas Instruments", lcsc=""),
    # TI DBV pinout (1 A, 2 GND, 3 B, 4 Y, 5 VCC, 6 C) matches the symbol. Other makers'
    # SOT-26 parts may differ (Diodes 74LVC1G11W6 appears to put Y on pin 6): check before swapping.
    dict(name="SN74LVC1G11DBVR", src=("74xGxx", "74LVC1G11"),
         fp="Package_TO_SOT_SMD:SOT-23-6",
         mpn="SN74LVC1G11DBVR", mfr="Texas Instruments", lcsc="",
         ds="https://www.ti.com/lit/gpn/sn74lvc1g11"),
    dict(name="SN74LVC74ADR", src=("74xx", "74HC74"),
         fp="Package_SO:SOIC-14_3.9x8.7mm_P1.27mm",
         mpn="SN74LVC74ADR", mfr="Texas Instruments", lcsc="C7864",
         ds="https://www.ti.com/lit/gpn/sn74lvc74a",
         desc="Dual D flip-flop with set and reset, 1.65-3.6 V, SOIC-14"),
    dict(name="SN74LVC08ADR", src=("74xx", "74LS08"),
         fp="Package_SO:SOIC-14_3.9x8.7mm_P1.27mm",
         mpn="SN74LVC08ADR", mfr="Texas Instruments", lcsc="C468253",
         ds="https://www.ti.com/lit/gpn/sn74lvc08a",
         desc="Quad 2-input AND gate, 1.65-3.6 V, SOIC-14"),
    dict(name="PCA9555PW", src=("Interface_Expansion", "PCA9555PW"),
         fp=None, mpn="PCA9555PW,118", mfr="NXP", lcsc="C128392"),
    dict(name="TLV803EA30DBZR", src=("Power_Supervisor", "TLV810EA29DBZ"),
         fp="Package_TO_SOT_SMD:SOT-23",
         mpn="TLV803EA30DBZR", mfr="Texas Instruments", lcsc="",
         ds="https://www.ti.com/lit/ds/symlink/tlv803e.pdf",
         desc="Voltage supervisor, 3.08 V threshold, 200 ms delay, open-drain active-low reset, SOT-23",
         pin_types={"2": "open_collector"}),
    dict(name="POWERSTEP01", src=("R1", "POWERSTEP01_VIA"),
         fp="step_series:ST_VFQFPN-89_11x14mm_PowerSTEP01",
         mpn="POWERSTEP01TR", mfr="STMicroelectronics", lcsc="C2653554",
         ds="https://www.st.com/resource/en/datasheet/powerstep01.pdf",
         desc="System-in-package stepper motor driver, 85 V, 10 A r.m.s., SPI, VFQFPN 11x14"),
]


def find_block(text, start):
    """Return the end index (exclusive) of the s-expression starting at text[start] == '('."""
    depth, i, n = 0, start, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            i += 1
            while text[i] != '"':
                i += 2 if text[i] == "\\" else 1
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise ValueError("unbalanced")


def symbol_block(text, name):
    m = re.search(r'\(symbol "%s"\s' % re.escape(name), text)
    if not m:
        raise KeyError(name)
    return text[m.start():find_block(text, m.start())]


def props(block):
    """Top-level properties of a symbol block: {name: (start, end, value)}."""
    out = {}
    for m in re.finditer(r'\n\t\t\(property "([^"]+)" "((?:[^"\\]|\\.)*)"', block):
        s = m.start() + 1
        out[m.group(1)] = (s, find_block(block, s + 2), m.group(2))
    return out


def esc(v):
    return v.replace("\\", "\\\\").replace('"', '\\"')


def set_prop(block, key, value, hidden=True):
    p = props(block)
    if key in p:
        s, e, _ = p[key]
        old = block[s:e]
        new = re.sub(r'^(\t\t\(property "[^"]+" )"(?:[^"\\]|\\.)*"', lambda m: m.group(1) + '"%s"' % esc(value), old)
        return block[:s] + new + block[e:]
    prop = ('\t\t(property "%s" "%s"\n\t\t\t(at 0 0 0)\n\t\t\t(show_name no)\n\t\t\t(do_not_autoplace no)\n'
            '%s\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n') % (
        esc(key), esc(value), "\t\t\t(hide yes)\n" if hidden else "")
    m = re.search(r'\n\t\t\(symbol "', block)
    at = m.start() + 1 if m else block.rindex("\n\t\t(embedded_fonts")
    return block[:at] + prop + block[at:]


def load(libdir, lib, sym):
    path = Path(libdir) / (lib + ".kicad_symdir") / (sym + ".kicad_sym")
    text = path.read_text()
    blk = symbol_block(text, sym)
    m = re.search(r'\(extends "([^"]+)"\)', blk)
    if not m:
        return blk, sym
    parent = m.group(1)
    base, base_name = load(libdir, lib, parent)
    # take the parent's drawing, the child's properties
    for k, (s, e, v) in props(blk).items():
        base = set_prop(base, k, v)
    return base, base_name


def set_pin_types(block, types):
    """Change the electrical type of pins by number, e.g. {"2": "open_collector"}."""
    out, pos = [], 0
    for m in re.finditer(r'\(pin (\w+) (\w+)', block):
        s = m.start()
        e = find_block(block, s)
        num = re.search(r'\(number "([^"]*)"', block[s:e]).group(1)
        if num in types:
            out.append(block[pos:s])
            out.append("(pin %s %s" % (types[num], m.group(2)) + block[m.end():e])
            pos = e
    out.append(block[pos:])
    return "".join(out)


def rename(block, old, new):
    block = block.replace('(symbol "%s"' % old, '(symbol "%s"' % new, 1)
    return re.sub(r'\(symbol "%s_(\d+_\d+)"' % re.escape(old), lambda m: '(symbol "%s_%s"' % (new, m.group(1)), block)


def indent_as_lib(block, src_indent):
    """Re-indent a symbol block taken from a file whose symbols sit at src_indent tabs."""
    if src_indent == 1:
        return block
    raise ValueError("unexpected indent")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kicad-symbols", required=True)
    ap.add_argument("--r1-sym", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    r1 = Path(a.r1_sym).read_text()
    blocks = []
    for p in PARTS:
        lib, sym = p["src"]
        if lib == "R1":
            blk, old = symbol_block(r1, sym), sym
        else:
            blk, old = load(a.kicad_symbols, lib, sym)
        blk = rename(blk, old, p["name"])
        blk = set_prop(blk, "Value", p["name"], hidden=False)
        if p.get("fp"):
            blk = set_prop(blk, "Footprint", p["fp"])
        if p.get("ds"):
            blk = set_prop(blk, "Datasheet", p["ds"])
        if p.get("desc"):
            blk = set_prop(blk, "Description", p["desc"])
        if p.get("pin_types"):
            blk = set_pin_types(blk, p["pin_types"])
        blk = set_prop(blk, "MPN", p["mpn"])
        blk = set_prop(blk, "Manufacturer", p["mfr"])
        blk = set_prop(blk, "LCSC", p["lcsc"])
        if not props(blk).get("Footprint", (0, 0, ""))[2]:
            sys.exit("%s: no footprint" % p["name"])
        blocks.append("\t" + blk)
    out = ('(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "kicad_symbol_editor")\n'
           '\t(generator_version "10.0")\n' + "\n".join(blocks) + "\n)\n")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(out)
    print("wrote %d symbols to %s" % (len(blocks), a.out))


if __name__ == "__main__":
    main()
