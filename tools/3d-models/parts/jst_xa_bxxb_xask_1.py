"""JST XA shrouded header, top entry, without boss: BxxB-XASK-1 (B03B: LCSC C265055).

Source: JST XA connector catalogue, "Through-hole type shrouded header": B = (n-1) x 2.5 + 5.0,
depth 6.4, height 8.8, inner depth 6.5, pins 3.4 below the board, pin row 3.2 from the
rear face, pins d 0.6 [DS]. Natural (ivory) glass-filled PA66.
The latch side (front wall with the centre window) is on footprint -Y per the r1 silkscreen
`B3B-XASK-1` (centre notch at y -3.2 .. -2.35, x +-2.4) [FP] -> model +Y.
Origin: centre pin row (footprint origin).
"""
from common import box, cyl, union_all, assemble

PITCH = 2.5
DEPTH, H = 6.4, 8.8          # [DS]
INNER_DEPTH = 6.5            # [DS]
WALL = 0.6                   # [EST]
PIN_D, PIN_BELOW = 0.6, 3.4  # [DS]
PIN_TOP_BELOW = 1.5          # [EST] pin tip below the top
REAR = 3.2                   # [DS] pin row to the rear face
WIN_W, WIN_D = 4.8, 0.85     # [FP] centre window in the front wall
WIN_Z0 = 2.3                 # [EST]
LATCH = 1.2                  # [EST] latch bump in the window


def make(n=3):
    width = (n - 1) * PITCH + 5.0
    y0, y1 = -REAR, -REAR + DEPTH          # rear face, front (latch) face
    floor = H - INNER_DEPTH
    shell = box(-width / 2, width / 2, y0, y1, 0, H)
    shell = shell.cut(box(-width / 2 + WALL, width / 2 - WALL, y0 + WALL, y1 - WALL, floor, H + 0.1))
    shell = shell.cut(box(-WIN_W / 2, WIN_W / 2, y1 - WIN_D, y1 + 0.1, WIN_Z0, H + 0.1))
    shell = shell.union(box(-LATCH / 2, LATCH / 2, y1 - WIN_D - 0.01, y1 - WIN_D + 0.6,
                            WIN_Z0 + 2.5, WIN_Z0 + 2.5 + LATCH))
    xs = [(i - (n - 1) / 2) * PITCH for i in range(n)]
    pins = union_all([cyl(x, 0, -PIN_BELOW, H - PIN_TOP_BELOW, PIN_D).faces(">Z or <Z").edges().chamfer(0.15)
                      for x in xs])
    return assemble(f"B{n:02d}B-XASK-1", [("housing", shell, "beige"), ("pins", pins, "tin")])


def models():
    yield "JST_B03B-XASK-1.step", make(3)
