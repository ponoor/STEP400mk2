"""HanRun HR871181A RJ45 jack with magnetics and LEDs, tab up (LCSC C49312).

Source: HanRun datasheet HR871181A REV.01, p.2 (mechanical dimensions). The drawing is not
to scale, so only the written dimensions are used for the body [DS]; the opening and LEDs
follow the usual FCC 68 jack proportions [EST] (the drawing does not give them). Pin positions from the r1
footprint `HR871181A` [FP] (they match the mounting pattern on the drawing).

Origin: footprint origin = centre between the two Ø3.2 pegs. The opening faces +Y
(footprint -Y); the front face is 10.85 from the pegs, the body is 21.30 long.
"""
from common import box, cyl, union_all, assemble

A, B, C = 21.30, 16.00, 13.55    # [DS] length, width, height
Y_FRONT = 10.85                  # [DS] pegs to front face
PIN_BELOW = 3.05                 # [DS] D
PEG_D, PEG_BELOW = 3.00, 3.05    # [EST] (hole 3.20 [DS])
SIG_PIN_D, LED_PIN_D = 0.60, 0.60   # [EST] (holes 0.89 / 1.02 [DS])
# opening, after the usual FCC 68 jack proportions (checked against a product photo) [EST]
# main part: width 11.70, height 6.60; latch slot above it: width 6.00, height 1.80
OPEN_MAIN = (5.85, 2.20, 8.80)   # (half width, z0, z1)
OPEN_LATCH = (3.00, 8.80, 10.60)
OPEN_DEPTH = 14.0                # [EST]
SHELL_T = 0.30                   # [EST] steel shield thickness
LED_W, LED_H, LED_Z, LED_X = 2.60, 1.40, 9.85, 5.25   # [MEAS] LEDs beside the latch slot

# footprint pads (x, footprint y) -> model y = -y
SIG = [(-4.44, 8.89), (-3.175, 6.35), (-1.905, 8.89), (-0.635, 6.35),
       (0.635, 8.89), (1.905, 6.35), (3.175, 8.89), (4.445, 6.35)]
LEDP = [(-6.725, -2.54), (-6.725, -4.57), (6.725, -2.54), (6.725, -4.57)]
PEGS = [(-5.715, 0.0), (5.715, 0.0)]
SHIELD = [(-7.875, 3.05), (7.875, 3.05)]


def make():
    y0, y1 = Y_FRONT - A, Y_FRONT
    t = SHELL_T
    outer = box(-B / 2, B / 2, y0, y1, 0, C)
    inner = box(-B / 2 + t, B / 2 - t, y0 + t, y1 - t, -0.1, C - t)   # open at the bottom
    profile = [box(-hw, hw, y1 - OPEN_DEPTH, y1 + 0.1, z0, z1) for hw, z0, z1 in (OPEN_MAIN, OPEN_LATCH)]
    shell = outer.cut(inner)
    housing = box(-B / 2 + t, B / 2 - t, y0 + t, y1 - t, 0, C - t)
    leds = {
        "led_green": box(LED_X - LED_W / 2, LED_X + LED_W / 2, y1 - 0.6, y1 - 0.05,
                         LED_Z - LED_H / 2, LED_Z + LED_H / 2),
        "led_yellow": box(-LED_X - LED_W / 2, -LED_X + LED_W / 2, y1 - 0.6, y1 - 0.05,
                          LED_Z - LED_H / 2, LED_Z + LED_H / 2),
    }
    for cut in profile:
        shell = shell.cut(cut)
        housing = housing.cut(cut)
    for led in leds.values():
        shell = shell.cut(led.translate((0, 0.5, 0)))   # windows in the front plate
        housing = housing.cut(led)
    floor = OPEN_MAIN[1]
    contacts = union_all([box(x - 0.2, x + 0.2, y1 - OPEN_DEPTH + 0.5, y1 - 6.0, floor, floor + 1.2)
                          .faces(">Z").edges("|X").chamfer(0.3)
                          for x in [(-3.5 + i) * 1.02 for i in range(8)]])
    pegs = union_all([cyl(x, -y, -PEG_BELOW, 0.01, PEG_D).faces("<Z").edges().chamfer(0.4)
                      for x, y in PEGS])
    pins = union_all([cyl(x, -y, -PIN_BELOW, 0.5, SIG_PIN_D) for x, y in SIG + LEDP])
    tabs = union_all([box(x - 0.15, x + 0.15, -y - 0.6, -y + 0.6, -PIN_BELOW, 0.5) for x, y in SHIELD])
    return assemble("HR871181A", [
        ("shell", shell.union(tabs), "steel"), ("housing", housing.union(pegs), "black"),
        ("contacts", contacts, "gold"), ("pins", pins, "tin"),
        ("led_green", leds["led_green"], "led_green"), ("led_yellow", leds["led_yellow"], "led_yellow")])


def models():
    yield "HanRun_HR871181A.step", make()
