"""Ningbo Kangnex WJ15EDGVC-3.81-xxP (3.81 mm pitch, vertical, closed pluggable header).

Source: Kangnex customer drawing WJ15EDGVC-3.81-XXP-1Y-00A, version A (2024-03-10),
        LCSC C8410 datasheet. Dimensions marked [DS] are written on the drawing,
        [MEAS] were measured from the vector drawing (scaled against [DS] values),
        [EST] are not shown on the drawing and are estimated (hidden features only).

Coordinate system (KiCad 3D, KLC F9.3): origin = footprint origin = centre of the
pin row; X along the pin row (pin 1 at -X), Y = -(footprint Y), Z up from the PCB.
In the r1 footprint `691321300004` face A (pins 2.90 mm from it) is on footprint +Y,
i.e. model -Y. (Orientation of face A vs face B on the real board: to be confirmed.)
"""

import cadquery as cq

PITCH = 3.81            # [DS]
BODY_EXTRA = 0.88       # [DS] body width = N x 3.81 + 0.88
BODY_H = 9.20           # [DS]
BODY_D = 7.00           # [DS]
RIB_T = 0.25            # [DS] 7.25 - 7.00, rib on face B
RIB_H = 3.54            # [MEAS] rib height from the top face
PIN_FROM_A = 2.90       # [DS] pin centre to face A
PIN_W = 0.80            # [DS] square pin
PIN_BELOW = 3.50        # [DS] pin length below the body
PIN_TIP_CHAMFER = 0.20  # [MEAS]
CORNER_R = 0.60         # [MEAS] rounded edge, PCB side of face B

# Mating cavity on the top face, per pole (relative to the pole centre / face A)
CAV_W = 3.33            # [MEAS]
CAV_Y0 = 0.44           # [MEAS] from face A
CAV_Y1 = 4.91           # [MEAS] from face A
NECK_W = 1.40           # [MEAS]
NECK_Y1 = 5.59          # [MEAS] from face A
LATCH_W_IN = 2.60       # [MEAS] trapezoid latch window, width at the neck side
LATCH_W_OUT = 3.18      # [MEAS] width at the face B side
LATCH_Y1 = 6.55         # [MEAS] from face A
CAV_DEPTH = 5.50        # [EST] not on the drawing
LATCH_DEPTH = 3.00      # [EST]
PIN_TOP_BELOW = 1.50    # [EST] pin tip below the top face

# Pockets in the PCB face, open to face A, per pole
POCKET_W = 2.60         # [MEAS]
POCKET_D = 4.20         # [MEAS] from face A
POCKET_H = 3.00         # [MEAS]

COLORS = {
    "body": cq.Color(0.10, 0.50, 0.24),   # housing colour code 4 = green
    "pins": cq.Color(0.70, 0.70, 0.68),   # tin plated (same as common.COLORS["tin"])
}


def make(n_poles: int = 4):
    width = n_poles * PITCH + BODY_EXTRA
    ya = -PIN_FROM_A                 # face A (model Y)
    yb = ya + BODY_D                 # face B
    xs = [(i - (n_poles - 1) / 2) * PITCH for i in range(n_poles)]

    body = (cq.Workplane("XY")
            .box(width, BODY_D, BODY_H, centered=(True, False, False))
            .translate((0, ya, 0)))
    body = body.edges(cq.selectors.BoxSelector((-width, yb - 0.01, -0.01),
                                               (width, yb + 0.01, 0.01))).fillet(CORNER_R)
    rib = (cq.Workplane("XY")
           .box(width, RIB_T, RIB_H, centered=(True, False, False))
           .translate((0, yb, BODY_H - RIB_H)))
    body = body.union(rib)

    top = BODY_H
    for x in xs:
        cav = (cq.Workplane("XY").workplane(offset=top - CAV_DEPTH)
               .center(x, ya + (CAV_Y0 + CAV_Y1) / 2)
               .rect(CAV_W, CAV_Y1 - CAV_Y0).extrude(CAV_DEPTH + 0.1))
        neck = (cq.Workplane("XY").workplane(offset=top - CAV_DEPTH)
                .center(x, ya + (CAV_Y1 + NECK_Y1) / 2)
                .rect(NECK_W, NECK_Y1 - CAV_Y1 + 0.01).extrude(CAV_DEPTH + 0.1))
        latch = (cq.Workplane("XY").workplane(offset=top - LATCH_DEPTH)
                 .polyline([(x - LATCH_W_IN / 2, ya + NECK_Y1),
                            (x + LATCH_W_IN / 2, ya + NECK_Y1),
                            (x + LATCH_W_OUT / 2, ya + LATCH_Y1),
                            (x - LATCH_W_OUT / 2, ya + LATCH_Y1)]).close()
                 .extrude(LATCH_DEPTH + 0.1))
        pocket = (cq.Workplane("XY").workplane(offset=-0.1)
                  .center(x, ya + POCKET_D / 2 - 0.05)
                  .rect(POCKET_W, POCKET_D + 0.1).extrude(POCKET_H + 0.1))
        body = body.cut(cav).cut(neck).cut(latch).cut(pocket)

    pin_len = PIN_BELOW + top - PIN_TOP_BELOW
    pins = None
    for x in xs:
        p = (cq.Workplane("XY").box(PIN_W, PIN_W, pin_len, centered=(True, True, False))
             .translate((x, 0, -PIN_BELOW)))
        p = p.faces("<Z").edges().chamfer(PIN_TIP_CHAMFER)
        p = p.faces(">Z").edges().chamfer(PIN_TIP_CHAMFER)
        pins = p if pins is None else pins.union(p)

    asm = cq.Assembly(name=f"WJ15EDGVC-3.81-{n_poles}P")
    asm.add(body, name="body", color=COLORS["body"])
    asm.add(pins, name="pins", color=COLORS["pins"])
    return asm


def models():
    yield "Kangnex_WJ15EDGVC-3.81-4P.step", make(4)


if __name__ == "__main__":
    import sys
    from pathlib import Path
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("out")
    out.mkdir(parents=True, exist_ok=True)
    f = out / f"Kangnex_WJ15EDGVC-3.81-{n}P.step"
    make(n).export(str(f))
    print(f)
