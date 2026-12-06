"""ST POWERSTEP01, VFQFPN 11 x 14 x 1.0 mm, 89 terminals (STEP400 r1 U1..U4).

Source: ST DS9836 Rev 8, Table 79 "VFQFPN 11x14x1 package mechanical data":
D = 11.00, E = 14.00, A = 0.90 typ (0.80-1.00) [DS]. Leadless: only the body is modelled,
with a pin 1 mark. Pin 1 corner from the r1 footprint `IC_POWERSTEP01_VIA` (pads 1..6 at the
-X / +Y corner of the model) [FP].
Origin: package centre (footprint origin). D along X, E along Y.
"""
from common import box, cyl, assemble

D, E, A = 11.00, 14.00, 0.90     # [DS]
MARK_D, MARK_X, MARK_Y = 0.8, -4.3, 5.9   # [EST] pin 1 dot near the pin 1 corner
TERM_T = 0.02                    # [DS] A1 typ


def make():
    body = box(-D / 2, D / 2, -E / 2, E / 2, TERM_T, A)
    mark = cyl(MARK_X, MARK_Y, A - 0.05, A + 0.001, MARK_D)
    body = body.cut(mark)
    pad = box(-D / 2 + 0.05, D / 2 - 0.05, -E / 2 + 0.05, E / 2 - 0.05, 0, TERM_T + 0.001)
    return assemble("POWERSTEP01", [("body", body, "black"), ("mark", mark, "dark_grey"),
                                    ("terminals", pad, "tin")])


def models():
    yield "ST_POWERSTEP01.step", make()
