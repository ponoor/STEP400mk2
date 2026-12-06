"""Helpers for KiCad standard footprints / 3D models (from the KiCad installation).

The library bundled with KiCad 10 is the reference, so that the names written into the r1
footprints exist on the machine that opens them. Default location (macOS):
  /Applications/KiCad/KiCad.app/Contents/SharedSupport/{footprints,3dmodels}

- pads(): pads of a footprint file as {name: [(x, y_model), ...]} (footprint Y mirrored).
- model_ref(): the (model "...") path of a standard footprint, e.g.
  "${KICAD10_3DMODEL_DIR}/Package_TO_SOT_SMD.3dshapes/SOT-223.step" (not always the footprint name).
- fit(): the 90-degree rotation and the offset that put the standard footprint's pads onto
  the r1 footprint's pads, matching pads by name (name_map: r1 pad -> standard pad;
  "a&b" as the r1 key averages several r1 pads against all standard pads of that name).

KiCad applies a model's (rotate (xyz 0 0 r)) as a rotation by -r about Z, then (offset)
(pcbnew/exporters/step/step_pcb_model.cpp, getModelLocation). fit() returns r in that sense.
"""
import math
import re
from pathlib import Path

KICAD_SHARED = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport")
VAR_3D = "${KICAD10_3DMODEL_DIR}"
PAD_RE = re.compile(r'\(pad "?([^"\s]*)"? (\w+) \w+\s*\(at ([-\d.]+) ([-\d.]+)')
MODEL_RE = re.compile(r'\(model "?([^"\s)]+)"?\s*\(offset\s*\(xyz ([-\d.]+) ([-\d.]+) ([-\d.]+)\)\s*\)\s*'
                      r'\(scale\s*\(xyz [-\d. ]+\)\s*\)\s*\(rotate\s*\(xyz ([-\d.]+) ([-\d.]+) ([-\d.]+)\)')


def fp_path(fp_dir, libname):
    lib, name = libname.split("/")
    return Path(fp_dir) / f"{lib}.pretty" / f"{name}.kicad_mod"


def pads(path):
    out = {}
    for m in PAD_RE.finditer(Path(path).read_text()):
        name, ptype, x, y = m.groups()
        if ptype == "np_thru_hole" or name == "":
            continue
        out.setdefault(name, []).append((float(x), -float(y)))
    return out


def model_ref(path):
    """-> (model path string, offset tuple, rotate tuple) of the first (model ...)."""
    text = Path(path).read_text()
    m = MODEL_RE.search(text)
    if not m:
        raise ValueError(f"no (model ...) in {path}")
    g = m.groups()
    return g[0], tuple(float(v) for v in g[1:4]), tuple(float(v) for v in g[4:7])


def model_file(ref, model_dir):
    """Resolve "${KICAD10_3DMODEL_DIR}/..." to a file under model_dir."""
    return Path(model_dir) / ref.split("}/", 1)[1]


def rot(p, deg):
    a = math.radians(deg)
    return (p[0] * math.cos(a) - p[1] * math.sin(a), p[0] * math.sin(a) + p[1] * math.cos(a))


def fit(r1_pads, std_pads, name_map):
    """-> (kicad_rotate_z, (dx, dy), max_error); dx, dy in model coordinates (mm)."""
    pairs = []
    for r1n, stdn in name_map.items():
        # "2&4" groups several r1 pads (e.g. pin 2 and the tab, which KiCad both names "2")
        a = [p for n in r1n.split("&") for p in r1_pads[n]]
        b = std_pads[stdn]
        pairs.append((sum(p[0] for p in a) / len(a), sum(p[1] for p in a) / len(a),
                      sum(p[0] for p in b) / len(b), sum(p[1] for p in b) / len(b)))
    best = None
    for deg in (0, 90, 180, 270):
        rs = [(x1, y1, *rot((x2, y2), deg)) for x1, y1, x2, y2 in pairs]
        dx = sum(x1 - x2 for x1, _, x2, _ in rs) / len(rs)
        dy = sum(y1 - y2 for _, y1, _, y2 in rs) / len(rs)
        err = max(math.hypot(x1 - x2 - dx, y1 - y2 - dy) for x1, y1, x2, y2 in rs)
        if best is None or err < best[2]:
            best = ((-deg) % 360, (round(dx, 4), round(dy, 4)), err)
    return best
