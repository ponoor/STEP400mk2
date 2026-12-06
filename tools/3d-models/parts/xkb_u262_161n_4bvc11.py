"""XKB U262-161N-4BVC11 USB Type-C receptacle, 16 pin, SMT + 4 THT shell legs (LCSC C319148).

Source: XKB drawing X-U262-161N-4BVC11 rev A1 (2024-11-16), vector; [MEAS] scaled against
the 8.63 / 2.60 [DS] dimensions.

Origin: r1 footprint `USB-C_USB2.0-TYPE-C` origin, i.e. the row of SMD pads at the rear.
The receptacle axis is along X, the opening faces -X, the front face is at X = -7.30.
"""
import cadquery as cq
from common import box, cyl, union_all, assemble

L = 7.30                 # [DS] body length
W_OUT = 8.76             # [MEAS] shell outside width (8.94 [DS] over the leg flanges)
H_OUT = 2.85             # [MEAS] shell outside height
Z_SHELL = 0.30           # [MEAS] shell bottom above the PCB; top at 3.15 [DS]
W_IN, H_IN = 8.34, 2.56  # [DS] opening
TONGUE_W, TONGUE_T = 6.69, 0.70   # [DS]
TONGUE_RECESS = 0.90     # [EST] tongue tip behind the front face
LEG_X = (-4.70, -0.58)   # [DS] 2.60 from the front / [MEAS]; footprint -4.65 / -0.55
LEG_W = (0.80, 1.10)     # [DS]
LEG_Y = 8.63 / 2         # [DS]
LEG_T = 0.30             # [MEAS]
LEG_BELOW = 1.21         # [DS]
PEGS = [(-1.05, -2.89), (-1.05, 2.89)]   # [FP] NPTH 0.6; locating pegs
PEG_D, PEG_BELOW = 0.50, 0.60           # [EST]
PAD_Y = [-3.2, -2.4, -1.75, -1.25, -0.75, -0.25, 0.25, 0.75, 1.25, 1.75, 2.4, 3.2]  # footprint


def stadium(w, h, x0, x1, zc):
    return (cq.Workplane("YZ").workplane(offset=x0).center(0, zc)
            .slot2D(w, h, 0).extrude(x1 - x0))


def make():
    x0, x1 = -L, 0.0
    zc = Z_SHELL + H_OUT / 2
    shell = stadium(W_OUT, H_OUT, x0, x1, zc).cut(stadium(W_IN, H_IN, x0 - 0.1, x1 - 0.6, zc))
    legs = []
    for x, w in zip(LEG_X, LEG_W):
        for s in (-1, 1):
            y = s * LEG_Y
            legs.append(box(x - w / 2, x + w / 2, y - LEG_T / 2, y + LEG_T / 2, -LEG_BELOW, zc))
    shell = shell.union(union_all(legs))
    insul = stadium(W_IN, H_IN, x1 - 0.6 - 0.8, x1 - 0.6, zc)
    tongue = box(x0 + TONGUE_RECESS, x1 - 1.0, -TONGUE_W / 2, TONGUE_W / 2,
                 zc - TONGUE_T / 2, zc + TONGUE_T / 2)
    tongue = tongue.edges("|Z and <X").fillet(0.3)
    insul = insul.union(tongue)
    insul = insul.union(union_all([cyl(x, y, -PEG_BELOW, Z_SHELL + 0.5, PEG_D) for x, y in PEGS]))
    contacts = union_all([box(x1 - 0.6, 0.45, y - 0.12, y + 0.12, 0, 0.15) for y in PAD_Y])
    return assemble("U262-161N-4BVC11", [
        ("shell", shell, "steel"), ("insulator", insul, "black"), ("contacts", contacts, "gold")])


def models():
    yield "XKB_U262-161N-4BVC11.step", make()
