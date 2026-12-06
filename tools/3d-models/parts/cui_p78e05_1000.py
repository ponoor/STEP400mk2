"""CUI (Bel) P78E05-1000 non-isolated DC-DC module, 3-pin SIP (STEP800 r1 PS1).

Source: CUI P78E-1000 datasheet, "Mechanical" table: 11.6 x 8.0 x 10.40 mm, black UL94 V-0
case [DS]. The mechanical drawing (pin length, pin size, marking face) could not be read
here (the Bel Fuse site was not reachable), so those values are [EST] and need checking.
Pin positions and the body outline on the board follow the STEP800 r1 Eagle package
`CONV_P78E05-1000` [FP]: pins at x = -2.54, 0, 2.54 on y = 0, body x -5.8..5.8, y -2.3..5.7.

Origin: centre pin (package origin). Model Y = Eagle Y (= -KiCad footprint Y).
"""
from common import box, cyl, union_all, assemble

L, W, H = 11.60, 8.00, 10.40      # [DS]
Y0 = -2.30                        # [FP] body face nearest to the pins
STANDOFF = 0.50                   # [EST]
PIN_D, PIN_BELOW = 0.64, 3.50     # [EST]


def make():
    body = box(-L / 2, L / 2, Y0, Y0 + W, STANDOFF, H)     # H = top above the PCB
    body = body.edges("|Y").fillet(0.3)
    pins = union_all([cyl(x, 0, -PIN_BELOW, STANDOFF + 0.5, PIN_D) for x in (-2.54, 0, 2.54)])
    return assemble("P78E05-1000", [("case", body, "black"), ("pins", pins, "tin")])


def models():
    yield "CUI_P78E05-1000.step", make()
