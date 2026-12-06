"""2.54 mm shrouded box headers, 2 rows, straight.

- C132438: Ckmtw (Shenzhen Cankemeng) B-3000S06P-0110 (300S-6P series), 2x3  (STEP400 r1 J7, footprint `61200621621`)
  drawing Ckmtw-300-0001 rev A: A=15.22, B=13.02, depth 8.8, height 8.8, pins 3.2 below.
- C5665: BOOMELE 2.54-2*5P (drawing 2.54-2xNA), 2x5 (STEP800 r1 J2, footprint `61201021621`)
  drawing: A=20.32, A1=18.02, depth 8.8, height 9.0 (8.8 + standoffs), inner 6.5, key 4.5,
  pins 3.0 below, 12.05 overall.

Origin: centre of the pin field. Pins along X, key (polarisation slot) on -Y,
pin 1 at (-X, -Y) (matches both r1 footprints; footprint Y is mirrored in the model).
"""
from common import box, union_all, assemble

PITCH = 2.54

VARIANTS = {
    # name: (poles per row, A outer length, inner length, depth, inner depth, height,
    #        standoff, key width, pin below, sources)
    "Ckmtw_300S-6P": dict(n=3, A=15.22, A1=13.02, D=8.80, D1=6.50, H=8.80, standoff=0.0,
                          key=4.40, below=3.20),
    # A, A1, D, H, key, below: [DS]; D1 not on the drawing -> same as the 2x5 part [EST]
    "BOOMELE_C5665_2x5": dict(n=5, A=20.32, A1=18.02, D=8.80, D1=6.50, H=9.00, standoff=0.20,
                              key=4.50, below=3.00),
    # all [DS] (H = 9.0 incl. 0.2 standoffs)
}
PIN = 0.64          # [DS] square
FLOOR = 2.60        # [EST] cavity floor height above the PCB
PIN_TOP = 0.60      # [EST] pin tip below the top of the shroud
KEY_BOTTOM = 1.90   # [MEAS] key slot ends this far above the PCB (C5665 front view)


def make(n, A, A1, D, D1, H, standoff, key, below):
    xs = [(i - (n - 1) / 2) * PITCH for i in range(n)]
    shell = box(-A / 2, A / 2, -D / 2, D / 2, standoff, H)
    shell = shell.cut(box(-A1 / 2, A1 / 2, -D1 / 2, D1 / 2, FLOOR, H + 0.1))
    shell = shell.cut(box(-key / 2, key / 2, -D / 2 - 0.1, -D1 / 2 + 0.01, KEY_BOTTOM, H + 0.1))
    if standoff > 0:
        for x in (-A / 2 + 1.2, A / 2 - 1.2):
            shell = shell.union(box(x - 0.6, x + 0.6, -D / 2 + 0.6, D / 2 - 0.6, 0, standoff + 0.01))
    pins = union_all([
        box(x - PIN / 2, x + PIN / 2, y - PIN / 2, y + PIN / 2, -below, H - PIN_TOP)
        .faces("<Z or >Z").edges().chamfer(0.15)
        for x in xs for y in (-PITCH / 2, PITCH / 2)])
    return [("shroud", shell, "black"), ("pins", pins, "gold")]


def models():
    yield "Ckmtw_B-3000S06P-0110.step", assemble("300S-6P", make(**VARIANTS["Ckmtw_300S-6P"]))
    yield "BOOMELE_2.54-2x5P.step", assemble("2.54-2x5", make(**VARIANTS["BOOMELE_C5665_2x5"]))
