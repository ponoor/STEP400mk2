"""kangshen DSIC08LSGET 8-way DIP switch, 2.54 mm, SMD gull wing, low actuator (LCSC C3293158).

Source: Kongshen drawing KE-DSIC-008-S-A (2018-03-24), vector.
Origin: centre of the pad field (r1 footprint `CTS-219-08`), positions along X,
pin 1 at (-X, -Y) (footprint +Y is mirrored in the model).
"""
from common import box, union_all, assemble

N = 8
PITCH = 2.54
L = 20.32           # [DS] (B)
W = 6.00            # [DS]
BODY_T = 3.15       # [DS]
STANDOFF = 0.40     # [DS] 3.55 (lead bottom to body top) - 3.15
ACT_W, ACT_L, ACT_H = 1.00, 0.90, 0.60   # [DS] actuator (along X, along Y, height)
LEAD_SPAN = 9.30    # [DS] tip to tip
LEAD_W, LEAD_T = 0.60, 0.25              # [DS]
FOOT = 1.00         # [MEAS] flat foot length
LID_T = 0.30        # [MEAS] top cover plate


def make():
    xs = [(i - (N - 1) / 2) * PITCH for i in range(N)]
    body = box(-L / 2, L / 2, -W / 2, W / 2, STANDOFF, STANDOFF + BODY_T)
    top = STANDOFF + BODY_T
    acts = union_all([box(x - ACT_W / 2, x + ACT_W / 2, -ACT_L, 0, top, top + ACT_H) for x in xs])
    leads = []
    zb = STANDOFF + 0.8           # [EST] height where the lead leaves the body
    for x in xs:
        for sgn in (-1, 1):
            y_body = sgn * (W / 2 - 0.3)
            y_knee = sgn * (LEAD_SPAN / 2 - FOOT)
            y_tip = sgn * LEAD_SPAN / 2
            xl, xr = x - LEAD_W / 2, x + LEAD_W / 2
            upper = box(xl, xr, min(y_body, y_knee), max(y_body, y_knee), zb, zb + LEAD_T)
            down = box(xl, xr, min(y_knee, y_knee + sgn * LEAD_T), max(y_knee, y_knee + sgn * LEAD_T),
                       0, zb + LEAD_T)
            foot = box(xl, xr, min(y_knee, y_tip), max(y_knee, y_tip), 0, LEAD_T)
            leads += [upper, down, foot]
    return assemble("DSIC08LSGET", [
        ("body", body, "black"), ("actuators", acts, "white"), ("leads", union_all(leads), "gold")])


def models():
    yield "kangshen_DSIC08LSGET.step", make()
