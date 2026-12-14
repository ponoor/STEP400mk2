#!/usr/bin/env python3
"""Regeneration estimate for STEP400 mk2 (VS bus rise during deceleration).

Model (per axis, simple energy balance):
  E_kin  = 1/2 * J_total * w^2,  J_total = J_rotor * (1 + load_ratio)
  T_need = J_total * w0 / t_dec   (constant decel torque; compare with the motor's torque at speed)
  P_cu   = loss_factor * 2 * I^2 * R   (two phases carry the set current during decel)
  With linear deceleration the bus receives power only while T_need * w > P_cu, i.e. down to
  w_c = P_cu / T_need. Energy pushed into the bus (the part that raises VS):
  E_bus  = 1/2 * J_total * (w0 - w_c)^2   (0 if w_c >= w0)
  After w_c the motor draws from the bus again, so E_bus is the peak, not the net.
Bus: 1/2 * C * (V_max^2 - V_0^2) >= n_axes * E_bus  ->  required C.
Friction, iron loss and driver loss are ignored (they reduce E_bus), so E_bus is pessimistic
except for loss_factor, which lets you discount the copper loss (current may fall at speed).

Usage:
  python3 tools/power/regen_calc.py                       # built-in scenarios
  python3 tools/power/regen_calc.py --j 280 --ratio 3 --rpm 1000 --tdec 0.2 --i 3 --r 0.9
     (--j in g*cm^2; add --axes, --v0, --vmax, --c-uf, --loss-factor)
"""
import argparse
import math

# Typical values for the frame sizes. Replace with your motor's datasheet values.
# j: rotor inertia [g*cm^2], i: rated current [A rms/phase], r: phase resistance [ohm]
MOTORS = {
    "42mm (NEMA17)":  dict(j=55,   i=2.0, r=1.2),
    "56mm (NEMA23)":  dict(j=280,  i=3.0, r=0.9),
    "60mm (NEMA24)":  dict(j=840,  i=4.0, r=0.6),
    "86mm (NEMA34)":  dict(j=2700, i=5.6, r=0.4),
}
# (name, load_ratio, rpm, t_dec [s])
CASES = [
    ("light: load = rotor, 600 rpm, 0.2 s",  1, 600, 0.2),
    ("medium: load 3x, 1000 rpm, 0.2 s",     3, 1000, 0.2),
    ("heavy: load 10x, 1000 rpm, 0.1 s",    10, 1000, 0.1),
]

R1_C_UF = 8 * 100 + 2 * 4.7  # R1: 8 x 100 uF/100 V electrolytic + 2 x 4.7 uF MLCC (DC bias ignored)


def per_axis(j_gcm2, ratio, rpm, t_dec, i, r, loss_factor):
    j = j_gcm2 * 1e-7 * (1 + ratio)          # kg*m^2
    w = rpm * 2 * math.pi / 60
    e_kin = 0.5 * j * w * w
    p_cu = loss_factor * 2 * i * i * r
    t_need = j * w / t_dec
    w_c = p_cu / t_need if t_need > 0 else math.inf
    e_bus = 0.5 * j * (w - w_c) ** 2 if w_c < w else 0.0
    return e_kin, p_cu, e_bus, t_need


def c_required_uf(e_total, v0, vmax):
    if vmax <= v0:
        return math.inf
    return 2 * e_total / (vmax ** 2 - v0 ** 2) * 1e6


def dv_with_c(e_total, v0, c_uf):
    return math.sqrt(v0 ** 2 + 2 * e_total / (c_uf * 1e-6)) - v0


def report(label, j, ratio, rpm, t_dec, i, r, args):
    e_kin, e_cu, e_bus, t_need = per_axis(j, ratio, rpm, t_dec, i, r, args.loss_factor)
    e_tot = e_bus * args.axes
    c85 = c_required_uf(e_tot, args.v0, args.vmax)
    dv = dv_with_c(e_tot, args.v0, args.c_uf)
    print(f"| {label} | {e_kin:.2f} | {e_cu:.1f} | {e_bus:.2f} | {e_tot:.2f} | {t_need:.2f} | "
          f"{c85:,.0f} | {args.v0 + dv:.1f} |")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--j", type=float, help="rotor inertia [g*cm^2]")
    p.add_argument("--ratio", type=float, default=1, help="load inertia / rotor inertia")
    p.add_argument("--rpm", type=float, default=1000)
    p.add_argument("--tdec", type=float, default=0.2, help="deceleration time [s]")
    p.add_argument("--i", type=float, default=2.0, help="phase current [A rms]")
    p.add_argument("--r", type=float, default=1.0, help="phase resistance [ohm]")
    p.add_argument("--axes", type=int, default=4, help="axes decelerating at the same time")
    p.add_argument("--v0", type=float, default=72 * 1.1, help="bus voltage before decel [V]")
    p.add_argument("--vmax", type=float, default=85, help="allowed peak [V]")
    p.add_argument("--c-uf", type=float, default=R1_C_UF, help="bus capacitance [uF]")
    p.add_argument("--loss-factor", type=float, default=0.5,
                   help="fraction of copper loss counted (0 = ignore losses, 1 = full set current; current-mode keeps it near 1)")
    args = p.parse_args()

    print(f"V0 = {args.v0:.1f} V, Vmax = {args.vmax:.1f} V, axes = {args.axes}, "
          f"C = {args.c_uf:,.0f} uF, loss_factor = {args.loss_factor}")
    print("| case | E_kin/axis [J] | P_cu/axis [W] | E_bus/axis [J] | E_bus total [J] | "
          "T_need [N*m] | C for Vmax [uF] | V peak with C [V] |")
    print("|---|---|---|---|---|---|---|---|")
    if args.j is not None:
        report("custom", args.j, args.ratio, args.rpm, args.tdec, args.i, args.r, args)
        return
    for mname, m in MOTORS.items():
        for cname, ratio, rpm, t_dec in CASES:
            report(f"{mname} / {cname}", m["j"], ratio, rpm, t_dec, m["i"], m["r"], args)


if __name__ == "__main__":
    main()
