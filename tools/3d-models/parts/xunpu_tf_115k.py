"""XUNPU TF-115K microSD socket, push-push, SMT (LCSC C266621).

Source: XunPu drawing TF-115K rev A. Body 14.80 x 14.50, height 1.80 min / 2.00 max [DS].
Origin: r1 footprint `TF-115K` origin = centre of the contact pad row (pad 3).
Card opening faces -Y (footprint +Y), the contact row is at the rear (Y = 0).
"""
from common import box, cyl, union_all, assemble

W = 14.80                  # [DS]
L = 14.50                  # [DS]
H = 1.90                   # [DS] 1.80-2.00, mid value
X0, X1 = -7.40, 7.40       # footprint silk +-7.375 (body is centred on it)
Y_REAR = -0.55             # [DS] contacts stick out 0.55 behind the body
BASE_H = 0.40              # [MEAS] black housing under the cover
SLOT_W, SLOT_H = 11.20, 1.00   # [MEAS] card opening (card 11.00 [DS])
SLOT_X = -1.65             # card centre = centre of contacts 1-8 [MEAS]
PITCH = 1.10               # [DS]
PAD_X = [2.2 - i * PITCH for i in range(9)]   # footprint pads 1..8, CD
PEG_D, PEG_BELOW = 0.80, 0.60                  # [DS] dia, [MEAS] length
PEGS = [(-4.95, -11.0), (3.05, -11.0)]         # footprint NPTH (8.00 / 4.95 [DS])


def make():
    y0, y1 = Y_REAR - L, Y_REAR
    housing = box(X0, X1, y0, y1, 0, BASE_H)
    housing = housing.union(union_all([cyl(x, y, -PEG_BELOW, 0.01, PEG_D) for x, y in PEGS]))
    cover = box(X0, X1, y0, y1, BASE_H, H)
    cover = cover.cut(box(SLOT_X - SLOT_W / 2, SLOT_X + SLOT_W / 2, y0 - 0.1, y0 + 6.0,
                          BASE_H, BASE_H + SLOT_H))
    contacts = union_all([box(x - 0.3, x + 0.3, Y_REAR, 0.3, 0, 0.15) for x in PAD_X])
    return assemble("TF-115K", [
        ("housing", housing, "black"), ("cover", cover, "steel"), ("contacts", contacts, "gold")])


def models():
    yield "XUNPU_TF-115K.step", make()
