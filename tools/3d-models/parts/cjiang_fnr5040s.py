"""cjiang (Changjiang Microelectronics) FNR5040S150MT shielded power inductor (LCSC C167969).

Source: cjiang FNR series datasheet, "Shape and dimensions" Fig.3 and table row FNR5040S:
A = B = 5.0, C = 4.0 max, D = 4.0, E = 1.25, F = 2.5 [DS].
Origin: centre (r1 footprint `L5045_L`), terminals on +-X.
"""
import cadquery as cq
from common import box, union_all, assemble

A = B = 5.00       # [DS]
C = 4.00           # [DS] max
D, E = 4.00, 1.25  # [DS] terminal width / length
CHAMFER = 1.00     # [MEAS] corner chamfer of the octagonal body (Fig.3)
TERM_T = 0.10      # [EST]


def make():
    body = (cq.Workplane("XY").workplane(offset=TERM_T).rect(A, B).extrude(C - TERM_T)
            .edges("|Z").chamfer(CHAMFER))
    terms = []
    for s in (-1, 1):
        x0, x1 = sorted((s * (A / 2 - E), s * A / 2))
        terms.append(box(x0, x1, -D / 2, D / 2, 0, TERM_T))
        xs0, xs1 = sorted((s * A / 2, s * (A / 2 + TERM_T)))
        terms.append(box(xs0, xs1, -D / 2 + 0.5, D / 2 - 0.5, 0, 0.8))
    return assemble("FNR5040S150MT", [("body", body, "ferrite"), ("terminals", union_all(terms), "tin")])


def models():
    yield "cjiang_FNR5040S150MT.step", make()
