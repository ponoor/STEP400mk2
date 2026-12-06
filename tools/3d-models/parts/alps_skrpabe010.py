"""ALPS ALPINE SKRPABE010 tact switch, 4.2 x 3.2 mm, SMD (LCSC C115360).

Source: ALPS catalogue pages "SKRP" (dimensions, p.209). All values [DS] unless marked.
Origin: centre (r1 footprint `SKRP`), long side along X.
"""
import cadquery as cq
from common import box, union_all, assemble

L, W = 4.20, 3.20        # [DS] body
SPAN = 4.60              # [DS] over the terminals
BASE_H = 1.60            # [DS]
FRAME_H = 1.80           # [DS] top of the metal cover
TOTAL_H = 2.50           # [DS] top of the stem
STEM_L, STEM_W = 3.00, 2.20   # [DS] oval stem (R1.1)
TERM_W, TERM_T = 0.50, 0.20   # [MEAS]
TERM_Y = 1.075           # footprint pad centres


def make():
    base = box(-L / 2, L / 2, -W / 2, W / 2, 0, BASE_H)
    hole = cq.Workplane("XY").workplane(offset=BASE_H - 0.1).slot2D(STEM_L + 0.2, STEM_W + 0.2).extrude(1)
    cover = box(-L / 2, L / 2, -W / 2, W / 2, BASE_H, FRAME_H).cut(hole)
    stem = cq.Workplane("XY").workplane(offset=BASE_H).slot2D(STEM_L, STEM_W).extrude(TOTAL_H - BASE_H)
    stem = stem.faces(">Z").edges().fillet(0.2)
    terms = union_all([box(min(sx * L / 2, sx * SPAN / 2), max(sx * L / 2, sx * SPAN / 2),
                           sy * TERM_Y - TERM_W / 2, sy * TERM_Y + TERM_W / 2, 0, TERM_T)
                       for sx in (-1, 1) for sy in (-1, 1)])
    return assemble("SKRPABE010", [
        ("base", base, "dark_grey"), ("cover", cover, "steel"), ("stem", stem, "beige"),
        ("terminals", terms, "tin")])


def models():
    yield "ALPS_SKRPABE010.step", make()
