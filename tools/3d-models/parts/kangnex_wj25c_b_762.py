"""Ningbo Kangnex WJ25C-B-7.62-xxP barrier terminal block (7.62 mm, mid leg).

Source: Kangnex drawing "WJ25C-B series" (LCSC C8422). Raster drawing; [MEAS] values
were scaled from the drawing against the [DS] dimensions (about 0.05 mm per pixel
at 300 dpi). Housing colour code 3 = black (BOM: WJ25C-B-7.62-02P-13-00A).

Origin: centre between the outer pins (r1 footprint `WJ25C-B-7.62-2P`), pins along X,
Z up from the PCB. The part is symmetric in Y.
"""
import cadquery as cq
from common import box, cyl, union_all, assemble

PITCH = 7.62            # [DS]
EXTRA = 1.50            # [DS] width = N x 7.62 + 1.5
DEPTH = 13.50           # [DS] barrier depth
HEIGHT = 15.00          # [DS] barrier height
PIN_W, PIN_T = 1.10, 0.70   # [DS] flat pin, width along X, thickness along Y
PIN_BELOW = 5.30        # [DS]
BARRIER_T_BOT = 1.50    # [MEAS] barrier thickness at the base (= EXTRA)
BARRIER_T_TOP = 1.00    # [MEAS] at the top
BARRIER_R = 1.00        # [MEAS] top corner radius
BASE_H = 1.35           # [MEAS] base plate under the body
BODY_D = 12.00          # [MEAS] body (between barriers) depth
BODY_H = 8.40           # [MEAS] body top (washer seat)
WASHER_W, WASHER_T = 6.00, 1.27   # [MEAS] square clamp washer
HEAD_D, HEAD_H = 5.35, 2.00       # [MEAS] M3 pan head
SLOT_W, SLOT_D = 0.80, 1.00       # [MEAS]


def make(n=2):
    width = n * PITCH + EXTRA
    xs = [(i - (n - 1) / 2) * PITCH for i in range(n)]
    xb = [x - PITCH / 2 for x in xs] + [xs[-1] + PITCH / 2]   # barrier centres

    base = box(-width / 2, width / 2, -DEPTH / 2, DEPTH / 2, 0, BASE_H)
    body = box(-width / 2, width / 2, -BODY_D / 2, BODY_D / 2, 0, BODY_H)
    barriers = []
    for x in xb:
        # tapered plate in the XZ profile, extruded along Y
        prof = (cq.Workplane("XZ").workplane(offset=-DEPTH / 2)
                .polyline([(x - BARRIER_T_BOT / 2, 0), (x + BARRIER_T_BOT / 2, 0),
                           (x + BARRIER_T_TOP / 2, HEIGHT), (x - BARRIER_T_TOP / 2, HEIGHT)])
                .close().extrude(DEPTH))
        prof = prof.edges("|X and >Z").fillet(BARRIER_R * 0.5)
        barriers.append(prof)
    housing = union_all([base, body] + barriers)
    # clip outer barriers to the overall width
    housing = housing.intersect(box(-width / 2, width / 2, -DEPTH / 2, DEPTH / 2, 0, HEIGHT))

    screws = []
    for x in xs:
        w = box(x - WASHER_W / 2, x + WASHER_W / 2, -WASHER_W / 2, WASHER_W / 2,
                BODY_H, BODY_H + WASHER_T)
        h = cyl(x, 0, BODY_H + WASHER_T, BODY_H + WASHER_T + HEAD_H, HEAD_D)
        h = h.faces(">Z").edges().fillet(HEAD_H * 0.45)
        top = BODY_H + WASHER_T + HEAD_H
        h = h.cut(box(x - HEAD_D, x + HEAD_D, -SLOT_W / 2, SLOT_W / 2, top - SLOT_D, top + 0.1))
        h = h.cut(box(x - SLOT_W / 2, x + SLOT_W / 2, -HEAD_D, HEAD_D, top - SLOT_D, top + 0.1))
        screws += [w, h]
    metal = union_all(screws)

    pins = union_all([
        box(x - PIN_W / 2, x + PIN_W / 2, -PIN_T / 2, PIN_T / 2, -PIN_BELOW, BASE_H)
        .edges("|Y and <Z").fillet(PIN_W * 0.45) for x in xs])

    return assemble(f"WJ25C-B-7.62-{n}P", [
        ("housing", housing, "black"), ("screws", metal, "nickel"), ("pins", pins, "tin")])


def models():
    yield "Kangnex_WJ25C-B-7.62-2P.step", make(2)
