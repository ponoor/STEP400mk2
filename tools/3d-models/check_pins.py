"""Check every model against the footprint it is made for.

For each pad of the footprint, the model must have material where the pad is:
- through-hole pad: a pin under the board (probe of the drill size at z = -0.6 mm)
- SMD pad: a lead / terminal on the pad (probe of the pad size, z = 0 .. 0.1 mm)
- NPTH (mounting / locating hole): reported only (some parts have no peg there)

Pads are read from the r1 footprint files (KiCad .kicad_mod, footprint Y is mirrored in the
model) or from an Eagle .brd package (Eagle Y = model Y). Add one line to CHECKS for each
new model. Models without a line are listed so that none is forgotten.

usage: python3 check_pins.py [--kicad-lib DIR] [--eagle-brd FILE] [--out DIR]
Default paths are the sibling repositories in Dropbox (see docs/references.md).
"""
import argparse
import importlib
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import cadquery as cq

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
DEFAULT_KICAD_LIB = REPO / "../STEP400_git/hardware/step400_r1/step400_r1.pretty"
DEFAULT_EAGLE_BRD = REPO / "../../STEP800/STEP800_git/hardware/STEP800_r1_0_0.brd"

# STEP file name -> (source, footprint / package name, {pad names to skip: reason})
CHECKS = {
    "Kangnex_WJ15EDGVC-3.81-4P.step": ("kicad", "691321300004", {}),
    "Kangnex_WJ25C-B-7.62-2P.step": ("kicad", "WJ25C-B-7.62-2P", {}),
    "Ckmtw_B-3000S06P-0110.step": ("kicad", "61200621621", {}),
    "BOOMELE_2.54-2x5P.step": ("eagle", "61201021621", {}),
    "HanRun_HR871181A.step": ("kicad", "HR871181A", {}),
    "XKB_DC-005-5A-2.0.step": ("kicad", "POWERJACK_SLOT", {}),
    "XKB_U262-161N-4BVC11.step": ("kicad", "USB-C_USB2.0-TYPE-C", {
        "S5": "pad in the Eagle library, no terminal on the real part",
        "S6": "pad in the Eagle library, no terminal on the real part"}),
    "XUNPU_TF-115K.step": ("kicad", "TF-115K", {
        "SHIELD1": "shield tabs not modelled", "SHIELD2": "shield tabs not modelled",
        "SHIELD3": "shield tabs not modelled", "SHIELD4": "shield tabs not modelled"}),
    "kangshen_DSIC08LSGET.step": ("kicad", "CTS-219-08", {}),
    "ALPS_SKRPABE010.step": ("kicad", "SKRP", {}),
    "cjiang_FNR5040S150MT.step": ("kicad", "L5045_L", {}),
    "CUI_P78E05-1000.step": ("eagle", "CONV_P78E05-1000", {}),
}

PAD_RE = re.compile(
    r'\(pad "([^"]*)" (\w+) (\w+)\s*\(at ([-\d.]+) ([-\d.]+)(?: ([-\d.]+))?\)\s*'
    r'\(size ([\d.]+) ([\d.]+)\)(?:\s*\(drill (?:oval )?([\d.]+))?')


def kicad_pads(lib, name):
    """-> list of (name, kind, x, y_model, sx, sy); kind = tht / smd / npth."""
    text = (lib / f"{name}.kicad_mod").read_text()
    pads = []
    for m in PAD_RE.finditer(text):
        pname, ptype, _shape, x, y, rot, sx, sy, drill = m.groups()
        sx, sy = float(sx), float(sy)
        if rot and round(float(rot)) % 180 == 90:
            sx, sy = sy, sx
        kind = {"thru_hole": "tht", "smd": "smd", "np_thru_hole": "npth"}[ptype]
        if kind != "smd":
            sx = sy = float(drill)
        pads.append((pname, kind, float(x), -float(y), sx, sy))
    return pads


def eagle_pads(brd, name):
    root = ET.parse(brd).getroot()
    for pkg in root.iter("package"):
        if pkg.get("name") != name:
            continue
        pads = []
        for e in pkg:
            if e.tag == "pad":
                d = float(e.get("drill"))
                pads.append((e.get("name"), "tht", float(e.get("x")), float(e.get("y")), d, d))
            elif e.tag == "smd":
                dx, dy = float(e.get("dx")), float(e.get("dy"))
                if round(float((e.get("rot") or "R0").lstrip("SMR"))) % 180 == 90:
                    dx, dy = dy, dx
                pads.append((e.get("name"), "smd", float(e.get("x")), float(e.get("y")), dx, dy))
            elif e.tag == "hole":
                d = float(e.get("drill"))
                pads.append(("hole", "npth", float(e.get("x")), float(e.get("y")), d, d))
        return pads
    raise KeyError(f"package {name} not in {brd}")


def probe(kind, x, y, sx, sy):
    if kind == "smd":
        return cq.Solid.makeBox(sx, sy, 0.1, cq.Vector(x - sx / 2, y - sy / 2, 0.0))
    s = sx * 0.6                                   # through-hole: inside the drill
    return cq.Solid.makeBox(s, s, 0.2, cq.Vector(x - s / 2, y - s / 2, -0.7))


def all_models():
    sys.path.insert(0, str(HERE / "parts"))
    for p in sorted((HERE / "parts").glob("*.py")):
        if p.stem == "common":
            continue
        mod = importlib.import_module(p.stem)
        if hasattr(mod, "models"):
            yield from mod.models()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kicad-lib", type=Path, default=DEFAULT_KICAD_LIB)
    ap.add_argument("--eagle-brd", type=Path, default=DEFAULT_EAGLE_BRD)
    a = ap.parse_args()
    failed = 0
    for fname, asm in all_models():
        if fname not in CHECKS:
            print(f"?? {fname}: no footprint in CHECKS")
            failed += 1
            continue
        src, fp, skip = CHECKS[fname]
        pads = kicad_pads(a.kicad_lib, fp) if src == "kicad" else eagle_pads(a.eagle_brd, fp)
        comp = asm.toCompound()
        miss, npth_empty, n = [], [], {"tht": 0, "smd": 0}
        for pname, kind, x, y, sx, sy in pads:
            if pname in skip:
                continue
            hit = comp.intersect(probe(kind, x, y, sx, sy)).Volume() > 1e-6
            if kind == "npth":
                if not hit:
                    npth_empty.append(f"({x:g}, {-y if src == 'kicad' else y:g})")
                continue
            n[kind] += 1
            if not hit:
                miss.append(pname)
        status = "OK" if not miss else "NG"
        line = f"{status} {fname:36s} {fp:22s} THT {n['tht']:2d} SMD {n['smd']:2d}"
        if skip:
            line += f"  skipped {sorted(skip)}"
        if npth_empty:
            line += f"  no peg in NPTH {', '.join(npth_empty)}"
        if miss:
            line += f"  MISSING {miss}"
            failed += 1
        print(line)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
