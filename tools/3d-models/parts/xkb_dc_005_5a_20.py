"""XKB DC-005-5A-2.0 DC power jack, 2.0 mm pin, through hole, right angle (LCSC C381116).

Source: XKB drawing X-DC-005-5A-2.0 rev A1 (2025-04-22). Rev A1 changed four dimensions
(body length 14.00, side terminal 4.00, pin positions 10.60 / 13.60). The r1 boards were
built with the earlier part, and the r1 footprint `POWERJACK_SLOT` has the pins at
x = 7.5 (centre lug), 10.75 (side terminal, 4.7 off axis) and 14.0 (rear). The pin
positions here follow the footprint [FP]; the housing follows rev A1 [DS].

Origin: footprint origin = front face of the jack on the jack axis (projected to the PCB).
X along the jack axis into the body, side terminal on -Y (footprint +Y), Z up.
"""
from common import box, cyl, union_all, assemble

L, W, H = 14.00, 9.00, 11.00   # [DS] (rev A1)
AXIS_Z = 6.50                  # [DS]
HOLE_D = 6.20                  # [DS]
HOLE_DEPTH = 9.50              # [MEAS] to the inner wall
PIN_D = 2.00                   # [DS] DIM A
PIN_FROM = 1.80                # [MEAS] centre pin starts this far behind the face
PIN_BELOW = 4.00               # [DS] side terminal; others [MEAS] 3.8-4.1
LUG_W, T = 2.50, 0.35          # [DS] lug width, sheet thickness (C2680 T=0.35)
LUG_HOLE = 1.20                # [DS]
X_LUG, X_SIDE, X_REAR = 7.5, 10.75, 14.0   # [FP]
Y_SIDE = -4.70                 # [FP] / [DS] 4.70
STEP_L, STEP_H = 3.40, 0.50    # [MEAS] shallow step on the top front edge (3.40 [DS])


def make():
    body = box(0, L, -W / 2, W / 2, 0, H)
    body = body.cut(box(0, STEP_L, -W / 2 - 0.1, W / 2 + 0.1, H - STEP_H, H + 0.1))
    body = body.cut(cyl(0, AXIS_Z, -0.1, HOLE_DEPTH, HOLE_D, axis="X"))
    centre = cyl(0, AXIS_Z, PIN_FROM, HOLE_DEPTH + 0.1, PIN_D, axis="X")
    centre = centre.faces("<X").edges().fillet(0.4)

    lug = box(X_LUG - T / 2, X_LUG + T / 2, -LUG_W / 2, LUG_W / 2, -PIN_BELOW, 3.0)
    lug = lug.cut(cyl(0, -PIN_BELOW + 1.25, X_LUG - 1, X_LUG + 1, LUG_HOLE, axis="X"))
    side = box(X_SIDE - LUG_W / 2, X_SIDE + LUG_W / 2, Y_SIDE - T / 2, Y_SIDE + T / 2, -PIN_BELOW, 5.0)
    rear = box(X_REAR - T / 2, X_REAR + T / 2, -LUG_W / 2, LUG_W / 2, -PIN_BELOW, H - 1.0)
    terms = union_all([lug, side, rear])
    return assemble("DC-005-5A-2.0", [
        ("housing", body, "black"), ("centre_pin", centre, "nickel"), ("terminals", terms, "tin")])


def models():
    yield "XKB_DC-005-5A-2.0.step", make()
