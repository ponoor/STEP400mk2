"""Check every model assignment in boards.py against the board's footprints.

For each footprint with a model (custom or KiCad standard, with its rotate / offset applied the
way KiCad does), the model must have material where each pad is:
- through-hole pad: a pin under the board (probe inside the drill, z = -0.7 .. -0.5 mm)
- SMD pad: a lead / terminal on the pad (probe of 60 % of the pad, z = 0 .. 0.1 mm)
- NPTH (mounting / locating hole): reported only (some parts have no peg there)
A wrong rotation shows up as pads without a pin, so polarity / pin 1 is checked too.

Pads come from the board's footprint files (KiCad .kicad_mod, footprint Y mirrored in the model)
or, for a board not yet in KiCad, from the Eagle .brd packages (Eagle Y = model Y).
Also lists footprints of the board without an entry, and custom models used on no board.

usage: python3 check_pins.py [BOARD ...] [--src BOARD=PATH] [--kicad-shared DIR]
"""
import argparse
import importlib
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import cadquery as cq

import kicad_std
from boards import BOARDS

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]

# pads the model does not need to cover: (board, footprint) -> {pad: reason}
SKIP = {
    ("*", "USB-C_USB2.0-TYPE-C"): {"S5": "pad in the Eagle library, no terminal on the real part",
                                   "S6": "pad in the Eagle library, no terminal on the real part"},
    ("*", "TF-115K"): {f"SHIELD{i}": "shield tabs not modelled" for i in range(1, 5)},
    ("*", "IC_POWERSTEP01_VIA"): {"*THT": "thermal vias in the exposed pads"},
    ("*", "HTSSOP28_VIA"): {"*THT": "thermal vias in the exposed pad"},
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
        w, h = sx * 0.6, sy * 0.6
        return cq.Solid.makeBox(w, h, 0.1, cq.Vector(x - w / 2, y - h / 2, 0.0))
    s = sx * 0.6
    return cq.Solid.makeBox(s, s, 0.2, cq.Vector(x - s / 2, y - s / 2, -0.7))


def custom_models():
    sys.path.insert(0, str(HERE / "parts"))
    out = {}
    for p in sorted((HERE / "parts").glob("*.py")):
        if p.stem == "common":
            continue
        mod = importlib.import_module(p.stem)
        if hasattr(mod, "models"):
            for fname, asm in mod.models():
                out[fname] = asm.toCompound()
    return out


_std_cache = {}


def standard_model(entry, shared):
    _, std, _map, rz, (dx, dy) = entry
    ref, _, _ = kicad_std.model_ref(kicad_std.fp_path(shared / "footprints", std))
    f = kicad_std.model_file(ref, shared / "3dmodels")
    if f not in _std_cache:
        _std_cache[f] = cq.importers.importStep(str(f)).val()
    shape = _std_cache[f].rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), -rz)   # KiCad: rotate by -r
    return shape.translate(cq.Vector(dx, dy, 0)), ref


def footprint_names(kind, src):
    if kind == "kicad":
        return {p.stem for p in Path(src).glob("*.kicad_mod")}
    return {pkg.get("name") for pkg in ET.parse(src).getroot().iter("package")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("boards", nargs="*", default=list(BOARDS))
    ap.add_argument("--src", action="append", default=[], help="BOARD=PATH (footprint dir or .brd)")
    ap.add_argument("--kicad-shared", type=Path, default=kicad_std.KICAD_SHARED)
    a = ap.parse_args()
    srcs = dict(s.split("=", 1) for s in a.src)
    customs = custom_models()
    used, failed = set(), 0
    for board in a.boards:
        table, kind, default = BOARDS[board]
        src = Path(srcs.get(board, REPO / default))
        print(f"== {board}  ({kind}: {src})")
        for fp, entry in table.items():
            if entry[0] is None:
                continue
            if entry[0] == "custom":
                if entry[1] not in customs:
                    print(f"NG {fp:22s} model {entry[1]} is not made by any parts/*.py")
                    failed += 1
                    continue
                shape, label = customs[entry[1]], entry[1]
                used.add(entry[1])
            else:
                shape, label = standard_model(entry, a.kicad_shared)
                label = label.split("}/", 1)[1]
            pads = kicad_pads(src, fp) if kind == "kicad" else eagle_pads(src, fp)
            skip = SKIP.get(("*", fp), {}) | SKIP.get((board, fp), {})
            miss, npth_empty, n = [], 0, {"tht": 0, "smd": 0}
            for pname, pk, x, y, sx, sy in pads:
                if pname in skip or (pk == "tht" and "*THT" in skip):
                    continue
                hit = shape.intersect(probe(pk, x, y, sx, sy)).Volume() > 1e-6
                if pk == "npth":
                    npth_empty += not hit
                    continue
                n[pk] += 1
                if not hit:
                    miss.append(pname)
            line = f"{'OK' if not miss else 'NG'} {fp:22s} {label:58s} THT {n['tht']:2d} SMD {n['smd']:2d}"
            if npth_empty:
                line += f"  ({npth_empty} NPTH without peg)"
            if miss:
                line += f"  MISSING {miss}"
                failed += 1
            print(line)
        missing = sorted(footprint_names(kind, src) - set(table)) if kind == "kicad" else []
        if missing:
            print(f"?? footprints without an entry in boards.py: {missing}")
            failed += 1
    unused = sorted(set(customs) - used)
    if unused and set(a.boards) == set(BOARDS):
        print(f"?? custom models used on no board: {unused}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
