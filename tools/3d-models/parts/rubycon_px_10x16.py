"""Rubycon 100PX100MEFC10X16, radial electrolytic, D10 x L16 mm (LCSC C88775, STEP400 r1).

Source: Rubycon PX series datasheet, DIMENSIONS: D = 10, d = 0.6, F = 5.0 [DS]; L = 16 [DS]
(maximum L + alpha = 17.5 for <= 100 V, maximum diameter D + 0.5).
The r1 footprint `E5-10,5` has its pads 5.08 apart, so the leads follow the footprint [FP].
Origin: centre between the leads (footprint origin), + lead at -X (footprint pad "+").
"""
from common import cyl, box, union_all, assemble

D, L = 10.0, 16.0            # [DS] nominal
LEAD_D = 0.6                 # [DS]
LEAD_X = 2.54                # [FP] (F = 5.0 [DS])
LEAD_BELOW = 3.5             # [EST]
STANDOFF = 0.3               # [EST]
TOP_INSET = 0.5              # [EST] sleeve folds over the can edge
STRIPE_W = 2.5               # [EST] minus stripe width on the sleeve


def make():
    sleeve = cyl(0, 0, STANDOFF, STANDOFF + L, D)
    top = cyl(0, 0, STANDOFF + L - 0.3, STANDOFF + L + 0.001, D - 2 * TOP_INSET)
    sleeve = sleeve.cut(top)
    # vent cross on the top
    vent = union_all([box(-3, 3, -0.2, 0.2, STANDOFF + L - 0.4, STANDOFF + L),
                      box(-0.2, 0.2, -3, 3, STANDOFF + L - 0.4, STANDOFF + L)])
    top = top.cut(vent)
    stripe = sleeve.intersect(box(D / 2 - 1.2, D, -STRIPE_W / 2, STRIPE_W / 2, STANDOFF, STANDOFF + L))
    sleeve = sleeve.cut(stripe)
    leads = union_all([cyl(x, 0, -LEAD_BELOW, STANDOFF + 0.5, LEAD_D) for x in (-LEAD_X, LEAD_X)])
    return assemble("100PX100MEFC10X16", [
        ("sleeve", sleeve, "black"), ("minus_stripe", stripe, "white"),
        ("top", top, "steel"), ("leads", leads, "tin")])


def models():
    yield "Rubycon_100PX100MEFC10X16.step", make()
