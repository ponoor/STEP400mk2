"""Shared helpers for the part scripts (colours, export)."""
import sys
from pathlib import Path

import cadquery as cq

COLORS = {
    "green": cq.Color(0.10, 0.50, 0.24),
    "black": cq.Color(0.10, 0.10, 0.10),
    "dark_grey": cq.Color(0.25, 0.25, 0.27),
    "beige": cq.Color(0.90, 0.86, 0.72),   # PA66 natural
    "white": cq.Color(0.92, 0.92, 0.90),
    # Metals are darker than the real reflectance: KiCad lights STEP colours as matte,
    # so lighter greys render almost white (2026-12-06).
    "tin": cq.Color(0.70, 0.70, 0.68),
    "nickel": cq.Color(0.59, 0.59, 0.61),
    "gold": cq.Color(0.78, 0.60, 0.18),
    "steel": cq.Color(0.65, 0.66, 0.68),
    "led_green": cq.Color(0.30, 0.85, 0.30),
    "led_yellow": cq.Color(0.95, 0.80, 0.20),
    "ferrite": cq.Color(0.22, 0.22, 0.24),
    "red": cq.Color(0.75, 0.10, 0.10),
}


def box(x0, x1, y0, y1, z0, z1):
    """Axis-aligned box from coordinate ranges."""
    return (cq.Workplane("XY")
            .box(x1 - x0, y1 - y0, z1 - z0, centered=False)
            .translate((x0, y0, z0)))


def cyl(x, y, z0, z1, d, axis="Z"):
    """Cylinder of diameter d along an axis, from z0 to z1 on that axis."""
    if axis == "Z":
        return cq.Workplane("XY").workplane(offset=z0).center(x, y).circle(d / 2).extrude(z1 - z0)
    if axis == "Y":   # x, y -> x, z position; z0..z1 along Y
        return (cq.Workplane("XZ").workplane(offset=-z1).center(x, y)
                .circle(d / 2).extrude(z1 - z0))
    if axis == "X":   # x, y -> y, z position; z0..z1 along X
        return (cq.Workplane("YZ").workplane(offset=z0).center(x, y)
                .circle(d / 2).extrude(z1 - z0))
    raise ValueError(axis)


def union_all(shapes):
    out = None
    for s in shapes:
        out = s if out is None else out.union(s)
    return out


def assemble(name, parts):
    """parts: list of (name, workplane, colour key)."""
    asm = cq.Assembly(name=name)
    for n, wp, col in parts:
        asm.add(wp, name=n, color=COLORS[col])
    return asm


def main(make, filename, default_args=()):
    """CLI: python3 part.py [out_dir] [args...]"""
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("out")
    args = sys.argv[2:] or list(default_args)
    out.mkdir(parents=True, exist_ok=True)
    asm = make(*args)
    f = out / filename(*args)
    asm.export(str(f))
    print(f)
